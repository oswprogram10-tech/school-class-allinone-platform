'use strict';
/* 마켓플레이스 '인기 자료' 장면 ↔ 본 메뉴 넘어가기 (MKTRANS) — 순수 계산.
   포스터 모아 쥐기 + 일어서기: 모든 단계는 진행값 t(0~1, 약 1.1초에 대응) 하나에서 바로 정해진다.
   같은 t 는 앞으로 가든 거꾸로 가든 늘 같은 값이다(시간·난수 상태 없음). 이 파일은 three 도 DOM 도 모른다.
   브라우저에서는 window.MarketTransition, Node 에서는 require 로 가져온다. */
(function (root) {
  const TRANSITION_S = 1.1;                 // t=1 에 대응하는 시간(초)
  const TRANSITION_MS = TRANSITION_S * 1000;
  const LIFT_GAP_S = 0.03;                  // 포스터가 가까운 것부터 이 간격으로 들린다
  const LIFT_END_S = 0.45;                  // 모두 모이는 때
  const FLIGHT_S = [0.35, 0.7];             // 묶음이 버튼으로 날아 들어가는 때
  const HANDOFF_S = 0.55;                   // 3D 묶음을 숨기고 HTML 복제가 이어 받는 때
  const RISE_S = [0.45, 1.0];               // 카메라가 일어서는 때
  const CANVAS_OFF_S = 1.0;                 // 이때 캔버스를 거둔다
  const MENU_START_S = 0.8;                 // 본 메뉴가 떠오르기 시작
  const MENU_GAP_S = 0.05;                  // 줄마다 이 간격
  const MENU_SPAN_S = 0.2;                  // 한 줄이 떠오르는 데 걸리는 시간
  const SNAP_T = 0.5;                       // 손을 뗄 때 이 값 이상이면 끝까지
  const SNAP_MS = 300;                      // 못 넘기고 되돌아가는 시간
  const TAIL_VH = 0.6;                      // 마지막 포스터 뒤 스크롤 칸(화면 높이의 60%)
  const RELEASE_MS = 150;                   // 스크롤이 이만큼 멈추면 손을 뗀 것

  const clamp = (x, a, b) => (x < a ? a : x > b ? b : x);
  const smooth = x => x * x * (3 - 2 * x);
  const seg = (time, a, b) => clamp((time - a) / (b - a), 0, 1);
  const lerp = (a, b, k) => a + (b - a) * k;

  /* t(0~1), n(묶음에 들어갈 포스터 수, 가까운 것부터), rows(본 메뉴에서 떠오를 덩어리 수) → 각 단계의 값.
     posterLift[k]   k 번째(가까운 것이 0) 포스터가 들려 묶음 자리로 가는 정도 0~1 (0.03초 간격)
     stackToButton   묶음이 버튼 자리로 간 정도 0~1;  stackScale = 1 - stackToButton (1: 모은 크기, 0: 버튼 안 아이콘 크기)
     stackSpread     묶음의 포스터들이 어긋나 겹친 정도(1 → 0, 0.55초 전에 한 장처럼 겹친다)
     handoff         true 면 3D 묶음은 숨기고 HTML 복제가 그린다
     badge           버튼에 '10' 이 붙은 뒤 통통 튀는 진행 0~1, badgeScale 은 그때의 크기 배율
     cameraRise      카메라가 일어서며 바닥을 내려다보는 정도 0~1
     coverOpacity    마루 위에 덮이는 본 메뉴 바탕색 0~1, canvasOpacity 는 캔버스(1.0초에 0)
     woodAlpha       본 메뉴 맨 위 옅은 나뭇결이 나타난 정도 0~1
     sceneUi         장면 글자 층(1 → 0)
     menuReveal[j]   본 메뉴 덩어리 j 가 떠오른 정도 0~1 (0.05초 간격) */
  function transitionState(t, n, rows) {
    const tt = clamp(Number.isFinite(t) ? t : 0, 0, 1);
    const time = tt * TRANSITION_S;
    const count = Math.max(0, Math.floor(Number.isFinite(n) ? n : 0));
    const groups = Math.max(0, Math.floor(Number.isFinite(rows) ? rows : 6));
    const span = Math.max(0.18, LIFT_END_S - LIFT_GAP_S * (count - 1));
    const posterLift = [];
    for (let k = 0; k < count; k += 1) posterLift.push(smooth(seg(time, LIFT_GAP_S * k, LIFT_GAP_S * k + span)));
    const stackToButton = smooth(seg(time, FLIGHT_S[0], FLIGHT_S[1]));
    const b = seg(time, FLIGHT_S[1], 1.0);
    const rise = smooth(seg(time, RISE_S[0], RISE_S[1]));
    const menuReveal = [];
    for (let j = 0; j < groups; j += 1) {
      const start = MENU_START_S + MENU_GAP_S * j;
      menuReveal.push(smooth(seg(time, start, Math.min(TRANSITION_S, start + MENU_SPAN_S))));
    }
    return {
      t: tt, time, posterLift,
      stackPos: [0.5, 0.38],                 // 모은 묶음의 중심(화면 가로·세로 비율)
      stackToButton, stackScale: 1 - stackToButton,
      stackSpread: 1 - smooth(seg(time, FLIGHT_S[0], HANDOFF_S)),
      handoff: time >= HANDOFF_S,
      badge: b, badgeShown: time >= FLIGHT_S[1], badgeScale: 1 + 0.32 * Math.sin(Math.PI * b) * (1 - b),
      cameraRise: rise, floorFlatten: rise,
      coverOpacity: smooth(seg(time, 0.6, CANVAS_OFF_S)),
      canvasOpacity: 1 - smooth(seg(time, 0.8, CANVAS_OFF_S)),
      woodAlpha: smooth(seg(time, 0.75, CANVAS_OFF_S)),
      sceneUi: 1 - smooth(seg(time, 0, 0.25)),
      menuReveal,
    };
  }

  /* 묶음 맨 위 포스터의 화면 사각형(중심 cx, cy · 크기 w, h). stack: 모은 크기, icon: 버튼 안 작은 묶음 아이콘. 같은 값을 3D 와 HTML 복제가 쓴다. */
  function pileRect(st, geom) {
    const k = st.stackToButton, s = st.stackScale;
    const h = lerp(geom.icon.h, geom.stack.h, s);
    return {
      cx: lerp(geom.stack.cx, geom.icon.cx, k),
      cy: lerp(geom.stack.cy, geom.icon.cy, k),
      w: lerp(geom.icon.w, geom.stack.h * geom.stack.aspect, s),
      h,
    };
  }

  /* 마지막 포스터를 지난 스크롤 양(px) → t. tailPx 는 그 칸의 길이. 아직 그 칸이 아니면 0. */
  function scrollT(over, tailPx) {
    if (!(tailPx > 0) || !Number.isFinite(over)) return 0;
    return clamp(over / tailPx, 0, 1);
  }
  /* 손을 뗐을 때: 끝까지(1) 또는 되돌리기(0). */
  function releaseTarget(t) { return t >= SNAP_T ? 1 : 0; }

  const exported = { transitionState, pileRect, scrollT, releaseTarget, TRANSITION_S, TRANSITION_MS, LIFT_GAP_S, MENU_GAP_S,
    HANDOFF_S, SNAP_T, SNAP_MS, TAIL_VH, RELEASE_MS };
  if (typeof module !== 'undefined' && module.exports) module.exports = exported;
  root.MarketTransition = exported;
})(typeof window !== 'undefined' ? window : globalThis);
