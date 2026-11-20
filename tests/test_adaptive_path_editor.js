'use strict';
// Checks for the adaptive diagnostic path editor (card BUGFIX-C). Synthetic
// values only; no browser, network or student data.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const file = path.join(__dirname, '..', 'cloud', 'site', 'cloud-adaptive-diagnostics-ui.js');
const source = fs.readFileSync(file, 'utf8');

function fakeNode(tag) {
  const node = {
    tag, children: [], className: '', textContent: '',
    classes: new Set(),
    classList: {add(name) { this.owner.classes.add(name); }},
    append(...items) { this.children.push(...items); },
    replaceChildren(...items) { this.children = items; },
    querySelector() { return null; },
  };
  node.classList.owner = node;
  return node;
}

let context;
function load() {
  context = {
    teacherNavGroups() { return []; }, studentNavGroups() { return []; }, openUtilityPanel() {},
    document: {createElement: fakeNode, head: {append() {}}},
    el(tag, value, props = {}) { const n = fakeNode(tag); if (value != null) n.textContent = value; return Object.assign(n, props); },
    // Same shape as the shared labelled() in essay.js: it returns the label.
    labelled(text, control) { const label = fakeNode('label'); label.textContent = text; label.append(control); return label; },
    classes: [],
  };
  context.globalThis = context;
  vm.runInNewContext(source, context);
  return context.adaptivePathEditor;
}

const editor = load();

function validDraft() {
  const d = editor.emptyDraft();
  d.title = '분수 진단'; d.subject = '수학'; d.grade_band = '초등 3~4학년';
  d.standards.push({id: 's1', code: '4수01-01', body: '분수'});
  d.diagnostic_problem_ids.push('p1');
  return d;
}

test('subject and grade band choices are elementary only', () => {
  assert.deepEqual(Array.from(editor.SUBJECTS),
    ['국어', '수학', '사회', '과학', '영어', '도덕', '실과', '체육', '음악', '미술', '바른 생활', '슬기로운 생활', '즐거운 생활']);
  assert.deepEqual(Array.from(editor.GRADE_BANDS), ['초등 1~2학년', '초등 3~4학년', '초등 5~6학년']);
  assert.ok(!editor.GRADE_BANDS.some(v => /중|고/.test(v)));
});

test('an empty draft lists what is missing in plain Korean', () => {
  const missing = editor.missingItems(editor.emptyDraft());
  assert.equal(missing.length, 4);
  assert.ok(missing.some(m => m.includes('제목')));
  assert.ok(missing.some(m => m.includes('교과')));
  assert.ok(missing.some(m => m.includes('성취기준')));
  assert.ok(missing.some(m => m.includes('진단 문항')));
  assert.deepEqual(Array.from(editor.missingItems(validDraft())), []);
});

test('boundary limits: title 100, standards 20, problems 30, nodes 50', () => {
  const d = validDraft();
  d.title = '가'.repeat(100);
  assert.equal(editor.missingItems(d).length, 0);
  d.title = '가'.repeat(101);
  assert.equal(editor.missingItems(d).length, 1);
  d.title = '제목';
  d.standards = Array.from({length: 21}, (_, i) => ({id: 's' + i, code: 'c' + i, body: ''}));
  assert.ok(editor.missingItems(d).some(m => m.includes('20개')));
  d.standards = d.standards.slice(0, 20);
  d.diagnostic_problem_ids = Array.from({length: 31}, (_, i) => 'p' + i);
  assert.ok(editor.missingItems(d).some(m => m.includes('30개')));
  d.diagnostic_problem_ids = d.diagnostic_problem_ids.slice(0, 30);
  assert.equal(editor.missingItems(d).length, 0);
  d.remedial_nodes = Array.from({length: 51}, () => ({standard_id: 's0', problem_id: 'p0', title: '', reason_template: ''}));
  assert.ok(editor.missingItems(d).some(m => m.includes('50개')));
});

test('a node row needs a linked standard and a problem', () => {
  const d = validDraft();
  d.advanced_nodes.push({standard_id: '', problem_id: '', title: '', reason_template: ''});
  assert.equal(editor.missingItems(d).length, 2);
  d.advanced_nodes[0].standard_id = 's-gone';
  assert.ok(editor.missingItems(d).some(m => m.includes('성취기준')));
  d.advanced_nodes[0].standard_id = 's1'; d.advanced_nodes[0].problem_id = 'p1';
  assert.equal(editor.missingItems(d).length, 0);
});

test('create payload has the server shape and no revision fields', () => {
  const d = validDraft();
  d.title = '  분수 진단  ';
  d.remedial_nodes.push({standard_id: 's1', problem_id: 'p2', title: '', reason_template: ' 쉬운 문항 '});
  const payload = editor.buildPayload(d, '', undefined);
  assert.deepEqual(JSON.parse(JSON.stringify(payload)), {
    title: '분수 진단', subject: '수학', grade_band: '초등 3~4학년', description: '',
    standards: [{id: 's1', code: '4수01-01', body: '분수'}],
    diagnostic_problem_ids: ['p1'],
    remedial_nodes: [{standard_id: 's1', problem_id: 'p2', title: '맞춤 학습 과제', reason_template: '쉬운 문항'}],
    advanced_nodes: [],
  });
  assert.ok(!('path_id' in payload) && !('expected_revision' in payload));
});

test('edit payload carries path_id and the current revision', () => {
  const draft = editor.draftFromDetail({
    id: 'path-1', title: '기존', subject: '일반', grade_band: '공통', description: '설명', revision: 3,
    standards: [{id: 's1', code: 'c1', body: 'b'}], diagnostic_problem_ids: ['p1'],
    remedial_nodes: [], advanced_nodes: [],
  });
  // Values outside the elementary lists are cleared so the teacher must choose again.
  assert.equal(draft.subject, '');
  assert.equal(draft.grade_band, '');
  assert.ok(editor.missingItems(draft).some(m => m.includes('교과')));
  draft.subject = '과학';
  const payload = editor.buildPayload(draft, 'path-1', 3);
  assert.equal(payload.path_id, 'path-1');
  assert.equal(payload.expected_revision, 3);
});

test('wide(labelled()) keeps the control inside the label and adds the class to it', () => {
  const select = {tag: 'select', children: []};
  const label = editor.wide(context.labelled('학급', select));
  assert.equal(label.tag, 'label');
  assert.equal(label.textContent, '학급');
  assert.ok(label.children.includes(select));
  assert.ok(label.classes.has('wide'));
  assert.ok(!/function labelled\(/.test(source), 'the module uses the shared labelled()');
});

test('no el(label, text, control) call that would drop its control remains', () => {
  assert.ok(!/el\(\s*'label'\s*,\s*[^,()]+,\s*[A-Za-z_]\w*Select\b/.test(source));
  assert.ok(!/el\('label',\s*'[^']*',\s*(roomSelect|pathSelect)/.test(source));
});

test('teacher screen offers create/edit buttons and the empty state leads to create', () => {
  assert.ok(source.includes('진단 경로 만들기'));
  assert.ok(source.includes('선택한 경로 수정'));
  assert.ok(source.includes('진단 경로를 만들면 학급에 배정할 수 있습니다.'));
  assert.ok(source.includes("api('adaptive-path-save', payload)"));
  assert.ok(source.includes("'adaptive-path-detail?path_id='"));
  assert.ok(!source.includes('(Teacher Gate)'));
});
