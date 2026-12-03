'use strict';
// MENU-M4: teacher '과제' screen (tabs 평가 과제 / 일반 과제) and the separate '알림장' screen.
// VM checks with a tiny fake DOM: no browser, network or server.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const nl = text => text.split(String.fromCharCode(13, 10)).join(String.fromCharCode(10));
const read = rel => nl(fs.readFileSync(path.join(root, rel), 'utf8'));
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
const extra = read('학생용_프로그램/essay-extra.js');
const css = read('학생용_프로그램/essay.css');

function sliceFunction(name, source = essay) {
  const start = source.indexOf(`function ${name}(`);
  assert.ok(start >= 0, name);
  const from = source.lastIndexOf('\n', start) + 1;
  const asyncStart = source.startsWith('async ', from) ? from : start;
  return source.slice(asyncStart, source.indexOf('\n}\n', start) + 3);
}

function makeEl(tag, text, props) {
  const e = { tag, children: [], attrs: {}, listeners: {}, textContent: text == null ? '' : String(text), classes: new Set(), focused: 0, dataset: {} };
  e.classList = { add: (...n) => n.forEach(x => e.classes.add(x)), contains: n => e.classes.has(n), remove: (...n) => n.forEach(x => e.classes.delete(x)) };
  e.className = '';
  Object.entries(props || {}).forEach(([k, v]) => { if (k === 'className') String(v).split(/\s+/).filter(Boolean).forEach(c => e.classes.add(c)); else e[k] = v; });
  e.append = (...nodes) => { nodes.forEach(n => e.children.push(n)); };
  e.replaceChildren = (...nodes) => { e.children = [...nodes]; };
  e.setAttribute = (k, v) => { e.attrs[k] = String(v); };
  e.getAttribute = k => (k in e.attrs ? e.attrs[k] : null);
  e.focus = () => { e.focused += 1; };
  return e;
}
const walk = e => [e].concat(...e.children.map(walk));
const textOf = e => e.textContent + e.children.map(textOf).join('');
const hasClass = (e, cls) => e.classes.has(cls);
const findAll = (e, cls) => walk(e).filter(n => hasClass(n, cls));
const tabsOf = root0 => walk(root0).filter(n => n.attrs.role === 'tab');
const key = name => ({ key: name, prevented: false, preventDefault() { this.prevented = true; } });
const plain = v => JSON.parse(JSON.stringify(v));
const tick = () => new Promise(resolve => setImmediate(resolve));

// ---- '과제' hub harness ------------------------------------------------------------
function hubHarness({ withGeneral = true, preset = null } = {}) {
  const calls = [], errors = [];
  const context = {
    console, Promise, Set, Object, String,
    el: makeEl, showError: e => errors.push(e), calls,
    navigateTo: async href => { calls.push('go:' + href); },
    assignPreset: preset
  };
  vm.createContext(context);
  const start = essay.indexOf('// MENU-M4: reusable tab row');
  const end = essay.indexOf('async function assignmentView(parent) {');
  assert.ok(start > 0 && end > start);
  vm.runInContext([
    sliceFunction('add'), sliceFunction('button'),
    essay.slice(start, end),
    // Stand-ins for the screens and for render(): render() hands every draw a fresh content box.
    'let assignmentViewDraws = 0, generalDraws = 0, lastContent = null;',
    "var assignmentView = async function(parent){ assignmentViewDraws++; parent.append(el('p','ASSIGN-EVAL')); };",
    withGeneral ? "var generalTasksView = async function(parent){ generalDraws++; parent.append(el('p','GENERAL-TASKS')); };" : '',
    'var renderViews = [];',
    'async function render(view){ renderViews.push(view); lastContent = el("div"); const fn = {assignments: assignmentHubView, tasks: assignmentGeneralTabView}[view]; await fn(lastContent); }',
    'this.t = { openAssignmentTab, render, content: () => lastContent, draws: () => ({eval: assignmentViewDraws, general: generalDraws}), views: () => renderViews,',
    '  setPreset(v){ assignPreset = v; }, replaceAssignmentView(fn){ assignmentView = fn; }, teacherTabs };'
  ].join('\n'), context);
  return { ctx: context, t: context.t, calls, errors };
}
const selectedTab = content => tabsOf(content).find(t => t.attrs['aria-selected'] === 'true');

