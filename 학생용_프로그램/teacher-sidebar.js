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
 * - A card that appears on the same screen after the teacher pressed something in the page (an editor they just
 *   opened) is shown; with '전체 보기' on, every card already is, and '전체 보기' stays on. A card that arrives
 *   on its own while the screen loads (a box filled from the server a moment later) only joins the list, so it
 *   does not take the screen away from the card the teacher was reading.
 * - The cards are sorted out as soon as the page adds them, before the browser draws, so a card the menu
 *   hides is never seen for a moment first.
 * - When nothing about the cards changed, the page is left alone (no flicker).
 * - Wide screens (1100px and up): a frosted glass panel at the left of the page.
 *   Narrower screens: the same list as a row of chips above the page.
 *
 * Count and fold (glisse Sidebar: a count at the end of a row, a column that folds to its icons):
 * - A card's row ends with its count: the badge in its heading ('8명'), or for a few list cards (assignments,
 *   problems, lessons, notices, guardian requests) how many items they list. Nothing when there is none.
 * - Each row has a small line icon picked from the card's title (학생, 새 …, 목록, 설정, 보호자 …); a title that
 *   matches none gets its first letter. Wide screens only: the fold button narrows the panel to these icons, the
 *   page widens, and the choice is kept in this browser. The names stay in the buttons for screen readers and show
 *   as a tip on hover.
 *
 * Teacher only: essay.js calls render() from renderPrimaryNav when role is teacher.
 * CSS: teacher-sidebar.css, loaded only by the teacher page. It shows only on
 * body.teacher-app-view (every screen but '오늘') with body.tsb-ready.
 */
