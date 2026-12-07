'use strict';
/*
 * Teacher fields (docs/design/glisse-components-analysis-2026-12-07.md, K1 and K2). Teacher pages only.
 *
 *  K1  "/" finds: outside a text field, "/" puts the cursor in the screen's search box (a field labelled …검색,
 *      …찾기, or the student search box). The box shows a small "/" key while it is empty and not in use, as on
 *      glisse's Search Field. In an open dialog it looks in the dialog.
 *  K2  Clear: a one-line text field (title, name, search) that holds text shows a × at its end while it is in use.
 *      × empties it and turns into "되돌리기" for a few seconds, which puts the text back. The clearing is done the
 *      way typing is (an input event, and the browser's own undo, Ctrl+Z, also brings it back), so the page's code
 *      runs as it would for a teacher deleting the text by hand. Longer writing (feedback, notices) is a textarea and
 *      gets no ×: emptying it by one tap would lose too much.
 *
 * One × and one "/" mark move to the field they serve, placed just after it or after its <label> (absolutely
 * positioned, so the page's layout does not move; outside the label, so the field's name stays the same). Neither
 * is in the tab order: they only save steps a keyboard already has (Ctrl+A, Delete; Tab to the box).
 *
 * Reference: glisse (github.com/0kzh/glisse, MIT) Input and Search Field, for the behaviour only; no code was copied.
 */
