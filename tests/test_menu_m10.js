'use strict';
// MENU-M10: 탐구실 수동 편성 창의 '자리 배치 모둠 가져오기', 게임 문항 세트 화면의 '문제은행에서 만들기'와 돌아가기 띠.
// Fake-DOM VM checks only: no browser, no server, synthetic data.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');
const nl = text => text.split(String.fromCharCode(13, 10)).join(String.fromCharCode(10));
const read = file => nl(fs.readFileSync(path.join(root, file), 'utf8'));
const essay = read('학생용_프로그램/essay.js');
// problemView(parent) (the teacher's problem authoring screen) lives in essay-problem.js, loaded after essay.js (plan 5-3).
const problemScreen = read('학생용_프로그램/essay-problem.js');
const inquiry = read('교사용_프로그램/inquiry.js');
const tick = () => new Promise(resolve => setImmediate(resolve));
const plain = value => JSON.parse(JSON.stringify(value));

class Node {
  constructor(tag) { this.tag = tag; this.children = []; this.className = ''; this._text = ''; this.parent = null; this.attrs = {}; this.dataset = {}; }
  set textContent(value) { this._text = String(value ?? ''); this.children = []; }
  get textContent() { return this._text + this.children.map(c => (c instanceof Node ? c.textContent : String(c))).join(''); }
  append(...items) { items.forEach(item => { if (item instanceof Node) { item.parent = this; this.children.push(item); } else this.children.push(String(item)); }); }
  replaceChildren(...items) { this.children = []; this._text = ''; this.append(...items); }
  remove() { if (this.parent) this.parent.children = this.parent.children.filter(c => c !== this); }
  setAttribute(key, value) { this.attrs[key] = value; }
  all() { return this.children.flatMap(c => (c instanceof Node ? [c, ...c.all()] : [])); }
  button(label) { return this.all().find(n => n.tag === 'button' && n.textContent === label); }
  links() { return this.all().filter(n => n.tag === 'a'); }
}
const el = (tag, text, attrs) => { const n = new Node(tag); if (text !== undefined && text !== null) n.textContent = text; Object.assign(n, attrs || {}); return n; };
const button = (label, action) => Object.assign(new Node('button'), { _text: label, action });

function between(source, a, b) {
  const i = source.indexOf(a), j = source.indexOf(b, i);
  assert.ok(i >= 0 && j > i, a);
  return source.slice(i, j);
}

// ------------------------------------------------------------------ 1. address parsing
const urlViews = between(essay, 'const TEACHER_URL_VIEWS', '// 교사 로그인 뒤 첫 화면을 고를 때');
function parser() {
  const context = vm.createContext({ URLSearchParams, window: { ThinkGrowInquiryTeacher: {} }, Object, Boolean });
  vm.runInContext(urlViews + '\nthis.parse = parseTeacherViewParam; this.views = TEACHER_URL_VIEWS;', context);
  return context;
}

test('1. ?view=problems: from and class_id are kept only in the allowed shape, other arguments stay', () => {
  const { parse } = parser();
  assert.equal(parse('?view=problems').view, 'problems');
  assert.deepEqual(plain(parse('?view=problems&from=game-content&class_id=abc_1')), { view: 'problems', activityId: '', rest: '', from: 'game-content', classId: 'abc_1' });
  assert.equal(parse('?view=problems&from=evil').from, '');
  assert.equal(parse('?view=problems&class_id=../x').classId, '');
  assert.equal(parse('?view=problems&class_id=' + 'a'.repeat(129)).classId, '');
  assert.equal(parse('?view=problems&class_id=' + 'a'.repeat(128)).classId.length, 128);
  assert.equal(parse('?view=problems&from=game-content&class_id=c1&keep=1').rest, '?keep=1');
  assert.equal(parse('?view=unknown'), null);
  assert.deepEqual(plain(parse('?view=inquiry&class_id=c1')), { view: 'inquiry', activityId: '', rest: '?class_id=c1' });
});

// ------------------------------------------------------------------ 2. opening the screen
function opener({ rooms = [{ id: 'c1' }, { id: 'c2' }], locked = false } = {}) {
  const log = { classes: [], opened: [], guides: [] };
  const context = vm.createContext({ URLSearchParams, window: { ThinkGrowInquiryTeacher: {} }, Object, Boolean, Array, classes: rooms, setClassId: id => log.classes.push(id) });
  context.openTeacherView = async (label, view) => { if (locked) log.guides.push(label); else log.opened.push([label, view]); };
  context.openUtilityPanel = async () => { throw new Error('problems is a screen, not a utility'); };
  vm.runInContext(urlViews + '\n' + between(essay, 'async function openRequestedTeacherView(request){', 'async function openUtilityPanel('), context);
  return { context, log };
}

