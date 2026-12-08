'use strict';
// GMHALL: the corridor screen (games-hall.js) calls this console's own room functions through this small export.
// It only hands over the same start / stop / QR / refresh functions the buttons below use; nothing here changes what a button does.
const hallListeners=new Set(),hallWaiters=[];let hallDone=false;
const hallOps=window.CloudGamesOps={
 attached:false,
 subscribe(fn){hallListeners.add(fn);return()=>hallListeners.delete(fn);},
 whenReady(){return hallDone?Promise.resolve(hallOps.attached):new Promise(resolve=>hallWaiters.push(resolve));},
};
function hallSettle(ok){hallOps.attached=ok;hallDone=true;for(const resolve of hallWaiters.splice(0))resolve(ok);}
function hallEmit(){for(const fn of [...hallListeners]){try{fn();}catch(e){console.warn(e);}}}
// GMCOLLAGE: the collage (games-collage.js) asks for the same data and the same actions through this export; it listens here for new data.
const dataListeners=new Set();
function dataEmit(){for(const fn of [...dataListeners]){try{fn();}catch(e){console.warn(e);}}}
hallOps.onData=fn=>{dataListeners.add(fn);return()=>dataListeners.delete(fn);};
const node=(tag,text)=>{const n=document.createElement(tag);if(text)n.textContent=text;return n;};
const note=text=>{document.getElementById('console-feedback').hidden=!text;document.getElementById('notice').textContent=text;};
async function call(path,body){const r=await fetch(path,body===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});let d;try{d=await r.json();}catch{d={};}if(!r.ok)throw Error(d.error||'요청을 완료하지 못했습니다.');return d;}
function action(label,fn,className=''){const b=node('button',label);b.type='button';b.className=className;b.onclick=async()=>{if(b.disabled)return;b.disabled=true;try{await fn();}catch(e){note(e.message);}finally{b.disabled=false;}};return b;}
function gameCover(title){const cover=node('div',title);cover.className='game-cover';cover.setAttribute('aria-hidden','true');return cover;}
function gameCard(title){const box=node('section');box.className='card game-tile';box.append(gameCover(title),node('h3',title));return box;}
function isPointerInstall(game){return game.follow==='latest'||game.follow==='pinned';}
function versionSummary(game){
 if(game.module_status==='revoked')return '이 버전은 검토 결과 사용이 중단되었습니다. 다른 승인 버전을 고르거나 최신 버전 따라가기를 선택해 주세요.';
 if(game.follow==='latest')return '최신 승인 버전을 따라갑니다 · 지금 버전 '+(game.version||'확인 필요');
 return '버전 '+(game.pinned_version||'확인 필요')+'에 고정되어 있습니다';
}
function versionPanel(game,afterApply){
 const radioName='ver-'+game.id;
 const panel=node('div');panel.className='version-panel';panel.hidden=true;
 panel.setAttribute('role','group');panel.setAttribute('aria-label',(game.title||game.id)+' 버전 관리');
 const fill=data=>{
  const versions=Array.isArray(data.versions)?data.versions:[];
  if(!versions.length){panel.replaceChildren(node('p','선택할 수 있는 승인 버전이 없습니다.'));return;}
  const inputs=[];
  const row=(value,text,checked)=>{const label=node('label');label.className='version-option';const input=node('input');input.type='radio';input.name=radioName;input.value=value;input.checked=checked;inputs.push(input);label.append(input,node('span',text));return label;};
  panel.replaceChildren(row('latest','항상 최신 승인 버전 (권장)',data.follow==='latest'));
  for(const item of versions){
   const date=item.approved_at?fmtDate(item.approved_at):'';
   panel.append(row(item.version,'버전 '+item.version+(date?' · '+date:'')+' · 파일 '+(Number.isFinite(Number(item.file_count))?Number(item.file_count):0)+'개',data.follow==='pinned'&&data.pinned_version===item.version));
  }
  panel.append(action('적용',async()=>{
   const chosen=inputs.find(input=>input.checked);
   if(!chosen){note('적용할 버전을 선택해 주세요.');return;}
   await call('/api/games/'+encodeURIComponent(game.id)+'/version',chosen.value==='latest'?{follow:'latest'}:{pin:chosen.value});
   await afterApply();note('버전 설정을 바꿨습니다.');
  }));
 };
 const toggle=action('버전 관리',async()=>{
  if(!panel.hidden){panel.hidden=true;toggle.setAttribute('aria-expanded','false');return;}
  panel.hidden=false;toggle.setAttribute('aria-expanded','true');
  panel.replaceChildren(node('p','버전 목록을 불러오는 중입니다.'));
  try{fill(await call('/api/games/'+encodeURIComponent(game.id)+'/versions'));}
  catch(e){panel.hidden=true;toggle.setAttribute('aria-expanded','false');throw e;}
 });
 toggle.setAttribute('aria-expanded','false');
 return {toggle,panel};
}
function roomUrl(gameId,classId,roomCode){const url=new URL('/game-entry.html',location.origin);url.hash=new URLSearchParams({game:gameId,class_id:classId,room_code:roomCode}).toString();return url;}
function checkbox(id,text){const label=node('label');const input=node('input');input.type='checkbox';input.id=id;label.append(input,node('span',' '+text));return {label,input};}
function fmtBytes(value){const n=Number(value);if(!Number.isFinite(n)||n<0)return '정보 없음';if(n<1024)return n+' B';if(n<1024*1024)return (n/1024).toFixed(1)+' KB';return (n/1024/1024).toFixed(1)+' MB';}
// GAME-V13b: what a server game's manifest asks for. Values come from the submitter, so they only ever go in as text.
const OPERATOR_ONLY_NOTE='운영자가 낸 게임만 승인됩니다.';
function requestedPermissions(manifest){
  const obj=v=>v&&typeof v==='object'&&!Array.isArray(v)?v:{};
  const m=obj(manifest),perms=obj(m.permissions),ui=obj(m.ui),res=obj(m.resources),storage=obj(m.storage);
  const rows=[];
  const add=(text,short,operatorOnly)=>rows.push({text,short,operatorOnly:!!operatorOnly});
  if(perms.identity==='display_name')add('학생·교사의 실제 이름을 게임 서버가 받습니다','실제 이름 전달',true);
  if(ui.modals===true)add('브라우저 알림 창(alert·confirm)을 띄울 수 있습니다','알림 창');
  if(ui.pointer_lock===true)add('마우스 포인터를 잠글 수 있습니다','포인터 잠금');
  if(ui.fullscreen===true)add('전체 화면으로 바꿀 수 있습니다','전체 화면');
  if(ui.downloads===true)add('파일을 내려받게 할 수 있습니다','파일 내려받기');
  if(Array.isArray(m.asset_packs)&&m.asset_packs.length){
    add('자료 묶음을 받습니다: '+m.asset_packs.map(p=>String(obj(p).id)+'@'+String(obj(p).version)).join(', '),'자료 묶음');
  }
  if(Array.isArray(perms.content_sharing)&&perms.content_sharing.length){
    const kinds=perms.content_sharing.map(String).join(', ');
    add('교사가 만든 자료를 다른 교사와 나눌 수 있습니다: '+kinds,'자료 나눔('+kinds+')',true);
  }
  const timeout=Number(res.timeout_seconds);
  if(Number.isFinite(timeout)&&timeout>300){const minutes=Math.ceil(timeout/60);add('연결을 최대 '+minutes+'분 유지합니다','연결 '+minutes+'분 유지');}
  if(storage.persists_data===true)add('학급별 데이터를 서버에 보관합니다','학급 데이터 보관');
  return {rows,aliasOnly:perms.identity!=='display_name'};
}
function requestedSummary(manifest){
  const {rows}=requestedPermissions(manifest);
  return rows.length?rows.map(r=>r.short).join(', ')+'을(를) 신청한 게임입니다.':'추가로 신청한 것이 없는 게임입니다.';
}
// operatorKnown: only when the server says whether the submitter is the operator (today it does not).
function requestedBox(manifest,item){
  const {rows,aliasOnly}=requestedPermissions(manifest);
  const box=node('div');box.className='requested-permissions';
  box.append(node('h4','이 게임이 신청한 것'));
  const ownerIsOperator=item&&typeof item.owner_is_operator==='boolean'?item.owner_is_operator:null;
  const list=node('ul');
  if(aliasOnly)list.append(node('li','별명만 받습니다'));
  rows.forEach(row=>{
    const li=node('li',row.text);
    if(row.operatorOnly){
      li.append(' ',node('strong',ownerIsOperator===false?OPERATOR_ONLY_NOTE+' 승인하면 거부됩니다.':OPERATOR_ONLY_NOTE));
    }
    list.append(li);
  });
  box.append(list);
  if(!rows.length)box.append(node('p','추가로 신청한 것이 없습니다.'));
  return box;
}
function fmtDate(value){if(!value)return '';const date=new Date(value);return Number.isNaN(date.getTime())?String(value):date.toLocaleString('ko-KR');}
function signatureText(value){if(value==='verified')return '프로젝트 서명 검증됨';if(value==='not_present')return '서명 없는 정적 패키지(기존 정적 모듈 계약)';if(value==='unavailable')return '서명 검증 도구 사용 불가';return '서명 확인 필요';}
function localCompatText(local){if(!local||typeof local.compatible!=='boolean')return '설치판 호환 확인 전';return local.compatible?'설치판 호환':'설치판 설치 불가'+(local.reasons&&local.reasons[0]?' — '+local.reasons[0]:'');}
function sourceText(value){if(value==='approved_catalog')return '승인 카탈로그 실제 내용과 일치';if(value==='trusted_signature')return '현재 신뢰 목록의 프로젝트 서명 검증 통과';if(value==='approved_submission')return '서버 검토자가 승인한 교사 제출 패키지';if(value==='teacher_submission')return '교사 제출(검토 필요)';return '검증 출처 정보 없음(기존 게시물)';}
function statusText(value){if(value==='pending_review')return '검토 대기';if(value==='approved')return '승인됨';if(value==='rejected')return '거절됨';if(value==='revoked')return '승인 철회됨';return '상태 확인 필요';}
function submissionStatusBadge(item) {
  const isServer = item.runtime_type === 'server';
  const status = item.status;
  const share = item.marketplace_share || {};
  const isMarketplaceShared = Boolean(item.marketplace_shared || share.status === 'published');
  const isWithdrawn = !isMarketplaceShared && Boolean(item.withdrawn_at || share.status === 'withdrawn');

  if (status === 'rejected' || status === 'quarantined_rejected') {
    return { text: '검토 거절', state: 'rejected' };
  }
  if (status === 'pending_review') {
    return { text: '검토 대기', state: 'pending_review' };
  }
  if (status === 'revoked') {
    return { text: '승인 철회됨', state: 'revoked' };
  }

  if (isServer) {
    if (status === 'pending_build' || status === 'building') {
      return { text: '빌드 대기·진행', state: 'pending_build' };
    }
    if (status === 'build_failed') {
      return { text: '빌드 실패', state: 'build_failed' };
    }
    if (status === 'deploying') {
      return { text: '배포 진행 중', state: 'pending_deploy' };
    }
    if (status === 'built' || status === 'pending_approval') {
      return { text: '빌드 완료·최종 승인 대기', state: 'pending_approval' };
    }
    if (status === 'approved') {
      return { text: '배포 대기', state: 'pending_deploy' };
    }
    if (status === 'deploy_failed') {
      return { text: '배포 실패', state: 'deploy_failed' };
    }
    if (status === 'deployed') {
      if (isMarketplaceShared) {
        return { text: '마켓플레이스 게시 완료', state: 'published' };
      }
      if (isWithdrawn) {
        return { text: '게시 철회', state: 'withdrawn' };
      }
      return { text: '비공개 승인 완료', state: 'private_approved' };
    }
  } else {
    if (status === 'approved') {
      if (isMarketplaceShared) {
        return { text: '마켓플레이스 게시 완료', state: 'published' };
      }
      if (isWithdrawn) {
        return { text: '게시 철회', state: 'withdrawn' };
      }
      return { text: '비공개 승인 완료', state: 'private_approved' };
    }
  }
  return { text: statusText(status), state: status };
}
function fileToBase64(file){return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>{const value=String(reader.result||'');resolve(value.includes(',')?value.split(',',2)[1]:value);};reader.onerror=()=>reject(Error('ZIP 파일을 읽지 못했습니다.'));reader.readAsDataURL(file);});}

