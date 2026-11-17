'use strict';
// Headless Chrome (CDP) check of the student game shell (cloud/site/game-play.html + .js).
// Local synthetic server only; no Firebase project, account, or deployment is used.
// The shell's 10 second room check is sped up 50x inside the page (setTimeout wrapper) so the run stays short.
const http = require('node:http'), fs = require('node:fs'), path = require('node:path'), os = require('node:os');
const { spawn, spawnSync } = require('node:child_process');
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const ROOT = path.resolve(__dirname, '..');
const CHROME = process.env.THINKGROW_CHROME || 'C:/Program Files/Google/Chrome/Application/chrome.exe';

// Windows Chrome spawns renderer/helper children; tear down the whole tree.
function killProcessTree(child) {
  if (!child || !child.pid) return;
  if (process.platform === 'win32') {
    try { spawnSync('taskkill', ['/PID', String(child.pid), '/T', '/F'], { stdio: 'ignore', windowsHide: true }); } catch {}
    return;
  }
  try { child.kill('SIGTERM'); } catch {}
}

function chromeLaunch() {
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'thinkgrow-playshell-'));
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
          resolve({ child, profile, port: Number(fs.readFileSync(active, 'utf8').split(/\r?\n/)[0]) });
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
  return { opened, send, evaluate, close: () => socket.close() };
}

// Test control: mode decides how /api/games/probe/room-status answers.
const MODES = {
  running: [200, { status: 'running' }],
  stopped: [200, { status: 'stopped' }],
  completed: [200, { status: 'completed' }],
  error500: [500, { error: 'boom', code: 'SERVER_ERROR' }],
  auth401: [401, { error: 'login', code: 'AUTH_REQUIRED' }],
  limit429: [429, { error: 'slow', code: 'RATE_LIMITED' }],
  garbage200: [200, null],
  notJoined: [403, { error: 'join', code: 'ROOM_NOT_JOINED' }],
  revoked: [403, { error: 'revoked', code: 'GAME_REVOKED' }]
};

function startServer(state) {
  const server = http.createServer((req, res) => {
    const url = new URL(req.url, 'http://127.0.0.1');
    const send = (status, type, body) => { res.writeHead(status, { 'Content-Type': type, 'Cache-Control': 'no-store' }); res.end(body); };
    if (url.pathname === '/game-play.html') return send(200, 'text/html; charset=utf-8', fs.readFileSync(path.join(ROOT, 'cloud/site/game-play.html')));
    if (url.pathname === '/game-play.js') return send(200, 'text/javascript', fs.readFileSync(path.join(ROOT, 'cloud/site/game-play.js')));
    // The build writes this file; with the placeholder game site id it is null and the shell behaves as before.
    if (url.pathname === '/game-origin-config.mjs') return send(200, 'text/javascript', 'export const GAME_ORIGIN = null;\n');
    // The shell is an ES module and imports the SDK rules from the same site.
    if (url.pathname === '/game-shell-core.mjs' || /^\/game-sdk\/[a-z0-9-]+\.mjs$/.test(url.pathname)) {
      return send(200, 'text/javascript', fs.readFileSync(path.join(ROOT, 'cloud/site', url.pathname)));
    }
    if (url.pathname === '/seed.html') {
      const target = JSON.parse(url.searchParams.get('t'));
      return send(200, 'text/html; charset=utf-8', `<meta charset="utf-8"><script>sessionStorage.setItem('thinkgrow.playTarget', ${JSON.stringify(JSON.stringify(target))});location.replace('/game-play.html');</script>`);
    }
    if (url.pathname === '/__mode') { state.mode = url.searchParams.get('m'); state.hits = 0; return send(200, 'text/plain', 'ok'); }
    if (url.pathname === '/__hits') return send(200, 'text/plain', String(state.hits));
    if (url.pathname === '/api/games/probe/room-status') {
      state.hits += 1; state.lastQuery = url.search;
      const [status, body] = MODES[state.mode];
      if (body === null) return send(status, 'text/html', '<html>captive portal</html>');
      return send(status, 'application/json', JSON.stringify(body));
    }
    if (url.pathname === '/games/probe/exit.html') return send(200, 'text/html; charset=utf-8', '<a id="x" href="/%ED%95%99%EC%83%9D%EC%9A%A9_%ED%94%84%EB%A1%9C%EA%B7%B8%EB%9E%A8/essay.html?z=1">exit</a><script>setTimeout(()=>document.getElementById("x").click(),100)</script>');
    if (url.pathname === '/games/probe/wander.html') return send(200, 'text/html; charset=utf-8', '<script>location.href="/other-page?q=1"</script>');
    if (url.pathname === '/other-page') return send(200, 'text/html; charset=utf-8', 'other same-origin page');
    if (url.pathname.startsWith('/games/') || url.pathname.startsWith('/api/games/')) {
      return send(200, 'text/html; charset=utf-8', '<!doctype html><meta charset="utf-8"><title>probe game</title><p id="g">game running</p>');
    }
    return send(404, 'text/plain', 'not found');
  });
  return new Promise(resolve => server.listen(0, '127.0.0.1', () => resolve({ server, port: server.address().port })));
}

