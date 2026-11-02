'use strict';
// Shared Chrome/CDP + synthetic gateway harness for phase-2 engine checks.
// No Playwright, no real accounts, no Firebase, no network beyond loopback.
const http = require('node:http');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawn, spawnSync } = require('node:child_process');
const crypto = require('node:crypto');
const { createGateway } = require('../cloud/games_runtime');

const ROOT = path.resolve(__dirname, '..');
const CHROME = process.env.THINKGROW_CHROME || 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

function killProcessTree(child) {
  if (!child || !child.pid) return;
  if (process.platform === 'win32') {
    try { spawnSync('taskkill', ['/PID', String(child.pid), '/T', '/F'], { stdio: 'ignore', windowsHide: true }); } catch {}
    return;
  }
  try { child.kill('SIGTERM'); } catch {}
}

function listen(server) {
  return new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', () => resolve(server.address().port));
  });
}

function freePort() {
  return new Promise((resolve, reject) => {
    const probe = http.createServer();
    probe.once('error', reject);
    probe.listen(0, '127.0.0.1', () => {
      const port = probe.address().port;
      probe.close(error => error ? reject(error) : resolve(port));
    });
  });
}

// The synthetic backend is deliberately the only identity/lease authority.
// Sessions are opaque strings issued by exchange(); no real token is involved.
function createSyntheticBackend(options = {}) {
  const secret = options.secret || 'phase2-synthetic-bridge-secret';
  const checkpoints = new Map();
  const sessions = new Map();
  const add = (session, value) => sessions.set(session, value);
  add('teacher-session', { role: 'teacher', actor_id: 'synthetic-teacher', display_name: '합성 교사', class_id: options.classId || 'synthetic-class-a' });
  add('student-session', { role: 'student', actor_id: 'synthetic-pupil', display_name: '합성 학생', class_id: options.classId || 'synthetic-class-a' });
  add('other-teacher-session', { role: 'teacher', actor_id: 'synthetic-other-teacher', display_name: '합성 다른교사', class_id: 'synthetic-class-b' });
  add('other-student-session', { role: 'student', actor_id: 'synthetic-other-pupil', display_name: '합성 다른학생', class_id: 'synthetic-class-b' });
  const calls = [];
  const server = http.createServer(async (req, res) => {
    const send = (status, value) => {
      res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
      res.end(JSON.stringify(value));
    };
    try {
      if (!req.url.startsWith('/internal/engines/')) return send(404, { error: 'not found' });
      if (req.headers.authorization !== 'Bearer ' + secret) return send(401, { error: 'bad bridge secret' });
      let raw = '';
      for await (const chunk of req) raw += chunk;
      const payload = raw ? JSON.parse(raw) : {};
      const action = req.url.split('/').pop();
      calls.push({ action, payload });
      if (action === 'exchange') {
        const value = sessions.get(String(payload.token || ''));
        if (!value) return send(401, { error: 'invalid synthetic token' });
        const entry = options.entries?.[value.role] || (value.role === 'teacher' ? '/teacher/' : '/student/');
        return send(200, { session: payload.token, game_id: options.gameId || 'alley8',
          class_id: value.class_id, entry, room_code: options.roomCode || '4321' });
      }
      if (action === 'authorize') {
        const value = sessions.get(String(payload.session || ''));
        if (!value) return send(401, { error: 'session expired' });
        return send(200, { game_id: payload.game_id, class_id: value.class_id, room_code: options.roomCode || '4321', run_id: value.run_id || 'synthetic-run',
          role: value.role, actor_id: value.actor_id, display_name: value.display_name });
      }
      if (action === 'lease') {
        return send(200, { fence: 1, run_id: payload.run_id, engine_revision: payload.engine_revision, state: payload.load ? checkpoints.get(payload.game_id + ':' + payload.class_id + ':' + payload.run_id + ':' + payload.engine_revision) || null : null });
      }
      if (action === 'renew_lease') return send(200, {fence: 1});
      if (action === 'checkpoint') {
        checkpoints.set(payload.game_id + ':' + payload.class_id + ':' + payload.run_id + ':' + payload.engine_revision, payload.state);
        return send(200, { saved: true });
      }
      return send(404, { error: 'unknown bridge action' });
    } catch (error) {
      send(500, { error: error.message });
    }
  });
  return { server, secret, sessions, checkpoints, calls, addSession: add };
}

