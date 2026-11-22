'use strict';
// EXHIBIT: pure formulas of the exhibition wheel (no DOM). Run with: node --test tests/test_exhibition_wheel.js
const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');

const wheel = require(path.join(__dirname, '../cloud/site/cloud-exhibition-wheel.js'));
const near = (actual, expected, epsilon = 1e-6) => assert.ok(Math.abs(actual - expected) <= epsilon, `${actual} !~ ${expected}`);

test('layout follows the card formulas on a wide stage', () => {
  const d = wheel.layout(1280, 560, 6);
  near(d.cardW, Math.min(560 * 0.38 * 1.45, 1280 * 0.34));
  near(d.cardH, d.cardW / 1.45);
  near(d.ringR, d.cardH * 1.02);
  near(d.drumR, d.cardH * 2.22);
  near(d.bowR, d.cardH * 1.82);
  near(d.perspective, d.cardH * 2.7);
  near(d.ringScale, Math.min(1, Math.max(0.16, ((2 * Math.PI * d.ringR) / 6) * 0.82 / d.cardW)));
  assert.equal(d.narrow, false);
});

test('ring scale is clamped to 0.16..1', () => {
  assert.equal(wheel.layout(1280, 560, 1).ringScale, 1);
  assert.equal(wheel.layout(1280, 560, 200).ringScale, 0.16);
});

test('narrow stage: card is 60% of the width and the circle stays 16px inside both edges', () => {
  for (const width of [320, 390, 480, 599]) {
    for (const n of [3, 8, 24]) {
      const d = wheel.layout(width, 340, n);
      near(d.cardW, width * 0.6);
      assert.equal(d.narrow, true);
      const reach = d.ringR + (d.ringScale * d.cardW) / 2;
      assert.ok(reach <= width / 2 - 16 + 1e-6 || d.ringR === 20, `width ${width} n ${n} reach ${reach}`);
    }
  }
  assert.equal(wheel.layout(600, 340, 5).narrow, false);
});

test('ring state (progress 0): cards sit on a circle, nothing is hidden, the drum is not pushed back', () => {
  const d = wheel.layout(1280, 560, 8);
  const f0 = wheel.frame(0, 0, 8, d);
  const f2 = wheel.frame(0, 2, 8, d);
  assert.equal(f0.N, 0);
  assert.equal(f0.O, 0);
  assert.equal(f2.hidden, false);
  assert.equal(f0.plate, 'translateZ(0.00px)');
  assert.match(f2.transform, /rotateZ\(90\.000deg\)/);          // k * 360 / n
  assert.match(f2.transform, new RegExp(`translateY\\(${(-d.ringR).toFixed(2)}px\\)`));
  assert.match(f2.transform, /rotateX\(0\.000deg\)/);
  assert.equal(f0.centerOpacity, 1);
  assert.equal(f0.labelOpacity, 0);
  assert.equal(f0.tocOpacity, 0);
});

test('drum state (progress >= 1): rotateX uses k*40deg, far cards are hidden, front card is on top', () => {
  const d = wheel.layout(1280, 560, 8);
  const front = wheel.frame(1, 0, 8, d);       // O = 0, card 0 in front
  const next = wheel.frame(1, 1, 8, d);
  const far = wheel.frame(1, 2, 8, d);         // |k| = 2 > 1.6
  assert.equal(front.N, 1);
  assert.equal(front.hidden, false);
  assert.equal(next.hidden, false);
  assert.equal(far.hidden, true);
  assert.match(next.transform, /rotateX\(40\.000deg\)/);
  assert.match(next.transform, new RegExp(`translateZ\\(${d.drumR.toFixed(2)}px\\)`));
  assert.match(next.transform, /rotateZ\(0\.000deg\)/);
  assert.equal(front.plate, `translateZ(${(-d.drumR).toFixed(2)}px)`);
  assert.ok(front.zIndex > next.zIndex && next.zIndex > far.zIndex);
  assert.equal(front.zIndex, 100);
  // card 3 in front: O = progress - 1 = 3 -> k for card 3 is 0
  const f3 = wheel.frame(4, 3, 8, d);
  assert.equal(f3.k, 0);
  assert.equal(f3.O, 3);
  assert.equal(wheel.frame(4, 5, 8, d).hidden, true);
});

