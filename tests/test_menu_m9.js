'use strict';
// MENU-M9: 수업 전 점검과 수업 마무리가 '오늘' 화면의 카드 '수업 열고 마치기'로 옮겨 가고, 메뉴 '수업 운영 기록'이 없어지고,
// 진행 중인 탐구 활동으로 가는 띠가 '오늘' 화면에 생긴다. Fake-DOM VM checks only: no browser, no server, synthetic data.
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
const tick = () => new Promise(resolve => setImmediate(resolve));

class Element {
  constructor(tag) {
    this.tagName = tag.toLowerCase(); this.children = []; this.dataset = {}; this._text = ''; this._value = ''; this.disabled = false; this.checked = false; this.hidden = false;
    this.parentElement = null;
    const classes = new Set(); this.classList = { add: v => classes.add(v), remove: v => classes.delete(v), contains: v => classes.has(v), toggle: (v, on) => (on ? classes.add(v) : classes.delete(v)) };
    this.style = {};
  }
  set textContent(value) { this._text = String(value ?? ''); this.children = []; }
  get textContent() { return this._text + this.children.map(c => c.textContent).join(''); }
  set value(value) { this._value = String(value ?? ''); }
  get value() { return this.tagName === 'select' && !this._value ? this.children[0]?.value || '' : this._value; }
  set innerHTML(_) { throw new Error('Unsafe HTML write'); }
  _adopt(child) {
    if (!(child instanceof Element)) { const text = new Element('#text'); text.textContent = child; child = text; }
    child.remove(); child.parentElement = this; return child;
  }
  append(...values) { for (const value of values) this.children.push(this._adopt(value)); }
  prepend(...values) { const nodes = values.map(value => this._adopt(value)); this.children.unshift(...nodes); }
  replaceChildren(...values) { this.children.forEach(c => { c.parentElement = null; }); this.children = []; this._text = ''; this.append(...values); }
  remove() { if (this.parentElement) { this.parentElement.children = this.parentElement.children.filter(c => c !== this); this.parentElement = null; } }
  get parentNode() { return this.parentElement || null; }
  insertBefore(node, ref) { node = this._adopt(node); const index = ref ? this.children.indexOf(ref) : -1; if (index < 0) this.children.push(node); else this.children.splice(index, 0, node); return node; }
  matches(selector) {
    const named = selector.match(/^\[name="([^"]+)"\]$/); if (named) return this.name === named[1];
    const dotted = selector.split('.');
    return (!dotted[0] || this.tagName === dotted[0]) && dotted.slice(1).every(cls => String(this.className || '').split(' ').includes(cls));
  }
  querySelectorAll(selector) { const list = selector.split(',').map(s => s.trim()), found = []; const visit = e => { for (const c of e.children) { if (list.some(s => c.matches(s))) found.push(c); visit(c); } }; visit(this); return found; }
  querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
  setAttribute(key, value) { this[key] = value; }
  getAttribute(key) { return this[key] === undefined ? null : this[key]; }
  removeAttribute(key) { delete this[key]; }
  closest() { return null; }
  focus() {}
  scrollIntoView() {}
  addEventListener() {}
  removeEventListener() {}
  click() { if (!this.disabled) return this.onclick?.(); }
  all() { return this.children.flatMap(c => [c, ...c.all()]); }
  buttons() { return this.all().filter(n => n.tagName === 'button'); }
  button(label) { return this.buttons().find(n => n.textContent === label); }
  has(label) { return this.textContent.includes(label); }
}
const clone = value => JSON.parse(JSON.stringify(value));
const headingOf = node => node.all().find(n => n.tagName === 'h2')?.textContent || '';

const OWNER = { id: 'c1', name: '5학년 1반', owner: true, permissions: [], subjects: [] };
const SHARED = { id: 'c1', name: '5학년 1반', owner: false, permissions: ['read'], subjects: ['과학'] };
const STATUS = { student_direct_url: 'https://school.test/학생용_프로그램/' };
const ISO = '2026-11-24T01:00:00Z';

