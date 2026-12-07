'use strict';
/*
 * Teacher glass parts (docs/design/glisse-components-analysis-2026-12-07.md, H1, H2, H4). Teacher pages only.
 *
 *  H1  Segment lens: the tab rows (평가 과제 / 일반 과제 / 퀘스트 and every other teacherTabs row) and the calendar's
 *      주 / 월 / 년 switch get one glass lens that slides to the chosen item. Pressing an item lifts the lens and moves
 *      it there at once; dragging along the row carries it, and letting go over another item chooses that item. The
 *      tab rows are redrawn on every choice, so the lens remembers where it was (for 4s) and slides on from there.
 *  H2  Student search: a <select> of students ("12 김민수") becomes a search box: a few letters of the name, the
 *      number or the initial consonants (ㄱㅁㅅ) narrow the list. The select stays in the page, hidden, and keeps the
 *      value: choosing writes it and fires its input and change events, so the page's own code runs as before.
 *  H4  Grading sheet: at 760px and narrower the grading panel (scores, feedback, save buttons) becomes a sheet at the
 *      bottom of the screen. Folded it shows one line ("채점 · 합계 7점"); tap or drag the handle to open it half or
 *      nearly full height, so the answer stays readable above it. Its height is kept for the next student.
 *
 * Reference: glisse (github.com/0kzh/glisse, MIT): Segmented Control, Combobox and Sheet, for the behaviour and the
 * values (spring curves, detents, sizes); no code was copied. Off for the app's high contrast theme except the
 * student search, which keeps working there with plain colours. No motion with reduced motion.
 */
