'use strict';
// Live loopback E2E: real cloud API on demo Firebase emulators + prepared Hosting
// artifact + headless Chrome. Teacher starts a static game room, a synthetic
// student logs in, joins by room code, the student shell loads the game, the
// teacher stops the room, and the console report shows the participation record.
//
// GAME-T5: the six built-in games have no Hosting copy any more; they run as platform
// products (gamePlatform/builtinProducts + tg-* products must be published first, see
// docs/game-modules/runbooks/builtin-products.md). The old copy gameplay (pointer/keyboard
// play of /play/** pages and the cookie mini-game SDK) is gone, so this run checks the shell
// path (/game-play.html -> product content under /api/games/<id>/content/g/...) instead.
// Not run in this change: it needs the published products.
//
// Only demo-think-grow emulators and synthetic accounts are used. No production
// project, real student data, deployment, or external network call is made.
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const { spawn, spawnSync } = require('node:child_process');
const crypto = require('node:crypto');

const ROOT = path.resolve(__dirname, '..');
const HOSTING = path.resolve(process.env.THINKGROW_HOSTING_ROOT || path.join(ROOT, 'dist/game-execution-20261029/hosting'));
const CHROME = process.env.THINKGROW_CHROME || 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const PYTHON = process.env.THINKGROW_PYTHON || 'python';
const checks = [];
const record = label => { checks.push(label); console.log('PASS ' + label); };
const fail = message => { throw new Error(message); };
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

// The demo emulators normally listen on the default Firebase ports, but a
// reviewer machine may have to move them. Accept host:port (an http(s)://
// prefix is tolerated) so the live suite fails with an actionable message
// instead of a hard-coded port assumption.
function emulatorHost(value, fallback) {
  return String(value || fallback).trim().replace(/^https?:\/\//i, '').replace(/\/+$/, '');
}
const AUTH_EMULATOR = emulatorHost(process.env.THINKGROW_AUTH_EMULATOR, '127.0.0.1:9099');
const FIRESTORE_EMULATOR = emulatorHost(process.env.THINKGROW_FIRESTORE_EMULATOR, '127.0.0.1:8085');
const STORAGE_EMULATOR = emulatorHost(process.env.THINKGROW_STORAGE_EMULATOR, '127.0.0.1:9199');

const typeOf = name => /\.css$/i.test(name) ? 'text/css' : /\.js$/i.test(name) ? 'text/javascript'
  : /\.html?$/i.test(name) ? 'text/html' : /\.svg$/i.test(name) ? 'image/svg+xml'
  : /\.png$/i.test(name) ? 'image/png' : /\.json$/i.test(name) ? 'application/json'
  : /\.(woff2?|ttf)$/i.test(name) ? 'font/woff2' : /\.(glb|gltf)$/i.test(name) ? 'model/gltf-binary'
  : 'application/octet-stream';

function startApi(origin) {
  const env = {
    ...process.env,
    THINKGROW_ENV: 'emulator',
    THINKGROW_PUBLIC_ORIGIN: origin,
    GCLOUD_PROJECT: 'demo-think-grow',
    FIREBASE_AUTH_EMULATOR_HOST: AUTH_EMULATOR,
    FIRESTORE_EMULATOR_HOST: FIRESTORE_EMULATOR,
    FIREBASE_STORAGE_EMULATOR_HOST: STORAGE_EMULATOR,
    STORAGE_EMULATOR_HOST: 'http://' + STORAGE_EMULATOR,
    PYTHONUTF8: '1',
    PYTHONDONTWRITEBYTECODE: '1'
  };
  delete env.THINKGROW_ENGINE_ORIGIN;
  delete env.THINKGROW_ENGINE_BRIDGE_SECRET;
  delete env.THINKGROW_SERVER_GAMES_ENABLED;
  const child = spawn(PYTHON, ['-B', 'tests/local_demo_api_server.py'], { cwd: ROOT, env, stdio: ['ignore', 'pipe', 'pipe'] });
  let stderr = '';
  child.stderr.on('data', chunk => { stderr += chunk.toString(); });
  return new Promise((resolve, reject) => {
    let buffer = '';
    const timer = setTimeout(() => {
      try { child.kill(); } catch {}
      reject(Error('API server did not announce a port: ' + stderr.slice(0, 800)));
    }, 30000);
    child.stdout.on('data', chunk => {
      buffer += chunk.toString();
      const match = buffer.match(/READY (\d+)/);
      if (match) {
        clearTimeout(timer);
        resolve({ child, port: Number(match[1]) });
      }
    });
    child.once('exit', code => { clearTimeout(timer); reject(Error('API server exited ' + code + ': ' + stderr.slice(0, 800))); });
  });
}

function startHosting(setApiPort) {
  return new Promise(resolve => {
    const proxy = (req, res) => {
      const apiPort = setApiPort();
      if (!apiPort) { res.writeHead(503, { 'Content-Type': 'application/json' }); res.end('{"error":"starting"}'); return; }
      const headers = { ...req.headers, host: '127.0.0.1:' + apiPort };
      const upstream = http.request({ host: '127.0.0.1', port: apiPort, path: req.url, method: req.method, headers }, response => {
        const out = { ...response.headers };
        delete out['transfer-encoding'];
        delete out.connection;
        res.writeHead(response.statusCode, out);
        response.pipe(res);
      });
      upstream.on('error', () => { res.writeHead(502, { 'Content-Type': 'application/json' }); res.end('{"error":"api unavailable"}'); });
      req.pipe(upstream);
    };
    const server = http.createServer((req, res) => {
      if (req.url.startsWith('/api/')) return proxy(req, res);
      let pathname;
      try { pathname = decodeURIComponent(new URL(req.url, 'http://127.0.0.1').pathname); }
      catch { res.writeHead(400); res.end('bad request'); return; }
      if (pathname.endsWith('/')) pathname += 'index.html';
      const target = path.resolve(HOSTING, '.' + pathname);
      if (!target.startsWith(HOSTING + path.sep) || !fs.existsSync(target) || !fs.statSync(target).isFile()) {
        res.writeHead(404, { 'Content-Type': 'text/plain' }); res.end('not found'); return;
      }
      const headers = { 'Content-Type': typeOf(target) + '; charset=utf-8', 'Cache-Control': 'no-cache' };
      res.writeHead(200, headers);
      fs.createReadStream(target).pipe(res);
    });
    server.listen(0, '127.0.0.1', () => resolve({ server, port: server.address().port }));
  });
}

function cookieValue(headers) {
  const raw = headers.getSetCookie ? headers.getSetCookie().join(';') : headers.get('set-cookie') || '';
  const match = raw.match(/__session=([^;]+)/);
  return match ? match[1] : '';
}

async function api(base, pathname, { method = 'GET', body, cookie } = {}) {
  const headers = { Origin: base };
  if (cookie) headers.Cookie = '__session=' + cookie;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const response = await fetch(base + pathname, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  let data = null;
  try { data = await response.json(); } catch {}
  return { status: response.status, data, headers: response.headers };
}

function chromeLaunch() {
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'thinkgrow-live-cdp-'));
  const child = spawn(CHROME, ['--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
    '--disable-extensions', '--remote-debugging-port=0', '--user-data-dir=' + profile, 'about:blank'],
  { stdio: 'ignore', windowsHide: true });
  const active = path.join(profile, 'DevToolsActivePort');
  return new Promise((resolve, reject) => {
    const started = Date.now();
    const timer = setInterval(() => {
      try {
        if (fs.existsSync(active)) {
          clearInterval(timer);
          const port = Number(fs.readFileSync(active, 'utf8').split(/\r?\n/)[0]);
          resolve({ child, profile, port });
        }
      } catch {}
      if (Date.now() - started > 15000) {
        clearInterval(timer);
        try { child.kill(); } catch {}
        try { fs.rmSync(profile, { recursive: true, force: true }); } catch {}
        reject(Error('Chrome did not expose a debugging port'));
      }
    }, 100);
  });
}

