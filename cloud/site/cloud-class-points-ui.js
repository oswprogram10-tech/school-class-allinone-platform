'use strict';
// B11 우리 반 긍정 행동 상점. Cloud bundle only, loaded after the essay modules.
// Students see only their own balance, ledger and requests. There is no ranking,
// no class total, no negative adjustment, and the store never affects grades or
// required learning/support access.
(() => {
  if (typeof teacherNavGroups !== 'function' || typeof studentNavGroups !== 'function'
      || typeof openUtilityPanel !== 'function') return;

  const style = document.createElement('style');
  style.textContent = `
    .points-page{display:grid;gap:18px}.points-card{padding:20px;border:1px solid #dfe7ec;border-radius:14px;background:#fff}
    .points-card h2,.points-card h3{margin:0 0 8px}.points-help{color:#687985;line-height:1.65;font-size:13px}
    .points-controls{display:flex;align-items:end;gap:12px;flex-wrap:wrap}.points-page label{display:grid;gap:6px;font-size:13px;font-weight:650;color:#455762}
    .points-page input,.points-page select,.points-page textarea{min-height:40px;border:1px solid #d7e0e6;border-radius:8px;padding:9px 11px;font:inherit;background:#fff;color:#243440}
    .points-page textarea{min-height:72px;resize:vertical}.points-page input[type=checkbox]{min-height:auto;width:18px;height:18px}
    .points-inline{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
    .points-list{display:grid;gap:8px;margin-top:12px}.points-row{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:12px;align-items:center;padding:10px 12px;border:1px solid #edf1f3;border-radius:9px;background:#fbfdfe}
    .points-row small{display:block;color:#74848e;font-weight:400;line-height:1.5}
    .points-balance{display:flex;gap:18px;flex-wrap:wrap;margin:8px 0 0}
    .points-balance div{padding:12px 14px;border-radius:10px;background:#f3f8fb;min-width:120px}
    .points-balance strong{display:block;font-size:22px;color:#1f5568}.points-balance span{font-size:12px;color:#5e707a}
    .points-notice{padding:12px 14px;border-radius:9px;background:#fff8e8;border:1px solid #f0dfb5;color:#6d5a2f;font-size:13px;line-height:1.6}
    .points-actions{display:flex;gap:10px;flex-wrap:wrap;margin-top:12px}.points-danger{color:#8a2b2b}
    .points-table{display:grid;gap:6px;margin-top:12px}.points-table-row{display:grid;grid-template-columns:minmax(0,1fr) 90px 90px 110px auto;gap:10px;align-items:center;padding:8px 10px;border-bottom:1px solid #edf1f3;font-size:13px}
    .points-chip{display:inline-block;padding:2px 8px;border-radius:999px;background:#eef4f7;font-size:12px;color:#41545f}
    .points-student{display:grid;gap:6px}.points-student label{display:flex;align-items:center;gap:8px;font-weight:500}
    @media(max-width:720px){.points-row,.points-table-row{grid-template-columns:1fr}.points-card{padding:16px}}
  `;
  document.head?.append(style);

  const activeClasses = () => (Array.isArray(classes) ? classes.filter(item => item.active !== false) : []);
  const safeList = value => Array.isArray(value) ? value : [];
  const amount = value => Number.isFinite(Number(value)) ? Number(value) : 0;
  const when = value => value ? new Date(value).toLocaleString('ko-KR') : '—';
  const classQuery = classId => 'class-points-state?' + new URLSearchParams({class_id: classId}).toString();
  const newRequestId = () => {
    const uuid = globalThis.crypto?.randomUUID?.();
    if (typeof uuid === 'string' && uuid) return uuid.replace(/-/g, '');
    return Date.now().toString(36) + Math.random().toString(36).slice(2, 12);
  };
  const statusLabel = value => ({pending:'교사 확인 대기',approved:'교환 완료',rejected:'반려·환급',cancelled:'학생 취소·환급'})[value] || value || '상태 확인';
  const kindLabel = value => ({award:'적립',request_hold:'교환 신청 보류',request_refund:'환급',redemption:'교환 확정',reversal:'적립 정정'})[value] || value || '기록';

  function section(parent, title, description) {
    const box = card(parent, title);
    if (description) box.append(el('p', description, {className:'points-help'}));
    return box;
  }
  function note(parent, message) {
    const box = el('div', message, {className:'points-notice'});
    parent.append(box);
    return box;
  }
  function labelled(parent, label, control) {
    const wrap = el('label', label);
    wrap.append(control);
    parent.append(wrap);
    return control;
  }
  function pointsSelect(selected) {
    const select = el('select');
    for (let value = 1; value <= 5; value += 1) option(select, String(value), value + '점');
    select.value = String(selected || 1);
    return select;
  }
  function checkbox(checked) {
    const input = el('input', null, {type:'checkbox'});
    input.checked = checked === true;
    return input;
  }

  const baseTeacherNav = teacherNavGroups;
  teacherNavGroups = function pointsTeacherNavGroups() {
    const groups = baseTeacherNav();
    const learn = groups.find(group => group.id === 'learn');
    if (learn && !learn.items.some(item => item.utility === 'points')) {
      learn.items.push({utility:'points', label:'우리 반 상점', description:'긍정 행동 포인트와 교환 신청 관리'});
    }
    return groups;
  };

  const baseStudentNav = studentNavGroups;
  studentNavGroups = function pointsStudentNavGroups() {
    const groups = baseStudentNav();
    if (!groups.some(group => group.items?.some(item => item.utility === 'points'))) {
      let records = groups.find(group => group.id === 'student-records');
      if (!records) {
        records = {id:'student-records', label:'내 기록·설정', items:[]};
        groups.push(records);
      }
      records.items.unshift({utility:'points', label:'내 포인트', description:'내 적립·교환 기록 확인'});
    }
    return groups;
  };

  const baseOpenPanel = openUtilityPanel;
  openUtilityPanel = async function openPointsUtilityPanel(kind, group, label) {
    if (kind !== 'points') return baseOpenPanel(kind, group, label);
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
    const content = el('div', null, {className:'utility-view points-page'});
    add(root, context, content);
    try {
      if (role === 'student') await renderStudent(content);
      else await renderTeacher(content);
    } catch (error) {
      showError(error);
      empty(content, error.message || '상점 화면을 불러오지 못했습니다.');
    }
    renderPrimaryNav();
  };

  // ------------------------------------------------------------------ teacher
  async function renderTeacher(root) {
    const rooms = activeClasses();
    if (!rooms.length) {
      const box = section(root, '학급이 없습니다', '학급을 먼저 만들고 학생을 등록해 주세요.');
      box.append(button('학급·학생 관리', () => render('classes'), true));
      return;
    }
    const picker = section(root, '학급 선택');
    const controls = el('div', null, {className:'points-controls'});
    picker.append(controls);
    const select = el('select');
    option(select, '', '학급을 선택하세요');
    for (const room of rooms) option(select, room.id, room.name || '학급');
    select.value = rooms.some(room => room.id === classId) ? classId : '';
    labelled(controls, '학급', select);
    const body = el('div', null, {className:'points-body'});
    root.append(body);
    let current = select.value;
    let token = 0;
    select.onchange = () => { current = select.value; draw(); };
    await draw();

    async function draw() {
      const mine = ++token;
      body.replaceChildren();
      if (!current) { empty(body, '학급을 선택해 주세요.'); return; }
      let state;
      try { state = await api(classQuery(current)); }
      catch (error) { showError(error); empty(body, error.message || '상점 상태를 불러오지 못했습니다.'); return; }
      if (mine !== token) return;
      drawSettings(body, state, refresh);
      drawBehaviors(body, state, refresh);
      drawAward(body, state, refresh);
      drawRewards(body, state, refresh);
      drawRequests(body, state, refresh);
      const ledgerBox = drawAccounts(body, state, refresh);
      await drawLedger(ledgerBox, state.class_id, null, null);
      drawReset(body, state, refresh);
    }

    async function refresh() { await draw(); }
  }

  function drawSettings(root, state, refresh) {
    const box = section(root, '상점 사용 설정', '포인트는 긍정 행동 적립에만 쓰입니다. 점수로 학생을 감점하거나 줄 세우지 않습니다.');
    const enabled = checkbox(state.settings?.enabled === true);
    const enabledRow = el('div', null, {className:'points-inline'});
    enabledRow.append(enabled, el('span', '이 학급에서 상점 사용'));
    box.append(enabledRow);
    const noticeInput = field(box, '학생 안내문 (500자 이내)', 'pointsNotice', state.settings?.notice || '', 'textarea');
    noticeInput.maxLength = 500;
    note(box, '교환은 학생이 직접 신청하고 선생님이 확인한 뒤 확정됩니다. 신청 중에는 포인트가 보류되며, 반려·취소되면 그대로 돌아갑니다.');
    const actions = el('div', null, {className:'points-actions'});
    actions.append(button('상점 설정 저장', async () => {
      try {
        await api('class-points-settings', {class_id: state.class_id, enabled: enabled.checked, notice: noticeInput.value.trim()});
        notice('상점 설정을 저장했습니다.');
        await refresh();
      } catch (error) { showError(error); }
    }, true));
    box.append(actions);
  }

  function drawBehaviors(root, state, refresh) {
    const box = section(root, '긍정 행동 목록', '선생님이 정한 긍정 행동만 적립할 수 있습니다. 점수는 1~5점 중에서 고릅니다.');
    const list = el('div', null, {className:'points-list'});
    box.append(list);
    for (const behavior of safeList(state.behaviors)) {
      const row = el('div', null, {className:'points-row'});
      const info = el('div');
      info.append(el('strong', behavior.label));
      info.append(el('small', behavior.active === false ? '사용 안 함' : '사용 중'));
      row.append(info);
      const controls = el('div', null, {className:'points-inline'});
      const points = pointsSelect(behavior.points);
      const active = checkbox(behavior.active !== false);
      const save = button('행동 저장', async () => {
        try {
          await api('class-points-behavior-save', {class_id: state.class_id, id: behavior.id, label: behavior.label, points: Number(points.value), active: active.checked});
          notice('긍정 행동을 저장했습니다.');
          await refresh();
        } catch (error) { showError(error); }
      });
      controls.append(points, active, el('span', '사용'), save);
      row.append(controls);
      list.append(row);
    }
    if (!safeList(state.behaviors).length) empty(list, '아직 만든 긍정 행동이 없습니다.');
    const form = el('div', null, {className:'points-inline'});
    const labelInput = el('input', null, {type:'text', placeholder:'예: 모둠 활동에 끝까지 참여함', maxLength:'40'});
    labelInput.setAttribute('aria-label', '새 긍정 행동 이름');
    const points = pointsSelect(1);
    form.append(labelInput, points, button('행동 추가', async () => {
      try {
        await api('class-points-behavior-save', {class_id: state.class_id, label: labelInput.value.trim(), points: Number(points.value), active: true});
        notice('긍정 행동을 추가했습니다.');
        await refresh();
      } catch (error) { showError(error); }
    }));
    box.append(form);
  }

  function drawAward(root, state, refresh) {
    const box = section(root, '포인트 적립', '한 번에 여러 학생을 선택할 수 있습니다. 적립 내용은 학생별 기록에 남고, 선생님은 한 건을 한 번만 정정할 수 있습니다.');
    const behaviors = safeList(state.behaviors).filter(item => item.active !== false);
    if (!behaviors.length) { empty(box, '사용 중인 긍정 행동을 먼저 만들어 주세요.'); return; }
    const controls = el('div', null, {className:'points-controls'});
    const behavior = el('select');
    for (const item of behaviors) option(behavior, item.id, item.label + ' · ' + item.points + '점');
    labelled(controls, '긍정 행동', behavior);
    box.append(controls);
    const roster = el('div', null, {className:'points-student'});
    const boxes = new Map();
    for (const account of safeList(state.accounts)) {
      const label = el('label');
      const input = checkbox(false);
      const name = (account.number ? account.number + '번 ' : '') + (account.name || '학생');
      input.setAttribute('aria-label', name + ' 선택');
      boxes.set(account.student_id, input);
      label.append(input, el('span', name));
      roster.append(label);
    }
    if (!safeList(state.accounts).length) empty(roster, '현재 학급에 등록된 학생이 없습니다.');
    box.append(roster);
    const toggle = el('div', null, {className:'points-inline'});
    const all = checkbox(false);
    all.onchange = () => { for (const input of boxes.values()) input.checked = all.checked; };
    toggle.append(all, el('span', '전체 선택'));
    box.append(toggle);
    const noteInput = field(box, '적립 메모 (선택, 100자 이내)', 'pointsAwardNote', '');
    noteInput.maxLength = 100;
    const actions = el('div', null, {className:'points-actions'});
    actions.append(button('선택한 학생에게 적립', async () => {
      const studentIds = [...boxes.entries()].filter(([, input]) => input.checked).map(([id]) => id);
      if (!studentIds.length) { notice('포인트를 적립할 학생을 선택해 주세요.', true); return; }
      try {
        await api('class-points-award', {
          class_id: state.class_id, behavior_id: behavior.value, student_ids: studentIds,
          note: noteInput.value.trim(), request_id: newRequestId(),
        });
        notice('포인트를 적립했습니다.');
        await refresh();
      } catch (error) { showError(error); }
    }, true));
    box.append(actions);
  }

  function drawRewards(root, state, refresh) {
    const box = section(root, '우리 반 보상', '보상은 수업 선택 활동처럼 작은 학급 혜택으로 정해 주세요. 현금·상품권처럼 금전적 이득과 연결하지 않습니다. 비용과 재고는 학생에게 그대로 안내됩니다.');
    const list = el('div', null, {className:'points-list'});
    box.append(list);
    for (const reward of safeList(state.rewards)) {
      const row = el('div', null, {className:'points-row'});
      const info = el('div');
      info.append(el('strong', reward.title));
      const stock = reward.stock === null || reward.stock === undefined ? '재고 제한 없음' : '남은 재고 ' + reward.stock_remaining + '/' + reward.stock;
      const limit = reward.per_student_limit ? '1인 ' + reward.per_student_limit + '회' : '1인 한도 없음';
      info.append(el('small', reward.cost + '점 · ' + stock + ' · ' + limit + ' · ' + (reward.active === false ? '사용 안 함' : '사용 중')));
      if (reward.description) info.append(el('small', reward.description));
      row.append(info);
      const actions = el('div', null, {className:'points-actions'});
      const active = checkbox(reward.active !== false);
      actions.append(active, el('span', '사용'), button('보상 사용 설정', async () => {
        try {
          await api('class-points-reward-save', {
            class_id: state.class_id, id: reward.id, title: reward.title, description: reward.description || '',
            cost: reward.cost, per_student_limit: reward.per_student_limit, stock: reward.stock, active: active.checked,
          });
          notice('보상 설정을 저장했습니다.');
          await refresh();
        } catch (error) { showError(error); }
      }));
      row.append(actions);
      list.append(row);
    }
    if (!safeList(state.rewards).length) empty(list, '아직 만든 보상이 없습니다.');

    const form = el('div', null, {className:'points-student'});
    const title = el('input', null, {type:'text', placeholder:'보상 이름 (60자 이내)', maxLength:'60'});
    title.setAttribute('aria-label', '새 보상 이름');
    const description = el('input', null, {type:'text', placeholder:'설명 (선택, 300자 이내)', maxLength:'300'});
    description.setAttribute('aria-label', '새 보상 설명');
    const numbers = el('div', null, {className:'points-inline'});
    const cost = el('input', null, {type:'number', min:'1', max:'100', value:'5'});
    cost.setAttribute('aria-label', '새 보상 교환 비용');
    const limit = el('input', null, {type:'number', min:'1', max:'20', placeholder:'없음'});
    limit.setAttribute('aria-label', '새 보상 1인 한도');
    const stock = el('input', null, {type:'number', min:'0', max:'999', placeholder:'없음'});
    stock.setAttribute('aria-label', '새 보상 학급 재고');
    for (const [text, input] of [['비용(점)', cost], ['1인 한도', limit], ['학급 재고', stock]]) {
      const wrap = el('label', text); wrap.append(input); numbers.append(wrap);
    }
    form.append(title, description, numbers);
    form.append(button('보상 추가', async () => {
      try {
        await api('class-points-reward-save', {
          class_id: state.class_id, title: title.value.trim(), description: description.value.trim(),
          cost: Number(cost.value), per_student_limit: limit.value === '' ? null : Number(limit.value),
          stock: stock.value === '' ? null : Number(stock.value), active: true,
        });
        notice('보상을 추가했습니다.');
        await refresh();
      } catch (error) { showError(error); }
    }));
    box.append(form);
  }

  function drawRequests(root, state, refresh) {
    const box = section(root, '교환 신청 확인', '승인하면 신청 때 보류된 포인트가 사용 처리됩니다. 반려하면 보류가 풀리고 포인트가 돌아갑니다.');
    const list = el('div', null, {className:'points-list'});
    box.append(list);
    const requests = safeList(state.requests);
    if (!requests.length) empty(list, '교환 신청이 없습니다.');
    for (const request of requests) {
      const row = el('div', null, {className:'points-row'});
      const info = el('div');
      info.append(el('strong', (request.student_number ? request.student_number + '번 ' : '') + (request.student_name || '학생') + ' · ' + (request.reward_title || '보상')));
      info.append(el('small', request.cost + '점 · ' + statusLabel(request.status) + ' · 신청 ' + when(request.requested_at)));
      if (request.note) info.append(el('small', '처리 메모: ' + request.note));
      row.append(info);
      if (request.status === 'pending') {
        const controls = el('div', null, {className:'points-student'});
        const noteInput = el('input', null, {type:'text', placeholder:'처리 메모 (선택)', maxLength:'100'});
        noteInput.setAttribute('aria-label', '신청 처리 메모');
        const actions = el('div', null, {className:'points-actions'});
        const decide = decision => async () => {
          try {
            await api('class-points-decide', {class_id: state.class_id, request_id: request.id, decision, note: noteInput.value.trim()});
            notice(decision === 'approve' ? '교환을 승인했습니다.' : '신청을 반려하고 포인트를 돌려주었습니다.');
            await refresh();
          } catch (error) { showError(error); }
        };
        actions.append(button('승인', decide('approve'), true), button('반려·환급', decide('reject')));
        controls.append(noteInput, actions);
        row.append(controls);
      }
      list.append(row);
    }
  }

  function drawAccounts(root, state, refresh) {
    const box = section(root, '학생별 사용 가능 포인트', '선생님만 보는 운영 화면입니다. 학생에게는 본인 기록만 보이고, 다른 학생의 포인트나 순위는 공개되지 않습니다.');
    const table = el('div', null, {className:'points-table'});
    box.append(table);
    const ledger = el('div');
    box.append(ledger);
    const accounts = safeList(state.accounts);
    if (!accounts.length) empty(table, '학생이 없습니다.');
    for (const account of accounts) {
      const row = el('div', null, {className:'points-table-row'});
      row.append(el('span', (account.number ? account.number + '번 ' : '') + (account.name || '학생')));
      row.append(el('span', '사용 가능 ' + amount(account.balance) + '점'));
      row.append(el('span', '보류 ' + amount(account.held) + '점'));
      row.append(el('span', '누적 적립 ' + amount(account.total_awarded) + '점'));
      row.append(button('기록 보기', async () => {
        await drawLedger(ledger, state.class_id, account.student_id, account.name || '학생');
      }));
      table.append(row);
    }
    ledger.dataset.classId = state.class_id;
    return ledger;
  }

  function drawReset(root, state, refresh) {
    const room = activeClasses().find(item => item.id === state.class_id);
    if (room?.owner !== true) return;
    const box = section(root, '기록 정리', '학생별 포인트 계정·적립/신청 기록만 지웁니다. 행동 목록·보상·상점 설정은 유지됩니다.');
    note(box, '학급 담당 교사만 실행할 수 있습니다. 학급 보관은 기록을 유지하므로, 정리가 필요하면 보관 전에 직접 실행해 주세요. 정리 중에는 다른 창에서 적립하지 마세요.');
    const actions = el('div', null, {className:'points-actions'});
    actions.append(button('학생 포인트 기록 정리', async () => {
      if (!await appConfirm('이 학급의 학생 포인트 계정·원장·교환 신청을 모두 지웁니다. 행동·보상·설정은 유지됩니다. 계속할까요?', { okLabel: '정리하기', danger: true })) return;
      try {
        const result = await api('class-points-reset', {class_id: state.class_id, confirmed: true});
        notice(result.message || '학생 포인트 기록을 정리했습니다.');
        await refresh();
      } catch (error) { showError(error); }
    }, true));
    box.append(actions);
  }

  async function drawLedger(box, classIdValue, studentId, studentName, before) {
    if (!before) box.replaceChildren();
    const status = el('p', '기록을 불러오는 중입니다.', {className:'points-help'});
    if (!before) box.append(status);
    const params = {class_id: classIdValue, limit: '20'};
    if (studentId) params.student_id = studentId;
    if (before) params.before = before;
    let result;
    try { result = await api('class-points-ledger?' + new URLSearchParams(params).toString()); }
    catch (error) { showError(error); status.textContent = error.message || '기록을 불러오지 못했습니다.'; return; }
    const wrap = el('div', null, {className:'points-table'});
    const heading = el('h3', studentName ? studentName + ' 포인트 기록' : '최근 포인트 기록');
    const list = box;
    if (!before) list.append(heading);
    const entries = safeList(result.entries);
    if (!entries.length && !before) empty(wrap, '아직 포인트 기록이 없습니다.');
    for (const entry of entries) {
      const row = el('div', null, {className:'points-table-row'});
      const info = el('div');
      info.append(el('strong', kindLabel(entry.kind) + (entry.behavior_label ? ' · ' + entry.behavior_label : entry.reward_title ? ' · ' + entry.reward_title : '')));
      const details = when(entry.created_at) + ' · 잔액 ' + amount(entry.balance_after) + '점';
      info.append(el('small', details + (entry.reason ? ' · ' + entry.reason : '') + (entry.reversed ? ' · 정정됨' : '')));
      row.append(info);
      row.append(el('span', (amount(entry.points) > 0 ? '+' : '') + amount(entry.points) + '점'));
      row.append(el('span', entry.reversed ? '정정 완료' : ''));
      if (entry.kind === 'award' && entry.reversed !== true && role === 'teacher') {
        row.append(button('적립 정정', async () => {
          const reason = await appPrompt('정정 사유를 입력해 주세요 (200자 이내)', { okLabel: '정정하기', danger: true });
          if (reason === null || !reason.trim()) return;
          try {
            await api('class-points-reverse', {class_id: classIdValue, entry_id: entry.id, reason: reason.trim()});
            notice('적립을 정정했습니다. 사용 가능한 잔액이 부족하면 정정되지 않습니다.');
            box.replaceChildren();
            await drawLedger(box, classIdValue, studentId, studentName, null);
          } catch (error) { showError(error); }
        }));
      } else row.append(el('span', ''));
      wrap.append(row);
    }
    box.append(wrap);
    if (entries.length >= 20) {
      const more = button('이전 기록 더 보기', async () => {
        more.disabled = true;
        const last = entries[entries.length - 1];
        await drawLedger(box, classIdValue, studentId, studentName, last.created_at);
        more.remove();
      });
      box.append(more);
    }
    if (studentId && !before) {
      const back = button('전체 최근 기록', async () => {
        box.replaceChildren();
        await drawLedger(box, classIdValue, null, null, null);
      });
      box.append(back);
    }
    status.remove();
  }

  // ------------------------------------------------------------------ student
  async function renderStudent(root) {
    const rooms = activeClasses();
    const chosen = rooms.some(room => room.id === classId) ? classId : rooms[0]?.id;
    if (!chosen) {
      section(root, '학급 정보가 없습니다', '선생님께 학급 등록을 확인해 주세요.').append(
        button('과제 목록', () => render('student-home'), true));
      return;
    }
    let state;
    try { state = await api(classQuery(chosen)); }
    catch (error) { showError(error); empty(root, error.message || '내 포인트를 불러오지 못했습니다.'); return; }
    const box = section(root, (state.class_name || '우리 반') + ' · 내 포인트', '내 포인트와 내 기록만 보입니다. 다른 학생의 포인트나 순위는 보이지 않습니다.');
    const balance = el('div', null, {className:'points-balance'});
    const figures = [
      ['사용 가능', amount(state.account?.balance)],
      ['신청 보류', amount(state.account?.held)],
      ['누적 적립', amount(state.account?.total_awarded)],
    ];
    for (const [label, value] of figures) {
      const item = el('div');
      item.append(el('span', label), el('strong', value + '점'));
      balance.append(item);
    }
    box.append(balance);
    if (state.settings?.notice) note(box, state.settings.notice);
    note(box, '포인트는 긍정 행동 기록일 뿐 성적·과제·필수 학습이나 도움 제공 조건에 쓰이지 않습니다. 포인트가 부족해도 수업 활동에는 아무 제한이 없습니다.');

    if (state.settings?.enabled !== true) {
      const off = section(root, '상점을 사용하지 않습니다', '선생님이 상점을 켜면 보상 목록이 여기에 표시됩니다.');
      off.append(button('과제 목록', () => render('student-home'), true));
      return;
    }

    const rewards = section(root, '교환할 수 있는 보상', '신청하면 포인트가 보류됩니다. 선생님이 승인하면 교환이 확정되고, 반려하거나 내가 취소하면 포인트가 돌아옵니다.');
    const rewardList = el('div', null, {className:'points-list'});
    rewards.append(rewardList);
    const visible = safeList(state.rewards);
    if (!visible.length) empty(rewardList, '지금 신청할 수 있는 보상이 없습니다.');
    for (const reward of visible) {
      const row = el('div', null, {className:'points-row'});
      const info = el('div');
      info.append(el('strong', reward.title));
      const bits = [reward.cost + '점'];
      if (reward.stock !== null && reward.stock !== undefined) bits.push('남은 재고 ' + reward.stock_remaining);
      if (reward.per_student_limit) bits.push('내 신청 ' + amount(reward.used_count) + '/' + reward.per_student_limit + '회');
      info.append(el('small', bits.join(' · ')));
      if (reward.description) info.append(el('small', reward.description));
      row.append(info);
      const affordable = amount(state.account?.balance) >= amount(reward.cost);
      const soldOut = reward.stock !== null && reward.stock !== undefined && amount(reward.stock_remaining) <= 0;
      const limited = reward.per_student_limit && amount(reward.used_count) >= amount(reward.per_student_limit);
      const action = button(soldOut ? '재고 소진' : limited ? '신청 한도 도달' : affordable ? '교환 신청' : '포인트 부족', async () => {
        try {
          await api('class-points-redeem', {class_id: state.class_id, reward_id: reward.id, request_id: newRequestId()});
          notice('교환을 신청했습니다. 선생님 확인을 기다려 주세요.');
          await renderStudent(root);
        } catch (error) { showError(error); }
      }, true);
      action.disabled = !affordable || soldOut || limited;
      row.append(action);
      rewardList.append(row);
    }

    const requests = section(root, '내 교환 신청', '교사 확인을 기다리는 신청만 취소할 수 있습니다.');
    const requestList = el('div', null, {className:'points-list'});
    requests.append(requestList);
    const mine = safeList(state.requests);
    if (!mine.length) empty(requestList, '교환 신청 기록이 없습니다.');
    for (const request of mine) {
      const row = el('div', null, {className:'points-row'});
      const info = el('div');
      info.append(el('strong', (request.reward_title || '보상') + ' · ' + statusLabel(request.status)));
      info.append(el('small', request.cost + '점 · 신청 ' + when(request.requested_at) + (request.note ? ' · ' + request.note : '')));
      row.append(info);
      if (request.status === 'pending') {
        row.append(button('신청 취소·환급', async () => {
          try {
            await api('class-points-cancel', {class_id: state.class_id, request_id: request.id});
            notice('신청을 취소하고 포인트를 돌려받았습니다.');
            await renderStudent(root);
          } catch (error) { showError(error); }
        }));
      } else row.append(el('span', ''));
      requestList.append(row);
    }

    const ledger = section(root, '내 포인트 기록', '내 적립·신청·환급·정정 기록만 표시됩니다.');
    const ledgerBox = el('div');
    ledger.append(ledgerBox);
    await drawLedger(ledgerBox, state.class_id, null, null, null);
  }
})();
