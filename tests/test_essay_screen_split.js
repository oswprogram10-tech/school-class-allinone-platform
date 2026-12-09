// 5-3: big screen functions of essay.js live in their own files under 학생용_프로그램/ (one row per screen in
// SCREENS below; the teacher's first screen has its own test, test_essay_dashboard_split.js). Each moved
// function uses the helpers and shared state essay.js declares at top level, so the bundle loads its file
// after essay.js and before essay-extra.js (scripts/essay_bundle_manifest.py). Checks the split, the load order,
// that the files run in a vm in page order, and that the online build anchors stay in essay.js.
// Synthetic data only; no network.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const {execFileSync} = require('node:child_process');

const ROOT = path.join(__dirname, '..');
const read = file => fs.readFileSync(path.join(ROOT, file), 'utf8');
const readIfAny = file => fs.existsSync(path.join(ROOT, file)) ? read(file) : '';
const ESSAY = read('학생용_프로그램/essay.js');
const PREPARE = read('scripts/firebase_prepare.py');

// One row per moved screen, in bundle order. `bundleWrite`: the window.ThinkGrowUI bundle at the end of
// essay.js can replace this function (it has a write for this name).
const SCREENS = [
  {
    name: 'weeklyCalendarView',
    file: '학생용_프로그램/essay-weekly-calendar.js',
    declaration: 'async function weeklyCalendarView(parent) {',
    pointer: "// weeklyCalendarView(parent), the weekly calendar screen, lives in essay-weekly-calendar.js (loaded after this file).",
    bundleWrite: false,
  },
  {
    name: 'problemView',
    file: '학생용_프로그램/essay-problem.js',
    declaration: 'async function problemView(parent) {',
    pointer: "// problemView(parent), the teacher's problem authoring screen, lives in essay-problem.js (loaded after this file).",
    bundleWrite: false,
  },
  {
    name: 'openAIAuthoringModal',
    file: '학생용_프로그램/essay-ai-authoring.js',
    declaration: "async function openAIAuthoringModal(parent, editorCallback, current = () => ({grade: '', subject: ''})) {",
    pointer: '// openAIAuthoringModal(parent, editorCallback, current), the AI authoring dialog, lives in essay-ai-authoring.js (loaded after this file).',
    bundleWrite: false,
  },
  {
    name: 'studentAnswer',
    file: '학생용_프로그램/essay-student-answer.js',
    declaration: 'async function studentAnswer(parent,id,options={}) {',
    pointer: "// studentAnswer(parent, id, options), the student's answer screen, lives in essay-student-answer.js (loaded after this file).",
    bundleWrite: false,
  },
  {
    name: 'studentHome',
    file: '학생용_프로그램/essay-student-home.js',
    declaration: 'function studentHome(parent) {',
    pointer: "// studentHome(parent), the student's home screen, lives in essay-student-home.js (loaded after this file).",
    bundleWrite: true,
  },
  {
    name: 'studentCoursesView',
    file: '학생용_프로그램/essay-student-courses.js',
    declaration: 'async function studentCoursesView(parent) {',
    pointer: "// studentCoursesView(parent), the student's courses screen, lives in essay-student-courses.js (loaded after this file).",
    bundleWrite: false,
  },
];
for (const screen of SCREENS) screen.source = readIfAny(screen.file);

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

// essay.js, then the already moved first screen, then the screen files in bundle order (as the page runs them).
function runInPageOrder() {
  const ctx = context();
  vm.runInContext(ESSAY, ctx);
  vm.runInContext(read('학생용_프로그램/essay-dashboard.js'), ctx);
  for (const screen of SCREENS) vm.runInContext(screen.source, ctx);
  return ctx;
}

let bundleLists;
function bundles() {
  if (!bundleLists) {
    const code = 'from scripts.essay_bundle_manifest import essay_script_paths; import json; '
      + 'print(json.dumps([list(essay_script_paths(True)), list(essay_script_paths(False))], ensure_ascii=False))';
    const [teacher, student] = JSON.parse(execFileSync('python', ['-B', '-c', code], {cwd: ROOT, encoding: 'utf8'}));
    bundleLists = {teacher, student};
  }
  return bundleLists;
}

// The online build patches essay.js text (scripts/firebase_prepare.py, only for the module that ends with /essay.js).
function mustPatch(title) {
  const literal = String.raw`"(?:[^"\\]|\\.)*"`;
  const pattern = new RegExp(String.raw`must_replace\(\s*module\["source"\],\s*((?:${literal}\s*)+),\s*((?:${literal}\s*)+),\s*"${title}"\)`);
  const match = pattern.exec(PREPARE);
  assert.ok(match, `scripts/firebase_prepare.py still patches: ${title}`);
  const join = group => group.match(new RegExp(literal, 'g')).map(piece => JSON.parse(piece)).join('');
  return {anchor: join(match[1]), replacement: join(match[2])};
}

const escape = text => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

