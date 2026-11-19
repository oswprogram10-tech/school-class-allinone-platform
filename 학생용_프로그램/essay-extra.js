'use strict';
const setupPolicyLabels=[['purpose','수집·이용 목적'],['items','처리할 개인정보 항목'],['retention','개인정보 보유 기간'],['contact','열람·정정·삭제 문의 담당자/연락 창구'],['deletion_procedure','삭제 요청·승인·처리 절차'],['backup_retention','백업 보유 기간·별도 보관 절차'],['consent_procedure','학교에 필요한 동의·확인 절차'],['confirmation_note','정책 확인 근거 (학교 안내·담당자 확인 등)']];
// 학교 개인정보 안내는 입력칸(essay-setup.js)과 같은 이름표를 붙여 "이름 / 값" 목록으로 보여 준다.
const policyViewKeys=['purpose','items','retention','contact','deletion_procedure','backup_retention','consent_procedure','notice'];
function policyNoticeList(policy){
  const names=new Map(setupPolicyLabels);names.set('notice','학교 안내');
  const list=el('dl',null,{className:'policy-list'});
  policyViewKeys.forEach(key=>{if(!policy||!policy[key])return;list.append(el('dt',names.get(key)||key),el('dd',policy[key]));});
  return list.children.length?list:null;
}
// Extension screens use text nodes only; AI drafts never publish automatically.
function renderAttachments(parent,attachments,assignmentId,problemId) {
  if(!attachments.length)return;
  const box=el('div',null,{className:'attachments'});box.append(el('h3','참고 자료'));
  attachments.forEach(a=>{
    const url='/api/essay/attachment?id='+encodeURIComponent(a.id)+(assignmentId?'&assignment_id='+encodeURIComponent(assignmentId):'');
    box.append(el('a',a.name,{href:url,target:'_blank',rel:'noopener noreferrer'}));
    if(['image/png','image/jpeg'].includes(a.mime))box.append(el('img',null,{src:url,alt:a.name,loading:'lazy',referrerPolicy:'no-referrer'}));
    if(a.mime==='application/pdf'||['image/png','image/jpeg'].includes(a.mime)){
      const query=new URLSearchParams({attachment_id:a.id,name:a.name||'',mime:a.mime||''});
      if(assignmentId)query.set('assignment_id',assignmentId);
      if(problemId)query.set('problem_id',problemId);
      const open=el('a','활동지 주석 열기',{href:'/학생용_프로그램/worksheet.html?'+query.toString(),target:'_blank',rel:'noopener noreferrer'});
      open.className='attachment-annotation-link';
      box.append(open);
    }
  });parent.append(box);
}
function readAttachmentFile(f) {
  if(f.size>2*1024*1024)throw Error('첨부는 2MB 이내입니다.');
  return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(',')[1]);reader.onerror=()=>reject(Error('파일을 읽지 못했습니다.'));reader.readAsDataURL(f);}).then(base64=>({
    name:f.name,size:f.size,base64,
    mime:f.type||({png:'image/png',jpg:'image/jpeg',jpeg:'image/jpeg',pdf:'application/pdf',txt:'text/plain'}[f.name.split('.').at(-1).toLowerCase()]||'')
  }));
}
// A problem without an id cannot hold attachments yet. Queue the chosen files and
// return a handle; the caller uploads them with attachment-add once the save returns an id.
function pendingAttachmentEditor(parent) {
  const queue=[];
  const file=field(parent,'참고 자료 (PNG/JPEG/PDF/TXT, 파일당 2MB·문제당 5개)','attachment','','file');file.accept='.png,.jpg,.jpeg,.pdf,.txt';file.multiple=true;
  const note=el('p','고른 파일은 문제를 저장할 때 이어서 올라갑니다.',{className:'muted'});
  const listBox=el('div',null,{className:'attachment-pending'});
  parent.append(note,listBox);
  function draw() {
    listBox.replaceChildren();
    queue.forEach(item=>{
      const row=el('div',null,{className:'attachment-pending-row'});
      row.append(el('span',item.name+' · '+Math.max(1,Math.round(item.size/1024))+'KB'),button('빼기',()=>{queue.splice(queue.indexOf(item),1);draw();},true));
      listBox.append(row);
    });
  }
  file.onchange=()=>Promise.resolve().then(async()=>{
    const chosen=Array.from(file.files||[]);
    try{
      for(const f of chosen){
        if(queue.length>=5)throw Error('첨부는 문제당 5개까지입니다.');
        queue.push(await readAttachmentFile(f));
      }
    }finally{file.value='';draw();}
  }).catch(showError);
  return {files:()=>queue.slice()};
}
function attachmentEditor(parent,problem) {
  renderAttachments(parent,problem.attachments||[],undefined,problem.id);
  if(!problem.id)return pendingAttachmentEditor(parent);
  const file=field(parent,'참고 자료 (PNG/JPEG/PDF/TXT, 파일당 2MB·문제당 5개)','attachment','','file');file.accept='.png,.jpg,.jpeg,.pdf,.txt';
  parent.append(button('선택한 자료 첨부',async()=>{
    const f=file.files[0];if(!f)throw Error('파일을 선택해 주세요.');
    const {name,mime,base64}=await readAttachmentFile(f);
    const a=await api('attachment-add',{problem_id:problem.id,name,mime,base64});renderAttachments(parent,[{...a,mime}],undefined,problem.id);file.value='';await refresh();notice('첨부했습니다. 이미 배포된 과제의 첨부는 바꾸지 않습니다. 새 배포에 반영됩니다.');
  },true));
}
async function compareView(parent,assignmentId,studentId) {
  const result=await api('compare?assignment_id='+encodeURIComponent(assignmentId)+(studentId?'&student_id='+encodeURIComponent(studentId):''));
  const box=card(parent,'최초·수정 답안 비교');
  if(!result.versions.length){empty(box,'제출 답안이 없습니다.');return;}
  const first=result.versions[0],last=result.versions.at(-1),columns=el('div',null,{className:'grid compare'});
  [['최초 답안',first],['최근 제출 답안',last]].forEach(([label,v])=>{const c=el('section');add(c,el('h3',label+' · 버전 '+v.version),el('pre',v.body),el('p',v.result?'공개 피드백: '+v.result.feedback:'해당 버전의 공개된 피드백 없음'));columns.append(c);});box.append(columns);
  const diff=el('p',null,{className:'diff'});result.diff.forEach(d=>{if(d.kind==='equal')diff.append(el('span',d.after));else {if(d.before)diff.append(el('del',d.before+' '));if(d.after)diff.append(el('ins',d.after));}});add(box,el('h3','삭제/추가 표시'),diff);
}
async function renderHelpRequestsCard(parent, assignmentId, classId) {
  if (!classId) return;
  const statusLabels = { requested: '도움 요청', acknowledged: '확인함', resolved: '지원 완료' };
  const statusMeta = item => {
    if (item.status === 'acknowledged') return '확인 ' + stamp(item.acknowledged_at) + (item.acknowledged_by ? ' · ' + item.acknowledged_by : '');
    if (item.status === 'resolved') return '지원 완료 ' + stamp(item.resolved_at) + (item.resolved_by ? ' · ' + item.resolved_by : '');
    return '요청 ' + stamp(item.requested_at);
  };
  try {
    const data = await api('help-requests?class_id=' + encodeURIComponent(classId));
    const items = (Array.isArray(data.items) ? data.items : [])
      .filter(item => item.context_type === 'assignment' && item.context_id === assignmentId);
    if (!items.length) return;
    const box = card(parent, '도움 요청');
    box.append(el('p', '이 과제의 도움 요청 상태입니다. 학생이 명시적으로 보낸 요청만 표시하며, 성찰 소감이나 답안 내용은 표시하지 않습니다. 상태 변경은 교사 대시보드의 도움 요청 목록에서 처리합니다.', { className: 'muted' }));
    items.sort((a, b) => (a.status === 'resolved' ? 1 : 0) - (b.status === 'resolved' ? 1 : 0) || String(a.requested_at || '').localeCompare(String(b.requested_at || '')));
    items.forEach(item => {
      const row = el('div', null, { className: 'card roster-row' });
      const head = el('div', null, { className: 'teacher-action-row-head' });
      head.append(
        el('h3', item.student_name || '학생'),
        el('span', statusLabels[item.status] || '도움 요청', { className: 'teacher-help-status is-' + (item.status || 'requested') })
      );
      add(row, head, el('p', statusMeta(item), { className: 'muted' }));
      box.append(row);
    });
    box.append(button('교사 대시보드에서 처리', () => render('dashboard'), true));
  } catch (error) {
    const box = card(parent, '도움 요청');
    box.append(el('p', '도움 요청을 불러오지 못했습니다. 교사 대시보드에서 다시 확인해 주세요.', { className: 'dashboard-warning' }));
  }
}

