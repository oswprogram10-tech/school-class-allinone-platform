'use strict';
// Actual bundled engine processes; synthetic bridge only. Never contacts Firebase.
const {test}=require('node:test'),assert=require('node:assert/strict'),http=require('node:http');
const {createGateway,route,childHeaders,rewriteHtml}=require('../cloud/games_runtime');
const WebSocket=require('../교사용_프로그램/pico/node_modules/ws');
const listen=server=>new Promise(resolve=>server.listen(0,'127.0.0.1',()=>resolve(server.address().port)));
test('gateway rejects traversals and strips bearer/cookies/forged proxy headers',()=>{
 for(const path of ['/play/pico/../secrets','/play/pico/%252e%252e/a','/play/pico/%5csecrets'])assert.throws(()=>route(path));
 assert.equal(route('/play/unknown/index.html'),null);
 assert.equal(route('/play/pico/student.html?group=1').upstream,'/student.html?group=1');
 const h=childHeaders({method:'GET',headers:{cookie:'private',authorization:'Bearer private','x-classroom-proxy':'forged','x-forwarded-host':'evil'}},
 {port:13000,id:'donut',instance:'synthetic',scope:{class_id:'synthetic-class'},secret:'s'.repeat(32)},{role:'student',actor_id:'synthetic-student'},'/api/status');
 assert.equal(h.cookie,undefined);assert.equal(h.authorization,undefined);assert.equal(h['x-forwarded-host'],undefined);
 assert.notEqual(h['x-classroom-proxy'],'forged');
 assert.match(rewriteHtml('<head></head><img src="/image.png">',{id:'pico',port:13500,scope:{class_id:'synthetic-class'}},'https://synthetic.invalid','https://synthetic-host.invalid'),/src="\/play\/pico\/class\/synthetic-class\/image.png"/);
});
test('actual bundled engines: admission, role boundaries, snapshot and restart',{timeout:120000},async()=>{
 const origin='http://127.0.0.1:19876',secret='synthetic-internal-'.repeat(3),states=new Map(),classes=new Map();let revoked=false,currentRun='synthetic-run';
 process.env.THINKGROW_MAX_GAME_ENGINES='8';
 const fixture=http.createServer(async(req,res)=>{
  assert.equal(req.headers.authorization,'Bearer '+secret);let raw='';for await(const part of req)raw+=part;
  const p=JSON.parse(raw),action=req.url.split('/').pop();let result;
  if(action==='resource-asset'){
   assert.equal(p.game_id,'eduworld-3d');
   if(revoked){res.writeHead(403,{'Content-Type':'application/json'});res.end(JSON.stringify({error:'revoked'}));return;}
   if(p.path!=='/assets/model.glb'){res.writeHead(404,{'Content-Type':'application/json'});res.end(JSON.stringify({error:'not declared'}));return;}
   const bytes=Buffer.from('synthetic model bytes');
   res.writeHead(200,{'Content-Type':'model/gltf-binary','Content-Length':String(p.head?0:bytes.length),'X-Resource-Content-Length':String(bytes.length),'Cache-Control':'private, max-age=300','ETag':'"synthetic"','X-Content-Type-Options':'nosniff'});
   if(!p.head)res.end(bytes);else res.end();return;
  }
  if(action==='exchange'){
   const classId=p.token==='class-b-token'?'synthetic-class-b':'synthetic-class';
   const session=classId==='synthetic-class-b'?'class-b-teacher':'teacher-session';classes.set(session,classId);
   result={game_id:'pico',class_id:classId,entry:'/dashboard',session};
  }
  else if(action==='authorize'||action==='lease'){
   if(revoked){res.writeHead(403);res.end(JSON.stringify({error:'revoked'}));return;}
   const classId=classes.get(p.session)||'synthetic-class',scopeKey=p.game_id+'__'+classId+'__'+currentRun+'__'+p.engine_revision;
   result=action==='lease'?{fence:1,run_id:currentRun,engine_revision:p.engine_revision,state:p.load?states.get(scopeKey)||null:null}:
    {run_id:currentRun,game_id:p.game_id,class_id:classId,role:p.session==='student-session'?'student':'teacher',actor_id:p.session==='student-session'?'synthetic-student':'synthetic-teacher',display_name:'합성 시험'};
  }else if(action==='renew_lease'){result={fence:1};}else if(action==='checkpoint'){states.set(p.game_id+'__'+p.class_id+'__'+p.run_id+'__'+p.engine_revision,p.state);result={saved:true};}
  else throw Error('Unexpected bridge action');
  res.writeHead(200,{'Content-Type':'application/json'});res.end(JSON.stringify(result));
 });
 const backendPort=await listen(fixture);let gateway;
 const start=async()=>{gateway=createGateway({backendPort,secret,origin,hostingOrigin:'https://synthetic.invalid'});return 'http://127.0.0.1:'+await listen(gateway.server);};
 const entries={alley8:['/teacher/','/student/'],donut:['/teacher.html','/student.html'],pico:['/dashboard','/student.html'],'edu-runner-3d':['/teacher.html','/'],'eduworld-3d':['/teacher.html','/student.html']};
 const classId='synthetic-class';
 const request=(base,id,path,role='teacher',extra={},cid=classId)=>fetch(base+'/play/'+id+'/class/'+cid+path,{headers:{cookie:'tg_engine_'+id+'_'+cid+'='+role+'-session',origin},...extra});
 const savedState=(id,run='synthetic-run')=>[...states].find(([key])=>key.startsWith(id+'__synthetic-class__'+run+'__'))?.[1];
 const sockets=[];
 const open=async(base,id,path,role,cid=classId)=>{const ws=new WebSocket(base.replace('http:','ws:')+'/play/'+id+'/class/'+cid+path,{headers:{Cookie:'tg_engine_'+id+'_'+cid+'='+role+'-session',Origin:origin}});sockets.push(ws);await new Promise((resolve,reject)=>{ws.once('open',resolve);ws.once('error',reject);});return ws;};
 const receive=(ws,filter)=>new Promise((resolve,reject)=>{const timer=setTimeout(()=>{ws.off('message',listener);reject(Error('Game packet timeout'));},5000);const listener=raw=>{const value=JSON.parse(raw);if(filter(value)){clearTimeout(timer);ws.off('message',listener);resolve(value);}};ws.on('message',listener);});
 try{
  let base=await start();
  assert.equal((await fetch(base+'/internal/engines/authorize')).status,404);
  assert.equal((await fetch(base+'/engine-launch')).status,405);
  assert.equal((await fetch(base+'/engine-launch',{method:'POST',headers:{origin:'https://evil.invalid'},body:'token=synthetic'})).status,403);
  const launch=await fetch(base+'/engine-launch',{method:'POST',headers:{origin:'https://synthetic.invalid','Content-Type':'application/x-www-form-urlencoded'},body:'token=synthetic',redirect:'manual'});
  assert.equal(launch.status,303);assert.equal(launch.headers.get('location'),'/play/pico/class/synthetic-class/dashboard');
  assert.match(launch.headers.get('set-cookie'),/HttpOnly; SameSite=Lax; Path=\/play\/pico\/class\/synthetic-class\//);
  const launchB=await fetch(base+'/engine-launch',{method:'POST',headers:{origin:'https://synthetic.invalid','Content-Type':'application/x-www-form-urlencoded'},body:'token=class-b-token',redirect:'manual'});
  assert.equal(launchB.headers.get('location'),'/play/pico/class/synthetic-class-b/dashboard');
  for(const [id,[teacher,student]]of Object.entries(entries)){
   assert.equal((await fetch(base+'/play/'+id+'/class/'+classId+teacher)).status,401,id+' anonymous');
   const response=await request(base,id,teacher);assert.equal(response.status,200,id+' teacher');
   const html=await response.text();
   if(id==='eduworld-3d'){
    const catalog=await request(base,id,'/assets/asset-catalog.json','teacher');
    assert.equal(catalog.status,200,'signed base-package asset catalog remains available');
    assert.match(await catalog.text(),/models|assets|format/i);
    const asset=await request(base,id,'/assets/model.glb','teacher');
    assert.equal(asset.status,200);assert.equal(await asset.text(),'synthetic model bytes');
    assert.equal(asset.headers.get('cache-control'),'private, max-age=300');
    const head=await request(base,id,'/assets/model.glb','teacher',{method:'HEAD'});
    assert.equal(head.status,200);assert.equal(head.headers.get('content-length'),'21');
    assert.equal((await fetch(base+'/play/eduworld-3d/class/'+classId+'/assets/model.glb')).status,401);
    const missing=await request(base,id,'/assets/not-in-release.glb','teacher');assert.equal(missing.status,404);
   }
   if(id==='eduworld-3d'){assert.match(html,/id="thinkgrow-teacher-exit"/,id+' teacher exit');assert.match(html,/<script src="src\/teacher\.js"/);assert.match(html,/href="classroom\.css"/);}
   else {assert.match(html,/ClassroomGamePublicOrigin/,id+' bootstrap');assert.match(html,/"class_id":"synthetic-class"/,id+' class bootstrap');}
   const pupil=await request(base,id,student,'student');assert.equal(pupil.status,200,id+' student');
   const pupilHtml=await pupil.text();if(id==='eduworld-3d')assert.match(pupilHtml,/id="thinkgrow-student-exit"/,id+' student exit');
   if(!['edu-runner-3d','eduworld-3d'].includes(id))assert.equal((await request(base,id,teacher,'student')).status,403,id+' student teacher denial');
  }
  const created=await request(base,'donut','/api/room/create','teacher',{method:'POST',headers:{cookie:'tg_engine_donut_synthetic-class=teacher-session',origin,'Content-Type':'application/json'},body:JSON.stringify({title:'합성 복구 시험'})});
  const room=await created.json();assert.equal(created.status,200);assert.equal(room.success,true);
  const teacher=await open(base,'alley8','/ws/teacher','teacher');let response=receive(teacher,m=>m.type==='server_info');teacher.send(JSON.stringify({type:'teacher_init'}));const info=await response;
  const pupil=await open(base,'alley8','/ws/student','student');response=receive(pupil,m=>m.type==='join_ok');pupil.send(JSON.stringify({type:'student_join',roomCode:info.roomCode,name:'forged-name'}));const joined=await response;
  assert.equal(joined.sessionId,'synthetic-student');pupil.send(JSON.stringify({type:'progress_update',stage:3,status:'playing',attempts:2}));
  await new Promise(resolve=>setTimeout(resolve,100));pupil.close();
  const rejoined=await open(base,'alley8','/ws/student','student');response=receive(rejoined,m=>m.type==='join_ok');rejoined.send(JSON.stringify({type:'student_join',roomCode:info.roomCode}));assert.equal((await response).progress.stage,3,'disconnect preserves own progress');
  const picoTeacher=await open(base,'pico','/','teacher');response=receive(picoTeacher,m=>m.event==='INIT_DASHBOARD_STATE');picoTeacher.send(JSON.stringify({event:'REGISTER_TEACHER_DASHBOARD'}));const dashboard=await response;
  const picoStudent=await open(base,'pico','/','student');response=receive(picoStudent,m=>m.event==='ERROR');picoStudent.send(JSON.stringify({event:'START_STAGE_COMMAND',groupId:1}));assert.match((await response).message,/교사/);
  response=receive(picoStudent,m=>m.event==='JOIN_GROUP_SUCCESS');picoStudent.send(JSON.stringify({event:'JOIN_GROUP_REQUEST',groupId:1,joinCode:dashboard.joinCodes[1],studentName:'forged-name'}));assert.equal((await response).studentName,'합성 시험');
  const picoClassB=await fetch(base+'/play/pico/class/synthetic-class-b/dashboard',{headers:{cookie:'tg_engine_pico_synthetic-class-b=class-b-teacher',origin}});assert.equal(picoClassB.status,200,'same engine in second class');
  const secondHtml=await picoClassB.text();assert.match(secondHtml,/"class_id":"synthetic-class-b"/);
  const picoBEngine=gateway.engines.get('pico__synthetic-class-b'),picoAEngine=gateway.engines.get('pico__synthetic-class');
  assert.ok(picoBEngine&&picoAEngine);assert.notEqual(picoAEngine.port,picoBEngine.port,'per-class engine processes use isolated ports');
  assert.equal((await request(base,'pico','/dashboard','teacher',{},'wrong-class')).status,403,'class-bound cookie is rejected on a foreign class route');
  // Legacy links still work, but only with the legacy cookie and remain bound to the authorized class.
  const legacy=await fetch(base+'/play/pico/dashboard',{headers:{cookie:'tg_engine_pico=teacher-session',origin}});assert.equal(legacy.status,200);
  for(const ws of sockets)ws.close();
  await gateway.close();gateway=null;
  for(const id of Object.keys(entries))assert.ok(Boolean(savedState(id)),id+' durable snapshot');
  assert.equal(savedState('donut').rooms[room.pin].title,'합성 복구 시험');
  assert.ok(savedState('edu-runner-3d').database.format==='sqlite-gzip/1' && savedState('edu-runner-3d').database.data.length>100,'SQLite consistent snapshot');
  base=await start();
  for(const [id,[teacher]]of Object.entries(entries))assert.equal((await request(base,id,teacher)).status,200,id+' restart');
  const previousEngine=gateway.engines.get('pico__synthetic-class');
  currentRun='synthetic-run-2';
  assert.equal((await request(base,'pico','/dashboard')).status,200);
  const freshEngine=gateway.engines.get('pico__synthetic-class');
  assert.notEqual(freshEngine.instance,previousEngine.instance,'new run must never reuse the previous process');
  assert.equal(freshEngine.runId,currentRun);
  await gateway.close();gateway=null;
  assert.equal(savedState('donut').rooms[room.pin].title,'합성 복구 시험','restored room preserved');
  revoked=true;base=await start();assert.equal((await request(base,'pico','/student.html','student')).status,403);
  assert.equal((await request(base,'eduworld-3d','/assets/model.glb','teacher')).status,403,'revoked session cannot fetch game assets');
 }finally{for(const ws of sockets)ws.terminate();if(gateway)await gateway.close();fixture.closeIdleConnections();await new Promise(resolve=>fixture.close(resolve));}
});
