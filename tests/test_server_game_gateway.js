'use strict';
// Real loopback HTTP/JSON/WebSocket traffic. No Firebase or Google credentials.
const {test}=require('node:test'),assert=require('node:assert/strict'),http=require('node:http');
// The cloud copy is the shared ws 7.x runtime; a work folder without it may supply ws through NODE_PATH.
const WebSocket=(()=>{try{return require('../cloud/node_modules/ws');}catch{return require('ws');}})();
const {createServerGameGateway,route,isPrivatePath,sandboxTokens,frameAllow}=require('../cloud/server_game_gateway');
const listen=s=>new Promise(resolve=>s.listen(0,'127.0.0.1',()=>resolve(s.address().port)));
test('remote game gateway proxies actual assets, JSON and WebSockets with scoped headers',{timeout:20000},async t=>{
  const id='a'.repeat(32),session='s'.repeat(43),prefix='/api/games/server-sessions/play/'+id+'/'+session;
  let revoked=false,seen=0,serverGameOrigin,exchangeRole='student';
  const sockets=new Set();
  const runtime=http.createServer(async(req,res)=>{
    seen++;
    assert.equal(req.headers.cookie,undefined);assert.equal(req.headers.authorization,undefined);
    assert.equal(req.headers['x-serverless-authorization'],'Bearer synthetic-id-token');
    const context=JSON.parse(Buffer.from(req.headers['x-thinkgrow-context'],'base64url'));
    assert.equal(context.class_id,'synthetic-class');assert.equal(context.role,'student');
    if(req.url==='/index.html'){
      res.writeHead(200,{'Content-Type':'text/html','Set-Cookie':'__session=evil; Path=/'});
      res.end('<html><head><script src="/app.js"></script></head><body>Actual synthetic game</body></html>');
    }else if(req.url==='/app.js'){res.writeHead(200,{'Content-Type':'application/javascript'});res.end('window.actualGameLoaded=true;');}
    else if(req.url==='/api/move'){let value='';for await(const chunk of req)value+=chunk;res.writeHead(200,{'Content-Type':'application/json'});res.end(JSON.stringify({move:JSON.parse(value).move,class_id:context.class_id}));}
    else if(req.url==='/redirect'){res.writeHead(302,{Location:'https://attacker.invalid/'});res.end();}
    else{res.writeHead(404);res.end();}
  });
  runtime.on('connection',s=>{sockets.add(s);s.on('close',()=>sockets.delete(s));});
  const wss=new WebSocket.Server({noServer:true});
  runtime.on('upgrade',(req,socket,head)=>wss.handleUpgrade(req,socket,head,ws=>{
    assert.equal(req.headers.cookie,undefined);assert.equal(req.headers['x-serverless-authorization'],'Bearer synthetic-id-token');
    ws.on('message',data=>ws.send('actual-game:'+data));
  }));
  const runtimeOrigin='http://127.0.0.1:'+await listen(runtime);serverGameOrigin=runtimeOrigin;
  let handler;
  const gateway=http.createServer((req,res)=>handler.handle(req,res).then(done=>{if(!done){res.writeHead(404);res.end();}}));
  gateway.on('upgrade',(req,socket,head)=>handler.upgrade(req,socket,head));
  const origin='http://127.0.0.1:'+await listen(gateway),cookie='tg_server_'+id+'='+session;
  handler=createServerGameGateway({origin,hostingOrigin:'https://synthetic.invalid',allowLocalUpstream:true,authCacheMs:0,call:async(action,p)=>{
    if(action==='exchange'){assert.equal(p.ticket,'synthetic-ticket');return {session_id:id,session,entry:'/index.html',ttl:7200,role:exchangeRole,class_id:'synthetic-class'};}
    assert.equal(p.session_id,id);assert.equal(p.session,session);
    if(revoked){const e=Error('revoked');e.status=403;throw e;}
    return {origin:serverGameOrigin,id_token:'synthetic-id-token',context:{class_id:'synthetic-class',role:'student',actor_id:'synthetic-student'}};
  }});
  t.after(async()=>{for(const s of sockets)s.destroy();for(const ws of wss.clients)ws.terminate();wss.close();gateway.closeAllConnections();runtime.closeAllConnections();await Promise.all([new Promise(r=>gateway.close(r)),new Promise(r=>runtime.close(r))]);});
  assert.equal((await fetch(origin+'/server-game-launch')).status,405);
  assert.equal((await fetch(origin+'/server-game-launch',{method:'POST',headers:{Origin:'https://attacker.invalid'},body:'ticket=synthetic-ticket'})).status,403);
  assert.equal((await fetch(origin+prefix+'/index.html',{method:'PROPFIND'})).status,405);
  const launched=await fetch(origin+'/server-game-launch',{method:'POST',headers:{Origin:'https://synthetic.invalid','Content-Type':'application/x-www-form-urlencoded'},body:'ticket=synthetic-ticket'});
  assert.equal(launched.status,200);assert.equal(launched.headers.get('set-cookie'),null);
  const launchHtml=await launched.text();
  assert.match(launchHtml,/sandbox="allow-scripts allow-forms"/);
  assert.ok(launchHtml.includes('https://synthetic.invalid/student/essay.html'));
  assert.ok(!launchHtml.includes('cloud-games.html'));
  exchangeRole='teacher';
  const teacherLaunch=await fetch(origin+'/server-game-launch',{method:'POST',headers:{Origin:'https://synthetic.invalid','Content-Type':'application/x-www-form-urlencoded'},body:'ticket=synthetic-ticket'});
  const teacherHtml=await teacherLaunch.text();
  assert.ok(teacherHtml.includes('https://synthetic.invalid/cloud-games.html?class_id=synthetic-class'));
  assert.ok(teacherHtml.includes('게임 관제실'));
  exchangeRole='student';
  const h={cookie:'__session=primary-secret; '+cookie,authorization:'Bearer primary-secret',origin:'null','x-thinkgrow-context':'forged'};
  const page=await fetch(origin+prefix+'/index.html',{headers:h});
  assert.equal(page.status,200);assert.equal(page.headers.get('set-cookie'),null);
  assert.match(page.headers.get('content-security-policy'),/sandbox allow-scripts allow-forms;/);
  assert.doesNotMatch(page.headers.get('content-security-policy'),/allow-same-origin/);
  const html=await page.text();assert.match(html,/Actual synthetic game/);assert.ok(html.includes(prefix+'/app.js'));assert.ok(html.includes('window.ThinkgrowGame'));
  const asset=await fetch(origin+prefix+'/app.js',{headers:h});assert.match(await asset.text(),/actualGameLoaded/);
  const moved=await fetch(origin+prefix+'/api/move',{method:'POST',headers:{...h,'Content-Type':'application/json'},body:JSON.stringify({move:3})});
  assert.deepEqual(await moved.json(),{move:3,class_id:'synthetic-class'});
  const redirected=await fetch(origin+prefix+'/redirect',{headers:h,redirect:'manual'});assert.equal(redirected.status,502);
  const socket=new WebSocket(origin.replace('http:','ws:')+prefix+'/socket',{headers:{cookie,origin:'null'}});
  t.after(()=>socket.terminate());
  await new Promise((resolve,reject)=>{socket.once('open',resolve);socket.once('error',reject);});
  const message=new Promise(resolve=>socket.once('message',data=>resolve(data.toString())));socket.send('move-4');assert.equal(await message,'actual-game:move-4');
  const closed=new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(Error('Revoked socket remained open')),7500);socket.once('close',()=>{clearTimeout(timer);resolve();});});
  revoked=true;assert.equal((await fetch(origin+prefix+'/index.html',{headers:h})).status,403);await closed;
  revoked=false;const before=seen;serverGameOrigin='http://169.254.169.254';
  assert.equal((await fetch(origin+prefix+'/index.html',{headers:h})).status,403);assert.equal(seen,before);
  assert.equal((await fetch(origin+prefix+'/index.html',{headers:{...h,origin:'https://attacker.invalid'}})).status,403);
  for(const path of [prefix+'/%252e%252e/x',prefix+'/%5cx'])assert.throws(()=>route(path));
});
test('contract v1: iframe capabilities come only from the fixed table, private paths never reach the game',{timeout:20000},async t=>{
  const id='c'.repeat(32),session='u'.repeat(43),prefix='/api/games/server-sessions/play/'+id+'/'+session;
  const seen=[];let ui,lastContext,switchedOff=false;
  const runtime=http.createServer((req,res)=>{
    seen.push(req.url);lastContext=JSON.parse(Buffer.from(req.headers['x-thinkgrow-context'],'base64url').toString('utf8'));
    res.writeHead(200,{'Content-Type':'text/html'});res.end('<html><head></head><body>synthetic</body></html>');
  });
  const runtimeOrigin='http://127.0.0.1:'+await listen(runtime);
  let handler;
  const gateway=http.createServer((req,res)=>handler.handle(req,res).then(done=>{if(!done){res.writeHead(404);res.end();}}));
  gateway.on('upgrade',(req,socket,head)=>handler.upgrade(req,socket,head));
  const origin='http://127.0.0.1:'+await listen(gateway);
  handler=createServerGameGateway({origin,hostingOrigin:'https://synthetic.invalid',allowLocalUpstream:true,authCacheMs:0,call:async action=>{
    if(action==='exchange')return {session_id:id,session,entry:'/index.html',ttl:3600,role:'student',class_id:'synthetic-class',...(ui===undefined?{}:{ui})};
    if(switchedOff){const e=Error('서버형 게임 실행이 중지되었습니다.');e.status=403;throw e;}
    return {origin:runtimeOrigin,id_token:'synthetic-id-token',...(ui===undefined?{}:{ui}),
      context:{actor_id:'synthetic-student',role:'student',game_id:'g',class_id:'synthetic-class',room_code:'R',run_id:'run',version:'1.0.0',display_name:'김하늘'}};
  }});
  t.after(async()=>{gateway.closeAllConnections();runtime.closeAllConnections();await Promise.all([new Promise(r=>gateway.close(r)),new Promise(r=>runtime.close(r))]);});
  const launch=async()=>{const r=await fetch(origin+'/server-game-launch',{method:'POST',headers:{Origin:'https://synthetic.invalid','Content-Type':'application/x-www-form-urlencoded'},body:'ticket=synthetic-ticket'});assert.equal(r.status,200);return r.text();};
  const page=async()=>{const r=await fetch(origin+prefix+'/index.html',{headers:{origin:'null'}});assert.equal(r.status,200);await r.text();return r.headers.get('content-security-policy');};
  // The launch page as it was before contract v1, byte for byte.
  const before='<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>게임 활동</title>'+
    '<a href="https://synthetic.invalid/student/essay.html" rel="noreferrer" style="display:inline-block;margin:12px;padding:10px 14px;border-radius:10px;background:#172033;color:#fff;font:600 14px system-ui,sans-serif;text-decoration:none">← 학생 배움터</a>'+
    '<iframe title="게임 활동" referrerpolicy="no-referrer" sandbox="allow-scripts allow-forms" style="display:block;width:100%;height:92vh;border:0" src="'+prefix+'/index.html"></iframe>';
  const cspBefore="sandbox allow-scripts allow-forms; default-src "+origin+" data: blob:;";
  for(const value of [undefined,null,{},{modals:false,pointer_lock:false,fullscreen:false,downloads:false}]){
    ui=value;
    assert.equal(await launch(),before,'launch page changed for ui='+JSON.stringify(value));
    assert.ok((await page()).startsWith(cspBefore));
  }
  // Each approved flag adds exactly its fixed token.
  const cases=[[{modals:true},' allow-modals',''],[{pointer_lock:true},' allow-pointer-lock',''],[{downloads:true},' allow-downloads',''],
    [{fullscreen:true},'',' allow="fullscreen" allowfullscreen'],
    [{modals:true,pointer_lock:true,fullscreen:true,downloads:true},' allow-modals allow-pointer-lock allow-downloads',' allow="fullscreen" allowfullscreen']];
  for(const [value,tokens,allow] of cases){
    ui=value;
    assert.equal(await launch(),before.replace('sandbox="allow-scripts allow-forms"','sandbox="allow-scripts allow-forms'+tokens+'"'+allow));
    assert.ok((await page()).startsWith('sandbox allow-scripts allow-forms'+tokens+'; default-src '));
  }
  // Hostile shapes: nothing outside the table ever appears, and non-true values add nothing.
  const forbidden=/allow-same-origin|allow-top-navigation|allow-popups/;
  const proto=JSON.parse('{"__proto__":{"modals":true},"constructor":{"prototype":{"fullscreen":true}}}');
  const hostile=['allow-same-origin','allow-same-origin allow-top-navigation allow-popups',['allow-same-origin','modals'],
    {'allow-same-origin':true,'allow-popups-to-escape-sandbox':true,'allow-top-navigation-by-user-activation':true},
    {modals:'true'},{modals:'allow-same-origin'},{modals:' allow-same-origin '},{fullscreen:'x" allow-same-origin'},{pointer_lock:1},{downloads:['allow-popups']},
    {modals:{toString:()=>'allow-same-origin'}},proto,42,true];
  for(const value of hostile){
    ui=value;
    const html=await launch(),csp=await page();
    assert.doesNotMatch(html,forbidden,JSON.stringify(value));assert.doesNotMatch(csp,forbidden,JSON.stringify(value));
    assert.equal(html,before,'non-boolean ui changed the launch page: '+JSON.stringify(value));
    assert.ok(csp.startsWith(cspBefore));
  }
  for(const value of [...hostile,...cases.map(c=>c[0])])assert.doesNotMatch(sandboxTokens(value)+frameAllow(value),forbidden);
  // The context header keeps the real UTF-8 name intact.
  ui=undefined;await page();assert.equal(lastContext.display_name,'김하늘');assert.equal(lastContext.actor_id,'synthetic-student');
  // Private gateway<->game paths: 404 and never forwarded, however they are spelled.
  const before404=seen.length;
  const variants=['/__thinkgrow/state','/__thinkgrow/state?class_id=x','/__THINKGROW/state','/__ThinkGrow/State','/__thinkgrow','/__thinkgrow/',
    '/%5f%5fthinkgrow/state','/%5F%5Fthinkgrow%2Fstate','/__thinkgrow%2fstate','/%255f%255fthinkgrow/state','/%25255f%25255fthinkgrow/state',
    '//__thinkgrow/state','///__thinkgrow/state','/%2F__thinkgrow/state','/__thinkgrow;x=1/state','/%5F%5FThinkGrow/state',
    '/__thinkgrow%3F/state','/__thinkgrow%23/state','/%20__thinkgrow/state'];
  for(const path of variants){
    assert.ok(isPrivatePath(path),path);
    const r=await fetch(origin+prefix+path,{headers:{origin:'null'}});
    assert.equal(r.status,404,path);await r.text();
    const p=await fetch(origin+prefix+path,{method:'PUT',headers:{origin:'null','Content-Type':'application/json'},body:'{"state":{}}'});
    assert.equal(p.status,404,path);await p.text();
  }
  // Dot segments are already refused by the route check (403) and never forwarded either.
  for(const path of ['/./__thinkgrow/state','/x/../__thinkgrow/state','/%2e/__thinkgrow/state','/x/%2e%2e/__thinkgrow/state']){
    assert.ok(isPrivatePath(path),path);
    const r=await fetch(origin+prefix+path,{headers:{origin:'null'}});assert.ok([403,404].includes(r.status),path+' '+r.status);await r.text();
  }
  assert.equal(seen.length,before404,'a private path reached the game server: '+seen.slice(before404).join(','));
  // WebSocket upgrades to private paths are refused and never forwarded.
  const upgradeStatus=path=>new Promise((resolve,reject)=>{
    const req=http.request(origin+prefix+path,{headers:{Connection:'Upgrade',Upgrade:'websocket',Origin:'null','Sec-WebSocket-Version':'13','Sec-WebSocket-Key':'c3ludGhldGljLWtleS0xMjM0NQ=='}});
    req.on('upgrade',()=>reject(Error('upgraded '+path)));req.on('response',r=>{r.resume();resolve(r.statusCode);});req.on('error',reject);req.end();
  });
  for(const path of ['/__thinkgrow/state','/%5f%5fTHINKGROW/socket','//__thinkgrow/x'])assert.equal(await upgradeStatus(path),404,path);
  assert.equal(seen.length,before404);
  // With the switch off (authorization refused) a private path answers exactly like any other path did before: 403.
  switchedOff=true;
  for(const path of ['/__thinkgrow/state','/index.html']){
    const r=await fetch(origin+prefix+path,{headers:{origin:'null'}});assert.equal(r.status,403,path);
    assert.deepEqual(await r.json(),{error:'서버형 게임 실행이 중지되었습니다.'});
    assert.equal(await upgradeStatus(path),403,path);
  }
  switchedOff=false;
  assert.equal(seen.length,before404);
  // Look-alikes stay open: the injected shim and ordinary game paths.
  for(const path of ['/__thinkgrow_gateway.js','/__thinkgrowth/x','/game/__thinkgrow/state','/__thinkgrow.js'])assert.equal(isPrivatePath(path),false,path);
  const shimResponse=await fetch(origin+prefix+'/__thinkgrow_gateway.js',{headers:{origin:'null'}});
  assert.equal(shimResponse.status,200);assert.match(await shimResponse.text(),/window\.ThinkgrowGame=/);
  const other=await fetch(origin+prefix+'/game/__thinkgrow/state',{headers:{origin:'null'}});assert.equal(other.status,200);await other.text();
  assert.equal(seen.at(-1),'/game/__thinkgrow/state');
});

