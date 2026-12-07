// 들판 위 큰 나무 3D 장면. 교사 로그인 전환과 대시보드 배경에 쓴다 (teacher-meadow.js가 불러옴).
// 시험판: experiments/meadow-3d/ · 계획: docs/design/login-leaf-transition-plan.md
// three.js r170 (MIT) — vendor/three/ (예제 모듈의 'three' 가져오기를 상대 경로로 바꿔 둠)
// 외부 모델·텍스처 없이 코드로만 만든다: 나무(절차적 생성), 잔디(인스턴싱 + 바람), 하늘(Sky), 날씨 효과,
// 나무 앞 소품(바위·그루터기·들꽃), 먼 나무 줄, 땅 무늬.
import * as THREE from './vendor/three/three.module.min.js';
import { Sky } from './vendor/three/addons/objects/Sky.js';
import { ImprovedNoise } from './vendor/three/addons/math/ImprovedNoise.js';
import { mergeGeometries, mergeVertices } from './vendor/three/addons/utils/BufferGeometryUtils.js';
// 착륙의 길(순수 계산, 시험은 tests/test_meadow_landing_path.js)
import { landingTimeline, landingWobble, makeLandingPath, projectPoint } from './meadow-landing-path.js';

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
  high:   { grass: 60000, leaf: 1.0,  shadow: 2048, dpr: 2,    rain: 6000, snow: 4000, radial: 1, cloudOct: 5, glass: 'refract', glassDrops: 420, glassFlakes: 160 },
  medium: { grass: 26000, leaf: 0.75, shadow: 1024, dpr: 1.5,  rain: 3000, snow: 2200, radial: 1, cloudOct: 4, glass: 'overlay', glassDrops: 260, glassFlakes: 100 },
  low:    { grass: 9000,  leaf: 0.4,  shadow: 0,    dpr: 1,    rain: 1400, snow: 1000, radial: 0, cloudOct: 3, glass: 'off', glassDrops: 0, glassFlakes: 0 },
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

// ---- 창유리 물방울·눈송이 시뮬레이션 (three에 의존하지 않는 순수 2D 값) ----------------
// 방식: codrops/RainEffect 와 같은 "물 지도" 접근(방울을 작은 2D 캔버스에 법선·두께로 그려 두고 화면 합성 때 굴절).
// 코드는 가져오지 않고 방식만 참고해 처음부터 썼다(라이선스가 분명하지 않음). 배경 합성(createMeadowScene)과 카드 방울(createCardGlass)이 함께 쓴다.
// 길이는 시뮬레이션 픽셀(= CSS 픽셀 × scale). dt는 초. 난수는 seed로 결정되고 step 안에서만 소비한다.
class GlassDrops {
  constructor({ seed = 1, maxDrops = 420, maxFlakes = 160, scale = 0.5, density = 1, sizeMin = 2, sizeMax = 8, bigChance = 0.04,
    slideAt = 6.5, slideChance = 0, maxSlideFrac = 0, snowMin = 8, snowMax = 20, snowTopBias = 0, areaClamp = [0.5, 2.2], minCount = 0 } = {}) {
    this.rand = mulberry32(seed);
    Object.assign(this, { maxDrops, maxFlakes, scale, density, sizeMin, sizeMax, bigChance, slideAt, slideChance, maxSlideFrac, snowMin, snowMax, snowTopBias, areaClamp, minCount });
    this.cw = 0; this.ch = 0; this.w = 0; this.h = 0;
    this.drops = []; this.flakes = []; this.streaks = [];
    this.dropAcc = 0; this.flakeAcc = 0; this.stillKey = null;
  }

  static makeCanvas(w, h) {
    const c = document.createElement('canvas');
    c.width = w; c.height = h;
    return c;
  }

  /** 미리 그린 스프라이트: 물방울 8단계 두께(반구 법선)와 눈송이 모양 4가지 */
  static sprites() {
    if (GlassDrops._sp) return GlassDrops._sp;
    const N = 64, mk = GlassDrops.makeCanvas;
    const water = mk(N * 16, N), wx = water.getContext('2d'), img = wx.createImageData(N, N);
    for (let b = 0; b < 16; b++) { // B 채널 = 반지름(CSS px)/16: 합성 셰이더가 굴절 오프셋을 방울 반지름에 비례시킨다
      const thick = Math.round((b + 1) / 16 * 255);
      for (let y = 0; y < N; y++) {
        for (let x = 0; x < N; x++) {
          const dx = (x + 0.5 - N / 2) / (N / 2), dy = (y + 0.5 - N / 2) / (N / 2), d = Math.hypot(dx, dy), i = (y * N + x) * 4;
          img.data[i] = Math.round(128 + 127 * dx * Math.min(1, 1 / Math.max(d, 1)));
          img.data[i + 1] = Math.round(128 + 127 * dy * Math.min(1, 1 / Math.max(d, 1)));
          img.data[i + 2] = thick;
          img.data[i + 3] = d >= 1 ? 0 : Math.round(255 * Math.min(1, (1 - d) * 10));
        }
      }
      wx.putImageData(img, b * N, 0);
    }
    const flake = mk(N * 4, N), fx = flake.getContext('2d');
    const hex = (r) => { fx.beginPath(); for (let a = 0; a < 6; a++) { const t = a * Math.PI / 3; fx.lineTo(Math.cos(t) * r, Math.sin(t) * r); } fx.closePath(); };
    fx.strokeStyle = '#fff'; fx.fillStyle = '#fff'; fx.lineCap = 'round'; fx.lineJoin = 'round';
    for (let v = 0; v < 4; v++) {
      fx.save();
      fx.translate(v * N + N / 2, N / 2);
      if (v === 0) { // 가지 달린 별
        fx.lineWidth = 3.2;
        for (let a = 0; a < 6; a++) {
          fx.save(); fx.rotate(a * Math.PI / 3);
          fx.beginPath(); fx.moveTo(0, 0); fx.lineTo(28, 0);
          for (const [p, l] of [[12, 9], [20, 6]]) { fx.moveTo(p, 0); fx.lineTo(p + l * 0.6, l * 0.8); fx.moveTo(p, 0); fx.lineTo(p + l * 0.6, -l * 0.8); }
          fx.stroke(); fx.restore();
        }
      } else if (v === 1) { // 6갈래 별 + 육각 가운데
        fx.lineWidth = 4;
        for (let a = 0; a < 6; a++) {
          fx.save(); fx.rotate(a * Math.PI / 3);
          fx.beginPath(); fx.moveTo(0, 0); fx.lineTo(24, 0); fx.stroke();
          fx.beginPath(); fx.arc(26, 0, 3.4, 0, Math.PI * 2); fx.fill(); fx.restore();
        }
        fx.lineWidth = 3; hex(9); fx.stroke();
      } else if (v === 2) { // 뭉친 송이
        for (const [px, py, pr] of [[0, 0, 12], [-12, -6, 9], [11, -8, 9], [-8, 11, 9], [12, 9, 8], [0, -15, 7]]) { fx.beginPath(); fx.arc(px, py, pr, 0, Math.PI * 2); fx.fill(); }
      } else { // 육각 판
        fx.globalAlpha = 0.55; hex(21); fx.fill(); fx.globalAlpha = 1;
        fx.lineWidth = 3; hex(21); fx.stroke(); hex(11); fx.stroke();
        fx.beginPath(); for (let a = 0; a < 6; a++) { fx.moveTo(0, 0); fx.lineTo(Math.cos(a * Math.PI / 3) * 21, Math.sin(a * Math.PI / 3) * 21); } fx.stroke();
      }
      fx.restore();
    }
    const shade = mk(N * 4, N), sx = shade.getContext('2d'); // 눈송이 그림자(옅은 푸른색) 판
    sx.drawImage(flake, 0, 0); sx.globalCompositeOperation = 'source-in'; sx.fillStyle = 'rgb(140,180,225)'; sx.fillRect(0, 0, N * 4, N);
    GlassDrops._sp = { water, flake, shade, N };
    return GlassDrops._sp;
  }

  /** CSS 크기가 바뀌면 시뮬레이션 크기도 바꾸고 기존 방울은 비율대로 옮긴다. scale을 바꾸면 CSS 크기는 그대로 둔다. */
  resize(cssW, cssH, scale = this.scale) {
    const w = Math.max(1, Math.round(cssW * scale)), h = Math.max(1, Math.round(cssH * scale));
    if (this.w && (w !== this.w || h !== this.h || scale !== this.scale)) {
      const fx = w / this.w, fy = h / this.h, fr = scale / this.scale;
      for (const d of this.drops) { d.x *= fx; d.y *= fy; d.sx *= fx; d.sy *= fy; d.r *= fr; d.ev *= fr * fr; d.nextBead *= fr; d.trail *= fr; d.vy *= fr; d.travel *= fr; d.maxTravel *= fy; }
      for (const f of this.flakes) { f.x *= fx; f.y *= fy; f.s *= fr; }
      for (const s of this.streaks) { s.x0 *= fx; s.x1 *= fx; s.y0 *= fy; s.y1 *= fy; s.w *= fr; }
    }
    this.cw = cssW; this.ch = cssH; this.scale = scale; this.w = w; this.h = h;
  }

  clear() { this.drops.length = 0; this.flakes.length = 0; this.streaks.length = 0; this.dropAcc = 0; this.flakeAcc = 0; this.stillKey = null; }
  empty() { return !this.drops.length && !this.flakes.length && !this.streaks.length; }
  count() { return { drops: this.drops.length, flakes: this.flakes.length }; }
  _areaF() { return Math.min(this.areaClamp[1], Math.max(this.areaClamp[0], this.cw * this.ch / (1280 * 720))); }
  _gap() { return (7 + this.rand() * 9) * this.scale; }

  _make(x, y, rCss, slide) {
    const r = rCss * this.scale, life = (8 + this.rand() * 12) * Math.sqrt(Math.max(1, rCss / 3));
    return { x, y, r, vy: 0, slide: !!slide, trail: 0, nextBead: this._gap(), age: 0, ev: r * r / life, travel: 0,
      maxTravel: this.maxSlideFrac > 0 ? this.maxSlideFrac * this.h : Infinity, pause: 0, sx: x, sy: y, dead: false };
  }

  /** 겹친 두 방울: 면적을 더해 큰 쪽 위치에 하나로. 이긴 쪽을 돌려주고 진 쪽은 dead */
  _merge(a, b) {
    const win = a.r >= b.r ? a : b, lose = win === a ? b : a;
    win.r = Math.sqrt(a.r * a.r + b.r * b.r);
    win.ev = a.ev + b.ev;
    if (!win.slide && win.r / this.scale > this.slideAt) { win.slide = true; win.sx = win.x; win.sy = win.y; }
    lose.dead = true;
    return win;
  }

