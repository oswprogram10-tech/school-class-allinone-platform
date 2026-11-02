import * as THREE from '../vendor/three/three.module.js';
import './game-rules.js';
const Rules = globalThis.EduRules;
const GAME_BASE = location.pathname.match(/^\/play\/[a-z0-9][a-z0-9_-]*(?:\/class\/[A-Za-z0-9_-]{1,200})?/)?.[0] || '';
const gamePath = path => `${GAME_BASE}/${String(path).replace(/^\/+/, '')}`;

/* =============== 파라미터 / 상태 =============== */
const params = new URLSearchParams(location.search);
const ROOM = (params.get('room') || '').toUpperCase();
const DEMO_MAP = params.get('map'); // 교사 미리보기/연습 모드
const NICK = params.get('nick') || '연습생';
const $ = id => document.getElementById(id);
const overlay = $('overlay');

const SPEED = { SLOW: 9, NORMAL: 12, FAST: 15 };
const MAX_BOOST = 1.4;
const LANE_X = 2;
const THEMES = {
  DESERT: { sky: 0xf5d9a8, ground: 0xc89852, deco: 0x9a641a, curb: 0x7c4e12, ambient: 0xfacc15, fogDist: [40, 140] },
  FOREST: { sky: 0xa8dcf5, ground: 0x3d7a3d, deco: 0x1f4a24, curb: 0x4a4a4a, ambient: 0x4ade80, fogDist: [40, 130] },
  SPACE: { sky: 0x070719, ground: 0x242450, deco: 0x6d28d9, curb: 0x3b82f6, ambient: 0x60a5fa, fogDist: [50, 160] },
};

let game = null;      // { title, rules, questions }
let session = null;   // { studentId }
let socket = null;
let S = null;         // 런 상태
let isMuted = false;
let camSmoothY = 0;
let countdownInterval = null;
let countdownTimeout = null;
let countdownVersion = 0;

/* =============== 오디오 & BGM 엔진 (Web Audio API) =============== */
let actx = null;
function getAudioContext() {
  if (!actx) {
    actx = new (window.AudioContext || window.webkitAudioContext)();
  }
  if (actx.state === 'suspended') {
    actx.resume();
  }
  return actx;
}

function playTone(freq, dur = 0.12, type = 'sine', vol = 0.15) {
  if (isMuted) return;
  try {
    const ctx = getAudioContext();
    const o = ctx.createOscillator();
    const g = ctx.createGain();
    o.type = type;
    o.frequency.value = freq;
    g.gain.setValueAtTime(vol, ctx.currentTime);
    g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + dur);
    o.connect(g);
    g.connect(ctx.destination);
    o.start();
    o.stop(ctx.currentTime + dur);
  } catch {}
}

const sfx = {
  coin: () => { playTone(1200, 0.08, 'square', 0.06); },
  jump: () => { playTone(450, 0.14, 'triangle', 0.12); },
  slide: () => { playTone(240, 0.12, 'sawtooth', 0.08); },
  item: () => {
    playTone(587.33, 0.08, 'triangle', 0.15);
    setTimeout(() => playTone(880.00, 0.08, 'triangle', 0.16), 60);
    setTimeout(() => playTone(1174.66, 0.2, 'triangle', 0.18), 120);
  },
  shieldBreak: () => {
    playTone(1800, 0.05, 'sawtooth', 0.18);
    setTimeout(() => playTone(400, 0.25, 'square', 0.2), 40);
  },
  boost: () => {
    playTone(300, 0.1, 'sawtooth', 0.15);
    setTimeout(() => playTone(600, 0.12, 'sawtooth', 0.18), 70);
    setTimeout(() => playTone(1200, 0.25, 'triangle', 0.2), 140);
  },
  ok: () => {
    playTone(523.25, 0.08, 'triangle', 0.15);
    setTimeout(() => playTone(659.25, 0.08, 'triangle', 0.15), 70);
    setTimeout(() => playTone(783.99, 0.08, 'triangle', 0.15), 140);
    setTimeout(() => playTone(1046.5, 0.22, 'triangle', 0.18), 210);
  },
  bad: () => {
    playTone(220, 0.15, 'sawtooth', 0.2);
    setTimeout(() => playTone(164.81, 0.35, 'sawtooth', 0.25), 90);
  },
  hit: () => { playTone(180, 0.15, 'square', 0.12); },
  step: () => {
    if (isMuted) return;
    playTone(95 + Math.random() * 20, 0.035, 'square', 0.02);
  },
  monsterRoar: () => {
    if (isMuted) return;
    try {
      const ctx = getAudioContext();
      const o = ctx.createOscillator();
      const g = ctx.createGain();
      o.type = 'sawtooth';
      o.frequency.setValueAtTime(115, ctx.currentTime);
      o.frequency.exponentialRampToValueAtTime(55, ctx.currentTime + 0.38);
      g.gain.setValueAtTime(0.24, ctx.currentTime);
      g.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.42);
      o.connect(g);
      g.connect(ctx.destination);
      o.start();
      o.stop(ctx.currentTime + 0.42);
    } catch {}
  },
  finish: () => {
    const notes = [523.25, 659.25, 783.99, 1046.5, 783.99, 1046.5];
    notes.forEach((freq, idx) => {
      setTimeout(() => playTone(freq, 0.2, 'triangle', 0.18), idx * 110);
    });
  },
  lifeUp: () => {
    if (isMuted) return;
    const notes = [440, 554.37, 659.25, 880];
    notes.forEach((freq, idx) => {
      setTimeout(() => playTone(freq, 0.11, 'triangle', 0.18), idx * 65);
    });
  }
};

let bgmTimer = null;
let bgmStep = 0;
const bgmNotes = [
  261.63, 329.63, 392.00, 523.25, 392.00, 329.63, 293.66, 349.23,
  440.00, 349.23, 329.63, 392.00, 261.63, 329.63, 392.00, 523.25
];
function startBGM() {
  stopBGM();
  if (isMuted) return;
  bgmStep = 0;
  bgmTimer = setInterval(() => {
    if (isMuted || !S || S.state !== 'run') return;
    const f = bgmNotes[bgmStep % bgmNotes.length];
    playTone(f * 0.5, 0.08, 'triangle', 0.035);
    if (bgmStep % 2 === 0) {
      playTone(f, 0.06, 'sine', 0.025);
    }
    bgmStep++;
  }, 160);
}
function stopBGM() {
  if (bgmTimer) {
    clearInterval(bgmTimer);
    bgmTimer = null;
  }
}

const soundToggleBtn = $('soundToggle');
if (soundToggleBtn) {
  soundToggleBtn.onclick = () => {
    isMuted = !isMuted;
    soundToggleBtn.textContent = isMuted ? '🔇 소리 꺼짐' : '🔊 소리 켜짐';
    if (isMuted) stopBGM();
    else if (S && S.state === 'run') startBGM();
  };
}

/* =============== Three.js 장면 구성 =============== */
const canvas = $('c');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'low-power' });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5));
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(65, 1, 0.1, 220);
scene.add(new THREE.HemisphereLight(0xffffff, 0x444466, 1.2));
const sun = new THREE.DirectionalLight(0xffffff, 1.3);
sun.position.set(6, 14, 8);
scene.add(sun);

function resize() {
  renderer.setSize(innerWidth, innerHeight, false);
  camera.aspect = innerWidth / innerHeight;
  camera.updateProjectionMatrix();
}
addEventListener('resize', resize);
resize();

const mat = (c, opts = {}) => new THREE.MeshLambertMaterial({ color: c, ...opts });
const boxGeo = new THREE.BoxGeometry(1, 1, 1);
function box(w, h, d, color, opts = {}) {
  const m = new THREE.Mesh(boxGeo, mat(color, opts));
  m.scale.set(w, h, d);
  return m;
}

/* =============== 플레이어 모델 & 쉴드 돔 =============== */
const player = new THREE.Group();
const body = box(0.8, 1.0, 0.55, 0x3b82f6);
body.position.y = 0.8;
const head = new THREE.Mesh(new THREE.SphereGeometry(0.32, 10, 8), mat(0xfcd34d));
head.position.y = 1.55;
const cap = box(0.4, 0.1, 0.45, 0xef4444);
cap.position.set(0, 1.75, 0.05);
const armL = box(0.2, 0.7, 0.25, 0x60a5fa);
armL.position.set(-0.55, 0.85, 0);
const armR = box(0.2, 0.7, 0.25, 0x60a5fa);
armR.position.set(0.55, 0.85, 0);
const legL = box(0.28, 0.55, 0.3, 0x1e3a8a);
legL.position.set(-0.22, 0.27, 0);
const legR = box(0.28, 0.55, 0.3, 0x1e3a8a);
legR.position.set(0.22, 0.27, 0);

const shieldMesh = new THREE.Mesh(
  new THREE.SphereGeometry(1.2, 16, 12),
  new THREE.MeshBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.35, wireframe: true })
);
shieldMesh.position.y = 1.0;
shieldMesh.visible = false;

player.add(body, head, cap, armL, armR, legL, legR, shieldMesh);

const blob = new THREE.Mesh(new THREE.CircleGeometry(0.65, 14), new THREE.MeshBasicMaterial({ color: 0x000000, transparent: true, opacity: 0.35 }));
blob.rotation.x = -Math.PI / 2;
blob.position.y = 0.03;
scene.add(player, blob);

