'use strict';
// MENU-M11 (part a): quests move into the teacher '과제' screen (tab '퀘스트'), the teacher sees the quests
// handed out to the class, and students open quests from lists instead of typing an ID.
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
const questUi = read('cloud/site/cloud-interactive-materials-ui.js');

function sliceFunction(name, source = essay) {
  const start = source.indexOf(`function ${name}(`);
  assert.ok(start >= 0, name);
  const from = source.lastIndexOf('\n', start) + 1;
  const asyncStart = source.startsWith('async ', from) ? from : start;
  return source.slice(asyncStart, source.indexOf('\n}\n', start) + 3);
}

function makeEl(tag, text, props) {
  const e = { tag, children: [], attrs: {}, listeners: {}, textContent: text == null ? '' : String(text), classes: new Set(), focused: 0, dataset: {}, hidden: false, value: '' };
  e.classList = { add: (...n) => n.forEach(x => e.classes.add(x)), contains: n => e.classes.has(n), remove: (...n) => n.forEach(x => e.classes.delete(x)) };
  e.className = '';
  Object.entries(props || {}).forEach(([k, v]) => { if (k === 'className') String(v).split(/\s+/).filter(Boolean).forEach(c => e.classes.add(c)); else e[k] = v; });
  e.append = (...nodes) => { nodes.forEach(n => e.children.push(n)); };
  e.replaceChildren = (...nodes) => { e.children = [...nodes]; };
  e.setAttribute = (k, v) => { e.attrs[k] = String(v); };
  e.getAttribute = k => (k in e.attrs ? e.attrs[k] : null);
  e.addEventListener = (type, fn) => { (e.listeners[type] = e.listeners[type] || []).push(fn); };
  e.remove = () => { e.removed = true; };
  e.focus = () => { e.focused += 1; };
  Object.defineProperty(e, 'firstChild', { get: () => e.children[0] });
  Object.defineProperty(e, 'lastChild', { get: () => e.children[e.children.length - 1] });
  return e;
}
const walk = e => [e].concat(...(e.children || []).map(n => (n && n.children ? walk(n) : [])));
const textOf = e => (e.textContent || '') + (e.children || []).map(n => (n && n.children ? textOf(n) : '')).join('');
const hasClass = (e, cls) => e.classes.has(cls);
const findAll = (e, cls) => walk(e).filter(n => hasClass(n, cls));
const tabsOf = root0 => walk(root0).filter(n => n.attrs.role === 'tab');
const selectedTab = content => tabsOf(content).find(t => t.attrs['aria-selected'] === 'true');
const buttonsOf = (e, label) => walk(e).filter(n => n.tag === 'button' && (label === undefined || n.textContent === label));
const plain = v => JSON.parse(JSON.stringify(v));
const tick = () => new Promise(resolve => setImmediate(resolve));

// ---- 1. hub with the real render() ---------------------------------------------------
function hubHarness({ withQuest = true, preset = null } = {}) {
  const calls = [], errors = [], draws = { eval: 0, general: 0, quest: 0 };
  let workspace = null;
  const context = {
    console, Promise, Set, Object, String, calls, errors,
    el: makeEl, showError: e => errors.push(e),
    navigateTo: async href => { calls.push('go:' + href); },
    assignPreset: preset,
    role: 'teacher',
    document: { body: { classList: { toggle() {} } } },
    leaveCurrentView: async () => {},
    setNavContextForView() {},
    setNavContext() {},
    renderPrimaryNav() {},
    loadTeacherReadiness() {},
    teacherReadinessAt: 0,
    buildWorkspaceToolbar: () => makeEl('div'),
    $: () => workspace,
    dashboard: async parent => { parent.append(makeEl('p', 'DASHBOARD')); },
    classView: async () => {}, problemView: async () => {}, weeklyCalendarView: async () => {}, recordsView: async () => {}
  };
  vm.createContext(context);
  const start = essay.indexOf('// MENU-M4: reusable tab row');
  const end = essay.indexOf('async function assignmentView(parent) {');
  assert.ok(start > 0 && end > start);
  vm.runInContext([
    "let currentView = 'dashboard', navContext = {group:'', label:''}, classManageRequest = null;",
    sliceFunction('add'), sliceFunction('button'),
    essay.slice(start, end),
    "var assignmentView = async function(parent){ parent.append(el('p','ASSIGN-EVAL')); };",
    "var generalTasksView = async function(parent){ parent.append(el('p','GENERAL-TASKS')); };",
    sliceFunction('render'),
    'this.t = { render, openAssignmentTab, view: () => currentView, setPreset(v){ assignPreset = v; } };'
  ].join('\n'), context);
  if (withQuest) {
    context.questTeacherView = async parent => { draws.quest += 1; context.questParent = parent; parent.append(makeEl('p', 'QUEST-VIEW')); };
  }
  // render() builds the work area under the element that $('workspace') returns.
  const draw = async view => {
    workspace = makeEl('div');
    await context.t.render(view);
    const layout = workspace.children.find(n => hasClass(n, 'layout'));
    return layout.children[0];
  };
  return { ctx: context, t: context.t, draw, errors, draws };
}

test('hub: with questTeacherView the screen has three tabs and 퀘스트 draws that screen inside the panel', async () => {
  const h = hubHarness();
  await h.draw('assignments');
  const content = await h.draw('assignments');
  assert.deepEqual(tabsOf(content).map(t => t.textContent), ['평가 과제', '일반 과제', '퀘스트']);
  assert.equal(selectedTab(content).textContent, '평가 과제');
  await h.t.openAssignmentTab('quest');
  const next = h.ctx.questParent;
  assert.ok(next, 'the quest screen was drawn');
  assert.equal(h.draws.quest, 1);
  const panel = walk(next).length && next;
  assert.equal(panel.attrs.role, 'tabpanel');
  assert.ok(textOf(panel).includes('QUEST-VIEW'));
  assert.ok(!textOf(panel).includes('ASSIGN-EVAL'));
  assert.deepEqual(plain(h.errors), []);
});

test('hub: without questTeacherView there are two tabs, and a quest request falls back to 평가 과제', async () => {
  const h = hubHarness({ withQuest: false });
  const content = await h.draw('assignments');
  assert.deepEqual(tabsOf(content).map(t => t.textContent), ['평가 과제', '일반 과제']);
  h.ctx.assignmentTabRequest = 'quest';
  const again = await h.draw('assignments');
  assert.equal(selectedTab(again).textContent, '평가 과제');
});

test('hub: choosing the 퀘스트 tab redraws through render(assignments) and the tab stays selected', async () => {
  const h = hubHarness();
  const content = await h.draw('assignments');
  const quest = tabsOf(content)[2];
  await quest.onclick();
  assert.equal(h.draws.quest, 1);
  assert.equal(h.ctx.questParent.attrs.role, 'tabpanel');
});

test('hub: redrawing the same screen keeps the tab that was shown', async () => {
  const h = hubHarness();
  const first = await h.draw('assignments');
  assert.equal(selectedTab(first).textContent, '평가 과제');
  await tabsOf(first)[1].onclick();
  assert.equal(h.t.view(), 'assignments');
  // class change and similar: render() with no argument draws the current screen again
  const again = await h.draw(undefined);
  assert.equal(selectedTab(again).textContent, '일반 과제');
  const named = await h.draw('assignments');
  assert.equal(selectedTab(named).textContent, '일반 과제', 'render(assignments) while already there is also a redraw');
  // quest tab is kept too
  await tabsOf(named)[2].onclick();
  assert.equal(selectedTab(await h.draw(undefined)).textContent, '퀘스트');
  assert.equal(h.draws.quest, 2);
});

