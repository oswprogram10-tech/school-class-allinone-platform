'use strict';
// Controlled VM checks for the teacher login meadow transition. The 3D scene is a
// fake: no WebGL, network, browser, real account or deployment is involved.
// Slow devices (software rendering, weak school PCs) may draw only a frame a
// second; the dashboard must still appear within a fixed wall-clock limit.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = '/tmp/claude-0/-home-user-school-class-allinone-platform/475ad524-fdd2-5bcd-95af-6ac29b765f8e/scratchpad/wt_new';
const original = fs.readFileSync(path.join(root, '학생용_프로그램/teacher-meadow.js'), 'utf8');
// vm scripts cannot use import() without an experimental flag; route the one scene import to the fake.
const source = original.replace('import(SCENE_URL)', 'importScene(SCENE_URL)');
assert.equal(source.split('importScene(SCENE_URL)').length, 2, 'the scene is loaded through one import(SCENE_URL)');

function classList() {
  const names = new Set();
  return { add: (...v) => v.forEach(n => names.add(n)), remove: (...v) => v.forEach(n => names.delete(n)), contains: n => names.has(n) };
}
function element(tag) {
  return {
    tagName: tag, classList: classList(), style: {}, dataset: {}, children: [],
    setAttribute() {}, addEventListener() {}, removeEventListener() {}, remove() {}, append(...c) { this.children.push(...c); },
    getContext: () => (tag === 'canvas' ? {} : null),
  };
}

// The fake scene never reaches its reveal moment on its own, like a page drawing about one frame a second.
// asyncScene: createMeadowScene returns a promise (the real one is async). scene: replaces the fake createMeadowScene.
// store: backing object for localStorage. throwStorage: every localStorage call throws. Date is a fake clock the test moves.
async function load({ onLanding = () => {}, asyncScene = false, scene, store = {}, throwStorage = false, rich = false, search = '' } = {}) {
  const timers = [];
  const clock = { now: new Date(2026, 10, 22, 9, 0, 0).getTime() };
  const RealDate = Date;
  const FakeDate = function () { return new RealDate(clock.now); };
  const world = {
    skipped: 0, landing: null, disposed: 0, paused: [], debug: [],
    setWeather() {}, setView() {}, setFpsCap() {}, setPaused(p) { this.paused.push(p); }, setTier() {}, dispose() { this.disposed++; }, info: () => ({ fps: 60, tier: 'high' }),
    playLanding(handlers) { this.landing = handlers; onLanding(handlers); },
    debugLanding(seconds) { this.debug.push(seconds); },
    skip() { if (!this.landing) return; const h = this.landing; this.landing = null; this.skipped++; h.onReveal?.(); h.onDone?.(); },
  };
  const body = element('body');
  const calls = { scenes: 0 };
  const createMeadowScene = scene ? (c, o) => { calls.scenes++; return scene(c, o, world); } : (asyncScene ? async () => { calls.scenes++; return world; } : () => { calls.scenes++; return world; });
  // the weather-place button builds real DOM when the scene goes to the background; any property of this stand-in is another stand-in
  const stub = () => new Proxy(function () {}, { get: (t, k) => (k === 'classList' ? classList() : k === 'style' ? {} : k === 'textContent' || k === 'value' ? '' : stub()), apply: () => stub(), set: () => true });
  const el = rich ? tag => ({ ...element(tag), querySelector: () => stub() }) : element;
  const context = {
    importScene: async () => ({ createMeadowScene }),
    console, URLSearchParams, Promise, Math, JSON, Date: FakeDate, Image: class { set src(v) { this._src = v; } },
    document: { hidden: false, body, createElement: el, addEventListener() {}, removeEventListener() {}, querySelector: () => null, querySelectorAll: () => [] },
    localStorage: throwStorage
      ? { getItem() { throw new Error('blocked'); }, setItem() { throw new Error('blocked'); }, removeItem() {} }
      : { getItem: k => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); }, removeItem: k => { delete store[k]; } },
    location: { search },
    matchMedia: () => ({ matches: false, addEventListener() {} }),
    fetch: async () => ({ ok: false }),
    requestAnimationFrame: fn => fn(),
    setTimeout: (fn, ms, ...args) => { const t = { fn, ms, args, done: false }; timers.push(t); return t; },
    clearTimeout: t => { if (t) t.done = true; },
    setInterval: () => 0, clearInterval() {},
    MutationObserver: class { observe() {} disconnect() {} },
    innerWidth: 1280, innerHeight: 720,
  };
  context.window = context;
  vm.runInNewContext(source, context, { filename: 'teacher-meadow.js' });
  const run = ms => { for (const t of timers.filter(t => !t.done && t.ms <= ms)) { t.done = true; t.fn(...t.args); } };
  return { meadow: context.TeacherMeadow, world, timers, run, calls, store, clock, body, context };
}
const settle = async () => { for (let i = 0; i < 20; i++) await new Promise(r => setImmediate(r)); };
function track(promise) { const state = { settled: false }; promise.then(() => { state.settled = true; }); return state; }


test('repro: essay.js 10s cap calls cancel() during the landing, then the 8s deadline fires', async () => {
  const { meadow, world, timers, run } = await load({});
  const handle = meadow.play();
  await settle();
  run(1000); await settle();
  assert.ok(world.landing, 'landing transition started');
  meadow.cancel();                 // what limitTeacherIntro does when its 10s limit passes
  let thrown = null;
  try { run(8000); } catch (e) { thrown = e; }   // the play()+8s deadline: handle.skip()
  console.log('THROWN:', thrown && thrown.message);
  assert.ok(thrown, 'expected the null canvas error');
});
