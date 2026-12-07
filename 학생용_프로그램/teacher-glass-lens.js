'use strict';
/*
 * Teacher glass lens (docs/design/liquid-glass-reference-analysis-2026-12-07.md B2).
 *
 * On Chromium only, the floating toolkit button (and, while held, the switch and slider thumbs of
 * teacher-controls.js through attach/detach) bends the page behind it like a small convex lens, with a faint
 * red/blue fringe at the rim. Only parts that float over page content get it: the menu lens sits behind the menu
 * labels (nothing to bend there), and putting it above them fringed and softened the labels, so it stays as it is.
 *
 * How: for each part size a displacement map is drawn once on a canvas (rounded-rect distance; the pull
 * toward the centre grows toward the rim), put into an SVG filter (feImage + three feDisplacementMap at
 * 1.035 / 1 / 0.965 for red, green and blue), and url(#filter) is added to the part's backdrop-filter from
 * this script. The rest of the part's backdrop-filter (saturation, brightness) is kept; its blur gets lighter
 * so the bend stays visible.
 *
 * Reference: glisse (github.com/0kzh/glisse, MIT) refraction and lens hooks — the method only; no code was
 * copied, the code and values here are our own.
 *
 * Never on Safari or Firefox: Safari runs SVG backdrop filters on the CPU (tens of ms a frame) and a browser
 * that does not take url() there drops the whole backdrop-filter, blur included. That is why the url() is
 * never written in CSS. The lens also stays off wherever the stylesheet has no backdrop-filter on the part:
 * reduced transparency, more contrast, the app's high contrast theme and the low-power glass tier
 * (body[data-glass-tier="low"]) all set it to none in essay.css.
 */
