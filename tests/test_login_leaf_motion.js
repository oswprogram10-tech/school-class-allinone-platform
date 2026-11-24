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
  const success = src.slice(src.indexOf('async success('), src.indexOf('async fail('));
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

// ---- LEAF-3: 선 그림 배경 ----
const Scene = load('학생용_프로그램/login-leaf-scene.js').LoginLeafScene;

test('dayOrNight: 6 <= hour < 18 is day (same boundary as the 3D meadow sun)', () => {
  assert.equal(Scene.dayOrNight(5.9), 'night');
  assert.equal(Scene.dayOrNight(6), 'day');
  assert.equal(Scene.dayOrNight(12), 'day');
  assert.equal(Scene.dayOrNight(17.9), 'day');
  assert.equal(Scene.dayOrNight(18), 'night');
  assert.equal(Scene.dayOrNight(0), 'night');
  assert.equal(Scene.dayOrNight(23.99), 'night');
  assert.equal(Scene.dayOrNight(30), 'day'); // 30h wraps to 6h of the next day
  assert.ok(['day', 'night'].includes(Scene.dayOrNight()));
  assert.ok(['day', 'night'].includes(Scene.dayOrNight('x')));
});

test('dayOrNight agrees with the meadow sun elevation formula away from the exact boundaries', () => {
  for (let h = 0; h < 24; h += 0.25) {
    if (h === 6 || h === 18) continue;
    const elev = 60 * Math.sin(Math.PI * (h - 6) / 12);
    assert.equal(Scene.dayOrNight(h), elev >= 0 ? 'day' : 'night', 'hour ' + h);
  }
});

test('scene drawing is deterministic and has six flowing layers', () => {
  const a = Scene._test.stats();
  const b = Scene._test.stats();
  assert.equal(JSON.stringify(a), JSON.stringify(b));
  assert.equal(a.layers, 6);
  assert.ok(a.uniqueShapes > 150 && a.domShapes < 1000, JSON.stringify(a));
  assert.equal(Scene._test.layers().lyrs.map((l) => l.name).join(','), 'cloud,ridge,village,river,fore,wind');
  assert.equal(Scene._test.layers().lyrs.map((l) => l.inner).join(''), Scene._test.layers().lyrs.map((l) => l.inner).join(''));
});

