// Page turning of the guardian page: one menu at a time, the page-turn animation, the cover, and the
// wheel, touch and key listeners. Statements outside functions use only guardian-core.js and this file;
// names from the other guardian modules are used only inside functions, so the import cycle is safe.
import { portal, deck, secs, TABS, home, state, node, mark } from './guardian-core.js';
import { renderNav } from './guardian-menus.js';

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

export function goTo(n, {focus = false, instant = false} = {}) {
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
export function coverMark(on) { try { if (on) sessionStorage.setItem(COVER_KEY, '1'); else sessionStorage.removeItem(COVER_KEY); } catch (error) { /* 저장소를 못 써도 표지는 그냥 보여 준다 */ } }

export function maybeCover() {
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

// guardian.js resets `coverShown` on logout; an imported name cannot be assigned, so it calls this.
export function setCoverShown(value) { coverShown = value; }
