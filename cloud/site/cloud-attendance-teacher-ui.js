'use strict';
(() => {
  if (typeof teacherNavGroups !== 'function' || typeof openUtilityPanel !== 'function') return;

  const style = document.createElement('style');
  style.textContent = `
    .attendance-page{display:grid;gap:18px}.attendance-card{padding:20px}
    .attendance-card h2,.attendance-card h3{margin:0 0 8px}.attendance-help{color:var(--muted);line-height:1.65;font-size:13px}
    .attendance-controls{display:flex;align-items:end;gap:12px;flex-wrap:wrap}.attendance-page label{display:grid;gap:6px;font-size:13px;font-weight:650;color:var(--ink)}
    .attendance-page input,.attendance-page select{min-height:40px;border:1px solid var(--line);border-radius:8px;padding:9px 11px;font:inherit;background:var(--surface);color:var(--ink)}
    .attendance-list{display:grid;gap:8px;margin-top:14px}.attendance-row{display:grid;grid-template-columns:minmax(0,1fr) 170px;gap:12px;align-items:center;padding:9px 11px;border:1px solid var(--line);border-radius:9px;background:var(--surface-muted)}
    .attendance-row strong{font-size:14px}.attendance-row small{display:block;color:var(--muted);font-weight:400}.attendance-row select{width:100%}
    .attendance-notice{padding:12px 14px;border-radius:9px;background:#fff8e8;border:1px solid #f0dfb5;color:#6d5a2f;font-size:13px;line-height:1.6}
    .attendance-actions{display:flex;gap:10px;flex-wrap:wrap;margin-top:14px}
    @media(max-width:640px){.attendance-row{grid-template-columns:1fr}.attendance-card{padding:16px}}
  `;
  document.head.append(style);

  const baseNav = teacherNavGroups;
  teacherNavGroups = function attendanceTeacherNavGroups() {
    const groups = baseNav();
    const learn = groups.find(group => group.id === 'learn');
    if (learn && !learn.items.some(item => item.utility === 'attendance')) {
      learn.items.push({utility:'attendance', label:'오늘 출결 참고', description:'교사가 직접 입력하는 내부 출결 참고 기록'});
    }
    return groups;
  };

  const baseOpenPanel = openUtilityPanel;
  openUtilityPanel = async function openAttendanceUtilityPanel(kind, group, label) {
    if (kind !== 'attendance') return baseOpenPanel(kind, group, label);
    try {
      await beforeNavigate();
      beforeNavigate = async()=>{};
      cleanup(); cleanup=()=>{};
    } catch (error) { showError(error); return; }
    setNavContext(group, label);
    const root = $('workspace');
    if (!root) return;
    root.replaceChildren();
    const context = el('div', null, {className:'page-context'});
    context.append(el('span',navContext.group),el('span','/',{className:'context-separator'}),el('strong',navContext.label));
    const content = el('div', null, {className:'utility-view attendance-page'});
    add(root, context, content);
    await renderAttendance(content);
    renderPrimaryNav();
  };

  function todayKst() {
    return new Date(Date.now() + 9 * 60 * 60 * 1000).toISOString().slice(0, 10);
  }

  function card(parent,title,description) {
    const section=el('section',null,{className:'card attendance-card'});
    section.append(el('h2',title));
    if(description)section.append(el('p',description,{className:'attendance-help'}));
    parent.append(section);return section;
  }

  async function renderAttendance(root) {
    root.replaceChildren();
    card(root,'오늘 출결 참고','출석·결석·지각·조퇴를 교사가 직접 선택합니다. 입력하지 않은 학생은 기본적으로 미기록이며, 로그인·과제 제출·게임 참여 기록으로 출결을 추정하지 않습니다.');
    const activeClasses=Array.isArray(classes)?classes.filter(item=>item.active!==false):[];
    if(!activeClasses.length){card(root,'학급이 없습니다','먼저 학급과 학생을 등록해 주세요.');return;}
    const controls=card(root,'학급과 날짜');
    const row=el('div',null,{className:'attendance-controls'});controls.append(row);
    const classLabel=el('label','학급');const classSelect=el('select');
    option(classSelect,'','선택해 주세요');
    for(const item of activeClasses)option(classSelect,item.id,item.name||'학급');
    classSelect.value=activeClasses.some(item=>item.id===classId)?classId:'';
    classLabel.append(classSelect);row.append(classLabel);
    const dateLabel=el('label','날짜');const dateInput=el('input',null,{type:'date',value:todayKst(),max:todayKst()});
    dateLabel.append(dateInput);row.append(dateLabel);
    const loadButton=button('출결 불러오기',()=>load().catch(showError),true);row.append(loadButton);
    const listCard=card(root,'학생별 출결');const list=el('div',null,{className:'attendance-list'});listCard.append(list);
    const noticeBox=el('div',null,{className:'attendance-notice'});
    noticeBox.textContent='이 화면은 교사가 직접 입력하는 내부 참고 자료입니다. 학교의 공식 출결 시스템을 대체하지 않으며, 앱의 로그인·제출·게임 기록은 출결 근거로 사용하지 않습니다.';
    listCard.append(noticeBox);
    const actions=el('div',null,{className:'attendance-actions'});listCard.append(actions);
    const saveButton=button('출결 참고 기록 저장',()=>save().catch(showError));saveButton.disabled=true;actions.append(saveButton);
    const statusSelects=new Map();
    const revisions=new Map();
    let loadToken=0;
    let currentView=null;
    let saving=false;

    function selectionKey(){return classSelect.value+'|'+dateInput.value;}
    function invalidateView(message){
      loadToken+=1;currentView=null;statusSelects.clear();revisions.clear();
      list.replaceChildren(el('p',message||'학급과 날짜를 선택한 뒤 출결을 불러와 주세요.',{className:'attendance-help'}));
      saveButton.disabled=true;
    }

    async function load() {
      if(!classSelect.value)throw new Error('학급을 선택해 주세요.');
      if(!dateInput.value)throw new Error('날짜를 선택해 주세요.');
      const token=loadToken+=1;
      const requested=selectionKey();
      const data=await api('attendance?class_id='+encodeURIComponent(classSelect.value)+'&date='+encodeURIComponent(dateInput.value));
      // A late response from a previous class or date must not touch the current screen.
      if(token!==loadToken||requested!==selectionKey())return;
      classId=classSelect.value;currentView={key:requested,data};
      list.replaceChildren();statusSelects.clear();revisions.clear();
      if(!data.students?.length){list.append(el('p','현재 학급에 활성 학생이 없습니다.',{className:'attendance-help'}));saveButton.disabled=true;return;}
      for(const student of data.students){
        const item=el('div',null,{className:'attendance-row'});
        const who=el('div');who.append(el('strong',(student.number?student.number+'번 · ':'')+(student.name||'학생')));
        who.append(el('small',student.status_label?('현재 기록: '+student.status_label):'현재 기록: 미기록'));
        const select=el('select');
        if(!student.status)option(select,'','미기록');
        for(const status of data.statuses||[])option(select,status.value,status.label);
        select.value=student.status||'';
        statusSelects.set(student.student_id,select);
        revisions.set(student.student_id,student.revision||0);
        item.append(who,select);list.append(item);
      }
      saveButton.disabled=false;
    }

    async function save() {
      if(saving)return;
      if(!classSelect.value)throw new Error('학급을 선택해 주세요.');
      const requested=selectionKey();
      if(!currentView||currentView.key!==requested)throw new Error('먼저 현재 학급과 날짜의 출결을 불러와 주세요.');
      const items=[];
      for(const [studentId,select] of statusSelects)if(select.value)items.push({student_id:studentId,status:select.value,revision:revisions.get(studentId)||0});
      if(!items.length)throw new Error('저장할 출결을 한 명 이상 선택해 주세요.');
      if(!await appConfirm('선택한 '+items.length+'명의 출결 참고 기록을 저장할까요?\n\n학교의 공식 출결 시스템에는 반영되지 않습니다.',{okLabel:'저장'}))return;
      saving=true;saveButton.disabled=true;
      try {
        const result=await api('attendance-save',{class_id:classSelect.value,date:dateInput.value,items});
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

    classSelect.addEventListener('change',onSelectionChange);
    dateInput.addEventListener('change',onSelectionChange);
    if(classSelect.value){await load();}
    else invalidateView();
  }
})();
