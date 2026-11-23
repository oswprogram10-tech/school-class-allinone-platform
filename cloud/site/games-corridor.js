/* 게임 관제실 첫 화면 '복도' — 늘 어두운 흰 격자 복도 장면 (GMHALL).
   레퍼런스: Oversight Supply 'Corridor'(유료)의 느낌만 참고했다. 코드·그림·글을 가져오지 않았고, 복도·그림 걸이·문·빛은 모두 새로 만들었다.
   three.js r170 (MIT) — 학생용_프로그램/vendor/three/ (LICENSE 있음). 새 라이브러리는 없다.
   외부 사진·텍스처 없음: 게임 그림은 바깥(games-hall.js)이 넘겨 주고, 문 빛 번짐·문 글자는 여기서 캔버스로 그린다.
   색은 여기서 정하지 않는다: cloud-games.css 의 사용자 속성을 바깥이 읽어 opts.colors 로 넘긴다(복도 검정·미색 문·종류 색 3개).
   읽기·키보드는 HTML 층(games-hall.js)이 맡는다. 이 모듈의 캔버스는 보이기만 한다(aria-hidden).

   바깥에서 쓰는 것
   - 순수 계산(Node 에서 시험): pathAt, cameraAt, placeOrder, surfaceOf, artPose, breathe, revealState, isLowEnd, shouldDegrade …
     모두 진행값 p·시간 t 에서 바로 정해진다(되감으면 같은 값). 난수 상태가 없다.
   - mountCorridor(host, games, opts) → { setProgress, setRooms, focusGame, detach, reattach, pause, resume, replayIntro, skipIntro,
       projectGame, projectDoor, beginDoor, setDoor, endDoor, current, stats, destroy }
   - GMDOOR(복도 ↔ 콜라주 넘어가기): beginDoor({progress}) → setDoor(상태) → endDoor(). 상태는 games-door.js 의 doorState 가 준다. setDoor 는 바로 한 장을 그린다.
   three 는 mountCorridor 안에서 동적으로 불러온다(그래서 이 파일은 Node 에서도 가져올 수 있다). */

export const THREE_URL = '/학생용_프로그램/vendor/three/three.module.min.js';
export const SPACING = 2.4;          // 게임 사이 길이(m)
export const HALF_W = 1.35;          // 복도 반폭(m)
export const HEIGHT = 2.6;           // 복도 높이(m)
export const EYE = 1.45;             // 눈높이(m)
export const BEND = 0.01;            // 2차 곡선의 휨(1/m): x = BEND·s²/2
export const ART_W = 1.28;           // 게임 그림 가로(m), 4:3
export const ART_H = 0.96;
export const ART_AHEAD = 3.0;        // 진행값이 k 일 때 k 번째 그림이 눈앞 이만큼(m) 앞에 걸린다
export const DOOR_AHEAD = 7.2;       // 마지막 게임 자리(p=n)에서 문까지(m)
export const BREATH_S = 2.4;         // 열린 방 둘레 격자 숨 쉬는 주기(초)
export const INTRO_MS = 600;         // 입구 등장
export const DETACH_MS = 500;        // 벽에서 떼어 내기
export const SLOW_FRAME_MS = 24;     // 처음 120프레임 평균이 이 값을 넘으면 장면을 끈다
export const MEASURE_FRAMES = 120;
export const WARMUP_FRAMES = 30;
export const FOG = 0.075;            // 어둠 속으로 사라지는 정도(FogExp2 밀도)
export const DIVE_AHEAD = 0.8;       // GMDOOR: 문 앞에서 카메라가 멈추는 거리(m). 문 쪽으로 DOOR_AHEAD - 이 값 만큼 빨려 들어간다
export const DIVE_FOV = 16;          // GMDOOR: 들어가는 동안 넓어지는 화각(도)

export const clamp = (x, a, b) => (x < a ? a : x > b ? b : x);
const lerp = (a, b, t) => a + (b - a) * t;
const smooth = t => t * t * (3 - 2 * t);

/* ------------------------------------------------------------------ 길과 놓기 */
/* 복도 중심선: 진행값 p(게임 사이 1)에서 길 위 자리. 앞은 -z, 오른쪽으로 완만하게 휜다(2차 곡선).
   yaw 는 접선 방향. 앞쪽 벡터 f=(sin yaw, 0, -cos yaw), 오른쪽 벡터 r=(cos yaw, 0, sin yaw). */
export function pathAt(p) {
  const s = (Number.isFinite(p) ? p : 0) * SPACING;
  return { s, x: 0.5 * BEND * s * s, z: -s, yaw: Math.atan(BEND * s) };
}
export const frameAt = p => {
  const c = pathAt(p), sy = Math.sin(c.yaw), cy = Math.cos(c.yaw);
  return { c, f: [sy, 0, -cy], r: [cy, 0, sy] };
};

/* 놓는 차례: 열린 방 게임이 입구 쪽 앞자리, 그 안에서·나머지는 지금 목록 순서(안정 정렬). 넘겨 준 목록의 번호를 돌려준다. */
export function placeOrder(games) {
  const list = Array.isArray(games) ? games : [];
  const open = [], rest = [];
  list.forEach((game, index) => { (game && game.running ? open : rest).push(index); });
  return open.concat(rest);
}

/* k 번째로 놓인 그림이 걸리는 면: 좌우 번갈아, 가끔(5번째마다) 천장, 가끔(7번째마다) 바닥. 처음 네 장은 늘 벽이다. */
export function surfaceOf(k) {
  if (k >= 4 && k % 5 === 4) return 'ceiling';
  if (k >= 6 && k % 7 === 6) return 'floor';
  return k % 2 === 0 ? 'left' : 'right';
}
const FOCUS = { left: { lat: -1, pitch: 0 }, right: { lat: 1, pitch: 0 }, ceiling: { lat: 0, pitch: 1 }, floor: { lat: 0, pitch: -1 } };
const focusOf = (k, count) => (k >= 0 && k < count ? FOCUS[surfaceOf(k)] : { lat: 0, pitch: 0 });

