'use strict';
// B14 Adaptive Diagnostics and Personalized Learning Paths UI.
// Rule-based prerequisite branching with mandatory Teacher Gate.
// Students see only their own concept progress and teacher-approved learning activities.
(() => {
  if (typeof teacherNavGroups !== 'function' || typeof studentNavGroups !== 'function'
      || typeof openUtilityPanel !== 'function') return;

  const style = document.createElement('style');
  style.textContent = `
    .adaptive-page{display:grid;gap:18px}.adaptive-card{padding:20px;border:1px solid #dfe7ec;border-radius:14px;background:#fff}
    .adaptive-card h2,.adaptive-card h3{margin:0 0 8px}.adaptive-help{color:#687985;line-height:1.65;font-size:13px}
    .adaptive-controls{display:flex;align-items:end;gap:12px;flex-wrap:wrap}.adaptive-page label{display:grid;gap:6px;font-size:13px;font-weight:650;color:#455762}
    .adaptive-page input,.adaptive-page select,.adaptive-page textarea{min-height:38px;border:1px solid #d7e0e6;border-radius:8px;padding:8px 10px;font:inherit;background:#fff;color:#243440}
    .adaptive-table-wrap{overflow-x:auto;margin-top:14px}
    .adaptive-table{width:100%;border-collapse:collapse;font-size:13px}
    .adaptive-table th,.adaptive-table td{padding:10px 12px;border-bottom:1px solid #edf1f3;text-align:left}
    .adaptive-table th{background:#f8fafb;color:#475965;font-weight:650}
    .adaptive-badge{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600}
    .badge-remedial{background:#fff3e0;color:#b26a00}
    .badge-advanced{background:#e8f5e9;color:#2e7d32}
    .badge-pending{background:#f3f4f6;color:#4b5563}
    .badge-approved{background:#e0f2fe;color:#0369a1}
    .badge-dismissed{background:#fef2f2;color:#991b1b}
    .adaptive-reason{font-size:12px;color:#556975;line-height:1.45;margin-top:4px}
    .adaptive-notice{padding:12px 14px;border-radius:9px;background:#f0f9ff;border:1px solid #bae6fd;color:#0369a1;font-size:13px;line-height:1.6}
    .adaptive-actions{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
    .adaptive-student-box{padding:18px;border-radius:12px;background:#f8fafc;border:1px solid #e2e8f0;margin-top:12px}
    .adaptive-concept-list{display:grid;gap:8px;margin-top:10px}
    .adaptive-concept-item{display:flex;justify-content:space-between;align-items:center;padding:10px 14px;background:#fff;border:1px solid #edf2f7;border-radius:8px}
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

  // ------------------------------------------------------------------ Teacher
  async function renderTeacher(root) {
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

    controls.append(
      el('label', '학급', roomSelect),
      el('label', '진단 경로', pathSelect)
    );
    pickerBox.append(controls);

    if (!safeList(paths).length) {
      note(root, '등록된 진단 경로가 없습니다. 문제은행 문항과 성취기준을 연결한 진단 경로를 먼저 만들어 주세요.');
      return;
    }

    const mainCard = section(root, '진단 현황 및 추천 검토 (Teacher Gate)',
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
          tdEvidence.append(el('span', '응답 대기', {style:'color:#8a979f;'}));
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
          tdRec.append(el('span', '진단 후 산출 예정', {style:'color:#8a979f;'}));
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
          actBox.append(el('span', '—', {style:'color:#8a979f;'}));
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
        studentBox.append(el('div', '선생님 말씀: ' + next.teacher_note, {style:'margin-top:6px;font-size:13px;color:#475569;'}));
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
