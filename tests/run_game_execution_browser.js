'use strict';
// Headless Chrome CDP smoke test for the online game console and exit routes.
// Serves the prepared Hosting artifact with synthetic API responses only.
// No Firebase project, real account, student data, or deployment is used.
const http = require('node:http'), fs = require('node:fs'), path = require('node:path'), os = require('node:os');
const { spawn, spawnSync } = require('node:child_process');
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

// Windows Chrome spawns renderer/helper children. Killing only the root PID
// leaves them holding the profile directory, so tear down the recorded tree.
function killProcessTree(child) {
  if (!child || !child.pid) return;
  if (process.platform === 'win32') {
    try { spawnSync('taskkill', ['/PID', String(child.pid), '/T', '/F'], { stdio: 'ignore', windowsHide: true }); } catch {}
    return;
  }
  try { child.kill('SIGTERM'); } catch {}
}
const crypto = require('node:crypto');

const ROOT = path.resolve(__dirname, '..');
const HOSTING = path.resolve(process.env.THINKGROW_HOSTING_ROOT || path.join(ROOT, 'dist/game-execution-20261029/hosting'));
const CHROME = process.env.THINKGROW_CHROME || 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const checks = [];
const record = label => { checks.push(label); console.log('PASS ' + label); };
const fail = message => { throw new Error(message); };
const typeOf = name => /\.css$/i.test(name) ? 'text/css' : /\.js$/i.test(name) ? 'text/javascript'
  : /\.html?$/i.test(name) ? 'text/html' : /\.svg$/i.test(name) ? 'image/svg+xml'
  : /\.png$/i.test(name) ? 'image/png' : /\.(woff2?|ttf)$/i.test(name) ? 'font/woff2'
  : /\.(glb|gltf)$/i.test(name) ? 'model/gltf-binary' : 'application/octet-stream';

const state = { engineConfigured: false, serverEnabled: false, statusCalls: 0, role: 'teacher' };

function statusPayload() {
  return {
    games: [
      { id: 'alley8', title: '8번 골목', runtime_type: 'bundled-engine', is_builtin: true,
        studentPath: '/play/alley8/student/', engine_configured: state.engineConfigured, running: false },
      { id: 'eduworld-3d', title: 'EduWorld 3D', runtime_type: 'bundled-engine', is_builtin: true,
        studentPath: '/play/eduworld-3d/student.html', engine_configured: state.engineConfigured, running: false },
      { id: 'drawer-sort', title: '서랍 정리', runtime_type: 'static', is_builtin: true,
        studentPath: '/play/drawer-sort/index.html', running: false },
      { id: 'question-quiz', title: '공통 문항 퀴즈', runtime_type: 'content-game', is_builtin: true,
        content_mode: true, studentPath: '/game-content-student.html', running: false },
      { id: 'server-demo', title: '승인 서버 게임', runtime_type: 'server', is_builtin: false,
        module_status: 'installed', source_module_id: 'server-demo', studentPath: '/play/server-demo/',
        server_games_enabled: state.serverEnabled, running: false }
    ],
    scopeMode: 'multiple-classes-per-engine',
    capabilities: { bundled_engine: state.engineConfigured, server_games: state.serverEnabled,
      static_games: true, content_games: true }
  };
}

function json(res, value) {
  res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
  res.end(JSON.stringify(value));
}

function staticFile(req, res) {
  let pathname;
  try { pathname = decodeURIComponent(new URL(req.url, 'http://127.0.0.1').pathname); }
  catch { res.writeHead(400); res.end('bad request'); return; }
  if (pathname.endsWith('/')) pathname += 'index.html';
  const target = path.resolve(HOSTING, '.' + pathname);
  if (!target.startsWith(HOSTING + path.sep) || !fs.existsSync(target) || !fs.statSync(target).isFile()) {
    res.writeHead(404, { 'Content-Type': 'text/plain' }); res.end('not found'); return;
  }
  res.writeHead(200, { 'Content-Type': typeOf(target) + '; charset=utf-8', 'Cache-Control': 'no-store',
    ...(pathname.startsWith('/play/') ? {
      'Content-Security-Policy': "sandbox allow-scripts allow-forms; default-src 'self' 'unsafe-inline' data: blob:; connect-src 'self'; frame-ancestors 'self'",
      'Access-Control-Allow-Origin': '*'
    } : {}) });
  fs.createReadStream(target).pipe(res);
}

