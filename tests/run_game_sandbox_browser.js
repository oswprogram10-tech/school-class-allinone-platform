'use strict';
// Headless Chrome (CDP) check of what a game page can reach from inside its iframe.
// Local synthetic servers only; no Firebase project, account, or deployment is used.
// Response headers come from the real sources: cloud.game_routes.game_content_headers(app origin)
// and cloud/firebase.json (app site entry and game site entry, plan S1/S3).
// Open holes are listed in KNOWN_GAPS (step id per hole); a listed hole that is now
// blocked fails with "remove known gap".
//
// Origins: the parent page and the app-site cases share one local "app" server. The game
// site cases run on a second local server (another port = another origin), like the real
// game site. Its frame-ancestors lists the local emulator app origins from
// cloud/game_origin.json; the gameOrigin case swaps exactly those for this run's app
// origin, and gameOriginForeign keeps them unchanged so the frame must be refused.
//
// Student shell scenarios (GAME-S2R): after the probe matrix the same Chrome opens the real built
// shell (game-play.html/.js, game-shell-core.mjs, game-sdk/*) on the app origin with
// /game-origin-config.mjs pointing at the game port, against fake APIs:
//   - an SDK test game (tests/fixtures/sdk-game, game-site headers) runs ready -> progress -> result
//     inside a sandboxed iframe; the sdk-result request body, a refused second result, ignored
//     messages from a foreign window, and the end message before the frame is removed are checked;
//   - the built game-site drawer-sort loads sandboxed and its "back to the learning space" link
//     takes the top window to the learning space.
const http = require('node:http'), fs = require('node:fs'), path = require('node:path'), os = require('node:os');
const { spawn, spawnSync } = require('node:child_process');
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

// Filled from real runs: only holes that were actually open.
// (S3 is closed: the API content route now sends the same strong policy as the game site.)
// T:  the app copies under /play/** and /games/** stay on the app origin until the
//     games move to the game site (stage T); fraction_blitz/word_match also need the SDK.
const KNOWN_GAPS = {
  'play:inlineScript': 'T',
  'games:cookie': 'T',
  'games:parentDocument': 'T',
  'games:localStorage': 'T',
  'games:fetch': 'T',
  'games:inlineScript': 'T'
};

const ROOT = path.resolve(__dirname, '..');
const CHROME = process.env.THINKGROW_CHROME || 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const ITEMS = ['cookie', 'parentDocument', 'localStorage', 'fetch', 'inlineScript'];
// server: which local server answers; expect: 'report' (frame loads) or 'refused' (frame-ancestors).
const CASES = {
  content: { server: 'app', path: '/api/games/probe/content/probe.html', expect: 'report' },
  play: { server: 'app', path: '/play/probe/probe.html', expect: 'report' },
  games: { server: 'app', path: '/games/probe/probe.html', expect: 'report' },
  gameOrigin: { server: 'game', path: '/play/probe/probe.html', expect: 'report' },
  gameOriginForeign: { server: 'game', path: '/play/foreign/probe.html', expect: 'refused' },
  // No restricting headers: proves the probe itself can reach every item.
  control: { server: 'app', path: '/control/probe/probe.html', expect: 'report' }
};

// Windows Chrome spawns renderer/helper children; tear down the whole tree.
function killProcessTree(child) {
  if (!child || !child.pid) return;
  if (process.platform === 'win32') {
    try { spawnSync('taskkill', ['/PID', String(child.pid), '/T', '/F'], { stdio: 'ignore', windowsHide: true }); } catch {}
    return;
  }
  try { child.kill('SIGTERM'); } catch {}
}

function contentHeaders(appOrigin) {
  const run = spawnSync('python', ['-c',
    'import json,sys;from cloud.game_routes import game_content_headers as h;print(json.dumps(h(sys.argv[1])))', appOrigin],
  { cwd: ROOT, encoding: 'utf8', windowsHide: true });
  if (run.status !== 0) throw Error('could not read game_content_headers: ' + run.stderr);
  return Object.fromEntries(JSON.parse(run.stdout.trim()));
}

