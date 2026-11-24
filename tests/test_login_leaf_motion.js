'use strict';
// 교사 로그인 중 화면(login-leaf.js, login-leaf-scene.js)의 순수 계산과 정적 확인.
// DOM·브라우저·서버 없이 vm으로 파일을 불러 LoginLeaf._test 와 LoginLeafScene 의 계산 함수만 쓴다.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const read = (file) => fs.readFileSync(path.join(root, file), 'utf8');

function load(file) {
  const sandbox = { window: {}, console };
  vm.runInNewContext(read(file), sandbox, { filename: file });
  return sandbox.window;
}

const LoginLeaf = load('학생용_프로그램/login-leaf.js').LoginLeaf;
const T = LoginLeaf._test;

const W = 1280;
const H = 800;
// 지금 카드 안 무대(LEAF-2부터는 큰 카드 전체)와 같은 모양의 상자
const box = { cx: 640, cy: 400, w: 1240, h: 760, left: 20, bottom: 780 };
const DT = 0.016;

function newFlight(o) { return T.createFlight(W, H, box, o); }
function run(f, seconds, trace, b = box) {
  const n = Math.round(seconds / DT);
  for (let i = 0; i < n; i++) {
    const before = { x: f.p.x, y: f.p.y };
    T.stepFlight(f, DT, b);
    trace?.push(Math.hypot(f.p.x - before.x, f.p.y - before.y));
  }
}
// 한 걸음의 위치 변화가 바로 앞 걸음의 3배(+ 2px의 여유)를 넘지 않는다
function assertNoJerk(trace, label) {
  for (let i = 1; i < trace.length; i++) {
    assert.ok(trace[i] <= trace[i - 1] * 3 + 2, `${label}: step ${i} moved ${trace[i].toFixed(2)}px after ${trace[i - 1].toFixed(2)}px`);
  }
}

test('LoginLeaf keeps its public promise', () => {
  assert.equal(LoginLeaf.MIN_WAIT_MS, 900);
  assert.equal(typeof LoginLeaf.start, 'function');
});

test('spring: a still leaf on its guide stays; a far leaf converges without overshooting wildly', () => {
  const p = { x: 0, y: 0 };
  const v = { x: 0, y: 0 };
  for (let i = 0; i < 300; i++) T.springStep(p, v, { x: 100, y: -50 }, DT, 11);
  assert.ok(Math.abs(p.x - 100) < 0.5 && Math.abs(p.y + 50) < 0.5);
  assert.ok(Math.hypot(v.x, v.y) < 0.5);
  const q = { x: 100, y: 100 };
  const w = { x: 0, y: 0 };
  T.springStep(q, w, { x: 100, y: 100 }, DT, 11);
  assert.deepEqual(q, { x: 100, y: 100 });
});

test('enter starts off the left edge with speed and arrives without stopping', () => {
  const f = newFlight();
  assert.ok(f.p.x < 0, 'starts left of the screen');
  assert.ok(f.v.x > 100, 'already moving right');
  const trace = [];
  run(f, 0.6, trace);
  assert.equal(f.phase, 'enter');
  run(f, 0.6, trace);
  assert.equal(f.phase, 'hover');
  assert.ok(Math.hypot(f.v.x, f.v.y) > 5, 'no dead stop at arrival');
  assertNoJerk(trace, 'enter');
});

test('enter -> hover -> exit has no jerks and ends off the right/top edge', () => {
  const f = newFlight();
  const trace = [];
  run(f, 2.2, trace);
  T.beginExit(f);
  run(f, 0.4, trace);
  let guard = 0;
  while (!f.exitDone && guard++ < 200) run(f, DT, trace);
  assertNoJerk(trace, 'exit');
  assert.ok(f.exitDone);
  assert.ok(f.p.x > W || f.p.y < 0, `ended at ${f.p.x.toFixed(0)}, ${f.p.y.toFixed(0)}`);
  assert.ok(f.p.x > W * 0.9 && f.p.y < H * 0.3, 'to the upper right');
  assert.ok(f.pt <= 1.6 + 0.02, 'exit finishes within its limit');
});

