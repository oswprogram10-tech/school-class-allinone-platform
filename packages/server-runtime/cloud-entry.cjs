"use strict";
// Shared first-party adapter. Cloud Run IAM is the outer invocation boundary;
// only the platform gateway supplies the validated per-run actor context.
const path=require('node:path'),crypto=require('node:crypto');
const {createServerStateHandler}=require('../sdk/server-state.cjs');
async function start({gameId,engineEntry}) {
 const root=path.resolve(__dirname,'../..');
 const entry=path.resolve(root,engineEntry);
 if(!entry.startsWith(root+path.sep))throw Error('Engine entry escapes its bundle');
 const run=process.env.THINKGROW_RUN_ID, classroom=process.env.THINKGROW_CLASS_ID;
 if(!run||!classroom||process.env.THINKGROW_GAME_ID!==gameId)throw Error('Run metadata is required');
 const scope={class_id:classroom,run_id:run},instance=crypto.randomUUID(),secret=crypto.randomBytes(32).toString('hex');
 Object.assign(process.env,{THINKGROW_CLOUD_RUNTIME:'1',CLASSROOM_MANAGED_CHILD:'',
  CLASSROOM_GAME_ID:gameId,CLASSROOM_GAME_INSTANCE:instance,CLASSROOM_AUTH_SECRET:secret,
  CLASSROOM_INSTANCE_TOKEN:secret,CLASSROOM_GAME_SCOPE:JSON.stringify(scope),CLASSROOM_GAME_DATA_DIR:process.env.THINKGROW_TEST_DATA_DIR||'/tmp/thinkgrow-game'});
 delete process.env.CLASSROOM_TLS_CERT;delete process.env.CLASSROOM_TLS_KEY;
 const engine=require(entry),runtime=engine.createManagedRuntime?engine.createManagedRuntime():engine;
 if(!runtime.server)throw Error('Managed engine server is missing');
 const state=require(path.join(root,'서버/game_state.js'));
 if(typeof runtime.getCheckpoint==='function'&&typeof runtime.restoreCheckpoint==='function')state.attach(()=>runtime.getCheckpoint(),value=>runtime.restoreCheckpoint(value));
 const control=createServerStateHandler({runId:run,snapshot:()=>state.snapshot(),restore:value=>state.restore(value)});
 function delegate(req) {
  let context;
  try {context=JSON.parse(Buffer.from(String(req.headers['x-thinkgrow-context']||''),'base64url').toString('utf8'));}
  catch {return false;}
  if(!context||!['teacher','student'].includes(context.role)||context.run_id!==run||context.class_id!==classroom||
    (context.source_module_id||context.game_id)!==gameId||typeof context.actor_id!=='string'||!context.actor_id)return false;
  const claim={game:gameId,instance,scope,role:context.role,actor_id:context.pseudonymous_actor_id||context.actor_id,
   display_name:context.role==='teacher'?'교사':'학생 '+String(context.pseudonymous_actor_id||context.actor_id).slice(-6),
   method:req.method,path:req.url,expires:Math.floor(Date.now()/1000)+30};
  const encoded=Buffer.from(JSON.stringify(claim)).toString('base64url');
  req.headers['x-classroom-proxy']=encoded+'.'+crypto.createHmac('sha256',secret).update(encoded).digest('hex');
  delete req.headers['x-thinkgrow-context'];
  req.headers['x-classroom-role']=context.role;
  req.headers['x-classroom-scope-class']=classroom;
  return true;
 }
 const handlers=runtime.server.listeners('request');runtime.server.removeAllListeners('request');
 runtime.server.on('request',async(req,res)=>{
  try {
   if(req.method==='GET'&&req.url==='/api/health'){
    res.writeHead(200,{'Content-Type':'application/json','Cache-Control':'no-store'});
    res.end(JSON.stringify({ok:true,game_id:gameId,run_id:run}));return;
   }
   if(await control(req,res))return;
   if(!delegate(req)){res.writeHead(403);res.end('RUN_CONTEXT_REQUIRED');return;}
   for(const handler of handlers)handler.call(runtime.server,req,res);
  } catch {if(!res.headersSent){res.writeHead(503);res.end('GAME_REQUEST_FAILED');}else res.destroy();}
 });
 const upgrades=runtime.server.listeners('upgrade');runtime.server.removeAllListeners('upgrade');
 runtime.server.on('upgrade',(req,socket,head)=>{
  if(!control.isReady()||!delegate(req)){socket.end('HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n');return;}
  for(const handler of upgrades)handler.call(runtime.server,req,socket,head);
 });
 if(runtime.initialize)await runtime.initialize();
 const port=Number(process.env.PORT||8080);
 if(!Number.isInteger(port)||port<0||port>65535)throw Error('Invalid container port');
 await new Promise((resolve,reject)=>{runtime.server.once('error',reject);runtime.server.listen(port,process.env.THINKGROW_TEST_BIND_HOST||'0.0.0.0',resolve);});
 let stopping=false;
 const stop=async()=>{
  if(stopping)return;stopping=true;
  const timer=setTimeout(()=>process.exit(1),3000);timer.unref();
  if(runtime.close)await runtime.close();
  else {runtime.server.close();runtime.server.closeAllConnections?.();}
  process.exit(0);
 };
 for(const signal of ['SIGTERM','SIGINT'])process.once(signal,stop);
 return {server:runtime.server,control};
}
module.exports={start};
