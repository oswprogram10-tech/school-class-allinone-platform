'use strict';
// MENU-M7: '처음 설정' only until setup is finished, notification settings moved into the account screen.
// Fake-DOM VM checks only: no browser, no server, synthetic data.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');
const nl = text => text.split(String.fromCharCode(13, 10)).join(String.fromCharCode(10));
const essay = nl(fs.readFileSync(path.join(root, '학생용_프로그램', 'essay.js'), 'utf8'));
// dashboard(parent) (the '오늘' screen) lives in essay-dashboard.js, loaded right after essay.js (plan 5-3).
const dashboard = nl(fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-dashboard.js'), 'utf8'));
// weeklyCalendarView(parent) (the weekly calendar screen) lives in essay-weekly-calendar.js, loaded after essay.js (plan 5-3).
const weeklyCalendar = nl(fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-weekly-calendar.js'), 'utf8'));
// problemView(parent) (the teacher's problem authoring screen) lives in essay-problem.js, loaded after essay.js (plan 5-3).
const problemScreen = nl(fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-problem.js'), 'utf8'));
// openAIAuthoringModal(...) (the AI authoring dialog) lives in essay-ai-authoring.js, loaded after essay.js (plan 5-3).
const aiAuthoringScreen = nl(fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-ai-authoring.js'), 'utf8'));
// studentAnswer(parent, id, options) (the student's answer screen) lives in essay-student-answer.js, loaded after essay.js (plan 5-3).
const studentAnswerScreen = nl(fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-student-answer.js'), 'utf8'));
// studentHome(parent) (the student's home screen) lives in essay-student-home.js, loaded after essay.js (plan 5-3).
const studentHomeScreen = nl(fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-student-home.js'), 'utf8'));
// studentCoursesView(parent) (the student's courses screen) lives in essay-student-courses.js, loaded after essay.js (plan 5-3).
const studentCoursesScreen = nl(fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-student-courses.js'), 'utf8'));

class Node {
  constructor(tag) { this.tag = tag; this.children = []; this.className = ''; this.title = ''; this._text = ''; this.parent = null; this.id = ''; this.attrs = {}; }
  set textContent(value) { this._text = String(value ?? ''); this.children = []; }
  get textContent() { return this._text + this.children.map(child => (child instanceof Node ? child.textContent : String(child))).join(''); }
  append(...items) { items.forEach(item => { if (item instanceof Node) item.parent = this; this.children.push(item); }); }
  replaceChildren(...items) { this.children = []; this.append(...items); }
  remove() { if (this.parent) this.parent.children = this.parent.children.filter(child => child !== this); }
  setAttribute(key, value) { this.attrs[key] = value; }
  all() { return this.children.flatMap(child => (child instanceof Node ? [child, ...child.all()] : [])); }
  get tagName() { return this.tag.toUpperCase(); }
  querySelectorAll(selector) { return this.all().filter(n => n.tag === selector); }
  querySelector(selector) { return this.all().find(n => (selector.startsWith('.') ? String(n.className).split(/\s+/).includes(selector.slice(1)) : n.tag === selector)) || null; }
  buttons() { return this.all().filter(n => n.tag === 'button'); }
  button(label) { return this.buttons().find(n => n.textContent === label); }
}
const el = (tag, text, attrs) => { const node = new Node(tag); if (text !== undefined && text !== null) node.textContent = text; Object.assign(node, attrs || {}); return node; };
const button = (label, action, secondary) => Object.assign(new Node('button'), { _text: label, action, secondary: !!secondary });
const tick = () => new Promise(resolve => setImmediate(resolve));

function sliceFunction(name) {
  const start = essay.indexOf(`function ${name}(`);
  assert.ok(start >= 0, name);
  return essay.slice(start, essay.indexOf('\n}\n', start) + 3);
}

// ------------------------------------------------------------------ menu harness
function menuContext({ cloud = true, setupDecl } = {}) {
  const context = vm.createContext({ console, window: { THINK_GROW_CLOUD: cloud, THINK_GROW_CLOUD_GAME_LINKS: cloud } });
  const layout = essay.slice(essay.indexOf('const TEACHER_NAV_LAYOUT'), essay.indexOf('function teacherNavKeys'));
  vm.runInContext(['function isCloudMode(){ return window.THINK_GROW_CLOUD === true; }', 'function classroomDiagnosisView(){}', 'function coursesView(){}',
    setupDecl === undefined ? '' : `var teacherSetup=${setupDecl};`,
    setupDecl === undefined ? '' : sliceFunction('teacherSetupDone'),
    sliceFunction('teacherNavGroups'), layout, sliceFunction('teacherNavKeys'), sliceFunction('arrangeTeacherNav')].join('\n'), context);
  return context;
}
const settingsItems = context => Array.from(vm.runInContext('arrangeTeacherNav(teacherNavGroups())', context).find(group => group.id === 'settings').items);

// ------------------------------------------------------------------ 1. teacherSetupDone
test('1. teacherSetupDone: unknown counts as not finished', () => {
  const run = decl => {
    const context = vm.createContext({});
    vm.runInContext((decl === undefined ? '' : `var teacherSetup=${decl};`) + sliceFunction('teacherSetupDone') + '\nthis.result = teacherSetupDone();', context);
    return context.result;
  };
  assert.equal(run(undefined), false);
  assert.equal(run('null'), false);
  assert.equal(run('{completed:false}'), false);
  assert.equal(run('{}'), false);
  assert.equal(run('{completed:true}'), true);
  assert.equal(run('{completed:true, cloud:{data_access_allowed:false}}'), false);
  assert.equal(run('{completed:true, cloud:{data_access_allowed:true}}'), true);
});

// ------------------------------------------------------------------ 2. menu
test('2. settings group: 처음 설정 only before finishing, no teacher 알림 설정 item, descriptions short', () => {
  for (const cloud of [true, false]) {
    const open = settingsItems(menuContext({ cloud, setupDecl: '{completed:false}' }));
    assert.deepEqual(open.map(item => item.label), ['처음 설정', '계정·데이터·백업', '화면 맞춤·접근성']);
    assert.deepEqual(open.map(item => item.view || 'u:' + item.utility), ['setup', 'records', 'u:settings']);
    const done = settingsItems(menuContext({ cloud, setupDecl: '{completed:true}' }));
    assert.deepEqual(done.map(item => item.label), ['계정·데이터·백업', '화면 맞춤·접근성']);
    for (const item of [...open, ...done]) {
      assert.notEqual(item.href, '/notifications.html');
      assert.ok(item.description.length <= 30, item.label + ': ' + item.description);
    }
    const blocked = settingsItems(menuContext({ cloud, setupDecl: '{completed:true, cloud:{data_access_allowed:false}}' }));
    assert.equal(blocked[0].label, '처음 설정');
  }
  const groups = vm.runInContext('teacherNavGroups()', menuContext({ setupDecl: 'null' }));
  assert.ok(!groups.flatMap(group => group.items || []).some(item => item.href === '/notifications.html'));
});

test('2b. the student menu keeps its 알림 설정 item', () => {
  assert.match(essay, /records\.push\(\{href:'\/notifications\.html', label:'알림 설정'/);
  const teacherPart = essay.slice(essay.indexOf('function teacherNavGroups('), essay.indexOf('const TEACHER_NAV_LAYOUT'));
  assert.ok(!teacherPart.includes('/notifications.html'));
});

test('3. teacherNavGroups runs where teacherSetup is not declared', () => {
  const context = menuContext({ cloud: true });
  assert.equal(vm.runInContext('typeof teacherSetup', context), 'undefined');
  const items = settingsItems(context);
  assert.equal(items[0].label, '처음 설정');
  assert.equal(items.length, 3);
});

test('3b. layout, labels and hero copy', () => {
  const layout = essay.slice(essay.indexOf('const TEACHER_NAV_LAYOUT'), essay.indexOf('const TEACHER_NAV_STEPS'));
  assert.match(layout, /settings:\['setup','records','u:settings'\]/);
  assert.ok(!layout.includes('/notifications.html'));
  assert.match(essay, /setup:\['설정','처음 설정'\]/);
  assert.ok(essay.includes("settings:'계정과 알림, AI 연결, 백업을 한곳에서 정해요.'"));
  assert.ok(essay.includes("settings:[['처음 설정', stats.setupDone"));
  assert.ok(!(essay + dashboard + weeklyCalendar + problemScreen + aiAuthoringScreen + studentAnswerScreen + studentHomeScreen + studentCoursesScreen).includes('운영 준비·학교 확인'));
  const nav = vm.createContext({});
  vm.runInContext('var teacherSetup={completed:true};var navContext={};function setNavContext(g,l){navContext={g,l};}\n'
    + 'const teacherViewMeta={setup:["설정","처음 설정"],records:["설정","계정·데이터·백업"],dashboard:["오늘","오늘"]};'
    + sliceFunction('teacherSetupDone') + sliceFunction('setNavContextForView'), nav);
  vm.runInContext("setNavContextForView('setup')", nav);
  assert.equal(nav.navContext.l, '내 운영 설정');
  vm.runInContext("teacherSetup={completed:false};setNavContextForView('setup')", nav);
  assert.equal(nav.navContext.l, '처음 설정');
  vm.runInContext("teacherSetup={completed:true};setNavContextForView('records')", nav);
  assert.equal(nav.navContext.l, '계정·데이터·백업');
});

// ------------------------------------------------------------------ recordsView harness
// End marker: the pointer comment essay.js keeps where studentHome() was; the function moved to essay-student-home.js (plan 5-3).
const recordsSource = essay.slice(essay.indexOf('async function recordsView(parent) {'), essay.indexOf("// studentHome(parent), the student's home screen, lives in essay-student-home.js"));

function harness({ cloud = true, setupDecl = '{completed:true}', notifications, view = 'records' } = {}) {
  const calls = [], renders = [], navigations = [];
  const context = vm.createContext({
    console, Promise, Array, Object, JSON, Date, Set, Error, Number, String, Map, encodeURIComponent, decodeURIComponent,
    window: { THINK_GROW_CLOUD: cloud },
    document: { createTextNode: text => text },
    classId: '', role: 'teacher', currentView: view, cleanup() {},
    isCloudMode: () => cloud,
    el, button,
    card: (parent, title) => {
      const box = new Node('section'); box.title = title; box.className = 'card'; parent.append(box);
      box.append(el('div', null, { className: 'dashboard-card-head' }), el('h2', title));
      return box;
    },
    field: (parent, label, name) => { const node = new Node('input'); node.name = name; parent.append(node); return node; },
    helpNote() {}, credentialModal() {}, notice() {}, showError(error) { throw error; },
    render: target => { renders.push(target); },
    navigateTo: href => { navigations.push(href); },
    api: async route => {
      calls.push(route);
      if (route === 'notifications/settings') {
        if (notifications instanceof Error) throw notifications;
        return notifications;
      }
      return [];
    },
  });
  vm.runInContext((setupDecl === 'none' ? '' : `var teacherSetup=${setupDecl};`) + sliceFunction('teacherSetupDone'), context);
  vm.runInContext(recordsSource + '\nthis.recordsView = recordsView;', context);
  const draw = async () => { const mount = new Node('div'); await context.recordsView(mount); return mount; };
  return { context, calls, renders, navigations, draw };
}
const sectionOf = (mount, id) => mount.all().find(node => node.id === id);

// ------------------------------------------------------------------ 4. first card
test('4. account screen first card: finished vs not finished, both open setup', async () => {
  for (const [decl, line, label] of [['{completed:true}', '내 운영 설정: 마침', '내 운영 설정 열기'], ['{completed:false}', '처음 설정이 아직 남아 있어요.', '처음 설정 이어서 하기']]) {
    const h = harness({ cloud: false, setupDecl: decl });
    const mount = await h.draw();
    const first = mount.children[0];
    assert.equal(first.title, '자료·운영 설정');
    assert.ok(first.textContent.includes(line), first.textContent);
    const other = label === '내 운영 설정 열기' ? '처음 설정 이어서 하기' : '내 운영 설정 열기';
    assert.ok(first.button(label) && !first.button(other));
    first.button(label).action();
    assert.deepEqual(h.renders, ['setup']);
  }
  const unknown = harness({ cloud: false, setupDecl: 'none' });
  const mount = await unknown.draw();
  assert.ok(mount.children[0].button('처음 설정 이어서 하기'));
});

// ------------------------------------------------------------------ 5. notification area
const notifyOf = mount => sectionOf(mount, 'settings-account').all().find(node => String(node.className) === 'settings-notify');

test('5. online: push and email summary lines follow the response, only the masked address is shown', async () => {
  const cases = [
    [{ push_enabled: true, email_digest_enabled: true, email_verified: true, email_masked: 'k•••@example.com', push_subscription_count: 2 }, '푸시 알림: 켜짐', '이메일 요약: 켜짐 · k•••@example.com'],
    [{ push_enabled: false, email_digest_enabled: false, email_verified: false, email_masked: '' }, '푸시 알림: 꺼짐', '이메일 요약: 꺼짐'],
    [{ push_enabled: true, email_digest_enabled: true, email_verified: false, email_masked: 'k•••@example.com' }, '푸시 알림: 켜짐', '이메일 요약: 꺼짐'],
    [{ push_enabled: false, email_digest_enabled: true, email_verified: true, email_masked: 'a•••@school.kr' }, '푸시 알림: 꺼짐', '이메일 요약: 켜짐 · a•••@school.kr'],
  ];
  for (const [response, push, mail] of cases) {
    const h = harness({ notifications: response });
    const mount = await h.draw();
    await tick();
    const notify = notifyOf(mount);
    assert.ok(notify, 'notify area inside 01 account');
    assert.equal(notify.all().find(n => n.tag === 'h3').textContent, '알림');
    assert.ok(notify.textContent.includes(push), notify.textContent);
    assert.ok(notify.textContent.includes(mail), notify.textContent);
    assert.ok(!notify.textContent.includes('불러오는 중'));
    assert.ok(notify.textContent.includes("'로그인 주소로 받기'를 눌러 인증번호 없이"));
    assert.equal(notify.id, '');
    notify.button('알림 설정 열기').action();
    assert.deepEqual(h.navigations, ['/notifications.html']);
  }
});

test('5b. the frame and the button are drawn before the read finishes', async () => {
  let release;
  const h = harness({ notifications: {} });
  const original = h.context.api;
  h.context.api = route => (route === 'notifications/settings' ? new Promise(resolve => { release = () => resolve({ push_enabled: true, email_digest_enabled: false }); }) : original(route));
  const mount = await h.draw();
  const notify = notifyOf(mount);
  assert.ok(notify.button('알림 설정 열기'));
  assert.ok(notify.textContent.includes('불러오는 중'));
  release(); await tick();
  assert.ok(notify.textContent.includes('푸시 알림: 켜짐'));
});

test('5c. leaving the screen before the read finishes does nothing', async () => {
  let release;
  const h = harness({ notifications: {} });
  const original = h.context.api;
  h.context.api = route => (route === 'notifications/settings' ? new Promise(resolve => { release = () => resolve({ push_enabled: true }); }) : original(route));
  const mount = await h.draw();
  const notify = notifyOf(mount);
  h.context.currentView = 'dashboard';
  release(); await tick();
  assert.ok(!notify.textContent.includes('푸시 알림'));
});

test('6. read failure: error sentence and button stay, the other cards are drawn', async () => {
  const h = harness({ notifications: new Error('boom') });
  const mount = await h.draw();
  await tick();
  const notify = notifyOf(mount);
  assert.ok(notify.textContent.includes('알림 상태를 불러오지 못했습니다.'));
  assert.ok(!notify.textContent.includes('푸시 알림'));
  assert.ok(notify.button('알림 설정 열기'));
  assert.deepEqual(['settings-account', 'settings-data', 'settings-ai', 'settings-records'].map(id => !!sectionOf(mount, id)), [true, true, true, true]);
  assert.equal(mount.children.filter(n => n.id).length, 4);
});

test('7. classroom PC: no notification area and no notifications/settings call', async () => {
  const h = harness({ cloud: false });
  const mount = await h.draw();
  await tick();
  assert.equal(notifyOf(mount), undefined);
  assert.ok(!h.calls.includes('notifications/settings'));
  assert.ok(!mount.textContent.includes('알림 설정 열기'));
});

// ------------------------------------------------------------------ 8. deploy anchors
test('8. the strings the deploy script replaces are still there exactly once', () => {
  for (const anchor of ['async function render(view=currentView) {', 'async function recordsView(parent) {', "$('workspace').hidden=false; await refresh();"]) {
    assert.equal(essay.split(anchor).length - 1, 1, anchor);
  }
});