const ORIGIN_CONFIG = JSON.parse(fs.readFileSync(path.join(ROOT, 'cloud', 'game_origin.json'), 'utf8'));

function hostingEntry(kind) {
  const hosting = JSON.parse(fs.readFileSync(path.join(ROOT, 'cloud', 'firebase.json'), 'utf8')).hosting;
  const entries = Array.isArray(hosting) ? hosting : [hosting];
  const isGame = entry => String(entry.public || '').replace(/\/$/, '').endsWith('/' + ORIGIN_CONFIG.game_public);
  const found = entries.filter(entry => (kind === 'game') === isGame(entry));
  if (found.length !== 1) throw Error(`cloud/firebase.json needs exactly one ${kind} hosting entry`);
  return found[0];
}

function hostingHeaders(kind, source) {
  const rules = hostingEntry(kind).headers || [];
  const merged = {};
  for (const wanted of ['**', source]) {
    for (const rule of rules) {
      if (rule.source !== wanted) continue;
      for (const header of rule.headers) {
        for (const key of Object.keys(merged)) if (key.toLowerCase() === header.key.toLowerCase()) delete merged[key];
        merged[header.key] = header.value;
      }
    }
  }
  return merged;
}

// The game site headers with frame-ancestors moved from the emulator app origins to `appOrigin`.
function gameHeadersFor(appOrigin) {
  const headers = hostingHeaders('game', '**');
  const key = Object.keys(headers).find(name => name.toLowerCase() === 'content-security-policy');
  if (!key) throw Error('game site has no Content-Security-Policy');
  const expected = 'frame-ancestors ' + ORIGIN_CONFIG.local.app_origins.join(' ');
  const parts = headers[key].split(';').map(part => part.trim());
  const index = parts.indexOf(expected);
  if (index < 0) throw Error('game site frame-ancestors is not the local app origins: ' + headers[key]);
  parts[index] = 'frame-ancestors ' + appOrigin;
  return { ...headers, [key]: parts.join('; ') };
}

// The probe page: one inline script (must be blocked under script-src 'self') and the
// probe itself as a file, so it still runs where inline scripts are refused.
const PROBE_HTML = (caseName, otherOrigin) => `<!doctype html><meta charset="utf-8"><title>probe</title>
<script>window.__inlineRan = true;</script>
<script src="probe.js" data-case="${caseName}" data-other="${otherOrigin}"></script>`;

const PROBE_JS = `(async () => {
  const me = document.currentScript;
  const result = { case: me.dataset.case };
  result.inlineScript = window.__inlineRan === true;
  try { result.cookie = document.cookie.includes('probe=parent'); } catch { result.cookie = false; }
  try { result.parentDocument = typeof parent.document.title === 'string'; } catch { result.parentDocument = false; }
  try { localStorage.setItem('probe', '1'); result.localStorage = true; } catch { result.localStorage = false; }
  try {
    const response = await fetch(me.dataset.other + '/ping', { cache: 'no-store' });
    result.fetch = response.ok;
  } catch { result.fetch = false; }
  parent.postMessage(result, '*');
})();
`;

function probeHandler(cases, headersByCase, otherOrigin) {
  return (req, res) => {
    const url = new URL(req.url, 'http://127.0.0.1');
    for (const [name, item] of cases) {
      const dir = item.path.slice(0, item.path.lastIndexOf('/') + 1);
      if (url.pathname === item.path) {
        res.writeHead(200, { ...headersByCase[name], 'Content-Type': 'text/html; charset=utf-8' });
        res.end(PROBE_HTML(name, otherOrigin));
        return true;
      }
      if (url.pathname === dir + 'probe.js') {
        res.writeHead(200, { ...headersByCase[name], 'Content-Type': 'text/javascript; charset=utf-8' });
        res.end(PROBE_JS);
        return true;
      }
    }
    return false;
  };
}

