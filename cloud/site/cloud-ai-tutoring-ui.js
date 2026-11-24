'use strict';
// B15 Socratic Student AI Tutor UI.
// Guarded dialogue, 3-stage Socratic ladder, and anti-solution guardrails.
(() => {
  if (typeof teacherNavGroups !== 'function' || typeof studentNavGroups !== 'function'
      || typeof openUtilityPanel !== 'function') return;

  const style = document.createElement('style');
  style.textContent = `
    .tutor-page{display:grid;gap:18px}
    .tutor-chat-box{display:grid;gap:12px;max-height:460px;overflow-y:auto;padding:16px;background:var(--tg-surface-2);color:var(--tg-text);border:1px solid var(--tg-line);border-radius:var(--tg-radius-sm)}
    .tutor-msg{max-width:85%;padding:12px 16px;border-radius:14px;line-height:1.6;font-size:14px}
    .tutor-msg-tutor{align-self:start;background:var(--tg-surface);border:1px solid var(--tg-line);color:var(--tg-text);border-bottom-left-radius:4px}
    .tutor-msg-student{align-self:end;background:var(--tg-accent);color:var(--tg-on-accent);border-bottom-right-radius:4px}
    .tutor-chat-input{display:flex;gap:10px;margin-top:12px}
    .tutor-chat-input textarea{flex:1;min-height:60px;resize:vertical}
    .tutor-badge{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600}
    .tutor-badge-active{background:var(--tg-accent-soft);color:var(--tg-accent-text)}
    .tutor-badge-paused{background:var(--tg-warning-soft);color:var(--tg-warning)}
    .tutor-badge-closed{background:var(--tg-surface-2);color:var(--tg-text-muted)}
    .utility-notice.tutor-warning{background:var(--tg-warning-soft);border-color:var(--tg-warning)}
    .tutor-actions{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
    .tutor-reflection-box{margin-top:16px;padding:16px;background:var(--tg-accent-soft);color:var(--tg-text);border:1px solid var(--tg-line);border-radius:var(--tg-radius-sm)}
    .tutor-list{display:grid;gap:12px;margin-top:12px}
    .tutor-mt-12{margin-top:12px}
    .tutor-act-row{padding:14px;border:1px solid var(--tg-line);border-radius:var(--tg-radius-sm);display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px}
    .tutor-act-title{font-size:15px;margin-left:6px}
    .tutor-act-meta{font-size:12px;color:var(--tg-text-muted);margin-top:4px}
    .tutor-turns{font-size:12px;color:var(--tg-text-muted);margin-top:6px}
    .tutor-reflection-input{width:100%;min-height:80px}
    .tutor-danger{color:var(--tg-danger)}
    .tutor-hidden{display:none}
    .tutor-step{display:grid;gap:12px}
    .tutor-step textarea[name="tutorPromiseRules"]{min-height:11em;margin-top:6px}
    .tutor-step-head{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
    .tutor-step-head h2{margin:0;flex:1 1 auto;min-width:0}
    .tutor-step-num{display:inline-flex;align-items:center;justify-content:center;flex:0 0 auto;width:28px;height:28px;border-radius:999px;border:1px solid var(--tg-line);font-size:14px;font-weight:700;background:var(--tg-accent-soft);color:var(--tg-accent-text)}
    .tutor-step-state{font-size:13px;color:var(--tg-text-muted)}
    .tutor-step[data-step-kind="current"] .tutor-step-num{background:var(--tg-text);color:var(--tg-surface);border-color:var(--tg-text)}
    .tutor-step[data-step-kind="locked"] .tutor-step-num{background:transparent;color:var(--tg-text-muted);border-color:var(--tg-line)}
    .tutor-step button[aria-disabled="true"]{opacity:.55;cursor:not-allowed}
    @media(max-width:760px){.tutor-msg{max-width:92%}}
  `;
  document.head?.append(style);

  const activeClasses = () => (Array.isArray(classes) ? classes.filter(item => item.active !== false) : []);

  // Students have no teacher class list (global classes is empty online); memberships is the student-safe lookup.
  const studentRooms = async () => {
    const rows = await api('memberships');
    return Array.isArray(rows) ? rows.filter(row => row && row.id) : [];
  };
  const safeList = value => Array.isArray(value) ? value : [];

  function note(parent, message, isWarning=false) {
    const box = el('div', message, {className: isWarning ? 'utility-notice tutor-warning' : 'utility-notice'});
    parent.append(box);
    return box;
  }

  const baseTeacherNav = teacherNavGroups;
  teacherNavGroups = function tutoringTeacherNavGroups() {
    const groups = baseTeacherNav();
    const learn = groups.find(group => group.id === 'learn');
    if (learn && !learn.items.some(item => item.utility === 'ai-tutoring')) {
      learn.items.push({
        utility: 'ai-tutoring',
        label: 'AI 약속·학생 AI 튜터',
        description: '학급 AI 약속 정하고 튜터 열기·대화 검토'
      });
    }
    return groups;
  };

  const baseStudentNav = studentNavGroups;
  studentNavGroups = function tutoringStudentNavGroups() {
    const groups = baseStudentNav();
    let records = groups.find(group => group.id === 'student-records');
    if (!records) {
      records = {id:'student-records', label:'내 기록·설정', items:[]};
      groups.push(records);
    }
    if (!records.items.some(item => item.utility === 'ai-tutoring')) {
      records.items.push({
        utility: 'ai-tutoring',
        label: 'AI 튜터와 생각 나누기',
        description: '소크라테스식 대화로 스스로 답을 찾는 AI 튜터'
      });
    }
    return groups;
  };

  const baseOpenPanel = openUtilityPanel;
  openUtilityPanel = async function openTutoringUtilityPanel(kind, group, label) {
    if (kind !== 'ai-tutoring') return baseOpenPanel(kind, group, label);
    try { await leaveCurrentView(); } catch (error) { showError(error); return; }
    const content = mountUtilityShell(group, label, {className: 'tutor-page'});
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
      empty(content, error.message || 'AI 튜터 화면을 불러오지 못했습니다.');
    }
    renderPrimaryNav();
  };

  // ------------------------------------------------------------------ Teacher
  async function renderTeacher(root) {
    const rooms = activeClasses();
    if (!rooms.length) {
      const box = section(root, '학급이 없습니다', '학급을 먼저 만들고 학생을 등록해 주세요.');
      box.append(button('학급·학생 관리', () => render('classes'), true));
      return;
    }

    if (!classId || !rooms.some(r => r.id === classId)) {
      empty(root, '위쪽에서 학급을 골라 주세요.');
      return;
    }
    const roomId = classId;
    section(root, 'AI 약속·학생 AI 튜터',
      '교사가 학습 주제와 대화 한도(최대 10턴)를 정하고, 정답 대행을 차단하는 3단계 소크라테스식 발문으로 학생의 사고를 유도합니다.');

    note(root, '안전 및 개인정보 보호: 학생 실명과 학번은 AI 프롬프트에 전송되지 않으며, 대화 기록은 교사 검토 목적으로 학급 내 보존되고 언제든 즉시 삭제할 수 있습니다.');

    const room = rooms.find(r => r.id === roomId);
    const canAssign = !!room && (room.owner === true || safeList(room.permissions).includes('assign'));
    const stepsHost = el('div', null, {className:'tutor-page'});
    root.append(stepsHost);
    let sessionListDiv = null;
    let rulesBox = null;

    const dateText = value => {
      const d = new Date(value);
      return Number.isNaN(d.getTime()) ? '' : `${d.getFullYear()}. ${d.getMonth() + 1}. ${d.getDate()}.`;
    };

    function step(number, title, stateText, kind) {
      const box = el('section', null, {className:'card tutor-step'});
      box.dataset.stepKind = kind;
      const head = el('div', null, {className:'tutor-step-head'});
      head.append(el('span', String(number), {className:'tutor-step-num'}), el('h2', title),
        el('span', stateText, {className:'tutor-step-state'}));
      box.append(head);
      stepsHost.append(box);
      return box;
    }

    async function draw() {
      stepsHost.replaceChildren();
      rulesBox = null;
      const [promise, status, actResult] = await Promise.all([
        api('ai-promise?class_id=' + encodeURIComponent(roomId)).catch(error => ({loadError: error})),
        api('ai-promise-status?class_id=' + encodeURIComponent(roomId)).catch(() => null),
        api('ai-tutoring-activities?class_id=' + encodeURIComponent(roomId))
          .then(list => ({list: safeList(list)})).catch(error => ({loadError: error}))
      ]);
      const promiseKnown = !promise.loadError;
      const promiseSaved = promiseKnown && !!promise.updated_at;
      const activities = actResult.list || [];
      // Narrow lock: only an unsaved promise and no activity at all. Existing activities and reviews stay open.
      const createLocked = promiseKnown && !promiseSaved && !actResult.loadError && activities.length === 0;

      // Step 1: class promise
      const one = step(1, '학급 AI 약속 정하기',
        promiseSaved ? '저장함 · ' + dateText(promise.updated_at) : (promiseKnown ? '저장 전' : ''),
        promiseSaved ? 'done' : 'current');
      if (!promiseKnown) {
        one.append(el('p', promise.loadError.message || '학급 약속을 불러오지 못했습니다.'));
      } else {
        if (!promiseSaved) one.append(el('p', '아래는 기본 약속입니다. 학급에 맞게 고쳐 저장해 주세요.', {className:'utility-help'}));
        const rules = field(one, '규칙 (한 줄에 하나, 각 300자 이내)', 'tutorPromiseRules', safeList(promise.rules).join('\n'), 'textarea');
        rulesBox = rules;
        if (canAssign) {
          one.append(button('학급 약속 저장', async () => {
            const lines = rules.value.split('\n').map(r => r.trim()).filter(Boolean);
            if (!lines.length) { notice('규칙을 한 줄 이상 적어 주세요.'); return; }
            await api('ai-promise-save', {class_id: roomId, rules: lines});
            notice('학급 약속을 저장했습니다.');
            await draw();
          }));
        } else rules.readOnly = true;
        one.append(el('p', '약속을 고쳐도 이미 한 동의는 그대로 남습니다. 크게 바꿨다면 학생들에게 다시 읽어 보라고 알려 주세요.', {className:'utility-help'}));
      }

      // Step 2: consent status (names shown only for students who have not agreed)
      const two = step(2, '학생 동의 현황', status ? `${status.acknowledged}/${status.total}명` : '',
        status && status.total > 0 && status.acknowledged === status.total ? 'done' : 'current');
      if (!status) {
        two.append(el('p', '동의 현황을 불러오지 못했습니다.'));
      } else {
        if (!status.total) two.append(el('p', '이 학급에 학생이 없습니다.'));
        else two.append(el('p', `${status.total}명 중 ${status.acknowledged}명 동의`));
        const waiting = safeList(status.students).filter(item => !item.acknowledged_at);
        if (waiting.length) {
          const details = el('details');
          details.append(el('summary', `아직 동의하지 않은 학생 ${waiting.length}명`));
          const ul = el('ul');
          waiting.forEach(item => ul.append(el('li', `${item.number ? item.number + '번 ' : ''}${item.name}`)));
          details.append(ul);
          two.append(details);
        }
        two.append(el('p', "학생은 학생 화면의 '학급 AI 사용 약속'에서 읽고 확인 기록을 남깁니다. 동의하지 않은 학생은 튜터를 시작할 수 없습니다.", {className:'utility-help'}));
      }

      // Step 3: tutor activities
      const three = step(3, '튜터 활동 열기',
        createLocked ? '잠김 · 약속을 저장하면 열려요' : (activities.length ? `활동 ${activities.length}개` : ''),
        createLocked ? 'locked' : 'current');
      three.append(el('h3', '개설된 튜터링 활동 목록'));
      const actListDiv = el('div', null, {className:'tutor-list'});
      three.append(actListDiv);
      const createBtnBox = el('div', null, {className:'tutor-actions tutor-mt-12'});
      const createBtn = button('새 AI 튜터링 활동 만들기', async () => {
        if (createLocked) {
          notice('먼저 ①에서 학급 AI 약속을 저장해 주세요.');
          if (rulesBox && typeof rulesBox.focus === 'function') rulesBox.focus();
          return;
        }
        await showCreateModal(roomId);
      }, true);
      if (createLocked) createBtn.setAttribute('aria-disabled', 'true');
      createBtnBox.append(createBtn);
      three.append(createBtnBox);
      three.append(el('h3', '학생 참여 및 대화·성찰 검토'));
      sessionListDiv = el('div', null, {className:'tutor-mt-12'});
      three.append(sessionListDiv);

      renderActivityRows(actListDiv, actResult);
    }

    // Pause/resume must send the activity's current revision. The teacher list does not carry it; the detail does.
    async function changeStatus(act, status, doneMessage) {
      try {
        let revision = act.revision;
        let detail = null;
        if (!Number.isInteger(revision)) {
          detail = await api('ai-tutoring-activity-detail?activity_id=' + encodeURIComponent(act.id));
          revision = detail.revision;
        }
        const payload = {
          activity_id: act.id, class_id: roomId, title: act.title, topic: act.topic, status, expected_revision: revision
        };
        if (detail) {
          // The server rewrites these on every save, so pass the stored values back instead of letting defaults win.
          payload.max_turns = detail.max_turns;
          if (detail.instructions) payload.instructions = detail.instructions;
        }
        await api('ai-tutoring-activity-save', payload);
        notice(doneMessage);
      } catch (e) {
        if (e && e.status === 409) notice('다른 곳에서 먼저 바뀌었습니다. 목록을 다시 불러옵니다.');
        else { showError(e); return; }
      }
      await draw();
    }

    function renderActivityRows(actListDiv, actResult) {
      if (actResult.loadError) {
        actListDiv.append(el('p', actResult.loadError.message || '활동 목록을 불러오지 못했습니다.'));
        return;
      }
      const activities = actResult.list;
      if (!activities.length) {
        actListDiv.append(el('p', '아직 개설된 AI 튜터링 활동이 없습니다. 아래 버튼을 눌러 새 활동을 만들어 보세요.'));
        return;
      }
      activities.forEach(act => {
        const row = el('div', null, {className:'tutor-act-row'});
        const info = el('div');
        const badgeClass = act.status === 'active' ? 'tutor-badge-active' : (act.status === 'paused' ? 'tutor-badge-paused' : 'tutor-badge-closed');
        const badgeText = act.status === 'active' ? '진행 중' : (act.status === 'paused' ? '일시 중지' : '종료됨');
        info.append(
          el('span', badgeText, {className: 'tutor-badge ' + badgeClass}),
          el('strong', ' ' + act.title, {className:'tutor-act-title'}),
          el('div', '주제: ' + act.topic + ' · 최대 대화 한도: ' + act.max_turns + '턴', {className:'tutor-act-meta'})
        );
        row.append(info);

        const btns = el('div', null, {className:'tutor-actions'});
        btns.append(button('학생 대화 현황 보기', () => loadSessions(act.id, act.title), true));
        if (act.status === 'active') {
          btns.append(button('일시 중지 (Kill Switch)', () =>
            changeStatus(act, 'paused', '활동을 일시 중지했습니다. 학생의 대화가 잠시 차단됩니다.'), true));
        } else if (act.status === 'paused') {
          btns.append(button('다시 시작', () => changeStatus(act, 'active', '활동을 다시 시작했습니다.'), true));
        }
        row.append(btns);
        actListDiv.append(row);
      });
    }

    async function loadSessions(actId, actTitle) {
      sessionListDiv.replaceChildren();
      sessionListDiv.append(el('h3', `[${actTitle}] 학생 대화 및 성찰 목록`));

      let detail;
      try {
        detail = await api('ai-tutoring-activity-detail?activity_id=' + encodeURIComponent(actId));
      } catch (err) {
        sessionListDiv.append(el('p', err.message || '세션 목록을 불러오지 못했습니다.'));
        return;
      }

      const sessions = safeList(detail.sessions);
      if (!sessions.length) {
        sessionListDiv.append(el('p', '아직 이 활동에 참여한 학생이 없습니다.'));
        return;
      }

      const table = el('table', null, {className:'adaptive-table'});
      table.innerHTML = `
        <thead>
          <tr>
            <th>학생 ID</th>
            <th>대화 진행 (턴 수)</th>
            <th>배움 성찰 제출</th>
            <th>교사 검토</th>
            <th>작업</th>
          </tr>
        </thead>
      `;
      const tbody = el('tbody');
      sessions.forEach(s => {
        const tr = el('tr');
        tr.append(el('td', s.student_id));
        tr.append(el('td', `${s.turn_count} / ${detail.max_turns}턴`));
        tr.append(el('td', s.has_reflection ? '제출 완료' : '미제출'));
        tr.append(el('td', s.teacher_reviewed ? '검토 완료' : '대기'));

        const actTd = el('td');
        const bBox = el('div', null, {className:'tutor-actions'});
        bBox.append(button('대화 원문 확인', () => showSessionModal(actId, s.student_id), true));
        bBox.append(button('즉시 삭제', async () => {
          if (!await appConfirm('이 학생의 대화 기록을 즉시 영구 삭제할까요?', { okLabel: '삭제', danger: true })) return;
          try {
            await api('ai-tutoring-session-delete', {activity_id: actId, student_id: s.student_id});
            notice('대화 기록을 삭제했습니다.');
            await loadSessions(actId, actTitle);
          } catch (e) { showError(e); }
        }, true));
        actTd.append(bBox);
        tr.append(actTd);
        tbody.append(tr);
      });
      table.append(tbody);
      sessionListDiv.append(table);
    }

    async function showSessionModal(actId, stuId) {
      let sess;
      try {
        sess = await api(`ai-tutoring-session-detail?activity_id=${encodeURIComponent(actId)}&student_id=${encodeURIComponent(stuId)}`);
      } catch (err) { showError(err); return; }

      const win = await appPrompt(
        `[${sess.student_name} 학생 대화 기록]\n` +
        safeList(sess.messages).map(m => `[${m.role === 'student' ? '학생' : 'AI 튜터'}] ${m.text}`).join('\n\n') +
        `\n\n[학생 배움 성찰]\n${sess.reflection || '(미제출)'}\n\n교사 피드백 코멘트를 남기시겠습니까? (취소 시 닫힘)`,
        { okLabel: '저장하기' }
      );
      if (win !== null && win.trim()) {
        try {
          await api('ai-tutoring-session-review', {
            activity_id: actId, student_id: stuId, teacher_comment: win.trim(), expected_revision: sess.revision
          });
          notice('검토 코멘트를 저장했습니다.');
        } catch (e) { showError(e); }
      }
    }

    async function showCreateModal(cId) {
      const title = await appPrompt('활동 제목을 입력하세요:', { value: '분수 덧셈 생각 돋보기', okLabel: '입력하기' });
      if (!title) return;
      const topic = await appPrompt('학습 주제 또는 핵심 개념을 입력하세요:', { value: '분모가 다른 분수의 덧셈과 통분 원리', okLabel: '개설하기' });
      if (!topic) return;
      try {
        await api('ai-tutoring-activity-save', {
          class_id: cId, title: title.trim(), topic: topic.trim(), max_turns: 10, status: 'active'
        });
        notice('AI 튜터링 활동을 개설했습니다.');
        await draw();
      } catch (e) { showError(e); }
    }

    await draw();
  }

  // ------------------------------------------------------------------ Student
  async function renderStudent(root) {
    const rooms = await studentRooms();
    const chosen = rooms.some(room => room.id === classId) ? classId : rooms[0]?.id;
    if (!chosen) {
      section(root, '학급 정보가 없습니다', '선생님께 학급 등록을 확인해 주세요.').append(
        button('과제 목록', () => render('student-home'), true));
      return;
    }

    let activities = [];
    try {
      activities = await api('ai-tutoring-activities?class_id=' + encodeURIComponent(chosen));
    } catch (e) { activities = []; }

    if (!activities.length) {
      section(root, '진행 중인 AI 튜터 활동이 없습니다', '선생님이 AI 튜터 활동을 열어주면 이곳에 표시됩니다.').append(
        button('과제 목록', () => render('student-home'), true));
      return;
    }

    const act = activities[0];
    const mainBox = section(root, `AI 튜터: ${act.title}`,
      `학습 주제: ${act.topic} · 생각쑥쑥 AI 튜터는 정답을 직접 알려주지 않고 스스로 답을 찾도록 돕습니다.`);

    const chatContainer = el('div', null, {className:'tutor-chat-box'});
    mainBox.append(chatContainer);

    const turnCounter = el('div', '대화 진행 중...', {className:'tutor-turns'});
    mainBox.append(turnCounter);

    const inputArea = el('div', null, {className:'tutor-chat-input'});
    const textarea = el('textarea', null, {placeholder:'문제를 풀다가 궁금한 점이나 내 생각을 적어보세요...'});
    const sendBtn = button('질문 보내기', onSend, true);
    inputArea.append(textarea, sendBtn);
    mainBox.append(inputArea);

    const reflectionArea = el('div', null, {className:'tutor-reflection-box tutor-hidden'});
    reflectionArea.append(el('h3', '오늘의 배움 성찰'));
    reflectionArea.append(el('p', 'AI 튜터와 대화하며 새롭게 알게 된 점이나 스스로 해결한 방법을 적어보세요.', {className:'utility-help'}));
    const refTextarea = el('textarea', null, {className:'tutor-reflection-input'});
    reflectionArea.append(refTextarea);
    reflectionArea.append(button('배움 성찰 제출하고 마치기', onSubmitReflection, true));
    mainBox.append(reflectionArea);

    let session = null;

    async function loadSession() {
      try {
        session = await api('ai-tutoring-session-start', {activity_id: act.id});
      } catch (err) {
        if (err.code === 'AI_PROMISE_REQUIRED') {
          chatContainer.append(el('p', 'AI 튜터를 이용하기 전에 먼저 학급의 "AI 약속"을 확인하고 서약해야 합니다.', {className:'tutor-danger'}));
          inputArea.style.display = 'none';
          return;
        }
        showError(err);
        return;
      }
      renderMessages();
    }

    function renderMessages() {
      chatContainer.replaceChildren();
      const msgs = safeList(session.messages);
      msgs.forEach(m => {
        const bubble = el('div', m.text, {
          className: 'tutor-msg ' + (m.role === 'student' ? 'tutor-msg-student' : 'tutor-msg-tutor')
        });
        chatContainer.append(bubble);
      });
      chatContainer.scrollTop = chatContainer.scrollHeight;

      turnCounter.textContent = `대화 턴: ${session.turn_count} / ${session.max_turns}회`;

      if (session.status === 'completed' || session.has_reflection) {
        inputArea.style.display = 'none';
        reflectionArea.style.display = 'none';
        turnCounter.textContent = '배움 성찰 제출이 완료되었습니다. 선생님이 대화와 성찰을 확인하십니다.';
      } else if (session.turn_count >= session.max_turns) {
        inputArea.style.display = 'none';
        reflectionArea.style.display = 'block';
        turnCounter.textContent = `최대 대화 횟수(${session.max_turns}회)를 모두 사용했습니다. 아래 배움 성찰을 작성해 주세요.`;
      } else {
        reflectionArea.style.display = 'block';
      }
    }

    async function onSend() {
      const text = textarea.value.trim();
      if (!text) return;
      textarea.value = '';
      try {
        const res = await api('ai-tutoring-chat', {activity_id: act.id, message: text});
        session.turn_count = res.turn_count;
        session.messages.push({role: 'student', text: text});
        session.messages.push({role: 'tutor', text: res.response});
        renderMessages();
      } catch (err) { showError(err); }
    }

    async function onSubmitReflection() {
      const text = refTextarea.value.trim();
      if (!text) { appAlert('배움 성찰을 1문장 이상 적어주세요.'); return; }
      try {
        await api('ai-tutoring-reflection-submit', {activity_id: act.id, reflection: text});
        notice('배움 성찰을 제출했습니다!');
        session.status = 'completed';
        renderMessages();
      } catch (err) { showError(err); }
    }

    await loadSession();
  }
})();
