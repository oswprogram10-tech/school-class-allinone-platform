'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const {serverFixture,Client}=require('./helpers.cjs'),{createApplication}=require('../server.cjs'),{Store}=require('../server/store.cjs'),L=require('../src/lessons.js');
test('HTTP entry uses private student codes, scoped cookies and denied teacher commands',async t=>{
 const f=await serverFixture(t);const outsider=new Client(f.base);assert.equal((await outsider.call('classes')).status,401);
 assert.equal((await outsider.post('join',{classCode:f.row.code,studentCode:'wrong'})).status,401);
 const student=f.students[0];assert.equal((await student.post('control',{classId:f.row.id,runId:f.run.id,action:'freeze'})).status,403);
 const other=(await f.teacher.post('classes',{title:'다른 합성 학급',names:['A','B']})).value;assert.equal((await student.call('state?classId='+other.id)).status,403);
 assert.ok(Object.keys(student.cookies).some(k=>k.includes(student.student)));assert.equal((await student.call('me')).value.actor.role,'student');
});
test('HTTP rejects forged origins, missing request headers, oversized bodies and source-file access',async t=>{
 const f=await serverFixture(t);
 assert.equal((await fetch(f.base+'/api/control',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'})).status,403);
 assert.equal((await f.teacher.post('classes',{title:'X',names:['a','b']},{Origin:'https://not-allowed.example'})).status,403);
 assert.equal((await f.teacher.post('lessons',{title:'x'.repeat(70000)})).status,413);
 for(const route of ['/server.cjs','/server/store.cjs','/data/state.json','/vendor/THREE_LICENSE.txt','/%252e%252e/server.cjs'])assert.equal((await fetch(f.base+route)).status,404);
 const page=await fetch(f.base+'/room.html');assert.equal(page.status,200);assert.match(page.headers.get('Content-Security-Policy'),/script-src 'self'/);
 for(const route of ['/src/student.js','/src/teacher.js','/src/terrain.js','/src/view.js','/src/room.js','/performance.html'])assert.equal((await fetch(f.base+route)).status,200);
});
test('HTTP editor rejects conflicts, isolates ownership and preserves running snapshots',async t=>{
 const f=await serverFixture(t),invite=(await f.teacher.post('invites',{})).value.code,second=new Client(f.base);
 assert.equal((await second.post('register',{username:'teacher.two',name:'다른 합성 교사',pass:'Synthetic-only-password-2026',invite})).status,200);
 assert.equal((await second.call('lessons/'+f.lesson.id)).status,403);
 const lesson=L.clone(f.lesson.draft);lesson.title='새 초안';lesson.seed=999;
 assert.equal((await f.teacher.call('lessons/'+f.lesson.id,{method:'PUT',data:{expectedVersion:1,lesson}})).status,200);
 assert.equal((await f.teacher.call('lessons/'+f.lesson.id,{method:'PUT',data:{expectedVersion:1,lesson}})).status,409);
 const running=(await f.teacher.call('state?classId='+f.row.id)).value;assert.equal(running.run.lesson.seed,731204);
 const worksheet=await fetch(f.base+'/api/worksheet?lessonId='+f.lesson.id,{headers:{Cookie:Object.entries(f.teacher.cookies).map(([k,v])=>k+'='+v).join('; ')}});assert.equal(worksheet.status,200);assert.match(await worksheet.text(),/학습지/);
});
test('SSE snapshots keep private goals out of the runner and fence a replaced tab',async t=>{
 const f=await serverFixture(t),nav=await f.students[0].stream(f.row.id),runner=await f.students[1].stream(f.row.id);t.after(async()=>{await nav.close();await runner.close();});
 const [one,two]=await Promise.all([nav.first,runner.first]);assert.ok(one.run.pair.task.target);assert.equal(two.run.pair.task,undefined);assert.equal(two.run.pairs,undefined);
 const old=f.students[1].tabId;f.students[1].tabId=crypto.randomUUID();await f.students[1].post('connect',{tabId:f.students[1].tabId});
 assert.equal((await f.students[1].call('state?classId='+f.row.id,{headers:{'X-EduWorld-Tab':old}})).value.error,'TAB_REPLACED');
});
test('ended-run and expired credentials are rejected over HTTP',async t=>{
 let now=1000000000;const f=await serverFixture(t,{options:{now:()=>now}});
 await f.teacher.post('control',{classId:f.row.id,runId:f.run.id,action:'end'});
 const result=await f.students[1].post('command',{classId:f.row.id,runId:f.run.id,round:0,requestId:crypto.randomUUID(),action:'move',seq:1,x:0,z:-1});assert.equal(result.value.error,'RUN_STALE');
 now+=14400001;assert.equal((await f.students[0].call('me')).status,401);
});
test('proxy HTTP mode accepts only signed platform identity and keeps student commands scoped',async t=>{
 const proxy={secret:'synthetic-platform-secret-only',instance:'fixture-instance',scope:{class_id:'platform-class'}};
 const app=createApplication({store:new Store(null,{memory:true}),proxy});await app.listen(0);t.after(()=>app.close());const base='http://127.0.0.1:'+app.server.address().port;
 async function request(role,actor,path,method='GET',data,change={}){const claim={game:'eduworld-3d',instance:proxy.instance,scope:proxy.scope,expires:Date.now()/1000+20,role,actor_id:actor,display_name:actor,method,path,...change},encoded=Buffer.from(JSON.stringify(claim)).toString('base64url'),signature=crypto.createHmac('sha256',proxy.secret).update(encoded).digest('hex');const response=await fetch(base+path,{method,headers:{'X-Classroom-Proxy':encoded+'.'+signature,'X-EduWorld-Request':'1',...(data?{'Content-Type':'application/json'}:{})},...(data?{body:JSON.stringify(data)}:{})});return {status:response.status,value:await response.json()};}
 assert.equal((await fetch(base+'/api/me')).status,401);assert.equal((await request('teacher','t1','/api/me')).status,200);assert.equal((await request('student','s1','/api/me')).value.actor.role,'student');
 assert.equal((await request('student','s1','/api/control','POST',{classId:'platform-class',runId:'none',action:'end'})).status,403);
 assert.equal((await request('student','s1','/api/me','GET',null,{scope:{class_id:'other'}})).status,401);
 assert.equal((await request('student','s1','/api/me','GET',null,{expires:Date.now()/1000-1})).status,401);
});

test('HTTP restart keeps sessions, round progress and duplicate receipts, then reconnects tabs',async t=>{
 const fs=require('node:fs'),os=require('node:os'),path=require('node:path');const directory=fs.mkdtempSync(path.join(os.tmpdir(),'eduworld-test-http-'));
 let app=createApplication({dataDir:directory,setupToken:'synthetic-restart-setup'}),port;
 t.after(async()=>{if(app)await app.close();const resolved=path.resolve(directory);assert.equal(path.dirname(resolved),path.resolve(os.tmpdir()));assert.ok(path.basename(resolved).startsWith('eduworld-test-'));fs.rmSync(resolved,{recursive:true,force:true});});
 await app.listen(0);port=app.server.address().port;const base='http://127.0.0.1:'+port,teacher=new Client(base,{keepAlive:false});
 assert.equal((await teacher.post('register',{username:'restart.teacher',name:'합성 복구 교사',pass:'Synthetic-only-password-2026'},{'X-Setup-Token':'synthetic-restart-setup'})).status,200);
 const row=(await teacher.post('classes',{title:'복구 학급',names:['합성 1','합성 2']})).value,lesson=(await teacher.post('lessons',L.defaultLesson('math'))).value;
 const students=[];for(const entry of row.students){const client=new Client(base,{keepAlive:false});client.student=(await client.post('join',{classCode:row.code,studentCode:entry.code})).value.actor.id;await client.post('connect',{tabId:client.tabId});students.push(client);}
 const run=(await teacher.post('start',{classId:row.id,lessonId:lesson.id,practice:true})).value.run,privateState=(await students[0].call('state?classId='+row.id)).value;
 const command={classId:row.id,runId:run.id,round:0,requestId:crypto.randomUUID(),action:'work',work:privateState.run.pair.task.targetVoxels};assert.equal((await students[1].post('command',command)).status,200);
 const completion={...command,requestId:crypto.randomUUID(),action:'submit'};assert.equal((await students[1].post('command',completion)).status,200);
 await app.close();app=null;app=createApplication({dataDir:directory});await app.listen(port);
 assert.equal((await students[0].call('state?classId='+row.id)).value.error,'CONNECT_REQUIRED');
 const oldTab=students[0].tabId,recovered=await students[0].post('connect',{tabId:oldTab,recover:true});assert.equal(recovered.status,200);assert.equal(recovered.value.recovered,true);
 const newTab=crypto.randomUUID();assert.equal((await students[0].post('connect',{tabId:newTab})).status,200);const staleRecovery=await students[0].post('connect',{tabId:oldTab,recover:true});assert.equal(staleRecovery.status,409);assert.equal(staleRecovery.value.error,'TAB_REPLACED');students[0].tabId=newTab;
 const secondRecovery=await students[1].post('connect',{tabId:students[1].tabId,recover:true});assert.equal(secondRecovery.status,200);assert.equal(secondRecovery.value.recovered,true);
 const restored=(await students[0].call('state?classId='+row.id)).value;assert.equal(restored.run.id,run.id);assert.equal(restored.run.pair.round,1);assert.equal(restored.run.pair.role,'runner');assert.equal((await students[1].post('command',completion)).status,200);
 assert.equal((await teacher.call('state?classId='+row.id)).value.run.results.length,1);
});
