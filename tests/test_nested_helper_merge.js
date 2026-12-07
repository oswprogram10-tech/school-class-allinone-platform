// Behavior record for the helpers merged out of nested functions: essay.js date/time padding and
// teacher-calendar.js dateOfKey (via keyboard moves). Synthetic data only; no network.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const ESSAY_PATH = path.join(__dirname, '../학생용_프로그램/essay.js');
const CALENDAR_PATH = path.join(__dirname, '../학생용_프로그램/teacher-calendar.js');
const essaySource = fs.readFileSync(ESSAY_PATH, 'utf8');
const calendarSource = fs.readFileSync(CALENDAR_PATH, 'utf8');
const count = (text, needle) => text.split(needle).length - 1;

class Element {
  constructor(tag) {
    this.tagName = tag.toUpperCase();
    this.children = [];
    this.value = '';
    this._text = '';
    this.disabled = false;
    this.dataset = {};
    this.style = {};
    this.hidden = false;
    this.className = '';
    const classes = new Set();
    this.classList = {
      add: value => classes.add(value),
      remove: value => classes.delete(value),
      contains: value => classes.has(value),
      toggle: (value, on) => on ? classes.add(value) : classes.delete(value),
    };
  }
  set textContent(value) { this._text = String(value ?? ''); this.children = []; }
  get textContent() { return this._text + this.children.map(node => node instanceof Element ? node.textContent : String(node ?? '')).join(''); }
  append(...nodes) { nodes.forEach(node => { if (node && typeof node === 'object') node.parentElement = this; this.children.push(node); }); }
  replaceChildren(...nodes) { this.children = []; this.append(...nodes); }
  setAttribute(name, value) { this[name] = value; }
  getAttribute(name) { return this[name]; }
  focus() {}
  querySelector() { return null; }
}

function essayContext() {
  const elements = {};
  for (const id of ['workspace', 'notice', 'auth', 'identity', 'logout', 'login-form', 'register-form', 'recovery-form']) {
    elements[id] = new Element('div');
    elements[id].append(new Element('button'));
  }
  const context = vm.createContext({
    console,
    document: {
      body: { dataset: { role: 'teacher' }, classList: { add() {}, remove() {}, toggle() {} }, append() {} },
      getElementById: id => elements[id] || null,
      createElement: tag => new Element(tag),
      createTextNode: text => { const node = new Element('span'); node.textContent = text; return node; },
      querySelector: () => null,
    },
    window: { THINK_GROW_CLOUD: false, addEventListener() {}, removeEventListener() {}, location: { assign() {}, reload() {} } },
    location: { search: '', reload() {}, assign() {} },
    confirm: () => true,
    appConfirm: async () => true,
    appAlert() {},
    appPrompt: async (_message, options) => options?.value ?? '',
    crypto: { randomUUID: () => 'test-uuid' },
    setTimeout: () => 0,
    clearTimeout() {},
    setInterval: () => 0,
    clearInterval() {},
    FormData: class { constructor() {} },
    fetch: async () => ({ ok: false, status: 404, json: async () => ({ error: 'not found' }) }),
  });
  vm.runInContext(essaySource, context);
  return context;
}

test('weeklyCalendarDayKey zero-pads month and day', () => {
  const ctx = essayContext();
  assert.equal(vm.runInContext('weeklyCalendarDayKey(new Date(2026,0,5))', ctx), '2026-01-05');
  assert.equal(vm.runInContext('weeklyCalendarDayKey(new Date(2026,10,25))', ctx), '2026-11-25');
  assert.equal(vm.runInContext('weeklyCalendarDayKey(new Date(2026,11,31))', ctx), '2026-12-31');
});

test('weeklyCalendarTime zero-pads hours and minutes', () => {
  const ctx = essayContext();
  assert.equal(vm.runInContext('weeklyCalendarTime(new Date(2026,0,5,9,5))', ctx), '09:05');
  assert.equal(vm.runInContext('weeklyCalendarTime(new Date(2026,0,5,0,0))', ctx), '00:00');
  assert.equal(vm.runInContext('weeklyCalendarTime(new Date(2026,0,5,23,59))', ctx), '23:59');
});

class Node {
  constructor(tag) {
    this.tagName = tag;
    this.children = [];
    this.className = '';
    this.attrs = {};
    this.dataset = {};
    this._text = '';
    this.focused = false;
    const set = new Set();
    this.classList = { add: value => set.add(value), contains: value => set.has(value) };
  }
  set textContent(value) { this._text = String(value); this.children = []; }
  get textContent() { return this._text + this.children.map(node => node.textContent).join(''); }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = nodes; }
  setAttribute(name, value) { this.attrs[name] = String(value); }
  getAttribute(name) { return this.attrs[name]; }
  closest() { return this; }
  focus() { this.focused = true; }
}
function fakeEl(tag, value, props) {
  const node = new Node(tag);
  if (value !== undefined && value !== null) node.textContent = value;
  return Object.assign(node, props || {});
}
function walk(node, list = []) { list.push(node); node.children.forEach(child => walk(child, list)); return list; }

const cal = require(CALENDAR_PATH);
const dateParts = date => [date.getFullYear(), date.getMonth() + 1, date.getDate()];

