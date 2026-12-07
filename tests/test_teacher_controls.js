'use strict';
// Checks for teacher-controls.js / teacher-controls.css (glisse-style controls G1–G4). The script runs in a VM
// with a fake document that never finishes loading, so only its pure helpers run. No browser, network or account.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const read = rel => fs.readFileSync(path.join(root, rel), 'utf8').replace(/\r/g, '');
const source = read('학생용_프로그램/teacher-controls.js');
const css = read('학생용_프로그램/teacher-controls.css');
const page = read('교사용_프로그램/essay.html');

function load() {
  const context = {
    console, Math, JSON, Set, WeakMap, Map, Event: class { constructor(t) { this.type = t; } },
    document: { readyState: 'loading', addEventListener() {}, body: null },
    matchMedia: () => ({ matches: false }),
    performance: { now: () => 0 }, requestAnimationFrame: () => 1, setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0,
    innerWidth: 1280, innerHeight: 720,
  };
  context.window = context;
  vm.runInNewContext(source, context, { filename: 'teacher-controls.js' });
  return context.TeacherControls;
}
const TC = load();

test('G2: settings become switches, confirmations stay checkboxes', () => {
  for (const text of ['마감 후 제출 허용', '재제출 후 새로 채점', '학생에게 힌트 공개', '흑백 고대비 모드', '학생·보호자에게 공개', '내용을 고치면 학생이 다시 확인하게 하기']) {
    assert.equal(TC.isConfirmation(text), false, text);
  }
  for (const text of ['개인정보 처리 내용을 확인했습니다', '보호자 동의를 받았음을 확인합니다', '공동 담임 초대를 승인했습니다', '위 내용에 동의합니다.']) {
    assert.equal(TC.isConfirmation(text), true, text);
  }
});

test('G4: destructive actions are told apart by class or wording', () => {
  assert.equal(TC.isDestructive('과제 삭제', 'secondary'), true);
  assert.equal(TC.isDestructive('결과 공개 철회', ''), true);
  assert.equal(TC.isDestructive('내보내기', 'secondary danger-action'), true);
  assert.equal(TC.isDestructive('제출 현황·채점', 'secondary'), false);
  assert.equal(TC.isDestructive('배포 확정', 'button-primary'), false);
});

test('G3: only small whole-number ranges get a slider', () => {
  const num = (min, max, step = '1') => ({ type: 'number', min, max, step });
  assert.deepEqual({ ...TC.sliderRange(num('0', '5')) }, { min: 0, max: 5, step: 1 });
  assert.deepEqual({ ...TC.sliderRange(num('0', '20', '')) }, { min: 0, max: 20, step: 1 });
  assert.equal(TC.sliderRange(num('0', '100')), null, 'too wide a range to drag point by point');
  assert.equal(TC.sliderRange(num('0', '5', '0.5')), null, 'half points stay typed');
  assert.equal(TC.sliderRange(num('', '5')), null);
  assert.equal(TC.sliderRange({ type: 'text', min: '0', max: '5', step: '1' }), null);
  const r = { min: 0, max: 4, step: 1 };
  assert.equal(TC.fraction('', r), 0);
  assert.equal(TC.fraction('2', r), 0.5);
  assert.equal(TC.fraction('9', r), 1);
});

function fakeButton(text, { cls = '', aria = null, disabled = false, hidden = false } = {}) {
  return {
    textContent: text, className: cls, disabled, hidden,
    getAttribute: k => (k === 'aria-label' ? aria : null),
    getClientRects: () => (hidden ? [] : [{}]),
    closest: () => null, matches: () => false,
  };
}

test('H3: the −/+ buttons move one step and stay inside the range', () => {
  const r = { min: 0, max: 5, step: 1 };
  assert.equal(TC.stepValue('3', r, 1), 4);
  assert.equal(TC.stepValue('3', r, -1), 2);
  assert.equal(TC.stepValue('5', r, 1), 5);
  assert.equal(TC.stepValue('0', r, -1), 0);
  assert.equal(TC.stepValue('', r, 1), 1, 'an empty field starts one above the bottom');
  assert.equal(TC.stepValue('', r, -1), 0);
  assert.equal(TC.stepValue('10', r, 1), 5, 'a value already over the top is brought back');
  assert.equal(TC.stepValue('4', { min: 0, max: 10, step: 2 }, 1), 6);
});

