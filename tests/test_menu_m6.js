'use strict';
// MENU-M6: 공동 교사 moved into 학생 명단·로그인 → 학급 관리, 학생별 처리 근거와 허용 기록 moved there too,
// and 출결·마음 체크인 point to 보호자 연결 when no approved link exists. Fake-DOM VM checks only: no browser,
// no server, synthetic data.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');
const nl = text => text.split(String.fromCharCode(13, 10)).join(String.fromCharCode(10));
const read = file => nl(fs.readFileSync(path.join(root, file), 'utf8'));
const essay = read('학생용_프로그램/essay.js');
// dashboard(parent) (the '오늘' screen) lives in essay-dashboard.js, loaded right after essay.js (plan 5-3).
const dashboard = read('학생용_프로그램/essay-dashboard.js');
// weeklyCalendarView(parent) (the weekly calendar screen) lives in essay-weekly-calendar.js, loaded after essay.js (plan 5-3).
const weeklyCalendar = read('학생용_프로그램/essay-weekly-calendar.js');
// problemView(parent) (the teacher's problem authoring screen) lives in essay-problem.js, loaded after essay.js (plan 5-3).
const problemScreen = read('학생용_프로그램/essay-problem.js');
// openAIAuthoringModal(...) (the AI authoring dialog) lives in essay-ai-authoring.js, loaded after essay.js (plan 5-3).
const aiAuthoringScreen = read('학생용_프로그램/essay-ai-authoring.js');
// studentAnswer(parent, id, options) (the student's answer screen) lives in essay-student-answer.js, loaded after essay.js (plan 5-3).
const studentAnswerScreen = read('학생용_프로그램/essay-student-answer.js');
// studentHome(parent) (the student's home screen) lives in essay-student-home.js, loaded after essay.js (plan 5-3).
const studentHomeScreen = read('학생용_프로그램/essay-student-home.js');
// studentCoursesView(parent) (the student's courses screen) lives in essay-student-courses.js, loaded after essay.js (plan 5-3).
const studentCoursesScreen = read('학생용_프로그램/essay-student-courses.js');
const foundationLan = read('학생용_프로그램/essay-foundation.js');
const attendanceSource = read('cloud/site/cloud-attendance-teacher-ui.js');
const wellbeingSource = read('cloud/site/cloud-wellbeing-ui.js');

class Node {
  constructor(tag) { this.tag = tag; this.children = []; this.className = ''; this.title = ''; this._text = ''; this.parent = null; this.value = ''; this.name = ''; this.open = false; this.listeners = {}; this.attrs = {}; this.disabled = false; }
  set textContent(value) { this._text = String(value ?? ''); this.children = []; }
  get textContent() { return this._text + this.children.map(child => (child instanceof Node ? child.textContent : String(child))).join(''); }
  append(...items) { items.forEach(item => { if (item instanceof Node) item.parent = this; this.children.push(item); }); }
  replaceChildren(...items) { this.children = []; this.append(...items); }
  remove() { if (this.parent) this.parent.children = this.parent.children.filter(child => child !== this); }
  addEventListener(type, handler) { (this.listeners[type] = this.listeners[type] || []).push(handler); }
  fire(type) { (this.listeners[type] || []).forEach(handler => handler({ type })); }
  setAttribute(key, value) { this.attrs[key] = value; }
  all() { return this.children.flatMap(child => (child instanceof Node ? [child, ...child.all()] : [])); }
  buttons() { return this.all().filter(n => n.tag === 'button'); }
  button(label) { return this.buttons().find(n => n.textContent === label); }
  named(name) { return this.all().find(n => n.name === name); }
  querySelector(selector) { const cls = selector.startsWith('.') ? selector.slice(1) : null; return this.all().find(n => (cls ? String(n.className).split(/\s+/).includes(cls) : n.tag === selector)) || null; }
  byClass(cls) { return this.all().filter(n => String(n.className).split(/\s+/).includes(cls)); }
}
const el = (tag, text, attrs) => { const node = new Node(tag); if (text !== undefined && text !== null) node.textContent = text; Object.assign(node, attrs || {}); return node; };
const button = (label, action, secondary) => Object.assign(new Node('button'), { _text: label, action, secondary: !!secondary });
const tick = () => new Promise(resolve => setImmediate(resolve));
const plain = value => JSON.parse(JSON.stringify(value));