// cloud: also load the online modules, which replace lessonRunSection with the online version.
function harness({ cloud = false, role = 'teacher', rooms = [OWNER], classId = 'c1', activities = [], activitiesError = false } = {}) {
  const calls = [], renders = [], responses = new Map(), intervals = [], notices = [], opened = [], requests = [];
  const ids = new Map(); for (const id of ['notice', 'auth', 'workspace']) ids.set(id, new Element('div'));
  const body = new Element('body'); body.dataset.role = role;
  const hooks = { activities: () => activities };
  const document = { body, createElement: tag => new Element(tag), createElementNS: (ns, tag) => new Element(tag), createTextNode: v => { const t = new Element('#text'); t.textContent = v; return t; }, getElementById: id => ids.get(id) || null, querySelector: () => null, addEventListener() {} };
  const context = vm.createContext({
    document, URL, URLSearchParams, Blob, Date, Map, Set, Event, console, Promise,
    location: { origin: 'https://school.test', protocol: 'https:', hash: '', search: '', pathname: '/학생용_프로그램/essay.html' },
    localStorage: { getItem: () => null, setItem() {} }, crypto: { randomUUID: () => 'test-request-uuid' },
    confirm: () => true, prompt: () => '', appConfirm: async () => true, appAlert() {}, appPrompt: async () => '',
    setTimeout, clearTimeout, setInterval: () => { intervals.push(1); return 0; }, clearInterval() {},
    fetch: async (url, options = {}) => {
      requests.push(url);
      if (url === '/api/inquiry/activities') {
        calls.push({ action: 'inquiry-activities' });
        if (activitiesError) return { ok: false, status: 500, json: async () => ({ error: 'boom' }) };
        return { ok: true, status: 200, json: async () => clone(hooks.activities()) };
      }
      if (url === '/api/status') { calls.push({ action: 'status' }); return { ok: true, status: 200, json: async () => clone(responses.get('status') || STATUS) }; }
      assert.ok(url.startsWith('/api/essay/'), url);
      const parsed = new URL(url, 'https://school.test'), action = parsed.pathname.split('/').at(-1);
      const data = options.body ? JSON.parse(options.body) : undefined;
      calls.push({ action, data, params: Object.fromEntries(parsed.searchParams) });
      let result = responses.has(action) ? responses.get(action) : {};
      if (typeof result === 'function') result = await result({ action, data });
      if (result && result.error) return { ok: false, status: result.status || 500, json: async () => clone(result) };
      return { ok: true, status: 200, json: async () => clone(result) };
    },
  });
  context.window = context; context.window.addEventListener = () => {}; context.window.removeEventListener = () => {}; context.window.print = () => {};
  if (cloud) context.window.THINK_GROW_CLOUD = true;
  const run = source => vm.runInContext(source, context);
  run(essay.slice(0, essay.indexOf("$('login-form').onsubmit=")));
  run(dashboard);
  // essay-student-home.js (studentHome()) also runs before the other scripts, as in the bundle (plan 5-3).
  run(studentHomeScreen);
  const names = cloud ? ['essay-extra.js', 'essay-foundation.js', 'essay-curriculum.js', 'essay-stage2.js', 'essay-stage3.js', 'essay-stage4.js'] : ['essay-foundation.js'];
  for (const name of names) {
    let source = fs.readFileSync(path.join(root, '학생용_프로그램', name), 'utf8');
    if (name === 'essay-stage4.js') source = source.replaceAll('window.classId', 'classId').replaceAll('window.assignments', 'assignments');
    run(source);
  }
  if (cloud) {
    run('var onboardingView=async function(){return "x"};');
    run(fs.readFileSync(path.join(root, 'cloud/site/cloud-learning-ui.js'), 'utf8'));
  }
  context.captureRender = view => renders.push(view);
  context.captureOpen = (kind, group, label) => opened.push({ kind, group, label, activityId: run('inquiryStartActivityId') });
  run('render=async function(view){captureRender(view)}; refresh=async function(){}; openUtilityPanel=async function(kind,group,label){captureOpen(kind,group,label)};');
  run(`classes=${JSON.stringify(rooms)};classId=${JSON.stringify(classId)};assignments=[];problems=[];`);
  const noticeText = () => ids.get('notice').textContent;
  return { context, run, calls, renders, responses, intervals, opened, requests, hooks, noticeText, workspace: ids.get('workspace') };
}
const countOf = (h, action) => h.calls.filter(c => c.action === action).length;
const lessonRows = [{ id: 'L1', created_at: ISO, expires: 1792200000, closed_at: null, backup_state: 'pending' }];

