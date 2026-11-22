'use strict';
// Controlled VM checks for the theme switch (theme-switch.js) and the shared theme.js.
// A tiny fake DOM stands in for the browser: no WebGL, network, real account or deployment.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const themeSource = fs.readFileSync(path.join(root, '학생용_프로그램/theme.js'), 'utf8');
const switchSource = fs.readFileSync(path.join(root, '학생용_프로그램/theme-switch.js'), 'utf8');

function classList() {
  const names = new Set();
  return {
    add: (...v) => v.forEach(n => names.add(n)),
    remove: (...v) => v.forEach(n => names.delete(n)),
    contains: n => names.has(n),
  };
}
function element(tag, extra = {}) {
  const listeners = [];
  const el = Object.assign({
    tag, children: [], attrs: {}, style: { props: {}, setProperty(k, v) { this.props[k] = v; } }, dataset: {}, parentNode: null, _text: '',
    classList: null,
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; },
    hasAttribute(k) { return k in this.attrs; },
    removeAttribute(k) { delete this.attrs[k]; },
    appendChild(c) { c.parentNode = this; this.children.push(c); return c; },
    removeChild(c) { this.children = this.children.filter(x => x !== c); c.parentNode = null; return c; },
    get firstChild() { return this.children[0] || null; },
    contains(o) { return o === this || this.children.some(c => c.contains(o)); },
    querySelector(sel) {
      const cls = sel.replace(/^\./, '');
      const walk = n => { for (const c of n.children) { if (c.classList.contains(cls)) return c; const f = walk(c); if (f) return f; } return null; };
      return walk(this);
    },
    getBoundingClientRect() { return { width: 0 }; },
    setPointerCapture() {}, releasePointerCapture() {},
    addEventListener(type, fn, capture) { listeners.push({ type, fn, capture: capture === true }); },
    // capture listeners first, like the browser at the target
    emit(type, event = {}) {
      const e = Object.assign({ type, target: el, prevented: false, stopped: false, preventDefault() { this.prevented = true; }, stopImmediatePropagation() { this.stopped = true; } }, event);
      const mine = listeners.filter(l => l.type === type);
      for (const l of [...mine.filter(x => x.capture), ...mine.filter(x => !x.capture)]) { if (e.stopped) break; l.fn(e); }
      return e;
    },
  }, extra);
  el.classList = classList();
  Object.defineProperty(el, 'className', { set(v) { String(v).split(' ').filter(Boolean).forEach(c => el.classList.add(c)); } });
  Object.defineProperty(el, 'textContent', {
    get() { return el._text; },
    set(v) { el.children = []; el._text = String(v); },
  });
  return el;
}

function setup({ withSwitch = true, reduced = false, theme = 'light' } = {}) {
  const frames = [];
  const timers = [];
  const store = { 'thinkgrow-theme': theme };
  const html = element('html');
  const docListeners = {};
  const button = element('button', { id: 'theme-toggle' });
  button.classList.add('theme-toggle');
  button.setAttribute('aria-pressed', 'false');
  button._text = '어두운 화면';
  if (withSwitch) button.setAttribute('data-theme-switch', '');
  // track 86 wide, knob 10 wide in this fake: travel = 86 - 10 - 10 = 66
  const rects = { 'tg-theme-switch-track': 86, 'tg-theme-switch-knob': 10 };
  const document = {
    readyState: 'loading', documentElement: html,
    getElementById: id => (id === 'theme-toggle' ? button : null),
    createElement: tag => element(tag),
    createElementNS: (ns, tag) => element(tag),
    querySelectorAll: sel => (sel === '[data-theme-switch]' && button.hasAttribute('data-theme-switch') ? [button] : []),
    addEventListener(type, fn) { (docListeners[type] ||= []).push(fn); },
    dispatchEvent(event) { (docListeners[event.type] || []).slice().forEach(fn => fn(event)); return true; },
  };
  const events = [];
  document.addEventListener('thinkgrow-themechange', e => events.push(e.detail.theme));
  class CustomEvent { constructor(type, init = {}) { this.type = type; this.detail = init.detail; } }
  const context = {
    console, Math, Promise, Array, Object, String, Number,
    document, CustomEvent,
    localStorage: { getItem: k => store[k] || null, setItem: (k, v) => { store[k] = v; } },
    matchMedia: () => ({ matches: reduced }),
    requestAnimationFrame: fn => { frames.push(fn); return frames.length; },
    cancelAnimationFrame: id => { if (id && frames[id - 1]) frames[id - 1] = null; },
    setTimeout: (fn, ms) => { const t = { fn, ms, done: false }; timers.push(t); return t; },
    clearTimeout: t => { if (t) t.done = true; },
  };
  context.window = context;
  vm.runInNewContext(themeSource, context, { filename: 'theme.js' });
  vm.runInNewContext(switchSource, context, { filename: 'theme-switch.js' });
  // the deferred script upgrades the button before DOMContentLoaded
  document.readyState = 'interactive';
  if (withSwitch) {
    context.ThinkGrowThemeSwitch.upgrade(button);
    for (const cls of Object.keys(rects)) button.querySelector('.' + cls).getBoundingClientRect = () => ({ width: rects[cls] });
  }
  (docListeners.DOMContentLoaded || []).forEach(fn => fn());
  const runFrames = (from = 0, to = 800, step = 50) => {
    for (let at = from; at <= to; at += step) {
      const queue = frames.splice(0).filter(Boolean);
      queue.forEach(fn => fn(1000 + at));
    }
  };
  return { context, document, button, root: html, frames, timers, events, store, runFrames };
}

