/* 교사 로그인 중 화면의 선 그림 배경: 한옥 마을, 먼 산, 강과 나룻배 (login-leaf.js가 큰 카드 안에 깐다)
 * 계획: docs/design/teacher-login-leaf-motion-plan-2026-11-23.md '3. 로그인 중 배경'
 * 그림의 출처: design-drafts/teacher-login-leaf-motion-2026-11-23.html 의 buildScene() 과 조각 함수들.
 *
 * 쓰는 법
 *   const scene = LoginLeafScene.build('day' | 'night');   // 층으로 나뉜 SVG 묶음을 담은 요소 하나
 *   LoginLeafScene.dayOrNight(hour?)                       // 기기 시각(6시 이상 18시 미만이 낮)
 *
 * 층마다 가로로 이어 붙은 조각을 CSS 애니메이션으로 옮긴다(transform만). 빠르기는 login-leaf.js가
 * 층(.lls-lyr)의 animation.playbackRate 로 잎 단계에 맞춘다. 색은 login-leaf.css 의 --lls-* 변수.
 * 이 파일이 없어도 login-leaf.js는 배경 없이 동작한다.
 */
(function () {
  'use strict';

  // 시안의 그림이 늘 같도록 씨앗을 고정한 난수
  function rng(seed) {
    return () => {
      seed |= 0;
      seed = seed + 0x6D2B79F5 | 0;
      let t = Math.imul(seed ^ seed >>> 15, 1 | seed);
      t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
      return ((t ^ t >>> 14) >>> 0) / 4294967296;
    };
  }

  let sr = rng(11);
  const rnd = (a, b) => a + sr() * (b - a);
  const n1 = (v) => Math.round(v * 10) / 10;
  const pth = (d, cls) => `<path d="${d}"${cls ? ` class="${cls}"` : ''}/>`;
  const qp = (a, c, b, t) => {
    const u = 1 - t;
    return [u * u * a[0] + 2 * u * t * c[0] + t * t * b[0], u * u * a[1] + 2 * u * t * c[1] + t * t * b[1]];
  };
  const xy = (p) => `${n1(p[0])} ${n1(p[1])}`;

  // ---- 선 그림 조각 (좌표는 높이 400 기준) ----
  function roofPart(x, top, w, roofH, ov, lift) { // 기와지붕: 끝이 들린 처마, 용마루, 기왓골
    const eL = [x - ov, top - lift], eM = [x + w / 2, top + 6], eR = [x + w + ov, top - lift];
    const rL = [x + w * 0.17, top - roofH], rM = [x + w / 2, top - roofH + 3], rR = [x + w * 0.83, top - roofH];
    const cL = [x + w * 0.03, top - roofH * 0.4], cR = [x + w * 0.97, top - roofH * 0.4];
    const s = pth(`M${xy(eL)}Q${xy(eM)} ${xy(eR)}Q${xy(cR)} ${xy(rR)}Q${xy(rM)} ${xy(rL)}Q${xy(cL)} ${xy(eL)}Z`, 'roof');
    let ht = '';
    const m = Math.round(w / 6.5);
    for (let j = 1; j < m; j++) { const t = j / m; ht += `M${xy(qp(rL, rM, rR, t))}L${xy(qp(eL, eM, eR, 0.05 + 0.9 * t))}`; }
    return s + pth(ht, 'thin') + pth(`M${n1(rL[0] - 3)} ${n1(rL[1] - 3)}Q${n1(rM[0])} ${n1(rM[1] - 3)} ${n1(rR[0] + 3)} ${n1(rR[1] - 3)}M${n1(eL[0] + 4)} ${n1(eL[1] + 4)}Q${n1(eM[0])} ${n1(eM[1] + 4)} ${n1(eR[0] - 4)} ${n1(eR[1] + 4)}`);
  }

  function hanok(x, by, w, o = {}) {
    const wallH = o.wallH || 44, baseH = 6, top = by - baseH - wallH, n = Math.max(3, Math.round(w / 36)), roofH = o.roofH || 34;
    let s = pth(`M${x} ${top}h${w}v${wallH}h${-w}Z`, 'solid') + pth(`M${x - 7} ${by}h${w + 14}v${-baseH}h${-(w + 14)}Z`, 'solid');
    let g = `M${x} ${top + 11}h${w}M${x} ${by - baseH - 12}h${w}`;
    for (let i = 0; i <= n; i++) g += `M${n1(x + w * i / n)} ${by - baseH}V${top}`;
    s += pth(g);
    for (let i = 0; i < n; i++) { // 창호
      const a = x + w * i / n + 5, cw = w / n - 10, y0 = top + 15, y1 = by - baseH - (i % 2 ? 16 : 3);
      s += pth(`M${n1(a)} ${y0}h${n1(cw)}V${y1}h${n1(-cw)}Z`, 'paper');
      let l = '';
      for (let k = 1; k < 3; k++) l += `M${n1(a + cw * k / 3)} ${y0}V${y1}`;
      for (let k = 1; k < 4; k++) l += `M${n1(a)} ${n1(y0 + (y1 - y0) * k / 4)}h${n1(cw)}`;
      s += pth(l, 'thin');
    }
    if (o.smoke) {
      const cx = x + w * 0.78, cy = top - roofH * 0.55;
      s += pth(`M${cx - 4} ${cy + 16}v-22h8v22Z`, 'solid') + '<g class="smoke">' + pth(`M${cx} ${cy - 8}q-8 -8 0 -16q8 -8 0 -16q-6 -6 2 -12`) + '</g>';
    }
    s += roofPart(x, top, w, roofH, 16, 9);
    if (o.plaque) s += pth(`M${x + w / 2 - 15} ${top + 13}h30v11h-30Z`, 'solid') + `<text x="${x + w / 2}" y="${top + 22}" text-anchor="middle">${o.plaque}</text>`;
    if (o.lantern) {
      [0.1, 0.9].forEach((k) => {
        const lx = n1(x + w * k);
        s += '<g class="sway">' + pth(`M${lx} ${top + 2}v7`) + pth(`M${lx - 4} ${top + 9}h8v7h-8Z`, 'red') + pth(`M${lx - 4} ${top + 16}h8v7h-8Z`, 'blue') + pth(`M${lx} ${top + 23}v5`) + '</g>';
      });
    }
    return s;
  }

  function choga(x, by, w) { // 초가집
    const top = by - 32;
    let s = pth(`M${x} ${top}h${w}v32h${-w}Z`, 'solid') + pth(`M${n1(x + w * 0.3)} ${by}v-22h${n1(w * 0.18)}v22M${n1(x + w * 0.62)} ${top + 12}h${n1(w * 0.2)}v12h${n1(-w * 0.2)}Z`);
    s += pth(`M${x - 14} ${top + 5}C${x - 4} ${top - 36} ${x + w + 4} ${top - 36} ${x + w + 14} ${top + 5}Q${x + w / 2} ${top + 12} ${x - 14} ${top + 5}Z`, 'thatch');
    let l = '';
    for (let i = 0; i < 26; i++) { const t = (i + 0.5) / 26; l += `M${n1(x - 8 + (w + 16) * t)} ${n1(top + 2 - Math.sin(t * Math.PI) * 26 + rnd(0, 16))}l${n1(rnd(-2, 2))} ${n1(rnd(5, 9))}`; }
    return s + pth(l, 'thin') + pth(`M${x - 6} ${top - 6}Q${x + w / 2} ${top - 34} ${x + w + 6} ${top - 6}M${x + 6} ${top - 18}Q${x + w / 2} ${top - 40} ${x + w - 6} ${top - 18}`, 'thin');
  }

  function doldam(x, by, w, hh = 22) { // 기와 얹은 돌담
    const s = pth(`M${x} ${by}v${-hh}h${w}v${hh}Z`, 'solid');
    let l = '';
    for (let r = 0; r < 3; r++) {
      const y = by - hh + (r + 1) * hh / 3;
      if (r < 2) l += `M${x} ${n1(y)}h${w}`;
      let px = x + (r % 2 ? 6 : 12);
      while (px < x + w - 4) { l += `M${n1(px)} ${n1(y)}v${n1(-hh / 3)}`; px += rnd(9, 16); }
    }
    let cap = `M${x - 3} ${by - hh}`;
    for (let px = x - 3; px < x + w + 3; px += 8) cap += 'q4 -6 8 0';
    return s + pth(l, 'thin') + pth(cap + 'Z', 'roof');
  }

  function sonamu(x, by, k = 1) { // 굽은 소나무
    const c = (v) => n1(v * k);
    let s = pth(`M${x} ${by}c${c(-9)} ${c(-28)} ${c(13)} ${c(-50)} ${c(3)} ${c(-80)}l${c(7)} ${c(2)}c${c(10)} ${c(30)} ${c(-10)} ${c(52)} ${c(-1)} ${c(78)}Z`, 'solid');
    [[-16, -78, 30], [18, -92, 26], [2, -108, 22], [-24, -98, 18]].forEach(([dx, dy, w]) => {
      const cx = x + dx * k, cy = by + dy * k, ww = w * k;
      let d = `M${n1(cx - ww)} ${n1(cy)}A${n1(ww)} ${n1(ww * 0.55)} 0 0 1 ${n1(cx + ww)} ${n1(cy)}`, t = '';
      for (let i = 0; i < 5; i++) d += `q${n1(-ww / 5)} ${n1(ww * 0.22)} ${n1(-ww * 0.4)} 0`;
      for (let i = 0; i < 6; i++) t += `M${n1(cx - ww * 0.7 + ww * 1.4 * i / 5)} ${n1(cy - ww * 0.12)}v${n1(-ww * 0.18)}`;
      s += pth(d + 'Z', 'pine') + pth(t, 'thin');
    });
    return s;
  }

  function gamnamu(x, by, k = 1) { // 감나무
    let d = '', fruit = '';
    const br = (px, py, ang, len, depth) => {
      const ex = px + Math.cos(ang) * len, ey = py + Math.sin(ang) * len;
      d += `M${n1(px)} ${n1(py)}L${n1(ex)} ${n1(ey)}`;
      if (depth > 0) { br(ex, ey, ang - rnd(0.35, 0.7), len * 0.68, depth - 1); br(ex, ey, ang + rnd(0.3, 0.65), len * 0.68, depth - 1); }
      else if (sr() < 0.85) fruit += `<circle cx="${n1(ex)}" cy="${n1(ey + 2.5)}" r="${n1(2.6 * k)}" class="gam"/>`;
    };
    br(x, by, -Math.PI / 2 + rnd(-0.1, 0.1), 30 * k, 3);
    return pth(d) + fruit;
  }

  function jar(x, by, w, hh) {
    return pth(`M${n1(x - w * 0.28)} ${n1(by - hh)}C${n1(x - w * 0.7)} ${n1(by - hh * 0.75)} ${n1(x - w * 0.62)} ${by} ${n1(x - w * 0.3)} ${by}H${n1(x + w * 0.3)}C${n1(x + w * 0.62)} ${by} ${n1(x + w * 0.7)} ${n1(by - hh * 0.75)} ${n1(x + w * 0.28)} ${n1(by - hh)}Z`, 'jar')
      + pth(`M${n1(x - w * 0.36)} ${n1(by - hh)}h${n1(w * 0.72)}l${n1(-w * 0.08)} ${n1(-hh * 0.12)}h${n1(-w * 0.56)}Z`, 'jar');
  }

  function jangdok(x, by, k = 1) { // 장독대
    return [[0, 20, 26], [20, 15, 18], [36, 22, 30], [56, 13, 15], [10, 12, 13]].map(([dx, w, hh]) => jar(x + dx * k, by, w * k, hh * k)).join('');
  }

  function sotdae(x, by, hh = 90) { // 솟대
    return pth(`M${x} ${by}V${by - hh}`) + pth(`M${x - 10} ${by - hh}q-1 -8 5 -9q8 -1 11 5l7 -1l-6 4q-8 4 -17 1Z`, 'solid');
  }

  function jeongja(x, by, w = 90) { // 정자
    const fl = by - 16, top = fl - 40;
    let g = `M${x - 4} ${fl}h${w + 8}M${x - 4} ${fl + 4}h${w + 8}M${x} ${fl - 10}h${w}`;
    [0, 0.33, 0.67, 1].forEach((k) => { g += `M${n1(x + w * k)} ${fl}V${top}M${n1(x + w * k)} ${by}v-12`; });
    for (let i = 1; i < 12; i++) g += `M${n1(x + w * i / 12)} ${fl}v-10`;
    return pth(g) + roofPart(x, top, w, 30, 18, 12) + pth(`M${x + w / 2} ${top - 28}v-9`);
  }

  function tap(x, by) { // 석탑
    let s = pth(`M${x - 22} ${by}h44v-6h-44Z`, 'solid'), y = by - 6;
    [[18, 16], [14, 13], [10, 10]].forEach(([w, hh]) => {
      s += pth(`M${n1(x - w * 0.6)} ${y}h${n1(w * 1.2)}v${-hh}h${n1(-w * 1.2)}Z`, 'solid') + pth(`M${x - w - 6} ${y - hh + 1}q4 -1 8 -6h${(w - 2) * 2}q4 5 8 6Z`, 'roof');
      y -= hh + 5;
    });
    return s + pth(`M${x} ${y + 5}v-14M${x - 3} ${y - 2}h6M${x - 2} ${y - 6}h4`);
  }

  function dari(x, by, w = 130) { // 무지개 돌다리
    const hh = 26, a = [x, by], c = [x + w / 2, by - hh * 2], b = [x + w, by];
    return pth(`M${x} ${by}Q${xy(c)} ${x + w} ${by}Z`, 'solid') + pth(`M${n1(x + w * 0.22)} ${by}Q${x + w / 2} ${n1(by - hh * 1.3)} ${n1(x + w * 0.78)} ${by}Z`, 'far')
      + pth(`M${x + 4} ${by - 8}Q${x + w / 2} ${by - hh * 2 - 6} ${x + w - 4} ${by - 8}` + [0.15, 0.3, 0.5, 0.7, 0.85].map((k) => `M${xy(qp(a, c, b, k))}v-7`).join(''), 'thin');
  }

  function kiteKid(x, by) { // 연 날리는 아이와 방패연
    const kx = x + 80, ky = by - 205;
    return `<circle cx="${x}" cy="${by - 30}" r="5" class="solid"/>` + pth(`M${x - 6} ${by - 24}l-3 14h18l-3 -14Z`, 'red') + pth(`M${x - 3} ${by - 10}v10M${x + 4} ${by - 10}l3 10M${x + 6} ${by - 22}l10 -10`)
      + pth(`M${x + 16} ${by - 32}Q${x + 70} ${by - 90} ${kx} ${ky + 16}`, 'thin')
      + '<g class="kite">' + pth(`M${kx - 12} ${ky - 16}h24v32h-24Z`, 'paper') + `<circle cx="${kx}" cy="${ky}" r="6" class="blue"/>` + pth(`M${kx - 12} ${ky - 16}l24 32M${kx + 12} ${ky - 16}l-24 32`, 'thin') + pth(`M${kx - 8} ${ky + 16}q-6 12 2 22M${kx + 8} ${ky + 16}q8 10 0 24`, 'thin') + '</g>';
  }

  function boat(x, y) { // 나룻배와 삿갓 쓴 사공
    return '<g class="bob">' + pth(`M${x - 34} ${y - 6}Q${x} ${y + 10} ${x + 38} ${y - 8}l-7 -1Q${x} ${y + 2} ${x - 28} ${y - 7}Z`, 'jar') + pth(`M${x + 10} ${y - 22}h8l2 16h-12Z`, 'blue') + pth(`M${x + 6} ${y - 24}l8 -9l8 9Z`, 'thatch')
      + pth(`M${x + 23} ${y - 32}L${x + 37} ${y + 14}`) + pth(`M${x - 18} ${y - 6}q4 -9 9 0q4 -9 9 0Z`, 'thatch') + '</g>' + pth(`M${x - 42} ${y + 9}h22M${x - 6} ${y + 13}h30M${x + 32} ${y + 9}h16`, 'thin');
  }

  function galdae(x, by, k = 1) { // 갈대
    let d = '', heads = '';
    for (let i = 0; i < 7; i++) {
      const dx = rnd(-12, 12) * k, hh = rnd(38, 70) * k, lean = rnd(8, 22) * k, ex = x + dx + lean, ey = by - hh;
      d += `M${n1(x + dx)} ${by}Q${n1(x + dx + lean * 0.2)} ${n1(by - hh * 0.6)} ${n1(ex)} ${n1(ey)}`;
      heads += pth(`M${n1(ex)} ${n1(ey)}q${n1(6 * k)} ${n1(-2 * k)} ${n1(10 * k)} ${n1(4 * k)}q${n1(-6 * k)} ${n1(k)} ${n1(-10 * k)} ${n1(-4 * k)}Z`, 'thatch');
    }
    return '<g class="reed">' + pth(d) + heads + '</g>';
  }

  const cloud = (x, y, len) => pth(`M${x} ${y}h${len}q9 0 9 -7q0 -6 -6 -6q-5 0 -5 5M${x + 18} ${y + 7}h${n1(len * 0.7)}q7 0 7 -5M${x - 14} ${y + 14}h${n1(len * 0.5)}`);
  const bird = (x, y) => '<g class="flap">' + pth(`M${x} ${y}q5 -6 10 -1q5 -5 10 1`) + '</g>';

  function ridge(TW, base, amp, seed, cls) { // 가로로 이어지는 산 능선
    const f = (xx) => { const u = xx / TW * Math.PI * 2; return base - amp * (0.55 * Math.sin(u * 2 + seed) + 0.3 * Math.sin(u * 5 + seed * 2.1) + 0.15 * Math.sin(u * 9 + seed * 3.7)); };
    let d = `M0 400V${n1(f(0))}`, w = '';
    for (let xx = 10; xx <= TW; xx += 10) d += `L${xx} ${n1(f(xx))}`;
    for (let xx = 25; xx < TW; xx += rnd(28, 60)) w += `M${n1(xx)} ${n1(f(xx) + 7)}l${n1(rnd(4, 9))} ${n1(rnd(10, 20))}`;
    return pth(d + 'V400Z', cls) + pth(w, 'thin');
  }

  /** 층 목록. 각 층은 가로로 이어 붙는 조각 하나(너비 tw, 높이 400)와 한 바퀴 도는 데 걸리는 시간(초). */
  function layers() {
    sr = rng(11);
    const G = 292;
    let dashes = '';
    for (let i = 0; i < 46; i++) dashes += `M${n1(rnd(0, 1560))} ${n1(rnd(324, 396))}h${n1(rnd(8, 26))}`;
    let quay = `M0 ${G}H2000M0 ${G + 8}H2000M0 ${G + 24}H2000`;
    for (let px = 8; px < 2000; px += rnd(16, 30)) quay += `M${n1(px)} ${G + 8}v16`;
    let wind = '';
    for (let i = 0; i < 10; i++) wind += `M${n1(rnd(0, 900))} ${n1(rnd(26, 262))}h${n1(rnd(30, 84))}`;
    const village = pth(`M0 ${G}H2000V${G + 24}H0Z`, 'solid') + pth(quay, 'thin')
      + sonamu(70, G, 1.15) + gamnamu(440, G, 1.25) + sonamu(1365, G, 1) + gamnamu(1952, G, 1.05)
      + hanok(110, G, 190, { plaque: '서당', lantern: true }) + choga(480, G, 120) + hanok(730, G, 230, { roofH: 40, wallH: 50, lantern: true })
      + jeongja(1190, G, 100) + hanok(1410, G, 160, { smoke: true }) + choga(1770, G, 130)
      + doldam(315, G, 100) + doldam(1585, G, 100) + jangdok(628, G, 1) + sotdae(1002, G, 96) + dari(1030, G, 130) + tap(1726, G) + kiteKid(1328, G);
    // 해·달과 빛 번짐은 같은 svg 안에 둔다: 어떤 화면비에서도 겹치고, 빛 번짐은 늘 원이다. 오른쪽 위에 맞춘다(xMaxYMin)
    const sky = '<defs><radialGradient id="lls-glow-g"><stop offset="0" style="stop-color:var(--lls-glow)"/>'
      + '<stop offset="1" style="stop-color:var(--lls-glow);stop-opacity:0"/></radialGradient></defs>'
      + '<circle cx="730" cy="68" r="80" class="glow"/><circle cx="730" cy="68" r="17" class="solid"/>';
    // 시안과 같은 순서로 만들어야 같은 그림이 나온다 (난수가 이어진다)
    const lyrs = [
      { name: 'cloud', tw: 1400, dur: 150, inner: cloud(120, 60, 90) + cloud(520, 96, 70) + cloud(900, 50, 110) + cloud(1180, 112, 60) + bird(690, 132) + bird(716, 124) + bird(744, 138) + bird(1290, 70) },
      { name: 'ridge', tw: 1200, dur: 110, inner: ridge(1200, 196, 44, 0.7, 'far') + ridge(1200, 236, 30, 2.3, 'solid') },
      { name: 'village', tw: 2000, dur: 46, inner: village },
      { name: 'river', tw: 1600, dur: 32, inner: pth(dashes, 'thin') + boat(520, 352) + pth('M1180 342q4 -5 9 -1l4 -5q4 0 3 4l3 1l-4 1q-6 6 -15 0ZM1206 349q4 -5 9 -1l4 -5q4 0 3 4l3 1l-4 1q-6 6 -15 0Z', 'gam') },
      { name: 'fore', tw: 1400, dur: 15, inner: galdae(90, 404, 1.5) + galdae(420, 404, 1.3) + jangdok(600, 402, 1.7) + galdae(830, 404, 1.6) + sotdae(1180, 402, 150) + galdae(1300, 404, 1.2) },
      { name: 'wind', tw: 1000, dur: 5, inner: pth(wind, 'wind') },
    ];
    return { sky, lyrs };
  }

  const SHAPE = /<(path|circle|text|g)[\s>]/g;
  const countShapes = (svg) => (svg.match(SHAPE) || []).length;

  function node(tag, cls) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    return n;
  }

  /** 6시 이상 18시 미만이 낮. 3D 들판(meadow-scene.js sunState)이 해 높이를 정하는 식과 같은 경계다. */
  function dayOrNight(hour) {
    let h = Number(hour);
    if (hour == null || !Number.isFinite(h)) { const d = new Date(); h = d.getHours() + d.getMinutes() / 60; }
    h = ((h % 24) + 24) % 24;
    return h >= 6 && h < 18 ? 'day' : 'night';
  }

  /** 배경 요소 하나를 만든다. 큰 카드 안, 잎과 글자 아래에 놓는다. */
  function build(time) {
    const { sky, lyrs } = layers();
    const scene = node('div', 'lls-scene');
    scene.dataset.time = time === 'night' ? 'night' : (time === 'day' ? 'day' : dayOrNight());
    scene.setAttribute('aria-hidden', 'true');
    const skyBox = node('div', 'lls-sky');
    skyBox.innerHTML = `<svg viewBox="0 0 800 400" preserveAspectRatio="xMaxYMin slice" aria-hidden="true">${sky}</svg>`;
    scene.append(skyBox);
    lyrs.forEach((l) => {
      if (l.name === 'village') scene.append(node('div', 'lls-water')); // 강물은 마을 뒤, 나룻배 앞
      const box = node('div', 'lls-lyr');
      box.dataset.layer = l.name;
      box.style.setProperty('--lls-dur', l.dur + 's');
      const svg = `<svg viewBox="0 0 ${l.tw} 400" aria-hidden="true">${l.inner}</svg>`;
      box.innerHTML = svg + svg; // 같은 조각을 두 번 이어 붙여 끊기지 않고 돈다
      scene.append(box);
    });
    scene.append(node('div', 'lls-wash')); // 실패하면 색이 바랜다 (filter 없이 덮개 하나의 투명도로)
    return scene;
  }

  window.LoginLeafScene = {
    build,
    dayOrNight,
    // 시험·측정용
    _test: {
      layers,
      stats() {
        const { sky, lyrs } = layers();
        const per = lyrs.map((l) => ({ name: l.name, shapes: countShapes(l.inner) }));
        const unique = per.reduce((a, l) => a + l.shapes, countShapes(sky));
        return { layers: lyrs.length, perLayer: per, uniqueShapes: unique, domShapes: per.reduce((a, l) => a + l.shapes * 2, countShapes(sky)) };
      },
    },
  };
})();
