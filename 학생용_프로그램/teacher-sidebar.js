'use strict';
/*
 * Teacher card menu: the side list of one screen's cards.
 *
 * The top menu stays as it is. On a teacher screen whose page is a column of two or
 * more cards, this adds a list of those cards beside the page, under the screen's own
 * name. Choosing one shows only that card; the others are hidden until chosen, so the
 * page no longer has to be scrolled from one card to the next. '전체 보기' at the end
 * shows them all again as one page.
 *
 * Reference: the Sidebar and Glass pages of glisse (github.com/0kzh/glisse, MIT).
 * Glisse is a React library, so only its feel was used: a selected row with a sub
 * list under it, and a frosted ("regular") glass for the menu against the darker
 * glass of the page. No glisse code, class names or values were copied.
 *
 * Rules
 * - Only the top-level cards are listed (the children of the screen's
 *   .workspace-content / .utility-view that hold an h2). Headings inside a card, such
 *   as a form's parts, stay with their card and its buttons.
 * - The choice is kept per screen while the page is open. When the screen redraws its
 *   cards (a save, a class change, a timer) the card with the same title stays chosen.
 * - A card that appears on the same screen (an editor the teacher just opened) is shown.
 * - When nothing about the cards changed, the page is left alone (no flicker).
 * - Wide screens (1100px and up): a frosted glass panel at the left of the page.
 *   Narrower screens: the same list as a row of chips above the page.
 *
 * Teacher only: essay.js calls render() from renderPrimaryNav when role is teacher.
 * CSS: teacher-sidebar.css, loaded only by the teacher page. It shows only on
 * body.teacher-app-view (every screen but '오늘') with body.tsb-ready.
 */
