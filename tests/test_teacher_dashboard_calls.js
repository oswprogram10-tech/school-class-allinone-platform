// 3-a-4: the teacher dashboard asks for its data at most six requests at a time, in a fixed order,
// and draws the to-do card (and the cards that need only the same four kinds of data) before the
// student and learning-result data has answered.
// Runs the real dashboard() from essay.js in a vm with a fake DOM and a fake fetch whose answers the
// test releases by hand. The finished screen is compared with tests/fixtures/teacher_dashboard_calls.json
// (written from the code before the change; TEACHER_DASHBOARD_WRITE=1 rewrites it).
// Synthetic data only; no network, no server.
process.env.TZ = 'Asia/Seoul';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const ROOT = path.join(__dirname, '..');
const ESSAY = fs.readFileSync(path.join(ROOT, '학생용_프로그램/essay.js'), 'utf8');
// dashboard() lives in essay-dashboard.js, which the page runs right after essay.js (plan 5-3).
const DASHBOARD = fs.readFileSync(path.join(ROOT, '학생용_프로그램/essay-dashboard.js'), 'utf8');
const FIXTURE = path.join(__dirname, 'fixtures/teacher_dashboard_calls.json');
const WRITE = process.env.TEACHER_DASHBOARD_WRITE === '1';
const recorded = WRITE || !fs.existsSync(FIXTURE) ? {} : JSON.parse(fs.readFileSync(FIXTURE, 'utf8'));
const written = {};

// ---------------------------------------------------------------- fake DOM
const SKIP_KEYS = new Set(['tagName', 'children', 'dataset', 'style', 'parentNode', 'classList', '_text', '_attrs', 'hidden', 'className']);
class Element {
  constructor(tag) {
    this.tagName = String(tag).toUpperCase();
    this.children = [];
    this.dataset = {};
    this.style = {};
    this.hidden = false;
    this.className = '';
    this.parentNode = null;
    this._text = '';
    this._attrs = {};
    const names = new Set();
    this.classList = {add: v => names.add(v), remove: v => names.delete(v), contains: v => names.has(v), toggle: (v, on) => (on ? names.add(v) : names.delete(v))};
  }
  set textContent(value) { this._text = String(value ?? ''); this.children.forEach(c => { c.parentNode = null; }); this.children = []; }
  get textContent() { return this._text + this.children.map(c => c.textContent).join(''); }
  append(...nodes) { nodes.forEach(n => { if (n && typeof n === 'object') { if (n.parentNode) n.parentNode.removeChild(n); n.parentNode = this; } }); this.children.push(...nodes); }
  prepend(...nodes) { nodes.forEach(n => { if (n.parentNode) n.parentNode.removeChild(n); n.parentNode = this; }); this.children.unshift(...nodes); }
  removeChild(node) { const at = this.children.indexOf(node); if (at >= 0) this.children.splice(at, 1); node.parentNode = null; return node; }
  insertBefore(node, ref) {
    if (node.parentNode) node.parentNode.removeChild(node);
    node.parentNode = this;
    const at = this.children.indexOf(ref);
    if (at < 0) this.children.push(node); else this.children.splice(at, 0, node);
    return node;
  }
  replaceChildren(...nodes) { this._text = ''; this.children.forEach(c => { c.parentNode = null; }); this.children = []; this.append(...nodes); }
  setAttribute(name, value) { this._attrs[name] = String(value); }
  getAttribute(name) { return this._attrs[name] ?? null; }
  addEventListener() {}
  removeEventListener() {}
  focus() {}
  matches(sel) {
    if (sel.startsWith('.')) return String(this.className || '').split(' ').includes(sel.slice(1));
    return this.tagName === sel.toUpperCase();
  }
  closest(sel) { for (let n = this; n; n = n.parentNode) if (n.matches(sel)) return n; return null; }
  all() { return this.children.flatMap(c => [c, ...(c.all ? c.all() : [])]); }
  querySelector(sel) { return this.all().find(n => n.matches(sel)) || null; }
  querySelectorAll(sel) { return this.all().filter(n => n.matches(sel)); }
}