for (const [index, screen] of SCREENS.entries()) {
  const {name, file, declaration, pointer} = screen;

  test(`${name} 1. declared once, at top level, in ${file} and nowhere in essay.js`, () => {
    assert.ok(fs.existsSync(path.join(ROOT, file)), `${file} exists`);
    assert.ok(!ESSAY.includes(`function ${name}(`), `essay.js no longer declares ${name}`);
    assert.equal(ESSAY.split(pointer).length - 1, 1, 'essay.js keeps a one-line pointer where the function was');
    assert.equal(screen.source.split(declaration).length - 1, 1);
    assert.match(screen.source, new RegExp('^' + escape(declaration) + '$', 'm'));
    const topLevel = screen.source.split('\n').filter(line => /^(async function|function|const|let|var|class)\b/.test(line));
    assert.deepEqual(topLevel, [declaration], `${name} is the only top-level declaration`);
  });

  test(`${name} 2. ${file} starts in strict mode like essay.js`, () => {
    assert.ok(ESSAY.startsWith("'use strict';"));
    assert.ok(screen.source.startsWith("'use strict';"));
  });

  test(`${name} 3. the bundle order puts ${file} after essay.js and before essay-extra.js, in table order, for both roles`, () => {
    for (const [role, list] of Object.entries(bundles())) {
      const at = list.indexOf(file);
      assert.ok(at >= 0, `${role}: ${file} is in the bundle`);
      assert.equal(list.filter(item => item === file).length, 1, role);
      assert.ok(at > list.indexOf('학생용_프로그램/essay.js'), `${role}: after essay.js`);
      assert.ok(at > list.indexOf('학생용_프로그램/essay-dashboard.js'), `${role}: after essay-dashboard.js`);
      assert.ok(at < list.indexOf('학생용_프로그램/essay-extra.js'), `${role}: before essay-extra.js`);
      // No gaps: the first row comes right after essay-dashboard.js, each row right after the previous one, and right
      // before the next row (or essay-extra.js when the next row is not in the bundle yet or this is the last row).
      // Once every row is in, the table files run from essay-dashboard.js to essay-extra.js with nothing in between.
      const before = index === 0 ? '학생용_프로그램/essay-dashboard.js' : SCREENS[index - 1].file;
      assert.equal(list[at - 1], before, `${role}: right after ${before}`);
      const next = SCREENS[index + 1];
      const after = next && list.includes(next.file) ? next.file : '학생용_프로그램/essay-extra.js';
      assert.equal(list[at + 1], after, `${role}: right before ${after}`);
    }
  });

  test(`${name} 4. run in page order the function exists; essay.js alone does not declare it`, () => {
    assert.equal(vm.runInContext(`typeof ${name}`, runInPageOrder()), 'function');
    const alone = context();
    vm.runInContext(ESSAY, alone);
    assert.equal(vm.runInContext(`typeof ${name}`, alone), 'undefined');
  });

  test(`${name} 5. the three online build anchors are in essay.js once each and not in ${file}`, () => {
    for (const title of ['teacher workspace bootstrap', 'teacher render gate', 'restricted teacher backup settings']) {
      const {anchor} = mustPatch(title);
      assert.equal(ESSAY.split(anchor).length - 1, 1, `${title}: once in essay.js`);
      assert.equal(screen.source.split(anchor).length - 1, 0, `${title}: not in ${file}`);
    }
  });

  test(`${name} 6a. the table's bundleWrite (${screen.bundleWrite}) matches the window.ThinkGrowUI bundle in essay.js`, () => {
    const start = '\n(function(){\n  const read={', end = 'window.ThinkGrowUI=Object.freeze(bundle);';
    assert.equal(ESSAY.split(start).length - 1, 1, 'the bundle block starts once in essay.js');
    assert.equal(ESSAY.split(end).length - 1, 1, 'the bundle block ends once in essay.js');
    const block = ESSAY.slice(ESSAY.indexOf(start), ESSAY.indexOf(end));
    assert.ok(block.includes('const write={'), 'the bundle block has its write table');
    const writes = new RegExp(String.raw`(?<![\w$])${escape(name)}=value(?![\w$])`).test(block);
    assert.equal(writes, screen.bundleWrite, `essay.js bundle ${writes ? 'assigns' : 'does not assign'} ${name}=value`);
  });

  if (screen.bundleWrite) {
    test(`${name} 6. window.ThinkGrowUI.${name} = replacement still replaces the global function`, () => {
      const ctx = runInPageOrder();
      vm.runInContext(`var __replacement = async function () { return 'replaced'; }; window.ThinkGrowUI.${name} = __replacement;`, ctx);
      assert.equal(vm.runInContext(`${name} === __replacement`, ctx), true, 'the global name now holds the replacement');
      assert.equal(vm.runInContext(`window.ThinkGrowUI.${name} === __replacement`, ctx), true, 'the bundle reads it back');
    });
  }
}
