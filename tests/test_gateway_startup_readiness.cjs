const {test}=require('node:test'),assert=require('node:assert/strict'),http=require('node:http');
const {listenWhenBackendReady}=require('../cloud/games_runtime');
const listen=s=>new Promise(r=>s.listen(0,'127.0.0.1',()=>r(s.address().port)));
test('public listener stays closed until API health succeeds',async()=>{
 let healthy=false;
 const backend=http.createServer((q,s)=>{s.writeHead(healthy?200:503);s.end();});
 const backendPort=await listen(backend),gateway=http.createServer((q,s)=>s.end('ready'));
 const pending=listenWhenBackendReady(gateway,{backendPort,port:0,host:'127.0.0.1',timeoutMs:2000,intervalMs:10});
 try{await new Promise(r=>setTimeout(r,100));assert.equal(gateway.listening,false);healthy=true;await pending;assert.equal(gateway.listening,true);}
 finally{if(gateway.listening)await new Promise(r=>gateway.close(r));await new Promise(r=>backend.close(r));}
});
test('unavailable API times out without opening public listener',async()=>{
 const backend=http.createServer((q,s)=>{s.writeHead(503);s.end();});
 const backendPort=await listen(backend),gateway=http.createServer();
 try{await assert.rejects(listenWhenBackendReady(gateway,{backendPort,port:0,timeoutMs:80,intervalMs:10}),/timed out/);assert.equal(gateway.listening,false);}
 finally{await new Promise(r=>backend.close(r));}
});