// ---- GAME-V2: authorization cache ----
const GOOD=origin=>({origin,id_token:'synthetic-id-token',context:{class_id:'synthetic-class',role:'student',actor_id:'synthetic-student'}});
const idA='d'.repeat(32),pathOf=(id,session)=>'/api/games/server-sessions/play/'+id+'/'+session;
async function rig(t,{options={},runtimeHandler}={}) {
  const sockets=new Set(),state={calls:[],clock:1000000,grant:()=>true,delay:0};
  const runtime=http.createServer(runtimeHandler||((req,res)=>{res.writeHead(200,{'Content-Type':'text/html'});res.end('<html><head></head><body>ok</body></html>');}));
  runtime.on('connection',s=>{sockets.add(s);s.on('close',()=>sockets.delete(s));});
  const wss=new WebSocket.Server({noServer:true});
  runtime.on('upgrade',(req,socket,head)=>wss.handleUpgrade(req,socket,head,ws=>{ws.on('message',d=>ws.send('echo:'+d));}));
  const runtimeOrigin='http://127.0.0.1:'+await listen(runtime);
  let handler;
  const gateway=http.createServer((req,res)=>handler.handle(req,res).then(done=>{if(!done){res.writeHead(404);res.end();}}));
  gateway.on('upgrade',(req,socket,head)=>handler.upgrade(req,socket,head));
  const origin='http://127.0.0.1:'+await listen(gateway);
  handler=createServerGameGateway({origin,hostingOrigin:'https://synthetic.invalid',allowLocalUpstream:true,now:()=>state.clock,call:async(action,p)=>{
    assert.equal(action,'authorize');state.calls.push(p.session_id+':'+p.session);
    if(state.delay)await new Promise(r=>setTimeout(r,state.delay));
    if(!state.grant(p)){const e=Error('denied');e.status=403;throw e;}
    return GOOD(runtimeOrigin);
  },...options});
  t.after(async()=>{for(const s of sockets)s.destroy();for(const ws of wss.clients)ws.terminate();wss.close();gateway.closeAllConnections();runtime.closeAllConnections();await Promise.all([new Promise(r=>gateway.close(r)),new Promise(r=>runtime.close(r))]);});
  const get=async(id,session,path='/index.html')=>{const r=await fetch(origin+pathOf(id,session)+path,{headers:{origin:'null'}});await r.arrayBuffer();return r.status;};
  return {state,origin,get,handler};
}
test('auth cache: 100 requests inside the window and 30 concurrent requests each cost one authorize call',{timeout:20000},async t=>{
  const session='s'.repeat(43),{state,get}=await rig(t);
  for(let n=0;n<100;n++)assert.equal(await get(idA,session),200);
  assert.equal(state.calls.length,1);
  state.clock+=2999;assert.equal(await get(idA,session),200);assert.equal(state.calls.length,1);
  // Expired (3000 ms from the answer): asked again, then cached again.
  state.clock+=1;assert.equal(await get(idA,session),200);assert.equal(state.calls.length,2);
  assert.equal(await get(idA,session),200);assert.equal(state.calls.length,2);
  // 30 at once on an expired key: one call shared by all of them.
  state.clock+=5000;state.delay=60;
  const statuses=await Promise.all(Array.from({length:30},()=>get(idA,session)));
  assert.deepEqual(statuses,Array(30).fill(200));assert.equal(state.calls.length,3);
  // The shared call failing fails every waiter and leaves nothing behind. The call is held open
  // long enough for all 30 to arrive: a failure is not kept, so a request that arrived after it
  // would rightly ask again and make this count flaky on a slow machine.
  state.clock+=5000;state.grant=()=>false;state.delay=800;
  const failed=await Promise.all(Array.from({length:30},()=>get(idA,session)));
  assert.deepEqual(failed,Array(30).fill(403));assert.equal(state.calls.length,4);
  state.grant=()=>true;state.delay=0;
  assert.equal(await get(idA,session),200);assert.equal(state.calls.length,5);
});
test('auth cache: key is the session id plus the session value; failures are not kept',{timeout:20000},async t=>{
  const good='g'.repeat(43),other='o'.repeat(43),{state,get}=await rig(t);
  state.grant=p=>p.session===good;
  assert.equal(await get(idA,good),200);
  // Same id, different session value: no hit, refused, and the good entry is unaffected.
  assert.equal(await get(idA,other),403);assert.equal(state.calls.length,2);
  assert.equal(await get(idA,other),403);assert.equal(state.calls.length,3);
  assert.equal(await get(idA,good),200);assert.equal(state.calls.length,3);
  // A different id with the good session value is also a different key.
  assert.equal(await get('e'.repeat(32),good),200);assert.equal(state.calls.length,4);
  // A failure is not stored: once access exists, the very next request passes.
  state.grant=()=>false;assert.equal(await get(idA,'n'.repeat(43)),403);
  state.grant=()=>true;assert.equal(await get(idA,'n'.repeat(43)),200);
});
test('auth cache: Origin is checked on every request even when the entry is cached',{timeout:20000},async t=>{
  const session='s'.repeat(43),{state,origin}=await rig(t);
  const url=origin+pathOf(idA,session)+'/index.html';
  assert.equal((await fetch(url,{headers:{origin:'null'}})).status,200);
  const bad=await fetch(url,{headers:{origin:'https://attacker.invalid'}});assert.equal(bad.status,403);await bad.text();
  assert.equal((await fetch(url,{headers:{origin:'null'}})).status,200);assert.equal(state.calls.length,1);
});
test('auth cache never holds more than 2000 entries and drops the oldest first',{timeout:60000},async t=>{
  const {state,get}=await rig(t);
  const session=n=>String(n).padStart(43,'x'),shim='/__thinkgrow_gateway.js';
  for(let n=0;n<2100;n++)assert.equal(await get(idA,session(n),shim),200);
  assert.equal(state.calls.length,2100);
  assert.equal(await get(idA,session(2099),shim),200);assert.equal(state.calls.length,2100);
  assert.equal(await get(idA,session(100),shim),200);assert.equal(state.calls.length,2100);
  assert.equal(await get(idA,session(0),shim),200);assert.equal(state.calls.length,2101);
});
test('auth cache sweeps expired entries and evicts the oldest live one at the limit',{timeout:20000},async t=>{
  const {state,get}=await rig(t,{options:{authCacheMax:3}});
  const session=n=>String(n).padStart(43,'x'),shim='/__thinkgrow_gateway.js';
  for(let n=0;n<3;n++)await get(idA,session(n),shim);
  await get(idA,session(3),shim);                       // limit 3: entry 0 is evicted
  assert.equal(state.calls.length,4);
  await get(idA,session(2),shim);assert.equal(state.calls.length,4);
  await get(idA,session(0),shim);assert.equal(state.calls.length,5);
  state.clock+=4000;await get(idA,session(9),shim);      // everything older has expired
  const before=state.calls.length;
  await get(idA,session(9),shim);assert.equal(state.calls.length,before);
  await get(idA,session(2),shim);assert.equal(state.calls.length,before+1);
});
test('closing the room cuts open streams and sockets at the 5 s re-check and refuses new requests at once',{timeout:30000},async t=>{
  const session='s'.repeat(43);
  const {state,origin,get}=await rig(t,{options:{authCacheMs:600000},runtimeHandler:(req,res)=>{
    if(req.url==='/sse'){res.writeHead(200,{'Content-Type':'text/event-stream'});res.write('data: 1\n\n');return;}
    res.writeHead(200,{'Content-Type':'text/html'});res.end('<html><head></head><body>ok</body></html>');
  }});
  const stream=await fetch(origin+pathOf(idA,session)+'/sse',{headers:{origin:'null'}});assert.equal(stream.status,200);
  const reader=stream.body.getReader();await reader.read();
  const socket=new WebSocket(origin.replace('http:','ws:')+pathOf(idA,session)+'/socket',{headers:{origin:'null'}});
  t.after(()=>socket.terminate());
  await new Promise((resolve,reject)=>{socket.once('open',resolve);socket.once('error',reject);});
  assert.equal(await get(idA,session),200);
  const callsBefore=state.calls.length;
  const socketClosed=new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(Error('socket stayed open')),8000);socket.once('close',()=>{clearTimeout(timer);resolve();});});
  const streamEnded=(async()=>{const timer=setTimeout(()=>reader.cancel().catch(()=>{}),8000);let timedOut=false;try{for(;;){const {done}=await reader.read();if(done)break;}}catch{}finally{clearTimeout(timer);}return 'ended';})();
  state.grant=()=>false;
  // Inside the cache window a cached success is still served until a re-check notices.
  assert.equal(await get(idA,session),200);
  await socketClosed;assert.equal(await streamEnded,'ended');
  assert.ok(state.calls.length>callsBefore,'the re-check must reach authorize');
  // The re-check failure removed the entry: refused straight away, window still open.
  assert.equal(await get(idA,session),403);
});
test('event streams are exempt from the cumulative response limit; other piped responses are not',{timeout:20000},async t=>{
  const session='s'.repeat(43);
  const {origin}=await rig(t,{options:{maxPipedBytes:1000},runtimeHandler:(req,res)=>{
    const type=req.url==='/sse'?'text/event-stream; charset=utf-8':'application/octet-stream';
    res.writeHead(200,{'Content-Type':type});
    let left=10;const timer=setInterval(()=>{res.write('x'.repeat(500));if(--left===0){clearInterval(timer);res.end();}},10);
    res.on('close',()=>clearInterval(timer));
  }});
  const sse=await fetch(origin+pathOf(idA,session)+'/sse',{headers:{origin:'null'}});
  assert.equal((await sse.arrayBuffer()).byteLength,5000);
  let got=0,cut=false;
  try{const big=await fetch(origin+pathOf(idA,session)+'/big',{headers:{origin:'null'}}),reader=big.body.getReader();for(;;){const {done,value}=await reader.read();if(done)break;got+=value.length;}}catch{cut=true;}
  assert.ok(cut||got<5000,'a non-stream response over the limit must be cut (got '+got+')');
});
// 2026-11-30 rehearsal: Cloud Run's front end kept an event stream open for 3600 s after the page
// was gone, even though the game wrote to it every 15 s. The gateway ends each stream after a
// maximum age, between two events; EventSource reconnects by itself, a gone page does not.
test('event streams end after their maximum age, never inside an event',{timeout:20000},async t=>{
  const session='s'.repeat(43);let runtimeRes;const upstreamClosed={};
  const {origin}=await rig(t,{options:{streamMaxAgeMs:200,streamEndCheckMs:20},runtimeHandler:(req,res)=>{
    res.on('close',()=>{upstreamClosed[req.url]=true;});
    if(req.url==='/sse'){res.writeHead(200,{'Content-Type':'text/event-stream'});res.write('data: 1\n\n');return;}
    if(req.url==='/half'){runtimeRes=res;res.writeHead(200,{'Content-Type':'text/event-stream'});res.write('data: par');return;}
    if(req.url==='/plain'){res.writeHead(200,{'Content-Type':'application/octet-stream'});res.write('x');return;}
    res.writeHead(404);res.end();
  }});
  // Reads until the gateway ends the response (ended=true) or until ms passes (ended=false).
  const readFor=async(path,ms)=>{
    const ctrl=new AbortController(),r=await fetch(origin+pathOf(idA,session)+path,{headers:{origin:'null'},signal:ctrl.signal});
    const reader=r.body.getReader(),decoder=new TextDecoder();let text='',ended=false;const started=Date.now();
    const stop=setTimeout(()=>ctrl.abort(),ms);
    try{for(;;){const {done,value}=await reader.read();if(done){ended=true;break;}text+=decoder.decode(value,{stream:true});}}catch{}finally{clearTimeout(stop);}
    return {text,ended,took:Date.now()-started};
  };
  const quiet=await readFor('/sse',2000);
  assert.equal(quiet.text,'data: 1\n\n','nothing is added to the stream');
  assert.equal(quiet.ended,true,'the stream ends after its maximum age');
  assert.ok(quiet.took>=150,'not before its maximum age: '+quiet.took);
  await until(()=>upstreamClosed['/sse'],2000,'the game side of the stream to close');
  // Mid-event at the deadline: the end waits until the event is complete.
  const half=readFor('/half',3000);
  await new Promise(r=>setTimeout(r,500));
  assert.ok(runtimeRes&&!runtimeRes.destroyed,'an event in progress is not cut');
  runtimeRes.write('tial\n\n');
  const text=await half;
  assert.equal(text.text,'data: partial\n\n','the whole event arrives, then the stream ends');
  assert.equal(text.ended,true);
  // Other piped responses are never ended by this.
  const plain=await readFor('/plain',600);
  assert.equal(plain.text,'x');assert.equal(plain.ended,false);
});

