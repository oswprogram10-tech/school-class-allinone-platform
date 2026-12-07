'use strict';
// Controlled VM checks for the teacher menu glass lens (teacher-nav-lens.js).
// A tiny fake DOM stands in for the browser: no WebGL, network, real account or deployment.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(root, '학생용_프로그램/teacher-nav-lens.js'), 'utf8');

function classList() {
  const names = new Set();
  return {
    add: (...v) => v.forEach(n => names.add(n)),
    remove: (...v) => v.forEach(n => names.delete(n)),
    contains: n => names.has(n),
    toggle(n, force) { const on = force === undefined ? !names.has(n) : !!force; if (on) names.add(n); else names.delete(n); return on; },
  };
}
function node(extra = {}) {
  const listeners = {};
  return Object.assign({
    classList: classList(), style: {}, dataset: {}, children: [], attrs: {}, parentNode: null,
    setAttribute(k, v) { this.attrs[k] = v; },
    addEventListener(type, fn) { (listeners[type] ||= []).push(fn); },
    removeEventListener(type, fn) { listeners[type] = (listeners[type] || []).filter(f => f !== fn); },
    emit(type, event = {}) {
      const e = Object.assign({ type, target: this, preventDefault() { this.prevented = true; }, stopPropagation() {}, cancelable: true }, event);
      for (const fn of [...(listeners[type] || [])]) fn(e);
      return e;
    },
    count: type => (listeners[type] || []).length,
    contains(other) { return other === this || this.children.some(c => c.contains && c.contains(other)); },
    querySelector(sel) { return this.querySelectorAll(sel)[0] || null; },
    querySelectorAll(sel) {
      const cls = sel.replace(/^\./, '').split('.');
      const out = [];
      const walk = n => n.children.forEach(c => { if (cls.every(k => c.classList.contains(k))) out.push(c); walk(c); });
      walk(this);
      return out;
    },
    prepend(c) { c.parentNode = this; this.children.unshift(c); },
    remove() { if (this.parentNode) this.parentNode.children = this.parentNode.children.filter(c => c !== this); },
    focus() { this.ownerDocument.activeElement = this; },
    click() { this.clicks = (this.clicks || 0) + 1; },
  }, extra);
}