async function startHostingMock() {
  const server = http.createServer((req, res) => {
    const url = new URL(req.url, 'http://127.0.0.1');
    if (url.pathname === '/game-entry.html') {
      const token = url.searchParams.get('token') || '';
      const native = url.searchParams.get('native_query') || '';
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' });
      res.end('<!doctype html><meta charset="utf-8"><title>합성 게임 입장</title><body data-page="hosting-entry">' +
        '<form id="entry" method="post" action="' + url.searchParams.get('target') + '/engine-launch">' +
        '<input type="hidden" name="token" value="' + token.replace(/&/g, '&amp;').replace(/"/g, '&quot;') + '">' +
        '<input type="hidden" name="native_query" value="' + native.replace(/&/g, '&amp;').replace(/"/g, '&quot;') + '">' +
        '<button id="enter" type="submit">게임 입장</button></form>' +
        '<script>document.getElementById("entry").submit();</script></body>');
      return;
    }
    if (url.pathname === '/cloud-games.html') {
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' });
      res.end('<!doctype html><meta charset="utf-8"><title>게임 관제실</title><body data-page="teacher-console"><h1>게임 관제실</h1></body>');
      return;
    }
    if (decodeURIComponent(url.pathname) === '/학생용_프로그램/essay.html') {
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' });
      res.end('<!doctype html><meta charset="utf-8"><title>학생 배움터</title><body data-page="student-hub"><h1>학생 배움터</h1></body>');
      return;
    }
    res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
    res.end('not found');
  });
  const port = await listen(server);
  return { server, port, origin: 'http://127.0.0.1:' + port };
}

async function startGateway(options) {
  const origin = 'http://127.0.0.1:' + await freePort();
  const hostingOrigin = options.hostingOrigin || 'https://synthetic-school.invalid';
  const env = options.maxEngines === undefined ? process.env.THINKGROW_MAX_GAME_ENGINES : String(options.maxEngines);
  const previous = process.env.THINKGROW_MAX_GAME_ENGINES;
  if (env === undefined) delete process.env.THINKGROW_MAX_GAME_ENGINES;
  else process.env.THINKGROW_MAX_GAME_ENGINES = env;
  const gateway = createGateway({ backendPort: options.backendPort, secret: options.secret, origin, hostingOrigin });
  if (previous === undefined) delete process.env.THINKGROW_MAX_GAME_ENGINES;
  else process.env.THINKGROW_MAX_GAME_ENGINES = previous;
  await new Promise((resolve, reject) => {
    gateway.server.once('error', reject);
    gateway.server.listen(new URL(origin).port ? Number(new URL(origin).port) : 0, '127.0.0.1', resolve);
  });
  return { ...gateway, origin, hostingOrigin };
}

function chromeLaunch(label) {
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'thinkgrow-p2-' + label + '-'));
  const headless = process.env.THINKGROW_HEADLESS !== '0';
  const args = [...(headless ? ['--headless=new'] : ['--window-size=1280,800', '--window-position=' + (process.env.THINKGROW_WINDOW_POS || '40,40')]),
    '--no-first-run', '--no-default-browser-check', '--disable-extensions',
    '--remote-debugging-port=0', '--user-data-dir=' + profile,
    '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader',
    '--disable-background-networking', '--disable-component-update', '--no-proxy-server',
    '--disable-background-timer-throttling', '--disable-renderer-backgrounding',
    '--disable-backgrounding-occluded-windows', 'about:blank'];
  const child = spawn(CHROME, args, { stdio: 'ignore', windowsHide: true });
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
      if (Date.now() - started > 20000) {
        clearInterval(timer);
        killProcessTree(child);
        try { fs.rmSync(profile, { recursive: true, force: true }); } catch {}
        reject(Error('Chrome did not expose a debugging port for ' + label));
      }
    }, 100);
  });
}

