(() => {
  'use strict';
  const $ = s => document.querySelector(s), api = window.EduApi;
  const classId = new URLSearchParams(location.search).get('class');
  let state, stream, view, lastState = 0, signature = '', seq = 0, busy = false, noticeTimer, localProgram = [], blocked = false;
  let recoveryTimer, recoveryDelay = 500, recovering = false, disposed = false;
  const keys = new Set(), pointers = new Map(), vectors = { KeyW: [0, -1], ArrowUp: [0, -1], KeyS: [0, 1], ArrowDown: [0, 1], KeyA: [-1, 0], ArrowLeft: [-1, 0], KeyD: [1, 0], ArrowRight: [1, 0] };

  let entryControls=null;
  if(window.EduEntryControls){const panel=document.createElement('section');panel.id='building-entry';document.body.append(panel);entryControls=new window.EduEntryControls(panel,{getState:()=>state,getView:()=>view,send:(action,data)=>command(action,data),refresh:()=>refresh(),onTransition:()=>clear(),onError:text=>notice(text)});}

  function notice(text) {
    clearTimeout(noticeTimer);
    $('#room-notice').textContent = text;
    $('#room-notice').hidden = false;
    noticeTimer = setTimeout(() => $('#room-notice').hidden = true, 4500);
  }

  function clear() { keys.clear(); pointers.clear(); }

  function button(label, fn) {
    const element = document.createElement('button');
    element.type = 'button';
    element.textContent = label;
    element.addEventListener('click', async () => {
      element.disabled = true;
      try { await fn(); }
      catch (error) { notice(error.message); }
      finally { element.disabled = false; }
    });
    return element;
  }

  function node(tag, text, className) {
    const element = document.createElement(tag);
    if (text) element.textContent = text;
    if (className) element.className = className;
    return element;
  }

  async function command(action, data = {}) {
    if (!state?.run) throw Error('진행 중인 수업이 없습니다.');
    const round = state.run.pair?.round ?? 0;
    const result = await api.request('command', {
      method: 'POST',
      data: { classId, runId: state.run.id, round, requestId: crypto.randomUUID(), action, ...data }
    });
    if (result.feedback) notice(result.feedback);
    return result;
  }

  function cells(parent, selected, editable) {
    const layers = node('div', '', 'voxel-layers');
    for (let y = 0; y < 3; y++) {
      const layer = node('div', '', 'voxel-layer' + (editable ? '' : ' readonly'));
      layer.append(node('caption', (y + 1) + '층 · 위에서 본 모습'));
      for (let z = 0; z < 3; z++) for (let x = 0; x < 3; x++) {
        const key = [x, y, z].join(',');
        const item = button((x + 1) + ',' + (z + 1), async () => {
          if (editable) {
            const next = state.run.pair.work.includes(key) ? state.run.pair.work.filter(v => v !== key) : [...state.run.pair.work, key];
            await command('work', { work: next });
            await refresh();
          } else await command('guide', { choice: 'cell:' + key });
        });
        item.classList.toggle('on', selected.includes(key));
        item.setAttribute('aria-label', (y + 1) + '층 ' + (x + 1) + '열 ' + (z + 1) + '행' + (selected.includes(key) ? ' 블록 있음' : ' 빈칸'));
        layer.append(item);
      }
      layers.append(layer);
    }
    parent.append(layers);
  }

  function renderTask() {
    const target = $('#task-panel');
    target.replaceChildren();
    if (!state.run) {
      target.append(node('p', '선생님이 수업을 시작할 때까지 기다려 주세요.'));
      return;
    }
    const run = state.run, pair = run.pair;
    target.append(node('p', window.EduLessons.SUBJECTS[run.lesson.subject] || run.lesson.subject, 'eyebrow'), node('h1', run.lesson.title));
    if (run.status === 'ended') {
      target.append(node('p', '이번 회차가 종료되었습니다. 다음 수업은 자동으로 여기에 표시됩니다.'));
      return;
    }

    if(run.mode==='explore'){
      target.append(node('p','자유 탐험'+' · 준비된 건물 문 앞에서 E 또는 들어가기를 누르세요.'));
      if(state.actor.role==='teacher'){
        const actions=node('div','','row wrap');for(const [label,action]of [['잠시 멈추기','freeze'],['다시 시작','resume'],['모두 광장으로','gather'],['이번 탐험 종료','end']])actions.append(button(label,()=>classroomControl(action)));target.append(actions);
        for(const player of run.players){const tile=node('div','','student-tile');tile.append(node('strong',player.name),node('span',player.locationName+' · '+(player.online?'온라인':'재접속 대기'),'fineprint'),button('이 학생 광장 이동',()=>classroomControl('teleport',{studentId:player.id,x:0,z:0})));target.append(tile);}
      }else target.append(node('p','방향키·WASD 또는 화면 이동 버튼을 사용합니다. 출구 가까이에서 나가기를 누르면 같은 건물 밖으로 돌아옵니다.','fineprint'));
      return;
    }
    if (state.actor.role === 'teacher') {
      const onlineCount = run.players.filter(player => player.online).length;
      const helpCount = run.players.filter(player => player.help).length;
      target.append(node('p', '완료 ' + run.completedRounds + ' / ' + run.totalRounds + '회 · 학생 ' + run.players.length + '명 · 온라인 ' + onlineCount + '명 · 도움 요청 ' + helpCount + '명'));
      const topRow = node('div', '', 'row wrap');
      topRow.append(button(run.frozen ? '다시 움직이기' : '모두 정지', async () => {
        await classroomControl(run.frozen ? 'resume' : 'freeze');
      }));
      topRow.append(button('모두 모으기', async () => classroomControl('gather')));
      target.append(topRow);

      const operations = node('section', '', 'class-operations');
      operations.append(node('h2', '학급 운영'));
      const playersById = new Map(run.players.map(player => [player.id, player]));
      const pairByMember = new Map();
      run.pairs.forEach(pairItem => pairItem.members.forEach(memberId => pairByMember.set(memberId, pairItem)));

      const pairBox = node('div', '', 'pair-assignment');
      pairBox.append(node('h3', '짝 재배정'));
      const eligible = run.players.filter(player => {
        const pairItem = pairByMember.get(player.id);
        return pairItem && (pairItem.status === 'complete' || pairItem.members.length < 2);
      });
      if (eligible.length >= 2) {
        const pairRow = node('div', '', 'pair-select-row');
        const first = document.createElement('select');
        first.setAttribute('aria-label', '짝을 재배정할 첫 학생');
        const second = document.createElement('select');
        second.setAttribute('aria-label', '짝을 재배정할 두 번째 학생');
        function addOptions(select, students, placeholder) {
          select.replaceChildren();
          const empty = document.createElement('option');
          empty.value = '';
          empty.textContent = placeholder;
          select.append(empty);
          students.forEach(student => {
            const option = document.createElement('option');
            option.value = student.id;
            option.textContent = student.name;
            select.append(option);
          });
        }
        addOptions(first, eligible, '첫 학생');
        function updatePartners() {
          addOptions(second, eligible.filter(player => player.id !== first.value), '둘째 학생');
          second.disabled = !first.value || eligible.length < 2;
        }
        first.addEventListener('change', updatePartners);
        updatePartners();
        const assign = button('새 짝 배정', async () => {
          await classroomControl('assign-pair', { studentId: first.value, partnerId: second.value });
        });
        const updateAssign = () => { assign.disabled = !first.value || !second.value; };
        first.addEventListener('change', updateAssign);
        second.addEventListener('change', updateAssign);
        updateAssign();
        pairRow.append(first, second, assign);
        pairBox.append(pairRow, node('p', '진행 중인 두 명 짝은 현재 역할을 마친 뒤 재배정할 수 있어요.', 'fineprint'));
      } else {
        pairBox.append(node('p', '혼자 기다리는 학생이나 두 역할을 마친 학생이 생기면 짝을 재배정할 수 있어요.', 'fineprint'));
      }
      operations.append(pairBox);

      const roster = node('div', '', 'student-grid class-roster');
      run.players.forEach(player => {
        const pairItem = pairByMember.get(player.id);
        const partnerId = pairItem?.members.find(memberId => memberId !== player.id);
        const partner = partnerId ? playersById.get(partnerId) : null;
        const pairing = pairItem?.status === 'complete' ? '두 역할 완료' : !pairItem || pairItem.members.length < 2 ? '짝 대기' : (partner?.name || '짝') + ' · 역할 ' + (pairItem.round + 1) + ' / 2';
        const tile = node('article', '', 'student-tile class-student');
        tile.append(node('strong', player.name));
        tile.append(node('p', (player.online ? '온라인' : '연결 끊김') + ' · ' + pairing, 'fineprint'));
        if (player.help) tile.append(button('도움 요청 확인', async () => classroomControl('ack-help', { studentId: player.id })));
        roster.append(tile);
      });
      const rosterHeading = node('h3', '학생 상태 (' + run.players.length + '명)');
      operations.append(rosterHeading, roster);
      target.append(operations);

      // Teacher demo control panel
      const demoBox = node('div', '', 'process-card demo-card');
      demoBox.append(node('span', '교사 월드 시연 (공유 아바타)', 'eyebrow'));
      const demo = run.teacherDemo;
      if (!demo || !demo.active) {
        demoBox.append(node('p', '교사가 월드를 직접 걸으며 학생들에게 도로, 교량, 지형을 실시간으로 시연할 수 있습니다. (학생 자리 및 과제 불침범)'));
        demoBox.append(button('교사 시연 시작', async () => {
          await classroomControl('demo_start');
          notice('교사 시연을 시작했습니다. 방향키나 WASD, 화면 버튼으로 이동하세요.');
        }));
      } else {
        demoBox.append(node('p', '선생님 아바타(보라색)가 월드에 표시 중입니다. 방향키나 WASD, 아래 화면 버튼으로 이동할 수 있습니다.'));
        const dRow = node('div', '', 'row wrap');
        dRow.append(button('시작점으로 복귀', async () => {
          await classroomControl('demo_reset');
          notice('시연 아바타를 시작점으로 복귀시켰습니다.');
        }));
        const stopBtn = button('시연 종료', async () => {
          await classroomControl('demo_stop');
          notice('교사 시연을 종료했습니다.');
        });
        stopBtn.classList.add('danger');
        dRow.append(stopBtn);
        demoBox.append(dRow);

        // On-screen D-pad buttons
        const dpad = node('div', '', 'demo-dpad');
        const sendStep = (dx, dz) => {
          teacherDemoSeq++;
          api.request('control', { method: 'POST', data: { classId, runId: state.run.id, action: 'demo_move', dx, dz, seq: teacherDemoSeq } })
            .then(refresh)
            .catch(err => notice(err.message, true));
        };
        dpad.append(button('▲ 북쪽', () => sendStep(0, -1)));
        const lrRow = node('div', '', 'row wrap');
        lrRow.append(button('◀ 서쪽', () => sendStep(-1, 0)));
        lrRow.append(button('▶ 동쪽', () => sendStep(1, 0)));
        dpad.append(lrRow);
        dpad.append(button('▼ 남쪽', () => sendStep(0, 1)));
        demoBox.append(dpad);
      }
      target.append(demoBox);

      // Teacher terrain process control panel
      const procBox = node('div', '', 'process-card');
      procBox.append(node('span', '지형 발달 과정 수업', 'eyebrow'));
      if (!run.process) {
        const procs = run.processLessons || run.lesson.processLessons || [];
        if (procs.length) {
          procBox.append(node('h2', '지형 과정 관찰 선택'));
          const selRow = node('div', '', 'row wrap');
          const select = document.createElement('select');
          procs.forEach(p => {
            const opt = document.createElement('option');
            opt.value = p.id;
            opt.textContent = p.title;
            select.append(opt);
          });
          selRow.append(select);
          selRow.append(button('과정 수업 시작', async () => {
            await api.request('control', { method: 'POST', data: { classId, runId: run.id, action: 'process_start', processId: select.value } });
            await refresh();
          }));
          procBox.append(selRow);
        } else {
          procBox.append(node('p', '수업에 등록된 지형 과정이 없습니다.'));
        }
      } else {
        const p = run.process;
        procBox.append(node('h2', p.title));
        const stepIdx = p.stepIndex || 0;
        const stepCount = p.stepCount || 3;
        procBox.append(node('span', '진행: ' + (stepIdx + 1) + ' / ' + stepCount + '단계 · ' + (p.step?.title || ''), 'tag'));
        if (p.step?.guide) procBox.append(node('p', p.step.guide, 'guide'));
        if (p.step?.question) procBox.append(node('p', '질문: ' + p.step.question, 'question'));

        const stepBtns = node('div', '', 'row wrap');
        const prevBtn = button('← 이전 단계', async () => {
          await api.request('control', { method: 'POST', data: { classId, runId: run.id, action: 'process_step', stepIndex: stepIdx - 1 } });
          await refresh();
        });
        prevBtn.disabled = stepIdx <= 0;
        const nextBtn = button('다음 단계 →', async () => {
          await api.request('control', { method: 'POST', data: { classId, runId: run.id, action: 'process_step', stepIndex: stepIdx + 1 } });
          await refresh();
        });
        nextBtn.disabled = stepIdx >= stepCount - 1;
        const endBtn = button('과정 종료', async () => {
          await api.request('control', { method: 'POST', data: { classId, runId: run.id, action: 'process_end' } });
          await refresh();
        });
        endBtn.classList.add('danger');
        stepBtns.append(prevBtn, nextBtn, endBtn);
        procBox.append(stepBtns);

        const responses = (run.processResponses || []).filter(r => r.processId === p.processId && r.stepId === p.step?.id);
        procBox.append(node('h3', '학생 제출 현황 (' + responses.length + ' / ' + run.players.length + '명)'));
        if (responses.length) {
          const list = node('div', '', 'process-responses');
          responses.forEach(r => {
            const item = node('div', '', 'process-response-item');
            item.append(node('strong', r.studentName + ': '));
            item.append(document.createTextNode(r.answer));
            list.append(item);
          });
          procBox.append(list);
        }
      }
      target.append(procBox);
      return;
    }

    // Student view when terrain process is active
    if (run.process) {
      const p = run.process;
      const card = node('div', '', 'process-card');
      card.append(node('span', '지형 과정 관찰 수업', 'eyebrow'));
      card.append(node('h2', p.title + ' · ' + (p.step?.title || '')));
      if (p.step?.guide) card.append(node('p', p.step.guide, 'guide'));
      if (p.step?.question) card.append(node('p', p.step.question, 'question'));

      const myResp = run.myProcessResponse;
      const textarea = document.createElement('textarea');
      textarea.placeholder = '화면의 3D 지형 변화를 관찰하고 질문에 대한 답변이나 관찰 내용을 작성하세요.';
      textarea.maxLength = 500;
      if (myResp?.answer) textarea.value = myResp.answer;
      card.append(textarea);

      const submitBtn = button(myResp ? '답변 다시 제출' : '답변 제출', async () => {
        const textVal = textarea.value.trim();
        if (!textVal) throw Error('답변을 입력해 주세요.');
        await command('process_answer', { processId: p.processId, stepId: p.step.id, answer: textVal });
        notice('답변이 선생님에게 제출되었습니다.');
        await refresh();
      });
      submitBtn.classList.add('primary');
      card.append(submitBtn);

      if (myResp) {
        card.append(node('p', '✓ 답변 제출 완료', 'tag'));
      }
      target.append(card);
      return;
    }

    // Normal student pair flow
    if (pair.role === 'waiting') {
      target.append(node('p', '짝을 기다리고 있어요. 선생님에게 짝 배정을 확인해 달라고 요청하세요.'));
      return;
    }
    if (pair.status === 'complete') {
      target.append(node('h2', '두 역할 모두 마쳤어요!'), node('p', '친구와 서로 어떻게 설명했는지 이야기해 보세요.'));
      return;
    }
    target.append(node('span', pair.role === 'navigator' ? '안내자 · 친구에게 설명하기' : '이동자·제작자 · 설명을 따라 하기', 'tag'));
    if (pair.role === 'navigator') {
      const privateBox = node('div', '', 'private-task');
      privateBox.append(node('h3', '내게만 보이는 안내 자료'), node('p', pair.task.prompt));
      if (pair.task.target) privateBox.append(node('p', pair.kind === 'program' ? '목표: ' + (pair.task.target.x < 0 ? '서쪽' : '동쪽') + ' 한 블록' : '목적지: ' + pair.task.target.name));
      target.append(privateBox);
      const choices = node('div', '', 'choice-grid');
      if (pair.kind === 'route') {
        if (pair.phase === 'checkpoint') target.append(node('p', '친구가 먼저 공원에 도착하도록 알려 주세요. 공원에 도착하면 방향을 선택할 수 있어요.'));
        else for (const [choice, label] of [['left', 'Turn left at the park.'], ['right', 'Turn right at the park.'], ['straight', 'Go straight ahead.'], ['back', 'Go back.']]) choices.append(button(label, () => command('guide', { choice })));
      } else if (pair.kind === 'facility') {
        for (const place of run.lesson.landmarks) choices.append(button(place.name, () => command('guide', { choice: place.id })));
      } else if (pair.kind === 'voxels') {
        target.append(node('p', '색칠된 칸이 목표 모양입니다. 각 층의 행·열을 설명하거나 칸을 눌러 친구에게 힌트를 보내세요.'));
        cells(target, pair.task.targetVoxels, false);
      } else if (pair.kind === 'foodweb') {
        target.append(node('p', '먹이가 되는 생물 → 먹는 생물 순서로 설명해요.'));
        for (const edge of pair.task.edges) choices.append(button(edge.replace('>', ' → '), () => command('guide', { choice: edge })));
      } else if (pair.kind === 'program') {
        for (const [choice, label] of [['left', '왼쪽으로 회전'], ['right', '오른쪽으로 회전'], ['forward', '한 블록 앞으로'], ['west', '서쪽 집결 지점'], ['east', '동쪽 집결 지점']]) choices.append(button(label, () => command('guide', { choice })));
      }
      target.append(choices);
    } else {
      if (pair.kind === 'route' || pair.kind === 'facility') {
        target.append(node('p', pair.phase === 'checkpoint' ? '먼저 북쪽 공원 표시까지 이동해요.' : pair.phase === 'guide' ? '짝이 보내는 안내를 기다려요.' : '짝의 안내를 읽고 목적지 입구로 이동해요.'), node('p', '방향키 · WASD 또는 화면 방향 버튼을 사용합니다.'));
      } else if (pair.kind === 'voxels') {
        target.append(node('p', '친구의 설명을 듣고 각 층의 칸을 눌러 쌓기나무를 만들어요.'));
        cells(target, pair.work, true);
        target.append(button('모양 확인하기', () => command('submit')));
      } else if (pair.kind === 'foodweb') {
        target.append(node('p', '먹이가 되는 생물에서 먹는 생물로 화살표를 이어 주세요.'));
        const choices = node('div', '', 'edge-list');
        for (const from of pair.nodes) for (const to of pair.nodes) if (from !== to) {
          const edge = from + '>' + to, item = button(from + ' → ' + to, async () => {
            const work = state.run.pair.work.includes(edge) ? state.run.pair.work.filter(v => v !== edge) : [...state.run.pair.work, edge];
            await command('work', { work });
            await refresh();
          });
          item.classList.toggle('selected', pair.work.includes(edge));
          choices.append(item);
        }
        target.append(choices, button('먹이 관계 확인하기', () => command('submit')));
      } else if (pair.kind === 'program') {
        target.append(node('p', '처음에는 북쪽을 봅니다. 회전과 이동 블록을 이어 프로그램을 만들어요. 통제 구간은 지나갈 수 없어요.'));
        const strip = node('div', localProgram.map(v => ({ left: '↶', right: '↷', forward: '↑' }[v])).join('  ') || '명령을 추가하세요.', 'program-strip');
        target.append(strip);
        const choices = node('div', '', 'row wrap');
        for (const [choice, label] of [['left', '↶ 왼쪽'], ['right', '↷ 오른쪽'], ['forward', '↑ 한 블록']]) choices.append(button(label, () => {
          if (localProgram.length < 24) localProgram.push(choice);
          renderTask();
        }));
        choices.append(button('하나 지우기', () => { localProgram.pop(); renderTask(); }));
        target.append(choices, button('프로그램 실행', () => command('submit', { commands: localProgram })));
      }
    }
  }

  function translate(message) {
    if (message.startsWith('cell:')) {
      const [x, y, z] = message.slice(5).split(',').map(Number);
      return (y + 1) + '층 ' + (x + 1) + '열 ' + (z + 1) + '행을 확인해 주세요.';
    }
    return ({ west: '서쪽 집결 지점으로 가요.', east: '동쪽 집결 지점으로 가요.', left: '왼쪽으로 돌아요.', right: '오른쪽으로 돌아요.', forward: '한 블록 앞으로 가요.', north: '북쪽으로 가요.', south: '남쪽으로 가요.' }[message]) || message.replace('>', ' → ');
  }

    let caveViewMode = 'surface';
    let caveStation = 0;
    let caveLayerOn = false;
    function attachViewMode() {
      // View-only state: the server snapshot is never modified, and surface
      // movement/mission judgment stay on the server regardless of the camera.
      if (!state.run) return;
      state.run.viewMode = caveViewMode;
      state.run.caveStation = caveStation;
      state.run.layers = { sea: true, cave: caveLayerOn };
    }
    function updateCaveControls() {
      const lesson = state.run?.lesson;
      const hasCave = lesson?.schema === 2 && (lesson.features || []).some(f => f.type === 'line' && f.kind === 'cave');
      $('#cave-view').hidden = !hasCave;
      $('#cave-exit').hidden = !hasCave || caveViewMode !== 'cave';
      $('#cave-prev').hidden = !hasCave || caveViewMode !== 'cave';
      $('#cave-next').hidden = !hasCave || caveViewMode !== 'cave';
      $('#cave-hint').hidden = !hasCave || caveViewMode !== 'cave';
      if (hasCave && caveViewMode === 'cave') {
        const count = view ? view.caveStationCount() : 0;
        $('#cave-hint').textContent = `지하 관찰점 ${count ? (caveStation % count) + 1 : 0} / ${count} · 통로 중심선 시점입니다. 표면 시점으로 복귀하면 이동 수업을 계속합니다.`;
      }
    }

  function updateFollowTeacherButton() {
    const btn = $('#follow-teacher');
    if (!btn) return;
    const demoActive = Boolean(state?.run?.teacherDemo?.active && state?.actor.role === 'student');
    btn.hidden = !demoActive;
    if (demoActive) {
      btn.textContent = view?.followTeacher ? '선생님 따라보기 해제' : '선생님 따라보기';
      btn.classList.toggle('primary', Boolean(view?.followTeacher));
    }
  }


  let teacherDemoKeys = { KeyW: false, KeyA: false, KeyS: false, KeyD: false, ArrowUp: false, ArrowDown: false, ArrowLeft: false, ArrowRight: false };
  let teacherDemoSeq = 0;
  let teacherDemoInterval = null;
  let teacherDemoPingInterval = null;

  function syncTeacherDemoLoop() {
    const isTeacher = state?.actor?.role === 'teacher';
    const active = Boolean(isTeacher && state?.run?.teacherDemo?.active);
    if (active && !teacherDemoInterval) {
      teacherDemoInterval = setInterval(() => {
        if (!state?.run?.teacherDemo?.active) return;
        const dz = (teacherDemoKeys.KeyS || teacherDemoKeys.ArrowDown ? 1 : 0) - (teacherDemoKeys.KeyW || teacherDemoKeys.ArrowUp ? 1 : 0);
        const dx = (teacherDemoKeys.KeyD || teacherDemoKeys.ArrowRight ? 1 : 0) - (teacherDemoKeys.KeyA || teacherDemoKeys.ArrowLeft ? 1 : 0);
        if (dx !== 0 || dz !== 0) {
          teacherDemoSeq++;
          api.request('control', { method: 'POST', data: { classId, runId: state.run.id, action: 'demo_move', dx, dz, seq: teacherDemoSeq } })
            .catch(() => {});
        }
      }, 90);
      teacherDemoPingInterval = setInterval(() => {
        if (!state?.run?.teacherDemo?.active) return;
        api.request('control', { method: 'POST', data: { classId, runId: state.run.id, action: 'demo_ping' } })
          .catch(() => {});
      }, 4000);
    } else if (!active && teacherDemoInterval) {
      clearInterval(teacherDemoInterval);
      teacherDemoInterval = null;
      clearInterval(teacherDemoPingInterval);
      teacherDemoPingInterval = null;
      Object.keys(teacherDemoKeys).forEach(k => { teacherDemoKeys[k] = false; });
    }
  }

  window.addEventListener('keydown', event => {
    if (['INPUT', 'TEXTAREA', 'SELECT'].includes(event.target?.tagName)) return;
    if (event.code in teacherDemoKeys && state?.actor?.role === 'teacher' && state?.run?.teacherDemo?.active) {
      teacherDemoKeys[event.code] = true;
      event.preventDefault();
    }
  });
  window.addEventListener('keyup', event => {
    if (event.code in teacherDemoKeys) {
      teacherDemoKeys[event.code] = false;
    }
  });
  window.addEventListener('blur', () => {
    Object.keys(teacherDemoKeys).forEach(k => { teacherDemoKeys[k] = false; });
  });
  function receive(value) {
    if (recoveryTimer) clearTimeout(recoveryTimer);
    syncTeacherDemoLoop();
    recoveryTimer = null;
    recoveryDelay = 500;
    recovering = false;
    blocked = false;
    const old = state;
    state = value;
    lastState = Date.now();
    $('#connection').textContent = '연결됨';
    $('#connection').classList.remove('offline');
    if (!view) { view = new window.EduWorldView($('#room-scene')); }
    attachViewMode();
    view.update(state);
    updateCaveControls();
    updateFollowTeacherButton();
    $('#room-name').textContent = state.actor.name;
    const pair = state.run?.pair;
    $('#role-badge').textContent = state.actor.role === 'teacher' ? '교사 관찰실' : state.run?.mode==='explore'?'자유 탐험':pair?.role === 'navigator' ? '안내자' : pair?.role === 'runner' ? '이동자·제작자' : pair?.role === 'complete' ? '완료' : '대기';
    $('#teacher-link').hidden = state.actor.role !== 'teacher';
    $('#help').hidden = state.actor.role === 'teacher';
    $('#pair-message').textContent = state.run?.mode==='explore'?'준비된 건물의 문 앞에서 출입할 수 있어요.':pair?.message ? translate(pair.message) : '짝이 보낸 안내가 여기에 표시됩니다.';
    $('#round-label').textContent = state.run?.mode==='explore'?'건물 출입 체험 · 1층':pair ? '역할 교대 ' + Math.min(pair.round + 1, 2) + ' / 2 · ' + (state.run.practice ? '검수 전 연습 수업' : '검수 판본') : '';
    const next = JSON.stringify([
      state.run?.id,
      state.run?.status,
      state.run?.frozen,
      pair,
      state.actor.role,
      state.run?.completedRounds,
      state.run?.mode==='explore'?state.run.players.map(p=>[p.id,p.spaceId,p.spaceEpoch,p.online,p.help]):null,
      state.run?.process,
      state.run?.myProcessResponse,
      state.run?.processResponses?.length,
      state.actor.role === 'teacher' ? state.run?.players?.map(player => [player.id, player.online, player.help]) : null,
      state.actor.role === 'teacher' ? state.run?.pairs?.map(pairItem => [pairItem.id, pairItem.members, pairItem.round, pairItem.status, pairItem.phase]) : null,
      state.run?.teacherDemo
    ]);
    if (next !== signature) {
      if (old?.run?.id !== state.run?.id || old?.run?.pair?.round !== pair?.round) localProgram = [];
      if (old?.run?.pair?.role !== pair?.role) clear();
      signature = next;
      renderTask();
    }
    if (pair) seq = Math.max(seq, pair.seq);
    if(state.run?.mode==='explore'){seq=Math.max(seq,state.run.selfSequence||0);const mine=state.run.players.find(p=>p.id===state.actor.id),before=old?.run?.players?.find(p=>p.id===state.actor.id);if(mine?.spaceEpoch!==before?.spaceEpoch)clear();}
    entryControls?.update();
    const frozen = state.run?.frozen && state.actor.role === 'student';
    $('#pause-banner').hidden = !frozen && !blocked;
    if (frozen) clear();
  }

  async function refresh() { receive(await api.request('state?' + new URLSearchParams({ classId }))); }

  async function classroomControl(action, data = {}) {
    if (!state?.run) throw Error('진행 중인 수업이 없습니다.');
    await api.request('control', { method: 'POST', data: { classId, runId: state.run.id, action, ...data } });
    await refresh();
  }

  function recoverConnection() {
    clear();
    $('#connection').textContent = '재연결 중';
    $('#connection').classList.add('offline');
    if (disposed || blocked || recovering) return;
    recovering = true;
    recoveryTimer = setTimeout(async () => {
      recoveryTimer = null;
      try {
        await api.request('connect', { method: 'POST', data: { tabId: api.tabId, recover: true } });
        await refresh();
        subscribe();
      } catch (error) {
        if (['TAB_REPLACED', 'SESSION_EXPIRED', 'CLASS_FORBIDDEN'].includes(error.code)) {
          recovering = false;
          block({ error: error.code });
          return;
        }
        recoveryDelay = Math.min(recoveryDelay * 2, 8000);
        recovering = false;
        recoverConnection();
      }
    }, recoveryDelay);
  }

  function block(value) {
    clear();
    if (value.error === 'CONNECT_REQUIRED') {
      recoverConnection();
      return;
    }
    if (recoveryTimer) clearTimeout(recoveryTimer);
    recoveryTimer = null;
    blocked = true;
    $('#pause-banner').hidden = false;
    $('#pause-title').textContent = '입장 정보를 다시 확인해 주세요.';
    $('#pause-copy').textContent = api.messages[value.error] || value.error;
    $('#reconnect').hidden = false;
    $('#pause-help').hidden = true;
  }

  function subscribe() {
    stream?.close();
    stream = api.events(classId, receive, block, () => {
      stream?.close();
      recoverConnection();
    });
  }

  document.querySelectorAll('[data-vector]').forEach(element => {
    element.addEventListener('pointerdown', event => {
      event.preventDefault();
      element.setPointerCapture(event.pointerId);
      pointers.set(event.pointerId, element.dataset.vector.split(',').map(Number));
    });
    for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) element.addEventListener(type, event => pointers.delete(event.pointerId));
  });

  window.addEventListener('keydown', event => {
    const controlHasFocus = event.target?.closest?.('input,textarea,select,button,a,[contenteditable="true"],[role="textbox"]');
    if (vectors[event.code] && !controlHasFocus) {
      event.preventDefault();
      keys.add(event.code);
    }
  });
  window.addEventListener('keyup', event => keys.delete(event.code));
  window.addEventListener('blur', clear);
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) clear();
    else if (Date.now() - lastState > 3000) recoverConnection();
  });

  setInterval(async () => {
    const pair = state?.run?.pair;
    if (busy || blocked || document.hidden || Date.now() - lastState > 3000 || state?.run?.status !== 'running' || state.run.frozen || state.run?.process || entryControls?.busy || (state.run.mode!=='explore'&&(pair?.role !== 'runner' || pair.kind === 'program'))) return;
    let x = 0, z = 0;
    keys.forEach(key => { x += vectors[key][0]; z += vectors[key][1]; });
    pointers.forEach(v => { x += v[0]; z += v[1]; });
    if (!x && !z) return;
    const norm = Math.max(1, Math.hypot(x, z));
    busy = true;
    try {
      await command('move', { x: x / norm, z: z / norm, seq: ++seq,...(state.run.mode==='explore'?{spaceEpoch:state.run.players.find(p=>p.id===state.actor.id)?.spaceEpoch||0}:{}) });
    } catch (error) {
      if (['TAB_REPLACED', 'SESSION_EXPIRED'].includes(error.code)) block({ error: error.code });
      else if (!['ROUND_STALE', 'CLASS_FROZEN'].includes(error.code)) notice(error.message);
    } finally {
      busy = false;
    }
  }, 100);

  for (const name of ['#help', '#pause-help']) $(name).addEventListener('click', () => command('help').then(() => notice('선생님에게 도움 요청을 보냈어요.')).catch(error => notice(error.message)));
  $('#cave-view').addEventListener('click', () => { caveViewMode = 'cave'; caveStation = 0; caveLayerOn = true; attachViewMode(); view?.update(state); updateCaveControls(); });
  $('#cave-exit').addEventListener('click', () => { caveViewMode = 'surface'; caveLayerOn = false; attachViewMode(); view?.update(state); updateCaveControls(); });
  $('#cave-prev').addEventListener('click', () => { caveStation -= 1; attachViewMode(); view?.update(state); updateCaveControls(); });
  $('#cave-next').addEventListener('click', () => { caveStation += 1; attachViewMode(); view?.update(state); updateCaveControls(); });
  $('#follow-teacher')?.addEventListener('click', () => {
    if (view) {
      view.followTeacher = !view.followTeacher;
      updateFollowTeacherButton();
      renderTask();
    }
  });
  $('#reset-camera').addEventListener('click', () => view?.resetCamera());
  $('#low-quality').addEventListener('click', () => {
    if (!view) return;
    const low = $('#low-quality').getAttribute('aria-pressed') !== 'true';
    view.setLow(low);
    $('#low-quality').setAttribute('aria-pressed', String(low));
    notice(low ? '가벼운 화면으로 바꿨어요.' : '기본 화질로 바꿨어요.');
  });
  $('#reconnect').addEventListener('click', () => location.reload());
  window.addEventListener('pagehide', () => { disposed = true; if (recoveryTimer) clearTimeout(recoveryTimer); stream?.close(); entryControls?.dispose();view?.dispose(); });

  (async () => {
    if (!classId) throw Error('학급 입장 화면에서 다시 들어와 주세요.');
    if (window.EduAssets?.loadLibrary) await window.EduAssets.loadLibrary();
    await api.request('connect', { method: 'POST', data: { tabId: api.tabId } });
    await refresh();
    subscribe();
  })().catch(error => {
    notice(error.message);
    $('#connection').textContent = '입장 확인 필요';
    $('#task-panel').replaceChildren(node('h1', '다시 입장해 주세요.'), node('p', error.message), Object.assign(document.createElement('a'), { href: api.student ? 'student.html' : 'teacher.html', textContent: '입장 화면으로 이동' }));
  });
})();
