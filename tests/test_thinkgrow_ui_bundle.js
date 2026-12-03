// 5-1: window.ThinkGrowUI, one named bundle of the essay.js helpers and shared state that two or more
// other scripts on the page use. Runs the real essay.js in a vm (teacher and student role, plus the online
// build text patch from scripts/firebase_prepare.py) with fake document/location/history/fetch.
// Every entry must read the current global; only 8 entries can be assigned. Synthetic data only; no network.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const ROOT = path.join(__dirname, '..');
const ESSAY = fs.readFileSync(path.join(ROOT, '학생용_프로그램/essay.js'), 'utf8');
// studentHome(parent) lives in essay-student-home.js, which the page runs after essay.js (plan 5-3).
const STUDENT_HOME = fs.readFileSync(path.join(ROOT, '학생용_프로그램/essay-student-home.js'), 'utf8');
const PREPARE = fs.readFileSync(path.join(ROOT, 'scripts/firebase_prepare.py'), 'utf8');

const NAMES = [
  '$', 'SUBJECT_OPTIONS', 'add', 'api', 'assignmentView', 'assignments', 'beforeNavigate', 'button', 'card', 'classId',
  'classView', 'classes', 'cleanup', 'el', 'empty', 'field', 'foldCard', 'guardianLinkPointer', 'helpNote', 'isCloudMode',
  'labelled', 'leaveCurrentView', 'localDate', 'mountUtilityShell', 'notice', 'openClassManage', 'openUtilityPanel', 'option',
  'problems', 'refresh', 'render', 'renderPrimaryNav', 'role', 'section', 'setClassId', 'showError', 'stamp', 'statusText',
  'studentHome', 'studentNavGroups', 'teacherNavGroups', 'watchClassChange',
];
const STATE = ['SUBJECT_OPTIONS', 'assignments', 'classId', 'classes', 'problems', 'role'];
const FUNCTIONS = NAMES.filter(name => !STATE.includes(name));
const SETTABLE = ['assignmentView', 'beforeNavigate', 'classView', 'cleanup', 'openUtilityPanel', 'studentHome', 'studentNavGroups', 'teacherNavGroups'];
const NOT_SETTABLE = NAMES.filter(name => !SETTABLE.includes(name));

function mustPatch(title) {
  const literal = String.raw`"(?:[^"\\]|\\.)*"`;
  const pattern = new RegExp(String.raw`must_replace\(\s*module\["source"\],\s*((?:${literal}\s*)+),\s*((?:${literal}\s*)+),\s*"${title}"\)`);
  const match = pattern.exec(PREPARE);
  assert.ok(match, `scripts/firebase_prepare.py still patches: ${title}`);
  const join = group => group.match(new RegExp(literal, 'g')).map(piece => JSON.parse(piece)).join('');
  return {anchor: join(match[1]), replacement: join(match[2])};
}
function onlineSource() {
  let source = ESSAY;
  for (const title of ['teacher workspace bootstrap', 'teacher render gate', 'restricted teacher backup settings']) {
    const patch = mustPatch(title);
    assert.equal(source.split(patch.anchor).length - 1, 1, `${title}: the anchor is in essay.js exactly once`);
    source = source.replace(patch.anchor, patch.replacement);
  }
  return source;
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
const ROWS = {
  assignments: [{id: 'a1', class_id: 'c2', problem_title: '합성 과제'}],
  classes: [{id: 'c2', name: '합성 2반'}],
  problems: [{id: 'p1', title: '합성 문항'}],
  'teacher-readiness': {curriculum: true, graded: false, inquiry: false, courses: false, adaptive: false},
  'teacher-setup': SETUP_DONE,
};

function harness({role = 'teacher', cloud = false, source = ESSAY} = {}) {
  const elements = {};
  for (const id of ['workspace', 'notice', 'auth', 'identity', 'logout', 'login-form', 'register-form', 'recovery-form']) elements[id] = new Element('div');
  const location = {search: '', pathname: '/essay.html', hash: '', reload() {}, assign() {}};
  const history = {replaceState() {}, pushState() {}};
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
    window: {THINK_GROW_CLOUD: cloud, addEventListener() {}, removeEventListener() {}, location},
    location, history,
    URLSearchParams,
    crypto: {randomUUID: () => 'test-uuid'},
    setTimeout: () => 0,
    clearTimeout() {},
    setInterval: () => 0,
    clearInterval() {},
    FormData: class {},
    appConfirm: async () => true,
    fetch: async url => {
      const action = String(url).replace('/api/essay/', '').split('?')[0];
      const body = action in ROWS ? ROWS[action] : {};
      return {ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(body))};
    },
  });
  vm.runInContext(source, context);
  vm.runInContext(STUDENT_HOME, context);
  return {context, run: code => vm.runInContext(code, context)};
}

