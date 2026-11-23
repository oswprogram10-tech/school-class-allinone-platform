'use strict';
/* 게임 관제실 복도 ↔ 전체 게임 콜라주 넘어가기 '문 너머 빛으로' (GMDOOR).
   마켓플레이스 인기 자료 ↔ 본 메뉴 넘어가기(marketplace-transition.js · marketplace-popular.js 의 MKTRANS)와 같은 방식이다.
   - 모든 단계는 진행값 t(0~1, 약 1.3초) 하나에서 바로 정해진다(doorState). 같은 t 는 앞으로 가든 거꾸로 가든 늘 같은 값이다(시간·난수 상태 없음).
   - 3D 복도는 장면(games-corridor.js 의 beginDoor/setDoor/endDoor)이 그리고, 빛 막·그림 복제·콜라주 떠오름·선 그리기는 이 파일이 HTML 로 그린다.
   - 복제 그림의 끝 위치는 콜라주 진짜 그림의 화면 사각형을 프레임마다 다시 재서 화소 단위로 맞춘다.
   - 연출 중 입력(버튼·뒤로 가기·스크롤·창 크기 바뀜·탭 숨김)은 끝 상태로 건너뛴 뒤 처리하고, 같은 방향 요청은 무시한다.
   - 움직임 줄이기·3D 끔·고대비에서는 이 연출을 아예 쓰지 않는다(0.2초 서서히 바뀌기만).
   순수 계산은 Node 에서도 가져다 시험한다(module.exports). 브라우저에서는 window.GamesDoor. */
