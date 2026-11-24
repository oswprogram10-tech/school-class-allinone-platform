// 교사 로그인 성공 뒤 3D 착륙의 길(잎의 길, 카메라의 길, 시간표). three.js에 기대지 않는 순수 계산이다 (벡터는 [x, y, z] 배열).
// meadow-scene.js 가 불러 쓰고, tests/test_meadow_landing_path.js 가 node 에서 그대로 불러 시험한다.
// 계획: docs/design/teacher-login-leaf-motion-plan-2026-11-23.md 5·6
// 카드: docs/design/teacher-login-leaf-3d-card-2026-11-25.md
// 식의 출처: design-drafts/teacher-login-leaf-motion-2026-11-23.html 의 mode === 'follow'
//   (treeT, helix, camPose, introFrame, leafIntro, introPose)
//   시안의 나무는 원점의 작은 나무(잎 자리 반지름 3.9)라 길이 상수는 실제 잎 자리 반지름 / 3.9 비율로 늘이고, 도는 쪽은 실제 CLOSE 가 있는 쪽으로 맞춘다.
//
//   const T = landingTimeline();                       // { in0, in1, fly0, fly1, out0, out1, reveal, end } (초)
//   const path = makeLandingPath({ tree, rest, close, restAxes, aspect, sweep });
//   path.camAt(t, out)   // { pos, look, fov }  t ≤ fly1. fly1 이후는 close 와 같다 (그 뒤 CLOSE → WIDE 로 물러나는 것은 장면 코드가 한다)
//   path.leafAt(t, out)  // 잎자루 끝 [x, y, z]. fly1 이후는 rest
//   path.leafAxes(t, out)// { tip, face } 잎끝 방향과 앞면 방향(단위 벡터). fly1 이후는 restAxes 에서 감쇠 흔들림만
// out 을 넘기면 새 배열을 만들지 않는다(프레임마다 부르는 곳용). 길은 만들 때 한 번 표로 계산해 두고 t 에서 이어 읽는다.

const K_IN = 0.22;                // 시안 K_IN: 카메라는 잎보다 이 비율만큼 늦게 움직이기 시작한다
const GRID = 1 / 240;             // 표 간격(초)
const UP = [0, 1, 0];
const WOBBLE_RAD = 0.5;           // 앉은 뒤 잎이 가지에 붙은 채 흔들리는 각도(landingWobble 의 첫 봉우리 0.5배가 실제 최대 각도, 약 14도)
const ENTRY_FAR = 2.2;            // 잎이 화면 밖에서 들어올 때 카메라 거리 배율(처음 2.2배 멀리서 시작해 가운데에서 1배): 화면 가장자리에서 잎이 더 작게 들어온다
// 처음 잎 위치: 화면 가로 -1.25(왼쪽 밖), 세로 -0.8(아래) — 화면 절반 폭을 1로 본 값.
// 2D 잎이 나가는 빠르기(초당 화면 폭의 약 1.4~1.9배)와 비슷하게 들어온다.
const ENTRY_X = 1.25;
const ENTRY_Y = 0.8;
const FOLLOW_GAIN_INTRO = 90;     // 클로즈업 동안 카메라가 잎에 붙어 따라가는 빠르기(시안은 30, 길이를 늘였으므로 줄어드는 뒤처짐을 높여 맞춘다)
const FOLLOW_GAIN_FLY = 7;        // 비행 동안 카메라가 목표를 따라가는 빠르기(시안과 같다)
const FAR_MIN_FRAC = 0.035;       // 카메라가 멀리서 나무 전체를 비추는 동안 잎이 화면 높이에서 최소한 이만큼은 보이게 잎을 키운다(시안의 잎은 약 4%)
const FAR_MAX_SCALE = 3.5;        // 그때 잎을 키우는 최대 배율. 잎이 클로즈업과 앉는 자리에 가까워지면 1배로 돌아온다

const lerp = (a, b, t) => a + (b - a) * t;
const clamp01 = (t) => Math.max(0, Math.min(1, t));
const smooth = (t, a, b) => { const k = clamp01((t - a) / (b - a)); return k * k * (3 - 2 * k); };
const smoother = (t, a, b) => { const k = clamp01((t - a) / (b - a)); return k * k * k * (k * (k * 6 - 15) + 10); };
const wrapPi = (a) => Math.atan2(Math.sin(a), Math.cos(a));

