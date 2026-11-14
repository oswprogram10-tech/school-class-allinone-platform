// 들판 위 큰 나무 3D 장면. 교사 로그인 전환과 대시보드 배경에 쓴다 (teacher-meadow.js가 불러옴).
// 시험판: experiments/meadow-3d/ · 계획: docs/design/login-leaf-transition-plan.md
// three.js r170 (MIT) — vendor/three/ (예제 모듈의 'three' 가져오기를 상대 경로로 바꿔 둠)
// 외부 모델·텍스처 없이 코드로만 만든다: 나무(절차적 생성), 잔디(인스턴싱 + 바람), 하늘(Sky), 날씨 효과,
// 나무 앞 소품(바위·그루터기·들꽃), 먼 나무 줄, 땅 무늬.
import * as THREE from './vendor/three/three.module.min.js';
import { Sky } from './vendor/three/addons/objects/Sky.js';
import { ImprovedNoise } from './vendor/three/addons/math/ImprovedNoise.js';
import { mergeGeometries, mergeVertices } from './vendor/three/addons/utils/BufferGeometryUtils.js';

const { MathUtils: M } = THREE;
const C = (hex) => new THREE.Color(hex);

// ---- 날씨 값 (사용자 사진 10장 기준) ------------------------------------------
// sun·hemi: 빛 세기, dome: 하늘을 덮는 구름층(0~1), cover: 뭉게구름 양, rain: 0/1/2, snow: 눈 내림, snowCover: 쌓인 눈
export const WEATHER = {
  sunny:         { label: '맑음',      photo: '00_sunny',         sun: 3.4, hemi: 1.2, turb: 1.4, ray: 2.4, mie: 0.003, dome: 0.6,  domeTop: '#1f63d0', domeBot: '#9cc8f2', cover: 0.22, cloud: '#ffffff', fog: '#cddbe6', fogD: 0.0042, wind: 0.25, rain: 0, snow: 0, snowCover: 0, wet: 0,   lightning: 0, rainbow: 0, hemiSky: '#bcd6f2' },
  partly_cloudy: { label: '구름 조금', photo: '01_partly_cloudy', sun: 3.0, hemi: 1.2, turb: 2,  ray: 2.2, mie: 0.004, dome: 0.5,  domeTop: '#3a74c8', domeBot: '#a8cbeb', cover: 0.62, cloud: '#ffffff', fog: '#d2dde6', fogD: 0.0045, wind: 0.35, rain: 0, snow: 0, snowCover: 0, wet: 0,   lightning: 0, rainbow: 0, hemiSky: '#c4d8ec' },
  overcast:      { label: '흐림',      photo: '02_overcast',      sun: 0.7, hemi: 1.6, turb: 10, ray: 2,   mie: 0.01,  dome: 1   , domeTop: '#8d969e', domeBot: '#c2c7cb', cover: 0.95, cloud: '#a9b0b6', fog: '#bfc5c9', fogD: 0.0065, wind: 0.35, rain: 0, snow: 0, snowCover: 0, wet: 0,   lightning: 0, rainbow: 0, hemiSky: '#c9cfd4' },
  light_rain:    { label: '약한 비',   photo: '03_light_rain',    sun: 0.45, hemi: 1.35, turb: 12, ray: 2,  mie: 0.012, dome: 1   , domeTop: '#6c7780', domeBot: '#a2abb2', cover: 1,    cloud: '#88929a', fog: '#a3acb3', fogD: 0.0105, wind: 0.45, rain: 1, snow: 0, snowCover: 0, wet: 0.55, lightning: 0, rainbow: 0, hemiSky: '#aab3ba' },
  heavy_rain:    { label: '강한 비',   photo: '04_heavy_rain',    sun: 0.25, hemi: 1.05, turb: 14, ray: 2,  mie: 0.015, dome: 1   , domeTop: '#4b545d', domeBot: '#7e8890', cover: 1,    cloud: '#626c75', fog: '#808a92', fogD: 0.018,  wind: 0.7,  rain: 2, snow: 0, snowCover: 0, wet: 0.85, lightning: 0, rainbow: 0, hemiSky: '#8c959c' },
  thunderstorm:  { label: '뇌우',      photo: '05_thunderstorm',  sun: 0.15, hemi: 0.8, turb: 16, ray: 2,   mie: 0.02,  dome: 1   , domeTop: '#2c333d', domeBot: '#59626d', cover: 1,    cloud: '#434b55', fog: '#5d6670', fogD: 0.016,  wind: 0.85, rain: 2, snow: 0, snowCover: 0, wet: 0.9,  lightning: 1, rainbow: 0, hemiSky: '#6c7580' },
  fog:           { label: '안개',      photo: '06_fog',           sun: 0.5, hemi: 1.5, turb: 10, ray: 2,   mie: 0.02,  dome: 1   , domeTop: '#c4c9cc', domeBot: '#dadddf', cover: 0,    cloud: '#d6d9db', fog: '#d3d7d9', fogD: 0.042,  wind: 0.08, rain: 0, snow: 0, snowCover: 0, wet: 0.2,  lightning: 0, rainbow: 0, hemiSky: '#d6dadc' },
  windy:         { label: '강풍',      photo: '07_windy',         sun: 2.8, hemi: 1.2, turb: 2.5, ray: 2.2, mie: 0.006, dome: 0.45, domeTop: '#3d73bd', domeBot: '#b0cde6', cover: 0.7,  cloud: '#f2f4f6', fog: '#cfd9e1', fogD: 0.005,  wind: 1.0,  rain: 0, snow: 0, snowCover: 0, wet: 0,    lightning: 0, rainbow: 0, hemiSky: '#c2d4e6' },
  snow:          { label: '눈',        photo: '08_snow',          sun: 0.6, hemi: 1.6, turb: 10, ray: 2,   mie: 0.012, dome: 1,    domeTop: '#a7b0b9', domeBot: '#d6dbe0', cover: 0.9,  cloud: '#c3c9cf', fog: '#d7dde3', fogD: 0.0125, wind: 0.2,  rain: 0, snow: 1, snowCover: 1, wet: 0,    lightning: 0, rainbow: 0, hemiSky: '#dfe5eb' },
  rainbow:       { label: '무지개',    photo: '09_rainbow',       sun: 2.8, hemi: 1.2, turb: 2.5, ray: 2, mie: 0.006, dome: 0.3,  domeTop: '#6f7d8a', domeBot: '#b8c2ca', cover: 0.55, cloud: '#e8ecef', fog: '#c8d3db', fogD: 0.0055, wind: 0.3,  rain: 0, snow: 0, snowCover: 0, wet: 0.35, lightning: 0, rainbow: 1, hemiSky: '#c0d2e2' },
};
export const WEATHER_KEYS = Object.keys(WEATHER);

const TIERS = {
  high:   { grass: 60000, leaf: 1.0,  shadow: 2048, dpr: 2,    rain: 6000, snow: 4000, radial: 1, cloudOct: 5 },
  medium: { grass: 26000, leaf: 0.75, shadow: 1024, dpr: 1.5,  rain: 3000, snow: 2200, radial: 1, cloudOct: 4 },
  low:    { grass: 9000,  leaf: 0.4,  shadow: 0,    dpr: 1,    rain: 1400, snow: 1000, radial: 0, cloudOct: 3 },
};
export const TIER_KEYS = Object.keys(TIERS);

const NUM_KEYS = ['sun', 'hemi', 'turb', 'ray', 'mie', 'dome', 'cover', 'fogD', 'wind', 'rain', 'snow', 'snowCover', 'wet', 'lightning', 'rainbow'];
const COL_KEYS = ['domeTop', 'domeBot', 'cloud', 'fog', 'hemiSky'];

function toParams(w) {
  const p = {};
  for (const k of NUM_KEYS) p[k] = w[k];
  for (const k of COL_KEYS) p[k] = C(w[k]);
  return p;
}

function mulberry32(seed) {
  return () => {
    seed |= 0; seed = (seed + 0x6D2B79F5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const easeInOut = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const easeOut = (t) => 1 - Math.pow(1 - t, 3);

// ---- 셰이더 덧붙이기: 바람·눈·젖음 -------------------------------------------
// 풀 바람 물결용 값 노이즈
const GLSL_NOISE = `
  float mHash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
  float mNoise(vec2 p) {
    vec2 i = floor(p), f = fract(p), u = f * f * (3.0 - 2.0 * f);
    return mix(mix(mHash(i), mHash(i + vec2(1.0, 0.0)), u.x), mix(mHash(i + vec2(0.0, 1.0)), mHash(i + vec2(1.0, 1.0)), u.x), u.y);
  }
`;

function patch(mat, U, kind) {
  mat.customProgramCacheKey = () => 'meadow-' + kind;
  mat.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, U);
    const grassVert = kind === 'grass' ? 'uniform vec2 uTreeXZ; varying vec3 vWPos; varying float vShade;\n' + GLSL_NOISE : '';
    sh.vertexShader = 'uniform float uTime; uniform float uWind; uniform vec3 uWindDir; uniform float uSnow; varying float vUp; varying float vH;\n' + grassVert + sh.vertexShader;
    let wind = '';
    if (kind === 'grass') {
      wind = `
        float h = position.y; vH = h;
        float ph = ip.x * 0.31 + ip.z * 0.17;
        // 바람 방향으로 흘러가는 노이즈 = 들판을 지나가는 돌풍 물결
        vec2 flow = uWindDir.xz * uTime * (1.2 + uWind * 3.0);
        float gust = smoothstep(0.2, 0.85, mNoise((ip.xz - flow) * 0.06) * 0.7 + mNoise((ip.xz - flow) * 0.21) * 0.3);
        float sway = (0.08 + uWind * (0.25 + 0.9 * gust)) * (0.75 + 0.25 * sin(uTime * 2.3 + ph));
        vec3 wOff = uWindDir * sway * h * h;
        transformed += transpose(wIM) * wOff * wInv * sc;
        transformed.y -= sway * sway * h * 0.35;
        transformed.y *= 1.0 - 0.65 * uSnow;
        // 나무 그늘 안에서는 역광 투과를 줄인다
        vShade = smoothstep(3.5, 9.0, distance(ip.xz, uTreeXZ)) * (0.35 + 0.65 * mHash(ip.xz * 1.37));`;
    } else if (kind === 'leaf') {
      wind = `
        vH = 1.0;
        float ph = ip.x * 1.7 + ip.y * 2.3 + ip.z * 1.1;
        float gust = 0.5 + 0.5 * sin(uTime * 0.9 - ip.x * 0.06 + sin(uTime * 0.3) * 2.0);
        float hk = clamp(ip.y / 12.0, 0.0, 1.0);
        vec3 wOff = uWindDir * (sin(uTime * 1.3 + ph) * 0.03 + uWind * (0.05 + 0.16 * gust) * (0.7 + 0.3 * sin(uTime * 3.1 + ph * 3.0))) * hk;
        wOff.y += sin(uTime * 1.7 + ph) * 0.015 * (0.4 + uWind);
        // 잎자루 끝(원점)은 가지에 붙어 있고 잎끝으로 갈수록 크게 흔들린다
        transformed += transpose(wIM) * wOff * wInv * sc * (0.15 + 1.3 * position.y);
        transformed.z += sin(uTime * (5.0 + uWind * 9.0) + ph * 7.0) * 0.10 * (0.15 + uWind) * position.y;`;
    } else {
      wind = 'vH = 1.0;';
    }
    sh.vertexShader = sh.vertexShader.replace('#include <begin_vertex>', `
      vec3 transformed = vec3(position);
      #ifdef USE_INSTANCING
        // 바람(월드) → 모델 좌표: 풀은 폭만 늘린 비균등 크기라 축마다 크기를 나눈다 (균등 크기면 예전 식과 같다)
        mat3 wIM = mat3(instanceMatrix); vec3 ip = (modelMatrix * instanceMatrix[3]).xyz; float sc = length(wIM[1]);
        vec3 wInv = 1.0 / vec3(dot(wIM[0], wIM[0]), dot(wIM[1], wIM[1]), dot(wIM[2], wIM[2]));
        vUp = normalize(mat3(modelMatrix) * (wIM * objectNormal)).y;
      #else
        mat3 wIM = mat3(1.0); vec3 ip = (modelMatrix * vec4(0.0, 0.0, 0.0, 1.0)).xyz; float sc = 1.0; vec3 wInv = vec3(1.0);
        vUp = normalize(mat3(modelMatrix) * objectNormal).y;
      #endif
      ${wind}`);
    if (kind === 'ground') {
      // 땅 무늬: 월드 좌표로 두 크기의 무늬를 겹쳐 되풀이가 눈에 띄지 않게 하고, 멀어지면 흐려 지글거림을 막는다
      sh.vertexShader = 'varying vec2 vGW;\n' + sh.vertexShader.replace('#include <project_vertex>', `#include <project_vertex>
        vGW = (modelMatrix * vec4(transformed, 1.0)).xz;`);
      sh.fragmentShader = 'uniform sampler2D uGroundTex; varying vec2 vGW;\n' + sh.fragmentShader.replace('#include <color_fragment>', `#include <color_fragment>
        vec3 gd = texture2D(uGroundTex, vGW * 0.23).rgb * texture2D(uGroundTex, vGW * 0.037 + 0.41).rgb * 4.0;
        diffuseColor.rgb *= mix(gd, vec3(1.0), smoothstep(40.0, 260.0, distance(vGW, cameraPosition.xz)) * 0.75 + 0.25 * uSnow);`);
    }
    if (kind === 'grass') {
      sh.vertexShader = sh.vertexShader.replace('#include <project_vertex>', `#include <project_vertex>
        #ifdef USE_INSTANCING
          vWPos = (modelMatrix * instanceMatrix * vec4(transformed, 1.0)).xyz;
        #else
          vWPos = (modelMatrix * vec4(transformed, 1.0)).xyz;
        #endif`);
      // 역광 투과: 해를 마주 보는 쪽에서 보면 풀잎 끝이 노랗게 비친다
      sh.fragmentShader = 'uniform vec3 uSunDir; uniform vec3 uSunCol; varying vec3 vWPos; varying float vShade;\n' + sh.fragmentShader.replace('#include <opaque_fragment>', `
        float back = pow(max(dot(normalize(vWPos - cameraPosition), uSunDir), 0.0), 4.0);
        outgoingLight += diffuseColor.rgb * uSunCol * vec3(1.15, 1.1, 0.55) * back * 0.32 * smoothstep(0.15, 1.0, vH) * vShade * (1.0 - uSnow);
        #include <opaque_fragment>`);
    }
    if (kind === 'leaf') {
      // 잎: 해를 등지고 보면 빛이 비쳐 연두색으로 밝아지고(투과), 앞면엔 약한 윤기(젖으면 더), 뒷면은 더 연하다
      sh.fragmentShader = 'uniform vec3 uSunDir; uniform vec3 uSunCol;\n' + sh.fragmentShader
        .replace('#include <color_fragment>', `#include <color_fragment>
        if (!gl_FrontFacing) diffuseColor.rgb = mix(diffuseColor.rgb, vec3(dot(diffuseColor.rgb, vec3(0.3, 0.59, 0.11))) * vec3(1.05, 1.1, 0.85), 0.3) * 1.15;`)
        .replace('#include <opaque_fragment>', `
        vec3 sunV = normalize((viewMatrix * vec4(uSunDir, 0.0)).xyz);
        vec3 viewV = normalize(vViewPosition);
        float back = pow(max(dot(-viewV, sunV), 0.0), 3.0);
        float thru = max(dot(-normal, sunV), 0.0);
        outgoingLight += diffuseColor.rgb * uSunCol * vec3(0.8, 1.05, 0.4) * (back * 0.3 + thru * 0.07) * (1.0 - uSnow);
        outgoingLight += uSunCol * pow(max(dot(normal, normalize(sunV + viewV)), 0.0), 28.0) * (0.05 + 0.2 * uWet) * (1.0 - uSnow);
        #include <opaque_fragment>`);
    }
    const snowExpr = {
      ground: 'uSnow',
      grass: 'uSnow * (0.55 + 0.4 * vH)',
      leaf: 'uSnow * (0.35 + 0.5 * smoothstep(0.05, 0.8, abs(vUp)))',
      bark: 'uSnow * 0.9 * smoothstep(0.25, 0.75, vUp)',
      rock: 'uSnow * smoothstep(0.15, 0.6, vUp)',
      far: 'uSnow * (0.25 + 0.55 * smoothstep(0.1, 0.8, vUp))',
    }[kind];
    const wetK = { ground: 0.38, grass: 0.32, leaf: 0.12, bark: 0.4, rock: 0.45, far: 0.15 }[kind];
    sh.fragmentShader = 'uniform float uSnow; uniform float uWet; varying float vUp; varying float vH;\n' + sh.fragmentShader.replace('#include <color_fragment>', `
      #include <color_fragment>
      diffuseColor.rgb *= 1.0 - ${wetK.toFixed(2)} * uWet;
      diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.88, 0.91, 0.95), clamp(${snowExpr}, 0.0, 1.0));`);
  };
  return mat;
}

// ---- 모양 만들기 ----------------------------------------------------------------
// 잎 한 장: 잎 텍스처(가로:세로 1:2)를 붙이는 판. 원점 = 잎자루 끝(가지에 붙는 점), +y = 잎끝, +z = 잎 앞면.
// 잎맥을 따라 살짝 V자로 접히고 끝으로 갈수록 아래로 처진다. 잎 모양은 텍스처의 투명도로 자른다.
function leafGeometry() {
  const g = new THREE.PlaneGeometry(0.5, 1, 2, 2);
  g.translate(0, 0.5, 0);
  const p = g.attributes.position;
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i), y = p.getY(i);
    p.setZ(i, Math.abs(x) * 0.5 * M.smoothstep(y, 0.1, 0.35) - 0.14 * y * y);
  }
  g.computeVertexNormals();
  return g;
}

