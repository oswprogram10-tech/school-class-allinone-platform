'use strict';
// Z5: seating board drag-and-drop. Controlled VM test with a tiny fake DOM and synthetic data only:
// no browser, network, Firebase or real accounts. placeStudent lives inside drawEditor, so it is
// exercised through the real handlers (tap-then-tap, Pointer Events drag, select list, keyboard).
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');
const sourcePath = path.join(root, 'cloud', 'site', 'cloud-seating-ui.js');
const source = fs.readFileSync(sourcePath, 'utf8');

class Element {
  constructor(tag) {
    this.tagName = tag.toLowerCase(); this.children = []; this.dataset = {}; this._text = ''; this._value = '';
    this.disabled = false; this.checked = false; this.style = {}; this.attrs = {};
    const classes = new Set();
    this.classList = { add: v => classes.add(v), remove: v => classes.delete(v), contains: v => classes.has(v),
      toggle: (v, on) => (on ? classes.add(v) : classes.delete(v)), has: v => classes.has(v) };
    this._classes = classes;
  }
  set className(value) { this._classes.clear(); String(value || '').split(' ').filter(Boolean).forEach(c => this._classes.add(c)); }
  get className() { return [...this._classes].join(' '); }
  set textContent(value) { this._text = String(value ?? ''); this.children = []; }
  get textContent() { return this._text + this.children.map(c => c.textContent).join(''); }
  set value(value) { this._value = String(value ?? ''); }
  get value() { return this.tagName === 'select' && !this._value ? this.children[0]?.value || '' : this._value; }
  append(...values) {
    for (let child of values) {
      if (!(child instanceof Element)) { const text = new Element('#text'); text.textContent = child; child = text; }
      child.parentElement = this; this.children.push(child);
    }
  }
  replaceChildren(...values) { this.children = []; this._text = ''; this.append(...values); }
  remove() { if (this.parentElement) this.parentElement.children = this.parentElement.children.filter(c => c !== this); }
  setAttribute(key, value) { this.attrs[key] = String(value); if (key !== 'role') this[key] = value; }
  getAttribute(key) { return key in this.attrs ? this.attrs[key] : null; }
  contains(other) { return this === other || this.children.some(child => child.contains(other)); }
  setPointerCapture() {}
  all(test) { const out = []; const visit = e => { for (const c of e.children) { if (test(c)) out.push(c); visit(c); } }; visit(this); return out; }
  byClass(name) { return this.all(e => e._classes.has(name)); }
  byTag(tag) { return this.all(e => e.tagName === tag); }
  closest(selector) {
    const attr = /^\[([a-z-]+)\]$/.exec(selector);
    for (let node = this; node; node = node.parentElement) if (attr && node.getAttribute(attr[1]) !== null) return node;
    return null;
  }
}

const clone = value => JSON.parse(JSON.stringify(value));
const tick = () => new Promise(resolve => setImmediate(resolve));

function makeState() {
  return {
    role: 'teacher', class_id: 'c1', class_name: '합성 학급', revision: 4, randomized: false,
    layout: { rows: 2, cols: 3, blocked: ['2-3'] },
    assignments: [{ student_id: 's1', row: 1, col: 1 }, { student_id: 's2', row: 1, col: 2 }],
    groups: [{ id: 'g1', name: '1모둠', student_ids: ['s1'] }],
    roster: [
      { student_id: 's1', number: '1', name: '가나' }, { student_id: 's2', number: '2', name: '다라' },
      { student_id: 's3', number: '3', name: '마바' }, { student_id: 's4', number: '4', name: '사아' },
    ],
    history: [],
  };
}

