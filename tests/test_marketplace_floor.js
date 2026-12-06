'use strict';
// MKFLOOR: the pure calculations of the popular-materials floor scene (marketplace-floor.js) and of the HTML layer
// (marketplace-popular.js). No browser and no three.js here: the scene module imports three only inside mountFloor.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const site = path.join(__dirname, '..', 'cloud', 'site');
const floorSource = fs.readFileSync(path.join(site, 'marketplace-floor.js'), 'utf8');
const popular = require(path.join(site, 'marketplace-popular.js'));
let floor;

test.before(async () => {
  floor = await import('data:text/javascript;base64,' + Buffer.from(floorSource, 'utf8').toString('base64'));
});

test('liftFor is a pure function of p: the same p gives the same value, so scrolling back rewinds', () => {
  const before = [];
  for (let i = 0; i < 4; i += 1) for (const p of [0, 0.3, 0.85, 1, 2.5, 4]) before.push(floor.liftFor(p, i));
  // forward, then back over the same values: nothing is remembered between calls
  const again = [];
  for (let i = 0; i < 4; i += 1) for (const p of [0, 0.3, 0.85, 1, 2.5, 4]) { floor.liftFor(p + 1, i); again.push(floor.liftFor(p, i)); }
  assert.deepEqual(again, before);
  // the card's rule: clamp(p - i + .15, 0, 1)
  assert.equal(floor.liftFor(0, 0), 0.15);
  assert.equal(floor.liftFor(0, 1), 0);
  assert.ok(Math.abs(floor.liftFor(0.4, 0) - 0.55) < 1e-9);
  assert.equal(floor.liftFor(0.85, 0), 1);
  assert.equal(floor.liftFor(5, 0), 1);
  assert.equal(floor.liftFor(-3, 2), 0);
  assert.equal(floor.liftFor(NaN, 0), 0);
  // never decreases while going forward, and a poster further along never lifts before an earlier one
  for (let i = 0; i < 5; i += 1) {
    let last = 0;
    for (let p = 0; p <= 6; p += 0.05) { const v = floor.liftFor(p, i); assert.ok(v >= last); last = v; }
  }
  for (let p = 0; p <= 6; p += 0.1) assert.ok(floor.liftFor(p, 0) >= floor.liftFor(p, 1));
});

test('posters that are far ahead or already gone are not drawn', () => {
  assert.equal(floor.posterVisible(0, 0), true);
  assert.equal(floor.posterVisible(0.9, 0), false);          // lift reached 1
  assert.equal(floor.posterVisible(0, 5), true);
  assert.equal(floor.posterVisible(0, 6), false);            // too far ahead
  assert.equal(floor.posterVisible(1.2, 1), true);
});

test('cameraAt: low over the floor, walks forward, the same p is the same view', () => {
  const a = floor.cameraAt(1.37), b = floor.cameraAt(1.37);
  assert.deepEqual(a, b);
  assert.equal(floor.cameraAt(0).position[1] > 1.05 && floor.cameraAt(0).position[1] < 1.15, true, 'about 1.1 m high');
  assert.ok(floor.cameraAt(0, { phone: true }).position[1] > floor.cameraAt(0).position[1], 'a phone looks from higher up');
  assert.ok(floor.cameraAt(0, { phone: true }).fov > floor.cameraAt(0).fov);
  // forward means -z, about SPACING per poster
  const z0 = floor.cameraAt(0).position[2], z3 = floor.cameraAt(3).position[2];
  assert.ok(Math.abs((z0 - z3) - 3 * floor.SPACING) < 1e-9);
  for (let p = 0; p < 9; p += 0.25) assert.ok(floor.cameraAt(p + 0.25).position[2] < floor.cameraAt(p).position[2]);
  // looking down at the floor ahead
  const cam = floor.cameraAt(2);
  assert.equal(cam.target[1], 0);
  assert.ok(cam.target[2] < cam.position[2]);
  // continuous: tiny p steps never jump
  let last = floor.cameraAt(0).position;
  for (let p = 0.01; p < 6; p += 0.01) {
    const now = floor.cameraAt(p).position;
    assert.ok(Math.hypot(now[0] - last[0], now[1] - last[1], now[2] - last[2]) < 0.05);
    last = now;
  }
  // bad input stays on the first view
  assert.deepEqual(floor.cameraAt(NaN).position, floor.cameraAt(0).position);
  assert.deepEqual(floor.cameraAt(-4).position, floor.cameraAt(0).position);
});