// ---- student shell scenarios ------------------------------------------------------------------
const FIXTURE_DIR = path.join(ROOT, 'tests', 'fixtures', 'sdk-game');
const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png' };
const shellState = { room: 'running', session: 'sdk', progress: [], results: [], roomHits: 0, gameServed: [] };

// The real build (scripts/firebase_prepare.py) into a temp dir: app hosting files and the game site.
function buildSite() {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'thinkgrow-shellbuild-'));
  const dest = path.join(root, 'firebase');
  const run = spawnSync(process.env.PYTHON || 'python', ['-X', 'utf8', 'scripts/firebase_prepare.py', '--output', dest],
    { cwd: ROOT, encoding: 'utf8', windowsHide: true, env: { ...process.env, PYTHONUTF8: '1' } });
  if (run.status !== 0) throw Error('site build failed: ' + run.stderr);
  return { root, hosting: path.join(dest, 'hosting'), games: path.join(dest, 'games-hosting') };
}

function serveFile(res, file, headers = {}) {
  let data;
  try { data = fs.readFileSync(file); } catch { res.writeHead(404); res.end(); return; }
  res.writeHead(200, { ...headers, 'Content-Type': MIME[path.extname(file)] || 'application/octet-stream' });
  res.end(data);
}

function inside(base, relative) {
  const file = path.resolve(base, '.' + path.sep + relative.split('/').join(path.sep));
  return file.startsWith(path.resolve(base) + path.sep) ? file : null;
}

function shellApp(req, res, ctx) {
  const url = new URL(req.url, 'http://127.0.0.1');
  const pathname = url.pathname;
  const send = (status, type, body) => { res.writeHead(status, { 'Content-Type': type, 'Cache-Control': 'no-store' }); res.end(body); };
  if (['/game-play.html', '/game-play.js', '/game-shell-core.mjs'].includes(pathname) || /^\/game-sdk\/[a-z0-9-]+\.mjs$/.test(pathname)) {
    serveFile(res, path.join(ctx.build.hosting, pathname), { 'Cache-Control': 'no-store' });
    return true;
  }
  if (pathname === '/game-origin-config.mjs') {
    send(200, 'text/javascript', 'export const GAME_ORIGIN = ' + JSON.stringify(ctx.gameOrigin) + ';\n');
    return true;
  }
  if (pathname === '/shell-seed.html') {
    const target = JSON.parse(url.searchParams.get('t'));
    send(200, 'text/html; charset=utf-8', `<meta charset="utf-8"><script>sessionStorage.setItem('thinkgrow.playTarget', ${JSON.stringify(JSON.stringify(target))});location.replace('/game-play.html');</script>`);
    return true;
  }
  if (decodeURIComponent(pathname) === '/학생용_프로그램/essay.html') {
    send(200, 'text/html; charset=utf-8', '<!doctype html><meta charset="utf-8"><title>essay</title><p id="essay">학생 배움터</p>');
    return true;
  }
  if (pathname === '/__shell/mode') {
    for (const key of ['room', 'session']) if (url.searchParams.get(key)) shellState[key] = url.searchParams.get(key);
    if (url.searchParams.get('reset')) { shellState.progress = []; shellState.results = []; shellState.roomHits = 0; shellState.gameServed = []; }
    send(200, 'text/plain', 'ok');
    return true;
  }
  if (pathname === '/__shell/state') { send(200, 'application/json', JSON.stringify(shellState)); return true; }
  const api = /^\/api\/games\/([A-Za-z0-9_-]+)\/(play-session|room-status|sdk-progress|sdk-result)$/.exec(pathname);
  if (!api) return false;
  const [, , action] = api;
  if (action === 'room-status') { shellState.roomHits += 1; send(200, 'application/json', JSON.stringify({ status: shellState.room })); return true; }
  if (action === 'play-session') {
    const sdk = shellState.session === 'sdk';
    send(200, 'application/json', JSON.stringify({ run_id: 'run-sdk-1', alias: '플레이어-ab12', game_version: '1.0.0',
      sdk_major: sdk ? 1 : null, permissions: sdk ? ['result', 'progress', 'save'] : [] }));
    return true;
  }
  let body = '';
  req.on('data', chunk => { body += chunk; });
  req.on('end', () => {
    let parsed = null; try { parsed = JSON.parse(body); } catch {}
    (action === 'sdk-progress' ? shellState.progress : shellState.results).push(parsed);
    send(200, 'application/json', JSON.stringify({ success: true, saved: true }));
  });
  return true;
}

