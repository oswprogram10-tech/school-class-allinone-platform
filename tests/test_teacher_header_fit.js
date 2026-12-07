'use strict';
// Checks for teacher-header-fit.js: when the teacher menu bar is wider than its grid column, the header first hides
// "교사 배움터" (.thdr-tight) and then puts the menu on its own row (.thdr-wrap), so "설정" no longer slides under
// the student QR button. The script runs in a VM with fake elements; no browser, network or account.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const read = rel => fs.readFileSync(path.join(root, rel), 'utf8').replace(/\r/g, '');
const source = read('학생용_프로그램/teacher-header-fit.js');
const css = read('학생용_프로그램/essay.css');
const page = read('교사용_프로그램/essay.html');

/** A header whose menu needs `need` px; each step gives it more room. `row` = the menu already has its own row. */
function setup({ need, room = 564, tightGain = 72, row = false }) {
  const names = new Set();
  const header = {
    isConnected: true,
    classList: { add: n => names.add(n), remove: n => names.delete(n), contains: n => names.has(n) },
    querySelector: s => (s === '#primary-nav' ? nav : null),
  };
  const nav = {
    isConnected: true,
    getClientRects: () => [{}],
    get scrollWidth() { return need; },
    get clientWidth() { return names.has('thdr-wrap') ? 1100 : names.has('thdr-tight') ? room + tightGain : room; },
    _row: () => row || names.has('thdr-wrap'),
  };
  const context = {
    console, Promise,
    document: { readyState: 'loading', addEventListener() {}, querySelector: s => (s === '.app-header .header-inner' ? header : null), body: null },
    getComputedStyle: el => ({ gridRowStart: el._row && el._row() ? '2' : 'auto' }),
    requestAnimationFrame: () => 1,
  };
  context.window = context;
  vm.runInNewContext(source, context, { filename: 'teacher-header-fit.js' });
  return { fit: context.TeacherHeaderFit.fit, names };
}

test('a menu that fits is left alone', () => {
  const { fit, names } = setup({ need: 540 });
  assert.equal(fit(), '');
  assert.equal(names.size, 0);
});

test('a little too wide: only "교사 배움터" is hidden (the 1280px work screen case)', () => {
  const { fit, names } = setup({ need: 601 });
  assert.equal(fit(), 'thdr-tight');
  assert.deepEqual([...names], ['thdr-tight']);
});

test('still too wide: the menu goes to its own row', () => {
  const { fit, names } = setup({ need: 601, room: 516, tightGain: 40 });
  assert.equal(fit(), 'thdr-wrap');
  assert.ok(names.has('thdr-wrap'));
});

test('a menu already on its own row (1100px and below, the phone strip) is not touched', () => {
  const { fit, names } = setup({ need: 900, room: 346, row: true });
  assert.equal(fit(), '');
  assert.equal(names.size, 0);
});

test('fit() starts from scratch each time, so a wider window takes the steps back', () => {
  const s = setup({ need: 601 });
  s.fit();
  assert.ok(s.names.has('thdr-tight'));
  const wide = setup({ need: 540 });
  wide.names.add('thdr-tight'); wide.names.add('thdr-wrap');
  assert.equal(wide.fit(), '');
  assert.equal(wide.names.size, 0);
});

test('the page loads it and essay.css has both steps next to the 1100px teacher rule', () => {
  assert.match(page, /<script defer src="\/학생용_프로그램\/teacher-header-fit\.js"><\/script>/);
  assert.ok(page.indexOf('teacher-header-fit.js') > page.indexOf('teacher-nav-morph.js'));
  for (const rule of [
    ':where(body[data-role="teacher"]) .header-inner.thdr-tight .brand-context { display: none; }',
    ':where(body[data-role="teacher"]) .header-inner.thdr-wrap .primary-nav { grid-column: 1 / -1; grid-row: 2;',
    ':where(body[data-role="teacher"]) .header-inner.thdr-wrap .header-user { grid-column: 2; grid-row: 1; }',
  ]) assert.ok(css.includes(rule), rule);
  const at = css.indexOf('.header-inner.thdr-tight');
  assert.ok(at > css.indexOf('/* End of TGLASS */') && at < css.indexOf('/* Z4:'), 'outside the guarded sections');
});
