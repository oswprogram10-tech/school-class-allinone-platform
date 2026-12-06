'use strict';
// Z3 observation input: the shared observationForm in essay.js, its two places (growth timeline card,
// roster manage), and the 교사만 / 학생·보호자 공개 badges on the timeline.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');
const read = file => fs.readFileSync(path.join(root, file), 'utf8');
const essay = read('학생용_프로그램/essay.js');
const stage4 = read('학생용_프로그램/essay-stage4.js');

class Node {
  constructor(tag) { this.tag = tag; this.children = []; this.className = ''; this.textContent = ''; this.value = ''; this.name = ''; this.listeners = {}; this.style = {}; }
  append(...items) { this.children.push(...items); }
  addEventListener(type, fn) { this.listeners[type] = fn; }
  all() { return this.children.flatMap(child => (child instanceof Node ? [child, ...child.all()] : [])); }
}

function formSource() {
  const start = essay.indexOf('let observationFormSeq=0;');
  const end = essay.indexOf('function option(select,value,label)');
  assert.ok(start > 0 && end > start, 'observationForm source found');
  return essay.slice(start, end);
}

function harness() {
  const calls = [], notices = [];
  const context = vm.createContext({
    console,
    el: (tag, text, attrs) => { const node = new Node(tag); if (text !== null && text !== undefined) node.textContent = text; Object.assign(node, attrs || {}); return node; },
    field: (parent, label, name, value, type) => {
      const node = new Node(type === 'textarea' ? 'textarea' : 'input'); node.label = label; node.name = name; node.type = type || 'text'; node.value = value;
      if (type === 'checkbox') node.checked = false;
      parent.append(node); return node;
    },
    button: (label, action) => { const node = new Node('button'); node.textContent = label; node.action = action; return node; },
    notice: message => notices.push(message),
    api: async (route, data) => { calls.push({ route, data: JSON.parse(JSON.stringify(data)) }); return { status: 'created', is_public: data.is_public }; },
  });
  vm.runInContext(formSource() + '\nthis.observationForm = observationForm;', context);
  return { context, calls, notices };
}

const pick = (form, name) => form.all().find(node => node.name.startsWith(name));
const saveButton = form => form.all().find(node => node.tag === 'button');

test('form defaults: private, date is today with max today, 2000-char note', () => {
  const { context } = harness();
  const form = context.observationForm(new Node('div'), { classId: 'c1', studentId: 's1' });
  assert.equal(pick(form, 'observationPublic').checked, false);
  assert.equal(pick(form, 'observationNote').maxLength, 2000);
  assert.equal(pick(form, 'observationStandard').maxLength, 64);
  const date = pick(form, 'observationDate');
  assert.match(date.value, /^\d{4}-\d{2}-\d{2}$/);
  assert.equal(date.max, date.value);
  assert.match(form.all().map(node => node.textContent).join('\n'), /체크하지 않으면 교사만 봅니다/);
});

test('save sends is_public:false by default, then clears note and standard, keeps date', async () => {
  const { context, calls, notices } = harness();
  const saved = [];
  const form = context.observationForm(new Node('div'), { classId: 'c1', studentId: 's1', onSaved: result => saved.push(result) });
  pick(form, 'observationNote').value = ' 토의에서 정리해 말함 ';
  pick(form, 'observationStandard').value = ' [4국01-01] ';
  const dateBefore = pick(form, 'observationDate').value;
  await saveButton(form).action();
  assert.equal(calls.length, 1);
  assert.equal(calls[0].route, 'observation-create');
  assert.deepEqual(calls[0].data, { class_id: 'c1', student_id: 's1', note_text: '토의에서 정리해 말함', observed_at: dateBefore, standard_id: '[4국01-01]', is_public: false });
  assert.equal(pick(form, 'observationNote').value, '');
  assert.equal(pick(form, 'observationStandard').value, '');
  assert.equal(pick(form, 'observationPublic').checked, false);
  assert.equal(pick(form, 'observationDate').value, dateBefore);
  assert.deepEqual(notices, ['관찰 기록을 저장했습니다. 교사만 볼 수 있습니다.']);
  assert.equal(saved.length, 1);
});

test('public check sends is_public:true, empty standard sends null, then public resets to off', async () => {
  const { context, calls, notices } = harness();
  const form = context.observationForm(new Node('div'), { classId: 'c1', studentId: 's1' });
  pick(form, 'observationNote').value = '공개할 기록';
  pick(form, 'observationPublic').checked = true;
  await saveButton(form).action();
  assert.equal(calls[0].data.is_public, true);
  assert.equal(calls[0].data.standard_id, null);
  assert.equal(pick(form, 'observationPublic').checked, false);
  assert.deepEqual(notices, ['관찰 기록을 저장했습니다. 학생·보호자에게 공개됩니다.']);
});

