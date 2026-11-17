'use strict';
// B16 Visual Interactive Materials & Quest Authoring UI (E08, E12).
// Visual branching card editor, class assignment, free library clone, and student quest playback.
(() => {
  if (typeof teacherNavGroups !== 'function' || typeof studentNavGroups !== 'function'
      || typeof openUtilityPanel !== 'function') return;

  const style = document.createElement('style');
  style.textContent = `
    .quest-page{display:grid;gap:18px}.quest-card{padding:20px}
    .quest-card h2,.quest-card h3{margin:0 0 8px}.quest-help{color:var(--muted);line-height:1.65;font-size:13px}
    .quest-controls{display:flex;align-items:end;gap:12px;flex-wrap:wrap}.quest-page label{display:grid;gap:6px;font-size:13px;font-weight:650;color:var(--ink)}
    .quest-page input,.quest-page select,.quest-page textarea{min-height:38px;border:1px solid var(--line);border-radius:8px;padding:8px 10px;font:inherit;background:var(--surface);color:var(--ink)}
    .quest-nodes-grid{display:grid;grid-template-columns:repeat(auto-fill, minmax(280px, 1fr));gap:16px;margin-top:14px}
    .quest-node-box{padding:14px;border:2px solid var(--line);border-radius:12px;background:var(--surface-muted);position:relative}
    .quest-node-start{border-color:#3b82f6;background:rgba(59,130,246,.14)}
    .quest-node-terminal{border-color:#10b981;background:rgba(16,185,129,.14)}
    .quest-badge{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600}
    .quest-badge-start{background:#3b82f6;color:#fff}
    .quest-badge-end{background:#10b981;color:#fff}
    .quest-choices-list{display:grid;gap:8px;margin-top:10px}
    .quest-choice-item{padding:8px 10px;background:var(--surface);border:1px solid var(--line);border-radius:8px;font-size:13px;display:flex;justify-content:space-between;align-items:center}
    .quest-choice-correct{border-left:4px solid #10b981}
    .quest-choice-branch{font-size:11px;color:var(--muted)}
    .quest-actions{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:12px}
    .quest-notice{padding:12px 14px;border-radius:9px;background:#eff6ff;border:1px solid #bfdbfe;color:#1e40af;font-size:13px;line-height:1.6}
    .quest-player-card{padding:24px;border:2px solid #6366f1;border-radius:16px;background:#fff;box-shadow:0 4px 12px rgba(99,102,241,0.08);max-width:700px;margin:0 auto}
    .quest-player-title{font-size:20px;font-weight:700;color:#1e1b4b;margin-bottom:12px}
    .quest-player-body{font-size:16px;line-height:1.75;color:#334155;margin-bottom:20px;white-space:pre-wrap}
    .quest-player-choices{display:grid;gap:12px}
    .quest-player-choice-btn{min-height:52px;padding:14px 18px;border:2px solid #e2e8f0;border-radius:12px;background:#f8fafc;font-size:15px;font-weight:600;color:#1e293b;text-align:left;cursor:pointer;transition:all 0.15s ease}
    .quest-player-choice-btn:hover,.quest-player-choice-btn:focus{border-color:#6366f1;background:#eef2ff;outline:none}
    .quest-feedback-box{padding:14px 18px;border-radius:12px;margin-top:16px;font-size:14px;line-height:1.6}
    .quest-feedback-correct{background:#dcfce7;border:1px solid #86efac;color:#166534}
    .quest-feedback-incorrect{background:#fef3c7;border:1px solid #fde047;color:#854d0e}
    @media(max-width:760px){.quest-card{padding:16px}.quest-player-card{padding:18px}}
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
    if (description) box.append(el('p', description, {className:'quest-help'}));
    return box;
  }

  function note(parent, message) {
    const box = el('div', message, {className:'quest-notice'});
    parent.append(box);
    return box;
  }

  const baseTeacherNav = teacherNavGroups;
  teacherNavGroups = function interactiveTeacherNavGroups() {
    const groups = baseTeacherNav();
    const learn = groups.find(group => group.id === 'learn');
    if (learn && !learn.items.some(item => item.utility === 'interactive-materials')) {
      learn.items.push({
        utility: 'interactive-materials',
        label: '인터랙티브 퀘스트 제작기',
        description: '분기형 탐구·방탈출 퀘스트 시각 제작 및 학급 배정'
      });
    }
    return groups;
  };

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
    const content = el('div', null, {className:'utility-view quest-page'});
    add(root, context, content);
    try {
      if (role === 'student') await renderStudent(content);
      else await renderTeacher(content);
    } catch (error) {
      showError(error);
      empty(content, error.message || '인터랙티브 제작기 화면을 불러오지 못했습니다.');
    }
    renderPrimaryNav();
  };

  // ------------------------------------------------------------------ Teacher
  async function renderTeacher(root) {
    note(root, '자료 제작 원칙: 분기형 탐구 카드를 생성하고 연결하여 학급에 배정합니다. 공유된 자료는 교사 자료실에서 무료로 사본 복제(Clone)하여 수정할 수 있으며 일체의 유료 과금은 발생하지 않습니다.');

    const myCard = section(root, '내 인터랙티브 퀘스트 목록');
    const myListDiv = el('div', null, {style:'display:grid;gap:12px;margin-top:12px;'});
    myCard.append(myListDiv);

    const actBox = el('div', null, {className:'quest-actions'});
    actBox.append(button('새 퀘스트 자료 만들기', () => showAuthorModal(null), true));
    myCard.append(actBox);

    const sharedCard = section(root, '교사 자료실 (무료 사본 복제)');
    const searchControls = el('div', null, {className:'quest-controls', style:'margin-bottom:12px;'});
    const searchInput = el('input', null, {type:'search', placeholder:'자료명 또는 교과 검색'});
    const searchBtn = button('검색', () => loadShared(searchInput.value));
    searchControls.append(labelled('검색어', searchInput), searchBtn);
    sharedCard.append(searchControls);

    const sharedListDiv = el('div', null, {style:'display:grid;gap:12px;'});
    sharedCard.append(sharedListDiv);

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
        myListDiv.append(el('p', '작성된 인터랙티브 자료가 없습니다. 새 퀘스트를 만들어 보세요.', {className:'quest-help'}));
        return;
      }

      materials.forEach(m => {
        const item = el('div', null, {className:'quest-node-box', style:'display:flex;justify-content:space-between;align-items:center;background:var(--surface);'});
        const info = el('div', null);
        info.append(el('strong', m.title, {style:'font-size:15px;'}),
                    el('p', `[${m.subject}] 카드 ${m.nodes_count}개 | ${m.is_shared ? '공유 중' : '비공개'} | 개정 ${m.revision}판`,
                       {className:'quest-help', style:'margin:4px 0 0;'}));

        const actions = el('div', null, {className:'quest-actions', style:'margin:0;'});
        actions.append(button('편집', () => showAuthorModal(m.id)));
        actions.append(button('학급 배정', () => showAssignModal(m.id, m.title)));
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
        sharedListDiv.append(el('p', '검색된 공유 자료가 없습니다.', {className:'quest-help'}));
        return;
      }

      shared.forEach(s => {
        const item = el('div', null, {className:'quest-node-box', style:'display:flex;justify-content:space-between;align-items:center;background:var(--surface);'});
        const info = el('div', null);
        info.append(el('strong', s.title, {style:'font-size:15px;'}),
                    el('p', `[${s.subject}] 카드 ${s.nodes_count}개 | 작성자: ${s.owner_id}`,
                       {className:'quest-help', style:'margin:4px 0 0;'}));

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
      const modal = el('div', null, {
        style:'position:fixed;inset:0;background:rgba(0,0,0,0.5);display:flex;align-items:center;justify-content:center;z-index:9999;padding:16px;'
      });
      const box = el('div', null, {
        style:'background:var(--surface);color:var(--ink);border:1px solid var(--line);border-radius:14px;padding:24px;width:100%;max-width:850px;max-height:90vh;overflow-y:auto;display:grid;gap:14px;'
      });
      modal.append(box);

      box.append(el('h2', materialId ? '인터랙티브 퀘스트 편집' : '새 인터랙티브 퀘스트 제작'));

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
      const descInput = el('textarea', null, {value: data.description || '', rows: 2, placeholder:'탐구 상황과 목표 설명'});

      box.append(labelled('자료 제목', titleInput));
      box.append(labelled('교과', subjectInput));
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

          const badges = el('div', null, {style:'display:flex;gap:6px;margin-bottom:6px;'});
          if (isStart) badges.append(el('span', '시작 카드', {className:'quest-badge quest-badge-start'}));
          if (n.is_terminal) badges.append(el('span', '종료 카드', {className:'quest-badge quest-badge-end'}));
          badges.append(el('span', `ID: ${n.id}`, {className:'quest-badge', style:'background:#cbd5e1;color:#334155;'}));
          nodeCard.append(badges);

          nodeCard.append(el('strong', n.title));
          nodeCard.append(el('p', n.body, {className:'quest-help', style:'margin:6px 0;max-height:60px;overflow:hidden;'}));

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
          notice('인터랙티브 퀘스트를 성공적으로 저장했습니다!');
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
      const modal = el('div', null, {
        style:'position:fixed;inset:0;background:rgba(0,0,0,0.5);display:flex;align-items:center;justify-content:center;z-index:9999;padding:16px;'
      });
      const box = el('div', null, {
        style:'background:var(--surface);color:var(--ink);border:1px solid var(--line);border-radius:14px;padding:24px;width:100%;max-width:480px;display:grid;gap:14px;'
      });
      modal.append(box);

      box.append(el('h2', '퀘스트 학급 배정'));
      box.append(el('p', `'${materialTitle}' 자료를 학급에 배정합니다. 배정 시점의 복사본(스냅샷)이 생성되어 학생들의 풀이가 안전하게 보호됩니다.`, {className:'quest-help'}));

      const sel = el('select', null);
      rooms.forEach(r => sel.append(el('option', r.name || r.id, {value: r.id})));
      box.append(labelled('배정할 학급 선택', sel));

      const footer = el('div', null, {className:'quest-actions', style:'justify-content:flex-end;margin-top:12px;'});
      footer.append(button('취소', () => modal.remove()));
      footer.append(button('배정하기', async () => {
        try {
          await api('interactive-material-assign', {class_id: sel.value, material_id: materialId});
          notice('학급에 퀘스트를 배정했습니다!');
          modal.remove();
        } catch (e) { showError(e); }
      }, true));
      box.append(footer);

      document.body.append(modal);
    }

    await loadMyMaterials();
    await loadShared();
  }

  // ------------------------------------------------------------------ Student
  async function renderStudent(root) {
    const pickerBox = section(root, '인터랙티브 탐구 퀘스트', '선생님이 배정한 탐구 퀘스트를 카드와 선택지를 따라 해결해 보세요.');
    const controls = el('div', null, {className:'quest-controls'});

    const classRooms = activeClasses();
    const classId = window.selectedClassId || (classRooms[0] ? classRooms[0].id : '');
    const roomSelect = el('select', null);
    classRooms.forEach(room => roomSelect.append(el('option', room.name || room.id, {value: room.id})));
    if (classId && classRooms.some(r => r.id === classId)) roomSelect.value = classId;

    controls.append(labelled('내 학급', roomSelect));

    const matInput = el('input', null, {placeholder:'퀘스트 자료 ID (선생님 제공)', style:'width:220px;'});
    controls.append(labelled('퀘스트 코드/ID', matInput));

    const startBtn = button('퀘스트 입장', () => loadQuestPlay());
    controls.append(startBtn);

    pickerBox.append(controls);

    const playerArea = el('div', null, {style:'margin-top:16px;'});
    root.append(playerArea);

    async function loadQuestPlay() {
      playerArea.replaceChildren();
      const cId = roomSelect.value;
      const mId = matInput.value.trim();
      if (!cId || !mId) {
        playerArea.append(el('p', '학급과 퀘스트 ID를 입력해 주세요.', {className:'quest-help'}));
        return;
      }

      let playState = null;
      try {
        playState = await api(`interactive-material-play?class_id=${encodeURIComponent(cId)}&material_id=${encodeURIComponent(mId)}`);
      } catch (err) {
        playerArea.append(el('p', err.message || '퀘스트를 불러올 수 없습니다.', {style:'color:#dc2626;'}));
        return;
      }

      renderPlayer(playState, cId, mId);
    }

    function renderPlayer(state, cId, mId) {
      playerArea.replaceChildren();
      const node = state.current_node;
      if (!node) {
        playerArea.append(el('p', '진행할 카드가 없습니다.'));
        return;
      }

      const playerCard = el('div', null, {className:'quest-player-card'});
      playerCard.append(el('div', `탐구 진행: ${state.visited_count}번째 카드 | 시도 횟수: ${state.attempts_count}회`,
                           {className:'quest-help', style:'margin-bottom:8px;font-weight:600;'}));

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
  }
})();
