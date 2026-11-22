'use strict';
/*
 * Teacher menu bar: the glass track grows into the sub menu panel.
 *
 * Reference: the morph-navbar feel of snapblocks. Only the feel was used as a
 * reference; no code was bought, copied or imported. No library: the panel is one
 * plain element and the motion is the Web Animations API.
 *
 * What it does
 * - One panel background (.nav-morph, aria-hidden) lives in .header-inner behind the
 *   menu text. The sub menus (.nav-dropdown-inner) only carry content; the panel is
 *   the glass. It is as wide as the track (#primary-nav) and grows from the track
 *   rectangle to the rectangle that wraps the track and the open sub menu: down from
 *   the top bar, up from the bottom dock, down from the phone strip (about 0.38s,
 *   a small overshoot).
 * - Moving to another group does not close and reopen: the same panel goes on from
 *   where it is to the new size, the old content is a clone that fades out (150ms)
 *   and the new content fades in. Closing shrinks the panel back into the track.
 * - A highlight (.nav-item-glow) slides behind the pointed or focused item and rests
 *   on the current screen's item (or fades) when the pointer leaves the panel.
 * - prefers-reduced-motion: everything jumps, no animation, no clone.
 * - High contrast: the module does nothing (the old standalone boxes stay).
 *
 * Teacher only. essay.js calls attach() from renderPrimaryNav, which sets
 * nav.dataset.morph = 'on'; essay.js only changes its open/close rules when that
 * mark is there. place(), open() and close() are the three hooks it calls around
 * openPrimaryNav/closePrimaryNav. The CSS lives in essay.css (NAVMORPH).
 */
