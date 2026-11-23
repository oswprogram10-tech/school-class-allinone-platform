/* 마켓플레이스 첫 화면 '인기 자료' — 교실 마룻바닥 장면 (MKFLOOR).
   레퍼런스: Oversight Supply 'Pavement'(유료)의 느낌만 참고했다. 코드·그림·글을 가져오지 않았고, 바닥·포스터·빛은 모두 새로 만들었다.
   three.js r170 (MIT) — 학생용_프로그램/vendor/three/ (LICENSE 있음). 새 라이브러리는 없다.
   외부 사진·텍스처 없음: 나뭇결은 marketplace-popular.js 의 drawWood 가 2D 캔버스로 그려 넘기고, 창틀 빛 마스크는 여기서 캔버스로 그린다.
   읽기·키보드는 HTML 층(marketplace-popular.js)이 맡는다. 이 모듈의 캔버스는 보이기만 한다(aria-hidden).

   바깥에서 쓰는 것
   - 순수 계산(Node 에서 시험): liftFor, cameraAt, layoutPosters, posterSize, posterVisible, shouldMeasure …
     모두 진행값 p 에서 바로 정해진다(되감으면 같은 값). 시간·난수 상태가 없다.
   - mountFloor(host, items, opts) → { setProgress, setTheme, pause, resume, destroy, projectPoster, pickUp, putDown, stats }
   three 는 mountFloor 안에서 동적으로 불러온다(그래서 이 파일은 Node 에서도 가져올 수 있다). */

export const THREE_URL = '/학생용_프로그램/vendor/three/three.module.min.js';
export const SPACING = 2.2;        // 포스터 사이 길이(m)
export const PAPER_LONG = 0.7;     // 종이 긴 변(m, 약 0.6~0.7)
export const SLOW_FRAME_MS = 24;   // 처음 120프레임 평균이 이 값을 넘으면 장면을 끈다
export const MEASURE_FRAMES = 120;
export const WARMUP_FRAMES = 30;
export const HOLD_MS = 500;        // 집어 드는 연출
export const THEME_MS = 700;       // 낮밤 빛 섞기
export const TILE_PX = 420;        // 본 메뉴 맨 위 나뭇결 정지 그림 한 장의 화면 크기(CSS px). 일어선 카메라가 이 크기로 바닥을 내려다본다

export const clamp = (x, a, b) => (x < a ? a : x > b ? b : x);
const lerp = (a, b, t) => a + (b - a) * t;
const smooth = t => t * t * (3 - 2 * t);

/* 포스터 i 가 들려 날아가는 정도(0~1). 진행값 p 에서 바로 정해진다. p=i 에서 0.15 로 시작해(셰이더는 0.15 아래를 0 으로 본다)
   p=i+0.85 에서 1 이 된다. */
export function liftFor(p, i) {
  if (!Number.isFinite(p) || !Number.isFinite(i)) return 0;
  return clamp(p - i + 0.15, 0, 1);
}

/* 지금 그릴 만한 포스터인가: 아직 멀리 있거나 이미 다 날아간 것은 그리지 않는다. */
export function posterVisible(p, i) {
  return liftFor(p, i) < 1 && i - p < 6;
}

/* 포스터 i 의 놓일 쪽(1 오른쪽, -1 왼쪽). 길을 따라 좌우로 번갈아 놓는다. */
export const sideOf = i => (i % 2 === 0 ? 1 : -1);

/* 카메라: 바닥 위 낮게(1.1m) 앞을 비스듬히 내려다보며 길을 따라 간다. p=i 에서 포스터 i 가 화면 가운데 약간 왼쪽에 온다.
   걷기 흔들림은 p 에서 바로 정한다(시간 없음). phone: 더 위에서 내려다봄. */
export function cameraAt(p, opts = {}) {
  const phone = !!opts.phone;
  const q = Number.isFinite(p) ? Math.max(p, 0) : 0;
  const i0 = Math.floor(q), f = smooth(q - i0);
  const xa = sideOf(i0) * 0.55 - 0.1, xb = sideOf(i0 + 1) * 0.55 - 0.1;
  const height = phone ? 1.5 : 1.1;
  const x = lerp(xa, xb, f) + 0.014 * Math.sin(q * 21);
  const y = height + 0.012 * Math.sin(q * 17 + 1);
  const z = -q * SPACING + (phone ? 1.8 : 1.5);
  const ahead = phone ? 2.1 : 1.1;
  return {
    position: [x, y, z],
    target: [x - 0.12, 0, z - ahead],
    fov: phone ? 62 : 50,
  };
}

/* 같은 번호는 같은 난수: 장면을 다시 만들어도 포스터 자리가 같다. */
function rand(i, salt) {
  let t = (Math.imul(i + 1, 0x9E3779B1) ^ Math.imul(salt + 7, 0x85EBCA6B)) >>> 0;
  t = Math.imul(t ^ (t >>> 15), 0x2C1B3C6D) >>> 0;
  t = Math.imul(t ^ (t >>> 12), 0x297A2D39) >>> 0;
  return ((t ^ (t >>> 15)) >>> 0) / 4294967296;
}

