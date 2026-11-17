'use strict';
(()=>{
 const searchParams=new URLSearchParams(location.search);
 const hashParams=new URLSearchParams(location.hash.startsWith('#')?location.hash.slice(1):location.hash);
 const getParam=k=>searchParams.get(k)||hashParams.get(k);
 let id=getParam('game')||getParam('game_id'),classId=getParam('class_id'),roomCode=getParam('room_code');
 const activityId=getParam('activity_id');
 let groupName=getParam('group');
 history.replaceState(null,'',location.pathname+location.search);
 const engines=new Set(['alley8','donut','pico','edu-runner-3d','eduworld-3d']);
 const note=text=>document.getElementById('notice').textContent=text;
 const loginHelp=document.getElementById('qr-help'),join=document.getElementById('join');
 async function api(path,data){const response=await fetch('/api/'+path,data===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});let value;try{value=await response.json();}catch{value={};}if(!response.ok)throw Error(value.error||'입장하지 못했습니다.');return value;}
 function localModulePath(entry){
  if(typeof entry?.path!=='string'||!entry.path.startsWith('/')||entry.path.includes('?')||entry.path.includes('#'))throw Error('서버에서 안전한 게임 입장 주소를 확인하지 못했습니다. 선생님에게 알려 주세요.');
  const target=new URL(entry.path,location.origin);
  if(target.origin!==location.origin)throw Error('안전하지 않은 게임 입장 주소입니다.');
  return target.pathname;
 }
 let selected=null;
 async function launch(){
  const code=join.elements.room_code.value.trim();
  if(!/^[0-9]{4}$/.test(code))throw Error('4자리 숫자 방 코드를 입력해 주세요.');
  await api('games/'+encodeURIComponent(id)+'/join',{class_id:classId,room_code:code});
  if(selected?.content_mode){
   const target=new URL('/game-content-student.html',location.origin);
   target.searchParams.set('game_id',id);target.searchParams.set('class_id',classId);
   location.replace(target.pathname+target.search);return;
  }
  if(engines.has(id)){
   const ticket=await api('games/'+encodeURIComponent(id)+'/engine-ticket',{class_id:classId});
   const url=new URL(ticket.launch_url);if(url.protocol!=='https:'&&!(location.hostname==='127.0.0.1'&&url.hostname==='127.0.0.1'))throw Error('안전한 게임 실행 주소가 아닙니다.');
   const native=new URLSearchParams();for(const key of ['room','code','group','pin']){const val=getParam(key);if(val)native.set(key,val);}
   if(groupName)native.set('group',groupName);
   native.set('code',code);
   native.set('room',code);
   const form=document.createElement('form');form.method='POST';form.action=url.href;
   for(const [name,value]of Object.entries({token:ticket.token,native_query:native.toString()})){const input=document.createElement('input');input.type='hidden';input.name=name;input.value=value;form.append(input);}
   document.body.append(form);form.submit();return;
  }
  if(selected?.runtime_type==='server'){
   const ticketRes=await api('games/server-sessions/ticket',{game_id:id,class_id:classId,room_code:code,version:selected.version});
   if(!ticketRes?.ticket)throw Error('게임 입장 티켓을 발급받지 못했습니다.');
   try{sessionStorage.setItem('thinkgrow.serverGameTicket',JSON.stringify({ticket:ticketRes.ticket,game_id:id,class_id:classId}));}
   catch(error){throw Error('브라우저 저장소를 사용할 수 없어 게임 입장 티켓을 전달하지 못했습니다.');}
   location.replace('/game-server-entry.html');
   return;
  }
  if(typeof selected?.path==='string'&&selected.path.startsWith('/api/games/')){
   // Uploaded static game: files need a short-lived path grant (sandboxed pages cannot send cookies).
   const grant=await api('games/'+encodeURIComponent(id)+'/content-grant',{class_id:classId});
   openGame(localModulePath(grant));
   return;
  }
  openGame(localModulePath(selected));
 }
 // Static games run inside the student shell, which watches the room and removes the game when the teacher closes it.
 // The path (it may hold an admission token) goes through sessionStorage, never the address bar.
 function openGame(path){
  const shellable=path.startsWith('/games/')||path.startsWith('/play/')||path.startsWith('/api/games/');
  if(shellable){
   try{
    sessionStorage.setItem('thinkgrow.playTarget',JSON.stringify({game_id:id,class_id:classId,path,title:selected?.title||''}));
    location.replace('/game-play.html');return;
   }catch{}
  }
  const target=new URL(path,location.origin);
  if((id==='fraction_blitz'||id==='word_match')&&path.startsWith('/games/'))target.searchParams.set('class_id',classId);
  location.replace(target.pathname+target.search);
 }
 join.addEventListener('submit',event=>{event.preventDefault();const button=join.querySelector('button');button.disabled=true;launch().catch(error=>note(error.message)).finally(()=>{button.disabled=false;});});
 (async()=>{
  if(activityId){
   const q=new URLSearchParams({activity_id:activityId});
   if(id)q.set('game_id',id);
   const verified=await api('inquiry/game-launch?'+q.toString());
   id=verified.game_id||id;
   classId=verified.class_id||classId;
   roomCode=verified.room_code||roomCode;
   groupName=verified.group_name||groupName;
  }
  if(!/^[A-Za-z0-9_-]{1,128}$/.test(id||'')||!classId||!/^[A-Za-z0-9_-]{1,128}$/.test(classId))throw Error('올바른 게임 입장 QR이 아닙니다. 선생님에게 새 QR을 요청해 주세요.');
  if(!roomCode&&!activityId)throw Error('올바른 게임 입장 QR이 아닙니다. 선생님에게 새 QR을 요청해 주세요.');
  if(roomCode){
   if(!/^[0-9]{4}$/.test(roomCode))throw Error('올바른 게임 입장 QR이 아닙니다. 선생님에게 새 QR을 요청해 주세요.');
   join.elements.room_code.value=roomCode;
  }
  let user;try{user=await api('essay/session');}catch{}
  if(user?.role!=='student'){note(user?.role==='teacher'?'교사는 게임 관제실에서 게임을 열어 주세요.':'학생용 프로그램에서 학생 ID와 숫자 접속 코드로 로그인한 뒤 게임 QR을 다시 열어 주세요.');loginHelp.hidden=false;return;}
  const data=await api('games/participation');
  selected=(data.games||[]).find(game=>game.id===id&&game.class_id===classId);
  if(!selected){note('이 학급에서 현재 참여할 수 있는 게임이 아닙니다. 선생님에게 새 QR을 요청해 주세요.');return;}
  document.getElementById('game-title').textContent=selected.title||'선생님이 안내한 게임';
  join.hidden=false;
  const welcomeMsg=groupName?`${user.name} 학생 [${groupName} 모둠], 안내받은 게임 방으로 입장할 수 있어요.`:`${user.name} 학생, 안내받은 게임 방으로 입장할 수 있어요.`;
  note(welcomeMsg);
 })().catch(error=>note(error.message));
})();