/* =============== [Phase C] 템플런 추적자 몬스터 (수호 골렘 / Quiz Golem) =============== */
const monsterGroup = new THREE.Group();

// 몸체 (상체/어깨가 매우 거대하고 위압적인 실루엣의 사원 석재)
const mBody = box(1.7, 1.5, 1.1, 0x1e293b);
mBody.position.y = 1.55;

// 거대한 바위 견갑
const mShoulderL = box(0.65, 0.65, 0.75, 0x334155);
mShoulderL.position.set(-1.1, 2.05, 0);
const mShoulderR = box(0.65, 0.65, 0.75, 0x334155);
mShoulderR.position.set(1.1, 2.05, 0);

// 가슴 중앙 붉은 마그마 룬 코어
const mCore = new THREE.Mesh(
  new THREE.BoxGeometry(0.45, 0.45, 0.2),
  new THREE.MeshLambertMaterial({ color: 0xef4444, emissive: 0xb91c1c })
);
mCore.position.set(0, 1.6, 0.52);

// 머리 (사나운 이마와 위협적인 턱)
const mHead = new THREE.Group();
const mHeadBase = box(0.85, 0.8, 0.85, 0x1e293b);
mHeadBase.position.y = 2.45;

// 이글거리는 붉은 눈빛
const eyeMat = new THREE.MeshBasicMaterial({ color: 0xff1e1e });
const eyeGeo = new THREE.BoxGeometry(0.16, 0.09, 0.1);
const mEyeL = new THREE.Mesh(eyeGeo, eyeMat);
mEyeL.position.set(-0.22, 2.5, 0.42);
const mEyeR = new THREE.Mesh(eyeGeo, eyeMat);
mEyeR.position.set(0.22, 2.5, 0.42);

// 위협적인 바위 뿔
const mHornL = box(0.18, 0.5, 0.18, 0x475569);
mHornL.position.set(-0.42, 2.85, -0.05);
mHornL.rotation.z = 0.35;
mHornL.rotation.x = -0.15;
const mHornR = box(0.18, 0.5, 0.18, 0x475569);
mHornR.position.set(0.42, 2.85, -0.05);
mHornR.rotation.z = -0.35;
mHornR.rotation.x = -0.15;

// 거친 턱
const mJaw = box(0.55, 0.22, 0.3, 0x334155);
mJaw.position.set(0, 2.15, 0.35);

mHead.add(mHeadBase, mEyeL, mEyeR, mHornL, mHornR, mJaw);

// 거대한 양팔과 바위 주먹
const mArmGroupL = new THREE.Group();
mArmGroupL.position.set(-1.1, 1.95, 0);
const mArmUpperL = box(0.42, 1.0, 0.42, 0x334155);
mArmUpperL.position.y = -0.5;
const mFistL = box(0.55, 0.55, 0.6, 0x0f172a);
mFistL.position.set(0, -1.1, 0.1);
mArmGroupL.add(mArmUpperL, mFistL);

const mArmGroupR = new THREE.Group();
mArmGroupR.position.set(1.1, 1.95, 0);
const mArmUpperR = box(0.42, 1.0, 0.42, 0x334155);
mArmUpperR.position.y = -0.5;
const mFistR = box(0.55, 0.55, 0.6, 0x0f172a);
mFistR.position.set(0, -1.1, 0.1);
mArmGroupR.add(mArmUpperR, mFistR);

// 육중한 두 다리
const mLegGroupL = new THREE.Group();
mLegGroupL.position.set(-0.5, 0.85, 0);
const mLegL = box(0.48, 0.85, 0.5, 0x1e293b);
mLegL.position.y = -0.42;
mLegGroupL.add(mLegL);

const mLegGroupR = new THREE.Group();
mLegGroupR.position.set(0.5, 0.85, 0);
const mLegR = box(0.48, 0.85, 0.5, 0x1e293b);
mLegR.position.y = -0.42;
mLegGroupR.add(mLegR);

monsterGroup.add(mBody, mShoulderL, mShoulderR, mCore, mHead, mArmGroupL, mArmGroupR, mLegGroupL, mLegGroupR);

// 몬스터 바닥 그림자
const monsterBlob = new THREE.Mesh(
  new THREE.CircleGeometry(1.3, 16),
  new THREE.MeshBasicMaterial({ color: 0x000000, transparent: true, opacity: 0.45 })
);
monsterBlob.rotation.x = -Math.PI / 2;
monsterBlob.position.y = 0.03;

scene.add(monsterGroup, monsterBlob);

/* =============== [Phase B & D] 완전 무봉제 연속 롤러코스터 도로 (Seamless Road Ribbon) =============== */
let roadCanvas = null;
let roadCtx = null;
let roadTex = null;

function initRoadTexture() {
  roadCanvas = document.createElement('canvas');
  roadCanvas.width = 512;
  roadCanvas.height = 512;
  roadCtx = roadCanvas.getContext('2d');
  roadTex = new THREE.CanvasTexture(roadCanvas);
  roadTex.wrapS = THREE.RepeatWrapping;
  roadTex.wrapT = THREE.RepeatWrapping;
  roadTex.repeat.set(1, 30);
}

function updateRoadTextureTheme(themeName) {
  if (!roadCtx) initRoadTexture();
  const t = THEMES[themeName] || THEMES.DESERT;
  const groundHex = '#' + t.ground.toString(16).padStart(6, '0');
  const curbHex = '#' + t.curb.toString(16).padStart(6, '0');

  // 도로 바탕면
  roadCtx.fillStyle = groundHex;
  roadCtx.fillRect(0, 0, 512, 512);

  // 고대 사원 돌바닥 타일 그리드
  roadCtx.strokeStyle = 'rgba(0, 0, 0, 0.15)';
  roadCtx.lineWidth = 2.5;
  for (let y = 0; y < 512; y += 64) {
    roadCtx.beginPath();
    roadCtx.moveTo(0, y);
    roadCtx.lineTo(512, y);
    roadCtx.stroke();
  }
  for (let x = 45; x < 468; x += 105) {
    roadCtx.beginPath();
    roadCtx.moveTo(x, 0);
    roadCtx.lineTo(x, 512);
    roadCtx.stroke();
  }

  // 도로 좌우 양쪽 짙은 석재 경계석 (Curbs)
  roadCtx.fillStyle = curbHex;
  roadCtx.fillRect(0, 0, 42, 512);
  roadCtx.fillRect(470, 0, 42, 512);

  // 경계석 입체 하이라이트 & 그림자
  roadCtx.fillStyle = 'rgba(255, 255, 255, 0.3)';
  roadCtx.fillRect(40, 0, 3, 512);
  roadCtx.fillStyle = 'rgba(0, 0, 0, 0.35)';
  roadCtx.fillRect(469, 0, 3, 512);

  // 3레인 구분 흰색 점선 (Dashed Lines)
  roadCtx.fillStyle = 'rgba(255, 255, 255, 0.7)';
  const dashH = 34, gapH = 30;
  const lane1X = 184, lane2X = 328;
  for (let y = 6; y < 512; y += dashH + gapH) {
    roadCtx.fillRect(lane1X, y, 7, dashH);
    roadCtx.fillRect(lane2X, y, 7, dashH);
  }

  roadTex.needsUpdate = true;
}

initRoadTexture();
updateRoadTextureTheme('DESERT');

// 단 하나의 완전 연속 일체형 도로 리본 메시 (틈새/단차 0%)
const TOTAL_TRACK_LEN = 240;
const SEG_Z = 120; // 2m마다 세그먼트 (총 120구간 = 240m)
const roadGeo = new THREE.PlaneGeometry(8.6, TOTAL_TRACK_LEN, 2, SEG_Z);
roadGeo.rotateX(-Math.PI / 2); // XZ 평면으로 눕힘

const roadMat = new THREE.MeshLambertMaterial({ map: roadTex, roughness: 0.8 });
const roadMesh = new THREE.Mesh(roadGeo, roadMat);
roadMesh.position.set(0, 0, 0);
scene.add(roadMesh);

// 횃불 및 사원 기둥 환경 오브젝트 풀
const torchFlames = [];
function createTorchPedestal(x, z) {
  const g = new THREE.Group();
  const base = box(0.5, 0.4, 0.5, 0x475569);
  base.position.y = 0.2;
  const pillar = box(0.3, 1.4, 0.3, 0x64748b);
  pillar.position.y = 1.1;
  const bowl = box(0.6, 0.25, 0.6, 0x334155);
  bowl.position.y = 1.9;
  const flameCore = box(0.25, 0.45, 0.25, 0xf97316);
  flameCore.position.y = 2.2;
  const flameGlow = box(0.18, 0.35, 0.18, 0xfacc15);
  flameGlow.position.y = 2.22;
  g.add(base, pillar, bowl, flameCore, flameGlow);
  g.position.set(x, 0, z);

  torchFlames.push({ flameCore, flameGlow, phase: Math.random() * Math.PI * 2 });
  return g;
}

const TORCH_N = 14;
const torches = [];
for (let i = 0; i < TORCH_N; i++) {
  const tg = new THREE.Group();
  const torchL = createTorchPedestal(-4.6, 0);
  const torchR = createTorchPedestal(4.6, 0);
  tg.add(torchL, torchR);
  scene.add(tg);
  torches.push(tg);
}

