'use strict';
// Z2 class management: the 학급 관리 fold card at the end of classView, the restore path when no class
// is selected, grade choices limited to 초1~초6, and the settings screens pointing at the card.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');
const read = file => fs.readFileSync(path.join(root, file), 'utf8');
const essay = read('학생용_프로그램/essay.js');
const extra = read('학생용_프로그램/essay-extra.js');
const cloudLearning = read('cloud/site/cloud-learning-ui.js');

class Node {
  constructor(tag) { this.tag = tag; this.children = []; this.className = ''; this.textContent = ''; this.parent = null; this.value = ''; this.name = ''; }
  append(...items) { items.forEach(item => { if (item instanceof Node) item.parent = this; this.children.push(item); }); }
  remove() { if (this.parent) this.parent.children = this.parent.children.filter(child => child !== this); }
  all() { return this.children.flatMap(child => (child instanceof Node ? [child, ...child.all()] : [])); }
  querySelector(selector) {
    const cls = selector.replace(/^\./, '');
    return this.all().find(node => String(node.className).split(/\s+/).includes(cls)) || null;
  }
  text() { return [this.textContent, ...this.children.map(child => (child instanceof Node ? child.text() : String(child)))].join(' '); }
}

function classViewSource() {
  const start = essay.indexOf('async function classView(parent) {');
  // End marker: the pointer comment essay.js keeps where problemView() was; the function moved to essay-problem.js (plan 5-3).
  const end = essay.indexOf("// problemView(parent), the teacher's problem authoring screen, lives in essay-problem.js");
  assert.ok(start > 0 && end > start, 'classView source found');
  return essay.slice(start, end);
}

const stubButton = label => { const node = new Node('button'); node.textContent = label; return node; };

function harness({ rooms, archived, archivedError, grades } = {}) {
  const calls = [], state = { notices: [], confirms: [], classId: '', renders: [], refreshes: 0 };
  const context = vm.createContext({
    console,
    document: { createTextNode: text => text },
    GRADE_OPTIONS: [['1', '초1'], ['2', '초2'], ['3', '초3'], ['4', '초4'], ['5', '초5'], ['6', '초6']],
    classes: rooms,
    isCloudMode: () => false,
    el: (tag, text, attrs) => { const node = new Node(tag); node.textContent = text || ''; Object.assign(node, attrs || {}); return node; },
    add: (parent, ...nodes) => { parent.append(...nodes); return parent; },
    button: (label, action) => { const node = new Node('button'); node.textContent = label; node.action = action; return node; },
    field: (parent, label, name, value, type) => { const node = new Node(type === 'select' ? 'select' : 'input'); node.name = name; node.value = value || ''; node.label = label; parent.append(node); return node; },
    option: (select, value, label) => { select.options = select.options || []; select.options.push([value, label]); },
    foldCard: (parent, title, open) => { const box = new Node('section'); box.title = title; box.className = 'fold-card'; box.open = !!open; parent.append(box); return box; },
    // MENU-M6: classView calls these outer functions; the real ones are tested in test_menu_m6.js / test_z6_coteacher_view.js.
    classManageRequest: null,
    lazyFold: (details, load) => { details.lazy = true; return load(); },
    coteacherReceivedInvites: async () => { calls.push({ route: 'received-invites' }); },
    coteacherClassBody: async (host, room) => { calls.push({ route: 'class-grants', data: { class_id: room.id } }); host.append(stubButton('공동 교사 초대')); },
    coteacherSharedClasses: parent => { if ((rooms || []).some(room => room.owner === false)) { const box = new Node('section'); box.title = '나와 공유된 학급'; box.className = 'card'; parent.append(box); } },
    card: (parent, title) => { const box = new Node('section'); box.title = title; box.className = 'card'; parent.append(box); return box; },
    empty: (parent, message) => { const node = new Node('p'); node.textContent = message; parent.append(node); },
    credentialModal() {}, showCodeCards() {},
    appConfirm: async message => { state.confirms.push(message); return true; },
    notice: message => state.notices.push(message),
    refresh: async () => { state.refreshes += 1; },
    render: async view => { state.renders.push(view); },
    setClassId: id => { state.classId = id; context.classId = id; },
    classId: '',
    api: async (route, data) => {
      calls.push({ route, data });
      if (route === 'archived-classes') { if (archivedError) throw new Error(archivedError); return JSON.parse(JSON.stringify(archived || [])); }
      if (route.startsWith('students')) return [];
      return {};
    },
  });
  vm.runInContext(classViewSource() + '\nthis.classView = classView;', context);
  return { context, calls, state };
}

const plain = value => JSON.parse(JSON.stringify(value));
const own = { id: 'c1', name: '5학년 1반', grade: '5', section: '1', owner: true };

test('classView source: 학급 관리 fold card calls class-update, class-archive, archived-classes', () => {
  const source = classViewSource();
  for (const token of ["'학급 관리'", "api('class-update'", "api('class-archive'", "api('archived-classes')", '학급 정보 저장', '이 학급 보관', "restore:true"]) {
    assert.ok(source.includes(token), token);
  }
  assert.ok(source.includes('보관된 학급이 없습니다.'));
});

