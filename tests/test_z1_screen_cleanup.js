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
}

function externalHarness() {
  const calls = [];
  const state = { panelCalls: [], watchers: [], classId: 'c7', cleanups: 0, shells: [], shellNodes: [], navigations: [] };
  const context = vm.createContext({
    document: { createElement: tag => new Node(tag), head: { append() {} } },
    window: {},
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

test('TEACHER_NAV_LAYOUT places the new entries', () => {
  const nav = layout();
  assert.ok(nav.prepare.includes('u:external-links'));
  assert.equal(nav.prepare.indexOf('u:external-links'), nav.prepare.indexOf('u:interactive-materials') + 1);
  assert.equal(nav.prepare[nav.prepare.length - 1], 'u:external-links');
  assert.ok(!nav.prepare.includes('/apps.html'));
  assert.ok(!Object.values(nav).some(keys => keys.includes('u:inquiry-jigsaw')), 'jigsaw layout key removed');
  assert.ok(!nav.learn.includes('paper-card-scan.html'), 'the paper card link moved into the assignments tab');
  assert.ok(!nav.settings.includes('paper-card-scan.html'));
  assert.doesNotMatch(essay, /\{utility:'inquiry-jigsaw', label:'직소 협동학습'/);
  assert.match(essay, /'종이 카드로 모으기 \(시험 중\)'/);
});

test('roster CSV input stays inside its label', () => {
  assert.ok(!essay.includes('add(importer,fileInput'));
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
