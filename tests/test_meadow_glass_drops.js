'use strict';
// Controlled checks for the window-glass drop simulation (GlassDrops in meadow-scene.js).
// The class is pure 2D bookkeeping, so it is cut out of the scene source (which imports three)
// and evaluated alone; canvases are fakes that only record calls. No WebGL, browser or network.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(root, '학생용_프로그램/meadow-scene.js'), 'utf8').replace(/\r/g, '');

function cut(re, what) {
  const m = source.match(re);
  assert.ok(m, `${what} found in meadow-scene.js`);
  return m[0];
}
const mulberry = cut(/function mulberry32[\s\S]*?\n}\n/, 'mulberry32');
const klass = cut(/class GlassDrops \{[\s\S]*?\n}\n/, 'class GlassDrops');
const GlassDrops = new Function(`${mulberry}\n${klass}\nreturn GlassDrops;`)();

const make = (opts = {}) => { const g = new GlassDrops({ seed: 7, ...opts }); g.resize(1280, 720); return g; };
function run(g, seconds, params, dt = 1 / 30) {
  for (let t = 0; t < seconds; t += dt) g.step(dt, params);
}
const snapshot = (g) => JSON.stringify({ d: g.drops, f: g.flakes, s: g.streaks });

test('same seed gives the same state', () => {
  const a = make(), b = make(), c = make({ seed: 8 });
  for (const g of [a, b, c]) run(g, 20, { rain: 2, wind: 0.5 });
  assert.equal(snapshot(a), snapshot(b));
  assert.notEqual(snapshot(a), snapshot(c));
  assert.ok(a.drops.length > 0);
});

test('heavy rain makes more drops than light rain and both respect maxDrops', () => {
  const light = make(), heavy = make();
  run(light, 25, { rain: 1 });
  run(heavy, 25, { rain: 2 });
  assert.ok(heavy.drops.length > light.drops.length, `${heavy.drops.length} > ${light.drops.length}`);
  assert.ok(heavy.drops.length <= heavy.maxDrops && light.drops.length <= light.maxDrops);
  const tiny = make({ maxDrops: 30, maxFlakes: 5 });
  run(tiny, 30, { rain: 2, snow: 1 });
  assert.ok(tiny.drops.length <= 30 && tiny.flakes.length <= 5);
});

test('drops and flakes all disappear after the weather clears', () => {
  const g = make();
  run(g, 20, { rain: 2, snow: 1 });
  assert.equal(g.empty(), false);
  run(g, 90, { rain: 0, snow: 0 });
  assert.equal(g.empty(), true);
  assert.deepEqual(g.count(), { drops: 0, flakes: 0 });
});

test('a big drop slides down, and wind leans it to +x', () => {
  const still = make(), windy = make();
  const d0 = still._make(600, 100, 8, false), d1 = windy._make(600, 100, 8, false);
  d0.slide = d1.slide = true;
  still.drops.push(d0); windy.drops.push(d1);
  run(still, 2, { rain: 0, wind: 0 });
  run(windy, 2, { rain: 0, wind: 1 });
  assert.ok(d0.y > 100 + 20, `calm drop moved down: ${d0.y}`);
  assert.ok(d1.y > 100 + 20, `windy drop moved down: ${d1.y}`);
  assert.ok(d1.x > 600 + 5, `windy drop leaned right: ${d1.x}`);
  assert.ok(d1.x - 600 > Math.abs(d0.x - 600), 'wind leans more than calm jitter');
});

test('a sliding drop leaves small beads and shrinks', () => {
  const g = make();
  const d = g._make(600, 50, 8, true);
  const r0 = d.r;
  g.drops.push(d);
  run(g, 1.5, { rain: 0 });
  assert.ok(g.drops.length > 1, 'beads left behind');
  assert.ok(d.r < r0, 'drop got smaller');
  assert.ok(g.streaks.length > 0, 'streak segments left behind');
});

test('snow: flakes stay, melt into a drop at their spot, then vanish', () => {
  const g = make();
  run(g, 3, { snow: 1 }, 1 / 30);
  assert.ok(g.flakes.length > 0);
  let sawMelt = null;
  for (let i = 0; i < 30 * 30 && !sawMelt; i++) {
    const before = g.drops.length;
    g.step(1 / 30, { snow: 1 });
    sawMelt = g.flakes.find((f) => f.began && f.melt === 0);
    if (sawMelt) {
      assert.ok(g.drops.length > before - 5);
      const near = g.drops.some((d) => Math.hypot(d.x - sawMelt.x, d.y - sawMelt.y) < 1.5);
      assert.ok(near, 'a drop appears where the flake started to melt');
      assert.ok(Math.abs(g.drops.find((d) => Math.hypot(d.x - sawMelt.x, d.y - sawMelt.y) < 1.5).r - (2.5 + 0.2 * sawMelt.s / g.scale) * g.scale) < 0.01);
    }
  }
  assert.ok(sawMelt, 'a flake started to melt');
  const g2 = make();
  run(g2, 20, { snow: 1 });
  assert.ok(g2.flakes.length > 0);
  run(g2, 40, { snow: 0 });
  assert.equal(g2.flakes.length, 0, 'every flake melted away');
});

test('still mode places things once and never moves them', () => {
  const g = make();
  g.step(1 / 30, { rain: 2, snow: 1, still: true });
  const first = snapshot(g);
  assert.ok(g.drops.length > 0 && g.flakes.length > 0);
  run(g, 10, { rain: 2, snow: 1, still: true });
  assert.equal(snapshot(g), first);
  g.step(1 / 30, { rain: 0, snow: 0, still: true });
  assert.equal(g.empty(), true, 'a weather change lays things out again');
});

