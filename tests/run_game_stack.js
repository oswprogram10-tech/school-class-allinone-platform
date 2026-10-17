'use strict';
// Only opt-in isolated test ports and owned processes; synthetic SQLite, no AI.
const fs=require('node:fs'),path=require('node:path'),net=require('node:net'),assert=require('node:assert/strict'),{spawn}=require('node:child_process');
const WebSocket=require('../교사용_프로그램/pico/node_modules/ws');
if(process.env.RUN_GAME_STACK_INTEGRATION!=='1'){console.log('Set isolated game-stack test flag to run.');process.exit(0);}
const root=path.resolve(__dirname,'..'),out=path.join(__dirname,'device-results'),tmpRoot=path.join(__dirname,'tmp');
fs.mkdirSync(tmpRoot,{recursive:true});fs.mkdirSync(out,{recursive:true});
const temp=fs.mkdtempSync(path.join(tmpRoot,'game-stack-')),base='http://localhost:8000',wait=ms=>new Promise(r=>setTimeout(r,ms));
const report={kind:'owned game supervisor + same-port HTTP WS SSE + account/class reservations',physicalDevicesTested:0,schoolNetworkTested:false,checks:[],samples:[],passed:false};
let server,serverLog='',streams=[],sockets=[];
class Client{
  constructor(){this.cookies=new Map();}
  cookie(){return [...this.cookies].map(([k,v])=>k+'='+v).join('; ');}
  async request(route,body,expected=200){
    const response=await fetch(base+route,{method:body===undefined?'GET':'POST',headers:{Cookie:this.cookie(),'Content-Type':'application/json'},...(body===undefined?{}:{body:JSON.stringify(body)}),signal:AbortSignal.timeout(15000)});
    for(const cookie of response.headers.getSetCookie()){const pair=cookie.split(';')[0],i=pair.indexOf('=');this.cookies.set(pair.slice(0,i),pair.slice(i+1));}
    const text=await response.text();assert.equal(response.status,expected,route+' '+text.slice(0,250));
    try{return JSON.parse(text);}catch{return text;}
  }
}
const teacher=new Client(),other=new Client(),student=new Client(),outsider=new Client();
async function empty(port){return new Promise((resolve,reject)=>{const socket=net.connect({host:'127.0.0.1',port});socket.once('connect',()=>{socket.destroy();reject(Error('Test port already occupied; refusing to touch it: '+port));});socket.once('error',e=>e.code==='ECONNREFUSED'?resolve():reject(e));});}
function launch(){
 const env={...process.env,CLASSROOM_NO_BROWSER:'1',CLASSROOM_PUBLIC_HOST:'127.0.0.1',ESSAY_DB_PATH:path.join(temp,'synthetic.sqlite3'),ESSAY_AI_ENABLED:'0'};
 for(const key of ['OPENAI_API_KEY','OPENAI_MODEL','CLASSROOM_TLS_CERT','CLASSROOM_TLS_KEY','CLASSROOM_TLS_CA','ESSAY_HTTPS'])delete env[key];
 server=spawn(process.env.PYTHON||'python',['-B','launch.py'],{cwd:root,env,stdio:['ignore','pipe','pipe']});
 for(const stream of [server.stdout,server.stderr])stream.on('data',b=>serverLog=(serverLog+b.toString()).slice(-10000));
}
async function ready(){for(let i=0;i<100;i++){if(server.exitCode!==null||server.signalCode!==null)throw Error('Owned server exit: '+serverLog);try{await teacher.request('/api/status');return;}catch{}await wait(100);}throw Error('Startup timed out');}
async function stopLaunch(){if(server&&server.exitCode===null&&server.signalCode===null){server.kill('SIGINT');await Promise.race([new Promise(r=>server.once('exit',r)),wait(12000)]);if(server.exitCode===null&&server.signalCode===null){server.kill('SIGKILL');throw Error('Owned launch did not clean up');}}}
async function openWS(client,route){
 const ws=new WebSocket(base.replace('http:','ws:')+route,{headers:{Cookie:client.cookie(),Origin:base}});sockets.push(ws);
 await new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(Error('WS open timeout')),5000);ws.once('open',()=>{clearTimeout(timer);resolve();});ws.once('error',e=>{clearTimeout(timer);reject(e);});});return ws;
}
async function message(ws,payload,wanted){
 return new Promise((resolve,reject)=>{const timer=setTimeout(()=>{ws.off('message',receive);reject(Error('Message timeout '+wanted));},5000);function receive(bytes){const data=JSON.parse(bytes);if(data.event===wanted||data.type===wanted){clearTimeout(timer);ws.off('message',receive);resolve(data);}}ws.on('message',receive);ws.send(JSON.stringify(payload));});
}
async function deniedWS(client,route){
 const ws=new WebSocket(base.replace('http:','ws:')+route,{headers:{Cookie:client.cookie(),Origin:base}});
 await new Promise((resolve,reject)=>{const timer=setTimeout(()=>{ws.terminate();reject(Error('Denied WS timeout'));},5000);ws.once('unexpected-response',(req,res)=>{clearTimeout(timer);assert.equal(res.statusCode,403);res.resume();resolve();});ws.once('error',()=>{});ws.once('open',()=>{clearTimeout(timer);ws.close();reject(Error('Unexpected allowed WS'));});});
}
(async()=>{
 try{
  for(const port of [8000,8080,3000,5000])await empty(port);
  launch();await ready();await teacher.request('/교사용_프로그램/');await other.request('/교사용_프로그램/');
  for(const client of [teacher,other]){
   const login=client===teacher?'game-owner':'game-other';
   await client.request('/api/essay/register',{login,name:'합성 교사',password:'synthetic-password-123'},201);
   await client.request('/api/essay/login',{login,password:'synthetic-password-123'});
  }
  const cls=await teacher.request('/api/essay/class',{name:'합성 게임 학급'});
  const studentData=await teacher.request('/api/essay/student',{class_id:cls.id,name:'합성 학생'});
  await student.request('/api/essay/login',{login:studentData.login,password:studentData.code});
  const otherClass=await other.request('/api/essay/class',{name:'다른 합성 학급'});
  const outsiderData=await other.request('/api/essay/student',{class_id:otherClass.id,name:'다른 학생'});
  await outsider.request('/api/essay/login',{login:outsiderData.login,password:outsiderData.code});
  const all=await teacher.request('/api/games/status');assert(all.games.every(g=>g.owned&&g.running));report.samples.push({phase:'baseline',games:all.games});
  for(const id of ['alley8','donut','pico']){
    await teacher.request('/api/games/'+id+'/stop',{});
    await teacher.request('/api/games/'+id+'/start',{class_id:cls.id});
    await other.request('/api/games/'+id+'/stop',{},403);
    await other.request('/api/games/'+id+'/start',{class_id:otherClass.id},403);
    await outsider.request('/play/'+id+'/api/status',undefined,403);
    assert.equal((await student.request('/play/'+id+'/api/status')).gameId,id);
    const port={alley8:8080,donut:3000,pico:5000}[id];
    const direct=await fetch('http://127.0.0.1:'+port+'/api/status');const directText=await direct.text();assert.equal(direct.status,403,id+' direct-port '+directText);
  }
  report.checks.push('owner/class checks and all direct-port bypasses denied; shared mode reserved only when stopped');
  const studentGames=(await student.request('/api/games/participation')).games;
  for(const id of ['alley8','donut','pico'])assert(studentGames.some(game=>game.id===id&&game.mode==='학급 제한'),'missing class-bound game '+id);
  assert.equal(new Set(studentGames.map(game=>game.id)).size,studentGames.length,'participation game IDs must be unique');
  const outsiderGames=(await outsider.request('/api/games/participation')).games;
  for(const id of ['alley8','donut','pico'])assert(!outsiderGames.some(game=>game.id===id),'class-bound game leaked to another class '+id);
  assert(outsiderGames.every(game=>game.mode==='공유 교실'),'another class may only see explicitly shared games');
  await student.request('/play/pico/dashboard',undefined,403);await deniedWS(outsider,'/play/pico/');
  const teacherWS=await openWS(teacher,'/play/pico/');
  const initState=await message(teacherWS,{event:'REGISTER_TEACHER_DASHBOARD'},'INIT_DASHBOARD_STATE');
  const studentWS=await openWS(student,'/play/pico/');
  await message(studentWS,{event:'REGISTER_TEACHER_DASHBOARD'},'ERROR');
  await message(studentWS,{event:'JOIN_GROUP_REQUEST',groupId:1,joinCode:initState.joinCodes[1],studentName:'합성 학생'},'JOIN_GROUP_SUCCESS');
  const alleyWS=await openWS(teacher,'/play/alley8/ws/teacher');await message(alleyWS,{type:'teacher_init'},'server_info');
  await deniedWS(student,'/play/alley8/ws/teacher');
  report.checks.push('same-port Pico/Alley WS authenticated relay, teacher commands denied to student');
  const room=await teacher.request('/play/donut/api/room/create',{title:'합성 스트림 시험'});
  await student.request('/play/donut/api/room/join',{pin:room.pin,studentId:'synthetic-id',studentName:'합성 학생'});
  const controller=new AbortController();streams.push(controller);
  const stream=await fetch(base+'/play/donut/api/stream?role=student&pin='+room.pin+'&clientId=synthetic-id',{headers:{Cookie:student.cookie()},signal:controller.signal});
  assert.equal(stream.status,200);const reader=stream.body.getReader();const first=await reader.read();assert(Buffer.from(first.value).toString().includes('event: connected'));
  await student.request('/play/donut/api/room/control',{pin:room.pin,action:'start'},403);
  controller.abort();report.checks.push('same-port Donut HTTP and streaming SSE; teacher-only controls retained');
  // 35 transport connections, one synthetic account. Not a 35-student gameplay certification.
  for(let i=0;i<34;i++){const ws=await openWS(student,'/play/pico/');await message(ws,{event:'JOIN_GROUP_REQUEST',groupId:i%6+1,joinCode:initState.joinCodes[i%6+1],studentName:'합성 연결 '+i},'JOIN_GROUP_SUCCESS');}
  for(let i=0;i<8;i++){report.samples.push({phase:'35-ws-smoke',games:(await teacher.request('/api/games/status')).games});await wait(150);}
  report.checks.push('35 simultaneous same-port Pico WS transport connections; CPU/RSS/health samples recorded (not 35 unique users/full gameplay)');
  const studentClosed=new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(Error('Logged-out student WS not revoked')),6000);studentWS.once('close',()=>{clearTimeout(timer);resolve();});});
  await student.request('/api/essay/logout',{});await studentClosed;assert.equal(teacherWS.readyState,WebSocket.OPEN);
  await student.request('/api/games/participation',undefined,401);await student.request('/api/essay/login',{login:studentData.login,password:studentData.code});
  report.checks.push('student logout revokes established class-bound WS without disconnecting the teacher');
  // Only kill a verified direct child of this owned disposable launch, on CI Linux.
  const game=(await teacher.request('/api/games/status')).games.find(g=>g.id==='pico');
  if(process.platform==='linux'){
   const stat=fs.readFileSync('/proc/'+game.pid+'/stat','utf8').split(') ')[1].split(' ');
   assert(game.owned);assert.equal(Number(stat[1]),server.pid);
   process.kill(game.pid,'SIGKILL');await wait(300);
   const after=(await teacher.request('/api/games/status')).games;assert(after.find(g=>g.id==='pico').running===false);assert(after.filter(g=>g.id!=='pico').every(g=>g.running));
   await teacher.request('/api/games/pico/start',{});report.checks.push('verified owned Pico failure isolated from Alley/Donut and restarted without class downgrade');
  }
  for(const ws of sockets)ws.terminate();sockets=[];
  await stopLaunch();launch();await ready();
  const restored=await teacher.request('/api/games/status');report.restarted=restored.games;
  for(const id of ['alley8','donut','pico']){
   const restoredGame=restored.games.find(g=>g.id===id);
   assert(restoredGame&&restoredGame.running&&restoredGame.scope.class_id===cls.id,'class reservation not restored for '+id);
  }
  await outsider.request('/play/pico/api/status',undefined,403);
  report.checks.push('full owned launch restart restores class reservations; outsiders still denied');
  for(const id of ['alley8','donut','pico']){await teacher.request('/api/games/'+id+'/stop',{});await teacher.request('/api/games/'+id+'/release',{});}
  report.passed=true;
 }catch(error){report.error=error.stack;report.serverLog=serverLog;process.exitCode=1;console.error(error.stack);}
 finally{
  for(const controller of streams)controller.abort();for(const ws of sockets)ws.terminate();
  try{await stopLaunch();}catch(error){report.cleanupError=error.message;process.exitCode=1;}
  if(server?.exitCode!==null){for(const port of [8000,8080,3000,5000])try{await empty(port);}catch(error){report.cleanupError=error.message;process.exitCode=1;}}
  fs.writeFileSync(path.join(out,'game-stack-results.json'),JSON.stringify(report,null,2));console.log(JSON.stringify({passed:report.passed,checks:report.checks,samples:report.samples.length,error:report.error,cleanupError:report.cleanupError},null,2));
  if(temp.startsWith(path.join(tmpRoot,'game-stack-')))fs.rmSync(temp,{recursive:true,force:true});
 }
})();

