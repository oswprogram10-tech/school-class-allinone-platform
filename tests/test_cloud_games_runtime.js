'use strict';
// GAME-V15: the gateway only proxies to the Python API and hands server-game paths to
// createServerGameGateway. A fake Python backend stands in for the API; nothing contacts Firebase.
const {test}=require('node:test'),assert=require('node:assert/strict'),http=require('node:http'),net=require('node:net');
const runtime=require('../cloud/games_runtime');
const listen=server=>new Promise(resolve=>server.listen(0,'127.0.0.1',()=>resolve(server.address().port)));
const secret='synthetic-internal-'.repeat(3),hostingOrigin='https://synthetic.invalid';

test('games_runtime exports only createGateway (no engine helpers)',()=>{
 assert.deepEqual(Object.keys(runtime),['createGateway']);
});

test('gateway proxies to the Python API, hides /internal/, drops engine paths',async()=>{
 const seen=[];
 const backend=http.createServer(async(req,res)=>{
  let raw='';for await(const part of req)raw+=part;
  seen.push({method:req.method,url:req.url,authorization:req.headers.authorization||null,raw});
  if(req.url==='/internal/server-games/exchange'){
   res.writeHead(200,{'Content-Type':'application/json'});
   res.end(JSON.stringify({session_id:'a'.repeat(32),session:'s'.repeat(40),entry:'/',role:'teacher',class_id:'class-1',ui:{}}));return;
  }
  res.writeHead(200,{'Content-Type':'application/json','X-Backend':'python'});res.end(JSON.stringify({ok:true,url:req.url}));
 });
 const backendPort=await listen(backend);
 const gateway=runtime.createGateway({backendPort,secret,origin:'http://127.0.0.1:1',hostingOrigin});
 const port=await listen(gateway.server),base='http://127.0.0.1:'+port;
 try{
  // An ordinary request goes to the backend unchanged.
  const health=await fetch(base+'/api/health');
  assert.equal(health.status,200);assert.equal(health.headers.get('x-backend'),'python');
  assert.equal((await health.json()).url,'/api/health');
  // The old engine entry is not handled by the gateway any more: the Python API answers it.
  seen.length=0;
  const launch=await fetch(base+'/engine-launch',{method:'POST',headers:{origin:hostingOrigin,'Content-Type':'application/x-www-form-urlencoded'},body:'token=x'});
  assert.equal(launch.status,200);assert.equal(launch.headers.get('x-backend'),'python');
  assert.equal(seen.length,1);assert.equal(seen[0].url,'/engine-launch');
  // /play/... is not an engine route any more: it is passed through (the API answers 404).
  const play=await fetch(base+'/play/pico/class/c1/dashboard');
  assert.equal(play.headers.get('x-backend'),'python');
  // /internal/ is never reachable from outside, for both the removed engine family and server games.
  seen.length=0;
  for(const path of ['/internal/engines/authorize','/internal/server-games/exchange','/internal/other'])assert.equal((await fetch(base+path)).status,404,path);
  assert.equal(seen.length,0,'no /internal/ request reaches the backend from outside');
  // Server games: the launch exchange goes to /internal/server-games/ with the bearer secret.
  const sg=await fetch(base+'/server-game-launch',{method:'POST',headers:{origin:hostingOrigin,'Content-Type':'application/x-www-form-urlencoded'},body:'ticket=t'});
  assert.equal(sg.status,200);assert.match(await sg.text(),/<iframe/);
  assert.equal(seen.length,1);assert.equal(seen[0].url,'/internal/server-games/exchange');assert.equal(seen[0].authorization,'Bearer '+secret);
  // A WebSocket upgrade that is not for a server game is closed with 403.
  const answer=await new Promise((resolve,reject)=>{
   const socket=net.connect(port,'127.0.0.1',()=>socket.write('GET /play/alley8/class/c1/ws/teacher HTTP/1.1\r\nHost: x\r\nConnection: Upgrade\r\nUpgrade: websocket\r\nSec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\nSec-WebSocket-Version: 13\r\nOrigin: http://127.0.0.1:1\r\n\r\n'));
   let data='';socket.on('data',chunk=>{data+=chunk;});socket.on('close',()=>resolve(data));socket.on('error',reject);
  });
  assert.match(answer,/^HTTP\/1\.1 403 /);
 }finally{
  await gateway.close();backend.closeIdleConnections();await new Promise(resolve=>backend.close(resolve));
 }
});