(function () {
  const MAX_SECTIONS = 14;
  const OFF = 'tsb-off';
  const STORE = 'thinkgrow-teacher-cards';
  let aside = null, list = null, titleNode = null, groupNode = null;
  let context = { group: '', label: '' };
  let blocks = [];               // [{card, heading, full, text}]
  const chosen = new Map();      // screen label -> chosen card title
  let lastScreen = null, lastTitles = [];
  let wanted = '', wantedTimer = 0;               // a card an action asked for; it wins over a fresh card once
  let watcher = null, watchTimer = 0, painting = false;

  function make(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }
  function body() { return document.body; }
  function workspace() { return document.getElementById('workspace'); }

  // The heading's own words; a count badge inside it ('8명') is left out.
  function headingText(h) {
    const own = Array.from(h.childNodes).filter(n => n.nodeType === 3).map(n => n.textContent).join(' ').replace(/\s+/g, ' ').trim();
    return own || (h.textContent || '').replace(/\s+/g, ' ').trim();
  }
  function visible(h) {
    if (h.closest('dialog, .page-context, .workspace-toolbar, [hidden]')) return false;
    // A card this menu hid still counts.
    return h.getClientRects().length > 0 || !!h.closest('.' + OFF);
  }
  function cardsIn(box) {
    const cards = [];
    Array.from(box.children).forEach(child => {
      if (cards.length >= MAX_SECTIONS || child.hasAttribute('hidden')) return;
      const heading = Array.from(child.querySelectorAll('h2')).find(h => visible(h) && headingText(h));
      if (heading) cards.push({ card: child, heading });
    });
    return cards;
  }
  // The box that holds the screen's cards: the deepest .workspace-content / .utility-view
  // with two or more cards (the assignments screen nests one inside a tab panel).
  function cardBox() {
    const root = workspace();
    if (!root) return null;
    const boxes = Array.from(root.querySelectorAll('.workspace-content, .utility-view'));
    for (let i = boxes.length - 1; i >= 0; i--) if (cardsIn(boxes[i]).length >= 2) return boxes[i];
    return null;
  }
  function collect() {
    const box = cardBox();
    if (!box) return [];
    return cardsIn(box).map(({ card, heading }) => {
      const full = headingText(heading);
      return { card, heading, full, text: full.length > 34 ? full.slice(0, 33) + '…' : full };
    });
  }

  // '전체 보기' is kept in this browser until a card is chosen.
  function readAll() { try { return localStorage.getItem(STORE) === 'all'; } catch (e) { return false; } }
  function writeAll(on) { try { if (on) localStorage.setItem(STORE, 'all'); else localStorage.removeItem(STORE); } catch (e) { /* this visit only */ } }

  // index -1: every card.
  function show(index, { scroll = false } = {}) {
    const all = index < 0 || !blocks[index];
    blocks.forEach((entry, i) => entry.card.classList.toggle(OFF, !all && i !== index));
    writeAll(all);
    if (!all) chosen.set(context.label, blocks[index].full);
    if (list) list.querySelectorAll('.tsb-sub-link').forEach((link, i) => {
      const current = all ? link.classList.contains('tsb-all') : i === index;
      if (current) link.setAttribute('aria-current', 'true'); else link.removeAttribute('aria-current');
    });
    if (scroll) {
      const root = workspace();
      const top = root ? root.getBoundingClientRect().top + window.scrollY - 100 : 0;
      if (window.scrollY > top) window.scrollTo({ top: Math.max(0, top) });
      const current = list && list.querySelector('[aria-current="true"]');
      if (current && current.scrollIntoView) current.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    }
  }
  // A button that sends the teacher to something in a card the menu hid (focus, scroll, #anchor,
  // an opened <details>) shows that card first, so the jump lands on something visible.
  function reveal(el) {
    if (!el || !el.closest || !body().classList.contains('tsb-ready')) return false;
    const off = el.closest('.' + OFF);
    if (!off) return false;
    const index = blocks.findIndex(entry => entry.card === off);
    if (index < 0) return false;
    show(index);
    const current = list && list.querySelector('[aria-current="true"]');
    if (current && current.scrollIntoView) nativeScroll.call(current, { block: 'nearest', inline: 'nearest' });
    return true;
  }
  const nativeFocus = HTMLElement.prototype.focus;
  const nativeScroll = Element.prototype.scrollIntoView;
  HTMLElement.prototype.focus = function (...args) { reveal(this); return nativeFocus.apply(this, args); };
  Element.prototype.scrollIntoView = function (...args) { reveal(this); return nativeScroll.apply(this, args); };
  function revealHash() {
    const id = decodeURIComponent((location.hash || '').slice(1));
    const target = id && document.getElementById(id);
    if (target && reveal(target)) nativeScroll.call(target, { block: 'start' });
  }

  function sameCards(a, b) {
    return a.length === b.length && a.every((entry, i) => entry.card === b[i].card && entry.full === b[i].full);
  }
  function release() {
    blocks.forEach(entry => entry.card.classList.remove(OFF));
    blocks = [];
    if (list) list.replaceChildren();
    body().classList.remove('tsb-ready');
  }

  function paint() {
    if (!aside || painting) return;
    painting = true;
    try {
      const next = body().classList.contains('teacher-app-view') ? collect() : [];
      if (next.length < 2) { release(); return; }
      // Nothing changed about the cards (a status line, a redraw inside a card): leave the page alone.
      if (sameCards(next, blocks) && body().classList.contains('tsb-ready')) return;
      // A card that was not there a moment ago on this screen (an editor just opened) is shown.
      const before = lastScreen === context.label ? lastTitles : [];
      const fresh = before.length ? next.findIndex(entry => !before.includes(entry.full)) : -1;
      blocks.forEach(entry => { if (!next.some(n => n.card === entry.card)) entry.card.classList.remove(OFF); });
      blocks = next;
      lastScreen = context.label;
      lastTitles = next.map(entry => entry.full);
      measureBar();
      list.replaceChildren();
      blocks.forEach((entry, index) => {
        const li = make('li');
        const link = make('button', 'tsb-sub-link', entry.text);
        link.type = 'button';
        if (entry.full !== entry.text) link.title = entry.full;
        link.addEventListener('click', () => {
          show(index, { scroll: true });
          // A folded card (foldCard: section > details) opens when the teacher picks it.
          const fold = blocks[index] && blocks[index].card.querySelector(':scope > details:not([open])');
          if (fold) fold.open = true;
        });
        li.append(link);
        list.append(li);
      });
      const allRow = make('li', 'tsb-all-row');
      const all = make('button', 'tsb-sub-link tsb-all', '전체 보기');
      all.type = 'button';
      all.title = '이 화면의 카드를 모두 이어서 보기';
      all.addEventListener('click', () => show(-1, { scroll: true }));
      allRow.append(all);
      list.append(allRow);
      body().classList.add('tsb-ready');
      const asked = wanted ? blocks.findIndex(entry => entry.full === wanted) : -1;
      wanted = '';
      if (asked >= 0) show(asked, { scroll: true });
      else if (fresh >= 0) show(fresh, { scroll: true });
      else if (readAll()) show(-1);
      else {
        const keep = chosen.get(context.label);
        show(Math.max(0, blocks.findIndex(entry => entry.full === keep)));
      }
    } finally {
      painting = false;
    }
  }

  // Narrow screens: the chip row sticks right under the top bar, whose height changes with its rows.
  function measureBar() {
    const bar = document.querySelector('header.app-header');
    if (bar && body().style) body().style.setProperty('--tsb-sticky', Math.round(bar.offsetHeight + 6) + 'px');
  }
  function schedule() {
    clearTimeout(watchTimer);
    watchTimer = setTimeout(paint, 200);
  }
  function watch() {
    const root = workspace();
    if (!root || watcher || typeof MutationObserver !== 'function') return;
    watcher = new MutationObserver(records => {
      if (painting) return;
      // A <details> opened by code inside a hidden card: show that card.
      records.forEach(r => { if (r.attributeName === 'open' && r.target.open) reveal(r.target); });
      schedule();
    });
    // Class changes are not watched: this menu makes its own; real page changes add or remove nodes.
    watcher.observe(root, { childList: true, subtree: true, attributes: true, attributeFilter: ['hidden', 'open'] });
  }

  function ensureShell() {
    if (aside) return;
    aside = make('aside', 'tsb');
    aside.id = 'teacher-sidebar';
    aside.setAttribute('aria-label', '이 화면의 카드');
    groupNode = make('span', 'tsb-group-name');
    titleNode = make('p', 'tsb-current');
    list = make('ul', 'tsb-sub');
    aside.append(groupNode, titleNode, list);
    const main = document.querySelector('main');
    if (main && main.parentNode) main.parentNode.insertBefore(aside, main);
    else body().append(aside);
    watch();
    window.addEventListener('resize', measureBar, { passive: true });
    window.addEventListener('hashchange', revealHash);
    // A '#…' link on the page (the settings shortcuts): show the target's card before the browser scrolls.
    document.addEventListener('click', event => {
      const link = event.target && event.target.closest && event.target.closest('#workspace a[href^="#"]');
      const id = link && decodeURIComponent(link.getAttribute('href').slice(1));
      const target = id && document.getElementById(id);
      if (target && reveal(target)) { event.preventDefault(); nativeScroll.call(target, { block: 'start' }); if (history.replaceState) history.replaceState(null, '', '#' + id); }
    }, true);
  }

  function render(options) {
    const next = (options && options.context) || {};
    ensureShell();
    if (next.label !== context.label) { blocks = []; wanted = ''; }
    context = { group: next.group || '', label: next.label || '' };
    groupNode.textContent = context.group;
    titleNode.textContent = context.label;
    schedule();
  }

  // An action that puts its result in another card's list (copy into the problem bank, hand out
  // an assignment, make a course) names that card; it is shown now and after the screen redraws.
  // '전체 보기' stays as it is.
  function choose(title) {
    if (!title) return;
    chosen.set(context.label, title);
    if (readAll()) return;
    wanted = title;
    // Only for the redraw this action starts.
    clearTimeout(wantedTimer);
    wantedTimer = setTimeout(() => { wanted = ''; }, 5000);
    const index = blocks.findIndex(entry => entry.full === title);
    if (index >= 0) show(index, { scroll: true });
  }

  function hide() {
    if (!aside) return;
    release();
  }

  window.TeacherSidebar = { render, hide, choose };
})();