function between(source, startMarker, endMarker) {
  const a = source.indexOf(startMarker), b = source.indexOf(endMarker, a);
  assert.ok(a >= 0 && b > a, startMarker + ' found');
  return source.slice(a, b);
}
const z6Source = between(essay, '// z6-start', '// z6-end');
// End marker: the pointer comment essay.js keeps where problemView() was; the function moved to essay-problem.js (plan 5-3).
const classViewSource = between(essay, 'async function classView(parent) {', "// problemView(parent), the teacher's problem authoring screen, lives in essay-problem.js");
const processingSource = between(foundationLan, 'async function processingPermissionsSection(host) {', 'async function lessonRunSection(host) {');

// ------------------------------------------------------------------ 1. menu
function navContext() {
  const context = vm.createContext({ console, window: { THINK_GROW_CLOUD: true, THINK_GROW_CLOUD_GAME_LINKS: true } });
  const fn = name => { const start = essay.indexOf(`function ${name}(`); assert.ok(start >= 0, name); return essay.slice(start, essay.indexOf('\n}\n', start) + 3); };
  const layout = essay.slice(essay.indexOf('const TEACHER_NAV_LAYOUT'), essay.indexOf('function teacherNavKeys'));
  vm.runInContext(['function isCloudMode(){ return true; }', 'function classroomDiagnosisView(){}', 'function coursesView(){}',
    fn('teacherNavGroups'), layout, fn('teacherNavKeys'), fn('arrangeTeacherNav')].join('\n'), context);
  return context;
}
const keyOf = item => item.view || (item.utility && 'u:' + item.utility) || (item.id && '#' + item.id) || item.href;

test('1. 우리 반 order, no 공동 교사, descriptions short', () => {
  const context = navContext();
  context.fake = groups => {
    const get = id => groups.find(group => group.id === id).items;
    ['seating', 'attendance', 'wellbeing', 'points', 'class-showcase'].forEach(u => get('learn').push({ utility: u, label: u }));
    get('settings').push({ utility: 'guardian-sharing', label: 'g' });
  };
  const groups = vm.runInContext('(() => { const g = teacherNavGroups(); fake(g); return arrangeTeacherNav(g); })()', context);
  const items = Array.from(groups.find(group => group.id === 'class').items);
  assert.deepEqual(items.map(keyOf), ['classes', 'u:seating', 'u:guardian-sharing', 'u:attendance', 'u:wellbeing', 'u:points', 'u:class-showcase']);
  assert.ok(!items.some(item => item.label === '공동 교사' || item.view === 'coteachers'));
  for (const item of items.filter(entry => entry.description)) assert.ok(item.description.length <= 30, item.label + ': ' + item.description);
  assert.ok(!items.some(item => item.view === 'foundation' || item.label === '수업 운영 기록'));
});

// ------------------------------------------------------------------ 2. render table
test('2. the render table sends coteachers to classView by name and sets the request', async () => {
  const match = essay.match(/coteachers:(parent=>\{classManageRequest='coteachers';return classView\(parent\);\})/);
  assert.ok(match, 'coteachers entry found in the render table');
  const context = vm.createContext({ classManageRequest: null });
  context.classView = async () => 'original';
  const fn = vm.runInContext('(' + match[1] + ')', context);
  // An online module wraps classView by reassigning the global; the entry must call whatever is there now.
  context.classView = async () => 'wrapped';
  assert.equal(await fn(new Node('div')), 'wrapped');
  assert.equal(vm.runInContext('classManageRequest', context), 'coteachers');
  assert.ok(!/coteachers:classView|coteachers:coteacherView/.test(essay + dashboard + weeklyCalendar + problemScreen + aiAuthoringScreen + studentAnswerScreen + studentHomeScreen + studentCoursesScreen));
});

// ------------------------------------------------------------------ classView harness
const own = { id: 'c1', name: '5학년 1반', grade: '5', section: '1', owner: true };
const sharedRoom = { id: 'x1', name: '6학년 2반', owner: false, active: true, owner_name: '김선생', permissions: ['read'], subjects: [] };
const titleOf = node => node.title || (node.children[0] && node.children[0].title) || '';

