'use strict';
(()=>{
 const params=new URLSearchParams(location.search),id=params.get('game'),classId=params.get('class_id');
 const titles={alley8:'8번 골목',donut:'스마트 도넛 카운티',pico:'에듀 파크','edu-runner-3d':'에듀런 3D'};
 const note=text=>document.getElementById('notice').textContent=text;
 const login=document.getElementById('login'),join=document.getElementById('join');
 async function api(path,data){const response=await fetch('/api/'+path,data===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});const value=await response.json();if(!response.ok)throw Error(value.error||'입장하지 못했습니다.');return value;}
 function show(user){if(user.role!=='student')throw Error('학생 계정으로 로그인한 뒤 참여해 주세요. 교사는 게임 관제실에서 교사용 화면을 열어 주세요.');login.hidden=true;join.hidden=false;note(user.name+' 학생, 방 코드를 확인하고 입장해 주세요.');}
 async function launch(){
  await api('games/'+id+'/join',{class_id:classId,room_code:join.elements.room_code.value.trim()});
  const ticket=await api('games/'+id+'/engine-ticket',{class_id:classId});
  const url=new URL(ticket.launch_url);if(url.protocol!=='https:'&&!(location.hostname==='127.0.0.1'&&url.hostname==='127.0.0.1'))throw Error('안전한 게임 실행 주소가 아닙니다.');
  const form=document.createElement('form');form.method='POST';form.action=url.href;
  const native=new URLSearchParams();for(const key of ['room','code','group','pin'])if(params.has(key))native.set(key,params.get(key));
  for(const [name,value]of Object.entries({token:ticket.token,native_query:native.toString()})){const input=document.createElement('input');input.type='hidden';input.name=name;input.value=value;form.append(input);}
  document.body.append(form);form.submit();
 }
 function submit(form,action){form.addEventListener('submit',async event=>{event.preventDefault();const button=form.querySelector('button');button.disabled=true;try{await action();}catch(error){note(error.message);}finally{button.disabled=false;}});}
 submit(login,async()=>{await api('essay/login',{login:login.elements.login.value,password:login.elements.password.value});login.elements.password.value='';show(await api('essay/session'));});
 submit(join,launch);
 (async()=>{
  if(!titles[id]||!classId||!/^[A-Za-z0-9_-]{1,128}$/.test(classId))throw Error('올바른 학급 게임 참여 링크가 아닙니다. 선생님에게 새 링크를 요청해 주세요.');
  document.getElementById('game-title').textContent=titles[id];join.elements.room_code.value=params.get('room_code')||'';
  try{const user=await api('essay/session');show(user);}catch(error){note(error.message);login.hidden=false;}
 })().catch(error=>note(error.message));
})();