const at = (x, extra = {}) => ({ pointerId: 1, button: 0, clientX: x, ...extra });
const progress = t => t.button.themeSwitch.progress;

test('upgrade builds the switch structure and a second upgrade does not pile it up', () => {
  const t = setup();
  const b = t.button;
  assert.equal(b.attrs.role, 'switch');
  assert.equal(b.attrs['aria-label'], '어두운 화면');
  assert.equal(b.attrs['aria-checked'], 'false');
  assert.equal(b.attrs.title, '어두운 화면으로 바꾸기');
  assert.ok(!('aria-pressed' in b.attrs));
  assert.ok(b.classList.contains('tg-theme-switch'));
  assert.equal(b.children.length, 2);
  assert.equal(b.querySelector('.tg-theme-switch-label')._text, '어두운 화면');
  assert.equal(b.querySelector('.tg-theme-switch-track').attrs['aria-hidden'], 'true');
  assert.ok(b.querySelector('.tg-theme-switch-knob'));
  const first = b.children[1];
  t.context.ThinkGrowThemeSwitch.upgrade(b);
  assert.equal(b.children.length, 2);
  assert.equal(b.children[1], first);
  assert.equal(b.dataset.themeSwitchReady, '1');
});

test('theme.js leaves a data-theme-switch button markup alone and updates aria only', () => {
  const t = setup();
  t.context.ThinkGrowTheme.set('dark');
  const b = t.button;
  assert.equal(b.children.length, 2);
  assert.equal(b._text, '어두운 화면');
  assert.equal(b.attrs['aria-checked'], 'true');
  assert.equal(b.attrs.title, '밝은 화면으로 바꾸기');
  assert.ok(!('aria-pressed' in b.attrs));
  assert.equal(b.querySelector('.tg-theme-switch-label')._text, '밝은 화면');
  t.context.ThinkGrowTheme.set('light');
  assert.equal(b.attrs['aria-checked'], 'false');
  assert.equal(b.querySelector('.tg-theme-switch-label')._text, '어두운 화면');
});

test('a plain button (student, guardian, home) keeps the text and aria-pressed behaviour', () => {
  const t = setup({ withSwitch: false });
  t.context.ThinkGrowTheme.set('dark');
  assert.equal(t.button.textContent, '밝은 화면');
  assert.equal(t.button.attrs['aria-pressed'], 'true');
  assert.ok(!('aria-checked' in t.button.attrs));
  t.context.ThinkGrowTheme.set('light');
  assert.equal(t.button.textContent, '어두운 화면');
  assert.equal(t.button.attrs['aria-pressed'], 'false');
});

test('set() sends thinkgrow-themechange and keeps the stored key', () => {
  const t = setup();
  t.context.ThinkGrowTheme.set('dark');
  t.context.ThinkGrowTheme.set('light');
  assert.deepEqual(t.events, ['dark', 'light']);
  assert.equal(t.store['thinkgrow-theme'], 'light');
  assert.equal(t.context.ThinkGrowTheme.get(), 'light');
});

test('a click toggles the theme and the switch glides to the new side in about 700 ms', () => {
  const t = setup();
  assert.equal(progress(t), 1);
  t.button.emit('click');
  assert.equal(t.root.dataset.theme, 'dark');
  assert.equal(t.frames.length, 1);
  t.runFrames(0, 350);
  const mid = progress(t);
  assert.ok(mid > 0 && mid < 1, 'mid progress ' + mid);
  assert.equal(t.button.attrs['data-ts-rest'], 'moving');
  t.runFrames(400, 1000);
  assert.equal(progress(t), 0);
  assert.equal(t.button.attrs['data-ts-rest'], 'dark');
  assert.equal(t.frames.filter(Boolean).length, 0, 'the loop stops when the move ends');
});