test('2. opening: my class is picked, a foreign class is not, a locked bank shows the guide through openTeacherView', async () => {
  const mine = opener();
  await mine.context.openRequestedTeacherView({ view: 'problems', from: 'game-content', classId: 'c2' });
  assert.deepEqual(mine.log.classes, ['c2']);
  assert.deepEqual(mine.log.opened, [['문제은행·출제', 'problems']]);
  assert.deepEqual(plain(vm.runInContext('gameContentReturn', mine.context)), { classId: 'c2' });
  const foreign = opener();
  await foreign.context.openRequestedTeacherView({ view: 'problems', from: '', classId: 'zzz' });
  assert.deepEqual(foreign.log.classes, []);
  assert.equal(vm.runInContext('gameContentReturn', foreign.context), null);
  const locked = opener({ locked: true });
  await locked.context.openRequestedTeacherView({ view: 'problems', from: 'game-content', classId: 'c1' });
  assert.deepEqual(locked.log.opened, []);
  assert.equal(locked.log.guides.length, 1, 'openTeacherView decides (lock guide)');
  assert.ok(essay.includes("return openTeacherView(target.label, target.screen);"));
});

// ------------------------------------------------------------------ 3. the return strip
function stripHarness({ cloud, value }) {
  const gone = [];
  const context = vm.createContext({ el, add: (p, ...n) => { p.append(...n); return p; }, button, isCloudMode: () => cloud, Array, RegExp, encodeURIComponent });
  context.navigateTo = async href => { gone.push(href); };
  vm.runInContext('let gameContentReturn = ' + JSON.stringify(value) + ';\n'
    // End marker: the pointer comment essay.js keeps where problemView() was; the function moved to essay-problem.js (plan 5-3).
    + between(essay, 'function gameContentReturnUrl(){', "// problemView(parent), the teacher's problem authoring screen, lives in essay-problem.js"), context);
  return { context, gone };
}

test('3. return strip: online and classroom addresses are built by the code, close removes it for good', async () => {
  for (const [cloud, expected] of [[true, '/game-content-teacher.html?class_id=c1'], [false, 'game-content.html?class_id=c1']]) {
    const h = stripHarness({ cloud, value: { classId: 'c1' } });
    const parent = new Node('div');
    h.context.drawGameContentReturnBanner(parent);
    assert.ok(parent.textContent.includes('게임 문항 세트에 쓸 문항을 만드는 중이에요.'));
    assert.ok(String(parent.children[0].className).includes('coteacher-banner'));
    await parent.button('문항 세트로 돌아가기').action();
    assert.deepEqual(h.gone, [expected]);
    assert.equal(vm.runInContext('gameContentReturn', h.context), null);
    const again = new Node('div'); h.context.drawGameContentReturnBanner(again);
    assert.equal(again.children.length, 0);
  }
  const closing = stripHarness({ cloud: true, value: { classId: 'c1' } });
  const parent = new Node('div'); closing.context.drawGameContentReturnBanner(parent);
  await parent.button('닫기').action();
  assert.equal(parent.children.length, 0);
  const again = new Node('div'); closing.context.drawGameContentReturnBanner(again);
  assert.equal(again.children.length, 0);
  const none = stripHarness({ cloud: true, value: null });
  const empty = new Node('div'); none.context.drawGameContentReturnBanner(empty);
  assert.equal(empty.children.length, 0);
  const odd = stripHarness({ cloud: true, value: { classId: '../x' } });
  assert.equal(odd.context.gameContentReturnUrl(), '/game-content-teacher.html');
  assert.ok(problemScreen.includes('drawGameContentReturnBanner(parent);\n  const drafts=await api'));
});