(function () {
  const body = () => document.body;
  const teacher = () => { const b = body(); return !!b && b.getAttribute('data-role') === 'teacher'; };

  // ---------- which fields (pure, tested) ----------

  const TEXT_TYPES = new Set(['', 'text', 'search', 'email', 'url', 'tel']);
  const SEARCH_WORDS = /검색|찾기|찾아/;
  /** A one-line field the teacher types words into (not a number, date, password or a picker's own box). */
  function isClearable(field) {
    if (!field || field.tagName !== 'INPUT') return false;
    if (!TEXT_TYPES.has((field.getAttribute('type') || '').toLowerCase())) return false;
    if (field.readOnly || field.disabled) return false;
    if (field.closest('.tc-combo, [data-no-clear]')) return false;
    return true;
  }
  /** The words that name a field: its label, aria-label and placeholder. */
  function nameOf(field) {
    const label = field.labels && field.labels[0] ? field.labels[0].textContent : '';
    return [label, field.getAttribute('aria-label') || '', field.getAttribute('placeholder') || ''].join(' ').replace(/\s+/g, ' ').trim();
  }
  /** A box "/" should go to: a search field by type or by its name, or the student search box. */
  function isSearchBox(field) {
    if (!field || field.tagName !== 'INPUT' || field.disabled || field.readOnly) return false;
    if (field.closest('.tc-combo')) return field.getAttribute('role') === 'combobox';
    const type = (field.getAttribute('type') || '').toLowerCase();
    if (type === 'search') return true;
    return TEXT_TYPES.has(type) && SEARCH_WORDS.test(nameOf(field));
  }
  /** Should "/" be left alone here: typing in a field, a key combination, or text being composed (Hangul). */
  function typing(target, e) {
    if (e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return true;
    if (!target || !target.closest) return false;
    return !!target.closest('input, textarea, select, [contenteditable=""], [contenteditable="true"]');
  }
  const shown = el => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden';

  /** The search box "/" would go to on the screen now: in an open dialog if there is one, else in the page. */
  function searchBox() {
    const dialogs = Array.from(document.querySelectorAll('dialog[open]'));
    const scope = dialogs.length ? dialogs[dialogs.length - 1] : document.getElementById('workspace');
    if (!scope) return null;
    return Array.from(scope.querySelectorAll('input')).find(f => isSearchBox(f) && shown(f)) || null;
  }

  // ---------- the marks that move to a field ----------

  const clearBtn = document.createElement('button');
  clearBtn.type = 'button';
  clearBtn.className = 'tc-clear';
  clearBtn.tabIndex = -1;
  const keyMark = document.createElement('kbd');
  keyMark.className = 'tc-slash';
  keyMark.textContent = '/';
  keyMark.setAttribute('aria-hidden', 'true');
  let clearFor = null, undo = null, undoTimer = 0, slashFor = null;

  /**
   * Put a mark at the field's right end. It goes just after the field, or after the field's <label> when the field
   * sits in one, so the label's words (the field's spoken name, and what the page reads from it) stay the same.
   */
  function placeAfter(mark, field) {
    const anchor = field.closest('label') || field;
    if (mark.previousElementSibling !== anchor) anchor.after(mark);
    const parent = mark.offsetParent;
    if (!parent) return;
    const f = field.getBoundingClientRect(), p = parent.getBoundingClientRect();
    const w = mark.offsetWidth || 28, h = mark.offsetHeight || 28;
    const room = field.closest('.tc-combo') ? 38 : 8;   // the student search box has its caret at the end
    mark.style.left = Math.round(f.right - p.left - parent.clientLeft + parent.scrollLeft - w - room) + 'px';
    mark.style.top = Math.round(f.top - p.top - parent.clientTop + parent.scrollTop + (f.height - h) / 2) + 'px';
  }
  function setClearLook(isUndo) {
    clearBtn.classList.toggle('is-undo', isUndo);
    clearBtn.textContent = isUndo ? '되돌리기' : '';
    clearBtn.setAttribute('aria-label', isUndo ? '지운 글 되돌리기' : '글 지우기');
    clearBtn.title = isUndo ? '지운 글 되돌리기' : '글 지우기';
  }
  setClearLook(false);

  function hideClear() {
    if (clearFor) clearFor.classList.remove('tc-clearing');
    clearFor = null;
    clearBtn.remove();
  }
  function syncClear() {
    const field = document.activeElement;
    if (!teacher() || !isClearable(field) || !shown(field) || field.offsetWidth < 120) { hideClear(); undo = null; return; }
    if (undo && undo.field !== field) undo = null;
    if (!field.value && !undo) { hideClear(); return; }
    if (clearFor !== field) { hideClear(); clearFor = field; }
    field.classList.add('tc-clearing');
    setClearLook(!!undo && !field.value);
    placeAfter(clearBtn, field);
  }

  /** Replace a field's text the way typing does, so the page hears an input event and Ctrl+Z still works. */
  function replaceText(field, text) {
    field.focus();
    field.select();
    let done = false;
    try { done = text ? document.execCommand('insertText', false, text) : document.execCommand('delete'); } catch (e) { done = false; }
    // typed-like: the browser itself sends change when the cursor leaves, as it does after real typing
    if (!done || field.value !== text) {
      field.value = text;
      field.dispatchEvent(new Event('input', { bubbles: true }));
      field.dispatchEvent(new Event('change', { bubbles: true }));
    }
  }

  // Pressing the mark must not take the cursor out of the field.
  clearBtn.addEventListener('pointerdown', e => e.preventDefault());
  clearBtn.addEventListener('mousedown', e => e.preventDefault());
  clearBtn.addEventListener('click', () => {
    const field = clearFor;
    if (!field) return;
    clearTimeout(undoTimer);
    if (undo && !field.value) {
      const text = undo.text;
      undo = null;
      replaceText(field, text);
    } else {
      undo = { field, text: field.value };
      replaceText(field, '');
      undoTimer = setTimeout(() => { undo = null; syncClear(); }, 5000);
    }
    syncClear();
  });

  function syncSlash() {
    const box = teacher() ? searchBox() : null;
    const want = box && !box.value && document.activeElement !== box && box.offsetWidth >= 120 ? box : null;
    if (slashFor && slashFor !== want) slashFor.removeAttribute('aria-keyshortcuts');
    slashFor = want;
    if (!want) { keyMark.remove(); return; }
    want.setAttribute('aria-keyshortcuts', '/');
    placeAfter(keyMark, want);
  }

  let frame = 0;
  const queue = () => { if (!frame) frame = requestAnimationFrame(() => { frame = 0; syncClear(); syncSlash(); }); };

  function start() {
    if (!teacher()) return false;
    document.addEventListener('keydown', e => {
      if (e.key !== '/' || e.defaultPrevented || typing(e.target, e)) return;
      const box = searchBox();
      if (!box) return;
      e.preventDefault();
      box.focus();
      if (box.select) box.select();
    });
    document.addEventListener('focusin', queue);
    document.addEventListener('focusout', () => setTimeout(queue, 0));
    document.addEventListener('input', queue, true);
    window.addEventListener('resize', queue);
    window.addEventListener('scroll', queue, { passive: true, capture: true });
    new MutationObserver(records => {
      // the marks' own moves are not page changes
      if (records.every(r => Array.from(r.addedNodes).concat(Array.from(r.removedNodes)).every(n => n === clearBtn || n === keyMark))) return;
      queue();
    }).observe(body(), { childList: true, subtree: true, attributes: true, attributeFilter: ['class', 'hidden', 'open'] });
    queue();
    return true;
  }

  window.TeacherFields = { isClearable, isSearchBox, nameOf, typing };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, { once: true });
  else start();
})();