// ---- 1. menu ---------------------------------------------------------------------
function menuHarness({ announcements = true } = {}) {
  const context = {
    console, Promise, Set, Object, String, window: { THINK_GROW_CLOUD: true, THINK_GROW_CLOUD_GAME_LINKS: true },
    classroomDiagnosisView() {}, coursesView() {}
  };
  if (announcements) context.announcementsView = () => {};
  vm.createContext(context);
  vm.runInContext([
    'function isCloudMode(){ return window.THINK_GROW_CLOUD === true; }',
    sliceFunction('teacherNavGroups'),
    'this.groups = teacherNavGroups;'
  ].join('\n'), context);
  return context;
}

test('menu: 과제·평가 holds 과제 and 알림장; the old items and the paper card link are gone', () => {
  const learn = menuHarness().groups().find(g => g.id === 'learn');
  assert.equal(learn.label, '과제·평가');
  assert.deepEqual(plain(learn.items.map(i => i.label)), ['과제', '알림장']);
  assert.deepEqual(plain(learn.items.map(i => i.view)), ['assignments', 'notices']);
  assert.ok(learn.items.every(i => i.description.length <= 30), 'descriptions stay short');
  const all = menuHarness().groups().flatMap(g => g.items || []);
  assert.ok(!all.some(i => i.view === 'tasks'), 'no tasks item');
  assert.ok(!all.some(i => /paper-card-scan/.test(i.href || '')), 'no paper card link in the menu');
  assert.ok(!all.some(i => /알림장·일반 과제|과제 내기·채점|종이 카드 스캔/.test(i.label)));
});

test('menu: without the announcement module there is no 알림장 item', () => {
  const learn = menuHarness({ announcements: false }).groups().find(g => g.id === 'learn');
  assert.deepEqual(plain(learn.items.map(i => i.label)), ['과제']);
});