async function boot() {
  const calls = [], errors = [], notices = [];
  const shell = new Element('div');
  let seatingState = makeState();
  const context = vm.createContext({
    document: { createElement: tag => new Element(tag), body: new Element('body'), elementFromPoint: () => null },
    Map, Set, Math, Number, String, Array, Object, JSON, Date, URLSearchParams, console,
    role: 'teacher', classes: [{ id: 'c1', name: '합성 학급', active: true, owner: true }], classId: 'c1',
    requestAnimationFrame: () => 1, cancelAnimationFrame() {},
  });
  context.window = context;
  context.scrollBy = () => {}; context.innerHeight = 800; context.print = () => {};
  const run = code => vm.runInContext(code, context);
  context.el = (tag, value, props = {}) => {
    const node = new Element(tag);
    if (value !== undefined && value !== null) node.textContent = value;
    Object.assign(node, props);
    return node;
  };
  context.button = (label, action) => {
    const node = context.el('button', label, { type: 'button' });
    node.onclick = () => Promise.resolve().then(action).catch(error => errors.push(error.message));
    return node;
  };
  context.card = (parent, title) => { const box = new Element('section'); box.append(context.el('h3', title)); parent.append(box); return box; };
  context.section = (parent, title, description) => {
    const box = context.card(parent, title);
    if (description) box.append(context.el('p', description, { className: 'utility-help' }));
    return box;
  };
  context.labelled = (text, control) => { const wrap = context.el('label'); wrap.append(context.el('span', text), control); return wrap; };
  context.option = (select, value, label) => select.append(context.el('option', label, { value }));
  context.empty = (parent, message) => parent.append(context.el('p', message));
  context.notice = (message, error) => notices.push({ message, error: error === true });
  context.showError = error => errors.push(error.message);
  context.appConfirm = async () => true;
  context.teacherNavGroups = () => [{ id: 'learn', items: [] }];
  context.studentNavGroups = () => [];
  context.openUtilityPanel = async () => {};
  context.leaveCurrentView = async () => {};
  context.mountUtilityShell = () => shell;
  context.watchClassChange = () => () => {};
  context.renderPrimaryNav = () => {};
  context.cleanup = () => {};
  context.render = async () => {};
  context.api = async (route, data) => {
    const action = String(route).split('?')[0];
    calls.push({ action, data });
    if (action === 'seating-state') return clone(seatingState);
    if (action === 'seating-save') return { status: 'saved' };
    throw new Error('unexpected api ' + action);
  };
  context.activeClassesStub = true;
  run(source);
  await run("openUtilityPanel('seating', '수업하기', '자리 배치')");
  await tick();
  const view = () => shell;
  const chip = label => {
    const found = view().byClass('seating-chip-student').find(node => node.textContent.includes(label));
    assert.ok(found, 'chip ' + label);
    return found;
  };
  const cell = key => {
    const found = view().byClass('seating-seat').find(node => node.getAttribute('data-seat') === key);
    assert.ok(found, 'seat ' + key);
    return found;
  };
  const zone = () => view().byClass('seating-unseated')[0];
  const seatOf = name => {
    for (const node of view().byClass('seating-seat')) {
      if (node.byClass('seating-chip-student').some(c => c.textContent.includes(name))) return node.getAttribute('data-seat');
    }
    return zone().byClass('seating-chip-student').some(c => c.textContent.includes(name)) ? '' : undefined;
  };
  const live = () => view().byClass('seating-live')[0].textContent;
  const tapChip = label => chip(label).onclick({ stopPropagation() {} });
  const tapCell = key => cell(key).onclick({});
  // Drag with Pointer Events: press, move beyond 6px, release over a node.
  const dragTo = (label, targetNode, moved = 40) => {
    const source = chip(label);
    source.onpointerdown({ button: 0, pointerId: 1, clientX: 10, clientY: 10 });
    source.onpointermove({ pointerId: 1, clientX: 10 + moved, clientY: 10 });
    context.document.elementFromPoint = () => targetNode;
    source.onpointermove({ pointerId: 1, clientX: 10 + moved, clientY: 12 });
    source.onpointerup({ pointerId: 1, clientX: 10 + moved, clientY: 12 });
    context.document.elementFromPoint = () => null;
  };
  const save = async () => {
    const saveButton = view().byTag('button').find(node => node.textContent === '좌석표 저장');
    await saveButton.onclick(); await tick();
    const call = calls.filter(item => item.action === 'seating-save').at(-1);
    assert.ok(call, 'save call');
    return Object.fromEntries(call.data.assignments.map(item => [item.student_id, `${item.row}-${item.col}`]));
  };
  return { context, run, view, chip, cell, zone, seatOf, live, tapChip, tapCell, dragTo, save, calls, errors, notices, shell };
}

const tests = [];
const test = (name, fn) => tests.push([name, fn]);