function viewHarness({ rooms = [own], classId = 'c1', cloud = false, invites = [], withProcessing = true, students = [{ id: 's1', number: 1, name: '가나' }] } = {}) {
  const calls = [], state = { renders: [], requestAtRender: [], notices: [], mount: null };
  const context = vm.createContext({
    console, Promise, Array, Object, JSON, Date, Set, Error, Number, String, Map, encodeURIComponent, decodeURIComponent,
    document: { createTextNode: text => text },
    GRADE_OPTIONS: [['1', '초1'], ['2', '초2'], ['3', '초3'], ['4', '초4'], ['5', '초5'], ['6', '초6']],
    SUBJECT_OPTIONS: ['국어', '수학'],
    classes: rooms, classId, isCloudMode: () => cloud,
    el, add: (parent, ...nodes) => { parent.append(...nodes); return parent; }, button,
    field: (parent, label, name, value, type) => { const node = new Node(type === 'select' ? 'select' : 'input'); node.name = name; node.value = value || ''; node.label = label; parent.append(node); return node; },
    option: (select, value, label) => { select.options = select.options || []; select.options.push([value, label]); if (select.options.length === 1) select.value = value; },
    foldCard: (parent, title, open) => { const box = new Node('section'); box.className = 'card fold-card'; const details = new Node('details'); details.title = title; details.open = !!open; box.append(details); parent.append(box); return details; },
    card: (parent, title) => { const box = new Node('section'); box.title = title; box.className = 'card'; parent.append(box); return box; },
    empty: (parent, message) => parent.append(el('p', message, { className: 'muted' })),
    credentialModal() {}, showCodeCards() {}, statusText: value => value, observationForm() {},
    appConfirm: async () => true,
    notice: message => state.notices.push(message),
    refresh: async () => {},
    setClassId: id => { context.classId = id; },
    render: async view => {
      state.renders.push(view);
      state.requestAtRender.push(vm.runInContext('classManageRequest', context));
      if (view === 'classes') { state.mount = new Node('div'); await context.classView(state.mount); }
    },
    api: async (route, data) => {
      calls.push({ route, data });
      const key = route.split('?')[0];
      if (key === 'my-class-invites') return plain(invites);
      if (key === 'archived-classes') return [];
      if (key === 'students') return plain(students);
      if (key === 'class-grants') return [];
      if (key === 'processing-permissions') return { policy_hash: 'h1', records: [] };
      return { revision: 1 };
    },
  });
  vm.runInContext(z6Source, context);
  vm.runInContext(classViewSource + '\nthis.classView = classView;', context);
  if (withProcessing) vm.runInContext(processingSource + '\nthis.processingPermissionsSection = processingPermissionsSection;', context);
  const count = prefix => calls.filter(call => call.route.startsWith(prefix)).length;
  const draw = async () => { state.mount = new Node('div'); await context.classView(state.mount); return state.mount; };
  const toggle = async details => { details.open = true; details.fire('toggle'); await tick(); await tick(); };
  const detailsOf = (mount, title) => mount.all().find(node => node.tag === 'details' && node.title === title);
  return { context, calls, state, count, draw, toggle, detailsOf, request: () => vm.runInContext('classManageRequest', context) };
}

// ------------------------------------------------------------------ 3. 학급 관리 → 공동 교사
test('3. own class: 공동 교사 section after 학급 정보, read on first open only, request opens it once', async () => {
  const h = viewHarness();
  const mount = await h.draw();
  const manage = h.detailsOf(mount, '학급 관리');
  assert.ok(manage, '학급 관리 exists');
  assert.equal(manage.open, false);
  const headings = manage.all().filter(node => node.tag === 'h3').map(node => node.textContent);
  assert.deepEqual(headings, ['학급 정보', '공동 교사', '이 학급 보관', '보관된 학급']);
  assert.match(manage.textContent, /이 교사용 PC의 다른 교사 계정에 학급 권한을 줍니다/);
  assert.equal(h.count('class-grants'), 0, 'folded: no grant list request');
  await h.toggle(manage);
  assert.equal(h.count('class-grants'), 1, 'opened: one request');
  assert.ok(manage.button('공동 교사 초대'), 'the invite button is inside 학급 관리');
  manage.open = false; await h.toggle(manage);
  assert.equal(h.count('class-grants'), 1, 'opening again does not read again');
  // request: open from the start and read at once; then used up
  await h.context.openClassManage('coteachers');
  assert.equal(h.state.requestAtRender.at(-1), 'coteachers');
  assert.equal(h.request(), null);
  const again = h.detailsOf(h.state.mount, '학급 관리');
  assert.equal(again.open, true);
  assert.equal(h.count('class-grants'), 2);
  assert.ok(again.button('공동 교사 초대'));
  await h.context.render('classes');
  assert.equal(h.detailsOf(h.state.mount, '학급 관리').open, false, 'next render is folded again');
  assert.equal(h.count('class-grants'), 2);
  // the legacy screen name arrives through the same request
  assert.match(z6Source, /function openClassManage\(what\)/);
});

