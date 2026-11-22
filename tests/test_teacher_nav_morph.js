'use strict';
// Controlled VM checks for the teacher menu morph panel (teacher-nav-morph.js) and for the
// open/close rules in essay.js that only apply when nav.dataset.morph === 'on'.
// A tiny fake DOM stands in for the browser: no network, real account or deployment.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const morphSource = fs.readFileSync(path.join(root, '학생용_프로그램/teacher-nav-morph.js'), 'utf8');
const essaySource = fs.readFileSync(path.join(root, '학생용_프로그램/essay.js'), 'utf8');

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
  const n = Object.assign({
    classList: classList(), style: { setProperty(k, v, p) { this[k] = v; this['!' + k] = p || ''; }, removeProperty(k) { delete this[k]; } },
    dataset: {}, children: [], attrs: {}, parentNode: null, hidden: false, animations: [],
    setAttribute(k, v) { this.attrs[k] = v; },
    removeAttribute(k) { delete this.attrs[k]; },
    addEventListener(type, fn) { (listeners[type] ||= []).push(fn); },
    removeEventListener(type, fn) { listeners[type] = (listeners[type] || []).filter(f => f !== fn); },
    emit(type, event = {}) {
      const e = Object.assign({ type, target: this, preventDefault() {}, stopPropagation() {} }, event);
      for (const fn of [...(listeners[type] || [])]) fn(e);
      return e;
    },
    count: type => (listeners[type] || []).length,
    contains(other) { return other === this || this.children.some(c => c.contains && c.contains(other)); },
    querySelectorAll(sel) {
      const out = [];
      const attr = sel === '[aria-current="page"]';
      const cls = sel.startsWith('.') ? sel.slice(1) : null;
      const walk = x => x.children.forEach(c => {
        if ((attr && c.attrs['aria-current'] === 'page') || (cls && c.classList.contains(cls)) || (sel === '[id]' && c.attrs.id) || (sel === '[aria-describedby]' && c.attrs['aria-describedby'])) out.push(c);
        walk(c);
      });
      walk(this);
      return out;
    },
    querySelector(sel) { return this.querySelectorAll(sel)[0] || null; },
    append(c) { c.parentNode = this; this.children.push(c); },
    prepend(c) { c.parentNode = this; this.children.unshift(c); },
    remove() { if (this.parentNode) this.parentNode.children = this.parentNode.children.filter(c => c !== this); },
    closest(sel) { return sel === '.nav-item' && this.classList.contains('nav-item') ? this : null; },
    animate(frames, opts) {
      const a = { frames, opts, playState: 'running', onfinish: null, oncancel: null, cancel() { this.playState = 'idle'; } };
      this.animations.push(a);
      return a;
    },
    cloneNode() {
      const copy = node();
      copy.children = this.children.map(c => { const k = c.cloneNode(); k.parentNode = copy; return k; });
      copy.attrs = { ...this.attrs };
      return copy;
    },
  }, extra);
  Object.defineProperty(n, 'className', { set(v) { String(v).split(' ').forEach(c => n.classList.add(c)); }, get() { return ''; } });
  return n;
}
const rect = (left, top, right, bottom) => ({ left, top, right, bottom });