async function anonymousDisplayPanel(parent, assignmentId, classId) {
  if (!assignmentId || !classId) return;
  const box = card(parent, '익명 답안 비교·큰 화면');
  box.dataset.panel = 'anonymous-compare';
  box.append(el('p', '제출한 답안을 이름·ID·점수·피드백 없이 익명으로 비교하고, 만료되는 읽기 전용 큰 화면 링크를 만듭니다. 답안 내용 자체에 이름이 드러날 수 있으니 큰 화면에 내보내기 전에 확인하세요.', { className: 'muted' }));
  let candidates = [], limits = {}, expiryNotice = '', warnings = [];
  try {
    const data = await api('anonymous-compare?assignment_id=' + encodeURIComponent(assignmentId));
    candidates = Array.isArray(data.candidates) ? data.candidates : [];
    limits = data.limits || {};
    expiryNotice = data.expiry_notice || '';
    warnings = Array.isArray(data.warnings) ? data.warnings : [];
  } catch (error) {
    box.append(el('p', '익명 비교 자료를 불러오지 못했습니다: ' + (error && error.message ? error.message : '다시 시도해 주세요.'), { className: 'dashboard-warning' }));
    return;
  }

  const candidateBox = el('div');
  box.append(candidateBox);
  if (!candidates.length) {
    empty(candidateBox, '아직 제출한 답안이 없습니다. 학생이 제출한 뒤 다시 열어 주세요.');
  } else {
    candidateBox.append(el('h3', '표시할 답안 선택 (교사에게만 학생 이름이 보입니다)'));
    candidates.forEach((candidate, index) => {
      const label = el('label', null, { className: 'anonymous-candidate' });
      const check = el('input', null, { type: 'checkbox' });
      check.name = 'anonymous_student_' + index;
      check.value = candidate.student_id;
      const summary = (candidate.number ? '(' + candidate.number + ') ' : '') + (candidate.name || '학생')
        + ' · ' + (candidate.word_count || 0) + '단어 · 버전 ' + (candidate.version || '—');
      label.append(check, el('span', summary + (candidate.truncated ? ' · 일부만 표시' : '')));
      candidateBox.append(label);
    });
    candidateBox.append(button('제출 답안 모두 선택', () => {
      candidateBox.querySelectorAll('input[type="checkbox"]').forEach(input => { input.checked = true; });
    }, true));
  }

  const title = field(box, '표시 제목 (선택)', 'anonymousTitle', '');
  const minutes = field(box, '공개 시간', 'anonymousMinutes', '', 'select');
  [15, 30, 45, 60, 90, 120].forEach(value => option(minutes, String(value), value + '분'));
  minutes.value = String(limits.default_minutes || 45);

  const warningBox = el('section', null, { className: 'dashboard-warning' });
  warningBox.append(el('h3', '내보내기 전 확인'));
  (warnings.length ? warnings : [
    '답안 본문에 학생 이름·학급·학교·연락처 등 개인정보가 없는지 직접 확인해 주세요.',
    '링크를 아는 사람은 만료 전까지 답안을 볼 수 있습니다.',
    '만료는 삭제가 아닙니다. 수업이 끝나면 세션을 종료해 주세요.'
  ]).forEach(text => warningBox.append(el('p', text)));
  box.append(warningBox);
  const redact = field(box, '가릴 낱말 (쉼표 구분, 선택) 예: 김학생, ○○초등학교', 'anonymousRedactTerms', '');
  box.append(el('p', '가릴 낱말은 저장되는 익명 사본에서만 ○○로 바뀌고 원본 답안은 바뀌지 않습니다.', { className: 'muted' }));

  const displayBox = el('div');
  box.append(displayBox);
  const sessionsBox = card(box, '최근 큰 화면 세션');

  const loadSessions = async () => {
    sessionsBox.replaceChildren();
    if (expiryNotice) sessionsBox.append(el('p', expiryNotice, { className: 'muted' }));
    let items = [];
    try {
      const result = await api('anonymous-displays?assignment_id=' + encodeURIComponent(assignmentId));
      items = Array.isArray(result.items) ? result.items : [];
    } catch (error) {
      empty(sessionsBox, '세션 목록을 불러오지 못했습니다. 잠시 뒤 다시 시도해 주세요.');
      return;
    }
    if (!items.length) {
      empty(sessionsBox, '아직 만든 큰 화면 세션이 없습니다.');
      return;
    }
    const labels = { active: '진행 중', expired: '만료', revoked: '종료' };
    items.forEach(item => {
      const row = el('div', null, { className: 'anonymous-session' });
      row.append(el('p', (item.title || '익명 답안') + ' · ' + (labels[item.status] || statusText(item.status))
        + ' · 답안 ' + (item.card_count || 0) + '개 · 만료 ' + stamp(item.expires_at)));
      if (item.status === 'active') {
        row.append(button('이 큰 화면 세션 종료', async () => {
          if (!await appConfirm('이 큰 화면 링크를 지금 종료할까요? 종료하면 바로 열리지 않습니다.', { okLabel: '종료하기', danger: true })) return;
          await api('anonymous-display-revoke', { id: item.id });
          notice('큰 화면 세션을 종료했습니다.');
          await loadSessions();
        }, true));
      }
      sessionsBox.append(row);
    });
  };

  box.append(button('익명 큰 화면 링크 만들기', async () => {
    const selected = Array.from(candidateBox.querySelectorAll('input[type="checkbox"]'))
      .filter(input => input.checked).map(input => input.value);
    if (!selected.length) throw new Error('표시할 답안을 한 개 이상 선택해 주세요.');
    if (selected.length > (limits.max_cards || 40)) throw new Error('한 번에 40개까지 표시할 수 있습니다.');
    const redactTerms = redact.value.split(',').map(value => value.trim()).filter(Boolean);
    const result = await api('anonymous-display-create', {
      assignment_id: assignmentId, student_ids: selected,
      title: title.value.trim(), expires_minutes: Number(minutes.value),
      redact_terms: redactTerms
    });
    displayBox.replaceChildren();
    const created = el('section', null, { className: 'card anonymous-display-created' });
    created.append(el('h3', '익명 큰 화면이 만들어졌습니다'));
    created.append(el('p', '이 링크는 지금 한 번만 표시됩니다. 만료: ' + stamp(result.expires_at), { className: 'dashboard-warning' }));
    if (result.expiry_notice) created.append(el('p', result.expiry_notice, { className: 'dashboard-warning' }));
    if (result.redacted_count) created.append(el('p', '가린 낱말: ' + result.redacted_count + '곳 (원본 답안은 그대로입니다)', { className: 'muted' }));
    const url = location.origin + '/학생용_프로그램/anonymous-display.html?token=' + encodeURIComponent(result.token);
    const linkRow = el('div', null, { className: 'anonymous-link-row' });
    const link = el('a', '큰 화면 열기', { href: url, target: '_blank', rel: 'noopener noreferrer' });
    link.className = 'anonymous-display-link';
    const copy = el('input', null, { type: 'text', readOnly: true, value: url });
    copy.name = 'anonymousDisplayUrl';
    linkRow.append(link, copy);
    created.append(linkRow);
    created.append(el('p', '답안 ' + (result.card_count || 0) + '개 · ' + (result.notice || ''), { className: 'muted' }));
    const preview = el('div', { className: 'anonymous-preview' });
    (Array.isArray(result.cards) ? result.cards : []).forEach(cardData => {
      const article = el('article');
      article.append(el('h3', cardData.label || '답안'), el('p', cardData.body || ''));
      if (cardData.truncated) article.append(el('p', '표시용으로 일부만 보여 줍니다.', { className: 'muted' }));
      preview.append(article);
    });
    created.append(preview);
    displayBox.append(created);
    notice('익명 큰 화면 링크를 만들었습니다. 링크와 토큰은 이 화면에서만 한 번 표시됩니다.');
    await loadSessions();
  }, true));

  await loadSessions();
}

function videoClock(seconds) {
  const value = Number(seconds);
  if (!Number.isFinite(value) || value < 0) return '—';
  const total = Math.floor(value);
  const h = Math.floor(total / 3600), m = Math.floor((total % 3600) / 60), s = total % 60;
  return (h ? h + ':' : '') + String(m).padStart(h ? 2 : 1, '0') + ':' + String(s).padStart(2, '0');
}