const PILLAR_N = 18;
const pillars = [];
const decoMat = mat(0x9a641a);
for (let i = 0; i < PILLAR_N; i++) {
  const pg = new THREE.Group();
  const pL = new THREE.Mesh(boxGeo, decoMat);
  const pR = new THREE.Mesh(boxGeo, decoMat);
  const hL = 2.5 + Math.random() * 4.5;
  const hR = 2.5 + Math.random() * 4.5;
  pL.scale.set(1.4, hL, 1.4);
  pL.position.set(-6.2 - Math.random() * 1.5, hL / 2, 0);
  pR.scale.set(1.4, hR, 1.4);
  pR.position.set(6.2 + Math.random() * 1.5, hR / 2, 0);
  pg.add(pL, pR);
  scene.add(pg);
  pillars.push(pg);
}

/* =============== 파티클 시스템 (VFX) =============== */
const MAX_PARTICLES = 140;
const particleGeo = new THREE.BoxGeometry(0.18, 0.18, 0.18);
const particles = [];
for (let i = 0; i < MAX_PARTICLES; i++) {
  const pMesh = new THREE.Mesh(particleGeo, new THREE.MeshBasicMaterial({ color: 0xffffff }));
  pMesh.visible = false;
  pMesh.userData = { vx: 0, vy: 0, vz: 0, life: 0, maxLife: 1 };
  scene.add(pMesh);
  particles.push(pMesh);
}

function spawnParticles(x, y, z, colorHex, count = 30, speedMult = 1) {
  let spawned = 0;
  for (const p of particles) {
    if (!p.visible) {
      p.visible = true;
      p.position.set(x, y, z);
      p.material.color.setHex(colorHex);
      const angle = Math.random() * Math.PI * 2;
      const spd = (3 + Math.random() * 6) * speedMult;
      p.userData.vx = Math.cos(angle) * spd * 0.8;
      p.userData.vy = (4 + Math.random() * 7) * speedMult;
      p.userData.vz = Math.sin(angle) * spd * 0.8;
      p.userData.life = 0;
      p.userData.maxLife = 0.6 + Math.random() * 0.5;
      spawned++;
      if (spawned >= count) break;
    }
  }
}

function updateParticles(dt) {
  for (const p of particles) {
    if (p.visible) {
      p.userData.life += dt;
      if (p.userData.life >= p.userData.maxLife) {
        p.visible = false;
        continue;
      }
      p.userData.vy -= 16 * dt;
      p.position.x += p.userData.vx * dt;
      p.position.y += p.userData.vy * dt;
      p.position.z += p.userData.vz * dt;
      p.rotation.x += dt * 5;
      p.rotation.y += dt * 5;
      const scale = Math.max(0.01, 1 - (p.userData.life / p.userData.maxLife));
      p.scale.set(scale, scale, scale);
    }
  }
}

/* =============== [Phase B] 템플런형 3D 장애물 모델링 =============== */
const obstacles = [], coins = [], itemPool = [];

// 1) 쓰러진 이끼 고목 (Fallen Mossy Log) 생성
function createFallenLogMesh() {
  const g = new THREE.Group();
  // 갈색 통나무
  const trunkGeo = new THREE.CylinderGeometry(0.32, 0.32, 1.85, 8);
  const trunkMat = mat(0x5c3d1e);
  const trunk = new THREE.Mesh(trunkGeo, trunkMat);
  trunk.rotation.z = Math.PI / 2;
  trunk.position.y = 0.32;
  g.add(trunk);

  // 부러진 옹이 나뭇가지 2개
  const knot1 = box(0.18, 0.25, 0.18, 0x4a2e12);
  knot1.position.set(-0.4, 0.55, 0.1);
  const knot2 = box(0.15, 0.22, 0.15, 0x4a2e12);
  knot2.position.set(0.4, 0.52, -0.1);
  g.add(knot1, knot2);

  // 초록색 이끼 패치
  const moss1 = box(0.4, 0.08, 0.3, 0x2e7d32);
  moss1.position.set(0.1, 0.62, 0);
  const moss2 = box(0.3, 0.08, 0.25, 0x388e3c);
  moss2.position.set(-0.5, 0.61, -0.05);
  g.add(moss1, moss2);

  return g;
}

// 2) 고대 신전 무너진 석재 파편 (Ruin Stones) 생성
function createRuinStonesMesh() {
  const g = new THREE.Group();
  const stone1 = box(0.85, 0.45, 0.6, 0x64748b);
  stone1.position.set(-0.35, 0.22, 0);
  stone1.rotation.y = 0.2;

  const stone2 = box(0.95, 0.55, 0.65, 0x475569);
  stone2.position.set(0.3, 0.27, -0.05);
  stone2.rotation.z = -0.15;

  const stoneTop = box(0.6, 0.3, 0.5, 0x94a3b8);
  stoneTop.position.set(0, 0.62, 0);
  stoneTop.rotation.y = -0.3;

  g.add(stone1, stone2, stoneTop);
  return g;
}

// 3) 불타는 고대 룬문자 아치 (Flaming Runestone Arch) 생성
function createFlamingArchMesh() {
  const g = new THREE.Group();
  // 양쪽 석재 기둥
  const p1 = box(0.28, 2.3, 0.28, 0x475569);
  p1.position.set(-0.95, 1.15, 0);
  const p2 = box(0.28, 2.3, 0.28, 0x475569);
  p2.position.set(0.95, 1.15, 0);

  // 기둥 상단 주두 장식
  const cap1 = box(0.4, 0.15, 0.4, 0x64748b);
  cap1.position.set(-0.95, 2.35, 0);
  const cap2 = box(0.4, 0.15, 0.4, 0x64748b);
  cap2.position.set(0.95, 2.35, 0);

  // 상단 룬 가로 석조 빔
  const beam = box(2.0, 0.45, 0.4, 0x334155);
  beam.position.y = 2.4;

  // 아치 아래 일렁이는 불꽃 화염 큐브들 (높이 1.35m)
  const flames = [];
  [-0.55, -0.2, 0.15, 0.5].forEach((fx, idx) => {
    const fCore = box(0.26, 0.55, 0.2, 0xf97316);
    fCore.position.set(fx, 1.6, 0);
    const fGlow = box(0.18, 0.45, 0.15, 0xfacc15);
    fGlow.position.set(fx, 1.65, 0);
    g.add(fCore, fGlow);
    flames.push({ fCore, fGlow, phase: idx * 1.5 });
  });

  g.add(p1, p2, cap1, cap2, beam);
  g.userData = { flames };
  return g;
}

// 장애물 14개 풀 구축
for (let i = 0; i < 14; i++) {
  const g = new THREE.Group();
  const fallenLog = createFallenLogMesh();
  const ruinStones = createRuinStonesMesh();
  const flamingArch = createFlamingArchMesh();

  g.add(fallenLog, ruinStones, flamingArch);
  g.visible = false;
  g.userData = { 
    fallenLog, 
    ruinStones, 
    flamingArch, 
    type: 'low', 
    subType: 'log',
    active: false, 
    hit: false 
  };
  scene.add(g);
  obstacles.push(g);
}

// 코인 풀
const coinGeo = new THREE.CylinderGeometry(0.3, 0.3, 0.08, 12);
const coinMat = mat(0xfacc15);
for (let i = 0; i < 35; i++) {
  const c = new THREE.Mesh(coinGeo, coinMat);
  c.rotation.x = Math.PI / 2;
  c.visible = false;
  c.userData = { active: false };
  scene.add(c);
  coins.push(c);
}

// 템플런 스타일 4종 파워업 아이템 풀
const ITEM_TYPES = ['SHIELD', 'MAGNET', 'HINT', 'BOOST'];

function createItemMesh(type) {
  const g = new THREE.Group();
  if (type === 'SHIELD') {
    const mesh = new THREE.Mesh(new THREE.OctahedronGeometry(0.45, 0), new THREE.MeshLambertMaterial({ color: 0x38bdf8 }));
    const ring = new THREE.Mesh(new THREE.TorusGeometry(0.65, 0.06, 8, 16), new THREE.MeshBasicMaterial({ color: 0x7dd3fc }));
    ring.rotation.x = Math.PI / 2;
    g.add(mesh, ring);
  } else if (type === 'MAGNET') {
    const base = box(0.7, 0.7, 0.25, 0xef4444);
    const tipL = box(0.25, 0.3, 0.26, 0xe2e8f0);
    tipL.position.set(-0.25, -0.3, 0);
    const tipR = box(0.25, 0.3, 0.26, 0xe2e8f0);
    tipR.position.set(0.25, -0.3, 0);
    g.add(base, tipL, tipR);
  } else if (type === 'HINT') {
    const orb = new THREE.Mesh(new THREE.SphereGeometry(0.4, 12, 10), new THREE.MeshLambertMaterial({ color: 0xa855f7 }));
    const ring = new THREE.Mesh(new THREE.TorusGeometry(0.6, 0.05, 8, 16), new THREE.MeshBasicMaterial({ color: 0xe9d5ff }));
    ring.rotation.x = Math.PI / 3;
    g.add(orb, ring);
  } else if (type === 'BOOST') {
    const core = box(0.3, 0.8, 0.3, 0xf59e0b);
    const wingL = box(0.6, 0.25, 0.2, 0xfbbf24);
    wingL.position.set(-0.4, 0.15, 0);
    wingL.rotation.z = Math.PI / 6;
    const wingR = box(0.6, 0.25, 0.2, 0xfbbf24);
    wingR.position.set(0.4, 0.15, 0);
    wingR.rotation.z = -Math.PI / 6;
    g.add(core, wingL, wingR);
  }
  g.position.y = 1.0;
  return g;
}

