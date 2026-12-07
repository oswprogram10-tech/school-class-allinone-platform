'use strict';
// Controlled checks for liquid glass B4 (fog-day wipe map in meadow-scene.js) and B5 (completion ripple in
// teacher-meadow.js). The wipe map helpers are cut out of the scene source (which imports three) and run alone;
// teacher-meadow.js runs in a VM with a fake document. No WebGL, browser, network or real account.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const scene = fs.readFileSync(path.join(root, '학생용_프로그램/meadow-scene.js'), 'utf8').replace(/\r/g, '');

function cut(re, what) {
  const m = scene.match(re);
  assert.ok(m, `${what} found in meadow-scene.js`);
  return m[0];
}
const consts = cut(/const WIPE_CELL = [^\n]*\n/, 'wipe constants');
const stamp = cut(/function stampWipe\(x, y\) \{[\s\S]*?\n  }\n/, 'stampWipe');
const step = cut(/function stepWipe\(dt\) \{[\s\S]*?\n  }\n/, 'stepWipe');
function wipeMap(w = 320, h = 160) {
  const make = new Function('glass', `${consts}\n${stamp}\n${step}\nreturn { stampWipe, stepWipe, WIPE_CELL, WIPE_HOLD, WIPE_BACK };`);
  const ww = Math.ceil(w / 8), wh = Math.ceil(h / 8);
  const glass = { wipeW: ww, wipeH: wh, wipe: new Float32Array(ww * wh), wipeBuf: new Uint8Array(ww * wh * 4), wipeTex: { needsUpdate: false }, wipeLive: false };
  return { glass, ...make(glass) };
}

test('B4: a wipe clears a soft disc around the pointer and nothing far away', () => {
  const { glass, stampWipe, WIPE_CELL, WIPE_HOLD } = wipeMap();
  stampWipe(100, 80);
  const at = (x, y) => glass.wipe[Math.floor(y / WIPE_CELL) * glass.wipeW + Math.floor(x / WIPE_CELL)];
  assert.ok(Math.abs(at(100, 80) - WIPE_HOLD) < 1e-6, 'clear at the centre');
  assert.ok(at(100 + 26, 80) > 0 && at(100 + 26, 80) < WIPE_HOLD, 'soft toward the rim');
  assert.equal(at(100 + 60, 80), 0, 'untouched outside the radius');
  assert.equal(glass.wipeLive, true);
});

test('B4: the wiped spot fogs over again and the map stops uploading once it has', () => {
  const { glass, stampWipe, stepWipe, WIPE_HOLD, WIPE_BACK } = wipeMap();
  stampWipe(160, 80);
  stepWipe(1 / 30);
  assert.ok(glass.wipeBuf.some(v => v > 0), 'the texture carries the wiped spot');
  assert.equal(glass.wipeTex.needsUpdate, true);
  let t = 1 / 30;
  while (glass.wipeLive && t < 60) { stepWipe(1 / 30); t += 1 / 30; }
  assert.equal(glass.wipeLive, false);
  assert.ok(Math.abs(t - WIPE_HOLD * WIPE_BACK) < 0.2, `fogged again after about ${WIPE_HOLD * WIPE_BACK}s (took ${t.toFixed(2)}s)`);
  assert.ok(glass.wipeBuf.every(v => v === 0));
  glass.wipeTex.needsUpdate = false;
  stepWipe(1 / 30);
  assert.equal(glass.wipeTex.needsUpdate, false, 'no uploads while nothing is wiped');
});

// ---- B5 ripple (teacher-meadow.js) ----
const meadowSource = fs.readFileSync(path.join(root, '학생용_프로그램/teacher-meadow.js'), 'utf8').replace('import(SCENE_URL)', 'Promise.resolve(null)');
function classList(init = []) {
  const names = new Set(init);
  return { add: (...v) => v.forEach(n => names.add(n)), remove: (...v) => v.forEach(n => names.delete(n)), contains: n => names.has(n) };
}
function load({ role = 'teacher', classes = [], store = {}, reduced = false } = {}) {
  const listeners = [];
  const appended = [];
  const body = {
    classList: classList(classes), getAttribute: k => (k === 'data-role' ? role : null), setAttribute() {}, removeAttribute() {},
    append: (...n) => appended.push(...n), addEventListener() {},
  };
  const element = tag => ({ tagName: tag, className: '', classList: classList(), style: {}, dataset: {}, setAttribute() {}, addEventListener() {}, remove() {}, append() {} });
  const context = {
    console, URLSearchParams, Promise, Math, JSON, Date,
    document: { hidden: false, body, createElement: element, addEventListener: (type, fn) => listeners.push([type, fn]), removeEventListener() {}, querySelector: () => null, querySelectorAll: () => [] },
    localStorage: { getItem: k => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); }, removeItem: k => { delete store[k]; } },
    location: { search: '' },
    matchMedia: q => ({ matches: reduced && /reduced-motion/.test(q), addEventListener() {} }),
    fetch: async () => ({ ok: false }),
    requestAnimationFrame: fn => fn(), setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, clearInterval() {},
    MutationObserver: class { observe() {} disconnect() {} },
    innerWidth: 1280, innerHeight: 720,
  };
  context.window = context;
  vm.runInNewContext(meadowSource, context, { filename: 'teacher-meadow.js' });
  const press = (x, y) => listeners.filter(([t]) => t === 'pointerdown').forEach(([, fn]) => fn({ clientX: x, clientY: y, button: 0, target: null, pointerType: 'mouse', preventDefault() {} }));
  return { meadow: context.TeacherMeadow, appended, press };
}

test('B5: a ripple ring appears where the teacher last pressed', () => {
  const { meadow, appended, press } = load();
  press(300, 200);
  assert.equal(meadow.ripple(), true);
  assert.equal(appended.length, 1);
  assert.equal(appended[0].className, 'meadow-ripple');
  assert.deepEqual([appended[0].style.left, appended[0].style.top], ['300px', '200px']);
});

test('B5: no ripple with reduced motion, high contrast, a still or hidden background, or outside the teacher page', () => {
  for (const opts of [{ reduced: true }, { classes: ['theme-high-contrast'] }, { store: { 'thinkgrow-meadow': 'still' } }, { store: { 'thinkgrow-meadow': 'off' } }, { role: 'student' }]) {
    const { meadow, appended } = load(opts);
    assert.equal(meadow.ripple(10, 10), false, JSON.stringify(opts));
    assert.equal(appended.length, 0, JSON.stringify(opts));
  }
});

test('B4/B5: the scene API and the teacher calls are wired', () => {
  for (const api of ['setCondense(on)', 'wipe(x, y, start = false)', 'ripple(x, y)']) assert.ok(scene.includes(api), api);
  const essay = fs.readFileSync(path.join(root, '학생용_프로그램/essay.js'), 'utf8');
  assert.equal(essay.split('globalThis.TeacherMeadow?.ripple?.()').length - 1, 4, 'deploy, grading complete and the two result-publish paths');
});