test('menu: layout order is assignments, notices, adaptive diagnostics, AI tutoring; lock table keys unchanged', () => {
  assert.match(essay, /learn:\['assignments','notices','u:adaptive-diagnostics','u:ai-tutoring'\],/);
  assert.match(essay, /const TEACHER_NAV_NEEDS = \{\n  problems:\['curriculumOrLater'\],\n  'u:inquiry':\['problems'\],\n  courses:\['problems'\],\n  assignments:\['problems'\],/);
  assert.match(essay, /graded:\{reason:'채점을 1건 이상 확정하면 열려요', open:'assignments'\}/);
  assert.match(essay, /assignments:\['과제·평가','과제'\],\n  tasks:\['과제·평가','과제'\],\n  notices:\['과제·평가','알림장'\],/);
  assert.match(essay, /assignments:assignmentHubView/);
  assert.match(essay, /tasks:assignmentGeneralTabView,notices:typeof announcementsView==='function'\?announcementsView:recordsView/);
  assert.match(essay, /\['classes','problems','assignments','tasks','records','setup','coteachers'\]\.includes\(view\)/);
});

// ---- 2-5. hub screen -------------------------------------------------------------
test('hub: render(assignments) shows two tabs with 평가 과제 selected and the assignment screen inside', async () => {
  const h = hubHarness();
  await h.t.render('assignments');
  const content = h.t.content();
  const tabs = tabsOf(content);
  // Without questTeacherView (cloud-interactive-materials-ui.js not loaded) there are two tabs; tests/test_menu_m11.js covers three.
  assert.deepEqual(tabs.map(t => t.textContent), ['평가 과제', '일반 과제']);
  assert.deepEqual(tabs.map(t => t.attrs['aria-selected']), ['true', 'false']);
  assert.deepEqual(tabs.map(t => t.tabIndex), [0, -1]);
  const list = walk(content).find(n => n.attrs.role === 'tablist');
  assert.equal(list.attrs['aria-label'], '과제 종류');
  const panel = walk(content).find(n => n.attrs.role === 'tabpanel');
  assert.ok(panel);
  assert.equal(tabs[0].attrs['aria-controls'], panel.id);
  assert.equal(panel.attrs['aria-labelledby'], tabs[0].id);
  assert.ok(textOf(panel).includes('ASSIGN-EVAL'));
  assert.ok(!textOf(panel).includes('GENERAL-TASKS'));
  assert.deepEqual(plain(h.t.draws()), { eval: 1, general: 0 });
  assert.deepEqual(plain(h.errors), []);
});

test('hub: assignmentView is called by name, so a rewrapped global is the one that runs', async () => {
  const h = hubHarness();
  let fakeCalls = 0;
  h.t.replaceAssignmentView(async parent => { fakeCalls += 1; parent.append(makeEl('p', 'WRAPPED-SECTION')); });
  await h.t.render('assignments');
  assert.equal(fakeCalls, 1);
  assert.ok(textOf(h.t.content()).includes('WRAPPED-SECTION'));
  assert.ok(/await assignmentView\(tabs\.panel\)/.test(essay), 'source calls assignmentView by name');
});

test('hub: openAssignmentTab(general) and render(tasks) open the 일반 과제 tab once, then it resets', async () => {
  for (const open of [h => h.t.openAssignmentTab('general'), h => h.t.render('tasks')]) {
    const h = hubHarness();
    await open(h);
    const content = h.t.content();
    assert.equal(selectedTab(content).textContent, '일반 과제');
    const panel = walk(content).find(n => n.attrs.role === 'tabpanel');
    assert.ok(textOf(panel).includes('GENERAL-TASKS'));
    assert.ok(!textOf(panel).includes('ASSIGN-EVAL'));
    await h.t.render('assignments');
    assert.equal(selectedTab(h.t.content()).textContent, '평가 과제', 'the request was one-shot');
  }
});

test('hub: a problem-bank preset always lands on 평가 과제', async () => {
  const h = hubHarness({ preset: { problemId: 'p1' } });
  await h.t.openAssignmentTab('general');
  assert.equal(selectedTab(h.t.content()).textContent, '평가 과제');
  assert.deepEqual(plain(h.t.draws()), { eval: 1, general: 0 });
});

test('hub: without the general-task module only the assignment screen is drawn, with no tab row', async () => {
  const h = hubHarness({ withGeneral: false });
  await h.t.render('assignments');
  assert.equal(tabsOf(h.t.content()).length, 0);
  assert.ok(textOf(h.t.content()).includes('ASSIGN-EVAL'));
});

test('hub: choosing a tab goes through render(assignments) and gives the new selected tab focus', async () => {
  const h = hubHarness();
  await h.t.render('assignments');
  const before = h.t.content();
  await tabsOf(before)[1].onclick();
  assert.deepEqual(plain(h.t.views()), ['assignments', 'assignments']);
  const after = h.t.content();
  assert.notEqual(after, before, 'the whole content box was redrawn');
  const picked = selectedTab(after);
  assert.equal(picked.textContent, '일반 과제');
  assert.equal(picked.focused, 1);
  // keyboard from the second tab
  await picked.onkeydown(key('Home'));
  assert.equal(selectedTab(h.t.content()).textContent, '평가 과제');
  await selectedTab(h.t.content()).onkeydown(key('End'));
  assert.equal(selectedTab(h.t.content()).textContent, '일반 과제');
  await selectedTab(h.t.content()).onkeydown(key('ArrowRight'));
  assert.equal(selectedTab(h.t.content()).textContent, '평가 과제', 'wraps around');
  await selectedTab(h.t.content()).onkeydown(key('ArrowLeft'));
  assert.equal(selectedTab(h.t.content()).textContent, '일반 과제', 'wraps back');
  assert.deepEqual(plain(h.errors), []);
});

test('hub: clicking the already-selected tab does not redraw', async () => {
  const h = hubHarness();
  await h.t.render('assignments');
  await selectedTab(h.t.content()).onclick();
  assert.deepEqual(plain(h.t.views()), ['assignments']);
});

// ---- 7. paper card button ---------------------------------------------------------
test('hub: 종이 카드로 모으기 (시험 중) is only on the 평가 과제 tab and opens paper-card-scan.html', async () => {
  const h = hubHarness();
  await h.t.render('assignments');
  const buttons = walk(h.t.content()).filter(n => n.tag === 'button' && n.textContent === '종이 카드로 모으기 (시험 중)');
  assert.equal(buttons.length, 1);
  assert.equal(buttons[0].title, 'QR 종이 카드로 학생 응답 모으기');
  const row = findAll(h.t.content(), 'teacher-tabs-row')[0];
  assert.ok(walk(row).includes(buttons[0]) && !walk(findAll(row, 'teacher-tabs')[0]).includes(buttons[0]), 'beside the tab list, not inside it');
  await buttons[0].onclick();
  await tick();
  assert.deepEqual(plain(h.calls), ['go:paper-card-scan.html']);
  await h.t.openAssignmentTab('general');
  assert.ok(!walk(h.t.content()).some(n => n.textContent === '종이 카드로 모으기 (시험 중)'));
});

// ---- teacherTabs on its own ---------------------------------------------------------
test('teacherTabs: keys and clicks only call onSelect with the target id; the caller redraws', async () => {
  const h = hubHarness();
  const picked = [];
  const parent = makeEl('div');
  const aside = makeEl('button', '옆 버튼');
  const out = h.t.teacherTabs(parent, {
    label: '세 갈래',
    tabs: [{ id: 'a', label: 'A' }, { id: 'b', label: 'B' }, { id: 'c', label: 'C' }],
    selected: 'b', onSelect: id => { picked.push(id); }, aside
  });
  assert.ok(out.bar && out.panel && typeof out.focusSelected === 'function');
  const row = parent.children[0];
  assert.ok(hasClass(row, 'teacher-tabs-row'));
  assert.equal(parent.children[1], out.panel);
  assert.ok(hasClass(out.panel, 'teacher-tabpanel'));
  assert.equal(out.panel.attrs.role, 'tabpanel');
  assert.ok(hasClass(out.panel, 'workspace-content'), 'panel also gets the direct-child card rules');
  assert.deepEqual(row.children, [out.bar, aside]);
  assert.equal(out.bar.attrs.role, 'tablist');
  assert.equal(out.bar.attrs['aria-label'], '세 갈래');
  const tabs = tabsOf(row);
  assert.deepEqual(tabs.map(t => t.tabIndex), [-1, 0, -1]);
  assert.deepEqual(tabs.map(t => t.attrs['aria-selected']), ['false', 'true', 'false']);
  assert.ok(tabs.every(t => t.attrs['aria-controls'] === out.panel.id));
  assert.equal(new Set(tabs.map(t => t.id)).size, 3);
  const press = async (index, name) => { const ev = key(name); await tabs[index].onkeydown(ev); await tick(); return ev; };
  const ev = await press(1, 'ArrowRight');
  assert.equal(ev.prevented, true);
  await press(1, 'ArrowLeft');
  await press(1, 'Home');
  await press(1, 'End');
  await press(0, 'ArrowLeft');
  await press(2, 'ArrowRight');
  assert.equal((await press(1, 'x')).prevented, false, 'other keys are left alone');
  await tabs[0].onclick();
  await tick();
  assert.deepEqual(picked, ['c', 'a', 'a', 'c', 'c', 'a', 'a']);
  assert.equal(tabs[1].attrs['aria-selected'], 'true', 'selection state is not moved by teacherTabs itself');
  out.focusSelected();
  assert.equal(tabs[1].focused, 1);
  // ids stay unique across calls
  const second = h.t.teacherTabs(makeEl('div'), { label: 'x', tabs: [{ id: 'a', label: 'A' }], selected: 'a', onSelect() {} });
  assert.notEqual(second.panel.id, out.panel.id);
});

// ---- 8. the two halves -----------------------------------------------------------------
function halvesHarness({ classId = 'c1' } = {}) {
  const apiCalls = [], cards = [], fields = [], buttons = [], notices = [];
  const context = {
    console, Promise, Set, Object, String, Array,
    el: makeEl, classId, cleanups: 0, beforeNavigate: async () => {},
    cleanup: () => { context.cleanups += 1; },
    add: (parent, ...nodes) => { parent.append(...nodes); return parent; },
    card: (parent, title) => { const c = makeEl('section', null, { className: 'card' }); c.title0 = title; cards.push(title); parent.append(c); return c; },
    empty: (parent, message) => { parent.append(makeEl('p', message)); },
    field: (parent, label, name, value = '', type = 'text') => { const f = makeEl('input', null, { name, type, value, checked: false }); fields.push(name); parent.append(f); return f; },
    option: () => {},
    button: (label, action) => { const b = makeEl('button', label); b.onclick = action; buttons.push(b); return b; },
    notice: message => { notices.push(message); },
    api: async (action, data) => {
      apiCalls.push(action);
      if (action === 'students?class_id=c1') return [];
      if (action === 'general-tasks?class_id=c1') return [{ id: 't1', title: '과제 하나', status: 'published', target_type: 'all', stats: {} }];
      if (action === 'announcements?class_id=c1') return [{ id: 'a1', title: '알림 하나', status: 'published', version: 1, stats: {} }];
      return {};
    },
    localDate: v => v, stamp: v => String(v || ''), statusText: v => String(v),
    openAnnouncementReadsModal() {}, openTaskRecordsModal() {}
  };
  vm.createContext(context);
  vm.runInContext([sliceFunction('generalTasksView', extra), sliceFunction('announcementsView', extra),
    'this.t = { generalTasksView, announcementsView };'].join('\n'), context);
  return { ctx: context, t: context.t, apiCalls, cards, fields, buttons, notices };
}

test('halves: generalTasksView draws only the general task cards and reads the roster', async () => {
  const h = halvesHarness();
  await h.t.generalTasksView(makeEl('div'));
  assert.deepEqual(h.cards.slice(0, 3), ['일반 과제', '새 일반 과제 만들기', '일반 과제 목록 및 학생 확인 현황']);
  assert.ok(!h.cards.some(t => /알림장/.test(t)));
  assert.ok(h.fields.includes('taskTitle') && h.fields.includes('taskDesc'));
  assert.ok(!h.fields.some(n => /^ann/.test(n)));
  assert.ok(h.apiCalls.includes('students?class_id=c1'));
  assert.ok(!h.apiCalls.some(a => /announcement/.test(a)));
  assert.equal(h.ctx.cleanups, 1);
});

test('halves: announcementsView draws only the notice cards and never reads the roster', async () => {
  const h = halvesHarness();
  await h.t.announcementsView(makeEl('div'));
  assert.deepEqual(h.cards.slice(0, 3), ['알림장', '새 알림장 작성', '게시된 알림장 목록']);
  assert.ok(!h.cards.some(t => /일반 과제/.test(t)));
  assert.deepEqual(['annTitle', 'annContent', 'annRecheck'].filter(n => !h.fields.includes(n)), []);
  assert.ok(!h.fields.some(n => /^task/.test(n)) && !h.fields.includes('targetType'));
  assert.ok(!h.apiCalls.some(a => /^students/.test(a) || /general-task/.test(a)));
  assert.equal(h.ctx.cleanups, 1);
});

test('halves: saving a notice redraws the notice screen, not the task screen', async () => {
  const h = halvesHarness();
  await h.t.announcementsView(makeEl('div'));
  const publish = h.buttons.find(b => b.textContent === '알림장 게시');
  assert.ok(publish);
  const before = h.apiCalls.length;
  await publish.onclick();
  assert.equal(h.apiCalls[before], 'announcement-save');
  assert.deepEqual(h.notices, ['알림장을 게시했습니다.']);
  const after = h.apiCalls.slice(before + 1);
  assert.ok(after.includes('announcements?class_id=c1'));
  assert.ok(!after.some(a => /general-task|^students/.test(a)), 'no task-screen reads after saving a notice');
});

test('halves: saving a task redraws the task screen only', async () => {
  const h = halvesHarness();
  await h.t.generalTasksView(makeEl('div'));
  const before = h.apiCalls.length;
  await h.buttons.find(b => b.textContent === '과제 배포 확정').onclick();
  assert.equal(h.apiCalls[before], 'general-task-save');
  assert.deepEqual(h.notices, ['일반 과제를 배포했습니다.']);
  assert.ok(!h.apiCalls.slice(before + 1).some(a => /announcement/.test(a)));
});

test('halves: no class selected shows the same message with a half-specific title and no server calls', async () => {
  for (const [fn, title] of [['generalTasksView', '일반 과제'], ['announcementsView', '알림장']]) {
    const h = halvesHarness({ classId: '' });
    const parent = makeEl('div');
    await h.t[fn](parent);
    assert.deepEqual(h.cards, [title]);
    assert.ok(textOf(parent).includes('먼저 상단에서 학급을 선택해 주세요.'));
    assert.deepEqual(h.apiCalls, []);
  }
});

// ---- 9. calendar and dashboard entries ---------------------------------------------------
test('calendar and action list: notices open 알림장, general task items open the 일반 과제 tab', () => {
  assert.match(weeklyCalendar, /kind:'task-due'[\s\S]{0,400}open:role === 'teacher' \? \(\) => openAssignmentTab\('general'\)/);
  assert.match(weeklyCalendar, /kind:'announcement'[\s\S]{0,400}open:role === 'teacher' \? \(\) => render\('notices'\)/);
  assert.match(dashboard, /category==='general'\)\{[\s\S]{0,200}return openAssignmentTab\('general'\);/);
  assert.ok(!/render\('tasks'\)/.test(essay + dashboard + weeklyCalendar + problemScreen + aiAuthoringScreen + studentAnswerScreen + studentHomeScreen + studentCoursesScreen), 'no teacher path opens the old tasks screen by name');
});

// ---- 10. students untouched ---------------------------------------------------------------
test('students: student menu and the tasks tool are unchanged', () => {
  const student = sliceFunction('studentNavGroups');
  assert.match(student, /\{utility:'tasks', label:'내 할 일·알림장', description:'할 일과 알림 확인'\}/);
  assert.doesNotMatch(student, /announcementsView|assignmentHubView|notices/);
  assert.match(essay, /kind === 'tasks' && typeof studentTasksView === 'function'\) await studentTasksView\(content\)/);
  assert.match(studentHomeScreen, /openUtilityPanel\('tasks','내 기록·설정','내 할 일·알림장'\)/);
});

