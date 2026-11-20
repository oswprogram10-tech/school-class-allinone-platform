'use strict';
// Real loopback HTTP/JSON/WebSocket traffic. No Firebase or Google credentials.
const {test}=require('node:test'),assert=require('node:assert/strict'),http=require('node:http');
// The LAN copy's ws package; a work folder without it may supply ws through NODE_PATH.
const WebSocket=(()=>{try{return require('../교사용_프로그램/pico/node_modules/ws');}catch{return require('ws');}})();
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
  assert.ok(launchHtml.includes('https://synthetic.invalid/학생용_프로그램/essay.html'));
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
    '<a href="https://synthetic.invalid/학생용_프로그램/essay.html" rel="noreferrer" style="display:inline-block;margin:12px;padding:10px 14px;border-radius:10px;background:#172033;color:#fff;font:600 14px system-ui,sans-serif;text-decoration:none">← 학생 배움터</a>'+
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
