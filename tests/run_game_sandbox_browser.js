'use strict';
// Headless Chrome (CDP) check of what a game page can reach from inside its iframe.
// Local synthetic servers only; no Firebase project, account, or deployment is used.
// Response headers come from the real sources: cloud.game_routes.GAME_CONTENT_HEADERS
// and cloud/firebase.json (app site entry and game site entry, plan S1/S3).
// Open holes are listed in KNOWN_GAPS (step id per hole); a listed hole that is now
// blocked fails with "remove known gap".
//
// Origins: the parent page and the app-site cases share one local "app" server. The game
// site cases run on a second local server (another port = another origin), like the real
// game site. Its frame-ancestors lists the local emulator app origins from
// cloud/game_origin.json; the gameOrigin case swaps exactly those for this run's app
// origin, and gameOriginForeign keeps them unchanged so the frame must be refused.
const http = require('node:http'), fs = require('node:fs'), path = require('node:path'), os = require('node:os');
const { spawn, spawnSync } = require('node:child_process');
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

// Filled from real runs: only holes that were actually open.
// S3: the API content route (cloud/game_routes.py GAME_CONTENT_HEADERS) has no
//     connect-src/script-src yet; that file belongs to the content-route work.
// T:  the app copies under /play/** and /games/** stay on the app origin until the
//     games move to the game site (stage T); fraction_blitz/word_match also need the SDK.
const KNOWN_GAPS = {
  'content:fetch': 'S3',
  'content:inlineScript': 'S3',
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

function contentHeaders() {
  const run = spawnSync('python', ['-c',
    'import json;from cloud.game_routes import GAME_CONTENT_HEADERS as h;print(json.dumps(h))'],
  { cwd: ROOT, encoding: 'utf8', windowsHide: true });
  if (run.status !== 0) throw Error('could not read GAME_CONTENT_HEADERS: ' + run.stderr);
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

async function startServers() {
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
    content: contentHeaders(),
    play: hostingHeaders('app', '/play/**'),
    games: hostingHeaders('app', '/games/**'),
    gameOrigin: gameHeadersFor(appOrigin),
    gameOriginForeign: hostingHeaders('game', '**'),
    control: {}
  };
  const byServer = server => Object.entries(CASES).filter(([, item]) => item.server === server);
  const appProbes = probeHandler(byServer('app'), headersByCase, otherOrigin);
  const gameProbes = probeHandler(byServer('game'), headersByCase, otherOrigin);
  appHandler = (req, res) => {
    const url = new URL(req.url, 'http://127.0.0.1');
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
  gameHandler = (req, res) => { if (!gameProbes(req, res)) { res.writeHead(404); res.end(); } };
  return { other, app, game, appPort };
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

(async () => {
  const resources = { servers: null, chrome: null, session: null };
  let cleaned = false;
  const cleanup = async () => {
    if (cleaned) return;
    cleaned = true;
    try { resources.session?.close(); } catch {}
    killProcessTree(resources.chrome?.child);
    for (const server of [resources.servers?.app, resources.servers?.game, resources.servers?.other]) {
      try { server?.closeAllConnections?.(); server?.close(); } catch {}
    }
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
  }, Number(process.env.THINKGROW_BROWSER_TIMEOUT_MS || 120000));
  watchdog.unref?.();
  let failures = 0;
  try {
    resources.servers = await startServers();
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
  } catch (error) {
    console.error('ERROR ' + (error && error.message || error));
    failures += 1;
  } finally {
    clearTimeout(watchdog);
    await cleanup();
  }
  console.log(failures ? 'SANDBOX BROWSER FAIL' : 'SANDBOX BROWSER OK');
  process.exit(failures ? 1 : 0);
})();