// Text plus structure, so a changed tag, class or attribute shows up too.
function serialize(node) {
  if (node === null || node === undefined) return '';
  const props = Object.keys(node).filter(k => !SKIP_KEYS.has(k) && typeof node[k] !== 'function').sort().map(k => ` ${k}=${JSON.stringify(node[k])}`);
  const attrs = Object.keys(node._attrs).sort().map(k => ` ${k}=${JSON.stringify(node._attrs[k])}`);
  const klass = node.className ? ` class=${JSON.stringify(node.className)}` : '';
  const hidden = node.hidden ? ' hidden' : '';
  const style = Object.keys(node.style).length ? ` style=${JSON.stringify(node.style)}` : '';
  return `<${node.tagName.toLowerCase()}${klass}${hidden}${props.join('')}${attrs.join('')}${style}>${node._text}${node.children.map(serialize).join('')}</${node.tagName.toLowerCase()}>`;
}

// ---------------------------------------------------------------- synthetic data
const FIXED_NOW = Date.parse('2026-06-10T03:00:00Z');
const ROOMS = [
  {id: 'c1', name: '합성 1반', owner: true},
  {id: 'c2', name: '합성 2반', owner: false, permissions: ['read', 'grade', 'analyze']},
  {id: 'c3', name: '합성 3반', owner: false, permissions: ['read']},
];
const ASSIGNMENTS = [
  {id: 'a1', class_id: 'c1', title: '합성 과제 하나', state: 'active', due_at: '2026-06-09T00:00:00Z'},
  {id: 'a2', class_id: 'c2', title: '합성 과제 둘', state: 'active', due_at: '2026-06-14T00:00:00Z'},
  {id: 'a3', class_id: 'c1', title: '합성 예정 과제', state: 'scheduled', due_at: '2026-06-20T00:00:00Z'},
  {id: 'a4', class_id: 'c2', title: '합성 종료 과제', state: 'closed', due_at: '2026-05-01T00:00:00Z'},
];
const SETUP = {completed: true, revision: 3, document: {device_test: {status: 'passed', date: '2026-06-01'}, network: {status: 'not_tested'}}, policy: {approved: false}};
const HELP_ONE = {id: 'h1', class_id: 'c1', context_type: 'assignment', context_id: 'a1', context_title: '합성 과제 하나', student_id: 's2', student_name: '나온', status: 'requested', status_label: '도움 요청', active: true, requested_at: '2026-06-09T05:00:00Z'};
const HELP_TWO = {id: 'h2', class_id: 'c1', context_type: 'assignment', context_id: 'a1', context_title: '합성 과제 하나', student_id: 's1', student_name: '가온', status: 'acknowledged', status_label: '확인함', active: true, requested_at: '2026-06-08T05:00:00Z', acknowledged_at: '2026-06-08T06:00:00Z', acknowledged_by: '합성 교사'};
const HELP_ONE_DONE = {...HELP_ONE, status: 'resolved', status_label: '지원 완료', active: false, resolved_at: '2026-06-10T02:00:00Z', resolved_by: '합성 교사', updated_at: '2026-06-10T02:00:00Z'};
const ANSWERS = {
  'submissions?assignment_id=a1': {students: [
    {student_id: 's1', submission_status: 'submitted', grading_status: 'pending', submitted_at: '2026-06-08T01:00:00Z'},
    {student_id: 's2', submission_status: 'not_submitted'},
  ]},
  'submissions?assignment_id=a2': {students: [
    {student_id: 's3', submission_status: 'submitted', grading_status: 'graded', submitted_at: '2026-06-07T01:00:00Z'},
    {student_id: 's4', submission_status: 'submitted', grading_status: 'pending', submitted_at: '2026-06-09T01:00:00Z'},
    {student_id: 's1', submission_status: 'not_submitted'},
  ]},
  'help-requests?class_id=c1': {class_id: 'c1', class_name: '합성 1반', items: [HELP_ONE, HELP_TWO]},
  'help-requests?class_id=c2': {class_id: 'c2', class_name: '합성 2반', items: []},
  'help-requests?class_id=c3': {class_id: 'c3', class_name: '합성 3반', items: []},
  'general-tasks?class_id=c1': [{id: 'g1', status: 'published', title: '합성 일반 과제', stats: {completed: 2}, due_at: '2026-06-12T00:00:00Z'}, {id: 'g2', status: 'draft', title: '초안', stats: {completed: 5}}],
  'general-tasks?class_id=c2': [],
  'peer-reviews-teacher?assignment_id=a1&status=pending_review': [{status: 'pending_review', created_at: '2026-06-07T00:00:00Z'}],
  'peer-reviews-teacher?assignment_id=a2&status=pending_review': [],
  'students?class_id=c1': [{id: 's1', number: 1, name: '가온'}, {id: 's2', number: 2, name: '나온'}],
  'students?class_id=c2': [{id: 's3', number: 1, name: '다온'}, {id: 's4', number: 2, name: '라온'}, {id: 's1', number: 3, name: '가온'}],
  'students?class_id=c3': [{id: 's5', number: 1, name: '마온'}],
  'statistics?class_id=c1': {groups: [{problem: '합성 문항', mode: 'score', mean: 7.5, sample_students: 1, records: [{student_id: 's1', maximum: 10}], rubrics: [{id: 'r1', label: '기준 하나', max_score: 10}], criterion_means: {r1: 7}}]},
  'statistics?class_id=c2': {groups: []},
};
// The order the six kinds of request must leave in, with the base data above.
const EXPECTED_ORDER = [
  'submissions?assignment_id=a1', 'submissions?assignment_id=a2',
  'help-requests?class_id=c1', 'help-requests?class_id=c2', 'help-requests?class_id=c3',
  'general-tasks?class_id=c1', 'general-tasks?class_id=c2',
  'peer-reviews-teacher?assignment_id=a1&status=pending_review', 'peer-reviews-teacher?assignment_id=a2&status=pending_review',
  'students?class_id=c1', 'students?class_id=c2', 'students?class_id=c3',
  'statistics?class_id=c1', 'statistics?class_id=c2',
];
const FIRST_FOUR = EXPECTED_ORDER.slice(0, 9);
const LAST_TWO = EXPECTED_ORDER.slice(9);
const BODIES = [['핵심 요약', 'summaryBody'], ['지금 처리할 일', 'actionBody'], ['과제 진행', 'assignmentBody'], ['학습 결과', 'learningBody'], ['처음 설정 남은 일', 'readinessBody'], ['학생 현황', 'studentBody'], ['기능 영역', 'featureBody']];
const EARLY = ['actionBody', 'assignmentBody'];
const LATE = ['summaryBody', 'learningBody', 'readinessBody', 'studentBody', 'featureBody'];
const FIRST_SCOPE = '접근 가능한 학급 범위를 확인하는 중입니다.';