test('spawn:false creates nothing', () => {
  const g = make();
  run(g, 10, { rain: 2, snow: 1, spawn: false });
  assert.equal(g.empty(), true);
  const s = make();
  s.step(1 / 30, { rain: 2, snow: 1, still: true, spawn: false });
  assert.equal(s.empty(), true);
});

test('resize keeps drops at the same relative place', () => {
  const g = make();
  run(g, 5, { rain: 1 });
  const rel = g.drops.map((d) => [d.x / g.w, d.y / g.h]);
  g.resize(640, 360, 0.5);
  g.drops.forEach((d, i) => { assert.ok(Math.abs(d.x / g.w - rel[i][0]) < 1e-9 && Math.abs(d.y / g.h - rel[i][1]) < 1e-9); });
});

test('draw records water and snow strokes on fake canvases', () => {
  const calls = [];
  const ctx = () => new Proxy({ createImageData: (w, h) => ({ data: new Uint8ClampedArray(w * h * 4) }) }, {
    get: (t, k) => (k in t ? t[k] : (...a) => { calls.push(String(k)); }),
    set: () => true,
  });
  GlassDrops.makeCanvas = (w, h) => ({ width: w, height: h, getContext: ctx });
  const g = make();
  run(g, 10, { rain: 2, snow: 1 });
  const w = ctx(), s = ctx();
  g.draw(w, s);
  assert.ok(calls.includes('drawImage') && calls.includes('clearRect'));
  GlassDrops._sp = null;
});

// ---- teacher-meadow.js wiring: glass is switched on only when the scene goes to the background ----
test('teacher-meadow turns the glass on only for the background and feeds the card glass', async () => {
  const vm = require('node:vm');
  const src = fs.readFileSync(path.join(root, '학생용_프로그램/teacher-meadow.js'), 'utf8').replace('import(SCENE_URL)', 'importScene(SCENE_URL)');
  const classList = () => { const n = new Set(); return { add: (...v) => v.forEach((x) => n.add(x)), remove: (...v) => v.forEach((x) => n.delete(x)), contains: (x) => n.has(x) }; };
  // the weather-place button builds real DOM; any property of this stand-in is another stand-in
  const stub = () => new Proxy(function () {}, { get: (t, k) => (k === 'classList' ? classList() : k === 'style' ? {} : k === 'textContent' || k === 'value' ? '' : stub()), apply: () => stub(), set: () => true });
  const el = (tag) => ({ tagName: tag, querySelector: () => stub(), classList: classList(), style: {}, children: [], setAttribute() {}, addEventListener() {}, removeEventListener() {}, remove() { this.removed = true; }, append(...c) { this.children.push(...c); }, getContext: () => ({}) });
  const calls = [], timers = [];
  const world = { setWeather() {}, setView() {}, setFpsCap() {}, setPaused() {}, setTier() {}, dispose() {}, info: () => ({ fps: 60, tier: 'high' }),
    playLanding() {}, skip() {}, setGlass: (on) => calls.push(['glass', on]) };
  const card = { setWeather: (...a) => calls.push(['card-weather', ...a]), setRunning: (on) => calls.push(['card-run', on]), setReduced: (on) => calls.push(['card-reduced', on]), dispose: () => calls.push(['card-dispose']) };
  const body = el('body'), made = [];
  const ctx = {
    importScene: async () => ({ createMeadowScene: async () => world, createCardGlass: (canvas, opts) => { made.push({ canvas, opts }); return card; } }),
    console, URLSearchParams, Promise, Math, JSON,
    document: { hidden: false, body, createElement: (t) => { const e = el(t); made.push(e); return e; }, addEventListener() {}, removeEventListener() {}, querySelector: () => null, querySelectorAll: () => [] },
    localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
    location: { search: '?meadow-weather=snow' }, matchMedia: () => ({ matches: false, addEventListener() {} }), fetch: async () => ({ ok: false }),
    requestAnimationFrame: (fn) => fn(), setTimeout: (fn, ms, ...a) => { const t = { fn, ms, a, done: false }; timers.push(t); return t; }, clearTimeout: (t) => { if (t) t.done = true; },
    setInterval: () => 0, clearInterval() {}, MutationObserver: class { observe() {} disconnect() {} }, innerWidth: 1280, innerHeight: 720,
  };
  ctx.window = ctx;
  vm.runInNewContext(src, ctx, { filename: 'teacher-meadow.js' });
  const handle = ctx.TeacherMeadow.play();
  for (let i = 0; i < 20; i++) await new Promise((r) => setImmediate(r));
  for (const t of timers.filter((t) => !t.done && t.ms <= 1000)) { t.done = true; t.fn(...t.a); }
  for (let i = 0; i < 20; i++) await new Promise((r) => setImmediate(r));
  assert.deepEqual(calls.filter((c) => c[0] === 'glass'), [], 'no glass while the transition plays');
  assert.ok(calls.some((c) => c[0] === 'card-weather' && c[1] === 'snow'), 'card glass receives the weather');
  const cardCanvas = made.find((m) => m.className === 'meadow-card-glass');
  assert.ok(cardCanvas, 'a .meadow-card-glass canvas is created');
  handle.toBackground();
  assert.deepEqual(calls.filter((c) => c[0] === 'glass'), [['glass', true]]);
  assert.equal(calls.filter((c) => c[0] === 'card-run').pop()[1], false, 'card glass stays off outside dashboard-view');
  body.classList.add('dashboard-view');
  ctx.TeacherMeadow.setPreference('still');
  assert.ok(calls.some((c) => c[0] === 'card-reduced' && c[1] === true));
  ctx.TeacherMeadow.setPreference('off');
  assert.ok(calls.some((c) => c[0] === 'card-dispose'), 'card glass is disposed with the scene');
  assert.equal(cardCanvas.removed, true);
});