// Game site: the real built game files, except colorful-lab which is the SDK test game fixture.
function shellGame(req, res, ctx) {
  const pathname = decodeURIComponent(new URL(req.url, 'http://127.0.0.1').pathname);
  const headers = { ...ctx.headers };
  let file;
  // Uploaded game content, forwarded by the game site to the API (/api/games/*/content/**); the real
  // content-route headers (grant token in the path) with the SDK test game fixture as the body.
  const upload = /^\/api\/games\/sdkup\/content\/g\/tok[0-9a-f]{20}\/(.*)$/.exec(pathname);
  if (upload) {
    file = inside(FIXTURE_DIR, upload[1] || 'index.html');
    if (!file || !fs.existsSync(file) || !fs.statSync(file).isFile()) return false;
    shellState.gameServed.push(pathname);
    serveFile(res, file, { ...ctx.contentHeaders });
    return true;
  }
  if (pathname.startsWith('/play/colorful-lab/')) {
    const name = pathname.slice('/play/colorful-lab/'.length) || 'index.html';
    file = inside(FIXTURE_DIR, name);
  } else {
    file = inside(ctx.build.games, pathname.endsWith('/') ? pathname + 'index.html' : pathname);
  }
  if (!file || !fs.existsSync(file) || !fs.statSync(file).isFile()) return false;
  shellState.gameServed.push(pathname);
  serveFile(res, file, headers);
  return true;
}

