'use strict';
const $ = id => document.getElementById(id);
const role = document.body.dataset.role;
let user, classes = [], problems = [], assignments = [], classId = '', currentView = 'dashboard';
let cleanup = () => {};
let beforeNavigate=async()=>{},reportFilter='',resumeSession=false;
function el(tag, value, props = {}) {
  const e = document.createElement(tag);
  if (value !== undefined && value !== null) e.textContent = value;
  Object.assign(e, props);
  return e;
}
function add(parent, ...nodes) { parent.append(...nodes); return parent; }
function button(label, action, secondary = false) {
  const b = el('button', label, {type:'button', className:secondary?'secondary':''});
  b.onclick = () => Promise.resolve().then(async()=>{if(b.dataset.busy==='true')return;b.dataset.busy='true';try{return await action();}finally{b.dataset.busy='false';}}).catch(showError);
  return b;
}
function notice(message = '', error = false) { $('notice').textContent = message; $('notice').className = error?'error':''; }
function showError(error) { notice(error.message || String(error), true); }
function credentialModal(title, message) {
  // One-time codes belong only in this explicitly opened dialog, never in the
  // persistent/live-region notice where they could remain after dismissal.
  notice('');
  const root = $('workspace');
  if (!root) return;
  const previousFocus = document.activeElement;
  const backdrop = el('div', null, {className:'credential-modal-backdrop'});
  const dialog = el('section', null, {className:'credential-modal', role:'dialog', ariaModal:'true', ariaLabel:title});
  const codeBox = el('pre', message, {className:'credential-code-box'});
  const copyBtn = button('내용 복사', async () => {
    if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
      try {
        await navigator.clipboard.writeText(message);
        copyBtn.textContent = '복사 완료';
      } catch {
        copyBtn.textContent = '복사 실패 — 내용을 선택해 복사해 주세요';
      }
    } else {
      copyBtn.textContent = '자동 복사 불가 — 내용을 선택해 복사해 주세요';
    }
  }, true);
  const printBtn = button('이 화면 인쇄', () => { if (typeof window !== 'undefined') window.print?.(); }, true);
  const closeBtn = button('확인·닫기', () => {
    backdrop.remove();
    document.body.classList?.remove('credential-modal-open');
    notice('');
    previousFocus?.focus?.();
  });
  const actions = el('div', null, {className:'actions'});
  add(actions, copyBtn, printBtn, closeBtn);
  add(dialog, el('h3', title), codeBox, actions);
  dialog.onkeydown = event => {
    if (event.key === 'Escape') {
      event.preventDefault();
      closeBtn.click();
      return;
    }
    if (event.key !== 'Tab') return;
    const focusable = Array.from(dialog.querySelectorAll('button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'));
    if (!focusable.length) {
      event.preventDefault();
      dialog.focus?.();
    } else if (event.shiftKey && document.activeElement === focusable[0]) {
      event.preventDefault();
      focusable[focusable.length - 1].focus();
    } else if (!event.shiftKey && document.activeElement === focusable[focusable.length - 1]) {
      event.preventDefault();
      focusable[0].focus();
    }
  };
  backdrop.append(dialog);
  root.append(backdrop);
  document.body.classList?.add('credential-modal-open');
  closeBtn.focus?.();
}
async function api(path, data) {
  const options=data === undefined ? {cache:'no-store'} : {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)
  };
  let response;
  for(let attempt=0;;attempt++){
    try{response=await fetch('/api/essay/'+path,options);break;}
    catch(error){
      // Retry only read requests on a transient transport failure. Writes need
      // their existing receipt/manual retry flow to avoid duplicate actions.
      if(data!==undefined||attempt>=2)throw error;
      await new Promise(resolve=>setTimeout(resolve,attempt?450:150));
    }
  }
  const result = await response.json();
  if (!response.ok) { const error = new Error(result.error || '요청을 처리하지 못했습니다.'); error.status = response.status;if(response.status===401&&user&&path!=='login'){resumeSession=true;$('auth').hidden=false;}throw error; }
  return result;
}
function field(parent, label, name, value = '', type = 'text') {
  const input = el(type==='textarea'?'textarea':type==='select'?'select':'input', null, {name});
  if (input.tagName === 'INPUT') input.type = type;
  if (type !== 'select') input.value = value;
  add(parent, add(el('label',label),input));
  return input;
}
function card(parent, title) { const box = el('section',null,{className:'card'}); if(title) box.append(el('h2',title)); parent.append(box); return box; }
function option(select,value,label) { select.append(el('option',label,{value})); }
function empty(parent, message) { parent.append(el('p',message,{className:'muted'})); }
function stamp(value) { return value?new Date(value).toLocaleString('ko-KR'):'—'; }
const statusNames={not_started:'미시작',draft:'작성 중',submitted:'제출 완료',resubmission_complete:'재제출 완료',revision_allowed:'수정 가능',ungraded:'미채점',grading:'채점 중',graded:'채점 완료',published:'결과 공개',active:'진행 중',scheduled:'배포 예정',closed:'마감',ended:'종료'};
const status = value => statusNames[value] || value || '미시작';
const assignmentStatus=value=>value==='draft'?'임시 저장':status(value);
function localDate(value) { return value?new Date(value).toISOString():null; }
async function refresh() {
  assignments = await api('assignments');
  if(role==='teacher') {
    [classes,problems] = await Promise.all([api('classes'),api('problems')]);
    if(!classes.some(c=>c.id===classId)) classId = classes[0]?.id || '';
  }
}
async function start() {
  if(user.role!==role) { await api('logout',{}); throw new Error('이 화면에 맞는 계정으로 로그인해 주세요.'); }
  $('auth').hidden=true; $('logout').hidden=false; $('identity').textContent=user.name;
  $('workspace').hidden=false; await refresh();
  if(role==='student'&&typeof EssayOffline!=='undefined'){
    try{const protectedKey=await api('offline-key');await EssayOffline.unlock(user.id,protectedKey.key);}
    catch(error){EssayOffline.lock();notice('기기 보관을 사용하지 못했습니다. 서버 저장은 가능합니다. '+error.message,true);}
  }
  if(role==='teacher'&&typeof onboardingView==='function'){teacherSetup=await api('teacher-setup');if(!teacherSetup.completed)currentView='setup';}
  await render();
}
async function render(view=currentView) {
  await beforeNavigate();beforeNavigate=async()=>{};
  cleanup(); cleanup=()=>{}; currentView=view;
  const root=$('workspace'); root.replaceChildren();
  if(role==='student') { studentHome(root); return; }
  const top=el('div',null,{className:'toolbar'});
  const select=el('select',null,{'ariaLabel':'학급 선택'});
  option(select,'','학급을 선택해 주세요'); classes.forEach(c=>option(select,c.id,c.name)); select.value=classId;
  select.onchange=async()=>{try{await beforeNavigate();classId=select.value;await render();}catch(error){select.value=classId;showError(error);}};
  add(top,select,el('span','담당 학급의 자료만 표시됩니다.',{className:'muted'})); root.append(top);
  const layout=el('div',null,{className:'layout'}),nav=el('aside',null,{className:'sidebar',ariaLabel:'교사 메뉴'}),content=el('div');
  const navGroups=[
    ['수업·진행',[['dashboard','대시보드'],['assignments','과제·제출·채점'],...(typeof foundationView==='function'?[['foundation','수업·공동 운영']]:[])]],
    ['출제·수업 자료',[['problems','문제은행·출제'],...(typeof curriculumView==='function'?[['curriculum','교육과정 자료']]:[]),...(typeof lessonTemplatesView==='function'?[['templates','수업 템플릿·약속']]:[])]],
    ['분석·확장',[['statistics','학습 분석'],...(typeof stage4View==='function'?[['stage4','학습 확장·관측 (4단계)']]:[])]],
    ['학급·운영 설정',[['classes','학급·학생 관리'],['records','자료·운영 설정'],['setup','내 운영 설정']]]
  ];
  navGroups.forEach(([groupTitle,items])=>{
    nav.append(el('h2',groupTitle,{className:'sidebar-group-label'}));
    items.forEach(([v,label])=>nav.append(button(label,()=>render(v),v!==view)));
  });
  if(typeof renderViewSettingsPanel==='function')nav.append(button('화면 맞춤 설정',()=>renderViewSettingsPanel(content),true));
  add(layout,nav,content);root.append(layout);
  return Promise.resolve(({dashboard:dashboard,classes:classView,problems:problemView,assignments:assignmentView,statistics:typeof statisticsView==='function'?statisticsView:recordsView,records:recordsView,setup:typeof onboardingView==='function'?onboardingView:recordsView,foundation:typeof foundationView==='function'?foundationView:recordsView,curriculum:typeof curriculumView==='function'?curriculumView:recordsView,templates:typeof lessonTemplatesView==='function'?lessonTemplatesView:recordsView,stage4:typeof stage4View==='function'?stage4View:recordsView}[view] || dashboard)(content)).catch(showError);
}
async function dashboard(parent) {
  if(typeof setupSummary==='function')setupSummary(parent);
  let stopped=false;const timers=[];cleanup=()=>{stopped=true;timers.forEach(clearInterval);};
  const box=card(parent,'교사 대시보드');
  const list=assignments.filter(a=>a.class_id===classId);
  if(!classId) { empty(box,'학급을 생성하고 학생을 등록해 주세요.');return; }
  const stats=el('div',null,{className:'grid stats-grid'});
  box.append(stats);
  const statButtons=[['학급 학생',''],['배포 과제',''],['제출 완료','submitted'],['미제출','missing'],['채점 대기','pending']].map(([label,filter])=>{
    const btn=button('0 · '+label,()=>{reportFilter=filter;return render('assignments');},true);
    btn.className='secondary stat-card';
    stats.append(btn);
    return {btn,label};
  });
  async function updateStats(){
    const reports=await Promise.all(list.map(a=>api('submissions?assignment_id='+a.id)));
    if(stopped)return;
    let submitted=0,pending=0,total=0;
    reports.forEach(r=>r.students.forEach(s=>{total++;if(['submitted','resubmission_complete'].includes(s.submission_status)){submitted++;if(!['graded','published'].includes(s.grading_status))pending++;}}));
    const students=await api('students?class_id='+classId);if(stopped)return;
    const counts=[students.length,list.length,submitted,total-submitted,pending];
    statButtons.forEach((item,i)=>{
      const nextText=counts[i]+' · '+item.label;
      if(item.btn.textContent!==nextText)item.btn.textContent=nextText;
    });
  }
  await updateStats();if(!stopped)timers.push(setInterval(()=>updateStats().catch(showError),8000));
  add(box,button('새 문제 만들기',()=>render('problems')),el('p','제출 수는 선택 학급의 과제별 제출 대상 합계를 기준으로 집계합니다.',{className:'muted'}));
  const rows=card(parent,'최근 과제');list.forEach(a=>add(rows,button(a.title,()=>openReport(parent,a.id),true),el('p',assignmentStatus(a.state)+' · 마감 '+stamp(a.due_at))));
}
async function classView(parent) {
  const form=card(parent,'학급 만들기');
  const name=field(form,'학급명','name'),grade=field(form,'학년','grade'),section=field(form,'반','section');
  form.append(button('학급 저장',async()=>{const r=await api('class',{name:name.value,grade:grade.value,section:section.value});classId=r.id;await refresh();render('classes');notice('학급을 만들었습니다.');}));
  if(!classId)return;
  if(classes.find(c=>c.id===classId)?.owner===false){
    const roster=card(parent,'학생 목록 · 공동 학급');
    (await api('students?class_id='+classId)).forEach(s=>roster.append(el('p',s.number+' · '+s.name)));
    empty(roster,'학생 계정과 명부 변경은 대표 교사가 관리합니다. 공동 권한은 수업·공동 운영에서 확인하세요.');return;
  }
  const member=card(parent,'학생 등록');
  const number=field(member,'번호','number'),studentName=field(member,'이름','name');
  member.append(button('학생 등록·접속 정보 발급',async()=>{
    const r=await api('student',{class_id:classId,name:studentName.value,number:number.value});
    await render('classes');
    credentialModal('학생 접속 정보 발급','학생 ID: '+r.login+'\n접속 코드: '+r.code+'\n코드는 이때만 표시됩니다. 학생에게 안전하게 전달해 주세요.');
  }));
  const box=card(parent,'학생 목록'),rosterList=el('div',null,{className:'roster-list'}),students=await api('students?class_id='+classId);
  box.append(rosterList);
  students.forEach(s=>{
    const row=el('div',null,{className:'card roster-row'}),n=field(row,'번호','number',s.number),name=field(row,'이름','name',s.name);
    add(row,el('p','학생 ID: '+s.login),button('수정 저장',async()=>{await api('student',{id:s.id,class_id:classId,name:name.value,number:n.value});notice('학생 정보를 저장했습니다.');}),button('접속 코드 재발급',async()=>{if(!confirm('이 학생의 기존 로그인을 종료하고 코드를 재발급할까요?'))return;const r=await api('account',{action:'reissue',class_id:classId,student_id:s.id});credentialModal('학생 접속 코드 재발급','학생 ID: '+r.login+'\n새 코드: '+r.code+'\n한 번만 표시됩니다.');},true),button('학생 로그인 정지',async()=>{if(!confirm('학생 로그인을 정지할까요? 답안은 보존됩니다.'))return;await api('account',{action:'deactivate',class_id:classId,student_id:s.id});notice('학생 로그인을 정지했습니다.');},true));
    rosterList.append(row);
  });
}
async function problemView(parent) {
  const drafts=await api('drafts');
  const templates=await api('library?kind=rubric');
  const list=card(parent,'문제은행'),search=field(list,'제목·교과·학년·단원 검색','search');
  const gradeFilter=field(list,'학년 분류','gradeFilter'),subjectFilter=field(list,'교과 분류','subjectFilter'),unitFilter=field(list,'단원 분류','unitFilter');
  const results=el('div'); list.append(results);
  const draw=()=>{results.replaceChildren();problems.filter(p=>[p.title,p.subject,p.grade,p.unit].join(' ').includes(search.value)&&(!gradeFilter.value||String(p.grade)===gradeFilter.value)&&p.subject.includes(subjectFilter.value)&&String(p.unit||'').includes(unitFilter.value)).forEach(p=>add(results,button(p.title+' · '+p.subject+' · '+p.grade+'학년 · '+p.unit,()=>editor(p),true),button('보관',async()=>{if(!confirm('문제를 문제은행에서 보관할까요? 기존 배포·답안은 유지됩니다.'))return;await api('problem-archive',{problem_id:p.id});await refresh();await render('problems');},true)));};
  search.oninput=gradeFilter.oninput=subjectFilter.oninput=unitFilter.oninput=draw;draw();
  list.append(button('보관된 문제·이전 버전',async()=>{const old=await api('archived-problems');const archive=card(parent,'보관된 문제');old.forEach(p=>add(archive,el('p',p.title+' · 버전 '+p.version),button('복원',async()=>{await api('problem-archive',{problem_id:p.id,restore:true});await refresh();await render('problems');},true)));},true));
  const editorBox=card(parent,'문제 출제');
  function editor(p={}) {
    editorBox.replaceChildren(el('h2',p.id?'문제 수정 (배포 기록 유지)':'새 문제'));
    const fields={};
    [['title','제목','text'],['grade','학년','text'],['subject','교과','text'],['unit','단원','text'],['body','문제 내용','textarea'],['model_answer','모범 답안 (교사만 열람)','textarea'],['hint','학생용 힌트 (입력하면 공개)','textarea']].forEach(([key,label,type])=>fields[key]=field(editorBox,label,key,p[key]||'',type));
    fields.teacher_memo=field(editorBox,'교사용 메모 (학생 비공개)','teacher_memo',p.teacher_memo||'','textarea');
    fields.show_hint=field(editorBox,'학생에게 힌트 공개','show_hint','', 'checkbox');fields.show_hint.checked=p.show_hint!==false&&p.show_hint!==0;
    fields.char_limit=field(editorBox,'글자 수 제한 (비우면 제한 없음)','char_limit',p.char_limit||'', 'number');fields.char_limit.min=1;fields.char_limit.max=50000;
    fields.evaluation_mode=field(editorBox,'평가 방식','evaluation_mode','','select');
    [['score','점수형'],['level','수준형'],['feedback','서술 피드백형']].forEach(([v,label])=>option(fields.evaluation_mode,v,label));
    fields.evaluation_mode.value=p.evaluation_mode||'score';
    const learning=typeof learningEditor==='function'?learningEditor(editorBox,p,()=>fields.subject.value):null;
    const rubricBox=el('div');editorBox.append(el('h3','평가 기준'),rubricBox);
    const rubricFields=[];
    function rubric(r={}) {
      const row=el('div',null,{className:'card'});
      const label=field(row,'평가 요소','label',r.label||''),score=field(row,'최고점','score',r.max_score??4,'number'),description=field(row,'교사용 판단 근거·수준별 안내','description',r.description||'','textarea');
      const studentDescription=field(row,'학생용 쉬운 기준 (정답을 직접 알려주지 않기)','student_description',r.student_description||'','textarea');
      if(learning)learning.bind(studentDescription);else studentDescription.parentElement.hidden=true;
      score.min=0;score.max=1000;score.step=1;
      const guide=field(row,'수준별 판단 근거 (예: 0:근거 없음, 한 줄에 한 점수)','guide',Object.entries(typeof r.level_guide==='string'?JSON.parse(r.level_guide):r.level_guide||{}).map(([k,v])=>k+':'+v).join('\n'),'textarea');
      const item={label,score,description,guide,studentDescription};rubricFields.push(item);
      row.append(button('항목 제거',()=>{rubricFields.splice(rubricFields.indexOf(item),1);row.remove();learning?.invalidate();},true));rubricBox.append(row);
    }
    (p.rubrics?.length?p.rubrics:[{}]).forEach(rubric);
    const template=field(editorBox,'평가 기준 템플릿','template','','select');option(template,'','선택하세요');templates.forEach(t=>option(template,t.id,t.title));
    editorBox.append(button('템플릿 적용',()=>{const selected=templates.find(t=>t.id===template.value);if(!selected)return;rubricFields.splice(0);rubricBox.replaceChildren();selected.document.rubrics.forEach(rubric);if(selected.document.evaluation_mode)fields.evaluation_mode.value=selected.document.evaluation_mode;learning?.invalidate();},true));
    if(learning){const stages=field(editorBox,'단계별 기준 예시','rubricStages','','select');option(stages,'3','3단계 · 0~2점');option(stages,'4','4단계 · 0~3점');
      editorBox.append(button('단계별 예시 적용',()=>{if(!learning.enabled())throw Error('학생용 쉬운 기준 사용을 먼저 선택해 주세요.');if(!confirm('작성 중인 평가 항목을 단계별 예시로 바꿀까요? 저장된 과제는 유지됩니다.'))return;
        const count=Number(stages.value),guide=count===3?{'0':'확인할 수 있는 근거가 아직 없음','1':'근거 또는 설명 중 일부를 확인함','2':'근거와 설명의 연결을 확인함'}:{'0':'확인할 수 있는 근거가 아직 없음','1':'근거를 제시함','2':'근거와 설명을 연결함','3':'근거와 설명의 연결이 분명하고 한계도 살펴봄'};
        rubricFields.splice(0);rubricBox.replaceChildren();rubric({label:'근거로 설명하기',description:'수업 목표에 맞는 관찰 가능한 판단 근거로 수정하세요.',student_description:'내가 살펴본 것과 내 생각을 연결해 설명해 보아요.',max_score:count-1,level_guide:guide});fields.evaluation_mode.value='score';learning.invalidate();
      },true));}
    const templateName=field(editorBox,'템플릿 이름','templateName');
    editorBox.append(button('현재 기준을 템플릿으로 저장',async()=>{const d=document();await api('library-save',{kind:'rubric',title:templateName.value,document:{rubrics:d.rubrics,evaluation_mode:d.problem.evaluation_mode}});notice('템플릿을 저장했습니다. 다시 열면 선택할 수 있습니다.');},true));
    if(typeof attachmentEditor==='function')attachmentEditor(editorBox,p);
    function document(){const problem=Object.fromEntries(Object.entries(fields).map(([k,e])=>[k,e.value]));if(p.id)problem.id=p.id;problem.show_hint=fields.show_hint.checked;problem.char_limit=fields.char_limit.value?Number(fields.char_limit.value):null;const data={problem,rubrics:rubricFields.map(r=>({label:r.label.value,max_score:Number(r.score.value),description:r.description.value,student_description:learning?.enabled()?r.studentDescription.value:'',level_guide:Object.fromEntries(r.guide.value.split('\n').filter(Boolean).map(line=>{const index=line.indexOf(':');if(index<1)throw new Error('수준 기준은 점수:설명 형식으로 입력해 주세요.');return [line.slice(0,index).trim(),line.slice(index+1).trim()];}))}))};const spec=learning?.document();if(spec)data.learning=spec;return data;}
    async function draft(){await api('problem-draft',{key:p.id||'new',document:document()});notice('문제 초안을 서버에 저장했습니다.');}
    add(editorBox,button('평가 항목 추가',()=>{rubric();learning?.invalidate();},true),button('임시 저장',draft,true),button('미리보기',()=>{notice(fields.body.value+'\n총점: '+rubricFields.reduce((n,r)=>n+Number(r.score.value),0)+(learning?.enabled()?'\n학생용 기준:\n'+rubricFields.map(r=>r.studentDescription.value).join('\n'):''));},true),
      button('문제 저장',async()=>save(p.id)),button('저장 후 배포',async()=>{await save(p.id);await render('assignments');}),button('새 문제로 복제',async()=>save(null),true));
    async function save(id) {
      const data=document();if(id)data.problem.id=id;else delete data.problem.id;
      if(!id&&p.id)data.clone_from=p.id;
      await api('problem',data);
      await refresh();render('problems');notice('문제를 저장했습니다. 이미 배포된 문제와 평가 기준은 유지됩니다.');
    }
  }
  drafts.forEach(d=>list.append(button('임시저장 불러오기 · '+(d.document.problem?.title||'제목 없음'),()=>editor({...d.document.problem,rubrics:d.document.rubrics,learning:d.document.learning}),true)));
  editor();
}
async function assignmentView(parent) {
  const box=card(parent,'문제 배포');
  if(!classId){empty(box,'학급을 먼저 선택해 주세요.');return;}
  const problem=field(box,'배포 문제','problem','','select');problems.forEach(p=>option(problem,p.id,p.title));
  const target=field(box,'대상','target','','select');option(target,'','학급 전체');
  (await api('students?class_id='+classId)).forEach(s=>option(target,s.id,s.number+' '+s.name));
  const starts=field(box,'시작일 (비워 두면 즉시 시작)','starts','','datetime-local'),due=field(box,'마감일 (선택)','due','','datetime-local'),late=field(box,'마감 후 제출 허용','late','', 'checkbox');
  const bundleTitle=field(box,'여러 문항 과제 제목','bundleTitle'),extra=field(box,'추가 문항 선택','extra','','select');problems.forEach(p=>option(extra,p.id,p.title));const ordered=[],orderBox=el('div');box.append(orderBox);
  function drawOrder(){orderBox.replaceChildren();ordered.forEach((id,i)=>{const row=el('div',null,{className:'toolbar'});add(row,el('span',(i+2)+'번 · '+problems.find(p=>p.id===id)?.title),button('위로',()=>{if(i>0){[ordered[i-1],ordered[i]]=[ordered[i],ordered[i-1]];drawOrder();}},true),button('아래로',()=>{if(i+1<ordered.length){[ordered[i],ordered[i+1]]=[ordered[i+1],ordered[i]];drawOrder();}},true),button('빼기',()=>{ordered.splice(i,1);drawOrder();},true));orderBox.append(row);});}
  box.append(button('선택 문항 추가',()=>{if(extra.value===problem.value||ordered.includes(extra.value))throw new Error('이미 선택한 문항입니다.');ordered.push(extra.value);drawOrder();},true));
  async function deploy(draft=false){const selected=[problem.value,...ordered];const total=selected.reduce((n,id)=>n+(problems.find(p=>p.id===id)?.rubrics||[]).reduce((s,r)=>s+r.max_score,0),0);if(!draft&&!confirm('총 '+selected.length+'문항 · 총점 '+total+'점으로 배포할까요?'))return;const payload={class_id:classId,problem_id:problem.value,student_id:target.value||null,starts_at:localDate(starts.value),due_at:localDate(due.value),allow_late:late.checked,draft};if(ordered.length){payload.title=bundleTitle.value;payload.problem_ids=selected;await api('bundle',payload);}else await api('assignment',payload);await refresh();await render('assignments');notice(draft?'배포 초안을 저장했습니다.':'문제를 배포했습니다.');}
  add(box,button('배포 임시 저장',()=>deploy(true),true),button('배포 확정',()=>deploy()));
  const list=card(parent,'과제·제출 현황');
  assignments.filter(a=>a.class_id===classId).forEach(a=>{const item=card(list,a.title);item.dataset.assignmentId=a.id;add(item,el('p',(a.bundle?a.bundle.title+' · '+(a.bundle.position+1)+'번 · ':'')+assignmentStatus(a.state)+' · 마감 '+stamp(a.due_at)),button('제출 현황·채점',()=>openReport(parent,a.id,reportFilter),true),button(a.state==='draft'?'배포 시작':'다시 진행',()=>change(a.id,'published'),true),button('마감',()=>change(a.id,'closed'),true),button('종료',()=>change(a.id,'ended'),true));});
  if(typeof selectedClassPermission==='function'&&!selectedClassPermission('assign')){
    box.querySelectorAll('input,select,button').forEach(e=>e.disabled=true);
    list.querySelectorAll('button').forEach(e=>{if(e.textContent!=='제출 현황·채점')e.disabled=true;});
  }
  async function change(id,state){await api('assignment-state',{assignment_id:id,state});await refresh();await render('assignments');}
}
async function openReport(parent,id,preset='') {
  await beforeNavigate();beforeNavigate=async()=>{};
  cleanup();let stopped=false;const timers=[];cleanup=()=>{stopped=true;timers.forEach(clearInterval);};
  parent.replaceChildren();
  const report=await api('submissions?assignment_id='+id),box=card(parent,report.problem.title+' · 제출 현황');
  const filters=el('div',null,{className:'grid'}),search=field(filters,'학생 이름·번호','search'),submission=field(filters,'제출 상태','submission','','select'),grading=field(filters,'채점 상태','grading','','select');
  option(submission,'','전체');['not_started','draft','submitted','resubmission_complete','revision_allowed'].forEach(s=>option(submission,s,status(s)));
  option(grading,'','전체');['ungraded','grading','graded','published'].forEach(s=>option(grading,s,status(s)));
  const sort=field(filters,'정렬','sort','','select');[['number','학생 번호순'],['submitted','제출순'],['ungraded','미채점 먼저']].forEach(([v,label])=>option(sort,v,label));
  box.append(filters);
  const summary=el('p'),list=el('div',null,{className:'roster-list'});add(box,summary,list);
  let rows=report.students;
  function draw() {
    summary.textContent='전체 '+rows.length+'명 · 제출 '+rows.filter(s=>['submitted','resubmission_complete'].includes(s.submission_status)).length+'명 · 마감 '+stamp(report.assignment.due_at);
    list.replaceChildren();
    rows.filter(s=>(s.name+' '+s.number).includes(search.value)&&(!preset||(preset==='missing'?!['submitted','resubmission_complete'].includes(s.submission_status):['submitted','resubmission_complete'].includes(s.submission_status)&&(preset!=='pending'||['ungraded','grading'].includes(s.grading_status||'ungraded'))))&&(!submission.value||(s.submission_status||'not_started')===submission.value)&&(!grading.value||(s.grading_status||'ungraded')===grading.value)).sort((a,b)=>sort.value==='submitted'?String(a.submitted_at||'9999').localeCompare(String(b.submitted_at||'9999')):sort.value==='ungraded'?(Number(['graded','published'].includes(a.grading_status))-Number(['graded','published'].includes(b.grading_status))||Number(a.number||9999)-Number(b.number||9999)):Number(a.number||9999)-Number(b.number||9999)).forEach(s=>{
      const row=el('div',null,{className:'card roster-row'});
      add(row,el('h3',s.number+' '+s.name),el('p',status(s.submission_status)+' · '+status(s.grading_status||'ungraded')+' · '+stamp(s.submitted_at)));
      if(s.version)add(row,button('답안·채점',()=>gradeView(parent,report,s)));
      const extension=field(row,'학생별 새 마감일','due','','datetime-local');
      row.append(button('기한 연장',async()=>{await api('exception',{assignment_id:id,student_id:s.student_id,due_at:localDate(extension.value)});notice('기한을 변경했습니다.');},true));
      const regrade=field(row,'재제출 후 새로 채점','regrade','','checkbox');regrade.checked=true;
      row.append(button('재제출 허용',async()=>{await api('retake',{assignment_id:id,student_id:s.student_id,due_at:localDate(extension.value),allowed:true,regrade:regrade.checked});await openReport(parent,id);notice('재제출을 허용했습니다. 최초 답안은 보존됩니다.');},true),button('재제출 허용 회수',async()=>{await api('retake',{assignment_id:id,student_id:s.student_id,allowed:false});await openReport(parent,id);},true));list.append(row);
    });
  }
  search.oninput=draw;submission.onchange=grading.onchange=sort.onchange=draw;draw();
  box.append(button('현황 새로고침',()=>openReport(parent,id),true));
  if(typeof reportExtras==='function')await reportExtras(parent,report);
  if(!stopped)timers.push(setInterval(async()=>{
    if(parent.contains(document.activeElement))return;
    try{const next=await api('submissions?assignment_id='+id);if(stopped)return;report.students=next.students;rows=next.students;draw();}catch(error){showError(error);}
  },8000));
}
async function gradeView(parent,report,student) {
  await beforeNavigate();beforeNavigate=async()=>{};
  cleanup();cleanup=()=>{};
  parent.replaceChildren();
  const box=card(parent,student.name+' · 답안 채점');
  const split=el('div',null,{className:'grading-split-layout'}),answerPane=el('div',null,{className:'grading-answer-pane'}),rubricPane=el('div',null,{className:'card grading-rubric-pane'});
  add(split,answerPane,rubricPane);box.append(split);
  add(answerPane,el('p',report.problem.body),el('div',student.version.body,{className:'answer-text'}));
  if(student.version?.media?.length){
    const mediaWrap=el('div',null,{className:'student-version-media',style:'margin:10px 0;padding:10px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:6px;'});
    mediaWrap.append(el('strong','제출된 그림·미디어 답안:'));
    student.version.media.forEach(m=>{
      if(m.media_type==='drawing'||m.mime_type?.startsWith('image/')){
        mediaWrap.append(el('img',null,{src:'/api/media-download?id='+encodeURIComponent(m.id),alt:m.metadata?.alt_text||'학생 그림 답안',style:'max-width:100%;border-radius:6px;margin:8px 0;display:block;'}));
        if(m.metadata?.alt_text)mediaWrap.append(el('p','그림 설명: '+m.metadata.alt_text,{className:'muted'}));
      }
    });
    answerPane.append(mediaWrap);
  }
  if(typeof renderAttachments==='function')renderAttachments(answerPane,report.problem.attachments||[],report.assignment.id);
  const model=el('details');add(model,el('summary','모범 답안'),el('p',report.problem.model_answer));answerPane.append(model);
  const stampState=s=>s==='published'?['grading-stamp is-published','채점 상태: 결과 공개 완료']:s==='graded'?['grading-stamp is-graded','채점 상태: 채점 완료 (공개 전)']:s==='grading'?['grading-stamp','채점 상태: 임시 저장됨']:['grading-stamp','채점 상태: 미채점'];
  const [initStampClass,initStampText]=stampState(student.grading_status);
  const gradingStamp=el('p',initStampText,{className:initStampClass,role:'status',ariaLive:'polite'});
  rubricPane.append(gradingStamp);
  const mode=report.problem.evaluation_mode||'score';
  const fields={};if(mode==='score')report.problem.rubrics.forEach(r=>{const f=field(rubricPane,r.label+' (0~'+r.max_score+'점) '+r.description,r.id,student.grade?.scores?.[r.id]??'','number');f.min=0;f.max=r.max_score;f.step=1;fields[r.id]=f;});
  const level=field(rubricPane,'성취 수준','level','','select');option(level,'','선택하세요');['매우 잘함','잘함','보통','노력 필요'].forEach(v=>option(level,v,v));level.value=student.grade?.level||'';level.parentElement.hidden=mode!=='level';
  const sum=el('p');sum.hidden=mode!=='score';rubricPane.append(sum);const update=()=>{sum.textContent='합계 '+Object.values(fields).reduce((n,f)=>n+Number(f.value),0)+'점';};Object.values(fields).forEach(f=>f.oninput=update);update();
  const feedback=field(rubricPane,'교사 피드백','feedback',student.grade?.feedback||'','textarea');
  let gradeId=student.grade?.id,dirty=false;
  Object.values(fields).forEach(f=>{f.oninput=()=>{gradeId=null;dirty=true;update();};});
  feedback.oninput=level.onchange=()=>{gradeId=null;dirty=true;};
  async function save(confirm) {
    const scores={};Object.entries(fields).forEach(([k,f])=>{if(f.value!=='')scores[k]=Number(f.value);});
    const r=await api('grade',{answer_version_id:student.version.id,scores,feedback:feedback.value,confirm,level:level.value});
    gradeId=r.id;dirty=false;
    const [nextClass,nextText]=stampState(confirm?'graded':'grading');
    gradingStamp.className=nextClass;gradingStamp.textContent=nextText;
    notice(confirm?'채점을 완료했습니다. 학생에게 공개하려면 결과 공개를 눌러 주세요.':'채점을 임시 저장했습니다.');
  }
  beforeNavigate=async()=>{if(dirty)await save(false);};
  add(rubricPane,button('채점 임시 저장',()=>save(false),true),button('채점 완료 저장',()=>save(true)),button('결과 공개',async()=>{if(!gradeId)throw new Error('채점 완료 저장을 먼저 해 주세요.');await api('publish',{grading_id:gradeId});const [pubClass,pubText]=stampState('published');gradingStamp.className=pubClass;gradingStamp.textContent=pubText;notice('평가 결과를 공개했습니다.');}),
    button('목록으로',()=>openReport(parent,report.assignment.id),true));
  const index=report.students.indexOf(student);
  if(index>0)rubricPane.append(button('이전 학생',async()=>{await beforeNavigate();beforeNavigate=async()=>{};const previous=report.students.slice(0,index).reverse().find(s=>s.version);if(previous)await gradeView(parent,report,previous);},true));
  if(index+1<report.students.length)rubricPane.append(button('저장 후 다음 학생',async()=>{await save(true);const next=report.students.slice(index+1).find(s=>s.version);if(next)gradeView(parent,report,next);else await openReport(parent,report.assignment.id);},true));
  const history=await api('history?assignment_id='+report.assignment.id+'&student_id='+student.student_id);
  const historyBox=el('details');historyBox.append(el('summary','채점 수정·공개 이력'));history.forEach(h=>historyBox.append(el('p','답안 버전 '+h.version+' · '+stamp(h.created_at)+' · '+(h.public?'공개':'비공개')+' · '+(h.total_score??h.level??'피드백')+' · '+h.feedback)));answerPane.append(historyBox);
  if(typeof gradeExtras==='function')await gradeExtras(parent,rubricPane,report,student,feedback,fields,level);
  if(typeof selectedClassPermission==='function'){
    if(!selectedClassPermission('grade')){
      Object.values(fields).forEach(e=>e.disabled=true);feedback.disabled=level.disabled=true;beforeNavigate=async()=>{};
      box.querySelectorAll('button').forEach(e=>{if(/채점|저장 후 다음|문구.*추가|초안 적용/.test(e.textContent))e.disabled=true;});
    }
    if(!selectedClassPermission('publish'))box.querySelectorAll('button').forEach(e=>{if(e.textContent==='결과 공개')e.disabled=true;});
  }
}
async function recordsView(parent) {
  const box=card(parent,'자료 다운로드·운영 설정');
  if(classId&&(typeof selectedClassPermission!=='function'||selectedClassPermission('export')))box.append(el('a','선택 학급 답안·평가 CSV 다운로드',{href:'/api/essay/export?class_id='+classId,className:'button'}));
  const current=field(box,'현재 비밀번호','currentPassword','','password'),next=field(box,'새 비밀번호 (12자 이상)','newPassword','','password');
  box.append(button('비밀번호 변경·모든 세션 종료',async()=>{await api('account',{action:'password',current_password:current.value,new_password:next.value});current.value=next.value='';cleanup();location.reload();}));
  box.append(button('복구 코드 발급',async()=>{const r=await api('account',{action:'issue-recovery',current_password:current.value});current.value='';credentialModal('복구 코드 발급','복구 코드: '+r.recovery_code+'\n안전한 곳에 별도로 보관해 주세요.');},true));
  box.append(button('내 모든 세션 종료',async()=>{await api('account',{action:'revoke'});cleanup();location.reload();},true));
  add(box,el('p','학생 기록은 과제별 제출 현황과 학생 홈에서 확인합니다. 점수 수정과 공개 작업은 변경 이력으로 보관합니다.'),
    el('p','접속 코드는 학생에게 개별 전달해 주세요. 인터넷 공개 운영은 HTTPS 설정과 학교 개인정보 처리 안내를 완료한 뒤 진행해 주세요.'),
    el('p','학습 분석·첨부·문구 관리가 추가되었습니다. AI 제안은 교사 검토와 별도 공개 승인이 필요합니다.',{className:'muted'}));
  if(typeof operationsView==='function')await operationsView(parent);
}
function studentHome(parent) {
  const box=card(parent,'오늘의 과제·학습 기록');
  if(!assignments.length)empty(box,'아직 배정된 과제가 없습니다.');
  const group=field(box,'과제 보기','group','','select');[['all','전체'],['today','오늘의 과제'],['progress','진행 중'],['complete','완료']].forEach(([v,label])=>option(group,v,label));const items=el('div');box.append(items);
  function draw(){items.replaceChildren();const displayed=assignments.filter(a=>group.value==='all'||group.value==='today'&&a.due_at&&new Date(a.due_at).toDateString()===new Date().toDateString()||group.value==='complete'&&['submitted','resubmission_complete'].includes(a.submission_status)||group.value==='progress'&&!['submitted','resubmission_complete'].includes(a.submission_status));displayed.forEach(a=>{
    const item=card(items,a.title);
    item.dataset.assignmentId=a.id;
    add(item,el('p',status(a.state)+' · '+status(a.submission_status)+' · '+status(a.grading_status||'ungraded')+' · 마감 '+stamp(a.due_at)),
      button('문제·답안·피드백 보기',()=>studentAnswer(parent,a.id)));
  });}group.value='all';group.onchange=draw;draw();
  box.append(button('과제 새로고침',async()=>{await refresh();render();},true));
  if(typeof studentPrivacyView==='function')box.append(button('개인정보 안내·내 요청',()=>studentPrivacyView(parent),true));
  if(typeof studentPortfolioView==='function')box.append(button('내 성장 포트폴리오 (W33)',()=>studentPortfolioView(parent),true));
  if(typeof renderViewSettingsPanel==='function')box.append(button('화면 맞춤·접근성 설정',()=>renderViewSettingsPanel(parent),true));
}
async function studentAnswer(parent,id) {
  await beforeNavigate();beforeNavigate=async()=>{};
  cleanup();
  const detail=await api('detail?assignment_id='+id);parent.replaceChildren();
  const box=card(parent,detail.problem.title);
  const stepBar=el('div',null,{className:'student-step-bar',role:'list',ariaLabel:'학습 진행 단계'});
  const stepNodes=['1. 문제 읽기','2. 내 생각 쓰기','3. 제출 완료','4. 피드백·성찰'].map(label=>{
    const item=el('div',label,{className:'step-item',role:'listitem'});
    stepBar.append(item);
    return item;
  });
  let isSubmitted=['submitted','resubmission_complete'].includes(detail.answer?.submission_status);
  function updateStepBar( currentText=detail.version?.body||'' ){
    const activeStep=detail.result?4:isSubmitted?3:String(currentText).trim().length>0?2:1;
    stepNodes.forEach((node,idx)=>{
      const stepNum=idx+1;
      node.className=stepNum<activeStep?'step-item is-done':stepNum===activeStep?'step-item is-current':'step-item';
      node.ariaCurrent=stepNum===activeStep?'step':'false';
    });
  }
  updateStepBar();
  add(box,stepBar,el('p',detail.problem.subject+' · '+status(detail.answer?.submission_status)),el('p',detail.problem.body));
  if(typeof renderSupportProfileBanner==='function')api('support-profile').then(sp=>renderSupportProfileBanner(box,sp)).catch(()=>{});
  if(typeof renderLearningCriteria==='function')renderLearningCriteria(box,detail.problem);
  if(detail.problem.hint){const hint=el('details');add(hint,el('summary','힌트 보기'),el('p',detail.problem.hint));box.append(hint);}
  if(typeof renderAttachments==='function')renderAttachments(box,detail.problem.attachments||[],id);
  if(typeof renderWritingScaffold==='function')renderWritingScaffold(box,detail.problem,id);
  let pendingMedia=[],voiceCard=null;
  const editable=!['submitted','resubmission_complete'].includes(detail.answer?.submission_status);
  const hasMultimodal=editable&&(typeof renderTouchCanvas==='function'||typeof renderVoiceInputComponent==='function'||typeof renderOcrPhotoComponent==='function');
  const writePane=el('div',null,{className:'expression-pane',role:hasMultimodal?'tabpanel':undefined});
  const drawPane=el('div',null,{className:'expression-pane',role:'tabpanel',hidden:true});
  const voicePane=el('div',null,{className:'expression-pane',role:'tabpanel',hidden:true});
  const ocrPane=el('div',null,{className:'expression-pane',role:'tabpanel',hidden:true});
  let selectTab=()=>{};
  if(hasMultimodal){
    const tabBar=el('div',null,{className:'expression-tabs',role:'tablist',ariaLabel:'답안 표현 도구 선택'});
    const tabItems=[['write','✏️ 글로 쓰기',writePane]];
    if(typeof renderTouchCanvas==='function')tabItems.push(['draw','🎨 그림·손글씨',drawPane]);
    if(typeof renderVoiceInputComponent==='function')tabItems.push(['voice','🎤 말로 쓰기',voicePane]);
    if(typeof renderOcrPhotoComponent==='function')tabItems.push(['ocr','📷 사진 찍기',ocrPane]);
    const tabButtons=tabItems.map(([key,label,pane])=>{
      const btn=button(label,()=>selectTab(key),key!=='write');
      btn.id='answer-tab-'+key;btn.role='tab';btn.ariaSelected=String(key==='write');btn.ariaControls='answer-panel-'+key;btn.tabIndex=key==='write'?0:-1;
      pane.id='answer-panel-'+key;pane.ariaLabelledby=btn.id;
      tabBar.append(btn);
      return {key,btn,pane};
    });
    selectTab=targetKey=>{
      if(targetKey!=='voice')voiceCard?.stopVoiceListening?.();
      tabButtons.forEach(({key,btn,pane})=>{
        const active=key===targetKey;
        pane.hidden=!active;
        btn.className=active?'':'secondary';
        btn.ariaSelected=String(active);
        btn.tabIndex=active?0:-1;
      });
    };
    tabButtons.forEach(({key,btn},index)=>{
      btn.onkeydown=event=>{
        let next=index;
        if(event.key==='ArrowRight')next=(index+1)%tabButtons.length;
        else if(event.key==='ArrowLeft')next=(index+tabButtons.length-1)%tabButtons.length;
        else if(event.key==='Home')next=0;
        else if(event.key==='End')next=tabButtons.length-1;
        else return;
        event.preventDefault();
        const item=tabButtons[next];
        item.btn.focus?.();
        selectTab(item.key);
      };
    });
    box.append(tabBar);
  }
  const answer=field(writePane,'내 생각을 써 보세요','body',detail.version?.body||'','textarea');answer.className='answer';
  box.append(writePane);
  if(typeof renderTouchCanvas==='function'&&editable){
    renderTouchCanvas(drawPane,id,mid=>pendingMedia.push(mid));
    box.append(drawPane);
  }
  if(typeof renderVoiceInputComponent==='function'&&editable){
    voiceCard=renderVoiceInputComponent(voicePane,id,text=>{answer.value=(answer.value?answer.value+'\n':'')+text;dirty=true;count.textContent=answer.value.length+'자';answer.dispatchEvent(new Event('input'));selectTab('write');});
    box.append(voicePane);
  }
  if(typeof renderOcrPhotoComponent==='function'&&editable){
    renderOcrPhotoComponent(ocrPane,id,mid=>pendingMedia.push(mid));
    box.append(ocrPane);
  }
  if(detail.version?.media?.length){
    const mediaCard=card(box,'제출한 그림·미디어 답안');
    detail.version.media.forEach(m=>{
      if(m.media_type==='drawing'||m.mime_type?.startsWith('image/')){
        mediaCard.append(el('img',null,{src:'/api/media-download?id='+encodeURIComponent(m.id),alt:m.metadata?.alt_text||'학생 그림 답안',style:'max-width:100%;border-radius:6px;margin:8px 0;display:block;'}));
        if(m.metadata?.alt_text)mediaCard.append(el('p','그림 설명: '+m.metadata.alt_text,{className:'muted'}));
      }
    });
  }
  if(detail.problem.char_limit)answer.maxLength=detail.problem.char_limit;
  const saved=el('p','저장된 답안을 불러왔습니다.',{role:'status',className:'saved'}),count=el('span');add(box,count,saved);
  let version=detail.answer?.current_version||0,dirty=false,chain=Promise.resolve(),disposed=false,timer,pending=null,comparisonBtn=null;
  const localClient=crypto.randomUUID?crypto.randomUUID():String(Date.now())+'-'+Math.random(),recovery=card(box,'이 기기에 보관한 답안'),conflicts=el('div');box.append(conflicts);
  let localRevision='',localWrites=Promise.resolve();
  async function preserve(){
    if(typeof EssayOffline==='undefined'||!EssayOffline.ready())return;
    const record={body:answer.value,baseVersion:version,pending,revision:crypto.randomUUID(),updatedAt:Date.now()};localRevision=record.revision;
    localWrites=localWrites.catch(()=>{}).then(()=>EssayOffline.put(id,localClient,record));
    try{await localWrites;}catch(error){saved.textContent='기기 보관 실패: '+error.message;saved.className='error';}
  }
  const locked=['submitted','resubmission_complete'].includes(detail.answer?.submission_status)||(detail.history.length>0&&!detail.assignment.allow_resubmission);
  const closed=!!detail.assignment.due_at&&Date.now()>Date.parse(detail.assignment.due_at)&&!detail.assignment.allow_late;
  const future=!!detail.assignment.starts_at&&Date.now()<Date.parse(detail.assignment.starts_at);
  answer.disabled=locked||closed||future||detail.assignment.status==='ended'||(detail.assignment.status==='closed'&&!detail.assignment.deadline_extended);
  async function save(submit=false) {
    if(disposed)return;
    chain=chain.catch(()=>{}).then(async()=>{
      if(disposed)return;
      const body=answer.value;
      saved.textContent='저장 중…';saved.className='saved is-saving';
      try {
        async function transmit() {
          await preserve();
          const result=await api('answer',pending);
          version=result.version;pending=null;return result;
        }
        if(pending){const previous=pending,replayed=await transmit();if(previous.submit||previous.body===body&&previous.submit===submit){dirty=answer.value!==previous.body;await finished(replayed,previous.submit);return;}}
        pending={assignment_id:id,body,expected_version:version,submit,media_ids:pendingMedia,request_id:crypto.randomUUID?crypto.randomUUID():String(Date.now())+'-'+Math.random().toString(36).slice(2)};
        const r=await transmit();
        dirty=answer.value!==body;await finished(r,submit);
      } catch(error) {if(error.status&&error.status<500&&error.status!==401)pending=null;dirty=true;await preserve();saved.textContent='저장 실패: '+error.message+' 기기 보관 상태를 확인하고 재시도해 주세요.';saved.className='error';if(error.status===409)conflicts.hidden=false;throw error;}
    });
    return chain;
  }
  async function finished(r,submitted){
    if(submitted){dirty=false;pendingMedia=[];isSubmitted=true;updateStepBar(answer.value);}
    notice();
    saved.textContent=submitted?'제출 완료 · '+stamp(r.saved_at):'저장됨 · '+stamp(r.saved_at);saved.className='saved';
    if(typeof EssayOffline!=='undefined'&&EssayOffline.ready()){
      if(dirty)await preserve();else{await localWrites.catch(()=>{});await EssayOffline.remove(id,localClient,localRevision);}
    }
    if(submitted){dirty=false;answer.disabled=true;retry.disabled=true;submitBtn.disabled=true;if(comparisonBtn&&r.status==='resubmission_complete')comparisonBtn.hidden=false;await refresh();}
  }
  answer.oninput=()=>{dirty=true;updateStepBar(answer.value);count.textContent=answer.value.length+'자';saved.textContent='저장 대기 중';saved.className='saved is-saving';preserve().then(()=>{if(dirty&&typeof EssayOffline!=='undefined'&&EssayOffline.ready()&&saved.className!=='error')saved.textContent='이 기기에 보관됨 · 서버 저장 대기';});clearTimeout(timer);timer=setTimeout(()=>save().catch(()=>{}),5000);};
  count.textContent=answer.value.length+'자';
  const retry=button('지금 저장·재시도',()=>save(),true);
  beforeNavigate=async()=>{voiceCard?.stopVoiceListening?.();if(dirty)await save();};
  const submitBtn=button('제출하기',async()=>{
    if(!confirm('이 답안으로 제출할까요? 제출 후에는 선생님이 허용해야 수정할 수 있어요.'))return;
    clearTimeout(timer);answer.disabled=true;submitBtn.disabled=true;
    try {await save(true);}catch(error){answer.disabled=false;submitBtn.disabled=false;throw error;}
  });
  retry.disabled=submitBtn.disabled=answer.disabled;
  add(box,retry,submitBtn,button('과제 목록',async()=>{if(dirty)await save();await refresh();render();},true));
  conflicts.hidden=true;conflicts.append(button('서버 최신 답안과 비교',async()=>{
    const latest=await api('detail?assignment_id='+id);conflicts.replaceChildren(el('h3','서버에 저장된 답안'),el('pre',latest.version?.body||''));
    const blocked=['submitted','resubmission_complete'].includes(latest.answer?.submission_status);
    if(blocked){empty(conflicts,'서버에는 제출된 답안이 있습니다. 기기 답안은 남겨 두고 선생님에게 수정 허용을 요청하세요.');return;}
    conflicts.append(button('기기 답안을 최신 버전 다음에 저장',async()=>{if(!confirm('위 서버 답안도 이력에 남습니다. 현재 기기 답안을 새 버전으로 저장할까요?'))return;version=latest.answer?.current_version||0;pending=null;await preserve();await save();conflicts.hidden=true;},true));
  },true));
  if(typeof EssayOffline!=='undefined'&&EssayOffline.ready()){
    const records=await EssayOffline.list(id);
    if(!records.length)recovery.hidden=true;
    records.forEach(record=>{
      const row=card(recovery,'보관 시각 '+stamp(record.updatedAt));row.append(el('pre',record.body));
      const restored=()=>{row.remove();if(!recovery.querySelector('.card'))recovery.hidden=true;};
      const restore=button('이 답안 이어 쓰기',async()=>{if(!confirm('기기 보관 답안을 화면에 불러올까요? 서버 답안은 아직 바뀌지 않습니다.'))return;answer.value=record.body;version=record.baseVersion;pending=record.pending;dirty=true;count.textContent=answer.value.length+'자';await preserve();await EssayOffline.remove(id,record.client,record.revision);restored();saved.textContent='기기 답안 복원 · 서버 확인 전';},true);restore.disabled=answer.disabled;
      add(row,restore,button('이 기기 보관본 지우기',async()=>{if(!confirm('서버 자료는 유지됩니다. 이 기기의 보관본을 지울까요?'))return;await EssayOffline.remove(id,record.client,record.revision);restored();},true));
    });
  }else recovery.hidden=true;
  const navigation=detail.navigation||[{assignment_id:id,position:0}],index=navigation.findIndex(n=>n.assignment_id===id);box.prepend?box.prepend(el('p','전체 '+navigation.length+'문항 · 현재 '+(index+1)+'번')):box.append(el('p','전체 '+navigation.length+'문항 · 현재 '+(index+1)+'번'));
  if(index>0)box.append(button('이전 문제',()=>studentAnswer(parent,navigation[index-1].assignment_id),true));if(index+1<navigation.length)box.append(button('다음 문제',()=>studentAnswer(parent,navigation[index+1].assignment_id),true));
  if(closed||future)empty(box,closed?'마감된 과제입니다. 선생님께 기한 연장을 요청해 주세요.':'시작 시간 이후에 작성할 수 있습니다.');
  const resultBox=card(parent,'평가 결과');
  if(detail.result){
    add(resultBox,el('p',detail.result.level|| (detail.result.total_score===null?'선생님의 피드백':'총점 '+detail.result.total_score+'점')),el('p',detail.result.feedback));
    detail.problem.rubrics?.forEach(r=>{if(detail.result.scores?.[r.id]!==undefined)resultBox.append(el('p',r.label+': '+detail.result.scores[r.id]+'/'+r.max_score));});
    if(typeof renderVoiceFeedbackDisplay==='function'){
      api('voice-feedback?assignment_id='+id).then(vf=>{if(vf&&vf.has_feedback)renderVoiceFeedbackDisplay(resultBox,vf);}).catch(()=>{});
    }
  }
  else empty(resultBox,'선생님이 공개한 평가 결과가 아직 없습니다.');
  if(detail.history.length){const history=card(parent,'제출 답안 이력');detail.history.forEach(v=>{const d=el('details');add(d,el('summary','버전 '+v.version+' · '+stamp(v.submitted_at)),el('pre',v.body));if(v.result)d.append(el('p','당시 공개 피드백: '+v.result.feedback));history.append(d);});}
  if(detail.history.length&&typeof compareView==='function'){comparisonBtn=button('최초·수정 답안 나란히 비교',()=>compareView(parent,id),true);comparisonBtn.hidden=detail.history.length<2;box.append(comparisonBtn);}
  if(typeof renderPeerReviewCard==='function'){
    renderPeerReviewCard(parent,id);
  }
  if(typeof renderSelfReflection==='function'&&['submitted','resubmission_complete'].includes(detail.answer?.submission_status)){
    renderSelfReflection(parent,id,detail.reflection);
  }
  const interval=setInterval(()=>{if(dirty&&!answer.disabled)save().catch(()=>{});},30000);
  const leave=e=>{if(dirty){e.preventDefault();e.returnValue='';}};
  window.addEventListener('beforeunload',leave);
  const reconnect=()=>{if(dirty&&!answer.disabled)save().catch(()=>{});};window.addEventListener('online',reconnect);
  cleanup=()=>{disposed=true;voiceCard?.stopVoiceListening?.();clearTimeout(timer);clearInterval(interval);window.removeEventListener('beforeunload',leave);window.removeEventListener('online',reconnect);};
}
$('login-form').onsubmit=async e=>{e.preventDefault();const begun=typeof performance!=='undefined'?performance.now():null;try{const previous=user;const authenticated=await api('login',Object.fromEntries(new FormData(e.target)));if(resumeSession&&previous&&previous.id!==authenticated.id){await api('logout',{});throw new Error('작성 중인 답안을 보존하려면 같은 계정으로 로그인해 주세요.');}user=authenticated;e.target.reset();notice();if(resumeSession){resumeSession=false;$('auth').hidden=true;notice('다시 로그인했습니다. 저장 재시도 버튼을 눌러 주세요.');}else {await start();if(role==='teacher'&&begun!==null)api('login-measurement',{elapsed_ms:performance.now()-begun}).catch(()=>notice('로그인은 성공했지만 시간 측정 기록은 저장하지 못했습니다.'));}}catch(error){showError(error);}};
if($('register-form'))$('register-form').onsubmit=async e=>{e.preventDefault();try{const credentials=Object.fromEntries(new FormData(e.target));const r=await api('register',credentials);e.target.reset();$('created-account').hidden=false;$('created-recovery').textContent='복구 코드: '+r.recovery_code;user=await api('login',{login:credentials.login,password:credentials.password});currentView='setup';await start();notice('계정을 만들었습니다. 복구 코드를 보관한 뒤 개인 운영 설정을 진행해 주세요.');}catch(error){showError(error);}};
if($('dismiss-recovery'))$('dismiss-recovery').onclick=()=>{$('created-account').hidden=true;$('created-recovery').textContent='';};
if($('recovery-form'))$('recovery-form').onsubmit=async e=>{e.preventDefault();try{const r=await api('recover',Object.fromEntries(new FormData(e.target)));e.target.reset();notice('비밀번호를 복구했습니다. 로그인해 주세요.\n새 복구 코드: '+r.recovery_code);}catch(error){showError(error);}};
$('logout').onclick=async()=>{try{if(!confirm('현재 입력을 저장하고 로그아웃할까요?'))return;await beforeNavigate();await api('logout',{});if(typeof EssayOffline!=='undefined'){if(role==='student'&&EssayOffline.ready()&&confirm('공동 기기를 위해 내 기기 보관본도 모두 지울까요?'))await EssayOffline.clear();EssayOffline.lock();}cleanup();location.reload();}catch(error){showError(error);}};
// Never allow the browser's default credential form navigation before handlers exist.
for(const id of ['login-form','register-form','recovery-form'])if($(id)?.querySelector)$(id).querySelector('button').disabled=false;
api('session').then(async r=>{user=r;await start();}).catch(e=>{if(e.status!==401)showError(e);});