test('bow is zero at the front and bends sideways with distance', () => {
  near(wheel.bowOf(0, 300), 0);
  assert.ok(wheel.bowOf((40 * Math.PI) / 180, 300) < 0);
  near(wheel.bowOf(Math.PI / 2, 300), -300);
});

test('table of contents opacity is clamp((N - 0.5) * 2, 0, 1): hidden up to N = 0.5, then fades in', () => {
  const d = wheel.layout(1280, 560, 8);
  const at = progress => wheel.frame(progress, 0, 8, d).tocOpacity;
  assert.equal(at(0), 0);
  assert.equal(at(0.25), 0);
  assert.equal(at(0.5), 0);
  near(at(0.75), 0.5);
  assert.equal(at(1), 1);
  assert.equal(at(5), 1);
  // the label fades with N itself
  near(wheel.frame(0.3, 0, 8, d).labelOpacity, 0.3);
  near(wheel.frame(0.3, 0, 8, d).centerOpacity, 0.7);
});

test('hiding of far cards only starts after N > 0.5', () => {
  const d = wheel.layout(1280, 560, 8);
  assert.equal(wheel.frame(0.5, 5, 8, d).hidden, false);
  assert.equal(wheel.frame(0.6, 5, 8, d).hidden, true);
});

test('follow constants match the card', () => {
  assert.equal(wheel.constants.FOLLOW, 0.12);
  assert.equal(wheel.constants.STOP_AT, 0.0005);
  assert.equal(wheel.constants.WHEEL_DIVISOR, 900);
  assert.equal(wheel.constants.DRAG_DIVISOR, 420);
  assert.equal(wheel.constants.CLICK_SLOP, 6);
});

// ---------------------------------------------------------------- SHOWSTACK: the teacher's stack mode
test('stack mode, N = 1: the front card is flat and sharp, neighbours go gap up/down, small, faint and blurred', () => {
  const d = Object.assign({}, wheel.layout(1280, 560, 8), {stackScale: undefined})   // no stackScale means 1;
  const gap = d.cardH * 0.62;
  const front = wheel.frame(1, 0, 8, d, 'stack');
  assert.match(front.transform, /^translateY\(0\.00px\) rotateZ\(0\.000deg\) translateY\(0\.00px\) scale\(1\.0000\)$/);
  assert.equal(front.filter, 'blur(0.00px)');
  assert.equal(front.blur, 0);
  assert.equal(front.opacity, 1);
  assert.equal(front.plate, 'none');
  assert.equal(front.inner, 'none');
  assert.equal(front.hidden, false);
  assert.equal(front.zIndex, 100);
  for (const sign of [1, -1]) {
    const f = wheel.frame(1, sign < 0 ? -1 : 1, 8, d, 'stack');     // index -1 is only a formula check (k = -1)
    assert.ok(f.transform.startsWith(`translateY(${(sign * gap).toFixed(2)}px)`), f.transform);
    assert.match(f.transform, /scale\(0\.8400\)$/);
    assert.equal(f.filter, 'blur(5.00px)');
    assert.equal(f.opacity, 1);
    assert.equal(f.hidden, false);
  }
  const two = wheel.frame(1, 2, 8, d, 'stack');
  assert.match(two.transform, /scale\(0\.6800\)$/);
  assert.equal(two.filter, 'blur(10.00px)');
  near(two.opacity, 0.4);
  assert.equal(two.hidden, false);               // 2 <= 2.2
  assert.equal(wheel.frame(1, 3, 8, d, 'stack').hidden, true);   // 3 > 2.2
  assert.equal(wheel.frame(4, 0, 8, d, 'stack').hidden, true);   // k = -3
  assert.equal(wheel.frame(1, 3, 8, d, 'stack').k, 3);
  for (const stackFrame of [front, two]) {
    assert.doesNotMatch(stackFrame.transform, /rotateX|translateZ|translateX/);
  }
});

