'use strict';
// B16 Visual Interactive Materials & Quest Authoring UI (E08, E12).
// Visual branching card editor, class assignment, free library clone, and student quest playback.
(() => {
  if (typeof teacherNavGroups !== 'function' || typeof studentNavGroups !== 'function'
      || typeof openUtilityPanel !== 'function') return;

  const style = document.createElement('style');
  style.textContent = `
    .quest-page{display:grid;gap:18px}
    .quest-controls{display:flex;align-items:end;gap:12px;flex-wrap:wrap}
    .quest-nodes-grid{display:grid;grid-template-columns:repeat(auto-fill, minmax(min(280px, 100%), 1fr));gap:16px;margin-top:14px}
    .quest-nodes-section{display:grid;gap:12px;margin-top:10px}
    .quest-node-box{min-width:0;overflow-wrap:anywhere;padding:14px;border:2px solid var(--tg-line);border-radius:var(--tg-radius-sm);background:var(--tg-surface-2);color:var(--tg-text);position:relative}
    .quest-node-start{border-color:var(--tg-accent);background:color-mix(in srgb, var(--tg-accent) 14%, var(--tg-surface))}
    .quest-node-terminal{border-color:var(--chart-done);background:color-mix(in srgb, var(--chart-done) 14%, var(--tg-surface))}
    .quest-badge{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600}
    .quest-badge-start{background:var(--tg-accent);color:var(--tg-on-accent)}
    .quest-badge-end{background:var(--chart-done);color:var(--tg-on-accent)}
    .quest-badge-id{background:var(--tg-surface-2);color:var(--tg-text-muted);border:1px solid var(--tg-line)}
    .quest-row{display:flex;justify-content:space-between;align-items:center;background:var(--tg-surface)}
    .quest-badges{display:flex;gap:6px;margin-bottom:6px}
    .quest-node-body{margin:6px 0;max-height:60px;overflow:hidden}
    .quest-choices-list{display:grid;gap:8px;margin-top:10px}
    .quest-choice-item{padding:8px 10px;background:var(--tg-surface);border:1px solid var(--tg-line);border-radius:8px;font-size:13px;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap}
    .quest-choice-correct{border-left:4px solid var(--chart-done)}
    .quest-choice-branch{font-size:11px;color:var(--tg-text-muted)}
    .quest-actions{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:12px}
    .quest-actions-end{justify-content:flex-end}
    .quest-list{display:grid;gap:12px;margin-top:12px}
    .quest-modal{position:fixed;inset:0;background:color-mix(in srgb, var(--tg-text) 50%, transparent);display:flex;align-items:center;justify-content:center;z-index:9999;padding:16px}
    .quest-modal-box{background:var(--tg-surface);color:var(--tg-text);border:1px solid var(--tg-line);border-radius:var(--tg-radius);padding:24px;width:100%;display:grid;gap:14px}
    .quest-modal-box.wide{max-width:850px;max-height:90vh;overflow-y:auto}
    .quest-modal-box.narrow{max-width:480px}
    .quest-modal-box{box-sizing:border-box;min-width:0}
    .quest-modal-box input,.quest-modal-box select,.quest-modal-box textarea{min-height:44px;width:100%;max-width:100%;box-sizing:border-box;border:1px solid var(--tg-line);border-radius:8px;padding:8px 10px;font:inherit;background:var(--tg-surface);color:var(--tg-text)}
    .quest-modal-box input[type=checkbox]{width:24px;height:24px;min-height:0;padding:0;flex:none}
    .quest-modal-box button{min-height:44px}
    .quest-modal-box [hidden]{display:none !important}
    .quest-modal-box .quest-check{flex-direction:row;align-items:center;gap:10px;min-height:44px}
    .quest-editor-form{display:grid;gap:12px;min-width:0}
    .quest-node-editing{grid-column:1 / -1}
    .quest-choice-edit{display:grid;gap:10px;padding:12px;border:1px solid var(--tg-line);border-radius:8px;background:var(--tg-surface)}
    .quest-alert:empty{display:none}
    .quest-info{color:var(--tg-text-muted)}
    .quest-code-input{width:220px}
    .quest-error{color:var(--tg-danger)}
    .quest-player-area{margin-top:16px}
    .quest-player-card{padding:24px;border:2px solid var(--tg-accent);border-radius:var(--tg-radius);background:var(--tg-surface);color:var(--tg-text);box-shadow:var(--tg-shadow);max-width:700px;margin:0 auto}
    .quest-player-title{font-size:20px;font-weight:700;color:var(--tg-text);margin-bottom:12px}
    .quest-player-body{font-size:16px;line-height:1.75;color:var(--tg-text);margin-bottom:20px;white-space:pre-wrap}
    .quest-player-choices{display:grid;gap:12px}
    .quest-player-choice-btn{min-height:52px;padding:14px 18px;border:2px solid var(--tg-line);border-radius:var(--tg-radius-sm);background:var(--tg-surface-2);font-size:15px;font-weight:600;color:var(--tg-text);text-align:left;cursor:pointer;transition:all 0.15s ease}
    .quest-player-choice-btn:hover,.quest-player-choice-btn:focus{border-color:var(--tg-accent);background:var(--tg-accent-soft);outline:none}
    .quest-feedback-box{padding:14px 18px;border-radius:var(--tg-radius-sm);margin-top:16px;font-size:14px;line-height:1.6}
    .quest-feedback-correct{background:var(--tg-accent-soft);border:1px solid var(--tg-accent);color:var(--tg-accent-text)}
    .quest-feedback-incorrect{background:var(--tg-warning-soft);border:1px solid var(--tg-warning);color:var(--tg-warning)}
    .quest-run-head{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
    .quest-closed-badge{display:inline-block;margin-left:8px;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600;background:var(--tg-surface-2);color:var(--tg-text-muted);border:1px solid var(--tg-line)}
    .quest-progress{margin-top:10px;overflow-x:auto}
    .quest-progress table{width:100%;border-collapse:collapse;font-size:13px}
    .quest-progress th,.quest-progress td{padding:6px 8px;border-bottom:1px solid var(--tg-line);text-align:left}
    .quest-student-card{display:grid;gap:6px}
    .quest-back{margin-bottom:12px}
    @media(max-width:760px){.quest-player-card{padding:18px}.quest-modal-box{padding:16px}}
  `;
  document.head?.append(style);

  const activeClasses = () => (Array.isArray(classes) ? classes.filter(item => item.active !== false) : []);
  const safeList = value => Array.isArray(value) ? value : [];
  const parsedDate = value => { const d = value ? new Date(value) : null; return d && Number.isFinite(d.getTime()) ? d : null; };
  const dateText = value => { const d = parsedDate(value); return d ? d.toLocaleDateString('ko-KR') : ''; };
  const dateTimeText = value => { const d = parsedDate(value); return d ? d.toLocaleString('ko-KR') : '—'; };

  function note(parent, message) {
    const box = el('div', message, {className:'utility-notice'});
    parent.append(box);
    return box;
  }

  const baseStudentNav = studentNavGroups;
  studentNavGroups = function interactiveStudentNavGroups() {
    const groups = baseStudentNav();
    let records = groups.find(group => group.id === 'student-records');
    if (!records) {
      records = {id:'student-records', label:'내 기록·설정', items:[]};
      groups.push(records);
    }
    if (!records.items.some(item => item.utility === 'interactive-materials')) {
      records.items.push({
        utility: 'interactive-materials',
        label: '인터랙티브 퀘스트 탐구',
        description: '카드와 선택지를 따라가는 분기형 탐구 활동'
      });
    }
    return groups;
  };

  const baseOpenPanel = openUtilityPanel;
  openUtilityPanel = async function openInteractiveUtilityPanel(kind, group, label) {
    if (kind !== 'interactive-materials') return baseOpenPanel(kind, group, label);
    try { await leaveCurrentView(); } catch (error) { showError(error); return; }
    const content = mountUtilityShell(group, label, {className: 'quest-page'});
    if (!content) return;
    try {
      if (role === 'student') await renderStudent(content);
      else {
        await renderTeacher(content);
        const stop = watchClassChange(content, () => openUtilityPanel(kind, group, label));
        const own = cleanup; cleanup = () => { stop(); own(); };
      }
    } catch (error) {
      showError(error);
      empty(content, error.message || '퀘스트 화면을 불러오지 못했습니다.');
    }
    renderPrimaryNav();
  };

  // ------------------------------------------------------------------ Quest card editor (MENU-M11 part b)
  const GRADE_BANDS = ['공통', '1~2학년군', '3~4학년군', '5~6학년군'];
  const MAX_CARDS = 30;
  const MAX_CHOICES = 6;
  const cloneJson = value => JSON.parse(JSON.stringify(value));

  // A new quest starts as two cards: a start card and a last card.
  const startCards = () => [
    {id: 'n1', title: '첫 카드', body: '', choices: [
      {id: 'c1', text: '다음으로', is_correct: true, next_node_id: 'n2', feedback: ''}
    ], hint_node_id: null, is_terminal: false},
    {id: 'n2', title: '마지막 카드', body: '잘했어요! 퀘스트를 마쳤습니다.', choices: [], hint_node_id: null, is_terminal: true}
  ];
  // The old built-in sample, kept behind a button.
  const exampleCards = () => [
    {id: 'n1', title: '시작 미션: 상황 관찰', body: '햇볕 아래 둔 물컵의 수면 높이가 줄어들었습니다. 물은 어디로 갔을까요?', choices: [
      {id: 'c1', text: '공기 중으로 날아갔다 (증발)', is_correct: true, next_node_id: 'n2', feedback: '정답입니다! 물이 눈에 보이지 않는 수증기로 변했습니다.'},
      {id: 'c2', text: '컵 바닥으로 스며들었다', is_correct: false, next_node_id: 'h1', feedback: '유리컵은 물이 통과할 수 없습니다. 힌트를 확인해 보세요.'}
    ], hint_node_id: 'h1', is_terminal: false},
    {id: 'h1', title: '힌트 카드: 컵 관찰', body: '유리컵 바닥을 손으로 만져보세요. 젖어 있나요? 물은 컵 밖 공기 중으로 흩어집니다.', choices: [
      {id: 'c3', text: '다시 관찰하러 가기', is_correct: true, next_node_id: 'n1', feedback: '좋아요! 다시 선택해 보세요.'}
    ], hint_node_id: null, is_terminal: false},
    {id: 'n2', title: '최종 미션: 탐구 성공', body: '축하합니다! 증발 현상을 바르게 이해하고 퀘스트를 완료했습니다.', choices: [], hint_node_id: null, is_terminal: true}
  ];

  function freeId(prefix, used) {
    let i = used.size + 1;
    while (used.has(prefix + i)) i += 1;
    return prefix + i;
  }

  function normalizeCard(raw) {
    const node = {
      id: String(raw.id),
      title: String(raw.title || ''),
      body: String(raw.body || ''),
      choices: safeList(raw.choices).map(c => ({
        id: c.id ? String(c.id) : '',
        text: String(c.text || ''),
        is_correct: !!c.is_correct,
        next_node_id: c.next_node_id || null,
        feedback: String(c.feedback || '')
      })),
      hint_node_id: raw.hint_node_id || null,
      is_terminal: !!raw.is_terminal
    };
    if (raw.problem_id) node.problem_id = raw.problem_id;
    return node;
  }

  // Where a student can go from a card.
  function cardExits(node) {
    if (node.is_terminal) return [];
    // Same rule as the server: a right answer goes to its card; a wrong one goes to the hint card, else to its own card.
    const exits = node.choices.filter(c => c.is_correct && c.next_node_id).map(c => c.next_node_id);
    const wrong = node.choices.filter(c => !c.is_correct);
    if (wrong.length) {
      if (node.hint_node_id) exits.push(node.hint_node_id);
      else wrong.forEach(c => { if (c.next_node_id) exits.push(c.next_node_id); });
    }
    return exits;
  }

  function reachableCards(cards, startId) {
    const byId = new Map(cards.map(n => [n.id, n]));
    const seen = new Set();
    const queue = [startId];
    while (queue.length) {
      const id = queue.shift();
      if (seen.has(id) || !byId.has(id)) continue;
      seen.add(id);
      cardExits(byId.get(id)).forEach(next => queue.push(next));
    }
    return seen;
  }

  // The first thing that stops a quest from being saved: {text, nodeId?} or null.
  function findQuestProblem(cards, startId) {
    const number = n => cards.indexOf(n) + 1;
    for (const n of cards) {
      if (!n.title.trim()) return {text: `카드 ${number(n)}의 제목을 적어 주세요.`, nodeId: n.id};
    }
    for (const n of cards) {
      if (n.is_terminal) continue;
      if (n.choices.some(c => !c.text.trim())) return {text: `카드 ${number(n)}의 선택지 글을 적어 주세요.`, nodeId: n.id};
    }
    if (!cards.some(n => n.is_terminal)) return {text: '마지막 카드가 하나는 있어야 학생이 끝낼 수 있어요.'};
    for (const n of cards) {
      if (!n.is_terminal && !n.choices.length) return {text: `카드 ${number(n)}에 선택지가 없어 학생이 넘어갈 수 없어요.`, nodeId: n.id};
    }
    const seen = reachableCards(cards, startId);
    if (!cards.some(n => n.is_terminal && seen.has(n.id))) return {text: '시작 카드에서 마지막 카드까지 가는 길이 없어요.'};
    return null;
  }

  async function openQuestEditor(materialId, onSaved) {
    const modal = el('div', null, {className:'quest-modal'});
    const box = el('div', null, {className:'quest-modal-box wide'});
    modal.append(box);
    box.append(el('h2', materialId ? '퀘스트 편집' : '새 퀘스트 제작'));

    let data = {
      title: '', subject: '과학', grade_band: '3~4학년군', description: '',
      start_node_id: 'n1', nodes: startCards(), revision: 0
    };
    if (materialId) {
      try {
        data = await api('interactive-material-detail?material_id=' + encodeURIComponent(materialId));
      } catch (err) {
        showError(err);
        return;
      }
    }
    data.nodes = safeList(data.nodes).map(normalizeCard);
    const usedChoiceIds = new Set();
    data.nodes.forEach(n => n.choices.forEach(c => { if (c.id) usedChoiceIds.add(c.id); }));
    data.nodes.forEach(n => n.choices.forEach(c => {
      if (!c.id) { c.id = freeId('c', usedChoiceIds); usedChoiceIds.add(c.id); }
    }));
    if (!data.nodes.some(n => n.id === data.start_node_id) && data.nodes.length) data.start_node_id = data.nodes[0].id;
    const savedBand = data.grade_band || '공통';

    const titleInput = el('input', null, {value: data.title || '', maxLength: 100, placeholder:'예: 초등 과학 - 증발 탐구 퀘스트'});
    const subjectInput = el('input', null, {value: data.subject || '과학', maxLength: 50});
    const subjectListId = 'material-subject-options';
    subjectInput.setAttribute('list', subjectListId);
    const subjectList = el('datalist', null, {id: subjectListId});
    SUBJECT_OPTIONS.forEach(name => subjectList.append(el('option', null, {value: name})));
    const gradeSelect = el('select', null);
    (GRADE_BANDS.includes(savedBand) ? GRADE_BANDS : GRADE_BANDS.concat(savedBand))
      .forEach(name => gradeSelect.append(el('option', name, {value: name})));
    gradeSelect.value = savedBand;
    const descInput = el('textarea', null, {value: data.description || '', rows: 2, maxLength: 500, placeholder:'탐구 상황과 목표 설명'});

    if (materialId) {
      box.append(el('p', '이미 학급에 낸 퀘스트는 바뀌지 않습니다. 고친 내용을 쓰려면 다시 내 주세요.', {className:'utility-help'}));
    }
    box.append(labelled('자료 제목', titleInput));
    box.append(labelled('교과', subjectInput));
    box.append(subjectList);
    box.append(labelled('학년군', gradeSelect));
    box.append(labelled('자료 설명', descInput));

    const nodesSection = el('div', null, {className:'quest-nodes-section'});
    nodesSection.append(el('h3', `카드 및 분기 구성 (최대 ${MAX_CARDS}장)`));
    const nodesContainer = el('div', null, {className:'quest-nodes-grid'});
    nodesSection.append(nodesContainer);
    const cardTools = el('div', null, {className:'quest-actions'});
    const limitNote = el('span', '', {className:'utility-help'});
    nodesSection.append(cardTools);
    box.append(nodesSection);

    const alertBox = el('div', '', {className:'quest-alert'});
    alertBox.setAttribute('role', 'alert');
    function say(text, isError = true) {
      alertBox.textContent = text;
      alertBox.className = 'quest-alert ' + (isError ? 'quest-error' : 'quest-info');
      if (text && alertBox.scrollIntoView) alertBox.scrollIntoView({block: 'nearest'});
    }

    // The card whose fields are open: {id, snapshot} and the live controls of the current drawing.
    let editor = null;
    let fields = null;
    const numberOf = n => data.nodes.indexOf(n) + 1;
    const labelOf = n => `카드 ${numberOf(n)} · ${n.title.trim() || '제목 없음'}`;
    const cardById = id => data.nodes.find(n => n.id === id);
    const stateKey = () => JSON.stringify([titleInput.value, subjectInput.value, gradeSelect.value,
      descInput.value, data.start_node_id, data.nodes]);

    // Copy what is typed in the open card back into the card.
    function commitEditor() {
      if (!fields) return;
      const n = fields.node;
      n.title = fields.title.value;
      n.body = fields.body.value;
      n.is_terminal = !!fields.term.checked;
      n.hint_node_id = fields.hint.value || null;
      n.choices = fields.rows.map(r => ({
        id: r.choice.id,
        text: r.text.value,
        is_correct: !!r.correct.checked,
        next_node_id: r.next.value || null,
        feedback: r.feedback.value
      }));
    }
    function openEditor(n) {
      if (editor && editor.id === n.id) return;
      commitEditor();
      editor = {id: n.id, snapshot: cloneJson(n)};
    }
    const initialKey = stateKey();
    function isDirty() { commitEditor(); return stateKey() !== initialKey; }

    function cardSelect(selected, exceptId, noneLabel) {
      const select = el('select', null);
      select.append(el('option', noneLabel, {value: ''}));
      data.nodes.filter(n => n.id !== exceptId).forEach(n => select.append(el('option', labelOf(n), {value: n.id})));
      select.value = selected && cardById(selected) ? selected : '';
      return select;
    }
    function checkField(text, checked) {
      const input = el('input', null, {type: 'checkbox', checked: !!checked});
      const wrap = labelled(text, input);
      wrap.classList.add('quest-check');
      return {input, wrap};
    }

    function summaryCard(n) {
      const isStart = n.id === data.start_node_id;
      const node = el('div', null, {
        className: 'quest-node-box ' + (isStart ? 'quest-node-start' : (n.is_terminal ? 'quest-node-terminal' : ''))
      });
      const badges = el('div', null, {className:'quest-badges'});
      badges.append(el('span', `카드 ${numberOf(n)}`, {className:'quest-badge quest-badge-id'}));
      if (isStart) badges.append(el('span', '시작 카드', {className:'quest-badge quest-badge-start'}));
      if (n.is_terminal) badges.append(el('span', '마지막 카드', {className:'quest-badge quest-badge-end'}));
      node.append(badges, el('strong', n.title.trim() || '제목 없음'));
      if (n.body) node.append(el('p', n.body, {className:'utility-help quest-node-body'}));
      if (!n.is_terminal) {
        const list = el('div', null, {className:'quest-choices-list'});
        n.choices.forEach(c => {
          const target = c.next_node_id && cardById(c.next_node_id);
          const item = el('div', null, {className: 'quest-choice-item ' + (c.is_correct ? 'quest-choice-correct' : '')});
          item.append(el('span', c.text || '(글 없음)'),
                      el('span', target ? `→ ${labelOf(target)}` : '→ 이 카드에 머묾', {className:'quest-choice-branch'}));
          list.append(item);
        });
        const hint = n.hint_node_id && cardById(n.hint_node_id);
        if (hint) list.append(el('div', `틀리면 → ${labelOf(hint)}`, {className:'quest-choice-branch'}));
        node.append(list);
      }
      const actions = el('div', null, {className:'quest-actions'});
      actions.append(button('고치기', () => { openEditor(n); renderNodes(); }, true));
      if (!isStart) {
        actions.append(button('시작 카드로 지정', () => { commitEditor(); data.start_node_id = n.id; renderNodes(); }, true));
        actions.append(button('지우기', () => removeCard(n), true));
      }
      node.append(actions);
      return node;
    }

    function editCard(n) {
      const isStart = n.id === data.start_node_id;
      const node = el('div', null, {className: 'quest-node-box quest-node-editing' + (isStart ? ' quest-node-start' : '')});
      const badges = el('div', null, {className:'quest-badges'});
      badges.append(el('span', `카드 ${numberOf(n)}`, {className:'quest-badge quest-badge-id'}));
      if (isStart) badges.append(el('span', '시작 카드', {className:'quest-badge quest-badge-start'}));
      node.append(badges);

      const f = {node: n, rows: []};
      const form = el('div', null, {className:'quest-editor-form'});
      f.title = el('input', null, {value: n.title, maxLength: 100});
      f.body = el('textarea', null, {value: n.body, rows: 5, maxLength: 2000});
      const term = checkField('마지막 카드로 쓰기', n.is_terminal);
      f.term = term.input;
      form.append(labelled('카드 제목', f.title), labelled('카드 본문', f.body), term.wrap);

      const rest = el('div', null, {className:'quest-editor-form'});
      f.hint = cardSelect(n.hint_node_id, n.id, '없음');
      rest.append(labelled('틀렸을 때 보여 줄 힌트 카드', f.hint));
      rest.append(el('p', '정답을 고르면 \'이동할 카드\'로, 틀린 답을 고르면 힌트 카드(없으면 이동할 카드)로 갑니다.', {className:'utility-help'}));
      const rows = el('div', null, {className:'quest-editor-form'});
      n.choices.forEach((c, index) => {
        const row = el('div', null, {className:'quest-choice-edit'});
        const r = {choice: c};
        r.text = el('input', null, {value: c.text, maxLength: 200});
        const correct = checkField('정답', c.is_correct);
        r.correct = correct.input;
        r.next = cardSelect(c.next_node_id, n.id, '이 카드에 머묾');
        r.feedback = el('input', null, {value: c.feedback, maxLength: 300});
        row.append(labelled('선택지 글', r.text), correct.wrap, labelled('고르면 이동할 카드', r.next),
                   labelled('골랐을 때 보여 줄 말', r.feedback),
                   button('선택지 지우기', () => { commitEditor(); n.choices.splice(index, 1); renderNodes(); }, true));
        f.rows.push(r);
        rows.append(row);
      });
      rest.append(rows);
      const addChoice = button('선택지 추가', () => {
        commitEditor();
        if (n.choices.length >= MAX_CHOICES) return;
        usedChoiceIds.clear();
        data.nodes.forEach(x => x.choices.forEach(c => usedChoiceIds.add(c.id)));
        const id = freeId('c', usedChoiceIds);
        usedChoiceIds.add(id);
        n.choices.push({id, text: '', is_correct: false, next_node_id: null, feedback: ''});
        renderNodes();
      });
      rest.append(addChoice);
      if (n.choices.length >= MAX_CHOICES) {
        addChoice.disabled = true;
        rest.append(el('p', `선택지는 ${MAX_CHOICES}개까지 만들 수 있어요.`, {className:'utility-help'}));
      }
      rest.hidden = !!n.is_terminal;
      f.term.addEventListener('change', () => { rest.hidden = !!f.term.checked; });
      form.append(rest);

      const actions = el('div', null, {className:'quest-actions'});
      actions.append(button('카드 고치기 마침', () => { commitEditor(); editor = null; renderNodes(); }, true));
      actions.append(button('취소', () => {
        const at = data.nodes.findIndex(x => x.id === editor.id);
        if (at >= 0) data.nodes[at] = cloneJson(editor.snapshot);
        editor = null;
        renderNodes();
      }, true));
      form.append(actions);
      node.append(form);
      fields = f;
      return node;
    }

    function renderNodes() {
      nodesContainer.replaceChildren();
      fields = null;
      data.nodes.forEach(n => nodesContainer.append(editor && editor.id === n.id ? editCard(n) : summaryCard(n)));
      const full = data.nodes.length >= MAX_CARDS;
      addCardButton.disabled = full;
      limitNote.textContent = full ? `카드는 ${MAX_CARDS}장까지 만들 수 있어요.` : '';
    }

    async function removeCard(n) {
      commitEditor();
      const label = labelOf(n);
      if (!await appConfirm(`'${label}' 카드를 지울까요? 다른 카드에서 이 카드로 이어지던 곳은 비워집니다.`, {okLabel:'지우기', danger:true})) return;
      let cleared = 0;
      data.nodes = data.nodes.filter(x => x.id !== n.id);
      data.nodes.forEach(other => {
        other.choices.forEach(c => {
          if (c.next_node_id === n.id) { c.next_node_id = null; if (!other.is_terminal) cleared += 1; }
        });
        if (other.hint_node_id === n.id) { other.hint_node_id = null; if (!other.is_terminal) cleared += 1; }
      });
      if (editor && editor.id === n.id) editor = null;
      renderNodes();
      say(cleared ? `'${label}' 카드를 지웠습니다. 이어지던 ${cleared}곳을 비웠어요.` : `'${label}' 카드를 지웠습니다.`, false);
    }

    function addCard() {
      commitEditor();
      if (data.nodes.length >= MAX_CARDS) { say(`카드는 ${MAX_CARDS}장까지 만들 수 있어요.`); return; }
      const node = {id: freeId('n', new Set(data.nodes.map(x => x.id))), title: '새 카드', body: '',
                    choices: [], hint_node_id: null, is_terminal: false};
      data.nodes.push(node);
      editor = null;
      openEditor(node);
      say('');
      renderNodes();
    }

    const addCardButton = button('카드 추가', addCard);
    cardTools.append(addCardButton, limitNote);
    if (!materialId) {
      cardTools.append(button('예시 불러오기 (증발 탐구)', async () => {
        if (isDirty() && !await appConfirm('지금 만든 카드가 예시 카드로 바뀝니다. 바꿀까요?', {okLabel:'예시로 바꾸기', danger:true})) return;
        editor = null;
        data.nodes = exampleCards();
        data.start_node_id = 'n1';
        say('');
        renderNodes();
      }));
    }
    renderNodes();

    async function cancel() {
      if (isDirty() && !await appConfirm('고친 내용이 있습니다. 저장하지 않고 닫을까요?', {okLabel:'닫기', danger:true})) return;
      modal.remove();
    }

    async function save() {
      commitEditor();
      say('');
      if (!titleInput.value.trim()) {
        say('퀘스트 제목을 적어 주세요.');
        if (titleInput.focus) titleInput.focus();
        return;
      }
      const problem = findQuestProblem(data.nodes, data.start_node_id);
      if (problem) {
        const target = problem.nodeId && cardById(problem.nodeId);
        if (target) { openEditor(target); renderNodes(); }
        say(problem.text);
        return;
      }
      const payload = {
        material_id: materialId || undefined,
        expected_revision: materialId ? data.revision : undefined,
        title: titleInput.value.trim(),
        subject: subjectInput.value.trim(),
        grade_band: gradeSelect.value,
        description: descInput.value.trim(),
        start_node_id: data.start_node_id,
        nodes: data.nodes.map(n => {
          const out = {
            id: n.id,
            title: n.title.trim(),
            body: n.body.trim(),
            choices: n.is_terminal ? [] : n.choices.map(c => ({
              id: c.id, text: c.text.trim(), is_correct: !!c.is_correct,
              next_node_id: c.next_node_id || null, feedback: c.feedback.trim()
            })),
            hint_node_id: n.is_terminal ? null : (n.hint_node_id || null),
            is_terminal: !!n.is_terminal
          };
          if (n.problem_id) out.problem_id = n.problem_id;
          return out;
        })
      };
      try {
        await api('interactive-material-save', payload);
      } catch (err) {
        say(err.message || '저장하지 못했습니다.');
        return;
      }
      const seen = reachableCards(data.nodes, data.start_node_id);
      const lost = data.nodes.filter(n => !seen.has(n.id)).map(numberOf);
      notice('퀘스트를 성공적으로 저장했습니다!' + (lost.length ? ` 카드 ${lost.join(', ')}은 어디에서도 이어지지 않습니다.` : ''));
      modal.remove();
      await onSaved();
    }

    box.append(alertBox);
    const footer = el('div', null, {className:'quest-actions quest-actions-end'});
    footer.append(button('취소', cancel));
    footer.append(button('저장', save, true));
    box.append(footer);
    document.body.append(modal);
  }

  // ------------------------------------------------------------------ Teacher
  // Also the body of the '퀘스트' tab on the teacher '과제' screen (essay.js calls it by name).
  async function renderTeacher(root) {
    root.replaceChildren();
    note(root, '퀘스트는 카드와 선택지를 따라가며 푸는 활동입니다. 만든 뒤 학급에 내면 학생의 과제 목록에 나타납니다.');

    const runsCard = section(root, '이 학급에 낸 퀘스트');
    const runsDiv = el('div', null, {className:'quest-list'});
    runsCard.append(runsDiv);

    const myCard = section(root, '내 퀘스트');
    const myListDiv = el('div', null, {className:'quest-list'});
    myCard.append(myListDiv);

    const actBox = el('div', null, {className:'quest-actions'});
    actBox.append(button('새 퀘스트 만들기', () => showAuthorModal(null), true));
    myCard.append(actBox);

    const sharedCard = section(root, '교사 자료실 (무료 사본 복제)');
    const searchControls = el('div', null, {className:'quest-controls', style:'margin-bottom:12px;'});
    const searchInput = el('input', null, {type:'search', placeholder:'자료명 또는 교과 검색'});
    const searchBtn = button('검색', () => loadShared(searchInput.value));
    searchControls.append(labelled('검색어', searchInput), searchBtn);
    sharedCard.append(searchControls);

    const sharedListDiv = el('div', null, {style:'display:grid;gap:12px;'});
    sharedCard.append(sharedListDiv);

    async function loadRuns() {
      runsDiv.replaceChildren();
      if (!classId) {
        runsDiv.append(el('p', '위쪽에서 학급을 골라 주세요.', {className:'utility-help'}));
        return;
      }
      let runs = [];
      try {
        runs = safeList(await api('interactive-material-runs?class_id=' + encodeURIComponent(classId)));
      } catch (err) {
        runsDiv.append(el('p', err.message || '낸 퀘스트를 불러오지 못했습니다.', {className:'quest-error'}));
        return;
      }
      if (!runs.length) {
        runsDiv.append(el('p', '아직 이 학급에 낸 퀘스트가 없습니다.', {className:'utility-help'}));
        return;
      }
      runs.forEach(r => {
        const closed = r.status === 'closed';
        const item = el('div', null, {className:'quest-node-box'});
        const head = el('div', null, {className:'quest-run-head'});
        const info = el('div', null);
        const titleLine = el('strong', r.title || '퀘스트', {style:'font-size:15px;'});
        if (closed) titleLine.append(el('span', '닫음', {className:'quest-closed-badge'}));
        const day = dateText(r.assigned_at);
        info.append(titleLine,
                    el('p', `${day ? '낸 날 ' + day + ' · ' : ''}카드 ${r.nodes_count || 0}장`,
                       {className:'utility-help', style:'margin:4px 0 0;'}),
                    el('p', `시작 ${r.started || 0}명 · 완료 ${r.completed || 0}명`,
                       {className:'utility-help', style:'margin:2px 0 0;'}));
        const progress = el('div', null, {className:'quest-progress'});
        progress.hidden = true;
        const actions = el('div', null, {className:'quest-actions', style:'margin:0;'});
        actions.append(button('학생 진행 보기', async () => {
          if (!progress.hidden) { progress.hidden = true; return; }
          try {
            await showProgress(progress, r);
            progress.hidden = false;
          } catch (e) { showError(e); }
        }, true));
        if (closed) {
          actions.append(button('다시 내기', async () => {
            try {
              await api('interactive-material-assign', {class_id: r.class_id, material_id: r.material_id});
              notice('학급에 퀘스트를 다시 냈습니다.');
              await loadRuns();
            } catch (e) { showError(e); }
          }, true));
        } else {
          actions.append(button('배정 취소', async () => {
            if (!await appConfirm(`'${r.title}' 퀘스트를 이 학급에서 닫을까요? 학생 진행 기록은 남습니다.`, {okLabel:'배정 취소', danger:true})) return;
            try {
              await api('interactive-material-unassign', {class_id: r.class_id, material_id: r.material_id});
              notice('배정을 취소했습니다.');
              await loadRuns();
            } catch (e) { showError(e); }
          }, true));
        }
        head.append(info, actions);
        item.append(head, progress);
        runsDiv.append(item);
      });
    }

    async function showProgress(target, run) {
      const state = await api('interactive-material-play?class_id=' + encodeURIComponent(run.class_id)
        + '&material_id=' + encodeURIComponent(run.material_id));
      const students = safeList(state && state.students);
      target.replaceChildren();
      if (!students.length) {
        target.append(el('p', '아직 시작한 학생이 없습니다.', {className:'utility-help'}));
        return;
      }
      const table = el('table');
      const headRow = el('tr');
      ['이름', '상태', '시도 횟수', '마친 때'].forEach(text => headRow.append(el('th', text)));
      table.append(el('thead', null, {}), el('tbody'));
      table.firstChild.append(headRow);
      students.forEach(s => {
        const row = el('tr');
        row.append(el('td', s.student_name || '학생'),
                   el('td', s.status === 'completed' ? '다 했어요' : '하는 중'),
                   el('td', String(s.attempts_count || 0)),
                   el('td', s.completed_at ? dateTimeText(s.completed_at) : '—'));
        table.lastChild.append(row);
      });
      target.append(table);
    }

    async function loadMyMaterials() {
      myListDiv.replaceChildren();
      let materials = [];
      try {
        materials = await api('interactive-materials');
      } catch (err) {
        myListDiv.append(el('p', err.message || '자료 목록을 불러오지 못했습니다.'));
        return;
      }
      if (!materials.length) {
        myListDiv.append(el('p', '만든 퀘스트가 없습니다. 새 퀘스트를 만들어 보세요.', {className:'utility-help'}));
        return;
      }

      materials.forEach(m => {
        const item = el('div', null, {className:'quest-node-box quest-row'});
        const info = el('div', null);
        info.append(el('strong', m.title, {style:'font-size:15px;'}),
                    el('p', `[${m.subject}] 카드 ${m.nodes_count}개 | ${m.is_shared ? '공유 중' : '비공개'} | 개정 ${m.revision}판`,
                       {className:'utility-help', style:'margin:4px 0 0;'}));

        const actions = el('div', null, {className:'quest-actions', style:'margin:0;'});
        actions.append(button('편집', () => showAuthorModal(m.id), true));
        actions.append(button('학급에 내기', () => showAssignModal(m.id, m.title), true));
        actions.append(button(m.is_shared ? '공유 취소' : '자료실 공유', async () => {
          try {
            await api('interactive-material-share', {material_id: m.id, is_shared: !m.is_shared});
            notice(m.is_shared ? '공유를 취소했습니다.' : '자료실에 공유했습니다!');
            await loadMyMaterials();
            await loadShared();
          } catch (e) { showError(e); }
        }, true));

        item.append(info, actions);
        myListDiv.append(item);
      });
    }

    async function loadShared(queryStr='') {
      sharedListDiv.replaceChildren();
      let shared = [];
      try {
        const url = 'interactive-materials-shared' + (queryStr ? '?query=' + encodeURIComponent(queryStr) : '');
        shared = await api(url);
      } catch (err) {
        sharedListDiv.append(el('p', err.message || '공유 자료를 불러오지 못했습니다.'));
        return;
      }
      if (!shared.length) {
        sharedListDiv.append(el('p', '검색된 공유 자료가 없습니다.', {className:'utility-help'}));
        return;
      }

      shared.forEach(s => {
        const item = el('div', null, {className:'quest-node-box quest-row'});
        const info = el('div', null);
        info.append(el('strong', s.title, {style:'font-size:15px;'}),
                    el('p', `[${s.subject}] 카드 ${s.nodes_count}개 | 작성자: ${s.owner_id}`,
                       {className:'utility-help', style:'margin:4px 0 0;'}));

        const actions = el('div', null, {className:'quest-actions', style:'margin:0;'});
        actions.append(button('내 자료로 사본 복제', async () => {
          try {
            const res = await api('interactive-material-clone', {source_id: s.id});
            notice(`'${res.title}'을 내 자료실로 복제했습니다!`);
            globalThis.TeacherSidebar?.choose('내 퀘스트');
            await loadMyMaterials();
          } catch (e) { showError(e); }
        }, true));

        item.append(info, actions);
        sharedListDiv.append(item);
      });
    }

    // Modal: Authoring Editor (the editor itself lives outside this function)
    function showAuthorModal(materialId) { return openQuestEditor(materialId, loadMyMaterials); }

    // Modal: Assign to Class
    function showAssignModal(materialId, materialTitle) {
      const rooms = activeClasses();
      if (!rooms.length) {
        appAlert('배정 가능한 활성 학급이 없습니다.');
        return;
      }
      const modal = el('div', null, {className:'quest-modal'});
      const box = el('div', null, {className:'quest-modal-box narrow'});
      modal.append(box);

      box.append(el('h2', '퀘스트를 학급에 내기'));
      box.append(el('p', `'${materialTitle}' 퀘스트를 학급에 냅니다. 낸 뒤에 퀘스트를 고쳐도 이미 낸 내용은 바뀌지 않습니다.`, {className:'utility-help'}));

      const sel = el('select', null);
      rooms.forEach(r => sel.append(el('option', r.name || r.id, {value: r.id})));
      if (rooms.some(r => r.id === classId)) sel.value = classId;
      box.append(labelled('낼 학급', sel));
      const already = el('p', '', {className:'utility-help'});
      box.append(already);
      let hintSerial = 0;
      async function updateAlready() {
        const serial = ++hintSerial;
        already.textContent = '';
        try {
          const runs = safeList(await api('interactive-material-runs?class_id=' + encodeURIComponent(sel.value)));
          if (serial === hintSerial && runs.some(r => r.material_id === materialId)) {
            already.textContent = '이미 낸 퀘스트입니다. 다시 내면 지금 내용으로 바뀝니다. 학생 진행 기록은 남습니다.';
          }
        } catch (e) { /* the hint is optional */ }
      }
      sel.addEventListener('change', updateAlready);
      updateAlready();

      const footer = el('div', null, {className:'quest-actions quest-actions-end'});
      footer.append(button('취소', () => modal.remove()));
      footer.append(button('학급에 내기', async () => {
        try {
          await api('interactive-material-assign', {class_id: sel.value, material_id: materialId});
          notice('학급에 퀘스트를 냈습니다.');
          modal.remove();
          globalThis.TeacherSidebar?.choose('이 학급에 낸 퀘스트');
          await loadRuns();
        } catch (e) { showError(e); }
      }, true));
      box.append(footer);

      document.body.append(modal);
    }

    await loadRuns();
    await loadMyMaterials();
    await loadShared();
  }
  globalThis.questTeacherView = renderTeacher;

  // ------------------------------------------------------------------ Student
  // One-shot request {classId, materialId}: set by openStudentQuest, read once by renderStudent.
  let pendingStudentQuest = null;
  globalThis.openStudentQuest = function openStudentQuest(questClassId, materialId) {
    pendingStudentQuest = {classId: questClassId, materialId};
    let groupName = '내 기록·설정', itemName = '인터랙티브 퀘스트 탐구';
    try {
      studentNavGroups().forEach(group => (group.items || []).forEach(item => {
        if (item.utility === 'interactive-materials') { groupName = group.label; itemName = item.label; }
      }));
    } catch (e) { /* fall back to the default names */ }
    return openUtilityPanel('interactive-materials', groupName, itemName);
  };

  const QUEST_STATUS = {
    not_started: {text: '아직 하지 않았어요', button: '퀘스트 열기'},
    in_progress: {text: '하는 중이에요', button: '이어서 하기'},
    completed: {text: '다 했어요', button: '다시 보기'}
  };

  async function renderStudent(root) {
    const request = pendingStudentQuest;
    pendingStudentQuest = null;
    const pickerBox = section(root, '인터랙티브 탐구 퀘스트', '선생님이 배정한 탐구 퀘스트를 카드와 선택지를 따라 해결해 보세요.');
    const listArea = el('div', null, {className:'quest-list'});
    pickerBox.append(listArea);

    const playerArea = el('div', null, {className:'quest-player-area'});
    root.append(playerArea);

    let viewSerial = 0;
    async function showList() {
      viewSerial += 1;
      playerArea.replaceChildren();
      pickerBox.hidden = false;
      listArea.replaceChildren();
      let runs = [];
      try {
        runs = safeList(await api('interactive-material-runs'));
      } catch (err) {
        listArea.append(el('p', err.message || '퀘스트 목록을 불러오지 못했습니다.', {className:'quest-error'}));
        return;
      }
      if (!runs.length) {
        listArea.append(el('p', '선생님이 낸 퀘스트가 없습니다.', {className:'utility-help'}));
        return;
      }
      runs.forEach(run => {
        const status = QUEST_STATUS[run.status] || QUEST_STATUS.not_started;
        const item = el('div', null, {className:'quest-node-box quest-student-card'});
        item.append(el('strong', run.title || '퀘스트', {style:'font-size:15px;'}));
        if (run.description) item.append(el('p', run.description, {className:'utility-help', style:'margin:0;'}));
        item.append(el('p', status.text, {className:'utility-help', style:'margin:0;font-weight:600;'}));
        const actions = el('div', null, {className:'quest-actions', style:'margin:0;'});
        actions.append(button(status.button, () => loadQuestPlay(run.class_id, run.material_id), true));
        item.append(actions);
        listArea.append(item);
      });
    }

    function backButton() {
      const back = button('퀘스트 목록으로', () => showList());
      back.classList.add('quest-back');
      return back;
    }

    async function loadQuestPlay(cId, mId) {
      viewSerial += 1;
      playerArea.replaceChildren();
      pickerBox.hidden = true;
      let playState = null;
      try {
        playState = await api(`interactive-material-play?class_id=${encodeURIComponent(cId)}&material_id=${encodeURIComponent(mId)}`);
      } catch (err) {
        playerArea.append(backButton(), el('p', err.message || '퀘스트를 불러올 수 없습니다.', {className:'quest-error'}));
        return;
      }

      renderPlayer(playState, cId, mId);
    }

    function renderPlayer(state, cId, mId) {
      const serial = viewSerial;
      playerArea.replaceChildren();
      playerArea.append(backButton());
      const node = state.current_node;
      if (!node) {
        playerArea.append(el('p', '진행할 카드가 없습니다.'));
        return;
      }

      const playerCard = el('div', null, {className:'quest-player-card'});
      playerCard.append(el('div', `탐구 진행: ${state.visited_count}번째 카드 | 시도 횟수: ${state.attempts_count}회`,
                           {className:'utility-help', style:'margin-bottom:8px;font-weight:600;'}));

      playerCard.append(el('h2', node.title, {className:'quest-player-title'}));
      if (node.body) {
        playerCard.append(el('div', node.body, {className:'quest-player-body'}));
      }

      const feedbackDiv = el('div', null);
      playerCard.append(feedbackDiv);

      if (node.is_terminal) {
        const winBox = el('div', '축하합니다! 모든 미션을 해결하고 탐구를 마쳤습니다.',
                          {className:'quest-feedback-box quest-feedback-correct', style:'font-weight:700;font-size:16px;'});
        playerCard.append(winBox);
      } else {
        const choiceContainer = el('div', null, {className:'quest-player-choices'});
        (node.choices || []).forEach((c, idx) => {
          const btn = el('button', `${idx + 1}. ${c.text}`, {
            className:'quest-player-choice-btn',
            type:'button'
          });
          btn.addEventListener('click', async () => {
            btn.disabled = true;
            try {
              const res = await api('interactive-material-step', {
                class_id: cId,
                material_id: mId,
                node_id: node.id,
                choice_id: c.id
              });

              feedbackDiv.replaceChildren();
              feedbackDiv.append(el('div', res.feedback, {
                className: 'quest-feedback-box ' + (res.is_correct ? 'quest-feedback-correct' : 'quest-feedback-incorrect')
              }));

              setTimeout(() => {
                if (serial !== viewSerial) return;
                state.current_node = res.next_node;
                state.attempts_count += 1;
                renderPlayer(state, cId, mId);
              }, 1200);
            } catch (err) {
              btn.disabled = false;
              showError(err);
            }
          });
          choiceContainer.append(btn);
        });
        playerCard.append(choiceContainer);
      }

      playerArea.append(playerCard);
    }

    if (request) await loadQuestPlay(request.classId, request.materialId);
    else await showList();
  }
})();