function cdp(wsUrl) {
  const socket = new WebSocket(wsUrl);
  let nextId = 0;
  const pending = new Map();
  const listeners = new Map();
  socket.onmessage = event => {
    let message; try { message = JSON.parse(event.data); } catch { return; }
    if (message.id && pending.has(message.id)) {
      const { resolve, reject } = pending.get(message.id); pending.delete(message.id);
      if (message.error) reject(Error(message.error.message)); else resolve(message.result);
    } else if (message.method && listeners.has(message.method)) {
      for (const handler of listeners.get(message.method)) { try { handler(message.params); } catch {} }
    }
  };
  const opened = new Promise((resolve, reject) => { socket.onopen = resolve; socket.onerror = () => reject(Error('CDP socket failed')); });
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++nextId; pending.set(id, { resolve, reject }); socket.send(JSON.stringify({ id, method, params }));
  });
  const on = (method, handler) => {
    if (!listeners.has(method)) listeners.set(method, []);
    listeners.get(method).push(handler);
  };
  const evaluate = async expression => {
    const result = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
    if (result.exceptionDetails) throw Error(result.exceptionDetails.exception?.description || result.exceptionDetails.text || 'Evaluation failed');
    return result.result.value;
  };
  const waitFor = async (expression, label, timeout = 20000) => {
    const started = Date.now();
    while (Date.now() - started < timeout) {
      try { if (await evaluate(expression)) return true; } catch {}
      await sleep(120);
    }
    throw Error('timeout waiting for ' + label);
  };
  return { opened, send, evaluate, waitFor, on, close: () => socket.close() };
}

async function openBrowser(label) {
  const chrome = await chromeLaunch(label);
  const targets = await (await fetch(`http://127.0.0.1:${chrome.port}/json/list`)).json();
  const target = targets.find(item => item.type === 'page');
  if (!target) throw Error('no Chrome page target for ' + label);
  const session = cdp(target.webSocketDebuggerUrl);
  await session.opened;
  await session.send('Page.enable');
  await session.send('Runtime.enable');
  await session.send('Network.enable');
  await session.send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
  return { ...chrome, session };
}

async function closeBrowser(browser) {
  try { browser?.session?.close(); } catch {}
  killProcessTree(browser?.child);
  if (browser?.profile) {
    for (let i = 0; i < 8; i += 1) {
      await sleep(250);
      try { fs.rmSync(browser.profile, { recursive: true, force: true }); } catch {}
      if (!fs.existsSync(browser.profile)) break;
    }
  }
}

async function navigate(browser, url, label) {
  await browser.session.send('Page.navigate', { url });
  await browser.session.waitFor("document.readyState==='complete'", label || url, 30000);
}

async function click(browser, selector, label) {
  const found = await browser.session.evaluate(`(()=>{const el=document.querySelector(${JSON.stringify(selector)});if(!el)return false;el.scrollIntoView({block:'center'});const r=el.getBoundingClientRect();return {x:r.left+r.width/2,y:r.top+r.height/2};})()`);
  if (!found) throw Error('missing click target ' + (label || selector));
  const { x, y } = found;
  await browser.session.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y, button: 'none', buttons: 0 });
  await browser.session.send('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', buttons: 1, clickCount: 1 });
  await sleep(30);
  await browser.session.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', buttons: 0, clickCount: 1 });
}

