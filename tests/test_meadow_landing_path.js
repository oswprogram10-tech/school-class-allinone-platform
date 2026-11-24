'use strict';
// 교사 로그인 성공 뒤 3D 착륙의 길(meadow-landing-path.js)의 순수 계산 시험. three.js, WebGL, 브라우저 없이 node 만 쓴다.
// 장면 값은 실제 장면(meadow-scene.js, 시드 20261108)에서 계산한 잎 자리·CLOSE 값이다.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
const file = path.join(root, '학생용_프로그램/meadow-landing-path.js');
const source = fs.readFileSync(file, 'utf8').replace(/\r/g, '');
// 파일은 ES 모듈이다. export 만 떼어 같은 코드를 그대로 평가한다(import 문은 없다).
assert.doesNotMatch(source, /^import /m, 'the module has no imports (pure calculation)');
const P = new Function(`${source.replace(/^export /gm, '')}\nreturn { landingTimeline, landingWobble, makeLandingPath, projectPoint, leafScreenFraction };`)();

const unit = (a) => { const l = Math.hypot(...a); return a.map((v) => v / l); };
const REST_TIP = unit([0.728, -0.679, 0.096]);
const REST_FACE = (() => { const f = [-0.283, -0.17, 0.944], d = f[0] * REST_TIP[0] + f[1] * REST_TIP[1] + f[2] * REST_TIP[2]; return unit(f.map((v, i) => v - REST_TIP[i] * d)); })();
const BASE = {
  tree: { x: -9, z: -6, crownY: 8.4 },
  rest: [-2.136, 7.765, -2.761],
  close: { pos: [-1.825, 6.278, -0.023], look: [-2.143, 7.728, -2.783], fov: 26 },
  restAxes: { tip: REST_TIP, face: REST_FACE },
};
const ASPECTS = { '16:9': 16 / 9, '9:19.5': 9 / 19.5 };
const DT = 0.016;
const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
const near = (a, b, eps, msg) => { for (let i = 0; i < a.length; i++) assert.ok(Math.abs(a[i] - b[i]) <= eps, `${msg}: [${a}] vs [${b}]`); };
const make = (o = {}) => P.makeLandingPath({ ...BASE, aspect: ASPECTS['16:9'], ...o });
const leafOf = (p, t) => p.leafAt(t);
const camOf = (p, t) => p.camAt(t);

test('landingTimeline: 클로즈업 2.2초 + 비행 2.6초, 대시보드는 5.9초, 끝은 6.5초', () => {
  const T = P.landingTimeline();
  const want = { in0: 0.25, in1: 2.45, fly0: 2.45, fly1: 5.05, out0: 5.35, out1: 6.25, reveal: 5.9, end: 6.5 };
  for (const [k, v] of Object.entries(want)) assert.ok(Math.abs(T[k] - v) < 1e-9, `${k} ${T[k]} != ${v}`);
  const short = P.landingTimeline({ intro: 1, fly: 2 });
  assert.ok(Math.abs(short.fly1 - 3.25) < 1e-9 && Math.abs(short.reveal - 4.1) < 1e-9);
});

test('시간표는 장면 코드의 T 와 한도(teacher-meadow.js)와 맞는다', () => {
  const scene = fs.readFileSync(path.join(root, '학생용_프로그램/meadow-scene.js'), 'utf8');
  assert.match(scene, /from '\.\/meadow-landing-path\.js'/);
  assert.match(scene, /const T = landingTimeline\(\);/);
  const meadow = fs.readFileSync(path.join(root, '학생용_프로그램/teacher-meadow.js'), 'utf8');
  const limit = Number(/const REVEAL_LIMIT_MS = (\d+);/.exec(meadow)[1]);
  assert.ok(limit > P.landingTimeline().reveal * 1000, 'the dashboard limit is later than the reveal moment');
  assert.ok(limit < 12000);
});

test('잎의 자리·방위각·높이에서 도는 방향과 길이 비율이 정해진다', () => {
  const p = make();
  assert.ok(Math.abs(p.info.RP - 7.59) < 0.01 && Math.abs(p.info.YP - 7.765) < 1e-9);
  assert.ok(Math.abs(p.info.scale - p.info.RP / 3.9) < 1e-12);
  // 실제 CLOSE 의 방위각(0.695)이 앉는 자리(0.441)보다 크므로 잎은 방위각이 줄어드는 쪽으로 돈다
  assert.equal(p.info.dirSign, 1);
  assert.ok(Math.abs(p.info.offEnd - (0.6946 - 0.4409)) < 0.002);
  // CLOSE 가 반대쪽에 있으면 방향이 뒤집힌다
  const mirrored = make({ close: { pos: [-9 + 7.575 * Math.cos(0.441 - 0.25), 6.278, -6 + 7.575 * Math.sin(0.441 - 0.25)], look: BASE.close.look, fov: 26 } });
  assert.equal(mirrored.info.dirSign, -1);
});