(function (root) {
  const DOOR_S = 1.3;                         // t=1 에 대응하는 시간(초)
  const DOOR_MS = DOOR_S * 1000;
  const DIVE_S = 0.4;                         // 0~0.4 카메라가 문으로 빨려 들어가고 문틀 둘레 격자가 미색으로 물든다
  const COVER_S = [0.3, 0.7];                 // 문에서 미색 빛이 쏟아져 화면을 채운다(HTML 막 + 3D 빛 번짐)
  const GRID_S = [0.3, 1.1];                  // 흰 격자선이 가늘고 옅어진다
  const LINE_MIX_S = [0.5, 1.1];              // 격자 색이 콜라주 선 색으로 옮겨 간다
  const SCENE_OFF_S = COVER_S[1] + 0.05;      // 빛 막이 화면을 다 덮은 뒤에는 3D 를 더 그리지 않고 멈춘다(덮인 뒤라 눈에는 같다)
  const CANVAS_OFF_S = [0.9, 1.1];            // 1.1초에 캔버스를 거둔다
  const FLY_START_S = 0.5;                    // 그림이 날기 시작하는 때(가까운 것부터)
  const FLY_GAP_S = 0.04;                     // 그림 사이 간격
  const FLY_ROOM_S = 0.6;                     // 0.5 ~ 1.1: 시작 때가 이 안에 모두 들어간다
  const FLY_SPAN_MAX_S = 0.5, FLY_SPAN_MIN_S = 0.2;
  const REST_S = [0.9, 1.3];                  // 나머지 게임이 나타나고, 선이 그려지고, 아래·위 막대가 들어온다
  const UI_OFF_S = 0.25;                      // 복도 글자 층이 사라지는 때
  const SNAP_T = 0.5;                         // 손을 뗄 때 이 값 이상이면 끝까지
  const SNAP_MS = 300;                        // 못 넘기고 되돌아가는 시간
  const TAIL_VH = 0.6;                        // 문 앞 뒤 스크롤 칸(화면 높이의 60%)
  const RELEASE_MS = 150;                     // 스크롤이 이만큼 멈추면 손을 뗀 것
  const KEEP_MS = 120000;                     // 콜라주에 머무는 동안 복도 장면을 이만큼 들고 있어 거꾸로 돌아올 수 있게 한다

  const clamp = (x, a, b) => (x < a ? a : x > b ? b : x);
  const smooth = x => x * x * (3 - 2 * x);
  const seg = (time, a, b) => clamp((time - a) / (b - a), 0, 1);
  const lerp = (a, b, k) => a + (b - a) * k;

  /* t(0~1), nHall(복도 게임 수), nAll(전체 게임 수) → 각 단계의 값. 배열은 '가까운 것부터' 순서(0 이 문에 가장 가까운 게임)다.
     cameraIn     카메라가 문으로 들어간 정도 0~1(가속)         tint    문틀 둘레 격자가 미색으로 물든 정도 0~1
     glow         3D 문 빛 번짐 0~1                              cover   전체 화면 HTML 미색 막 0~1
     gridAlpha    격자선 투명도 배율 1 → 0, gridWidth 굵기 배율 1 → 0.3, lineMix 격자 색이 콜라주 선 색으로 간 정도
     canvasOpacity·canvasOff   캔버스(1.1초에 거둔다), sceneOff 3D 그리기를 멈춘다(빛 막이 다 덮은 0.75초부터), sceneUi 복도 글자 층 1 → 0
     start[r]·fly[r]·handoff[r]·landed[r]·emerge[r]   r 번째 그림이 날기 시작하는 시간(초) · 나는 정도 0~1 · 복제가 이어 받았는가 · 내려앉았는가 · 빛에서 나타나는 정도
     rest         나머지 게임·분류 이름이 나타난 정도 0~1,  draw 선이 그려진 정도 0~1,  bars 아래·위 막대가 들어온 정도 0~1 */
  function doorState(t, nHall, nAll) {
    const tt = clamp(Number.isFinite(t) ? t : 0, 0, 1);
    const time = tt * DOOR_S;
    const n = Math.max(0, Math.floor(Number.isFinite(nHall) ? nHall : 0));
    const all = Math.max(n, Math.floor(Number.isFinite(nAll) ? nAll : n));
    const gap = n > 1 ? Math.min(FLY_GAP_S, FLY_ROOM_S / (n - 1)) : FLY_GAP_S;
    const span = clamp(FLY_ROOM_S - gap * Math.max(n - 1, 0), FLY_SPAN_MIN_S, FLY_SPAN_MAX_S);
    const dive = seg(time, 0, DIVE_S);
    const grid = smooth(seg(time, GRID_S[0], GRID_S[1]));
    const cover = smooth(seg(time, COVER_S[0], COVER_S[1]));
    const start = [], fly = [], handoff = [], landed = [], emerge = [];
    for (let r = 0; r < n; r += 1) {
      const s = FLY_START_S + gap * r;
      const f = smooth(seg(time, s, s + span));
      start.push(s); fly.push(f); handoff.push(time >= s); landed.push(f >= 1);
      emerge.push(smooth(seg(f, 0, 0.3)));
    }
    const rest = smooth(seg(time, REST_S[0], REST_S[1]));
    return {
      t: tt, time, n, all, restCount: all - n, gap, span,
      cameraIn: dive * dive, tint: smooth(dive), glow: cover, cover,
      gridAlpha: 1 - grid, gridWidth: 1 - 0.7 * grid, lineMix: smooth(seg(time, LINE_MIX_S[0], LINE_MIX_S[1])),
      canvasOpacity: 1 - smooth(seg(time, CANVAS_OFF_S[0], CANVAS_OFF_S[1])), canvasOff: time >= CANVAS_OFF_S[1], sceneOff: time >= SCENE_OFF_S,
      sceneUi: 1 - smooth(seg(time, 0, UI_OFF_S)),
      start, fly, handoff, landed, emerge,
      rest, draw: rest, bars: rest,
    };
  }

  /* 그림 하나가 날아가는 한 장면. from·to: {x, y, w, h}(화면 좌표), f: 0~1, side: 1 또는 -1(살짝 도는 쪽).
     f=1 이면 to 와 정확히 같다(휘어짐·기울기는 sin(πf)라 끝에서 0). 같은 입력은 늘 같은 값이다. */
  function flightRect(f, from, to, side) {
    const k = clamp(Number.isFinite(f) ? f : 0, 0, 1);
    const w = lerp(from.w, to.w, k), h = lerp(from.h, to.h, k);
    const fx = from.x + from.w / 2, fy = from.y + from.h / 2, tx = to.x + to.w / 2, ty = to.y + to.h / 2;
    const dx = tx - fx, dy = ty - fy, dist = Math.hypot(dx, dy) || 1;
    const bow = Math.sin(Math.PI * k) * 0.14 * dist * (side < 0 ? -1 : 1);
    const cx = lerp(fx, tx, k) + (-dy / dist) * bow, cy = lerp(fy, ty, k) + (dx / dist) * bow;
    return { x: cx - w / 2, y: cy - h / 2, w, h, rot: Math.sin(Math.PI * k) * 5 * (side < 0 ? -1 : 1) };
  }

  /* 문 앞 뒤 스크롤 양(px) → t. tailPx 는 그 칸의 길이. 아직 그 칸이 아니면 0. */
  function scrollT(over, tailPx) {
    if (!(tailPx > 0) || !Number.isFinite(over)) return 0;
    return clamp(over / tailPx, 0, 1);
  }
  /* 손을 뗐을 때: 끝까지(1) 또는 되돌리기(0). */
  function releaseTarget(t) { return t >= SNAP_T ? 1 : 0; }

  const exported = { doorState, flightRect, scrollT, releaseTarget, DOOR_S, DOOR_MS, DIVE_S, FLY_START_S, FLY_GAP_S, REST_S, SNAP_T, SNAP_MS, TAIL_VH, RELEASE_MS, KEEP_MS };
  if (typeof module !== 'undefined' && module.exports) module.exports = exported;
  root.GamesDoor = Object.assign(root.GamesDoor || {}, exported);
  if (typeof document === 'undefined') return;

  /* ------------------------------------------------------------------ 브라우저 쪽: 두 화면 사이에서 연출을 돌린다 */
  const $ = id => document.getElementById(id);
  const body = document.body;
  const mq = query => (root.matchMedia ? root.matchMedia(query) : { matches: false });
  const reducedNow = () => mq('(prefers-reduced-motion: reduce)').matches;
  const contrastNow = () => body.classList.contains('theme-high-contrast') || mq('(forced-colors: active)').matches;
  const el = (tag, className) => { const node = document.createElement(tag); if (className) node.className = className; return node; };

  let run = null;                  // 연출 중: {type: 'fwd' | 'back', dir, origin, mode: 'approach' | 'auto' | 'scrub', t, ...}
  let releaseTimer = 0;
  let calls = 0;                   // 그린 프레임 수(시험·측정용)
  let lastRun = null;              // 마지막 연출의 프레임 시간(ms) 기록

  const hallOf = () => { const hall = root.GameHall; return hall && hall.door && hall.door.ready() ? hall : null; };
  const collageOf = () => (root.GamesCollageUI && root.GamesCollageUI.door ? root.GamesCollageUI : null);
  /* 연출을 쓸 수 있는 환경인가(움직임 줄이기·3D 끔·고대비는 쓰지 않는다). */
  const environmentOk = () => !reducedNow() && !root.__GM_CORRIDOR_OFF__ && !contrastNow() && !document.hidden;

  function say(text) {
    const live = $('gm-door-live');
    if (!live) return;
    live.textContent = '';
    setTimeout(() => { live.textContent = text; }, 60);
  }

  /* ---- 화면 위에 올리는 임시 층들 */
  function makeVeil() {
    const veil = el('div', 'gm-door-veil'); veil.setAttribute('aria-hidden', 'true');
    veil.style.opacity = '0';
    document.body.append(veil);
    return veil;
  }
  function makeClone(entry, url) {
    const clone = el('div', 'gm-door-clone'); clone.setAttribute('aria-hidden', 'true'); clone.hidden = true;
    clone.dataset.kind = entry.kind;
    const art = el('span', 'gm-art');
    const img = document.createElement('img'); img.alt = ''; img.decoding = 'async'; img.draggable = false;
    art.append(img);
    clone.append(art);
    const tags = entry.el.querySelector('.gm-tags');
    if (tags) clone.append(tags.cloneNode(true));
    document.body.append(clone);
    Promise.resolve(url).then(src => { if (src && clone.isConnected) img.src = src; }, () => {});
    return clone;
  }
  const rectOf = node => { const r = node.getBoundingClientRect(); return { x: r.left, y: r.top, w: r.width, h: r.height }; };

  /* ---- 연출 준비. 복도 칸(hall)·콜라주 칸(coll)을 한 화면에 겹쳐 놓고 임시 층을 만든다. 아직 아무것도 그리지 않는다. */
  function prepare(type, origin, hall, coll, options = {}) {
    const games = hall.door.games();
    const n = games.length;
    body.classList.add('gm-door');
    const nodes = coll.door.nodes(type === 'fwd');
    if (!nodes) { body.classList.remove('gm-door'); return null; }
    const model = coll.model;
    const all = model && model.items ? model.items.length : n;
    const veil = makeVeil();
    const items = [];
    games.forEach((game, k) => {
      const found = nodes.byGame(game.id);
      if (!found) return;
      const entry = { k, rank: n - 1 - k, key: found.key, el: found.el, item: found.item, kind: found.el.dataset.kind || 'other', side: k % 2 === 0 ? 1 : -1 };
      entry.clone = makeClone(entry, coll.door.artUrl(found.item));
      items.push(entry);
    });
    const flying = new Set(items.map(entry => entry.el));
    const others = nodes.items.filter(node => !flying.has(node));
    run = {
      type, dir: type === 'fwd' ? 1 : -1, origin, mode: 'auto', t: type === 'fwd' ? 0 : 1, n, all, games, items, others, nodes, veil, hall, coll,
      scene: hall.door.scene(), size: [root.innerWidth, root.innerHeight], raf: 0, t0: 0, canvasOff: false, doorOn: false,
      lines: nodes.lines.map(line => ({ line, len: Math.max(line.getTotalLength ? line.getTotalLength() : 0, 1) })), options,
      starts: new Map(), frames: [], lastNow: 0,
    };
    lastRun = { type, origin, frames: run.frames, items: run.items };
    return run;
  }

  /* 날기 시작 자리: 문에서 쏟아지는 빛 한가운데(화면 가운데)에서 콜라주 그림의 1/4 크기로 나온다. 그림마다 조금씩 다른 자리에서 나와 겹치지 않는다.
     (문 앞에 서 있으면 복도 벽의 그림은 모두 카메라 옆·뒤에 있어 화면에 없다. 그래서 projectGame 이 아니라 문의 빛이 시작 자리다.) */
  function startRectFor(entry, end) {
    const vw = root.innerWidth, vh = root.innerHeight;
    const jx = ((entry.rank * 37) % 11 - 5) / 5, jy = ((entry.rank * 53) % 7 - 3) / 3;
    const w = Math.max(end.w * 0.25, 24), h = Math.max(end.h * 0.25, 18);
    const cx = vw / 2 + jx * Math.min(vw, 600) * 0.12, cy = vh * 0.46 + jy * Math.min(vh, 500) * 0.1;
    return { x: cx - w / 2, y: cy - h / 2, w, h };
  }

  /* 진행값 t 의 한 장을 그린다. 같은 t 는 늘 같은 그림(앞뒤 같음). */
  function applyT(t) {
    const r = run;
    if (!r) return;
    r.t = t; calls += 1;
    const st = doorState(t, r.n, r.all);
    // 3D 복도: 캔버스를 거둔 뒤에는 그리지 않고 멈춘다(되감으면 다시 깨운다)
    if (r.doorOn) {
      if (!st.sceneOff) {
        if (r.canvasOff) { r.canvasOff = false; r.scene.resume(); }
        r.scene.setDoor(st);
      } else if (!r.canvasOff) { r.canvasOff = true; r.scene.pause(); }
    }
    if (r.nodes.collage) r.nodes.collage.style.visibility = st.sceneOff ? 'visible' : '';      // 콜라주 칸은 3D 가 멈춘 뒤부터 보인다(그 전에는 복제 그림만 날아다닌다)
    body.style.setProperty('--door-canvas', String(st.canvasOpacity));
    body.style.setProperty('--door-ui', String(st.sceneUi));
    r.veil.style.opacity = String(st.cover);
    // 그림 복제: 문의 빛에서 나와 콜라주 자기 자리로(끝 자리는 프레임마다 다시 잰다)
    for (const entry of r.items) {
      const i = entry.rank, real = entry.el, clone = entry.clone;
      const dim = real.classList.contains('is-dim');
      if (st.landed[i]) { clone.hidden = true; real.style.opacity = dim ? '0.12' : '1'; if (!entry.last) entry.last = rectOf(real); continue; }
      real.style.opacity = '0';
      if (!st.handoff[i]) { clone.hidden = true; continue; }
      const end = rectOf(real);
      entry.last = end;                                         // 끝 자리(시험이 내려앉은 자리와 대 본다)
      if (!(end.w > 0)) { clone.hidden = true; continue; }
      let from = r.starts.get(entry.k);
      if (!from) { from = startRectFor(entry, end); r.starts.set(entry.k, from); }
      const pose = flightRect(st.fly[i], from, end, entry.side);
      clone.hidden = false;
      if (entry.w !== end.w || entry.h !== end.h) { clone.style.width = end.w + 'px'; clone.style.height = end.h + 'px'; entry.w = end.w; entry.h = end.h; }
      const tx = pose.x + (pose.w - end.w) / 2, ty = pose.y + (pose.h - end.h) / 2;
      clone.style.transform = 'translate(' + tx.toFixed(2) + 'px,' + ty.toFixed(2) + 'px) rotate(' + pose.rot.toFixed(2) + 'deg) scale(' + (pose.w / end.w).toFixed(4) + ',' + (pose.h / end.h).toFixed(4) + ')';
      clone.style.opacity = String(lerp(st.emerge[i], dim ? 0.12 : 1, smooth(seg(st.fly[i], 0.7, 1))));
    }
    // 나머지 게임·분류 이름은 서서히, 선은 분류 이름까지 그려지고, 아래·위 막대가 들어온다
    for (const node of r.others) node.style.opacity = String(st.rest * (node.classList.contains('is-dim') ? 0.12 : 1));
    for (const node of r.nodes.labels) node.style.opacity = String(st.rest);
    for (const { line, len } of r.lines) {
      line.style.strokeDasharray = String(len);
      line.style.strokeDashoffset = String(len * (1 - st.draw));
    }
    if (r.nodes.foot) { r.nodes.foot.style.opacity = String(st.bars); r.nodes.foot.style.transform = 'translateY(' + ((1 - st.bars) * 100).toFixed(2) + '%)'; }
    if (r.nodes.bar) { r.nodes.bar.style.opacity = String(st.bars); r.nodes.bar.style.transform = 'translateY(' + (-(1 - st.bars) * 100).toFixed(2) + '%)'; }
  }

  function startAuto(dir, fromT, ms) {
    if (!run) return;
    run.mode = 'auto'; run.dir = dir;
    const toT = dir > 0 ? 1 : 0;
    const total = Math.max(ms, 1);
    const current = run;
    cancelAnimationFrame(current.raf);
    current.t0 = performance.now();
    current.lastNow = 0;
    const step = now => {
      if (run !== current) return;
      if (current.lastNow) current.frames.push(now - current.lastNow);
      current.lastNow = now;
      const k = clamp((now - current.t0) / total, 0, 1);
      applyT(fromT + (toT - fromT) * k);
      if (k >= 1) commit(dir); else current.raf = requestAnimationFrame(step);
    };
    current.raf = requestAnimationFrame(step);
  }

  /* 연출의 임시 모양을 모두 거둔다. 복제 그림·빛 막이 여기서 지워진다. */
  function teardown() {
    const r = run;
    if (!r) return;
    body.classList.remove('gm-door');
    body.style.removeProperty('--door-canvas'); body.style.removeProperty('--door-ui');
    r.veil.remove();
    for (const entry of r.items) { entry.clone.remove(); entry.el.style.opacity = ''; }
    for (const node of r.others) node.style.opacity = '';
    for (const node of r.nodes.labels) node.style.opacity = '';
    for (const { line } of r.lines) { line.style.strokeDasharray = ''; line.style.strokeDashoffset = ''; }
    for (const node of [r.nodes.foot, r.nodes.bar]) if (node) { node.style.opacity = ''; node.style.transform = ''; }
    if (r.nodes.collage) r.nodes.collage.style.visibility = '';
  }

  /* 끝: 진짜 화면(주소·포커스·읽기 문구)으로 바꾼다. */
  function commit(dir, options = {}) {
    const r = run;
    if (!r) return;
    cancelAnimationFrame(r.raf); clearTimeout(releaseTimer);
    try { applyT(dir > 0 ? 1 : 0); } catch { /* 끝 상태 한 장은 덤 */ }
    teardown();
    run = null;
    const ui = root.GameConsoleUI;
    const pushHash = r.origin !== 'hash' && options.hash !== false;
    if (r.type === 'fwd' && dir > 0) {                       // 콜라주가 되었다
      r.hall.door.finish();
      r.coll.door.arriving(true);
      try { r.scene.endDoor({ render: false }); } catch { /* 장면이 이미 정리됨 */ }
      r.scene.pause();
      ui.activate('explore', pushHash);
      root.scrollTo({ top: 0, behavior: 'instant' });
      r.coll.door.arriving(false);
      r.coll.door.focusFirst();
      say('전체 게임 ' + r.coll.door.total() + '개');
    } else if (r.type === 'fwd') {                           // 못 넘기고 문 앞으로 되돌아왔다
      r.coll.door.release();
      try { r.scene.endDoor(); } catch { /* 장면이 이미 정리됨 */ }
      r.hall.door.finish({ restore: true });
    } else {                                                 // 복도가 되었다
      try { r.scene.endDoor({ render: false }); } catch { /* 장면이 이미 정리됨 */ }
      r.coll.door.arriving(true);
      root.GamesDoor.arriving = { dir: -1, focusId: r.options.focusId || '' };
      if (r.options.focusId && r.hall.focusById) r.hall.focusById(r.options.focusId);
      ui.activate('operation', pushHash);
      r.coll.door.arriving(false);
      setTimeout(() => { if (root.GamesDoor.arriving && !run) root.GamesDoor.arriving = null; }, 400);
    }
  }
  /* 끝 상태로 건너뛴다(연출 중 다른 요청·창 크기 바뀜·탭 숨김). */
  function settle(options) { if (run) commit(run.dir, options); }
  /* 연출을 끝내지 않고 걷어 낸다(복도 장면이 갑자기 사라지는 따위). 화면은 지금 보이는 쪽으로 되돌린다. */
  function abort() {
    const r = run;
    if (!r) return;
    cancelAnimationFrame(r.raf); clearTimeout(releaseTimer);
    teardown();
    run = null;
    if (r.doorOn) { try { r.scene.endDoor({ render: false }); } catch { /* 장면이 이미 정리됨 */ } }
    if (r.type === 'fwd') { r.coll.door.release(); r.hall.door.finish({ restore: true }); }
    else r.hall.door.hide();
  }

  /* 복도 → 콜라주. origin: 'button' | 'scrub' | 'hash'. 연출을 시작했거나 같은 방향이라 무시했으면 true, 연출 없이 바로 바꿔야 하면 false. */
  function forward(origin = 'button') {
    if (run) {
      if (run.type === 'fwd') {
        if (run.mode === 'scrub') { clearTimeout(releaseTimer); startAuto(1, run.t, (1 - run.t) * DOOR_MS); }
        else if (run.dir < 0) startAuto(1, run.t, (1 - run.t) * DOOR_MS);
        return true;
      }
      settle();
    }
    const hall = hallOf(), coll = collageOf();
    if (!hall || !coll || !environmentOk() || !hall.door.count()) return false;
    if (!hall.door.begin()) return false;
    const r = prepare('fwd', origin, hall, coll);
    if (!r) { hall.door.finish({ restore: true }); return false; }
    coll.door.arrange(r.items.map(entry => entry.key));
    if (origin === 'scrub') {
      r.mode = 'scrub';
      r.scene.beginDoor({ progress: r.n }); r.doorOn = true;
      applyT(0);
      return true;
    }
    // 문까지 먼저 날아간 뒤(0.4초 안팎) 자동 재생
    r.mode = 'approach';
    applyT(0);
    const began = performance.now();
    const check = () => {
      if (run !== r) return;
      const arrived = Math.abs(r.scene.current() - r.n) < 0.03;
      if (arrived || performance.now() - began > 800) { r.scene.beginDoor({ progress: r.n }); r.doorOn = true; applyT(0); startAuto(1, 0, DOOR_MS); }
      else r.raf = requestAnimationFrame(check);
    };
    r.scene.setProgress(r.n);
    r.raf = requestAnimationFrame(check);
    return true;
  }

  /* 콜라주 → 복도. options: {origin, focusId}. 돌아갈 복도 장면이 없으면 false(바로 바꾼다). */
  function back(options = {}) {
    const origin = options.origin || 'button';
    if (run) {
      if (run.type === 'back') return true;
      settle();
    }
    const hall = root.GameHall, coll = collageOf();
    if (!hall || !hall.door || !coll || !environmentOk()) return false;
    if (!hall.door.prepareReturn(options.focusId || '')) return false;
    coll.door.closeLightbox();
    hall.door.show();
    const r = prepare('back', origin, hall, coll, { focusId: options.focusId || '' });
    if (!r) { hall.door.hide(); return false; }
    r.scene.resume();
    r.scene.beginDoor({ progress: hall.door.returnProgress() }); r.doorOn = true;
    applyT(1);
    r.raf = requestAnimationFrame(() => { if (run === r) startAuto(-1, 1, DOOR_MS); });
    return true;
  }

  /* 문 앞 뒤 스크롤 칸(hall 이 알려 준다). over: 문 앞을 지난 스크롤 양(px), tailPx: 그 칸의 길이. */
  function scrub(over, tailPx) {
    const t = scrollT(over, tailPx);
    if (t <= 0) {
      if (run && run.type === 'fwd' && run.origin === 'scrub') { clearTimeout(releaseTimer); commit(-1); }
      return;
    }
    if (!run) { if (!forward('scrub')) return; }
    if (!run || run.mode !== 'scrub') return;
    if (t >= 1) { applyT(1); commit(1); return; }
    applyT(t);
    clearTimeout(releaseTimer);
    releaseTimer = setTimeout(() => {
      if (!run || run.mode !== 'scrub') return;
      if (releaseTarget(run.t) === 1) startAuto(1, run.t, (1 - run.t) * DOOR_MS);
      else startAuto(-1, run.t, SNAP_MS);
    }, RELEASE_MS);
  }

  /* 주소가 바뀜(뒤로 가기·앞으로 가기·링크). 연출을 시작했으면 true(화면 바꾸기는 연출이 끝에서 한다). */
  function interceptTab(name, previous) {
    if (run) { settle({ hash: false }); return false; }
    if (previous === 'operation' && name === 'explore') return forward('hash');
    if ((previous === 'explore' || previous === 'library') && name === 'operation') return back({ origin: 'hash' });
    return false;
  }

  const userInput = () => { if (run && run.mode !== 'scrub') settle(); };
  root.addEventListener('wheel', userInput, { passive: true });
  root.addEventListener('touchstart', userInput, { passive: true });
  document.addEventListener('keydown', event => { if (/^(Arrow|Page|Home$|End$| $)/.test(event.key)) userInput(); });
  document.addEventListener('visibilitychange', () => { if (document.hidden) settle(); });
  root.addEventListener('resize', () => {
    if (!run) return;
    if (root.innerWidth !== run.size[0] || Math.abs(root.innerHeight - run.size[1]) >= 80) settle();
  });

  Object.assign(root.GamesDoor, { forward, back, scrub, settle, abort, interceptTab, say, environmentOk, arriving: null });
  /* 읽을 때마다 지금 값을 돌려준다(Object.assign 은 getter 를 한 번 읽어 값으로 굳힌다). */
  Object.defineProperties(root.GamesDoor, {
    running: { get: () => !!run },
    busyAuto: { get: () => !!run && run.mode !== 'scrub' },
    calls: { get: () => calls },
    lastRun: { get: () => lastRun },
    state: { get: () => (run ? { type: run.type, mode: run.mode, t: run.t, dir: run.dir, origin: run.origin } : null) },
  });
})(typeof window !== 'undefined' ? window : globalThis);