(function () {
  const MAX_SECTIONS = 14;
  const OFF = 'tsb-off';
  const STORE = 'thinkgrow-teacher-cards';
  const RAIL_STORE = 'thinkgrow-teacher-card-rail';
  let foldButton = null;
  let aside = null, list = null, titleNode = null, groupNode = null;
  let context = { group: '', label: '' };
  let blocks = [];               // [{card, heading, full, text}]
  const chosen = new Map();      // screen label -> chosen card title
  let lastScreen = null, lastTitles = [];
  let wanted = '', wantedTimer = 0;               // a card an action asked for; it wins over a fresh card once
  let watcher = null, watchTimer = 0, painting = false;
  let actedAt = 0, screenAt = 0;                  // the teacher's last press in the page; this screen's first listing
  const now = () => (window.performance && performance.now ? performance.now() : Date.now());
  const ACT_MS = 10000;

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
  // Line icons (24px grid, drawn for this menu). The first title pattern that matches picks the icon.
  const ICONS = {
    plus: 'M12 5v14M5 12h14',
    person: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4.5 20c.9-3.6 3.8-5.5 7.5-5.5s6.6 1.9 7.5 5.5',
    people: 'M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM2.5 20c.7-3.3 3.1-5 6.5-5s5.8 1.7 6.5 5M16 4.3a3.5 3.5 0 0 1 0 6.4M18 15.3c1.9.6 3.1 2.2 3.5 4.7',
    list: 'M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01',
    gear: 'M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1',
    search: 'M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13zM15.5 15.5 20 20',
    share: 'M12 15V3.5M7.5 8 12 3.5 16.5 8M5 13v7h14v-7',
    spark: 'M12 3.5l1.9 4.9 4.9 1.9-4.9 1.9L12 17.1l-1.9-4.9-4.9-1.9 4.9-1.9zM18.5 15.5l.8 2 2 .8-2 .8-.8 2-.8-2-2-.8 2-.8z',
    bell: 'M6 16v-5a6 6 0 0 1 12 0v5l2 2H4zM10 20.5h4',
    calendar: 'M4 6h16v14H4zM4 10h16M8 3.5v4M16 3.5v4',
    shield: 'M12 3l7 3v6c0 4-3 7-7 9-4-2-7-5-7-9V6z',
    chat: 'M4 5h16v11H9l-5 4z',
    chart: 'M5 20V11M10.5 20V5M16 20v-6M3 20.5h18',
    star: 'M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.3-4.1 5.9-.9z',
    play: 'M5 5h14v14H5zM10 9.5v5l4.5-2.5z',
    seat: 'M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z',
    all: 'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z',
    game: 'M7 8h10a4 4 0 0 1 0 8l-1.5-1.5h-7L7 16a4 4 0 0 1 0-8zM8.5 10.5v3M7 12h3M15.5 11h.01M17 13h.01',
    target: 'M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16zM12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 12h.01',
    book: 'M4 5c3-1 6-1 8 1 2-2 5-2 8-1v14c-3-1-6-1-8 1-2-2-5-2-8-1zM12 6v14',
    archive: 'M3.5 5h17v4h-17zM5 9v10h14V9M10 13h4',
    lock: 'M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 0 1 7 0v3',
    fold: 'M4 4h16v16H4zM9.5 4v16M16 9.5 13.5 12l2.5 2.5',
  };
  const ICON_RULES = [
    [/게임/, 'game'],
    [/AI|튜터/, 'spark'],
    [/보충|맞춤/, 'target'],
    [/가져오기|내보내기|공유|이관/, 'share'],
    [/백업|보관/, 'archive'],
    [/로그인|QR|접속/, 'lock'],
    [/근거|허용|보안|개인정보|인증|계정|삭제/, 'shield'],
    [/^새 |만들기|작성|등록|배포|배정|추가/, 'plus'],
    [/보호자|모둠|협의|지원 담당/, 'people'],
    [/학생|명단|명부|동의/, 'person'],
    [/알림|메시지|통신/, 'bell'],
    [/검색|찾기|증거/, 'search'],
    [/답변|답안|피드백|댓글|규칙/, 'chat'],
    [/분석|성취|점수|평가|진단/, 'chart'],
    [/포인트|보상|상점|교환/, 'star'],
    [/영상|집중|활동|룰렛|투표/, 'play'],
    [/좌석|자리|배치/, 'seat'],
    [/날짜|달력|일정|시간|출결/, 'calendar'],
    [/설정|관리|정리/, 'gear'],
    [/목록|현황|기록|요약|문제|문항/, 'list'],
    [/수업|단원|차시|교육과정/, 'book'],
    [/학년|학급/, 'people'],
  ];
  function iconName(title) {
    const rule = ICON_RULES.find(([pattern]) => pattern.test(title));
    return rule ? rule[1] : '';
  }
  function iconFor(title, name = iconName(title)) {
    const box = make('span', 'tsb-icon');
    box.setAttribute('aria-hidden', 'true');
    const path = name && ICONS[name];
    if (!path || typeof document.createElementNS !== 'function') {
      // No icon fits: the title's first letter, as a monogram.
      box.classList.add('tsb-icon-letter');
      box.textContent = Array.from(title.replace(/^[^0-9A-Za-z가-힣]+/, ''))[0] || '·';
      return box;
    }
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('focusable', 'false');
    const line = document.createElementNS(ns, 'path');
    line.setAttribute('d', path);
    svg.append(line);
    box.append(svg);
    return box;
  }
  // Cards whose count is the number of things listed in them (checked against the screens' own markup).
  const LISTS = [
    [/^과제·제출 현황$/, ':scope > .card', '개'],
    [/^문제은행$/, '.problem-row-main', '문항'],
    [/^내 수업$/, ':scope > .card', '개'],
    [/^게시된 알림장 목록$/, ':scope > .card', '개'],
    [/^보호자 연결 요청$/, '.guardian-share-link', '건'],
  ];
  // The card's count: the badge in its heading ('8명'), or for the cards above how many items they list.
  // { shown: '8', said: '8명' }; nothing for a card without one or an empty list.
  function countOf(entry) {
    const badge = Array.from(entry.heading.children).map(c => (c.textContent || '').replace(/\s+/g, ' ').trim())
      .find(text => /^\d[\d,]*\s*[가-힣]{0,2}$/.test(text));
    if (badge) return { shown: badge.match(/^[\d,]+/)[0], said: badge.replace(/\s+/g, '') };
    const rule = LISTS.find(([title]) => title.test(entry.full));
    if (!rule) return null;
    let n = 0;
    try { n = entry.card.querySelectorAll(rule[1]).length; } catch (e) { return null; }
    return n ? { shown: String(n), said: n + rule[2] } : null;
  }
  function paintCount(link, entry) {
    const count = countOf(entry);
    const node = link.querySelector('.tsb-count');
    const said = count ? count.said : '';
    if (link.dataset.count === said) return;
    link.dataset.count = said;
    if (!count) { if (node) node.remove(); link.title = entry.full; return; }
    const pill = node || make('span', 'tsb-count');
    pill.textContent = count.shown;
    pill.setAttribute('aria-label', count.said);
    if (!node) link.append(pill);
    link.title = entry.full + ' · ' + count.said;
  }
  function paintCounts() {
    if (!list) return;
    list.querySelectorAll('.tsb-sub-link:not(.tsb-all)').forEach((link, i) => { if (blocks[i]) paintCount(link, blocks[i]); });
  }

  // Wide screens: the panel folds to its icons. Kept in this browser.
  function readRail() { try { return localStorage.getItem(RAIL_STORE) === '1'; } catch (e) { return false; } }
  function writeRail(on) { try { if (on) localStorage.setItem(RAIL_STORE, '1'); else localStorage.removeItem(RAIL_STORE); } catch (e) { /* this visit only */ } }
  function setRail(on) {
    body().classList.toggle('tsb-rail', on);
    if (!foldButton) return;
    const label = on ? '카드 목록 펼치기' : '카드 목록 접기';
    foldButton.setAttribute('aria-expanded', String(!on));
    foldButton.setAttribute('aria-label', label);
    foldButton.title = label;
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
      if (sameCards(next, blocks) && body().classList.contains('tsb-ready')) { paintCounts(); return; }
      // A card that was not there a moment ago on this screen (an editor just opened) is shown.
      const before = lastScreen === context.label ? lastTitles : [];
      if (lastScreen !== context.label) screenAt = now();
      const acted = actedAt > screenAt && now() - actedAt < ACT_MS;
      const fresh = before.length && acted ? next.findIndex(entry => !before.includes(entry.full)) : -1;
      blocks.forEach(entry => { if (!next.some(n => n.card === entry.card)) entry.card.classList.remove(OFF); });
      blocks = next;
      lastScreen = context.label;
      lastTitles = next.map(entry => entry.full);
      measureBar();
      list.replaceChildren();
      // Folded, only the icons are left, so two rows never share one: the second gets its first letter.
      const used = new Set();
      blocks.forEach((entry, index) => {
        const li = make('li');
        const link = make('button', 'tsb-sub-link');
        link.type = 'button';
        let icon = iconName(entry.full);
        if (used.has(icon)) icon = '';
        if (icon) used.add(icon);
        link.append(iconFor(entry.full, icon), make('span', 'tsb-label', entry.text));
        link.title = entry.full;
        paintCount(link, entry);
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
      const all = make('button', 'tsb-sub-link tsb-all');
      all.type = 'button';
      all.append(iconFor('전체 보기', 'all'), make('span', 'tsb-label', '전체 보기'));
      all.title = '이 화면의 카드를 모두 이어서 보기';
      all.addEventListener('click', () => show(-1, { scroll: true }));
      allRow.append(all);
      list.append(allRow);
      body().classList.add('tsb-ready');
      const asked = wanted ? blocks.findIndex(entry => entry.full === wanted) : -1;
      wanted = '';
      // '전체 보기' already shows a fresh card; switching to it alone would also turn '전체 보기' off.
      if (asked >= 0) show(asked, { scroll: true });
      else if (fresh >= 0 && !readAll()) show(fresh, { scroll: true });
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
      // Now, before the browser draws the new cards; once more when the page has finished redrawing.
      paint();
      schedule();
    });
    // Class changes are not watched: this menu makes its own; real page changes add or remove nodes.
    watcher.observe(root, { childList: true, subtree: true, attributes: true, attributeFilter: ['hidden', 'open'] });
    // A press in the page (a button, Enter or Space) is what may open an editor card.
    const acting = event => {
      if (event.type === 'keydown' && event.key !== 'Enter' && event.key !== ' ') return;
      if (event.target && event.target.closest && event.target.closest('#workspace')) actedAt = now();
    };
    document.addEventListener('pointerdown', acting, true);
    document.addEventListener('keydown', acting, true);
  }

  function ensureShell() {
    if (aside) return;
    aside = make('aside', 'tsb');
    aside.id = 'teacher-sidebar';
    aside.setAttribute('aria-label', '이 화면의 카드');
    groupNode = make('span', 'tsb-group-name');
    titleNode = make('p', 'tsb-current');
    list = make('ul', 'tsb-sub');
    list.id = 'teacher-sidebar-list';
    foldButton = make('button', 'tsb-fold');
    foldButton.type = 'button';
    foldButton.setAttribute('aria-controls', list.id);
    foldButton.append(iconFor('', 'fold'));
    foldButton.addEventListener('click', () => { const on = !body().classList.contains('tsb-rail'); writeRail(on); setRail(on); });
    aside.append(foldButton, groupNode, titleNode, list);
    setRail(readRail());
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
