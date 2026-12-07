'use strict';
/*
 * Teacher menu bar: a glass lens that sits on one menu group of #primary-nav.
 *
 * Reference: the "glass tabs" feel of snapblocks. Only the feel was used as a
 * reference; no code was bought, copied or imported. No WebGL, no library:
 * the glass is plain CSS (backdrop-filter on the lens itself) and the motion is
 * the Web Animations API on transform only (the width is set once per move).
 *
 * What it does
 * - The lens rests on the group of the current screen (.nav-group.is-active) and
 *   follows the mouse (pointerenter), the keyboard focus (focusin) and a drag.
 * - It squashes while it slides and settles with a small overshoot (about 0.5s).
 *   With prefers-reduced-motion it jumps straight to the target.
 * - When the mouse and the focus have left the bar it returns to the current
 *   screen's group after about 150ms. A group opened by click (or by a drop)
 *   keeps the lens.
 * - Dragging: a mouse/pen moves it after 4px; a finger needs a 350ms long press
 *   (a move over 8px before that cancels, so the strip still scrolls). The groups
 *   the lens passes over open their sub menu through hooks.open; the lens lands on
 *   the nearest group on release and the menu stays open. It never navigates.
 *   Esc cancels. The click that follows a drag is swallowed once.
 * - Left/Right/Home/End move focus between the groups' triggers.
 *
 * Teacher only: essay.js calls attach() from renderPrimaryNav when role is teacher.
 * The CSS for .nav-lens lives in essay.css under body[data-role="teacher"].
 */