// ---------------------------------------------------------------- GAME-V3 state keeping
// A small game server that implements the state contract, and an in-memory stand-in for
// the API's state_load/state_save (same boot/rev rules). Loopback only.
const crypto=require('node:crypto');
const {createStateSync}=require('../cloud/server_game_state_sync');
function canonical(v){if(Array.isArray(v))return '['+v.map(canonical).join(',')+']';if(v&&typeof v==='object')return '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}';return JSON.stringify(v);}
const digestOf=v=>crypto.createHash('sha256').update(canonical(v)).digest('hex');
const until=async(check,ms=4000,label='condition')=>{const end=Date.now()+ms;while(!check()){if(Date.now()>end)throw Error('timed out waiting for '+label);await new Promise(r=>setTimeout(r,10));}};
const pause=ms=>new Promise(r=>setTimeout(r,ms));
function fakeGame(){
  const g={boot:crypto.randomUUID(),classes:new Map(),stateGets:[],puts:[],violations:[],requests:[]};
  g.cls=id=>{if(!g.classes.has(id))g.classes.set(id,{loaded:false,rev:0,state:null});return g.classes.get(id);};
  g.restart=()=>{g.boot=crypto.randomUUID();g.classes.clear();};
  g.mutate=(id,fn)=>{const c=g.cls(id);fn(c.state);c.rev++;};
  const send=(res,status,value,headers={})=>{res.writeHead(status,{'content-type':'application/json',...headers});res.end(JSON.stringify(value));};
  const read=async req=>{let raw='';for await(const chunk of req)raw+=chunk;return raw;};
  g.server=http.createServer(async(req,res)=>{
    const url=new URL(req.url,'http://game.invalid');
    if(url.pathname==='/__thinkgrow/state'){
      if(req.headers['x-thinkgrow-context'])g.violations.push('context sent to state path');
      if(req.headers['x-serverless-authorization']!=='Bearer synthetic-id-token')g.violations.push('id token missing');
      const c=g.cls(url.searchParams.get('class_id'));
      if(req.method==='GET'){
        g.stateGets.push(url.searchParams.get('class_id'));
        const digest=digestOf(c.state);
        if(url.searchParams.get('have')===digest){res.writeHead(304);res.end();return;}
        return send(res,200,{boot_id:g.boot,loaded:c.loaded,rev:c.rev,digest,state:c.state});
      }
      if(req.method==='PUT'){const body=JSON.parse(await read(req));g.puts.push({class_id:url.searchParams.get('class_id'),...body});
        c.state=body.state===null?{items:[]}:body.state;c.loaded=true;c.rev=0;res.writeHead(204);res.end();return;}
    }
    const ctx=JSON.parse(Buffer.from(req.headers['x-thinkgrow-context'],'base64url'));
    g.requests.push(req.method+' '+url.pathname);
    if(url.pathname==='/api/ping'){await read(req);return send(res,200,{ok:true});} // answers before restore
    const c=g.cls(ctx.class_id);
    if(!c.loaded)return send(res,503,{error:'restoring'},{'x-thinkgrow-state':'required'});
    if(url.pathname==='/api/state')return send(res,200,c.state);
    if(url.pathname==='/api/add'&&req.method==='POST'){c.state.items.push(JSON.parse(await read(req)).item);c.rev++;return send(res,200,c.state);}
    if(url.pathname==='/events'){res.writeHead(200,{'content-type':'text/event-stream'});res.write('data: hello\n\n');return;}
    send(res,404,{});
  });
  const wss=new WebSocket.Server({noServer:true});g.wss=wss;
  g.server.on('upgrade',(req,socket,head)=>{
    const ctx=JSON.parse(Buffer.from(req.headers['x-thinkgrow-context'],'base64url'));
    if(!g.cls(ctx.class_id).loaded){socket.end('HTTP/1.1 503 Service Unavailable\r\nx-thinkgrow-state: required\r\nContent-Length: 0\r\nConnection: close\r\n\r\n');return;}
    wss.handleUpgrade(req,socket,head,ws=>ws.on('message',d=>ws.send('echo:'+d)));
  });
  return g;
}
function fakeStore(){
  const s={rows:new Map(),calls:[],failLoad:false,tokens:new Map(),tooLarge:0};
  const fail=(status,code)=>{const e=Error(code);e.status=status;e.code=code;throw e;};
  s.count=action=>s.calls.filter(c=>c.action===action).length;
  s.call=async(action,p)=>{
    s.calls.push({action,key:p.key,boot_id:p.boot_id,rev:p.rev});
    if(!p.token||s.tokens.get(p.key)!==p.token)fail(403,'SERVER_GAME_STATE_TOKEN_INVALID');
    let row=s.rows.get(p.key);
    if(action==='state_load'){
      if(s.failLoad)fail(503,'SERVER_GAME_STATE_INVALID');
      row=row||{state:null,fence:0};row.boot=p.boot_id;row.rev=-1;row.fence++;s.rows.set(p.key,row);
      return {state:row.state===null?null:structuredClone(row.state),fence:row.fence};
    }
    if(action==='state_save'){
      if(!row||row.boot!==p.boot_id||p.rev<row.rev)fail(409,'SERVER_GAME_STATE_STALE');
      if(s.tooLarge>0){s.tooLarge--;fail(413,'SERVER_GAME_STATE_TOO_LARGE');}
      row.state=structuredClone(p.state);row.rev=p.rev;return {saved:true};
    }
    fail(404,'UNKNOWN');
  };
  return s;
}
const idB='e'.repeat(32),idC='f'.repeat(32),SESSION='s'.repeat(43);
async function startGame(t,game){
  game.origin='http://127.0.0.1:'+await listen(game.server);
  const sockets=new Set();game.server.on('connection',s=>{sockets.add(s);s.on('close',()=>sockets.delete(s));});
  t.after(async()=>{for(const s of sockets)s.destroy();for(const ws of game.wss.clients)ws.terminate();game.wss.close();game.server.closeAllConnections();await new Promise(r=>game.server.close(r));});
}
async function stateRig(t,{stateOptions={},persists=true,game,store=fakeStore()}={}){
  if(!game){game=fakeGame();await startGame(t,game);}
  const logs=[],rig={game,store,logs,revoked:false};
  // idA -> class-a, idB -> class-b, idC -> context class-c but a key for class-a (must be ignored).
  const scopes={[idA]:['class-a','class-a'],[idB]:['class-b','class-b'],[idC]:['class-c','class-a']};
  let handler;
  const gateway=http.createServer((req,res)=>handler.handle(req,res).then(done=>{if(!done){res.writeHead(404);res.end();}}));
  gateway.on('upgrade',(req,socket,head)=>handler.upgrade(req,socket,head));
  const origin='http://127.0.0.1:'+await listen(gateway);
  handler=createServerGameGateway({origin,hostingOrigin:'https://synthetic.invalid',allowLocalUpstream:true,authCacheMs:0,
    stateOptions:{writeDelayMs:60,periodMs:150,log:entry=>logs.push(entry),...stateOptions},
    call:async(action,p)=>{
      if(action!=='authorize')return store.call(action,p);
      if(rig.revoked){const e=Error('room closed');e.status=403;throw e;}
      const [cls,keyCls]=scopes[p.session_id],key='server-install-'+'9'.repeat(32)+'__'+keyCls;
      store.tokens.set(key,'state-token-'+keyCls);
      return {origin:game.origin,id_token:'synthetic-id-token',context:{class_id:cls,role:'student',actor_id:'synthetic-student'},
              ui:null,state:persists?{key,token:'state-token-'+keyCls}:null};
    }});
  t.after(async()=>{handler.close();gateway.closeAllConnections();await new Promise(r=>gateway.close(r));});
  rig.origin=origin;rig.handler=handler;
  rig.key=cls=>'server-install-'+'9'.repeat(32)+'__'+cls;
  rig.send=async(id,path,init={})=>{
    const r=await fetch(origin+pathOf(id,SESSION)+path,{...init,headers:{origin:'null','content-type':'application/json',...(init.headers||{})}});
    const text=await r.text();let body=null;try{body=JSON.parse(text);}catch{}
    return {status:r.status,headers:r.headers,body};
  };
  rig.ready=async(id,cls)=>{await rig.send(id,'/api/state');await until(()=>game.cls(cls).loaded,4000,'restore of '+cls);};
  rig.stream=async id=>{const r=await fetch(origin+pathOf(id,SESSION)+'/events',{headers:{origin:'null'}});assert.equal(r.status,200);const reader=r.body.getReader();await reader.read();return reader;};
  rig.secretsLeaked=()=>/state-token|synthetic-id-token|사과|배|items/.test(JSON.stringify(logs));
  return rig;
}
test('state: first request answers 503 + Retry-After, restore runs, a restart brings the saved state back',{timeout:20000},async t=>{
  const rig=await stateRig(t),{game,store}=rig;
  const first=await rig.send(idA,'/api/state');
  assert.equal(first.status,503);assert.equal(first.headers.get('retry-after'),'1');
  assert.equal(first.headers.get('x-thinkgrow-state'),null);
  await until(()=>game.cls('class-a').loaded,4000,'restore');
  // Nothing saved yet: the game is told to start empty with state null.
  assert.deepEqual(game.puts,[{class_id:'class-a',state:null}]);
  assert.deepEqual((await rig.send(idA,'/api/state')).body,{items:[]});
  assert.equal((await rig.send(idA,'/api/add',{method:'POST',body:JSON.stringify({item:'사과'})})).status,200);
  await until(()=>store.rows.get(rig.key('class-a'))?.state?.items?.includes('사과'),4000,'save after write');
  // Restart: new boot id, empty memory.
  game.restart();
  const again=await rig.send(idA,'/api/state');
  assert.equal(again.status,503);assert.equal(again.headers.get('retry-after'),'1');
  await until(()=>game.cls('class-a').loaded,4000,'second restore');
  assert.deepEqual((await rig.send(idA,'/api/state')).body,{items:['사과']});
  assert.deepEqual(game.puts[1],{class_id:'class-a',state:{items:['사과']}});
  const loads=store.calls.filter(c=>c.action==='state_load');
  assert.equal(loads.length,2);assert.notEqual(loads[0].boot_id,loads[1].boot_id);
  assert.deepEqual(game.violations,[]);
  assert.equal(rig.secretsLeaked(),false);
});
test('state: a failed load sends no PUT, and a state the game has not loaded is never saved',{timeout:20000},async t=>{
  const rig=await stateRig(t),{game,store}=rig;
  await rig.ready(idA,'class-a');
  await rig.send(idA,'/api/add',{method:'POST',body:JSON.stringify({item:'배'})});
  await until(()=>store.rows.get(rig.key('class-a'))?.state?.items?.length===1,4000,'first save');
  store.failLoad=true;game.restart();
  const loadsBefore=store.count('state_load'),putsBefore=game.puts.length;
  assert.equal((await rig.send(idA,'/api/state')).status,503);
  await until(()=>store.count('state_load')>loadsBefore,4000,'load attempt');await pause(150);
  assert.equal(game.puts.length,putsBefore);assert.equal(game.cls('class-a').loaded,false);
  assert.ok(rig.logs.some(e=>e.step==='restore_load_failed'&&e.status===503&&e.code==='SERVER_GAME_STATE_INVALID'));
  // A write the game answers before restore still runs the save path: the game reports
  // loaded=false, so nothing is sent to state_save.
  const savesBefore=store.count('state_save'),getsBefore=game.stateGets.length;
  assert.equal((await rig.send(idA,'/api/ping',{method:'POST',body:'{}'})).status,200);
  await until(()=>game.stateGets.length>getsBefore,4000,'save attempt');await pause(150);
  assert.equal(store.count('state_save'),savesBefore);
  assert.deepEqual(store.rows.get(rig.key('class-a')).state,{items:['배']});
  store.failLoad=false;
  await rig.ready(idA,'class-a');
  assert.deepEqual((await rig.send(idA,'/api/state')).body,{items:['배']});
  assert.equal(rig.secretsLeaked(),false);
});
test('state: classes never share a key, and a key for another class is ignored',{timeout:20000},async t=>{
  const rig=await stateRig(t),{game,store}=rig;
  await rig.ready(idA,'class-a');
  await rig.send(idA,'/api/add',{method:'POST',body:JSON.stringify({item:'A'})});
  await rig.ready(idB,'class-b');
  assert.deepEqual((await rig.send(idB,'/api/state')).body,{items:[]});
  await rig.send(idB,'/api/add',{method:'POST',body:JSON.stringify({item:'B'})});
  await until(()=>store.rows.get(rig.key('class-a'))?.state?.items?.[0]==='A'&&store.rows.get(rig.key('class-b'))?.state?.items?.[0]==='B',4000,'both saves');
  assert.deepEqual([...store.rows.keys()].sort(),[rig.key('class-a'),rig.key('class-b')]);
  assert.ok(store.calls.every(c=>c.key===rig.key('class-a')||c.key===rig.key('class-b')));
  assert.deepEqual(game.puts.map(p=>p.class_id),['class-a','class-b']);
  // Context class-c with a key that names class-a: no state call, no PUT, no game state request.
  const calls=store.calls.length,gets=game.stateGets.length;
  assert.equal((await rig.send(idC,'/api/state')).status,503);
  await rig.send(idC,'/api/ping',{method:'POST',body:'{}'});await pause(250);
  assert.equal(store.calls.length,calls);assert.equal(game.stateGets.length,gets);
  assert.equal(game.cls('class-c').loaded,false);
});
test('state: writes within the delay share one save; unchanged state (304) is never sent',{timeout:20000},async t=>{
  const rig=await stateRig(t,{stateOptions:{writeDelayMs:250,periodMs:60000}}),{game,store}=rig;
  await rig.ready(idA,'class-a');
  const saves=store.count('state_save'),gets=game.stateGets.length;
  await Promise.all([1,2,3,4,5].map(n=>rig.send(idA,'/api/add',{method:'POST',body:JSON.stringify({item:n})})));
  await until(()=>store.count('state_save')>saves,4000,'coalesced save');await pause(400);
  assert.equal(store.count('state_save'),saves+1);assert.equal(game.stateGets.length,gets+1);
  assert.deepEqual(store.rows.get(rig.key('class-a')).state.items.sort(),[1,2,3,4,5]);
  // A write that changes nothing: the game answers 304 to have=<digest>, state_save is not called.
  await rig.send(idA,'/api/ping',{method:'POST',body:'{}'});
  await until(()=>game.stateGets.length>gets+1,4000,'second check');await pause(100);
  assert.equal(store.count('state_save'),saves+1);
  // GET requests never schedule a save.
  const before=game.stateGets.length;
  for(let n=0;n<5;n++)await rig.send(idA,'/api/state');
  await pause(400);assert.equal(game.stateGets.length,before);
});
test('state: open streams save every period; the last close saves at once; nothing changed means no save',{timeout:20000},async t=>{
  const rig=await stateRig(t,{stateOptions:{periodMs:150}}),{game,store}=rig;
  await rig.ready(idA,'class-a');
  const reader=await rig.stream(idA);
  const saves=store.count('state_save');
  game.mutate('class-a',s=>s.items.push('period'));
  await until(()=>store.count('state_save')>saves,4000,'periodic save');
  const after=store.count('state_save'),gets=game.stateGets.length;
  await pause(500);
  assert.ok(game.stateGets.length>=gets+2,'periodic checks keep running');
  assert.equal(store.count('state_save'),after,'unchanged state is not saved');
  await reader.cancel();
  // Slow period: the final save after the last close must not wait for it.
  const slow=await stateRig(t,{game,store,stateOptions:{periodMs:60000}});
  const reader2=await slow.stream(idA);
  game.mutate('class-a',s=>s.items.push('final'));
  const before=store.count('state_save');
  await pause(100);assert.equal(store.count('state_save'),before);
  await reader2.cancel();
  await until(()=>store.rows.get(rig.key('class-a'))?.state?.items?.includes('final'),3000,'final save after close');
});
test('state: the last save still happens after the room is closed',{timeout:20000},async t=>{
  const rig=await stateRig(t,{stateOptions:{periodMs:60000}}),{game,store}=rig;
  await rig.ready(idA,'class-a');
  const reader=await rig.stream(idA);
  game.mutate('class-a',s=>s.items.push('closing'));
  rig.revoked=true;
  assert.equal((await rig.send(idA,'/api/state')).status,403);
  await reader.cancel();
  await until(()=>store.rows.get(rig.key('class-a'))?.state?.items?.includes('closing'),3000,'save after close');
});
test('state: WebSocket upgrade answered 503 + required starts the restore; the socket counts as a connection',{timeout:20000},async t=>{
  const rig=await stateRig(t,{stateOptions:{periodMs:60000}}),{game,store}=rig;
  const url=rig.origin.replace('http:','ws:')+pathOf(idA,SESSION)+'/socket';
  const refused=new WebSocket(url,{headers:{origin:'null'}});
  refused.on('error',()=>{});
  await new Promise(resolve=>refused.once('close',resolve));
  await until(()=>game.cls('class-a').loaded,4000,'restore from upgrade');
  const socket=new WebSocket(url,{headers:{origin:'null'}});t.after(()=>socket.terminate());
  await new Promise((resolve,reject)=>{socket.once('open',resolve);socket.once('error',reject);});
  game.mutate('class-a',s=>s.items.push('ws'));
  const closed=new Promise(r=>socket.once('close',r));socket.close();await closed;
  await until(()=>store.rows.get(rig.key('class-a'))?.state?.items?.includes('ws'),3000,'save after socket close');
});
test('state: two gateways saving the same game keep the newest state',{timeout:20000},async t=>{
  const first=await stateRig(t,{stateOptions:{periodMs:40}}),{game,store}=first;
  const second=await stateRig(t,{game,store,stateOptions:{periodMs:55}});
  await first.ready(idA,'class-a');
  const r1=await first.stream(idA),r2=await second.stream(idA);
  for(let n=0;n<30;n++){game.mutate('class-a',s=>s.items.push(n));await pause(7);}
  await pause(300);await r1.cancel();await r2.cancel();
  await until(()=>store.rows.get(first.key('class-a')).rev===game.cls('class-a').rev,3000,'newest rev saved');
  assert.deepEqual(store.rows.get(first.key('class-a')).state,game.cls('class-a').state);
});
test('state: a game without persists_data never sees a state request; answers are as in V2',{timeout:20000},async t=>{
  const rig=await stateRig(t,{persists:false}),{game,store}=rig;
  const first=await rig.send(idA,'/api/state');
  assert.equal(first.status,503);
  assert.equal(first.headers.get('retry-after'),null);assert.equal(first.headers.get('x-thinkgrow-state'),null);
  await rig.send(idA,'/api/ping',{method:'POST',body:'{}'});
  game.cls('class-a').loaded=true;game.cls('class-a').state={items:[]};
  const page=await rig.send(idA,'/api/state');
  assert.equal(page.status,200);assert.equal(page.headers.get('retry-after'),null);
  const reader=await rig.stream(idA);
  game.mutate('class-a',s=>s.items.push('x'));await pause(400);await reader.cancel();await pause(150);
  const socket=new WebSocket(rig.origin.replace('http:','ws:')+pathOf(idA,SESSION)+'/socket',{headers:{origin:'null'}});
  await new Promise((resolve,reject)=>{socket.once('open',resolve);socket.once('error',reject);});
  const closed=new Promise(r=>socket.once('close',r));socket.close();await closed;await pause(150);
  assert.equal(game.stateGets.length,0);assert.equal(game.puts.length,0);assert.equal(store.calls.length,0);
  assert.deepEqual(rig.logs,[]);
});
test('state sync: 413 is retried next time, 409 pauses only the refused boot and rev, idle entries are dropped',{timeout:20000},async t=>{
  const game=fakeGame();await startGame(t,game);
  const store=fakeStore(),logs=[],key='server-install-'+'7'.repeat(32)+'__class-a';store.tokens.set(key,'tok-secret');
  const sync=createStateSync({call:store.call,upstream:ctx=>new URL(ctx.origin),log:e=>logs.push(e),writeDelayMs:20,periodMs:60000});
  t.after(()=>sync.close());
  const ctx={origin:game.origin,id_token:'synthetic-id-token',context:{class_id:'class-a'},state:{key,token:'tok-secret'}};
  sync.required(ctx);await until(()=>game.cls('class-a').loaded,3000,'restore');
  await until(()=>sync.size()===0,3000,'entry dropped after restore');
  game.mutate('class-a',s=>s.items.push(1));
  store.tooLarge=1;sync.wrote(ctx);
  await until(()=>logs.some(e=>e.step==='save_too_large'),3000,'413 logged');
  await until(()=>sync.size()===0,3000,'entry dropped after failed save');
  sync.wrote(ctx);
  await until(()=>store.rows.get(key)?.state?.items?.length===1,3000,'retry saved');
  // The row moves to another boot (another instance restored): this boot is refused once,
  // and the same boot and rev are not sent again while the entry lives.
  const close=sync.open(ctx);
  store.rows.get(key).boot='other-boot';
  game.mutate('class-a',s=>s.items.push(2));
  sync.wrote(ctx);await until(()=>logs.some(e=>e.step==='save_stale'),3000,'409 logged');
  const saves=store.count('state_save');
  sync.wrote(ctx);await pause(150);
  assert.equal(store.count('state_save'),saves,'same boot and rev are not sent again');
  // A newer rev from the same boot is tried again.
  store.rows.get(key).boot=game.boot;
  game.mutate('class-a',s=>s.items.push(3));
  sync.wrote(ctx);await until(()=>store.rows.get(key).state.items.length===3,3000,'newer rev saved');
  close();await until(()=>sync.size()===0,3000,'entry dropped after the last close');
  assert.ok(!/tok-secret|synthetic-id-token/.test(JSON.stringify(logs)));
  // A context whose key does not end with its class is ignored.
  sync.required({...ctx,context:{class_id:'class-b'}});assert.equal(sync.size(),0);
  // After close() nothing new is scheduled.
  sync.close();sync.wrote(ctx);assert.equal(sync.size(),0);
});