test('3b. online own class uses the online guidance sentence', async () => {
  const h = viewHarness({ cloud: true });
  const mount = await h.draw();
  assert.match(h.detailsOf(mount, '학급 관리').textContent, /받은 선생님이 수락해야 권한이 생기며/);
});

// ------------------------------------------------------------------ 4. 학생별 처리 근거와 허용 기록
test('4. processing card sits after 학생 목록 and before 새 학급 만들기; read on first open; save asks to keep it open', async () => {
  const h = viewHarness();
  const mount = await h.draw();
  const titles = mount.children.map(titleOf);
  assert.deepEqual(titles, ['학생 등록', '학생 목록', '학생별 처리 근거와 허용 기록', '새 학급 만들기', '학급 관리']);
  const card = h.detailsOf(mount, '학생별 처리 근거와 허용 기록');
  assert.equal(card.open, false);
  assert.equal(h.count('processing-permissions'), 0, 'folded: not read');
  await h.toggle(card);
  assert.equal(h.count('processing-permissions'), 1);
  assert.ok(card.button('학생 처리 기록 저장'));
  await card.button('학생 처리 기록 저장').action();
  const saved = h.calls.find(call => call.route === 'processing-save');
  assert.deepEqual(plain(saved.data), { class_id: 'c1', student_id: 's1', purpose: 'external_ai', state: 'unknown', evidence: '', policy_hash: 'h1', revision: 0 });
  assert.equal(h.state.renders.at(-1), 'classes');
  assert.equal(h.state.requestAtRender.at(-1), 'processing');
  assert.deepEqual(h.state.notices.at(-1), '학생별 처리 기록을 저장했습니다.');
  const reopened = h.detailsOf(h.state.mount, '학생별 처리 근거와 허용 기록');
  assert.equal(reopened.open, true, 'after saving the card is open');
  assert.equal(h.count('processing-permissions'), 2, 'read again because the screen was redrawn');
  assert.equal(h.detailsOf(h.state.mount, '학급 관리').open, false);
});

test('4b. without the processing function there is no card; a failed read shows only its own error', async () => {
  const none = viewHarness({ withProcessing: false });
  const mount = await none.draw();
  assert.ok(!mount.children.some(node => titleOf(node) === '학생별 처리 근거와 허용 기록'));
  assert.ok(mount.children.some(node => titleOf(node) === '학급 관리'));
  const h = viewHarness();
  const view = await h.draw();
  const original = h.context.api;
  h.context.api = async route => { if (route.startsWith('processing-permissions')) throw new Error('읽기 실패'); return original(route); };
  const card = h.detailsOf(view, '학생별 처리 근거와 허용 기록');
  await h.toggle(card);
  assert.match(card.textContent, /읽기 실패/);
  assert.ok(card.all().some(node => node.className === 'error'));
  assert.ok(h.detailsOf(view, '학급 관리'), 'rest of the screen untouched');
});

// ------------------------------------------------------------------ 5. shared class / no class / invites
test('5. shared class: new sentence, 나와 공유된 학급 card, no 학급 관리, no grant or archive requests', async () => {
  const h = viewHarness({ rooms: [sharedRoom], classId: 'x1' });
  const mount = await h.draw();
  assert.match(mount.textContent, /학생 계정과 명부 변경은 대표 교사가 관리합니다\. 내 권한은 아래 '나와 공유된 학급'에서 확인하세요\./);
  assert.ok(!mount.textContent.includes('공동 교사에서 확인하세요'));
  assert.equal(titleOf(mount.children.at(-1)), '나와 공유된 학급');
  assert.ok(!mount.children.some(node => titleOf(node) === '학급 관리'));
  assert.equal(h.count('class-grants') + h.count('archived-classes') + h.count('processing-permissions'), 0);
});

