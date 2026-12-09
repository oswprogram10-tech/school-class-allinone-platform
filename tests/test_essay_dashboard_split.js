// 5-3: the teacher's first screen, dashboard(parent), lives in its own file 학생용_프로그램/essay-dashboard.js.
// It uses the helpers and shared state essay.js declares at top level, so the bundle loads it right after
// essay.js (scripts/essay_bundle_manifest.py). Checks the split, the load order, that the two files run in a vm
// in that order, and that the online build anchors stay in essay.js. Synthetic data only; no network.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const {execFileSync} = require('node:child_process');

const ROOT = path.join(__dirname, '..');
const read = file => fs.readFileSync(path.join(ROOT, file), 'utf8');
const ESSAY = read('학생용_프로그램/essay.js');
const DASHBOARD_FILE = path.join(ROOT, '학생용_프로그램/essay-dashboard.js');
const DASHBOARD = fs.existsSync(DASHBOARD_FILE) ? fs.readFileSync(DASHBOARD_FILE, 'utf8') : '';
const MANIFEST = read('scripts/essay_bundle_manifest.py');
const PREPARE = read('scripts/firebase_prepare.py');

test('1. dashboard() is declared once, at top level, in essay-dashboard.js and nowhere in essay.js', () => {
  assert.ok(fs.existsSync(DASHBOARD_FILE), 'essay-dashboard.js exists');
  assert.ok(!ESSAY.includes('function dashboard('), 'essay.js no longer declares dashboard');
  assert.equal(DASHBOARD.split('async function dashboard(parent) {').length - 1, 1);
  assert.match(DASHBOARD, /^async function dashboard\(parent\) \{$/m);
  const topLevel = DASHBOARD.split('\n').filter(line => /^(async function|function|const|let|var|class)\b/.test(line));
  assert.deepEqual(topLevel, ['async function dashboard(parent) {'], 'dashboard is the only top-level declaration');
});

test('2. essay-dashboard.js starts in strict mode like essay.js', () => {
  assert.ok(ESSAY.startsWith("'use strict';"));
  assert.ok(DASHBOARD.startsWith("'use strict';"));
});

test('3. the bundle order puts essay-dashboard.js right after essay.js for both roles', () => {
  assert.match(MANIFEST, /"essay\.js", "essay-dashboard\.js"/);
  const code = 'from scripts.essay_bundle_manifest import essay_script_paths; import json; '
    + 'print(json.dumps([list(essay_script_paths(True)), list(essay_script_paths(False))], ensure_ascii=False))';
  const [teacher, student] = JSON.parse(execFileSync('python', ['-B', '-c', code], {cwd: ROOT, encoding: 'utf8'}));
  for (const [name, list] of [['teacher', teacher], ['student', student]]) {
    const at = list.indexOf('학생용_프로그램/essay.js');
    assert.ok(at >= 0, name);
    assert.equal(list[at + 1], '학생용_프로그램/essay-dashboard.js', name);
    assert.equal(list.filter(item => item === '학생용_프로그램/essay-dashboard.js').length, 1, name);
  }
});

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

function context() {
  const elements = {};
  for (const id of ['workspace', 'notice', 'auth', 'identity', 'logout', 'login-form', 'register-form', 'recovery-form']) elements[id] = new Element('div');
  const location = {search: '', pathname: '/essay.html', hash: '', reload() {}, assign() {}};
  return vm.createContext({
    console,
    document: {
      body: {dataset: {role: 'teacher'}, classList: {add() {}, remove() {}, toggle() {}, contains: () => false}, append() {}},
      getElementById: id => elements[id] || null,
      createElement: tag => new Element(tag),
      createTextNode: text => { const node = new Element('span'); node.textContent = text; return node; },
      querySelector: () => null,
      querySelectorAll: () => [],
      addEventListener() {},
    },
    window: {THINK_GROW_CLOUD: false, addEventListener() {}, removeEventListener() {}, location},
    location, history: {replaceState() {}, pushState() {}},
    URLSearchParams,
    crypto: {randomUUID: () => 'test-uuid'},
    setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, clearInterval() {},
    FormData: class {},
    appConfirm: async () => true,
    fetch: async () => ({ok: false, status: 401, json: async () => ({error: 'login'})}),
  });
}

test('4. run in page order, essay.js then essay-dashboard.js gives dashboard(); essay.js alone does not', () => {
  const both = context();
  vm.runInContext(ESSAY, both);
  vm.runInContext(DASHBOARD, both);
  assert.equal(vm.runInContext('typeof dashboard', both), 'function');
  const alone = context();
  vm.runInContext(ESSAY, alone);
  assert.equal(vm.runInContext('typeof dashboard', alone), 'undefined');
});

// The online build patches essay.js text (scripts/firebase_prepare.py, only for the module that ends with /essay.js).
function mustPatch(title) {
  const literal = String.raw`"(?:[^"\\]|\\.)*"`;
  const pattern = new RegExp(String.raw`must_replace\(\s*module\["source"\],\s*((?:${literal}\s*)+),\s*((?:${literal}\s*)+),\s*"${title}"\)`);
  const match = pattern.exec(PREPARE);
  assert.ok(match, `scripts/firebase_prepare.py still patches: ${title}`);
  const join = group => group.match(new RegExp(literal, 'g')).map(piece => JSON.parse(piece)).join('');
  return {anchor: join(match[1]), replacement: join(match[2])};
}

test('5. the three online build anchors are in essay.js once each and not in essay-dashboard.js', () => {
  for (const title of ['teacher workspace bootstrap', 'teacher render gate', 'restricted teacher backup settings']) {
    const {anchor} = mustPatch(title);
    assert.equal(ESSAY.split(anchor).length - 1, 1, `${title}: once in essay.js`);
    assert.equal(DASHBOARD.split(anchor).length - 1, 0, `${title}: not in essay-dashboard.js`);
  }
});
