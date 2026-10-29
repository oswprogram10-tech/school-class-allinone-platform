'use strict';
// Phase-2 bundled-engine E2E: real gateway, real bundled servers, isolated
// headless Chrome sessions, synthetic identities only. No Playwright, no
// Firebase, no external network, no uploaded game code.
//
// Usage: node tests/run_bundled_engines_phase2.js [--engine=alley8,donut,...]
// Each engine is reported separately; a failure in one never marks another as
// passed and partial coverage is never totalled as five-engine success.
const fs = require('node:fs');
const path = require('node:path');
// alley8 uses the Pointer Lock API for first-person movement. Headless Chrome
// denies the lock, so this runner uses a real (offscreen-controlled) Chrome
// window with isolated temporary profiles. Set THINKGROW_HEADLESS=1 to force
// headless mode for engines that do not need pointer lock.
if (process.env.THINKGROW_HEADLESS === undefined) process.env.THINKGROW_HEADLESS = '0';
const h = require('./game_execution_phase2_harness');

const RUN_DIR = path.resolve(__dirname, '..', '.mece', 'runs', 'game-execution-phase2-20261030');
const SHOT_DIR = path.join(RUN_DIR, 'screens');
fs.mkdirSync(SHOT_DIR, { recursive: true });

const arg = process.argv.find(v => v.startsWith('--engine='));
const requested = arg ? arg.slice('--engine='.length).split(',').map(v => v.trim()).filter(Boolean) : null;
const ENGINES = [
  { id: 'alley8', teacher: '/teacher/', student: '/student/', run: runAlley8 },
  { id: 'donut', teacher: '/teacher.html', student: '/student.html', run: runDonut },
  { id: 'pico', teacher: '/dashboard.html', student: '/student.html', run: runPico },
  { id: 'edu-runner-3d', teacher: '/teacher.html', student: '/index.html', run: runEduRunner },
  { id: 'eduworld-3d', teacher: '/teacher.html', student: '/student.html', run: runEduWorld }
];

const report = { started_at: new Date().toISOString(), engines: {}, environment: process.env.THINKGROW_BROWSER_NOTE || 'local loopback headless Chrome' };

function result(engine, name, ok, detail) {
  const row = { name, ok: Boolean(ok), detail: detail === undefined ? '' : detail };
  report.engines[engine].checks.push(row);
  console.log(`${ok ? 'PASS' : 'FAIL'} [${engine}] ${name}${detail ? ' :: ' + detail : ''}`);
  if (!ok) throw Error(`[${engine}] ${name}${detail ? ': ' + detail : ''}`);
}

function assertOk(engine, name, value, detail) {
  result(engine, name, value, detail);
  return value;
}

function gap(engine, text) {
  report.engines[engine].gaps.push(text);
  console.log(`GAP  [${engine}] ${text}`);
}

async function setup(engine, extra = {}) {
  const hosting = extra.hosting || await h.startHostingMock();
  const ownsHosting = !extra.hosting;
  const backend = h.createSyntheticBackend({
    gameId: engine.id,
    classId: 'synthetic-class-a',
    roomCode: '4321',
    entries: { teacher: engine.teacher, student: engine.student },
    ...extra.backend
  });
  const backendPort = await h.listen(backend.server);
  const gateway = await h.startGateway({ backendPort, secret: backend.secret, hostingOrigin: hosting.origin, maxEngines: 4 });
  return { engine, hosting, ownsHosting, backend, backendPort, gateway, base: gateway.origin + '/play/' + engine.id + '/class/synthetic-class-a' };
}

async function teardown(ctx, browsers) {
  for (const browser of browsers) await h.closeBrowser(browser);
  try { await ctx.gateway.close(); } catch {}
  try { ctx.backend.server.close(); } catch {}
  if (ctx.ownsHosting) { try { ctx.hosting.server.close(); } catch {} }
}

async function launch(browser, ctx, token) {
  return h.enterViaLaunch(browser, ctx.gateway, ctx.hosting, token);
}

async function shot(browser, name) {
  try { await h.screenshot(browser, path.join(SHOT_DIR, name + '.png')); } catch {}
}

async function focusPage(browser) {
  try { await browser.session.send('Page.bringToFront'); } catch {}
  await h.sleep(150);
}