/* 표지 비율 h/w → 종이 크기(긴 변 0.6m). */
export function posterSize(hOverW) {
  const r = Number.isFinite(hOverW) && hOverW > 0.2 && hOverW < 5 ? hOverW : 4 / 3;
  return r >= 1 ? { w: PAPER_LONG / r, h: PAPER_LONG } : { w: PAPER_LONG, h: PAPER_LONG * r };
}

/* 포스터 놓기: 길을 따라 좌우로 번갈아, 살짝씩 다른 각도. curlCorner(0~3)는 살짝 말린 모서리, tapeCorner 는 테이프 모서리(없으면 -1). */
export function layoutPosters(ratios) {
  return ratios.map((ratio, i) => {
    const side = sideOf(i);
    const size = posterSize(ratio);
    const curlCorner = Math.floor(rand(i, 4) * 4) % 4;
    return {
      index: i, side, w: size.w, h: size.h,
      x: side * (0.46 + 0.14 * rand(i, 1)),
      z: -i * SPACING + (rand(i, 2) - 0.5) * 0.3,
      yaw: side * (0.1 + 0.34 * rand(i, 3)) + (rand(i, 8) - 0.5) * 0.12,
      curlCorner,
      curl: 0.018 + 0.03 * rand(i, 5),
      tapeCorner: rand(i, 6) < 0.45 ? (curlCorner + 2) % 4 : -1,
      spin: rand(i, 9) < 0.5 ? -1 : 1,
    };
  });
}

/* 장면을 쓸 만한 기기인가(들판 장면과 같은 기준): 메모리 ≤2GB 또는 코어 ≤2 면 쓰지 않는다. */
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

/* 낮(0) 밤(1)의 빛 값. 장면 안의 값이라 CSS 토큰이 아니다. */
export const LOOK = {
  day: { sun: 0xffead0, sunI: 2.3, hemiSky: 0xdfe8ff, hemiGround: 0xc4aa86, hemiI: 1.0, exposure: 1.0,
    fog: 0xe6dac1, win: 0xffd699, winI: 0.85, lampI: 0, sunDir: [-0.8, 0.5, 0.33] },
  night: { sun: 0x7d98ff, sunI: 0.95, hemiSky: 0x1d2a4c, hemiGround: 0x140f0b, hemiI: 0.62, exposure: 0.95,
    fog: 0x15110e, win: 0x6f8bea, winI: 0.7, lampI: 1.1, sunDir: [-0.62, 0.62, 0.42] },
};
export const WIND_WORLD = [0.72, 0, -0.69];   // 창으로 들어온 바람이 부는 쪽(오른쪽 앞)

/* ------------------------------------------------------------------ 셰이더 조각 */
const DEFORM_GLSL = /* glsl */`
uniform float uLift;
uniform vec2 uWind;
uniform vec2 uHalf;
uniform vec2 uCurlCorner;
uniform float uCurl;
uniform float uSpin;
varying vec3 vMkWorld;
vec3 mkRot(vec3 v, vec3 axis, float a) {
  float c = cos(a), s = sin(a);
  return v * c + cross(axis, v) * s + axis * dot(axis, v) * (1.0 - c);
}
vec3 mkDeform(vec3 p0) {
  vec3 p = p0;
  // 늘 조금 말려 있는 모서리
  float rr = length(p0.xy - uCurlCorner) / (0.62 * length(uHalf));
  p.z += uCurl * pow(max(0.0, 1.0 - rr), 2.0);
  float a = smoothstep(0.15, 1.0, uLift);
  if (a > 0.0) {
    float D = length(uHalf);
    float d = dot(p0.xy, uWind) / D;                       // -1: 바람이 먼저 닿는 모서리
    float pa = clamp(a / 0.62, 0.0, 1.0);
    float front = mix(-1.2, 1.25, pa * pa * (3.0 - 2.0 * pa));
    float s = max(front - d, 0.0) * D;                      // 앞선(말리는 선) 너머 종이 길이
    float R = mix(0.14, 0.085, pa);
    float th = s / R;
    vec2 along = uWind * (front * D);
    vec2 perp = vec2(-uWind.y, uWind.x);
    float across = dot(p0.xy, perp);
    // 말리기 시작하는 선 너머는 원통처럼 감겨 올라간다
    vec2 base = along - uWind * (R * sin(th)) + perp * across;
    float zz = R * (1.0 - cos(th));
    if (s > 0.0) { p.xy = base; p.z = zz; }
    // 통째로 떠올라 바람 쪽으로 날아가며 돈다
    float fa = smoothstep(0.42, 1.0, a);
    float spinA = fa * 3.2 * uSpin;
    vec3 c = vec3(0.0, 0.0, 0.0);
    p = c + mkRot(p - c, normalize(vec3(uWind.y, -uWind.x, 0.35)), fa * 1.5);
    p = c + mkRot(p - c, vec3(0.0, 0.0, 1.0), spinA);
    p.xy += uWind * (fa * fa * 4.6 + fa * 0.6);
    p.z += fa * 0.9 + fa * fa * 2.6;
    p.xy += vec2(-uWind.y, uWind.x) * (fa * 0.9 * uSpin);
  }
  return p;
}
vec3 mkNormal(vec3 p) {
  float e = 0.012;
  vec3 a = mkDeform(p);
  vec3 b = mkDeform(p + vec3(e, 0.0, 0.0));
  vec3 c = mkDeform(p + vec3(0.0, e, 0.0));
  vec3 n = cross(b - a, c - a);
  float l = length(n);
  return l > 1e-9 ? n / l : vec3(0.0, 0.0, 1.0);
}
`;