for (let i = 0; i < 8; i++) {
  const itemGroup = new THREE.Group();
  const subMeshes = {};
  ITEM_TYPES.forEach(t => {
    const m = createItemMesh(t);
    m.visible = false;
    itemGroup.add(m);
    subMeshes[t] = m;
  });
  itemGroup.visible = false;
  itemGroup.userData = { active: false, type: 'SHIELD', subMeshes, bobPhase: Math.random() * Math.PI * 2 };
  scene.add(itemGroup);
  itemPool.push(itemGroup);
}

/* =============== [Phase B] 입체 3D OX 분기 게이트 =============== */
function makeGate() {
  const g = new THREE.Group();
  
  // 웅장한 사원 양식 3개 기둥 (받침대 + 기둥 + 상단 주두)
  [-3.8, 0, 3.8].forEach(x => {
    const base = box(0.65, 0.4, 0.65, 0x1e293b);
    base.position.set(x, 0.2, 0);
    const p = box(0.45, 3.6, 0.45, 0x334155);
    p.position.set(x, 2.0, 0);
    const cap = box(0.65, 0.35, 0.65, 0x475569);
    cap.position.set(x, 3.9, 0);
    g.add(base, p, cap);
  });

  const gateParts = {};

  [[-1.9, 'O', 0x16a34a], [1.9, 'X', 0xdc2626]].forEach(([x, sign, c]) => {
    // 상단 빔
    const beam = box(3.4, 0.85, 0.6, c);
    beam.position.set(x, 4.0, 0);
    g.add(beam);

    // [Phase B] 입체 3D O / 3D X 심볼 조형물!
    const emblemGroup = new THREE.Group();
    if (sign === 'O') {
      // 거대한 3D 그린 토러스 링
      const oMesh = new THREE.Mesh(new THREE.TorusGeometry(0.55, 0.16, 8, 18), new THREE.MeshLambertMaterial({ color: 0xffffff }));
      emblemGroup.add(oMesh);
    } else {
      // 거대한 3D 레드 X 교차 바
      const xBar1 = box(1.1, 0.28, 0.28, 0xffffff);
      xBar1.rotation.z = Math.PI / 4;
      const xBar2 = box(1.1, 0.28, 0.28, 0xffffff);
      xBar2.rotation.z = -Math.PI / 4;
      emblemGroup.add(xBar1, xBar2);
    }
    emblemGroup.position.set(x, 4.0, 0.38);
    g.add(emblemGroup);

    // 게이트 통과 커튼 (반투명 발광)
    const curtain = new THREE.Mesh(
      new THREE.PlaneGeometry(3.3, 3.4), 
      new THREE.MeshBasicMaterial({ color: c, transparent: true, opacity: 0.35, side: THREE.DoubleSide })
    );
    curtain.position.set(x, 1.7, 0);
    g.add(curtain);

    // 바닥 유도 발광선 (18미터 길이)
    const guideLine = new THREE.Mesh(
      new THREE.PlaneGeometry(3.3, 18),
      new THREE.MeshBasicMaterial({ color: c, transparent: true, opacity: 0.4 })
    );
    guideLine.rotation.x = -Math.PI / 2;
    guideLine.position.set(x, 0.02, 9);
    g.add(guideLine);

    gateParts[sign] = { beam, curtain, guideLine, emblemGroup };
  });

  g.visible = false;
  g.userData = { q: -1, gateParts };
  scene.add(g);
  return g;
}
const gates = [makeGate(), makeGate(), makeGate()];

// 결승선 아치
const finishGroup = new THREE.Group();
const finishBeam = box(8.2, 0.8, 0.5, 0xf59e0b);
finishBeam.position.y = 3.6;
const finishPostL = box(0.5, 3.8, 0.5, 0x334155);
finishPostL.position.set(-4, 1.9, 0);
const finishPostR = box(0.5, 3.8, 0.5, 0x334155);
finishPostR.position.set(4, 1.9, 0);
const finishLineFloor = box(8.2, 0.05, 1.5, 0xffffff);
finishLineFloor.position.y = 0.04;
finishGroup.add(finishBeam, finishPostL, finishPostR, finishLineFloor);
finishGroup.visible = false;
scene.add(finishGroup);

/* =============== [Phase D] 트랙 고저차 (Elevation & Curvature) 엔진 =============== */
function getTrackY(d) {
  if (!S) return 0;
  // 각 퀴즈 게이트 주변(진입 28m 전 ~ 통과 후 14m) 및 결승선 앞뒤는 시야 확보를 위해 부드럽게 평탄화 (Flat)
  let damp = 1.0;
  if (S.gateDist) {
    for (let i = 0; i < S.gateDist.length; i++) {
      const g = S.gateDist[i];
      const diff = Math.abs(d - (g - 8));
      if (diff < 28) {
        // 코사인 스무스스텝으로 0에 수렴
        const factor = (1 - Math.cos((diff / 28) * Math.PI)) * 0.5;
        damp = Math.min(damp, factor);
      }
    }
  }
  if (S.finishDist && Math.abs(d - S.finishDist) < 35) {
    const diffF = Math.abs(d - S.finishDist);
    const factorF = (1 - Math.cos((diffF / 35) * Math.PI)) * 0.5;
    damp = Math.min(damp, factorF);
  }
  if (d < 30) {
    damp = Math.min(damp, Math.max(0, d / 30));
  }

  // 완만한 언덕과 골짜기 (파장 110m, 진폭 1.45m + 2차 파장 60m, 진폭 0.5m)
  const wave = Math.sin(d * 0.055) * 1.45 + Math.sin(d * 0.11 + 1.2) * 0.5;
  return wave * damp;
}

function getTrackSlope(d) {
  const delta = 1.5;
  return (getTrackY(d + delta) - getTrackY(d - delta)) / (delta * 2);
}

/* =============== [Phase D] 환경 앰비언스 부유 파티클 (Ambient Motes) =============== */
const ambientGroup = new THREE.Group();
const ambientMat = new THREE.MeshBasicMaterial({ color: 0xfacc15, transparent: true, opacity: 0.65 });
const ambientGeo = new THREE.BoxGeometry(0.12, 0.12, 0.12);
const ambientParticles = [];

for (let i = 0; i < 35; i++) {
  const p = new THREE.Mesh(ambientGeo, ambientMat);
  p.position.set(
    (Math.random() - 0.5) * 16,
    Math.random() * 4.5 + 0.5,
    -(Math.random() * 40)
  );
  p.userData = {
    rx: Math.random() * 0.04 - 0.02,
    ry: Math.random() * 0.04 - 0.02,
    speedY: Math.random() * 0.3 - 0.15,
    baseX: p.position.x,
    wobblePhase: Math.random() * Math.PI * 2
  };
  ambientGroup.add(p);
  ambientParticles.push(p);
}
scene.add(ambientGroup);

/* =============== 게임 루프 및 메카닉 =============== */
function updateRoad(startD) {
  const pos = roadGeo.attributes.position;
  const stepD = TOTAL_TRACK_LEN / SEG_Z; // 2.0m 간격 세그먼트
  for (let j = 0; j <= SEG_Z; j++) {
    const curD = startD + j * stepD;
    const curY = getTrackY(curD);
    const zPos = -curD;
    for (let i = 0; i < 3; i++) {
      const idx = j * 3 + i;
      pos.setY(idx, curY);
      pos.setZ(idx, zPos);
    }
  }
  pos.needsUpdate = true;
  roadGeo.computeVertexNormals();

  // 환경 횃불 스탠드 배치 (18m 간격)
  const torchSpacing = 18;
  torches.forEach((tg, idx) => {
    const baseTorchD = Math.floor(startD / torchSpacing) * torchSpacing + idx * torchSpacing;
    const tD = baseTorchD < startD ? baseTorchD + TORCH_N * torchSpacing : baseTorchD;
    tg.position.set(0, getTrackY(tD), -tD);
    tg.rotation.x = -Math.atan(getTrackSlope(tD));
  });

  // 환경 사원 기둥 배치 (14m 간격)
  const pillarSpacing = 14;
  pillars.forEach((pg, idx) => {
    const basePillarD = Math.floor(startD / pillarSpacing) * pillarSpacing + idx * pillarSpacing;
    const pD = basePillarD < startD ? basePillarD + PILLAR_N * pillarSpacing : basePillarD;
    pg.position.set(0, getTrackY(pD), -pD);
    pg.rotation.x = -Math.atan(getTrackSlope(pD));
  });
}

function applyTheme(name) {
  const t = THEMES[name] || THEMES.DESERT;
  scene.background = new THREE.Color(t.sky);
  scene.fog = new THREE.Fog(t.sky, t.fogDist[0], t.fogDist[1]);
  decoMat.color.set(t.deco);
  if (t.ambient) ambientMat.color.set(t.ambient);
  updateRoadTextureTheme(name);
}

