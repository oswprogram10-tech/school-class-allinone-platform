'use strict';
// For approved server packages behind the platform's Cloud Run IAM boundary.
// Never expose this handler on an unauthenticated public service.
const crypto = require('node:crypto');
const PROTOCOL = 'thinkgrow.server-state/1';
function createServerStateHandler({snapshot, restore, runId=process.env.THINKGROW_RUN_ID, healthPath='/api/health'}) {
  if(typeof snapshot!=='function'||typeof restore!=='function'||typeof runId!=='string'||!runId)
    throw Error('Server state hooks and run ID are required');
  const instance = crypto.randomUUID();
  let fence=0,queue=Promise.resolve(),restored=false,lastControl=0;
  const isReady=()=>restored && performance.now()-lastControl<180000;
  async function handle(req,res) {
    const path=req.url.split('?')[0];
    if(path!=='/__thinkgrow_runtime/state'){
      if(path===healthPath || isReady())return false;
      res.writeHead(503,{'Content-Type':'application/json','Cache-Control':'no-store','Retry-After':'5'});
      res.end(JSON.stringify({error:'GAME_STATE_RECOVERING'}));return true;
    }
    const send=(status,value)=>{res.writeHead(status,{'Content-Type':'application/json','Cache-Control':'no-store'});res.end(JSON.stringify(value));};
    if(req.method!=='POST'){send(405,{error:'POST_REQUIRED'});return true;}
    let payload;
    try{
      const chunks=[];let size=0;
      for await(const chunk of req){size+=chunk.length;if(size>144*1024){send(413,{error:'CHECKPOINT_TOO_LARGE'});return true;}chunks.push(chunk);}
      payload=JSON.parse(Buffer.concat(chunks).toString('utf8'));
    }catch{send(400,{error:'INVALID_STATE_REQUEST'});return true;}
    if(!payload||payload.protocol!==PROTOCOL||payload.run_id!==runId||
       !Number.isSafeInteger(payload.fence)||payload.fence<1||
       !['snapshot','restore'].includes(payload.operation)){
      send(400,{error:'STATE_SCOPE_INVALID'});return true;
    }
    const work=queue.then(async()=>{
      if(payload.fence<fence){send(409,{error:'STALE_FENCE_REJECTED'});return;}
      fence=payload.fence;
      const envelope={protocol:PROTOCOL,run_id:runId,instance_id:instance,fence};
      if(payload.operation==='restore'){
        const state=payload.checkpoint;
        if(!state||typeof state!=='object'||Array.isArray(state)||Buffer.byteLength(JSON.stringify(state))>128*1024){
          send(400,{error:'CHECKPOINT_INVALID'});return;
        }
        restored=false;
        await restore(state);restored=true;lastControl=performance.now();
        send(200,{...envelope,restored:true});
      }else{
        const state=await snapshot();
        if(!state||typeof state!=='object'||Array.isArray(state)||Buffer.byteLength(JSON.stringify(state))>128*1024){
          send(413,{error:'CHECKPOINT_INVALID'});return;
        }
        lastControl=performance.now();
        send(200,{...envelope,checkpoint:state});
      }
    }).catch(()=>{send(503,{error:'CHECKPOINT_FAILED'});});
    queue=work.catch(()=>{});
    await work;
    return true;
  }
  handle.isReady=isReady;
  return handle;
}
module.exports={PROTOCOL,createServerStateHandler};
