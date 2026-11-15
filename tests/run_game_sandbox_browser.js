'use strict';
// Headless Chrome (CDP) check of what a game page can reach from inside its iframe.
// Local synthetic servers only; no Firebase project, account, or deployment is used.
// Response headers come from the real sources: cloud.game_routes.GAME_CONTENT_HEADERS
// and cloud/firebase.json. Open holes are listed in KNOWN_GAPS (step id per hole);
// a listed hole that is now blocked fails with "remove known gap".
// If a game origin is split from the app origin (S1+), update this script with it.
const http = require('node:http'), fs = require('node:fs'), path = require('node:path'), os = require('node:os');
const { spawn, spawnSync } = require('node:child_process');
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

// Filled from the first real run: only holes that were actually open.
const KNOWN_GAPS = {
  'content:fetch': 'S3',
  'games:cookie': 'S1',
  'games:parentDocument': 'S1',
  'games:localStorage': 'S1',
  'games:fetch': 'S1'
};

const ROOT = path.resolve(__dirname, '..');
const CHROME = process.env.THINKGROW_CHROME || 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const ITEMS = ['cookie', 'parentDocument', 'localStorage', 'fetch'];
const CASES = {
  content: '/api/games/probe/content/probe.html',
  play: '/play/probe/probe.html',
  games: '/games/probe/probe.html',
  // No restricting headers: proves the probe itself can reach every item.
  control: '/control/probe/probe.html'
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

function hostingHeaders(source) {
  const rules = JSON.parse(fs.readFileSync(path.join(ROOT, 'cloud', 'firebase.json'), 'utf8')).hosting.headers;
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

// The probe runs inside the game iframe and reports what it could reach.
const PROBE_HTML = (caseName, otherOrigin) => `<!doctype html><meta charset="utf-8"><title>probe</title>
<script>
(async () => {
  const result = { case: ${JSON.stringify(caseName)} };
  try { result.cookie = document.cookie.includes('probe=parent'); } catch { result.cookie = false; }
  try { result.parentDocument = typeof parent.document.title === 'string'; } catch { result.parentDocument = false; }
  try { localStorage.setItem('probe', '1'); result.localStorage = true; } catch { result.localStorage = false; }
  try {
    const response = await fetch(${JSON.stringify(otherOrigin + '/ping')}, { cache: 'no-store' });
    result.fetch = response.ok;
  } catch { result.fetch = false; }
  parent.postMessage(result, '*');
})();
</script>`;

function startServers(headersByCase) {
  const listen = server => new Promise(resolve => server.listen(0, '127.0.0.1', () => resolve(server.address().port)));
  // "Other origin": a different port that answers CORS with * so only CSP can block the fetch.
  const other = http.createServer((req, res) => {
    res.writeHead(200, { 'Content-Type': 'text/plain', 'Access-Control-Allow-Origin': '*', 'Cache-Control': 'no-store' });
    res.end('pong');
  });
  return listen(other).then(otherPort => {
    const otherOrigin = 'http://127.0.0.1:' + otherPort;
    const parent = http.createServer((req, res) => {
      const url = new URL(req.url, 'http://127.0.0.1');
      if (url.pathname === '/') {
        res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Set-Cookie': 'probe=parent; Path=/', 'Cache-Control': 'no-store' });
        res.end(`<!doctype html><meta charset="utf-8"><title>parent</title><script>
window.__probe = {};
addEventListener('message', event => { if (event.data && event.data.case) window.__probe[event.data.case] = event.data; });
</script>${Object.entries(CASES).map(([name, p]) => `<iframe src="${p}"></iframe>`).join('')}`);
        return;
      }
      for (const [name, p] of Object.entries(CASES)) {
        if (url.pathname === p) {
          res.writeHead(200, { ...headersByCase[name], 'Content-Type': 'text/html; charset=utf-8' });
          res.end(PROBE_HTML(name, otherOrigin));
          return;
        }
      }
      res.writeHead(404); res.end();
    });
    return listen(parent).then(parentPort => ({ other, parent, parentPort }));
  });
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
    for (const server of [resources.servers?.parent, resources.servers?.other]) {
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
    resources.servers = await startServers({
      content: contentHeaders(),
      play: hostingHeaders('/play/**'),
      games: hostingHeaders('/games/**'),
      control: {}
    });
    resources.chrome = await chromeLaunch();
    const targets = await (await fetch(`http://127.0.0.1:${resources.chrome.port}/json/list`)).json();
    const page = targets.find(item => item.type === 'page');
    if (!page) throw Error('no Chrome page target');
    const session = cdp(page.webSocketDebuggerUrl);
    resources.session = session;
    await session.opened;
    await session.send('Page.enable');
    await session.send('Runtime.enable');
    await session.send('Page.navigate', { url: 'http://127.0.0.1:' + resources.servers.parentPort + '/' });

    let probes = {};
    const started = Date.now();
    while (Date.now() - started < 20000) {
      try { probes = await session.evaluate('window.__probe || {}'); } catch {}
      if (Object.keys(CASES).every(name => probes[name])) break;
      await sleep(200);
    }
    console.log('case     item            reached  status');
    for (const name of Object.keys(CASES)) {
      if (!probes[name]) { console.log(`FAIL ${name}: probe reported nothing`); failures += 1; continue; }
      for (const item of ITEMS) {
        const reached = probes[name][item] === true;
        const gap = KNOWN_GAPS[`${name}:${item}`];
        let status;
        if (name === 'control') {
          if (reached) status = 'ok (probe works)';
          else { status = `FAIL control probe could not reach ${item}`; failures += 1; }
        } else if (reached && gap) status = `KNOWN GAP ${gap}`;
        else if (reached) { status = 'FAIL open but required to be blocked'; failures += 1; }
        else if (gap) { status = `FAIL gap ${gap} is closed: remove known gap`; failures += 1; }
        else status = 'blocked';
        console.log(`${name.padEnd(8)} ${item.padEnd(15)} ${String(reached).padEnd(8)} ${status}`);
      }
    }
    for (const key of Object.keys(KNOWN_GAPS)) {
      const [name, item] = key.split(':');
      if (!CASES[name] || name === 'control' || !ITEMS.includes(item)) { console.log('FAIL unknown KNOWN_GAPS key ' + key); failures += 1; }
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