// The bundle is on the fake window object of the context (the page's window).
const BUNDLE = 'window.ThinkGrowUI';
const DIRECT_VARIANTS = [
  ['teacher', () => harness({role: 'teacher'})],
  ['student', () => harness({role: 'student'})],
];

test('1. Object.keys(ThinkGrowUI) is exactly the 42 names (teacher and student)', () => {
  assert.equal(NAMES.length, 42);
  assert.deepEqual([...NAMES].sort(), NAMES);
  for (const [label, make] of DIRECT_VARIANTS) {
    const h = make();
    assert.deepEqual(Array.from(h.run(`Object.keys(${BUNDLE})`)).sort(), NAMES, label);
  }
});

test('2. every entry is the current global of the same name; 36 functions, 6 state values', () => {
  assert.equal(FUNCTIONS.length, 36);
  for (const [label, make] of DIRECT_VARIANTS) {
    const h = make();
    for (const name of NAMES) assert.equal(h.run(`${BUNDLE}.${name} === ${name}`), true, `${label}: ${name}`);
    for (const name of FUNCTIONS) assert.equal(h.run(`typeof ${BUNDLE}.${name}`), 'function', `${label}: ${name} is a function`);
  }
});

test('3. a function a later script replaced is seen as replaced (setter-less api too)', () => {
  const h = harness({role: 'teacher'});
  h.run('teacherNavGroups = function replaced(){ return []; }');
  assert.equal(h.run(`${BUNDLE}.teacherNavGroups === teacherNavGroups`), true);
  assert.equal(h.run(`${BUNDLE}.teacherNavGroups.name`), 'replaced');
  h.run('api = function replacedApi(){ return 1; }');
  assert.equal(h.run(`${BUNDLE}.api === api`), true);
  assert.equal(h.run(`${BUNDLE}.api.name`), 'replacedApi');
});

test('4. changed state follows: classes assigned later is the same value through the bundle', () => {
  const h = harness({role: 'teacher'});
  h.run("classes = [{id: 'x'}]");
  assert.equal(h.run(`${BUNDLE}.classes === classes`), true);
  assert.equal(h.run(`${BUNDLE}.classes[0].id`), 'x');
  h.run("classId = 'c9'");
  assert.equal(h.run(`${BUNDLE}.classId`), 'c9');
});

test('5. the 8 assignable entries write through to the global of the same name and to nothing else', () => {
  assert.equal(SETTABLE.length, 8);
  const h = harness({role: 'teacher'});
  const snapshot = `[${NAMES.join(',')}]`;
  for (const name of SETTABLE) {
    h.run(`globalThis.__before = ${snapshot}`);
    h.run(`globalThis.__fn = function marker_${name}(){}; ${BUNDLE}.${name} = globalThis.__fn;`);
    assert.equal(h.run(`${name} === globalThis.__fn`), true, name);
    assert.equal(h.run(`${BUNDLE}.${name} === ${name}`), true, name);
    const changed = Array.from(h.run(`${snapshot}.map((value, i) => value !== globalThis.__before[i])`));
    assert.deepEqual(NAMES.filter((_, i) => changed[i]), [name], `${name}: only this global changed`);
  }
});

