'use strict';
function selectedClassPermission(action) {
  const room=classes.find(c=>c.id===classId);
  return room?.owner!==false||room.permissions.includes(action);
}
async function foundationView(parent) {
  const backupLabel=value=>({saved:'저장 완료',saving:'저장 중',failed:'실패',pending:'대기'}[value]||statusText(value));
  const labels={read:'열람',assign:'배포·기한·재제출',grade:'채점',publish:'결과 공개',export:'CSV 다운로드',analyze:'학습 분석',game:'게임 관리 (전체 교과 권한만 가능)'};
  if(!classId){empty(parent,'학급을 먼저 선택하세요.');return;}
  const room=classes.find(c=>c.id===classId);
  if(!room?.owner){
    const box=card(parent,'공동 학급 권한');
    add(box,el('p','허용 작업: '+room.permissions.map(a=>labels[a]).join(', ')),el('p','교과 범위: '+(room.subjects.join(', ')||'전체')),
      el('p','학생 계정·학교 처리 기록·입장 카드·학급 보관은 대표 교사가 관리합니다.'));return;
  }
  const grants=await api('class-grants?class_id='+classId),grantBox=card(parent,'공동 교사 권한');
  empty(grantBox,'기존 교사 로그인 ID로 추가합니다. 학생 계정 관리와 기관 처리 기록은 대표 교사만 변경합니다. 교과명을 비우면 전체 교과에 적용합니다.');
  const login=field(grantBox,'교사 로그인 ID','grantLogin'),subjects=field(grantBox,'교과명 (쉼표로 구분, 예: 과학, 영어)','grantSubjects'),expires=field(grantBox,'권한 종료일 (선택)','grantExpiry','','datetime-local');
  const checks={};
  Object.entries(labels).forEach(([key,label])=>{checks[key]=field(grantBox,label,key,'','checkbox');checks[key].checked=key==='read';});
  grantBox.append(button('공동 교사 권한 저장',async()=>{
    const old=grants.find(g=>g.login===login.value.trim());
    await api('class-grant-save',{class_id:classId,login:login.value.trim(),subjects:subjects.value.split(',').map(s=>s.trim()).filter(Boolean),actions:Object.keys(checks).filter(k=>checks[k].checked),expires:localDate(expires.value),revision:old?.revision||0});
    await refresh();await render('foundation');notice('공동 교사 권한을 저장했습니다.');
  }));
  grants.forEach(g=>{
    const row=card(grantBox,g.name+' · '+g.login);
    add(row,el('p',(g.revoked?'철회됨':'설정됨')+' · '+g.actions.map(a=>labels[a]).join(', ')+' · 교과 '+(g.subjects.join(', ')||'전체')),
      button('이 권한을 편집',()=>{login.value=g.login;subjects.value=g.subjects.join(', ');Object.keys(checks).forEach(k=>checks[k].checked=g.actions.includes(k));expires.value=g.expires?new Date(g.expires*1000-new Date().getTimezoneOffset()*60000).toISOString().slice(0,16):'';},true),
      button('공동 권한 철회',async()=>{if(!await appConfirm('이 교사의 공동 학급 접근을 회수할까요?',{okLabel:'철회하기',danger:true}))return;await api('class-grant-save',{class_id:classId,login:g.login,subjects:g.subjects,actions:g.actions,revision:g.revision,revoked:true});await render('foundation');},true));
  });
  const permissions=await api('processing-permissions?class_id='+classId),students=await api('students?class_id='+classId),pbox=card(parent,'학생별 처리 근거와 허용 기록');
  empty(pbox,'학교에서 필요한 처리 근거·동의 확인 내용을 기록하세요. 외부 AI 허용이 없는 학생은 전송 대상에서 제외됩니다. 직접 채점은 계속 가능합니다. 학교 정책이 바뀌면 기존 허용 기록을 다시 확인합니다.');
  const student=field(pbox,'학생','processingStudent','','select');students.forEach(s=>option(student,s.id,s.number+' · '+s.name));
  const purpose=field(pbox,'처리 목적','processingPurpose','','select');[['external_ai','외부 AI'],['photo','사진 답안 (후속 기능)'],['audio','음성 답안 (후속 기능)'],['peer_review','동료 공유 (후속 기능)']].forEach(([k,label])=>option(purpose,k,label));
  const state=field(pbox,'확인 상태','processingState','','select');[['unknown','미확인'],['allowed','허용 근거 확인'],['denied','허용하지 않음'],['withdrawn','철회']].forEach(([k,label])=>option(state,k,label));
  const evidence=field(pbox,'학교 근거·동의 확인 기록 (불필요한 개인정보 제외)','processingEvidence','','textarea'),effective=el('p');pbox.append(effective);
  function chosen(){return permissions.records.find(r=>r.student_id===student.value&&r.purpose===purpose.value);}
  function draw(){const r=chosen();state.value=r?.state||'unknown';evidence.value=r?.evidence||'';effective.textContent=r?.effective?'현재 정책에 연결된 허용 기록':'미확인·미허용 또는 학교 정책 변경으로 재확인 필요';}
  student.onchange=purpose.onchange=draw;draw();
  pbox.append(button('학생 처리 기록 저장',async()=>{await api('processing-save',{class_id:classId,student_id:student.value,purpose:purpose.value,state:state.value,evidence:evidence.value,policy_hash:permissions.policy_hash,revision:chosen()?.revision||0});await render('foundation');notice('학생별 처리 기록을 저장했습니다.');}));
  const check=await api('lesson-preflight?class_id='+classId),status=await (await fetch('/api/status',{cache:'no-store'})).json(),lessonBox=card(parent,'수업 전 점검과 간편 입장');
  const entryBase=new URL('lesson-entry.html',new URL(status.student_direct_url,location.origin));
  add(lessonBox,el('p','학생 주소: '+decodeURI(new URL('essay.html',entryBase).href)),el('p','활성 학생 계정 '+check.active_student_accounts+'명 · 기기 수나 현재 화면 접속 수는 아닙니다.'),
    el('p','남은 저장 공간 '+(check.free_bytes/1024**3).toFixed(1)+'GB · 최근 백업 '+stamp(check.latest_backup_at?check.latest_backup_at*1000:null)),
    el('p',location.protocol==='https:'?'이 화면은 HTTPS로 접속했습니다. 학생 기기의 인증서 신뢰는 별도로 확인하세요.':'HTTP 점검 환경입니다. 실제 학생 자료 운영은 학교 HTTPS 설정을 확인하세요.'));
  const minutes=field(lessonBox,'입장 유효 시간 (분, 5~120)','lessonMinutes',30,'number');minutes.min=5;minutes.max=120;
  const cards=el('div',null,{className:'entry-cards'});lessonBox.append(cards);
  lessonBox.append(button('수업 열기·일회용 QR 카드 발급',async()=>{
    const lesson=await api('lesson-open',{class_id:classId,minutes:Number(minutes.value)});cards.replaceChildren(el('p','입장 카드는 '+stamp(lesson.expires*1000)+'까지 한 번 사용할 수 있습니다. 한 번 입장한 뒤에는 학생 ID·접속 코드로 다시 로그인하세요. 카드는 새로고침 후 다시 조회할 수 없습니다.'));
    lesson.cards.forEach(c=>{const row=el('section',null,{className:'entry-card'}),url=new URL(entryBase);url.hash='token='+encodeURIComponent(c.token);add(row,el('h3',c.number+' · '+c.name));const qr=el('div');row.append(qr);if(typeof QRCode!=='undefined')new QRCode(qr,{text:url.href,width:128,height:128,correctLevel:QRCode.CorrectLevel.M});row.append(el('a','학생 입장 카드 열기',{href:url.href}));cards.append(row);});
    cards.append(button('입장 카드 인쇄',()=>{document.body.classList.add('print-entry');const finish=()=>{document.body.classList.remove('print-entry');window.removeEventListener('afterprint',finish);};window.addEventListener('afterprint',finish);window.print();},true));
    notice('입장 카드를 발급했습니다. 다른 학생에게 카드를 공유하지 않도록 안내하세요.');
  }));
  check.lessons.forEach(l=>{
    const row=card(lessonBox,'수업 '+stamp(l.created_at));add(row,el('p',(l.closed_at?'종료됨':'입장 종료 시각 '+stamp(l.expires*1000))+' · 백업 '+backupLabel(l.backup_state)),el('p',l.backup_error||''));
    if(l.backup_state!=='saved')row.append(button('수업 종료·일관된 백업 저장',async()=>{if(!await appConfirm('QR로 입장한 학생 세션을 종료하고 백업할까요? 게임 서버 종료는 게임 관제실에서 확인하세요.',{okLabel:'종료하기',danger:true}))return;const result=await api('lesson-close',{id:l.id});await render('foundation');notice('수업 종료 · 백업 '+backupLabel(result.backup));},true));
  });
}

if(document.body.dataset.role==='student'&&location.hash.startsWith('#token=')){
  const token=new URLSearchParams(location.hash.slice(1)).get('token');history.replaceState(null,'',location.pathname);
  const box=card($('auth'),'수업 카드로 입장');box.append(button('수업 입장',async()=>{user=await api('lesson-login',{token});await start();}));
}
