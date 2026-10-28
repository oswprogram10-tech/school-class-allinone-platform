'use strict';
/* Real Edge check for B09: reload the built student app while the network is
 * offline and confirm the service-worker app shell still starts and opens the
 * synthetic offline course. Uses a loopback server, a temporary Edge profile
 * and synthetic IndexedDB data only.
 *
 * Run: node tests/run_edge_offline_service_worker.js
 * Optional: EDGE_PATH=<path to msedge.exe>
 */
const { spawn, spawnSync } = require('node:child_process');
const fs = require('node:fs');
const http = require('node:http');
const net = require('node:net');
const os = require('node:os');
const path = require('node:path');
const assert = require('node:assert/strict');

const ROOT = path.resolve(__dirname, '..');
const OUTPUT = path.join(ROOT, 'dist', 'verify-edge-sw-' + Date.now());
const PROFILE = fs.mkdtempSync(path.join(os.tmpdir(), 'thinkgrow-edge-sw-'));
const TYPES = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8', '.svg': 'image/svg+xml',
  '.png': 'image/png', '.jpg': 'image/jpeg', '.webp': 'image/webp',
  '.woff': 'font/woff', '.woff2': 'font/woff2', '.wasm': 'application/wasm',
};

function edgePath() {
  const candidates = [
    process.env.EDGE_PATH,
    'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
    'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
    process.env.LOCALAPPDATA && path.join(process.env.LOCALAPPDATA, 'Microsoft\\Edge\\Application\\msedge.exe'),
  ].filter(Boolean);
  const found = candidates.find(candidate => fs.existsSync(candidate));
  if (!found) throw new Error('Microsoft Edge was not found; set EDGE_PATH.');
  return found;
}

function freePort() {
  return new Promise((resolve, reject) => {
    const server = net.createServer();
    server.on('error', reject);
    server.listen(0, '127.0.0.1', () => {
      const { port } = server.address();
      server.close(() => resolve(port));
    });
  });
}

function sleep(ms) { return new Promise(resolve => setTimeout(resolve, ms)); }

async function waitFor(check, { timeout = 20000, interval = 150, label = 'condition' } = {}) {
  const started = Date.now();
  let lastError;
  while (Date.now() - started < timeout) {
    try {
      const value = await check();
      if (value) return value;
    } catch (error) {
      lastError = error;
    }
    await sleep(interval);
  }
  throw new Error('Timed out waiting for ' + label + (lastError ? ': ' + lastError.message : ''));
}

class Cdp {
  constructor(socket) {
    this.socket = socket;
    this.nextId = 0;
    this.pending = new Map();
    this.handlers = new Map();
    socket.onmessage = event => {
      const message = JSON.parse(event.data);
      if (message.id && this.pending.has(message.id)) {
        const { resolve, reject } = this.pending.get(message.id);
        this.pending.delete(message.id);
        if (message.error) reject(new Error(message.error.message));
        else resolve(message.result);
        return;
      }
      if (message.method) (this.handlers.get(message.method) || []).forEach(handler => handler(message.params));
    };
  }

  static connect(url) {
    return new Promise((resolve, reject) => {
      const socket = new WebSocket(url);
      socket.onopen = () => resolve(new Cdp(socket));
      socket.onerror = () => reject(new Error('Could not connect to the Edge DevTools endpoint'));
    });
  }

  send(method, params = {}) {
    const id = ++this.nextId;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.socket.send(JSON.stringify({ id, method, params }));
    });
  }

  on(method, handler) {
    if (!this.handlers.has(method)) this.handlers.set(method, []);
    this.handlers.get(method).push(handler);
    return () => this.handlers.set(method, (this.handlers.get(method) || []).filter(item => item !== handler));
  }

  waitEvent(method, timeout = 20000) {
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => { off(); reject(new Error('Timed out waiting for ' + method)); }, timeout);
      const off = this.on(method, params => { clearTimeout(timer); off(); resolve(params); });
    });
  }

  close() { try { this.socket.close(); } catch (error) { /* already closed */ } }
}