(function () {
  const SELECTOR = '.toolkit-launcher';
  const SCAN_MS = 1500;
  const CACHE = 16;
  const SVGNS = 'http://www.w3.org/2000/svg';

  /** Chromium (Chrome, Edge, Whale, Chromebook). userAgentData exists only there among the browsers we serve. */
  function chromium() {
    try {
      const brands = navigator.userAgentData && navigator.userAgentData.brands;
      return !!(brands && brands.some(b => /Chromium/i.test(b.brand)));
    } catch (e) { return false; }
  }

  /**
   * The displacement map of a rounded rectangle, w×h CSS px, corner radius r.
   * R and G carry the sample offset (128 = none); the offset points to the centre and grows as (1 − d/band)²
   * toward the rim, so the part magnifies a little like a lens. Pure, so it can be tested.
   */
  function displacement(w, h, r) {
    w = Math.max(1, Math.round(w)); h = Math.max(1, Math.round(h));
    const data = new Uint8ClampedArray(w * h * 4);
    const hx = w / 2, hy = h / 2, rr = Math.min(r, hx, hy), band = Math.max(1, Math.min(w, h) * 0.5);
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const i = (y * w + x) * 4;
        const rx = x + 0.5 - hx, ry = y + 0.5 - hy;
        const qx = Math.abs(rx) - hx + rr, qy = Math.abs(ry) - hy + rr;
        const out = Math.hypot(Math.max(qx, 0), Math.max(qy, 0));
        const sd = out + Math.min(Math.max(qx, qy), 0) - rr;
        let dx = 0, dy = 0;
        if (sd < 0) {
          let gx, gy;
          if (qx > 0 && qy > 0) { gx = qx / out; gy = qy / out; } else if (qx > qy) { gx = 1; gy = 0; } else { gx = 0; gy = 1; }
          gx *= rx < 0 ? -1 : 1; gy *= ry < 0 ? -1 : 1;
          const t = Math.max(0, 1 + sd / band), k = t * t;
          dx = -gx * k; dy = -gy * k; // sample toward the centre: the rim magnifies
        }
        data[i] = Math.round(128 + 127 * dx);
        data[i + 1] = Math.round(128 + 127 * dy);
        data[i + 2] = 128;
        data[i + 3] = 255;
      }
    }
    return data;
  }

  let svg = null, defs = null, serial = 0, ro = null, timer = 0, observer = null, query = null;
  const filters = new Map();   // "w×h×r" → filter id (oldest first)
  const applied = new Map();   // element → key it was given
  const pinned = new Set();    // parts lensed only while held (attach/detach), kept by scan()

  function ensureSvg() {
    if (svg && svg.isConnected) return;
    svg = document.createElementNS(SVGNS, 'svg');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('width', '0');
    svg.setAttribute('height', '0');
    svg.style.position = 'absolute';
    svg.style.pointerEvents = 'none';
    defs = document.createElementNS(SVGNS, 'defs');
    svg.append(defs);
    document.body.append(svg);
    filters.clear();
  }

  function el(name, attrs) {
    const node = document.createElementNS(SVGNS, name);
    Object.keys(attrs).forEach(k => node.setAttribute(k, String(attrs[k])));
    return node;
  }

  function filterFor(w, h, r) {
    const key = w + 'x' + h + 'x' + Math.round(r);
    if (filters.has(key)) return filters.get(key);
    ensureSvg();
    const canvas = document.createElement('canvas');
    canvas.width = w; canvas.height = h;
    const ctx = canvas.getContext('2d');
    if (!ctx) return null;
    ctx.putImageData(new ImageData(displacement(w, h, r), w, h), 0, 0);
    const id = 'tg-glass-lens-' + (++serial);
    const scale = Math.max(4, Math.min(w, h) * 0.4);
    const f = el('filter', { id, x: 0, y: 0, width: w, height: h, filterUnits: 'userSpaceOnUse', primitiveUnits: 'userSpaceOnUse', 'color-interpolation-filters': 'sRGB' });
    f.append(el('feImage', { href: canvas.toDataURL(), x: 0, y: 0, width: w, height: h, preserveAspectRatio: 'none', result: 'map' }));
    const keep = { R: '1 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 1 0', G: '0 0 0 0 0  0 1 0 0 0  0 0 0 0 0  0 0 0 1 0', B: '0 0 0 0 0  0 0 0 0 0  0 0 1 0 0  0 0 0 1 0' };
    [['R', 1.035], ['G', 1], ['B', 0.965]].forEach(([c, m]) => {
      f.append(el('feDisplacementMap', { in: 'SourceGraphic', in2: 'map', scale: (scale * m).toFixed(2), xChannelSelector: 'R', yChannelSelector: 'G', result: 'd' + c }));
      f.append(el('feColorMatrix', { in: 'd' + c, type: 'matrix', values: keep[c], result: 'c' + c }));
    });
    f.append(el('feComposite', { in: 'cR', in2: 'cG', operator: 'arithmetic', k1: 0, k2: 1, k3: 1, k4: 0, result: 'rg' }));
    f.append(el('feComposite', { in: 'rg', in2: 'cB', operator: 'arithmetic', k1: 0, k2: 1, k3: 1, k4: 0 }));
    defs.append(f);
    filters.set(key, id);
    if (filters.size > CACHE) { // forget the oldest size no part uses any more
      const used = new Set(applied.values());
      for (const [k, old] of filters) {
        if (filters.size <= CACHE) break;
        if (used.has(k)) continue;
        document.getElementById(old)?.remove();
        filters.delete(k);
      }
    }
    return id;
  }

  function release(node) {
    if (!applied.has(node)) return;
    node.style.backdropFilter = '';
    applied.delete(node);
  }

  /** Give one part the lens, or take it away when the stylesheet has no glass on it now. */
  function apply(node) {
    if (!node.isConnected) { release(node); ro?.unobserve(node); return; }
    node.style.backdropFilter = '';
    const css = getComputedStyle(node).backdropFilter;
    const w = node.offsetWidth, h = node.offsetHeight;
    if (!css || css === 'none' || w < 8 || h < 8 || w > 320 || h > 160) { applied.delete(node); return; }
    const r = parseFloat(getComputedStyle(node).borderTopLeftRadius) || 0;
    const id = filterFor(w, h, r);
    if (!id) { applied.delete(node); return; }
    const rest = css.replace(/blur\([^)]*\)/g, '').trim();
    node.style.backdropFilter = 'blur(2px) url(#' + id + ')' + (rest ? ' ' + rest : '');
    applied.set(node, w + 'x' + h + 'x' + Math.round(r));
  }

  function scan() {
    if (document.hidden) return;
    const seen = new Set(document.querySelectorAll(SELECTOR));
    pinned.forEach(node => { if (node.isConnected) seen.add(node); else pinned.delete(node); });
    for (const node of [...applied.keys()]) if (!seen.has(node)) { release(node); ro?.unobserve(node); }
    seen.forEach(node => { if (!applied.has(node)) { ro?.observe(node); apply(node); } });
  }

  function refreshAll() {
    applied.forEach((_, node) => apply(node));
    scan();
  }

  function start() {
    if (!chromium() || typeof ResizeObserver !== 'function' || !document.body) return false;
    if (document.body.getAttribute('data-role') !== 'teacher') return false;
    ro = new ResizeObserver(entries => entries.forEach(e => apply(e.target)));
    observer = new MutationObserver(refreshAll);
    observer.observe(document.body, { attributes: true, attributeFilter: ['class', 'data-glass-tier'] });
    try {
      query = matchMedia('(prefers-reduced-transparency: reduce), (prefers-contrast: more)');
      query.addEventListener?.('change', refreshAll);
    } catch (e) { /* the stylesheet still turns the glass off */ }
    scan();
    timer = setInterval(scan, SCAN_MS);
    return true;
  }

  /**
   * Lens one more part for as long as it is held (teacher-controls.js: the lifted switch and slider thumbs).
   * Same rules as the toolkit button: Chromium only, and only while the stylesheet gives it a backdrop-filter.
   */
  function attach(node) {
    if (!ro || !node) return false;
    pinned.add(node);
    ro.observe(node);
    apply(node);
    return applied.has(node);
  }

  function detach(node) {
    if (!node) return;
    pinned.delete(node);
    release(node);
    ro?.unobserve(node);
  }

  function stop() {
    clearInterval(timer);
    observer?.disconnect();
    ro?.disconnect();
    query?.removeEventListener?.('change', refreshAll);
    [...applied.keys()].forEach(release);
    pinned.clear();
    svg?.remove();
    svg = defs = ro = observer = query = null;
    filters.clear();
  }

  window.TeacherGlassLens = { displacement, chromium, start, stop, attach, detach, refresh: refreshAll, get active() { return applied.size; } };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, { once: true });
  else start();
})();
