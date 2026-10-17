const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const vm = require('node:vm');
const { spawn } = require('node:child_process');
const { once } = require('node:events');
const crypto = require('node:crypto');
const Rules = require('../public/js/game-rules');

const map = { title: 'test', rules: { speed: 'FAST', timeLimit: 5, maxLives: 3 }, questions: [{ statement: 'test', correctAnswer: 'O', explanation: '' }] };
function progress() { return { ...Rules.createProgress(map.rules), startedAt: 1000 }; }
const event = (timeMs, distance, body = {}) => ({ timeMs, distance, ...body });

test('server scoring ignores forged totals, rejects invalid order, replay and early finish', () => {
  const course = Rules.createCourse(map, () => 0.9);
  const p = progress();
  const apply = (kind, data) => Rules.applyEvent(map, course, p, kind, data, 20000);
  assert.ok(apply('gate', event(2000, 65, { qIndex: -1, choice: 'O' })));
  assert.ok(apply('gate', event(2000, 65, { qIndex: 1, choice: 'O' })));
  assert.ok(apply('gate', event(0, 65, { qIndex: 0, choice: 'O' })));
  assert.ok(apply('gate', event(2000, 65, { qIndex: 0, choice: 'invalid' })));
  assert.equal(apply('gate', event(2000, 65, { qIndex: 0, choice: 'X', isCorrect: true, score: 999999, lives: 99 })), null);
  assert.equal(p.score, 0);
  assert.equal(p.lives, 2);
  assert.equal(p.answers[0].isCorrect, false);
  assert.ok(apply('gate', event(2000, 65, { qIndex: 0, choice: 'O' })));
  assert.ok(apply('finish', event(2100, 66)));
  assert.equal(apply('finish', event(4000, 115, { finalScore: 888888, remainingLives: 99 })), null);
  assert.equal(p.score, 0);
  assert.equal(p.lives, 2);
  assert.equal(p.endReason, 'completed');
  assert.ok(apply('interaction', event(4000, 115, { objectId: course.objects[0].id })));
});

test('coins, bonus lives, shield, obstacles and boost use one-use course objects', () => {
  const p = progress();
  const course = { base: 15, finishDist: 1000, gateDist: [900], objects: [] };
  const add = (id, type, itemType) => course.objects.push({ id, type, itemType, d: 100 });
  for (let i = 0; i < 15; i++) add('coin' + i, 'coin');
  add('shield', 'item', 'SHIELD'); add('hit', 'obstacle'); add('hit2', 'obstacle');
  add('boost', 'item', 'BOOST'); add('break', 'obstacle');
  const apply = id => Rules.applyEvent(map, course, p, 'interaction', event(10000, 100, { objectId: id }), 20000);
  for (let i = 0; i < 15; i++) assert.equal(apply('coin' + i), null);
  assert.equal(p.score, 150); assert.equal(p.lives, 4);
  assert.ok(apply('coin0')); assert.ok(apply('invented'));
  assert.equal(apply('shield'), null); assert.equal(apply('hit'), null);
  assert.equal(p.shield, false); assert.equal(p.lives, 4);
  assert.equal(apply('hit2'), null); assert.equal(p.lives, 3);
  assert.equal(apply('boost'), null); assert.equal(apply('break'), null);
  assert.equal(p.score, 175); assert.equal(p.lives, 3);
  const restored = Rules.snapshot(p);
  assert.equal(restored.coinCount, 15); assert.equal(restored.consumed.length, 20);
});

test('elimination is derived from lives and cannot be submitted as a completion', () => {
  const oneLifeMap = { ...map, rules: { ...map.rules, maxLives: 1 } };
  const p = { ...Rules.createProgress(oneLifeMap.rules), startedAt: 1000 };
  const course = Rules.createCourse(oneLifeMap);
  assert.equal(Rules.applyEvent(oneLifeMap, course, p, 'gate', event(3000, 65, { qIndex: 0, choice: 'X' }), 20000), null);
  assert.equal(p.eliminated, true); assert.equal(p.finished, false); assert.equal(p.endReason, 'eliminated');
  assert.ok(Rules.applyEvent(oneLifeMap, course, p, 'finish', event(5000, 115), 20000));
});

