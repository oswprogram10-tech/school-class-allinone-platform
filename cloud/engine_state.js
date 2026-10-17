'use strict';
// Explicit hooks in trusted bundled engines; no serialization of live sockets.
function attach(getState,restore){
 if(process.env.THINKGROW_CLOUD_RUNTIME!=='1')return;
 process.on('disconnect',()=>process.exit(0));
 process.on('message',async message=>{
  try{
   if(message?.type==='thinkgrow-snapshot'){const state=await getState();process.send?.({type:'thinkgrow-state',request:message.request,state});}
   else if(message?.type==='thinkgrow-restore'){await restore(message.state);process.send?.({type:'thinkgrow-restored'});}
  }catch{process.send?.({type:'thinkgrow-state',request:message?.request,error:true});}
 });
}
module.exports={attach};
