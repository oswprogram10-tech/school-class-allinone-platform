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

for (const asyncScene of [false, true]) test(`dashboard appears within the wall-clock limit when the scene draws too slowly to reveal (${asyncScene ? 'async' : 'sync'} scene)`, async () => {
  const { meadow, world, timers, run } = await load({ asyncScene });
  const handle = meadow.play();
  const reveal = track(handle.reveal), done = track(handle.done);
  await settle();
  run(1000); // weather wait (failed request) passes; the landing starts
  await settle();
  assert.ok(world.landing, 'landing transition started');
  assert.equal(reveal.settled, false, 'still waiting for the scene');
  const pending = timers.filter(t => !t.done && t.ms > 1000 && t.ms <= 10000).map(t => t.ms).sort((a, b) => a - b);
  assert.deepEqual(pending, [8000, 8500], 'the login deadline (from play) and the landing limit (from the landing start) are both armed');
  run(8000);
  await settle();
  assert.equal(world.skipped, 1, 'the existing skip path is used');
  assert.equal(reveal.settled, true);
  assert.equal(done.settled, true);
  run(8500);
  await settle();
  assert.equal(world.skipped, 1, 'the landing limit does nothing after the deadline already skipped');
});

// GitHub CI (software WebGL, 35 browsers on one runner) showed the scene can take longer than the
// landing limit just to load and build; the login deadline counts from play() so it still holds.
test('login deadline: the dashboard appears after 8s even when the scene is still being made, and the scene then fades in behind it', async () => {
  let release;
  const { meadow, world, body, timers, run } = await load({ rich: true, scene: (c, o, w) => new Promise(r => { release = () => r(w); }) });
  const handle = meadow.play();
  const reveal = track(handle.reveal), done = track(handle.done);
  await settle();
  const deadline = timers.find(t => !t.done && t.ms === 8000);
  assert.ok(deadline, 'the deadline is armed when play() starts, before the scene exists');
  run(8000);
  await settle();
  assert.equal(reveal.settled, true, 'the login view is released at the deadline');
  handle.toBackground(); // essay.js does this on reveal; there is no canvas to move yet
  release();
  await settle();
  run(1000); // weather wait
  await settle();
  assert.equal(world.landing, null, 'the landing is not started after the dashboard is already up');
  const canvas = body.children.find(c => c.tagName === 'canvas');
  assert.ok(canvas.classList.contains('is-background'), 'the late scene is the dashboard background');
  assert.equal(canvas.classList.contains('is-intro') || canvas.classList.contains('is-preparing'), false, 'never shown as the intro');
  assert.equal(done.settled, true);
});

test('login deadline: a reveal before 8s disarms it', async () => {
  const { meadow, world, timers, run } = await load({ onLanding: h => setImmediate(() => h.onReveal()) });
  const handle = meadow.play();
  const reveal = track(handle.reveal);
  await settle();
  run(1000);
  await settle();
  assert.equal(reveal.settled, true);
  assert.equal(timers.find(t => t.ms === 8000).done, true, 'deadline cleared');
  run(8000);
  assert.equal(world.skipped, 0);
});

