'use strict';
// Live loopback E2E: real cloud API on demo Firebase emulators + prepared Hosting
// artifact + headless Chrome. Teacher starts a static game room, a synthetic
// student logs in, joins by room code, loads the game, the teacher stops the
// room, and the console report shows the participation record. For four static
// games it also performs real pointer/keyboard gameplay and checks that the
// game state/canvas actually changed, so a render-only page cannot pass.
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
      if (pathname.startsWith('/play/')) {
        headers['Content-Security-Policy'] = "sandbox allow-scripts allow-forms; default-src 'self' 'unsafe-inline' data: blob:; connect-src 'self'; frame-ancestors 'self'";
        headers['Access-Control-Allow-Origin'] = '*';
      }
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

async function pressKey(session, key, code, keyCode, text) {
  await session.send('Input.dispatchKeyEvent', {
    type: 'keyDown', key, code, windowsVirtualKeyCode: keyCode, nativeVirtualKeyCode: keyCode,
    ...(text === undefined ? {} : { text })
  });
  await sleep(40);
  await session.send('Input.dispatchKeyEvent', {
    type: 'keyUp', key, code, windowsVirtualKeyCode: keyCode, nativeVirtualKeyCode: keyCode
  });
}

async function mouseClick(session, point) {
  await session.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: point.x, y: point.y, button: 'none', buttons: 0 });
  await session.send('Input.dispatchMouseEvent', { type: 'mousePressed', x: point.x, y: point.y, button: 'left', buttons: 1, clickCount: 1 });
  await sleep(40);
  await session.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: point.x, y: point.y, button: 'left', buttons: 0, clickCount: 1 });
}

async function mouseDrag(session, from, to, steps = 12, probeName) {
  await session.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: from.x, y: from.y, button: 'none', buttons: 0 });
  await session.send('Input.dispatchMouseEvent', { type: 'mousePressed', x: from.x, y: from.y, button: 'left', buttons: 1, clickCount: 1 });
  // Let React commit draggingItemId and attach the window-level move/up
  // listeners before the first move event.
  await sleep(250);
  for (let step = 1; step <= steps; step += 1) {
    const x = from.x + ((to.x - from.x) * step) / steps;
    const y = from.y + ((to.y - from.y) * step) / steps;
    await session.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y, button: 'left', buttons: 1 });
    await sleep(40);
  }
  // The drop handler reads the latest position from React state, so give the
  // final move one commit before releasing.
  await sleep(250);
  let release = { x: to.x, y: to.y };
  if (probeName) {
    // Some items carry a pointer offset inside their SVG hit area. Measure the
    // item's actual center and compensate so the drop happens over the target
    // drawer instead of a few dozen pixels away.
    for (let adjust = 0; adjust < 5; adjust += 1) {
      const probe = await session.evaluate(`(()=>{const el=[...document.querySelectorAll('div.cursor-grab')].find(node=>(node.textContent||'').trim()===${JSON.stringify(probeName)});if(!el)return null;const rect=el.getBoundingClientRect();return {x:rect.left+rect.width/2,y:rect.top+rect.height/2};})()`);
      if (!probe) break;
      const dx = probe.x - to.x;
      const dy = probe.y - to.y;
      if (Math.abs(dx) < 2 && Math.abs(dy) < 2) break;
      release = { x: release.x - dx, y: release.y - dy };
      await session.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: release.x, y: release.y, button: 'left', buttons: 1 });
      await sleep(200);
    }
  }
  await session.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: release.x, y: release.y, button: 'left', buttons: 0, clickCount: 1 });
}