function startMock() {
  return new Promise(resolve => {
    const server = http.createServer((req, res) => {
      const url = new URL(req.url, 'http://127.0.0.1');
      if (url.pathname === '/api/essay/session') return json(res, { id: 'synthetic-' + state.role, role: state.role, name: '합성 ' + state.role });
      if (url.pathname === '/api/essay/classes') return json(res, [{ id: 'c1', name: '합성 학급' }]);
      if (url.pathname === '/api/games/status') { state.statusCalls += 1; return json(res, statusPayload()); }
      if (url.pathname === '/api/games/usage') return json(res, { storage_bytes: 0, storage_limit_bytes: 1, daily_download_bytes: 0, daily_download_limit_bytes: 1 });
      if (url.pathname === '/api/games/report') return json(res, { scope_note: '합성 리포트', games: [] });
      if (url.pathname === '/api/games/catalog') return json(res, { catalog: [
        { id: 'quiz-cards', name: '플래시 퀴즈 카드', version: '1.0.0', author: '합성 카탈로그',
          category: '종합 퀴즈', description: '자리표시자', runtime_type: 'static', can_install: false,
          unavailable_reason: '게임 콘텐츠가 아직 구현되지 않아 설치할 수 없습니다.',
          requires_operator_approval: false, persists_data: false, transports: ['http'] },
        { id: 'speed-math', name: '스피드 연산 마스터', version: '1.0.0', author: '합성 카탈로그',
          category: '수학', description: '자리표시자', runtime_type: 'static', can_install: false,
          unavailable_reason: '게임 콘텐츠가 아직 구현되지 않아 설치할 수 없습니다.',
          requires_operator_approval: false, persists_data: false, transports: ['http'] }
      ] });
      if (url.pathname === '/api/games/shares' || url.pathname === '/api/games/shares/mine') return json(res, { shares: [] });
      if (url.pathname === '/api/games/submissions' || url.pathname === '/api/games/server-submissions') return json(res, { submissions: [], reviewer: false });
      if (url.pathname.startsWith('/api/')) return json(res, {});
      staticFile(req, res);
    });
    server.listen(0, '127.0.0.1', () => resolve({ server, port: server.address().port }));
  });
}

function chromeLaunch() {
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'thinkgrow-cdp-'));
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
        killProcessTree(child);
        try { fs.rmSync(profile, { recursive: true, force: true }); } catch {}
        reject(Error('Chrome did not expose a debugging port'));
      }
    }, 100);
  });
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
  const waitFor = async (expression, label, timeout = 12000) => {
    const started = Date.now();
    while (Date.now() - started < timeout) {
      try { if (await evaluate(expression)) return; } catch {}
      await new Promise(r => setTimeout(r, 150));
    }
    fail('timeout waiting for ' + label);
  };
  return { opened, send, evaluate, waitFor, close: () => socket.close() };
}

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
}

