'use strict';
// Generated cloud bundle only; load after all essay-stage modules, before scope.
// Keep the API client's errors, authentication and all server permissions intact.
// One request for the student's classes, shared by the home cards drawn in the same turn.
// Only an in-flight request is shared; nothing is kept once it has settled.
// A top-level function declaration of this classic script, so cloud-external-links-ui.js can call it too.
function studentHomeRooms() {
  const shared=studentHomeRooms; // the pending request is kept on the function, so this adds one global name only
  if(!shared.pending) {
    const request=api('memberships'), clear=()=>{ if(shared.pending===request) shared.pending=null; };
    shared.pending=request; request.then(clear,clear);
  }
  return shared.pending;
}
const CloudLearningUI = (() => {
  const rawApi = api;
  const list = value => Array.isArray(value) ? value : [];
  // alley8, donut, pico, edu-runner-3d left the online image (GAME-V15) and are marketplace server games now.
  // A course that already uses one still lists that id (coursesView adds unknown saved ids).
  const COURSE_GAME_OPTIONS = [['fraction_blitz', '분수 대작전 (기본)']];
  const COURSE_GRADE_BAND_OPTIONS = ['초등 1~2학년', '초등 3~4학년', '초등 5~6학년'];
  const query = (action, values) => action + '?' + new URLSearchParams(values);
  const can = action => {
    const room = classes.find(c => c.id === classId);
    return !!room && (room.owner === true || list(room.permissions).includes(action));
  };
  const date = value => {
    if (value === null || value === undefined || value === '') return null;
    const parsed = new Date(typeof value === 'number' && value < 1e12 ? value * 1000 : value);
    return Number.isNaN(parsed.getTime()) ? null : parsed;
  };
  const when = value => stamp(date(value)?.toISOString());
  const localInput = value => {
    const parsed = date(value);
    return parsed ? new Date(parsed.getTime() - parsed.getTimezoneOffset() * 60000).toISOString().slice(0, 16) : '';
  };
  const backupLabels = {saved:'저장 완료',saving:'저장 중',failed:'실패',pending:'백업 진행 중 또는 확인 필요',ready:'미생성',not_created:'생성되지 않음'};
  const backupLabel = value => backupLabels[value] || '상태 확인 필요';
  const kindLabels = {access:'열람',correction:'정정',deletion:'삭제 요청'};
  const stateLabels = {pending:'접수',reviewing:'검토 중',approved:'승인 기록',rejected:'반려',completed:'처리 완료 기록',pending_review:'교사 검토 대기',reported:'신고됨'};
  let answerClass = '';
  let answerBody = '';
  // Several existing Stage 4 tables pass child nodes as the second argument.
  const originalEl = el;
  el = function(tag, value, props) {
    if (!Array.isArray(value)) {
      if(value==='현재 정책 상태: 정책 미설정 · 보존 기간: 365일') value='현재 정책 상태: 정책 미설정 · 보존 기간: 미설정';
      if(value==='알림: 불변 백업(backups/) 및 과제 스냅샷(essay_snapshots)은 삭제되지 않고 영구 보존됩니다.') value='삭제 전 백업은 별도 잠금 저장소와 그 보존 정책에 따릅니다. 이 화면은 영구 보존을 보장하지 않습니다.';
      return originalEl(tag,value,props);
    }
    const node=originalEl(tag,null,props); node.append(...value); return node;
  };
  const originalNotice=notice;
  notice=function(message,error) {
    if(message==='가상 협의 결과가 확정되었습니다. 채점에 안전하게 반영됩니다.') message='가상 협의 검토 기록을 저장했습니다. 채점·결과 공개는 별도로 진행해 주세요.';
    return originalNotice(message,error);
  };

  // The LAN student screen omits class_id on support-profile. Use the current
  // authorized detail's class, never an arbitrary membership or teacher class.
  api = async function(path, data) {
    const url = new URL(path, 'https://cloud.invalid/'), action = url.pathname.slice(1);
    if (action === 'support-profile' && data === undefined && role === 'student' && !url.searchParams.has('class_id')) {
      if (!answerClass) throw new Error('과제를 다시 열어 학급 정보를 확인해 주세요.');
      url.searchParams.set('class_id', answerClass); path = action + url.search;
    }
    let result = await rawApi(path, data);
    if (action === 'detail' && data === undefined && role === 'student') {
      answerClass = result.assignment?.class_id || assignments.find(a => a.id === url.searchParams.get('assignment_id'))?.class_id || '';
      answerBody = result.problem?.body || '';
      if(!Array.isArray(result.history)) {
        const comparison=result.answer ? await rawApi(query('compare',{assignment_id:url.searchParams.get('assignment_id')})) : {versions:[]};
        result={...result,history:list(comparison.versions)};
      }
      // revision_allowed or explicit server retake permission unlocks history check; deadlines remain server-led.
      if(result.answer?.submission_status==='revision_allowed' || result.assignment?.allow_resubmission || result.assignment?.exception?.allow_resubmission) {
        result={...result,assignment:{...result.assignment,allow_resubmission:true}};
      }
    }
    // Stage 4 uses records/content; the cloud service returns results/excerpt.
    if (action === 'evidence-search' && result && data === undefined) {
      return {...result, records:list(result.results).map(r => ({...r, content:r.excerpt || ''}))};
    }
    return result;
  };
  async function section(parent, title, draw) {
    const box = card(parent, title);
    try { await draw(box); }
    catch (error) { box.append(el('p', error.message || '불러오지 못했습니다.', {className:'error'})); }
    return box;
  }
  async function privacyRequests(box, teacher) {
    const requests = await api('privacy-requests');
    if (!requests.length) empty(box, '접수된 요청이 없습니다.');
    for (const request of requests) {
      const row = card(box, (kindLabels[request.kind] || '요청') + ' · ' + (stateLabels[request.status] || statusText(request.status)));
      add(row, el('p', request.body), el('p', '접수 ' + when(request.created_at)), el('p', request.response || ''));
      if (!teacher) continue;
      const state = field(row, '처리 상태', 'requestStatus', '', 'select');
      for (const value of ['reviewing','approved','rejected','completed']) {
        if (request.kind !== 'deletion' || value !== 'completed') option(state, value, stateLabels[value]);
      }
      state.value = ['reviewing','approved','rejected','completed'].includes(request.status) && !(request.kind === 'deletion' && request.status === 'completed') ? request.status : 'reviewing';
      const response = field(row, '처리 내용·학교 확인 기록', 'response', request.response || '', 'textarea'); response.maxLength = 3000;
      if (request.kind === 'deletion') empty(row, '승인은 처리 기록입니다. 이 요청함에서 영구 삭제를 실행하거나 삭제 완료로 표시할 수 없습니다.');
      row.append(button('요청 처리 기록', async () => {
        await api('privacy-review', {id:request.id, status:state.value, response:response.value});
        await render('records'); notice('요청 처리 기록을 저장했습니다.');
      }, true));
    }
  }
  async function operations(parent, groups) {
    const dataHost=(groups&&groups.data)||parent;
    const aiHost=(groups&&groups.ai)||parent;
    const recordsHost=(groups&&groups.records)||parent;
    if(!groups) parent.append(button('내 학교 확인·개인정보·AI·기기 설정', () => render('setup'), true));
    await section(dataHost, '로컬 학급 자료 이관', async box => {
      empty(box, '교사 PC에서 직접 만든 이관 파일을 선택해 기존 온라인 학급으로 복사합니다. 이 화면은 파일을 자동으로 찾거나 읽지 않습니다. 대상 학급의 학생과 원본 학생을 교사가 직접 연결해야 합니다.');
      const picker=el('input',null,{type:'file',accept:'application/json,.json','ariaLabel':'생각쑥쑥 이관 파일 선택'});
      box.append(picker);
      const status=el('p','파일을 선택해 주세요.',{className:'muted'});box.append(status);
      let bundle=null, studentRows=[], studentMapFields={}, preview=null, previewButton=null;
      const mapBox=card(box,'학생 연결');mapBox.hidden=true;
      const reviewBox=card(box,'이관 전 확인');reviewBox.hidden=true;
      let reviewed=null;
      picker.onchange=async()=>{
        previewButton?.remove();previewButton=null;
        bundle=null;preview=null;studentRows=[];studentMapFields={};mapBox.replaceChildren(el('h2','학생 연결'));reviewBox.replaceChildren(el('h2','이관 전 확인'));mapBox.hidden=true;reviewBox.hidden=true;
        const file=picker.files?.[0];if(!file)return;
        if(file.size>8*1024*1024){picker.value='';status.textContent='파일은 8MB 이하여야 합니다.';return;}
        try{
          const parsed=JSON.parse(await file.text());
          if(!['think-grow-local-migration/v1','think-grow-local-migration/v2'].includes(parsed?.format))throw new Error('지원하지 않는 이관 파일입니다.');
          bundle=parsed;studentRows=list(bundle.students);status.textContent=`${bundle.source?.class?.name||'원본 학급'} · 학생 ${studentRows.length}명 · 문제 ${list(bundle.problems).length}개 · 과제 ${list(bundle.assignments).length}개 · 게임 ${list(bundle.game_packages).length}개 · 추가 기록 ${Number(bundle.record_count)||0}건`;
          if(!classId)throw new Error('먼저 상단에서 대상 온라인 학급을 선택해 주세요.');
          const online=list(await api(query('students',{class_id:classId})));
          mapBox.hidden=false;
          if(!studentRows.length)empty(mapBox,'연결할 원본 학생이 없습니다.');
          for(const source of studentRows){
            const select=field(mapBox,`${source.number||'번호 없음'} · ${source.name} → 온라인 학생`,'migrationStudent_'+source.source_id,'','select');
            option(select,'','온라인 학생을 선택해 주세요.');
            online.forEach(target=>option(select,target.id,`${target.number||'번호 없음'} · ${target.name}`));
            studentMapFields[source.source_id]=select;
          }
          previewButton=button('이관 내용 검증·미리보기',async()=>{
            if(!bundle)throw new Error('먼저 이관 파일을 선택해 주세요.');
            if(!classId)throw new Error('대상 온라인 학급을 선택해 주세요.');
            const student_map={};
            for(const source of studentRows){const target=studentMapFields[source.source_id]?.value;if(!target)throw new Error(`${source.name} 학생을 온라인 명부와 연결해 주세요.`);student_map[source.source_id]=target;}
            preview=await api('migration-preview',{package:bundle,target_class_id:classId,student_map});
            reviewBox.replaceChildren(el('h2','이관 전 확인'));
            add(reviewBox,el('p',`대상 학급: ${classes.find(c=>c.id===classId)?.name||classId}`),el('p',`학생 ${preview.student_count}명 · 문제 ${preview.problem_count}개 · 과제 ${preview.assignment_count}개 · 게임 패키지 ${preview.game_package_count||0}개 · 추가 기록 ${preview.record_count||0}건`));
            list(preview.game_titles).forEach(title=>reviewBox.append(el('p',`검토 대기 게임: ${title}`,{className:'muted'})));
            Object.entries(preview.record_category_counts||{}).forEach(([category,count])=>reviewBox.append(el('p',`${category}: ${count}건`,{className:'muted'})));
            list(preview.warnings).forEach(message=>reviewBox.append(el('p','• '+message,{className:'muted'})));
            reviewed=field(reviewBox,'파일 내용·학생 연결·제외 자료를 확인했고, 문제·과제 초안과 비공개 이관 기록 보관함을 만들도록 승인합니다. 이관 기록은 일반 온라인 기능에 자동 반영되지 않습니다.','migrationReviewed','','checkbox');
            reviewBox.append(button('확인한 자료를 온라인 학급에 초안으로 가져오기',async()=>{
              if(!preview||!reviewed?.checked)throw new Error('미리보기와 최종 확인이 필요합니다.');
              const student_map={};for(const source of studentRows)student_map[source.source_id]=studentMapFields[source.source_id].value;
              const result=await api('migration-import',{package:bundle,target_class_id:classId,student_map,preview_hash:preview.preview_hash,reviewed:true});
              status.textContent=`이관 완료 · 문제 ${result.problem_count}개 · 비공개 과제 초안 ${result.assignment_count}개 · 검토 대기 게임 ${result.game_package_count||0}개 · 보관 기록 ${result.record_count||0}건`;
              notice('문제·과제는 초안으로, 추가 기록은 비공개 이관 보관함으로 복사했습니다. 정책·교육과정 상태는 온라인 확인 전까지 적용되지 않습니다.');
              preview=null;reviewBox.hidden=true;await refresh();
            }));
            reviewBox.hidden=false;
          },true);box.append(previewButton);
        }catch(error){bundle=null;status.textContent=error.message||'파일을 읽지 못했습니다.';}
      };
      if(!can('assign')){picker.disabled=true;status.textContent='현재 학급에 과제 생성 권한이 없습니다.';}
    });
    await section(aiHost, 'AI 연결 상태', async box => {
      const [settings, providers] = await Promise.all([api('ai-settings'), api('ai-providers')]);
      const modelLine=el('p');
      modelLine.append(document.createTextNode('사용할 모델 · '),el('span',settings.model||'아직 정하지 않음',{className:'settings-model-name'}));
      add(box, el('p', 'AI 연결 키는 여기에서만 넣고 바꿉니다.'), el('p', (settings.configured?'키·모델 설정됨':'키·모델 미설정') + ' · ' + (settings.enabled?'사용 설정됨':'비활성화')),
        el('p', '현재 제공자: ' + (providers.find(p=>p.provider_id===settings.provider_id)?.name || settings.provider_id || '미설정')),
        modelLine,
        el('p', settings.policy_approved?'학교 외부 전송 정책 확인됨':'학교 외부 전송 정책 확인이 필요함'),
        el('p', '키는 서버에서 암호화해 보관하며 화면에 다시 보이지 않습니다. AI에 자료를 보낼 때는 학교 정책 확인과 교사의 전송 확인이 필요합니다.'));
      const provider=field(box,'AI 제공자','aiProvider',settings.provider_id||'openai','select');
      providers.forEach(p=>option(provider,p.provider_id,p.name+' · '+(p.has_key?'키 등록됨':'키 없음')));provider.value=settings.provider_id||'openai';
      const model=field(box,'모델 이름 (제공자가 안내한 ID)','aiModel',settings.model||providers.find(p=>p.provider_id==='openai')?.default_model||'');
      const key=field(box,'새 AI 연결 키 (키 교체 시에만 입력)','aiKey','','password'); key.autocomplete='new-password'; key.spellcheck=false;
      const enabled=field(box,'이 제공자 사용','aiEnabled','','select'); option(enabled,'true','사용'); option(enabled,'false','사용 안 함'); enabled.value=settings.enabled?'true':'false';
      provider.onchange=()=>{const selected=providers.find(p=>p.provider_id===provider.value);if(selected){model.value=selected.model||selected.default_model;key.placeholder=selected.has_key?'키 등록됨 — 비워두면 기존 키 유지':'개인 API 키 입력';}};
      box.append(button('AI 제공자 설정 저장',async()=>{
        const payload={provider_id:provider.value,model:model.value.trim(),enabled:enabled.value==='true',revision:settings.revision||0};
        if(key.value)payload.key=key.value;
        await api('ai-account-save',payload);key.value='';notice('AI 제공자 설정을 저장했습니다. 키는 다시 표시되지 않습니다.');await render('records');
      },true));
      box.append(button('선택한 제공자 연결 시험',async()=>{
        const result=await api(query('ai-provider-test',{provider_id:provider.value}));notice(result.message, !result.available);
      },true));
      const selectedProvider=settings.providers?.find(p=>p.provider_id===settings.provider_id);
      if(selectedProvider?.has_key)box.append(button('선택한 제공자 키 제거',async()=>{
        if(!await appConfirm('이 제공자의 저장된 AI 연결 키를 제거하고 사용을 끌까요?',{okLabel:'제거하기',danger:true}))return;
        await api('ai-account-save',{provider_id:provider.value,model:model.value.trim(),enabled:false,remove_key:true,revision:settings.revision||0});
        notice('선택한 제공자의 키를 제거했습니다.');await render('records');
      }));
    });
    await section(aiHost, '학교 개인정보 안내', async box => {
      const policy = await api('policy');
      { const list = policyNoticeList(policy); if (list) box.append(list); }
      empty(box, policy.approved?'학교 정책 확인 기록이 있습니다.':'학교 정책이 아직 확정되지 않았습니다.');
      box.append(button('학교 정책 확인·수정', () => render('setup'), true));
    });
    await section(dataHost, '저장한 문구·평가 기준 템플릿', async box => {
      const [phrases, templates] = await Promise.all([api('library?kind=phrase'), api('library?kind=rubric')]);
      if (!phrases.length && !templates.length) empty(box, '저장한 자료가 없습니다. 문구는 채점 화면에서, 평가 기준은 문제 편집 화면에서 저장합니다.');
      for (const item of [...phrases, ...templates]) {
        const row = card(box, item.title);
        add(row, el('p', item.kind === 'phrase'?'피드백 문구':'평가 기준'), button('자료 보관', async () => {
          await api('library-archive', {id:item.id}); await render('records');
        }, true));
      }
    });
    const tools = card(dataHost, '학습·피드백 도구');
    empty(tools, '공통 피드백·동료 피드백 검토는 과제 제출 현황에서, 학생별 지원·음성 피드백 대체 글은 채점 화면에서 사용합니다. 글쓰기 도움은 교사가 승인한 비계를 학생 과제 화면에 표시합니다.');
    tools.append(button('마켓플레이스(문항·게임 검색·공유)', () => { location.href = '/marketplace.html'; }, true));
    tools.append(button('수업 설계', () => typeof openTeacherView==='function' ? openTeacherView('수업 설계','courses') : render('courses'), true));
    if (can('read')) tools.append(button('과제·제출·채점', () => render('assignments'), true));
    if (can('analyze')) tools.append(button('학생·학급 학습 분석', () => render('statistics'), true));
    await section(aiHost, '개인정보 요청 처리', box => privacyRequests(box, true));
    const audit = foldCard(recordsHost, '관리·평가 변경 이력 (최근 200건)');
    try {
      const logs = await api('audit');
      if (!logs.length) empty(audit, '표시할 이력이 없습니다.');
      logs.forEach(item => audit.append(el('p', when(item.created_at) + ' · ' + item.action + ' · ' + item.target_type + ' · ' + item.target_id)));
    } catch (error) {
      audit.append(el('p', error.message || '불러오지 못했습니다.', {className:'error'}));
    }
    await section(recordsHost, '학급 보관·복원', async box => {
      empty(box, '학급 보관은 기록을 유지하고 학생 접근을 중단합니다. 상점·좌석표 같은 운영 기록을 정리하려면 보관 전에 각 화면에서 실행하세요. 백업 설정과 실행 기록은 설정 → 계정·데이터·백업에서 확인하세요.');
      box.append(el('p', '학급 보관·복원은 우리 반 → 학생 명단·로그인 → 학급 관리에서 합니다.', {className:'utility-help'}));
      box.append(button('학급 관리 열기', () => render('classes'), true));
    });
  }
  async function studentPrivacy(parent) {
    await beforeNavigate(); beforeNavigate = async () => {}; cleanup(); parent.replaceChildren();
    const box = card(parent, '개인정보 안내·내 요청'), policy = await api('policy');
    { const list = policyNoticeList(policy); if (list) box.append(list); }
    if (!policy.approved) empty(box, '학교 정책이 아직 확정되지 않았습니다. 선생님에게 문의해 주세요.');
    const rooms = await api('memberships'), room = field(box, '소속 학급', 'privacyClass', '', 'select');
    rooms.forEach(c => option(room, c.id, c.name));
    const kind = field(box, '요청 종류', 'kind', '', 'select'); Object.entries(kindLabels).forEach(([v,label]) => option(kind,v,label));
    const body = field(box, '요청 내용 (불필요한 개인정보 제외)', 'body', '', 'textarea'); body.maxLength = 2000;
    const submit = button('담당 선생님에게 요청 접수', async () => {
      if (!room.value || !body.value.trim()) throw new Error('소속 학급과 요청 내용을 확인해 주세요.');
      await api('privacy-request', {class_id:room.value, kind:kind.value, body:body.value});
      await studentPrivacy(parent); notice('요청을 접수했습니다. 삭제가 즉시 실행되지는 않습니다.');
    }); submit.disabled = !rooms.length;
    if (!rooms.length) empty(box, '활성 소속 학급이 없어 새 요청을 접수할 수 없습니다. 담당 선생님에게 문의해 주세요.');
    add(box, submit, button('과제 목록', () => render(), true));
    await section(box, '내 요청 처리 기록', target => privacyRequests(target, false));
  }

  async function studentLoginPageUrl() {
    const response=await fetch('/api/status',{cache:'no-store'});
    if (!response.ok) throw new Error('학생 입장 주소를 불러오지 못했습니다.');
    const status=await response.json();
    if (!status.student_direct_url) throw new Error('학생 입장 주소가 없습니다.');
    const base=new URL(status.student_direct_url,location.origin);
    if (base.origin!==location.origin || !['http:','https:'].includes(base.protocol)) throw new Error('학생 입장 주소를 확인해 주세요.');
    // D-3a: the short entrance (Hosting redirects it to the student login page).
    return new URL('/student',base);
  }
  // Student sign-in tools for the selected class: the login-page QR and the class
  // sign-in link (number + code). Shown in 우리 반 → 학생 명단·로그인.
  async function studentSigninTools(box,top) {
    let studentLoginUrl=null;
    try { studentLoginUrl=await studentLoginPageUrl(); } catch(error) { box.append(el('p',error.message,{className:'error'})); }
    if(studentLoginUrl && top) top.append(button('칠판에 띄우기',() => openStudentQr(document.getElementById('student-qr')),true));
    const cards=el('div',null,{className:'entry-cards'}); box.append(cards);
    if(studentLoginUrl) {
      cards.append(el('p','학생은 이 QR로 로그인 화면을 열고 학생 ID와 6자리 접속 코드를 입력합니다. QR에는 수업 토큰이나 학생별 정보가 들어 있지 않습니다.'),
        el('p','학생 로그인 주소: '+studentLoginUrl.href));
      const row=el('section',null,{className:'entry-card'}),qr=el('div');
      row.append(el('h3','학생용 프로그램 로그인'));
      if(typeof QRCode!=='undefined') new QRCode(qr,{text:studentLoginUrl.href,width:180,height:180,correctLevel:QRCode.CorrectLevel.M});
      else qr.append(el('p','QR 표시 기능을 불러오지 못했습니다. 아래 링크를 사용해 주세요.'));
      row.append(qr,el('a','학생 로그인 화면 열기',{href:studentLoginUrl.href})); cards.append(row);
      cards.append(button('학생 로그인 QR 인쇄',() => {
        document.body.classList.add('print-entry');
        const finish=() => { document.body.classList.remove('print-entry'); window.removeEventListener('afterprint',finish); };
        window.addEventListener('afterprint',finish); window.print();
      },true),el('p','이 QR은 수업 시간과 관계없이 학생 로그인 화면으로 연결됩니다. 게임 참여 QR은 로그인 후 별도로 사용합니다.'));
    }
    if(studentLoginUrl) {
      // Class sign-in link: a classroom device remembers the class, students
      // tap their number and the 6-digit code. Only numbers are shown.
      const linkBox=el('section',null,{className:'entry-card class-signin-link'}); box.append(linkBox);
      const drawLink=async next => {
        const s=next||await api('class-signin-link',{class_id:classId,op:'status'});
        linkBox.replaceChildren(el('h3','반 로그인 링크 · 번호 누르고 코드 입력'),
          el('p','교실 기기에서 이 QR이나 링크를 한 번 열면 그 기기가 우리 반을 기억합니다. 학생은 자기 번호를 누르고 6자리 접속 코드를 숫자판으로 누릅니다. 화면에는 번호만 보이고 이름은 나오지 않습니다.'));
        if(!s.active) {
          linkBox.append(button('반 로그인 링크 만들기',async () => { await drawLink(await api('class-signin-link',{class_id:classId,op:'issue'})); notice('반 로그인 링크를 만들었습니다.'); }));
          return;
        }
        const url=new URL(studentLoginUrl.href); url.hash='class='+encodeURIComponent(s.token);
        const qr=el('div'); linkBox.append(qr);
        if(typeof QRCode!=='undefined') new QRCode(qr,{text:url.href,width:180,height:180,correctLevel:QRCode.CorrectLevel.M});
        else qr.append(el('p','QR 표시 기능을 불러오지 못했습니다. 아래 링크를 사용해 주세요.'));
        linkBox.append(el('a','반 로그인 화면 열기',{href:url.href}),
          el('p','링크만으로는 로그인되지 않습니다. 링크가 밖으로 퍼졌다면 새 링크로 바꾸세요. 바꾸면 이전 링크를 기억한 기기는 다시 연결해야 합니다.',{className:'muted'}),
          button('새 링크로 바꾸기',async () => {
            if(!await appConfirm('지금 링크를 멈추고 새 링크를 만들까요? 교실 기기에서 새 링크를 다시 열어야 합니다.',{okLabel:'새 링크 만들기',danger:true})) return;
            await drawLink(await api('class-signin-link',{class_id:classId,op:'issue'})); notice('새 반 로그인 링크를 만들었습니다.');
          },true),
          button('링크 멈추기',async () => {
            if(!await appConfirm('반 로그인 링크를 멈출까요? 학생 ID와 접속 코드 로그인은 그대로 쓸 수 있습니다.',{okLabel:'멈추기',danger:true})) return;
            await drawLink(await api('class-signin-link',{class_id:classId,op:'stop'})); notice('반 로그인 링크를 멈췄습니다.');
          },true));
      };
      await drawLink().catch(error => linkBox.append(el('p',error.message,{className:'error'})));
    }
  }

  // Student QR button in the header and the classroom full-screen view (QRBTN).
  // The view only reads the sign-in link status; it never issues, replaces or stops a link.
  const STUDENT_QR_WARNING='이 QR을 찍은 기기는 우리 반을 기억합니다. 교실 기기에서만 찍게 해 주세요.';
  const STUDENT_QR_LINK_NOTE='이 QR을 교실 기기로 찍어 주세요.';
  let studentQrCheck=null, studentQrStage=null;
  const studentQrPageUrl=() => studentQrCheck||(studentQrCheck=studentLoginPageUrl().catch(() => null));
  async function initStudentQrButton() {
    const btn=document.getElementById('student-qr');
    if(!btn || typeof role==='undefined' || role!=='teacher') return;
    if(btn.dataset.bound!=='true') { btn.dataset.bound='true'; btn.addEventListener('click',() => { openStudentQr(btn).catch(showError); }); }
    btn.hidden=!await studentQrPageUrl();
  }
  async function openStudentQr(opener) {
    if(studentQrStage) return;
    const pageUrl=await studentQrPageUrl()||await studentLoginPageUrl();
    if(studentQrStage) return;
    const target=opener && !opener.hidden ? opener : document.activeElement;
    const state={classId:classId||'',tab:'login',status:{active:false},seq:0};
    const stage=el('div',null,{className:'student-qr-stage'});
    stage.setAttribute('role','dialog'); stage.setAttribute('aria-modal','true'); stage.setAttribute('aria-labelledby','student-qr-title');
    const part=(tag,className) => { const node=el(tag,null,{className}); node.dataset.dismiss='true'; return node; };
    const textButton=(label,className,action) => { const node=el('button',label,{type:'button',className}); node.onclick=action; return node; };
    const top=part('div','student-qr-top'), title=el('h2','',{id:'student-qr-title',className:'student-qr-title'});
    const picker=el('select',null,{className:'student-qr-class'});
    picker.setAttribute('aria-label','학급');
    classes.forEach(room => picker.append(el('option',room.name,{value:room.id})));
    picker.value=state.classId; picker.hidden=classes.length<2;
    const tabs=el('div',null,{className:'student-qr-tabs'}); tabs.setAttribute('role','tablist');
    const tabLogin=textButton('학생 로그인','student-qr-tab',() => { state.tab='login'; draw(); });
    const tabLink=textButton('반 로그인 링크','student-qr-tab',() => { state.tab='link'; draw(); });
    for(const tab of [tabLogin,tabLink]) tab.setAttribute('role','tab');
    tabs.append(tabLogin,tabLink);
    const closeButton=textButton('×','student-qr-close',() => close()); closeButton.setAttribute('aria-label','닫기');
    top.append(title,picker,tabs,closeButton);
    const warning=el('p',STUDENT_QR_WARNING,{className:'student-qr-warning'}); warning.hidden=true;
    const body=part('div','student-qr-body'), qrBox=el('div',null,{className:'student-qr-box'}), qrHolder=el('div'), address=el('p','',{className:'student-qr-address'});
    qrBox.append(qrHolder); body.append(warning,qrBox,address);
    const status=el('p','',{className:'student-qr-status'}); status.setAttribute('role','status');
    const actions=part('div','student-qr-actions');
    const printButton=textButton('인쇄','student-qr-action',() => {
      document.body.classList.add('print-student-qr');
      const finish=() => { document.body.classList.remove('print-student-qr'); window.removeEventListener('afterprint',finish); };
      window.addEventListener('afterprint',finish); window.print();
    });
    const copyButton=textButton('주소 복사','student-qr-action',async () => {
      try { await navigator.clipboard.writeText(pageUrl.href); status.textContent='주소를 복사했습니다.'; notice('주소를 복사했습니다.'); }
      catch(error) {
        try { const range=document.createRange(); range.selectNodeContents(address); const selection=window.getSelection(); selection.removeAllRanges(); selection.addRange(range); } catch(selectError) {}
        status.textContent='복사하지 못했습니다. 선택된 주소를 직접 복사해 주세요.'; notice(status.textContent);
      }
    });
    const listButton=textButton('학생 명단·로그인으로','student-qr-action',() => {
      const next=state.classId; close();
      if(next && next!==classId && typeof setClassId==='function') setClassId(next);
      Promise.resolve(render('classes')).catch(showError);
    });
    actions.append(printButton,copyButton,listButton);
    stage.append(top,body,status,actions);

    let fallbackLink=null;
    const size=() => Math.floor(Math.min(innerHeight*.6,innerWidth*.8));
    function draw() {
      const linkOn=!!state.status.active;
      if(state.tab==='link' && !linkOn) state.tab='login';
      const isLink=state.tab==='link', room=classes.find(c => c.id===state.classId);
      title.textContent=room ? room.name : '학생 로그인';
      tabLogin.setAttribute('aria-selected',String(!isLink)); tabLink.setAttribute('aria-selected',String(isLink));
      tabLink.hidden=!linkOn; warning.hidden=!isLink; copyButton.hidden=isLink;
      qrHolder.replaceChildren(); fallbackLink=null;
      const text=pageUrl.href;
      let qrText=text;
      if(isLink && state.status.token) { const url=new URL(text); url.hash='class='+encodeURIComponent(state.status.token); qrText=url.href; }
      if(typeof QRCode!=='undefined') { const side=size(); new QRCode(qrHolder,{text:qrText,width:side,height:side,correctLevel:QRCode.CorrectLevel.M}); }
      else {
        qrHolder.append(el('p','QR 표시 기능을 불러오지 못했습니다. 아래 링크를 사용해 주세요.'));
        if(!isLink) { fallbackLink=el('a','학생 로그인 화면 열기',{href:text}); qrHolder.append(fallbackLink); }
      }
      let shown=text.replace(/^https?:\/\//,''); try { shown=decodeURI(shown); } catch(error) {}
      address.textContent=isLink ? STUDENT_QR_LINK_NOTE : shown;
    }
    async function load() {
      const mine=++state.seq; let result={active:false};
      if(state.classId) { try { result=await api('class-signin-link',{class_id:state.classId,op:'status'}); } catch(error) { result={active:false}; } }
      if(mine!==state.seq || studentQrStage!==stage) return;
      state.status=result||{active:false}; draw();
    }
    picker.onchange=() => { state.classId=picker.value; state.tab='login'; state.status={active:false}; draw(); load(); };

    const inertTargets=[document.getElementById('workspace'),document.querySelector('header.app-header'),document.querySelector('footer')].filter(Boolean);
    const focusables=() => [closeButton,picker,tabLogin,tabLink,printButton,copyButton,listButton,fallbackLink].filter(node => node && !node.hidden && !node.disabled);
    const onKey=event => {
      if(event.key==='Escape') { event.preventDefault(); close(); return; }
      if(event.key!=='Tab') return;
      const list=focusables(), index=list.indexOf(document.activeElement);
      if(event.shiftKey ? index<=0 : index===list.length-1 || index<0) { event.preventDefault(); list[event.shiftKey ? list.length-1 : 0].focus(); }
    };
    const onResize=() => draw();
    function close() {
      if(studentQrStage!==stage) return;
      studentQrStage=null;
      document.removeEventListener('keydown',onKey,true); window.removeEventListener('resize',onResize);
      stage.remove(); inertTargets.forEach(node => { node.inert=false; });
      document.body.classList.remove('print-student-qr');
      try { target.focus(); } catch(error) {}
    }
    stage.addEventListener('click',event => { if(event.target===stage || event.target.dataset?.dismiss==='true') close(); });
    studentQrStage=stage;
    inertTargets.forEach(node => { node.inert=true; });
    document.body.append(stage); draw();
    document.addEventListener('keydown',onKey,true); window.addEventListener('resize',onResize);
    closeButton.focus();
    await load();
  }
  if(typeof refresh==='function') {
    const baseRefresh=refresh;
    refresh=async function() {
      const result=await baseRefresh.apply(this,arguments);
      if(typeof role!=='undefined' && role==='teacher') initStudentQrButton().catch(() => {});
      return result;
    };
  }
  if(typeof showLoginView==='function') {
    const baseShowLoginView=showLoginView;
    showLoginView=function() {
      const btn=document.getElementById('student-qr'); if(btn) btn.hidden=true;
      return baseShowLoginView.apply(this,arguments);
    };
  }

  const baseClassView = classView;
  classView = async function signinClassView(parent) {
    const result = await baseClassView(parent);
    if (typeof role === 'undefined' || role !== 'teacher' || !classId) return result;
    await section(parent,'학생 로그인 · QR과 반 로그인 링크',async box => {
      const top=el('div',null,{className:'student-qr-open-row'}); box.append(top);
      box.append(el('p','학생 ID와 6자리 접속 코드는 위 학생 목록의 "접속 코드 카드 인쇄"로 한 번에 나눠 줄 수 있습니다.'));
      await studentSigninTools(box,top);
    });
    return result;
  };

  // 학생별 처리 근거와 허용 기록. 학생 명단·로그인 화면의 접는 카드(box)에 내용만 그린다. 학급 주인에게만 부른다.
  processingPermissionsSection = async function(box) {
    const [permissions,students] = await Promise.all([api(query('processing-permissions',{class_id:classId})),api(query('students',{class_id:classId}))]);
    empty(box,'학교의 실제 처리 근거를 기록하세요. 학교 정책과 학생별 허용 기록이 모두 유효해야 해당 처리를 이용할 수 있습니다.');
    const student=field(box,'학생','processingStudent','','select'); students.forEach(s => option(student,s.id,s.number+' · '+s.name));
    const purpose=field(box,'처리 목적','processingPurpose','','select');
    [['external_ai','외부 AI'],['photo','사진 답안'],['audio','음성 답안'],['peer_review','동료 공유']].forEach(([v,label]) => option(purpose,v,label));
    const state=field(box,'확인 상태','processingState','','select');
    [['unknown','미확인'],['allowed','허용 근거 확인'],['denied','허용하지 않음'],['withdrawn','철회']].forEach(([v,label]) => option(state,v,label));
    const evidence=field(box,'학교 근거·동의 확인 기록 (불필요한 개인정보 제외)','processingEvidence','','textarea'); evidence.maxLength=2000;
    const effective=el('p'); box.append(effective);
    const chosen=() => list(permissions.records).find(r => r.student_id===student.value && r.purpose===purpose.value);
    const draw=() => { const r=chosen(); state.value=r?.state||'unknown'; evidence.value=r?.evidence||''; effective.textContent=r?.effective?'현재 정책에 연결된 허용 기록':'미허용·미확인 또는 정책 변경으로 재확인 필요'; };
    student.onchange=purpose.onchange=draw; draw();
    const save=button('학생 처리 기록 저장',async () => {
      await api('processing-save',{class_id:classId,student_id:student.value,purpose:purpose.value,state:state.value,evidence:evidence.value,policy_hash:permissions.policy_hash,revision:chosen()?.revision||0});
      await openClassManage('processing'); notice('학생 처리 기록을 저장했습니다.');
    }); save.disabled=!students.length; box.append(save);
  };

  // 수업 구역. '오늘' 화면의 카드 '수업 열고 마치기' 안(host)에 그린다. 학급 주인에게만 서버에 묻는다. 열고 닫은 뒤에는 이 구역만 다시 그린다.
  lessonRunSection = async function(host) {
    host.replaceChildren();
    if (!classId) { empty(host, '위쪽에서 학급을 고르면 수업을 열 수 있어요.'); return; }
    const room = classes.find(c => c.id === classId);
    if (room?.owner !== true) { empty(host, '수업 열기와 마무리는 대표 교사가 합니다.'); return; }
    const box = host;
    let check;
    try { check = await api(query('lesson-preflight',{class_id:classId})) || {}; }
    catch(error) { host.replaceChildren(el('p', error && error.message ? error.message : '수업 상태를 불러오지 못했습니다.', {className:'error'})); return; }
    add(box,el('p','활성 학생 계정 '+Number(check.active_student_accounts||0)+'명 · 기기 수나 현재 접속 수가 아닙니다.'),
      ...(typeof check.free_bytes==='number' ? [el('p','남은 저장 공간 '+(check.free_bytes/1024**3).toFixed(1)+'GB')] : []),
      el('p','최근 완료 백업: '+when(check.latest_backup_at)),el('p','학생 기기와 학교망의 실제 접속·인쇄는 별도로 확인해 주세요. 수업 종료 백업은 내 백업 정책에서 별도로 선택할 수 있습니다.'));
    let studentLoginUrl=null;
    try { studentLoginUrl=await studentLoginPageUrl(); } catch(error) { box.append(el('p',error.message,{className:'error'})); }
    box.append(el('p','학생 로그인 QR, 반 로그인 링크, 접속 코드 카드는 우리 반 → 학생 명단·로그인에 모았습니다.'),
      button('학생 명단·로그인 열기',() => render('classes'),true));
    const minutes=field(box,'수업 운영 시간 (분, 5~120)','lessonMinutes',30,'number'); minutes.min=5; minutes.max=120; minutes.step=1;
    const activeLesson=list(check.lessons).find(lesson=>{
      const expiry=date(lesson.expires_at||lesson.expires)?.getTime()||0;
      return !lesson.closed_at&&expiry>Date.now();
    });
    if(activeLesson) box.append(el('p','현재 수업이 진행 중입니다. 학생 로그인 QR은 계속 사용할 수 있습니다.'));
    const open=button('수업 운영 기록 시작',async () => {
      const duration=Number(minutes.value);
      if (!Number.isInteger(duration)||duration<5||duration>120) throw new Error('수업 운영 시간은 5~120분의 정수로 입력해 주세요.');
      await api('lesson-open',{class_id:classId,minutes:duration,issue_cards:false});
      await lessonRunSection(host); notice('수업 운영 기록을 시작했습니다. 학생 로그인 QR은 계속 사용할 수 있습니다.');
    }); open.disabled=!studentLoginUrl||Boolean(activeLesson); box.append(open);
    for(const lesson of list(check.lessons)) {
      const row=card(box,'수업 '+when(lesson.created_at));
      add(row,el('p',(lesson.closed_at?'종료됨':'운영 종료 예정 '+when(lesson.expires))+' · 백업 '+backupLabel(lesson.backup_state)),el('p',lesson.backup_error||''));
      if(lesson.backup_pending) {
        row.append(el('p','서버가 백업을 이어서 처리합니다.'+(lesson.backup_retry_after?' 재시도 예정: '+when(lesson.backup_retry_after):'')));
        row.append(button('종료 백업 다시 확인·진행',async()=>{
          const result=await api('lesson-close',{id:lesson.id});await lessonRunSection(host);
          notice('종료 백업 '+backupLabel(result.backup)+(result.backup_error?' ('+result.backup_error+')':''));
        },true));
      }
      if(!lesson.closed_at) row.append(button('수업 종료',async () => {
        if(!await appConfirm('수업을 종료할까요? 수업 종료 백업을 켠 경우 정책 확인 후 백업이 시작됩니다. 학생 로그인 QR은 학생 로그인 화면으로 계속 연결됩니다.',{okLabel:'종료하기',danger:true})) return;
        const result=await api('lesson-close',{id:lesson.id}); await lessonRunSection(host); notice('수업 종료 · 백업 '+backupLabel(result.backup)+(result.backup_error?' ('+result.backup_error+')':''));
      },true));
    }
  };

  const lessonFlowEditor = async function(parent, template) {
    const detail = await api(query('lesson-template-detail', {id:template.id}));
    const materials = await api(query('lesson-template-materials', {id:template.id}));
    const problems = list(materials.problems);
    const activityList = list(materials.activities);
    const flow = detail.flow && Array.isArray(detail.flow.steps)
      ? JSON.parse(JSON.stringify(detail.flow)) : {version:1,steps:[]};
    const activityTitles = {};
    activityList.forEach(activity => { activityTitles[activity.id] = activity.title; });
    const kindLabels = {assignment:'과제',inquiry:'탐구 활동',game:'게임 성찰'};
    const problemTitle = id => (problems.find(problem => problem.id === id) || {}).title || id;
    const materialLabel = item => item.owner_material ? ' · 소유자 공유' : ' · 내 자료';
    const stepTitle = step => {
      if(step.kind === 'assignment') return problemTitle(step.problem_id);
      if(step.kind === 'inquiry') return activityTitles[step.activity_id] || step.activity_id;
      return step.game_id + (step.reflection_problem_id ? ' · ' + problemTitle(step.reflection_problem_id) : ' · 새 성찰 문제');
    };
    const panel = card(parent, '수업 흐름 저장·재실행 — ' + template.title);
    panel.append(el('p','도입 질문 → 탐구 → 게임 성찰처럼 이미 만든 자료를 순서대로 묶어 저장하고 다른 학급에서 다시 배정합니다. 원본 문제·탐구 활동·게임은 바뀌지 않습니다.',{className:'muted'}));
    panel.append(el('p',materials.notice || '내 자료와 이 수업자료 소유자가 공유한 자료만 표시합니다.',{className:'muted'}));
    const stepsBox = card(panel,'저장된 단계');
    let dirty = false;
    const renderSteps = () => {
      stepsBox.replaceChildren();
      if(!flow.steps.length) { empty(stepsBox,'아직 저장된 단계가 없습니다.'); return; }
      flow.steps.forEach((step,index) => {
        const row = card(stepsBox,(index + 1) + '. ' + kindLabels[step.kind] + (step.label ? ' · ' + step.label : ''));
        row.append(el('p','자료: ' + stepTitle(step)),button('이 단계 삭제',() => {
          flow.steps.splice(index,1); dirty = true; renderSteps();
        },true));
      });
    };
    const builder = card(panel,'단계 추가');
    const kind = field(builder,'활동 종류','flowKind','assignment','select');
    option(kind,'assignment','과제 (문제 배포)');
    option(kind,'inquiry','탐구 활동 (대상 학급에 새로 복제)');
    option(kind,'game','게임 성찰 과제');
    const label = field(builder,'단계 이름 (선택)','flowLabel','');
    const refBox = el('div'); builder.append(refBox);
    let readRef = () => null;
    async function drawRef() {
      refBox.replaceChildren(); readRef = () => null;
      if(kind.value === 'assignment') {
        const select = field(refBox,'배포할 문제','flowProblem','','select');
        if(!problems.length) option(select,'','사용할 수 있는 문제가 없습니다');
        problems.forEach(problem => option(select,problem.id,problem.title + materialLabel(problem)));
        readRef = () => select.value ? {problem_id:select.value} : null;
      } else if(kind.value === 'game') {
        const game = field(refBox,'게임 ID','flowGameId','');
        const reflection = field(refBox,'성찰 문제 (선택, 비우면 새 성찰 문제 생성)','flowReflection','','select');
        option(reflection,'','새 성찰 문제 만들기');
        problems.forEach(problem => option(reflection,problem.id,problem.title + materialLabel(problem)));
        const launch = field(refBox,'승인되어 수업에 추가된 게임이면 수업 시작 시 게임 방도 함께 열기','flowLaunchRoom','','checkbox');
        readRef = () => game.value.trim() ? {game_id:game.value.trim(),reflection_problem_id:reflection.value || undefined,
          launch_room:launch.checked === true} : null;
      } else {
        const select = field(refBox,'탐구 활동','flowInquiry','','select');
        if(!activityList.length) option(select,'','사용할 수 있는 탐구 활동이 없습니다');
        else option(select,'','활동 선택');
        activityList.forEach(activity => option(select,activity.id,
          activity.title + (activity.class_id ? ' · ' + activity.class_id : '') + materialLabel(activity)));
        readRef = () => select.value ? {activity_id:select.value} : null;
      }
    }
    kind.addEventListener('change',drawRef);
    await drawRef();
    builder.append(button('이 단계 추가',() => {
      const ref = readRef();
      if(!ref) throw new Error('추가할 자료를 선택해 주세요.');
      const step = Object.assign({kind:kind.value},ref);
      if(label.value.trim()) step.label = label.value.trim();
      flow.steps.push(step); dirty = true; renderSteps();
    },true));
    panel.append(button('수업 흐름 저장',async () => {
      const saved = await api('lesson-flow-save',{id:template.id,flow});
      flow.steps = saved.flow.steps; dirty = false; renderSteps();
      notice('수업 흐름을 저장했습니다. 다른 학급에서 다시 실행할 수 있습니다.');
    },true));
    const runBox = card(panel,'다른 학급에 재실행');
    const target = field(runBox,'대상 학급','flowTargetClass','','select');
    if(!classes.length) option(target,'','먼저 학급을 만들어 주세요');
    classes.forEach(room => option(target,room.id,room.name));
    const startsAt = field(runBox,'시작 시간 (선택)','flowStartsAt','','datetime-local');
    const dueAt = field(runBox,'마감 시간 (선택)','flowDueAt','','datetime-local');
    const draft = field(runBox,'초안으로 만들기 (검토 전 권장)','flowDraft','','checkbox'); draft.checked = true;
    const resultBox = el('div'); runBox.append(resultBox);
    let pendingRunKey = null;
    const statusLabels = {completed:'모든 단계 완료',partial:'일부 단계 실패',failed:'실행 실패',running:'실행 중',interrupted:'중단됨'};
    const renderRunResult = result => {
      resultBox.replaceChildren();
      const summary = card(resultBox,result.replayed ? '이미 처리한 실행입니다' : '재실행 결과');
      summary.append(el('p','상태: ' + (statusLabels[result.status] || statusText(result.status))));
      list(result.steps).forEach((step,index) => {
        const row = card(summary,(index + 1) + '. ' + (kindLabels[step.kind] || '활동') + (step.label ? ' · ' + step.label : ''));
        row.append(el('p',step.status === 'created' ? '완료' : step.status === 'blocked'
          ? '차단됨: ' + (step.error || '실행 계약을 확인할 수 없습니다.')
          : '실패: ' + (step.error || '알 수 없는 오류')));
        if(step.step_key) row.append(el('p','단계 키: ' + step.step_key,{className:'muted'}));
        if(step.assignment_id) row.append(el('p','과제 ID: ' + step.assignment_id,{className:'muted'}));
        if(step.activity_id) row.append(el('p','탐구 활동 ID: ' + step.activity_id + (step.entry_code ? ' · 입장 코드 ' + step.entry_code : ''),{className:'muted'}));
        if(step.room_code) row.append(el('p','게임 방 코드: ' + step.room_code,{className:'muted'}));
      });
      if(result.status !== 'completed') {
        summary.append(el('p','완료된 단계는 다시 만들지 않고 실패·중단된 단계만 다시 실행합니다.'));
        summary.append(button('실패한 단계만 다시 실행',async () => {
          const resumed = await api('lesson-flow-resume',{run_id:result.run_id});
          renderRunResult(resumed);
          notice(resumed.status === 'completed' ? '남은 단계를 모두 완료했습니다.' : '일부 단계가 아직 실패했습니다. 결과를 확인해 주세요.');
        },true));
      }
    };
    runBox.append(button('이 수업 흐름 재실행',async () => {
      if(!flow.steps.length) throw new Error('먼저 수업 흐름을 저장해 주세요.');
      if(dirty) throw new Error('변경한 단계를 먼저 저장한 뒤 재실행해 주세요.');
      if(!target.value) throw new Error('대상 학급을 선택해 주세요.');
      if(!pendingRunKey) pendingRunKey = (typeof crypto !== 'undefined' && crypto.randomUUID) ? crypto.randomUUID() : 'flow-' + Date.now() + '-' + Math.random().toString(36).slice(2);
      const result = await api('lesson-flow-run',{
        id:template.id,class_id:target.value,run_key:pendingRunKey,draft:draft.checked,
        starts_at:localDate(startsAt.value),due_at:localDate(dueAt.value)
      });
      pendingRunKey = null;
      renderRunResult(result);
      notice(result.status === 'completed' ? '수업 흐름을 재실행했습니다.' : '일부 단계가 실패했습니다. 결과를 확인해 주세요.');
    },true));
    renderSteps();
    panel.scrollIntoView({behavior:'smooth',block:'start'});
  };
  lessonTemplatesView=async function(parent) {
    const box=card(parent,'템플릿에서 시작'),templates=await api('lesson-templates');
    box.append(el('p','기본 템플릿이나 내 수업을 복제해 새 수업을 시작합니다. 복제하면 차시 계획이 단원·차시로 옮겨집니다.',{className:'muted'}));
    templates.forEach(template => {
      const row=card(box,template.title);
      add(row,el('p',template.subject+' · '+template.grade_band),el('p',template.overview||''),button('상세 보기 (차시별 계획·AI 약속)',async () => {
        const detail=await api(query('lesson-template-detail',{id:template.id})),panel=card(row,detail.title);
        for(const session of list(detail.sessions)) {
          const target=card(panel,session.title);
          for(const key of ['goal','intro_question','materials']) if(session[key]) target.append(el('p',session[key]));
          const activities=el('ul'); list(session.student_activities).forEach(value => activities.append(el('li',value))); target.append(activities);
          list(session.scaffold_hints).forEach(value => target.append(el('p',value)));
        }
        if(detail.ai_promise) { const promise=card(panel,detail.ai_promise.title); list(detail.ai_promise.rules).forEach(rule => promise.append(el('p',rule))); }
        panel.append(button('상세 닫기',() => panel.remove(),true));
      },true),button('템플릿 복제하여 사용',async () => {
        if(!await appConfirm('수업 계획을 내 목록으로 복제할까요? 과제는 별도로 배포합니다.',{okLabel:'복제하기'})) return;
        await api('lesson-template-clone',{id:template.id}); await openCourseTab('mine');
        notice("복제했습니다. '내 수업'에서 단원·차시를 이어서 구성해 주세요.");
      },true));
    });
    // The class AI promise is set on the stepped tutor screen; this is only a pointer to it.
    const tutorEntry=(() => {
      if(typeof arrangeTeacherNav!=='function'||typeof teacherNavGroups!=='function'||typeof openUtilityPanel!=='function') return null;
      for(const group of (arrangeTeacherNav(teacherNavGroups())||[])) {
        const item=(group.items||[]).find(entry => entry.utility==='ai-tutoring');
        if(item) return {group,item};
      }
      return null;
    })();
    if(tutorEntry) {
      const pointer=card(parent,'학급 AI 사용 약속');
      add(pointer,el('p',"학급 AI 사용 약속은 'AI 약속·학생 AI 튜터'에서 정합니다."),
        button('AI 약속·학생 AI 튜터 열기',() => openUtilityPanel('ai-tutoring',tutorEntry.group.label,tutorEntry.item.label),true));
    }
  };
  // Defined as a global (not declared elsewhere) so essay.js can detect it with typeof; absent in the LAN bundle.
  globalThis.problemShareSections=async function(parent) {
    const fold=foldCard(parent,'공유·내보내기'),packages=card(fold,'파일로 내보내기·가져오기');
    empty(packages,'내보내기는 문제·기준·학습 연결을 담습니다. 문제 본문과 예시 답안에 개인정보가 없는지 직접 확인하세요. 가져온 학습 연결과 비계는 다시 검토·승인해야 합니다.');
    const problems=await api('problems'),select=field(packages,'내보낼 문제','exportProblemSelect','','select'); problems.forEach(problem => option(select,problem.id,problem.title));
    packages.append(button('선택한 문제 패키지 다운로드',async () => {
      if(!select.value) throw new Error('내보낼 문제를 선택해 주세요.');
      const result=await api(query('package-export',{problem_id:select.value})),url=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)],{type:'application/json'}));
      const link=el('a','',{href:url,download:'think-grow-problem-'+select.value+'.json'}); document.body.append(link); link.click(); link.remove(); URL.revokeObjectURL(url); notice('문제 패키지를 내보냈습니다.');
    },true));
    const qti=card(packages,'표준(QTI 3.0) 내보내기');
    empty(qti,'QTI 3.0 단독 ZIP입니다. 실제 LMS 가져오기·실행·성적 전송 호환성은 아직 검증되지 않았습니다. 가져온 뒤 문항 유형·정답·배점·한글 표시를 직접 확인하세요.');
    const qtiInfo=el('div'); qti.append(qtiInfo);
    qti.append(button('선택한 문제 QTI 3.0 ZIP 다운로드',async () => {
      if(!select.value) throw new Error('내보낼 문제를 선택해 주세요.');
      const info=await api(query('qti-export-info',{problem_id:select.value}));
      const response=await fetch(query('/api/essay/qti-export',{problem_id:select.value}),{cache:'no-store'});
      if(!response.ok){let value={};try{value=await response.json();}catch{}throw Error(value.error||'QTI 패키지를 내보내지 못했습니다.');}
      const url=URL.createObjectURL(await response.blob()),link=el('a','',{href:url,download:info.filename});
      document.body.append(link);link.click();link.remove();URL.revokeObjectURL(url);
      qtiInfo.replaceChildren();list(info.warnings).forEach(text=>qtiInfo.append(el('p',text)));
      notice('QTI 3.0 패키지를 내보냈습니다. LMS 가져오기 호환성은 검증되지 않았습니다.');
    },true));
    const fileInput=field(packages,'패키지 파일 (.json, 1MB 이하)','pkgFile','','file');
    fileInput.accept='.json,application/json';
    const paste=el('details'),pasteSummary=el('summary','직접 붙여넣기'); paste.append(pasteSummary);
    const input=field(paste,'공유 파일 내용','pkgJson','','textarea'),preview=el('div'); packages.append(paste,preview); let proposed=null;
    input.oninput=() => { proposed=null; preview.replaceChildren(); };
    const previewPackage=async () => {
      proposed=null; preview.replaceChildren(); const source=input.value,result=await api('package-preview',{package:JSON.parse(source)});
      if(input.value!==source) throw new Error('입력이 바뀌었습니다. 다시 미리보기해 주세요.'); proposed=result;
      add(preview,el('h3',result.title+' · '+result.subject),el('p','평가 기준 '+result.rubrics_count+'개 · 학습 연결 '+(result.has_learning_spec?'있음':'없음')));
      const reviewed=field(preview,'문제 내용과 이용 범위를 검토했습니다.','impReview','','checkbox');
      preview.append(button('검토 확인 및 내 문제은행으로 가져오기',async () => {
        if(!proposed||proposed!==result||input.value!==source||!reviewed.checked) throw new Error('현재 입력의 미리보기와 검토 확인이 필요합니다.');
        await api('package-import',{package:result.package,preview_hash:result.preview_hash,reviewed:true}); proposed=null; preview.replaceChildren(); await refresh(); notice('문제를 가져왔습니다. 학습 연결과 비계를 다시 검토해 주세요.');
      }));
    };
    fileInput.onchange=() => Promise.resolve().then(async () => {
      const file=fileInput.files&&fileInput.files[0]; if(!file) return;
      if(file.size>1024*1024) { fileInput.value=''; throw new Error('패키지 파일은 1MB 이하만 가져올 수 있습니다.'); }
      input.value=await file.text(); await previewPackage();
    }).catch(showError);
    packages.append(button('패키지 무결성 검증 및 미리보기',previewPackage,true));
    const shareBox=card(fold,'교사 자료실 공유');
    if(new URLSearchParams(location.search).get('marketplace-share')==='problem'){
      history.replaceState(null,'',location.pathname);
      fold.open=true;
      setTimeout(()=>{shareBox.scrollIntoView({behavior:'smooth',block:'start'});shareBox.classList.add('highlight-target');},150);
    }
    empty(shareBox,'내 문제를 교사 로그인 사용자에게 공유하고, 다른 교사의 자료는 내용을 검토한 뒤 내 문제은행으로 복사합니다. 학생에게 직접 공개되는 기능은 아닙니다.');
    shareBox.append(el('p','게시하면 로그인한 다른 교사에게 자신의 수업에서 이 자료를 복사·수정·사용할 수 있는 비독점적 허용을 제공합니다. 외부 재배포와 판매 권한은 포함하지 않습니다. 확인 문구는 교사 본인의 진술이며 학교나 법률기관의 승인을 뜻하지 않습니다.'));
    const shareSelect=field(shareBox,'공유할 내 문제','shareProblemSelect','','select');
    shareSelect.multiple=true;shareSelect.size=Math.min(8,Math.max(3,problems.length));
    shareBox.append(el('p','한 문항은 하나만 선택하고, 문제 묶음은 Ctrl(Windows) 또는 Command(Mac)을 누른 채 여러 문항을 선택하세요. 첨부는 파일 원본과 해시를 확인해 복사합니다.'));
    problems.forEach(problem=>option(shareSelect,problem.id,problem.title+' · '+(problem.subject||'교과 미지정')));
    shareBox.append(el('p','공유 설명과 태그는 마켓플레이스 검색에 사용됩니다. 설명은 500자까지, 태그는 30자 이하 10개까지 입력할 수 있습니다.'));
    const shareDesc=field(shareBox,'공유 설명 (마켓플레이스 검색용)','shareDescription','','textarea');
    const shareTags=field(shareBox,'태그 (쉼표 구분) 예: 증발, 관찰','shareTags','','text');
    shareBox.append(el('p','수업 적합 정보는 선택 입력입니다. 비워 두면 미기록으로 표시되고, "필요 없음"을 선택하면 기록된 값으로 구분됩니다. 검토자 확인 정보와는 별도로 게시자 입력으로 표시됩니다.'));
    const shareMinutes=field(shareBox,'예상 소요 시간 (분, 1~600, 비우면 미기록)','shareMinutes','','number');
    const shareStandards=field(shareBox,'성취기준 ID (정확한 ID를 쉼표로 구분, 없으면 미기록)','shareStandards','','text');
    const shareDevices=field(shareBox,'필요 기기 (쉼표 구분)','shareDevices','','text');
    const shareDevicesNone=field(shareBox,'필요 기기 없음 (기록된 "필요 없음")','shareDevicesNone','','checkbox');
    const shareMaterials=field(shareBox,'준비물 (쉼표 구분)','shareMaterials','','text');
    const shareMaterialsNone=field(shareBox,'준비물 없음 (기록된 "필요 없음")','shareMaterialsNone','','checkbox');
    const splitItems=value=>value.split(',').map(item=>item.trim()).filter(Boolean);
    const rightsAck=field(shareBox,'내가 이 교사 수업용 복사·수정·사용을 허용할 권리가 있음을 확인합니다.','shareRightsAck','','checkbox');
    const privacyAck=field(shareBox,'문제·예시 답안에 학생 이름, 답안, 개인정보가 없음을 확인합니다.','sharePrivacyAck','','checkbox');
    // MKCOVER: optional cover picture. It is sent after the share exists and never decides the share.
    const problemCover=window.MarketCover?window.MarketCover.field(shareBox,{getRow:()=>{
      const firstId=Array.from(shareSelect.selectedOptions||[]).map(item=>item.value).find(Boolean);
      const first=problems.find(problem=>problem.id===firstId)||{};
      return {type:'problem',title:first.title||'',subject:first.subject||'',grade_band:first.grade_band||''};}}):null;
    shareBox.append(button('선택한 문제를 교사 자료실에 게시',async()=>{
      const problemIds=shareSelect.selectedOptions?Array.from(shareSelect.selectedOptions).map(item=>item.value).filter(Boolean):[shareSelect.value].filter(Boolean);
      if(!problemIds.length) throw new Error('공유할 문제를 선택해 주세요.');
      if(problemIds.length>30) throw new Error('문제 묶음은 30문항까지 선택할 수 있습니다.');
      if(!rightsAck.checked||!privacyAck.checked) throw new Error('공유 권리와 개인정보 확인을 모두 표시해 주세요.');
      const tags=shareTags.value.split(',').map(item=>item.trim()).filter(Boolean);
      if(tags.length>10) throw new Error('태그는 10개까지 입력할 수 있습니다.');
      const publishPayload=problemIds.length===1?{problem_id:problemIds[0]}:{problem_ids:problemIds};
      const metadata={};
      if(shareMinutes.value.trim()) {
        const minutes=Number(shareMinutes.value);
        if(!Number.isInteger(minutes)||minutes<1||minutes>600) throw new Error('예상 소요 시간은 1~600분의 정수로 입력해 주세요.');
        metadata.estimated_minutes=minutes;
      }
      if(shareStandards.value.trim()) metadata.standard_ids=splitItems(shareStandards.value);
      if(shareDevicesNone.checked&&shareDevices.value.trim()) throw new Error('필요 기기 없음과 기기 목록을 동시에 입력할 수 없습니다.');
      if(shareMaterialsNone.checked&&shareMaterials.value.trim()) throw new Error('준비물 없음과 준비물 목록을 동시에 입력할 수 없습니다.');
      if(shareDevicesNone.checked) metadata.required_devices=[];
      else if(shareDevices.value.trim()) metadata.required_devices=splitItems(shareDevices.value);
      if(shareMaterialsNone.checked) metadata.required_materials=[];
      else if(shareMaterials.value.trim()) metadata.required_materials=splitItems(shareMaterials.value);
      const published=await api('problem-share-publish',{...publishPayload,...metadata,rights_confirmed:true,privacy_reviewed:true,
        description:shareDesc.value,tags});
      const coverOutcome=problemCover?await problemCover.upload('problem',published&&published.id):{status:'none'};
      const publishedText=problemIds.length===1?'문제를 교사 자료실에 게시했습니다.':'문제 묶음을 교사 자료실에 게시했습니다. 로그인한 교사만 열람할 수 있습니다.';
      notice(window.MarketCover?window.MarketCover.sharedMessage(publishedText,coverOutcome):publishedText);
      await render('problems');
    }));
    const catalog=card(shareBox,'공유 중인 교사 문제');
    const search=field(catalog,'제목·교과·학년·단원 검색','problemShareSearch','','search'),itemRows=[];
    const shared=await api('problem-shares');
    if(!list(shared).length) empty(catalog,'현재 공유 중인 자료가 없습니다.');
    list(shared).forEach(item=>{
      const row=card(catalog,item.title||'제목 없는 문제');
      itemRows.push({item,row});
      add(row,el('p',[item.subject,item.grade_band,item.unit].filter(Boolean).join(' · ')||'교과 정보 없음'),el('p',(item.problem_count>1?item.problem_count+'문항 · ':'')+(item.version||'')+' · 게시 '+(when(item.published_at)||'날짜 정보 없음')));
      const panel=el('div'); row.append(panel);
      row.append(button('내용 검토 후 가져오기',async()=>{
        panel.replaceChildren();
        const detail=await api(query('problem-share-detail',{id:item.id}));
        const checked=await api('package-preview',{package:detail.package});
        add(panel,el('h3',checked.title+' · '+checked.subject),el('p',checked.question_count?checked.question_count+'문항 묶음 · 첨부 '+(checked.attachment_count||0)+'개':'문항 유형 '+checked.question_type_label+' · 평가 기준 '+checked.rubrics_count+'개 · 첨부 '+(checked.attachment_count||0)+'개 · 학습 연결 '+(checked.has_learning_spec?'있음':'없음')));
        const reviewPackages=checked.package?.format==='think-grow-problem-bundle/v1'?checked.package.problems:[checked.package];
        reviewPackages.forEach((item,index)=>{
          const problem=item?.problem||{};
          add(panel,el('h4',(reviewPackages.length>1?(index+1)+'. ':'')+(problem.title||checked.title)),el('p',problem.body||'문제 본문 없음'));
          if(problem.model_answer) add(panel,el('p','예시 답안: '+problem.model_answer));
          if(problem.hint) add(panel,el('p','힌트: '+problem.hint));
          list(item?.rubrics).forEach((rubric,rubricIndex)=>add(panel,el('p',(rubricIndex+1)+'. '+(rubric.label||'평가 기준')+' · '+(rubric.max_score||0)+'점 · '+(rubric.description||''))));
          if(problem.question_type&&problem.question_type!=='essay'&&problem.question_config) { const raw=el('details'); raw.append(el('summary','문항 설정 자세히 보기'),el('pre',JSON.stringify(problem.question_config,null,2))); add(panel,raw); }
          list(problem.attachments).forEach(file=>add(panel,el('p','첨부: '+file.name+' · '+file.mime+' · '+file.bytes+'바이트 · SHA-256 '+file.sha256)));
        });
        const reviewed=field(panel,'문제 본문·예시 답안·평가 기준과 이용 권리를 확인했습니다.','sharedProblemReview','','checkbox');
        panel.append(button('검토한 문제를 내 문제은행에 복사',async()=>{
          if(!reviewed.checked) throw new Error('문제 내용과 이용 범위를 검토한 뒤 확인해 주세요.');
          await api('package-import',{package:checked.package,preview_hash:checked.preview_hash,reviewed:true,share_id:item.id});
          notice(checked.question_count?'문제 묶음을 내 문제은행에 복사했습니다. 각 문제의 학습 연결과 비계는 다시 검토해 주세요.':'문제를 내 문제은행에 복사했습니다. 학습 연결과 비계는 다시 검토해 주세요.');
          globalThis.TeacherSidebar?.choose('문제은행');
          await refresh(); await render('problems');
        },true));
      },true));
      if(item.is_owner) row.append(button('내 공유 자료 게시 철회',async()=>{
        if(!await appConfirm('자료실에서 더 이상 보이지 않게 할까요? 보존과 되돌림을 위해 기록은 삭제하지 않습니다.',{okLabel:'철회하기',danger:true})) return;
        await api('problem-share-withdraw',{id:item.id}); notice('공유를 철회했습니다. 원본 문제와 백업 기록은 유지됩니다.'); await render('problems');
      },true));
    });
    search.oninput=()=>{
      const term=search.value.trim().toLocaleLowerCase('ko-KR');
      itemRows.forEach(({item,row})=>{row.hidden=!!term&&!([item.title,item.subject,item.grade_band,item.unit].join(' ').toLocaleLowerCase('ko-KR').includes(term));});
    };
  };

  // Assignment-giving tools belong under 과제·평가 → 과제 내기·채점, not in the template
  // library: the game reflection and individual remedial assignment cards render there.
  async function assignmentExtrasPanels(parent) {
      if (classId) {
        const gBox = card(parent, '게임 연계 성찰 과제 배포 — "생각 한 스푼"');
        empty(gBox, '미니게임 활동 후 배운 개념이나 협동 경험을 기록하는 성찰 글쓰기 과제를 학급에 배포합니다.');
        const gameSelect = field(gBox, '연계 게임', 'gameRefId', '', 'select');
        COURSE_GAME_OPTIONS.forEach(([k, l]) => option(gameSelect, k, l));
        const gTitle = field(gBox, '과제 제목', 'gameRefTitle', '생각 한 스푼 — 게임에서 배운 점');
        const gPrompt = field(gBox, '성찰 질문', 'gameRefPrompt', '게임을 하면서 새롭게 알게 된 사실이나 친구와 협동한 경험을 적어 보세요.', 'textarea');
        gBox.append(button('학급에 "생각 한 스푼" 과제 배포', async () => {
          if (!gTitle.value.trim() || !gPrompt.value.trim()) throw new Error('과제 제목과 성찰 질문을 입력해 주세요.');
          await api('game-reflection-assign', {
            class_id: classId,
            game_id: gameSelect.value,
            title: gTitle.value.trim(),
            prompt: gPrompt.value.trim()
          });
          notice('학급에 게임 연계 성찰 과제를 배포했습니다.');
          globalThis.TeacherSidebar?.choose('과제·제출 현황');
          await refresh(); await render('assignments');
        }, true));

        await section(parent, '맞춤 보충 과제 배정', async rBox => {
          empty(rBox, '학습 지원이 필요한 학생을 선택하여 맞춤형 보충 문제를 개별 배정합니다.');
          const [probs, students] = await Promise.all([api('problems'), api(query('students', {class_id: classId}))]);
          if (!list(probs).length) { empty(rBox, '등록된 문제가 없습니다. 문제은행에서 문제를 먼저 등록해 주세요.'); return; }
          if (!list(students).length) { empty(rBox, '학급에 등록된 학생이 없습니다.'); return; }
          const rProb = field(rBox, '배정할 문제', 'remedialProblem', '', 'select');
          list(probs).forEach(p => option(rProb, p.id, p.title + ' (' + (p.subject || '일반') + ')'));
          const sContainer = card(rBox, '배정 대상 학생 선택');
          const sChecks = {};
          list(students).forEach(s => {
            const c = field(sContainer, s.number + ' · ' + s.name, 'rem_stu_' + s.id, '', 'checkbox');
            sChecks[s.id] = c;
          });
          rBox.append(button('선택한 학생에게 보충 과제 배정', async () => {
            const chosenSids = Object.keys(sChecks).filter(id => sChecks[id].checked);
            if (!chosenSids.length) throw new Error('과제를 배정할 학생을 한 명 이상 선택해 주세요.');
            if (!rProb.value) throw new Error('문제를 선택해 주세요.');
            const res = await api('remedial-assign', {
              class_id: classId,
              problem_id: rProb.value,
              student_ids: chosenSids
            });
            notice((res.student_count || chosenSids.length) + '명의 학생에게 보충 과제를 배정했습니다.');
            globalThis.TeacherSidebar?.choose('과제·제출 현황');
            await refresh(); await render('assignments');
          }, true));
        });
      }
  }
  const cloudBaseAssignmentView=assignmentView;
  assignmentView=async function(parent,...rest) {
    const result=await cloudBaseAssignmentView(parent,...rest);
    if(role==='teacher') await assignmentExtrasPanels(parent);
    return result;
  };

  // B08: 수업 -> 단원 -> 차시 composition and class publication.
  // The plan remains a teacher-owned lessonTemplates document; publishing only
  // creates class-scoped assignments/activities through the existing services.
  const courseStatusLabels = {published:'공개됨',partial:'일부 자료 준비 실패',archived:'공개 취소',publishing:'공개 중',failed:'공개 실패'};
  // MENU-M5: the '수업 설계' screen has tabs. A tab request is read once, then cleared.
  let courseTabRequest=null,courseHubTabs=null;
  const COURSE_TABS=['mine','templates','offerings'];
  const requestCourseTab=tab=>{courseTabRequest=tab;};
  const openCourseTab=tab=>{courseTabRequest=tab;return render('courses');};
  globalThis.requestCourseTab=requestCourseTab;
  globalThis.openCourseTab=openCourseTab;
  coursesView=async function(parent) {
    await beforeNavigate(); beforeNavigate=async()=>{};
    cleanup(); cleanup=()=>{};
    parent.replaceChildren();
    const requestedTab=courseTabRequest;
    courseTabRequest=null;
    courseHubTabs=null;
    const currentTab=COURSE_TABS.includes(requestedTab)?requestedTab:'mine';

    const intro=card(parent,'수업 설계 — 수업 → 단원 → 차시');
    helpNote(intro,'수업 계획은 한 번 만들고 여러 학급에 공개할 수 있습니다.','공개하면 기존 문제·탐구 활동·게임으로 학급별 과제·활동이 만들어지며, 답안·성적은 복제하지 않습니다. 학생에게는 공개한 수업만 보이고, 과제 제출 기록만 진도로 계산합니다.');

    courseHubTabs=teacherTabs(parent,{
      label:'수업 설계 구역',
      tabs:[{id:'mine',label:'내 수업'},{id:'templates',label:'템플릿에서 시작'},{id:'offerings',label:'학급 공개 현황'}],
      selected:currentTab,
      onSelect:async id=>{
        courseTabRequest=id;
        await render('courses');
        courseHubTabs?.focusSelected();
      }
    });
    const tabPanel=courseHubTabs.panel;
    if(currentTab==='templates') await lessonTemplatesView(tabPanel);
    else if(currentTab==='offerings') await drawCourseOfferings(tabPanel);
    else await drawMyCourses(tabPanel);

    async function drawMyCourses(panel) {
    const createBox=card(panel,'새 수업 만들기');
    const newTitle=field(createBox,'수업 이름','course_new_title','');
    const newSubject=field(createBox,'교과 (선택)','course_new_subject','');
    const newGrade=field(createBox,'학년군 (선택)','course_new_grade','');
    newSubject.setAttribute('list','course-new-subject-options');
    newGrade.setAttribute('list','course-new-grade-options');
    const subjectChoices=el('datalist',null,{id:'course-new-subject-options'});
    SUBJECT_OPTIONS.forEach(value=>subjectChoices.append(el('option',null,{value})));
    const gradeChoices=el('datalist',null,{id:'course-new-grade-options'});
    COURSE_GRADE_BAND_OPTIONS.forEach(value=>gradeChoices.append(el('option',null,{value})));
    createBox.append(subjectChoices,gradeChoices);
    createBox.append(button('수업 만들기',async()=>{
      if(!newTitle.value.trim()){
        if(typeof appFieldError==='function'&&appFieldError(newTitle,'수업 이름을 입력해 주세요.')) return;
        throw new Error('수업 이름을 입력해 주세요.');
      }
      const result=await api('course-plan-create',{
        title:newTitle.value.trim(),subject:newSubject.value.trim(),grade_band:newGrade.value.trim()
      });
      notice('수업을 만들었습니다. 단원과 차시를 구성해 주세요.');
      globalThis.TeacherSidebar?.choose('내 수업');
      await render('courses');
      return result;
    },true));

    const plans=await api('lesson-templates');
    const mine=list(plans).filter(plan=>!plan.is_builtin);
    const listBox=card(panel,'내 수업');
    if(!mine.length) empty(listBox,'아직 만든 수업이 없습니다. 위에서 새 수업을 만들거나, 템플릿에서 시작 탭에서 복제해 주세요.');
    mine.forEach(plan=>{
      const row=card(listBox,plan.title||'이름 없는 수업');
      const meta=[plan.subject,plan.grade_band].filter(Boolean).join(' · ');
      row.append(el('p',(meta?meta+' · ':'')+'단원 '+(plan.unit_count||0)+' · 차시 '+(plan.session_count||0),{className:'muted'}));
      if(plan.overview) row.append(el('p',plan.overview));
      row.append(button('수업 설계 열기',()=>courseEditor(row,plan),true));
      row.append(button('학급에 공개',()=>coursePublishPanel(row,plan),true));
      if(plan.has_flow) row.append(button('수업 흐름 저장·재실행 (이전 방식)',()=>lessonFlowEditor(row,plan),true));
    });
    }

    async function drawCourseOfferings(panel) {
    const offeringsBox=card(panel,'학급 공개 현황');
    const offerings=await api('course-offerings');
    const rows=list(offerings.offerings);
    if(!rows.length) empty(offeringsBox,'아직 학급에 공개한 수업이 없습니다.');
    rows.forEach(offering=>{
      const room=(Array.isArray(classes)?classes:[]).find(candidate=>candidate.id===offering.class_id);
      const row=card(offeringsBox,offering.title||'이름 없는 수업');
      row.append(el('p',(room?.name||offering.class_id||'학급')+' · '+(courseStatusLabels[offering.status]||statusText(offering.status))+' · 공개 '+when(offering.published_at),{className:'muted'}));
      row.append(el('p','단원 '+(list(offering.units).length)+' · 공개 버전 '+(offering.template_revision||'-')));
      const span=[offering.starts_at?'시작 '+when(offering.starts_at):'',offering.due_at?'마감 '+when(offering.due_at):''].filter(Boolean);
      if(span.length) row.append(el('p',span.join(' · '),{className:'muted'}));
      list(offering.errors).forEach(error=>row.append(el('p','자료 준비 실패: '+(error.error||'알 수 없는 오류'),{className:'error'})));
      row.append(button('구조·자료 확인',()=>{
        const panel=card(row,'공개된 수업 구조');
        list(offering.units).forEach((unit,unitIndex)=>{
          const unitCard=card(panel,(unitIndex+1)+'단원 · '+(unit.title||'단원'));
          list(unit.sessions).forEach((session,sessionIndex)=>{
            const sessionCard=card(unitCard,(sessionIndex+1)+'차시 · '+(session.title||'차시'));
            if(session.goal) sessionCard.append(el('p','목표: '+session.goal,{className:'muted'}));
            const items=list(session.items);
            if(!items.length) empty(sessionCard,'연결된 자료가 없습니다.');
            items.forEach(item=>{
              const kind={assignment:'과제',inquiry:'탐구 활동',game:'게임',quest:'퀘스트',material:'교육과정 자료'}[item.kind]||'자료';
              sessionCard.append(el('p',kind+' · '+(item.label||item.title||item.code||item.problem_id||item.activity_id||item.game_id||item.material_id||'자료')+' · '+(item.artifact_status==='ready'?'준비됨':'준비 실패')));
            });
          });
        });
        panel.append(button('닫기',()=>panel.remove(), true));
      },true));
      row.append(button(offering.status==='archived'?'다시 공개':'공개 취소',async()=>{
        if(!await appConfirm(offering.status==='archived'?'이 수업을 다시 학생에게 공개할까요?':'학생 화면에서 이 수업을 숨길까요? 기존 과제·활동 기록은 삭제되지 않습니다.',{okLabel:offering.status==='archived'?'공개하기':'숨기기',danger:offering.status!=='archived'})) return;
        await api('course-offering-update',{id:offering.id,action:offering.status==='archived'?'restore':'archive'});
        notice(offering.status==='archived'?'수업을 다시 공개했습니다.':'수업 공개를 취소했습니다.');
        await openCourseTab('offerings');
      },true));
    });
    }

    function coursePublishPanel(parent,plan) {
      const panel=card(parent,'학급에 공개 — '+(plan.title||'수업'));
      empty(panel,'공개하면 이 수업의 단원·차시 순서대로 기존 문제·탐구 활동·게임이 해당 학급에 만들어집니다. 같은 수업을 다시 공개하면 이미 만든 자료는 재사용합니다.');
      const room=field(panel,'공개할 학급','course_publish_class_'+plan.id,'','select');
      if(!list(classes).length) option(room,'','먼저 학급을 만들어 주세요');
      else option(room,'','학급 선택');
      list(classes).forEach(candidate=>option(room,candidate.id,candidate.name));
      const startInput=field(panel,'시작일 (비워 두면 바로 시작)','course_publish_starts_'+plan.id,'','datetime-local');
      const dueInput=field(panel,'마감일 (선택)','course_publish_due_'+plan.id,'','datetime-local');
      panel.append(el('p','날짜는 이번에 새로 만들어지는 과제에 들어갑니다. 전에 공개해서 이미 만든 과제의 날짜는 바뀌지 않습니다. 탐구 활동과 퀘스트에는 날짜가 없습니다.',{className:'muted'}));
      let runKey=null;
      const resultBox=el('div'); panel.append(resultBox);
      panel.append(button('이 수업을 학급에 공개',async()=>{
        if(!room.value) throw new Error('공개할 학급을 선택해 주세요.');
        if(startInput.value&&dueInput.value&&new Date(startInput.value).getTime()>=new Date(dueInput.value).getTime()) throw new Error('마감일은 시작일보다 뒤여야 합니다.');
        if(!runKey) runKey=(typeof crypto!=='undefined'&&crypto.randomUUID)?crypto.randomUUID():('course-'+Date.now()+'-'+Math.random().toString(36).slice(2));
        const publishBody={id:plan.id,class_id:room.value,run_key:runKey};
        if(startInput.value) publishBody.starts_at=localDate(startInput.value);
        if(dueInput.value) publishBody.due_at=localDate(dueInput.value);
        const result=await api('course-publish',publishBody);
        runKey=null;
        resultBox.replaceChildren();
        const offering=result.offering||{};
        resultBox.append(el('p','공개 상태: '+(courseStatusLabels[offering.status||result.status]||statusText(offering.status||result.status))));
        list(offering.errors).forEach(error=>resultBox.append(el('p','자료 준비 실패: '+(error.error||'알 수 없는 오류'),{className:'error'})));
        resultBox.append(button('학급 공개 현황 보기',()=>openCourseTab('offerings'),true));
        notice((offering.status||result.status)==='published'?'수업을 학급에 공개했습니다.':'일부 자료를 준비하지 못했습니다. 오류를 확인해 주세요.',(offering.status||result.status)!=='published');
      },true));
    }

    async function courseEditor(parent,plan) {
      let detail=await api(query('lesson-template-detail',{id:plan.id}));
      const materials=await api(query('lesson-template-materials',{id:plan.id}));
      const curriculum=await api('curriculum').catch(()=>({standards:[]}));
      const problems=list(materials.problems),activities=list(materials.activities),standards=list(curriculum.standards),quests=list(materials.quests);
      let units=JSON.parse(JSON.stringify(list(detail.units)));
      let dirty=false;

      const panel=card(parent,'수업 설계 — '+(detail.title||plan.title));
      panel.append(el('p',materials.notice||'내 자료와 이 수업을 함께 편집하는 교사의 자료만 연결할 수 있습니다.',{className:'muted'}));
      const titleInput=field(panel,'수업 이름','course_edit_title_'+plan.id,detail.title||'');
      const overviewInput=field(panel,'수업 개요','course_edit_overview_'+plan.id,detail.overview||'','textarea');
      titleInput.oninput=()=>{dirty=true;};
      overviewInput.oninput=()=>{dirty=true;};

      const unitsBox=el('div'); panel.append(unitsBox);
      const stateLine=el('p','',{className:'muted'}); panel.append(stateLine);

      function problemOptions(select,selected,allowNew) {
        if(allowNew)option(select,'','새 성찰 문제 만들기');
        else option(select,'','문제 선택');
        problems.forEach(problem=>option(select,problem.id,problem.title+(problem.owner_material?' · 소유자 공유':' · 내 자료')));
        if(selected)select.value=selected;
      }
      function activityOptions(select,selected) {
        option(select,'','활동 선택');
        activities.forEach(activity=>option(select,activity.id,activity.title+(activity.owner_material?' · 소유자 공유':' · 내 자료')));
        if(selected)select.value=selected;
      }
      function standardOptions(select,selected) {
        option(select,'','교육과정 기준 선택');
        standards.forEach(standard=>option(select,standard.id,standard.code+' · '+(standard.body||'').slice(0,80)));
        if(selected)select.value=selected;
      }
      function itemSummary(item) {
        if(item.kind==='assignment')return (item.label?item.label+' · ':'과제 · ')+((problems.find(problem=>problem.id===item.problem_id)||{}).title||item.problem_id);
        if(item.kind==='inquiry')return (item.label?item.label+' · ':'탐구 활동 · ')+((activities.find(activity=>activity.id===item.activity_id)||{}).title||item.activity_id);
        if(item.kind==='game')return (item.label?item.label+' · ':'게임 · ')+item.game_id+(item.reflection_problem_id?' · 성찰 문제 '+item.reflection_problem_id:'');
        if(item.kind==='quest')return (item.label?item.label+' · ':'퀘스트 · ')+(item.title||(quests.find(quest=>quest.id===item.material_id)||{}).title||item.material_id);
        return (item.label?item.label+' · ':'교육과정 자료 · ')+((standards.find(standard=>standard.id===item.standard_id)||{}).code||item.standard_id);
      }
      function addItemBuilder(sessionCard,session) {
        const builder=card(sessionCard,'자료 연결');
        const kind=field(builder,'자료 종류','course_kind','assignment','select');
        option(kind,'assignment','과제 (문제를 학급에 배포)');
        option(kind,'inquiry','탐구 활동 (학급에 복제)');
        option(kind,'game','게임 (선택한 성찰 문제 포함)');
        option(kind,'quest','퀘스트 (학급에 내기)');
        option(kind,'material','교육과정 자료 (기준 연결)');
        const refBox=el('div'); builder.append(refBox);
        let readRef=()=>null;
        let connect=null;
        const drawRef=()=>{
          refBox.replaceChildren(); readRef=()=>null;
          if(connect)connect.disabled=false;
          if(kind.value==='assignment'){
            if(!problems.length){empty(refBox,'사용할 수 있는 문제가 없습니다. 문제은행에서 먼저 문제를 만들어 주세요.');return;}
            const select=field(refBox,'배포할 문제','course_problem','','select'); problemOptions(select,'',false);
            readRef=()=>select.value?{kind:'assignment',problem_id:select.value}:null;
          }else if(kind.value==='inquiry'){
            if(!activities.length){empty(refBox,'사용할 수 있는 탐구 활동이 없습니다. 함께 탐구실에서 먼저 활동을 만들어 주세요.');return;}
            const select=field(refBox,'탐구 활동','course_activity','','select'); activityOptions(select,'');
            readRef=()=>select.value?{kind:'inquiry',activity_id:select.value}:null;
          }else if(kind.value==='game'){
            const game=field(refBox,'게임','course_game_id','','select');
            option(game,'','게임을 선택하세요');
            COURSE_GAME_OPTIONS.forEach(([id,label])=>option(game,id,label));
            const knownGames=new Set(COURSE_GAME_OPTIONS.map(([id])=>id));
            units.forEach(unit=>list(unit.sessions).forEach(session=>list(session.items).forEach(existing=>{
              if(existing.kind==='game'&&existing.game_id&&!knownGames.has(existing.game_id)){knownGames.add(existing.game_id);option(game,existing.game_id,existing.game_id);}
            })));
            const reflection=field(refBox,'성찰 문제 (선택)','course_reflection','','select'); problemOptions(reflection,'',true);
            readRef=()=>{
              if(!game.value.trim())return null;
              const item={kind:'game',game_id:game.value.trim()};
              if(reflection.value)item.reflection_problem_id=reflection.value;
              return item;
            };
          }else if(kind.value==='quest'){
            const select=field(refBox,'연결할 퀘스트','course_quest','','select');
            if(!quests.length){
              option(select,'','먼저 과제 화면의 퀘스트 탭에서 퀘스트를 만들어 주세요');
              if(connect)connect.disabled=true;
              return;
            }
            option(select,'','퀘스트 선택');
            quests.forEach(quest=>option(select,quest.id,quest.title+' · '+(quest.subject||'교과 없음')+' · 카드 '+quest.nodes_count+'장'));
            readRef=()=>select.value?{kind:'quest',material_id:select.value}:null;
          }else{
            if(!standards.length){empty(refBox,'가져온 교육과정 기준이 없습니다. 교육과정 자료에서 먼저 기준을 가져와 주세요.');return;}
            const select=field(refBox,'교육과정 기준','course_standard','','select'); standardOptions(select,'');
            readRef=()=>select.value?{kind:'material',standard_id:select.value}:null;
          }
        };
        kind.onchange=drawRef; drawRef();
        connect=button('이 자료 연결',()=>{
          const item=readRef();
          if(!item) throw new Error('연결할 자료를 선택해 주세요.');
          const signature=item.kind+'|'+(item.problem_id||item.activity_id||item.game_id||item.material_id||item.standard_id||'');
          const duplicate=session.items.some(existing=>{
            const existingSignature=existing.kind+'|'+(existing.problem_id||existing.activity_id||existing.game_id||existing.material_id||existing.standard_id||'');
            return existingSignature===signature;
          });
          if(duplicate) throw new Error('같은 자료를 이 차시에 이미 연결했습니다.');
          session.items.push(item); dirty=true; renderUnits();
        },true);
        builder.append(connect);
        connect.disabled=kind.value==='quest'&&!quests.length;
      }

      function renderUnits() {
        unitsBox.replaceChildren();
        if(!units.length){empty(unitsBox,'아직 단원이 없습니다. 아래에서 단원을 추가해 주세요.');}
        units.forEach((unit,unitIndex)=>{
          const unitCard=card(unitsBox,'단원 '+(unitIndex+1));
          const unitTitle=field(unitCard,'단원 이름','course_unit_title_'+unit.id,unit.title||'');
          unitTitle.oninput=()=>{unit.title=unitTitle.value;dirty=true;};
          const unitTools=el('div',null,{className:'toolbar'});
          unitTools.append(
            button('위로',()=>{if(unitIndex>0){units.splice(unitIndex-1,0,units.splice(unitIndex,1)[0]);dirty=true;renderUnits();}},true),
            button('아래로',()=>{if(unitIndex<units.length-1){units.splice(unitIndex+1,0,units.splice(unitIndex,1)[0]);dirty=true;renderUnits();}},true),
            button('단원 삭제',async()=>{if(!await appConfirm('이 단원과 차시 구성을 삭제할까요? 저장 전에는 서버에 반영되지 않습니다.',{okLabel:'삭제',danger:true}))return;units.splice(unitIndex,1);dirty=true;renderUnits();},true)
          );
          unitCard.append(unitTools);
          const sessionsBox=el('div'); unitCard.append(sessionsBox);
          if(!unit.sessions?.length)empty(sessionsBox,'이 단원에는 아직 차시가 없습니다.');
          (unit.sessions||[]).forEach((session,sessionIndex)=>{
            const sessionCard=card(sessionsBox,'차시 '+(sessionIndex+1));
            const sessionTitle=field(sessionCard,'차시 이름','course_session_title_'+session.id,session.title||'');
            const sessionGoal=field(sessionCard,'차시 목표 (선택)','course_session_goal_'+session.id,session.goal||'','textarea');
            sessionTitle.oninput=()=>{session.title=sessionTitle.value;dirty=true;};
            sessionGoal.oninput=()=>{session.goal=sessionGoal.value;dirty=true;};
            const tools=el('div',null,{className:'toolbar'});
            tools.append(
              button('위로',()=>{if(sessionIndex>0){unit.sessions.splice(sessionIndex-1,0,unit.sessions.splice(sessionIndex,1)[0]);dirty=true;renderUnits();}},true),
              button('아래로',()=>{if(sessionIndex<unit.sessions.length-1){unit.sessions.splice(sessionIndex+1,0,unit.sessions.splice(sessionIndex,1)[0]);dirty=true;renderUnits();}},true),
              button('차시 삭제',async()=>{if(!await appConfirm('이 차시를 삭제할까요?',{okLabel:'삭제',danger:true}))return;unit.sessions.splice(sessionIndex,1);dirty=true;renderUnits();},true)
            );
            sessionCard.append(tools);
            const itemsBox=card(sessionCard,'연결된 자료');
            if(!session.items?.length)empty(itemsBox,'아직 연결한 자료가 없습니다.');
            (session.items||[]).forEach((item,itemIndex)=>{
              const itemRow=el('div',null,{className:'toolbar'});
              itemRow.append(el('p',itemSummary(item)));
              itemRow.append(button('삭제',()=>{session.items.splice(itemIndex,1);dirty=true;renderUnits();},true));
              itemsBox.append(itemRow);
            });
            addItemBuilder(sessionCard,session);
          });
          const newSessionTitle=field(unitCard,'새 차시 이름','course_new_session_'+unit.id,'');
          unitCard.append(button('차시 추가',()=>{
            unit.sessions=unit.sessions||[];
            unit.sessions.push({id:'',title:newSessionTitle.value.trim()||'새 차시',items:[]});
            dirty=true;renderUnits();
          }));
        });
        const newUnitTitle=field(unitsBox,'새 단원 이름','course_new_unit','');
        unitsBox.append(button('단원 추가',()=>{
          units.push({id:'',title:newUnitTitle.value.trim()||'새 단원',sessions:[]});
          dirty=true;renderUnits();
        }));
        stateLine.textContent=dirty?'저장하지 않은 변경이 있습니다.':'저장된 상태입니다.';
      }

      panel.append(button('수업 설계 저장',async()=>{
        const saved=await api('lesson-template-save',{
          id:plan.id,expected_revision:detail.revision,
          title:titleInput.value.trim(),overview:overviewInput.value,units
        });
        detail=saved.template||detail;
        units=JSON.parse(JSON.stringify(list(detail.units)));
        dirty=false;renderUnits();
        notice('수업 설계를 저장했습니다. 학급에 공개하면 학생 화면에 반영됩니다.');
      }));
      renderUnits();
      panel.scrollIntoView({behavior:'smooth',block:'start'});
    }
  };

  renderStage3TeacherTools=function(parent,assignmentId,studentId) {
    const wrap=card(parent,'학생 맞춤 지원·피드백'),vf=card(wrap,'음성 피드백·텍스트 대안'),text=field(vf,'텍스트 대안 (필수, 2000자 이내)','vf_text','','textarea'); text.maxLength=2000;
    helpNote(vf,'음성 피드백을 직접 녹음하거나 오디오 파일(WebM·MP3·WAV·OGG, 8MB 이내)을 첨부할 수 있습니다.','음성을 듣지 못하는 학생을 위해 텍스트 대안은 필수입니다. 학생은 채점 결과가 확정·공개된 뒤 확인할 수 있습니다.');
    const audioPlayer=el('audio',null,{controls:true}); audioPlayer.hidden=true;
    const fileInput=el('input',null,{type:'file',accept:'audio/webm,audio/ogg,audio/wav,audio/mp3,audio/mpeg,audio/mp4,audio/x-m4a'});
    let selectedAudio=null;
    fileInput.onchange=()=>{
      const file=fileInput.files?.[0];
      if(!file) return;
      if(file.size>8*1024*1024){ notice('오디오 파일 크기는 8MB 이하여야 합니다.'); fileInput.value=''; return; }
      selectedAudio=file;
      try{ if(typeof URL!=='undefined'&&URL.createObjectURL){ audioPlayer.src=URL.createObjectURL(file); audioPlayer.hidden=false; } }catch(_){}
    };
    const recordBtn=button('🎤 음성 녹음 시작',null,true);
    let mediaRecorder=null,recordedChunks=[];
    if(typeof navigator!=='undefined'&&navigator.mediaDevices&&typeof MediaRecorder!=='undefined'){
      recordBtn.onclick=async()=>{
        if(!mediaRecorder||mediaRecorder.state==='inactive'){
          try{
            const stream=await navigator.mediaDevices.getUserMedia({audio:true});
            recordedChunks=[];
            mediaRecorder=new MediaRecorder(stream);
            mediaRecorder.ondataavailable=e=>{if(e.data&&e.data.size>0)recordedChunks.push(e.data);};
            mediaRecorder.onstop=()=>{
              const blob=new Blob(recordedChunks,{type:'audio/webm'});
              selectedAudio={blob,name:'voice_feedback.webm',type:'audio/webm'};
              try{ if(typeof URL!=='undefined'&&URL.createObjectURL){ audioPlayer.src=URL.createObjectURL(blob); audioPlayer.hidden=false; } }catch(_){}
              recordBtn.textContent='🎤 음성 다시 녹음';
              stream.getTracks().forEach(t=>t.stop());
            };
            mediaRecorder.start();
            recordBtn.textContent='⏹️ 녹음 정지';
          }catch(err){ notice('마이크 접근이 거부되었거나 지원되지 않습니다.'); }
        }else if(mediaRecorder.state==='recording'){
          mediaRecorder.stop();
        }
      };
    }else{
      recordBtn.disabled=true;
      recordBtn.title='현재 환경에서는 브라우저 마이크 직접 녹음이 지원되지 않습니다. 오디오 파일을 선택해 주세요.';
    }
    const audioControls=el('div');
    audioControls.append(recordBtn,fileInput,audioPlayer);
    vf.append(audioControls);
    vf.append(button('현재 피드백 불러오기',async () => {
      const result=await api(query('voice-feedback',{assignment_id:assignmentId,student_id:studentId}));
      text.value=result.text_alternative||'';
      if(result.media_id){
        audioPlayer.src='/api/essay/media-download?id='+encodeURIComponent(result.media_id);
        audioPlayer.hidden=false;
      }
      notice(result.has_feedback?'저장된 피드백을 불러왔습니다.':'저장된 피드백이 없습니다.');
    },true),button('피드백 저장 (텍스트 대안 포함)',async () => {
      if(!text.value.trim()) throw new Error('대체 텍스트를 입력해 주세요.');
      const payload={assignment_id:assignmentId,student_id:studentId,text_alternative:text.value.trim()};
      if(selectedAudio){
        const blob=selectedAudio.blob||selectedAudio;
        if(typeof FileReader!=='undefined'){
          const b64=await new Promise((res,rej)=>{
            const reader=new FileReader();
            reader.onload=()=>res(String(reader.result).split(',')[1]);
            reader.onerror=()=>rej(new Error('오디오 데이터를 읽지 못했습니다.'));
            reader.readAsDataURL(blob);
          });
          payload.audio_base64=b64;
          payload.audio_name=selectedAudio.name||'voice_feedback.webm';
          payload.audio_mime=selectedAudio.type||'audio/webm';
        }
      }
      await api('voice-feedback-save',payload);
      notice('피드백을 저장했습니다. 학생에게는 채점 결과 공개 후 표시됩니다.');
    },true));
    const profile=card(wrap,'학생 지원 프로필'),mode=field(profile,'선호 응답 방식','sp_mode','','select');
    [['text','글'],['drawing','그림'],['mixed','글·그림'],['voice_alternative','음성 보조 대안']].forEach(([v,label]) => option(mode,v,label));
    const tts=field(profile,'음성 읽어주기(TTS) 허용','sp_tts','','checkbox'),dictionary=field(profile,'도움말 사전 허용 기록','sp_dict','','checkbox');
    empty(profile,'기기 음성 읽기는 브라우저·운영체제 설정을 따릅니다. 지원 프로필은 학생의 응답 방식만 저장하며 과제 제출 마감일은 바꾸지 않습니다.');
    const assignmentClass=assignments.find(a => a.id===assignmentId)?.class_id||classId; let saved=null;
    const save=button('지원 프로필 저장',async () => {
      if(!saved) throw new Error('현재 지원 프로필을 먼저 불러와 주세요.');
      await api('support-profile-save',{class_id:assignmentClass,student_id:studentId,preferred_response_mode:mode.value,tts_enabled:tts.checked,dictionary_enabled:dictionary.checked,
        extended_due_at:saved.extended_due_at ?? null,approved_hint_id:saved.approved_hint_id||''}); notice('학생 맞춤 지원 프로필을 저장했습니다.');
    },true); save.disabled=true;
    const load=async () => {
      saved=await api(query('support-profile',{class_id:assignmentClass,student_id:studentId})); mode.value=saved.preferred_response_mode||'text'; tts.checked=saved.tts_enabled===true; dictionary.checked=saved.dictionary_enabled===true; save.disabled=false;
    };
    profile.append(button('현재 지원 프로필 불러오기',load,true),save);
    const extension=card(wrap,'이 과제의 개별 마감 연장'),extDue=field(extension,'이 과제·이 학생의 연장 마감일시','ext_exception_due','','datetime-local');
    empty(extension,'연장 마감일은 이 과제(assignment)와 이 학생에게만 적용됩니다. 같은 학생의 다른 과제 마감일은 바뀌지 않으며, 재제출 허용 여부는 그대로 유지됩니다.');
    extension.append(button('이 과제의 마감 연장 저장',async () => {
      if(!extDue.value) throw new Error('연장 마감일시를 입력해 주세요.');
      await api('exception',{assignment_id:assignmentId,student_id:studentId,due_at:localDate(extDue.value)});
      notice('이 과제의 개별 마감 연장을 저장했습니다.');
    },true));
    return load().catch(error => { empty(profile,error.message); });
  };
  // Student answer screen only. A class without peer-sharing consent answers 403 PEER_CONSENT_REQUIRED:
  // that is a teacher setting, so the student sees a plain "not used here" line instead of the raw error.
  const peerQuiet=error => error && (error.code==='PEER_CONSENT_REQUIRED' || error.status===403);
  const peerSection=(box,title,quiet,draw) => section(box,title,async target => {
    try { await draw(target); }
    catch (error) { if(!peerQuiet(error)) throw error; empty(target,quiet); }
  });
  renderPeerReviewCard=async function(parent,assignmentId) {
    const box=card(parent,'동료 피드백');
    await peerSection(box,'내가 작성할 도움말','이 과제에서는 친구 글에 도움말을 쓰지 않아요.',async target => {
      const task=await api(query('peer-review-task',{assignment_id:assignmentId}));
      if(!task.has_task) { empty(target,task.message||'배정된 동료 피드백이 없습니다.'); return; }
      target.append(el('p','내 별칭: '+task.reviewer_alias));
      if(!task.target_has_submitted) { empty(target,'동료가 답안을 제출한 뒤 도움말을 쓸 수 있습니다.'); return; }
      target.append(el('p',task.target_answer_body||''));
      const praise=field(target,'좋았던 점','praise',task.existing_review?.praise_text||'','textarea'),feedback=field(target,'궁금하거나 보완할 점','feedback',task.existing_review?.feedback_text||'','textarea'); praise.maxLength=feedback.maxLength=1000;
      target.append(button('선생님께 검토 요청하기',async () => {
        if(!feedback.value.trim()) throw new Error('도움말을 입력해 주세요.');
        await api('peer-review-submit',{pair_id:task.pair_id,praise_text:praise.value.trim(),feedback_text:feedback.value.trim()}); notice('검토를 요청했습니다. 선생님 승인 후 친구에게 공개됩니다.');
      }));
    });
    await peerSection(box,'친구에게 받은 도움말','이 과제에서는 친구 도움말을 주고받지 않아요.',async target => {
      const reviews=await api(query('peer-reviews-received',{assignment_id:assignmentId})); if(!reviews.length) empty(target,'아직 받은 도움말이 없어요.');
      reviews.forEach(review => {
        const row=card(target,review.reviewer_alias||'동료'); if(review.is_exemplary) row.append(el('p','선생님 추천 도움말'));
        add(row,el('p',review.praise_text||''),el('p',review.feedback_text),button('부적절한 말 신고하기',async () => {
          const reason=await appPrompt('신고 사유 (500자 이내)',{okLabel:'신고하기'}); if(!reason?.trim()) return;
          await api('peer-review-report',{review_id:review.id,reason:reason.trim()}); row.remove(); notice('신고가 접수되어 도움말이 숨겨졌습니다.');
        },true));
      });
    });
  };
  renderTeacherPeerReviewsPanel=async function(parent,assignmentId) {
    const box=card(parent,'동료 피드백 관리·검토'),rows=el('div'); box.append(rows);
    empty(box,'짝 배정과 공유에는 학생별 동료 공유 허용 기록이 필요합니다. 재배정하면 기존 짝이 교체되어 이전 도움말을 더 이상 조회하지 못할 수 있습니다.');
    const draw=async () => {
      rows.replaceChildren();
      try {
        const reviews=await api(query('peer-reviews-teacher',{assignment_id:assignmentId})); if(!reviews.length) empty(rows,'제출된 동료 피드백이 없습니다.');
        for(const review of reviews) {
          const row=card(rows,review.reviewer_name+' → '+review.reviewee_name);
          add(row,el('p',stateLabels[review.status]||statusText(review.status)),el('p',review.praise_text||''),el('p',review.feedback_text),el('p',review.report_reason||''));
          const moderate=async (action,extra={}) => { await api('peer-review-moderate',{review_id:review.id,action,...extra}); await draw(); };
          add(row,button('승인 (학생에게 공개)',()=>moderate('approve'), true),button('반려 (수정 요구)',async()=>{ const comment=await appPrompt('지도 메모 (500자 이내)',{okLabel:'반려하기',danger:true}); if(comment!==null) return moderate('reject',{teacher_comment:comment}); },true),
            button(review.is_exemplary?'모범 해제':'모범 지정',()=>moderate(review.is_exemplary?'unmark_exemplary':'mark_exemplary'),true));
        }
      } catch(error) { empty(rows,error.message); }
    };
    box.append(button('동료 피드백 짝 자동 배정하기',async () => {
      if(!await appConfirm('기존 짝을 교체하고 허용 기록이 확인된 학생에게 익명 짝을 배정할까요? 이전 도움말이 표시되지 않을 수 있습니다.',{okLabel:'배정하기'})) return;
      const result=await api('peer-pairs-assign',{assignment_id:assignmentId}); notice(result.pairs_count+'개의 짝 배정을 확인했습니다.'); await draw();
    },true)); await draw();
  };
  studentPortfolioView=async function(parent) {
    await beforeNavigate(); beforeNavigate=async()=>{}; cleanup(); parent.replaceChildren();
    const box=card(parent,'성장 기록을 확인할 학급'),rooms=await api('memberships'),select=field(box,'학급','cloudPortfolioClass','','select'); rooms.forEach(room=>option(select,room.id,room.name));
    const output=el('div'); parent.append(output);
    const draw=async () => {
      output.replaceChildren(); if(!select.value) { empty(output,'활성 소속 학급이 없습니다.'); return; }
      const result=await api(query('portfolio',{class_id:select.value})),report=card(output,result.student_name+'의 배움 성장 기록');
      list(result.version_trajectories).forEach(item=> {
        const row=card(report,item.assignment_title+' · 버전 '+item.version);
        add(row,el('p',item.excerpt),el('p',item.evaluation?.status==='published'?'공개된 평가':'공개된 평가 없음')); if(item.evaluation?.feedback) row.append(el('p',item.evaluation.feedback));
      });
      list(result.public_observations).forEach(item=>add(report,el('p',item.content),el('p',when(item.observed_at))));
      if(!list(result.version_trajectories).length) empty(report,'표시할 답안 이력이 없습니다.');
    };
    select.onchange=()=>draw().catch(showError); box.append(button('성장 기록 조회',draw,true),button('과제 목록',()=>render(),true)); await draw();
  };
  const originalStudentHome=studentHome;
  studentHome=function(parent) {
    originalStudentHome(parent);
    return section(parent,'학급 AI 사용 약속',async box=> {
      const rooms=await studentHomeRooms(),select=field(box,'약속을 확인할 학급','cloudStudentPromiseClass','','select');
      rooms.forEach(room=>option(select,room.id,room.name)); const output=el('div'); box.append(output);
      const draw=async()=> {
        output.replaceChildren(); if(!select.value) { empty(output,'활성 소속 학급이 없습니다.'); return; }
        const id=select.value,promise=await api(query('ai-promise',{class_id:id}));
        if(select.value!==id) return;
        list(promise.rules).forEach(rule=>output.append(el('p',rule)));
        if(promise.acknowledged) empty(output,'약속 확인 기록이 있습니다. 약속이 바뀐 경우에는 내용을 다시 읽어 주세요.');
        output.append(button('약속을 읽고 확인 기록 남기기',async()=> {
          await api('ai-promise-ack',{class_id:id}); notice('학급 약속 확인을 기록했습니다.');
        },true));
      };
      select.onchange=()=>draw().catch(showError); await draw();
    });
  };
  renderSupportProfileBanner=function(parent,profile) {
    if(!profile?.tts_enabled && !profile?.dictionary_enabled) return;
    const box=card(parent,'내 맞춤 학습 지원');
    if(profile.dictionary_enabled) empty(box,'도움말 사전 사용 허용이 기록되어 있습니다. 별도 사전 검색 도구는 제공하지 않습니다.');
    if(profile.tts_enabled) {
      empty(box,'음성 읽기는 기기·브라우저의 음성 설정과 지원 여부를 따릅니다.');
      if('speechSynthesis' in window) box.append(button('문제 소리 내어 읽기',()=> {
        if(!answerBody) throw new Error('문제를 다시 열어 주세요.');
        window.speechSynthesis.cancel(); const utter=new SpeechSynthesisUtterance(answerBody); utter.lang='ko-KR'; window.speechSynthesis.speak(utter);
      },true));
    }
  };
  renderVoiceFeedbackDisplay=function(parent,feedback) {
    if(!feedback?.has_feedback) return;
    const box=card(parent,'선생님 피드백·텍스트 대안');
    if(feedback.media_id) box.append(el('audio',null,{controls:true,src:'/api/essay/media-download?id='+encodeURIComponent(feedback.media_id)}));
    if(feedback.text_alternative) box.append(el('p',feedback.text_alternative));
  };
  renderOcrPhotoComponent=function(parent,assignmentId,onMediaAttached) {
    const box=card(parent,'학습지 사진 첨부·문자 인식');
    empty(box,'사진은 온라인 서버의 비공개 저장소로 전송됩니다. 문자 인식은 서버의 글자 인식 기능이 준비된 경우에만 가능합니다. 인식 초안은 직접 확인해 답안에 넣어 주세요.');
    const consent=field(box,'학교의 사진 처리 안내를 확인했습니다.','cloudPhotoConsent','','checkbox');
    const file=field(box,'PNG·JPEG·WebP 사진 (10MB 이내)','cloudPhoto','','file'); file.accept='image/png,image/jpeg,image/webp';
    const state=el('p','문자 인식 엔진 상태를 확인 중입니다.'); box.append(state);
    const transcript=field(box,'인식 초안 (확인·편집 후 사용)','cloudOcrDraft','','textarea');
    let mediaId=null,available=false;
    const read=button('사진 글자 읽기 (온라인 서버)',async()=> {
      if(!mediaId||!available||!consent.checked) throw new Error('사진 등록과 처리 안내 확인이 필요합니다.');
      const result=await api('ocr-recognize',{assignment_id:assignmentId,media_id:mediaId}); transcript.value=result.raw_transcript||'';
      notice('문자 인식 초안을 확인하고 필요한 부분을 직접 고쳐 주세요.');
    },true); read.disabled=true;
    box.append(button('사진 자료로 등록하기',async()=> {
      const selected=file.files?.[0];
      if(!consent.checked) throw new Error('학교의 사진 처리 안내를 먼저 확인해 주세요.');
      if(!selected||!['image/png','image/jpeg','image/webp'].includes(selected.type)||selected.size>10*1024*1024) throw new Error('10MB 이내 PNG·JPEG·WebP 사진을 선택해 주세요.');
      const base64=await new Promise((resolve,reject)=> { const reader=new FileReader(); reader.onload=()=>resolve(String(reader.result).split(',')[1]); reader.onerror=()=>reject(new Error('사진을 읽지 못했습니다.')); reader.readAsDataURL(selected); });
      const result=await api('media-upload',{assignment_id:assignmentId,media_type:'ocr_photo',file_name:selected.name,mime_type:selected.type,base64});
      mediaId=result.media_id; read.disabled=!available;
      if(typeof onMediaAttached==='function') onMediaAttached(mediaId,'ocr_photo'); notice('사진을 등록했습니다. 답안 저장·제출은 별도로 해 주세요.');
    },true),read,button('확인한 초안을 답안 상자에 넣기',()=> {
      const answer=parent.parentElement.querySelector('textarea.answer');
      if(!answer||answer.disabled) throw new Error('편집할 답안 상자를 찾을 수 없습니다.');
      if(!transcript.value.trim()) throw new Error('확인한 초안을 입력해 주세요.');
      answer.value=(answer.value?answer.value+'\n':'')+transcript.value.trim(); answer.dispatchEvent(new Event('input',{bubbles:true}));
    },true));
    file.onchange=()=>{mediaId=null;read.disabled=true;transcript.value='';};
    return api('ocr-available').then(result=> { available=result.available===true; read.disabled=!available||!mediaId; state.textContent=available?'온라인 서버 문자 인식 엔진이 준비되어 있습니다.':'온라인 서버 문자 인식 엔진이 준비되지 않았습니다. 사진 첨부와 글 입력은 가능합니다.'; })
      .catch(error=>{state.textContent='문자 인식 상태를 확인하지 못했습니다: '+error.message;});
  };

  // Keep the full Stage 4 screen. Correct cloud-specific claims and give the
  // actual simulation-only batch action a clear label before it is clicked.
  // The same corrections apply to the retention card, which now renders in
  // 설정 → 계정·데이터·백업 instead of the Stage 4 screen.
  async function correctStage4Text(parent) {
    const replacements=new Map([
      ['교과 성취기준 및 학생 답안에서 근거 문장을 검색하고 출처 위치를 확인합니다.','교육과정·자료·답안의 검색 결과를 표시합니다. 발췌문과 출처를 직접 확인해 주세요.'],
      ['외부 AI 호출 일일 한도(50건) 준수 여부와 실제 유료 호출 및 시뮬레이션 요청을 분리하여 관측하고 학급 일괄 제안을 실행합니다.','선택한 AI 제공자의 일일 요청 수와 AI 사용량을 표시합니다. 가격을 검증할 수 없으면 비용은 미산정으로 표시하고, 일괄 제안은 교사가 확인한 뒤 개별 초안으로 생성합니다.'],
      ['학급 답안 일괄 AI 제안 실행','학급 답안 미리보기 및 AI 제안'],
      ['학급 전체 답안 일괄 AI 제안 실행','학급 답안 미리보기 불러오기'],
      ['개인정보보호 및 학사 기준에 따라 보존 기간을 설정하며, 삭제 시에는 반드시 관리자/동료 교사의 비밀번호 2차 승인이 요구됩니다. 불변 백업은 영구 보존됩니다.','학교에서 확인한 보존 기간과 다른 교사의 2차 승인을 기록합니다. 삭제 실행에는 서버의 별도 잠금 백업 저장소 확인도 필요합니다. 백업의 영구 보존을 보장하지 않습니다.'],
      ['알림: 불변 백업(backups/) 및 과제 스냅샷(essay_snapshots)은 삭제되지 않고 영구 보존됩니다.','삭제 전 백업은 별도 잠금 저장소와 그 보존 정책에 따릅니다. 이 화면은 영구 보존을 보장하지 않습니다.']
    ]);
    for(const node of parent.querySelectorAll('p,h3,button')) if(replacements.has(node.textContent)) node.textContent=replacements.get(node.textContent);
    const days=parent.querySelector('[name="ret_days"]');
    if(days) { days.value=''; days.placeholder='학교에서 확인한 일수'; days.min=1; }
    // Load the real value instead of implying an unconfigured 365-day policy.
    if(classId) {
      try { const policy=await api(query('retention-policy',{class_id:classId})); if(days && policy.retention_days!=null) days.value=String(policy.retention_days); }
      catch(error) { empty(parent,'보존 기간을 확인하지 못했습니다: '+error.message); }
    }
  }
  const originalStage4=stage4View;
  stage4View=async function(parent) {
    await originalStage4(parent);
    await correctStage4Text(parent);
  };
  if(typeof stage4RetentionCard==='function') {
    const originalRetentionCard=stage4RetentionCard;
    stage4RetentionCard=function(parent,currentClassId) {
      const box=el('div');parent.append(box);
      const result=originalRetentionCard(box,currentClassId);
      correctStage4Text(box).catch(showError);
      return result;
    };
  }
  return {operationsView:operations,studentPrivacyView:studentPrivacy,when,localInput,backupLabel,initStudentQrButton,openStudentQr};
})();
