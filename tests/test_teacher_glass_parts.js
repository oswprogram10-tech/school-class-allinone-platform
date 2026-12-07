'use strict';
// Checks for teacher-glass-parts.js (glisse-style parts H1, H2, H4): the segment lens's remembered slide, the
// student search's matching (names, numbers, initial consonants) and the grading sheet's resting places. The script
// runs in a VM with a fake document that never finishes loading, so only its pure helpers run. No browser, network
// or account; the student names below are made up.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const read = rel => fs.readFileSync(path.join(root, rel), 'utf8').replace(/\r/g, '');
const source = read('학생용_프로그램/teacher-glass-parts.js');
const css = read('학생용_프로그램/teacher-controls.css');
const page = read('교사용_프로그램/essay.html');

function load() {
  const context = {
    console, Math, Map, Set, Event: class { constructor(t) { this.type = t; } },
    document: { readyState: 'loading', addEventListener() {}, body: null, querySelector: () => null },
    matchMedia: () => ({ matches: false, addEventListener() {} }),
    requestAnimationFrame: () => 1, setTimeout: () => 0, setInterval: () => 0, innerWidth: 390, innerHeight: 844,
  };
  context.window = context;
  vm.runInNewContext(source, context, { filename: 'teacher-glass-parts.js' });
  return context.TeacherGlassParts;
}
const GP = load();

test('H2: initial consonants of Hangul names, other characters kept', () => {
  assert.equal(GP.initials('김민수'), 'ㄱㅁㅅ');
  assert.equal(GP.initials('12 합성 나래'), '12 ㅎㅅ ㄴㄹ');
  assert.equal(GP.initials('Kim 다'), 'Kim ㄷ');
  assert.equal(GP.initials(''), '');
});

test('H2: a student is found by part of the name, the number or the initial consonants', () => {
  const s = '12 김민수';
  for (const q of ['', '민수', '김민', '12', '12김', 'ㄱㅁㅅ', 'ㅁㅅ', ' ㄱ ㅁ ']) assert.ok(GP.matches(s, q), q);
  for (const q of ['박', 'ㅂㅁ', '13', 'ㄱㅅㅁ', 'ㄱ민']) assert.ok(!GP.matches(s, q), q);
  assert.ok(GP.matches('3번 Alex Lee', 'alex'), 'Latin letters ignore case');
});

test('H2: only a select labelled 학생 with mostly "번호 이름" options becomes a search box', () => {
  const kids = ['1 가나', '2 다라', '3 마바', '4 사아', '5 자차', '6 카타'];
  assert.ok(GP.isStudentPicker('학생 선택', ['학생을 고르세요', ...kids]));
  assert.ok(GP.isStudentPicker('채점할 학생', kids.map(t => t.replace(' ', '번 '))));
  assert.ok(!GP.isStudentPicker('학생 선택', kids.slice(0, 5)), 'fewer than 6 students');
  assert.ok(!GP.isStudentPicker('과제 선택', kids), 'the label is not about students');
  assert.ok(!GP.isStudentPicker('학생 수준', ['상', '중', '하', '1 가나', '2 다라', '3 마바', '4 사아', '5 자차', '6 카타', '기타', '없음', '모름', '보류', '미정']),
    'mostly other options');
});

test('H4: the sheet rests folded, half or nearly full, and never reaches under the top bar', () => {
  assert.deepEqual({ ...GP.detents(844) }, { peek: 64, half: 422, full: 828 });
  assert.deepEqual({ ...GP.detents(844, 125) }, { peek: 64, half: 422, full: 703 });
  const short = GP.detents(400, 350);
  assert.deepEqual({ ...short }, { peek: 64, half: 64, full: 64 }, 'a very short window still keeps the folded line');
});

test('H4: a let-go sheet settles at the nearest resting place in the direction it was moving', () => {
  assert.equal(GP.settle(100, 0, 844), 'peek');
  assert.equal(GP.settle(400, 0, 844), 'half');
  assert.equal(GP.settle(700, 0, 844), 'full');
  assert.equal(GP.settle(300, 2500, 844), 'full', 'a quick flick up goes to full');
  assert.equal(GP.settle(500, -1500, 844), 'peek', 'a quick flick down folds it');
  assert.equal(GP.settle(690, 0, 844, 125), 'full');
});

test('H1: a redrawn tab row picks the remembered slide up where it had got to', () => {
  const m = { from: { x: 0, y: 0, w: 100, h: 40 }, to: { x: 200, y: 0, w: 60, h: 40 }, at: 1000 };
  assert.deepEqual({ ...GP.slideAt(m, 1000) }, { x: 0, y: 0, w: 100, h: 40 });
  assert.deepEqual({ ...GP.slideAt(m, 1510) }, { x: 200, y: 0, w: 60, h: 40 });
  assert.deepEqual({ ...GP.slideAt(m, 9000) }, { x: 200, y: 0, w: 60, h: 40 });
  const mid = GP.slideAt(m, 1100);
  assert.ok(mid.x > 60 && mid.x < 200, String(mid.x));
  let last = -1;
  for (let t = 1000; t <= 1510; t += 17) { const x = GP.slideAt(m, t).x; assert.ok(x >= last, `${t}: ${x}`); last = x; }
});

test('H5: the teacher page loads the parts after the controls, and only the teacher page does', () => {
  assert.match(page, /<script defer src="\/학생용_프로그램\/teacher-glass-parts\.js"><\/script>/);
  assert.ok(page.indexOf('teacher-glass-parts.js') > page.indexOf('teacher-controls.js'));
  for (const other of ['학생용_프로그램/essay.html', '학부모용_프로그램/essay.html']) {
    const file = path.join(root, other);
    if (fs.existsSync(file)) assert.ok(!read(other).includes('teacher-glass-parts'), other);
  }
  assert.match(source, /if \(!teacher\(\)\) return false;/, 'it does nothing outside the teacher page');
  assert.match(source, /github\.com\/0kzh\/glisse, MIT/);
});

test('H5: the stylesheet has the parts, the sheet keeps the workspace blur off its own containing block', () => {
  for (const part of ['.tc-seg-lens', '.tc-combo', '.tc-step', '.tc-sheet-handle', '.tc-sheet-on #workspace::before']) {
    assert.ok(css.includes(part), part);
  }
  assert.match(css, /\.tc-combo-native/);
});