function mount(kind, options) {
  const host = new Node('div');
  cal[kind](host, { el: fakeEl, today: new Date(2026, 5, 1), ...options });
  const all = walk(host);
  const handler = all.find(node => typeof node.onkeydown === 'function').onkeydown;
  const cellClass = kind === 'renderMonth' ? 'tcal-day' : 'tcal-yday';
  const cells = all.filter(node => node.className === cellClass);
  const cell = key => cells.find(node => node.dataset.date === key);
  const press = (key, target) => handler({ key, target, preventDefault() {} });
  return { cell, press };
}

function monthKeyTest(from, key, expected) {
  test('month view ' + key + ' from ' + from + ' moves to ' + expected, () => {
    const view = mount('renderMonth', { year: 2026, month: 5, selectedKey: from });
    view.press(key, view.cell(from));
    assert.equal(view.cell(expected).attrs.tabindex, '0');
    assert.equal(view.cell(expected).focused, true);
    assert.equal(view.cell(from).attrs.tabindex, '-1');
  });
}
monthKeyTest('2026-06-15', 'ArrowRight', '2026-06-16');
monthKeyTest('2026-06-15', 'ArrowLeft', '2026-06-14');
monthKeyTest('2026-06-15', 'ArrowUp', '2026-06-08');
monthKeyTest('2026-06-15', 'ArrowDown', '2026-06-22');
monthKeyTest('2026-06-17', 'Home', '2026-06-15');
monthKeyTest('2026-06-17', 'End', '2026-06-21');

test('month view hands off to onMoveMonth outside the month', () => {
  const moves = [];
  const view = mount('renderMonth', { year: 2026, month: 5, selectedKey: '2026-06-01', onMoveMonth: date => moves.push(dateParts(date)) });
  view.press('ArrowLeft', view.cell('2026-06-01'));
  assert.deepEqual(moves, [[2026, 5, 31]]);
  const view2 = mount('renderMonth', { year: 2026, month: 5, selectedKey: '2026-06-15', onMoveMonth: date => moves.push(dateParts(date)) });
  view2.press('PageDown', view2.cell('2026-06-15'));
  assert.deepEqual(moves, [[2026, 5, 31], [2026, 7, 15]]);
});

test('year view moves to the next day and focuses it', () => {
  const view = mount('renderYear', { schoolYear: 2026 });
  view.press('ArrowRight', view.cell('2026-06-10'));
  assert.equal(view.cell('2026-06-11').attrs.tabindex, '0');
  assert.equal(view.cell('2026-06-11').focused, true);
  assert.equal(view.cell('2026-06-01').attrs.tabindex, '-1');
});

test('year view clips Home and End to the month', () => {
  const view = mount('renderYear', { schoolYear: 2026 });
  view.press('Home', view.cell('2026-07-01'));
  assert.equal(view.cell('2026-07-01').attrs.tabindex, '0');
  assert.equal(view.cell('2026-06-29').attrs.tabindex, '-1');
  view.press('End', view.cell('2026-06-30'));
  assert.equal(view.cell('2026-06-30').attrs.tabindex, '0');
  assert.equal(view.cell('2026-06-30').focused, true);
  assert.equal(view.cell('2026-07-05').attrs.tabindex, '-1');
  view.press('Home', view.cell('2026-06-17'));
  assert.equal(view.cell('2026-06-15').attrs.tabindex, '0');
  view.press('End', view.cell('2026-06-17'));
  assert.equal(view.cell('2026-06-21').attrs.tabindex, '0');
});

test('year view hands off to onMoveYear before the first day of the school year', () => {
  const moves = [];
  const view = mount('renderYear', { schoolYear: 2026, onMoveYear: (step, date) => moves.push([step, ...dateParts(date)]) });
  view.press('ArrowLeft', view.cell('2026-03-01'));
  assert.deepEqual(moves, [[-1, 2026, 2, 28]]);
});

test('keys on a target without a date do nothing', () => {
  const moves = [];
  const opts = { onMoveMonth: () => moves.push('m'), onMoveYear: () => moves.push('y'), onSelectDay: () => moves.push('s'), onOpenDay: () => moves.push('o') };
  const month = mount('renderMonth', { year: 2026, month: 5, ...opts });
  const year = mount('renderYear', { schoolYear: 2026, ...opts });
  for (const view of [month, year]) {
    for (const date of ['x', '']) {
      const target = { dataset: { date }, closest() { return this; } };
      for (const key of ['ArrowRight', 'Home', 'PageDown', 'Enter']) assert.doesNotThrow(() => view.press(key, target));
    }
  }
  assert.deepEqual(moves, []);
});

test('essay.js defines weeklyCalendarPad once', () => {
  assert.equal(count(essaySource, 'function weeklyCalendarPad('), 1);
});

test('essay.js has one padStart(2) of the value helper', () => {
  assert.equal(count(essaySource, "String(value).padStart(2, '0')"), 1);
});

test('teacher-calendar.js defines dateOfKey once', () => {
  assert.equal(count(calendarSource, 'function dateOfKey('), 1);
});

test('the differently written pad (essay.js, now in essay-weekly-calendar.js) is left alone', () => {
  // weeklyCalendarView() moved out of essay.js byte for byte into essay-weekly-calendar.js (plan 5-3), pad included.
  const weekly = fs.readFileSync(path.join(__dirname, '../학생용_프로그램/essay-weekly-calendar.js'), 'utf8');
  const pad = "const pad = number => String(number).padStart(2,'0');";
  assert.equal(count(essaySource, pad), 0);
  assert.equal(count(weekly, pad), 1);
});
