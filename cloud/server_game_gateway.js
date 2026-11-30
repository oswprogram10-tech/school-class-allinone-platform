'use strict';
// Proxy approved remote containers only. Uploaded game code is never loaded here.
const http = require('node:http'), https = require('node:https');
const {createStateSync,isStateRequired}=require('./server_game_state_sync');
const {approvedPacks,launchAssets,clientScript}=require('./server_game_assets');
const library=require('./server_game_library');
const PREFIX = '/api/games/server-sessions/play/';
const MAX_BODY = 16 * 1024 * 1024;
const ALLOWED = new Set(['accept','accept-language','content-type','content-length','range','if-none-match','if-modified-since']);
// Contract v1: approved `ui` flags map to fixed tokens. Only the keys and literal values
// in these tables can ever reach the sandbox/allow attributes or the CSP sandbox directive.
// allow-same-origin, allow-top-navigation* and allow-popups* are deliberately absent.
const BASE_SANDBOX = 'allow-scripts allow-forms';
const UI_SANDBOX = [['modals','allow-modals'],['pointer_lock','allow-pointer-lock'],['downloads','allow-downloads']];
const UI_FULLSCREEN_ATTRS = ' allow="fullscreen" allowfullscreen';
// Requests between the gateway and the game (state save/load) live under this prefix.
// Browsers never reach it.
const PRIVATE_SEGMENT = '__thinkgrow';
// Per-socket idle limit for proxied requests; matches the longest approved run
// (resources.timeout_seconds 3600 for WebSocket games; games with SSE stay at 300).
const PROXY_IDLE_MS = 3600 * 1000;
// Successful authorize results are reused for this long, per (session id, session value).
const AUTH_CACHE_MS = 3000;
const AUTH_CACHE_MAX = 2000;
// Cumulative limit for responses that are piped through unchanged (event streams are exempt).
const MAX_PIPED_BYTES = 64 * 1024 * 1024;
// Cloud Run's front end does not tell the gateway when a page with an event stream goes away:
// writes keep succeeding (the example game writes every 15 s), so in the 2026-11-30 rehearsal a
// stream outlived its page by the full 3600 s and kept the game instance (and state saves) running.
// Each event stream is therefore ended after this long, between two events. EventSource
// (TgClient.sse) reconnects by itself within a second; a page that is gone does not.
const STREAM_MAX_AGE_MS = 5 * 60 * 1000;
const STREAM_END_CHECK_MS = 1000;
// True when the last bytes of an event stream end an event (a blank line), so ending the stream
// now cannot cut an event in half. Unclear endings answer false: the end waits for the next check.
function atEventBoundary(tail){return /\n\n$|\r\n\r\n$|\n\r\n$|\r\r$/.test(tail);}
function flag(ui,key){return !!ui&&typeof ui==='object'&&Object.prototype.hasOwnProperty.call(ui,key)&&ui[key]===true;}
function sandboxTokens(ui){return [BASE_SANDBOX,...UI_SANDBOX.filter(([key])=>flag(ui,key)).map(([,token])=>token)].join(' ');}
function frameAllow(ui){return flag(ui,'fullscreen')?UI_FULLSCREEN_ATTRS:'';}
// Decide on the path the game server would see: fully decoded, lower case, empty and
// "." segments removed, ".." applied, matrix parameters cut off. null when it cannot be decoded.
function pathSegments(path) {
  let value=String(path).split('?')[0].split('#')[0];
  for(let n=0;;n++){
    let next;try{next=decodeURIComponent(value);}catch{return null;}
    if(next===value)break;
    if(n>=8)return null;
    value=next;
  }
  const parts=[];
  for(const raw of value.replace(/\\/g,'/').split('/')){
    const part=raw.split(/[;?#]/)[0].trim().toLowerCase();
    if(!part||part==='.')continue;
    if(part==='..'){parts.pop();continue;}
    parts.push(part);
  }
  return parts;
}
function isPrivatePath(path) {
  const parts=pathSegments(path);
  return parts===null||parts[0]===PRIVATE_SEGMENT;
}
// GAME-S2: every spelling the game server would read as /__thinkgrow_library (case, encoding,
// "//", ";", "..") is kept by the gateway. Only the exact path is ever answered; the other
// spellings get the same 404 as /__thinkgrow/.
function isLibraryPath(path) {
  const parts=pathSegments(path);
  return parts!==null&&parts[0]===library.LIBRARY_SEGMENT;
}
function route(value) {
  if (!value.startsWith(PREFIX)) return null;
  let decoded = value.split('?')[0];
  for (let n=0;n<3;n++) {
    decoded = decodeURIComponent(decoded);
    if (/[\\\r\n\0]/.test(decoded) || decoded.split('/').some(p=>p==='.'||p==='..')) throw Error('Invalid game path');
  }
  const match = value.match(/^\/api\/games\/server-sessions\/play\/([a-f0-9]{32})\/([A-Za-z0-9_-]{32,100})(\/[^#]*)$/);
  if (!match) throw Error('Invalid game route');
  return {id:match[1],session:match[2],prefix:PREFIX+match[1]+'/'+match[2],path:match[3]};
}
function notFound(res){return error(res,404,'찾을 수 없는 게임 경로입니다.');}
function error(res, status, message) {
  if (res.headersSent) {res.destroy();return true;}
  res.writeHead(status, {'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','Referrer-Policy':'no-referrer'});
  res.end(JSON.stringify({error:message}));
  return true;
}
function escape(value) {return String(value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
// `packs` (GAME-V5) is the checked asset pack list and `kinds` (GAME-S2) the checked content
// sharing kinds; when both are empty the script is unchanged.
function shim(prefix, context, packs=[], kinds=[]) {
  return `(()=>{const p=${JSON.stringify(prefix)},o=location.origin;window.ThinkgrowGame=${JSON.stringify({...context,base_path:prefix}).replace(/</g,'\\u003c')};
  function url(v){let s=String(v);if(s.startsWith(o+'/'))s=s.slice(o.length);if(s.startsWith('/')&&!s.startsWith('//')&&!s.startsWith(p+'/'))return p+s;return s;}
  const f=window.fetch;window.fetch=(v,i={})=>f(v instanceof Request?new Request(url(v.url),v):url(v),{...i,credentials:'omit'});
  const x=XMLHttpRequest.prototype.open;XMLHttpRequest.prototype.open=function(m,u,...a){this.withCredentials=false;return x.call(this,m,url(u),...a);};
  const W=window.WebSocket;window.WebSocket=class extends W{constructor(u,...a){let s=String(u);if(s.startsWith('/'))s=o.replace(/^http/,'ws')+url(s);else if(s.startsWith(o.replace(/^http/,'ws')+'/'))s=o.replace(/^http/,'ws')+url(s.slice(o.replace(/^http/,'ws').length));super(s,...a);}};
  const E=window.EventSource;if(E)window.EventSource=class extends E{constructor(u,i={}){super(url(u),{...i,withCredentials:false});}};
  })();`+(packs.length?clientScript(packs):'')+(kinds.length?library.libraryClientScript(prefix,kinds):'');
}
// GAME-S2: content sharing kinds of an authorize result. Teacher sessions only; the app already
// sends an empty list to students, this is a second check.
function sharingKinds(ctx) {
  return ctx&&ctx.context&&ctx.context.role==='teacher'?library.approvedKinds(ctx.content_sharing):[];
}
function createServerGameGateway({call, origin, hostingOrigin, allowLocalUpstream=false, authCacheMs=AUTH_CACHE_MS, authCacheMax=AUTH_CACHE_MAX, maxPipedBytes=MAX_PIPED_BYTES, now=Date.now, stateOptions={}, streamMaxAgeMs=STREAM_MAX_AGE_MS, streamEndCheckMs=STREAM_END_CHECK_MS}) {
  const activeSockets=new Set();
  function limitStreamAge(r,res) {
    if(!(streamMaxAgeMs>0))return;
    let tail='\n\n',check=null; // the start of a stream counts as a boundary
    r.on('data',chunk=>{tail=(tail+Buffer.from(chunk).subarray(-4).toString('latin1')).slice(-4);});
    const finish=()=>{
      if(res.writableEnded||res.destroyed||!atEventBoundary(tail))return;
      clearInterval(check);r.unpipe(res);r.destroy();res.end();
    };
    const due=setTimeout(()=>{check=setInterval(finish,streamEndCheckMs);finish();},streamMaxAgeMs);
    res.on('close',()=>{clearTimeout(due);clearInterval(check);});
  }
  function upstream(ctx) {
    const target = new URL(ctx.origin);
    if (target.username||target.password||target.pathname!=='/'||target.search||target.hash ||
        !(target.protocol==='https:'&&target.hostname.endsWith('.run.app')&&!target.port) &&
        !(allowLocalUpstream&&target.protocol==='http:'&&target.hostname==='127.0.0.1')) throw Error('Unapproved runtime origin');
    return target;
  }
  // GAME-V3 state keeping. Active only for authorize results that carry `state` (persists_data games).
  const stateSync=createStateSync({call,upstream,...stateOptions});
  function checkOrigin(req) {
    if(req.headers.origin && !['null',origin].includes(req.headers.origin)) {const e=Error('허용되지 않은 게임 접속입니다.');e.status=403;throw e;}
  }
  // Authorization cache. The key holds BOTH the session id and the session value, so a request
  // with a wrong session value can never receive another session's result. Only successes are
  // kept, for authCacheMs counted from the moment the answer arrived. The stored result holds an
  // ID token: it is never logged and never served past its lifetime. Callers only read it.
  // Map order is insertion order, and every store re-inserts, so the oldest entries come first.
  const cache=new Map(),pending=new Map();
  const cacheKey=target=>target.id+':'+target.session;
  function forget(key){cache.delete(key);pending.delete(key);}
  function remember(key,value) {
    if(!(authCacheMs>0))return;
    const at=now();
    cache.delete(key);
    for(const [oldKey,entry] of cache){if(at-entry.at<authCacheMs)break;cache.delete(oldKey);}
    cache.set(key,{value,at});
    while(cache.size>authCacheMax)cache.delete(cache.keys().next().value);
  }
  function fresh(key) {
    const entry=cache.get(key);
    if(!entry)return null;
    if(now()-entry.at>=authCacheMs){cache.delete(key);return null;}
    return entry.value;
  }
  function ask(target,key) {
    const request=Promise.resolve().then(()=>call('authorize',{session_id:target.id,session:target.session})).then(value=>{
      if(pending.get(key)===request){pending.delete(key);remember(key,value);}
      return value;
    },failure=>{
      if(pending.get(key)===request)pending.delete(key);
      cache.delete(key);
      throw failure;
    });
    return request;
  }
  async function authorize(req,target) {
    checkOrigin(req);
    if(!(authCacheMs>0))return call('authorize',{session_id:target.id,session:target.session});
    const key=cacheKey(target),hit=fresh(key);
    if(hit)return hit;
    // Requests that arrive while a check for the same key is running wait for that one answer.
    let request=pending.get(key);
    if(!request){request=ask(target,key);pending.set(key,request);}
    return request;
  }
  // Re-check of an already open connection: never served from the cache, so a closed room is
  // noticed. A failure also drops the cache entry so the next new request is refused at once.
  async function recheck(req,target) {
    checkOrigin(req);
    const key=cacheKey(target);
    try {
      const value=await call('authorize',{session_id:target.id,session:target.session});
      remember(key,value);
      return value;
    }catch(e){forget(key);throw e;}
  }
  function headers(req,ctx,target,ws=false) {
    const result={};for(const [key,value]of Object.entries(req.headers))if(ALLOWED.has(key))result[key]=value;
    result.host=target.host;result.origin=target.origin;
    result['x-serverless-authorization']='Bearer '+ctx.id_token;
    result['x-thinkgrow-context']=Buffer.from(JSON.stringify(ctx.context)).toString('base64url');
    if(ws)for(const key of ['sec-websocket-key','sec-websocket-version','sec-websocket-protocol'])if(req.headers[key])result[key]=req.headers[key];
    return result;
  }
  function responseHeaders(response,target,runtimeOrigin,ctx) {
    const result={};for(const key of ['content-type','etag','last-modified','content-range','accept-ranges'])if(response.headers[key])result[key]=response.headers[key];
    Object.assign(result,{'Cache-Control':'no-store','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff',
      'Content-Security-Policy':"sandbox "+sandboxTokens(ctx&&ctx.ui)+"; default-src "+origin+" data: blob:; script-src "+origin+" 'unsafe-inline' blob:; style-src "+origin+" 'unsafe-inline'; connect-src "+origin+" "+origin.replace(/^http/,'ws')+"; base-uri 'none'; frame-ancestors "+origin+"; form-action "+origin,
      'Access-Control-Allow-Origin':'null','Access-Control-Allow-Credentials':'true','Vary':'Origin'});
    if(response.headers.location) {
      const location=new URL(response.headers.location,runtimeOrigin+target.path);
      if(location.origin!==runtimeOrigin) throw Error('External game redirect refused');
      result.Location=target.prefix+location.pathname+location.search;
    }
    return result;
  }
  // GAME-S2: <prefix>/__thinkgrow_library is answered here and never sent to the game server.
  // Authorization comes first, as for every request. A game without content sharing (and every
  // other spelling of the path) gets the same 404 as /__thinkgrow/, so a game cannot tell
  // whether the feature exists. The app checks the session again for each request.
  async function handleLibrary(req,res,target) {
    let ctx;
    try {
      ctx=await authorize(req,target);
      upstream(ctx);
    } catch(e) {
      const status=e.status||403;
      return library.sendError(res,status,e.code||'ACCESS_DENIED',e.status?e.message:'게임 입장 경로를 확인해 주세요.');
    }
    if(!sharingKinds(ctx).length||target.path!==library.LIBRARY_PATH)return notFound(res);
    if(req.method!=='POST')return library.sendError(res,405,'METHOD_NOT_ALLOWED','게임 자료 나눔은 POST 요청만 받습니다.');
    const request=await library.readRequest(req,res);
    if(!request)return true;
    let result;
    try {
      result=await call('library',{session_id:target.id,session:target.session,op:request.op,args:request.args});
    } catch(e) {
      // The app's status, code and Korean message go to the game as they are.
      if(e.status)return library.sendError(res,e.status,e.code||'HTTP_'+e.status,e.message);
      return library.sendError(res,503,'GAME_CONTENT_SHARE_UNAVAILABLE','게임 자료 나눔을 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.');
    }
    return library.sendJson(res,200,result);
  }
  async function handle(req,res) {
    if(req.url.split('?')[0]==='/server-game-launch') {
      try {
        if(req.method!=='POST')return error(res,405,'게임 화면에서 입장해 주세요.');
        if(req.headers.origin!==hostingOrigin)return error(res,403,'허용되지 않은 접속 주소입니다.');
        let raw='',size=0;for await(const chunk of req){size+=chunk.length;if(size>16384)return error(res,413,'요청이 너무 큽니다.');raw+=chunk;}
        const result=await call('exchange',{ticket:new URLSearchParams(raw).get('ticket')});
        if(!/^[a-f0-9]{32}$/.test(result.session_id)||!/^[A-Za-z0-9_-]{32,100}$/.test(result.session))throw Error('Invalid gateway session');
        // Revocable game-only capability; never log this path or forward it upstream.
        const prefix=PREFIX+result.session_id+'/'+result.session,entry=result.entry||'/';
        if(!entry.startsWith('/')||entry.startsWith('//')||/[\\\r\n]/.test(entry))throw Error('Invalid game entry');
        route(prefix+entry);
        // GAME-V5: with asset packs the page also carries one nonce script that fetches them for
        // the game, and the CSP gains that nonce and the approved bucket paths. Without packs the
        // page and its CSP are exactly as before.
        const packs=approvedPacks(result.asset_packs,allowLocalUpstream);
        const assets=packs.length?launchAssets(packs):{script:'',csp:''};
        res.writeHead(200,{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store','Referrer-Policy':'no-referrer',
          'Content-Security-Policy':"default-src 'none'; frame-src 'self'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'"+assets.csp});
        const teacher=result.role==='teacher';
        const host=hostingOrigin.replace(/\/$/,'');
        const back=teacher?host+'/cloud-games.html'+(result.class_id?'?class_id='+encodeURIComponent(result.class_id):''):host+'/학생용_프로그램/essay.html';
        const label=teacher?'← 게임 관제실':'← 학생 배움터';
        res.end('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>게임 활동</title>'+
          '<a href="'+escape(back)+'" rel="noreferrer" style="display:inline-block;margin:12px;padding:10px 14px;border-radius:10px;background:#172033;color:#fff;font:600 14px system-ui,sans-serif;text-decoration:none">'+escape(label)+'</a>'+
          assets.script+'<iframe title="게임 활동" referrerpolicy="no-referrer" sandbox="'+sandboxTokens(result.ui)+'"'+frameAllow(result.ui)+' style="display:block;width:100%;height:92vh;border:0" src="'+escape(prefix+entry)+'"></iframe>');
      }catch(e){error(res,e.status||503,e.status?e.message:'게임 입장을 준비하지 못했습니다. 다시 입장해 주세요.');}
      return true;
    }
    if(!req.url.startsWith(PREFIX))return false;
    try {
      const target=route(req.url);
      // Browsers never attach cookies to CORS preflight. This response carries no game data.
      if(req.method==='OPTIONS'){
        if(!['null',origin].includes(req.headers.origin))return error(res,403,'허용되지 않은 접속입니다.');
        res.writeHead(204,{'Access-Control-Allow-Origin':'null','Access-Control-Allow-Credentials':'true',
          'Access-Control-Allow-Methods':'GET, HEAD, POST, PUT, PATCH, DELETE','Access-Control-Allow-Headers':'Content-Type, Range','Vary':'Origin'});res.end();return true;
      }
      if(isLibraryPath(target.path))return await handleLibrary(req,res,target);
      const ctx=await authorize(req,target),destination=upstream(ctx);
      // Checked after authorization, so an unauthorized or switched-off request answers exactly as before.
      if(isPrivatePath(target.path))return notFound(res);
      if(!['GET','HEAD','POST','PUT','PATCH','DELETE','OPTIONS'].includes(req.method))return error(res,405,'지원하지 않는 요청입니다.');
      if(Number(req.headers['content-length']||0)>MAX_BODY)return error(res,413,'요청이 너무 큽니다.');
      if(target.path.split('?')[0]==='/__thinkgrow_gateway.js'){
        res.writeHead(200,{'Content-Type':'application/javascript','Cache-Control':'no-store','Access-Control-Allow-Origin':'null','Access-Control-Allow-Credentials':'true'});
        res.end(shim(target.prefix,ctx.context,approvedPacks(ctx.asset_packs,allowLocalUpstream),sharingKinds(ctx)));return true;
      }
      const transport=destination.protocol==='https:'?https:http;
      let restoreNeeded=false;
      // A finished write request schedules one coalesced save (GET, HEAD and OPTIONS never do).
      if(ctx.state&&!['GET','HEAD','OPTIONS'].includes(req.method))res.on('close',()=>{if(!restoreNeeded)stateSync.wrote(ctx);});
      const proxy=transport.request(destination,{method:req.method,path:target.path,headers:headers(req,ctx,destination),timeout:PROXY_IDLE_MS},r=>{
        try {
          const h=responseHeaders(r,target,destination.origin,ctx),type=String(r.headers['content-type']||'');
          // The game is waiting for its saved state: start the restore, let the page retry. The game's
          // x-thinkgrow-state header is never copied (responseHeaders keeps a fixed list).
          if(ctx.state&&isStateRequired(r)){restoreNeeded=true;h['Retry-After']='1';stateSync.required(ctx);}
          if(r.headers['content-encoding']&&r.headers['content-encoding']!=='identity')throw Error('Unexpected encoding');
          if(/text\/html|text\/css|javascript/.test(type)) {
            const chunks=[];let size=0;r.on('data',chunk=>{size+=chunk.length;if(size>4*1024*1024)r.destroy(Error('Runtime page too large'));else chunks.push(chunk);});
            r.on('end',()=>{
              let value=Buffer.concat(chunks).toString('utf8');
              if(type.includes('text/html')) {
                value=value.replace(/((?:src|href|action)=["'])\/(?!\/)/gi,'$1'+target.prefix+'/');
                value=value.replace(/<script\b([^>]*\bsrc=[^>]*)>/gi,(match,attrs)=>/\bcrossorigin\s*=/i.test(attrs)?match:'<script crossorigin="anonymous"'+attrs+'>');
                const boot='<script>'+shim(target.prefix,ctx.context,approvedPacks(ctx.asset_packs,allowLocalUpstream),sharingKinds(ctx))+'</script>';
                value=/<head(?:\s[^>]*)?>/i.test(value)?value.replace(/<head(?:\s[^>]*)?>/i,m=>m+boot):boot+value;
              }else if(type.includes('text/css'))value=value.replace(/url\((['"]?)\/(?!\/)/g,'url($1'+target.prefix+'/').replace(/(@import\s*['"])\/(?!\/)/g,'$1'+target.prefix+'/');
              else value=value.replace(/((?:from\s*|import\s*)['"])\/(?!\/)/g,'$1'+target.prefix+'/').replace(/(\bimport\s*\(\s*['"])\/(?!\/)/g,'$1'+target.prefix+'/');
              res.writeHead(r.statusCode,h);res.end(value);
            });
          }else {let total=0;const stream=/^\s*text\/event-stream(?:[;\s]|$)/i.test(type);if(!stream)r.on('data',chunk=>{total+=chunk.length;if(total>maxPipedBytes)r.destroy(Error('Runtime response too large'));});res.writeHead(r.statusCode,h);if(stream)limitStreamAge(r,res);r.pipe(res);
            if(stream&&ctx.state&&!restoreNeeded){const done=stateSync.open(ctx);res.on('close',done);}}
          r.on('error',()=>error(res,502,'게임 응답을 받지 못했습니다.'));
          let checking=false;const timer=setInterval(async()=>{if(checking)return;checking=true;try{stateSync.refresh(await recheck(req,target));}catch{r.destroy();res.destroy();}finally{checking=false;}},5000);
          res.on('close',()=>{clearInterval(timer);r.destroy();});
        }catch{r.destroy();error(res,502,'게임 응답을 확인하지 못했습니다.');}
      });
      let sent=0;req.on('data',chunk=>{sent+=chunk.length;if(sent>MAX_BODY){proxy.destroy();error(res,413,'요청이 너무 큽니다.');}});
      proxy.on('timeout',()=>proxy.destroy());proxy.on('error',()=>error(res,502,'게임 서버에 연결하지 못했습니다.'));
      res.on('close',()=>proxy.destroy());req.pipe(proxy);
    }catch(e){error(res,e.status||403,e.status?e.message:'게임 입장 경로를 확인해 주세요.');}
    return true;
  }
  async function upgrade(req,socket,head) {
    try {
      const target=route(req.url),ctx=await authorize(req,target),destination=upstream(ctx);
      if(!target||!['null',origin].includes(req.headers.origin))throw Error('Forbidden');
      if(isPrivatePath(target.path)||isLibraryPath(target.path)){socket.end('HTTP/1.1 404 Not Found\r\nConnection: close\r\n\r\n');return;}
      const h=headers(req,ctx,destination,true);h.connection='Upgrade';h.upgrade='websocket';
      const proxy=(destination.protocol==='https:'?https:http).request(destination,{path:target.path,headers:h,timeout:10000});
      proxy.on('upgrade',(response,peer,upstreamHead)=>{
        activeSockets.add(socket);
        const result=['HTTP/1.1 101 Switching Protocols','Upgrade: websocket','Connection: Upgrade'];
        for(const key of ['sec-websocket-accept','sec-websocket-protocol'])if(response.headers[key])result.push(key+': '+response.headers[key]);
        socket.write(result.join('\r\n')+'\r\n\r\n');
        if(upstreamHead.length)socket.write(upstreamHead);if(head.length)peer.write(head);
        socket.pipe(peer).pipe(socket);
        const stateDone=ctx.state?stateSync.open(ctx):()=>{};
        let checking=false;const timer=setInterval(async()=>{if(checking)return;checking=true;try{stateSync.refresh(await recheck(req,target));}catch{socket.destroy();}finally{checking=false;}},5000);
        socket.on('close',()=>{activeSockets.delete(socket);clearInterval(timer);peer.destroy();stateDone();});socket.on('error',()=>peer.destroy());peer.on('error',()=>socket.destroy());peer.on('close',()=>socket.destroy());
      });
      proxy.on('response',r=>{if(ctx.state&&isStateRequired(r))stateSync.required(ctx);r.resume();socket.destroy();});proxy.on('error',()=>socket.destroy());proxy.on('timeout',()=>proxy.destroy());proxy.end();
    }catch{socket.end('HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n');}
  }
  return {handle,upgrade,matches:value=>value.startsWith(PREFIX),close:()=>{stateSync.close();cache.clear();pending.clear();for(const socket of activeSockets)socket.destroy();}};
}
module.exports={createServerGameGateway,route,isPrivatePath,isLibraryPath,sandboxTokens,frameAllow};
