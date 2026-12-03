// 3-a-5: a teacher who reloads the page stays on the menu screen they were on.
// The address keeps ?view=<screen>; start() reads it once and opens that screen instead of the first one.
// Runs the real essay.js (real render(), start(), logout handler) in a vm with fake location/history
// and a fake fetch that answers at once with synthetic rows; screen drawing functions are stubs that
// only record that they were called. The online variant applies the same text patch as
// scripts/firebase_prepare.py (read from that file). Synthetic data only; no network, no server.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const ROOT = path.join(__dirname, '..');
const ESSAY = fs.readFileSync(path.join(ROOT, '학생용_프로그램/essay.js'), 'utf8');
// dashboard() lives in essay-dashboard.js, which the page runs right after essay.js (plan 5-3).
const DASHBOARD = fs.readFileSync(path.join(ROOT, '학생용_프로그램/essay-dashboard.js'), 'utf8');
// weeklyCalendarView() lives in essay-weekly-calendar.js, which the page runs after essay-dashboard.js (plan 5-3).
const WEEKLY_CALENDAR = fs.readFileSync(path.join(ROOT, '학생용_프로그램/essay-weekly-calendar.js'), 'utf8');
// problemView() lives in essay-problem.js, which the page runs after essay-weekly-calendar.js (plan 5-3).
const PROBLEM = fs.readFileSync(path.join(ROOT, '학생용_프로그램/essay-problem.js'), 'utf8');
const PREPARE = fs.readFileSync(path.join(ROOT, 'scripts/firebase_prepare.py'), 'utf8');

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
  for (const title of ['teacher workspace bootstrap', 'teacher render gate']) {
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
const SCREENS = ['dashboard', 'classView', 'problemView', 'assignmentHubView', 'weeklyCalendarView', 'recordsView', 'assignmentGeneralTabView', 'onboardingView', 'studentStart'];

function harness({role = 'teacher', cloud = false, source = ESSAY, url = '', rows = ROWS} = {}) {
  const elements = {};
  for (const id of ['workspace', 'notice', 'auth', 'identity', 'logout', 'login-form', 'register-form', 'recovery-form']) elements[id] = new Element('div');
  const apiCalls = [];
  const replaced = [], pushed = [], reloads = [];
  const location = {search: '', pathname: '/essay.html', hash: '', reload() { reloads.push(location.search); }, assign() {}};
  const split = String(url);
  const hashAt = split.indexOf('#');
  const noHash = hashAt >= 0 ? split.slice(0, hashAt) : split;
  const queryAt = noHash.indexOf('?');
  if (queryAt >= 0) location.search = noHash.slice(queryAt);
  if (hashAt >= 0) location.hash = split.slice(hashAt);
  const history = {
    replaceState(state, title, target) {
      replaced.push(String(target));
      const hash = String(target).indexOf('#');
      const rest = hash >= 0 ? String(target).slice(0, hash) : String(target);
      const q = rest.indexOf('?');
      location.pathname = q >= 0 ? rest.slice(0, q) : rest;
      location.search = q >= 0 ? rest.slice(q) : '';
      location.hash = hash >= 0 ? String(target).slice(hash) : '';
    },
    pushState(state, title, target) { pushed.push(String(target)); },
  };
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
      apiCalls.push(action);
      const body = action in rows ? rows[action] : {};
      return {ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(body))};
    },
  });
  vm.runInContext(source, context);
  vm.runInContext(DASHBOARD, context);
  vm.runInContext(WEEKLY_CALENDAR, context);
  vm.runInContext(PROBLEM, context);
  if (role === 'teacher') vm.runInContext('let teacherSetup=null;function onboardingView(){}', context);
  vm.runInContext(`
    var __events=[];
    for(const name of ${JSON.stringify(SCREENS)}){
      if(typeof globalThis[name]==='function')globalThis[name]=(function(n){return function(){__events.push({type:'screen',name:n});};})(name);
    }
    renderPrimaryNav=function(){};
    buildWorkspaceToolbar=function(){return document.createElement('div');};
    finishLoginView=function(){};
    var __consumed=0;
    (function(){const real=consumeTeacherViewParam;consumeTeacherViewParam=function(){__consumed++;const found=real();__events.push({type:'consume',found:found&&found.view});return found;};})();
    (function(){const real=render;render=async function(view){__events.push({type:'render',view:view||currentView});return real(view);};})();
    openUtilityPanel=async function(kind){__events.push({type:'panel',kind:kind});};
  `, context);
  const h = {
    context, apiCalls, replaced, pushed, reloads, location, history, elements,
    run: code => vm.runInContext(code, context),
    events: () => JSON.parse(vm.runInContext('JSON.stringify(__events)', context)),
    screens: () => h.events().filter(e => e.type === 'screen').map(e => e.name),
    view: () => new URLSearchParams(location.search).get('view'),
  };
  return h;
}