// Header 100..1280 x 20..80; track 300..900 x 25..75; two groups, each with a sub menu.
function setup({ reduced = false, phone = false, dock = false, hc = false, innerRect = rect(300, 81, 900, 400) } = {}) {
  const document = node();
  document.body = node();
  if (dock) document.body.classList.add('teacher-dock');
  if (hc) document.body.classList.add('theme-high-contrast');
  document.documentElement = { clientWidth: 390 };
  document.createElement = () => node();
  const header = node({ getBoundingClientRect: () => rect(100, 20, 1280, 80) });
  header.classList.add('header-inner');
  const nav = node({ getBoundingClientRect: () => (phone ? rect(10, 120, 380, 170) : rect(300, 25, 900, 75)), closest: s => (s === '.header-inner' ? header : null) });
  nav.parentNode = header; header.children.push(nav);
  const groups = [0, 1].map(i => {
    const wrap = node({ id: 'g' + i, getBoundingClientRect: () => rect(400 + i * 120, 29, 500 + i * 120, 71) });
    wrap.classList.add('nav-group');
    const menu = node({});
    menu.classList.add('nav-dropdown');
    const inner = node({ getBoundingClientRect: () => (i ? rect(300, 81, 900, 200) : innerRect) });
    inner.classList.add('nav-dropdown-inner');
    const items = [0, 1, 2].map(k => {
      const it = node({ offsetLeft: 8 + k * 100, offsetTop: 8 + k * 50, offsetWidth: 90, offsetHeight: 48 });
      it.classList.add('nav-item');
      if (k === 1) it.attrs['aria-current'] = 'page';
      it.attrs.id = 'item-' + i + k;
      inner.append(it);
      return it;
    });
    menu.append(inner); wrap.append(menu); nav.append(wrap);
    return { wrap, menu, inner, items };
  });
  const timers = [];
  let computed = {};
  const context = {
    console, Math, Array, Object, Number, parseFloat, isFinite,
    document,
    matchMedia: q => ({ matches: /prefers-reduced-motion/.test(q) ? reduced : (/max-width: 700px/.test(q) ? phone : (/min-width: 1101px/.test(q) ? !phone : false)) }),
    getComputedStyle: () => computed,
    setTimeout: fn => { timers.push(fn); return timers.length; },
    innerWidth: 390,
  };
  context.window = context;
  const winListeners = {};
  context.addEventListener = (t, f) => { (winListeners[t] ||= []).push(f); };
  context.removeEventListener = (t, f) => { winListeners[t] = (winListeners[t] || []).filter(x => x !== f); };
  vm.runInNewContext(morphSource, context, { filename: 'teacher-nav-morph.js' });
  const panel = () => header.children.find(c => c.classList.contains('nav-morph'));
  const panels = () => header.children.filter(c => c.classList.contains('nav-morph')).length;
  return { api: context.TeacherNavMorph, header, nav, groups, panel, panels, document, setComputed: v => { computed = v; }, winListeners, timers };
}

test('attach makes exactly one aria-hidden panel in .header-inner and marks the nav; attaching again does not pile up', () => {
  const t = setup();
  t.api.attach(t.nav);
  assert.equal(t.panels(), 1);
  assert.equal(t.panel().attrs['aria-hidden'], 'true');
  assert.equal(t.nav.dataset.morph, 'on');
  assert.equal(t.panel().style.opacity, '0');
  const first = t.panel();
  t.api.attach(t.nav);
  assert.equal(t.panels(), 1);
  assert.notEqual(t.panel(), first);
  assert.equal(t.winListeners.resize.length, 1);
  t.api.detach(t.nav);
  assert.equal(t.panels(), 0);
  assert.equal(t.nav.dataset.morph, undefined);
});

test('place: the PC top bar box takes the track left and width and starts at the track bottom (padding gives the 6px)', () => {
  const t = setup();
  t.api.attach(t.nav);
  const g = t.groups[0];
  t.api.place(g.wrap, g.menu);
  assert.equal(g.menu.style.left, '-100px');
  assert.equal(g.menu.style.width, '600px');
  assert.equal(g.menu.style.right, 'auto');
  assert.equal(g.menu.style.top, '46px');
});

test('place: the dock opens upward from the track top, and the phone fixes left/right to the track ends', () => {
  const d = setup({ dock: true });
  d.api.attach(d.nav);
  d.api.place(d.groups[0].wrap, d.groups[0].menu);
  assert.equal(d.groups[0].menu.style.top, 'auto');
  assert.equal(d.groups[0].menu.style.bottom, '46px');
  const p = setup({ phone: true });
  p.api.attach(p.nav);
  p.api.place(p.groups[0].wrap, p.groups[0].menu);
  const s = p.groups[0].menu.style;
  assert.equal(s.left, '10px');
  assert.equal(s['!left'], 'important');
  assert.equal(s.right, '10px');
  assert.equal(s['!right'], 'important');
  assert.equal(s.top, '176px');
  assert.equal(s['--nav-menu-top'], '176px');
});

test('place and open do nothing in high contrast', () => {
  const t = setup({ hc: true });
  t.api.attach(t.nav);
  const g = t.groups[0];
  t.api.place(g.wrap, g.menu);
  assert.equal(g.menu.style.left, undefined);
  assert.equal(g.menu.style.width, undefined);
  t.api.open(g.wrap, g.menu, {});
  assert.equal(t.panel().animations.length, 0);
  assert.equal(t.panel().style.opacity, '0');
});

