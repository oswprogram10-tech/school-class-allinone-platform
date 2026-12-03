'use strict';
// Z1 screen cleanup: CSV input stays in its label, external links become a 수업 자료 tool
// screen, and the hidden features (jigsaw, anonymous compare, paper card scan) get menu entries.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');
const read = file => fs.readFileSync(path.join(root, file), 'utf8');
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
const inquiry = read('교사용_프로그램/inquiry.js');
const externalSource = read('cloud/site/cloud-external-links-ui.js');

function layout() {
  const body = essay.slice(essay.indexOf('const TEACHER_NAV_LAYOUT = {'));
  const object = body.slice(body.indexOf('{'), body.indexOf('};') + 1);
  return vm.runInNewContext('(' + object + ')');
}

class Node {
  constructor(tag) { this.tag = tag; this.children = []; this.className = ''; this.textContent = ''; this.classList = { add: () => {} }; }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children = items; }
  setAttribute(key, value) { (this.attrs ||= {})[key] = String(value); }
  getAttribute(key) { return this.attrs && key in this.attrs ? this.attrs[key] : null; }
  addEventListener() {}
}


// The real catalog and apps.js in their own context (no #apps-list, so init() never runs).
function realApps(catalog) {
  const appsContext = vm.createContext({ console, URL, document: { getElementById: () => null, createElement: tag => new Node(tag) } });
  appsContext.window = appsContext;
  if (catalog) appsContext.THINK_GROW_APP_CATALOG = catalog;
  else vm.runInContext(read('cloud/site/apps-catalog.js'), appsContext);
  vm.runInContext(read('cloud/site/apps.js'), appsContext);
  return appsContext.ThinkGrowApps;
}
const walk = (node, out = []) => { out.push(node); (node.children || []).forEach(child => walk(child, out)); return out; };
const textOf = node => walk(node).map(item => item.textContent || '').join(' ');
const appsCard = state => state.shellNodes[0].children.find(child => child.title === '학교에서 함께 쓰는 앱');

function externalHarness(options = {}) {
  const calls = [];
  const state = { panelCalls: [], watchers: [], classId: 'c7', cleanups: 0, shells: [], shellNodes: [], navigations: [] };
  const context = vm.createContext({
    document: { createElement: tag => new Node(tag), head: { append() {} } },
    window: options.window || {},
    console,
    URLSearchParams,
    teacherNavGroups: () => [{ id: 'prepare', items: [{ view: 'curriculum' }] }, { id: 'class', items: [] }],
    openUtilityPanel: async (...args) => { state.panelCalls.push(args); return 'base'; },
    studentHome: () => 'home',
    mountUtilityShell: (group, label, options) => { const node = new Node('div'); state.shells.push({ group, label, options }); state.shellNodes.push(node); return node; },
    leaveCurrentView: async () => {},
    watchClassChange: (content, fn) => { state.watchers.push(fn); return () => { state.cleanups += 1; }; },
    renderPrimaryNav: () => {},
    card: (parent, title) => { const box = new Node('section'); box.title = title; parent.append(box); return box; },
    el: (tag, text, attrs) => { const node = new Node(tag); node.textContent = text || ''; Object.assign(node, attrs || {}); return node; },
    empty: (parent, message) => { parent.append(Object.assign(new Node('p'), { textContent: message })); },
    api: async (route, data) => { calls.push({ route, data }); return { links: [], hosts: [], default_expiry_days: 1, max_expiry_days: 365 }; },
    button: (label, action) => Object.assign(new Node('button'), { label, action }),
    navigateTo: href => { state.navigations.push(href); },
    labelled: () => new Node('label'),
    option: () => {},
    notice: () => {},
    showError: error => { throw error; },
    appConfirm: async () => true,
    cleanup: () => {},
    classId: 'c7',
    role: 'teacher',
  });
  vm.runInContext(externalSource, context);
  return { context, calls, state };
}

test('external links no longer wrap classView and use the X2 utility frame', () => {
  assert.doesNotMatch(externalSource, /classView\s*=/);
  assert.doesNotMatch(externalSource, /baseClassView/);
  for (const token of ['teacherNavGroups', 'openUtilityPanel', 'mountUtilityShell', 'watchClassChange(', 'leaveCurrentView()', 'renderPrimaryNav()']) {
    assert.ok(externalSource.includes(token), token);
  }
  assert.ok(externalSource.includes('위쪽에서 학급을 골라 주세요.'));
  assert.ok(externalSource.includes('studentHome = function'), 'student card stays');
});

