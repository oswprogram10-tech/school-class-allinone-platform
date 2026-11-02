'use strict';
// Real loopback HTTP/JSON/WebSocket traffic. No Firebase or Google credentials.
const { test } = require('node:test'), assert = require('node:assert/strict'), http = require('node:http');
const WebSocket = require('../교사용_프로그램/pico/node_modules/ws');
const { createServerGameGateway, route } = require('../cloud/server_game_gateway');
const listen = s => new Promise(resolve => s.listen(0, '127.0.0.1', () => resolve(s.address().port)));

test('HTTPS game launch marks the opaque-frame session cookie as cross-site capable', async t => {
  const sessionId = 'c'.repeat(32);
  const session = 't'.repeat(43);
  const hostingOrigin = 'https://hosting.synthetic.invalid';
  const configuredOrigin = 'https://gateway.synthetic.invalid';
  let handler;
  const server = http.createServer((req, res) => handler.handle(req, res).then(done => {
    if (!done) { res.writeHead(404); res.end(); }
  }));
  handler = createServerGameGateway({
    origin: configuredOrigin,
    hostingOrigin,
    controlSecret: 'synthetic-gateway-control-secret-32',
    call: async action => {
      assert.equal(action, 'exchange');
      return {
        session_id: sessionId, session, entry: '/index.html', ttl: 3600, role: 'student',
        host_context: {
          publisher_id: 'server-publisher', game_id: 'quiz-duel',
          game_release: 'server-publisher/quiz-duel@1.0.0', content_sha256: 'a'.repeat(64),
          install_id: 'install-synthetic', run_id: 'run-1', credential_epoch: 0,
          source: 'cloud_server', scope: { class_id: 'synthetic-class', student_id: 'actor-synthetic' },
          capabilities: { events: ['started'], checkpoint: 'none' }
        }
      };
    }
  });
  const port = await listen(server);
  t.after(async () => { server.closeAllConnections(); await new Promise(resolve => server.close(resolve)); });

  const response = await fetch(`http://127.0.0.1:${port}/server-game-launch`, {
    method: 'POST',
    headers: { Origin: hostingOrigin, 'Content-Type': 'application/x-www-form-urlencoded' },
    body: 'ticket=synthetic-ticket'
  });
  assert.equal(response.status, 200);
  const cookie = response.headers.get('set-cookie');
  assert.match(cookie, /SameSite=None/i);
  assert.match(cookie, /Secure/i);
  assert.doesNotMatch(cookie, /SameSite=Lax/i);
});