test('open grows the panel from the track rectangle to the wrapped rectangle with the card curve', () => {
  const t = setup();
  t.api.attach(t.nav);
  const g = t.groups[0];
  t.api.open(g.wrap, g.menu, {});
  const p = t.panel();
  assert.equal(p.animations.length, 1);
  const [from, to] = p.animations[0].frames;
  assert.deepEqual([from.top, from.left, from.width, from.height, from.opacity, from.borderRadius], ['5px', '200px', '600px', '50px', 0, '25px']);
  assert.deepEqual([to.top, to.left, to.width, to.height, to.opacity, to.borderRadius], ['5px', '200px', '600px', '375px', 1, '24px']);
  assert.equal(p.animations[0].opts.duration, 380);
  assert.equal(p.animations[0].opts.easing, 'cubic-bezier(.3, 1.25, .5, 1)');
  assert.equal(p.style.height, '375px');
  assert.equal(p.style.opacity, '1');
  const content = g.inner.animations[0];
  assert.equal(content.opts.delay, 120);
  assert.equal(content.opts.duration, 220);
  assert.equal(content.frames[0].transform, 'translateY(-6px)');
});

test('the dock content slides up from below because the panel grows upward', () => {
  const t = setup({ dock: true, innerRect: rect(300, -300, 900, 19) });
  t.api.attach(t.nav);
  t.api.open(t.groups[0].wrap, t.groups[0].menu, {});
  assert.equal(t.groups[0].inner.animations[0].frames[0].transform, 'translateY(6px)');
  const box = t.panel().animations[0].frames[1];
  assert.equal(box.top, '-320px', 'the panel reaches above the bar');
  assert.equal(box.height, '375px', 'and ends at the track bottom');
});

test('switching groups keeps the panel open, continues from where it is and fades a clone of the old content', () => {
  const t = setup();
  t.api.attach(t.nav);
  const [a, b] = t.groups;
  t.api.open(a.wrap, a.menu, {});
  t.setComputed({ top: '5px', left: '200px', width: '600px', height: '200px', borderTopLeftRadius: '24px', opacity: '0.8' });
  t.api.open(b.wrap, b.menu, { switching: true });
  const p = t.panel();
  assert.equal(p.animations.length, 2);
  assert.equal(p.animations[0].playState, 'idle', 'the first motion was cancelled');
  assert.equal(p.animations[1].frames[0].height, '200px', 'goes on from the running size');
  assert.equal(p.animations[1].frames[1].height, '175px');
  assert.equal(p.style.opacity, '1', 'never closed');
  assert.equal(p.children.length, 1, 'one clone of the old content');
  const ghost = p.children[0];
  assert.equal(ghost.attrs['aria-hidden'], 'true');
  assert.equal(ghost.attrs.inert, '');
  assert.equal(ghost.style.pointerEvents, 'none');
  assert.equal(ghost.animations[0].opts.duration, 150);
  assert.equal(ghost.animations[0].frames.map(f => f.opacity).join(), '1,0');
  assert.equal(ghost.querySelectorAll('[id]').length, 0, 'duplicate ids are removed');
  ghost.animations[0].onfinish();
  assert.equal(p.children.length, 0, 'the clone is removed after the fade');
  assert.equal(b.inner.animations.length, 1, 'new content fades in');
});

test('close folds the panel into the track rectangle and fades it out', () => {
  const t = setup();
  t.api.attach(t.nav);
  const g = t.groups[0];
  t.api.open(g.wrap, g.menu, {});
  t.api.close(g.menu, {});
  const p = t.panel();
  const to = p.animations[1].frames[1];
  assert.deepEqual([to.top, to.height, to.opacity, to.borderRadius], ['5px', '50px', 0, '25px']);
  assert.equal(p.animations[1].opts.duration, 260);
  assert.equal(p.style.opacity, '0');
  const n = p.animations.length;
  t.api.close(g.menu, {});
  assert.equal(p.animations.length, n, 'closing twice does nothing');
});

test('an immediate close does not animate', () => {
  const t = setup();
  t.api.attach(t.nav);
  const g = t.groups[0];
  t.api.open(g.wrap, g.menu, {});
  t.api.close(g.menu, { immediate: true });
  assert.equal(t.panel().animations.length, 1);
  assert.equal(t.panel().style.opacity, '0');
});

test('prefers-reduced-motion: nothing is animated and no clone is made', () => {
  const t = setup({ reduced: true });
  t.api.attach(t.nav);
  const [a, b] = t.groups;
  t.api.open(a.wrap, a.menu, {});
  assert.equal(t.panel().style.height, '375px');
  t.api.open(b.wrap, b.menu, { switching: true });
  assert.equal(t.panel().children.length, 0);
  t.api.close(b.menu, {});
  assert.equal(t.panel().style.opacity, '0');
  t.groups.forEach(g => { assert.equal(g.inner.animations.length, 0); });
  assert.equal(t.panel().animations.length, 0);
  b.inner.emit('pointerover', { pointerType: 'mouse', target: b.items[2] });
  assert.equal(b.inner.children[0].animations.length, 0);
});