test('at p = i the poster i is right of the middle of the screen (camera is a little to its left, clear of the title)', () => {
  const layout = floor.layoutPosters([4 / 3, 4 / 3, 4 / 3, 4 / 3]);
  for (const lay of layout) {
    const cam = floor.cameraAt(lay.index);
    const dx = lay.x - cam.position[0];                // > 0: the poster is right of the camera
    assert.ok(dx > 0 && dx < 0.7, 'poster ' + lay.index + ' is right of the camera by ' + dx);
    const ahead = cam.position[2] - lay.z;
    assert.ok(ahead > 1.2 && ahead < 1.9, 'poster ' + lay.index + ' is about 1.5 m ahead, got ' + ahead);
  }
});

test('layoutPosters: paper size from the cover ratio, alternating sides, the same every time', () => {
  const ratios = [4 / 3, 9 / 16, 1, 3 / 4, 2];
  const first = floor.layoutPosters(ratios), second = floor.layoutPosters(ratios);
  assert.deepEqual(first, second);
  for (const [i, lay] of first.entries()) {
    assert.equal(lay.index, i);
    assert.ok(Math.abs(Math.max(lay.w, lay.h) - floor.PAPER_LONG) < 1e-9, 'the long side is about 0.6-0.7 m');
    assert.ok(Math.abs(lay.h / lay.w - ratios[i]) < 1e-9, 'the cover ratio is kept');
    assert.equal(lay.side, i % 2 === 0 ? 1 : -1);
    assert.ok(Math.sign(lay.x) === lay.side, 'x follows the side');
    assert.ok(Math.abs(lay.z + i * floor.SPACING) <= 0.16, 'along the path');
    assert.ok(Math.abs(lay.yaw) < 0.6, 'a slightly different angle each');
    assert.ok(lay.curlCorner >= 0 && lay.curlCorner <= 3);
    assert.ok(lay.tapeCorner === -1 || lay.tapeCorner !== lay.curlCorner);
  }
  assert.equal(first[0].h / first[0].w, 4 / 3);              // portrait ratio kept
  assert.equal(floor.posterSize(0.5).w, floor.PAPER_LONG);   // wide paper: long side is the width
  assert.ok(Math.abs(floor.posterSize(0.5).h - floor.PAPER_LONG * 0.5) < 1e-9);
  assert.equal(floor.posterSize(NaN).h, floor.PAPER_LONG);   // unknown ratio falls back to 4:3
  assert.equal(floor.layoutPosters([]).length, 0);
  // not every poster shares one angle
  assert.ok(new Set(first.map(lay => lay.yaw.toFixed(3))).size === first.length);
});

test('the 120-frame average over 24 ms turns the scene off (the first 30 frames are not counted)', () => {
  const frames = (warm, rest) => [...Array(floor.WARMUP_FRAMES).fill(warm), ...Array(floor.MEASURE_FRAMES).fill(rest)];
  assert.equal(floor.shouldDegrade(frames(300, 16.7)), false);
  assert.equal(floor.shouldDegrade(frames(16.7, 24)), false, 'exactly 24 ms is still fine');
  assert.equal(floor.shouldDegrade(frames(16.7, 24.5)), true);
  assert.equal(floor.shouldDegrade(Array(100).fill(80)), false, 'not enough frames yet');
  assert.equal(floor.SLOW_FRAME_MS, 24);
  assert.equal(floor.MEASURE_FRAMES, 120);
});

test('light values: a warm sun by day, a blue moon and a low warm lamp by night', () => {
  assert.ok(floor.LOOK.day.sunI > floor.LOOK.night.sunI);
  assert.equal(floor.LOOK.day.lampI, 0);
  assert.ok(floor.LOOK.night.lampI > 0);
  const channels = c => [(c >> 16) & 255, (c >> 8) & 255, c & 255];
  const [dr, , db] = channels(floor.LOOK.day.sun), [nr, , nb] = channels(floor.LOOK.night.sun);
  assert.ok(dr > db, 'the sun is warm');
  assert.ok(nb > nr, 'the moon is blue');
});

test('the scene module has no static import (three is loaded inside mountFloor) and keeps the credits in its header', () => {
  assert.doesNotMatch(floorSource, /^\s*import\s/m);
  assert.match(floorSource.slice(0, 900), /Pavement/);
  assert.match(floorSource.slice(0, 900), /MIT/);
  assert.match(floorSource.slice(0, 900), /three\.js r170/);
  assert.match(floorSource, /await import\(THREE_URL\)/);
  assert.equal(floor.THREE_URL, '/학생용_프로그램/vendor/three/three.module.min.js');
  // it frees what it made
  for (const word of ['renderer.dispose()', 'forceContextLoss', 'removeEventListener', 'tex.dispose()']) assert.ok(floorSource.includes(word), word);
  // it stops drawing when nothing moves, in a hidden tab or off screen
  for (const word of ['visibilitychange', 'IntersectionObserver', 'thinkgrow-themechange']) assert.ok(floorSource.includes(word), word);
  assert.doesNotMatch(floorSource, /setAnimationLoop/, 'frames are asked for only when something moves');
});