async function videoActivityView(parent) {
  const box = card(parent, '영상 질문 활동');
  box.append(el('p', '선생님이 사용 권한을 확인한 HTTPS 영상 주소에 시간 위치별 질문을 붙입니다. 학생은 질문 위치로 이동해 직접 답하고, 스스로 적은 영상 위치만 저장됩니다. 시청 시간은 이해도로 판정하지 않습니다.', { className: 'muted' }));
  if (!classId) { empty(box, '학급을 선택해 주세요.'); return; }
  const listBox = el('div'); box.append(listBox);
  const editorCard = card(parent, '영상 활동 만들기·편집');
  const resultsCard = card(parent, '학생 답변');
  const title = field(editorCard, '활동 제목', 'videoTitle', '');
  const url = field(editorCard, 'HTTPS 영상 주소', 'videoUrl', '');
  url.inputMode = 'url';
  const rights = field(editorCard, '이 영상의 수업 사용 권한을 확인했습니다.', 'videoRights', '', 'checkbox');
  editorCard.append(el('p', '플랫폼은 영상을 저장·다운로드·삽입하지 않습니다. 주소는 학생 화면의 새 창에서만 열리며, 학교 필터·저작권·접속 가능 여부는 선생님이 확인해야 합니다.', { className: 'muted' }));
  let editingId = '';
  let promptRows = [];
  const promptBox = el('div', null, { className: 'video-prompt-list' });
  editorCard.append(el('h3', '시간 위치별 질문'), promptBox);
  const drawPrompts = () => {
    promptBox.replaceChildren();
    promptRows.forEach((row, index) => {
      const line = el('div', null, { className: 'video-prompt-row' });
      const when = el('input', null, { type: 'number', min: '0', max: '86400', step: '1', value: String(row.position || '') });
      when.setAttribute('aria-label', (index + 1) + '번째 질문 위치(초)');
      when.oninput = () => { row.position = when.value; };
      const text = el('textarea', null, { value: row.prompt || '', rows: '2' });
      text.setAttribute('aria-label', (index + 1) + '번째 질문');
      text.value = row.prompt || '';
      text.oninput = () => { row.prompt = text.value; };
      line.append(el('span', String(index + 1) + '.', { className: 'video-prompt-index' }), when, el('span', '초', { className: 'muted' }), text);
      line.append(button('질문 삭제', () => { promptRows.splice(index, 1); drawPrompts(); }, true));
      promptBox.append(line);
    });
    if (!promptRows.length) empty(promptBox, '질문을 한 개 이상 추가해 주세요.');
  };
  editorCard.append(button('질문 추가', () => {
    promptRows.push({ id: undefined, position: promptRows.length ? Number(promptRows.at(-1).position || 0) + 30 : 0, prompt: '' });
    drawPrompts();
  }, true));
  const save = async () => {
    if (!promptRows.length) throw new Error('질문을 한 개 이상 추가해 주세요.');
    const prompts = promptRows.map(row => {
      if (String(row.prompt || '').trim() === '') throw new Error('빈 질문이 있습니다. 질문 내용을 입력해 주세요.');
      if (row.position === '' || Number.isNaN(Number(row.position))) throw new Error('질문 위치를 초 단위로 입력해 주세요.');
      return { ...(row.id ? { id: row.id } : {}), position_seconds: Number(row.position), prompt: String(row.prompt).trim() };
    });
    const payload = { class_id: classId, title: title.value.trim(), video_url: url.value.trim(), rights_confirmed: rights.checked, prompts };
    if (editingId) payload.id = editingId;
    const result = await api('video-activity-save', payload);
    notice('영상 활동을 저장했습니다. 질문을 수정하면 이전 질문 버전 답변은 이력으로 보존됩니다.');
    await loadList();
    await openDetail(result.activity.id);
  };
  editorCard.append(button('영상 활동 저장', save, true));
  const cancel = button('새 활동 작성으로 초기화', () => {
    editingId = ''; title.value = ''; url.value = ''; rights.checked = false; promptRows = [{ position: 0, prompt: '' }]; drawPrompts();
  }, true);
  editorCard.append(cancel);

  const loadList = async () => {
    listBox.replaceChildren(el('p', '영상 활동을 불러오는 중입니다.', { className: 'muted' }));
    let activities = [];
    try { activities = (await api('video-activities')).activities || []; }
    catch (error) { listBox.replaceChildren(el('p', '영상 활동을 불러오지 못했습니다: ' + (error.message || '다시 시도해 주세요.'), { className: 'dashboard-warning' })); return; }
    listBox.replaceChildren();
    if (!activities.length) { empty(listBox, '이 학급에 만든 영상 활동이 없습니다.'); return; }
    const table = el('table'), head = el('tr');
    ['활동', '질문', '질문 버전', '답변', '영상'].forEach(label => head.append(el('th', label)));
    const thead = el('thead'); thead.append(head); table.append(thead);
    const body = el('tbody');
    activities.forEach(item => {
      const tr = el('tr');
      tr.append(el('td', item.title || '영상 활동'));
      tr.append(el('td', String(item.prompt_count || 0) + '개'));
      tr.append(el('td', 'v' + (item.prompt_version || 1)));
      tr.append(el('td', String(item.response_count || 0) + '건'));
      const linkCell = el('td');
      if (item.video_url) linkCell.append(el('a', '영상 열기', { href: item.video_url, target: '_blank', rel: 'noopener noreferrer' }));
      tr.append(linkCell);
      const actions = el('td');
      actions.append(button('답변 보기', () => openDetail(item.id), true));
      actions.append(button('편집', () => {
        editingId = item.id; title.value = item.title || ''; url.value = item.video_url || ''; rights.checked = true;
        promptRows = []; drawPrompts();
        api('video-activity-detail?id=' + encodeURIComponent(item.id)).then(detail => {
          title.value = detail.activity.title || '';
          url.value = detail.activity.video_url || '';
          promptRows = (detail.prompts || []).map(prompt => ({ id: prompt.id, position: prompt.position_seconds, prompt: prompt.prompt }));
          drawPrompts();
          editorCard.scrollIntoView?.({ block: 'start' });
        }).catch(error => notice(error.message || '활동을 불러오지 못했습니다.', true));
      }, true));
      tr.append(actions);
      body.append(tr);
    });
    table.append(body);
    const wrap = el('div', null, { className: 'table-wrap' }); wrap.append(table); listBox.append(wrap);
  };

  const openDetail = async activityId => {
    resultsCard.replaceChildren(el('p', '답변을 불러오는 중입니다.', { className: 'muted' }));
    try {
      const detail = await api('video-activity-detail?id=' + encodeURIComponent(activityId));
      resultsCard.replaceChildren(); resultsCard.append(el('h2', '학생 답변 · ' + (detail.activity.title || '영상 활동')));
      resultsCard.append(el('p', detail.notice || '학생이 직접 적은 답변과 스스로 적은 영상 위치만 표시합니다.', { className: 'muted' }));
      const responses = Array.isArray(detail.responses) ? detail.responses : [];
      if (!responses.length) { empty(resultsCard, '아직 저장된 학생 답변이 없습니다.'); return; }
      const table = el('table'), thead = el('thead'), head = el('tr');
      ['학생', '질문 위치', '질문 버전', '질문', '답변', '학생이 적은 위치', '저장 시각'].forEach(label => head.append(el('th', label)));
      thead.append(head); table.append(thead);
      const body = el('tbody');
      responses.forEach(item => {
        const tr = el('tr');
        tr.append(el('td', (item.number ? item.number + '. ' : '') + (item.student_name || '학생')));
        tr.append(el('td', videoClock(item.position_seconds)));
        tr.append(el('td', 'v' + (item.prompt_version || 1)));
        tr.append(el('td', item.prompt_text || ''));
        tr.append(el('td', item.response || ''));
        tr.append(el('td', item.video_position_seconds === null || item.video_position_seconds === undefined ? '적지 않음' : videoClock(item.video_position_seconds)));
        tr.append(el('td', stamp(item.submitted_at)));
        body.append(tr);
      });
      table.append(body);
      const wrap = el('div', null, { className: 'table-wrap' }); wrap.append(table); resultsCard.append(wrap);
      if (detail.activity.video_url) {
        const link = el('p');
        link.append(el('a', '학생에게 제공된 영상 주소 열기', { href: detail.activity.video_url, target: '_blank', rel: 'noopener noreferrer' }));
        resultsCard.append(link);
      }
    } catch (error) {
      resultsCard.replaceChildren(el('p', '답변을 불러오지 못했습니다: ' + (error.message || '다시 시도해 주세요.'), { className: 'dashboard-warning' }));
    }
  };

  drawPrompts();
  await loadList();
}