// Windows Chrome/Node spawn child renderer/helper processes. Killing only the
// root PID leaves them behind, so tear down the whole tree. Non-Windows keeps a
// plain SIGTERM fallback for reviewers.
function killProcessTree(child) {
  if (!child || !child.pid) return;
  if (process.platform === 'win32') {
    // Even when the root has exited, browser/helper children can still hold the
    // profile directory. /T targets the recorded tree; a missing PID is a no-op.
    try { spawnSync('taskkill', ['/PID', String(child.pid), '/T', '/F'], { stdio: 'ignore', windowsHide: true }); } catch {}
    return;
  }
  try { child.kill('SIGTERM'); } catch {}
}

function cdp(wsUrl) {
  const socket = new WebSocket(wsUrl);
  let nextId = 0;
  const pending = new Map();
  socket.onmessage = event => {
    let message; try { message = JSON.parse(event.data); } catch { return; }
    if (message.id && pending.has(message.id)) {
      const { resolve, reject } = pending.get(message.id); pending.delete(message.id);
      if (message.error) reject(Error(message.error.message)); else resolve(message.result);
    }
  };
  const opened = new Promise((resolve, reject) => { socket.onopen = resolve; socket.onerror = () => reject(Error('CDP socket failed')); });
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++nextId; pending.set(id, { resolve, reject }); socket.send(JSON.stringify({ id, method, params }));
  });
  const evaluate = async expression => {
    const result = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
    if (result.exceptionDetails) throw Error(result.exceptionDetails.text || 'Evaluation failed');
    return result.result.value;
  };
  const waitFor = async (expression, label, timeout = 20000) => {
    const started = Date.now();
    while (Date.now() - started < timeout) {
      try { if (await evaluate(expression)) return; } catch {}
      await new Promise(r => setTimeout(r, 150));
    }
    fail('timeout waiting for ' + label);
  };
  return { opened, send, evaluate, waitFor, close: () => socket.close() };
}

async function selectValue(session, selector, value) {
  return session.evaluate(`(()=>{const el=document.querySelector(${JSON.stringify(selector)});if(!el)return false;el.value=${JSON.stringify(value)};el.dispatchEvent(new Event('change',{bubbles:true}));return true;})()`);
}

// Teacher starts a content-game room from the real teacher page and returns the
// 4-digit room code. No API shortcut is used for the start action.
// question-quiz is one game; `mode` ('quiz' | 'class_goal') is picked on the teacher page.
async function startContentRoom(session, origin, classId, setId, mode, goalTarget) {
  const gameId = 'question-quiz ' + mode;
  await session.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  await session.send('Page.navigate', { url: origin + '/game-content-teacher.html?class_id=' + encodeURIComponent(classId) });
  await session.waitFor("document.readyState==='complete' && !document.getElementById('workspace').hidden", gameId + ' content teacher workspace', 30000);
  await session.waitFor("!!document.querySelector('#set-select option[value=" + JSON.stringify(setId) + "]')", gameId + ' content set option', 30000);
  if (!await selectValue(session, '#mode', mode)) fail(gameId + ': mode select not found');
  if (!await selectValue(session, '#set-select', setId)) fail(gameId + ': content set select not found');
  if (mode === 'class_goal') await selectValue(session, '#goal-target', String(goalTarget));
  await sleep(300);
  await session.evaluate("document.getElementById('start').click()");
  await session.waitFor("!document.getElementById('room').hidden", gameId + ' content room shown', 20000);
  const roomCode = await session.evaluate("(document.getElementById('room-code').textContent.match(/(\\d{4})/)||[])[1]");
  if (!/^\d{4}$/.test(roomCode || '')) fail(gameId + ': content room code missing: ' + roomCode);
  return roomCode;
}

// Stops the running content room with the teacher page's real stop button and
// waits for the page's own Korean confirmation and hidden stop control.
async function stopContentFromTeacherUi(session, origin, classId, gameId) {
  await session.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  await session.send('Page.navigate', { url: origin + '/game-content-teacher.html?class_id=' + encodeURIComponent(classId) });
  await session.waitFor("document.readyState==='complete' && !document.getElementById('workspace').hidden", gameId + ' stop teacher workspace', 30000);
  // The class has one question-quiz room whatever its mode, so no mode needs selecting to stop it.
  await session.waitFor("!document.getElementById('room').hidden && !document.getElementById('stop').hidden",
  gameId + ' stop control visible', 20000);
  const clicked = await session.evaluate("(()=>{const button=document.getElementById('stop');"
    + "if(button.hidden||button.disabled)return 'not-ready';button.click();return 'clicked';})()");
  if (clicked !== 'clicked') fail(gameId + ': teacher stop ' + clicked);
  await session.waitFor("document.getElementById('stop').hidden"
    + " && document.getElementById('notice').textContent.includes('게임 방을 종료했습니다. 검증된 학습 기록은 보존됩니다.')",
  gameId + ' teacher stop confirmation', 20000);
}

// ---------------------------------------------------------------------------
// Content games: question-quiz and class-goal with all six autograded types.
// Every check below goes through the real Hosting pages and the real API backed
// by the demo emulators. Only synthetic accounts, classes, and problems exist.

const CONTENT_KEY_FIELDS = ['correct_answer', 'canonical_answer', 'correct_option_id',
  'acceptable_answers', 'explanation', 'ordered_ids', 'pairs'];

function expectApiError(res, status, code, label) {
  if (res.status !== status || (res.data || {}).code !== code) {
    fail(label + ': expected ' + status + ' ' + code + ', got ' + res.status + ' ' + JSON.stringify(res.data));
  }
}

function assertNoAnswerKeys(value, label) {
  const text = JSON.stringify(value);
  for (const field of CONTENT_KEY_FIELDS) {
    if (text.includes('"' + field + '"')) fail(label + ': projection leaked ' + field);
  }
}

async function contentRun(origin, gameId, classId, cookie) {
  const res = await api(origin, '/api/games/content-run?game_id=' + encodeURIComponent(gameId)
    + '&class_id=' + encodeURIComponent(classId), { cookie });
  if (res.status !== 200) fail('content run ' + res.status + ' ' + JSON.stringify(res.data));
  return res.data;
}

async function contentAnswer(origin, cookie, gameId, classId, problemId, answer, requestId) {
  return api(origin, '/api/games/content-answer', {
    method: 'POST', cookie,
    body: { game_id: gameId, class_id: classId, problem_id: problemId, request_id: requestId, answer }
  });
}

async function contentSession(origin, cookie, gameId, classId) {
  const res = await api(origin, '/api/games/content-session?game_id=' + encodeURIComponent(gameId)
    + '&class_id=' + encodeURIComponent(classId), { cookie });
  if (res.status !== 200) fail('content session ' + res.status + ' ' + JSON.stringify(res.data));
  return res.data.session;
}

