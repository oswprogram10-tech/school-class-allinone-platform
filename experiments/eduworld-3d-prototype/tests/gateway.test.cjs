'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os'),http=require('node:http'),crypto=require('node:crypto');
const {runtimeFiles,addRuntime,findGlb}=require('../integration/registry.js'),L=require('../src/lessons.js');
const source=path.resolve(__dirname,'..'),repo=path.resolve(source,'../..');
const listen=server=>new Promise((resolve,reject)=>{server.once('error',reject);server.listen(0,'127.0.0.1',()=>resolve(server.address().port));});
test('nested future GLB assets are discovered for the next package',t=>{
 const fixture=fs.mkdtempSync(path.join(os.tmpdir(),'eduworld-glb-list-'));
 t.after(()=>fs.rmSync(fixture,{recursive:true,force:true}));
 const assets=path.join(fixture,'assets');fs.mkdirSync(path.join(assets,'future','set'),{recursive:true});
 fs.writeFileSync(path.join(assets,'future','set','next.glb'),'glTF');
 fs.writeFileSync(path.join(assets,'future','set','notes.txt'),'ignore');
 assert.deepEqual(findGlb(assets,fixture),['assets/future/set/next.glb']);
});
test('runtime registration fixture accepts both baseline and integrated gateway source',()=>{
 const source=fs.readFileSync(path.join(repo,'cloud/games_runtime.js'),'utf8');
 const integrated=addRuntime(source);
 assert.equal((integrated.match(/'eduworld-3d':\{port:13866/g)||[]).length,1);
 assert.equal((integrated.match(/if\(engine\.id==='eduworld-3d'\)return raw;/g)||[]).length,1);
});
test('actual Thinkgrow gateway fixture: teacher + two students, scopes, replay, checkpoint restart',{timeout:60000},async t=>{
 const repository=path.resolve(source,'../..');
 const fixture=fs.mkdtempSync(path.join(os.tmpdir(),'eduworld-gateway-test-'));
 const gameRoot=path.join(fixture,'experiments','eduworld-3d-prototype');fs.mkdirSync(path.join(fixture,'cloud'),{recursive:true});
 for(const name of runtimeFiles){const destination=path.join(gameRoot,name);fs.mkdirSync(path.dirname(destination),{recursive:true});fs.copyFileSync(path.join(source,name),destination);}
 fs.writeFileSync(path.join(fixture,'cloud','games_runtime.js'),addRuntime(fs.readFileSync(path.join(repository,'cloud','games_runtime.js'),'utf8')));
 fs.copyFileSync(path.join(repository,'cloud','server_game_gateway.js'),path.join(fixture,'cloud','server_game_gateway.js'));
 const {createGateway}=require(path.join(fixture,'cloud','games_runtime.js'));
 const secret='synthetic-gateway-internal-only-'+crypto.randomUUID(),sessions=new Map(),tickets=new Map(),snapshots=new Map();let revoked=false;
 for(const [token,role,actorId]of [['teacher-ticket','teacher','teacher-a'],['student-1-ticket','student','student-a'],['student-2-ticket','student','student-b']])tickets.set(token,{role,actor_id:actorId,class_id:'fixture-class',display_name:'합成 '+actorId});
 const backend=http.createServer(async(req,res)=>{try{
  assert.equal(req.headers.authorization,'Bearer '+secret);let raw='';for await(const part of req)raw+=part;const data=JSON.parse(raw),action=req.url.split('/').pop();let value;
  if(action==='exchange'){const ticket=tickets.get(data.token);if(!ticket){res.writeHead(401);return res.end(JSON.stringify({error:'Ticket expired or reused'}));}tickets.delete(data.token);const session=crypto.randomUUID();sessions.set(session,ticket);value={game_id:'eduworld-3d',class_id:ticket.class_id,entry:ticket.role==='teacher'?'/teacher.html':'/student.html',session};}
  else if(action==='authorize'||action==='lease'){const current=sessions.get(data.session);if(!current||revoked){res.writeHead(401);return res.end(JSON.stringify({error:'Session expired'}));}value=action==='authorize'?{game_id:'eduworld-3d',...current}:{fence:1,state:data.load?snapshots.get(current.class_id)||null:null};}
  else if(action==='checkpoint'){snapshots.set(data.class_id,data.state);value={saved:true};}
  else{res.writeHead(404);return res.end('{}');}res.writeHead(200,{'Content-Type':'application/json'});res.end(JSON.stringify(value));
 }catch(error){res.writeHead(500);res.end(JSON.stringify({error:error.message}));}});
 const backendPort=await listen(backend),origin='http://127.0.0.1:19876',hosting='https://fixture-host.invalid';let gateway,base;
 const start=async()=>{gateway=createGateway({backendPort,secret,origin,hostingOrigin:hosting});base='http://127.0.0.1:'+await listen(gateway.server);};
 t.after(async()=>{if(gateway)await gateway.close();await new Promise(resolve=>backend.close(resolve));const absolute=path.resolve(fixture);assert.equal(path.dirname(absolute),path.resolve(os.tmpdir()));assert.ok(path.basename(absolute).startsWith('eduworld-gateway-test-'));fs.rmSync(absolute,{recursive:true,force:true});});
 await start();const prefix='/play/eduworld-3d/class/fixture-class';
 async function enter(ticket){const response=await fetch(base+'/engine-launch',{method:'POST',headers:{Origin:hosting,'Content-Type':'application/x-www-form-urlencoded'},body:'token='+ticket,redirect:'manual'});assert.equal(response.status,303);return response.headers.get('set-cookie').split(';')[0];}
 const teacher=await enter('teacher-ticket'),one=await enter('student-1-ticket'),two=await enter('student-2-ticket');
 assert.equal((await fetch(base+'/engine-launch',{method:'POST',headers:{Origin:hosting,'Content-Type':'application/x-www-form-urlencoded'},body:'token=teacher-ticket',redirect:'manual'})).status,401);
 async function call(cookie,route,{method='GET',data,tab}={}){const response=await fetch(base+prefix+route,{method,headers:{Cookie:cookie,Origin:origin,'X-EduWorld-Request':'1',...(tab?{'X-EduWorld-Tab':tab}:{}),...(data?{'Content-Type':'application/json'}:{})},...(data?{body:JSON.stringify(data)}:{})});return {status:response.status,value:await response.json()};}
 const html=await fetch(base+prefix+'/teacher.html',{headers:{Cookie:teacher}});assert.equal(html.status,200);assert.equal((await html.text()).includes('src/teacher.js'),true);
 await call(teacher,'/api/me');await call(one,'/api/me');await call(two,'/api/me');
 assert.equal((await fetch(base+'/play/eduworld-3d/class/other-class/api/me',{headers:{Cookie:teacher}})).status,401);
 const lesson=L.defaultLesson('math');lesson.curriculum.reviewed=true;lesson.curriculum.standardCode='SYNTHETIC-GATEWAY-TEST';
 const created=(await call(teacher,'/api/lessons',{method:'POST',data:lesson})).value,published=(await call(teacher,'/api/lessons/'+created.id+'/publish',{method:'POST',data:{expectedVersion:1}})).value;
 const started=await call(teacher,'/api/start',{method:'POST',data:{classId:'fixture-class',lessonId:created.id,revisionId:published.revisions[0].id}});assert.equal(started.status,200);const runId=started.value.run.id;
 await call(one,'/api/connect',{method:'POST',data:{tabId:'gateway-student-one'}});await call(two,'/api/connect',{method:'POST',data:{tabId:'gateway-student-two'}});
 const nav=(await call(one,'/api/state?classId=fixture-class',{tab:'gateway-student-one'})).value,runner=(await call(two,'/api/state?classId=fixture-class',{tab:'gateway-student-two'})).value;
 assert.ok(nav.run.pair.task.targetVoxels);assert.equal(runner.run.pair.task,undefined);
 assert.equal((await call(two,'/api/control',{method:'POST',data:{classId:'fixture-class',runId,action:'end'}})).status,403);
 const body={classId:'fixture-class',runId,round:0};
 assert.equal((await call(two,'/api/command',{method:'POST',tab:'gateway-student-two',data:{...body,requestId:crypto.randomUUID(),action:'work',work:nav.run.pair.task.targetVoxels}})).status,200);
 const submission={...body,requestId:crypto.randomUUID(),action:'submit'};await call(two,'/api/command',{method:'POST',tab:'gateway-student-two',data:submission});await call(two,'/api/command',{method:'POST',tab:'gateway-student-two',data:submission});
 const before=(await call(teacher,'/api/state?classId=fixture-class')).value;assert.equal(before.run.completedRounds,1);
 await gateway.close();gateway=null;assert.ok(snapshots.has('fixture-class'));await start();await call(teacher,'/api/me');await call(one,'/api/connect',{method:'POST',data:{tabId:'gateway-student-one'}});
 const restored=(await call(one,'/api/state?classId=fixture-class',{tab:'gateway-student-one'})).value;assert.equal(restored.run.id,runId);assert.equal(restored.run.pair.round,1);assert.equal(restored.run.pair.role,'runner');assert.equal(restored.run.completedRounds,1);
 revoked=true;assert.equal((await call(teacher,'/api/me')).status,401);
});