function initRun(resume) {
  const base = SPEED[game.rules.speed] || 12;
  game.course ||= Rules.createCourse(game);
  const { gateDist, finishDist } = game.course;
  const qi = resume ? Math.min(resume.qIndex, game.questions.length) : 0;
  const startDist = resume?.distance ?? (qi > 0 ? gateDist[qi - 1] + 12 : 0);

  S = {
    base, gateDist, finishDist, qi, state: 'run', time: (resume?.timeMs || 0) / 1000,
    d: startDist,
    lane: 0, x: 0, y: 0, vy: 0, sliding: 0, lastDir: -1,
    boost: Math.min(MAX_BOOST, 1 + (resume?.combo || 0) * 0.08), slow: 0, inv: resume?.inv || 0, stun: 0, shake: 0,
    lives: resume ? resume.lives : game.rules.maxLives, score: resume ? resume.score : 0,
    combo: resume?.combo || 0, answers: resume && resume.answers ? resume.answers : [],
    courseIndex: 0, consumed: new Set(resume?.consumed || []), explTimer: 0,
    shield: !!resume?.shield,
    magnetTimer: resume?.magnetTimer || 0,
    hintActive: !!resume?.hintActive,
    boostTimer: resume?.boostTimer || 0,
    monsterDist: 5.2,
    monsterTargetDist: 5.2,
    monsterRoar: 0,
    lastStepSw: 0,
    coinCount: resume && resume.coinCount ? resume.coinCount : 0,
  };

  camSmoothY = getTrackY(startDist);
  const mGroundY = getTrackY(startDist - 5.2);
  monsterGroup.visible = true;
  monsterBlob.visible = true;
  monsterGroup.position.set(0, mGroundY, -(startDist - 5.2));
  monsterGroup.rotation.x = -Math.atan(getTrackSlope(startDist - 5.2));
  monsterBlob.position.set(0, mGroundY + 0.03, -(startDist - 5.2));
  const dv = $('dangerVignette');
  if (dv) dv.classList.remove('active');

  updateRoad(startDist - 12);
  [...obstacles, ...coins, ...itemPool].forEach(o => { o.visible = false; o.userData.active = false; });
  gates.forEach(g => { g.visible = false; g.userData.q = -1; });
  finishGroup.visible = false;
  shieldMesh.visible = false;
  hideExpl();
  $('qbox').style.display = 'none';
  updateHud();
}

function inGateZone() {
  return S.qi < game.questions.length && S.gateDist[S.qi] - S.d < 24;
}

function moveLane(dir) {
  if (!S || S.state !== 'run') return;
  S.lastDir = dir;
  if (inGateZone()) {
    S.lane = dir < 0 ? -1 : 1;
  } else {
    S.lane = Math.max(-1, Math.min(1, S.lane + dir));
  }
}

function jump() {
  if (S && S.state === 'run' && S.y === 0 && S.sliding <= 0) {
    S.vy = 9.4;
    sfx.jump();
  }
}

function slide() {
  if (S && S.state === 'run') {
    if (S.y > 0) S.vy = -15;
    S.sliding = 0.75;
    sfx.slide();
    spawnParticles(S.x, 0.2, -S.d, 0xd9a65a, 8, 0.5);
  }
}

// 키보드 & 터치 입력
addEventListener('keydown', e => {
  const k = e.key.toLowerCase();
  if (k === 'arrowleft' || k === 'a') moveLane(-1);
  else if (k === 'arrowright' || k === 'd') moveLane(1);
  else if (k === ' ' || k === 'arrowup' || k === 'w') { e.preventDefault(); jump(); }
  else if (k === 'arrowdown' || k === 's') slide();
});

document.querySelectorAll('#touch button').forEach(b => {
  b.addEventListener('pointerdown', e => {
    e.preventDefault();
    ({ left: () => moveLane(-1), right: () => moveLane(1), jump, slide })[b.dataset.k]();
  });
});

let tx = 0, ty = 0;
canvas.addEventListener('touchstart', e => {
  tx = e.touches[0].clientX;
  ty = e.touches[0].clientY;
}, { passive: true });

canvas.addEventListener('touchend', e => {
  const dx = e.changedTouches[0].clientX - tx, dy = e.changedTouches[0].clientY - ty;
  if (Math.max(Math.abs(dx), Math.abs(dy)) < 25) return;
  if (Math.abs(dx) > Math.abs(dy)) {
    moveLane(dx < 0 ? -1 : 1);
  } else if (dy < 0) {
    jump();
  } else {
    slide();
  }
});

function acquire(pool) { return pool.find(o => !o.userData.active); }

function spawnAhead() {
  const objects = game.course.objects;
  while (S.courseIndex < objects.length && objects[S.courseIndex].d < S.d + 115) {
    const object = objects[S.courseIndex++];
    const { d, lane } = object;
    if (d < S.d - 14 || S.consumed.has(object.id)) continue;
    if (object.type === 'item') {
      // 아이템 스폰
      const item = acquire(itemPool);
      if (item) {
        const itemType = object.itemType;
        item.userData.objectId = object.id;
        item.userData.active = true;
        item.userData.type = itemType;
        ITEM_TYPES.forEach(t => {
          item.userData.subMeshes[t].visible = (t === itemType);
        });
        item.position.set(lane * LANE_X, getTrackY(d) + 1.0, -d);
        item.visible = true;
      }
    } else if (object.type === 'obstacle') {
      // [Phase B] 템플런형 장애물 스폰 (점프용 고목/석재 vs 슬라이딩용 불꽃아치)
      const o = acquire(obstacles);
      if (o) {
        const isLow = object.subType !== 'arch';
        const type = isLow ? 'low' : 'over';
        const subType = object.subType;

        Object.assign(o.userData, { type, subType, active: true, hit: false, objectId: object.id });
        o.userData.fallenLog.visible = (type === 'low' && subType === 'log');
        o.userData.ruinStones.visible = (type === 'low' && subType === 'stones');
        o.userData.flamingArch.visible = (type === 'over');

        const yO = getTrackY(d);
        o.position.set(lane * LANE_X, yO, -d);
        o.rotation.x = -Math.atan(getTrackSlope(d));
        o.visible = true;
      }
    } else {
      // 코인 라인 스폰
      const c = acquire(coins);
      if (!c) continue;
      c.userData.active = true;
      c.userData.objectId = object.id;
      c.visible = true;
      c.position.set(lane * LANE_X, getTrackY(d) + 1.1, -d);
    }
  }

  // OX 분기 게이트 프리팹 배치
  for (let i = S.qi; i < Math.min(S.qi + 2, game.questions.length); i++) {
    if (S.gateDist[i] - S.d < 150 && !gates.some(g => g.userData.q === i)) {
      const g = gates.find(x => !x.visible);
      if (!g) break;
      g.userData.q = i;
      const gy = getTrackY(S.gateDist[i]);
      g.position.set(0, gy, -S.gateDist[i]);
      g.rotation.x = -Math.atan(getTrackSlope(S.gateDist[i]));
      g.visible = true;

      if (g.userData.gateParts) {
        ['O', 'X'].forEach(sign => {
          const part = g.userData.gateParts[sign];
          if (part) {
            part.curtain.material.opacity = 0.35;
            part.guideLine.material.opacity = 0.4;
          }
        });
      }
    }
  }
  if (S.finishDist - S.d < 150) {
    finishGroup.visible = true;
    finishGroup.position.set(0, getTrackY(S.finishDist), -S.finishDist);
    finishGroup.rotation.x = -Math.atan(getTrackSlope(S.finishDist));
  }
}

function applyPowerup(type) {
  sfx.item();
  if (type === 'SHIELD') {
    S.shield = true;
    shieldMesh.visible = true;
    spawnParticles(S.x, 1.2, -S.d, 0x38bdf8, 25, 0.8);
    showExpl('🛡️ 세이프 실드 획득! (오답/충돌 1회 면제)', true, 1200);
  } else if (type === 'MAGNET') {
    S.magnetTimer = 8.0;
    spawnParticles(S.x, 1.2, -S.d, 0xf59e0b, 25, 0.8);
    showExpl('🧲 코인 자석 발동! (주변 코인 자동 흡수)', true, 1200);
  } else if (type === 'HINT') {
    S.hintActive = true;
    spawnParticles(S.x, 1.2, -S.d, 0xa855f7, 25, 0.8);
    showExpl('🔮 힌트 지우개 획득! (다음 게이트 오답 소거)', true, 1200);
  } else if (type === 'BOOST') {
    S.boostTimer = 5.0;
    S.monsterTargetDist = 8.8; // 피버 질주로 몬스터를 멀리 따돌림!
    sfx.boost();
    spawnParticles(S.x, 1.2, -S.d, 0xec4899, 35, 1.2);
    showExpl('🪽 피버 윙 부스트 발동! (5초간 무적 질주)', true, 1200);
  }
  updateHud();
}

function judge() {
  const qn = S.qi, q = game.questions[qn];
  const choice = S.x < 0 ? 'O' : 'X';
  const isCorrect = choice === q.correctAnswer;
  S.answers[qn] = { choice, isCorrect };

  S.hintActive = false;

  if (isCorrect) {
    S.combo++;
    S.boost = Math.min(MAX_BOOST, S.boost + 0.08);
    S.score += 100 + Math.min(S.combo, 5) * 20;
    S.monsterTargetDist = Math.min(6.5, S.monsterTargetDist + 1.6); // 정답 시 몬스터 후퇴
    sfx.ok();
    spawnParticles(S.x, 2.5, -S.d, 0x22c55e, 40, 1.2);
    spawnParticles(S.x, 2.0, -S.d, 0xfacc15, 25, 0.9);
    showExpl(`⭕ 정답! 콤보 ${S.combo}`, true, 1000);
  } else {
    if (S.shield) {
      S.shield = false;
      shieldMesh.visible = false;
      S.monsterTargetDist = 2.4;
      sfx.shieldBreak();
      spawnParticles(S.x, 1.5, -S.d, 0x38bdf8, 30, 1.0);
      showExpl(`🛡️ 실드가 오답 피해를 막았습니다!<br><small>정답: ${q.correctAnswer} (${esc(q.explanation || '')})</small>`, true, 1800);
    } else {
      S.combo = 0;
      S.boost = 1;
      S.stun = 0.8;
      S.shake = 0.65;
      S.inv = 2.0;
      S.monsterTargetDist = 1.5; // [Phase C] 오답 시 등 뒤 1.5m까지 성큼 돌진!
      S.monsterRoar = 1.5;
      sfx.monsterRoar();
      if (game.rules.maxLives > 0) S.lives--;
      sfx.bad();
      spawnParticles(S.x, 1.5, -S.d, 0xef4444, 30, 0.8);
      showExpl(`❌ 오답! 정답은 ${q.correctAnswer}<br><small style="opacity:.9">${esc(q.explanation || '')}</small>`, false, 1600);
    }
  }

  S.qi++;
  $('qbox').style.display = 'none';
  updateHud();
  persist();

  reportAction('player:passed_gate', { qIndex: qn, choice });
  if (game.rules.maxLives > 0 && S.lives <= 0) endRun('eliminated');
}

