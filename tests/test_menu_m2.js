'use strict';
// MENU-M2: teacher menu step numbers and locks. Source-level and VM checks with a tiny fake
// DOM: no browser, network or server. The real-screen look is checked by the reviewer.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const nl = text => text.split(String.fromCharCode(13, 10)).join(String.fromCharCode(10));
const essay = nl(fs.readFileSync(path.join(root, '학생용_프로그램', 'essay.js'), 'utf8'));
const curriculumSource = nl(fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-curriculum.js'), 'utf8'));

function sliceFunction(name, source = essay) {
  const start = source.indexOf(`function ${name}(`);
  assert.ok(start >= 0, name);
  return source.slice(start, source.indexOf('\n}\n', start) + 3);
}

function makeEl(tag, text, props) {
  const e = { tag, children: [], attrs: {}, listeners: {}, textContent: text == null ? '' : String(text), classes: new Set() };
  e.classList = { add: (...n) => n.forEach(x => e.classes.add(x)), contains: n => e.classes.has(n), remove: (...n) => n.forEach(x => e.classes.delete(x)) };
  Object.entries(props || {}).forEach(([k, v]) => { if (k === 'className') String(v).split(/\s+/).filter(Boolean).forEach(c => e.classes.add(c)); else e[k] = v; });
  e.append = (...nodes) => { nodes.forEach(n => e.children.push(n)); };
  e.setAttribute = (k, v) => { e.attrs[k] = String(v); };
  e.addEventListener = (type, fn) => { (e.listeners[type] ||= []).push(fn); };
  e.click = async () => { for (const fn of e.listeners.click || []) await fn({ preventDefault() {} }); };
  return e;
}
const textOf = e => e.textContent + e.children.map(textOf).join('');
const find = (e, cls) => (e.classes.has(cls) ? [e] : []).concat(...e.children.map(c => find(c, cls)));

function harness({ cloud = true, role = 'teacher', userId = 't1', problems = [], storage } = {}) {
  const calls = [], dialogs = [], errors = [];
  const store = storage || new Map();
  const context = {
    console, Date, JSON, Set, Array, Object, Number, String, Promise,
    window: { THINK_GROW_CLOUD: cloud, THINK_GROW_CLOUD_GAME_LINKS: cloud },
    el: makeEl, role, user: { id: userId }, problems, assignments: [], classes: [],
    navContext: { group: '', label: '' },
    localStorage: { getItem: k => (store.has(k) ? store.get(k) : null), setItem: (k, v) => { store.set(k, v); } },
    closePrimaryNav: () => calls.push('close'),
    render: async view => { calls.push('render:' + view); },
    openUtilityPanel: async name => { calls.push('utility:' + name); },
    navigateTo: async href => { calls.push('go:' + href); },
    showError: e => errors.push(e),
    renderPrimaryNav: () => calls.push('repaint'),
    api: async () => ({ curriculum: false, graded: false }),
    setTimeout: fn => { calls.push('timer'); context.lastTimer = fn; },
    answers: [],
    appConfirm: async (text, options) => { dialogs.push({ text, options }); return context.answers.length ? context.answers.shift() : true; },
    classroomDiagnosisView() {}, coursesView() {}
  };
  vm.createContext(context);
  const layoutStart = essay.indexOf('const TEACHER_NAV_LAYOUT');
  const layoutEnd = essay.indexOf('function studentNavGroups');
  vm.runInContext([
    'let primaryNavOpen = null;',
    'function isCloudMode(){ return window.THINK_GROW_CLOUD === true; }',
    sliceFunction('teacherNavGroups'), essay.slice(layoutStart, layoutEnd),
    sliceFunction('teacherHeroOpen'), sliceFunction('primaryNavItem'),
    'this.t = { teacherNavGate, teacherNavKeys, teacherNavGroups, arrangeTeacherNav, primaryNavItem, loadTeacherReadiness,',
    '  requestNavRepaint, flushNavRepaint, saveCurriculumLater, readCurriculumLater, curriculumLaterKey, openTeacherView,',
    '  setOpen(v){ primaryNavOpen = v; }, setReadiness(v){ teacherReadiness = v; }, getReadiness(){ return teacherReadiness; },',
    '  setPending(v){ navRepaintPending = v; }, getPending(){ return navRepaintPending; } };'
  ].join('\n'), context);
  return { ctx: context, t: context.t, calls, dialogs, errors, store };
}

// Other modules push their own items into the groups before arranging; add the ones that matter here.
function arrangedGroups(h) {
  const groups = h.t.teacherNavGroups();
  groups.find(g => g.id === 'live').items.push({ utility: 'class-focus', label: '수업 집중', description: 'd' });
  groups.find(g => g.id === 'learn').items.push({ utility: 'adaptive-diagnostics', label: '적응형 진단', description: 'd' }, { utility: 'seating', label: '자리', description: 'd' });
  return h.t.arrangeTeacherNav(groups);
}
const facts = (over = {}) => ({ loaded: true, problems: 0, curriculum: false, graded: false, later: false, ...over });
// gate for one menu item, found by view or utility name
function gateFor(h, key, f) {
  const items = arrangedGroups(h).flatMap(g => g.items || []);
  const item = items.find(i => h.t.teacherNavKeys(i).includes(key));
  assert.ok(item, key);
  return h.t.teacherNavGate(h.t.teacherNavKeys(item), f);
}
const plain = value => JSON.parse(JSON.stringify(value));
const TABLE_KEYS = ['curriculum', 'problems', 'u:inquiry', 'courses', 'assignments', 'u:adaptive-diagnostics', 'statistics'];
const stateMap = (h, f) => Object.fromEntries(TABLE_KEYS.map(k => [k, plain(gateFor(h, k, f))]));
const locked = g => g.state === 'locked';

test('gate: before the facts load (or when reading failed) nothing is locked; numbers still show', () => {
  const h = harness();
  const all = stateMap(h, facts({ loaded: false }));
  for (const key of TABLE_KEYS) { assert.equal(all[key].state, null, key); assert.equal(all[key].reason, ''); assert.equal(all[key].needKey, null); }
  assert.deepEqual([all.curriculum.step, all.problems.step, all['u:inquiry'].step, all.courses.step], [1, 2, 3, null]);
  assert.equal(plain(h.t.teacherNavGate(['problems'], undefined)).state, null);
});

test('gate: new teacher', () => {
  const h = harness();
  const all = stateMap(h, facts());
  assert.equal(all.curriculum.state, 'todo');
  for (const key of TABLE_KEYS.slice(1)) assert.equal(all[key].state, 'locked', key);
  assert.equal(all.problems.needKey, 'curriculum');
  assert.equal(all.problems.reason, "교육과정 자료를 넣거나 건너뛰면 열려요");
  assert.equal(all['u:inquiry'].needKey, 'problems');
  assert.equal(all['u:inquiry'].reason, '문항을 1개 이상 만들면 열려요');
  assert.equal(all.courses.needKey, 'problems');
  assert.equal(all.assignments.needKey, 'problems');
  assert.equal(all['u:adaptive-diagnostics'].needKey, 'curriculum');
  assert.equal(all['u:adaptive-diagnostics'].reason, '교육과정 자료를 넣으면 열려요');
  assert.equal(all.statistics.needKey, 'assignments');
  assert.equal(all.statistics.reason, '채점을 1건 이상 확정하면 열려요');
});

test('gate: skipped the curriculum step, no problems yet', () => {
  const all = stateMap(harness(), facts({ later: true }));
  assert.equal(all.curriculum.state, 'later');
  assert.equal(all.problems.state, 'todo');
  assert.equal(all['u:inquiry'].state, 'locked');
  assert.equal(all['u:inquiry'].needKey, 'problems');
});

test('gate: skipped, has problems and a confirmed grading', () => {
  const all = stateMap(harness(), facts({ later: true, problems: 3, graded: true }));
  assert.equal(all.curriculum.state, 'later');
  assert.equal(all.problems.state, 'done');
  for (const key of ['u:inquiry', 'courses', 'assignments', 'statistics']) assert.notEqual(all[key].state, 'locked', key);
  assert.equal(all['u:adaptive-diagnostics'].state, 'locked');
  assert.equal(all['u:adaptive-diagnostics'].needKey, 'curriculum');
});

test('gate: everything present locks nothing', () => {
  const all = stateMap(harness(), facts({ curriculum: true, problems: 2, graded: true }));
  for (const key of TABLE_KEYS) assert.notEqual(all[key].state, 'locked', key);
  assert.equal(all.curriculum.state, 'done');
  assert.equal(all.problems.state, 'done');
  assert.equal(all['u:inquiry'].state, null);
});

test('gate: one problem is enough to open the problem bank, with or without curriculum or later', () => {
  const h = harness();
  assert.equal(gateFor(h, 'problems', facts({ problems: 1 })).state, 'done');
  assert.equal(gateFor(h, 'problems', facts({ problems: 0 })).state, 'locked');
  assert.equal(gateFor(h, 'problems', facts({ problems: 1, later: false, curriculum: false })).needKey, null);
});

test('gate: items outside the table never get a state', () => {
  const h = harness();
  const items = arrangedGroups(h).flatMap(g => g.items || []);
  const inTable = new Set(TABLE_KEYS);
  for (const f of [facts(), facts({ later: true }), facts({ later: true, problems: 2, graded: true }), facts({ curriculum: true, problems: 1 })]) {
    for (const item of items) {
      const keys = h.t.teacherNavKeys(item);
      if (keys.some(k => inTable.has(k))) continue;
      const g = h.t.teacherNavGate(keys, f);
      assert.equal(g.state, null, keys.join());
      assert.equal(g.step, null);
    }
  }
  assert.equal(h.t.teacherNavGate(['calendar'], facts()).state, null);
  assert.equal(h.t.teacherNavGate(['u:seating'], facts()).state, null);
});

function groupItems(h, id) {
  const group = arrangedGroups(h).find(g => g.id === id);
  return { group, nodes: group.items.map((item, i) => ({ item, node: h.t.primaryNavItem(item, group, i) })) };
}

test('menu: locked items use aria-disabled and is-locked, keep their name, and say why in the description line', () => {
  const h = harness();
  h.t.setReadiness({ loaded: true, curriculum: false, graded: false });
  const { nodes } = groupItems(h, 'prepare');
  const by = label => nodes.find(n => n.item.label === label).node;
  const bank = by('문제은행·출제');
  assert.ok(bank.classes.has('is-locked'));
  assert.equal(bank.attrs['aria-disabled'], 'true');
  assert.equal(bank.disabled, undefined);
  assert.equal(bank.attrs['aria-label'], '문제은행·출제');
  const description = find(bank, 'nav-item-description');
  assert.equal(description.length, 1);
  assert.ok(description[0].textContent.startsWith('잠김 · '));
  assert.equal(description[0].textContent, "잠김 · 교육과정 자료를 넣거나 건너뛰면 열려요");
  assert.equal(bank.attrs['aria-describedby'], description[0].id);
  assert.equal(bank.attrs.title, description[0].textContent);
  assert.deepEqual(plain(find(bank, 'nav-item-state').map(textOf)), ['잠김']);
  const curriculum = by('교육과정 자료');
  assert.ok(!curriculum.classes.has('is-locked'));
  assert.equal(curriculum.attrs['aria-disabled'], undefined);
  assert.deepEqual(plain(find(curriculum, 'nav-item-state').map(textOf)), ['할 차례']);
  assert.equal(curriculum.attrs.title, '성취기준과 교육과정 자료 찾기');
  // one line per row: the description is still a single span, label count is unchanged
  assert.equal(find(bank, 'nav-item-label').length, 1);
});

test('menu: step numbers 1, 2, 3 only on curriculum, problem bank and inquiry room', () => {
  const h = harness();
  h.t.setReadiness({ loaded: true, curriculum: true, graded: true });
  h.ctx.problems.push({ id: 'p1' });
  const seen = [];
  for (const g of arrangedGroups(h)) {
    if (!g.items) continue;
    g.items.forEach((item, i) => {
      const steps = find(h.t.primaryNavItem(item, g, i), 'nav-item-step').map(textOf);
      if (steps.length) seen.push([item.label, steps.join()]);
    });
  }
  assert.deepEqual(plain(seen), [['교육과정 자료', '1'], ['문제은행·출제', '2'], ['함께 탐구실', '3']]);
  const { nodes } = groupItems(h, 'prepare');
  const states = nodes.map(n => [n.item.label, find(n.node, 'nav-item-state').map(textOf).join()]).filter(x => x[1]);
  assert.deepEqual(plain(states), [['교육과정 자료', '완료'], ['문제은행·출제', '완료']]);
  assert.ok(nodes.every(n => !n.node.classes.has('is-locked')));
});

test('menu: a new teacher pressing the assignment item gets one guide that leads to the first openable step', async () => {
  const h = harness();
  h.t.setReadiness({ loaded: true, curriculum: false, graded: false });
  const { nodes } = groupItems(h, 'learn');
  const assignments = nodes.find(n => n.item.label === '과제 내기·채점').node;
  assert.ok(assignments.classes.has('is-locked'));
  await assignments.click();
  assert.equal(h.dialogs.length, 1, 'only one guide');
  assert.deepEqual(plain(h.calls), ['close', 'render:curriculum']);
  assert.equal(h.dialogs[0].options.title, '먼저 할 일이 있어요');
  assert.equal(h.dialogs[0].text, "'과제 내기·채점'은 아직 잠겨 있어요. 문항을 1개 이상 만들면 열려요. 먼저 '교육과정 자료'부터 시작해요.");
  assert.equal(h.dialogs[0].options.okLabel, '교육과정 자료 열기');
  assert.ok(!h.calls.includes('render:assignments'));
  assert.deepEqual(plain(h.errors), []);
});

test('menu: when the first thing to do is open, the guide names it directly', async () => {
  const h = harness();
  h.t.setReadiness({ loaded: true, curriculum: false, graded: false });
  h.t.saveCurriculumLater();
  const { nodes } = groupItems(h, 'learn');
  await nodes.find(n => n.item.label === '과제 내기·채점').node.click();
  assert.equal(h.dialogs[0].options.okLabel, '문제은행·출제 열기');
  assert.deepEqual(plain(h.calls), ['close', 'render:problems']);
});

test('menu: cancelling the guide does nothing; a locked tool panel item never opens its panel', async () => {
  const h = harness();
  h.t.setReadiness({ loaded: true, curriculum: false, graded: false });
  const { nodes } = groupItems(h, 'prepare');
  const inquiry = nodes.find(n => n.item.label === '함께 탐구실').node;
  h.ctx.answers = [false];
  await inquiry.click();
  assert.deepEqual(plain(h.calls), ['close']);
  assert.equal(h.dialogs.length, 1);
  assert.ok(!h.calls.some(c => c.startsWith('utility:')));
});

test('menu: an unlocked item opens as before, and a lock that cleared since painting does not block', async () => {
  const h = harness();
  h.t.setReadiness({ loaded: true, curriculum: false, graded: false });
  const { nodes } = groupItems(h, 'prepare');
  const curriculum = nodes.find(n => n.item.label === '교육과정 자료').node;
  await curriculum.click();
  assert.deepEqual(plain(h.calls), ['close', 'render:curriculum']);
  const bank = nodes.find(n => n.item.label === '문제은행·출제').node;
  h.t.saveCurriculumLater();
  h.calls.length = 0;
  await bank.click();
  assert.deepEqual(plain(h.calls), ['close', 'render:problems']);
  assert.equal(h.dialogs.length, 0);
});

test('menu: student menu has no numbers, states or locks, even with the same facts', () => {
  const h = harness({ role: 'student' });
  h.t.setReadiness({ loaded: true, curriculum: false, graded: false });
  const groupsSource = sliceFunction('studentNavGroups');
  vm.runInContext(groupsSource + '\nthis.studentGroups = studentNavGroups;', h.ctx);
  for (const g of h.ctx.studentGroups()) {
    (g.items || []).forEach((item, i) => {
      const node = h.t.primaryNavItem(item, g, i);
      assert.equal(find(node, 'nav-item-step').length + find(node, 'nav-item-state').length, 0, item.label);
      assert.ok(!node.classes.has('is-locked'));
      assert.equal(node.attrs['aria-disabled'], undefined);
      assert.equal(node.attrs.title, item.description);
    });
  }
});

test('readiness: a failed read leaves nothing locked and shows no error', async () => {
  const h = harness();
  h.t.setReadiness({ loaded: true, curriculum: true, graded: true });
  h.ctx.api = async () => { throw new Error('offline'); };
  await h.t.loadTeacherReadiness();
  const r = plain(h.t.getReadiness());
  assert.equal(r.loaded, false);
  assert.equal(gateFor(h, 'assignments', { ...facts(), loaded: r.loaded }).state, null);
  assert.deepEqual(plain(h.errors), []);
});

test('readiness: the menu repaints only when the answer changed, and not while a panel is open', async () => {
  const h = harness();
  h.ctx.api = async () => ({ curriculum: true, graded: false });
  await h.t.loadTeacherReadiness();
  assert.deepEqual(plain(h.calls), ['repaint']);
  h.calls.length = 0;
  await h.t.loadTeacherReadiness();
  assert.deepEqual(plain(h.calls), [], 'same answer, no repaint');
  h.ctx.api = async () => ({ curriculum: true, graded: true });
  h.t.setOpen({ wrap: {} });
  await h.t.loadTeacherReadiness();
  assert.deepEqual(plain(h.calls), [], 'panel open: wait');
  assert.equal(h.t.getPending(), true);
  h.t.setOpen(null);
  h.t.flushNavRepaint();
  assert.deepEqual(plain(h.calls), ['timer']);
  h.ctx.lastTimer();
  assert.deepEqual(plain(h.calls), ['timer', 'repaint']);
  assert.equal(h.t.getPending(), false);
});

test('readiness: the start-up read can skip the repaint, and student never reads', async () => {
  const h = harness();
  h.ctx.api = async () => ({ curriculum: true, graded: true });
  await h.t.loadTeacherReadiness({ repaint: false });
  assert.deepEqual(plain(h.calls), []);
  assert.equal(h.t.getReadiness().loaded, true);
  const s = harness({ role: 'student' });
  let called = 0;
  s.ctx.api = async () => { called++; return {}; };
  await s.t.loadTeacherReadiness();
  assert.equal(called, 0);
});

test('later: the key differs per user, is read back, and storage failures never throw', () => {
  const store = new Map();
  const a = harness({ userId: 'a1', storage: store });
  const b = harness({ userId: 'b2', storage: store });
  assert.equal(a.t.curriculumLaterKey(), 'thinkgrow-curriculum-later:a1');
  assert.equal(b.t.curriculumLaterKey(), 'thinkgrow-curriculum-later:b2');
  assert.equal(a.t.readCurriculumLater(), false);
  a.t.saveCurriculumLater();
  assert.equal(store.get('thinkgrow-curriculum-later:a1'), '1');
  assert.equal(store.has('thinkgrow-curriculum-later:b2'), false);
  assert.equal(a.t.readCurriculumLater(), true);
  assert.equal(b.t.readCurriculumLater(), false);
  const broken = harness({ userId: 'c3' });
  broken.ctx.localStorage = { getItem() { throw new Error('blocked'); }, setItem() { throw new Error('blocked'); } };
  assert.doesNotThrow(() => broken.t.saveCurriculumLater());
  assert.equal(broken.t.readCurriculumLater(), true, 'kept for this session');
  const other = harness({ userId: 'd4' });
  other.ctx.localStorage = broken.ctx.localStorage;
  assert.doesNotThrow(() => other.t.readCurriculumLater());
  assert.equal(other.t.readCurriculumLater(), false);
});

test('pill: the top "과제 내기·채점" button goes through the same gate', async () => {
  const h = harness();
  h.t.setReadiness({ loaded: true, curriculum: false, graded: false });
  h.ctx.answers = [false];
  await h.t.openTeacherView('과제 내기·채점', 'assignments');
  assert.equal(h.dialogs.length, 1);
  assert.deepEqual(plain(h.calls), []);
  h.ctx.problems.push({});
  await h.t.openTeacherView('과제 내기·채점', 'assignments');
  assert.deepEqual(plain(h.calls), ['render:assignments']);
});

test('source: hero dock marks locked items, the curriculum card and the post-save hint exist, protected files untouched', () => {
  const hero = sliceFunction('teacherSiteHero');
  assert.match(hero, /classList\.add\('is-locked'\)/);
  assert.match(hero, /'잠김', \{className:'teacher-hero-badge'\}/);
  assert.match(hero, /openTeacherItem\(item, group\)/);
  assert.match(hero, /openTeacherView\('과제 내기·채점', 'assignments'\)/);
  assert.match(curriculumSource, /나중에 하기/);
  assert.match(curriculumSource, /이미 만든 문항에 성취기준을 연결하면 학습 분석에 잡힙니다\./);
  assert.match(curriculumSource, /loadTeacherReadiness\(\)/);
  for (const f of ['teacher-nav-morph.js', 'teacher-nav-lens.js']) {
    assert.doesNotMatch(fs.readFileSync(path.join(root, '학생용_프로그램', f), 'utf8'), /teacher-readiness|is-locked|aria-disabled/);
  }
});

test('gate: material that already exists keeps its own screen open, one item at a time', () => {
  const h = harness();
  const base = facts();
  assert.equal(gateFor(h, 'assignments', facts({ assignments: 1 })).state, null);
  assert.equal(gateFor(h, 'assignments', facts({ assignments: 0 })).state, 'locked');
  assert.equal(gateFor(h, 'u:inquiry', facts({ inquiry: true })).state, null);
  assert.equal(gateFor(h, 'u:inquiry', base).state, 'locked');
  assert.equal(gateFor(h, 'courses', facts({ courses: true })).state, null);
  assert.equal(gateFor(h, 'courses', base).state, 'locked');
  assert.equal(gateFor(h, 'u:adaptive-diagnostics', facts({ adaptive: true })).state, null);
  assert.equal(gateFor(h, 'u:adaptive-diagnostics', base).state, 'locked');
  // each value opens only its own item
  assert.equal(gateFor(h, 'courses', facts({ inquiry: true, adaptive: true, assignments: 2 })).state, 'locked');
  assert.equal(gateFor(h, 'statistics', facts({ assignments: 2, inquiry: true })).state, 'locked', 'learning analysis still needs a grading');
});

test('gate: a co-teacher is never locked, and the marks still follow the facts', () => {
  const h = harness();
  const all = stateMap(h, facts({ shared: true }));
  for (const key of TABLE_KEYS) assert.notEqual(all[key].state, 'locked', key);
  assert.equal(all.curriculum.state, 'todo');
  assert.equal(all.problems.state, 'todo');
  const later = stateMap(h, facts({ shared: true, later: true, problems: 1 }));
  assert.equal(later.curriculum.state, 'later');
  assert.equal(later.problems.state, 'done');
  assert.equal(all.curriculum.step, 1);
});

test('facts: shared comes from classes owner === false, assignments from the loaded list', async () => {
  const h = harness();
  h.t.setReadiness({ loaded: true, curriculum: false, graded: false });
  const { nodes } = groupItems(h, 'learn');
  assert.ok(nodes.find(n => n.item.label === '과제 내기·채점').node.classes.has('is-locked'));
  h.ctx.assignments.push({ id: 'a1' });
  assert.ok(!groupItems(h, 'learn').nodes.find(n => n.item.label === '과제 내기·채점').node.classes.has('is-locked'));
  h.ctx.assignments.length = 0;
  h.ctx.classes.push({ id: 'c1', owner: true });
  assert.ok(groupItems(h, 'learn').nodes.find(n => n.item.label === '과제 내기·채점').node.classes.has('is-locked'));
  h.ctx.classes.push({ id: 'c2', owner: false });
  assert.ok(!groupItems(h, 'learn').nodes.find(n => n.item.label === '과제 내기·채점').node.classes.has('is-locked'));
});

test('readiness: the three new answers are stored, and a failed read clears them', async () => {
  const h = harness();
  h.ctx.api = async () => ({ curriculum: false, graded: false, inquiry: true, courses: true, adaptive: true });
  await h.t.loadTeacherReadiness({ repaint: false });
  const r = plain(h.t.getReadiness());
  assert.deepEqual([r.inquiry, r.courses, r.adaptive], [true, true, true]);
  h.ctx.api = async () => { throw new Error('x'); };
  await h.t.loadTeacherReadiness({ repaint: false });
  const f = plain(h.t.getReadiness());
  assert.deepEqual([f.loaded, f.inquiry, f.courses, f.adaptive], [false, false, false, false]);
});

test('guide: a loop in the "open first" chain ends without a dialog target', async () => {
  const h = harness();
  h.t.setReadiness({ loaded: true, curriculum: false, graded: false });
  vm.runInContext("TEACHER_NAV_WHY.curriculumOrLater.open = 'problems';", h.ctx);
  const { nodes } = groupItems(h, 'prepare');
  await nodes.find(n => n.item.label === '문제은행·출제').node.click();
  assert.equal(h.dialogs.length, 1);
  assert.equal(h.dialogs[0].options.okLabel, '확인');
  assert.deepEqual(plain(h.calls), ['close']);
});

test('guide: the "start with" sentence appears only when the target differs from the first one named', async () => {
  const h = harness();
  h.t.setReadiness({ loaded: true, curriculum: false, graded: false });
  const { nodes } = groupItems(h, 'prepare');
  await nodes.find(n => n.item.label === '문제은행·출제').node.click();
  assert.equal(h.dialogs[0].text, "'문제은행·출제'는 아직 잠겨 있어요. 교육과정 자료를 넣거나 건너뛰면 열려요.");
  const h2 = harness();
  h2.t.setReadiness({ loaded: true, curriculum: false, graded: false });
  h2.t.saveCurriculumLater();
  await groupItems(h2, 'learn').nodes.find(n => n.item.label === '과제 내기·채점').node.click();
  assert.equal(h2.dialogs[0].text, "'과제 내기·채점'은 아직 잠겨 있어요. 문항을 1개 이상 만들면 열려요.");
});