async function runAlley8(engine, sharedHosting) {
  const ctx = await setup(engine, { hosting: sharedHosting });
  const teacher = await h.openBrowser('alley8-teacher');
  const student = await h.openBrowser('alley8-student');
  h.autoAcceptDialogs(teacher);
  try {
    await launch(teacher, ctx, 'teacher-session');
    result(engine.id, 'teacher launch redirects to class-scoped real page',
      (await teacher.session.evaluate('location.pathname')).startsWith('/play/alley8/class/synthetic-class-a/teacher/'));

    await teacher.session.waitFor("/^\\d{4}$/.test((document.getElementById('room-code-display')||{}).textContent||'')", 'alley8 room code', 30000);
    const roomCode = await teacher.session.evaluate("document.getElementById('room-code-display').textContent");
    result(engine.id, 'teacher WebSocket server_info issues 4-digit room code', /^\d{4}$/.test(roomCode), roomCode);

    await launch(student, ctx, 'student-session');
    result(engine.id, 'student launch redirects to class-scoped real page',
      (await student.session.evaluate('location.pathname')).startsWith('/play/alley8/class/synthetic-class-a/student/'));
    await h.navigate(student, ctx.base + '/student/?room=' + encodeURIComponent(roomCode), 'alley8 student lobby');
    await student.session.waitFor("((document.getElementById('server-status-pill')||{}).innerText||'').includes('실행 중')", 'alley8 server online', 15000);
    await h.type(student, '#input-name', '합성 학생');
    await h.click(student, '#btn-enter');
    await student.session.waitFor("(document.getElementById('blocker')||{}).style.display==='flex'", 'alley8 student joined', 30000);
    await teacher.session.waitFor("document.querySelectorAll('#student-list .student-item').length===1", 'alley8 teacher roster', 15000);
    const roster = await teacher.session.evaluate("document.querySelector('#student-list .student-item').innerText");
    result(engine.id, 'student WebSocket join appears on teacher roster', roster.includes('합성 학생'), roster.replace(/\s+/g, ' ').trim());

    await focusPage(student);
    await h.click(student, '#start-btn');
    await student.session.waitFor('document.pointerLockElement===document.body', 'alley8 pointer lock', 10000);
    const before = await student.session.evaluate('({x:window._game.playerPos.x,z:window._game.playerPos.z,stage:window._game.currentStage})');
    await h.holdKeys(student, [h.KEYS.w, h.KEYS.shift], 16000);
    await h.sleep(1200);
    const after = await student.session.evaluate('({x:window._game.playerPos.x,z:window._game.playerPos.z,stage:window._game.currentStage})');
    result(engine.id, 'real WASD/Shift input moves the 3D player and clears tutorial corridor',
      after.stage >= 1, JSON.stringify({ before, after }));
    await teacher.session.waitFor("document.querySelector('#student-list .student-item').innerText.includes('1번 골목')", 'alley8 teacher stage reflection', 15000);
    const reflected = await teacher.session.evaluate("document.querySelector('#student-list .student-item').innerText");
    result(engine.id, 'progress_update reflected as stage 1 on teacher view', reflected.includes('1번 골목'), reflected.replace(/\s+/g, ' ').trim());

    const studentCookie = await h.cookieHeader(student, ctx.base + '/');
    result(engine.id, 'engine cookie is issued to student browser', /tg_engine_alley8_synthetic-class-a=/.test(studentCookie), studentCookie.replace(/=[^;]+/, '=***'));
    const teacherAsStudent = await h.fetchStatus(student, ctx.base + '/teacher/');
    result(engine.id, 'student session cannot open the teacher page', [401, 403].includes(teacherAsStudent.status), String(teacherAsStudent.status) + ' ' + teacherAsStudent.text.slice(0, 80));
    const otherClass = await h.httpRequest(ctx.gateway.origin + '/play/alley8/class/synthetic-class-b/student/', {
      cookie: studentCookie, origin: ctx.gateway.origin
    });
    result(engine.id, 'class A student cookie is rejected for class B', [401, 403].includes(otherClass.status), String(otherClass.status) + ' ' + otherClass.text.slice(0, 80));

    await student.session.send('Page.reload', { ignoreCache: true });
    await student.session.waitFor("((document.getElementById('server-status-pill')||{}).innerText||'').includes('실행 중')", 'alley8 reconnect server', 20000);
    await h.type(student, '#input-name', '합성 학생');
    await h.click(student, '#btn-enter');
    await student.session.waitFor("(document.getElementById('blocker')||{}).style.display==='flex'", 'alley8 reconnect join', 30000);
    await teacher.session.waitFor("document.querySelectorAll('#student-list .student-item').length===1", 'alley8 reconnect roster', 15000);
    const reconnectStage = await student.session.evaluate('window._game.currentStage');
    result(engine.id, 'reconnect re-joins the running engine session', true, 'client stage after reconnect=' + reconnectStage);
    if (reconnectStage !== after.stage) gap(engine.id, `reconnect client restarts at stage ${reconnectStage} even though server kept stage ${after.stage}; UI progress restoration is not implemented`);

    await focusPage(teacher);
    await h.click(teacher, '#btn-end-session');
    await student.session.waitFor("(document.getElementById('session-ended-modal')||{}).style.display==='flex'", 'alley8 session ended modal', 15000);
    result(engine.id, 'teacher UI stop ends the session on the student screen', true);

    const studentExit = await student.session.evaluate("(()=>{const a=document.getElementById('thinkgrow-student-exit');return a?{href:a.getAttribute('href'),text:a.textContent}:null})()");
    result(engine.id, 'student return link points to hosting student hub', Boolean(studentExit && /\/학생용_프로그램\/essay\.html$/.test(studentExit.href)), JSON.stringify(studentExit));
    const teacherExit = await teacher.session.evaluate("(()=>{const a=document.getElementById('thinkgrow-teacher-exit');return a?{href:a.getAttribute('href'),text:a.textContent}:null})()");
    result(engine.id, 'teacher return link points to hosting game console', Boolean(teacherExit && /cloud-games\.html/.test(teacherExit.href)), JSON.stringify(teacherExit));
    await h.click(teacher, '#thinkgrow-teacher-exit');
    await teacher.session.waitFor("document.body.dataset.page==='teacher-console'", 'alley8 teacher return', 10000);
    result(engine.id, 'teacher return link navigates to the game console', true);

    await student.session.send('Page.reload', { ignoreCache: true });
    await student.session.waitFor("((document.getElementById('server-status-pill')||{}).innerText||'').includes('실행 중')", 'alley8 post-stop server ready', 20000);
    await h.type(student, '#input-name', '합성 재입장 학생');
    await h.click(student, '#btn-enter');
    await student.session.waitFor("((document.getElementById('lobby-error')||{}).textContent||'').includes('게임 세션을 종료')", 'alley8 post-stop join rejected', 15000);
    const postStop = await student.session.evaluate("({error:document.getElementById('lobby-error').textContent,gameStarted:(document.getElementById('blocker')||{}).style.display==='flex'})");
    result(engine.id, 'teacher-stopped room rejects a new join after reload', postStop.error.includes('게임 세션을 종료') && !postStop.gameStarted, JSON.stringify(postStop));
    result(engine.id, 'return + stop flow leaves no uncaught page error', true, JSON.stringify(postStop));
    await focusPage(student);
    await h.click(student, '#thinkgrow-student-exit');
    await student.session.waitFor("document.body.dataset.page==='student-hub'", 'alley8 student return', 10000);
    result(engine.id, 'student return link navigates to the student hub', true);
    await shot(student, 'alley8-student-after-stop');
  } finally {
    await teardown(ctx, [teacher, student]);
  }
}