async function joinContentRoom(session, origin, gameId, classId, roomCode) {
  await session.send('Emulation.setDeviceMetricsOverride', { width: 820, height: 1180, deviceScaleFactor: 1, mobile: true });
  await session.send('Page.navigate', {
    url: origin + '/game-entry.html?game=' + encodeURIComponent(gameId)
      + '&class_id=' + encodeURIComponent(classId) + '&room_code=' + roomCode
  });
  await session.waitFor("!document.getElementById('join')?.hidden", gameId + ' student join form');
  await session.evaluate("document.querySelector('#join button').click()");
  await session.waitFor("location.pathname==='/game-content-student.html'", gameId + ' content student redirect');
  await session.waitFor("document.readyState==='complete' && !document.getElementById('game').hidden"
    + " && document.querySelector('#question-title').textContent.trim().length>0", gameId + ' first content question', 30000);
  return session.evaluate("document.getElementById('question-title').textContent.trim()");
}

// Verifies a student return landed on the student hub with the same student
// session and without exposing a teacher route.
async function verifyStudentHub(session, label) {
  await session.waitFor("document.readyState==='complete'"
    + " && decodeURIComponent(location.pathname)==='/학생용_프로그램/essay.html'", label + ' student hub route', 30000);
  await session.waitFor("(()=>{const workspace=document.getElementById('workspace'),auth=document.getElementById('auth');"
    + "return document.body.dataset.role==='student' && !!workspace && (!workspace.hidden || (!!auth && auth.hidden));})()",
  label + ' student workspace', 30000);
  const role = await session.evaluate("fetch('/api/essay/session',{cache:'no-store'}).then(r=>r.json()).then(v=>v.role)");
  if (role !== 'student') fail(label + ' session role after return: ' + role);
  const teacherLinks = await session.evaluate("[...document.querySelectorAll('a')]"
    + ".filter(a=>/교사용_프로그램|cloud-games/.test(a.getAttribute('href')||'')).length");
  if (teacherLinks) fail(label + ' exposes ' + teacherLinks + ' teacher path(s)');
  const navRole = await session.evaluate("document.getElementById('primary-nav')?.dataset.role || ''");
  if (navRole && navRole !== 'student') fail(label + ' nav role ' + navRole);
}

async function setSelectValue(session, selector, value) {
  const result = await session.evaluate(`(()=>{const el=document.querySelector(${JSON.stringify(selector)});
    if(!el)return 'missing';el.value=${JSON.stringify(value)};
    el.dispatchEvent(new Event('change',{bubbles:true}));return 'ok';})()`);
  if (result !== 'ok') fail('content answer control ' + result);
}

async function chooseOptionByText(session, selector, text) {
  const result = await session.evaluate(`(()=>{const el=document.querySelector(${JSON.stringify(selector)});
    if(!el)return 'missing';const option=[...el.options].find(o=>o.textContent.trim()===${JSON.stringify(text)});
    if(!option)return 'no-option';el.value=option.value;
    el.dispatchEvent(new Event('change',{bubbles:true}));return 'ok';})()`);
  if (result !== 'ok') fail('content option ' + result + ' for ' + text);
}

// Input.insertText drives the same text insertion path as a real keyboard,
// including Korean and special characters, instead of assigning .value only.
async function typeContentText(session, values) {
  const count = await session.evaluate("document.querySelectorAll('#answer input').length");
  if (count !== values.length) fail('content text inputs: expected ' + values.length + ', got ' + count);
  for (let index = 0; index < values.length; index += 1) {
    await session.evaluate(`(()=>{const input=document.querySelectorAll('#answer input')[${index}];
      input.value='';input.focus();return true;})()`);
    await session.send('Input.insertText', { text: values[index] });
  }
}

async function applyContentAnswer(session, spec, kind) {
  if (spec.type === 'true_false') {
    const value = kind === 'correct' ? String(spec.config.correct_answer)
      : kind === 'wrong' ? String(!spec.config.correct_answer) : '';
    await setSelectValue(session, '#answer select', value);
    return;
  }
  if (spec.type === 'multiple_choice') {
    if (kind === 'empty') { await setSelectValue(session, '#answer select', ''); return; }
    await chooseOptionByText(session, '#answer select', kind === 'correct' ? spec.correctOption : spec.wrongOption);
    return;
  }
  if (spec.type === 'matching') {
    const mapping = kind === 'correct' ? spec.pairs : kind === 'wrong' ? spec.wrongPairs : [];
    const result = await session.evaluate(`(()=>{
      const mapping=${JSON.stringify(mapping)};
      const labels=[...document.querySelectorAll('#answer label')];
      if(!labels.length)return 'no-controls';
      for(const label of labels){
        const select=label.querySelector('select');if(!select)return 'no-select';
        select.value='';
        const text=(label.textContent||'').trim();
        const pair=mapping.find(item=>text.startsWith(item[0]));
        if(pair){const option=[...select.options].find(o=>o.textContent.trim()===pair[1]);if(!option)return 'no-option';select.value=option.value;}
        select.dispatchEvent(new Event('change',{bubbles:true}));
      }
      return 'ok';})()`);
    if (result !== 'ok') fail('content matching ' + result);
    return;
  }
  if (spec.type === 'ordering') {
    const desired = kind === 'correct' ? spec.order
      : kind === 'wrong2' ? [spec.order[1], spec.order[2], spec.order[0]]
      : [...spec.order].reverse();
    for (let target = 0; target < desired.length; target += 1) {
      const result = await session.evaluate(`(()=>{
        const desired=${JSON.stringify(desired)};
        const list=document.querySelector('#answer ol');if(!list)return 'no-list';
        const rows=()=>[...list.querySelectorAll('li')];
        const labelOf=row=>((row.firstChild&&row.firstChild.textContent)||'').trim();
        let index=rows().findIndex(row=>labelOf(row)===desired[${target}]);
        if(index<0)return 'missing:'+desired[${target}];
        for(let guard=0;index>${target};guard+=1){
          if(guard>20)return 'loop';
          const row=rows()[index];
          const button=[...row.querySelectorAll('button')].find(b=>b.textContent==='위로');
          if(!button||button.disabled)return 'no-up';
          button.click();index-=1;
        }
        return 'ok';})()`);
      if (result !== 'ok') fail('content ordering ' + result);
    }
    return;
  }
  if (spec.type === 'short_answer') {
    if (kind === 'correct') { await typeContentText(session, [spec.canonical]); return; }
    const result = await session.evaluate(`(()=>{const input=document.querySelector('#answer input');
      if(!input)return 'missing';input.value=${JSON.stringify(kind === 'wrong' ? spec.wrong : '')};
      input.dispatchEvent(new Event('input',{bubbles:true}));return 'ok';})()`);
    if (result !== 'ok') fail('content short answer ' + result);
    return;
  }
  if (spec.type === 'fill_in_blank') {
    if (kind === 'correct') { await typeContentText(session, spec.blanks); return; }
    const values = kind === 'wrong' ? spec.wrongBlanks : spec.blanks.map(() => '');
    const result = await session.evaluate(`(()=>{const values=${JSON.stringify(values)};
      const inputs=[...document.querySelectorAll('#answer input')];
      if(inputs.length!==values.length)return 'count:'+inputs.length;
      inputs.forEach((input,index)=>{input.value=values[index];input.dispatchEvent(new Event('input',{bubbles:true}));});
      return 'ok';})()`);
    if (result !== 'ok') fail('content fill-in-blank ' + result);
    return;
  }
  fail('content: unsupported type ' + spec.type);
}

async function submitContentUi(session) {
  const result = await session.evaluate("(()=>{const button=document.getElementById('submit');"
    + "if(!button)return 'missing';if(button.disabled)return 'disabled';button.click();return 'clicked';})()");
  if (result !== 'clicked') fail('content submit ' + result);
}

async function waitForContentFeedback(session, correct, label) {
  const fragment = correct ? '정답입니다.' : '다시 생각해 보세요';
  await session.waitFor("!document.getElementById('submit').disabled"
    + " && document.getElementById('notice').textContent.includes(" + JSON.stringify(fragment) + ")", label, 25000);
}