async function reportExtras(parent,report) {
  const box=card(parent,'학급 공통 피드백·재제출 설정');
  let commonRequest=null;
  const body=field(box,'공통 피드백 (학생별 기존 의견 뒤에 추가, 비공개 초안)','commonFeedback','','textarea');
  box.append(button('제출한 학생에게 공통 피드백 초안 적용',async()=>{if(!await appConfirm('기존 공개 결과는 새 비공개 초안으로 가려집니다. 학생별 채점 확정·공개를 다시 할까요?',{okLabel:'적용하기',danger:true}))return;if(!commonRequest||commonRequest.body!==body.value)commonRequest={body:body.value,id:crypto.randomUUID()};const r=await api('common-feedback',{assignment_id:report.assignment.id,body:body.value,request_id:commonRequest.id});commonRequest=null;notice(r.applied+'명에게 비공개 채점 초안을 만들었습니다.');},true));
  const due=field(box,'재제출 마감일 (선택)','retakeDue','','datetime-local'),regrade=field(box,'재제출 뒤 새로 채점','regradeAll','','checkbox');regrade.checked=true;
  add(box,button('과제 전체 재제출 허용',async()=>{if(!await appConfirm('배정된 모든 학생의 재제출을 허용할까요?',{okLabel:'허용하기'}))return;await api('retake',{assignment_id:report.assignment.id,allowed:true,regrade:regrade.checked,due_at:localDate(due.value)});await openReport(parent,report.assignment.id);},true),button('과제 전체 재제출 허용 회수',async()=>{await api('retake',{assignment_id:report.assignment.id,allowed:false});await openReport(parent,report.assignment.id);},true));
  if(typeof renderHelpRequestsCard==='function')await renderHelpRequestsCard(parent,report.assignment.id,report.assignment.class_id);
  if(report.assignment.class_id)await anonymousDisplayPanel(parent,report.assignment.id,report.assignment.class_id);
  await aiBox(parent,{kind:'misconceptions',assignment_id:report.assignment.id},'학급 공통 오개념 제안');
  if(typeof renderTeacherPeerReviewsPanel==='function')await renderTeacherPeerReviewsPanel(parent,report.assignment.id);
}
async function gradeExtras(parent,box,report,student,feedback,fields,level) {
  const phrases=await api('library?kind=phrase');
  const phraseCard=foldCard(box,'자주 쓰는 피드백');
  const select=field(phraseCard,'자주 쓰는 피드백','phrase','','select');option(select,'','선택하세요');phrases.forEach(p=>option(select,p.id,p.title));
  phraseCard.append(button('문구를 피드백에 추가',()=>{const p=phrases.find(p=>p.id===select.value);if(!p)return;feedback.value=(feedback.value+'\n'+p.document.body).trim();feedback.oninput();},true));
  const title=field(phraseCard,'문구 이름','phraseTitle');phraseCard.append(button('현재 피드백을 문구로 저장',async()=>{await api('library-save',{kind:'phrase',title:title.value,document:{body:feedback.value}});notice('문구를 저장했습니다.');},true));
  const revisionCard=foldCard(box,'고쳐 쓰기·대리 입력');
  revisionCard.append(button('최초·수정 답안 비교',()=>compareView(parent,report.assignment.id,student.student_id),true));
  if(typeof renderStage2TeacherTools==='function'){
    renderStage2TeacherTools(revisionCard, report.assignment.id, student.student_id, student.name);
  }
  const supportCard=foldCard(box,'맞춤 피드백·지원');
  if(typeof renderStage3TeacherTools==='function'){
    renderStage3TeacherTools(supportCard, report.assignment.id, student.student_id, student.name);
  }
  const apply=async()=>{const r=await api('submissions?assignment_id='+report.assignment.id),s=r.students.find(x=>x.student_id===student.student_id);await gradeView(parent,r,s);};
  const modified=original=>({...original,feedback:feedback.value,level:level.value||null,scores:original.scores.map(s=>{const f=fields[report.problem.rubrics[Number(s.criterion.slice(1))-1]?.id];if(f&&f.value==='')throw Error('모든 평가 항목의 점수를 입력해 주세요.');return {...s,score:f?Number(f.value):s.score};})});
  await aiBox(parent,{kind:'grade',assignment_id:report.assignment.id,student_id:student.student_id},'AI 채점 보조',apply,modified);
  await aiBox(parent,{kind:'recommend',assignment_id:report.assignment.id,student_id:student.student_id},'맞춤 보충 문제 추천');
}
const privacyKindNames={access:'열람',correction:'정정',deletion:'삭제 요청'};
const privacyStatusNames={pending:'접수됨',reviewing:'검토 중',approved:'승인',rejected:'반려',completed:'처리 완료'};
const privacyStatusName=value=>Object.prototype.hasOwnProperty.call(privacyStatusNames,value)?privacyStatusNames[value]:statusText(value);
const aiKindNames={grade:'AI 채점 보조',recommend:'맞춤 보충 문제 추천',misconceptions:'학급 공통 오개념 제안'};
const aiProposalStateNames={ready:'검토 대기',reviewing:'검토 중',accepted:'수락됨',modified:'수정해 적용됨',reviewed:'검토 완료',rejected:'반려됨',failed:'실패'};
const aiProposalState=value=>Object.prototype.hasOwnProperty.call(aiProposalStateNames,value)?aiProposalStateNames[value]:statusText(value);
async function aiBox(parent,payload,title,onApplied,modified) {
  const details=el('details');details.append(el('summary',title+' (교사 검토 필요)'));parent.append(details);
  empty(details,'실제 답안 전송은 학교 정책·서버 활성화·AI 연결 설정 후 가능합니다. AI는 오류가 있을 수 있으며 자동 확정/공개하지 않습니다.');
  const previewBox=el('div'),resultBox=el('div');add(details,previewBox,resultBox);let preview;
  const load=async()=>{
    resultBox.replaceChildren();const proposals=await api('ai-proposals?assignment_id='+payload.assignment_id);
    proposals.filter(p=>p.kind===payload.kind&&(!payload.student_id||p.student_id===payload.student_id)).forEach(p=>{
      const row=card(resultBox,(aiKindNames[p.kind]||'AI 제안')+' · '+aiProposalState(p.state));add(row,el('p','모델 '+p.model+' · '+stamp(p.created_at)),el('p',p.error||''));
      if(p.result){const raw=el('details');raw.append(el('summary','제안 내용 자세히 보기'),el('pre',JSON.stringify(p.result,null,2)));row.append(raw);}
      if(p.state!=='ready')return;
      async function review(action,extra={}){await beforeNavigate();beforeNavigate=async()=>{};await api('ai-review',{id:p.id,action,...extra});if(onApplied&&action!=='reject')await onApplied();else await load();notice('AI 제안을 검토했습니다. 점수 확정·공개는 별도로 해 주세요.');}
      if(payload.kind==='grade'){
        add(row,button('제안 수락·비공개 초안 적용',()=>review('accept'),true),button('현재 입력으로 수정·초안 적용',()=>review('modify',{result:modified(p.result)}),true));
      }else if(payload.kind==='recommend'){
        const choice=field(row,'배포할 추천 문제','recommendedProblem','','select');p.result.recommendations.forEach(r=>option(choice,r.problem,(p.catalog?.[r.problem]||r.problem)+' · '+r.reason));
        row.append(button('선택한 보충 문제 배포 승인',async()=>{if(!await appConfirm('이 학생에게 선택한 보충 문제를 새로 배포할까요?',{okLabel:'배포하기'}))return;await review('accept',{deploy_approved:true,problem_alias:choice.value});},true));
      }else row.append(button('오개념 제안 검토 완료',()=>review('reviewed'),true));
      row.append(button('제안 거부',()=>review('reject'),true));
    });
  };
  add(details,button('전송 내용 미리보기',async()=>{
    preview=await api('ai-preview',payload);const sent=el('details');sent.append(el('summary','실제로 보낼 자료 확인'),el('pre',JSON.stringify(preview.data,null,2)));previewBox.replaceChildren(el('p',preview.warning),sent);
    const approved=field(previewBox,'개인 식별정보와 외부 전송 승인 범위를 확인했습니다.','reviewed','','checkbox');let requestId=crypto.randomUUID();
    previewBox.append(button('확인한 내용으로 AI 제안 요청',async()=>{if(!approved.checked)throw Error('개인정보 확인을 먼저 해 주세요.');const r=await api('ai-propose',{...payload,preview_hash:preview.hash,reviewed:true,request_id:requestId});await load();if(r.state==='failed'){requestId=crypto.randomUUID();throw Error(r.error);}notice('AI 요청 상태: '+aiProposalState(r.state)+' · 제안을 교사가 검토해 주세요.');},true));
  },true),button('이전 제안·검토 이력 불러오기',load,true));
}
function renderChoiceDistribution(parent,group) {
  const data=group.choices||{};
  const format=data.format||((data.question_type==='multiple_choice'||data.question_type==='true_false')?'single_choice':'unsupported');
  const box=el('section',null,{className:'choice-distribution'});
  const version=data.version_key||group.version_key||'';
  box.append(el('h3',format==='single_choice'?'문항 선택 분포 · 같은 문항(수정본 포함)':'문항 응답 요약 · 같은 문항(수정본 포함)'));
  const unrecognizedLabel=format==='single_choice'?'선택지 밖 응답':'저장 형식과 맞지 않는 응답';
  box.append(el('p','응답 '+Number(data.response_count||0)+'명 · 응답 없음 '+Number(data.non_response_count||0)+'명'+(data.unrecognized_count?(' · '+unrecognizedLabel+' '+Number(data.unrecognized_count)+'명'):''),{className:'choice-summary'}));
  box.append(el('p','교사 확인 완료 '+Number(data.graded_count||0)+'명 · 결과 공개 '+Number(data.published_count||0)+'명 · 미채점 '+Number(data.ungraded_count||0)+'명',{className:'choice-status-counts'}));
  box.append(el('p',data.note||'같은 문항(수정본 포함)의 최신 제출 응답만 집계합니다. 응답하지 않은 제출은 분포에서 제외하며 진단명을 자동으로 만들지 않습니다.',{className:'muted'}));
  if(Number(data.excluded_inactive_count||0)>0)box.append(el('p','현재 활성 학급 구성원이 아닌 제출 '+Number(data.excluded_inactive_count)+'건은 분포와 대상 목록에서 제외했습니다.',{className:'muted'}));
  const appendChoiceLine=(container,label,count,share,badge)=>{
    const row=el('div',null,{className:'choice-format-choice'});
    row.append(el('span',label,{className:'choice-option-text'}));
    const badges=el('span',null,{className:'choice-option-badges'});
    if(badge)badges.append(el('span',badge.label,{className:'choice-badge'+(badge.tone?' is-'+badge.tone:'')}));
    badges.append(el('span',Number(count||0)+'명 · '+((Number(share||0)*100).toFixed(1))+'%',{className:'choice-option-count'}));
    row.append(badges);
    container.append(row);
  };
  if(format==='single_choice'){
    const list=el('div',null,{className:'choice-option-list'});
    (Array.isArray(data.options)?data.options:[]).forEach(optionRow=>{
      const row=el('div',null,{className:'choice-option-row'});
      const head=el('div',null,{className:'choice-option-head'});
      head.append(el('span',optionRow.text||optionRow.id,{className:'choice-option-text'}));
      const badges=el('span',null,{className:'choice-option-badges'});
      if(optionRow.correct===true)badges.append(el('span','정답',{className:'choice-badge is-correct'}));
      else if(optionRow.correct===false)badges.append(el('span','오답',{className:'choice-badge is-wrong'}));
      else badges.append(el('span','정답 미기록',{className:'choice-badge'}));
      badges.append(el('span',Number(optionRow.selected_count||0)+'명 · '+((Number(optionRow.share||0)*100).toFixed(1))+'%',{className:'choice-option-count'}));
      head.append(badges);
      const bar=el('div',null,{className:'choice-bar',role:'img',ariaLabel:(optionRow.text||optionRow.id)+' '+Number(optionRow.selected_count||0)+'명'});
      const fill=el('span',null,{className:'choice-bar-fill'});
      fill.style.width=((Number(optionRow.share||0)*100).toFixed(1))+'%';
      bar.append(fill);
      add(row,head,bar);
      list.append(row);
    });
    box.append(list);
  }else if(format==='matching'){
    const wrap=el('div',null,{className:'choice-format-block'});
    (Array.isArray(data.matching)?data.matching:[]).forEach(matchRow=>{
      const block=el('div',null,{className:'choice-format-row'});
      const head=el('div',null,{className:'choice-option-head'});
      head.append(el('span',matchRow.left_text||matchRow.left_id,{className:'choice-option-text'}));
      const badges=el('span',null,{className:'choice-option-badges'});
      badges.append(el('span','응답 '+Number(matchRow.answered_count||0)+'명',{className:'choice-option-count'}));
      if(matchRow.correct_count!==null&&matchRow.correct_count!==undefined)
        badges.append(el('span','정답 연결 '+Number(matchRow.correct_count)+'명',{className:'choice-badge is-correct'}));
      head.append(badges);
      block.append(head);
      (Array.isArray(matchRow.choices)?matchRow.choices:[]).forEach(choiceRow=>{
        const badge=choiceRow.correct===true?{label:'정답',tone:'correct'}:(choiceRow.correct===false?{label:'오답',tone:'wrong'}:null);
        appendChoiceLine(block,choiceRow.text||choiceRow.right_id,choiceRow.count,choiceRow.share,badge);
      });
      wrap.append(block);
    });
    box.append(wrap);
    if(data.key_available!==true)box.append(el('p','저장된 정답 연결이 없어 정오 표시 없이 관찰된 연결만 보여 줍니다.',{className:'muted'}));
  }else if(format==='ordering'){
    const wrap=el('div',null,{className:'choice-option-list'});
    (Array.isArray(data.sequences)?data.sequences:[]).forEach(seqRow=>{
      const badge=seqRow.correct===true?{label:'정답 순서',tone:'correct'}:(seqRow.correct===false?{label:'다른 순서',tone:'wrong'}:null);
      appendChoiceLine(wrap,(Array.isArray(seqRow.texts)&&seqRow.texts.length?seqRow.texts:(seqRow.ids||[])).join(' → ')||'기록 없음',seqRow.count,seqRow.share,badge);
    });
    if(!wrap.children.length)wrap.append(el('p','저장된 배열 응답이 없습니다.',{className:'muted'}));
    box.append(wrap);
    if(Array.isArray(data.position_rows)&&data.position_rows.length){
      const details=el('details');
      details.append(el('summary','위치별 선택 보기'));
      data.position_rows.forEach(posRow=>{
        const line=el('div',null,{className:'choice-format-choice'});
        line.append(el('span',String(posRow.position)+'번째',{className:'choice-option-text'}));
        line.append(el('span',(Array.isArray(posRow.choices)?posRow.choices:[]).map(c=>(c.text||c.item_id)+' '+Number(c.count||0)+'명').join(' · ')||'기록 없음',{className:'choice-option-count'}));
        details.append(line);
      });
      box.append(details);
    }
    if(data.key_available!==true)box.append(el('p','저장된 정답 순서가 없어 정오 표시 없이 관찰된 순서만 보여 줍니다.',{className:'muted'}));
  }else if(format==='short_answer'){
    const wrap=el('div',null,{className:'choice-option-list'});
    (Array.isArray(data.answers)?data.answers:[]).forEach(answerRow=>{
      const text=String(answerRow.text||'').slice(0,200);
      appendChoiceLine(wrap,text||'빈 응답',answerRow.count,answerRow.share,
        answerRow.accepted===true?{label:'기준 답안과 일치',tone:'correct'}:{label:'교사 검토 필요',tone:'wrong'});
    });
    box.append(wrap);
    box.append(el('p','자유 응답은 정규화된 동일 답안끼리 묶어 세기만 하며 학생 이름은 표시하지 않습니다. 기준 답안과 다르거나 기준이 저장되지 않은 응답은 교사가 직접 검토해야 하며, 이 화면이 성취 수준을 자동으로 판정하지 않습니다.',{className:'muted'}));
  }else if(format==='fill_in_blank'){
    const wrap=el('div',null,{className:'choice-format-block'});
    (Array.isArray(data.blanks)?data.blanks:[]).forEach(blankRow=>{
      const block=el('div',null,{className:'choice-format-row'});
      block.append(el('h4','빈칸 '+(blankRow.id||'')+' · 응답 '+Number(blankRow.answered_count||0)+'명'));
      (Array.isArray(blankRow.choices)?blankRow.choices:[]).forEach(choiceRow=>{
        appendChoiceLine(block,choiceRow.text||'빈 응답',choiceRow.count,choiceRow.share,
          choiceRow.accepted===true?{label:'기준 답안과 일치',tone:'correct'}:{label:'교사 검토 필요',tone:'wrong'});
      });
      wrap.append(block);
    });
    box.append(wrap);
    box.append(el('p','빈칸별로 저장된 기준 답안과 비교해 일치 여부만 표시합니다. 학생 이름은 표시하지 않으며, 불일치 응답은 교사가 직접 확인해야 합니다.',{className:'muted'}));
  }else if(format==='essay'){
    const wrap=el('div',null,{className:'choice-format-block'});
    wrap.append(el('p','응답 '+Number(data.response_count||0)+'명 중 교사 확인 완료 '+Number(data.graded_count||0)+'명, 결과 공개 '+Number(data.published_count||0)+'명, 교사 검토 필요 '+Number(data.review_count||0)+'명입니다.',{className:'choice-summary'}));
    wrap.append(el('p','서술 답안 본문과 학생 이름은 이 요약에 표시하지 않습니다. 응답 내용은 해당 과제의 제출 현황에서 권한을 다시 확인한 뒤 검토해 주세요.',{className:'muted'}));
    box.append(wrap);
  }else{
    box.append(el('p',data.reason||'이 문항 유형은 저장된 응답 요약을 제공하지 않습니다.',{className:'muted'}));
  }

  const concept=el('div',null,{className:'choice-concept'});
  concept.append(el('h4','다시 설명할 근거'));
  const evidence=[];
  if(data.unit)evidence.push('단원: '+data.unit);
  if(data.explanation)evidence.push('문항 해설: '+data.explanation);
  if(!evidence.length)evidence.push('문항에 저장된 해설·단원이 없습니다. 선택 결과만으로 개념명이나 진단명을 자동으로 만들지 않습니다.');
  evidence.forEach(text=>concept.append(el('p',text)));
  box.append(concept);

  if(format==='single_choice'&&Array.isArray(data.records)&&data.records.length){
    const remediation=el('div',null,{className:'choice-remediation'});
    remediation.append(el('h4','교사가 선택한 보충 그룹'));
    remediation.append(el('p','선택지를 고르면 그 선택을 제출한 학생만 표시됩니다. 자동 배정은 하지 않으며, 교사가 직접 확인해 선택한 학생에게만 기존 보충 과제 배정을 사용합니다.',{className:'muted'}));
    const optionSelect=field(remediation,'선택지','choiceGroupOption','','select');
    option(optionSelect,'','선택지를 고르세요');
    data.options.forEach(optionRow=>option(optionSelect,optionRow.id,(optionRow.text||optionRow.id)+' · '+Number(optionRow.selected_count||0)+'명'));
    const studentsBox=el('fieldset',null,{className:'choice-group-fieldset'});
    studentsBox.append(el('legend','대상 학생 (직접 선택)'));
    const studentsBody=el('div',null,{className:'choice-group-students'});
    studentsBox.append(studentsBody);
    const groupStatus=el('p','선택지와 학생을 직접 선택해 주세요.',{className:'choice-group-status'});
    groupStatus.setAttribute('role','status');
    let selected=new Set();
    const drawStudents=()=>{
      selected=new Set();studentsBody.replaceChildren();
      const picked=data.records.filter(r=>r.choice_id===optionSelect.value);
      if(!optionSelect.value){studentsBody.append(el('p','선택지를 먼저 고르세요.',{className:'muted'}));groupStatus.textContent='선택지와 학생을 직접 선택해 주세요.';return;}
      if(!picked.length){studentsBody.append(el('p','이 선택을 제출한 학생이 없습니다.',{className:'muted'}));groupStatus.textContent='이 선택을 제출한 학생이 없습니다.';return;}
      picked.forEach(recordRow=>{
        const label=el('label',null,{className:'choice-group-student'});
        const check=el('input',null,{type:'checkbox',value:recordRow.student_id});
        check.checked=false;
        check.onchange=()=>{if(check.checked)selected.add(recordRow.student_id);else selected.delete(recordRow.student_id);groupStatus.textContent='선택한 학생 '+selected.size+'명 · 이 선택 응답 '+picked.length+'명';};
        label.append(check,el('span',(recordRow.student||'학생')+' · 버전 '+recordRow.version+' · '+stamp(recordRow.at)));
        studentsBody.append(label);
      });
      groupStatus.textContent='선택한 학생 0명 · 이 선택 응답 '+picked.length+'명';
    };
    optionSelect.onchange=drawStudents;
    drawStudents();
    remediation.append(studentsBox,groupStatus);

    const eligible=Array.isArray(problems)?problems.filter(problemRow=>Array.isArray(problemRow.rubrics)&&problemRow.rubrics.length):[];
    const problemSelect=field(remediation,'배정할 보충 문제','choiceRemediationProblem','','select');
    option(problemSelect,'','문제를 고르세요');
    eligible.forEach(problemRow=>option(problemSelect,problemRow.id,(problemRow.title||'제목 없음')+' · '+(problemRow.subject||'교과 미기록')));
    if(!eligible.length)remediation.append(el('p','평가 기준이 있는 내 문제가 없습니다. 문제은행에서 먼저 준비해 주세요.',{className:'muted'}));
    else remediation.append(el('p','검수·평가 기준·본인 작성 여부는 배정 시 서버가 다시 확인합니다.',{className:'muted'}));
    remediation.append(button('선택한 학생에게 보충 과제 배정',async()=>{
      if(!selected.size)throw Error('배정할 학생을 한 명 이상 직접 선택해 주세요.');
      if(!problemSelect.value)throw Error('배정할 보충 문제를 골라 주세요.');
      if(!await appConfirm('선택한 '+selected.size+'명에게 이 보충 문제를 배정할까요? 자동 진단이나 자동 그룹 배정은 하지 않습니다.',{okLabel:'배정하기'}))return;
      const result=await api('remedial-assign',{class_id:classId,problem_id:problemSelect.value,student_ids:[...selected]});
      notice((result.student_count||selected.size)+'명에게 보충 과제를 배정했습니다.');
    }));
    box.append(remediation);
  }
  parent.append(box);
}
async function statisticsView(parent) {
  const box=card(parent,'학생·학급 학습 분석');if(!classId){empty(box,'학급을 선택해 주세요.');return;}
  box.append(el('p','아래 기간·학생 필터는 점수·수준 평가 기록에만 적용됩니다. 성취기준 증거 집계는 학급 전체 누적이라 이 필터의 영향을 받지 않습니다.',{className:'muted'}));
  const filters=el('div',null,{className:'grid'}),since=field(filters,'시작일','since','','date'),until=field(filters,'종료일','until','','date'),student=field(filters,'학생','statStudent','','select');option(student,'','학급 전체');(await api('students?class_id='+classId)).forEach(s=>option(student,s.id,s.number+' '+s.name));box.append(filters);
  const results=el('div');box.append(results);
  async function draw(){
    const data=await api('statistics?class_id='+classId+'&since='+since.value+'&until='+until.value);results.replaceChildren(el('p',data.comparison_rule));
    for(const group of data.groups){
      const rows=group.records.filter(r=>!student.value||r.student_id===student.value).sort((a,b)=>a.at.localeCompare(b.at));
      const choices=group.choices||{};
      const choiceView=choices.supported===true&&!student.value;
      if(!rows.length&&!choiceView)continue;
      const section=card(results,group.problem+' · '+group.mode);
      const latest=new Map();rows.forEach(r=>latest.set(r.student_id,r));const samples=[...latest.values()];
      if(rows.length&&group.mode==='score'){
        const mean=samples.reduce((n,r)=>n+r.total,0)/samples.length;section.append(el('p','같은 문제·기준 그룹 평균 '+mean.toFixed(2)+'점 / '+rows[0].maximum+'점'));
        section.append(el('p','학생별 최신 확정 평가 '+samples.length+'명 기준 · 전체 버전은 아래 이력에 보존'));
        group.rubrics.forEach(r=>section.append(el('p',r.label+' 평균 '+(samples.reduce((n,x)=>n+(x.scores[r.id]||0),0)/samples.length).toFixed(2)+' / '+r.max_score)));
        if(student.value){const canvas=el('canvas',null,{width:640,height:180,ariaLabel:'동일 기준 점수 성장 기록'}),ctx=canvas.getContext('2d');section.append(canvas);ctx.strokeStyle='#216747';ctx.lineWidth=3;ctx.beginPath();rows.forEach((r,i)=>{const x=25+i*590/Math.max(1,rows.length-1),y=155-130*(r.maximum?r.total/r.maximum:0);if(i)ctx.lineTo(x,y);else ctx.moveTo(x,y);});ctx.stroke();}
      }else if(rows.length&&group.mode==='level'){['매우 잘함','잘함','보통','노력 필요'].forEach(v=>section.append(el('p',v+': '+samples.filter(r=>r.level===v).length+'명 (최신 평가)')));}
      if(rows.length){const table=el('table'),thead=el('thead'),tr=el('tr');['학생','시각·답안 저장 횟수','결과','피드백'].forEach(v=>tr.append(el('th',v)));thead.append(tr);table.append(thead);const tbody=el('tbody');rows.forEach(r=>{const line=el('tr');[r.student,stamp(r.at)+' · '+r.version+'회',(r.total===null?r.level||'서술 피드백':r.total+'/'+r.maximum)+' · '+(r.public?'공개':'비공개'),r.feedback].forEach(v=>line.append(el('td',v)));tbody.append(line);});table.append(tbody);const wrap=el('div',null,{className:'table-wrap'});wrap.append(table);section.append(wrap);}
      if(choiceView)renderChoiceDistribution(section,group);
      else if(student.value&&choices.supported===true)section.append(el('p','학생 필터가 켜져 있어 문항 응답 요약은 표시하지 않습니다. 학급 전체 요약을 보려면 학생 필터를 학급 전체로 바꿔 주세요.',{className:'muted'}));
    }
    if(!results.querySelector('table')&&!results.querySelector('.choice-distribution'))empty(results,'선택한 기간·학생에 확정된 평가 기록이 없습니다.');
  }
  add(box,button('분석 새로고침',draw,true));student.onchange=draw;await draw();
  await standardsEvidenceCard(parent);
}
async function standardsEvidenceCard(parent) {
  const box=card(parent,'성취기준별 평가 증거');
  const note=el('p','선생님이 검수해 연결한 성취기준을, 이 학급에 배포된 평가 과제·현재 제출 답안·확정 채점 기록으로 집계합니다. 초안·보관 과제는 증거로 세지 않습니다.',{className:'muted'});
  box.append(note);
  const body=el('div');box.append(body);
  async function draw(){
    body.replaceChildren(el('p','성취기준 증거를 불러오는 중입니다.',{className:'muted'}));
    let data;
    try{data=await api('learning-analysis?class_id='+encodeURIComponent(classId));}
    catch(error){body.replaceChildren(el('p','성취기준 증거를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.',{className:'dashboard-warning'}));return;}
    if(data.standards_scope_note)note.textContent=data.standards_scope_note;
    const items=Array.isArray(data.standards_progress)?data.standards_progress:[];
    body.replaceChildren();
    if(!items.length){empty(body,'이 학급에서 연결된 성취기준이 아직 없습니다. 문제를 만들 때 검수한 성취기준을 연결하면 여기에 집계됩니다.');return;}
    body.append(el('p','배정 과제는 이 성취기준이 연결된 배포 과제 수입니다. 제출·평가·공개는 해당 기록이 있는 학생 수이며, 한 학생이 여러 과제에 기록되어도 성취기준별 한 번만 셉니다.',{className:'muted'}));
    const table=el('table'),thead=el('thead'),head=el('tr');['성취기준','교과·영역','배정 과제','제출','평가','공개','최근 제출','최근 평가','상태'].forEach(v=>head.append(el('th',v)));thead.append(head);table.append(thead);
    const tbody=el('tbody');
    items.forEach(item=>{
      const line=el('tr');
      const code=el('td');add(code,el('strong',item.code||'코드 없음'),el('br'),el('span',item.body||'기준 문장 없음',{className:'muted'}));
      line.append(code);
      const area=[item.subject,item.grade_band,item.content_area].filter(Boolean).join(' · ');
      const cells=[area,String(item.assignment_count||0),String(item.submitted_count||0),String(item.evaluated_count||0),String(item.published_count||0),item.latest_submitted_at?stamp(item.latest_submitted_at):'—',item.latest_evaluated_at?stamp(item.latest_evaluated_at):'—',item.status_label||(item.status?statusText(item.status):'')];
      cells.forEach(v=>line.append(el('td',v)));
      tbody.append(line);
    });
    table.append(tbody);const wrap=el('div',null,{className:'table-wrap'});wrap.append(table);body.append(wrap);
    body.append(el('p','상태는 연결·제출·확정 채점 기록만 나타냅니다. 연결만으로 학생의 성취를, 점수·건수만으로 학습 수준을 판단하지 않습니다.',{className:'muted'}));
    body.append(studentEvidencePanel(parent,data));
  }
  add(box,button('성취기준 증거 새로고침',draw,true));
  await draw();
}
function studentEvidencePanel(parent,data){
  const rows=Array.isArray(data.student_evidence)?data.student_evidence:[];
  const box=el('section',null,{className:'standards-student-evidence'});
  box.append(el('h3','학생별·기간별 근거'));
  box.append(el('p',data.student_evidence_scope_note||'학생별 근거는 이 학급의 분석·명부 권한을 통과한 교사에게만 표시합니다.',{className:'muted'}));
  if(!rows.length){
    box.append(el('p','학생별 제출 근거가 아직 없습니다. 배포 과제에 제출된 답안이 생기면 제출·교사 확인·공개 상태를 구분해 표시합니다.',{className:'muted'}));
    return box;
  }
  if(data.student_evidence_truncated)box.append(el('p','학생별 근거가 많아 앞쪽 600건만 표시합니다. 아래 학생·기간 필터로 좁혀 확인해 주세요.',{className:'dashboard-warning'}));
  const filters=el('div',null,{className:'grid'});
  const who=field(filters,'학생별 근거 · 학생','evidenceStudent','','select');
  option(who,'','전체 학생');
  const people=new Map();
  rows.forEach(r=>people.set(r.student_id,{name:r.student_name||'학생',number:r.student_number||''}));
  [...people.entries()].sort((a,b)=>String(a[1].number).localeCompare(String(b[1].number),'ko',{numeric:true})||String(a[1].name).localeCompare(String(b[1].name),'ko'))
    .forEach(([id,p])=>option(who,id,(p.number?p.number+' ':'')+p.name));
  const since=field(filters,'근거 시작일(제출일)','evidenceSince','','date');
  const until=field(filters,'근거 종료일(제출일)','evidenceUntil','','date');
  box.append(filters,el('p','이 카드의 학생·기간 필터는 아래 학생별 근거 목록에만 적용됩니다. 위 성취기준 집계 수치는 학급 전체 누적이라 이 필터와 무관합니다.',{className:'muted'}));
  const list=el('div');box.append(list);
  function draw(){
    list.replaceChildren();
    const filtered=rows.filter(r=>{
      if(who.value&&r.student_id!==who.value)return false;
      const day=String(r.submitted_at||'').slice(0,10);
      if(since.value&&day&&day<since.value)return false;
      if(until.value&&day&&day>until.value)return false;
      return true;
    });
    if(!filtered.length){list.append(el('p','선택한 학생·기간에 해당하는 학생별 근거가 없습니다. 기간을 비우면 전체 제출 근거를 볼 수 있습니다.',{className:'muted'}));return;}
    const groups=new Map();
    filtered.forEach(r=>{if(!groups.has(r.standard_id))groups.set(r.standard_id,[]);groups.get(r.standard_id).push(r);});
    groups.forEach(group=>{
      const meta=(Array.isArray(data.standards_progress)?data.standards_progress:[]).find(s=>s.id===group[0].standard_id)||{};
      const details=el('details',null,{className:'standards-evidence-group'});
      details.append(el('summary',`${meta.code||'코드 없음'} · ${group.length}건`));
      const table=el('table'),thead=el('thead'),head=el('tr');
      ['학생','과제','제출','교사 확인','공개','답안 저장 횟수','상태','이동'].forEach(v=>head.append(el('th',v)));
      thead.append(head);table.append(thead);
      const tbody=el('tbody');
      group.forEach(r=>{
        const line=el('tr');
        [(r.student_number?r.student_number+' ':'')+(r.student_name||'학생'),r.assignment_title||'과제',
          r.submitted_at?stamp(r.submitted_at):'—',r.teacher_confirmed_at?stamp(r.teacher_confirmed_at):'—',
          r.published_at?stamp(r.published_at):'—',r.answer_version?r.answer_version+'회':'—',r.status_label||(r.status?statusText(r.status):'')]
          .forEach(v=>line.append(el('td',v)));
        const action=el('td');
        if(r.assignment_id&&typeof openReport==='function')action.append(button('과제·답안 열기',()=>openReport(parent,r.assignment_id),true));
        else action.append(el('span','이동 경로 없음'));
        line.append(action);tbody.append(line);
      });
      table.append(tbody);
      const wrap=el('div',null,{className:'table-wrap'});wrap.append(table);details.append(wrap);list.append(details);
    });
  }
  who.onchange=draw;since.onchange=draw;until.onchange=draw;draw();
  return box;
}
async function operationsView(parent, groups) {
  const dataHost=(groups&&groups.data)||parent,aiHost=(groups&&groups.ai)||parent,recordsHost=(groups&&groups.records)||parent;
  const settings=await api('ai-settings'),statusBox=card(aiHost,'AI 연결·운영 상태');
  const providerName=({openai:'OpenAI',anthropic:'Claude',gemini:'Gemini'})[settings.provider_id]||'AI';
  const modelLine=el('p');
  modelLine.append(document.createTextNode('사용할 모델 · '),el('span',settings.model||'아직 정하지 않음',{className:'settings-model-name'}));
  add(statusBox,el('p','내 '+providerName+' 계정 · '+(settings.configured?'AI 연결 설정됨':'AI 연결 설정 안 됨')+' · '+(settings.enabled?'사용 설정됨':'비활성화')+' · '+(settings.policy_approved?'외부 전송 확인 기록':'외부 전송 미확정')),modelLine,el('p','AI 제공자에게 보낸 답안은 제공자 쪽에 일정 기간 보관될 수 있습니다. 학교의 외부 전송 승인과 계약 조건을 먼저 확인해 주세요.'),el('p',(isCloudMode()?'설정 → AI·개인정보 → AI 연결 상태에서':'내 운영 설정의 3단계에서')+' OpenAI·Claude·Gemini 중 제공자를 선택하고 개인 키·모델을 설정합니다. 키는 서버에 암호화하고 원문을 다시 반환하지 않습니다.'));
  const policy=await api('policy'),box=card(aiHost,'학교 개인정보 처리 안내·승인 설정'),fields={};
  [['purpose','수집 목적'],['items','처리 항목'],['retention','보유 기간'],['contact','열람·정정·삭제 문의 담당'],['deletion_procedure','삭제 승인·처리 절차'],['backup_retention','백업 보유 기간·삭제 절차'],['consent_procedure','필요 동의·법정대리인 확인 절차'],['ai_review','OpenAI·Claude·Gemini 계약·보관·전송 범위 검토 기록']].forEach(([k,label])=>fields[k]=field(box,label,k,policy[k]||'','textarea'));
  fields.confirmation_note=field(box,'정책 확인 근거 (학교 안내·담당자 확인 등)','confirmation_note',policy.confirmation_note||'','textarea');
  const approved=field(box,'입력한 정책과 학교에서 필요한 확인·승인 절차를 확인했습니다.','policyApproved','','checkbox');approved.checked=policy.approved===true;
  const ai=field(box,'학교가 실제 답안의 선택한 외부 AI 제공자 전송을 승인했습니다.','externalAI','','checkbox');ai.checked=policy.external_ai_approved===true;
  box.append(button('정책 저장',async()=>{await api('policy-save',{document:{...Object.fromEntries(Object.entries(fields).map(([k,e])=>[k,e.value])),approved:approved.checked,external_ai_approved:ai.checked}});if(typeof teacherSetup!=='undefined')teacherSetup=await api('teacher-setup');notice('정책을 저장했습니다. 미승인 상태에서는 외부 전송·영구 삭제가 잠깁니다.');}));
  const phrases=await api('library?kind=phrase'),templates=await api('library?kind=rubric'),libraryBox=card(dataHost,'저장한 문구·평가 기준 템플릿');
  [...phrases,...templates].forEach(p=>add(libraryBox,el('p',p.title+' · '+(p.kind==='phrase'?'피드백 문구':'평가 기준')),button('자료 보관',async()=>{await api('library-archive',{id:p.id});await render('records');},true)));
  const requests=await api('privacy-requests'),requestBox=card(aiHost,'개인정보 요청 처리');
  requests.forEach(r=>{const row=card(requestBox,(privacyKindNames[r.kind]||'요청')+' · '+privacyStatusName(r.status));add(row,el('p',r.body),el('p','접수 '+stamp(r.created_at)));const state=field(row,'처리 상태','requestStatus','','select');['reviewing','approved','rejected','completed'].forEach(v=>option(state,v,privacyStatusName(v)));const response=field(row,'처리 내용·학교 승인 기록','response',r.response,'textarea');row.append(button('요청 처리 기록',async()=>{await api('privacy-review',{id:r.id,status:state.value,response:response.value});await render('records');},true));});
  const auditBox=foldCard(recordsHost,'관리·평가 변경 이력 (최근 200건)');(await api('audit')).forEach(a=>auditBox.append(el('p',stamp(a.created_at)+' · '+a.action+' · '+a.target_type+' · '+a.target_id)));
  const backupBox=card(recordsHost,'백업·복구·보존');if(isCloudMode())empty(backupBox,'학교 정책 확정 전 영구 삭제와 백업 자동 삭제는 제공하지 않습니다.');else helpNote(backupBox,'일일 SQLite 백업은 계속 생성합니다. 수동 백업·별도 보관·복구 리허설은 교사 PC의 essay_ops.py 도구를 사용합니다.','복구는 새 파일로 만들며 원본을 덮어쓰지 않습니다. 학교 정책 확정 전 영구 삭제와 백업 자동 삭제는 제공하지 않습니다.');
  if(classId)backupBox.append(button('선택 학급 보관 (기록 유지·학생 세션 종료)',async()=>{if(!await appConfirm('학급을 보관할까요? 답안은 삭제되지 않으며 학생 접속이 중단됩니다.',{okLabel:'보관하기'}))return;await api('class-archive',{class_id:classId});await refresh();await render('records');},true));
  (await api('archived-classes')).forEach(c=>backupBox.append(button('보관 학급 복원 · '+c.name,async()=>{await api('class-archive',{class_id:c.id,restore:true});await refresh();await render('records');},true)));
}
async function studentPrivacyView(parent) {
  await beforeNavigate();beforeNavigate=async()=>{};cleanup();parent.replaceChildren();const policy=await api('policy'),box=card(parent,'개인정보 안내');
  {const list=policyNoticeList(policy);if(list)box.append(list);}if(!policy.approved)empty(box,'학교 정책이 아직 확정되지 않았습니다. 담당 선생님에게 문의해 주세요.');
  const cls=field(box,'소속 학급','privacyClass','','select');(await api('memberships')).forEach(c=>option(cls,c.id,c.name));
  const kind=field(box,'요청 종류','kind','','select');[['access','열람'],['correction','정정'],['deletion','삭제 요청']].forEach(([v,label])=>option(kind,v,label));const body=field(box,'요청 내용 (불필요한 개인정보는 입력하지 마세요)','body','','textarea');
  add(box,button('담당 선생님에게 요청 접수',async()=>{await api('privacy-request',{class_id:cls.value,kind:kind.value,body:body.value});await studentPrivacyView(parent);notice('요청을 접수했습니다. 삭제가 즉시 실행되는 것은 아닙니다.');},true),button('과제 목록',()=>render(),true));
  (await api('privacy-requests')).forEach(r=>add(box,el('p',(privacyKindNames[r.kind]||'요청')+' · '+privacyStatusName(r.status)+' · '+r.body),el('p',r.response)));
}