/* k 번째 그림의 자리·방향. axes: 그림 가로축 x, 세로축 y, 바깥(보는 사람 쪽) 법선 z (모두 월드 벡터). 휴대폰은 그림을 크게. */
export function artPose(k, opts = {}) {
  const phone = !!opts.phone;
  const surface = surfaceOf(k);
  const scale = phone ? 1.18 : 1;
  const w = ART_W * scale, h = ART_H * scale;
  const { c, f, r } = frameAt(k + ART_AHEAD / SPACING);
  const up = [0, 1, 0], neg = v => v.map(a => -a);
  const off = 0.014;
  let pos, axes;
  if (surface === 'left') {
    pos = [c.x - r[0] * (HALF_W - off), 1.42, c.z - r[2] * (HALF_W - off)];
    axes = { x: f, y: up, z: r };
  } else if (surface === 'right') {
    pos = [c.x + r[0] * (HALF_W - off), 1.42, c.z + r[2] * (HALF_W - off)];
    axes = { x: neg(f), y: up, z: neg(r) };
  } else if (surface === 'ceiling') {
    pos = [c.x, HEIGHT - off, c.z];
    axes = { x: r, y: neg(f), z: neg(up) };
  } else {
    pos = [c.x, off, c.z];
    axes = { x: r, y: f, z: up };
  }
  return { k, surface, position: pos, axes, w, h };
}

/* 카메라: 복도 한가운데(그림 반대쪽으로 살짝 비켜) 눈높이에서 앞을 보며 걷는다. p=k 에서 k 번째 그림이 화면 가운데 약간 바깥쪽에 온다.
   걷기 흔들림은 p 에서 바로 정한다(시간 없음). count: 게임 수(그 뒤는 문 쪽을 곧게 본다). phone: 그림 쪽으로 더 돌려 세로 화면에 담는다. */
export function cameraAt(p, opts = {}) {
  const phone = !!opts.phone;
  const count = Number.isFinite(opts.count) ? opts.count : 0;
  const q = Number.isFinite(p) ? Math.max(p, 0) : 0;
  const i0 = Math.floor(q), e = smooth(q - i0);
  const a = focusOf(i0, count), b = focusOf(i0 + 1, count);
  const lat = lerp(a.lat, b.lat, e), pitch = lerp(a.pitch, b.pitch, e);
  const { c, r } = frameAt(q);
  const bob = 0.012 * Math.sin(q * 17 + 1);
  const shift = -lat * (phone ? 0.22 : 0.45) + 0.012 * Math.sin(q * 21);
  const position = [c.x + r[0] * shift, EYE + bob, c.z + r[2] * shift];
  const ahead = frameAt(q + (phone ? 2.7 : 3.4) / SPACING);
  const aim = lat * HALF_W * (phone ? 0.95 : 0.7);
  const target = [ahead.c.x + ahead.r[0] * aim, EYE + pitch * (phone ? 1.0 : 0.85), ahead.c.z + ahead.r[2] * aim];
  return { position, target, fov: phone ? 62 : 54 };
}

/* 복도 끝 문의 자리(p=count 자리에서 DOOR_AHEAD 앞). */
export const EMPTY_DOOR_AHEAD = 15;     // 게임이 0개인 빈 복도: 문이 멀리 작게 빛난다
export function doorPose(count) {
  const n = Math.max(Number.isFinite(count) ? count : 0, 0);
  const { c, f } = frameAt(n + (n === 0 ? EMPTY_DOOR_AHEAD : DOOR_AHEAD) / SPACING);
  return { position: [c.x, 0, c.z], yaw: c.yaw, forward: f };
}

/* 열린 방 둘레 격자가 숨 쉬듯 밝아졌다 어두워지는 값(0.5~1). 2.4초 주기, 같은 t 는 같은 값. 움직임 줄이기면 깜박이지 않고 늘 밝다. */
export function breathe(t, reduced = false) {
  if (reduced) return 1;
  const x = Number.isFinite(t) ? t : 0;
  return 0.5 + 0.5 * (0.5 - 0.5 * Math.cos((2 * Math.PI * x) / BREATH_S));
}

/* 입구 등장 0.6초: t(0~1)에서 격자가 켜진 거리(m)·카메라가 앞으로 미끄러진 거리·그림과 문이 보이는 정도.
   어둠 속에서 눈앞부터 먼 쪽으로 켜진다. */
export const LIT_FAR = 60;
export function revealState(t) {
  const k = clamp(Number.isFinite(t) ? t : 1, 0, 1);
  const e = 1 - (1 - k) * (1 - k) * (1 - k);
  return {
    lit: k >= 1 ? 1e4 : e * LIT_FAR, dolly: (1 - e) * 0.8,
    art: smooth(clamp((k - 0.12) / 0.7, 0, 1)), door: smooth(clamp((k - 0.35) / 0.65, 0, 1)), done: k >= 1,
  };
}

/* 장면을 쓸 만한 기기인가(마켓·들판과 같은 기준): 메모리 ≤2GB 또는 코어 ≤2 면 쓰지 않는다. */
export function isLowEnd(env = {}) {
  const mem = Number.isFinite(env.memory) ? env.memory : 8;
  const cores = Number.isFinite(env.cores) ? env.cores : 8;
  return mem <= 2 || cores <= 2;
}

