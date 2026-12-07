'use strict';
/*
 * Teacher controls (docs/design/glisse-components-analysis-2026-12-07.md, G1–G4). Teacher pages only.
 *
 *  G1  Press spring: a button in the page or a dialog grows a few pixels while pressed and leans after a drag,
 *      then springs back. Mouse grows 6px on the longer side, a finger 15px (glisse's POINTER / TOUCH feel).
 *  G2  Setting checkboxes (label.check-field) become switches (role="switch"); a held thumb lifts into a glass
 *      lens and can be dragged. Checkboxes that confirm something ("…확인했습니다", "…합니다") stay checkboxes.
 *  G3  A score field with a small whole-number range (the rubric scores) gets −/+ buttons (H3) and a slider beside it. The number
 *      field stays the one real control: the slider is a pointer shortcut (aria-hidden, out of the tab order)
 *      and writes the field, firing its input event, so the page's own handlers run as if typed.
 *  G4  Context menu: right-click, or press and hold for 500ms, on a row or card that has buttons. The row grows
 *      while held, and a glass menu grows out of the point with that row's buttons; choosing one clicks the
 *      original button. The Menu key or Shift+F10 opens it on the focused row. The browser's own menu stays on
 *      fields, links, selected text and Shift+right-click.
 *
 * Reference: glisse (github.com/0kzh/glisse, MIT) for the spring values, sizes and behaviour; no code was copied.
 * Off for the app's high contrast theme (the native controls are used there); no motion with reduced motion.
 */