// ---------------------------------------------------------------- harness
function harness({rooms = ROOMS, assignments = ASSIGNMENTS} = {}) {
  const elements = {};
  for (const id of ['workspace', 'notice', 'auth', 'identity', 'logout', 'login-form', 'register-form', 'recovery-form']) elements[id] = new Element('div');
  const log = [];       // every request: {path, method, seq}
  const waiting = [];   // essay requests not answered yet
  const heroUpdates = [];
  let seq = 0;
  const FixedDate = class extends Date {
    constructor(...args) { if (args.length) super(...args); else super(FIXED_NOW); }
    static now() { return FIXED_NOW; }
  };
  const context = vm.createContext({
    console,
    Date: FixedDate,
    document: {
      body: {dataset: {role: 'teacher'}, classList: {add() {}, remove() {}, toggle() {}, contains: () => false}, append() {}},
      getElementById: id => elements[id] || null,
      createElement: tag => new Element(tag),
      createElementNS: (_ns, tag) => new Element(tag),
      createTextNode: text => { const node = new Element('span'); node.textContent = text; return node; },
      querySelector: () => null,
      querySelectorAll: () => [],
      addEventListener() {},
    },
    window: {THINK_GROW_CLOUD: false, addEventListener() {}, removeEventListener() {}, location: {assign() {}, reload() {}}},
    location: {search: '', pathname: '/', hash: '', reload() {}, assign() {}},
    history: {replaceState() {}},
    URLSearchParams,
    crypto: {randomUUID: () => 'test-uuid'},
    setTimeout: () => 0,
    clearTimeout() {},
    setInterval: () => 0,
    clearInterval() {},
    FormData: class {},
    fetch: (url, init) => {
      const text = String(url);
      // The live inquiry strip is outside dashboard()'s own six kinds; it answers "nothing" at once.
      if (!text.startsWith('/api/essay/')) return Promise.resolve({ok: false, status: 404, json: async () => ({})});
      const request = text.replace('/api/essay/', '');
      log.push({path: request, method: (init && init.method) || 'GET', seq: ++seq});
      return new Promise(resolve => waiting.push({path: request, resolve}));
    },
  });
  vm.runInContext(ESSAY, context);
  vm.runInContext(DASHBOARD, context);
  vm.runInContext('let teacherSetup=null;function onboardingView(){}', context);
  context.teacherSiteHero = parent => {
    const more = new Element('div');
    more.className = 'teacher-hero-more';
    parent.append(more);
    return {more, update: args => heroUpdates.push(JSON.parse(JSON.stringify(args))), stop() {}};
  };
  context.__rooms = JSON.parse(JSON.stringify(rooms));
  context.__assignments = JSON.parse(JSON.stringify(assignments));
  context.__setup = JSON.parse(JSON.stringify(SETUP));
  vm.runInContext("user={id:'t1',role:'teacher',name:'합성 교사'};classes=__rooms;assignments=__assignments;problems=[{id:'p1'}];classId=classes.length?classes[0].id:'';teacherSetup=__setup;", context);
  const run = code => vm.runInContext(code, context);
  // essay.js asks for the session once while loading; that is not part of what is measured here.
  log.length = 0; waiting.length = 0; seq = 0;
  const h = {
    context, log, waiting, heroUpdates, workspace: elements.workspace, notice: elements.notice, run,
    bundlePaths: () => log.filter(e => e.method === 'GET').map(e => e.path),
    count: prefix => log.filter(e => e.path.startsWith(prefix)).length,
    // answer one waiting request; `answer` may be {status, body} or a function returning a raw body
    respond(request, {status = 200, body, raw} = {}) {
      const at = waiting.findIndex(w => w.path === request);
      if (at < 0) return false;
      const [entry] = waiting.splice(at, 1);
      entry.resolve({ok: status >= 200 && status < 300, status, json: async () => (raw ? raw() : JSON.parse(JSON.stringify(body ?? {})))});
      return true;
    },
    cards() {
      const out = {};
      for (const node of elements.workspace.all()) {
        if (node.tagName !== 'SECTION' || !node.matches('.card')) continue;
        const heading = node.all().find(n => n.tagName === 'H2');
        const found = heading && BODIES.find(([title]) => title === heading.textContent);
        if (found) out[found[1]] = node.children[node.children.length - 1];
      }
      return out;
    },
    snapshot() {
      const bodies = h.cards();
      const snap = {};
      for (const [, key] of BODIES) snap[key] = serialize(bodies[key]);
      const scope = elements.workspace.querySelector('.dashboard-scope'), note = elements.workspace.querySelector('.dashboard-intro-note');
      snap.scope = scope ? scope.textContent : null;
      snap.scopeNote = note ? note.textContent : null;
      snap.heroUpdates = JSON.parse(JSON.stringify(heroUpdates));
      return snap;
    },
  };
  return h;
}

