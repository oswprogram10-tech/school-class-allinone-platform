'use strict';
(() => {
  if (typeof teacherNavGroups !== 'function' || typeof openUtilityPanel !== 'function') return;

  const style = document.createElement('style');
  style.textContent = `
    .attendance-page{display:grid;gap:18px}.attendance-card{padding:20px}
    .attendance-card h2,.attendance-card h3{margin:0 0 8px}
    .attendance-controls{display:flex;align-items:end;gap:12px;flex-wrap:wrap}
    .attendance-list{display:grid;gap:8px;margin-top:14px}.attendance-row{display:grid;grid-template-columns:minmax(0,1fr) 170px;gap:12px;align-items:center;padding:9px 11px;border:1px solid var(--tg-line);border-radius:9px;background:var(--tg-surface-2);color:var(--tg-text)}
    .attendance-row strong{font-size:14px}.attendance-row small{display:block;color:var(--tg-text-muted);font-weight:400}.attendance-row select{width:100%}
    .attendance-actions{display:flex;gap:10px;flex-wrap:wrap;margin-top:14px}
    .attendance-badge{display:inline-block;margin-top:4px;padding:2px 10px;border:1px solid var(--tg-accent-text);border-radius:999px;background:var(--tg-accent-soft);color:var(--tg-text);font-size:12px;font-weight:700}
    .attendance-notices{display:grid;gap:8px;margin-top:12px}
    .attendance-notice{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:8px 12px;align-items:center;padding:9px 11px;border:1px solid var(--tg-line);border-radius:9px;background:var(--tg-surface-2);color:var(--tg-text)}
    .attendance-notice strong{font-size:14px}.attendance-notice small{display:block;color:var(--tg-text-muted);font-weight:400;overflow-wrap:anywhere}
    .attendance-notice-actions{display:flex;gap:8px;flex-wrap:wrap;align-items:center;justify-content:flex-end}
    @media(max-width:640px){.attendance-row{grid-template-columns:1fr}.attendance-card{padding:16px}.attendance-notice{grid-template-columns:1fr}.attendance-notice-actions{justify-content:flex-start}}
  `;
  document.head.append(style);

  const baseNav = teacherNavGroups;
  teacherNavGroups = function attendanceTeacherNavGroups() {
    const groups = baseNav();
    const learn = groups.find(group => group.id === 'learn');
    if (learn && !learn.items.some(item => item.utility === 'attendance')) {
      learn.items.push({utility:'attendance', label:'오늘 출결 참고', description:'교사가 적는 내부 출결 참고 기록'});
    }
    return groups;
  };

  const baseOpenPanel = openUtilityPanel;
  openUtilityPanel = async function openAttendanceUtilityPanel(kind, group, label) {
    if (kind !== 'attendance') return baseOpenPanel(kind, group, label);
    try { await leaveCurrentView(); } catch (error) { showError(error); return; }
    const content = mountUtilityShell(group, label, {className: 'attendance-page'});
    if (!content) return;
    try {
      await renderAttendance(content);
      const stop = watchClassChange(content, () => openUtilityPanel(kind, group, label));
      const own = cleanup; cleanup = () => { stop(); own(); };
    } catch (error) {
      showError(error);
      empty(content, error.message || '출결 화면을 불러오지 못했습니다.');
    }
    renderPrimaryNav();
  };

  function todayKst() {
    return new Date(Date.now() + 9 * 60 * 60 * 1000).toISOString().slice(0, 10);
  }

  function card(parent,title,description) {
    const section=el('section',null,{className:'card attendance-card'});
    section.append(el('h2',title));
    if(description)section.append(el('p',description,{className:'utility-help'}));
    parent.append(section);return section;
  }

  async function renderAttendance(root) {
    root.replaceChildren();
    card(root,'오늘 출결 참고','출석·결석·지각·조퇴를 교사가 직접 선택합니다. 입력하지 않은 학생은 기본적으로 미기록이며, 로그인·과제 제출·게임 참여 기록으로 출결을 추정하지 않습니다.');
    const activeClasses=Array.isArray(classes)?classes.filter(item=>item.active!==false):[];
    if(!activeClasses.length){card(root,'학급이 없습니다','먼저 학급과 학생을 등록해 주세요.');return;}
    if(!classId||!activeClasses.some(item=>item.id===classId)){empty(root,'위쪽에서 학급을 골라 주세요.');return;}
    const roomId=classId;
    // z7: 보호자가 보낸 결석·지각·조퇴 알림. 버튼을 누르기 전에는 출결 값을 바꾸지 않는다.
    const noticeCard=card(root,'보호자 알림','보호자가 알린 결석·지각·조퇴입니다. 출결 기록에는 선생님이 \'출결에 반영\'을 누를 때만 들어갑니다.');
    const noticeList=el('div',null,{className:'attendance-notices'});noticeCard.append(noticeList);
    let notices=[];
    let noticeToken=0;
    let activeLinkCount=null;
    let linksRead=null;
    // 승인된 보호자 연결 수를 한 번만 읽는다. 배열이 아니거나 실패하면 null(모름).
    function readGuardianLinks(){
      if(!linksRead){
        linksRead=Promise.resolve().then(()=>api('guardian/links?class_id='+encodeURIComponent(roomId))).then(data=>{
          activeLinkCount=Array.isArray(data)?data.filter(link=>link&&link.status==='active').length:null;
        }).catch(()=>{activeLinkCount=null;});
      }
      return linksRead;
    }
    const controls=card(root,'날짜');
    const row=el('div',null,{className:'attendance-controls'});controls.append(row);
    const dateInput=el('input',null,{type:'date',value:todayKst(),max:todayKst()});
    row.append(labelled('날짜',dateInput));
    const loadButton=button('출결 불러오기',()=>{globalThis.TeacherSidebar?.choose('학생별 출결');return load().catch(showError);},true);row.append(loadButton);
    const listCard=card(root,'학생별 출결');const list=el('div',null,{className:'attendance-list'});listCard.append(list);
    const noticeBox=el('div',null,{className:'utility-notice'});
    noticeBox.textContent='이 화면은 교사가 직접 입력하는 내부 참고 자료입니다. 학교의 공식 출결 시스템을 대체하지 않으며, 앱의 로그인·제출·게임 기록은 출결 근거로 사용하지 않습니다.';
    listCard.append(noticeBox);
    const actions=el('div',null,{className:'attendance-actions'});listCard.append(actions);
    const saveButton=button('출결 참고 기록 저장',()=>save().catch(showError));saveButton.disabled=true;actions.append(saveButton);
    const statusSelects=new Map();
    const revisions=new Map();
    const studentWho=new Map();
    let loadToken=0;
    let currentView=null;
    let saving=false;

    function selectionKey(){return roomId+'|'+dateInput.value;}
    function invalidateView(message){
      loadToken+=1;currentView=null;statusSelects.clear();revisions.clear();
      list.replaceChildren(el('p',message||'학급과 날짜를 선택한 뒤 출결을 불러와 주세요.',{className:'utility-help'}));
      saveButton.disabled=true;
    }


    const NOTICE_STATE={submitted:'확인 전',acknowledged:'확인함',applied:'반영됨'};
    function noticeLine(item){
      return (item.kind_label||'알림')+(item.time?' '+item.time:'');
    }
    // 그날 출결 표의 학생 줄에 작은 배지만 붙인다. 출결 값(select)은 건드리지 않는다.
    function paintBadges(){
      for(const [studentId,who] of studentWho){
        for(const old of Array.from(who.querySelectorAll?who.querySelectorAll('.attendance-badge'):[]))old.remove();
        for(const item of notices){
          if(item.student_id!==studentId||item.date!==dateInput.value)continue;
          who.append(el('span','보호자 알림: '+(item.kind_label||'알림')+'('+(NOTICE_STATE[item.status]||item.status)+')',{className:'attendance-badge'}));
        }
      }
    }
    function drawNotices(message){
      noticeList.replaceChildren();
      if(message){noticeList.append(el('p',message,{className:'utility-help'}));return;}
      const open=notices.filter(item=>item.status==='submitted'||item.status==='acknowledged');
      if(!open.length){
        // 승인된 보호자 연결이 하나도 없다고 확실할 때만 안내한다. 모르면 지금 문장 그대로.
        if(activeLinkCount===0&&typeof guardianLinkPointer==='function'){
          guardianLinkPointer(noticeList,'승인된 보호자 연결이 있으면 보호자가 결석·지각·조퇴를 여기로 알릴 수 있어요.');
          return;
        }
        noticeList.append(el('p','지금 확인할 보호자 알림이 없습니다.',{className:'utility-help'}));return;
      }
      const today=todayKst();
      for(const item of open){
        const row=el('div',null,{className:'attendance-notice'});
        row.setAttribute('data-notice-id',item.id);
        const text=el('div');
        text.append(el('strong',(item.student_name||'학생')+' · '+noticeLine(item)));
        text.append(el('small',item.date+(item.date>today?' (아직 지나지 않은 날짜)':'')+(item.note?' · '+item.note:'')+' · '+(item.status==='submitted'?'확인 전':'확인함')));
        const actions=el('div',null,{className:'attendance-notice-actions'});
        if(item.status==='submitted')actions.append(button('확인',()=>acknowledgeNotice(item).catch(showError),true));
        if(item.date<=today)actions.append(button('출결에 반영',()=>applyNotice(item).catch(showError), true));
        row.append(text,actions);noticeList.append(row);
      }
    }
    async function loadNotices(){
      const token=noticeToken+=1;
      try{
        const [data]=await Promise.all([api('absence-notices?class_id='+encodeURIComponent(roomId)),readGuardianLinks()]);
        if(token!==noticeToken)return;
        notices=Array.isArray(data.notices)?data.notices:[];
        drawNotices();
      }catch(error){
        if(token!==noticeToken)return;
        notices=[];drawNotices('보호자 알림을 불러오지 못했습니다.');
      }
      paintBadges();
    }
    async function acknowledgeNotice(item){
      try{
        await api('absence-notice-ack',{id:item.id,revision:item.revision});
        notice('보호자 알림을 확인했습니다. 출결 기록은 바뀌지 않았습니다.');
      }catch(error){
        if(error.code==='NOTICE_REVISION_CONFLICT'){notice('알림 상태가 바뀌었습니다. 최신 내용을 다시 불러왔습니다.');}
        else throw error;
      }
      await loadNotices();
    }
    async function applyNotice(item){
      // 출결 화면이 읽은 값(revision)을 그대로 보내야 다른 창의 변경을 덮어쓰지 않는다.
      const day=await api('attendance?class_id='+encodeURIComponent(roomId)+'&date='+encodeURIComponent(item.date));
      const row=(day.students||[]).find(student=>student.student_id===item.student_id);
      if(!row)throw new Error('현재 학급 학생만 출결에 반영할 수 있습니다.');
      const current=row.status_label||'미기록';
      const question=(item.student_name||'학생')+' 학생의 '+item.date+' 출결을 "'+(item.kind_label||'')+'"(으)로 반영할까요?';
      const lines=[question,'','현재 기록: '+current,'학교의 공식 출결 시스템에는 반영되지 않습니다.'];
      if(!await appConfirm(lines.join(String.fromCharCode(10)),{okLabel:'반영'}))return;
      try{
        const result=await api('absence-notice-apply',{id:item.id,revision:item.revision,attendance_revision:row.revision||0});
        notice(result.message||'출결 참고 기록에 반영했습니다.');
      }catch(error){
        if(error.code==='ATTENDANCE_REVISION_CONFLICT'||error.code==='NOTICE_REVISION_CONFLICT'){
          notice('다른 창에서 먼저 바뀌었습니다. 최신 내용을 다시 불러왔습니다. 확인한 뒤 다시 반영해 주세요.');
        }else throw error;
      }
      await loadNotices();
      dateInput.value=item.date;
      invalidateView();
      globalThis.TeacherSidebar?.choose('학생별 출결');
      await load();
    }

    async function load() {
      if(!dateInput.value)throw new Error('날짜를 선택해 주세요.');
      const token=loadToken+=1;
      const requested=selectionKey();
      const data=await api('attendance?class_id='+encodeURIComponent(roomId)+'&date='+encodeURIComponent(dateInput.value));
      // A late response from a previous class or date must not touch the current screen.
      if(token!==loadToken||requested!==selectionKey())return;
      currentView={key:requested,data};
      list.replaceChildren();statusSelects.clear();revisions.clear();studentWho.clear();
      if(!data.students?.length){list.append(el('p','현재 학급에 활성 학생이 없습니다.',{className:'utility-help'}));saveButton.disabled=true;return;}
      for(const student of data.students){
        const item=el('div',null,{className:'attendance-row'});
        const who=el('div');who.append(el('strong',(student.number?student.number+'번 · ':'')+(student.name||'학생')));
        who.append(el('small',student.status_label?('현재 기록: '+student.status_label):'현재 기록: 미기록'));
        const select=el('select');
        if(!student.status)option(select,'','미기록');
        for(const status of data.statuses||[])option(select,status.value,status.label);
        select.value=student.status||'';
        studentWho.set(student.student_id,who);
        statusSelects.set(student.student_id,select);
        revisions.set(student.student_id,student.revision||0);
        item.append(who,select);list.append(item);
      }
      saveButton.disabled=false;
      paintBadges();
    }

    async function save() {
      if(saving)return;
      const requested=selectionKey();
      if(!currentView||currentView.key!==requested)throw new Error('먼저 현재 학급과 날짜의 출결을 불러와 주세요.');
      const items=[];
      for(const [studentId,select] of statusSelects)if(select.value)items.push({student_id:studentId,status:select.value,revision:revisions.get(studentId)||0});
      if(!items.length)throw new Error('저장할 출결을 한 명 이상 선택해 주세요.');
      if(!await appConfirm('선택한 '+items.length+'명의 출결 참고 기록을 저장할까요?\n\n학교의 공식 출결 시스템에는 반영되지 않습니다.',{okLabel:'저장'}))return;
      saving=true;saveButton.disabled=true;
      try {
        const result=await api('attendance-save',{class_id:roomId,date:dateInput.value,items});
        // The teacher may have changed class or date while the save was running.
        if(requested!==selectionKey()){invalidateView();return;}
        notice(result.message||'출결 참고 기록을 저장했습니다.');
        await load();
      } catch(error) {
        if(error.code==='ATTENDANCE_REVISION_CONFLICT'){
          notice('다른 창에서 출결이 먼저 바뀌었습니다. 최신 기록을 다시 확인한 뒤 저장해 주세요.');
          await load();
          return;
        }
        throw error;
      } finally {saving=false;}
    }

    function onSelectionChange(){
      invalidateView();
    }

    dateInput.addEventListener('change',onSelectionChange);
    loadNotices();
    await load();
  }
})();