test('5b. received invites come first in all three cases (online); LAN never asks', async () => {
  const invites = [{ class_id: 'z9', class_name: '4학년 1반', owner_name: '정선생', actions: ['read'], subjects: [], revision: 1 }];
  for (const options of [{ rooms: [], classId: '' }, { rooms: [sharedRoom], classId: 'x1' }, { rooms: [own], classId: 'c1' }]) {
    const h = viewHarness({ cloud: true, invites, ...options });
    const mount = await h.draw();
    assert.equal(titleOf(mount.children[0]), '받은 초대', JSON.stringify(options.rooms.map(r => r.id)));
    await mount.button('수락').action();
    assert.equal(h.state.renders.at(-1), 'classes');
  }
  const lan = viewHarness({ cloud: false, invites });
  await lan.draw();
  assert.equal(lan.count('my-class-invites'), 0);
  const none = viewHarness({ cloud: true, invites: [] });
  assert.ok(!(await none.draw()).children.some(node => titleOf(node) === '받은 초대'));
});

test('5c. no class selected: nothing shared means no extra card; shared classes still show at the end', async () => {
  const h = viewHarness({ rooms: [], classId: '' });
  assert.deepEqual((await h.draw()).children.map(titleOf), ['새 학급 만들기']);
  const withShared = viewHarness({ rooms: [sharedRoom], classId: '' });
  assert.equal(titleOf((await withShared.draw()).children.at(-1)), '나와 공유된 학급');
});

// ------------------------------------------------------------------ 6. lazyFold
test('6. lazyFold: closed reads once after toggle, open reads now, failure shows an error', async () => {
  const context = vm.createContext({ el });
  vm.runInContext(z6Source, context);
  let reads = 0;
  const closed = new Node('details');
  const pending = context.lazyFold(closed, async () => { reads += 1; });
  await pending;
  assert.equal(reads, 0, 'not read while folded');
  closed.open = true; closed.fire('toggle'); await tick();
  assert.equal(reads, 1);
  closed.open = false; closed.fire('toggle'); closed.open = true; closed.fire('toggle'); await tick();
  assert.equal(reads, 1, 'only once');
  // a toggle that closes does not read
  const folded = new Node('details'); let foldedReads = 0;
  context.lazyFold(folded, async () => { foldedReads += 1; });
  folded.open = false; folded.fire('toggle'); await tick();
  assert.equal(foldedReads, 0);
  // open already: read now and return the promise
  const opened = new Node('details'); opened.open = true; let openReads = 0;
  const promise = context.lazyFold(opened, async () => { openReads += 1; await tick(); });
  assert.equal(openReads, 1, 'read immediately');
  await promise;
  opened.fire('toggle'); await tick();
  assert.equal(openReads, 1, 'a later toggle does not read again');
  // failure
  const failing = new Node('details'); failing.open = true;
  await context.lazyFold(failing, async () => { throw new Error('안 읽힘'); });
  assert.match(failing.textContent, /안 읽힘/);
  assert.equal(failing.all().find(node => node.tag === 'p').className, 'error');
  const later = new Node('details');
  context.lazyFold(later, async () => { throw new Error('나중 실패'); });
  later.open = true; later.fire('toggle'); await tick();
  assert.match(later.textContent, /나중 실패/);
});

// ------------------------------------------------------------------ 7. guardianLinkPointer
function pointerContext(found) {
  const opened = [];
  const context = vm.createContext({ el, button,
    findTeacherNavTarget: key => (found && key === 'u:guardian-sharing' ? { item: { utility: 'guardian-sharing', label: '보호자 연결' }, group: { id: 'class' } } : null),
    openTeacherItem: async (item, group) => { opened.push([item.utility, group.id]); } });
  vm.runInContext(z6Source, context);
  return { context, opened };
}

test('7. guardianLinkPointer: sentence plus a button that opens the menu item; no item means sentence only', async () => {
  const withItem = pointerContext(true), host = new Node('div');
  withItem.context.guardianLinkPointer(host, '안내 문장');
  assert.equal(host.all().find(node => node.tag === 'p').className, 'utility-help');
  assert.match(host.textContent, /안내 문장/);
  assert.ok(host.button('보호자 연결 열기'));
  await host.button('보호자 연결 열기').action();
  assert.deepEqual(withItem.opened, [['guardian-sharing', 'class']]);
  const without = pointerContext(false), bare = new Node('div');
  without.context.guardianLinkPointer(bare, '안내 문장');
  assert.match(bare.textContent, /안내 문장/);
  assert.equal(bare.buttons().length, 0);
});