test('dragging follows the pointer, can rewind, and a release past .5 sets light once and blocks the next click', () => {
  const t = setup({ theme: 'dark' });
  assert.equal(progress(t), 0);
  const calls = [];
  const real = t.context.ThinkGrowTheme.set;
  t.context.ThinkGrowTheme.set = v => { calls.push(v); return real(v); };
  const knob = t.button.querySelector('.tg-theme-switch-knob');
  t.button.emit('pointerdown', at(100, { target: knob }));
  t.button.emit('pointermove', at(103));
  assert.equal(progress(t), 0, '4px or less is not a drag yet');
  t.button.emit('pointermove', at(100 + 33));
  assert.ok(Math.abs(progress(t) - 0.5) < 0.01);
  t.button.emit('pointermove', at(100 + 16.5));
  assert.ok(Math.abs(progress(t) - 0.25) < 0.01, 'rewinds');
  t.button.emit('pointermove', at(100 + 50));
  t.button.emit('pointerup', at(100 + 50));
  assert.deepEqual(calls, ['light']);
  assert.equal(t.root.dataset.theme, 'light');
  const click = t.button.emit('click');
  assert.ok(click.prevented, 'the click after a drag is blocked');
  assert.deepEqual(calls, ['light']);
  assert.equal(t.root.dataset.theme, 'light');
  t.button.emit('click');
  assert.equal(t.root.dataset.theme, 'dark', 'the next click works again');
  t.runFrames(0, 900);
});

test('releasing before .5 keeps the theme and the switch returns', () => {
  const t = setup({ theme: 'dark' });
  const knob = t.button.querySelector('.tg-theme-switch-knob');
  t.button.emit('pointerdown', at(100, { target: knob }));
  t.button.emit('pointermove', at(120));
  assert.ok(progress(t) > 0 && progress(t) < 0.5);
  t.button.emit('pointerup', at(120));
  assert.equal(t.context.ThinkGrowTheme.get(), 'dark');
  assert.deepEqual(t.events, []);
  t.runFrames(0, 900);
  assert.equal(progress(t), 0);
  assert.ok(t.button.emit('click').prevented);
});

test('a short press (4px or less) is an ordinary click', () => {
  const t = setup({ theme: 'dark' });
  const knob = t.button.querySelector('.tg-theme-switch-knob');
  t.button.emit('pointerdown', at(100, { target: knob }));
  t.button.emit('pointermove', at(103));
  t.button.emit('pointerup', at(103));
  const click = t.button.emit('click');
  assert.ok(!click.prevented);
  assert.equal(t.root.dataset.theme, 'light');
  t.runFrames(0, 900);
});

test('reduced motion draws the target state at once without requestAnimationFrame', () => {
  const t = setup({ reduced: true });
  t.button.emit('click');
  assert.equal(t.frames.length, 0);
  assert.equal(progress(t), 0);
  assert.equal(t.button.attrs['data-ts-rest'], 'dark');
  assert.equal(t.button.style.props['--ts-spin'], '0');
  const knob = t.button.querySelector('.tg-theme-switch-knob');
  t.button.emit('pointerdown', at(100, { target: knob }));
  t.button.emit('pointermove', at(160));
  t.button.emit('pointerup', at(160));
  assert.equal(t.frames.length, 0);
  assert.equal(progress(t), 1);
  assert.equal(t.root.dataset.theme, 'light');
});

test('moon and sun have the same dot count and every point sits on the 9 x 9 grid inside 28 x 28', () => {
  const t = setup();
  const pairs = t.context.ThinkGrowThemeSwitch.points();
  assert.equal(pairs.length, 29);
  const knob = t.button.querySelector('.tg-theme-switch-knob');
  const svg = knob.children[0];
  assert.equal(svg.children[0].children.length, pairs.length);
  const shown = side => pairs.filter(p => !p[side].hidden);
  for (const side of ['from', 'to']) {
    for (const p of pairs) {
      const q = p[side];
      assert.ok(q.x >= 2 && q.x <= 26 && q.y >= 2 && q.y <= 26, JSON.stringify(q));
      assert.equal((q.x - 2) % 3, 0);
      assert.equal((q.y - 2) % 3, 0);
    }
  }
  assert.equal(shown('from').length, 29);
  assert.equal(shown('to').length, 17);
  const moonKeys = shown('from').map(p => p.from.x + ',' + p.from.y);
  assert.equal(new Set(moonKeys).size, moonKeys.length, 'no two moon dots share a cell');
  assert.equal(pairs.filter(p => p.from.twinkle).length, 2);
});