for (const [name, aspect] of Object.entries(ASPECTS)) test(`잎과 카메라가 16ms 걸음마다 튀지 않는다 (${name}, in1·fly1 앞뒤 포함)`, () => {
  const p = make({ aspect });
  const T = p.timeline;
  let prevL = null, prevC = null, stepL = 0, stepC = 0, n = 0;
  for (let t = 0; t <= T.end + 0.5; t += DT) {
    const l = leafOf(p, t).slice(), c = camOf(p, t).pos.slice();
    if (prevL) {
      const sl = dist(l, prevL), sc = dist(c, prevC);
      if (n > 2) {
        assert.ok(sl <= stepL * 2.2 + 0.1, `leaf jumped at ${t.toFixed(3)}s: ${stepL.toFixed(3)} -> ${sl.toFixed(3)}`);
        assert.ok(sc <= stepC * 2.2 + 0.1, `camera jumped at ${t.toFixed(3)}s: ${stepC.toFixed(3)} -> ${sc.toFixed(3)}`);
      }
      stepL = sl; stepC = sc; n++;
    }
    prevL = l; prevC = c;
  }
  // 구간이 바뀌는 자리는 더 촘촘히
  for (const edge of [T.in0, T.in1, T.fly1]) {
    let a = leafOf(p, edge - 0.05).slice(), ca = camOf(p, edge - 0.05).pos.slice();
    for (let t = edge - 0.05 + 0.002; t <= edge + 0.05; t += 0.002) {
      const b = leafOf(p, t).slice(), cb = camOf(p, t).pos.slice();
      assert.ok(dist(a, b) < 0.2 && dist(ca, cb) < 0.2, `no jump around ${edge}s (${t.toFixed(3)})`);
      a = b; ca = cb;
    }
  }
});

for (const [name, aspect] of Object.entries(ASPECTS)) test(`fly1 에 카메라는 지금의 CLOSE 와 같고 잎은 앉는 자리에 있다 (${name})`, () => {
  const p = make({ aspect });
  const T = p.timeline;
  for (const t of [T.fly1, T.fly1 + 0.01, T.out0, T.end, T.end + 3]) {
    const c = camOf(p, t);
    near(c.pos, BASE.close.pos, 1e-6, `cam pos at ${t}`);
    near(c.look, BASE.close.look, 1e-6, `cam look at ${t}`);
    assert.ok(Math.abs(c.fov - 26) < 1e-6);
    near(leafOf(p, t), BASE.rest, 1e-6, `leaf at ${t}`);
    assert.equal(p.leafScaleAt(t), 1);
  }
  // 직전 한 걸음(16ms)에도 거의 같은 자리다(안착 직전 속도는 0 에 가깝다)
  assert.ok(dist(leafOf(p, T.fly1 - DT), BASE.rest) < 0.12);
  assert.ok(dist(camOf(p, T.fly1 - DT).pos, BASE.close.pos) < 0.15);
});