// Touch drag mirrors a real student tablet: pointer-down/move/up are delivered
// as touch events (React onTouchStart + window touchmove/touchend), not mouse
// events. Coordinates are CSS pixels after the page's viewport emulation.
async function touchDrag(session, from, to, steps = 12, probeName) {
  const points = (x, y) => [{ x, y, radiusX: 2, radiusY: 2, force: 1, id: 1 }];
  await session.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: points(from.x, from.y) });
  // Let React commit draggingItemId and attach the window-level touch listeners
  // before the first move event.
  await sleep(250);
  for (let step = 1; step <= steps; step += 1) {
    const x = from.x + ((to.x - from.x) * step) / steps;
    const y = from.y + ((to.y - from.y) * step) / steps;
    await session.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: points(x, y) });
    await sleep(40);
  }
  await sleep(250);
  let release = { x: to.x, y: to.y };
  if (probeName) {
    for (let adjust = 0; adjust < 5; adjust += 1) {
      const probe = await session.evaluate(`(()=>{const el=[...document.querySelectorAll('div.cursor-grab')].find(node=>(node.textContent||'').trim()===${JSON.stringify(probeName)});if(!el)return null;const rect=el.getBoundingClientRect();return {x:rect.left+rect.width/2,y:rect.top+rect.height/2};})()`);
      if (!probe) break;
      const dx = probe.x - to.x;
      const dy = probe.y - to.y;
      if (Math.abs(dx) < 2 && Math.abs(dy) < 2) break;
      release = { x: release.x - dx, y: release.y - dy };
      await session.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: points(release.x, release.y) });
      await sleep(200);
    }
  }
  await session.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
}

// Pixel hash of a drawing canvas. Sparse sampling keeps the payload small while
// still detecting that real painting/cutting changed the surface.
async function canvasHash(session, index = 0) {
  return session.evaluate(`(()=>{
    const canvas=document.querySelectorAll('canvas')[${index}];
    if(!canvas)return 'missing';
    const ctx=canvas.getContext('2d');
    if(!ctx)return 'no-context';
    try{
      const data=ctx.getImageData(0,0,canvas.width,canvas.height).data;
      let hash=2166136261;
      for(let i=0;i<data.length;i+=7){hash^=data[i];hash=Math.imul(hash,16777619);}
      return (hash>>>0).toString(16)+':'+data.length;
    }catch(error){return 'error:'+error.message;}
  })()`);
}

async function drawerState(session) {
  return session.evaluate(`(()=>{
    const items=[...document.querySelectorAll('div.cursor-grab')].map(el=>{
      const rect=el.getBoundingClientRect();
      return {name:(el.textContent||'').trim(),x:rect.left+rect.width/2,y:rect.top+rect.height/2};
    });
    const containers=[...document.querySelectorAll('div.rounded-3xl.border-4')].map(el=>{
      const badge=[...el.querySelectorAll('span')].find(span=>/^\\d+\\s*\\/\\s*\\d+$/.test((span.textContent||'').trim()));
      if(!badge)return null;
      const rect=el.getBoundingClientRect();
      const parts=badge.textContent.trim().split('/');
      return {label:(el.textContent||'').trim(),x:rect.left+rect.width/2,y:rect.top+rect.height/2,count:Number(parts[0]),cap:Number(parts[1])};
    }).filter(Boolean);
    return {items,containers,modal:document.body.textContent.includes('다음 스테이지로')};
  })()`);
}