// ------------------------------------------------------------------ 1. menu and screen names
function navContext() {
  const context = vm.createContext({ console, window: { THINK_GROW_CLOUD: true, THINK_GROW_CLOUD_GAME_LINKS: true } });
  const fn = name => { const start = essay.indexOf(`function ${name}(`); assert.ok(start >= 0, name); return essay.slice(start, essay.indexOf('\n}\n', start) + 3); };
  const layout = essay.slice(essay.indexOf('const TEACHER_NAV_LAYOUT'), essay.indexOf('function teacherNavKeys'));
  vm.runInContext(['function isCloudMode(){ return true; }', 'function classroomDiagnosisView(){}', 'function coursesView(){}',
    fn('teacherNavGroups'), layout, fn('teacherNavKeys'), fn('arrangeTeacherNav')].join('\n'), context);
  return context;
}

test('1. no 수업 운영 기록 in 우리 반, no foundation in the render table or the screen names', () => {
  const context = navContext();
  const raw = vm.runInContext('teacherNavGroups().find(group => group.id === "class").items.map(item => item.view || item.label)', context);
  assert.deepEqual(Array.from(raw), ['classes']);
  assert.deepEqual(Array.from(vm.runInContext('TEACHER_NAV_LAYOUT.class', context)), ['classes', 'u:seating', 'u:guardian-sharing', 'u:attendance', 'u:wellbeing', 'u:points', 'u:class-showcase']);
  assert.ok(!/foundation:/.test(essay + dashboard + weeklyCalendar + problemScreen + aiAuthoringScreen + studentAnswerScreen + studentHomeScreen + studentCoursesScreen), 'no foundation entry in the render table or the screen names');
  assert.ok(!(essay + dashboard + weeklyCalendar + problemScreen + aiAuthoringScreen + studentAnswerScreen + studentHomeScreen + studentCoursesScreen).includes('수업 운영 기록'));
  assert.ok(!(essay + dashboard + weeklyCalendar + problemScreen + aiAuthoringScreen + studentAnswerScreen + studentHomeScreen + studentCoursesScreen).includes('foundationView'));
  const cloudBackup = read('cloud/site/cloud-backup-ui.js');
  assert.ok(!cloudBackup.includes('수업 운영 기록에서'));
  assert.ok(cloudBackup.includes('수업별 상태는 오늘 화면의 \\\'수업 열고 마치기\\\'에서 확인할 수 있습니다.'));
});

test('1b. the old screen name opens the 오늘 screen', async () => {
  const h = harness();
  // the render table falls back to dashboard for an unknown name; render() itself is replaced in this harness, so read the table.
  assert.ok(!/foundation/.test(essay.slice(essay.indexOf('coteachers:parent=>'), essay.indexOf('coteachers:parent=>') + 600)));
  assert.equal(h.run('typeof foundationView'), 'undefined');
});

test('1c. the deploy script anchors are still there exactly once', () => {
  for (const anchor of ['async function render(view=currentView) {', 'async function recordsView(parent) {', "$('workspace').hidden=false; await refresh();"]) {
    assert.equal(essay.split(anchor).length - 1, 1, anchor);
  }
});

// ------------------------------------------------------------------ 2. the card on the 오늘 screen
async function drawToday(h) {
  h.context.teacherSiteHero = parent => { const more = new Element('div'); more.className = 'teacher-hero-more'; parent.append(more); return new Proxy({ more }, { get: (target, key) => (key in target ? target[key] : () => {}) }); };
  await h.run("dashboard($('workspace'))");
  await tick(); await tick();
  return h.workspace.all().find(n => n.className === 'teacher-hero-more') || h.workspace;
}
const topChildren = more => more.children.map(c => headingOf(c) || c.className);

test('2. teacher: 수업 열고 마치기 follows 지금 처리할 일; student and a missing lessonRunSection get no card', async () => {
  for (const cloud of [false, true]) {
    const h = harness({ cloud });
    const more = await drawToday(h);
    const order = topChildren(more);
    const at = order.indexOf('지금 처리할 일');
    assert.ok(at >= 0, order.join(' | '));
    assert.equal(order[at + 1], '수업 열고 마치기', order.join(' | '));
    assert.equal(order.filter(title => title === '수업 열고 마치기').length, 1);
    const lesson = more.children[at + 1];
    assert.ok(lesson.textContent.includes('오늘 · 수업'));
    assert.equal(countOf(h, 'lesson-preflight'), 1, 'the section reads once');
    assert.ok(lesson.button(cloud ? '수업 운영 기록 시작' : '수업 열기·일회용 QR 카드 발급'));
  }
  const student = harness({ role: 'student' });
  student.context.teacherSiteHero = () => { throw new Error('students never get the hero'); };
  await student.run("dashboard($('workspace'))"); await tick();
  assert.ok(!student.workspace.textContent.includes('수업 열고 마치기'));
  assert.equal(countOf(student, 'lesson-preflight'), 0);
  assert.equal(countOf(student, 'inquiry-activities'), 0);
  const missing = harness();
  missing.context.lessonRunSection = undefined;
  const more = await drawToday(missing);
  assert.ok(!more.textContent.includes('수업 열고 마치기'));
  assert.equal(topChildren(more)[0], '지금 처리할 일');
});