// ---------------------------------------------------------------------------
// GAME-V5 asset packs
// ---------------------------------------------------------------------------
const vm=require('node:vm'),nodeCrypto=require('node:crypto');
const assets=require('../cloud/server_game_assets');
const BUCKET='https://storage.googleapis.com/synthetic-asset-bucket';
const PACK={id:'eduworld-library',version:'2026.11.20',base:BUCKET};
const sha256=value=>nodeCrypto.createHash('sha256').update(value).digest('hex');
const LS=String.fromCharCode(0x2028),PS=String.fromCharCode(0x2029),BS=String.fromCharCode(92);
// A gateway whose answers carry `packs` (or nothing when undefined), with the fixed inputs that
// produced the V3 digests below (origin is only a string here; requests use the real port).
async function assetGateway(t,getPacks,{allowLocalUpstream=true}={}){
  const id='e'.repeat(32),session='w'.repeat(43),prefix='/api/games/server-sessions/play/'+id+'/'+session;
  const runtime=http.createServer((req,res)=>{res.writeHead(200,{'Content-Type':'text/html'});res.end('<html><head></head><body>golden</body></html>');});
  const upstream='http://127.0.0.1:'+await listen(runtime);
  let handler;
  const gateway=http.createServer((req,res)=>handler.handle(req,res).then(done=>{if(!done){res.writeHead(404);res.end();}}));
  const base='http://127.0.0.1:'+await listen(gateway);
  handler=createServerGameGateway({origin:'http://127.0.0.1:47999',hostingOrigin:'https://synthetic.invalid',allowLocalUpstream,authCacheMs:0,call:async action=>{
    const packs=getPacks(),extra=packs===undefined?{}:{asset_packs:packs};
    if(action==='exchange')return {session_id:id,session,entry:'/index.html',ttl:3600,role:'student',class_id:'synthetic-class',...extra};
    return {origin:upstream,id_token:'t',context:{actor_id:'a',role:'student',game_id:'g',class_id:'synthetic-class',room_code:'R',run_id:'run',version:'1.0.0',display_name:'플레이어-0001'},...extra};
  }});
  t.after(async()=>{handler.close();gateway.closeAllConnections();runtime.closeAllConnections();await Promise.all([new Promise(r=>gateway.close(r)),new Promise(r=>runtime.close(r))]);});
  return {
    prefix,
    launch:async()=>{const r=await fetch(base+'/server-game-launch',{method:'POST',headers:{Origin:'https://synthetic.invalid','Content-Type':'application/x-www-form-urlencoded'},body:'ticket=x'});assert.equal(r.status,200);return {html:await r.text(),csp:r.headers.get('content-security-policy')};},
    shim:async()=>{const r=await fetch(base+prefix+'/__thinkgrow_gateway.js',{headers:{origin:'null'}});assert.equal(r.status,200);return r.text();},
    page:async()=>{const r=await fetch(base+prefix+'/index.html',{headers:{origin:'null'}});assert.equal(r.status,200);return {html:await r.text(),csp:r.headers.get('content-security-policy')};},
  };
}
// Digests of the GAME-V3 gateway's output for the inputs above (cloud/server_game_gateway.js at f621015b).
// D3B-3: launch digest recomputed once; the only change is the student back link (/student/essay.html).
const V3={launch:'65fdb55fa7099a8ef9836c4c8a61d582f0f46356c18d6d361f81f179a919bfcf',csp:'c0d85db61667d69c4aa3a19eb18b76cbb023858b0211a3121323ed0ab571e9a0',
  shim:'68702a360fe124db0122cdbf6f1990b48f5049fc2616dc86ba2a3c7b37dbe048',page:'1cd5076edbbf2765c106c22806582fc02209b72b250ee05115d11ea225086f42'};