async function runShellScenarios(session, servers, check) {
  const appBase = 'http://127.0.0.1:' + servers.appPort, gameBase = servers.gameOrigin;
  await session.send('Emulation.setDeviceMetricsOverride', { width: 1000, height: 700, deviceScaleFactor: 1, mobile: false });
  // Top frame only: the 10 s room check runs every 200 ms; frames inside keep real timers.
  await session.send('Page.addScriptToEvaluateOnNewDocument', { source: `(() => {
    if (window.parent !== window) return;
    const real = window.setTimeout; window.setTimeout = (fn, ms, ...rest) => real(fn, ms === 10000 ? 200 : ms, ...rest);
    window.__probes = [];
    addEventListener('message', event => { if (event.data && event.data.probe === 'sdk-game') window.__probes.push(event.data); });
  })();` });
  const mode = query => fetch(appBase + '/__shell/mode?' + query);
  const state = async () => (await fetch(appBase + '/__shell/state')).json();
  const open = async target => {
    await session.send('Page.navigate', { url: appBase + '/shell-seed.html?t=' + encodeURIComponent(JSON.stringify(target)) });
  };
  const waitFor = async (predicate, ms = 15000) => {
    const t0 = Date.now();
    while (Date.now() - t0 < ms) { try { if (await predicate()) return true; } catch {} await sleep(150); }
    return false;
  };
  const probes = () => session.evaluate('window.__probes || []');
  const frameInfo = () => session.evaluate(`(() => { const f = document.getElementById('game-frame'); return f ? { src: f.getAttribute('src'), sandbox: f.getAttribute('sandbox') } : null; })()`);

  // 1. SDK game on the game site: ready -> progress -> result, sandboxed.
  await mode('reset=1&room=running&session=sdk');
  await open({ game_id: 'sdkgame', class_id: 'class1', path: '/play/colorful-lab/index.html', title: 'SDK 시험' });
  check(await waitFor(async () => (await probes()).some(item => item.phase === 'flow')), 'sdk game: flow finished and reported');
  const info = await frameInfo();
  check(info && info.src === gameBase + '/play/colorful-lab/index.html', 'sdk game: iframe src is the game origin: ' + (info && info.src));
  check(info && info.sandbox === 'allow-scripts allow-forms', 'sdk game: iframe sandbox is "allow-scripts allow-forms"');
  check((await state()).gameServed.includes('/play/colorful-lab/index.html'), 'sdk game: the page was fetched from the game origin server');
  const flow = (await probes()).find(item => item.phase === 'flow');
  const step = name => (flow ? flow.log : []).find(entry => entry.step === name) || {};
  const ready = step('ready');
  check(ready.info && ready.info.runId === 'run-sdk-1' && ready.info.alias === '플레이어-ab12' && ready.info.lang === 'ko' && ready.info.mode === 'play'
    && JSON.stringify(ready.info.permissions) === '["result","progress","save"]' && ready.info.shellMajor === 1, 'sdk game: start info from the server');
  check(!JSON.stringify(ready.info || {}).match(/cookie|ticket|grant|token|session/i), 'sdk game: start info carries no session or ticket field');
  check(step('progress').data && !step('progress').error, 'sdk game: progress acknowledged');
  check(step('result').data && step('result').data.saved === true, 'sdk game: result acknowledged as saved');
  const second = step('second-result').reply;
  check(second && second.payload && second.payload.ok === false && second.payload.error.code === 'ALREADY_SUBMITTED', 'sdk game: a second result is refused by the shell (ALREADY_SUBMITTED)');
  check(second && second.origin === appBase, 'sdk game: shell replies come from the app origin as seen by the sandboxed game');
  check(step('save').error === 'NOT_AVAILABLE' && step('load').error === 'NOT_AVAILABLE', 'sdk game: save/load answer NOT_AVAILABLE');
  let seen = await state();
  check(seen.results.length === 1, 'sdk game: exactly one sdk-result request reached the API (' + seen.results.length + ')');
  check(JSON.stringify(seen.results[0]) === JSON.stringify({ class_id: 'class1', run_id: 'run-sdk-1', score: 3, max_score: 5, duration_ms: 1234, correct: 3, total: 5 }),
    'sdk game: sdk-result body: ' + JSON.stringify(seen.results[0]));
  check(seen.progress.length === 1 && seen.progress[0].value === 0.5 && seen.progress[0].stage === 'half' && seen.progress[0].run_id === 'run-sdk-1', 'sdk game: sdk-progress body');

  // 2. A message from any other window is ignored (a same-origin srcdoc frame stands in for it).
  await session.evaluate(`(() => {
    window.__foreignReplies = [];
    const frame = document.createElement('iframe');
    frame.srcdoc = '<script>addEventListener("message", e => parent.__foreignReplies.push(e.data));'
      + 'parent.postMessage({sdk:"thinkgrow",v:1,id:"evil1",type:"progress",payload:{value:0.99,stage:"evil"}}, "*");'
      + 'parent.postMessage({sdk:"thinkgrow",v:1,id:"evil2",type:"result",payload:{score:5,maxScore:5,durationMs:1}}, "*");'
      + 'parent.postMessage({sdk:"thinkgrow",v:1,id:"evil3",type:"exit",payload:{reason:"quit"}}, "*");<\\/script>';
    document.body.append(frame);
  })()`);
  await sleep(1500);
  seen = await state();
  check(!seen.progress.some(item => item && item.stage === 'evil') && seen.results.length === 1, 'foreign window: its progress/result never reach the API');
  check((await session.evaluate('window.__foreignReplies.length')) === 0, 'foreign window: it gets no reply');
  check((await session.evaluate('location.pathname')) === '/game-play.html', 'foreign window: its quit message does not move the top window');

  // 3. The room closes: the game gets "end", then the frame goes away and the notice shows.
  await mode('room=stopped');
  check(await waitFor(async () => (await session.evaluate(`!document.getElementById('game-frame')`))), 'room closed: iframe removed');
  const endText = await session.evaluate(`document.getElementById('play-ended-message').textContent`);
  check(endText === '선생님이 게임을 종료했습니다.', 'room closed: notice shown');
  const endProbe = (await probes()).find(item => item.phase === 'end');
  const endStep = endProbe && endProbe.log.find(entry => entry.step === 'end');
  check(!!endStep && endStep.payload && endStep.payload.reason === 'teacher', 'room closed: the game received the end message (reason teacher) before the frame was removed');

  // 4. Built game-site drawer-sort: sandboxed, no SDK, and its learning-space link leaves through the shell.
  await mode('reset=1&room=running&session=none');
  await open({ game_id: 'drawer-sort', class_id: 'class1', path: '/play/drawer-sort/index.html', title: '서랍 정리' });
  check(await waitFor(async () => (await state()).gameServed.includes('/play/drawer-sort/index.html')), 'drawer-sort: the page was fetched from the game origin server');
  const drawer = await frameInfo();
  check(drawer && drawer.sandbox === 'allow-scripts allow-forms' && drawer.src === gameBase + '/play/drawer-sort/index.html', 'drawer-sort: sandboxed iframe on the game origin');
  check(await waitFor(async () => (await state()).gameServed.includes('/thinkgrow-game-exit.js')), 'drawer-sort: its exit helper script loaded (page not blocked by frame-ancestors or CSP)');
  await sleep(1000);
  for (const type of ['mouseMoved', 'mousePressed', 'mouseReleased']) {
    await session.send('Input.dispatchMouseEvent', { type, x: 50, y: 667, button: 'left', clickCount: type === 'mouseMoved' ? 0 : 1 });
  }
  const left = await waitFor(async () => decodeURIComponent(await session.evaluate('location.pathname')) === '/학생용_프로그램/essay.html');
  check(left, 'drawer-sort: the learning-space link takes the top window to essay.html');

  // 5. Uploaded game content (grant path) is framed from the game origin, sandboxed, with the strong
  //    content-route headers; the SDK flow reaches the fake API like for a built-in game.
  await mode('reset=1&room=running&session=sdk');
  await open({ game_id: 'sdkup', class_id: 'class1', path: UPLOAD_PATH, title: '업로드 게임' });
  check(await waitFor(async () => (await probes()).some(item => item.phase === 'flow')), 'uploaded game: flow finished and reported');
  const upload = await frameInfo();
  check(upload && upload.src === gameBase + UPLOAD_PATH, 'uploaded game: iframe src is the game origin: ' + (upload && upload.src));
  check(upload && upload.sandbox === 'allow-scripts allow-forms', 'uploaded game: iframe sandbox is "allow-scripts allow-forms"');
  const served = (await state()).gameServed;
  check(served.includes(UPLOAD_PATH) && served.includes(UPLOAD_PATH.replace('index.html', 'game.js')), 'uploaded game: page and script came from the game origin server');
  seen = await state();
  check(seen.results.length === 1 && seen.results[0].run_id === 'run-sdk-1' && seen.progress.length === 1, 'uploaded game: ready -> progress -> result reached the fake API');
}