const gameSource = fs.readFileSync(path.join(__dirname, '../public/js/game.js'), 'utf8');
function sourceFunction(name) {
  const at = gameSource.indexOf('function ' + name + '(');
  assert.ok(at >= 0, name);
  const start = gameSource.slice(at - 6, at) === 'async ' ? at - 6 : at;
  return gameSource.slice(start, gameSource.indexOf('\n}', at) + 2);
}
function clientContext() {
  const elements = {}, intervals = new Map(), timeouts = new Map(), storage = new Map();
  let id = 0;
  const c = {
    S: { state: 'run', score: 100, lives: 3, answers: [] }, game: { ...map }, ROOM: '', DEMO_MAP: null, NICK: 'test', session: null, socket: null,
    gamePath: path => '/' + String(path).replace(/^\/+/, ''),
    countdownInterval: null, countdownTimeout: null, countdownVersion: 0,
    $: key => elements[key] ||= { style: {}, textContent: '' }, overlay: { style: {}, innerHTML: '' },
    stopBGM() {}, startBGM() {}, hideExpl() {}, updateHud() {}, playTone() {}, applyTheme() {},
    initRun(resume) { c.S = { state: 'run', score: 0, lives: 3, answers: [], ...resume }; },
    sfx: { finish() {}, monsterRoar() {} }, monsterGroup: {}, monsterBlob: {}, esc: String,
    sessionStorage: { getItem: k => storage.get(k) || null, setItem: (k, v) => storage.set(k, v), removeItem: k => storage.delete(k) },
    skey: () => 'test', showWaiting(msg) { c.overlay.innerHTML = msg; },
    setInterval(fn) { intervals.set(++id, fn); return id; }, clearInterval(k) { intervals.delete(k); },
    setTimeout(fn) { timeouts.set(++id, fn); return id; }, clearTimeout(k) { timeouts.delete(k); },
  };
  vm.createContext(c);
  for (const name of ['cancelCountdown', 'endRun', 'countdownThen', 'persist', 'reportAction', 'boot']) vm.runInContext(sourceFunction(name), c);
  return { c, intervals, timeouts, storage };
}

test('demo completion and elimination both render results without a student session', () => {
  for (const reason of ['completed', 'eliminated']) {
    const { c, storage } = clientContext();
    assert.doesNotThrow(() => c.endRun(reason));
    assert.equal(c.S.state, 'over');
    assert.match(c.overlay.innerHTML, reason === 'completed' ? /레이스 완주/ : /라이프 소진/);
    assert.equal(storage.size, 0);
  }
});

test('teacher end cancels interval and timeout, including already queued countdown callbacks', () => {
  for (const timeoutPhase of [false, true]) {
    const { c, intervals, timeouts } = clientContext();
    c.countdownThen(null, null);
    const tick = [...intervals.values()][0];
    let queued = tick;
    if (timeoutPhase) { tick(); tick(); tick(); queued = [...timeouts.values()][0]; }
    c.endRun('stopped', false);
    assert.equal(intervals.size, 0); assert.equal(timeouts.size, 0);
    queued();
    assert.equal(c.S.state, 'over');
    assert.match(c.overlay.innerHTML, /선생님이 수업을 종료/);
    assert.doesNotMatch(c.overlay.innerHTML, /레이스 완주/);
  }
});

test('lobby saves reconnect credentials immediately and uses the latest identity', async () => {
  const { c, storage } = clientContext();
  const handlers = {}, requests = [];
  c.ROOM = 'ABC123'; c.S = null;
  c.io = () => ({
    connected: true,
    on(name, cb) { handlers[name] = cb; },
    emit(name, body, cb) {
      assert.equal(name, 'room:join'); requests.push(body);
      cb({ studentId: 'student-1', reconnectToken: 'secret', nickname: 'test', status: 'WAITING', game: map, progress: {} });
    },
  });
  await c.boot(); handlers.connect();
  assert.equal(JSON.parse(storage.get('test')).reconnectToken, 'secret');
  handlers.disconnect(); handlers.connect();
  assert.equal(requests[1].studentId, 'student-1');
  assert.equal(requests[1].reconnectToken, 'secret');
});