const V = {
  add: (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]],
  sub: (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]],
  mul: (a, k) => [a[0] * k, a[1] * k, a[2] * k],
  dot: (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2],
  cross: (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]],
  len: (a) => Math.hypot(a[0], a[1], a[2]),
  norm: (a) => { const l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; },
  lerp: (a, b, t) => [lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)],
};

/** 시간표(초). 대시보드는 reveal 에 보이고 end 에 연출이 끝난다. */
export function landingTimeline({ intro = 2.2, fly = 2.6, start = 0.25 } = {}) {
  const in0 = start, in1 = in0 + intro, fly1 = in1 + fly;
  return { in0, in1, fly0: in1, fly1, out0: fly1 + 0.3, out1: fly1 + 1.2, reveal: fly1 + 0.85, end: fly1 + 1.45 };
}

/** 앉은 뒤 tl 초 동안의 감쇠 흔들림(처음 크기 1). 장면의 잎 휘청임(heroShape)에도 같은 값을 쓴다. */
export function landingWobble(tl) {
  return tl <= 0 ? 0 : Math.exp(-7 * tl) * Math.sin(14 * tl);
}

/** 카메라 cam({pos, look, fov(도)})에서 본 점 p 의 화면 좌표. x, y 는 화면 가운데 0, 가장자리 ±1, z 는 앞쪽 거리(0 이하면 뒤) */
export function projectPoint(cam, p, aspect) {
  const f = V.norm(V.sub(cam.look, cam.pos));
  const r = V.norm(V.cross(f, UP));
  const u = V.cross(r, f);
  const d = V.sub(p, cam.pos);
  const z = V.dot(d, f);
  const th = Math.tan(cam.fov * Math.PI / 360);
  return { x: V.dot(d, r) / (z * th * aspect), y: V.dot(d, u) / (z * th), z };
}

/** 잎(잎자루 pos, 잎끝 tip, 앞면 face; 길이 leafLength, 폭 leafWidth)이 화면에서 차지하는 큰 쪽 길이를 화면 높이의 비율로 */
export function leafScreenFraction(cam, pos, axes, aspect, leafLength = 0.6, leafWidth = 0.3) {
  const side = V.cross(axes.tip, axes.face);
  const mid = V.add(pos, V.mul(axes.tip, leafLength / 2));
  const pts = [pos, V.add(pos, V.mul(axes.tip, leafLength)), V.add(mid, V.mul(side, leafWidth / 2)), V.sub(mid, V.mul(side, leafWidth / 2))];
  let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
  for (const p of pts) {
    const q = projectPoint(cam, p, aspect);
    x0 = Math.min(x0, q.x); x1 = Math.max(x1, q.x); y0 = Math.min(y0, q.y); y1 = Math.max(y1, q.y);
  }
  return Math.max((y1 - y0) / 2, (x1 - x0) / 2 * aspect);
}

/**
 * 착륙의 길을 만든다.
 *  tree   { x, z, crownY }  나무 줄기 자리(땅 위 x, z)와 수관 가운데 높이
 *  rest   [x, y, z]         잎이 앉는 자리(heroRest.position). 잎 자리 반지름·방위각·높이(RP, THP, YP)는 여기서 나온다
 *  close  { pos, look, fov }  비행이 끝나는 순간의 카메라(지금의 CLOSE). camAt(fly1)은 이것과 같다
 *  restAxes { tip, face }   앉은 잎의 잎끝·앞면 방향(heroRest 의 자세)
 *  aspect 화면 가로 / 세로 (잎이 화면 밖으로 나가지 않게 카메라를 잡는 데 쓴다)
 *  sweep  나무를 도는 각도(기본 반 바퀴). 빈 곳이 보이면 줄인다
 */
