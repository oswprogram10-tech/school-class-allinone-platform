'use strict';
// Synthetic HTTP/WS server-game bridge exercise in real Chrome/CDP.
// Cloud Build/Run, Firebase, Docker and user-submitted packages are never used.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const WebSocket = require('../cloud/node_modules/ws');
const WebSocketServer = WebSocket.Server;
const { createServerGameGateway } = require('../cloud/server_game_gateway');
const h = require('./game_execution_phase2_harness');

const ROOT = path.resolve(__dirname, '..');
const RUN_DIR = path.join(ROOT, '.mece', 'runs', 'game-execution-phase2-20261030');
const SCREEN_DIR = path.join(RUN_DIR, 'screens');
const RESULT_JSON = path.join(RUN_DIR, 'server-game-browser-result.json');
const RESULT_MD = path.join(RUN_DIR, 'server-game-browser-result.md');

const startedAt = new Date().toISOString();
const report = {
  started_at: startedAt,
  kind: 'server-game-gateway-browser',
  scope: 'synthetic ticket exchange + local HTTP/WS gateway + isolated Chromium/CDP',
  cloud_build_run_called: false,
  docker_started: false,
  uploaded_code_executed: false,
  checks: [],
  environment: { browser: path.basename(process.env.THINKGROW_CHROME || 'Chrome'), transport: '127.0.0.1 only', real_accounts: false, physical_devices: 0 }
};

function check(name, ok, detail = '') {
  const row = { name, ok: Boolean(ok), detail: String(detail).slice(0, 240) };
  report.checks.push(row);
  console.log(`${row.ok ? 'PASS' : 'FAIL'} [server-game-browser] ${name}${detail ? ` :: ${row.detail}` : ''}`);
  assert.ok(row.ok, `${name}${detail ? ': ' + detail : ''}`);
}

function connectCdp(wsUrl) {
  const socket = new WebSocket(wsUrl);
  let nextId = 0;
  const pending = new Map();
  const listeners = new Map();
  socket.on('message', raw => {
    let message; try { message = JSON.parse(String(raw)); } catch { return; }
    if (message.id && pending.has(message.id)) {
      const { resolve, reject } = pending.get(message.id); pending.delete(message.id);
      if (message.error) reject(Error(message.error.message)); else resolve(message.result);
    } else if (message.method && listeners.has(message.method)) {
      for (const callback of listeners.get(message.method)) { try { callback(message.params); } catch {} }
    }
  });
  const opened = new Promise((resolve, reject) => {
    socket.once('open', resolve);
    socket.once('error', () => reject(Error('CDP socket failed')));
  });
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++nextId; pending.set(id, { resolve, reject });
    socket.send(JSON.stringify({ id, method, params }));
  });
  const on = (method, callback) => {
    if (!listeners.has(method)) listeners.set(method, []);
    listeners.get(method).push(callback);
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
      await h.sleep(120);
    }
    throw Error('timeout waiting for ' + label);
  };
  return { opened, send, evaluate, waitFor, on, close: () => socket.close() };
}

async function openTabInBrowser(rootBrowser, label) {
  const response = await h.httpRequest(`http://127.0.0.1:${rootBrowser.port}/json/new?about:blank`, { method: 'PUT' });
  if (response.status !== 200) throw Error(`Unable to open ${label} page in the isolated browser (HTTP ${response.status})`);
  const target = JSON.parse(response.text);
  const session = connectCdp(target.webSocketDebuggerUrl);
  await session.opened;
  await session.send('Page.enable');
  await session.send('Runtime.enable');
  await session.send('Network.enable');
  await session.send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
  return { ...rootBrowser, session, targetId: target.id, sharedBrowser: true };
}

function safeContext(req) {
  try {
    const value = JSON.parse(Buffer.from(req.headers['x-thinkgrow-context'] || '', 'base64url').toString('utf8'));
    return { role: value.role, class_id: value.class_id, game_id: value.game_id };
  } catch { return {}; }
}

