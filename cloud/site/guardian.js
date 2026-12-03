'use strict';
import {
  $, authPanel, portal, loginForm, registerForm, acceptForm, status, portalStatus, homePanel, recordsPanel,
  messagesPanel, noticesPanel, mePanel, panel, kidSheet, deck, secs, TABS, TAB_NAMES, inbox, home, state,
  request, node, button, mark, say, fmt, short, recent, avatar, homeLinks, inboxLinks, unreadOf, noticeKey,
  setHome, setInbox
} from './guardian-core.js';
import { slStore, schoolLifeBlock } from './guardian-school-life.js';
(() => {
  let mode = 'login';
  let savedInvite = '';

  function showMode(next) {
    mode = next;
    loginForm.hidden = next !== 'login';
    registerForm.hidden = next !== 'register';
    $('auth-title').textContent = next === 'login' ? '로그인' : '초대 코드로 가입';
    $('auth-description').textContent = next === 'login'
      ? '등록한 이메일과 비밀번호로 로그인합니다.'
      : '교사가 발급한 자녀 연결 초대 코드가 필요합니다.';
    document.querySelectorAll('.tab[data-mode]').forEach(tab => {
      const active = tab.dataset.mode === next;
      tab.classList.toggle('is-active', active);
      tab.setAttribute('aria-selected', String(active));
    });
    status.textContent = '';
  }

  // 펼침면 안의 두 면: [왼쪽 면, 오른쪽 면]. 휴대폰에서는 둘이 위아래로 이어지는 블록이다.
  const pages = panel => [panel.querySelector('.gp-pl'), panel.querySelector('.gp-pr')];

  function head(index, titleParts, lede) {
    const box = node('div', null, 'gp-head');
    const idx = node('p', null, 'gp-idx');
    idx.append(node('b', String(index + 1).padStart(2, '0')), node('span', TAB_NAMES[index]));
    const title = node('h3');
    title.tabIndex = -1;
    title.append(...titleParts);
    box.append(idx, title);
    if (lede) box.append(node('p', lede));
    return box;
  }
  function nextButton(index) {
    const last = index === TABS.length - 1;
    const target = last ? 0 : index + 1;
    const next = button(null, 'gp-next');
    const label = node('span');
    label.append(node('span', (last ? '처음으로 · ' : '다음 · ') + String(target + 1).padStart(2, '0')), node('b', TAB_NAMES[target]));
    next.append(label, node('span', last ? '↑' : '↓', 'arrow'));
    next.addEventListener('click', () => goTo(target, {focus: true}));
    return next;
  }

  /* ---------- 한 번에 한 메뉴: 메뉴 안 내용을 끝까지 본 뒤 한 번 더 굴리면 다음 메뉴 ---------- */
  // 960px 이상(PC)에서는 펼친 책: 장마다 왼쪽 면·오른쪽 면이 각자 스크롤 칸이다. 그 아래는 장 하나가 스크롤 칸.
  const book = window.matchMedia('(min-width: 960px)');
  const scroller = target => {
    const sec = secs[state.i];
    if (!book.matches) return sec.firstElementChild;
    const near = target instanceof Element ? target.closest('.gp-pl, .gp-pr') : null;
    return near && sec.contains(near) ? near : sec.querySelector('.gp-pr');
  };
  const atTop = sc => sc.scrollTop <= 1;
  const atBottom = sc => sc.scrollTop + sc.clientHeight >= sc.scrollHeight - 1;
  let lockUntil = 0, lastWheel = 0, lastInner = 0;

  /* ---------- 장 넘김(PC·동작 줄이기 아닐 때): 넘어가는 장 .gp-leaf ---------- */
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)');
  const EASE = 'cubic-bezier(.45,.05,.25,1)';
  let flipping = null, coverActive = false, coverShown = false;

  // 면 한 장의 복제: id를 모두 지우고(같은 id가 둘 생기지 않게), 절반만 보이게 자른다
  function pageFace(sec, side, kind) {
    const face = node('div', null, 'gp-face ' + kind + ' show-' + side);
    const copy = sec.cloneNode(true);
    copy.removeAttribute('id');
    copy.querySelectorAll('[id]').forEach(item => item.removeAttribute('id'));
    copy.removeAttribute('inert');
    copy.classList.add('is-open');
    face.append(copy);
    face._src = sec;
    return face;
  }

  function startFlip(fromSec, toSec, forward, focus) {
    const leaf = node('div', null, 'gp-leaf ' + (forward ? 'dir-fwd' : 'dir-back'));
    leaf.inert = true;
    leaf.setAttribute('aria-hidden', 'true');
    // 앞으로: 앞면 = 지금 장 오른쪽 면, 뒷면 = 새 장 왼쪽 면. 뒤로는 거울.
    const front = pageFace(fromSec, forward ? 'r' : 'l', 'f-front');
    const back = pageFace(toSec, forward ? 'l' : 'r', 'f-back');
    const shadeFront = node('div', null, 'gp-shade'), shadeBack = node('div', null, 'gp-shade');
    front.append(shadeFront);
    back.append(shadeBack);
    leaf.append(front, back);
    const floor = node('div', null, 'gp-floor ' + (forward ? 'dir-fwd' : 'dir-back'));
    floor.setAttribute('aria-hidden', 'true');
    deck.append(floor, leaf);
    deck.classList.add('is-turning');
    fromSec.classList.add('is-turning-out');
    fromSec.style.clipPath = forward ? 'inset(0 50% 0 0)' : 'inset(0 0 0 50%)';
    toSec.style.clipPath = forward ? 'inset(0 0 0 50%)' : 'inset(0 50% 0 0)';
    // 복제한 면의 스크롤 위치를 원래 값으로(넣은 뒤에). 새 장은 맨 위(0)에서 시작한다.
    for (const face of [front, back]) {
      for (const cls of ['.gp-pl', '.gp-pr']) {
        const original = face._src.querySelector(cls), copy = face.querySelector(cls);
        if (original && copy) copy.scrollTop = original.scrollTop;
      }
    }
    const timing = {duration: 700, easing: EASE, fill: 'forwards'};
    const turn = leaf.animate([{transform: 'rotateY(0deg)'}, {transform: forward ? 'rotateY(-180deg)' : 'rotateY(180deg)'}], timing);
    const up = [{opacity: 0}, {opacity: 1, offset: .5}, {opacity: 1}];
    const down = [{opacity: 1}, {opacity: 1, offset: .5}, {opacity: 0}];
    const anims = [turn, shadeFront.animate(up, timing), shadeBack.animate(down, timing),
      floor.animate([{opacity: 0}, {opacity: 1, offset: .5}, {opacity: 0}], timing)];
    let done = false;
    const handle = {end() {
      if (done) return;
      done = true;
      anims.forEach(anim => { anim.onfinish = null; anim.cancel(); });
      leaf.remove();
      floor.remove();
      fromSec.classList.remove('is-turning-out');
      fromSec.style.clipPath = '';
      toSec.style.clipPath = '';
      deck.classList.remove('is-turning');
      if (flipping === handle) flipping = null;
      if (focus) toSec.querySelector('h3')?.focus({preventScroll: true});
    }};
    turn.onfinish = () => handle.end();
    flipping = handle;
  }

  function goTo(n, {focus = false, instant = false} = {}) {
    n = Math.max(0, Math.min(TABS.length - 1, n));
    if (flipping) flipping.end();            // 넘기는 중 새 요청: 지금 넘김을 끝 상태로 마치고 새 넘김을 시작
    const from = state.i;
    const moved = n !== from;
    state.i = n;
    document.documentElement.style.setProperty('--gp-i', n);
    secs.forEach((sec, k) => { sec.inert = k !== n; sec.classList.toggle('is-open', k === n); });
    if (moved) {
      lockUntil = performance.now() + 750;
      secs[n].querySelectorAll('.gp-pl, .gp-pr').forEach(side => { side.scrollTop = 0; });
    }
    renderNav();
    history.replaceState(null, '', location.pathname + location.search + '#' + TABS[n]);
    if (moved && !instant && !coverActive && !portal.hidden && book.matches && !reduce.matches) startFlip(secs[from], secs[n], n > from, focus);
    else if (focus) setTimeout(() => secs[n].querySelector('h3')?.focus({preventScroll: true}), 60);
  }

  /* ---------- 표지(PC·동작 줄이기 아닐 때·탭 한 번에 한 번) ---------- */
  const COVER_KEY = 'gp-cover-seen';
  function coverSeen() { try { return !!sessionStorage.getItem(COVER_KEY); } catch (error) { return false; } }
  function coverMark(on) { try { if (on) sessionStorage.setItem(COVER_KEY, '1'); else sessionStorage.removeItem(COVER_KEY); } catch (error) { /* 저장소를 못 써도 표지는 그냥 보여 준다 */ } }

  function maybeCover() {
    if (coverShown || coverActive || !book.matches || reduce.matches || coverSeen()) return;
    coverShown = true;
    coverActive = true;
    const name = String(home?.guardian?.name || '').trim() || '보호자';
    const wrap = node('div', null, 'gp-cover');
    wrap.id = 'gp-cover';
    wrap.setAttribute('aria-hidden', 'true');
    const bookEl = node('div', null, 'gp-cover-book');
    const front = node('div', null, 'gp-cover-face c-front'), back = node('div', null, 'gp-cover-face c-back');
    const sprout = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    sprout.setAttribute('viewBox', '0 0 64 64');
    sprout.setAttribute('class', 'gp-cover-sprout');
    for (const d of ['M32 56V30', 'M32 34C32 22 22 14 10 16c0 12 8 20 22 18z', 'M32 28c0-10 8-18 20-18 0 10-7 17-20 18z', 'M20 56h24']) {
      const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
      path.setAttribute('d', d);
      sprout.append(path);
    }
    const kind = node('p', null, 'gp-cover-kind');
    kind.append(mark('보호자 포털', 'y'));
    front.append(sprout, node('p', '생각쑥쑥', 'gp-cover-title'), kind, node('p', name + '님의 배움 책', 'gp-cover-name'));
    bookEl.append(front, back);
    wrap.append(bookEl);
    deck.append(wrap);
    deck.classList.add('gp-covering', 'is-turning');
    portal.inert = true;
    const timing = {duration: 1050, fill: 'forwards'};
    const anims = [
      wrap.animate([{transform: 'translateX(-50%)'}, {transform: 'translateX(-50%)', offset: 250 / 1050, easing: EASE}, {transform: 'translateX(0)'}], timing),
      bookEl.animate([{transform: 'rotateY(0deg)'}, {transform: 'rotateY(0deg)', offset: 250 / 1050, easing: EASE}, {transform: 'rotateY(-180deg)'}], timing),
    ];
    const reveal = setTimeout(() => deck.classList.remove('gp-covering'), 250);
    let done = false;
    const end = () => {
      if (done) return;
      done = true;
      clearTimeout(reveal);
      anims.forEach(anim => { anim.onfinish = null; anim.cancel(); });
      document.removeEventListener('pointerdown', end, true);
      document.removeEventListener('keydown', skipKey, true);
      wrap.remove();
      deck.classList.remove('gp-covering', 'is-turning');
      portal.inert = false;
      coverActive = false;
      coverMark(true);
      secs[state.i].querySelector('h3')?.focus({preventScroll: true});
    };
    const skipKey = event => { event.stopPropagation(); end(); };   // 건너뛰는 키가 장 넘김으로 이어지지 않게
    anims[0].onfinish = end;
    document.addEventListener('pointerdown', end, true);   // 아무 곳이나 누르거나 아무 키나 누르면 건너뛴다
    document.addEventListener('keydown', skipKey, true);
  }

  document.querySelectorAll('[data-turn]').forEach(arrow => {
    arrow.addEventListener('click', () => goTo(state.i + Number(arrow.dataset.turn), {focus: true}));
  });

  // 책에서는 책상(책 밖)에서 굴려도 오른쪽 면 기준으로 넘어간다. 휴대폰에서는 지금처럼 덱 위에서만.
  portal.addEventListener('wheel', event => {
    if (!book.matches && !deck.contains(event.target)) return;
    if (event.target instanceof Element && event.target.closest('.gp-top')) return;   // 자녀 칩 줄 위에서는 넘기지 않는다
    if (Math.abs(event.deltaY) < Math.abs(event.deltaX) || Math.abs(event.deltaY) < 2) return;
    const now = performance.now(), gap = now - lastWheel; lastWheel = now;
    const sc = scroller(event.target), down = event.deltaY > 0;
    if (down ? !atBottom(sc) : !atTop(sc)) { lastInner = now; return; }
    event.preventDefault();
    // 한 동작에 한 메뉴만: 이어지는 관성 휠은 무시
    if (now < lockUntil || gap < 180 || now - lastInner < 350) return;
    goTo(state.i + (down ? 1 : -1));
  }, {passive: false});

  let touch = null;
  deck.addEventListener('touchstart', event => {
    const sc = scroller(event.target);
    touch = {y: event.touches[0].clientY, x: event.touches[0].clientX, top: atTop(sc), bottom: atBottom(sc)};
  }, {passive: true});
  deck.addEventListener('touchend', event => {
    if (!touch) return;
    const dy = touch.y - event.changedTouches[0].clientY, dx = touch.x - event.changedTouches[0].clientX;
    if (book.matches) {
      // 책: 가로로 60px 넘게, 세로보다 1.5배 넘게 밀면 장을 넘긴다(왼쪽으로 밀면 다음 장)
      if (Math.abs(dx) > 60 && Math.abs(dx) > Math.abs(dy) * 1.5 && performance.now() > lockUntil) goTo(state.i + (dx > 0 ? 1 : -1));
      touch = null;
      return;
    }
    if (Math.abs(dy) > 60 && Math.abs(dy) > Math.abs(dx) * 1.5 && performance.now() > lockUntil) {
      if (dy > 0 && touch.bottom) goTo(state.i + 1);
      if (dy < 0 && touch.top) goTo(state.i - 1);
    }
    touch = null;
  });
  document.addEventListener('keydown', event => {
    if (portal.hidden || coverActive || document.querySelector('dialog[open]')) return;
    if (event.target.closest('input, textarea, select, button')) return;
    if (book.matches && !event.altKey && !event.ctrlKey && !event.metaKey && (event.key === 'ArrowLeft' || event.key === 'ArrowRight')) {
      event.preventDefault();
      goTo(state.i + (event.key === 'ArrowRight' ? 1 : -1), {focus: true});
      return;
    }
    const sc = scroller(document.activeElement);
    if ((event.key === 'PageDown' || (event.key === ' ' && !event.shiftKey)) && atBottom(sc)) { event.preventDefault(); goTo(state.i + 1, {focus: true}); }
    if ((event.key === 'PageUp' || (event.key === ' ' && event.shiftKey)) && atTop(sc)) { event.preventDefault(); goTo(state.i - 1, {focus: true}); }
  });

  /* ---------- 메뉴 표시·자녀 고르기 ---------- */
  function renderNav() {
    const unread = inboxLinks().filter(link => unreadOf(link).length).length;
    const waiting = inboxLinks().reduce((sum, link) => sum + (link.notices || []).filter(notice => !notice.reply).length, 0);
    const counts = {messages: unread, notices: waiting};
    document.querySelectorAll('[data-guardian-tab]').forEach(tab => {
      const name = tab.dataset.guardianTab;
      if (TABS.indexOf(name) === state.i) tab.setAttribute('aria-current', 'true');
      else tab.removeAttribute('aria-current');
      tab.querySelector('.gp-count')?.remove();
      if (counts[name]) {
        const count = node('span', String(counts[name]), 'gp-count');
        count.setAttribute('aria-label', counts[name] + '개 확인 필요');
        tab.append(count);
      }
    });
    const prev = document.querySelector('.gp-turn.prev'), next = document.querySelector('.gp-turn.next');
    prev.disabled = state.i === 0;
    next.disabled = state.i === TABS.length - 1;
    prev.setAttribute('aria-label', state.i === 0 ? '이전 장' : '이전 장: ' + TAB_NAMES[state.i - 1]);
    next.setAttribute('aria-label', state.i === TABS.length - 1 ? '다음 장' : '다음 장: ' + TAB_NAMES[state.i + 1]);
    const now = document.querySelector('.gp-dots-now');
    now.replaceChildren(node('b', String(state.i + 1).padStart(2, '0')), ' ' + TAB_NAMES[state.i]);
  }

  function pickKid(id) {
    state.kid = id;
    state.filter = 'all';
    if (kidSheet.open) kidSheet.close();
    renderAll();
  }

  function renderKids() {
    const box = $('gp-kids'), pick = $('gp-kid-pick');
    box.replaceChildren();
    pick.replaceChildren();
    const links = home?.links || [];
    box.classList.toggle('many', links.length >= 3);
    document.body.classList.toggle('gp-one-kid', links.length < 2);
    if (links.length < 2) return;
    const all = button('모두 보기', 'gp-kid all');
    all.setAttribute('aria-pressed', String(state.kid === 'all'));
    all.addEventListener('click', () => pickKid('all'));
    box.append(all);
    for (const link of links) {
      const chip = button(null, 'gp-kid' + (link.status === 'active' ? '' : ' pending'));
      chip.append(avatar(link), node('span', (link.student_name || '학생') + (link.status === 'active' ? '' : ' · 확인 중')));
      chip.setAttribute('aria-pressed', String(state.kid === link.id));
      chip.addEventListener('click', () => pickKid(link.id));
      box.append(chip);
    }
    // 자녀가 셋 이상이면 좁은 화면에서는 한 버튼으로 모아 아래 시트에서 고른다
    const current = links.find(link => link.id === state.kid);
    const switcher = button(null, 'gp-switch');
    switcher.append(current ? avatar(current) : node('span', '모', 'gp-av all'),
      node('span', current ? current.student_name || '학생' : '모두 보기'), node('span', '바꾸기', 'sub'));
    switcher.addEventListener('click', () => kidSheet.showModal());
    box.append(switcher);
    const options = [{id: 'all', student_name: '모두 보기', class_name: links.length + '명의 소식을 함께 봐요'}, ...links];
    for (const link of options) {
      const row = button(null, 'gp-pick');
      row.setAttribute('role', 'radio');
      row.setAttribute('aria-checked', String(state.kid === link.id));
      const text = node('span');
      text.append(node('b', link.student_name || '학생'), node('span', link.class_name || '학급', 'sub'));
      row.append(link.id === 'all' ? node('span', '모', 'gp-av all') : avatar(link), text);
      if (state.kid === link.id) row.append(node('span', '✓', 'ok'));
      row.addEventListener('click', () => pickKid(link.id));
      pick.append(row);
    }
  }

  /* ---------- 01 홈 ---------- */
  function todoItem(title, meta, tag, onOpen) {
    const item = button(null, 'gp-item');
    const line = node('span', null, 't');
    if (tag) line.append(tag);
    line.append(node('span', title));
    item.append(line, node('span', meta, 'm'), node('span', '→', 'go'));
    item.addEventListener('click', onOpen);
    return item;
  }
  function group(title, items) {
    const box = node('details', null, 'gp-group');
    box.open = true;
    box.append(node('summary', title + ' · ' + items.length));
    box.append(...items);
    return box;
  }

  function renderHomePanel() {
    const [pl, pr] = pages(homePanel);
    pl.replaceChildren();
    pr.replaceChildren();
    const links = inboxLinks();
    const waiting = [], unread = [];
    for (const link of links) {
      for (const notice of link.notices || []) if (!notice.reply) waiting.push([link, notice]);
      if (unreadOf(link).length) unread.push(link);
    }
    const reports = homeLinks().flatMap(link => (link.reports || []).map(report => [link, report]));
    const fresh = reports.filter(([, report]) => recent(report.created_at));
    const total = waiting.length + unread.length;
    pl.append(head(0, total
      ? ['확인할 것이 ', mark(total + '개', 'y'), ' 있어요']
      : ['새로 확인할 것은 ', mark('없어요', 'g')],
      total ? '회신이 필요한 가정통신문과 읽지 않은 메시지를 모았어요.' : '선생님이 새 소식을 보내면 이곳에 모아 보여 드려요.'));

    const stats = node('div', null, 'gp-stats');
    for (const [count, label, target] of [[waiting.length, '회신할 가정통신문', 3], [unread.length, '읽지 않은 대화', 2], [fresh.length, '최근 7일 새 기록', 1]]) {
      const stat = button(null, 'gp-stat' + (count ? '' : ' zero'));
      stat.append(node('b', String(count)), node('span', label));
      stat.addEventListener('click', () => goTo(target, {focus: true}));
      stats.append(stat);
    }
    pl.append(stats);

    const grid = node('div', null, 'gp-home-grid');
    const todo = node('section', null, 'card');
    todo.append(node('h4', '할 일', 'card-title'));
    if (!total && !fresh.length) todo.append(node('p', '지금은 확인할 일이 없어요.', 'empty-state'));
    if (waiting.length) todo.append(group('회신 기다리는 가정통신문', waiting.map(([link, notice]) =>
      todoItem(notice.title || '가정통신문', (link.student_name || '학생') + ' · ' + short(notice.published_at),
        node('span', notice.kind === 'consent' ? '동의 요청' : '안내', 'pill ' + (notice.kind === 'consent' ? 'o' : 'b')),
        () => openNotice(link.id, notice.id)))));
    if (unread.length) todo.append(group('읽지 않은 메시지', unread.map(link =>
      todoItem((link.student_name || '학생') + ' 담당 교사', '새 메시지 ' + unreadOf(link).length + '개', null, () => openThread(link.id)))));
    if (fresh.length) todo.append(group('최근 7일 새 기록', fresh.map(([link, report]) =>
      todoItem('주간 배움 요약', (link.student_name || '학생') + ' · ' + (report.week_start || '') + ' ~ ' + (report.week_end || ''), null, () => goTo(1, {focus: true})))));
    const pending = homeLinks().filter(link => link.status !== 'active');
    if (pending.length) todo.append(group('연결 확인 중', pending.map(link =>
      todoItem(link.student_name || '학생', '담당 교사가 연결을 확인하고 있습니다.', null, () => goTo(4, {focus: true})))));

    const latest = node('section', null, 'card gp-latest');
    latest.append(node('h4', '최근 메시지', 'card-title'));
    const withMessages = links.filter(link => link.messages?.length);
    if (!withMessages.length) latest.append(node('p', '아직 주고받은 메시지가 없습니다.', 'empty-state'));
    for (const link of withMessages) {
      const last = link.messages[link.messages.length - 1];
      const preview = node('div', null, 'gp-preview');
      preview.append(node('span', (link.student_name || '학생') + ' · ' + (last.sender_role === 'teacher' ? '담당 교사' : '보호자(나)') + ' · ' + short(last.created_at), 'who'),
        node('p', last.body || ''));
      const open = button('대화 열기', 'text-button');
      open.addEventListener('click', () => openThread(link.id));
      preview.append(open);
      latest.append(preview);
    }
    grid.append(todo);
    pl.append(latest);
    pr.append(grid, nextButton(0));
  }

  /* ---------- 02 주간 기록 ---------- */
  function renderHome() {
    const headBox = recordsPanel.querySelector('[data-head="records"]');
    const links = homeLinks();
    const reports = links.flatMap(link => link.reports || []);
    headBox.replaceChildren(head(1, ['선생님이 고른 ', mark('배움 기록', 'g')],
      '담당 교사가 직접 확인하고 공유한 주간 요약만 보여 드려요.'));
    const mini = node('div', null, 'gp-mini');
    for (const [label, count] of [['공유된 주간 요약', reports.length], ['학습 기록', reports.reduce((sum, report) => sum + (report.records?.length || 0), 0)], ['최근 7일', reports.filter(report => recent(report.created_at)).length]]) {
      const box = node('div', null, 'card');
      box.append(node('span', label), node('b', String(count)));
      mini.append(box);
    }
    headBox.append(mini);
    const root = $('children-list');
    root.replaceChildren();
    if (!home?.links?.length) {
      root.append(node('p', '아직 자녀 연결 요청이 없습니다. 담당 교사에게 연결 초대를 요청해 주세요.', 'empty-state'));
    }
    for (const child of links) {
      const card = node('article', null, 'child-card');
      const heading = node('div', null, 'child-heading');
      const title = node('div');
      title.append(node('h3', child.student_name || '학생'), node('p', child.class_name || '학급'));
      const badge = node('span', child.status === 'active' ? '교사 승인 완료' : '교사 승인 대기',
        'badge' + (child.status === 'active' ? ' active' : ''));
      heading.append(avatar(child), title, badge);
      card.append(heading);
      if (child.status !== 'active') {
        card.append(node('p', '담당 교사가 연결을 확인하고 있습니다. 승인되면 이곳에 공유된 주간 기록이 표시됩니다.', 'empty-state'));
      } else {
        if (!child.reports?.length && !child.wellbeing_summaries?.length) {
          card.append(node('p', '교사가 아직 공유한 주간 기록이 없습니다.', 'empty-state'));
        }
        card.append(schoolLifeBlock(child));
        for (const report of child.reports || []) {
          const reportCard = node('section', null, 'report-card');
          const titleRow = node('h4', '주간 배움 요약 ');
          if (recent(report.created_at)) titleRow.append(node('span', '새 기록', 'pill fill-y'));
          reportCard.append(titleRow,
            node('p', `${report.week_start || ''} ~ ${report.week_end || ''}`, 'report-date'),
            node('p', report.summary, 'report-summary'));
          if (report.records?.length) {
            const list = node('ul', null, 'record-list');
            for (const record of report.records) {
              const entry = node('li');
              entry.append(node('strong', record.title || '학습 기록'));
              if (record.subject) entry.append(node('span', record.subject + ' · '));
              entry.append(node('span', record.content || ''));
              list.append(entry);
            }
            reportCard.append(list);
          }
          card.append(reportCard);
        }
        for (const summary of child.wellbeing_summaries || []) {
          const summaryCard = node('details', null, 'report-card calm');
          const summaryHead = node('summary');
          summaryHead.append(node('h4', '마음 지원 요약'), node('span', null, 'hint'));
          summaryCard.append(summaryHead,
            node('p', `${summary.period_start || ''} ~ ${summary.period_end || ''}`, 'report-date'),
            node('p', summary.summary, 'report-summary'),
            node('p', '선생님이 직접 작성한 요약입니다. 감정 체크인 원문과 메모는 포함되지 않습니다.', 'report-date'));
          card.append(summaryCard);
        }
      }
      root.append(card);
    }
    recordsPanel.querySelector('[data-next="records"]').replaceChildren(nextButton(1));
  }


  /* ---------- 03 메시지 ---------- */
  function renderMessages() {
    const [pl, pr] = pages(messagesPanel);
    pl.replaceChildren(head(2, ['담임선생님과 1:1 ', mark('메시지', 'b')],
      '선생님과 주고받은 이야기를 자녀별로 모았어요.'));
    pr.replaceChildren();
    const links = inboxLinks();
    if (!links.length) {
      pr.append(node('p', '교사가 승인한 자녀 연결이 있어야 메시지를 주고받을 수 있습니다.', 'empty-state'), nextButton(2));
      return;
    }
    pl.append(node('p', '보낸 메시지는 담당 교사만 볼 수 있어요. 급한 일은 학교로 전화해 주세요.', 'gp-guide'));
    const list = node('div', null, 'gp-list');
    for (const link of links) {
      const unread = unreadOf(link).length;
      const last = link.messages?.[link.messages.length - 1];
      const row = button(null, 'gp-row' + (unread ? ' unread' : ''));
      const text = node('span');
      const name = node('b', (link.student_name || '학생') + ' 담당 교사');
      text.append(name, node('span', last ? last.body || '' : '아직 주고받은 메시지가 없습니다.', 'sub'));
      const side = node('span', null, 'side');
      side.append(node('span', last ? short(last.created_at) : link.class_name || ''));
      if (unread) side.append(node('span', '새 ' + unread, 'pill o'));
      row.append(avatar(link), text, side);
      row.addEventListener('click', () => openThread(link.id));
      list.append(row);
    }
    pr.append(list, nextButton(2));
  }

  /* ---------- 04 가정통신문 ---------- */
  function renderNotices() {
    const [pl, pr] = pages(noticesPanel);
    pl.replaceChildren(head(3, ['회신이 필요한 ', mark('가정통신문', 'y')],
      '읽음과 회신은 따로 기록돼요. 동의 요청은 직접 골라 회신해 주세요.'));
    pr.replaceChildren();
    const links = inboxLinks();
    if (!links.length) {
      pr.append(node('p', '교사가 승인한 자녀 연결이 있어야 가정통신문을 볼 수 있습니다.', 'empty-state'), nextButton(3));
      return;
    }
    const all = links.flatMap(link => (link.notices || []).map(notice => [link, notice]))
      .sort((a, b) => String(b[1].published_at || '').localeCompare(String(a[1].published_at || '')));
    const filters = node('div', null, 'gp-filters');
    filters.setAttribute('role', 'group');
    filters.setAttribute('aria-label', '가정통신문 거르기');
    for (const [value, label] of [['all', '전체'], ['waiting', '회신 필요'], ['done', '회신 완료']]) {
      const count = value === 'all' ? all.length : all.filter(([, notice]) => value === 'done' ? notice.reply : !notice.reply).length;
      const chip = button(label + ' ' + count, 'gp-filter');
      chip.setAttribute('aria-pressed', String(state.filter === value));
      chip.addEventListener('click', () => { state.filter = value; renderNotices(); });
      filters.append(chip);
    }
    pl.append(filters);
    const shown = all.filter(([, notice]) => state.filter === 'all' || (state.filter === 'done' ? notice.reply : !notice.reply));
    if (!shown.length) pr.append(node('p', all.length ? '이 조건에 맞는 가정통신문이 없습니다.' : '아직 받은 가정통신문이 없습니다.', 'empty-state'));
    const list = node('div', null, 'gp-list');
    for (const [link, notice] of shown) {
      const row = button(null, 'gp-row' + (notice.read_at ? '' : ' unread'));
      const text = node('span');
      const name = node('b');
      if (!notice.read_at) name.append(node('span', null, 'gp-dot'));
      name.append(node('span', notice.title || '가정통신문'));
      text.append(name, node('span', (notice.kind === 'consent' ? '동의 요청' : '안내') + ' · ' + (link.student_name || '학생') + ' · ' + short(notice.published_at), 'sub'));
      const side = node('span', null, 'side');
      side.append(node('span', notice.reply ? '회신 완료' : '회신 필요', 'pill ' + (notice.reply ? 'ok' : 'fill-y')));
      if (notice.version > 1) side.append(node('span', notice.version + '차 수정', 'pill mute'));
      row.append(avatar(link), text, side);
      row.addEventListener('click', () => openNotice(link.id, notice.id));
      list.append(row);
    }
    pr.append(list, nextButton(3));
  }

  /* ---------- 05 내 정보 ---------- */
  function renderMe() {
    mePanel.querySelector('[data-head="me"]').replaceChildren(head(4, ['내 ', mark('보호자 포털', 'p')], ''));
    const guardianName = String(home?.guardian?.name || '').trim() || '보호자';
    $('guardian-name').textContent = guardianName;
    $('guardian-email').textContent = home?.guardian?.email || '';
    const meAv = mePanel.querySelector('.gp-av-me');
    if (meAv) meAv.textContent = Array.from(guardianName)[0] || '보';
    const root = $('me-children');
    root.replaceChildren();
    if (!home?.links?.length) root.append(node('p', '아직 자녀 연결 요청이 없습니다. 담당 교사에게 연결 초대를 요청해 주세요.', 'empty-state'));
    for (const link of home?.links || []) {
      const row = node('div', null, 'gp-link-row');
      const text = node('span');
      text.append(node('b', link.student_name || '학생'), node('span', link.class_name || '학급', 'sub'));
      row.append(avatar(link), text, node('span', link.status === 'active' ? '교사 승인 완료' : '교사 승인 대기', 'pill ' + (link.status === 'active' ? 'ok' : 'mute')));
      root.append(row);
      if (link.status !== 'active') {
        const steps = node('ol', null, 'gp-steps');
        for (const [label, sub, done, now] of [['가입 완료', '', true, false], ['이메일 인증 완료', '', true, false],
          ['선생님 확인 중', '담당 교사가 연결을 확인하고 있습니다.', false, true], ['연결 완료', '승인되면 공유된 주간 기록이 표시됩니다.', false, false]]) {
          const step = node('li', null, done ? 'done' : now ? 'now' : '');
          const body = node('span', label);
          if (sub) body.append(node('small', sub));
          step.append(body, node('span', done ? '완료' : now ? '진행 중' : '대기', 'st'));
          steps.append(step);
        }
        root.append(steps);
      }
    }
    mePanel.querySelector('[data-next="me"]').replaceChildren(nextButton(4));
  }

  /* ---------- 상세 판: 대화 ---------- */
  function linkHeading(link) {
    const heading = node('div', null, 'thread-heading');
    heading.append(node('h4', (link.student_name || '학생') + ' · ' + (link.class_name || '학급')),
      node('p', '담당 교사가 승인한 연결입니다. 연결이 해제되면 이 대화와 가정통신문은 즉시 보이지 않습니다.', 'thread-meta'));
    return heading;
  }
  function panelFrame(title, sub) {
    const frame = node('div', null, 'gp-panel-in');
    const top = node('div', null, 'gp-panel-head');
    const heading = node('h2', title);
    heading.id = 'gp-panel-title';
    heading.append(node('span', sub, 'sub'));
    const close = button('✕', 'gp-close');
    close.setAttribute('aria-label', '닫기');
    close.addEventListener('click', () => panel.close());
    top.append(heading, close);
    const body = node('div', null, 'gp-panel-body');
    frame.append(top, body);
    panel.replaceChildren(frame, portalStatus);   // 판이 열려 있는 동안 알림 글은 판 안에 보여야 가려지지 않는다
    return {frame, body};
  }

  function drawThread(link) {
    const {frame, body} = panelFrame((link.student_name || '학생') + ' 담당 교사', link.class_name || '학급');
    const card = node('article', null, 'thread-card');
    card.append(linkHeading(link));
    const thread = node('div', null, 'message-thread');
    if (!link.messages?.length) thread.append(node('p', '아직 주고받은 메시지가 없습니다.', 'empty-state'));
    for (const message of link.messages || []) {
      const fresh = message.sender_role === 'teacher' && !message.guardian_read_at;
      const row = node('div', null, 'message-row ' + (message.sender_role === 'teacher' ? 'from-teacher' : 'from-guardian') + (fresh ? ' unread' : ''));
      row.append(node('strong', message.sender_role === 'teacher' ? '담당 교사' : '보호자(나)'),
        node('p', message.body || '', 'message-body'),
        node('p', fmt(message.created_at), 'message-time'));
      for (const translation of Object.values(message.translations || {})) {
        const translated = node('div', null, 'message-translation');
        translated.append(node('strong', '번역(' + translation.language + ')'), node('p', translation.text || ''));
        row.append(translated);
      }
      thread.append(row);
    }
    card.append(thread);
    if (unreadOf(link).length) {
      const action = node('div', null, 'read-action');
      const read = button('이 대화를 읽음으로 표시', 'secondary');
      read.setAttribute('data-read-link', link.id);
      read.addEventListener('click', async () => {
        read.disabled = true;
        try {
          await request('inbox-read', {link_id: link.id});
          say('이 대화의 새 메시지만 읽음으로 표시했습니다.');
          await loadInbox();
        } catch (error) { say(error.message); }
        finally { read.disabled = false; }
      });
      action.append(read, node('span', '열어 보기만 해서는 읽음으로 바뀌지 않아요.'));
      card.append(action);
    }
    body.append(card);
    const foot = node('div', null, 'gp-panel-foot');
    const form = node('form', null, 'reply-form');
    const label = node('label', '메시지');
    const textarea = node('textarea', null, '');
    textarea.id = 'gp-reply-text';
    label.htmlFor = textarea.id;
    textarea.maxLength = 2000;
    textarea.rows = 1;
    textarea.placeholder = '담당 교사에게 보낼 내용을 2000자 이내로 적어 주세요.';
    const submit = node('button', '메시지 보내기', 'primary');
    submit.type = 'submit';
    const box = node('div', null, 'reply-box');
    box.append(textarea, submit);
    form.append(label, box);
    form.addEventListener('submit', async event => {
      event.preventDefault();
      if (!textarea.value.trim()) { say('보낼 메시지를 입력해 주세요.'); textarea.focus(); return; }
      submit.disabled = true;
      try {
        await request('message-reply', {link_id: link.id, body: textarea.value.trim()});
        textarea.value = '';
        say('메시지를 보냈습니다.');
        await loadInbox();
      } catch (error) { say(error.message); }
      finally { submit.disabled = false; }
    });
    foot.append(form);
    frame.append(foot);
    requestAnimationFrame(() => { body.scrollTop = body.scrollHeight; });
  }

  /* ---------- 상세 판: 가정통신문 ---------- */
  function versionChanged(action) {
    say('가정통신문이 수정되었거나 발행 취소되었습니다. 새 내용을 확인한 뒤 다시 ' + action + ' 주세요.');
  }

  function drawNotice(link, notice) {
    const {body} = panelFrame(notice.title || '가정통신문', (link.student_name || '학생') + ' · ' + (link.class_name || '학급'));
    const box = node('section', null, 'notice-card');
    const kind = node('h4');
    kind.append(node('span', notice.kind === 'consent' ? '동의 요청' : '안내', 'pill ' + (notice.kind === 'consent' ? 'o' : 'b')),
      node('span', notice.version + '차' + (notice.version > 1 ? ' · 내용이 수정됐어요' : '')),
      node('span', short(notice.published_at)));
    box.append(kind, node('h5', notice.title || '가정통신문'), node('p', notice.content || '', 'notice-content'));
    const readRow = node('div', null, 'read-action');
    readRow.append(node('span', notice.read_at ? '읽음 ' + fmt(notice.read_at) : '아직 읽지 않음', 'thread-meta'));
    if (!notice.read_at) {
      const read = button('이 가정통신문 읽음 확인', 'secondary');
      read.setAttribute('data-read-notice', notice.id);
      read.addEventListener('click', async () => {
        read.disabled = true;
        try {
          await request('notice-read', {link_id: link.id, notice_id: notice.id,
            version: notice.version});
          say('이 가정통신문만 읽음으로 기록했습니다. 읽음은 동의와 별개입니다.');
          await loadInbox();
        } catch (error) {
          if (error.code === 'NOTICE_VERSION_CHANGED') { versionChanged('읽어'); await loadInbox(); }
          else say(error.message);
        }
        finally { read.disabled = false; }
      });
      readRow.prepend(read);
    }
    box.append(readRow);
    if (notice.reply) {
      box.append(node('p', '내 회신: ' + notice.reply.choice_label + (notice.reply.updated_at ? ' · ' + fmt(notice.reply.updated_at) : ''), 'notice-reply-state'));
      if (notice.reply.message) box.append(node('p', notice.reply.message, 'notice-reply-message'));
    }
    box.append(node('p', notice.kind === 'consent' ? '확인·동의·미동의 중 하나를 직접 선택해 주세요. 읽음만으로는 동의가 되지 않습니다.' : '확인을 선택하면 회신으로 기록됩니다. 읽음만으로는 회신이 되지 않습니다.', 'notice-hint'));

    const key = noticeKey(link, notice);
    const form = node('form', null, 'notice-reply-form');
    const set = node('fieldset');
    set.append(node('legend', notice.reply ? '회신 바꾸기' : '회신 고르기'));
    const choices = node('div', null, 'notice-choices');
    for (const choice of notice.choices || []) {
      const option = button(choice.label, '');
      option.dataset.choice = choice.value;
      option.setAttribute('aria-pressed', String(state.pick[key] === choice.value));
      option.addEventListener('click', () => { state.pick[key] = choice.value; drawSheet(); });
      choices.append(option);
    }
    set.append(choices);
    form.append(set);
    if (state.pick[key]) {
      const messageLabel = node('label', '회신에 덧붙일 내용 (선택)');
      const messageInput = node('textarea', null, '');
      messageInput.maxLength = 500;
      messageInput.rows = 2;
      messageInput.placeholder = '500자 이내로 의견을 남길 수 있습니다.';
      messageLabel.append(messageInput);
      const split = node('div', null, 'notice-split');
      const cancel = button('취소', 'secondary');
      cancel.addEventListener('click', () => { delete state.pick[key]; drawSheet(); });
      const send = node('button', '회신 보내기', 'primary');
      send.type = 'submit';
      split.append(cancel, send);
      form.append(messageLabel, split);
      form.addEventListener('submit', async event => {
        event.preventDefault();
        send.disabled = true;
        try {
          await request('notice-reply', {link_id: link.id, notice_id: notice.id,
            version: notice.version, choice: state.pick[key], message: messageInput.value.trim()});
          delete state.pick[key];
          say('회신을 저장했습니다. 앱 회신은 학교의 공식 동의나 법적 전자서명을 대체하지 않습니다.');
          await loadInbox();
        } catch (error) {
          if (error.code === 'NOTICE_VERSION_CHANGED') { delete state.pick[key]; versionChanged('회신해'); await loadInbox(); }
          else say(error.message);
        }
        finally { send.disabled = false; }
      });
    }
    box.append(form, node('p', notice.notice || inbox?.notice || '앱 회신은 학교의 공식 출처를 대체하지 않습니다.', 'notice-disclaimer'));
    body.append(box);
  }

  function drawSheet() {
    if (!state.sheet) return;
    const link = (inbox?.links || []).find(item => item.id === state.sheet.link);
    const notice = state.sheet.notice && link?.notices?.find(item => item.id === state.sheet.notice);
    if (!link || (state.sheet.notice && !notice)) { panel.close(); return; }
    const scroll = panel.querySelector('.gp-panel-body')?.scrollTop;
    if (notice) drawNotice(link, notice); else drawThread(link);
    if (notice && scroll) panel.querySelector('.gp-panel-body').scrollTop = scroll;
  }
  function openThread(linkId) {
    state.sheet = {link: linkId};
    drawSheet();
    if (!panel.open) panel.showModal();
  }
  function openNotice(linkId, noticeId) {
    state.sheet = {link: linkId, notice: noticeId};
    drawSheet();
    if (!panel.open) panel.showModal();
  }
  panel.addEventListener('close', () => { state.sheet = null; portal.append(portalStatus); });
  for (const dialog of [panel, kidSheet]) {
    dialog.addEventListener('click', event => { if (event.target === dialog) dialog.close(); });
  }

  /* ---------- 불러오기 ---------- */
  function renderAll() {
    renderKids();
    renderHomePanel();
    renderHome();
    renderMessages();
    renderNotices();
    renderMe();
    renderNav();
  }

  function renderInbox() {
    renderAll();
    if (panel.open) drawSheet();
  }

  async function loadHome() {
    setHome(await request('home'));
    if (state.kid !== 'all' && !home.links?.some(link => link.id === state.kid)) state.kid = 'all';
    authPanel.hidden = true;
    portal.hidden = false;
    document.body.classList.add('gp-in-portal');
    renderAll();
    maybeCover();
  }

  async function loadInbox() {
    setInbox(await request('inbox'));
    renderInbox();
  }

  async function loadPortal() {
    await loadHome();
    try { await loadInbox(); }
    catch (error) {
      say('메시지와 가정통신문을 불러오지 못했습니다. 잠시 뒤 다시 시도해 주세요.');
    }
  }

  function showPortalTab(next) {
    goTo(Math.max(0, TABS.indexOf(next)), {focus: true});
  }

  document.querySelectorAll('.tab[data-mode]').forEach(tab => tab.addEventListener('click', () => showMode(tab.dataset.mode)));
  document.querySelectorAll('[data-guardian-tab]').forEach(tab => {
    tab.addEventListener('click', () => showPortalTab(tab.dataset.guardianTab));
  });
  goTo(Math.max(0, TABS.indexOf(location.hash.slice(1))));
  const invite = new URLSearchParams(location.search).get('invite');
  if (invite) {
    savedInvite = invite;
    registerForm.elements.invite_code.value = invite;
    acceptForm.elements.invite_code.value = invite;
    showMode('register');
  }

  loginForm.addEventListener('submit', async event => {
    event.preventDefault();
    if (!loginForm.reportValidity()) return;
    const submit = loginForm.querySelector('[type="submit"]');
    submit.disabled = true;
    status.textContent = '로그인 정보를 확인하고 있습니다.';
    try {
      await request('login', {email:loginForm.elements.email.value.trim(), password:loginForm.elements.password.value});
      loginForm.elements.password.value = '';
      if (savedInvite) acceptForm.elements.invite_code.value = savedInvite;
      status.textContent = '';
      await loadPortal();
      goTo(savedInvite ? 4 : 0, {focus: true});
    } catch (error) {
      status.textContent = error.code === 'EMAIL_VERIFICATION_REQUIRED'
        ? '이메일 인증이 필요합니다. 인증 메일의 링크를 누른 뒤 다시 로그인해 주세요.'
        : error.message;
    } finally { submit.disabled = false; }
  });

  registerForm.addEventListener('submit', async event => {
    event.preventDefault();
    if (!registerForm.reportValidity()) return;
    const submit = registerForm.querySelector('[type="submit"]');
    submit.disabled = true;
    status.textContent = '보호자 계정을 만들고 있습니다.';
    try {
      const result = await request('register', {
        name:registerForm.elements.name.value.trim(), invite_code:registerForm.elements.invite_code.value.trim(),
        email:registerForm.elements.email.value.trim(), password:registerForm.elements.password.value
      });
      registerForm.elements.password.value = '';
      status.textContent = result.message + ' 인증 메일이 보이지 않으면 아래에서 다시 보내 주세요.';
      registerForm.reset();
      if (invite) registerForm.elements.invite_code.value = invite;
    } catch (error) {
      if (error.code === 'ACCOUNT_EXISTS') {
        savedInvite = registerForm.elements.invite_code.value.trim();
        showMode('login');
        status.textContent = '이 이메일로 이미 계정이 있습니다. 로그인한 뒤 초대 코드를 연결하면 교사 승인 요청이 등록됩니다.';
      } else status.textContent = error.message;
    }
    finally { submit.disabled = false; }
  });

  $('reset-password').addEventListener('click', async () => {
    const email = loginForm.elements.email.value.trim();
    if (!email) { status.textContent = '먼저 가입한 이메일을 입력해 주세요.'; loginForm.elements.email.focus(); return; }
    status.textContent = '비밀번호 재설정 안내를 요청하고 있습니다.';
    try { const result = await request('password-reset', {email}); status.textContent = result.message; }
    catch (error) { status.textContent = error.message; }
  });

  $('logout').addEventListener('click', async () => {
    try {
      await request('logout', {});
      setInbox(null);
      setHome(null);
      state.kid = 'all'; state.filter = 'all'; state.pick = {};
      for (const key of Object.keys(slStore)) delete slStore[key];
      if (panel.open) panel.close();
      if (kidSheet.open) kidSheet.close();
      portalStatus.textContent = '';
      coverMark(false);
      coverShown = false;
      goTo(0, {instant: true});
      document.body.classList.remove('gp-in-portal');
      portal.hidden = true; authPanel.hidden = false; loginForm.reset(); showMode('login');
    } catch (error) { say('로그아웃 요청이 완료되지 않았습니다. 연결을 확인한 뒤 다시 시도해 주세요.'); }
  });

  acceptForm.addEventListener('submit', async event => {
    event.preventDefault();
    if (!acceptForm.reportValidity()) return;
    const submit = acceptForm.querySelector('[type="submit"]');
    submit.disabled = true;
    try {
      const result = await request('accept-invite', {invite_code:acceptForm.elements.invite_code.value.trim()});
      acceptForm.reset();
      await loadPortal();
      say(result.message);
    } catch (error) { say(error.message); }
    finally { submit.disabled = false; }
  });

  loadPortal().catch(() => {});
})();