// Native setter + input event so React controlled inputs observe the change too.
async function type(browser, selector, text) {
  const ok = await browser.session.evaluate(`(()=>{const el=document.querySelector(${JSON.stringify(selector)});if(!el)return false;el.focus();
    const proto=el instanceof HTMLTextAreaElement?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;
    const setter=Object.getOwnPropertyDescriptor(proto,'value').set;setter.call(el,${JSON.stringify(text)});
    el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}));return true;})()`);
  if (!ok) throw Error('missing input ' + selector);
}

async function holdKeys(browser, keys, ms) {
  for (const item of keys) {
    await browser.session.send('Input.dispatchKeyEvent', { type: 'keyDown', key: item.key, code: item.code, windowsVirtualKeyCode: item.keyCode, nativeVirtualKeyCode: item.keyCode });
  }
  await sleep(ms);
  for (const item of [...keys].reverse()) {
    await browser.session.send('Input.dispatchKeyEvent', { type: 'keyUp', key: item.key, code: item.code, windowsVirtualKeyCode: item.keyCode, nativeVirtualKeyCode: item.keyCode });
  }
}

const KEYS = {
  left: { key: 'ArrowLeft', code: 'ArrowLeft', keyCode: 37 },
  up: { key: 'ArrowUp', code: 'ArrowUp', keyCode: 38 },
  right: { key: 'ArrowRight', code: 'ArrowRight', keyCode: 39 },
  down: { key: 'ArrowDown', code: 'ArrowDown', keyCode: 40 },
  w: { key: 'w', code: 'KeyW', keyCode: 87 },
  a: { key: 'a', code: 'KeyA', keyCode: 65 },
  s: { key: 's', code: 'KeyS', keyCode: 83 },
  d: { key: 'd', code: 'KeyD', keyCode: 68 },
  shift: { key: 'Shift', code: 'ShiftLeft', keyCode: 16 },
  space: { key: ' ', code: 'Space', keyCode: 32 }
};

async function centerOf(browser, selector) {
  return browser.session.evaluate(`(()=>{const el=document.querySelector(${JSON.stringify(selector)});if(!el)return null;el.scrollIntoView({block:'center'});const r=el.getBoundingClientRect();return {x:r.left+r.width/2,y:r.top+r.height/2,w:r.width,h:r.height};})()`);
}

async function moveMouse(browser, x, y) {
  await browser.session.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y, button: 'none', buttons: 0 });
}

async function clickText(browser, text, selector = 'button') {
  const found = await browser.session.evaluate(`(()=>{const nodes=[...document.querySelectorAll(${JSON.stringify(selector)})];
    const el=nodes.find(n=>((n.textContent||'').replace(/\\s+/g,' ').trim()).includes(${JSON.stringify(text)}));if(!el)return null;
    el.scrollIntoView({block:'center'});const r=el.getBoundingClientRect();return {x:r.left+r.width/2,y:r.top+r.height/2};})()`);
  if (!found) throw Error('missing text target ' + text);
  await browser.session.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: found.x, y: found.y, button: 'none', buttons: 0 });
  await browser.session.send('Input.dispatchMouseEvent', { type: 'mousePressed', x: found.x, y: found.y, button: 'left', buttons: 1, clickCount: 1 });
  await sleep(30);
  await browser.session.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: found.x, y: found.y, button: 'left', buttons: 0, clickCount: 1 });
}

async function acceptDialog(browser) {
  await sleep(150);
  try { await browser.session.send('Page.handleJavaScriptDialog', { accept: true }); } catch {}
}

function autoAcceptDialogs(browser) {
  browser.session.on('Page.javascriptDialogOpening', () => {
    browser.session.send('Page.handleJavaScriptDialog', { accept: true }).catch(() => {});
  });
}

async function waitText(browser, text, label, timeout = 20000) {
  return browser.session.waitFor(`document.body.innerText.includes(${JSON.stringify(text)})`, label || text, timeout);
}

async function pageText(browser) {
  return browser.session.evaluate('document.body.innerText');
}