test('잎의 자세는 단위 벡터이고 수직이며, 앉은 뒤에는 앉은 자세에서 감쇠 흔들림만 한다', () => {
  const p = make();
  const T = p.timeline;
  const ax = { tip: [0, 0, 0], face: [0, 0, 0] };
  for (let t = 0; t <= T.end; t += 0.05) {
    p.leafAxes(t, ax);
    assert.ok(Math.abs(Math.hypot(...ax.tip) - 1) < 1e-6 && Math.abs(Math.hypot(...ax.face) - 1) < 1e-6, `unit at ${t}`);
    assert.ok(Math.abs(ax.tip[0] * ax.face[0] + ax.tip[1] * ax.face[1] + ax.tip[2] * ax.face[2]) < 1e-6, `orthogonal at ${t}`);
  }
  near(p.leafAxes(T.fly1, ax).tip, BASE.restAxes.tip, 1e-9, 'tip at fly1');
  near(p.leafAxes(T.fly1, ax).face, BASE.restAxes.face, 1e-9, 'face at fly1');
  // 앉은 뒤 0.2초에는 눈에 띄게 흔들리고, 1.45초(연출 끝)에는 거의 멎는다
  p.leafAxes(T.fly1 + 0.1, ax);
  assert.ok(dist(ax.tip, BASE.restAxes.tip) > 0.1, 'swings after landing');
  p.leafAxes(T.end, ax);
  assert.ok(dist(ax.tip, BASE.restAxes.tip) < 0.005, 'almost still at the end');
  assert.ok(Math.abs(P.landingWobble(0)) < 1e-12 && Math.abs(P.landingWobble(1.45)) < 0.001 && Math.abs(P.landingWobble(0.6)) < 0.03);
  // 몇 번 흔들리는가: 0.5초 안팎 동안 부호가 한두 번 바뀐다
  let flips = 0, prev = 0;
  for (let tl = 0.01; tl < 1.2; tl += 0.01) { const w = P.landingWobble(tl); if (prev && Math.sign(w) !== Math.sign(prev) && Math.abs(w) > 0.002) flips++; prev = w; }
  assert.ok(flips >= 1 && flips <= 3, `flips ${flips}`);
});

for (const sweep of [Math.PI, Math.PI * 0.75, Math.PI / 2]) for (const [name, aspect] of Object.entries(ASPECTS)) {
  test(`클로즈업과 비행 내내 잎이 화면 안에 있다 (sweep ${(sweep / Math.PI).toFixed(2)}π, ${name})`, () => {
    const p = make({ aspect, sweep });
    const T = p.timeline;
    const cam = { pos: [0, 0, 0], look: [0, 0, 0], fov: 0 }, lp = [0, 0, 0];
    let worst = 0;
    for (let t = T.in0 + 0.65; t <= T.fly1; t += DT) {
      p.camAt(t, cam); p.leafAt(t, lp);
      const q = P.projectPoint(cam, lp, aspect);
      assert.ok(q.z > 0, `leaf in front of the camera at ${t.toFixed(2)}`);
      worst = Math.max(worst, Math.abs(q.x), Math.abs(q.y));
      assert.ok(Math.abs(q.x) <= 1 && Math.abs(q.y) <= 1, `leaf outside the screen at ${t.toFixed(2)}s: ${q.x.toFixed(2)}, ${q.y.toFixed(2)}`);
    }
    assert.ok(worst > 0.1, 'sanity: the leaf is not simply glued to the center');
  });
}

for (const sweep of [Math.PI, Math.PI / 2]) for (const [name, aspect] of Object.entries(ASPECTS)) {
  test(`클로즈업에서 가장 클 때 잎은 화면 높이의 25~45%다 (sweep ${(sweep / Math.PI).toFixed(2)}π, ${name})`, () => {
    const p = make({ aspect, sweep });
    const T = p.timeline;
    const cam = { pos: [0, 0, 0], look: [0, 0, 0], fov: 0 }, lp = [0, 0, 0], ax = { tip: [0, 0, 0], face: [0, 0, 0] };
    let max = 0, atMax = 0;
    for (let t = T.in0 + 0.65; t <= T.in1; t += DT) {
      p.camAt(t, cam); p.leafAt(t, lp); p.leafAxes(t, ax);
      const s = p.leafScaleAt(t);
      const f = P.leafScreenFraction(cam, lp, ax, aspect, 0.6 * s, 0.3 * s);
      if (f > max) { max = f; atMax = t; }
    }
    assert.ok(max >= 0.25 && max <= 0.45, `largest ${(max * 100).toFixed(1)}% at ${atMax.toFixed(2)}s`);
  });
}

