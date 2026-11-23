'use strict';
// MKTRANS: the pure calculation of the popular scene -> main menu transition ("gather the posters and stand up").
// Every stage is a function of one progress value t, so the same t gives the same picture forwards and backwards.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const site = path.resolve(__dirname, '..', 'cloud', 'site');
const MT = require(path.join(site, 'marketplace-transition.js'));
const { transitionState, pileRect, scrollT, releaseTarget, TRANSITION_S } = MT;
const near = (a, b, eps = 1e-9) => assert.ok(Math.abs(a - b) <= eps, a + ' vs ' + b);
const at = seconds => seconds / TRANSITION_S;

test('the timetable is 1.1 seconds', () => {
  assert.equal(TRANSITION_S, 1.1);
  assert.equal(MT.TRANSITION_MS, 1100);
});

test('t=0 is the scene as it was; t=1 is the pile in the button, the camera standing and the whole menu shown', () => {
  const a = transitionState(0, 10);
  assert.ok(a.posterLift.every(v => v === 0));
  assert.equal(a.stackToButton, 0);
  assert.equal(a.stackScale, 1);
  assert.equal(a.handoff, false);
  assert.equal(a.badgeShown, false);
  assert.equal(a.cameraRise, 0);
  assert.equal(a.coverOpacity, 0);
  assert.equal(a.canvasOpacity, 1);
  assert.equal(a.woodAlpha, 0);
  assert.equal(a.sceneUi, 1);
  assert.ok(a.menuReveal.every(v => v === 0));
  const z = transitionState(1, 10);
  assert.ok(z.posterLift.every(v => v === 1));
  assert.equal(z.stackToButton, 1);
  assert.equal(z.stackScale, 0);
  assert.equal(z.handoff, true);
  assert.equal(z.badgeShown, true);
  assert.equal(z.cameraRise, 1);
  assert.equal(z.coverOpacity, 1);
  assert.equal(z.canvasOpacity, 0);
  assert.equal(z.woodAlpha, 1);
  assert.equal(z.sceneUi, 0);
  assert.ok(z.menuReveal.every(v => v === 1));
});

test('the same t gives the same values every time (forwards and rewinding)', () => {
  const ts = [0, 0.13, 0.31, 0.5, 0.64, 0.8, 0.93, 1];
  const forward = ts.map(t => transitionState(t, 10, 6));
  const back = ts.slice().reverse().map(t => transitionState(t, 10, 6)).reverse();
  assert.deepEqual(forward, back);
  assert.deepEqual(transitionState(0.37, 3), transitionState(0.37, 3));
  // out of range and not-a-number are clamped, never thrown
  assert.deepEqual(transitionState(-3, 4), transitionState(0, 4));
  assert.deepEqual(transitionState(9, 4), transitionState(1, 4));
  assert.deepEqual(transitionState(NaN, 4), transitionState(0, 4));
});

test('posters lift nearest first, 0.03 seconds apart, and all have gathered by 0.45 seconds (n = 3 and 10)', () => {
  for (const n of [3, 10]) {
    const gap = MT.LIFT_GAP_S;
    near(gap, 0.03);
    // poster k starts to lift at 0.03 k seconds: before that it is still on the floor, just after it has moved
    for (let k = 0; k < n; k += 1) {
      assert.equal(transitionState(at(gap * k - 0.001), n).posterLift[k], 0, 'k=' + k + ' not yet');
      assert.ok(transitionState(at(gap * k + 0.02), n).posterLift[k] > 0, 'k=' + k + ' lifting');
    }
    // nearer ones are always ahead of farther ones
    for (const seconds of [0.05, 0.12, 0.2, 0.3, 0.4]) {
      const lift = transitionState(at(seconds), n).posterLift;
      for (let k = 1; k < n; k += 1) assert.ok(lift[k - 1] >= lift[k], n + ' posters at ' + seconds + ' s');
    }
    const done = transitionState(at(0.45), n).posterLift;
    assert.ok(done.every(v => v === 1), n + ' posters gathered by 0.45 s');
    assert.equal(transitionState(0, n).posterLift.length, n);
  }
  assert.deepEqual(transitionState(0.5, 0).posterLift, []);
});