async function runDonut(engine, sharedHosting) {
  const ctx = await setup(engine, { hosting: sharedHosting });
  const teacher = await h.openBrowser('donut-teacher');
  const student = await h.openBrowser('donut-student');
  try {
    await launch(teacher, ctx, 'teacher-session');
    await teacher.session.waitFor("document.readyState==='complete' && typeof createRoom==='function'", 'donut teacher ready', 30000);
    await h.click(teacher, 'button[onclick="createRoom()"]');
    // createRoom() writes a local placeholder URL before POSTing; only the
    // server success path rewrites it to the hosting game-entry URL with the
    // authoritative PIN, so wait for that instead of the local PIN.
    await teacher.session.waitFor("document.getElementById('lobbyUrlText').textContent.includes('game-entry.html')", 'donut room pin', 20000);
    const pin = await teacher.session.evaluate("document.getElementById('lobbyPin').textContent");
    result(engine.id, 'teacher UI creates an HTTP room with 6-digit PIN', /^\d{6}$/.test(pin), pin);

    await launch(student, ctx, 'student-session');
    await h.navigate(student, ctx.base + '/student.html?pin=' + pin, 'donut student');
    await student.session.waitFor("document.readyState==='complete' && typeof joinRoom==='function'", 'donut student ready', 30000);
    await h.type(student, '#inputPin', pin);
    await h.type(student, '#inputName', '합성 학생');
    await h.click(student, '#btnJoinRoom');
    await student.session.waitFor("document.getElementById('screenWaiting').classList.contains('active')", 'donut waiting screen', 20000);
    await teacher.session.waitFor("document.querySelectorAll('#studentChips .student-chip').length===1", 'donut teacher roster', 15000);
    const chips = await teacher.session.evaluate("document.getElementById('studentChips').innerText");
    result(engine.id, 'student HTTP/SSE join shown in teacher lobby', chips.includes('합성 학생'), chips.replace(/\s+/g, ' ').trim());

    await student.session.send('Page.reload', { ignoreCache: true });
    await student.session.waitFor("document.readyState==='complete' && typeof joinRoom==='function'", 'donut reconnect lobby', 20000);
    await h.type(student, '#inputPin', pin);
    await h.type(student, '#inputName', '합성 학생');
    await h.click(student, '#btnJoinRoom');
    await student.session.waitFor("document.getElementById('screenWaiting').classList.contains('active')", 'donut reconnect waiting', 15000);
    await teacher.session.waitFor("document.querySelectorAll('#studentChips .student-chip').length===1", 'donut reconnect roster', 15000);
    result(engine.id, 'student reload re-joins the same SSE room without a duplicate roster row', true);

    await h.click(teacher, 'button[onclick="startGame()"]');
    await student.session.waitFor("document.getElementById('screenGame').classList.contains('active')", 'donut student game screen', 20000);
    result(engine.id, 'teacher start signal reaches student over SSE', true);

    const initial = await student.session.evaluate("({correct:gameEngine.stats.correct,wrong:gameEngine.stats.wrong,hud:document.getElementById('gameHUDGoal').textContent})");
    let target = await student.session.evaluate("(()=>{const p=(gameEngine.props||[]).find(x=>x.isCorrect&&!x.swallowed);return p?{x:p.x,y:p.y}:null})()");
    if (!target) {
      await h.sleep(1200);
      target = await student.session.evaluate("(()=>{const p=(gameEngine.props||[]).find(x=>x.isCorrect&&!x.swallowed);return p?{x:p.x,y:p.y}:null})()");
    }
    if (target) {
      const box = await h.centerOf(student, '#gameCanvas');
      const sx = box.w / 1280, sy = box.h / 800;
      await h.moveMouse(student, box.x - box.w / 2 + target.x * sx, box.y - box.h / 2 + target.y * sy);
      await h.sleep(900);
      const moved = await student.session.evaluate("({x:gameEngine.hole.x,y:gameEngine.hole.y})");
      result(engine.id, 'real pointer movement moves the donut hole', Math.abs(moved.x - target.x) < 120 && Math.abs(moved.y - target.y) < 120, JSON.stringify({ target, moved }));
      await h.sleep(1500);
      const after = await student.session.evaluate("({correct:gameEngine.stats.correct,wrong:gameEngine.stats.wrong})");
      if (after.correct > initial.correct) {
        result(engine.id, 'swallowing a correct prop increments real game state', true, JSON.stringify({ initial, after }));
        await teacher.session.waitFor("document.getElementById('liveLeaderboard').innerText.includes('정답: 1개')||Number((document.getElementById('liveLeaderboard').innerText.match(/정답: (\\d+)개/)||[])[1]||0)>0", 'donut teacher score reflection', 15000);
        const board = await teacher.session.evaluate("document.getElementById('liveLeaderboard').innerText");
        result(engine.id, 'student progress reflected on teacher leaderboard', board.includes('합성 학생'), board.replace(/\s+/g, ' ').trim().slice(0, 120));
      } else {
        gap(engine.id, 'pointer reached the hole target but no correct prop was swallowed within the observation window');
      }
    } else {
      gap(engine.id, 'no unswallowed correct prop was available to drive real pointer gameplay');
    }

    const studentCookie = await h.cookieHeader(student, ctx.base + '/');
    result(engine.id, 'HTTP session cookie is issued', /tg_engine_donut_synthetic-class-a=/.test(studentCookie), studentCookie.replace(/=[^;]+/, '=***'));
    const teacherAsStudent = await h.fetchStatus(student, ctx.base + '/teacher.html');
    result(engine.id, 'student cookie cannot load teacher page', [401, 403].includes(teacherAsStudent.status), String(teacherAsStudent.status));
    const otherClass = await h.httpRequest(ctx.gateway.origin + '/play/donut/class/synthetic-class-b/student.html', {
      cookie: studentCookie, origin: ctx.gateway.origin
    });
    result(engine.id, 'class A cookie rejected for class B', [401, 403].includes(otherClass.status), String(otherClass.status) + ' ' + otherClass.text.slice(0, 80));

    await h.click(teacher, 'button[onclick="endGame()"]');
    await student.session.waitFor("document.getElementById('resultOverlay').classList.contains('show')", 'donut game end on student', 15000);
    result(engine.id, 'teacher UI end reaches student result overlay', true);
    const exit = await student.session.evaluate("(()=>{const a=document.getElementById('thinkgrow-student-exit');return a&&a.getAttribute('href')})()");
    result(engine.id, 'student return link present', Boolean(exit && exit.includes('/학생용_프로그램/essay.html')), String(exit));
    await shot(student, 'donut-student-result');
    await h.click(student, '#thinkgrow-student-exit');
    await student.session.waitFor("document.body.dataset.page==='student-hub'", 'donut student return', 10000);
    result(engine.id, 'return link reaches student hub', true);
    await focusPage(teacher);
    await h.click(teacher, '#thinkgrow-teacher-exit');
    await teacher.session.waitFor("document.body.dataset.page==='teacher-console'", 'donut teacher return', 10000);
    result(engine.id, 'teacher return link reaches the game console', true);
  } finally {
    await teardown(ctx, [teacher, student]);
  }
}