function endRun(reason = 'completed', report = true) {
  if (!S || S.state === 'over') return;
  cancelCountdown();
  const eliminated = reason === 'eliminated';
  S.state = 'over';
  S.endReason = reason;
  stopBGM();
  hideExpl();
  $('qbox').style.display = 'none';

  const correct = S.answers.filter(a => a && a.isCorrect).length;
  if (reason === 'completed') {
    sfx.finish();
    monsterGroup.visible = false;
    monsterBlob.visible = false;
  } else if (eliminated) {
    // 탈락 시 몬스터가 덮치는 템플런 연출
    S.monsterTargetDist = 0.6;
    S.monsterRoar = 2.0;
    sfx.monsterRoar();
  }

  if (report && reason === 'completed') reportAction('player:finished');
  if (ROOM && session) sessionStorage.setItem(skey(), JSON.stringify({ ...session, done: true }));

  const review = game.questions.map((q, i) => {
    const a = S.answers[i];
    return `<div class="rev ${a && a.isCorrect ? 'ok' : 'no'}">${i + 1}. ${esc(q.statement)}<small>내 답: ${a ? a.choice : '—'} / 정답: ${q.correctAnswer}${q.explanation ? ' · ' + esc(q.explanation) : ''}</small></div>`;
  }).join('');

  overlay.style.display = 'flex';
  overlay.innerHTML = `<h1>${eliminated ? '😵 라이프 소진!' : reason === 'stopped' ? '■ 선생님이 수업을 종료했습니다' : '🏁 레이스 완주!'}</h1>
    <p style="font-size:1.4rem;font-weight:bold;margin:10px 0">⭐ <span id="resultScore">${S.score}</span>점 · 정답 ${correct} / ${game.questions.length}</p>
    ${review}
    <div style="margin-top:14px">
      ${ROOM ? '<p class="muted" style="margin-bottom:10px">교사 관제 화면에 현재까지의 기록이 집계되었습니다.</p><a href="' + gamePath('') + '">처음으로 가기</a>'
             : '<button onclick="location.reload()">다시 달리기</button><a href="' + gamePath('teacher.html') + '">교사 페이지</a>'}
    </div>`;
}