test('hub: coming from another screen starts on 평가 과제 again', async () => {
  const h = hubHarness();
  const first = await h.draw('assignments');
  await tabsOf(first)[1].onclick();
  await h.draw('dashboard');
  assert.equal(h.t.view(), 'dashboard');
  assert.equal(selectedTab(await h.draw('assignments')).textContent, '평가 과제');
});

test('hub: a problem-bank preset lands on 평가 과제 even when redrawing a quest tab; a request wins over the kept tab', async () => {
  const h = hubHarness();
  const first = await h.draw('assignments');
  await tabsOf(first)[2].onclick();
  h.t.setPreset({ problemId: 'p1' });
  assert.equal(selectedTab(await h.draw(undefined)).textContent, '평가 과제');
  h.t.setPreset(null);
  await tabsOf(await h.draw('assignments'))[1].onclick();
  await h.t.openAssignmentTab('eval');
  const after = await h.draw(undefined);
  assert.equal(selectedTab(after).textContent, '평가 과제', 'the next redraw keeps what the request chose');
});

test('hub source: render() notes the same-screen redraw before currentView changes, after the M5 line, anchor line untouched', () => {
  assert.ok(essay.includes('async function render(view=currentView) {\n'), 'firebase_prepare anchor');
  const m5 = essay.indexOf("requestCourseTab('templates');view='courses';}");
  const mark = essay.indexOf("assignmentRedraw = view==='assignments' && currentView==='assignments';");
  const change = essay.indexOf('await leaveCurrentView(); currentView=view;');
  assert.ok(m5 > 0 && mark > m5 && change > mark);
  assert.match(essay, /평가·일반 과제와 퀘스트 내고 확인·채점/);
});

// ---- 2. menu ---------------------------------------------------------------------------
test('menu: the teacher layout and rename tables no longer name the quest maker', () => {
  assert.match(essay, /prepare:\['curriculum','problems','u:inquiry','courses','templates','#marketplace-link','u:external-links'\],/);
  assert.doesNotMatch(essay + dashboard + weeklyCalendar + problemScreen + aiAuthoringScreen + studentAnswerScreen + studentHomeScreen + studentCoursesScreen, /u:interactive-materials/);
  assert.match(essay, /const TEACHER_NAV_RENAME = \{\n  'u:attendance':'출결 참고'\n\};/);
});

// ---- 3. quest UI harness -----------------------------------------------------------------
function uiHarness({ role = 'teacher', classId = 'c1', classes = [{ id: 'c1', name: '4학년 1반' }, { id: 'c2', name: '4학년 2반' }], routes = {} } = {}) {
  const calls = [], notices = [], errors = [], confirms = [], shells = [], bodyNodes = [];
  const baseOpenCalls = [];
  const state = { confirmAnswer: true };
  const groupsTeacher = () => [{ id: 'learn', label: '과제·평가', items: [{ view: 'assignments', label: '과제' }] }];
  const groupsStudent = () => [{ id: 'student-records', label: '내 기록·설정', items: [{ utility: 'privacy', label: '개인정보' }] }];
  const context = {
    console, Promise, Set, Object, String, Array, Number, Date, Math, JSON,
    role, classId, classes, calls, notices, errors, confirms, shells,
    SUBJECT_OPTIONS: ['과학', '수학'],
    cleanup: () => {},
    el: makeEl,
    button: (label, fn, primary) => { const b = makeEl('button', label); b.onclick = fn; b.primary = !!primary; return b; },
    section: (parent, title, description) => { const s = makeEl('section'); s.title = title; s.description = description; parent.append(s); return s; },
    labelled: (text, control) => { const l = makeEl('label', text); l.append(control); return l; },
    notice: message => { notices.push(message); },
    showError: e => { errors.push(e); },
    appConfirm: async message => { confirms.push(message); return state.confirmAnswer; },
    appAlert: async () => {},
    leaveCurrentView: async () => {},
    renderPrimaryNav() {},
    mountUtilityShell: (group, label, options) => { const content = makeEl('div'); shells.push({ group, label, options, content }); return content; },
    watchClassChange: () => () => {},
    teacherNavGroups: groupsTeacher,
    studentNavGroups: groupsStudent,
    openUtilityPanel: async (kind, group, label) => { baseOpenCalls.push([kind, group, label]); },
    document: { createElement: t => makeEl(t), head: { append() {} }, body: { append: n => bodyNodes.push(n) } },
    api: async (route, data) => {
      calls.push({ route, data });
      const key = Object.keys(routes).find(k => route === k || route.startsWith(k + '?'));
      if (!key) return [];
      const value = routes[key];
      return typeof value === 'function' ? value(route, data) : value;
    }
  };
  vm.createContext(context);
  vm.runInContext(questUi, context);
  return { ctx: context, calls, notices, errors, confirms, shells, bodyNodes, baseOpenCalls, state, groupsTeacher };
}
const routesOf = (h, name) => h.calls.filter(c => c.route === name || c.route.startsWith(name + '?'));

const RUNS = [
  { class_id: 'c1', material_id: 'm1', title: '증발 퀘스트', nodes_count: 5, status: 'active', assigned_at: '2026-11-24T01:00:00Z', started: 12, completed: 7 },
  { class_id: 'c1', material_id: 'm2', title: '지난 퀘스트', nodes_count: 3, status: 'closed', assigned_at: '2026-11-20T01:00:00Z', started: 2, completed: 0 }
];
const TEACHER_ROUTES = { 'interactive-material-runs': RUNS, 'interactive-materials': [], 'interactive-materials-shared': [] };

test('quest ui: teacher menu is untouched, student menu keeps its item, questTeacherView is exported', () => {
  const h = uiHarness({ role: 'teacher' });
  assert.equal(h.ctx.teacherNavGroups, h.ctx.teacherNavGroups);
  assert.deepEqual(plain(h.ctx.teacherNavGroups()), plain(h.groupsTeacher()), 'no quest maker item is added for teachers');
  const student = h.ctx.studentNavGroups().find(g => g.id === 'student-records');
  const item = student.items.find(i => i.utility === 'interactive-materials');
  assert.ok(item && item.label === '인터랙티브 퀘스트 탐구');
  assert.equal(typeof h.ctx.questTeacherView, 'function');
  assert.equal(typeof h.ctx.openStudentQuest, 'function');
});