(async () => {
  if (!fs.existsSync(path.join(HOSTING, 'cloud-games.html'))) fail('prepared Hosting artifact missing: ' + HOSTING);
  const resources = { mock: null, chrome: null, session: null };
  let cleaned = false;
  const cleanup = async () => {
    if (cleaned) return;
    cleaned = true;
    try { resources.session?.close(); } catch {}
    killProcessTree(resources.chrome?.child);
    try { resources.mock?.server.closeAllConnections?.(); } catch {}
    try { resources.mock?.server.close(); } catch {}
    if (resources.chrome?.profile) {
      for (let attempt = 0; attempt < 6; attempt += 1) {
        await sleep(300);
        try { fs.rmSync(resources.chrome.profile, { recursive: true, force: true }); } catch {}
        if (!fs.existsSync(resources.chrome.profile)) break;
      }
    }
  };
  const watchdogMs = Number(process.env.THINKGROW_BROWSER_TIMEOUT_MS || 300000);
  const watchdog = setTimeout(() => {
    console.error('FAIL browser suite timed out after ' + watchdogMs + 'ms; cleaning up only this run');
    cleanup().finally(() => process.exit(1));
  }, watchdogMs);
  watchdog.unref?.();
  process.once('SIGINT', () => { console.error('FAIL interrupted'); cleanup().finally(() => process.exit(130)); });
  process.once('SIGTERM', () => { console.error('FAIL terminated'); cleanup().finally(() => process.exit(143)); });
  try {
    resources.mock = await startMock();
    const origin = 'http://127.0.0.1:' + resources.mock.port;
    resources.chrome = await chromeLaunch();
    const targets = await (await fetch(`http://127.0.0.1:${resources.chrome.port}/json/list`)).json();
    const page = targets.find(item => item.type === 'page');
    if (!page) fail('no Chrome page target');
    const session = cdp(page.webSocketDebuggerUrl);
    resources.session = session;
    await session.opened;
    await session.send('Page.enable');
    await session.send('Runtime.enable');

    await session.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await session.send('Page.navigate', { url: origin + '/cloud-games.html?class_id=c1' });
    await session.waitFor("document.readyState==='complete' && !!document.querySelector('#console-game-alley8')", 'teacher console');
    record('PC teacher console renders the class game list');

    const alleyState = await session.evaluate("document.querySelector('#console-game-alley8 .room-state').textContent");
    if (alleyState !== '실행 환경 미설정') fail('alley8 state was ' + alleyState);
    record('unconfigured bundled engine is not advertised as ready');

    const alleyText = await session.evaluate("document.querySelector('#console-game-alley8').textContent");
    if (!alleyText.includes('THINKGROW_ENGINE_ORIGIN')) fail('engine configuration reason missing');
    if (await session.evaluate("[...document.querySelectorAll('#console-game-alley8 button')].some(b=>b.textContent.includes('교사용 게임 화면 열기'))")) fail('engine launch button shown while unconfigured');
    record('engine failure reason is concrete and its launch button is withheld');

    const serverText = await session.evaluate("document.querySelector('#console-game-server-demo').textContent");
    if (!serverText.includes('THINKGROW_SERVER_GAMES_ENABLED')) fail('server game configuration reason missing');
    record('server game reports the disabled execution flag');

    const staticState = await session.evaluate("document.querySelector('#console-game-drawer-sort .room-state').textContent");
    if (staticState !== '실행 준비') fail('static game state was ' + staticState);
    record('static game remains independently runnable');

    const preview = await session.evaluate("(()=>{const a=[...document.querySelectorAll('#console-game-drawer-sort a')].find(x=>x.textContent==='게임 미리 열기');return a&&{href:a.getAttribute('href'),target:a.getAttribute('target'),rel:a.getAttribute('rel')}})()");
    if (!preview || !preview.href.includes('return=console') || !preview.href.includes('class_id=c1') || preview.target !== '_blank' || preview.rel !== 'noopener') fail('preview link: ' + JSON.stringify(preview));
    record('teacher preview opens a separate tab with a console return route');

    await session.evaluate("document.getElementById('tab-explore').click()");
    await session.waitFor("!document.getElementById('panel-explore').hidden && document.getElementById('catalog').textContent.includes('플래시 퀴즈 카드')", 'placeholder catalog');
    const placeholderText = await session.evaluate("document.getElementById('catalog').textContent");
    if (!placeholderText.includes('게임 콘텐츠가 아직 구현되지 않아 설치할 수 없습니다.')) fail('placeholder reason missing from catalog');
    if (await session.evaluate("[...document.querySelectorAll('#catalog button')].some(b=>b.textContent.includes('설치'))")) fail('placeholder install button is still offered');
    record('placeholder catalog entries show 미구현 reason and offer no install button');

    state.engineConfigured = true;
    await session.evaluate("[...document.querySelectorAll('#console-game-alley8 button')].find(b=>b.textContent.includes('실행 환경 다시 확인')).click()");
    await session.waitFor("document.querySelector('#console-game-alley8 .room-state').textContent==='실행 준비'", 'engine retry refresh');
    if (!state.statusCalls) fail('status was not re-fetched');
    record('retry re-reads the server capability and clears the blocked state');

    // The exit anchor is injected directly after <body> and rewritten by the
    // immediately following inline script. Element existence alone can observe
    // the transient default (student) href while the parser is mid-document, so
    // wait for the final document plus the exact expected href.
    await session.send('Page.navigate', { url: origin + '/play/drawer-sort/index.html?return=console&class_id=c1' });
    await session.waitFor("document.readyState==='complete' && location.pathname==='/play/drawer-sort/index.html'"
      + " && document.getElementById('thinkgrow-game-exit')?.getAttribute('href')==='/cloud-games.html?class_id=c1'",
      'static console return link');
    const exitHref = await session.evaluate("document.getElementById('thinkgrow-game-exit').getAttribute('href')");
    if (exitHref !== '/cloud-games.html?class_id=c1') fail('console exit href was ' + exitHref);
    record('static game exposes a teacher return link to the console');

    await session.evaluate("document.getElementById('thinkgrow-game-exit').click()");
    await session.waitFor("location.pathname==='/cloud-games.html' && !!document.querySelector('#console-game-alley8')", 'sandboxed console return');
    record('sandboxed static game link actually returns to the console');

    await session.send('Page.navigate', { url: origin + '/games/fraction_blitz/index.html' });
    await session.waitFor("document.readyState==='complete' && location.pathname==='/games/fraction_blitz/index.html'"
      + " && document.getElementById('thinkgrow-game-exit')?.getAttribute('href')==='/학생용_프로그램/essay.html'",
      'minigame student return link');
    const studentHref = await session.evaluate("document.getElementById('thinkgrow-game-exit').getAttribute('href')");
    if (studentHref !== '/학생용_프로그램/essay.html') fail('student exit href was ' + studentHref);
    record('minigame exposes a default student exit route');

    state.role = 'student';
    await session.evaluate("document.getElementById('thinkgrow-game-exit').click()");
    await verifyStudentHub(session, 'minigame');
    record('minigame exit actually returns a student session to the student hub');

    await session.send('Emulation.setDeviceMetricsOverride', { width: 820, height: 1180, deviceScaleFactor: 1, mobile: true });
    await session.send('Page.navigate', { url: origin + '/game-content-student.html?game_id=question-quiz&class_id=c1' });
    await session.waitFor("document.readyState==='complete' && !!document.querySelector('header nav a')", 'content student page');
    const contentExit = await session.evaluate("document.querySelector('header nav a').getAttribute('href')");
    if (contentExit !== '/학생용_프로그램/essay.html') fail('content exit href was ' + contentExit);
    const overflow = await session.evaluate('document.documentElement.scrollWidth - window.innerWidth');
    if (overflow > 2) fail('student page overflows tablet width by ' + overflow + 'px');
    record('tablet student content page keeps a persistent exit and fits the viewport');

    await session.evaluate("document.querySelector('header nav a').click()");
    await verifyStudentHub(session, 'content');
    record('content student exit actually returns a student session to the student hub');

    console.log(JSON.stringify({ passed: true, checks: checks.length, teacherViewport: '1440x900',
      studentViewport: '820x1180', statusCalls: state.statusCalls, realData: false }));
  } finally {
    clearTimeout(watchdog);
    await cleanup();
  }
})().catch(error => { console.error('FAIL ' + (error && error.stack ? error.stack : error.message)); process.exitCode = 1; });