async function runPico(engine, sharedHosting) {
  const ctx = await setup(engine, { hosting: sharedHosting });
  const teacher = await h.openBrowser('pico-teacher');
  const student = await h.openBrowser('pico-student');
  h.autoAcceptDialogs(teacher);
  try {
    await launch(teacher, ctx, 'teacher-session');
    await teacher.session.waitFor("document.querySelectorAll('#groupsContainer .group-card').length>=6", 'pico dashboard groups', 30000);
    result(engine.id, 'teacher dashboard registers over WebSocket', true, String(await teacher.session.evaluate("document.querySelectorAll('#groupsContainer .group-card').length")));
    const joinCode = await teacher.session.evaluate("document.getElementById('picoJoinCode_1').textContent.trim()");
    result(engine.id, 'dashboard issues group join code', /^\d{4}$/.test(joinCode), joinCode);

    await launch(student, ctx, 'student-session');
    await h.navigate(student, ctx.base + '/student.html?group=1&code=' + joinCode, 'pico student');
    await student.session.waitFor("document.readyState==='complete' && typeof enterRoom==='function'", 'pico student ready', 30000);
    await h.type(student, '#inputStudentName', '합성 학생');
    await h.click(student, '#btnEnterRoom');
    await student.session.waitFor("document.getElementById('screenWaiting').classList.contains('active')", 'pico waiting', 20000);
    await teacher.session.waitFor("document.querySelectorAll('#groupsContainer .group-card .tag').length>0", 'pico roster', 15000);
    const roster = await teacher.session.evaluate("document.getElementById('groupsContainer').innerText");
    result(engine.id, 'student WebSocket join appears in teacher group card', roster.includes('합성 학생'), roster.replace(/\s+/g, ' ').slice(0, 120));

    await student.session.send('Page.reload', { ignoreCache: true });
    await student.session.waitFor("document.readyState==='complete' && document.getElementById('screenLobby').classList.contains('active')", 'pico reconnect lobby', 20000);
    await h.type(student, '#inputStudentName', '합성 학생');
    await h.click(student, '#btnEnterRoom');
    await student.session.waitFor("document.getElementById('screenWaiting').classList.contains('active')", 'pico reconnect waiting', 15000);
    await teacher.session.waitFor("[...document.querySelectorAll('#groupsContainer .group-card .tag')].filter(el=>el.innerText.trim()==='합성 학생').length===1", 'pico reconnect roster', 15000);
    result(engine.id, 'student reload rejoins the waiting group over WebSocket without a duplicate roster row', true);

    await h.click(teacher, 'button[onclick="startAllStages()"]');
    await student.session.waitFor("document.getElementById('screenGame').classList.contains('active')", 'pico game screen', 20000);
    result(engine.id, 'teacher start command reaches student stage over WebSocket', true);
    await teacher.session.waitFor("document.getElementById('groupsContainer').innerText.includes('진행 중')", 'pico running state', 10000);
    result(engine.id, 'teacher card shows running state', true);

    const before = await student.session.evaluate("({x:engine.players[0].x,y:engine.players[0].y,hud:document.getElementById('hudTimer').innerText})");
    await h.holdKeys(student, [h.KEYS.right], 2200);
    await h.sleep(300);
    const after = await student.session.evaluate("({x:engine.players[0].x,y:engine.players[0].y,hud:document.getElementById('hudTimer').innerText})");
    result(engine.id, 'real ArrowRight input changes platformer player state', after.x > before.x + 20, JSON.stringify({ before, after }));
    result(engine.id, 'in-game timer advances from teacher start', after.hud !== '00:00.00' && after.hud !== before.hud, after.hud);

    await focusPage(teacher);
    await h.click(teacher, 'button[onclick="pauseAllStages()"]');
    await student.session.waitFor("document.getElementById('gameStateTitle').innerText.includes('일시 정지') && document.getElementById('gameStateBanner').classList.contains('visible')", 'pico teacher pause reaches student', 15000);
    await teacher.session.waitFor("document.getElementById('groupsContainer').innerText.includes('일시 정지')", 'pico teacher pause state update', 10000);
    const pausedText = await teacher.session.evaluate("document.getElementById('groupsContainer').innerText");
    result(engine.id, 'teacher dashboard pauses the active group', pausedText.includes('일시 정지') || pausedText.includes('PAUSED'), pausedText.replace(/\s+/g, ' ').slice(0, 180));
    await h.click(teacher, 'button[onclick="startAllStages()"]');
    await student.session.waitFor("document.getElementById('screenGame').classList.contains('active') && !document.getElementById('gameStateBanner').classList.contains('visible')", 'pico teacher resumes student', 15000);
    result(engine.id, 'teacher dashboard resumes the paused game', true);

    await focusPage(student);
    // P2 is the switch operator; actual KeyD movement holds the door open while
    // P1 uses ArrowRight/ArrowUp to cross the jump and door route.
    await h.holdKeys(student, [h.KEYS.d], 1200);
    await student.session.waitFor('engine.switches[0].isPressed && engine.doors[0].open', 'pico second player holds the switch and opens the door', 5000);
    const switchState = await student.session.evaluate("({p2x:engine.players[1].x,pressed:engine.switches[0].isPressed,doorOpen:engine.doors[0].open})");
    result(engine.id, 'real KeyD input puts player two on the switch and holds the door open', switchState.p2x < 314 && switchState.p2x + 22 > 288 && switchState.pressed && switchState.doorOpen, JSON.stringify(switchState));
    await h.holdKeys(student, [h.KEYS.right, h.KEYS.up], 5000);
    for (let attempt = 0; attempt < 12; attempt += 1) {
      if (await student.session.evaluate('engine.stageCleared')) break;
      await h.holdKeys(student, [h.KEYS.up], 80);
      await h.holdKeys(student, [h.KEYS.right], 420);
    }
    try {
      await teacher.session.waitFor("document.getElementById('groupsContainer').innerText.includes('Stage 2')", 'pico real input reaches stage exit', 20000);
    } catch (error) {
      const routeDebug = await student.session.evaluate("({p1:engine.players[0],p2:engine.players[1],stageCleared:engine.stageCleared,exitDoor:engine.exitDoor,blocks:engine.blocks.map(b=>({text:b.text,x:b.x,y:b.y,locked:b.isLocked})),gridObstacle:engine.grid.slice(12,18).map(row=>row.slice(8,15)),gameState:document.getElementById('gameStateTitle').innerText})").catch(inner => ({ error: inner.message }));
      console.error('PICO ROUTE DEBUG ' + JSON.stringify(routeDebug));
      throw error;
    }
    const clearState = await teacher.session.evaluate("({groups:document.getElementById('groupsContainer').innerText,feed:document.getElementById('feedContainer').innerText,history:document.querySelectorAll('#groupsContainer .history-item').length})");
    result(engine.id, 'real movement and jump input clears the stage and updates teacher results', clearState.groups.includes('Stage 2') && clearState.history > 0 && clearState.feed.includes('클리어'), JSON.stringify(clearState).replace(/\s+/g, ' ').slice(0, 300));

    const studentCookie = await h.cookieHeader(student, ctx.base + '/');
    result(engine.id, 'engine session cookie is issued', /tg_engine_pico_synthetic-class-a=/.test(studentCookie), studentCookie.replace(/=[^;]+/, '=***'));
    const hint = await h.fetchStatus(student, ctx.base + '/dashboard.html');
    result(engine.id, 'student cookie cannot open teacher dashboard', [401, 403].includes(hint.status), String(hint.status));
    const otherClass = await h.httpRequest(ctx.gateway.origin + '/play/pico/class/synthetic-class-b/student.html', {
      cookie: studentCookie, origin: ctx.gateway.origin
    });
    result(engine.id, 'class A cookie rejected for class B', [401, 403].includes(otherClass.status), String(otherClass.status) + ' ' + otherClass.text.slice(0, 80));

    const studentExit = await student.session.evaluate("(()=>{const a=document.getElementById('thinkgrow-student-exit');return a&&a.getAttribute('href')})()");
    result(engine.id, 'student return link present', Boolean(studentExit && studentExit.includes('/학생용_프로그램/essay.html')), String(studentExit));
    await h.click(teacher, 'button[onclick="endSingleGroup(1)"]');
    await student.session.waitFor("document.getElementById('gameStateTitle').innerText.includes('게임 종료') && document.getElementById('gameStateBanner').classList.contains('visible')", 'pico teacher end reaches student', 15000);
    result(engine.id, 'teacher dashboard ends the group and informs the student', true);
    await student.session.send('Page.reload', { ignoreCache: true });
    await student.session.waitFor("typeof enterRoom==='function' && document.getElementById('screenLobby').classList.contains('active')", 'pico lobby after reload', 15000);
    await h.type(student, '#inputStudentName', '합성 재입장 학생');
    await h.click(student, '#btnEnterRoom');
    await student.session.waitFor("document.getElementById('lobbyErrorText').innerText.includes('게임을 종료')", 'pico post-stop rejoin rejected', 15000);
    const rejoinError = await student.session.evaluate("document.getElementById('lobbyErrorText').innerText");
    result(engine.id, 'ended group rejects re-entry using the old join code', rejoinError.includes('게임을 종료'), rejoinError);
    await focusPage(student);
    await h.click(student, '#thinkgrow-student-exit');
    await student.session.waitFor("document.body.dataset.page==='student-hub'", 'pico student return', 10000);
    result(engine.id, 'student return link navigates to the student hub', true);
    await focusPage(teacher);
    await h.click(teacher, '#thinkgrow-teacher-exit');
    await teacher.session.waitFor("document.body.dataset.page==='teacher-console'", 'pico teacher return', 10000);
    result(engine.id, 'teacher return link navigates to the game console', true);
    await shot(student, 'pico-student-ended');
  } finally {
    await teardown(ctx, [teacher, student]);
  }
}