(function () {
  const SIDE = 6;           // lens is wider than its group by this much on each side
  const MOUSE_SLOP = 4;     // px before a mouse/pen press becomes a drag
  const TOUCH_HOLD = 350;   // ms of long press before a finger drag starts
  const TOUCH_SLOP = 8;     // px a finger may move during the long press
  const RETURN_DELAY = 150; // ms before the lens goes back to the current screen
  const EDGE = 24;          // px from the strip's edge where a drag scrolls the strip
  const MOVE_MS = 520;

  const instances = [];

  function reducedMotion() {
    try { return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches); } catch (e) { return false; }
  }
  function triggerOf(wrap) { return wrap.querySelector('.nav-trigger'); }
  function hasMenu(wrap) { return !!wrap.querySelector('.nav-dropdown'); }
  function find(nav) { return instances.find(i => i.nav === nav); }

  function listen(inst, target, type, fn, options) {
    target.addEventListener(type, fn, options);
    return () => target.removeEventListener(type, fn, options);
  }

  function measure(inst, wrap) {
    const nav = inst.nav;
    const left = wrap.offsetLeft;
    const right = left + wrap.offsetWidth;
    const x = Math.max(0, left - SIDE);
    const end = Math.min(nav.scrollWidth || right + SIDE, right + SIDE);
    return { x, w: Math.max(0, end - x) };
  }

  function applyStyle(inst, x, w) {
    inst.x = x; inst.w = w;
    inst.lens.style.transform = 'translateX(' + x + 'px)';
    inst.lens.style.width = w + 'px';
  }

  function currentVisual(inst) {
    // Read once when a move starts so an interrupted slide continues from where it is.
    if (inst.anim && inst.anim.playState === 'running') {
      try {
        const cs = window.getComputedStyle(inst.lens);
        const m = /matrix\(([^)]+)\)/.exec(cs.transform || '');
        const w = parseFloat(cs.width);
        // The slide scales the lens from its left edge (transform-origin 0 50%): the seen width is width × scaleX.
        const v = m ? m[1].split(',').map(Number) : null;
        if (v && isFinite(w)) return { x: v[4] || 0, w: w * (isFinite(v[0]) && v[0] > 0 ? v[0] : 1) };
      } catch (e) { /* fall through to the last known place */ }
    }
    return { x: inst.x, w: inst.w };
  }

  function markUnder(inst, wrap) {
    inst.wraps.forEach(w => w.classList.toggle('is-lens-under', w === wrap));
  }

  function slide(inst, to, immediate) {
    const lens = inst.lens;
    const from = currentVisual(inst);
    if (inst.anim) { try { inst.anim.cancel(); } catch (e) { /* ignore */ } inst.anim = null; }
    applyStyle(inst, to.x, to.w);
    if (immediate || !inst.placed || reducedMotion() || typeof lens.animate !== 'function' || (from.x === to.x && from.w === to.w)) {
      inst.placed = true;
      lens.style.transition = '';
      return;
    }
    inst.placed = true;
    // Q8 (liquid-glass-reference-analysis-2026-12-07.md): the width is set once, above, to the target width.
    // During the slide only transform moves; scaleX stands in for the changing width, so the page does not
    // lay out again on every frame. Each frame keeps the squash centred on the lens.
    const mid = { x: (from.x + to.x) / 2, w: (from.w + to.w) / 2 };
    const at = (x, w, sx, sy, offset, easing) => ({
      transform: 'translateX(' + (x + w * (1 - sx) / 2) + 'px) scale(' + (w * sx / to.w) + ', ' + sy + ')',
      offset, easing: easing || 'linear',
    });
    // The CSS width transition would fight the scale; it is off for this slide only (drag and resize keep it).
    lens.style.transition = 'opacity .18s ease';
    const anim = lens.animate([
      at(from.x, from.w, 1, 1, 0, 'cubic-bezier(.3,.7,.2,1)'),
      at(mid.x, mid.w, 1.12, .82, 0.4, 'cubic-bezier(.3,.7,.2,1)'),
      at(to.x, to.w, 1, 1, 0.7, 'ease-out'),
      at(to.x, to.w, .97, 1.04, 0.86, 'ease-in-out'),
      at(to.x, to.w, 1, 1, 1),
    ], { duration: MOVE_MS, easing: 'linear' });
    anim.onfinish = () => { if (inst.anim === anim) { inst.anim = null; lens.style.transition = ''; } };
    inst.anim = anim;
  }

  function goTo(inst, wrap, opts) {
    opts = opts || {};
    const lens = inst.lens;
    if (!wrap) {
      inst.target = null;
      markUnder(inst, null);
      lens.style.opacity = '0';
      lens.style.pointerEvents = 'none';
      return;
    }
    inst.target = wrap;
    markUnder(inst, wrap);
    const m = measure(inst, wrap);
    if (m.w <= 0) return; // not laid out yet; the ResizeObserver tries again
    const wasHidden = lens.style.opacity === '0';
    lens.style.opacity = '1';
    lens.style.pointerEvents = '';
    slide(inst, m, !!opts.immediate || wasHidden);
  }

  function home(inst) { return inst.nav.querySelector('.nav-group.is-active') || null; }

  function remeasure(inst) {
    if (inst.dragging) return;
    goTo(inst, inst.target && inst.wraps.includes(inst.target) ? inst.target : home(inst), { immediate: true });
  }

  function focusWrap(inst) {
    const active = document.activeElement;
    if (!active) return null;
    const wrap = inst.wraps.find(w => w.contains(active));
    if (!wrap) return null;
    try { if (active.matches && !active.matches(':focus-visible')) return null; } catch (e) { /* treat as visible */ }
    return wrap;
  }

  function settle(inst) {
    if (inst.dragging || inst.pending || inst.mouseInside) return;
    const opened = inst.wraps.find(w => w.classList.contains('is-open') && w.dataset.hoverOpened === 'false');
    goTo(inst, opened || focusWrap(inst) || home(inst));
  }

  function scheduleSettle(inst, delay) {
    clearTimeout(inst.settleTimer);
    inst.settleTimer = setTimeout(() => settle(inst), delay == null ? RETURN_DELAY : delay);
  }

  // ---- dragging ---------------------------------------------------------------

  function nearest(inst, centre) {
    let best = null, gap = Infinity;
    inst.metrics.forEach(m => {
      const d = Math.abs(centre - (m.left + m.width / 2));
      if (d < gap) { gap = d; best = m; }
    });
    return best;
  }

  function dragTo(inst, clientX) {
    const nav = inst.nav;
    const px = clientX - inst.rectLeft + (nav.scrollLeft || 0);
    const near = nearest(inst, px);
    if (!near) return;
    const w = near.lensW;
    const max = Math.max(0, (nav.scrollWidth || inst.maxX) - w);
    const x = Math.min(max, Math.max(0, px - w / 2));
    applyStyle(inst, x, w);
    const under = nearest(inst, x + w / 2);
    if (under && under.wrap !== inst.under) {
      inst.under = under.wrap;
      inst.passed = true;
      markUnder(inst, under.wrap);
      if (hasMenu(under.wrap)) inst.hooks.open(under.wrap); else inst.hooks.close();
    }
    const dir = clientX < inst.rectLeft + EDGE ? -1 : (clientX > inst.rectRight - EDGE ? 1 : 0);
    inst.scrollDir = dir;
    if (dir && !inst.scrolling) edgeScroll(inst);
  }

  function edgeScroll(inst) {
    inst.scrolling = true;
    const raf = window.requestAnimationFrame || (fn => setTimeout(fn, 16));
    const step = () => {
      if (!inst.dragging || !inst.scrollDir) { inst.scrolling = false; return; }
      inst.nav.scrollLeft += inst.scrollDir * 4;
      dragTo(inst, inst.lastX);
      raf(step);
    };
    raf(step);
  }

  function startDrag(inst) {
    const p = inst.pending;
    if (!p || inst.dragging) return;
    clearTimeout(p.timer);
    inst.dragging = true;
    inst.passed = false;
    inst.under = inst.target;
    inst.lastX = p.x;
    const nav = inst.nav;
    const rect = nav.getBoundingClientRect();
    inst.rectLeft = rect.left + (nav.clientLeft || 0);
    inst.rectRight = rect.right;
    inst.maxX = nav.scrollWidth || 0;
    inst.metrics = inst.wraps.map(wrap => {
      const left = wrap.offsetLeft, width = wrap.offsetWidth;
      return { wrap, left, width, lensW: width + SIDE * 2 };
    });
    if (inst.anim) { try { inst.anim.cancel(); } catch (e) { /* ignore */ } inst.anim = null; }
    inst.lens.style.transition = ''; // a drag keeps the CSS width transition
    inst.lens.classList.add('is-dragging');
    try { inst.lens.setPointerCapture(p.id); } catch (e) { /* the document listeners still work */ }
    p.stops.push(listen(inst, document, 'selectstart', e => e.preventDefault()));
    p.stops.push(listen(inst, nav, 'touchmove', e => { if (e.cancelable) e.preventDefault(); }, { passive: false }));
    dragTo(inst, p.x);
  }

  function endPending(inst) {
    const p = inst.pending;
    if (!p) return;
    clearTimeout(p.timer);
    p.stops.forEach(stop => stop());
    inst.pending = null;
  }

  function finishDrag(inst, commit) {
    const p = inst.pending;
    const touch = p && p.type === 'touch';
    try { inst.lens.releasePointerCapture(p.id); } catch (e) { /* ignore */ }
    endPending(inst);
    inst.dragging = false;
    inst.scrollDir = 0;
    inst.lens.classList.remove('is-dragging');
    inst.suppressClick = true;
    setTimeout(() => { inst.suppressClick = false; }, 60);
    if (!commit) {
      if (inst.passed) inst.hooks.close();
      goTo(inst, home(inst));
      return;
    }
    const dest = inst.under || inst.target;
    // Landing is a slide from where the lens was let go.
    inst.target = dest;
    markUnder(inst, dest);
    const m = measure(inst, dest);
    slide(inst, m, false);
    if (hasMenu(dest)) {
      inst.hooks.open(dest);
      dest.dataset.hoverOpened = 'false';
      // Focus inside the group keeps the menu open when the mouse leaves, like a click-opened menu.
      triggerOf(dest)?.focus({ preventScroll: true });
    } else {
      inst.hooks.close();
      if (touch) scheduleSettle(inst, 1200);
    }
  }

  function press(inst, event, fromLens) {
    if (inst.pending || inst.dragging || !inst.target) return;
    if (inst.lens.style.opacity === '0') return;
    const type = event.pointerType || 'mouse';
    if (type === 'mouse' && event.button) return;
    const p = {
      id: event.pointerId, type, x: event.clientX, y: event.clientY, fromLens,
      wrap: inst.target, timer: null, stops: [],
    };
    inst.pending = p;
    inst.lastX = p.x;
    if (type === 'touch') p.timer = setTimeout(() => startDrag(inst), TOUCH_HOLD);
    p.stops.push(listen(inst, document, 'pointermove', e => {
      if (e.pointerId !== p.id) return;
      inst.lastX = e.clientX;
      if (inst.dragging) { dragTo(inst, e.clientX); return; }
      const moved = Math.hypot(e.clientX - p.x, e.clientY - p.y);
      if (type === 'touch') {
        if (moved > TOUCH_SLOP) endPending(inst);
      } else if (moved >= MOUSE_SLOP) {
        p.x = e.clientX; p.y = e.clientY;
        startDrag(inst);
      }
    }));
    const up = e => {
      if (e.pointerId !== p.id) return;
      if (inst.dragging) { finishDrag(inst, e.type === 'pointerup'); return; }
      const wrap = p.wrap;
      endPending(inst);
      // A press on the bare lens edge is a click on its group; a press on the trigger text clicks by itself.
      if (e.type === 'pointerup' && fromLens && wrap) triggerOf(wrap)?.click();
    };
    p.stops.push(listen(inst, document, 'pointerup', up));
    p.stops.push(listen(inst, document, 'pointercancel', up));
    p.stops.push(listen(inst, document, 'keydown', e => {
      if (e.key === 'Escape' && inst.dragging) { e.preventDefault(); finishDrag(inst, false); }
    }));
  }

  // ---- attach / detach --------------------------------------------------------

  function detach(nav) {
    const inst = find(nav);
    if (!inst) return;
    instances.splice(instances.indexOf(inst), 1);
    clearTimeout(inst.settleTimer);
    if (inst.pending) endPending(inst);
    inst.dragging = false;
    if (inst.anim) { try { inst.anim.cancel(); } catch (e) { /* ignore */ } }
    inst.cleanups.forEach(stop => stop());
    inst.ro?.disconnect?.();
    inst.mo?.disconnect?.();
    inst.wraps.forEach(w => w.classList.remove('is-lens-under'));
    inst.lens.remove();
  }

  function attach(nav, hooks) {
    if (!nav) return;
    detach(nav);
    hooks = hooks || {};
    const lens = document.createElement('span');
    lens.className = 'nav-lens';
    lens.setAttribute('aria-hidden', 'true');
    lens.style.opacity = '0';
    if (typeof nav.prepend === 'function') nav.prepend(lens); else nav.insertBefore(lens, nav.firstChild);
    const inst = {
      nav, lens, hooks: { open: hooks.open || (() => {}), close: hooks.close || (() => {}) },
      wraps: Array.from(nav.querySelectorAll('.nav-group')),
      cleanups: [], target: null, x: 0, w: 0, placed: false, anim: null,
      settleTimer: null, mouseInside: false, pending: null, dragging: false, suppressClick: false,
    };
    instances.push(inst);

    inst.wraps.forEach(wrap => {
      inst.cleanups.push(listen(inst, wrap, 'pointerenter', e => {
        if (e.pointerType !== 'mouse' || inst.dragging) return;
        clearTimeout(inst.settleTimer);
        goTo(inst, wrap);
      }));
      inst.cleanups.push(listen(inst, wrap, 'focusin', () => {
        if (inst.dragging) return;
        clearTimeout(inst.settleTimer);
        goTo(inst, wrap);
      }));
      const trigger = triggerOf(wrap);
      if (trigger) inst.cleanups.push(listen(inst, trigger, 'pointerdown', e => {
        if (inst.target === wrap) press(inst, e, false);
      }));
    });
    inst.cleanups.push(listen(inst, lens, 'pointerdown', e => press(inst, e, true)));
    inst.cleanups.push(listen(inst, nav, 'pointerenter', e => {
      if (e.pointerType === 'mouse') { inst.mouseInside = true; clearTimeout(inst.settleTimer); }
    }));
    inst.cleanups.push(listen(inst, nav, 'pointerleave', e => {
      if (e.pointerType !== 'mouse') return;
      inst.mouseInside = false;
      scheduleSettle(inst);
    }));
    inst.cleanups.push(listen(inst, nav, 'focusout', () => scheduleSettle(inst)));
    inst.cleanups.push(listen(inst, nav, 'click', e => {
      if (!inst.suppressClick) return;
      inst.suppressClick = false;
      e.preventDefault();
      e.stopPropagation();
      e.stopImmediatePropagation?.();
    }, true));
    inst.cleanups.push(listen(inst, nav, 'keydown', e => {
      const triggers = inst.wraps.map(triggerOf);
      const at = triggers.indexOf(e.target);
      if (at < 0 || !triggers.length) return;
      let next = null;
      if (e.key === 'ArrowRight') next = triggers[(at + 1) % triggers.length];
      else if (e.key === 'ArrowLeft') next = triggers[(at - 1 + triggers.length) % triggers.length];
      else if (e.key === 'Home') next = triggers[0];
      else if (e.key === 'End') next = triggers[triggers.length - 1];
      if (!next) return;
      e.preventDefault();
      next.focus();
    }));

    if (typeof ResizeObserver === 'function') {
      inst.ro = new ResizeObserver(() => remeasure(inst));
      inst.ro.observe(nav);
    }
    if (typeof MutationObserver === 'function') {
      // A menu opening or closing (click, outside click, Esc) is a reason to look again.
      inst.mo = new MutationObserver(() => scheduleSettle(inst));
      inst.mo.observe(nav, { attributes: true, attributeFilter: ['class'], subtree: true });
    }
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(() => { if (find(nav) === inst) remeasure(inst); });

    goTo(inst, home(inst), { immediate: true });
  }

  function moveTo(wrap, opts) {
    const inst = instances.find(i => i.wraps.includes(wrap));
    if (inst) goTo(inst, wrap, opts);
  }

  window.TeacherNavLens = { attach, detach, moveTo };
})();