async function settle(rounds = 20) { for (let i = 0; i < rounds; i++) await new Promise(r => setImmediate(r)); }

function rejectionsDuring() {
  const seen = [];
  const onRejection = reason => seen.push(reason);
  process.on('unhandledRejection', onRejection);
  return {seen, stop: async () => { await settle(); await new Promise(r => setTimeout(r, 20)); process.off('unhandledRejection', onRejection); }};
}

function startDashboard(h) {
  const outcome = {done: false, error: null};
  h.run("dashboard($('workspace'))").then(() => { outcome.done = true; }, error => { outcome.done = true; outcome.error = error; });
  return outcome;
}

// Answer waiting requests one at a time, oldest first, until none is left (or only `hold` ones remain).
async function answerAll(h, {fail = {}, hold = [], raw = {}, extra = {}} = {}) {
  for (let guard = 0; guard < 80; guard++) {
    await settle();
    const next = h.waiting.find(w => !hold.some(prefix => w.path.startsWith(prefix)));
    if (!next) return;
    if (fail[next.path]) h.respond(next.path, {status: 500, body: {error: '합성 오류'}});
    else if (raw[next.path]) h.respond(next.path, {raw: raw[next.path]});
    else h.respond(next.path, {body: (extra[next.path] ?? ANSWERS[next.path]) ?? {}});
  }
  throw new Error('requests keep coming');
}

