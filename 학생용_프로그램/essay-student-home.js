'use strict';
// The student's home screen. Moved out of essay.js as it is (plan 5-3); it uses the helpers and shared
// state essay.js declares at top level, so it must load after essay.js (서버/essay_bundle_manifest.py).
function studentHome(parent) {
  const box=card(parent,'오늘의 과제·학습 기록');
  box.append(el('p','오늘 해야 할 일과 이어서 할 활동을 한곳에 모았어요.',{className:'muted'}));
  const toolbar=el('div',null,{className:'student-home-toolbar'});
  box.append(toolbar);
  const group=field(toolbar,'활동 보기','studentHomeFilter','','select');
  [['now','지금 할 일'],['done','완료한 활동'],['all','전체 활동']].forEach(([v,label])=>option(group,v,label));
  group.value='all';
  const refreshButton=button('활동 새로고침',async()=>{await refresh();render('student-home');},true);
  refreshButton.className='secondary student-home-refresh';
  toolbar.append(refreshButton);
  const summary=el('p','활동을 불러오는 중이에요.',{className:'student-activity-summary'});
  summary.setAttribute('role','status');summary.setAttribute('aria-live','polite');
  const alerts=el('div',null,{className:'student-home-alerts'});
  const items=el('div',null,{className:'student-activity-list'});
  box.append(summary,alerts,items);

  let stopped=false;
  const studentHomeCleanup=[];
  cleanup=()=>{stopped=true;studentHomeCleanup.forEach(remove=>{try{remove();}catch{}});};
  const ownerKey=user&&user.id?String(user.id)+':':'';
  const activities=[],seen=new Set();
  const sourceErrors={tasks:'',games:'',inquiry:'',quests:''};
  let loading=true;

  function addActivity(activity){
    if(!activity||seen.has(activity.key))return;
    seen.add(activity.key);activities.push(activity);
  }
  function assignmentActivity(a){
    const resubmitted=a.submission_status==='resubmission_complete';
    const submitted=resubmitted||a.submission_status==='submitted';
    const revision=a.submission_status==='revision_allowed';
    const draft=a.submission_status==='draft';
    const scheduled=a.state==='scheduled';
    const past=!submitted&&!revision&&['closed','ended'].includes(a.state);
    let statusText='아직 하지 않았어요';
    let next='문제를 읽고 답을 써 보세요.';
    if(submitted){
      const submittedText=resubmitted?'다시 제출했어요':'제출했어요';
      statusText=a.grading_status==='published'?submittedText+' · 피드백이 공개되었어요':submittedText+' · 선생님 확인을 기다려요';
      next=a.grading_status==='published'?'공개된 피드백을 확인해 보세요.':'선생님이 확인하면 피드백을 볼 수 있어요.';
    }else if(revision){
      statusText='다시 고칠 수 있어요';
      next='선생님 안내를 보고 답안을 고쳐 보세요.';
    }else if(past){
      statusText='마감된 과제예요';
      next='선생님께 마감을 물어보세요.';
    }else if(draft){
      statusText='쓰는 중이에요';
      next='쓰던 답안을 이어서 써 보세요.';
    }else if(scheduled){
      statusText='아직 시작하지 않았어요';
      next='선생님이 시작하면 답을 쓸 수 있어요.';
    }
    addActivity({
      key:ownerKey+'assignment:'+a.id,
      kind:'assignment',
      kindLabel:'평가 과제',
      title:a.title||'이름 없는 과제',
      status:statusText,
      dueAt:a.due_at||null,
      next,
      complete:submitted,
      past,
      scheduled,
      state:submitted?'submitted':past?'past':draft?'draft':scheduled?'scheduled':revision?'revision':'pending',
      assignmentId:a.id,
      buttonLabel:'문제·답안·피드백 보기',
      open:()=>studentAnswer(parent,a.id)
    });
  }
  assignments.forEach(assignmentActivity);

  function generalTaskActivity(t){
    const rec=t.record||{};
    if(['exempted','cancelled'].includes(rec.status))return;
    const complete=['completed','verified'].includes(rec.status);
    const statusText=rec.status==='assigned'?'아직 하지 않았어요'
      :rec.status==='needs_revision'?'다시 해야 해요'
      :rec.status==='completed'?'선생님 확인을 기다려요'
      :'다 했어요';
    const next=rec.status==='assigned'?'일반 과제 화면에서 완료를 표시해요.'
      :rec.status==='needs_revision'?'선생님 안내를 읽고 다시 완료를 표시해요.'
      :rec.status==='completed'?'선생님이 확인하면 끝나요.'
      :'완료한 활동이에요.';
    addActivity({
      key:ownerKey+'general:'+t.id,
      kind:'general',
      kindLabel:'일반 과제',
      title:t.title||'일반 과제',
      status:statusText,
      dueAt:t.due_at||null,
      next,
      complete,
      past:false,
      state:complete?'submitted':rec.status==='needs_revision'?'revision':'pending',
      taskId:t.id,
      buttonLabel:'일반 과제 화면 열기',
      open:()=>openUtilityPanel('tasks','내 기록·설정','내 할 일·알림장')
    });
  }
  function gameActivity(game){
    if(!game||!game.id)return;
    addActivity({
      key:ownerKey+'game:'+game.id,
      kind:'game',
      kindLabel:'게임 활동',
      title:game.title||'학급 게임',
      status:'지금 참여할 수 있어요',
      dueAt:null,
      next:'게임 입장 화면에서 참여해요.',
      complete:false,
      past:false,
      state:'pending',
      gameId:game.id,
      buttonLabel:'게임 입장 화면 열기',
      open:()=>navigateTo('game-entry.html?game_id='+encodeURIComponent(game.id)+(game.class_id?'&class_id='+encodeURIComponent(game.class_id):''))
    });
  }
  function inquiryActivity(a){
    if(!a||!a.id)return;
    let statusText='활동 상태를 확인해 주세요';
    let next='선생님께 활동 상태를 물어보세요.';
    let past=false,scheduled=true;
    if(a.status==='in_progress'){
      statusText='지금 참여할 수 있어요';
      next='모둠 탐구실에서 모둠원과 함께 탐구를 이어가요.';
      past=false;scheduled=false;
    }else if(a.status==='paused'){
      statusText='일시 정지된 활동이에요';
      next='선생님의 안내를 기다려 주세요.';
      past=true;
    }else if(a.status==='finished'){
      statusText='끝난 활동이에요';
      next='지난 탐구 내용을 다시 볼 수 있어요.';
      past=true;
    }else if(a.status==='waiting'){
      statusText='아직 시작하지 않았어요';
      next='선생님이 활동을 시작하면 참여할 수 있어요.';
    }
    addActivity({
      key:ownerKey+'inquiry:'+a.id,
      kind:'inquiry',
      kindLabel:'탐구 활동',
      title:a.title||'탐구 활동',
      status:statusText,
      dueAt:null,
      next,
      // An activity status is not per-student completion. Never place inquiry
      // cards in 완료한 활동 without trustworthy student-specific completion.
      complete:false,
      past,
      scheduled,
      state:past?'past':scheduled?'scheduled':'pending',
      inquiryId:a.id,
      buttonLabel:'탐구실 바로 열기',
      open:()=>navigateTo('inquiry.html?activity_id='+encodeURIComponent(a.id))
    });
  }

  // MENU-M11: online only. The classroom-PC build has no quests, so it never reads them.
  const questsEnabled=()=>isCloudMode()&&typeof openStudentQuest==='function';
  function questActivity(q){
    if(!q||!q.material_id)return;
    const complete=q.status==='completed';
    const inProgress=q.status==='in_progress';
    addActivity({
      key:ownerKey+'quest:'+q.class_id+':'+q.material_id,
      kind:'quest',
      kindLabel:'퀘스트',
      title:q.title||'퀘스트',
      status:complete?'다 했어요':inProgress?'하는 중이에요':'아직 하지 않았어요',
      dueAt:null,
      next:complete?'다 마친 퀘스트예요.':inProgress?'하던 곳에서 이어서 해 보세요.':'카드를 읽고 선택지를 골라 보세요.',
      complete,
      past:false,
      scheduled:false,
      state:complete?'submitted':inProgress?'draft':'pending',
      questId:q.material_id,
      buttonLabel:complete?'다시 보기':inProgress?'이어서 하기':'퀘스트 열기',
      open:()=>openStudentQuest(q.class_id,q.material_id)
    });
  }

  function dueAtValue(value){
    if(!value)return null;
    const time=Date.parse(value);
    return Number.isFinite(time)?time:null;
  }
  function activitySort(a,b){
    if(a.complete!==b.complete)return a.complete?1:-1;
    const ad=dueAtValue(a.dueAt),bd=dueAtValue(b.dueAt);
    if(ad!==null||bd!==null)return (ad??Infinity)-(bd??Infinity)||String(a.title).localeCompare(String(b.title));
    return String(a.title).localeCompare(String(b.title));
  }
  function activityCard(activity){
    const item=el('section',null,{className:'student-activity-card'});
    item.dataset.activityKind=activity.kind;
    item.dataset.activityId=activity.key;
    item.dataset.activityState=activity.state||'pending';
    if(activity.assignmentId)item.dataset.assignmentId=activity.assignmentId;
    const isTask=activity.kind==='assignment'||activity.kind==='general'||activity.kind==='quest';
    if(isTask&&!activity.complete&&!activity.past&&!activity.scheduled)item.dataset.activityEmphasis='primary';
    const kind=el('span',activity.kindLabel,{className:'student-activity-kind'});
    const title=el('h3',activity.title,{className:'student-activity-title'});
    const stateLine=el('p',activity.status,{className:'student-activity-state'});
    item.append(kind,title,stateLine);
    if(activity.dueAt)item.append(el('p','마감 '+stamp(activity.dueAt),{className:'student-activity-due'}));
    item.append(el('p','다음 행동: '+activity.next,{className:'student-activity-next'}));
    item.dataset.metroKey='activity:'+activity.key;
    const action=button(activity.buttonLabel,()=>metroOpen(item,activity.open,()=>render('student-home')),true);
    action.className='student-activity-action';
    item.append(action);
    return item;
  }
  function drawActivities(){
    if(stopped)return;
    items.replaceChildren();
    alerts.replaceChildren();
    const value=group.value||'now';
    const visible=activities.filter(activity=>value==='all'||value==='done'&&activity.complete||value==='now'&&!activity.complete&&!activity.past&&!activity.scheduled).sort(activitySort);
    if(loading){
      summary.textContent='활동 정보를 확인하는 중이에요.';
    }else if(sourceErrors.tasks&&sourceErrors.games&&sourceErrors.inquiry){
      summary.textContent='활동 정보를 모두 확인하지 못했어요. 확인된 활동만 보여 드려요.';
    }else if(sourceErrors.tasks||sourceErrors.games||sourceErrors.inquiry||sourceErrors.quests){
      summary.textContent='일부 활동을 확인하지 못했어요. 확인된 활동만 보여 드려요.';
    }else{
      summary.textContent=value==='done'?'완료한 활동을 모았어요.':value==='all'?'모든 활동을 모았어요.':'지금 해야 할 활동을 모았어요.';
    }
    if(!visible.length){
      const partial=Boolean(sourceErrors.tasks||sourceErrors.games||sourceErrors.inquiry||sourceErrors.quests);
      const message=loading?'활동을 불러오는 중이에요.'
        :partial&&value==='done'?'확인된 완료 활동이 없어요.'
        :partial&&value==='all'?'확인된 활동이 없어요.'
        :partial?'확인된 지금 할 일이 없어요.'
        :value==='done'?'완료한 활동이 아직 없어요.'
        :value==='all'?'아직 배정된 활동이 없어요.'
        :'지금 할 일이 없어요.';
      items.append(el('p',message,{className:'student-activity-empty'}));
    }else{
      [['tasks','해야 할 과제',activity=>activity.kind==='assignment'||activity.kind==='general'||activity.kind==='quest'],
        ['together','함께 하는 활동',activity=>activity.kind==='game'||activity.kind==='inquiry']].forEach(([key,title,matches])=>{
        const grouped=visible.filter(matches);
        if(!grouped.length)return;
        const groupBox=el('section',null,{className:'student-activity-group'});
        groupBox.dataset.group=key;
        groupBox.append(el('h3',title,{className:'student-activity-group-title'}));
        grouped.forEach(activity=>groupBox.append(activityCard(activity)));
        items.append(groupBox);
      });
    }
    if(!loading&&(sourceErrors.tasks||sourceErrors.games||sourceErrors.inquiry||sourceErrors.quests)){
      const errorText=[sourceErrors.tasks,sourceErrors.games,sourceErrors.inquiry,sourceErrors.quests].filter(Boolean).join(' ');
      const warning=el('p',errorText,{className:'student-activity-warning'});
      warning.setAttribute('role','status');alerts.append(warning);
      alerts.append(button('다시 확인',()=>retryActivities(),true));
    }
  }
  async function retryActivities(){
    if(stopped)return;
    sourceErrors.tasks='';sourceErrors.games='';sourceErrors.inquiry='';sourceErrors.quests='';
    loading=true;
    drawActivities();
    await loadExtraActivities().catch(()=>{if(!stopped){loading=false;sourceErrors.tasks='일반 과제 정보를 확인하지 못했어요.';sourceErrors.games='게임 활동 정보를 확인하지 못했어요.';sourceErrors.inquiry='탐구 활동 정보를 확인하지 못했어요.';drawActivities();}});
  }
  async function loadExtraActivities(){
    const [taskResult,gameResult,inquiryResult,questResult]=await Promise.allSettled([
      api('general-tasks'),
      (async()=>{
        const response=await fetch('/api/games/participation',{cache:'no-store'});
        let data={};try{data=await response.json();}catch(error){}
        if(response.status===401){resumeSession=true;showLoginView({animate:false});}
        if(!response.ok)throw new Error(data.error||'게임 정보를 불러오지 못했습니다.');
        return Array.isArray(data.games)?data.games:[];
      })(),
      (async()=>{
        const response=await fetch('/api/inquiry/student-activities',{cache:'no-store'});
        let data={};try{data=await response.json();}catch(error){}
        if(response.status===401){resumeSession=true;showLoginView({animate:false});}
        if(!response.ok)throw new Error(data.error||'탐구 활동 정보를 불러오지 못했습니다.');
        return Array.isArray(data.activities)?data.activities:[];
      })(),
      questsEnabled()?api('interactive-material-runs'):Promise.resolve(null)
    ]);
    if(stopped)return;
    if(taskResult.status==='fulfilled'&&Array.isArray(taskResult.value))taskResult.value.forEach(generalTaskActivity);
    else sourceErrors.tasks='일반 과제 정보를 확인하지 못했어요.';
    if(gameResult.status==='fulfilled'&&Array.isArray(gameResult.value))gameResult.value.forEach(gameActivity);
    else sourceErrors.games='게임 활동 정보를 확인하지 못했어요.';
    if(inquiryResult.status==='fulfilled'&&Array.isArray(inquiryResult.value))inquiryResult.value.forEach(inquiryActivity);
    else sourceErrors.inquiry='탐구 활동 정보를 확인하지 못했어요.';
    if(questsEnabled()){
      if(questResult.status==='fulfilled'&&Array.isArray(questResult.value))questResult.value.forEach(questActivity);
      else sourceErrors.quests='퀘스트를 불러오지 못했어요.';
    }
    loading=false;drawActivities();
  }
  group.onchange=drawActivities;
  drawActivities();
  loadExtraActivities().catch(()=>{if(!stopped){loading=false;sourceErrors.tasks='일반 과제 정보를 확인하지 못했어요.';sourceErrors.games='게임 활동 정보를 확인하지 못했어요.';sourceErrors.inquiry='탐구 활동 정보를 확인하지 못했어요.';drawActivities();}});

  const links=el('nav',null,{className:'student-home-links'});
  links.setAttribute('aria-label','내 기록·설정');
  links.append(el('p','내 기록·설정',{className:'student-home-links-title'}));
  if(typeof studentPrivacyView==='function')links.append(button('개인정보 안내·내 요청',()=>openUtilityPanel('privacy','내 기록·설정','개인정보 안내·내 요청'),true));
  if(typeof studentTasksView==='function')links.append(button('내 할 일·알림장 확인',()=>openUtilityPanel('tasks','내 기록·설정','내 할 일·알림장'),true));
  if(typeof studentPortfolioView==='function')links.append(button('내 성장 포트폴리오',()=>openUtilityPanel('portfolio','내 기록·설정','내 성장 포트폴리오'),true));
  if(typeof studentPicturePasswordView==='function'&&isCloudMode())links.append(button('그림 비밀번호 설정',()=>openUtilityPanel('picture','내 기록·설정','그림 비밀번호'),true));
  if(typeof renderViewSettingsPanel==='function')links.append(button('화면 맞춤·접근성 설정',()=>openUtilityPanel('settings','내 기록·설정','화면 맞춤·접근성 설정'),true));
  if(links.children.length>1)box.append(links);
  if(typeof classroomDiagnosticStudentHome==='function')classroomDiagnosticStudentHome(parent);

  const offlineCard=foldCard(parent,'오프라인 보관 과제');
  const offlineStatus=el('p','',{className:'muted'}),offlineList=el('div');
  add(offlineCard,
    el('p','온라인일 때 연 과제 1개를 이 기기에 암호화해 보관합니다. 보관 기간은 7일이며, 문제·안내·마감과 내 답안만 포함합니다. 첨부 파일·미디어·다른 학생 자료·제출 이력은 보관하지 않습니다.'),
    offlineStatus,offlineList);
  function onlineStateText(){
    return typeof navigator!=='undefined'&&navigator.onLine===false
      ?'지금 오프라인입니다. 보관된 과제는 서버 연결 없이 열 수 있습니다.'
      :'온라인입니다. 과제를 열면 이 기기의 오프라인 보관본이 최신 내용으로 갱신됩니다.';
  }
  async function drawOffline(){
    if(stopped)return;
    offlineStatus.textContent=onlineStateText();
    offlineList.replaceChildren();
    if(typeof EssayOffline==='undefined'||!EssayOffline.ready()){
      offlineCard.open=false;
      offlineList.append(el('p','로그인 후 기기 보관 키를 받으면 오프라인 보관 과제를 사용할 수 있습니다.',{className:'muted'}));
      return;
    }
    let rows=[];
    try{rows=await EssayOffline.listSnapshots();}
    catch(error){offlineCard.open=false;offlineList.append(el('p','오프라인 보관 목록을 확인하지 못했습니다. '+error.message,{className:'error'}));return;}
    if(!rows.length){offlineCard.open=false;offlineList.append(el('p','아직 이 기기에 보관한 과제가 없습니다. 온라인에서 과제를 열면 자동으로 보관됩니다.',{className:'muted'}));return;}
    offlineCard.open=true;
    rows.forEach(row=>{
      const item=el('div',null,{className:'card student-offline-item'});
      add(item,el('h3',row.title||'제목을 확인할 수 없는 보관본'),el('p',(row.subject?row.subject+' · ':'')+'보관 '+stamp(row.savedAt)+' · 만료 '+stamp(row.expiresAt)));
      if(row.dueAt)item.append(el('p','마감 '+stamp(row.dueAt)));
      const actions=el('div',null,{className:'toolbar'});
      if(!row.corrupt)actions.append(button('오프라인으로 열기',()=>studentAnswer(parent,row.assignmentId,{offline:true})));
      actions.append(button('이 기기에서 삭제',async()=>{if(!await appConfirm('서버의 문제와 답안은 유지됩니다. 이 기기의 오프라인 보관본을 삭제할까요?',{okLabel:'삭제',danger:true}))return;await EssayOffline.removeSnapshot(row.assignmentId);await drawOffline();},true));
      item.append(actions);
      if(row.corrupt)item.append(el('p','이 보관본은 해독할 수 없습니다. 삭제 후 온라인에서 다시 열어 주세요.',{className:'error'}));
      offlineList.append(item);
    });
  }
  const onConnectionChange=()=>{drawOffline().catch(()=>{});};
  if(typeof window!=='undefined'&&window.addEventListener){
    window.addEventListener('online',onConnectionChange);
    window.addEventListener('offline',onConnectionChange);
    studentHomeCleanup.push(()=>{window.removeEventListener('online',onConnectionChange);window.removeEventListener('offline',onConnectionChange);});
  }
  drawOffline().catch(()=>{});
}
