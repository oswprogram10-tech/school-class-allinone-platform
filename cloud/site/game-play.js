// Student game shell: runs a game in one full-page iframe, relays the SDK messages the game sends
// (progress, result) to the app API, and takes the game away as soon as the teacher closes the room.
// Only an explicit "closed" answer from the server ends the game; network errors, 5xx, 401 and 429 never do.
// Differs from the card: a 200 without a string status (e.g. a captive-portal page) keeps the game running.
//
// SDK bridge rules (plan R):
// - A message counts only when event.source is the game frame window. The sender origin is never used: a sandboxed
//   game has the opaque origin "null".
// - Replies go out with targetOrigin '*', so nothing secret (session, ticket, real name, student id) is in them.
import {createShellCore, isQuitExit, bridgeOffReply} from '/game-shell-core.mjs';

const KEY='thinkgrow.playTarget',POLL_MS=10000,SESSION_TIMEOUT_MS=8000;
const ID_RE=/^[A-Za-z0-9_-]{1,128}$/;
const ESSAY_PATH='/학생용_프로그램/essay.html';
const frame=document.getElementById('game-frame');
let target=null,timer=null,checking=false,ended=false;
let core=null,session=null,sessionDone=null,queue=Promise.resolve(),endCounter=0;

function readTarget(){
 let raw=null;
 try{raw=sessionStorage.getItem(KEY);}catch{return null;}
 if(!raw)return null;
 try{const value=JSON.parse(raw);return value&&typeof value==='object'?value:null;}catch{return null;}
}
function clearTarget(){try{sessionStorage.removeItem(KEY);}catch{}}