test('owner with a selected class gets the card at the end, folded, with all three sections', async () => {
  const { context, state } = harness({ rooms: [own], archived: [{ id: 'old', name: '지난 학급' }] });
  context.classId = 'c1';
  const parent = new Node('div');
  await context.classView(parent);
  const last = parent.children.at(-1);
  assert.equal(last.title, '학급 관리', 'last card is 학급 관리');
  assert.equal(last.className, 'fold-card');
  const labels = last.all().filter(node => node.tag === 'button').map(node => node.textContent);
  assert.deepEqual(labels, ['학급 정보 저장', '공동 교사 초대', '이 학급 보관', '복원']);
  const headings = last.all().filter(node => node.tag === 'h3').map(node => node.textContent);
  assert.deepEqual(headings, ['학급 정보', '공동 교사', '이 학급 보관', '보관된 학급']);
  assert.match(last.text(), /지난 학급/);
  // grade select: 선택 안 함 + 초1~초6 only
  const select = last.all().find(node => node.name === 'manageGrade');
  assert.deepEqual(select.options.map(option => option[0]), ['', '1', '2', '3', '4', '5', '6']);
  assert.ok(!select.options.some(option => /중|고/.test(option[1])), 'no middle or high school choices');
  assert.equal(select.value, '5');
  assert.equal(state.classId, '');
});

test('legacy grade value stays selectable as 지금 값', async () => {
  const { context } = harness({ rooms: [{ ...own, grade: '초5학년' }], archived: [] });
  context.classId = 'c1';
  const parent = new Node('div');
  await context.classView(parent);
  const select = parent.children.at(-1).all().find(node => node.name === 'manageGrade');
  assert.deepEqual(select.options.at(-1), ['초5학년', '초5학년 (지금 값)']);
  assert.equal(select.value, '초5학년');
});

test('save sends class-update then refreshes and notices', async () => {
  const { context, calls, state } = harness({ rooms: [own], archived: [] });
  context.classId = 'c1';
  const parent = new Node('div');
  await context.classView(parent);
  const card = parent.children.at(-1);
  card.all().find(node => node.name === 'manageName').value = '새 이름';
  card.all().find(node => node.name === 'manageGrade').value = '6';
  await card.all().find(node => node.textContent === '학급 정보 저장').action();
  assert.deepEqual(plain(calls.find(call => call.route === 'class-update').data), { class_id: 'c1', name: '새 이름', grade: '6', section: '1' });
  assert.deepEqual(state.renders, ['classes']);
  assert.deepEqual(state.notices, ['학급 정보를 저장했습니다.']);
});

test('archive asks for confirmation, clears the selection and re-renders', async () => {
  const { context, calls, state } = harness({ rooms: [own], archived: [] });
  context.classId = 'c1';
  const parent = new Node('div');
  await context.classView(parent);
  await parent.children.at(-1).all().find(node => node.tag === 'button' && node.textContent === '이 학급 보관').action();
  assert.match(state.confirms[0], /5학년 1반/);
  assert.deepEqual(plain(calls.find(call => call.route === 'class-archive').data), { class_id: 'c1' });
  assert.equal(state.classId, '');
  assert.deepEqual(state.renders, ['classes']);
  assert.deepEqual(state.notices, ['학급을 보관했습니다.']);
});

test('without a selected class the restore button still shows (and restoring selects the class)', async () => {
  const { context, calls, state } = harness({ rooms: [], archived: [{ id: 'old', name: '지난 학급' }] });
  const parent = new Node('div');
  await context.classView(parent);
  assert.equal(parent.children[0].title, '새 학급 만들기');
  const archivedCard = parent.children.find(node => node.title === '보관된 학급');
  assert.ok(archivedCard, 'archived card shown');
  assert.ok(!parent.children.some(node => node.title === '학급 관리'), 'no management card without a class');
  await archivedCard.all().find(node => node.textContent === '복원').action();
  assert.deepEqual(plain(calls.find(call => call.route === 'class-archive').data), { class_id: 'old', restore: true });
  assert.equal(state.classId, 'old');
  assert.deepEqual(state.notices, ['「지난 학급」 학급을 복원했습니다.']);
});

test('without a selected class and nothing archived, nothing extra is added', async () => {
  const { context } = harness({ rooms: [], archived: [] });
  const parent = new Node('div');
  await context.classView(parent);
  assert.deepEqual(parent.children.map(node => node.title), ['새 학급 만들기']);
});

test('co-teacher class has no management card and no archived list request', async () => {
  const { context, calls } = harness({ rooms: [{ ...own, owner: false }], archived: [{ id: 'old', name: '지난 학급' }] });
  context.classId = 'c1';
  const parent = new Node('div');
  await context.classView(parent);
  assert.ok(!parent.children.some(node => node.title === '학급 관리'));
  assert.ok(!calls.some(call => call.route === 'archived-classes'));
  assert.ok(!calls.some(call => call.route === 'class-grants'), 'no co-teacher list request for a shared class');
  assert.equal(parent.children.at(-1).title, '나와 공유된 학급');
  assert.match(parent.text(), /아래 '나와 공유된 학급'에서 확인하세요/);
});

test('a failed archived list shows only its own error; the rest of the card stays', async () => {
  const { context } = harness({ rooms: [own], archivedError: '불러오기 실패' });
  context.classId = 'c1';
  const parent = new Node('div');
  await context.classView(parent);
  const card = parent.children.at(-1);
  assert.match(card.text(), /불러오기 실패/);
  assert.ok(card.all().some(node => node.textContent === '학급 정보 저장'));
});

test('settings screens no longer archive or restore; they open 학급 관리', () => {
  for (const [name, source] of [['cloud-learning-ui', cloudLearning], ['essay-extra', extra]]) {
    assert.ok(!source.includes("'class-archive'"), name + ' has no class-archive call');
    assert.ok(!source.includes("'archived-classes'"), name + ' has no archived-classes call');
    assert.ok(source.includes('학급 관리 열기'), name + ' has the open button');
    assert.ok(source.includes('학급 보관·복원은 우리 반 → 학생 명단·로그인 → 학급 관리에서 합니다.'), name + ' guide line');
    assert.match(source, /render\('classes'\)/);
  }
});