for (const asyncScene of [false, true]) test(`a scene that reveals on time disarms the limit and is not skipped (${asyncScene ? 'async' : 'sync'} scene)`, async () => {
  const { meadow, world, timers, run } = await load({ asyncScene, onLanding: h => setImmediate(() => h.onReveal()) });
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

// ---- quick entry (same-day second login) and scene preparation ----
test('introDue: true at first, false once the landing started the same day, true again on a new day', async () => {
  const { meadow, run, clock, store } = await load();
  assert.equal(meadow.introDue(), true);
  meadow.play();
  await settle();
  run(1000);
  await settle();
  assert.equal(store['thinkgrow-meadow-intro-day'], '2026-11-22');
  assert.equal(meadow.introDue(), false);
  clock.now = new Date(2026, 10, 22, 23, 59, 59).getTime();
  assert.equal(meadow.introDue(), false, 'still the same local day');
  clock.now = new Date(2026, 10, 23, 0, 0, 1).getTime();
  assert.equal(meadow.introDue(), true);
});

test('introDue: false when the background is still or off, true when storage cannot be read', async () => {
  assert.equal((await load({ store: { 'thinkgrow-meadow': 'still' } })).meadow.introDue(), false);
  assert.equal((await load({ store: { 'thinkgrow-meadow': 'off' } })).meadow.introDue(), false);
  assert.equal((await load({ throwStorage: true })).meadow.introDue(), true);
});

test('the intro day is not stored when the scene could not be used (photo fallback)', async () => {
  const { meadow, store } = await load({ scene: () => { throw new Error('webgl-unavailable'); } });
  meadow.play();
  await settle();
  assert.equal('thinkgrow-meadow-intro-day' in store, false);
  assert.equal(meadow.introDue(), true);
});

test('prepare() before play(): the scene is created once and shown as the intro canvas', async () => {
  const { meadow, world, run, calls, body } = await load({ asyncScene: true });
  meadow.prepare();
  await settle();
  assert.equal(calls.scenes, 1);
  const canvas = body.children[0];
  assert.ok(canvas.classList.contains('is-preparing'), 'hidden while preparing');
  assert.equal(canvas.classList.contains('is-intro'), false);
  assert.deepEqual(world.paused, [true], 'prepared scene waits paused');
  const handle = meadow.play();
  await settle();
  run(1000);
  await settle();
  assert.equal(calls.scenes, 1, 'play() reuses the prepared scene');
  assert.ok(world.landing, 'landing started');
  assert.ok(canvas.classList.contains('is-intro'));
  assert.equal(canvas.classList.contains('is-preparing'), false);
  assert.ok(handle.reveal);
});

test('prepare() and play() while the scene is still being made share one creation', async () => {
  let release;
  const { meadow, world, run, calls } = await load({ scene: (c, o, w) => new Promise(r => { release = () => r(w); }) });
  meadow.prepare();
  await settle();
  meadow.play();
  await settle();
  assert.equal(calls.scenes, 1);
  release();
  await settle();
  run(1000);
  await settle();
  assert.equal(calls.scenes, 1);
  assert.ok(world.landing);
});

test('prepare() does nothing on a day the intro was already shown', async () => {
  const { meadow, calls } = await load({ store: { 'thinkgrow-meadow-intro-day': '2026-11-22' } });
  meadow.prepare();
  await settle();
  assert.equal(calls.scenes, 0);
});

test('cancel() while the scene is being made: it is cancelled, cleaned up and never shown', async () => {
  let opts, release;
  const { meadow, world, calls, body } = await load({ scene: (c, o, w) => new Promise(r => { opts = o; release = () => r(o.isCancelled() ? null : w); }) });
  meadow.prepare();
  await settle();
  const canvas = body.children[0];
  const handle = meadow.play();
  const reveal = track(handle.reveal);
  await settle();
  meadow.cancel();
  assert.equal(opts.isCancelled(), true, 'the build is told to stop');
  release();
  await settle();
  assert.equal(reveal.settled, true, 'the waiting login view is released');
  assert.equal(world.landing, null);
  assert.equal(canvas.classList.contains('is-intro'), false);
  assert.equal(canvas.classList.contains('is-background'), false);
  assert.equal(meadow.world, null);
  assert.equal(meadow.mode, 'none');
  assert.equal(calls.scenes, 1);
});

test('a scene finished after cancel() (ignores the signal) is disposed', async () => {
  let release;
  const { meadow, world } = await load({ scene: (c, o, w) => new Promise(r => { release = () => r(w); }) });
  meadow.prepare();
  await settle();
  meadow.cancel();
  release();
  await settle();
  assert.equal(world.disposed, 1);
  assert.equal(meadow.world, null);
});

test('quick entry: the background is made after the dashboard and fades in; the full intro does not fade', async () => {
  const quick = await load({ rich: true, asyncScene: true, store: { 'thinkgrow-meadow-intro-day': '2026-11-22' } });
  assert.equal(quick.meadow.introDue(), false);
  quick.meadow.resume();
  await settle();
  const canvas = quick.body.children.find(c => c.tagName === 'canvas');
  assert.ok(canvas.classList.contains('is-background'));
  assert.ok(canvas.classList.contains('is-fading-in'), 'fades in behind the dashboard');
  assert.equal(canvas.classList.contains('is-preparing'), false);
  assert.deepEqual(quick.world.paused.filter(Boolean), [], 'not left paused');

  const full = await load({ rich: true, asyncScene: true });
  const handle = full.meadow.play();
  await settle();
  full.run(1000);
  await settle();
  handle.toBackground();
  const fullCanvas = full.body.children.find(c => c.tagName === 'canvas');
  assert.ok(fullCanvas.classList.contains('is-background'));
  assert.equal(fullCanvas.classList.contains('is-fading-in'), false, 'after the full intro the change is immediate');
});

test('reduced motion: nothing is prepared, and the scene goes to the background without being left paused', async () => {
  const { meadow, world, body, context } = await load({ rich: true, asyncScene: true });
  context.matchMedia = () => ({ matches: true, addEventListener() {} });
  assert.equal(meadow.introDue(), false);
  meadow.prepare();
  await settle();
  assert.equal(body.children.length, 0);
  const handle = meadow.play();
  await settle();
  await handle.reveal;
  handle.toBackground();
  assert.deepEqual(world.paused.filter(Boolean), []);
});

test('essay.js login uses the quick entry only when introDue() is false', () => {
  const essay = fs.readFileSync(path.join(root, '학생용_프로그램/essay.js'), 'utf8');
  assert.match(essay, /function teacherIntroSkipped\(\)\{return typeof TeacherMeadow==='undefined'\|\|TeacherMeadow\.introDue\?\.\(\)===false;\}/);
  assert.match(essay, /if\(teacherIntroSkipped\(\)\)\{loginIntro=\{reveal:Promise\.resolve\(\),leaf\};\}else\{if\(typeof TeacherMeadow!=='undefined'\)TeacherMeadow\.prepare\?\.\(\);const intro=playTeacherLoginSuccess/);
});

// ---- essay.js: the whole login intro (2D leaf, then the 3D landing) has a 10s limit from login success ----
// GitHub CI showed the 2D leaf itself never finishing when frames are very slow (its flight advances per frame).
function loadIntroLimit() {
  const essay = fs.readFileSync(path.join(root, '학생용_프로그램/essay.js'), 'utf8');
  const limit = /const TEACHER_LOGIN_INTRO_LIMIT_MS=(\d+);/.exec(essay);
  const fn = /function limitTeacherIntro\([\s\S]*?\r?\n\}\r?\n/.exec(essay);
  assert.ok(limit && fn, 'limitTeacherIntro and its limit are in essay.js');
  const timers = [], meadowCalls = [];
  const context = {
    Promise,
    setTimeout: (f, ms) => { const t = { f, ms, done: false }; timers.push(t); return t; },
    clearTimeout: t => { if (t) t.done = true; },
    TeacherMeadow: { cancel: () => meadowCalls.push('cancel') },
  };
  vm.runInNewContext(`const TEACHER_LOGIN_INTRO_LIMIT_MS=${limit[1]};${fn[0]};this.limitTeacherIntro=limitTeacherIntro;`, context);
  const run = () => { for (const t of timers.filter(t => !t.done)) { t.done = true; t.f(); } };
  return { limitTeacherIntro: context.limitTeacherIntro, ms: Number(limit[1]), timers, run, meadowCalls };
}

test('login intro limit: a leaf that never finishes still releases the dashboard after 10s and drops the intro', async () => {
  const { limitTeacherIntro, ms, timers, run, meadowCalls } = loadIntroLimit();
  assert.equal(ms, 10000);
  const state = { cancelled: false }, leaf = {};
  const intro = limitTeacherIntro(new Promise(() => {}), state, leaf);
  assert.equal(intro.leaf, leaf);
  const reveal = track(intro.reveal);
  await settle();
  assert.equal(reveal.settled, false);
  assert.deepEqual(timers.map(t => t.ms), [10000]);
  run();
  await settle();
  assert.equal(reveal.settled, true, 'dashboard released at the limit');
  assert.equal(state.cancelled, true, 'the 3D landing is not started afterwards (onExitNear checks this)');
  assert.deepEqual(meadowCalls, ['cancel'], 'a started or prepared scene is cleared; resume() puts the background back');
  const back = track(intro.toBackground());
  await settle();
  assert.equal(back.settled, true, 'finishLoginView does not wait for the stuck intro');
});

test('login intro limit: an intro that reveals in time is untouched', async () => {
  const { limitTeacherIntro, timers, run, meadowCalls } = loadIntroLimit();
  const state = { cancelled: false };
  let moved = 0;
  const intro = limitTeacherIntro(Promise.resolve({ reveal: Promise.resolve(), toBackground: () => { moved++; } }), state, {});
  await intro.reveal;
  await settle();
  assert.equal(timers[0].done, true, 'limit cleared');
  run();
  assert.equal(state.cancelled, false);
  assert.deepEqual(meadowCalls, []);
  await intro.toBackground();
  assert.equal(moved, 1);
});

test('essay.js login wraps the teacher intro in the limit', () => {
  const essay = fs.readFileSync(path.join(root, '학생용_프로그램/essay.js'), 'utf8');
  assert.match(essay, /const intro=playTeacherLoginSuccess\(leaf,introState\);loginIntro=limitTeacherIntro\(intro,introState,leaf\);/);
});

test('essay.js writes thinkgrow-login-at on a new teacher login and clears it on logout (SHOWENTER)', () => {
  const essay = fs.readFileSync(path.join(root, '학생용_프로그램/essay.js'), 'utf8');
  assert.match(essay, /succeeded=true;if\(!resumeSession&&authenticated\?\.role==='teacher'\)\{try\{sessionStorage\.setItem\('thinkgrow-login-at',String\(Date\.now\(\)\)\);\}catch\(_\)\{\}\}/);
  assert.match(essay, /await api\('logout',\{\}\);try\{sessionStorage\.removeItem\('thinkgrow-login-at'\);\}catch\(_\)\{\}/);
  assert.equal((essay.match(/thinkgrow-login-at/g) || []).length, 2);
});

// ---- 확인용 훅: 주소에 ?meadow-debug=1 이 있을 때만 TeacherMeadow.debugLanding 이 열린다 ----
test('debugLanding exists only with ?meadow-debug=1', async () => {
  assert.equal((await load()).meadow.debugLanding, undefined);
  assert.equal((await load({ search: '?meadow-debug=0' })).meadow.debugLanding, undefined);
  assert.equal(typeof (await load({ search: '?meadow-debug=1' })).meadow.debugLanding, 'function');
  assert.equal(typeof (await load({ search: '?x=1&meadow-debug=1' })).meadow.debugLanding, 'function');
});

test('debugLanding: makes the scene if needed, lifts the canvas above the page and draws that moment without playing the landing', async () => {
  const { meadow, world, body, calls } = await load({ rich: true, asyncScene: true, search: '?meadow-debug=1' });
  assert.equal(await meadow.debugLanding(2.5), true);
  const canvas = body.children.find(c => c.tagName === 'canvas');
  assert.equal(calls.scenes, 1);
  assert.deepEqual(world.debug, [2.5]);
  assert.ok(canvas.classList.contains('is-intro') && canvas.classList.contains('is-visible'));
  assert.equal(canvas.classList.contains('is-preparing'), false);
  assert.equal(canvas.style.transition, 'none', 'no fade: the frame is visible at once');
  assert.equal(world.landing, null, 'the landing itself is not played, so onReveal/onDone are never called');
  await meadow.debugLanding(0.3);
  assert.equal(calls.scenes, 1, 'the same scene is reused');
  assert.deepEqual(world.debug, [2.5, 0.3]);
});

test('debugLanding while the dashboard is up: shows over it, and null puts the background back', async () => {
  const { meadow, world, body } = await load({ rich: true, asyncScene: true, search: '?meadow-debug=1' });
  const handle = meadow.play();
  await settle();
  handle.toBackground();
  const canvas = body.children.find(c => c.tagName === 'canvas');
  assert.ok(canvas.classList.contains('is-background'));
  await meadow.debugLanding(4);
  assert.ok(canvas.classList.contains('is-intro') && !canvas.classList.contains('is-background'));
  await meadow.debugLanding(null);
  assert.deepEqual(world.debug, [4, null]);
  assert.ok(canvas.classList.contains('is-background'));
  assert.equal(canvas.classList.contains('is-intro') || canvas.classList.contains('is-visible'), false);
  assert.equal(canvas.style.transition, '');
});

test('debugLanding returns false when the 3D scene cannot be used', async () => {
  const { meadow } = await load({ search: '?meadow-debug=1', store: { 'thinkgrow-meadow': 'off' } });
  assert.equal(await meadow.debugLanding(1), false);
});

// 착륙 연출 도중 장면이 걷히면(essay.js의 10초 상한이 cancel()을 부른다) 타이머와 리스너가 남지 않아야 한다.
test('cancel during the landing: the 8s deadline does not throw and reveal/done are released', async () => {
  const { meadow, world, run } = await load({});
  const handle = meadow.play();
  const reveal = track(handle.reveal), done = track(handle.done);
  await settle();
  run(1000); await settle();
  assert.ok(world.landing, 'landing started');
  meadow.cancel();
  assert.doesNotThrow(() => run(8000));
  await settle();
  assert.equal(reveal.settled, true);
  assert.equal(done.settled, true);
});

test('cancel during the landing: the keydown and visibilitychange listeners on document are removed', async () => {
  const { meadow, world, run, context } = await load({});
  const added = [], removed = [];
  context.document.addEventListener = (type, fn, opt) => added.push({ type, fn, opt });
  context.document.removeEventListener = (type, fn, opt) => removed.push({ type, fn, opt });
  meadow.play();
  await settle();
  run(1000); await settle();
  assert.ok(world.landing, 'landing started');
  for (const type of ['keydown', 'visibilitychange']) {
    assert.ok(added.some(a => a.type === type), type + ' listener added');
  }
  meadow.cancel();
  for (const type of ['keydown', 'visibilitychange']) {
    const a = added.find(x => x.type === type);
    assert.ok(removed.some(r => r.type === type && r.fn === a.fn && r.opt === a.opt), type + ' listener removed');
  }
});

test('cancel during the landing: handle.skip() afterwards does not call skip() of the removed scene', async () => {
  const { meadow, world, run } = await load({});
  const handle = meadow.play();
  await settle();
  run(1000); await settle();
  assert.ok(world.landing, 'landing started');
  meadow.cancel();
  handle.skip();
  assert.equal(world.skipped, 0);
});

test('cancel during the landing: the click listener on the canvas is removed from that same canvas', async () => {
  const { meadow, world, run, context } = await load({});
  const made = context.document.createElement, clicks = { added: [], removed: [] };
  context.document.createElement = (tag) => {
    const node = made(tag);
    if (tag === 'canvas') {
      node.addEventListener = (type, fn) => clicks.added.push({ node, type, fn });
      node.removeEventListener = (type, fn) => clicks.removed.push({ node, type, fn });
    }
    return node;
  };
  meadow.play();
  await settle();
  run(1000); await settle();
  assert.ok(world.landing, 'landing started');
  const click = clicks.added.find(a => a.type === 'click');
  assert.ok(click, 'click listener added to the canvas');
  meadow.cancel();
  assert.ok(clicks.removed.some(r => r.type === 'click' && r.fn === click.fn && r.node === click.node), 'click listener removed');
});

test('a second play() during the landing first clears the timers and listeners of the earlier one', async () => {
  const { meadow, world, run, context } = await load({});
  const added = [], removed = [];
  context.document.addEventListener = (type, fn, opt) => added.push({ type, fn, opt });
  context.document.removeEventListener = (type, fn, opt) => removed.push({ type, fn, opt });
  const first = meadow.play();
  const reveal = track(first.reveal), done = track(first.done);
  await settle();
  run(1000); await settle();
  assert.ok(world.landing, 'first landing started');
  const firstKey = added.find(a => a.type === 'keydown');
  const second = meadow.play();
  await settle();
  run(1000); await settle();
  assert.equal(reveal.settled, true, 'the earlier reveal is released');
  assert.equal(done.settled, true, 'the earlier done is released');
  assert.ok(removed.some(r => r.type === 'keydown' && r.fn === firstKey.fn), 'the earlier keydown listener is removed');
  assert.equal(added.filter(a => a.type === 'keydown').length, 2, 'the second landing has its own listener');
  // the second landing is still cleaned up when the scene is removed
  const secondKey = added.filter(a => a.type === 'keydown').at(-1);
  meadow.cancel();
  assert.ok(removed.some(r => r.type === 'keydown' && r.fn === secondKey.fn), 'the later keydown listener is removed on cancel');
  assert.doesNotThrow(() => run(8000));
  void second;
});

// ---- the 10s limit must not outlive a login whose post-login step failed (plan 1-4b) ----
// onsubmit's catch (after the teacher login itself succeeded) does: introState.cancelled=true; TeacherMeadow.cancel(); loginIntro=null.
test('login intro limit: after a failed post-login step the 10s timer must not cancel the meadow again', async () => {
  const { limitTeacherIntro, timers, run, meadowCalls } = loadIntroLimit();
  const state = { cancelled: false };
  const intro = limitTeacherIntro(new Promise(() => {}), state, {});
  assert.equal(timers.filter(t => !t.done).length, 1, 'the limit timer is armed');
  // what the catch path does
  state.cancelled = true;
  meadowCalls.push('cancel');
  intro.stop?.();
  run();
  await settle();
  assert.deepEqual(meadowCalls, ['cancel'], 'only the failure handling cancelled; the stale timer stays quiet');
  assert.equal(timers.filter(t => !t.done).length, 0, 'no live timer is left');
});

test('login intro limit: a stale timer of a failed login must not tear down the next login scene (real teacher-meadow.js)', async () => {
  const essay = fs.readFileSync(path.join(root, '학생용_프로그램/essay.js'), 'utf8');
  const limit = /const TEACHER_LOGIN_INTRO_LIMIT_MS=(\d+);/.exec(essay);
  const fn = /function limitTeacherIntro\([\s\S]*?\r?\n\}\r?\n/.exec(essay);
  const { meadow, world, timers: meadowTimers, run: runMeadow, body } = await load({ asyncScene: true });
  const limitTimers = [];
  const context = {
    Promise,
    setTimeout: (f, ms) => { const t = { f, ms, done: false }; limitTimers.push(t); return t; },
    clearTimeout: t => { if (t) t.done = true; },
    TeacherMeadow: meadow,
  };
  vm.runInNewContext(`const TEACHER_LOGIN_INTRO_LIMIT_MS=${limit[1]};${fn[0]};this.limitTeacherIntro=limitTeacherIntro;`, context);
  // first login: intro starts, the post-login step then fails (catch path)
  const state1 = { cancelled: false };
  meadow.prepare();
  await settle();
  const intro1 = context.limitTeacherIntro(new Promise(() => {}), state1, {});
  state1.cancelled = true;
  meadow.cancel();
  intro1.stop?.();
  await settle();
  // second login: a new scene is prepared and played
  meadow.prepare();
  await settle();
  const handle = meadow.play();
  const reveal = track(handle.reveal);
  await settle();
  runMeadow(1000);
  await settle();
  assert.ok(world.landing, 'second landing started');
  const canvas = body.children[body.children.length - 1];
  const before = { mode: meadow.mode, scene: meadow.world !== null, intro: canvas.classList.contains('is-intro') };
  // the old 10s timer fires (if it was left alive)
  for (const t of limitTimers.filter(t => !t.done)) { t.done = true; t.f(); }
  await settle();
  assert.deepEqual({ mode: meadow.mode, scene: meadow.world !== null, intro: canvas.classList.contains('is-intro') }, before, 'the second login scene is untouched');
  assert.equal(world.landing !== null, true, 'the second landing is still running');
  assert.equal(reveal.settled, false, 'the second reveal was not released by the stale timer');
});

test('essay.js login: the failure path stops the 10s limit before dropping the intro', () => {
  const essay = fs.readFileSync(path.join(root, '학생용_프로그램/essay.js'), 'utf8');
  assert.match(essay, /TeacherMeadow\.cancel\(\);loginIntro\?\.stop\?\.\(\);loginIntro=null;leaf\?\.close\(\);showError\(error\);\}\};/);
  assert.match(essay, /leaf,stop:\(\)=>clearTimeout\(timer\)\};/);
});