async function generalTasksView(parent) {
  await beforeNavigate();beforeNavigate=async()=>{};cleanup();parent.replaceChildren();
  if(!classId){
    const b=card(parent,'일반 과제·알림장');empty(b,'먼저 상단에서 학급을 선택해 주세요.');return;
  }
  const mainBox=card(parent,'일반 과제 및 알림장 관리');
  add(mainBox,el('p','서술형 평가 점수와 분리된 공책·준비물·실기 과제 및 학급 공지사항을 운영합니다.'));

  // 1. 새 일반 과제 등록
  const taskForm=card(parent,'새 일반 과제 만들기');
  const taskTitle=field(taskForm,'과제 제목','taskTitle');
  const taskDesc=field(taskForm,'과제 안내·준비물·안내 사항','taskDesc','','textarea');
  const targetType=field(taskForm,'배정 대상','targetType','all','select');
  option(targetType,'all','학급 전체');
  option(targetType,'selected','일부 학생 선택');
  const students=await api('students?class_id='+encodeURIComponent(classId));
  const studentSelectorBox=el('div',null,{className:'task-student-selector',style:'display:none;margin:8px 0;padding:8px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:6px;'});
  const selectedStudentIds=new Set();
  students.forEach(s=>{
    const lbl=el('label',s.number+' '+s.name,{style:'display:inline-block;margin:4px 8px;'});
    const cb=el('input',null,{type:'checkbox',value:s.id});
    cb.onchange=()=>{if(cb.checked)selectedStudentIds.add(s.id);else selectedStudentIds.delete(s.id);};
    lbl.prepend(cb);
    studentSelectorBox.append(lbl);
  });
  targetType.onchange=()=>{studentSelectorBox.style.display=targetType.value==='selected'?'block':'none';};
  taskForm.append(studentSelectorBox);
  const taskDue=field(taskForm,'마감일 (선택)','taskDue','','datetime-local');

  async function submitTask(status){
    const payload={
      class_id:classId,
      title:taskTitle.value,
      description:taskDesc.value,
      due_at:localDate(taskDue.value),
      target_type:targetType.value,
      target_student_ids:targetType.value==='selected'?[...selectedStudentIds]:[],
      status
    };
    await api('general-task-save',payload);
    notice(status==='published'?'일반 과제를 배포했습니다.':'일반 과제 초안을 저장했습니다.');
    await generalTasksView(parent);
  }
  add(taskForm,button('과제 초안 저장',()=>submitTask('draft'),true),button('과제 배포 확정',()=>submitTask('published')));

  // 2. 일반 과제 목록 및 학생 확인 현황
  const taskListBox=card(parent,'일반 과제 목록 및 학생 확인 현황');
  const taskItems=await api('general-tasks?class_id='+encodeURIComponent(classId));
  if(!taskItems.length)empty(taskListBox,'등록된 일반 과제가 없습니다.');
  taskItems.forEach(t=>{
    const item=card(taskListBox,t.title);
    const targetLabel=t.target_type==='selected'?'선택 '+t.target_student_ids?.length+'명':'학급 전체';
    const stLabel={draft:'임시 초안',published:'진행 중 (배포됨)',archived:'보관됨'}[t.status]||statusText(t.status);
    const stats=t.stats||{};
    add(item,el('p',stLabel+' · 대상: '+targetLabel+' · 마감: '+stamp(t.due_at)));
    if(t.description)add(item,el('p',t.description,{className:'muted'}));
    const statP=el('p','학생 완료: '+(stats.completed||0)+'명 · 교사 확인: '+(stats.verified||0)+'명 · 재확인 대기: '+(stats.needs_revision||0)+'명 · 미완료: '+(stats.assigned||0)+'명 · 면제/취소: '+((stats.exempted||0)+(stats.cancelled||0))+'명',{style:'font-weight:600;'});
    item.append(statP);

    add(item,
      button('학생별 진행 현황·확인/재확인',()=>openTaskRecordsModal(parent,t.id),true),
      button(t.status==='published'?'초안으로 전환':'배포하기',async()=>{
        await api('general-task-status',{id:t.id,status:t.status==='published'?'draft':'published'});
        await generalTasksView(parent);
      },true),
      button('보관',async()=>{
        await api('general-task-status',{id:t.id,status:'archived'});
        await generalTasksView(parent);
      },true)
    );
  });

  // 3. 새 알림장 작성
  const annForm=card(parent,'새 알림장 작성');
  const annTitle=field(annForm,'알림장 제목','annTitle');
  const annContent=field(annForm,'알림장 내용','annContent','','textarea');
  const annRecheck=field(annForm,'내용을 고치면 학생이 다시 확인하게 하기','annRecheck','','checkbox');
  async function submitAnn(status){
    const payload={
      class_id:classId,
      title:annTitle.value,
      content:annContent.value,
      require_recheck:annRecheck.checked,
      status
    };
    await api('announcement-save',payload);
    notice(status==='published'?'알림장을 게시했습니다.':'알림장 초안을 저장했습니다.');
    await generalTasksView(parent);
  }
  add(annForm,button('알림장 초안 저장',()=>submitAnn('draft'),true),button('알림장 게시',()=>submitAnn('published')));

  // 4. 게시된 알림장 목록
  const annListBox=card(parent,'게시된 알림장 목록');
  const annItems=await api('announcements?class_id='+encodeURIComponent(classId));
  if(!annItems.length)empty(annListBox,'등록된 알림장이 없습니다.');
  annItems.forEach(a=>{
    const item=card(annListBox,a.title);
    const stLabel={draft:'임시 초안',published:'게시 중',archived:'보관됨'}[a.status]||statusText(a.status);
    const stats=a.stats||{};
    add(item,el('p',stLabel+' · 버전: v'+a.version+(a.require_recheck?' · 수정 시 재확인 필수':'')+' · 게시: '+stamp(a.published_at)));
    if(a.content)add(item,el('p',a.content,{className:'muted'}));
    add(item,el('p','확인한 학생: '+(stats.acknowledged_count||0)+'명 / 전체 '+(stats.total_students||0)+'명',{style:'font-weight:600;'}));
    add(item,
      button('확인한 학생 명단 보기',()=>openAnnouncementReadsModal(a.id),true),
      button(a.status==='published'?'초안으로 전환':'게시하기',async()=>{
        await api('announcement-status',{id:a.id,status:a.status==='published'?'draft':'published'});
        await generalTasksView(parent);
      },true),
      button('보관',async()=>{
        await api('announcement-status',{id:a.id,status:'archived'});
        await generalTasksView(parent);
      },true)
    );
  });
}