// Same-origin pathname under a game prefix; no query, hash, backslash or dot segments.
function safePath(path,gameId){
 if(typeof path!=='string'||!path.startsWith('/')||path.startsWith('//'))return false;
 if(/[?#\\]/.test(path))return false;
 let decoded;try{decoded=decodeURIComponent(path);}catch{return false;}
 if(/[?#\\]/.test(decoded))return false;
 if(decoded.split('/').some(part=>part==='..'||part==='.'))return false;
 let url;try{url=new URL(path,location.origin);}catch{return false;}
 if(url.origin!==location.origin||url.search||url.hash)return false;
 return path.startsWith('/games/')||path.startsWith('/play/')||path.startsWith('/api/games/'+gameId+'/content/g/');
}
function show(id){for(const name of ['play-ended','play-error'])document.getElementById(name).hidden=name!==id;}
function fail(message){
 frame.remove();document.getElementById('play-error-message').textContent=message;show('play-error');
}

// 'end' only for the explicit closed signals; everything else keeps the game running.
async function check(){
 let response;
 try{
  response=await fetch('/api/games/'+encodeURIComponent(target.game_id)+'/room-status?class_id='+encodeURIComponent(target.class_id),{cache:'no-store',credentials:'same-origin'});
 }catch{return null;}
 let body={};try{body=await response.json();}catch{}
 if(response.ok)return typeof body.status==='string'&&body.status!=='running'?{reason:'stopped'}:null;
 const code=body&&body.code;
 if(response.status===404&&code==='ROOM_NOT_FOUND')return {reason:'stopped'};
 if(response.status===403&&code==='ROOM_NOT_JOINED')return {reason:'stopped'};
 if(response.status===403&&code==='GAME_REVOKED')return {reason:'revoked'};
 if((response.status===400||response.status===403)&&code==='ROOM_STOPPED')return {reason:'stopped'};
 return null;
}
function sendToGame(message){
 try{if(frame.contentWindow)frame.contentWindow.postMessage(message,'*');}catch{}
}
function finish(reason){
 if(ended)return;
 ended=true;clearTimeout(timer);timer=null;
 if(reason==='stopped'||reason==='revoked'){
  // Tell the game before taking it away (no waiting).
  sendToGame({sdk:'thinkgrow',v:1,id:'shell-end-'+(++endCounter),type:'end',payload:{reason:reason==='revoked'?'revoked':'teacher'}});
 }
 if(core)core.markEnded();
 frame.remove();clearTarget();
 document.getElementById('play-ended-message').textContent=reason==='revoked'
  ?'검토 결과 이 게임의 사용이 중단되었습니다.':reason==='left'?'게임 화면을 벗어났습니다. 학생 배움터에서 다시 열어 주세요.':reason==='exit'?'게임을 마쳤습니다.':'선생님이 게임을 종료했습니다.';
 show('play-ended');
}
async function tick(){
 if(ended||checking)return;
 checking=true;
 let result=null;
 try{result=await check();}finally{checking=false;}
 if(ended)return;
 if(result){finish(result.reason);return;}
 schedule();
}
function schedule(){
 clearTimeout(timer);timer=null;
 if(ended||document.hidden)return;
 timer=setTimeout(tick,POLL_MS);
}
document.addEventListener('visibilitychange',()=>{
 if(ended)return;
 if(document.hidden){clearTimeout(timer);timer=null;return;}
 clearTimeout(timer);timer=null;
 tick();
});

// The injected "back to the learning space" link navigates the frame itself. Only that one exact path is lifted to the
// top window (no query); any other same-origin page the frame wandered to (untrusted game code) ends the game instead.
const EXIT_PATHS=new Set([ESSAY_PATH,encodeURI(ESSAY_PATH)]);
frame.addEventListener('load',()=>{
 if(ended)return;
 let loc;try{loc=frame.contentWindow.location;if(!loc||loc.origin!==location.origin)return;}catch{return;}
 const path=loc.pathname;
 if(path.startsWith('/games/')||path.startsWith('/play/')||path.startsWith('/api/games/'))return;
 if(EXIT_PATHS.has(path)){clearTarget();location.replace(ESSAY_PATH);return;}
 finish('left');
});

// ---- SDK bridge -------------------------------------------------------------------------------------------------
function apiUrl(action){return '/api/games/'+encodeURIComponent(target.game_id)+'/'+action;}
async function postJson(action,body){
 const response=await fetch(apiUrl(action),{method:'POST',credentials:'same-origin',cache:'no-store',
  headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 let data={};try{data=await response.json();}catch{}
 return {ok:response.ok,status:response.status,data:data&&typeof data==='object'?data:{}};
}
function loadSession(){
 const controller=new AbortController();
 const abort=setTimeout(()=>controller.abort(),SESSION_TIMEOUT_MS);
 return fetch(apiUrl('play-session')+'?class_id='+encodeURIComponent(target.class_id),{cache:'no-store',credentials:'same-origin',signal:controller.signal})
  .then(async response=>{
   if(!response.ok)return;
   const body=await response.json();
   if(!body||!Number.isInteger(body.sdk_major)||body.sdk_major<1||typeof body.run_id!=='string'||typeof body.alias!=='string')return;
   session=body;
   core=createShellCore({
    permissions:Array.isArray(body.permissions)?body.permissions:[],
    startInfo:{runId:body.run_id,alias:body.alias,lang:'ko',mode:'play',config:{},
     gameId:target.game_id,gameVersion:typeof body.game_version==='string'?body.game_version:undefined}
   });
  })
  .catch(()=>{})
  .finally(()=>clearTimeout(abort));
}
function errorCode(data){return data&&typeof data.code==='string'&&/^[A-Za-z0-9_.-]{1,40}$/.test(data.code)?data.code:null;}
function errorText(data,fallback){return data&&typeof data.error==='string'&&data.error?data.error.slice(0,200):fallback;}

async function relay(result){
 const request=result.request;
 if(result.type==='progress'){
  let saved=false;
  try{
   const answer=await postJson('sdk-progress',{class_id:target.class_id,run_id:session.run_id,value:result.payload.value,stage:result.payload.stage});
   saved=answer.ok;
  }catch{}
  if(!saved)core.resetProgress();
  return saved?core.replyOk(request,{}):core.replyFail(request,'SAVE_FAILED','진행도를 저장하지 못했습니다.');
 }
 // result
 const p=result.payload;
 const body={class_id:target.class_id,run_id:session.run_id,score:p.score,max_score:p.maxScore,duration_ms:p.durationMs};
 if(p.correct!==undefined)body.correct=p.correct;
 if(p.total!==undefined)body.total=p.total;
 try{
  const answer=await postJson('sdk-result',body);
  if(answer.ok)return core.replyOk(request,{saved:true});
  const code=errorCode(answer.data);
  if(answer.status>=500||answer.status===429||!code){core.resetResult();return core.replyFail(request,'SAVE_FAILED',errorText(answer.data,'결과를 저장하지 못했습니다.'));}
  return core.replyFail(request,code,errorText(answer.data,'결과를 저장하지 못했습니다.'));
 }catch{
  core.resetResult();
  return core.replyFail(request,'SAVE_FAILED','결과를 저장하지 못했습니다. 네트워크를 확인해 주세요.');
 }
}

async function handleMessage(data){
 if(ended)return;
 // The quit link of a game page works for every game, with or without the SDK bridge.
 if(isQuitExit(data)){ended=true;clearTimeout(timer);clearTarget();location.replace(ESSAY_PATH);return;}
 await sessionDone;
 if(ended)return;
 if(!core){const off=bridgeOffReply(data);if(off)sendToGame(off);return;}
 const result=core.receive(data);
 if(result.ignored)return;
 let reply=result.reply;
 if(result.accepted&&(result.type==='progress'||result.type==='result')){
  reply=await relay(result);
  if(ended)return;
 }
 if(reply)sendToGame(reply);
 if(result.accepted&&result.type==='exit')finish('exit');
}

window.addEventListener('message',event=>{
 // Only the game frame counts. The sender origin is "null" for a sandboxed game and is never checked.
 if(!frame.contentWindow||event.source!==frame.contentWindow)return;
 const data=event.data;
 queue=queue.then(()=>handleMessage(data)).catch(()=>{});
});

function start(){
 target=readTarget();
 if(!target||!ID_RE.test(String(target.game_id||''))||!ID_RE.test(String(target.class_id||''))||!safePath(target.path,target.game_id)){
  fail(target?'안전한 게임 주소가 아닙니다.':'게임 정보를 찾지 못했습니다. 학생 배움터에서 게임 QR을 다시 열어 주세요.');
  return;
 }
 try{history.replaceState(null,'','/game-play.html');}catch{}
 let src=target.path;
 if(target.game_id==='fraction_blitz'||target.game_id==='word_match')src+='?class_id='+encodeURIComponent(target.class_id);
 frame.title=typeof target.title==='string'&&target.title?target.title:'게임';
 frame.hidden=false;
 frame.src=src;
 sessionDone=loadSession();
 schedule();
}
start();
