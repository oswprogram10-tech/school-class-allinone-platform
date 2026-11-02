'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os'),crypto=require('node:crypto');
const {Store}=require('../server/store.cjs'),{Classroom}=require('../server/classroom.cjs'),L=require('../src/lessons.js'),{verifyProxy}=require('../server/platform.cjs');
function fixture(subject='english',count=2,store=new Store(null,{memory:true})){
 let now=1000000000;const model=new Classroom(store,{randomInt:(()=>{let n=0;return ()=>n++%2;})(),now:()=>now}),registered=model.register({username:'teacher.one',name:'합성 교사 1',pass:'Synthetic-only-password-2026'}),teacher=registered.actor;
 const row=model.createClass(teacher,{title:'합성 학급',names:Array.from({length:count},(_,i)=>'합성 학생 '+(i+1))}),lesson=model.createLesson(teacher,L.defaultLesson(subject));
 const students=row.students.map(s=>model.join({classCode:row.code,studentCode:s.code}).actor);students.forEach((s,i)=>model.connect(s,'test-tab-'+i));
 const run=model.start(teacher,{classId:row.id,lessonId:lesson.id,practice:true}).run;
 let seq=0;
 const send=(student,action,extra={})=>{now+=100;const pair=model.data.runs[run.id].pairs.find(p=>p.members.includes(student.id));return model.command(student,{classId:row.id,runId:run.id,round:pair.round,action,requestId:crypto.randomUUID(),seq:++seq,...extra},'test-tab-'+students.indexOf(student));};
 return {model,teacher,row,lesson,students,run,send,registered,advance:ms=>now+=ms,now:()=>now};
}
function temp(){return fs.mkdtempSync(path.join(os.tmpdir(),'eduworld-test-'));}
function clean(directory){const absolute=path.resolve(directory);assert.equal(path.dirname(absolute),path.resolve(os.tmpdir()));assert.ok(path.basename(absolute).startsWith('eduworld-test-'));fs.rmSync(absolute,{recursive:true,force:true});}

