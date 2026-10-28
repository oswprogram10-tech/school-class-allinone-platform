'use strict';
const crypto=require('node:crypto');
const Core=require('../src/core.js'),Lessons=require('../src/lessons.js'),Tasks=require('./tasks.cjs'),MapModule=require('../src/map.js');
const SpacesRuntime=require('./spaces.cjs'),Spaces=require('../src/spaces.js');
const id=()=>crypto.randomUUID(),hash=value=>crypto.createHash('sha256').update(value).digest('hex');
class Fault extends Error{constructor(code,status=400){super(code);this.code=code;this.status=status;}}
const need=(condition,code,status=400)=>{if(!condition)throw new Fault(code,status);};
const text=(value,max=80)=>{need(typeof value==='string'&&value.trim().length>0&&value.length<=max,'TEXT_INVALID');return value.trim();};
const clone=Lessons.clone;
function password(value,salt=crypto.randomBytes(16).toString('hex')){need(typeof value==='string'&&value.length>=10&&value.length<=128,'PASSWORD_LENGTH');return {salt,digest:crypto.scryptSync(value,salt,32).toString('hex')};}
function checkPassword(value,entry){try{const actual=password(value,entry.salt).digest;return crypto.timingSafeEqual(Buffer.from(actual,'hex'),Buffer.from(entry.digest,'hex'));}catch{return false;}}
class Classroom{
 constructor(store,{now=()=>Date.now(),proxy=false,randomInt=crypto.randomInt}={}){this.randomInt=randomInt;this.store=store;this.now=now;this.proxy=proxy;this.connections=new Map();this.moves=new Map();this.dirty=false;}
 get data(){return this.store.data;}
 save(){this.store.save();this.dirty=false;}
 flush(){if(this.dirty)this.save();}
 teacher(actor){need(actor?.role==='teacher','TEACHER_REQUIRED',403);}
 owner(actor,classId){this.teacher(actor);const row=this.data.classes[classId];need(row&&row.ownerId===actor.id,'CLASS_FORBIDDEN',403);return row;}
 lessonOwner(actor,lessonId){this.teacher(actor);const row=this.data.lessons[lessonId];need(row&&row.ownerId===actor.id,'LESSON_FORBIDDEN',403);return row;}
 register({username,name,pass},invite=null){
  username=text(username,60).toLowerCase();need(/^[a-z0-9_.@-]{3,60}$/.test(username),'USERNAME_INVALID');
  need(!Object.values(this.data.teachers).some(t=>t.username===username),'USERNAME_EXISTS',409);
  const row={id:id(),username,name:text(name,40),password:password(pass)};
  if(Object.keys(this.data.teachers).length){const entry=this.data.invites[hash(invite||'')];need(entry&&entry.expires>this.now()&&!entry.used,'INVITE_INVALID',403);entry.used=true;}
  this.data.teachers[row.id]=row;this.save();return this.login({username,pass});
 }
 invite(actor){this.teacher(actor);const code=crypto.randomBytes(16).toString('base64url');this.data.invites[hash(code)]={ownerId:actor.id,expires:this.now()+3600000,used:false};this.save();return {code,expires:this.now()+3600000};}
 newSession(actor){const token=crypto.randomBytes(32).toString('base64url');const ttl=actor.role==='teacher'?28800000:14400000;this.data.sessions[hash(token)]={...actor,expires:this.now()+ttl};this.save();return {token,actor,expires:this.now()+ttl};}
 login({username,pass}){const row=Object.values(this.data.teachers).find(t=>t.username===String(username).toLowerCase());need(row&&checkPassword(pass,row.password),'LOGIN_INVALID',401);return this.newSession({id:row.id,name:row.name,role:'teacher'});}
 authenticate(token){const session=this.data.sessions[hash(token||'')];need(session&&session.expires>this.now(),'SESSION_EXPIRED',401);return {...session};}
 logout(token){delete this.data.sessions[hash(token||'')];this.save();}
 proxyActor(claim){
  const classId=claim.scope.class_id;need(typeof classId==='string'&&classId.length<=200,'CLASS_SCOPE',403);
  const actor={id:'proxy:'+claim.actor_id,role:claim.role,name:String(claim.display_name||claim.role).slice(0,40),classId,proxy:true};
  if(actor.role==='teacher'){
   const existing=this.data.classes[classId];need(!existing||existing.ownerId===actor.id,'CLASS_OWNER_MISMATCH',403);
   if(!existing){this.data.classes[classId]={id:classId,ownerId:actor.id,title:'Thinkgrow 학급',code:crypto.randomBytes(4).toString('hex'),students:[],currentRun:null};this.save();}
  }else{
   const row=this.data.classes[classId];need(row,'TEACHER_MUST_OPEN_CLASS',409);
   if(!row.students.some(s=>s.id===actor.id)){need(row.students.length<30,'CLASS_FULL',409);row.students.push({id:actor.id,name:actor.name,code:null});this.save();}
  }
  return actor;
 }
 createClass(actor,{title,names}){
  this.teacher(actor);need(Array.isArray(names)&&names.length>=2&&names.length<=30,'ROSTER_SIZE');
  const classId=id();let code;do{code=String(crypto.randomInt(100000,1000000));}while(Object.values(this.data.classes).some(c=>c.code===code));
  const row={id:classId,ownerId:actor.id,title:text(title),code,students:names.map(name=>({id:id(),name:text(name,32),code:crypto.randomBytes(6).toString('base64url')})),currentRun:null};this.data.classes[classId]=row;this.save();return clone(row);
 }
 join({classCode,studentCode}){
  const row=Object.values(this.data.classes).find(c=>c.code===classCode);const student=row?.students.find(s=>s.code&&s.code===studentCode);
  need(student,'STUDENT_CODE_INVALID',401);
  for(const [key,value]of Object.entries(this.data.sessions))if(value.role==='student'&&value.id===student.id)delete this.data.sessions[key];
  return this.newSession({id:student.id,name:student.name,role:'student',classId:row.id});
 }
 classFor(actor,classId){if(actor.role==='teacher')return this.owner(actor,classId);need(actor.classId===classId,'CLASS_FORBIDDEN',403);const row=this.data.classes[classId];need(row&&row.students.some(s=>s.id===actor.id),'CLASS_FORBIDDEN',403);return row;}
 connect(actor,tabId,{recover=false}={}){
  need(/^[A-Za-z0-9_-]{8,80}$/.test(tabId),'TAB_INVALID');
  need(typeof recover==='boolean','CONNECT_RECOVERY_INVALID');
  const current=this.connections.get(actor.id);
  if(recover&&current&&current.tabId!==tabId)need(false,'TAB_REPLACED',409);
  this.connections.set(actor.id,{tabId,seen:this.now()});
  return {tabId,recovered:recover};
 }
 tab(actor,tabId){if(actor.role==='teacher')return;const connection=this.connections.get(actor.id);need(connection,'CONNECT_REQUIRED',409);need(connection.tabId===tabId,'TAB_REPLACED',409);connection.seen=this.now();}
 createLesson(actor,input){this.teacher(actor);let lesson;try{lesson=Lessons.validateDraft(input);}catch(e){throw new Fault(e.message);}
  const row={id:id(),ownerId:actor.id,version:1,draft:lesson,revisions:[]};this.data.lessons[row.id]=row;this.save();return clone(row);
 }
 saveLesson(actor,lessonId,input,expectedVersion){const row=this.lessonOwner(actor,lessonId);need(row.version===expectedVersion,'EDIT_CONFLICT',409);let lesson;try{lesson=Lessons.validateDraft(input);}catch(e){throw new Fault(e.message);}
  row.draft=lesson;row.version++;this.save();return clone(row);
 }
 publish(actor,lessonId,expectedVersion){const row=this.lessonOwner(actor,lessonId);need(row.version===expectedVersion,'EDIT_CONFLICT',409);try{Lessons.validate(row.draft);}catch(e){throw new Fault(e.message,400);}need(row.draft.curriculum.reviewed&&row.draft.curriculum.standardCode.trim(),'CURRICULUM_REVIEW_REQUIRED',409);need(row.revisions.length<50,'REVISION_LIMIT',409);
  const revision={id:id(),number:row.revisions.length+1,lesson:clone(row.draft),createdAt:this.now()};row.revisions.push(revision);row.version++;this.save();return clone(row);
 }
 library(actor){this.teacher(actor);return Object.values(this.data.lessons).filter(l=>l.ownerId===actor.id).map(clone);}
 classes(actor){this.teacher(actor);return Object.values(this.data.classes).filter(c=>c.ownerId===actor.id).map(clone);}
 start(actor,{classId,lessonId,revisionId=null,practice=false,mode='lesson'}){
  const row=this.owner(actor,classId),record=this.lessonOwner(actor,lessonId);const old=this.data.runs[row.currentRun];need(!old||old.status==='ended','RUN_ALREADY_ACTIVE',409);
  need(row.students.length>=2,'NEED_TWO_STUDENTS',409);need(Object.keys(this.data.runs).length<200,'RUN_ARCHIVE_LIMIT',409);
  const revision=revisionId?record.revisions.find(r=>r.id===revisionId):null;need(!revisionId||revision,'REVISION_NOT_FOUND',404);
  need(revision||(practice&&!this.proxy),'PUBLISHED_REVISION_REQUIRED',409);
  const lesson=clone(revision?revision.lesson:record.draft);try{Lessons.validate(lesson);}catch(e){throw new Fault(e.message,400);}need(!this.proxy||lesson.curriculum.reviewed,'CURRICULUM_REVIEW_REQUIRED',409);
  need(['lesson','explore'].includes(mode),'RUN_MODE_INVALID');need(mode!=='explore'||Spaces.bindingList(lesson).length||Spaces.hasWalkSurfaces(lesson),'INTERIOR_NOT_READY');
  const run={id:id(),classId,ownerId:actor.id,lessonId,revisionId:revision?.id||null,practice:!revision,lesson,status:'running',frozen:false,process:null,processResponses:{},createdAt:this.now(),pairs:[],actors:{},receipts:{},results:{}};
  row.students.forEach(s=>{run.actors[s.id]={id:s.id,name:s.name,x:0,y:Lessons.heightAt(lesson,0,0),z:0,heading:Math.PI,lastSeq:0,help:false};});
  for(let i=0;i<row.students.length;i+=2)run.pairs.push({id:id(),members:row.students.slice(i,i+2).map(s=>s.id),round:0,variants:[this.randomInt(16),this.randomInt(16)],status:'active',phase:lesson.subject==='english'?'checkpoint':lesson.subject==='social'?'guide':'work',message:'',work:[],attempts:0});
  if(mode==='explore'){run.mode='explore';for(const a of Object.values(run.actors))Object.assign(a,{spaceId:'outdoor',floorId:'ground',spaceEpoch:0});}
  run.worldHash=Lessons.worldFor(lesson).fingerprint;this.data.runs[run.id]=run;row.currentRun=run.id;this.save();return this.snapshot(actor,classId);
 }
 runFor(actor,classId,runId){this.classFor(actor,classId);const row=this.data.classes[classId],run=this.data.runs[row.currentRun];need(run&&run.id===runId&&run.status==='running','RUN_STALE',409);return run;}
 pairFor(run,actorId){const pair=run.pairs.find(p=>p.members.includes(actorId));need(pair,'PAIR_NOT_FOUND',409);return pair;}
 role(pair,actorId){if(pair.status==='complete')return 'complete';if(pair.members.length<2)return 'waiting';return pair.members[pair.round%2]===actorId?'navigator':'runner';}
 task(run,pair){return Tasks.taskFor(run.lesson,pair.variants?.[pair.round]??pair.round);}
 finish(run,pair){
  const key=pair.id+':'+pair.round;if(run.results[key])return;
  run.results[key]={pairId:pair.id,round:pair.round,navigator:pair.members[pair.round%2],runner:pair.members[(pair.round+1)%2],subject:run.lesson.subject,completedAt:this.now(),attempts:pair.attempts};
  if(pair.round===0){pair.round=1;pair.phase=run.lesson.subject==='english'?'checkpoint':run.lesson.subject==='social'?'guide':'work';pair.message='역할을 바꾸었어요.';pair.work=[];pair.attempts=0;for(const member of pair.members){const a=run.actors[member];a.x=0;a.y=Lessons.heightAt(run.lesson,0,0);a.z=0;a.heading=Math.PI;if(run.mode==='explore')SpacesRuntime.reset(this,run,a);this.moves.delete(run.id+':'+member);}}
  else pair.status='complete';
  this.save();
 }
 command(actor,input,tabId){
  need(actor.role==='student','STUDENT_REQUIRED',403);this.tab(actor,tabId);const run=this.runFor(actor,input.classId,input.runId);
  need(typeof input.requestId==='string'&&/^[A-Za-z0-9_-]{8,100}$/.test(input.requestId),'REQUEST_ID');
  const receiptKey=actor.id+':'+input.requestId;if(run.receipts[receiptKey])return clone(run.receipts[receiptKey]);
   if(input.action==='process_answer'){
    need(!run.frozen,'CLASS_FROZEN',409);
    need(run.process,'PROCESS_NOT_ACTIVE',409);
    need(typeof input.processId==='string'&&input.processId===run.process.processId,'PROCESS_MISMATCH',409);
    need(typeof input.stepId==='string'&&input.stepId===run.process.step.id,'STEP_MISMATCH',409);
    const answer=text(input.answer,500);
    const key=actor.id+':'+run.process.processId+':'+run.process.step.id;
    const responseItem={studentId:actor.id,studentName:actor.name,processId:run.process.processId,stepId:run.process.step.id,stepIndex:run.process.stepIndex,answer,submittedAt:this.now()};
    if(!run.processResponses)run.processResponses={};
    run.processResponses[key]=responseItem;
    const result={ok:true,submitted:true,response:clone(responseItem)};
    run.receipts[receiptKey]=clone(result);
    if(Object.keys(run.receipts).length>5000)delete run.receipts[Object.keys(run.receipts)[0]];
    this.save();
    return result;
   }
  if(run.mode==='explore'){let result;try{result=SpacesRuntime.command(this,run,actor,input);}catch(error){if(error.status===409)throw new Fault(error.message,409);throw error;}if(input.action!=='move'){run.receipts[receiptKey]=clone(result);if(Object.keys(run.receipts).length>5000)delete run.receipts[Object.keys(run.receipts)[0]];this.save();}return result;}
  const pair=this.pairFor(run,actor.id);need(input.round===pair.round,'ROUND_STALE',409);need(pair.members.length===2&&pair.status==='active','PAIR_NOT_ACTIVE',409);
  need(input.action==='help'||!run.frozen,'CLASS_FROZEN',409);const role=this.role(pair,actor.id),task=this.task(run,pair),a=run.actors[actor.id];let result={ok:true};
  if(input.action==='help'){a.help=true;this.save();}
  else if(input.action==='guide'){
   need(role==='navigator','NAVIGATOR_REQUIRED',403);
   if(task.kind==='route'||task.kind==='facility'){
    need(pair.phase==='guide'||pair.phase==='travel','GUIDE_NOT_READY',409);
    if(input.choice===task.choice){pair.phase='travel';pair.message=task.kind==='route'?task.prompt+' '+task.target.name+'(으)로 가요.':task.target.name+'(으)로 가요.';}
    else{pair.attempts++;result={ok:false,feedback:'표현이나 시설을 다시 확인해 보세요.'};}
   }else{
    const choice=text(input.choice,60);
    const allowed=task.kind==='voxels'?/^cell:[0-2],[0-2],[0-2]$/.test(choice):task.kind==='foodweb'?task.nodes.some(x=>task.nodes.some(y=>x!==y&&choice===x+'>'+y)):['north','south','east','west','left','right','forward'].includes(choice);
    need(allowed,'PHRASE_INVALID');pair.message=choice;
   }
   this.save();
  }else if(input.action==='move'){
   need(role==='runner'&&task.kind!=='program','RUNNER_REQUIRED',403);need(Number.isInteger(input.seq)&&input.seq>0,'SEQUENCE_INVALID');
   if(input.seq>a.lastSeq){
    const now=this.now(),key=run.id+':'+actor.id,last=this.moves.get(key)??now-100,dt=Math.min(Math.max((now-last)/1000,0),.25);this.moves.set(key,now);
    const dx=Number(input.x),dz=Number(input.z);need(Number.isFinite(dx)&&Number.isFinite(dz)&&Math.abs(dx)<=1&&Math.abs(dz)<=1,'MOVEMENT_INVALID');
    const length=Math.max(1,Math.hypot(dx,dz));let remaining=dt;
    const world=Lessons.worldFor(run.lesson),advance=to=>{
      if(run.lesson.schema===2&&Spaces.nearWalkSurface(run.lesson,world,a,to))Spaces.moveActor(run.lesson,world,a,to);
      else if(Lessons.canStep(run.lesson,a,to)){
        a.x=to.x;a.z=to.z;
        const surf=MapModule.roadSurfaceAt(world,to.x,to.z,a.y,run.lesson.closures);
        a.y=surf?surf.height:Lessons.heightAt(run.lesson,to.x,to.z);
        a.surfaceId=surf?surf.surfaceId:'ground';
      }
     };
     while(remaining>0){const step=Math.min(.025,remaining),x=a.x+dx/length*Core.SPEED*step,z=a.z+dz/length*Core.SPEED*step;advance({x,z:a.z});advance({x:a.x,z});remaining-=step;}
     const surf=MapModule.roadSurfaceAt(world,a.x,a.z,a.y,run.lesson.closures);
     if(surf){a.y=surf.height;a.surfaceId=surf.surfaceId;}
     else if(run.lesson.schema===2&&Spaces.nearWalkSurface(run.lesson,world,a,a)){a.y=Spaces.surfaceHeight(run.lesson,world,a);}
     else{a.y=Lessons.heightAt(run.lesson,a.x,a.z);a.surfaceId='ground';}
     if(dx||dz)a.heading=Math.atan2(dx,dz);a.lastSeq=input.seq;this.dirty=true;
    if(task.kind==='route'&&pair.phase==='checkpoint'&&Math.hypot(a.x-task.checkpoint.x,a.z-task.checkpoint.z)<1.25){pair.phase='guide';this.save();}
    if(['route','facility'].includes(task.kind)&&pair.phase==='travel'&&Math.hypot(a.x-task.target.x,a.z-task.target.z)<1.25)this.finish(run,pair);
   }
   result={ok:true,x:a.x,y:a.y,z:a.z,seq:a.lastSeq};
  }else if(input.action==='work'){
   need(role==='runner','RUNNER_REQUIRED',403);need(['voxels','foodweb'].includes(task.kind),'WORK_NOT_SUPPORTED');
   need(Array.isArray(input.work)&&input.work.length<=27&&new Set(input.work).size===input.work.length,'WORK_INVALID');
   const valid=task.kind==='voxels'?input.work.every(v=>typeof v==='string'&&/^[0-2],[0-2],[0-2]$/.test(v)):input.work.every(v=>task.nodes.some(x=>task.nodes.some(y=>x!==y&&v===x+'>'+y)));
   need(valid,'WORK_INVALID');pair.work=[...input.work];this.save();
  }else if(input.action==='submit'){
   need(role==='runner','RUNNER_REQUIRED',403);
   if(task.kind==='voxels'||task.kind==='foodweb'){
    const expected=task.kind==='voxels'?task.targetVoxels:task.edges;
    if(JSON.stringify([...pair.work].sort())===JSON.stringify([...expected].sort()))this.finish(run,pair);else{pair.attempts++;result={ok:false,feedback:'구성한 모양이나 연결을 다시 확인해 보세요.'};this.save();}
   }else if(task.kind==='program'){
    let executed;try{executed=Lessons.program(run.lesson,input.commands);}catch(e){throw new Fault(e.message);}
    if(Math.hypot(executed.x-task.target.x,executed.z-task.target.z)<.5){a.x=executed.x;a.y=executed.y;a.z=executed.z;this.finish(run,pair);}else{pair.attempts++;this.save();result={ok:false,feedback:'프로그램의 마지막 위치가 목표와 달라요.',trail:executed.trail};}
   }else throw new Fault('SUBMIT_NOT_SUPPORTED');
  }else throw new Fault('ACTION_INVALID');
  if(input.action!=='move'){run.receipts[receiptKey]=clone(result);if(Object.keys(run.receipts).length>5000)delete run.receipts[Object.keys(run.receipts)[0]];this.save();}
  return result;
 }
 control(actor,{classId,runId,action,studentId,partnerId,x,z,processId,stepIndex,dx,dz,seq}){
  this.owner(actor,classId);const run=this.runFor(actor,classId,runId);
  if(action==='freeze'){run.frozen=true;if(run.mode==='explore')for(const a of Object.values(run.actors)){delete a.pendingEntry;a.spaceEpoch=(a.spaceEpoch||0)+1;this.moves.delete(run.id+':'+a.id);}}else if(action==='resume')run.frozen=false;else if(action==='end'){run.status='ended';if(run.mode==='explore')for(const a of Object.values(run.actors))SpacesRuntime.reset(this,run,a);}
  else if(action==='gather'){for(const a of Object.values(run.actors)){if(run.mode==='explore')SpacesRuntime.reset(this,run,a);else{a.x=0;a.y=Lessons.heightAt(run.lesson,0,0);a.z=0;}}}
  else if(action==='teleport'){need(run.actors[studentId]&&Number.isFinite(x)&&Number.isFinite(z)&&Lessons.walkable(run.lesson,x,z),'TELEPORT_INVALID');run.actors[studentId].x=x;run.actors[studentId].y=Lessons.heightAt(run.lesson,x,z);run.actors[studentId].z=z;if(run.mode==='explore')SpacesRuntime.reset(this,run,run.actors[studentId],{x,z});}
  else if(action==='assign-pair'){
   need(studentId!==partnerId&&run.actors[studentId]&&run.actors[partnerId],'PAIR_SELECTION_INVALID');
   for(const member of [studentId,partnerId]){const old=this.pairFor(run,member);need(old.status==='complete'||old.members.length<2,'PAIR_BUSY',409);}
   for(const p of run.pairs)p.members=p.members.filter(member=>![studentId,partnerId].includes(member));run.pairs=run.pairs.filter(p=>p.members.length);
   run.pairs.push({id:id(),members:[studentId,partnerId],round:0,variants:[this.randomInt(16),this.randomInt(16)],status:'active',phase:run.lesson.subject==='english'?'checkpoint':run.lesson.subject==='social'?'guide':'work',message:'선생님이 새 짝을 배정했어요.',work:[],attempts:0});
   for(const member of [studentId,partnerId]){run.actors[member].x=0;run.actors[member].y=Lessons.heightAt(run.lesson,0,0);run.actors[member].z=0;if(run.mode==='explore')SpacesRuntime.reset(this,run,run.actors[member]);this.moves.delete(run.id+':'+member);}
  }
  else if(action==='ack-help'){need(run.actors[studentId],'STUDENT_NOT_FOUND');run.actors[studentId].help=false;}
  else if(action==='process_start'){
   need(typeof processId==='string'&&processId.length<=64,'PROCESS_ID_REQUIRED');
   const target=(run.lesson.processLessons||[]).find(p=>p.id===processId);
   need(target,'PROCESS_NOT_FOUND',404);
   run.process={processId:target.id,kind:target.kind,title:target.title,focus:clone(target.focus),stepIndex:0,stepCount:target.steps.length,step:clone(target.steps[0])};
  }
  else if(action==='process_step'){
   need(run.process,'PROCESS_NOT_ACTIVE',409);
   const target=(run.lesson.processLessons||[]).find(p=>p.id===run.process.processId);
   need(target,'PROCESS_NOT_FOUND',404);
   const idx=Number(stepIndex);
   need(Number.isInteger(idx)&&idx>=0&&idx<target.steps.length,'STEP_INDEX_INVALID');
   run.process.stepIndex=idx;
   run.process.step=clone(target.steps[idx]);
  }
  else if(action==='process_end'){
   run.process=null;
  }
  else if(action==='demo_start'){
   const world=Lessons.worldFor(run.lesson);
   const x0=Number.isFinite(Number(x))?Number(x):0, z0=Number.isFinite(Number(z))?Number(z):0;
   const surf0=MapModule.roadSurfaceAt(world,x0,z0,null,run.lesson.closures);
   const y0=surf0?surf0.height:Lessons.heightAt(run.lesson,x0,z0);
   run.teacherDemo={active:true,x:x0,y:y0,z:z0,surfaceId:surf0?surf0.surfaceId:'ground',heading:Math.PI,lastSeq:0,lastSeen:this.now()};
   this.moves.set(run.id+':teacher_demo',this.now()-100);
  }
  else if(action==='demo_move'){
   need(run.teacherDemo&&run.teacherDemo.active,'DEMO_NOT_ACTIVE',409);
   need(Number.isInteger(seq)&&seq>0,'SEQUENCE_INVALID');
   if(seq>run.teacherDemo.lastSeq){
    const now=this.now(),key=run.id+':teacher_demo',last=this.moves.get(key)??now-100,dt=Math.min(Math.max((now-last)/1000,.016),.25);
    this.moves.set(key,now);
    const mdx=Number(dx),mdz=Number(dz);
    need(Number.isFinite(mdx)&&Number.isFinite(mdz)&&Math.abs(mdx)<=1&&Math.abs(mdz)<=1,'MOVEMENT_INVALID');
    const length=Math.max(1,Math.hypot(mdx,mdz));let remaining=dt;
    const world=Lessons.worldFor(run.lesson);
    const advance=to=>{
     if(run.lesson.schema===2&&Spaces.nearWalkSurface(run.lesson,world,run.teacherDemo,to)){
      Spaces.moveActor(run.lesson,world,run.teacherDemo,to);
     }else if(Lessons.canStep(run.lesson,run.teacherDemo,to)){
      run.teacherDemo.x=to.x;run.teacherDemo.z=to.z;
      const surf=MapModule.roadSurfaceAt(world,to.x,to.z,run.teacherDemo.y,run.lesson.closures);
      run.teacherDemo.y=surf?surf.height:Lessons.heightAt(run.lesson,to.x,to.z);
      run.teacherDemo.surfaceId=surf?surf.surfaceId:'ground';
     }
    };
    while(remaining>0){
     const step=Math.min(.025,remaining),nx=run.teacherDemo.x+mdx/length*Core.SPEED*step,nz=run.teacherDemo.z+mdz/length*Core.SPEED*step;
     advance({x:nx,z:run.teacherDemo.z});advance({x:run.teacherDemo.x,z:nz});remaining-=step;
    }
    const surf=MapModule.roadSurfaceAt(world,run.teacherDemo.x,run.teacherDemo.z,run.teacherDemo.y,run.lesson.closures);
    if(surf){run.teacherDemo.y=surf.height;run.teacherDemo.surfaceId=surf.surfaceId;}
    else if(run.lesson.schema===2&&Spaces.nearWalkSurface(run.lesson,world,run.teacherDemo,run.teacherDemo)){
     run.teacherDemo.y=Spaces.surfaceHeight(run.lesson,world,run.teacherDemo);
    }else{
     run.teacherDemo.y=Lessons.heightAt(run.lesson,run.teacherDemo.x,run.teacherDemo.z);run.teacherDemo.surfaceId='ground';
    }
    if(mdx||mdz)run.teacherDemo.heading=Math.atan2(mdx,mdz);
    run.teacherDemo.lastSeq=seq;
    run.teacherDemo.lastSeen=this.now();
    this.dirty=true;
   }
  }
  else if(action==='demo_ping'||action==='demo_keepalive'){
   need(run.teacherDemo&&run.teacherDemo.active,'DEMO_NOT_ACTIVE',409);
   run.teacherDemo.lastSeen=this.now();
   this.dirty=true;
  }
  else if(action==='demo_reset'){
   need(run.teacherDemo&&run.teacherDemo.active,'DEMO_NOT_ACTIVE',409);
   const world=Lessons.worldFor(run.lesson);
   const surf=MapModule.roadSurfaceAt(world,0,0,null,run.lesson.closures);
   run.teacherDemo.x=0;run.teacherDemo.z=0;run.teacherDemo.y=surf?surf.height:Lessons.heightAt(run.lesson,0,0);
   run.teacherDemo.surfaceId=surf?surf.surfaceId:'ground';
   run.teacherDemo.heading=Math.PI;run.teacherDemo.lastSeen=this.now();
   this.dirty=true;
  }
  else if(action==='demo_stop'){
   if(run.teacherDemo)run.teacherDemo.active=false;
   this.dirty=true;
  }
  else throw new Fault('CONTROL_INVALID');this.save();return {ok:true};
 }
 snapshot(actor,classId){
  const row=this.classFor(actor,classId),run=this.data.runs[row.currentRun];
  if(run?.mode==='explore')for(const a of Object.values(run.actors))SpacesRuntime.recover(this,run,a);
  if(!run)return {actor:{id:actor.id,name:actor.name,role:actor.role},class:{id:row.id,title:row.title},run:null};
  const common={actor:{id:actor.id,name:actor.name,role:actor.role},class:{id:row.id,title:row.title},run:{id:run.id,status:run.status,frozen:run.frozen,practice:run.practice,lesson:clone(run.lesson),layers:{sea:true,cave:true},hash:run.worldHash||Lessons.worldFor(run.lesson).fingerprint,players:Object.values(run.actors).map(a=>({id:a.id,name:a.name,x:a.x,y:a.y??Lessons.heightAt(run.lesson,a.x,a.z),z:a.z,heading:a.heading,help:a.help,online:(this.connections.get(a.id)?.seen||0)>this.now()-15000})),completedRounds:Object.keys(run.results).length,totalRounds:Object.keys(run.results).length+run.pairs.filter(p=>p.members.length===2&&p.status==='active').reduce((sum,p)=>sum+2-p.round,0),process:run.process?clone(run.process):null,processLessons:clone(run.lesson.processLessons||[]),teacherDemo:(run.teacherDemo&&run.teacherDemo.active&&((run.teacherDemo.lastSeen||0)>this.now()-15000))?clone(run.teacherDemo):null}};
   if(run.teacherDemo&&run.teacherDemo.active&&((run.teacherDemo.lastSeen||0)<=this.now()-15000)){run.teacherDemo.active=false;this.dirty=true;}
  if(run.mode==='explore'){common.run.mode='explore';common.run.totalRounds=0;common.run.completedRounds=0;common.run.players=common.run.players.map(p=>({...p,...SpacesRuntime.location(run,run.actors[p.id])}));if(actor.role==='student')common.run.selfSequence=run.actors[actor.id].lastSeq;}
  if(actor.role==='teacher'){common.run.pairs=run.pairs.map(p=>({...clone(p),task:this.task(run,p)}));common.run.results=Object.values(run.results).map(clone);common.run.processResponses=Object.values(run.processResponses||{}).map(clone);return common;}
  common.run.lesson.curriculum.notes='';common.run.myProcessResponse=(run.process&&run.processResponses)?(clone(run.processResponses[actor.id+':'+run.process.processId+':'+run.process.step.id]||null)):null;const pair=this.pairFor(run,actor.id),role=this.role(pair,actor.id),task=this.task(run,pair);
  const mine={id:pair.id,round:pair.round,status:pair.status,role,phase:pair.phase,message:pair.message,partner:pair.members.find(x=>x!==actor.id),work:clone(pair.work),seq:run.actors[actor.id].lastSeq,kind:task.kind};
  // Private task data is constructed per recipient, never serialized with shared class state.
  if(role==='navigator')mine.task=clone(task);
  else if(task.kind==='route')mine.checkpoint=clone(task.checkpoint);
  else if(task.kind==='foodweb')mine.nodes=[...task.nodes];
  common.run.pair=mine;return common;
 }
}
module.exports={Classroom,Fault,password,checkPassword,hash};