test('the highlight rests on the current item, follows the pointer and goes back when the pointer leaves', () => {
  const t = setup();
  t.api.attach(t.nav);
  const g = t.groups[0];
  t.api.open(g.wrap, g.menu, {});
  const glow = g.inner.children[0];
  assert.ok(glow.classList.contains('nav-item-glow'));
  assert.equal(glow.attrs['aria-hidden'], 'true');
  assert.equal(glow.style.transform, 'translate(108px,58px)');
  assert.equal(glow.style.opacity, '1');
  assert.equal(glow.animations.length, 0, 'first appearance is in place');
  g.inner.emit('pointerover', { pointerType: 'mouse', target: g.items[2] });
  assert.equal(glow.style.transform, 'translate(208px,108px)');
  assert.equal(glow.style.width, '90px');
  assert.equal(glow.animations.length, 1);
  assert.equal(glow.animations[0].opts.duration, 180);
  g.inner.emit('pointerover', { pointerType: 'touch', target: g.items[0] });
  assert.equal(glow.style.transform, 'translate(208px,108px)', 'touch hover does not move it');
  g.inner.emit('focusin', { target: g.items[0] });
  assert.equal(glow.style.transform, 'translate(8px,8px)');
  g.inner.emit('pointerleave', { pointerType: 'mouse' });
  assert.equal(glow.style.transform, 'translate(108px,58px)');
  delete g.items[1].attrs['aria-current'];
  g.inner.emit('pointerleave', { pointerType: 'mouse' });
  assert.equal(glow.style.opacity, '0', 'no current item: it fades');
});

test('a resize fits the open panel again without motion', () => {
  const t = setup();
  t.api.attach(t.nav);
  const g = t.groups[0];
  t.api.open(g.wrap, g.menu, {});
  const n = t.panel().animations.length;
  t.winListeners.resize.forEach(f => f());
  assert.equal(t.panel().animations.length, n);
  assert.equal(t.panel().style.height, '375px');
  assert.equal(g.menu.style.width, '600px');
});

// ---- essay.js open/close rules ------------------------------------------------------

function essayHarness({ morph, role = 'teacher' }) {
  const start = essaySource.indexOf('function bindTeacherNavLeave(nav){');
  const end = essaySource.indexOf('function credentialModal');
  assert.ok(start > 0 && end > start);
  const timers = [];
  const doc = node();
  doc.activeElement = null;
  doc.body = node();
  const docListeners = {};
  doc.addEventListener = (t, f) => { (docListeners[t] ||= []).push(f); };
  const nav = node();
  if (morph) nav.dataset.morph = 'on';
  const mk = id => {
    const wrap = node({ parentElement: nav, id, getBoundingClientRect: () => rect(0, 0, 10, 10) });
    const trigger = node({ parentNode: wrap, isTrigger: true });
    const menu = node({ parentNode: wrap });
    const inner = node();
    inner.classList.add('nav-dropdown-inner');
    menu.append(inner);
    wrap.append(trigger); wrap.append(menu); nav.append(wrap);
    return { wrap, trigger, menu };
  };
  const A = mk('a'), B = mk('b');
  const hookCalls = [];
  const context = {
    console, Math, Array, Map, Object,
    document: doc,
    role,
    $: id => (id === 'primary-nav' ? nav : null),
    setTimeout: (fn, ms) => { const t = { fn, ms, done: false }; timers.push(t); return t; },
    clearTimeout: t => { if (t) t.done = true; },
    matchMedia: () => ({ matches: false }),
    addEventListener() {},
    TeacherNavMorph: morph ? {
      place: wrap => hookCalls.push('place:' + wrap.id),
      open: (wrap, menu, o) => hookCalls.push('open:' + wrap.id + ':' + !!o.switching),
      close: (menu, o) => hookCalls.push('close:' + (menu === A.menu ? 'a' : 'b') + ':' + !!o.immediate),
    } : undefined,
  };
  context.window = context;
  vm.createContext(context);
  vm.runInContext('let primaryNavOpen = null; let navHoverCloseTimer = null; const navHideTimers = new Map();\n' + essaySource.slice(start, end)
    + '\nthis.api = { bindPrimaryNavGroup, bindTeacherNavLeave, openPrimaryNav, closePrimaryNav, isOpen: () => (primaryNavOpen ? primaryNavOpen.wrap.id : null) };', context);
  context.api.bindTeacherNavLeave(nav);
  context.api.bindPrimaryNavGroup(A.wrap, A.trigger, A.menu);
  context.api.bindPrimaryNavGroup(B.wrap, B.trigger, B.menu);
  const run = ms => { for (const t of timers.filter(t => !t.done && t.ms <= ms)) { t.done = true; t.fn(); } };
  const pendingMs = () => timers.filter(t => !t.done && t.ms === 130).length;
  return { api: context.api, nav, A, B, doc, docListeners, hookCalls, run, pendingMs };
}
const mouse = (extra = {}) => ({ pointerType: 'mouse', ...extra });

