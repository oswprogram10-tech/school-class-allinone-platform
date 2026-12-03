// 3-a-3: the teacher main page sends its start-up requests together instead of one after another.
// Runs the real essay.js start()/refresh() in a vm with a fake fetch whose answers the test releases
// by hand, so it can see which requests are already out before any of them has answered.
// The online variant applies the same text patch as scripts/firebase_prepare.py (read from that file)
// and checks that a closed account still sends none of the student-data requests.
// Synthetic data only; no network, no server.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const ROOT = path.join(__dirname, '..');
const ESSAY = fs.readFileSync(path.join(ROOT, '학생용_프로그램/essay.js'), 'utf8');
const PREPARE = fs.readFileSync(path.join(ROOT, 'scripts/firebase_prepare.py'), 'utf8');
const GATE_ANCHOR = "$('workspace').hidden=false; await refresh();";

// The online build rewrites one statement of start(). Take both strings from the build script itself
// so this test notices when either side changes.
function onlineBootstrapPatch() {
  const literal = String.raw`"(?:[^"\\]|\\.)*"`;
  const pattern = new RegExp(String.raw`must_replace\(\s*module\["source"\],\s*((?:${literal}\s*)+),\s*((?:${literal}\s*)+),\s*"teacher workspace bootstrap"\)`);
  const match = pattern.exec(PREPARE);
  assert.ok(match, 'scripts/firebase_prepare.py still patches the teacher workspace bootstrap');
  const join = group => group.match(new RegExp(literal, 'g')).map(piece => JSON.parse(piece)).join('');
  return {anchor: join(match[1]), replacement: join(match[2])};
}

class Element {
  constructor(tag) {
    this.tagName = String(tag).toUpperCase();
    this.children = [];
    this.dataset = {};
    this.style = {};
    this.hidden = false;
    this.className = '';
    this._text = '';
    const names = new Set();
    this.classList = {add: v => names.add(v), remove: v => names.delete(v), contains: v => names.has(v), toggle: (v, on) => (on ? names.add(v) : names.delete(v))};
  }
  set textContent(value) { this._text = String(value ?? ''); this.children = []; }
  get textContent() { return this._text; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = [...nodes]; }
  setAttribute(name, value) { this[name] = value; }
  getAttribute(name) { return this[name]; }
  addEventListener() {}
  removeEventListener() {}
  focus() {}
  querySelector() { return null; }
  querySelectorAll() { return []; }
}

const SETUP_DONE = {completed: true, revision: 3, document: {}, cloud: {data_access_allowed: true}};

function harness({role = 'teacher', cloud = false, source = ESSAY} = {}) {
  const elements = {};
  for (const id of ['workspace', 'notice', 'auth', 'identity', 'logout', 'login-form', 'register-form', 'recovery-form']) elements[id] = new Element('div');
  const log = [];          // {type:'start'|'end', path, seq}
  const waiting = [];      // requests not answered yet
  const timers = [];
  let seq = 0;
  const context = vm.createContext({
    console,
    document: {
      body: {dataset: {role}, classList: {add() {}, remove() {}, toggle() {}, contains: () => false}, append() {}},
      getElementById: id => elements[id] || null,
      createElement: tag => new Element(tag),
      createTextNode: text => { const node = new Element('span'); node.textContent = text; return node; },
      querySelector: () => null,
      querySelectorAll: () => [],
      addEventListener() {},
    },
    window: {THINK_GROW_CLOUD: cloud, addEventListener() {}, removeEventListener() {}, location: {assign() {}, reload() {}}},
    location: {search: '', pathname: '/', hash: '', reload() {}, assign() {}},
    history: {replaceState() {}},
    URLSearchParams,
    crypto: {randomUUID: () => 'test-uuid'},
    setTimeout: (fn, ms) => { timers.push({fn, ms, done: false}); return timers.length; },
    clearTimeout: id => { if (timers[id - 1]) timers[id - 1].done = true; },
    setInterval: () => 0,
    clearInterval() {},
    FormData: class {},
    fetch: (url, init) => {
      const action = String(url).replace('/api/essay/', '').split('?')[0];
      log.push({type: 'start', path: action, seq: ++seq, method: init && init.method || 'GET'});
      return new Promise(resolve => waiting.push({path: action, resolve}));
    },
  });
  vm.runInContext(source, context);
  // essay-setup.js (teacher bundle) declares these; the student bundle does not load it.
  if (role === 'teacher') vm.runInContext('let teacherSetup=null;function onboardingView(){}', context);
  vm.runInContext(`
    var __events=[];
    render=async function(view){
      __events.push({type:'render',view:view||currentView,classes:classes.length,assignments:assignments.length,
        problems:problems.length,classId:classId,setup:typeof teacherSetup==='undefined'?undefined:teacherSetup});
      if(role==='teacher'&&currentView==='dashboard')await api('lesson-preflight');
    };
    finishLoginView=function(){__events.push({type:'finish'});};
    consumeTeacherViewParam=function(){return null;};
  `, context);
  const h = {
    context, log, waiting, timers,
    run: code => vm.runInContext(code, context),
    started: name => log.filter(e => e.type === 'start' && e.path === name).length,
    startedPaths: () => log.filter(e => e.type === 'start').map(e => e.path),
    answered: () => log.filter(e => e.type === 'end').map(e => e.path),
    events: () => JSON.parse(vm.runInContext('JSON.stringify(__events)', context)),
    respond(name, status, body) {
      const at = waiting.findIndex(w => w.path === name);
      if (at < 0) return false;
      const [entry] = waiting.splice(at, 1);
      log.push({type: 'end', path: name, seq: ++seq});
      entry.resolve({ok: status >= 200 && status < 300, status, json: async () => JSON.parse(JSON.stringify(body))});
      return true;
    },
  };
  return h;
}