(function () {
  const reducedMotion = () => { try { return matchMedia('(prefers-reduced-motion: reduce)').matches; } catch (e) { return false; } };
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
  const body = () => document.body;
  function teacher() { const b = body(); return !!b && b.getAttribute('data-role') === 'teacher'; }
  function glass() {
    const b = body();
    return teacher() && !b.classList.contains('theme-high-contrast') && (b.classList.contains('teacher-app-view') || b.classList.contains('dashboard-view'));
  }
  const lens = (node, on) => { try { const L = window.TeacherGlassLens; if (L) on ? L.attach?.(node) : L.detach?.(node); } catch (e) { /* a nicety */ } };
  const fire = (node, types) => types.forEach(t => node.dispatchEvent(new Event(t, { bubbles: true })));

  // ---------- H2 matching (pure, tested) ----------

  const CHO = 'ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ';
  /** 김민수 → ㄱㅁㅅ; other characters stay as they are. */
  function initials(text) {
    return Array.from(String(text || ''), ch => {
      const c = ch.charCodeAt(0) - 0xac00;
      return c >= 0 && c < 11172 ? CHO[Math.floor(c / 588)] : ch;
    }).join('');
  }
  const norm = text => String(text || '').toLowerCase().replace(/[\s·.\-_,()]/g, '');
  /** Does an option ("12 김민수") match what was typed: part of the name or number, or its initial consonants. */
  function matches(text, query) {
    const q = norm(query);
    if (!q) return true;
    const t = norm(text);
    if (t.includes(q)) return true;
    return /^[ㄱ-ㅎ]+$/.test(q) && initials(t).includes(q);
  }
  /** A select whose label speaks of 학생 and whose options are mostly "번호 이름", with at least 6 students. */
  function isStudentPicker(labelText, optionTexts) {
    if (!/학생/.test(String(labelText || ''))) return false;
    const named = optionTexts.filter(t => String(t).trim());
    const people = named.filter(t => /^\s*\d{1,3}\s*(번|·|\.)?\s*[가-힣A-Za-z]/.test(t));
    return people.length >= 6 && people.length >= named.length * 0.6;
  }

  // ---------- H1 segment lens ----------

  const SEGMENTS = '.teacher-tabs[role="tablist"], .tcal-switch[role="radiogroup"]';
  const ITEMS = '[role="tab"], [role="radio"]';
  const REMEMBER_MS = 4000;
  const SLIDE_MS = 510;
  // the same move spring as --tc-ease-move in teacher-controls.css (glisse 1000/80), sampled at 24 steps
  const MOVE = [0, .205, .403, .559, .675, .761, .824, .871, .905, .93, .949, .962, .972, .981, .986, .99, .992, .994, .996, .997, .998, .998, .999, .999, 1];
  const memory = new Map();   // row key → { from, to, at }: the slide under way, so a redrawn row goes on from there
  const segs = new Set();
  const segKey = bar => (bar.getAttribute('aria-label') || '') + '|' + (bar.classList.contains('tcal-switch') ? 'cal' : 'tabs');
  const chosen = bar => bar.querySelector('[aria-selected="true"], [aria-checked="true"]');
  const box = el => ({ x: el.offsetLeft, y: el.offsetTop, w: el.offsetWidth, h: el.offsetHeight });

  /** Where a remembered slide has got to now (px), along the move spring. */
  function slideAt(m, now) {
    const t = clamp((now - m.at) / SLIDE_MS, 0, 1) * (MOVE.length - 1), i = Math.floor(t), f = t - i;
    const e = i >= MOVE.length - 1 ? 1 : MOVE[i] + (MOVE[i + 1] - MOVE[i]) * f;
    const mix = k => m.from[k] + (m.to[k] - m.from[k]) * e;
    return { x: mix('x'), y: mix('y'), w: mix('w'), h: mix('h') };
  }

  function place(seg, r, instant) {
    if (!r) return;
    const now = performance.now(), m = memory.get(seg.key);
    const from = instant || !m ? r : slideAt(m, now);
    const L = seg.lens;
    if (instant || reducedMotion()) L.classList.add('is-instant');
    L.style.setProperty('--tc-seg-x', r.x + 'px');
    L.style.setProperty('--tc-seg-y', r.y + 'px');
    L.style.setProperty('--tc-seg-w', r.w + 'px');
    L.style.setProperty('--tc-seg-h', r.h + 'px');
    L.classList.add('is-placed');
    if (L.classList.contains('is-instant')) { void L.offsetWidth; L.classList.remove('is-instant'); }
    memory.set(seg.key, { from, to: { x: r.x, y: r.y, w: r.w, h: r.h }, at: now });
  }
  const toChosen = (seg, instant) => { const c = chosen(seg.bar); if (c && c.offsetWidth) place(seg, box(c), instant); };

  /** The item under a pointer: the one on the same line whose middle is nearest. */
  function itemAt(bar, x, y) {
    let best = null, gap = Infinity;
    bar.querySelectorAll(ITEMS).forEach(item => {
      const r = item.getBoundingClientRect();
      if (!r.width || y < r.top - 12 || y > r.bottom + 12) return;
      const d = Math.abs(x - (r.left + r.width / 2));
      if (d < gap) { gap = d; best = item; }
    });
    return best;
  }

  function makeSegment(bar) {
    if (bar.dataset.tcSeg) return;
    if (bar.querySelectorAll(ITEMS).length < 2) return;
    bar.dataset.tcSeg = '1';
    const L = document.createElement('span');
    L.className = 'tc-seg-lens';
    L.setAttribute('aria-hidden', 'true');
    bar.prepend(L);
    bar.classList.add('tc-seg');
    const seg = { bar, lens: L, key: segKey(bar), drag: null };
    segs.add(seg);
    const before = memory.get(seg.key);
    if (before && performance.now() - before.at < REMEMBER_MS) {
      place(seg, slideAt(before, performance.now()), true);
      requestAnimationFrame(() => toChosen(seg, false));
    } else toChosen(seg, true);

    // a real change of size (window, font) puts the lens in place at once; the call every observer makes when it
    // starts is skipped, or it would cut short the slide begun above
    let size = bar.offsetWidth + 'x' + bar.offsetHeight;
    if (typeof ResizeObserver === 'function') new ResizeObserver(() => {
      const now = bar.offsetWidth + 'x' + bar.offsetHeight;
      if (now === size) return;
      size = now;
      if (!seg.drag) toChosen(seg, true);
    }).observe(bar);
    new MutationObserver(() => { if (!seg.drag) toChosen(seg, false); })
      .observe(bar, { subtree: true, attributes: true, attributeFilter: ['aria-selected', 'aria-checked'] });

    // choosing redraws the row; a choice made long after the lens came to rest (keyboard, a slow click) would find
    // the memory gone, so it is renewed here. A press already started a slide, which is left to run.
    bar.addEventListener('click', e => {
      if (!e.target.closest || !e.target.closest(ITEMS)) return;
      const m = memory.get(seg.key), now = performance.now();
      if (m && now - m.at >= SLIDE_MS) memory.set(seg.key, { from: m.to, to: m.to, at: now });
    }, true);

    const lift = on => { L.classList.toggle('is-lifted', on); lens(L, on); };
    bar.addEventListener('pointerdown', e => {
      if (e.button !== 0 || !glass()) return;
      const item = e.target.closest && e.target.closest(ITEMS);
      if (!item || !bar.contains(item) || item.disabled) return;
      seg.drag = { id: e.pointerId, from: item, over: item };
      lift(true);
      place(seg, box(item), false);
      const move = ev => {
        if (!seg.drag || ev.pointerId !== seg.drag.id) return;
        const over = itemAt(bar, ev.clientX, ev.clientY);
        if (over && over !== seg.drag.over) { seg.drag.over = over; place(seg, box(over), false); }
      };
      const end = ev => {
        if (!seg.drag || (ev && ev.pointerId !== seg.drag.id)) return;
        const d = seg.drag;
        seg.drag = null;
        window.removeEventListener('pointermove', move);
        window.removeEventListener('pointerup', end);
        window.removeEventListener('pointercancel', end);
        lift(false);
        const over = ev && ev.type === 'pointerup' ? itemAt(bar, ev.clientX, ev.clientY) : null;
        // a press and release on the same item is an ordinary click; a drag onto another item chooses it here
        if (over && over !== d.from && !over.disabled) over.click();
        else if (!over || over !== d.from) toChosen(seg, false);
      };
      window.addEventListener('pointermove', move);
      window.addEventListener('pointerup', end);
      window.addEventListener('pointercancel', end);
    });
  }

  // ---------- H2 student search ----------

  let comboSerial = 0;
  const combos = new Set();
  function labelTextOf(select) {
    const label = select.closest('label');
    if (!label) return select.getAttribute('aria-label') || '';
    return Array.from(label.childNodes).filter(n => n !== select && !(n.querySelector && n.querySelector('select'))).map(n => n.textContent).join(' ');
  }
  const optionList = select => Array.from(select.options).filter(o => !o.disabled || o.selected);

  function syncCombo(c) {
    if (!c.select.isConnected) { combos.delete(c); return; }
    c.input.disabled = c.select.disabled;
    if (c.open || document.activeElement === c.input) return;
    const o = c.select.options[c.select.selectedIndex];
    c.input.value = o && o.value !== '' ? o.text : '';
    c.input.placeholder = o && o.value === '' && o.text ? o.text + ' · 이름이나 초성으로 찾기' : '이름·번호·초성으로 찾기';
  }

  function makeCombo(select) {
    if (select.dataset.tcCombo || select.multiple) return;
    if (!isStudentPicker(labelTextOf(select), Array.from(select.options).map(o => o.text))) return;
    select.dataset.tcCombo = '1';
    const n = ++comboSerial;
    const wrap = document.createElement('span');
    wrap.className = 'tc-combo';
    const input = document.createElement('input');
    input.type = 'text';
    input.setAttribute('role', 'combobox');
    input.setAttribute('aria-autocomplete', 'list');
    input.setAttribute('aria-expanded', 'false');
    input.setAttribute('aria-controls', 'tc-combo-' + n);
    input.autocomplete = 'off';
    input.spellcheck = false;
    const list = document.createElement('ul');
    list.id = 'tc-combo-' + n;
    list.className = 'tc-combo-list';
    list.setAttribute('role', 'listbox');
    list.hidden = true;
    const caret = document.createElement('span');
    caret.className = 'tc-combo-caret';
    caret.setAttribute('aria-hidden', 'true');
    wrap.append(input, caret, list);
    select.before(wrap);
    select.classList.add('tc-combo-native');
    select.tabIndex = -1;
    select.setAttribute('aria-hidden', 'true');
    const c = { select, input, list, open: false, shown: [], active: -1 };
    combos.add(c);

    const setActive = i => {
      c.active = i;
      Array.from(list.children).forEach((li, k) => li.setAttribute('aria-selected', String(k === i)));
      const li = list.children[i];
      if (li) { input.setAttribute('aria-activedescendant', li.id); li.scrollIntoView?.({ block: 'nearest' }); }
      else input.removeAttribute('aria-activedescendant');
    };
    const draw = query => {
      c.shown = optionList(select).filter(o => (o.value === '' ? !query : matches(o.text, query)));
      list.replaceChildren(...c.shown.map((o, k) => {
        const li = document.createElement('li');
        li.id = 'tc-combo-' + n + '-' + k;
        li.setAttribute('role', 'option');
        li.className = 'tc-combo-option' + (o.value === select.value ? ' is-current' : '');
        li.textContent = o.text;
        return li;
      }));
      if (!c.shown.length) {
        const li = document.createElement('li');
        li.className = 'tc-combo-empty';
        li.setAttribute('aria-hidden', 'true');
        li.textContent = '찾는 학생이 없습니다';
        list.append(li);
      }
      const current = c.shown.findIndex(o => o.value === select.value);
      setActive(query ? (c.shown.length ? 0 : -1) : current);
    };
    const openList = query => {
      draw(query);
      c.open = true;
      list.hidden = false;
      input.setAttribute('aria-expanded', 'true');
      wrap.classList.add('is-open');
    };
    const closeList = restore => {
      c.open = false;
      list.hidden = true;
      input.setAttribute('aria-expanded', 'false');
      input.removeAttribute('aria-activedescendant');
      wrap.classList.remove('is-open');
      if (restore) syncCombo(c);
    };
    const choose = o => {
      if (!o) return;
      const changed = select.value !== o.value;
      select.value = o.value;
      closeList(false);
      input.value = o.value === '' ? '' : o.text;
      if (changed) fire(select, ['input', 'change']);
      syncCombo(c);
    };
    input.addEventListener('focus', () => { input.select(); openList(''); });
    input.addEventListener('click', () => { if (!c.open) openList(''); });
    input.addEventListener('input', () => openList(input.value));
    input.addEventListener('keydown', e => {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        if (!c.open) { openList(''); return; }
        if (!c.shown.length) return;
        setActive(c.active < 0 ? 0 : clamp(c.active + (e.key === 'ArrowDown' ? 1 : -1), 0, c.shown.length - 1));
      } else if (e.key === 'Enter') {
        if (c.open && c.active >= 0) { e.preventDefault(); choose(c.shown[c.active]); }
      } else if (e.key === 'Escape') {
        if (c.open) { e.preventDefault(); e.stopPropagation(); closeList(true); input.select(); }
      } else if (e.key === 'Tab') closeList(true);
    });
    input.addEventListener('blur', () => setTimeout(() => { if (document.activeElement !== input) closeList(true); }, 0));
    list.addEventListener('pointerdown', e => e.preventDefault());   // keep the focus in the box
    list.addEventListener('click', e => {
      const li = e.target.closest && e.target.closest('[role="option"]');
      if (li) choose(c.shown[Array.prototype.indexOf.call(list.children, li)]);
    });
    select.addEventListener('change', () => syncCombo(c));
    // code that puts the cursor on the page's own select lands in the search box instead
    select.addEventListener('focus', () => input.focus());
    new MutationObserver(() => { if (c.open) draw(input.value); else syncCombo(c); }).observe(select, { childList: true, subtree: true, characterData: true });
    syncCombo(c);
  }

  // ---------- H4 grading sheet ----------

  const SHEET_MQ = '(max-width: 760px)';
  const PEEK = 64;
  let lastDetent = 'peek';
  const sheets = new Set();
  const narrow = () => { try { return matchMedia(SHEET_MQ).matches; } catch (e) { return false; } };
  /**
   * Height in px of each resting place for a window this tall. `top` is the lowest point the sheet may reach up to:
   * the bottom of the top bar while it is on screen (it scrolls away on phones and is drawn above the page).
   */
  function detents(vh, top = 0) {
    const full = vh - 8 - Math.max(8, Math.round(top) + 8);
    return { peek: PEEK, half: Math.max(PEEK, Math.min(Math.round(vh * 0.5), full)), full: Math.max(PEEK, full) };
  }
  const topLimit = () => { const h = document.querySelector('.app-header'); const r = h && h.getBoundingClientRect(); return r && r.bottom > 0 ? r.bottom : 0; };
  /** Where a let-go sheet settles: the resting place nearest to where it was heading (velocity in px/s, + = up). */
  function settle(height, velocity, vh, top = 0) {
    const d = detents(vh, top), aim = height + velocity * 0.18;
    return Object.keys(d).reduce((best, k) => (Math.abs(d[k] - aim) < Math.abs(d[best] - aim) ? k : best), 'peek');
  }

  function sheetSummary(pane) {
    const sum = Array.from(pane.querySelectorAll('p')).find(p => !p.hidden && /^합계\s/.test(p.textContent.trim()));
    return sum ? '채점 · ' + sum.textContent.trim() : '채점';
  }

  function setDetent(sh, name, instant) {
    const d = detents(window.innerHeight, topLimit())[name];
    sh.detent = name;
    lastDetent = name;
    const P = sh.pane;
    if (instant || reducedMotion()) P.classList.add('is-instant');
    P.style.setProperty('--tc-sheet-h', d + 'px');
    P.dataset.detent = name;
    if (P.classList.contains('is-instant')) { void P.offsetWidth; P.classList.remove('is-instant'); }
    sh.handle.setAttribute('aria-expanded', String(name !== 'peek'));
    nameHandle(sh);
    inertRest(sh);
  }
  function nameHandle(sh) {
    sh.handle.setAttribute('aria-label', (sh.detent === 'peek' ? '채점 판 펼치기' : '채점 판 접기') + (sh.summary ? ', ' + sh.summary : ''));
  }
  function inertRest(sh) {
    const folded = sh.on && sh.detent === 'peek';
    Array.from(sh.pane.children).forEach(ch => { if (ch !== sh.handle) ch.inert = folded; });
  }
  function sheetMode(sh, on) {
    sh.on = on;
    sh.pane.classList.toggle('tc-sheet', on);
    if (on) { sh.pane.setAttribute('role', 'region'); sh.pane.setAttribute('aria-label', '채점 판'); setDetent(sh, lastDetent, true); }
    else { sh.pane.removeAttribute('role'); sh.pane.removeAttribute('aria-label'); sh.pane.style.removeProperty('--tc-sheet-h'); inertRest(sh); }
  }

  function makeSheet(pane) {
    if (pane.dataset.tcSheet) return;
    pane.dataset.tcSheet = '1';
    const handle = document.createElement('button');
    handle.type = 'button';
    handle.className = 'tc-sheet-handle';
    // The visible line comes from data-title through CSS, not from text in the button: gradeView switches off every
    // button whose text says 채점 when the teacher may not grade, and the handle must keep opening the sheet.
    const grip = document.createElement('span'); grip.className = 'tc-sheet-grip'; grip.setAttribute('aria-hidden', 'true');
    handle.append(grip);
    pane.prepend(handle);
    const sh = { pane, handle, on: false, detent: 'peek', drag: null, muteUntil: 0, summary: '' };
    sheets.add(sh);
    const retitle = () => {
      const t = sheetSummary(pane);
      if (t === sh.summary) return;
      sh.summary = t;
      handle.dataset.title = t;
      nameHandle(sh);
    };
    retitle();
    new MutationObserver(() => {
      retitle();
      if (sh.on) inertRest(sh);
      if (handle.disabled) handle.disabled = false;   // see above: the handle only opens and folds the sheet
    }).observe(pane, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['disabled'] });

    handle.addEventListener('click', () => {
      if (!sh.on || performance.now() < sh.muteUntil) return;
      setDetent(sh, sh.detent === 'peek' ? 'half' : 'peek');
    });
    handle.addEventListener('pointerdown', e => {
      if (!sh.on || e.button !== 0) return;
      sh.drag = { id: e.pointerId, y: e.clientY, h: pane.getBoundingClientRect().height, last: e.clientY, t: performance.now(), v: 0, moved: false };
      try { handle.setPointerCapture(e.pointerId); } catch (err) { /* ends on pointerup anyway */ }
    });
    handle.addEventListener('pointermove', e => {
      const d = sh.drag;
      if (!d || e.pointerId !== d.id) return;
      if (!d.moved && Math.abs(e.clientY - d.y) < 6) return;
      d.moved = true;
      const now = performance.now(), dt = Math.max(1, now - d.t);
      d.v = (d.last - e.clientY) / dt * 1000;   // px/s, + = up
      d.last = e.clientY; d.t = now;
      const all = detents(window.innerHeight, topLimit());
      pane.classList.add('is-dragging');
      pane.style.setProperty('--tc-sheet-h', clamp(d.h + (d.y - e.clientY), all.peek, all.full) + 'px');
    });
    const end = e => {
      const d = sh.drag;
      if (!d || (e && e.pointerId !== d.id)) return;
      sh.drag = null;
      pane.classList.remove('is-dragging');
      if (!d.moved) return;
      sh.muteUntil = performance.now() + 400;
      setDetent(sh, settle(pane.getBoundingClientRect().height, d.v, window.innerHeight, topLimit()));
    };
    handle.addEventListener('pointerup', end);
    handle.addEventListener('pointercancel', end);
    pane.addEventListener('keydown', e => {
      if (e.key === 'Escape' && sh.on && sh.detent !== 'peek') { e.stopPropagation(); setDetent(sh, 'peek'); handle.focus(); }
    });
    sheetMode(sh, glass() && narrow());
  }

  function syncSheets() {
    let any = false;
    sheets.forEach(sh => {
      if (!sh.pane.isConnected) { sheets.delete(sh); return; }
      const want = glass() && narrow();
      if (want !== sh.on) sheetMode(sh, want);
      if (sh.on) any = true;
    });
    body().classList.toggle('tc-sheet-on', any);
  }

  // ---------- scan ----------

  let queued = 0;
  function scan() {
    queued = 0;
    if (!teacher()) return;
    document.querySelectorAll('#workspace select:not([data-tc-combo]), dialog select:not([data-tc-combo])').forEach(makeCombo);
    combos.forEach(syncCombo);
    if (glass()) {
      document.querySelectorAll(SEGMENTS).forEach(makeSegment);
      document.querySelectorAll('#workspace .grading-rubric-pane:not([data-tc-sheet])').forEach(makeSheet);
    }
    segs.forEach(seg => { if (!seg.bar.isConnected) segs.delete(seg); });
    syncSheets();
  }
  const queue = () => { if (!queued) queued = requestAnimationFrame(scan); };

  function start() {
    if (!teacher()) return false;
    new MutationObserver(queue).observe(body(), { childList: true, subtree: true });
    new MutationObserver(queue).observe(body(), { attributes: true, attributeFilter: ['class'] });
    try { matchMedia(SHEET_MQ).addEventListener('change', queue); } catch (e) { /* the resize below still catches it */ }
    window.addEventListener('resize', () => { queue(); sheets.forEach(sh => { if (sh.on) setDetent(sh, sh.detent, true); }); });
    // the top bar scrolls away on phones: a sheet opened to full follows it up (and back down)
    let scrollFrame = 0;
    window.addEventListener('scroll', () => {
      if (scrollFrame) return;
      scrollFrame = requestAnimationFrame(() => { scrollFrame = 0; sheets.forEach(sh => { if (sh.on && sh.detent === 'full' && !sh.drag) setDetent(sh, 'full', true); }); });
    }, { passive: true });
    setInterval(() => { if (combos.size && !document.hidden) combos.forEach(syncCombo); }, 800);
    scan();
    return true;
  }

  window.TeacherGlassParts = { initials, matches, isStudentPicker, detents, settle, slideAt, scan };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, { once: true });
  else start();
})();