function checkAgainst(name, snap) {
  if (WRITE) { written[name] = snap; return; }
  assert.ok(recorded[name], 'fixture has ' + name);
  for (const key of Object.keys(recorded[name])) assert.deepEqual(snap[key], recorded[name][key], name + ': ' + key);
  assert.deepEqual(Object.keys(snap).sort(), Object.keys(recorded[name]).sort());
}

test.after(() => {
  if (WRITE) fs.writeFileSync(FIXTURE, JSON.stringify(written, null, 1) + '\n');
});

// ---------------------------------------------------------------- 1-3. the finished screen
test('1. finished screen: every answer in, the seven cards, scope and hero update match the recorded screen', async () => {
  const h = harness();
  const outcome = startDashboard(h);
  await answerAll(h);
  assert.equal(outcome.done, true);
  assert.equal(outcome.error, null);
  assert.equal(h.bundlePaths().length, 14, 'fourteen requests with this data, none extra');
  const snap = h.snapshot();
  assert.match(snap.actionBody, /합성 과제 하나/, 'the to-do list has rows');
  assert.match(snap.learningBody, /합성 문항/);
  assert.match(snap.studentBody, /가온/);
  assert.equal(snap.heroUpdates.length, 2, 'hero updated at the start and once when loaded');
  checkAgainst('complete', snap);
});

for (const [name, failing] of [
  ['students c1 failed', 'students?class_id=c1'],
  ['students c2 failed', 'students?class_id=c2'],
  ['statistics c1 failed', 'statistics?class_id=c1'],
  ['submissions a1 failed', 'submissions?assignment_id=a1'],
  ['help-requests c1 failed', 'help-requests?class_id=c1'],
]) {
  test('2. finished screen with a failure: ' + name, async () => {
    const h = harness();
    const outcome = startDashboard(h);
    await answerAll(h, {fail: {[failing]: '합성 오류'}});
    assert.equal(outcome.done, true);
    assert.equal(outcome.error, null);
    const snap = h.snapshot();
    assert.match(snap.scopeNote, /확인 불가/, 'the warning sentence is there');
    checkAgainst('failed: ' + failing, snap);
  });
}

test('3. a teacher with no class: no request, finished screen as recorded', async () => {
  const h = harness({rooms: [], assignments: []});
  const outcome = startDashboard(h);
  await answerAll(h);
  assert.equal(outcome.done, true);
  assert.equal(h.log.length, 0);
  checkAgainst('no classes', h.snapshot());
});

// ---------------------------------------------------------------- 4. six at a time, in order
test('4. at most six requests are out; each answer lets one more leave; the order is the planned order', async () => {
  const h = harness();
  startDashboard(h);
  await settle();
  assert.deepEqual(h.bundlePaths(), EXPECTED_ORDER.slice(0, 6), 'exactly the first six are out');
  let started = 6;
  for (let step = 0; step < EXPECTED_ORDER.length; step++) {
    assert.ok(h.waiting.length <= 6, 'never more than six waiting (step ' + step + ')');
    const [oldest] = h.waiting;
    h.respond(oldest.path, {body: ANSWERS[oldest.path] ?? {}});
    await settle();
    const expectedStarted = Math.min(EXPECTED_ORDER.length, 6 + step + 1);
    started = h.bundlePaths().length;
    assert.equal(started, expectedStarted, 'one answer lets exactly one more leave (step ' + step + ')');
  }
  assert.deepEqual(h.bundlePaths(), EXPECTED_ORDER, 'the whole order');
});