test('the pile flies into the button between 0.35 and 0.7 seconds; the HTML copy takes over at 0.55', () => {
  assert.equal(transitionState(at(0.35), 10).stackToButton, 0);
  assert.equal(transitionState(at(0.7), 10).stackToButton, 1);
  const mid = transitionState(at(0.5), 10);
  assert.ok(mid.stackToButton > 0 && mid.stackToButton < 1);
  near(mid.stackScale, 1 - mid.stackToButton);
  assert.equal(transitionState(at(0.549), 10).handoff, false);
  assert.equal(transitionState(at(0.55), 10).handoff, true);
  // the posters of the pile lie on one another before the hand-over (no spread left)
  assert.equal(transitionState(at(0.55), 10).stackSpread, 0);
  assert.ok(transitionState(at(0.3), 10).stackSpread === 1);
  // the "10" mark joins at 0.7 and bounces once, settling at 1
  assert.equal(transitionState(at(0.69), 10).badgeShown, false);
  assert.equal(transitionState(at(0.7), 10).badgeShown, true);
  assert.ok(transitionState(at(0.78), 10).badgeScale > 1);
  assert.equal(transitionState(1, 10).badgeScale, 1);
  assert.equal(transitionState(0.2, 10).badgeScale, 1);
});

test('the camera stands up between 0.45 and 1.0 seconds; the canvas is gone at 1.0', () => {
  assert.equal(transitionState(at(0.45), 10).cameraRise, 0);
  assert.equal(transitionState(at(1.0), 10).cameraRise, 1);
  const rise = [0.5, 0.6, 0.7, 0.8, 0.9].map(s => transitionState(at(s), 10).cameraRise);
  for (let i = 1; i < rise.length; i += 1) assert.ok(rise[i] > rise[i - 1]);
  assert.equal(transitionState(at(1.0), 10).canvasOpacity, 0);
  assert.ok(transitionState(at(0.9), 10).canvasOpacity > 0);
  assert.equal(transitionState(at(1.0), 10).coverOpacity, 1);
});

test('the menu rises row by row, 0.05 seconds apart, from 0.8 to 1.1 seconds', () => {
  const rows = 6;
  assert.ok(transitionState(at(0.79), 10, rows).menuReveal.every(v => v === 0));
  for (let j = 0; j < rows; j += 1) {
    const start = 0.8 + 0.05 * j;
    assert.equal(transitionState(at(start - 0.001), 10, rows).menuReveal[j], 0, 'row ' + j + ' waits');
    assert.ok(transitionState(at(start + 0.03), 10, rows).menuReveal[j] > 0, 'row ' + j + ' rises');
  }
  near(MT.MENU_GAP_S, 0.05);
  // a later row is never ahead of an earlier one
  for (const seconds of [0.85, 0.9, 0.95, 1.0, 1.05]) {
    const reveal = transitionState(at(seconds), 10, rows).menuReveal;
    for (let j = 1; j < rows; j += 1) assert.ok(reveal[j - 1] >= reveal[j]);
  }
  assert.equal(transitionState(1, 10, 4).menuReveal.length, 4);
  assert.ok(transitionState(1, 10, 4).menuReveal.every(v => v === 1));
});

test('the pile rectangle goes from the gathering size to the icon of the button, to the pixel', () => {
  const geom = { stack: { cx: 640, cy: 300, h: 300, aspect: 0.75 }, icon: { cx: 1100, cy: 32, w: 22, h: 28 } };
  const first = pileRect(transitionState(0, 10), geom);
  assert.deepEqual(first, { cx: 640, cy: 300, w: 225, h: 300 });
  const last = pileRect(transitionState(1, 10), geom);
  assert.deepEqual(last, { cx: 1100, cy: 32, w: 22, h: 28 });
  const middle = pileRect(transitionState(at(0.52), 10), geom);
  assert.ok(middle.cx > 640 && middle.cx < 1100 && middle.h < 300 && middle.h > 28);
});

test('scrolling past the last poster is t; letting go at 0.5 or more finishes, below goes back', () => {
  assert.equal(scrollT(0, 500), 0);
  assert.equal(scrollT(-40, 500), 0);
  near(scrollT(250, 500), 0.5);
  assert.equal(scrollT(900, 500), 1);
  assert.equal(scrollT(100, 0), 0);
  assert.equal(releaseTarget(0.4), 0);
  assert.equal(releaseTarget(0.5), 1);
  assert.equal(releaseTarget(0.6), 1);
  assert.equal(MT.TAIL_VH, 0.6);
  assert.equal(MT.RELEASE_MS, 150);
  assert.equal(MT.SNAP_MS, 300);
});

test('no hex color and no name in the transition module', () => {
  const source = fs.readFileSync(path.join(site, 'marketplace-transition.js'), 'utf8');
  assert.doesNotMatch(source, /#[0-9a-fA-F]{3,8}\b/);
  assert.doesNotMatch(source, /innerHTML|author_name|teacher_name/);
});
