const fs = require('fs');
const path = require('path');

const roomPath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/src/room.js');
let roomCode = fs.readFileSync(roomPath, 'utf8').replaceAll('\r\n', '\n');

// 1. Update room.js for Teacher Demo keyboard & interval loop
const oldDemoCard = `      // Teacher demo control panel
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
      target.append(demoBox);`;

const newDemoCard = `      // Teacher demo control panel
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
      target.append(demoBox);`;

if (!roomCode.includes(oldDemoCard)) {
  console.error('oldDemoCard not found');
  process.exit(1);
}
roomCode = roomCode.replace(oldDemoCard, newDemoCard);

// Add teacher demo key listeners and loop in room.js
const demoHelperCode = `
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
`;

// Insert demoHelperCode before receive(value)
const recvIdx = roomCode.indexOf('  function receive(value) {');
if (recvIdx === -1) {
  console.error('receive not found');
  process.exit(1);
}
roomCode = roomCode.slice(0, recvIdx) + demoHelperCode + roomCode.slice(recvIdx);

// Call syncTeacherDemoLoop() inside receive(value)
const recvStart = '  function receive(value) {\n    if (recoveryTimer) clearTimeout(recoveryTimer);';
const recvCall = '  function receive(value) {\n    if (recoveryTimer) clearTimeout(recoveryTimer);\n    syncTeacherDemoLoop();';
roomCode = roomCode.replace(recvStart, recvCall);

fs.writeFileSync(roomPath, roomCode.replaceAll('\n', '\r\n'), 'utf8');
console.log('Successfully updated src/room.js');