function update(dt) {
  if (!S || S.state !== 'run') return;
  S.time += dt;
  S.stun = Math.max(0, S.stun - dt);
  S.slow = Math.max(0, S.slow - dt);
  S.inv = Math.max(0, S.inv - dt);
  S.shake = Math.max(0, S.shake - dt);
  S.sliding = Math.max(0, S.sliding - dt);

  // 파워업 타이머 갱신
  if (S.magnetTimer > 0) S.magnetTimer = Math.max(0, S.magnetTimer - dt);
  if (S.boostTimer > 0) {
    S.boostTimer = Math.max(0, S.boostTimer - dt);
    S.inv = Math.max(S.inv, 0.5);
  }

  const isBoosting = S.boostTimer > 0;
  const mult = isBoosting ? 1.55 : (S.stun > 0 ? 0.35 : S.slow > 0 ? 0.6 : 1);
  const speed = S.base * S.boost * mult;
  S.d += speed * dt;
  S.x += (S.lane * LANE_X - S.x) * Math.min(1, dt * 13);
  S.vy -= 25 * dt;
  S.y = Math.max(0, S.y + S.vy * dt);
  if (S.y === 0 && S.vy < 0) S.vy = 0;

  // [Phase D] 현재 위치의 지형 고저차 및 경사각 계산
  const groundY = getTrackY(S.d);
  const slope = getTrackSlope(S.d);

  // 플레이어 포즈, 경사각 & 애니메이션
  player.position.set(S.x, groundY + S.y, -S.d);
  player.rotation.x = -Math.atan(slope);
  player.scale.y = S.sliding > 0 ? 0.5 : 1;
  player.visible = S.inv > 0 && !isBoosting ? Math.floor(S.time * 16) % 2 === 0 : true;

  if (S.shield) {
    shieldMesh.visible = true;
    shieldMesh.rotation.y += dt * 2;
    shieldMesh.rotation.x += dt * 1.5;
  } else {
    shieldMesh.visible = false;
  }

  if (isBoosting && Math.random() < 0.6) {
    spawnParticles(S.x, groundY + S.y + 0.5, -S.d + 0.5, 0xec4899, 4, 0.3);
  }

  const runSw = Math.sin(S.time * (isBoosting ? 22 : 15)) * 0.55;
  legL.rotation.x = runSw;
  legR.rotation.x = -runSw;
  armL.rotation.x = -runSw;
  armR.rotation.x = runSw;
  blob.position.set(S.x, groundY + 0.03, -S.d);

  // [Phase D] 러닝 풋스텝 발소리 (지면 접촉 시 리듬감 있는 가벼운 탭음)
  if (S.y === 0 && S.sliding <= 0) {
    if ((runSw > 0 && S.lastStepSw <= 0) || (runSw < 0 && S.lastStepSw >= 0)) {
      sfx.step();
    }
  }
  S.lastStepSw = runSw;

  // [Phase C & D] 추적자 몬스터 물리, 지형 높이/경사각 안착 및 3D 애니메이션
  if (S.monsterRoar > 0) S.monsterRoar = Math.max(0, S.monsterRoar - dt);

  // 평상시 완만한 기본 거리(5.2m) 복구 (장애물에 걸리지 않고 잘 달릴 때)
  if (S.monsterTargetDist < 5.2 && S.stun <= 0 && S.slow <= 0) {
    S.monsterTargetDist += dt * 0.4;
  }

  const chaseSpeed = S.monsterTargetDist < S.monsterDist ? 5.2 : 2.2;
  S.monsterDist += (S.monsterTargetDist - S.monsterDist) * Math.min(1, dt * chaseSpeed);

  // 몬스터 위치: 플레이어 뒤쪽 추적 및 지형 고저차 안착
  const mZ = -S.d + S.monsterDist;
  const mDist = S.d - S.monsterDist;
  const mGroundY = getTrackY(mDist);
  const mSlope = getTrackSlope(mDist);

  monsterGroup.position.z = mZ;
  monsterGroup.position.y = mGroundY;
  monsterGroup.position.x += (S.x - monsterGroup.position.x) * Math.min(1, dt * 7.5);
  monsterGroup.rotation.x = -Math.atan(mSlope);
  monsterBlob.position.set(monsterGroup.position.x, mGroundY + 0.03, mZ);

  // 화면 테두리 위험 비네트 (몬스터가 2.8m 이내로 접근하거나 포효 시)
  const dangerVignette = $('dangerVignette');
  if (dangerVignette) {
    if (S.monsterDist < 2.8 || S.monsterRoar > 0) {
      dangerVignette.classList.add('active');
    } else {
      dangerVignette.classList.remove('active');
    }
  }

  // 몬스터 3D 달리기 & 포효 애니메이션
  const mRunRate = isBoosting ? 8 : 11;
  const mRunSw = Math.sin(S.time * mRunRate) * 0.55;
  mLegGroupL.rotation.x = mRunSw;
  mLegGroupR.rotation.x = -mRunSw;

  if (S.monsterRoar > 0) {
    // 덮치기/포효 자세: 플레이어를 향해 앞으로 번쩍 뻗은 양팔
    mArmGroupL.rotation.x = -1.6 + Math.sin(S.time * 16) * 0.2;
    mArmGroupR.rotation.x = -1.6 - Math.sin(S.time * 16) * 0.2;
    mHead.rotation.x = -0.35 + Math.sin(S.time * 18) * 0.15;
    mCore.scale.set(1.4, 1.4, 1.4);
  } else {
    // 묵직한 템플런 골렘 러닝 자세
    mArmGroupL.rotation.x = -mRunSw * 1.15;
    mArmGroupR.rotation.x = mRunSw * 1.15;
    mHead.rotation.x = 0;
    mCore.scale.set(1.0, 1.0, 1.0);
  }

  // [Phase B] 횃불 불꽃 일렁임 애니메이션
  torchFlames.forEach(tf => {
    const flicker = Math.sin(S.time * 10 + tf.phase) * 0.08 + 1.0;
    tf.flameCore.scale.set(flicker, flicker * 1.15, flicker);
    tf.flameGlow.scale.set(flicker * 0.9, flicker * 1.1, flicker * 0.9);
  });

  // [Phase D] 환경 앰비언스 부유 파티클 시뮬레이션
  ambientParticles.forEach(p => {
    p.rotation.x += p.userData.rx;
    p.rotation.y += p.userData.ry;
    p.position.y += p.userData.speedY * dt;
    p.position.x = p.userData.baseX + Math.sin(S.time * 1.5 + p.userData.wobblePhase) * 0.4;
    if (p.position.z > -S.d + 6) {
      p.position.z = -S.d - (15 + Math.random() * 35);
      p.position.y = groundY + Math.random() * 4.0 + 0.5;
    }
  });

  // 파티클 물리 갱신
  updateParticles(dt);

  // [Phase B & D] 완전 무봉제 연속 도로 버텍스 및 환경 오브젝트 실시간 갱신
  updateRoad(S.d - 12);
  spawnAhead();

  // 1) 아이템 획득 및 애니메이션
  itemPool.forEach(item => {
    const u = item.userData;
    if (!u.active) return;
    if (item.position.z > -S.d + 14) {
      u.active = false;
      item.visible = false;
      return;
    }
    item.rotation.y += dt * 2.5;
    item.position.y = 1.0 + Math.sin(S.time * 3 + u.bobPhase) * 0.25;

    if (Math.abs(item.position.z + S.d) < 0.8 && Math.abs(item.position.x - S.x) < 0.95 && S.y < 2.0) {
      u.active = false;
      item.visible = false;
      reportInteraction(u.objectId);
      applyPowerup(u.type);
    }
  });

  // 2) [Phase B] 장애물 충돌 검사 및 불꽃 아치 화염 애니메이션
  obstacles.forEach(o => {
    const u = o.userData;
    if (!u.active) return;

    // 불꽃 아치 화염 파티클 춤추는 애니메이션
    if (u.type === 'over' && u.flamingArch && u.flamingArch.userData.flames) {
      u.flamingArch.userData.flames.forEach(f => {
        const ff = Math.sin(S.time * 12 + f.phase) * 0.12 + 1.0;
        f.fCore.scale.set(ff, ff * 1.2, ff);
      });
    }

    if (o.position.z > -S.d + 14) {
      u.active = false;
      o.visible = false;
      return;
    }

    // 부스트 중에는 장애물 자동 파괴
    if (isBoosting && Math.abs(o.position.z + S.d) < 1.0 && Math.abs(o.position.x - S.x) < 1.2) {
      u.active = false;
      o.visible = false;
      S.score += 25;
      reportInteraction(u.objectId);
      sfx.hit();
      spawnParticles(o.position.x, 1, o.position.z, 0xf97316, 20, 1.2);
      return;
    }

    if (u.hit || S.inv > 0) return;
    if (Math.abs(o.position.z + S.d) < 0.65 && Math.abs(o.position.x - S.x) < 0.95) {
      const isHit = u.type === 'low' ? S.y < 0.75 : S.sliding <= 0;
      if (isHit) {
        u.hit = true;
        reportInteraction(u.objectId);
        if (S.shield) {
          S.shield = false;
          shieldMesh.visible = false;
          S.monsterTargetDist = 2.4;
          sfx.shieldBreak();
          spawnParticles(S.x, groundY + 1, -S.d, 0x38bdf8, 25, 0.8);
          showExpl('🛡️ 실드가 장애물 충돌을 막아냈습니다!', true, 1000);
        } else {
          // [사용자 요청] 장애물에 닿아도 목숨을 하나 까서 느려지지 않게 처리!
          S.slow = 0; // 감속 제거 (속도 유지)
          S.shake = 0.45;
          S.inv = 1.3; // 피격 무적 시간
          if (game.rules.maxLives > 0) {
            S.lives--;
          }
          S.monsterTargetDist = 1.8;
          S.monsterRoar = 1.2;
          sfx.monsterRoar();
          sfx.hit();
          spawnParticles(S.x, groundY + 1, -S.d, 0xef4444, 25, 0.9);
          showExpl(`💥 장애물 충돌! 목숨 -1 (질주 속도 유지)`, false, 1100);

          if (game.rules.maxLives > 0 && S.lives <= 0) {
            updateHud();
            endRun('eliminated');
            return;
          }
        }
        updateHud();
      }
    }
  });

  if (S.state !== 'run') return;
  // 3) 코인 습득 및 자석 효과
  const isMagnet = S.magnetTimer > 0;
  coins.forEach(c => {
    const u = c.userData;
    if (!u.active) return;
    c.rotation.z += dt * 5.5;

    if (isMagnet) {
      const dz = Math.abs(c.position.z + S.d);
      if (dz < 16) {
        c.position.x += (S.x - c.position.x) * dt * 10;
        c.position.y += ((S.y + 1) - c.position.y) * dt * 10;
        c.position.z += (-S.d - c.position.z) * dt * 10;
      }
    }

    if (c.position.z > -S.d + 14) {
      u.active = false;
      c.visible = false;
      return;
    }
    if (Math.abs(c.position.z + S.d) < 0.75 && Math.abs(c.position.x - S.x) < 0.95 && S.y < 1.9) {
      u.active = false;
      c.visible = false;
      S.score += 10;
      S.coinCount = (S.coinCount || 0) + 1;
      reportInteraction(u.objectId);
      S.monsterTargetDist = Math.min(6.5, S.monsterTargetDist + 0.05); // 코인 수집 시 몬스터를 조금씩 밀어냄

      // [사용자 요청] 동전 15개마다 추가 목숨 +1 지급!
      if (S.coinCount % 15 === 0) {
        if (game.rules.maxLives > 0) {
          S.lives++;
        }
        sfx.lifeUp();
        spawnParticles(S.x, groundY + 1.6, -S.d, 0xec4899, 30, 1.0);
        showExpl(`💖 동전 15개 수집! 추가 목숨 +1 획득! (현재 ❤ ${S.lives})`, true, 1400);
      } else {
        sfx.coin();
        spawnParticles(c.position.x, 1.2, c.position.z, 0xfacc15, 6, 0.4);
      }
      updateHud();
    }
  });

  // 4) [Phase B] 게이트 입체 엠블럼 회전 & 힌트 연출
  gates.forEach(g => {
    if (g.visible && g.position.z > -S.d + 14) {
      g.visible = false;
      g.userData.q = -1;
    }
    // 게이트 바닥 유도선 네온 펄스
    if (g.visible && g.userData.gateParts) {
      const pulse = Math.sin(S.time * 6) * 0.1 + 0.4;
      ['O', 'X'].forEach(sign => {
        const part = g.userData.gateParts[sign];
        if (part && !S.hintActive) {
          part.guideLine.material.opacity = pulse;
        }
      });
    }
  });

  if (S.qi < game.questions.length) {
    const rem = S.gateDist[S.qi] - S.d;
    const q = game.questions[S.qi];

    if (S.hintActive && rem < 60) {
      const activeGate = gates.find(g => g.userData.q === S.qi);
      if (activeGate && activeGate.userData.gateParts) {
        const wrongSign = q.correctAnswer === 'O' ? 'X' : 'O';
        const wrongPart = activeGate.userData.gateParts[wrongSign];
        if (wrongPart) {
          wrongPart.curtain.material.opacity = 0.08;
          wrongPart.guideLine.material.opacity = 0.08;
        }
      }
    }

    if (rem <= 0) {
      judge();
    } else if (rem <= game.rules.timeLimit * speed + 0.001) {
      const boxEl = $('qbox');
      boxEl.style.display = 'block';
      const secRem = Math.max(0, rem / Math.max(speed, 1)).toFixed(1);
      const hintText = S.hintActive ? '<span style="color:#c084fc">🔮 힌트 발동 중: 정답 레인이 유도됩니다!</span> · ' : '';
      boxEl.innerHTML = `Q${S.qi + 1}. ${esc(q.statement)}<span class="cd">⏱ ${secRem}초 남음 · ${hintText}왼쪽 ⭕ / 오른쪽 ❌</span>`;
    }
  } else if (S.d >= S.finishDist) {
    endRun('completed');
  }

  // 상단 미니 트랙 프로그레스 바 갱신
  const trackBarFill = $('trackBarFill');
  if (trackBarFill && S.finishDist > 0) {
    const ratio = Math.min(100, Math.max(0, (S.d / S.finishDist) * 100));
    trackBarFill.style.width = ratio + '%';
  }

  const targetFov = isBoosting ? 76 : (62 + (S.boost - 1) * 22);
  camera.fov += (targetFov - camera.fov) * 0.08;
  camera.updateProjectionMatrix();

  // [Phase D] 카메라 Y축 부드러운 댐핑 추종 (언덕 오르내림 시 캐릭터 상하 이동감 극대화)
  camSmoothY += (groundY - camSmoothY) * Math.min(1, dt * 4.2);
  const sh = S.shake > 0 ? (Math.random() - 0.5) * 0.45 * S.shake : 0;
  camera.position.set(S.x * 0.6 + sh, camSmoothY + 4.3 + sh, -S.d + (isBoosting ? 8.2 : 7.2));
  camera.lookAt(S.x * 0.45, camSmoothY + 1.3, -S.d - 8);

  if (S.explTimer > 0 && (S.explTimer -= dt) <= 0) hideExpl();
  updateItemHud();
}