(function () {
  const OPEN_MS = 380;
  const OPEN_EASE = 'cubic-bezier(.3, 1.25, .5, 1)';
  const CLOSE_MS = 260;
  const CLOSE_EASE = 'cubic-bezier(.3, .7, .2, 1)';
  const FADE_DELAY = 120;
  const FADE_IN_MS = 220;
  const FADE_OUT_MS = 150;
  const SHIFT = 6;          // px the new content travels, toward the way the panel grows
  const GLOW_MS = 180;
  const GLOW_EASE = 'cubic-bezier(.3,.7,.2,1)';
  const OPEN_RADIUS = 24;
  const GAP = 6;            // px between the track and the panel content

  const instances = [];

  function reducedMotion() {
    try { return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches); } catch (e) { return false; }
  }
  function highContrast() { return !!(document.body && document.body.classList && document.body.classList.contains('theme-high-contrast')); }
  function mobile() { try { return !!(window.matchMedia && window.matchMedia('(max-width: 700px)').matches); } catch (e) { return false; } }
  function dockUp() {
    try {
      return !mobile() && !!document.body.classList.contains('teacher-dock') && !!window.matchMedia('(min-width: 1101px)').matches;
    } catch (e) { return false; }
  }
  function find(nav) { return instances.find(i => i.nav === nav); }
  function findByMenu(menu) { return instances.find(i => i.nav.contains(menu)); }
  function listen(target, type, fn, options) {
    target.addEventListener(type, fn, options);
    return () => target.removeEventListener(type, fn, options);
  }

  // ---- geometry: all panel boxes are in .header-inner coordinates --------------------

  function rel(inst, r) {
    const h = inst.header.getBoundingClientRect();
    return { top: r.top - h.top, left: r.left - h.left, width: r.right - r.left, height: r.bottom - r.top };
  }
  function trackBox(inst) {
    const t = rel(inst, inst.nav.getBoundingClientRect());
    return { top: t.top, left: t.left, width: t.width, height: t.height, radius: t.height / 2, opacity: 0 };
  }
  function openBox(inst, menu) {
    const inner = menu.querySelector('.nav-dropdown-inner');
    const t = rel(inst, inst.nav.getBoundingClientRect());
    const i = rel(inst, inner.getBoundingClientRect());
    const top = Math.min(t.top, i.top), left = Math.min(t.left, i.left);
    const right = Math.max(t.left + t.width, i.left + i.width), bottom = Math.max(t.top + t.height, i.top + i.height);
    return { top, left, width: right - left, height: bottom - top, radius: OPEN_RADIUS, opacity: 1 };
  }
  function keyframe(b) {
    return { top: b.top + 'px', left: b.left + 'px', width: b.width + 'px', height: b.height + 'px', borderRadius: Math.max(0, b.radius) + 'px', opacity: b.opacity };
  }
  function setBox(inst, b) {
    inst.box = b;
    const s = inst.panel.style, k = keyframe(b);
    s.top = k.top; s.left = k.left; s.width = k.width; s.height = k.height; s.borderRadius = k.borderRadius; s.opacity = String(b.opacity);
  }
  // Read once when a motion starts so an interrupted one continues from where it is.
  function currentBox(inst) {
    if (inst.anim && inst.anim.playState === 'running') {
      try {
        const cs = window.getComputedStyle(inst.panel);
        const b = {
          top: parseFloat(cs.top), left: parseFloat(cs.left), width: parseFloat(cs.width), height: parseFloat(cs.height),
          radius: parseFloat(cs.borderTopLeftRadius), opacity: parseFloat(cs.opacity),
        };
        if (Object.keys(b).every(k => isFinite(b[k]))) return b;
      } catch (e) { /* fall through to the last box */ }
    }
    return inst.box;
  }
  function cancelAnim(inst) {
    if (inst.anim) { try { inst.anim.cancel(); } catch (e) { /* ignore */ } inst.anim = null; }
  }
  function move(inst, from, to, ms, easing, immediate) {
    cancelAnim(inst);
    setBox(inst, to);
    if (immediate || reducedMotion() || typeof inst.panel.animate !== 'function') return;
    inst.anim = inst.panel.animate([keyframe(from), keyframe(to)], { duration: ms, easing });
  }
  function clearGhosts(inst) {
    inst.ghosts.forEach(g => { try { g.remove(); } catch (e) { /* ignore */ } });
    inst.ghosts = [];
  }

  // ---- placement: the sub menu box takes the track's left and width -----------------

  function place(wrap, menu) {
    const inst = findByMenu(menu);
    if (!inst || highContrast()) return;
    const tr = inst.nav.getBoundingClientRect(), wr = wrap.getBoundingClientRect();
    if (mobile()) {
      const top = Math.max(8, Math.round(tr.bottom + GAP));
      const width = document.documentElement && document.documentElement.clientWidth || window.innerWidth;
      menu.style.setProperty('--nav-menu-top', top + 'px');
      menu.style.top = top + 'px';
      menu.style.setProperty('left', tr.left + 'px', 'important');
      menu.style.setProperty('right', (width - tr.right) + 'px', 'important');
      return;
    }
    menu.style.left = (tr.left - wr.left) + 'px';
    menu.style.right = 'auto';
    menu.style.width = (tr.right - tr.left) + 'px';
    if (dockUp()) {
      menu.style.top = 'auto';
      menu.style.bottom = (wr.bottom - tr.top) + 'px';
    } else {
      menu.style.top = (tr.bottom - wr.top) + 'px';
      menu.style.bottom = '';
    }
  }

  // ---- the highlight ------------------------------------------------------------------

  function glowTo(glow, item, immediate) {
    if (!glow || !item) return;
    const b = { x: item.offsetLeft, y: item.offsetTop, w: item.offsetWidth, h: item.offsetHeight };
    const at = v => ({ transform: 'translate(' + v.x + 'px,' + v.y + 'px)', width: v.w + 'px', height: v.h + 'px' });
    const from = glow.__box;
    glow.style.transform = at(b).transform;
    glow.style.width = b.w + 'px';
    glow.style.height = b.h + 'px';
    glow.style.opacity = '1';
    if (glow.__anim) { try { glow.__anim.cancel(); } catch (e) { /* ignore */ } glow.__anim = null; }
    // The first appearance only turns the opacity on, in place; later ones slide.
    if (from && !immediate && !reducedMotion() && typeof glow.animate === 'function') {
      glow.__anim = glow.animate([at(from), at(b)], { duration: GLOW_MS, easing: GLOW_EASE });
    }
    glow.__box = b;
  }
  function glowRest(inner) {
    const glow = inner.__glow;
    if (!glow) return;
    const current = inner.querySelector('[aria-current="page"]');
    if (current) glowTo(glow, current, !glow.__box);
    else { glow.style.opacity = '0'; glow.__box = null; }
  }
  function ensureGlow(inner) {
    if (inner.__glow) return inner.__glow;
    const glow = document.createElement('span');
    glow.className = 'nav-item-glow';
    glow.setAttribute('aria-hidden', 'true');
    glow.style.opacity = '0';
    if (typeof inner.prepend === 'function') inner.prepend(glow); else inner.insertBefore(glow, inner.firstChild);
    inner.__glow = glow;
    const pick = e => {
      const t = e.target;
      return t && t.closest ? t.closest('.nav-item') : null;
    };
    inner.addEventListener('pointerover', e => { if (e.pointerType === 'mouse') glowTo(glow, pick(e)); });
    inner.addEventListener('focusin', e => glowTo(glow, pick(e)));
    inner.addEventListener('pointerleave', e => { if (e.pointerType === 'mouse') glowRest(inner); });
    return glow;
  }

  // ---- open / close ------------------------------------------------------------------

  function ghostOf(inst, old, from) {
    if (reducedMotion() || typeof inst.panel.animate !== 'function') return;
    const clone = old.inner.cloneNode(true);
    clone.querySelectorAll('[id]').forEach(n => n.removeAttribute('id'));
    clone.querySelectorAll('[aria-describedby]').forEach(n => n.removeAttribute('aria-describedby'));
    clone.setAttribute('aria-hidden', 'true');
    clone.setAttribute('inert', '');
    const s = clone.style;
    s.position = 'absolute'; s.pointerEvents = 'none'; s.margin = '0'; s.maxHeight = 'none'; s.overflow = 'hidden';
    // Where it sat in the old panel (1px is the panel border).
    s.left = (old.rect.left - old.box.left - 1) + 'px';
    s.top = (old.rect.top - old.box.top - 1) + 'px';
    s.width = old.rect.width + 'px';
    s.height = old.rect.height + 'px';
    inst.panel.append(clone);
    inst.ghosts.push(clone);
    const done = () => { try { clone.remove(); } catch (e) { /* ignore */ } inst.ghosts = inst.ghosts.filter(x => x !== clone); };
    const a = clone.animate([{ opacity: 1 }, { opacity: 0 }], { duration: FADE_OUT_MS, easing: 'ease-out', fill: 'forwards' });
    if (a && 'onfinish' in a) a.onfinish = done; else setTimeout(done, FADE_OUT_MS);
    if (a) a.oncancel = done;
  }

  function open(wrap, menu, opts) {
    opts = opts || {};
    const inst = findByMenu(menu);
    if (!inst) return;
    if (highContrast()) { cancelAnim(inst); clearGhosts(inst); inst.shown = null; setBox(inst, trackBox(inst)); return; }
    const inner = menu.querySelector('.nav-dropdown-inner');
    if (!inner) return;
    ensureGlow(inner);
    const to = openBox(inst, menu);
    let from = currentBox(inst);
    if (!(from.opacity > 0.01)) from = trackBox(inst);
    const prev = inst.shown;
    if (opts.switching && prev && prev.inner !== inner) ghostOf(inst, prev, from);
    else clearGhosts(inst);
    inst.shown = { wrap, menu, inner, box: to, rect: rel(inst, inner.getBoundingClientRect()) };
    move(inst, from, to, OPEN_MS, OPEN_EASE, false);
    if (!reducedMotion() && typeof inner.animate === 'function') {
      const dir = dockUp() ? 1 : -1;
      inner.animate([
        { opacity: 0, transform: 'translateY(' + dir * SHIFT + 'px)' },
        { opacity: 1, transform: 'translateY(0)' },
      ], { duration: FADE_IN_MS, delay: FADE_DELAY, easing: 'ease-out', fill: 'backwards' });
    }
    inner.__glow.__box = null;
    glowRest(inner);
  }

  function close(menu, opts) {
    opts = opts || {};
    const inst = findByMenu(menu);
    if (!inst || !inst.shown || inst.shown.menu !== menu) return;
    inst.shown = null;
    clearGhosts(inst);
    move(inst, currentBox(inst), trackBox(inst), CLOSE_MS, CLOSE_EASE, !!opts.immediate);
  }

  // A resize or a scroll of the phone strip: fit the open panel again, without motion.
  function refit(inst) {
    const shown = inst.shown;
    if (!shown) { setBox(inst, trackBox(inst)); return; }
    if (highContrast()) return;
    place(shown.wrap, shown.menu);
    cancelAnim(inst);
    clearGhosts(inst);
    shown.box = openBox(inst, shown.menu);
    shown.rect = rel(inst, shown.inner.getBoundingClientRect());
    setBox(inst, shown.box);
  }

  // ---- attach / detach ---------------------------------------------------------------

  function detach(nav) {
    const inst = find(nav);
    if (!inst) return;
    instances.splice(instances.indexOf(inst), 1);
    cancelAnim(inst);
    clearGhosts(inst);
    inst.cleanups.forEach(stop => stop());
    try { inst.panel.remove(); } catch (e) { /* ignore */ }
    if (nav.dataset) delete nav.dataset.morph;
  }

  function attach(nav) {
    if (!nav) return;
    detach(nav);
    const header = (nav.closest && nav.closest('.header-inner')) || nav.parentNode;
    if (!header) return;
    Array.from(header.querySelectorAll('.nav-morph')).forEach(n => n.remove());
    const panel = document.createElement('div');
    panel.className = 'nav-morph';
    panel.setAttribute('aria-hidden', 'true');
    header.append(panel);
    const inst = { nav, header, panel, box: null, anim: null, shown: null, ghosts: [], cleanups: [] };
    instances.push(inst);
    nav.dataset.morph = 'on';
    setBox(inst, trackBox(inst));
    inst.cleanups.push(listen(window, 'resize', () => refit(inst)));
    inst.cleanups.push(listen(nav, 'scroll', () => { if (inst.shown) refit(inst); }, { passive: true }));
  }

  window.TeacherNavMorph = { attach, detach, place, open, close };
})();