const LAUNCH_CSP="default-src 'none'; frame-src 'self'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'";

test('asset packs: a game without packs gets the V3 launch page, CSP and injected script byte for byte',{timeout:20000},async t=>{
  let packs;
  const g=await assetGateway(t,()=>packs);
  const local={...PACK,base:'http://127.0.0.1:9'};
  for(const value of [undefined,null,[],{},'x',[null],[{...PACK,id:'BAD'}],[{...PACK,base:BUCKET+'/'}],[{...PACK,base:'http://storage.googleapis.com/synthetic-asset-bucket'}],
    [{...PACK,version:'..'}],[{...PACK,version:'1"'}],[{id:PACK.id,version:PACK.version}]]){
    packs=value;
    const launch=await g.launch(),shim=await g.shim(),page=await g.page();
    const label=JSON.stringify(value);
    assert.equal(launch.csp,LAUNCH_CSP,label);
    assert.equal(sha256(launch.html),V3.launch,label);assert.equal(sha256(launch.csp),V3.csp,label);
    assert.equal(sha256(shim),V3.shim,label);assert.equal(sha256(page.html),V3.page,label);
    assert.doesNotMatch(launch.html,/<script/,label);assert.doesNotMatch(shim,/assets/,label);
  }
  // A loopback bucket is dropped unless the test-only option is on (the launch page needs no upstream).
  const strict=await assetGateway(t,()=>[local],{allowLocalUpstream:false});
  const launch=await strict.launch();
  assert.equal(sha256(launch.html),V3.launch);assert.equal(launch.csp,LAUNCH_CSP);
});

test('asset packs: launch page gets one nonce script, a nonce-only script-src and the bucket paths only',{timeout:20000},async t=>{
  const other={id:'sound-pack',version:'3',base:'https://storage.googleapis.com/synthetic-sound-bucket'};
  let packs=[PACK];
  const g=await assetGateway(t,()=>packs);
  const nonces=new Set();
  for(let n=0;n<5;n++){
    const {html,csp}=await g.launch();
    const scripts=html.match(/<script\b[^>]*>/g);
    assert.equal(scripts.length,1);
    const nonce=scripts[0].match(/^<script nonce="([A-Za-z0-9_-]+)">$/)[1];
    assert.ok(nonce.length>=22,'nonce carries at least 128 bits');
    nonces.add(nonce);
    assert.equal(csp,LAUNCH_CSP+"; script-src 'nonce-"+nonce+"'; connect-src "+BUCKET+'/');
    assert.doesNotMatch(csp,/unsafe-eval|script-src[^;]*unsafe-inline/);
    // The iframe and the link are exactly as without packs; the script sits right before the iframe.
    assert.ok(html.includes('</script><iframe title="게임 활동" referrerpolicy="no-referrer" sandbox="allow-scripts allow-forms" style="display:block;width:100%;height:92vh;border:0" src="'+g.prefix+'/index.html"></iframe>'));
    assert.equal(html.split('</script>').length,2);
  }
  assert.equal(nonces.size,5,'a fresh nonce for every response');
  packs=[PACK,other,{...PACK,version:'other'},{...other,id:'third-pack'}];
  const {csp}=await g.launch();
  assert.match(csp,new RegExp("; connect-src "+BUCKET.replace(/[./]/g,c=>BS+c)+"/ https://storage[.]googleapis[.]com/synthetic-sound-bucket/$"));
  // At most four packs; duplicates of an id are dropped.
  packs=[PACK,other,{...other,id:'p3'},{...other,id:'p4'},{...other,id:'p5',base:'https://storage.googleapis.com/fifth-bucket'}];
  assert.doesNotMatch((await g.launch()).csp,/fifth-bucket/);
  // The game's own CSP is untouched: the bucket is never reachable from the iframe.
  packs=[PACK];
  const page=await g.page();
  assert.doesNotMatch(page.csp,/storage\.googleapis\.com|nonce-/);
  assert.equal(page.csp,"sandbox allow-scripts allow-forms; default-src http://127.0.0.1:47999 data: blob:; script-src http://127.0.0.1:47999 'unsafe-inline' blob:; style-src http://127.0.0.1:47999 'unsafe-inline'; connect-src http://127.0.0.1:47999 ws://127.0.0.1:47999; base-uri 'none'; frame-ancestors http://127.0.0.1:47999; form-action http://127.0.0.1:47999");
});

test('asset packs: the injected script adds ThinkgrowGame.assets with {id, version} only',{timeout:20000},async t=>{
  let packs;
  const g=await assetGateway(t,()=>packs);
  const plain=await g.shim();
  packs=[PACK];
  const shim=await g.shim(),page=await g.page();
  assert.ok(shim.startsWith(plain+String.fromCharCode(10)+'('),'the V3 script comes first, unchanged');
  for(const text of [shim,page.html]){
    assert.ok(text.includes('{"id":"eduworld-library","version":"2026.11.20"}'));
    assert.ok(!text.includes('synthetic-asset-bucket'),'the bucket address never reaches the game');
  }
  assert.equal(page.html.split('</script>').length,2);
  // Run the injected script in a fake game window and look at what it exposes.
  const posted=[],listeners=[];
  const parent={postMessage:(message,target)=>posted.push({message,target})};
  const win={addEventListener:(type,fn)=>{if(type==='message')listeners.push(fn);},parent,location:{origin:'http://127.0.0.1:47999'},
    fetch(){},XMLHttpRequest:function(){},WebSocket:class{},EventSource:undefined};
  win.XMLHttpRequest.prototype.open=function(){};
  win.window=win;
  const timers=[];
  vm.runInNewContext(shim,{window:win,location:win.location,XMLHttpRequest:win.XMLHttpRequest,Request:class{},
    setTimeout:(fn,ms)=>{timers.push({fn,ms});return timers.length;},clearTimeout:()=>{},TextDecoder,ArrayBuffer});
  const a=win.ThinkgrowGame.assets;
  assert.deepEqual(JSON.parse(JSON.stringify(a.packs)),[{id:'eduworld-library',version:'2026.11.20'}]);
  assert.ok(Object.isFrozen(a));
  const hash='ab'.repeat(32);
  const loaded=a.load({hash});
  assert.deepEqual(JSON.parse(JSON.stringify(posted[0].message)),{type:'tg-asset',id:1,pack:'eduworld-library',hash,kind:'glb'});
  assert.equal(posted[0].target,'*');
  const bytes=new Uint8Array([1,2,3]).buffer;
  // An answer from any window but the parent is ignored.
  listeners.forEach(fn=>fn({source:{},data:{type:'tg-asset-result',id:1,ok:true,buffer:new ArrayBuffer(9)}}));
  listeners.forEach(fn=>fn({source:parent,data:{type:'tg-asset-result',id:1,ok:true,buffer:bytes}}));
  assert.equal(await loaded,bytes);
  const failed=a.load({hash:'x',kind:'json'});
  assert.equal(posted[1].message.kind,'json');
  listeners.forEach(fn=>fn({source:parent,data:{type:'tg-asset-result',id:2,ok:false,error:'bad-hash'}}));
  await assert.rejects(failed,/bad-hash/);
  const manifest=a.manifest();
  assert.deepEqual(JSON.parse(JSON.stringify(posted[2].message)),{type:'tg-asset',id:3,pack:'eduworld-library',manifest:true});
  listeners.forEach(fn=>fn({source:parent,data:{type:'tg-asset-result',id:3,ok:true,buffer:new TextEncoder().encode('{"version":"2026.11.20"}').buffer}}));
  assert.deepEqual(JSON.parse(JSON.stringify(await manifest)),{version:'2026.11.20'});
  // No answer within 60 s: the request fails.
  const late=a.load({hash});
  const timer=timers[timers.length-1];assert.equal(timer.ms,60000);timer.fn();
  await assert.rejects(late,/timeout/);
});