// ------------------------------------------------------------------ 4. game content screens
for (const [name, file, base] of [['online', 'cloud/site/cloud-game-content-teacher.js', '/교사용_프로그램/essay.html?view=problems&from=game-content'], ['classroom PC', '교사용_프로그램/game-content.js', 'essay.html?view=problems&from=game-content']]) {
  test('4. ' + name + ': 문제은행에서 만들기 only when nothing can be used; class value encoded; redraw decides again', () => {
    const source = between(read(file), ' function problemBankLink(', ' function drawSets(');
    const host = new Node('div');
    const context = vm.createContext({ document: { createElement: tag => new Node(tag), createTextNode: text => text }, $: () => host, encodeURIComponent });
    vm.runInContext('let classId="";\n' + source + '\nthis.draw = drawProblems; this.setClass = value => { classId = value; };', context);
    context.draw([]);
    assert.ok(host.textContent.startsWith('이 학급에 사용할 수 있는 내 문항이 없습니다.'));
    assert.equal(host.links().length, 1);
    assert.equal(host.links()[0].textContent, '문제은행에서 만들기');
    assert.equal(host.links()[0].href, base, 'no class_id without a class');
    context.setClass('c 1/2');
    context.draw([{ id: 'p1', title: '서술', subject: '국어', question_type: 'essay', eligible: false, reason: '자동 채점 불가' }]);
    assert.ok(host.textContent.includes('게임에는 자동 채점 문항(선택형·OX·단답형 등)만 쓸 수 있습니다.'));
    assert.equal(host.links().length, 1);
    assert.equal(host.links()[0].href, base + '&class_id=' + encodeURIComponent('c 1/2'));
    context.draw([{ id: 'p1', title: '서술', subject: '국어', question_type: 'essay', eligible: false, reason: 'x' }, { id: 'p2', title: '선택', subject: '국어', question_type: 'choice', eligible: true }]);
    assert.equal(host.links().length, 0, 'at least one usable item: nothing added, and the earlier note is gone');
    assert.ok(!host.textContent.includes('만들기'));
  });
}

// ------------------------------------------------------------------ 5. importing seating groups
const manualSource = between(inquiry, '  let manualClassStudents = [];', '  // Group History & Restore Modal Logic');
const STUDENTS = [1, 2, 3, 4, 5].map(n => ({ id: 's' + n, number: n, name: '학생' + n }));