// ---- css ----------------------------------------------------------------------------------
test('css: tab styles use tokens only and stay at least 44px tall', () => {
  const start = css.indexOf('/* MENU-M4:');
  assert.ok(start > css.indexOf('/* Z6:'), 'sits below the Z6 marker, where raw colors are banned');
  const block = css.slice(start);
  assert.doesNotMatch(block, /#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(/);
  assert.match(block, /min-height: 44px/);
  assert.match(block, /var\(--tg-accent-soft\)/);
  assert.match(block, /var\(--tg-accent-text\)/);
  assert.match(block, /var\(--tg-text-muted\)/);
  assert.match(block, /var\(--tg-focus\)/);
  assert.match(block, /theme-high-contrast \.teacher-tabs/);
});

test('css: nothing styles .workspace-content on its own except min-width', () => {
  const rules = [...css.matchAll(/(^|\})\s*([^{}@]*\.workspace-content)\s*\{([^}]*)\}/g)];
  const alone = rules.filter(m => m[2].split(',').some(sel => /^\s*(body[^ ]*\s+)?(#workspace\s+)?\.workspace-content\s*$/.test(sel)));
  assert.ok(alone.length >= 1);
  alone.forEach(m => {
    const props = m[3].split(';').map(x => x.split(':')[0].trim()).filter(Boolean);
    assert.deepEqual(plain(props), ['min-width'], m[2]);
  });
});