test('G4: the menu lists a row\'s visible buttons once each, in order, with their state', () => {
  const row = {
    querySelectorAll: () => [
      fakeButton('  제출 현황·채점 '), fakeButton('결과 공개', { disabled: true }), fakeButton('제출 현황·채점'),
      fakeButton('숨김', { hidden: true }), fakeButton('✕', { aria: '태그 제거' }), fakeButton('삭제', { cls: 'secondary danger-action' }),
    ],
  };
  const got = JSON.parse(JSON.stringify(TC.collectActions(row).map(a => [a.label, a.disabled, a.danger])));
  assert.deepEqual(got, [['제출 현황·채점', false, false], ['결과 공개', true, false], ['태그 제거', false, true], ['삭제', false, true]]);
});

test('G4: buttons inside a folded section are left out of the menu', () => {
  const folded = { open: false, parentElement: null };
  const inFold = { ...fakeButton('배포 확정'), closest: s => (s === 'details' ? folded : null) };
  const openSec = { open: true, parentElement: null };
  const inOpen = { ...fakeButton('배포 임시 저장'), closest: s => (s === 'details' ? openSec : null) };
  const got = TC.collectActions({ querySelectorAll: () => [inFold, inOpen] }).map(a => a.label);
  assert.deepEqual([...got], ['배포 임시 저장']);
});

test('G4: fields, links and the switch keep the browser\'s own menu', () => {
  const at = sel => ({ closest: s => (s.includes(sel) ? {} : null) });
  for (const sel of ['input', 'textarea', 'a[href]', '.tg-switch']) assert.equal(TC.menuTarget(at(sel)), null, sel);
  assert.equal(TC.menuTarget(null), null);
});

test('G5: the teacher page loads the stylesheet and script after the glass lens', () => {
  assert.ok(page.indexOf('teacher-controls.css') > page.indexOf('teacher-sidebar.css'));
  assert.ok(page.indexOf('<script defer src="/학생용_프로그램/teacher-controls.js"></script>') > page.indexOf('teacher-glass-lens.js'));
  for (const other of ['학생용_프로그램/essay.html', '학부모용_프로그램/essay.html']) {
    const file = path.join(root, other);
    if (fs.existsSync(file)) assert.ok(!read(other).includes('teacher-controls'), other);
  }
  const lens = read('학생용_프로그램/teacher-glass-lens.js');
  assert.match(lens, /attach, detach/, 'the held thumbs can borrow the lens');
});

test('G5: every rule is teacher-scoped and the glass gives way to reduced motion, transparency and high contrast', () => {
  const plain = css.replace(/\/\*[\s\S]*?\*\//g, '');
  const selectors = [];
  const re = /([^{}]+)\{/g;
  const rules = plain.replace(/@[^{;]+\{/g, '{');   // at-rule preludes are not selectors
  let m;
  while ((m = re.exec(rules))) {
    const sel = m[1].trim();
    if (!sel || /^(from|to|\d+%)$/.test(sel)) continue;
    sel.split(/,(?![^(]*\))/).forEach(s => selectors.push(s.trim()));
  }
  assert.ok(selectors.length > 40);
  for (const s of selectors) assert.ok(s.startsWith('body[data-role="teacher"]'), s);
  assert.match(plain, /@media \(prefers-reduced-motion: reduce\)/);
  assert.match(plain, /@media \(prefers-reduced-transparency: reduce\), \(prefers-contrast: more\)/);
  assert.match(plain, /body\[data-role="teacher"\]\.theme-high-contrast \.tc-menu \{ background: #000;/);
  // linear() curves only inside @supports, so an older browser keeps the cubic-bezier fallback
  const outside = plain.replace(/@supports[^{]*\{[\s\S]*?\n\}\n/, '');
  assert.ok(!/linear\(0,/.test(outside));
});