test('essay.js (teacher, morph): leaving a group into the bar does not close; leaving the whole bar closes after 130ms', () => {
  const h = essayHarness({ morph: true });
  h.A.wrap.emit('pointerenter', mouse());
  assert.equal(h.api.isOpen(), 'a');
  h.A.wrap.emit('pointerleave', mouse({ relatedTarget: h.B.wrap }));
  h.A.wrap.emit('pointerleave', mouse({ relatedTarget: h.nav }));
  assert.equal(h.pendingMs(), 0, 'no timer from the group handler');
  h.run(1000);
  assert.equal(h.api.isOpen(), 'a');
  h.nav.emit('pointerleave', mouse({ relatedTarget: null }));
  assert.equal(h.pendingMs(), 1, 'exactly one timer');
  h.run(129);
  assert.equal(h.api.isOpen(), 'a');
  h.run(130);
  assert.equal(h.api.isOpen(), null);
});

test('essay.js (teacher, morph): coming back before 130ms cancels; focus inside the bar keeps it open; no duplicate handler', () => {
  const h = essayHarness({ morph: true });
  h.A.wrap.emit('pointerenter', mouse());
  h.nav.emit('pointerleave', mouse());
  h.nav.emit('pointerenter', mouse());
  h.run(1000);
  assert.equal(h.api.isOpen(), 'a');
  h.doc.activeElement = h.A.trigger;
  h.nav.emit('pointerleave', mouse());
  h.run(1000);
  assert.equal(h.api.isOpen(), 'a', 'focus inside the bar');
  h.api.bindTeacherNavLeave(h.nav);
  h.api.bindTeacherNavLeave(h.nav);
  assert.equal(h.nav.count('pointerleave'), 1);
  assert.equal(h.nav.count('pointerenter'), 1);
});

test('essay.js (teacher, morph): another group switches without a morph close; the three hooks fire in order', () => {
  const h = essayHarness({ morph: true });
  h.A.wrap.emit('pointerenter', mouse());
  h.B.wrap.emit('pointerenter', mouse());
  assert.equal(h.api.isOpen(), 'b');
  assert.deepEqual(h.hookCalls, ['place:a', 'open:a:false', 'place:b', 'open:b:true']);
  h.api.closePrimaryNav();
  assert.equal(h.hookCalls.at(-1), 'close:b:false');
  h.A.wrap.emit('pointerenter', mouse());
  h.api.closePrimaryNav({ immediate: true });
  assert.equal(h.hookCalls.at(-1), 'close:a:true');
});

test('essay.js (teacher, morph): pressing another trigger does not close; pressing elsewhere does', () => {
  const h = essayHarness({ morph: true });
  h.A.wrap.emit('pointerenter', mouse());
  const press = target => { target.closest = sel => (sel === '#primary-nav .nav-trigger' && target.isTrigger ? target : null); h.docListeners.pointerdown.forEach(f => f({ target })); };
  press(h.B.trigger);
  assert.equal(h.api.isOpen(), 'a');
  press(node());
  assert.equal(h.api.isOpen(), null);
});

test('essay.js (student, no mark): the old rules stay, and the morph module is never called', () => {
  const h = essayHarness({ morph: false, role: 'student' });
  h.A.wrap.emit('pointerenter', mouse());
  h.A.wrap.emit('pointerleave', mouse({ relatedTarget: h.B.wrap }));
  assert.equal(h.pendingMs(), 1, 'the group handler closes after 130ms as before');
  h.run(130);
  assert.equal(h.api.isOpen(), null);
  h.A.wrap.emit('pointerenter', mouse());
  h.B.wrap.emit('pointerenter', mouse());
  assert.equal(h.api.isOpen(), 'b');
  const press = target => { target.closest = () => (target.isTrigger ? target : null); h.docListeners.pointerdown.forEach(f => f({ target })); };
  press(h.A.trigger);
  assert.equal(h.api.isOpen(), null, 'pressing another trigger closes first, as before');
});

test('essay.js (teacher without the module loaded): no data-morph mark, old rules, no errors', () => {
  const h = essayHarness({ morph: false });
  h.A.wrap.emit('pointerenter', mouse());
  h.B.wrap.emit('pointerenter', mouse());
  h.api.closePrimaryNav();
  assert.equal(h.api.isOpen(), null);
});