// 날아와 앉는 내 잎: 더 촘촘한 판(8×16)에 가장자리 물결. 비행 중에는 heroShape로 휘고 오므린다.
function heroLeafGeometry() {
  const g = new THREE.PlaneGeometry(0.5, 1, 8, 16);
  g.translate(0, 0.5, 0);
  const p = g.attributes.position, base = new Float32Array(p.count);
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i), y = p.getY(i), ax = Math.abs(x) / 0.25;
    base[i] = Math.abs(x) * 0.5 * M.smoothstep(y, 0.1, 0.35) - 0.14 * y * y
      + 0.012 * Math.sin(y * 31 + Math.sign(x) * 1.7) * M.smoothstep(ax, 0.25, 0.6) * M.smoothstep(y, 0.15, 0.3);
    p.setZ(i, base[i]);
  }
  g.userData.baseZ = base;
  g.computeVertexNormals();
  return g;
}
// bend: 잎끝이 앞(+)·뒤(-)로 휨, cup: 잎 양옆이 오므라듦
function heroShape(g, bend, cup) {
  const p = g.attributes.position, base = g.userData.baseZ;
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i), y = p.getY(i);
    p.setZ(i, base[i] + bend * y * y + cup * x * x * 4 * y);
  }
  p.needsUpdate = true;
  g.computeVertexNormals();
}

// 잎 텍스처: 위가 잎끝, 아래 10%가 잎자루. 보통 잎은 밝은 중간톤이라 잎마다 다른 인스턴스 색이 곱해진다.
// 잎맥은 밝게, 가장자리는 어둡게, 가장자리에 잔 톱니. 같은 잎맥으로 요철(노멀) 지도도 만든다.
// hero(내 잎): 2배 해상도, 실제 초록으로 칠하고 곁맥 사이 그물맥과 밝은 테두리까지 그린다.
function leafTextures(hero = false) {
  const sc = hero ? 2 : 1, W = 256 * sc, H = 512 * sc, PET = 0.1;
  const r = mulberry32(hero ? 23 : 17);
  const canvas = () => { const c = document.createElement('canvas'); c.width = W; c.height = H; return c; };
  const cc = canvas(), hc = canvas();
  const x = cc.getContext('2d'), hx = hc.getContext('2d', { willReadFrequently: true });
  const cx = W / 2, by = H * (1 - PET), L = by - H * 0.015;
  const half = (t) => { // t: 0 잎밑 → 1 잎끝, 달걀꼴에 끝이 뾰족
    const w = Math.pow(Math.sin(Math.PI * Math.pow(t, 0.75)), 0.85) * (1 - 0.25 * t);
    return W * 0.33 * w * (t > 0.05 ? 1 - 0.05 * Math.abs(Math.sin(t * 44)) : 1);
  };
  const outline = (ctx) => {
    ctx.beginPath(); ctx.moveTo(cx, by);
    for (let i = 1; i <= 90 * sc; i++) { const t = i / (90 * sc); ctx.lineTo(cx + half(t), by - t * L); }
    for (let i = 90 * sc - 1; i >= 0; i--) { const t = i / (90 * sc); ctx.lineTo(cx - half(t), by - t * L); }
    ctx.closePath();
  };
  // 그물맥(내 잎만): 잎 안쪽의 짧은 선 조각들. 색과 요철 지도에 같은 선을 쓴다.
  const net = [];
  if (hero) {
    while (net.length < 1400) {
      const t = 0.04 + r() * 0.92, w = half(t) * 0.92, px = cx + (r() * 2 - 1) * w, py = by - t * L;
      const a = r() * Math.PI, l = (5 + r() * 9) * sc * 0.6;
      net.push([px, py, px + Math.cos(a) * l, py + Math.sin(a) * l]);
    }
  }
  // 잎맥: 가운데 굵은 맥 + 양쪽으로 잎끝을 향해 휘는 곁맥
  const veins = (ctx, mid, side, style, netStyle) => {
    ctx.strokeStyle = style; ctx.lineCap = 'round';
    for (let i = 0; i < 6; i++) { // 가운데 맥은 끝으로 갈수록 가늘게
      ctx.lineWidth = mid * sc * (1 - i / 7);
      ctx.beginPath(); ctx.moveTo(cx, by - L * i / 6 + 1); ctx.lineTo(cx, by - L * (i + 1) / 6 * 0.97); ctx.stroke();
    }
    for (let k = 0; k < 9; k++) {
      const t0 = 0.07 + k * 0.095, t1 = Math.min(0.97, t0 + 0.15 + k * 0.004);
      for (const s of [-1, 1]) {
        const j = Math.sin(k * 12.9 + s * 3.1) * 0.01; // 색과 요철 지도에서 같은 자리
        ctx.lineWidth = side * sc * (1 - k * 0.06);
        ctx.beginPath();
        ctx.moveTo(cx, by - (t0 + j) * L);
        ctx.quadraticCurveTo(cx + s * half(t0) * 0.5, by - (t0 + 0.04 + j) * L, cx + s * half(t1) * 0.9, by - (t1 + j) * L);
        ctx.stroke();
      }
    }
    if (net.length) {
      ctx.strokeStyle = netStyle; ctx.lineWidth = 0.8 * sc;
      ctx.beginPath();
      for (const [a, b, c2, d2] of net) { ctx.moveTo(a, b); ctx.lineTo(c2, d2); }
      ctx.stroke();
    }
  };
  // 색
  x.save(); outline(x); x.clip();
  const g = x.createLinearGradient(0, by, 0, by - L);
  if (hero) { g.addColorStop(0, '#79c23f'); g.addColorStop(0.45, '#64b032'); g.addColorStop(1, '#4e962a'); } else { g.addColorStop(0, '#e2ebd2'); g.addColorStop(0.5, '#d6e3c8'); g.addColorStop(1, '#c9d8bb'); }
  x.fillStyle = g; x.fillRect(0, 0, W, H);
  if (hero) { // 가운데 맥 둘레는 밝고 가장자리 쪽은 짙게
    const side = x.createLinearGradient(cx - W * 0.33, 0, cx + W * 0.33, 0);
    side.addColorStop(0, 'rgba(20,60,10,0.28)'); side.addColorStop(0.5, 'rgba(230,255,170,0.14)'); side.addColorStop(1, 'rgba(20,60,10,0.28)');
    x.fillStyle = side; x.fillRect(0, 0, W, H);
  }
  for (let i = 0; i < 260 * sc; i++) { // 얼룩
    x.fillStyle = r() < 0.5 ? 'rgba(255,255,225,0.07)' : 'rgba(60,80,30,0.07)';
    x.beginPath(); x.arc(r() * W, r() * H, (3 + r() * 12) * sc, 0, Math.PI * 2); x.fill();
  }
  outline(x); x.lineWidth = 16 * sc; x.strokeStyle = hero ? 'rgba(25,60,12,0.4)' : 'rgba(60,80,35,0.28)'; x.stroke(); // 가장자리 어둡게
  veins(x, 5, 2.2, hero ? 'rgba(220,245,165,0.85)' : 'rgba(250,250,210,0.75)', 'rgba(205,240,150,0.22)');
  if (hero) { outline(x); x.lineWidth = 2.4 * sc; x.strokeStyle = 'rgba(215,240,160,0.45)'; x.stroke(); } // 얇고 밝은 잎 테두리
  x.restore();
  // 잎자루
  x.fillStyle = hero ? '#8fb04c' : '#cfc58f';
  // 멀리서도(밉맵) 투명 처리에 사라지지 않게 넉넉히 굵게
  x.beginPath(); x.moveTo(cx - 7 * sc, H); x.lineTo(cx - 4 * sc, by + 4 * sc); x.lineTo(cx + 4 * sc, by + 4 * sc); x.lineTo(cx + 7 * sc, H); x.closePath(); x.fill();
  // 요철: 잎맥은 살짝 파인 홈
  hx.fillStyle = '#808080'; hx.fillRect(0, 0, W, H);
  hx.filter = `blur(${1.2 * sc}px)`;
  veins(hx, 6, 2.8, '#4a4a4a', '#6c6c6c');
  hx.filter = 'none';
  const src = hx.getImageData(0, 0, W, H).data, out = hx.createImageData(W, H), d = out.data;
  const hAt = (px, py) => src[(Math.min(H - 1, Math.max(0, py)) * W + Math.min(W - 1, Math.max(0, px))) * 4] / 255;
  const k = 3 * sc;
  for (let py = 0; py < H; py++) {
    for (let px = 0; px < W; px++) {
      // 캔버스 y는 아래로, 텍스처 v는 위로 → v 방향 기울기는 위-아래
      const nx = -(hAt(px + 1, py) - hAt(px - 1, py)) * k, ny = -(hAt(px, py - 1) - hAt(px, py + 1)) * k;
      const l = Math.hypot(nx, ny, 1), o = (py * W + px) * 4;
      d[o] = (nx / l * 0.5 + 0.5) * 255; d[o + 1] = (ny / l * 0.5 + 0.5) * 255; d[o + 2] = (1 / l * 0.5 + 0.5) * 255; d[o + 3] = 255;
    }
  }
  hx.putImageData(out, 0, 0);
  const map = new THREE.CanvasTexture(cc);
  map.colorSpace = THREE.SRGBColorSpace;
  const normal = new THREE.CanvasTexture(hc);
  return { map, normal };
}

// 풀잎: 앞(+z)으로 살짝 휜 띠, 끝은 뾰족. 법선을 폭 방향 바깥으로 기울여 둥근 잎처럼 보이게 하되
// 땅과 빛이 어긋나지 않도록 위쪽 성분을 크게 둔다. 뿌리 쪽은 어둡게(그늘).
function bladeGeometry() {
  const seg = 5, pos = [], col = [], nor = [], idx = [];
  const n = new THREE.Vector3();
  const normal = (side, t) => n.set(side * 0.5, -0.36 * t, 1).normalize().add(new THREE.Vector3(0, 1.1, 0)).normalize();
  for (let i = 0; i <= seg; i++) {
    const t = i / seg, w = 0.05 * (1 - Math.pow(t, 1.4) * 0.85), z = 0.18 * t * t;
    const c = M.lerp(0.24, 1.05, Math.pow(t, 0.8));
    if (i < seg) {
      pos.push(-w, t, z, w, t, z);
      col.push(c * 0.95, c, c * 0.85, c * 0.95, c, c * 0.85);
      normal(-1, t); nor.push(n.x, n.y, n.z);
      normal(1, t); nor.push(n.x, n.y, n.z);
    } else {
      pos.push(0, 1, z);
      col.push(c * 0.95, c, c * 0.85);
      normal(0, t); nor.push(n.x, n.y, n.z);
    }
  }
  for (let i = 0; i < seg - 1; i++) {
    const a = i * 2;
    idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2);
  }
  const last = (seg - 1) * 2;
  idx.push(last, last + 1, last + 2);
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
  g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3));
  g.setIndex(idx);
  return g;
}