// ------------------------------------------------------------------ 8. 출결
const POINTER_TEXT = '승인된 보호자 연결이 있으면 보호자가 결석·지각·조퇴를 여기로 알릴 수 있어요.';
const OLD_TEXT = '지금 확인할 보호자 알림이 없습니다.';

async function attendanceHarness({ links = [], linksError = false, notices = [], pointer = true, navFound = true } = {}) {
  const calls = [], opened = [], workspace = el('div');
  const context = {
    el, console, URLSearchParams, Promise, Date, Array, Object, String, Map, Set, Number, JSON, Error, encodeURIComponent, decodeURIComponent,
    add(parent, ...nodes) { parent.append(...nodes); return parent; },
    card(parent, title, description) { const box = el('section', null, { className: 'card' }); if (title) box.append(el('h2', title)); if (description) box.append(el('p', description)); parent.append(box); return box; },
    button, option(select, value, label) { select.append(el('option', label, { value })); },
    labelled(text, control) { const label = el('label', text); label.append(control); return label; },
    empty(parent, message) { parent.append(el('p', message)); },
    teacherNavGroups: () => [{ id: 'learn', items: [] }], openUtilityPanel: async () => {},
    beforeNavigate: async () => {}, cleanup: () => {}, leaveCurrentView: async () => {}, showError: error => { throw error; },
    notice: () => {}, appConfirm: async () => true,
    classes: [{ id: 'c1', name: '3학년 1반', active: true }], classId: 'c1',
    renderPrimaryNav() {}, watchClassChange: () => () => {}, mountUtilityShell: () => workspace,
    document: { createElement: () => ({ append() {} }), head: { append() {} } },
    findTeacherNavTarget: key => (navFound && key === 'u:guardian-sharing' ? { item: { utility: 'guardian-sharing' }, group: { id: 'class' } } : null),
    openTeacherItem: async (item, group) => { opened.push([item.utility, group.id]); },
    api: async route => {
      const key = route.split('?')[0];
      calls.push(key);
      if (key === 'guardian/links') { if (linksError) throw new Error('links down'); return plain(links); }
      if (key === 'absence-notices') return { notices: plain(notices) };
      if (key === 'attendance') return { date: '2026-11-20', statuses: [], students: [] };
      return {};
    },
  };
  vm.createContext(context);
  context.window = context;
  if (pointer) vm.runInContext(z6Source, context);
  vm.runInContext(attendanceSource, context);
  await context.openUtilityPanel('attendance', '우리 반', '출결 참고');
  await new Promise(resolve => setTimeout(resolve, 20));
  const list = workspace.byClass('attendance-notices')[0];
  return { workspace, calls, opened, list };
}

test('8. attendance: no approved link and no notices shows the new guidance and the button', async () => {
  for (const links of [[], [{ id: 'l1', status: 'pending' }, { id: 'l2', status: 'revoked' }]]) {
    const h = await attendanceHarness({ links });
    assert.match(h.list.textContent, new RegExp(POINTER_TEXT));
    assert.ok(!h.list.textContent.includes(OLD_TEXT));
    assert.ok(h.list.button('보호자 연결 열기'));
    await h.list.button('보호자 연결 열기').action();
    assert.deepEqual(h.opened, [['guardian-sharing', 'class']]);
    assert.equal(h.calls.filter(key => key === 'guardian/links').length, 1, 'links read once');
  }
  const noItem = await attendanceHarness({ links: [], navFound: false });
  assert.match(noItem.list.textContent, new RegExp(POINTER_TEXT));
  assert.equal(noItem.list.buttons().length, 0);
});

test('8b. attendance: an approved link, an unreadable link list, or a missing helper keep the current sentence', async () => {
  const cases = [{ links: [{ id: 'l1', status: 'active' }] }, { linksError: true }, { links: {} }, { links: [], pointer: false }];
  for (const options of cases) {
    const h = await attendanceHarness(options);
    assert.match(h.list.textContent, new RegExp(OLD_TEXT), JSON.stringify(options));
    assert.ok(!h.list.textContent.includes(POINTER_TEXT));
    assert.equal(h.list.buttons().length, 0);
  }
});

