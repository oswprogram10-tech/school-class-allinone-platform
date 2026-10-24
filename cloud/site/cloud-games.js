'use strict';
const engines=new Set(['alley8','donut','pico','edu-runner-3d','eduworld-3d']);
const node=(tag,text)=>{const n=document.createElement(tag);if(text)n.textContent=text;return n;};
const note=text=>document.getElementById('notice').textContent=text;
async function call(path,body){const r=await fetch(path,body===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});let d;try{d=await r.json();}catch{d={};}if(!r.ok)throw Error(d.error||'요청을 완료하지 못했습니다.');return d;}
function action(label,fn){const b=node('button',label);b.type='button';b.onclick=async()=>{if(b.disabled)return;b.disabled=true;try{await fn();}catch(e){note(e.message);}finally{b.disabled=false;}};return b;}
function roomUrl(gameId,classId,roomCode){const url=new URL('/game-entry.html',location.origin);url.hash=new URLSearchParams({game:gameId,class_id:classId,room_code:roomCode}).toString();return url;}
function checkbox(id,text){const label=node('label');const input=node('input');input.type='checkbox';input.id=id;label.append(input,node('span',' '+text));return {label,input};}
function fmtBytes(value){const n=Number(value);if(!Number.isFinite(n)||n<0)return '정보 없음';if(n<1024)return n+' B';if(n<1024*1024)return (n/1024).toFixed(1)+' KB';return (n/1024/1024).toFixed(1)+' MB';}
function fmtDate(value){if(!value)return '';const date=new Date(value);return Number.isNaN(date.getTime())?String(value):date.toLocaleString('ko-KR');}
function signatureText(value){if(value==='verified')return '프로젝트 서명 검증됨';if(value==='not_present')return '서명 없는 정적 패키지(기존 정적 모듈 계약)';if(value==='unavailable')return '서명 검증 도구 사용 불가';return '서명 확인 필요';}
function sourceText(value){if(value==='approved_catalog')return '승인 카탈로그 실제 내용과 일치';if(value==='trusted_signature')return '현재 신뢰 목록의 프로젝트 서명 검증 통과';if(value==='approved_submission')return '서버 검토자가 승인한 교사 제출 패키지';if(value==='teacher_submission')return '교사 제출(검토 필요)';return '검증 출처 정보 없음(기존 게시물)';}
function statusText(value){if(value==='pending_review')return '검토 대기';if(value==='approved')return '승인됨';if(value==='rejected')return '거절됨';if(value==='revoked')return '승인 철회됨';return '상태 확인 필요';}
function fileToBase64(file){return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>{const value=String(reader.result||'');resolve(value.includes(',')?value.split(',',2)[1]:value);};reader.onerror=()=>reject(Error('ZIP 파일을 읽지 못했습니다.'));reader.readAsDataURL(file);});}