// 나무껍질: 세로로 길게 굽이치는 골(어두움)과 그 사이 껍질 판(밝음), 판을 가로지르는 잔금.
// 높이 지도 하나로 색과 노멀맵을 함께 만들고, 가로·세로 끝이 이어지게(반복 무늬) 그린다.
function barkTexture() {
  const W = 256, H = 512;
  const r = mulberry32(7);
  const hc = document.createElement('canvas');
  hc.width = W; hc.height = H;
  const hx = hc.getContext('2d', { willReadFrequently: true });
  hx.fillStyle = '#a0a0a0'; hx.fillRect(0, 0, W, H);
  // 가장자리를 넘는 선은 반대편에도 그려 이음매가 없게
  const wrapped = (draw) => { for (const ox of [-W, 0, W]) for (const oy of [-H, 0, H]) { hx.save(); hx.translate(ox, oy); draw(); hx.restore(); } };
  hx.lineCap = 'round'; hx.lineJoin = 'round';
  // 껍질 판의 밝은 결
  for (let i = 0; i < 260; i++) {
    const x0 = r() * W, y0 = r() * H, l = 20 + r() * 70, w = 2 + r() * 5, v = 150 + Math.floor(r() * 70);
    wrapped(() => { hx.fillStyle = `rgba(${v},${v},${v},0.35)`; hx.fillRect(x0, y0, w, l); });
  }
  // 굵은 골: 세로로 굽이치며 위아래가 이어진다(주기 H)
  for (let i = 0; i < 18; i++) {
    const x0 = (i + r() * 0.7) / 18 * W, ph = r() * Math.PI * 2, f = 1 + (i % 3), amp = 4 + r() * 8, w = 4 + r() * 6, a = 0.7 + r() * 0.3;
    const pts = [];
    for (let y = 0; y <= H; y += 8) pts.push([x0 + Math.sin(y / H * Math.PI * 2 * f + ph) * amp + Math.sin(y / H * Math.PI * 2 * (f + 2) + ph * 2) * amp * 0.4, y]);
    wrapped(() => {
      hx.strokeStyle = `rgba(25,25,25,${a})`; hx.lineWidth = w;
      hx.beginPath(); pts.forEach(([px, py], k) => (k ? hx.lineTo(px, py) : hx.moveTo(px, py))); hx.stroke();
    });
  }
  // 판을 비스듬히 가르는 잔금
  for (let i = 0; i < 240; i++) {
    const x0 = r() * W, y0 = r() * H, dx = (r() - 0.5) * 30, dy = 6 + r() * 30, w = 1.5 + r() * 2.5;
    wrapped(() => { hx.strokeStyle = 'rgba(40,40,40,0.55)'; hx.lineWidth = w; hx.beginPath(); hx.moveTo(x0, y0); hx.lineTo(x0 + dx, y0 + dy); hx.stroke(); });
  }
  // 살짝 흐리게 해 골 가장자리를 둥글린다
  const tmp = document.createElement('canvas'); tmp.width = W; tmp.height = H;
  const tx = tmp.getContext('2d');
  tx.filter = 'blur(1.6px)';
  for (const ox of [-W, 0, W]) for (const oy of [-H, 0, H]) tx.drawImage(hc, ox, oy);
  hx.clearRect(0, 0, W, H); hx.drawImage(tmp, 0, 0);
  const src = hx.getImageData(0, 0, W, H).data;
  const hAt = (px, py) => src[(((py % H) + H) % H * W + ((px % W) + W) % W) * 4] / 255;
  // 색: 골은 짙은 밤색, 판은 회갈색. 큰 얼룩으로 밝고 어두운 자리를 섞는다.
  const cc = document.createElement('canvas'); cc.width = W; cc.height = H;
  const cx = cc.getContext('2d');
  const col = cx.createImageData(W, H), c = col.data;
  const nc = document.createElement('canvas'); nc.width = W; nc.height = H;
  const nx2 = nc.getContext('2d');
  const nor = nx2.createImageData(W, H), n = nor.data;
  const K = 6;
  for (let py = 0; py < H; py++) {
    for (let px = 0; px < W; px++) {
      const h = hAt(px, py), o = (py * W + px) * 4;
      const t = M.smoothstep(h, 0.22, 0.7);
      const blot = 0.92 + 0.08 * Math.sin(px / W * Math.PI * 4 + Math.sin(py / H * Math.PI * 6) * 1.5) * Math.sin(py / H * Math.PI * 4);
      c[o] = (44 + 96 * t) * blot; c[o + 1] = (37 + 89 * t) * blot; c[o + 2] = (31 + 77 * t) * blot; c[o + 3] = 255;
      const gx = -(hAt(px + 1, py) - hAt(px - 1, py)) * K, gy = -(hAt(px, py - 1) - hAt(px, py + 1)) * K;
      const l = Math.hypot(gx, gy, 1);
      n[o] = (gx / l * 0.5 + 0.5) * 255; n[o + 1] = (gy / l * 0.5 + 0.5) * 255; n[o + 2] = (1 / l * 0.5 + 0.5) * 255; n[o + 3] = 255;
    }
  }
  cx.putImageData(col, 0, 0);
  nx2.putImageData(nor, 0, 0);
  const map = new THREE.CanvasTexture(cc), normal = new THREE.CanvasTexture(nc);
  for (const t of [map, normal]) t.wrapS = t.wrapT = THREE.RepeatWrapping;
  map.colorSpace = THREE.SRGBColorSpace;
  return { map, normal };
}