// ------------------------------------------------------------------ 3. the section itself, both versions
test('3. no class or shared teacher: one sentence and no request (both versions)', async () => {
  for (const cloud of [false, true]) {
    const none = harness({ cloud, classId: '' });
    const host = new Element('div');
    await none.context.lessonRunSection(host);
    assert.equal(host.textContent, '위쪽에서 학급을 고르면 수업을 열 수 있어요.');
    assert.equal(none.calls.length, 0);
    const shared = harness({ cloud, rooms: [SHARED] });
    const host2 = new Element('div');
    await shared.context.lessonRunSection(host2);
    assert.equal(host2.textContent, '수업 열기와 마무리는 대표 교사가 합니다.');
    assert.equal(shared.calls.length, 0);
  }
});

test('3b. owner: reads lesson-preflight, shows the button; an empty {} answer draws without an error', async () => {
  for (const cloud of [false, true]) {
    const h = harness({ cloud });
    h.responses.set('lesson-preflight', { active_student_accounts: 3, free_bytes: 5 * 1024 ** 3, latest_backup_at: 1792000000, lessons: [] });
    const host = new Element('div'); host.append(new Element('p'));
    await h.context.lessonRunSection(host);
    assert.equal(h.calls.find(c => c.action === 'lesson-preflight').params.class_id, 'c1');
    assert.ok(host.button(cloud ? '수업 운영 기록 시작' : '수업 열기·일회용 QR 카드 발급'));
    assert.ok(host.has('활성 학생 계정 3명'));
    assert.equal(cloud ? !!host.button('학생 명단·로그인 열기') : true, true);
    assert.equal(host.children.filter(n => n.className === 'error').length, 0);
    const empty = harness({ cloud });
    const host2 = new Element('div');
    await empty.context.lessonRunSection(host2);
    assert.equal(host2.children.filter(n => n.className === 'error').length, 0);
    assert.ok(host2.button(cloud ? '수업 운영 기록 시작' : '수업 열기·일회용 QR 카드 발급'));
    assert.ok(!/NaN|undefined|Invalid Date/.test(host2.textContent), host2.textContent);
  }
});

test('3c. online: opening and closing a lesson draw only this section again, with the same values as before', async () => {
  const h = harness({ cloud: true });
  h.responses.set('lesson-preflight', { active_student_accounts: 1, free_bytes: null, latest_backup_at: ISO, lessons: lessonRows });
  h.responses.set('lesson-open', ({ data }) => { assert.deepEqual(data, { class_id: 'c1', minutes: 30, issue_cards: false }); return { id: 'n1' }; });
  h.responses.set('lesson-close', ({ data }) => { assert.deepEqual(data, { id: 'L1' }); return { closed: true, backup: 'not_created' }; });
  const host = new Element('div');
  await h.context.lessonRunSection(host);
  assert.equal(countOf(h, 'lesson-preflight'), 1);
  await host.button('수업 운영 기록 시작').click(); await tick();
  assert.equal(countOf(h, 'lesson-open'), 1);
  assert.equal(countOf(h, 'lesson-preflight'), 2, 'the section reads again');
  assert.deepEqual(h.renders, [], 'the whole screen is not drawn again');
  assert.ok(h.noticeText().includes('수업 운영 기록을 시작했습니다'));
  await host.button('수업 종료').click(); await tick();
  assert.equal(countOf(h, 'lesson-close'), 1);
  assert.equal(countOf(h, 'lesson-preflight'), 3);
  assert.deepEqual(h.renders, []);
  assert.ok(h.noticeText().includes('수업 종료 · 백업 생성되지 않음'));
});