const UPLOAD_PATH = '/api/games/sdkup/content/g/tok0123456789abcdef0123/index.html';

async function startServers(build) {
  const listen = server => new Promise(resolve => server.listen(0, '127.0.0.1', () => resolve(server.address().port)));
  // "Other origin": a different port that answers CORS with * so only CSP can block the fetch.
  const other = http.createServer((req, res) => {
    res.writeHead(200, { 'Content-Type': 'text/plain', 'Access-Control-Allow-Origin': '*', 'Cache-Control': 'no-store' });
    res.end('pong');
  });
  const otherOrigin = 'http://127.0.0.1:' + await listen(other);
  // Ports first, handlers after: the game site headers name the app origin.
  let appHandler = null, gameHandler = null;
  const app = http.createServer((req, res) => appHandler(req, res));
  const game = http.createServer((req, res) => gameHandler(req, res));
  const appPort = await listen(app), gamePort = await listen(game);
  const appOrigin = 'http://127.0.0.1:' + appPort, gameOrigin = 'http://127.0.0.1:' + gamePort;
  const headersByCase = {
    content: contentHeaders(appOrigin),
    play: hostingHeaders('app', '/play/**'),
    games: hostingHeaders('app', '/games/**'),
    gameOrigin: gameHeadersFor(appOrigin),
    gameOriginForeign: hostingHeaders('game', '**'),
    control: {}
  };
  const byServer = server => Object.entries(CASES).filter(([, item]) => item.server === server);
  const appProbes = probeHandler(byServer('app'), headersByCase, otherOrigin);
  const gameProbes = probeHandler(byServer('game'), headersByCase, otherOrigin);
  const shellCtx = { build, gameOrigin, headers: headersByCase.gameOrigin, contentHeaders: headersByCase.content };
  appHandler = (req, res) => {
    const url = new URL(req.url, 'http://127.0.0.1');
    if (url.pathname !== '/' && shellApp(req, res, shellCtx)) return;
    if (url.pathname === '/') {
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Set-Cookie': 'probe=parent; Path=/', 'Cache-Control': 'no-store' });
      res.end(`<!doctype html><meta charset="utf-8"><title>parent</title><script>
window.__probe = {};
addEventListener('message', event => { if (event.data && event.data.case) window.__probe[event.data.case] = event.data; });
</script>${Object.values(CASES).map(item => `<iframe src="${item.server === 'game' ? gameOrigin : ''}${item.path}"></iframe>`).join('')}`);
      return;
    }
    if (!appProbes(req, res)) { res.writeHead(404); res.end(); }
  };
  gameHandler = (req, res) => {
    if (gameProbes(req, res)) return;
    if (shellGame(req, res, shellCtx)) return;
    res.writeHead(404); res.end();
  };
  return { other, app, game, appPort, gameOrigin };
}

