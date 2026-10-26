'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),crypto=require('node:crypto'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const L=require('../src/lessons.js'),S=require('../src/spaces.js'),A=require('../src/assets.js'),M=require('../src/map.js');
const {Store}=require('../server/store.cjs'),{Classroom}=require('../server/classroom.cjs'),{serverFixture}=require('./helpers.cjs');
const ROOT=path.resolve(__dirname,'..');
function fixture(count=2,customStore=null,customInput=null){
 let now=100000;const model=new Classroom(customStore||new Store(null,{memory:true}),{now:()=>now,randomInt:()=>0});
 const teacher=model.register({username:'entry.teacher',name:'합성 교사',pass:'Entry-synthetic-password-only'}).actor;
 const row=model.createClass(teacher,{title:'합성 출입 학급',names:Array.from({length:count},(_,i)=>'합성 학생 '+i)});
 const input=customInput||S.pilot(L.defaultLesson(),L.validate),lesson=model.createLesson(teacher,input);
 const students=row.students.map(s=>model.join({classCode:row.code,studentCode:s.code}).actor);students.forEach((s,i)=>model.connect(s,'entry-test-tab-'+i));
 const run=model.start(teacher,{classId:row.id,lessonId:lesson.id,practice:true,mode:'explore'}).run,raw=model.data.runs[run.id];
 function send(i,action,data={}){now+=100;const a=raw.actors[students[i].id];return model.command(students[i],{classId:row.id,runId:run.id,requestId:crypto.randomUUID(),action,spaceEpoch:a.spaceEpoch,seq:a.lastSeq+1,...data},'entry-test-tab-'+i);}
 function outside(i,which=0){const r=S.resolve(input,input.interiors.bindings[which].instanceId),a=raw.actors[students[i].id];Object.assign(a,r.outside,{y:0,spaceId:'outdoor'});return r;}
 function enter(i,which=0){const r=outside(i,which),prepared=send(i,'enter_prepare',{instanceId:r.asset.id});send(i,'enter_commit',{token:prepared.token});return r;}
 return{model,teacher,row,lesson,input,students,run,raw,send,outside,enter,advance:ms=>now+=ms};
}
test('entry data is optional, versioned, deterministic and copied without altering legacy lessons',()=>{
 const legacy=L.defaultLesson(),raw=JSON.stringify(legacy),hash=L.worldFor(legacy).fingerprint;
 const checked=L.validate(legacy);assert.equal(JSON.stringify(legacy),raw);assert(!('interiors' in checked));assert.equal(L.worldFor(checked).fingerprint,hash);
 const p=S.pilot(legacy,L.validate),again=S.pilot(legacy,L.validate);assert.deepEqual(p,again);assert.equal(p.interiors.bindings.length,3);
 assert.throws(()=>L.validate({...p,interiorsVersion:7}),/INTERIORS_VERSION_INVALID/);
 assert.throws(()=>L.validate({...p,interiors:{bindings:[{...p.interiors.bindings[0],profileId:'unknown'}]}}),/INTERIORS_INVALID/);
 const changed=JSON.parse(JSON.stringify(p));changed.interiors.bindings[0].approach[0].x+=.05;assert.notEqual(L.worldFor(changed).fingerprint,L.worldFor(p).fingerprint);
});
test('all rotations and scales share Three Y-axis transforms, including non-square buildings',()=>{
 const T=require('../vendor/three.min.js');
 for(const rotation of [0,45,90,180,315])for(const scale of [.4,1,2.5]){
  const asset={x:12,z:-7,rotation,scale},point={x:.6,z:2.35};const world=S.transform(asset,point),matrix=new T.Matrix4().compose(new T.Vector3(asset.x,0,asset.z),new T.Quaternion().setFromEuler(new T.Euler(0,rotation*Math.PI/180,0)),new T.Vector3(scale,scale,scale)),expected=new T.Vector3(point.x,0,point.z).applyMatrix4(matrix);
  assert(Math.abs(world.x-expected.x)<.00006);assert(Math.abs(world.z-expected.z)<.00006);const back=S.local(asset,world);assert(Math.abs(back.x-point.x)<.0002);assert(Math.abs(back.z-point.z)<.0002);
 }
});
test('authored access corridors connect roads and reject off-road, water, blocked and mismatched routes',()=>{
 const lesson=S.pilot(L.defaultLesson(),L.validate),world=L.worldFor(lesson),b=lesson.interiors.bindings[0],r=S.resolve(lesson,b.instanceId);
 assert(S.outdoorWalkable(lesson,world,r.outside.x,r.outside.z));
 const bad=JSON.parse(JSON.stringify(lesson.interiors));bad.bindings[0].approach[0]={x:1e8,z:1e8};assert.throws(()=>S.normalize(lesson,bad,1,world),/INTERIOR_ACCESS/);
 const mismatch=JSON.parse(JSON.stringify(lesson.interiors));mismatch.bindings[0].profileId='pilot-home';assert.throws(()=>S.normalize(lesson,mismatch,1,world),/INTERIOR_ASSET_MISMATCH/);
 const flooded=M.generate(lesson.seed,lesson.map);M.attachWater(flooded,{rivers:[],lakes:[{x:r.outside.x,z:r.outside.z,radius:2,shape:'round'}]});assert.throws(()=>S.normalize(lesson,lesson.interiors,1,flooded),/INTERIOR_ACCESS/);
 for(const b of lesson.interiors.bindings){const r=S.resolve(lesson,b.instanceId);assert(!S.outdoorWalkable(lesson,world,r.asset.x,r.asset.z));}
});
test('all actors may explore; entry is prepared then committed and does not finish a lesson round',()=>{
 const f=fixture(),a=f.raw.actors[f.students[0].id];assert.equal(f.model.role(f.raw.pairs[0],a.id),'navigator');
 assert.doesNotThrow(()=>f.send(0,'move',{x:1,z:0}));const r=f.outside(0),before=a.spaceEpoch;
 const p=f.send(0,'enter_prepare',{instanceId:r.asset.id});assert.equal(a.spaceId,'outdoor');assert.equal(a.spaceEpoch,before);
 f.send(0,'enter_commit',{token:p.token});assert.equal(a.spaceId,r.spaceId);assert.equal(a.spaceEpoch,before+1);assert(S.interiorWalkable(r.profile,a.x,a.z));assert.equal(f.raw.pairs[0].round,0);assert.equal(Object.keys(f.raw.results).length,0);
 const snap=f.model.snapshot(f.students[0],f.row.id);assert.equal(snap.run.mode,'explore');assert.equal(snap.run.totalRounds,0);assert(snap.run.players[0].locationName.includes('1층'));assert(!JSON.stringify(snap.run.players).includes(p.token));
});
test('remote entry, wrong token, stale epoch, expired load and cancelled load never enter',()=>{
 const f=fixture(),a=f.raw.actors[f.students[0].id],binding=f.input.interiors.bindings[0];
 assert.throws(()=>f.send(0,'enter_prepare',{instanceId:binding.instanceId}),/ENTRANCE_TOO_FAR/);
 const r=f.outside(0),p=f.send(0,'enter_prepare',{instanceId:r.asset.id});
 assert.throws(()=>f.send(0,'enter_commit',{token:'wrong'}),/ENTRY_EXPIRED/);assert.equal(a.spaceId,'outdoor');
 f.send(0,'enter_cancel',{token:p.token});assert.throws(()=>f.send(0,'enter_commit',{token:p.token}),/ENTRY_EXPIRED/);
 const p2=f.send(0,'enter_prepare',{instanceId:r.asset.id});f.advance(12001);assert.throws(()=>f.send(0,'enter_commit',{token:p2.token}),/ENTRY_EXPIRED/);
 assert.equal(a.spaceId,'outdoor');assert.throws(()=>f.send(0,'move',{x:0,z:1,spaceEpoch:99}),/SPACE_STALE/);
});
test('duplicate commits are idempotent and delayed outdoor movement cannot move an indoor actor',()=>{
 const f=fixture(),r=f.outside(0),a=f.raw.actors[f.students[0].id],p=f.send(0,'enter_prepare',{instanceId:r.asset.id}),epoch=a.spaceEpoch;
 const requestId=crypto.randomUUID(),first=f.send(0,'enter_commit',{token:p.token,requestId});const position={x:a.x,z:a.z,epoch:a.spaceEpoch};
 assert.deepEqual(f.send(0,'enter_commit',{token:p.token,requestId,spaceEpoch:epoch}),first);assert.equal(a.spaceEpoch,position.epoch);
 assert.throws(()=>f.send(0,'move',{x:1,z:0,spaceEpoch:epoch,seq:1000}),/SPACE_STALE/);assert.equal(a.x,position.x);assert.equal(a.z,position.z);
});
test('30 actors share one building with valid spawns; other building instances stay distinct',()=>{
 const f=fixture(30);for(let i=0;i<30;i++)f.enter(i,i===29?1:0);
 const s=f.model.snapshot(f.teacher,f.row.id);assert.equal(s.run.players.length,30);const entry=S.resolve(f.input,f.input.interiors.bindings[0].instanceId);
 assert.equal(s.run.players.filter(a=>a.spaceId===entry.spaceId).length,29);
 for(const a of s.run.players){const r=S.bySpace(f.input,a.spaceId);assert(S.interiorWalkable(r.profile,a.x,a.z));}
 assert.equal(s.run.players[0].spaceId,s.run.players[1].spaceId);assert.notEqual(s.run.players[0].spaceId,s.run.players[29].spaceId);
 const started=performance.now();let commands=0;for(let tick=0;tick<12;tick++)for(let i=0;i<30;i++){if(i%3===0&&tick===0){f.send(i,'return_to_entry');f.send(i,'exit');}f.send(i,'move',{x:tick<6?1:-1,z:0});commands++;}
 const latest=f.model.snapshot(f.teacher,f.row.id);assert.equal(latest.run.players.filter(a=>a.spaceId==='outdoor').length,10);for(const a of latest.run.players){const r=S.bySpace(f.input,a.spaceId);assert(r?S.interiorWalkable(r.profile,a.x,a.z):S.outdoorWalkable(f.input,L.worldFor(f.input),a.x,a.z));}
 console.log('ENTRY_SYNTHETIC_MOVEMENT '+JSON.stringify({actors:30,indoor:20,outdoor:10,movementCommands:commands,elapsedMs:Math.round(performance.now()-started),physicalDevices:0}));
 const row2=f.model.createClass(f.teacher,{title:'다른 합성 학급',names:['가','나']});assert.throws(()=>f.model.command(f.students[0],{classId:row2.id,runId:f.run.id,requestId:crypto.randomUUID(),action:'exit'},'entry-test-tab-0'),/CLASS_FORBIDDEN/);
});
test('indoor walls and furniture stop repeated movement; exits return to the same safe outside point',()=>{
 const f=fixture(),r=f.enter(1),a=f.raw.actors[f.students[1].id];
 for(let i=0;i<100;i++)f.send(1,'move',{x:1,z:0});assert(S.interiorWalkable(r.profile,a.x,a.z));assert(a.x<r.profile.width/2-S.RADIUS);
 assert.throws(()=>f.send(1,'exit'),/EXIT_TOO_FAR/);f.send(1,'return_to_entry');assert(S.interiorWalkable(r.profile,a.x,a.z));
 f.send(1,'exit');assert.equal(a.spaceId,'outdoor');assert.equal(a.x,r.outside.x);assert.equal(a.z,r.outside.z);assert.equal(a.y,L.heightAt(f.input,a.x,a.z));
});
test('two copies of the same house have separate shared interiors',()=>{
 const input=S.pilot(L.defaultLesson(),L.validate),house=input.assets.find(a=>a.assetId==='glb:cottage');input.assets.push({...house,id:'second-house-instance',x:6,z:18,rotation:180});input.interiors=S.connect(input,L.worldFor(input),'second-house-instance','pilot-home');
 const f=fixture(2,null,L.validate(input)),index=input.interiors.bindings.findIndex(b=>b.instanceId===house.id),other=input.interiors.bindings.findIndex(b=>b.instanceId==='second-house-instance');f.enter(0,index);f.enter(1,other);
 const players=f.model.snapshot(f.teacher,f.row.id).run.players;assert.notEqual(players[0].spaceId,players[1].spaceId);assert.equal(S.bySpace(input,players[0].spaceId).profile.id,S.bySpace(input,players[1].spaceId).profile.id);
});
test('failed durable entry commit rolls back location and receipt together, then retries safely',t=>{
 const dir=fs.mkdtempSync(path.join(require('node:os').tmpdir(),'eduworld-entry-write-')),store=new Store(dir),filename=store.filename;t.after(()=>{store.filename=filename;store.close();fs.rmSync(dir,{recursive:true,force:true});});
 const f=fixture(2,store),r=f.outside(0),p=f.send(0,'enter_prepare',{instanceId:r.asset.id}),requestId=crypto.randomUUID();store.filename=path.join(dir,'missing-directory','state.json');assert.throws(()=>f.send(0,'enter_commit',{token:p.token,requestId}),/STATE_WRITE_FAILED/);store.filename=filename;
 const a=store.data.runs[f.run.id].actors[f.students[0].id];assert.equal(a.spaceId,'outdoor');assert.equal(a.pendingEntry.token,p.token);
 const data={classId:f.row.id,runId:f.run.id,action:'enter_commit',token:p.token,requestId,spaceEpoch:a.spaceEpoch};const response=f.model.command(f.students[0],data,'entry-test-tab-0');assert.equal(response.spaceId,r.spaceId);
 const restored=new Store(null,{memory:true});restored.restore(store.export());const model=new Classroom(restored,{now:()=>100000});model.connect(f.students[0],'new-entry-tab');assert.deepEqual(model.command(f.students[0],data,'new-entry-tab'),response);
});
test('freeze invalidates pending entry; gather, individual return, end and reconnect retain consistent locations',()=>{
 const f=fixture(),r=f.outside(0),p=f.send(0,'enter_prepare',{instanceId:r.asset.id}),a=f.raw.actors[f.students[0].id],epoch=a.spaceEpoch;
 f.model.control(f.teacher,{classId:f.row.id,runId:f.run.id,action:'freeze'});assert.throws(()=>f.send(0,'enter_commit',{token:p.token,spaceEpoch:epoch}),/CLASS_FROZEN/);
 f.model.control(f.teacher,{classId:f.row.id,runId:f.run.id,action:'resume'});assert.throws(()=>f.send(0,'enter_commit',{token:p.token}),/ENTRY_EXPIRED/);
 f.enter(0);const exported=f.model.store.export(),store=new Store(null,{memory:true});store.restore(exported);const restored=new Classroom(store);restored.connect(f.students[0],'restored-tab');assert(restored.snapshot(f.students[0],f.row.id).run.players[0].spaceId.startsWith('interior:'));
 f.enter(1,1);f.model.control(f.teacher,{classId:f.row.id,runId:f.run.id,action:'teleport',studentId:a.id,x:0,z:0});assert.equal(a.spaceId,'outdoor');
 f.enter(0);f.model.control(f.teacher,{classId:f.row.id,runId:f.run.id,action:'gather'});assert(Object.values(f.raw.actors).every(a=>a.spaceId==='outdoor'&&a.x===0&&a.z===0));
 f.enter(0);f.model.control(f.teacher,{classId:f.row.id,runId:f.run.id,action:'end'});assert.equal(a.spaceId,'outdoor');
});
test('pilot GLBs parse through the actual loader and have a genuinely open doorway',()=>{
 const T=require('../vendor/three.min.js'),context={THREE:T,console,TextDecoder,ArrayBuffer,DataView,Uint8Array,Uint16Array,Uint32Array,Float32Array,Math,JSON};context.globalThis=context;
 vm.runInNewContext(fs.readFileSync(path.join(ROOT,'src/glb-loader.js'),'utf8'),context);
 for(const p of Object.values(S.PROFILES)){
  const raw=fs.readFileSync(path.join(ROOT,p.glb)),model=context.EduGLBLoader.parse(raw.buffer.slice(raw.byteOffset,raw.byteOffset+raw.byteLength));
  assert.equal(model.extras.profileId,p.id);assert.equal(model.meshes.length,p.boxes.length);
  const ray=new T.Raycaster(new T.Vector3(0,1.3,p.depth/2+1),new T.Vector3(0,0,-1));
  const hits=ray.intersectObjects(model.scene.children,true);assert(hits.every(hit=>hit.point.z<p.depth/2-.2));
  assert(model.meshes.some(mesh=>mesh.parent.name==='wall-north'&&mesh.parent.userData.gltfExtras.collision===true));
  model.meshes.forEach(m=>{m.geometry.dispose();m.material.dispose();});
 }
});
test('interior cache stays bounded, releases resources, aborts loads, and frames portrait rooms',async()=>{
 const T=require('../vendor/three.min.js'),context={THREE:T,EduSpaces:S,console,TextDecoder,ArrayBuffer,DataView,Uint8Array,Uint16Array,Uint32Array,Float32Array,Math,JSON,AbortController,setTimeout,clearTimeout};context.window=context;context.globalThis=context;
 vm.runInNewContext(fs.readFileSync(path.join(ROOT,'src/glb-loader.js'),'utf8'),context);
 context.EduGLBLoader={...context.EduGLBLoader};let geometryDisposed=0,materialDisposed=0,loaded=0;
 context.EduGLBLoader.load=async url=>{loaded++;const raw=fs.readFileSync(path.join(ROOT,url)),m=context.EduGLBLoader.parse(raw.buffer.slice(raw.byteOffset,raw.byteOffset+raw.byteLength));for(const mesh of m.meshes){mesh.geometry.addEventListener('dispose',()=>geometryDisposed++);mesh.material.addEventListener('dispose',()=>materialDisposed++);}return m;};
 vm.runInNewContext(fs.readFileSync(path.join(ROOT,'src/interior-view.js'),'utf8'),context);
 const view=new context.EduInteriorView(),lesson=S.pilot(L.defaultLesson(),L.validate);
 const host={state:{run:{lesson,players:[]}},width:390,height:500,yaw:0,tilt:.9,zoom:.45,renderer:{render(){}}};
 for(let cycle=0;cycle<4;cycle++)for(const binding of lesson.interiors.bindings){const r=S.resolve(lesson,binding.instanceId);await view.prepare(r.profile.id);view.frame(host,r.spaceId,.016);assert(view.cache.size<=2);for(const aspect of [390/500,1280/720])for(const yaw of [0,Math.PI/2,Math.PI,4.7]){host.width=500*aspect;host.yaw=yaw;view.frame(host,r.spaceId,.016);for(const x of [-r.profile.width/2,r.profile.width/2])for(const y of [0,r.profile.height])for(const z of [-r.profile.depth/2,r.profile.depth/2]){const v=new T.Vector3(x,y,z).project(view.camera);assert(Math.abs(v.x)<1&&Math.abs(v.y)<1,'room corner clipped');}}}
 assert(geometryDisposed>0&&materialDisposed>0&&loaded>3);view.dispose();assert.equal(view.cache.size,0);assert.equal(geometryDisposed,materialDisposed);
 let signal;context.EduGLBLoader.load=(_url,options)=>new Promise((_,reject)=>{signal=options.signal;signal.addEventListener('abort',()=>reject(Object.assign(Error('cancelled'),{name:'AbortError'})));});
 const pendingView=new context.EduInteriorView(),p1=pendingView.prepare('pilot-home'),p2=pendingView.prepare('pilot-home');assert.equal(p1,p2);pendingView.dispose();assert(signal.aborted);await assert.rejects(p1);assert.equal(pendingView.cache.size,0);
});
test('HTTP entry state is authoritative and new runtime/assets are served by the existing server',async t=>{
 const f=await serverFixture(t,{lessonInput:S.pilot(L.defaultLesson(),L.validate)});
 await f.teacher.post('control',{classId:f.row.id,runId:f.run.id,action:'end'});
 const start=await f.teacher.post('start',{classId:f.row.id,lessonId:f.lesson.id,practice:true,mode:'explore'});assert.equal(start.status,200);
 const run=f.app.model.data.runs[start.value.run.id],student=f.students[0],a=run.actors[f.row.students[0].id],r=S.resolve(run.lesson,run.lesson.interiors.bindings[0].instanceId);Object.assign(a,r.outside);
 const send=(action,data={})=>student.post('command',{classId:f.row.id,runId:run.id,action,requestId:crypto.randomUUID(),spaceEpoch:a.spaceEpoch,...data});
 const stale=await send('enter_prepare',{instanceId:r.asset.id,spaceEpoch:999});assert.equal(stale.status,409);assert.equal(stale.value.error,'SPACE_STALE');
 const p=await send('enter_prepare',{instanceId:r.asset.id});assert.equal(p.status,200);const committed=await send('enter_commit',{token:p.value.token});assert.equal(committed.status,200);
 const state=await student.call('state?classId='+f.row.id);assert.equal(state.value.run.players[0].spaceId,r.spaceId);
 for(const url of ['src/spaces.js','src/interior-view.js','src/entry-controls.js','src/entry-editor.js',r.profile.glb]){const response=await fetch(f.base+'/'+url);assert.equal(response.status,200,url);}
});