async function waitForContentQuestion(session, title, label) {
  await session.waitFor("(()=>{const finished=!document.getElementById('finished').hidden;"
    + "const title=document.getElementById('question-title').textContent.trim();"
    + "return finished||title===" + JSON.stringify(title) + ";})()", label, 25000);
}

function contentModeAnswers(spec) {
  if (spec.type === 'true_false') return { correct: { selected: spec.config.correct_answer }, wrong: { selected: !spec.config.correct_answer } };
  if (spec.type === 'multiple_choice') return { correct: { selected_option_id: spec.config.correct_option_id }, wrong: { selected_option_id: spec.wrongOptionId } };
  return { correct: null, wrong: null };
}

async function playContentMode(session, ctx, mode) {
  const { origin, classId, secondaryClassId, teacherCookie, studentCookie, secondStudentCookie,
    setId, specs, setSession } = ctx;

  await setSession(teacherCookie, 'teacher');
  const roomCode = await startContentRoom(session, origin, classId, setId, mode.mode, mode.goal);
  record('content ' + mode.id + ': teacher page starts a room for the six-type synthetic set (code ' + roomCode + ')');

  // Student A: wrong, empty/malformed, retry, duplicate-request evidence,
  // refresh, and every type answered correctly through the browser.
  await setSession(studentCookie, 'student');
  const firstTitle = await joinContentRoom(session, origin, mode.id, classId, roomCode);
  if (firstTitle !== specs[0].title) fail(mode.id + ': first question title was ' + firstTitle);

  for (let index = 0; index < specs.length; index += 1) {
    const spec = specs[index];
    let run = await contentRun(origin, mode.id, classId, studentCookie);
    if (!run.question) fail(mode.id + ': run ended before ' + spec.type);
    if (run.question.question_type !== spec.type) fail(mode.id + ': expected ' + spec.type + ', got ' + run.question.question_type);
    if (run.question.id !== spec.problemId) fail(mode.id + ': question id mismatch for ' + spec.type);
    assertNoAnswerKeys(run.question, mode.id + ' ' + spec.type + ' projection');

    const html = await session.evaluate('document.documentElement.outerHTML');
    for (const field of CONTENT_KEY_FIELDS) {
      if (html.includes(field)) fail(mode.id + ' ' + spec.type + ': DOM leaked ' + field);
    }
    for (const canonicalId of spec.canonicalIds) {
      if (JSON.stringify(run.question).includes(canonicalId)) fail(mode.id + ' ' + spec.type + ': projection leaked canonical id ' + canonicalId);
      if (html.includes(canonicalId)) fail(mode.id + ' ' + spec.type + ': DOM leaked canonical id ' + canonicalId);
    }
    const domTitle = await session.evaluate("document.getElementById('question-title').textContent.trim()");
    if (domTitle !== spec.title) fail(mode.id + ' ' + spec.type + ': rendered title ' + domTitle);
    const domBody = await session.evaluate("document.getElementById('question-body').textContent");
    if (spec.bodyCheck && !domBody.includes(spec.bodyCheck)) fail(mode.id + ' ' + spec.type + ': body not rendered');
    if (spec.htmlBodyCheck) {
      if (!domBody.includes(spec.htmlBodyCheck)) fail(mode.id + ' ' + spec.type + ': body text missing');
      if (await session.evaluate("!!document.querySelector('#question-body b')")) {
        fail(mode.id + ' ' + spec.type + ': body HTML was interpreted instead of rendered as text');
      }
    }
    const overflow = await session.evaluate('document.documentElement.scrollWidth - window.innerWidth');
    if (overflow > 2) fail(mode.id + ' ' + spec.type + ' overflows the 820px tablet by ' + overflow + 'px');

    for (const attempt of spec.attempts) {
      const before = await contentRun(origin, mode.id, classId, studentCookie);
      await applyContentAnswer(session, spec, attempt.kind);
      await submitContentUi(session);
      if (attempt.invalid) {
        await session.waitFor("!document.getElementById('submit').disabled"
          + " && document.getElementById('notice').textContent.includes(" + JSON.stringify(attempt.notice) + ")",
        mode.id + ' ' + spec.type + ' rejects the empty answer', 20000);
        const after = await contentRun(origin, mode.id, classId, studentCookie);
        if (after.attempts_used !== before.attempts_used) fail(mode.id + ' ' + spec.type + ': empty answer consumed an attempt');
        if (after.question.id !== before.question.id) fail(mode.id + ' ' + spec.type + ': empty answer advanced the round');
      } else {
        await waitForContentFeedback(session, false, mode.id + ' ' + spec.type + ' ' + attempt.kind + ' is graded wrong');
        const after = await contentRun(origin, mode.id, classId, studentCookie);
        if (after.question.id !== before.question.id) fail(mode.id + ' ' + spec.type + ': wrong answer advanced the round');
        if (after.attempts_used !== before.attempts_used + 1) {
          fail(mode.id + ' ' + spec.type + ': attempts_used ' + after.attempts_used + ' after wrong answer');
        }
        const notice = await session.evaluate("document.getElementById('notice').textContent");
        for (const secret of spec.secrets || []) {
          if (notice.includes(secret)) fail(mode.id + ' ' + spec.type + ': wrong feedback leaked ' + secret);
        }
      }
    }

    const beforeCorrect = await contentRun(origin, mode.id, classId, studentCookie);
    await applyContentAnswer(session, spec, 'correct');
    await submitContentUi(session);
    await waitForContentFeedback(session, true, mode.id + ' ' + spec.type + ' correct answer');
    const afterCorrect = await contentRun(origin, mode.id, classId, studentCookie);
    if (afterCorrect.student_solved !== beforeCorrect.student_solved + 1) {
      fail(mode.id + ' ' + spec.type + ': student_solved ' + afterCorrect.student_solved);
    }
    if (!(afterCorrect.student_score > beforeCorrect.student_score)) {
      fail(mode.id + ' ' + spec.type + ': score did not increase');
    }
    if (spec.type === 'short_answer' || spec.type === 'fill_in_blank') {
      const typed = await session.evaluate("(()=>{const n=document.getElementById('notice').textContent;return n.includes('정답입니다.');})()");
      if (!typed) fail(mode.id + ' ' + spec.type + ': typed Korean/special-character answer was not accepted');
    }

    if (index + 1 < specs.length) {
      await waitForContentQuestion(session, specs[index + 1].title, mode.id + ' advances to ' + specs[index + 1].type);
    } else {
      await session.waitFor("!document.getElementById('finished').hidden", mode.id + ' finish card', 25000);
    }
    record('content ' + mode.id + ': ' + spec.type + ' rendered, survived every retry, accepted the correct answer, and advanced (score '
      + afterCorrect.student_score + ')');

    if (index === 1) {
      await session.send('Page.reload', { ignoreCache: true });
      await session.waitFor("document.readyState==='complete' && !document.getElementById('game').hidden"
        + " && document.getElementById('question-title').textContent.trim()===" + JSON.stringify(specs[2].title),
      mode.id + ' reload resumes at question 3', 30000);
      const resumed = await contentRun(origin, mode.id, classId, studentCookie);
      if (resumed.student_solved !== 2) fail(mode.id + ': reload lost solved count (' + resumed.student_solved + ')');
      if (resumed.student_score !== afterCorrect.student_score) fail(mode.id + ': reload lost the saved score');
      const resumedHtml = await session.evaluate('document.documentElement.outerHTML');
      for (const field of CONTENT_KEY_FIELDS) {
        if (resumedHtml.includes(field)) fail(mode.id + ': reloaded DOM leaked ' + field);
      }
      record('content ' + mode.id + ': refresh after two types keeps the score and resumes at question 3 without answer keys');
    }
  }

  const finalRun = await contentRun(origin, mode.id, classId, studentCookie);
  if (!finalRun.completed || finalRun.question || finalRun.student_solved !== specs.length) {
    fail(mode.id + ': first student did not finish all six types ' + JSON.stringify(finalRun));
  }
  const finish = await session.evaluate("document.getElementById('finish-message').textContent.trim()");
  if (!finish) fail(mode.id + ': finish message missing');
  record('content ' + mode.id + ': first student answered all six types through the UI after retries and sees the finish card');

  // Student B: malformed payload rejection for every type, duplicate request
  // replay/conflict, then the remaining questions through the UI.
  await setSession(secondStudentCookie, 'student');
  await joinContentRoom(session, origin, mode.id, classId, roomCode);
  let secondRun = await contentRun(origin, mode.id, classId, secondStudentCookie);
  if (secondRun.question.question_type !== specs[0].type) fail(mode.id + ': second student did not start at true_false');
  const attemptsBefore = secondRun.attempts_used;
  for (const spec of specs) {
    const requestId = 'bad-' + spec.type.replace(/_/g, '') + '-' + mode.id.replace(/-/g, '');
    const rejected = await contentAnswer(origin, secondStudentCookie, mode.id, classId, spec.problemId, spec.malformed, requestId);
    expectApiError(rejected, 400, 'INVALID_ANSWER', mode.id + ' malformed ' + spec.type);
  }
  let rejected = await contentAnswer(origin, secondStudentCookie, mode.id, classId, specs[0].problemId,
    { selected: true, score: 999 }, 'bad-extra-key-' + mode.id.replace(/-/g, ''));
  expectApiError(rejected, 400, 'INVALID_ANSWER', mode.id + ' client score field');
  rejected = await contentAnswer(origin, secondStudentCookie, mode.id, classId, 'not-in-this-set',
    { selected: true }, 'bad-missing-problem-' + mode.id.replace(/-/g, ''));
  expectApiError(rejected, 403, 'QUESTION_NOT_IN_SESSION', mode.id + ' out-of-set problem');
  secondRun = await contentRun(origin, mode.id, classId, secondStudentCookie);
  if (secondRun.question.id !== specs[0].problemId || secondRun.attempts_used !== attemptsBefore) {
    fail(mode.id + ': a rejected malformed payload changed progress');
  }
  record('content ' + mode.id + ': malformed payloads for all six types and an out-of-set problem are rejected without consuming attempts');

  const answers = contentModeAnswers(specs[0]);
  const duplicateId = 'dup-' + mode.id.replace(/-/g, '') + '-0001';
  const seeded = await contentAnswer(origin, secondStudentCookie, mode.id, classId,
    specs[0].problemId, answers.correct, duplicateId);
  if (seeded.status !== 200 || seeded.data.is_correct !== true) {
    fail(mode.id + ': duplicate seed answer ' + seeded.status + ' ' + JSON.stringify(seeded.data));
  }
  assertNoAnswerKeys(seeded.data, mode.id + ' answer response');
  const replay = await contentAnswer(origin, secondStudentCookie, mode.id, classId,
    specs[0].problemId, answers.correct, duplicateId);
  if (replay.status !== 200 || replay.data.idempotent_replay !== true
      || replay.data.student_score !== seeded.data.student_score) {
    fail(mode.id + ': duplicate replay ' + replay.status + ' ' + JSON.stringify(replay.data));
  }
  const conflict = await contentAnswer(origin, secondStudentCookie, mode.id, classId,
    specs[0].problemId, answers.wrong, duplicateId);
  expectApiError(conflict, 409, 'IDEMPOTENCY_CONFLICT', mode.id + ' duplicate with a changed answer');
  record('content ' + mode.id + ': duplicate submit replays the saved result and rejects a changed answer');

  await session.send('Page.reload', { ignoreCache: true });
  await session.waitFor("document.readyState==='complete' && !document.getElementById('game').hidden"
    + " && document.getElementById('question-title').textContent.trim()===" + JSON.stringify(specs[1].title),
  mode.id + ' second student reload resumes at question 2', 30000);
  for (let index = 1; index < specs.length; index += 1) {
    const spec = specs[index];
    const current = await contentRun(origin, mode.id, classId, secondStudentCookie);
    if (!current.question || current.question.question_type !== spec.type) {
      fail(mode.id + ': second student expected ' + spec.type + ' ' + JSON.stringify(current));
    }
    await applyContentAnswer(session, spec, 'correct');
    await submitContentUi(session);
    await waitForContentFeedback(session, true, mode.id + ' second student ' + spec.type);
    if (index + 1 < specs.length) {
      await waitForContentQuestion(session, specs[index + 1].title, mode.id + ' second student advances');
    } else {
      await session.waitFor("!document.getElementById('finished').hidden", mode.id + ' second student finish', 25000);
    }
  }
  const secondFinal = await contentRun(origin, mode.id, classId, secondStudentCookie);
  if (!secondFinal.completed || secondFinal.student_solved !== specs.length) {
    fail(mode.id + ': second student did not finish all six types ' + JSON.stringify(secondFinal));
  }
  record('content ' + mode.id + ': second student completes all six types; reload resumed at question 2');

  const sessionSummary = await contentSession(origin, teacherCookie, mode.id, classId);
  if (!sessionSummary) fail(mode.id + ': teacher session summary missing');
  if (sessionSummary.participant_count !== 2) fail(mode.id + ': participant_count=' + sessionSummary.participant_count);
  if (mode.mode === 'class_goal') {
    if (Number(sessionSummary.team_progress) !== specs.length * 2) {
      fail(mode.id + ': team_progress=' + sessionSummary.team_progress);
    }
    if (sessionSummary.status !== 'completed') fail(mode.id + ': class-goal status=' + sessionSummary.status);
    record('content class-goal: two students contribute one per question and the server records 12/12');
  } else {
    if (sessionSummary.status !== 'running') fail(mode.id + ': session status=' + sessionSummary.status);
    if (Number(sessionSummary.team_progress || 0) !== 0) fail(mode.id + ': question-quiz changed team progress');
  }

  rejected = await api(origin, '/api/games/content-session?game_id=' + encodeURIComponent(mode.id)
    + '&class_id=' + encodeURIComponent(secondaryClassId), { cookie: studentCookie });
  expectApiError(rejected, 403, 'CLASS_ACCESS_DENIED', mode.id + ' cross-class run');
  rejected = await contentAnswer(origin, studentCookie, mode.id, secondaryClassId,
    specs[0].problemId, { selected: true }, 'cross-class-' + mode.id.replace(/-/g, ''));
  expectApiError(rejected, 403, 'CLASS_ACCESS_DENIED', mode.id + ' cross-class answer');
  record('content ' + mode.id + ': a student from another class cannot read or answer this room');

  // The teacher stops the running room through the real page button, not an
  // API shortcut. The student reloads the real page and sees the finish card.
  await setSession(teacherCookie, 'teacher');
  await stopContentFromTeacherUi(session, origin, classId, mode.id);
  const stoppedSession = await contentSession(origin, teacherCookie, mode.id, classId);
  if (stoppedSession.status !== 'stopped') fail(mode.id + ': server session status after UI stop=' + stoppedSession.status);
  record('content ' + mode.id + ': teacher clicks the real stop button, the page confirms, and the server session is stopped');

  await setSession(studentCookie, 'student');
  await session.send('Emulation.setDeviceMetricsOverride', { width: 820, height: 1180, deviceScaleFactor: 1, mobile: true });
  await session.send('Page.navigate', {
    url: origin + '/game-content-student.html?game_id=' + encodeURIComponent(mode.id)
      + '&class_id=' + encodeURIComponent(classId)
  });
  await session.waitFor("document.readyState==='complete' && document.getElementById('game').hidden"
    + " && !document.getElementById('finished').hidden"
    + " && document.getElementById('finish-message').textContent.includes('게임이 종료되었습니다. 결과는 공식 성적이 아닙니다.')",
  mode.id + ' stopped student finish card', 30000);
  const closedRun = await contentRun(origin, mode.id, classId, studentCookie);
  if (!closedRun.completed || closedRun.question) fail(mode.id + ': stopped run still offers a question');
  const closedAnswer = await contentAnswer(origin, studentCookie, mode.id, classId, specs[0].problemId,
    contentModeAnswers(specs[0]).correct, 'post-stop-' + mode.id.replace(/-/g, '') + '-0001');
  expectApiError(closedAnswer, 403, 'GAME_ACCESS_REVOKED', mode.id + ' answer after UI stop');
  record('content ' + mode.id + ': student reload shows the finish card and a post-stop answer is rejected');

  const contentExitHref = await session.evaluate("document.querySelector('header nav a')?.getAttribute('href')");
  if (contentExitHref !== '/학생용_프로그램/essay.html') fail(mode.id + ': content exit href was ' + contentExitHref);
  await session.evaluate("document.querySelector('header nav a').click()");
  await verifyStudentHub(session, 'content ' + mode.id);
  record('content ' + mode.id + ': student clicks the content exit and reaches the student hub without a teacher path');

  return { roomCode, types: specs.map(spec => spec.type), students: 2 };
}