const syntheticOffering = {
  id: 'offer_edge_1', title: '가상 오프라인 수업', subject: '과학', grade_band: '3~4학년군',
  overview: '합성 수업', class_id: 'class_edge_1', template_revision: 1,
  published_at: '2026-10-27T00:00:00Z',
  units: [{
    id: 'unit_edge_1', title: '가상 단원',
    sessions: [{
      id: 'session_edge_1', title: '가상 차시', goal: '가상 목표',
      items: [
        {
          kind: 'assignment', assignment_id: 'assign_edge_1', label: '가상 과제',
          assignment_status: { submission_status: 'draft', grading_status: 'ungraded', state: 'active', due_at: '2099-12-31T00:00:00Z' },
        },
        { kind: 'material', standard_id: 'std_edge_1', code: 'S1', body: '가상 자료', artifact_status: 'ready' },
      ],
    }],
  }],
};
const syntheticAssignments = {
  assign_edge_1: {
    assignment: {
      id: 'assign_edge_1', problem_id: 'prob_edge_1', class_id: 'class_edge_1',
      starts_at: '2026-10-01T00:00:00Z', due_at: '2099-12-31T00:00:00Z',
      allow_late: false, status: 'published', state: 'active',
    },
    problem: {
      id: 'prob_edge_1', title: '가상 문제', subject: '과학', body: '가상 답안을 쓰세요.',
      question_type: 'essay', char_limit: 500,
    },
    answer: null, version: null, result: null, history: [],
  },
};

