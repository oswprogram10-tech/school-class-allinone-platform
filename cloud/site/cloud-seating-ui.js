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
    .seating-page{display:grid;grid-template-columns:minmax(0,1fr);gap:18px}
    .seating-controls{display:flex;align-items:end;gap:12px;flex-wrap:wrap}
    .seating-page input[type=checkbox]{min-height:auto;width:18px;height:18px}
    .seating-inline{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
    .seating-grid{--seating-seat-min:96px;display:grid;gap:8px;margin-top:14px;overflow:auto;padding-bottom:4px;touch-action:pan-x pan-y}
    .seating-seat{display:grid;align-content:start;gap:6px;min-height:86px;padding:10px;border:1px solid var(--tg-line);border-radius:var(--tg-radius-sm);background:var(--tg-surface);color:var(--tg-text);transition:background .12s var(--tg-ease),border-color .12s var(--tg-ease)}
    .seating-seat:focus-visible,.seating-chip-student:focus-visible,.seating-unseated:focus-visible{outline:2px solid var(--tg-focus);outline-offset:2px}
    .seating-seat.is-drop-target,.seating-unseated.is-drop-target{border-color:var(--tg-accent);background:var(--tg-accent-soft);box-shadow:0 0 0 2px var(--tg-accent)}
    .seating-seat.is-drop-blocked{border-color:var(--tg-danger);background:var(--tg-danger-soft)}
    .seating-seat-check{align-self:end;font-size:12px;color:var(--tg-text-muted)}
    .seating-empty-text{font-size:13px;color:var(--tg-text-muted)}
    .seating-chip-student{display:inline-flex;align-items:center;max-width:100%;min-height:32px;padding:4px 10px;border:1px solid var(--tg-line-strong);border-radius:var(--tg-radius-pill);background:var(--tg-surface);color:var(--tg-text);font:inherit;font-size:14px;font-weight:600;cursor:grab;touch-action:none;user-select:none;-webkit-user-select:none;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    .seating-chip-student.is-picked{background:var(--tg-accent);border-color:var(--tg-accent);color:var(--tg-on-accent)}
    .seating-chip-student.is-dragging{opacity:.45}
    .seating-drag-ghost{position:fixed;z-index:1000;left:0;top:0;pointer-events:none;padding:6px 12px;border-radius:var(--tg-radius-pill);background:var(--tg-accent);color:var(--tg-on-accent);font-size:14px;font-weight:700;box-shadow:var(--tg-shadow);transition:none;white-space:nowrap}
    .seating-unseated{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin-top:14px;padding:12px;border:1px dashed var(--tg-line-strong);border-radius:var(--tg-radius-sm);background:var(--tg-surface-2);color:var(--tg-text)}
    .seating-unseated-title{flex:0 0 100%;font-size:13px;font-weight:700;color:var(--tg-text)}
    .seating-fold{margin-top:4px}.seating-fold>summary{cursor:pointer;font-weight:700;color:var(--tg-text);min-height:32px}
    .seating-live{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
    .seating-pick-hint{margin:8px 0 0;font-size:13px;font-weight:600;color:var(--tg-accent-text)}
    .seating-seat.is-blocked{background:var(--tg-surface-2);border-style:dashed;color:var(--tg-text-muted)}
    .seating-seat.is-taken{background:var(--tg-accent-soft);border-color:var(--tg-accent)}
    .seating-seat-label{font-size:12px;color:var(--tg-text-muted)}.seating-seat strong{font-size:14px;color:inherit}
    .seating-list{display:grid;gap:8px;margin-top:12px}.seating-row{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:12px;align-items:center;padding:10px 12px;border:1px solid var(--tg-line);border-radius:9px;background:var(--tg-surface-2);color:var(--tg-text)}
    .seating-row small{display:block;color:var(--tg-text-muted);font-weight:400;line-height:1.5}
    .seating-roster-row{display:grid;grid-template-columns:minmax(120px,1fr) 160px 170px;gap:10px;align-items:center;padding:9px 10px;border-bottom:1px solid var(--tg-line);font-size:13px}
    .seating-actions{display:flex;gap:10px;flex-wrap:wrap;margin-top:12px}
    .seating-history-row{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:10px;align-items:center;padding:9px 10px;border-bottom:1px solid var(--tg-line);font-size:13px}
    .seating-student-seat{display:flex;gap:18px;flex-wrap:wrap;margin-top:12px}
    .seating-student-seat div{padding:16px 20px;border-radius:var(--tg-radius-sm);background:var(--tg-accent-soft);color:var(--tg-text);min-width:150px}
    .seating-student-seat strong{display:block;font-size:26px;color:var(--tg-accent-text)}.seating-student-seat span{font-size:12px;color:var(--tg-text-muted)}
    .seating-chip{display:inline-block;padding:2px 8px;border-radius:999px;background:var(--tg-surface-2);font-size:12px;color:var(--tg-text-muted)}
    @media(max-width:760px){.seating-row,.seating-roster-row,.seating-history-row{grid-template-columns:1fr}}
    @media(max-width:480px){
      .seating-grid{--seating-seat-min:64px}
      .seating-seat{padding:6px;font-size:12px}.seating-seat strong,.seating-seat-label,.seating-chip-student,.seating-empty-text{font-size:12px}
      .seating-unseated{position:sticky;bottom:0;z-index:5;max-height:40vh;overflow:auto;box-shadow:var(--tg-shadow)}
    }
    @media(prefers-reduced-motion:reduce){.seating-seat,.seating-drag-ghost{transition:none}}
    @media print{.seating-tools,.seating-actions,.seating-unseated,.seating-fold,.seating-pick-hint,.seating-page .utility-notice{display:none!important}.seating-grid{break-inside:avoid}}
  `;
  document.head?.append(style);

  const activeClasses = () => (Array.isArray(classes) ? classes.filter(item => item.active !== false) : []);

  // Students have no teacher class list (global classes is empty online); memberships is the student-safe lookup.
  const studentRooms = async () => {
    const rows = await api('memberships');
    return Array.isArray(rows) ? rows.filter(row => row && row.id) : [];
  };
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

  function note(parent, message) {
    const box = el('div', message, {className:'utility-notice'});
    parent.append(box);
    return box;
  }
  function checkbox(checked) {
    const input = el('input', null, {type:'checkbox'});
    input.checked = checked === true;
    return input;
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
      learn.items.push({utility:'seating', label:'자리 배치', description:'좌석과 모둠 정하기'});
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
    try { await leaveCurrentView(); } catch (error) { showError(error); return; }
    const content = mountUtilityShell(group, label, {className: 'seating-page'});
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
    if (!classId || !rooms.some(room => room.id === classId)) {
      empty(root, '위쪽에서 학급을 골라 주세요.');
      return;
    }
    const body = el('div', null, {className:'seating-body'});
    root.append(body);
    const current = classId;
    let token = 0;
    await draw();

    async function draw() {
      const mine = ++token;
      body.replaceChildren();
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
    const live = el('div', null, {className:'seating-live'});
    live.setAttribute('role', 'status');
    live.setAttribute('aria-live', 'polite');
    root.append(live, content);
    let picked = null;      // student id chosen for tap-then-tap placement
    let drag = null;        // active pointer interaction
    let rosterOpen = false; // keeps the select-list fold open across redraws
    const announce = message => { live.textContent = message; };
    const nameOf = studentId => {
      const member = members.get(studentId) || {};
      return (member.number ? member.number + '번 ' : '') + (member.name || '학생');
    };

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
    // The only place seat assignments change from the seating board. targetKey is 'row-col'
    // or null/'' for "no seat yet". Returns true when something changed.
    function placeStudent(studentId, targetKey) {
      if (!members.has(studentId)) return false;
      const before = draft.assignments.get(studentId) || null;
      if (targetKey === null || targetKey === undefined || targetKey === '') {
        if (!before) return false;
        draft.assignments.delete(studentId);
        picked = null;
        renderAll(studentId);
        announce(nameOf(studentId) + ' 자리 없음으로 옮김');
        return true;
      }
      const [row, col] = String(targetKey).split('-').map(Number);
      if (!(row >= 1 && row <= draft.layout.rows && col >= 1 && col <= draft.layout.cols)) return false;
      if (draft.layout.blocked.has(seatKey(row, col))) {
        notice('빈 좌석에는 앉힐 수 없습니다.', true);
        return false;
      }
      const other = occupantAt(row, col);
      if (other === studentId) return false;
      draft.assignments.set(studentId, {row, col});
      let message;
      if (other) {
        if (before) draft.assignments.set(other, {row: before.row, col: before.col});
        else draft.assignments.delete(other);
        message = nameOf(studentId) + ' ↔ ' + nameOf(other) + ' 자리 바꿈';
      } else {
        message = nameOf(studentId) + ' → ' + seatText(row, col);
      }
      picked = null;
      renderAll(studentId);
      announce(message);
      return true;
    }
    function pick(studentId) {
      if (picked === studentId) {
        picked = null;
        renderAll(studentId);
        announce(nameOf(studentId) + ' 선택 해제');
        return;
      }
      picked = studentId;
      renderAll(studentId);
      announce(nameOf(studentId) + ' 선택됨. 옮길 좌석을 누르세요. Esc로 취소.');
    }
    function markTarget(state, node) {
      if (state.target === node) return;
      if (state.target) {
        state.target.classList.remove('is-drop-target');
        state.target.classList.remove('is-drop-blocked');
      }
      state.target = node;
      if (node) node.classList.add(node.classList.contains('is-blocked') ? 'is-drop-blocked' : 'is-drop-target');
    }
    function cancelDrag() {
      if (!drag) return;
      const state = drag;
      drag = null;
      if (state.raf && typeof cancelAnimationFrame === 'function') cancelAnimationFrame(state.raf);
      if (state.ghost) state.ghost.remove();
      state.chip.classList.remove('is-dragging');
      markTarget(state, null);
    }
    function targetUnder(x, y) {
      const hit = document.elementFromPoint(x, y);
      const node = hit && hit.closest ? hit.closest('[data-seat]') : null;
      return node && content.contains(node) ? node : null;
    }
    function autoScroll(state) {
      if (drag !== state || !state.active) return;
      const edge = 60;
      const height = window.innerHeight || 0;
      if (state.y < edge) window.scrollBy(0, -8);
      else if (state.y > height - edge) window.scrollBy(0, 8);
      markTarget(state, targetUnder(state.x, state.y));
      state.raf = requestAnimationFrame(() => autoScroll(state));
    }
    // Pointer Events (mouse, touch, pen). A press only becomes a drag after moving more than 6px;
    // until then it stays a normal click, which drives the tap-then-tap flow.
    function attachChip(chip, studentId) {
      chip.onpointerdown = event => {
        if (event.button !== 0 || drag) return;
        try { chip.setPointerCapture(event.pointerId); } catch (error) { /* not capturable */ }
        drag = {id: studentId, chip, pointerId: event.pointerId, startX: event.clientX, startY: event.clientY,
                x: event.clientX, y: event.clientY, active: false, ghost: null, target: null, raf: 0};
      };
      chip.onpointermove = event => {
        const state = drag;
        if (!state || state.chip !== chip || event.pointerId !== state.pointerId) return;
        state.x = event.clientX; state.y = event.clientY;
        if (!state.active) {
          if (Math.hypot(state.x - state.startX, state.y - state.startY) <= 6) return;
          state.active = true;
          state.ghost = el('div', chip.textContent, {className: 'seating-drag-ghost'});
          document.body.append(state.ghost);
          chip.classList.add('is-dragging');
          state.raf = requestAnimationFrame(() => autoScroll(state));
        }
        state.ghost.style.left = (state.x + 10) + 'px';
        state.ghost.style.top = (state.y + 10) + 'px';
        markTarget(state, targetUnder(state.x, state.y));
      };
      chip.onpointerup = event => {
        const state = drag;
        if (!state || state.chip !== chip || event.pointerId !== state.pointerId) return;
        if (!state.active) { drag = null; return; }   // a tap: the click handler takes over
        const node = targetUnder(event.clientX, event.clientY);
        const seat = node ? node.getAttribute('data-seat') : null;
        chip.dataset.dragged = '1';                   // swallow the click that follows a drag
        cancelDrag();
        if (seat !== null) placeStudent(studentId, seat);
      };
      chip.onpointercancel = () => { if (drag && drag.chip === chip) cancelDrag(); };
      chip.onlostpointercapture = () => { if (drag && drag.chip === chip) cancelDrag(); };
      chip.onclick = event => {
        if (event && event.stopPropagation) event.stopPropagation();
        if (chip.dataset.dragged) { delete chip.dataset.dragged; return; }
        const holder = chip.parentElement;
        const seat = holder && holder.getAttribute ? holder.getAttribute('data-seat') : '';
        // With another student picked, pressing a seated student's name targets that seat.
        if (picked && picked !== studentId && seat) { placeStudent(picked, seat); return; }
        pick(studentId);
      };
    }
    function studentChip(studentId) {
      const chip = el('button', nameOf(studentId), {type: 'button', className: 'seating-chip-student'});
      chip.setAttribute('data-student', studentId);
      chip.setAttribute('aria-pressed', picked === studentId ? 'true' : 'false');
      if (picked === studentId) chip.classList.add('is-picked');
      attachChip(chip, studentId);
      return chip;
    }
    content.onkeydown = event => {
      if (event.key !== 'Escape') return;
      if (drag) { cancelDrag(); announce('끌기를 취소했습니다.'); return; }
      if (picked) { const was = picked; picked = null; renderAll(was); announce('선택을 취소했습니다.'); }
    };
    // Redraws replace every node, so keyboard focus is put back on the moved student's chip (or on
    // whatever seat/chip had it) to keep the keyboard flow going.
    function renderAll(focusStudentId) {
      cancelDrag();
      const active = typeof document.activeElement === 'object' && document.activeElement && content.contains(document.activeElement)
        ? document.activeElement : null;
      const wantStudent = focusStudentId || (active && active.getAttribute ? active.getAttribute('data-student') : null);
      const wantSeat = !wantStudent && active && active.getAttribute ? active.getAttribute('data-seat') : null;
      content.replaceChildren();
      drawLayout(content);
      drawGrid(content);
      drawUnseated(content);
      drawRoster(content);
      drawGroups(content);
      drawSave(content);
      drawHistory(content);
      drawCleanup(content);
      if ((wantStudent || wantSeat !== null) && typeof content.querySelectorAll === 'function') {
        const attr = wantStudent ? 'data-student' : 'data-seat';
        const value = wantStudent || wantSeat;
        const target = [...content.querySelectorAll('[' + attr + ']')].find(node => node.getAttribute(attr) === value);
        if (target && typeof target.focus === 'function') target.focus({preventScroll: true});
      }
    }

    function drawLayout(parent) {
      const box = section(parent, (state.class_name || '학급') + ' · 좌석 격자',
        '행과 열을 정합니다. 교탁 쪽이 위쪽입니다. 빈 좌석이나 통로로 쓸 자리는 각 칸에서 표시할 수 있습니다.');
      const controls = el('div', null, {className:'seating-controls seating-tools'});
      const rowsInput = numberInput(draft.layout.rows, 1, 12);
      rowsInput.setAttribute('aria-label', '좌석 행 수');
      const colsInput = numberInput(draft.layout.cols, 1, 12);
      colsInput.setAttribute('aria-label', '좌석 열 수');
      controls.append(labelled('행', rowsInput));
      controls.append(labelled('열', colsInput));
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
      const box = section(parent, '좌석표', '학생 이름을 끌어 좌석에 놓거나, 이름을 누른 뒤 좌석을 누르세요. 앉은 자리에 놓으면 두 학생이 자리를 바꿉니다. 빈 좌석으로 표시한 자리에는 앉힐 수 없습니다.');
      if (picked) {
        box.append(el('p', nameOf(picked) + ' 선택됨. 옮길 좌석을 누르세요. Esc로 취소.', {className: 'seating-pick-hint'}));
      }
      const grid = el('div', null, {className:'seating-grid'});
      grid.style.gridTemplateColumns = `repeat(${draft.layout.cols}, minmax(var(--seating-seat-min), 1fr))`;
      box.append(grid);
      for (let row = 1; row <= draft.layout.rows; row += 1) {
        for (let col = 1; col <= draft.layout.cols; col += 1) {
          const key = seatKey(row, col);
          const blocked = draft.layout.blocked.has(key);
          const studentId = occupantAt(row, col);
          const cell = el('div', null, {className:'seating-seat' + (blocked ? ' is-blocked' : studentId ? ' is-taken' : '')});
          cell.setAttribute('data-seat', key);
          cell.setAttribute('role', 'button');
          cell.setAttribute('tabindex', '0');
          cell.setAttribute('aria-label', seatText(row, col) + ', '
            + (blocked ? '빈 좌석(앉을 수 없음)' : studentId ? nameOf(studentId) : '비어 있음'));
          cell.append(el('span', seatText(row, col), {className:'seating-seat-label'}));
          if (blocked) cell.append(el('strong', '빈 좌석'));
          else if (studentId) cell.append(studentChip(studentId));
          else cell.append(el('span', '비어 있음', {className:'seating-empty-text'}));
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
          const label = el('label', null, {className:'seating-inline seating-seat-check'});
          label.append(toggle, el('span', '빈 좌석'));
          label.onclick = event => { if (event && event.stopPropagation) event.stopPropagation(); };
          cell.append(label);
          const dropHere = () => { if (picked) placeStudent(picked, key); };
          cell.onclick = dropHere;
          cell.onkeydown = event => {
            if (event.target !== cell || (event.key !== 'Enter' && event.key !== ' ')) return;
            event.preventDefault();
            dropHere();
          };
          grid.append(cell);
        }
      }
    }

    function drawUnseated(parent) {
      const waiting = roster.filter(member => !draft.assignments.has(member.student_id));
      const zone = el('div', null, {className:'seating-unseated'});
      zone.setAttribute('data-seat', '');
      zone.setAttribute('role', 'button');
      zone.setAttribute('tabindex', '0');
      zone.setAttribute('aria-label', '아직 자리 없음 칸, 학생 ' + waiting.length + '명');
      zone.append(el('span', '아직 자리 없음 (' + waiting.length + '명)', {className:'seating-unseated-title'}));
      if (!waiting.length) zone.append(el('span', '모든 학생이 자리에 앉았습니다.', {className:'seating-empty-text'}));
      for (const member of waiting) zone.append(studentChip(member.student_id));
      const dropHere = () => { if (picked) placeStudent(picked, null); };
      zone.onclick = dropHere;
      zone.onkeydown = event => {
        if (event.target !== zone || (event.key !== 'Enter' && event.key !== ' ')) return;
        event.preventDefault();
        dropHere();
      };
      parent.append(zone);
    }

    function drawRoster(parent) {
      const fold = el('details', null, {className:'seating-fold'});
      fold.open = rosterOpen;
      fold.ontoggle = () => { rosterOpen = fold.open === true; };
      fold.append(el('summary', '목록으로 고르기'));
      parent.append(fold);
      const box = section(fold, '학생 명단과 배치',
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
          if (!placeStudent(member.student_id, seat.value || null)) {
            const current = draft.assignments.get(member.student_id);
            seat.value = current ? seatKey(current.row, current.col) : '';
          }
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
        }, true));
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
      const current = el('p', `현재 버전 ${Number(state.revision) || 0}`, {className:'utility-help'});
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
        }, true));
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
    const rooms = await studentRooms();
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
