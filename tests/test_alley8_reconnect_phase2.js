'use strict';

// Focused synthetic regression for alley8 reconnect and teacher-stop handling.
// Runs only against the loopback gateway, synthetic identities and isolated Chrome profiles.
process.env.THINKGROW_HEADLESS = '0';

const assert = require('node:assert/strict');
const h = require('./game_execution_phase2_harness');

const ENGINE = { id: 'alley8', teacher: '/teacher/', student: '/student/' };

async function startFixture() {
  const hosting = await h.startHostingMock();
  const backend = h.createSyntheticBackend({
    gameId: ENGINE.id,
    classId: 'synthetic-alley8-reconnect',
    roomCode: '4826',
    entries: { teacher: ENGINE.teacher, student: ENGINE.student }
  });
  const backendPort = await h.listen(backend.server);
  const gateway = await h.startGateway({
    backendPort,
    secret: backend.secret,
    hostingOrigin: hosting.origin,
    maxEngines: 2
  });
  const classBase = gateway.origin + '/play/' + ENGINE.id + '/class/synthetic-alley8-reconnect';
  return { hosting, backend, gateway, classBase };
}

async function closeFixture(fixture, browsers) {
  for (const browser of browsers) await h.closeBrowser(browser);
  try { await fixture.gateway.close(); } catch {}
  try { await new Promise(resolve => fixture.backend.server.close(resolve)); } catch {}
  try { await new Promise(resolve => fixture.hosting.server.close(resolve)); } catch {}
}

async function launch(browser, fixture, token) {
  await h.enterViaLaunch(browser, fixture.gateway, fixture.hosting, token);
}

async function enterStudent(browser, fixture, roomCode) {
  await h.navigate(browser, fixture.classBase + '/student/?room=' + encodeURIComponent(roomCode), 'alley8 student lobby');
  await browser.session.waitFor("((document.getElementById('server-status-pill')||{}).innerText||'').includes('실행 중')", 'alley8 server online', 20000);
  await h.type(browser, '#input-name', '합성 학생');
  await h.click(browser, '#btn-enter');
}