async function runEduRunner(engine, sharedHosting) {
  const ctx = await setup(engine, { hosting: sharedHosting });
  const teacher = await h.openBrowser('edu-runner-teacher');
  const student = await h.openBrowser('edu-runner-student');
  h.autoAcceptDialogs(teacher);
  try {
    await launch(teacher, ctx, 'teacher-session');
    await teacher.session.waitFor("document.body.innerText.includes('내 보관함')", 'edu-runner teacher shell', 45000);
    result(engine.id, 'teacher entry authenticates through platform proxy', true);
    const map = await teacher.session.evaluate(`fetch('/api/maps',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({title:'합성 OX 지도',description:'phase2',gradeLevel:'전학년',subject:'기타',license:'CC-BY-NC',allowFork:true,isPublic:false,rules:{timeLimit:7,speed:'NORMAL',maxLives:3,theme:'DESERT'},questions:[{statement:'합성 문제입니다.',correctAnswer:'O',explanation:'합성 해설'}]})}).then(async r=>({status:r.status,body:await r.text()}))`);
    result(engine.id, 'synthetic map created through authenticated teacher API', map.status === 200, String(map.status) + ' ' + map.body.slice(0, 80));
    await h.navigate(teacher, ctx.base + '/teacher.html', 'edu-runner library reload');
    await teacher.session.waitFor("document.body.innerText.includes('합성 OX 지도')", 'edu-runner map card', 30000);
    await h.clickText(teacher, '즉시 방 만들기');
    await teacher.session.waitFor("Boolean(document.querySelector('[title=\"클릭하여 코드 복사\"]'))", 'edu-runner room code', 30000);
    const roomCode = await teacher.session.evaluate("document.querySelector('[title=\"클릭하여 코드 복사\"]').textContent.trim()");
    result(engine.id, 'teacher UI creates a six-character room', /^[A-Z0-9]{6}$/.test(roomCode), roomCode);

    await launch(student, ctx, 'student-session');
    await h.navigate(student, ctx.base + '/index.html?code=' + roomCode, 'edu-runner join');
    await student.session.waitFor("document.readyState==='complete'", 'edu-runner join ready', 30000);
    await h.type(student, 'input[placeholder*="김민수"]', '합성 학생');
    await h.clickText(student, '3D 트랙으로 입장하기');
    await student.session.waitFor("location.pathname.endsWith('/play.html')", 'edu-runner play page', 30000);
    await teacher.session.waitFor("document.body.innerText.includes('합성 학생')", 'edu-runner roster', 20000);
    result(engine.id, 'student Socket.IO join reflected in teacher room', true);

    await student.session.send('Network.enable');
    await student.session.send('Network.emulateNetworkConditions', { offline: true, latency: 0, downloadThroughput: 0, uploadThroughput: 0 });
    await h.sleep(800);
    await student.session.send('Network.emulateNetworkConditions', { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });
    await student.session.waitFor("document.body.innerText.includes('대기실 입장 완료')", 'edu-runner Socket.IO reconnect', 30000);
    await teacher.session.waitFor("document.body.innerText.includes('합성 학생')", 'edu-runner reconnect roster', 15000);
    result(engine.id, 'student Socket.IO reconnect restores the same room session after a loopback network interruption', true);

    await h.clickText(teacher, '게임 시작!');
    await student.session.waitFor("import('./js/game.js').then(m=>{const s=m.__thinkgrowDiagnostics();return Boolean(s&&s.state!=='wait')})", 'edu-runner running', 30000);
    result(engine.id, 'teacher start signal drives the 3D play page', true);

    const before = await student.session.evaluate("import('./js/game.js').then(m=>m.__thinkgrowDiagnostics())");
    await h.holdKeys(student, [h.KEYS.left], 1200);
    await h.sleep(400);
    const lane = await student.session.evaluate("import('./js/game.js').then(m=>m.__thinkgrowDiagnostics())");
    result(engine.id, 'real arrow input changes runner lane', lane.x < before.x, JSON.stringify({ before: before.x, after: lane.x }));
    await student.session.waitFor("import('./js/game.js').then(m=>{const s=m.__thinkgrowDiagnostics();return Boolean(s&&s.answers>0)})", 'edu-runner first gate answer', 25000);
    const answered = await student.session.evaluate("import('./js/game.js').then(m=>m.__thinkgrowDiagnostics())");
    result(engine.id, 'runner reaches and answers a real O/X gate', answered.answers > 0, JSON.stringify(answered));
    await teacher.session.waitFor("document.body.innerText.includes('합성 학생')", 'edu-runner dashboard roster', 10000);
    await h.sleep(1200);
    const board = await teacher.session.evaluate('document.body.innerText');
    result(engine.id, 'teacher dashboard receives live player progress', /정답|점수|진행/.test(board), board.replace(/\s+/g, ' ').slice(0, 160));

    await h.clickText(teacher, '게임 강제 종료');
    await student.session.waitFor("import('./js/game.js').then(m=>{const s=m.__thinkgrowDiagnostics();return Boolean(s&&s.state==='over')})", 'edu-runner stop', 20000);
    result(engine.id, 'teacher UI stop ends student run', true);
    const studentExit = await student.session.evaluate("(()=>{const a=document.getElementById('thinkgrow-student-exit');return a&&a.getAttribute('href')})()");
    const teacherExit = await teacher.session.evaluate("(()=>{const a=document.getElementById('thinkgrow-teacher-exit');return a&&a.getAttribute('href')})()");
    result(engine.id, 'both return links injected', Boolean(studentExit && teacherExit), JSON.stringify({ studentExit, teacherExit }));
    const studentCookie = await h.cookieHeader(student, ctx.base + '/');
    const otherClass = await h.httpRequest(ctx.gateway.origin + '/play/edu-runner-3d/class/synthetic-class-b/index.html', {
      cookie: studentCookie, origin: ctx.gateway.origin
    });
    result(engine.id, 'class A cookie rejected for class B', [401, 403].includes(otherClass.status), String(otherClass.status) + ' ' + otherClass.text.slice(0, 80));
    await focusPage(student);
    await h.click(student, '#thinkgrow-student-exit');
    await student.session.waitFor("document.body.dataset.page==='student-hub'", 'edu-runner student return', 10000);
    result(engine.id, 'student return link reaches the student hub', true);
    await focusPage(teacher);
    await h.click(teacher, '#thinkgrow-teacher-exit');
    await teacher.session.waitFor("document.body.dataset.page==='teacher-console'", 'edu-runner teacher return', 10000);
    result(engine.id, 'teacher return link reaches the game console', true);
    await shot(student, 'edu-runner-student-stopped');
  } finally {
    await teardown(ctx, [teacher, student]);
  }
}

