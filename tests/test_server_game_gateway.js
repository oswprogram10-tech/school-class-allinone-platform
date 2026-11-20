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
  handler=createServerGameGateway({origin,hostingOrigin:'https://synthetic.invalid',allowLocalUpstream:true,call:async(action,p)=>{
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
  handler=createServerGameGateway({origin,hostingOrigin:'https://synthetic.invalid',allowLocalUpstream:true,call:async action=>{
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
