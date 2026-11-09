'use strict';
// Controlled VM adapter tests. Real Firestore/auth boundaries are covered in stage5.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname, '../cloud/site/game-sdk-cloud.js'), 'utf8');
const settle = () => new Promise(resolve => setImmediate(resolve));
function fixture(options = {}) {
  const buttons = [{disabled: false}, {disabled: false}], events = {}, requests = [], elements = [];
  const tags = {playerNameTag: {}, playerTag: {}};
  const document = {
    querySelectorAll: () => buttons, getElementById: id => tags[id],
    body: {append() {}},
    createElement(tag) { const item = {tag, style: {}, setAttribute() {}, append() {}}; elements.push(item); return item; }
  };
  const parent = {}, window = {parent, addEventListener(name, callback) { events[name] = callback; }};
  let mode = options.mode;
  const session = {class_id: 'class-a', run_id: 'run-a', student_name: '서버 확인 학생', next_sequence: 1, progress: options.progress || {}};
  if (options.progress) session.next_sequence = options.progress.sequence + 1;
  async function fetch(url, init) {
    requests.push({url, init});
    if (url.includes('mini-session')) return {ok: mode !== 'no-session', status: 401, json: async () => mode === 'no-session' ? {error: '로그인 필요'} : session};
    if (mode === 'offline') throw Error('합성 네트워크 끊김');
    if (mode === 'closed') return {ok: false, status: 409, json: async () => ({error: '방이 종료됨'})};
    const body = JSON.parse(init.body);
    return {ok: true, status: 200, json: async () => ({status: 'saved', sequence: body.sequence,
      ...(body.event_type === 'answer' ? {verified: true, is_correct: body.answer === '1/6'} : {})})};
  }
  const location = {pathname: '/games/fraction_blitz/index.html', search: '?class_id=class-a&student_id=spoof&student_name=spoof', origin: 'https://school.example.invalid'};
  vm.runInNewContext(source, {window, document, location, fetch, URLSearchParams, Set, JSON, Error});
  let started = 0;
  window.ClassroomGame.init(() => { started++; });
  return {sdk: window.ClassroomGame, requests, buttons, events, elements, tags, parent, location,
    mode(value) { mode = value; }, started: () => started};
}
test('server identity and class only; start, zero score, finish and replay stay ordered', async () => {
  const f = fixture(); await settle();
  assert.equal(f.sdk.studentName, '서버 확인 학생');
  assert.equal(f.tags.playerNameTag.textContent, '서버 확인 학생');
  f.sdk.submitScore(0); f.sdk.submitScore(0, {combo: 0}); f.sdk.finishGame(12); f.sdk.submitScore(0); await settle();
  const bodies = f.requests.filter(r => r.init.method === 'POST').map(r => JSON.parse(r.init.body));
  assert.deepEqual(bodies.map(b => b.event_type), ['start', 'score', 'finish', 'start']);
  assert.deepEqual(bodies.map(b => b.sequence), [1, 2, 3, 4]);
  for (const b of bodies) { assert.equal(b.student_id, undefined); assert.equal(b.student_name, undefined); assert.equal(b.class_id, 'class-a'); }
  assert(f.requests.every(r => r.url.startsWith('/api/games/fraction_blitz/') && r.init.credentials === 'same-origin'));
});
test('network failure is visible, locks replay and retries the identical idempotency payload', async () => {
  const f = fixture(); await settle(); f.mode('offline'); f.sdk.submitScore(0); await settle();
  assert(f.buttons.every(b => b.disabled));
  const retry = f.elements.find(e => e.tag === 'button'); assert.equal(retry.hidden, false);
  const original = f.requests.at(-1).init.body;
  f.mode('ok'); retry.onclick(); await settle();
  assert.equal(f.requests.at(-1).init.body, original);
  assert(f.buttons.every(b => !b.disabled));
});
test('answer events use the authenticated ordered queue and show server verification', async () => {
  const f = fixture(); await settle();
  f.sdk.submitScore(0);f.sdk.submitAnswer(0, '1/6');f.sdk.finishGame(12);await settle();await settle();
  const bodies=f.requests.filter(r=>r.init.method==='POST').map(r=>JSON.parse(r.init.body));
  assert.deepEqual(bodies.map(body=>body.event_type),['start','answer','finish']);
  assert.equal(bodies[1].question_id,0);assert.equal(bodies[1].answer,'1/6');
  assert.equal(bodies[1].class_id,'class-a');assert.equal(bodies[1].student_id,undefined);
  const status=f.elements.find(e=>e.tag==='span');
  assert.match(status.textContent,/답안을 서버가 확인해 저장했습니다/);
});
test('closed room is terminal and cannot be silently retried as saved', async () => {
  const f = fixture(); await settle(); f.mode('closed'); f.sdk.submitScore(0); await settle();
  assert(f.buttons.every(b => b.disabled));
  assert.equal(f.elements.find(e => e.tag === 'button').hidden, true);
  assert(f.elements.some(e => String(e.textContent).includes('새 QR')));
  const count = f.requests.length; f.sdk.finishGame(20); await settle(); assert.equal(f.requests.length, count);
});
test('missing login never enables start or writes a fallback identity', async () => {
  const f = fixture({mode: 'no-session'}); await settle(); f.sdk.submitScore(0); await settle();
  assert.equal(f.sdk.isInitialized, false); assert(f.buttons.every(b => b.disabled)); assert.equal(f.requests.length, 1);
});
test('only the actual same-origin parent can request a start', async () => {
  const f = fixture(); await settle();
  const send = (origin, from) => f.events.message({origin, source: from, data: {type: 'CLASSROOM_GAME_START'}});
  send('https://foreign.invalid', f.parent); send(f.location.origin, {}); assert.equal(f.started(), 0);
  send(f.location.origin, f.parent); assert.equal(f.started(), 1);
});
test('reload closes an interrupted attempt at its last acknowledged score', async () => {
  const f = fixture({progress: {status: 'playing', sequence: 3, score: 42}}); await settle();
  const body = JSON.parse(f.requests.at(-1).init.body);
  assert.equal(body.event_type, 'finish'); assert.equal(body.sequence, 4); assert.equal(body.score, 42);
});
test('deployed adapter contains no local-server fallback or wildcard messaging', () => {
  assert(!source.includes('localhost')); assert(!source.includes('/api/game/score')); assert(!source.includes('STD-01'));
  assert(!source.includes("postMessage(payload, '*')"));
});
