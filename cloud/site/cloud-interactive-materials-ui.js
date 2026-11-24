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
    .quest-nodes-grid{display:grid;grid-template-columns:repeat(auto-fill, minmax(280px, 1fr));gap:16px;margin-top:14px}
    .quest-node-box{padding:14px;border:2px solid var(--tg-line);border-radius:var(--tg-radius-sm);background:var(--tg-surface-2);color:var(--tg-text);position:relative}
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
    .quest-choice-item{padding:8px 10px;background:var(--tg-surface);border:1px solid var(--tg-line);border-radius:8px;font-size:13px;display:flex;justify-content:space-between;align-items:center}
    .quest-choice-correct{border-left:4px solid var(--chart-done)}
    .quest-choice-branch{font-size:11px;color:var(--tg-text-muted)}
    .quest-actions{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:12px}
    .quest-actions-end{justify-content:flex-end}
    .quest-list{display:grid;gap:12px;margin-top:12px}
    .quest-modal{position:fixed;inset:0;background:color-mix(in srgb, var(--tg-text) 50%, transparent);display:flex;align-items:center;justify-content:center;z-index:9999;padding:16px}
    .quest-modal-box{background:var(--tg-surface);color:var(--tg-text);border:1px solid var(--tg-line);border-radius:var(--tg-radius);padding:24px;width:100%;display:grid;gap:14px}
    .quest-modal-box.wide{max-width:850px;max-height:90vh;overflow-y:auto}
    .quest-modal-box.narrow{max-width:480px}
    .quest-modal-box input,.quest-modal-box select,.quest-modal-box textarea{min-height:38px;border:1px solid var(--tg-line);border-radius:8px;padding:8px 10px;font:inherit;background:var(--tg-surface);color:var(--tg-text)}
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
    @media(max-width:760px){.quest-player-card{padding:18px}}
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
        }));
        if (closed) {
          actions.append(button('다시 내기', async () => {
            try {
              await api('interactive-material-assign', {class_id: r.class_id, material_id: r.material_id});
              notice('학급에 퀘스트를 다시 냈습니다.');
              await loadRuns();
            } catch (e) { showError(e); }
          }));
        } else {
          actions.append(button('배정 취소', async () => {
            if (!await appConfirm(`'${r.title}' 퀘스트를 이 학급에서 닫을까요? 학생 진행 기록은 남습니다.`, {okLabel:'배정 취소', danger:true})) return;
            try {
              await api('interactive-material-unassign', {class_id: r.class_id, material_id: r.material_id});
              notice('배정을 취소했습니다.');
              await loadRuns();
            } catch (e) { showError(e); }
          }));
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
        actions.append(button('편집', () => showAuthorModal(m.id)));
        actions.append(button('학급에 내기', () => showAssignModal(m.id, m.title)));
        actions.append(button(m.is_shared ? '공유 취소' : '자료실 공유', async () => {
          try {
            await api('interactive-material-share', {material_id: m.id, is_shared: !m.is_shared});
            notice(m.is_shared ? '공유를 취소했습니다.' : '자료실에 공유했습니다!');
            await loadMyMaterials();
            await loadShared();
          } catch (e) { showError(e); }
        }));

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
            await loadMyMaterials();
          } catch (e) { showError(e); }
        }, true));

        item.append(info, actions);
        sharedListDiv.append(item);
      });
    }

    // Modal: Authoring Editor
    async function showAuthorModal(materialId) {
      const modal = el('div', null, {className:'quest-modal'});
      const box = el('div', null, {className:'quest-modal-box wide'});
      modal.append(box);

      box.append(el('h2', materialId ? '퀘스트 편집' : '새 퀘스트 제작'));

      let data = {
        title: '', subject: '과학', grade_band: '3~4학년군', description: '',
        start_node_id: 'n1',
        nodes: [
          {id: 'n1', title: '시작 미션: 상황 관찰', body: '햇볕 아래 둔 물컵의 수면 높이가 줄어들었습니다. 물은 어디로 갔을까요?', choices: [
            {id: 'c1', text: '공기 중으로 날아갔다 (증발)', is_correct: true, next_node_id: 'n2', feedback: '정답입니다! 물이 눈에 보이지 않는 수증기로 변했습니다.'},
            {id: 'c2', text: '컵 바닥으로 스며들었다', is_correct: false, next_node_id: 'h1', feedback: '유리컵은 물이 통과할 수 없습니다. 힌트를 확인해 보세요.'}
          ], hint_node_id: 'h1', is_terminal: false},
          {id: 'h1', title: '힌트 카드: 컵 관찰', body: '유리컵 바닥을 손으로 만져보세요. 젖어 있나요? 물은 컵 밖 공기 중으로 흩어집니다.', choices: [
            {id: 'c3', text: '다시 관찰하러 가기', is_correct: true, next_node_id: 'n1', feedback: '좋아요! 다시 선택해 보세요.'}
          ], hint_node_id: null, is_terminal: false},
          {id: 'n2', title: '최종 미션: 탐구 성공', body: '축하합니다! 증발 현상을 바르게 이해하고 퀘스트를 완료했습니다.', choices: [], hint_node_id: null, is_terminal: true}
        ],
        revision: 0
      };

      if (materialId) {
        try {
          data = await api('interactive-material-detail?material_id=' + encodeURIComponent(materialId));
        } catch (err) {
          showError(err);
          modal.remove();
          return;
        }
      }

      const titleInput = el('input', null, {value: data.title || '', placeholder:'예: 초등 과학 - 증발 탐구 퀘스트'});
      const subjectInput = el('input', null, {value: data.subject || '과학'});
      const subjectListId = 'material-subject-options';
      subjectInput.setAttribute('list', subjectListId);
      const subjectList = el('datalist', null, {id: subjectListId});
      SUBJECT_OPTIONS.forEach(name => subjectList.append(el('option', null, {value: name})));
      const descInput = el('textarea', null, {value: data.description || '', rows: 2, placeholder:'탐구 상황과 목표 설명'});

      box.append(labelled('자료 제목', titleInput));
      box.append(labelled('교과', subjectInput));
      box.append(subjectList);
      box.append(labelled('자료 설명', descInput));

      const nodesSection = el('div', null, {style:'display:grid;gap:12px;margin-top:10px;'});
      nodesSection.append(el('h3', '카드 및 분기 구성 (최대 30개)'));
      const nodesContainer = el('div', null, {className:'quest-nodes-grid'});
      nodesSection.append(nodesContainer);
      box.append(nodesSection);

      function renderNodes() {
        nodesContainer.replaceChildren();
        data.nodes.forEach((n, idx) => {
          const isStart = n.id === data.start_node_id;
          const nodeCard = el('div', null, {
            className: 'quest-node-box ' + (isStart ? 'quest-node-start' : (n.is_terminal ? 'quest-node-terminal' : ''))
          });

          const badges = el('div', null, {className:'quest-badges'});
          if (isStart) badges.append(el('span', '시작 카드', {className:'quest-badge quest-badge-start'}));
          if (n.is_terminal) badges.append(el('span', '종료 카드', {className:'quest-badge quest-badge-end'}));
          badges.append(el('span', `ID: ${n.id}`, {className:'quest-badge quest-badge-id'}));
          nodeCard.append(badges);

          nodeCard.append(el('strong', n.title));
          nodeCard.append(el('p', n.body, {className:'utility-help quest-node-body'}));

          const choiceList = el('div', null, {className:'quest-choices-list'});
          (n.choices || []).forEach(c => {
            const cItem = el('div', null, {
              className: 'quest-choice-item ' + (c.is_correct ? 'quest-choice-correct' : '')
            });
            cItem.append(el('span', c.text));
            cItem.append(el('span', `→ ${c.next_node_id || '(현재)'}`, {className:'quest-choice-branch'}));
            choiceList.append(cItem);
          });
          nodeCard.append(choiceList);

          const cardActions = el('div', null, {className:'quest-actions', style:'margin-top:8px;'});
          if (!isStart) {
            cardActions.append(button('시작 카드로 지정', () => {
              data.start_node_id = n.id;
              renderNodes();
            }));
          }
          nodeCard.append(cardActions);

          nodesContainer.append(nodeCard);
        });
      }

      renderNodes();

      const footer = el('div', null, {className:'quest-actions', style:'justify-content:flex-end;margin-top:16px;'});
      footer.append(button('취소', () => modal.remove()));
      footer.append(button('저장', async () => {
        const payload = {
          material_id: materialId || undefined,
          expected_revision: materialId ? data.revision : undefined,
          title: titleInput.value.trim(),
          subject: subjectInput.value.trim(),
          description: descInput.value.trim(),
          start_node_id: data.start_node_id,
          nodes: data.nodes
        };
        try {
          await api('interactive-material-save', payload);
          notice('퀘스트를 성공적으로 저장했습니다!');
          modal.remove();
          await loadMyMaterials();
        } catch (err) { showError(err); }
      }, true));

      box.append(footer);
      document.body.append(modal);
    }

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

      box.append(el('h2', '퀘스트 학급 배정'));
      box.append(el('p', `'${materialTitle}' 자료를 학급에 배정합니다. 배정 시점의 복사본(스냅샷)이 생성되어 학생들의 풀이가 안전하게 보호됩니다.`, {className:'utility-help'}));

      const sel = el('select', null);
      rooms.forEach(r => sel.append(el('option', r.name || r.id, {value: r.id})));
      if (rooms.some(r => r.id === classId)) sel.value = classId;
      box.append(labelled('배정할 학급 선택', sel));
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
      footer.append(button('배정하기', async () => {
        try {
          await api('interactive-material-assign', {class_id: sel.value, material_id: materialId});
          notice('학급에 퀘스트를 배정했습니다!');
          modal.remove();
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