const WINDOW_GLSL = /* glsl */`
uniform sampler2D uWinMask;
uniform vec3 uSunDir;
uniform vec3 uWinColor;
uniform float uWinStrength;
varying vec3 vMkWorld;
float mkWindowLight(vec3 P) {
  // P 에서 빛 쪽으로 쏜 선이 창(왼쪽 벽 x=-2.6, 높이 0.3~2.8m)을 지나는 자리의 마스크 값
  float t = (-2.6 - P.x) / uSunDir.x;
  vec3 H = P + uSunDir * t;
  float v = (H.y - 0.3) / 2.5;
  // 분기 안에서 텍스처를 읽으면 경계에서 미분이 깨져 점선이 생기므로, 먼저 읽고 곱해서 거른다
  float m = texture2D(uWinMask, vec2(H.z / 3.2, clamp(v, 0.0, 1.0))).r;
  return m * step(0.0, t) * step(0.0, v) * step(v, 1.0);
}
`;

const WINDOW_FRAG = `
  { float mkW = mkWindowLight(vMkWorld);
    outgoingLight += diffuseColor.rgb * uWinColor * (uWinStrength * mkW); }
  #include <opaque_fragment>`;

/* 창틀 마스크: 가로로 3.2m 마다 되풀이되는 큰 창(틀·가운데 문설주). 흰 곳이 빛이 드는 곳. */
function drawWindowMask(canvas) {
  const W = 512, H = 512;
  canvas.width = W; canvas.height = H;
  const g = canvas.getContext('2d');
  g.fillStyle = '#000'; g.fillRect(0, 0, W, H);
  g.filter = 'blur(2px)';
  g.fillStyle = '#fff';
  const margin = 40;                                   // 창과 창 사이 벽
  g.fillRect(margin, 14, W - margin * 2, H - 28);
  g.fillStyle = '#000';
  const bar = 12;
  g.fillRect(W / 2 - bar / 2, 0, bar, H);              // 세로 문설주
  g.fillRect(0, H * 0.36 - bar / 2, W, bar);           // 가로 문설주
  g.fillRect(0, H * 0.68 - bar / 2, W, bar);
  g.fillRect(W * 0.25 - bar / 4, 0, bar / 2, H);
  g.fillRect(W * 0.75 - bar / 4, 0, bar / 2, H);
  g.filter = 'none';
  return canvas;
}