function modal({ cloud = true, mode = 'normal', seating = { groups: [] }, seatingFails = false, students = STUDENTS, summaryGroups = [] } = {}) {
  const calls = [], saved = [], notices = [];
  const els = {};
  const field = id => (els[id] = els[id] || { hidden: false, value: '4', textContent: '', _l: {} });
  const tbody = { children: [], set innerHTML(_) { this.children = []; }, appendChild(tr) { this.children.push(tr); }, querySelectorAll() { return this.children; } };
  els.manualAssignTbody = tbody;
  els.manualAssignModal = { hidden: true };
  const makeRow = () => {
    const tr = { html: '', attrs: {}, set innerHTML(v) { this.html = v; }, setAttribute(k, v) { this.attrs[k] = v; }, getAttribute(k) { return this.attrs[k]; },
      querySelector(sel) {
        const cls = sel.slice(1);
        const m = this.html.match(new RegExp('<select class="' + cls + '[^"]*"[^>]*>([\\s\\S]*?)</select>'));
        const picked = m && m[1].match(/<option value="([^"]*)"\s+selected>/);
        return { value: picked ? picked[1] : '' };
      } };
    return tr;
  };
  const context = vm.createContext({
    Number, parseInt, Math, String, Array, Map, Set, Promise, encodeURIComponent, console,
    document: { createElement: () => makeRow() },
    $: id => (id === 'manualAssignTbody' ? tbody : id === 'manualAssignModal' ? els.manualAssignModal : field(id)),
    escapeHtml: v => String(v).replace(/[&<>"']/g, ch => '&#' + ch.charCodeAt(0) + ';'),
    notice: m => notices.push(m),
    refreshWorkspaceSummary: async () => {},
    isCloudMode: cloud === 'missing' ? undefined : () => cloud,
    api: async (url, options) => {
      calls.push(url);
      if (url.startsWith('/api/inquiry/class-students')) return students;
      if (url.startsWith('/api/essay/seating-state')) { if (seatingFails) throw new Error('boom'); return seating; }
      if (url === '/api/inquiry/groups-manual') { saved.push(JSON.parse(options.body)); return {}; }
      throw new Error('unexpected ' + url);
    },
  });
  vm.runInContext(`let currentActivityId='act1'; let currentSummary=${JSON.stringify({ activity: { id: 'act1', class_id: 'c 1', mode }, groups: summaryGroups })};\n${manualSource}\nthis.open=openManualAssignModal;this.importSeating=importSeatingGroups;this.save=saveManualAssignment;this.apply=()=>{seatingImport=null;renderManualAssignTable();};`, context);
  const picked = () => tbody.children.map(tr => [tr.attrs['data-student-id'], Number(tr.querySelector('.manual-group-select').value), tr.querySelector('.manual-role-select').value]);
  const labels = () => (tbody.children[0].html.match(/<option value="\d+"[^>]*>([^<]*)<\/option>/g) || []).slice(0, 12);
  return { context, calls, saved, notices, els, field, tbody, picked, labels };
}
const NOTE = h => h.field('manualAssignNotice').textContent;

test('5. the import button shows only online and for a non-jigsaw activity', async () => {
  for (const [options, hidden] of [[{ cloud: true }, false], [{ cloud: false }, true], [{ cloud: true, mode: 'jigsaw' }, true], [{ cloud: 'missing' }, true]]) {
    const h = modal(options);
    await h.context.open();
    assert.equal(h.field('btnImportSeating').hidden, hidden, JSON.stringify(options));
  }
});

test('6. import: used groups only, own group picked, absent students go to the smallest group, notice, save sends the names', async () => {
  const h = modal({ seating: { groups: [{ id: 'g1', name: '햇살', student_ids: ['s1', 's2'] }, { id: 'g0', name: '빈 모둠', student_ids: [] }, { id: 'g2', name: '바람', student_ids: ['s3'] }] }, students: STUDENTS.slice(0, 4) });
  await h.context.open();
  await h.context.importSeating();
  assert.equal(h.field('manualGroupCount').value, 2);
  assert.deepEqual(h.picked(), [['s1', 0, '진행자'], ['s2', 0, '기록자'], ['s3', 1, '진행자'], ['s4', 1, '기록자']]);
  assert.deepEqual(h.labels(), ['<option value="0" selected>햇살</option>', '<option value="1" >바람</option>']);
  assert.equal(NOTE(h), '자리 배치 모둠 2개를 가져왔습니다. 저장하기 전에 확인해 주세요. (자리 배치 모둠에 없던 학생 1명은 인원이 적은 모둠에 넣었습니다.)');
  assert.equal(h.saved.length, 0, 'importing saves nothing');
  await h.context.save();
  assert.deepEqual(plain(h.saved[0]), { activity_id: 'act1', groups: [
    { name: '햇살', members: [{ student_id: 's1', role: '진행자' }, { student_id: 's2', role: '기록자' }] },
    { name: '바람', members: [{ student_id: 's3', role: '진행자' }, { student_id: 's4', role: '기록자' }] }] });
  assert.ok(h.calls.some(c => c === '/api/essay/seating-state?class_id=c%201'));
});

test('6b. without absent students the notice has no extra sentence', async () => {
  const h = modal({ seating: { groups: [{ name: 'A', student_ids: ['s1', 's2', 's3', 's4', 's5'] }] } });
  await h.context.open(); await h.context.importSeating();
  assert.equal(NOTE(h), '자리 배치 모둠 1개를 가져왔습니다. 저장하기 전에 확인해 주세요.');
});

test('7. no groups or a failed read: a sentence and the table stays', async () => {
  for (const [options, sentence] of [
    [{ seating: { groups: [] } }, '자리 배치에 모둠이 없습니다. 우리 반 → 자리 배치에서 모둠을 먼저 만들어 주세요.'],
    [{ seating: { groups: [{ name: 'A', student_ids: [] }] } }, '자리 배치에 모둠이 없습니다. 우리 반 → 자리 배치에서 모둠을 먼저 만들어 주세요.'],
    [{ seating: {} }, '자리 배치에 모둠이 없습니다. 우리 반 → 자리 배치에서 모둠을 먼저 만들어 주세요.'],
    [{ seatingFails: true }, '자리 배치 모둠을 불러오지 못했습니다.']]) {
    const h = modal(options);
    await h.context.open();
    const before = JSON.stringify(h.picked()), count = h.field('manualGroupCount').value;
    await h.context.importSeating();
    assert.equal(NOTE(h), sentence);
    assert.equal(JSON.stringify(h.picked()), before);
    assert.equal(h.field('manualGroupCount').value, count);
  }
});

test('8. after an import, 모둠 선택지 갱신 brings back n모둠 names; opening the window clears the notice', async () => {
  const h = modal({ seating: { groups: [{ name: '햇살', student_ids: ['s1', 's2'] }, { name: '바람', student_ids: ['s3', 's4', 's5'] }] } });
  await h.context.open(); await h.context.importSeating();
  h.context.apply();
  assert.deepEqual(h.labels().map(l => l.replace(/<[^>]*>/g, '')), ['1모둠', '2모둠']);
  await h.context.save();
  assert.deepEqual(h.saved[0].groups.map(g => g.name), ['1모둠', '2모둠']);
  await h.context.open();
  assert.equal(NOTE(h), '');
});

test('9. template and wiring: button id, notice line, listener, inq- prefix', () => {
  assert.ok(inquiry.includes('id="inq-btnImportSeating"'));
  assert.ok(inquiry.includes('id="inq-manualAssignNotice" class="muted inq-small" role="status"'));
  assert.ok(inquiry.includes("$('btnImportSeating')?.addEventListener('click', importSeatingGroups);"));
  assert.ok(inquiry.includes('자리 배치 모둠 가져오기'));
});