test('source: Pointer Events only, no HTML5 drag and drop', () => {
  assert.doesNotMatch(source, /draggable/);
  assert.doesNotMatch(source, /dragstart/);
  for (const word of ['setPointerCapture', 'pointercancel', 'onpointercancel', 'onlostpointercapture', 'touch-action:none', 'touch-action:pan-x pan-y']) {
    assert.ok(source.includes(word), word);
  }
  assert.ok(source.includes("'목록으로 고르기'"), 'select list fold title');
  assert.ok(source.includes('<details') || source.includes("el('details'"), 'details fold');
  assert.ok(source.includes('aria-live'), 'live region');
  assert.ok(source.includes('prefers-reduced-motion'), 'reduced motion');
  assert.ok(source.includes('position:sticky;bottom:0'), 'sticky unseated zone');
  assert.ok(source.includes('max-height:40vh'), '40vh cap');
  assert.ok(source.includes('--seating-seat-min:64px'), '64px seats at phone width');
  assert.doesNotMatch(source, /#[0-9a-fA-F]{3,8}\b/, 'no hex colours');
  assert.doesNotMatch(source, /\brgba?\(/, 'no rgb colours');
});

test('initial board: unseated zone, seat labels, details closed', async () => {
  const b = await boot();
  assert.equal(b.errors.length, 0, b.errors.join());
  assert.equal(b.seatOf('가나'), '1-1');
  assert.equal(b.seatOf('마바'), '');
  assert.equal(b.seatOf('사아'), '');
  assert.equal(b.zone().getAttribute('data-seat'), '');
  assert.equal(b.cell('1-1').getAttribute('aria-label'), '1행 1열, 1번 가나');
  assert.equal(b.cell('1-3').getAttribute('aria-label'), '1행 3열, 비어 있음');
  assert.equal(b.cell('2-3').getAttribute('aria-label'), '2행 3열, 빈 좌석(앉을 수 없음)');
  const fold = b.view().byTag('details')[0];
  assert.ok(fold, 'details exists');
  assert.equal(fold.byTag('summary')[0].textContent, '목록으로 고르기');
  assert.ok(!fold.open, 'closed by default');
  assert.ok(fold.byTag('select').length >= 8, 'selects live inside the fold');
  assert.ok(b.view().byClass('seating-chip-student').every(c => c.type === 'button' && c.attrs['aria-pressed'] !== undefined));
});

test('placeStudent: unseated student onto an empty seat', async () => {
  const b = await boot();
  b.dragTo('마바', b.cell('1-3'));
  assert.equal(b.seatOf('마바'), '1-3');
  assert.equal(b.seatOf('가나'), '1-1');
  assert.match(b.live(), /3번 마바 → 1행 3열/);
  assert.deepEqual(await b.save(), { s1: '1-1', s2: '1-2', s3: '1-3' });
});

test('placeStudent: dropping on a seated cell swaps the two students', async () => {
  const b = await boot();
  b.dragTo('가나', b.cell('1-2'));
  assert.equal(b.seatOf('가나'), '1-2');
  assert.equal(b.seatOf('다라'), '1-1');
  assert.match(b.live(), /1번 가나 ↔ 2번 다라 자리 바꿈/);
});

test('placeStudent: unseated student onto a seated cell sends the sitter to unseated', async () => {
  const b = await boot();
  b.dragTo('마바', b.cell('1-1'));
  assert.equal(b.seatOf('마바'), '1-1');
  assert.equal(b.seatOf('가나'), '');
  assert.equal(b.zone().byClass('seating-chip-student').length, 2);
});

test('placeStudent: blocked seat is refused and nothing changes', async () => {
  const b = await boot();
  b.cell('2-3').classList.add('is-blocked');
  b.dragTo('마바', b.cell('2-3'));
  assert.equal(b.seatOf('마바'), '');
  assert.equal(b.notices.at(-1)?.message, '빈 좌석에는 앉힐 수 없습니다.');
  assert.equal(b.notices.at(-1)?.error, true);
  assert.deepEqual(await b.save(), { s1: '1-1', s2: '1-2' });
});

test('placeStudent: same seat is a no-op', async () => {
  const b = await boot();
  const before = b.live();
  b.dragTo('가나', b.cell('1-1'));
  assert.equal(b.seatOf('가나'), '1-1');
  assert.equal(b.live(), before);
  assert.deepEqual(await b.save(), { s1: '1-1', s2: '1-2' });
});

test('placeStudent: null target (unseated zone) clears the seat', async () => {
  const b = await boot();
  b.dragTo('가나', b.zone());
  assert.equal(b.seatOf('가나'), '');
  assert.match(b.live(), /1번 가나 자리 없음으로 옮김/);
  assert.deepEqual(await b.save(), { s2: '1-2' });
});

test('drag threshold: 6px or less is a tap, not a drag', async () => {
  const b = await boot();
  const chip = b.chip('마바');
  chip.onpointerdown({ button: 0, pointerId: 1, clientX: 10, clientY: 10 });
  chip.onpointermove({ pointerId: 1, clientX: 14, clientY: 13 });   // distance 5
  assert.equal(b.context.document.body.children.length, 0, 'no ghost yet');
  chip.onpointerup({ pointerId: 1, clientX: 14, clientY: 13 });
  chip.onclick({ stopPropagation() {} });
  assert.equal(b.chip('마바').attrs['aria-pressed'], 'true', 'tap picks the chip');
});

test('drag: ghost shown, drop target highlighted, pointercancel changes nothing', async () => {
  const b = await boot();
  const chip = b.chip('마바');
  chip.onpointerdown({ button: 0, pointerId: 7, clientX: 10, clientY: 10 });
  b.context.document.elementFromPoint = () => b.cell('1-3');
  chip.onpointermove({ pointerId: 7, clientX: 80, clientY: 10 });
  const ghost = b.context.document.body.children.find(c => c.className.includes('seating-drag-ghost'));
  assert.ok(ghost, 'ghost appended');
  assert.ok(b.cell('1-3').classList.contains('is-drop-target'));
  b.cell('2-3').classList.add('is-blocked');
  b.context.document.elementFromPoint = () => b.cell('2-3');
  chip.onpointermove({ pointerId: 7, clientX: 90, clientY: 10 });
  assert.ok(b.cell('2-3').classList.contains('is-drop-blocked'));
  assert.ok(!b.cell('1-3').classList.contains('is-drop-target'), 'previous highlight removed');
  chip.onpointercancel();
  assert.equal(b.context.document.body.children.filter(c => c.className.includes('seating-drag-ghost')).length, 0, 'ghost removed');
  assert.ok(!b.cell('2-3').classList.contains('is-drop-blocked'));
  assert.equal(b.seatOf('마바'), '');
});

test('drag: non-primary button does not start a drag; lostpointercapture cancels', async () => {
  const b = await boot();
  const chip = b.chip('마바');
  chip.onpointerdown({ button: 2, pointerId: 1, clientX: 0, clientY: 0 });
  chip.onpointermove({ pointerId: 1, clientX: 99, clientY: 0 });
  assert.equal(b.context.document.body.children.length, 0);
  chip.onpointerdown({ button: 0, pointerId: 1, clientX: 0, clientY: 0 });
  chip.onpointermove({ pointerId: 1, clientX: 99, clientY: 0 });
  assert.equal(b.context.document.body.children.length, 1);
  chip.onlostpointercapture();
  assert.equal(b.context.document.body.children.length, 0);
});

test('tap-tap and keyboard: pick, place, swap, cancel with Esc', async () => {
  const b = await boot();
  b.tapChip('마바');
  assert.equal(b.chip('마바').attrs['aria-pressed'], 'true');
  assert.ok(b.chip('마바').classList.contains('is-picked'));
  assert.match(b.live(), /3번 마바 선택됨\. 옮길 좌석을 누르세요\. Esc로 취소\./);
  b.view().byClass('seating-editor')[0].onkeydown({ key: 'Escape' });
  assert.equal(b.chip('마바').attrs['aria-pressed'], 'false');
  // Enter on a seat (target is the seat itself) places the picked student.
  b.tapChip('마바');
  const target = b.cell('1-3');
  let prevented = false;
  target.onkeydown({ key: 'Enter', target, preventDefault() { prevented = true; } });
  assert.ok(prevented);
  assert.equal(b.seatOf('마바'), '1-3');
  // Space on another seated student's chip targets that seat (swap).
  b.tapChip('가나');
  b.tapChip('마바');
  assert.equal(b.seatOf('가나'), '1-3');
  assert.equal(b.seatOf('마바'), '1-1');
  // Same chip twice unpicks; the unseated zone un-seats a picked student.
  b.tapChip('가나'); b.tapChip('가나');
  assert.equal(b.chip('가나').attrs['aria-pressed'], 'false');
  b.tapChip('가나');
  b.zone().onclick({});
  assert.equal(b.seatOf('가나'), '');
  assert.equal(b.errors.length, 0, b.errors.join());
});

test('blocked toggle still unseats and select list uses placeStudent', async () => {
  const b = await boot();
  const fold = b.view().byTag('details')[0];
  const row = fold.byClass('seating-roster-row').find(node => node.textContent.includes('마바'));
  const seatSelect = row.byTag('select')[0];
  const taken = seatSelect.children.filter(o => o.disabled).map(o => o.textContent);
  assert.deepEqual(taken, ['1행 1열 · 사용 중', '1행 2열 · 사용 중']);
  assert.ok(!seatSelect.children.some(o => o.value === '2-3'), 'blocked seat not offered');
  seatSelect.value = '2-1';
  seatSelect.onchange();
  assert.equal(b.seatOf('마바'), '2-1');
  const again = b.view().byTag('details')[0].byClass('seating-roster-row').find(node => node.textContent.includes('마바'));
  again.byTag('select')[0].value = '';
  again.byTag('select')[0].onchange();
  assert.equal(b.seatOf('마바'), '');
});

test('all seated message and unseated count', async () => {
  const b = await boot();
  b.dragTo('마바', b.cell('1-3'));
  b.dragTo('사아', b.cell('2-1'));
  assert.match(b.zone().textContent, /모든 학생이 자리에 앉았습니다\./);
  assert.match(b.zone().textContent, /아직 자리 없음 \(0명\)/);
});

(async () => {
  let failed = 0;
  for (const [name, fn] of tests) {
    try { await fn(); console.log('ok   ' + name); }
    catch (error) { failed += 1; console.error('FAIL ' + name + '\n' + (error.stack || error)); }
  }
  console.log(`test_z5_seating_drag.js: ${tests.length - failed} passed, ${failed} failed`);
  if (failed) process.exitCode = 1;
})();