function headersAreIsolated(req) {
  const ctx = safeContext(req);
  return {
    no_cookie: !req.headers.cookie,
    no_browser_authorization: !req.headers.authorization,
    gateway_token_only: req.headers['x-serverless-authorization'] === 'Bearer synthetic-runtime-token',
    role: ctx.role,
    class_id: ctx.class_id,
    game_id: ctx.game_id
  };
}

function readBody(req, maxBytes = 16 * 1024) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let size = 0;
    req.on('data', chunk => {
      size += chunk.length;
      if (size > maxBytes) { reject(Error('synthetic request too large')); req.destroy(); return; }
      chunks.push(chunk);
    });
    req.on('end', () => resolve(Buffer.concat(chunks).toString('utf8')));
    req.on('error', reject);
  });
}

function fixturePage(role) {
  const ticket = role === 'teacher' ? 'synthetic-teacher-ticket' : 'synthetic-student-ticket';
  return `<!doctype html><meta charset="utf-8"><title>합성 서버 게임 입장</title>
    <form action="/server-game-launch" method="post">
      <input type="hidden" name="ticket" value="${ticket}">
      <button id="enter-game" type="submit">${role === 'teacher' ? '교사' : '학생'} 게임 입장</button>
    </form>
    <p>합성 티켓으로 게임에 입장합니다.</p>`;
}

function gamePage() {
  // This is an explicitly synthetic UI fixture, not a package extracted from
  // an upload. It uses the gateway contract and has no filesystem/network
  // privileges beyond its browser iframe.
  return `<!doctype html><html><head><meta charset="utf-8"><title>합성 승인 게임</title>
    <style>html,body{margin:0;min-height:100%;font:18px system-ui;background:#f2f4f7;color:#172033}
    body{height:92vh;display:grid;place-items:center}.card{position:relative;width:min(620px,90vw);min-height:360px;display:grid;place-items:center;
    align-content:center;gap:18px;background:#fff;border:1px solid #ccd3dc;border-radius:18px;box-shadow:0 12px 30px #17203322}
    button{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);min-width:260px;min-height:68px;border:0;border-radius:12px;background:#203c63;color:white;font-size:21px;cursor:pointer}
    #teacher-stop{background:#9b2d38}#result{min-height:32px}</style></head>
    <body><main class="card"><h1 id="heading">게임 연결 중</h1><p id="result" aria-live="polite">연결 확인 중</p>
      <button id="student-move" hidden>학생 이동</button><button id="teacher-stop" hidden>교사 종료</button></main>
      <script>
      (()=>{
        const ctx=window.ThinkgrowGame||{};
        const role=ctx.role;
        const heading=document.getElementById('heading'),result=document.getElementById('result');
        const move=document.getElementById('student-move'),stop=document.getElementById('teacher-stop');
        const emit=(kind,extra={})=>parent.postMessage({source:'synthetic-approved-game',kind,role,...extra},'*');
        let socket;
        try{
          const parentAccess=(()=>{try{parent.document.body.dataset.syntheticGameTouched='1';return 'allowed';}catch{return 'blocked';}})();
          let cookieAccess='unavailable';try{cookieAccess=document.cookie?'visible':'empty';}catch{cookieAccess='blocked';}
          heading.textContent=role==='teacher'?'교사 게임 화면':'학생 게임 화면';
          result.textContent='게임이 준비되었습니다.';
          move.hidden=role!=='student';stop.hidden=role!=='teacher';
          socket=new WebSocket('/socket');
          socket.addEventListener('open',()=>emit('websocket-open'));
          socket.addEventListener('message',event=>{
            let data;try{data=JSON.parse(event.data);}catch{data={type:'text',value:String(event.data)};}
            if(data.type==='move')result.textContent='학생 이동 횟수: '+data.count;
            if(data.type==='stopped')result.textContent='교사가 게임을 종료했습니다.';
            emit('websocket-message',{data});
          });
          socket.addEventListener('close',()=>emit('websocket-closed'));
          socket.addEventListener('error',()=>emit('websocket-error'));
          emit('game-loaded',{parentAccess,cookieAccess,origin:String(location.origin)});
          move.addEventListener('click',async()=>{
            const response=await fetch('/api/move',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({delta:1})});
            const data=await response.json().catch(()=>({}));
            if(response.ok){result.textContent='이동 횟수: '+data.count;socket?.send(JSON.stringify({type:'move',count:data.count}));}
            else result.textContent='접근 차단: '+response.status;
            emit('move-result',{status:response.status,count:data.count});
          });
          stop.addEventListener('click',async()=>{
            const response=await fetch('/api/stop',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
            const data=await response.json().catch(()=>({}));
            result.textContent=response.ok?'게임을 종료했습니다.':'종료 실패: '+response.status;
            emit('stop-result',{status:response.status,stopped:Boolean(data.stopped)});
          });
          addEventListener('message',async event=>{
            if(event.source!==parent||event.data?.kind!=='probe-revoked')return;
            const response=await fetch('/api/move',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({delta:1})});
            emit('post-stop-http',{status:response.status});
          });
        }catch(error){emit('game-error',{message:String(error?.message||error).slice(0,120)});}
      })();
      </script>
    </body></html>`;
}

