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
 assert.match(rewriteHtml('<head></head><img src="/image.png">',{id:'pico',port:13500,scope:{class_id:'synthetic-class'}},'https://synthetic.invalid','https://synthetic-host.invalid'),/src="\/play\/pico\/image.png"/);
});
test('actual bundled engines: admission, role boundaries, snapshot and restart',{timeout:120000},async()=>{
 const origin='http://127.0.0.1:19876',secret='synthetic-internal-'.repeat(3),states=new Map();let revoked=false;
 const fixture=http.createServer(async(req,res)=>{
  assert.equal(req.headers.authorization,'Bearer '+secret);let raw='';for await(const part of req)raw+=part;
  const p=JSON.parse(raw),action=req.url.split('/').pop();let result;
  if(action==='exchange')result={game_id:'pico',entry:'/dashboard',session:'teacher-session'};
  else if(action==='authorize'||action==='lease'){
   if(revoked){res.writeHead(403);res.end(JSON.stringify({error:'revoked'}));return;}
   result=action==='lease'?{fence:1,state:p.load?states.get(p.game_id)||null:null}:
    {game_id:p.game_id,class_id:'synthetic-class',role:p.session==='student-session'?'student':'teacher',actor_id:p.session==='student-session'?'synthetic-student':'synthetic-teacher',display_name:'합성 시험'};
  }else if(action==='checkpoint'){states.set(p.game_id,p.state);result={saved:true};}
  else throw Error('Unexpected bridge action');
  res.writeHead(200,{'Content-Type':'application/json'});res.end(JSON.stringify(result));
 });
 const backendPort=await listen(fixture);let gateway;
 const start=async()=>{gateway=createGateway({backendPort,secret,origin,hostingOrigin:'https://synthetic.invalid'});return 'http://127.0.0.1:'+await listen(gateway.server);};
 const entries={alley8:['/teacher/','/student/'],donut:['/teacher.html','/student.html'],pico:['/dashboard','/student.html'],'edu-runner-3d':['/teacher.html','/']};
 const request=(base,id,path,role='teacher',extra={})=>fetch(base+'/play/'+id+path,{headers:{cookie:'tg_engine_'+id+'='+role+'-session',origin},...extra});
 const sockets=[];
 const open=async(base,id,path,role)=>{const ws=new WebSocket(base.replace('http:','ws:')+'/play/'+id+path,{headers:{Cookie:'tg_engine_'+id+'='+role+'-session',Origin:origin}});sockets.push(ws);await new Promise((resolve,reject)=>{ws.once('open',resolve);ws.once('error',reject);});return ws;};
 const receive=(ws,filter)=>new Promise((resolve,reject)=>{const timer=setTimeout(()=>{ws.off('message',listener);reject(Error('Game packet timeout'));},5000);const listener=raw=>{const value=JSON.parse(raw);if(filter(value)){clearTimeout(timer);ws.off('message',listener);resolve(value);}};ws.on('message',listener);});
 try{
  let base=await start();
  assert.equal((await fetch(base+'/internal/engines/authorize')).status,404);
  assert.equal((await fetch(base+'/engine-launch')).status,405);
  assert.equal((await fetch(base+'/engine-launch',{method:'POST',headers:{origin:'https://evil.invalid'},body:'token=synthetic'})).status,403);
  const launch=await fetch(base+'/engine-launch',{method:'POST',headers:{origin:'https://synthetic.invalid','Content-Type':'application/x-www-form-urlencoded'},body:'token=synthetic',redirect:'manual'});
  assert.equal(launch.status,303);assert.equal(launch.headers.get('location'),'/play/pico/dashboard');
  assert.match(launch.headers.get('set-cookie'),/HttpOnly; SameSite=Lax; Path=\/play\/pico\//);
  for(const [id,[teacher,student]]of Object.entries(entries)){
   assert.equal((await fetch(base+'/play/'+id+teacher)).status,401,id+' anonymous');
   const response=await request(base,id,teacher);assert.equal(response.status,200,id+' teacher');
   assert.match(await response.text(),/ClassroomGamePublicOrigin/,id+' bootstrap');
   const pupil=await request(base,id,student,'student');assert.equal(pupil.status,200,id+' student');await pupil.text();
   if(id!=='edu-runner-3d')assert.equal((await request(base,id,teacher,'student')).status,403,id+' student teacher denial');
  }
  const created=await request(base,'donut','/api/room/create','teacher',{method:'POST',headers:{cookie:'tg_engine_donut=teacher-session',origin,'Content-Type':'application/json'},body:JSON.stringify({title:'합성 복구 시험'})});
  const room=await created.json();assert.equal(created.status,200);assert.equal(room.success,true);
  const teacher=await open(base,'alley8','/ws/teacher','teacher');let response=receive(teacher,m=>m.type==='server_info');teacher.send(JSON.stringify({type:'teacher_init'}));const info=await response;
  const pupil=await open(base,'alley8','/ws/student','student');response=receive(pupil,m=>m.type==='join_ok');pupil.send(JSON.stringify({type:'student_join',roomCode:info.roomCode,name:'forged-name'}));const joined=await response;
  assert.equal(joined.sessionId,'synthetic-student');pupil.send(JSON.stringify({type:'progress_update',stage:3,status:'playing',attempts:2}));
  await new Promise(resolve=>setTimeout(resolve,100));pupil.close();
  const rejoined=await open(base,'alley8','/ws/student','student');response=receive(rejoined,m=>m.type==='join_ok');rejoined.send(JSON.stringify({type:'student_join',roomCode:info.roomCode}));assert.equal((await response).progress.stage,3,'disconnect preserves own progress');
  const picoTeacher=await open(base,'pico','/','teacher');response=receive(picoTeacher,m=>m.event==='INIT_DASHBOARD_STATE');picoTeacher.send(JSON.stringify({event:'REGISTER_TEACHER_DASHBOARD'}));const dashboard=await response;
  const picoStudent=await open(base,'pico','/','student');response=receive(picoStudent,m=>m.event==='ERROR');picoStudent.send(JSON.stringify({event:'START_STAGE_COMMAND',groupId:1}));assert.match((await response).message,/교사/);
  response=receive(picoStudent,m=>m.event==='JOIN_GROUP_SUCCESS');picoStudent.send(JSON.stringify({event:'JOIN_GROUP_REQUEST',groupId:1,joinCode:dashboard.joinCodes[1],studentName:'forged-name'}));assert.equal((await response).studentName,'합성 시험');
  for(const ws of sockets)ws.close();
  await gateway.close();gateway=null;
  for(const id of Object.keys(entries))assert.ok(states.has(id),id+' durable snapshot');
  assert.equal(states.get('donut').rooms[room.pin].title,'합성 복구 시험');
  assert.ok(states.get('edu-runner-3d').database.length>100,'SQLite consistent snapshot');
  base=await start();
  for(const [id,[teacher]]of Object.entries(entries))assert.equal((await request(base,id,teacher)).status,200,id+' restart');
  await gateway.close();gateway=null;
  assert.equal(states.get('donut').rooms[room.pin].title,'합성 복구 시험','restored room preserved');
  revoked=true;base=await start();assert.equal((await request(base,'pico','/student.html','student')).status,403);
 }finally{for(const ws of sockets)ws.terminate();if(gateway)await gateway.close();fixture.closeIdleConnections();await new Promise(resolve=>fixture.close(resolve));}
});
