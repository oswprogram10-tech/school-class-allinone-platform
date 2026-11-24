/* 로그인 창이 그 자리에서 "로그인 중" 화면으로 바뀐다 + 잎사귀 비행 (교사 로그인 전환 2단계)
 * 계획: docs/design/login-leaf-transition-plan.md 2-1 ~ 2-4, 5-2, docs/design/teacher-login-leaf-motion-plan-2026-11-23.md
 *
 * 별도 창을 띄우지 않는다. 로그인 카드(host) 안의 내용을 잠시 감추고 같은 카드 안에 대기 화면을 그린다.
 *
 * 쓰는 법
 *   const run = LoginLeaf.start({ host: 로그인카드, onRetry, onForgot, onResubmit });
 *   await run.success();   // 잎이 빠져나가고 로그인 카드가 화면 가득 커진다 → 다음 장면을 깔고
 *   run.success({ onExitNear }): 잎이 거의 다 나간 때(나가기 시작 0.65초 뒤) 한 번 부른다.
 *                          3D 장면을 미리 띄워 잎 없는 시간을 줄인다.
 *   run.close();           // 카드를 원래대로 되돌린다
 *   또는 await run.fail(error);  // 카드 안에서 잎이 시들어 떨어지고 안내 + 버튼 두 개.
 *                                // "다시 입력하기"를 누르면 카드가 로그인 입력 화면으로 돌아온다.
 *   옵션: exitScale(성공으로 나가며 잎이 이 배율까지 커진다. 기본 1)
 *         hour(배경의 낮·밤을 정하는 시각. 기본은 기기 시각, 6시 이상 18시 미만이 낮)
 *   배경(선 그림)은 login-leaf-scene.js 의 LoginLeafScene 이 있을 때만 깐다. 없어도 로그인은 된다.
 *
 * 응답이 아무리 빨라도 대기 화면은 MIN_WAIT_MS 동안 보여 준다.
 */