// ---------------------------------------------------------------- 5. the first card draws early
test('5. once the four kinds have answered, the to-do and assignment cards are drawn; the rest still loads', async () => {
  const h = harness();
  const outcome = startDashboard(h);
  await answerAll(h, {hold: ['students?', 'statistics?']});
  assert.equal(outcome.done, false, 'still waiting for students and statistics');
  assert.deepEqual(FIRST_FOUR.filter(p => !h.bundlePaths().includes(p)), [], 'the four kinds were all asked');
  const early = h.snapshot();
  const loading = serialize(Object.assign(new Element('p'), {className: 'dashboard-loading'}));
  assert.ok(loading.length > 0);
  for (const key of LATE) assert.match(early[key], /불러오는 중입니다\./, key + ' is still loading');
  assert.equal(early.scope, FIRST_SCOPE, 'scope is still the first sentence');
  assert.equal(early.heroUpdates.length, 1, 'only the first hero update so far');
  const waitingPaths = h.waiting.map(w => w.path).sort();
  assert.deepEqual(waitingPaths, LAST_TWO.slice().sort());
  await answerAll(h);
  assert.equal(outcome.done, true);
  const done = h.snapshot();
  if (!WRITE) {
    for (const key of EARLY) assert.equal(early[key], recorded.complete[key], key + ' drawn early equals the finished screen');
    for (const key of EARLY) assert.equal(done[key], early[key], key + ' is not changed by the later answers');
  }
});

// ---------------------------------------------------------------- 6. leaving the screen
test('6. leaving the view: nothing more is sent, nothing is drawn, no unhandled rejection', async () => {
  const guard = rejectionsDuring();
  const h = harness();
  const outcome = startDashboard(h);
  await settle();
  const before = h.snapshot();
  assert.equal(h.bundlePaths().length, 6, 'six are out');
  h.run('cleanup()');
  for (const request of h.waiting.map(w => w.path)) h.respond(request, {body: ANSWERS[request] ?? {}});
  await settle();
  assert.equal(h.bundlePaths().length, 6, 'no further request after leaving');
  assert.deepEqual(h.snapshot(), before, 'no card changed');
  assert.equal(outcome.done, true, 'the dashboard call finished, nothing is left hanging');
  assert.equal(outcome.error, null);
  await guard.stop();
  assert.deepEqual(guard.seen, []);
});

// ---------------------------------------------------------------- 7. a help request changed between the two stages
// The to-do list shows six rows; the help rows are further down, so open the whole list first.
async function helpConfirmButton(h) {
  const more = h.workspace.all().find(n => n.matches('.teacher-action-more'));
  if (more) { more.onclick(); await settle(); }
  const rows = h.workspace.all().filter(n => n.matches('.teacher-help-row'));
  const row = rows.find(r => r.textContent.includes('나온'));
  return row && row.all().find(n => n.tagName === 'BUTTON' && n.textContent === '확인');
}
const AFTER = {'help-requests?class_id=c1': {class_id: 'c1', class_name: '합성 1반', items: [HELP_ONE_DONE, HELP_TWO]}};

test('7. confirming a help request between the two stages sends no students request; the student card shows the new state at the end', async () => {
  const h = harness();
  const outcome = startDashboard(h);
  await answerAll(h, {hold: ['students?', 'statistics?']});
  assert.equal(outcome.done, false);
  const button = await helpConfirmButton(h);
  assert.ok(button, 'the confirm button is on the to-do card');
  const studentCalls = h.count('students?');
  const sent = h.log.length;
  button.onclick();
  await settle();
  const after = h.log.slice(sent).map(e => e.method + ' ' + e.path);
  assert.deepEqual(after, ['POST help-request-status'], 'the status is posted');
  h.respond('help-request-status', {body: {}});
  await settle();
  assert.deepEqual(h.log.slice(sent).map(e => e.method + ' ' + e.path), ['POST help-request-status', 'GET help-requests?class_id=c1'], 'then only that class is read again');
  h.respond('help-requests?class_id=c1', {body: AFTER['help-requests?class_id=c1']});
  await settle();
  assert.equal(h.count('students?'), studentCalls, 'no extra students request');
  assert.match(h.snapshot().studentBody, /불러오는 중입니다\./, 'the student card waits for the roster');
  await answerAll(h);
  assert.equal(outcome.done, true);
  const changed = h.snapshot();
  assert.equal(h.count('students?'), 3, 'students were asked once per class');
  // the same screen as one where the server already said "resolved" from the start
  const ref = harness();
  startDashboard(ref);
  await answerAll(ref, {extra: AFTER});
  assert.equal(changed.studentBody, ref.snapshot().studentBody, 'student card shows the changed help request state');
  assert.notEqual(changed.studentBody, recorded.complete?.studentBody ?? '', 'and it is not the first state');
});

