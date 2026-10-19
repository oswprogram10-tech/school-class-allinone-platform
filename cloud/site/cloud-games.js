'use strict';
const engines=new Set(['alley8','donut','pico','edu-runner-3d']);
const node=(tag,text)=>{const n=document.createElement(tag);if(text)n.textContent=text;return n;};
const note=text=>document.getElementById('notice').textContent=text;
async function call(path,body){const r=await fetch(path,body===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});let d;try{d=await r.json();}catch{d={};}if(!r.ok)throw Error(d.error||'요청을 완료하지 못했습니다.');return d;}
function action(label,fn){const b=node('button',label);b.type='button';b.onclick=async()=>{if(b.disabled)return;b.disabled=true;try{await fn();}catch(e){note(e.message);}finally{b.disabled=false;}};return b;}
function roomUrl(gameId,classId,roomCode){const url=new URL('/game-entry.html',location.origin);url.hash=new URLSearchParams({game:gameId,class_id:classId,room_code:roomCode}).toString();return url;}

(async()=>{
 let user=null;try{user=await call('/api/essay/session');}catch{}
 const dashboard=document.getElementById('dashboard'),controls=document.getElementById('controls'),grid=document.getElementById('games'),catalogGrid=document.getElementById('catalog'),installedGrid=document.getElementById('installed');
 if(user?.role!=='teacher'){note('온라인 게임 관제실은 교사 전용입니다. 교사 계정으로 로그인한 뒤 다시 열어 주세요.');return;}
 dashboard.hidden=false;grid.hidden=false;
 let classes=[],catalog=[],status={games:[]},classId='';
 try{classes=await call('/api/essay/classes');}catch(e){note(e.message);}
 const select=node('select');select.setAttribute('aria-label','학급');select.append(new Option(classes.length?'학급 선택':'먼저 학급을 만들어 주세요',''));
 for(const cls of classes){const op=node('option',cls.name);op.value=cls.id;select.append(op);}classId=classes[0]?.id||'';select.value=classId;controls.append(select);
 select.onchange=async()=>{classId=select.value;await refreshStatus();};
 async function refreshStatus(){try{status=await call('/api/games/status'+(classId?'?class_id='+encodeURIComponent(classId):''));}catch(e){note(e.message);status={games:[]};}render();}
 function showRoom(target,game,data){
  target.replaceChildren();
  if(!data?.room_code)return;
  const url=roomUrl(game.id,classId,data.room_code);target.append(node('p','학급 방 코드: '+data.room_code));
  const link=node('a','학생 참여 링크');link.href=url.href;target.append(link);
  const qr=node('div');qr.className='game-join-qr';target.append(qr);
  if(typeof QRCode==='function')new QRCode(qr,{text:url.href,width:160,height:160});
  else target.append(node('p','QR 표시 기능을 불러오지 못했습니다. 참여 링크를 사용해 주세요.'));
 }
 function renderGames(){
  grid.replaceChildren();
  for(const game of status.games||[]){
   if(!game.is_builtin&&game.module_status!=='installed')continue;
   const box=node('section');box.className='card';box.append(node('h2',game.title||game.id));
   box.append(node('p',game.is_builtin?'기본 제공 게임':'내 설치 게임 · 버전 '+(game.version||'정보 없음')));
   if(game.runtime_type==='bundled-engine')box.append(node('p','함께 하는 게임 · 학생은 개인 입장 후 이 학급 QR로 참여합니다.'));
   else if(game.is_builtin&&String(game.studentPath||'').startsWith('/')){const link=node('a','게임 미리 열기');link.href=game.studentPath;box.append(link);}
   const room=node('div');box.append(room);if(game.running&&game.room_code)showRoom(room,game,{room_code:game.room_code});
   if(game.content_mode){
    box.append(node('p','교사가 만든 불변 문항 세트를 기존 서버 채점으로 풉니다. 서술형은 자동 채점에서 제외되며 공식 성적에 반영되지 않습니다.'));
    const manage=node('a','문항 세트 만들기 / 모드 시작');manage.href='/game-content-teacher.html'+(classId?'?class_id='+encodeURIComponent(classId):'');box.append(manage);
    if(classId&&game.running)box.append(action('방 닫기',async()=>{await call('/api/games/'+encodeURIComponent(game.id)+'/stop',{class_id:classId});await refreshStatus();note('문항 게임 방을 닫았습니다.');}));
    if(classId)box.append(action('학급 연결 해제',async()=>{await call('/api/games/'+encodeURIComponent(game.id)+'/release',{class_id:classId});await refreshStatus();note('학급 연결을 해제했습니다. 다음 시작에서 다른 학급을 선택할 수 있습니다.');}));
    grid.append(box);continue;
   }
   if(classId){
    box.append(action(game.running?'학급 방 다시 열기 · QR 새로 만들기':'학급 방 열기 · QR/코드 만들기',async()=>{await call('/api/games/'+encodeURIComponent(game.id)+'/start',{class_id:classId});await refreshStatus();note('학급 게임 방을 열었습니다. QR 또는 참여 링크를 학생에게 안내해 주세요.');}));
    box.append(action('방 닫기',async()=>{await call('/api/games/'+encodeURIComponent(game.id)+'/stop',{class_id:classId});await refreshStatus();note('게임 방을 닫았습니다.');}));
    box.append(action('학급 연결 해제',async()=>{await call('/api/games/'+encodeURIComponent(game.id)+'/release',{class_id:classId});await refreshStatus();note('학급 연결을 해제했습니다.');}));
    if(engines.has(game.id))box.append(action('교사용 게임 화면 열기',async()=>{
     const ticket=await call('/api/games/'+encodeURIComponent(game.id)+'/engine-ticket',{class_id:classId});const target=new URL(ticket.launch_url);
     if(target.protocol!=='https:'&&!(location.hostname==='127.0.0.1'&&target.hostname==='127.0.0.1'))throw Error('안전한 게임 실행 주소가 아닙니다.');
     const form=document.createElement('form');form.action=target.href;form.method='POST';const input=document.createElement('input');input.type='hidden';input.name='token';input.value=ticket.token;form.append(input);document.body.append(form);form.submit();
    }));
   }else box.append(node('p','QR 방을 만들려면 먼저 학급을 선택해 주세요.'));
   grid.append(box);
  }
 }
 function renderCatalog(){
  catalogGrid.replaceChildren();installedGrid.replaceChildren();
  const owned=new Map((status.games||[]).filter(g=>!g.is_builtin).map(g=>[g.id,g]));
  for(const game of (status.games||[]).filter(g=>!g.is_builtin)){
   const box=node('section');box.className='card';box.append(node('h3',game.title||game.id));box.append(node('p','상태: '+(game.module_status||'확인 필요')+(game.version?' · 버전 '+game.version:'')));
   if(game.module_status==='installed')box.append(node('p','내 계정에 설치된 게임입니다. 학급 방을 열어 학생에게 QR을 나눠 줄 수 있습니다.'));
   if(game.has_rollback&&game.previous_version){box.append(action('이전 버전으로 복원 · '+game.previous_version,async()=>{if(!window.confirm('이전 버전으로 복원할까요? 현재 버전은 복구할 수 있도록 보존됩니다.'))return;await call('/api/games/'+encodeURIComponent(game.id)+'/rollback',{target_version:game.previous_version});await refreshStatus();note('이전 버전으로 복원했습니다.');}));}
   installedGrid.append(box);
  }
  if(!installedGrid.childElementCount)installedGrid.append(node('p','아직 설치된 게임 모듈이 없습니다. 아래 승인된 카탈로그에서 추가할 수 있습니다.'));
  for(const item of catalog){
   const box=node('section');box.className='card';box.append(node('h3',item.name));
   box.append(node('p',[item.category,item.version?'버전 '+item.version:null,item.author].filter(Boolean).join(' · ')));
   box.append(node('p',item.description||''));
   const current=owned.get(item.id);if(current)box.append(node('p','내 계정 설치 상태: '+(current.module_status||'확인 필요')+(current.version?' · '+current.version:'')));
   const allowed=item.can_install===true&&item.requires_operator_approval!==true&&item.runtime_type==='static';
   if(current?.module_status==='installed')box.append(node('p','이미 설치되어 있습니다.'));
   else if(!allowed)box.append(node('p',item.requires_operator_approval?'운영자 확인 후 이용할 수 있습니다.':'현재 온라인에서 설치할 수 없는 항목입니다.'));
   else box.append(action(current?'카탈로그에서 다시 설치':'내 계정에 설치',async()=>{
    await call('/api/games/install',{catalog_id:item.id});await refreshStatus();note(item.name+' 설치를 완료했습니다.');
   }));
   catalogGrid.append(box);
  }
  if(!catalog.length)catalogGrid.append(node('p','승인된 게임 목록을 불러오지 못했습니다. 잠시 후 새로고침해 주세요.'));
 }
 function render(){renderGames();renderCatalog();}
 try{catalog=(await call('/api/games/catalog')).catalog||[];}catch(e){note(e.message);}
 await refreshStatus();
})().catch(e=>note(e.message));