(function () {
  'use strict';

  const MIN_WAIT_MS = 900;
  const SLOW_MS = 8000;
  const SWAP_MS = 170;
  const BIG_MS = 360;         // 로그인 버튼을 누르면 카드가 화면 가까이 커지는 시간
  const FILL_MS = 300;        // 성공하면 남은 여백만 채우는 시간
  const SHRINK_MS = 220;      // 실패 뒤 '다시 입력하기'를 누르면 원래 크기로 줄어드는 시간
  const CARD_EASE = 'cubic-bezier(.7, 0, .3, 1)';
  const RECT_KEYS = ['top', 'left', 'width', 'height'];

  const LEAF_SVG = '<svg viewBox="0 0 40 64" aria-hidden="true" focusable="false">'
    + '<defs><linearGradient x1="0" y1="0" x2="1" y2="1">'
    + '<stop offset="0" class="leaf-login-stop-a"/><stop offset="1" class="leaf-login-stop-b"/></linearGradient></defs>'
    + '<path d="M20 62 L20 56" class="leaf-login-stem"/>'
    + '<path d="M20 57 C30 50 33 24 20 2 C7 24 10 50 20 57 Z" class="leaf-login-blade"/>'
    + '<path d="M20 55 L20 9 M20 40 L27 31 M20 40 L13 31 M20 28 L26 20 M20 28 L14 20" class="leaf-login-vein"/>'
    + '</svg>';

  // 초록 → 노랑 → 갈색. 처음 초록은 3D 들판의 내 잎 색(meadow-scene.js leafTextures hero: #79c23f → #4e962a)에
  // 가깝게 맞춰, 성공 뒤 잎이 바뀐 듯 보이지 않게 한다.
  const COLORS = [
    [[128, 200, 72], [74, 146, 40]],
    [[234, 200, 78], [196, 152, 44]],
    [[160, 108, 60], [104, 70, 38]],
  ];

  const lerp = (a, b, t) => a + (b - a) * t;
  const clamp01 = (t) => Math.max(0, Math.min(1, t));
  const easeOut = (t) => 1 - Math.pow(1 - t, 3);
  const smooth = (t, a, b) => { const k = clamp01((t - a) / (b - a)); return k * k * (3 - 2 * k); };
  const rgb = (c) => `rgb(${c.map(Math.round).join(',')})`;
  const mix = (a, b, t) => a.map((v, i) => lerp(v, b[i], t));
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));

  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }

  function bezier(p0, p1, p2, p3, t) {
    const u = 1 - t;
    return u * u * u * p0 + 3 * u * u * t * p1 + 3 * u * t * t * p2 + t * t * t * p3;
  }

  function isNetworkError(error) {
    if (!error) return false;
    if (error.network) return true;
    return error.status == null && (error.name === 'TypeError' || /fetch|network|Failed to/i.test(String(error.message || '')));
  }

  // ---- 잎 비행: 속도를 가진 잎 하나가 길잡이 점을 감쇠 스프링으로 따라간다 (DOM 없이 계산한다) ----
  // 들어오기·맴돌기·나가기·떨어지기는 길잡이만 바꾸므로 단계가 바뀌어도 위치와 속도가 끊기지 않는다.
  // 식의 출처: design-drafts/teacher-login-leaf-motion-2026-11-23.html 의 '바꾼 뒤'(wander, guideEnter, stepNext)
  const SPRING_OM = 11;       // 스프링 강성. 감쇠는 1.8 * om
  const FALL_STIFF = 14;
  const ENTER_S = 0.95;       // 들어오는 데 걸리는 시간(초)
  const DIP_S = 0.16;         // 나가기 전 예비 동작(초)
  const EXIT_RUN_S = 0.72;    // 예비 동작 뒤 나가는 시간(초)
  const EXIT_DONE_S = 0.9;    // 이 시각 이후 잎이 화면 밖이면 나가기가 끝난 것
  const EXIT_LIMIT_S = 1.6;   // 어떤 경우에도 나가기는 이 시각에 끝난다
  // 나가기 시작 뒤 이 시각에 onExitNear 를 부른다: 3D 장면이 먼저 떠오르기 시작해 잎이 나간 직후 3D 잎이 들어온다(LEAF-5)
  const EXIT_NEAR_S = 0.65;
  const FALL_DONE_S = 1.97;   // 멈칫 0.32 + 떨어짐 1.35 + 앉아 쉬기 0.3

  /** 감쇠 스프링 한 걸음(8ms 이하로 나눠 적분). p, v를 그 자리에서 바꾼다. */
  function springStep(p, v, g, dt, om) {
    const n = Math.max(1, Math.ceil(dt / 0.008));
    const hd = dt / n;
    for (let i = 0; i < n; i++) {
      v.x += (om * om * (g.x - p.x) - 1.8 * om * v.x) * hd;
      v.y += (om * om * (g.y - p.y) - 1.8 * om * v.y) * hd;
      p.x += v.x * hd;
      p.y += v.y * hd;
    }
  }

  /** 오른쪽으로 나는 중이므로 화면에서는 무대 가운데 위쪽(하늘)에서 조금씩만 오간다. */
  function wander(s, T) {
    return {
      x: s.cx - s.w * 0.03 + s.w * 0.1 * (0.62 * Math.sin(0.9 * T + 0.4) + 0.38 * Math.sin(1.7 * T + 2.1)),
      y: s.cy - s.h * 0.22 + s.h * 0.07 * (0.6 * Math.sin(1.3 * T + 1) + 0.4 * Math.sin(2.3 * T + 0.2)),
    };
  }

  /** 들어오기 길잡이: 맴돌기 자리에서 오프셋 O만큼 떨어진 곳이 e에 따라 줄어든다. */
  function guideEnter(pt, s, T, O, H) {
    const k = clamp01(pt / ENTER_S);
    const e = easeOut(k);
    const w = wander(s, T);
    return { x: w.x + O.x * (1 - e), y: w.y + O.y * (1 - e) - 0.16 * H * Math.sin(Math.PI * k) * (1 - k), k };
  }

  /** 나가기 길잡이: 내려앉았다가(예비 동작) 움직이던 방향에서 이어 오른쪽 위로. pt는 나가기 시작 뒤 초. */
  function guideExit(pt, f, W, H) {
    const sc = W / 1280;
    const dip = { x: f.g.x - 0.012 * W, y: f.g.y + 0.03 * H };
    if (pt < DIP_S) {
      const u = Math.sin(pt / DIP_S * Math.PI / 2);
      return { g: { x: lerp(f.g.x, dip.x, u), y: lerp(f.g.y, dip.y, u) }, amp: 1 - pt / DIP_S, align: 0, e: 0, running: false };
    }
    const k = clamp01((pt - DIP_S) / EXIT_RUN_S);
    const e = Math.pow(k, 2.1);
    const sp = Math.hypot(f.v.x, f.v.y);
    const dir = sp > 30 * sc ? { x: f.v.x / sp, y: f.v.y / sp } : { x: 0.9, y: -0.3 };
    return {
      g: { x: bezier(dip.x, dip.x + dir.x * 0.08 * W, 0.8 * W, 1.12 * W, e), y: bezier(dip.y, dip.y + dir.y * 0.08 * W, 0.14 * H, -0.16 * H, e) },
      amp: 0, align: 1, e, running: true,
    };
  }

  /** 떨어지기 길잡이: 멈칫 → 시듦 → 좌우로 미끄러지며 떨어짐(끝에서 느려지고 살짝 떠오른다). pt는 떨어지기 시작 뒤 초. */
  function guideFall(pt, f, s, W) {
    const sc = W / 1280;
    const floorY = s.bottom - 16 * sc;
    const wither = clamp01((pt - 0.18) / 0.5);
    const k = clamp01((pt - 0.32) / 1.35);
    const ph = k * Math.PI * 2 * 1.75;
    const on = Math.min(1, k * 6);
    const A = 0.085 * W * (1 - 0.7 * k);
    return {
      g: {
        x: f.g.x + (s.cx + 0.03 * W - f.g.x) * k + A * Math.sin(ph) * on + (pt < 0.18 ? Math.sin(pt / 0.18 * Math.PI * 4) * 3 * sc : 0),
        y: lerp(f.g.y, floorY, Math.pow(k, 1.5)) - A * 0.3 * Math.pow(Math.sin(ph), 2) * (1 - k),
      },
      wither, k, floorY,
      want: k >= 1 ? 74 : 90 - 40 * (1 - 0.6 * k) * Math.sin(ph) * on,
      width: (1 - wither * 0.22) * (1 - 0.4 * Math.pow(Math.cos(ph), 2) * (1 - k) * on),
    };
  }

  /** 배경이 흐르는 빠르기(잎 단계에 맞춘다): 들어오는 동안 0→1, 나는 동안 1, 성공하면 1.6까지, 실패하면 0.45초에 0으로. */
  function flowFor(phase, k, pt) {
    if (phase === 'enter') return smooth(k, 0.15, 0.9);
    if (phase === 'exit') return 1 + 0.6 * clamp01(pt / 0.6);
    if (phase === 'fall') return Math.max(0, 1 - pt / 0.45);
    return 1;
  }

  /** 잎 하나의 비행 상태를 만든다. W, H는 화면 크기, s는 잎의 무대({cx, cy, w, h, left, bottom}). */
  function createFlight(W, H, s, o = {}) {
    const st = {
      W, H, phase: 'enter', pt: 0, T: 0, phi: 0, rollA: 0, amp: 0, stiff: SPRING_OM, ang: 0, angV: 0,
      scale: 1, exitScale: o.exitScale == null ? 1 : o.exitScale, wither: 0, lastW: 1, lastG: null, from: null,
      scroll: 0, exitDone: false, fallDone: false, floorY: 0,
      p: null, v: null, O: null, out: null,
    };
    const w0 = wander(s, 0);
    const P0 = { x: -0.05 * W, y: Math.min(H * 0.9, s.cy + 0.3 * H) };
    st.O = { x: P0.x - w0.x, y: P0.y - w0.y };
    st.p = { ...P0 };
    const g1 = guideEnter(0.016, s, 0, st.O, H);
    st.v = { x: (g1.x - P0.x) / 0.016, y: (g1.y - P0.y) / 0.016 };
    st.ang = Math.atan2(st.v.y, st.v.x) * 180 / Math.PI + 90;
    st.out = { x: st.p.x, y: st.p.y, r: st.ang, w: 1, scale: 1 };
    return st;
  }

  function beginExit(st) {
    st.from = { p: { ...st.p }, v: { ...st.v }, g: { ...(st.lastG || st.p) } };
    st.pt = 0;
    st.phase = 'exit';
    st.rollA = Math.acos(clamp01(st.lastW || 1));
  }

  function beginFall(st) {
    st.from = { p: { ...st.p }, v: { ...st.v }, g: { ...(st.lastG || st.p) } };
    st.pt = 0;
    st.phase = 'fall';
    st.stiff = FALL_STIFF;
  }

  /** dt초(0.05 이하)만큼 나아간다. 결과는 st.out = {x, y, r(도), w(폭 비율), scale} */
  function stepFlight(st, dt, s) {
    const { W, H } = st;
    st.pt += dt;
    st.T += dt;
    const pt = st.pt;
    let g;
    let align = 0;
    let amp = 1;
    let want = null;
    let width = null;
    if (st.phase === 'enter') {
      g = guideEnter(pt, s, st.T, st.O, H);
      amp = smooth(g.k, 0.45, 1);
      align = 1 - smooth(g.k, 0.5, 1);
      st.scroll = flowFor('enter', g.k, pt);
      if (g.k >= 1) { st.phase = 'hover'; st.pt = 0; }
    } else if (st.phase === 'hover') {
      g = wander(s, st.T);
      st.scroll = 1;
    } else if (st.phase === 'exit') {
      const x = guideExit(pt, st.from, W, H);
      g = x.g; amp = x.amp; align = x.align;
      if (x.running) {
        st.rollA += Math.hypot(st.v.x, st.v.y) / W * 7 * dt;
        width = Math.max(0.2, Math.abs(Math.cos(st.rollA)));
        st.scale = lerp(1, st.exitScale, x.e);
      }
      st.scroll = flowFor('exit', 0, pt);
      const off = st.p.x > W + 24 || st.p.y < -40;
      if ((pt >= EXIT_DONE_S && off) || pt >= EXIT_LIMIT_S) st.exitDone = true;
    } else if (st.phase === 'fall') {
      const x = guideFall(pt, st.from, s, W);
      g = x.g; amp = 0; want = x.want; width = x.width;
      st.wither = x.wither;
      st.floorY = x.floorY;
      st.scroll = flowFor('fall', 0, pt);
      if (x.k >= 1 && pt > FALL_DONE_S) st.fallDone = true;
    }
    // 앞으로 나는 잎의 출렁임: 내려갈 때 앞으로 나아가고 올라갈 때 느려진다
    st.phi += 2.6 * (1 + 0.25 * Math.sin(0.7 * st.T + 1.1)) * dt;
    st.amp = amp;
    const U = Math.min(s.h * 0.08, 0.06 * H) * amp;
    const A = Math.min(s.w * 0.035, 0.05 * W) * amp;
    g.x += A * Math.cos(st.phi);
    g.y += U * Math.sin(st.phi);
    st.lastG = g;
    springStep(st.p, st.v, g, dt, st.stiff);
    // 자세는 움직임에서: 느릴 때는 흔들림과 같은 박자로 기울고, 빠를 때는 진행 방향으로 눕는다(잎끝은 늘 오른쪽)
    const speed = Math.hypot(st.v.x, st.v.y);
    const velAng = Math.atan2(st.v.y, st.v.x) * 180 / Math.PI + 90;
    const slow = want != null ? want : 90 + Math.atan2(st.v.y, 0.3 * W) * 180 / Math.PI * 0.9 * amp + 3 * Math.sin(2.3 * st.T);
    const diff = (((velAng - slow + 90) % 180) + 180) % 180 - 90;
    const desired = slow + diff * align * smooth(speed, 0.12 * W, 0.5 * W);
    const n = Math.max(1, Math.ceil(dt / 0.008));
    const hd = dt / n;
    for (let i = 0; i < n; i++) {
      st.angV += (100 * (desired - st.ang) - 14 * st.angV) * hd;
      st.ang += st.angV * hd;
    }
    if (width == null) width = 1 - 0.3 * (0.5 + 0.5 * Math.sin(st.phi * 2 + 0.6)) * amp;
    st.lastW = width;
    st.out = { x: st.p.x, y: st.p.y, r: st.ang, w: width, scale: st.scale };
    return st.out;
  }

  /** 큰 카드의 자리: 화면에서 여백만 남긴 사각형이자 잎의 무대. PC 20px, 너비 700px 이하 12px. */
  function bigRect(W, H) {
    const m = W <= 700 ? 12 : 20;
    const w = Math.max(0, W - 2 * m);
    const h = Math.max(0, H - 2 * m);
    return { m, left: m, top: m, w, h, cx: m + w / 2, cy: m + h / 2, bottom: m + h };
  }

  const cardTransition = (ms, withRadius) => RECT_KEYS.map((k) => `${k} ${ms}ms ${CARD_EASE}`).join(', ') + (withRadius ? `, border-radius ${ms}ms ease` : '');

  const HOST_STYLE_KEYS = ['position', 'top', 'left', 'width', 'height', 'minHeight', 'margin', 'zIndex', 'transition', 'borderRadius', 'maxWidth'];

  function start(opts = {}) {
    const host = opts.host;
    if (!host) throw new Error('LoginLeaf.start: host(로그인 카드)가 필요합니다.');
    const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
    const plain = document.body.classList.contains('theme-high-contrast');
    const still = reduce || plain;
    const big = !still; // 카드 확대는 움직임 줄이기·고대비에서는 하지 않는다 (지금 모습 그대로)
    const startedAt = performance.now();
    const savedStyle = {};
    for (const k of HOST_STYLE_KEYS) savedStyle[k] = host.style[k];

    // ---- 카드 안에 넣을 대기 화면 ----
    const view = el('div', 'leaf-login-view');
    view.tabIndex = -1;
    const stage = el('div', 'leaf-login-stage');
    stage.setAttribute('aria-hidden', 'true');
    const status = el('p', 'leaf-login-label');
    status.setAttribute('role', 'status');
    status.append('로그인 중');
    const dots = el('span', 'leaf-login-dots');
    dots.setAttribute('aria-hidden', 'true');
    dots.append(el('i', null, '.'), el('i', null, '.'), el('i', null, '.'));
    status.append(dots, el('span', 'leaf-login-sr', '...'));
    const slow = el('p', 'leaf-login-slow', '연결이 느려요. 조금만 기다려 주세요.');
    slow.hidden = true;
    const result = el('div', 'leaf-login-result');
    result.hidden = true;
    const title = el('p', 'leaf-login-title');
    title.setAttribute('role', 'alert');
    const reason = el('p', 'leaf-login-reason');
    const actions = el('div', 'leaf-login-actions');
    result.append(title, reason, actions);
    view.append(stage, status, slow, result);

    const leaf = el('div', 'leaf-login-leaf');
    leaf.innerHTML = LEAF_SVG;
    const gid = 'leaf-login-grad-' + Math.random().toString(36).slice(2, 8);
    leaf.querySelector('linearGradient').id = gid;
    leaf.querySelector('.leaf-login-blade').setAttribute('fill', `url(#${gid})`);
    const stopA = leaf.querySelector('.leaf-login-stop-a');
    const stopB = leaf.querySelector('.leaf-login-stop-b');

    // ---- 선 그림 배경: 큰 카드가 있을 때만(움직임 줄이기·고대비는 없다), LoginLeafScene 이 있을 때만 ----
    let scene = null;
    if (big && typeof LoginLeafScene !== 'undefined') {
      try { scene = LoginLeafScene.build(LoginLeafScene.dayOrNight(opts.hour)); } catch (_) { scene = null; }
    }
    if (scene) { stage.append(scene); view.dataset.time = scene.dataset.time; }
    let sceneAnims = [];
    let sceneFlow = -1;
    let sceneStill = false; // 배경 흐름을 멈췄는가 (실패 뒤, 성공해 카드가 덮인 뒤)
    let exitNear = null; // success({ onExitNear }) 로 받은 콜백(한 번만 부른다)

    // ---- 상태 ----
    let flight = null; // 비행 중인 잎(still이면 없다)
    let phase = 'swap'; // swap → enter → hover → exit | fall → done  (still은 swap → hover)
    let raf = 0;
    let lastNow = 0;
    let finishPhase = null;
    let closed = false;
    let failed = false;
    let leaving = false;
    let cardState = 'form'; // form → big → full | shrinking
    let scrim = null; // 큰 카드 뒤를 어둡게 덮는 가림막 (뒤 페이지 글자가 여백으로 비치지 않게)
    let holder = null; // 카드가 빠진 자리를 지키는 요소
    const slowTimer = setTimeout(() => { if (phase === 'enter' || phase === 'hover') slow.hidden = false; }, SLOW_MS);

    function setColor(t) {
      const c = t < 0.5 ? [mix(COLORS[0][0], COLORS[1][0], t * 2), mix(COLORS[0][1], COLORS[1][1], t * 2)]
        : [mix(COLORS[1][0], COLORS[2][0], (t - 0.5) * 2), mix(COLORS[1][1], COLORS[2][1], (t - 0.5) * 2)];
      stopA.setAttribute('stop-color', rgb(c[0]));
      stopB.setAttribute('stop-color', rgb(c[1]));
    }
    setColor(0);

    // 배경이 흐르는 빠르기: 층마다 한 바퀴 도는 CSS 애니메이션의 재생 빠르기로 옮긴다 (0이면 멈춘다)
    function setFlow(f) {
      if (!scene) return;
      const rate = document.hidden || sceneStill ? 0 : Math.max(0, f);
      if (Math.abs(rate - sceneFlow) < 0.002) return;
      if (!sceneAnims.length) sceneAnims = [...scene.querySelectorAll('.lls-lyr')].flatMap((l) => (l.getAnimations ? l.getAnimations() : []));
      if (!sceneAnims.length) return; // 아직 애니메이션이 붙지 않았다 (다음 걸음에 다시)
      sceneFlow = rate;
      for (const a of sceneAnims) a.playbackRate = rate;
      scene.classList.toggle('is-paused', rate === 0 && (document.hidden || sceneStill));
    }
    const onVisibility = () => { sceneFlow = -1; setFlow(flight ? flight.scroll : 0); };
    if (scene) document.addEventListener('visibilitychange', onVisibility);

    function stageBox() {
      if (big) {
        const b = bigRect(innerWidth, innerHeight);
        return { cx: b.cx, cy: b.cy, w: b.w, h: b.h, bottom: b.bottom, left: b.left };
      }
      const r = stage.getBoundingClientRect();
      return { cx: r.left + r.width / 2, cy: r.top + r.height / 2, w: r.width, h: r.height, bottom: r.bottom, left: r.left };
    }

    // still 전용: 카드 가운데 가까이에 가만히 있는 잎
    function stillAt() {
      const s = stageBox();
      return { x: s.cx, y: s.cy, r: 90 };
    }

    // 잎 크기는 화면 너비에 맞춘다 (너비 1280px에서 시안의 1.25배)
    function sizeLeaf() {
      const ls = Math.max(0.8, Math.min(1.6, innerWidth / 1280 * 1.25));
      leaf.style.width = 40 * ls + 'px';
      leaf.style.height = 64 * ls + 'px';
    }

    // 카드를 지금 자리에 띄우고(빠진 자리는 holder가 지킨다) 화면 가까이 키운다
    function expandBig() {
      const r = host.getBoundingClientRect();
      const cs = getComputedStyle(host);
      holder = el('div', 'leaf-login-holder');
      holder.setAttribute('aria-hidden', 'true');
      Object.assign(holder.style, { flex: 'none', width: r.width + 'px', height: r.height + 'px', maxWidth: '100%', margin: cs.margin, visibility: 'hidden' });
      host.parentNode?.insertBefore(holder, host);
      Object.assign(host.style, {
        position: 'fixed', top: r.top + 'px', left: r.left + 'px', width: r.width + 'px', height: r.height + 'px',
        minHeight: '0', maxWidth: 'none', margin: '0', zIndex: '1100', transition: 'none',
      });
      host.classList.add('is-big');
      document.body.classList.add('leaf-login-big'); // 카드 위에 떠 보일 수 있는 스위치 등을 감춘다 (login-leaf.css)
      scrim = el('div', 'leaf-login-scrim');
      scrim.setAttribute('aria-hidden', 'true');
      document.body.append(scrim);
      void host.offsetWidth;
      const b = bigRect(innerWidth, innerHeight);
      host.style.transition = cardTransition(BIG_MS, false);
      Object.assign(host.style, { top: b.top + 'px', left: b.left + 'px', width: b.w + 'px', height: b.h + 'px' });
      cardState = 'big';
    }

    function place(p) {
      leaf.style.transform = `translate3d(${p.x}px, ${p.y}px, 0) translate(-50%, -50%) rotate(${p.r}deg) scale(${(p.w == null ? 1 : p.w) * (p.scale || 1)}, ${p.scale || 1})`;
    }

    function tick(now) {
      raf = 0;
      if (closed || !flight) return;
      const dt = Math.min(0.05, Math.max(0, (now - lastNow) / 1000));
      lastNow = now;
      flight.W = innerWidth;
      flight.H = innerHeight;
      place(stepFlight(flight, dt, stageBox()));
      phase = flight.phase;
      setFlow(flight.scroll);
      if (phase === 'fall') {
        setColor(flight.wither);
        if (scene && !scene.classList.contains('is-wilted')) scene.classList.add('is-wilted');
        if (flight.scroll === 0) sceneStill = true; // 풍경이 멈추면 작은 움직임(초롱·새·갈대)도 함께 멈춘다
      }
      if (phase === 'exit' && exitNear && flight.pt >= EXIT_NEAR_S) {
        const near = exitNear;
        exitNear = null;
        try { near(); } catch (error) { console.warn('onExitNear 를 실행하지 못했습니다.', error); }
      }
      if (phase === 'exit' && flight.exitDone) {
        // 2D 잎이 화면 밖으로 나간 때(3D 잎이 보이기까지 시간 재기)
        try { performance.mark('tg-leaf-2d-out'); } catch (_) { /* 표시를 못 남겨도 연출은 그대로 */ }
        phase = 'done';
        finishPhase?.();
        return;
      }
      if (phase === 'fall' && flight.fallDone) {
        phase = 'done';
        const o = flight.out;
        dust(o.x, flight.floorY);
        finishPhase?.();
        return;
      }
      raf = requestAnimationFrame(tick);
    }

    function dust(x, y) {
      if (still) return;
      for (let i = 0; i < 7; i++) {
        const d = el('span', 'leaf-login-dust');
        const a = Math.PI + (i / 6) * Math.PI;
        d.style.left = x + 'px';
        d.style.top = y + 'px';
        d.style.setProperty('--dx', Math.cos(a) * (14 + Math.random() * 16) + 'px');
        d.style.setProperty('--dy', Math.sin(a) * (6 + Math.random() * 8) + 'px');
        document.body.append(d);
        setTimeout(() => d.remove(), 700);
      }
    }

    // ---- 로그인 입력 → 대기 화면으로 바꾸기 ----
    // 카드 높이를 고정해 내용이 바뀌어도 카드 크기가 튀지 않게 한다.
    // 로그인 카드가 화면보다 길면(설명 문단 등) 대기 화면은 적당한 높이로 줄인다.
    host.style.minHeight = Math.min(host.getBoundingClientRect().height, 460) + 'px';
    host.classList.add('leaf-login-host', 'is-leaving-form');
    if (plain) host.classList.add('is-plain');
    const ready = (async () => {
      if (!still) await wait(SWAP_MS);
      if (closed) return;
      host.classList.remove('is-leaving-form');
      host.classList.add('is-busy');
      host.append(view);
      view.focus({ preventScroll: true });
      document.body.append(leaf);
      if (still) {
        phase = 'hover';
        const p = stillAt();
        place({ x: p.x, y: p.y, r: 90 });
        leaf.classList.add('is-still');
      } else {
        sizeLeaf();
        if (scene) host.classList.add('has-scene'); // 배경이 카드를 덮으므로 카드 뒤 흐림은 필요 없다
        expandBig();
        flight = createFlight(innerWidth, innerHeight, stageBox(), { exitScale: opts.exitScale });
        setFlow(0);
        phase = 'enter';
        place(flight.out);
        lastNow = performance.now();
        raf = requestAnimationFrame(tick);
      }
    })();
    const onResize = () => {
      if (still) { if (phase === 'hover') { const p = stillAt(); place({ x: p.x, y: p.y, r: 90 }); } return; }
      if (cardState !== 'big') return;
      const b = bigRect(innerWidth, innerHeight);
      host.style.transition = 'none';
      Object.assign(host.style, { top: b.top + 'px', left: b.left + 'px', width: b.w + 'px', height: b.h + 'px' });
      sizeLeaf();
    };
    addEventListener('resize', onResize);

    async function waitMin() {
      await ready;
      const left = MIN_WAIT_MS - (performance.now() - startedAt);
      if (left > 0) await wait(left);
      while (phase === 'enter' && !closed) await wait(40);
    }

    function runPhase(name) {
      return new Promise((resolve) => {
        finishPhase = resolve;
        if (name === 'exit') beginExit(flight); else beginFall(flight);
        phase = name;
        if (!raf) { lastNow = performance.now(); raf = requestAnimationFrame(tick); }
      });
    }

    function onKey(e) {
      if (e.key === 'Escape' && failed) { e.preventDefault(); retry(); }
    }

    // 카드가 원래 자리·크기로 줄어든 뒤 close()하고, 그 뒤에 콜백을 부른다. 줄어드는 동안 두 번 눌러도 한 번만 동작한다.
    function leave(callback) {
      if (leaving || closed) return;
      leaving = true;
      if (cardState !== 'big' || !holder) { close(); callback?.(); return; }
      cardState = 'shrinking';
      const r = holder.getBoundingClientRect();
      view.classList.add('is-leaving');
      scrim?.classList.add('is-leaving');
      host.style.transition = cardTransition(SHRINK_MS, false);
      Object.assign(host.style, { top: r.top + 'px', left: r.left + 'px', width: r.width + 'px', height: r.height + 'px' });
      setTimeout(() => {
        if (closed) return;
        close();
        callback?.();
      }, SHRINK_MS + 30);
    }

    function retry() {
      leave(opts.onRetry);
    }

    // 카드를 로그인 입력 화면으로 되돌린다
    function close() {
      if (closed) return;
      closed = true;
      clearTimeout(slowTimer);
      cancelAnimationFrame(raf);
      removeEventListener('resize', onResize);
      document.removeEventListener('keydown', onKey, true);
      document.removeEventListener('visibilitychange', onVisibility);
      scene?.remove();
      scene = null;
      sceneAnims = [];
      view.remove();
      leaf.remove();
      host.classList.remove('leaf-login-host', 'is-leaving-form', 'is-busy', 'is-expanding', 'is-plain', 'is-big', 'has-scene');
      for (const k of HOST_STYLE_KEYS) host.style[k] = savedStyle[k];
      holder?.remove();
      holder = null;
      scrim?.remove();
      scrim = null;
      document.body.classList.remove('leaf-login-big');
    }

    return {
      host,
      /** 성공: 잎이 오른쪽 위로 빠져나가고 큰 카드가 남은 여백을 채우며 빛이 번진다. 잎이 나가고 카드가 화면을 덮으면 resolve.
       *  카드는 화면을 덮은 채로 남는다 (다음 장면을 까는 동안). 치우는 것은 run.close(). */
      async success(successOpts = {}) {
        await waitMin();
        if (closed) return;
        clearTimeout(slowTimer);
        slow.hidden = true;
        status.textContent = '로그인했어요';
        if (still) { leaf.remove(); return; }
        exitNear = typeof successOpts?.onExitNear === 'function' ? successOpts.onExitNear : null;
        const exit = runPhase('exit');
        await wait(120);
        if (closed) return;
        // 큰 카드가 남은 여백만 채운다 (빛 번짐은 is-expanding)
        cardState = 'full';
        host.style.transition = cardTransition(FILL_MS, true);
        Object.assign(host.style, { top: '0px', left: '0px', width: '100vw', height: '100vh', borderRadius: '0' });
        host.classList.add('is-expanding');
        await Promise.all([exit, wait(FILL_MS)]);
        sceneStill = true; // 카드가 화면을 덮었으니 배경은 더 흐르지 않는다 (치우는 것은 run.close)
        setFlow(0);
        leaf.remove();
      },
      /** 실패: 카드 안에서 시들어 떨어진 뒤 안내와 버튼 두 개를 보여 준다. */
      async fail(error) {
        await waitMin();
        if (closed) return;
        clearTimeout(slowTimer);
        slow.hidden = true;
        const network = isNetworkError(error);
        let landed = null;
        if (still) { setColor(1); }
        else {
          await runPhase('fall');
          landed = { p: flight.out, floor: flight.floorY };
        }
        if (closed) return;
        // 떨어진 잎을 카드 안으로 옮겨, 내용이 바뀌어도 바닥에 붙어 있게 한다
        cancelAnimationFrame(raf); raf = 0;
        leaf.classList.add('is-landed');
        leaf.style.transform = 'translate(-50%, -50%) rotate(74deg) scale(0.78, 1)';
        if (landed) {
          const r = stage.getBoundingClientRect();
          leaf.style.left = ((landed.p.x - r.left) / r.width * 100) + '%';
          leaf.style.top = `calc(100% - ${r.bottom - landed.floor}px)`;
        }
        stage.append(leaf);
        status.hidden = true;
        stage.classList.add('is-fallen');
        title.textContent = network ? '서버에 연결하지 못했어요' : '로그인하지 못했어요';
        reason.textContent = network ? '인터넷 연결을 확인해 주세요.' : String(error?.message || '로그인 ID와 비밀번호를 다시 확인해 주세요.');
        actions.replaceChildren();
        const again = el('button', null, '다시 입력하기');
        again.type = 'button';
        again.onclick = retry;
        let second;
        if (network && opts.onResubmit) {
          second = el('button', 'secondary', '다시 시도하기');
          second.onclick = () => leave(opts.onResubmit);
        } else {
          second = el('button', 'secondary', '비밀번호를 잊었어요');
          second.onclick = () => leave(opts.onForgot);
        }
        second.type = 'button';
        actions.append(again, second);
        result.hidden = false;
        failed = true;
        document.addEventListener('keydown', onKey, true);
        again.focus();
      },
      close,
    };
  }

  window.LoginLeaf = {
    start,
    MIN_WAIT_MS,
    // 시험용: DOM 없이 돌릴 수 있는 순수 계산
    _test: { bigRect, springStep, wander, guideEnter, guideExit, guideFall, flowFor, createFlight, beginExit, beginFall, stepFlight },
  };
})();