test('class and lesson ownership are enforced across two teachers',()=>{
 const f=fixture(),invite=f.model.invite(f.teacher),second=f.model.register({username:'teacher.two',name:'합성 교사 2',pass:'Synthetic-only-password-2026'},invite.code).actor;
 assert.equal(f.model.classes(second).length,0);assert.equal(f.model.library(second).length,0);
 assert.throws(()=>f.model.owner(second,f.row.id),/CLASS_FORBIDDEN/);assert.throws(()=>f.model.lessonOwner(second,f.lesson.id),/LESSON_FORBIDDEN/);
 assert.throws(()=>f.model.control(f.students[0],{classId:f.row.id,runId:f.run.id,action:'freeze'}),/TEACHER_REQUIRED/);
 f.advance(28800001);assert.throws(()=>f.model.authenticate(f.registered.token),/SESSION_EXPIRED/);
});
test('student login derives identity from private roster code and fences duplicate tabs',()=>{
 const f=fixture();assert.throws(()=>f.model.join({classCode:f.row.code,studentCode:'wrong'}),/STUDENT_CODE_INVALID/);
 f.model.connect(f.students[1],'replacement-tab');assert.throws(()=>f.send(f.students[1],'move',{x:0,z:-1}),/TAB_REPLACED/);
 const old=f.model.join({classCode:f.row.code,studentCode:f.row.students[0].code});f.model.join({classCode:f.row.code,studentCode:f.row.students[0].code});assert.throws(()=>f.model.authenticate(old.token),/SESSION_EXPIRED/);
});
test('same-tab recovery restores a lost lease and cannot replace a newer tab',()=>{
 const f=fixture(),student=f.students[0],original='test-tab-0';
 assert.throws(()=>f.model.connect(student,'older-tab',{recover:true}),/TAB_REPLACED/);
 assert.equal(f.model.connections.get(student.id).tabId,original);
 f.model.connections.clear();
 assert.deepEqual(f.model.connect(student,original,{recover:true}),{tabId:original,recovered:true});
 assert.doesNotThrow(()=>f.model.tab(student,original));
 assert.throws(()=>f.model.connect(student,'bad-recovery-flag',{recover:'true'}),/CONNECT_RECOVERY_INVALID/);
});
test('draft conflict, immutable published revision, and immutable active lesson',()=>{
 const f=fixture();assert.throws(()=>f.model.publish(f.teacher,f.lesson.id,1),/CURRICULUM_REVIEW_REQUIRED/);
 const copy=L.clone(f.lesson.draft);copy.seed=99;copy.curriculum.reviewed=true;copy.curriculum.standardCode='SYNTHETIC-TEST-ONLY';const updated=f.model.saveLesson(f.teacher,f.lesson.id,copy,1);
 assert.throws(()=>f.model.saveLesson(f.teacher,f.lesson.id,copy,1),/EDIT_CONFLICT/);
 const published=f.model.publish(f.teacher,f.lesson.id,updated.version);assert.equal(published.revisions.length,1);
 copy.seed=123;f.model.saveLesson(f.teacher,f.lesson.id,copy,published.version);
 assert.equal(f.model.data.runs[f.run.id].lesson.seed,731204);assert.equal(f.model.lessonOwner(f.teacher,f.lesson.id).revisions[0].lesson.seed,99);
});
test('world validation rejects a disconnected destination and invalid imported assets',()=>{
 const lesson=L.defaultLesson();lesson.closures=[{a:{x:0,z:-12},b:{x:0,z:0}},{a:{x:0,z:-12},b:{x:0,z:-24}},{a:{x:0,z:-12},b:{x:-12,z:-12}},{a:{x:0,z:-12},b:{x:12,z:-12}}];
 assert.throws(()=>L.validate(lesson),/DESTINATION_UNREACHABLE/);
 const bad=L.defaultLesson();bad.assets.push({type:'building',x:0,z:0});assert.throws(()=>L.validate(bad),/ASSET_PLACEMENT/);
 const one=L.validate(L.defaultLesson()),two=L.validate(L.defaultLesson());assert.equal(L.worldFor(one).fingerprint,L.worldFor(two).fingerprint);
});
test('private objectives are delivered only to the assigned navigator',()=>{
 const f=fixture('math',4);const nav=f.model.snapshot(f.students[0],f.row.id),runner=f.model.snapshot(f.students[1],f.row.id),other=f.model.snapshot(f.students[2],f.row.id);
 assert.ok(nav.run.pair.task.targetVoxels);assert.equal(runner.run.pair.task,undefined);assert.equal(runner.run.pairs,undefined);assert.equal(runner.run.results,undefined);assert.notEqual(nav.run.pair.id,other.run.pair.id);
 assert.equal(JSON.stringify(runner).includes('targetVoxels'),false);
});
test('English checkpoint, server arrival, role swap, and both-role completion',()=>{
 const f=fixture();const pair=f.model.data.runs[f.run.id].pairs[0];
 for(let round=0;round<2;round++){
  const nav=f.students[round],runner=f.students[1-round],task=f.model.task(f.model.data.runs[f.run.id],pair);
  assert.throws(()=>f.send(nav,'move',{x:1,z:0}),/RUNNER_REQUIRED/);assert.throws(()=>f.send(runner,'guide',{choice:task.choice}),/NAVIGATOR_REQUIRED/);
  f.model.control(f.teacher,{classId:f.row.id,runId:f.run.id,action:'teleport',studentId:runner.id,x:task.checkpoint.x,z:task.checkpoint.z});f.send(runner,'move',{x:0,z:0});assert.equal(pair.phase,'guide');
  assert.equal(f.send(nav,'guide',{choice:'back'}).ok,false);assert.equal(f.send(nav,'guide',{choice:task.choice}).ok,true);
  f.model.control(f.teacher,{classId:f.row.id,runId:f.run.id,action:'teleport',studentId:runner.id,x:task.target.x,z:task.target.z});f.send(runner,'move',{x:0,z:0});
 }
 assert.equal(pair.status,'complete');const results=Object.values(f.model.data.runs[f.run.id].results);assert.equal(results.length,2);assert.notEqual(results[0].navigator,results[1].navigator);assert.equal(new Set(results.map(r=>r.runner)).size,2);
});
test('untrusted movement cannot set absolute pose, exceed speed, or cross a closed road',()=>{
 const f=fixture(),runner=f.students[1],a=f.model.data.runs[f.run.id].actors[runner.id];
 assert.throws(()=>f.send(runner,'move',{x:999,z:999}),/MOVEMENT_INVALID/);
 f.send(runner,'move',{x:1,z:0,delta:100000,position:{x:1000,z:1000}});assert.ok(a.x<=.541&&a.x>=0);
 f.advance(1000000);const old=a.x;f.send(runner,'move',{x:1,z:0});assert.ok(a.x-old<=1.351);
 const run=f.model.data.runs[f.run.id];run.lesson.closures=[{a:{x:0,z:0},b:{x:-12,z:0}}];f.model.control(f.teacher,{classId:f.row.id,runId:f.run.id,action:'gather'});for(let i=0;i<80;i++)f.send(runner,'move',{x:-1,z:0});assert.ok(a.x> -2.3&&a.x<-.5,'server collision stops before the closed-road barrier');
});
test('math construction is checked on the server and completion retries are idempotent',()=>{
 const f=fixture('math'),pair=f.model.data.runs[f.run.id].pairs[0],runner=f.students[1];f.send(runner,'work',{work:['0,0,0']});assert.equal(f.send(runner,'submit').ok,false);
 const task=f.model.task(f.model.data.runs[f.run.id],pair);f.send(runner,'work',{work:task.targetVoxels});const requestId=crypto.randomUUID(),input={classId:f.row.id,runId:f.run.id,round:0,requestId,action:'submit'};
 const first=f.model.command(runner,input,'test-tab-1'),retry=f.model.command(runner,input,'test-tab-1');assert.deepEqual(retry,first);assert.equal(Object.keys(f.model.data.runs[f.run.id].results).length,1);assert.equal(pair.round,1);
 f.model.control(f.teacher,{classId:f.row.id,runId:f.run.id,action:'end'});assert.throws(()=>f.model.command(runner,input,'test-tab-1'),/RUN_STALE/);
});
test('science rejects reversed food relations, then completes two different rounds',()=>{
 const f=fixture('science'),run=f.model.data.runs[f.run.id],pair=run.pairs[0];
 for(let round=0;round<2;round++){const runner=f.students[1-round],task=f.model.task(run,pair);f.send(runner,'work',{work:task.edges.map(e=>e.split('>').reverse().join('>'))});assert.equal(f.send(runner,'submit').ok,false);f.send(runner,'work',{work:task.edges});f.send(runner,'submit');}
 assert.equal(pair.status,'complete');assert.equal(Object.keys(run.results).length,2);
});
test('safety program rejects blocked routes and cannot claim completion by moving',()=>{
 const f=fixture('safety'),run=f.model.data.runs[f.run.id],pair=run.pairs[0];assert.throws(()=>f.send(f.students[1],'move',{x:1,z:0}),/RUNNER_REQUIRED/);
 assert.equal(f.send(f.students[1],'submit',{commands:['forward']}).ok,false);f.send(f.students[1],'submit',{commands:['left','forward']});f.send(f.students[0],'submit',{commands:['right','forward']});assert.equal(pair.status,'complete');
 const lesson=L.defaultLesson('safety');lesson.closures=[{a:{x:0,z:0},b:{x:-12,z:0}}];assert.throws(()=>L.program(lesson,['left','forward']),/UNSAFE_ROUTE/);
});
test('social mission validates a facility function before server arrival',()=>{
 const f=fixture('social'),pair=f.model.data.runs[f.run.id].pairs[0],run=f.model.data.runs[f.run.id];assert.equal(f.send(f.students[0],'guide',{choice:'museum'}).ok,false);f.send(f.students[0],'guide',{choice:'library'});
 const target=f.model.task(run,pair).target;f.model.control(f.teacher,{classId:f.row.id,runId:f.run.id,action:'teleport',studentId:f.students[1].id,x:target.x,z:target.z});f.send(f.students[1],'move',{x:0,z:0});assert.equal(pair.round,1);
});
test('freeze, help, gather, restart and backup recovery preserve class progress',()=>{
 const directory=temp();let store=new Store(directory);try{
  const f=fixture('math',2,store),pair=f.model.data.runs[f.run.id].pairs[0];f.send(f.students[1],'work',{work:f.model.task(f.model.data.runs[f.run.id],pair).targetVoxels});f.send(f.students[1],'submit');
  f.model.control(f.teacher,{classId:f.row.id,runId:f.run.id,action:'freeze'});assert.throws(()=>f.send(f.students[0],'move',{x:1,z:0}),/CLASS_FROZEN/);f.send(f.students[0],'help');assert.equal(f.model.data.runs[f.run.id].actors[f.students[0].id].help,true);
  f.model.control(f.teacher,{classId:f.row.id,runId:f.run.id,action:'gather'});store.save();store.close();store=new Store(directory);
  const restored=new Classroom(store,{randomInt:(()=>{let n=0;return ()=>n++%2;})(),now:f.now});assert.equal(restored.data.runs[f.run.id].pairs[0].round,1);assert.equal(Object.keys(restored.data.runs[f.run.id].results).length,1);assert.throws(()=>restored.tab(f.students[0],'test-tab-0'),/CONNECT_REQUIRED/);restored.connect(f.students[0],'test-tab-0');assert.equal(restored.snapshot(f.students[0],f.row.id).run.pair.role,'runner');
  store.save();store.save();store.close();fs.writeFileSync(path.join(directory,'state.json'),'{broken');store=new Store(directory);assert.equal(store.recovered,true);assert.equal(store.data.runs[f.run.id].pairs[0].round,1);
  assert.throws(()=>new Store(directory),/DATA_DIRECTORY_LOCKED/);
 }finally{store.close();clean(directory);}
});
test('platform signatures enforce game, class, role, path and expiry',()=>{
 const options={secret:'synthetic-proxy-secret-only',instance:'test-instance',scope:{class_id:'class-a'}},now=1000000000;
 const sign=claim=>{const encoded=Buffer.from(JSON.stringify(claim)).toString('base64url');return encoded+'.'+crypto.createHmac('sha256',options.secret).update(encoded).digest('hex');};
 const base={game:'eduworld-3d',instance:'test-instance',scope:{class_id:'class-a'},role:'student',actor_id:'s1',method:'POST',path:'/api/control',expires:now/1000+20};
 assert.equal(verifyProxy({method:'POST',url:'/api/control',headers:{'x-classroom-proxy':sign(base)}},options,now).role,'student');
 for(const change of [{expires:now/1000-1},{scope:{class_id:'class-b'}},{path:'/api/state'},{role:'admin'},{game:'other'}])assert.equal(verifyProxy({method:'POST',url:'/api/control',headers:{'x-classroom-proxy':sign({...base,...change})}},options,now),null);
});
test('a failed durable write rolls state back instead of acknowledging uncommitted progress',()=>{
 const directory=temp(),store=new Store(directory);let original=fs.renameSync;
 try{store.data.classes.example={id:'example',ownerId:'synthetic'};store.save();fs.renameSync=(from,to)=>{if(to===store.filename){const error=Error('synthetic disk failure');error.code='EACCES';throw error;}return original(from,to);};store.data.classes.uncommitted={id:'uncommitted'};assert.throws(()=>store.save(),/STATE_WRITE_FAILED/);assert.equal(store.data.classes.uncommitted,undefined);assert.ok(store.data.classes.example);}
 finally{fs.renameSync=original;store.close();clean(directory);}
});