// const names cannot be replaced at all; every other name must be read at use time, not copied once.
const CONSTANT = ['$', 'SUBJECT_OPTIONS', 'role'];
test('5b. every replaceable name is read at use time: a later value of the global shows through the bundle', async () => {
  const h = harness({role: 'teacher'});
  // Let the start-up calls of essay.js finish first, so nothing of the page still runs when its helpers are swapped.
  for (let i = 0; i < 50; i++) await new Promise(resolve => setImmediate(resolve));
  const replaceable = NAMES.filter(name => !CONSTANT.includes(name));
  assert.equal(replaceable.length, 39);
  for (const name of replaceable) {
    h.run(`globalThis.__next = {marker: ${JSON.stringify(name)}}; ${name} = globalThis.__next;`);
    assert.equal(h.run(`${BUNDLE}.${name} === globalThis.__next`), true, name);
  }
  for (const name of CONSTANT) {
    assert.equal(h.run(`(function(){'use strict'; try { ${name} = 1; } catch (e) { return e instanceof TypeError; } return false; })()`), true, `${name} is a constant`);
  }
});

test('6. the other 34 entries throw TypeError in strict code and the global stays', () => {
  assert.equal(NOT_SETTABLE.length, 34);
  const h = harness({role: 'teacher'});
  assert.equal(h.run(`typeof ${BUNDLE}`), 'object', 'the bundle exists');
  for (const name of NOT_SETTABLE) {
    const result = h.run(`(function(){'use strict';
      const before = ${name};
      let threw = null;
      try { ${BUNDLE}.${name} = 1; } catch (e) { threw = e instanceof TypeError; }
      return {threw, same: before === ${name}};
    })()`);
    assert.equal(result.threw, true, `${name} throws TypeError`);
    assert.equal(result.same, true, `${name} unchanged`);
  }
});

test('7. the bundle is frozen: no new entries in strict code', () => {
  const h = harness({role: 'teacher'});
  assert.equal(h.run(`typeof ${BUNDLE}`), 'object', 'the bundle exists');
  assert.equal(h.run(`Object.isFrozen(${BUNDLE})`), true);
  assert.equal(h.run(`(function(){'use strict'; try { ${BUNDLE}.extra = 1; } catch (e) { return e instanceof TypeError; } return false; })()`), true);
});

test('8. the plain global names are still there', () => {
  const h = harness({role: 'teacher'});
  for (const name of ['el', 'api', 'render', 'card', 'button']) {
    assert.equal(h.run(`typeof ${name}`), 'function', name);
    assert.equal(h.run(`globalThis.${name} === ${name}`), true, name);
  }
});

test('9. the online build text patch (3 replacements) still gets the same bundle', () => {
  const h = harness({role: 'teacher', cloud: true, source: onlineSource()});
  assert.deepEqual(Array.from(h.run(`Object.keys(${BUNDLE})`)).sort(), NAMES);
  for (const name of NAMES) assert.equal(h.run(`${BUNDLE}.${name} === ${name}`), true, name);
  for (const name of FUNCTIONS) assert.equal(h.run(`typeof ${BUNDLE}.${name}`), 'function', name);
});

test('10. the bundle code is at the very end of essay.js, after the start-up api("session") call', () => {
  assert.equal(ESSAY.split('window.ThinkGrowUI=').length - 1, 1);
  const bundleAt = ESSAY.indexOf('window.ThinkGrowUI=');
  const startAt = ESSAY.indexOf("api('session').then(async r=>{");
  assert.ok(startAt >= 0, 'the start-up call is still in essay.js');
  assert.ok(bundleAt > startAt);
  assert.ok(ESSAY.trimEnd().endsWith('window.ThinkGrowUI=Object.freeze(bundle);\n})();'), 'nothing follows the bundle block');
});