test('real HTTP and Socket.IO: host recovery, ownership, player authentication, authoritative scoring and closure', { timeout: 30000 }, async t => {
  const { PrismaClient } = require('@prisma/client');
  const { io } = require('socket.io-client');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'edurun-tests-'));
  const databaseUrl = 'file:' + path.join(dir, 'test.db').replace(/\\/g, '/');
  const db = new PrismaClient({ datasources: { db: { url: databaseUrl } } });
  let child;
  let childErrors = '';
  const sockets = [];
  t.after(async () => {
    sockets.forEach(s => s.disconnect());
    if (child && child.exitCode === null) { const exited = once(child, 'exit'); child.kill(); await exited; }
    await db.$disconnect();
    const resolved = path.resolve(dir);
    if (path.dirname(resolved) === path.resolve(os.tmpdir()) && path.basename(resolved).startsWith('edurun-tests-')) fs.rmSync(resolved, { recursive: true, force: true });
  });
  const sql = fs.readFileSync(path.join(__dirname, '../prisma/migrations/20261013194455_init/migration.sql'), 'utf8');
  for (const statement of sql.split(';').filter(x => x.trim())) await db.$executeRawUnsafe(statement);
  const checksum = crypto.createHash('sha256').update(sql).digest('hex');
  await db.$executeRawUnsafe(`CREATE TABLE "_prisma_migrations" (
    "id" VARCHAR(36) NOT NULL PRIMARY KEY, "checksum" VARCHAR(64) NOT NULL,
    "finished_at" DATETIME, "migration_name" VARCHAR(255) NOT NULL, "logs" TEXT,
    "rolled_back_at" DATETIME, "started_at" DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "applied_steps_count" INTEGER UNSIGNED NOT NULL DEFAULT 0)`);
  await db.$executeRawUnsafe(`INSERT INTO "_prisma_migrations" (id,checksum,finished_at,migration_name,started_at,applied_steps_count) VALUES ('${crypto.randomUUID()}','${checksum}',CURRENT_TIMESTAMP,'20261013194455_init',CURRENT_TIMESTAMP,1)`);
  child = spawn(process.execPath, ['server.js'], { cwd: path.join(__dirname, '..'), env: { ...process.env, PORT: '0', DATABASE_URL: databaseUrl }, stdio: ['ignore', 'pipe', 'pipe'] });
  const url = await new Promise((resolve, reject) => {
    let output = '';
    const timer = setTimeout(() => reject(new Error('Test server startup timed out: ' + output)), 10000);
    child.stdout.on('data', chunk => { output += chunk; const match = output.match(/http:\/\/(?:localhost|127\.0\.0\.1):(\d+)/); if (match) { clearTimeout(timer); resolve(match[0]); } });
    child.stderr.on('data', chunk => { output += chunk; });
    child.once('error', err => { clearTimeout(timer); reject(err); });
    child.once('exit', code => { clearTimeout(timer); reject(new Error('Test server exited: ' + code + ' ' + output)); });
  });
  const request = (route, cookie, body) => fetch(url + '/api' + route, { method: body ? 'POST' : 'GET', headers: { 'Content-Type': 'application/json', ...(cookie ? { Cookie: cookie } : {}) }, body: body ? JSON.stringify(body) : undefined });
  child.stderr.on('data', chunk => { childErrors += chunk; });
  const register = async email => {
    const res = await request('/auth/register', null, { email, password: 'test-password-123', displayName: 'test' });
    assert.equal(res.status, 200, `${await res.text()} ${childErrors}`);
    return res.headers.get('set-cookie').split(';')[0];
  };
  const cookie = await register('owner@example.test');
  const otherCookie = await register('other@example.test');
  assert.equal((await request('/rooms')).status, 401);
  const savedMap = await (await request('/maps', cookie, { ...map, isPublic: false })).json();
  const makeRoom = async () => (await request('/rooms', cookie, { mapId: savedMap.id })).json();
  const room = await makeRoom();
  const recovered = await (await request('/rooms', cookie)).json();
  assert.equal(recovered[0].hostToken, room.hostToken);
  assert.deepEqual(await (await request('/rooms', otherCookie)).json(), []);
  const connect = async () => {
    const socket = io(url, { transports: ['websocket'], forceNew: true, reconnection: false });
    sockets.push(socket); await once(socket, 'connect'); return socket;
  };
  const emit = (socket, name, data) => socket.timeout(2000).emitWithAck(name, data);
  const student = await connect(), outsider = await connect(), host = await connect();
  const identity = await emit(student, 'room:join', { roomCode: room.roomCode, nickname: 'student' });
  assert.ok(identity.reconnectToken);
  const forged = { roomCode: room.roomCode, studentId: identity.studentId, qIndex: 0, choice: 'O', timeMs: 2000, distance: 65, score: 999999 };
  assert.ok((await emit(outsider, 'player:passed_gate', forged)).error);
  assert.ok((await emit(outsider, 'player:passed_gate', null)).error);
  assert.ok((await emit(student, 'player:passed_gate', forged)).error);
  assert.ok((await emit(outsider, 'room:join', { roomCode: room.roomCode, studentId: identity.studentId })).error);
  const reconnected = await connect();
  const restored = await emit(reconnected, 'room:join', { roomCode: room.roomCode, studentId: identity.studentId, reconnectToken: identity.reconnectToken });
  assert.equal(restored.studentId, identity.studentId);
  let dashboard = await emit(host, 'host:join', recovered[0]);
  assert.equal(dashboard.snapshot.studentCount, 1);
  assert.equal((await emit(host, 'game:start_signal', room)).ok, true);
  assert.ok((await emit(host, 'game:start_signal', room)).error);
  assert.ok((await emit(student, 'player:passed_gate', forged)).error);
  const stoppedEvent = once(reconnected, 'game:ended');
  assert.equal((await emit(host, 'game:end', room)).ok, true);
  const [stoppedPayload] = await stoppedEvent;
  assert.equal(stoppedPayload.progress.endReason, 'stopped');
  assert.equal(stoppedPayload.progress.score, 0);
  assert.ok((await emit(reconnected, 'player:passed_gate', forged)).error);
  dashboard = await emit(host, 'host:join', room);
  assert.equal(dashboard.snapshot.count.finished, 0);
  assert.equal(dashboard.snapshot.count.stopped, 1);
  assert.equal(dashboard.snapshot.students[0].endReason, 'stopped');
  assert.equal(dashboard.snapshot.students[0].score, 0);
  const closedRestore = await emit(reconnected, 'room:join', { roomCode: room.roomCode, studentId: identity.studentId, reconnectToken: identity.reconnectToken });
  assert.equal(closedRestore.progress.endReason, 'stopped');

  const race = await makeRoom();
  const racer = await connect();
  await emit(racer, 'room:join', { roomCode: race.roomCode, nickname: 'racer' });
  await emit(host, 'game:start_signal', race);
  assert.ok((await emit(racer, 'player:finished', event(0, 0, { finalScore: 999999 }))).error);
  await new Promise(resolve => setTimeout(resolve, 5300));
  const gate = await emit(racer, 'player:passed_gate', event(2000, 65, { qIndex: 0, choice: 'O', score: 999999, lives: 99, isCorrect: false }));
  assert.equal(gate.ok, true);
  assert.equal(gate.progress.score, 120); assert.equal(gate.progress.lives, 3);
  assert.ok((await emit(racer, 'player:passed_gate', event(2000, 65, { qIndex: 0, choice: 'O' }))).error);
  const finish = await emit(racer, 'player:finished', event(4000, 115, { finalScore: 999999, remainingLives: 99 }));
  assert.equal(finish.ok, true); assert.equal(finish.progress.score, 120); assert.equal(finish.progress.finished, true);
  const final = await emit(host, 'host:join', race);
  assert.equal(final.snapshot.count.finished, 1); assert.equal(final.snapshot.students[0].score, 120);
});