test('the new file defines no el() helper and the line-art classes match the css', () => {
  const src = read('학생용_프로그램/login-leaf-scene.js');
  assert.ok(!/function el\b|\bel\s*=\s*\(/.test(src));
  assert.ok(!/\bel\(/.test(src));
  const css = read('학생용_프로그램/login-leaf.css');
  const used = new Set();
  for (const l of Scene._test.layers().lyrs) for (const m of l.inner.matchAll(/class="([^"]+)"/g)) used.add(m[1]);
  for (const cls of used) assert.ok(css.includes('.lls-scene svg .' + cls), 'css rule for .' + cls);
});

test('css: colors live in --lls-* variables at the top; the scene uses no filter and animates only transform/opacity', () => {
  const css = read('학생용_프로그램/login-leaf.css');
  const firstRule = css.slice(css.indexOf('.lls-scene, .leaf-login-view[data-time="day"]'), css.indexOf('.lls-scene[data-time="night"]'));
  assert.ok(css.indexOf('--lls-bg') < css.indexOf('.leaf-login-host.is-leaving-form'), 'variables come before the other rules');
  assert.ok(firstRule.includes('--lls-ink') && firstRule.includes('--lls-paper'));
  const sceneCss = css.slice(css.indexOf('.leaf-login-host.has-scene'), css.indexOf('/* 배경 위의 글자'));
  assert.ok(!/(^|[^-])filter\s*:/m.test(sceneCss) && !sceneCss.includes('backdrop-filter: blur'));
  const keyframes = [...sceneCss.matchAll(/@keyframes lls-[\w-]+ \{([\s\S]*?\})\s*\}/g)].map((m) => m[1]);
  assert.ok(keyframes.length >= 7);
  for (const k of keyframes) assert.ok(!/(left|top|width|height|margin)\s*:/.test(k), k);
  assert.ok(sceneCss.includes('translate3d(-50%, 0, 0)'));
});

test('essay.html (teacher) loads the scene before login-leaf.js; no other page loads either', () => {
  const teacher = read('교사용_프로그램/essay.html');
  const a = teacher.indexOf('login-leaf-scene.js');
  const b = teacher.indexOf('login-leaf.js');
  assert.ok(a > 0 && b > a, 'scene file comes first');
  assert.ok(teacher.includes('<script defer src="/학생용_프로그램/login-leaf-scene.js"></script>'));
  const pages = [];
  for (const dir of ['학생용_프로그램', '교사용_프로그램', 'cloud/site']) {
    for (const name of fs.readdirSync(path.join(root, dir))) if (name.endsWith('.html')) pages.push(dir + '/' + name);
  }
  assert.ok(pages.length > 3);
  for (const page of pages) {
    if (page === '교사용_프로그램/essay.html') continue;
    const html = read(page);
    assert.ok(!html.includes('login-leaf'), page + ' must not load the teacher login leaf');
  }
});

test('login-leaf.js builds the scene only for the big card and works without LoginLeafScene', () => {
  const src = read('학생용_프로그램/login-leaf.js');
  assert.ok(src.includes("big && typeof LoginLeafScene !== 'undefined'"));
  assert.ok(src.includes('LoginLeafScene.dayOrNight(opts.hour)'));
  assert.ok(/try \{ scene = LoginLeafScene\.build/.test(src));
  assert.ok(src.includes("document.removeEventListener('visibilitychange', onVisibility)"));
  assert.ok(src.includes('scene?.remove()'));
  assert.ok(src.includes('document.hidden'));
});

// ---- LEAF-3b: 해와 빛 번짐, 스위치 감추기, 가림막 ----
test('sun/moon and glow share one svg; the glow is a circle drawn in that svg', () => {
  const sky = Scene._test.layers().sky;
  assert.ok(sky.includes('class="glow"') && sky.includes('class="solid"'));
  assert.ok(sky.includes('radialGradient'));
  const src = read('학생용_프로그램/login-leaf-scene.js');
  assert.ok(src.includes('xMaxYMin slice'));
  const css = read('학생용_프로그램/login-leaf.css');
  assert.ok(!/\.lls-sky \{[^}]*radial-gradient/.test(css), 'no separate css glow');
  assert.ok(css.includes('.lls-scene svg .glow'));
});

test('big card hides floating switches through a body class and a scrim, both removed by close() and never made for still', () => {
  const src = read('학생용_프로그램/login-leaf.js');
  const css = read('학생용_프로그램/login-leaf.css');
  const expand = src.slice(src.indexOf('function expandBig()'), src.indexOf('function place('));
  assert.ok(expand.includes("classList.add('leaf-login-big')") && !/scrim/.test(src));
  assert.equal(src.split('expandBig();').length, 2, 'only called in the non-still branch');
  const close = src.slice(src.indexOf('function close()'), src.indexOf('return {\n      host,'));
  assert.ok(close.includes("classList.remove('leaf-login-big')") );
  assert.ok(src.includes("host.classList.add('is-shrinking')"));
  assert.ok(/body\[data-role="teacher"\]\.leaf-login-big :is\(#theme-toggle[^)]*\) \{ visibility: hidden; \}/.test(css));
  assert.ok(!css.includes('leaf-login-scrim'), 'no separate scrim element');
  assert.ok(/\.login-panel-inner\.leaf-login-host\.is-big \{[^}]*0 0 0 100vmax rgba\(12, 20, 46, 0\.55\)/.test(css));
  assert.ok(css.includes('.is-big.is-shrinking { animation: leaf-login-dim-out 0.22s'));
  assert.ok(/not\(\.theme-high-contrast\) \.login-panel-inner\.leaf-login-host\.is-big/.test(css));
});

// ---- LEAF-5: 2D 잎에서 3D 잎으로 잇기 ----
test('2D exit: onExitNear (0.65s after the exit starts) comes before the leaf is gone, and the leaf leaves in about a second', () => {
  const src = read('학생용_프로그램/login-leaf.js');
  const near = Number(/const EXIT_NEAR_S = ([\d.]+);/.exec(src)[1]);
  const f = newFlight({ exitScale: 1.5 });
  run(f, 2.5);
  T.beginExit(f);
  let nearAt = null, goneAt = null;
  for (let i = 0; i < 200 && goneAt === null; i++) {
    T.stepFlight(f, DT, box);
    if (nearAt === null && f.pt >= near) nearAt = f.pt;
    if (f.exitDone) goneAt = f.pt;
  }
  assert.ok(nearAt !== null && goneAt !== null && nearAt < goneAt, `near ${nearAt}, gone ${goneAt}`);
  assert.ok(goneAt > 0.85 && goneAt < 1.3, `the 2D leaf is gone ${goneAt}s after the exit starts`);
  // 3D 잎은 장면이 떠오르기 시작한 뒤 0.45초쯤에 화면에 들어온다(test_meadow_landing_path.js) → 나간 직후(0.35초 이하)에 들어온다
  const enterAfterNear = 0.45;
  assert.ok(near + enterAfterNear - goneAt <= 0.35, `gap ${(near + enterAfterNear - goneAt).toFixed(2)}s`);
  assert.ok(near + enterAfterNear - goneAt > -0.35, 'and the 3D leaf does not come long before the 2D leaf is gone');
});

test('success({ onExitNear }) is wired once, only for the exit phase, and a throwing callback does not stop the exit', () => {
  const src = read('학생용_프로그램/login-leaf.js');
  assert.ok(src.includes("exitNear = typeof successOpts?.onExitNear === 'function' ? successOpts.onExitNear : null;"));
  assert.ok(/if \(phase === 'exit' && exitNear && flight\.pt >= EXIT_NEAR_S\) \{\s*const near = exitNear;\s*exitNear = null;\s*try \{ near\(\); \}/.test(src));
  assert.ok(src.includes("performance.mark('tg-leaf-2d-out')"));
  const scene = read('학생용_프로그램/meadow-scene.js');
  assert.ok(scene.includes("performance.mark('tg-leaf-3d-in')"));
});

test('2D leaf green is close to the 3D hero leaf green (#79c23f to #4e962a), withered colors stay', () => {
  const src = read('학생용_프로그램/login-leaf.js');
  const m = /const COLORS = \[\s*\[\[(\d+), (\d+), (\d+)\], \[(\d+), (\d+), (\d+)\]\],\s*\[\[234, 200, 78\], \[196, 152, 44\]\],\s*\[\[160, 108, 60\], \[104, 70, 38\]\],\s*\];/.exec(src);
  assert.ok(m, 'yellow and brown rows are unchanged');
  const a = m.slice(1, 4).map(Number), b = m.slice(4, 7).map(Number);
  const d = (x, y) => Math.hypot(x[0] - y[0], x[1] - y[1], x[2] - y[2]);
  assert.ok(d(a, [121, 194, 63]) < 25, `top ${a}`);
  assert.ok(d(b, [78, 150, 42]) < 25, `bottom ${b}`);
});

function pickFunction(source, name) {
  const start = source.indexOf(name);
  assert.ok(start >= 0, `${name} found`);
  let depth = 0, i = source.indexOf('{', start);
  for (let j = i; j < source.length; j++) {
    if (source[j] === '{') depth++;
    else if (source[j] === '}' && --depth === 0) return source.slice(start, j + 1);
  }
  throw new Error('unbalanced');
}

test('essay.js startTeacherLoginLeaf: exitScale 1.5 only when the 3D intro is due, otherwise 1', () => {
  const essay = read('학생용_프로그램/essay.js');
  const fn = pickFunction(essay, 'function startTeacherLoginLeaf(form)');
  for (const [meadow, want] of [[{ introDue: () => true, preload() {} }, 1.5], [{ introDue: () => false, preload() {} }, 1], [{ preload() {} }, 1], [undefined, 1]]) {
    let seen = null;
    const form = { closest: () => ({}), querySelector: () => null };
    const make = new Function('role', 'LoginLeaf', 'TeacherMeadow', '$', `${fn}\nreturn startTeacherLoginLeaf;`);
    const start = make('teacher', { start: (o) => { seen = o; return {}; } }, meadow, () => null);
    start(form);
    assert.equal(seen.exitScale, want, JSON.stringify(Object.keys(meadow || {})));
  }
});

test('essay.js playTeacherLoginSuccess: starts the 3D scene when the 2D leaf is almost gone, once, and still works without that call', async () => {
  const essay = read('학생용_프로그램/essay.js');
  const fn = pickFunction(essay, 'async function playTeacherLoginSuccess(leaf,state)');
  const build = (meadow) => new Function('TeacherMeadow', `${fn}\nreturn playTeacherLoginSuccess;`)(meadow);
  const handle = () => ({ reveal: Promise.resolve('r'), toBackground() {} });

  // 1. 잎이 거의 나간 때 장면이 먼저 시작된다 → 성공이 끝난 뒤 다시 시작하지 않는다
  let plays = 0, order = [];
  const meadow = { play() { plays++; order.push('play'); return handle(); } };
  const leaf = { success: async (o) => { order.push('exiting'); o.onExitNear(); order.push('exited'); } };
  const r = await build(meadow)(leaf, { cancelled: false });
  assert.deepEqual(order, ['exiting', 'play', 'exited']);
  assert.equal(plays, 1);
  assert.equal(await r.reveal, 'r');
  assert.equal(r.leaf, leaf);

  // 2. 움직임 줄이기 등으로 onExitNear 가 불리지 않으면 지금처럼 성공 뒤에 시작한다
  plays = 0;
  const still = { success: async () => {} };
  await build({ play() { plays++; return handle(); } })(still, { cancelled: false });
  assert.equal(plays, 1);

  // 3. 이미 취소됐으면 시작하지 않는다 / 시작한 뒤 취소돼도 결과는 막힘 없이 돌려준다
  plays = 0;
  const cancelledFirst = { cancelled: true };
  await build({ play() { plays++; return handle(); } })({ success: async (o) => { o.onExitNear(); } }, cancelledFirst);
  assert.equal(plays, 0);
  const late = { cancelled: false };
  const rr = await build({ play() { plays++; return handle(); } })({ success: async (o) => { o.onExitNear(); late.cancelled = true; } }, late);
  assert.equal(plays, 1);
  assert.equal(await rr.reveal, undefined, 'a cancelled login releases the waiting view');

  // 4. TeacherMeadow 가 없으면 곧바로 풀린다
  const none = await build(undefined)({ success: async (o) => { o.onExitNear(); } }, { cancelled: false });
  assert.equal(await none.reveal, undefined);
});