/* 처음 120프레임 평균(ms)이 24ms 를 넘으면 장면을 끈다. 앞의 30프레임은 준비 시간이라 뺀다. */
export function shouldDegrade(frameMs) {
  const rest = frameMs.slice(WARMUP_FRAMES, WARMUP_FRAMES + MEASURE_FRAMES);
  if (rest.length < MEASURE_FRAMES) return false;
  return rest.reduce((a, b) => a + b, 0) / rest.length > SLOW_FRAME_MS;
}

/* 지금 그릴 만한 그림인가: 아주 멀리 있거나 이미 한참 지나간 것은 그리지 않는다(눈앞 p 기준). */
export function artVisible(p, k) {
  return k - p < 7.5 && k - p > -2.2;
}

/* 종류별 무늬(그림 둘레 격자 칸 크기 등)는 바깥 그림이 정한다. 문 글자. */
export function doorText(total) {
  const n = Number.isFinite(total) ? Math.max(Math.floor(total), 0) : 0;
  return '전체 게임 ' + n;
}

/* ------------------------------------------------------------------ 셰이더 조각 */
/* 벽에서 떼어 낼 때: 한 모서리부터 종이가 말려 올라와 뒤로 접히고(uPeel 0→1→0 의 혹), 통째로 카메라 쪽으로 온다. */
const DEFORM_GLSL = /* glsl */`
uniform float uPeel;
uniform vec2 uHalf;
uniform vec2 uCorner;
vec3 gcDeform(vec3 p0) {
  vec3 p = p0;
  if (uPeel > 0.001) {
    vec2 dir = normalize(uCorner);
    float D = length(uHalf);
    float d = dot(p0.xy, dir) / D;                         // 1: 떼어 내기 시작하는 모서리
    float front = mix(1.25, -0.15, uPeel);                  // 말림 선이 모서리에서 안쪽으로 쓸려 간다
    float s = max(d - front, 0.0) * D;                      // 말림 선 너머 종이 길이
    float R = 0.11;
    float th = min(s / R, 3.14159);
    float rest = max(s - R * 3.14159, 0.0);
    vec2 perp = vec2(-dir.y, dir.x);
    float across = dot(p0.xy, perp);
    float along = front * D + R * sin(th) - rest;
    if (s > 0.0) { p.xy = dir * along + perp * across; p.z = R * (1.0 - cos(th)); }
  }
  return p;
}
`;

const LINE_VERT = /* glsl */`
varying float vDist;
void main() {
  vec4 mv = modelViewMatrix * vec4(position, 1.0);
  vDist = -mv.z;
  gl_Position = projectionMatrix * mv;
}`;
const LINE_FRAG = /* glsl */`
uniform vec3 uColor;
uniform float uAlpha;
uniform float uLit;
uniform float uFog;
varying float vDist;
void main() {
  float fog = exp(-uFog * uFog * vDist * vDist);
  float lit = clamp((uLit - vDist) / 4.0, 0.0, 1.0);
  gl_FragColor = vec4(uColor, uAlpha * fog * lit);
  #include <colorspace_fragment>
}`;

/* 문 빛 번짐 / 문 글자 / 둘레 격자 그림은 코드로 그린다. */
function drawGlow(canvas) {
  const S = 256;
  canvas.width = canvas.height = S;
  const g = canvas.getContext('2d');
  const grad = g.createRadialGradient(S / 2, S / 2, 4, S / 2, S / 2, S / 2);
  grad.addColorStop(0, 'rgba(255,255,255,1)');
  grad.addColorStop(0.28, 'rgba(255,255,255,.55)');
  grad.addColorStop(1, 'rgba(255,255,255,0)');
  g.fillStyle = grad; g.fillRect(0, 0, S, S);
  return canvas;
}
function drawDoorLabel(canvas, text, font) {
  canvas.width = 1024; canvas.height = 192;
  const g = canvas.getContext('2d');
  g.clearRect(0, 0, 1024, 192);
  g.fillStyle = 'white'; g.textAlign = 'center'; g.textBaseline = 'middle';
  g.font = '800 104px ' + (font || 'sans-serif');
  g.fillText(text, 512, 100, 980);
  return canvas;
}