function teacher(h, {classId = 'c2'} = {}) {
  h.run(`user={id:'t1',role:'teacher',name:'합성 교사'};classId=${JSON.stringify(classId)};currentView='dashboard';teacherSetup=${JSON.stringify(SETUP_DONE)};`);
}
async function startTeacher(h) {
  h.run(`user={id:'t1',role:'teacher',name:'합성 교사'};classId='';currentView='dashboard';`);
  await h.run('start()');
}

test('1. render("classes") puts ?view=classes in the address, keeps other query values and the hash, no pushState', async () => {
  const h = harness({url: '/essay.html?x=1#top'});
  teacher(h);
  await h.run("render('classes')");
  assert.equal(h.view(), 'classes');
  assert.equal(new URLSearchParams(h.location.search).get('x'), '1');
  assert.equal(h.location.hash, '#top');
  assert.equal(h.location.pathname, '/essay.html');
  assert.deepEqual(h.pushed, []);
});

test('2. render("dashboard") and render("setup") take the view value out of the address', async () => {
  for (const first of ['dashboard', 'setup']) {
    const h = harness({url: '/essay.html?x=1'});
    teacher(h);
    await h.run("render('classes')");
    assert.equal(h.view(), 'classes');
    await h.run(`render(${JSON.stringify(first)})`);
    assert.equal(h.view(), null, first);
    assert.equal(h.location.search, '?x=1', first + ': other values stay');
    assert.deepEqual(h.pushed, []);
  }
});

test('3. drawing the same screen again does not call replaceState again', async () => {
  const h = harness();
  teacher(h);
  await h.run("render('classes')");
  const before = h.replaced.length;
  assert.ok(before >= 1);
  await h.run("render('classes')");
  assert.equal(h.replaced.length, before);
  await h.run("render('dashboard')");
  const afterDashboard = h.replaced.length;
  await h.run("render('dashboard')");
  assert.equal(h.replaced.length, afterDashboard, 'no address work when there was no view value');
});

test('4. a screen that is not a menu item ("tasks") takes the view value out of the address', async () => {
  const h = harness();
  teacher(h);
  await h.run("render('classes')");
  assert.equal(h.view(), 'classes');
  assert.equal(h.run("Boolean(findTeacherNavTarget('tasks'))"), false, 'tasks is not in the menu');
  await h.run("render('tasks')");
  assert.equal(h.view(), null);
});

test('5. opening a utility panel (mountUtilityShell) takes the view value out of the address', async () => {
  const h = harness();
  teacher(h);
  await h.run("render('classes')");
  assert.equal(h.view(), 'classes');
  h.run("mountUtilityShell('수업','패널')");
  assert.equal(h.view(), null);
  assert.deepEqual(h.pushed, []);
});

test('6. start() with ?view=classes opens the class screen first and never draws the dashboard', async () => {
  const h = harness({url: '/essay.html?view=classes'});
  await startTeacher(h);
  assert.deepEqual(h.screens(), ['classView']);
  assert.equal(h.events().find(e => e.type === 'render').view, 'classes');
  assert.equal(h.view(), 'classes');
  assert.deepEqual(h.pushed, []);
});

test('7. start() with an unknown view value draws the first screen and clears the value', async () => {
  const h = harness({url: '/essay.html?view=nope&x=1'});
  await startTeacher(h);
  assert.deepEqual(h.screens(), ['dashboard']);
  assert.equal(h.view(), null);
  assert.equal(h.location.search, '?x=1');
});

test('8. start() with a locked screen draws the first screen and clears the value', async () => {
  const rows = {...ROWS, problems: [], assignments: [], 'teacher-readiness': {curriculum: false, graded: false, inquiry: false, courses: false, adaptive: false}};
  const h = harness({url: '/essay.html?view=assignments', rows});
  await startTeacher(h);
  assert.equal(h.run("teacherNavGate(['assignments'],teacherNavFacts()).state"), 'locked', 'the screen is locked with these rows');
  assert.deepEqual(h.screens(), ['dashboard']);
  assert.equal(h.view(), null);
});

test('9. ?view=problems&from=game-content&class_id=c1 still goes through the one-time link', async () => {
  const h = harness({url: '/essay.html?view=problems&from=game-content&class_id=c1'});
  await startTeacher(h);
  assert.ok(h.events().some(e => e.type === 'consume' && e.found === 'problems'), 'consumeTeacherViewParam returned the request');
  assert.equal(h.run('JSON.stringify(gameContentReturn)'), JSON.stringify({classId: 'c1'}));
  assert.ok(h.screens().includes('problemView'), 'the problem bank opens');
  const params = new URLSearchParams(h.location.search);
  assert.equal(params.has('from'), false);
  assert.equal(params.has('class_id'), false);
});