test('3d. classroom PC: the entry cards are issued in place, closing draws only this section again', async () => {
  const h = harness();
  h.responses.set('lesson-preflight', { active_student_accounts: 2, free_bytes: 1024 ** 3, latest_backup_at: 1792000000, lessons: lessonRows });
  h.responses.set('lesson-open', ({ data }) => { assert.deepEqual(data, { class_id: 'c1', minutes: 30 }); return { expires: 1792200000, cards: [{ token: 'tk1', number: 1, name: '가나' }] }; });
  h.responses.set('lesson-close', ({ data }) => { assert.deepEqual(data, { id: 'L1' }); return { backup: 'saved' }; });
  const host = new Element('div');
  await h.context.lessonRunSection(host);
  await host.button('수업 열기·일회용 QR 카드 발급').click(); await tick();
  const cards = host.all().filter(n => n.className === 'entry-card');
  assert.equal(cards.length, 1);
  assert.ok(host.button('입장 카드 인쇄'), 'the print button is inside the entry cards');
  assert.deepEqual(h.renders, []);
  await host.button('수업 종료·일관된 백업 저장').click(); await tick();
  assert.equal(countOf(h, 'lesson-close'), 1);
  assert.equal(countOf(h, 'lesson-preflight'), 2);
  assert.deepEqual(h.renders, []);
  assert.ok(h.noticeText().includes('수업 종료 · 백업 저장 완료'));
  assert.ok(!host.all().some(n => n.className === 'entry-card'), 'the section was drawn again');
});

test('3e. a failed read leaves only the error sentence in the box (both versions)', async () => {
  for (const cloud of [false, true]) {
    const h = harness({ cloud });
    h.responses.set('lesson-preflight', { error: '점검을 읽지 못했습니다.', status: 500 });
    const host = new Element('div');
    await h.context.lessonRunSection(host);
    assert.equal(host.children.length, 1);
    assert.equal(host.children[0].className, 'error');
    assert.equal(host.textContent, '점검을 읽지 못했습니다.');
  }
});

test('3f. the print rule for entry cards also works on the 오늘 screen', () => {
  const css = read('학생용_프로그램/essay.css');
  assert.ok(css.includes('body.print-entry.dashboard-view .teacher-hero-left'));
  assert.ok(css.includes('body.print-entry.dashboard-view #workspace .teacher-hero-more > section.card'));
  assert.ok(css.includes('body.print-entry .entry-cards,body.print-entry .entry-cards * {visibility:visible;}'));
});

// ------------------------------------------------------------------ 4. the 진행 중인 탐구 활동 띠
const live = (id, title, classId, extra = {}) => ({ id, title, class_id: classId, status: 'in_progress', ...extra });
const NAV_FOUND = '(key => key === "u:inquiry" ? {item:{utility:"inquiry",label:"함께 탐구실"},group:{id:"prepare",label:"수업 자료"}} : null)';
async function todayWithActivities(options) {
  const h = harness(options);
  h.run(`findTeacherNavTarget=${NAV_FOUND};`);
  const more = await drawToday(h);
  return { h, more, banners: more.all().filter(n => String(n.className).split(' ').includes('inquiry-live-banner')) };
}

test('4. two running and one waiting: two lines, the picked class first', async () => {
  const { more, banners } = await todayWithActivities({
    rooms: [OWNER, { id: 'c2', name: '5학년 2반', owner: true, permissions: [] }],
    activities: [live('a1', '물의 순환', 'c2'), { id: 'a2', title: '대기 중', class_id: 'c1', status: 'waiting' }, live('a3', '식물의 한살이', 'c1', { class_name: '5학년 1반' })],
  });
  assert.equal(banners.length, 2);
  assert.equal(banners[0].children[0].textContent, '진행 중인 탐구 활동: 식물의 한살이 · 5학년 1반');
  assert.equal(banners[1].children[0].textContent, '진행 중인 탐구 활동: 물의 순환 · 5학년 2반', 'class name found by class_id');
  assert.ok(banners.every(b => b.button('탐구실 열기')));
  assert.ok(String(banners[0].className).split(' ').includes('coteacher-banner'));
  const order = more.children.map(c => String(c.className).includes('inquiry-live-banner') ? 'banner' : headingOf(c));
  assert.deepEqual(order.slice(0, 4), ['banner', 'banner', '지금 처리할 일', '수업 열고 마치기']);
});

test('4b. five running: three lines and one more line saying two more', async () => {
  const { banners } = await todayWithActivities({ activities: [1, 2, 3, 4, 5].map(n => live('a' + n, '활동 ' + n, 'c1')) });
  assert.equal(banners.length, 4);
  assert.equal(banners.slice(0, 3).filter(b => b.button('탐구실 열기')).length, 3);
  assert.equal(banners[3].textContent, '그 밖에 2개가 더 진행 중이에요.');
  assert.ok(!banners[3].button('탐구실 열기'));
});