test('잎은 화면 왼쪽 아래 바깥에서 들어와 약 0.65초에 가운데에 온다', () => {
  const p = make();
  const T = p.timeline;
  const cam = { pos: [0, 0, 0], look: [0, 0, 0], fov: 0 }, lp = [0, 0, 0];
  const ndc = (t) => { p.camAt(t, cam); p.leafAt(t, lp); return P.projectPoint(cam, lp, ASPECTS['16:9']); };
  const first = ndc(0);
  assert.ok(first.x < -1.3 && first.y < 0, `starts outside the left edge, below the middle: ${first.x.toFixed(2)}, ${first.y.toFixed(2)}`);
  const mid = ndc(T.in0 + 0.65);
  assert.ok(Math.abs(mid.x) < 0.35 && Math.abs(mid.y) < 0.2, `near the middle after 0.65s: ${mid.x.toFixed(2)}, ${mid.y.toFixed(2)}`);
  // 화면 안에서 갑자기 나타나지 않는다: 모습이 보이기 시작하는 곳(가로 -1.15)은 화면 밖이다
  let seen = null;
  for (let t = 0; t < 1; t += 0.004) { const q = ndc(t); if (q.x > -1.15 && seen === null) seen = t; }
  assert.ok(seen !== null && seen > 0.2 && seen < 0.7, `enters at ${seen}`);
  // 들어오는 빠르기: 화면 가장자리를 지날 때 초당 화면 폭의 1.1~2.4배(2D 잎이 나갈 때 1.4~1.9배)
  let speed = null, prev = ndc(0.25);
  for (let t = 0.254; t < 1; t += 0.004) { const q = ndc(t); if (prev.x < -1 && q.x >= -1) speed = (q.x - prev.x) / 0.004 / 2; prev = q; }
  assert.ok(speed > 1.1 && speed < 2.4, `entry speed ${speed} W/s`);
});

test('멀리서 나무 전체를 비추는 동안에만 잎을 키우고(최대 3.5배), 클로즈업과 앉는 자리에서는 1배', () => {
  const p = make();
  const T = p.timeline;
  let max = 1;
  for (let t = 0; t <= T.fly1 + 1; t += 0.02) {
    const s = p.leafScaleAt(t);
    assert.ok(s >= 1 && s <= 3.5 + 1e-9, `scale ${s} at ${t}`);
    max = Math.max(max, s);
  }
  assert.ok(max > 2, 'enlarged while far away');
  assert.equal(p.leafScaleAt(T.in0 + 0.9), 1);
  assert.equal(p.leafScaleAt(T.fly1), 1);
});

test('카메라는 도는 동안 땅 위에 있고 나무 둘레를 돌아 CLOSE 쪽에서 끝난다', () => {
  const p = make();
  const T = p.timeline;
  let minY = Infinity, startTh = null, prevTh = null, turned = 0;
  for (let t = T.fly0; t <= T.fly1; t += 0.02) {
    const c = camOf(p, t).pos;
    minY = Math.min(minY, c[1]);
    const th = Math.atan2(c[2] - BASE.tree.z, c[0] - BASE.tree.x);
    if (prevTh !== null) { let d = th - prevTh; while (d > Math.PI) d -= 2 * Math.PI; while (d < -Math.PI) d += 2 * Math.PI; turned += d; }
    if (startTh === null) startTh = th;
    prevTh = th;
  }
  assert.ok(minY > 4, `camera stays above the ground (${minY.toFixed(2)})`);
  // 방위각은 한쪽으로만 줄어들고(CLOSE 가 앉는 자리보다 방위각이 큰 장면), 반 바퀴보다 조금 더 돈다
  assert.ok(turned < -Math.PI * 0.9 && turned > -Math.PI * 1.5, `turned ${turned.toFixed(2)} rad`);
});

test('sweep 을 줄이면 도는 각도가 그만큼 줄고 끝 자세는 그대로다', () => {
  const full = make(), half = make({ sweep: Math.PI / 2 });
  const turn = (p) => { const a = p.leafAt(p.timeline.fly0); return Math.atan2(a[2] - BASE.tree.z, a[0] - BASE.tree.x); };
  const wrap = (a) => Math.atan2(Math.sin(a), Math.cos(a));
  const th0 = Math.atan2(BASE.rest[2] - BASE.tree.z, BASE.rest[0] - BASE.tree.x);
  assert.ok(Math.abs(wrap(turn(full) - th0) - Math.PI) < 1e-6 || Math.abs(Math.abs(wrap(turn(full) - th0)) - Math.PI) < 1e-6);
  assert.ok(Math.abs(wrap(turn(half) - th0) - Math.PI / 2) < 1e-6);
  near(camOf(half, half.timeline.fly1).pos, BASE.close.pos, 1e-6, 'close');
  near(leafOf(half, half.timeline.fly1), BASE.rest, 1e-6, 'rest');
});