/* ------------------------------------------------------------------ 장면 */
export async function mountFloor(host, items, opts = {}) {
  const n = items.length;
  const phone = !!opts.phone;
  const ratios = items.map(item => (opts.ratioOf ? opts.ratioOf(item) : 4 / 3));
  const layout = layoutPosters(ratios);
  const maxP = Math.max(n - 1, 0);

  // 첫 그림 전에는 같은 나뭇결의 정지 그림을 먼저 보인다(CSS 바탕).
  let stillUrl = '';
  if (typeof opts.drawWood === 'function') {
    try {
      const still = document.createElement('canvas');
      opts.drawWood(still, 512);
      stillUrl = still.toDataURL('image/jpeg', 0.7);
      host.style.backgroundImage = 'url("' + stillUrl + '")';
      host.style.backgroundSize = '420px';
    } catch { /* 정지 그림은 덤 */ }
  }

  const THREE = await import(THREE_URL);
  if (opts.signal && opts.signal.aborted) return null;

  const canvas = document.createElement('canvas');
  canvas.className = 'mk-floor-canvas';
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
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  const shadows = !phone && opts.shadows !== false;
  renderer.shadowMap.enabled = shadows;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;

  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(LOOK.day.fog, 5, 19);
  scene.background = new THREE.Color(LOOK.day.fog);
  const camera = new THREE.PerspectiveCamera(50, 1, 0.05, 60);

  // ---- 빛
  const hemi = new THREE.HemisphereLight(LOOK.day.hemiSky, LOOK.day.hemiGround, LOOK.day.hemiI);
  const sun = new THREE.DirectionalLight(LOOK.day.sun, LOOK.day.sunI);
  if (shadows) {
    sun.castShadow = true;
    sun.shadow.mapSize.set(1024, 1024);
    // 그림자 범위 가장자리가 바닥에 선으로 보이지 않게 보이는 바닥보다 넓게 잡는다
    sun.shadow.camera.left = -9; sun.shadow.camera.right = 9;
    sun.shadow.camera.top = 9; sun.shadow.camera.bottom = -9;
    sun.shadow.camera.near = 1; sun.shadow.camera.far = 40;
    sun.shadow.bias = -0.0006; sun.shadow.normalBias = 0.03;
  }
  const lamp = new THREE.PointLight(0xffb466, 0, 5, 2);   // 밤에만 켜지는 낮은 따뜻한 조명
  scene.add(hemi, sun, sun.target, lamp);

  // ---- 창틀 빛(바닥·포스터 셰이더가 같은 값을 쓴다)
  const maskCanvas = drawWindowMask(document.createElement('canvas'));
  const maskTex = track(new THREE.CanvasTexture(maskCanvas));
  maskTex.wrapS = THREE.RepeatWrapping; maskTex.wrapT = THREE.ClampToEdgeWrapping;
  const winUniforms = {
    uWinMask: { value: maskTex },
    uSunDir: { value: new THREE.Vector3(...LOOK.day.sunDir).normalize() },
    uWinColor: { value: new THREE.Color(LOOK.day.win) },
    uWinStrength: { value: LOOK.day.winI },
  };
  function injectWindow(material, key) {
    const previous = material.onBeforeCompile;
    material.onBeforeCompile = (shader, renderer2) => {
      if (previous) previous(shader, renderer2);
      Object.assign(shader.uniforms, winUniforms);
      if (!shader.vertexShader.includes('varying vec3 vMkWorld')) {   // 바닥: 변형 없이 월드 좌표만
        shader.vertexShader = 'varying vec3 vMkWorld;\n' + shader.vertexShader
          .replace('#include <begin_vertex>', '#include <begin_vertex>\n  vMkWorld = (modelMatrix * vec4(transformed, 1.0)).xyz;');
      }
      shader.fragmentShader = WINDOW_GLSL + shader.fragmentShader.replace('#include <opaque_fragment>', WINDOW_FRAG);
    };
    material.customProgramCacheKey = () => key;
  }

  // ---- 바닥(나뭇결은 코드로 그린 캔버스 한 장을 되풀이)
  const woodCanvas = document.createElement('canvas');
  if (typeof opts.drawWood === 'function') opts.drawWood(woodCanvas, phone ? 1024 : 2048);
  else { woodCanvas.width = woodCanvas.height = 8; woodCanvas.getContext('2d').fillStyle = '#9a7048'; woodCanvas.getContext('2d').fillRect(0, 0, 8, 8); }
  const woodTex = track(new THREE.CanvasTexture(woodCanvas));
  woodTex.wrapS = woodTex.wrapT = THREE.RepeatWrapping;
  woodTex.colorSpace = THREE.SRGBColorSpace;
  woodTex.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  const TILE = 3.6;
  const floorLen = maxP * SPACING + 26, floorW = 70;   // 옆 가장자리는 안개 너머에 둔다
  woodTex.repeat.set(floorW / TILE, floorLen / TILE);
  const floorMat = track(new THREE.MeshStandardMaterial({ map: woodTex, roughness: 0.58, metalness: 0 }));
  injectWindow(floorMat, 'mk-floor');
  const floor = new THREE.Mesh(track(new THREE.PlaneGeometry(floorW, floorLen)), floorMat);
  floor.rotation.x = -Math.PI / 2;
  floor.position.set(0, 0, 4 - floorLen / 2);
  floor.receiveShadow = shadows;
  scene.add(floor);

  // ---- 포스터
  const paper = track(new THREE.DataTexture(new Uint8Array([246, 239, 224, 255]), 1, 1));
  paper.colorSpace = THREE.SRGBColorSpace; paper.needsUpdate = true;
  const tapeMat = track(new THREE.MeshStandardMaterial({ color: 0xf0e6c8, transparent: true, opacity: 0.5, roughness: 0.35, depthWrite: false }));
  const tapeGeo = track(new THREE.PlaneGeometry(0.12, 0.036));
  const flatQ = new THREE.Quaternion().setFromEuler(new THREE.Euler(-Math.PI / 2, 0, 0));
  const worldWind = new THREE.Vector3(...WIND_WORLD).normalize();
  const posters = layout.map((lay, i) => {
    const portrait = lay.h >= lay.w;
    const segs = phone ? [12, 16] : [24, 32];
    const geo = track(new THREE.PlaneGeometry(lay.w, lay.h, portrait ? segs[0] : segs[1], portrait ? segs[1] : segs[0]));
    const half = [lay.w / 2, lay.h / 2];
    const corner = [[-1, -1], [1, -1], [1, 1], [-1, 1]][lay.curlCorner];
    const uniforms = {
      uLift: { value: 0 }, uWind: { value: new THREE.Vector2(1, 0) }, uHalf: { value: new THREE.Vector2(half[0], half[1]) },
      uCurlCorner: { value: new THREE.Vector2(corner[0] * half[0], corner[1] * half[1]) },
      uCurl: { value: lay.curl }, uSpin: { value: lay.spin },
    };
    const material = track(new THREE.MeshStandardMaterial({ map: paper, roughness: 0.82, metalness: 0, side: THREE.DoubleSide }));
    material.onBeforeCompile = shader => {
      Object.assign(shader.uniforms, uniforms);
      shader.vertexShader = shader.vertexShader
        .replace('#include <common>', '#include <common>\n' + DEFORM_GLSL)
        .replace('#include <beginnormal_vertex>', 'vec3 objectNormal = mkNormal(position);\n#ifdef USE_TANGENT\n vec3 objectTangent = vec3(tangent.xyz);\n#endif')
        .replace('#include <begin_vertex>', 'vec3 transformed = mkDeform(position);\n  vMkWorld = (modelMatrix * vec4(transformed, 1.0)).xyz;');
      // 뒷면은 종이 뒷면 색
      shader.fragmentShader = shader.fragmentShader.replace('#include <map_fragment>', '#include <map_fragment>\n  if (!gl_FrontFacing) diffuseColor.rgb = vec3(0.86, 0.83, 0.76);');
    };
    injectWindow(material, 'mk-poster');
    const depthMat = track(new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking }));
    depthMat.onBeforeCompile = shader => {
      Object.assign(shader.uniforms, uniforms);
      shader.vertexShader = shader.vertexShader
        .replace('#include <common>', '#include <common>\n' + DEFORM_GLSL.replace('varying vec3 vMkWorld;', ''))
        .replace('#include <begin_vertex>', 'vec3 transformed = mkDeform(position);');
    };
    depthMat.customProgramCacheKey = () => 'mk-poster-depth';
    const mesh = new THREE.Mesh(geo, material);
    mesh.customDepthMaterial = depthMat;
    mesh.castShadow = shadows;
    mesh.frustumCulled = false;
    mesh.userData.index = i;
    mesh.position.set(lay.x, 0.004, lay.z);
    mesh.quaternion.copy(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), lay.yaw)).multiply(flatQ);
    const baseQ = mesh.quaternion.clone();
    // 바람 쪽(지역 좌표)
    const wl = worldWind.clone().applyQuaternion(baseQ.clone().invert());
    uniforms.uWind.value.set(wl.x, wl.y).normalize();
    scene.add(mesh);
    let tape = null;
    if (lay.tapeCorner >= 0) {
      tape = new THREE.Mesh(tapeGeo, tapeMat);
      const c = [[-1, -1], [1, -1], [1, 1], [-1, 1]][lay.tapeCorner];
      tape.position.set(c[0] * (half[0] - 0.018), c[1] * (half[1] - 0.018), 0.003);
      tape.rotation.z = c[0] * c[1] * 0.78;
      mesh.add(tape);
    }
    return { lay, mesh, tape, uniforms, material, baseQ, basePos: mesh.position.clone(), tex: null };
  });

  // 포스터 그림: 표지 또는 자동 포스터(장당 ≤1024px)는 바깥(opts.loadPoster)이 만들어 준다.
  let destroyed = false;
  if (typeof opts.loadPoster === 'function') {
    posters.forEach((poster, i) => {
      Promise.resolve(opts.loadPoster(items[i], 1024)).then(source => {
        if (destroyed || !source) return;
        const tex = new THREE.Texture(source);
        tex.colorSpace = THREE.SRGBColorSpace;
        tex.anisotropy = Math.min(4, renderer.capabilities.getMaxAnisotropy());
        tex.needsUpdate = true;
        poster.tex = tex;
        poster.material.map = tex;
        poster.material.needsUpdate = true;
        schedule();
      }, () => {});
    });
  }

  // ---- 낮·밤
  let mix = opts.dark ? 1 : 0;
  let mixAnim = null;
  const colA = new THREE.Color(), colB = new THREE.Color();
  const mixColor = (target, key) => { colA.set(LOOK.day[key]); colB.set(LOOK.night[key]); target.copy(colA).lerp(colB, mix); };
  function applyMix() {
    mixColor(sun.color, 'sun');
    sun.intensity = lerp(LOOK.day.sunI, LOOK.night.sunI, mix);
    mixColor(hemi.color, 'hemiSky'); mixColor(hemi.groundColor, 'hemiGround');
    hemi.intensity = lerp(LOOK.day.hemiI, LOOK.night.hemiI, mix);
    renderer.toneMappingExposure = lerp(LOOK.day.exposure, LOOK.night.exposure, mix);
    mixColor(scene.fog.color, 'fog'); scene.background.copy(scene.fog.color);
    mixColor(winUniforms.uWinColor.value, 'win');
    winUniforms.uWinStrength.value = lerp(LOOK.day.winI, LOOK.night.winI, mix);
    lamp.intensity = lerp(LOOK.day.lampI, LOOK.night.lampI, mix);
    const d = LOOK.day.sunDir, nn = LOOK.night.sunDir;
    winUniforms.uSunDir.value.set(lerp(d[0], nn[0], mix), lerp(d[1], nn[1], mix), lerp(d[2], nn[2], mix)).normalize();
  }
  applyMix();

  // ---- 진행값·그리기
  let target = 0, cur = 0;
  let held = null;               // {i, t, dir, resolve, hidden}
  let tr = null;                 // 본 메뉴로 넘어가는 연출(MKTRANS): {ids, pile, st, rect}. 바깥이 준 진행값 t 의 상태로만 그린다
  let paused = false, hiddenTab = document.hidden, onScreen = true, rafId = 0, last = 0;
  let framesDrawn = 0, measureFrames = [], measuring = opts.measure !== false && !window.__MK_FLOOR_FORCE__;
  let lastWidth = 0, lastHeight = 0, fovNow = 0;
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

  const _v = new THREE.Vector3(), _q = new THREE.Quaternion(), _m = new THREE.Matrix4();
  function heldPose(poster) {
    // 카메라 앞, 화면 왼쪽에 종이가 서서 마주 본다.
    const f = _v.set(0, 0, -1).applyQuaternion(camera.quaternion).clone();
    const r = new THREE.Vector3(1, 0, 0).applyQuaternion(camera.quaternion);
    const u = new THREE.Vector3(0, 1, 0).applyQuaternion(camera.quaternion);
    const dist = 0.95;
    const halfH = dist * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
    const halfW = halfH * camera.aspect;
    const pos = camera.position.clone().addScaledVector(f, dist).addScaledVector(r, -halfW * (phone ? 0 : 0.42)).addScaledVector(u, phone ? halfH * 0.18 : 0);
    const tilt = new THREE.Quaternion().setFromAxisAngle(u, phone ? 0 : 0.22);
    const basis = _m.makeBasis(r, u, f.clone().negate());
    const q = new THREE.Quaternion().setFromRotationMatrix(basis).premultiply(tilt);
    return { pos, q };
  }

  /* 일어서는 카메라: 길을 따라 걷던 자리에서 바닥을 똑바로 내려다보는 자리로. 마지막 자리는 본 메뉴 맨 위 나뭇결 그림(TILE_PX 한 장 = 마루 한 장 3.6m)과
     같은 크기·같은 이음 자리에 오게 잡는다. 바닥 끝(z=4) 너머가 보이지 않게 위쪽 끝을 잡는다. */
  const _qDown = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1, 0, 0), -Math.PI / 2);
  function riseCamera(c) {
    const e = tr.st.cameraRise;
    if (!(e > 0)) return;
    const W = Math.max(lastWidth, 1), H = Math.max(lastHeight, 1);
    const ppm = TILE_PX / TILE;
    const tanHalf = Math.tan(THREE.MathUtils.degToRad(c.fov / 2));
    const hF = (H / ppm) / (2 * tanHalf);
    const m = Math.round(((c.position[0] - W / 2 / ppm) + floorW / 2) / TILE);
    const xF = -floorW / 2 + TILE * m + W / 2 / ppm;
    const j = Math.max(Math.round((4 - (c.position[2] - H / 2 / ppm)) / TILE), Math.ceil(H / ppm / TILE));
    const zF = 4 - TILE * j + H / 2 / ppm;
    const qa = camera.quaternion.clone();
    camera.position.set(lerp(c.position[0], xF, e), lerp(c.position[1], hF, e), lerp(c.position[2], zF, e));
    camera.quaternion.copy(qa).slerp(_qDown, e);
  }
  /* 묶음 속 k 번째 포스터: 바닥 자리에서 카메라 앞 묶음 자리로(들려 휘며 간다). 묶음 맨 위(k=0)의 화면 사각형 tr.rect 에 화소 단위로 맞는다. */
  function poseInPile(poster, k) {
    const st = tr.st, lay = poster.lay, mesh = poster.mesh;
    const g = st.posterLift[k] || 0;
    poster.uniforms.uLift.value = 0.15 + 0.3 * Math.sin(Math.PI * g);   // 장면의 '날아가기'와 같은 휨(들리기만, 멀리 날지 않는다)
    if (poster.tape) poster.tape.visible = g < 0.02;
    mesh.visible = !st.handoff;
    const W = Math.max(lastWidth, 1), H = Math.max(lastHeight, 1);
    const d = 1.6 + k * 0.02;
    const halfH = d * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)), halfW = halfH * camera.aspect;
    const pxUnit = H / (2 * halfH);
    const sp = st.stackSpread;
    const off = k === 0 ? [0, 0, 0] : [Math.sin(k * 2.1) * 16 * sp, Math.cos(k * 1.7) * 10 * sp, Math.sin(k * 3.3) * 0.14 * sp];
    const top = tr.rect;
    const hPx = top.h, wPx = k === 0 ? top.w : top.h * (lay.w / lay.h);
    const cx = top.cx + off[0], cy = top.cy + off[1];
    const f = new THREE.Vector3(0, 0, -1).applyQuaternion(camera.quaternion);
    const r = new THREE.Vector3(1, 0, 0).applyQuaternion(camera.quaternion);
    const u = new THREE.Vector3(0, 1, 0).applyQuaternion(camera.quaternion);
    const pos = camera.position.clone().addScaledVector(f, d).addScaledVector(r, ((cx / W) * 2 - 1) * halfW).addScaledVector(u, (1 - (cy / H) * 2) * halfH);
    const q = camera.quaternion.clone().multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), off[2]));
    mesh.position.copy(poster.basePos).lerp(pos, g);
    mesh.quaternion.copy(poster.baseQ).slerp(q, g);
    mesh.scale.set(lerp(1, wPx / (lay.w * pxUnit), g), lerp(1, hPx / (lay.h * pxUnit), g), 1);
  }

  function update(dt, now) {
    let moving = false;
    const diff = target - cur;
    if (Math.abs(diff) > 5e-4) { cur += diff * (1 - Math.exp(-dt * 9)); moving = true; } else cur = target;
    if (mixAnim) {
      mixAnim.t += dt * 1000;
      const k = clamp(mixAnim.t / THEME_MS, 0, 1);
      mix = lerp(mixAnim.from, mixAnim.to, smooth(k));
      applyMix();
      if (k >= 1) mixAnim = null; else moving = true;
    }
    if (held) {
      held.t = clamp(held.t + held.dir * dt * 1000 / HOLD_MS, 0, 1);
      const done = held.dir > 0 ? held.t >= 1 : held.t <= 0;
      if (done) {
        const resolve = held.resolve; held.resolve = null;
        if (held.dir < 0) held = null;
        if (resolve) resolve();
      } else moving = true;
    }
    // 카메라
    const c = cameraAt(cur, { phone });
    camera.position.set(c.position[0], c.position[1], c.position[2]);
    if (fovNow !== c.fov) { camera.fov = c.fov; fovNow = c.fov; camera.updateProjectionMatrix(); }
    camera.lookAt(c.target[0], c.target[1], c.target[2]);
    if (tr && tr.st) riseCamera(c);
    camera.updateMatrixWorld();
    // 포스터
    for (const poster of posters) {
      const i = poster.lay.index;
      const k = tr && tr.st ? tr.pile.get(i) : undefined;
      if (k !== undefined) { poseInPile(poster, k); continue; }
      poster.mesh.scale.set(1, 1, 1);
      const isHeld = held && held.i === i;
      const lift = isHeld ? 0 : liftFor(cur, i);
      poster.uniforms.uLift.value = lift;
      poster.mesh.visible = isHeld ? !held.hidden : posterVisible(cur, i);
      if (poster.tape) { poster.tape.visible = lift < 0.02; }
      if (isHeld) {
        const pose = heldPose(poster);
        const k = smooth(held.t);
        poster.mesh.position.copy(poster.basePos).lerp(pose.pos, k);
        poster.mesh.quaternion.copy(poster.baseQ).slerp(pose.q, k);
      } else {
        poster.mesh.position.copy(poster.basePos);
        poster.mesh.quaternion.copy(poster.baseQ);
      }
    }
    // 햇빛 그림자 범위는 카메라 앞을 따라간다.
    const tx = c.position[0], tz = c.position[2] - 2.2;
    sun.target.position.set(tx, 0, tz);
    const d = winUniforms.uSunDir.value;
    sun.position.set(tx + d.x * 18, d.y * 18, tz + d.z * 18);
    lamp.position.set(tx + 1.4, 0.9, c.position[2] - 1.2);
    return moving;
  }

  function render() {
    size();
    renderer.render(scene, camera);
    stats.frames += 1; framesDrawn += 1; stats.lastRenderAt = performance.now();
  }

  function tick(now) {
    rafId = 0;
    if (destroyed || paused || hiddenTab || !onScreen) return;
    let dt = last ? (now - last) / 1000 : 1 / 60;
    const gap = dt;
    last = now;
    if (dt > 0.25) dt = 1 / 60;       // 쉬었다 돌아온 첫 프레임
    dt = Math.min(dt, 0.1);
    const moving = update(dt, now);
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
    stats.idle = !(moving || measuring);
    if (moving || measuring) schedule(); else last = 0;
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
  const onTheme = event => {
    const theme = event && event.detail && event.detail.theme;
    api.setTheme(theme === 'dark', { animate: true });
  };
  document.addEventListener('thinkgrow-themechange', onTheme);

  // ---- 누르기: 화면 좌표 → 포스터
  const ray = new THREE.Raycaster();
  const ndc = new THREE.Vector2();
  function hit(clientX, clientY) {
    const rect = canvas.getBoundingClientRect();
    ndc.set(((clientX - rect.left) / rect.width) * 2 - 1, -((clientY - rect.top) / rect.height) * 2 + 1);
    ray.setFromCamera(ndc, camera);
    const meshes = posters.filter(p => p.mesh.visible && liftFor(cur, p.lay.index) < 0.3).map(p => p.mesh);
    const found = ray.intersectObjects(meshes, false)[0];
    return found ? found.object.userData.index : -1;
  }
  const onClick = event => {
    if (held) return;
    const i = hit(event.clientX, event.clientY);
    if (i >= 0 && opts.onPick) opts.onPick(i);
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
  render();
  if (opts.onReady) opts.onReady();
  schedule();

  const api = {
    /** 진행값 p(0 ~ 포스터 수-1). 같은 p 는 늘 같은 모습이다. */
    setProgress(p) { target = clamp(Number.isFinite(p) ? p : 0, 0, maxP); schedule(); },
    /** 지금 화면에 그려진 진행값(부드럽게 따라가는 중일 수 있다). */
    current() { return cur; },
    setTheme(dark, { animate = true } = {}) {
      const to = dark ? 1 : 0;
      if (!animate || opts.reducedMotion || paused) { mixAnim = null; mix = to; applyMix(); schedule(); return; }
      mixAnim = { from: mix, to, t: 0 };
      schedule();
    },
    /** 본 메뉴로 넘어가기(MKTRANS) 시작: 지금 서 있는 포스터 앞에 고정하고 묶음에 들어갈 포스터(서 있는 자리부터 앞쪽)를 정한다. */
    beginTransition(from = {}) {
      const p0 = clamp(Math.round(Number.isFinite(from.progress) ? from.progress : cur), 0, maxP);
      target = cur = p0;
      measuring = false;      // 연출 프레임은 느려도 장면을 끄지 않는다
      const ids = [];
      for (let i = p0; i < n && i - p0 < 6; i += 1) ids.push(i);
      tr = { ids, pile: new Map(ids.map((i, k) => [i, k])), st: null, rect: { cx: 0, cy: 0, w: 1, h: 1 } };
      const top = posters[ids[0]];
      return { progress: p0, count: ids.length, aspect: top ? top.lay.w / top.lay.h : 0.75 };
    },
    /** 진행값 t 의 상태(transitionState)와 묶음 맨 위의 화면 사각형(host 기준 CSS px)을 받아 바로 한 장을 그린다(같은 t 는 같은 그림). */
    setTransition(st, rect) {
      if (!tr || destroyed) return;
      tr.st = st; tr.rect = rect;
      update(0, performance.now());
      render();
    },
    endTransition() {
      if (!tr) return;
      tr = null;
      if (!destroyed) { update(0, performance.now()); render(); schedule(); }
    },
    pause() { paused = true; if (rafId) { cancelAnimationFrame(rafId); rafId = 0; } last = 0; },
    resume() { if (!paused) return; paused = false; last = 0; schedule(); },
    isPaused() { return paused; },
    /** 포스터 i 의 화면 사각형(host 기준 CSS px). */
    projectPoster(i) {
      const poster = posters[i];
      if (!poster) return null;
      camera.updateMatrixWorld();
      poster.mesh.updateMatrixWorld(true);
      const hw = poster.lay.w / 2, hh = poster.lay.h / 2;
      let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
      for (const [sx, sy] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
        const v = new THREE.Vector3(sx * hw, sy * hh, 0).applyMatrix4(poster.mesh.matrixWorld).project(camera);
        const px = (v.x * 0.5 + 0.5) * lastWidth, py = (-v.y * 0.5 + 0.5) * lastHeight;
        x0 = Math.min(x0, px); x1 = Math.max(x1, px); y0 = Math.min(y0, py); y1 = Math.max(y1, py);
      }
      return { x: x0, y: y0, width: x1 - x0, height: y1 - y0 };
    },
    /** 포스터를 바닥에서 집어 들어 카메라 쪽으로(0.5초). 끝나면 풀린다. */
    pickUp(i) {
      if (!posters[i]) return Promise.resolve();
      return new Promise(resolve => {
        if (held && held.resolve) held.resolve();
        held = { i, t: 0, dir: 1, resolve, hidden: false };
        schedule();
      });
    },
    /** 집어 든 포스터를 HTML 판이 대신 보여 주는 동안 장면 쪽은 숨긴다. */
    setHeldVisible(visible) { if (held) { held.hidden = !visible; schedule(); } },
    putDown() {
      if (!held) return Promise.resolve();
      return new Promise(resolve => {
        if (held.resolve) held.resolve();
        held.dir = -1; held.hidden = false; held.resolve = resolve;
        schedule();
      });
    },
    stats() { return { ...stats, drawn: framesDrawn, measuring, rendering: !!rafId }; },
    destroy() {
      if (destroyed) return;
      destroyed = true;
      if (rafId) cancelAnimationFrame(rafId);
      rafId = 0;
      document.removeEventListener('visibilitychange', onVis);
      document.removeEventListener('thinkgrow-themechange', onTheme);
      canvas.removeEventListener('click', onClick);
      canvas.removeEventListener('pointermove', onMove);
      if (io) io.disconnect();
      if (ro) ro.disconnect();
      for (const poster of posters) { if (poster.tex) poster.tex.dispose(); poster.mesh.removeFromParent(); }
      for (const obj of disposables) { try { obj.dispose(); } catch { /* 이미 풀림 */ } }
      scene.clear();
      renderer.dispose();
      try { renderer.forceContextLoss(); } catch { /* 이미 잃음 */ }
      canvas.remove();
      host.style.backgroundImage = '';
    },
  };
  if (opts.signal && opts.signal.aborted) { api.destroy(); return null; }
  return api;
}