test('exit can start right after entering (during the enter arrival) without jerks', () => {
  const f = newFlight();
  const trace = [];
  run(f, 1.0, trace);
  T.beginExit(f);
  run(f, 1.7, trace);
  assertNoJerk(trace, 'exit-early');
  assert.ok(f.exitDone);
});

test('hover -> fall has no jerks, ends on the floor and nearly at rest', () => {
  const f = newFlight();
  const trace = [];
  run(f, 2.4, trace);
  T.beginFall(f);
  let guard = 0;
  while (!f.fallDone && guard++ < 300) run(f, DT, trace);
  assert.ok(f.fallDone);
  assertNoJerk(trace, 'fall');
  run(f, 0.3, trace);
  const floor = box.bottom - 16 * (W / 1280);
  assert.ok(Math.abs(f.p.y - floor) < 6, `floor ${floor}, leaf ${f.p.y.toFixed(1)}`);
  assert.ok(Math.hypot(f.v.x, f.v.y) < 12, `speed ${Math.hypot(f.v.x, f.v.y).toFixed(1)}`);
  assert.ok(f.wither >= 0.99, 'withered');
  assert.ok(Math.abs(f.out.r - 74) < 12, `lies at about 74deg, got ${f.out.r.toFixed(1)}`);
});

test('exitScale: default leaves the size at 1; 1.5 ends at 1.5', () => {
  const a = newFlight();
  run(a, 2.2);
  T.beginExit(a);
  run(a, 1.7);
  assert.equal(a.out.scale, 1);
  assert.equal(a.scale, 1);
  const b = newFlight({ exitScale: 1.5 });
  run(b, 2.2);
  T.beginExit(b);
  run(b, 1.7);
  assert.ok(Math.abs(b.out.scale - 1.5) < 0.01, `scale ${b.out.scale}`);
});

test('flow speed follows the leaf phase: 0 -> 1 entering, 1 flying, up to 1.6 on exit, 0 within 0.45s on fail', () => {
  assert.equal(T.flowFor('enter', 0, 0), 0);
  assert.equal(T.flowFor('enter', 1, 1), 1);
  assert.equal(T.flowFor('hover', 0, 3), 1);
  assert.equal(T.flowFor('exit', 0, 0), 1);
  assert.ok(Math.abs(T.flowFor('exit', 0, 0.6) - 1.6) < 1e-9);
  assert.ok(Math.abs(T.flowFor('exit', 0, 5) - 1.6) < 1e-9);
  assert.equal(T.flowFor('fall', 0, 0), 1);
  assert.equal(T.flowFor('fall', 0, 0.45), 0);
  assert.equal(T.flowFor('fall', 0, 2), 0);
});

test('width narrows and widens while flying (the leaf turns over) and the tip stays about to the right', () => {
  const f = newFlight();
  let lo = 2;
  let hi = 0;
  run(f, 1.2);
  for (let i = 0; i < 400; i++) {
    T.stepFlight(f, DT, box);
    lo = Math.min(lo, f.out.w);
    hi = Math.max(hi, f.out.w);
    assert.ok(f.out.r > 40 && f.out.r < 140, `tilt ${f.out.r.toFixed(1)}`);
  }
  assert.ok(lo < 0.85 && hi > 0.95, `width ${lo.toFixed(2)}..${hi.toFixed(2)}`);
});

test('login-leaf.js keeps the reduced-motion and high-contrast paths (still)', () => {
  const src = read('학생용_프로그램/login-leaf.js');
  assert.ok(src.includes("prefers-reduced-motion: reduce"));
  assert.ok(src.includes("theme-high-contrast"));
  assert.ok(/const still = reduce \|\| plain;/.test(src));
  assert.ok(/if \(still\) \{ leaf\.remove\(\); return; \}/.test(src), 'success() does not fly the leaf when still');
});