async function verifyTeacherContentLibrary(session, origin, classId, setId, essayTitle) {
  await session.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  await session.send('Page.navigate', { url: origin + '/game-content-teacher.html?class_id=' + encodeURIComponent(classId) });
  await session.waitFor("document.readyState==='complete' && !document.getElementById('workspace').hidden",
    'content teacher workspace', 30000);
  await session.waitFor("document.getElementById('problem-list').textContent.includes(" + JSON.stringify(essayTitle) + ")",
    'content library rows', 30000);
  await session.waitFor("!!document.querySelector('#set-select option[value=" + JSON.stringify(setId) + "]')",
    'content set option', 30000);

  const row = await session.evaluate(`(()=>{
    const label=[...document.querySelectorAll('#problem-list label')].find(item=>item.textContent.includes(${JSON.stringify(essayTitle)}));
    if(!label)return null;
    const input=label.querySelector('input');
    return {disabled:input.disabled,text:label.textContent};
  })()`);
  if (!row || !row.disabled) fail('essay row is not disabled in the teacher library');
  if (!/서술형|지원하지/.test(row.text)) fail('essay ineligibility reason missing: ' + row.text);
  const eligible = await session.evaluate("[...document.querySelectorAll('#problem-list label input')].filter(input=>!input.disabled).length");
  if (eligible !== 6) fail('expected six eligible autograded problems, got ' + eligible);
  record('content: teacher UI shows the essay as ineligible with a Korean reason and six eligible types');
}

