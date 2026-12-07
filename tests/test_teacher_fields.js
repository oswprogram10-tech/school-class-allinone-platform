'use strict';
// Checks for teacher-fields.js (K1 "/" finds the search box, K2 × clears a one-line field). The script runs in a VM
// with a fake document that never finishes loading, so only its pure helpers run. No browser, network or account.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const read = rel => fs.readFileSync(path.join(root, rel), 'utf8').replace(/\r/g, '');
const source = read('학생용_프로그램/teacher-fields.js');
const css = read('학생용_프로그램/teacher-controls.css');
const page = read('교사용_프로그램/essay.html');

const fakeNode = () => ({ style: {}, classList: { toggle() {}, add() {}, remove() {} }, setAttribute() {}, removeAttribute() {}, addEventListener() {}, remove() {} });
function load() {
  const context = {
    console, Set, Event: class { constructor(t) { this.type = t; } },
    document: { readyState: 'loading', addEventListener() {}, body: null, createElement: fakeNode },
    requestAnimationFrame: () => 1, setTimeout: () => 0, clearTimeout() {},
  };
  context.window = context;
  vm.runInNewContext(source, context, { filename: 'teacher-fields.js' });
  return context.TeacherFields;
}
const TF = load();

/** A fake <input>/<textarea>: `inside` lists the selectors it sits in. */
function field({ tag = 'INPUT', type = 'text', label = '', placeholder = '', aria = '', role = '', inside = [], readOnly = false, disabled = false } = {}) {
  const attrs = { type, placeholder, 'aria-label': aria, role };
  return {
    tagName: tag, readOnly, disabled,
    labels: label ? [{ textContent: label }] : [],
    getAttribute: n => (attrs[n] === '' && n !== 'type' ? null : attrs[n]),
    closest: sel => (sel.split(',').some(s => inside.includes(s.trim())) ? {} : null),
  };
}

test('K2: one-line word fields get the ×; numbers, dates, long writing and the student box do not', () => {
  for (const f of [field({ label: '과제 제목' }), field({ type: 'search' }), field({ type: 'email' }), field({ type: '' })]) assert.ok(TF.isClearable(f));
  for (const f of [
    field({ type: 'number' }), field({ type: 'date' }), field({ type: 'password' }), field({ type: 'checkbox' }),
    field({ tag: 'TEXTAREA', type: undefined }), field({ readOnly: true }), field({ disabled: true }),
    field({ inside: ['.tc-combo'] }), field({ inside: ['[data-no-clear]'] }),
  ]) assert.ok(!TF.isClearable(f), JSON.stringify(f.getAttribute('type')));
});

test('K1: "/" goes to a search box: by type, by a name with 검색 or 찾기, or the student search box', () => {
  assert.ok(TF.isSearchBox(field({ label: '제목·교과·학년·단원 검색' })));
  assert.ok(TF.isSearchBox(field({ label: '문제 찾기 (제목·교과·학년)' })));
  assert.ok(TF.isSearchBox(field({ placeholder: '이름으로 찾아 보기' })));
  assert.ok(TF.isSearchBox(field({ type: 'search' })));
  assert.ok(TF.isSearchBox(field({ role: 'combobox', inside: ['.tc-combo'] })));
  assert.ok(!TF.isSearchBox(field({ label: '과제 제목' })));
  assert.ok(!TF.isSearchBox(field({ tag: 'TEXTAREA', label: '공유 설명 (마켓플레이스 검색용)' })), 'long writing is not a search box');
  assert.ok(!TF.isSearchBox(field({ type: 'number', label: '검색 개수' })));
  assert.ok(!TF.isSearchBox(field({ label: '검색어', disabled: true })));
});

test('K1: "/" is left alone while typing, with a modifier key or while Hangul is being composed', () => {
  const at = inField => ({ closest: () => (inField ? {} : null) });
  const key = (o = {}) => ({ ctrlKey: false, metaKey: false, altKey: false, isComposing: false, ...o });
  assert.equal(TF.typing(at(false), key()), false);
  assert.equal(TF.typing(at(true), key()), true);
  assert.equal(TF.typing(at(false), key({ ctrlKey: true })), true);
  assert.equal(TF.typing(at(false), key({ isComposing: true })), true);
  assert.equal(TF.typing(null, key()), false);
});

test('K5: the teacher page loads it after the glass parts, only the teacher page, and the marks keep out of the way', () => {
  assert.match(page, /<script defer src="\/학생용_프로그램\/teacher-fields\.js"><\/script>/);
  assert.ok(page.indexOf('teacher-fields.js') > page.indexOf('teacher-glass-parts.js'));
  for (const other of ['학생용_프로그램/essay.html', '학부모용_프로그램/essay.html']) {
    const file = path.join(root, other);
    if (fs.existsSync(file)) assert.ok(!read(other).includes('teacher-fields'), other);
  }
  assert.match(source, /if \(!teacher\(\)\) return false;/);
  // the marks go after the field's label, so the label's words (the field's name) stay the same
  assert.match(source, /const anchor = field\.closest\('label'\) \|\| field;/);
  // clearing is done like typing (browser undo works); the page's own code hears an input event
  assert.match(source, /document\.execCommand\('delete'\)/);
  assert.match(source, /undoTimer = setTimeout\(\(\) => \{ undo = null; syncClear\(\); \}, 5000\);/);
  assert.match(source, /github\.com\/0kzh\/glisse, MIT/);
  // the × is not a menu item for the long-press menu, and no "/" mark on touch screens
  assert.match(read('학생용_프로그램/teacher-controls.js'), /\.tc-sheet-handle, \.tc-clear'/);
  assert.match(css, /@media \(hover: none\) and \(pointer: coarse\) \{\n  body\[data-role="teacher"\] \.tc-slash \{ display: none !important; \}/);
  assert.match(css, /input\.tc-clearing \{ padding-inline-end: 42px !important; \}/);
});