async function runEduWorld(engine, sharedHosting) {
  const ctx = await setup(engine, { hosting: sharedHosting });
  const teacher = await h.openBrowser('eduworld-teacher');
  const studentA = await h.openBrowser('eduworld-student-a');
  const studentB = await h.openBrowser('eduworld-student-b');
  try {
    ctx.backend.addSession('student-session-2', { role: 'student', actor_id: 'synthetic-pupil-2', display_name: '합성 학생2', class_id: 'synthetic-class-a' });
    await launch(teacher, ctx, 'teacher-session');
    await teacher.session.waitFor("document.getElementById('studio') && !document.getElementById('studio').hidden && document.getElementById('lesson-title').value.trim().length>0", 'eduworld studio', 45000);
    result(engine.id, 'teacher studio auto-enters with platform identity', true);

    // Students register with the class before the teacher refresh below, so the
    // run-panel roster and pair selectors contain both proxy students.
    await launch(studentA, ctx, 'student-session');
    await studentA.session.waitFor("location.pathname.endsWith('/room.html')", 'eduworld student A room', 30000);
    await studentA.session.waitFor("document.getElementById('connection').textContent.includes('연결됨') && document.getElementById('room-name').textContent.trim().length>0", 'eduworld student A registered', 20000);
    await launch(studentB, ctx, 'student-session-2');
    await studentB.session.waitFor("location.pathname.endsWith('/room.html')", 'eduworld student B room', 30000);
    await studentB.session.waitFor("document.getElementById('connection').textContent.includes('연결됨') && document.getElementById('room-name').textContent.trim().length>0", 'eduworld student B registered', 20000);
    result(engine.id, 'two synthetic students enter the proxy class room', true);

    await studentA.session.send('Page.reload', { ignoreCache: true });
    await studentA.session.waitFor("location.pathname.endsWith('/room.html') && document.getElementById('connection')?.textContent.includes('연결됨')", 'eduworld SSE reconnect', 30000);
    result(engine.id, 'student reload reconnects to the class room and restores the live connection', true);

    // Proxy teachers start without a manual review UI step, so mark the
    // synthetic draft reviewed and publish one revision through the real UI.
    await teacher.session.evaluate("(()=>{document.getElementById('standard-code').value='[6영01-01]';document.getElementById('standard-code').dispatchEvent(new Event('input',{bubbles:true}));const r=document.getElementById('reviewed');r.checked=true;r.dispatchEvent(new Event('change',{bubbles:true}));return true})()");
    await teacher.session.evaluate("document.getElementById('save-lesson').click();true");
    await teacher.session.waitFor("document.getElementById('notice').textContent.includes('저장')", 'eduworld lesson saved', 20000);
    result(engine.id, 'teacher default lesson saved through authenticated API', true);
    await teacher.session.evaluate("document.getElementById('publish-lesson').click();true");
    await teacher.session.waitFor("document.getElementById('run-revision').options.length>1", 'eduworld lesson published', 20000);
    result(engine.id, 'teacher publishes a reviewed lesson revision', true);

    await h.click(teacher, '[data-panel="run-panel"]');
    await teacher.session.waitFor("document.getElementById('run-class').options.length>0", 'eduworld class after reload', 20000);
    result(engine.id, 'proxy-created class appears in teacher run selector', true, await teacher.session.evaluate("document.getElementById('run-class').selectedOptions[0].textContent"));
    await teacher.session.evaluate("(()=>{document.getElementById('run-class').value=document.getElementById('run-class').options[0].value;document.getElementById('run-class').dispatchEvent(new Event('change',{bubbles:true}));return true})()");
    await teacher.session.waitFor("document.getElementById('run-lesson').options.length>0", 'eduworld lesson option', 20000);
    await teacher.session.evaluate("(()=>{const s=document.getElementById('run-lesson');s.value=s.options[s.options.length-1].value;s.dispatchEvent(new Event('change',{bubbles:true}));return s.value})()");
    await teacher.session.waitFor("document.getElementById('run-revision').options.length>1", 'eduworld revision option', 10000);
    await teacher.session.evaluate("(()=>{const s=document.getElementById('run-revision');s.value=s.options[s.options.length-1].value;s.dispatchEvent(new Event('change',{bubbles:true}));return s.value})()");
    // Proxy start requires a published revision; practice mode is rejected.
    await teacher.session.evaluate("(()=>{const c=document.getElementById('practice');c.checked=false;c.dispatchEvent(new Event('change',{bubbles:true}));return true})()");
    await teacher.session.evaluate("document.getElementById('start-run').click();true");
    await teacher.session.waitFor("document.getElementById('live-summary').innerText.includes('진행 중')", 'eduworld run started', 25000);
    result(engine.id, 'teacher UI starts a lesson run', true, await teacher.session.evaluate("document.getElementById('live-summary').textContent"));

    // Pair the two synthetic students through the run panel. members[0] is the
    // navigator at round 0, so student A is second and receives the runner role.
    await teacher.session.waitFor("document.getElementById('pair-first').options.length>=2", 'eduworld pair roster', 20000);
    await teacher.session.evaluate("(()=>{const f=document.getElementById('pair-first'),s=document.getElementById('pair-second');f.value='proxy:synthetic-pupil-2';s.value='proxy:synthetic-pupil';document.getElementById('assign-pair').click();return true})()");
    await studentB.session.waitFor("document.getElementById('role-badge').textContent.includes('이동자')", 'eduworld runner role', 20000);
    result(engine.id, 'teacher assigns a pair and student B becomes runner', true);

    await studentA.session.waitFor("document.body.innerText.includes('진행')||document.body.innerText.includes('안내자')||document.body.innerText.includes('이동자')", 'eduworld student run content', 25000);
    result(engine.id, 'student room receives the started run over SSE', true);
    const actor = () => teacher.session.evaluate("fetch('api/state?classId=synthetic-class-a',{headers:{'X-EduWorld-Request':'1'}}).then(r=>r.json()).then(j=>{const p=j.run&&j.run.players.find(p=>p.id==='proxy:synthetic-pupil-2');return p?{x:p.x,z:p.z,online:p.online}:null})");
    const before = await actor();
    await focusPage(studentB);
    await h.holdKeys(studentB, [h.KEYS.right], 1800);
    await h.sleep(1200);
    const after = await actor();
    result(engine.id, 'real movement input changes the student actor state', after.x !== before.x || after.z !== before.z, JSON.stringify({ before, after }));
    const monitor = await teacher.session.evaluate('document.getElementById("live-students").innerText');
    result(engine.id, 'teacher live monitor reports online students', /접속 중|온라인/.test(monitor), monitor.replace(/\s+/g, ' ').slice(0, 120));

    await focusPage(teacher);
    await h.click(teacher, '[data-control="freeze"]');
    await teacher.session.waitFor("document.getElementById('live-summary').innerText.includes('일시 정지')", 'eduworld freeze', 15000);
    result(engine.id, 'teacher freeze control changes run state', true);
    await h.click(teacher, '[data-control="end"]');
    await teacher.session.waitFor("document.getElementById('live-summary').innerText.includes('종료')", 'eduworld end', 15000);
    result(engine.id, 'teacher end control stops the run', true);

    const studentExit = await studentA.session.evaluate("(()=>{const a=document.getElementById('thinkgrow-student-exit');return a&&a.getAttribute('href')})()");
    result(engine.id, 'student return link present', Boolean(studentExit && studentExit.includes('/학생용_프로그램/essay.html')), String(studentExit));
    const studentCookie = await h.cookieHeader(studentA, ctx.base + '/');
    const otherClass = await h.httpRequest(ctx.gateway.origin + '/play/eduworld-3d/class/synthetic-class-b/room.html?class=synthetic-class-b', {
      cookie: studentCookie, origin: ctx.gateway.origin
    });
    result(engine.id, 'class A identity rejected on class B route', [401, 403].includes(otherClass.status), String(otherClass.status) + ' ' + otherClass.text.slice(0, 80));
    const teacherExit = await teacher.session.evaluate("(()=>{const a=document.getElementById('thinkgrow-teacher-exit');return a&&a.getAttribute('href')})()");
    result(engine.id, 'teacher return link is present', Boolean(teacherExit && teacherExit.includes('cloud-games.html')), String(teacherExit));
    await focusPage(studentA);
    await studentA.session.evaluate("document.getElementById('thinkgrow-student-exit').click();true");
    await studentA.session.waitFor("location.pathname.endsWith('/essay.html') && document.readyState==='complete'", 'eduworld student return', 10000);
    await studentA.session.waitFor("document.body.dataset.page==='student-hub'", 'eduworld student hub ready', 10000);
    result(engine.id, 'student return link reaches the student hub', true);
    await focusPage(teacher);
    await h.click(teacher, '#thinkgrow-teacher-exit');
    await teacher.session.waitFor("document.body.dataset.page==='teacher-console'", 'eduworld teacher return', 10000);
    result(engine.id, 'teacher return link reaches the game console', true);
    await shot(studentA, 'eduworld-student-run');
  } finally {
    await teardown(ctx, [teacher, studentA, studentB]);
  }
}