// drawer-sort starts on its teacher dashboard. Enter a stage, then drag each
// unsnapped item into a matching drawer until the stage-clear card appears.
async function playDrawerSort(session) {
  const tagByLabel = {
    '각얼음': '고체', '나무 블록': '고체',
    '비커 속 파란 물': '액체', '우유팩': '액체',
    '공기 주머니': '기체', '헬륨 풍선': '기체'
  };
  // Verify real student-tablet input at the actual student viewport. The game
  // maps touch coordinates through the rect of its fixed 1920x1080 stage; the
  // stage must not flex-shrink or a drag moves at the wrong speed here.
  await session.send('Emulation.setDeviceMetricsOverride', { width: 820, height: 1180, deviceScaleFactor: 1, mobile: true });
  await session.send('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 1 });
  await sleep(500);
  const entered = await session.evaluate(`(()=>{
    const button=[...document.querySelectorAll('button')].find(el=>(el.textContent||'').includes('스테이지 시작'));
    if(!button)return false;
    button.click();
    return true;
  })()`);
  if (!entered) fail('drawer-sort: stage start button not found');
  await session.waitFor("document.querySelectorAll('div.cursor-grab').length>=3", 'drawer-sort items', 15000);

  // The 1920x1080 stage only exists once the stage view is entered.
  const stageBox = await session.evaluate(`(()=>{
    const stage=[...document.querySelectorAll('div')].find(el=>{
      const style=getComputedStyle(el);
      return style.width==='1920px'&&style.height==='1080px';
    });
    if(!stage)return null;
    const rect=stage.getBoundingClientRect();
    return {width:rect.width,height:rect.height,flexShrink:getComputedStyle(stage).flexShrink};
  })()`);
  if (!stageBox) fail('drawer-sort: fixed 1920x1080 stage not found at tablet width');
  if (Number(stageBox.flexShrink) !== 0) fail('drawer-sort: stage flex-shrink is ' + stageBox.flexShrink + ', so touch mapping will be wrong');
  const scale = 820 / 1920;
  if (Math.abs(stageBox.width - 820) > 3 || Math.abs(stageBox.height - 1080 * scale) > 3) {
    fail('drawer-sort: scaled stage rect ' + stageBox.width + 'x' + stageBox.height
      + ' does not match the tablet viewport');
  }

  const initial = await drawerState(session);
  const names = new Set(initial.items.map(item => item.name));
  if (names.size < 3) fail('drawer-sort: expected item labels, got ' + JSON.stringify(initial.items));
  if (initial.containers.length < 2) fail('drawer-sort: drawer containers not found');
  const placed = new Set();

  for (let guard = 0; guard < 24 && placed.size < names.size; guard += 1) {
    const state = await drawerState(session);
    if (state.modal) break;
    const item = state.items.find(candidate => !placed.has(candidate.name));
    if (!item) break;
    const available = state.containers.filter(container => container.count < container.cap);
    const preferredLabel = tagByLabel[item.name];
    const preferred = available.find(container => preferredLabel && container.label.includes(preferredLabel));
    const candidates = preferred ? [preferred, ...available.filter(container => container !== preferred)] : available;
    if (!candidates.length) fail('drawer-sort: every drawer is full before all items were placed');

    let placedNow = false;
    for (const container of candidates) {
      await touchDrag(session, item, container, 10, item.name);
      await sleep(500);
      const after = await drawerState(session);
      const updated = after.containers.find(candidate =>
        Math.hypot(candidate.x - container.x, candidate.y - container.y) < 2);
      if (updated && updated.count > container.count) {
        placed.add(item.name);
        placedNow = true;
        break;
      }
      if (after.modal) break;
      const refreshed = after.items.find(candidate => candidate.name === item.name);
      if (refreshed) { item.x = refreshed.x; item.y = refreshed.y; }
    }
    if (!placedNow && !(await drawerState(session)).modal) {
      const stateNow = await drawerState(session);
      fail('drawer-sort: item could not be placed into any matching drawer by touch: ' + item.name
        + ' state=' + JSON.stringify(stateNow));
    }
  }
  await session.waitFor("document.body.textContent.includes('다음 스테이지로')", 'drawer-sort stage clear', 10000);
  await session.send('Emulation.setTouchEmulationEnabled', { enabled: false });
  await sleep(300);
  return 'touch drag at 820x1180 placed ' + placed.size + '/' + names.size + ' items, stage-clear shown';
}

// shape-clippers moves the active piece with the keyboard and cuts with Space.
async function playShapeClippers(session) {
  await session.waitFor("!!document.querySelector('canvas')", 'shape-clippers canvas', 15000);
  await sleep(400);
  const selected = await session.evaluate(`(()=>{
    const button=[...document.querySelectorAll('button')].find(el=>(el.textContent||'').includes('네모니 조작'));
    if(!button)return false;
    button.click();
    return true;
  })()`);
  if (!selected) fail('shape-clippers: Nemoni control selector not found');
  await sleep(250);
  const before = await canvasHash(session, 0);
  if (!/^[0-9a-f]+:/.test(before)) fail('shape-clippers: canvas hash unavailable: ' + before);
  for (let step = 0; step < 10; step += 1) await pressKey(session, 'd', 'KeyD', 68, 'd');
  await sleep(400);
  const moved = await canvasHash(session, 0);
  if (moved === before) fail('shape-clippers: canvas did not change after keyboard movement');
  let cutKey = 'Space';
  await pressKey(session, ' ', 'Space', 32, ' ');
  await sleep(500);
  let cut = await canvasHash(session, 0);
  if (cut === moved) {
    cutKey = 'F';
    await pressKey(session, 'f', 'KeyF', 70, 'f');
    await sleep(500);
    cut = await canvasHash(session, 0);
  }
  if (cut === moved) fail('shape-clippers: canvas did not change after the cut action');
  return 'movement and ' + cutKey + ' cut changed the canvas';
}

// edu-road starts a stage immediately. Select the road tool and place a tile.
async function playEduRoad(session) {
  await session.waitFor("!!document.querySelector('canvas') && document.querySelectorAll('footer button').length>=3", 'edu-road canvas', 15000);
  await sleep(400);
  const selected = await session.evaluate(`(()=>{
    const button=[...document.querySelectorAll('footer button')].find(el=>(el.textContent||'').includes('도로'));
    if(!button)return false;
    button.click();
    return true;
  })()`);
  if (!selected) fail('edu-road: road tool button not found');
  const roadCount = () => session.evaluate(`(()=>{
    const button=[...document.querySelectorAll('footer button')].find(el=>(el.textContent||'').includes('도로'));
    if(!button)return null;
    const spans=[...button.querySelectorAll('span')];
    const value=Number((spans[spans.length-1]?.textContent||'').trim());
    return Number.isFinite(value)?value:null;
  })()`);
  const before = await roadCount();
  if (!Number.isFinite(before)) fail('edu-road: road-tile counter not found');
  const rect = await session.evaluate(`(()=>{const rect=document.querySelector('canvas').getBoundingClientRect();return {left:rect.left,top:rect.top,width:rect.width,height:rect.height};})()`);
  let after = before;
  for (const fy of [0.25, 0.4, 0.55, 0.7, 0.85]) {
    for (const fx of [0.25, 0.4, 0.55, 0.7, 0.85]) {
      if (after < before) break;
      await mouseClick(session, { x: rect.left + rect.width * fx, y: rect.top + rect.height * fy });
      await sleep(120);
      after = await roadCount();
      if (!Number.isFinite(after)) fail('edu-road: road-tile counter disappeared');
    }
    if (after < before) break;
  }
  if (!(after < before)) fail('edu-road: no clickable empty tile decreased the road-tile count (started at ' + before + ')');
  return 'road tile placed via toolbar click and canvas pointer (' + before + ' -> ' + after + ')';
}

// colorful-lab paints onto a dedicated visual canvas from pointer input on the
// composited canvas. Select a palette brush and drag across the paint surface.
async function playColorfulLab(session) {
  await session.waitFor("document.querySelectorAll('canvas').length>=2 && !!document.querySelector('.lab-btn')", 'colorful-lab canvas', 15000);
  await sleep(400);
  const brushChosen = await session.evaluate(`(()=>{const button=[...document.querySelectorAll('.lab-btn')].find(el=>(el.textContent||'').includes('물감'));if(!button)return false;button.click();return true;})()`);
  if (!brushChosen) fail('colorful-lab: palette brush button not found');
  await sleep(250);
  const before = await canvasHash(session, 0);
  if (!/^[0-9a-f]+:/.test(before)) fail('colorful-lab: paint canvas hash unavailable: ' + before);
  const rect = await session.evaluate(`(()=>{const rect=document.querySelectorAll('canvas')[1].getBoundingClientRect();return {x:rect.left+rect.width/2,y:rect.top+rect.height/2,width:rect.width,height:rect.height};})()`);
  await mouseDrag(session, { x: rect.x - rect.width * 0.12, y: rect.y - rect.height * 0.1 },
    { x: rect.x + rect.width * 0.12, y: rect.y + rect.height * 0.1 }, 14);
  await sleep(400);
  const after = await canvasHash(session, 0);
  if (after === before) fail('colorful-lab: paint canvas did not change after a palette-driven stroke');
  return 'palette selection and pointer stroke changed the paint canvas';
}

async function playStaticGame(session, gameId) {
  if (gameId === 'drawer-sort') return playDrawerSort(session);
  if (gameId === 'shape-clippers') return playShapeClippers(session);
  if (gameId === 'edu-road') return playEduRoad(session);
  if (gameId === 'colorful-lab') return playColorfulLab(session);
  return null;
}

// Sets a <select> value and fires change so the page's own listeners run.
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
      { id: 'drawer-sort', path: '/play/drawer-sort/index.html', render: '#root' },
      { id: 'shape-clippers', path: '/play/shape-clippers/index.html', render: '#root' },
      { id: 'edu-road', path: '/play/edu-road/index.html', render: '#root' },
      { id: 'colorful-lab', path: '/play/colorful-lab/index.html', render: '#root' },
      { id: 'fraction_blitz', path: '/games/fraction_blitz/index.html', render: '#startScreen', mini: 'fraction' },
      { id: 'word_match', path: '/games/word_match/index.html', render: '#grid', mini: 'word' }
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
      await session.waitFor('location.pathname===' + JSON.stringify(game.path), game.id + ' navigation');
      try {
        await session.waitFor("!!document.querySelector('" + game.render + "')", game.id + ' render', 30000);
      } catch (error) {
        console.error('DEBUG ' + await session.evaluate("document.title + '|' + location.href + '|ready=' + document.readyState + '|root=' + !!document.querySelector('#root') + '|children=' + document.body.children.length + '|len=' + document.documentElement.outerHTML.length"));
        throw error;
      }
      if (game.mini) {
        await session.waitFor("document.querySelector('aside[role=\"status\"]')?.textContent.includes('온라인 게임 연결 완료')", game.id + ' online session', 30000);
        await session.evaluate("document.querySelector('#startScreen button').click()");
        if (game.mini === 'fraction') {
          await session.waitFor("document.querySelector('#choicesGrid button')", game.id + ' question', 15000);
          await session.evaluate("document.querySelector('#choicesGrid button').click()");
        } else {
          await session.waitFor("document.querySelectorAll('#grid .tile').length>=2", game.id + ' tiles', 15000);
          await session.evaluate(`(()=>{const tiles=[...document.querySelectorAll('#grid .tile')];for(const a of tiles){const b=tiles.find(x=>x!==a&&x.dataset.id===a.dataset.id&&x.dataset.type!==a.dataset.type);if(b){a.click();b.click();return 'paired';}}return 'no-pair';})()`);
        }
        await session.waitFor("document.querySelector('aside[role=\"status\"]')?.textContent.includes('서버가 확인해 저장했습니다')", game.id + ' verified answer', 20000);
      } else {
        await session.waitFor("document.querySelector('#root') && document.querySelector('#root').childElementCount>0", game.id + ' render', 30000);
      }
      const gameplay = await playStaticGame(session, game.id);
      if (gameplay) record(game.id + ': actual gameplay verified (' + gameplay + ')');
      if (!await session.evaluate("!!document.getElementById('thinkgrow-game-exit')")) fail('student game exit link missing for ' + game.id);
      const overflow = await session.evaluate('document.documentElement.scrollWidth - window.innerWidth');
      if (overflow > 2) fail(game.id + ' overflows tablet width by ' + overflow + 'px');
      record(game.id + ': student login + room-code join loads the real game and a safe tablet exit');

      if (game.id === 'drawer-sort' || game.id === 'fraction_blitz') {
        await session.waitFor("document.readyState==='complete'"
          + " && document.getElementById('thinkgrow-game-exit')?.getAttribute('href')==='/학생용_프로그램/essay.html'",
        game.id + ' student return href');
        await session.evaluate("document.getElementById('thinkgrow-game-exit').click()");
        await verifyStudentHub(session, game.id);
        record(game.id + ': student clicks the real exit link and lands on the student hub with the same session');
      }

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
      if (game.mini) {
        if (reportGame.record_kind !== 'server_checked_answers') fail('unexpected record kind for ' + game.id + ': ' + reportGame.record_kind);
        const checked = reportGame.server_checked_answers || {};
        if (checked.server_checked !== true || !(checked.answer_count >= 1)) fail('server-checked answer missing for ' + game.id);
        if (!reportGame.sources.includes('activity_log')) fail('device score log missing for ' + game.id);
      } else if (reportGame.record_kind !== 'participation') {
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