// Four groups, 100px wide each with a 10px gap, starting at 4px. Group 1 ("오늘") has no sub menu.
function setup({ reduced = false, activeIndex = 1 } = {}) {
  const timers = [];
  const document = node();
  document.activeElement = null;
  document.createElement = () => { const n = node({ setPointerCapture() {}, releasePointerCapture() {}, animations: [] }); n.ownerDocument = document;
    Object.defineProperty(n, 'className', { set(v) { String(v).split(' ').forEach(c => n.classList.add(c)); } });
    n.animate = function (frames, opts) { const a = { frames, opts, playState: 'running', cancel() { this.playState = 'idle'; } }; this.animations.push(a); return a; };
    return n; };
  const nav = node({ ownerDocument: document, scrollWidth: 450, scrollLeft: 0, clientLeft: 1, getBoundingClientRect: () => ({ left: 100, right: 550 }) });
  const wraps = [0, 1, 2, 3].map(i => {
    const wrap = node({ ownerDocument: document, offsetLeft: 4 + i * 110, offsetWidth: 100, id: 'g' + i });
    wrap.classList.add('nav-group');
    if (i === activeIndex) wrap.classList.add('is-active');
    const trigger = node({ ownerDocument: document, parentNode: wrap }); trigger.classList.add('nav-trigger');
    wrap.children.push(trigger);
    if (i !== 0) { const menu = node({ parentNode: wrap }); menu.classList.add('nav-dropdown'); wrap.children.push(menu); }
    wrap.trigger = trigger;
    wrap.parentNode = nav;
    nav.children.push(wrap);
    return wrap;
  });
  const calls = { open: [], close: 0, render: 0 };
  const hooks = { open: wrap => { calls.open.push(wrap.id); wrap.classList.add('is-open'); wrap.dataset.hoverOpened = 'true'; }, close: () => { calls.close++; wraps.forEach(w => w.classList.remove('is-open')); } };
  wraps.forEach(w => w.trigger.addEventListener('click', () => { calls.render++; }));
  const context = {
    console, Math, Promise, Array, Object,
    document,
    matchMedia: () => ({ matches: reduced }),
    getComputedStyle: () => ({}),
    requestAnimationFrame: () => 0,
    setTimeout: (fn, ms) => { const t = { fn, ms, done: false }; timers.push(t); return t; },
    clearTimeout: t => { if (t) t.done = true; },
  };
  context.window = context;
  vm.runInNewContext(source, context, { filename: 'teacher-nav-lens.js' });
  const run = ms => { for (const t of timers.filter(t => !t.done && t.ms <= ms)) { t.done = true; t.fn(); } };
  const lens = () => nav.children.find(c => c.classList.contains('nav-lens'));
  const lensCount = () => nav.children.filter(c => c.classList.contains('nav-lens')).length;
  const place = () => ({ x: Number(/translateX\(([-\d.]+)px/.exec(lens().style.transform)[1]), w: parseFloat(lens().style.width) });
  const under = () => wraps.filter(w => w.classList.contains('is-lens-under')).map(w => w.id);
  return { api: context.TeacherNavLens, nav, wraps, hooks, calls, document, run, lens, lensCount, place, under, timers };
}
const mouse = (extra = {}) => ({ pointerType: 'mouse', pointerId: 1, button: 0, ...extra });

test('one lens is attached and attaching again replaces it without piling up listeners', () => {
  const t = setup();
  t.api.attach(t.nav, t.hooks);
  assert.equal(t.lensCount(), 1);
  assert.equal(t.lens().attrs['aria-hidden'], 'true');
  const first = t.lens();
  const before = t.wraps[0].count('pointerenter');
  t.api.attach(t.nav, t.hooks);
  assert.equal(t.lensCount(), 1);
  assert.notEqual(t.lens(), first);
  assert.equal(t.wraps[0].count('pointerenter'), before);
  assert.equal(t.nav.count('keydown'), 1);
  t.api.detach(t.nav);
  assert.equal(t.lensCount(), 0);
  assert.equal(t.nav.count('keydown'), 0);
});

test('the lens rests on the active group and is hidden when there is none', () => {
  const t = setup();
  t.api.attach(t.nav, t.hooks);
  assert.deepEqual(t.place(), { x: 108, w: 112 });
  assert.deepEqual(t.under(), ['g1']);
  const none = setup({ activeIndex: -1 });
  none.api.attach(none.nav, none.hooks);
  assert.equal(none.lens().style.opacity, '0');
});

test('the first and last group keep the lens inside the track', () => {
  const t = setup({ activeIndex: 0 });
  t.api.attach(t.nav, t.hooks);
  assert.deepEqual(t.place(), { x: 0, w: 110 });
  t.api.moveTo(t.wraps[3], { immediate: true });
  assert.deepEqual(t.place(), { x: 328, w: 112 });
});

test('mouse hover moves the lens and leaving returns it to the active group after 150ms', () => {
  const t = setup();
  t.api.attach(t.nav, t.hooks);
  t.nav.emit('pointerenter', mouse());
  t.wraps[3].emit('pointerenter', mouse());
  assert.deepEqual(t.under(), ['g3']);
  assert.equal(t.lens().animations.length, 1, 'the move is a Web Animation');
  t.wraps[3].emit('pointerenter', { pointerType: 'touch' });
  t.nav.emit('pointerleave', mouse());
  t.run(149);
  assert.deepEqual(t.under(), ['g3']);
  t.run(150);
  assert.deepEqual(t.under(), ['g1']);
});

test('a group opened by click keeps the lens while the mouse is away', () => {
  const t = setup();
  t.api.attach(t.nav, t.hooks);
  t.wraps[2].classList.add('is-open');
  t.wraps[2].dataset.hoverOpened = 'false';
  t.nav.emit('pointerleave', mouse());
  t.run(150);
  assert.deepEqual(t.under(), ['g2']);
});

test('keyboard focus moves the lens', () => {
  const t = setup();
  t.api.attach(t.nav, t.hooks);
  t.wraps[2].emit('focusin');
  assert.deepEqual(t.under(), ['g2']);
});

test('arrow keys, Home and End move focus between triggers and wrap around', () => {
  const t = setup();
  t.api.attach(t.nav, t.hooks);
  const key = (el, k) => t.nav.emit('keydown', { key: k, target: el });
  key(t.wraps[3].trigger, 'ArrowRight');
  assert.equal(t.document.activeElement, t.wraps[0].trigger);
  key(t.wraps[0].trigger, 'ArrowLeft');
  assert.equal(t.document.activeElement, t.wraps[3].trigger);
  key(t.wraps[2].trigger, 'Home');
  assert.equal(t.document.activeElement, t.wraps[0].trigger);
  key(t.wraps[0].trigger, 'End');
  assert.equal(t.document.activeElement, t.wraps[3].trigger);
  const down = t.nav.emit('keydown', { key: 'ArrowDown', target: t.wraps[1].trigger });
  assert.ok(!down.prevented, 'ArrowDown is left to the menu code');
});

test('reduced motion jumps without any animation', () => {
  const t = setup({ reduced: true });
  t.api.attach(t.nav, t.hooks);
  t.wraps[3].emit('pointerenter', mouse());
  assert.equal(t.lens().animations.length, 0);
  assert.deepEqual(t.place(), { x: 328, w: 112 });
});

test('a press under 4px on the lens clicks its group trigger', () => {
  const t = setup();
  t.api.attach(t.nav, t.hooks);
  t.lens().emit('pointerdown', mouse({ clientX: 200, clientY: 20 }));
  t.document.emit('pointermove', mouse({ clientX: 202, clientY: 21 }));
  t.document.emit('pointerup', mouse({ clientX: 202, clientY: 21 }));
  assert.equal(t.wraps[1].trigger.clicks, 1);
  assert.deepEqual(t.calls.open, []);
  assert.equal(t.document.count('pointermove'), 0, 'document listeners are cleaned up');
});

test('dragging opens the groups it passes, lands on the nearest, keeps the menu open and never navigates', () => {
  const t = setup();
  t.api.attach(t.nav, t.hooks);
  t.lens().emit('pointerdown', mouse({ clientX: 100 + 170, clientY: 20 }));
  t.document.emit('pointermove', mouse({ clientX: 100 + 180, clientY: 20 }));
  assert.ok(t.lens().classList.contains('is-dragging'));
  // g2 spans 224..324 (content coords); the pointer is at 280 + 1 border px offset
  t.document.emit('pointermove', mouse({ clientX: 100 + 1 + 280, clientY: 20 }));
  assert.deepEqual(t.calls.open, ['g2']);
  t.document.emit('pointermove', mouse({ clientX: 100 + 1 + 390, clientY: 20 }));
  assert.deepEqual(t.calls.open, ['g2', 'g3']);
  t.document.emit('pointermove', mouse({ clientX: 100 + 1 + 54, clientY: 20 }));
  assert.equal(t.calls.close, 1, 'the group without a sub menu closes the menu');
  t.document.emit('pointermove', mouse({ clientX: 100 + 1 + 280, clientY: 20 }));
  t.document.emit('pointerup', mouse({ clientX: 100 + 1 + 280, clientY: 20 }));
  assert.equal(t.document.count('pointermove'), 0);
  assert.deepEqual(t.under(), ['g2']);
  assert.equal(t.wraps[2].dataset.hoverOpened, 'false');
  assert.ok(t.wraps[2].classList.contains('is-open'));
  assert.equal(t.document.activeElement, t.wraps[2].trigger, 'focus stays in the dropped group so leaving does not close it');
  assert.equal(t.calls.render, 0);
  assert.equal(t.wraps.reduce((n, w) => n + (w.trigger.clicks || 0), 0), 0);
  assert.equal(t.lens().animations.length, 1, 'it lands with a slide');
  // The click that follows the drag is swallowed once.
  const swallowed = t.nav.emit('click', { target: t.wraps[2].trigger });
  assert.ok(swallowed.prevented);
  const later = t.nav.emit('click', { target: t.wraps[2].trigger });
  assert.ok(!later.prevented);
});

test('dropping on the group without a sub menu stays on that screen', () => {
  const t = setup();
  t.api.attach(t.nav, t.hooks);
  t.lens().emit('pointerdown', mouse({ clientX: 100 + 170, clientY: 20 }));
  t.document.emit('pointermove', mouse({ clientX: 100 + 1 + 50, clientY: 20 }));
  t.document.emit('pointerup', mouse({ clientX: 100 + 1 + 50, clientY: 20 }));
  assert.deepEqual(t.under(), ['g0']);
  assert.equal(t.calls.render, 0);
});

test('Escape cancels a drag and the lens goes back to the current group', () => {
  const t = setup();
  t.api.attach(t.nav, t.hooks);
  t.lens().emit('pointerdown', mouse({ clientX: 270, clientY: 20 }));
  t.document.emit('pointermove', mouse({ clientX: 100 + 1 + 390, clientY: 20 }));
  assert.deepEqual(t.calls.open, ['g3']);
  t.document.emit('keydown', { key: 'Escape' });
  assert.equal(t.document.count('keydown'), 0);
  assert.deepEqual(t.under(), ['g1']);
  assert.equal(t.calls.close, 1);
  assert.ok(!t.lens().classList.contains('is-dragging'));
});

test('touch: moving more than 8px before 350ms cancels the drag so the strip can scroll', () => {
  const t = setup();
  t.api.attach(t.nav, t.hooks);
  t.lens().emit('pointerdown', { pointerType: 'touch', pointerId: 7, clientX: 270, clientY: 20 });
  t.document.emit('pointermove', { pointerType: 'touch', pointerId: 7, clientX: 282, clientY: 20 });
  t.run(400);
  assert.ok(!t.lens().classList.contains('is-dragging'));
  assert.equal(t.document.count('pointermove'), 0);
  t.document.emit('pointerup', { pointerType: 'touch', pointerId: 7, clientX: 282, clientY: 20 });
  assert.deepEqual(t.calls.open, []);
});

test('touch: a long press of 350ms starts the drag', () => {
  const t = setup();
  t.api.attach(t.nav, t.hooks);
  t.lens().emit('pointerdown', { pointerType: 'touch', pointerId: 7, clientX: 270, clientY: 20 });
  t.document.emit('pointermove', { pointerType: 'touch', pointerId: 7, clientX: 274, clientY: 21 });
  t.run(349);
  assert.ok(!t.lens().classList.contains('is-dragging'));
  t.run(350);
  assert.ok(t.lens().classList.contains('is-dragging'));
  t.document.emit('pointermove', { pointerType: 'touch', pointerId: 7, clientX: 100 + 1 + 390, clientY: 21 });
  assert.deepEqual(t.calls.open, ['g3']);
  t.document.emit('pointerup', { pointerType: 'touch', pointerId: 7, clientX: 100 + 1 + 390, clientY: 21 });
  assert.deepEqual(t.under(), ['g3']);
  assert.equal(t.wraps[3].dataset.hoverOpened, 'false');
});

test('a press on a trigger that is not under the lens does not start a drag', () => {
  const t = setup();
  t.api.attach(t.nav, t.hooks);
  t.wraps[3].trigger.emit('pointerdown', mouse({ clientX: 400, clientY: 20 }));
  assert.equal(t.document.count('pointermove'), 0);
  t.wraps[1].trigger.emit('pointerdown', mouse({ clientX: 200, clientY: 20 }));
  assert.equal(t.document.count('pointermove'), 1);
});

test('Q8: the slide moves transform only; the width is set once and the squash stays centred', () => {
  const t = setup();
  t.api.attach(t.nav, t.hooks);
  t.nav.emit('pointerenter', mouse());
  t.wraps[3].emit('pointerenter', mouse());
  const anim = t.lens().animations[0];
  assert.ok(anim.frames.every(f => !('width' in f) && /^translateX\([-\d.]+px\) scale\([\d.]+, [\d.]+\)$/.test(f.transform)), 'no width keyframes');
  const last = anim.frames[anim.frames.length - 1].transform;
  assert.equal(last, 'translateX(' + t.place().x + 'px) scale(1, 1)');
  assert.equal(t.lens().style.transition, 'opacity .18s ease', 'the CSS width transition is off while sliding');
  anim.onfinish();
  assert.equal(t.lens().style.transition, '', 'and back afterwards');
});