(function () {
  const TEACHER = 'body[data-role="teacher"]';
  const ROOTS = '#workspace, dialog, [role="dialog"]';
  const ACTION = 'button, a[href], [role="button"]';
  const ITEM = '.teacher-action-row, .week-event, li, tr, article, .card, section, dialog';
  const POINTER = { grow: 6, press: [417.6, 29.2], release: [230, 23.7] };
  const TOUCH = { grow: 15, press: [515, 27.3], release: [250, 11.8] };
  const HOLD_GROW = { grow: 40, press: [60, 15.5] };   // slow growth over the 500ms hold (a right-click jumps there)
  const HOLD_MS = 500;
  const STRAY = 10;
  const KEY_HELD = 120;
  const MAX_ITEMS = 12;
  const CONFIRM = /(했습니다|합니다|확인합니다|동의합니다|승인합니다|확인함)\s*[.!]?\s*$/;
  const DESTRUCTIVE = /삭제|정지|철회|회수|제거|초기화|탈퇴/;

  const reducedMotion = () => { try { return matchMedia('(prefers-reduced-motion: reduce)').matches; } catch (e) { return false; } };
  const body = () => document.body;
  function active() {
    const b = body();
    if (!b || b.getAttribute('data-role') !== 'teacher') return false;
    if (b.classList.contains('theme-high-contrast')) return false;
    return b.classList.contains('teacher-app-view') || b.classList.contains('dashboard-view');
  }
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

  // ---------- pure helpers (tested in tests/test_teacher_controls.js) ----------

  /** A check-field label that confirms something stays a checkbox; a setting becomes a switch. */
  function isConfirmation(text) {
    return CONFIRM.test(String(text || '').replace(/\s+/g, ' ').trim());
  }

  function isDestructive(text, className) {
    return /(^|\s)(danger-action|danger)(\s|$)/.test(String(className || '')) || DESTRUCTIVE.test(String(text || ''));
  }

  /** {min, max, step} when a number field is a small whole-number range a slider can stand in for, else null. */
  function sliderRange(input) {
    if (!input || input.type !== 'number') return null;
    const min = parseFloat(input.min), max = parseFloat(input.max);
    const step = input.step === '' || input.step == null || input.step === 'any' ? 1 : parseFloat(input.step);
    if (!isFinite(min) || !isFinite(max) || max <= min || max - min > 20) return null;
    if (!isFinite(step) || step < 1 || Math.round(step) !== step) return null;
    return { min, max, step };
  }

  /** The value a −/+ press gives: one step down or up, kept inside the range; an empty field starts at the bottom. */
  function stepValue(value, range, dir) {
    const v = parseFloat(value);
    const next = isFinite(v) ? v + dir * range.step : (dir > 0 ? range.min + range.step : range.min);
    return clamp(next, range.min, range.max);
  }

  /** Where the value sits along the slider, 0…1 (an empty field sits at the start). */
  function fraction(value, range) {
    const v = parseFloat(value);
    if (!isFinite(v)) return 0;
    return clamp((v - range.min) / (range.max - range.min), 0, 1);
  }

  /** The name a button is known by: aria-label, then its text, on one line. */
  function actionLabel(node) {
    const aria = node.getAttribute && node.getAttribute('aria-label');
    const text = aria || node.textContent || (node.getAttribute && node.getAttribute('title')) || '';
    return String(text).replace(/\s+/g, ' ').trim();
  }

  /** Shown to the teacher now: not hidden, and not inside a folded <details> (only its summary shows). */
  function visible(node) {
    if (node.hidden || node.closest?.('[hidden], .tc-menu')) return false;
    for (let d = node.closest?.('details'); d; d = d.parentElement && d.parentElement.closest('details')) {
      if (!d.open && !(node.closest('summary') && node.closest('summary').parentElement === d)) return false;
    }
    if (typeof node.checkVisibility === 'function' && !node.checkVisibility({ visibilityProperty: true })) return false;
    return typeof node.getClientRects !== 'function' || node.getClientRects().length > 0;
  }

  /** The buttons a row offers, in page order, without repeats: what its menu lists. */
  function collectActions(container) {
    const seen = new Set();
    const out = [];
    for (const node of container.querySelectorAll(ACTION)) {
      if (!visible(node)) continue;
      if (node.matches?.('.tg-switch *, .tg-slider *, summary, .tc-step, .tc-sheet-handle, .tc-clear')) continue;
      const label = actionLabel(node);
      if (!label || seen.has(label)) continue;
      seen.add(label);
      out.push({
        node, label,
        disabled: !!(node.disabled || node.getAttribute('aria-disabled') === 'true'),
        danger: isDestructive(label, node.className),
      });
      if (out.length >= MAX_ITEMS) break;
    }
    return out;
  }

  /** The row or card a press at `start` belongs to, and its buttons; null where the browser's menu stays. */
  function menuTarget(start) {
    if (!start || !start.closest) return null;
    if (start.closest('input, textarea, select, [contenteditable=""], [contenteditable="true"], a[href], .tc-menu, .tg-switch, .tg-slider, .tg-score-row, .tc-combo, .tc-sheet-handle, .tc-seg')) return null;
    const root = start.closest(ROOTS);
    if (!root) return null;
    for (let node = start.closest(ITEM); node; node = node.parentElement && node.parentElement.closest(ITEM)) {
      if (!root.contains(node) && node !== root) break;
      // a block taller than most of the window is the page, not a row: the browser's menu stays there
      const tall = node.tagName !== 'DIALOG' && node.getBoundingClientRect && node.getBoundingClientRect().height > (window.innerHeight || 800) * 0.7;
      if (tall) break;
      const actions = collectActions(node);
      if (actions.length) return { node, actions, title: titleOf(node, actions) };
      if (node === root) break;
    }
    return null;
  }

  function titleOf(node, actions) {
    const head = node.querySelector('h1, h2, h3, h4, strong, .teacher-action-title, summary');
    let text = head ? head.textContent : '';
    if (!text) {
      text = node.textContent || '';
      actions.forEach(a => { text = text.replace(a.node.textContent || '', ' '); });
    }
    text = String(text).replace(/\s+/g, ' ').trim();
    return text.length > 40 ? text.slice(0, 39) + '…' : text;
  }

  // ---------- springs (damped harmonic, solved exactly per frame) ----------

  const moving = new Set();
  let frame = 0, last = 0;
  function step(s, dt) {
    const x = s.value - s.target, v = s.velocity, half = s.damping / 2, disc = half * half - s.stiffness;
    if (Math.abs(disc) < 1e-4) {
      const e = Math.exp(-half * dt), b = v + half * x;
      s.value = s.target + e * (x + b * dt);
      s.velocity = e * (v - half * b * dt);
    } else if (disc > 0) {
      const r = Math.sqrt(disc), r1 = -half + r, r2 = -half - r, a = (v - r2 * x) / (r1 - r2), c = x - a;
      s.value = s.target + a * Math.exp(r1 * dt) + c * Math.exp(r2 * dt);
      s.velocity = a * r1 * Math.exp(r1 * dt) + c * r2 * Math.exp(r2 * dt);
    } else {
      const w = Math.sqrt(-disc), e = Math.exp(-half * dt), cos = Math.cos(w * dt), sin = Math.sin(w * dt);
      s.value = s.target + e * (x * cos + ((v + half * x) / w) * sin);
      s.velocity = e * (v * cos - ((half * v + s.stiffness * x) / w) * sin);
    }
  }
  function tick(time) {
    frame = 0;
    const dt = Math.min(0.064, Math.max(0, (time - last) / 1000));
    last = time;
    const painted = new Set();
    for (const s of moving) {
      step(s, dt);
      if (Math.abs(s.value - s.target) < 1e-4 && Math.abs(s.velocity) < 1e-3) { s.value = s.target; s.velocity = 0; moving.delete(s); }
      painted.add(s.owner);
    }
    painted.forEach(a => a.paint());
    if (moving.size) frame = requestAnimationFrame(tick);
  }
  function kick() {
    if (frame) return;
    last = performance.now();
    frame = requestAnimationFrame(tick);
  }

  /** One element's scale x/y and translate x/y, each on its own spring, written to style.scale / translate. */
  const animators = new WeakMap();
  function animator(el) {
    let a = animators.get(el);
    if (a) return a;
    a = {
      springs: [1, 1, 0, 0].map(v => ({ value: v, target: v, velocity: 0, stiffness: 230, damping: 23.7, owner: null })),
      paint() {
        const [sx, sy, tx, ty] = a.springs.map(s => s.value);
        if (sx === 1 && sy === 1 && tx === 0 && ty === 0) { el.style.removeProperty('scale'); el.style.removeProperty('translate'); return; }
        el.style.scale = sx.toFixed(4) + ' ' + sy.toFixed(4);
        el.style.translate = tx.toFixed(2) + 'px ' + ty.toFixed(2) + 'px';
      },
      to(values, [k, c]) {
        if (reducedMotion()) { // no motion: everything stays (or goes back to) its own size and place
          a.springs.forEach((s, i) => { s.value = s.target = i < 2 ? 1 : 0; s.velocity = 0; moving.delete(s); });
          a.paint();
          return;
        }
        a.springs.forEach((s, i) => { s.stiffness = k; s.damping = c; s.target = values[i]; moving.add(s); });
        kick();
      },
    };
    a.springs.forEach(s => { s.owner = a; });
    animators.set(el, a);
    return a;
  }
  const rest = feel => [[1, 1, 0, 0], feel.release || POINTER.release];

  // ---------- G1 press spring ----------

  const PRESSABLE = ':is(#workspace, dialog, [role="dialog"]) :is(button, a.button, [role="button"]):not(:disabled):not([aria-disabled="true"]):not(.tg-theme-switch):not(.toolkit-launcher), .tc-menu-item:not(:disabled)';
  let pressed = null;   // { el, id, x, y, box, feel }
  let keyed = null;     // { el, key, since, timer }

  function pressTrack(e) {
    const p = pressed;
    if (!p || e.pointerId !== p.id) return;
    const { width, height } = p.box, feel = p.feel;
    const base = 1 + feel.grow / Math.max(width, height, 1);
    const aspect = width / Math.max(height, 1);
    const dx = (e.clientX - p.x) / aspect, dy = e.clientY - p.y, len = Math.hypot(dx, dy);
    if (!len) { animator(p.el).to([base, base, 0, 0], feel.press); return; }
    const nx = dx / len, ny = dy / len;
    const rubber = 1 - 1 / (1 + len / height / (5 * aspect));
    const stretch = 1 + (6 / height) * rubber * Math.abs(Math.abs(nx) - Math.abs(ny));
    const across = Math.abs(nx) > Math.abs(ny);
    animator(p.el).to([base * (across ? stretch : 1 / stretch), base * (across ? 1 / stretch : stretch), nx * 8 * rubber, ny * 8 * rubber], feel.press);
  }
  function pressEnd(e) {
    const p = pressed;
    if (!p || (e && e.pointerId !== p.id)) return;
    pressed = null;
    window.removeEventListener('pointermove', pressTrack);
    window.removeEventListener('pointerup', pressEnd);
    window.removeEventListener('pointercancel', pressEnd);
    animator(p.el).to(...rest(p.feel));
  }
  function pressStart(e) {
    if (!active() || reducedMotion() || pressed || !e.isPrimary || e.button !== 0) return;
    const el = e.target.closest && e.target.closest(PRESSABLE);
    if (!el || el.closest('.app-header, nav, .tsb')) return;
    pressed = { el, id: e.pointerId, x: e.clientX, y: e.clientY, box: el.getBoundingClientRect(), feel: e.pointerType === 'mouse' ? POINTER : TOUCH };
    window.addEventListener('pointermove', pressTrack);
    window.addEventListener('pointerup', pressEnd);
    window.addEventListener('pointercancel', pressEnd);
    pressTrack(e);
  }
  // Enter and Space press a button as a pointer does, shown for at least 120ms.
  function keyLift() {
    if (!keyed) return;
    clearTimeout(keyed.timer);
    const el = keyed.el;
    keyed = null;
    window.removeEventListener('keyup', keyUp);
    animator(el).to(...rest(POINTER));
  }
  function keyUp(e) {
    if (!keyed || (e && e.key !== keyed.key)) return;
    clearTimeout(keyed.timer);
    keyed.timer = setTimeout(keyLift, Math.max(0, KEY_HELD - (performance.now() - keyed.since)));
  }
  function keyPress(e) {
    if (e.repeat || keyed || pressed || e.metaKey || e.ctrlKey || e.altKey || (e.key !== 'Enter' && e.key !== ' ')) return;
    if (!active() || reducedMotion()) return;
    const el = e.target.closest && e.target.closest(PRESSABLE);
    if (!el || el.closest('.app-header, nav, .tsb') || (e.key === ' ' && el.tagName === 'A')) return;
    const box = el.getBoundingClientRect();
    const grown = 1 + POINTER.grow / Math.max(box.width, box.height, 1);
    animator(el).to([grown, grown, 0, 0], POINTER.press);
    keyed = { el, key: e.key, since: performance.now(), timer: 0 };
    window.addEventListener('keyup', keyUp);
  }

  // ---------- G2 switch ----------

  const lens = (node, on) => { try { const L = window.TeacherGlassLens; if (L) on ? L.attach?.(node) : L.detach?.(node); } catch (e) { /* the lens is a nicety */ } };
  function fire(input, types) { types.forEach(t => input.dispatchEvent(new Event(t, { bubbles: true }))); }

  function makeSwitch(input) {
    const label = input.closest('label.check-field');
    if (!label || input.dataset.tc) return;
    input.dataset.tc = 'switch';
    const text = label.textContent;
    if (isConfirmation(text)) { input.dataset.tc = 'check'; return; }
    const sw = document.createElement('span');
    sw.className = 'tg-switch';
    const track = document.createElement('span'); track.className = 'tg-switch-track';
    const fill = document.createElement('span'); fill.className = 'tg-switch-fill';
    const thumb = document.createElement('span'); thumb.className = 'tg-switch-thumb';
    const face = document.createElement('span'); face.className = 'tg-switch-face';
    [track, fill, thumb].forEach(n => n.setAttribute('aria-hidden', 'true'));
    thumb.append(face);
    input.before(sw);
    sw.append(input, track, fill, thumb);
    input.setAttribute('role', 'switch');

    const travel = () => parseFloat(getComputedStyle(sw).getPropertyValue('--tc-travel')) || 19;
    let drag = null, muteUntil = 0;
    const hold = on => { sw.classList.toggle('is-held', on); lens(thumb, on); };
    sw.addEventListener('pointerdown', e => {
      if (e.button !== 0 || input.disabled || !active()) return;
      drag = { id: e.pointerId, x: e.clientX, from: input.checked ? 1 : 0, moved: false, at: 0 };
      hold(true);
      try { sw.setPointerCapture(e.pointerId); } catch (err) { /* old browsers: the drag still ends on pointerup */ }
    });
    sw.addEventListener('pointermove', e => {
      if (!drag || e.pointerId !== drag.id) return;
      const dx = e.clientX - drag.x;
      if (!drag.moved && Math.abs(dx) < 4) return;
      drag.moved = true;
      drag.at = clamp(drag.from + dx / travel(), 0, 1);
      sw.style.setProperty('--tc-drag', drag.at.toFixed(3));
      sw.classList.add('is-dragging');
    });
    const end = e => {
      if (!drag || (e && e.pointerId !== drag.id)) return;
      const d = drag;
      drag = null;
      hold(false);
      sw.classList.remove('is-dragging');
      sw.style.removeProperty('--tc-drag');
      if (!d.moved) return;   // a plain click toggles natively
      muteUntil = performance.now() + 500;
      const next = d.at >= 0.5;
      if (next !== input.checked) { input.checked = next; fire(input, ['input', 'change']); }
    };
    sw.addEventListener('pointerup', end);
    sw.addEventListener('pointercancel', end);
    sw.addEventListener('lostpointercapture', end);
    // the click that follows a drag must not toggle it back
    label.addEventListener('click', e => { if (performance.now() < muteUntil) { muteUntil = 0; e.preventDefault(); e.stopPropagation(); } }, true);
  }

  // ---------- G3 slider ----------

  const sliders = new Set();
  function syncSlider(s) {
    if (!s.number.isConnected) { sliders.delete(s); return; }
    const range = sliderRange(s.number) || s.range;
    s.range = range;
    s.input.min = range.min; s.input.max = range.max; s.input.step = range.step;
    const empty = s.number.value === '';
    if (!empty) s.input.value = s.number.value;
    s.box.style.setProperty('--tc-p', fraction(s.number.value, range).toFixed(4));
    s.box.classList.toggle('is-empty', empty);
    const off = !!(s.number.disabled || s.number.readOnly);
    s.box.classList.toggle('is-disabled', off);
    const v = parseFloat(s.number.value);
    // aria-disabled, not disabled: a button that loses focus under the keyboard would drop it on the page
    s.minus.setAttribute('aria-disabled', String(off || (isFinite(v) && v <= range.min)));
    s.plus.setAttribute('aria-disabled', String(off || (isFinite(v) && v >= range.max)));
  }

  // H3 stepper: −/+ beside the score field. A press steps once, a held press keeps stepping (after 400ms, every 110ms).
  function stepper(s, dir) {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'tc-step';
    b.textContent = dir < 0 ? '−' : '+';
    b.setAttribute('aria-label', dir < 0 ? '1 줄이기' : '1 늘리기');
    if (s.number.id) b.setAttribute('aria-controls', s.number.id);
    const once = () => {
      if (b.getAttribute('aria-disabled') === 'true') return false;
      const range = sliderRange(s.number) || s.range;
      const next = String(stepValue(s.number.value, range, dir));
      if (next === s.number.value) return false;
      s.number.value = next;
      fire(s.number, ['input', 'change']);
      syncSlider(s);
      return true;
    };
    let timer = 0;
    const stop = () => { clearTimeout(timer); clearInterval(timer); timer = 0; };
    b.addEventListener('pointerdown', e => {
      if (e.button !== 0) return;
      once();
      stop();
      timer = setTimeout(() => { timer = setInterval(() => { if (!once()) stop(); }, 110); }, 400);
    });
    ['pointerup', 'pointercancel', 'pointerleave', 'blur'].forEach(t => b.addEventListener(t, stop));
    b.addEventListener('click', e => { if (e.detail === 0) once(); });   // Enter / Space; a pointer already stepped on pointerdown
    return b;
  }
  function makeSlider(number) {
    if (number.dataset.tc) return;
    const range = sliderRange(number);
    if (!range) return;
    number.dataset.tc = 'slider';
    const row = document.createElement('span'); row.className = 'tg-score-row';
    const box = document.createElement('span'); box.className = 'tg-slider';
    const input = document.createElement('input');
    input.type = 'range';
    input.tabIndex = -1;
    input.setAttribute('aria-hidden', 'true');
    const rail = document.createElement('span'); rail.className = 'tg-slider-rail';
    const fillEl = document.createElement('span'); fillEl.className = 'tg-slider-fill';
    const thumb = document.createElement('span'); thumb.className = 'tg-slider-thumb';
    const face = document.createElement('span'); face.className = 'tg-slider-face';
    thumb.append(face);
    box.append(input, rail, fillEl, thumb);
    number.before(row);
    const s = { number, input, box, range };
    s.minus = stepper(s, -1);
    s.plus = stepper(s, 1);
    row.append(s.minus, number, s.plus, box);
    sliders.add(s);
    syncSlider(s);
    input.addEventListener('input', () => {
      if (number.value === input.value) return;
      number.value = input.value;
      fire(number, ['input']);
      syncSlider(s);
    });
    input.addEventListener('change', () => fire(number, ['change']));
    number.addEventListener('input', () => syncSlider(s));
    const hold = on => { box.classList.toggle('is-held', on); lens(thumb, on); };
    input.addEventListener('pointerdown', e => { if (e.button === 0) hold(true); });
    ['pointerup', 'pointercancel', 'lostpointercapture', 'blur'].forEach(t => input.addEventListener(t, () => hold(false)));
  }

  // ---------- G4 context menu ----------

  let menu = null;      // { el, target, opener, items }
  let hold = null;      // { id, x, y, target, timer }
  let muteClickUntil = 0;

  function holdCancel() {
    if (!hold) return;
    clearTimeout(hold.timer);
    body().classList.remove('tc-holding');
    if (!menu || menu.target.node !== hold.target.node) animator(hold.target.node).to(...rest(POINTER));
    hold = null;
  }

  /** How far a row grows before its menu opens: 40px on the longer side, at least 3% and at most 10%. */
  function grownScale(node) {
    const r = node.getBoundingClientRect();
    return clamp(1 + HOLD_GROW.grow / Math.max(r.width, r.height, 1), 1.03, 1.1);
  }

  function closeMenu(restoreFocus = true) {
    if (!menu) return;
    const m = menu;
    menu = null;
    document.removeEventListener('pointerdown', outside, true);
    window.removeEventListener('scroll', closeOnScroll, true);
    window.removeEventListener('resize', closeQuiet);
    window.removeEventListener('blur', closeQuiet);
    animator(m.target.node).to(...rest(POINTER));
    if (reducedMotion()) m.el.remove();
    else { m.el.classList.add('is-closing'); setTimeout(() => m.el.remove(), 200); }
    if (restoreFocus && m.opener && m.opener.isConnected) { try { m.opener.focus({ preventScroll: true }); } catch (e) { /* gone */ } }
  }
  const closeQuiet = () => closeMenu(false);
  function closeOnScroll(e) { if (menu && !menu.el.contains(e.target)) closeMenu(false); }
  function outside(e) { if (menu && !menu.el.contains(e.target)) closeMenu(false); }

  function focusItem(dir) {
    if (!menu) return;
    const items = menu.items.filter(b => !b.disabled);
    if (!items.length) return;
    const i = items.indexOf(document.activeElement);
    const next = dir === 'first' ? 0 : dir === 'last' ? items.length - 1 : (i + dir + items.length) % items.length;
    items[next].focus();
  }

  function openMenu(target, x, y, how) {
    closeMenu(false);
    const opener = document.activeElement && document.activeElement !== body() ? document.activeElement : target.actions[0].node;
    const el = document.createElement('div');
    el.className = 'tc-menu';
    el.setAttribute('role', 'menu');
    el.setAttribute('aria-label', (target.title ? target.title + ' ' : '') + '메뉴');
    if (target.title) {
      const t = document.createElement('p');
      t.className = 'tc-menu-title';
      t.setAttribute('aria-hidden', 'true');
      t.textContent = target.title;
      el.append(t);
    }
    const plain = target.actions.filter(a => !a.danger), danger = target.actions.filter(a => a.danger);
    const items = [];
    const add = a => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'tc-menu-item' + (a.danger ? ' is-danger' : '');
      b.setAttribute('role', 'menuitem');
      b.tabIndex = -1;
      b.textContent = a.label;
      if (a.disabled) b.disabled = true;
      b.addEventListener('click', () => { closeMenu(true); a.node.click(); });
      el.append(b);
      items.push(b);
    };
    plain.forEach(add);
    if (plain.length && danger.length) { const hr = document.createElement('hr'); hr.className = 'tc-menu-sep'; hr.setAttribute('role', 'separator'); el.append(hr); }
    danger.forEach(add);
    el.addEventListener('keydown', e => {
      if (e.key === 'ArrowDown') { e.preventDefault(); focusItem(1); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); focusItem(-1); }
      else if (e.key === 'Home') { e.preventDefault(); focusItem('first'); }
      else if (e.key === 'End') { e.preventDefault(); focusItem('last'); }
      else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); closeMenu(true); }
      else if (e.key === 'Tab') { closeMenu(true); }
    });
    el.style.left = '0px';
    el.style.top = '0px';
    el.style.visibility = 'hidden';
    body().append(el);
    const w = el.offsetWidth, h = el.offsetHeight, vw = window.innerWidth, vh = window.innerHeight;
    const left = clamp(x, 8, Math.max(8, vw - w - 8)), top = clamp(y, 8, Math.max(8, vh - h - 8));
    el.style.left = left + 'px';
    el.style.top = top + 'px';
    el.style.transformOrigin = (x - left) + 'px ' + (y - top) + 'px';
    el.style.visibility = '';
    menu = { el, target, opener, items };
    const node = target.node;
    if (how !== 'hold') { const g = grownScale(node); animator(node).to([g, g, 0, 0], POINTER.press); }
    document.addEventListener('pointerdown', outside, true);
    window.addEventListener('scroll', closeOnScroll, true);
    window.addEventListener('resize', closeQuiet);
    window.addEventListener('blur', closeQuiet);
    focusItem('first');
    return el;
  }

  function onContextMenu(e) {
    if (menu && menu.el.contains(e.target)) { e.preventDefault(); return; }
    if (!active() || e.shiftKey) return;
    const sel = window.getSelection && window.getSelection();
    if (sel && !sel.isCollapsed && String(sel).trim()) return;
    if (hold) { // the browser's long-press menu arrived first: take over from the hold timer
      const t = hold.target;
      clearTimeout(hold.timer);
      body().classList.remove('tc-holding');
      hold = null;
      e.preventDefault();
      muteClickUntil = performance.now() + 700;
      openMenu(t, e.clientX, e.clientY, 'hold');
      return;
    }
    const target = menuTarget(e.target);
    if (!target) return;
    e.preventDefault();
    if (e.button === -1 || (!e.clientX && !e.clientY)) { // keyboard (Menu key) on some browsers
      const r = target.node.getBoundingClientRect();
      openMenu(target, r.left + 16, r.top + Math.min(r.height, 40), 'key');
      return;
    }
    openMenu(target, e.clientX, e.clientY, 'click');
  }

  function onHoldStart(e) {
    if (!active() || !e.isPrimary || e.button !== 0 || hold) return;
    if (menu && menu.el.contains(e.target)) return;
    const target = menuTarget(e.target);
    if (!target) return;
    hold = { id: e.pointerId, x: e.clientX, y: e.clientY, target, timer: 0 };
    // a finger's hold must not start a text selection or the phone's own callout; a mouse may still select text
    if (e.pointerType !== 'mouse') body().classList.add('tc-holding');
    const node = target.node, s = grownScale(node);
    animator(node).to([s, s, 0, 0], HOLD_GROW.press);
    hold.timer = setTimeout(() => {
      if (!hold) return;
      const h = hold;
      hold = null;
      body().classList.remove('tc-holding');
      muteClickUntil = performance.now() + 700;
      try { navigator.vibrate?.(8); } catch (err) { /* no haptics */ }
      openMenu(h.target, h.x, h.y, 'hold');
    }, HOLD_MS);
  }
  function onHoldMove(e) {
    if (hold && e.pointerId === hold.id && Math.hypot(e.clientX - hold.x, e.clientY - hold.y) > STRAY) holdCancel();
  }
  function onHoldEnd(e) { if (hold && e.pointerId === hold.id) holdCancel(); }
  function onClickCapture(e) {
    if (performance.now() < muteClickUntil && !(menu && menu.el.contains(e.target))) { muteClickUntil = 0; e.preventDefault(); e.stopPropagation(); }
  }
  function onKeyMenu(e) {
    if (!(e.key === 'ContextMenu' || (e.key === 'F10' && e.shiftKey))) return;
    if (!active() || (menu && menu.el.contains(e.target))) return;
    const target = menuTarget(document.activeElement);
    if (!target) return;
    e.preventDefault();
    const r = (document.activeElement || target.node).getBoundingClientRect();
    openMenu(target, r.left + 12, r.bottom + 4, 'key');
  }

  // ---------- scan ----------

  let queued = 0;
  function scan() {
    queued = 0;
    if (!active()) return;
    document.querySelectorAll(ROOTS).forEach(root => {
      root.querySelectorAll('label.check-field > input[type="checkbox"]:not([data-tc])').forEach(makeSwitch);
      root.querySelectorAll('input[type="number"][min][max]:not([data-tc])').forEach(makeSlider);
    });
    sliders.forEach(syncSlider);
  }
  const queue = () => { if (!queued) queued = requestAnimationFrame(scan); };

  function start() {
    const b = body();
    if (!b || b.getAttribute('data-role') !== 'teacher') return false;
    document.addEventListener('pointerdown', pressStart, true);
    document.addEventListener('keydown', keyPress, true);
    document.addEventListener('focusout', () => keyUp(), true);
    document.addEventListener('contextmenu', onContextMenu);
    document.addEventListener('pointerdown', onHoldStart);
    document.addEventListener('pointermove', onHoldMove, { passive: true });
    document.addEventListener('pointerup', onHoldEnd);
    document.addEventListener('pointercancel', onHoldEnd);
    document.addEventListener('click', onClickCapture, true);
    document.addEventListener('keydown', onKeyMenu);
    window.addEventListener('blur', () => { pressEnd(); keyLift(); holdCancel(); });
    new MutationObserver(queue).observe(b, { childList: true, subtree: true });
    new MutationObserver(queue).observe(b, { attributes: true, attributeFilter: ['class'] });
    setInterval(() => { if (sliders.size && !document.hidden) sliders.forEach(syncSlider); }, 800);
    scan();
    return true;
  }

  window.TeacherControls = {
    isConfirmation, isDestructive, sliderRange, stepValue, fraction, actionLabel, collectActions, menuTarget,
    scan, openMenu, closeMenu, get menuOpen() { return !!menu; },
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, { once: true });
  else start();
})();