export function makeLandingPath(opts) {
  const { tree, rest, close } = opts;
  const sweep = opts.sweep ?? Math.PI;
  const aspect = opts.aspect ?? 16 / 9;
  const leafLen = opts.leafLength ?? 0.6;
  const leafWid = opts.leafWidth ?? 0.3;
  const introFill = opts.introFill ?? 1 / 3;     // 클로즈업에서 잎이 화면 높이에서 차지할 비율
  const frameMargin = opts.frameMargin ?? 0.7;   // 비행 중 잎이 화면 가운데에서 이 비율(0~1)보다 바깥으로 나가지 않게 시선을 잎 쪽으로 당긴다
  const TL = landingTimeline({ intro: opts.intro, fly: opts.fly, start: opts.start });
  const intro = TL.in1 - TL.in0;
  const fly = TL.fly1 - TL.fly0;
  const restPos = [rest[0], rest[1], rest[2]];
  const restTip = V.norm(opts.restAxes.tip);
  // 앞면은 잎끝에 수직으로 맞춰 둔다
  const restFace = V.norm(V.sub(opts.restAxes.face, V.mul(restTip, V.dot(opts.restAxes.face, restTip))));
  const restAxes = { tip: restTip, face: restFace };

  // ---- 시안 좌표 → 실제 좌표 ----
  const TREE_C = [tree.x, tree.crownY ?? tree.y ?? rest[1], tree.z];
  const RP = Math.hypot(rest[0] - tree.x, rest[2] - tree.z);
  const THP = Math.atan2(rest[2] - tree.z, rest[0] - tree.x);
  const YP = rest[1];
  const kS = RP / 3.9;                           // 시안 길이 → 실제 길이 (시안의 잎 자리 반지름 3.9)
  const closeR = Math.hypot(close.pos[0] - tree.x, close.pos[2] - tree.z);
  const closeTh = Math.atan2(close.pos[2] - tree.z, close.pos[0] - tree.x);
  const closeY = close.pos[1];
  // 카메라가 잎을 뒤따르므로, 끝에서 CLOSE 가 앉는 자리의 어느 쪽에 있는지에 따라 도는 방향이 정해진다
  const dTh = wrapPi(closeTh - THP);
  const dirSign = dTh >= 0 ? 1 : -1;             // +1: 잎은 방위각이 줄어드는 쪽으로 돈다(CLOSE 는 앉는 자리보다 방위각이 크다)
  const offEnd = Math.abs(dTh);                  // 끝에서 카메라가 잎 뒤로 벌어진 각도
  const pol = (R, th, y) => [tree.x + R * Math.cos(th), y, tree.z + R * Math.sin(th)];

  // 잎이 나무를 도는 길(시안 helix)
  function helix(kk) {
    const k = clamp01(kk);
    const s = 1 - Math.pow(1 - k, 1.5);
    const th = THP + dirSign * sweep * (1 - s);
    const sway = Math.sin(k * Math.PI * 2 * 3.1) * Math.pow(1 - s, 0.8);
    const u = clamp01((k - 0.86) / 0.14);
    const R = lerp(8.5 * kS, RP, Math.pow(s, 1.1)) + 0.55 * kS * sway;
    const y = YP + 3.9 * kS * (1 - s) - 0.15 * kS * (1 - s) * Math.cos(k * Math.PI * 2 * 6.2) + 0.26 * kS * Math.sin(Math.PI * u);
    return pol(R, th, y);
  }

  // 잎이 화면 안에 있는지(가운데 0, 가장자리 ±1 의 margin 안)
  const inView = (cam, p, margin) => { const q = projectPoint(cam, p, aspect); return q.z > 0.1 && Math.abs(q.x) <= margin && Math.abs(q.y) <= margin; };

  // 비행 카메라의 목표(시안 camPose 'follow'): 앞 절반은 나무 전체를 보여 주고 뒤 절반에서 가지로 다가간다
  function flyTarget(k) {
    const kc = clamp01((k - K_IN * 0.6) / (1 - K_IN * 0.6));
    const s = 1 - Math.pow(1 - kc, 1.5);
    const z = Math.pow(smooth(kc, 0.3, 1), 1.4);
    const L = helix(k);
    const thL = THP + dirSign * sweep * (1 - s);
    const pos = pol(lerp(16 * kS, closeR, z), thL + dirSign * lerp(0.8, offEnd, z), lerp(YP - 1.1 * kS, closeY, z));
    const fov = lerp(54, close.fov, z);
    const lookFor = (w) => V.lerp(V.lerp(TREE_C, L, w), close.look, z);
    let w = lerp(0.35, 1, z);
    if (!inView({ pos, look: lookFor(w), fov }, L, frameMargin)) {
      let lo = w, hi = 1;
      for (let i = 0; i < 16; i++) {
        const mid = (lo + hi) / 2;
        if (inView({ pos, look: lookFor(mid), fov }, L, frameMargin)) hi = mid; else lo = mid;
      }
      w = hi;
    }
    return { pos, look: lookFor(w), fov };
  }

  // ---- 클로즈업(시안 introFrame, leafIntro, introPose) ----
  const p0 = helix(0);
  const d01 = V.sub(helix(0.002), p0);
  const T0 = V.mul(d01, 1 / V.len(d01));
  const speed = V.len(d01) / 0.002 / fly;                  // 비행이 시작되는 순간 잎의 빠르기(m/s). 클로즈업은 이 빠르기로 곧게 날아와 합쳐진다
  const outV = V.norm([p0[0] - tree.x, 0, p0[2] - tree.z]);
  const cDir = V.norm(V.add(V.add(V.mul(T0, -2.3), V.mul(outV, 0.9)), [0, -0.3, 0]));   // 카메라 쪽: 잎 바로 뒤·바깥쪽·조금 아래
  const wide0 = flyTarget(0);
  const wRel = V.sub(wide0.pos, p0);
  const d1 = V.len(wRel);
  const wDir = V.mul(wRel, 1 / d1);
  const wLookRel = V.sub(wide0.look, p0);
  const tan34 = Math.tan(34 * Math.PI / 360);

  // 잎이 가운데에 왔을 때 화면 높이의 introFill 이 되는 처음 거리: 실제 잎 크기(길이, 폭)와 화각 34도에서 구한다
  const introFace = V.norm(V.sub(cDir, V.mul(T0, V.dot(cDir, T0))));
  const introFrac = (d) => leafScreenFraction({ pos: V.mul(cDir, d), look: [0, 0, 0], fov: 34 }, [0, 0, 0], { tip: T0, face: introFace }, aspect, leafLen, leafWid);
  let lo = 0.1, hi = 80;
  for (let i = 0; i < 50; i++) { const mid = (lo + hi) / 2; if (introFrac(mid) > introFill) lo = mid; else hi = mid; }
  const d0 = (lo + hi) / 2;

  // u: 클로즈업 진행(0~1, 시작 전은 음수라 같은 곧은 길을 거슬러 간다)
  function leafIntro(u) {
    const bob = 0.25 * kS * Math.sin(Math.max(0, u) * Math.PI * 3) * (1 - Math.min(1, Math.max(0, u)));
    return V.add(V.sub(p0, V.mul(T0, speed * intro * (1 - u))), [0, bob, 0]);
  }
  function introTarget(u) {
    const L = leafIntro(u);
    const b = smoother(u, 0.38, 1);          // 앞 38%는 잎을 크게 비추고, 나머지 동안 천천히 물러난다
    const e = smoother(u, 0, 0.3);           // 잎이 화면 밖에서 가운데로 들어오는 동안
    const dirv = V.norm(V.lerp(cDir, wDir, b));
    const dist = d0 * lerp(ENTRY_FAR, 1, e) * Math.pow(d1 / d0, b);
    const fov = lerp(34, wide0.fov, b);
    const hh = dist * tan34;
    const rgt = V.norm(V.cross(V.mul(cDir, -1), UP));
    // 시선이 잎 오른쪽 위를 보고 있어 잎이 왼쪽 아래 밖에서 들어온다
    const enter = V.add(V.mul(rgt, ENTRY_X * hh * aspect * (1 - e)), V.mul(UP, ENTRY_Y * hh * (1 - e)));
    const pos = V.add(L, V.mul(dirv, dist));
    const lookFor = (beta) => V.add(L, V.lerp(enter, wLookRel, beta));
    let beta = b;
    // 잎이 가운데에 온 뒤 카메라가 물러나는 동안에는 시선이 나무 쪽으로 옮겨 가더라도 잎이 화면 밖으로 나가지 않게 한다
    if (e >= 1 && b > 0 && !inView({ pos, look: lookFor(b), fov }, L, frameMargin)) {
      let lo = 0, hi = b;
      for (let i = 0; i < 16; i++) {
        const mid = (lo + hi) / 2;
        if (inView({ pos, look: lookFor(mid), fov }, L, frameMargin)) lo = mid; else hi = mid;
      }
      beta = lo;
    }
    return { pos, look: lookFor(beta), fov };
  }

  // ---- 표 ----
  const N = Math.ceil(TL.fly1 / GRID) + 1;
  const ts = new Float64Array(N);
  for (let i = 0; i < N; i++) ts[i] = Math.min(i * GRID, TL.fly1);
  const leafTbl = new Float64Array(N * 3);
  const camTbl = new Float64Array(N * 7);
  const tipTbl = new Float64Array(N * 3);
  const faceTbl = new Float64Array(N * 3);
  const flyK = (t) => clamp01((t - TL.fly0) / fly);

  const leafRaw = (t) => (t < TL.in1 ? leafIntro((t - TL.in0) / intro) : helix(flyK(t)));
  const pts = [];
  for (let i = 0; i < N; i++) { const p = i === N - 1 ? restPos : leafRaw(ts[i]); pts.push(p); leafTbl.set(p, i * 3); }

  // 카메라: 목표를 감쇠로 따라간다(시안 stepPlayer). 클로즈업 동안은 목표를 1/FOLLOW_GAIN 초 앞서 읽어 잎과 일정한 거리를 지킨다.
  const camTarget = (t) => {
    if (t < TL.in1) return introTarget(Math.min(1, (t - TL.in0) / intro + 1 / FOLLOW_GAIN_INTRO / intro));
    return flyTarget(flyK(t));
  };
  let st = camTarget(0);
  st = { pos: st.pos.slice(), look: st.look.slice(), fov: st.fov };
  const camAtI = [];
  for (let i = 0; i < N; i++) {
    const t = ts[i];
    const tg = camTarget(t);
    if (i > 0) {
      const a = 1 - Math.exp(-(t - ts[i - 1]) * (t <= TL.in1 ? FOLLOW_GAIN_INTRO : FOLLOW_GAIN_FLY));
      st = { pos: V.lerp(st.pos, tg.pos, a), look: V.lerp(st.look, tg.look, a), fov: lerp(st.fov, tg.fov, a) };
    }
    // 끝으로 갈수록 목표(= CLOSE)에 꼭 맞춘다: fly1 의 카메라는 CLOSE 와 같다
    const w = t <= TL.in1 ? 0 : smooth(flyK(t), 0.82, 1);
    const c = i === N - 1 ? { pos: close.pos, look: close.look, fov: close.fov } : { pos: V.lerp(st.pos, tg.pos, w), look: V.lerp(st.look, tg.look, w), fov: lerp(st.fov, tg.fov, w) };
    camAtI.push(c);
    camTbl.set(c.pos, i * 7); camTbl.set(c.look, i * 7 + 3); camTbl[i * 7 + 6] = c.fov;
  }

  // 잎의 자세: 잎끝은 나는 방향, 앞면은 카메라 쪽, 길이 휘는 쪽으로 기운다. 앉기 직전에 앉은 자세로 이어진다.
  const tans = [];
  for (let i = 0; i < N; i++) {
    const a = pts[Math.max(0, i - 1)], b = pts[Math.min(N - 1, i + 1)];
    const d = V.sub(b, a);
    tans.push(V.len(d) > 1e-7 ? V.norm(d) : (tans[i - 1] || T0));
  }
  for (let i = 0; i < N; i++) {
    const t = ts[i];
    const w = t <= TL.in1 ? 0 : smooth(flyK(t), 0.72, 1);
    const T = tans[i];
    const dT = V.sub(tans[Math.min(N - 1, i + 1)], tans[Math.max(0, i - 1)]);
    const span = ts[Math.min(N - 1, i + 1)] - ts[Math.max(0, i - 1)] || 1;
    const yaw = V.dot(V.cross(T, V.mul(dT, 1 / span)), UP);   // 위에서 볼 때 왼쪽으로 도는 빠르기(rad/s)
    let tip = V.norm(V.lerp(T, restAxes.tip, w));
    const toCam = V.norm(V.sub(camAtI[i].pos, pts[i]));
    let face = V.norm(V.sub(toCam, V.mul(tip, V.dot(toCam, tip))));
    const bank = Math.max(-0.45, Math.min(0.45, 0.2 * yaw)) * (1 - w);
    if (bank !== 0) face = V.add(V.mul(face, Math.cos(bank)), V.mul(V.cross(tip, face), Math.sin(bank)));
    face = V.lerp(face, restAxes.face, w);
    face = V.norm(V.sub(face, V.mul(tip, V.dot(face, tip))));
    if (i === N - 1) { tip = restAxes.tip; face = restAxes.face; }
    tipTbl.set(tip, i * 3); faceTbl.set(face, i * 3);
  }

  // 잎 크기 배율: 실제 잎(0.6m)은 나무 전체가 보이는 거리에서 화면 높이의 1%쯤이라 점으로 보인다 → 멀리 있는 동안만 키운다
  const scaleTbl = new Float64Array(N).fill(1);
  for (let i = 0; i < N - 1; i++) {
    const fr = leafScreenFraction(camAtI[i], pts[i], { tip: [tipTbl[i * 3], tipTbl[i * 3 + 1], tipTbl[i * 3 + 2]], face: [faceTbl[i * 3], faceTbl[i * 3 + 1], faceTbl[i * 3 + 2]] }, aspect, leafLen, leafWid);
    if (fr > 1e-6 && fr < FAR_MIN_FRAC) scaleTbl[i] = Math.min(FAR_MAX_SCALE, FAR_MIN_FRAC / fr);
  }

  // ---- 읽기 ----
  let idx = 0, frac = 0;
  function locate(t) {
    if (t <= 0) { idx = 0; frac = 0; return; }
    let i = Math.min(N - 2, Math.floor(t / GRID));
    while (i > 0 && ts[i] > t) i--;
    while (i < N - 2 && ts[i + 1] < t) i++;
    idx = i;
    frac = clamp01((t - ts[i]) / (ts[i + 1] - ts[i] || 1));
  }

  function leafAt(t, out = [0, 0, 0]) {
    if (t >= TL.fly1) { out[0] = restPos[0]; out[1] = restPos[1]; out[2] = restPos[2]; return out; }
    locate(t);
    for (let a = 0; a < 3; a++) out[a] = lerp(leafTbl[idx * 3 + a], leafTbl[(idx + 1) * 3 + a], frac);
    return out;
  }

  /** 잎 크기 배율(1 이상). 클로즈업·앉는 자리·그 뒤는 1 */
  function leafScaleAt(t) {
    if (t >= TL.fly1) return 1;
    locate(t);
    return lerp(scaleTbl[idx], scaleTbl[idx + 1], frac);
  }

  function camAt(t, out) {
    if (!out) out = { pos: [0, 0, 0], look: [0, 0, 0], fov: 0 };
    if (t >= TL.fly1) {
      for (let a = 0; a < 3; a++) { out.pos[a] = close.pos[a]; out.look[a] = close.look[a]; }
      out.fov = close.fov;
      return out;
    }
    locate(t);
    for (let a = 0; a < 3; a++) {
      out.pos[a] = lerp(camTbl[idx * 7 + a], camTbl[(idx + 1) * 7 + a], frac);
      out.look[a] = lerp(camTbl[idx * 7 + 3 + a], camTbl[(idx + 1) * 7 + 3 + a], frac);
    }
    out.fov = lerp(camTbl[idx * 7 + 6], camTbl[(idx + 1) * 7 + 6], frac);
    return out;
  }

  function leafAxes(t, out) {
    if (!out) out = { tip: [0, 0, 0], face: [0, 0, 0] };
    if (t >= TL.fly1) {
      // 앉은 잎은 잎자루를 가지에 둔 채 앞면 쪽으로 흔들리다 멎는다(잎자루 끝 둘레의 회전)
      const psi = WOBBLE_RAD * landingWobble(t - TL.fly1), c = Math.cos(psi), s = Math.sin(psi);
      for (let a = 0; a < 3; a++) {
        out.tip[a] = restAxes.tip[a] * c + restAxes.face[a] * s;
        out.face[a] = restAxes.face[a] * c - restAxes.tip[a] * s;
      }
      return out;
    }
    locate(t);
    let l1 = 0, l2 = 0;
    for (let a = 0; a < 3; a++) {
      out.tip[a] = lerp(tipTbl[idx * 3 + a], tipTbl[(idx + 1) * 3 + a], frac);
      out.face[a] = lerp(faceTbl[idx * 3 + a], faceTbl[(idx + 1) * 3 + a], frac);
      l1 += out.tip[a] * out.tip[a];
    }
    l1 = Math.sqrt(l1) || 1;
    for (let a = 0; a < 3; a++) out.tip[a] /= l1;
    const d = out.face[0] * out.tip[0] + out.face[1] * out.tip[1] + out.face[2] * out.tip[2];
    for (let a = 0; a < 3; a++) { out.face[a] -= out.tip[a] * d; l2 += out.face[a] * out.face[a]; }
    l2 = Math.sqrt(l2) || 1;
    for (let a = 0; a < 3; a++) out.face[a] /= l2;
    return out;
  }

  return {
    timeline: TL, camAt, leafAt, leafAxes, leafScaleAt, aspect, sweep,
    // 확인용 값
    info: { RP, THP, YP, scale: kS, dirSign, offEnd, closeR, closeTh, closeY, introDistance: d0, introSpeed: speed, wideDistance: d1, treeCenter: TREE_C, helix0: p0, helixRadiusStart: 8.5 * kS },
  };
}
