'use strict';
/* 게임 관제실 '전체 게임' 콜라주 (GMCOLLAGE).
   레퍼런스: Oversight Supply 'Collage'의 느낌만 참고했다. 레퍼런스의 코드·그림·글을 가져오지 않았다. 외부 라이브러리 없음.

   세 부분:
   1) 순수 계산 — classify, groupItems, scatterLayout(씨앗 고정, 겹침 없음), linearLayout, boardSize, matches. Node 에서도 시험한다(module.exports).
   2) mount(host, items, opts) — 판(board) 하나를 transform 으로 움직이는 DOM 콜라주. 끌기 중에는 레이아웃을 계산하지 않는다.
   3) 화면 연결 — 위쪽 막대·조건·검색·아래 막대·라이트박스. 설치·담기·복사·복원은 cloud-games.js 가 내보낸 window.CloudGamesOps 를 그대로 부른다.
   색은 만들지 않는다: 모든 색은 cloud-games.css 의 --gm-* 사용자 속성이다. 테마 저장 값은 읽지도 쓰지도 않는다. */
(function (root) {
  const LABEL = { together: '함께 하는 게임', browser: '브라우저 게임', content: '문항 활동', other: '기타' };
  const ORDER = ['together', 'browser', 'content', 'other'];
  const SOURCE_LABEL = { builtin: '기본 제공', catalog: '승인 카탈로그', shared: '교사 공유', own: '' };
  const SIZES = [{ w: 132, h: 99 }, { w: 176, h: 132 }, { w: 232, h: 174 }];   // 그림 크기 3단계(4:3)
  const LABEL_BOX = { w: 270, h: 72 };
  const ART_IDS = ['alley8', 'colorful-lab', 'donut', 'drawer-sort', 'edu-road', 'eduworld-3d', 'fraction_blitz', 'pico', 'shape-clippers', 'word_match'];
  const FLIP_MS = 600, FADE_MS = 200;

  /* ------------------------------------------------------------------ 순수 계산 (Node 에서도 시험) */
  const RUNTIME_MODE = { 'bundled-engine': 'together', server: 'together', together: 'together', static: 'browser', browser: 'browser', content: 'content' };
  /* gameMode(item) 와 같은 규칙: 문항 활동 → 함께 하는 게임(bundled-engine·server) → 브라우저 게임(static) → 그 밖은 기타. */
  function modeKey(item) {
    if (typeof item === 'string') return RUNTIME_MODE[item] || 'other';
    if (!item || typeof item !== 'object') return 'other';
    if (item.content_mode) return 'content';
    if (item.mode && RUNTIME_MODE[item.mode]) return RUNTIME_MODE[item.mode];
    return RUNTIME_MODE[item.runtime_type] || 'other';
  }
  const classify = item => LABEL[modeKey(item)];
  const sourceLabel = item => SOURCE_LABEL[item && item.source] || '';

  /* 분류별 묶음. 앞 세 분류는 늘 있고(0개여도 이름이 나온다), 기타는 있을 때만. 안의 차례는 들어온 차례. */
  function groupItems(items) {
    const list = Array.isArray(items) ? items : [];
    const groups = ORDER.map(key => ({ key, name: LABEL[key], items: [] }));
    for (const item of list) groups[ORDER.indexOf(modeKey(item))].items.push(item);
    for (const group of groups) group.count = group.items.length;
    return groups.filter(group => group.key !== 'other' || group.count > 0);
  }
  /* DOM(Tab) 차례 = 정리해 보기 차례 = 분류 차례 안에서 들어온 차례. */
  const orderOf = items => groupItems(items).flatMap(group => group.items);

  function mulberry32(seed) {
    let a = seed >>> 0;
    return function () {
      a = (a + 0x6D2B79F5) >>> 0;
      let t = a;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  const seedNumber = seed => (typeof seed === 'number' ? seed : String(seed).split('').reduce((h, c) => (Math.imul(h, 31) + c.charCodeAt(0)) >>> 0, 7));

  /* 판의 크기: 게임 수에 맞춘 넓이의 3배(가로:세로 = 3:2). 휴대폰은 그림과 판을 함께 줄인다(scale). */
  function boardSize(count, scale) {
    const k = scale || 1;
    const need = Math.max(Number(count) || 0, 3) * 300 * 260 * k * k;
    const width = Math.max(Math.round(Math.sqrt(need * 3 * 1.5)), Math.round(1200 * k));
    return { width, height: Math.max(Math.round(width / 1.5), Math.round(800 * k)) };
  }
  const ANCHORS = {
    1: [[.5, .5]],
    2: [[.3, .5], [.7, .5]],
    3: [[.27, .33], [.7, .3], [.46, .74]],
    4: [[.25, .3], [.71, .28], [.3, .73], [.73, .71]],
  };
  const overlapArea = (a, b) => Math.max(0, Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x)) * Math.max(0, Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y));

  /* 흩어 보기 자리. 같은 groups·seed·size 면 늘 같은 자리. 그림끼리(와 분류 이름과) 겹치지 않게 놓는다.
     groups: [{key, items:[{key}]}] → { width, height, labels:{key:{x,y,w,h}}, items:{key:{x,y,w,h,size}}, overlap }  (overlap = 가장 크게 겹친 쌍의 겹침 넓이/작은 쪽 넓이) */
  function scatterLayout(groups, seed, size, scale) {
    const k = scale || 1;
    const sizes3 = SIZES.map(s => ({ w: Math.round(s.w * k), h: Math.round(s.h * k) }));
    const labelBox = { w: Math.round(LABEL_BOX.w * Math.max(k, .78)), h: Math.round(LABEL_BOX.h * Math.max(k, .8)) };
    const rand = mulberry32(seedNumber(seed));
    const W = size.width, H = size.height, margin = Math.round(60 * k), gap = Math.round(16 * k);
    const anchors = ANCHORS[Math.min(Math.max(groups.length, 1), 4)];
    const placed = [], labels = {}, out = {};
    groups.forEach((group, gi) => {
      const [ax, ay] = anchors[gi % anchors.length];
      const jx = (rand() - .5) * .08, jy = (rand() - .5) * .08;
      const cx = Math.min(Math.max((ax + jx) * W, margin + labelBox.w / 2), W - margin - labelBox.w / 2);
      const cy = Math.min(Math.max((ay + jy) * H, margin + labelBox.h / 2), H - margin - labelBox.h / 2);
      const box = { x: Math.round(cx - labelBox.w / 2), y: Math.round(cy - labelBox.h / 2), w: labelBox.w, h: labelBox.h };
      labels[group.key] = box; placed.push(box);
    });
    const sizes = new Map();
    for (const group of groups) for (const item of group.items) sizes.set(item.key, Math.floor(rand() * 3));      // 중요도와 상관없는 난수 크기
    const free = (box, ignoreGap) => {
      if (box.x < margin || box.y < margin || box.x + box.w > W - margin || box.y + box.h > H - margin) return false;
      const g = ignoreGap ? 0 : gap;
      for (const other of placed) {
        if (overlapArea({ x: box.x - g, y: box.y - g, w: box.w + 2 * g, h: box.h + 2 * g }, other) > 0) return false;
      }
      return true;
    };
    groups.forEach(group => {
      const label = labels[group.key], ax = label.x + label.w / 2, ay = label.y + label.h / 2;
      for (const item of group.items) {
        const index = sizes.get(item.key), s = sizes3[index];
        let angle = rand() * Math.PI * 2, box = null, last = null;
        for (let step = 0; step < 1400 && !box; step += 1) {
          const radius = (150 + step * 5 + rand() * 24) * k;
          angle += 2.399963 + (rand() - .5) * .5;                              // 황금각: 둘레에 고르게 퍼진다
          const x = Math.round(ax + Math.cos(angle) * radius * 1.35 - s.w / 2), y = Math.round(ay + Math.sin(angle) * radius - s.h / 2);
          const candidate = { x, y, w: s.w, h: s.h };
          last = candidate;
          if (free(candidate, false)) box = candidate;
        }
        if (!box) {                                                              // 판이 너무 좁다: 칸을 줄여서라도 겹치지 않는 자리를 찾는다
          for (let tries = 0; tries < 6000 && !box; tries += 1) {
            const candidate = { x: Math.round(margin + rand() * (W - 2 * margin - s.w)), y: Math.round(margin + rand() * (H - 2 * margin - s.h)), w: s.w, h: s.h };
            if (free(candidate, true)) box = candidate;
          }
        }
        box = box || last;
        placed.push(box);
        out[item.key] = { ...box, size: index };
      }
    });
    let worst = 0;
    const keys = Object.keys(out);
    for (let i = 0; i < keys.length; i += 1) {
      for (let j = i + 1; j < keys.length; j += 1) {
        const a = out[keys[i]], b = out[keys[j]];
        worst = Math.max(worst, overlapArea(a, b) / Math.min(a.w * a.h, b.w * b.h));
      }
    }
    return { width: W, height: H, labels, items: out, overlap: worst };
  }

  /* 정리해 보기 자리: 분류별 줄(너비가 모자라면 줄바꿈), 줄 위에 분류 이름. 모든 그림이 같은 크기. */
  function linearLayout(groups, width) {
    const narrow = width < 600;
    const pad = narrow ? 20 : 40, gap = narrow ? 16 : 26;
    const s = narrow ? { w: 140, h: 105 } : SIZES[1];
    const cols = Math.max(1, Math.floor((width - 2 * pad + gap) / (s.w + gap)));
    const labels = {}, items = {};
    let y = pad;
    for (const group of groups) {
      labels[group.key] = { x: pad, y, w: Math.min(LABEL_BOX.w, width - 2 * pad), h: LABEL_BOX.h };
      y += LABEL_BOX.h + 24;
      group.items.forEach((item, i) => {
        items[item.key] = { x: pad + (i % cols) * (s.w + gap), y: y + Math.floor(i / cols) * (s.h + gap), w: s.w, h: s.h, size: 1 };
      });
      const rows = Math.max(Math.ceil(group.items.length / cols), 1);
      y += rows * (s.h + gap) + 36;
    }
    return { width, height: y + 70, labels, items, cols };
  }

  /* 조건·검색에 맞는지: 출처, 학년, 과목, 플레이 방식, 내 게임만, 검색어. */
  function matches(item, criteria) {
    const c = criteria || {};
    if (c.source && c.source !== 'all' && item.source !== c.source) return false;
    if (c.grade && String(item.grade || '').trim() !== c.grade) return false;
    if (c.subject && String(item.subject || '').trim() !== c.subject) return false;
    if (c.mode && modeKey(item) !== c.mode) return false;
    if (c.mine && !item.mine) return false;
    const query = String(c.query || '').trim().toLowerCase();
    return !query || String(item.search || [item.title, item.description].join('\u0001')).toLowerCase().includes(query);
  }
  /* '12 · 분수 스피드 · 4학년 수학 · 기본 제공 · 내 게임' */
  function captionText(item, number) {
    return [String(number), item.title, [item.grade, item.subject].filter(Boolean).join(' '), sourceLabel(item), item.mine ? '내 게임' : ''].filter(Boolean).join(' · ');
  }
  const pad2 = n => String(n).padStart(2, '0');
  const clockText = date => pad2(date.getHours()) + ':' + pad2(date.getMinutes());
  const footText = count => '게임 ' + count + '개 · 끌어서 둘러보기';
  const addressView = hash => {
    const id = String(hash || '').replace(/^#/, '');
    return { operation: 'operation', explore: 'explore', all: 'explore', library: 'library', manage: 'manage' }[id] || (id === 'share' || id === 'server-submissions' ? 'manage' : 'operation');
  };

  const exported = { classify, modeKey, groupItems, orderOf, scatterLayout, linearLayout, boardSize, matches, captionText, clockText, footText, sourceLabel, addressView,
    mulberry32, overlapArea, LABEL, ORDER, SOURCE_LABEL, SIZES, ART_IDS, FLIP_MS };
  if (typeof module !== 'undefined' && module.exports) module.exports = exported;
  if (typeof document === 'undefined') return;

  /* ------------------------------------------------------------------ 콜라주 (DOM + CSS 변형, 선은 SVG 한 장) */
  const SVG_NS = 'http://www.w3.org/2000/svg';
  const el = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  };

  function mount(host, items, opts) {
    opts = opts || {};
    const reduced = Boolean(opts.reduced);
    const seed = opts.seed == null ? 20261122 : opts.seed;
    let mode = opts.mode === 'linear' ? 'linear' : 'scatter';
    let list = Array.isArray(items) ? items.slice() : [];
    let filterFn = null, destroyed = false;
    let vw = host.clientWidth || 1024, vh = host.clientHeight || 640;
    const view = { x: 0, y: 0 };
    let board = null, svg = null, info = null, matchedKeys = new Set(), lineFor = new Map();
    const els = new Map(), labelEls = new Map(), byKey = new Map();
    let viewRaf = 0, flipTimer = 0, easeTimer = 0, io = null, ro = null;
    let drag = null, suppressClick = false, hotKey = null;
    const timers = new Set();

    host.classList.add('gm-col');
    host.classList.toggle('is-reduced', reduced);
    host.dataset.mode = mode;

    /* ---- 계산: 처음·모드가 바뀔 때·조건이 바뀔 때만. 끌기 중에는 하지 않는다. */
    const scaleNow = () => (vw < 600 ? 0.7 : 1);                         // 휴대폰은 그림과 판을 함께 줄인다
    let lastScale = scaleNow();
    const groupsFor = subset => groupItems(subset).map(group => ({ key: group.key, name: group.name, count: group.count, items: group.items.map(item => ({ key: item.key })) }));
    function compute() {
      const all = list;
      const matched = filterFn ? all.filter(item => filterFn(item)) : all;
      matchedKeys = new Set(matched.map(item => item.key));
      const filtered = matched.length !== all.length;
      const fullGroups = groupsFor(all), sc = scaleNow();
      lastScale = sc;
      let full;
      if (mode === 'scatter') full = scatterLayout(fullGroups, seed, boardSize(all.length, sc), sc);
      else full = linearLayout(fullGroups, Math.max(vw, 320));
      if (!filtered) return { full, part: full, matched, filtered };
      let part;
      if (mode === 'scatter') {
        part = scatterLayout(groupsFor(matched), seed, boardSize(matched.length, sc), sc);
        const dx = Math.round((full.width - part.width) / 2), dy = Math.round((full.height - part.height) / 2);   // 맞는 게임만 판 가운데로 모인다
        const move = box => ({ ...box, x: box.x + dx, y: box.y + dy });
        part = { ...part, labels: Object.fromEntries(Object.entries(part.labels).map(([k, b]) => [k, move(b)])), items: Object.fromEntries(Object.entries(part.items).map(([k, b]) => [k, move(b)])) };
      } else part = linearLayout(groupsFor(matched), Math.max(vw, 320));
      return { full, part, matched, filtered };
    }

    /* ---- DOM: 분류 묶음(role=group) 안에 그림 버튼. 차례가 정리해 보기 차례(= Tab 차례). */
    function render() {
      for (const t of timers) clearTimeout(t);
      timers.clear();
      if (io) io.disconnect();
      host.replaceChildren();
      els.clear(); labelEls.clear(); byKey.clear();
      board = el('div', 'gm-board');
      svg = document.createElementNS(SVG_NS, 'svg');
      svg.setAttribute('class', 'gm-lines'); svg.setAttribute('aria-hidden', 'true'); svg.setAttribute('focusable', 'false');
      board.append(svg);
      let number = 0;
      for (const group of groupItems(list)) {
        const wrap = el('div', 'gm-group');
        wrap.setAttribute('role', 'group');
        wrap.setAttribute('aria-label', group.name + ' ' + group.count + '개');
        wrap.dataset.kind = group.key;
        const label = el('p', 'gm-label');
        label.tabIndex = -1;                                                // GMDOOR: 넘어간 뒤 첫 분류 이름으로 포커스가 온다
        label.append(el('span', 'gm-label-text', group.name), el('sup', 'gm-label-count', String(group.count)));
        wrap.append(label);
        labelEls.set(group.key, label);
        for (const item of group.items) {
          number += 1;
          byKey.set(item.key, { item, number });
          const button = el('button', 'gm-item');
          button.type = 'button';
          button.dataset.key = item.key;
          button.dataset.kind = group.key;
          button.setAttribute('aria-label', captionText(item, number));
          const art = el('span', 'gm-art');
          const img = document.createElement('img');
          img.alt = ''; img.decoding = 'async'; img.loading = 'lazy'; img.draggable = false;
          art.append(img);
          const tags = el('span', 'gm-tags');
          tags.setAttribute('aria-hidden', 'true');
          const source = sourceLabel(item);
          if (source) tags.append(el('span', 'gm-tag', source));
          if (item.mine) tags.append(el('span', 'gm-tag gm-tag-mine', '내 게임'));
          const cap = el('span', 'gm-cap', captionText(item, number));
          cap.setAttribute('aria-hidden', 'true');
          button.append(art, tags, cap);
          wrap.append(button);
          els.set(item.key, button);
        }
        board.append(wrap);
      }
      host.append(board);
      watchArt();
    }
    /* 그림은 가까이 왔을 때 한 번만 불러온다(크기는 미리 잡혀 있다). */
    function watchArt() {
      const load = button => {
        if (button.dataset.art) return;
        button.dataset.art = '1';
        const entry = byKey.get(button.dataset.key), img = button.querySelector('img');
        const px = Math.round(SIZES[1].w * 2);
        Promise.resolve(opts.loadArt ? opts.loadArt(entry.item, px) : null).then(src => { if (!destroyed && src) { img.src = src; } else if (!destroyed) button.dataset.noart = '1'; }).catch(() => { button.dataset.noart = '1'; });
        img.addEventListener('error', () => {
          if (button.dataset.fallback || !opts.fallbackArt) { button.dataset.noart = '1'; return; }
          button.dataset.fallback = '1';
          Promise.resolve(opts.fallbackArt(entry.item, px)).then(src => { if (!destroyed && src) img.src = src; else button.dataset.noart = '1'; }).catch(() => { button.dataset.noart = '1'; });
        });
      };
      if (typeof IntersectionObserver === 'function') {
        io = new IntersectionObserver(records => { for (const r of records) if (r.isIntersecting) { load(r.target); io.unobserve(r.target); } }, { root: host, rootMargin: '500px' });
        for (const button of els.values()) io.observe(button);
      } else for (const button of els.values()) load(button);
    }

    /* ---- 자리 적용: 쓰기만 한다(읽기 없음). */
    const lineColorClass = 'is-on';
    function apply({ animate = false, recenter = false } = {}) {
      const { full, part, filtered } = compute();
      info = { full, part, filtered };
      const flip = animate && !reduced;
      host.dataset.mode = mode;
      if (flipTimer) clearTimeout(flipTimer);
      host.classList.toggle('is-flip', flip);
      svg.classList.toggle('is-hidden', flip);
      board.style.width = full.width + 'px';
      board.style.height = full.height + 'px';
      svg.setAttribute('width', String(full.width)); svg.setAttribute('height', String(full.height));
      for (const [key, button] of els) {
        const matched = matchedKeys.has(key);
        const box = (matched ? part : full).items[key];
        if (!box) continue;
        button.style.width = box.w + 'px'; button.style.height = box.h + 'px';
        button.style.transform = 'translate3d(' + box.x + 'px,' + box.y + 'px,0)';
        button.dataset.size = String(box.size);
        button.classList.toggle('is-dim', !matched);
        button.inert = !matched;
      }
      const labelBoxes = filtered ? part.labels : full.labels;
      for (const [key, label] of labelEls) {
        const box = labelBoxes[key];
        label.hidden = !box;
        if (!box) continue;
        label.style.width = box.w + 'px';
        label.style.transform = 'translate3d(' + box.x + 'px,' + box.y + 'px,0)';
      }
      host.dataset.filtered = filtered ? '1' : '0';
      if (recenter || !board.dataset.placed) { board.dataset.placed = '1'; resetView(); } else setView(view.x, view.y, false);
      if (flip) flipTimer = setTimeout(() => { host.classList.remove('is-flip'); svg.classList.remove('is-hidden'); drawLines(); }, FLIP_MS + 40);
      else drawLines();
    }
    function drawLines() {
      if (!info) return;
      svg.replaceChildren();
      lineFor = new Map();
      const { full, part, filtered } = info;
      const labelBoxes = filtered ? part.labels : full.labels;
      for (const [key] of els) {
        if (!matchedKeys.has(key)) continue;                                   // 맞지 않는 게임은 선이 끊긴다
        const entry = byKey.get(key), box = (filtered ? part : full).items[key], label = labelBoxes[modeKey(entry.item)];
        if (!box || !label) continue;
        const line = document.createElementNS(SVG_NS, 'line');
        line.setAttribute('x1', String(Math.round(label.x + label.w / 2))); line.setAttribute('y1', String(Math.round(label.y + label.h / 2)));
        line.setAttribute('x2', String(Math.round(box.x + box.w / 2))); line.setAttribute('y2', String(Math.round(box.y + box.h / 2)));
        line.setAttribute('class', 'gm-line');
        svg.append(line);
        lineFor.set(key, line);
      }
      if (hotKey) setHot(hotKey);
    }

    /* ---- 보이는 자리(view): 판 하나의 transform 만 바꾼다. */
    const boardBox = () => (info ? info.full : { width: 0, height: 0 });
    function clampView(x, y) {
      const b = boardBox(), slackX = 90, slackBottom = 110;
      const nx = b.width <= vw ? (vw - b.width) / 2 : Math.min(Math.max(x, vw - b.width - slackX), slackX);
      const ny = b.height <= vh - slackBottom ? Math.max((vh - b.height) / 2 - 20, 12) : Math.min(Math.max(y, vh - b.height - slackBottom), 24);
      return [nx, ny];
    }
    function paintView() { viewRaf = 0; if (board) board.style.transform = 'translate3d(' + view.x + 'px,' + view.y + 'px,0)'; }
    function setView(x, y, ease) {
      const [nx, ny] = clampView(x, y);
      view.x = nx; view.y = ny;
      if (ease && !reduced) {
        board.style.transition = 'transform .3s cubic-bezier(.2,.7,.2,1)';
        clearTimeout(easeTimer);
        easeTimer = setTimeout(() => { if (board) board.style.transition = ''; }, 340);
      }
      if (!viewRaf) viewRaf = root.requestAnimationFrame(paintView);
    }
    function resetView() {
      const b = boardBox();
      if (mode === 'scatter') {
        const labels = info ? (info.filtered ? info.part : info.full).labels : {};
        const first = labels[Object.keys(labels)[0]];
        if (vw < 600 && first) setView(vw / 2 - (first.x + first.w / 2), vh * 0.3 - (first.y + first.h / 2), false);   // a phone shows a name and the pictures around it first
        else setView((vw - b.width) / 2, (vh - b.height) / 2, false);
      } else setView((vw - b.width) / 2, 16, false);
    }
    function ensureVisible(key) {
      const box = info && (matchedKeys.has(key) ? info.part : info.full).items[key];
      if (!box) return;
      const m = 40;
      const left = box.x + view.x, top = box.y + view.y;
      let x = view.x, y = view.y;
      if (left < m) x += m - left; else if (left + box.w > vw - m) x -= left + box.w - (vw - m);
      if (top < m + 8) y += m + 8 - top; else if (top + box.h > vh - 120) y -= top + box.h - (vh - 120);
      if (x !== view.x || y !== view.y) setView(x, y, true);
    }

    /* ---- 끌기·관성·휠·키보드 */
    function onDown(event) {
      if (event.pointerType === 'mouse' && event.button !== 0) return;
      if (drag) return;
      drag = { id: event.pointerId, x: event.clientX, y: event.clientY, vx: view.x, vy: view.y, moved: false, samples: [{ t: event.timeStamp, x: event.clientX, y: event.clientY }] };
    }
    function onMove(event) {
      if (!drag || event.pointerId !== drag.id) return;
      const dx = event.clientX - drag.x, dy = event.clientY - drag.y;
      if (!drag.moved) {
        if (Math.hypot(dx, dy) < 6) return;
        drag.moved = true;
        try { host.setPointerCapture(event.pointerId); } catch { /* 이미 놓아 버린 포인터 */ }
        host.classList.add('is-dragging');
        clearHot();
      }
      const [nx, ny] = clampView(drag.vx + dx, drag.vy + dy);
      view.x = nx; view.y = ny;
      if (!viewRaf) viewRaf = root.requestAnimationFrame(paintView);
      drag.samples.push({ t: event.timeStamp, x: event.clientX, y: event.clientY });
      while (drag.samples.length > 2 && event.timeStamp - drag.samples[0].t > 120) drag.samples.shift();
    }
    function onUp(event) {
      if (!drag || event.pointerId !== drag.id) return;
      const was = drag; drag = null;
      host.classList.remove('is-dragging');
      try { host.releasePointerCapture(event.pointerId); } catch { /* 놓은 포인터 */ }
      if (!was.moved) return;
      suppressClick = true;
      setTimeout(() => { suppressClick = false; }, 60);
      const first = was.samples[0], last = was.samples[was.samples.length - 1], dt = Math.max(last.t - first.t, 1);
      const vxs = (last.x - first.x) / dt, vys = (last.y - first.y) / dt;          // px/ms
      if (event.type === 'pointerup' && !reduced && dt < 160) setView(view.x + vxs * 180, view.y + vys * 180, true);   // 관성 0.3초
    }
    function onWheel(event) {
      if (event.ctrlKey) return;                                                  // 확대 제스처는 브라우저에 맡긴다
      event.preventDefault();
      setView(view.x - event.deltaX, view.y - event.deltaY, false);
    }
    function onClick(event) {
      if (suppressClick) { event.stopPropagation(); event.preventDefault(); return; }
      const button = event.target.closest && event.target.closest('.gm-item');
      if (!button || button.inert) return;
      if (opts.onOpen) opts.onOpen(byKey.get(button.dataset.key).item, button);
    }
    function setHot(key) {
      if (hotKey && hotKey !== key) { const old = els.get(hotKey), oldLine = lineFor.get(hotKey); if (old) old.classList.remove('is-hot'); if (oldLine) oldLine.classList.remove(lineColorClass); }
      hotKey = key;
      host.classList.add('is-hover');
      const button = els.get(key), line = lineFor.get(key);
      if (button) button.classList.add('is-hot');
      if (line) line.classList.add(lineColorClass);
    }
    function clearHot() {
      const was = hotKey;
      hotKey = null;
      host.classList.remove('is-hover');
      const button = was && els.get(was), line = was && lineFor.get(was);
      if (button) button.classList.remove('is-hot');
      if (line) line.classList.remove(lineColorClass);
    }
    function onOver(event) {
      if (drag && drag.moved) return;
      const button = event.target.closest && event.target.closest('.gm-item');
      if (button && !button.inert) setHot(button.dataset.key);
    }
    function onOut(event) {
      const to = event.relatedTarget;
      if (to && host.contains(to) && to.closest && to.closest('.gm-item')) return;
      if (document.activeElement && document.activeElement.closest && document.activeElement.closest('.gm-item') && host.contains(document.activeElement)) { setHot(document.activeElement.dataset.key); return; }
      clearHot();
    }
    function onFocusIn(event) {
      const button = event.target.closest && event.target.closest('.gm-item');
      if (!button) return;
      ensureVisible(button.dataset.key);
      if (button.matches(':focus-visible')) setHot(button.dataset.key);
    }
    function onFocusOut() { setTimeout(() => { if (!destroyed && !host.querySelector('.gm-item:hover')) clearHot(); }, 0); }
    function onKey(event) {
      if (event.target !== host && !(event.target.closest && event.target.closest('.gm-item'))) return;
      const step = 160;
      const move = { ArrowLeft: [step, 0], ArrowRight: [-step, 0], ArrowUp: [0, step], ArrowDown: [0, -step] }[event.key];
      if (!move || event.altKey || event.ctrlKey || event.metaKey) return;
      event.preventDefault();
      setView(view.x + move[0], view.y + move[1], true);
    }
    host.addEventListener('pointerdown', onDown);
    host.addEventListener('pointermove', onMove);
    host.addEventListener('pointerup', onUp);
    host.addEventListener('pointercancel', onUp);
    host.addEventListener('wheel', onWheel, { passive: false });
    host.addEventListener('click', onClick, true);
    host.addEventListener('pointerover', onOver);
    host.addEventListener('pointerout', onOut);
    host.addEventListener('focusin', onFocusIn);
    host.addEventListener('focusout', onFocusOut);
    host.addEventListener('keydown', onKey);
    host.addEventListener('dragstart', event => event.preventDefault());

    if (typeof ResizeObserver === 'function') {
      let first = true;
      ro = new ResizeObserver(() => {
        if (first) { first = false; return; }
        const w = host.clientWidth, h = host.clientHeight;
        if (!w || !h || (w === vw && h === vh)) return;
        const widthChanged = w !== vw;
        vw = w; vh = h;
        if ((mode === 'linear' && widthChanged) || scaleNow() !== lastScale) apply({ recenter: true }); else setView(view.x, view.y, false);
      });
      ro.observe(host);
    }

    render();
    apply({ recenter: true });

    return {
      setMode(next, { animate = true } = {}) {
        const value = next === 'linear' ? 'linear' : 'scatter';
        if (value === mode) return;
        mode = value;
        apply({ animate, recenter: true });
      },
      setFilter(fn, options) { filterFn = typeof fn === 'function' ? fn : null; apply({ animate: !(options && options.animate === false), recenter: true }); },
      update(next) { list = Array.isArray(next) ? next.slice() : []; render(); board.dataset.placed = '1'; apply({ recenter: false }); },
      /* GMDOOR: 보이는 자리를 바로 칠한다(끌기 틀의 rAF 를 기다리지 않는다). 자리를 재기 전에 쓴다. */
      flushView() { if (viewRaf) { root.cancelAnimationFrame(viewRaf); viewRaf = 0; } paintView(); },
      /* GMDOOR: 흩어 보기면 이 그림들(과 첫 분류 이름)이 화면에 가장 많이 들어오는 자리로 판을 옮긴다(판 안에서 허락하는 만큼). 같은 수면 그림들의 한가운데에 가까운 쪽.
         정리해 보기면 처음 자리로. 보이는 자리는 바로 칠한다. */
      centerOn(keys) {
        const src = info.filtered ? info.part : info.full;
        const boxes = (Array.isArray(keys) ? keys : []).map(key => (matchedKeys.has(key) ? info.part : info.full).items[key]).filter(Boolean);
        if (mode === 'scatter' && boxes.length) {
          const first = src.labels[Object.keys(src.labels)[0]];
          const all = first ? boxes.concat([first]) : boxes;
          const cx = all.reduce((sum, b) => sum + b.x + b.w / 2, 0) / all.length, cy = all.reduce((sum, b) => sum + b.y + b.h / 2, 0) / all.length;
          const inside = (b, [x, y]) => b.x + x >= 16 && b.y + y >= 16 && b.x + b.w + x <= vw - 16 && b.y + b.h + y <= vh - 96;
          let best = clampView(vw / 2 - cx, vh / 2 - cy), bestCount = all.filter(b => inside(b, best)).length, bestDist = 0;
          for (const box of all) {
            const cand = clampView(vw / 2 - (box.x + box.w / 2), vh / 2 - (box.y + box.h / 2));
            const count = all.filter(b => inside(b, cand)).length, dist = Math.hypot(cand[0] - (vw / 2 - cx), cand[1] - (vh / 2 - cy));
            if (count > bestCount || (count === bestCount && bestDist > 0 && dist < bestDist)) { best = cand; bestCount = count; bestDist = dist; }
          }
          setView(best[0], best[1], false);
        } else resetView();
        if (viewRaf) { root.cancelAnimationFrame(viewRaf); viewRaf = 0; }
        paintView();
      },
      focus(key) { const button = els.get(key); if (!button) return false; ensureVisible(key); button.focus({ preventScroll: true }); return true; },
      get mode() { return mode; },
      /* 정리해 보기 차례의 목록: 라이트박스 이전·다음, 번호. matched = 지금 조건에 맞는지 */
      ordered() { return orderOf(list).map(item => ({ item, number: byKey.get(item.key).number, matched: matchedKeys.has(item.key) })); },
      state() {
        return { mode, view: { ...view }, board: { width: boardBox().width, height: boardBox().height }, viewport: { width: vw, height: vh },
          items: Object.fromEntries([...els.keys()].map(key => [key, { ...((matchedKeys.has(key) ? info.part : info.full).items[key]), dim: !matchedKeys.has(key) }])),
          overlap: info.full.overlap == null ? null : info.full.overlap };
      },
      resize() { vw = host.clientWidth || vw; vh = host.clientHeight || vh; if (mode === 'linear' || scaleNow() !== lastScale) apply({ recenter: true }); else setView(view.x, view.y, false); },
      destroy() {
        destroyed = true;
        for (const t of timers) clearTimeout(t);
        clearTimeout(flipTimer); clearTimeout(easeTimer);
        if (viewRaf) root.cancelAnimationFrame(viewRaf);
        if (io) io.disconnect();
        if (ro) ro.disconnect();
        host.removeEventListener('pointerdown', onDown); host.removeEventListener('pointermove', onMove); host.removeEventListener('pointerup', onUp);
        host.removeEventListener('pointercancel', onUp); host.removeEventListener('wheel', onWheel); host.removeEventListener('click', onClick, true);
        host.removeEventListener('pointerover', onOver); host.removeEventListener('pointerout', onOut); host.removeEventListener('focusin', onFocusIn);
        host.removeEventListener('focusout', onFocusOut); host.removeEventListener('keydown', onKey);
        host.replaceChildren();
        host.classList.remove('gm-col', 'is-flip', 'is-dragging', 'is-hover', 'is-reduced');
      },
    };
  }

  /* ------------------------------------------------------------------ 화면 연결 */
  const $ = id => document.getElementById(id);
  const body = document.body;
  const mq = query => (root.matchMedia ? root.matchMedia(query) : { matches: false, addEventListener() {} });
  const reducedNow = () => mq('(prefers-reduced-motion: reduce)').matches;
  const phoneNow = () => mq('(max-width: 700px)').matches;

  async function boot() {
    const ops = root.CloudGamesOps, ui = root.GameConsoleUI;
    if (!ops || !ui || !$('gm-collage')) return;
    const ok = await Promise.race([ops.whenReady(), new Promise(resolve => setTimeout(() => resolve(false), 25000))]);
    if (!ok) return;

    const host = $('gm-stage'), lb = $('gm-lb');
    let collage = null, model = { items: [], className: '', total: 0 }, signature = '', dirty = true;
    let modeChoice = null, lbKey = null, lbTrigger = null, leaving = false, clockTimer = 0;
    const inCollage = () => (ui.current() === 'explore' || ui.current() === 'library') && !ui.listMode();
    const startMode = () => (modeChoice || (reducedNow() || root.__GM_CORRIDOR_OFF__ ? 'linear' : 'scatter'));

    /* ---- 게임 그림: 기본 제공 그림 → 공유 표지 → 자동 포스터(밝은 변형 — 'corridor' 변형은 복도에서만 쓴다) */
    const posters = new Map();
    async function poster(item, px) {
      const id = item.key + '|' + px;
      if (posters.has(id)) return posters.get(id);
      const job = (async () => {
        if (!root.MarketPoster) return null;
        await root.MarketPoster.fontsReady(getComputedStyle(body).fontFamily || 'sans-serif');
        const canvas = document.createElement('canvas');
        root.MarketPoster.draw(canvas, { type: 'game', title: item.title, subject: item.subject, grade_band: item.grade, hall_kind: modeKey(item) === 'other' ? 'browser' : modeKey(item) }, { theme: 'light', ratio: { w: 4, h: 3 }, width: Math.round(px / 2), dpr: 2 });
        return canvas.toDataURL('image/png');
      })();
      posters.set(id, job);
      return job;
    }
    function art(item, px) {
      if (item.cover && root.MarketCover) { try { return root.MarketCover.coverUrl('game', item.cover.shareId, item.cover); } catch { /* 표지가 없으면 포스터 */ } }
      if (item.isBuiltin && ART_IDS.includes(item.builtinId)) return '/game-art/' + encodeURIComponent(item.builtinId) + '.webp';
      return poster(item, px);
    }

    /* ---- 조건·검색 */
    const value = id => { const node = $(id); return node ? node.value : ''; };
    function criteria() {
      const search = $('gameShareSearch');
      return { source: value('game-source-filter') || 'all', grade: value('game-grade-filter'), subject: value('game-subject-filter'), mode: value('game-mode-filter'),
        mine: Boolean($('gm-mine-only') && $('gm-mine-only').checked), query: search ? search.value : '' };
    }
    const filterActive = c => Boolean(c.source !== 'all' || c.grade || c.subject || c.mode || c.mine || String(c.query).trim());
    function applyFilter(options) {
      const c = criteria();
      $('gm-cond-btn').dataset.active = filterActive(c) ? '1' : '0';
      if (!collage) return;
      collage.setFilter(item => matches(item, c), options && options.animate === false ? { animate: false } : undefined);
      updateFoot();
      const navigable = collage.ordered().filter(row => row.matched).length;
      $('gm-empty').hidden = navigable > 0;
      $('gm-empty').textContent = model.items.length ? '조건에 맞는 게임이 없습니다.' : '표시할 게임이 없습니다.';
      if (lbKey && !$('gm-lb').hidden) { const still = collage.ordered().find(row => row.item.key === lbKey && row.matched); if (!still) closeLightbox(); }
    }

    /* ---- 아래 막대 */
    function updateClock() {
      const now = new Date(), time = $('gm-clock');
      time.textContent = clockText(now);
      time.setAttribute('datetime', now.toISOString());
    }
    function updateFoot() {
      $('gm-class-name').textContent = model.className || '학급 미선택';
      const rows = collage ? collage.ordered() : [];
      const shown = rows.length ? rows.filter(row => row.matched).length : model.items.length;
      $('gm-count').textContent = footText(shown);
      const linear = (collage ? collage.mode : startMode()) === 'linear';
      const toggle = $('gm-mode');
      toggle.setAttribute('aria-checked', String(linear));
      toggle.dataset.mode = linear ? 'linear' : 'scatter';
    }
    function setMode(next, animate) {
      modeChoice = next;
      if (collage) collage.setMode(next, { animate });
      updateFoot();
    }
    $('gm-mode').addEventListener('click', () => setMode((collage ? collage.mode : startMode()) === 'linear' ? 'scatter' : 'linear', true));
    $('gm-foot-toggle').addEventListener('click', () => {
      const foot = $('gm-foot'), open = !foot.classList.contains('is-open');
      foot.classList.toggle('is-open', open);
      $('gm-foot-toggle').setAttribute('aria-expanded', String(open));
    });

    /* ---- 콜라주 올리기·새로 반영 */
    const sig = data => JSON.stringify([data.classId, data.className, data.items.map(item => [item.key, item.title, item.mine, item.inHall, item.canInstall, item.canAdd, item.canCopy, item.previousVersion, item.grade, item.subject, item.description, item.source, item.mode, !!item.cover])]);
    function sync(force) {
      if (!force && !inCollage()) { dirty = true; return; }
      const data = ops.collage();
      const next = sig(data);
      if (collage && next === signature && !dirty) { model = data; updateFoot(); return; }
      model = data; signature = next; dirty = false;
      if (!collage) {
        collage = mount(host, model.items, { mode: startMode(), reduced: reducedNow(), loadArt: art, fallbackArt: poster, onOpen: (item, button) => openLightbox(item.key, button) });
        root.__gmCollage = collage;
      } else collage.update(model.items);
      applyFilter();
      if (!$('gm-lb').hidden) renderLightbox();
    }

    /* ---- 이동: 0.2초 서서히(움직임 줄이기면 바로). 복도로 갈 때는 그 게임 앞에 선다. */
    function arrive() {
      if (reducedNow()) return;
      body.classList.add('hall-arrive');
      setTimeout(() => body.classList.remove('hall-arrive'), FADE_MS + 40);
    }
    function go(name, before, options) {
      if (leaving || ui.current() === name) { if (before) before(); return; }
      if (name === 'operation' && root.GamesDoor && root.GamesDoor.back({ origin: 'button', focusId: options && options.focusId })) return;     // GMDOOR: 문 너머 빛에서 거꾸로
      leaving = true;
      const done = () => {
        leaving = false;
        body.classList.remove('gm-leaving');
        closeLightbox(false);
        if (before) before();
        ui.activate(name, true);
        arrive();
        root.scrollTo({ top: 0, behavior: 'instant' });
      };
      if (reducedNow()) { done(); return; }
      body.classList.add('gm-leaving');
      setTimeout(done, FADE_MS);
    }
    $('gm-to-hall').addEventListener('click', () => go('operation'));
    $('gm-to-all').addEventListener('click', () => go('explore'));
    $('gm-to-manage').addEventListener('click', () => go('manage'));

    /* ---- 조건 판 */
    const condBtn = $('gm-cond-btn'), condPanel = $('gm-cond-panel');
    function setCond(open) {
      condPanel.hidden = !open;
      condBtn.setAttribute('aria-expanded', String(open));
    }
    condBtn.addEventListener('click', () => setCond(condPanel.hidden));
    document.addEventListener('pointerdown', event => { if (!condPanel.hidden && !event.target.closest('.gm-cond')) setCond(false); });
    document.addEventListener('keydown', event => { if (event.key === 'Escape' && !condPanel.hidden && $('gm-lb').hidden) { setCond(false); condBtn.focus(); } });
    for (const id of ['game-source-filter', 'game-grade-filter', 'game-subject-filter', 'game-mode-filter', 'gm-mine-only']) $(id).addEventListener('change', applyFilter);
    const searchInput = $('gameShareSearch');
    if (searchInput) searchInput.addEventListener('input', applyFilter);

    /* ---- 라이트박스 */
    const sheetButtons = () => [...lb.querySelectorAll('button:not([disabled]), a[href], input:not([disabled]), summary')].filter(node => node.offsetParent !== null);
    function navList() { return collage ? collage.ordered().filter(row => row.matched) : []; }
    function lbButton(label, onClick, className) {
      const button = el('button', 'gm-pill' + (className ? ' ' + className : ''), label);
      button.type = 'button';
      button.addEventListener('click', async () => {
        if (button.disabled) return;
        button.disabled = true;
        try { await onClick(); } catch (error) { ops.say(error && error.message ? error.message : '요청을 완료하지 못했습니다.'); } finally { button.disabled = false; }
      });
      return button;
    }
    function renderLightbox() {
      const rows = collage ? collage.ordered() : [];
      const row = rows.find(r => r.item.key === lbKey);
      if (!row) { closeLightbox(); return; }
      const item = row.item;
      $('gm-lb-num').textContent = row.number + ' / ' + rows.length;
      $('gm-lb-title').textContent = item.title;
      $('gm-lb-meta').textContent = [sourceLabel(item) || '내 게임', item.grade, item.subject].filter(Boolean).join(' · ');
      $('gm-lb-desc').textContent = item.description || '';
      const slot = $('gm-lb-art');
      if (slot.dataset.key !== item.key) {
        slot.dataset.key = item.key;
        const img = document.createElement('img');
        img.alt = ''; img.decoding = 'async';
        slot.replaceChildren(img);
        const mine = item.key;
        Promise.resolve(art(item, 960)).then(src => { if (src && slot.dataset.key === mine) img.src = src; });
        img.addEventListener('error', () => { if (img.dataset.fallback) return; img.dataset.fallback = '1'; Promise.resolve(poster(item, 960)).then(src => { if (src && slot.dataset.key === item.key) img.src = src; }); });
      }
      const actions = $('gm-lb-actions'), hadFocus = actions.contains(document.activeElement);
      actions.replaceChildren();
      if (item.canInstall) actions.append(lbButton('내 게임에 추가', () => ops.install(item.catalogId)));
      if (item.canAdd) actions.append(lbButton('이 학급에 담기', () => ops.addToLibrary(item.builtinId)));
      if (item.shareId) actions.append(lbButton('상세 보기', () => ops.openDetail(item.shareId)));
      if (item.canCopy) actions.append(lbButton('복사', () => ops.copyShare(item.shareId)));
      if (item.previousVersion && item.gameId) actions.append(lbButton('이전 버전 복원', () => ops.restore(item.gameId)));
      if (item.inHall && item.gameId) actions.append(lbButton('복도에서 보기', () => seeInHall(item.gameId), 'gm-pill-main'));
      if (hadFocus && !actions.contains(document.activeElement)) { const first = actions.querySelector('button'); (first || $('gm-lb-close')).focus({ preventScroll: true }); }
      const list = navList(), at = list.findIndex(r => r.item.key === lbKey);
      $('gm-lb-prev').disabled = at <= 0;
      $('gm-lb-next').disabled = at < 0 || at >= list.length - 1;
    }
    function openLightbox(key, trigger) {
      lbKey = key; lbTrigger = trigger || null;
      lb.hidden = false;
      for (const id of ['gm-stage', 'gm-foot', 'gm-bar']) { const node = $(id); if (node) node.inert = true; }
      body.classList.add('gm-lb-open');
      $('gm-lb-art').dataset.key = '';
      renderLightbox();
      $('gm-lb-close').focus({ preventScroll: true });
    }
    function closeLightbox(restore = true) {
      if (lb.hidden) return;
      const key = lbKey;
      lb.hidden = true; lbKey = null; lbTrigger = null;
      for (const id of ['gm-stage', 'gm-foot', 'gm-bar']) { const node = $(id); if (node) node.inert = false; }
      body.classList.remove('gm-lb-open');
      if (ops.closeDetail) ops.closeDetail();
      const target = key ? lbTriggerFor(key) : null;                     // the pictures may have been rebuilt while it was open: find it again by its key
      if (restore && target) target.focus({ preventScroll: true });
    }
    function step(delta) {
      const list = navList(), at = list.findIndex(r => r.item.key === lbKey), next = list[at + delta];
      if (!next) return;
      if (ops.closeDetail) ops.closeDetail();
      lbKey = next.item.key; lbTrigger = lbTriggerFor(next.item.key);
      renderLightbox();
    }
    const lbTriggerFor = key => host.querySelector('.gm-item[data-key="' + (root.CSS && CSS.escape ? CSS.escape(key) : key) + '"]');
    $('gm-lb-prev').addEventListener('click', () => step(-1));
    $('gm-lb-next').addEventListener('click', () => step(1));
    $('gm-lb-close').addEventListener('click', () => closeLightbox());
    lb.querySelector('[data-gm-lb-close]').addEventListener('click', () => closeLightbox());
    document.addEventListener('keydown', event => {
      if ($('gm-lb').hidden || event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey) return;
      if (document.querySelector('dialog[open]')) return;
      const typing = event.target && (/^(INPUT|TEXTAREA|SELECT)$/.test(event.target.tagName) || event.target.isContentEditable);
      if (event.key === 'Escape') { event.preventDefault(); closeLightbox(); }
      else if (!typing && event.key === 'ArrowLeft') { event.preventDefault(); step(-1); }
      else if (!typing && event.key === 'ArrowRight') { event.preventDefault(); step(1); }
      else if (event.key === 'Tab') {
        const nodes = sheetButtons();
        if (!nodes.length) return;
        const first = nodes[0], last = nodes[nodes.length - 1];
        if (!lb.contains(document.activeElement)) { event.preventDefault(); first.focus(); }
        else if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
        else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
      }
    });
    /* '복도에서 보기': #operation 으로 가서 그 게임 앞에 선다(GMHALL 의 focusById). */
    function seeInHall(gameId) {
      go('operation', () => { if (root.GameHall && root.GameHall.focusById) root.GameHall.focusById(gameId); }, { focusId: gameId });
    }

    /* ---- 상세 보기 칸: 콜라주에서는 라이트박스 안, 목록 화면에서는 공유 게임 묶음 아래 */
    function seatDetail() {
      const detail = $('share-detail'), target = ui.listMode() ? $('gm-list-detail') : $('gm-lb-detail');
      if (detail && target && detail.parentNode !== target) target.append(detail);
    }

    /* ---- 화면이 바뀜(주소·뒤로 가기·위쪽 막대) */
    function onView(name, previous) {
      seatDetail();
      const light = name !== 'operation';
      if (!light) { closeLightbox(false); setCond(false); return; }
      const bar = $('gm-bar');
      bar.dataset.view = name === 'manage' ? 'manage' : 'collage';
      $('gm-to-all').hidden = name !== 'manage';
      $('gm-to-manage').hidden = name === 'manage';
      if (name === 'explore' || name === 'library') {
        $('gm-mine-only').checked = name === 'library';
        $('panel-explore').setAttribute('aria-label', name === 'library' ? '내 게임' : '전체 게임');
        if (!doorArriving || dirty) { sync(); applyFilter(); updateFoot(); updateClock(); }          // GMDOOR: 문 너머로 넘어온 때는 미리 올려 둔 그대로(자리를 다시 잡지 않는다)
      } else { closeLightbox(false); setCond(false); }
      if (previous && previous !== name && !doorArriving) arrive();
    }
    /* ---- GMDOOR: 복도 ↔ 콜라주 넘어가기(games-door.js)가 쓰는 고리. 콜라주의 모양과 동작은 바꾸지 않는다. */
    let doorArriving = false;
    const door = {
      /* fresh: 복도 쪽에서 오는 중 — 콜라주를 미리 올려(보이지 않게) 자리를 잰다. 아니면(콜라주에서 떠나는 중) 지금 모습 그대로의 노드만 모은다. */
      nodes(fresh = true) {
        const panel = $('panel-explore'), bar = $('gm-bar');
        if (fresh) {
          panel.hidden = false; bar.hidden = false; bar.dataset.view = 'collage';
          $('gm-to-all').hidden = true; $('gm-to-manage').hidden = false;
          $('gm-mine-only').checked = false;
          panel.setAttribute('aria-label', '전체 게임');
          seatDetail();
          sync(true);
          if (!collage) { panel.hidden = true; bar.hidden = true; return null; }
          applyFilter({ animate: false });
          updateFoot(); updateClock();
        } else if (!collage) return null;
        const items = [...host.querySelectorAll('.gm-item')];
        const byKey = new Map(items.map(node => [node.dataset.key, node]));
        return {
          items, labels: [...host.querySelectorAll('.gm-label')], lines: [...host.querySelectorAll('.gm-line')], foot: $('gm-foot'), bar, collage: $('gm-collage'),
          byGame(gameId) {
            const item = model.items.find(row => row.gameId === gameId && row.inHall) || model.items.find(row => row.gameId === gameId);
            const node = item && byKey.get(item.key);
            return node ? { key: item.key, item, el: node } : null;
          },
        };
      },
      /* 흩어 보기면 복도에서 온 그림들의 한가운데가 화면 가운데에 오도록 판을 맞추고 바로 칠한다. */
      arrange(keys) { if (collage) { collage.centerOn(keys); } },
      artUrl: item => art(item, Math.round(SIZES[1].w * 2)),
      release() { $('panel-explore').hidden = true; $('gm-bar').hidden = true; },
      arriving(flag) { doorArriving = Boolean(flag); },
      closeLightbox() { closeLightbox(false); },
      focusFirst() { const label = host.querySelector('.gm-label:not([hidden])'); if (label) label.focus({ preventScroll: true }); },
      total() { return Number.isFinite(model.total) ? model.total : model.items.length; },
    };
    document.addEventListener('gameconsole:tab', event => onView(event.detail && event.detail.name, event.detail && event.detail.previous));
    window.addEventListener('popstate', () => { closeLightbox(false); });

    /* ---- 고대비·움직임 줄이기가 바뀜 */
    function relist() {
      ui.applyView(ui.current());
      seatDetail();
      if (ui.listMode() && collage) { closeLightbox(false); collage.destroy(); collage = null; root.__gmCollage = null; dirty = true; signature = ''; }   // the lists replace the collage: nothing stays built
      if (inCollage()) { sync(); applyFilter(); }
    }
    for (const query of ['(forced-colors: active)']) { const m = mq(query); if (m.addEventListener) m.addEventListener('change', relist); }
    if (typeof MutationObserver === 'function') new MutationObserver(() => { if (body.classList.contains('gm-list') !== (ui.current() !== 'operation' && ui.listMode())) relist(); }).observe(body, { attributes: true, attributeFilter: ['class'] });

    ops.onData(() => sync());
    if (body.classList.contains('gm-list') !== (ui.current() !== 'operation' && ui.listMode())) relist();   // high contrast may have been switched on while the data was loading
    updateClock();
    clockTimer = setInterval(updateClock, 15000);
    root.GamesCollageUI = { get collage() { return collage; }, get model() { return model; }, openLightbox, closeLightbox, startMode, go, door, stop() { clearInterval(clockTimer); } };
    onView(ui.current(), null);
  }
  boot();
  root.GamesCollage = exported;
  root.GamesCollage.mount = mount;
})(typeof window !== 'undefined' ? window : globalThis);