test('프레임마다 호출해도 넘겨 준 out 을 다시 쓴다(새 배열을 돌려주지 않는다)', () => {
  const p = make();
  const cam = { pos: [0, 0, 0], look: [0, 0, 0], fov: 0 }, lp = [0, 0, 0], ax = { tip: [0, 0, 0], face: [0, 0, 0] };
  for (const t of [0, 1, 3, 5, 6]) {
    assert.equal(p.camAt(t, cam), cam);
    assert.equal(p.leafAt(t, lp), lp);
    assert.equal(p.leafAxes(t, ax), ax);
  }
});

test('meadow-scene.js 는 새 길을 쓰고, 건너뛰기·움직임 줄이기는 앉은 자세로 곧바로 간다', () => {
  const scene = fs.readFileSync(path.join(root, '학생용_프로그램/meadow-scene.js'), 'utf8');
  assert.match(scene, /const TREE = new THREE\.Vector3\(-9, 0, -6\);/, 'TREE unchanged');
  assert.match(scene, /const WIDE = \{ pos: new THREE\.Vector3\(TREE\.x \+ 6\.5, 1\.2, TREE\.z \+ 12\.5\), look: new THREE\.Vector3\(TREE\.x \+ 12, 8\.5, TREE\.z - 8\), fov: 62 \};/, 'WIDE unchanged');
  assert.match(scene, /setCam\(WIDE, WIDE, 0\); heroRestPose\(\); heroLeaf\.visible = true;/);
  assert.equal((scene.match(/setCam\(WIDE, WIDE, 0\); heroRestPose\(\);/g) || []).length, 3, 'skip(), the reduced-motion path and debugLanding(null)');
  assert.match(scene, /setCam\(CLOSE, WIDE, easeInOut\(M\.clamp\(\(t - T\.out0\) \/ \(T\.out1 - T\.out0\), 0, 1\)\)\)/, 'the retreat from CLOSE to WIDE is unchanged');
  assert.match(scene, /debugLanding\(seconds\)/);
  assert.doesNotMatch(scene, /heroFlight/, 'the old landing function is gone');
});

test('LEAF-6: 먼 나무 줄은 그대로이고, 둘레 나무는 착륙 연출 동안에만 켠다', () => {
  const scene = fs.readFileSync(path.join(root, '학생용_프로그램/meadow-scene.js'), 'utf8');
  // farTrees 블록은 그대로
  assert.match(scene, /const farMax = 340;/);
  assert.match(scene, /const r = mulberry32\(73\), dummy/);
  assert.match(scene, /const a = \(r\(\) - 0\.5\) \* 2\.3, d = 230 \+ r\(\) \* 170;/);
  assert.match(scene, /farTrees\.count = n;\s*farTrees\.userData\.n = n;/);
  // farRing: 같은 모양·재질, 처음엔 꺼짐, 씨앗은 따로
  assert.match(scene, /new THREE\.InstancedMesh\(farTrees\.geometry, farTrees\.material, ringMax\)/);
  assert.match(scene, /const r = mulberry32\(74\), dummy/);
  assert.match(scene, /farRing\.visible = false;\s*scene\.add\(farRing\);/);
  assert.match(scene, /const setFarRing = \(on\) => \{ farRing\.visible = !!on; \};/);
  assert.match(scene, /farRing\.count = Math\.floor\(farRing\.userData\.n \* t\.leaf\);/);
  // 켜기: playLanding(reduced 이후), debugLanding(seconds)
  const play = scene.slice(scene.indexOf('playLanding({'), scene.indexOf('debugLanding(seconds)'));
  assert.match(play, /return; \}\s*holdLanding = false;\s*setFarRing\(true\);/, 'on only after the reduced-motion early return');
  const dbg = scene.slice(scene.indexOf('debugLanding(seconds) {'), scene.indexOf('    info,'));
  assert.match(dbg, /setFarRing\(true\);\s*landingFrame/);
  assert.match(dbg, /seconds == null\) \{ holdLanding = false; setFarRing\(false\);/);
  // 끄기: 연출 끝(onDone 전), skip, setView
  assert.match(scene, /anim = null; setFarRing\(false\); heroRestPose\(\); done\?\.\(\);/);
  assert.match(scene, /skip\(\) \{\s*if \(!anim\) return;\s*const a = anim; anim = null; holdLanding = false; setFarRing\(false\);/);
  assert.match(scene, /setView\(v\) \{ anim = null; holdLanding = false; setFarRing\(false\);/);
  assert.equal((scene.match(/setFarRing\(true\)/g) || []).length, 2);
  assert.equal((scene.match(/setFarRing\(false\)/g) || []).length, 4);
});