test('asset packs: values that slipped past the checks cannot break out of the launch script',()=>{
  const hostile=[{id:'a"</script><script>alert(1)</script>',version:"'"+LS+PS+'<!--',base:'https://storage.googleapis.com/b"x'+LS},
    {id:'x',version:'1',base:BUCKET+'</script>'}];
  const {script,csp}=assets.launchAssets(hostile);
  assert.ok(script.startsWith('<script nonce="'));
  assert.equal(script.indexOf('</script>'),script.length-'</script>'.length);
  assert.ok(!/<!--|<script>/.test(script.slice(8)));
  assert.ok(!script.includes(LS)&&!script.includes(PS));
  const body=script.replace(/^<script nonce="[^"]+">/,'').replace(/<\/script>$/,'');
  new vm.Script(body);
  // The JSON argument still decodes to exactly the values given.
  let seen;
  const source='('+assets.launchAssetBroker.toString()+')';
  assert.ok(body.startsWith(source+'(')&&body.endsWith(');'),'fixed source, then only the JSON argument');
  vm.runInNewContext('(function(p){seen(p);})('+body.slice(source.length+1),{seen:p=>{seen=p;}});
  assert.deepEqual(JSON.parse(JSON.stringify(seen)),hostile);
  assert.ok(csp.startsWith("; script-src 'nonce-"));
  const client=assets.clientScript(hostile);
  assert.ok(!/<\/script|<!--/i.test(client)&&!client.includes(LS)&&!client.includes(PS));
  assert.ok(!client.includes('storage.googleapis.com'));
  new vm.Script(client);
  assert.equal(assets.scriptJson('<>&'+LS+PS),'"'+[BS+'u003c',BS+'u003e',BS+'u0026',BS+'u2028',BS+'u2029'].join('')+'"');
  // The checked list drops every hostile entry before it gets near a page.
  assert.deepEqual(assets.approvedPacks(hostile,true),[]);
});

test('asset packs: only storage.googleapis.com bases pass, loopback only with the test option',()=>{
  const ok=assets.approvedPacks([PACK]);assert.deepEqual(ok,[PACK]);
  for(const base of [BUCKET+'/',BUCKET+'?x',BUCKET+'#x',BUCKET+'/sub','http://storage.googleapis.com/synthetic-asset-bucket','https://storage.googleapis.com.attacker.invalid/b',
    'https://storage.googleapis.com/UPPER','https://storage.googleapis.com/'+'a'.repeat(64),'https://x@storage.googleapis.com/bucket','https://storage.googleapis.com:443/bucket',
    BUCKET+'\n','http://127.0.0.1:9','http://localhost:9','http://127.0.0.1:9/x','https://127.0.0.1:9'])
    assert.deepEqual(assets.approvedPacks([{...PACK,base}]),[],base);
  assert.deepEqual(assets.approvedPacks([{...PACK,base:'http://127.0.0.1:9'}],true),[{...PACK,base:'http://127.0.0.1:9'}]);
  assert.deepEqual(assets.approvedPacks([{...PACK,base:'http://localhost:9'}],true),[]);
  assert.deepEqual(assets.approvedPacks([{...PACK,base:'http://127.0.0.1:9'}],'yes'),[]);
  const proto=JSON.parse('{"__proto__":{"id":"eduworld-library","version":"1","base":"'+BUCKET+'"}}');
  assert.deepEqual(assets.approvedPacks([proto]),[]);
  // The production entry point never passes the loopback option.
  const runtimeSource=require('node:fs').readFileSync(require('node:path').join(__dirname,'..','cloud','games_runtime.js'),'utf8');
  assert.match(runtimeSource,/createServerGameGateway\(\{call:[^\n]*origin,hostingOrigin\}\)/);
  assert.doesNotMatch(runtimeSource,/allowLocalUpstream/);
});

// Runs the launch page script in a fake window. `fetchImpl(url, init)` stands in for the network.
function broker(packs,fetchImpl){
  const posted=[],listeners=[];
  const game={postMessage:(message,target,transfer)=>posted.push({message,target,transfer})};
  const frame={contentWindow:game};
  const win={addEventListener:(type,fn)=>{if(type==='message')listeners.push(fn);},crypto:nodeCrypto.webcrypto};
  const body=assets.launchAssets(packs).script.replace(/^<script nonce="[^"]+">/,'').replace(/<\/script>$/,'');
  vm.runInNewContext(body,{window:win,document:{getElementsByTagName:()=>[frame]},fetch:fetchImpl,setTimeout,TextDecoder});
  const send=(data,source=game)=>listeners.forEach(fn=>fn({source,data}));
  const settled=n=>new Promise((resolve,reject)=>{const start=Date.now();const tick=()=>posted.length>=n?resolve(posted):Date.now()-start>10000?reject(Error('only '+posted.length+' answers')):setTimeout(tick,5);tick();});
  return {posted,send,settled,game};
}
const blob=text=>{const bytes=new TextEncoder().encode(text);return {bytes,hash:sha256(bytes)};};

test('asset broker: builds addresses itself, checks requests, hashes and sizes, answers only the game',{timeout:20000},async()=>{
  const files=new Map(),calls=[];
  const good=blob('synthetic glb bytes'),json=blob('{"items":[1]}'),wrong=blob('expected');
  files.set(BUCKET+'/blobs/'+good.hash.slice(0,2)+'/'+good.hash+'.glb',good.bytes);
  files.set(BUCKET+'/blobs/'+json.hash.slice(0,2)+'/'+json.hash+'.json',json.bytes);
  files.set(BUCKET+'/blobs/'+wrong.hash.slice(0,2)+'/'+wrong.hash+'.glb',new TextEncoder().encode('tampered'));
  files.set(BUCKET+'/packs/eduworld-library/2026.11.20/pack.json',new TextEncoder().encode('{"version":"2026.11.20"}'));
  const b=broker([PACK],async(url,init)=>{
    calls.push({url,init});
    if(url.endsWith('big.glb'))return new Response(new Uint8Array(20*1024*1024+1),{status:200});
    const bytes=files.get(url);return bytes?new Response(bytes,{status:200}):new Response('missing',{status:404});
  });
  b.send({type:'tg-asset',id:1,pack:'eduworld-library',hash:good.hash,kind:'glb'});
  b.send({type:'tg-asset',id:'two',pack:'eduworld-library',hash:json.hash,kind:'json'});
  b.send({type:'tg-asset',id:3,pack:'eduworld-library',manifest:true});
  b.send({type:'tg-asset',id:4,pack:'eduworld-library',hash:wrong.hash,kind:'glb'});
  await b.settled(4);
  const byId=id=>b.posted.find(p=>p.message.id===id);
  assert.deepEqual(Buffer.from(byId(1).message.buffer),Buffer.from(good.bytes));
  assert.equal(byId(1).transfer.length,1);assert.equal(byId(1).transfer[0],byId(1).message.buffer);assert.equal(byId(1).target,'*');
  assert.deepEqual(Buffer.from(byId('two').message.buffer),Buffer.from(json.bytes));
  assert.equal(new TextDecoder().decode(byId(3).message.buffer),'{"version":"2026.11.20"}');
  assert.deepEqual({...byId(4).message},{type:'tg-asset-result',id:4,ok:false,error:'hash-mismatch'});
  for(const call of calls)assert.deepEqual({...call.init},{mode:'cors',credentials:'omit',referrerPolicy:'no-referrer',redirect:'error'});
  assert.deepEqual(calls.map(c=>c.url).sort(),[...files.keys()].sort());
  // Refused before any network call.
  const before=calls.length;b.posted.length=0;
  const refused=[[{id:10,pack:'other-pack',hash:good.hash,kind:'glb'},'pack-not-approved'],[{id:11,pack:'eduworld-library',hash:good.hash.toUpperCase(),kind:'glb'},'bad-hash'],
    [{id:12,pack:'eduworld-library',hash:'../'+good.hash.slice(3),kind:'glb'},'bad-hash'],[{id:13,pack:'eduworld-library',hash:good.hash+'\n',kind:'glb'},'bad-hash'],
    [{id:14,pack:'eduworld-library',hash:good.hash,kind:'png'},'bad-kind'],[{id:15,pack:'eduworld-library',hash:good.hash},'bad-kind'],
    [{id:16,pack:'__proto__',hash:good.hash,kind:'glb'},'pack-not-approved'],[{id:17,pack:{toString:()=>'eduworld-library'},hash:good.hash,kind:'glb'},'pack-not-approved'],
    [{id:18,pack:'eduworld-library',url:'https://attacker.invalid/x',hash:'https://attacker.invalid/x',kind:'glb'},'bad-hash'],
    [{id:1.5,pack:'eduworld-library',hash:good.hash,kind:'glb'},'bad-id',null],[{id:'x'.repeat(65),pack:'eduworld-library',hash:good.hash,kind:'glb'},'bad-id',null],
    [{id:{},pack:'eduworld-library',hash:good.hash,kind:'glb'},'bad-id',null],[{id:Infinity,pack:'eduworld-library',hash:good.hash,kind:'glb'},'bad-id',null]];
  for(const [request,error,id=request.id] of refused){
    b.posted.length=0;b.send({type:'tg-asset',...request});
    assert.equal(b.posted.length,1,JSON.stringify(request));
    assert.deepEqual({...b.posted[0].message},{type:'tg-asset-result',id,ok:false,error});
  }
  assert.equal(calls.length,before);
  // Messages from any other window, or of another type, are ignored completely.
  b.posted.length=0;
  b.send({type:'tg-asset',id:20,pack:'eduworld-library',hash:'cd'.repeat(32),kind:'glb'},{});
  b.send({type:'tg-asset',id:21,pack:'eduworld-library',hash:'cd'.repeat(32),kind:'glb'},null);
  b.send({type:'other',id:22});b.send('tg-asset');b.send(null);
  await new Promise(r=>setTimeout(r,50));
  assert.equal(b.posted.length,0);assert.equal(calls.length,before);
  // Over 20 MB is an error; a 404 is not retried.
  b.posted.length=0;
  const bigCalls=[];
  const big=broker([{...PACK,base:'http://127.0.0.1:9'}],async url=>{bigCalls.push(url);return url.endsWith('.glb')?new Response(new Uint8Array(20*1024*1024+1),{status:200}):new Response('',{status:404});});
  big.send({type:'tg-asset',id:30,pack:'eduworld-library',hash:'ef'.repeat(32),kind:'glb'});
  big.send({type:'tg-asset',id:31,pack:'eduworld-library',hash:'ef'.repeat(32),kind:'json'});
  await big.settled(2);
  assert.equal(big.posted.find(p=>p.message.id===30).message.error,'too-large');
  assert.equal(big.posted.find(p=>p.message.id===31).message.error,'http-404');
  assert.deepEqual(bigCalls.sort(),['http://127.0.0.1:9/blobs/ef/'+'ef'.repeat(32)+'.glb','http://127.0.0.1:9/blobs/ef/'+'ef'.repeat(32)+'.json']);
  // pack.json that is not JSON fails.
  const notJson=broker([PACK],async()=>new Response('not json',{status:200}));
  notJson.send({type:'tg-asset',id:40,pack:'eduworld-library',manifest:true});
  assert.equal((await notJson.settled(1))[0].message.error,'bad-json');
});

