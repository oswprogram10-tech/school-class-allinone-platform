'use strict';
// Controlled VM checks for the Chromium-only glass lens (teacher-glass-lens.js, liquid glass B2).
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(root, '학생용_프로그램/teacher-glass-lens.js'), 'utf8');

function load({ brands = null, role = 'teacher' } = {}) {
  const calls = [];
  const body = { getAttribute: k => (k === 'data-role' ? role : null), append: n => calls.push(['append', n]) };
  const document = {
    readyState: 'complete', body, hidden: false,
    querySelectorAll: () => { calls.push(['scan']); return []; },
    createElementNS: () => ({ setAttribute() {}, append() {}, style: {} }),
    addEventListener() {},
  };
  const window = {};
  const context = {
    window, document, console,
    navigator: brands ? { userAgentData: { brands } } : {},
    ResizeObserver: function () { this.observe = () => {}; this.unobserve = () => {}; this.disconnect = () => {}; },
    MutationObserver: function () { this.observe = () => calls.push(['observe']); this.disconnect = () => {}; },
    matchMedia: () => ({ matches: false, addEventListener() {}, removeEventListener() {} }),
    setInterval: () => 1, clearInterval() {},
    getComputedStyle: () => ({ backdropFilter: 'none' }),
  };
  vm.runInNewContext(source, context, { filename: 'teacher-glass-lens.js' });
  return { api: window.TeacherGlassLens, calls };
}

test('B2: Safari and Firefox (no userAgentData) never start the lens', () => {
  const { api, calls } = load();
  assert.equal(api.chromium(), false);
  assert.deepEqual(calls, [], 'no DOM work at all');
});

test('B2: student pages never start it, even on Chromium', () => {
  const { calls } = load({ brands: [{ brand: 'Chromium', version: '140' }], role: 'student' });
  assert.deepEqual(calls, []);
});

test('B2: Chromium on the teacher page watches the body and scans for the floating button', () => {
  const { api, calls } = load({ brands: [{ brand: 'Google Chrome', version: '140' }, { brand: 'Chromium', version: '140' }] });
  assert.equal(api.chromium(), true);
  assert.ok(calls.some(c => c[0] === 'observe'));
  assert.ok(calls.some(c => c[0] === 'scan'));
});

test('B2: the map is neutral at the centre and pulls toward the centre near the rim', () => {
  const { api } = load();
  const w = 96, h = 44, data = api.displacement(w, h, 22);
  const px = (x, y) => { const i = (y * w + x) * 4; return [data[i], data[i + 1]]; };
  assert.deepEqual(px(48, 22).map(v => Math.abs(v - 128) <= 2), [true, true], 'centre: no offset');
  const [, top] = px(48, 1);
  assert.ok(top > 128 + 60, 'top rim samples downward (toward the centre)');
  const [, bottom] = px(48, h - 2);
  assert.ok(bottom < 128 - 60, 'bottom rim samples upward');
  const [left] = px(2, 22);
  assert.ok(left > 128 + 40, 'left end samples to the right');
  const [cornerX, cornerY] = px(0, 0);
  assert.deepEqual([cornerX, cornerY], [128, 128], 'outside the rounded corner: no offset');
});