/* =============== HUD & UI =============== */
function esc(s) {
  return String(s || '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
}

function updateItemHud() {
  const itemContainer = $('itemHUD');
  if (!itemContainer || !S) return;
  const badges = [];
  if (S.shield) {
    badges.push('<div class="item-badge shield">🛡️ 실드 활성 (1회 보호)</div>');
  }
  if (S.magnetTimer > 0) {
    badges.push(`<div class="item-badge magnet">🧲 자석 ${S.magnetTimer.toFixed(1)}s</div>`);
  }
  if (S.hintActive) {
    badges.push('<div class="item-badge hint">🔮 힌트 레이더 대기</div>');
  }
  if (S.boostTimer > 0) {
    badges.push(`<div class="item-badge boost">🪽 피버 부스트 ${S.boostTimer.toFixed(1)}s</div>`);
  }
  itemContainer.innerHTML = badges.join('');
}

function updateHud() {
  $('hScore').textContent = '⭐ ' + S.score;
  $('hProg').textContent = `문항 ${Math.min(S.qi + 1, game.questions.length)} / ${game.questions.length}`;
  $('hLives').textContent = game.rules.maxLives === 0 ? '❤ ∞' : '❤'.repeat(Math.max(0, S.lives));
  $('combo').textContent = S.combo >= 2 ? `🔥 콤보 x${S.combo}` : '';
  $('fbar').style.width = Math.min(100, (S.combo % 5) * 20 + (S.combo >= 5 ? 20 : 0)) + '%';
  updateItemHud();
}

function showExpl(html, good, ms) {
  const e = $('expl');
  e.innerHTML = html;
  e.className = 'hud' + (good ? ' good' : '');
  e.style.display = 'block';
  S.explTimer = ms / 1000;
}

function hideExpl() {
  $('expl').style.display = 'none';
}

/* =============== 세션 복구 / 소켓 통신 =============== */
const skey = () => 'er_sess_' + (ROOM || 'demo');
function reportHostEvent(eventType, payload = {}) {
  const send = sdk => {
    if (!sdk) return;
    try { sdk.emitEvent(eventType, payload); } catch (_) { /* Host reporting is best-effort. */ }
  };
  if (window.ThinkgrowGameHost) send(window.ThinkgrowGameHost);
  else if (window.ThinkgrowGameHostPromise) window.ThinkgrowGameHostPromise.then(send);
}
function persist() {
  if (!ROOM || !session) return;
  sessionStorage.setItem(skey(), JSON.stringify({
    ...session,
  }));
}

function reportAction(event, body = {}) {
  if (!socket?.connected || !session || !S) return;
  socket.emit(event, { roomCode: ROOM, ...body, timeMs: Math.round(S.time * 1000), distance: S.d }, res => {
    if (res?.error) {
      if (S.endReason === 'stopped') return;
      cancelCountdown();
      if (S.state !== 'over') S.state = 'wait';
      stopBGM();
      showWaiting('⚠ ' + esc(res.error) + '<br><button onclick="location.reload()">기록을 복구하고 다시 연결</button>');
    } else if (event === 'player:passed_gate' && res?.progress) {
      const answer = res.progress.answers?.[body.qIndex];
      if (answer) reportHostEvent('question_answered', {
        question_index: body.qIndex, choice: answer.choice,
        is_correct: answer.isCorrect, time_ms: answer.timeMs
      });
      reportHostEvent('score_updated', { score: res.progress.score, lives: res.progress.lives });
      reportHostEvent('stage_changed', { stage_index: res.progress.qIndex });
    } else if (event === 'player:finished' && res?.progress) {
      S.score = res.progress.score;
      S.lives = res.progress.lives;
      if ($('resultScore')) $('resultScore').textContent = S.score;
      updateHud();
      reportHostEvent('completed', {
        score: res.progress.score,
        correct_count: res.progress.answers.filter(answer => answer && answer.isCorrect).length,
        question_count: game.questions.length
      });
    }
  });
}

function reportInteraction(objectId) {
  S.consumed.add(objectId);
  reportAction('player:interaction', { objectId });
}

function cancelCountdown() {
  countdownVersion++;
  clearInterval(countdownInterval);
  clearTimeout(countdownTimeout);
  countdownInterval = countdownTimeout = null;
  $('countdown').style.display = 'none';
}

function countdownThen(cb, resume) {
  cancelCountdown();
  const version = countdownVersion;
  overlay.style.display = 'none';
  const el = $('countdown');
  el.style.display = 'block';
  game.rules && applyTheme(game.rules.theme);
  initRun(resume);
  S.state = 'wait';

  let n = 3;
  el.textContent = n;
  playTone(440, 0.15, 'triangle', 0.2);

  countdownInterval = setInterval(() => {
    if (version !== countdownVersion || S.state !== 'wait') return;
    n--;
    if (n > 0) {
      el.textContent = n;
      playTone(440, 0.15, 'triangle', 0.2);
    } else {
      clearInterval(countdownInterval);
      countdownInterval = null;
      el.textContent = 'RUN!';
      playTone(880, 0.25, 'triangle', 0.25);
      countdownTimeout = setTimeout(() => {
        if (version !== countdownVersion || S.state !== 'wait') return;
        countdownTimeout = null;
        el.style.display = 'none';
        S.state = 'run';
        startBGM();
        cb && cb();
      }, 400);
    }
  }, 750);
}

function showWaiting(msg) {
  overlay.style.display = 'flex';
  overlay.innerHTML = `<h1>🏃 ${esc(NICK)}</h1><p style="font-size:1.3rem">${msg}</p>`;
}

function startGame(resume) {
  countdownThen(null, resume);
}

async function boot() {
  if (DEMO_MAP) {
    const r = await fetch('/api/maps/' + DEMO_MAP, { credentials: 'same-origin' });
    if (!r.ok) return showWaiting('맵을 불러올 수 없습니다.');
    const m = await r.json();
    game = { title: m.title, rules: m.rules, questions: m.questions };
    overlay.innerHTML = `<h1>${esc(m.title)}</h1><p style="font-size:1.1rem;margin:12px 0">🎮 연습 모드 · 방향키 / 스와이프로 O/X 게이트를 통과하세요!</p><button id="st">▶ 게임 시작</button>`;
    $('st').onclick = () => startGame();
    return;
  }
  if (!ROOM) return showWaiting('방 코드가 없습니다.');
  showWaiting('서버에 접속하는 중…');
  socket = io({ path: gamePath('socket.io') });

  try { session = JSON.parse(sessionStorage.getItem(skey()) || 'null'); }
  catch { sessionStorage.removeItem(skey()); }
  // Earlier clients did not issue reconnect credentials; do not send an unverifiable ID.
  if (!session?.reconnectToken) session = null;
  let started = false;

  const join = () => socket.emit('room:join', { roomCode: ROOM, nickname: NICK, studentId: session?.studentId, reconnectToken: session?.reconnectToken }, res => {
    if (res.error) {
      sessionStorage.removeItem(skey());
      return showWaiting('⚠ ' + esc(res.error) + '<br><a href="' + gamePath('') + '">처음으로 돌아가기</a>');
    }
    session = { studentId: res.studentId, reconnectToken: res.reconnectToken };
    persist();
    game = res.game;
    if (res.progress.endReason || res.status === 'FINISHED') {
      started = true;
      initRun(res.progress);
      endRun(res.progress.endReason || 'stopped', false);
    } else if (res.status === 'RUNNING') {
      started = true;
      reportHostEvent('started', { resumed: true });
      startGame(res.progress);
    } else {
      started = false;
      showWaiting(`<b>${esc(res.nickname)}</b>님, 대기실 입장 완료!<br>선생님이 시작할 때까지 잠시만 기다려 주세요…`);
    }
  });

  socket.on('connect', join);
  socket.on('disconnect', () => {
    cancelCountdown();
    if (S && S.state !== 'over') S.state = 'wait';
    stopBGM();
    started = false;
    showWaiting('연결이 끊겼습니다. 서버에 다시 연결하고 기록을 복구하는 중…');
  });
  socket.on('game:started', g => {
    if (started) return;
    started = true;
    game = g;
    reportHostEvent('started', { resumed: false });
    startGame(null);
  });
  socket.on('game:ended', (res = {}) => {
    cancelCountdown();
    if (res.progress) {
      initRun(res.progress);
      endRun(res.progress.endReason || 'stopped', false);
    } else if (S) endRun('stopped', false);
    else showWaiting('선생님이 수업을 종료했습니다.<br><a href="' + gamePath('') + '">처음으로 돌아가기</a>');
  });
  socket.on('room:closed', () => {
    cancelCountdown();
    if (S && S.state !== 'over') endRun('stopped', false);
    else showWaiting('수업 방이 종료되었습니다.<br><a href="' + gamePath('') + '">처음으로 돌아가기</a>');
    stopBGM();
  });
}

/* =============== 메인 렌더링 루프 =============== */
const clock = new THREE.Clock();
function loop() {
  requestAnimationFrame(loop);
  update(Math.min(clock.getDelta(), 0.05));
  if (!S || S.state === 'wait') {
    camera.position.set(0, 4.3, 7.2);
    camera.lookAt(0, 1.3, -8);
  }
  renderer.render(scene, camera);
}

applyTheme('DESERT');
camera.position.set(0, 4.3, 7.2);
camera.lookAt(0, 1.3, -8);
updateRoad(0);
boot();
loop();

// Read-only state accessor used by the synthetic browser verification harness.
export function __thinkgrowDiagnostics(){return S?{state:S.state,x:S.x,lane:S.lane,d:S.d,score:S.score,lives:S.lives,answers:S.answers.length,time:S.time}:null;}