async function run() {
  const fixture = await startFixture();
  let teacher, student;
  try {
    teacher = await h.openBrowser('alley8-reconnect-teacher');
    student = await h.openBrowser('alley8-reconnect-student');
    h.autoAcceptDialogs(teacher);

    await launch(teacher, fixture, 'teacher-session');
    await teacher.session.waitFor("/^\\d{4}$/.test((document.getElementById('room-code-display')||{}).textContent||'')", 'teacher room code', 30000);
    const roomCode = await teacher.session.evaluate("document.getElementById('room-code-display').textContent");
    assert.match(roomCode, /^\d{4}$/, 'teacher should display a four-digit room code');

    await launch(student, fixture, 'student-session');
    await enterStudent(student, fixture, roomCode);
    await student.session.waitFor("(document.getElementById('blocker')||{}).style.display==='flex'", 'student joined', 30000);
    await teacher.session.waitFor("document.querySelectorAll('#student-list .student-item').length===1", 'student roster', 15000);

    // Deliberately choose the wrong tutorial route so the server has a nonzero
    // retry count and a distinct status to restore after a full page reload.
    await student.session.send('Page.bringToFront');
    await h.sleep(150);
    await h.click(student, '#start-btn');
    await student.session.waitFor('document.pointerLockElement===document.body', 'student pointer lock', 10000);
    await h.holdKeys(student, [h.KEYS.s], 5000);
    await student.session.waitFor("(document.getElementById('explanation-modal')||{}).style.display==='flex'", 'wrong-route feedback', 15000);
    await teacher.session.waitFor("document.querySelector('#student-list .student-item').innerText.includes('시도: 1회')", 'server recorded one retry', 15000);

    await student.session.send('Page.reload', { ignoreCache: true });
    await enterStudent(student, fixture, roomCode);
    await student.session.waitFor("(document.getElementById('blocker')||{}).style.display==='flex'", 'student rejoined after reload', 30000);
    const wrongProgress = await student.session.evaluate('({stage:window._game.currentStage,status:window._game.sessionStatus,attempts:window._game.attemptsCount})');
    assert.deepEqual(wrongProgress, { stage: 0, status: 'wrong', attempts: 1 }, 'reconnect must restore server stage, status and attempts');

    // Continue along the valid tutorial route and confirm a later stage is also restored.
    await student.session.send('Page.bringToFront');
    await h.click(student, '#start-btn');
    await student.session.waitFor('document.pointerLockElement===document.body', 'resumed pointer lock', 10000);
    await student.session.evaluate('window._game.playerPos.z=18;window._game.checkCorridorTransition()');
    await student.session.waitFor('window._game.currentStage>=1', 'tutorial corridor cleared', 15000);
    const advanced = await student.session.evaluate('({stage:window._game.currentStage,status:window._game.sessionStatus,attempts:window._game.attemptsCount})');
    assert.equal(advanced.stage, 1, 'student should have reached stage 1');
    assert.equal(advanced.status, 'playing', 'server progress should return to playing after continuing');
    assert.equal(advanced.attempts, 1, 'retry count should remain intact during play');

    await student.session.send('Page.reload', { ignoreCache: true });
    await enterStudent(student, fixture, roomCode);
    await student.session.waitFor("(document.getElementById('blocker')||{}).style.display==='flex'", 'student rejoined at later stage', 30000);
    const restored = await student.session.evaluate('({stage:window._game.currentStage,status:window._game.sessionStatus,attempts:window._game.attemptsCount})');
    assert.deepEqual(restored, advanced, 'reconnect should restore stage 1 progress without resetting retries');

    await teacher.session.send('Page.bringToFront');
    await h.click(teacher, '#btn-end-session');
    await student.session.waitFor("(document.getElementById('session-ended-modal')||{}).style.display==='flex'", 'teacher stopped the room', 15000);

    // A fresh browser document represents a student's later attempt to rejoin.
    await student.session.send('Page.reload', { ignoreCache: true });
    await enterStudent(student, fixture, roomCode);
    await student.session.waitFor("(document.getElementById('lobby-error')||{}).textContent.includes('게임 세션을 종료')", 'post-stop rejoin rejected', 15000);
    const rejected = await student.session.evaluate("({error:document.getElementById('lobby-error').textContent,gameStarted:(document.getElementById('blocker')||{}).style.display==='flex'})");
    assert.match(rejected.error, /게임 세션을 종료/, 'closed-session reason should be shown to the student');
    assert.equal(rejected.gameStarted, false, 'a stopped session must not admit the student');

    const oldCode = roomCode;
    await teacher.session.evaluate("document.getElementById('btn-new-code').click()");
    await teacher.session.waitFor(`document.getElementById('room-code-display').textContent!==${JSON.stringify(oldCode)}`, 'teacher opened a fresh room', 10000);
    const newCode = await teacher.session.evaluate("document.getElementById('room-code-display').textContent");
    await student.session.send('Page.reload', { ignoreCache: true });
    await enterStudent(student, fixture, newCode);
    await student.session.waitFor("(document.getElementById('blocker')||{}).style.display==='flex'", 'student joined the fresh room', 30000);
    const freshProgress = await student.session.evaluate('({stage:window._game.currentStage,status:window._game.sessionStatus,attempts:window._game.attemptsCount})');
    assert.deepEqual(freshProgress, { stage: 0, status: 'playing', attempts: 0 }, 'teacher-issued fresh room should start a clean session');

    console.log('PASS alley8 reconnect restores stage/status/attempts:', JSON.stringify({ wrongProgress, restored }));
    console.log('PASS alley8 teacher-stopped room rejects later student rejoin:', JSON.stringify(rejected));
    console.log('PASS alley8 teacher-issued room code opens a clean session:', JSON.stringify({ oldCode, newCode, freshProgress }));
  } finally {
    await closeFixture(fixture, [teacher, student]);
  }
}

run().catch(error => {
  console.error('FAIL alley8 reconnect regression:', error.stack || error);
  process.exitCode = 1;
});