test('8c. attendance: notices are shown whatever the links are', async () => {
  const notices = [{ id: 'n1', student_id: 's1', student_name: '김하나', kind: 'absent', kind_label: '결석', date: '2026-11-19', time: null, note: '', status: 'submitted', revision: 1 }];
  for (const links of [[], [{ id: 'l1', status: 'active' }]]) {
    const h = await attendanceHarness({ links, notices });
    assert.match(h.list.textContent, /김하나 · 결석/);
    assert.ok(!h.list.textContent.includes(POINTER_TEXT));
    assert.ok(!h.list.button('보호자 연결 열기'));
  }
});

// ------------------------------------------------------------------ 9. 마음 체크인
test('9. wellbeing: no approved link shows the sentence with a button; the read-failure sentence is unchanged', async () => {
  const source = between(wellbeingSource, 'async function renderGuardian(root, classId, refresh) {', '\n  }\n') + '\n  }\n';
  const SENTENCE = '승인된 보호자 연결이 있어야 마음 지원 요약을 공유할 수 있습니다.';
  const build = ({ links, fail = false, pointer = true }) => {
    const opened = [];
    const context = vm.createContext({ el, Promise, Array, Object,
      section: (parent, title) => { const box = el('section', null, { title }); parent.append(box); return box; },
      qs: () => '', safeList: value => (Array.isArray(value) ? value : []), button,
      api: async route => { if (fail) throw new Error('down'); return route.startsWith('guardian/links') ? plain(links) : []; },
      findTeacherNavTarget: key => (key === 'u:guardian-sharing' ? { item: { utility: 'guardian-sharing' }, group: { id: 'class' } } : null),
      openTeacherItem: async (item, group) => { opened.push([item.utility, group.id]); } });
    if (pointer) vm.runInContext(z6Source, context);
    vm.runInContext(source + '\nthis.renderGuardian = renderGuardian;', context);
    return { context, opened };
  };
  const h = build({ links: [] }), root = new Node('div');
  await h.context.renderGuardian(root, 'c1', async () => {});
  const box = root.children[0];
  assert.match(box.textContent, new RegExp(SENTENCE));
  assert.ok(box.byClass('wb-empty').length >= 1, 'keeps the wb-empty class');
  assert.ok(box.button('보호자 연결 열기'));
  await box.button('보호자 연결 열기').action();
  assert.deepEqual(h.opened, [['guardian-sharing', 'class']]);
  const pending = build({ links: [{ id: 'l1', status: 'pending' }] }), root2 = new Node('div');
  await pending.context.renderGuardian(root2, 'c1', async () => {});
  assert.ok(root2.children[0].button('보호자 연결 열기'));
  const failed = build({ links: [], fail: true }), root3 = new Node('div');
  await failed.context.renderGuardian(root3, 'c1', async () => {});
  assert.match(root3.children[0].textContent, /보호자 연결을 불러오지 못했습니다\. 보호자 연결 화면을 확인해 주세요\./);
  assert.equal(root3.children[0].buttons().length, 0);
  const bare = build({ links: [], pointer: false }), root4 = new Node('div');
  await bare.context.renderGuardian(root4, 'c1', async () => {});
  assert.match(root4.children[0].textContent, new RegExp(SENTENCE));
  assert.equal(root4.children[0].buttons().length, 0);
});

// ------------------------------------------------------------------ sources that must not move
test('guards: markers other tools rely on are untouched', () => {
  assert.ok(essay.includes('async function render(view=currentView) {'));
  assert.ok(essay.includes('async function recordsView(parent) {'));
  assert.ok(essay.includes('const baseClassView = classView;') || read('cloud/site/cloud-learning-ui.js').includes('  const baseClassView = classView;'));
  assert.ok(essay.includes("['classes','problems','assignments','tasks','records','setup','coteachers'].includes(view)"));
  assert.ok(!(essay + dashboard + weeklyCalendar + problemScreen + aiAuthoringScreen + studentAnswerScreen + studentHomeScreen + studentCoursesScreen).includes('coteacherClassCard') && !(essay + dashboard + weeklyCalendar + problemScreen + aiAuthoringScreen + studentAnswerScreen + studentHomeScreen + studentCoursesScreen).includes('coteacherView'));
  const learning = read('cloud/site/cloud-learning-ui.js');
  assert.ok(learning.includes('processingPermissionsSection = async function'));
  assert.ok(!learning.includes('공동 교사 화면 열기'));
});