test('10. ?view=inquiry still goes through the one-time link and leaves the address', async () => {
  const h = harness({url: '/essay.html?view=inquiry'});
  h.context.window.ThinkGrowInquiryTeacher = {};
  await startTeacher(h);
  assert.ok(h.events().some(e => e.type === 'consume' && e.found === 'inquiry'), 'consumeTeacherViewParam returned inquiry');
  assert.ok(h.events().some(e => e.type === 'panel' && e.kind === 'inquiry'), 'the inquiry panel opens');
  assert.equal(h.view(), null);
  assert.equal(h.location.search, '');
});

test('11. unfinished first setup + ?view=classes opens the setup screen and clears the value', async () => {
  const rows = {...ROWS, 'teacher-setup': {completed: false, revision: 0}};
  const h = harness({url: '/essay.html?view=classes', rows});
  await startTeacher(h);
  assert.equal(h.events().find(e => e.type === 'render').view, 'setup');
  assert.equal(h.run('currentView'), 'setup');
  assert.equal(h.screens().includes('classView'), false);
  assert.equal(h.view(), null);
});

test('12. online build, closed account + ?view=classes: setup screen, no student-data requests, no view value', async () => {
  const rows = {...ROWS, 'teacher-setup': {...SETUP_DONE, cloud: {data_access_allowed: false}}};
  const h = harness({cloud: true, source: onlineSource(), url: '/essay.html?view=classes', rows});
  await startTeacher(h);
  assert.equal(h.run('currentView'), 'setup');
  assert.equal(h.screens().includes('classView'), false);
  for (const name of ['assignments', 'classes', 'problems', 'lesson-preflight']) assert.equal(h.apiCalls.includes(name), false, name + ' must not be requested');
  assert.equal(h.apiCalls.some(name => /^(students|submissions)/.test(name)), false, 'no student or submission requests');
  assert.equal(h.view(), null);
});

test('13. student role + ?view=classes: student start screen, replaceState never called', async () => {
  const h = harness({role: 'student', url: '/essay.html?view=classes'});
  h.run("user={id:'s1',role:'student',name:'합성 학생'};currentView='dashboard';");
  await h.run('start()');
  assert.deepEqual(h.screens(), ['studentStart']);
  assert.equal(h.replaced.length, 0);
  assert.equal(h.location.search, '?view=classes');
});

test('14. logout from ?view=classes: the address has no view value when the page is reloaded (both branches)', async () => {
  for (const offline of [false, true]) {
    const h = harness({url: '/essay.html?view=classes&x=1#top'});
    teacher(h);
    await h.run("render('classes')");
    assert.equal(h.view(), 'classes');
    if (offline) h.run("offlineSession=true;var EssayOffline={forgetDevice:async()=>{},lock(){},ready:()=>false,clear:async()=>{}};");
    await h.elements.logout.onclick();
    assert.equal(h.reloads.length, 1, (offline ? 'offline' : 'normal') + ': reload was called');
    assert.equal(new URLSearchParams(h.reloads[0]).get('view'), null, (offline ? 'offline' : 'normal') + ': no view value at reload time');
    assert.equal(new URLSearchParams(h.reloads[0]).get('x'), '1');
  }
});

test('15. online build: render("templates") opens courses and the address says view=courses', async () => {
  const h = harness({cloud: true, source: onlineSource()});
  // The course module (loaded online) sets these; essay.js only declares `let coursesView`.
  h.run("coursesView=function(){__events.push({type:'screen',name:'coursesView'});};requestCourseTab=function(){};");
  teacher(h);
  await h.run("render('templates')");
  assert.equal(h.view(), 'courses');
});

test('16. start() with ?view=problems alone opens the problem bank once, without the one-time link and without the dashboard', async () => {
  const h = harness({url: '/essay.html?view=problems'});
  await startTeacher(h);
  assert.equal(h.events().some(e => e.type === 'consume'), false, 'consumeTeacherViewParam is not used');
  assert.deepEqual(h.screens(), ['problemView']);
  assert.equal(h.events().filter(e => e.type === 'render').length, 1, 'drawn once');
  assert.equal(h.view(), 'problems');
});

test('17. student role: opening a utility panel never calls replaceState', async () => {
  const h = harness({role: 'student', url: '/essay.html?view=classes'});
  h.run("user={id:'s1',role:'student',name:'합성 학생'};");
  h.run("mountUtilityShell('함께 활동','패널')");
  assert.equal(h.replaced.length, 0);
  assert.equal(h.location.search, '?view=classes');
});