test('external links: nav entry is added once and other kinds fall through', async () => {
  const { context, state } = externalHarness();
  const first = vm.runInContext('teacherNavGroups()', context);
  const second = vm.runInContext('teacherNavGroups()', context);
  const prepare = first.find(group => group.id === 'prepare');
  assert.equal(prepare.items.filter(item => item.utility === 'external-links').length, 1);
  assert.equal(second.find(group => group.id === 'prepare').items.filter(item => item.utility === 'external-links').length, 1);
  const entry = prepare.items.find(item => item.utility === 'external-links');
  assert.equal(entry.label, '외부 링크·앱');
  assert.ok(entry.description.length <= 30, entry.description);
  assert.ok(!prepare.items.some(item => item.label === '외부 수업 링크' || item.label === '앱 목록' || item.href === '/apps.html'));
  const result = await vm.runInContext("openUtilityPanel('settings','설정','화면')", context);
  assert.equal(result, 'base');
  assert.deepEqual(JSON.parse(JSON.stringify(state.panelCalls)), [['settings', '설정', '화면']]);
  assert.equal(state.shells.length, 0);
});

test('external links: drawTeacher requests with the class id it is given', async () => {
  const { context, calls, state } = externalHarness();
  await vm.runInContext("openUtilityPanel('external-links','수업 자료','외부 수업 링크')", context);
  assert.equal(state.shells.length, 1);
  assert.equal(state.shells[0].options.className, 'external-links-page');
  assert.equal(calls.at(-1).route, 'external-links?class_id=c7');
  // Changing the class re-draws with the new id, not the global one.
  await state.watchers[0]('c9');
  assert.equal(calls.at(-1).route, 'external-links?class_id=c9');
  // No class: nothing is requested.
  const before = calls.length;
  await state.watchers[0]('');
  assert.equal(calls.length, before);
});

const cardTitles = node => node.children.filter(child => child.tag === 'section').map(child => child.title);

test('MENU-M8: the screen has the links card, then the apps card, and the button opens /apps.html', async () => {
  const { context, state } = externalHarness();
  await vm.runInContext("openUtilityPanel('external-links','수업 자료','외부 링크·앱')", context);
  const content = state.shellNodes[0];
  assert.deepEqual(cardTitles(content), ['학급 외부 수업 링크', '학교에서 함께 쓰는 앱']);
  const apps = content.children.find(child => child.title === '학교에서 함께 쓰는 앱');
  const open = apps.children.find(child => child.tag === 'button');
  assert.equal(open.label, '앱 목록 열기');
  open.action();
  assert.deepEqual(state.navigations, ['/apps.html']);
  assert.ok(externalSource.includes("앱 목록에서 엽니다. 앱 목록 맨 위의 '교사 화면으로 돌아가기'로 돌아올 수 있습니다."));
});

test('MENU-M8: redrawing the links card (class change) keeps the apps card; no class still shows it', async () => {
  const { context, state } = externalHarness();
  await vm.runInContext("openUtilityPanel('external-links','수업 자료','외부 링크·앱')", context);
  const content = state.shellNodes[0];
  const apps = content.children.find(child => child.title === '학교에서 함께 쓰는 앱');
  await state.watchers[0]('c9');
  assert.equal(content.children.find(child => child.title === '학교에서 함께 쓰는 앱'), apps);
  await state.watchers[0]('');
  assert.deepEqual(cardTitles(content), ['학급 외부 수업 링크', '학교에서 함께 쓰는 앱']);
  assert.ok(apps.children.some(child => child.tag === 'button' && child.label === '앱 목록 열기'));
});

test('MENU-M8: no class selected at the start still draws the apps card', async () => {
  const { context, state } = externalHarness();
  context.classId = '';
  await vm.runInContext("openUtilityPanel('external-links','수업 자료','외부 링크·앱')", context);
  assert.deepEqual(cardTitles(state.shellNodes[0]), ['학급 외부 수업 링크', '학교에서 함께 쓰는 앱']);
});