// Let every pending promise reaction run.
async function settle(rounds = 20) { for (let i = 0; i < rounds; i++) await new Promise(r => setImmediate(r)); }

function rejectionsDuring() {
  const seen = [];
  const onRejection = reason => seen.push(reason);
  process.on('unhandledRejection', onRejection);
  return {seen, stop: async () => { await settle(); await new Promise(r => setTimeout(r, 20)); process.off('unhandledRejection', onRejection); }};
}

const ROWS = {
  assignments: [{id: 'a1', class_id: 'c2', problem_title: '합성 과제'}],
  classes: [{id: 'c2', name: '합성 2반'}, {id: 'c3', name: '합성 3반'}],
  problems: [{id: 'p1', title: '합성 문항'}],
  'teacher-readiness': {curriculum: true, graded: false, inquiry: false, courses: false, adaptive: false},
  'teacher-setup': SETUP_DONE,
  'lesson-preflight': {lessons: []},
};

// Answer every request that is waiting (and any it leads to) with the synthetic rows, except `hold`.
async function answerAll(h, {fail = {}, hold = []} = {}) {
  for (let guard = 0; guard < 50; guard++) {
    await settle();
    const next = h.waiting.find(w => w.path !== 'session' && !hold.includes(w.path));
    if (!next) return;
    if (fail[next.path]) h.respond(next.path, 500, {error: fail[next.path]});
    else h.respond(next.path, 200, ROWS[next.path] ?? {});
  }
}

function bootTeacher(h) {
  h.run("user={id:'t1',role:'teacher',name:'합성 교사'};classId='';currentView='dashboard';");
  const outcome = {done: false, error: null};
  h.run('start()').then(() => { outcome.done = true; }, error => { outcome.done = true; outcome.error = error; });
  return outcome;
}

const DATA_CALLS = ['assignments', 'classes', 'problems', 'teacher-readiness', 'teacher-setup'];

test('LAN teacher start(): all five start-up requests are out before any of them answers', async () => {
  const h = harness();
  const outcome = bootTeacher(h);
  await settle();
  assert.deepEqual(h.answered(), [], 'nothing has answered yet');
  for (const name of DATA_CALLS) assert.equal(h.started(name), 1, name + ' is already requested');
  assert.equal(h.started('lesson-preflight'), 0, 'the dashboard waits');
  await answerAll(h);
  assert.equal(outcome.done, true);
  assert.equal(outcome.error, null);
  assert.equal(h.started('teacher-setup'), 1, 'teacher-setup is asked once');
  assert.equal(h.started('teacher-readiness'), 1, 'teacher-readiness is asked once');
});

