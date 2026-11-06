'use strict';
// B12 teacher-controlled seating and groups. Cloud bundle only, loaded after the
// point-store modules. The plan is manual: the server stores seat coordinates
// and group membership only. It never infers relationships, personality,
// grades or support needs, and random fill is always labelled "random" rather
// than a recommendation.
(() => {
  if (typeof teacherNavGroups !== 'function' || typeof studentNavGroups !== 'function'
      || typeof openUtilityPanel !== 'function') return;

  const style = document.createElement('style');
  style.textContent = `
    .seating-page{display:grid;gap:18px}.seating-card{padding:20px;border:1px solid #dfe7ec;border-radius:14px;background:#fff}
    .seating-card h2,.seating-card h3{margin:0 0 8px}.seating-help{color:#687985;line-height:1.65;font-size:13px}
    .seating-controls{display:flex;align-items:end;gap:12px;flex-wrap:wrap}.seating-page label{display:grid;gap:6px;font-size:13px;font-weight:650;color:#455762}
    .seating-page input,.seating-page select{min-height:40px;border:1px solid #d7e0e6;border-radius:8px;padding:9px 11px;font:inherit;background:#fff;color:#243440}
    .seating-page input[type=checkbox]{min-height:auto;width:18px;height:18px}
    .seating-inline{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
    .seating-grid{display:grid;gap:8px;margin-top:14px;overflow:auto;padding-bottom:4px}
    .seating-seat{display:grid;gap:6px;min-height:86px;padding:10px;border:1px solid #e4ebef;border-radius:10px;background:#fbfdfe}
    .seating-seat.is-blocked{background:#f4f6f7;border-style:dashed;color:#8a979f}
    .seating-seat.is-taken{background:#eef6fa;border-color:#bcd8e5}
    .seating-seat-label{font-size:12px;color:#71828c}.seating-seat strong{font-size:14px;color:#243440}
    .seating-list{display:grid;gap:8px;margin-top:12px}.seating-row{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:12px;align-items:center;padding:10px 12px;border:1px solid #edf1f3;border-radius:9px;background:#fbfdfe}
    .seating-row small{display:block;color:#74848e;font-weight:400;line-height:1.5}
    .seating-roster-row{display:grid;grid-template-columns:minmax(120px,1fr) 160px 170px;gap:10px;align-items:center;padding:9px 10px;border-bottom:1px solid #edf1f3;font-size:13px}
    .seating-notice{padding:12px 14px;border-radius:9px;background:#fff8e8;border:1px solid #f0dfb5;color:#6d5a2f;font-size:13px;line-height:1.6}
    .seating-actions{display:flex;gap:10px;flex-wrap:wrap;margin-top:12px}
    .seating-history-row{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:10px;align-items:center;padding:9px 10px;border-bottom:1px solid #edf1f3;font-size:13px}
    .seating-student-seat{display:flex;gap:18px;flex-wrap:wrap;margin-top:12px}
    .seating-student-seat div{padding:16px 20px;border-radius:12px;background:#f3f8fb;min-width:150px}
    .seating-student-seat strong{display:block;font-size:26px;color:#1f5568}.seating-student-seat span{font-size:12px;color:#5e707a}
    .seating-chip{display:inline-block;padding:2px 8px;border-radius:999px;background:#eef4f7;font-size:12px;color:#41545f}
    @media(max-width:760px){.seating-row,.seating-roster-row,.seating-history-row{grid-template-columns:1fr}.seating-card{padding:16px}}
    @media print{.seating-tools,.seating-actions,.seating-notice{display:none!important}.seating-card{break-inside:avoid;border:0;padding:0}.seating-grid{break-inside:avoid}}
  `;
  document.head?.append(style);

  const activeClasses = () => (Array.isArray(classes) ? classes.filter(item => item.active !== false) : []);
  const safeList = value => Array.isArray(value) ? value : [];
  const when = value => value ? new Date(value).toLocaleString('ko-KR') : '—';
  const seatText = (row, col) => `${row}행 ${col}열`;
  const seatKey = (row, col) => `${row}-${col}`;
  const seatLabel = value => {
    const parts = String(value || '').split('-');
    return parts.length === 2 ? seatText(parts[0], parts[1]) : '자리 확인';
  };
  const seatQuery = classId => 'seating-state?' + new URLSearchParams({class_id: classId}).toString();
  const cloneDraft = state => {
    const layout = state.layout || {};
    return {
      layout: {rows: Number(layout.rows) || 5, cols: Number(layout.cols) || 6,
               blocked: new Set(safeList(layout.blocked))},
      assignments: new Map(safeList(state.assignments).map(item => [item.student_id, {row: item.row, col: item.col}])),
      groups: safeList(state.groups).map(group => ({id: group.id, name: group.name || '',
                                                     student_ids: safeList(group.student_ids).slice()})),
      randomized: state.randomized === true,
    };
  };

  function section(parent, title, description) {
    const box = card(parent, title);
    if (description) box.append(el('p', description, {className:'seating-help'}));
    return box;
  }
  function note(parent, message) {
    const box = el('div', message, {className:'seating-notice'});
    parent.append(box);
    return box;
  }
  function checkbox(checked) {
    const input = el('input', null, {type:'checkbox'});
    input.checked = checked === true;
    return input;
  }
  function labelled(parent, label, control) {
    const wrap = el('label', label);
    wrap.append(control);
    parent.append(wrap);
    return control;
  }
  function numberInput(value, min, max) {
    const input = el('input', null, {type:'number', min:String(min), max:String(max), value:String(value)});
    return input;
  }
  function shuffle(values) {
    for (let i = values.length - 1; i > 0; i -= 1) {
      const j = Math.floor(Math.random() * (i + 1));
      [values[i], values[j]] = [values[j], values[i]];
    }
    return values;
  }
  function groupMembersLabel(group, roster) {
    const names = new Map(roster.map(member => [member.student_id,
      (member.number ? member.number + '번 ' : '') + (member.name || '학생')]));
    return safeList(group.student_ids).map(id => names.get(id) || '이전 학생').join(', ') || '모둠원 없음';
  }

  const baseTeacherNav = teacherNavGroups;
  teacherNavGroups = function seatingTeacherNavGroups() {
    const groups = baseTeacherNav();
    const learn = groups.find(group => group.id === 'learn');
    if (learn && !learn.items.some(item => item.utility === 'seating')) {
      learn.items.push({utility:'seating', label:'자리 배치', description:'좌석과 모둠을 교사가 직접 정리'});
    }
    return groups;
  };

  const baseStudentNav = studentNavGroups;
  studentNavGroups = function seatingStudentNavGroups() {
    const groups = baseStudentNav();
    if (!groups.some(group => group.items?.some(item => item.utility === 'seating'))) {
      let records = groups.find(group => group.id === 'student-records');
      if (!records) {
        records = {id:'student-records', label:'내 기록·설정', items:[]};
        groups.push(records);
      }
      records.items.unshift({utility:'seating', label:'내 자리', description:'내 좌석과 모둠 확인'});
    }
    return groups;
  };

  const baseOpenPanel = openUtilityPanel;
  openUtilityPanel = async function openSeatingUtilityPanel(kind, group, label) {
    if (kind !== 'seating') return baseOpenPanel(kind, group, label);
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
    const content = el('div', null, {className:'utility-view seating-page'});
    add(root, context, content);
    try {
      if (role === 'student') await renderStudent(content);
      else await renderTeacher(content);
    } catch (error) {
      showError(error);
      empty(content, error.message || '자리 배치 화면을 불러오지 못했습니다.');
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
    const picker = section(root, '학급 선택', '학급별로 좌석표와 모둠을 따로 저장합니다.');
    const controls = el('div', null, {className:'seating-controls'});
    picker.append(controls);
    const select = el('select');
    option(select, '', '학급을 선택하세요');
    for (const room of rooms) option(select, room.id, room.name || '학급');
    select.value = rooms.some(room => room.id === classId) ? classId : '';
    labelled(controls, '학급', select);
    const body = el('div', null, {className:'seating-body'});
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
      try { state = await api(seatQuery(current)); }
      catch (error) { showError(error); empty(body, error.message || '좌석표를 불러오지 못했습니다.'); return; }
      if (mine !== token) return;
      drawEditor(body, state, draw);
    }
  }

  function drawEditor(root, state, refresh) {
    const draft = cloneDraft(state);
    const roster = safeList(state.roster);
    const members = new Map(roster.map(member => [member.student_id, member]));
    const content = el('div', null, {className:'seating-editor'});
    root.append(content);

    function occupantAt(row, col) {
      for (const [studentId, seat] of draft.assignments.entries()) {
        if (Number(seat.row) === Number(row) && Number(seat.col) === Number(col)) return studentId;
      }
      return null;
    }
    function groupsOf(studentId) {
      return draft.groups.filter(group => group.student_ids.includes(studentId));
    }
    function dropFromGroups(studentId) {
      for (const group of draft.groups) {
        group.student_ids = group.student_ids.filter(id => id !== studentId);
      }
    }
    function renderAll() {
      content.replaceChildren();
      drawLayout(content);
      drawGrid(content);
      drawRoster(content);
      drawGroups(content);
      drawSave(content);
      drawHistory(content);
      drawCleanup(content);
    }

    function drawLayout(parent) {
      const box = section(parent, (state.class_name || '학급') + ' · 좌석 격자',
        '행과 열을 정합니다. 교탁 쪽이 위쪽입니다. 빈 좌석이나 통로로 쓸 자리는 각 칸에서 표시할 수 있습니다.');
      const controls = el('div', null, {className:'seating-controls seating-tools'});
      const rowsInput = numberInput(draft.layout.rows, 1, 12);
      rowsInput.setAttribute('aria-label', '좌석 행 수');
      const colsInput = numberInput(draft.layout.cols, 1, 12);
      colsInput.setAttribute('aria-label', '좌석 열 수');
      labelled(controls, '행', rowsInput);
      labelled(controls, '열', colsInput);
      controls.append(button('격자 적용', () => {
        const rows = Math.min(12, Math.max(1, Number(rowsInput.value) || 1));
        const cols = Math.min(12, Math.max(1, Number(colsInput.value) || 1));
        draft.layout.rows = rows;
        draft.layout.cols = cols;
        draft.layout.blocked = new Set([...draft.layout.blocked].filter(key => {
          const [row, col] = key.split('-').map(Number);
          return row >= 1 && row <= rows && col >= 1 && col <= cols;
        }));
        for (const [studentId, seat] of [...draft.assignments.entries()]) {
          if (seat.row > rows || seat.col > cols) draft.assignments.delete(studentId);
        }
        renderAll();
      }));
      box.append(controls);
      note(box, '좌석 정보에는 학생 ID와 자리 좌표만 저장합니다. 성격·친밀도·건강·성적 메모는 입력받지 않으며, 자동 배치는 추천이 아닙니다.');
    }

    function drawGrid(parent) {
      const box = section(parent, '좌석표', '빈 좌석으로 표시한 자리에는 학생을 배치할 수 없습니다. 배치는 아래 명단에서 바꿉니다.');
      const grid = el('div', null, {className:'seating-grid'});
      grid.style.gridTemplateColumns = `repeat(${draft.layout.cols}, minmax(96px, 1fr))`;
      box.append(grid);
      for (let row = 1; row <= draft.layout.rows; row += 1) {
        for (let col = 1; col <= draft.layout.cols; col += 1) {
          const key = seatKey(row, col);
          const blocked = draft.layout.blocked.has(key);
          const studentId = occupantAt(row, col);
          const student = studentId ? members.get(studentId) : null;
          const cell = el('div', null, {className:'seating-seat' + (blocked ? ' is-blocked' : student ? ' is-taken' : '')});
          cell.append(el('span', seatText(row, col), {className:'seating-seat-label'}));
          cell.append(el('strong', blocked ? '빈 좌석' : student
            ? (student.number ? student.number + '번 ' : '') + (student.name || '학생') : '빈 좌석'));
          const toggle = checkbox(blocked);
          toggle.setAttribute('aria-label', seatText(row, col) + ' 빈 좌석으로 표시');
          toggle.onchange = () => {
            if (toggle.checked) {
              draft.layout.blocked.add(key);
              if (studentId) draft.assignments.delete(studentId);
            } else {
              draft.layout.blocked.delete(key);
            }
            renderAll();
          };
          const label = el('label', null, {className:'seating-inline'});
          label.append(toggle, el('span', '빈 좌석'));
          cell.append(label);
          grid.append(cell);
        }
      }
    }

    function drawRoster(parent) {
      const box = section(parent, '학생 명단과 배치',
        '학생마다 좌석과 모둠을 직접 고릅니다. 이미 다른 학생이 앉은 좌석과 빈 좌석은 선택할 수 없습니다.');
      const list = el('div', null, {className:'seating-list'});
      box.append(list);
      if (!roster.length) { empty(list, '현재 학급에 등록된 학생이 없습니다.'); return; }
      for (const member of roster) {
        const row = el('div', null, {className:'seating-roster-row'});
        row.append(el('strong', (member.number ? member.number + '번 ' : '') + (member.name || '학생')));
        const seat = el('select');
        seat.setAttribute('aria-label', ((member.number ? member.number + '번 ' : '') + (member.name || '학생')) + ' 좌석');
        option(seat, '', '미배치');
        const own = draft.assignments.get(member.student_id);
        for (let seatRow = 1; seatRow <= draft.layout.rows; seatRow += 1) {
          for (let seatCol = 1; seatCol <= draft.layout.cols; seatCol += 1) {
            const key = seatKey(seatRow, seatCol);
            if (draft.layout.blocked.has(key)) continue;
            const other = occupantAt(seatRow, seatCol);
            const taken = other && other !== member.student_id;
            const label = seatText(seatRow, seatCol) + (taken ? ' · 사용 중' : '');
            const node = el('option', label, {value:key});
            node.disabled = Boolean(taken);
            seat.append(node);
          }
        }
        seat.value = own ? seatKey(own.row, own.col) : '';
        seat.onchange = () => {
          const before = draft.assignments.get(member.student_id);
          if (before) draft.assignments.delete(member.student_id);
          if (seat.value) {
            const [seatRow, seatCol] = seat.value.split('-').map(Number);
            const other = occupantAt(seatRow, seatCol);
            if (other && other !== member.student_id) {
              if (before) draft.assignments.set(member.student_id, before);
              seat.value = before ? seatKey(before.row, before.col) : '';
              notice('이미 다른 학생이 앉은 좌석입니다. 먼저 그 학생을 옮겨 주세요.', true);
              return;
            }
            draft.assignments.set(member.student_id, {row:seatRow, col:seatCol});
          }
          renderAll();
        };
        const group = el('select');
        group.setAttribute('aria-label', ((member.number ? member.number + '번 ' : '') + (member.name || '학생')) + ' 모둠');
        option(group, '', '모둠 없음');
        for (const item of draft.groups) option(group, item.id, item.name);
        const current = groupsOf(member.student_id)[0];
        group.value = current ? current.id : '';
        group.onchange = () => {
          dropFromGroups(member.student_id);
          const chosen = draft.groups.find(item => item.id === group.value);
          if (chosen) chosen.student_ids.push(member.student_id);
          renderAll();
        };
        row.append(seat, group);
        list.append(row);
      }
    }

    function drawGroups(parent) {
      const box = section(parent, '모둠', '모둠은 교사가 직접 정합니다. 좌석과 모둠은 서로 독립적이며, 모둠이 같다고 같은 자리에 앉는 것은 아닙니다.');
      const list = el('div', null, {className:'seating-list'});
      box.append(list);
      for (const group of draft.groups) {
        const row = el('div', null, {className:'seating-row'});
        const info = el('div');
        info.append(el('strong', group.name));
        info.append(el('small', groupMembersLabel(group, roster)));
        row.append(info);
        row.append(button('모둠 삭제', () => {
          draft.groups = draft.groups.filter(item => item.id !== group.id);
          renderAll();
        }));
        list.append(row);
      }
      if (!draft.groups.length) empty(list, '아직 만든 모둠이 없습니다.');
      const form = el('div', null, {className:'seating-controls seating-tools'});
      const name = el('input', null, {type:'text', placeholder:'예: 1모둠', maxLength:'30'});
      name.setAttribute('aria-label', '새 모둠 이름');
      form.append(name, button('모둠 추가', () => {
        const label = name.value.trim();
        if (!label) { notice('모둠 이름을 입력해 주세요.', true); return; }
        if (draft.groups.some(item => item.name.toLocaleLowerCase() === label.toLocaleLowerCase())) {
          notice('같은 이름의 모둠이 이미 있습니다.', true); return;
        }
        if (draft.groups.length >= 12) { notice('모둠은 12개까지 만들 수 있습니다.', true); return; }
        draft.groups.push({id:'g' + Date.now().toString(36) + Math.floor(Math.random() * 1000),
                           name:label, student_ids:[]});
        renderAll();
      }));
      box.append(form);
    }

    function drawSave(parent) {
      const box = section(parent, '저장', '현재 배치와 모둠을 저장합니다. 저장할 때마다 이전 배치가 최근 10개까지 남습니다.');
      if (draft.randomized) {
        note(box, '무작위 빈자리 채우기를 포함한 배치입니다. 무작위는 추천이나 판단이 아니며, 저장 전에 선생님이 직접 확인·수정해야 합니다.');
      }
      const actions = el('div', null, {className:'seating-actions seating-tools'});
      actions.append(button('빈자리 무작위 채우기', () => {
        const assigned = new Set(draft.assignments.keys());
        const waiting = roster.filter(member => !assigned.has(member.student_id));
        const free = [];
        for (let row = 1; row <= draft.layout.rows; row += 1) {
          for (let col = 1; col <= draft.layout.cols; col += 1) {
            const key = seatKey(row, col);
            if (!draft.layout.blocked.has(key) && !occupantAt(row, col)) free.push({row, col});
          }
        }
        if (!waiting.length) { notice('배치할 학생이 없습니다.', true); return; }
        if (!free.length) { notice('남은 빈자리가 없습니다. 격자나 빈 좌석 표시를 먼저 확인해 주세요.', true); return; }
        shuffle(free);
        shuffle(waiting.slice()).slice(0, free.length).forEach((member, index) => {
          draft.assignments.set(member.student_id, free[index]);
        });
        draft.randomized = true;
        notice('무작위로 빈자리를 채웠습니다. 추천이나 판단이 아니며, 저장 전에 직접 확인해 주세요.');
        renderAll();
      }));
      actions.append(button('모든 배치 비우기', async () => {
        if (!await appConfirm('모든 좌석 배치를 비울까요? 모둠은 그대로 남습니다.', { okLabel: '비우기', danger: true })) return;
        draft.assignments.clear();
        draft.randomized = false;
        renderAll();
      }));
      actions.append(button('좌석표 인쇄', () => window.print(), true));
      actions.append(button('좌석표 저장', () => savePlan(), true));
      box.append(actions);
      function savePlan() {
        return (async () => {
          try {
            const assignments = [...draft.assignments.entries()].map(([studentId, seat]) => ({
              student_id:studentId, row:Number(seat.row), col:Number(seat.col)}));
            const groups = draft.groups.map(group => ({id:group.id, name:group.name,
                                                        student_ids:group.student_ids.slice()}));
            await api('seating-save', {
              class_id: state.class_id,
              layout: {rows:draft.layout.rows, cols:draft.layout.cols, blocked:[...draft.layout.blocked]},
              assignments, groups, randomized:draft.randomized, expected_revision:state.revision,
            });
            notice('좌석표와 모둠을 저장했습니다.');
            await refresh();
          } catch (error) { showError(error); }
        })();
      }
    }

    function drawHistory(parent) {
      const box = section(parent, '최근 배치 기록', '최근 10개 배치까지 되돌릴 수 있습니다. 기록에는 좌석·모둠과 저장 시각만 남고 행동·성격 메모는 없습니다.');
      const current = el('p', `현재 버전 ${Number(state.revision) || 0}`, {className:'seating-help'});
      box.append(current);
      const history = safeList(state.history);
      if (!history.length) { empty(box, '아직 이전 배치 기록이 없습니다.'); return; }
      for (const item of history) {
        const row = el('div', null, {className:'seating-history-row'});
        const info = el('div');
        info.append(el('strong', `버전 ${item.revision} · 좌석 ${item.assignment_count} · 모둠 ${item.group_count}`));
        info.append(el('small', `${when(item.saved_at)} · ${item.saved_by_name || '교사'}`
          + (item.randomized ? ' · 무작위 채우기 포함' : '')));
        row.append(info);
        row.append(button('이 배치로 복원', async () => {
          if (!await appConfirm(`버전 ${item.revision} 배치로 복원할까요? 현재 배치는 기록에 남습니다.`, { okLabel: '복원하기' })) return;
          try {
            await api('seating-restore', {class_id:state.class_id, expected_revision:state.revision,
                                          revision:item.revision});
            notice('이전 배치로 복원했습니다.');
            await refresh();
          } catch (error) { showError(error); }
        }));
        box.append(row);
      }
    }

    function drawCleanup(parent) {
      const room = activeClasses().find(item => item.id === state.class_id);
      if (room?.owner !== true) return;
      const box = section(parent, '좌석표 정리', '좌석·모둠·변경 이력만 지웁니다. 학생 명단과 학급 소속은 그대로입니다.');
      note(box, '학급 담당 교사만 실행할 수 있습니다. 학급 보관은 기록을 유지하므로, 정리가 필요하면 보관 전에 직접 실행해 주세요. 정리 중에는 다른 창에서 저장하지 마세요.');
      const actions = el('div', null, {className:'seating-actions'});
      actions.append(button('좌석표 기록 정리', async () => {
        if (!await appConfirm('이 학급의 좌석표·모둠·변경 이력을 모두 지웁니다. 학생 명단은 유지됩니다. 계속할까요?', { okLabel: '정리하기', danger: true })) return;
        try {
          const result = await api('seating-reset', {class_id: state.class_id, confirmed: true});
          notice(result.message || '좌석표 기록을 정리했습니다.');
          await refresh();
        } catch (error) { showError(error); }
      }, true));
      box.append(actions);
    }

    renderAll();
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
    try { state = await api(seatQuery(chosen)); }
    catch (error) { showError(error); empty(root, error.message || '내 자리를 불러오지 못했습니다.'); return; }
    const box = section(root, (state.class_name || '우리 반') + ' · 내 자리',
      '내 좌석과 내 모둠만 보입니다. 다른 학생의 자리나 모둠은 보이지 않습니다.');
    const seat = state.seat;
    const figures = el('div', null, {className:'seating-student-seat'});
    const seatCard = el('div');
    seatCard.append(el('span', '내 좌석'),
                    el('strong', seat && seat.row && seat.col ? seatText(seat.row, seat.col) : '아직 정해지지 않음'));
    figures.append(seatCard);
    const groupCard = el('div');
    groupCard.append(el('span', '내 모둠'), el('strong', state.group?.name || '모둠 없음'));
    figures.append(groupCard);
    box.append(figures);
    note(box, '자리와 모둠은 선생님이 직접 정합니다. 이 화면은 다른 학생의 자리나 모둠을 보여 주지 않으며, 자리로 성적이나 태도를 판단하지 않습니다.');
    if (state.randomized) {
      note(box, '선생님이 무작위로 빈자리를 채운 뒤 확인해 저장한 배치입니다. 무작위는 추천이나 판단이 아닙니다.');
    }
    box.append(button('과제 목록', () => render('student-home'), true));
  }
})();