test('private task variants and generators do not enter student shared state',()=>{
 const f=fixture('math'),nav=f.model.snapshot(f.students[0],f.row.id),runner=f.model.snapshot(f.students[1],f.row.id);
 assert.ok(nav.run.pair.task.targetVoxels.length);assert.equal(runner.run.pair.variants,undefined);assert.equal(runner.run.pair.task,undefined);assert.equal(L.taskFor,undefined);
 const clientSource=fs.readFileSync(path.join(__dirname,'../src/lessons.js'),'utf8');assert.doesNotMatch(clientSource,/targetVoxels|function taskFor/);
});

test('odd-sized classes can assign a waiting student after another pair completes without deleting results',()=>{
 const f=fixture('math',3),run=f.model.data.runs[f.run.id];assert.equal(f.model.snapshot(f.students[2],f.row.id).run.pair.role,'waiting');
 assert.throws(()=>f.model.control(f.teacher,{classId:f.row.id,runId:f.run.id,action:'assign-pair',studentId:f.students[2].id,partnerId:f.students[0].id}),/PAIR_BUSY/);
 for(let round=0;round<2;round++){const pair=run.pairs[0],runner=f.students[(round+1)%2];f.send(runner,'work',{work:f.model.task(run,pair).targetVoxels});f.send(runner,'submit');}
 f.model.control(f.teacher,{classId:f.row.id,runId:f.run.id,action:'assign-pair',studentId:f.students[2].id,partnerId:f.students[0].id});
 assert.equal(f.model.snapshot(f.students[2],f.row.id).run.pair.role,'navigator');assert.equal(f.model.snapshot(f.students[1],f.row.id).run.pair.role,'complete');assert.equal(Object.keys(run.results).length,2);assert.equal(f.model.snapshot(f.teacher,f.row.id).run.totalRounds,4);
});

test('server derives elevation from terrain, ignores client height, and preserves immutable terrain snapshots',()=>{
 const f=fixture(),runner=f.students[1],run=f.model.data.runs[f.run.id];f.send(runner,'move',{x:1,z:0,y:99999});const a=run.actors[runner.id];assert.equal(a.y,L.heightAt(run.lesson,a.x,a.z));assert.notEqual(a.y,99999);assert.ok(a.y>0);
 const draft=L.clone(f.lesson.draft);draft.map.relief='ridge';f.model.saveLesson(f.teacher,f.lesson.id,draft,1);assert.equal(run.lesson.map.relief,'hills');f.model.control(f.teacher,{classId:f.row.id,runId:f.run.id,action:'gather'});assert.equal(a.y,L.heightAt(run.lesson,0,0));
});
