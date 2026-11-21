'use strict';
// B19 In-App Classroom Focus Mode UI (E05, C06).
// Teacher-guided focus session, student activity shortcut, help request access, and zero spyware.
(() => {
  if (typeof teacherNavGroups !== 'function' || typeof studentNavGroups !== 'function'
      || typeof openUtilityPanel !== 'function') return;

  const style = document.createElement('style');
  style.textContent = `
    .focus-page{display:grid;gap:18px}
    .focus-controls{display:flex;align-items:end;gap:12px;flex-wrap:wrap}
    .focus-status-box{padding:16px 20px;border-radius:var(--tg-radius-sm);border:2px solid var(--tg-accent);background:var(--tg-accent-soft);color:var(--tg-text);display:grid;gap:8px}
    .focus-status-inactive{border-color:var(--tg-line);background:var(--tg-surface-2)}
    .focus-status-title{font-size:18px;font-weight:700;color:var(--tg-text)}
    .focus-status-kicker{font-size:12px;font-weight:700;color:var(--tg-accent-text);text-transform:uppercase}
    .focus-status-note{margin:0;color:var(--tg-text)}
    .focus-status-idle{color:var(--tg-text-muted);font-size:15px}
    .focus-actions{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-top:12px}
    .focus-hud-banner{padding:16px 20px;border-radius:var(--tg-radius);background:var(--tg-accent);color:var(--tg-on-accent);display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:14px;box-shadow:var(--tg-shadow)}
    .focus-hud-title{font-size:17px;font-weight:700;margin:0 0 4px}
    .focus-hud-note{font-size:13px;line-height:1.5;margin:0}
    .focus-hud-kicker{font-size:12px;margin-bottom:2px;font-weight:600}
    .focus-hud-buttons{display:flex;gap:8px;align-items:center}
    .focus-hud-area{margin-top:14px}
    @media(max-width:760px){.focus-hud-banner{flex-direction:column;align-items:flex-start}}
  `;
  document.head?.append(style);

  const activeClasses = () => (Array.isArray(classes) ? classes.filter(item => item.active !== false) : []);

  function note(parent, message) {
    const box = el('div', message, {className:'utility-notice'});
    parent.append(box);
    return box;
  }

  const baseTeacherNav = teacherNavGroups;
  teacherNavGroups = function focusTeacherNavGroups() {
    const groups = baseTeacherNav();
    const live = groups.find(group => group.id === 'live');
    if (live && !live.items.some(item => item.utility === 'class-focus')) {
      live.items.push({
        utility: 'class-focus',
        label: '수업 집중 모드',
        description: '현재 수업 활동 안내 및 앱 내부 집중 세션 제어'
      });
    }
    return groups;
  };

  const baseStudentNav = studentNavGroups;
  studentNavGroups = function focusStudentNavGroups() {
    const groups = baseStudentNav();
    let records = groups.find(group => group.id === 'student-records');
    if (!records) {
      records = {id:'student-records', label:'내 기록·설정', items:[]};
      groups.push(records);
    }
    if (!records.items.some(item => item.utility === 'class-focus')) {
      records.items.push({
        utility: 'class-focus',
        label: '지금 집중할 수업 활동',
        description: '선생님이 안내하는 현재 수업 활동 바로가기 및 복귀'
      });
    }
    return groups;
  };

  const baseOpenPanel = openUtilityPanel;
  openUtilityPanel = async function openFocusUtilityPanel(kind, group, label) {
    if (kind !== 'class-focus') return baseOpenPanel(kind, group, label);
    try { await leaveCurrentView(); } catch (error) { showError(error); return; }
    const content = mountUtilityShell(group, label, {className: 'focus-page'});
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
      empty(content, error.message || '수업 집중 화면을 불러오지 못했습니다.');
    }
    renderPrimaryNav();
  };

  // ------------------------------------------------------------------ Teacher
  async function renderTeacher(root) {
    const rooms = activeClasses();
    if (!rooms.length) {
      section(root, '학급이 없습니다', '학급을 먼저 만들고 학생을 등록해 주세요.');
      return;
    }

    if (!classId || !rooms.some(room => room.id === classId)) {
      empty(root, '위쪽에서 학급을 골라 주세요.');
      return;
    }
    const roomId = classId;

    helpNote(root, '안전 및 학생 권리 보호: 생각쑥쑥 내부 활동 안내에 한정되며, 학생의 브라우저 잠금, 화면 캡처, 외부 탭 감시 등 침해성 관제는 일체 수행하지 않습니다.', '학생은 언제든 도움 요청이나 복귀 경로를 이용할 수 있습니다.');

    const statusCard = section(root, '현재 집중 상태');
    const statusDiv = el('div', null, {className:'focus-status-box focus-status-inactive'});
    statusCard.append(statusDiv);

    const configCard = section(root, '집중 활동 설정 및 시작');
    const typeSelect = el('select', null, {name:'focusType'});
    [
      {val: 'assignment', label: '배정된 서술형 과제'},
      {val: 'quest', label: '탐구 퀘스트 안내'},
      {val: 'inquiry', label: '탐구실 활동 안내'},
      {val: 'game', label: '수업 게임 안내'},
      {val: 'custom', label: '직접 입력하는 수업 안내'}
    ].forEach(t => typeSelect.append(el('option', t.label, {value: t.val})));

    const assignmentSelect = el('select', null, {name:'focusAssignment'});
    const titleInput = el('input', null, {name:'focusTitle', placeholder:'직접 안내할 활동 제목'});
    const noteInput = el('textarea', null, {rows: 2, placeholder:'학생들에게 보여줄 수업 안내 및 지침 (예: 25분간 카드를 풀고 질문이 있으면 도움 요청을 누르세요)'});
    const durInput = el('input', null, {type: 'number', min: 5, max: 180, value: 30});

    configCard.append(labelled('활동 유형', typeSelect));
    configCard.append(labelled('학급 전체에 배정된 과제', assignmentSelect));
    configCard.append(labelled('직접 안내 제목 (과제 외 활동)', titleInput));
    configCard.append(el('p', '서술형 과제에는 바로가기가 제공됩니다. 다른 활동은 제목과 안내를 표시합니다.', {className:'utility-help'}));
    configCard.append(labelled('수업 안내 말씀', noteInput));
    configCard.append(labelled('집중 시간 (분, 5~180분)', durInput));
    function refreshAssignmentOptions() {
      assignmentSelect.replaceChildren();
      option(assignmentSelect, '', '과제를 선택해 주세요');
      (Array.isArray(assignments) ? assignments : []).filter(a => a.class_id === roomId
        && !a.student_id && a.status === 'published').forEach(a =>
        option(assignmentSelect, a.id, a.problem_title || a.title || '과제'));
      // 고를 과제가 하나뿐이면 미리 골라 둔다. 빈 "과제를 선택해 주세요" 항목은 그대로 남는다.
      if (assignmentSelect.children.length === 2) assignmentSelect.value = assignmentSelect.children[1].value;
    }
    refreshAssignmentOptions();

    const actButtons = el('div', null, {className:'focus-actions'});
    // 칸 아래 안내로 알리고, 옛 번들처럼 도우미가 없거나 칸이 화면에 없으면 알림창으로 대신한다.
    const fieldHint = (input, message) => {
      if (typeof appFieldError === 'function' && appFieldError(input, message)) return;
      appAlert(message);
    };
    const startBtn = button('수업 집중 모드 시작', async () => {
      const t = titleInput.value.trim();
      if (typeSelect.value === 'assignment' && !assignmentSelect.value) { fieldHint(assignmentSelect, '과제를 선택해 주세요.'); return; }
      if (typeSelect.value !== 'assignment' && !t) { fieldHint(titleInput, '활동 제목을 입력해 주세요.'); return; }
      try {
        await api('focus-session-start', {
          class_id: roomId,
          activity_type: typeSelect.value,
          activity_id: typeSelect.value === 'assignment' ? assignmentSelect.value : '',
          activity_title: t,
          instruction_note: noteInput.value.trim(),
          duration_minutes: parseInt(durInput.value, 10) || 30
        });
        notice('수업 집중 모드를 시작했습니다!');
        await loadStatus();
      } catch (e) { showError(e); }
    }, true);

    const endBtn = button('수업 집중 모드 종료', async () => {
      try {
        await api('focus-session-end', {class_id: roomId});
        notice('수업 집중 모드를 종료했습니다.');
        await loadStatus();
      } catch (e) { showError(e); }
    });

    // Hidden until the first status arrives so neither button flashes.
    startBtn.hidden = true;
    endBtn.hidden = true;
    const settingInputs = [typeSelect, assignmentSelect, titleInput, noteInput, durInput];
    actButtons.append(startBtn, endBtn);
    configCard.append(actButtons);

    async function loadStatus() {
      statusDiv.replaceChildren();
      const cId = roomId;
      if (!cId) return;

      let st = null;
      try {
        st = await api('focus-session-state?class_id=' + encodeURIComponent(cId));
      } catch (e) {
        statusDiv.append(el('p', e.message || '상태를 불러오지 못했습니다.'));
        return;
      }

      const running = !!(st && st.active);
      startBtn.hidden = running;
      endBtn.hidden = !running;
      settingInputs.forEach(input => { input.disabled = running; });

      if (running) {
        statusDiv.className = 'focus-status-box';
        statusDiv.append(el('div', '진행 중인 집중 세션', {className:'focus-status-kicker'}));
        statusDiv.append(el('div', st.activity_title, {className:'focus-status-title'}));
        if (st.instruction_note) {
          statusDiv.append(el('p', `선생님 안내: ${st.instruction_note}`, {className:'focus-status-note'}));
        }
        if (st.ends_at) {
          statusDiv.append(el('div', `예정 종료 시각: ${st.ends_at}`, {className:'utility-help'}));
        }
      } else {
        statusDiv.className = 'focus-status-box focus-status-inactive';
        statusDiv.append(el('div', '현재 진행 중인 집중 세션이 없습니다.', {className:'focus-status-title focus-status-idle'}));
        statusDiv.append(el('p', '새로운 집중 활동을 설정하고 시작해 보세요.', {className:'utility-help'}));
      }
    }

    await loadStatus();
  }

  // ------------------------------------------------------------------ Student
  async function renderStudent(root) {
    const rooms = await api('memberships');
    let classId = Array.isArray(rooms) && rooms.length ? rooms[0].id : '';

    const cardBox = section(root, '지금 집중할 수업 활동', '선생님이 안내하는 현재 수업 활동을 확인하고 언제든 바로 복귀할 수 있습니다.');
    const classPicker = el('select', null, {name:'focusClass'});
    (Array.isArray(rooms) ? rooms : []).forEach(room => option(classPicker, room.id, room.name || '학급'));
    cardBox.append(labelled('학급 선택', classPicker));
    classPicker.onchange = () => { classId = classPicker.value; loadStudentFocus().catch(showError); };
    const hudArea = el('div', null, {className:'focus-hud-area'});
    cardBox.append(hudArea);

    async function loadStudentFocus() {
      hudArea.replaceChildren();
      if (!classId) {
        hudArea.append(el('p', '학급 정보를 확인할 수 없습니다.'));
        return;
      }

      let st = null;
      try {
        st = await api('focus-session-state?class_id=' + encodeURIComponent(classId));
      } catch (e) {
        hudArea.append(el('p', e.message || '집중 세션을 조회할 수 없습니다.'));
        return;
      }

      if (st && st.active) {
        const banner = el('div', null, {className:'focus-hud-banner'});
        const left = el('div', null);
        left.append(el('div', '지금은 수업 집중 시간입니다', {className:'focus-hud-kicker'}));
        left.append(el('h2', st.activity_title, {className:'focus-hud-title'}));
        if (st.instruction_note) {
          left.append(el('p', `선생님 말씀: ${st.instruction_note}`, {className:'focus-hud-note'}));
        }

        const right = el('div', null, {className:'focus-hud-buttons'});
        if (st.activity_type === 'assignment' && st.activity_id) {
          right.append(button('지금 과제 열기', () => studentAnswer($('workspace'), st.activity_id), true));
          right.append(button('선생님께 도움 요청', async () => {
            const result = await api('help-request', {class_id: classId, context_type:'assignment', context_id:st.activity_id});
            notice(result.message);
          }, true));
        } else {
          right.append(button('내 과제 목록 열기', () => render('dashboard'), true));
          left.append(el('p', '과제 화면에서 선생님께 도움을 요청할 수 있어요.', {className:'focus-hud-note'}));
        }
        banner.append(left, right);
        hudArea.append(banner);
      } else {
        hudArea.append(el('p', '현재 별도로 지정된 집중 활동이 없습니다. 자유롭게 과제나 탐구 활동을 진행하세요.', {className:'utility-help'}));
      }
    }

    await loadStudentFocus();
  }
})();