/* ------------------------------------------------------------------ 장면 */
export async function mountCorridor(host, games, opts = {}) {
  const list = Array.isArray(games) ? games : [];
  const n = list.length;
  const phone = !!opts.phone;
  const colors = opts.colors || {};
  const kindColor = mode => colors[mode] || colors.together || 'white';

  const THREE = await import(THREE_URL);
  if (opts.signal && opts.signal.aborted) return null;

  const canvas = document.createElement('canvas');
  canvas.className = 'gm-corridor-canvas';
  canvas.setAttribute('aria-hidden', 'true');
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: !phone, powerPreference: 'high-performance' });
  } catch (error) {
    throw new Error('webgl-unavailable');
  }
  if (!renderer || !renderer.getContext || !renderer.getContext()) throw new Error('webgl-unavailable');
  host.append(canvas);

  const disposables = [];
  const track = obj => { disposables.push(obj); return obj; };
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, phone ? 1.5 : 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;

  const black = new THREE.Color(colors.black || 'black');
  renderer.setClearColor(black, 1);
  const scene = new THREE.Scene();
  scene.background = black;
  scene.fog = new THREE.FogExp2(black, FOG);
  const camera = new THREE.PerspectiveCamera(54, 1, 0.05, 90);

  // 격자·그림이 함께 쓰는 값: 켜진 거리(입구 등장)
  const shared = { uLit: { value: 0 } };

  /* ---- 복도 격자(와이어프레임): 바닥·벽 둘·천장 네 면을 선으로 */
  const total = n + (n === 0 ? EMPTY_DOOR_AHEAD : DOOR_AHEAD) / SPACING + 1.8;          // 문 너머 조금까지
  const STEP = 0.6;                                      // 가로 고리 간격(m)
  const rings = Math.ceil((total * SPACING) / STEP);
  const xs = [-HALF_W, -HALF_W * 2 / 3, -HALF_W / 3, 0, HALF_W / 3, HALF_W * 2 / 3, HALF_W];
  const ys = [HEIGHT * 0.2, HEIGHT * 0.4, HEIGHT * 0.6, HEIGHT * 0.8];
  const gridPos = [];
  const seg = (a, b) => { gridPos.push(a[0], a[1], a[2], b[0], b[1], b[2]); };
  const at = (j, lateral, h) => {                        // j 번째 고리(길이 j·STEP) 자리의 (옆, 높이) 점
    const c = pathAt(Math.min(j * STEP, total * SPACING) / SPACING), cy = Math.cos(c.yaw), sy = Math.sin(c.yaw);
    return [c.x + cy * lateral, h, c.z + sy * lateral];
  };
  for (let j = 0; j <= rings; j += 1) {
    const a = at(j, -HALF_W, 0), b = at(j, HALF_W, 0), c = at(j, HALF_W, HEIGHT), d = at(j, -HALF_W, HEIGHT);
    seg(a, b); seg(b, c); seg(c, d); seg(d, a);
    if (j === rings) break;
    for (const x of xs) { seg(at(j, x, 0), at(j + 1, x, 0)); seg(at(j, x, HEIGHT), at(j + 1, x, HEIGHT)); }
    for (const y of ys) { seg(at(j, -HALF_W, y), at(j + 1, -HALF_W, y)); seg(at(j, HALF_W, y), at(j + 1, HALF_W, y)); }
  }
  const lineGeo = track(new THREE.BufferGeometry());
  lineGeo.setAttribute('position', new THREE.Float32BufferAttribute(gridPos, 3));
  const lineMaterial = (color, alpha) => {
    const m = track(new THREE.ShaderMaterial({
      vertexShader: LINE_VERT, fragmentShader: LINE_FRAG, transparent: true, depthWrite: false,
      uniforms: { uColor: { value: new THREE.Color(color) }, uAlpha: { value: alpha }, uLit: shared.uLit, uFog: { value: FOG } },
    }));
    return m;
  };
  const GRID_ALPHA = 0.55;
  const gridMat = lineMaterial('white', GRID_ALPHA);    // 흰 선 rgba(255,255,255,.55)
  const whiteColor = new THREE.Color('white'), lineColor = new THREE.Color(opts.lineColor || 'white');
  let doorTouched = false;
  const grid = new THREE.LineSegments(lineGeo, gridMat);
  grid.frustumCulled = false;
  scene.add(grid);

  /* ---- 게임 그림 */
  const blank = track(new THREE.DataTexture(new Uint8Array([20, 20, 20, 255]), 1, 1));
  blank.colorSpace = THREE.SRGBColorSpace; blank.needsUpdate = true;
  const basis = new THREE.Matrix4(), tmpV = new THREE.Vector3();
  const arts = list.map((game, k) => {
    const pose = artPose(k, { phone });
    const geo = track(new THREE.PlaneGeometry(pose.w, pose.h, 16, 12));
    const uniforms = {
      uPeel: { value: 0 }, uHalf: { value: new THREE.Vector2(pose.w / 2, pose.h / 2) },
      uCorner: { value: new THREE.Vector2(pose.surface === 'right' ? -1 : 1, -1) },
    };
    const material = track(new THREE.MeshBasicMaterial({ map: blank, transparent: true, side: THREE.DoubleSide }));
    material.onBeforeCompile = shader => {
      Object.assign(shader.uniforms, uniforms, { uLit: shared.uLit });
      shader.vertexShader = shader.vertexShader
        .replace('#include <common>', '#include <common>\n' + DEFORM_GLSL)
        .replace('#include <begin_vertex>', 'vec3 transformed = gcDeform(position);');
      shader.fragmentShader = shader.fragmentShader
        .replace('#include <common>', '#include <common>\nuniform float uLit;')
        .replace('#include <fog_fragment>', '#include <fog_fragment>\n  gl_FragColor.a *= clamp((uLit - vFogDepth) / 4.0, 0.0, 1.0);');
    };
    material.customProgramCacheKey = () => 'gc-art';
    const mesh = new THREE.Mesh(geo, material);
    mesh.frustumCulled = false;
    mesh.userData.index = k;
    basis.makeBasis(new THREE.Vector3(...pose.axes.x), new THREE.Vector3(...pose.axes.y), new THREE.Vector3(...pose.axes.z));
    const baseQ = new THREE.Quaternion().setFromRotationMatrix(basis);
    mesh.position.set(...pose.position);
    mesh.quaternion.copy(baseQ);
    scene.add(mesh);

    // 그림 둘레: 그 게임 종류 색으로 물든 격자 칸 + 얇은 틀. 열린 방이면 숨 쉬듯 밝아진다.
    const cell = 0.16, pad = 0.4;
    const gw = pose.w + pad * 2, gh = pose.h + pad * 2;
    const cols = Math.round(gw / cell), rows = Math.round(gh / cell);
    const cw = gw / cols, ch = gh / rows;
    const gp = [];
    for (let i = 0; i <= cols; i += 1) { const x = -gw / 2 + i * cw; gp.push(x, -gh / 2, 0, x, gh / 2, 0); }
    for (let j = 0; j <= rows; j += 1) { const y = -gh / 2 + j * ch; gp.push(-gw / 2, y, 0, gw / 2, y, 0); }
    const halo = track(new THREE.BufferGeometry());
    halo.setAttribute('position', new THREE.Float32BufferAttribute(gp, 3));
    const haloMat = lineMaterial(kindColor(game.mode), 0.38);
    const haloLines = new THREE.LineSegments(halo, haloMat);
    haloLines.frustumCulled = false;
    haloLines.position.set(...pose.position);
    haloLines.quaternion.copy(baseQ);
    haloLines.translateZ(-0.006);
    scene.add(haloLines);
    const fw = pose.w + 0.05, fh = pose.h + 0.05;
    const frame = track(new THREE.BufferGeometry());
    frame.setAttribute('position', new THREE.Float32BufferAttribute([-fw / 2, -fh / 2, 0, fw / 2, -fh / 2, 0, fw / 2, -fh / 2, 0, fw / 2, fh / 2, 0, fw / 2, fh / 2, 0, -fw / 2, fh / 2, 0, -fw / 2, fh / 2, 0, -fw / 2, -fh / 2, 0], 3));
    const frameMat = lineMaterial(kindColor(game.mode), 0.95);
    const frameLines = new THREE.LineSegments(frame, frameMat);
    frameLines.frustumCulled = false;
    frameLines.position.set(...pose.position);
    frameLines.quaternion.copy(baseQ);
    frameLines.translateZ(-0.004);
    scene.add(frameLines);
    return { k, pose, mesh, uniforms, material, haloMat, frameMat, haloLines, frameLines, baseQ, basePos: mesh.position.clone(), tex: null, open: !!game.running };
  });

  /* ---- 문: 미색 평면 + 빛 번짐 + 위의 글자. 안개를 받지 않아 멀리서도 보인다. */
  const door = doorPose(n);
  const doorGroup = new THREE.Group();
  doorGroup.position.set(door.position[0], 0, door.position[2]);
  doorGroup.rotation.y = -door.yaw;
  const doorColor = new THREE.Color(colors.door || 'white');
  const doorMat = track(new THREE.MeshBasicMaterial({ color: doorColor, fog: false, transparent: true }));
  const doorMesh = new THREE.Mesh(track(new THREE.PlaneGeometry(1.5, 2.2)), doorMat);
  doorMesh.position.y = 1.1;
  const glowTex = track(new THREE.CanvasTexture(drawGlow(document.createElement('canvas'))));
  const glowMat = track(new THREE.MeshBasicMaterial({ map: glowTex, color: doorColor, fog: false, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, opacity: 0.9 }));
  const glowMesh = new THREE.Mesh(track(new THREE.PlaneGeometry(6.5, 6.5)), glowMat);
  glowMesh.position.set(0, 1.1, -0.04);
  const labelCanvas = document.createElement('canvas');
  const labelTex = track(new THREE.CanvasTexture(drawDoorLabel(labelCanvas, doorText(opts.total != null ? opts.total : 0), getComputedStyle(document.body).fontFamily)));
  labelTex.colorSpace = THREE.SRGBColorSpace;
  const labelMat = track(new THREE.MeshBasicMaterial({ map: labelTex, fog: false, transparent: true, depthWrite: false }));
  const labelMesh = new THREE.Mesh(track(new THREE.PlaneGeometry(2.6, 0.49)), labelMat);
  labelMesh.position.set(0, 2.75, 0.01);
  const frameGeo = track(new THREE.BufferGeometry());
  const dw = 0.84, dh = 2.26;
  frameGeo.setAttribute('position', new THREE.Float32BufferAttribute([-dw, 0, 0.01, -dw, dh, 0.01, -dw, dh, 0.01, dw, dh, 0.01, dw, dh, 0.01, dw, 0, 0.01], 3));
  doorGroup.add(glowMesh, doorMesh, labelMesh, new THREE.LineSegments(frameGeo, track(new THREE.LineBasicMaterial({ color: 'white', fog: false, transparent: true, opacity: 0.8 }))));
  scene.add(doorGroup);
  const doorMats = [doorMat, glowMat, labelMat];

  /* ---- 그림 불러오기 */
  let destroyed = false;
  function setArt(k, source) {
    const art = arts[k];
    if (!art || !source || destroyed) return;
    if (art.tex) art.tex.dispose();
    const tex = new THREE.Texture(source);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.anisotropy = Math.min(4, renderer.capabilities.getMaxAnisotropy());
    tex.needsUpdate = true;
    art.tex = tex;
    art.material.map = tex;
    art.material.needsUpdate = true;
    schedule();
  }
  if (typeof opts.loadArt === 'function') {
    arts.forEach((art, k) => {
      Promise.resolve(opts.loadArt(list[k], 1024)).then(source => { if (!destroyed && source) setArt(k, source); }, () => {});
    });
  }

  /* ---- 진행값·그리기 */
  let target = 0, cur = 0;
  let held = null;                 // {k, t, dir, resolve}
  let doorFx = null;               // GMDOOR: 넘어가는 동안 {st}. null 이면 평소 복도
  let paused = false, hiddenTab = document.hidden, onScreen = true, rafId = 0, last = 0, lastRenderAt = 0;
  let framesDrawn = 0, measureFrames = [], measuring = opts.measure !== false && !window.__GM_CORRIDOR_FORCE__;
  let lastWidth = 0, lastHeight = 0, fovNow = 0;
  let introAt = opts.intro === false || opts.reducedMotion ? -1 : performance.now();
  let introSkip = introAt < 0;
  let clock = 0;                   // 숨 쉬는 시간(초)
  const stats = { frames: 0, avgMs: 0, lastRenderAt: 0, idle: true };

  function size() {
    const w = Math.max(host.clientWidth, 1), h = Math.max(host.clientHeight, 1);
    if (w === lastWidth && h === lastHeight) return;
    lastWidth = w; lastHeight = h;
    renderer.setSize(w, h, false);
    canvas.style.width = '100%'; canvas.style.height = '100%';
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }

  const _q = new THREE.Quaternion(), _m = new THREE.Matrix4();
  /* 떼어 낸 그림이 서는 자리: 카메라 앞, 설명 판이 오른쪽이면 화면 왼쪽 가운데(휴대폰은 위쪽). */
  function heldPose(art) {
    const f = new THREE.Vector3(0, 0, -1).applyQuaternion(camera.quaternion);
    const r = new THREE.Vector3(1, 0, 0).applyQuaternion(camera.quaternion);
    const u = new THREE.Vector3(0, 1, 0).applyQuaternion(camera.quaternion);
    const dist = 1.55;
    const halfH = dist * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
    const halfW = halfH * camera.aspect;
    const pos = camera.position.clone().addScaledVector(f, dist).addScaledVector(r, -halfW * (phone ? 0 : 0.36)).addScaledVector(u, phone ? halfH * 0.47 : halfH * 0.02);
    const sc = phone ? Math.min((halfW * 1.7) / art.pose.w, (halfH * 0.4) / art.pose.h, 1.0) : Math.min((halfH * 1.05) / art.pose.h, (halfW * 0.78) / art.pose.w, 1.2);
    const q = new THREE.Quaternion().setFromRotationMatrix(_m.makeBasis(r, u, f.clone().negate()));
    if (!phone) q.premultiply(new THREE.Quaternion().setFromAxisAngle(u, 0.16));
    return { pos, q, scale: sc };
  }

  function update(dt, now) {
    let moving = false;
    const diff = target - cur;
    if (Math.abs(diff) > 5e-4) { cur += diff * (1 - Math.exp(-dt * 9)); moving = true; } else cur = target;
    clock += dt;
    let rv = revealState(1);
    if (introAt >= 0 && !introSkip) {
      rv = revealState((now - introAt) / INTRO_MS);
      if (rv.done) introSkip = true; else moving = true;
    }
    shared.uLit.value = rv.lit;
    if (held) {
      held.t = clamp(held.t + held.dir * dt * 1000 / DETACH_MS, 0, 1);
      const done = held.dir > 0 ? held.t >= 1 : held.t <= 0;
      if (done) {
        const resolve = held.resolve; held.resolve = null;
        if (held.dir < 0) {
          const art = arts[held.k];
          if (art) { art.uniforms.uPeel.value = 0; art.mesh.scale.set(1, 1, 1); }
          held = null;
        }
        if (resolve) resolve();
      } else moving = true;
    }
    // 카메라(문으로 넘어가는 동안은 지금 자리에서 문 앞 DIVE_AHEAD 까지 빨려 들어간다)
    const cp = doorFx && doorFx.st ? lerp(cur, n + ((n === 0 ? EMPTY_DOOR_AHEAD : DOOR_AHEAD) - DIVE_AHEAD) / SPACING, doorFx.st.cameraIn) : cur;
    const c = cameraAt(cp, { phone, count: n });
    if (doorFx && doorFx.st) c.fov += DIVE_FOV * doorFx.st.cameraIn;
    const back = rv.dolly;
    const df = frameAt(cp).f;
    camera.position.set(c.position[0] - df[0] * back, c.position[1], c.position[2] - df[2] * back);
    if (fovNow !== c.fov) { camera.fov = c.fov; fovNow = c.fov; camera.updateProjectionMatrix(); }
    camera.lookAt(c.target[0] - df[0] * back, c.target[1], c.target[2] - df[2] * back);
    camera.updateMatrixWorld();
    // 그림
    const breath = breathe(clock, !!opts.reducedMotion);
    let breathing = false;
    for (const art of arts) {
      const isHeld = held && held.k === art.k;
      const near = artVisible(cp, art.k) || isHeld;
      art.mesh.visible = art.haloLines.visible = art.frameLines.visible = near;
      if (!near) continue;
      art.material.opacity = rv.art;
      art.haloMat.uniforms.uAlpha.value = art.open ? 0.22 + 0.5 * breath : 0.3;
      art.frameMat.uniforms.uAlpha.value = art.open ? 0.5 + 0.5 * breath : 0.85;
      if (art.open) breathing = true;
      if (isHeld) {
        const e = smooth(held.t);
        const pose = heldPose(art);
        const k2 = smooth(clamp((held.t - 0.22) / 0.78, 0, 1));
        art.uniforms.uPeel.value = Math.sin(Math.PI * held.t) * 0.85;
        art.mesh.position.copy(art.basePos).lerp(pose.pos, k2);
        art.mesh.quaternion.copy(art.baseQ).slerp(pose.q, k2);
        const s = lerp(1, pose.scale, k2);
        art.mesh.scale.set(s, s, 1);
        art.frameLines.visible = art.haloLines.visible = held.t < 0.05;
        void e;
      }
    }
    // 문
    for (const m of doorMats) m.opacity = (m === glowMat ? 0.9 : 1) * rv.door;
    // GMDOOR: 문틀 둘레 격자가 미색으로 물들고, 빛이 번지고, 격자가 가늘고 옅어지며 콜라주 선 색으로 옮겨 간다
    if (doorFx && doorFx.st) {
      const st = doorFx.st;
      gridMat.uniforms.uColor.value.copy(whiteColor).lerp(doorColor, st.tint).lerp(lineColor, st.lineMix);
      gridMat.uniforms.uAlpha.value = GRID_ALPHA * st.gridAlpha * (0.45 + 0.55 * st.gridWidth);
      glowMesh.scale.setScalar(1 + 1.6 * st.glow);
      glowMat.opacity = Math.min(1, 0.9 + 0.1 * st.glow);
      moving = false;
    } else if (doorTouched) {
      gridMat.uniforms.uColor.value.copy(whiteColor);
      gridMat.uniforms.uAlpha.value = GRID_ALPHA;
      glowMesh.scale.setScalar(1);
      doorTouched = false;
    }
    return { moving, breathing };
  }

  function render() {
    size();
    renderer.render(scene, camera);
    stats.frames += 1; framesDrawn += 1; stats.lastRenderAt = performance.now();
  }

  const BREATH_FRAME_MS = 1000 / 30;    // 숨 쉬기만 할 때는 30프레임으로 충분
  function tick(now) {
    rafId = 0;
    if (destroyed || paused || hiddenTab || !onScreen) return;
    let dt = last ? (now - last) / 1000 : 1 / 60;
    const gap = dt;
    last = now;
    if (dt > 0.25) dt = 1 / 60;       // 쉬었다 돌아온 첫 프레임
    dt = Math.min(dt, 0.1);
    const r = update(dt, now);
    const quiet = !r.moving && !measuring;
    if (quiet && now - lastRenderAt < BREATH_FRAME_MS - 2) { schedule(); return; }
    lastRenderAt = now;
    render();
    if (measuring) {
      if (gap > 0.25 && framesDrawn > 1) { measureFrames = []; }
      else measureFrames.push(gap * 1000);
      if (measureFrames.length >= WARMUP_FRAMES + MEASURE_FRAMES) {
        measuring = false;
        stats.avgMs = measureFrames.slice(WARMUP_FRAMES).reduce((a, b) => a + b, 0) / MEASURE_FRAMES;
        if (shouldDegrade(measureFrames) && opts.onSlow) { opts.onSlow(stats.avgMs); return; }
      }
    }
    stats.idle = !(r.moving || measuring || r.breathing);
    if (r.moving || measuring || r.breathing) schedule(); else last = 0;
  }
  function schedule() {
    if (destroyed || paused || hiddenTab || !onScreen || rafId) return;
    stats.idle = false;
    rafId = requestAnimationFrame(tick);
  }

  const onVis = () => {
    hiddenTab = document.hidden;
    if (hiddenTab) { if (rafId) { cancelAnimationFrame(rafId); rafId = 0; } last = 0; measureFrames = []; }
    else schedule();
  };
  document.addEventListener('visibilitychange', onVis);
  let io = null;
  if (typeof IntersectionObserver === 'function') {
    io = new IntersectionObserver(entries => {
      for (const entry of entries) onScreen = entry.isIntersecting;
      if (!onScreen) { if (rafId) { cancelAnimationFrame(rafId); rafId = 0; } last = 0; measureFrames = []; }
      else schedule();
    });
    io.observe(host);
  }
  let ro = null;
  if (typeof ResizeObserver === 'function') { ro = new ResizeObserver(() => { lastWidth = 0; schedule(); }); ro.observe(host); }

  // 입구 등장은 누르거나 스크롤하면 바로 끝난다.
  const skip = () => api.skipIntro();
  window.addEventListener('wheel', skip, { passive: true });
  window.addEventListener('touchstart', skip, { passive: true });
  window.addEventListener('pointerdown', skip, { passive: true });
  window.addEventListener('keydown', skip);
  window.addEventListener('scroll', skip, { passive: true });

  // ---- 누르기: 화면 좌표 → 그림
  const ray = new THREE.Raycaster();
  const ndc = new THREE.Vector2();
  function hit(clientX, clientY) {
    const rect = canvas.getBoundingClientRect();
    ndc.set(((clientX - rect.left) / rect.width) * 2 - 1, -((clientY - rect.top) / rect.height) * 2 + 1);
    ray.setFromCamera(ndc, camera);
    const meshes = arts.filter(a => a.mesh.visible && !(held && held.k === a.k)).map(a => a.mesh);
    const found = ray.intersectObjects(meshes, false)[0];
    return found ? found.object.userData.index : -1;
  }
  const onClick = event => {
    if (held) return;
    const k = hit(event.clientX, event.clientY);
    if (k >= 0 && opts.onPick) opts.onPick(k);
  };
  let moveBusy = false;
  const onMove = event => {
    if (moveBusy || held) return;
    moveBusy = true;
    requestAnimationFrame(() => { moveBusy = false; if (!destroyed) canvas.style.cursor = hit(event.clientX, event.clientY) >= 0 ? 'pointer' : ''; });
  };
  canvas.addEventListener('click', onClick);
  canvas.addEventListener('pointermove', onMove);

  size();
  update(1 / 60, performance.now());
  // 셰이더를 첫 그리기 앞에서 미리 만든다(실패해도 첫 그리기에서 만든다).
  try { if (renderer.compileAsync) await renderer.compileAsync(scene, camera); } catch { /* 미리 컴파일은 덤 */ }
  introAt = introAt < 0 ? -1 : performance.now();
  render();
  if (opts.onReady) opts.onReady();
  schedule();

  const rectOf = (corners, matrixWorld) => {
    camera.updateMatrixWorld();
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const [sx, sy, sz] of corners) {
      const v = tmpV.set(sx, sy, sz).applyMatrix4(matrixWorld).project(camera);
      const px = (v.x * 0.5 + 0.5) * lastWidth, py = (-v.y * 0.5 + 0.5) * lastHeight;
      x0 = Math.min(x0, px); x1 = Math.max(x1, px); y0 = Math.min(y0, py); y1 = Math.max(y1, py);
    }
    return { x: x0, y: y0, width: x1 - x0, height: y1 - y0 };
  };

  const api = {
    /** 진행값 p(0 ~ 게임 수). 같은 p 는 늘 같은 모습이다. 문 앞이 n. */
    setProgress(p, { jump = false } = {}) { target = clamp(Number.isFinite(p) ? p : 0, 0, n); if (jump) cur = target; schedule(); },
    /** 지금 화면에 그려진 진행값(부드럽게 따라가는 중일 수 있다). */
    current() { return cur; },
    /** 열린 방 상태(id → true/{running}) 반영: 열린 방 그림 둘레만 숨 쉰다. 순서는 바꾸지 않는다. */
    setRooms(rooms) {
      const has = id => {
        if (!rooms) return false;
        if (rooms instanceof Set) return rooms.has(id);
        if (Array.isArray(rooms)) return rooms.includes(id);
        const v = rooms[id];
        return !!(v && (v === true || v.running !== false));
      };
      arts.forEach((art, k) => { art.open = has(list[k] && list[k].id); });
      schedule();
    },
    /** 문 글자(전체 게임 수) 바꾸기. */
    setTotal(total) {
      drawDoorLabel(labelCanvas, doorText(total), getComputedStyle(document.body).fontFamily);
      labelTex.needsUpdate = true; schedule();
    },
    /** k 번째 게임 앞으로(걸어가지 않고 바로). */
    focusGame(k) { api.setProgress(clamp(k, 0, Math.max(n - 1, 0)), { jump: true }); },
    /** 입구 등장 0.6초를 처음부터 다시. */
    replayIntro() { introAt = performance.now(); introSkip = false; schedule(); },
    skipIntro() { if (!introSkip && introAt >= 0) { introSkip = true; schedule(); } },
    isIntroPlaying() { return introAt >= 0 && !introSkip; },
    /** 그림 k 를 벽에서 떼어 카메라를 향해 세운다(0.5초). 끝나면 풀린다. */
    detach(k) {
      if (!arts[k]) return Promise.resolve();
      return new Promise(resolve => {
        if (held && held.resolve) held.resolve();
        const from = held && held.k === k ? held.t : 0;
        held = { k, t: from, dir: 1, resolve };
        schedule();
      });
    },
    reattach() {
      if (!held) return Promise.resolve();
      return new Promise(resolve => {
        if (held.resolve) held.resolve();
        held.dir = -1; held.resolve = resolve;
        schedule();
      });
    },
    isDetached() { return !!held; },
    pause() { paused = true; if (rafId) { cancelAnimationFrame(rafId); rafId = 0; } last = 0; },
    resume() { if (!paused) return; paused = false; last = 0; schedule(); },
    isPaused() { return paused; },
    /** 그림 k 의 화면 사각형(host 기준 CSS px). */
    projectGame(k) {
      const art = arts[k];
      if (!art) return null;
      art.mesh.updateMatrixWorld(true);
      const hw = art.pose.w / 2, hh = art.pose.h / 2;
      return rectOf([[-hw, -hh, 0], [hw, -hh, 0], [hw, hh, 0], [-hw, hh, 0]], art.mesh.matrixWorld);
    },
    /** GMDOOR: 문으로 넘어가기 시작. 진행값을 바로 progress 로 두고(되돌리기 대기 없이) 떼어 낸 그림·입구 등장을 끝낸다. 연출 프레임은 느려도 장면을 끄지 않는다. */
    beginDoor({ progress } = {}) {
      if (held) { const art = arts[held.k]; if (art) { art.uniforms.uPeel.value = 0; art.mesh.scale.set(1, 1, 1); art.mesh.position.copy(art.basePos); art.mesh.quaternion.copy(art.baseQ); } const resolve = held.resolve; held = null; if (resolve) resolve(); }
      introSkip = true;
      target = cur = clamp(Number.isFinite(progress) ? progress : cur, 0, n);
      measuring = false;
      doorFx = { st: null };
      doorTouched = true;
      return { count: n };
    },
    /** GMDOOR: 진행값 t 의 상태(doorState)를 받아 바로 한 장을 그린다(같은 t 는 같은 그림). */
    setDoor(st) {
      if (!doorFx || destroyed) return;
      doorFx.st = st;
      update(0, performance.now());
      render();
    },
    /** GMDOOR: 평소 복도로 돌아온다. render: false 면 그리지 않는다(곧 멈추거나 정리될 때). */
    endDoor({ render: draw = true } = {}) {
      if (!doorFx) return;
      doorFx = null;
      if (!destroyed && draw) { update(0, performance.now()); render(); schedule(); }
    },
    /** 문의 화면 사각형(host 기준 CSS px). */
    projectDoor() {
      doorGroup.updateMatrixWorld(true);
      return rectOf([[-0.75, 0, 0], [0.75, 0, 0], [0.75, 2.2, 0], [-0.75, 2.2, 0]], doorGroup.matrixWorld);
    },
    stats() { return { ...stats, drawn: framesDrawn, measuring, rendering: !!rafId }; },
    destroy() {
      if (destroyed) return;
      destroyed = true;
      if (rafId) cancelAnimationFrame(rafId);
      rafId = 0;
      document.removeEventListener('visibilitychange', onVis);
      window.removeEventListener('wheel', skip);
      window.removeEventListener('touchstart', skip);
      window.removeEventListener('pointerdown', skip);
      window.removeEventListener('keydown', skip);
      window.removeEventListener('scroll', skip);
      canvas.removeEventListener('click', onClick);
      canvas.removeEventListener('pointermove', onMove);
      if (io) io.disconnect();
      if (ro) ro.disconnect();
      for (const art of arts) { if (art.tex) art.tex.dispose(); art.mesh.removeFromParent(); }
      for (const obj of disposables) { try { obj.dispose(); } catch { /* 이미 풀림 */ } }
      scene.clear();
      renderer.dispose();
      try { renderer.forceContextLoss(); } catch { /* 이미 잃음 */ }
      canvas.remove();
    },
  };
  void _q;
  if (opts.signal && opts.signal.aborted) { api.destroy(); return null; }
  return api;
}
