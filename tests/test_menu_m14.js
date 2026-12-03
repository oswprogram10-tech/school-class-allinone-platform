'use strict';
// MENU-M14: the student lesson screen draws quest rows. Fake-DOM VM only; no browser, no server.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');
// studentCoursesView(parent) (the student's courses screen, with itemCard inside) lives in essay-student-courses.js, loaded after essay.js (plan 5-3).
const studentCourses = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-student-courses.js'), 'utf8').split(String.fromCharCode(13, 10)).join('\n');

class Node {
  constructor(tag) { this.tag = tag; this.children = []; this.className = ''; this._text = ''; this.action = null; }
  set textContent(value) { this._text = String(value ?? ''); this.children = []; }
  get textContent() { return this._text + this.children.map(child => (child instanceof Node ? child.textContent : String(child))).join(''); }
  append(...items) { this.children.push(...items); }
  setAttribute() {}
  all() { return this.children.flatMap(child => (child instanceof Node ? [child, ...child.all()] : [])); }
  buttons() { return this.all().filter(n => n.tag === 'button'); }
}
const el = (tag, text, attrs) => { const node = new Node(tag); if (text !== undefined && text !== null) node.textContent = text; Object.assign(node, attrs || {}); return node; };
const button = (label, action) => Object.assign(new Node('button'), { _text: label, action });

function itemCardFn(opened, withOpener = true) {
  const start = studentCourses.indexOf('  function itemCard(item,offering,course){');
  const end = studentCourses.indexOf('  function offeringCard(', start);
  assert.ok(start > 0 && end > start);
  const context = vm.createContext({ el, button, console, parent: null, navigateTo() {}, studentAnswer() {}, stamp: value => String(value),
    inquiryStatusText: () => '', assignmentLine: () => '', attachmentRows() {},
    ...(withOpener ? { openStudentQuest: (classId, materialId) => opened.push([classId, materialId]) } : {}) });
  vm.runInContext(studentCourses.slice(start, end) + '\nthis.itemCard = itemCard;', context);
  return context.itemCard;
}
const offering = { id: 'o1', class_id: 'class_1' };

test('1. quest row shows title, state text and button per status; click opens the quest', () => {
  const opened = [];
  const itemCard = itemCardFn(opened);
  const cases = [['not_started', '아직 하지 않았어요', '퀘스트 열기'], ['in_progress', '하는 중이에요', '이어서 하기'], ['completed', '다 했어요', '다시 보기']];
  for (const [status, text, label] of cases) {
    const row = itemCard({ kind: 'quest', material_id: 'q1', title: '탐험 퀘스트', quest_status: status }, offering, null);
    assert.equal(row.all().find(n => n.tag === 'h4').textContent, '퀘스트 · 탐험 퀘스트');
    assert.ok(row.textContent.includes(text), status);
    assert.deepEqual(row.buttons().map(b => b.textContent), [label]);
    row.buttons()[0].action();
  }
  assert.deepEqual(opened, [['class_1', 'q1'], ['class_1', 'q1'], ['class_1', 'q1']]);
});

test('2. without openStudentQuest there is no button; offline shows the online-only line', () => {
  const row = itemCardFn([], false)({ kind: 'quest', material_id: 'q1', title: '탐험', quest_status: 'completed' }, offering, null);
  assert.equal(row.buttons().length, 0);
  assert.ok(row.textContent.includes('다 했어요'));
  const offline = itemCardFn([])({ kind: 'quest', material_id: 'q1', title: '탐험', offline: 'online_only' }, offering, {});
  assert.equal(offline.buttons().length, 0);
  assert.ok(offline.textContent.includes('오프라인에서는 퀘스트를 열 수 없습니다'));
});

test('3. other kinds keep their rows', () => {
  const itemCard = itemCardFn([]);
  const game = itemCard({ kind: 'game', game_id: 'g1' }, offering, null);
  assert.equal(game.all().find(n => n.tag === 'h4').textContent, '게임 활동 · 게임 활동');
  assert.ok(game.textContent.includes('수업에 연결된 게임 활동입니다.'));
  const material = itemCard({ kind: 'material', code: 'S1', body: '본문' }, offering, null);
  assert.ok(material.textContent.includes('자료 열람은 학습 완료나 성취로 계산하지 않습니다.'));
});