(async () => {
  const resources = { server: null, chrome: null, session: null };
  let cleaned = false;
  const cleanup = async () => {
    if (cleaned) return;
    cleaned = true;
    try { resources.session?.close(); } catch {}
    killProcessTree(resources.chrome?.child);
    try { resources.server?.closeAllConnections?.(); resources.server?.close(); } catch {}
    if (resources.chrome?.profile) {
      for (let attempt = 0; attempt < 6; attempt += 1) {
        await sleep(300);
        try { fs.rmSync(resources.chrome.profile, { recursive: true, force: true }); } catch {}
        if (!fs.existsSync(resources.chrome.profile)) break;
      }
    }
  };
  const watchdog = setTimeout(() => {
    console.error('PLAY SHELL BROWSER FAIL timed out; cleaning up only this run');
    cleanup().finally(() => process.exit(1));
  }, Number(process.env.THINKGROW_BROWSER_TIMEOUT_MS || 120000));
  watchdog.unref?.();
  let failures = 0;
  const check = (ok, label) => { console.log((ok ? 'ok   ' : 'FAIL ') + label); if (!ok) failures += 1; };
  try {
    const state = { mode: 'running', hits: 0, lastQuery: '' };
    const started = await startServer(state);
    resources.server = started.server;
    const base = 'http://127.0.0.1:' + started.port;
    resources.chrome = await chromeLaunch();
    const targets = await (await fetch(`http://127.0.0.1:${resources.chrome.port}/json/list`)).json();
    const page = targets.find(item => item.type === 'page');
    if (!page) throw Error('no Chrome page target');
    const session = cdp(page.webSocketDebuggerUrl);
    resources.session = session;
    await session.opened;
    await session.send('Page.enable');
    await session.send('Runtime.enable');
    // 10 s -> 200 ms for the shell's room check only.
    await session.send('Page.addScriptToEvaluateOnNewDocument', { source: '(() => { const real = window.setTimeout; window.setTimeout = (fn, ms, ...rest) => real(fn, ms === 10000 ? 200 : ms, ...rest); })();' });
    const setMode = async mode => { await fetch(base + '/__mode?m=' + mode); };
    const hits = async () => Number(await (await fetch(base + '/__hits')).text());
    const snapshot = () => session.evaluate(`({
      path: location.pathname,
      iframe: !!document.getElementById('game-frame'),
      frameSrc: document.getElementById('game-frame')?.getAttribute('src') || null,
      frameTitle: document.getElementById('game-frame')?.title || null,
      frameAllow: document.getElementById('game-frame')?.getAttribute('allow') || null,
      frameSandbox: document.getElementById('game-frame')?.hasAttribute('sandbox') || false,
      endedShown: !document.getElementById('play-ended').hidden,
      endedText: document.getElementById('play-ended-message').textContent,
      errorShown: !document.getElementById('play-error').hidden,
      errorText: document.getElementById('play-error-message').textContent,
      stored: sessionStorage.getItem('thinkgrow.playTarget')
    })`);
    const open = async (target, mode) => {
      await setMode(mode);
      await session.send('Page.navigate', { url: base + '/seed.html?t=' + encodeURIComponent(JSON.stringify(target)) });
      await sleep(900);
    };
    const waitFor = async (predicate, ms = 6000) => {
      const t0 = Date.now();
      while (Date.now() - t0 < ms) { if (await predicate()) return true; await sleep(100); }
      return false;
    };
    const game = { game_id: 'probe', class_id: 'class1', path: '/games/probe/index.html', title: '시험 게임' };

    // 1. running keeps the iframe and keeps asking.
    await open(game, 'running');
    let s = await snapshot();
    check(s.iframe && s.path === '/game-play.html', 'running: iframe present at /game-play.html');
    check(s.frameSrc === '/games/probe/index.html' && s.frameTitle === '시험 게임' && s.frameAllow === 'fullscreen; autoplay' && !s.frameSandbox, 'iframe attributes (title, allow, no sandbox yet)');
    check(await waitFor(async () => (await hits()) >= 3), 'room-status is polled repeatedly while running');
    check(/class_id=class1/.test(state.lastQuery), 'room-status carries class_id');
    s = await snapshot();
    check(s.iframe && !s.endedShown && s.stored !== null, 'running: iframe kept, playTarget kept for reload');

    // 2. failures that are not a close signal keep the game.
    for (const mode of ['error500', 'auth401', 'limit429', 'garbage200']) {
      await setMode(mode);
      await waitFor(async () => (await hits()) >= 3);
      s = await snapshot();
      check(s.iframe && !s.endedShown, `${mode}: iframe kept`);
    }

    // 3. closed room removes the iframe and shows the notice.
    await setMode('stopped');
    check(await waitFor(async () => !(await snapshot()).iframe), 'stopped: iframe removed');
    s = await snapshot();
    check(s.endedShown && s.endedText === '선생님이 게임을 종료했습니다.' && s.stored === null, 'stopped: notice shown and playTarget cleared');
    const afterHits = await hits(); await sleep(800);
    check((await hits()) === afterHits, 'stopped: no more checks');

    // 4. other close signals.
    await open(game, 'notJoined');
    check(await waitFor(async () => !(await snapshot()).iframe), 'ROOM_NOT_JOINED: iframe removed');
    await open(game, 'revoked');
    check(await waitFor(async () => !(await snapshot()).iframe), 'GAME_REVOKED: iframe removed');
    s = await snapshot();
    check(s.endedText === '검토 결과 이 게임의 사용이 중단되었습니다.', 'GAME_REVOKED: revoked message');

    // 5. unsafe or missing targets never create an iframe.
    for (const bad of ['/games/probe/../x.html', '/games/probe/index.html?a=1', '/other/index.html', '//evil.test/games/x', '/api/games/other/content/g/tok/index.html', '/games/probe/%2e%2e/x.html', 'http://evil.test/games/x']) {
      await open({ ...game, path: bad }, 'running');
      s = await snapshot();
      check(!s.iframe && s.errorShown && s.errorText === '안전한 게임 주소가 아닙니다.', 'rejects path ' + bad);
    }
    await open({ ...game, game_id: 'bad id' }, 'running');
    s = await snapshot();
    check(!s.iframe && s.errorShown, 'rejects game_id with unsafe characters');
    await session.send('Page.navigate', { url: base + '/game-play.html' });
    await sleep(600);
    s = await snapshot();
    check(!s.iframe && s.errorShown, 'no playTarget: error shown, no iframe');

    // 5b. in-frame navigation: only the learning-space link goes to the top window; anything else ends the game.
    await open({ ...game, path: '/games/probe/exit.html' }, 'running');
    await sleep(900);
    const liftedPath = await session.evaluate('location.pathname + location.search');
    check(/essay\.html$/.test(liftedPath) && !/game-play/.test(liftedPath), 'learning-space link lifts to top window without query: ' + liftedPath);
    await open({ ...game, path: '/games/probe/wander.html' }, 'running');
    await sleep(900);
    s = await snapshot();
    check(s.path === '/game-play.html' && !s.iframe && s.endedShown && s.endedText === '게임 화면을 벗어났습니다. 학생 배움터에서 다시 열어 주세요.' && s.stored === null, 'other same-origin path ends the game, top window stays');
    const wanderHits = await hits(); await sleep(800);
    check((await hits()) === wanderHits, 'left frame: room checks stopped');

    // 6. grant path accepted for its own game only; mini-games get class_id appended.
    await open({ ...game, path: '/api/games/probe/content/g/abcdefghijklmnop1234/index.html' }, 'running');
    s = await snapshot();
    check(s.iframe && s.frameSrc === '/api/games/probe/content/g/abcdefghijklmnop1234/index.html', 'own-game grant path accepted');
    await open({ game_id: 'fraction_blitz', class_id: 'class1', path: '/games/fraction_blitz/index.html', title: 'x' }, 'running');
    s = await snapshot();
    check(s.iframe && s.frameSrc === '/games/fraction_blitz/index.html?class_id=class1', 'fraction_blitz gets ?class_id=');
  } catch (error) {
    console.error('ERROR ' + (error && error.message || error));
    failures += 1;
  } finally {
    clearTimeout(watchdog);
    await cleanup();
  }
  console.log(failures ? 'PLAY SHELL BROWSER FAIL' : 'PLAY SHELL BROWSER OK');
  process.exit(failures ? 1 : 0);
})();