async function fetchStatus(browser, url, options = {}) {
  const result = await browser.session.evaluate(`fetch(${JSON.stringify(url)},${JSON.stringify(options)}).then(async r=>({status:r.status,text:(await r.text()).slice(0,400)})).catch(e=>({status:0,text:e.message}))`);
  return result;
}

async function key(browser, keyName, code, keyCode, text) {
  await browser.session.send('Input.dispatchKeyEvent', { type: 'keyDown', key: keyName, code, windowsVirtualKeyCode: keyCode, nativeVirtualKeyCode: keyCode, ...(text ? { text } : {}) });
  await sleep(25);
  await browser.session.send('Input.dispatchKeyEvent', { type: 'keyUp', key: keyName, code, windowsVirtualKeyCode: keyCode, nativeVirtualKeyCode: keyCode });
}

// A cross-origin hosting form POST mirrors game-entry.html: the browser sends
// Origin: <hosting origin>, the gateway validates it, replies 303, and sets the
// path-scoped HttpOnly engine cookie before landing on the real game entry.
async function enterViaLaunch(browser, gateway, hosting, token, nativeQuery = '') {
  const entry = hosting.origin + '/game-entry.html?' + new URLSearchParams({
    token, native_query: nativeQuery, target: gateway.origin
  });
  await navigate(browser, entry, 'hosting game entry');
  await browser.session.waitFor(`location.origin===${JSON.stringify(gateway.origin)} && location.pathname.startsWith('/play/')`, 'gateway redirect', 20000);
  return { status: 200, url: await browser.session.evaluate('location.href') };
}

async function cookieHeader(browser, url) {
  const result = await browser.session.send('Network.getCookies', { urls: [url] });
  return (result.cookies || []).map(c => c.name + '=' + c.value).join('; ');
}

// Server-side HTTP probe. Use this instead of page fetch when testing a
// different class/game path: the injected game gateway rewrites page fetch
// URLs back into the current class prefix.
function httpRequest(url, options = {}) {
  return new Promise(resolve => {
    const target = new URL(url);
    const transport = target.protocol === 'https:' ? require('node:https') : require('node:http');
    const body = options.body === undefined ? null : (typeof options.body === 'string' ? options.body : JSON.stringify(options.body));
    const headers = { ...(options.headers || {}) };
    if (body !== null) { headers['Content-Type'] = headers['Content-Type'] || 'application/json'; headers['Content-Length'] = Buffer.byteLength(body); }
    if (options.cookie) headers.Cookie = options.cookie;
    if (options.origin) headers.Origin = options.origin;
    const request = transport.request(target, { method: options.method || 'GET', headers }, response => {
      const chunks = [];
      response.on('data', chunk => { if (chunks.length < 64) chunks.push(chunk); });
      response.on('end', () => resolve({ status: response.statusCode, headers: response.headers, text: Buffer.concat(chunks).toString('utf8').slice(0, 500) }));
      response.on('error', error => resolve({ status: 0, text: error.message }));
    });
    request.on('error', error => resolve({ status: 0, text: error.message }));
    request.setTimeout(15000, () => request.destroy(Error('timeout')));
    if (body !== null) request.write(body);
    request.end();
  });
}

async function screenshot(browser, file) {
  const result = await browser.session.send('Page.captureScreenshot', { format: 'png' });
  fs.writeFileSync(file, Buffer.from(result.data, 'base64'));
}

module.exports = {
  ROOT, CHROME, sleep, killProcessTree, listen, freePort, createSyntheticBackend, startHostingMock, startGateway,
  chromeLaunch, openBrowser, closeBrowser, navigate, click, type, key, enterViaLaunch, cookieHeader, screenshot,
  httpRequest, holdKeys, KEYS, centerOf, moveMouse, clickText, acceptDialog, autoAcceptDialogs, waitText, pageText, fetchStatus
};