test('MENU-M15: with ThinkGrowApps the apps card draws teacher app cards and no list button', async () => {
  const { context, state } = externalHarness({ window: { ThinkGrowApps: realApps() } });
  await vm.runInContext("openUtilityPanel('external-links','수업 자료','외부 링크·앱')", context);
  const apps = appsCard(state);
  const nodes = walk(apps);
  assert.ok(apps.children.some(child => child.textContent === '학교에서 함께 쓰는 다른 앱입니다. 앱은 새 탭에서 열리고, 이용 권한은 각 앱에서 다시 확인합니다.'));
  assert.ok(!nodes.some(node => node.tag === 'button' && node.label === '앱 목록 열기'));
  const cards = nodes.filter(node => node.tag === 'article');
  assert.equal(cards.length, 1, 'only the teacher app, not the school-admin one');
  assert.ok(textOf(cards[0]).length > 0);
  assert.ok(!textOf(apps).includes('b21-school-operations'));
  assert.ok(nodes.some(node => node.className === 'app-grid'));
  assert.ok(nodes.every(node => node.id !== 'apps-list'));
});

test('MENU-M15: the open link is a new-tab HTTPS link taken from the catalog', async () => {
  const api = realApps();
  const { context, state } = externalHarness({ window: { ThinkGrowApps: api } });
  await vm.runInContext("openUtilityPanel('external-links','수업 자료','외부 링크·앱')", context);
  const links = walk(appsCard(state)).filter(node => node.tag === 'a');
  assert.equal(links.length, 1);
  const teacherApp = api.catalog().apps.find(app => app.eligibleRoles.includes('teacher'));
  assert.equal(links[0].getAttribute('href'), api.validateEntryUrl(teacherApp.entryUrl));
  assert.match(links[0].getAttribute('href'), /^https:\/\//);
  assert.equal(links[0].getAttribute('target'), '_blank');
  assert.match(links[0].getAttribute('rel'), /noopener/);
});

test('MENU-M15: no teacher app shows the empty message', async () => {
  const catalog = { version: 1, apps: [{ id: 'x', code: 'X', name: '관리 앱', audience: '관리자', eligibleRoles: ['school_admin'], status: 'available', entryUrl: 'https://x.example.org/' }] };
  const { context, state } = externalHarness({ window: { ThinkGrowApps: realApps(catalog) } });
  await vm.runInContext("openUtilityPanel('external-links','수업 자료','외부 링크·앱')", context);
  const apps = appsCard(state);
  assert.ok(textOf(apps).includes('이 계정으로 지금 이용할 수 있는 앱이 없습니다.'));
  assert.equal(walk(apps).filter(node => node.tag === 'article').length, 0);
});

test('MENU-M15: without ThinkGrowApps (or with a broken one) the old note and button stay', async () => {
  const broken = { renderApps() { throw new Error('boom'); }, catalog: () => ({ version: 1, apps: [] }) };
  for (const win of [{}, { ThinkGrowApps: broken }, { ThinkGrowApps: { renderApps() {}, catalog: () => ({ version: 0, apps: [] }) } }]) {
    const { context, state } = externalHarness({ window: win });
    await vm.runInContext("openUtilityPanel('external-links','수업 자료','외부 링크·앱')", context);
    assert.deepEqual(cardTitles(state.shellNodes[0]), ['학급 외부 수업 링크', '학교에서 함께 쓰는 앱']);
    const apps = appsCard(state);
    const open = apps.children.find(child => child.tag === 'button' && child.label === '앱 목록 열기');
    assert.ok(open);
    open.action();
    assert.deepEqual(state.navigations, ['/apps.html']);
    assert.ok(!walk(apps).some(node => node.className === 'app-grid'));
  }
});

test('MENU-M15: app cards survive no class and a redraw of the links card', async () => {
  const { context, state } = externalHarness({ window: { ThinkGrowApps: realApps() } });
  context.classId = '';
  await vm.runInContext("openUtilityPanel('external-links','수업 자료','외부 링크·앱')", context);
  const apps = appsCard(state);
  assert.equal(walk(apps).filter(node => node.tag === 'article').length, 1);
  await state.watchers[0]('c9');
  await state.watchers[0]('');
  assert.equal(appsCard(state), apps);
  assert.equal(walk(apps).filter(node => node.tag === 'article').length, 1);
});

test('MENU-M15: the module style scopes every app-card selector under .external-links-apps', () => {
  const styleText = externalSource.slice(externalSource.indexOf('style.textContent = `') + 21, externalSource.indexOf('`;', externalSource.indexOf('style.textContent = `')));
  const rules = styleText.split('}').map(rule => rule.split('{')[0].trim()).filter(Boolean);
  const appRules = rules.filter(selector => /\.(app-|empty-state)/.test(selector));
  assert.ok(appRules.length >= 15);
  for (const selector of appRules) {
    for (const part of selector.split(',')) assert.ok(part.trim().startsWith('.external-links-apps '), part);
  }
  assert.ok(!/(^|[\s,}])(:root|body|\*|a|\.panel|\.status|\.pill)\s*[{,]/.test(styleText));
  assert.ok(!/#[0-9a-fA-F]{3,8}|rgba?\(/.test(styleText));
  assert.match(styleText, /\.external-links-apps \.app-open\{[^}]*min-height:44px/);
  assert.match(styleText, /\.external-links-apps a\.app-open\{[^}]*color:var\(--tg-on-accent\) !important/);
  assert.match(styleText, /\.external-links-apps a\.app-open\{[^}]*text-decoration:none/);
  assert.match(styleText, /minmax\(min\(280px,100%\),1fr\)/);
  assert.doesNotMatch(externalSource, /['"]apps-list['"]/);
});

test('TEACHER_NAV_LAYOUT places the new entries', () => {
  const nav = layout();
  assert.ok(nav.prepare.includes('u:external-links'));
  assert.equal(nav.prepare.indexOf('u:external-links'), nav.prepare.indexOf('#marketplace-link') + 1);
  assert.equal(nav.prepare[nav.prepare.length - 1], 'u:external-links');
  assert.ok(!nav.prepare.includes('/apps.html'));
  assert.ok(!Object.values(nav).some(keys => keys.includes('u:inquiry-jigsaw')), 'jigsaw layout key removed');
  assert.ok(!nav.learn.includes('paper-card-scan.html'), 'the paper card link moved into the assignments tab');
  assert.ok(!nav.settings.includes('paper-card-scan.html'));
  assert.doesNotMatch(essay + dashboard + weeklyCalendar + problemScreen + aiAuthoringScreen + studentAnswerScreen + studentHomeScreen + studentCoursesScreen, /\{utility:'inquiry-jigsaw', label:'직소 협동학습'/);
  assert.match(essay, /'종이 카드로 모으기 \(시험 중\)'/);
});

test('roster CSV input stays inside its label', () => {
  assert.ok(!(essay + dashboard + weeklyCalendar + problemScreen + aiAuthoringScreen + studentAnswerScreen + studentHomeScreen + studentCoursesScreen).includes('add(importer,fileInput'));
  assert.match(essay, /add\(importer,previewBtn,importStatus,previewBox,confirmWrap,applyBtn\)/);
  assert.match(css, /input\[type=file\]\{max-width:100%;box-sizing:border-box\}/);
});

test('assignment row opens the anonymous compare card', () => {
  assert.match(essay, /button\('익명 비교 화면',\(\)=>openReport\(parent,a\.id,reportFilter,\{focus:'anonymous'\}\),true\)/);
  assert.match(essay, /async function openReport\(parent,id,preset='',opts=\{\}\)/);
  assert.match(essay, /\[data-panel="anonymous-compare"\]/);
  assert.match(extra, /box\.dataset\.panel = 'anonymous-compare'/);
});

test('jigsaw entry reuses the inquiry screen without duplicating it', () => {
  assert.match(essay, /inquiryKind = kind === 'inquiry' \|\| kind === 'inquiry-jigsaw'/);
  assert.equal((essay.match(/inquiry\.mount\(/g) || []).length, 1, 'one mount call for both kinds');
  assert.match(essay, /\{activityId:'', create:'jigsaw'\}/);
  assert.match(inquiry, /options\.create === 'jigsaw'/);
  assert.match(inquiry, /\$\('formMode'\)\.value = 'jigsaw'/);
  assert.match(inquiry, /\$\('jigsawTopicsConfigField'\)\.hidden = false/);
});
