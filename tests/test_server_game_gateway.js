'use strict';
// Real loopback HTTP/JSON/WebSocket traffic. No Firebase or Google credentials.
const {test}=require('node:test'),assert=require('node:assert/strict'),http=require('node:http');
const WebSocket=require('../교사용_프로그램/pico/node_modules/ws');
const {createServerGameGateway,route}=require('../cloud/server_game_gateway');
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
