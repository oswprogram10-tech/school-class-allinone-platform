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
  assert.doesNotMatch(essay, /u:interactive-materials/);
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
  await buttonsOf(modal, '배정하기')[0].onclick();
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
