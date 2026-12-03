'use strict';
/* 마켓플레이스 첫 화면 '인기 자료' — 장면 바깥의 HTML 층 (MKFLOOR).
   레퍼런스: Oversight Supply 'Pavement'(유료)의 느낌만 참고했다. 코드·그림·글을 가져오지 않았다.
   three.js r170 (MIT, 학생용_프로그램/vendor/three/LICENSE)는 marketplace-floor.js 가 불러온다. 이 파일은 three 를 모른다.

   맡은 일: 순위·큰 제목·정보 한 줄, 오른쪽 목차 줄, 목록 판, 집어 든 판, 대체 목록(3D 끔·움직임 줄이기), 검토자 추천 관리,
   스크롤 진행값 p 읽기, 키보드(위·아래 화살표, Enter, Esc)와 aria-live 읽기, 나뭇결 그림(drawWood).
   읽기·키보드는 이 층이 맡고 캔버스는 aria-hidden 이다. 교사 이름은 어디에도 쓰지 않는다. */
(function (root) {
  const LEAVE_MS = 5000;          // 본 메뉴로 넘어간 뒤 이 시간이 지나면 장면 그리기를 멈춘다
  const STEP_VH = 0.8;            // 포스터 사이 스크롤 길이(화면 높이의 80%)
  const KINDS = ['problem', 'game', 'class_material', 'game_content'];

  /* ------------------------------------------------------------------ 순수 계산 (Node 에서도 시험) */
  /* 주소로 어느 화면부터 열지: '#'·'#popular' 은 장면, '#all'(그 밖의 모든 해시)·?tab= 은 본 메뉴. 자료가 0개면 늘 본 메뉴. */
  function modeFor(search, hash, count) {
    if (!(count > 0)) return 'all';
    const tab = new URLSearchParams(search || '').get('tab');
    if (tab && KINDS.includes(tab)) return 'all';
    const h = String(hash || '').replace(/^#/, '');
    return h === '' || h === 'popular' ? 'scene' : 'all';
  }
  /* 들판 장면과 같은 기준: 기기 메모리 ≤2GB 또는 코어 ≤2. */
  function isLowEnd(env) {
    const mem = Number.isFinite(env && env.memory) ? env.memory : 8;
    const cores = Number.isFinite(env && env.cores) ? env.cores : 8;
    return mem <= 2 || cores <= 2;
  }
  const pad2 = n => String(n).padStart(2, '0');
  function rankText(index, count) { return pad2(index + 1) + ' / ' + pad2(count); }
  function sourceOf(item) {
    if (item && typeof item.source_label === 'string' && item.source_label) return item.source_label;
    return item && (item.source_type === 'builtin' || item.runtime === 'builtin') ? '생각쑥쑥 기본 제공' : '선생님 공유';
  }
  function teachersOf(item) {
    const t = item && item.popular && item.popular.teachers;
    return Number.isInteger(t) && t > 0 ? t : 0;
  }
  function isPick(item) { return !!(item && item.popular && item.popular.featured); }
  /* '담은 선생님 12명'(자동 순위) — 추천만 된 자료는 수가 없다. */
  function teachersText(item) { const t = teachersOf(item); return t ? '담은 선생님 ' + t + '명' : ''; }
  function liveText(index, item) { return (index + 1) + '위, ' + ((item && item.title) || '(제목 없음)'); }
  function featuredHas(list, kind, id) {
    return (list || []).some(entry => entry.kind === kind && entry.share_id === id && !entry.expired);
  }
  /* 끝나는 날짜(type="date" 값) → 그날 끝 시각(ISO). 비면 null. */
  function endsAtFrom(dateText, now) {
    if (!dateText || !/^\d{4}-\d{2}-\d{2}$/.test(dateText)) return null;
    const end = new Date(dateText + 'T23:59:59');
    if (Number.isNaN(end.getTime())) return null;
    return end.toISOString();
  }
  function dateInputValue(iso) {
    if (!iso) return '';
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return '';
    return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate());
  }
  /* 목차에서 위·아래 한 칸. */
  function moveIndex(index, delta, count) { return Math.min(Math.max(index + delta, 0), Math.max(count - 1, 0)); }

  /* ------------------------------------------------------------------ 나뭇결 (외부 사진 없이 코드로) */
  function mulberry(seed) {
    let a = seed >>> 0;
    return () => {
      a = (a + 0x6D2B79F5) >>> 0;
      let t = a;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  /* 판자 폭 약 0.18m(한 장이 3.6m 이므로 20줄), 길게 이어 깜. 판자마다 색이 조금씩 다르고 줄눈·결·노이즈·끌린 자국·테이프 자국이 있다.
     위아래·좌우로 이어 붙여도 이음이 티 나지 않게 판자는 세로로 한 바퀴 돌아 이어진다. size: 한 변 px. */
  function drawWood(canvas, size, seed) {
    const S = Math.round(size) || 1024;
    canvas.width = S; canvas.height = S;
    const g = canvas.getContext('2d');
    const rnd = mulberry(seed || 20261122);
    const k = S / 2048;
    const planks = 20, pw = S / planks;
    g.fillStyle = 'hsl(30, 40%, 36%)'; g.fillRect(0, 0, S, S);

    function board(x0, y0, len, boardSeed) {
      const r = mulberry(boardSeed);
      const hue = 30 + r() * 8, sat = 30 + r() * 13, light = 52 + r() * 9;
      g.save();
      g.beginPath(); g.rect(x0, y0, pw, len); g.clip();
      const grad = g.createLinearGradient(x0, 0, x0 + pw, 0);
      grad.addColorStop(0, 'hsl(' + hue + ',' + sat + '%,' + (light - 4) + '%)');
      grad.addColorStop(0.5, 'hsl(' + (hue + 1.5) + ',' + sat + '%,' + (light + 2) + '%)');
      grad.addColorStop(1, 'hsl(' + hue + ',' + (sat - 3) + '%,' + (light - 3) + '%)');
      g.fillStyle = grad; g.fillRect(x0, y0, pw, len);
      // 결: 판자 길이를 따라 살짝 일렁이는 가는 줄
      const lines = Math.round(10 + r() * 10);
      for (let n = 0; n < lines; n += 1) {
        const lx = x0 + r() * pw, amp = pw * (0.02 + r() * 0.05), freq = 0.004 + r() * 0.01, ph = r() * 6.28;
        const dark = r() < 0.62;
        g.strokeStyle = dark ? 'rgba(66,38,16,' + (0.05 + r() * 0.1) + ')' : 'rgba(255,226,172,' + (0.04 + r() * 0.07) + ')';
        g.lineWidth = Math.max(0.6, (0.5 + r() * 1.4) * k);
        g.beginPath();
        for (let y = y0; y <= y0 + len; y += 18 * k + 2) {
          const px = lx + Math.sin(y * freq / k + ph) * amp;
          if (y === y0) g.moveTo(px, y); else g.lineTo(px, y);
        }
        g.stroke();
      }
      // 옹이는 드물게
      if (r() < 0.06) {
        const cx = x0 + pw * (0.3 + r() * 0.4), cy = y0 + len * (0.15 + r() * 0.7), kr = pw * (0.1 + r() * 0.08);
        const rg = g.createRadialGradient(cx, cy, 1, cx, cy, kr * 2.2);
        rg.addColorStop(0, 'rgba(60,32,14,0.55)'); rg.addColorStop(0.5, 'rgba(70,40,18,0.22)'); rg.addColorStop(1, 'rgba(70,40,18,0)');
        g.fillStyle = rg;
        g.beginPath(); g.ellipse(cx, cy, kr * 0.9, kr * 2.1, 0, 0, 6.2832); g.fill();
      }
      g.restore();
      // 줄눈: 왼쪽 이음과 윗쪽 끝 이음
      g.fillStyle = 'rgba(36,20,8,0.42)'; g.fillRect(x0, y0, Math.max(1.4 * k, 1), len);
      g.fillStyle = 'rgba(255,238,200,0.07)'; g.fillRect(x0 + Math.max(1.4 * k, 1), y0, Math.max(1.2 * k, 1), len);
      g.fillStyle = 'rgba(36,20,8,0.55)'; g.fillRect(x0, y0, pw, Math.max(1.6 * k, 1));
    }
    for (let c = 0; c < planks; c += 1) {
      const x0 = c * pw;
      let y = -rnd() * S * 0.4;
      let n = 0;
      while (y < S) {
        const len = S * (0.28 + rnd() * 0.36);
        const id = c * 97 + n * 13 + 5;
        board(x0, y, len, id);
        if (y + len > S) board(x0, y - S, len, id);      // 아래로 넘친 판자는 위에도 같은 모습으로
        y += len; n += 1;
      }
    }
    // 가는 노이즈
    const dots = Math.round(S * S / 70);
    for (let n = 0; n < dots; n += 1) {
      g.fillStyle = rnd() < 0.5 ? 'rgba(40,24,10,' + (0.03 + rnd() * 0.05) + ')' : 'rgba(255,236,200,' + (0.03 + rnd() * 0.05) + ')';
      g.fillRect(rnd() * S, rnd() * S, 1, 1 + (rnd() < 0.3 ? 1 : 0));
    }
    // 의자 끌린 자국(두 줄 나란히 휜 자국)과 옅은 흠
    for (let n = 0; n < 7; n += 1) {
      const x = rnd() * S, y = rnd() * S, len = S * (0.06 + rnd() * 0.16), ang = rnd() * 6.28, bend = (rnd() - 0.5) * len * 0.6;
      const dx = Math.cos(ang), dy = Math.sin(ang), nx = -dy, ny = dx;
      for (const off of [-1, 1]) {
        g.strokeStyle = 'rgba(244,228,196,' + (0.08 + rnd() * 0.06) + ')';
        g.lineWidth = (1.6 + rnd() * 2.4) * k;
        g.lineCap = 'round';
        g.beginPath();
        g.moveTo(x + nx * off * 5 * k, y + ny * off * 5 * k);
        g.quadraticCurveTo(x + dx * len / 2 + nx * bend, y + dy * len / 2 + ny * bend, x + dx * len + nx * off * 5 * k, y + dy * len + ny * off * 5 * k);
        g.stroke();
      }
    }
    // 테이프 자국
    for (let n = 0; n < 4; n += 1) {
      g.save();
      g.translate(rnd() * S, rnd() * S); g.rotate((rnd() - 0.5) * 0.5);
      const tw = pw * (0.9 + rnd() * 0.6), th = S * 0.012;
      g.fillStyle = 'rgba(250,244,226,0.1)'; g.fillRect(0, 0, tw, th);
      g.strokeStyle = 'rgba(40,24,10,0.1)'; g.lineWidth = Math.max(k, 0.8); g.strokeRect(0, 0, tw, th);
      g.restore();
    }
    return canvas;
  }

  const exported = { modeFor, isLowEnd, rankText, sourceOf, teachersOf, isPick, teachersText, liveText, featuredHas,
    endsAtFrom, dateInputValue, moveIndex, drawWood, LEAVE_MS, STEP_VH };
  if (typeof module !== 'undefined' && module.exports) module.exports = exported;
  if (typeof document === 'undefined') return;

  /* ------------------------------------------------------------------ 브라우저 쪽 */
  const $ = id => document.getElementById(id);
  const el = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  };
  const reduced = () => Boolean(root.matchMedia && root.matchMedia('(prefers-reduced-motion: reduce)').matches);
  const isPhone = () => Boolean(root.matchMedia && root.matchMedia('(max-width: 700px)').matches);
  const isDark = () => document.documentElement.getAttribute('data-theme') === 'dark';

  /* env: marketplace.js 가 넘기는 것
       call(path, body)        로그인 세션으로 JSON 요청
       loadScene()             장면 모듈을 불러온다(marketplace.js 가 동적 import 를 쓴다)
       makeCard(item, index)   MKMAIN 포스터 카드
       coverCell(item, w, cls) 표지 칸
       actionButton(label, primary, fn)
       quickActions(item)      [{label, primary, run}] 지금 상세 판과 같은 담기·내려받기
       openDetail(item, {from}) 지금 상세 대화 상자
       kindLine(item)          '게임 · 수학 · 5학년'
       showMain()              '모든 자료 찾기'
       onCount(n)              인기 자료 수가 바뀜
       say(text)               상태 줄 */
  function create(env) {
    const section = $('popular-scene'), stage = $('scene-stage'), host = $('scene-host');
    const indexList = $('scene-index'), info = $('scene-info'), live = $('scene-live'), hint = $('scene-hint');
    const fallback = $('popular-fallback'), fallbackList = $('popular-fallback-list');
    const pickDialog = $('pick-panel'), listDialog = $('popular-list');
    const leaveMs = Number.isFinite(env.leaveMs) ? env.leaveMs : LEAVE_MS;

    let items = [];
    let current = 0;
    let progress = 0;
    let active = false;           // 인기 자료 화면이 보이는 중(본 메뉴가 아님)
    let scene = null, mounting = null, mountToken = 0, sceneFailed = false;
    let leaveTimer = 0, liveTimer = 0, scrollRaf = 0;
    let reviewer = false, featured = [];
    let usingFallback = false;
    let picking = false;
    let pickIndex = -1;
    let lastFocus = null;
    let pendingIndex = null;      // 화살표·목차로 옮기는 중인 자리(부드러운 스크롤이 끝나기 전에는 중간 값으로 지금 자료를 바꾸지 않는다)
    let pendingTimer = 0;
    let tailOn = false;           // 마지막 포스터 뒤 스크롤 칸(MKTRANS)

    /* ---- 자료 불러오기 */
    async function load() {
      let data = {};
      // 두 호출을 함께 보낸다. 추천 호출의 거절은 미리 잡아 둬서 인기 호출이 먼저 던져도 처리되지 않은 거절로 남지 않는다.
      const popularCall = env.call('/api/marketplace/popular');
      const featuredCall = env.call('/api/marketplace/featured').then(value => ({ value }), () => ({ failed: true }));
      try { data = await popularCall; } catch (error) { if (error && error.expired) throw error; data = {}; }
      items = Array.isArray(data && data.items) ? data.items.filter(item => item && item.id && item.type).slice(0, 10) : [];
      reviewer = false; featured = [];
      {   // 검토자만 추천 관리를 본다: 서버가 403 이면 칸이 없다
        const f = (await featuredCall).value;
        if (f && Array.isArray(f.items)) { reviewer = true; featured = f.items; }
      }
      if (current >= items.length) current = Math.max(items.length - 1, 0);
      env.onCount(items.length);
      return items.length;
    }

    /* ---- 글자 층 */
    function buildIndex() {
      indexList.replaceChildren();
      items.forEach((item, i) => {
        const li = el('li', 'mk-index-item');
        const button = el('button', 'mk-index-btn');
        button.type = 'button'; button.dataset.i = String(i);
        const line = el('span', 'mk-index-line'); line.setAttribute('aria-hidden', 'true');
        const text = el('span', 'mk-index-title', (i + 1) + '위 ' + (item.title || '(제목 없음)'));
        button.append(line, text);
        button.addEventListener('click', () => {
          if (i === current && lastEnter) { openPick(i); return; }
          scrollToIndex(i);
        });
        li.append(button);
        indexList.append(li);
      });
      $('popular-index-count').textContent = String(items.length);
      for (const note of document.querySelectorAll('[data-popular-count]')) note.textContent = String(items.length);
      stage.style.setProperty('--mk-count', String(items.length));
      section.style.setProperty('--mk-steps', String(Math.max(items.length - 1, 0)));
      buildSnaps();
    }
    let lastEnter = false;
    function buildSnaps() {
      for (const old of section.querySelectorAll('.mk-snap')) old.remove();
      items.forEach((item, i) => {
        const snap = el('span', 'mk-snap'); snap.setAttribute('aria-hidden', 'true');
        snap.style.top = 'calc(' + i + ' * ' + (STEP_VH * 100) + 'svh)';
        section.append(snap);
      });
      if (tailOn) {   // 스크롤 칸 끝에도 멈춤 자리를 둔다(휴대폰에서 끝까지 넘기거나 되돌아가거나)
        const end = el('span', 'mk-snap'); end.setAttribute('aria-hidden', 'true');
        end.style.top = 'calc(' + (Math.max(items.length - 1, 0) * STEP_VH * 100) + 'svh + ' + (root.MarketTransition.TAIL_VH * 100) + 'svh)';
        section.append(end);
      }
    }
    function setTail(on) {
      tailOn = on;
      if (on) section.style.setProperty('--mk-tail', (root.MarketTransition.TAIL_VH * 100) + 'svh'); else section.style.removeProperty('--mk-tail');
      buildSnaps();
    }
    function renderInfo(animate) {
      const item = items[current];
      if (!item) return;
      $('scene-rank').textContent = rankText(current, items.length);
      $('scene-title').textContent = item.title || '(제목 없음)';
      $('scene-meta-text').textContent = env.kindLine(item);
      $('scene-dot').dataset.kind = item.type;
      const note = $('scene-note');
      note.replaceChildren();
      if (isPick(item)) note.append(el('span', 'mk-pick-tag', '추천'));
      const t = teachersText(item);
      if (t) note.append(el('span', 'mk-note-text', t));
      note.hidden = !note.childNodes.length;
      $('scene-source').textContent = sourceOf(item);
      if (animate && !reduced()) {
        info.classList.remove('is-swap'); void info.offsetWidth; info.classList.add('is-swap');
      }
      for (const button of indexList.querySelectorAll('.mk-index-btn')) {
        const on = Number(button.dataset.i) === current;
        if (on) button.setAttribute('aria-current', 'true'); else button.removeAttribute('aria-current');
      }
    }
    function setCurrent(i, { announce = true } = {}) {
      const next = moveIndex(i, 0, items.length);
      if (next === current && announce === false) return;
      const changed = next !== current;
      current = next;
      if (changed) {
        renderInfo(true);
        if (announce) {
          clearTimeout(liveTimer);
          liveTimer = setTimeout(() => { live.textContent = liveText(current, items[current]); }, 120);
        }
      }
    }

    /* ---- 스크롤 진행값 p */
    function stepPx() { return Math.max(stage.clientHeight || root.innerHeight, 1) * STEP_VH; }
    function sectionTop() { return section.getBoundingClientRect().top + root.scrollY; }
    function readProgress() {
      scrollRaf = 0;
      if (!active || usingFallback) return;
      if (trans && trans.mode === 'auto') return;      // 연출이 스스로 가는 동안 스크롤은 보지 않는다
      const top = section.getBoundingClientRect().top;
      const max = Math.max(items.length - 1, 0);
      progress = Math.min(Math.max(-top / stepPx(), 0), max);
      if (scene) scene.setProgress(progress);
      if (tailOn && scene) { scrubRead(top); if (!active) return; }
      if (pendingIndex !== null) {
        if (Math.abs(progress - pendingIndex) < 0.02) { pendingIndex = null; clearTimeout(pendingTimer); }
        else return void hint.classList.toggle('is-gone', -top > 24);
      }
      setCurrent(Math.round(progress));
      hint.classList.toggle('is-gone', -top > 24);
    }
    function onScroll() { if (!scrollRaf) scrollRaf = root.requestAnimationFrame(readProgress); }
    function scrollToIndex(i) {
      const at = moveIndex(i, 0, items.length);
      const target = sectionTop() + at * stepPx();
      setCurrent(at);
      pendingIndex = at;
      clearTimeout(pendingTimer);
      pendingTimer = setTimeout(() => { pendingIndex = null; }, 1500);
      root.scrollTo({ top: target, behavior: reduced() ? 'auto' : 'smooth' });
    }

    /* ---- MKTRANS: 장면 ↔ 본 메뉴 넘어가기 (포스터 모아 쥐기 + 일어서기)
       모든 그림은 진행값 t 하나에서 나온다(marketplace-transition.js 의 transitionState). 여기서는 그 값을 3D 장면(setTransition)과
       HTML(복제 포스터·본 메뉴 떠오름·버튼 표·나뭇결)에 나눠 줄 뿐이다. 앞으로도 거꾸로도 같은 t 는 같은 그림이다.
       연출 중 다른 요청·창 크기 바뀜·탭 숨김은 끝 상태로 건너뛴 뒤 처리하고, 같은 방향 요청은 무시한다. */
    const MT = root.MarketTransition;
    const mainEl = $('all-materials'), popBtn = $('open-popular'), woodEl = $('mk-main-wood'), trLive = $('mk-tr-live');
    const WOOD_MAX = 0.22;          // 본 메뉴 위 옅은 나뭇결의 짙기(CSS 의 .is-on 과 같은 값)
    let trans = null;               // 연출 중: {dir, origin, mode: 'auto'|'scrub', t, count, aspect, progress, clone, raf, size}
    let releaseTimer = 0;
    let woodDrawn = false;

    function ensureWood() {
      if (woodDrawn || !woodEl) return;
      try {
        const small = document.createElement('canvas');
        drawWood(small, 512);
        woodEl.style.backgroundImage = 'url("' + small.toDataURL('image/jpeg', 0.6) + '")';
        woodDrawn = true;
      } catch { /* 바탕은 덤 */ }
    }
    /* 어두운 화면에서만 본 메뉴 위쪽에 옅은 나뭇결을 깐다(밝은 화면은 넘어간 뒤 0.6초에 흐려진다). */
    function syncWood() {
      if (!woodEl) return;
      const dark = isDark();
      if (dark) ensureWood();
      woodEl.classList.toggle('is-on', dark);
    }
    function barHeight() {
      const bar = document.querySelector('.mk-topbar');
      const h = bar ? bar.getBoundingClientRect().height : 0;
      if (h > 0) document.documentElement.style.setProperty('--mk-bar-h', h + 'px');
      return h > 0 ? h : 64;
    }
    document.addEventListener('thinkgrow-themechange', () => setTimeout(syncWood, 0));

    const canTransition = () => Boolean(MT && scene && items.length && !usingFallback && !sceneFailed && typeof scene.beginTransition === 'function'
      && !reduced() && !document.hidden && !root.__MK_FLOOR_OFF__);
    const rectOf = node => { const r = node.getBoundingClientRect(); return { cx: r.left + r.width / 2, cy: r.top + r.height / 2, w: r.width, h: r.height, ok: r.width > 0 && r.height > 0 }; };
    /* 버튼 위치는 시작 때와 그리는 프레임마다 다시 잰다(창이 바뀌어도 화소 단위로 맞는다).
       휴대폰은 '인기 자료' 알약이 메뉴 판 안에 있어 '메뉴' 버튼으로 들어간다. */
    function measureTargets() {
      const hostRect = host.getBoundingClientRect();
      let icon = null, viaMenu = false;
      const iconNode = popBtn.querySelector('.mk-stack-icon');
      if (iconNode) {   // 통통 튀는 크기(transform)는 빼고 잰다: 중심은 그대로이고 크기는 자기 크기(offset)
        const r = rectOf(iconNode);
        if (r.ok) icon = { cx: r.cx, cy: r.cy, w: iconNode.offsetWidth || r.w, h: iconNode.offsetHeight || r.h };
      }
      if (!icon) {
        const menu = $('open-sheet'), r = menu && rectOf(menu);
        icon = r && r.ok ? { cx: r.cx, cy: r.cy, w: 14, h: 18 } : { cx: hostRect.right - 56, cy: hostRect.top + 32, w: 14, h: 18 };
        viaMenu = true;
      }
      return { hostRect, icon, viaMenu };
    }
    function stackFor(hostRect, aspect) {
      const pos = MT.transitionState(0, 0, 0).stackPos;
      const h = Math.min(Math.max(hostRect.height * 0.36, 150), 320);
      return { cx: hostRect.left + hostRect.width * pos[0], cy: hostRect.top + hostRect.height * pos[1],
        h: Math.min(h, (hostRect.width * 0.6) / Math.max(aspect, 0.2)), aspect };
    }

    /* 본 메뉴가 떠오르는 덩어리: 0 제목, 1 검색·칩 줄, 2~ 종류별 줄(격자 보기는 한 덩어리). 줄이 다시 그려져도 프레임마다 다시 모은다. */
    function revealGroups() {
      const groups = [
        Array.from(mainEl.querySelectorAll('.mk-head-title')),
        Array.from(mainEl.querySelectorAll('.mk-search, .mk-chip-line, .mk-chosen')),
      ];
      const rows = $('row-view'), grid = $('result-grid');
      const body = rows && !rows.hidden && rows.children.length ? Array.from(rows.children).map(row => [row]) : [[grid]];
      body.forEach(nodes => groups.push(nodes));
      const last = groups[groups.length - 1];
      for (const id of ['market-status', 'popular-note']) { const node = $(id); if (node) last.push(node); }
      const more = mainEl.querySelector('.page-row');
      if (more) last.push(more);
      return groups;
    }
    function applyReveal(st) {
      revealGroups().forEach((nodes, j) => {
        const v = st.menuReveal[Math.min(j, st.menuReveal.length - 1)];
        for (const node of nodes) {
          if (!node) continue;
          if (v >= 1) { node.style.opacity = ''; node.style.transform = ''; }
          else { node.style.opacity = String(v); node.style.transform = 'translateY(' + ((1 - v) * 28).toFixed(2) + 'px)'; }
        }
      });
      mainEl.style.visibility = st.menuReveal[0] > 0 ? '' : 'hidden';
    }
    function clearReveal() {
      for (const nodes of revealGroups()) for (const node of nodes) if (node) { node.style.opacity = ''; node.style.transform = ''; }
      mainEl.style.visibility = '';
    }

    /* 진행값 t 의 한 장을 그린다. 같은 t 는 늘 같은 그림(앞뒤 같음). */
    function applyT(t) {
      if (!trans || !scene) return;
      trans.t = t;
      const st = MT.transitionState(t, trans.count, 6);
      const m = measureTargets();
      const rect = MT.pileRect(st, { stack: stackFor(m.hostRect, trans.aspect), icon: m.icon });
      scene.setTransition(st, { cx: rect.cx - m.hostRect.left, cy: rect.cy - m.hostRect.top, w: rect.w, h: rect.h });
      const clone = trans.clone;
      if (clone) {
        clone.hidden = !st.handoff;
        if (st.handoff) {
          clone.style.left = (rect.cx - rect.w / 2) + 'px'; clone.style.top = (rect.cy - rect.h / 2) + 'px';
          clone.style.width = rect.w + 'px'; clone.style.height = rect.h + 'px';
          clone.style.opacity = m.viaMenu ? String(1 - st.badge) : '';
        }
      }
      stage.style.setProperty('--mk-canvas-o', String(st.canvasOpacity));
      stage.style.setProperty('--mk-cover-o', String(st.coverOpacity));
      const ui = stage.querySelector('.mk-scene-ui');
      if (ui) ui.style.opacity = String(st.sceneUi);
      if (woodEl) woodEl.style.opacity = String(st.woodAlpha * WOOD_MAX);
      popBtn.classList.toggle('is-arriving', !st.badgeShown);
      popBtn.style.setProperty('--mk-bump', String(st.badgeScale));
      applyReveal(st);
    }

    async function cloneUrl(item) {
      if (item.cover && item.cover.w && root.MarketCover) return root.MarketCover.coverUrl(item.type, item.id, item.cover);
      if (root.MarketPoster) return root.MarketPoster.thumbUrl(Object.assign({}, item, { cover: null }), 240, { theme: 'light' });
      return '';
    }
    /* 연출 시작: 장면에 묶음 자리를 알리고, 본 메뉴를 화면에 고정한 층으로 올리고, 복제 포스터를 만든다. 아직 아무것도 그리지 않는다. */
    function trSetup(dir, origin, mode) {
      const p0 = Math.round(Math.min(Math.max(dir > 0 ? progress : current, 0), Math.max(items.length - 1, 0)));
      const bar = barHeight();
      syncWood(); ensureWood();
      if (dir < 0) {          // 본 메뉴에서 돌아온다: 장면 칸을 먼저 펴고 마지막으로 보던 자리에 세운다
        section.hidden = false; fallback.hidden = true;
        document.documentElement.classList.remove('mk-snap-on');
      }
      mainEl.style.setProperty('--mk-tr-top', (dir < 0 ? bar - root.scrollY : bar) + 'px');
      mainEl.hidden = false;
      mainEl.classList.add('mk-tr-layer');
      document.body.classList.add('mk-tr');
      progress = p0; setCurrent(p0, { announce: false });
      if (dir < 0) root.scrollTo({ top: sectionTop() + p0 * stepPx(), behavior: 'instant' });
      scene.resume();
      scene.setProgress(p0);
      const info = scene.beginTransition({ progress: p0 });
      const clone = el('div', 'mk-tr-clone'); clone.setAttribute('aria-hidden', 'true'); clone.hidden = true;
      const img = document.createElement('img'); img.alt = '';
      clone.append(img);
      document.body.append(clone);
      const item = items[p0];
      if (item) cloneUrl(item).then(url => { if (url && clone.isConnected) img.src = url; }, () => {});
      popBtn.hidden = false;
      popBtn.classList.add('is-arriving');
      trans = { dir, origin, mode, t: dir > 0 ? 0 : 1, count: info.count, aspect: info.aspect, progress: p0, clone, raf: 0, t0: 0,
        size: [root.innerWidth, root.innerHeight] };
    }
    function startAuto(dir, fromT, ms) {
      if (!trans) return;
      trans.mode = 'auto'; trans.dir = dir;
      const toT = dir > 0 ? 1 : 0;
      const total = Math.max(ms, 1);
      const run = trans;
      cancelAnimationFrame(run.raf);
      run.t0 = performance.now();
      const step = now => {
        if (trans !== run) return;
        const k = Math.min(Math.max((now - run.t0) / total, 0), 1);
        applyT(fromT + (toT - fromT) * k);
        if (k >= 1) commit(dir); else run.raf = requestAnimationFrame(step);
      };
      run.raf = requestAnimationFrame(step);
    }
    /* 연출의 임시 모양을 모두 거둔다. 복제 포스터도 여기서 지워진다(버튼의 '10' 표와 작은 묶음 아이콘은 진짜 DOM 이라 남는다). */
    function teardown(dir) {
      const run = trans;
      if (scene) { try { scene.endTransition(); } catch { /* 장면이 이미 정리됨 */ } }
      document.body.classList.remove('mk-tr');
      mainEl.classList.remove('mk-tr-layer'); mainEl.style.removeProperty('--mk-tr-top');
      clearReveal();
      stage.style.removeProperty('--mk-canvas-o'); stage.style.removeProperty('--mk-cover-o');
      const ui = stage.querySelector('.mk-scene-ui');
      if (ui) ui.style.opacity = '';
      popBtn.classList.remove('is-arriving'); popBtn.style.removeProperty('--mk-bump');
      if (run && run.clone) run.clone.remove();
      if (woodEl) {
        if (dir > 0 && !isDark() && !reduced()) {     // 밝은 화면: 나뭇결이 0.6초에 흐려진다
          woodEl.style.transition = 'opacity .6s ease'; woodEl.style.opacity = '0';
          setTimeout(() => { woodEl.style.transition = ''; woodEl.style.opacity = ''; }, 700);
        } else woodEl.style.opacity = '';
      }
    }
    /* 끝: 진짜 화면(주소·포커스·읽기 문구)으로 바꾼다. */
    function commit(dir, options = {}) {
      const run = trans;
      if (!run) return;
      cancelAnimationFrame(run.raf); clearTimeout(releaseTimer);
      if (scene) { try { applyT(dir > 0 ? 1 : 0); } catch { /* 끝 상태 한 장은 덤 */ } }
      teardown(dir);
      trans = null;
      if (dir > 0) {
        env.commitMain(Object.assign({ fromTransition: true }, options));
        clearTimeout(leaveTimer);
        if (scene) scene.pause();     // 1.0초에 캔버스를 거뒀으니 그리기도 멈춘다
        const heading = mainEl.querySelector('.mk-head h1');
        if (heading) { heading.tabIndex = -1; heading.focus({ preventScroll: true }); }
        if (trLive) trLive.textContent = '모든 자료';
      } else if (run.origin === 'scrub') {    // 못 넘기고 되돌아왔다: 그 자리로
        mainEl.hidden = true;
        env.refreshButton();
        document.documentElement.classList.add('mk-snap-on');
        root.scrollTo({ top: sectionTop() + run.progress * stepPx(), behavior: 'instant' });
        readProgress();
      } else {
        env.commitScene(Object.assign({ fromTransition: true }, options));
        const here = indexList.querySelector('.mk-index-btn[aria-current="true"]');
        if (here) here.focus({ preventScroll: true });
        if (trLive) trLive.textContent = '인기 자료, ' + liveText(current, items[current]);
      }
    }
    /* 요청: 'all' 은 장면 → 본 메뉴, 'scene' 은 본 메뉴 → 장면. 연출을 시작했거나 같은 방향이라 무시했으면 true,
       연출 없이 바로 바꿔야 하면 false. */
    function transitionTo(which) {
      const dir = which === 'all' ? 1 : -1;
      if (trans) {
        if (trans.dir === dir) {
          if (trans.mode === 'scrub') { clearTimeout(releaseTimer); startAuto(1, trans.t, (1 - trans.t) * MT.TRANSITION_MS); }
          return true;
        }
        settle();
      }
      if (!canTransition()) return false;
      if (dir > 0) {
        if (!active) return false;
        env.prepareMain();
        trSetup(1, 'button', 'auto'); applyT(0);
        startAuto(1, 0, MT.TRANSITION_MS);
      } else {
        trSetup(-1, 'back', 'auto'); applyT(1);        // 첫 프레임을 먼저 그린 뒤 시작한다(빈 화면 없음)
        const run = trans;
        requestAnimationFrame(() => { if (trans === run) startAuto(-1, 1, MT.TRANSITION_MS); });
      }
      return true;
    }
    /* 끝 상태로 건너뛴다(연출 중 다른 요청·창 크기 바뀜·탭 숨김). */
    function settle(options) { if (trans) commit(trans.dir, options); }

    /* 스크롤로 넘어가기: 마지막 포스터를 지난 칸의 스크롤 양이 t. 손을 떼면(150ms 멈춤) t≥.5 는 끝까지, 아니면 0.3초에 되돌린다. */
    function scrubRead(top) {
      const max = Math.max(items.length - 1, 0);
      const over = -top - max * stepPx();
      const t = MT.scrollT(over, MT.TAIL_VH * Math.max(stage.clientHeight || root.innerHeight, 1));
      if (t <= 0) { if (trans && trans.origin === 'scrub') { clearTimeout(releaseTimer); commit(-1); } return; }
      if (!trans) { if (!canTransition()) return; env.prepareMain(); trSetup(1, 'scrub', 'scrub'); }
      if (!trans || trans.mode !== 'scrub') return;
      if (t >= 1) { applyT(1); commit(1); return; }
      applyT(t);
      clearTimeout(releaseTimer);
      releaseTimer = setTimeout(() => {
        if (!trans || trans.mode !== 'scrub') return;
        if (MT.releaseTarget(trans.t) === 1) startAuto(1, trans.t, (1 - trans.t) * MT.TRANSITION_MS);
        else startAuto(-1, trans.t, MT.SNAP_MS);
      }, MT.RELEASE_MS);
    }
    const userInput = () => { if (trans && trans.mode === 'auto') settle(); };
    root.addEventListener('wheel', userInput, { passive: true });
    root.addEventListener('touchstart', userInput, { passive: true });
    document.addEventListener('keydown', event => { if (/^(Arrow|Page|Home$|End$| $)/.test(event.key)) userInput(); });
    document.addEventListener('visibilitychange', () => { if (document.hidden) settle(); });
    root.addEventListener('resize', () => {
      if (!trans) return;
      if (root.innerWidth !== trans.size[0] || Math.abs(root.innerHeight - trans.size[1]) >= 80) settle();
    });

    /* ---- 장면 불러오기·끄기 */
    function visibleNow() {
      return new Promise(resolve => {
        const ready = () => !document.hidden && section.offsetParent !== null;
        if (ready()) { resolve(); return; }
        const check = () => { if (ready()) { document.removeEventListener('visibilitychange', check); clearInterval(timer); resolve(); } };
        document.addEventListener('visibilitychange', check);
        const timer = setInterval(check, 300);
      });
    }
    async function posterSource(item, px) {
      if (item.cover && item.cover.w && root.MarketCover) {
        try {
          const url = root.MarketCover.coverUrl(item.type, item.id, item.cover);
          const img = new Image();
          img.decoding = 'async';
          await new Promise((resolve, reject) => { img.onload = resolve; img.onerror = reject; img.src = url; });
          const long = Math.max(img.naturalWidth, img.naturalHeight);
          if (long <= px) return img;
          const k = px / long;
          const canvas = document.createElement('canvas');
          canvas.width = Math.round(img.naturalWidth * k); canvas.height = Math.round(img.naturalHeight * k);
          canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height);
          return canvas;
        } catch { /* 표지를 못 읽으면 자동 포스터 */ }
      }
      if (!root.MarketPoster) return null;
      await root.MarketPoster.fontsReady(getComputedStyle(document.body).fontFamily || 'sans-serif');
      const canvas = document.createElement('canvas');
      const ratio = root.MarketPoster.ratio(Object.assign({}, item, { cover: null }));
      const w = Math.round(px / 2 / Math.max(ratio.h / ratio.w, 1));
      root.MarketPoster.draw(canvas, item, { width: w, dpr: 2, theme: 'light', ratio });   // 종이는 낮밤과 상관없이 같은 종이
      return canvas;
    }
    async function mountScene() {
      if (scene || mounting || sceneFailed || usingFallback || !items.length) return;
      if (reduced() || isLowEnd({ memory: navigator.deviceMemory, cores: navigator.hardwareConcurrency }) || root.__MK_FLOOR_OFF__) { showFallback(); return; }
      const token = ++mountToken;
      mounting = (async () => {
        await visibleNow();            // 첫 화면이 보일 때만 장면 모듈을 부른다
        if (token !== mountToken) return;
        const module = await env.loadScene();
        if (token !== mountToken) return;
        const made = await module.mountFloor(host, items, {
          phone: isPhone(), dark: isDark(), reducedMotion: reduced(),
          ratioOf: item => { const r = root.MarketPoster ? root.MarketPoster.ratio(item) : { w: 3, h: 4 }; return r.h / r.w; },
          loadPoster: posterSource, drawWood,
          onPick: i => openPick(i),
          onSlow: () => degrade('slow'),
        });
        if (token !== mountToken) { if (made) made.destroy(); return; }
        scene = made;
        if (root.MarketTransition && typeof made.beginTransition === 'function') setTail(true);
        host.dataset.state = 'ready';
        scene.setProgress(progress);
        if (!active) scene.pause();
      })().catch(error => {
        sceneFailed = true;
        if (token === mountToken) showFallback();
        if (root.console) console.warn('인기 자료 장면을 쓰지 못해 목록으로 보입니다.', error && error.message);
      }).finally(() => { mounting = null; });
      return mounting;
    }
    function destroyScene() {
      if (trans) settle();            // 연출 중이면 끝 상태로 건너뛰어 화면을 바로잡은 뒤 정리한다
      mountToken += 1;
      if (tailOn) setTail(false);
      if (scene) { try { scene.destroy(); } catch { /* 이미 정리됨 */ } scene = null; }
      host.replaceChildren(); host.removeAttribute('data-state'); host.style.backgroundImage = '';
    }
    function degrade() { destroyScene(); sceneFailed = true; showFallback(); }

    /* ---- 대체 목록 */
    function showFallback() {
      usingFallback = true;
      destroyScene();
      document.documentElement.classList.remove('mk-snap-on');
      section.hidden = true;
      fallback.hidden = !active;
      try {
        const small = document.createElement('canvas');
        drawWood(small, 512);
        fallback.style.setProperty('--mk-wood', 'url("' + small.toDataURL('image/jpeg', 0.6) + '")');
      } catch { /* 바탕은 덤 */ }
      fallbackList.replaceChildren();
      items.forEach((item, i) => {
        const li = el('li', 'mk-fallback-item');
        const cardNode = env.makeCard(item, i + 1);
        const wrap = cardNode.querySelector('.mk-poster-wrap');
        const meta = cardNode.querySelector('.mk-card-meta');   // 순위는 포스터 그림 밖, 정보 줄 맨 앞
        if (meta) {
          meta.prepend(el('span', 'mk-rank', pad2(i + 1)));
          if (isPick(item)) meta.append(el('span', 'mk-flag mk-flag-pick', '추천'));
        }
        void wrap;
        // 카드를 누르면 지금 상세 대화 상자 대신 같은 집어 든 판이 연출 없이 열린다
        cardNode.addEventListener('click', event => {
          if (!event.target.closest('.mk-card-btn')) return;
          event.stopImmediatePropagation(); event.preventDefault();
          openPick(i, { animate: false });
        }, true);
        li.append(cardNode);
        fallbackList.append(li);
      });
    }

    /* ---- 집어 든 판 */
    function fillPick(i) {
      const item = items[i];
      pickIndex = i;
      $('pick-heading').textContent = '인기 자료 ' + (i + 1) + '위';
      const body = $('pick-body');
      const layout = el('div', 'mk-pick-grid');
      const figure = el('div', 'mk-pick-figure');
      figure.append(env.coverCell(item, 360, 'mk-pick-poster'));
      const infoBox = el('div', 'mk-pick-info');
      const kicker = el('p', 'mk-pick-kicker');
      const dot = el('span', 'mk-dot'); dot.dataset.kind = item.type; dot.setAttribute('aria-hidden', 'true');
      kicker.append(dot, document.createTextNode(env.kindLine(item)));
      infoBox.append(kicker, el('h3', 'mk-pick-title', item.title || '(제목 없음)'));
      if (item.description) infoBox.append(el('p', 'mk-pick-desc', item.description));
      const spec = el('dl', 'mk-spec');
      const rows = [['종류', env.kindLabel(item)], ['교과', item.subject], ['학년', item.grade_band],
        ['담은 선생님', teachersOf(item) ? teachersOf(item) + '명' : ''], ['구분', isPick(item) ? '추천' : ''], ['출처', sourceOf(item)]];
      for (const [key, value] of rows) {
        if (!value) continue;
        spec.append(el('dt', '', key), el('dd', '', String(value)));
      }
      infoBox.append(spec);
      const actions = el('div', 'dialog-actions');
      actions.append(env.actionButton('자세히 보기', false, async () => { env.openDetail(item, {}); }));
      for (const action of env.quickActions(item)) actions.append(env.actionButton(action.label, !!action.primary, action.run));
      const star = featuredButton(item);
      if (star) actions.append(star);
      infoBox.append(actions);
      layout.append(figure, infoBox);
      body.replaceChildren(layout);
      const next = items[i + 1];
      const nextWrap = $('pick-next-wrap');
      nextWrap.hidden = !next;
      $('pick-next').textContent = next ? '다음 인기 자료: ' + (next.title || '(제목 없음)') : '';
      pickDialog.scrollTop = 0; body.scrollTop = 0;
    }
    async function openPick(i, { animate = true } = {}) {
      if (picking || pickDialog.open || !items[i]) return;
      picking = true;
      lastFocus = document.activeElement;
      try {
        if (scene && animate) {   // 0.5초 연출(탭이 숨어 그리기가 멈춰도 오래 붙잡히지 않게 상한을 둔다)
          try { await Promise.race([scene.pickUp(i), new Promise(resolve => setTimeout(resolve, 900))]); } catch { /* 연출은 덤 */ }
        }
        fillPick(i);
        pickDialog.showModal();
        if (scene) scene.setHeldVisible(false);
        $('pick-close').focus();
      } finally { picking = false; }
    }
    function closedPick() {
      pickIndex = -1;
      if (scene) scene.setHeldVisible(true), scene.putDown();
    }
    pickDialog.addEventListener('close', closedPick);
    pickDialog.addEventListener('click', event => { if (event.target === pickDialog) pickDialog.close(); });
    $('pick-close').addEventListener('click', () => pickDialog.close());
    $('pick-next').addEventListener('click', () => {
      const j = pickIndex + 1;
      if (!items[j]) return;
      pickDialog.close();
      if (usingFallback) { openPick(j, { animate: false }); return; }
      root.scrollTo({ top: sectionTop() + j * stepPx(), behavior: 'auto' });
      progress = j; setCurrent(j);
      if (scene) scene.setProgress(j);
      setTimeout(() => openPick(j), 60);
    });

    /* ---- 검토자 추천 */
    async function reloadAfterChange() {
      await load();
      if (!items.length) { env.showMain({ replace: true }); return; }
      buildIndex(); renderInfo(false);
      if (usingFallback) showFallback();
      else if (scene) { destroyScene(); sceneFailed = false; mountScene(); }
      if (listDialog.open) renderList();
    }
    async function saveFeatured(body) { await env.call('/api/marketplace/featured/save', body); }
    function featuredButton(item) {
      if (!reviewer) return null;
      const on = featuredHas(featured, item.type, item.id);
      return env.actionButton(on ? '추천에서 빼기' : '추천에 넣기', false, async () => {
        if (on) await env.call('/api/marketplace/featured/remove', { kind: item.type, share_id: item.id });
        else await saveFeatured({ kind: item.type, share_id: item.id });
        env.say(on ? '추천에서 뺐습니다.' : '추천에 넣었습니다.');
        await reloadAfterChange();
        if (pickDialog.open && items[pickIndex]) fillPick(Math.min(pickIndex, items.length - 1));
        if (env.refreshDetail) await env.refreshDetail(item);
      });
    }

    /* ---- 목록 판 */
    function renderList() {
      const list = $('popular-list-items');
      list.replaceChildren();
      items.forEach((item, i) => {
        const li = el('li', 'mk-scenelist-item');
        const button = el('button', 'mk-scenelist-row'); button.type = 'button';
        const dot = el('span', 'mk-dot'); dot.dataset.kind = item.type; dot.setAttribute('aria-hidden', 'true');
        const texts = el('span', 'mk-scenelist-text');
        texts.append(el('span', 'mk-scenelist-title', item.title || '(제목 없음)'),
          el('span', 'mk-scenelist-sub', [env.kindLine(item), sourceOf(item)].join(' · ') + (isPick(item) ? ' · 추천' : '')));
        button.append(el('span', 'mk-scenelist-rank', pad2(i + 1)), dot, texts);
        button.addEventListener('click', () => {
          listDialog.close();
          if (usingFallback) { openPick(i, { animate: false }); return; }
          scrollToIndex(i);
        });
        li.append(button);
        list.append(li);
      });
      renderManage();
    }
    function renderManage() {
      const box = $('recommend-manage');
      box.hidden = !reviewer;
      const list = $('recommend-list');
      list.replaceChildren();
      if (!reviewer) return;
      $('recommend-empty').hidden = featured.length > 0;
      featured.slice().sort((a, b) => a.order - b.order).forEach((entry, at, all) => {
        const li = el('li', 'mk-rec-row');
        li.dataset.kind = entry.kind; li.dataset.id = entry.share_id;
        li.append(el('span', 'mk-rec-title', (entry.title || '(제목 없음)') + (entry.expired ? ' · 끝남' : entry.visible === false ? ' · 보이지 않음' : '')));
        const controls = el('span', 'mk-rec-controls');
        const up = el('button', 'mk-pill', '위로'), down = el('button', 'mk-pill', '아래로'), remove = el('button', 'mk-pill', '빼기');
        up.type = down.type = remove.type = 'button';
        up.setAttribute('aria-label', (entry.title || '자료') + ' 추천 순서 위로');
        down.setAttribute('aria-label', (entry.title || '자료') + ' 추천 순서 아래로');
        remove.setAttribute('aria-label', (entry.title || '자료') + ' 추천에서 빼기');
        up.disabled = at === 0; down.disabled = at === all.length - 1;
        const swap = delta => async () => {
          const order = all.slice();
          const other = at + delta;
          [order[at], order[other]] = [order[other], order[at]];
          for (const [position, row] of order.entries()) {
            if (row.order !== position) await saveFeatured({ kind: row.kind, share_id: row.share_id, order: position });
          }
          await reloadAfterChange();
        };
        up.addEventListener('click', () => guard(swap(-1)));
        down.addEventListener('click', () => guard(swap(1)));
        remove.addEventListener('click', () => guard(async () => {
          await env.call('/api/marketplace/featured/remove', { kind: entry.kind, share_id: entry.share_id });
          await reloadAfterChange();
        }));
        const label = el('label', 'mk-rec-date', '끝나는 날짜 ');
        const date = document.createElement('input');
        date.type = 'date'; date.value = dateInputValue(entry.ends_at);
        date.setAttribute('aria-label', (entry.title || '자료') + ' 추천 끝나는 날짜');
        date.addEventListener('change', () => guard(async () => {
          await saveFeatured({ kind: entry.kind, share_id: entry.share_id, ends_at: endsAtFrom(date.value) });
          await reloadAfterChange();
        }));
        label.append(date);
        controls.append(up, down, label, remove);
        li.append(controls);
        list.append(li);
      });
    }
    async function guard(fn) {
      try { await fn(); } catch (error) { if (env.fail) env.fail(error); }
    }
    $('open-popular-index').addEventListener('click', () => { renderList(); if (!listDialog.open) listDialog.showModal(); });
    $('popular-list-close').addEventListener('click', () => listDialog.close());
    listDialog.addEventListener('click', event => { if (event.target === listDialog) listDialog.close(); });
    $('open-all').addEventListener('click', () => env.showMain());
    $('open-all-fallback').addEventListener('click', () => env.showMain());

    /* ---- 키보드 */
    function typing(target) {
      return target && (/^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName) || target.isContentEditable);
    }
    document.addEventListener('keydown', event => {
      if (!active || usingFallback || event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey) return;
      if (document.querySelector('dialog[open]') || typing(event.target)) return;
      if (event.target.closest && event.target.closest('.mk-menu, .mk-topbar')) return;
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        scrollToIndex(moveIndex(current, event.key === 'ArrowDown' ? 1 : -1, items.length));
      } else if (event.key === 'Enter') {
        const onIndex = event.target.closest && event.target.closest('.mk-index-btn');
        if (onIndex) { lastEnter = true; setTimeout(() => { lastEnter = false; }, 0); return; }   // 누른 칸이 지금 것이면 click 이 집어 든다
        if (event.target.closest && event.target.closest('button, a')) return;
        event.preventDefault();
        openPick(current);
      }
    });
    const takeOver = () => { pendingIndex = null; };      // 손으로 스크롤하면 그 자리가 이긴다
    root.addEventListener('wheel', takeOver, { passive: true });
    root.addEventListener('touchstart', takeOver, { passive: true });
    root.addEventListener('scroll', onScroll, { passive: true });
    root.addEventListener('resize', onScroll, { passive: true });
    root.addEventListener('resize', () => { if (!trans) barHeight(); }, { passive: true });
    if (root.matchMedia) {
      const mq = root.matchMedia('(prefers-reduced-motion: reduce)');
      const onChange = () => { if (mq.matches && scene) degrade(); };
      if (mq.addEventListener) mq.addEventListener('change', onChange);
    }

    /* ---- 보이기·떠나기 */
    function setActive(on, options) {
      active = !!on;
      clearTimeout(leaveTimer);
      if (active) {
        if (usingFallback) { section.hidden = true; fallback.hidden = false; if (options && options.restore) root.scrollTo(0, 0); return; }
        section.hidden = false; fallback.hidden = true;
        document.documentElement.classList.add('mk-snap-on');
        if (options && options.restore) root.scrollTo({ top: sectionTop() + progress * stepPx(), behavior: 'instant' });   // the page has a smooth scroll; the place must be there before the progress is read
        if (scene) scene.resume();
        mountScene();
        readProgress();
      } else {
        section.hidden = true; fallback.hidden = true;
        document.documentElement.classList.remove('mk-snap-on');
        if (pickDialog.open) pickDialog.close();
        if (listDialog.open) listDialog.close();
        // 본 메뉴로 넘어간 뒤 5초가 지나면 그리기를 멈춘다(그 사이 돌아오면 그대로)
        if (scene) leaveTimer = setTimeout(() => { if (!active && scene) scene.pause(); }, leaveMs);
      }
    }
    function start() {
      buildIndex(); renderInfo(false);
      live.textContent = '';
      barHeight(); syncWood();
    }
    return {
      load, start, setActive,
      get items() { return items; },
      get count() { return items.length; },
      get isReviewer() { return reviewer; },
      get usingFallback() { return usingFallback; },
      get scene() { return scene; },
      get currentIndex() { return current; },
      featuredButton,
      featuredHas: (kind, id) => featuredHas(featured, kind, id),
      neighbor(detail) {
        const at = items.findIndex(item => item.type === detail.type && item.id === detail.id);
        return at >= 0 && at + 1 < items.length ? items[at + 1] : null;
      },
      openPick,
      mountNow: () => mountScene(),
      transitionTo, settle,
      get transitioning() { return !!trans; },
      get direction() { return trans ? (trans.dir > 0 ? 'all' : 'scene') : null; },
    };
  }

  root.MarketPopular = Object.assign({ create }, exported);
})(typeof window !== 'undefined' ? window : globalThis);