test('stack mode, N = 0: the same ring as the drum (rotateZ and translateY(-ringR), ring scale)', () => {
  const d = wheel.layout(1280, 560, 8);
  const f2 = wheel.frame(0, 2, 8, d, 'stack');
  assert.equal(f2.hidden, false);
  assert.match(f2.transform, /rotateZ\(90\.000deg\)/);
  assert.ok(f2.transform.includes(`translateY(${(-d.ringR).toFixed(2)}px)`), f2.transform);
  assert.ok(f2.transform.startsWith('translateY(0.00px)'));
  assert.ok(f2.transform.endsWith(`scale(${d.ringScale.toFixed(4)})`), f2.transform);
  assert.equal(f2.blur, 0);
  assert.equal(f2.opacity, 1);
  assert.equal(f2.centerOpacity, 1);
  assert.equal(f2.tocOpacity, 0);
});

test('stack mode, N = 0.5 and below: far cards are still shown, blur and travel grow with N', () => {
  const d = wheel.layout(1280, 560, 8);
  assert.equal(wheel.frame(0.5, 5, 8, d, 'stack').hidden, false);
  assert.equal(wheel.frame(0.6, 5, 8, d, 'stack').hidden, true);
  near(wheel.frame(0.5, 1, 8, d, 'stack').blur, 2.5);
  near(wheel.frame(0.5, 2, 8, d, 'stack').opacity, 0.7);
});

test('drum mode and the default argument give exactly the same result', () => {
  const d = wheel.layout(1280, 560, 8);
  for (const progress of [0, 0.3, 1, 2.5, 8]) {
    for (let index = 0; index < 8; index++) {
      const base = wheel.frame(progress, index, 8, d);
      assert.deepEqual(wheel.frame(progress, index, 8, d, 'drum'), base);
      assert.deepEqual(wheel.frame(progress, index, 8, d, undefined), base);
      assert.equal(Object.hasOwn(base, 'filter'), false);
      assert.match(base.transform, /rotateX/);
    }
  }
});

test('stack mode with stackScale 1.75: front card scale(1.75), neighbours at gap * 1.75, ring unchanged', () => {
  const d = Object.assign({}, wheel.layout(1280, 560, 8), {stackScale: 1.75});
  const front = wheel.frame(1, 0, 8, d, 'stack');
  assert.ok(front.transform.endsWith('scale(1.7500)'), front.transform);
  const gap = d.cardH * 0.62 * 1.75;
  assert.ok(wheel.frame(1, 1, 8, d, 'stack').transform.startsWith(`translateY(${gap.toFixed(2)}px)`));
  assert.ok(wheel.frame(1, -1, 8, d, 'stack').transform.startsWith(`translateY(${(-gap).toFixed(2)}px)`));
  assert.ok(wheel.frame(1, 1, 8, d, 'stack').transform.endsWith(`scale(${(0.84 * 1.75).toFixed(4)})`));
  assert.equal(wheel.frame(0, 2, 8, d, 'stack').transform, wheel.frame(0, 2, 8, wheel.layout(1280, 560, 8), 'stack').transform);
});

test('layout stackScale is clamped to 1..2 and follows the stage box', () => {
  const wide = wheel.layout(1150, 470 * 0.84, 6, 470);
  assert.ok(wide.stackScale > 1.5 && wide.stackScale <= 2, wide.stackScale);
  assert.equal(wheel.layout(4000, 560, 6, 5000).stackScale, 2);
  assert.equal(wheel.layout(1280, 560, 6, 10).stackScale, 1);
});