  _spawnDrop(rain) {
    const r = this.rand, big = r() < this.bigChance * rain;
    const rc = big ? 9 + r() * 6 : this.sizeMin + (this.sizeMax - this.sizeMin) * Math.pow(r(), 1.4);
    const d = this._make(r() * this.w, r() * this.h, rc, rc > this.slideAt);
    if (this.slideChance > 0 && !d.slide && r() < this.slideChance) d.slide = true;
    for (let i = 0; i < this.drops.length; i++) {
      const e = this.drops[i];
      if (e.slide || Math.hypot(e.x - d.x, e.y - d.y) >= (e.r + d.r) * 0.85) continue;
      if (this._merge(e, d) === d) { this.drops[i] = d; d.dead = false; }
      return;
    }
    this.drops.push(d);
  }

  _spawnFlake() {
    const r = this.rand, k = this.scale;
    const s = (this.snowMin + (this.snowMax - this.snowMin) * Math.pow(r(), 0.9)) * k;
    const top = r() < this.snowTopBias, y = (top ? 0.35 : 1) * r() * this.h;
    this.flakes.push({ x: r() * this.w, y, s, rot: r() * Math.PI * 2, sprite: Math.floor(r() * 4), stay: 3 + r() * 4, melt: 0, meltDur: 2 + r(), began: false });
  }

  /** 움직임 줄이기·정지: 정해진 수만큼 흩뿌려 두고 그대로 둔다 */
  _layout(rain, snow, spawn) {
    this.clear();
    this.stillKey = rain.toFixed(2) + '|' + snow.toFixed(2);
    if (!spawn) return;
    const r = this.rand, k = this.scale, area = this._areaF() * this.density;
    const nd = rain > 0.02 ? Math.round(Math.min(this.maxDrops * 0.6, Math.max(this.minCount, 120 * Math.pow(rain, 1.1) * area))) : 0;
    for (let i = 0; i < nd; i++) {
      const rc = r() < this.bigChance * rain ? 9 + r() * 6 : this.sizeMin + (this.sizeMax - this.sizeMin) * Math.pow(r(), 1.4);
      const d = this._make(r() * this.w, r() * this.h, rc, false);
      this.drops.push(d);
      if (rc >= 4 && this.slideChance === 0 && r() < 0.15) { // 흐르다 멈춘 자국: 구불구불, 위로 갈수록 가늘고 옅게, 중간중간 끊겨 잔방울
        const len = Math.min(30 + r() * 90, 0.2 * this.ch), n = Math.max(2, Math.round(len / 9));
        let x = d.x, y = d.y;
        for (let j = 0; j < n; j++) {
          const f = j / n, nx = x + (r() - 0.5) * 3 * k, ny = y - 9 * k;
          if (r() < 0.22) this.drops.push(this._make(nx, ny, 0.9 + r() * 0.9, false)); // 끊긴 자리의 잔방울
          else this.streaks.push({ x0: nx, y0: ny, x1: x, y1: y, w: Math.min(2, Math.max(1, rc * 0.3)) * (1 - 0.55 * f) * k, life: 0.85 * (1 - 0.6 * f) });
          x = nx; y = ny;
        }
      }
    }
    const nf = snow > 0.02 ? Math.round(Math.min(this.maxFlakes * 0.6, Math.max(this.minCount, 48 * snow * area))) : 0;
    for (let i = 0; i < nf; i++) {
      const s = (this.snowMin + (this.snowMax - this.snowMin) * Math.pow(r(), 0.9)) * k, top = r() < this.snowTopBias;
      this.flakes.push({ x: r() * this.w, y: (top ? 0.35 : 1) * r() * this.h, s, rot: r() * Math.PI * 2, sprite: Math.floor(r() * 4), stay: 1e9, melt: 0, meltDur: 3, began: false });
    }
  }

  /** rain 0~2, snow 0~1, wind 0~1. still면 위치를 고정, spawn=false면 새로 만들지 않음 */
  step(dt, { rain = 0, snow = 0, wind = 0, still = false, spawn = true } = {}) {
    if (!(this.w > 0)) return;
    dt = Math.min(Math.max(dt, 0), 0.1);
    if (still) {
      const key = rain.toFixed(2) + '|' + snow.toFixed(2);
      if (key !== this.stillKey || (!spawn && !this.empty())) this._layout(rain, snow, spawn);
      return;
    }
    this.stillKey = null;
    const k = this.scale, area = this._areaF() * this.density;
    if (spawn && rain > 0.02) {
      this.dropAcc += 3.5 * Math.pow(rain, 1.32) * area * dt;
      for (let n = 0; this.dropAcc >= 1 && n < 12; n++) { this.dropAcc -= 1; this._spawnDrop(rain); }
      this.dropAcc = Math.min(this.dropAcc, 1);
    }
    if (spawn && snow > 0.02) {
      this.flakeAcc += 6.5 * snow * area * dt;
      for (let n = 0; this.flakeAcc >= 1 && n < 6; n++) { this.flakeAcc -= 1; if (this.flakes.length < this.maxFlakes) this._spawnFlake(); }
      this.flakeAcc = Math.min(this.flakeAcc, 1);
    }

    // 눈송이: 머문다 → 녹기 시작하며 그 자리에 물방울 → 사라진다
    const fl = this.flakes;
    for (let i = fl.length - 1; i >= 0; i--) {
      const f = fl[i];
      if (!f.began) {
        f.stay -= dt;
        if (f.stay <= 0) { f.began = true; this.drops.push(this._make(f.x, f.y, 2.5 + 0.2 * f.s / k, false)); }
      } else {
        f.melt += dt / f.meltDur;
        if (f.melt >= 1) fl.splice(i, 1);
      }
    }

    // 방울: 정지한 것은 마르고, 흐르는 것은 흘러 내려간다
    const dr = this.drops, evMul = rain > 0.02 ? 1 : 2, tilt = Math.tan(Math.min(1, Math.max(0, wind)) * 0.349);
    const minA = (0.8 * k) * (0.8 * k), stopR = (this.slideAt > 50 ? 0.8 : 3) * k;
    for (let i = dr.length - 1; i >= 0; i--) {
      const d = dr[i];
      if (d.dead) continue;
      d.age += dt;
      if (!d.slide) {
        const a = d.r * d.r - d.ev * evMul * dt;
        if (a <= minA) d.dead = true; else d.r = Math.sqrt(a);
        continue;
      }
      if (d.pause > 0) { d.pause -= dt; d.vy *= Math.max(0, 1 - dt * 8); }
      else {
        d.vy += ((14 + 9 * d.r / k) * k * (0.6 + 0.8 * this.rand()) - d.vy) * Math.min(1, dt * 5);
        if (this.rand() < dt * 0.9) d.pause = 0.08 + this.rand() * 0.45;
      }
      const dy = d.vy * dt, dx = dy * tilt + (this.rand() - 0.5) * 0.25 * dy;
      d.x += dx; d.y += dy; d.travel += dy; d.trail += dy;
      if (Math.hypot(d.x - d.sx, d.y - d.sy) >= 9 * k) {
        if (this.streaks.length >= 160) this.streaks.shift();
        if (this.rand() < 0.2) this.drops.push(this._make(d.x, d.y - d.r, 0.9 + this.rand() * 0.9, false)); // 끊김: 작은 잔방울로 이어진다
        else this.streaks.push({ x0: d.sx, y0: d.sy, x1: d.x, y1: d.y, w: Math.min(2, Math.max(1, d.r / k * 0.3)) * k, life: 1 });
        d.sx = d.x; d.sy = d.y;
      }
      if (d.trail >= d.nextBead) {
        d.trail = 0; d.nextBead = this._gap();
        const br = (1 + this.rand() * 1.5) * k;
        if (d.r > br * 1.3) {
          dr.push(this._make(d.x + (this.rand() - 0.5) * d.r * 0.6, d.y - (d.r + br) * 0.95, br / k, false));
          d.r = Math.sqrt(Math.max(0, d.r * d.r - br * br));
        }
      }
      for (let j = 0; j < dr.length; j++) {
        const o = dr[j];
        if (o === d || o.dead || Math.hypot(o.x - d.x, o.y - d.y) >= (o.r + d.r) * 0.85) continue;
        if (!o.slide) { d.r = Math.sqrt(d.r * d.r + o.r * o.r * 0.9); o.dead = true; }
        else if (this._merge(d, o) === o) break;
      }
      if (d.dead) continue;
      if (d.travel >= d.maxTravel || d.r < stopR) { d.slide = false; d.vy = 0; }
      if (d.y - d.r > this.h || d.x - d.r > this.w || d.x + d.r < 0) d.dead = true;
    }
    let n = 0;
    for (let i = 0; i < dr.length; i++) if (!dr[i].dead) dr[n++] = dr[i];
    dr.length = n;
    while (dr.length > this.maxDrops) { // 가장 작은(흐르는 것은 마지막까지 남김)·오래된 것부터
      let mi = 0, mv = Infinity;
      for (let i = 0; i < dr.length; i++) { const v = dr[i].r + (dr[i].slide ? 1e3 : 0) - dr[i].age * 0.001; if (v < mv) { mv = v; mi = i; } }
      dr.splice(mi, 1);
    }
    if (fl.length > this.maxFlakes) fl.splice(0, fl.length - this.maxFlakes);
    const st = this.streaks;
    for (let i = st.length - 1; i >= 0; i--) { st[i].life -= dt / 0.9; if (st[i].life <= 0) st.splice(i, 1); }
  }

