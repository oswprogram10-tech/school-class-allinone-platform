'use strict';
const $ = id => document.getElementById(id);
const role = document.body.dataset.role;
let user, classes = [], problems = [], assignments = [], classId = '', currentView = 'dashboard';
let cleanup = () => {};
function el(tag, value, props = {}) {
  const e = document.createElement(tag);
  if (value !== undefined && value !== null) e.textContent = value;
  Object.assign(e, props);
  return e;
}
function add(parent, ...nodes) { parent.append(...nodes); return parent; }
function button(label, action, secondary = false) {
  const b = el('button', label, {type:'button', className:secondary?'secondary':''});
  b.onclick = () => Promise.resolve().then(action).catch(showError);
  return b;
}
function notice(message = '', error = false) { $('notice').textContent = message; $('notice').className = error?'error':''; }
function showError(error) { notice(error.message || String(error), true); }
async function api(path, data) {
  const response = await fetch('/api/essay/' + path, data === undefined ? {cache:'no-store'} : {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)
  });
  const result = await response.json();
  if (!response.ok) { const error = new Error(result.error || '요청을 처리하지 못했습니다.'); error.status = response.status; throw error; }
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
const statusNames={not_started:'미시작',draft:'작성 중',submitted:'제출 완료',resubmission_complete:'재제출 완료',revision_allowed:'수정 가능',ungraded:'미채점',grading:'채점 중',graded:'채점 완료',published:'결과 공개'};
const status = value => statusNames[value] || value || '미시작';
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
  $('workspace').hidden=false; await refresh(); render();
}
function render(view=currentView) {
  cleanup(); cleanup=()=>{}; currentView=view;
  const root=$('workspace'); root.replaceChildren();
  if(role==='student') { studentHome(root); return; }
  const top=el('div',null,{className:'toolbar'});
  const select=el('select',null,{'ariaLabel':'학급 선택'});
  option(select,'','학급을 선택해 주세요'); classes.forEach(c=>option(select,c.id,c.name)); select.value=classId;
  select.onchange=()=>{classId=select.value;render();};
  add(top,select,el('span','담당 학급의 자료만 표시됩니다.',{className:'muted'})); root.append(top);
  const layout=el('div',null,{className:'layout'}),nav=el('aside',null,{className:'sidebar'}),content=el('div');
  [['dashboard','대시보드'],['classes','학급·학생 관리'],['problems','문제은행·출제'],['assignments','과제·제출·채점'],['records','학습 기록·자료']].forEach(([v,label])=>nav.append(button(label,()=>render(v),v!==view)));
  add(layout,nav,content);root.append(layout);
  return Promise.resolve(({dashboard:dashboard,classes:classView,problems:problemView,assignments:assignmentView,records:recordsView}[view] || dashboard)(content)).catch(showError);
}
async function dashboard(parent) {
  let stopped=false;const timers=[];cleanup=()=>{stopped=true;timers.forEach(clearInterval);};
  const box=card(parent,'교사 대시보드');
  const list=assignments.filter(a=>a.class_id===classId);
  if(!classId) { empty(box,'학급을 생성하고 학생을 등록해 주세요.');return; }
  const stats=el('div',null,{className:'grid'});
  box.append(stats);
  async function updateStats(){
    const reports=await Promise.all(list.map(a=>api('submissions?assignment_id='+a.id)));
    if(stopped)return;
    let submitted=0,pending=0,total=0;
    reports.forEach(r=>r.students.forEach(s=>{total++;if(['submitted','resubmission_complete'].includes(s.submission_status)){submitted++;if(!['graded','published'].includes(s.grading_status))pending++;}}));
    stats.replaceChildren();[[list.length,'배포 과제'],[submitted,'제출 완료'],[total-submitted,'미제출'],[pending,'채점 대기']].forEach(([n,label])=>stats.append(button(n+' · '+label,()=>render('assignments'),true)));
  }
  await updateStats();if(!stopped)timers.push(setInterval(()=>updateStats().catch(showError),8000));
  add(box,button('새 문제 만들기',()=>render('problems')),el('p','제출 수는 선택 학급의 과제별 제출 대상 합계를 기준으로 집계합니다.',{className:'muted'}));
  const rows=card(parent,'최근 과제');list.forEach(a=>add(rows,button(a.title,()=>openReport(parent,a.id),true),el('p','마감 '+stamp(a.due_at))));
}
async function classView(parent) {
  const form=card(parent,'학급 만들기');
  const name=field(form,'학급명','name'),grade=field(form,'학년','grade'),section=field(form,'반','section');
  form.append(button('학급 저장',async()=>{const r=await api('class',{name:name.value,grade:grade.value,section:section.value});classId=r.id;await refresh();render('classes');notice('학급을 만들었습니다.');}));
  if(!classId)return;
  const member=card(parent,'학생 등록');
  const number=field(member,'번호','number'),studentName=field(member,'이름','name');
  member.append(button('학생 등록·접속 정보 발급',async()=>{
    const r=await api('student',{class_id:classId,name:studentName.value,number:number.value});
    notice('학생 ID: '+r.login+'\n접속 코드: '+r.code+'\n코드는 이때만 표시됩니다. 학생에게 안전하게 전달해 주세요.');
    render('classes');
  }));
  const box=card(parent,'학생 목록'),students=await api('students?class_id='+classId);
  students.forEach(s=>{
    const row=el('div',null,{className:'card'}),n=field(row,'번호','number',s.number),name=field(row,'이름','name',s.name);
    add(row,el('p','학생 ID: '+s.login),button('수정 저장',async()=>{await api('student',{id:s.id,class_id:classId,name:name.value,number:n.value});notice('학생 정보를 저장했습니다.');}));
    box.append(row);
  });
}
function problemView(parent) {
  const list=card(parent,'문제은행'),search=field(list,'제목·교과·학년·단원 검색','search');
  const results=el('div'); list.append(results);
  const draw=()=>{results.replaceChildren();problems.filter(p=>[p.title,p.subject,p.grade,p.unit].join(' ').includes(search.value)).forEach(p=>add(results,button(p.title+' · '+p.subject,()=>editor(p),true)));};
  search.oninput=draw;draw();
  const editorBox=card(parent,'문제 출제');
  function editor(p={}) {
    editorBox.replaceChildren(el('h2',p.id?'문제 수정 (배포 기록 유지)':'새 문제'));
    const fields={};
    [['title','제목','text'],['grade','학년','text'],['subject','교과','text'],['unit','단원','text'],['body','문제 내용','textarea'],['model_answer','모범 답안 (교사만 열람)','textarea'],['hint','학생용 힌트 (입력하면 공개)','textarea']].forEach(([key,label,type])=>fields[key]=field(editorBox,label,key,p[key]||'',type));
    fields.evaluation_mode=field(editorBox,'평가 방식','evaluation_mode','','select');
    [['score','점수형'],['level','수준형'],['feedback','서술 피드백형']].forEach(([v,label])=>option(fields.evaluation_mode,v,label));
    fields.evaluation_mode.value=p.evaluation_mode||'score';
    const rubricBox=el('div');editorBox.append(el('h3','평가 기준'),rubricBox);
    const rubricFields=[];
    function rubric(r={}) {
      const row=el('div',null,{className:'card'});
      const label=field(row,'평가 요소','label',r.label||''),score=field(row,'최고점','score',r.max_score??4,'number'),description=field(row,'판단 근거·수준별 안내','description',r.description||'','textarea');
      score.min=0;score.max=1000;score.step=1;
      const item={label,score,description};rubricFields.push(item);
      row.append(button('항목 제거',()=>{rubricFields.splice(rubricFields.indexOf(item),1);row.remove();},true));rubricBox.append(row);
    }
    (p.rubrics?.length?p.rubrics:[{}]).forEach(rubric);
    add(editorBox,button('평가 항목 추가',()=>rubric(),true),button('미리보기',()=>{notice(fields.body.value+'\n총점: '+rubricFields.reduce((n,r)=>n+Number(r.score.value),0));},true),
      button('문제 저장',async()=>save(p.id)),button('새 문제로 복제',async()=>save(null),true));
    async function save(id) {
      const problem=Object.fromEntries(Object.entries(fields).map(([k,e])=>[k,e.value]));if(id)problem.id=id;
      await api('problem',{problem,rubrics:rubricFields.map(r=>({label:r.label.value,max_score:Number(r.score.value),description:r.description.value}))});
      await refresh();render('problems');notice('문제를 저장했습니다. 이미 배포된 문제와 평가 기준은 유지됩니다.');
    }
  }
  editor();
}
async function assignmentView(parent) {
  const box=card(parent,'문제 배포');
  if(!classId){empty(box,'학급을 먼저 선택해 주세요.');return;}
  const problem=field(box,'배포 문제','problem','','select');problems.forEach(p=>option(problem,p.id,p.title));
  const target=field(box,'대상','target','','select');option(target,'','학급 전체');
  (await api('students?class_id='+classId)).forEach(s=>option(target,s.id,s.number+' '+s.name));
  const starts=field(box,'시작일 (비워 두면 즉시 시작)','starts','','datetime-local'),due=field(box,'마감일 (선택)','due','','datetime-local'),late=field(box,'마감 후 제출 허용','late','', 'checkbox');
  box.append(button('배포 확정',async()=>{await api('assignment',{class_id:classId,problem_id:problem.value,student_id:target.value||null,starts_at:localDate(starts.value),due_at:localDate(due.value),allow_late:late.checked});await refresh();render('assignments');notice('문제를 배포했습니다.');}));
  const list=card(parent,'과제·제출 현황');
  assignments.filter(a=>a.class_id===classId).forEach(a=>add(list,el('p',a.title+' · 마감 '+stamp(a.due_at)),button('제출 현황·채점',()=>openReport(parent,a.id),true)));
}
async function openReport(parent,id) {
  cleanup();let stopped=false;const timers=[];cleanup=()=>{stopped=true;timers.forEach(clearInterval);};
  parent.replaceChildren();
  const report=await api('submissions?assignment_id='+id),box=card(parent,report.problem.title+' · 제출 현황');
  const filters=el('div',null,{className:'grid'}),search=field(filters,'학생 이름·번호','search'),submission=field(filters,'제출 상태','submission','','select'),grading=field(filters,'채점 상태','grading','','select');
  option(submission,'','전체');['not_started','draft','submitted','resubmission_complete','revision_allowed'].forEach(s=>option(submission,s,status(s)));
  option(grading,'','전체');['ungraded','grading','graded','published'].forEach(s=>option(grading,s,status(s)));
  box.append(filters);
  const summary=el('p'),list=el('div');add(box,summary,list);
  let rows=report.students;
  function draw() {
    summary.textContent='전체 '+rows.length+'명 · 제출 '+rows.filter(s=>['submitted','resubmission_complete'].includes(s.submission_status)).length+'명 · 마감 '+stamp(report.assignment.due_at);
    list.replaceChildren();
    rows.filter(s=>(s.name+' '+s.number).includes(search.value)&&(!submission.value||(s.submission_status||'not_started')===submission.value)&&(!grading.value||(s.grading_status||'ungraded')===grading.value)).forEach(s=>{
      const row=el('div',null,{className:'card'});
      add(row,el('h3',s.number+' '+s.name),el('p',status(s.submission_status)+' · '+status(s.grading_status||'ungraded')+' · '+stamp(s.submitted_at)));
      if(s.version)add(row,button('답안·채점',()=>gradeView(parent,report,s)));
      const extension=field(row,'학생별 새 마감일','due','','datetime-local');
      row.append(button('기한 연장',async()=>{await api('exception',{assignment_id:id,student_id:s.student_id,due_at:localDate(extension.value)});notice('기한을 변경했습니다.');},true));
      row.append(button('재제출 허용',async()=>{await api('exception',{assignment_id:id,student_id:s.student_id,due_at:localDate(extension.value),allow_resubmission:true});await openReport(parent,id);notice('재제출을 허용했습니다. 최초 답안은 보존됩니다.');},true));list.append(row);
    });
  }
  search.oninput=draw;submission.onchange=grading.onchange=draw;draw();
  box.append(button('현황 새로고침',()=>openReport(parent,id),true));
  if(!stopped)timers.push(setInterval(async()=>{
    if(parent.contains(document.activeElement))return;
    try{const next=await api('submissions?assignment_id='+id);if(stopped)return;report.students=next.students;rows=next.students;draw();}catch(error){showError(error);}
  },8000));
}
function gradeView(parent,report,student) {
  cleanup();cleanup=()=>{};
  parent.replaceChildren();
  const box=card(parent,student.name+' · 답안 채점');
  add(box,el('p',report.problem.body),el('div',student.version.body,{className:'answer-text'}));
  const model=el('details');add(model,el('summary','모범 답안'),el('p',report.problem.model_answer));box.append(model);
  const mode=report.problem.evaluation_mode||'score';
  const fields={};if(mode==='score')report.problem.rubrics.forEach(r=>{const f=field(box,r.label+' (0~'+r.max_score+'점) '+r.description,r.id,student.grade?.scores?.[r.id]??'','number');f.min=0;f.max=r.max_score;f.step=1;fields[r.id]=f;});
  const level=field(box,'성취 수준','level','','select');option(level,'','선택하세요');['매우 잘함','잘함','보통','노력 필요'].forEach(v=>option(level,v,v));level.value=student.grade?.level||'';level.parentElement.hidden=mode!=='level';
  const sum=el('p');sum.hidden=mode!=='score';box.append(sum);const update=()=>{sum.textContent='합계 '+Object.values(fields).reduce((n,f)=>n+Number(f.value),0)+'점';};Object.values(fields).forEach(f=>f.oninput=update);update();
  const feedback=field(box,'교사 피드백','feedback',student.grade?.feedback||'','textarea');
  let gradeId=student.grade?.id;
  Object.values(fields).forEach(f=>{f.oninput=()=>{gradeId=null;update();};});
  feedback.oninput=level.onchange=()=>{gradeId=null;};
  async function save(confirm) {
    const scores={};Object.entries(fields).forEach(([k,f])=>{if(f.value!=='')scores[k]=Number(f.value);});
    const r=await api('grade',{answer_version_id:student.version.id,scores,feedback:feedback.value,confirm,level:level.value});
    gradeId=r.id;notice(confirm?'채점을 완료했습니다. 학생에게 공개하려면 결과 공개를 눌러 주세요.':'채점을 임시 저장했습니다.');
  }
  add(box,button('채점 임시 저장',()=>save(false),true),button('채점 완료 저장',()=>save(true)),button('결과 공개',async()=>{if(!gradeId)throw new Error('채점 완료 저장을 먼저 해 주세요.');await api('publish',{grading_id:gradeId});notice('평가 결과를 공개했습니다.');}),
    button('목록으로',()=>openReport(parent,report.assignment.id),true));
  const index=report.students.indexOf(student);
  if(index+1<report.students.length)box.append(button('저장 후 다음 학생',async()=>{await save(true);const next=report.students.slice(index+1).find(s=>s.version);if(next)gradeView(parent,report,next);else await openReport(parent,report.assignment.id);},true));
}
function recordsView(parent) {
  const box=card(parent,'자료 다운로드·운영 설정');
  if(classId)box.append(el('a','선택 학급 답안·평가 CSV 다운로드',{href:'/api/essay/export?class_id='+classId,className:'button'}));
  add(box,el('p','학생 기록은 과제별 제출 현황과 학생 홈에서 확인합니다. 점수 수정과 공개 작업은 변경 이력으로 보관합니다.'),
    el('p','접속 코드는 학생에게 개별 전달해 주세요. 인터넷 공개 운영은 HTTPS 설정과 학교 개인정보 처리 안내를 완료한 뒤 진행해 주세요.'),
    el('p','학습 통계와 첨부 자료, 피드백 문구 관리는 다음 확장 단계입니다.',{className:'muted'}));
}
function studentHome(parent) {
  const box=card(parent,'오늘의 과제·학습 기록');
  if(!assignments.length)empty(box,'아직 배정된 과제가 없습니다.');
  assignments.forEach(a=>{
    const item=card(box,a.title);
    add(item,el('p',status(a.submission_status)+' · '+status(a.grading_status||'ungraded')+' · 마감 '+stamp(a.due_at)),
      button('문제·답안·피드백 보기',()=>studentAnswer(parent,a.id)));
  });
  box.append(button('과제 새로고침',async()=>{await refresh();render();},true));
}
async function studentAnswer(parent,id) {
  cleanup();
  const detail=await api('detail?assignment_id='+id);parent.replaceChildren();
  const box=card(parent,detail.problem.title);
  add(box,el('p',detail.problem.subject+' · '+status(detail.answer?.submission_status)),el('p',detail.problem.body));
  if(detail.problem.hint){const hint=el('details');add(hint,el('summary','힌트 보기'),el('p',detail.problem.hint));box.append(hint);}
  const answer=field(box,'내 생각을 써 보세요','body',detail.version?.body||'','textarea');answer.className='answer';
  const saved=el('p','저장된 답안을 불러왔습니다.',{role:'status',className:'saved'}),count=el('span');add(box,count,saved);
  let version=detail.answer?.current_version||0,dirty=false,chain=Promise.resolve(),disposed=false,timer,pending=null;
  const locked=['submitted','resubmission_complete'].includes(detail.answer?.submission_status);
  const closed=!!detail.assignment.due_at&&Date.now()>Date.parse(detail.assignment.due_at)&&!detail.assignment.allow_late;
  const future=!!detail.assignment.starts_at&&Date.now()<Date.parse(detail.assignment.starts_at);
  answer.disabled=locked||closed||future;
  async function save(submit=false) {
    if(disposed)return;
    chain=chain.catch(()=>{}).then(async()=>{
      if(disposed)return;
      const body=answer.value;
      saved.textContent='저장 중…';
      try {
        async function transmit() {
          const result=await api('answer',pending);
          version=result.version;pending=null;return result;
        }
        if(pending)await transmit();
        pending={assignment_id:id,body,expected_version:version,submit,request_id:crypto.randomUUID?crypto.randomUUID():String(Date.now())+'-'+Math.random().toString(36).slice(2)};
        const r=await transmit();
        version=r.version;dirty=answer.value!==body;
        saved.textContent=submit?'제출 완료 · '+stamp(r.saved_at):'저장됨 · '+stamp(r.saved_at);
        saved.className='saved';
        if(submit){answer.disabled=true;retry.disabled=true;submitBtn.disabled=true;await refresh();}
      } catch(error) {if(error.status&&error.status<500)pending=null;saved.textContent='저장 실패: '+error.message+' 입력은 화면에 유지됩니다. 재시도해 주세요.';saved.className='error';dirty=true;throw error;}
    });
    return chain;
  }
  answer.oninput=()=>{dirty=true;count.textContent=answer.value.length+'자';saved.textContent='저장 대기 중';clearTimeout(timer);timer=setTimeout(()=>save().catch(()=>{}),5000);};
  count.textContent=answer.value.length+'자';
  const retry=button('지금 저장·재시도',()=>save(),true);
  const submitBtn=button('제출하기',async()=>{
    if(!confirm('이 답안으로 제출할까요? 제출 후에는 선생님이 허용해야 수정할 수 있어요.'))return;
    clearTimeout(timer);answer.disabled=true;submitBtn.disabled=true;
    try {await save(true);}catch(error){answer.disabled=false;submitBtn.disabled=false;throw error;}
  });
  retry.disabled=submitBtn.disabled=answer.disabled;
  add(box,retry,submitBtn,button('과제 목록',async()=>{if(dirty)await save();await refresh();render();},true));
  if(closed||future)empty(box,closed?'마감된 과제입니다. 선생님께 기한 연장을 요청해 주세요.':'시작 시간 이후에 작성할 수 있습니다.');
  const resultBox=card(parent,'평가 결과');
  if(detail.result)add(resultBox,el('p',detail.result.level|| (detail.result.total_score===null?'선생님의 피드백':'총점 '+detail.result.total_score+'점')),el('p',detail.result.feedback));
  else empty(resultBox,'선생님이 공개한 평가 결과가 아직 없습니다.');
  if(detail.history.length){const history=card(parent,'제출 답안 이력');detail.history.forEach(v=>{const d=el('details');add(d,el('summary','버전 '+v.version+' · '+stamp(v.submitted_at)),el('pre',v.body));history.append(d);});}
  const interval=setInterval(()=>{if(dirty&&!answer.disabled)save().catch(()=>{});},30000);
  const leave=e=>{if(dirty){e.preventDefault();e.returnValue='';}};
  window.addEventListener('beforeunload',leave);
  cleanup=()=>{disposed=true;clearTimeout(timer);clearInterval(interval);window.removeEventListener('beforeunload',leave);};
}
$('login-form').onsubmit=async e=>{e.preventDefault();try{user=await api('login',Object.fromEntries(new FormData(e.target)));e.target.reset();notice();await start();}catch(error){showError(error);}};
if($('register-form'))$('register-form').onsubmit=async e=>{e.preventDefault();try{await api('register',Object.fromEntries(new FormData(e.target)));e.target.reset();notice('계정을 만들었습니다. 로그인해 주세요.');}catch(error){showError(error);}};
$('logout').onclick=async()=>{if(!confirm('로그아웃할까요? 작성 중인 답안은 먼저 저장해 주세요.'))return;cleanup();await api('logout',{});location.reload();};
api('session').then(async r=>{user=r;await start();}).catch(e=>{if(e.status!==401)showError(e);});
