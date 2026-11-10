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
const root = path.resolve(__dirname, '..');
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
    tagName: tag, classList: classList(), style: {}, children: [],
    setAttribute() {}, addEventListener() {}, removeEventListener() {}, remove() {}, append(...c) { this.children.push(...c); },
    getContext: () => (tag === 'canvas' ? {} : null),
  };
}

// The fake scene never reaches its reveal moment on its own, like a page drawing about one frame a second.
async function load({ onLanding = () => {} } = {}) {
  const timers = [];
  const world = {
    skipped: 0, landing: null,
    setWeather() {}, setView() {}, setFpsCap() {}, setPaused() {}, setTier() {}, dispose() {}, info: () => ({ fps: 60, tier: 'high' }),
    playLanding(handlers) { this.landing = handlers; onLanding(handlers); },
    skip() { if (!this.landing) return; const h = this.landing; this.landing = null; this.skipped++; h.onReveal?.(); h.onDone?.(); },
  };
  const body = element('body');
  const context = {
    importScene: async () => ({ createMeadowScene: () => world }),
    console, URLSearchParams, Promise, Math, JSON,
    document: { hidden: false, body, createElement: element, addEventListener() {}, removeEventListener() {} },
    localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
    location: { search: '' },
    matchMedia: () => ({ matches: false }),
    fetch: async () => ({ ok: false }),
    requestAnimationFrame: fn => fn(),
    setTimeout: (fn, ms, ...args) => { const t = { fn, ms, args, done: false }; timers.push(t); return t; },
    clearTimeout: t => { if (t) t.done = true; },
    setInterval: () => 0, clearInterval() {},
    MutationObserver: class { observe() {} },
  };
  context.window = context;
  vm.runInNewContext(source, context, { filename: 'teacher-meadow.js' });
  const run = ms => { for (const t of timers.filter(t => !t.done && t.ms <= ms)) { t.done = true; t.fn(...t.args); } };
  return { meadow: context.TeacherMeadow, world, timers, run };
}
const settle = async () => { for (let i = 0; i < 20; i++) await new Promise(r => setImmediate(r)); };
function track(promise) { const state = { settled: false }; promise.then(() => { state.settled = true; }); return state; }

test('dashboard appears within the wall-clock limit when the scene draws too slowly to reveal', async () => {
  const { meadow, world, timers, run } = await load();
  const handle = meadow.play();
  const reveal = track(handle.reveal), done = track(handle.done);
  await settle();
  run(1000); // weather wait (failed request) passes; the landing starts
  await settle();
  assert.ok(world.landing, 'landing transition started');
  assert.equal(reveal.settled, false, 'still waiting for the scene');
  const limit = timers.find(t => !t.done && t.ms > 1000 && t.ms <= 5000);
  assert.ok(limit, 'a wall-clock limit is armed while the landing plays');
  run(limit.ms);
  await settle();
  assert.equal(world.skipped, 1, 'the existing skip path is used');
  assert.equal(reveal.settled, true);
  assert.equal(done.settled, true);
});

test('a scene that reveals on time disarms the limit and is not skipped', async () => {
  const { meadow, world, timers, run } = await load({ onLanding: h => setImmediate(() => h.onReveal()) });
  const handle = meadow.play();
  const reveal = track(handle.reveal);
  await settle();
  run(1000);
  await settle();
  assert.equal(reveal.settled, true);
  assert.ok(timers.every(t => t.done || t.ms <= 1000), 'no pending limit after a normal reveal');
  run(60000);
  assert.equal(world.skipped, 0);
});
