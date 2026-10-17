'use strict';
const games=[['drawer-sort','서랍 정리'],['shape-clippers','도형 자르기'],['edu-road','배움길 교통 설계'],['colorful-lab','컬러풀 랩']];
const engines=[['alley8','8번 골목'],['donut','스마트 도넛 카운티'],['pico','에듀 파크'],['edu-runner-3d','에듀런 3D']];
const node=(tag,text)=>{const n=document.createElement(tag);if(text)n.textContent=text;return n;};
const note=text=>document.getElementById('notice').textContent=text;
async function call(path,body){const r=await fetch(path,body===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const d=await r.json();if(!r.ok)throw Error(d.error||'요청 실패');return d;}
const action=(label,fn)=>{const b=node('button',label);b.type='button';b.onclick=async()=>{if(b.disabled)return;b.disabled=true;try{await fn();}catch(e){note(e.message);}finally{b.disabled=false;}};return b;};
(async()=>{
 let user=null;try{user=await call('/api/essay/session');}catch{}
 const controls=document.getElementById('controls'),grid=document.getElementById('games');let classId='';
 if(user?.role==='teacher'){
  const select=node('select');select.setAttribute('aria-label','학급');const classes=await call('/api/essay/classes');
  for(const cls of classes){const op=node('option',cls.name);op.value=cls.id;select.append(op);}classId=classes[0]?.id||'';select.onchange=()=>{classId=select.value;draw();};controls.append(select);
 }
 async function draw(){grid.replaceChildren();for(const [id,title]of [...games,...engines]){
  const isEngine=engines.some(item=>item[0]===id);
  const box=node('section');box.className='card';box.append(node('h2',title));
  if(!isEngine){const link=node('a','혼자 게임 열기');link.href='/play/'+id+'/index.html';box.append(link);}
  else box.append(node('p','함께 하는 게임 · 학생은 선생님의 QR 또는 참여 링크로 입장해 주세요.'));
  if(user?.role==='teacher'&&classId){
   const room=node('div');box.append(room);
   function showRoom(data){
    const url=new URL(isEngine?'/game-entry.html':'/cloud-games.html',location.origin);url.searchParams.set('game',id);url.searchParams.set('class_id',classId);url.searchParams.set('room_code',data.room_code);
    room.replaceChildren(node('p','학급 방 코드: '+data.room_code));const a=node('a','학생 참여 링크');a.href=url.href;room.append(a);
    const qr=node('div');room.append(qr);new QRCode(qr,{text:url.href,width:160,height:160});
   }
   box.append(action('학급 방 열기 · QR/코드 만들기',async()=>{
    const data=await call('/api/games/'+id+'/start',{class_id:classId});
    showRoom(data);
   }),action('방 닫기',async()=>{await call('/api/games/'+id+'/stop',{class_id:classId});room.replaceChildren(node('p','방을 닫았습니다.'));}),
   action('학급 연결 해제',async()=>{await call('/api/games/'+id+'/release',{class_id:classId});room.replaceChildren();}));
   if(isEngine)box.append(action('교사용 게임 화면 열기',async()=>{
    const ticket=await call('/api/games/'+id+'/engine-ticket',{class_id:classId});
    const form=document.createElement('form');form.action=ticket.launch_url;form.method='POST';
    const input=document.createElement('input');input.type='hidden';input.name='token';input.value=ticket.token;form.append(input);document.body.append(form);form.submit();
   }));
   try{const state=await call('/api/games/'+id+'/state?class_id='+encodeURIComponent(classId));if(state.status==='running')showRoom(state);}catch{}
  }grid.append(box);
 }}
 await draw();const params=new URLSearchParams(location.search),game=params.get('game');
 if(game&&games.some(g=>g[0]===game)&&params.has('class_id')){
  if(user?.role==='student'){
   controls.append(action('안내받은 방에 참여',async()=>{await call('/api/games/'+game+'/join',{class_id:params.get('class_id'),room_code:params.get('room_code')});location.href='/play/'+game+'/index.html';}));
  }else note('학급 방에 참여하려면 학생 로그인 후 이 참여 링크를 다시 열어 주세요.');
 }
})().catch(e=>note(e.message));