/* ---- the HTML layer's pure helpers */
test('modeFor: # and #popular are the scene, #all and ?tab= are the main menu, no materials means the main menu', () => {
  const mode = popular.modeFor;
  assert.equal(mode('', '', 10), 'scene');
  assert.equal(mode('', '#', 3), 'scene');
  assert.equal(mode('', '#popular', 1), 'scene');
  assert.equal(mode('', '#all', 10), 'all');
  assert.equal(mode('?tab=game', '', 10), 'all');
  assert.equal(mode('?tab=game_content', '#popular', 10), 'all');
  assert.equal(mode('?tab=bogus', '', 10), 'scene', 'an unknown tab is not a main menu address');
  assert.equal(mode('?tab=all', '', 10), 'scene');
  // addresses MKMAIN writes never mean the scene
  assert.equal(mode('', '#tab=problem', 10), 'all');
  assert.equal(mode('', '#sort=popular', 10), 'all');
  assert.equal(mode('', '#q=%EB%B6%84%EC%88%98', 10), 'all');
  assert.equal(mode('', '#id=' + 'a'.repeat(64) + '&type=game', 10), 'all');
  assert.equal(mode('', '', 0), 'all');
  assert.equal(mode('', '#popular', 0), 'all');
  assert.equal(mode('', '', undefined), 'all');
});

test('low-end devices (memory <= 2 GB or cores <= 2) do not get the scene', () => {
  assert.equal(popular.isLowEnd({ memory: 2, cores: 8 }), true);
  assert.equal(popular.isLowEnd({ memory: 8, cores: 2 }), true);
  assert.equal(popular.isLowEnd({ memory: 4, cores: 4 }), false);
  assert.equal(popular.isLowEnd({}), false);
  assert.equal(popular.isLowEnd(undefined), false);
});

test('texts: rank, live reading, teachers, source; never a name', () => {
  assert.equal(popular.rankText(0, 10), '01 / 10');
  assert.equal(popular.rankText(9, 10), '10 / 10');
  assert.equal(popular.rankText(0, 3), '01 / 03');
  assert.equal(popular.liveText(1, { title: '구구단' }), '2위, 구구단');
  assert.equal(popular.liveText(0, {}), '1위, (제목 없음)');
  assert.equal(popular.teachersText({ popular: { teachers: 12 } }), '담은 선생님 12명');
  assert.equal(popular.teachersText({ popular: { teachers: null, featured: true } }), '');
  assert.equal(popular.teachersText({ popular: { teachers: 0 } }), '');
  assert.equal(popular.isPick({ popular: { featured: true } }), true);
  assert.equal(popular.isPick({ popular: { featured: false } }), false);
  assert.equal(popular.sourceOf({ source_label: '생각쑥쑥 기본 제공' }), '생각쑥쑥 기본 제공');
  assert.equal(popular.sourceOf({}), '선생님 공유');
  assert.equal(popular.sourceOf({ source_type: 'builtin' }), '생각쑥쑥 기본 제공');
  assert.equal(popular.moveIndex(0, -1, 5), 0);
  assert.equal(popular.moveIndex(4, 1, 5), 4);
  assert.equal(popular.moveIndex(2, 1, 5), 3);
  assert.equal(popular.moveIndex(0, 1, 0), 0);
});

test('featured helpers: ended picks do not count; the date becomes the end of that day', () => {
  const list = [{ kind: 'game', share_id: 'a', expired: false }, { kind: 'problem', share_id: 'b', expired: true }];
  assert.equal(popular.featuredHas(list, 'game', 'a'), true);
  assert.equal(popular.featuredHas(list, 'problem', 'b'), false);
  assert.equal(popular.featuredHas(list, 'game', 'b'), false);
  assert.equal(popular.featuredHas(undefined, 'game', 'a'), false);
  assert.equal(popular.endsAtFrom(''), null);
  assert.equal(popular.endsAtFrom('2026-13-45x'), null);
  const iso = popular.endsAtFrom('2026-12-24');
  assert.match(iso, /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/);
  assert.equal(popular.dateInputValue(new Date(2026, 11, 24, 23, 59, 59).toISOString()), '2026-12-24');
  assert.equal(popular.dateInputValue(null), '');
});

