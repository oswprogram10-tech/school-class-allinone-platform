'use strict';
const crypto=require('node:crypto');
function verifyProxy(req,options,now=Date.now()){
 if(options.internalToken&&req.method==='GET'&&(req.url==='/api/health'||req.url==='/api/assets/status')){const supplied=req.headers['x-classroom-internal-token']||'';if(supplied.length===options.internalToken.length&&crypto.timingSafeEqual(Buffer.from(supplied),Buffer.from(options.internalToken)))return {role:'health',scope:options.scope};}
 const token=req.headers['x-classroom-proxy'];if(!token||!options.secret||!options.instance||!options.scope)return null;
 try{const [encoded,signature,...extra]=token.split('.');if(extra.length||!signature||encoded.length>4096)return null;
  const expected=crypto.createHmac('sha256',options.secret).update(encoded).digest('hex');
  if(signature.length!==expected.length||!crypto.timingSafeEqual(Buffer.from(signature),Buffer.from(expected)))return null;
  const claim=JSON.parse(Buffer.from(encoded,'base64url').toString('utf8'));
  if(claim.game!=='eduworld-3d'||claim.instance!==options.instance||claim.method!==req.method||claim.path!==req.url||!Number.isFinite(claim.expires)||claim.expires<=now/1000||claim.expires>now/1000+31||JSON.stringify(claim.scope)!==JSON.stringify(options.scope)||!['teacher','student','health'].includes(claim.role))return null;
  if(claim.role==='health'&&(req.method!=='GET'||req.url!=='/api/health'))return null;
  if(claim.role!=='health'&&(typeof claim.actor_id!=='string'||!claim.actor_id||claim.actor_id.length>200))return null;
  return claim;
 }catch{return null;}
}
function restoreScopedSnapshot(store,state){
 const scope=JSON.parse(process.env.CLASSROOM_GAME_SCOPE||'null');
 if(scope?.class_id){
  if(!state||Object.keys(state.classes||{}).some(id=>id!==scope.class_id)||Object.values(state.runs||{}).some(run=>run.classId!==scope.class_id)||['teachers','sessions','invites'].some(key=>Object.keys(state[key]||{}).length))throw Error('CHECKPOINT_SCOPE_MISMATCH');
 }
 store.restore(state);
}
function attachSnapshots(store){
 if(process.env.THINKGROW_CLOUD_RUNTIME!=='1'){if(process.env.CLASSROOM_MANAGED_CHILD==='1'){process.stdin.on('end',()=>process.exit(0));process.stdin.on('error',()=>process.exit(0));process.stdin.resume();}return;}
 process.on('disconnect',()=>process.exit(0));
  process.on('message',message=>{try{if(message?.type==='thinkgrow-snapshot')process.send?.({type:'thinkgrow-state',request:message.request,state:store.export()});else if(message?.type==='thinkgrow-restore'){const scope=JSON.parse(process.env.CLASSROOM_GAME_SCOPE||'null');if(scope?.class_id){const state=message.state;if(Object.keys(state.classes||{}).some(id=>id!==scope.class_id)||Object.values(state.runs||{}).some(run=>run.classId!==scope.class_id)||['teachers','sessions','invites'].some(key=>Object.keys(state[key]||{}).length))throw Error('CHECKPOINT_SCOPE_MISMATCH');}store.restore(message.state);process.send?.({type:'thinkgrow-restored',request:message.request});}}catch{process.send?.({type:'thinkgrow-state',request:message?.request,error:true});}});
}
module.exports={verifyProxy,attachSnapshots,restoreScopedSnapshot};