async function openTaskRecordsModal(parent, taskId) {
  const data=await api('general-task-records?task_id='+encodeURIComponent(taskId));
  const backdrop=el('div',null,{className:'credential-modal-backdrop'});
  const dialog=el('section',null,{className:'credential-modal',role:'dialog',ariaModal:'true',style:'max-width:720px;max-height:85vh;overflow-y:auto;'});
  dialog.append(el('h3','학생별 과제 확인 현황: '+data.task.title));
  const listDiv=el('div',null,{className:'task-records-list'});

  const stNames={assigned:'미완료',completed:'학생 완료',verified:'교사 확인 완료',needs_revision:'재확인 요청 중',exempted:'면제',cancelled:'취소'};

  data.records.forEach(r=>{
    const row=el('div',null,{className:'card roster-row',style:'margin:8px 0;padding:12px;'});
    const badgeColor={assigned:'#64748b',completed:'#2563eb',verified:'#16a34a',needs_revision:'#d97706',exempted:'#9333ea',cancelled:'#dc2626'}[r.status]||'#64748b';
    const badge=el('span',' ['+(stNames[r.status]||statusText(r.status))+']',{style:'color:'+badgeColor+';font-weight:700;margin-left:6px;'});
    const heading=el('h4',r.student_number+' '+r.student_name);
    heading.append(badge);
    row.append(heading);

    if(r.completed_at)row.append(el('p','학생 완료 시각: '+stamp(r.completed_at),{className:'muted'}));
    if(r.verified_at)row.append(el('p','교사 확인 시각: '+stamp(r.verified_at),{className:'muted'}));
    if(r.revision_note)row.append(el('p','재확인 안내 문구: '+r.revision_note,{style:'color:#d97706;'}));
    if(r.exemption_reason)row.append(el('p','면제/취소 사유: '+r.exemption_reason,{style:'color:#9333ea;'}));

    const actions=el('div',null,{className:'toolbar',style:'margin-top:6px;'});
    if(r.status==='completed'){
      actions.append(button('확인 완료 (확인 도장)',async()=>{
        await api('general-task-verify',{task_id:taskId,student_id:r.student_id,expected_revision:r.revision});
        backdrop.remove();
        openTaskRecordsModal(parent,taskId);
        notice(r.student_name+' 학생의 과제를 확인 완료했습니다.');
      }));
      actions.append(button('보완 요청',async()=>{
        const note=await appPrompt('학생에게 보낼 보완 안내 문구를 입력하세요:',{value:'과제 내용을 보완하여 다시 제출해 주세요.',okLabel:'요청하기'});
        if(!note)return;
        await api('general-task-revision',{task_id:taskId,student_id:r.student_id,revision_note:note,expected_revision:r.revision});
        backdrop.remove();
        openTaskRecordsModal(parent,taskId);
        notice(r.student_name+' 학생에게 보완을 요청했습니다.');
      },true));
    } else if(r.status==='verified'){
      actions.append(button('확인 취소 (재검토)',async()=>{
        const reason=await appPrompt('확인을 취소하고 재검토로 전환하는 사유를 입력하세요:',{value:'확인 내용 재점검',okLabel:'전환하기'});
        if(!reason)return;
        await api('general-task-reopen',{task_id:taskId,student_id:r.student_id,reason,status:'completed',expected_revision:r.revision});
        backdrop.remove();
        openTaskRecordsModal(parent,taskId);
        notice(r.student_name+' 학생의 과제 확인을 취소하고 재검토 상태로 전환했습니다.');
      },true));
    } else if(r.status==='exempted'||r.status==='cancelled'){
      actions.append(button('면제/취소 해제 (과제 재개)',async()=>{
        const reason=await appPrompt('면제/취소를 해제하고 과제를 재개하는 사유를 입력하세요:',{value:'학생 요청/출석으로 재개',okLabel:'재개하기'});
        if(!reason)return;
        await api('general-task-reopen',{task_id:taskId,student_id:r.student_id,reason,status:'assigned',expected_revision:r.revision});
        backdrop.remove();
        openTaskRecordsModal(parent,taskId);
        notice(r.student_name+' 학생의 과제를 재개했습니다.');
      },true));
    }

    if(r.status!=='exempted'&&r.status!=='cancelled'){
      actions.append(button('면제/취소',async()=>{
        const reason=await appPrompt('과제 면제/취소 사유를 입력하세요 (예: 결석, 보건실):',{value:'결석',okLabel:'처리하기'});
        if(!reason)return;
        await api('general-task-exempt',{task_id:taskId,student_id:r.student_id,status:'exempted',reason,expected_revision:r.revision});
        backdrop.remove();
        openTaskRecordsModal(parent,taskId);
        notice(r.student_name+' 학생의 과제를 면제 처리했습니다.');
      },true));
    }
    row.append(actions);
    listDiv.append(row);
  });

  dialog.append(listDiv);
  const closeBtn=button('닫기',()=>backdrop.remove());
  dialog.append(closeBtn);
  backdrop.append(dialog);
  $('workspace')?.append(backdrop);
}