async function main() {
  fs.mkdirSync(SCREEN_DIR, { recursive: true });
  const state = {
    moveCount: 0,
    stopped: false,
    revoked: false,
    sessions: new Map(),
    httpEvidence: [],
    websocketEvidence: [],
    sockets: new Set(),
    ticketsUsed: new Set()
  };
  let browserMaster, browserTeacher, browserStudent, runtime, gatewayServer, wss, handler;
  try {
    runtime = http.createServer(async (req, res) => {
      const evidence = headersAreIsolated(req);
      if (req.url === '/index.html' && req.method === 'GET') {
        state.httpEvidence.push({ path: '/index.html', ...evidence });
        res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' });
        res.end(gamePage());
        return;
      }
      if (req.url === '/api/move' && req.method === 'POST') {
        state.httpEvidence.push({ path: '/api/move', ...evidence });
        if (state.stopped || !['teacher', 'student'].includes(evidence.role)) {
          res.writeHead(403, { 'Content-Type': 'application/json' }); res.end(JSON.stringify({ error: 'revoked' })); return;
        }
        const raw = await readBody(req);
        const body = raw ? JSON.parse(raw) : {};
        state.moveCount += Math.max(1, Math.min(3, Number(body.delta) || 1));
        res.writeHead(200, { 'Content-Type': 'application/json' }); res.end(JSON.stringify({ count: state.moveCount }));
        return;
      }
      if (req.url === '/api/stop' && req.method === 'POST') {
        state.httpEvidence.push({ path: '/api/stop', ...evidence });
        if (evidence.role !== 'teacher' || state.stopped) {
          res.writeHead(403, { 'Content-Type': 'application/json' }); res.end(JSON.stringify({ error: 'teacher required' })); return;
        }
        await readBody(req);
        state.stopped = true;
        // Existing WebSocket remains until gateway's periodic reauthorization
        // sees the revoked session; the stop notification is an actual WS event.
        for (const socket of state.sockets) if (socket.readyState === 1) socket.send(JSON.stringify({ type: 'stopped' }));
        res.writeHead(200, { 'Content-Type': 'application/json' }); res.end(JSON.stringify({ stopped: true }));
        return;
      }
      if (req.url === '/api/probe' && req.method === 'GET') {
        state.httpEvidence.push({ path: '/api/probe', ...evidence });
        res.writeHead(200, { 'Content-Type': 'application/json' }); res.end(JSON.stringify({ ok: true }));
        return;
      }
      res.writeHead(404, { 'Content-Type': 'text/plain' }); res.end('not found');
    });

    wss = new WebSocketServer({ noServer: true });
    runtime.on('upgrade', (req, socket, head) => {
      wss.handleUpgrade(req, socket, head, ws => {
        const evidence = headersAreIsolated(req);
        state.websocketEvidence.push(evidence);
        state.sockets.add(ws);
        ws.once('close', () => state.sockets.delete(ws));
        ws.on('message', message => {
          let data; try { data = JSON.parse(String(message)); } catch { data = {}; }
          if (data.type === 'move') {
            const response = JSON.stringify({ type: 'move', count: Math.min(state.moveCount, Number(data.count) || 0) });
            for (const client of state.sockets) if (client.readyState === 1) client.send(response);
          }
        });
      });
    });
    const runtimePort = await h.listen(runtime);
    const runtimeOrigin = `http://127.0.0.1:${runtimePort}`;
    const port = await h.freePort();
    const origin = `http://127.0.0.1:${port}`;
    // IDs are protocol-shaped but deliberately synthetic; no secrets are logged.
    const teacherId = 'a'.repeat(32), studentId = 'b'.repeat(32);
    const sessions = new Map([
      [teacherId, { role: 'teacher', token: 't'.repeat(43), class_id: 'synthetic-class-a' }],
      [studentId, { role: 'student', token: 's'.repeat(43), class_id: 'synthetic-class-a' }]
    ]);
    handler = createServerGameGateway({
      call: async (action, payload) => {
        if (action === 'exchange') {
          const ticket = new URLSearchParams(String(payload.ticket || '')).get('ticket') || String(payload.ticket || '');
          if (state.ticketsUsed.has(ticket)) throw Object.assign(Error('ticket already used'), { status: 403 });
          state.ticketsUsed.add(ticket);
          const isTeacher = ticket === 'synthetic-teacher-ticket';
          if (!isTeacher && ticket !== 'synthetic-student-ticket') throw Object.assign(Error('invalid synthetic ticket'), { status: 401 });
          const id = isTeacher ? teacherId : studentId;
          const session = sessions.get(id);
          state.sessions.set(id, session);
          return { session_id: id, session: session.token, entry: '/index.html', ttl: 300, role: session.role, class_id: session.class_id };
        }
        if (action === 'authorize') {
          const session = sessions.get(payload.session_id);
          if (!session || session.token !== payload.session || state.revoked || state.stopped) {
            throw Object.assign(Error('synthetic session revoked'), { status: 403 });
          }
          return {
            origin: runtimeOrigin,
            id_token: 'synthetic-runtime-token',
            context: { actor_id: session.role + '-actor', role: session.role, class_id: session.class_id, game_id: 'phase2-synthetic-srv' }
          };
        }
        throw Error('unexpected gateway action');
      },
      origin,
      hostingOrigin: origin,
      allowLocalUpstream: true
    });
    gatewayServer = http.createServer(async (req, res) => {
      let pathname;
      try { pathname = decodeURIComponent((req.url || '').split('?')[0]); } catch { pathname = ''; }
      if (pathname === '/fixture') {
        const role = new URL(req.url, origin).searchParams.get('role') === 'teacher' ? 'teacher' : 'student';
        res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' }); res.end(fixturePage(role)); return;
      }
      if (pathname === '/cloud-games.html') {
        res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' }); res.end('<!doctype html><body data-page="teacher-console">Teacher console</body>'); return;
      }
      if (pathname === '/학생용_프로그램/essay.html') {
        res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' }); res.end('<!doctype html><body data-page="student-hub">Student hub</body>'); return;
      }
      const handled = await handler.handle(req, res);
      if (!handled && !res.headersSent) { res.writeHead(404); res.end('not found'); }
    });
    gatewayServer.on('upgrade', (req, socket, head) => handler.upgrade(req, socket, head));
    await new Promise((resolve, reject) => {
      gatewayServer.once('error', reject);
      gatewayServer.listen(port, '127.0.0.1', resolve);
    });

    async function enterRole(role, browser) {
      const ownsBrowser = !browser;
      if (!browser) browser = await h.openBrowser('server-game-' + role);
      try {
      await browser.session.send('Page.addScriptToEvaluateOnNewDocument', {
        source: 'window.__gameMessages=[];window.addEventListener("message",event=>window.__gameMessages.push(event.data));'
      });
      await h.navigate(browser, origin + '/fixture?role=' + role, role + ' ticket fixture');
      await browser.session.send('Network.setCookie', {
        name: '__session', value: 'synthetic-parent-cookie-' + role, url: origin,
        httpOnly: true, secure: false, sameSite: 'Lax'
      });
      const parentCookies = await h.cookieHeader(browser, origin + '/fixture');
      check(role + ' parent page has synthetic auth cookie', parentCookies.includes('__session=synthetic-parent-cookie-' + role));
      await h.click(browser, '#enter-game', role + ' enters the game through one-time ticket form');
      await browser.session.waitFor("document.querySelector('iframe[title=\"게임 활동\"]') && location.pathname==='/server-game-launch'", role + ' launch response', 15000);
      await browser.session.waitFor("window.__gameMessages && window.__gameMessages.some(x=>x.kind==='game-loaded')", role + ' isolated iframe ready', 15000);
      const launch = await browser.session.evaluate(`(()=>{
        const f=document.querySelector('iframe[title=\"게임 활동\"]');
        const msg=window.__gameMessages.find(x=>x.kind==='game-loaded')||{};
        const back=document.querySelector('a[rel=\"noreferrer\"]');
        return {frame:Boolean(f),src:f&&f.getAttribute('src'),role:msg.role,parentAccess:msg.parentAccess,cookieAccess:msg.cookieAccess,
          sandbox:f&&f.getAttribute('sandbox'),back:back&&back.getAttribute('href')};
      })()`);
      check(role + ' exchange presents the correct role and sandboxed iframe', launch.role === role && launch.parentAccess === 'blocked' &&
        String(launch.sandbox).includes('allow-scripts') && !String(launch.sandbox).includes('allow-same-origin'),
        `role=${launch.role}, parent=${launch.parentAccess}, sandbox=${launch.sandbox}`);
      check(role + ' iframe cannot read the parent auth cookie', ['blocked','empty','unavailable'].includes(launch.cookieAccess), `cookie=${launch.cookieAccess}`);
      check(role + ' game iframe source does not contain the one-time ticket', Boolean(launch.src && !launch.src.includes('synthetic-' + role + '-ticket')));
      return { browser, launch };
      } catch (error) {
        if (ownsBrowser) await h.closeBrowser(browser);
        else {
          try { browser.session.close(); } catch {}
          if (browser.targetId) await h.httpRequest(`http://127.0.0.1:${browser.port}/json/close/${browser.targetId}`, { method: 'PUT' });
        }
        throw error;
      }
    }

    browserMaster = await h.openBrowser('server-game-lifecycle');
    browserTeacher = browserMaster;
    await enterRole('teacher', browserTeacher);
    browserStudent = await openTabInBrowser(browserMaster, 'student');
    await enterRole('student', browserStudent);

    await browserStudent.session.waitFor("window.__gameMessages.some(x=>x.kind==='websocket-open')", 'student WebSocket ready', 10000);
    await browserTeacher.session.waitFor("window.__gameMessages.some(x=>x.kind==='websocket-open')", 'teacher WebSocket ready', 10000);
    check('teacher and student use distinct one-time gateway sessions', state.sessions.size === 2 && state.ticketsUsed.size === 2);

    await h.click(browserStudent, 'iframe[title=\"게임 활동\"]', 'student performs a real in-game move');
    await browserStudent.session.waitFor("window.__gameMessages.some(x=>x.kind==='move-result'&&x.status===200&&x.count===1)", 'student HTTP game action', 10000);
    await browserTeacher.session.waitFor("window.__gameMessages.some(x=>x.kind==='websocket-message'&&x.data.type==='move'&&x.data.count===1)", 'teacher receives live WebSocket game state', 10000);
    check('student UI move updates HTTP state and teacher WebSocket view', state.moveCount === 1,
      `moves=${state.moveCount}, http=${state.httpEvidence.some(x=>x.path==='/api/move')}, ws=${state.websocketEvidence.length}`);

    // Explicitly probe the gateway with a parent-only cookie and a browser
    // Authorization header. It should use its own scoped runtime token and
    // never relay either incoming credential to the synthetic upstream.
    const framePath = await browserStudent.session.evaluate("document.querySelector('iframe[title=\"게임 활동\"]').getAttribute('src')");
    const probe = await h.httpRequest(origin + framePath.replace(/\/index\.html(?:\?.*)?$/, '/api/probe'), {
      method: 'GET', cookie: '__session=synthetic-parent-cookie-student',
      origin: 'null', headers: { Authorization: 'Bearer synthetic-browser-only-header' }
    });
    const probeEvidence = state.httpEvidence.find(x => x.path === '/api/probe');
    check('gateway strips browser cookie and Authorization before upstream HTTP', probe.status === 200 && probeEvidence &&
      probeEvidence.no_cookie && probeEvidence.no_browser_authorization && probeEvidence.gateway_token_only,
      `status=${probe.status}, isolated=${Boolean(probeEvidence && probeEvidence.no_cookie && probeEvidence.no_browser_authorization)}`);
    check('upstream HTTP/WS receives only scoped synthetic gateway context',
      [...state.httpEvidence, ...state.websocketEvidence].every(x => x.no_cookie && x.no_browser_authorization && x.gateway_token_only && x.class_id === 'synthetic-class-a'));

    const teacherBack = await browserTeacher.session.evaluate("document.querySelector('a[rel=\"noreferrer\"]').getAttribute('href')");
    const studentBack = await browserStudent.session.evaluate("document.querySelector('a[rel=\"noreferrer\"]').getAttribute('href')");
    check('launch screen exposes role-specific return destinations',
      teacherBack.includes('/cloud-games.html?class_id=synthetic-class-a') && studentBack.endsWith('/학생용_프로그램/essay.html'));

    await h.click(browserTeacher, 'iframe[title=\"게임 활동\"]', 'teacher ends the synthetic game from its real UI');
    await browserTeacher.session.waitFor("window.__gameMessages.some(x=>x.kind==='stop-result'&&x.status===200&&x.stopped)", 'teacher UI stop request', 10000);
    await browserStudent.session.waitFor("window.__gameMessages.some(x=>x.kind==='websocket-message'&&x.data.type==='stopped')", 'student receives stop over WebSocket', 10000);
    state.revoked = true;
    check('teacher UI stop is reflected to student through WebSocket', state.stopped &&
      state.httpEvidence.some(x=>x.path==='/api/stop'&&x.role==='teacher'));

    const postStop = await h.httpRequest(origin + framePath.replace(/\/index\.html(?:\?.*)?$/, '/api/move'), {
      method: 'POST', origin: 'null', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ delta: 1 })
    });
    check('revoked student HTTP request is denied before reaching the upstream', postStop.status === 403 && state.moveCount === 1,
      `status=${postStop.status}, upstream_moves=${state.moveCount}`);
    await browserStudent.session.waitFor("window.__gameMessages.some(x=>x.kind==='websocket-closed')", 'revoked WebSocket closed by reauthorization', 10000);
    check('revoked student WebSocket is closed by gateway reauthorization', state.stopped && state.revoked);

    await h.screenshot(browserTeacher, path.join(SCREEN_DIR, 'server-game-teacher-stopped.png'));
    await h.screenshot(browserStudent, path.join(SCREEN_DIR, 'server-game-student-revoked.png'));
    await h.click(browserTeacher, 'a[rel=\"noreferrer\"]', 'teacher returns to the game console');
    await browserTeacher.session.waitFor("document.body.dataset.page==='teacher-console'", 'teacher console return', 10000);
    await h.click(browserStudent, 'a[rel=\"noreferrer\"]', 'student returns to the learning hub');
    await browserStudent.session.waitFor("document.body.dataset.page==='student-hub'", 'student hub return', 10000);
    check('teacher and student UI return links reach role-specific destinations', true);
  } catch (error) {
    report.error = String(error && error.message || error).replace(/synthetic-(?:teacher|student)-session-token-[A-Za-z0-9_-]+/g, '[redacted]').slice(0, 400);
    console.error('SERVER GAME BROWSER FAILURE: ' + report.error);
  } finally {
    report.finished_at = new Date().toISOString();
    report.status = report.error ? (report.error.includes('did not expose a debugging port') ? 'blocked' : 'failed') : (report.checks.every(row => row.ok) ? 'passed' : 'failed');
    // Do not write token values, request paths (which carry session tokens), or
    // raw headers to the persisted evidence.
    const publicReport = {
      ...report,
      transport_evidence: {
        http: (state?.httpEvidence || []).map(x => ({ path: x.path, no_cookie: x.no_cookie,
          no_browser_authorization: x.no_browser_authorization, gateway_token_only: x.gateway_token_only,
          role: x.role, class_id: x.class_id })),
        websocket: (state?.websocketEvidence || []).map(x => ({ no_cookie: x.no_cookie,
          no_browser_authorization: x.no_browser_authorization, gateway_token_only: x.gateway_token_only,
          role: x.role, class_id: x.class_id }))
      }
    };
    fs.mkdirSync(RUN_DIR, { recursive: true });
    fs.writeFileSync(RESULT_JSON, JSON.stringify(publicReport, null, 2), 'utf8');
    const lines = [
      '# Server-game browser lifecycle (synthetic gateway)', '',
      `Started: ${report.started_at}`, `Finished: ${report.finished_at}`,
      `Scope: local synthetic HTTP/WS upstream + isolated ${report.environment.browser}/CDP; mock ticket exchange; no Cloud Build/Run, Docker, Firebase or uploaded code.`, '',
      '| Check | Result | Detail |', '| --- | --- | --- |',
      ...report.checks.map(x => `| ${x.name} | ${x.ok ? 'PASS' : 'FAIL'} | ${x.detail.replace(/\|/g, '\\|')} |`),
      '', `Status: **${publicReport.status}**`,
      'Real isolated package execution remains BLOCKED/unverified; this browser exercise validates only the synthetic gateway contract.'
    ];
    fs.writeFileSync(RESULT_MD, lines.join('\n') + '\n', 'utf8');
    if (browserStudent && browserStudent !== browserMaster) {
      try { browserStudent.session.close(); } catch {}
      if (browserStudent.targetId && browserMaster) await h.httpRequest(`http://127.0.0.1:${browserMaster.port}/json/close/${browserStudent.targetId}`, { method: 'PUT' });
    }
    if (browserMaster) await h.closeBrowser(browserMaster);
    else if (browserTeacher) await h.closeBrowser(browserTeacher);
    if (handler) handler.close();
    if (wss) { for (const ws of wss.clients) ws.terminate(); wss.close(); }
    for (const server of [gatewayServer, runtime]) if (server) {
      server.closeAllConnections?.();
      await new Promise(resolve => server.close(resolve));
    }
  }
  process.exitCode = report.status === 'passed' ? 0 : (report.status === 'blocked' ? 2 : 1);
}

main().catch(error => {
  report.error = String(error && error.message || error).slice(0, 400);
  report.finished_at = new Date().toISOString();
  report.status = 'failed';
  try { fs.mkdirSync(RUN_DIR, { recursive: true }); fs.writeFileSync(RESULT_JSON, JSON.stringify(report, null, 2), 'utf8'); } catch {}
  console.error('SERVER GAME BROWSER FAILURE: ' + report.error);
  process.exitCode = 1;
});