test('LAN teacher start(): the dashboard request leaves only after classes and assignments answered, state as before', async () => {
  const h = harness();
  const outcome = bootTeacher(h);
  await settle();
  // answer in an awkward order: setup and readiness first, classes last
  for (const name of ['teacher-setup', 'teacher-readiness', 'problems', 'assignments']) { h.respond(name, 200, ROWS[name]); await settle(); }
  assert.equal(h.started('lesson-preflight'), 0, 'no dashboard request before classes answered');
  assert.equal(h.events().length, 0, 'nothing is drawn before classes answered');
  h.respond('classes', 200, ROWS.classes);
  await answerAll(h);
  assert.equal(outcome.error, null);
  const log = h.log;
  const at = (type, name) => log.findIndex(e => e.type === type && e.path === name);
  assert.ok(at('start', 'lesson-preflight') > at('end', 'classes'));
  assert.ok(at('start', 'lesson-preflight') > at('end', 'assignments'));
  const events = h.events();
  assert.deepEqual(events.map(e => e.type), ['render', 'finish'], 'one render, then finishLoginView');
  const render = events[0];
  assert.equal(render.view, 'dashboard');
  assert.equal(render.classes, 2);
  assert.equal(render.assignments, 1);
  assert.equal(render.problems, 1);
  assert.equal(render.classId, 'c2', 'the first class is selected when none was');
  assert.equal(render.setup.revision, 3, 'teacherSetup is assigned before render');
  assert.equal(h.run('assignments[0].title'), '합성 과제', 'withProblemTitles still runs');
});

test('LAN teacher start(): an unfinished setup still opens the setup screen', async () => {
  const h = harness();
  const outcome = bootTeacher(h);
  await settle();
  for (let i = 0; i < 6; i++) {
    for (const w of [...h.waiting]) if (w.path !== 'session') h.respond(w.path, 200, w.path === 'teacher-setup' ? {completed: false, revision: 0} : (ROWS[w.path] ?? {}));
    await settle();
  }
  assert.equal(outcome.error, null);
  assert.equal(h.events()[0].view, 'setup');
  assert.equal(h.started('lesson-preflight'), 0);
});

test('LAN teacher start(): a failing classes request ends start() with the same error and no unhandled rejection', async () => {
  const watch = rejectionsDuring();
  const h = harness();
  const outcome = bootTeacher(h);
  await answerAll(h, {fail: {classes: '학급 조회 실패'}});
  await watch.stop();
  assert.equal(outcome.done, true);
  assert.equal(outcome.error?.message, '학급 조회 실패');
  assert.equal(outcome.error?.status, 500);
  assert.equal(h.events().length, 0, 'nothing is drawn');
  assert.deepEqual(watch.seen, [], 'no unhandled rejection');
});

test('LAN teacher start(): classes and teacher-setup both failing reports the classes error, no unhandled rejection', async () => {
  const watch = rejectionsDuring();
  const h = harness();
  const outcome = bootTeacher(h);
  await answerAll(h, {fail: {classes: '학급 조회 실패', 'teacher-setup': '설정 조회 실패'}});
  await watch.stop();
  assert.equal(outcome.error?.message, '학급 조회 실패');
  assert.deepEqual(watch.seen, [], 'no unhandled rejection');
});

test('LAN teacher start(): a failing teacher-setup ends start() with that error and no unhandled rejection', async () => {
  const watch = rejectionsDuring();
  const h = harness();
  const outcome = bootTeacher(h);
  await answerAll(h, {fail: {'teacher-setup': '설정 조회 실패'}});
  await watch.stop();
  assert.equal(outcome.done, true);
  assert.equal(outcome.error?.message, '설정 조회 실패');
  assert.equal(h.events().length, 0, 'nothing is drawn');
  assert.deepEqual(watch.seen, [], 'no unhandled rejection');
});

test('LAN teacher start(): a slow teacher-readiness is waited for at most 2 seconds', async () => {
  const h = harness();
  const outcome = bootTeacher(h);
  await answerAll(h, {hold: ['teacher-readiness']});
  assert.equal(outcome.done, false, 'still waiting for the menu flags');
  assert.equal(h.events().length, 0);
  const wait = h.timers.find(t => t.ms === 2000 && !t.done);
  assert.ok(wait, 'a 2 second wait is running');
  wait.fn();
  await answerAll(h, {hold: ['teacher-readiness']});
  assert.equal(outcome.done, true);
  assert.equal(outcome.error, null);
  assert.deepEqual(h.events().map(e => e.type), ['render', 'finish']);
  assert.equal(h.started('teacher-readiness'), 1, 'the slow request is not sent again');
});

test('student start(): only assignments is requested, as before', async () => {
  const h = harness({role: 'student'});
  h.run("user={id:'s1',role:'student',name:'합성 학생'};currentView='dashboard';");
  const outcome = {done: false, error: null};
  h.run('start()').then(() => { outcome.done = true; }, error => { outcome.done = true; outcome.error = error; });
  await answerAll(h);
  assert.equal(outcome.error, null);
  assert.deepEqual(h.startedPaths().filter(p => p !== 'session'), ['assignments']);
  assert.equal(h.events()[0].view, 'student-start');
});