async function openAnnouncementReadsModal(announcementId) {
  const data=await api('announcement-reads?announcement_id='+encodeURIComponent(announcementId));
  const backdrop=el('div',null,{className:'credential-modal-backdrop'});
  const dialog=el('section',null,{className:'credential-modal',role:'dialog',ariaModal:'true',style:'max-width:640px;max-height:85vh;overflow-y:auto;'});
  dialog.append(el('h3','알림장 읽음/확인 명단: '+data.announcement.title+' (v'+data.announcement.version+')'));
  const listDiv=el('div',null,{className:'announcement-reads-list',style:'margin:10px 0;'});

  data.reads.forEach(r=>{
    const p=el('p',r.student_number+' '+r.student_name+' — ');
    if(r.is_current_version){
      p.append(el('span','확인 완료 (v'+r.acknowledged_version+' · '+stamp(r.acknowledged_at)+')',{style:'color:#16a34a;font-weight:600;'}));
    }else if(r.acknowledged){
      p.append(el('span','이전 버전만 확인 (v'+r.acknowledged_version+' · 재확인 대기)',{style:'color:#d97706;'}));
    }else{
      p.append(el('span','미확인',{style:'color:#94a3b8;'}));
    }
    listDiv.append(p);
  });
  dialog.append(listDiv);
  dialog.append(button('닫기',()=>backdrop.remove()));
  backdrop.append(dialog);
  $('workspace')?.append(backdrop);
}