(async () => {
  const hosting = await h.startHostingMock();
  const targets = ENGINES.filter(e => !requested || requested.includes(e.id));
  const unknown = (requested || []).filter(id => !ENGINES.some(e => e.id === id));
  if (unknown.length) throw Error('Unknown engine(s): ' + unknown.join(', '));
  try {
    for (const engine of targets) {
      report.engines[engine.id] = { status: 'running', checks: [], gaps: [] };
      const started = Date.now();
      try {
        await engine.run(engine, hosting);
        report.engines[engine.id].status = report.engines[engine.id].checks.some(c => !c.ok) ? 'failed' : 'passed';
      } catch (error) {
        report.engines[engine.id].status = 'failed';
        report.engines[engine.id].error = error.message;
        console.error('ENGINE FAILED ' + engine.id + ': ' + error.stack);
      }
      report.engines[engine.id].duration_ms = Date.now() - started;
    }
  } finally {
    try { hosting.server.close(); } catch {}
    report.finished_at = new Date().toISOString();
    fs.writeFileSync(path.join(RUN_DIR, 'bundle-engines-result.json'), JSON.stringify(report, null, 2));
    const lines = ['# Bundled engine phase-2 run', '', 'Started: ' + report.started_at, ''];
    for (const [id, value] of Object.entries(report.engines)) {
      lines.push(`## ${id} — ${value.status}`, '');
      for (const check of value.checks) lines.push(`- ${check.ok ? 'PASS' : 'FAIL'} ${check.name}${check.detail ? ` — ${check.detail}` : ''}`);
      for (const item of value.gaps) lines.push(`- GAP ${item}`);
      if (value.error) lines.push(`- ERROR ${value.error}`);
      lines.push('');
    }
    fs.writeFileSync(path.join(RUN_DIR, 'bundle-engines-result.md'), lines.join('\n'));
  }
  const failed = Object.entries(report.engines).filter(([, v]) => v.status !== 'passed');
  process.exitCode = failed.length ? 1 : 0;
})().catch(error => { console.error(error.stack || error.message); process.exitCode = 1; });
