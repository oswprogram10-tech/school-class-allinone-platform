'use strict';
// EXHIBIT: the exhibition-picking wheel. It only touches DOM and transforms; it never calls the server.
//   window.TGExhibitionWheel.mount(el, items, {onEnter, onChange, reducedMotion, centerLabel, progress,
//                                               coverUrl, renderExtras, statusLabels})
//     -> {setItems, focus, destroy, getProgress, setProgress}
// The movement is written from the card's own formulas (one `progress` value from 0 to n):
//   N = clamp(progress, 0, 1)      how far the ring has unfolded into the vertical drum
//   O = max(0, progress - 1)       which exhibition is in front
// Nothing here is copied from another wheel implementation.
(() => {
  const root = typeof window !== 'undefined' ? window : globalThis;

  const clamp = (value, low, high) => Math.min(high, Math.max(low, value));
  const lerp = (from, to, amount) => from + (to - from) * amount;
  const FOLLOW = 0.12;          // share of the remaining distance covered per frame
  const STOP_AT = 0.0005;       // closer than this and the loop stops
  const WHEEL_DIVISOR = 900;
  const DRAG_DIVISOR = 420;
  const CLICK_SLOP = 6;
  const SNAP_AFTER_MS = 140;
  const STEP_DEGREES = 40;
  const NARROW = 600;
  const ASPECT = 1.45;

  const STATUS_LABELS = {draft: '준비 중', open: '진행 중', closed: '끝남', archived: '보관됨'};
  const THEMES = {violet: '#7c5cd6', pink: '#d6558f', coral: '#e0693f', green: '#2f9e6a', blue: '#3a78d8',
    amber: '#c98a12', teal: '#1f9a99', gray: '#7d8882'};

  // ----------------------------------------------------------------- pure math (exported for tests)
  const bowOf = (angle, bowR) => -bowR * (1 - Math.cos(angle));

  /** Sizes from the stage box. `count` is the number of exhibitions (for the ring card scale). */
  function layout(width, height, count) {
    const n = Math.max(1, count | 0);
    const narrow = width < NARROW;
    const cardW = narrow ? width * 0.6 : Math.min(height * 0.38 * ASPECT, width * 0.34);
    const cardH = cardW / ASPECT;
    const scaleFor = radius => clamp((2 * Math.PI * radius / n) * 0.82 / cardW, 0.16, 1);
    let ringR = cardH * 1.02;
    let ringScale = scaleFor(ringR);
    if (narrow) {
      // The whole circle (radius plus half a shrunken card) has to stay inside the width, 16px each side.
      const room = () => width / 2 - 16 - (ringScale * cardW) / 2;
      ringR = Math.max(20, Math.min(ringR, room()));
      ringScale = scaleFor(ringR);
      ringR = Math.max(20, Math.min(ringR, room()));
      ringScale = scaleFor(ringR);
    }
    return {cardW, cardH, ringR, drumR: cardH * 2.22, bowR: cardH * 1.82, perspective: cardH * 2.7, ringScale, narrow};
  }

  /** Per-card values for one frame. `progress` is the single state value, `index` the card, `count` the total. */
  function frame(progress, index, count, dims) {
    const N = clamp(progress, 0, 1);
    const O = Math.max(0, progress - 1);
    const k = index - O;
    const angle = (k * STEP_DEGREES * Math.PI) / 180;
    const hidden = N > 0.5 && Math.abs(k) > 1.6;
    return {
      N, O, k, hidden,
      zIndex: Math.round(100 - Math.abs(k) * 2),
      transform: `translateX(${(N * bowOf(angle, dims.bowR)).toFixed(2)}px) rotateZ(${((1 - N) * k * 360 / count).toFixed(3)}deg) `
        + `translateY(${(-(1 - N) * dims.ringR).toFixed(2)}px) rotateX(${(N * k * STEP_DEGREES).toFixed(3)}deg) `
        + `translateZ(${(N * dims.drumR).toFixed(2)}px)`,
      inner: `scale(${lerp(dims.ringScale, 1, N).toFixed(4)})`,
      plate: `translateZ(${(-N * dims.drumR).toFixed(2)}px)`,
      centerOpacity: 1 - N,
      labelOpacity: N,
      tocOpacity: clamp((N - 0.5) * 2, 0, 1)
    };
  }

  // ----------------------------------------------------------------- styles
  const CSS = `
    .tgx-root,.tgx-stage,.tgx-btn,.tgx-card,.tgx-card-inner,.tgx-label,.tgx-toc,.tgx-toc button,.tgx-list button,.tgx-badge,.tgx-view{box-sizing:border-box}
    .tgx-root{position:relative;display:grid;gap:8px;color:var(--tg-text);font-family:var(--tg-font,inherit);min-width:0}
    .tgx-bar{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
    .tgx-btn{min-height:38px;padding:8px 16px;border:1px solid var(--tg-line);border-radius:999px;background:var(--tg-surface);color:var(--tg-text);font:inherit;font-weight:650;cursor:pointer}
    .tgx-btn:focus-visible,.tgx-stage:focus-visible,.tgx-toc button:focus-visible,.tgx-list button:focus-visible{outline:2px solid var(--tg-focus,#1f6feb);outline-offset:2px}
    .tgx-btn[disabled]{opacity:.5;cursor:default}
    .tgx-count{font-size:13px;color:var(--tg-text-muted)}
    .tgx-view{position:relative;min-width:0}
    .tgx-stage{position:relative;width:100%;overflow:hidden;perspective:var(--tgx-perspective,800px);perspective-origin:50% 50%;touch-action:pan-x;user-select:none;-webkit-user-select:none;background:var(--tg-surface);border:1px solid var(--tg-line);border-radius:var(--tg-radius,16px)}
    .tgx-plate{position:absolute;inset:0;transform-style:preserve-3d;will-change:transform}
    .tgx-card{position:absolute;left:50%;top:50%;padding:0;border:0;background:none;cursor:pointer;will-change:transform,opacity;transition:opacity .2s;backface-visibility:visible;font:inherit;color:inherit;text-align:left}
    .tgx-card-inner{width:100%;height:100%;border-radius:12px;overflow:hidden;border:.5px solid var(--tg-line-strong,#7d8882);box-shadow:0 1px 3px color-mix(in srgb,var(--tg-text) 10%,transparent);background:var(--tgx-bg);color:var(--tgx-ink);display:grid;place-items:center;position:relative}
    .tgx-card[aria-selected="true"] .tgx-card-inner{outline:2px solid var(--tgx-ink);outline-offset:-2px}
    .tgx-card-inner img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
    .tgx-initial{font-family:"Noto Serif KR","AppleMyungjo","Batang",serif;font-size:clamp(28px,7vw,64px);font-weight:700;line-height:1}
    .tgx-tag{position:absolute;left:8px;bottom:6px;padding:2px 8px;border-radius:999px;background:color-mix(in srgb,var(--tg-surface) 88%,transparent);color:var(--tg-text);font-size:12px;font-weight:650}
    .tgx-center{position:absolute;inset:0;display:grid;place-items:center;text-align:center;pointer-events:none;font-family:"Noto Serif KR","AppleMyungjo","Batang",serif;font-size:clamp(16px,3.4vw,26px);font-weight:700;padding:0 18%;z-index:200}
    .tgx-label{position:absolute;left:24px;top:50%;transform:translateY(-50%);width:min(26%,300px);display:grid;gap:8px;z-index:200;min-width:0;overflow-wrap:anywhere}
    .tgx-label[inert]{pointer-events:none}
    .tgx-label-month{font-size:13px;color:var(--tg-text-muted);font-weight:650}
    .tgx-label-title{margin:0;font-family:"Noto Serif KR","AppleMyungjo","Batang",serif;font-size:clamp(18px,2.2vw,28px);line-height:1.25}
    .tgx-label-meta{font-size:13px;color:var(--tg-text-muted)}
    .tgx-label-actions{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
    .tgx-badge{display:inline-block;padding:2px 10px;border-radius:999px;font-size:12px;font-weight:650;border:1px solid var(--tg-line);background:var(--tg-surface-2);color:var(--tg-text-muted);justify-self:start}
    .tgx-badge[data-status="open"]{background:var(--tg-accent-soft);color:var(--tg-accent-text);border-color:transparent}
    .tgx-badge[data-status="draft"]{background:var(--tg-warning-soft);color:var(--tg-warning);border-color:transparent}
    .tgx-toc{position:absolute;right:20px;top:50%;width:min(24%,260px);max-height:80%;overflow:auto;transform:translate(0,-50%);display:grid;gap:4px;z-index:200;pointer-events:auto}
    .tgx-toc ul{list-style:none;margin:0;padding:0;display:grid;gap:2px}
    .tgx-toc button{width:100%;text-align:left;padding:6px 10px;border:0;border-radius:8px;background:none;color:var(--tg-text-muted);font:inherit;font-size:13px;cursor:pointer;overflow-wrap:anywhere}
    .tgx-toc button[aria-current="true"]{color:var(--tg-text);font-weight:800;background:var(--tg-surface-2)}
    .tgx-toc .tgx-toc-ring{color:var(--tg-accent-text);font-weight:650}
    .tgx-live{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
    .tgx-list{list-style:none;margin:0;padding:0;display:grid;gap:8px}
    .tgx-list button{width:100%;display:flex;gap:10px 14px;align-items:center;flex-wrap:wrap;text-align:left;padding:12px 14px;border:.5px solid var(--tg-line-strong,#7d8882);border-radius:12px;background:var(--tg-surface);color:var(--tg-text);font:inherit;cursor:pointer;overflow-wrap:anywhere}
    .tgx-list .tgx-chip{width:14px;height:14px;border-radius:50%;background:var(--tgx-ink);flex:none}
    .tgx-list strong{font-family:"Noto Serif KR","AppleMyungjo","Batang",serif}
    .tgx-root[data-narrow="true"] .tgx-label{position:static;transform:none;width:auto;padding:12px 4px 4px;opacity:1 !important}
    .tgx-root[data-narrow="true"] .tgx-toc{display:none}
    .tgx-root[data-narrow="true"] .tgx-view{display:grid;gap:4px}
    .tgx-root[data-narrow="true"] .tgx-stage{touch-action:pan-x}
    .tgx-root [hidden]{display:none !important}
    .tgx-theme-violet{--tgx-bg:color-mix(in srgb,#7c5cd6 16%,var(--tg-surface));--tgx-ink:color-mix(in srgb,#7c5cd6 72%,var(--tg-text))}
    .tgx-theme-pink{--tgx-bg:color-mix(in srgb,#d6558f 16%,var(--tg-surface));--tgx-ink:color-mix(in srgb,#d6558f 72%,var(--tg-text))}
    .tgx-theme-coral{--tgx-bg:color-mix(in srgb,#e0693f 16%,var(--tg-surface));--tgx-ink:color-mix(in srgb,#e0693f 72%,var(--tg-text))}
    .tgx-theme-green{--tgx-bg:color-mix(in srgb,#2f9e6a 16%,var(--tg-surface));--tgx-ink:color-mix(in srgb,#2f9e6a 72%,var(--tg-text))}
    .tgx-theme-blue{--tgx-bg:color-mix(in srgb,#3a78d8 16%,var(--tg-surface));--tgx-ink:color-mix(in srgb,#3a78d8 72%,var(--tg-text))}
    .tgx-theme-amber{--tgx-bg:color-mix(in srgb,#c98a12 16%,var(--tg-surface));--tgx-ink:color-mix(in srgb,#c98a12 72%,var(--tg-text))}
    .tgx-theme-teal{--tgx-bg:color-mix(in srgb,#1f9a99 16%,var(--tg-surface));--tgx-ink:color-mix(in srgb,#1f9a99 72%,var(--tg-text))}
    .tgx-theme-gray{--tgx-bg:var(--tg-surface-2);--tgx-ink:var(--tg-text-muted)}
  `;
  let styled = false;
  function ensureStyle() {
    if (styled || typeof document === 'undefined') return;
    styled = true;
    const style = document.createElement('style');
    style.setAttribute('data-tgx', 'wheel');
    style.textContent = CSS;
    (document.head || document.documentElement).append(style);
  }

  // ----------------------------------------------------------------- the component
  function mount(host, initialItems, options) {
    const opts = options || {};
    ensureStyle();
    let items = Array.isArray(initialItems) ? initialItems.slice() : [];
    const statusLabels = Object.assign({}, STATUS_LABELS, opts.statusLabels || {});
    const reduced = typeof opts.reducedMotion === 'boolean' ? opts.reducedMotion
      : !!(root.matchMedia && root.matchMedia('(prefers-reduced-motion: reduce)').matches);
    const uid = 'tgx' + Math.random().toString(36).slice(2, 8);

    const make = (tag, className, text) => {
      const node = document.createElement(tag);
      if (className) node.className = className;
      if (text != null) node.textContent = text;
      return node;
    };

    host.replaceChildren();
    const rootEl = make('div', 'tgx-root');
    const bar = make('div', 'tgx-bar');
    const toggle = make('button', 'tgx-btn', '목록으로 보기');
    toggle.type = 'button';
    const counter = make('span', 'tgx-count');
    bar.append(toggle, counter);
    const view = make('div', 'tgx-view');
    const stage = make('div', 'tgx-stage');
    stage.setAttribute('role', 'listbox');
    stage.setAttribute('aria-label', '전시회 고르기');
    stage.tabIndex = 0;
    const plate = make('div', 'tgx-plate');
    plate.setAttribute('role', 'presentation');
    const center = make('div', 'tgx-center', opts.centerLabel || '');
    const label = make('div', 'tgx-label');
    const toc = make('nav', 'tgx-toc');
    toc.setAttribute('aria-label', '전시회 차례');
    const live = make('div', 'tgx-live');
    live.setAttribute('aria-live', 'polite');
    stage.append(plate, center);
    view.append(stage, label, toc, live);
    const listView = make('div', 'tgx-list-view');
    listView.hidden = true;
    rootEl.append(bar, view, listView);
    host.append(rootEl);

    let cards = [];
    let tocButtons = [];
    let dims = layout(Math.max(host.clientWidth || 320, 1), 400, Math.max(items.length, 1));
    let stageH = 400;
    let cur = 0;
    let target = 0;
    let raf = 0;
    let snapTimer = 0;
    let destroyed = false;
    let showingList = false;
    let lastIndex = -1;
    let suppressClick = false;
    let drag = null;
    let narrow = false;
    let resizeObserver = null;

    const count = () => items.length;
    const minProgress = () => (count() <= 2 ? 1 : 0);
    const indexAt = progress => clamp(Math.round(Math.max(0, progress - 1)), 0, Math.max(0, count() - 1));
    const frontIndex = () => indexAt(cur);
    const clampProgress = value => clamp(value, minProgress(), count());
    const snapped = value => clampProgress(Math.round(value));
    const themeOf = item => (THEMES[item && item.theme] ? item.theme : 'violet');
    const monthOf = item => (item && item.month_label) || '';
    const statusOf = item => statusLabels[item && item.status] || '';

    function summary(item) {
      const parts = [monthOf(item), item.title].filter(Boolean).join(' ');
      return `${parts}, 작품 ${item.item_count || 0}점`;
    }

    // -- building the parts --------------------------------------------------------
    function buildCard(item, index) {
      const card = make('button', 'tgx-card tgx-theme-' + themeOf(item));
      card.type = 'button';
      card.id = `${uid}-opt-${index}`;
      card.setAttribute('role', 'option');
      card.setAttribute('aria-selected', 'false');
      card.setAttribute('aria-label', summary(item));
      card.tabIndex = -1;
      const inner = make('div', 'tgx-card-inner');
      const url = typeof opts.coverUrl === 'function' ? opts.coverUrl(item) : item.cover_url;
      if (url) {
        const image = make('img');
        image.alt = '';
        image.loading = 'lazy';
        image.decoding = 'async';
        image.src = url;
        image.onerror = () => image.remove();
        inner.append(image);
      }
      inner.append(make('span', 'tgx-initial', (item.title || '전').trim().slice(0, 1)));
      if (monthOf(item)) inner.append(make('span', 'tgx-tag', monthOf(item)));
      card.append(inner);
      card.addEventListener('click', event => {
        event.preventDefault();
        if (suppressClick) return;
        const N = clamp(cur, 0, 1);
        if (N > 0.5 && index === frontIndex() && Math.abs(index - Math.max(0, cur - 1)) < 0.5) enter(index);
        else go(index + 1);
      });
      return card;
    }

    function buildToc() {
      toc.replaceChildren();
      tocButtons = [];
      const ring = make('button', 'tgx-toc-ring', '원형으로 모아 보기');
      ring.type = 'button';
      ring.hidden = minProgress() === 1;
      ring.addEventListener('click', () => go(0));
      toc.append(ring);
      const list = make('ul');
      items.forEach((item, index) => {
        const entry = make('li');
        const button = make('button', null, [monthOf(item), item.title].filter(Boolean).join(' · '));
        button.type = 'button';
        button.addEventListener('click', () => go(index + 1));
        entry.append(button);
        list.append(entry);
        tocButtons.push(button);
      });
      toc.append(list);
    }

    function buildList() {
      listView.replaceChildren();
      const list = make('ul', 'tgx-list');
      items.forEach((item, index) => {
        const entry = make('li', 'tgx-theme-' + themeOf(item));
        const button = make('button');
        button.type = 'button';
        button.append(make('span', 'tgx-chip'));
        if (monthOf(item)) button.append(make('span', 'tgx-label-month', monthOf(item)));
        button.append(make('strong', null, item.title || ''));
        if (statusOf(item)) {
          const badge = make('span', 'tgx-badge', statusOf(item));
          badge.dataset.status = item.status || '';
          button.append(badge);
        }
        button.append(make('span', 'tgx-label-meta', `작품 ${item.item_count || 0}점`));
        button.addEventListener('click', () => enter(index));
        entry.append(button);
        list.append(entry);
      });
      listView.append(list);
    }

    let labelIndex = -2;
    function buildLabel(index) {
      if (index === labelIndex) return;
      labelIndex = index;
      label.replaceChildren();
      const item = items[index];
      if (!item) return;
      if (monthOf(item)) label.append(make('span', 'tgx-label-month', monthOf(item)));
      if (statusOf(item)) {
        const badge = make('span', 'tgx-badge', statusOf(item));
        badge.dataset.status = item.status || '';
        label.append(badge);
      }
      label.append(make('h3', 'tgx-label-title', item.title || ''));
      label.append(make('span', 'tgx-label-meta', `작품 ${item.item_count || 0}점`));
      const actions = make('div', 'tgx-label-actions');
      const enterButton = make('button', 'tgx-btn', '들어가기');
      enterButton.type = 'button';
      enterButton.addEventListener('click', () => enter(index));
      actions.append(enterButton);
      if (typeof opts.renderExtras === 'function') opts.renderExtras(item, actions);
      label.append(actions);
    }

    // -- sizing --------------------------------------------------------------------
    function measure() {
      const width = Math.max(host.clientWidth || rootEl.clientWidth || 320, 1);
      narrow = width < NARROW;
      stageH = narrow ? 340 : clamp(Math.round(width * 0.46), 420, 600);
      stage.style.height = stageH + 'px';
      // The ring has to fit the box with a little air, so the card sizes are worked out for 84% of its height.
      dims = layout(width, stageH * 0.84, Math.max(count(), 1));
      stage.style.setProperty('--tgx-perspective', dims.perspective.toFixed(1) + 'px');
      stage.style.perspective = dims.perspective.toFixed(1) + 'px';
      cards.forEach(card => {
        card.style.width = dims.cardW.toFixed(1) + 'px';
        card.style.height = dims.cardH.toFixed(1) + 'px';
        card.style.marginLeft = (-dims.cardW / 2).toFixed(1) + 'px';
        card.style.marginTop = (-dims.cardH / 2).toFixed(1) + 'px';
      });
      rootEl.dataset.narrow = narrow ? 'true' : 'false';
      render();
    }

    // -- one frame -----------------------------------------------------------------
    function render() {
      if (destroyed) return;
      const n = count();
      const first = frame(cur, 0, Math.max(n, 1), dims);
      plate.style.transform = first.plate;
      cards.forEach((card, index) => {
        const f = frame(cur, index, n, dims);
        card.style.transform = f.transform;
        card.style.zIndex = String(f.zIndex);
        card.style.opacity = f.hidden ? '0' : '1';
        card.style.pointerEvents = f.hidden ? 'none' : 'auto';
        card.firstChild.style.transform = f.inner;
        card.tabIndex = -1;
      });
      center.style.opacity = String(first.centerOpacity);
      label.style.opacity = narrow ? '1' : String(first.labelOpacity);
      const labelLive = first.N > 0.5;
      label.inert = !labelLive;
      label.setAttribute('aria-hidden', labelLive ? 'false' : 'true');
      const tocLive = first.N > 0.5;
      toc.style.opacity = String(first.tocOpacity);
      toc.style.transform = `translate(${((1 - first.tocOpacity) * 12).toFixed(2)}px,-50%)`;
      toc.style.pointerEvents = tocLive ? 'auto' : 'none';
      toc.inert = !tocLive;
      toc.setAttribute('aria-hidden', tocLive ? 'false' : 'true');
      const index = frontIndex();
      if (n) buildLabel(index);
      tocButtons.forEach((button, i) => button.setAttribute('aria-current', i === index && tocLive ? 'true' : 'false'));
      cards.forEach((card, i) => card.setAttribute('aria-selected', i === index && first.N > 0.5 ? 'true' : 'false'));
      if (n) stage.setAttribute('aria-activedescendant', `${uid}-opt-${index}`);
      counter.textContent = narrow && n ? `${index + 1} / ${n}` : '';
      counter.hidden = !(narrow && n);
      if (index !== lastIndex && n) {
        const first_ = lastIndex === -1;
        lastIndex = index;
        live.textContent = summary(items[index]);
        if (!first_ && typeof opts.onChange === 'function') opts.onChange(items[index], index);
      }
    }

    // -- the loop (stops when idle) ------------------------------------------------
    function tick() {
      raf = 0;
      if (destroyed || showingList) return;
      if (!rootEl.isConnected) { destroy(); return; }
      const diff = target - cur;
      if (Math.abs(diff) < STOP_AT) { cur = target; render(); return; }
      cur += diff * FOLLOW;
      render();
      raf = root.requestAnimationFrame(tick);
    }
    function kick() {
      if (destroyed) return;
      if (reduced) { cur = target; render(); return; }
      if (showingList || raf || (typeof document !== 'undefined' && document.hidden)) return;
      raf = root.requestAnimationFrame(tick);
    }
    const onVisibility = () => {
      if (document.hidden) { if (raf) { root.cancelAnimationFrame(raf); raf = 0; } } else kick();
    };

    // -- moving --------------------------------------------------------------------
    function go(progress) { target = clampProgress(progress); kick(); }
    function enter(index) {
      const item = items[index];
      if (item && typeof opts.onEnter === 'function') opts.onEnter(item, index);
    }
    function scheduleSnap() {
      root.clearTimeout(snapTimer);
      snapTimer = root.setTimeout(() => { target = snapped(target); kick(); }, SNAP_AFTER_MS);
    }

    stage.addEventListener('wheel', event => {
      const next = target + event.deltaY / WHEEL_DIVISOR;
      if (next < minProgress() - 1e-9 || next > count() + 1e-9) {
        // Already at an end: let the page scroll instead of trapping it.
        if ((event.deltaY < 0 && target <= minProgress()) || (event.deltaY > 0 && target >= count())) return;
      }
      event.preventDefault();
      target = clampProgress(next);
      kick();
      scheduleSnap();
    }, {passive: false});

    stage.addEventListener('pointerdown', event => {
      if (event.button != null && event.button !== 0) return;
      drag = {id: event.pointerId, y: event.clientY, start: target, moved: false};
    });
    stage.addEventListener('pointermove', event => {
      if (!drag || event.pointerId !== drag.id) return;
      const dy = event.clientY - drag.y;
      if (!drag.moved && Math.abs(dy) <= CLICK_SLOP) return;
      if (!drag.moved) {
        drag.moved = true;
        // Capture only once it is a real drag, so a plain click still reaches the card.
        try { stage.setPointerCapture(event.pointerId); } catch (_) { /* synthetic pointers */ }
      }
      target = clampProgress(drag.start + dy / DRAG_DIVISOR);
      kick();
    });
    const endDrag = event => {
      if (!drag || (event && event.pointerId !== drag.id)) return;
      const moved = drag.moved;
      drag = null;
      if (moved) {
        suppressClick = true;
        root.setTimeout(() => { suppressClick = false; }, 0);
        target = snapped(target);
        kick();
      }
    };
    stage.addEventListener('pointerup', endDrag);
    stage.addEventListener('pointercancel', endDrag);

    stage.addEventListener('keydown', event => {
      const N = clamp(cur, 0, 1);
      let handled = true;
      if (event.key === 'ArrowDown') go(Math.round(target) + 1);
      else if (event.key === 'ArrowUp') go(Math.round(target) - 1);
      else if (event.key === 'Home') go(1);
      else if (event.key === 'End') go(count());
      else if (event.key === 'Enter') {
        if (N <= 0.5 && Math.round(target) < 1) go(1); else enter(indexAt(Math.round(target)));
      } else handled = false;
      if (handled) event.preventDefault();
    });

    toggle.addEventListener('click', () => {
      showingList = !showingList;
      view.hidden = showingList;
      listView.hidden = !showingList;
      toggle.textContent = showingList ? '바퀴로 보기' : '목록으로 보기';
      if (showingList) {
        if (raf) { root.cancelAnimationFrame(raf); raf = 0; }
      } else { measure(); kick(); }
    });

    // -- public --------------------------------------------------------------------
    function build() {
      cards.forEach(card => card.remove());
      cards = items.map(buildCard);
      cards.forEach(card => plate.append(card));
      labelIndex = -2;
      lastIndex = -1;
      buildToc();
      buildList();
      stage.hidden = false;
      view.hidden = showingList || !items.length;
      toggle.hidden = !items.length;
      measure();
    }

    function setItems(next) {
      items = Array.isArray(next) ? next.slice() : [];
      cur = target = clampProgress(target);
      build();
    }
    function destroy() {
      if (destroyed) return;
      destroyed = true;
      if (raf) root.cancelAnimationFrame(raf);
      root.clearTimeout(snapTimer);
      if (resizeObserver) resizeObserver.disconnect();
      root.removeEventListener('resize', measure);
      if (typeof document !== 'undefined') document.removeEventListener('visibilitychange', onVisibility);
      rootEl.remove();
    }

    const startProgress = typeof opts.progress === 'number' ? opts.progress : (items.length <= 2 ? 1 : 0);
    cur = target = clampProgress(startProgress);
    build();
    if (typeof root.ResizeObserver === 'function') {
      resizeObserver = new root.ResizeObserver(() => measure());
      resizeObserver.observe(host);
    } else root.addEventListener('resize', measure);
    if (typeof document !== 'undefined') document.addEventListener('visibilitychange', onVisibility);

    return {
      setItems, destroy,
      focus() { stage.focus(); },
      getProgress() { return target; },
      setProgress(value) { cur = target = clampProgress(value); render(); }
    };
  }

  const api = {mount, layout, frame, bowOf, clamp, constants: {FOLLOW, STOP_AT, WHEEL_DIVISOR, DRAG_DIVISOR, CLICK_SLOP, STEP_DEGREES}};
  root.TGExhibitionWheel = api;
  if (typeof module === 'object' && module && module.exports) module.exports = api;
})();