// 뭉게구름 한 덩이: 바닥은 평평하고 위로 부푼 모양. 아래쪽을 회청색으로 구워 두고(날씨 구름 색과 곱해진다),
// 작은 구멍으로 가장자리와 속을 깎아 솜털처럼 만든다.
function cloudTexture(seed) {
  const W = 512, H = 256, c = document.createElement('canvas');
  c.width = W; c.height = H;
  const x = c.getContext('2d');
  const r = mulberry32(seed);
  const base = H * 0.8;
  const blob = (cx, cy, rad, stops) => {
    const g = x.createRadialGradient(cx, cy, 0, cx, cy, rad);
    for (const [k, col] of stops) g.addColorStop(k, col);
    x.fillStyle = g;
    x.beginPath(); x.arc(cx, cy, rad, 0, Math.PI * 2); x.fill();
  };
  // 가운데가 높고 양 끝이 낮은 봉우리 몇 개
  const lobes = 2 + Math.floor(r() * 3), ph = r() * 6;
  for (let i = 0; i < 80; i++) {
    const u = r();
    const hump = Math.sin(u * Math.PI) * (0.7 + 0.3 * Math.sin(u * Math.PI * lobes * 2 + ph));
    const rad = (12 + r() * 30) * (0.55 + 0.65 * hump);
    const cx = W * (0.1 + 0.8 * u), cy = base - rad * 0.5 - r() * hump * H * 0.45;
    const a = 0.55 + r() * 0.4;
    blob(cx, cy, rad, [[0, `rgba(255,255,255,${a})`], [0.6, `rgba(255,255,255,${a * 0.7})`], [1, 'rgba(255,255,255,0)']]);
  }
  x.globalCompositeOperation = 'destination-out';
  for (let i = 0; i < 180; i++) {
    const rad = 3 + r() * 10;
    blob(r() * W, r() * H, rad, [[0, 'rgba(0,0,0,0.32)'], [1, 'rgba(0,0,0,0)']]);
  }
  // 바닥을 부드럽게 잘라 평평하게
  const cut = x.createLinearGradient(0, base - 8, 0, base + 12);
  cut.addColorStop(0, 'rgba(0,0,0,0)'); cut.addColorStop(1, 'rgba(0,0,0,1)');
  x.fillStyle = cut; x.fillRect(0, base - 8, W, H - base + 8);
  // 명암: 위는 흰색, 아래로 갈수록 회청색 (구름 모양 안에만 칠한다)
  x.globalCompositeOperation = 'source-atop';
  const sh = x.createLinearGradient(0, base - H * 0.62, 0, base);
  sh.addColorStop(0, '#ffffff'); sh.addColorStop(0.5, '#eef1f5'); sh.addColorStop(1, '#a4aebd');
  x.fillStyle = sh; x.fillRect(0, 0, W, H);
  x.globalCompositeOperation = 'source-over';
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

// 가지 하나를 이음매 없는 관으로 만든다. 중심선(곡선)을 따라 고리를 놓고 반지름을 매끈하게 줄이며, 끝은 짧게 오므려 닫는다.
// rAt(u, h, off): u는 0→1 진행, h는 시작부터 길이, off는 둘레 방향 단위 벡터. flatY: 단면 세로 납작함(뿌리).
// 법선은 실제 표면(판뿌리 불룩함 포함)에서 계산하고, 둘레 끝과 처음은 같은 법선을 쓴다.
const TUBE_X = new THREE.Vector3(1, 0, 0), TUBE_Y = new THREE.Vector3(0, 1, 0);
function tubeGeometry(points, rings, radial, rAt, { flatY = 1, uSpan = 1, tileH = 2, cap = true } = {}) {
  const curve = new THREE.CatmullRomCurve3(points, false, 'centripetal');
  const L = curve.getLength();
  const P = [], C = [], T = [], V = [];
  const N = new THREE.Vector3(), q = new THREE.Quaternion();
  let prev = null, endR = 0;
  for (let i = 0; i < rings; i++) {
    const u = i / (rings - 1);
    const c = curve.getPointAt(u), t = curve.getTangentAt(u).normalize();
    if (!prev) N.crossVectors(t, Math.abs(t.y) > 0.9 ? TUBE_X : TUBE_Y).normalize();
    else { q.setFromUnitVectors(prev, t); N.applyQuaternion(q).normalize(); }
    prev = t;
    const B = new THREE.Vector3().crossVectors(t, N);
    const row = [];
    for (let j = 0; j <= radial; j++) {
      const a = (j % radial) / radial * Math.PI * 2;
      const off = N.clone().multiplyScalar(Math.cos(a)).addScaledVector(B, Math.sin(a));
      const rr = rAt(u, u * L, off);
      if (i === rings - 1) endR = Math.max(endR, rr);
      off.y *= flatY;
      row.push(c.clone().addScaledVector(off, rr));
    }
    P.push(row); C.push(c); T.push(t); V.push(u * L / tileH);
  }
  // 끝을 오므려 닫는 꼭짓점 줄(cap=false면 열어 둔다: 그루터기처럼 따로 뚜껑을 덮을 때)
  if (cap) {
    const tipP = C[rings - 1].clone().addScaledVector(T[rings - 1], endR * 0.9);
    P.push(new Array(radial + 1).fill(tipP)); C.push(tipP); T.push(T[rings - 1]); V.push(V[rings - 1] + endR * 0.9 / tileH);
  }
  const R = P.length, cols = radial + 1, lastRing = cap ? R - 2 : R - 1;
  const pos = new Float32Array(R * cols * 3), nrm = new Float32Array(R * cols * 3), uv = new Float32Array(R * cols * 2);
  const a = new THREE.Vector3(), b = new THREE.Vector3(), nn = new THREE.Vector3();
  for (let i = 0; i < R; i++) {
    for (let j = 0; j < cols; j++) {
      const k = i * cols + j, p = P[i][j];
      pos.set([p.x, p.y, p.z], k * 3);
      if (cap && i === R - 1) nn.copy(T[i]);
      else {
        const jm = j === 0 ? radial - 1 : j - 1, jp = j === radial ? 1 : j + 1;
        a.subVectors(P[i][jp], P[i][jm]);
        b.subVectors(P[Math.min(i + 1, lastRing)][j], P[Math.max(i - 1, 0)][j]);
        nn.crossVectors(a, b);
        if (nn.lengthSq() < 1e-12) nn.subVectors(p, C[i]);
        nn.normalize();
        if (nn.dot(b.subVectors(p, C[i])) < 0) nn.negate();
      }
      nrm.set([nn.x, nn.y, nn.z], k * 3);
      uv.set([j / radial * uSpan, V[i]], k * 2);
    }
  }
  const idx = [];
  for (let i = 0; i < R - 1; i++) {
    for (let j = 0; j < radial; j++) {
      const k = i * cols + j, kn = k + cols;
      idx.push(k, k + 1, kn, k + 1, kn + 1, kn);
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  g.setAttribute('normal', new THREE.BufferAttribute(nrm, 3));
  g.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
  g.setIndex(idx);
  return g;
}

// 땅 무늬(곱하는 값, 0.5 = 그대로): 흙이 비치는 자리, 짙은 풀 그늘, 밝고 어두운 풀 조각, 잔돌. 끝이 이어지는 반복 무늬.
function groundTexture() {
  const S = 256, r = mulberry32(11);
  const c = document.createElement('canvas');
  c.width = c.height = S;
  const x = c.getContext('2d');
  x.fillStyle = 'rgb(128,128,128)'; x.fillRect(0, 0, S, S);
  const wrapped = (draw) => { for (const ox of [-S, 0, S]) for (const oy of [-S, 0, S]) { x.save(); x.translate(ox, oy); draw(); x.restore(); } };
  const blob = (px, py, rad, rgb, a) => wrapped(() => {
    const g = x.createRadialGradient(px, py, 0, px, py, rad);
    g.addColorStop(0, `rgba(${rgb},${a})`); g.addColorStop(1, `rgba(${rgb},0)`);
    x.fillStyle = g; x.fillRect(px - rad, py - rad, rad * 2, rad * 2);
  });
  for (let i = 0; i < 26; i++) blob(r() * S, r() * S, 14 + r() * 34, '158,122,86', 0.5); // 흙
  for (let i = 0; i < 30; i++) blob(r() * S, r() * S, 10 + r() * 30, '92,108,74', 0.4); // 짙은 풀 그늘
  x.lineCap = 'round';
  for (let i = 0; i < 1400; i++) { // 풀 조각
    const px = r() * S, py = r() * S, a = r() * Math.PI, l = 2 + r() * 6, light = r() < 0.55;
    wrapped(() => {
      x.strokeStyle = light ? 'rgba(150,172,112,0.55)' : 'rgba(82,98,62,0.5)'; x.lineWidth = 1 + r() * 0.8;
      x.beginPath(); x.moveTo(px, py); x.lineTo(px + Math.cos(a) * l, py + Math.sin(a) * l); x.stroke();
    });
  }
  for (let i = 0; i < 70; i++) { // 잔돌
    const px = r() * S, py = r() * S, w = 1 + r() * 2.2;
    wrapped(() => { x.fillStyle = 'rgba(176,170,156,0.7)'; x.beginPath(); x.ellipse(px, py, w, w * 0.7, r() * 3, 0, Math.PI * 2); x.fill(); });
  }
  const t = new THREE.CanvasTexture(c);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.anisotropy = 4;
  return t;
}

// 바위: 노이즈로 울퉁불퉁한 공을 눌러 땅에 반쯤 묻는다. 위쪽엔 이끼, 아래쪽은 흙물 든 짙은 색.
function rockGeometry(seed, noise) {
  let g = new THREE.IcosahedronGeometry(1, 3);
  g.deleteAttribute('normal'); g.deleteAttribute('uv');
  g = mergeVertices(g);
  const p = g.attributes.position, v = new THREE.Vector3();
  for (let i = 0; i < p.count; i++) {
    v.fromBufferAttribute(p, i);
    // 큰 덩어리 + 각진 결(접힌 노이즈) + 잔 요철
    const n = noise.noise(v.x * 1.2 + seed, v.y * 1.2, v.z * 1.2) * 0.34
      - Math.abs(noise.noise(v.x * 2.6, v.y * 2.6 + seed, v.z * 2.6)) * 0.22 + noise.noise(v.x * 7, v.y * 7, v.z * 7 + seed) * 0.04;
    v.multiplyScalar(1 + n);
    v.y *= 0.6;
    if (v.y < -0.1) v.y = -0.1 + (v.y + 0.1) * 0.35; // 바닥은 평평하게(땅에 묻힘)
    p.setXYZ(i, v.x, v.y, v.z);
  }
  g.computeVertexNormals();
  const nr = g.attributes.normal, col = [], c = new THREE.Color(), moss = new THREE.Color(0.3, 0.38, 0.17), dirt = new THREE.Color(0.24, 0.21, 0.17);
  for (let i = 0; i < p.count; i++) {
    v.fromBufferAttribute(p, i);
    const k = noise.noise(v.x * 4 + seed, v.y * 4, v.z * 4);
    c.setRGB(0.5 + k * 0.1, 0.49 + k * 0.1, 0.47 + k * 0.09);
    c.lerp(moss, M.smoothstep(nr.getY(i) + noise.noise(v.x * 2.1, v.z * 2.1, seed) * 0.6, 0.7, 1.0) * 0.6);
    c.lerp(dirt, M.smoothstep(-v.y, -0.15, 0.05) * 0.6);
    col.push(c.r, c.g, c.b);
  }
  g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
  return g;
}

// 그루터기 윗면: 나이테와 갈라진 금
function stumpTopTexture() {
  const S = 128, r = mulberry32(5);
  const c = document.createElement('canvas');
  c.width = c.height = S;
  const x = c.getContext('2d');
  x.fillStyle = '#a8865e'; x.fillRect(0, 0, S, S);
  for (let i = 30; i > 0; i--) {
    x.strokeStyle = i % 2 ? 'rgba(110,78,48,0.55)' : 'rgba(190,160,118,0.35)'; x.lineWidth = 1 + r();
    x.beginPath();
    for (let a = 0; a <= 64; a++) {
      const t = a / 64 * Math.PI * 2, rr = i * 2.1 * (1 + Math.sin(t * 3 + i) * 0.03);
      x.lineTo(64 + Math.cos(t) * rr, 64 + Math.sin(t) * rr);
    }
    x.stroke();
  }
  x.strokeStyle = 'rgba(55,38,24,0.8)'; x.lineWidth = 1.5;
  for (let i = 0; i < 5; i++) { const a = r() * 6.28; x.beginPath(); x.moveTo(64 + Math.cos(a) * 8, 64 + Math.sin(a) * 8); x.lineTo(64 + Math.cos(a + 0.1) * 60, 64 + Math.sin(a + 0.1) * 60); x.stroke(); }
  x.strokeStyle = '#4a3420'; x.lineWidth = 6; x.beginPath(); x.arc(64, 64, 61, 0, Math.PI * 2); x.stroke(); // 껍질 테
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

// 들꽃 판(가로:세로 1:2) 네 가지를 한 그림에: 데이지, 미나리아재비, 토끼풀꽃, 초롱꽃. 줄기와 잎을 함께 그린다.
function flowerTexture() {
  const W = 256, H = 128, r = mulberry32(19);
  const c = document.createElement('canvas');
  c.width = W; c.height = H;
  const x = c.getContext('2d');
  x.lineCap = 'round';
  const stem = (cx, top) => {
    x.strokeStyle = '#4f7a2a'; x.lineWidth = 2.6;
    x.beginPath(); x.moveTo(cx, H); x.quadraticCurveTo(cx + 3, (H + top) / 2, cx, top); x.stroke();
    x.fillStyle = '#5c8a31';
    for (const s of [-1, 1]) { x.beginPath(); x.ellipse(cx + s * 7, H - 30 - s * 8, 8, 3, s * 0.6, 0, Math.PI * 2); x.fill(); }
  };
  const petals = (cx, cy, n, len, w, fill) => {
    x.fillStyle = fill;
    for (let i = 0; i < n; i++) { const a = i / n * Math.PI * 2; x.beginPath(); x.ellipse(cx + Math.cos(a) * len * 0.55, cy + Math.sin(a) * len * 0.45, len * 0.55, w, a, 0, Math.PI * 2); x.fill(); }
  };
  // 0 데이지
  stem(32, 28); petals(32, 26, 13, 15, 3.4, '#f7f6ef'); x.fillStyle = '#e8b51e'; x.beginPath(); x.arc(32, 26, 5, 0, Math.PI * 2); x.fill();
  // 1 미나리아재비(노랑)
  stem(96, 34); petals(96, 32, 5, 12, 6, '#f4cc1d'); x.fillStyle = '#d99a12'; x.beginPath(); x.arc(96, 32, 3.5, 0, Math.PI * 2); x.fill();
  // 2 토끼풀꽃(분홍빛 흰 공)
  stem(160, 36);
  for (let i = 0; i < 40; i++) { const a = r() * 6.28, d = r() * 10; x.fillStyle = r() < 0.5 ? '#f1e7ef' : '#e2bcd3'; x.beginPath(); x.ellipse(160 + Math.cos(a) * d, 30 + Math.sin(a) * d * 0.8, 3, 1.6, a, 0, Math.PI * 2); x.fill(); }
  // 3 초롱꽃(보라, 고개 숙인 종 셋)
  stem(224, 22);
  x.fillStyle = '#7a62c4';
  for (const [dx, dy] of [[-9, 30], [7, 24], [-2, 44]]) { x.beginPath(); x.moveTo(224 + dx - 5, 18 + dy); x.quadraticCurveTo(224 + dx, 4 + dy, 224 + dx + 5, 18 + dy); x.lineTo(224 + dx + 6, 22 + dy); x.lineTo(224 + dx - 6, 22 + dy); x.closePath(); x.fill(); }
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

// 먼 나무: 둥근 잎 덩어리 두세 개 + 짧은 줄기. 안개 속 실루엣이라 면이 적어도 된다.
function farTreeGeometry() {
  const parts = [];
  const paint = (g, rgb) => {
    g = g.index ? g.toNonIndexed() : g;
    g.deleteAttribute('uv');
    const n = g.attributes.position.count, col = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) col.set(rgb, i * 3);
    g.setAttribute('color', new THREE.BufferAttribute(col, 3));
    return g;
  };
  const trunk = new THREE.CylinderGeometry(0.1, 0.16, 1.4, 5);
  trunk.translate(0, 0.7, 0);
  parts.push(paint(trunk, [0.24, 0.19, 0.14]));
  for (const [ox, oy, oz, s] of [[0, 1.9, 0, 1], [0.6, 1.55, 0.15, 0.72]]) {
    const b = new THREE.IcosahedronGeometry(s, 1);
    b.scale(1, 0.9, 1); b.translate(ox, oy, oz);
    parts.push(paint(b, [0.22, 0.3, 0.16]));
  }
  const g = mergeGeometries(parts);
  g.computeVertexNormals();
  return g;
}

// 나무: 가지를 재귀로 뻗는다 (같은 씨앗이면 같은 나무). 잎은 장면에서 가지 끝·잔가지 자리에 따로 단다.
function buildTree(seed, radialHigh) {
  const rand = mulberry32(seed);
  const branches = [], tips = [], twigs = [];
  const MAX = 5;
  const Y = new THREE.Vector3(0, 1, 0);
  const rv = () => new THREE.Vector3(rand() - 0.5, rand() - 0.5, rand() - 0.5);

  // 뼈대(가지 위치·방향·굵기)는 예전과 같은 난수 순서로 만든다 → 나무 모양은 그대로, 겉모습만 바뀐다
  function grow(start, dir, len, r0, depth, parentR = 0) {
    const nSeg = depth < 2 ? 4 : 3;
    const r1 = r0 * 0.6;
    const pts = [start.clone()];
    let p = start.clone();
    const d = dir.clone();
    for (let i = 0; i < nSeg; i++) {
      d.addScaledVector(rv(), 0.22 * (depth + 1) / 3);
      d.y += depth === 0 ? 0.04 : depth < 3 ? -0.035 : 0.05;
      d.normalize();
      const q = p.clone().addScaledVector(d, len / nSeg);
      p = q; pts.push(q.clone());
      if (depth >= 2) twigs.push({ pos: q.clone(), dir: d.clone(), depth });
    }
    branches.push({ pts, r0, r1, depth, parentR, nSeg });
    if (depth >= MAX || r1 < 0.035) { tips.push({ pos: p.clone(), dir: d.clone(), depth, r: r1 }); return; }
    const kids = depth === 0 ? 5 : (depth < 3 ? 3 : 2) + (rand() < 0.45 ? 1 : 0);
    const u = new THREE.Vector3().crossVectors(d, Math.abs(d.y) > 0.9 ? new THREE.Vector3(1, 0, 0) : Y).normalize();
    const v = new THREE.Vector3().crossVectors(d, u).normalize();
    for (let k = 0; k < kids; k++) {
      const t = depth === 0 ? 0.5 + 0.5 * (k + 1) / kids : 0.35 + 0.65 * rand();
      const fi = t * nSeg, i0 = Math.min(nSeg - 1, Math.floor(fi));
      const s = pts[i0].clone().lerp(pts[i0 + 1], fi - i0);
      const phi = k * 2.39996 + rand() * 0.6 + depth;
      const spread = depth === 0 ? 0.95 + rand() * 0.35 : 0.45 + rand() * 0.55;
      const side = u.clone().multiplyScalar(Math.cos(phi)).addScaledVector(v, Math.sin(phi));
      const cd = d.clone().multiplyScalar(Math.cos(spread)).addScaledVector(side, Math.sin(spread));
      cd.y += 0.14; cd.normalize();
      const cl = len * (depth === 0 ? 0.64 : 0.72) * (0.8 + 0.4 * rand());
      grow(s, cd, cl, M.lerp(r0, r1, t) * 0.68, depth + 1, M.lerp(r0, r1, t));
    }
  }
  grow(new THREE.Vector3(0, -0.3, 0), new THREE.Vector3(0.06, 1, 0.02).normalize(), 6.8, 1.0, 0);
  // 뿌리 방향
  const roots = [];
  for (let i = 0; i < 7; i++) roots.push(i / 7 * Math.PI * 2 + rand() * 0.4);

  // 둘레 길이에 맞춰 껍질 무늬를 몇 번 두를지 정한다(무늬 한 칸 가로 약 1.25, 세로는 그 두 배)
  const tiling = (r) => { const circ = Math.PI * 2 * r, uSpan = Math.max(1, Math.round(circ / 1.25)); return { uSpan, tileH: circ / uSpan * 2 }; };
  const geos = [];
  // 밑동: 땅 가까이 넓게 퍼지고, 뿌리가 나가는 쪽으로 판뿌리처럼 불룩하다
  const trunkR = (off, y) => {
    const ang = Math.atan2(off.z, off.x);
    let s = 0;
    for (const a of roots) s += Math.pow(Math.max(0, Math.cos(ang - a)), 10);
    return 1 + 0.45 * Math.exp(-Math.max(0, y) / 1.1) + 0.75 * s * Math.exp(-Math.max(0, y) / 0.9);
  };
  for (const br of branches) {
    const { pts, r0, r1, depth, parentR, nSeg } = br;
    const radial = r0 > 0.3 ? (radialHigh ? 16 : 12) : r0 > 0.1 ? 8 : r0 > 0.05 ? 6 : 5;
    const rings = nSeg * (depth === 0 ? 6 : depth < 2 ? 4 : depth < 4 ? 2 : 1) + 1;
    // 줄기에서 갈라지는 곳(가지가 껍질을 뚫고 나오는 자리)은 부풀어 매끈하게 이어진다
    const exit = parentR * 1.15;
    const rAt = depth === 0
      ? (u, h, off) => M.lerp(r0, r1, u) * trunkR(off, h - 0.3)
      : (u, h) => M.lerp(r0, r1, u) * (1 + 0.3 * Math.exp(-Math.max(0, h - exit) / (r0 * 1.2)));
    geos.push(tubeGeometry(pts, rings, radial, rAt, tiling(r0)));
  }
  // 뿌리: 줄기 속에서 나와 땅으로 비스듬히 파고드는 납작한 관
  for (const a of roots) {
    const c = Math.cos(a), s = Math.sin(a);
    const pts = [[0.25, 1.4], [0.95, 0.6], [1.9, 0.2], [2.9, 0.02], [3.6, -0.3]].map(([d, y]) => new THREE.Vector3(c * d, y, s * d));
    geos.push(tubeGeometry(pts, 12, radialHigh ? 8 : 6, (u) => M.lerp(0.55, 0.06, Math.pow(u, 0.7)), { flatY: 0.55, uSpan: 2, tileH: 2.4 }));
  }
  const geometry = mergeGeometries(geos);
  geos.forEach((g) => g.dispose());
  return { geometry, tips, twigs };
}

// ---- 장면 만들기 ----------------------------------------------------------------
export function createMeadowScene(canvas, opts = {}) {
  const reduced = opts.reducedMotion ?? matchMedia('(prefers-reduced-motion: reduce)').matches;
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
  } catch (e) {
    throw new Error('webgl-unavailable');
  }
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 0.55;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(45, 16 / 9, 0.05, 3000);
  const U = {
    uTime: { value: 0 }, uWind: { value: 0.3 }, uWindDir: { value: new THREE.Vector3(1, 0, 0.25).normalize() },
    uSnow: { value: 0 }, uWet: { value: 0 },
    uSunDir: { value: new THREE.Vector3(0, 1, 0) }, uSunCol: { value: new THREE.Color(0, 0, 0) }, uTreeXZ: { value: new THREE.Vector2() },
    uGroundTex: { value: null },
  };

  const noise = new ImprovedNoise();
  const TREE = new THREE.Vector3(-9, 0, -6);
  U.uTreeXZ.value.set(TREE.x, TREE.z);
  // 마른 풀 얼룩: 풀과 땅이 같은 값을 써서 풀 사이로 보이는 땅 색이 맞는다
  const dryAt = (x, z) => M.smoothstep(noise.noise(x * 0.06, 5.3, z * 0.06), 0.1, 0.45);
  const heightAt = (x, z) => {
    const d = Math.hypot(x - TREE.x, z - TREE.z);
    const flat = M.smoothstep(d, 5, 35);
    const far = M.smoothstep(d, 120, 380);
    return (noise.noise(x * 0.008, 0.3, z * 0.008) * 5.5 + noise.noise(x * 0.05, 1.7, z * 0.05) * 0.45) * flat
      + noise.noise(x * 0.004, 4.1, z * 0.004) * 26 * far
      + (d < 5 ? 0.35 * (1 - d / 5) : 0);
  };

  // 카메라 두 자리
  const WIDE = { pos: new THREE.Vector3(TREE.x + 6.5, 1.2, TREE.z + 12.5), look: new THREE.Vector3(TREE.x + 12, 8.5, TREE.z - 8), fov: 62 };

  // 하늘
  const sky = new Sky();
  sky.scale.setScalar(1500);
  sky.renderOrder = -3;
  sky.material.uniforms.mieDirectionalG.value = 0.8;
  scene.add(sky);

  const dome = new THREE.Mesh(new THREE.SphereGeometry(700, 32, 16), new THREE.ShaderMaterial({
    uniforms: { uTop: { value: C('#8d969e') }, uBot: { value: C('#c2c7cb') }, uOpacity: { value: 0 }, uFlash: { value: 0 } },
    vertexShader: 'varying vec3 vP; void main(){ vP = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: 'uniform vec3 uTop; uniform vec3 uBot; uniform float uOpacity; uniform float uFlash; varying vec3 vP; void main(){ float k = smoothstep(-0.02, 0.55, vP.y); vec3 c = mix(uBot, uTop, k) + uFlash * vec3(0.75, 0.8, 1.0); gl_FragColor = vec4(c, uOpacity); \n#include <colorspace_fragment>\n }',
    side: THREE.BackSide, transparent: true, depthWrite: false, fog: false, toneMapped: false,
  }));
  dome.renderOrder = -2;
  scene.add(dome);

  // 별
  const starGeo = new THREE.BufferGeometry();
  {
    const r = mulberry32(11), a = [];
    for (let i = 0; i < 1600; i++) {
      const th = r() * Math.PI * 2, y = 0.06 + r() * 0.94, s = Math.sqrt(1 - y * y);
      a.push(Math.cos(th) * s * 650, y * 650, Math.sin(th) * s * 650);
    }
    starGeo.setAttribute('position', new THREE.Float32BufferAttribute(a, 3));
  }
  const stars = new THREE.Points(starGeo, new THREE.PointsMaterial({ color: 0xffffff, size: 1.6, sizeAttenuation: false, transparent: true, opacity: 0, fog: false, depthWrite: false }));
  stars.renderOrder = -1;
  scene.add(stars);

  // 높은 구름층: 하늘 평면에 노이즈(FBM) 구름을 그린다. 맑은 날엔 옅은 새털구름, 흐린 날엔 하늘 전체에 결이 생긴다.
  // 해 쪽으로 옮긴 자리의 밀도로 두께를 어림해 그늘을 넣고, 해 가까운 얇은 가장자리는 밝게 한다.
  const cloudLayer = new THREE.Mesh(new THREE.SphereGeometry(680, 48, 24), new THREE.ShaderMaterial({
    uniforms: {
      uTime: { value: 0 }, uSpeed: { value: 0 }, uCover: { value: 0 }, uOpacity: { value: 0 }, uOct: { value: 5 }, uFlash: { value: 0 },
      uWindDir: U.uWindDir, uSunDir: { value: new THREE.Vector3(0, 1, 0) },
      uCol: { value: new THREE.Color() }, uShade: { value: new THREE.Color() }, uHorizon: { value: new THREE.Color() }, uSunCol: { value: new THREE.Color() },
    },
    vertexShader: 'varying vec3 vP; void main(){ vP = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: `
      uniform float uTime; uniform float uSpeed; uniform float uCover; uniform float uOpacity; uniform float uOct; uniform float uFlash;
      uniform vec3 uWindDir; uniform vec3 uSunDir; uniform vec3 uCol; uniform vec3 uShade; uniform vec3 uHorizon; uniform vec3 uSunCol;
      varying vec3 vP;
      ${GLSL_NOISE}
      float fbm(vec2 p) {
        float s = 0.0, a = 0.5;
        for (int i = 0; i < 6; i++) { if (float(i) >= uOct) break; s += a * mNoise(p); p = p * 2.03 + vec2(17.1, 9.3); a *= 0.5; }
        return s;
      }
      void main() {
        vec3 d = normalize(vP);
        if (d.y < 0.0) discard;
        vec2 uv = d.xz / (d.y + 0.15) * 2.6 - uWindDir.xz * uTime * uSpeed;
        float lo = mix(0.64, 0.2, uCover);
        float a = smoothstep(lo, lo + 0.2, fbm(uv));
        float thick = smoothstep(lo, lo + 0.42, fbm(uv + uSunDir.xz * 0.3));
        vec3 c = mix(uCol, uShade, thick * 0.85);
        c += uSunCol * pow(max(dot(d, uSunDir), 0.0), 6.0) * (1.0 - thick) * 0.7 + uFlash * vec3(0.75, 0.8, 1.0);
        // 지평선 쪽은 늘어나 보이므로 지평선 색에 묻고 흐리게
        c = mix(uHorizon, c, smoothstep(0.0, 0.25, d.y));
        gl_FragColor = vec4(c, a * uOpacity * smoothstep(0.0, 0.08, d.y));
        #include <colorspace_fragment>
      }`,
    side: THREE.BackSide, transparent: true, depthWrite: false, fog: false, toneMapped: false,
  }));
  cloudLayer.renderOrder = -0.5;
  scene.add(cloudLayer);

  // 뭉게구름 (평면 그림 여러 장)
  const clouds = [];
  {
    const r = mulberry32(21);
    const texs = [1, 2, 3, 4, 5, 6].map(cloudTexture);
    for (let i = 0; i < 64; i++) {
      const mat = new THREE.SpriteMaterial({ map: texs[i % texs.length], transparent: true, depthWrite: false, fog: false, opacity: 0, toneMapped: false });
      const sp = new THREE.Sprite(mat);
      const w = 50 + r() * 110;
      sp.scale.set(w, w * (0.45 + r() * 0.15), 1);
      sp.userData = { ang: (r() - 0.5) * 2.6, dist: 300 + r() * 320, h: 20 + r() * r() * 230, order: r(), speed: 0.6 + r() * 0.8 };
      sp.renderOrder = 0;
      clouds.push(sp); scene.add(sp);
    }
  }

  // 무지개
  const rainbow = new THREE.Mesh(new THREE.RingGeometry(250, 285, 128, 1, 0, Math.PI), new THREE.ShaderMaterial({
    uniforms: { uOpacity: { value: 0 } },
    vertexShader: 'varying float vR; varying float vY; void main(){ vR = (length(position.xy) - 250.0) / 35.0; vY = (modelMatrix * vec4(position, 1.0)).y; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: 'uniform float uOpacity; varying float vR; varying float vY; void main(){ float h = (1.0 - vR) * 0.78; vec3 c = clamp(abs(mod(h * 6.0 + vec3(0.0, 4.0, 2.0), 6.0) - 3.0) - 1.0, 0.0, 1.0); float a = uOpacity * sin(vR * 3.14159) * 0.38 * smoothstep(-10.0, 90.0, vY); gl_FragColor = vec4(c * a, a); \n#include <colorspace_fragment>\n }',
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, fog: false, toneMapped: false, side: THREE.DoubleSide,
  }));
  rainbow.position.set(170, -70, -520);
  rainbow.lookAt(WIDE.pos);
  rainbow.renderOrder = 1;
  scene.add(rainbow);

  // 빛
  const hemi = new THREE.HemisphereLight(0xbcd6f2, 0x3d4a2a, 1);
  scene.add(hemi);
  const sun = new THREE.DirectionalLight(0xffffff, 3);
  sun.castShadow = true;
  sun.shadow.camera.left = -24; sun.shadow.camera.right = 24; sun.shadow.camera.top = 26; sun.shadow.camera.bottom = -12;
  sun.shadow.camera.near = 1; sun.shadow.camera.far = 160;
  sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.04;
  sun.target.position.copy(TREE).add(new THREE.Vector3(0, 6, 0));
  scene.add(sun, sun.target);
  scene.fog = new THREE.FogExp2(0xcddbe6, 0.0042);

  // 땅
  const groundGeo = new THREE.PlaneGeometry(900, 900, 220, 220);
  groundGeo.rotateX(-Math.PI / 2);
  {
    const p = groundGeo.attributes.position, col = [], c = new THREE.Color();
    for (let i = 0; i < p.count; i++) {
      const x = p.getX(i), z = p.getZ(i);
      p.setY(i, heightAt(x, z));
      const n = noise.noise(x * 0.03, 9.1, z * 0.03) * 0.5 + 0.5;
      const dry = dryAt(x, z);
      c.setHSL(0.26 + n * 0.04 - dry * 0.06, 0.58 - dry * 0.12, 0.3 + n * 0.1 + dry * 0.04);
      col.push(c.r, c.g, c.b);
    }
    groundGeo.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
    groundGeo.computeVertexNormals();
  }
  U.uGroundTex.value = groundTexture();
  const ground = new THREE.Mesh(groundGeo, patch(new THREE.MeshLambertMaterial({ vertexColors: true }), U, 'ground'));
  ground.receiveShadow = true;
  scene.add(ground);

  // 카메라 기준 방향: 앞(fwd)·오른쪽(right). 소품과 먼 나무를 화면에 보이는 자리에 둔다.
  const fwd = WIDE.look.clone().sub(WIDE.pos).setY(0).normalize();
  const right = new THREE.Vector3(-fwd.z, 0, fwd.x);
  const camSpot = (depth, lat) => WIDE.pos.clone().addScaledVector(fwd, depth).addScaledVector(right, lat).setY(0);

  // 먼 나무 줄: 지평선 언덕 위 숲 덩어리와 생울타리. 안개에 묻혀 깊이감을 준다.
  const farMax = 340;
  const farTrees = new THREE.InstancedMesh(farTreeGeometry(), patch(new THREE.MeshLambertMaterial({ vertexColors: true }), U, 'far'), farMax);
  {
    const r = mulberry32(73), dummy = new THREE.Object3D(), c = new THREE.Color();
    let n = 0, guard = 0;
    while (n < farMax && guard++ < 40000) {
      const a = (r() - 0.5) * 2.3, d = 230 + r() * 170;
      const ca = Math.cos(a), sa = Math.sin(a);
      const x = WIDE.pos.x + (fwd.x * ca - fwd.z * sa) * d, z = WIDE.pos.z + (fwd.x * sa + fwd.z * ca) * d;
      if (Math.abs(x) > 440 || Math.abs(z) > 440) continue;
      // 숲 덩어리(저주파 노이즈)와 가는 생울타리(노이즈 등고선) 자리에만 심는다
      const grove = noise.noise(x * 0.012, 3.3, z * 0.012), hedge = Math.abs(noise.noise(x * 0.006, 8.8, z * 0.006));
      if (!(grove > 0.18 || hedge < 0.025)) continue;
      const s = 2.6 + r() * 2.8;
      dummy.position.set(x, heightAt(x, z) - 0.6, z);
      dummy.rotation.set(0, r() * 6.28, 0);
      dummy.scale.set(s * (0.9 + r() * 0.4), s * (0.85 + r() * 0.5), s * (0.9 + r() * 0.4));
      dummy.updateMatrix();
      farTrees.setMatrixAt(n, dummy.matrix);
      c.setHSL(0.25 + r() * 0.07, 0.2 + r() * 0.15, 0.62 + r() * 0.25);
      farTrees.setColorAt(n, c);
      n++;
    }
    farTrees.count = n;
    farTrees.userData.n = n;
  }
  scene.add(farTrees);

  // 나무
  const tierStart = opts.tier && opts.tier !== 'auto' ? opts.tier : guessTier();
  const tree = buildTree(opts.seed ?? 20261108, TIERS[tierStart].radial);
  const bark = barkTexture();
  const barkMap = bark.map;
  const trunk = new THREE.Mesh(tree.geometry, patch(new THREE.MeshLambertMaterial({ map: barkMap, normalMap: bark.normal, color: 0xe6dccd, emissive: 0x1a140e }), U, 'bark'));
  trunk.castShadow = true; trunk.receiveShadow = true;
  const treeGroup = new THREE.Group();
  treeGroup.position.copy(TREE);
  treeGroup.rotation.y = 0.4;
  treeGroup.add(trunk);
  scene.add(treeGroup);

  // 잎이 앉을 자리: 카메라 쪽, 사람 눈보다 조금 높은 가지 끝
  treeGroup.updateMatrixWorld(true);
  const toWorld = (v) => v.clone().applyMatrix4(treeGroup.matrixWorld);
  let landing = null, best = -Infinity;
  for (const t of tree.tips) {
    const w = toWorld(t.pos);
    const h = new THREE.Vector3(w.x - TREE.x, 0, w.z - TREE.z);
    const toCam = new THREE.Vector3(WIDE.pos.x - TREE.x, 0, WIDE.pos.z - TREE.z).normalize();
    const score = h.dot(toCam) * 1.2 + h.length() * 0.6 - Math.abs(w.y - 7.5) * 0.8;
    if (score > best) { best = score; landing = t; }
  }
  const landingTip = toWorld(landing.pos);
  const landingDir = landing.dir.clone().transformDirection(treeGroup.matrixWorld);
  const perch = landingTip.clone().addScaledVector(landingDir, -0.3);
  const outward = new THREE.Vector3(landingTip.x - TREE.x, 0, landingTip.z - TREE.z).normalize();
  const toWide = WIDE.pos.clone().sub(landingTip).setY(0).normalize();
  const CLOSE = {
    // 가지 끝 바깥 아래에서 올려다본다 → 뒤로 하늘이 깔려 줄기와 잎이 또렷하다
    pos: perch.clone().addScaledVector(outward, 1.4).addScaledVector(new THREE.Vector3().crossVectors(outward, new THREE.Vector3(0, 1, 0)).multiplyScalar(Math.sign(new THREE.Vector3().crossVectors(outward, new THREE.Vector3(0, 1, 0)).dot(toWide)) || 1), 2.4).add(new THREE.Vector3(0, -1.5, 0)),
    look: perch.clone().add(new THREE.Vector3(0, -0.05, 0)),
    fov: 26,
  };

  // 확대 장면에서 카메라와 앉을 자리 사이를 가리는 잎은 뺀다
  const _ab = new THREE.Vector3(), _ap = new THREE.Vector3();
  function blocksView(w) {
    if (w.distanceTo(perch) < 0.28) return true;
    _ab.subVectors(perch, CLOSE.pos); _ap.subVectors(w, CLOSE.pos);
    const t = M.clamp(_ap.dot(_ab) / _ab.lengthSq(), 0, 0.9);
    return _ap.addScaledVector(_ab, -t).length() < 0.42 + t * 0.35;
  }

  // 잔가지와 잎: 가지 끝마다 가늘어지는 잔가지 몇 개를 뻗고, 잎자루를 잔가지 양옆에 번갈아(어긋나기) 단다.
  // 가지 끝 근처 잎은 작게(어린 잎). 확대 장면 시선을 가리는 잔가지·잎은 뺀다.
  const leafGeo = leafGeometry();
  const leafTex = leafTextures();
  leafTex.map.anisotropy = Math.min(4, renderer.capabilities.getMaxAnisotropy());
  const leafSpots = [], sprigGeos = [];
  {
    const r = mulberry32(31);
    const dummy = new THREE.Object3D(), c = new THREE.Color();
    const UP = new THREE.Vector3(0, 1, 0), X = new THREE.Vector3(), Z = new THREE.Vector3(), basis = new THREE.Matrix4();
    const rq = new THREE.Quaternion(), rm = new THREE.Matrix4(), mid = new THREE.Vector3(), one = new THREE.Vector3(1, 1, 1);
    const rv = () => new THREE.Vector3(r() - 0.5, r() - 0.5, r() - 0.5);
    const perp = (d) => new THREE.Vector3().crossVectors(d, Math.abs(d.y) > 0.9 ? new THREE.Vector3(1, 0, 0) : UP).normalize();
    const twig = (a, b, ra, rb) => {
      mid.addVectors(a, b).multiplyScalar(0.5);
      if (blocksView(toWorld(mid)) || blocksView(toWorld(b))) return false;
      const dir = new THREE.Vector3().subVectors(b, a), len = dir.length();
      const g = new THREE.CylinderGeometry(rb, ra, len + ra, 4, 1, true);
      rq.setFromUnitVectors(UP, dir.divideScalar(len));
      g.applyMatrix4(rm.compose(mid, rq, one));
      const uv = g.attributes.uv;
      for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) * 0.25, uv.getY(i) * len / 1.6);
      sprigGeos.push(g);
      return true;
    };
    const H = new THREE.Vector3();
    // 수관(잎이 모인 덩어리)의 가운데와 평균 반지름: 안쪽 잎일수록 그늘져 어둡게 해 부피감을 준다
    const crownC = tree.tips.reduce((a, t) => a.add(t.pos), new THREE.Vector3()).divideScalar(tree.tips.length);
    const crownR = tree.tips.reduce((a, t) => a + t.pos.distanceTo(crownC), 0) / tree.tips.length;
    const LS = 1.15; // 잎 크기 배율
    const leaf = (at, axis, sign, size, young) => {
      // 잎 방향: 잔가지 양옆(수평)으로 번갈아 나와 잔가지 끝 쪽으로 비스듬히 뻗고 살짝 위로 든다.
      // 잎면은 하늘을 본다. sign 0 = 잔가지 끝의 잎(잔가지 방향 그대로).
      H.crossVectors(axis, UP);
      if (H.lengthSq() < 0.02) H.copy(perp(axis));
      H.normalize().multiplyScalar(sign).addScaledVector(UP, sign ? 0.2 + r() * 0.15 : 0.15);
      const ld = H.clone().addScaledVector(axis, sign ? 0.55 + r() * 0.3 : 1).addScaledVector(rv(), 0.12).normalize();
      if (ld.dot(axis) < 0.2) ld.addScaledVector(axis, 0.2 - ld.dot(axis)).normalize(); // 잔가지 뒤로 꺾이거나 가로지르지 않게
      Z.copy(UP).addScaledVector(rv(), 0.15);
      Z.addScaledVector(ld, -Z.dot(ld));
      if (Z.lengthSq() < 1e-4) Z.copy(perp(ld));
      Z.normalize();
      X.crossVectors(ld, Z);
      basis.makeBasis(X, ld, Z);
      dummy.position.copy(at);
      dummy.quaternion.setFromRotationMatrix(basis);
      const s = size * (0.85 + r() * 0.3) * (1 - 0.4 * young * young);
      dummy.scale.setScalar(s);
      dummy.updateMatrix();
      if (blocksView(toWorld(at.clone().addScaledVector(ld, s * 0.55)))) return;
      const inner = 0.7 + 0.3 * M.smoothstep(at.distanceTo(crownC) / crownR, 0.35, 1.0);
      const lum = (0.33 + 0.14 * M.clamp((at.y - 4) / 10, 0, 1) + r() * 0.1 + young * 0.06) * inner;
      c.setHSL(0.235 + r() * 0.05 - young * 0.015, 0.5 + r() * 0.2, lum);
      leafSpots.push({ m: dummy.matrix.clone(), c: c.clone(), k: r() });
    };
    const sprig = (start, dir, len, r0, size) => {
      const n = 3, step = len / n, d = dir.clone().normalize(), p = start.clone(), pts = [p.clone()], dirs = [];
      for (let i = 0; i < n; i++) {
        d.addScaledVector(rv(), 0.3); d.y -= 0.05; d.normalize();
        const q = p.clone().addScaledVector(d, step);
        if (!twig(p, q, M.lerp(r0, 0.011, i / n), M.lerp(r0, 0.011, (i + 1) / n))) break;
        dirs.push(d.clone()); p.copy(q); pts.push(q.clone());
      }
      if (!dirs.length) return 0;
      const total = dirs.length * step, at = new THREE.Vector3();
      let sign = r() < 0.5 ? 1 : -1;
      for (let s = 0.06 + r() * 0.05; s < total - 0.03; s += 0.09 + r() * 0.03) {
        const i = Math.min(dirs.length - 1, Math.floor(s / step));
        at.copy(pts[i]).lerp(pts[i + 1], s / step - i);
        leaf(at, dirs[i], sign, size, s / total);
        sign = -sign; // 어긋나기: 왼쪽·오른쪽 번갈아
      }
      // 끝눈 자리의 어린 잎
      const last = dirs[dirs.length - 1];
      leaf(pts[pts.length - 1], last, 0, size * 0.8, 1);
      return dirs.length;
    };
    for (const t of tree.tips) {
      const r0 = Math.min(t.r, 0.03);
      if (!sprig(t.pos, t.dir, 0.75 + r() * 0.3, r0 * 0.9, 0.58 * LS)) {
        // 확대 장면 앞이라 잔가지를 못 뻗은 가지 끝은 짧게 가늘어지며 끝난다(잘린 단면 대신)
        const capLen = t.r * 2.2;
        const cap = new THREE.CylinderGeometry(t.r * 0.3, t.r, capLen, 6, 1, false);
        cap.applyMatrix4(rm.compose(t.pos.clone().addScaledVector(t.dir, capLen * 0.5 - t.r * 0.2), rq.setFromUnitVectors(UP, t.dir), one));
        sprigGeos.push(cap);
      }
      const u = perp(t.dir), v = new THREE.Vector3().crossVectors(t.dir, u);
      for (let k = 0; k < 7; k++) {
        const a = k * 0.9 + r() * 0.6;
        const side = u.clone().multiplyScalar(Math.cos(a)).addScaledVector(v, Math.sin(a));
        const s0 = t.pos.clone().addScaledVector(t.dir, -0.08 - r() * 0.4);
        sprig(s0, t.dir.clone().multiplyScalar(0.6).addScaledVector(side, 0.85).addScaledVector(UP, 0.15), 0.6 + r() * 0.35, Math.max(0.02, r0 * 0.75), 0.55 * LS);
      }
    }
    for (const t of tree.twigs) {
      const a0 = r() * Math.PI * 2;
      for (let k = 0; k < 3; k++) {
        const side = perp(t.dir).applyAxisAngle(t.dir, a0 + k * 2.09 + (r() - 0.5));
        sprig(t.pos, t.dir.clone().multiplyScalar(0.5).addScaledVector(side, 0.9), 0.5 + r() * 0.3, 0.022, 0.52 * LS);
      }
    }
  }
  // 잔가지는 어린 가지라 줄기보다 밝은 올리브 갈색으로, 잎 사이에서도 보이게 한다
  const sprigs = new THREE.Mesh(mergeGeometries(sprigGeos), patch(new THREE.MeshLambertMaterial({ map: barkMap, color: 0xc9b98a, emissive: 0x1c180e }), U, 'bark'));
  sprigGeos.forEach((g) => g.dispose());
  sprigs.castShadow = true; sprigs.receiveShadow = true;
  treeGroup.add(sprigs);
  leafSpots.sort((a, b) => a.k - b.k); // 단계별로 앞쪽 n개만 써도 고르게 줄어들게
  const leafMat = patch(new THREE.MeshLambertMaterial({
    map: leafTex.map, normalMap: leafTex.normal, alphaTest: 0.5, side: THREE.DoubleSide, emissive: 0x16300a,
  }), U, 'leaf');
  const leaves = new THREE.InstancedMesh(leafGeo, leafMat, leafSpots.length);
  leafSpots.forEach((s, i) => { leaves.setMatrixAt(i, s.m); leaves.setColorAt(i, s.c); });
  leaves.castShadow = true; leaves.receiveShadow = true;
  leaves.frustumCulled = false;
  treeGroup.add(leaves);

  // 날아와 앉는 잎 (내 잎)
  // 내 잎은 확대 장면 한가운데로 날아오므로 전용 고해상도 텍스처와 촘촘한 모양을 쓴다
  const heroTex = leafTextures(true);
  heroTex.map.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  const heroGeo = heroLeafGeometry();
  const heroLeaf = new THREE.Mesh(heroGeo, patch(new THREE.MeshLambertMaterial({
    map: heroTex.map, normalMap: heroTex.normal, alphaTest: 0.5, emissive: 0x10300a, side: THREE.DoubleSide,
  }), U, 'leaf'));
  heroLeaf.scale.setScalar(0.6);
  heroLeaf.visible = false;
  heroLeaf.castShadow = true;
  scene.add(heroLeaf);
  // 내 잎이 앉은 모습: 잎자루 끝을 가지의 카메라 쪽 겉면에 붙이고, 잎몸은 가지 끝 쪽으로 비스듬히
  // 아래로 늘어뜨린다(아래에서 올려다보는 확대 카메라에 가지에 가리지 않고 잎 앞면이 보인다).
  const heroRest = new THREE.Object3D();
  {
    const toCam = CLOSE.pos.clone().sub(perch);
    const side = toCam.clone().addScaledVector(landingDir, -toCam.dot(landingDir)).normalize(); // 가지에 수직인 카메라 쪽
    heroRest.position.copy(perch).addScaledVector(side, landing.r * 1.15);
    const ld = landingDir.clone().multiplyScalar(0.7).add(new THREE.Vector3(0, -0.6, 0)).addScaledVector(side, 0.35).normalize();
    const face = toCam.normalize().addScaledVector(ld, -toCam.dot(ld)).normalize();
    heroRest.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(new THREE.Vector3().crossVectors(ld, face), ld, face));
  }

  // 나무 앞 소품: 바위 몇 개와 오래된 그루터기. 풀이 그 자리를 비켜 나게 자리를 먼저 정한다.
  const rocks = [
    { at: camSpot(11.2, -5.4), s: [1.8, 2.2, 1.5], yaw: 0.6 },
    { at: camSpot(9.6, -3.5), s: [1.0, 1.4, 0.95], yaw: 2.1 },
    { at: camSpot(12.6, -3.9), s: [0.6, 0.7, 0.6], yaw: 4.0 },
    { at: camSpot(17.5, 2.4), s: [1.0, 1.0, 0.95], yaw: 1.2 },
  ];
  const stumpAt = camSpot(13.4, -1.4);
  const keepOut = [...rocks.map((k) => ({ x: k.at.x, z: k.at.z, r: Math.max(k.s[0], k.s[2]) * 0.9 })), { x: stumpAt.x, z: stumpAt.z, r: 0.75 }];
  {
    const rockMat = patch(new THREE.MeshLambertMaterial({ vertexColors: true }), U, 'rock');
    rocks.forEach((k, i) => {
      const m = new THREE.Mesh(rockGeometry(i * 7.3 + 1, noise), rockMat);
      m.position.set(k.at.x, heightAt(k.at.x, k.at.z), k.at.z);
      m.scale.set(...k.s); m.rotation.y = k.yaw;
      m.castShadow = true; m.receiveShadow = true;
      scene.add(m);
    });
    // 그루터기: 껍질 옆면(나무와 같은 껍질) + 나이테 윗면
    const sr = 0.58, sh = 0.8, y0 = heightAt(stumpAt.x, stumpAt.z);
    const side = tubeGeometry([new THREE.Vector3(0, -0.25, 0), new THREE.Vector3(0.01, sh * 0.5, 0), new THREE.Vector3(0.02, sh, 0)], 6, 12,
      (u, h, off) => sr * (1.25 - 0.25 * u) * (1 + 0.06 * Math.sin(Math.atan2(off.z, off.x) * 5)), { uSpan: 2, tileH: 1.6, cap: false });
    const stump = new THREE.Mesh(side, patch(new THREE.MeshLambertMaterial({ map: barkMap, normalMap: bark.normal, color: 0xd8ccb8, emissive: 0x1a140e }), U, 'bark'));
    const top = new THREE.Mesh(new THREE.CircleGeometry(sr * 1.02, 20).rotateX(-Math.PI / 2), patch(new THREE.MeshLambertMaterial({ map: stumpTopTexture() }), U, 'bark'));
    top.position.set(0.02, sh, 0);
    stump.add(top);
    stump.position.set(stumpAt.x, y0, stumpAt.z);
    stump.rotation.y = 0.8;
    stump.castShadow = true; stump.receiveShadow = true; top.receiveShadow = true;
    scene.add(stump);
  }
  const blocked = (x, z) => keepOut.some((k) => Math.hypot(x - k.x, z - k.z) < k.r);

  // 잔디
  const bladeMat = patch(new THREE.MeshLambertMaterial({ vertexColors: true }), U, 'grass');
  const maxGrass = TIERS.high.grass;
  const grass = new THREE.InstancedMesh(bladeGeometry(), bladeMat, maxGrass);
  {
    const r = mulberry32(41), dummy = new THREE.Object3D(), c = new THREE.Color();
    for (let i = 0; i < maxGrass; i++) {
      let x, z;
      if (i % 7 === 0) { // 나무 둘레
        const a = r() * Math.PI * 2, d = 1 + Math.sqrt(r()) * 16;
        x = TREE.x + Math.cos(a) * d; z = TREE.z + Math.sin(a) * d;
      } else {
        const d = 0.6 + 80 * r() * r(), a = (r() - 0.5) * 1.95;
        const ca = Math.cos(a), sa = Math.sin(a);
        x = WIDE.pos.x + (fwd.x * ca - fwd.z * sa) * d;
        z = WIDE.pos.z + (fwd.x * sa + fwd.z * ca) * d;
      }
      if (Math.hypot(x - TREE.x, z - TREE.z) < 1.2 || blocked(x, z)) { i--; continue; }
      dummy.position.set(x, heightAt(x, z) - 0.02, z);
      // 앞면만 그리므로 잎면을 카메라 쪽(±63°)으로 돌린다. 예전엔 반대로 선 절반이 보이지 않았다.
      const yaw = Math.atan2(WIDE.pos.x - x, WIDE.pos.z - z) + (r() - 0.5) * 2.2;
      dummy.rotation.set((r() - 0.5) * 0.35, yaw, (r() - 0.5) * 0.35);
      // 멀수록 폭을 넓혀 빈틈을 줄인다(멀리서는 개수가 적다)
      const s = 0.32 + r() * 0.42, far = Math.hypot(x - WIDE.pos.x, z - WIDE.pos.z);
      dummy.scale.set(s * (1 + Math.min(far, 60) * 0.012), s, s);
      dummy.updateMatrix();
      grass.setMatrixAt(i, dummy.matrix);
      // 마른 풀 얼룩과 짙은 풀 얼룩
      const dry = dryAt(x, z), lush = M.smoothstep(-noise.noise(x * 0.11, 7.7, z * 0.11), 0.15, 0.5);
      c.setHSL(0.26 + r() * 0.04 - dry * 0.07, 0.55 + r() * 0.15 - dry * 0.12 + lush * 0.05, 0.36 + r() * 0.1 + dry * 0.05 - lush * 0.06);
      grass.setColorAt(i, c);
    }
  }
  grass.receiveShadow = true;
  grass.frustumCulled = false;
  scene.add(grass);

  // 들꽃: 나무 앞 바위 둘레와 들판 곳곳에 덤불로 모여 핀다. 풀과 같은 바람에 흔들린다.
  const flowerTex = flowerTexture();
  flowerTex.anisotropy = Math.min(4, renderer.capabilities.getMaxAnisotropy());
  const flowerMat = patch(new THREE.MeshLambertMaterial({ map: flowerTex, alphaTest: 0.5, side: THREE.DoubleSide }), U, 'grass');
  const FLOWER_MAX = 720;
  const flowers = [0, 1, 2, 3].map((k) => {
    const g = new THREE.PlaneGeometry(0.5, 1);
    g.translate(0, 0.5, 0);
    const uv = g.attributes.uv;
    for (let i = 0; i < uv.count; i++) uv.setX(i, (k + uv.getX(i)) / 4);
    const m = new THREE.InstancedMesh(g, flowerMat, FLOWER_MAX / 4);
    m.frustumCulled = false; m.receiveShadow = true;
    m.userData.n = 0;
    scene.add(m);
    return m;
  });
  {
    const r = mulberry32(57), dummy = new THREE.Object3D(), c = new THREE.Color();
    const clumps = [[8.6, -3.4], [10.2, -5.8], [6.8, -2.6], [12.8, -2.4], [14.6, 2.9], [7, 2.2], [18, -0.8], [22, 5.5], [26, -4], [11, 6.5], [32, 9], [36, -1], [5.4, -4.8], [16.5, -6.2]]
      .map(([dp, lt], i) => ({ at: camSpot(dp, lt), rad: 0.9 + (i % 3) * 0.5, kind: [0, 1, 0, 2, 3, 1, 0, 2, 1, 0, 3, 2, 1, 0][i] }));
    for (let i = 0; i < FLOWER_MAX * 3 && flowers.reduce((a, m) => a + m.userData.n, 0) < FLOWER_MAX; i++) {
      const cl = clumps[i % clumps.length];
      const a = r() * Math.PI * 2, d = Math.sqrt(r()) * cl.rad;
      const x = cl.at.x + Math.cos(a) * d, z = cl.at.z + Math.sin(a) * d;
      if (blocked(x, z) || Math.hypot(x - TREE.x, z - TREE.z) < 2) continue;
      const kind = r() < 0.7 ? cl.kind : Math.floor(r() * 4), m = flowers[kind];
      if (m.userData.n >= FLOWER_MAX / 4) continue;
      const s = 0.48 + r() * 0.26;
      dummy.position.set(x, heightAt(x, z) - 0.02, z);
      dummy.rotation.set((r() - 0.5) * 0.25, Math.atan2(WIDE.pos.x - x, WIDE.pos.z - z) + (r() - 0.5) * 1.6, (r() - 0.5) * 0.25);
      dummy.scale.set(s, s * (0.85 + r() * 0.4), s);
      dummy.updateMatrix();
      m.setMatrixAt(m.userData.n, dummy.matrix);
      c.setScalar(1.15 + r() * 0.2); // 노출이 낮은 장면이라 꽃은 조금 밝게
      m.setColorAt(m.userData.n, c);
      m.userData.n++;
    }
  }

  // 날리는 잎 (강풍)
  const LOOSE = 70;
  const loose = new THREE.InstancedMesh(leafGeo, new THREE.MeshLambertMaterial({ map: leafTex.map, alphaTest: 0.5, color: 0x7a9f48, side: THREE.DoubleSide }), LOOSE);
  const looseState = [];
  {
    const r = mulberry32(51);
    for (let i = 0; i < LOOSE; i++) looseState.push({ p: new THREE.Vector3(TREE.x + (r() - 0.3) * 40, 1 + r() * 12, TREE.z + (r() - 0.5) * 30), s: 0.5 + r(), ph: r() * 10, rx: r() * 6, rz: r() * 6 });
  }
  loose.frustumCulled = false;
  loose.count = 0;
  scene.add(loose);

  // 비
  const rain = makeRain(TIERS.high.rain);
  scene.add(rain.mesh);
  const snowFx = makeSnow(TIERS.high.snow);
  scene.add(snowFx.mesh);

  // ---- 상태 ----
  let weatherKey = opts.weather && WEATHER[opts.weather] ? opts.weather : 'sunny';
  const cur = toParams(WEATHER[weatherKey]);
  let target = toParams(WEATHER[weatherKey]);
  let hourOverride = null;
  let tier = tierStart;
  let autoTier = !opts.tier || opts.tier === 'auto';
  let fpsCap = 0, paused = false, hidden = document.hidden;
  let flash = 0, flashEnv = 0, nextFlash = 3;
  const cam = { pos: WIDE.pos.clone(), look: WIDE.look.clone(), fov: WIDE.fov };
  let anim = null; // 전환 애니메이션
  const parallax = new THREE.Vector2(), parallaxT = new THREE.Vector2();
  const clock = new THREE.Clock();
  let elapsed = 0, lastRender = 0;
  const stats = { fps: 0, frames: 0, acc: 0, measureFrames: 0, measureAcc: 0 };

  function guessTier() {
    const mem = navigator.deviceMemory || 8, cores = navigator.hardwareConcurrency || 8;
    const mobile = /Android|iPhone|iPad/i.test(navigator.userAgent);
    if (mem <= 2 || cores <= 2) return 'low';
    if (mobile || mem <= 4 || cores <= 4) return 'medium';
    return 'high';
  }

  function applyTier() {
    const t = TIERS[tier];
    renderer.setPixelRatio(Math.min(devicePixelRatio, t.dpr));
    grass.count = t.grass;
    leaves.count = Math.floor(leafSpots.length * t.leaf);
    farTrees.count = Math.floor(farTrees.userData.n * t.leaf);
    for (const m of flowers) m.count = Math.floor(m.userData.n * t.grass / TIERS.high.grass);
    rain.setMax(t.rain); snowFx.setMax(t.snow);
    cloudLayer.material.uniforms.uOct.value = t.cloudOct;
    const shadows = t.shadow > 0;
    renderer.shadowMap.enabled = shadows;
    sun.castShadow = shadows;
    if (shadows) {
      sun.shadow.mapSize.set(t.shadow, t.shadow);
      if (sun.shadow.map) { sun.shadow.map.dispose(); sun.shadow.map = null; }
    }
    grass.receiveShadow = tier === 'high';
    scene.traverse((o) => { if (o.material && o.material.needsUpdate !== undefined && o.isMesh) o.material.needsUpdate = true; });
    resize();
  }

  function resize() {
    const w = canvas.clientWidth || innerWidth, h = canvas.clientHeight || innerHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }

  function sunState() {
    const now = new Date();
    const h = hourOverride ?? now.getHours() + now.getMinutes() / 60;
    const elev = 60 * Math.sin(Math.PI * (h - 6) / 12);
    const az = M.degToRad((h - 12) * 13 + 75);
    const e = M.degToRad(elev);
    const dir = new THREE.Vector3(Math.cos(e) * Math.sin(az), Math.sin(e), -Math.cos(e) * Math.cos(az));
    return { h, elev, dir };
  }

  const tmpC = new THREE.Color(), _cc = new THREE.Color(), _cv = new THREE.Vector3();
  function applyLook(dt) {
    const k = 1 - Math.exp(-dt * 1.6);
    for (const key of NUM_KEYS) cur[key] += (target[key] - cur[key]) * k;
    for (const key of COL_KEYS) cur[key].lerp(target[key], k);

    const s = sunState();
    const dayK = M.smoothstep(s.elev, -6, 4);
    const nightK = 1 - M.smoothstep(s.elev, -12, -1);
    const goldK = M.smoothstep(s.elev, 22, 2) * dayK;
    const clear = 1 - cur.dome;

    const su = sky.material.uniforms;
    su.turbidity.value = cur.turb;
    su.rayleigh.value = cur.ray * (1 - nightK * 0.8);
    su.mieCoefficient.value = cur.mie;
    su.sunPosition.value.copy(s.dir);

    // 구름층 + 밤
    const du = dome.material.uniforms;
    du.uTop.value.copy(cur.domeTop).lerp(tmpC.set('#060c1c'), nightK).multiplyScalar(1 - goldK * 0.15);
    du.uBot.value.copy(cur.domeBot).lerp(tmpC.set('#17233f'), nightK);
    if (goldK > 0) du.uBot.value.lerp(tmpC.set('#d7a27a'), goldK * 0.35 * cur.dome);
    du.uOpacity.value = Math.max(cur.dome, nightK * 0.6);
    du.uFlash.value = flash * 0.45;
    stars.material.opacity = nightK * clear * 0.95;

    // 빛
    const moonDir = new THREE.Vector3(-0.35, 0.65, -0.68).normalize();
    const useSun = s.elev > -3;
    const lightDir = useSun ? s.dir : moonDir;
    sun.position.copy(sun.target.position).addScaledVector(lightDir, 70);
    sun.color.set('#fff4e6').lerp(tmpC.set('#ffb070'), goldK * 0.8);
    if (!useSun) sun.color.set('#9db4ff');
    sun.intensity = useSun ? cur.sun * dayK : 0.35 * nightK * clear;
    U.uSunDir.value.copy(lightDir);
    U.uSunCol.value.copy(sun.color).multiplyScalar(sun.intensity);
    hemi.color.copy(cur.hemiSky).lerp(tmpC.set('#1b2a4a'), nightK);
    hemi.groundColor.set('#5a6a3a').lerp(tmpC.set('#0b1208'), nightK);
    hemi.intensity = cur.hemi * (0.18 + 0.82 * dayK) + flash * 3.2;

    // 안개 색 = 지평선 색에 가깝게
    scene.fog.color.copy(cur.fog).lerp(tmpC.set('#e3b48c'), goldK * 0.45 * clear).lerp(tmpC.set('#0c1424'), nightK);
    scene.fog.density = cur.fogD;
    renderer.toneMappingExposure = M.lerp(0.55, 0.62, cur.dome) * (1 - nightK * 0.15);

    // 구름
    const cloudCol = tmpC.copy(cur.cloud);
    if (goldK > 0) cloudCol.lerp(new THREE.Color('#ffd2a8'), goldK * 0.5 * clear);
    cloudCol.multiplyScalar(1 - nightK * 0.94);
    const speed = (0.004 + cur.wind * 0.02) * dt;
    const rimK = dayK * clear;
    for (const sp of clouds) {
      const d = sp.userData;
      d.ang += speed * d.speed * (reduced ? 0.2 : 1);
      if (d.ang > 1.4) d.ang -= 2.8;
      sp.position.set(WIDE.pos.x + Math.sin(d.ang) * d.dist, d.h, WIDE.pos.z - Math.cos(d.ang) * d.dist);
      const show = M.smoothstep(cur.cover - d.order, -0.05, 0.12);
      sp.material.opacity = show * (0.75 + cur.dome * 0.2) * (1 - nightK * 0.5);
      // 해 쪽에 있는 구름은 가장자리로 빛이 비쳐 밝아진다
      const rim = rimK > 0 ? Math.pow(Math.max(0, _cv.copy(sp.position).sub(cam.pos).normalize().dot(lightDir)), 6) * rimK : 0;
      sp.material.color.copy(cloudCol).multiplyScalar(1 + rim * 0.45);
      sp.visible = sp.material.opacity > 0.01;
    }

    // 높은 구름층: 흐린 날(구름층 1)엔 하늘을 덮고, 맑은 날엔 옅게. 안개 낀 날은 하늘이 뿌예서 뺀다.
    const overK = M.smoothstep(cur.dome, 0.7, 1.0);
    const cu = cloudLayer.material.uniforms;
    cu.uTime.value = elapsed;
    cu.uSpeed.value = (0.006 + cur.wind * 0.03) * (reduced ? 0.2 : 1);
    cu.uCover.value = Math.min(1, cur.cover * 0.7 + overK * 0.35);
    cu.uOpacity.value = (0.6 + 0.35 * overK) * (1 - M.smoothstep(cur.fogD, 0.025, 0.04)) * (1 - nightK * 0.3);
    cu.uCol.value.copy(cloudCol);
    cu.uShade.value.copy(cloudCol).multiplyScalar(0.62).lerp(_cc.set('#5b6878').multiplyScalar(1 - nightK * 0.9), 0.25);
    cu.uHorizon.value.copy(scene.fog.color);
    cu.uSunDir.value.copy(lightDir);
    cu.uSunCol.value.copy(sun.color).multiplyScalar(rimK * 0.8);
    cu.uFlash.value = flash * 0.5;

    rainbow.material.uniforms.uOpacity.value = cur.rainbow * dayK;
    rainbow.visible = cur.rainbow > 0.01;

    U.uWind.value = cur.wind * (reduced ? 0.35 : 1);
    U.uSnow.value = cur.snowCover;
    U.uWet.value = cur.wet;
    rain.update(cur.rain, cam.pos, camDir(), elapsed, cur.wind);
    snowFx.update(cur.snow, cam.pos, camDir(), elapsed, cur.wind);

    // 번개
    if (cur.lightning > 0.5 && !reduced) {
      nextFlash -= dt;
      if (nextFlash < 0) { flashEnv = 1; nextFlash = 4 + Math.random() * 6; }
    }
    flashEnv = Math.max(0, flashEnv - dt * 2.4);
    flash = flashEnv * (0.55 + 0.45 * Math.abs(Math.sin(elapsed * 23)));

    // 날리는 잎
    const want = Math.round(LOOSE * M.smoothstep(cur.wind, 0.6, 0.95));
    loose.count = reduced ? 0 : want;
    if (loose.count) {
      const dummy = new THREE.Object3D();
      for (let i = 0; i < loose.count; i++) {
        const st = looseState[i];
        st.p.x += (4 + cur.wind * 9) * st.s * dt;
        st.p.y += Math.sin(elapsed * 2 + st.ph) * 0.8 * dt - 0.25 * dt;
        st.p.z += Math.cos(elapsed * 1.3 + st.ph) * 1.2 * dt;
        if (st.p.x > TREE.x + 45 || st.p.y < 0.2) { st.p.set(TREE.x + (Math.random() - 0.5) * 8, 3 + Math.random() * 10, TREE.z + (Math.random() - 0.5) * 12); }
        dummy.position.copy(st.p);
        dummy.rotation.set(st.rx + elapsed * 3 * st.s, elapsed * 2, st.rz + elapsed * 4 * st.s);
        dummy.scale.setScalar(0.32);
        dummy.updateMatrix();
        loose.setMatrixAt(i, dummy.matrix);
      }
      loose.instanceMatrix.needsUpdate = true;
    }
    return { dayK, nightK };
  }

  const _d = new THREE.Vector3();
  function camDir() { return _d.copy(cam.look).sub(cam.pos).normalize(); }

  function makeRain(max) {
    const geo = new THREE.BufferGeometry();
    const r = mulberry32(61), pos = [], end = [], rnd = [];
    for (let i = 0; i < max; i++) {
      const x = r(), y = r(), z = r(), q = r();
      pos.push(x, y, z, x, y, z); end.push(0, 1); rnd.push(q, q);
    }
    geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    geo.setAttribute('aEnd', new THREE.Float32BufferAttribute(end, 1));
    geo.setAttribute('aRand', new THREE.Float32BufferAttribute(rnd, 1));
    const mat = new THREE.ShaderMaterial({
      uniforms: { uTime: { value: 0 }, uAmount: { value: 0 }, uCenter: { value: new THREE.Vector3() }, uWind: { value: 0 }, uWindDir: U.uWindDir },
      vertexShader: `
        uniform float uTime; uniform float uAmount; uniform vec3 uCenter; uniform float uWind; uniform vec3 uWindDir;
        attribute float aEnd; attribute float aRand; varying float vA;
        void main(){
          vec3 box = vec3(36.0, 22.0, 36.0);
          float heavy = clamp(uAmount - 1.0, 0.0, 1.0);
          float speed = 16.0 + heavy * 8.0;
          float s = fract(position.y - uTime * speed * (0.85 + 0.3 * aRand) / box.y);
          vec3 wp = uCenter + vec3((position.x - 0.5) * box.x, (s - 0.5) * box.y, (position.z - 0.5) * box.z);
          float drift = uWind * 0.45;
          wp.xz -= uWindDir.xz * drift * (s - 0.5) * box.y;
          vec3 fall = normalize(vec3(uWindDir.x * drift, -1.0, uWindDir.z * drift));
          wp -= fall * (0.45 + heavy * 0.45) * aEnd;
          float on = step(aRand, min(uAmount, 1.0) * (0.5 + 0.5 * heavy));
          vA = (1.0 - aEnd * 0.85) * on;
          gl_Position = projectionMatrix * viewMatrix * vec4(wp, 1.0);
          if (on < 0.5) gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
        }`,
      fragmentShader: 'varying float vA; void main(){ gl_FragColor = vec4(0.78, 0.83, 0.88, 0.42 * vA); \n#include <colorspace_fragment>\n }',
      transparent: true, depthWrite: false, fog: false, toneMapped: false,
    });
    const mesh = new THREE.LineSegments(geo, mat);
    mesh.frustumCulled = false;
    return {
      mesh,
      setMax(n) { geo.setDrawRange(0, n * 2); },
      update(amount, cpos, cdir, t, wind) {
        mesh.visible = amount > 0.02;
        mat.uniforms.uAmount.value = amount; mat.uniforms.uTime.value = t; mat.uniforms.uWind.value = wind;
        mat.uniforms.uCenter.value.copy(cpos).addScaledVector(cdir, 14);
      },
    };
  }

  function makeSnow(max) {
    const geo = new THREE.BufferGeometry();
    const r = mulberry32(71), pos = [], rnd = [];
    for (let i = 0; i < max; i++) { pos.push(r(), r(), r()); rnd.push(r()); }
    geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    geo.setAttribute('aRand', new THREE.Float32BufferAttribute(rnd, 1));
    const mat = new THREE.ShaderMaterial({
      uniforms: { uTime: { value: 0 }, uAmount: { value: 0 }, uCenter: { value: new THREE.Vector3() }, uWind: { value: 0 }, uWindDir: U.uWindDir, uScale: { value: 1 } },
      vertexShader: `
        uniform float uTime; uniform float uAmount; uniform vec3 uCenter; uniform float uWind; uniform vec3 uWindDir; uniform float uScale;
        attribute float aRand; varying float vA;
        void main(){
          vec3 box = vec3(34.0, 20.0, 34.0);
          float s = fract(position.y - uTime * (0.9 + 0.6 * aRand) / box.y);
          vec3 wp = uCenter + vec3((position.x - 0.5) * box.x, (s - 0.5) * box.y, (position.z - 0.5) * box.z);
          wp.x += sin(uTime * 0.8 + aRand * 40.0) * 0.6 - uWindDir.x * uWind * (s - 0.5) * box.y * 0.6;
          wp.z += cos(uTime * 0.6 + aRand * 25.0) * 0.6;
          vec4 mv = viewMatrix * vec4(wp, 1.0);
          float on = step(aRand, uAmount);
          vA = on;
          gl_PointSize = min(7.0 * uScale, on * (1.0 + aRand * 1.4) * uScale * 38.0 / max(1.0, -mv.z));
          gl_Position = projectionMatrix * mv;
        }`,
      fragmentShader: 'varying float vA; void main(){ float d = length(gl_PointCoord - 0.5); float a = smoothstep(0.5, 0.15, d) * vA * 0.9; gl_FragColor = vec4(1.0, 1.0, 1.0, a); \n#include <colorspace_fragment>\n }',
      transparent: true, depthWrite: false, fog: false, toneMapped: false,
    });
    const mesh = new THREE.Points(geo, mat);
    mesh.frustumCulled = false;
    return {
      mesh,
      setMax(n) { geo.setDrawRange(0, n); },
      update(amount, cpos, cdir, t, wind) {
        mesh.visible = amount > 0.02;
        mat.uniforms.uAmount.value = amount; mat.uniforms.uTime.value = t; mat.uniforms.uWind.value = wind;
        mat.uniforms.uScale.value = renderer.getPixelRatio();
        mat.uniforms.uCenter.value.copy(cpos).addScaledVector(cdir, 12);
      },
    };
  }

  // ---- 전환: 줄기 확대 → 잎 앉기 → 물러나기 --------------------------------------
  const T = { fly0: 0.5, fly1: 1.6, out0: 1.6, out1: 2.4, reveal: 2.1, end: 2.6 };
  function setCam(from, to, k) {
    cam.pos.copy(from.pos).lerp(to.pos, k);
    cam.look.copy(from.look).lerp(to.look, k);
    cam.fov = M.lerp(from.fov, to.fov, k);
  }

  function heroFlight(k) {
    // 화면 왼쪽 밖에서 들어와 가지에 앉는다
    const right = new THREE.Vector3().subVectors(CLOSE.look, CLOSE.pos).cross(new THREE.Vector3(0, 1, 0)).normalize();
    const fwd = new THREE.Vector3().subVectors(CLOSE.look, CLOSE.pos).normalize();
    const p0 = CLOSE.pos.clone().addScaledVector(fwd, 1.3).addScaledVector(right, -1.9).add(new THREE.Vector3(0, 0.8, 0));
    const p1 = p0.clone().addScaledVector(right, 0.9).add(new THREE.Vector3(0, 0.55, 0));
    const p2 = heroRest.position.clone().addScaledVector(right, -0.35).add(new THREE.Vector3(0, 0.45, 0));
    const p3 = heroRest.position;
    const e = easeOut(k), u = 1 - e;
    const p = new THREE.Vector3()
      .addScaledVector(p0, u * u * u).addScaledVector(p1, 3 * u * u * e).addScaledVector(p2, 3 * u * e * e).addScaledVector(p3, e * e * e);
    heroLeaf.position.copy(p);
    const tumble = (1 - e) * (1 - e);
    const q = new THREE.Quaternion().setFromEuler(new THREE.Euler(Math.sin(k * 11) * 1.1 * tumble, k * 9 * tumble, Math.cos(k * 8) * 0.9 * tumble));
    heroLeaf.quaternion.copy(heroRest.quaternion).multiply(q);
    // 날아오는 동안 바람을 받아 잎끝이 앞뒤로 휘청이고 양옆이 오므라졌다 펴진다.
    // 앉는 순간에는 잎끝이 한 번 아래로 눌렸다 돌아온다.
    const air = 1 - e;
    const settle = k > 0.86 ? Math.sin((k - 0.86) / 0.14 * Math.PI) : 0;
    heroShape(heroGeo, Math.sin(k * 17) * 0.2 * air - settle * 0.14, (0.5 + 0.5 * Math.sin(k * 13 + 1)) * 0.16 * air + settle * 0.05);
    heroLeaf.scale.setScalar(0.6);
  }

  function runAnim(dt) {
    if (!anim) return;
    anim.t += dt;
    const t = anim.t;
    if (anim.kind === 'landing') {
      if (t < T.out0) setCam(CLOSE, CLOSE, 0);
      else setCam(CLOSE, WIDE, easeInOut(M.clamp((t - T.out0) / (T.out1 - T.out0), 0, 1)));
      heroLeaf.visible = t >= T.fly0;
      if (t >= T.fly0) heroFlight(M.clamp((t - T.fly0) / (T.fly1 - T.fly0), 0, 1));
      if (!anim.revealed && t >= T.reveal) { anim.revealed = true; anim.onReveal?.(); }
      if (t >= T.end) { const done = anim.onDone; anim = null; done?.(); }
    }
  }

  // ---- 그리기 ----
  function frame() {
    const now = performance.now();
    if (fpsCap && now - lastRender < 1000 / fpsCap - 2) return;
    const dtRaw = clock.getDelta();
    const dt = Math.min(dtRaw, 0.1);
    lastRender = now;
    elapsed += dt;
    U.uTime.value = elapsed;
    // 전환은 실제 시간으로 진행한다. 0.1초 상한을 쓰면 초당 몇 프레임밖에 못 그리는 기기에서
    // 2.6초 전환이 수십 초로 늘어나 대시보드가 늦게 뜬다(프레임이 끊겨 보여도 제시간에 끝난다).
    runAnim(dtRaw);
    applyLook(dt);

    parallax.lerp(parallaxT, 1 - Math.exp(-dt * 2));
    camera.position.copy(cam.pos);
    if (!anim && !reduced) camera.position.add(new THREE.Vector3(parallax.x * 0.5, parallax.y * 0.2, 0));
    camera.lookAt(cam.look);
    if (camera.fov !== cam.fov) { camera.fov = cam.fov; camera.updateProjectionMatrix(); }
    renderer.render(scene, camera);

    // 프레임 재기 + 자동 단계
    stats.frames++; stats.acc += dtRaw;
    if (stats.acc >= 0.5) { stats.fps = stats.frames / stats.acc; stats.frames = 0; stats.acc = 0; opts.onStats?.(info()); }
    if (autoTier && !fpsCap && !anim) {
      stats.measureFrames++;
      if (stats.measureFrames > 30) stats.measureAcc += dtRaw;
      if (stats.measureFrames === 150) {
        const avg = stats.measureAcc / 120 * 1000;
        if (avg > 24 && tier !== 'low') { tier = tier === 'high' ? 'medium' : 'low'; applyTier(); stats.measureFrames = 0; stats.measureAcc = 0; }
        else autoTier = false;
      }
    }
  }

  function info() {
    return { fps: stats.fps, tier, weather: weatherKey, hour: sunState().h, calls: renderer.info.render.calls, triangles: renderer.info.render.triangles, autoTier };
  }

  function loopState() {
    renderer.setAnimationLoop(paused || hidden ? null : frame);
    if (paused && !hidden) { clock.getDelta(); frame(); }
  }
  const onVis = () => { hidden = document.hidden; clock.getDelta(); loopState(); };
  document.addEventListener('visibilitychange', onVis);
  const onResize = () => { resize(); if (paused) frame(); };
  addEventListener('resize', onResize);
  const onMove = (e) => parallaxT.set(e.clientX / innerWidth - 0.5, -(e.clientY / innerHeight - 0.5));
  addEventListener('pointermove', onMove);

  applyTier();
  // 처음엔 바로 그 날씨로
  applyLook(0);
  Object.assign(cur, toParams(WEATHER[weatherKey]));
  loopState();

  return {
    landing: perch,
    // wind(0~1): 실제 풍속. 날씨 고유 바람보다 세면 그만큼 더 흔들린다(강풍은 다른 날씨에 겹쳐 적용)
    setWeather(key, { instant = false, wind = null } = {}) {
      if (!WEATHER[key]) return;
      weatherKey = key; target = toParams(WEATHER[key]);
      if (typeof wind === 'number' && wind > target.wind) target.wind = Math.min(1, wind);
      if (instant || reduced) Object.assign(cur, toParams(WEATHER[key]), { wind: target.wind });
      nextFlash = 1.2;
      if (paused) frame();
    },
    setHour(h) { hourOverride = h; if (paused) frame(); },
    setTier(t) { if (t === 'auto') { autoTier = true; stats.measureFrames = 0; stats.measureAcc = 0; return; } autoTier = false; tier = t; applyTier(); if (paused) frame(); },
    setFpsCap(n) { fpsCap = n || 0; },
    setPaused(p) { paused = !!p; loopState(); },
    setView(v) { anim = null; const s = v === 'close' ? CLOSE : WIDE; setCam(s, s, 0); heroLeaf.visible = v === 'close' ? false : heroLeaf.visible; if (paused) frame(); },
    /** 전환 건너뛰기: 바로 전체 장면, 잎은 가지에 앉은 상태 */
    skip() {
      if (!anim) return;
      const a = anim; anim = null;
      setCam(WIDE, WIDE, 0); heroFlight(1); heroLeaf.visible = true;
      if (!a.revealed) a.onReveal?.();
      a.onDone?.();
      if (paused) frame();
    },
    playLanding({ onReveal, onDone } = {}) {
      if (reduced) { setCam(WIDE, WIDE, 0); heroFlight(1); heroLeaf.visible = true; onReveal?.(); onDone?.(); return; }
      heroLeaf.visible = false;
      clock.getDelta(); // 전환 시간은 지금부터 잰다
      anim = { kind: 'landing', t: 0, onReveal, onDone };
      if (paused) { paused = false; loopState(); }
    },
    info,
    dispose() {
      renderer.setAnimationLoop(null);
      document.removeEventListener('visibilitychange', onVis);
      removeEventListener('resize', onResize);
      removeEventListener('pointermove', onMove);
      scene.traverse((o) => {
        o.geometry?.dispose();
        const ms = Array.isArray(o.material) ? o.material : o.material ? [o.material] : [];
        for (const m of ms) { m.map?.dispose(); m.normalMap?.dispose(); m.dispose(); }
      });
      barkMap.dispose();
      U.uGroundTex.value.dispose();
      renderer.dispose();
    },
  };
}