test('4c. no request when the teacher has no inquiry activity; no strip for {}, a failure or a missing menu item', async () => {
  const none = harness();
  none.run('teacherReadiness={loaded:true,curriculum:false,graded:false,inquiry:false,courses:false,adaptive:false};');
  none.run(`findTeacherNavTarget=${NAV_FOUND};`);
  await drawToday(none);
  assert.equal(countOf(none, 'inquiry-activities'), 0);
  const unknown = harness({ activities: [live('a1', '활동', 'c1')] });
  unknown.run(`findTeacherNavTarget=${NAV_FOUND};teacherReadiness={loaded:false,inquiry:false};`);
  await drawToday(unknown);
  assert.equal(countOf(unknown, 'inquiry-activities'), 1, 'not read yet: ask');
  for (const options of [{ activities: {} }, { activities: [], activitiesError: true }, { activities: [{ id: 'x', title: '끝', class_id: 'c1', status: 'finished' }] }]) {
    const { banners, h } = await todayWithActivities(options);
    assert.equal(banners.length, 0);
    assert.equal(countOf(h, 'inquiry-activities'), 1);
  }
  const noMenu = harness({ activities: [live('a1', '활동', 'c1')] });
  noMenu.run('findTeacherNavTarget=() => null;');
  const more = await drawToday(noMenu);
  assert.ok(!more.textContent.includes('진행 중인 탐구 활동'));
});

test('4d. leaving the screen before the answer arrives draws nothing', async () => {
  let release;
  const h = harness();
  h.run(`findTeacherNavTarget=${NAV_FOUND};`);
  h.hooks.activities = () => [live('a1', '활동', 'c1')];
  const original = h.context.fetch;
  h.context.fetch = (url, options) => (url === '/api/inquiry/activities' ? new Promise(resolve => { release = () => resolve(original(url, options)); }) : original(url, options));
  const more = await drawToday(h);
  h.run('cleanup()');
  release(); await tick(); await tick();
  assert.ok(!more.textContent.includes('진행 중인 탐구 활동'));
});

test('5. 탐구실 열기 opens the activity: the id is set while the panel opens, empty afterwards', async () => {
  const { h, banners } = await todayWithActivities({ activities: [live('act_7', '활동', 'c1'), live('act_8', '다른 활동', 'c1')] });
  await banners[1].button('탐구실 열기').click(); await tick();
  assert.deepEqual(plain(h.opened), [{ kind: 'inquiry', group: '수업 자료', label: '함께 탐구실', activityId: 'act_8' }]);
  assert.equal(h.run('inquiryStartActivityId'), '');
  await banners[0].button('탐구실 열기').click(); await tick();
  assert.equal(h.opened[1].activityId, 'act_7');
  assert.equal(h.run('inquiryStartActivityId'), '');
});
const plain = value => JSON.parse(JSON.stringify(value));

test('5b. an id with odd characters is not passed on, and the value is cleared even when opening fails', async () => {
  const { h, banners } = await todayWithActivities({ activities: [live('a b/../c', '활동', 'c1')] });
  await banners[0].button('탐구실 열기').click(); await tick();
  assert.equal(h.opened[0].activityId, '');
  h.run('openUtilityPanel=async function(){ throw new Error("fail"); }; showError=function(){};');
  const again = await todayWithActivities({ activities: [live('ok1', '활동', 'c1')] });
  again.h.run('openUtilityPanel=async function(){ throw new Error("fail"); }; showError=function(){};');
  await again.banners[0].button('탐구실 열기').click(); await tick();
  assert.equal(again.h.run('inquiryStartActivityId'), '');
});

test('6. the 오늘 screen starts no interval; the page-owned polling stays out', async () => {
  const { h } = await todayWithActivities({ activities: [live('a1', '활동', 'c1')] });
  assert.equal(h.intervals.length, 0);
  const block = essay.slice(essay.indexOf('function showInquiryLiveBanners'), essay.indexOf("// dashboard(parent), the teacher's first screen, lives in essay-dashboard.js"));
  assert.ok(!block.includes('setInterval'));
});

test('7. 함께 탐구실 belongs to 수업 자료 in the address table', () => {
  assert.match(essay, /inquiry: \{utility:'inquiry', group:'수업 자료', label:'함께 탐구실'/);
});
