'use strict';
// B15 Socratic Student AI Tutor UI.
// Guarded dialogue, 3-stage Socratic ladder, and anti-solution guardrails.
(() => {
  if (typeof teacherNavGroups !== 'function' || typeof studentNavGroups !== 'function'
      || typeof openUtilityPanel !== 'function') return;

  const style = document.createElement('style');
  style.textContent = `
    .tutor-page{display:grid;gap:18px}.tutor-card{padding:20px}
    .tutor-card h2,.tutor-card h3{margin:0 0 8px}.tutor-help{color:var(--muted);line-height:1.65;font-size:13px}
    .tutor-controls{display:flex;align-items:end;gap:12px;flex-wrap:wrap}.tutor-page label{display:grid;gap:6px;font-size:13px;font-weight:650;color:var(--ink)}
    .tutor-page input,.tutor-page select,.tutor-page textarea{min-height:38px;border:1px solid var(--line);border-radius:8px;padding:8px 10px;font:inherit;background:var(--surface);color:var(--ink)}
    .tutor-chat-box{display:grid;gap:12px;max-height:460px;overflow-y:auto;padding:16px;background:var(--surface-muted);border:1px solid var(--line);border-radius:12px}
    .tutor-msg{max-width:85%;padding:12px 16px;border-radius:14px;line-height:1.6;font-size:14px}
    .tutor-msg-tutor{align-self:start;background:#fff;border:1px solid #e2e8f0;color:#1e293b;border-bottom-left-radius:4px}
    .tutor-msg-student{align-self:end;background:#0284c7;color:#fff;border-bottom-right-radius:4px}
    .tutor-chat-input{display:flex;gap:10px;margin-top:12px}
    .tutor-chat-input textarea{flex:1;min-height:60px;resize:vertical}
    .tutor-badge{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600}
    .tutor-badge-active{background:#e8f5e9;color:#2e7d32}
    .tutor-badge-paused{background:#fff3e0;color:#b26a00}
    .tutor-badge-closed{background:var(--surface-muted);color:var(--muted)}
    .tutor-notice{padding:12px 14px;border-radius:9px;background:#eff6ff;border:1px solid #bfdbfe;color:#1e40af;font-size:13px;line-height:1.6}
    .tutor-warning{padding:12px 14px;border-radius:9px;background:#fff7ed;border:1px solid #fed7aa;color:#9a3412;font-size:13px;line-height:1.6}
    .tutor-actions{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
    .tutor-reflection-box{margin-top:16px;padding:16px;background:rgba(34,197,94,.12);border:1px solid var(--line);border-radius:12px}
    @media(max-width:760px){.tutor-card{padding:16px}.tutor-msg{max-width:92%}}
  `;
  document.head?.append(style);

  const activeClasses = () => (Array.isArray(classes) ? classes.filter(item => item.active !== false) : []);
  const safeList = value => Array.isArray(value) ? value : [];

  // el(tag, text, props) takes props as its 3rd argument, so a control has to be appended.
  function labelled(text, control) {
    const wrap = el('label', text);
    wrap.append(control);
    return wrap;
  }
  function section(parent, title, description) {
    const box = card(parent, title);
    if (description) box.append(el('p', description, {className:'tutor-help'}));
    return box;
  }

  function note(parent, message, isWarning=false) {
    const box = el('div', message, {className: isWarning ? 'tutor-warning' : 'tutor-notice'});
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
        label: '학생 AI 튜터',
        description: '소크라테스식 발문 튜터링 개설 및 대화·성찰 검토'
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
    const content = el('div', null, {className:'utility-view tutor-page'});
    add(root, context, content);
    try {
      if (role === 'student') await renderStudent(content);
      else await renderTeacher(content);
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

    const pickerBox = section(root, '학급 선택 및 AI 튜터링 관리',
      '교사가 학습 주제와 대화 한도(최대 10턴)를 정하고, 정답 대행을 차단하는 3단계 소크라테스식 발문으로 학생의 사고를 유도합니다.');
    const controls = el('div', null, {className:'tutor-controls'});
    const roomSelect = el('select');
    rooms.forEach(r => option(roomSelect, r.id, r.name));
    if (classId && rooms.some(r => r.id === classId)) roomSelect.value = classId;

    controls.append(labelled('학급', roomSelect));
    pickerBox.append(controls);

    note(root, '안전 및 개인정보 보호: 학생 실명과 학번은 AI 프롬프트에 전송되지 않으며, 대화 기록은 교사 검토 목적으로 학급 내 보존되고 언제든 즉시 삭제할 수 있습니다.');

    const actCard = section(root, '개설된 튜터링 활동 목록');
    const actListDiv = el('div', null, {style:'display:grid;gap:12px;margin-top:12px;'});
    actCard.append(actListDiv);

    // Create activity button
    const createBtnBox = el('div', null, {className:'tutor-actions', style:'margin-top:12px;'});
    createBtnBox.append(button('새 AI 튜터링 활동 만들기', () => showCreateModal(roomSelect.value), true));
    actCard.append(createBtnBox);

    const sessionCard = section(root, '학생 참여 및 대화·성찰 검토');
    const sessionListDiv = el('div', null, {style:'margin-top:12px;'});
    sessionCard.append(sessionListDiv);

    async function loadActivities() {
      actListDiv.replaceChildren();
      sessionListDiv.replaceChildren();
      const cId = roomSelect.value;
      if (!cId) return;

      let activities = [];
      try {
        activities = await api('ai-tutoring-activities?class_id=' + encodeURIComponent(cId));
      } catch (err) {
        actListDiv.append(el('p', err.message || '활동 목록을 불러오지 못했습니다.'));
        return;
      }

      if (!activities.length) {
        actListDiv.append(el('p', '아직 개설된 AI 튜터링 활동이 없습니다. 위 버튼을 눌러 새 활동을 만들어 보세요.'));
        return;
      }

      activities.forEach(act => {
        const row = el('div', null, {
          style: 'padding:14px;border:1px solid #e2e8f0;border-radius:10px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;'
        });
        const info = el('div');
        const badgeClass = act.status === 'active' ? 'tutor-badge-active' : (act.status === 'paused' ? 'tutor-badge-paused' : 'tutor-badge-closed');
        const badgeText = act.status === 'active' ? '진행 중' : (act.status === 'paused' ? '일시 중지' : '종료됨');
        info.append(
          el('span', badgeText, {className: 'tutor-badge ' + badgeClass}),
          el('strong', ' ' + act.title, {style:'font-size:15px;margin-left:6px;'}),
          el('div', '주제: ' + act.topic + ' · 최대 대화 한도: ' + act.max_turns + '턴', {style:'font-size:12px;color:#64748b;margin-top:4px;'})
        );
        row.append(info);

        const btns = el('div', null, {className:'tutor-actions'});
        btns.append(button('학생 대화 현황 보기', () => loadSessions(act.id, act.title)));

        if (act.status === 'active') {
          btns.append(button('일시 중지 (Kill Switch)', async () => {
            try {
              await api('ai-tutoring-activity-save', {
                activity_id: act.id, class_id: cId, title: act.title, topic: act.topic, status: 'paused', expected_revision: 0
              });
              notice('활동을 일시 중지했습니다. 학생의 대화가 잠시 차단됩니다.');
              await loadActivities();
            } catch (e) { showError(e); }
          }));
        } else if (act.status === 'paused') {
          btns.append(button('다시 시작', async () => {
            try {
              await api('ai-tutoring-activity-save', {
                activity_id: act.id, class_id: cId, title: act.title, topic: act.topic, status: 'active', expected_revision: 0
              });
              notice('활동을 다시 시작했습니다.');
              await loadActivities();
            } catch (e) { showError(e); }
          }));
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
        bBox.append(button('대화 원문 확인', () => showSessionModal(actId, s.student_id)));
        bBox.append(button('즉시 삭제', async () => {
          if (!await appConfirm('이 학생의 대화 기록을 즉시 영구 삭제할까요?', { okLabel: '삭제', danger: true })) return;
          try {
            await api('ai-tutoring-session-delete', {activity_id: actId, student_id: s.student_id});
            notice('대화 기록을 삭제했습니다.');
            await loadSessions(actId, actTitle);
          } catch (e) { showError(e); }
        }));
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
        await loadActivities();
      } catch (e) { showError(e); }
    }

    roomSelect.addEventListener('change', loadActivities);
    await loadActivities();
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

    const turnCounter = el('div', '대화 진행 중...', {style:'font-size:12px;color:#64748b;margin-top:6px;'});
    mainBox.append(turnCounter);

    const inputArea = el('div', null, {className:'tutor-chat-input'});
    const textarea = el('textarea', null, {placeholder:'문제를 풀다가 궁금한 점이나 내 생각을 적어보세요...'});
    const sendBtn = button('질문 보내기', onSend, true);
    inputArea.append(textarea, sendBtn);
    mainBox.append(inputArea);

    const reflectionArea = el('div', null, {className:'tutor-reflection-box', style:'display:none;'});
    reflectionArea.append(el('h3', '오늘의 배움 성찰'));
    reflectionArea.append(el('p', 'AI 튜터와 대화하며 새롭게 알게 된 점이나 스스로 해결한 방법을 적어보세요.', {className:'tutor-help'}));
    const refTextarea = el('textarea', null, {style:'width:100%;min-height:80px;'});
    reflectionArea.append(refTextarea);
    reflectionArea.append(button('배움 성찰 제출하고 마치기', onSubmitReflection, true));
    mainBox.append(reflectionArea);

    let session = null;

    async function loadSession() {
      try {
        session = await api('ai-tutoring-session-start', {activity_id: act.id});
      } catch (err) {
        if (err.code === 'AI_PROMISE_REQUIRED') {
          chatContainer.append(el('p', 'AI 튜터를 이용하기 전에 먼저 학급의 "AI 약속"을 확인하고 서약해야 합니다.', {style:'color:#dc2626;'}));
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