(async()=>{
 let user=null;try{user=await call('/api/essay/session');}catch{}
 const dashboard=document.getElementById('dashboard'),controls=document.getElementById('controls'),grid=document.getElementById('games'),catalogGrid=document.getElementById('catalog'),installedGrid=document.getElementById('installed');
 const usagePanel=document.getElementById('game-usage');
 const sharePublish=document.getElementById('share-publish'),sharedGrid=document.getElementById('shared-games'),shareDetailBox=document.getElementById('share-detail'),mySharesGrid=document.getElementById('my-shares'),searchBox=document.getElementById('share-search');
 const submissionForm=document.getElementById('submission-form'),mySubmissionsGrid=document.getElementById('my-submissions'),submissionDetailBox=document.getElementById('submission-detail'),reviewSection=document.getElementById('submission-review-section'),reviewGrid=document.getElementById('review-submissions');
 const reportSection=document.getElementById('share-report-review-section'),reportGrid=document.getElementById('share-report-review');
 if(user?.role!=='teacher'){document.getElementById('login-required').hidden=false;note('온라인 게임 관제실은 교사 전용입니다. 교사 계정으로 로그인한 뒤 다시 열어 주세요.');hallSettle(false);return;}
 dashboard.hidden=false;grid.hidden=false;
 let classes=[],catalog=[],status={games:[]},classId='',shares=[],myShares=[],activeDetail=null,searchInput=null;
 let submissions=[],reviewSubmissions=[],shareReports=[],isReviewer=false,activeSubmission=null,submissionPreview=null,submissionFile=null;
 // SGASYNC: one timer asks for the build/deploy result of the open server submission; the token drops answers that arrive after the screen changed.
 let submissionPollTimer=null,submissionPollToken=0;
 const POLL_NOTES={built:'격리 빌드가 완료되었습니다.',build_failed:'빌드가 실패했습니다.',deployed:'Cloud Run 배포를 완료했습니다.',deploy_failed:'배포가 실패했습니다.'};
 const SUBMISSION_POLL_MS=5000,SUBMISSION_POLL_LIMIT_MS=25*60*1000;
 function stopSubmissionPoll(){clearTimeout(submissionPollTimer);submissionPollTimer=null;submissionPollToken+=1;}
 window.addEventListener('pagehide',stopSubmissionPoll);
 let reportRequest=0;
 // GMBOOT: only while the page opens, the questions are sent together (four at a time at most) and each refresh function takes its answer once; drawing and state changes keep their old order.
 const earlyCalls=new Map(),earlyQueue=[];let earlyRunning=0;
 function earlyPump(){while(earlyRunning<4&&earlyQueue.length){const job=earlyQueue.shift();earlyRunning++;call(job.path).then(value=>{earlyRunning--;job.resolve(value);Promise.resolve().then(earlyPump);},error=>{earlyRunning--;job.reject(error);Promise.resolve().then(earlyPump);});}}
 function earlySend(path,front){const promise=new Promise((resolve,reject)=>{const job={path,resolve,reject};if(front)earlyQueue.unshift(job);else earlyQueue.push(job);earlyPump();});earlyCalls.set(path,promise);promise.catch(()=>{});}
 function take(path){const promise=earlyCalls.get(path);if(!promise)return call(path);earlyCalls.delete(path);return promise;}
 const statusPath=cls=>'/api/games/status'+(cls?'?class_id='+encodeURIComponent(cls):''),reportPath=cls=>'/api/games/report?class_id='+encodeURIComponent(cls);
 for(const path of ['/api/essay/classes','/api/games/catalog','/api/games/shares','/api/games/shares/mine','/api/games/usage','/api/games/submissions','/api/games/server-submissions'])earlySend(path);
 try{classes=await take('/api/essay/classes');}catch(e){note(e.message);}
 const select=node('select');select.id='game-class-select';select.setAttribute('aria-label','학급');select.append(new Option(classes.length?'학급 선택':'먼저 학급을 만들어 주세요',''));
 for(const cls of classes){const op=node('option',cls.name);op.value=cls.id;select.append(op);}const requestedClassId=new URLSearchParams(location.search).get('class_id');classId=classes.some(cls=>cls.id===requestedClassId)?requestedClassId:(classes[0]?.id||'');select.value=classId;controls.append(select);
 earlySend(statusPath(classId),true);if(classId)earlySend(reportPath(classId),true);
 select.onchange=async()=>{classId=select.value;reportRequest++;const reportBox=document.getElementById('game-report');if(reportBox)reportBox.replaceChildren(node('p',classId?'학급을 바꾸어 게임별 리포트를 다시 불러옵니다.':'학급을 선택하면 게임별 리포트를 볼 수 있습니다.'));window.GameConsoleUI.closeRoom();const url=new URL(location.href);if(classId)url.searchParams.set('class_id',classId);else url.searchParams.delete('class_id');history.replaceState(null,'',url.pathname+url.search+url.hash);await refreshStatus();};
 const sourceFilter=document.getElementById('game-source-filter');
 const gradeFilter=document.getElementById('game-grade-filter'),subjectFilter=document.getElementById('game-subject-filter'),modeFilter=document.getElementById('game-mode-filter');
 function gameMode(item){return item.content_mode?'content':(['bundled-engine','server'].includes(item.runtime_type)?'together':item.runtime_type==='static'?'browser':'');}
 function browseMatch(item){
  if(gradeFilter.value&&String(item.grade_band||'').trim()!==gradeFilter.value)return false;
  if(subjectFilter.value&&String(item.subject||'').trim()!==subjectFilter.value)return false;
  if(modeFilter.value&&gameMode(item)!==modeFilter.value)return false;
  const query=(searchInput?.value||'').trim().toLowerCase();return !query||[item.title,item.name,item.description,item.category,item.version,item.subject,item.grade_band,...(Array.isArray(item.tags)?item.tags:[])].some(value=>String(value||'').toLowerCase().includes(query));
 }
 function updateMetadataFilters(){
  for(const [select,key,label] of [[gradeFilter,'grade_band','전체 학년'],[subjectFilter,'subject','전체 과목']]){
   const values=[...new Set([...catalog,...shares,...(status.builtin_catalog||[]),...(status.games||[])].map(item=>String(item[key]||'').trim()).filter(Boolean))].sort((a,b)=>a.localeCompare(b,'ko'));
   const previous=select.value;select.replaceChildren(new Option(values.length?label:'등록된 분류 없음',''));
   for(const value of values)select.append(new Option(value,value));select.value=values.includes(previous)?previous:'';select.disabled=!values.length;
  }
 }
 function renderDiscovery(){updateMetadataFilters();renderBuiltinDiscovery();renderCatalog();renderShares();document.getElementById('builtin-section').hidden=!['all','builtin'].includes(sourceFilter.value);document.getElementById('catalog-section').hidden=!['all','catalog'].includes(sourceFilter.value);document.getElementById('shared-section').hidden=!['all','shared'].includes(sourceFilter.value);}
 for(const filter of [sourceFilter,gradeFilter,subjectFilter,modeFilter])filter.onchange=renderDiscovery;
 if(searchBox){const searchLabel=node('label','게임 검색');searchLabel.htmlFor='gameShareSearch';searchInput=node('input');searchInput.type='search';searchInput.id='gameShareSearch';searchInput.placeholder='게임 이름, 설명, 과목, 태그로 검색';searchInput.setAttribute('aria-label','게임 검색');searchInput.oninput=renderDiscovery;searchBox.append(searchLabel,searchInput);}
 async function refreshUsage(early){if(early!==true)earlyCalls.clear();if(!usagePanel)return;try{const usage=await (early===true?take:call)('/api/games/usage');usagePanel.replaceChildren(node('h2','내 게임 저장·다운로드 한도'));usagePanel.append(node('p','게임 저장: '+fmtBytes(usage.storage_bytes)+' / '+fmtBytes(usage.storage_limit_bytes)));usagePanel.append(node('p','오늘(UTC) 다운로드: '+fmtBytes(usage.daily_download_bytes)+' / '+fmtBytes(usage.daily_download_limit_bytes)));if(usage.storage_estimated_for_legacy_installs)usagePanel.append(node('p','기존에 추가한 게임 일부는 패키지 크기 기록이 없어 안전을 위해 최대 패키지 크기로 추정했습니다.'));}catch(e){usagePanel.replaceChildren(node('h2','내 게임 저장·다운로드 한도'),node('p',e.message));}}
 let statusRequest=0;
 async function refreshStatus(early){
  if(early!==true)earlyCalls.clear(); // a refresh the teacher caused: what was asked for before it must not be drawn over it
  const request=++statusRequest,requestedClass=classId;
  window.GameConsoleUI.closeRoom();
  document.getElementById('panel-operation').setAttribute('aria-busy','true');
  grid.replaceChildren(node('p','게임 목록을 불러오는 중입니다.'));
  document.getElementById('active-games').replaceChildren(node('p','게임 방 상태를 불러오는 중입니다.'));
  document.getElementById('active-room-count').textContent='—';
  let next;
  try{next=await (early===true?take:call)(statusPath(requestedClass));}
  catch(e){if(request!==statusRequest)return;note(e.message);next={games:[]};}
  if(request!==statusRequest)return;
  status=next;render();
  document.getElementById('panel-operation').setAttribute('aria-busy','false');
  await refreshUsage(early);
  await refreshGameReport(early);
 }
 document.getElementById('game-status-refresh').onclick=async event=>{const button=event.currentTarget;button.disabled=true;try{await refreshStatus();}finally{button.disabled=false;}};
 const reportKindLabel={verified_results:'서버 확인 학습 기록',sdk_server_checked:'서버 확인 게임 결과(선생님 문항)',sdk_device_report:'게임 점수(학생 기기 보고)',server_checked_answers:'서버 확인 답안 연습 기록',activity_log:'활동 기록(자기 보고)',participation:'참여 기록만',no_records:'결과 자료 없음'};
 const reportTime=value=>value?fmtDate(value):'—';
 const reportCorrect=value=>value===true?'정답':value===false?'오답':'—';
 function reportTable(columns,rows){
  const table=node('table');table.className='game-report-table';
  const head=node('tr');for(const col of columns)head.append(node('th',col.label));
  const thead=node('thead');thead.append(head);table.append(thead);
  const body=node('tbody');
  for(const row of rows){const tr=node('tr');for(const col of columns)tr.append(node('td',col.text(row)));body.append(tr);}
  table.append(body);return table;
 }
 function renderGameReport(box,data){
  box.replaceChildren();
  box.append(node('p',data?.scope_note||''));
  const games=data?.games||[];
  if(!games.length){box.append(node('p','이 학급에는 아직 저장된 게임 기록이 없습니다. 결과가 없다는 뜻이며 조회 오류가 아닙니다.'));return;}
  for(const game of games){
   const card=node('section');card.className='game-report-card';
   card.append(node('h3',game.title||game.game_id));
   card.append(node('p',[game.subject,reportKindLabel[game.record_kind]||game.record_kind].filter(Boolean).join(' · ')));
   if(game.participation){
    const part=game.participation,stateText=part.room_status==='running'?'진행 중':part.room_status==='completed'?'완료':'종료';
    card.append(node('p','게임 방 참여 기록: '+stateText+' · 학급 명부 기준 참여 '+part.joined_count+'명 · 출처: 게임 방 참여 기록(연결 기록이며 학습 결과가 아님)'));
    if(part.students?.length)card.append(reportTable([
     {label:'학생',text:row=>row.name},
     {label:'참여 시각',text:row=>reportTime(row.joined_at)},
     {label:'최근 연결',text:row=>reportTime(row.last_seen_at)},
    ],part.students));
   }
   if(game.server_checked_answers){
    const results=game.server_checked_answers;
    card.append(node('p','서버 정답표와 대조한 답안 · 정답 '+results.correct_count+' / 제출 '+results.answer_count+' · 학생 '+results.student_count+'명 · 직접 풀이 여부는 확인되지 않습니다.'));
    if(results.students?.length)card.append(reportTable([
     {label:'학생',text:row=>row.name},
     {label:'정답 / 제출',text:row=>row.correct_count+' / '+row.answer_count},
     {label:'최근 답안',text:row=>reportTime(row.latest_answer_at)},
    ],results.students));
   }
   if(game.content_results){
    const res=game.content_results;
    card.append(node('p','서버 채점 문항 결과 · 완료/종료 세션 '+res.session_count+'개 · 결과 있는 학생 '+res.student_count+'명 · 출처: 서버 채점 문항 진행 기록'));
    if(res.students?.length)card.append(reportTable([
     {label:'학생',text:row=>row.name},
     {label:'해결 문항',text:row=>row.problems_solved+' / '+row.problems_attempted},
     {label:'획득 점수',text:row=>row.score_total+' / '+row.max_score_total},
     {label:'누적 시도',text:row=>row.attempt_count},
     {label:'최초 시도',text:row=>reportTime(row.first_attempt_at)+' ('+reportCorrect(row.first_attempt_correct)+')'},
     {label:'최근 시도',text:row=>reportTime(row.latest_attempt_at)+' ('+reportCorrect(row.latest_attempt_correct)+')'},
     {label:'최근 기록',text:row=>reportTime(row.latest_result_at)},
    ],res.students));
    else card.append(node('p','완료된 세션에 저장된 학생 결과가 없습니다.'));
   }
   if(game.sdk_results){
    const sdk=game.sdk_results,unit=sdk.server_checked?'짝':'문항';
    card.append(node('p',(sdk.server_checked?'서버 확인 게임 결과'+(sdk.content_set_title?' · 문항 세트 「'+sdk.content_set_title+'」':''):'학생 기기 보고 게임 점수')+' · 결과 있는 학생 '+sdk.student_count+'명 · 최근 판 기준'));
    card.append(reportTable([
     {label:'학생',text:row=>row.name},
     {label:'점수',text:row=>Number.isFinite(row.score)&&Number.isFinite(row.max_score)?row.score+' / '+row.max_score:'—'},
     {label:'맞춘 '+unit,text:row=>Number.isFinite(row.correct)&&Number.isFinite(row.total)?row.correct+' / '+row.total:'—'},
     ...(sdk.server_checked?[{label:'틀린 횟수',text:row=>Number.isFinite(row.mistakes)?row.mistakes+'번':'—'}]:[]),
     {label:'기록 시각',text:row=>reportTime(row.at)},
    ],sdk.students));
   }
   if(game.activity){
    const act=game.activity;
    card.append(node('p','학생 자기 보고 활동 · 이벤트 '+act.event_count+'건 · 학생 '+act.student_count+'명 · 최근 '+(act.latest_event_at?reportTime(act.latest_event_at)+(act.latest_event_type?' ('+act.latest_event_type+')':''):'—')));
    if(act.students?.length)card.append(reportTable([
     {label:'학생',text:row=>row.name},
     {label:'이벤트 수',text:row=>row.event_count},
     {label:'최근 이벤트',text:row=>row.latest_event_at?reportTime(row.latest_event_at)+(row.latest_event_type?' ('+row.latest_event_type+')':''):'—'},
    ],act.students));
   }
   for(const note of game.notes||[])card.append(node('p',note));
   box.append(card);
  }
 }
 async function refreshGameReport(early){
  if(early!==true)earlyCalls.clear();
  const box=document.getElementById('game-report');if(!box)return;
  if(!classId){reportRequest++;box.replaceChildren(node('p','학급을 선택하면 게임별 리포트를 볼 수 있습니다.'));return;}
  const request=++reportRequest,requestedClass=classId;
  box.replaceChildren(node('p','게임별 리포트를 불러오는 중입니다.'));
  let data;
  try{data=await (early===true?take:call)(reportPath(requestedClass));}
  catch(e){if(request!==reportRequest||requestedClass!==classId)return;box.replaceChildren(node('p','게임별 리포트를 불러오지 못했습니다: '+e.message));return;}
  if(request!==reportRequest||requestedClass!==classId)return;
  renderGameReport(box,data);
 }
 document.getElementById('game-report-refresh').onclick=async event=>{const button=event.currentTarget;button.disabled=true;try{await refreshGameReport();}finally{button.disabled=false;}};
 async function refreshShares(early){
  if(early!==true)earlyCalls.clear();
  const get=early===true?take:call;
  try{shares=(await get('/api/games/shares')).shares||[];}catch(e){note(e.message);shares=[];}
  try{myShares=(await get('/api/games/shares/mine')).shares||[];}catch(e){myShares=[];}
  updateMetadataFilters();renderDiscovery();renderShareLists();hallEmit();dataEmit();
 }
 async function refreshSubmissions(early){
  if(early!==true)earlyCalls.clear();
  const get=early===true?take:call;
  try{
   const [staticRes, serverRes] = await Promise.all([
    get('/api/games/submissions').catch(()=>({submissions:[],reviewer:false})),
    get('/api/games/server-submissions').catch(()=>({submissions:[],reviewer:false}))
   ]);
   const staticSubs = staticRes.submissions || [];
   const serverSubs = serverRes.submissions || [];
   submissions = [...serverSubs, ...staticSubs];
   isReviewer = staticRes.reviewer === true || serverRes.reviewer === true;
   if(reviewSection)reviewSection.hidden=!isReviewer;
   if(reportSection)reportSection.hidden=!isReviewer;
   if(isReviewer){
    const reportsCall=call('/api/games/reports');reportsCall.catch(()=>{});
    try{
     const [staticRev, serverRev] = await Promise.all([
      call('/api/games/submissions/review').catch(()=>({submissions:[]})),
      call('/api/games/server-submissions/review').catch(()=>({submissions:[]}))
     ]);
     reviewSubmissions = [...(serverRev.submissions||[]), ...(staticRev.submissions||[])];
    }catch(e){note(e.message);reviewSubmissions=[];}
    try{shareReports=(await reportsCall).reports||[];}catch(e){note(e.message);shareReports=[];}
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
 function openRoomInfo(game){if(!classId||!game.running||!game.room_code)return;showRoom(document.getElementById('game-room-detail'),game,{room_code:game.room_code});window.GameConsoleUI.openRoom(game.title||game.id);}
 async function launchTeacher(game,roomClassId){
  if(game.runtime_type==='server'){
   const ticket=await call('/api/games/server-sessions/ticket',{game_id:game.id,class_id:roomClassId});
   try{sessionStorage.setItem('thinkgrow.serverGameTicket',JSON.stringify({ticket:ticket.ticket,game_id:game.id,class_id:roomClassId}));}
   catch(error){throw Error('브라우저 저장소를 사용할 수 없어 게임 입장 티켓을 전달하지 못했습니다.');}
   location.assign('/game-server-entry.html');
  }
 }
 // Optional "문항 세트" select of a game that lists the "content" permission; options load from the existing content-sets endpoint.
 function contentSetSelect(game,roomClassId){
  if(!Array.isArray(game.sdk_permissions)||!game.sdk_permissions.includes('content'))return null;
  const label=node('label','문항 세트 (선택) ');label.className='content-set-pick';
  const select=document.createElement('select');select.setAttribute('aria-label','문항 세트 (선택)');
  const none=document.createElement('option');none.value='';none.textContent='문항 세트 없이 (게임 기본 문제)';select.append(none);
  label.append(select);
  call('/api/games/content-sets?class_id='+encodeURIComponent(roomClassId)).then(data=>{
   for(const item of data&&data.sets||[]){const option=document.createElement('option');option.value=item.id;option.textContent=(item.title||item.id)+(Number.isInteger(item.question_count)?' ('+item.question_count+'문항)':'');select.append(option);}
  }).catch(()=>{});
  return {label,select};
 }
 const environmentIssue=game=>game.runtime_type==='server'&&game.server_games_enabled!==true?'이 서버에서 서버형 게임 실행(THINKGROW_SERVER_GAMES_ENABLED)이 켜져 있지 않습니다.':'';
 // Room start and stop, shared by the buttons below and by the corridor (same calls, same refresh, same QR dialog).
 async function startRoom(game,roomClassId,contentSetId){
  await call('/api/games/'+encodeURIComponent(game.id)+'/start',{class_id:roomClassId,...(contentSetId?{content_set_id:contentSetId}:{})});await refreshStatus();
  if(classId===roomClassId){const current=(status.games||[]).find(item=>item.id===game.id);if(current)openRoomInfo(current);}
 }
 async function stopRoom(game,roomClassId){await call('/api/games/'+encodeURIComponent(game.id)+'/stop',{class_id:roomClassId});await refreshStatus();note('게임 방을 닫았습니다.');}
 function renderGames(){
  grid.replaceChildren();const activeGrid=document.getElementById('active-games');activeGrid.replaceChildren();
  const available=(status.games||[]).filter(game=>game.is_builtin||game.module_status==='installed');
  const roomClassId=classId;
  for(const game of available){
   const title=game.title||game.id,active=Boolean(roomClassId&&game.running),issue=environmentIssue(game);
   const box=node('section');box.className='card game-tile console-game';box.id='console-game-'+game.id;box.append(gameCover(title));
   const preparing=!active&&!issue&&game.is_builtin&&!game.content_mode&&!['bundled-engine','server'].includes(game.runtime_type)&&!game.studentPath;
   const state=node('span',active?'진행 중':issue?'실행 환경 미설정':preparing?'준비 중':'실행 준비');state.className='game-badge room-state'+(active?' is-live':issue||preparing?' is-blocked':'');box.append(state);
   const heading=node('h3',title);heading.className='game-title';box.append(heading);
   const meta=node('p',[game.is_builtin?'기본 제공':'수업에 추가한 게임',game.content_mode?'문항 활동':(['bundled-engine','server'].includes(game.runtime_type)?'함께 하는 게임':'브라우저 게임'),game.version?'버전 '+game.version:null,active&&Number.isFinite(game.participant_count)?'참여 기록 '+game.participant_count+'명':null].filter(Boolean).join(' · '));meta.className='game-meta';box.append(meta);
   if(active&&game.content_set){const used=node('p','문항 세트: '+(game.content_set.title||'이름 없는 세트')+' · 짝 판정과 점수는 서버가 확인합니다');used.className='game-meta content-set-used';box.append(used);}
   const buttons=node('div');buttons.className='game-actions';box.append(buttons);
   const more=node('details');more.className='game-more';more.append(node('summary','안내 · 추가 관리'));box.append(more);
   if(game.content_mode){
    more.append(node('p','불변 문항 세트를 서버에서 채점합니다. 서술형은 자동 채점에서 제외되며 공식 성적에 반영되지 않습니다.'));
    const manage=node('a','문항 세트 만들기 / 모드 시작');manage.className='button primary';manage.href='/game-content-teacher.html'+(roomClassId?'?class_id='+encodeURIComponent(roomClassId):'');buttons.append(manage);
   }else if(roomClassId){
    if(game.engine_retired){
     buttons.append(node('p','이 게임은 마켓에서 수업에 추가해 쓰도록 바뀌었습니다. 방을 닫은 뒤 마켓에서 수업에 추가해 주세요.'));
    }else if(issue&&!game.content_mode){
     const reason=node('p','실행할 수 없습니다: '+issue);reason.className='empty-state';buttons.append(reason);
     buttons.append(action('실행 환경 다시 확인',async()=>{await refreshStatus();const current=(status.games||[]).find(item=>item.id===game.id);note(current&&!environmentIssue(current)?'실행 환경이 확인되었습니다. 게임 방을 열 수 있습니다.':(current&&environmentIssue(current))||issue);}));
    }else if(active){
     if(game.runtime_type==='server')buttons.append(action('교사용 게임 화면 열기',()=>launchTeacher(game,roomClassId),'primary'));
    }else{
     // A game with the "content" permission may play a teacher's content set; the choice is optional.
     const setSelect=contentSetSelect(game,roomClassId);if(setSelect)buttons.append(setSelect.label);
     buttons.append(action('학급 방 열기 · QR/코드 만들기',async()=>{
     await startRoom(game,roomClassId,setSelect&&setSelect.select.value);
     note('학급 게임 방을 열었습니다. QR 또는 참여 링크를 학생에게 안내해 주세요.');
    },'primary'));}
   }else buttons.append(node('p','게임 방을 만들려면 학급을 선택해 주세요.'));
   if(active&&game.room_code)buttons.append(action('QR · 참여 정보',async()=>{openRoomInfo(game);}));
   // A built-in product game previews like an uploaded game: the teacher's admission ticket opens its content (T5: no Hosting copy).
   if(game.is_builtin&&!game.content_mode&&game.runtime_type!=='bundled-engine'&&String(game.studentPath||'').startsWith('/api/games/'))more.append(action('게임 미리 열기',async()=>{
    const grant=await call('/api/games/'+encodeURIComponent(game.id)+'/content-grant',roomClassId?{class_id:roomClassId}:{});
    if(typeof grant?.path!=='string'||!grant.path.startsWith('/api/games/'+game.id+'/content/g/'))throw Error('서버에서 안전한 게임 미리보기 주소를 확인하지 못했습니다.');
    window.open(grant.path,'_blank','noopener');
   }));
   if(roomClassId){
    if(active&&!game.content_mode&&!game.engine_retired)more.append(action('학급 방 다시 열기 · QR 새로 만들기',async()=>{
     if(!await appConfirm('참여 QR과 코드를 다시 발급할까요? 이전 참여 정보는 더 이상 사용할 수 없습니다.',{okLabel:'다시 발급',danger:true}))return;
     await startRoom(game,roomClassId);
    }));
    if(active)more.append(action('방 닫기',()=>stopRoom(game,roomClassId),'danger-action'));
    more.append(action('학급 연결 해제',async()=>{await call('/api/games/'+encodeURIComponent(game.id)+'/release',{class_id:roomClassId});await refreshStatus();note('학급 연결을 해제했습니다. 다음 시작에서 다른 학급을 선택할 수 있습니다.');},'danger-action'));
    if(Number.isInteger(game.sdk_major)){
     const sdkResults=node('div');sdkResults.setAttribute('aria-live','polite');sdkResults.className='sdk-results';
     more.append(action('게임 결과 새로 보기',async()=>{
      const data=await call('/api/games/'+encodeURIComponent(game.id)+'/sdk-results?class_id='+encodeURIComponent(roomClassId));
      // With a teacher content set the server checked every pair and computed the score; otherwise the device reported it.
      const checked=data.score_source==='server_checked_content',unit=checked?'짝':'문항';
      sdkResults.replaceChildren(node('p',checked
       ?'문항 세트 「'+(data.content_set?.title||'')+'」 결과입니다. 짝 판정과 점수는 서버가 확인했습니다. 공식 평가 성적이 아닙니다.'
       :'학생 기기에서 보고한 게임 결과입니다. 공식 평가 성적이 아닙니다.'));
      for(const item of data.results||[]){
       const done=item.status==='finished';
       const points=done&&Number.isFinite(item.score)&&Number.isFinite(item.max_score)?item.score+'/'+item.max_score+'점':'점수 없음';
       const counts=done&&Number.isFinite(item.correct)&&Number.isFinite(item.total)?unit+' '+item.correct+'/'+item.total:unit+' 기록 없음';
       const misses=checked&&done&&Number.isFinite(item.mistakes)?' · 틀림 '+item.mistakes+'번':'';
       const percent=Number.isFinite(item.progress)?' '+Math.round(item.progress*100)+'%':'';
       sdkResults.append(node('p',item.name+' · '+points+' · '+counts+misses+' · '+(done?'완료':'진행 중'+percent)));
      }
      if(!data.results?.length)sdkResults.append(node('p','현재 방에 저장된 결과가 없습니다.'));
     }),sdkResults);
    }
   }
   (active?activeGrid:grid).append(box);
  }
  const activeCount=activeGrid.childElementCount;document.getElementById('active-room-count').textContent=activeCount+'개';
  if(!activeCount){const empty=node('p',roomClassId?'열린 게임 방이 없습니다. 아래에서 게임 방을 열어 주세요.':'학급을 선택하면 해당 학급의 열린 방을 확인할 수 있습니다.');empty.className='empty-state';activeGrid.append(empty);}
  if(!grid.childElementCount)grid.append(node('p',available.length?'사용 가능한 게임은 위의 열린 방에서 운영 중입니다.':'아직 실행할 수 있는 게임이 없습니다. 마켓플레이스나 게임 탐색에서 게임을 담아 주세요.'));
 }
 // Install, add, restore: the list buttons and the collage lightbox call the same three functions.
 async function installFromCatalog(item){await call('/api/games/install',{catalog_id:item.id});await refreshStatus();note(item.name+' 수업에 추가했습니다.');}
 async function addToLibrary(game){await call('/api/games/'+encodeURIComponent(game.id)+'/library-add',{});note('게임 관제실에 담았습니다. 수업 운영에서 학급 방을 열 수 있습니다.');await refreshStatus();}
 async function restoreGame(game){if(!await appConfirm('이전 버전으로 복원할까요? 현재 버전은 복구할 수 있도록 보존됩니다.',{okLabel:'복원'}))return;const prefix=game.runtime_type==='server'?'/api/games/server-submissions/':'/api/games/';await call(prefix+encodeURIComponent(game.id)+'/rollback',{target_version:game.previous_version});await refreshStatus();note('이전 버전으로 복원했습니다.');}
 function renderBuiltinDiscovery(){
  const target=document.getElementById('builtin-catalog');target.replaceChildren();
  const builtins=status.builtin_catalog||(status.games||[]).filter(item=>item.is_builtin).map(item=>({...item,in_library:true}));
  for(const game of builtins.filter(item=>browseMatch(item))){
   const box=gameCard(game.title||game.id);box.append(node('p',game.description||(game.content_mode?'교사가 준비한 문항으로 진행하는 활동입니다.':(['bundled-engine','server'].includes(game.runtime_type)?'학급 방을 열고 함께 하는 게임입니다.':'브라우저에서 실행하는 기본 제공 게임입니다.'))));
   const state=node('p',game.in_library?'게임 관제실에 담겨 있습니다.':'아직 게임 관제실에 담지 않았습니다.');state.className='game-meta';box.append(state);
   if(game.in_library){
    box.append(action('수업에서 사용',async()=>{window.GameConsoleUI.activate('operation',true);document.getElementById('console-game-'+game.id)?.scrollIntoView({block:'center'});}));
    box.append(action('관제실에서 빼기',async()=>{
     if(!await appConfirm('「'+(game.title||game.id)+'」을(를) 게임 관제실에서 뺄까요? 마켓플레이스에서 다시 담을 수 있습니다.',{okLabel:'빼기'}))return;
     await call('/api/games/'+encodeURIComponent(game.id)+'/library-remove',{});note('게임 관제실에서 뺐습니다.');await refreshStatus();
    }));
   }else{
    box.append(action('관제실에 담기',()=>addToLibrary(game)));
    const market=node('a','마켓플레이스에서 보기');market.href='/marketplace.html';box.append(market);
   }
   target.append(box);
  }
  if(!target.childElementCount)target.append(node('p','검색 조건에 맞는 기본 제공 게임이 없습니다.'));
 }
 function renderCatalog(){
  catalogGrid.replaceChildren();installedGrid.replaceChildren();
  const owned=new Map((status.games||[]).filter(g=>!g.is_builtin).map(g=>[g.source_module_id||g.id,g]));
  for(const game of (status.games||[]).filter(g=>!g.is_builtin)){
   const box=gameCard(game.title||game.id);box.append(node('p','상태: '+(game.module_status||'확인 필요')+(game.version?' · 버전 '+game.version:'')));
   const pointer=isPointerInstall(game);
   if(pointer){
    const line=node('p',versionSummary(game));line.className='game-meta version-line';box.append(line);
    if(game.follow==='pinned'&&game.latest_version&&game.latest_version!==game.pinned_version){const fresh=node('p','새 버전 '+game.latest_version+'이 있습니다.');fresh.className='game-meta version-new';box.append(fresh);}
   }
   if(game.legacy_private)box.append(node('p','예전 방식으로 추가한 게임(내 계정 전용 사본)'));
   if(game.module_status==='installed'&&!game.is_builtin)box.append(node('p',game.shared?(pointer?'공유 받은 게임입니다. 승인된 공용 파일을 함께 씁니다.':'공유 받은 게임입니다. 내 계정의 독립된 사본으로 저장되어 있습니다.'):'수업에 추가된 게임입니다. 학급 방을 열어 학생에게 QR을 나눠 줄 수 있습니다.'));
   if(pointer){const manager=versionPanel(game,refreshStatus);box.append(manager.toggle,manager.panel);}
   if(game.has_rollback&&game.previous_version){box.append(action('이전 버전으로 복원 · '+game.previous_version,()=>restoreGame(game)));}
   if(game.module_status==='installed'&&!game.is_builtin)box.append(action('수업에 추가한 게임 제거',async()=>{
    if(!await appConfirm(game.shared?'내 계정의 공유 사본을 수업에 추가한 게임 목록에서 제거할까요? 공유 자료와 다른 교사가 수업에 추가한 게임은 삭제되지 않습니다.':'내 계정의 사본을 수업에 추가한 게임 목록에서 제거할까요? 복원용 기록은 서버에 보존됩니다.',{okLabel:'제거',danger:true}))return;
    await call('/api/games/'+encodeURIComponent(game.id)+'/uninstall',{keep_data:true});await refreshStatus();await refreshShares();note('수업에 추가한 게임 목록에서 제거했습니다. 공유 자료와 다른 교사가 수업에 추가한 게임은 유지됩니다.');
   }));
   installedGrid.append(box);
  }
  if(!installedGrid.childElementCount)installedGrid.append(node('p','아직 수업에 추가된 게임 모듈이 없습니다. 게임 탐색의 승인 카탈로그에서 추가할 수 있습니다.'));
  for(const item of catalog.filter(browseMatch)){
   const box=gameCard(item.name||item.id);
   box.append(node('p',[item.category,item.version?'버전 '+item.version:null,item.author].filter(Boolean).join(' · ')));
   box.append(node('p',item.description||''));
   const current=owned.get(item.id);if(current)box.append(node('p','수업 추가 상태: '+(current.module_status||'확인 필요')+(current.version?' · '+current.version:'')));
   const allowed=item.can_install===true&&item.requires_operator_approval!==true&&item.runtime_type==='static';
   if(current?.module_status==='installed')box.append(node('p','이미 수업에 추가되어 있습니다.'));
   else if(!allowed)box.append(node('p',item.unavailable_reason||(item.requires_operator_approval?'운영자 확인 후 이용할 수 있습니다.':'현재 온라인에서 수업에 추가할 수 없는 항목입니다.')));
   else box.append(action(current?'카탈로그에서 다시 수업에 추가':'수업에 추가',()=>installFromCatalog(item)));
   catalogGrid.append(box);
  }
  if(!catalogGrid.childElementCount)catalogGrid.append(node('p',catalog.length?'검색 조건에 맞는 승인된 게임이 없습니다.':'현재 제공되는 승인 카탈로그가 없습니다.'));
 }
 function renderPublish(){
  sharePublish.replaceChildren();
  const owned=(status.games||[]).filter(g=>!g.is_builtin&&g.module_status==='installed'&&g.runtime_type==='static');
  if(!owned.length){sharePublish.append(node('p','현재 계정에 수업에 추가한 게임 중 공유할 수 있는 게임이 없습니다. 승인된 카탈로그에서 정적 게임을 먼저 수업에 추가해 주세요.'));return;}
  const shareSelect=node('select');shareSelect.id='shareGameSelect';shareSelect.setAttribute('aria-label','공유할 게임');
  shareSelect.append(new Option('공유할 게임 선택',''));
  for(const game of owned){const op=node('option',(game.title||game.id)+' · 버전 '+(game.version||'정보 없음'));op.value=game.id;shareSelect.append(op);}
  const descInput=node('input');descInput.type='text';descInput.id='shareGameDescription';descInput.placeholder='매니페스트 설명을 바꾸려면 입력(선택)';
  descInput.setAttribute('aria-label','공유 설명 (선택)');
  const tagsInput=node('input');tagsInput.type='text';tagsInput.id='shareGameTags';tagsInput.placeholder='태그(쉼표 구분, 최대 10개 · 선택) 예: 곱셈, 4학년';
  tagsInput.setAttribute('aria-label','태그 (쉼표 구분, 선택)');
  const subjectInput=node('input');subjectInput.type='text';subjectInput.id='shareGameSubject';subjectInput.placeholder='과목(선택) 예: 수학';
  subjectInput.setAttribute('aria-label','과목 (선택)');
  const gradeInput=node('input');gradeInput.type='text';gradeInput.id='shareGameGrade';gradeInput.placeholder='학년(선택) 예: 4학년';
  gradeInput.setAttribute('aria-label','학년 (선택)');
  const rights=checkbox('shareGameRightsAck','이 게임을 공유할 권리가 있으며, 필요한 학교·기관 절차를 제가 확인했습니다.');
  const privacy=checkbox('shareGamePrivacyAck','학생 이름·답안·성적·학급 자료·교사 이메일 등 개인정보나 학생자료가 패키지에 포함되어 있지 않습니다.');
  sharePublish.append(shareSelect,node('p','공유 설명과 태그는 마켓플레이스 검색에 사용됩니다. 비워 두면 매니페스트 값이 그대로 쓰입니다.'),descInput,tagsInput,subjectInput,gradeInput,rights.label,privacy.label);
  // MKCOVER: optional cover picture; it is sent after the share exists and never decides the share.
  const gameCover=window.MarketCover?window.MarketCover.field(sharePublish,{getRow:()=>{
   const picked=owned.find(game=>game.id===shareSelect.value);
   return {type:'game',title:(picked&&picked.title)||'',subject:subjectInput.value.trim(),grade_band:gradeInput.value.trim()};}}):null;
  sharePublish.append(node('p','게시 대상: 로그인한 다른 교사. 이용 범위: 받는 교사가 자기 학급 수업에서 복사·수정·사용할 수 있는 비독점 허용이며 외부 재배포·판매는 포함하지 않습니다. 플랫폼은 권리나 학교 승인을 인증하지 않고, 게시자의 확인 기록만 남깁니다.'));
  sharePublish.append(action('선택한 게임을 자료실에 게시',async()=>{
   if(!shareSelect.value)throw Error('공유할 게임을 선택해 주세요.');
   if(!rights.input.checked||!privacy.input.checked)throw Error('공유 권리와 개인정보·학생자료 없음 확인이 모두 필요합니다.');
   const tags=tagsInput.value.split(',').map(v=>v.trim()).filter(Boolean);
   if(tags.length>10)throw Error('태그는 10개까지 입력할 수 있습니다.');
   const result=await call('/api/games/shares/publish',{module_id:shareSelect.value,rights_confirmed:true,privacy_reviewed:true,
    description:descInput.value.trim(),tags,subject:subjectInput.value.trim(),grade_band:gradeInput.value.trim()});
   const coverOutcome=gameCover?await gameCover.upload('game',result.id):{status:'none'};
   await refreshShares();
   const publishedText=(result.already_published?'이미 게시된 스냅샷입니다: ':'게임 자료실에 게시했습니다: ')+(result.title||'');
   note(window.MarketCover?window.MarketCover.sharedMessage(publishedText,coverOutcome):publishedText);
  }));
 }
 function renderShares(){
  sharedGrid.replaceChildren();
  const installedShares=new Set((status.games||[]).filter(g=>g.module_status==='installed').map(g=>g.shared_share_id).filter(Boolean));
  const visible=shares.filter(browseMatch);
  for(const item of visible){
   const box=gameCard(item.title||'제목 없음');
   box.append(node('p',[item.category,'버전 '+(item.version||'정보 없음'),item.published_at?'게시 '+fmtDate(item.published_at):null].filter(Boolean).join(' · ')));
   if(item.description)box.append(node('p',item.description));
   const verification=node('details');verification.className='console-help';verification.append(node('summary','검증 요약'),node('p','검증: 정적 ZIP 구조·매니페스트·SHA-256 해시 확인 · '+sourceText(item.source_type)+' · '+signatureText(item.signature_status)+' · 파일 '+(item.file_count??'?')+'개 · '+fmtBytes(item.package_bytes)));box.append(verification);box.append(node('p',localCompatText(item.local_compat)));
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
    if(!await appConfirm('이 게임의 공유를 철회할까요? 원본·감사 기록·이미 복사한 다른 교사가 수업에 추가한 게임은 삭제되지 않습니다.',{okLabel:'공유 철회',danger:true}))return;
    await call('/api/games/shares/withdraw',{id:item.id});await refreshShares();note('공유를 철회했습니다. 이미 수업에 추가한 게임은 유지됩니다.');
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
  box.append(action('상세 닫기',async()=>{activeDetail=null;shareDetailBox.replaceChildren();searchInput?.focus?.();}));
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
  if(installed){box.append(node('p','이미 수업에 추가되어 있습니다.'));}
  else if(item.is_owner){box.append(node('p','내가 게시한 게임입니다. 수업에 추가한 게임 목록에는 이미 원본이 있습니다.'));}
  else if(!item.is_owner){
   const ack=checkbox('shareInstallAck','위 패키지 구성과 검증 결과를 확인했으며, 수업에 추가합니다.');
   box.append(ack.label);
   const install=action('확인한 게임을 수업에 추가',async()=>{
    if(!ack.input.checked)throw Error('상세 내용과 검증 결과를 확인한 뒤 복사 확인을 선택해 주세요.');
    const result=await call('/api/games/shares/'+encodeURIComponent(item.id)+'/install',{reviewed:true});
    await refreshStatus();await refreshShares();
    note(result.already_installed?'이미 수업에 추가되어 있습니다.':'공유 게임을 수업에 추가했습니다.');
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
  shareDetailBox.scrollIntoView({block:'start'});
 }
 function mountSubmissionForm(){
  if(!submissionForm)return;
  submissionForm.replaceChildren();
  let packageType = 'static';
  let packageVisibility = 'private';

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

  const visContainer = node('div');
  visContainer.className = 'submission-visibility-select';
  visContainer.style.cssText = 'margin-bottom:14px;padding:12px;background:#f8fafc;border-radius:8px;border:1px solid #e2e8f0;';
  const visTitle = node('h4', '공개 범위');
  visTitle.style.cssText = 'margin:0 0 8px 0;font-size:14px;font-weight:600;';
  const visOptions = node('div');
  visOptions.style.cssText = 'display:flex;gap:20px;align-items:center;margin-bottom:8px;font-size:14px;';
  const lblPublic = node('label');
  const radPublic = node('input'); radPublic.type = 'radio'; radPublic.name = 'pkgVisibility'; radPublic.value = 'public';
  lblPublic.append(radPublic, ' 마켓플레이스 공개');
  const lblPrivate = node('label');
  const radPrivate = node('input'); radPrivate.type = 'radio'; radPrivate.name = 'pkgVisibility'; radPrivate.value = 'private'; radPrivate.checked = true;
  lblPrivate.append(radPrivate, ' 비공개 (기본값 · 제출자·권한 있는 검토자만 열람)');
  visOptions.append(lblPublic, lblPrivate);

  const visDesc = node('p', '비공개: 제출자 본인 및 권한 있는 승인 검토자(검토 목적)만 볼 수 있으며, 다른 교사에게는 검색·조회·다운로드가 차단됩니다. (학교 전체 또는 링크 공유 불가)');
  visDesc.style.cssText = 'margin:0;font-size:12px;color:#475569;line-height:1.5;';
  visContainer.append(visTitle, visOptions, visDesc);
  submissionForm.append(visContainer);

  const fileLabel=node('label','정적 게임 ZIP 선택 ');
  const fileInput=node('input');fileInput.type='file';fileInput.accept='.zip,application/zip';fileInput.id='gameSubmissionFile';
  fileLabel.append(fileInput);submissionForm.append(fileLabel);

  radStatic.onchange = () => { packageType = 'static'; fileLabel.firstChild.textContent = '정적 게임 ZIP 선택 '; submissionFile=null; submissionPreview=null; fileInput.value=''; renderInspect(); };
  radServer.onchange = () => { packageType = 'server'; fileLabel.firstChild.textContent = '서버형 게임 ZIP 선택 (manifest.json, package-lock.json 등 포함) '; submissionFile=null; submissionPreview=null; fileInput.value=''; renderInspect(); };

  radPublic.onchange = () => {
    packageVisibility = 'public';
    visDesc.textContent = '마켓플레이스 공개: 필수 검토 및 승인 절차를 통과한 뒤 ThinkGrow 교사 마켓플레이스에 게시되어 다른 교사들이 검색·조회·다운로드하여 수업에 재사용할 수 있습니다.';
    rights.input.checked = false;
    rights.label.style.display = 'flex';
  };
  radPrivate.onchange = () => {
    packageVisibility = 'private';
    visDesc.textContent = '비공개: 제출자 본인 및 권한 있는 승인 검토자(검토 목적)만 볼 수 있으며, 다른 교사에게는 검색·조회·다운로드가 차단됩니다. (학교 전체 또는 링크 공유 불가)';
    rights.input.checked = false;
    rights.label.style.display = 'none';
  };

  const preview=node('div');preview.id='submission-inspect-result';submissionForm.append(preview);
  const privacy=checkbox('submissionPrivacyAck','이 ZIP에는 학생 이름·답안·성적·학급 자료가 포함되어 있지 않음을 확인합니다. (필수)');
  submissionForm.append(privacy.label);

  const rights=checkbox('submissionRightsAck','이 게임의 교육 자료 및 코드를 다른 교사와 공유하고 배포할 수 있는 정당한 권리가 있음을 확인합니다. (공개 제출 필수)');
  rights.label.style.display = 'none';
  submissionForm.append(rights.label);

  const submit=action('검토 요청 제출',async()=>{
   if(!submissionPreview||!submissionFile)throw Error('먼저 ZIP을 선택하고 검사를 통과해 주세요.');
   if(!privacy.input.checked)throw Error('학생 자료가 포함되지 않았다는 확인이 필요합니다.');
   if(packageVisibility==='public'&&!rights.input.checked){
     throw Error('마켓플레이스 공개 제출에는 자료 공유 권리 확인이 필요합니다.');
   }
   const endpoint = packageType === 'server' ? '/api/games/server-submissions' : '/api/games/submissions';
   const result=await call(endpoint,{
     package_base64:submissionFile,
     privacy_confirmed:true,
     rights_confirmed:packageVisibility==='public'?rights.input.checked:false,
     visibility:packageVisibility,
     package_type:packageType,
   });
   submissionFile=null;submissionPreview=null;fileInput.value='';privacy.input.checked=false;rights.input.checked=false;preview.replaceChildren();
   await refreshSubmissions();
   const noticeMsg = packageVisibility==='public'
     ? '검토 요청을 제출했습니다. 필수 검토 및 승인 절차가 완료된 후 마켓플레이스에 공개됩니다 (제출 완료는 게시 완료가 아닙니다).'
     : '비공개 제출을 완료했습니다. 검토 완료 후 본인 계정에서만 승인 완료 상태로 이용할 수 있습니다.';
   note(noticeMsg);
   packageVisibility='private';radPrivate.checked=true;radPublic.checked=false;
   visDesc.textContent='비공개: 제출자 본인 및 권한 있는 승인 검토자(검토 목적)만 볼 수 있으며, 다른 교사에게는 검색·조회·다운로드가 차단됩니다. (학교 전체 또는 링크 공유 불가)';
   rights.label.style.display='none';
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
     preview.append(requestedBox(m,item));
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
     preview.append(node('p',localCompatText(item.local_compat)));
   }
   preview.append(node('p','검토 및 빌드 승인 전에는 수업에 추가하거나 실행할 수 없습니다.'));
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
   const badge = submissionStatusBadge(item);
   const box=node('section');box.className='card';box.append(node('h3',(item.runtime_type==='server'?'[서버형] ':'')+ (item.title||'제목 없음')));
   const visText = item.visibility === 'public' ? '공개 범위: 마켓플레이스 공개' : '공개 범위: 비공개 (제출자·권한 있는 검토자만 열람)';
   box.append(node('p',[badge.text, visText, '버전 '+(item.version||'정보 없음'),'제출 '+fmtDate(item.created_at)].filter(Boolean).join(' · ')));
   box.append(node('p','ZIP 해시: '+(item.package_hash||'정보 없음')+' · '+fmtBytes(item.package_bytes)));
   if(item.rejection_reason)box.append(node('p','거절 사유: '+item.rejection_reason));
   if(item.revoke_reason)box.append(node('p','승인 철회 사유: '+item.revoke_reason));
   box.append(action('제출 상세와 검증 결과 보기',async()=>{await openSubmissionDetail(item.id);}));
   if(badge.state === 'published') {
     box.append(node('p','마켓플레이스에 정상 게시 중입니다. 교사 마켓플레이스에서 검색·다운로드할 수 있습니다.'));
   } else if(badge.state === 'private_approved') {
     box.append(node('p','비공개로 승인이 완료되었습니다. 제출자 계정에 수업에 추가하여 사용할 수 있습니다.'));
   } else if(badge.state === 'withdrawn') {
     box.append(node('p','마켓플레이스 게시가 철회되었습니다. 신규 검색 및 다운로드가 차단되었습니다.'));
   } else if(badge.state === 'pending_review') {
     box.append(node('p','독립 검토 대기 중입니다. 승인 전에는 마켓플레이스에 노출되지 않으며 수업에 추가할 수 없습니다.'));
   } else if(badge.state === 'pending_build') {
     box.append(node('p','검토 통과 후 격리 샌드박스 빌드 대기 중입니다.'));
   } else if(badge.state === 'pending_approval') {
     box.append(node('p','빌드가 완료되어 불변 버전 최종 승인을 기다리고 있습니다.'));
   } else if(badge.state === 'build_failed') {
     box.append(node('p','격리 빌드에 실패했습니다. 검토자가 다시 빌드할 수 있습니다.'));
   } else if(badge.state === 'pending_deploy' && item.status === 'deploying') {
     box.append(node('p','전용 격리 런타임을 만드는 중입니다. 잠시 후 상태가 바뀝니다.'));
   } else if(badge.state === 'pending_deploy') {
     box.append(node('p','불변 버전 승인 완료. 전용 격리 런타임 배포를 대기하고 있습니다 (격리 인프라 검증 전 게시 불가).'));
   } else if(badge.state === 'deploy_failed') {
     box.append(node('p','격리 런타임 배포에 실패했습니다.'));
   } else if(badge.state === 'rejected') {
     box.append(node('p','거절된 제출은 수업에 추가하거나 게시할 수 없습니다. 사유를 확인하고 새 패키지를 제출해 주세요.'));
   }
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
     box.append(action('게시 중단으로 처리',async()=>{if(!await appConfirm('새 조회와 추가를 막고 게시 중단 기록을 남길까요?',{okLabel:'게시 중단',danger:true}))return;await call('/api/games/reports/'+encodeURIComponent(item.id)+'/review',{decision:'withdrawn',note:String(memo.value||'').trim()});await refreshSubmissions();await refreshShares();note('신고 검토와 게시 중단을 기록했습니다. 이미 수업에 추가한 게임은 유지됩니다.');}));
    }else if(item.review_note)box.append(node('p','검토 메모: '+item.review_note));
    reportGrid.append(box);
   }
   if(!shareReports.length)reportGrid.append(node('p','접수된 공유 게임 신고가 없습니다.'));
  }
 async function openSubmissionDetail(id){
  stopSubmissionPoll();
  submissionDetailBox.replaceChildren(node('p','제출 상세를 불러오는 중입니다.'));
  try{
    if(String(id).startsWith('sub-srv-')){
      activeSubmission=await call('/api/games/server-submissions/'+encodeURIComponent(id));
    } else {
      activeSubmission=await call('/api/games/submissions/'+encodeURIComponent(id));
    }
  }catch(e){submissionDetailBox.replaceChildren(node('p',e.message));return;}
  renderSubmissionDetail();
  scheduleSubmissionPoll(activeSubmission,Date.now());
 }
 function scheduleSubmissionPoll(item,startedAt){
  stopSubmissionPoll();
  if(!item||item.runtime_type!=='server'||!item.reviewer_view)return;
  const kind=item.status==='building'?'build-status':item.status==='deploying'?'deploy-status':'';
  if(!kind)return;
  const token=submissionPollToken,id=item.id,status=item.status;
  submissionPollTimer=setTimeout(async()=>{
   submissionPollTimer=null;
   if(token!==submissionPollToken||!submissionDetailBox.isConnected)return;
   if(Date.now()-startedAt>SUBMISSION_POLL_LIMIT_MS){note('확인 시간이 지났습니다. 새로 고침해 주세요.');return;}
   let next;
   try{next=await call('/api/games/server-submissions/'+encodeURIComponent(id)+'/'+kind,{});}
   catch(e){if(token===submissionPollToken)note(e.message);return;}
   if(token!==submissionPollToken)return;
   if(next.status!==status){
    await refreshSubmissions();await openSubmissionDetail(id);
    if(POLL_NOTES[next.status])note(POLL_NOTES[next.status]);
    return;
   }
   activeSubmission=next;
   const line=submissionDetailBox.querySelector('[data-poll-status]');
   if(line)line.textContent=pollStatusText(next);
   scheduleSubmissionPoll(next,startedAt);
  },SUBMISSION_POLL_MS);
 }
 function pollStatusText(item){
  if(item.status==='deploying')return '격리 Cloud Run 서비스를 만드는 중입니다.';
  return '격리 샌드박스에서 빌드 중입니다(Cloud Build 상태: '+(item.build_progress||'확인 중')+').';
 }
 function renderSubmissionDetail(){
  submissionDetailBox.replaceChildren();
  const item=activeSubmission;if(!item)return;
  const isServer = item.runtime_type === 'server';
  const pkg=item.package||{},manifest=pkg.manifest||item.manifest||{},verification=pkg.verification||{};
  const box=node('section');box.className='card';
  const badge = submissionStatusBadge(item);
  box.append(node('h3','제출 상세 · '+(isServer?'[서버형 컨테이너] ':'')+(item.title||'')));
  const visDetailText = item.visibility === 'public' ? '공개 범위: 마켓플레이스 공개' : '공개 범위: 비공개 (제출자·권한 있는 검토자만 열람 · 검토 목적)';
  box.append(node('p',[badge.text, visDetailText, '버전 '+(item.version||''),'제출 '+fmtDate(item.created_at),'검토 '+fmtDate(item.reviewed_at||item.review?.reviewed_at)].filter(Boolean).join(' · ')));
  box.append(node('p','ZIP SHA-256: '+(item.package_hash||'정보 없음')+' · 정규화 콘텐츠 해시: '+(item.content_hash||'정보 없음')));

  if(!isServer)box.append(node('p','서명 검증과 검토자 승인은 서로 다른 출처이며, 서명이 검토 승인을 대신하지 않습니다.'));
  if(isServer){
    const rt = manifest.runtime || {};
    const res = manifest.resources || {};
    box.append(node('p',`런타임 엔진: ${rt.engine||'node:20'} (포트: ${rt.port||8080}) · 진입점: ${rt.entrypoint||'node server.js'}`));
    box.append(node('p',`자원 할당 한도: CPU ${res.cpu||'1.0'}, RAM ${res.memory||'512Mi'}, 요청 타임아웃 ${res.timeout_seconds||300}초, 최대 인스턴스 ${res.max_instances||2}개`));
    box.append(requestedBox(manifest,item));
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
    box.append(node('p',localCompatText(item.local_compat)));
  }

  if(item.rejection_reason||item.review?.reason)box.append(node('p','거절 사유: '+(item.rejection_reason||item.review?.reason)));
  if(item.revoke_reason||item.revocation?.reason)box.append(node('p','승인 철회 사유: '+(item.revoke_reason||item.revocation?.reason)));

  // Actions for Server Games
  if(isServer){
    if(item.reviewer_view && item.status==='pending_review' && !item.is_owner){
      box.append(node('h4','독립 검토 결정'));
      box.append(node('p',requestedSummary(manifest)));
      box.append(action('이 제출의 빌드 승인',async()=>{
        if(!await appConfirm('정적 검사 및 매니페스트를 확인했습니까? 제한된 빌드 단계로 진행합니다.',{okLabel:'빌드 승인'}))return;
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

    if(item.reviewer_view && (item.status==='pending_build' || item.status==='build_failed')){
      box.append(node('h4','격리 샌드박스 빌드'));
      if(item.status==='build_failed')box.append(node('p','지난 빌드 실패 사유: '+(item.build?.error_code||'확인 필요')));
      box.append(action(item.status==='build_failed'?'빌드 다시 실행':'제한된 환경에서 컨테이너 빌드 실행',async()=>{
        note('빌드를 시작합니다. 빌더 격리 환경을 검증 중입니다...');
        await call('/api/games/server-submissions/'+encodeURIComponent(item.id)+'/build',{});
        await refreshSubmissions();await openSubmissionDetail(item.id);note('빌드를 시작했습니다. 보통 2~3분 걸립니다. 이 화면에서 자동으로 확인합니다.');
      }));
    }

    if(item.reviewer_view && item.status==='building'){
      box.append(node('h4','격리 샌드박스 빌드'));
      const line=node('p',pollStatusText(item));line.dataset.pollStatus='1';box.append(line);
    }

    if(item.reviewer_view && item.status==='built' && !item.is_owner){
      box.append(node('h4','불변 버전 승인'));
      box.append(node('p',requestedSummary(manifest)));
      box.append(action('빌드 아티팩트 및 불변 해시 최종 승인',async()=>{
        if(!await appConfirm('빌드된 이미지 다이제스트와 매니페스트를 승인할까요?',{okLabel:'최종 승인'}))return;
        await call('/api/games/server-submissions/'+encodeURIComponent(item.id)+'/approve',{});
        await refreshSubmissions();await openSubmissionDetail(item.id);note('불변 버전을 승인했습니다.');
      }));
    }

    if(item.reviewer_view && (item.status==='approved' || item.status==='deploy_failed')){
      box.append(node('h4','운영자 격리 배포'));
      if(item.status==='deploy_failed')box.append(node('p','지난 배포 실패 코드: '+(item.deployment_error?.code||'확인 필요')));
      box.append(action(item.status==='deploy_failed'?'배포 다시 실행':'격리된 Cloud Run 샌드박스에 배포',async()=>{
        if(!await appConfirm('서버형 게임 전용 Cloud Run 서비스로 배포할까요?',{okLabel:'배포'}))return;
        const res=await call('/api/games/server-submissions/'+encodeURIComponent(item.id)+'/deploy',{});
        await refreshSubmissions();await openSubmissionDetail(item.id);
        note(res.status==='deployed'?'Cloud Run 배포를 완료했습니다.':'배포를 시작했습니다. 보통 1~2분 걸립니다. 이 화면에서 자동으로 확인합니다.');
      }));
    }

    if(item.reviewer_view && item.status==='deploying'){
      box.append(node('h4','운영자 격리 배포'));
      const line=node('p',pollStatusText(item));line.dataset.pollStatus='1';box.append(line);
    }

    if(item.reviewer_view && (item.status==='approved'||item.status==='deployed') && !item.is_owner){
      box.append(node('h4','승인/배포 철회'));
      const reason=node('textarea');reason.placeholder='철회 사유를 입력해 주세요.';reason.rows=2;box.append(reason);
      box.append(action('이 제출의 승인/배포 철회',async()=>{
        if(!String(reason.value||'').trim())throw Error('철회 사유를 입력해 주세요.');
        if(!await appConfirm('승인 및 배포를 철회할까요?',{okLabel:'철회',danger:true}))return;
        await call('/api/games/server-submissions/'+encodeURIComponent(item.id)+'/revoke',{reason:String(reason.value).trim()});
        await refreshSubmissions();await openSubmissionDetail(item.id);note('승인/배포를 철회했습니다.');
      }));
    }

    if(item.is_owner && item.status==='deployed'){
      box.append(node('h4','내 수업에 추가'));
      const ack=checkbox('serverInstallAck','배포된 서버형 게임의 검증 결과를 확인했으며 수업에 추가합니다.');
      box.append(ack.label);
      // GAME-V4b: making the game server takes 30~90 seconds. Show that it is working, keep the button
      // locked meanwhile, and on a failure show the reason with a retry (the same install request again;
      // the server answers "already installed" when the first one actually finished).
      const installBtn=node('button','배포된 게임을 수업에 추가');installBtn.type='button';
      const retryBtn=node('button','다시 시도');retryBtn.type='button';retryBtn.hidden=true;retryBtn.className='server-install-retry';
      const installProgress=node('p');installProgress.className='server-install-progress';
      installProgress.setAttribute('role','status');installProgress.setAttribute('aria-live','polite');installProgress.hidden=true;
      let installing=false;
      const runInstall=async()=>{
        if(installing)return;
        if(!ack.input.checked){note('확인을 선택해 주세요.');return;}
        installing=true;installBtn.disabled=true;retryBtn.disabled=true;retryBtn.hidden=true;
        installProgress.hidden=false;installProgress.className='server-install-progress busy';
        installProgress.textContent='게임 서버를 준비하는 중입니다. 1분쯤 걸립니다.';
        try{
          await call('/api/games/server-submissions/'+encodeURIComponent(item.id)+'/install',{});
          installProgress.hidden=true;installProgress.className='server-install-progress';
          await refreshStatus();await refreshSubmissions();note('내 계정에 서버형 게임을 성공적으로 수업에 추가했습니다.');
        }catch(e){
          installProgress.className='server-install-progress failed';
          installProgress.textContent=(e&&e.message)||'게임 서버를 준비하지 못했습니다. 다시 시도해 주세요.';
          retryBtn.hidden=false;
        }finally{
          installing=false;installBtn.disabled=!ack.input.checked;retryBtn.disabled=false;
        }
      };
      installBtn.onclick=runInstall;retryBtn.onclick=runInstall;
      installBtn.disabled=!ack.input.checked;
      ack.input.onchange=()=>{if(!installing)installBtn.disabled=!ack.input.checked;};
      box.append(installBtn,installProgress,retryBtn);
      box.append(node('h4','마켓플레이스 공개 상태 및 관리'));
      if(badge.state === 'published'){
        box.append(node('p','마켓플레이스에 승인된 소스 패키지로 공개 게시 중입니다. 다른 교사들이 검색·다운로드할 수 있습니다.'));
        box.append(action('서버형 게임 공유 철회',async()=>{
          if(!await appConfirm('마켓플레이스에서 신규 검색과 다운로드를 차단할까요? 이미 다른 교사가 내려받은 사본은 원격으로 회수되지 않습니다.',{okLabel:'차단',danger:true}))return;
          await call('/api/games/server-submissions/'+encodeURIComponent(item.id)+'/withdraw-share',{});
          await refreshSubmissions();await openSubmissionDetail(item.id);note('서버형 게임 공유를 철회했습니다. 이미 복사된 게임은 보존됩니다.');
        }));
      }else if(badge.state === 'withdrawn'){
        box.append(node('p','서버형 게임 공유가 철회된 상태입니다 (신규 검색·다운로드 차단됨).'));
        const rights=checkbox('serverShareRightsRe','이 패키지를 다시 공유할 권리가 있으며 교사 간 수업 재사용을 허용합니다.');
        const privacy=checkbox('serverSharePrivacyRe','패키지에 학생·학급 개인정보, 비밀키 또는 운영 설정이 없는지 다시 확인했습니다.');
        box.append(rights.label,privacy.label);
        box.append(action('마켓플레이스에 다시 게시',async()=>{
          if(!rights.input.checked||!privacy.input.checked)throw Error('공유 권리와 개인정보 검토를 모두 확인해 주세요.');
          await call('/api/games/server-submissions/'+encodeURIComponent(item.id)+'/publish-share',{
            rights_confirmed:true,privacy_reviewed:privacy.input.checked});
          await refreshSubmissions();await openSubmissionDetail(item.id);note('서버형 게임을 다시 게시했습니다.');
        }));
      }else{
        box.append(node('p','비공개 상태입니다. 마켓플레이스에 공개하려면 권리와 개인정보를 확인하고 공개로 전환하세요.'));
        const description=node('textarea');description.value=item.description||'';description.placeholder='공유 자료 설명 (최대 1000자)';description.maxLength=1000;box.append(description);
        const subject=node('input');subject.placeholder='교과 (선택)';subject.maxLength=100;box.append(subject);
        const grade=node('input');grade.placeholder='학년 (선택)';grade.maxLength=40;box.append(grade);
        const tags=node('input');tags.placeholder='태그 10개까지, 쉼표로 구분';tags.maxLength=310;box.append(tags);
        const rights=checkbox('serverShareRights','이 패키지를 공유할 권리가 있으며 교사 간 수업 재사용을 허용합니다.');
        const privacy=checkbox('serverSharePrivacy','패키지에 학생·학급 개인정보, 비밀키 또는 운영 설정이 없는지 다시 확인했습니다.');
        box.append(rights.label,privacy.label);
        box.append(action('마켓플레이스에 공개 전환',async()=>{
          if(!rights.input.checked||!privacy.input.checked)throw Error('공유 권리와 개인정보 검토를 모두 확인해 주세요.');
          await call('/api/games/server-submissions/'+encodeURIComponent(item.id)+'/publish-share',{
            rights_confirmed:true,privacy_reviewed:true,description:description.value,
            subject:subject.value,grade_band:grade.value,tags:tags.value.split(',').map(x=>x.trim()).filter(Boolean)});
          await refreshSubmissions();await openSubmissionDetail(item.id);note('서버형 게임을 마켓플레이스에 공개했습니다.');
        }));
      }
    }
  } else {
    // Actions for Static Games
    if(item.is_owner&&item.installable){
     const ack=checkbox('submissionInstallAck','승인된 제출의 패키지 구성과 검증 결과를 확인했으며 수업에 추가합니다.');
     box.append(ack.label);const install=action('승인된 제출을 수업에 추가',async()=>{
      if(!ack.input.checked)throw Error('상세 내용과 검증 결과를 확인한 뒤 복사 확인을 선택해 주세요.');
      const result=await call('/api/games/submissions/'+encodeURIComponent(item.id)+'/install',{reviewed:true});
      await refreshStatus();await refreshSubmissions();await refreshShares();
      note(result.already_installed?'이미 수업에 추가되어 있습니다.':'승인된 제출을 수업에 추가했습니다.');
     });
     install.disabled=!ack.input.checked;ack.input.onchange=()=>{install.disabled=!ack.input.checked;};box.append(install);
    }
    if(item.is_owner&&item.status==='approved'){
      box.append(node('h4','마켓플레이스 공개 상태 및 관리'));
      if(badge.state === 'published'){
        box.append(node('p','마켓플레이스에 정상 게시 중입니다. 다른 교사들이 검색하고 다운로드할 수 있습니다.'));
        box.append(action('마켓플레이스 게시 철회',async()=>{
          if(!await appConfirm('마켓플레이스 게시를 철회할까요? 신규 검색·다운로드가 차단됩니다. 단, 이미 다른 교사가 내려받거나 수업에 추가한 사본은 원격 회수되지 않습니다.',{okLabel:'게시 철회',danger:true}))return;
          await call('/api/games/submissions/'+encodeURIComponent(item.id)+'/withdraw-share',{});
          await refreshSubmissions();await refreshShares();await openSubmissionDetail(item.id);note('마켓플레이스 게시를 철회했습니다.');
        }));
      }else if(badge.state === 'withdrawn'){
        box.append(node('p','마켓플레이스 게시가 철회된 상태입니다 (신규 검색·조회 차단됨).'));
        const rights=checkbox('staticReShareRights','이 게임을 다시 공유할 권리가 있음을 확인합니다.');
        const privacy=checkbox('staticReSharePrivacy','패키지에 학생 이름·답안·성적·학급 자료가 없음을 다시 확인했습니다.');
        box.append(rights.label,privacy.label);
        box.append(action('마켓플레이스에 다시 게시',async()=>{
          if(!rights.input.checked||!privacy.input.checked)throw Error('공유 권리와 개인정보 확인을 모두 체크해 주세요.');
          await call('/api/games/submissions/'+encodeURIComponent(item.id)+'/publish-share',{rights_confirmed:true,privacy_reviewed:privacy.input.checked});
          await refreshSubmissions();await refreshShares();await openSubmissionDetail(item.id);note('마켓플레이스에 다시 게시했습니다.');
        }));
      }else{
        box.append(node('p','현재 비공개 승인 상태입니다. 마켓플레이스에 공개하려면 권리 확인 후 공개로 전환하세요.'));
        const rights=checkbox('staticShareRights','이 게임을 다른 교사와 공유하고 배포할 정당한 권리가 있음을 확인합니다.');
        const privacy=checkbox('staticSharePrivacy','패키지에 학생 이름·답안·성적·학급 자료가 없음을 다시 확인했습니다.');
        box.append(rights.label,privacy.label);
        box.append(action('마켓플레이스에 공개 전환',async()=>{
          if(!rights.input.checked||!privacy.input.checked)throw Error('공유 권리와 개인정보 확인이 모두 필요합니다.');
          await call('/api/games/submissions/'+encodeURIComponent(item.id)+'/publish-share',{rights_confirmed:true,privacy_reviewed:true});
          await refreshSubmissions();await refreshShares();await openSubmissionDetail(item.id);note('마켓플레이스에 공개했습니다.');
        }));
      }
    }
    if(item.reviewer_view&&item.status==='pending_review'&&!item.is_owner){
     box.append(node('h4','검토 결정'));
     box.append(action('이 제출을 승인',async()=>{
      if(!await appConfirm('이 제출 패키지를 승인할까요? 승인은 현재 ZIP 해시와 콘텐츠 해시에 묶입니다.',{okLabel:'승인'}))return;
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
      if(!await appConfirm('승인을 철회할까요?',{okLabel:'승인 철회',danger:true}))return;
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
 function render(){renderGames();renderDiscovery();renderShareLists();renderSubmissions();renderReviewSubmissions();hallEmit();dataEmit();}
 // GMHALL: what the corridor needs to know about the games of the selected class, and the room actions it may call.
 function hallGames(){
  const roomClassId=classId;
  return (status.games||[]).filter(game=>game.is_builtin||game.module_status==='installed').map(game=>{
   const active=Boolean(roomClassId&&game.running),issue=environmentIssue(game);
   const share=game.shared_share_id?shares.find(item=>item.id===game.shared_share_id):null;
   const entry=catalog.find(item=>item.id===(game.catalog_id||game.source_module_id));
   const pick=key=>String(game[key]||share?.[key]||entry?.[key]||'');
   return {
    id:game.id,title:game.title||game.id,mode:gameMode(game),running:active,roomCode:active?String(game.room_code||''):'',
    participants:active&&Number.isFinite(game.participant_count)?game.participant_count:null,
    isBuiltin:Boolean(game.is_builtin),runtimeType:game.runtime_type||'',contentMode:Boolean(game.content_mode),issue,
    preparing:!active&&!issue&&Boolean(game.is_builtin)&&!game.content_mode&&!['bundled-engine','server'].includes(game.runtime_type)&&!game.studentPath,
    retired:Boolean(game.engine_retired),canTeacherLaunch:!game.engine_retired&&game.runtime_type==='server',
    version:game.version?String(game.version):'',description:pick('description'),subject:pick('subject'),grade:pick('grade_band'),
    lastOpenedAt:String(game.last_started_at||game.last_opened_at||''),
    cover:share&&share.cover&&Number(share.cover.w)>0?{shareId:share.id,...share.cover}:null,
   };
  });
 }
 function hallTotal(){
  const builtins=status.builtin_catalog||(status.games||[]).filter(item=>item.is_builtin);
  return new Set([...builtins.map(item=>'b:'+item.id),...catalog.map(item=>'c:'+item.id),...shares.map(item=>'s:'+item.id)]).size;
 }
 const hallFind=id=>(status.games||[]).find(item=>item.id===id);
 // GMCOLLAGE: every game the teacher can see, once each: built-in, approved catalog, teacher shares, and what is installed (an installed copy merges into the entry it came from).
 function collageItems(){
  const games=status.games||[];
  const builtins=status.builtin_catalog||games.filter(item=>item.is_builtin).map(item=>({...item,in_library:true}));
  const installedOf=game=>Boolean(game)&&!game.is_builtin&&game.module_status==='installed';
  const owned=new Map(games.filter(game=>!game.is_builtin).map(game=>[game.source_module_id||game.id,game]));
  const inHall=new Set(hallGames().map(game=>game.id));
  const used=new Set(),items=[];
  const searchText=(item,extra)=>[item.title,item.name,item.description,item.category,item.version,item.subject,item.grade_band,...(Array.isArray(item.tags)?item.tags:[]),...extra].map(value=>String(value||'').toLowerCase()).join('\u0001');
  const base=(item,extra)=>({
   description:String(item.description||''),category:String(item.category||''),mode:gameMode(item),version:item.version?String(item.version):'',
   grade:String(item.grade_band||'').trim(),subject:String(item.subject||'').trim(),search:searchText(item,extra),
  });
  for(const entry of builtins){
   const game=games.find(item=>item.id===entry.id);if(game)used.add(game.id);
   const item=base({...entry,grade_band:game?.grade_band||entry.grade_band,subject:game?.subject||entry.subject,version:game?.version||entry.version},[]);
   items.push({...item,key:'b:'+entry.id,source:'builtin',title:String(entry.title||entry.id),mine:Boolean(entry.in_library),gameId:entry.in_library?entry.id:'',builtinId:entry.id,isBuiltin:true,canAdd:!entry.in_library,inHall:Boolean(entry.in_library)&&inHall.has(entry.id)});
  }
  for(const entry of catalog){
   const copy=owned.get(entry.id);if(copy)used.add(copy.id);
   const installed=installedOf(copy);
   const allowed=entry.can_install===true&&entry.requires_operator_approval!==true&&entry.runtime_type==='static';
   items.push({...base(entry,[]),key:'c:'+entry.id,source:'catalog',title:String(entry.name||entry.id),mine:installed,gameId:installed?copy.id:'',catalogId:entry.id,
    canInstall:!installed&&allowed,previousVersion:installed&&copy.has_rollback?String(copy.previous_version||''):'',inHall:installed&&inHall.has(copy.id)});
  }
  for(const entry of shares){
   const copy=games.find(item=>item.module_status==='installed'&&item.shared_share_id===entry.id);if(copy)used.add(copy.id);
   items.push({...base(entry,[]),key:'s:'+entry.id,source:'shared',title:String(entry.title||'제목 없음'),mine:Boolean(copy),gameId:copy?copy.id:'',shareId:entry.id,
    canCopy:!copy&&!entry.is_owner,previousVersion:copy&&copy.has_rollback?String(copy.previous_version||''):'',inHall:Boolean(copy)&&inHall.has(copy.id),
    cover:entry.cover&&Number(entry.cover.w)>0?{shareId:entry.id,...entry.cover}:null});
  }
  for(const game of games){
   if(!installedOf(game)||used.has(game.id))continue;
   const share=game.shared_share_id?shares.find(item=>item.id===game.shared_share_id):null;
   const entry=catalog.find(item=>item.id===(game.catalog_id||game.source_module_id));
   const pick=key=>String(game[key]||share?.[key]||entry?.[key]||'');
   items.push({...base({...game,description:pick('description'),subject:pick('subject'),grade_band:pick('grade_band')},[]),key:'i:'+game.id,source:'own',title:String(game.title||game.id),mine:true,gameId:game.id,
    previousVersion:game.has_rollback?String(game.previous_version||''):'',inHall:inHall.has(game.id)});
  }
  return items;
 }
 Object.assign(hallOps,{
  snapshot(){return {classId,classes:classes.map(item=>({id:item.id,name:item.name})),games:hallGames(),total:hallTotal()};},
  async start(id){const game=hallFind(id);if(!game||!classId)throw Error('게임 방을 만들려면 학급을 선택해 주세요.');await startRoom(game,classId);note('학급 게임 방을 열었습니다. QR 또는 참여 링크를 학생에게 안내해 주세요.');},
  async stop(id){const game=hallFind(id);if(game&&classId)await stopRoom(game,classId);},
  showRoom(id){const game=hallFind(id);if(game)openRoomInfo(game);},
  async launch(id){const game=hallFind(id);if(game&&classId)await launchTeacher(game,classId);},
  refresh:()=>refreshStatus(),refreshReport:()=>refreshGameReport(),say:note,
  collage(){const cls=classes.find(item=>item.id===classId);return {classId,className:cls?cls.name:'',items:collageItems(),total:hallTotal()};},
  async install(catalogId){const entry=catalog.find(item=>item.id===catalogId);if(entry)await installFromCatalog(entry);},
  async addToLibrary(id){const entry=(status.builtin_catalog||[]).find(item=>item.id===id)||hallFind(id);if(entry)await addToLibrary(entry);},
  async openDetail(shareId){await openShareDetail(shareId);},
  closeDetail(){activeDetail=null;shareDetailBox.replaceChildren();},
  async copyShare(shareId){await openShareDetail(shareId);document.getElementById('shareInstallAck')?.focus();},
  async restore(id){const game=hallFind(id);if(game&&game.has_rollback&&game.previous_version)await restoreGame(game);},
  async guard(fn){try{await fn();}catch(e){note(e.message);}},
 });
 try{catalog=(await take('/api/games/catalog')).catalog||[];}catch(e){note(e.message);}
 mountSubmissionForm();
 await refreshStatus(true);
 await refreshShares(true);
 hallSettle(true);
 await refreshSubmissions(true);
 earlyCalls.clear();
 if(['#share','#server-submissions'].includes(location.hash))setTimeout(()=>document.getElementById(location.hash.slice(1))?.scrollIntoView({block:'start'}),0);
})().catch(e=>note(e.message));