test('refresh() alone sends its three requests together and assigns the same values', async () => {
  const h = harness();
  h.run("user={id:'t1',role:'teacher'};classId='c3';");
  let done = false;
  h.run('refresh()').then(() => { done = true; });
  await settle();
  assert.deepEqual(h.startedPaths().filter(p => p !== 'session').sort(), ['assignments', 'classes', 'problems']);
  await answerAll(h);
  assert.equal(done, true);
  assert.equal(h.run('assignments[0].title'), '합성 과제');
  assert.equal(h.run('classes.length'), 2);
  assert.equal(h.run('problems.length'), 1);
  assert.equal(h.run('classId'), 'c3', 'a class that still exists stays selected');
});

test('refresh() alone: one failure throws and leaves all three lists as they were', async () => {
  for (const failing of ['assignments', 'classes', 'problems']) {
    const watch = rejectionsDuring();
    const h = harness();
    h.run("user={id:'t1',role:'teacher'};classId='old';assignments=[{id:'old-a'}];classes=[{id:'old'}];problems=[{id:'old-p'}];");
    let error = null;
    h.run('refresh()').catch(e => { error = e; });
    await answerAll(h, {fail: {[failing]: failing + ' 실패'}});
    await watch.stop();
    assert.equal(error?.message, failing + ' 실패', failing);
    assert.equal(h.run('JSON.stringify([assignments,classes,problems,classId])'),
      JSON.stringify([[{id: 'old-a'}], [{id: 'old'}], [{id: 'old-p'}], 'old']), failing + ': old values kept');
    assert.deepEqual(watch.seen, [], failing + ': no unhandled rejection');
  }
});

// ------------------------------------------------------------------ online build (patched essay.js)
function onlineSource() {
  const patch = onlineBootstrapPatch();
  assert.equal(patch.anchor, GATE_ANCHOR);
  assert.equal(ESSAY.split(patch.anchor).length - 1, 1, 'the anchor is in essay.js exactly once');
  const startBody = ESSAY.slice(ESSAY.indexOf('async function start('), ESSAY.indexOf('async function startOffline('));
  assert.ok(startBody.includes(patch.anchor), 'the anchor is inside start()');
  return ESSAY.replace(patch.anchor, patch.replacement);
}

test('online build, closed account: no assignments/classes/problems and one teacher-setup', async () => {
  const h = harness({cloud: true, source: onlineSource()});
  const outcome = bootTeacher(h);
  await settle();
  assert.equal(h.started('teacher-setup'), 1);
  for (let i = 0; i < 10; i++) {
    for (const w of [...h.waiting]) if (w.path !== 'session') h.respond(w.path, 200, w.path === 'teacher-setup' ? {...SETUP_DONE, cloud: {data_access_allowed: false}} : (ROWS[w.path] ?? {}));
    await settle();
  }
  assert.equal(outcome.error, null);
  for (const name of ['assignments', 'classes', 'problems', 'lesson-preflight']) assert.equal(h.started(name), 0, name + ' must not be requested');
  assert.equal(h.started('teacher-setup'), 1, 'teacher-setup is asked once');
  assert.equal(h.events()[0].view, 'setup');
});

test('online build, open account: one teacher-setup, then the three refresh requests together', async () => {
  const h = harness({cloud: true, source: onlineSource()});
  const outcome = bootTeacher(h);
  await settle();
  assert.equal(h.started('teacher-setup'), 1);
  assert.equal(h.started('teacher-readiness'), 1, 'readiness leaves together with teacher-setup');
  for (const name of ['assignments', 'classes', 'problems']) assert.equal(h.started(name), 0, name + ' waits for the gate');
  h.respond('teacher-setup', 200, SETUP_DONE);
  await settle();
  for (const name of ['assignments', 'classes', 'problems']) assert.equal(h.started(name), 1, name + ' leaves once the gate is open');
  assert.deepEqual(h.answered(), ['teacher-setup']);
  await answerAll(h);
  assert.equal(outcome.error, null);
  assert.equal(h.started('teacher-setup'), 1, 'teacher-setup is asked once');
  assert.deepEqual(h.events().map(e => e.type), ['render', 'finish']);
  assert.equal(h.events()[0].view, 'dashboard');
});

test('cloud mode without the build patch still asks teacher-setup once, after refresh', async () => {
  const h = harness({cloud: true});
  const outcome = bootTeacher(h);
  await settle();
  assert.equal(h.started('teacher-setup'), 0, 'not asked up front in cloud mode');
  await answerAll(h);
  assert.equal(outcome.error, null);
  assert.equal(h.started('teacher-setup'), 1);
  assert.equal(h.events()[0].setup.revision, 3);
});