  /** 물 지도(R·G = 법선 x·y, B = 두께, A = 덮임)와 눈 지도(흰 송이)를 그린다. 둘 다 시뮬레이션 크기 */
  draw(waterCtx, snowCtx, snowScale = this.scale) {
    const k = this.scale, S = (this.drops.length || this.flakes.length) ? GlassDrops.sprites() : null;
    if (waterCtx) {
      waterCtx.clearRect(0, 0, this.w, this.h);
      waterCtx.lineCap = 'round';
      for (const s of this.streaks) { // 물줄기 자국: 양옆이 살짝 솟은 가는 선
        const b = Math.round(255 * 0.15 * (0.4 + 0.6 * s.life)), lw = Math.max(0.8, s.w * 0.6 * (0.5 + 0.5 * s.life)), o = lw * 0.55;
        waterCtx.lineWidth = lw;
        waterCtx.strokeStyle = `rgb(25,128,${b})`; waterCtx.beginPath(); waterCtx.moveTo(s.x0 - o, s.y0); waterCtx.lineTo(s.x1 - o, s.y1); waterCtx.stroke();
        waterCtx.strokeStyle = `rgb(231,128,${b})`; waterCtx.beginPath(); waterCtx.moveTo(s.x0 + o, s.y0); waterCtx.lineTo(s.x1 + o, s.y1); waterCtx.stroke();
      }
      if (S) {
        const N = S.N;
        for (let pass = 0; pass < 2; pass++) { // 정지한 방울 먼저, 흐르는 방울을 위에
          for (const d of this.drops) {
            if (d.slide !== (pass === 1)) continue;
            const rr = Math.max(d.r, 0.8), b = Math.min(15, Math.max(0, Math.floor(d.r / k)));
            if (d.slide) {
              waterCtx.drawImage(S.water, b * N, 0, N, N, d.x - rr * 0.5, d.y - rr * 3.1, rr, rr * 2.2);
              waterCtx.drawImage(S.water, b * N, 0, N, N, d.x - rr, d.y - rr * 1.15, rr * 2, rr * 2.5);
            } else waterCtx.drawImage(S.water, b * N, 0, N, N, d.x - rr, d.y - rr, rr * 2, rr * 2);
          }
        }
      }
    }
    if (snowCtx) {
      const q = snowScale / k; // 눈 지도는 물 지도와 따로 더 큰 배율로 그린다(시뮬레이션 좌표는 그대로)
      snowCtx.clearRect(0, 0, this.cw * snowScale + 1, this.ch * snowScale + 1);
      if (S && this.flakes.length) {
        const N = S.N;
        for (const f of this.flakes) {
          const a = 1 - f.melt, sz = Math.max(2, f.s * q * (1 - 0.45 * f.melt)), c = Math.cos(f.rot), s = Math.sin(f.rot), al = a * a * (3 - 2 * a);
          snowCtx.globalAlpha = al * 0.4; // 유리 위 얼음 느낌: 아래 오른쪽으로 옅은 푸른 그림자
          snowCtx.setTransform(c, s, -s, c, f.x * q + sz * 0.1, f.y * q + sz * 0.13);
          snowCtx.drawImage(S.shade, f.sprite * N, 0, N, N, -sz / 2, -sz / 2, sz, sz);
          snowCtx.globalAlpha = al;
          snowCtx.setTransform(c, s, -s, c, f.x * q, f.y * q);
          snowCtx.drawImage(S.flake, f.sprite * N, 0, N, N, -sz / 2, -sz / 2, sz, sz);
        }
        snowCtx.setTransform(1, 0, 0, 1, 0, 0);
        snowCtx.globalAlpha = 1;
      }
    }
  }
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
async function leafTextures(hero = false, slice = null) {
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
  const veins = async (ctx, mid, side, style, netStyle) => {
    ctx.strokeStyle = style; ctx.lineCap = 'round';
    for (let i = 0; i < 6; i++) { // 가운데 맥은 끝으로 갈수록 가늘게
      ctx.lineWidth = mid * sc * (1 - i / 7);
      ctx.beginPath(); ctx.moveTo(cx, by - L * i / 6 + 1); ctx.lineTo(cx, by - L * (i + 1) / 6 * 0.97); ctx.stroke();
    }
    for (let k = 0; k < 9; k++) {
      if (slice) await slice();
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
    if (slice) await slice();
    if (net.length) {
      ctx.strokeStyle = netStyle; ctx.lineWidth = 0.8 * sc;
      ctx.beginPath();
      for (const [a, b, c2, d2] of net) { ctx.moveTo(a, b); ctx.lineTo(c2, d2); }
      ctx.stroke();
    }
  };
  // 색
  if (slice) await slice();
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
  await veins(x, 5, 2.2, hero ? 'rgba(220,245,165,0.85)' : 'rgba(250,250,210,0.75)', 'rgba(205,240,150,0.22)');
  if (hero) { outline(x); x.lineWidth = 2.4 * sc; x.strokeStyle = 'rgba(215,240,160,0.45)'; x.stroke(); } // 얇고 밝은 잎 테두리
  x.restore();
  if (slice) await slice();
  // 잎자루
  x.fillStyle = hero ? '#8fb04c' : '#cfc58f';
  // 멀리서도(밉맵) 투명 처리에 사라지지 않게 넉넉히 굵게
  x.beginPath(); x.moveTo(cx - 7 * sc, H); x.lineTo(cx - 4 * sc, by + 4 * sc); x.lineTo(cx + 4 * sc, by + 4 * sc); x.lineTo(cx + 7 * sc, H); x.closePath(); x.fill();
  // 요철: 잎맥은 살짝 파인 홈
  if (slice) await slice();
  hx.fillStyle = '#808080'; hx.fillRect(0, 0, W, H);
  hx.filter = `blur(${1.2 * sc}px)`;
  await veins(hx, 6, 2.8, '#4a4a4a', '#6c6c6c');
  hx.filter = 'none';
  if (slice) await slice();
  const src = hx.getImageData(0, 0, W, H).data, out = hx.createImageData(W, H), d = out.data;
  const hAt = (px, py) => src[(Math.min(H - 1, Math.max(0, py)) * W + Math.min(W - 1, Math.max(0, px))) * 4] / 255;
  const k = 3 * sc;
  for (let py = 0; py < H; py++) {
    if (slice && (py & 31) === 0) await slice(); // 큰 요철 지도는 줄 몇 개마다 브라우저에 넘긴다(결과는 같다)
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
async function barkTexture(slice = null) {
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
  if (slice) await slice();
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
  if (slice) await slice();
  // 판을 비스듬히 가르는 잔금
  for (let i = 0; i < 240; i++) {
    const x0 = r() * W, y0 = r() * H, dx = (r() - 0.5) * 30, dy = 6 + r() * 30, w = 1.5 + r() * 2.5;
    wrapped(() => { hx.strokeStyle = 'rgba(40,40,40,0.55)'; hx.lineWidth = w; hx.beginPath(); hx.moveTo(x0, y0); hx.lineTo(x0 + dx, y0 + dy); hx.stroke(); });
  }
  if (slice) await slice();
  // 살짝 흐리게 해 골 가장자리를 둥글린다
  const tmp = document.createElement('canvas'); tmp.width = W; tmp.height = H;
  const tx = tmp.getContext('2d');
  tx.filter = 'blur(1.6px)';
  for (const ox of [-W, 0, W]) for (const oy of [-H, 0, H]) tx.drawImage(hc, ox, oy);
  hx.clearRect(0, 0, W, H); hx.drawImage(tmp, 0, 0);
  if (slice) await slice();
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
    if (slice && (py & 31) === 0) await slice();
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
export async function createMeadowScene(canvas, opts = {}) {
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
  renderer.info.autoReset = false; // 유리 합성까지 한 프레임의 그리기 횟수로 센다 (drawFrame 에서 reset)

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(45, 16 / 9, 0.05, 3000);
  const U = {
    uTime: { value: 0 }, uWind: { value: 0.3 }, uWindDir: { value: new THREE.Vector3(1, 0, 0.25).normalize() },
    uSnow: { value: 0 }, uWet: { value: 0 },
    uSunDir: { value: new THREE.Vector3(0, 1, 0) }, uSunCol: { value: new THREE.Color(0, 0, 0) }, uTreeXZ: { value: new THREE.Vector2() },
    uGroundTex: { value: null },
  };

  // 장면 만들기는 큰 덩어리마다 브라우저에 한 번씩 넘겨 준다(긴 작업 하나가 화면을 오래 막지 않게). 장면 모양은 그대로다.
  // setTimeout 0 을 쓴다: requestAnimationFrame 은 숨은 탭에서 멈춘다.
  // 만드는 도중 opts.signal(AbortSignal) 또는 opts.isCancelled() 가 취소를 알리면 지금까지 만든 것을 걷어내고 null 을 돌려준다.
  const yieldTask = () => new Promise((resolve) => setTimeout(resolve, 0));
  const isCancelled = () => !!(opts.signal?.aborted || opts.isCancelled?.());
  let listening = false;
  function abortBuild() {
    renderer.setAnimationLoop(null);
    if (listening) {
      document.removeEventListener('visibilitychange', onVis);
      removeEventListener('resize', onResize);
      removeEventListener('pointermove', onMove);
    }
    scene.traverse((o) => {
      o.geometry?.dispose();
      const ms = Array.isArray(o.material) ? o.material : o.material ? [o.material] : [];
      for (const m of ms) { m.map?.dispose(); m.normalMap?.dispose(); m.dispose(); }
    });
    U.uGroundTex.value?.dispose();
    renderer.dispose();
  }
  // 한 덩어리 안에서도 SLICE_MS 를 넘기면 고리 중간에서 한 번 더 넘겨 준다(결과는 같고 넘기는 자리만 다르다)
  const SLICE_MS = 40;
  let sliceStart = performance.now();
  const due = () => performance.now() - sliceStart > SLICE_MS;
  const slice = async () => { if (due()) { await yieldTask(); sliceStart = performance.now(); } };
  async function step() {
    await yieldTask();
    sliceStart = performance.now();
    if (!isCancelled()) return false;
    abortBuild();
    return true;
  }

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
  if (await step()) return null;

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
  if (await step()) return null;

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
  if (await step()) return null;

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
      if ((i & 255) === 0 && due() && await step()) return null;
    }
    groundGeo.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
    if (await step()) return null;
    groundGeo.computeVertexNormals();
  }
  if (await step()) return null;
  U.uGroundTex.value = groundTexture();
  const ground = new THREE.Mesh(groundGeo, patch(new THREE.MeshLambertMaterial({ vertexColors: true }), U, 'ground'));
  ground.receiveShadow = true;
  scene.add(ground);
  if (await step()) return null;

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

  // 둘레 나무(LEAF-6): 착륙 연출 동안 카메라가 부채꼴 밖을 볼 때만 켠다. 모양·재질은 farTrees 와 함께 쓴다.
  // 난수 씨앗을 따로 써서 farTrees 의 흐름에 끼어들지 않는다. 각도만 부채꼴(|a| <= 1.15) 바깥에서 뽑는다.
  const fanHalf = 1.15;
  const ringMax = Math.round(farMax * (Math.PI * 2 - fanHalf * 2) / (fanHalf * 2));
  const farRing = new THREE.InstancedMesh(farTrees.geometry, farTrees.material, ringMax);
  {
    const r = mulberry32(74), dummy = new THREE.Object3D(), c = new THREE.Color();
    const span = Math.PI * 2 - fanHalf * 2;
    const ringGuard = Math.round(40000 * span / (fanHalf * 2));
    let n = 0, guard = 0;
    while (n < ringMax && guard++ < ringGuard) {
      const a = fanHalf + r() * span, d = 230 + r() * 170;
      const ca = Math.cos(a), sa = Math.sin(a);
      const x = WIDE.pos.x + (fwd.x * ca - fwd.z * sa) * d, z = WIDE.pos.z + (fwd.x * sa + fwd.z * ca) * d;
      if (Math.abs(x) > 440 || Math.abs(z) > 440) continue;
      const grove = noise.noise(x * 0.012, 3.3, z * 0.012), hedge = Math.abs(noise.noise(x * 0.006, 8.8, z * 0.006));
      if (!(grove > 0.18 || hedge < 0.025)) continue;
      const s = 2.6 + r() * 2.8;
      dummy.position.set(x, heightAt(x, z) - 0.6, z);
      dummy.rotation.set(0, r() * 6.28, 0);
      dummy.scale.set(s * (0.9 + r() * 0.4), s * (0.85 + r() * 0.5), s * (0.9 + r() * 0.4));
      dummy.updateMatrix();
      farRing.setMatrixAt(n, dummy.matrix);
      c.setHSL(0.25 + r() * 0.07, 0.2 + r() * 0.15, 0.62 + r() * 0.25);
      farRing.setColorAt(n, c);
      n++;
    }
    farRing.count = n;
    farRing.userData.n = n;
  }
  farRing.visible = false;
  scene.add(farRing);
  /** 둘레 나무 켜고 끄기(착륙 연출 동안만 켠다). 끄는 때 카메라는 WIDE 라 부채꼴 밖 나무는 화면 밖이다. */
  const setFarRing = (on) => { farRing.visible = !!on; };
  if (await step()) return null;

  // 나무
  const tierStart = opts.tier && opts.tier !== 'auto' ? opts.tier : guessTier();
  const tree = buildTree(opts.seed ?? 20261108, TIERS[tierStart].radial);
  if (await step()) return null;
  const bark = await barkTexture(slice);
  const barkMap = bark.map;
  const trunk = new THREE.Mesh(tree.geometry, patch(new THREE.MeshLambertMaterial({ map: barkMap, normalMap: bark.normal, color: 0xe6dccd, emissive: 0x1a140e }), U, 'bark'));
  trunk.castShadow = true; trunk.receiveShadow = true;
  const treeGroup = new THREE.Group();
  treeGroup.position.copy(TREE);
  treeGroup.rotation.y = 0.4;
  treeGroup.add(trunk);
  scene.add(treeGroup);
  if (await step()) return null;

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
  const leafTex = await leafTextures(false, slice);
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
      if (due() && await step()) return null;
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
    if (await step()) return null;
    for (const t of tree.twigs) {
      if (due() && await step()) return null;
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
  if (await step()) return null;
  sprigs.castShadow = true; sprigs.receiveShadow = true;
  treeGroup.add(sprigs);
  leafSpots.sort((a, b) => a.k - b.k); // 단계별로 앞쪽 n개만 써도 고르게 줄어들게
  const leafMat = patch(new THREE.MeshLambertMaterial({
    map: leafTex.map, normalMap: leafTex.normal, alphaTest: 0.5, side: THREE.DoubleSide, emissive: 0x16300a,
  }), U, 'leaf');
  const leaves = new THREE.InstancedMesh(leafGeo, leafMat, leafSpots.length);
  for (let i = 0; i < leafSpots.length; i++) {
    leaves.setMatrixAt(i, leafSpots[i].m); leaves.setColorAt(i, leafSpots[i].c);
    if ((i & 255) === 0 && due() && await step()) return null;
  }
  leaves.castShadow = true; leaves.receiveShadow = true;
  leaves.frustumCulled = false;
  treeGroup.add(leaves);
  if (await step()) return null;

  // 날아와 앉는 잎 (내 잎)
  // 내 잎은 확대 장면 한가운데로 날아오므로 전용 고해상도 텍스처와 촘촘한 모양을 쓴다
  const heroTex = await leafTextures(true, slice);
  heroTex.map.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  const heroGeo = heroLeafGeometry();
  const heroLeaf = new THREE.Mesh(heroGeo, patch(new THREE.MeshLambertMaterial({
    map: heroTex.map, normalMap: heroTex.normal, alphaTest: 0.5, emissive: 0x10300a, side: THREE.DoubleSide,
  }), U, 'leaf'));
  heroLeaf.scale.setScalar(0.6);
  heroLeaf.visible = false;
  heroLeaf.castShadow = true;
  scene.add(heroLeaf);
  if (await step()) return null;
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
  if (await step()) return null;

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
      if ((i & 255) === 0 && due() && await step()) return null;
    }
  }
  grass.receiveShadow = true;
  grass.frustumCulled = false;
  scene.add(grass);
  if (await step()) return null;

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
  if (await step()) return null;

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
  if (await step()) return null;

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

  // ---- 창유리 날씨 효과: 물 지도(GlassDrops) → 화면 합성 (setGlass(true) 전에는 꺼져 있다) ----
  // high 'refract': 장면을 렌더 타깃에 그린 뒤 물 지도로 굴절시켜 화면에 그린다. medium 'overlay': 장면을 그린 뒤 투명 사각형 한 장을 얹는다. low 'off'.
  // 방울·송이·서리가 하나도 없으면 합성을 통째로 건너뛰고 renderer.render 한 번만 한다(맑은 날 비용 0).
  const GLASS_VERT = 'varying vec2 vUv;\nvoid main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }';
  const GLASS_FRAG = `
    uniform sampler2D uWater, uSnow, uWipe;
    #ifdef REFRACT
    uniform sampler2D uScene;
    #endif
    uniform vec2 uRefr, uRes, uLight2;
    uniform float uGlass, uFrost, uLight, uMist, uFog;
    #ifdef REFRACT
    // B1 유리판 굴절: 화면 위 유리판(둥근 사각형, CSS px, 위가 0) 최대 8개. 판 가장자리 띠에서만 배경을 바깥쪽에서 끌어와 휘게 그린다
    uniform vec4 uPanels[8];
    uniform float uPanelR[8];
    uniform int uPanelN;
    uniform float uPanelK, uPanelPx;
    // B5 물결: 퍼지는 고리 최대 4개 (중심 x, y CSS px, 반지름 px, 세기 0~1)
    uniform vec4 uRip[4];
    uniform int uRipN;
    #endif
    varying vec2 vUv;
    vec4 acc;
    const mat2 rot = mat2(0.8, -0.6, 0.6, 0.8);
    void over(vec3 c, float a) { acc.rgb = c * a + acc.rgb * (1.0 - a); acc.a = a + acc.a * (1.0 - a); }
    float hash(vec2 p) { vec3 p3 = fract(vec3(p.xyx) * 0.1031); p3 += dot(p3, p3.yzx + 33.33); return fract((p3.x + p3.y) * p3.z); }
    float vnoise(vec2 p) {
      vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
      return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
    }
    void main() {
      vec4 w = texture2D(uWater, vUv);
      float cov = w.a, th = w.b;
      vec2 n = (w.rg * 2.0 - 1.0) * vec2(1.0, -1.0) * step(0.001, cov);
      float frost = 0.0, frostK = 1.0;
      vec2 fj = vec2(0.0);
      if (uFrost > 0.0) {
        // 가장자리에서 안쪽으로 뻗는 성긴 깃털: 가장자리를 따라서는 촘촘하고 안쪽으로는 길게 늘인 회전 값 노이즈(격자가 보이지 않게)
        vec2 px = vUv * uRes, q = min(px, uRes - px);
        float wd = 0.10 * min(uRes.x, uRes.y), m = 0.0;
        for (int e = 0; e < 2; e++) {
          float ed = e == 0 ? q.x : q.y, al = e == 0 ? px.y : px.x;
          vec2 c = rot * vec2(al / 7.0, ed / 34.0) + float(e) * 11.0;
          float f = vnoise(c) * 0.55 + vnoise(rot * c * 2.1 + 5.0) * 0.3 + vnoise(rot * rot * c * 4.3 + 9.0) * 0.15;
          m = max(m, clamp(1.0 - ed / wd + (f - 0.5) * 1.1, 0.0, 1.0));
        }
        frost = smoothstep(0.0, 0.9, m);
        frostK = clamp(0.7 + (vnoise(rot * px / 5.0 + 3.0) - 0.5) * 0.7, 0.4, 1.1);
        fj = (vec2(vnoise(px / 17.0), vnoise(px / 13.0 + 7.0)) - 0.5) * 0.010 * frost;
      }
      // B4 안개 낀 날 결로: 유리 전체에 뿌연 김. 교사가 빈 배경을 끌어 닦은 자리(uWipe, 위가 0인 지도)는 맑고 천천히 다시 낀다
      float fogA = 0.0, wp = 0.0;
      if (uFog > 0.0) {
        wp = texture2D(uWipe, vec2(vUv.x, 1.0 - vUv.y)).r;
        vec2 fp = vUv * uRes;
        float g = vnoise(fp / 3.0) * 0.45 + vnoise(fp / 27.0) * 0.55; // 고운 알갱이 + 넓은 얼룩
        fogA = uFog * (0.8 + 0.4 * (g - 0.5)) * (1.0 - smoothstep(0.15, 1.0, wp)) * (1.0 - cov);
      }
    #ifdef REFRACT
      // B3 방울 렌즈: 방울 안은 풍경이 뒤집혀 비친다. 큰 방울일수록 더 넓은 풍경을 작게 담는다(작은 방울 1.2배 → 큰 방울 약 4배 넓이)
      float rad = th * 16.0;
      float zoom = mix(1.0, 2.3, smoothstep(3.0, 9.0, rad)) * step(0.12, th); // 비치는 넓이 = 2.2 × zoom − 1 배
      vec2 uv = clamp(vUv - n * th * 16.0 * cov * uRefr * max(zoom, 1.0) + fj, 0.001, 0.999);
      // B5 물결: 고리 자리에서 배경이 바깥·안쪽으로 한 번씩 밀린다(가우스 미분 모양, 마루 하나·골 하나)
      float ripL = 0.0;
      if (uRipN > 0) {
        vec2 sp = vec2(vUv.x, 1.0 - vUv.y) * uRes, ro = vec2(0.0);
        for (int i = 0; i < 4; i++) {
          if (i >= uRipN) break;
          vec2 d = sp - uRip[i].xy;
          float L = length(d), k = (L - uRip[i].z) / 22.0, e = exp(-k * k) * uRip[i].w;
          ro += d / max(L, 1.0) * (-k) * e * 14.0;
          ripL += max(-k, 0.0) * e;
        }
        uv = clamp(uv - ro / uRes * vec2(1.0, -1.0), 0.001, 0.999);
      }
      // B1 유리판 가장자리 굴절 (둥근 사각형 거리 함수, 띠 폭 = 짧은 변의 30%, 최대 28px, 가장자리일수록 세게)
      vec2 pd = vec2(0.0);
      if (uPanelK > 0.0) {
        vec2 px = vec2(vUv.x, 1.0 - vUv.y) * uRes;
        for (int i = 0; i < 8; i++) {
          if (i >= uPanelN) break;
          vec4 P = uPanels[i];
          vec2 hs = P.zw * 0.5, rel = px - (P.xy + hs);
          float r = min(uPanelR[i], min(hs.x, hs.y));
          vec2 q = abs(rel) - hs + r;
          float sd = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
          float bw = min(min(P.z, P.w) * 0.3, 28.0);
          if (sd > 0.0 || -sd >= bw) continue;
          vec2 g = (q.x > 0.0 && q.y > 0.0) ? normalize(q) : (q.x > q.y ? vec2(1.0, 0.0) : vec2(0.0, 1.0));
          g *= sign(rel + 0.0001);
          float t = 1.0 + sd / bw; // 띠 안쪽 끝 0 → 가장자리 1
          pd += g * pow(t, 2.2);
        }
      }
      vec2 pdUv = pd * uPanelPx * uPanelK / uRes * vec2(1.0, -1.0);
      vec3 base;
      if (dot(pd, pd) > 0.0) { // 가장자리에서는 빨강·파랑이 2~3%만 다르게 휜다(색 번짐)
        base.r = texture2D(uScene, clamp(uv + pdUv * 1.03, 0.001, 0.999)).r;
        base.g = texture2D(uScene, clamp(uv + pdUv, 0.001, 0.999)).g;
        base.b = texture2D(uScene, clamp(uv + pdUv * 0.97, 0.001, 0.999)).b;
        float sheen = clamp(dot(normalize(pd), vec2(-0.7071, -0.7071)), 0.0, 1.0) * min(length(pd), 1.0);
        base = mix(base, vec3(1.0), 0.07 * sheen * uPanelK); // 왼쪽 위 가장자리 띠는 빛을 받아 살짝 밝다
        uv = clamp(uv + pdUv, 0.001, 0.999);
      } else base = texture2D(uScene, uv).rgb; // 렌더 타깃에는 이미 톤 매핑·sRGB 변환까지 끝난 색이 들어 있다
      if (frost > 0.0 || fogA > 0.0) { // 서리·결로 부분은 장면이 흐려진다(근처 몇 점 평균. 결로는 두 겹 고리로 더 넓게)
        vec2 bd = vec2(1.0) * (frost * 3.5 + fogA * 30.0) / uRes;
        vec3 sum = base * 2.0 + texture2D(uScene, clamp(uv + vec2(bd.x, 0.0), 0.001, 0.999)).rgb + texture2D(uScene, clamp(uv - vec2(bd.x, 0.0), 0.001, 0.999)).rgb
          + texture2D(uScene, clamp(uv + vec2(0.0, bd.y), 0.001, 0.999)).rgb + texture2D(uScene, clamp(uv - vec2(0.0, bd.y), 0.001, 0.999)).rgb;
        float wsum = 6.0;
        if (fogA > 0.0) {
          vec2 bh = bd * 0.55;
          sum += texture2D(uScene, clamp(uv + bh, 0.001, 0.999)).rgb + texture2D(uScene, clamp(uv - bh, 0.001, 0.999)).rgb
            + texture2D(uScene, clamp(uv + vec2(bh.x, -bh.y), 0.001, 0.999)).rgb + texture2D(uScene, clamp(uv + vec2(-bh.x, bh.y), 0.001, 0.999)).rgb;
          wsum = 10.0;
        }
        base = sum / wsum;
      }
      base = mix(base, vec3(1.0), clamp(ripL * 0.10, 0.0, 0.12)); // 물결 마루는 빛을 받아 살짝 밝다
      float inner = cov * (1.0 - smoothstep(0.5, 1.0, length(n)));
      base = mix(base, clamp((base - 0.5) * 1.18 + 0.5, 0.0, 1.0), inner); // 방울 안 장면은 약간 대비를 올린다
      acc = vec4(base, 1.0);
    #else
      acc = vec4(0.0);
    #endif
      float rim = smoothstep(0.5, 1.0, length(n));
      float drop = smoothstep(0.12, 0.2, th); // 물줄기 자국(얇은 B)은 테두리·반사광을 빼고 굴절만
      over(vec3(0.0, 0.01, 0.03), rim * cov * (0.4 + 0.6 * drop) * (0.42 + 0.36 * clamp(-n.y * 1.3, 0.0, 1.0)) * uGlass); // 아래쪽 테두리가 더 어둡다
      over(vec3(1.0), cov * (1.0 - rim) * 0.05 * uGlass * drop);
      vec3 n3 = normalize(vec3(n, sqrt(max(0.0, 1.0 - dot(n, n)))));
      vec3 L = normalize(vec3(mix(vec2(-0.45, 0.55), uLight2, 0.3), 0.6)); // 위·왼쪽 반사광(해 방향을 조금 섞음)
      float spec = pow(max(dot(n3, normalize(L + vec3(0.0, 0.0, 1.0))), 0.0), 70.0) * cov * drop;
      over(vec3(1.0, 0.99, 0.96), clamp(spec * (0.6 + 0.6 * uLight) * 1.6, 0.0, 1.0));
      over(vec3(1.0), cov * (1.0 - drop) * clamp(-n.x, 0.0, 1.0) * 0.5 * uGlass); // 물줄기 자국: 빛 쪽 가장자리가 밝다
      over(vec3(0.86, 0.89, 0.92), uMist * (1.0 - cov) * (0.75 + 0.25 * vnoise(vUv * uRes / 90.0))); // B3 비 오는 날 유리에 낀 아주 옅은 김(방울 자리는 맑다)
      if (uFog > 0.0) {
        over(vec3(0.90, 0.92, 0.94), fogA * 0.55);
        over(vec3(1.0), uFog * smoothstep(0.1, 0.3, wp) * (1.0 - smoothstep(0.3, 0.6, wp)) * 0.16 * (1.0 - cov)); // 닦인 자리 테두리에 맺힌 물기
      }
      vec4 sn = texture2D(uSnow, vUv);
      over(sn.rgb, sn.a * 0.96);
      over(vec3(0.9, 0.94, 0.98), frost * uFrost * frostK * 1.6);
      gl_FragColor = acc;
    }`;
  const glass = { on: false, force: false, mode: 'off', sim: null, wc: null, sc: null, wx: null, sx: null, wTex: null, sTex: null,
    mat: null, matMode: '', quad: null, scene: null, cam: null, rt: null, frost: 0, active: false, hadFlakes: false, ms: 0, snowScale: 1, tick: 0,
    mist: 0, simWas: false,
    // B1: 유리판 목록을 주는 함수(teacher-meadow.js). 판이 움직이는 동안(스크롤·등장 효과)은 굴절을 줄였다가 멈추면 되살린다
    panelSrc: null, panelK: 0, panelSig: '', panelAt: 0, panelN: 0, panelMs: 0,
    // B4: 결로(fog)·닦은 자리 지도(8 CSS px 한 칸, 값 0~WIPE_HOLD, 1 이상이면 맑음). condense: 교사 대시보드에서만 켠다(teacher-meadow.js)
    fog: 0, condense: false, wipe: null, wipeW: 0, wipeH: 0, wipeBuf: null, wipeTex: null, wipeLive: false, wipeLast: null,
    // B5: 퍼지는 물결 [{ x, y, t }] (high 'refract'에서만 셰이더로 그린다)
    ripples: [] };
  const WIPE_CELL = 8, WIPE_R = 34, WIPE_HOLD = 1.4, WIPE_BACK = 9; // 칸 크기, 닦는 반지름(px), 닦은 직후 값(1.4 → 약 3.6초 맑음), 다시 끼는 데 걸리는 초
  const RIPPLE_S = 1.3, RIPPLE_SPEED = 520;
  const _gv = new THREE.Vector3(), _gs = new THREE.Vector2();

  function releaseGlass() {
    glass.rt?.dispose(); glass.rt = null;
    glass.mat?.dispose(); glass.mat = null; glass.matMode = '';
    glass.quad?.geometry.dispose(); glass.quad = null; glass.scene = null; glass.cam = null;
    glass.wTex?.dispose(); glass.sTex?.dispose(); glass.wTex = glass.sTex = null;
    glass.wc = glass.sc = glass.wx = glass.sx = null;
    glass.sim?.clear(); glass.sim = null;
    glass.mode = 'off'; glass.frost = 0; glass.active = false; glass.hadFlakes = false;
    glass.mist = 0; glass.simWas = false; glass.panelK = 0; glass.panelSig = ''; glass.panelN = 0;
    glass.wipeTex?.dispose(); glass.wipeTex = null; glass.wipe = glass.wipeBuf = null; glass.wipeW = glass.wipeH = 0;
    glass.fog = 0; glass.wipeLive = false; glass.wipeLast = null; glass.ripples.length = 0;
  }

  function buildGlass() {
    const t = TIERS[tier];
    let mode = t.glass;
    if (mode === 'refract' && !(renderer.extensions.has('EXT_color_buffer_float') || renderer.extensions.has('EXT_color_buffer_half_float'))) mode = 'overlay';
    if (mode === 'off') { releaseGlass(); return; }
    glass.mode = mode;
    if (!glass.sim) {
      glass.sim = new GlassDrops({ seed: 20261114, maxDrops: t.glassDrops, maxFlakes: t.glassFlakes });
      glass.wc = document.createElement('canvas'); glass.sc = document.createElement('canvas');
      glass.wx = glass.wc.getContext('2d'); glass.sx = glass.sc.getContext('2d');
      const tex = (c) => { const x = new THREE.CanvasTexture(c); x.generateMipmaps = false; x.minFilter = x.magFilter = THREE.LinearFilter; x.colorSpace = THREE.NoColorSpace; return x; };
      glass.wTex = tex(glass.wc); glass.sTex = tex(glass.sc);
      glass.scene = new THREE.Scene();
      glass.cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
    }
    glass.sim.maxDrops = t.glassDrops; glass.sim.maxFlakes = t.glassFlakes;
    if (glass.matMode !== mode) {
      glass.mat?.dispose();
      if (glass.quad) { glass.scene.remove(glass.quad); glass.quad.geometry.dispose(); }
      const refract = mode === 'refract';
      glass.mat = new THREE.ShaderMaterial({
        vertexShader: GLASS_VERT, fragmentShader: GLASS_FRAG, defines: refract ? { REFRACT: '' } : {},
        uniforms: { uWater: { value: glass.wTex }, uSnow: { value: glass.sTex }, uScene: { value: null }, uRefr: { value: new THREE.Vector2() }, uRes: { value: new THREE.Vector2(1, 1) },
          uLight2: { value: new THREE.Vector2(0.3, 0.6) }, uGlass: { value: 1 }, uFrost: { value: 0 }, uLight: { value: 0.5 }, uMist: { value: 0 },
          uFog: { value: 0 }, uWipe: { value: glass.wipeTex },
          ...(refract ? { uRip: { value: Array.from({ length: 4 }, () => new THREE.Vector4()) }, uRipN: { value: 0 }, uPanels: { value: Array.from({ length: 8 }, () => new THREE.Vector4()) }, uPanelR: { value: new Array(8).fill(0) },
            uPanelN: { value: 0 }, uPanelK: { value: 0 }, uPanelPx: { value: 24 } } : {}) },
        depthTest: false, depthWrite: false, toneMapped: false,
        transparent: !refract, premultipliedAlpha: !refract, blending: refract ? THREE.NoBlending : THREE.NormalBlending,
      });
      glass.quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), glass.mat);
      glass.quad.frustumCulled = false;
      glass.scene.add(glass.quad);
      glass.matMode = mode;
    }
    if (mode === 'refract' && !glass.rt) {
      glass.rt = new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType, samples: 4 });
      // three r170은 렌더 타깃에 그릴 때 톤 매핑·sRGB 변환을 하지 않는다(화면에 그릴 때만 한다). 합성 셰이더 끝에서 한 번에 하면
      // 반투명(구름층·비·눈) 섞임이 선형 공간에서 일어나 하늘이 뿌옇게 달라진다(측정: 평균 14단계, 구름이 옅어짐).
      // 그래서 타깃을 화면과 똑같이 취급하게 한다: isXRRenderTarget 표시를 달면 three가 재질마다 톤 매핑과 texture.colorSpace(sRGB) 변환을
      // 그대로 적용한다. 합성 셰이더는 이미 인코딩된 색을 읽어 그 위에 효과만 얹는다. three를 올리면 이 가정을 다시 확인할 것.
      glass.rt.isXRRenderTarget = true;
      glass.rt.texture.colorSpace = THREE.SRGBColorSpace;
      glass.mat.uniforms.uScene.value = glass.rt.texture;
    } else if (mode !== 'refract' && glass.rt) { glass.rt.dispose(); glass.rt = null; }
    sizeGlass();
  }

  /** 화면 크기가 바뀔 때: 물 지도(CSS 크기 × 0.5, 긴 변 최대 960)와 렌더 타깃(그리기 버퍼 크기) */
  function sizeGlass() {
    if (!glass.sim) return;
    const w = canvas.clientWidth || innerWidth, h = canvas.clientHeight || innerHeight;
    glass.sim.resize(w, h, Math.min(0.75, 1280 / Math.max(w, h)));
    glass.snowScale = Math.min(1, 1600 / Math.max(w, h));
    const sw = glass.sim.w, sh = glass.sim.h;
    const nw = Math.round(w * glass.snowScale), nh = Math.round(h * glass.snowScale);
    if (glass.wc.width !== sw || glass.wc.height !== sh) { glass.wc.width = sw; glass.wc.height = sh; glass.wTex.dispose(); }
    if (glass.sc.width !== nw || glass.sc.height !== nh) { glass.sc.width = nw; glass.sc.height = nh; glass.sTex.dispose(); }
    if (glass.rt) { // 메모리 상한: 렌더 타깃은 2560×1440 픽셀 수 이하(더 크면 비율을 유지해 줄이고 합성이 늘려 그린다)
      renderer.getDrawingBufferSize(_gs);
      const cut = Math.min(1, Math.sqrt(2560 * 1440 / (_gs.x * _gs.y)));
      glass.rt.setSize(Math.max(1, Math.round(_gs.x * cut)), Math.max(1, Math.round(_gs.y * cut)));
    }
    const ww = Math.max(1, Math.ceil(w / WIPE_CELL)), wh = Math.max(1, Math.ceil(h / WIPE_CELL));
    if (glass.wipeW !== ww || glass.wipeH !== wh) { // 크기가 바뀌면 닦은 자리는 버린다(다시 낀 것으로)
      glass.wipeTex?.dispose();
      glass.wipeW = ww; glass.wipeH = wh;
      glass.wipe = new Float32Array(ww * wh);
      glass.wipeBuf = new Uint8Array(ww * wh * 4);
      glass.wipeTex = new THREE.DataTexture(glass.wipeBuf, ww, wh, THREE.RGBAFormat, THREE.UnsignedByteType);
      glass.wipeTex.magFilter = glass.wipeTex.minFilter = THREE.LinearFilter;
      glass.wipeTex.generateMipmaps = false;
      glass.wipeTex.needsUpdate = true;
      glass.wipeLive = false; glass.wipeLast = null;
    }
    const u = glass.mat.uniforms;
    u.uWipe.value = glass.wipeTex;
    u.uRes.value.set(w, h);
    u.uRefr.value.set(2.2 / w, 2.2 / h); // 방울 반지름 1px당 굴절 오프셋(CSS px). 반지름의 약 2.2배
  }

  function panelSig(list) {
    let sig = '';
    for (let i = 0; i < Math.min(8, list.length); i++) { const p = list[i]; sig += Math.round(p.x) + ',' + Math.round(p.y) + ',' + Math.round(p.w) + ',' + Math.round(p.h) + ';'; }
    return sig;
  }

  /** B1: 유리판 목록을 읽어 합성 셰이더에 넘긴다. 위치가 바뀐 뒤 0.15초 동안 그대로면 굴절을 되살리고, 움직이는 동안은 빠르게 줄인다.
   *  high('refract')에서만. 판이 없거나 세기가 0이면 0을 돌려준다(맑은 날 합성 생략 그대로) */
  function readPanels(dt, still) {
    if (!glass.panelSrc || glass.mode !== 'refract' || !glass.mat) { glass.panelK = 0; glass.panelN = 0; return 0; }
    const t0 = performance.now();
    let list = [];
    try { list = glass.panelSrc() || []; } catch (e) { list = []; }
    const n = Math.min(8, list.length), u = glass.mat.uniforms;
    for (let i = 0; i < n; i++) {
      const p = list[i];
      u.uPanels.value[i].set(p.x, p.y, p.w, p.h);
      u.uPanelR.value[i] = p.r || 0;
    }
    const sig = panelSig(list);
    const now = performance.now();
    if (sig !== glass.panelSig) { glass.panelSig = sig; glass.panelAt = now; }
    const want = n > 0 && now - glass.panelAt >= 150 ? 1 : 0;
    if (still) glass.panelK = want;
    else glass.panelK += (want - glass.panelK) * (1 - Math.exp(-dt * (want ? 7 : 30)));
    if (!want && glass.panelK < 0.02) glass.panelK = 0;
    glass.panelN = n;
    u.uPanelN.value = n;
    u.uPanelK.value = glass.panelK;
    u.uPanelPx.value = 24;
    glass.panelMs += (performance.now() - t0 - glass.panelMs) * 0.1;
    return glass.panelK > 0 ? n : 0;
  }

  /** B4: 닦은 자리 지도에 반지름 WIPE_R 원을 찍는다(가장자리는 부드럽게). 지도 값은 큰 쪽을 남긴다 */
  function stampWipe(x, y) {
    const W = glass.wipeW, H = glass.wipeH, a = glass.wipe, R = WIPE_R / WIPE_CELL;
    const cx = x / WIPE_CELL, cy = y / WIPE_CELL;
    for (let j = Math.max(0, Math.floor(cy - R)); j <= Math.min(H - 1, Math.ceil(cy + R)); j++) {
      for (let i = Math.max(0, Math.floor(cx - R)); i <= Math.min(W - 1, Math.ceil(cx + R)); i++) {
        const d = Math.hypot(i + 0.5 - cx, j + 0.5 - cy) / R;
        if (d >= 1) continue;
        const v = WIPE_HOLD * (d < 0.6 ? 1 : 1 - (d - 0.6) / 0.4);
        if (v > a[j * W + i]) a[j * W + i] = v;
      }
    }
    glass.wipeLive = true;
  }

  /** B4: 닦은 자리가 천천히 다시 낀다. 바뀐 칸이 있으면 질감을 올린다 */
  function stepWipe(dt) {
    if (!glass.wipeLive || !glass.wipe) return;
    const a = glass.wipe, b = glass.wipeBuf, dec = dt / WIPE_BACK;
    let live = false;
    for (let i = 0; i < a.length; i++) {
      let v = a[i];
      if (v > 0) { v = Math.max(0, v - dec); a[i] = v; if (v > 0) live = true; }
      b[i * 4] = Math.min(255, Math.round(v * 255));
    }
    glass.wipeTex.needsUpdate = true;
    glass.wipeLive = live;
  }

  /** B5: 물결 고리 목록을 셰이더에 넘긴다(오래된 것은 뺀다). 남은 고리 수를 돌려준다 */
  function readRipples(now) {
    const list = glass.ripples;
    for (let i = list.length - 1; i >= 0; i--) if ((now - list[i].t) / 1000 > RIPPLE_S) list.splice(i, 1);
    if (glass.mode !== 'refract' || !glass.mat) { list.length = 0; return 0; }
    const u = glass.mat.uniforms;
    list.forEach((r, i) => {
      const age = (now - r.t) / 1000, k = 1 - age / RIPPLE_S;
      u.uRip.value[i].set(r.x, r.y, 40 + age * RIPPLE_SPEED, k * k);
    });
    u.uRipN.value = list.length;
    return list.length;
  }

  /** 장면 그리기 + (효과가 있을 때만) 유리 합성. 맑은 날은 renderer.render 한 번 */
  function drawFrame(dt) {
    renderer.info.reset();
    const sim = glass.sim;
    if (!glass.on || glass.mode === 'off' || !sim) { glass.active = false; renderer.render(scene, camera); return; }
    const t0 = performance.now();
    const still = reduced || paused, rainV = still ? target.rain : cur.rain, snowV = still ? target.snow : cur.snow;
    sim.step(dt, { rain: rainV, snow: snowV, wind: cur.wind, still });
    const frostT = Math.min(1, snowV) * 0.35;
    glass.frost += (frostT - glass.frost) * (still ? 1 : 1 - Math.exp(-dt * 0.18));
    if (frostT === 0 && glass.frost < 0.004) glass.frost = 0;
    // B3: 비 오는 날·흐린 날 유리에 아주 옅은 김 (비 0.06, 흐림 0.03 정도까지)
    const mistT = Math.min(0.06, 0.04 * Math.min(rainV, 1.5)) + (cur.cover > 0.9 && !rainV ? 0.02 : 0);
    glass.mist += (mistT - glass.mist) * (still ? 1 : 1 - Math.exp(-dt * 0.25));
    if (mistT === 0 && glass.mist < 0.002) glass.mist = 0;
    // B4: 안개 낀 날(먼 안개 짙음) 교사 대시보드에서만 결로. 움직임 줄이기·정지면 닦기 없이 옅게 고정
    const fogDay = M.smoothstep(still ? target.fogD : cur.fogD, 0.025, 0.04);
    const fogT = glass.condense ? fogDay * (still ? 0.12 : 0.3) : 0;
    glass.fog += (fogT - glass.fog) * (still ? 1 : 1 - Math.exp(-dt * 0.2));
    if (fogT === 0 && glass.fog < 0.003) glass.fog = 0;
    if (glass.fog > 0) stepWipe(dt);
    const simOn = glass.force || !sim.empty() || glass.frost > 0 || glass.mist > 0 || glass.fog > 0;
    const panelsOn = readPanels(dt, still) > 0;
    const ripOn = readRipples(performance.now()) > 0;
    glass.active = simOn || panelsOn || ripOn;
    if (simOn || glass.simWas) { // 판만 있는 날은 물 지도를 그리지 않는다(방울이 막 사라진 프레임에 한 번 지운다)
      const flakes = sim.flakes.length > 0;
      sim.draw(glass.wx, glass.sx, glass.snowScale);
      glass.wTex.needsUpdate = true;
      glass.tick ^= 1; // 눈 지도는 큰 그림이라 한 프레임 걸러 올린다(still 은 매번)
      if ((flakes && (glass.tick === 0 || still)) || (glass.hadFlakes && !flakes) || glass.force) glass.sTex.needsUpdate = true;
      glass.hadFlakes = flakes;
    }
    glass.simWas = simOn;
    glass.ms += (performance.now() - t0 - glass.ms) * 0.1;
    if (!glass.active) { renderer.render(scene, camera); return; }
    const refract = glass.mode === 'refract';
    if (refract) { renderer.setRenderTarget(glass.rt); renderer.render(scene, camera); renderer.setRenderTarget(null); }
    else renderer.render(scene, camera);
    const u = glass.mat.uniforms;
    u.uGlass.value = Math.min(1, 0.55 + 0.45 * Math.max(Math.min(rainV, 1), snowV));
    u.uFrost.value = glass.frost;
    u.uMist.value = glass.mist;
    u.uFog.value = glass.fog;
    u.uLight.value = Math.min(1, 0.15 + sun.intensity / 3);
    _gv.copy(U.uSunDir.value).transformDirection(camera.matrixWorldInverse);
    if (Math.hypot(_gv.x, _gv.y) > 0.05) u.uLight2.value.set(_gv.x, _gv.y).normalize(); else u.uLight2.value.set(0.3, 0.6);
    const ac = renderer.autoClear;
    renderer.autoClear = refract ? ac : false;
    renderer.render(glass.scene, glass.cam);
    renderer.autoClear = ac;
  }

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
    farRing.count = Math.floor(farRing.userData.n * t.leaf);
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
    if (glass.on) buildGlass(); else releaseGlass();
    resize();
  }

  function resize() {
    const w = canvas.clientWidth || innerWidth, h = canvas.clientHeight || innerHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    sizeGlass();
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

  // ---- 전환: 잎 클로즈업 → 나무를 돌며 착지 → 물러나기 ----------------------------
  // 길·카메라·시간표는 meadow-landing-path.js(순수 계산). 아래는 그 값을 장면의 카메라와 잎에 옮기는 일만 한다.
  // 시간표(초): 클로즈업 in0~in1(2.2), 나무를 돌며 착지 fly0~fly1(2.6), 지금의 CLOSE → WIDE 로 물러나기 out0~out1,
  // 대시보드 reveal(5.9), 끝 end(6.5)
  const T = landingTimeline();
  function setCam(from, to, k) {
    cam.pos.copy(from.pos).lerp(to.pos, k);
    cam.look.copy(from.look).lerp(to.look, k);
    cam.fov = M.lerp(from.fov, to.fov, k);
  }

  // 길은 화면 가로세로 비율에 맞춰 만든다(잎이 화면 밖으로 나가지 않게 카메라를 잡는다). 장면을 다 만들 때 한 번 만들어 두고, 비율이 달라졌을 때만 다시 만든다.
  const crownY = tree.tips.reduce((a, t) => a + toWorld(t.pos).y, 0) / Math.max(1, tree.tips.length);
  const restAxes = {
    tip: new THREE.Vector3(0, 1, 0).applyQuaternion(heroRest.quaternion).toArray(),
    face: new THREE.Vector3(0, 0, 1).applyQuaternion(heroRest.quaternion).toArray(),
  };
  let landingPath = null, landingAspect = 0, holdLanding = false;
  function landingFor() {
    const aspect = camera.aspect || 16 / 9;
    if (landingPath && Math.abs(aspect - landingAspect) <= 0.02) return landingPath;
    try {
      landingPath = makeLandingPath({
        tree: { x: TREE.x, z: TREE.z, crownY },
        rest: heroRest.position.toArray(),
        close: { pos: CLOSE.pos.toArray(), look: CLOSE.look.toArray(), fov: CLOSE.fov },
        restAxes, aspect,
      });
      landingAspect = aspect;
    } catch (error) {
      console.warn('착륙 길을 만들지 못했습니다. 연출 없이 들판으로 갑니다.', error);
      landingPath = null;
    }
    return landingPath;
  }

  // 앉은 모습(착륙이 끝났을 때·건너뛰었을 때·움직임 줄이기): 잎자루를 가지에 붙이고 잎몸은 가지 끝 쪽으로 늘어뜨린다
  function heroRestPose() {
    heroLeaf.position.copy(heroRest.position);
    heroLeaf.quaternion.copy(heroRest.quaternion);
    heroShape(heroGeo, 0, 0);
    heroLeaf.scale.setScalar(0.6);
  }

  const _camOut = { pos: [0, 0, 0], look: [0, 0, 0], fov: 0 }, _leafPos = [0, 0, 0], _leafAxes = { tip: [0, 0, 0], face: [0, 0, 0] };
  const _lx = new THREE.Vector3(), _ly = new THREE.Vector3(), _lz = new THREE.Vector3(), _lm = new THREE.Matrix4();

  // 착륙 t초의 한 장면: 카메라와 잎을 그 시각의 자리에 놓는다(프레임마다 새 객체를 만들지 않는다)
  function landingFrame(t) {
    const p = landingPath;
    if (t < T.fly1) {
      p.camAt(t, _camOut);
      cam.pos.set(_camOut.pos[0], _camOut.pos[1], _camOut.pos[2]);
      cam.look.set(_camOut.look[0], _camOut.look[1], _camOut.look[2]);
      cam.fov = _camOut.fov;
    } else if (t < T.out0) setCam(CLOSE, CLOSE, 0);
    else setCam(CLOSE, WIDE, easeInOut(M.clamp((t - T.out0) / (T.out1 - T.out0), 0, 1)));
    p.leafAt(t, _leafPos);
    p.leafAxes(t, _leafAxes);
    heroLeaf.visible = true;
    heroLeaf.position.set(_leafPos[0], _leafPos[1], _leafPos[2]);
    _ly.set(_leafAxes.tip[0], _leafAxes.tip[1], _leafAxes.tip[2]);
    _lz.set(_leafAxes.face[0], _leafAxes.face[1], _leafAxes.face[2]);
    _lx.crossVectors(_ly, _lz).normalize();
    heroLeaf.quaternion.setFromRotationMatrix(_lm.makeBasis(_lx, _ly, _lz));
    heroLeaf.scale.setScalar(0.6 * p.leafScaleAt(t));
    // 나는 동안 바람을 받아 잎끝이 앞뒤로 휘청이고 양옆이 오므라졌다 펴진다(약하게). 앉는 순간 잎끝이 한 번 아래로 눌렸다 돌아오고, 앉은 뒤에는 흔들리다 멎는다.
    const k = M.clamp((t - T.fly0) / (T.fly1 - T.fly0), 0, 1);
    const air = 1 - M.smoothstep(k, 0.6, 1);
    const settle = k > 0.86 ? Math.sin((k - 0.86) / 0.14 * Math.PI) : 0;
    const flap = t > T.fly1 ? landingWobble(t - T.fly1) : 0;
    heroShape(heroGeo, Math.sin(t * 6.3) * 0.1 * air - settle * 0.14 + flap * 0.1, (0.5 + 0.5 * Math.sin(t * 5 + 1)) * 0.08 * air + settle * 0.05);
  }

  function runAnim(dt) {
    if (!anim) return;
    anim.t += dt;
    const t = anim.t;
    if (anim.kind === 'landing') {
      landingFrame(t);
      // 2D 잎이 나간 뒤 3D 잎이 처음 화면에 보이는 때를 재 둔다(performance 표시 tg-leaf-3d-in, 잇기 시간 확인용)
      if (!anim.leafIn && t < T.fly1) {
        const q = projectPoint(_camOut, _leafPos, camera.aspect || 16 / 9);
        if (q.z > 0 && q.x > -1.15 && Math.abs(q.y) < 1.15) {
          anim.leafIn = true;
          try { performance.mark('tg-leaf-3d-in'); } catch (e) { /* 표시를 못 남겨도 연출은 그대로 */ }
        }
      }
      if (!anim.revealed && t >= T.reveal) { anim.revealed = true; anim.onReveal?.(); }
      if (t >= T.end) { const done = anim.onDone; anim = null; setFarRing(false); heroRestPose(); done?.(); }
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
    if (!anim && !reduced && !holdLanding) camera.position.add(new THREE.Vector3(parallax.x * 0.5, parallax.y * 0.2, 0));
    camera.lookAt(cam.look);
    if (camera.fov !== cam.fov) { camera.fov = cam.fov; camera.updateProjectionMatrix(); }
    drawFrame(dt);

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
    return { fps: stats.fps, tier, weather: weatherKey, hour: sunState().h, calls: renderer.info.render.calls, triangles: renderer.info.render.triangles, autoTier,
      glass: { mode: glass.on ? glass.mode : 'off', drops: glass.sim ? glass.sim.drops.length : 0, flakes: glass.sim ? glass.sim.flakes.length : 0, active: glass.active, ms: glass.ms, mist: glass.mist, panels: glass.panelN, panelK: glass.panelK, panelMs: glass.panelMs,
        fog: glass.fog, wiped: glass.wipeLive, ripples: glass.ripples.length } };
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
  listening = true;
  // 셰이더 컴파일을 첫 그리기 앞에서 미리 끝낸다(없는 three 버전이나 실패하면 첫 그리기에서 컴파일한다)
  try { await renderer.compileAsync?.(scene, camera); } catch (e) { /* 미리 컴파일은 덤 */ }
  if (isCancelled()) { abortBuild(); return null; }
  hidden = document.hidden; // 만드는 사이 탭이 숨었거나 돌아왔을 수 있다
  loopState();
  landingFor(); // 착륙 길을 미리 만들어 둔다(playLanding 에서 만들면 첫 프레임이 늦는다)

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
    /** B1: 멈춘 배경(움직임 줄이기·'정지')에서 판이 움직였는지 보고, 바뀌었으면(또는 멈춘 뒤 굴절을 되살릴 때) 한 장만 다시 그린다 */
    checkPanels() {
      if (!paused || !glass.panelSrc || glass.mode !== 'refract') return;
      let list = [];
      try { list = glass.panelSrc() || []; } catch (e) { list = []; }
      const now = performance.now();
      if (panelSig(list) !== glass.panelSig || (list.length && glass.panelK === 0 && now - glass.panelAt >= 150) || (!list.length && glass.panelK > 0)) frame();
    },
    /** B1: 화면 위 유리판 목록을 주는 함수 () => [{ x, y, w, h, r }] (뷰포트 CSS px). null 이면 판 굴절 끔. high 단계에서만 쓴다 */
    setPanels(fn) { glass.panelSrc = typeof fn === 'function' ? fn : null; if (!glass.panelSrc) { glass.panelK = 0; glass.panelSig = ''; } if (paused) frame(); },
    setPaused(p) { paused = !!p; loopState(); },
    /** B4: 결로를 낄 수 있는 화면인지(교사 대시보드). 끄면 닦은 자리도 버린다 */
    setCondense(on) {
      on = !!on;
      if (glass.condense === on) return;
      glass.condense = on;
      if (!on && glass.wipe) { glass.wipe.fill(0); glass.wipeBuf.fill(0); if (glass.wipeTex) glass.wipeTex.needsUpdate = true; glass.wipeLive = false; }
      if (paused) frame();
    },
    /** B4: 끄는 자리(뷰포트 CSS px)의 결로를 닦는다. start: 새 획의 첫 점. 결로가 없거나 멈춘 배경이면 false */
    wipe(x, y, start = false) {
      if (paused || reduced || glass.fog < 0.02 || !glass.wipe) { glass.wipeLast = null; return false; }
      const last = start ? null : glass.wipeLast;
      if (last && Math.hypot(x - last.x, y - last.y) < 240) { // 빠르게 끌어도 띄엄띄엄 찍히지 않게 6px마다 찍는다
        const n = Math.ceil(Math.hypot(x - last.x, y - last.y) / 6);
        for (let k = 1; k <= n; k++) stampWipe(last.x + (x - last.x) * k / n, last.y + (y - last.y) * k / n);
      } else stampWipe(x, y);
      glass.wipeLast = { x, y };
      return true;
    },
    /** B5: (x, y) 뷰포트 CSS px에서 물결 한 번. high 'refract'에서만 그린다(아니면 false: 부르는 쪽이 CSS 고리로 대신) */
    ripple(x, y) {
      if (reduced || paused || !glass.on || glass.mode !== 'refract' || !glass.mat) return false;
      if (glass.ripples.length >= 4) glass.ripples.shift();
      glass.ripples.push({ x, y, t: performance.now() });
      return true;
    },
    /** 창유리 효과(물방울·눈송이·서리) 켜기/끄기. 기본은 꺼짐. force: 효과가 없어도 합성 경로를 그대로 탄다(확인용) */
    setGlass(on, { force = false } = {}) {
      glass.on = !!on; glass.force = glass.on && !!force;
      try { if (glass.on) buildGlass(); else releaseGlass(); } catch (e) { console.warn('창유리 효과를 켜지 못했습니다.', e); glass.on = false; releaseGlass(); }
      if (paused) frame();
    },
    setView(v) { anim = null; holdLanding = false; setFarRing(false); const s = v === 'close' ? CLOSE : WIDE; setCam(s, s, 0); heroLeaf.visible = v === 'close' ? false : heroLeaf.visible; if (paused) frame(); },
    /** 전환 건너뛰기: 바로 전체 장면, 잎은 가지에 앉은 상태 */
    skip() {
      if (!anim) return;
      const a = anim; anim = null; holdLanding = false; setFarRing(false);
      setCam(WIDE, WIDE, 0); heroRestPose(); heroLeaf.visible = true;
      if (!a.revealed) a.onReveal?.();
      a.onDone?.();
      if (paused) frame();
    },
    playLanding({ onReveal, onDone } = {}) {
      if (reduced || !landingFor()) { setCam(WIDE, WIDE, 0); heroRestPose(); heroLeaf.visible = true; onReveal?.(); onDone?.(); return; }
      holdLanding = false;
      setFarRing(true);
      heroLeaf.visible = false;
      clock.getDelta(); // 전환 시간은 지금부터 잰다
      anim = { kind: 'landing', t: 0, onReveal, onDone };
      if (paused) { paused = false; loopState(); }
    },
    /** 확인용(주소에 ?meadow-debug=1 일 때 teacher-meadow.js 가 TeacherMeadow.debugLanding 으로 연다): 착륙을 그 시각(초)의 한 장면으로 멈춰 그린다.
     *  onReveal·onDone 은 부르지 않는다. null 이면 들판 전체 장면(착륙이 끝난 모습)으로 돌아온다. */
    debugLanding(seconds) {
      anim = null;
      if (seconds == null) { holdLanding = false; setFarRing(false); setCam(WIDE, WIDE, 0); heroRestPose(); heroLeaf.visible = true; if (paused) frame(); return; }
      if (!landingFor()) return;
      holdLanding = true;
      setFarRing(true);
      landingFrame(M.clamp(Number(seconds) || 0, 0, T.end));
      if (paused) frame();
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
      releaseGlass();
      barkMap.dispose();
      U.uGroundTex.value.dispose();
      renderer.dispose();
    },
  };
}

// ---- 대시보드 카드 위 물방울·눈송이 ("살짝만") ------------------------------------------
// 3D 장면과 따로 쓰는 2D 캔버스. 카드마다 GlassDrops 하나(카드 좌표계라 스크롤해도 카드와 함께 움직인다).
// getRects(): [{ key?, x, y, w, h, r, clipTop? }] 뷰포트 CSS px (프레임마다 부른다). key가 있으면 스크롤로 카드가 보였다 사라져도 같은 방울을 유지한다.
// clipTop 위쪽(고정된 윗줄 아래)은 그리지 않는다.
// 비·눈이 아니고 방울이 모두 사라졌거나, 카드가 없거나, 화면이 가려지면 루프를 멈춘다(카드가 없을 때만 1초마다 다시 살핀다).
export function createCardGlass(canvas, { getRects, reduced = false } = {}) {
  const ctx = canvas.getContext('2d');
  const st = { rain: 0, snow: 0, wind: 0, running: false, reduced: !!reduced, raf: 0, idle: 0, last: 0, sims: new Map(), sig: '', dirty: true };
  const makeSim = (i) => new GlassDrops({ seed: 101 + i, maxDrops: 70, maxFlakes: 40, scale: 1, density: 0.22, sizeMin: 1.5, sizeMax: 4.5, bigChance: 0,
    slideAt: 99, slideChance: 0.15, maxSlideFrac: 0.3, snowMin: 5, snowMax: 10, snowTopBias: 0.65, areaClamp: [0, 6], minCount: 8 });

  function clearAll() { ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, canvas.width, canvas.height); st.sig = ''; }
  const shouldRun = () => st.running && !document.hidden;
  function wake() { if (st.raf || !shouldRun()) return; st.last = 0; st.raf = requestAnimationFrame(tick); }
  function stopLoop() { if (st.raf) cancelAnimationFrame(st.raf); st.raf = 0; if (st.idle) clearTimeout(st.idle); st.idle = 0; }

  function roundRect(x, y, w, h, r) {
    r = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r); ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  function drawCard(sim, rc) {
    ctx.save();
    roundRect(rc.x, rc.y, rc.w, rc.h, rc.r ?? 24); ctx.clip();
    if (rc.clipTop > rc.y) { ctx.beginPath(); ctx.rect(rc.x, rc.clipTop, rc.w, rc.h); ctx.clip(); }
    ctx.translate(rc.x, rc.y);
    for (const d of sim.drops) {
      const r = Math.max(d.r, 0.6);
      if (d.slide) { ctx.fillStyle = 'rgba(255,255,255,0.07)'; ctx.fillRect(d.x - r * 0.3, d.y - r * 3.2, r * 0.6, r * 3.2); }
      ctx.fillStyle = 'rgba(0,0,0,0.18)'; ctx.beginPath(); ctx.arc(d.x, d.y + r * 0.2, r, 0, Math.PI); ctx.fill();
      ctx.strokeStyle = 'rgba(255,255,255,0.15)'; ctx.lineWidth = 0.5; ctx.beginPath(); ctx.arc(d.x, d.y, r, 0, Math.PI * 2); ctx.stroke();
      ctx.fillStyle = 'rgba(255,255,255,0.45)'; ctx.beginPath(); ctx.arc(d.x - r * 0.35, d.y - r * 0.35, Math.max(0.5, r * 0.28), 0, Math.PI * 2); ctx.fill();
    }
    if (sim.flakes.length) {
      const S = GlassDrops.sprites();
      for (const f of sim.flakes) {
        const sz = Math.max(2, f.s * (1 - 0.45 * f.melt));
        ctx.save(); ctx.globalAlpha = 0.6 * (1 - f.melt); ctx.translate(f.x, f.y); ctx.rotate(f.rot);
        ctx.drawImage(S.flake, f.sprite * S.N, 0, S.N, S.N, -sz / 2, -sz / 2, sz, sz);
        ctx.restore();
      }
    }
    ctx.restore();
  }

  function tick(ts) {
    st.raf = 0;
    if (!shouldRun()) { clearAll(); return; }
    if (!st.last) st.last = ts - 34;
    const elapsed = ts - st.last;
    if (elapsed < 1000 / 30 - 2) { st.raf = requestAnimationFrame(tick); return; }
    st.last = ts;
    const rects = getRects?.() || [], active = st.rain > 0.02 || st.snow > 0.02;
    if (!rects.length || (!active && [...st.sims.values()].every((s) => s.empty()))) {
      clearAll(); st.sims.clear();
      if (!rects.length && active) st.idle = setTimeout(() => { st.idle = 0; wake(); }, 1000);
      return;
    }
    const dt = Math.min(elapsed / 1000, 0.1);
    const cur = rects.map((rc, i) => {
      const key = rc.key ?? i;
      let sim = st.sims.get(key);
      if (!sim) { sim = makeSim(st.sims.size); st.sims.set(key, sim); }
      if (sim.cw !== rc.w || sim.ch !== rc.h) sim.resize(rc.w, rc.h);
      sim.step(dt, { rain: st.rain, snow: st.snow, wind: st.wind, still: st.reduced });
      return sim;
    });
    const sig = rects.map((rc) => `${Math.round(rc.x)},${Math.round(rc.y)},${Math.round(rc.w)},${Math.round(rc.h)},${Math.round(rc.clipTop || 0)}`).join('|');
    if (!st.reduced || sig !== st.sig || st.dirty) {
      const dpr = Math.min(window.devicePixelRatio || 1, 1.5), W = Math.round(innerWidth * dpr), H = Math.round(innerHeight * dpr);
      if (canvas.width !== W || canvas.height !== H) { canvas.width = W; canvas.height = H; }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, innerWidth, innerHeight);
      rects.forEach((rc, i) => drawCard(cur[i], rc));
      st.sig = sig; st.dirty = false;
    }
    st.raf = requestAnimationFrame(tick);
  }

  const onVis = () => { if (document.hidden) stopLoop(); else wake(); };
  document.addEventListener('visibilitychange', onVis);

  return {
    /** preset: WEATHER 키. 비(약한 비 1, 강한 비·뇌우 2)·눈(1)만 방울이 생긴다. wind: 0~1 실제 풍속(없으면 날씨 기본값) */
    setWeather(preset, wind = null) {
      const w = WEATHER[preset] || WEATHER.sunny;
      st.rain = w.rain; st.snow = w.snow; st.wind = Math.max(w.wind, typeof wind === 'number' ? wind : 0); st.dirty = true;
      for (const s of st.sims.values()) s.stillKey = null;
      wake();
    },
    setRunning(on) {
      st.running = !!on;
      if (st.running) wake(); else { stopLoop(); clearAll(); st.sims.clear(); }
    },
    setReduced(on) { st.reduced = !!on; st.dirty = true; for (const s of st.sims.values()) s.stillKey = null; wake(); },
    dispose() {
      stopLoop(); st.running = false; st.sims.clear();
      document.removeEventListener('visibilitychange', onVis);
    },
    info() {
      let drops = 0, flakes = 0;
      for (const s of st.sims.values()) { drops += s.drops.length; flakes += s.flakes.length; }
      return { running: st.running, loop: !!st.raf, cards: st.sims.size, drops, flakes, reduced: st.reduced };
    },
  };
}