async function authorContentProblem(origin, cookie, spec) {
  const res = await api(origin, '/api/essay/problem', {
    method: 'POST', cookie,
    body: {
      problem: {
        title: spec.title, subject: '과학', body: spec.body, grade: '6', unit: '물질',
        question_type: spec.type, question_config: spec.config, show_hint: true, hint: '합성 힌트'
      },
      rubrics: []
    }
  });
  if (res.status !== 200 || !res.data.id) {
    fail('content problem create (' + spec.type + ') ' + res.status + ' ' + JSON.stringify(res.data));
  }
  return res.data;
}

function buildContentSpecs() {
  return [
    {
      type: 'true_false', title: '합성 진위', body: '물은 액체 상태에서 흐른다.',
      bodyCheck: '물은 액체 상태에서 흐른다.',
      config: { correct_answer: true, max_score: 2, explanation: '합성 해설' },
      attempts: [{ kind: 'empty', invalid: true, notice: '참·거짓' }, { kind: 'wrong' }],
      malformed: { selected: 'true' }, canonicalIds: []
    },
    {
      type: 'multiple_choice', title: '합성 선택', body: '식물이 빛을 이용해 양분을 만드는 과정은?',
      config: { options: [{ id: 'opt-evap', text: '증발' }, { id: 'opt-photo', text: '광합성' },
        { id: 'opt-resp', text: '호흡' }], correct_option_id: 'opt-photo', max_score: 3 },
      correctOption: '광합성', wrongOption: '증발', wrongOptionId: 'opt-evap',
      attempts: [{ kind: 'empty' }, { kind: 'wrong' }],
      malformed: { selected_option_id: 42 }, canonicalIds: []
    },
    {
      type: 'matching', title: '합성 연결', body: '낱말과 설명을 알맞게 연결하세요.',
      config: {
        left_items: [{ id: 'left-fruit', text: '사과' }, { id: 'left-sky', text: '하늘' }],
        right_items: [{ id: 'right-red', text: '빨강' }, { id: 'right-blue', text: '파랑' }],
        pairs: [{ left_id: 'left-fruit', right_id: 'right-red' }, { left_id: 'left-sky', right_id: 'right-blue' }],
        points_per_pair: 1, max_score: 2
      },
      pairs: [['사과', '빨강'], ['하늘', '파랑']],
      wrongPairs: [['사과', '파랑'], ['하늘', '빨강']],
      attempts: [{ kind: 'empty', invalid: true, notice: '연결형' }, { kind: 'wrong' }],
      malformed: { pairs: [{ left_id: 'only-one', right_id: 'only-one' }] }, canonicalIds: []
    },
    {
      type: 'ordering', title: '합성 배열', body: '씨앗이 자라는 순서를 맞추세요.',
      config: { items: [{ id: 'step-seed', text: '씨앗' }, { id: 'step-sprout', text: '싹' },
        { id: 'step-flower', text: '꽃' }], max_score: 4 },
      order: ['씨앗', '싹', '꽃'],
      attempts: [{ kind: 'wrong' }, { kind: 'wrong2' }],
      malformed: { ordered_ids: 'step-seed' }, canonicalIds: []
    },
    {
      type: 'short_answer', title: '합성 단답', body: '물의 화학식을 쓰세요. <b>직접 입력</b>',
      htmlBodyCheck: '<b>직접 입력</b>',
      config: { canonical_answer: '물(H₂O)', acceptable_answers: ['H2O'], max_score: 5 },
      canonical: '물(H₂O)', wrong: '물', secrets: ['물(H₂O)', 'H2O'],
      attempts: [{ kind: 'empty' }, { kind: 'wrong' }],
      malformed: { text: 42 }, canonicalIds: []
    },
    {
      type: 'fill_in_blank', title: '합성 빈칸', body: '물이 (      )하고, 하늘에서 (      )이 만들어진다.',
      config: { blanks: [{ id: 'b1', canonical_answer: '증발', max_score: 2 },
        { id: 'b2', canonical_answer: '구름☁', max_score: 2 }] },
      blanks: ['증발', '구름☁'], wrongBlanks: ['증발', '안개'], secrets: ['구름☁'],
      attempts: [{ kind: 'empty' }, { kind: 'wrong' }],
      malformed: { blanks: [] }, canonicalIds: []
    }
  ];
}