test('remote game gateway proxies actual assets, JSON and WebSockets with cookie session transport and no URL secrets', { timeout: 20000 }, async t => {
  const id = 'a'.repeat(32);
  const session = 's'.repeat(43);
  const controlSecret = 'synthetic-gateway-control-secret-32';
  const prefix = '/api/games/server-sessions/play/' + id;
  const cookieVal = id + '.' + session;
  const cookieHeader = 'tg_server_game_session=' + cookieVal;

  let revoked = false, seen = 0, serverGameOrigin, exchangeRole = 'student';
  let recordedEvent = null;
  const sockets = new Set();
  const runtime = http.createServer(async (req, res) => {
    seen++;
    // Invariant: Game container NEVER receives authentication cookies or bearer tokens
    assert.equal(req.headers.cookie, undefined);
    assert.equal(req.headers.authorization, undefined);
    assert.equal(req.headers['x-serverless-authorization'], 'Bearer synthetic-id-token');

    const context = JSON.parse(Buffer.from(req.headers['x-thinkgrow-context'], 'base64url'));
    assert.equal(context.class_id, 'synthetic-class');
    assert.equal(context.role, 'student');
    assert.equal(req.headers['x-classroom-role'], 'student');
    assert.equal(req.headers['x-classroom-class'], 'synthetic-class');

    if (req.url === '/index.html') {
      res.writeHead(200, { 'Content-Type': 'text/html', 'Set-Cookie': '__session=evil; Path=/' });
      res.end('<html><head><link rel="stylesheet" href="/app.css"><script src="/app.js"></script></head><body><img src="/logo.png">Actual synthetic game</body></html>');
    } else if (req.url === '/app.js') {
      res.writeHead(200, { 'Content-Type': 'application/javascript' });
      res.end('window.actualGameLoaded=true;');
    } else if (req.url === '/api/move') {
      let value = '';
      for await (const chunk of req) value += chunk;
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ move: JSON.parse(value).move, class_id: context.class_id }));
    } else if (req.url === '/redirect') {
      res.writeHead(302, { Location: 'https://attacker.invalid/' });
      res.end();
    } else {
      res.writeHead(404);
      res.end();
    }
  });

  runtime.on('connection', s => { sockets.add(s); s.on('close', () => sockets.delete(s)); });
  const wss = new WebSocket.Server({ noServer: true });
  runtime.on('upgrade', (req, socket, head) => wss.handleUpgrade(req, socket, head, ws => {
    assert.equal(req.headers.cookie, undefined);
    assert.equal(req.headers['x-serverless-authorization'], 'Bearer synthetic-id-token');
    assert.equal(req.headers['x-classroom-role'], 'student');
    ws.on('message', data => ws.send('actual-game:' + data));
  }));

  const runtimeOrigin = 'http://127.0.0.1:' + await listen(runtime);
  serverGameOrigin = runtimeOrigin;

  let handler;
  const gateway = http.createServer((req, res) => handler.handle(req, res).then(done => {
    if (!done) { res.writeHead(404); res.end(); }
  }));
  gateway.on('upgrade', (req, socket, head) => handler.upgrade(req, socket, head));

  const origin = 'http://127.0.0.1:' + await listen(gateway);
  handler = createServerGameGateway({
    origin,
    hostingOrigin: 'https://synthetic.invalid',
    controlSecret,
    allowLocalUpstream: true,
    call: async (action, p) => {
      if (action === 'exchange') {
        assert.equal(p.ticket, 'synthetic-ticket');
        return {
          session_id: id, session, entry: '/index.html', ttl: 7200,
          role: exchangeRole, class_id: 'synthetic-class',
          host_context: {
            publisher_id: 'server-publisher', game_id: 'quiz-duel',
            game_release: 'server-publisher/quiz-duel@1.0.0', content_sha256: 'a'.repeat(64),
            install_id: 'install-synthetic', run_id: 'run-1', credential_epoch: 0,
            source: 'cloud_server', scope: { class_id: 'synthetic-class', student_id: 'actor-synthetic' },
            capabilities: { events: ['started', 'completed'], checkpoint: 'none' }
          }
        };
      }
      assert.equal(p.session_id, id);
      assert.equal(p.session, session);
      if (action === 'event') {
        recordedEvent = p;
        return { status: 'stored', event_id: p.envelope.event_id };
      }
      if (revoked) {
        const e = Error('revoked');
        e.status = 403;
        throw e;
      }
      return { origin: serverGameOrigin, id_token: 'synthetic-id-token', context: { class_id: 'synthetic-class', role: 'student', actor_id: 'synthetic-student', run_id: 'run-1' } };
    }
  });

  t.after(async () => {
    for (const s of sockets) s.destroy();
    for (const ws of wss.clients) ws.terminate();
    wss.close();
    gateway.closeAllConnections();
    runtime.closeAllConnections();
    await Promise.all([new Promise(r => gateway.close(r)), new Promise(r => runtime.close(r))]);
  });

  // 1. Launch endpoint validation
  assert.equal((await fetch(origin + '/server-game-launch')).status, 405);
  assert.equal((await fetch(origin + '/server-game-launch', {
    method: 'POST',
    headers: { Origin: 'https://attacker.invalid' },
    body: 'ticket=synthetic-ticket'
  })).status, 403);

  // Successful ticket exchange sets HttpOnly, SameSite=Lax cookie and iframe src without session secret in URL
  const launched = await fetch(origin + '/server-game-launch', {
    method: 'POST',
    headers: { Origin: 'https://synthetic.invalid', 'Content-Type': 'application/x-www-form-urlencoded' },
    body: 'ticket=synthetic-ticket'
  });
  assert.equal(launched.status, 200);
  const setCookie = launched.headers.get('set-cookie');
  assert.ok(setCookie, 'Set-Cookie header must be present on launch');
  assert.match(setCookie, /tg_server_game_session=[a-f0-9]{32}\.[A-Za-z0-9_-]+/);
  assert.match(setCookie, /HttpOnly/i);
  assert.match(setCookie, /SameSite=Lax/i);
  assert.match(setCookie, /Path=\/api\/games\/server-sessions\/play\/[a-f0-9]{32}\//);

  const launchHtml = await launched.text();
  assert.ok(launchHtml.includes('55*60*1000'), 'host must refresh before the one-hour gateway session expires');
  assert.ok(launchHtml.includes('/game-server-entry.html?resume=1&game_id='));
  assert.ok(!launchHtml.includes('ticket='), 'refresh URL must contain only scope identifiers, never a ticket');

  assert.match(launchHtml, /frame\.setAttribute\('sandbox','allow-scripts allow-forms'\)/);
  const loadListenerIndex = launchHtml.indexOf("frame.addEventListener('load'");
  const navigationIndex = launchHtml.indexOf('frame.src=source;');
  assert.ok(loadListenerIndex >= 0 && navigationIndex > loadListenerIndex, 'load handler must be installed before iframe navigation');
  assert.ok(launchHtml.includes('https://synthetic.invalid/학생용_프로그램/essay.html'));
  assert.ok(!launchHtml.includes('cloud-games.html'));
  // URL in iframe MUST NOT contain session secret
  assert.ok(launchHtml.includes('const source="' + prefix + '/index.html";'));
  assert.ok(!launchHtml.includes(session));

  // Opaque-origin iframe preflight must be answered before cookie authorization.
  const preflight = await fetch(origin + prefix + '/api/move', {
    method: 'OPTIONS',
    headers: { Origin: 'null', 'Access-Control-Request-Method': 'POST', 'Access-Control-Request-Headers': 'content-type' }
  });
  assert.equal(preflight.status, 204);
  assert.equal(preflight.headers.get('access-control-allow-origin'), 'null');

  // Teacher launch view
  exchangeRole = 'teacher';
  const teacherLaunch = await fetch(origin + '/server-game-launch', {
    method: 'POST',
    headers: { Origin: 'https://synthetic.invalid', 'Content-Type': 'application/x-www-form-urlencoded' },
    body: 'ticket=synthetic-ticket'
  });
  const teacherHtml = await teacherLaunch.text();
  assert.ok(teacherHtml.includes('https://synthetic.invalid/cloud-games.html?class_id=synthetic-class'));
  assert.ok(teacherHtml.includes('게임 관제실'));
  assert.ok(teacherHtml.includes('const source="' + prefix + '/index.html";'));
  assert.ok(!teacherHtml.includes(session));
  exchangeRole = 'student';

  for (const hidden of ['/__thinkgrow_runtime/state', '/%5f%5fthinkgrow_runtime/state']) {
    assert.throws(() => route(prefix + hidden, cookieHeader), /Internal worker control/);
  }

  // 2. Secret-in-URL Negative Boundary: Access with token in URL path must be strictly rejected
  const leakUrl = origin + prefix + '/' + session + '/index.html';
  const leakRes = await fetch(leakUrl, { headers: { cookie: cookieHeader } });
  assert.equal(leakRes.status, 403, 'Path embedding session secret must be rejected');

  // 3. Unauthenticated access without cookie must be rejected
  const noCookieRes = await fetch(origin + prefix + '/index.html');
  assert.equal(noCookieRes.status, 401, 'Request without cookie must return 401');
  assert.equal((await fetch(origin + prefix + '/__thinkgrow/game-sdk.mjs')).status, 401, 'SDK resources also require the session cookie');

  // 4. Request with valid HttpOnly cookie
  const h = { cookie: '__session=primary-secret; ' + cookieHeader, authorization: 'Bearer primary-secret', origin: 'null', 'x-thinkgrow-context': 'forged' };
  const page = await fetch(origin + prefix + '/index.html', { headers: h });
  assert.equal(page.status, 200);
  assert.match(page.headers.get('content-security-policy'), /sandbox allow-scripts allow-forms;/);
  assert.doesNotMatch(page.headers.get('content-security-policy'), /allow-same-origin/);
  const html = await page.text();
  assert.match(html, /Actual synthetic game/);
  assert.ok(html.includes(prefix + '/app.js'));
  assert.match(html, /crossorigin="use-credentials"/, 'proxied scripts must carry the HttpOnly session cookie');
  assert.ok(html.includes(prefix + '/__thinkgrow/game-host-bootstrap.mjs'));
  assert.match(html, /<link crossorigin="use-credentials" rel="stylesheet"/, 'proxied stylesheets must carry the HttpOnly session cookie');
  assert.match(html, /<img crossorigin="use-credentials" src=/, 'proxied images must carry the HttpOnly session cookie');
  assert.ok(html.includes('window.ThinkgrowGame'));
  assert.ok(!html.includes(session), 'DOM script shim must not leak session secret');
  assert.match(html, /credentials:'include'/, 'opaque-origin requests must carry the HttpOnly session cookie');
  assert.match(html, /withCredentials=true/, 'XHR requests must carry the HttpOnly session cookie');
  const sdkBootstrap = await fetch(origin + prefix + '/__thinkgrow/game-host-bootstrap.mjs', { headers: h });
  assert.equal(sdkBootstrap.status, 200);
  assert.match(await sdkBootstrap.text(), /new GameHostSDK/);
  const sdkSource = await fetch(origin + prefix + '/__thinkgrow/game-sdk.mjs', { headers: h });
  assert.equal(sdkSource.status, 200);
  assert.match(await sdkSource.text(), /export class GameHostSDK/);
  assert.equal(sdkSource.headers.get('access-control-allow-origin'), 'null');
  assert.equal(sdkSource.headers.get('access-control-allow-credentials'), 'true');

  const envelope = {
    type: 'THINKGROW_GAME_EVENT', event_id: 'event-start-1', sequence: 1,
    publisher_id: 'server-publisher', game_id: 'quiz-duel',
    game_release: 'server-publisher/quiz-duel@1.0.0', content_sha256: 'a'.repeat(64),
    install_id: 'install-synthetic', run_id: 'run-1', credential_epoch: 0,
    source: 'cloud_server', scope: { class_id: 'synthetic-class', student_id: 'actor-synthetic' },
    event_type: 'started', payload: { resumed: false }, client_claimed_at: new Date().toISOString()
  };
  const eventResponse = await fetch(origin + prefix + '/__thinkgrow/events', {
    method: 'POST', headers: { ...h, 'Content-Type': 'application/json' },
    body: JSON.stringify({ envelope })
  });
  assert.equal(eventResponse.status, 200);
  assert.deepEqual(recordedEvent.envelope, envelope);

  // Static assets and API proxying
  const asset = await fetch(origin + prefix + '/app.js', { headers: h });
  assert.match(await asset.text(), /actualGameLoaded/);
  const moved = await fetch(origin + prefix + '/api/move', { method: 'POST', headers: { ...h, 'Content-Type': 'application/json' }, body: JSON.stringify({ move: 3 }) });
  assert.deepEqual(await moved.json(), { move: 3, class_id: 'synthetic-class' });

  // Disallow external redirection
  const redirected = await fetch(origin + prefix + '/redirect', { headers: h, redirect: 'manual' });
  assert.equal(redirected.status, 502);

  // 5. WebSocket upgrade with cookie transport
  const wsUrl = origin.replace('http:', 'ws:') + prefix + '/socket';
  const socket = new WebSocket(wsUrl, { headers: { cookie: cookieHeader, origin: 'null' } });
  t.after(() => socket.terminate());
  await new Promise((resolve, reject) => { socket.once('open', resolve); socket.once('error', reject); });
  const message = new Promise(resolve => socket.once('message', data => resolve(data.toString())));
  socket.send('move-4');
  assert.equal(await message, 'actual-game:move-4');

  // 6. Revocation closes active WebSockets
  const closed = new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(Error('Revoked socket remained open')), 7500);
    socket.once('close', () => { clearTimeout(timer); resolve(); });
  });
  revoked = true;
  assert.equal((await fetch(origin + prefix + '/index.html', { headers: h })).status, 403);
  await closed;

  // 6b. Authenticated same-instance control endpoint closes active sockets best-effort
  revoked = false;
  const wsUrl2 = origin.replace('http:', 'ws:') + prefix + '/socket2';
  const socket2 = new WebSocket(wsUrl2, { headers: { cookie: cookieHeader, origin: 'null' } });
  t.after(() => socket2.terminate());
  await new Promise((resolve, reject) => { socket2.once('open', resolve); socket2.once('error', reject); });

  const closedFast = new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(Error('Immediate run teardown timed out')), 1000);
    socket2.once('close', () => { clearTimeout(timer); resolve(); });
  });

  const controlUrl = origin + '/api/games/server-sessions/control/terminate-run';
  const unauthenticated = await fetch(controlUrl, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ run_id: 'run-1' })
  });
  assert.equal(unauthenticated.status, 401, 'public callers must not terminate a run');
  const wrongSecret = await fetch(controlUrl, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Authorization: 'Bearer wrong-secret' },
    body: JSON.stringify({ run_id: 'run-1' })
  });
  assert.equal(wrongSecret.status, 401, 'an invalid internal secret must be rejected');
  assert.equal(socket2.readyState, WebSocket.OPEN, 'unauthorized calls must leave active sockets untouched');

  const ctrlRes = await fetch(controlUrl, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + controlSecret },
    body: JSON.stringify({ run_id: 'run-1' })
  });
  assert.equal(ctrlRes.status, 200);
  const ctrlJson = await ctrlRes.json();
  assert.equal(ctrlJson.ok, true);
  assert.equal(ctrlJson.terminated_run, 'run-1');
  assert.ok(ctrlJson.sockets_closed >= 1);
  await closedFast;

  // 7. Security: SSRF to link-local address rejected, wrong origin rejected
  revoked = false;
  const before = seen;
  serverGameOrigin = 'http://169.254.169.254';
  assert.equal((await fetch(origin + prefix + '/index.html', { headers: h })).status, 403);
  assert.equal(seen, before);
  assert.equal((await fetch(origin + prefix + '/index.html', { headers: { ...h, origin: 'https://attacker.invalid' } })).status, 403);

  // 8. Path traversal rejection
  for (const path of [prefix + '/%252e%252e/x', prefix + '/%5cx']) {
    assert.throws(() => route(path, cookieHeader));
  }
});
