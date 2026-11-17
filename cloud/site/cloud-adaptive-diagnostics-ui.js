'use strict';
// B14 Adaptive Diagnostics and Personalized Learning Paths UI.
// Rule-based prerequisite branching with mandatory Teacher Gate.
// Students see only their own concept progress and teacher-approved learning activities.
(() => {
  if (typeof teacherNavGroups !== 'function' || typeof studentNavGroups !== 'function'
      || typeof openUtilityPanel !== 'function') return;

  const style = document.createElement('style');
  style.textContent = `
    body[data-role="teacher"].teacher-app-view{--adaptive-warn:#ff9a8f}
    .adaptive-page{display:grid;gap:18px}.adaptive-card{padding:20px;border:1px solid var(--tg-line,#dfe7ec);border-radius:14px;background:var(--tg-surface,#fff);color:var(--tg-text,#243440)}
    .adaptive-card h2,.adaptive-card h3{margin:0 0 8px}.adaptive-help{color:var(--tg-text-muted,#687985);line-height:1.65;font-size:13px}
    .adaptive-controls{display:flex;align-items:end;gap:12px;flex-wrap:wrap}.adaptive-page label{display:grid;gap:6px;font-size:13px;font-weight:650;color:var(--tg-text-muted,#455762)}
    .adaptive-page input,.adaptive-page select,.adaptive-page textarea{min-height:38px;border:1px solid var(--tg-line-strong,#d7e0e6);border-radius:8px;padding:8px 10px;font:inherit;background:var(--tg-surface,#fff);color:var(--tg-text,#243440)}
    .adaptive-table-wrap{overflow-x:auto;margin-top:14px}
    .adaptive-table{width:100%;border-collapse:collapse;font-size:13px}
    .adaptive-table th,.adaptive-table td{padding:10px 12px;border-bottom:1px solid var(--tg-line,#edf1f3);text-align:left}
    .adaptive-table th{background:var(--tg-surface-2,#f8fafb);color:var(--tg-text-muted,#475965);font-weight:650}
    .adaptive-badge{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600}
    .badge-remedial{background:#fff3e0;color:#b26a00}
    .badge-advanced{background:#e8f5e9;color:#2e7d32}
    .badge-pending{background:#f3f4f6;color:#4b5563}
    .badge-approved{background:#e0f2fe;color:#0369a1}
    .badge-dismissed{background:#fef2f2;color:#991b1b}
    .adaptive-reason{font-size:12px;color:var(--tg-text-muted,#556975);line-height:1.45;margin-top:4px}
    .adaptive-notice{padding:12px 14px;border-radius:9px;background:#f0f9ff;border:1px solid #bae6fd;color:#0369a1;font-size:13px;line-height:1.6}
    .adaptive-actions{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
    .adaptive-student-box{padding:18px;border-radius:12px;background:var(--tg-surface-2,#f8fafc);border:1px solid var(--tg-line,#e2e8f0);margin-top:12px}
    .adaptive-concept-list{display:grid;gap:8px;margin-top:10px}
    .adaptive-concept-item{display:flex;justify-content:space-between;align-items:center;padding:10px 14px;background:var(--tg-surface,#fff);border:1px solid var(--tg-line,#edf2f7);border-radius:8px}

    .adaptive-editor{border-color:var(--tg-accent,#38c98a)}
    .adaptive-form-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin:12px 0}
    .adaptive-form-grid .wide{grid-column:1/-1}
    .adaptive-form-grid textarea{min-height:70px}
    .adaptive-subcard{margin-top:16px;padding-top:14px;border-top:1px solid var(--tg-line,#edf1f3)}
    .adaptive-subcard h3{font-size:15px}
    .adaptive-pick-list{display:grid;gap:6px;max-height:280px;overflow-y:auto;margin-top:10px;padding:2px}
    .adaptive-page label.adaptive-pick-row{display:flex;flex-direction:row;align-items:center;gap:10px;margin:0;padding:8px 10px;border:1px solid var(--tg-line,#edf1f3);border-radius:8px;font-weight:500}
    .adaptive-page label.adaptive-pick-row input{flex:0 0 auto;min-height:0;width:18px;height:18px;margin:0}.adaptive-page label.adaptive-pick-row span{flex:1 1 auto;min-width:0}
    .adaptive-chosen-row{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;padding:8px 10px;border:1px solid var(--tg-line,#edf1f3);border-radius:8px;margin-top:6px;font-size:13px}
    .adaptive-node-row{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:8px;align-items:end;padding:10px;border:1px solid var(--tg-line,#edf1f3);border-radius:8px;margin-top:8px}
    .adaptive-missing{color:var(--adaptive-warn,#b42318);font-size:13px;line-height:1.6;margin:0}
    .adaptive-save-row{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin-top:18px}
    .adaptive-empty{display:grid;gap:10px;justify-items:start}.adaptive-empty[hidden]{display:none}
    @media(max-width:760px){.adaptive-card{padding:16px}.adaptive-table th,.adaptive-table td{padding:8px}}
  `;
  document.head?.append(style);

  const activeClasses = () => (Array.isArray(classes) ? classes.filter(item => item.active !== false) : []);
  const safeList = value => Array.isArray(value) ? value : [];

  function section(parent, title, description) {
    const box = card(parent, title);
    if (description) box.append(el('p', description, {className:'adaptive-help'}));
    return box;
  }

  function note(parent, message) {
    const box = el('div', message, {className:'adaptive-notice'});
    parent.append(box);
    return box;
  }

  const baseTeacherNav = teacherNavGroups;
  teacherNavGroups = function adaptiveTeacherNavGroups() {
    const groups = baseTeacherNav();
    const learn = groups.find(group => group.id === 'learn');
    if (learn && !learn.items.some(item => item.utility === 'adaptive-diagnostics')) {
      learn.items.push({
        utility: 'adaptive-diagnostics',
        label: '적응형 진단·학습 경로',
        description: '성취기준 기반 진단 및 맞춤형 배움 단계 검토'
      });
    }
    return groups;
  };

  const baseStudentNav = studentNavGroups;
  studentNavGroups = function adaptiveStudentNavGroups() {
    const groups = baseStudentNav();
    let records = groups.find(group => group.id === 'student-records');
    if (!records) {
      records = {id:'student-records', label:'내 기록·설정', items:[]};
      groups.push(records);
    }
    if (!records.items.some(item => item.utility === 'adaptive-diagnostics')) {
      records.items.push({
        utility: 'adaptive-diagnostics',
        label: '개인 배움 단계',
        description: '성취기준별 개념 다지기 및 다음 배움 활동'
      });
    }
    return groups;
  };

  const baseOpenPanel = openUtilityPanel;
  openUtilityPanel = async function openAdaptiveUtilityPanel(kind, group, label) {
    if (kind !== 'adaptive-diagnostics') return baseOpenPanel(kind, group, label);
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
    context.append(el('span', navContext.group), el('span', '/', {className:'context-separator'}),
                   el('strong', navContext.label));
    const content = el('div', null, {className:'utility-view adaptive-page'});
    add(root, context, content);
    try {
      if (role === 'student') await renderStudent(content);
      else await renderTeacher(content);
    } catch (error) {
      showError(error);
      empty(content, error.message || '적응형 진단 화면을 불러오지 못했습니다.');
    }
    renderPrimaryNav();
  };

  // ------------------------------------------------------------ Path editor
  // el(tag, text, props) treats its third argument as props, so a control can
  // never be passed as a child: build the label first, then append the control.
  function labelled(text, control, extraClass) {
    const label = el('label', text);
    if (extraClass) label.className = extraClass;
    label.append(control);
    return label;
  }

  const SUBJECTS = ['국어', '수학', '사회', '과학', '영어', '도덕', '실과', '체육', '음악', '미술',
                    '바른 생활', '슬기로운 생활', '즐거운 생활'];
  const GRADE_BANDS = ['초등 1~2학년', '초등 3~4학년', '초등 5~6학년'];
  const LIMITS = {title: 100, description: 500, standards: 20, problems: 30, nodes: 50};

  function emptyDraft() {
    return {title: '', subject: '', grade_band: '', description: '', standards: [],
            diagnostic_problem_ids: [], remedial_nodes: [], advanced_nodes: []};
  }

  function draftFromDetail(detail) {
    const d = detail || {};
    const nodes = list => safeList(list).map(n => ({
      standard_id: String(n.standard_id || ''), problem_id: String(n.problem_id || ''),
      title: String(n.title || ''), reason_template: String(n.reason_template || '')}));
    return {
      title: String(d.title || ''),
      subject: SUBJECTS.includes(d.subject) ? d.subject : '',
      grade_band: GRADE_BANDS.includes(d.grade_band) ? d.grade_band : '',
      description: String(d.description || ''),
      standards: safeList(d.standards).map(x => ({id: String(x.id), code: String(x.code || x.id), body: String(x.body || '')})),
      diagnostic_problem_ids: safeList(d.diagnostic_problem_ids).map(String),
      remedial_nodes: nodes(d.remedial_nodes),
      advanced_nodes: nodes(d.advanced_nodes),
    };
  }

  // Returns the plain-Korean sentences telling the teacher what is missing.
  function missingItems(draft) {
    const out = [];
    if (!String(draft.title || '').trim()) out.push('제목을 입력해 주세요.');
    else if (draft.title.trim().length > LIMITS.title) out.push('제목은 ' + LIMITS.title + '자 이하로 적어 주세요.');
    if (!SUBJECTS.includes(draft.subject)) out.push('교과를 골라 주세요.');
    if (String(draft.description || '').length > LIMITS.description) out.push('설명은 ' + LIMITS.description + '자 이하로 적어 주세요.');
    if (!draft.standards.length) out.push('성취기준을 1개 이상 연결해 주세요.');
    if (draft.standards.length > LIMITS.standards) out.push('성취기준은 ' + LIMITS.standards + '개까지 연결할 수 있습니다.');
    if (!draft.diagnostic_problem_ids.length) out.push('진단 문항을 1개 이상 골라 주세요.');
    if (draft.diagnostic_problem_ids.length > LIMITS.problems) out.push('진단 문항은 ' + LIMITS.problems + '개까지 고를 수 있습니다.');
    [['remedial_nodes', '보충'], ['advanced_nodes', '심화']].forEach(([key, name]) => {
      if (draft[key].length > LIMITS.nodes) out.push(name + ' 문항은 ' + LIMITS.nodes + '개까지 넣을 수 있습니다.');
      draft[key].forEach((n, i) => {
        if (!n.standard_id || !draft.standards.some(x => x.id === n.standard_id)) out.push(name + ' 문항 ' + (i + 1) + '번 줄의 성취기준을 골라 주세요.');
        if (!n.problem_id) out.push(name + ' 문항 ' + (i + 1) + '번 줄의 문항을 골라 주세요.');
      });
    });
    return out;
  }

  function buildPayload(draft, pathId, expectedRevision) {
    const nodes = list => list.map(n => ({
      standard_id: n.standard_id, problem_id: n.problem_id,
      title: (n.title || '').trim() || '맞춤 학습 과제', reason_template: (n.reason_template || '').trim()}));
    const payload = {
      title: draft.title.trim(), subject: draft.subject, grade_band: draft.grade_band,
      description: (draft.description || '').trim(),
      standards: draft.standards.map(x => ({id: x.id, code: x.code, body: x.body || ''})),
      diagnostic_problem_ids: draft.diagnostic_problem_ids.slice(),
      remedial_nodes: nodes(draft.remedial_nodes), advanced_nodes: nodes(draft.advanced_nodes),
    };
    if (pathId) { payload.path_id = pathId; payload.expected_revision = expectedRevision; }
    return payload;
  }

  globalThis.adaptivePathEditor = {SUBJECTS, GRADE_BANDS, LIMITS, emptyDraft, draftFromDetail, missingItems, buildPayload, labelled};

  async function loadProblemBank() {
    try {
      const rows = await api('problems');
      if (Array.isArray(rows)) return rows;
    } catch (e) { /* fall back to what the problem bank screen already loaded */ }
    return typeof problems !== 'undefined' && Array.isArray(problems) ? problems : [];
  }

  async function openPathEditor(host, detail, onSaved, onClose) {
    host.replaceChildren();
    const editing = !!detail;
    const draft = editing ? draftFromDetail(detail) : emptyDraft();
    const bank = await loadProblemBank();
    const problemLabel = id => {
      const p = bank.find(x => x.id === id);
      return p ? p.title + (p.subject ? ' · ' + p.subject : '') : '목록에 없는 문항';
    };

    let hasCurriculum = true;
    try {
      const rel = await api('curriculum');
      hasCurriculum = !(Array.isArray(rel?.releases) && !rel.releases.some(r => !r.archived));
    } catch (e) { hasCurriculum = true; }

    const box = card(host, editing ? '진단 경로 수정' : '진단 경로 만들기');
    box.classList.add('adaptive-editor');
    box.append(el('p', '학생에게 낼 진단 문항과 성취기준을 정하면, 결과에 따라 보충·심화 문항을 추천할 수 있습니다.', {className: 'adaptive-help'}));

    const missingBox = el('p', null, {className: 'adaptive-missing'});
    const refreshMissing = () => { missingBox.textContent = missingItems(draft).join(' '); };

    // --- basics
    const titleInput = el('input', null, {type: 'text', maxLength: LIMITS.title, value: draft.title, placeholder: '예: 분수의 덧셈 진단'});
    titleInput.oninput = () => { draft.title = titleInput.value; refreshMissing(); };
    const subjectSelect = el('select');
    option(subjectSelect, '', '교과 선택');
    SUBJECTS.forEach(v => option(subjectSelect, v, v));
    subjectSelect.value = draft.subject;
    subjectSelect.onchange = () => { draft.subject = subjectSelect.value; refreshMissing(); };
    const gradeSelect = el('select');
    option(gradeSelect, '', '선택 안 함');
    GRADE_BANDS.forEach(v => option(gradeSelect, v, v));
    gradeSelect.value = draft.grade_band;
    gradeSelect.onchange = () => { draft.grade_band = gradeSelect.value; };
    const descInput = el('textarea', null, {maxLength: LIMITS.description, value: draft.description, placeholder: '이 진단 경로를 언제 쓰는지 간단히 적어 두세요. (선택)'});
    descInput.oninput = () => { draft.description = descInput.value; refreshMissing(); };
    const grid = el('div', null, {className: 'adaptive-form-grid'});
    grid.append(labelled('제목 (필수, 100자 이하)', titleInput, 'wide'), labelled('교과', subjectSelect),
                labelled('학년군', gradeSelect), labelled('설명 (선택, 500자 이하)', descInput, 'wide'));
    box.append(grid);

    // --- standards
    const nodeHosts = {};
    const stdBox = el('div', null, {className: 'adaptive-subcard'});
    stdBox.append(el('h3', '성취기준 연결 (1~20개)'));
    const stdCount = el('p', null, {className: 'adaptive-help'});
    const chosenStd = el('div');
    const stdResults = el('div');
    const redrawNodes = () => { drawNodes('remedial_nodes'); drawNodes('advanced_nodes'); };
    function drawStandards() {
      chosenStd.replaceChildren();
      stdCount.textContent = draft.standards.length + '개 연결됨 (최대 ' + LIMITS.standards + '개)';
      if (!draft.standards.length) chosenStd.append(el('p', '아직 연결한 성취기준이 없습니다.', {className: 'muted'}));
      draft.standards.forEach(sd => {
        const row = el('div', null, {className: 'adaptive-chosen-row'});
        row.append(el('span', sd.code + (sd.body ? ' · ' + sd.body : '')),
          button('연결 해제', () => {
            draft.standards = draft.standards.filter(x => x.id !== sd.id);
            [...draft.remedial_nodes, ...draft.advanced_nodes].forEach(n => { if (n.standard_id === sd.id) n.standard_id = ''; });
            drawStandards(); redrawNodes(); refreshMissing();
          }, true));
        chosenStd.append(row);
      });
    }
    stdBox.append(stdCount, chosenStd);
    if (!hasCurriculum) {
      stdBox.append(el('p', '교육과정 자료가 없어 성취기준을 고를 수 없습니다.', {className: 'adaptive-missing'}),
        button('교육과정 자료 메뉴로 가기', () => render('curriculum'), true));
    } else {
      const stdQuery = el('input', null, {type: 'text', placeholder: '성취기준 코드나 내용으로 검색'});
      stdBox.append(labelled('성취기준 찾기', stdQuery));
      stdBox.append(button('성취기준 검색', async () => {
        const found = await api('curriculum?' + new URLSearchParams({query: stdQuery.value, subject: subjectSelect.value}));
        stdResults.replaceChildren();
        safeList(found.standards).forEach(sd => {
          const row = el('div', null, {className: 'adaptive-chosen-row'});
          row.append(el('span', sd.code + ' · ' + (sd.grade_band || '') + ' · ' + sd.body));
          if (sd.release?.review_status === 'unverified') {
            row.append(el('span', '검수 전 자료라 연결할 수 없습니다. 교육과정 자료 메뉴에서 먼저 확인해 주세요.', {className: 'adaptive-help'}));
          } else {
            row.append(button('이 기준 연결', () => {
              if (draft.standards.some(x => x.id === sd.id)) return;
              if (draft.standards.length >= LIMITS.standards) throw Error('성취기준은 최대 ' + LIMITS.standards + '개까지 연결할 수 있습니다.');
              draft.standards.push({id: sd.id, code: sd.code, body: sd.body || ''});
              drawStandards(); redrawNodes(); refreshMissing();
            }, true));
          }
          stdResults.append(row);
        });
        if (!found.total) stdResults.append(el('p', '검색 결과가 없습니다. 교과를 바꾸거나 검색어를 줄여 보세요.', {className: 'muted'}));
      }, true));
      stdBox.append(stdResults);
    }
    box.append(stdBox);

    // --- diagnostic problems
    const probBox = el('div', null, {className: 'adaptive-subcard'});
    probBox.append(el('h3', '진단 문항 고르기 (1~30개)'));
    const probCount = el('p', null, {className: 'adaptive-help'});
    const probFilter = el('input', null, {type: 'text', placeholder: '제목이나 교과로 걸러 보기'});
    const probList = el('div', null, {className: 'adaptive-pick-list'});
    const showProbCount = () => { probCount.textContent = draft.diagnostic_problem_ids.length + '개 선택됨 (최대 ' + LIMITS.problems + '개)'; };
    const drawProblems = () => {
      probList.replaceChildren();
      showProbCount();
      const q = probFilter.value.trim();
      const shown = bank.filter(p => !q || [p.title, p.subject].join(' ').includes(q));
      draft.diagnostic_problem_ids.filter(id => !bank.some(p => p.id === id)).forEach(id => {
        const row = el('div', null, {className: 'adaptive-chosen-row'});
        row.append(el('span', '목록에 없는 문항 (' + id.slice(0, 8) + ')'), button('선택 해제', () => {
          draft.diagnostic_problem_ids = draft.diagnostic_problem_ids.filter(x => x !== id); drawProblems(); refreshMissing();
        }, true));
        probList.append(row);
      });
      shown.forEach(p => {
        const check = el('input', null, {type: 'checkbox', checked: draft.diagnostic_problem_ids.includes(p.id)});
        check.onchange = () => {
          if (check.checked) {
            if (draft.diagnostic_problem_ids.length >= LIMITS.problems) { check.checked = false; showError(Error('진단 문항은 최대 ' + LIMITS.problems + '개까지 고를 수 있습니다.')); return; }
            draft.diagnostic_problem_ids.push(p.id);
          } else draft.diagnostic_problem_ids = draft.diagnostic_problem_ids.filter(x => x !== p.id);
          showProbCount();
          refreshMissing();
        };
        const row = el('label', null, {className: 'adaptive-pick-row'});
        row.append(check, el('span', problemLabel(p.id)));
        probList.append(row);
      });
      if (!bank.length) probList.append(el('p', '문제은행에 문제가 없습니다. 문제를 먼저 만들어 주세요.', {className: 'muted'}));
      else if (!shown.length) probList.append(el('p', '걸러 낸 결과가 없습니다.', {className: 'muted'}));
    };
    probFilter.oninput = drawProblems;
    probBox.append(probCount, labelled('문항 찾기', probFilter), probList);
    box.append(probBox);

    // --- remedial / advanced nodes
    function drawNodes(key) {
      const hostEl = nodeHosts[key];
      if (!hostEl) return;
      hostEl.replaceChildren();
      draft[key].forEach((n, index) => {
        const row = el('div', null, {className: 'adaptive-node-row'});
        const stdSel = el('select');
        option(stdSel, '', '성취기준 선택');
        draft.standards.forEach(sd => option(stdSel, sd.id, sd.code));
        stdSel.value = n.standard_id;
        stdSel.onchange = () => { n.standard_id = stdSel.value; refreshMissing(); };
        const probSel = el('select');
        option(probSel, '', '문항 선택');
        if (n.problem_id && !bank.some(p => p.id === n.problem_id)) option(probSel, n.problem_id, '목록에 없는 문항 (' + n.problem_id.slice(0, 8) + ')');
        bank.forEach(p => option(probSel, p.id, problemLabel(p.id)));
        probSel.value = n.problem_id;
        probSel.onchange = () => { n.problem_id = probSel.value; refreshMissing(); };
        const titleIn = el('input', null, {type: 'text', maxLength: 100, value: n.title, placeholder: '맞춤 학습 과제'});
        titleIn.oninput = () => { n.title = titleIn.value; };
        const reasonIn = el('input', null, {type: 'text', maxLength: 300, value: n.reason_template, placeholder: '추천 사유 (선택)'});
        reasonIn.oninput = () => { n.reason_template = reasonIn.value; };
        row.append(labelled('성취기준', stdSel), labelled('문항', probSel), labelled('제목', titleIn), labelled('추천 사유', reasonIn),
          button('이 줄 삭제', () => { draft[key].splice(index, 1); drawNodes(key); refreshMissing(); }, true));
        hostEl.append(row);
      });
    }
    function nodeSection(key, title, help) {
      const details = el('details', null, {className: 'adaptive-subcard'});
      details.open = draft[key].length > 0;
      details.append(el('summary', title), el('p', help, {className: 'adaptive-help'}));
      nodeHosts[key] = el('div');
      details.append(nodeHosts[key], button('줄 추가', () => {
        if (draft[key].length >= LIMITS.nodes) throw Error('최대 ' + LIMITS.nodes + '개까지 넣을 수 있습니다.');
        draft[key].push({standard_id: '', problem_id: '', title: '', reason_template: ''});
        drawNodes(key); refreshMissing();
      }, true));
      box.append(details);
      drawNodes(key);
    }
    nodeSection('remedial_nodes', '보충 문항 (선택)', '진단에서 어려워한 성취기준에 추천할 쉬운 문항입니다.');
    nodeSection('advanced_nodes', '심화 문항 (선택)', '진단을 잘 마친 학생에게 추천할 도전 문항입니다.');

    // --- save
    const saveRow = el('div', null, {className: 'adaptive-save-row'});
    saveRow.append(button(editing ? '수정 내용 저장' : '진단 경로 저장', async () => {
      const missing = missingItems(draft);
      refreshMissing();
      if (missing.length) return;
      const payload = buildPayload(draft, editing ? detail.id : '', detail?.revision);
      const saved = await api('adaptive-path-save', payload);
      await onSaved(saved);
    }), button('닫기', () => { host.replaceChildren(); if (onClose) onClose(); }, true), missingBox);
    box.append(saveRow);

    drawStandards(); drawProblems(); refreshMissing();
  }

  // ------------------------------------------------------------------ Teacher
  async function renderTeacher(root, selectPathId) {
    const rooms = activeClasses();
    if (!rooms.length) {
      const box = section(root, '학급이 없습니다', '학급을 먼저 만들고 학생을 등록해 주세요.');
      box.append(button('학급·학생 관리', () => render('classes'), true));
      return;
    }

    let paths = [];
    try {
      paths = await api('adaptive-paths');
    } catch (e) {
      paths = [];
    }

    const pickerBox = section(root, '학급 및 진단 경로 선택',
      '문항별 성취기준과 난이도 근거를 바탕으로 추천된 다음 학습 단계를 교사가 직접 검토하고 승인합니다.');
    const controls = el('div', null, {className:'adaptive-controls'});

    const roomSelect = el('select');
    rooms.forEach(r => option(roomSelect, r.id, r.name));
    if (classId && rooms.some(r => r.id === classId)) roomSelect.value = classId;

    const pathSelect = el('select');
    safeList(paths).forEach(p => option(pathSelect, p.id, p.title + ' (' + (p.subject || '일반') + ')'));
    if (!safeList(paths).length) { option(pathSelect, '', '아직 없음'); pathSelect.disabled = true; }
    if (selectPathId && safeList(paths).some(p => p.id === selectPathId)) pathSelect.value = selectPathId;

    controls.append(
      labelled('학급', roomSelect),
      labelled('진단 경로', pathSelect)
    );
    pickerBox.append(controls);

    const editorHost = el('div');
    const savedAndReload = async saved => {
      root.replaceChildren();
      await renderTeacher(root, saved?.id);
      notice('진단 경로를 저장했습니다.');
    };
    const pathButtons = el('div', null, {className:'adaptive-actions', style:'margin-top:12px;'});
    const hasPaths = safeList(paths).length > 0;
    let emptyBox = null;
    const editorOpened = open => { if (emptyBox) emptyBox.hidden = open; };
    const openCreate = async () => { await openPathEditor(editorHost, null, savedAndReload, () => editorOpened(false)); editorOpened(true); };
    pathButtons.append(button('진단 경로 만들기', openCreate, hasPaths));
    if (hasPaths) {
      pathButtons.append(button('선택한 경로 수정', async () => {
        const detail = await api('adaptive-path-detail?path_id=' + encodeURIComponent(pathSelect.value));
        await openPathEditor(editorHost, detail, savedAndReload, () => editorOpened(false));
      }, true));
    }
    pickerBox.append(pathButtons);
    root.append(editorHost);

    if (!hasPaths) {
      emptyBox = card(root, '아직 진단 경로가 없습니다');
      emptyBox.classList.add('adaptive-card', 'adaptive-empty');
      emptyBox.append(
        el('p', '진단 경로를 만들면 학급에 배정할 수 있습니다.', {className:'adaptive-help'}),
        button('진단 경로 만들기', openCreate));
      return;
    }

    const mainCard = section(root, '진단 현황 및 추천 검토',
      '학생 진단 결과에 따른 추천 사유가 투명하게 제공됩니다. 교사가 확인 후 [승인]해야 학생에게 개별 과제가 배정됩니다.');

    const topBtns = el('div', null, {className:'adaptive-actions', style:'margin-bottom:12px;'});
    topBtns.append(button('학생 응답 동기화 및 추천 새로고침', async () => {
      try {
        const res = await api('adaptive-path-sync', {
          class_id: roomSelect.value,
          path_id: pathSelect.value,
        });
        notice(res.synced_students + '명의 학생 진단 결과를 동기화했습니다.');
        await loadState();
      } catch (err) { showError(err); }
    }, true));

    topBtns.append(button('학급에 진단 시작 (진단 문항 배포)', async () => {
      if (!await appConfirm('선택한 학급 학생들에게 이 진단 경로의 평가 문항을 배정할까요?', { okLabel: '배정하기' })) return;
      try {
        const res = await api('adaptive-path-launch', {
          class_id: roomSelect.value,
          path_id: pathSelect.value,
        });
        notice(res.student_count + '명에게 진단 문항을 배정했습니다.');
        await loadState();
      } catch (err) { showError(err); }
    }));
    mainCard.append(topBtns);

    const tableWrap = el('div', null, {className:'adaptive-table-wrap'});
    mainCard.append(tableWrap);

    async function loadState() {
      tableWrap.replaceChildren();
      const cId = roomSelect.value;
      const pId = pathSelect.value;
      if (!cId || !pId) return;

      let state;
      try {
        state = await api('adaptive-path-state?class_id=' + encodeURIComponent(cId) + '&path_id=' + encodeURIComponent(pId));
      } catch (err) {
        tableWrap.append(el('p', err.message || '진단 현황을 불러오지 못했습니다.'));
        return;
      }

      const students = safeList(state.students);
      if (!students.length) {
        tableWrap.append(el('p', '아직 진단이 배정되지 않았거나 학생 기록이 없습니다. 위 [진단 시작] 버튼을 눌러주세요.'));
        return;
      }

      const table = el('table', null, {className:'adaptive-table'});
      const thead = el('thead');
      thead.innerHTML = `
        <tr>
          <th>번호·이름</th>
          <th>진단 진행</th>
          <th>성취기준 관찰 근거</th>
          <th>추천 배움 단계 및 사유</th>
          <th>교사 승인 상태</th>
          <th>작업</th>
        </tr>
      `;
      table.append(thead);

      const tbody = el('tbody');
      students.forEach(st => {
        const tr = el('tr');

        // Student name
        const tdName = el('td', (st.student_number ? st.student_number + '번 ' : '') + st.student_name);
        tr.append(tdName);

        // Diagnostic progress
        const diagStatusLabel = st.status === 'diagnostic_completed' ? '진단 완료' :
                                (st.status === 'path_assigned' ? '맞춤 배움 배정됨' : '진단 응답 중');
        tr.append(el('td', diagStatusLabel));

        // Evidence
        const tdEvidence = el('td');
        const evMap = st.standards_evidence || {};
        const evKeys = Object.keys(evMap);
        if (evKeys.length) {
          evKeys.forEach(k => {
            const ev = evMap[k];
            const evText = `[${ev.code}] ${ev.correct_count}/${ev.items_count} 정답` + (ev.need_help ? ' (도움요청 □)' : '');
            tdEvidence.append(el('div', evText));
          });
        } else {
          tdEvidence.append(el('span', '응답 대기', {style:'color:var(--tg-text-muted,#8a979f);'}));
        }
        tr.append(tdEvidence);

        // Recommendation
        const tdRec = el('td');
        const rec = st.recommendation;
        if (rec) {
          const badgeClass = rec.target_type === 'advanced' ? 'badge-advanced' : 'badge-remedial';
          const badgeText = rec.target_type === 'advanced' ? '심화 탐구' : '개념 보충';
          tdRec.append(el('span', badgeText, {className: 'adaptive-badge ' + badgeClass}));
          tdRec.append(el('div', rec.suggested_title, {style:'font-weight:600;margin-top:2px;'}));
          tdRec.append(el('div', rec.reason, {className:'adaptive-reason'}));
        } else {
          tdRec.append(el('span', '진단 후 산출 예정', {style:'color:var(--tg-text-muted,#8a979f);'}));
        }
        tr.append(tdRec);

        // Teacher decision
        const tdDecision = el('td');
        const dec = st.teacher_decision || {};
        const decStatus = dec.status || 'pending';
        let decLabel = '검토 대기';
        let decBadge = 'badge-pending';
        if (decStatus === 'approved') { decLabel = '승인 완료'; decBadge = 'badge-approved'; }
        else if (decStatus === 'modified') { decLabel = '수정 승인'; decBadge = 'badge-approved'; }
        else if (decStatus === 'dismissed') { decLabel = '제외/해제'; decBadge = 'badge-dismissed'; }

        tdDecision.append(el('span', decLabel, {className: 'adaptive-badge ' + decBadge}));
        if (dec.teacher_note) {
          tdDecision.append(el('div', '메모: ' + dec.teacher_note, {className:'adaptive-reason'}));
        }
        tr.append(tdDecision);

        // Action buttons
        const tdActions = el('td');
        const actBox = el('div', null, {className:'adaptive-actions'});

        if (rec && decStatus === 'pending') {
          actBox.append(button('승인', async () => {
            const noteInput = await appPrompt('학생에게 남길 배움 안내 메모 (선택):', { value: '차근차근 배움 과제를 해결해 보세요.', okLabel: '승인하기' });
            if (noteInput === null) return;
            try {
              await api('adaptive-path-decide', {
                class_id: cId,
                path_id: pId,
                student_id: st.student_id,
                decision: 'approve',
                teacher_note: noteInput,
                expected_revision: st.revision,
              });
              notice(st.student_name + ' 학생의 추천 과제를 승인·배정했습니다.');
              await loadState();
            } catch (err) { showError(err); }
          }, true));

          actBox.append(button('해제', async () => {
            if (!await appConfirm(st.student_name + ' 학생의 개별 과제 배정을 제외할까요?', { okLabel: '제외하기', danger: true })) return;
            try {
              await api('adaptive-path-decide', {
                class_id: cId,
                path_id: pId,
                student_id: st.student_id,
                decision: 'dismiss',
                teacher_note: '대면 지도 대체',
                expected_revision: st.revision,
              });
              notice('배정을 제외했습니다.');
              await loadState();
            } catch (err) { showError(err); }
          }));
        } else if (decStatus === 'approved' || decStatus === 'modified') {
          actBox.append(el('span', '배정 완료', {style:'color:#0284c7;font-size:12px;'}));
        } else {
          actBox.append(el('span', '—', {style:'color:var(--tg-text-muted,#8a979f);'}));
        }
        tdActions.append(actBox);
        tr.append(tdActions);

        tbody.append(tr);
      });
      table.append(tbody);
      tableWrap.append(table);
    }

    roomSelect.addEventListener('change', loadState);
    pathSelect.addEventListener('change', loadState);
    await loadState();
  }

  // ------------------------------------------------------------------ Student
  async function renderStudent(root) {
    const rooms = activeClasses();
    const chosen = rooms.some(room => room.id === classId) ? classId : rooms[0]?.id;
    if (!chosen) {
      section(root, '학급 정보가 없습니다', '선생님께 학급 등록을 확인해 주세요.').append(
        button('과제 목록', () => render('student-home'), true));
      return;
    }

    let paths = [];
    try { paths = await api('adaptive-paths'); } catch (e) { paths = []; }

    const chosenPathId = paths[0]?.id;
    if (!chosenPathId) {
      section(root, '진행 중인 진단 경로가 없습니다', '선생님이 진단 경로를 배정하면 이곳에 표시됩니다.').append(
        button('과제 목록', () => render('student-home'), true));
      return;
    }

    let state;
    try {
      state = await api('adaptive-path-state?class_id=' + encodeURIComponent(chosen) + '&path_id=' + encodeURIComponent(chosenPathId));
    } catch (err) {
      showError(err);
      empty(root, err.message || '배움 단계 정보를 불러오지 못했습니다.');
      return;
    }

    const box = section(root, state.path_title || '나의 맞춤 배움 단계',
      '성취기준별 개념 이해 현황과 선생님이 승인한 다음 배움 활동을 확인합니다.');

    // Next activity card
    const next = state.next_activity || {};
    const studentBox = el('div', null, {className:'adaptive-student-box'});
    const statusHead = el('h3', next.status === 'ready' ? '다음에 해결할 배움 과제' : '배움 진행 상황');
    const msg = el('p', next.message || '', {style:'line-height:1.6;color:#334155;'});
    studentBox.append(statusHead, msg);

    if (next.status === 'ready') {
      if (next.title) {
        studentBox.append(el('div', '과제명: ' + next.title, {style:'font-weight:650;margin-top:8px;font-size:15px;color:#0369a1;'}));
      }
      if (next.teacher_note) {
        studentBox.append(el('div', '선생님 말씀: ' + next.teacher_note, {style:'margin-top:6px;font-size:13px;color:var(--tg-text-muted,#475569);'}));
      }
      studentBox.append(button('과제 하러 가기', () => render('student-home'), true));
    } else {
      studentBox.append(button('과제 목록으로 이동', () => render('student-home'), true));
    }
    box.append(studentBox);

    // Concept-based formative view (zero ranking, zero percentiles)
    const concepts = safeList(state.concept_progress);
    if (concepts.length) {
      const conceptCard = section(root, '성취기준별 개념 다지기', '어떤 배움 내용을 잘 이해하고 있는지 스스로 점검해 보세요.');
      const listDiv = el('div', null, {className:'adaptive-concept-list'});
      concepts.forEach(c => {
        const item = el('div', null, {className:'adaptive-concept-item'});
        item.append(el('strong', c.concept_code));
        item.append(el('span', c.status_label, {style:'color:#0284c7;font-size:12px;font-weight:600;'}));
        listDiv.append(item);
      });
      conceptCard.append(listDiv);
    }

    note(root, '이 화면은 나의 배움 진행을 돕기 위한 화면입니다. 다른 친구와 비교하거나 줄을 세우지 않으며, 오직 나의 성장을 위해 쓰입니다.');
  }
})();