test('drawWood fills a square canvas from code with seeded random: the same seed draws the same picture', () => {
  const calls = [];
  const gradient = { addColorStop() {} };
  const ctx = new Proxy({}, {
    get: (target, key) => key === 'createLinearGradient' || key === 'createRadialGradient' ? () => gradient
      : (key in target ? target[key] : (...args) => { calls.push(String(key) + ':' + args.map(v => typeof v === 'number' ? v.toFixed(3) : v).join(',')); }),
    set: (target, key, value) => { target[key] = value; calls.push(String(key) + '=' + value); return true; },
  });
  const make = seed => { calls.length = 0; const canvas = { width: 0, height: 0, getContext: () => ctx }; popular.drawWood(canvas, 256, seed); return { canvas, log: calls.slice() }; };
  const a = make(1), b = make(1), c = make(2);
  assert.equal(a.canvas.width, 256); assert.equal(a.canvas.height, 256);
  assert.ok(a.log.length > 1000, 'many strokes: boards, grain, joints, scuffs');
  assert.deepEqual(a.log, b.log);
  assert.notDeepEqual(a.log, c.log);
});

// PLAN 3-a-2: load() asks for the popular list and the featured list together. create() is run in a vm with a stub
// document (every element is a do-nothing stub), so only load() and the getters are exercised.
function loadHarness(handlers) {
  const vm = require('node:vm');
  const stub = () => new Proxy(function () {}, {
    get: (target, key) => (key === Symbol.toPrimitive ? () => '' : key === 'then' ? undefined : stub()),
    set: () => true, apply: () => stub(),
  });
  const fakeWindow = { addEventListener() {}, matchMedia: () => ({ matches: false, addEventListener() {} }), innerHeight: 800, scrollY: 0 };
  const sandbox = { window: fakeWindow, document: new Proxy({ addEventListener() {}, getElementById: () => stub() }, { get: (t, k) => (k in t ? t[k] : stub()) }),
    setTimeout, clearTimeout, console };
  vm.runInNewContext(fs.readFileSync(path.join(site, 'marketplace-popular.js'), 'utf8'), sandbox);
  const started = [], counts = [];
  const pending = {};
  const env = {
    call: path => { started.push(path); return new Promise((resolve, reject) => { pending[path] = { resolve, reject }; }); },
    onCount: n => counts.push(n),
  };
  const ctrl = fakeWindow.MarketPopular.create(env);
  return { ctrl, started, counts, pending };
}
const flush = () => new Promise(resolve => setImmediate(resolve));
const popularItems = n => Array.from({ length: n }, (_, i) => ({ id: 'p' + i, type: 'problem', title: 't' + i }));

test('load() starts the featured call before the popular call has answered', async () => {
  const h = loadHarness();
  const done = h.ctrl.load();
  await flush();
  assert.deepEqual(h.started, ['/api/marketplace/popular', '/api/marketplace/featured']);
  h.pending['/api/marketplace/popular'].resolve({ items: popularItems(3) });
  h.pending['/api/marketplace/featured'].resolve({ items: [] });
  assert.equal(await done, 3);
});

test('load() keeps the popular count and is not a reviewer when featured is refused (403)', async () => {
  const h = loadHarness();
  const done = h.ctrl.load();
  await flush();
  h.pending['/api/marketplace/popular'].resolve({ items: popularItems(4) });
  await flush();
  h.pending['/api/marketplace/featured'].reject(Object.assign(new Error('forbidden'), { status: 403 }));
  assert.equal(await done, 4);
  assert.equal(h.ctrl.isReviewer, false);
  assert.equal(h.ctrl.count, 4);
  assert.deepEqual(h.counts, [4]);
});

test('load() rejects with the expired error and leaves no unhandled rejection from the featured call', async () => {
  const unhandled = [];
  const onUnhandled = reason => unhandled.push(reason);
  process.on('unhandledRejection', onUnhandled);
  try {
    const h = loadHarness();
    const done = h.ctrl.load();
    await flush();
    const expired = Object.assign(new Error('expired'), { expired: true });
    const settled = assert.rejects(done, error => error === expired);
    h.pending['/api/marketplace/popular'].reject(expired);
    await flush();
    if (h.pending['/api/marketplace/featured']) h.pending['/api/marketplace/featured'].reject(Object.assign(new Error('forbidden'), { status: 403 }));
    await settled;
    await flush(); await flush();
    assert.deepEqual(unhandled, []);
  } finally { process.off('unhandledRejection', onUnhandled); }
});

test('load() makes the caller a reviewer and counts the popular items when both calls succeed', async () => {
  const h = loadHarness();
  const done = h.ctrl.load();
  await flush();
  h.pending['/api/marketplace/popular'].resolve({ items: popularItems(5) });
  await flush();
  h.pending['/api/marketplace/featured'].resolve({ items: [{ kind: 'problem', share_id: 'x' }] });
  assert.equal(await done, 5);
  assert.equal(h.ctrl.isReviewer, true);
  assert.equal(h.ctrl.count, 5);
});
