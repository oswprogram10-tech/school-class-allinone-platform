const fs = require('fs');
const path = require('path');

const roomPath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/src/room.js');
let code = fs.readFileSync(roomPath, 'utf8');

// 1. In renderTask, add teacher demo card in teacher view
const teacherProcCard = "      // Teacher terrain process control panel";
const teacherDemoBlock = `      // Teacher demo control panel
      const demoBox = node('div', '', 'process-card demo-card');
      demoBox.append(node('span', '교사 월드 시연 (공유 아바타)', 'eyebrow'));
      const demo = run.teacherDemo;
      if (!demo || !demo.active) {
        demoBox.append(node('p', '교사가 월드를 직접 걸으며 학생들에게 도로, 교량, 지형을 실시간으로 시연할 수 있습니다. (학생 자리 및 과제 불침범)'));
        demoBox.append(button('교사 시연 시작', async () => {
          await classroomControl('demo_start');
          notice('교사 시연을 시작했습니다. 방향키나 WASD로 이동하세요.');
        }));
      } else {
        demoBox.append(node('p', '선생님 아바타(보라색)가 월드에 표시 중입니다. 방향키나 WASD, 화면 버튼으로 이동할 수 있습니다.'));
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
      }
      target.append(demoBox);

`;

code = code.replace(teacherProcCard, teacherDemoBlock + teacherProcCard);

// 2. In renderTask, student view: show teacher demo banner if demo is active
const studentTaskEnd = "        target.append(choices, button('프로그램 실행', () => command('submit', { commands: localProgram })));\n      }\n    }";
const studentDemoBanner = `
    if (state.actor.role === 'student' && run.teacherDemo?.active) {
      const banner = node('div', '', 'process-card demo-banner');
      banner.append(node('strong', '👩‍🏫 선생님이 월드에서 시연 중입니다.'));
      const followBtn = button(view?.followTeacher ? '자유 시점으로 복귀' : '선생님 따라 보기', () => {
        if (view) {
          view.followTeacher = !view.followTeacher;
          updateFollowTeacherButton();
          renderTask();
        }
      });
      followBtn.classList.add('primary');
      banner.append(followBtn);
      target.prepend(banner);
    }`;

code = code.replace(studentTaskEnd, studentTaskEnd + '\n' + studentDemoBanner);

// 3. Add updateFollowTeacherButton and event listener
const receiveCaveUpdate = "    updateCaveControls();";
const receiveFollowUpdate = "    updateCaveControls();\n    updateFollowTeacherButton();";
code = code.replace(receiveCaveUpdate, receiveFollowUpdate);

const signatureCheck = "      state.actor.role === 'teacher' ? state.run?.pairs?.map(pairItem => [pairItem.id, pairItem.members, pairItem.round, pairItem.status, pairItem.phase]) : null";
const signatureWithDemo = signatureCheck + ",\n      state.run?.teacherDemo";
code = code.replace(signatureCheck, signatureWithDemo);

// Add helper function before receive
const helperFunc = `  function updateFollowTeacherButton() {
    const btn = $('#follow-teacher');
    if (!btn) return;
    const demoActive = Boolean(state?.run?.teacherDemo?.active && state?.actor.role === 'student');
    btn.hidden = !demoActive;
    if (demoActive) {
      btn.textContent = view?.followTeacher ? '선생님 따라보기 해제' : '선생님 따라보기';
      btn.classList.toggle('primary', Boolean(view?.followTeacher));
    }
  }
`;
code = code.replace("  function receive(value) {", helperFunc + "\n  function receive(value) {");

// Add click handler for #follow-teacher
const resetCameraHandler = "$('#reset-camera').addEventListener('click', () => view?.resetCamera());";
const followTeacherHandler = `$('#follow-teacher')?.addEventListener('click', () => {
    if (view) {
      view.followTeacher = !view.followTeacher;
      updateFollowTeacherButton();
      renderTask();
    }
  });\n  ` + resetCameraHandler;
code = code.replace(resetCameraHandler, followTeacherHandler);

// 4. Update movement setInterval to allow teacher demo movement
const oldMovementInterval = `  setInterval(async () => {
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
  }, 100);`;

const newMovementInterval = `  setInterval(async () => {
    const isTeacher = state?.actor?.role === 'teacher';
    const teacherDemoActive = isTeacher && Boolean(state?.run?.teacherDemo?.active);
    const pair = state?.run?.pair;
    if (busy || blocked || document.hidden || Date.now() - lastState > 3000 || state?.run?.status !== 'running' || state.run.frozen) return;
    if (!teacherDemoActive && (state.run?.process || entryControls?.busy || (state.run.mode!=='explore'&&(pair?.role !== 'runner' || pair.kind === 'program')))) return;
    let x = 0, z = 0;
    keys.forEach(key => { x += vectors[key][0]; z += vectors[key][1]; });
    pointers.forEach(v => { x += v[0]; z += v[1]; });
    if (!x && !z) return;
    const norm = Math.max(1, Math.hypot(x, z));
    busy = true;
    try {
      if (teacherDemoActive) {
        await api.request('control', { method: 'POST', data: { classId, runId: state.run.id, action: 'demo_move', dx: x / norm, dz: z / norm, seq: ++seq } });
      } else {
        await command('move', { x: x / norm, z: z / norm, seq: ++seq,...(state.run.mode==='explore'?{spaceEpoch:state.run.players.find(p=>p.id===state.actor.id)?.spaceEpoch||0}:{}) });
      }
    } catch (error) {
      if (['TAB_REPLACED', 'SESSION_EXPIRED'].includes(error.code)) block({ error: error.code });
      else if (!['ROUND_STALE', 'CLASS_FROZEN'].includes(error.code)) notice(error.message);
    } finally {
      busy = false;
    }
  }, 100);`;

code = code.replace(oldMovementInterval, newMovementInterval);

fs.writeFileSync(roomPath, code, 'utf8');
console.log('src/room.js successfully updated.');
