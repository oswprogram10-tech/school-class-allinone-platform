'use strict';
(()=>{
 const $=id=>document.getElementById(id),params=new URLSearchParams(location.search),gameId=params.get('game_id')||'',classId=params.get('class_id')||'';
 let closed=false;const note=value=>{if(!closed)$('notice').textContent=value;};let state=null,pendingRequestId=null,helpWidget=null;
 // One question game with two modes; the server says which mode this room runs.
 const isGoal=()=>(state&&state.mode)==='class_goal';
 async function api(path,body){const options=body===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)};const response=await fetch(path,options);let value={};try{value=await response.json();}catch{}if(!response.ok){const error=Error(value.error||'요청을 완료하지 못했습니다.');error.status=response.status;error.code=value.code;throw error;}return value;}
 function node(tag,text){const element=document.createElement(tag);if(text!==undefined)element.textContent=text;return element;}
 function formControl(labelText,control){const label=node('label',labelText);label.append(control);return label;}
 function renderAnswer(question){const host=$('answer');host.replaceChildren();const config=question.question_config||{};let collect;
  if(question.question_type==='true_false'){
   const select=node('select');select.append(new Option('선택해 주세요',''),new Option('참','true'),new Option('거짓','false'));host.append(formControl('답',select));collect=()=>({selected:select.value==='true'?true:select.value==='false'?false:null});
  }else if(question.question_type==='multiple_choice'){
   const select=node('select');select.append(new Option('보기 선택',''));for(const option of config.options||[])select.append(new Option(option.text,option.id));host.append(formControl('답',select));collect=()=>({selected_option_id:select.value});
  }else if(question.question_type==='matching'){
   const controls=[];for(const left of config.left_items||[]){const select=node('select');select.append(new Option('짝 선택',''));for(const right of config.right_items||[])select.append(new Option(right.text,right.id));host.append(formControl(left.text,select));controls.push({left,select});}collect=()=>({pairs:controls.filter(row=>row.select.value).map(row=>({left_id:row.left.id,right_id:row.select.value}))});
  }else if(question.question_type==='ordering'){
   const list=node('ol'),items=[...(config.items||[])];const draw=()=>{list.replaceChildren();items.forEach((item,index)=>{const row=node('li',item.text+' ');for(const [label,delta] of [['위로',-1],['아래로',1]]){const button=node('button',label);button.type='button';button.disabled=index+delta<0||index+delta>=items.length;button.onclick=()=>{[items[index],items[index+delta]]=[items[index+delta],items[index]];draw();};row.append(button);}list.append(row);});};draw();host.append(list);collect=()=>({ordered_ids:items.map(item=>item.id)});
  }else if(question.question_type==='short_answer'){
   const input=node('input');input.maxLength=2000;host.append(formControl('답',input));collect=()=>({text:input.value});
  }else if(question.question_type==='fill_in_blank'){
   const controls=[];for(const blank of config.blanks||[]){const input=node('input');input.maxLength=500;host.append(formControl('빈칸 답',input));controls.push({id:blank.id,input});}collect=()=>({blanks:Object.fromEntries(controls.map(row=>[row.id,row.input.value]))});
  }else{throw Error('이 게임에서 지원하지 않는 문항 유형입니다.');}
  return collect;
 }
 async function load(){if(!/^[A-Za-z0-9_-]{1,128}$/.test(gameId)||!/^[A-Za-z0-9_-]{1,128}$/.test(classId))throw Error('올바른 입장 정보가 아닙니다. 선생님에게 QR을 다시 요청해 주세요.');const user=await api('/api/essay/session');if(user.role!=='student')throw Error('학생용 프로그램에서 학생 ID와 숫자 접속 코드로 로그인한 뒤 게임 QR을 열어 주세요.');state=await api(`/api/games/content-run?game_id=${encodeURIComponent(gameId)}&class_id=${encodeURIComponent(classId)}`);$('game-title').textContent='공통 문항 퀴즈 · '+(isGoal()?'학급 공동 목표':'개인전');render();mountHelp();}
 function mountHelp(){const host=$('studentHelp');if(!host||helpWidget||!window.StudentHelpRequestWidget)return;host.hidden=false;helpWidget=window.StudentHelpRequestWidget.create({host,contextType:'game',contextId:gameId,classId,title:'선생님 도움 요청'});setInterval(()=>helpWidget?.refresh?.(),20000);}
 function render(){if(closed)return;const q=state.question;if(!q){$('game').hidden=true;$('finished').hidden=false;$('finish-message').textContent=state.message||'문항 풀이가 끝났습니다. 이 기록은 공식 성적이 아닙니다.';return;}$('finished').hidden=true;$('game').hidden=false;$('question-title').textContent=q.title||'문항 '+state.question_index;$('question-body').textContent=q.body||'';$('progress').textContent=isGoal()?`학급 공동 목표: ${state.class_progress||0}/${state.goal_target||0} · 내 풀이: ${state.student_solved}/${state.question_count}`:`문항 ${state.question_index}/${state.question_count} · 내 점수 ${state.student_score}`;if(q.hint)$('progress').append(document.createTextNode(' · 힌트: '+q.hint));$('submit').onclick=submit;state.collect=renderAnswer(q);}
 async function submit(){const button=$('submit');if(button.disabled)return;button.disabled=true;try{if(!pendingRequestId)pendingRequestId=crypto.randomUUID?crypto.randomUUID():`${Date.now()}_${Math.random().toString(36).slice(2)}`;const result=await api('/api/games/content-answer',{game_id:gameId,class_id:classId,problem_id:state.question.id,request_id:pendingRequestId,answer:state.collect()});pendingRequestId=null;note(result.message||'답안을 확인했습니다.');if(isGoal()&&result.class_progress!==undefined)$('progress').textContent=`학급 공동 목표: ${result.class_progress}/${result.goal_target}`;state=await api(`/api/games/content-run?game_id=${encodeURIComponent(gameId)}&class_id=${encodeURIComponent(classId)}`);render();}catch(error){if(error.status)pendingRequestId=null;note(error.message);}finally{button.disabled=closed;}}
 // Teacher closed the room: stop the question screen within about 10 seconds. Network errors, 5xx, 401 and 429 never end it;
 // a finished class goal ("completed") keeps its own finish screen.
 const POLL_MS=10000;let pollTimer=null,polling=false;
 async function roomEnded(){
  let response;try{response=await fetch('/api/games/'+encodeURIComponent(gameId)+'/room-status?class_id='+encodeURIComponent(classId),{cache:'no-store',credentials:'same-origin'});}catch{return false;}
  let body={};try{body=await response.json();}catch{}
  if(response.ok)return body.status==='stopped';
  const code=body&&body.code;
  return (response.status===404&&code==='ROOM_NOT_FOUND')||(response.status===403&&(code==='ROOM_NOT_JOINED'||code==='GAME_REVOKED'||code==='ROOM_STOPPED'))||(response.status===400&&code==='ROOM_STOPPED');
 }
 function schedulePoll(){clearTimeout(pollTimer);pollTimer=null;if(closed||document.hidden)return;pollTimer=setTimeout(pollRoom,POLL_MS);}
 async function pollRoom(){
  if(closed||polling)return;polling=true;let ended=false;
  try{ended=await roomEnded();}finally{polling=false;}
  if(ended){closed=true;clearTimeout(pollTimer);$('game').hidden=true;$('submit').disabled=true;$('notice').textContent='선생님이 게임을 종료했습니다. 이미 제출한 답은 저장되어 있습니다.';return;}
  schedulePoll();
 }
 if(gameId&&classId){
  document.addEventListener('visibilitychange',()=>{if(closed)return;clearTimeout(pollTimer);pollTimer=null;if(!document.hidden)pollRoom();});
  schedulePoll();
 }
 load().catch(error=>note(error.message));
})();