test('quest ui: the file keeps the rules other tests rely on', () => {
  assert.doesNotMatch(questUi, /#[0-9a-fA-F]{3,8}\b|rgba?\(/);
  assert.doesNotMatch(questUi, /function section\(|function labelled\(/);
  for (const needle of ['mountUtilityShell(', 'watchClassChange(', 'leaveCurrentView()']) assert.ok(questUi.includes(needle), needle);
  assert.doesNotMatch(questUi, /(^|[^.\w])(confirm|alert|prompt)\(/m);
  const long = (questUi.match(/[가-힣][^'"`\n]*/g) || []).filter(s => s.length > 120);
  assert.deepEqual(long, []);
  assert.doesNotMatch(questUi, /teacherNavGroups\s*=/);
});

// ---- 4. teacher tab ---------------------------------------------------------------------
test('teacher tab: sections are in the planned order, the intro sentence, and the legacy panel still opens it', async () => {
  const h = uiHarness({ routes: TEACHER_ROUTES });
  const root0 = makeEl('div');
  root0.append(makeEl('p', 'OLD'));
  await h.ctx.questTeacherView(root0);
  assert.ok(!textOf(root0).includes('OLD'), 'starts by clearing the root');
  assert.deepEqual(root0.children.filter(n => n.tag === 'section').map(s => s.title), ['이 학급에 낸 퀘스트', '내 퀘스트', '교사 자료실 (무료 사본 복제)']);
  assert.equal(root0.children[0].textContent, '퀘스트는 카드와 선택지를 따라가며 푸는 활동입니다. 만든 뒤 학급에 내면 학생의 과제 목록에 나타납니다.');
  assert.ok(buttonsOf(root0, '새 퀘스트 만들기').length === 1);
  assert.ok(!textOf(root0).includes('인터랙티브'));
  // the old way in still draws the same screen
  await h.ctx.openUtilityPanel('interactive-materials', '과제·평가', '퀘스트');
  assert.equal(h.shells.length, 1);
  assert.ok(h.shells[0].content.children.some(n => n.title === '이 학급에 낸 퀘스트'));
  assert.deepEqual(plain(h.errors), []);
});

test('teacher tab: handed-out quests show date, card count, counts and the closed mark', async () => {
  const h = uiHarness({ routes: TEACHER_ROUTES });
  const root0 = makeEl('div');
  await h.ctx.questTeacherView(root0);
  assert.equal(routesOf(h, 'interactive-material-runs')[0].route, 'interactive-material-runs?class_id=c1');
  const runs = root0.children[1].children.find(n => hasClass(n, 'quest-list'));
  const text = textOf(runs);
  assert.ok(text.includes('증발 퀘스트'));
  assert.ok(text.includes('낸 날 2026. 11. 24. · 카드 5장'), text);
  assert.ok(text.includes('시작 12명 · 완료 7명'));
  assert.ok(text.includes('낸 날 2026. 11. 20. · 카드 3장'));
  assert.equal(findAll(runs, 'quest-closed-badge').length, 1);
  assert.equal(findAll(runs, 'quest-closed-badge')[0].textContent, '닫음');
  assert.deepEqual(buttonsOf(runs).map(b => b.textContent), ['학생 진행 보기', '배정 취소', '학생 진행 보기', '다시 내기']);
});

test('teacher tab: no class gives only the hint; an empty or failing list says so without breaking the rest', async () => {
  const none = uiHarness({ classId: '', routes: TEACHER_ROUTES });
  const r1 = makeEl('div');
  await none.ctx.questTeacherView(r1);
  assert.ok(textOf(r1).includes('위쪽에서 학급을 골라 주세요.'));
  assert.equal(routesOf(none, 'interactive-material-runs').length, 0);

  const empty = uiHarness({ routes: { ...TEACHER_ROUTES, 'interactive-material-runs': [] } });
  const r2 = makeEl('div');
  await empty.ctx.questTeacherView(r2);
  assert.ok(textOf(r2).includes('아직 이 학급에 낸 퀘스트가 없습니다.'));

  const failing = uiHarness({ routes: { ...TEACHER_ROUTES, 'interactive-material-runs': () => { throw new Error('목록 읽기 실패'); }, 'interactive-materials': [{ id: 'm9', title: '내 자료', subject: '과학', nodes_count: 2, is_shared: false, revision: 0 }] } });
  const r3 = makeEl('div');
  await failing.ctx.questTeacherView(r3);
  assert.equal(findAll(r3, 'quest-error').length, 1);
  assert.ok(textOf(r3).includes('목록 읽기 실패'));
  assert.ok(textOf(r3).includes('내 자료'), 'my list still drawn');
  assert.deepEqual(plain(failing.errors), []);
});

test('teacher tab: 학생 진행 보기 reads the progress and draws a table; no student yet gives a sentence', async () => {
  const students = [
    { student_id: 's1', student_name: '박학생', status: 'completed', attempts_count: 3, completed_at: '2026-11-24T02:00:00Z' },
    { student_id: 's2', student_name: '최학생', status: 'in_progress', attempts_count: 1, completed_at: null }
  ];
  const h = uiHarness({ routes: { ...TEACHER_ROUTES, 'interactive-material-play': { students } } });
  const root0 = makeEl('div');
  await h.ctx.questTeacherView(root0);
  const first = findAll(root0, 'quest-progress')[0];
  assert.equal(first.hidden, true);
  await buttonsOf(root0, '학생 진행 보기')[0].onclick();
  assert.equal(routesOf(h, 'interactive-material-play')[0].route, 'interactive-material-play?class_id=c1&material_id=m1');
  assert.equal(first.hidden, false);
  const rows = walk(first).filter(n => n.tag === 'tr');
  assert.equal(rows.length, 3);
  assert.deepEqual(rows[0].children.map(c => c.textContent), ['이름', '상태', '시도 횟수', '마친 때']);
  assert.deepEqual(rows[1].children.slice(0, 3).map(c => c.textContent), ['박학생', '다 했어요', '3']);
  assert.deepEqual(rows[2].children.map(c => c.textContent).slice(0, 3), ['최학생', '하는 중', '1']);
  assert.equal(rows[2].children[3].textContent, '—');
  await buttonsOf(root0, '학생 진행 보기')[0].onclick();
  assert.equal(first.hidden, true, 'pressing again folds it');

  const none = uiHarness({ routes: { ...TEACHER_ROUTES, 'interactive-material-play': { students: [] } } });
  const r2 = makeEl('div');
  await none.ctx.questTeacherView(r2);
  await buttonsOf(r2, '학생 진행 보기')[0].onclick();
  assert.ok(textOf(findAll(r2, 'quest-progress')[0]).includes('아직 시작한 학생이 없습니다.'));
});

test('teacher tab: 배정 취소 asks first, then unassigns and re-reads; 다시 내기 assigns again', async () => {
  const h = uiHarness({ routes: { ...TEACHER_ROUTES, 'interactive-material-unassign': { status: 'closed' }, 'interactive-material-assign': { status: 'assigned' } } });
  const root0 = makeEl('div');
  await h.ctx.questTeacherView(root0);
  const readsBefore = routesOf(h, 'interactive-material-runs').length;
  h.state.confirmAnswer = false;
  await buttonsOf(root0, '배정 취소')[0].onclick();
  assert.equal(h.confirms.length, 1);
  assert.equal(routesOf(h, 'interactive-material-unassign').length, 0, 'declined: nothing sent');
  h.state.confirmAnswer = true;
  await buttonsOf(root0, '배정 취소')[0].onclick();
  const sent = routesOf(h, 'interactive-material-unassign');
  assert.equal(sent.length, 1);
  assert.deepEqual(plain(sent[0].data), { class_id: 'c1', material_id: 'm1' });
  assert.equal(routesOf(h, 'interactive-material-runs').length, readsBefore + 1, 'the section was read again');
  await buttonsOf(root0, '다시 내기')[0].onclick();
  const again = routesOf(h, 'interactive-material-assign');
  assert.equal(again.length, 1);
  assert.deepEqual(plain(again[0].data), { class_id: 'c1', material_id: 'm2' });
  assert.equal(routesOf(h, 'interactive-material-runs').length, readsBefore + 2);
});

test('teacher tab: the 학급에 내기 window starts on the current class, warns about a repeat and re-reads after assigning', async () => {
  const mine = [{ id: 'm1', title: '증발 퀘스트', subject: '과학', nodes_count: 5, is_shared: false, revision: 0 },
    { id: 'm7', title: '새 퀘스트', subject: '수학', nodes_count: 2, is_shared: false, revision: 0 }];
  const h = uiHarness({ routes: { ...TEACHER_ROUTES, 'interactive-materials': mine, 'interactive-material-assign': { status: 'assigned' } } });
  const root0 = makeEl('div');
  await h.ctx.questTeacherView(root0);
  const open = buttonsOf(root0, '학급에 내기');
  assert.equal(open.length, 2);
  assert.equal(buttonsOf(root0, '학급 배정').length, 0);
  await open[0].onclick();
  await tick();
  const modal = h.bodyNodes.at(-1);
  const select = walk(modal).find(n => n.tag === 'select');
  assert.equal(select.value, 'c1');
  assert.ok(textOf(modal).includes('이미 낸 퀘스트입니다. 다시 내면 지금 내용으로 바뀝니다. 학생 진행 기록은 남습니다.'));
  const reads = routesOf(h, 'interactive-material-runs').length;
  await buttonsOf(modal, '학급에 내기')[0].onclick();
  assert.deepEqual(plain(routesOf(h, 'interactive-material-assign')[0].data), { class_id: 'c1', material_id: 'm1' });
  assert.equal(routesOf(h, 'interactive-material-runs').length, reads + 1);
  assert.ok(modal.removed);
  // a quest not yet handed out shows no warning
  await open[1].onclick();
  await tick();
  assert.ok(!textOf(h.bodyNodes.at(-1)).includes('이미 낸 퀘스트입니다'));
});

// ---- 5. student screen ------------------------------------------------------------------
const STUDENT_RUNS = [
  { class_id: 'c1', material_id: 'a', title: '새 퀘스트', description: '처음 해 보기', status: 'not_started' },
  { class_id: 'c1', material_id: 'b', title: '하던 퀘스트', description: '', status: 'in_progress' },
  { class_id: 'c2', material_id: 'c', title: '끝낸 퀘스트', description: '', status: 'completed' }
];
const PLAY = { current_node: { id: 'n1', title: '첫 카드', body: '본문', is_terminal: false, choices: [{ id: 'c1', text: '선택 하나' }] }, visited_count: 1, attempts_count: 0 };

test('student screen: no ID box or class picker; the list shows status text and buttons', async () => {
  const h = uiHarness({ role: 'student', classId: '', classes: [], routes: { 'interactive-material-runs': STUDENT_RUNS, 'interactive-material-play': PLAY } });
  await h.ctx.openUtilityPanel('interactive-materials', '내 기록·설정', '인터랙티브 퀘스트 탐구');
  const content = h.shells[0].content;
  assert.equal(walk(content).filter(n => n.tag === 'input' || n.tag === 'select').length, 0);
  assert.ok(!textOf(content).includes('퀘스트 코드'));
  assert.equal(routesOf(h, 'interactive-material-runs')[0].route, 'interactive-material-runs', 'no class value is sent; the server decides');
  const cards = findAll(content, 'quest-student-card');
  assert.equal(cards.length, 3);
  assert.deepEqual(cards.map(c => buttonsOf(c)[0].textContent), ['퀘스트 열기', '이어서 하기', '다시 보기']);
  assert.ok(textOf(cards[0]).includes('아직 하지 않았어요') && textOf(cards[0]).includes('처음 해 보기'));
  assert.ok(textOf(cards[1]).includes('하는 중이에요'));
  assert.ok(textOf(cards[2]).includes('다 했어요'));
  // opening uses the class and material that came with the list
  await buttonsOf(cards[2])[0].onclick();
  assert.equal(routesOf(h, 'interactive-material-play')[0].route, 'interactive-material-play?class_id=c2&material_id=c');
  assert.ok(textOf(content).includes('첫 카드'));
  assert.equal(buttonsOf(content, '퀘스트 목록으로').length, 1);
  // back to the list
  await buttonsOf(content, '퀘스트 목록으로')[0].onclick();
  assert.equal(findAll(content, 'quest-student-card').length, 3);
  assert.equal(routesOf(h, 'interactive-material-runs').length, 2);
});

test('student screen: no quests, or a failing read, gives a sentence', async () => {
  const empty = uiHarness({ role: 'student', classes: [], routes: { 'interactive-material-runs': [] } });
  await empty.ctx.openUtilityPanel('interactive-materials', '내 기록·설정', '인터랙티브 퀘스트 탐구');
  assert.ok(textOf(empty.shells[0].content).includes('선생님이 낸 퀘스트가 없습니다.'));
  const failing = uiHarness({ role: 'student', classes: [], routes: { 'interactive-material-runs': () => { throw new Error('읽기 실패'); } } });
  await failing.ctx.openUtilityPanel('interactive-materials', '내 기록·설정', '인터랙티브 퀘스트 탐구');
  assert.ok(textOf(failing.shells[0].content).includes('읽기 실패'));
});

test('student screen: openStudentQuest opens that quest at once, without the list, and the back button shows the list', async () => {
  const h = uiHarness({ role: 'student', classes: [], routes: { 'interactive-material-runs': STUDENT_RUNS, 'interactive-material-play': PLAY } });
  await h.ctx.openStudentQuest('c1', 'a');
  assert.equal(h.shells.length, 1);
  assert.equal(h.shells[0].group, '내 기록·설정');
  assert.equal(h.shells[0].label, '인터랙티브 퀘스트 탐구');
  assert.equal(routesOf(h, 'interactive-material-runs').length, 0);
  assert.equal(routesOf(h, 'interactive-material-play')[0].route, 'interactive-material-play?class_id=c1&material_id=a');
  const content = h.shells[0].content;
  assert.ok(textOf(content).includes('첫 카드'));
  await buttonsOf(content, '퀘스트 목록으로')[0].onclick();
  assert.equal(findAll(content, 'quest-student-card').length, 3);
  // the request is one-shot
  await h.ctx.openUtilityPanel('interactive-materials', '내 기록·설정', '인터랙티브 퀘스트 탐구');
  assert.equal(routesOf(h, 'interactive-material-play').length, 1);
});

// ---- 6. student home with the real essay.js ----------------------------------------------
class Element {
  constructor(tag) { this.tagName = tag.toUpperCase(); this.children = []; this.value = ''; this.textContent = ''; this.disabled = false; this.dataset = {}; this.style = {}; this.hidden = false; this.className = ''; }
  append(...nodes) { nodes.forEach(n => { if (n && typeof n === 'object') n.parentElement = this; this.children.push(n); }); }
  replaceChildren(...nodes) { this.children = []; this.append(...nodes); }
  setAttribute(k, v) { this[k] = v; }
  getAttribute(k) { return this[k]; }
  focus() {}
}
const all = rootNode => [rootNode, ...rootNode.children.filter(n => n instanceof Element).flatMap(all)];
const response = (status, payload) => ({ ok: status >= 200 && status < 300, status, json: async () => payload });
const flush = () => new Promise(resolve => setImmediate(resolve));

function homeHarness({ cloud = true, withOpen = true, quests = [], questError = false, tasks = [] } = {}) {
  const elements = {};
  ['workspace', 'notice', 'auth', 'identity', 'logout', 'login-form', 'register-form', 'recovery-form'].forEach(id => {
    elements[id] = new Element('div');
    elements[id].append(new Element('button'));
  });
  const requests = [], opened = [];
  const context = vm.createContext({
    console,
    document: {
      body: { dataset: { role: 'student' }, classList: { add() {}, remove() {}, toggle() {} }, append() {} },
      getElementById: id => elements[id] || null,
      createElement: tag => new Element(tag),
      createTextNode: text => { const e = new Element('span'); e.textContent = text; return e; }
    },
    window: { addEventListener() {}, removeEventListener() {}, location: { assign() {}, reload() {} } },
    location: { search: '', reload() {}, assign() {} },
    confirm: () => true, appConfirm: async () => true, appAlert() {},
    appPrompt: async (_m, o) => o?.value ?? '',
    crypto: { randomUUID: require('node:crypto').randomUUID },
    setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, clearInterval() {},
    FormData: class { constructor() {} },
    fetch: async url => {
      requests.push(url);
      if (url.includes('/api/essay/session')) return response(401, { error: 'login' });
      if (url.includes('/api/essay/interactive-material-runs')) return questError ? response(503, { error: '실패' }) : response(200, quests);
      if (url.includes('/api/essay/general-tasks')) return response(200, tasks);
      if (url.includes('/api/games/participation')) return response(200, { games: [] });
      if (url.includes('/api/inquiry/student-activities')) return response(200, { activities: [] });
      return response(404, { error: 'not found' });
    }
  });
  vm.runInContext(fs.readFileSync(path.join(root, '학생용_프로그램/essay.js'), 'utf8'), context);
  // Then essay-student-home.js (studentHome()), as in the bundle (plan 5-3).
  vm.runInContext(studentHomeScreen, context);
  if (cloud) context.window.THINK_GROW_CLOUD = true;
  if (withOpen) context.openStudentQuest = (cid, mid) => { opened.push([cid, mid]); };
  return { context, elements, requests, opened };
}
async function openHome(options) {
  const h = homeHarness(options);
  await flush();
  vm.runInContext("user={id:'s1'};assignments=[];", h.context);
  vm.runInContext("studentHome($('workspace'))", h.context);
  await flush();
  await flush();
  return h;
}
const cardsOf = h => all(h.elements.workspace).filter(n => n.className === 'student-activity-card');
const questCards = h => cardsOf(h).filter(n => n.dataset.activityKind === 'quest');
const byClass = (h, cls) => all(h.elements.workspace).filter(n => n.className === cls);
const QUESTS = [
  { class_id: 'c1', material_id: 'a', title: '새 퀘스트', status: 'not_started' },
  { class_id: 'c1', material_id: 'b', title: '하던 퀘스트', status: 'in_progress' },
  { class_id: 'c1', material_id: 'c', title: '끝낸 퀘스트', status: 'completed' }
];

test('student home: online, quests join 해야 할 과제 with their status, button and emphasis', async () => {
  const h = await openHome({ quests: QUESTS });
  assert.equal(questCards(h).length, 3);
  const group = byClass(h, 'student-activity-group').find(g => g.dataset.group === 'tasks');
  assert.equal(all(group).filter(n => n.dataset.activityKind === 'quest').length, 3, 'inside the tasks group');
  const byTitle = title => questCards(h).find(c => all(c).some(n => n.textContent === title));
  const fresh = byTitle('새 퀘스트'), going = byTitle('하던 퀘스트'), done = byTitle('끝낸 퀘스트');
  assert.equal(fresh.dataset.activityId, 's1:quest:c1:a');
  assert.deepEqual(['퀘스트', '아직 하지 않았어요', '퀘스트 열기'].map(t => all(fresh).some(n => n.textContent === t)), [true, true, true]);
  assert.ok(all(going).some(n => n.textContent === '하는 중이에요') && all(going).some(n => n.textContent === '이어서 하기'));
  assert.ok(all(done).some(n => n.textContent === '다 했어요') && all(done).some(n => n.textContent === '다시 보기'));
  assert.ok(all(done).some(n => n.textContent === '다음 행동: 다 마친 퀘스트예요.'));
  assert.equal(fresh.dataset.activityEmphasis, 'primary');
  assert.equal(going.dataset.activityEmphasis, 'primary');
  assert.equal(done.dataset.activityEmphasis, undefined, 'a finished quest is not emphasised');
  assert.deepEqual([fresh, going, done].map(c => c.dataset.activityState), ['pending', 'draft', 'submitted']);
  await all(going).find(n => n.textContent === '이어서 하기').onclick();
  assert.deepEqual(h.opened, [['c1', 'b']]);
  // finished quests are listed in 완료한 활동
  const select = all(h.elements.workspace).find(n => n.tagName === 'SELECT');
  select.value = 'done';
  select.onchange();
  assert.deepEqual(questCards(h).map(c => c.dataset.activityId), ['s1:quest:c1:c']);
});

test('student home: a failing quest read says so in one line and keeps the other cards', async () => {
  const h = await openHome({ questError: true, tasks: [{ id: 't1', title: '일반 과제', record: { status: 'assigned' } }] });
  assert.equal(questCards(h).length, 0);
  assert.equal(cardsOf(h).length, 1);
  assert.ok(byClass(h, 'student-activity-warning')[0].textContent.includes('퀘스트를 불러오지 못했어요.'));
  assert.ok(byClass(h, 'student-activity-summary')[0].textContent.includes('일부 활동을 확인하지 못했어요'));
});

test('student home: the classroom-PC build (no cloud flag, or no openStudentQuest) never reads quests', async () => {
  for (const options of [{ cloud: false, quests: QUESTS }, { withOpen: false, quests: QUESTS }]) {
    const h = await openHome(options);
    assert.equal(h.requests.filter(u => u.includes('interactive-material-runs')).length, 0);
    assert.equal(questCards(h).length, 0);
    assert.equal(byClass(h, 'student-activity-warning').length, 0);
  }
});

// ---- 5. card editor (part b) ---------------------------------------------------------------
const DETAIL = {
  id: 'm1', title: '증발 퀘스트', subject: '과학', grade_band: '5~6학년군', description: '설명', start_node_id: 'a', revision: 3,
  nodes: [
    { id: 'a', title: '시작', body: '본문', problem_id: 'p1', hint_node_id: 'h', is_terminal: false, choices: [
      { id: 'x1', text: '맞다', is_correct: true, next_node_id: 'b', feedback: '좋아' },
      { id: 'x2', text: '아니다', is_correct: false, next_node_id: null, feedback: '' }] },
    { id: 'h', title: '힌트', body: '', hint_node_id: null, is_terminal: false, choices: [
      { id: 'x3', text: '돌아가기', is_correct: true, next_node_id: 'a', feedback: '' }] },
    { id: 'b', title: '끝', body: '끝났어요', hint_node_id: null, is_terminal: true, choices: [
      { id: 'x9', text: '숨은 선택지', is_correct: true, next_node_id: null, feedback: '' }] }
  ]
};
const EDIT_ROUTES = (extra = {}) => ({
  ...TEACHER_ROUTES,
  'interactive-materials': [{ id: 'm1', title: '증발 퀘스트', subject: '과학', nodes_count: 3, is_shared: false, revision: 3 }],
  'interactive-material-detail': () => plain(DETAIL),
  ...extra
});
const modalOf = h => h.bodyNodes[h.bodyNodes.length - 1];
const labelsOf = (e, text) => walk(e).filter(n => n.tag === 'label' && n.textContent === text);
const ctl = (e, text, i = 0) => labelsOf(e, text)[i].children[0];
const editorCardsOf = box => walk(box).filter(n => hasClass(n, 'quest-node-box'));
const alertOf = box => walk(box).find(n => n.attrs.role === 'alert').textContent;
const savesOf = h => routesOf(h, 'interactive-material-save');
const pressIn = (e, label) => buttonsOf(e, label)[0].onclick();
async function openNewQuest(h) {
  const r = makeEl('div');
  await h.ctx.questTeacherView(r);
  await pressIn(r, '새 퀘스트 만들기');
  return { box: modalOf(h).children[0], modal: modalOf(h), root: r };
}
async function openEditQuest(h) {
  const r = makeEl('div');
  await h.ctx.questTeacherView(r);
  await pressIn(r, '편집');
  return { box: modalOf(h).children[0], modal: modalOf(h), root: r };
}
async function editCard(box, index) {
  await pressIn(editorCardsOf(box)[index], '고치기');
  return editorCardsOf(box)[index];
}
async function finishCard(box, index) { await pressIn(editorCardsOf(box)[index], '카드 고치기 마침'); }
const titleOf = card => walk(card).find(n => n.tag === 'strong').textContent;

test('editor: a new quest starts with two cards, no ID is shown, and the example button asks before replacing edits', async () => {
  const h = uiHarness({ routes: TEACHER_ROUTES });
  const { box } = await openNewQuest(h);
  assert.ok(textOf(box).includes('새 퀘스트 제작'));
  const cards = editorCardsOf(box);
  assert.equal(cards.length, 2);
  assert.deepEqual(cards.map(titleOf), ['첫 카드', '마지막 카드']);
  assert.ok(textOf(cards[0]).includes('시작 카드') && textOf(cards[0]).includes('카드 1'));
  assert.ok(textOf(cards[0]).includes('→ 카드 2 · 마지막 카드'));
  assert.ok(textOf(cards[1]).includes('마지막 카드'));
  assert.ok(!/\b(n1|n2|c1|ID)\b/.test(textOf(box)), 'no internal id on screen');
  assert.ok(!textOf(box).includes('이미 학급에 낸 퀘스트'), 'the note is for editing only');
  assert.equal(buttonsOf(box, '예시 불러오기 (증발 탐구)').length, 1);
  // untouched: loads without asking
  await pressIn(box, '예시 불러오기 (증발 탐구)');
  assert.equal(h.confirms.length, 0);
  assert.equal(editorCardsOf(box).length, 3);
  assert.ok(!/\b(n1|n2|h1|c1|c2|c3)\b/.test(textOf(box)));
  // now it is changed: it asks, and a "no" keeps the cards
  h.state.confirmAnswer = false;
  await pressIn(box, '예시 불러오기 (증발 탐구)');
  assert.equal(h.confirms.length, 1);
  assert.equal(editorCardsOf(box).length, 3);
});

test('editor: editing an existing quest shows the note, no example button, and the saved grade band', async () => {
  const h = uiHarness({ routes: EDIT_ROUTES() });
  const { box } = await openEditQuest(h);
  assert.ok(textOf(box).includes('퀘스트 편집'));
  assert.ok(textOf(box).includes('이미 학급에 낸 퀘스트는 바뀌지 않습니다. 고친 내용을 쓰려면 다시 내 주세요.'));
  assert.equal(buttonsOf(box, '예시 불러오기 (증발 탐구)').length, 0);
  const grade = ctl(box, '학년군');
  assert.equal(grade.value, '5~6학년군');
  assert.deepEqual(grade.children.map(o => o.textContent), ['공통', '1~2학년군', '3~4학년군', '5~6학년군']);
  const cards = editorCardsOf(box);
  assert.deepEqual(cards.map(titleOf), ['시작', '힌트', '끝']);
  assert.ok(textOf(cards[0]).includes('맞다') && textOf(cards[0]).includes('→ 카드 3 · 끝'));
  assert.ok(textOf(cards[0]).includes('→ 이 카드에 머묾'));
  assert.ok(textOf(cards[0]).includes('틀리면 → 카드 2 · 힌트'));
  assert.ok(!textOf(cards[2]).includes('숨은 선택지'), 'the last card does not list choices');
  // a value outside the list becomes one more option
  const odd = uiHarness({ routes: EDIT_ROUTES({ 'interactive-material-detail': () => ({ ...plain(DETAIL), grade_band: '특수학급' }) }) });
  const oddGrade = ctl((await openEditQuest(odd)).box, '학년군');
  assert.equal(oddGrade.value, '특수학급');
  assert.equal(oddGrade.children.length, 5);
  // an empty saved value falls back to the common band instead of an empty option
  const blank = uiHarness({ routes: EDIT_ROUTES({ 'interactive-material-detail': () => ({ ...plain(DETAIL), grade_band: '' }) }) });
  assert.equal(ctl((await openEditQuest(blank)).box, '학년군').value, '공통');
});

test('editor: the start card has no 지우기; the others can be made the start or deleted', async () => {
  const h = uiHarness({ routes: EDIT_ROUTES() });
  const { box } = await openEditQuest(h);
  const labels = i => buttonsOf(editorCardsOf(box)[i]).map(b => b.textContent);
  assert.deepEqual(labels(0), ['고치기']);
  assert.deepEqual(labels(1), ['고치기', '시작 카드로 지정', '지우기']);
  await pressIn(editorCardsOf(box)[1], '시작 카드로 지정');
  assert.deepEqual(labels(1), ['고치기']);
  assert.deepEqual(labels(0), ['고치기', '시작 카드로 지정', '지우기']);
  assert.ok(textOf(editorCardsOf(box)[1]).includes('시작 카드'));
});

test('editor: fields of one card are saved with the grade band and problem id, and the last card sends no choices', async () => {
  const h = uiHarness({ routes: EDIT_ROUTES() });
  const { box, modal } = await openEditQuest(h);
  const card = await editCard(box, 0);
  assert.equal(findAll(box, 'quest-node-editing').length, 1);
  assert.equal(ctl(card, '카드 제목').maxLength, 100);
  assert.equal(ctl(card, '카드 본문').maxLength, 2000);
  assert.equal(ctl(card, '선택지 글').maxLength, 200);
  assert.equal(ctl(card, '골랐을 때 보여 줄 말').maxLength, 300);
  assert.ok(textOf(card).includes("정답을 고르면 '이동할 카드'로, 틀린 답을 고르면 힌트 카드(없으면 이동할 카드)로 갑니다."));
  assert.equal(ctl(card, '틀렸을 때 보여 줄 힌트 카드').value, 'h');
  assert.deepEqual(ctl(card, '틀렸을 때 보여 줄 힌트 카드').children.map(o => o.textContent), ['없음', '카드 2 · 힌트', '카드 3 · 끝']);
  assert.deepEqual(ctl(card, '고르면 이동할 카드', 0).children.map(o => o.textContent), ['이 카드에 머묾', '카드 2 · 힌트', '카드 3 · 끝']);
  ctl(card, '카드 제목').value = '고친 제목';
  ctl(card, '카드 본문').value = '고친 본문\n둘째 줄';
  ctl(card, '선택지 글', 1).value = '다른 답';
  ctl(card, '고르면 이동할 카드', 1).value = 'b';
  ctl(card, '골랐을 때 보여 줄 말', 1).value = '아쉬워요';
  ctl(card, '정답', 1).checked = true;
  await finishCard(box, 0);
  assert.equal(findAll(box, 'quest-node-editing').length, 0);
  assert.equal(titleOf(editorCardsOf(box)[0]), '고친 제목');
  ctl(box, '학년군').value = '3~4학년군';
  await pressIn(modal, '저장');
  assert.equal(savesOf(h).length, 1);
  const sent = plain(savesOf(h)[0].data);
  assert.equal(sent.grade_band, '3~4학년군');
  assert.equal(sent.expected_revision, 3);
  assert.equal(sent.material_id, 'm1');
  assert.equal(sent.start_node_id, 'a');
  assert.deepEqual(sent.nodes[0], {
    id: 'a', title: '고친 제목', body: '고친 본문\n둘째 줄', choices: [
      { id: 'x1', text: '맞다', is_correct: true, next_node_id: 'b', feedback: '좋아' },
      { id: 'x2', text: '다른 답', is_correct: true, next_node_id: 'b', feedback: '아쉬워요' }],
    hint_node_id: 'h', is_terminal: false, problem_id: 'p1'
  });
  assert.deepEqual(sent.nodes[2], { id: 'b', title: '끝', body: '끝났어요', choices: [], hint_node_id: null, is_terminal: true });
  assert.equal(modal.removed, true, 'the window closes after saving');
  assert.deepEqual(plain(h.errors), []);
  assert.equal(routesOf(h, 'interactive-materials').length, 2, 'the list is read again');
  assert.ok(h.notices.some(n => n.includes('성공적으로 저장')));
});

test('editor: a new quest sends its grade band and defaults to the 3~4 band', async () => {
  const h = uiHarness({ routes: TEACHER_ROUTES });
  const { box, modal } = await openNewQuest(h);
  assert.equal(ctl(box, '학년군').value, '3~4학년군');
  ctl(box, '자료 제목').value = '새 퀘스트';
  ctl(box, '학년군').value = '1~2학년군';
  await pressIn(modal, '저장');
  assert.equal(savesOf(h).length, 1);
  assert.equal(plain(savesOf(h)[0].data).grade_band, '1~2학년군');
  assert.equal(savesOf(h)[0].data.material_id, undefined);
});

test('editor: cancelling one card puts it back, and moving to another card keeps what was typed', async () => {
  const h = uiHarness({ routes: EDIT_ROUTES() });
  const { box } = await openEditQuest(h);
  let card = await editCard(box, 0);
  ctl(card, '카드 제목').value = '바꾼 제목';
  await pressIn(card, '선택지 추가');
  assert.equal(findAll(editorCardsOf(box)[0], 'quest-choice-edit').length, 3);
  ctl(editorCardsOf(box)[0], '카드 본문').value = '바꾼 본문';
  await pressIn(editorCardsOf(box)[0], '취소');
  assert.equal(findAll(box, 'quest-node-editing').length, 0);
  assert.equal(titleOf(editorCardsOf(box)[0]), '시작');
  card = await editCard(box, 0);
  assert.equal(ctl(card, '카드 제목').value, '시작');
  assert.equal(ctl(card, '카드 본문').value, '본문');
  assert.equal(findAll(card, 'quest-choice-edit').length, 2);
  ctl(card, '카드 제목').value = '입력 중';
  await editCard(box, 1);
  assert.equal(findAll(box, 'quest-node-editing').length, 1, 'one card open at a time');
  assert.equal(titleOf(editorCardsOf(box)[0]), '입력 중');
});

test('editor: new cards get unused ids and a card limit of 30', async () => {
  const base = plain(DETAIL);
  const gaps = { ...base, start_node_id: 'n2', nodes: [{ ...base.nodes[0], id: 'n2', hint_node_id: 'n4' }, { ...base.nodes[1], id: 'n4' }, { ...base.nodes[2], id: 'n5' }] };
  gaps.nodes[0].choices[0].next_node_id = 'n5';
  gaps.nodes[1].choices[0].next_node_id = 'n2';
  const h = uiHarness({ routes: EDIT_ROUTES({ 'interactive-material-detail': () => plain(gaps) }) });
  const { box, modal } = await openEditQuest(h);
  await pressIn(box, '카드 추가');
  const open = findAll(box, 'quest-node-editing')[0];
  assert.equal(ctl(open, '카드 제목').value, '새 카드');
  assert.equal(ctl(open, '카드 본문').value, '');
  assert.equal(ctl(open, '마지막 카드로 쓰기').checked, false);
  assert.equal(findAll(open, 'quest-choice-edit').length, 0);
  ctl(open, '마지막 카드로 쓰기').checked = true;
  await pressIn(open, '카드 고치기 마침');
  await pressIn(box, '카드 추가');
  ctl(findAll(box, 'quest-node-editing')[0], '마지막 카드로 쓰기').checked = true;
  await pressIn(modal, '저장');
  assert.equal(savesOf(h).length, 1, alertOf(box));
  const ids = plain(savesOf(h)[0].data).nodes.map(n => n.id);
  assert.equal(new Set(ids).size, 5);
  assert.deepEqual(ids.slice(3), ['n6', 'n7']);

  const many = { ...base, start_node_id: 'k1', nodes: Array.from({ length: 30 }, (_, i) => ({ id: 'k' + (i + 1), title: '카드' + i, body: '', choices: [], hint_node_id: null, is_terminal: i > 0 })) };
  const full = uiHarness({ routes: EDIT_ROUTES({ 'interactive-material-detail': () => plain(many) }) });
  const second = await openEditQuest(full);
  const add = buttonsOf(second.box, '카드 추가')[0];
  assert.equal(add.disabled, true);
  assert.ok(textOf(second.box).includes('카드는 30장까지 만들 수 있어요.'));
  await add.onclick();
  assert.equal(editorCardsOf(second.box).length, 30);
});

test('editor: a card holds at most 6 choices and choice ids do not repeat', async () => {
  const h = uiHarness({ routes: TEACHER_ROUTES });
  const { box, modal } = await openNewQuest(h);
  await editCard(box, 0);
  for (let i = 0; i < 5; i += 1) await pressIn(editorCardsOf(box)[0], '선택지 추가');
  const card = editorCardsOf(box)[0];
  assert.equal(findAll(card, 'quest-choice-edit').length, 6);
  assert.equal(buttonsOf(card, '선택지 추가')[0].disabled, true);
  assert.ok(textOf(card).includes('선택지는 6개까지 만들 수 있어요.'));
  ['둘', '셋', '넷', '다섯', '여섯'].forEach((text, i) => { ctl(card, '선택지 글', i + 1).value = text; });
  ctl(box, '자료 제목').value = '선택지 많은 퀘스트';
  await pressIn(modal, '저장');
  const choices = plain(savesOf(h)[0].data).nodes[0].choices;
  assert.equal(choices.length, 6);
  assert.equal(new Set(choices.map(c => c.id)).size, 6);
  assert.ok(choices.every(c => /^[A-Za-z0-9_-]+$/.test(c.id)));
  // removing a choice frees a place
  const g = uiHarness({ routes: TEACHER_ROUTES });
  const second = await openNewQuest(g);
  await editCard(second.box, 0);
  await pressIn(editorCardsOf(second.box)[0], '선택지 지우기');
  assert.equal(findAll(editorCardsOf(second.box)[0], 'quest-choice-edit').length, 0);
});

test('editor: deleting a card asks first, empties links to it and says how many', async () => {
  const h = uiHarness({ routes: EDIT_ROUTES() });
  const { box, modal } = await openEditQuest(h);
  h.state.confirmAnswer = false;
  await pressIn(editorCardsOf(box)[1], '지우기');
  assert.equal(h.confirms.length, 1);
  assert.equal(editorCardsOf(box).length, 3, 'a no keeps the card');
  h.state.confirmAnswer = true;
  await pressIn(editorCardsOf(box)[1], '지우기');
  assert.equal(editorCardsOf(box).length, 2);
  assert.ok(alertOf(box).includes('1곳'), alertOf(box));
  assert.ok(textOf(editorCardsOf(box)[0]).includes('→ 이 카드에 머묾'));
  assert.ok(!textOf(editorCardsOf(box)[0]).includes('틀리면'));
  await pressIn(modal, '저장');
  const sent = plain(savesOf(h)[0].data);
  assert.equal(sent.nodes[0].hint_node_id, null);
  assert.deepEqual(sent.nodes.map(n => n.id), ['a', 'b']);
  // deleting the last card empties the choice that went there
  const g = uiHarness({ routes: EDIT_ROUTES() });
  const second = await openEditQuest(g);
  await pressIn(editorCardsOf(second.box)[2], '지우기');
  assert.ok(alertOf(second.box).includes('1곳'));
  assert.equal(second.modal.removed, undefined);
});

test('editor: the six checks before saving each show a sentence in the window and send nothing', async () => {
  const check = async (setup, expected) => {
    const h = uiHarness({ routes: TEACHER_ROUTES });
    const { box, modal } = await openNewQuest(h);
    ctl(box, '자료 제목').value = '검사용';
    await setup(box);
    await pressIn(modal, '저장');
    assert.equal(savesOf(h).length, 0, expected);
    assert.equal(alertOf(box), expected);
    assert.notEqual(modal.removed, true, 'the window stays open');
    return box;
  };
  const h1 = uiHarness({ routes: TEACHER_ROUTES });
  const one = await openNewQuest(h1);
  await pressIn(one.modal, '저장');
  assert.equal(alertOf(one.box), '퀘스트 제목을 적어 주세요.');
  assert.equal(savesOf(h1).length, 0);
  const two = await check(async box => { const c = await editCard(box, 0); ctl(c, '카드 제목').value = '  '; }, '카드 1의 제목을 적어 주세요.');
  assert.equal(findAll(two, 'quest-node-editing').length, 1, 'that card is opened');
  await check(async box => { const c = await editCard(box, 0); ctl(c, '선택지 글').value = ''; }, '카드 1의 선택지 글을 적어 주세요.');
  await check(async box => { const c = await editCard(box, 1); ctl(c, '마지막 카드로 쓰기').checked = false; }, '마지막 카드가 하나는 있어야 학생이 끝낼 수 있어요.');
  const five = await check(async box => { await pressIn(box, '카드 추가'); }, '카드 3에 선택지가 없어 학생이 넘어갈 수 없어요.');
  assert.equal(findAll(five, 'quest-node-editing').length, 1);
  await check(async box => { const c = await editCard(box, 0); ctl(c, '고르면 이동할 카드').value = ''; }, '시작 카드에서 마지막 카드까지 가는 길이 없어요.');

  // a wrong answer goes to the hint card, so that is a way through
  const h = uiHarness({ routes: TEACHER_ROUTES });
  const { box, modal } = await openNewQuest(h);
  ctl(box, '자료 제목').value = '힌트 길';
  const c = await editCard(box, 0);
  ctl(c, '고르면 이동할 카드').value = '';
  ctl(c, '정답').checked = false;
  ctl(c, '틀렸을 때 보여 줄 힌트 카드').value = 'n2';
  await pressIn(modal, '저장');
  assert.equal(savesOf(h).length, 1, alertOf(box));
  // with only correct choices the hint card is never shown
  const g = uiHarness({ routes: TEACHER_ROUTES });
  const second = await openNewQuest(g);
  ctl(second.box, '자료 제목').value = '막힌 길';
  const d = await editCard(second.box, 0);
  ctl(d, '고르면 이동할 카드').value = '';
  ctl(d, '틀렸을 때 보여 줄 힌트 카드').value = 'n2';
  await pressIn(second.modal, '저장');
  assert.equal(savesOf(g).length, 0);
  assert.equal(alertOf(second.box), '시작 카드에서 마지막 카드까지 가는 길이 없어요.');
});

test('editor: cards nobody reaches are saved, and the notice names them', async () => {
  const h = uiHarness({ routes: TEACHER_ROUTES });
  const { box, modal } = await openNewQuest(h);
  ctl(box, '자료 제목').value = '외딴 카드';
  await pressIn(box, '카드 추가');
  ctl(findAll(box, 'quest-node-editing')[0], '마지막 카드로 쓰기').checked = true;
  await pressIn(box, '카드 추가');
  ctl(findAll(box, 'quest-node-editing')[0], '마지막 카드로 쓰기').checked = true;
  await pressIn(modal, '저장');
  assert.equal(savesOf(h).length, 1, alertOf(box));
  assert.ok(h.notices.some(n => n.includes('카드 3, 4은 어디에서도 이어지지 않습니다.')), h.notices.join('|'));
  assert.equal(modal.removed, true);
});

test('editor: a rejected save shows the sentence inside the window and keeps it open', async () => {
  const h = uiHarness({ routes: { ...TEACHER_ROUTES, 'interactive-material-save': () => { throw new Error('다른 곳에서 먼저 고쳤습니다. 다시 열어 주세요.'); } } });
  const { box, modal } = await openNewQuest(h);
  ctl(box, '자료 제목').value = '거절 시험';
  await pressIn(modal, '저장');
  assert.equal(savesOf(h).length, 1);
  assert.equal(alertOf(box), '다른 곳에서 먼저 고쳤습니다. 다시 열어 주세요.');
  assert.notEqual(modal.removed, true);
  assert.deepEqual(plain(h.errors), []);
  assert.equal(h.notices.length, 0);
});

test('editor: closing the window asks only when something was changed', async () => {
  const h = uiHarness({ routes: TEACHER_ROUTES });
  const { modal } = await openNewQuest(h);
  await pressIn(modal, '취소');
  assert.equal(h.confirms.length, 0);
  assert.equal(modal.removed, true);
  const g = uiHarness({ routes: TEACHER_ROUTES });
  const second = await openNewQuest(g);
  ctl(second.box, '자료 제목').value = '바꿈';
  g.state.confirmAnswer = false;
  await pressIn(second.modal, '취소');
  assert.equal(g.confirms.length, 1);
  assert.notEqual(second.modal.removed, true);
  g.state.confirmAnswer = true;
  await pressIn(second.modal, '취소');
  assert.equal(second.modal.removed, true);
  // a half-typed card counts as a change too
  const k = uiHarness({ routes: EDIT_ROUTES() });
  const third = await openEditQuest(k);
  const card = await editCard(third.box, 0);
  ctl(card, '카드 제목').value = '입력 중';
  k.state.confirmAnswer = false;
  const footerCancel = buttonsOf(third.modal, '취소').pop(); // the window's own button, after the card's
  await footerCancel.onclick();
  assert.equal(k.confirms.length, 1);
  assert.notEqual(third.modal.removed, true);
});

test('editor source: tokens only, 44px controls, one field per row, no ids shown', () => {
  assert.doesNotMatch(questUi, /#[0-9a-fA-F]{3,8}\b|rgba?\(/);
  assert.match(questUi, /\.quest-modal-box input,\.quest-modal-box select,\.quest-modal-box textarea\{min-height:44px;/);
  assert.match(questUi, /\.quest-modal-box button\{min-height:44px\}/);
  assert.match(questUi, /\.quest-editor-form\{display:grid;/);
  assert.match(questUi, /minmax\(min\(280px, 100%\), 1fr\)/);
  assert.doesNotMatch(questUi, /ID: \$\{/);
});

test('editor: the way through follows the server rule, a hint card replaces the wrong choice own target', async () => {
  const build = async () => {
    const h = uiHarness({ routes: TEACHER_ROUTES });
    const { box, modal } = await openNewQuest(h);
    ctl(box, '자료 제목').value = '길 시험';
    await pressIn(box, '카드 추가');
    await pressIn(findAll(box, 'quest-node-editing')[0], '선택지 추가');
    const hintCard = findAll(box, 'quest-node-editing')[0];
    ctl(hintCard, '카드 제목').value = '힌트 카드';
    ctl(hintCard, '선택지 글').value = '머물기';
    await pressIn(hintCard, '카드 고치기 마침');
    // card 1: its only choice is wrong and leads to the last card; the hint card is card 3
    const c1 = await editCard(box, 0);
    ctl(c1, '정답').checked = false;
    return { h, box, modal, c1 };
  };
  const { h, box, modal, c1 } = await build();
  ctl(c1, '틀렸을 때 보여 줄 힌트 카드').value = editorHintId(c1);
  await pressIn(modal, '저장');
  assert.equal(savesOf(h).length, 0);
  assert.equal(alertOf(box), '시작 카드에서 마지막 카드까지 가는 길이 없어요.');
  const second = await build();
  ctl(second.c1, '틀렸을 때 보여 줄 힌트 카드').value = '';
  await pressIn(second.modal, '저장');
  assert.equal(savesOf(second.h).length, 1, alertOf(second.box));
});
function editorHintId(card) {
  const options = ctl(card, '틀렸을 때 보여 줄 힌트 카드').children;
  return options.find(o => o.textContent.includes('힌트 카드')).value;
}