// ---- LEAF-2: 카드 확대 ----
test('bigRect leaves 20px on PC and 12px at 700px or narrower and is the leaf stage', () => {
  const a = T.bigRect(1280, 800);
  assert.deepEqual([a.left, a.top, a.w, a.h, a.bottom], [20, 20, 1240, 760, 780]);
  assert.equal(a.cx, 640);
  assert.equal(a.cy, 400);
  const b = T.bigRect(700, 900);
  assert.deepEqual([b.left, b.w, b.h], [12, 676, 876]);
  const c = T.bigRect(701, 900);
  assert.deepEqual([c.left, c.w], [20, 661]);
  const tiny = T.bigRect(30, 30);
  assert.ok(tiny.w >= 0 && tiny.h >= 0);
});

test('card expansion is skipped for reduced motion / high contrast and leaves nothing behind on close', () => {
  const src = read('학생용_프로그램/login-leaf.js');
  assert.ok(/const big = !still;/.test(src));
  // expandBig() is called only in the branch that starts the flight (not still)
  assert.equal(src.split('expandBig();').length, 2);
  const ready = src.slice(src.indexOf('const ready = (async'), src.indexOf("addEventListener('resize'"));
  assert.ok(ready.indexOf('if (still) {') < ready.indexOf('expandBig();'));
  assert.ok(ready.indexOf('expandBig();') > ready.indexOf('} else {'));
  const close = src.slice(src.indexOf('function close()'), src.indexOf('return {\n      host,'));
  assert.ok(close.includes('holder?.remove()'), 'the place holder is removed by close()');
  assert.ok(close.includes("'is-big'"));
  assert.ok(close.includes('HOST_STYLE_KEYS'));
});

test('retry, forgot, resubmit and Esc all go through leave(): shrink, then close, then the callback, once', () => {
  const src = read('학생용_프로그램/login-leaf.js');
  const leave = src.slice(src.indexOf('function leave('), src.indexOf('function retry()'));
  assert.ok(leave.includes('if (leaving || closed) return;'), 'a second press during the shrink does nothing');
  assert.ok(leave.indexOf('close();') < leave.indexOf('callback?.()'));
  assert.ok(/SHRINK_MS = 220/.test(src) && /BIG_MS = 360/.test(src) && /FILL_MS = 300/.test(src));
  assert.ok(src.includes("cubic-bezier(.7, 0, .3, 1)"));
  assert.ok(src.includes('leave(opts.onRetry)'));
  assert.ok(src.includes('leave(opts.onForgot)'));
  assert.ok(src.includes('leave(opts.onResubmit)'));
  assert.ok(!/close\(\); opts\.on/.test(src), 'no button closes the card without the shrink');
});

test('success() keeps the card covering the screen; only close() puts it back', () => {
  const src = read('학생용_프로그램/login-leaf.js');
  const success = src.slice(src.indexOf('async success()'), src.indexOf('async fail('));
  assert.ok(success.includes("top: '0px', left: '0px', width: '100vw', height: '100vh', borderRadius: '0'"));
  assert.ok(success.includes("host.classList.add('is-expanding')"));
  assert.ok(!success.includes('close()'));
  assert.ok(!success.includes('HOST_STYLE_KEYS'));
});

test('login-leaf.css lays out the big card without touching the still layout', () => {
  const css = read('학생용_프로그램/login-leaf.css');
  assert.ok(css.includes('.leaf-login-host.is-big .leaf-login-stage'));
  assert.ok(/\.leaf-login-host\.is-big \.leaf-login-result \{[^}]*min\(420px/.test(css));
  assert.ok(/\.leaf-login-host\.is-big \.leaf-login-label \{[^}]*bottom/.test(css));
});