async function main() {
  const edge = edgePath();
  const build = spawnSync('python', ['scripts/firebase_prepare.py', '--output', OUTPUT], {
    cwd: ROOT, encoding: 'utf8',
  });
  if (build.status !== 0) throw new Error('Hosting build failed: ' + (build.stderr || build.stdout));

  const hosting = path.join(OUTPUT, 'hosting');
  const requests = [];
  const server = http.createServer((request, response) => {
    const url = new URL(request.url, 'http://127.0.0.1');
    requests.push({ path: url.pathname, online: true, at: Date.now() });
    if (url.pathname.startsWith('/api/')) {
      response.writeHead(401, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
      response.end('{"error":"synthetic check"}');
      return;
    }
    let pathname;
    try { pathname = decodeURIComponent(url.pathname); } catch (error) { response.writeHead(400); response.end(); return; }
    let file = path.join(hosting, pathname.replace(/^\/+/, ''));
    if (pathname.endsWith('/')) file = path.join(file, 'index.html');
    if (file !== hosting && !file.startsWith(hosting + path.sep)) {
      response.writeHead(403); response.end(); return;
    }
    fs.readFile(file, (error, data) => {
      if (error) { response.writeHead(404, { 'Content-Type': 'text/plain' }); response.end('not found'); return; }
      response.writeHead(200, {
        'Content-Type': TYPES[path.extname(file).toLowerCase()] || 'application/octet-stream',
        'Cache-Control': 'no-cache',
        'X-Content-Type-Options': 'nosniff',
      });
      response.end(data);
    });
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const port = server.address().port;
  const origin = 'http://127.0.0.1:' + port;
  const appUrl = origin + '/학생용_프로그램/essay.html';

  const debugPort = await freePort();
  const browser = spawn(edge, [
    '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
    '--no-proxy-server', '--disable-extensions',
    '--remote-debugging-port=' + debugPort, '--user-data-dir=' + PROFILE, 'about:blank',
  ], { stdio: 'ignore' });

  let cdp = null;
  try {
    const target = await waitFor(async () => {
      const response = await fetch('http://127.0.0.1:' + debugPort + '/json/list');
      const targets = await response.json();
      return targets.find(item => item.type === 'page' && item.webSocketDebuggerUrl);
    }, { label: 'the Edge page target' });
    cdp = await Cdp.connect(target.webSocketDebuggerUrl);
    await cdp.send('Page.enable');
    await cdp.send('Runtime.enable');
    await cdp.send('Network.enable');

    const evaluate = async (expression, awaitPromise = true) => {
      const result = await cdp.send('Runtime.evaluate', { expression, awaitPromise, returnByValue: true });
      if (result.exceptionDetails) {
        const detail = result.exceptionDetails.exception?.description || result.exceptionDetails.text;
        throw new Error('Page evaluation failed: ' + detail);
      }
      return result.result.value;
    };
    const isAppLoaded = async () => {
      try { return await evaluate("!!document.getElementById('workspace')"); } catch (error) { return false; }
    };

    const loaded = cdp.waitEvent('Page.loadEventFired');
    const navigation = await cdp.send('Page.navigate', { url: appUrl });
    if (navigation.errorText) throw new Error('Initial navigation failed: ' + navigation.errorText);
    await loaded;
    assert.equal(await isAppLoaded(), true, 'the online student app must load');

    const registration = await waitFor(async () => {
      return evaluate(`navigator.serviceWorker.ready.then(ready => ({
        active: !!ready.active,
        scope: ready.scope,
        controller: !!navigator.serviceWorker.controller,
        registrations: 1
      }))`);
    }, { label: 'the student service worker' });
    assert.equal(registration.active, true);

    const seeded = await evaluate(`(async () => {
      await EssayOffline.unlock(
        { id: 'student_edge_1', name: '가상 학생', login: 'edge-student', role: 'student' },
        '${Buffer.from('0123456789abcdef0123456789abcdef').toString('base64')}'
      );
      await EssayOffline.prepareCourse(
        ${JSON.stringify(syntheticOffering)},
        ${JSON.stringify(syntheticAssignments)},
        [],
        []
      );
      return (await EssayOffline.courseSummaries()).map(row => ({ id: row.id, title: row.title }));
    })()`);
    assert.deepEqual(seeded.map(row => row.title), ['가상 오프라인 수업']);

    // One online reload puts the page under the worker's control from the very
    // first request, matching a returning student.
    let onlineReload = cdp.waitEvent('Page.loadEventFired');
    await cdp.send('Page.reload', { ignoreCache: false });
    await onlineReload;
    await waitFor(isAppLoaded, { label: 'the online reload', timeout: 20000 });
    await waitFor(
      () => evaluate('navigator.serviceWorker.ready.then(() => !!navigator.serviceWorker.controller)'),
      { label: 'the service worker controller' },
    );

    const onlineRequestCount = requests.length;
    await cdp.send('Network.emulateNetworkConditions', {
      offline: true, latency: 0, downloadThroughput: 0, uploadThroughput: 0,
    });
    // CDP offline emulation does not reach the service worker process, so close
    // the loopback origin as well. Then neither the page nor the worker can
    // fetch the shell; only Cache Storage can answer.
    await new Promise(resolve => { server.close(() => resolve()); server.closeAllConnections?.(); });
    await sleep(300);

    // The decisive step: a real browser reload with no reachable origin.
    const offlineReload = cdp.waitEvent('Page.loadEventFired', 25000);
    await cdp.send('Page.reload', { ignoreCache: false });
    await offlineReload.catch(() => undefined);
    await waitFor(isAppLoaded, { label: 'the offline app shell', timeout: 25000 });

    const state = await waitFor(async () => {
      const snapshot = await evaluate(`(() => {
        const workspace = document.getElementById('workspace');
        const notice = document.getElementById('notice');
        return {
          title: document.title,
          role: document.body?.dataset?.role || '',
          text: workspace ? workspace.innerText : '',
          notice: notice ? notice.innerText : '',
          online: navigator.onLine,
          controlled: !!navigator.serviceWorker.controller,
        };
      })()`);
      return snapshot && snapshot.text.includes('가상 오프라인 수업') ? snapshot : null;
    }, { label: 'the offline course list', timeout: 25000 });

    assert.equal(state.role, 'student');
    assert.match(state.title, /생각쑥쑥/);
    assert.equal(state.online, false, 'the browser must really be offline');
    assert.equal(state.controlled, true, 'the reload must be served by the service worker');
    assert.match(state.text, /오프라인 모드입니다/);
    assert.match(state.text, /가상 오프라인 수업/);
    assert.doesNotMatch(state.text, /ERR_INTERNET_DISCONNECTED/);
    // Nothing may have reached the server after the network was turned off.
    const offlineRequests = requests.slice(onlineRequestCount).map(item => item.path);
    assert.deepEqual(offlineRequests, [], 'offline reload must not hit the network');

    const result = {
      code: 'pass',
      browser: 'Microsoft Edge headless',
      offlineReload: 'pass',
      serviceWorker: { active: registration.active, scope: registration.scope, controlled: state.controlled },
      cachedShell: await evaluate('caches.keys()'),
      seededCourses: seeded,
      offlineView: { title: state.title, notice: state.notice, workspaceHasCourse: state.text.includes('가상 오프라인 수업') },
      networkRequestsDuringOfflineReload: requests.length - onlineRequestCount,
    };

    // Negative control: the same offline reload must fail when the worker is
    // unregistered and its cache is gone. This is the behaviour the review
    // reported before the app shell existed.
    await new Promise((resolve, reject) => {
      server.once('error', reject);
      server.listen(port, '127.0.0.1', resolve);
    });
    await cdp.send('Network.emulateNetworkConditions', {
      offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: -1,
    });
    const backOnline = cdp.waitEvent('Page.loadEventFired');
    await cdp.send('Page.reload', { ignoreCache: false });
    await backOnline;
    await waitFor(isAppLoaded, { label: 'the online reload before the control', timeout: 20000 });
    const cleared = await evaluate(`(async () => {
      const registrations = await navigator.serviceWorker.getRegistrations();
      await Promise.all(registrations.map(registration => registration.unregister()));
      const keys = await caches.keys();
      await Promise.all(keys.map(key => caches.delete(key)));
      return { registrations: (await navigator.serviceWorker.getRegistrations()).length, caches: (await caches.keys()).length };
    })()`);
    assert.deepEqual(cleared, { registrations: 0, caches: 0 });

    await cdp.send('Network.emulateNetworkConditions', {
      offline: true, latency: 0, downloadThroughput: 0, uploadThroughput: 0,
    });
    await new Promise(resolve => { server.close(() => resolve()); server.closeAllConnections?.(); });
    const controlReload = cdp.waitEvent('Page.loadEventFired', 25000);
    await cdp.send('Page.reload', { ignoreCache: false });
    await controlReload.catch(() => undefined);
    await sleep(1500);
    const control = await evaluate("({ hasWorkspace: !!document.getElementById('workspace') })")
      .catch(() => ({ hasWorkspace: false }));
    assert.equal(control.hasWorkspace, false, 'without the service worker the offline reload must fail');
    result.controlWithoutServiceWorker = 'offline reload fails as expected';

    const outIndex = process.argv.indexOf('--out');
    if (outIndex >= 0 && process.argv[outIndex + 1]) {
      fs.writeFileSync(process.argv[outIndex + 1], JSON.stringify(result, null, 2) + '\n', 'utf8');
    }
    console.log(JSON.stringify(result, null, 2));
  } finally {
    try { await cdp?.send('Network.emulateNetworkConditions', { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: -1 }); } catch (error) { /* closing */ }
    cdp?.close();
    try {
      spawnSync('taskkill', ['/PID', String(browser.pid), '/T', '/F'], { stdio: 'ignore' });
    } catch (error) { /* already gone */ }
    browser.kill();
    await Promise.race([new Promise(resolve => browser.once('exit', resolve)), sleep(3000)]);
    await new Promise(resolve => server.close(resolve));
    // Edge can hold its profile briefly after exit; cleanup must not hide the
    // test result.
    for (const target of [PROFILE, OUTPUT]) {
      for (let attempt = 0; attempt < 6; attempt += 1) {
        try { fs.rmSync(target, { recursive: true, force: true }); break; }
        catch (error) { await sleep(1000); }
      }
    }
  }
}

main().catch(error => {
  console.error(JSON.stringify({ code: 'fail', message: error.message, stack: error.stack }, null, 2));
  process.exitCode = 1;
});