async function studentTasksView(parent) {
  await beforeNavigate();beforeNavigate=async()=>{};cleanup();parent.replaceChildren();
  parent.append(button('← 서술형 과제 목록으로',async()=>{await refresh();render();},true));

  // 1. 내 할 일 (일반 과제)
  const taskBox=card(parent,'내 할 일 (일반 과제)');
  const tasks=await api('general-tasks');
  if(!tasks.length)empty(taskBox,'배정된 일반 과제가 없습니다.');
  const stNames={assigned:'미완료',completed:'완료 (선생님 확인 대기)',verified:'확인 완료 ✅',needs_revision:'다시 확인 필요 ⚠️',exempted:'면제됨',cancelled:'취소됨'};

  tasks.forEach(t=>{
    const rec=t.record||{};
    const item=card(taskBox,t.title);
    const badgeColor={assigned:'#64748b',completed:'#2563eb',verified:'#16a34a',needs_revision:'#d97706',exempted:'#9333ea',cancelled:'#dc2626'}[rec.status]||'#64748b';
    const badge=el('span',' ['+(stNames[rec.status]||statusText(rec.status))+']',{style:'color:'+badgeColor+';font-weight:700;margin-left:6px;'});
    item.querySelector('h2')?.append(badge);

    if(t.description)add(item,el('p',t.description));
    if(t.due_at)add(item,el('p','마감: '+stamp(t.due_at),{className:'muted'}));

    if(rec.status==='needs_revision'&&rec.revision_note){
      item.append(el('p','선생님의 재확인 안내: '+rec.revision_note,{style:'color:#d97706;background:#fffbeb;padding:8px;border-radius:6px;margin:6px 0;'}));
    }
    if(rec.exemption_reason){
      item.append(el('p','사유: '+rec.exemption_reason,{style:'color:#9333ea;'}));
    }

    if(rec.status==='assigned'||rec.status==='needs_revision'){
      item.append(button(rec.status==='needs_revision'?'다시 완료했어요':'완료했어요 (완료 표시)',async()=>{
        await api('general-task-complete',{task_id:t.id,expected_revision:rec.revision});
        notice('과제 완료를 표시했습니다.');
        await studentTasksView(parent);
      }));
    }else if(rec.status==='completed'){
      item.append(el('p','선생님 확인 대기 중입니다. (완료 시각: '+stamp(rec.completed_at)+')',{style:'color:#2563eb;font-weight:600;'}));
    }else if(rec.status==='verified'){
      item.append(el('p','선생님이 확인 완료했습니다! (확인 시각: '+stamp(rec.verified_at)+')',{style:'color:#16a34a;font-weight:600;'}));
    }
  });

  // 2. 우리 반 알림장
  const annBox=card(parent,'우리 반 알림장');
  const anns=await api('announcements');
  if(!anns.length)empty(annBox,'게시된 알림장이 없습니다.');

  anns.forEach(a=>{
    const item=card(annBox,a.title);
    add(item,el('p','버전: v'+a.version+' · 게시: '+stamp(a.published_at),{className:'muted'}));
    if(a.content)add(item,el('p',a.content,{style:'white-space:pre-wrap;margin:8px 0;'}));

    const readSt=a.read_status||{};
    if(readSt.acknowledged&&!readSt.needs_recheck){
      item.append(el('p','확인 완료 (v'+readSt.acknowledged_version+' · '+stamp(readSt.acknowledged_at)+')',{style:'color:#16a34a;font-weight:600;'}));
    }else{
      if(readSt.acknowledged&&readSt.needs_recheck){
        item.append(el('p','⚠️ 공지 내용이 수정되어 다시 확인이 필요합니다!',{style:'color:#d97706;font-weight:600;'}));
      }
      item.append(button(readSt.acknowledged?'새 내용 확인했어요':'확인했어요 (읽음 표시)',async()=>{
        await api('announcement-acknowledge',{announcement_id:a.id});
        notice('알림장을 확인했습니다.');
        await studentTasksView(parent);
      }));
    }
  });
}

