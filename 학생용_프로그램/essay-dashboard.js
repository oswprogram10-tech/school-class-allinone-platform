'use strict';
// The teacher's first screen ("오늘"). Moved out of essay.js as it is (plan 5-3); it uses the helpers and shared
// state essay.js declares at top level, so it must load right after essay.js (서버/essay_bundle_manifest.py).
async function dashboard(parent) {
  let stopped=false;
  document.body?.classList?.add('dashboard-view');
  const hero=role==='teacher'?teacherSiteHero(parent):null;
  cleanup=()=>{stopped=true;hero?.stop();document.body?.classList?.remove('dashboard-view');};
  if(hero)parent=hero.more;
  const classList=(Array.isArray(classes)?classes:[]).slice();
  const assignmentList=(Array.isArray(assignments)?assignments:[]).slice();
  const activeAssignments=assignmentList.filter(a=>a.state==='active');
  const scheduledCount=assignmentList.filter(a=>a.state==='scheduled').length;
  const closedCount=assignmentList.filter(a=>a.state==='closed'||a.state==='ended').length;
  const problemCount=Array.isArray(problems)?problems.length:null;
  const reports=new Map(), reportErrors=[];
  const actionItems=[];
  const actionErrors={grading:[],missing:[],general:[],peer:[],help:[]};
  let actionFilter='all', actionExpanded=false, actionSortMode='priority';
  const statsByClass=new Map(), statsErrors=[];
  let studentErrors=[];
  const studentsByClass=new Map();
  let studentSortMode='number';
  let memberships=0, uniqueStudents=0;
  const analyzeClasses=classList.filter(c=>c.owner===true||(Array.isArray(c.permissions)&&c.permissions.includes('analyze')));
  let setup=null;
  try{if(typeof teacherSetup!=='undefined')setup=teacherSetup;}catch(error){setup=null;}
  hero?.update({classes:classList.length,active:activeAssignments.length,scheduled:scheduledCount,closed:closedCount,problems:problemCount,setupDone:!setup||setup.completed===true});

  if(setup&&setup.completed!==true){
    const callout=el('section',null,{className:'setup-callout'});
    callout.append(el('h2','운영 설정이 아직 끝나지 않았어요'),el('p','기기·학교망 확인, 개인정보 처리, AI 연결을 정해 두면 수업 준비가 편해집니다. 지금 하지 않아도 앱은 그대로 쓸 수 있어요.'),button('설정 이어서 하기',()=>render('setup'),true));
    parent.append(callout);
  }

  const intro=el('section',null,{className:'dashboard-intro'});
  intro.setAttribute('aria-labelledby','dashboard-overview-title');
  const title=el('h2','프로그램 전체 현황',{id:'dashboard-overview-title',className:'dashboard-title'});
  const scope=el('p','접근 가능한 학급 범위를 확인하는 중입니다.',{className:'dashboard-scope'});
  scope.setAttribute('role','status');
  const scopeNote=el('p','이 요약은 상단에서 선택한 학급만이 아니라 내가 접근할 수 있는 활성 학급 전체를 기준으로 합니다.',{className:'dashboard-intro-note'});
  const introActions=el('div',null,{className:'dashboard-intro-actions'});
  const toolkitAction=button('수업 도구',async()=>{
    try{
      const toolkit=window.EssayToolkit;
      if(toolkit?.ready)await toolkit.ready;
      if(toolkit&&!$('toolkit-panel-overlay')&&typeof toolkit._init==='function'){
        const initialized=await toolkit._init();
        if(!initialized){notice('수업 도구를 불러오지 못했습니다. 화면을 새로고침한 뒤 다시 시도해 주세요.',true);return;}
      }
      if(toolkit?.open)return toolkit.open();
      const launcher=$('toolkit-launcher');
      if(launcher){launcher.click();return;}
      notice('수업 도구를 불러오지 못했습니다. 화면을 새로고침한 뒤 다시 시도해 주세요.',true);
    }catch(error){showError(error);}
  },true);
  toolkitAction.className='secondary dashboard-toolkit-action';
  toolkitAction.setAttribute('aria-label','공통 수업 도구 열기');
  introActions.append(toolkitAction,button('현황 새로고침',async()=>{
    await refresh();
    if(typeof onboardingView==='function')teacherSetup=await api('teacher-setup');
    await render('dashboard');
  },true));
  const introDetails=el('details',null,{className:'dashboard-intro-details'});
  introDetails.append(el('summary','집계 기준'),scopeNote);
  const introMain=el('div',null,{className:'dashboard-intro-main'});
  introMain.append(el('p','교사 대시보드',{className:'eyebrow'}),title,scope,introActions,introDetails);
  const introChart=el('div',null,{className:'dashboard-intro-chart'});
  introChart.hidden=true;
  intro.append(introMain,introChart);
  parent.append(intro);

  function dashboardNote(host, summary, detail) {
    let head=Array.from(host.children||[]).find(node=>node&&String(node.className||'').split(' ').includes('dashboard-card-head'));
    if(!head){head=el('div',null,{className:'dashboard-card-head'});host.append(head);}
    head.append(el('p',summary,{className:'dashboard-section-note dashboard-section-summary'}));
    const fold=el('details',null,{className:'dashboard-section-details'});
    fold.append(el('summary','자세히'),el('p',detail,{className:'dashboard-section-note'}));
    head.append(fold);
  }

  const summaryCard=card(parent,'핵심 요약');
  summaryCard.className='card dashboard-summary-card';
  const summaryBody=el('div');summaryCard.append(summaryBody);

  const actionCard=card(parent,'지금 처리할 일','01 · 처리 대기열');
  dashboardNote(actionCard,'처리할 일과 도움 요청을 모았습니다.','현재 진행 중인 서술형 과제와 게시된 일반 과제에서 교사가 처리할 수 있는 항목, 그리고 학급별 도움 요청을 한 목록에 모았습니다. 과제 마감일과 교사가 처리하지 못한 채 기다린 시간은 서로 다른 기준이므로 각각 따로 표시하며, 정렬 기준도 선택할 수 있습니다. 도움 요청은 요청 학생·활동·요청 시각·처리 상태를 표시하고 이 화면에서 확인·지원 완료로 처리할 수 있습니다.');
  const actionBody=el('div');actionBody.setAttribute('aria-live','polite');actionCard.append(actionBody);
  // In the teacher hero the to-do card leads, so it is inside the first screen (the intro and summary follow it).
  if(hero)parent.prepend(actionCard);
  // m9: 수업 열고 마치기. 처리 대기열 바로 다음에 둔다. 교사에게만 보이고, 기다리지 않는다.
  if(role==='teacher'&&typeof lessonRunSection==='function'){
    const lessonCard=card(parent,'수업 열고 마치기','오늘 · 수업');
    const lessonBody=el('div');lessonCard.append(lessonBody);
    if(hero){parent.prepend(lessonCard);parent.prepend(actionCard);}
    try{Promise.resolve(lessonRunSection(lessonBody)).catch(()=>{});}catch(error){}
  }
  // z6: 받은 공동 교사 초대가 있을 때만 처리 대기열 위에 한 줄 띠를 둔다. 실패하면 조용히 숨긴다.
  if(role==='teacher'&&isCloudMode()){
    api('my-class-invites').then(invites=>{
      if(stopped||!Array.isArray(invites)||!invites.length||!actionCard.parentNode)return;
      const banner=el('div',null,{className:'coteacher-banner',role:'status'});
      add(banner,el('p','공동 교사 초대 '+invites.length+'건이 있습니다.'),button('확인하기',()=>render('classes'),true));
      actionCard.parentNode.insertBefore(banner,actionCard);
    }).catch(()=>{});
  }
  showInquiryLiveBanners(actionCard,()=>stopped);
  // z7-start: 보호자 결석·지각·조퇴 알림이 확인을 기다릴 때만, 위쪽에서 고른 학급 하나만 불러 한 줄 띠를 둔다. 실패하면 조용히 숨긴다.
  if(role==='teacher'&&isCloudMode()&&classId){
    const noticeClassId=classId;
    api('absence-notices?class_id='+encodeURIComponent(noticeClassId)).then(result=>{
      const waiting=Array.isArray(result?.notices)?result.notices.filter(item=>item.status==='submitted').length:0;
      if(stopped||!waiting||noticeClassId!==classId||!actionCard.parentNode)return;
      const banner=el('div',null,{className:'coteacher-banner guardian-notice-banner',role:'status'});
      add(banner,el('p','보호자 결석·지각·조퇴 알림 '+waiting+'건'),button('출결 화면 열기',()=>{for(const group of arrangeTeacherNav(teacherNavGroups())||[]){const entry=(group.items||[]).find(item=>item.utility==='attendance');if(entry)return openUtilityPanel('attendance',group.label,entry.label);}},true));
      actionCard.parentNode.insertBefore(banner,actionCard);
    }).catch(()=>{});
  }
  // z7-end

  const split=el('div',null,{className:'dashboard-split'});
  parent.append(split);
  const assignmentCard=card(split,'과제 진행','02 · 과제');
  dashboardNote(assignmentCard,'제출·채점 현황을 한눈에 봅니다.','현재 제출 가능한 과제만 표시합니다. 제출·미제출은 과제별 대상 명부, 채점 대기는 제출 답안 중 아직 채점 완료·공개되지 않은 답안입니다.');
  const assignmentBody=el('div');assignmentCard.append(assignmentBody);

  const learningCard=card(split,'학습 결과','03 · 결과');
  dashboardNote(learningCard,'확정된 평가의 그룹별 결과입니다.','확정된 평가만 표시합니다. 서버가 같은 문제·평가 방식·루브릭으로 묶은 그룹별 결과이며, 서로 다른 그룹이나 평가 방식을 합산하지 않습니다. 개별 학생 이름과 점수는 개요에 표시하지 않습니다.');
  const learningBody=el('div');learningCard.append(learningBody);

  const readinessCard=card(parent,'처음 설정 남은 일','04 · 설정');
  dashboardNote(readinessCard,'처음 한 번 해 두면 좋은 설정입니다.','선생님이 직접 확인하고 저장한 내용입니다. 학교에서 따로 받아야 하는 승인은 학교 안내를 따라 주세요.');
  const readinessBody=el('div');readinessCard.append(readinessBody);

  const studentCard=card(parent,'학생 현황','06 · 학생');
  studentCard.className+=' dashboard-students-card';
  dashboardNote(studentCard,'선택한 학급 학생별 제출과 도움 요청입니다.','진행 중인 과제 가운데 이 학생이 대상인 과제의 제출 수와, 아직 끝나지 않은(요청·확인함) 도움 요청 수입니다. 점수와 평가 결과는 이 카드에 보이지 않습니다.');
  const studentBody=el('div');studentCard.append(studentBody);

  const featureCard=card(parent,'기능 영역','05 · 바로가기');
  dashboardNote(featureCard,'영역별 자료와 바로가기입니다.','각 영역의 현재 자료·상태와 기존 화면으로 가는 링크입니다. 메뉴 방문이나 메뉴 존재를 사용량으로 계산하지 않습니다.');
  const featureBody=el('div');featureCard.append(featureBody);

  function showLoading(host){
    const p=el('p','불러오는 중입니다.',{className:'dashboard-loading'});
    p.setAttribute('role','status');p.setAttribute('aria-live','polite');
    host.replaceChildren(p);
  }
  function showDashboardError(host,message){
    const p=el('p',message,{className:'dashboard-alert'});
    p.setAttribute('role','alert');host.replaceChildren(p);
  }
  function showEmpty(host,message){
    host.replaceChildren(el('p',message,{className:'dashboard-empty'}));
  }
  [summaryBody,actionBody,assignmentBody,learningBody,readinessBody,studentBody,featureBody].forEach(showLoading);

  const formatNumber=value=>Number(value).toLocaleString('ko-KR');
  const submittedStatus=s=>['submitted','resubmission_complete'].includes(s?.submission_status);
  const reportCounts=report=>{
    const students=Array.isArray(report?.students)?report.students:[];
    let submitted=0,pending=0;
    students.forEach(s=>{
      if(submittedStatus(s)){
        submitted++;
        if(!['graded','published'].includes(s.grading_status))pending++;
      }
    });
    return {total:students.length,submitted,missing:Math.max(0,students.length-submitted),pending};
  };
  function aggregateReports(){
    const result={total:0,submitted:0,missing:0,pending:0,loaded:0,unknown:0};
    activeAssignments.forEach(a=>{
      const report=reports.get(a.id);
      if(!report){result.unknown++;return;}
      const c=reportCounts(report);
      result.total+=c.total;result.submitted+=c.submitted;result.missing+=c.missing;result.pending+=c.pending;result.loaded++;
    });
    return result;
  }
  function openDashboardReport(a){
    setClassId(a.class_id);
    return openReport(parent,a.id);
  }
  function addBarLine(row,label,segments,total,ariaLabel){
    const line=el('span',null,{className:'dashboard-bar-line'});
    line.append(el('span',label,{className:'dashboard-bar-label'}));
    const track=el('span',null,{className:'dashboard-bar-track'});
    track.setAttribute('role','img');track.setAttribute('aria-label',ariaLabel);
    track.setAttribute('title',ariaLabel);
    segments.forEach(([kind,count])=>{
      if(!count||!total)return;
      const part=el('span','',{className:'dashboard-bar-segment dashboard-bar-'+kind});
      part.style.width=(count/total*100)+'%';part.setAttribute('aria-hidden','true');
      track.append(part);
    });
    if(!total||!segments.some(([,count])=>count>0))track.append(el('span','',{className:'dashboard-bar-empty'}));
    line.append(track);row.append(line);
  }
  function resultBar(label,valueText,ratio,ariaLabel){
    const row=el('div',null,{className:'dashboard-result-bar'});
    row.append(el('span',label,{className:'dashboard-result-bar-label'}),el('span',valueText,{className:'dashboard-result-value'}));
    const track=el('span',null,{className:'dashboard-result-track'});
    track.setAttribute('role','progressbar');track.setAttribute('aria-label',ariaLabel);
    track.setAttribute('aria-valuemin','0');track.setAttribute('aria-valuemax','100');
    track.setAttribute('aria-valuenow',String(Math.round(Math.max(0,Math.min(1,ratio))*100)));
    track.setAttribute('aria-valuetext',valueText);
    const fill=el('span','',{className:'dashboard-result-fill'});
    fill.style.width=(Math.max(0,Math.min(1,ratio))*100)+'%';fill.setAttribute('aria-hidden','true');
    track.append(fill);row.append(track);return row;
  }
  function submissionWaffle(aggregate){
    const partialReports=reportErrors.length>0;
    introChart.replaceChildren();
    const hidden=!activeAssignments.length||aggregate.loaded===0||aggregate.total===0;
    introChart.hidden=hidden;
    intro.className='dashboard-intro'+(hidden?' is-chart-hidden':'');
    if(hidden)return;
    const percentMode=aggregate.total>150;
    const cellCount=percentMode?100:aggregate.total;
    const doneCount=percentMode
      ?(aggregate.submitted>0?Math.max(1,Math.round(aggregate.submitted/aggregate.total*100)):0)
      :aggregate.submitted;
    const waffleLabel=`제출 완료 ${formatNumber(aggregate.submitted)}건, 미제출 ${formatNumber(aggregate.missing)}건, 제출 대상 ${formatNumber(aggregate.total)}건`;
    introChart.append(el('p','제출 현황 · 진행 중 과제의 제출 대상',{className:'eyebrow'}));
    const ratio=el('p',null,{className:'dashboard-intro-ratio-row'});
    ratio.append(el('span',formatNumber(aggregate.submitted),{className:'dashboard-intro-ratio'}),el('small','/ '+formatNumber(aggregate.total)+'건 제출 완료'));
    introChart.append(ratio);
    const waffle=el('div',null,{className:'dashboard-waffle'});
    waffle.setAttribute('role','img');
    waffle.setAttribute('aria-label',waffleLabel);
    waffle.setAttribute('title',waffleLabel);
    for(let index=0;index<cellCount;index++){
      const cell=el('span','',{className:'dashboard-waffle-cell '+(index<doneCount?'is-done':'is-miss')});
      cell.setAttribute('aria-hidden','true');
      waffle.append(cell);
    }
    introChart.append(waffle,el('p',`제출 완료 ${formatNumber(aggregate.submitted)} · 미제출 ${formatNumber(aggregate.missing)}`,{className:'dashboard-waffle-legend'}));
    const pendingLabel=`채점 대기 ${formatNumber(aggregate.pending)} / 제출 답안 ${formatNumber(aggregate.submitted)}`;
    introChart.append(el('p',pendingLabel,{className:'dashboard-waffle-meter-label'}));
    const meter=el('div',null,{className:'dashboard-waffle-meter'});
    meter.setAttribute('role','img');
    meter.setAttribute('aria-label',pendingLabel);
    meter.setAttribute('title',pendingLabel);
    const fill=el('span','',{className:'dashboard-waffle-meter-fill'});
    if(aggregate.submitted>0)fill.style.width=aggregate.pending>0?`max(3px, ${Math.min(1,aggregate.pending/aggregate.submitted)*100}%)`:'0%';
    fill.setAttribute('aria-hidden','true');
    meter.append(fill);introChart.append(meter);
    if(percentMode)introChart.append(el('p','한 칸 = 제출 대상의 1%',{className:'dashboard-waffle-caption'}));
    if(aggregate.submitted===0)introChart.append(el('p','제출 답안 없음',{className:'dashboard-waffle-caption'}));
    if(partialReports&&aggregate.loaded>0)introChart.append(el('p','확인된 과제만 포함',{className:'dashboard-waffle-caption'}));
  }
  function renderSummary(){
    const aggregate=aggregateReports();
    const studentKnown=classList.length-studentErrors.length;
    const studentValue=studentKnown===0&&classList.length>0?'—':formatNumber(uniqueStudents);
    const partialStudent=studentErrors.length>0;
    const partialReports=reportErrors.length>0;
    const reportValue=value=>{
      if(activeAssignments.length===0)return '0';
      if(partialReports&&aggregate.loaded===0)return '—';
      return formatNumber(value);
    };
    const grid=el('div',null,{className:'dashboard-summary-grid'});
    const metrics=[
      ['접근 가능한 학급',formatNumber(classList.length),'공동 학급 포함 · 활성 학급','classes'],
      ['고유 학생',studentValue,(memberships?`학급 소속 합계 ${formatNumber(memberships)}명`:'등록된 학생 없음')+(partialStudent?' · 일부 학급 확인 불가':''),'students'],
      ['진행 중 과제',formatNumber(activeAssignments.length),scheduledCount?`배포 예정 ${formatNumber(scheduledCount)}개 별도`:'현재 제출 가능한 과제','active'],
      ['제출 완료',reportValue(aggregate.submitted),aggregate.loaded?`제출 대상 ${formatNumber(aggregate.total)}건 기준`:'제출 대상 집계 없음','submitted'],
      ['미제출',reportValue(aggregate.missing),'진행 중 과제의 제출 대상 기준','missing'],
      ['채점 대기',reportValue(aggregate.pending),'제출 완료 답안 중 미채점','pending']
    ];
    metrics.forEach(([label,value,note,kind])=>{
      const item=el('div',null,{className:'dashboard-metric is-'+kind});
      item.setAttribute('aria-label',label+': '+value+'. '+note);
      item.append(el('span',value,{className:'dashboard-metric-value'}));
      const denominators={submitted:aggregate.total,missing:aggregate.total,pending:aggregate.submitted};
      const numerators={submitted:aggregate.submitted,missing:aggregate.missing,pending:aggregate.pending};
      const denominator=denominators[kind],numerator=numerators[kind];
      if(denominator>0&&value!=='—'){
        const ratio=Math.max(0,Math.min(1,numerator/denominator));
        const meterLabel=kind==='pending'
          ?`채점 대기 ${formatNumber(numerator)}건 / 제출 답안 ${formatNumber(denominator)}건`
          :`${label} ${formatNumber(numerator)}건 / 제출 대상 ${formatNumber(denominator)}건`;
        const meter=el('span',null,{className:'dashboard-metric-meter dashboard-metric-meter-'+kind});
        meter.setAttribute('role','img');
        meter.setAttribute('aria-label',meterLabel);
        meter.setAttribute('title',meterLabel);
        const fill=el('span','',{className:'dashboard-meter-fill'});
        fill.style.width=ratio>0?`max(3px, ${ratio*100}%)`:'0%';
        fill.setAttribute('aria-hidden','true');
        meter.append(fill);item.append(meter);
      }
      item.append(el('span',label,{className:'dashboard-metric-label'}),el('span',note,{className:'dashboard-metric-note'}));
      grid.append(item);
    });
    const summaryCaption=el('p','접근 가능한 학급 전체의 현재 상태입니다. 제출·채점 수치는 진행 중 과제의 제출 대상 명부를 기준으로 계산합니다.',{className:'dashboard-summary-caption'});
    summaryBody.replaceChildren(grid,summaryCaption);
    submissionWaffle(aggregate);
    if(partialReports&&aggregate.loaded>0){
      const warning=el('p','일부 진행 중 과제의 제출 현황을 불러오지 못해 합계는 확인된 과제만 포함합니다.',{className:'dashboard-warning'});
      warning.setAttribute('role','status');summaryBody.append(warning);
    }
    if(partialReports&&aggregate.loaded===0){
      const warning=el('p','진행 중 과제의 제출 현황을 불러오지 못해 제출·미제출·채점 수치를 표시하지 않습니다. 과제 화면에서 다시 확인해 주세요.',{className:'dashboard-warning'});
      warning.setAttribute('role','status');summaryBody.append(warning);
    }
    if(activeAssignments.length&&aggregate.loaded===0&&!partialReports){
      const warning=el('p','진행 중 과제의 제출 현황을 아직 불러오지 못했습니다.',{className:'dashboard-warning'});
      warning.setAttribute('role','status');summaryBody.append(warning);
    }
    if(!classList.length){
      summaryBody.append(el('p','아직 접근 가능한 활성 학급이 없습니다. 학급을 만들고 학생을 등록하면 이 화면에 현황이 표시됩니다.',{className:'dashboard-empty'}));
    }
  }
  function renderAssignments(){
    assignmentBody.replaceChildren();
    if(!activeAssignments.length){
      showEmpty(assignmentBody,'현재 진행 중인 과제가 없습니다. 배포 예정·마감·종료 과제는 이 그래프에서 제외됩니다.');
      const actions=el('div',null,{className:'dashboard-inline-actions'});
      actions.append(button('과제·채점 화면 열기',()=>render('assignments'),true));
      assignmentBody.append(actions);return;
    }
    if(reportErrors.length){
      const warning=el('p',`일부 과제의 제출 현황을 불러오지 못했습니다 (${reportErrors.length}개). 해당 과제는 아래에서 오류로 표시됩니다.`,{className:'dashboard-warning'});
      warning.setAttribute('role','status');assignmentBody.append(warning);
    }
    const legend=el('div',null,{className:'dashboard-chart-legend'});
    legend.setAttribute('aria-label','과제 진행 그래프 범례');
    [['submitted','제출 완료'],['missing','미제출'],['pending','채점 대기 (제출 답안 중)']].forEach(([kind,label])=>{
      const item=el('span',null,{className:'dashboard-legend-item'});
      const swatch=el('span','',{className:'dashboard-legend-swatch dashboard-legend-'+kind});
      swatch.setAttribute('aria-hidden','true');item.append(swatch,el('span',label));legend.append(item);
    });
    const list=el('div',null,{className:'dashboard-chart-list'});
    activeAssignments.forEach(a=>{
      const report=reports.get(a.id),counts=report?reportCounts(report):null;
      const className=a.class_name||classList.find(c=>c.id===a.class_id)?.name||'학급';
      const baseTitle=a.title||'제목 없는 과제';
      const titleText=a.bundle?`${a.bundle.title||baseTitle} · ${Number(a.bundle.position)+1}번 문항`:baseTitle;
      const row=button('',()=>openDashboardReport(a),true);
      row.className='dashboard-chart-row';row.dataset.assignmentId=a.id;
      const head=el('span',null,{className:'dashboard-chart-head'});
      head.append(el('span',titleText,{className:'dashboard-chart-title'}),el('span',className+' · '+assignmentStatus(a.state)+' · 마감 '+stamp(a.due_at),{className:'dashboard-chart-meta'}));
      row.append(head);
      if(!counts){
        row.setAttribute('aria-label',`${titleText}, ${className}, 제출 현황을 불러오지 못했습니다. 과제 상세 열기`);
        row.append(el('span','제출 현황을 불러오지 못했습니다.',{className:'dashboard-chart-error'}));
      }else{
        const aria=`${titleText}, ${className}, 제출 완료 ${counts.submitted}명, 미제출 ${counts.missing}명, 제출 대상 ${counts.total}명, 채점 대기 ${counts.pending}명. 과제 상세 열기`;
        row.setAttribute('aria-label',aria);
        addBarLine(row,'제출',[['submitted',counts.submitted],['missing',counts.missing]],counts.total,`제출 완료 ${counts.submitted}명, 미제출 ${counts.missing}명, 제출 대상 ${counts.total}명`);
        addBarLine(row,'채점',[['pending',counts.pending],['graded',Math.max(0,counts.submitted-counts.pending)]],counts.submitted,`채점 대기 ${counts.pending}명, 채점 완료·공개 ${Math.max(0,counts.submitted-counts.pending)}명, 제출 완료 ${counts.submitted}명 기준`);
        const axis=el('span',null,{className:'dashboard-bar-axis'});
        axis.append(el('span','0'),el('span','대상 '+formatNumber(counts.total)+'명'));
        row.append(axis);
        row.append(el('span',counts.total?`제출 ${counts.submitted} / 대상 ${counts.total} · 미제출 ${counts.missing} · 채점 대기 ${counts.pending}`:'제출 대상 0명',{className:'dashboard-chart-values'}));
      }
      list.append(row);
    });
    assignmentBody.append(legend,list,el('p',`막대를 누르면 해당 과제의 기존 제출 현황·채점 화면이 열립니다. 채점 막대의 분모는 제출 완료 답안 수입니다. 배포 예정 ${formatNumber(scheduledCount)}개, 마감·종료 ${formatNumber(closedCount)}개는 제외했습니다.`,{className:'dashboard-chart-hint'}));
  }
  function renderLearning(){
    learningBody.replaceChildren();
    if(!analyzeClasses.length){
      showEmpty(learningBody,'학습 분석 권한이 있는 학급이 없습니다. 공동 학급 권한은 학급·설정에서 확인할 수 있습니다.');
      const actions=el('div',null,{className:'dashboard-inline-actions'});
      actions.append(button('학급·설정 열기',()=>render('classes'),true));
      learningBody.append(actions);return;
    }
    const classesWithRecords=[],classesWithoutRecords=[];
    analyzeClasses.forEach(c=>{
      const result=statsByClass.get(c.id);
      if(!result){return;}
      if(result.error){return;}
      const groups=(Array.isArray(result.data?.groups)?result.data.groups:[]).filter(g=>Array.isArray(g.records)&&g.records.length);
      if(groups.length)classesWithRecords.push({room:c,groups});
      else classesWithoutRecords.push(c);
    });
    if(statsErrors.length){
      const warning=el('p',`일부 학급의 학습 결과를 불러오지 못했습니다 (${statsErrors.length}개). 해당 학급은 이 그래프에서 제외했습니다.`,{className:'dashboard-warning'});
      warning.setAttribute('role','status');learningBody.append(warning);
    }
    if(!classesWithRecords.length){
      if(classesWithoutRecords.length){
        showEmpty(learningBody,'분석 권한이 있는 학급에 아직 확정된 평가 기록이 없습니다. 확정·공개 전 채점은 학습 결과 그래프에 포함되지 않습니다.');
      }else if(!statsErrors.length){
        showEmpty(learningBody,'확정된 평가 기록이 없습니다.');
      }
      return;
    }
    const modeNames={score:'점수형',level:'수준형',feedback:'서술 피드백형'};
    classesWithRecords.forEach(({room,groups})=>{
      const classBox=el('div',null,{className:'dashboard-result-class'});
      const classHead=el('div',null,{className:'dashboard-result-class-head'});
      classHead.append(el('h3',room.name||'학급'),el('span',`${groups.length}개 평가 그룹`,{className:'dashboard-result-class-meta'}));
      classBox.append(classHead);
      groups.forEach(group=>{
        const mode=group.mode||'score';
        const sampledRecords=new Set((group.records||[]).map(r=>r.student_id)).size;
        const sample=Number(group.sample_students)||sampledRecords;
        const groupBox=el('article',null,{className:'dashboard-result-group'});
        const head=el('div',null,{className:'dashboard-result-head'});
        const titleBox=el('div',null,{className:'dashboard-result-title-box'});
        titleBox.append(el('h4',group.problem||'평가 결과',{className:'dashboard-result-title'}),el('p',`${modeNames[mode]||mode} · 학생별 최신 확정 평가 ${formatNumber(sample)}명`,{className:'dashboard-result-meta'}));
        head.append(titleBox);
        groupBox.append(head);
        if(mode==='score'){
          const maximum=Number(group.records[0]?.maximum)||(group.rubrics||[]).reduce((n,r)=>n+Number(r.max_score||0),0);
          const mean=group.mean===null||group.mean===undefined?null:Number(group.mean);
          if(mean!==null&&Number.isFinite(mean)&&maximum>0){
            groupBox.append(resultBar('총점 평균',`${mean.toFixed(2)} / ${maximum}`,mean/maximum,`총점 평균 ${mean.toFixed(2)}점, 만점 ${maximum}점`));
          }else{
            groupBox.append(el('p','확정된 점수형 집계가 없습니다.',{className:'dashboard-result-empty'}));
          }
          (group.rubrics||[]).forEach(rubric=>{
            const raw=group.criterion_means?.[rubric.id];
            const value=raw===null||raw===undefined?NaN:Number(raw);
            const max=Number(rubric.max_score)||0;
            if(Number.isFinite(value)&&max>0)groupBox.append(resultBar(rubric.label||'평가 기준',`${value.toFixed(2)} / ${max}`,value/max,`${rubric.label||'평가 기준'} 평균 ${value.toFixed(2)}점, 만점 ${max}점`));
          });
        }else if(mode==='level'){
          ['매우 잘함','잘함','보통','노력 필요'].forEach(level=>{
            const count=Number(group.levels?.[level])||0;
            groupBox.append(resultBar(level,`${formatNumber(count)}명`,sample?count/sample:0,`${level} ${count}명, 최신 확정 평가 ${sample}명 기준`));
          });
        }else{
          groupBox.append(el('p',`확정된 서술 피드백 ${formatNumber(sample)}명 · 점수 합산 없음`,{className:'dashboard-result-feedback'}));
        }
        const actions=el('div',null,{className:'dashboard-result-actions'});
        actions.append(button('학습 분석에서 보기',async()=>{setClassId(room.id);await render('statistics');},true));
        groupBox.append(actions);classBox.append(groupBox);
      });
      learningBody.append(classBox);
    });
    if(classesWithoutRecords.length)learningBody.append(el('p',`확정 평가 기록이 없는 분석 권한 학급 ${formatNumber(classesWithoutRecords.length)}개는 제외했습니다.`,{className:'dashboard-result-note'}));
    const excludedAnalyze=classList.length-analyzeClasses.length;
    if(excludedAnalyze>0)learningBody.append(el('p',`분석 권한이 없는 학급 ${formatNumber(excludedAnalyze)}개는 학습 결과에서 제외했습니다.`,{className:'dashboard-result-note'}));
    learningBody.append(el('p','그룹별 점수·수준·피드백을 서로 합산하지 않습니다. 세부 기간과 학생별 기록은 학습 분석 화면에서 확인하세요.',{className:'dashboard-chart-hint'}));
  }
  function renderReadiness(){
    if(!setup||typeof setup!=='object'||!setup.document||typeof setup.document!=='object'){
      showDashboardError(readinessBody,'운영 설정 상태를 불러오지 못했습니다. 설정 화면에서 현재 저장 상태를 확인해 주세요.');
      const actions=el('div',null,{className:'dashboard-inline-actions'});
      actions.append(button('설정 열기',()=>render('setup'),true));readinessBody.append(actions);return;
    }
    const doc=setup.document||{},policy=setup.policy||{};
    const testLabels={not_tested:'아직 안 함',passed:'확인함',needs_attention:'다시 확인 필요'};
    const device=doc.device_test||{},network=doc.network||{};
    const items=[];
    items.push(['개인 설정',setup.completed?'저장함':'설정 중',setup.completed?'내 계정에 저장되어 있습니다.':'설정 화면에서 내용을 채우고 저장해 주세요.',setup.completed?'ok':'neutral']);
    items.push(['실물 기기 확인',testLabels[device.status]||'아직 안 함',device.status==='passed'&&device.date?`확인함 · ${device.date}`:'학생이 쓰는 기기에서 한 번 열어 보고 "확인함"으로 저장해 주세요.',device.status==='passed'?'ok':device.status==='needs_attention'?'warn':'neutral']);
    items.push(['학교망 확인',testLabels[network.status]||'아직 안 함',network.status==='passed'?`확인함${network.date?' · '+network.date:''}`:'학교 와이파이에서 한 번 열어 보고 "확인함"으로 저장해 주세요.',network.status==='passed'?'ok':network.status==='needs_attention'?'warn':'neutral']);
    items.push(['개인정보 정책',policy.approved?'확인함':'아직 안 함',policy.approved?'정책을 확인했습니다.':'학생 기록을 얼마나 보관할지 정해 저장해 주세요.',policy.approved?'ok':'warn']);
    if(items.every(([,,,tone])=>tone==='ok')){
      readinessBody.replaceChildren(el('p','처음 설정을 모두 마쳤습니다.',{className:'readiness-summary'}));
      return;
    }
    const toneCounts={ok:0,warn:0,neutral:0};
    const grid=el('div',null,{className:'readiness-grid'});
    items.forEach(([label,value,detail,tone])=>{
      toneCounts[tone]=(toneCounts[tone]||0)+1;
      const item=el('div',null,{className:'readiness-item is-'+tone});
      const valueNode=el('span',value,{className:'readiness-value'});
      item.append(el('span',label,{className:'readiness-label'}),valueNode,el('span',detail,{className:'readiness-detail'}));
      grid.append(item);
    });
    const summary=el('p',`확인 완료 ${toneCounts.ok} / ${items.length} · 확인 전 ${toneCounts.neutral} · 주의 ${toneCounts.warn}`,{className:'readiness-summary'});
    const segments=el('div',null,{className:'readiness-segments'});
    segments.setAttribute('role','img');
    const segmentsLabel=`준비 항목 ${items.length}개 중 확인 완료 ${toneCounts.ok}개, 확인 전 ${toneCounts.neutral}개, 주의 ${toneCounts.warn}개`;
    segments.setAttribute('aria-label',segmentsLabel);
    segments.setAttribute('title',segmentsLabel);
    items.forEach(([label,value,,tone])=>{
      const segment=el('span','',{className:'readiness-segment is-'+tone});
      segment.setAttribute('title',label+' · '+value);
      segment.setAttribute('aria-label',label+' · '+value);
      segments.append(segment);
    });
    readinessBody.replaceChildren(summary,segments,grid);
    const actions=el('div',null,{className:'dashboard-inline-actions'});
    actions.append(button('설정 열기',()=>render('setup'),true));readinessBody.append(actions);
    readinessBody.append(el('p','표시된 내용은 선생님이 직접 확인해 저장한 기록입니다. 학교 승인은 학교 안내를 따라 주세요.',{className:'dashboard-chart-hint'}));
  }
  const actionLabels={grading:'채점 대기',missing:'미제출',general:'일반 과제 확인',peer:'동료 피드백 검토',help:'도움 요청'};
  const actionKeys=['grading','missing','general','peer','help'];
  const roomById=id=>classList.find(room=>room.id===id);
  const hasClassAction=(room,action)=>!!room&&(room.owner===true||(Array.isArray(room.permissions)&&room.permissions.includes(action)));
  const hasFullGrade=room=>!!room&&(room.owner===true||(hasClassAction(room,'grade')&&(!Array.isArray(room.subjects)||room.subjects.length===0)));
  const gradingAssignments=activeAssignments.filter(a=>hasFullGrade(roomById(a.class_id)));
  const gradeClasses=classList.filter(room=>hasClassAction(room,'grade'));
  const peerAssignments=activeAssignments.filter(a=>hasClassAction(roomById(a.class_id),'grade'));
  const helpClasses=classList.filter(room=>room.owner===true||hasClassAction(room,'read'));
  const helpStatusLabels={requested:'도움 요청',acknowledged:'확인함',resolved:'지원 완료'};
  const helpContextLabels={assignment:'과제',inquiry:'탐구 활동',game:'게임'};
  function timeValue(value){
    if(!value)return null;
    const parsed=Date.parse(value);
    return Number.isFinite(parsed)?parsed:null;
  }
  function waitLabel(value){
    const time=timeValue(value);
    if(time===null)return '';
    const hours=Math.max(0,Math.floor((Date.now()-time)/3600000));
    if(hours<1)return '1시간 미만 대기';
    if(hours<24)return hours+'시간 대기';
    return Math.floor(hours/24)+'일 대기';
  }
  // A01: the assignment deadline and the time a teacher has been waiting are
  // different clocks. Keep them as separate chips and separate sort keys so an
  // item can never look like it has been "waiting" since its due date.
  function actionDueMeta(item){
    const due=timeValue(item.dueAt);
    if(due===null)return {label:'마감일 미기록',kind:'none'};
    return due<Date.now()
      ?{label:'마감 지남 '+stamp(item.dueAt),kind:'overdue'}
      :{label:'마감 '+stamp(item.dueAt),kind:'due'};
  }
  function actionWaitMeta(item){
    const wait=timeValue(item.waitSince);
    if(wait===null)return null;
    return {label:'교사 처리 대기 '+waitLabel(item.waitSince),kind:'wait'};
  }
  function actionTiming(item){
    const due=actionDueMeta(item),wait=actionWaitMeta(item);
    return [due.label,wait?wait.label:null].filter(Boolean).join(' · ');
  }
  const actionSortLabels={
    priority:'우선순위(기한 지남 → 오래 대기 → 마감 임박)',
    due:'과제 마감일 순',
    wait:'교사 처리 대기 순',
    class:'학급·분류 순'
  };
  const actionSortNotes={
    priority:'기한이 지난 과제를 먼저, 그다음 교사가 오래 기다린 항목, 그다음 마감이 가까운 항목 순으로 보여 줍니다. 마감일과 대기 시간은 각각 다른 기준으로 계산합니다.',
    due:'과제 마감일이 빠른 항목부터 보여 줍니다. 마감일이 없는 항목은 뒤에 두며, 교사 처리 대기 시간은 정렬에 쓰지 않습니다.',
    wait:'교사가 처리하지 못한 채 기다린 시간이 긴 항목부터 보여 줍니다. 과제 마감일은 정렬에 쓰지 않습니다.',
    class:'학급 이름과 처리 분류 순으로 묶어 보여 줍니다. 마감일·대기 시간은 정렬에 쓰지 않습니다.'
  };
  function compareIds(a,b){return String(a.id||'').localeCompare(String(b.id||''));}
  function actionSort(a,b){
    const now=Date.now();
    const dueA=timeValue(a.dueAt),dueB=timeValue(b.dueAt),waitA=timeValue(a.waitSince),waitB=timeValue(b.waitSince);
    if(actionSortMode==='class'){
      return String(a.className||'').localeCompare(String(b.className||''))
        ||String(a.category||'').localeCompare(String(b.category||''))
        ||String(a.title||'').localeCompare(String(b.title||''))
        ||compareIds(a,b);
    }
    if(actionSortMode==='due'){
      if(dueA===null&&dueB===null)return compareIds(a,b);
      if(dueA===null)return 1;
      if(dueB===null)return -1;
      return dueA-dueB||compareIds(a,b);
    }
    if(actionSortMode==='wait'){
      if(waitA===null&&waitB===null)return compareIds(a,b);
      if(waitA===null)return 1;
      if(waitB===null)return -1;
      return waitA-waitB||compareIds(a,b);
    }
    if(a.category==='help'&&b.category==='help'&&!a.active&&!b.active){
      const solvedA=timeValue(a.resolvedAt||a.updatedAt),solvedB=timeValue(b.resolvedAt||b.updatedAt);
      if(solvedA!==null&&solvedB!==null&&solvedA!==solvedB)return solvedB-solvedA;
    }
    // priority: overdue deadline first, then longest teacher wait, then the
    // nearest upcoming deadline, then items with neither clock.
    const rank=item=>{
      if(item.due!==null&&item.due<now)return 0;
      if(item.wait!==null)return 1;
      if(item.due!==null)return 2;
      return 3;
    };
    const ra=rank({due:dueA,wait:waitA}),rb=rank({due:dueB,wait:waitB});
    if(ra!==rb)return ra-rb;
    if(ra===0||ra===2)return (dueA??Infinity)-(dueB??Infinity)||compareIds(a,b);
    if(ra===1)return (waitA??Infinity)-(waitB??Infinity)||compareIds(a,b);
    return compareIds(a,b);
  }
  function actionErrorsFor(key){
    if(key==='grading')return reportErrors.filter(a=>gradingAssignments.some(x=>x.id===a.id));
    if(key==='missing')return reportErrors;
    return actionErrors[key]||[];
  }
  function actionAvailable(key){
    if(!classList.length)return false;
    if(key==='grading')return classList.some(room=>hasFullGrade(room));
    if(key==='general'||key==='peer')return gradeClasses.length>0;
    if(key==='help')return helpClasses.length>0;
    return true;
  }
  function actionState(key){
    const available=actionAvailable(key),errors=actionErrorsFor(key);
    const rows=actionItems.filter(item=>item.category===key);
    const count=rows.reduce((sum,item)=>sum+item.count,0);
    if(!available)return {available:false,rows,count:null,errors};
    if(errors.length&&!rows.length)return {available:true,rows,count:null,errors};
    return {available:true,rows,count,errors,partial:errors.length>0};
  }
  function setActionFilter(key){
    actionFilter=key;actionExpanded=false;renderActionCenter();
  }
  function setActionSort(key){
    actionSortMode=Object.prototype.hasOwnProperty.call(actionSortLabels,key)?key:'priority';
    actionExpanded=false;renderActionCenter();
  }
  function openActionItem(item){
    setClassId(item.classId);
    if(item.category==='general'){
      if(typeof openTaskRecordsModal==='function')return openTaskRecordsModal(parent,item.taskId);
      return openAssignmentTab('general');
    }
    if(item.assignmentId){
      const preset=item.category==='grading'?'pending':item.category==='missing'?'missing':'';
      return openReport(parent,item.assignmentId,preset);
    }
    return render('assignments');
  }
  function helpStatusMeta(item){
    if(item.status==='acknowledged')return '확인 '+stamp(item.acknowledgedAt)+(item.acknowledgedBy?' · '+item.acknowledgedBy:'');
    if(item.status==='resolved')return '지원 완료 '+stamp(item.resolvedAt)+(item.resolvedBy?' · '+item.resolvedBy:'');
    return '요청 '+stamp(item.requestedAt);
  }
  function applyHelpData(classIdValue,data){
    const cid=data?.class_id||classIdValue;
    for(let index=actionItems.length-1;index>=0;index--){
      if(actionItems[index].category==='help'&&actionItems[index].classId===cid)actionItems.splice(index,1);
    }
    (Array.isArray(data?.items)?data.items:[]).forEach(request=>{
      if(!request||!request.id)return;
      actionItems.push({
        id:'help:'+request.id,
        category:'help',
        classId:request.class_id||cid,
        className:data.class_name||roomById(cid)?.name||'학급',
        requestId:request.id,
        contextType:request.context_type||'',
        contextId:request.context_id||'',
        title:request.context_title||'활동',
        studentName:request.student_name||'학생',
        studentId:request.student_id||'',
        status:request.status||'requested',
        statusLabel:request.status_label||helpStatusLabels[request.status]||'도움 요청',
        active:request.active===true,
        requestedAt:request.requested_at||null,
        updatedAt:request.updated_at||null,
        acknowledgedAt:request.acknowledged_at||null,
        acknowledgedBy:request.acknowledged_by||'',
        resolvedAt:request.resolved_at||null,
        resolvedBy:request.resolved_by||'',
        count:request.active===true||['requested','acknowledged'].includes(request.status)?1:0,
        dueAt:null,
        waitSince:request.active===true?(request.requested_at||null):null
      });
    });
    actionErrors.help=actionErrors.help.filter(room=>room.id!==cid);
  }
  async function loadHelpClass(classIdValue){
    try{
      const data=await api('help-requests?class_id='+encodeURIComponent(classIdValue));
      applyHelpData(classIdValue,data);
    }catch(error){
      actionErrors.help=actionErrors.help.filter(room=>room.id!==classIdValue);
      const room=roomById(classIdValue);
      if(room)actionErrors.help.push(room);
      notice(error.message||'도움 요청 목록을 다시 불러오지 못했습니다.',true);
    }
    renderActionCenter();
    if(restLoaded)renderStudents();
  }
  async function changeHelpStatus(item,status,trigger){
    const row=trigger.closest?.('.teacher-help-row');
    const buttons=row?Array.from(row.querySelectorAll('button')):[trigger];
    buttons.forEach(btn=>{btn.disabled=true;});
    const original=trigger.textContent;
    trigger.textContent='저장 중…';
    try{
      await api('help-request-status',{class_id:item.classId,request_id:item.requestId,status});
      notice(status==='acknowledged'?'도움 요청을 확인으로 표시했습니다.':'도움 요청을 지원 완료로 표시했습니다.');
      await loadHelpClass(item.classId);
    }catch(error){
      buttons.forEach(btn=>{btn.disabled=false;});
      trigger.textContent=original;
      notice(error.message||'도움 요청 상태를 저장하지 못했습니다.',true);
    }
  }
  function actionRow(item){
    if(item.category==='help')return helpRequestRow(item);
    const row=button('',()=>openActionItem(item),true);
    row.className='teacher-action-row';
    row.dataset.actionCategory=item.category;
    row.dataset.actionId=item.id;
    row.setAttribute('aria-label',`${actionLabels[item.category]} · ${item.className} · ${item.title} · ${formatNumber(item.count)}건 · ${actionTiming(item)} · 기존 처리 화면 열기`);
    const head=el('span',null,{className:'teacher-action-row-head'});
    const category=el('span',actionLabels[item.category],{className:'teacher-action-category'});
    const count=el('span',formatNumber(item.count)+'건',{className:'teacher-action-count'});
    head.append(category,count);
    if(Number.isFinite(item.total)&&item.total>0){
      const ratio=Math.max(0,Math.min(1,item.count/item.total));
      const ratioLabel=item.category==='missing'
        ?`대상 ${formatNumber(item.total)}명 중 ${formatNumber(item.count)}명`
        :`제출 답안 ${formatNumber(item.total)}건 중 ${formatNumber(item.count)}건`;
      const meter=el('span',null,{className:'teacher-action-meter is-'+(item.category==='missing'?'missing':'grading')});
      meter.setAttribute('role','img');
      meter.setAttribute('aria-label',ratioLabel);
      meter.setAttribute('title',ratioLabel);
      const fill=el('span','',{className:'teacher-action-meter-fill'});
      fill.style.width=ratio>0?`max(3px, ${ratio*100}%)`:'0%';
      fill.setAttribute('aria-hidden','true');
      meter.append(fill);
      head.append(meter,el('span',ratioLabel,{className:'teacher-action-ratio'}));
    }
    const title=el('span',item.title||'이름 없는 항목',{className:'teacher-action-title'});
    const meta=el('span',null,{className:'teacher-action-meta'});
    meta.append(el('span',item.className||'학급',{className:'teacher-action-class'}));
    const due=actionDueMeta(item),wait=actionWaitMeta(item);
    meta.append(el('span',due.label,{className:'teacher-action-clock teacher-action-due is-'+due.kind}));
    if(wait)meta.append(el('span',wait.label,{className:'teacher-action-clock teacher-action-wait'}));
    row.append(head,title,meta,el('span','기존 화면 열기',{className:'teacher-action-cta'}));
    return row;
  }
  function helpRequestRow(item){
    const row=el('div',null,{className:'teacher-action-row teacher-help-row'});
    row.dataset.actionCategory=item.category;
    row.dataset.actionId=item.id;
    const head=el('div',null,{className:'teacher-action-row-head'});
    const category=el('span',actionLabels[item.category],{className:'teacher-action-category'});
    const status=el('span',helpStatusLabels[item.status]||'도움 요청',{className:'teacher-help-status is-'+(item.status||'requested')});
    head.append(category,status);
    const title=el('span',`${item.studentName||'학생'} · ${item.title||'활동'}`,{className:'teacher-action-title'});
    const meta=el('span',null,{className:'teacher-action-meta'});
    meta.append(el('span',`${item.className||'학급'} · ${helpContextLabels[item.contextType]||'활동'} · ${helpStatusMeta(item)}`,{className:'teacher-action-class'}));
    const wait=actionWaitMeta(item);
    if(wait)meta.append(el('span',wait.label,{className:'teacher-action-clock teacher-action-wait'}));
    row.append(head,title,meta);
    const actions=el('div',null,{className:'teacher-help-actions'});
    if(item.status==='requested'){
      const confirmButton=button('확인',()=>changeHelpStatus(item,'acknowledged',confirmButton),true);
      confirmButton.className='teacher-help-action';
      confirmButton.setAttribute('aria-label',`${item.studentName||'학생'} 학생의 ${item.title||'활동'} 도움 요청 확인`);
      actions.append(confirmButton);
    }else if(item.status==='acknowledged'){
      const resolveButton=button('지원 완료',()=>changeHelpStatus(item,'resolved',resolveButton),true);
      resolveButton.className='teacher-help-action is-primary';
      resolveButton.setAttribute('aria-label',`${item.studentName||'학생'} 학생의 ${item.title||'활동'} 도움 요청 지원 완료`);
      actions.append(resolveButton);
    }else{
      actions.append(el('span','처리 완료',{className:'teacher-help-done'}));
    }
    if(item.contextType==='assignment'&&item.contextId){
      const openButton=button('과제 화면',()=>openReport(parent,item.contextId),true);
      openButton.className='secondary teacher-help-open';
      actions.append(openButton);
    }
    row.append(actions);
    return row;
  }
  function renderActionCenter(){
    actionBody.replaceChildren();
    if(!actionFilter||!actionKeys.includes(actionFilter))actionFilter='all';
    const states=Object.fromEntries(actionKeys.map(key=>[key,actionState(key)]));
    const availableKeys=actionKeys.filter(key=>states[key].available&&states[key].count!==null);
    const allCount=availableKeys.reduce((sum,key)=>sum+states[key].count,0);
    const filters=el('div',null,{className:'teacher-action-filters'});
    filters.setAttribute('role','group');filters.setAttribute('aria-label','처리 목록 분류');
    const makeFilter=(key,label,count,available,error)=>{
      const active=actionFilter===key;
      const btn=button('',()=>setActionFilter(key),true);
      btn.className='teacher-action-filter'+(active?' is-active':'')+(count===0?' is-zero':'');
      btn.setAttribute('aria-pressed',active?'true':'false');
      btn.append(el('span',label,{className:'teacher-action-filter-label'}),el('span',error?'확인 실패':available?(count===null?'—':formatNumber(count)):'권한 없음',{className:'teacher-action-filter-count'}));
      btn.setAttribute('aria-label',`${label}, ${error?'확인 실패':available?count===null?'확인 불가':formatNumber(count):'권한 없음'}`);
      if(!available)btn.disabled=true;
      filters.append(btn);
    };
    makeFilter('all','전체',allCount,true,false);
    actionKeys.forEach(key=>{
      const state=states[key];
      makeFilter(key,actionLabels[key],state.count,state.available,state.errors.length>0&&state.count===null);
    });
    if(!Object.prototype.hasOwnProperty.call(actionSortLabels,actionSortMode))actionSortMode='priority';
    const sortBar=el('div',null,{className:'teacher-action-sortbar'});
    const sortLabel=el('label',null,{className:'teacher-action-sort-label'});
    sortLabel.append(el('span','정렬 기준'));
    const sortSelect=el('select',null,{className:'teacher-action-sort','ariaLabel':'처리 목록 정렬 기준'});
    Object.entries(actionSortLabels).forEach(([value,label])=>option(sortSelect,value,label));
    sortSelect.value=actionSortMode;
    sortSelect.onchange=()=>setActionSort(sortSelect.value);
    sortLabel.append(sortSelect);
    sortBar.append(sortLabel,el('p',actionSortNotes[actionSortMode],{className:'teacher-action-sort-note'}));
    const rows=actionFilter==='all'?actionItems.slice():actionItems.filter(item=>item.category===actionFilter);
    rows.sort(actionSort);
    const visible=actionExpanded?rows:rows.slice(0,6);
    const list=el('div',null,{className:'teacher-action-list'});
    visible.forEach(item=>list.append(actionRow(item)));
    const notices=el('div',null,{className:'teacher-action-notices'});
    notices.setAttribute('role','status');
    const selectedKeys=actionFilter==='all'?actionKeys:[actionFilter];
    selectedKeys.forEach(key=>{
      const state=states[key];
      if(!state.available)notices.append(el('p',`${actionLabels[key]}: 이 작업을 처리할 권한이 있는 학급이 없습니다.`,{className:'dashboard-warning'}));
      else if(state.errors.length&&state.count===null)notices.append(el('p',`${actionLabels[key]}: 항목을 불러오지 못했습니다. 잠시 후 다시 확인해 주세요.`,{className:'dashboard-warning'}));
      else if(state.partial)notices.append(el('p',`${actionLabels[key]}: 일부 항목을 불러오지 못해 확인된 항목만 표시합니다.`,{className:'dashboard-warning'}));
    });
    const anyUnavailable=actionKeys.some(key=>!states[key].available);
    const anyErrors=actionKeys.some(key=>states[key].errors.length>0);
    const anyAvailable=actionKeys.some(key=>states[key].available);
    if(actionFilter!=='all'&&!rows.length&&!notices.querySelector?.('p'))notices.append(el('p','선택한 분류에 현재 처리할 항목이 없습니다.',{className:'dashboard-empty'}));
    if(!actionItems.length&&actionFilter==='all'&&!anyUnavailable&&!anyErrors){
      notices.replaceChildren(el('p','지금 처리할 일이 없습니다.',{className:'dashboard-empty'}));
    }
    if(!actionItems.length&&!anyAvailable){
      notices.replaceChildren(el('p','처리 목록을 확인할 수 있는 학급 권한이 없습니다.',{className:'dashboard-empty'}));
    }
    actionBody.append(filters,sortBar,notices,list);
    if(rows.length>6){
      const more=button(actionExpanded?'접기':'더 보기 ('+formatNumber(rows.length-6)+'개)',()=>{actionExpanded=!actionExpanded;renderActionCenter();},true);
      more.className='teacher-action-more';
      actionBody.append(more);
    }
    if(Object.values(states).some(state=>state.errors.length)||!Object.values(states).some(state=>state.available)){
      const retry=button('다시 확인',()=>render('dashboard'),true);
      retry.className='teacher-action-retry';
      actionBody.append(retry);
    }
  }
  const studentSortSelect=el('select',null,{className:'dashboard-student-sort'});
  studentSortSelect.setAttribute('aria-label','학생 정렬');
  [['number','번호순'],['attention','먼저 살펴볼 학생']].forEach(([value,text])=>studentSortSelect.append(el('option',text,{value})));
  studentSortSelect.onchange=()=>{studentSortMode=studentSortSelect.value;renderStudents();};
  let studentFetch=null;
  function renderStudents(){
    if(!classId){showEmpty(studentBody,'위쪽에서 학급을 고르면 학생별 현황이 보입니다.');return;}
    const roster=studentsByClass.get(classId);
    if(!roster){
      if(studentFetch!==classId){
        studentFetch=classId;
        const requested=classId;
        showLoading(studentBody);
        api('students?class_id='+encodeURIComponent(requested)).then(list=>{
          if(stopped)return;
          studentsByClass.set(requested,Array.isArray(list)?list:[]);
          studentFetch=null;renderStudents();
        }).catch(error=>{studentFetch=null;if(!stopped&&requested===classId)showDashboardError(studentBody,error.message||'학생 명단을 불러오지 못했습니다.');});
      }
      return;
    }
    const classAssignments=activeAssignments.filter(a=>a.class_id===classId);
    const helps=actionItems.filter(item=>item.category==='help'&&item.classId===classId);
    const rows=studentStatusRows(roster,classAssignments,reports,helps,studentSortMode);
    if(!rows.length){showEmpty(studentBody,'이 학급에 등록된 학생이 없습니다.');return;}
    const list=el('div',null,{className:'dashboard-student-list'});
    list.setAttribute('role','list');
    rows.forEach(row=>{
      const line=el('div',null,{className:'dashboard-student-row'});
      line.setAttribute('role','listitem');
      const submit=el('div',null,{className:'dashboard-student-submit'});
      if(row.total===0)submit.append(el('span','진행 중 과제 없음',{className:'muted dashboard-student-none'}));
      else{
        const text=`제출 ${row.submitted} / ${row.total}`;
        submit.append(el('span',text,{className:'dashboard-student-count'}),tgBarSvg([{value:row.submitted,kind:'done'},{value:row.missing,kind:'miss'}],{label:`${row.name} ${text}`}));
      }
      if(row.unknown>0)submit.append(el('small','일부 과제 확인 중',{className:'muted dashboard-student-pending'}));
      const help=el('div',null,{className:'dashboard-student-help'});
      if(row.help>0){
        const badge=button('도움 요청 '+row.help,()=>{actionCard.scrollIntoView?.({behavior:'smooth',block:'start'});},true);
        badge.className='secondary dashboard-student-help-badge';
        badge.setAttribute('aria-label',`${row.name} 도움 요청 ${row.help}건, 처리 대기열로 이동`);
        help.append(badge);
      }else help.append(el('span','없음',{className:'muted'}));
      line.append(el('span',String(row.number??''),{className:'dashboard-student-number'}),el('strong',row.name,{className:'dashboard-student-name'}),submit,help);
      list.append(line);
    });
    const bar=el('div',null,{className:'dashboard-student-toolbar'});
    const sortLabel=el('label','정렬 ',{className:'dashboard-student-sort-label'});
    sortLabel.append(studentSortSelect);
    bar.append(sortLabel);
    studentBody.replaceChildren(bar,list);
  }
  function renderFeatures(){
    const aggregate=aggregateReports();
    const reportPartial=reportErrors.length>0;
    const featureGrid=el('div',null,{className:'dashboard-feature-grid'});
    const addFeature=(iconKey,title,description,metric,note,actionLabel,action)=>{
      const box=el('article',null,{className:'dashboard-feature'});
      const icon=el('span','',{className:'dashboard-feature-icon is-'+iconKey});
      icon.setAttribute('aria-hidden','true');
      box.append(icon,el('h3',title),el('p',description,{className:'dashboard-feature-description'}),el('p',metric,{className:'dashboard-feature-metric'+(iconKey==='activity'?' is-muted':'')}),...(note?[el('p',note,{className:'dashboard-feature-note'})]:[]));
      const actions=el('div',null,{className:'dashboard-feature-actions'});
      actions.append(button(actionLabel,action,true));box.append(actions);featureGrid.append(box);
    };
    addFeature('lesson','수업하기','과제 배포·제출·채점으로 이어지는 영역',`${formatNumber(activeAssignments.length)}개 진행 중${aggregate.loaded?` · ${formatNumber(aggregate.pending)}건 채점 대기`:''}`,reportPartial?'일부 과제 제출 현황 확인 불가':'현재 제출 가능한 과제 기준','과제·채점 열기',()=>render('assignments'));
    addFeature('materials','자료 준비','문제은행·교육과정·수업 템플릿 영역',problemCount===null?'자료 수 확인 불가':`${formatNumber(problemCount)}개 문제은행 자료`,'내 문제은행의 보관 제외 자료 수 · 사용량 아님','문제은행 열기',()=>render('problems'));
    addFeature('activity','활동·기록','탐구·게임·투표·학습 분석 영역','사용량 집계 데이터 없음','','학습 분석 열기',()=>render('statistics'));
    addFeature('classes','학급·설정','학급·학생·공동 운영·개인정보 설정 영역',`${formatNumber(classList.length)}개 학급 접근`,'공동 학급 포함 · 활성 학급 기준','학급 관리 열기',()=>render('classes'));
    featureBody.replaceChildren(featureGrid);
    featureBody.append(el('p','영역별 실제 자료 수와 현재 상태만 표시합니다. 메뉴가 있다는 사실이나 방문 횟수를 기능 사용량으로 간주하지 않습니다.',{className:'dashboard-chart-hint'}));
  }

  // Ask at most six at a time, in the order asked. What is still waiting when the teacher leaves this view is not sent.
  const waitingCalls=[];let callsOut=0;
  const sendWaiting=()=>{
    if(stopped){waitingCalls.splice(0).forEach(job=>job.reject(new Error('stopped')));return;}
    while(callsOut<6&&waitingCalls.length){
      const job=waitingCalls.shift();callsOut++;
      api(job.path).then(job.resolve,job.reject).finally(()=>{callsOut--;sendWaiting();});
    }
  };
  const ask=path=>new Promise((resolve,reject)=>{waitingCalls.push({path,resolve,reject});sendWaiting();});
  // Set once the student and learning-result data has been drawn; until then a help-request change does not redraw the student card.
  let restLoaded=false;

  try{
    // The to-do card leads the screen: its four kinds of request are asked first and it is drawn as soon as they answered.
    const reportLoad=Promise.allSettled(activeAssignments.map(a=>ask('submissions?assignment_id='+encodeURIComponent(a.id))));
    const helpLoad=Promise.allSettled(helpClasses.map(c=>ask('help-requests?class_id='+encodeURIComponent(c.id))));
    const taskLoad=Promise.allSettled(gradeClasses.map(c=>ask('general-tasks?class_id='+encodeURIComponent(c.id))));
    const peerLoad=Promise.allSettled(peerAssignments.map(a=>ask('peer-reviews-teacher?assignment_id='+encodeURIComponent(a.id)+'&status=pending_review')));
    const studentLoad=Promise.allSettled(classList.map(c=>ask('students?class_id='+encodeURIComponent(c.id))));
    const statsLoad=Promise.allSettled(analyzeClasses.map(c=>ask('statistics?class_id='+encodeURIComponent(c.id))));
    const [reportResults,taskResults,peerResults,helpResults]=await Promise.all([reportLoad,taskLoad,peerLoad,helpLoad]);
    if(stopped)return;
    reportResults.forEach((result,index)=>{
      const a=activeAssignments[index];
      if(result.status==='fulfilled'&&result.value&&Array.isArray(result.value.students))reports.set(a.id,result.value);
      else reportErrors.push(a);
    });
    taskResults.forEach((result,index)=>{
      const room=gradeClasses[index];
      if(result.status!=='fulfilled'||!Array.isArray(result.value)){
        actionErrors.general.push(room);
        return;
      }
      result.value.forEach(task=>{
        if(task.status!=='published')return;
        const count=Number(task.stats?.completed)||0;
        if(count<1)return;
        actionItems.push({
          id:'general:'+task.id,
          category:'general',
          classId:room.id,
          className:room.name||'학급',
          taskId:task.id,
          title:task.title||'일반 과제',
          count,
          dueAt:task.due_at||null,
          waitSince:null
        });
      });
    });
    peerResults.forEach((result,index)=>{
      const assignment=peerAssignments[index];
      if(result.status!=='fulfilled'||!Array.isArray(result.value)){
        actionErrors.peer.push(assignment);
        return;
      }
      const reviews=result.value.filter(review=>review.status==='pending_review');
      const count=reviews.length;
      if(!count)return;
      const oldest=reviews.reduce((value,review)=>{
        const time=timeValue(review.created_at);
        return time!==null&&(value===null||time<value)?time:value;
      },null);
      actionItems.push({
        id:'peer:'+assignment.id,
        category:'peer',
        classId:assignment.class_id,
        className:assignment.class_name||roomById(assignment.class_id)?.name||'학급',
        assignmentId:assignment.id,
        title:assignment.title||'과제',
        count,
        dueAt:assignment.due_at||null,
        waitSince:oldest!==null?new Date(oldest).toISOString():null
      });
    });
    helpClasses.forEach((room,index)=>{
      const result=helpResults[index];
      if(!result||result.status!=='fulfilled'||!result.value||!Array.isArray(result.value.items)){
        actionErrors.help.push(room);
        return;
      }
      applyHelpData(room.id,result.value);
    });
    activeAssignments.forEach(assignment=>{
      const report=reports.get(assignment.id);
      if(!report)return;
      const room=roomById(assignment.class_id);
      const counts=reportCounts(report);
      const pendingStudents=Array.isArray(report.students)?report.students.filter(s=>submittedStatus(s)&&!['graded','published'].includes(s.grading_status)):[];
      if(counts.pending&&hasFullGrade(room)){
        const oldest=pendingStudents.reduce((value,student)=>{
          const time=timeValue(student.submitted_at);
          return time!==null&&(value===null||time<value)?time:value;
        },null);
        actionItems.push({
          id:'grading:'+assignment.id,
          category:'grading',
          classId:assignment.class_id,
          className:assignment.class_name||room?.name||'학급',
          assignmentId:assignment.id,
          title:assignment.title||'과제',
          count:counts.pending,
          total:counts.submitted,
          dueAt:assignment.due_at||null,
          waitSince:oldest!==null?new Date(oldest).toISOString():null
        });
      }
      if(counts.missing){
        actionItems.push({
          id:'missing:'+assignment.id,
          category:'missing',
          classId:assignment.class_id,
          className:assignment.class_name||room?.name||'학급',
          assignmentId:assignment.id,
          title:assignment.title||'과제',
          count:counts.missing,
          total:counts.total,
          dueAt:assignment.due_at||null,
          waitSince:null
        });
      }
    });
    renderActionCenter();renderAssignments();
    const [studentResults,statsResults]=await Promise.all([studentLoad,statsLoad]);
    if(stopped)return;
    const studentSet=new Set();
    studentResults.forEach((result,index)=>{
      const room=classList[index];
      if(result.status==='fulfilled'&&Array.isArray(result.value)){
        if(room?.id)studentsByClass.set(room.id,result.value);
        memberships+=result.value.length;
        result.value.forEach(s=>{if(s&&s.id)studentSet.add(s.id);});
      }else studentErrors.push(room?.id||index);
    });
    uniqueStudents=studentSet.size;
    if(classList.length===0)studentErrors=[];
    statsResults.forEach((result,index)=>{
      const room=analyzeClasses[index];
      if(result.status==='fulfilled'&&result.value&&Array.isArray(result.value.groups))statsByClass.set(room.id,{data:result.value});
      else statsErrors.push(room);
    });
    aggregateReports();
    const warningParts=[];
    if(studentErrors.length)warningParts.push(`학생 수 ${studentErrors.length}개 학급 확인 불가`);
    if(reportErrors.length)warningParts.push(`제출 현황 ${reportErrors.length}개 과제 확인 불가`);
    if(statsErrors.length)warningParts.push(`학습 결과 ${statsErrors.length}개 학급 확인 불가`);
    if(actionErrors.help.length)warningParts.push(`도움 요청 ${actionErrors.help.length}개 학급 확인 불가`);
    if(classList.length){
      scope.textContent=`데이터 범위: 접근 가능한 활성 학급 전체 ${formatNumber(classList.length)}개 · 고유 학생 ${studentErrors.length&&uniqueStudents===0?'확인 불가':formatNumber(uniqueStudents)}명 · 진행 중 과제 ${formatNumber(activeAssignments.length)}개`;
      scopeNote.textContent='상단의 학급 선택은 상세 화면 이동에 사용됩니다. 이 요약은 공동 학급을 포함해 내가 접근할 수 있는 학급 전체를 집계합니다.';
    }else{
      scope.textContent='데이터 범위: 접근 가능한 활성 학급이 없습니다.';
      scopeNote.textContent='학급을 만들고 학생을 등록하면 프로그램 현황이 표시됩니다. 상단의 학급 선택은 상세 화면 이동에 사용됩니다.';
    }
    if(warningParts.length)scopeNote.textContent+=' '+warningParts.join(' · ')+'.';
    restLoaded=true;
    renderSummary();renderLearning();renderReadiness();renderStudents();renderFeatures();
    if(hero){const aggregate=aggregateReports();hero.update({loaded:aggregate.loaded>0||activeAssignments.length===0,pending:aggregate.pending,missing:aggregate.missing,students:uniqueStudents});}
  }catch(error){
    if(stopped)return;
    scope.textContent='데이터 범위를 확인하지 못했습니다.';
    scopeNote.textContent='대시보드 데이터를 불러오는 중 오류가 발생했습니다. 현황 새로고침을 눌러 다시 시도해 주세요.';
    [summaryBody,actionBody,assignmentBody,learningBody,readinessBody,studentBody,featureBody].forEach(host=>showDashboardError(host,error.message||'현황을 불러오지 못했습니다.'));
  }
}
