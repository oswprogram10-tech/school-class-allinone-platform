'use strict';
const http=require('node:http'),https=require('node:https'),fs=require('node:fs'),path=require('node:path'),os=require('node:os'),crypto=require('node:crypto');
const {Store}=require('./server/store.cjs'),{Classroom,Fault}=require('./server/classroom.cjs'),{verifyProxy,attachSnapshots,restoreScopedSnapshot}=require('./server/platform.cjs');
const Lessons=require('./src/lessons.js');
const ROOT=__dirname,VERSION='0.4.0';
const STATIC=new Set(['home.html','index.html','teacher.html','student.html','room.html','performance.html','map-lab.html','styles.css','classroom.css','assets/asset-catalog.json','src/core.js','src/terrain.js','src/process.js','src/map.js','src/assets.js','src/spaces.js','src/interior-view.js','src/entry-controls.js','src/entry-editor.js','src/glb-loader.js','src/map-editor.js','src/map-lab.js','src/lessons.js','src/app.js','src/api.js','src/teacher.js','src/student.js','src/room.js','src/view.js','src/performance.js','vendor/three.min.js']);
const MIME={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.json':'application/json; charset=utf-8','.glb':'model/gltf-binary','.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg','.webp':'image/webp'};
const GLB_ASSET=/^assets\/.+\.glb$/i;
const escape=value=>String(value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function worksheetMap(lesson){
 const world=Lessons.worldFor(lesson),bounds=world.bounds||{minX:-42,minZ:-42,maxX:42,maxZ:42},span=Math.max(bounds.maxX-bounds.minX,bounds.maxZ-bounds.minZ),scale=380/span,px=x=>20+(x-bounds.minX)*scale,pz=z=>20+(z-bounds.minZ)*scale;let shapes='';
 if(world.terrain){const t=world.terrain;for(let j=0;j<t.depth;j++)for(let i=0;i<t.width;i++)if(t.cells[j*t.width+i])shapes+='<rect x="'+px(bounds.minX+i*12)+'" y="'+pz(bounds.minZ+j*12)+'" width="'+(12*scale+.2)+'" height="'+(12*scale+.2)+'" fill="#dfe7d5"/>';for(const edge of world.segments)shapes+='<line x1="'+px(edge.a.x)+'" y1="'+pz(edge.a.z)+'" x2="'+px(edge.b.x)+'" y2="'+pz(edge.b.z)+'" stroke="#fffdf2" stroke-width="'+(6.4*scale)+'"/>';}
 else for(const line of world.roads){shapes+='<path d="M '+px(line)+' 20 V 400 M 20 '+pz(line)+' H 400" stroke="#ddd" stroke-width="'+(6.4*scale)+'"/>';}
 for(const edge of lesson.closures)shapes+='<line x1="'+px(edge.a.x)+'" y1="'+pz(edge.a.z)+'" x2="'+px(edge.b.x)+'" y2="'+pz(edge.b.z)+'" stroke="#b77b61" stroke-width="3"/>';
 for(const p of lesson.landmarks){const x=px(p.x),z=pz(p.z),right=x>290;shapes+='<g><circle cx="'+x+'" cy="'+z+'" r="4"/><text x="'+(x+(right?-6:6))+'" y="'+(z-5)+'" text-anchor="'+(right?'end':'start')+'">'+escape(p.name)+'</text></g>';}
 return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 420">'+shapes+'</svg>';
}
function createApplication(options={}){
 let assetManifest=null;
 const manifestPath=options.assetManifest||process.env.CLASSROOM_GAME_ASSET_MANIFEST||null;
 if(manifestPath){try{assetManifest=JSON.parse(fs.readFileSync(manifestPath,'utf8'));}catch{assetManifest={};}}
 const proxy=options.proxy||null,store=options.store||new Store(options.dataDir||path.join(os.homedir(),'.eduworld-3d','data'));
 const model=new Classroom(store,{now:options.now,proxy:Boolean(proxy)}),setupToken=options.setupToken||crypto.randomBytes(24).toString('base64url');
 const clients=new Set(),limits=new Map();let server,closed=false;
 const cookiePrefix=()=> 'eduworld_'+server.address().port+'_';
 function cookieName(selector){return cookiePrefix()+(selector?'s_'+selector.replace(/[^A-Za-z0-9_-]/g,''):'teacher');}
 function credential(req,url){const selector=req.headers['x-eduworld-student']||url.searchParams.get('student')||'';if(selector&&!/^[A-Za-z0-9_-]{1,80}$/.test(selector))throw new Fault('ACTOR_SELECTOR',400);const name=cookieName(selector);const cookie=(req.headers.cookie||'').split(';').map(s=>s.trim()).find(v=>v.startsWith(name+'='));return {token:cookie?cookie.slice(name.length+1):'',selector};}
 function actor(req,url){
  if(proxy){const claim=verifyProxy(req,proxy,model.now());if(!claim||claim.role==='health')throw new Fault('PLATFORM_IDENTITY_REQUIRED',401);return model.proxyActor(claim);}
  const entry=credential(req,url),current=model.authenticate(entry.token);if(entry.selector&&current.id!==entry.selector)throw new Fault('ACTOR_SELECTOR',403);return current;
 }
 function send(res,status,value){if(res.headersSent)return;res.writeHead(status,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store'});res.end(JSON.stringify(value));}
 function sessionResponse(res,result){const selector=result.actor.role==='student'?result.actor.id:'';res.setHeader('Set-Cookie',cookieName(selector)+'='+result.token+'; HttpOnly; SameSite=Strict; Path=/; Max-Age='+Math.floor((result.expires-model.now())/1000)+(options.tls?'; Secure':''));send(res,200,{actor:result.actor,expires:result.expires});}
 function rate(key,maximum,window=60000){const now=model.now();const value=limits.get(key);if(!value||value.reset<=now){limits.set(key,{count:1,reset:now+window});}else{value.count++;if(value.count>maximum)throw new Fault('RATE_LIMIT',429);}if(limits.size>2000)for(const [k,v]of limits)if(v.reset<=now)limits.delete(k);}
 async function body(req){if(req.headers['content-type']?.split(';')[0]!=='application/json')throw new Fault('JSON_REQUIRED',415);if(Number(req.headers['content-length'])>65536){req.resume();throw new Fault('BODY_TOO_LARGE',413);}return new Promise((resolve,reject)=>{const parts=[];let size=0,failed=false;req.on('data',part=>{if(failed)return;size+=part.length;if(size>65536){failed=true;reject(new Fault('BODY_TOO_LARGE',413));}else parts.push(part);});req.on('error',reject);req.on('end',()=>{if(failed)return;try{resolve(JSON.parse(Buffer.concat(parts).toString('utf8')));}catch{reject(new Fault('JSON_INVALID'));}});});}
 function requestGuard(req){
  if(proxy)return;
  let target;try{target=new URL((options.tls?'https':'http')+'://'+req.headers.host);}catch{throw new Fault('HOST_INVALID',403);}
  const allowed=options.allowedHosts||['127.0.0.1','localhost','[::1]'];if(!allowed.includes(target.hostname))throw new Fault('HOST_FORBIDDEN',403);
  if(req.headers.origin&&req.headers.origin!==target.origin)throw new Fault('ORIGIN_FORBIDDEN',403);
  if(req.headers['sec-fetch-site']==='cross-site')throw new Fault('ORIGIN_FORBIDDEN',403);
 }
 const handler=async(req,res)=>{
  res.setHeader('X-Content-Type-Options','nosniff');res.setHeader('Referrer-Policy','no-referrer');
  const frame=options.frameOrigin&&/^https:\/\/[A-Za-z0-9.-]+(?::\d+)?$/.test(options.frameOrigin)?' '+options.frameOrigin:'';
  res.setHeader('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'self'"+frame);
  try{
   requestGuard(req);const url=new URL(req.url,'http://local'),route=url.pathname;
   if(route==='/api/health'){if(proxy&&!verifyProxy(req,proxy,model.now()))throw new Fault('PLATFORM_IDENTITY_REQUIRED',401);return send(res,200,{ok:true,gameId:'eduworld-3d',instance:proxy?.instance||null,accessMode:proxy?'class':'standalone',version:VERSION});}
   if(route==='/api/assets/status'&&req.method==='GET'){if(proxy&&!verifyProxy(req,proxy,model.now()))throw new Fault('PLATFORM_IDENTITY_REQUIRED',401);return send(res,200,{ok:true,manifestLoaded:Boolean(manifestPath),manifestCount:assetManifest?Object.keys(assetManifest).filter(key=>key!=='__meta__').length:0});}
   if(proxy&&!verifyProxy(req,proxy,model.now()))throw new Fault('PLATFORM_IDENTITY_REQUIRED',401);
   if(route==='/api/bootstrap'&&req.method==='GET')return send(res,200,{needsSetup:!Object.keys(store.data.teachers).length,proxy:Boolean(proxy),recovered:Boolean(store.recovered)});
   if(!['GET','HEAD'].includes(req.method)){
    if(req.headers['x-eduworld-request']!=='1')throw new Fault('REQUEST_HEADER_REQUIRED',403);
    if(!['POST','PUT'].includes(req.method))throw new Fault('METHOD_NOT_ALLOWED',405);
   }
   if(['/api/register','/api/login','/api/join'].includes(route)&&req.method==='POST'){
    if(proxy)throw new Fault('USE_PLATFORM_AUTH',403);rate('login:'+req.socket.remoteAddress,120);
    const data=await body(req);
    if(route==='/api/register'){
     if(!Object.keys(store.data.teachers).length){if(req.headers['x-setup-token']!==setupToken||!['127.0.0.1','::1','::ffff:127.0.0.1'].includes(req.socket.remoteAddress))throw new Fault('SETUP_TOKEN_REQUIRED',403);}
     return sessionResponse(res,model.register(data,data.invite));
    }
    return sessionResponse(res,route==='/api/login'?model.login(data):model.join(data));
   }
   if(route.startsWith('/api/')){
    const current=actor(req,url);rate('actor:'+current.id,600);
    if(route==='/api/me'&&req.method==='GET')return send(res,200,{actor:current});
    if(route==='/api/logout'&&req.method==='POST'){if(!proxy){model.logout(credential(req,url).token);res.setHeader('Set-Cookie',cookieName(credential(req,url).selector)+'=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0');}return send(res,200,{ok:true});}
    if(route==='/api/invites'&&req.method==='POST')return send(res,200,model.invite(current));
    if(route==='/api/catalog'&&req.method==='GET'){model.teacher(current);return send(res,200,Object.keys(Lessons.SUBJECTS).map(subject=>Lessons.defaultLesson(subject)));}
    if(route==='/api/classes'){
     if(req.method==='GET')return send(res,200,model.classes(current));
     if(req.method==='POST')return send(res,200,model.createClass(current,await body(req)));
    }
    if(route==='/api/lessons'){
     if(req.method==='GET')return send(res,200,model.library(current));
     if(req.method==='POST')return send(res,200,model.createLesson(current,await body(req)));
    }
    const lessonMatch=route.match(/^\/api\/lessons\/([A-Za-z0-9_-]+)(\/(?:publish|update))?$/);
    if(lessonMatch){
     if(lessonMatch[2]==='/publish'&&req.method==='POST'){const data=await body(req);return send(res,200,model.publish(current,lessonMatch[1],data.expectedVersion));}
     if(!lessonMatch[2]&&req.method==='GET')return send(res,200,model.lessonOwner(current,lessonMatch[1]));
     if((!lessonMatch[2]&&req.method==='PUT')||(lessonMatch[2]==='/update'&&req.method==='POST')){const data=await body(req);return send(res,200,model.saveLesson(current,lessonMatch[1],data.lesson,data.expectedVersion));}
    }
    if(route==='/api/connect'&&req.method==='POST'){const data=await body(req);return send(res,200,model.connect(current,data.tabId,{recover:data.recover===undefined?false:data.recover}));}
    if(route==='/api/start'&&req.method==='POST')return send(res,200,model.start(current,await body(req)));
    if(route==='/api/control'&&req.method==='POST')return send(res,200,model.control(current,await body(req)));
    if(route==='/api/command'&&req.method==='POST'){rate('command:'+current.id,40,1000);return send(res,200,model.command(current,await body(req),req.headers['x-eduworld-tab']));}
    if(route==='/api/state'&&req.method==='GET'){if(current.role==='student')model.tab(current,req.headers['x-eduworld-tab']);return send(res,200,model.snapshot(current,url.searchParams.get('classId')));}
    if(route==='/api/events'&&req.method==='GET'){
     if(clients.size>=64)throw new Fault('STREAM_CAPACITY',429);
     const classId=url.searchParams.get('classId'),tabId=url.searchParams.get('tabId');model.classFor(current,classId);if(current.role==='student')model.tab(current,tabId);
     res.writeHead(200,{'Content-Type':'text/event-stream','Cache-Control':'no-store','Connection':'keep-alive','X-Accel-Buffering':'no'});res.write(': connected\n\n');
     const entry={res};clients.add(entry);const began=Date.now();
     const timer=setInterval(()=>{try{
      if(proxy&&Date.now()-began>15000){res.end();return;}
      if(!proxy)model.authenticate(credential(req,url).token);if(current.role==='student')model.tab(current,tabId);
      if(res.writableLength>262144){res.destroy();return;}
      if(res.writableLength>65536)return;
      res.write('data: '+JSON.stringify(model.snapshot(current,classId))+'\n\n');
     }catch(error){res.write('event: blocked\ndata: '+JSON.stringify({error:error.code||'SESSION_ENDED'})+'\n\n');res.end();}},100);
     req.on('close',()=>{clearInterval(timer);clients.delete(entry);});return;
    }
    if(route==='/api/worksheet'&&req.method==='GET'){
     const record=model.lessonOwner(current,url.searchParams.get('lessonId')),revisionId=url.searchParams.get('revisionId');const revision=revisionId?record.revisions.find(r=>r.id===revisionId):null;
     if(revisionId&&!revision)throw new Fault('REVISION_NOT_FOUND',404);const lesson=revision?revision.lesson:record.draft;
     const svg=worksheetMap(lesson);
     res.writeHead(200,{'Content-Type':'text/html; charset=utf-8','Content-Disposition':'inline','Cache-Control':'no-store'});
     res.end('<!doctype html><html lang="ko"><meta charset="utf-8"><title>'+escape(lesson.title)+' 학습지</title><link rel="stylesheet" href="./../classroom.css"><body class="worksheet"><h1>'+escape(lesson.title)+'</h1><p>이름 __________ 짝 __________ 날짜 __________</p><p>지도 번호 '+lesson.seed+' · '+(revision?'판본 '+revision.number:'초안')+' · '+(lesson.curriculum.reviewed?'교사 검수 표시':'검수 전 연습')+'</p>'+svg+'<h2>안내자 기록</h2><p>상대에게 설명할 내용: __________________________________________</p><h2>이동자·제작자 기록</h2><p>따라 한 순서와 결과: __________________________________________</p><p>역할을 바꾼 뒤 알게 된 점: ____________________________________</p><p>성취기준: '+escape(lesson.curriculum.standardCode||'검수 전')+'</p><p>자료 출처: '+escape(lesson.curriculum.source)+'</p><p>브라우저의 인쇄 메뉴에서 출력하거나 PDF로 저장하세요.</p></body></html>');return;
    }
    throw new Fault('API_NOT_FOUND',404);
   }
   if(!['GET','HEAD'].includes(req.method))throw new Fault('METHOD_NOT_ALLOWED',405);
   let name=decodeURIComponent(route).replace(/^\//,'')||'home.html';
   if(name.includes('\\')||name.split('/').some(part=>part==='.'||part==='..'))throw new Fault('FILE_NOT_FOUND',404);
   let filename=null,isAsset=false,verifiedAssetContent=null;
   if(name.startsWith('assets/')){

    isAsset=true;

    if(assetManifest!==null&&Object.prototype.hasOwnProperty.call(assetManifest,name)){

     const mapped=assetManifest[name];

     let targetPath=null,expectedSha=null,expectedBytes=null,packRoot=null,packKey=null;

     if(typeof mapped==='string'){

      targetPath=mapped;

      const m=assetManifest.__meta__&&assetManifest.__meta__[name];

      if(m){expectedSha=m.sha256;expectedBytes=m.bytes;packRoot=m.pack_root;packKey=m.pack_key;}

     }else if(mapped&&typeof mapped==='object'){

      targetPath=mapped.path;expectedSha=mapped.sha256;expectedBytes=mapped.bytes;packRoot=mapped.pack_root;packKey=mapped.pack_key;

     }

     if(typeof targetPath==='string'&&typeof expectedSha==='string'&&/^[a-f0-9]{64}$/i.test(expectedSha)&&

        Number.isSafeInteger(expectedBytes)&&expectedBytes>=0&&expectedBytes<=32*1024*1024&&

        typeof packRoot==='string'&&typeof packKey==='string'&&packKey&&path.basename(packKey)===packKey&&

        !packKey.includes('/')&&!packKey.includes('\\')){

      try{

       const assetRoot=options.assetDir||process.env.CLASSROOM_GAME_ASSET_DIR;

       if(!assetRoot)throw new Error('RESOURCE_PACK_ROOT_REQUIRED');

       const resolvedAssetRoot=fs.realpathSync(assetRoot);

       if(fs.lstatSync(assetRoot).isSymbolicLink())throw new Error('RESOURCE_PACK_ROOT_REPARSE');

       const packsRoot=path.basename(path.resolve(assetRoot)).toLowerCase()==='packs'?resolvedAssetRoot:path.join(resolvedAssetRoot,'packs');

       const actualPackRoot=path.resolve(packRoot);

       const expectedPackRoot=path.resolve(packsRoot,packKey);

       if(path.relative(expectedPackRoot,actualPackRoot)!=='')throw new Error('RESOURCE_PACK_ROOT_MISMATCH');

       if(fs.lstatSync(actualPackRoot).isSymbolicLink())throw new Error('RESOURCE_PACK_ROOT_REPARSE');

       const realPackRoot=fs.realpathSync(actualPackRoot);

       if(path.relative(expectedPackRoot,realPackRoot)!=='')throw new Error('RESOURCE_PACK_ROOT_ESCAPE');

       const lexicalFile=path.resolve(targetPath);

       const relFile=path.relative(realPackRoot,lexicalFile);

       if(!relFile||relFile==='..'||relFile.startsWith('..'+path.sep)||path.isAbsolute(relFile))throw new Error('RESOURCE_ASSET_ESCAPE');

       let cursor=realPackRoot;

       for(const part of relFile.split(path.sep)){

        cursor=path.join(cursor,part);

        if(fs.lstatSync(cursor).isSymbolicLink())throw new Error('RESOURCE_ASSET_REPARSE');

       }

       const realFile=fs.realpathSync(lexicalFile);

       const realRel=path.relative(realPackRoot,realFile);

       if(!realRel||realRel==='..'||realRel.startsWith('..'+path.sep)||path.isAbsolute(realRel))throw new Error('RESOURCE_ASSET_ESCAPE');

       const stat=fs.statSync(realFile);

       if(!stat.isFile()||stat.size!==expectedBytes)throw new Error('RESOURCE_ASSET_SIZE_MISMATCH');

       const content=fs.readFileSync(realFile);

       const actualSha=crypto.createHash('sha256').update(content).digest('hex');

       if(actualSha.toLowerCase()!==expectedSha.toLowerCase())throw new Error('RESOURCE_ASSET_HASH_MISMATCH');

       filename=realFile;

       verifiedAssetContent=content;

      }catch{}

     }

     if(!filename)throw new Fault('FILE_NOT_FOUND',404);

}else if(STATIC.has(name)){
     // Core module static asset shipped in signed base package (e.g. assets/asset-catalog.json)
     try{
      const candidate=path.resolve(ROOT,...name.split('/'));
      const realRoot=fs.realpathSync(ROOT),realFile=fs.realpathSync(candidate),rel=path.relative(realRoot,realFile);
      if(rel!==''&&rel!=='..'&&!rel.startsWith('..'+path.sep)&&!path.isAbsolute(rel)&&fs.statSync(realFile).isFile()){
       filename=realFile;
      }
     }catch{}
     if(!filename)throw new Fault('FILE_NOT_FOUND',404);
    }else if(assetManifest===null&&process.env.THINKGROW_CLOUD_RUNTIME!=='1'){
     // Unconfigured local dev mode fallback
     try{
      const candidate=path.resolve(ROOT,...name.split('/'));
      const assetRoot=path.resolve(ROOT,'assets'),realRoot=fs.realpathSync(assetRoot),realFile=fs.realpathSync(candidate),rel=path.relative(realRoot,realFile);
      if(rel!==''&&rel!=='..'&&!rel.startsWith('..'+path.sep)&&!path.isAbsolute(rel)&&fs.statSync(realFile).isFile()){
       filename=realFile;
      }
     }catch{}
     if(!filename&&!STATIC.has(name))throw new Fault('FILE_NOT_FOUND',404);
    }else{
     // Configured resource pack mode: missing asset strictly 404 (NEVER fall back to dev assets!)
     throw new Fault('FILE_NOT_FOUND',404);
    }
   }else if(STATIC.has(name)){
    try{
     const candidate=path.resolve(ROOT,...name.split('/'));
     const realRoot=fs.realpathSync(ROOT),realFile=fs.realpathSync(candidate),rel=path.relative(realRoot,realFile);
     if(rel!==''&&rel!=='..'&&!rel.startsWith('..'+path.sep)&&!path.isAbsolute(rel)&&fs.statSync(realFile).isFile()){
      filename=realFile;
     }
    }catch{}
    if(!filename)throw new Fault('FILE_NOT_FOUND',404);
   }else{
    throw new Fault('FILE_NOT_FOUND',404);
   }
   if(!filename||!fs.existsSync(filename))throw new Fault('FILE_NOT_FOUND',404);
   if(proxy&&name==='home.html'){const current=actor(req,url);name=current.role==='teacher'?'teacher.html':'student.html';filename=path.resolve(ROOT,name);}
   if(proxy&&['teacher.html','performance.html','map-lab.html'].includes(name)&&actor(req,url).role!=='teacher')throw new Fault('TEACHER_REQUIRED',403);
   const assetCache=isAsset?'public, max-age=31536000, immutable':'no-cache';
   res.writeHead(200,{'Content-Type':MIME[path.extname(filename).toLowerCase()]||'application/octet-stream','Cache-Control':assetCache});if(req.method==='HEAD')res.end();else if(verifiedAssetContent!==null)res.end(verifiedAssetContent);else fs.createReadStream(filename).on('error',()=>res.destroy()).pipe(res);
  }catch(error){send(res,error instanceof Fault?error.status:error.code==='STATE_WRITE_FAILED'?503:400,{error:error instanceof Fault?error.code:error.code==='STATE_WRITE_FAILED'?'STATE_WRITE_FAILED':'REQUEST_FAILED'});}
 };
 server=options.tls?https.createServer(options.tls,handler):http.createServer(handler);
 const checkpoint=setInterval(()=>{try{model.flush();}catch{for(const entry of clients)entry.res.end();}},1000);checkpoint.unref();
 return {server,model,store,setupToken,listen(port=8766,host='127.0.0.1'){return new Promise((resolve,reject)=>{server.once('error',reject);server.listen(port,host,()=>{server.off('error',reject);resolve(server.address());});});},async close(){if(closed)return;closed=true;clearInterval(checkpoint);for(const entry of clients)entry.res.end();await new Promise(resolve=>server.close(resolve));store.close();}};
}
function createManagedRuntime(){
 const proxy=process.env.CLASSROOM_GAME_SCOPE?{secret:process.env.CLASSROOM_AUTH_SECRET||process.env.CLASSROOM_INSTANCE_TOKEN,internalToken:process.env.CLASSROOM_INSTANCE_TOKEN,instance:process.env.CLASSROOM_GAME_INSTANCE,scope:JSON.parse(process.env.CLASSROOM_GAME_SCOPE)}:null;
 if(!proxy||!proxy.secret||!proxy.instance||typeof proxy.scope.class_id!=='string'||!proxy.scope.class_id)throw Error('PLATFORM_CONFIG_REQUIRED');
 const dataDir=process.env.CLASSROOM_GAME_DATA_DIR;
 if(!dataDir)throw Error('PLATFORM_DATA_DIR_REQUIRED');
 const app=createApplication({dataDir,proxy,allowedHosts:process.env.EDUWORLD_ALLOWED_HOSTS?.split(','),frameOrigin:process.env.EDUWORLD_FRAME_ORIGIN,assetManifest:process.env.CLASSROOM_GAME_ASSET_MANIFEST,assetDir:process.env.CLASSROOM_GAME_ASSET_DIR});
 attachSnapshots(app.store);
 app.getCheckpoint=()=>app.store.export();
 app.restoreCheckpoint=value=>restoreScopedSnapshot(app.store,value);
 return app;
}
if(require.main===module){console.error('게임은 생각쑥쑥 교사용 앱에서 실행해 주세요.');process.exitCode=1;}
module.exports={createApplication,createManagedRuntime,VERSION};
