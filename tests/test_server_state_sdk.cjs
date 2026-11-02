'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),http=require('node:http');
const {createServerStateHandler,PROTOCOL}=require('../packages/sdk/server-state.cjs');
async function fixture(t){
 let state={stage:1};
 const handler=createServerStateHandler({runId:'synthetic-run',snapshot:()=>state,restore:value=>{state=value;}});
 const server=http.createServer(async(req,res)=>{if(!await handler(req,res)){res.writeHead(404);res.end();}});
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 t.after(async()=>{server.closeAllConnections();await new Promise(resolve=>server.close(resolve));});
 const base='http://127.0.0.1:'+server.address().port+'/__thinkgrow_runtime/state';
 return async(operation,fence,extra={})=>{
  const response=await fetch(base,{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({protocol:PROTOCOL,run_id:'synthetic-run',operation,fence,...extra})});
  return {status:response.status,value:await response.json()};
 };
}
test('snapshot and restore retain process identity and echo the controller fence',async t=>{
 const request=await fixture(t);
 const first=await request('snapshot',1);assert.equal(first.status,200);assert.equal(first.value.checkpoint.stage,1);
 const restored=await request('restore',2,{checkpoint:{stage:4}});assert.equal(restored.value.restored,true);
 const after=await request('snapshot',2);assert.equal(after.value.checkpoint.stage,4);
 assert.equal(after.value.instance_id,first.value.instance_id);assert.equal(after.value.fence,2);
});
test('older controller and foreign run cannot mutate accepted game state',async t=>{
 const request=await fixture(t);
 await request('restore',4,{checkpoint:{stage:4}});
 assert.equal((await request('restore',3,{checkpoint:{stage:99}})).status,409);
 assert.equal((await request('restore',5,{run_id:'foreign',checkpoint:{stage:99}})).status,400);
 assert.equal((await request('snapshot',4)).value.checkpoint.stage,4);
});
test('malformed or oversized checkpoints do not replace the current state',async t=>{
 const request=await fixture(t);
 assert.equal((await request('restore',1,{checkpoint:[]})).status,400);
 assert.equal((await request('restore',1,{checkpoint:{large:'x'.repeat(129*1024)}})).status,400);
 assert.equal((await request('snapshot',1)).value.checkpoint.stage,1);
});

test('a new process blocks play until restore and blocks again after a failed restore',async t=>{
 let state={stage:1};
 const handler=createServerStateHandler({runId:'readiness-run',snapshot:()=>state,restore:value=>{
  if(value.fail)throw Error('synthetic restore failure');state=value;
 }});
 const server=http.createServer(async(req,res)=>{
  if(await handler(req,res))return;
  res.writeHead(200,{'Content-Type':'application/json'});res.end(JSON.stringify(state));
 });
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 t.after(async()=>{server.closeAllConnections();await new Promise(resolve=>server.close(resolve));});
 const base='http://127.0.0.1:'+server.address().port;
 const control=checkpoint=>fetch(base+'/__thinkgrow_runtime/state',{method:'POST',
  body:JSON.stringify({protocol:PROTOCOL,run_id:'readiness-run',operation:'restore',fence:1,checkpoint})});
 assert.equal(handler.isReady(),false);
 assert.equal((await fetch(base+'/api/health')).status,200);
 assert.equal((await fetch(base+'/play')).status,503);
 assert.equal((await control({stage:5})).status,200);
 assert.equal(handler.isReady(),true);
 assert.deepEqual(await(await fetch(base+'/play')).json(),{stage:5});
 assert.equal((await control({fail:true})).status,503);
 assert.equal(handler.isReady(),false);
 assert.equal((await fetch(base+'/play')).status,503);
});