test('no student or empty note: notice only, api not called', async () => {
  const { context, calls, notices } = harness();
  const noStudent = context.observationForm(new Node('div'), { classId: 'c1', studentId: () => '' });
  pick(noStudent, 'observationNote').value = '내용';
  await saveButton(noStudent).action();
  const empty = context.observationForm(new Node('div'), { classId: 'c1', studentId: 's1' });
  pick(empty, 'observationNote').value = '   ';
  await saveButton(empty).action();
  assert.equal(calls.length, 0);
  assert.deepEqual(notices, ['학생을 선택해 주세요.', '관찰 내용을 입력해 주세요.']);
});

test('studentId may be a function read at save time; ids never collide across forms', async () => {
  const { context, calls } = harness();
  let current = 's7';
  const parent = new Node('div');
  const a = context.observationForm(parent, { classId: 'c1', studentId: () => current });
  const b = context.observationForm(parent, { classId: 'c1', studentId: 's2', studentLabel: '2번 가나' });
  const ids = [...a.all(), ...b.all()].map(node => node.id).filter(Boolean);
  assert.equal(new Set(ids).size, ids.length);
  assert.equal(ids.length, 8);
  assert.ok(b.all()[0].textContent.includes('2번 가나 학생 관찰 기록'));
  pick(a, 'observationNote').value = '기록';
  await saveButton(a).action();
  assert.equal(calls[0].data.student_id, 's7');
  current = 's8';
  pick(a, 'observationNote').value = '기록2';
  await saveButton(a).action();
  assert.equal(calls[1].data.student_id, 's8');
});

test('character counter follows the note', () => {
  const { context } = harness();
  const form = context.observationForm(new Node('div'), { classId: 'c1', studentId: 's1' });
  const note = pick(form, 'observationNote');
  note.value = '가나다';
  note.listeners.input();
  assert.ok(form.all().some(node => node.textContent === '3 / 2000'));
});

test('essay-stage4.js: timeline card has the folded writing form and the visibility badges', () => {
  assert.ok(stage4.includes("foldCard(timelineCard, '관찰 기록 쓰기')"));
  assert.ok(stage4.includes('observationForm('));
  assert.ok(stage4.includes('studentId: () => tlStudentPicker.value'));
  assert.ok(stage4.includes('loadTimeline(1)'));
  assert.ok(stage4.includes('if (currentClassId) {'), 'form only with a class');
  assert.ok(stage4.includes("item.source_type === 'observation'"));
  assert.ok(stage4.includes("item.visibility === 'public'"));
  assert.ok(stage4.includes("'학생·보호자 공개'") && stage4.includes("'교사만'"));
  assert.ok(stage4.includes("'성취기준 ' + item.details.standard_id"));
  const pickerAt = stage4.indexOf("'tl_student'"), formAt = stage4.indexOf("foldCard(timelineCard, '관찰 기록 쓰기')"), filterAt = stage4.indexOf('const filterRow');
  assert.ok(pickerAt < formAt && formAt < filterAt, 'form sits between the student picker and the filter row');
});

test('classView roster row: lazy 관찰 기록 쓰기 button after 수정 저장, toggled with hidden', () => {
  // End marker: the pointer comment essay.js keeps where problemView() was; the function moved to essay-problem.js (plan 5-3).
  const start = essay.indexOf('async function classView(parent) {'), end = essay.indexOf("// problemView(parent), the teacher's problem authoring screen, lives in essay-problem.js");
  const source = essay.slice(start, end);
  assert.ok(source.includes("button('관찰 기록 쓰기'"));
  assert.ok(source.indexOf("button('수정 저장'") < source.indexOf("button('관찰 기록 쓰기'"));
  assert.ok(source.includes('observationHolder.hidden=!observationHolder.hidden'));
  assert.ok(source.includes('studentId:s.id') && source.includes('studentLabel:label'));
  assert.ok(source.includes('성장 기록·생기부 → 근거 타임라인에서 볼 수 있습니다.'));
  const clickAt = source.indexOf("button('관찰 기록 쓰기'"), formAt = source.indexOf('observationForm(observationHolder');
  assert.ok(formAt > clickAt, 'form is built inside the click handler');
});