(async () => {
  if (!fs.existsSync(path.join(HOSTING, 'cloud-games.html'))) fail('prepared Hosting artifact missing: ' + HOSTING);

  // The suite must use the demo emulators explicitly. Verify both the host and
  // the demo project before starting any synthetic account.
  const emulatorChecks = [
    ['Auth', AUTH_EMULATOR, 'THINKGROW_AUTH_EMULATOR', '/emulator/v1/projects/demo-think-grow/config'],
    ['Firestore', FIRESTORE_EMULATOR, 'THINKGROW_FIRESTORE_EMULATOR', '/'],
    ['Storage', STORAGE_EMULATOR, 'THINKGROW_STORAGE_EMULATOR', '/v0/b/demo-think-grow.appspot.com/o']
  ];
  for (const [name, host, envName, probe] of emulatorChecks) {
    const url = 'http://' + host + probe;
    try {
      const response = await fetch(url, { signal: AbortSignal.timeout(4000) });
      if (name === 'Auth' && response.status !== 200) throw Error('status ' + response.status);
      if (name === 'Auth') {
        const config = await response.json();
        if (!config || typeof config !== 'object') throw Error('demo project config missing');
      }
      if (name === 'Storage' && response.status !== 403 && response.status !== 404) {
        throw Error('unexpected storage status ' + response.status);
      }
    } catch (error) {
      fail(name + ' emulator for demo-think-grow is not reachable at ' + url + '. Start it or set '
        + envName + ' to its host:port before running this live suite (' + error.message + ').');
    }
  }
  record('demo-think-grow emulators reachable: auth ' + AUTH_EMULATOR + ', firestore ' + FIRESTORE_EMULATOR
    + ', storage ' + STORAGE_EMULATOR);

  const resources = { hosting: null, api: null, chrome: null, session: null };
  let cleaned = false;
  const cleanup = async () => {
    if (cleaned) return;
    cleaned = true;
    try { resources.session?.close(); } catch {}
    killProcessTree(resources.chrome?.child);
    try { resources.hosting?.server.closeAllConnections?.(); } catch {}
    try { resources.hosting?.server.close(); } catch {}
    killProcessTree(resources.api?.child);
    if (resources.chrome?.profile) {
      for (let attempt = 0; attempt < 6; attempt += 1) {
        await sleep(300);
        try { fs.rmSync(resources.chrome.profile, { recursive: true, force: true }); } catch {}
        if (!fs.existsSync(resources.chrome.profile)) break;
      }
    }
  };
  const watchdogMs = Number(process.env.THINKGROW_LIVE_TIMEOUT_MS || 1500000);
  const watchdog = setTimeout(() => {
    console.error('FAIL live suite timed out after ' + watchdogMs + 'ms; cleaning up only this run');
    cleanup().finally(() => process.exit(1));
  }, watchdogMs);
  watchdog.unref?.();
  process.once('SIGINT', () => { console.error('FAIL interrupted'); cleanup().finally(() => process.exit(130)); });
  process.once('SIGTERM', () => { console.error('FAIL terminated'); cleanup().finally(() => process.exit(143)); });

  try {
    const apiServerRef = { port: 0 };
    resources.hosting = await startHosting(() => apiServerRef.port);
    const origin = 'http://127.0.0.1:' + resources.hosting.port;
    resources.api = await startApi(origin);
    apiServerRef.port = resources.api.port;
    resources.chrome = await chromeLaunch();
    const suffix = crypto.randomBytes(4).toString('hex');

    const session = cdp((await (await fetch(`http://127.0.0.1:${resources.chrome.port}/json/list`)).json())
      .find(item => item.type === 'page').webSocketDebuggerUrl);
    resources.session = session;
    await session.opened;
    await session.send('Page.enable');
    await session.send('Runtime.enable');
    await session.send('Network.enable');

    // Synthetic teacher, two classes, and three students on the demo emulator only.
    const email = `live-${suffix}@example.invalid`;
    const password = 'Synthetic-Live-' + crypto.randomBytes(9).toString('base64url') + '!';
    let res = await api(origin, '/api/essay/register', { method: 'POST', body: { name: '합성 교사', login: email, password } });
    if (res.status !== 201) fail('teacher register ' + res.status + ' ' + JSON.stringify(res.data));
    res = await api(origin, '/api/essay/login', { method: 'POST', body: { login: email, password } });
    if (res.status !== 200) fail('teacher login ' + res.status);
    const teacherCookie = cookieValue(res.headers);
    if (!teacherCookie) fail('teacher session cookie missing');

    res = await api(origin, '/api/essay/class', { method: 'POST', cookie: teacherCookie, body: { name: '합성 6학년 1반', grade: '6', section: '1' } });
    if (res.status !== 200) fail('class create ' + res.status + ' ' + JSON.stringify(res.data));
    const classId = res.data.id;
    res = await api(origin, '/api/essay/class', { method: 'POST', cookie: teacherCookie, body: { name: '합성 6학년 2반', grade: '6', section: '2' } });
    if (res.status !== 200) fail('second class create ' + res.status + ' ' + JSON.stringify(res.data));
    const secondaryClassId = res.data.id;

    const makeStudent = async (name, number) => {
      const created = await api(origin, '/api/essay/student', {
        method: 'POST', cookie: teacherCookie, body: { class_id: classId, name, number }
      });
      if (created.status !== 200) fail('student create ' + created.status + ' ' + JSON.stringify(created.data));
      const login = await api(origin, '/api/essay/login', {
        method: 'POST', body: { login: created.data.login, password: created.data.code }
      });
      if (login.status !== 200) fail('student login ' + login.status);
      const cookie = cookieValue(login.headers);
      if (!cookie) fail('student session cookie missing');
      return { id: created.data.id, cookie };
    };
    const studentA = await makeStudent('합성 학생', '01');
    const studentB = await makeStudent('합성 학생 2', '02');
    const studentCookie = studentA.cookie;
    const secondStudentCookie = studentB.cookie;

    const setSession = async (value, label) => {
      await session.send('Network.setCookie', { name: '__session', value, domain: '127.0.0.1', path: '/', httpOnly: true, sameSite: 'Lax' });
      const probe = await api(origin, '/api/essay/session', { cookie: value });
      if (probe.status !== 200) fail(label + ' session probe ' + probe.status);
    };

    await session.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await setSession(teacherCookie, 'teacher');
    await session.send('Page.navigate', { url: origin + '/cloud-games.html?class_id=' + encodeURIComponent(classId) });
    await session.waitFor("document.readyState==='complete' && !!document.querySelector('#console-game-drawer-sort')", 'live teacher console');
    record('real API + Hosting: teacher console loads the synthetic class');

    const staticGames = [
      { id: 'drawer-sort' },
      { id: 'shape-clippers' },
      { id: 'edu-road' },
      { id: 'colorful-lab' },
      { id: 'fraction_blitz' },
      { id: 'word_match' }
    ];
    const roomCodes = {};
    let denialChecked = false;
    for (const game of staticGames) {
      await setSession(teacherCookie, 'teacher');
      await session.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
      await session.send('Page.navigate', { url: origin + '/cloud-games.html?class_id=' + encodeURIComponent(classId) });
      await session.waitFor("document.readyState==='complete' && !!document.querySelector('#console-game-" + game.id + "')", 'teacher console ' + game.id);

      const started = await session.evaluate(`(async()=>{const b=[...document.querySelectorAll('#console-game-${game.id} button')].find(x=>x.textContent.includes('방 열기'));if(!b)return 'no-button';b.click();return 'clicked';})()`);
      if (started !== 'clicked') fail('room start button missing for ' + game.id);
      await session.waitFor("document.querySelector('#console-game-" + game.id + " .room-state')?.textContent==='진행 중'", game.id + ' running');
      await session.waitFor("document.querySelector('#game-room-detail')?.textContent.includes('학급 방 코드')", game.id + ' room code dialog');
      const roomCode = await session.evaluate("(document.querySelector('#game-room-detail').textContent.match(/학급 방 코드:\\s*(\\d{4})/)||[])[1]");
      if (!/^\d{4}$/.test(roomCode || '')) fail('room code missing for ' + game.id + ': ' + roomCode);
      roomCodes[game.id] = roomCode;

      // Student logs in with the issued student code, joins with the teacher's
      // room code, and the real static game page boots.
      await setSession(studentCookie, 'student');
      await session.send('Emulation.setDeviceMetricsOverride', { width: 820, height: 1180, deviceScaleFactor: 1, mobile: true });
      await session.send('Page.navigate', { url: origin + '/game-entry.html?game=' + game.id + '&class_id=' + encodeURIComponent(classId) + '&room_code=' + roomCode });
      await session.waitFor("!document.getElementById('join')?.hidden", game.id + ' student join form');
      const joinLabel = await session.evaluate("document.getElementById('game-title').textContent");
      if (!joinLabel) fail('student join page has no game title for ' + game.id);
      await session.evaluate("document.querySelector('#join button').click()");
      await session.waitFor("location.pathname==='/game-play.html'", game.id + ' student shell');
      await session.waitFor("(document.getElementById('game-frame')?.getAttribute('src')||'').includes('/api/games/" + game.id + "/content/g/')", game.id + ' product content in the shell', 30000);
      const overflow = await session.evaluate('document.documentElement.scrollWidth - window.innerWidth');
      if (overflow > 2) fail(game.id + ' overflows tablet width by ' + overflow + 'px');
      record(game.id + ': student login + room-code join opens the product in the student shell and fits the tablet');

      if (!denialChecked) {
        await session.send('Page.navigate', { url: origin + '/cloud-games.html?class_id=' + encodeURIComponent(classId) });
        await session.waitFor("document.readyState==='complete' && !document.getElementById('login-required').hidden", 'student console denial');
        record('student session cannot open the teacher console');
        denialChecked = true;
      }

      // Teacher stops the room from the console and the report shows the join record.
      await setSession(teacherCookie, 'teacher');
      await session.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
      await session.send('Page.navigate', { url: origin + '/cloud-games.html?class_id=' + encodeURIComponent(classId) });
      await session.waitFor("document.querySelector('#console-game-" + game.id + " .room-state')?.textContent==='진행 중'", game.id + ' running before stop');
      await session.evaluate(`(()=>{const d=document.querySelector('#console-game-${game.id} details');if(d)d.open=true;const b=[...document.querySelectorAll('#console-game-${game.id} button')].find(x=>x.textContent.includes('닫기'));b.click();})()`);
      await session.waitFor("document.querySelector('#console-game-" + game.id + " .room-state')?.textContent==='실행 준비'", game.id + ' stopped');
      record(game.id + ': teacher stops the room from the console');

      await session.evaluate("document.getElementById('game-report-refresh').click()");
      await session.waitFor("document.getElementById('game-report').textContent.includes('합성 학생')", game.id + ' report', 30000);
      const reportText = await session.evaluate("document.getElementById('game-report').textContent");
      if (!/참여|활동/.test(reportText)) fail('report does not label the record provenance for ' + game.id);
      record(game.id + ': console report shows the student participation record after stop');

      res = await api(origin, '/api/games/status?class_id=' + encodeURIComponent(classId), { cookie: teacherCookie });
      const statusGame = (res.data.games || []).find(item => item.id === game.id);
      if (!statusGame || statusGame.running) fail('room still running after stop for ' + game.id);
      res = await api(origin, '/api/games/report?class_id=' + encodeURIComponent(classId), { cookie: teacherCookie });
      const reportGame = (res.data.games || []).find(item => item.game_id === game.id);
      if (!reportGame) fail('report API omitted ' + game.id);
      const joined = (reportGame.participation?.students || []).some(row => row.student_id === studentA.id);
      if (!joined) fail('participation record missing for ' + game.id);
      if (reportGame.record_kind !== 'participation') {
        fail('unexpected record kind for ' + game.id + ': ' + reportGame.record_kind);
      }
      if (!reportText.includes(reportGame.title)) fail('report card title missing for ' + game.id);
      record(game.id + ': server report keeps participation separate from scores (no cross-game ranking)');
    }

    // Author one synthetic problem per autograded type plus an essay that must
    // remain excluded, then snapshot the six into an immutable set.
    const contentSpecs = buildContentSpecs();
    for (const spec of contentSpecs) {
      const created = await authorContentProblem(origin, teacherCookie, spec);
      spec.problemId = created.id;
      if (spec.type === 'matching') {
        spec.canonicalIds = (created.question_config?.left_items || []).map(item => item.id);
        if (spec.canonicalIds.length !== 2) fail('matching problem did not persist two left items');
      }
    }
    const essayTitle = '합성 서술형';
    const essay = await authorContentProblem(origin, teacherCookie, {
      type: 'essay', title: essayTitle, body: '서술형 답안을 작성하세요.', config: {}
    });

    let rejected = await api(origin, '/api/games/content-sets', {
      method: 'POST', cookie: teacherCookie,
      body: { class_id: classId, title: '서술형 세트', problem_ids: [essay.id] }
    });
    expectApiError(rejected, 409, 'QUESTION_TYPE_UNSUPPORTED', 'essay set creation');

    res = await api(origin, '/api/games/content-sets', {
      method: 'POST', cookie: teacherCookie,
      body: { class_id: classId, title: '합성 6유형 세트', problem_ids: contentSpecs.map(spec => spec.problemId) }
    });
    if (res.status !== 200 || !res.data.id) fail('content set create ' + res.status + ' ' + JSON.stringify(res.data));
    const contentSetId = res.data.id;
    if (res.data.question_count !== contentSpecs.length) fail('content set question_count=' + res.data.question_count);
    record('content: one problem per six autograded types snapshotted into an immutable set (v'
      + res.data.version + ', ' + res.data.question_count + ' questions)');

    await verifyTeacherContentLibrary(session, origin, classId, contentSetId, essayTitle);

    rejected = await api(origin, '/api/games/content-start', {
      method: 'POST', cookie: studentCookie,
      body: { class_id: classId, set_id: contentSetId, game_id: 'question-quiz' }
    });
    expectApiError(rejected, 403, 'CLASS_ACCESS_DENIED', 'student content-start bypass');

    const contentResults = {};
    for (const mode of [{ id: 'question-quiz', mode: 'quiz', goal: null },
      { id: 'question-quiz', mode: 'class_goal', goal: contentSpecs.length * 2 }]) {
      contentResults[mode.mode] = await playContentMode(session, {
        origin, classId, secondaryClassId, teacherCookie, studentCookie, secondStudentCookie,
        setId: contentSetId, specs: contentSpecs, setSession
      }, mode);
    }

    console.log(JSON.stringify({
      passed: true, checks: checks.length, classId, secondaryClassId, roomCodes, contentSetId,
      contentGames: contentResults, contentTypes: contentSpecs.map(spec => spec.type),
      realApi: true, emulators: 'demo-think-grow', production: false,
      studentViewport: '820x1180', teacherViewport: '1440x900'
    }));
  } finally {
    clearTimeout(watchdog);
    await cleanup();
  }
})().catch(error => { console.error('FAIL ' + (error && error.stack ? error.stack : error.message)); process.exitCode = 1; });