test('7b. after the second stage, the same button redraws the student card as before', async () => {
  const h = harness();
  const outcome = startDashboard(h);
  await answerAll(h);
  assert.equal(outcome.done, true);
  const first = h.snapshot().studentBody;
  const button = await helpConfirmButton(h);
  assert.ok(button);
  const sent = h.log.length;
  button.onclick();
  await settle();
  h.respond('help-request-status', {body: {}});
  await settle();
  h.respond('help-requests?class_id=c1', {body: AFTER['help-requests?class_id=c1']});
  await settle();
  assert.deepEqual(h.log.slice(sent).map(e => e.method + ' ' + e.path), ['POST help-request-status', 'GET help-requests?class_id=c1'], 'no students request');
  const second = h.snapshot().studentBody;
  assert.notEqual(second, first, 'the student card was redrawn');
  const ref = harness();
  startDashboard(ref);
  await answerAll(ref, {extra: AFTER});
  assert.equal(second, ref.snapshot().studentBody);
});

// ---------------------------------------------------------------- 8. an exception while handling
test('8. an exception while handling the answers puts the error sentence in all seven cards', async () => {
  const h = harness();
  const outcome = startDashboard(h);
  let reads = 0;
  const bad = () => ({class_id: 'c1', get items() { if (++reads > 1) throw new Error('합성 처리 오류'); return []; }});
  await answerAll(h, {raw: {'help-requests?class_id=c1': bad}});
  assert.equal(outcome.done, true);
  assert.equal(outcome.error, null, 'dashboard() itself does not throw');
  const snap = h.snapshot();
  for (const [, key] of BODIES) assert.match(snap[key], /dashboard-alert[\s\S]*합성 처리 오류/, key);
  assert.equal(snap.scope, '데이터 범위를 확인하지 못했습니다.');
  checkAgainst('exception', snap);
});

// ---------------------------------------------------------------- 9, 10. the second stage on its own
test('9. an exception while handling the second-stage answers also puts the error sentence in all seven cards', async () => {
  const h = harness();
  const outcome = startDashboard(h);
  const bad = () => new Proxy([{id: 's1'}], {get(target, key) { if (key === 'length') throw new Error('합성 둘째 단계 오류'); return Reflect.get(target, key); }});
  await answerAll(h, {raw: {'students?class_id=c1': bad}});
  assert.equal(outcome.done, true);
  assert.equal(outcome.error, null, 'dashboard() itself does not throw');
  const snap = h.snapshot();
  for (const [, key] of BODIES) assert.match(snap[key], /dashboard-alert[\s\S]*합성 둘째 단계 오류/, key);
  assert.equal(snap.scope, '데이터 범위를 확인하지 못했습니다.');
});

test('10. leaving the view between the two stages: the first-stage cards stay, nothing else is drawn, no unhandled rejection', async () => {
  const guard = rejectionsDuring();
  const h = harness();
  const outcome = startDashboard(h);
  await answerAll(h, {hold: ['students?', 'statistics?']});
  const before = h.snapshot();
  if (!WRITE) for (const key of EARLY) assert.equal(before[key], recorded.complete[key], key + ' is drawn before leaving');
  assert.equal(outcome.done, false, 'the second stage is still waiting');
  h.run('cleanup()');
  await answerAll(h);
  assert.deepEqual(h.snapshot(), before, 'no card changed after leaving');
  assert.equal(outcome.done, true, 'the dashboard call finished, nothing is left hanging');
  assert.equal(outcome.error, null);
  await guard.stop();
  assert.deepEqual(guard.seen, []);
});