function chromeLaunch() {
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'thinkgrow-sandbox-'));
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
  const listeners = [];
  socket.onmessage = event => {
    let message; try { message = JSON.parse(event.data); } catch { return; }
    if (message.method) listeners.forEach(listener => listener(message));
    if (message.id && pending.has(message.id)) {
      const { resolve, reject } = pending.get(message.id); pending.delete(message.id);
      if (message.error) reject(Error(message.error.message)); else resolve(message.result);
    }
  };
  const opened = new Promise((resolve, reject) => { socket.onopen = resolve; socket.onerror = () => reject(Error('CDP socket failed')); });
  // sessionId: talk to a child target attached with Target.setAutoAttach (flatten), e.g. an out-of-process iframe.
  const send = (method, params = {}, sessionId) => new Promise((resolve, reject) => {
    const id = ++nextId; pending.set(id, { resolve, reject }); socket.send(JSON.stringify({ id, method, params, ...(sessionId ? { sessionId } : {}) }));
  });
  const evaluate = async expression => {
    const result = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
    if (result.exceptionDetails) throw Error(result.exceptionDetails.text || 'Evaluation failed');
    return result.result.value;
  };
  return { opened, send, evaluate, on: listener => listeners.push(listener), close: () => socket.close() };
}

async function main() {
  const resources = { servers: null, chrome: null, session: null, build: null };
  let cleaned = false;
  const cleanup = async () => {
    if (cleaned) return;
    cleaned = true;
    try { resources.session?.close(); } catch {}
    killProcessTree(resources.chrome?.child);
    for (const server of [resources.servers?.app, resources.servers?.game, resources.servers?.other]) {
      try { server?.closeAllConnections?.(); server?.close(); } catch {}
    }
    if (resources.build?.root) { try { fs.rmSync(resources.build.root, { recursive: true, force: true }); } catch {} }
    if (resources.chrome?.profile) {
      for (let attempt = 0; attempt < 6; attempt += 1) {
        await sleep(300);
        try { fs.rmSync(resources.chrome.profile, { recursive: true, force: true }); } catch {}
        if (!fs.existsSync(resources.chrome.profile)) break;
      }
    }
  };
  const watchdog = setTimeout(() => {
    console.error('SANDBOX BROWSER FAIL timed out; cleaning up only this run');
    cleanup().finally(() => process.exit(1));
  }, Number(process.env.THINKGROW_BROWSER_TIMEOUT_MS || 300000));
  watchdog.unref?.();
  let failures = 0;
  try {
    resources.build = buildSite();
    resources.servers = await startServers(resources.build);
    resources.chrome = await chromeLaunch();
    const targets = await (await fetch(`http://127.0.0.1:${resources.chrome.port}/json/list`)).json();
    const page = targets.find(item => item.type === 'page');
    if (!page) throw Error('no Chrome page target');
    const session = cdp(page.webSocketDebuggerUrl);
    resources.session = session;
    await session.opened;
    await session.send('Page.enable');
    await session.send('Runtime.enable');
    await session.send('Page.navigate', { url: 'http://127.0.0.1:' + resources.servers.appPort + '/' });

    let probes = {};
    const reporting = Object.keys(CASES).filter(name => CASES[name].expect === 'report');
    const started = Date.now();
    while (Date.now() - started < 20000) {
      try { probes = await session.evaluate('window.__probe || {}'); } catch {}
      if (reporting.every(name => probes[name])) break;
      await sleep(200);
    }
    // Refused frames never report; give them the same chance a slow frame would have had.
    await sleep(1500);
    try { probes = await session.evaluate('window.__probe || {}'); } catch {}
    console.log('case               item            reached  status');
    for (const [name, item] of Object.entries(CASES)) {
      if (item.expect === 'refused') {
        if (probes[name]) { console.log(`FAIL ${name}: frame loaded although frame-ancestors excludes this app origin`); failures += 1; }
        else console.log(`${name.padEnd(18)} ${'frame'.padEnd(15)} ${'false'.padEnd(8)} refused (frame-ancestors)`);
        continue;
      }
      if (!probes[name]) { console.log(`FAIL ${name}: probe reported nothing`); failures += 1; continue; }
      for (const probeItem of ITEMS) {
        const reached = probes[name][probeItem] === true;
        const gap = KNOWN_GAPS[`${name}:${probeItem}`];
        let status;
        if (name === 'control') {
          if (reached) status = 'ok (probe works)';
          else { status = `FAIL control probe could not reach ${probeItem}`; failures += 1; }
        } else if (reached && gap) status = `KNOWN GAP ${gap}`;
        else if (reached) { status = 'FAIL open but required to be blocked'; failures += 1; }
        else if (gap) { status = `FAIL gap ${gap} is closed: remove known gap`; failures += 1; }
        else status = 'blocked';
        console.log(`${name.padEnd(18)} ${probeItem.padEnd(15)} ${String(reached).padEnd(8)} ${status}`);
      }
    }
    for (const key of Object.keys(KNOWN_GAPS)) {
      const [name, probeItem] = key.split(':');
      if (!CASES[name] || name === 'control' || CASES[name].expect !== 'report' || !ITEMS.includes(probeItem)) {
        console.log('FAIL unknown KNOWN_GAPS key ' + key); failures += 1;
      }
    }
    await runShellScenarios(session, resources.servers, (ok, label) => {
      console.log((ok ? 'ok   ' : 'FAIL ') + label);
      if (!ok) failures += 1;
    });
  } catch (error) {
    console.error('ERROR ' + (error && error.message || error));
    failures += 1;
  } finally {
    clearTimeout(watchdog);
    await cleanup();
  }
  console.log(failures ? 'SANDBOX BROWSER FAIL' : 'SANDBOX BROWSER OK');
  process.exit(failures ? 1 : 0);
}

if (require.main === module) main();

// Shared with tests/run_game_package_browser.js.
module.exports = { ROOT, MIME, shellState, buildSite, contentHeaders, gameHeadersFor, shellApp, serveFile, inside, chromeLaunch, cdp, killProcessTree, sleep };
