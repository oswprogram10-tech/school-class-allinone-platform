'use strict';
// Trusted bundled processes plus proxies to isolated remote games. Uploaded code is never executed here.
const http=require('node:http'),net=require('node:net'),crypto=require('node:crypto'),fs=require('node:fs'),path=require('node:path');
const {spawn,fork}=require('node:child_process');
const {createServerGameGateway}=require('./server_game_gateway');
const ROOT=path.resolve(__dirname,'..');
const SPECS={alley8:{port:13080,file:'교사용_프로그램/alley8/server.js'},donut:{port:13000,file:'교사용_프로그램/donut/server.js'},
 pico:{port:13500,file:'교사용_프로그램/pico/server.js'},'edu-runner-3d':{port:13001,file:'교사용_프로그램/edu-runner-3d/server.js'},'eduworld-3d':{port:13866,file:'experiments/eduworld-3d-prototype/server.cjs'}};
const HOP=new Set(['connection','keep-alive','proxy-authenticate','proxy-authorization','te','trailer','transfer-encoding','upgrade']);
function route(value){
 if(typeof value!=='string'||/[\\\r\n\0]/.test(value))throw Error('Invalid path');
 const raw=value.split('?')[0];let decoded=raw;
 for(let n=0;n<2;n++){decoded=decodeURIComponent(decoded);if(decoded.split('/').some(s=>s==='.'||s==='..')||/[\\\r\n\0]/.test(decoded))throw Error('Invalid path');}
 const scoped=raw.match(/^\/play\/([a-z0-9-]+)\/class\/([A-Za-z0-9_-]{1,200})\/(.*)$/);
 const legacy=raw.match(/^\/play\/([a-z0-9-]+)\/(.*)$/);
 const m=scoped||legacy;if(!m||!SPECS[m[1]])return null;
 const class_id=scoped?m[2]:null,rest=scoped?m[3]:m[2];
 return {id:m[1],class_id,legacy:!scoped,upstream:'/'+rest+(value.includes('?')?'?'+value.split('?').slice(1).join('?'):'')};
}
function cookie(req,id,class_id=null){const name='tg_engine_'+id+(class_id?'_'+class_id:'');const row=(req.headers.cookie||'').split(';').map(s=>s.trim()).find(s=>s.startsWith(name+'='));return row?row.slice(name.length+1):'';}
function entryQuery(value){
 const source=new URLSearchParams(value||''),result=new URLSearchParams();
 for(const key of ['room','code','group','pin']){
  const val=source.get(key);if(val&&/^[A-Za-z0-9_-]{1,32}$/.test(val))result.set(key,val);
 }
 return result.size?'?'+result.toString():'';
}
function json(res,status,value){if(res.headersSent)return res.destroy();res.writeHead(status,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','Referrer-Policy':'no-referrer'});res.end(JSON.stringify(value));}
async function body(req,max=8192){let parts=[],size=0;for await(const chunk of req){size+=chunk.length;if(size>max){const e=Error('Request too large');e.status=413;throw e;}parts.push(chunk);}return Buffer.concat(parts).toString('utf8');}
function backend(port,secret,action,data,family='engines'){return new Promise((resolve,reject)=>{
 const payload=JSON.stringify(data),req=http.request({host:'127.0.0.1',port,path:'/internal/'+family+'/'+action,method:'POST',
  headers:{Authorization:'Bearer '+secret,'Content-Type':'application/json','Content-Length':Buffer.byteLength(payload)},timeout:25000},res=>{
  let chunks=[],size=0;res.on('data',b=>{size+=b.length;if(size>18*1024*1024){res.destroy();return;}chunks.push(b);});res.on('end',()=>{
   try{const value=JSON.parse(Buffer.concat(chunks));if(res.statusCode>=400){const e=Error(value.error||'Game authorization failed');e.status=res.statusCode;e.code=value.code;reject(e);}else resolve(value);}catch(e){reject(e);}
  });res.on('error',reject);
 });req.on('timeout',()=>req.destroy(Error('Backend timeout')));req.on('error',reject);req.end(payload);
});}
function childHeaders(req,engine,ctx,upstream){
 const headers={};for(const [k,v] of Object.entries(req.headers)){if(!HOP.has(k)&&!['host','cookie','origin','authorization','x-classroom-proxy'].includes(k)&&!k.startsWith('x-forwarded-')&&k!=='forwarded')headers[k]=v;}
 headers.host='127.0.0.1:'+engine.port;headers.origin='http://'+headers.host;
 const claim={game:engine.id,instance:engine.instance,method:req.method,path:upstream,expires:Date.now()/1000+20,scope:engine.scope,role:ctx.role,actor_id:ctx.actor_id,display_name:ctx.display_name};
 const encoded=Buffer.from(JSON.stringify(claim)).toString('base64url');
 headers['x-classroom-proxy']=encoded+'.'+crypto.createHmac('sha256',engine.secret).update(encoded).digest('hex');return headers;
}
function teacherExitLink(engine,hostingOrigin){
 const href=hostingOrigin.replace(/\/$/,'')+'/cloud-games.html?class_id='+encodeURIComponent(engine.scope.class_id);
 return '<style id="thinkgrow-teacher-exit-style">#thinkgrow-teacher-exit{position:fixed;z-index:2147483647;top:12px;left:12px;display:inline-flex;align-items:center;gap:8px;min-height:42px;padding:0 15px;border:1px solid rgba(255,255,255,.25);border-radius:12px;background:#172033;color:#fff;font:600 14px/1.2 system-ui,sans-serif;text-decoration:none;box-shadow:0 4px 16px rgba(0,0,0,.24)}#thinkgrow-teacher-exit:hover{background:#263650}#thinkgrow-teacher-exit:focus-visible{outline:3px solid #f5c451;outline-offset:3px}@media(max-width:600px){#thinkgrow-teacher-exit{top:8px;left:8px;min-height:40px;padding:0 12px;font-size:13px}}</style><a id="thinkgrow-teacher-exit" href="'+href+'" aria-label="게임 방은 유지하고 게임 관제실로 돌아가기">← 게임 관제실</a>';
}
function studentExitLink(hostingOrigin){
 const href=hostingOrigin.replace(/\/$/,'')+'/학생용_프로그램/essay.html';
 return '<style id="thinkgrow-student-exit-style">#thinkgrow-student-exit{position:fixed;z-index:2147483647;bottom:12px;left:12px;display:inline-flex;align-items:center;gap:8px;min-height:42px;padding:0 15px;border:1px solid rgba(255,255,255,.25);border-radius:12px;background:#172033;color:#fff;font:600 14px/1.2 system-ui,sans-serif;text-decoration:none;box-shadow:0 4px 16px rgba(0,0,0,.24)}#thinkgrow-student-exit:hover{background:#263650}#thinkgrow-student-exit:focus-visible{outline:3px solid #f5c451;outline-offset:3px}@media(max-width:600px){#thinkgrow-student-exit{bottom:8px;left:8px;min-height:40px;padding:0 12px;font-size:13px}}</style><a id="thinkgrow-student-exit" href="'+href+'" aria-label="게임을 나가고 학생 배움터로 돌아가기">← 학생 배움터</a>';
}
function rewriteHtml(raw,engine,origin,hostingOrigin,ctx={}){
 const exitLink=ctx.role==='teacher'?teacherExitLink(engine,hostingOrigin):ctx.role==='student'?studentExitLink(hostingOrigin):'';
 if(engine.id==='eduworld-3d')return exitLink?raw.replace(/<body(?:\s[^>]*)?>/i,match=>match+exitLink):raw; // Keep relative asset URLs and signed identity intact.
 const prefix='/play/'+engine.id+'/class/'+engine.scope.class_id;
 const boot='<script>window.ClassroomGamePublicOrigin='+JSON.stringify(origin).replace(/</g,'\\u003c')+';window.ClassroomGameModulePort='+engine.port+';window.ClassroomGameEntryInfo='+JSON.stringify({hosting_origin:hostingOrigin,class_id:engine.scope.class_id,room_code:engine.roomCode}).replace(/</g,'\\u003c')+';</script><script src="/game-gateway.js"></script>';
 return raw.replace(/((?:src|href)=["'])\/(?!\/)([^"']*)/g,(_m,lead,asset)=>lead+(asset==='교사용_프로그램/qrcode.min.js'?'/game-qrcode.js':prefix+'/'+asset)).replace(/<head(?:\s[^>]*)?>/i,m=>m+boot).replace(/<body(?:\s[^>]*)?>/i,match=>match+exitLink);
}
function createGateway(options){
 const {backendPort,secret,origin,hostingOrigin}=options,engines=new Map(),starting=new Map();
 const maxEngines=Math.min(12,Math.max(1,Number(process.env.THINKGROW_MAX_GAME_ENGINES)||4));
 const runtimeId=crypto.randomUUID(),root=fs.mkdtempSync(path.join(require('node:os').tmpdir(),'thinkgrow-engines-'));
 const call=(action,data)=>backend(backendPort,secret,action,data);
 const remoteGames=createServerGameGateway({call:(action,data)=>backend(backendPort,secret,action,data,'server-games'),origin,hostingOrigin});
 async function authorized(req,target){
  const session=cookie(req,target.id,target.class_id)||(target.legacy?cookie(req,target.id):'');
  if(!session){const e=Error('학생 또는 교사 화면에서 게임 입장을 눌러 주세요.');e.status=401;throw e;}
  const ctx=await call('authorize',{session,game_id:target.id});
  if(target.class_id&&target.class_id!==ctx.class_id){const e=Error('다른 학급의 게임 입장 정보입니다.');e.status=403;throw e;}
  return {ctx,session};
 }
 async function snapshot(engine){
  if(engine.saving||!engine.child.connected||!engine.ready)return;engine.saving=true;
  const request=crypto.randomUUID();let listener,timer;
  try{
   const state=await new Promise((resolve,reject)=>{
    listener=msg=>{if(msg?.type==='thinkgrow-state'&&msg.request===request){if(msg.error)reject(Error('Engine snapshot failed'));else resolve(msg.state);}};
    engine.child.on('message',listener);timer=setTimeout(()=>reject(Error('Snapshot timeout')),4000);engine.child.send({type:'thinkgrow-snapshot',request});
   });
   const digest=crypto.createHash('sha256').update(JSON.stringify(state)).digest('hex');
   if(digest!==engine.lastDigest){await call('checkpoint',{game_id:engine.id,class_id:engine.scope.class_id,runtime_id:runtimeId,fence:engine.fence,state});engine.lastDigest=digest;}
  }finally{clearTimeout(timer);if(listener)engine.child.off('message',listener);engine.saving=false;}
 }
 function releaseEngine(engine){
  clearInterval(engine.timer);engine.timer=null;engine.ready=false;
  for(const socket of engine.sockets)socket.destroy();
  if(engines.get(engine.key)===engine)engines.delete(engine.key);
 }
 async function stop(engine){
  if(engine.stopping)return engine.stopping;
  engine.stopping=(async()=>{clearInterval(engine.timer);for(const socket of engine.sockets)socket.destroy();try{await snapshot(engine);}catch{}engine.ready=false;
   if(engine.child.exitCode===null){const exited=new Promise(resolve=>engine.child.once('exit',resolve));engine.child.kill();await exited;}
   releaseEngine(engine);
  })();return engine.stopping;
 }
 async function availablePort(){
  const probe=net.createServer();
  await new Promise((resolve,reject)=>{probe.once('error',reject);probe.listen(0,'127.0.0.1',resolve);});
  const port=probe.address().port;
  await new Promise((resolve,reject)=>probe.close(error=>error?reject(error):resolve()));
  return port;
 }
 const engineKey=(id,class_id)=>id+'__'+class_id;
 async function engineFor(id,ctx,session){
  const key=engineKey(id,ctx.class_id),current=engines.get(key);
  if(current?.ready&&!current.stopping&&current.child.exitCode===null){current.roomCode=ctx.room_code;return current;}
  if(starting.has(key)){await starting.get(key);return engineFor(id,ctx,session);}
  const job=(async()=>{
   if(current)await stop(current);
   if(engines.size>=maxEngines){const e=Error('동시에 실행할 수 있는 게임 방 수에 도달했습니다. 다른 방을 닫고 다시 시도해 주세요.');e.status=429;e.code='GAME_RUNTIME_CAPACITY';throw e;}
   const lease=await call('lease',{game_id:id,session,runtime_id:runtimeId,load:true});
   const spec=SPECS[id],port=await availablePort(),dataDir=path.join(root,id,ctx.class_id,crypto.randomUUID());fs.mkdirSync(dataDir,{recursive:true});
   if(engines.size>=maxEngines){const e=Error('동시에 실행할 수 있는 게임 방 수에 도달했습니다. 다른 방을 닫고 다시 시도해 주세요.');e.status=429;e.code='GAME_RUNTIME_CAPACITY';throw e;}
   if(id==='edu-runner-3d'&&lease.state?.database){const raw=Buffer.from(lease.state.database,'base64');if(raw.length>8*1024*1024)throw Error('Engine database too large');fs.writeFileSync(path.join(dataDir,'edu-runner.sqlite'),raw,{flag:'wx'});}
   const engine={id,key,port,secret:crypto.randomBytes(32).toString('hex'),instance:crypto.randomUUID(),scope:{class_id:ctx.class_id},roomCode:ctx.room_code,fence:lease.fence,runId:lease.run_id,ready:false,sockets:new Set()};
   const env={PATH:process.env.PATH,NODE_ENV:'production',PORT:String(spec.port),PICO_PORT:String(spec.port),CLASSROOM_GAME_PORT:String(spec.port),CLASSROOM_GAME_ID:id,
    CLASSROOM_GAME_INSTANCE:engine.instance,CLASSROOM_GAME_SCOPE:JSON.stringify(engine.scope),CLASSROOM_AUTH_SECRET:engine.secret,
    CLASSROOM_GAME_DATA_DIR:dataDir,THINKGROW_CLOUD_RUNTIME:'1'};
   env.PORT=String(port);env.PICO_PORT=String(port);env.CLASSROOM_GAME_PORT=String(port);
   for(const k of ['SYSTEMROOT','TEMP','TMP'])if(process.env[k])env[k]=process.env[k];
   engine.child=fork(path.join(ROOT,spec.file),[],{cwd:path.dirname(path.join(ROOT,spec.file)),env,stdio:['ignore','ignore','ignore','ipc']});engines.set(key,engine);
   // A crashed child must release its process slot even when nobody requests
   // that same room again. `stop()` is idempotent with this exit handler.
   engine.child.once('exit',()=>releaseEngine(engine));
   try{
    const until=Date.now()+20000;
    while(true){if(engine.child.exitCode!==null)throw Error('Bundled engine exited');try{await new Promise((resolve,reject)=>{const r=http.get({host:'127.0.0.1',port,path:'/api/health',headers:childHeaders({headers:{},method:'GET'},engine,{role:'health'},'/api/health')},s=>{s.resume();s.statusCode===200?resolve():reject(Error('health'));});r.on('error',reject);r.setTimeout(1000,()=>r.destroy());});break;}catch(e){if(Date.now()>until)throw e;await new Promise(r=>setTimeout(r,100));}}
    if(lease.state)await new Promise((resolve,reject)=>{const timeout=setTimeout(()=>{engine.child.off('message',listener);reject(Error('Restore timeout'));},4000);const listener=m=>{if(m?.type==='thinkgrow-restored'){clearTimeout(timeout);engine.child.off('message',listener);resolve();}};engine.child.on('message',listener);engine.child.send({type:'thinkgrow-restore',state:lease.state});});
    engine.ready=true;let busy=false;
    engine.timer=setInterval(async()=>{if(busy)return;busy=true;try{const renewed=await call('renew_lease',{game_id:id,class_id:engine.scope.class_id,run_id:engine.runId,runtime_id:runtimeId,fence:engine.fence});if(renewed.fence!==engine.fence)throw Error('Fence lost');await snapshot(engine);}catch{await stop(engine);}finally{busy=false;}},5000);
    return engine;
   }catch(e){await stop(engine);throw e;}
  })();starting.set(key,job);try{return await job;}finally{starting.delete(key);}
 }
 const server=http.createServer(async(req,res)=>{
  try{
   if(await remoteGames.handle(req,res))return;
   if(req.url==='/engine-launch'){
    if(req.method!=='POST'){json(res,405,{error:'Method not allowed'});return;}
    if(req.headers.origin!==hostingOrigin){json(res,403,{error:'허용되지 않은 접속 주소입니다.'});return;}
    const data=new URLSearchParams(await body(req));const result=await call('exchange',{token:data.get('token')});
    const destination='/play/'+result.game_id+'/class/'+encodeURIComponent(result.class_id)+result.entry+entryQuery(data.get('native_query'));
    res.writeHead(303,{'Location':destination,'Set-Cookie':'tg_engine_'+result.game_id+'_'+result.class_id+'='+result.session+'; HttpOnly; SameSite=Lax; Path=/play/'+result.game_id+'/class/'+encodeURIComponent(result.class_id)+'/; Max-Age=28800'+(origin.startsWith('https:')?'; Secure':''),'Cache-Control':'no-store','Referrer-Policy':'no-referrer'});res.end();return;
   }
   if(req.url==='/game-gateway.js'){res.writeHead(200,{'Content-Type':'application/javascript','Cache-Control':'no-cache'});res.end(fs.readFileSync(path.join(ROOT,'게임_서버/game_gateway.js')));return;}
   if(req.url==='/game-qrcode.js'){res.writeHead(200,{'Content-Type':'application/javascript','Cache-Control':'public, max-age=3600'});res.end(fs.readFileSync(path.join(ROOT,'교사용_프로그램/qrcode.min.js')));return;}
   if(req.url.startsWith('/internal/engines/')||req.url.startsWith('/internal/server-games/')){json(res,404,{error:'Not found'});return;}
   const target=route(req.url);
   if(!target){const upstream=http.request({host:'127.0.0.1',port:backendPort,path:req.url,method:req.method,headers:req.headers},r=>{res.writeHead(r.statusCode,r.headers);r.pipe(res);});upstream.on('error',()=>json(res,503,{error:'서비스를 준비 중입니다.'}));req.pipe(upstream);return;}
   const {ctx,session}=await authorized(req,target);
   if(!['GET','HEAD'].includes(req.method)&&req.headers.origin!==origin){json(res,403,{error:'다른 사이트의 요청입니다.'});return;}
   const engine=await engineFor(target.id,ctx,session);
   const upstream=http.request({host:'127.0.0.1',port:engine.port,path:target.upstream,method:req.method,headers:childHeaders(req,engine,ctx,target.upstream)},r=>{
    const headers={};for(const [k,v]of Object.entries(r.headers))if(!HOP.has(k)&&!['set-cookie','access-control-allow-origin','content-length'].includes(k))headers[k]=v;
    const upstreamCache=String(r.headers['cache-control']||'').trim();
    const cacheableEduworldGlb=engine.id==='eduworld-3d'&&req.method==='GET'&&/^\/assets\/.*\.glb(?:\?|$)/i.test(target.upstream)&&/^public,\s*max-age=\d+,\s*immutable$/i.test(upstreamCache);
    // Keep scoped/API/HTML responses private and uncached. EduWorld's bundled
    // GLBs are immutable public library assets and its static server explicitly
    // marks them immutable; preserve that exact policy through this proxy.
    headers['cache-control']=cacheableEduworldGlb?upstreamCache:'no-store';headers['referrer-policy']='no-referrer';
    if((r.headers['content-type']||'').includes('text/html')){let chunks=[],length=0;r.on('data',c=>{length+=c.length;if(length>4*1024*1024)r.destroy();else chunks.push(c);});r.on('end',()=>{const html=rewriteHtml(Buffer.concat(chunks).toString('utf8'),engine,origin,hostingOrigin,ctx);res.writeHead(r.statusCode,headers);res.end(html);});}
    else {
     res.writeHead(r.statusCode,headers);r.pipe(res);r.on('error',()=>res.destroy());
     if((r.headers['content-type']||'').includes('text/event-stream')){
      let busy=false;const timer=setInterval(async()=>{if(busy)return;busy=true;try{await call('authorize',{session,game_id:target.id});}catch{r.destroy();res.destroy();}finally{busy=false;}},5000);
      res.on('close',()=>{clearInterval(timer);r.destroy();});
     }
    }
   });upstream.on('error',()=>json(res,503,{error:'게임 연결을 복구 중입니다.'}));req.pipe(upstream);
  }catch(e){json(res,e.status||503,{error:e.status?e.message:'게임을 준비하지 못했습니다. 잠시 후 다시 시도해 주세요.',code:e.code||'ENGINE_UNAVAILABLE'});}
 });
 server.on('upgrade',async(req,socket,head)=>{
  if(remoteGames.matches(req.url)){await remoteGames.upgrade(req,socket,head);return;}
  try{
   const target=route(req.url);if(!target||req.headers.origin!==origin)throw Error('Forbidden');
   const {ctx,session}=await authorized(req,target),engine=await engineFor(target.id,ctx,session);
   const headers=childHeaders(req,engine,ctx,target.upstream);headers.connection='Upgrade';headers.upgrade='websocket';
   const upstream=http.request({host:'127.0.0.1',port:engine.port,path:target.upstream,headers});
   upstream.on('upgrade',(response,peer,upstreamHead)=>{
    socket.write('HTTP/1.1 101 Switching Protocols\r\n'+Object.entries(response.headers).map(([k,v])=>k+': '+v).join('\r\n')+'\r\n\r\n');
    if(upstreamHead.length)socket.write(upstreamHead);if(head.length)peer.write(head);
    engine.sockets.add(socket);socket.pipe(peer).pipe(socket);const timer=setInterval(()=>call('authorize',{session,game_id:target.id}).catch(()=>socket.destroy()),5000);
    socket.on('error',()=>peer.destroy());peer.on('error',()=>socket.destroy());socket.on('close',()=>{clearInterval(timer);engine.sockets.delete(socket);peer.destroy();});
   });upstream.on('response',r=>{r.resume();socket.destroy();});upstream.on('error',()=>socket.destroy());upstream.end();
  }catch{socket.end('HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n');}
 });
 return {server,close:async()=>{remoteGames.close();await Promise.all([...engines.values()].map(stop));server.closeIdleConnections();await new Promise(resolve=>server.close(resolve));},engines};
}
if(require.main===module){
 const secret=crypto.randomBytes(32).toString('hex'),backendPort=18081,port=Number(process.env.PORT||8080);
 const python=spawn(process.env.PYTHON||'python',['-B','-m','cloud.api_server'],{cwd:ROOT,env:{...process.env,PORT:String(backendPort),THINKGROW_ENGINE_BRIDGE_SECRET:secret},stdio:['ignore','inherit','inherit']});
 const gateway=createGateway({backendPort,secret,origin:process.env.THINKGROW_ENGINE_ORIGIN||'http://127.0.0.1:'+port,hostingOrigin:process.env.THINKGROW_PUBLIC_ORIGIN});
 let shuttingDown=false;
 gateway.server.listen(port,'0.0.0.0');python.on('exit',()=>{if(!shuttingDown)process.exit(1);});
 process.on('SIGTERM',async()=>{shuttingDown=true;const timeout=setTimeout(()=>process.exit(0),8000);await gateway.close();python.kill();clearTimeout(timeout);process.exit(0);});
}
module.exports={createGateway,route,rewriteHtml,childHeaders,entryQuery};