(async()=>{
 let user=null;try{user=await call('/api/essay/session');}catch{}
 const dashboard=document.getElementById('dashboard'),controls=document.getElementById('controls'),grid=document.getElementById('games'),catalogGrid=document.getElementById('catalog'),installedGrid=document.getElementById('installed');
 const usagePanel=document.getElementById('game-usage');
 const sharePublish=document.getElementById('share-publish'),sharedGrid=document.getElementById('shared-games'),shareDetailBox=document.getElementById('share-detail'),mySharesGrid=document.getElementById('my-shares'),searchBox=document.getElementById('share-search');
 const submissionForm=document.getElementById('submission-form'),mySubmissionsGrid=document.getElementById('my-submissions'),submissionDetailBox=document.getElementById('submission-detail'),reviewSection=document.getElementById('submission-review-section'),reviewGrid=document.getElementById('review-submissions');
 const reportSection=document.getElementById('share-report-review-section'),reportGrid=document.getElementById('share-report-review');
 if(user?.role!=='teacher'){note('온라인 게임 관제실은 교사 전용입니다. 교사 계정으로 로그인한 뒤 다시 열어 주세요.');return;}
 dashboard.hidden=false;grid.hidden=false;
 let classes=[],catalog=[],status={games:[]},classId='',shares=[],myShares=[],activeDetail=null,searchInput=null;
 let submissions=[],reviewSubmissions=[],shareReports=[],isReviewer=false,activeSubmission=null,submissionPreview=null,submissionFile=null;
 try{classes=await call('/api/essay/classes');}catch(e){note(e.message);}
 const select=node('select');select.setAttribute('aria-label','학급');select.append(new Option(classes.length?'학급 선택':'먼저 학급을 만들어 주세요',''));
 for(const cls of classes){const op=node('option',cls.name);op.value=cls.id;select.append(op);}classId=classes[0]?.id||'';select.value=classId;controls.append(select);
 select.onchange=async()=>{classId=select.value;await refreshStatus();};
 if(searchBox){searchInput=node('input');searchInput.type='search';searchInput.id='gameShareSearch';searchInput.placeholder='게임 자료실 검색: 제목·설명·버전';searchInput.setAttribute('aria-label','게임 자료실 검색');searchInput.oninput=()=>renderShareLists();searchBox.append(searchInput);}
 async function refreshUsage(){if(!usagePanel)return;try{const usage=await call('/api/games/usage');usagePanel.replaceChildren(node('h2','내 게임 저장·다운로드 한도'));usagePanel.append(node('p','게임 저장: '+fmtBytes(usage.storage_bytes)+' / '+fmtBytes(usage.storage_limit_bytes)));usagePanel.append(node('p','오늘(UTC) 다운로드: '+fmtBytes(usage.daily_download_bytes)+' / '+fmtBytes(usage.daily_download_limit_bytes)));if(usage.storage_estimated_for_legacy_installs)usagePanel.append(node('p','기존 설치 일부는 패키지 크기 기록이 없어 안전을 위해 최대 패키지 크기로 추정했습니다.'));}catch(e){usagePanel.replaceChildren(node('h2','내 게임 저장·다운로드 한도'),node('p',e.message));}}
 async function refreshStatus(){try{status=await call('/api/games/status'+(classId?'?class_id='+encodeURIComponent(classId):''));}catch(e){note(e.message);status={games:[]};}await refreshUsage();render();}
 async function refreshShares(){
  try{shares=(await call('/api/games/shares')).shares||[];}catch(e){note(e.message);shares=[];}
  try{myShares=(await call('/api/games/shares/mine')).shares||[];}catch(e){myShares=[];}
  renderShareLists();
 }
 async function refreshSubmissions(){
  try{
   const [staticRes, serverRes] = await Promise.all([
    call('/api/games/submissions').catch(()=>({submissions:[],reviewer:false})),
    call('/api/games/server-submissions').catch(()=>({submissions:[],reviewer:false}))
   ]);
   const staticSubs = staticRes.submissions || [];
   const serverSubs = serverRes.submissions || [];
   submissions = [...serverSubs, ...staticSubs];
   isReviewer = staticRes.reviewer === true || serverRes.reviewer === true;
   if(reviewSection)reviewSection.hidden=!isReviewer;
   if(reportSection)reportSection.hidden=!isReviewer;
   if(isReviewer){
    try{
     const [staticRev, serverRev] = await Promise.all([
      call('/api/games/submissions/review').catch(()=>({submissions:[]})),
      call('/api/games/server-submissions/review').catch(()=>({submissions:[]}))
     ]);
     reviewSubmissions = [...(serverRev.submissions||[]), ...(staticRev.submissions||[])];
    }catch(e){note(e.message);reviewSubmissions=[];}
    try{shareReports=(await call('/api/games/reports')).reports||[];}catch(e){note(e.message);shareReports=[];}
   }else {reviewSubmissions=[];shareReports=[];}
   renderSubmissions();renderReviewSubmissions();renderShareReports();
  }catch(e){note(e.message);submissions=[];reviewSubmissions=[];shareReports=[];if(reviewSection)reviewSection.hidden=true;if(reportSection)reportSection.hidden=true;renderSubmissions();renderReviewSubmissions();renderShareReports();}
 }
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
   box.append(node('p',game.is_builtin?'기본 제공 게임':'내 설치 게임 · 버전 '+(game.version||'정보 없음')+(game.shared?' · 공유 받은 게임':'')));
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
    if(game.id==='fraction_blitz'||game.id==='word_match'){
     const scores=node('div');scores.setAttribute('aria-live','polite');
     box.append(action('미니게임 점수 새로 보기',async()=>{
      const data=await call('/api/games/'+encodeURIComponent(game.id)+'/mini-scores?class_id='+encodeURIComponent(classId));
      scores.replaceChildren(node('p','학생 기기에서 보고한 활동 점수입니다. 서버 정답 검증이나 공식 평가 성적이 아닙니다.'));
      for(const item of data.scores||[])scores.append(node('p',item.name+' · '+item.score+'점 · '+item.attempt+'회차 · '+(item.status==='finished'?'완료':'진행 중')));
      if(!data.scores?.length)scores.append(node('p','현재 방에 저장된 점수가 없습니다.'));
     }),scores);
    }
    box.append(action(game.running?'학급 방 다시 열기 · QR 새로 만들기':'학급 방 열기 · QR/코드 만들기',async()=>{await call('/api/games/'+encodeURIComponent(game.id)+'/start',{class_id:classId});await refreshStatus();note('학급 게임 방을 열었습니다. QR 또는 참여 링크를 학생에게 안내해 주세요.');}));
    box.append(action('방 닫기',async()=>{await call('/api/games/'+encodeURIComponent(game.id)+'/stop',{class_id:classId});await refreshStatus();note('게임 방을 닫았습니다.');}));
    box.append(action('학급 연결 해제',async()=>{await call('/api/games/'+encodeURIComponent(game.id)+'/release',{class_id:classId});await refreshStatus();note('학급 연결을 해제했습니다. 다음 시작에서 다른 학급을 선택할 수 있습니다.');}));
    if(game.runtime_type==='server')box.append(action('교사용 게임 화면 열기',async()=>{
     const ticket=await call('/api/games/server-sessions/ticket',{game_id:game.id,class_id:classId});
     const target=new URL('/game-server-entry.html',location.origin);
     target.hash=new URLSearchParams({ticket:ticket.ticket,game_id:game.id,class_id:classId}).toString();location.assign(target.href);
    }));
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
  const owned=new Map((status.games||[]).filter(g=>!g.is_builtin).map(g=>[g.source_module_id||g.id,g]));
  for(const game of (status.games||[]).filter(g=>!g.is_builtin)){
   const box=node('section');box.className='card';box.append(node('h3',game.title||game.id));box.append(node('p','상태: '+(game.module_status||'확인 필요')+(game.version?' · 버전 '+game.version:'')));
   if(game.module_status==='installed'&&!game.is_builtin)box.append(node('p',game.shared?'공유 받은 게임입니다. 내 계정의 독립 설치본으로 저장되어 있습니다.':'내 계정에 설치된 게임입니다. 학급 방을 열어 학생에게 QR을 나눠 줄 수 있습니다.'));
   if(game.has_rollback&&game.previous_version){box.append(action('이전 버전으로 복원 · '+game.previous_version,async()=>{if(!window.confirm('이전 버전으로 복원할까요? 현재 버전은 복구할 수 있도록 보존됩니다.'))return;const prefix=game.runtime_type==='server'?'/api/games/server-submissions/':'/api/games/';await call(prefix+encodeURIComponent(game.id)+'/rollback',{target_version:game.previous_version});await refreshStatus();note('이전 버전으로 복원했습니다.');}));}
   if(game.module_status==='installed'&&!game.is_builtin)box.append(action('내 설치본 제거',async()=>{
    if(!window.confirm(game.shared?'내 계정의 공유 사본을 설치 목록에서 제거할까요? 공유 자료와 다른 교사의 설치본은 삭제되지 않습니다.':'내 계정의 설치본을 설치 목록에서 제거할까요? 복원용 기록은 서버에 보존됩니다.'))return;
    await call('/api/games/'+encodeURIComponent(game.id)+'/uninstall',{keep_data:true});await refreshStatus();await refreshShares();note('내 설치 목록에서 제거했습니다. 공유 자료와 다른 교사의 설치본은 유지됩니다.');
   }));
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
 function renderPublish(){
  sharePublish.replaceChildren();
  const owned=(status.games||[]).filter(g=>!g.is_builtin&&g.module_status==='installed'&&g.runtime_type==='static');
  if(!owned.length){sharePublish.append(node('p','현재 계정에 공유 가능한 설치 게임이 없습니다. 승인된 카탈로그에서 정적 게임을 먼저 설치해 주세요.'));return;}
  const shareSelect=node('select');shareSelect.id='shareGameSelect';shareSelect.setAttribute('aria-label','공유할 설치 게임');
  shareSelect.append(new Option('공유할 게임 선택',''));
  for(const game of owned){const op=node('option',(game.title||game.id)+' · 버전 '+(game.version||'정보 없음'));op.value=game.id;shareSelect.append(op);}
  const rights=checkbox('shareGameRightsAck','이 게임을 공유할 권리가 있으며, 필요한 학교·기관 절차를 제가 확인했습니다.');
  const privacy=checkbox('shareGamePrivacyAck','학생 이름·답안·성적·학급 자료·교사 이메일 등 개인정보나 학생자료가 패키지에 포함되어 있지 않습니다.');
  sharePublish.append(shareSelect,rights.label,privacy.label);
  sharePublish.append(node('p','게시 대상: 로그인한 다른 교사. 이용 범위: 받는 교사가 자기 학급 수업에서 복사·수정·사용할 수 있는 비독점 허용이며 외부 재배포·판매는 포함하지 않습니다. 플랫폼은 권리나 학교 승인을 인증하지 않고, 게시자의 확인 기록만 남깁니다.'));
  sharePublish.append(action('선택한 게임을 자료실에 게시',async()=>{
   if(!shareSelect.value)throw Error('공유할 게임을 선택해 주세요.');
   if(!rights.input.checked||!privacy.input.checked)throw Error('공유 권리와 개인정보·학생자료 없음 확인이 모두 필요합니다.');
   const result=await call('/api/games/shares/publish',{module_id:shareSelect.value,rights_confirmed:true,privacy_reviewed:true});
   await refreshShares();note((result.already_published?'이미 게시된 스냅샷입니다: ':'게임 자료실에 게시했습니다: ')+(result.title||''));
  }));
 }
 function renderShares(){
  sharedGrid.replaceChildren();
  const installedShares=new Set((status.games||[]).filter(g=>g.module_status==='installed').map(g=>g.shared_share_id).filter(Boolean));
  const query=(searchInput?.value||'').trim().toLowerCase();
  const visible=shares.filter(item=>!query||[item.title,item.description,item.category,item.version].some(value=>String(value||'').toLowerCase().includes(query)));
  for(const item of visible){
   const box=node('section');box.className='card';box.append(node('h3',item.title||'제목 없음'));
   box.append(node('p',[item.category,'버전 '+(item.version||'정보 없음'),item.published_at?'게시 '+fmtDate(item.published_at):null].filter(Boolean).join(' · ')));
   if(item.description)box.append(node('p',item.description));
   box.append(node('p','검증: 정적 ZIP 구조·매니페스트·SHA-256 해시 확인 · '+sourceText(item.source_type)+' · '+signatureText(item.signature_status)+' · 파일 '+(item.file_count??'?')+'개 · '+fmtBytes(item.package_bytes)));
   if(installedShares.has(item.id))box.append(node('p','이미 내 계정에 복사되어 있습니다.'));
   box.append(action('상세 내용과 검증 결과 보기',async()=>{await openShareDetail(item.id);}));
   if(item.is_owner)box.append(node('p','내가 게시한 게임입니다. 아래 “내가 공유한 게임”에서 철회할 수 있습니다.'));
   sharedGrid.append(box);
  }
  if(!visible.length)sharedGrid.append(node('p',shares.length?'검색 결과가 없습니다.':'아직 공유된 게임이 없습니다.'));
 }
 function renderMyShares(){
  mySharesGrid.replaceChildren();
  for(const item of myShares){
   const box=node('section');box.className='card';box.append(node('h3',item.title||'제목 없음'));
   box.append(node('p',[item.status==='withdrawn'?'철회됨':'게시 중','버전 '+(item.version||'정보 없음'),item.published_at?'게시 '+fmtDate(item.published_at):null,item.withdrawn_at?'철회 '+fmtDate(item.withdrawn_at):null].filter(Boolean).join(' · ')));
   if(item.description)box.append(node('p',item.description));
   if(item.status==='published')box.append(action('이 게임 공유 철회',async()=>{
    if(!window.confirm('이 게임의 공유를 철회할까요? 원본·감사 기록·이미 복사한 다른 교사의 설치본은 삭제되지 않습니다.'))return;
    await call('/api/games/shares/withdraw',{id:item.id});await refreshShares();note('공유를 철회했습니다. 기존 설치본은 유지됩니다.');
    if(activeDetail?.id===item.id){activeDetail=null;shareDetailBox.replaceChildren();}
   }));
   mySharesGrid.append(box);
  }
  if(!myShares.length)mySharesGrid.append(node('p','아직 내가 게시한 공유 게임이 없습니다.'));
 }
 function renderDetail(){
  shareDetailBox.replaceChildren();
  if(!activeDetail)return;
  const item=activeDetail,pkg=item.package||{},manifest=pkg.manifest||{},verification=pkg.verification||{};
  const box=node('section');box.className='card';box.append(node('h3','공유 게임 상세 · '+(item.title||'')));
  box.append(node('p',[item.category,'버전 '+(item.version||''),'게시 '+fmtDate(item.published_at)].filter(Boolean).join(' · ')));
  if(item.description)box.append(node('p',item.description));
  box.append(node('p','패키지 해시(SHA-256): '+(item.package_hash||'정보 없음')));
  box.append(node('p','패키지 '+fmtBytes(item.package_bytes)+' · 압축 해제 '+fmtBytes(item.unpacked_bytes)+' · 파일 '+(item.file_count??'?')+'개 · 시작 파일 '+(item.entry_file||'정보 없음')));
  box.append(node('h4','검증 결과'));
  box.append(node('p','ZIP 구조: '+(verification.zip_inspection==='passed'?'통과':'확인 필요')+' · 매니페스트: '+(verification.manifest_identity==='matched'?'일치':'확인 필요')+' · 시작 파일: '+(verification.entry_file==='present'?'존재':'확인 필요')+' · 해시: '+(verification.sha256==='pinned'?'게시 시 고정':'확인 필요')));
  box.append(node('p','검증 출처: '+sourceText(verification.source||item.source_type)));
  box.append(node('p','서명: '+signatureText(verification.signature||item.signature_status)+(verification.signature_key_id?' ('+verification.signature_key_id+')':'')));
  box.append(node('h4','매니페스트 요약'));
  box.append(node('p','이름: '+(manifest.name||'')+' · 버전: '+(manifest.version||'')+' · 카테고리: '+(manifest.category||'')+' · 런타임: '+(manifest.runtime_type||'')+' · 데이터 저장: '+(manifest.persists_data?'있음':'없음')));
  if(manifest.description)box.append(node('p',manifest.description));
  const files=pkg.files||[];
  const details=node('details');details.append(node('summary','패키지 파일 목록 ('+files.length+(pkg.files_truncated?'개 이상': '개')+')'));
  const list=node('ul');for(const file of files)list.append(node('li',file.path+' · '+fmtBytes(file.bytes)));details.append(list);box.append(details);
  if(pkg.entry_preview){box.append(node('h4','시작 파일 내용 미리보기 (텍스트)'));
   const pre=node('pre');pre.textContent=pkg.entry_preview;box.append(pre);
   if(pkg.entry_preview_truncated)box.append(node('p','미리보기는 일부만 표시됩니다.'));
  }
  const installed=(status.games||[]).some(g=>g.module_status==='installed'&&g.shared_share_id===item.id);
  if(installed){box.append(node('p','이미 내 계정의 설치 목록에 복사되어 있습니다.'));}
  else if(item.is_owner){box.append(node('p','내가 게시한 게임입니다. 내 설치 목록에는 이미 원본이 있습니다.'));}
  else if(!item.is_owner){
   const ack=checkbox('shareInstallAck','위 패키지 구성과 검증 결과를 확인했으며, 내 계정의 설치 목록으로 복사합니다.');
   box.append(ack.label);
   const install=action('확인한 게임을 내 설치 목록으로 복사',async()=>{
    if(!ack.input.checked)throw Error('상세 내용과 검증 결과를 확인한 뒤 복사 확인을 선택해 주세요.');
    const result=await call('/api/games/shares/'+encodeURIComponent(item.id)+'/install',{reviewed:true});
    await refreshStatus();await refreshShares();
    note(result.already_installed?'이미 내 계정에 설치되어 있습니다.':'공유 게임을 내 설치 목록으로 복사했습니다.');
   });
   install.disabled=!ack.input.checked;ack.input.onchange=()=>{install.disabled=!ack.input.checked;};
   box.append(install);
  }
  if(!item.is_owner){
   const reportReason=node('textarea');reportReason.placeholder='신고 사유 (1~500자)';reportReason.rows=3;reportReason.setAttribute('aria-label','공유 게임 신고 사유');box.append(reportReason);
   box.append(action('이 공유 게임 신고',async()=>{
    if(!String(reportReason.value||'').trim())throw Error('신고 사유를 입력해 주세요.');
    const result=await call('/api/games/shares/'+encodeURIComponent(item.id)+'/report',{reason:String(reportReason.value).trim()});
    note(result.already_reported?'이미 이 게임을 신고했습니다.':'신고를 접수했습니다. 검토 기록은 교사 검토자에게 전달됩니다.');
   }));
  }
  box.append(node('p','이용 범위: 받는 교사가 자기 학급 수업에서 복사·수정·사용할 수 있는 비독점 허용입니다. 외부 재배포·판매는 포함하지 않습니다. 플랫폼은 권리나 학교 승인을 인증하지 않습니다.'));
  shareDetailBox.append(box);
 }
 async function openShareDetail(id){
  shareDetailBox.replaceChildren(node('p','상세 내용을 불러오는 중입니다.'));
  try{activeDetail=await call('/api/games/shares/'+encodeURIComponent(id));}catch(e){shareDetailBox.replaceChildren(node('p',e.message));return;}
  renderDetail();
 }
 function mountSubmissionForm(){
  if(!submissionForm)return;
  submissionForm.replaceChildren();
  let packageType = 'static';

  const typeContainer = node('div');
  typeContainer.style.cssText = 'margin-bottom:12px;display:flex;gap:16px;align-items:center;font-size:14px;';
  const lblStatic = node('label');
  const radStatic = node('input'); radStatic.type = 'radio'; radStatic.name = 'pkgType'; radStatic.value = 'static'; radStatic.checked = true;
  lblStatic.append(radStatic, ' 정적 웹 게임 (HTML/JS ZIP)');
  const lblServer = node('label');
  const radServer = node('input'); radServer.type = 'radio'; radServer.name = 'pkgType'; radServer.value = 'server';
  lblServer.append(radServer, ' 서버형 게임 (Node/Python 컨테이너 ZIP)');
  typeContainer.append(lblStatic, lblServer);
  submissionForm.append(typeContainer);

  const fileLabel=node('label','정적 게임 ZIP 선택 ');
  const fileInput=node('input');fileInput.type='file';fileInput.accept='.zip,application/zip';fileInput.id='gameSubmissionFile';
  fileLabel.append(fileInput);submissionForm.append(fileLabel);

  radStatic.onchange = () => { packageType = 'static'; fileLabel.firstChild.textContent = '정적 게임 ZIP 선택 '; submissionFile=null; submissionPreview=null; fileInput.value=''; renderInspect(); };
  radServer.onchange = () => { packageType = 'server'; fileLabel.firstChild.textContent = '서버형 게임 ZIP 선택 (manifest.json, package-lock.json 등 포함) '; submissionFile=null; submissionPreview=null; fileInput.value=''; renderInspect(); };

  const preview=node('div');preview.id='submission-inspect-result';submissionForm.append(preview);
  const privacy=checkbox('submissionPrivacyAck','이 ZIP에는 학생 이름·답안·성적·학급 자료가 포함되어 있지 않습니다. 이 확인은 내용을 자동으로 증명하지 않습니다.');
  submissionForm.append(privacy.label);

  const submit=action('검토 요청 제출',async()=>{
   if(!submissionPreview||!submissionFile)throw Error('먼저 ZIP을 선택하고 검사를 통과해 주세요.');
   if(!privacy.input.checked)throw Error('학생 자료가 포함되지 않았다는 확인이 필요합니다.');
   const endpoint = packageType === 'server' ? '/api/games/server-submissions' : '/api/games/submissions';
   const result=await call(endpoint,{package_base64:submissionFile,privacy_confirmed:true,package_type:packageType});
   submissionFile=null;submissionPreview=null;fileInput.value='';privacy.input.checked=false;preview.replaceChildren();
   await refreshSubmissions();note('검토 요청을 제출했습니다: '+(result.title||''));
  });
  submit.disabled=true;
  submissionForm.append(submit);

  const renderInspect=()=>{
   preview.replaceChildren();
   if(!submissionPreview){submit.disabled=true;return;}
   const item=submissionPreview,verification=item.verification||{};
   preview.append(node('h3','검사 결과 · '+(item.title||item.manifest?.name||'')));
   if(packageType==='server'||item.runtime_type==='server'||item.manifest?.runtime?.type==='server'){
     const m = item.manifest || {};
     const rt = m.runtime || {};
     const res = m.resources || {};
     preview.append(node('p',['서버형 컨테이너',m.category||'학습 게임','엔진: '+(rt.engine||'node:20'),'버전 '+(m.version||'1.0.0'),'파일 '+(item.file_count??'?')+'개',fmtBytes(item.package_bytes)].filter(Boolean).join(' · ')));
     preview.append(node('p',`실행 진입점: ${rt.entrypoint||'node server.js'} (포트: ${rt.port||8080}) · 리소스 한도: CPU ${res.cpu||'1.0'}, RAM ${res.memory||'512Mi'}, 타임아웃 ${res.timeout_seconds||300}초`));
     preview.append(node('p','ZIP SHA-256: '+(item.package_hash||'정보 없음')+' · 정규화 콘텐츠 해시: '+(item.content_hash||'정보 없음')));
     if(item.reasons&&item.reasons.length){
       const errList = node('ul');
       errList.style.color = '#dc2626';
       item.reasons.forEach(r => errList.append(node('li', r)));
       preview.append(node('h4','검사 실패 항목'), errList);
     } else {
       preview.append(node('p','보안 정적 검사: 통과 (경로 순회·심볼릭 링크·비밀키 누출·실행 파일 차단 검증 완료)'));
     }
   } else {
     preview.append(node('p',[item.category,'버전 '+(item.version||''),'파일 '+(item.file_count??'?')+'개',fmtBytes(item.package_bytes),'압축 해제 '+fmtBytes(item.unpacked_bytes)].filter(Boolean).join(' · ')));
     preview.append(node('p','ZIP SHA-256: '+(item.package_hash||'정보 없음')+' · 정규화 콘텐츠 해시: '+(item.content_hash||'정보 없음')));
     preview.append(node('p','검증: ZIP 구조 '+(verification.zip_inspection==='passed'?'통과':'확인 필요')+' · 매니페스트 '+(verification.manifest_identity==='matched'?'일치':'확인 필요')+' · 시작 파일 '+(verification.entry_file==='present'?'존재':'확인 필요')));
     preview.append(node('p','검증 출처: '+sourceText(verification.source||item.source_type||'teacher_submission')+' · 서명: '+signatureText(item.signature_status)));
   }
   preview.append(node('p','검토 및 빌드 승인 전에는 설치하거나 실행할 수 없습니다.'));
   submit.disabled=!(item.valid !== false);
  };

  fileInput.onchange=async()=>{
   submissionFile=null;submissionPreview=null;renderInspect();
   const file=fileInput.files?.[0];if(!file)return;
   const limitMiB=packageType==='server'?16:50;
   if(file.size>limitMiB*1024*1024){note('ZIP은 '+limitMiB+'MiB 이하만 제출할 수 있습니다.');fileInput.value='';return;}
   try{
    preview.replaceChildren(node('p','ZIP 패키지를 정적 검사하는 중입니다...'));
    submissionFile=await fileToBase64(file);
    const inspectEndpoint = packageType === 'server' ? '/api/games/server-submissions/inspect' : '/api/games/submissions/inspect';
    submissionPreview=await call(inspectEndpoint,{package_base64:submissionFile,package_type:packageType});
    renderInspect();note('ZIP 검사를 완료했습니다. 미리보기와 학생자료 없음 확인 후 제출해 주세요.');
   }catch(e){submissionFile=null;submissionPreview=null;preview.replaceChildren(node('p',e.message));submit.disabled=true;}
  };
 }
 function renderSubmissions(){
  if(!mySubmissionsGrid)return;
  mySubmissionsGrid.replaceChildren();
  for(const item of submissions){
   const box=node('section');box.className='card';box.append(node('h3',(item.runtime_type==='server'?'[서버형] ':'')+ (item.title||'제목 없음')));
   box.append(node('p',[statusText(item.status),'버전 '+(item.version||'정보 없음'),'제출 '+fmtDate(item.created_at)].filter(Boolean).join(' · ')));
   box.append(node('p','ZIP 해시: '+(item.package_hash||'정보 없음')+' · '+fmtBytes(item.package_bytes)));
   if(item.rejection_reason)box.append(node('p','거절 사유: '+item.rejection_reason));
   if(item.revoke_reason)box.append(node('p','승인 철회 사유: '+item.revoke_reason));
   box.append(action('제출 상세와 검증 결과 보기',async()=>{await openSubmissionDetail(item.id);}));
   if(item.installable)box.append(node('p','배포/승인 완료되었습니다. 상세 화면에서 확인 후 내 설치 목록으로 복사할 수 있습니다.'));
   else if(item.status==='pending_review')box.append(node('p','독립 검토를 기다리고 있습니다. 승인 전에는 설치할 수 없습니다.'));
   else if(item.status==='pending_build')box.append(node('p','검토 통과 후 격리 샌드박스 빌드를 대기하고 있습니다.'));
   else if(item.status==='built')box.append(node('p','빌드가 완료되어 불변 버전 최종 승인을 기다리고 있습니다.'));
   else if(item.status==='approved')box.append(node('p','승인 완료되었습니다. 운영자 Cloud Run 배포를 기다리고 있습니다.'));
   else if(item.status==='rejected')box.append(node('p','거절된 제출은 설치할 수 없습니다. 새 패키지를 제출해 주세요.'));
   else if(item.status==='revoked')box.append(node('p','승인이 철회되어 신규 설치할 수 없습니다.'));
   mySubmissionsGrid.append(box);
  }
  if(!submissions.length)mySubmissionsGrid.append(node('p','아직 제출한 게임 패키지가 없습니다.'));
 }
 function renderReviewSubmissions(){
  if(!reviewGrid)return;
  reviewGrid.replaceChildren();
  for(const item of reviewSubmissions){
   const box=node('section');box.className='card';box.append(node('h3',(item.runtime_type==='server'?'[서버형] ':'')+ (item.title||'제목 없음')));
   box.append(node('p',[statusText(item.status),'버전 '+(item.version||'정보 없음'),item.is_owner?'내 제출':'교사 제출'].filter(Boolean).join(' · ')));
   box.append(node('p','ZIP 해시: '+(item.package_hash||'정보 없음')+' · 파일 '+(item.file_count??'?')+'개'));
   box.append(action('검토 상세 보기',async()=>{await openSubmissionDetail(item.id);}));
   reviewGrid.append(box);
  }
  if(!reviewSubmissions.length)reviewGrid.append(node('p','검토 대기 중인 제출물이 없습니다.'));
 }
  function renderShareReports(){
   if(!reportGrid)return;
   if(reportSection)reportSection.hidden=!isReviewer;
   reportGrid.replaceChildren();
   for(const item of shareReports){
    const box=node('section');box.className='card';
    box.append(node('h3',item.share_title||'공유 게임 신고'));
    box.append(node('p','상태: '+(item.status==='open'?'검토 대기':item.status==='withdrawn'?'게시 중단':'기각')+' · 접수 '+fmtDate(item.created_at)));
    box.append(node('p','신고 사유: '+(item.reason||'')));
    if(item.status==='open'){
     const memo=node('textarea');memo.placeholder='검토 메모 (선택, 500자 이내)';memo.rows=2;box.append(memo);
     box.append(action('문제없음으로 검토 완료',async()=>{await call('/api/games/reports/'+encodeURIComponent(item.id)+'/review',{decision:'dismissed',note:String(memo.value||'').trim()});await refreshSubmissions();note('신고를 검토 완료로 기록했습니다.');}));
     box.append(action('게시 중단으로 처리',async()=>{if(!window.confirm('새 조회와 설치를 막고 게시 중단 기록을 남길까요?'))return;await call('/api/games/reports/'+encodeURIComponent(item.id)+'/review',{decision:'withdrawn',note:String(memo.value||'').trim()});await refreshSubmissions();await refreshShares();note('신고 검토와 게시 중단을 기록했습니다. 기존 설치본은 유지됩니다.');}));
    }else if(item.review_note)box.append(node('p','검토 메모: '+item.review_note));
    reportGrid.append(box);
   }
   if(!shareReports.length)reportGrid.append(node('p','접수된 공유 게임 신고가 없습니다.'));
  }
 async function openSubmissionDetail(id){
  submissionDetailBox.replaceChildren(node('p','제출 상세를 불러오는 중입니다.'));
  try{
    if(String(id).startsWith('sub-srv-')){
      activeSubmission=await call('/api/games/server-submissions/'+encodeURIComponent(id));
    } else {
      activeSubmission=await call('/api/games/submissions/'+encodeURIComponent(id));
    }
  }catch(e){submissionDetailBox.replaceChildren(node('p',e.message));return;}
  renderSubmissionDetail();
 }
 function renderSubmissionDetail(){
  submissionDetailBox.replaceChildren();
  const item=activeSubmission;if(!item)return;
  const isServer = item.runtime_type === 'server';
  const pkg=item.package||{},manifest=pkg.manifest||item.manifest||{},verification=pkg.verification||{};
  const box=node('section');box.className='card';
  box.append(node('h3','제출 상세 · '+(isServer?'[서버형 컨테이너] ':'')+(item.title||'')));
  box.append(node('p',[statusText(item.status),'버전 '+(item.version||''),'제출 '+fmtDate(item.created_at),'검토 '+fmtDate(item.reviewed_at||item.review?.reviewed_at)].filter(Boolean).join(' · ')));
  box.append(node('p','ZIP SHA-256: '+(item.package_hash||'정보 없음')+' · 정규화 콘텐츠 해시: '+(item.content_hash||'정보 없음')));

  if(!isServer)box.append(node('p','서명 검증과 검토자 승인은 서로 다른 출처이며, 서명이 검토 승인을 대신하지 않습니다.'));
  if(isServer){
    const rt = manifest.runtime || {};
    const res = manifest.resources || {};
    box.append(node('p',`런타임 엔진: ${rt.engine||'node:20'} (포트: ${rt.port||8080}) · 진입점: ${rt.entrypoint||'node server.js'}`));
    box.append(node('p',`자원 할당 한도: CPU ${res.cpu||'1.0'}, RAM ${res.memory||'512Mi'}, 요청 타임아웃 ${res.timeout_seconds||300}초, 최대 인스턴스 ${res.max_instances||2}개`));
    box.append(node('p',`격리 스토리지: ${item.storage_path||'quarantined'}`));
    if(item.build?.build_artifact_digest){
      box.append(node('p',`빌드 이미지 다이제스트: ${item.build.build_artifact_digest}`));
    }
    if(item.deployment?.service_name){
      box.append(node('p',`Cloud Run 서비스: ${item.deployment.service_name} (격리 경계: ${item.deployment.runtime_boundary}, 인그레스: ${item.deployment.ingress})`));
    }
    if(item.inspection_reasons&&item.inspection_reasons.length){
      const errList = node('ul'); errList.style.color = '#dc2626';
      item.inspection_reasons.forEach(r => errList.append(node('li', r)));
      box.append(node('h4','검사 반려 사유'), errList);
    }
  } else {
    box.append(node('p','패키지 '+fmtBytes(item.package_bytes)+' · 압축 해제 '+fmtBytes(item.unpacked_bytes)+' · 파일 '+(item.file_count??'?')+'개 · 시작 파일 '+(item.entry_file||'정보 없음')));
    box.append(node('h4','검증 결과'));
    box.append(node('p','ZIP 구조: '+(verification.zip_inspection==='passed'?'통과':'확인 필요')+' · 매니페스트: '+(verification.manifest_identity==='matched'?'일치':'확인 필요')+' · 시작 파일: '+(verification.entry_file==='present'?'존재':'확인 필요')+' · ZIP 해시: '+(verification.sha256==='pinned'?'고정':'확인 필요')));
    const sourceValue=item.status==='approved'?'approved_submission':(verification.source||item.source_type);
    box.append(node('p','검증 출처: '+sourceText(sourceValue)+' · 서명: '+signatureText(item.signature_status)));
  }

  if(item.rejection_reason||item.review?.reason)box.append(node('p','거절 사유: '+(item.rejection_reason||item.review?.reason)));
  if(item.revoke_reason||item.revocation?.reason)box.append(node('p','승인 철회 사유: '+(item.revoke_reason||item.revocation?.reason)));

  // Actions for Server Games
  if(isServer){
    if(item.reviewer_view && item.status==='pending_review' && !item.is_owner){
      box.append(node('h4','독립 검토 결정'));
      box.append(action('이 제출의 빌드 승인',async()=>{
        if(!window.confirm('정적 검사 및 매니페스트를 확인했습니까? 제한된 빌드 단계로 진행합니다.'))return;
        await call('/api/games/server-submissions/'+encodeURIComponent(item.id)+'/review',{decision:'approve_for_build'});
        await refreshSubmissions();await openSubmissionDetail(item.id);note('빌드 승인을 완료했습니다.');
      }));
      const reason=node('textarea');reason.placeholder='거절 사유를 입력해 주세요.';reason.rows=3;box.append(reason);
      box.append(action('이 제출을 거절',async()=>{
        if(!String(reason.value||'').trim())throw Error('거절 사유를 입력해 주세요.');
        await call('/api/games/server-submissions/'+encodeURIComponent(item.id)+'/review',{decision:'reject',reason:String(reason.value).trim()});
        await refreshSubmissions();await openSubmissionDetail(item.id);note('제출을 거절했습니다.');
      }));
    } else if(item.reviewer_view && item.is_owner && item.status==='pending_review'){
      box.append(node('p','본인이 제출한 패키지는 직접 검토할 수 없습니다. 다른 검토자의 확인이 필요합니다.'));
    }

    if(item.reviewer_view && item.status==='pending_build'){
      box.append(node('h4','격리 샌드박스 빌드'));
      box.append(action('제한된 환경에서 컨테이너 빌드 실행',async()=>{
        note('빌드를 시작합니다. 빌더 격리 환경을 검증 중입니다...');
        await call('/api/games/server-submissions/'+encodeURIComponent(item.id)+'/build',{});
        await refreshSubmissions();await openSubmissionDetail(item.id);note('격리 빌드가 성공적으로 완료되었습니다.');
      }));
    }

    if(item.reviewer_view && item.status==='built' && !item.is_owner){
      box.append(node('h4','불변 버전 승인'));
      box.append(action('빌드 아티팩트 및 불변 해시 최종 승인',async()=>{
        if(!window.confirm('빌드된 이미지 다이제스트와 매니페스트를 승인할까요?'))return;
        await call('/api/games/server-submissions/'+encodeURIComponent(item.id)+'/approve',{});
        await refreshSubmissions();await openSubmissionDetail(item.id);note('불변 버전을 승인했습니다.');
      }));
    }

    if(item.reviewer_view && item.status==='approved'){
      box.append(node('h4','운영자 격리 배포'));
      box.append(action('격리된 Cloud Run 샌드박스에 배포',async()=>{
        if(!window.confirm('서버형 게임 전용 Cloud Run 서비스로 배포할까요?'))return;
        await call('/api/games/server-submissions/'+encodeURIComponent(item.id)+'/deploy',{});
        await refreshSubmissions();await openSubmissionDetail(item.id);note('Cloud Run 배포를 완료했습니다.');
      }));
    }

    if(item.reviewer_view && (item.status==='approved'||item.status==='deployed') && !item.is_owner){
      box.append(node('h4','승인/배포 철회'));
      const reason=node('textarea');reason.placeholder='철회 사유를 입력해 주세요.';reason.rows=2;box.append(reason);
      box.append(action('이 제출의 승인/배포 철회',async()=>{
        if(!String(reason.value||'').trim())throw Error('철회 사유를 입력해 주세요.');
        if(!window.confirm('승인 및 배포를 철회할까요?'))return;
        await call('/api/games/server-submissions/'+encodeURIComponent(item.id)+'/revoke',{reason:String(reason.value).trim()});
        await refreshSubmissions();await openSubmissionDetail(item.id);note('승인/배포를 철회했습니다.');
      }));
    }

    if(item.is_owner && item.status==='deployed'){
      box.append(node('h4','내 계정 설치'));
      const ack=checkbox('serverInstallAck','배포된 서버형 게임의 검증 결과를 확인했으며 내 계정의 설치 목록으로 복사합니다.');
      box.append(ack.label);
      const installBtn=action('배포된 게임을 내 계정에 설치',async()=>{
        if(!ack.input.checked)throw Error('확인을 선택해 주세요.');
        await call('/api/games/server-submissions/'+encodeURIComponent(item.id)+'/install',{});
        await refreshStatus();await refreshSubmissions();note('내 계정에 서버형 게임을 성공적으로 설치했습니다.');
      });
      installBtn.disabled=!ack.input.checked;
      ack.input.onchange=()=>{installBtn.disabled=!ack.input.checked;};
      box.append(installBtn);
    }
  } else {
    // Actions for Static Games
    if(item.is_owner&&item.installable){
     const ack=checkbox('submissionInstallAck','승인된 제출의 패키지 구성과 검증 결과를 확인했으며 내 계정의 설치 목록으로 복사합니다.');
     box.append(ack.label);const install=action('승인된 제출을 내 설치 목록으로 복사',async()=>{
      if(!ack.input.checked)throw Error('상세 내용과 검증 결과를 확인한 뒤 복사 확인을 선택해 주세요.');
      const result=await call('/api/games/submissions/'+encodeURIComponent(item.id)+'/install',{reviewed:true});
      await refreshStatus();await refreshSubmissions();await refreshShares();
      note(result.already_installed?'이미 내 계정에 설치되어 있습니다.':'승인된 제출을 내 설치 목록으로 복사했습니다.');
     });
     install.disabled=!ack.input.checked;ack.input.onchange=()=>{install.disabled=!ack.input.checked;};box.append(install);
    }
    if(item.reviewer_view&&item.status==='pending_review'&&!item.is_owner){
     box.append(node('h4','검토 결정'));
     box.append(action('이 제출을 승인',async()=>{
      if(!window.confirm('이 제출 패키지를 승인할까요? 승인은 현재 ZIP 해시와 콘텐츠 해시에 묶입니다.'))return;
      await call('/api/games/submissions/'+encodeURIComponent(item.id)+'/approve',{});
      await refreshSubmissions();await openSubmissionDetail(item.id);note('제출을 승인했습니다.');
     }));
     const reason=node('textarea');reason.id='submissionRejectReason';reason.placeholder='거절 사유를 입력해 주세요.';reason.rows=3;box.append(reason);
     box.append(action('이 제출을 거절',async()=>{
      if(!String(reason.value||'').trim())throw Error('거절 사유를 입력해 주세요.');
      await call('/api/games/submissions/'+encodeURIComponent(item.id)+'/reject',{reason:String(reason.value).trim()});
      await refreshSubmissions();await openSubmissionDetail(item.id);note('제출을 거절했습니다.');
     }));
    }else if(item.reviewer_view&&item.is_owner&&item.status==='pending_review'){
     box.append(node('p','본인이 제출한 패키지는 승인할 수 없습니다. 다른 검토자가 처리해야 합니다.'));
    }
    if(item.reviewer_view&&item.status==='approved'&&!item.is_owner){
     box.append(node('h4','승인 철회'));
     const reason=node('textarea');reason.id='submissionRevokeReason';reason.placeholder='승인 철회 사유를 입력해 주세요.';reason.rows=2;box.append(reason);
     box.append(action('이 제출의 승인 철회',async()=>{
      if(!String(reason.value||'').trim())throw Error('승인 철회 사유를 입력해 주세요.');
      if(!window.confirm('승인을 철회할까요?'))return;
      await call('/api/games/submissions/'+encodeURIComponent(item.id)+'/revoke',{reason:String(reason.value).trim()});
      await refreshSubmissions();await refreshShares();await openSubmissionDetail(item.id);note('승인을 철회했습니다.');
     }));
    }
  }

  submissionDetailBox.append(box);
 }
 function renderShareLists(){
  renderPublish();renderShares();renderMyShares();
  if(activeDetail){
   if(shares.some(s=>s.id===activeDetail.id))renderDetail();
   else {activeDetail=null;shareDetailBox.replaceChildren(node('p','이 공유 게임은 철회되었거나 더 이상 제공되지 않습니다.'));}
  }
 }
 function render(){renderGames();renderCatalog();renderShareLists();renderSubmissions();renderReviewSubmissions();}
 try{catalog=(await call('/api/games/catalog')).catalog||[];}catch(e){note(e.message);}
 mountSubmissionForm();
 await refreshStatus();
 await refreshShares();
 await refreshSubmissions();
})().catch(e=>note(e.message));
