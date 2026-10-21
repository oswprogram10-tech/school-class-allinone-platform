'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const root=path.resolve(__dirname,'..');
function security(scope){
  const module={exports:{}},process={env:{CLASSROOM_AUTH_SECRET:'test-secret',CLASSROOM_GAME_ID:'pico',CLASSROOM_GAME_INSTANCE:'owned',CLASSROOM_GAME_SCOPE:JSON.stringify(scope)}};
  vm.runInNewContext(fs.readFileSync(path.join(root,'서버/classroom_security.js'),'utf8'),{module,process,require,__dirname:path.join(root,'서버'),Buffer,URL});
  return module.exports;
}
function ticket(scope,role='student',changes={}){
  const payload={game:'pico',instance:'owned',scope,role,method:'GET',path:'/student.html',expires:Math.floor(Date.now()/1000)+30,...changes};
  const value=Buffer.from(JSON.stringify(payload)).toString('base64url');
  return value+'.'+crypto.createHmac('sha256','test-secret').update(value).digest('hex');
}
function request(token){return {method:'GET',url:'/student.html',headers:{host:'localhost:8000',origin:'http://localhost:8000',...(token?{'x-classroom-proxy':token}:{})},socket:{remoteAddress:'127.0.0.1'}};}
test('class-bound games deny direct-port/legacy-cookie bypass even on loopback',()=>{
  const s=security({teacher_id:'t',class_id:'c'}),req=request();assert(!s.gameRequestAllowed(req));assert(!s.localTeacher(req));assert(!s.validTeacher(req));
});
test('signed gateway identity separates teacher/student and prevents replay on another route',()=>{
  const scope={teacher_id:'t',class_id:'c'},s=security(scope),req=request(ticket(scope,'teacher'));assert(s.validTeacher(req));assert(s.gameRequestAllowed(req));
  req.url='/dashboard';assert(!s.gameRequestAllowed(req));req.url='/student.html';req.method='POST';assert(!s.gameRequestAllowed(req));
  assert(!s.validTeacher(request(ticket(scope,'student'))));
});
test('expired, foreign scope/instance and forged tickets fail closed',()=>{
  const scope={teacher_id:'t',class_id:'c'},s=security(scope);
  for(const token of [ticket(scope,'teacher',{expires:1}),ticket(scope,'teacher',{instance:'other'}),ticket({teacher_id:'other',class_id:'c'}),ticket(scope)+'a'])assert(!s.gameRequestAllowed(request(token)));
});
test('health ticket never grants teacher rights or permits another route',()=>{
  const scope={teacher_id:'t',class_id:'c'},s=security(scope),req=request(ticket(scope,'health',{path:'/api/health'}));req.url='/api/health';
  assert(s.gameRequestAllowed(req));assert(!s.validTeacher(req));req.url='/student.html';assert(!s.gameRequestAllowed(req));
});
test('standalone and shared mode keep old public/student behavior',()=>{
  const s=security(null);assert(s.gameRequestAllowed(request()));assert(s.localTeacher({...request(),headers:{host:'localhost:5000'}}));assert(!s.gameRequestAllowed(request('forged')));
});
test('browser relay rewrites API, SSE and WebSocket only to its registered same-origin prefix',async()=>{
  const calls=[],Native=class{static OPEN=1;constructor(url){calls.push(url);}};
  const location=new URL('https://school.test:8000/play/pico/student.html');
  const window={fetch:async url=>{calls.push(url);},WebSocket:Native,EventSource:Native,ClassroomGamePublicOrigin:'https://school.test:8000'};
  const context={window,location,URL,Request};vm.runInNewContext(fs.readFileSync(path.join(root,'게임_서버/game_gateway.js'),'utf8'),context);
  await window.fetch('/api/status');new window.WebSocket('wss://school.test:5000');new window.EventSource('/api/stream?pin=1');
  await window.fetch('https://external.test/lib.js');
  assert.deepEqual(calls,['https://school.test:8000/play/pico/api/status','wss://school.test:8000/play/pico/','https://school.test:8000/play/pico/api/stream?pin=1','https://external.test/lib.js']);
  assert.equal(window.WebSocket.OPEN,1);assert.equal(window.ClassroomGameURL('/student.html'),'https://school.test:8000/play/pico/student.html');
});
test('direct-port pages are not patched by the gateway browser adapter',()=>{
  const Native=class{},window={fetch(){},WebSocket:Native},fetch=window.fetch;
  vm.runInNewContext(fs.readFileSync(path.join(root,'게임_서버/game_gateway.js'),'utf8'),{window,location:new URL('http://localhost:5000/student.html')});
  assert.equal(window.fetch,fetch);assert.equal(window.WebSocket,Native);
});
test('cloud classroom QR goes through central login and keeps native group codes without credentials',()=>{
 const Native=class{},location=new URL('https://runtime.test/play/pico/dashboard');
 const calls=[],Tracking=class{constructor(url){calls.push(url);}};
 const window={fetch:async url=>calls.push(url),WebSocket:Tracking,EventSource:Native,ClassroomGameModulePort:13500,
  ClassroomGameEntryInfo:{hosting_origin:'https://school.test',class_id:'synthetic-class',room_code:'4321'}};
 vm.runInNewContext(fs.readFileSync(path.join(root,'게임_서버/game_gateway.js'),'utf8'),{window,location,URL,Request});
 const qr=new URL(window.ClassroomGameURL('/student.html?group=2&code=1234&token=must-not-copy'));
 assert.equal(qr.origin,'https://school.test');assert.equal(qr.pathname,'/game-entry.html');
 assert.equal(qr.searchParams.get('game'),'pico');assert.equal(qr.searchParams.get('room_code'),'4321');
 assert.equal(qr.searchParams.get('group'),'2');assert.equal(qr.searchParams.get('code'),'1234');assert.equal(qr.searchParams.has('token'),false);
 new window.WebSocket('wss://runtime.test:5000');assert.equal(calls[0],'wss://runtime.test/play/pico/');
});
test('browser relay rewrites custom module IDs and dynamic module ports',async()=>{
  const calls=[],Native=class{static OPEN=1;constructor(url){calls.push(url);}};
  const location=new URL('https://school.test:8000/play/chem-lab/student/index.html');
  const window={fetch:async url=>{calls.push(url);},WebSocket:Native,EventSource:Native,ClassroomGamePublicOrigin:'https://school.test:8000',ClassroomGameModulePort:8123};
  const context={window,location,URL,Request};vm.runInNewContext(fs.readFileSync(path.join(root,'게임_서버/game_gateway.js'),'utf8'),context);
  await window.fetch('/api/lab');new window.WebSocket('wss://school.test:8123/ws');new window.EventSource('/events');
  assert.deepEqual(calls,['https://school.test:8000/play/chem-lab/api/lab','wss://school.test:8000/play/chem-lab/ws','https://school.test:8000/play/chem-lab/events']);
});
test('browser relay retains class scope in API, SSE, WebSocket, and QR routes',async()=>{
  const calls=[],Native=class{static OPEN=1;constructor(url){calls.push(url);}};
  const location=new URL('https://school.test:8000/play/pico/class/class-2/dashboard');
  const window={fetch:async url=>calls.push(url),WebSocket:Native,EventSource:Native,ClassroomGamePublicOrigin:'https://school.test:8000',
    ClassroomGameEntryInfo:{hosting_origin:'https://school.test',class_id:'class-2',room_code:'4321'}};
  vm.runInNewContext(fs.readFileSync(path.join(root,'게임_서버/game_gateway.js'),'utf8'),{window,location,URL,Request});
  await window.fetch('/api/status');new window.WebSocket('wss://school.test:5000/ws/teacher');new window.EventSource('/events');
  assert.deepEqual(calls,['https://school.test:8000/play/pico/class/class-2/api/status',
    'wss://school.test:8000/play/pico/class/class-2/ws/teacher','https://school.test:8000/play/pico/class/class-2/events']);
  const join=new URL(window.ClassroomGameURL('/student.html?group=1'));
  assert.equal(join.pathname,'/game-entry.html');assert.equal(join.searchParams.get('class_id'),'class-2');
});
