'use strict';
// GAME-S2: headless Chromium -> loopback gateway -> synthetic game server. A teacher's game
// screen (sandboxed iframe, Origin: null) uses ThinkgrowGame.library; the gateway answers the
// requests itself and hands them to a fake app. A student's screen has no library.
// Synthetic data only; no network beyond 127.0.0.1.
const assert = require('node:assert/strict'), http = require('node:http');
const {chromium} = require('playwright');
const {createServerGameGateway} = require('../cloud/server_game_gateway');
const listen = s => new Promise(resolve => s.listen(0, '127.0.0.1', () => resolve(s.address().port)));

const GAME = `<!doctype html><html><head></head><body><p id="out">game</p><script>
document.body.dataset.ready = '1';
</script></body></html>`;

(async () => {
  let handler, browser, runtime, gateway;
  const sessions = {
    teacher: {id: 'a'.repeat(32), session: 't'.repeat(43)},
    student: {id: 'b'.repeat(32), session: 's'.repeat(43)},
  };
  const prefixOf = role => '/api/games/server-sessions/play/' + sessions[role].id + '/' + sessions[role].session;
  try {
    const gameRequests = [], libraryOrigins = [], libraryStatuses = [], appCalls = [];
    runtime = http.createServer((req, res) => {
      gameRequests.push(req.method + ' ' + req.url);
      if (req.url === '/index.html') {res.writeHead(200, {'Content-Type': 'text/html'}); res.end(GAME);}
      else {res.writeHead(404); res.end();}
    });
    const upstream = 'http://127.0.0.1:' + await listen(runtime);
    gateway = http.createServer((req, res) => {
      if (req.url === '/fixture') {
        res.writeHead(200, {'Content-Type': 'text/html'});
        res.end('<form action="/server-game-launch" method="post"><input name="ticket" value="teacher"><button>Teacher</button></form>' +
          '<form action="/server-game-launch" method="post"><input name="ticket" value="student"><button>Student</button></form>');
        return;
      }
      if (req.url.endsWith('/__thinkgrow_library')) {
        libraryOrigins.push(req.method + ' ' + String(req.headers.origin));
        res.on('finish', () => libraryStatuses.push(req.url.split('/')[5].slice(0, 1) + ' ' + req.method + ' ' + res.statusCode));
      }
      handler.handle(req, res).then(done => {if (!done) {res.writeHead(404); res.end();}});
    });
    const origin = 'http://127.0.0.1:' + await listen(gateway);

    // Fake app: the shared store of GAME-S1 reduced to what the screen needs.
    const store = new Map();
    const fail = (status, code, message) => Object.assign(Error(message), {status, code});
    function app(p) {
      appCalls.push({session_id: p.session_id, op: p.op});
      const args = p.args;
      if (p.op === 'publish') {
        if (args.kind !== 'question_set') throw fail(403, 'GAME_CONTENT_SHARING_NOT_ALLOWED', '이 게임은 이 종류의 자료를 나눌 수 없습니다.');
        const id = String(store.size + 1).padStart(64, '0');
        store.set(id, {id, game_id: 'synthetic-runner', kind: args.kind, title: args.title, data: args.data, author_name: '선생님'});
        return {id, status: 'published', already_published: false};
      }
      if (p.op === 'list') return {items: [...store.values()].map(({data, ...row}) => row), next_cursor: null};
      if (p.op === 'get') {
        const row = store.get(args.id);
        if (!row) throw fail(404, 'GAME_CONTENT_SHARE_NOT_FOUND', '나눔 중인 게임 자료를 찾을 수 없습니다.');
        return row;
      }
      return {items: []};
    }
    handler = createServerGameGateway({origin, hostingOrigin: origin, allowLocalUpstream: true, call: async (action, p) => {
      if (action === 'library') return app(p);
      const role = action === 'exchange' ? p.ticket : Object.keys(sessions).find(key => sessions[key].id === p.session_id);
      const sharing = role === 'teacher' ? ['question_set'] : [];
      if (action === 'exchange') return {session_id: sessions[role].id, session: sessions[role].session, entry: '/index.html', ttl: 3600, role, class_id: 'synthetic-class', content_sharing: sharing};
      return {origin: upstream, id_token: 'synthetic-token', content_sharing: sharing,
        context: {role, class_id: 'synthetic-class', game_id: 'synthetic-runner', display_name: role === 'teacher' ? '선생님' : '플레이어-0000'}};
    }});

    browser = await chromium.launch(require('./browser_launch_options'));
    const context = await browser.newContext();
    const page = await context.newPage();
    const consoleLines = [];
    page.on('console', m => consoleLines.push(m.text()));
    const enter = async role => {
      await page.goto(origin + '/fixture');
      await page.getByRole('button', {name: role === 'teacher' ? 'Teacher' : 'Student'}).click();
      await page.frameLocator('iframe').locator('body[data-ready="1"]').waitFor({timeout: 15000});
      return page.frames().find(f => f.url().endsWith(prefixOf(role) + '/index.html'));
    };
    const results = {};

    // ---- Teacher ----
    let game = await enter('teacher');
    assert.equal(await game.evaluate(() => window.origin), 'null', 'the game runs in an opaque (sandboxed) origin');
    assert.deepEqual(await game.evaluate(() => [...ThinkgrowGame.library.kinds]), ['question_set']);
    assert.equal(await game.evaluate(() => Object.isFrozen(ThinkgrowGame.library)), true);
    const published = await game.evaluate(() => ThinkgrowGame.library.publish({
      kind: 'question_set', title: '덧셈 달리기', data: {questions: [{q: '1+1=?', a: '2'}]}, rights_confirmed: true, privacy_reviewed: true}));
    assert.equal(published.status, 'published');
    const listed = await game.evaluate(() => ThinkgrowGame.library.list({kind: 'question_set'}));
    assert.deepEqual(listed.items.map(row => row.title), ['덧셈 달리기']);
    const got = await game.evaluate(id => ThinkgrowGame.library.get(id, {purpose: 'import'}), published.id);
    assert.deepEqual(got.data, {questions: [{q: '1+1=?', a: '2'}]});
    results.publishListGet = 'ok';
    // Failures arrive as Error with code, status and the Korean message.
    const refused = await game.evaluate(async () => {
      try {await ThinkgrowGame.library.publish({kind: 'lesson', title: 'x', data: {}}); return 'published';}
      catch (e) {return {name: e.name, code: e.code, status: e.status, message: e.message};}
    });
    assert.deepEqual(refused, {name: 'Error', code: 'GAME_CONTENT_SHARING_NOT_ALLOWED', status: 403, message: '이 게임은 이 종류의 자료를 나눌 수 없습니다.'});
    const missing = await game.evaluate(async () => {
      try {await ThinkgrowGame.library.get('9'.repeat(64)); return 'found';} catch (e) {return e.code + ' ' + e.status;}
    });
    assert.equal(missing, 'GAME_CONTENT_SHARE_NOT_FOUND 404');
    results.errors = [refused.code, missing];
    // Every request came from the sandbox (Origin: null) as a CORS POST, after a preflight.
    assert.ok(libraryOrigins.length >= 5, JSON.stringify(libraryOrigins));
    assert.ok(libraryOrigins.every(line => line === 'POST null' || line === 'OPTIONS null'), JSON.stringify(libraryOrigins));
    assert.ok(libraryOrigins.includes('OPTIONS null'), 'a preflight was sent');
    assert.ok(appCalls.every(call => call.session_id === sessions.teacher.id));
    assert.equal(gameRequests.filter(line => line.includes('__thinkgrow')).length, 0, 'nothing reached the game server');
    results.origins = [...new Set(libraryOrigins)];

    // ---- Student ----
    const callsBefore = appCalls.length;
    game = await enter('student');
    assert.equal(await game.evaluate(() => typeof ThinkgrowGame.library), 'undefined');
    assert.equal(await game.evaluate(() => typeof ThinkgrowGame), 'object');
    // A hand-made request from the student's game: the gateway answers 404 (without CORS headers,
    // like every private path), so the game only sees a failed fetch.
    const direct = await game.evaluate(async path => {
      try {
        const r = await fetch(path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{"op":"list","args":{}}'});
        return 'status ' + r.status;
      } catch (e) {return 'failed ' + e.name;}
    }, prefixOf('student') + '/__thinkgrow_library');
    assert.equal(direct, 'failed TypeError');
    assert.equal(libraryStatuses.at(-1), 'b POST 404');
    assert.equal(appCalls.length, callsBefore, 'a student request never reached the app');
    results.student = {library: 'undefined', directPost: direct};
    await context.close();

    console.log(JSON.stringify(results, null, 1));
    const cspErrors = consoleLines.filter(l => /Content Security Policy|Refused/i.test(l));
    cspErrors.forEach(line => console.log('console: ' + line.slice(0, 200)));
    assert.equal(cspErrors.length, 0);
    console.log(JSON.stringify({serverGameLibraryBrowser: 'passed'}));
  } finally {
    if (browser) await browser.close();
    if (handler) handler.close();
    for (const server of [gateway, runtime]) if (server) {server.closeAllConnections(); await new Promise(r => server.close(r));}
  }
})().catch(e => {console.error(e); process.exitCode = 1;});