test('asset broker: six downloads at a time, the same file once with a buffer for every request, retries, queue cap',{timeout:30000},async()=>{
  // Concurrency and de-duplication.
  let active=0,peak=0;const gates=[];
  const content=n=>new TextEncoder().encode('file-'+n);
  const hashes=Array.from({length:30},(_,n)=>sha256(content(n)));
  const b=broker([PACK],url=>{active++;peak=Math.max(peak,active);const n=hashes.findIndex(h=>url.includes(h));
    return new Promise(resolve=>gates.push(()=>{active--;resolve(new Response(content(n),{status:200}));}));});
  for(let n=0;n<30;n++)b.send({type:'tg-asset',id:n,pack:'eduworld-library',hash:hashes[n],kind:'glb'});
  b.send({type:'tg-asset',id:'dup-a',pack:'eduworld-library',hash:hashes[0],kind:'glb'});
  b.send({type:'tg-asset',id:'dup-b',pack:'eduworld-library',hash:hashes[0],kind:'glb'});
  await new Promise(r=>setTimeout(r,20));
  assert.equal(gates.length,6);assert.equal(peak,6);
  while(b.posted.length<32){
    const open=gates.splice(0);open.forEach(go=>go());
    await new Promise(r=>setTimeout(r,20));
    assert.ok(active<=6&&peak<=6);
  }
  assert.equal(peak,6);
  const zero=['0','dup-a','dup-b'].map(id=>b.posted.find(p=>String(p.message.id)===id).message.buffer);
  assert.equal(new Set(zero).size,3,'every request gets its own buffer');
  for(const buffer of zero)assert.equal(new TextDecoder().decode(buffer),'file-0');
  // Retries: two failures (network, 503) then success, after about 0.5 s and 1.5 s.
  let tries=0;const times=[];const ok=blob('retry me');
  const r=broker([PACK],async()=>{times.push(Date.now());tries++;if(tries===1)throw new TypeError('network');if(tries===2)return new Response('',{status:503});return new Response(ok.bytes,{status:200});});
  r.send({type:'tg-asset',id:1,pack:'eduworld-library',hash:ok.hash,kind:'glb'});
  const [answer]=await r.settled(1);
  assert.equal(answer.message.ok,true);assert.equal(tries,3);
  assert.ok(times[1]-times[0]>=450&&times[2]-times[1]>=1400,JSON.stringify(times));
  // Three network failures: an error after the two retries.
  let failing=0;const f=broker([PACK],async()=>{failing++;throw new TypeError('network');});
  f.send({type:'tg-asset',id:1,pack:'eduworld-library',hash:ok.hash,kind:'glb'});
  assert.equal((await f.settled(1))[0].message.error,'fetch-failed');assert.equal(failing,3);
  // Queue cap: 6 running + 2000 waiting, the next one is refused.
  const q=broker([PACK],()=>new Promise(()=>{}));
  for(let n=0;n<2006;n++)q.send({type:'tg-asset',id:n,pack:'eduworld-library',hash:n.toString(16).padStart(64,'0'),kind:'glb'});
  assert.equal(q.posted.length,0);
  q.send({type:'tg-asset',id:'over',pack:'eduworld-library',hash:'f'.repeat(64),kind:'glb'});
  assert.deepEqual({...q.posted[0].message},{type:'tg-asset-result',id:'over',ok:false,error:'busy'});
  // A request for a file already waiting joins it instead of being refused.
  q.send({type:'tg-asset',id:'join',pack:'eduworld-library',hash:'0'.repeat(64),kind:'glb'});
  assert.equal(q.posted.length,1);
});

// ---- GAME-S2: game content sharing through the gateway ----
const library=require('../cloud/server_game_library');
const {isLibraryPath}=require('../cloud/server_game_gateway');
// A gateway whose authorize answers carry `extra()` (content_sharing, role). Same fixed inputs as
// assetGateway above, so a student answer without sharing reproduces the V3 digests.
async function libraryGateway(t,extra=()=>({}),{appCall}={}){
  const id='e'.repeat(32),session='w'.repeat(43),prefix='/api/games/server-sessions/play/'+id+'/'+session;
  const seen=[],calls=[];
  const runtime=http.createServer((req,res)=>{seen.push(req.method+' '+req.url);req.resume();res.writeHead(200,{'Content-Type':'text/html'});res.end('<html><head></head><body>golden</body></html>');});
  const upstream='http://127.0.0.1:'+await listen(runtime);
  let handler;
  const gateway=http.createServer((req,res)=>handler.handle(req,res).then(done=>{if(!done){res.writeHead(404);res.end();}}));
  gateway.on('upgrade',(req,socket,head)=>handler.upgrade(req,socket,head));
  const base='http://127.0.0.1:'+await listen(gateway);
  handler=createServerGameGateway({origin:'http://127.0.0.1:47999',hostingOrigin:'https://synthetic.invalid',allowLocalUpstream:true,authCacheMs:0,call:async(action,p)=>{
    calls.push({action,p});
    const {role='student',fail,...more}=extra();
    if(action==='library')return appCall?appCall(p):{ok:true,op:p.op};
    if(fail)throw fail;
    if(action==='exchange')return {session_id:id,session,entry:'/index.html',ttl:3600,role,class_id:'synthetic-class',...more};
    return {origin:upstream,id_token:'t',context:{actor_id:'a',role,game_id:'g',class_id:'synthetic-class',room_code:'R',run_id:'run',version:'1.0.0',display_name:role==='teacher'?'선생님':'플레이어-0001'},...more};
  }});
  t.after(async()=>{handler.close();gateway.closeAllConnections();runtime.closeAllConnections();await Promise.all([new Promise(r=>gateway.close(r)),new Promise(r=>runtime.close(r))]);});
  const post=async(path,body,headers={})=>{
    const r=await fetch(base+prefix+path,{method:'POST',headers:{origin:'null','Content-Type':'application/json',...headers},body:typeof body==='string'?body:JSON.stringify(body)});
    const text=await r.text();
    return {status:r.status,headers:r.headers,text,json:(()=>{try{return JSON.parse(text);}catch{return null;}})()};
  };
  const libraryCalls=()=>calls.filter(c=>c.action==='library');
  const upgradeStatus=path=>new Promise((resolve,reject)=>{
    const req=http.request(base+prefix+path,{headers:{Connection:'Upgrade',Upgrade:'websocket',Origin:'null','Sec-WebSocket-Version':'13','Sec-WebSocket-Key':'c3ludGhldGljLWtleS0xMjM0NQ=='}});
    req.on('upgrade',()=>reject(Error('upgraded '+path)));req.on('response',r=>{r.resume();resolve(r.statusCode);});req.on('error',reject);req.end();
  });
  return {base,prefix,id,session,seen,calls,libraryCalls,post,upgradeStatus,
    shim:async()=>{const r=await fetch(base+prefix+'/__thinkgrow_gateway.js',{headers:{origin:'null'}});assert.equal(r.status,200);return r.text();},
    page:async()=>{const r=await fetch(base+prefix+'/index.html',{headers:{origin:'null'}});assert.equal(r.status,200);return r.text();},
    launch:async()=>{const r=await fetch(base+'/server-game-launch',{method:'POST',headers:{Origin:'https://synthetic.invalid','Content-Type':'application/x-www-form-urlencoded'},body:'ticket=x'});assert.equal(r.status,200);return {html:await r.text(),csp:r.headers.get('content-security-policy')};}};
}
const NOT_FOUND_BODY={error:'찾을 수 없는 게임 경로입니다.'};

test('library: a game without content sharing keeps its scripts, pages and launch page byte for byte',{timeout:20000},async t=>{
  let extra={};
  const g=await libraryGateway(t,()=>extra);
  const hostile=[undefined,null,[],{},'question_set',[null],['BAD'],['q'],['a'.repeat(32)],[1],['question set'],['x"</script>']];
  for(const content_sharing of hostile){
    extra=content_sharing===undefined?{}:{content_sharing};
    const label=JSON.stringify(content_sharing);
    assert.equal(sha256(await g.shim()),V3.shim,label);assert.equal(sha256(await g.page()),V3.page,label);
    const launch=await g.launch();assert.equal(sha256(launch.html),V3.launch,label);assert.equal(sha256(launch.csp),V3.csp,label);
  }
  // A student session never gets the library, whatever the answer says.
  extra={content_sharing:['question_set']};
  assert.equal(sha256(await g.shim()),V3.shim);assert.equal(sha256(await g.page()),V3.page);
  assert.equal(sha256((await g.launch()).html),V3.launch);
  // A teacher without sharing: exactly the script of the same answer without the key.
  extra={role:'teacher'};const plain=await g.shim(),plainPage=await g.page(),plainLaunch=await g.launch();
  for(const content_sharing of hostile){
    extra={role:'teacher',...(content_sharing===undefined?{}:{content_sharing})};
    assert.equal(await g.shim(),plain);assert.equal(await g.page(),plainPage);assert.deepEqual(await g.launch(),plainLaunch);
  }
  assert.doesNotMatch(plain,/library/);
  // With sharing the launch page (parent document) is still unchanged; only the game script grows.
  extra={role:'teacher',content_sharing:['question_set']};
  assert.deepEqual(await g.launch(),plainLaunch);
  const shim=await g.shim();
  assert.ok(shim.startsWith(plain+String.fromCharCode(10)+'('),'the plain script comes first, unchanged');
  assert.ok(shim.includes('{"endpoint":"'+g.prefix+'/__thinkgrow_library","kinds":["question_set"]}'));
  const page=await g.page();assert.ok(page.includes('__thinkgrow_library'));assert.equal(page.split('</script>').length,2);
});

test('library: without content sharing every spelling is 404, nothing reaches the app or the game server',{timeout:20000},async t=>{
  let extra={role:'teacher'};
  const g=await libraryGateway(t,()=>extra);
  for(const value of [undefined,[],['BAD']]){
    extra={role:'teacher',...(value===undefined?{}:{content_sharing:value})};
    for(const path of ['/__thinkgrow_library','/__THINKGROW_LIBRARY','//__thinkgrow_library']){
      const r=await g.post(path,{op:'list',args:{}});
      assert.equal(r.status,404,path);assert.deepEqual(r.json,NOT_FOUND_BODY);
      assert.equal(r.headers.get('access-control-allow-origin'),null,'the same answer as any private path');
    }
  }
  // A student session of a sharing game: 404 as well.
  extra={role:'student',content_sharing:['question_set']};
  assert.equal((await g.post('/__thinkgrow_library',{op:'list'})).status,404);
  assert.equal(g.libraryCalls().length,0);
  assert.deepEqual(g.seen,[]);
});

test('library: the six requests go to the app with the session; answers carry the game CORS headers',{timeout:20000},async t=>{
  const g=await libraryGateway(t,()=>({role:'teacher',content_sharing:['question_set','lesson']}));
  const ops=[['list',{kind:'question_set',q:'덧셈',game_id:'other-game'}],['get',{id:'a'.repeat(64),purpose:'import'}],
    ['publish',{kind:'question_set',title:'덧셈',data:{q:[1,2]}}],['withdraw',{id:'a'.repeat(64)}],['mine',undefined],['report',{id:'a'.repeat(64),reason:'오류'}]];
  for(const [op,args] of ops){
    const r=await g.post('/__thinkgrow_library',args===undefined?{op}:{op,args});
    assert.equal(r.status,200,op);assert.deepEqual(r.json,{ok:true,op});
    assert.equal(r.headers.get('access-control-allow-origin'),'null');assert.equal(r.headers.get('access-control-allow-credentials'),'true');
    assert.equal(r.headers.get('cache-control'),'no-store');assert.equal(r.headers.get('x-content-type-options'),'nosniff');
    assert.match(r.headers.get('content-type'),/^application\/json/);
    // The gateway passes args through untouched; the app replaces game_id (tests/test_server_game_pipeline.py).
    assert.deepEqual(g.libraryCalls().at(-1).p,{session_id:g.id,session:g.session,op,args:args||{}});
  }
  // Authorization comes first: one authorize per request (no cache in this rig), then one library call.
  const sequence=g.calls.map(c=>c.action);
  assert.deepEqual(sequence,ops.flatMap(()=>['authorize','library']));
  // The preflight answers without authorization and allows the JSON content type.
  const pre=await fetch(g.base+g.prefix+'/__thinkgrow_library',{method:'OPTIONS',headers:{origin:'null','Access-Control-Request-Method':'POST','Access-Control-Request-Headers':'content-type'}});
  assert.equal(pre.status,204);assert.equal(pre.headers.get('access-control-allow-origin'),'null');assert.match(pre.headers.get('access-control-allow-headers'),/Content-Type/);
  assert.deepEqual(g.seen,[],'nothing reached the game server');
});

