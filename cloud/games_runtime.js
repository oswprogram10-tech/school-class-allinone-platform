'use strict';
// Python API + proxy to isolated remote games. Uploaded code is never executed here.
const http=require('node:http'),crypto=require('node:crypto'),path=require('node:path');
const {spawn}=require('node:child_process');
const {createServerGameGateway}=require('./server_game_gateway');
const ROOT=path.resolve(__dirname,'..');
function json(res,status,value){if(res.headersSent)return res.destroy();res.writeHead(status,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','Referrer-Policy':'no-referrer'});res.end(JSON.stringify(value));}
function backend(port,secret,action,data,family='server-games'){return new Promise((resolve,reject)=>{
 const payload=JSON.stringify(data),req=http.request({host:'127.0.0.1',port,path:'/internal/'+family+'/'+action,method:'POST',
  headers:{Authorization:'Bearer '+secret,'Content-Type':'application/json','Content-Length':Buffer.byteLength(payload)},timeout:25000},res=>{
  let chunks=[],size=0;res.on('data',b=>{size+=b.length;if(size>18*1024*1024){res.destroy();return;}chunks.push(b);});res.on('end',()=>{
   try{const value=JSON.parse(Buffer.concat(chunks));if(res.statusCode>=400){const e=Error(value.error||'Game authorization failed');e.status=res.statusCode;e.code=value.code;reject(e);}else resolve(value);}catch(e){reject(e);}
  });res.on('error',reject);
 });req.on('timeout',()=>req.destroy(Error('Backend timeout')));req.on('error',reject);req.end(payload);
});}
function createGateway(options){
 const {backendPort,secret,origin,hostingOrigin}=options;
 const remoteGames=createServerGameGateway({call:(action,data)=>backend(backendPort,secret,action,data,'server-games'),origin,hostingOrigin});
 const server=http.createServer(async(req,res)=>{
  try{
   if(await remoteGames.handle(req,res))return;
   if(req.url.startsWith('/internal/')){json(res,404,{error:'Not found'});return;}
   const upstream=http.request({host:'127.0.0.1',port:backendPort,path:req.url,method:req.method,headers:req.headers},r=>{res.writeHead(r.statusCode,r.headers);r.pipe(res);});
   upstream.on('error',()=>json(res,503,{error:'서비스를 준비 중입니다.'}));req.pipe(upstream);
  }catch(e){json(res,e.status||503,{error:e.status?e.message:'게임을 준비하지 못했습니다. 잠시 후 다시 시도해 주세요.',code:e.code||'ENGINE_UNAVAILABLE'});}
 });
 server.on('upgrade',async(req,socket,head)=>{
  if(remoteGames.matches(req.url)){await remoteGames.upgrade(req,socket,head);return;}
  socket.end('HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n');
 });
 return {server,close:async()=>{remoteGames.close();server.closeIdleConnections();await new Promise(resolve=>server.close(resolve));}};
}
if(require.main===module){
 const secret=crypto.randomBytes(32).toString('hex'),backendPort=18081,port=Number(process.env.PORT||8080);
 const python=spawn(process.env.PYTHON||'python',['-B','-m','cloud.api_server'],{cwd:ROOT,env:{...process.env,PORT:String(backendPort),THINKGROW_ENGINE_BRIDGE_SECRET:secret},stdio:['ignore','inherit','inherit']});
 const gateway=createGateway({backendPort,secret,origin:process.env.THINKGROW_ENGINE_ORIGIN||'http://127.0.0.1:'+port,hostingOrigin:process.env.THINKGROW_PUBLIC_ORIGIN});
 let shuttingDown=false;
 gateway.server.listen(port,'0.0.0.0');python.on('exit',()=>{if(!shuttingDown)process.exit(1);});
 process.on('SIGTERM',async()=>{shuttingDown=true;const timeout=setTimeout(()=>process.exit(0),8000);await gateway.close();python.kill();clearTimeout(timeout);process.exit(0);});
}
module.exports={createGateway};
