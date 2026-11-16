'use strict';
// Student game shell: runs a static game in one full-page iframe and takes it away
// as soon as the teacher closes the room. Only an explicit "closed" answer from the
// server ends the game; network errors, 5xx, 401 and 429 never do.
// Differs from the card: a 200 without a string status (e.g. a captive-portal page) keeps the game running.
(()=>{
 const KEY='thinkgrow.playTarget',POLL_MS=10000;
 const ID_RE=/^[A-Za-z0-9_-]{1,128}$/;
 const frame=document.getElementById('game-frame');
 let target=null,timer=null,checking=false,ended=false;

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
 function finish(reason){
  if(ended)return;
  ended=true;clearTimeout(timer);timer=null;
  frame.remove();clearTarget();
  document.getElementById('play-ended-message').textContent=reason==='revoked'
   ?'검토 결과 이 게임의 사용이 중단되었습니다.':reason==='left'?'게임 화면을 벗어났습니다. 학생 배움터에서 다시 열어 주세요.':'선생님이 게임을 종료했습니다.';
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
 const EXIT_PATHS=new Set(['/학생용_프로그램/essay.html',encodeURI('/학생용_프로그램/essay.html')]);
 frame.addEventListener('load',()=>{
  if(ended)return;
  let loc;try{loc=frame.contentWindow.location;if(!loc||loc.origin!==location.origin)return;}catch{return;}
  const path=loc.pathname;
  if(path.startsWith('/games/')||path.startsWith('/play/')||path.startsWith('/api/games/'))return;
  if(EXIT_PATHS.has(path)){clearTarget();location.replace('/학생용_프로그램/essay.html');return;}
  finish('left');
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
  schedule();
 }
 start();
})();