test('library: bad requests, sizes, methods, upgrades and origins are refused before the app',{timeout:20000},async t=>{
  let extra={role:'teacher',content_sharing:['question_set']};
  const g=await libraryGateway(t,()=>extra);
  for(const body of ['{"op":"delete"}','{"op":"LIST"}','{"op":null}','{}','[]','null','"list"','not json','{"op":"list","args":[]}','{"op":"list","args":"x"}','{"op":"list","args":null}','']){
    const r=await g.post('/__thinkgrow_library',body);
    assert.equal(r.status,400,body);assert.equal(r.json.code,'INVALID_REQUEST',body);assert.equal(r.headers.get('access-control-allow-origin'),'null');
  }
  // 1.5 MB is the limit, by header and by actual size.
  const limit=library.MAX_LIBRARY_BODY,pad=n=>JSON.stringify({op:'publish',args:{data:{x:'y'.repeat(n)}}});
  const fits=pad(limit-pad(0).length);assert.equal(Buffer.byteLength(fits),limit);
  assert.equal((await g.post('/__thinkgrow_library',fits)).status,200);
  const over=await g.post('/__thinkgrow_library',pad(limit-pad(0).length+1));
  assert.equal(over.status,413);assert.equal(over.json.code,'REQUEST_TOO_LARGE');
  const chunked=await new Promise((resolve,reject)=>{
    const req=http.request(g.base+g.prefix+'/__thinkgrow_library',{method:'POST',headers:{origin:'null','Content-Type':'application/json','Transfer-Encoding':'chunked'}},r=>{let text='';r.on('data',c=>text+=c);r.on('end',()=>resolve({status:r.statusCode,text}));});
    req.on('error',reject);for(let n=0;n<4;n++)req.write('x'.repeat(512*1024));req.end();
  });
  assert.equal(chunked.status,413);
  assert.equal(g.libraryCalls().length,1);
  // Methods other than POST.
  for(const method of ['GET','PUT','DELETE','PATCH']){
    const r=await fetch(g.base+g.prefix+'/__thinkgrow_library',{method,headers:{origin:'null'},...(method==='GET'?{}:{body:'{"op":"list"}'})});
    assert.equal(r.status,405,method);assert.equal((await r.json()).code,'METHOD_NOT_ALLOWED');
  }
  // WebSocket upgrades to the path (any spelling) are refused and never forwarded.
  for(const path of ['/__thinkgrow_library','/__THINKGROW_LIBRARY','//__thinkgrow_library'])assert.equal(await g.upgradeStatus(path),404,path);
  // A foreign Origin: 403, no app call.
  const foreign=await g.post('/__thinkgrow_library',{op:'list'},{origin:'https://attacker.invalid'});
  assert.equal(foreign.status,403);
  // Authorization refused (switch off, expired session): the app's status and code, readable by the game.
  extra={fail:Object.assign(Error('서버형 게임 실행이 중지되었습니다.'),{status:403,code:'SERVER_GAMES_DISABLED'})};
  const off=await g.post('/__thinkgrow_library',{op:'list'});
  assert.equal(off.status,403);assert.deepEqual(off.json,{error:'서버형 게임 실행이 중지되었습니다.',code:'SERVER_GAMES_DISABLED'});
  assert.equal(off.headers.get('access-control-allow-origin'),'null');
  assert.equal(g.libraryCalls().length,1);
  assert.deepEqual(g.seen,[]);
});

test('library: other spellings of the path are 404 and never reach the game; /__thinkgrow/ stays blocked',{timeout:20000},async t=>{
  const g=await libraryGateway(t,()=>({role:'teacher',content_sharing:['question_set']}));
  const variants=['/__THINKGROW_LIBRARY','/__ThinkGrow_Library','/%5f%5fthinkgrow_library','/%5F%5Fthinkgrow_library','/__thinkgrow%5flibrary',
    '/%255f%255fthinkgrow_library','//__thinkgrow_library','///__thinkgrow_library','/%2F__thinkgrow_library','/__thinkgrow_library;x=1',
    '/__thinkgrow_library/','/__thinkgrow_library/x','/__thinkgrow_library?x=1','/__thinkgrow_library%3F','/%20__thinkgrow_library','/__thinkgrow_library%23'];
  for(const path of variants){
    assert.ok(isLibraryPath(path),path);assert.equal(isPrivatePath(path),false,path);
    for(const method of ['POST','GET','PUT']){
      const r=await fetch(g.base+g.prefix+path,{method,headers:{origin:'null','Content-Type':'application/json'},...(method==='GET'?{}:{body:'{"op":"list"}'})});
      assert.equal(r.status,404,method+' '+path);assert.deepEqual(await r.json(),NOT_FOUND_BODY);
    }
  }
  // Dot segments, sent as they are (fetch would clean them up first): refused by the route check.
  const raw=path=>new Promise((resolve,reject)=>{
    const req=http.request(g.base+'/',{method:'POST',path:g.prefix+path,headers:{origin:'null','Content-Type':'application/json'}},r=>{r.resume();resolve(r.statusCode);});
    req.on('error',reject);req.end('{"op":"list"}');
  });
  for(const path of ['/./__thinkgrow_library','/x/../__thinkgrow_library','/%2e%2e/__thinkgrow_library','/%2e/__thinkgrow_library']){
    assert.ok([403,404].includes(await raw(path)),path);
  }
  for(const path of ['/__thinkgrow/state','/__THINKGROW/state','//__thinkgrow/state','/%5f%5fthinkgrow/library','/__thinkgrow/library']){
    const r=await g.post(path,{op:'list'});assert.equal(r.status,404,path);assert.deepEqual(r.json,NOT_FOUND_BODY);
  }
  assert.equal(g.libraryCalls().length,0);
  assert.deepEqual(g.seen,[],'a reserved path reached the game server: '+g.seen.join(','));
  // Look-alikes stay ordinary game paths.
  for(const path of ['/__thinkgrow_libraryx','/__thinkgrow_librar','/game/__thinkgrow_library','/__thinkgrow_gateway.js'])assert.equal(isLibraryPath(path),false,path);
  assert.equal((await g.post('/game/__thinkgrow_library',{op:'list'})).status,200);
  assert.deepEqual(g.seen,['POST /game/__thinkgrow_library']);
  assert.equal((await fetch(g.base+g.prefix+'/__thinkgrow_gateway.js',{headers:{origin:'null'}})).status,200);
});

test('library: the app status, code and message reach the game; a broken app link is one fixed answer',{timeout:20000},async t=>{
  let answer;
  const g=await libraryGateway(t,()=>({role:'teacher',content_sharing:['question_set']}),{appCall:()=>answer()});
  answer=()=>{throw Object.assign(Error('게임 자료 나눔 요청이 너무 많습니다. 잠시 후 다시 시도해 주세요.'),{status:429,code:'GAME_CONTENT_RATE_LIMITED'});};
  let r=await g.post('/__thinkgrow_library',{op:'mine'});
  assert.equal(r.status,429);assert.deepEqual(r.json,{error:'게임 자료 나눔 요청이 너무 많습니다. 잠시 후 다시 시도해 주세요.',code:'GAME_CONTENT_RATE_LIMITED'});
  answer=()=>{throw Object.assign(Error('나눔 중인 게임 자료를 찾을 수 없습니다.'),{status:404,code:'GAME_CONTENT_SHARE_NOT_FOUND'});};
  r=await g.post('/__thinkgrow_library',{op:'get',args:{id:'x'}});assert.equal(r.status,404);assert.equal(r.json.code,'GAME_CONTENT_SHARE_NOT_FOUND');
  answer=()=>{throw Error('connect ECONNREFUSED 127.0.0.1:8080');};
  r=await g.post('/__thinkgrow_library',{op:'mine'});
  assert.equal(r.status,503);assert.equal(r.json.code,'GAME_CONTENT_SHARE_UNAVAILABLE');assert.doesNotMatch(r.text,/ECONNREFUSED|127\.0\.0\.1/);
  answer=()=>({items:[{id:'a'.repeat(64),title:'<script>'}],next_cursor:null});
  r=await g.post('/__thinkgrow_library',{op:'list'});assert.equal(r.status,200);assert.deepEqual(r.json,answer());
});

test('library: the injected client posts to the gateway path and reports failures with error.code',{timeout:20000},async t=>{
  const g=await libraryGateway(t,()=>({role:'teacher',content_sharing:['question_set','lesson']}));
  const shim=await g.shim();
  const requests=[];let reply=()=>({ok:true,status:200,json:async()=>({items:[]})});
  const win={addEventListener(){},parent:{},location:{origin:'http://127.0.0.1:47999'},
    fetch:(url,init)=>{requests.push({url,init});return Promise.resolve().then(()=>reply(url,init));},XMLHttpRequest:function(){},WebSocket:class{},EventSource:undefined};
  win.XMLHttpRequest.prototype.open=function(){};win.window=win;
  const timers=[];
  vm.runInNewContext(shim,{window:win,location:win.location,XMLHttpRequest:win.XMLHttpRequest,Request:class{},AbortController,
    setTimeout:(fn,ms)=>{timers.push({fn,ms});return timers.length;},clearTimeout:()=>{},TextDecoder,ArrayBuffer});
  const lib=win.ThinkgrowGame.library;
  assert.ok(Object.isFrozen(lib));assert.ok(Object.isFrozen(lib.kinds));
  assert.deepEqual([...lib.kinds],['question_set','lesson']);
  const endpoint=g.prefix+'/__thinkgrow_library';
  const calls=[[()=>lib.list({kind:'lesson',q:'덧셈'}),{op:'list',args:{kind:'lesson',q:'덧셈'}}],[()=>lib.list(),{op:'list',args:{}}],
    [()=>lib.get('a'.repeat(64),{purpose:'import'}),{op:'get',args:{id:'a'.repeat(64),purpose:'import'}}],[()=>lib.get('b'),{op:'get',args:{id:'b'}}],
    [()=>lib.publish({kind:'lesson',title:'t',data:{x:1},rights_confirmed:true,privacy_reviewed:true}),{op:'publish',args:{kind:'lesson',title:'t',data:{x:1},rights_confirmed:true,privacy_reviewed:true}}],
    [()=>lib.withdraw('c'),{op:'withdraw',args:{id:'c'}}],[()=>lib.mine(),{op:'mine',args:{}}],[()=>lib.report('d','이유'),{op:'report',args:{id:'d',reason:'이유'}}]];
  for(const [run,body] of calls){
    assert.deepEqual(JSON.parse(JSON.stringify(await run())),{items:[]});
    const {url,init}=requests.at(-1);
    assert.equal(url,endpoint);assert.equal(init.method,'POST');assert.equal(init.credentials,'omit');
    assert.equal(init.headers['Content-Type'],'application/json');assert.deepEqual(JSON.parse(init.body),body);
  }
  // Failures: the app code, status and message; no code from the server gives HTTP_<status>.
  reply=()=>({ok:false,status:403,json:async()=>({error:'이 게임은 이 종류의 자료를 나눌 수 없습니다.',code:'GAME_CONTENT_SHARING_NOT_ALLOWED'})});
  await assert.rejects(lib.publish({kind:'map'}),e=>Object.prototype.toString.call(e)==='[object Error]'&&e.code==='GAME_CONTENT_SHARING_NOT_ALLOWED'&&e.status===403&&e.message==='이 게임은 이 종류의 자료를 나눌 수 없습니다.');
  reply=()=>({ok:false,status:404,json:async()=>({error:'찾을 수 없는 게임 경로입니다.'})});
  await assert.rejects(lib.mine(),e=>e.code==='HTTP_404'&&e.status===404);
  reply=()=>({ok:false,status:502,json:async()=>{throw SyntaxError('x');}});
  await assert.rejects(lib.mine(),e=>e.code==='HTTP_502'&&e.status===502&&typeof e.message==='string');
  reply=()=>{throw TypeError('Failed to fetch');};
  await assert.rejects(lib.mine(),e=>e.code==='network'&&e.status===0);
  const cyclic={};cyclic.self=cyclic;
  await assert.rejects(lib.publish(cyclic),e=>e.code==='INVALID_REQUEST');
  // No answer within 30 s: timeout, and the request is aborted.
  let signal;reply=(url,init)=>{signal=init.signal;return new Promise(()=>{});};
  timers.length=0;
  const late=lib.mine();await Promise.resolve();await Promise.resolve();
  const timer=timers.find(item=>item.ms===30000);assert.ok(timer,'30 s timer');timer.fn();
  await assert.rejects(late,e=>e.code==='timeout'&&e.status===0);
  assert.equal(signal.aborted,true);
});
