// Page turning of the guardian page: one menu at a time, the page-turn animation, the cover, the back cover, and the
// wheel, touch, drag and key listeners. Statements outside functions use only guardian-core.js and this file;
// names from the other guardian modules are used only inside functions, so the import cycle is safe.
import { portal, deck, secs, TABS, home, state, node, mark, button } from './guardian-core.js';
import { renderNav } from './guardian-menus.js';

/* ---------- 한 번에 한 메뉴: 메뉴 안 내용을 끝까지 본 뒤 한 번 더 굴리면 다음 메뉴 ---------- */
// 960px 이상(PC)에서는 펼친 책: 장마다 왼쪽 면·오른쪽 면이 각자 스크롤 칸이다. 그 아래는 장 하나가 스크롤 칸.
const book = window.matchMedia('(min-width: 960px)');
const reduce = window.matchMedia('(prefers-reduced-motion: reduce)');
const LAST = TABS.length - 1;
const scroller = target => {
  const sec = secs[state.i];
  if (!book.matches) return sec.firstElementChild;
  const near = target instanceof Element ? target.closest('.gp-pl, .gp-pr') : null;
  return near && sec.contains(near) ? near : sec.querySelector('.gp-pr');
};
const atTop = sc => sc.scrollTop <= 1;
const atBottom = sc => sc.scrollTop + sc.clientHeight >= sc.scrollHeight - 1;
let lockUntil = 0, lastWheel = 0, lastInner = 0;
let flipping = null, coverActive = false, coverShown = false, closed = null;
const moving = () => !coverActive && !portal.hidden && book.matches && !reduce.matches;

/* ---------- 장 넘김의 모양(레퍼런스 영상을 0.1초 단위로 보고 맞춤) ---------- */
// 세 단계: ① 바깥 모서리부터 들림 → ② 활처럼 휜 채 제본선을 넘어감 → ③ 반대쪽에 닿은 뒤 모서리가 늦게 내려앉음.
// 넘어가는 장은 세로 띠 여러 개를 제본선부터 이어 붙인 것이다. root = 제본선에 붙은 첫 띠의 각도,
// lift = 바깥 띠일수록 더 들리는 말림(①), bow = 바깥이 뒤처지는 휨(②·③).
const SHAPE = [
  {t: 0, root: 0, lift: 0, bow: 0, easing: 'cubic-bezier(.55,0,.85,.6)'},
  {t: .16, root: -5, lift: 1, bow: 0, easing: 'linear'},
  {t: .42, root: -92, lift: 0, bow: 1, easing: 'cubic-bezier(.3,.35,.55,1)'},
  {t: .66, root: -171, lift: 0, bow: .75, easing: 'cubic-bezier(.3,0,.5,1)'},
  {t: .84, root: -180.8, lift: 0, bow: .2, easing: 'cubic-bezier(.4,0,.5,1)'},
  {t: 1, root: -180, lift: 0, bow: 0},
];
const LIFT = 26, BOW = 32;                  // 바깥 끝 띠가 첫 띠보다 더 꺾이는 각도(도)
const TURN_MS = 700, STRIPS = 6;            // 한 장 넘김
const RIFFLE_MS = 460, RIFFLE_GAP = 120, RIFFLE_STRIPS = 2;   // 여러 장 건너뛰기: 한 장씩 빠르게 연달아
const SEAM = .75;                           // 띠 사이 틈이 보이지 않게 양옆으로 겹치는 폭(px)

// 띠 k의 각도: 첫 띠는 root, 나머지는 앞 띠보다 더 꺾이는 각도
function bends(n, frame) {
  const total = n * (n - 1) / 2 || 1;
  const out = [frame.root];
  for (let k = 1; k < n; k++) out.push(-LIFT * frame.lift * k / total + BOW * frame.bow / Math.max(1, n - 1));
  return out;
}
// 빛은 왼쪽 위 앞에서 온다: 장이 세워질수록 어둡고, 눕혀질수록 밝다
function shadeOf(angle, back) {
  const a = Math.min(180, Math.abs(angle));
  const x = Math.max(0, Math.min(1, back ? (180 - a) / 90 : a / 90));
  return Number((.34 * x ** 1.4).toFixed(3));
}
const easingOf = frame => frame.easing || 'linear';

// 면 한 조각의 복제: id를 모두 지우고(같은 id가 둘 생기지 않게), x부터 w 폭만 보이게 둔다
function face(sec, x, w, W, kind, seam = SEAM) {
  const item = node('div', null, 'gp-face ' + kind);
  const copy = sec.cloneNode(true);
  copy.removeAttribute('id');
  copy.querySelectorAll('[id]').forEach(el => el.removeAttribute('id'));
  copy.removeAttribute('inert');
  copy.classList.add('is-open');
  copy.classList.remove('is-turning-out');
  copy.style.clipPath = '';
  copy.style.width = W + 'px';
  copy.style.left = (seam - x) + 'px';
  const left = x < W / 2;
  copy.querySelector(left ? '.gp-pr' : '.gp-pl')?.replaceChildren();   // 보이지 않는 쪽 면은 비워 가볍게
  const shade = node('div', null, 'gp-shade');
  item.append(copy, shade);
  item._shade = shade;
  item._scroll = [sec.querySelector(left ? '.gp-pl' : '.gp-pr'), copy.querySelector(left ? '.gp-pl' : '.gp-pr')];
  return item;
}
// 복제한 면의 스크롤 위치를 원래 값으로(문서에 넣은 뒤에)
const restoreScroll = faces => faces.forEach(item => { const [from, to] = item._scroll; if (from && to) to.scrollTop = from.scrollTop; });

// 넘어가는 장 하나: 띠 n개를 제본선부터 안으로 이어 붙인다(띠 k+1은 띠 k의 자식이라 k가 돌면 함께 돈다)
function buildLeaf(fromSec, toSec, forward, n, W) {
  const s = W / 2 / n;
  const leaf = node('div', null, 'gp-leaf ' + (forward ? 'dir-fwd' : 'dir-back'));
  leaf.inert = true;
  leaf.setAttribute('aria-hidden', 'true');
  const strips = [];
  let parent = leaf;
  for (let k = 0; k < n; k++) {
    const strip = node('div', null, 'gp-strip');
    strip.style.width = s + 'px';
    // 앞으로: 앞면 = 지금 장 오른쪽 면의 k번째 조각, 뒷면 = 새 장 왼쪽 면의 같은 자리. 뒤로는 거울.
    const front = face(fromSec, (forward ? n + k : n - k - 1) * s, s, W, 'f-front');
    const back = face(toSec, (forward ? n - k - 1 : n + k) * s, s, W, 'f-back');
    strip.append(front, back);
    parent.append(strip);
    strips.push({strip, front, back});
    parent = strip;
  }
  return {leaf, strips};
}

function animateLeaf(built, forward, timing, z) {
  const sign = forward ? 1 : -1, n = built.strips.length;
  // 여러 장이 겹쳐 넘어갈 때는 지나쳤다 돌아오는 움직임을 빼야 아래 장이 위로 비치지 않는다
  const frames = SHAPE.map(frame => bends(n, z ? {...frame, root: Math.max(-180, frame.root)} : frame));
  const anims = [];
  built.strips.forEach((part, k) => {
    // 여러 장일 때 장마다 0.8px씩 깊이를 달리해 겹친 순서가 넘김 앞뒤로 바르게 바뀐다
    const depth = k === 0 && z ? ` translateZ(${z}px)` : '';
    anims.push(part.strip.animate(SHAPE.map((frame, j) => ({offset: frame.t, easing: easingOf(frame),
      transform: `rotateY(${(sign * frames[j][k]).toFixed(2)}deg)` + depth})), timing));
    const total = frames.map(list => list.slice(0, k + 1).reduce((a, b) => a + b, 0));
    for (const [item, back] of [[part.front, false], [part.back, true]]) {
      anims.push(item._shade.animate(SHAPE.map((frame, j) => ({offset: frame.t, easing: easingOf(frame), opacity: shadeOf(total[j], back)})), timing));
    }
  });
  return anims;
}

// 넘김 하나(여러 장 건너뛰기면 장 여러 개가 0.12초 간격으로): 끝나면 복제를 모두 지운다
function startFlip(from, to, focus, drag) {
  const forward = to > from, dir = forward ? 'dir-fwd' : 'dir-back';
  const steps = [];
  for (let i = from; i !== to; i += forward ? 1 : -1) steps.push([i, i + (forward ? 1 : -1)]);
  const single = steps.length === 1;
  const n = single ? STRIPS : RIFFLE_STRIPS, duration = single ? TURN_MS : RIFFLE_MS;
  const total = (steps.length - 1) * RIFFLE_GAP + duration;
  const W = deck.clientWidth;
  const fromSec = secs[from], toSec = secs[to];
  const flips = node('div', null, 'gp-flips');
  flips.setAttribute('aria-hidden', 'true');
  const leaves = steps.map(([a, b]) => buildLeaf(secs[a], secs[b], forward, n, W));
  leaves.forEach(built => flips.append(built.leaf));
  const under = node('div', null, 'gp-floor f-under ' + dir), land = node('div', null, 'gp-floor f-land ' + dir);
  const cast = node('div', null, 'gp-cast ' + dir);
  [under, land, cast].forEach(item => item.setAttribute('aria-hidden', 'true'));
  cast.append(node('i'));
  deck.append(under, land, flips);
  portal.insertBefore(cast, deck);
  deck.classList.add('is-turning');
  fromSec.classList.add('is-turning-out');
  fromSec.style.clipPath = forward ? 'inset(0 50% 0 0)' : 'inset(0 0 0 50%)';
  toSec.style.clipPath = forward ? 'inset(0 0 0 50%)' : 'inset(0 50% 0 0)';
  restoreScroll(leaves.flatMap(built => built.strips.flatMap(part => [part.front, part.back])));

  const anims = [];
  leaves.forEach((built, j) => anims.push(...animateLeaf(built, forward, {duration, delay: j * RIFFLE_GAP, fill: 'both'}, single ? 0 : -1.5 * (j + 1))));
  const whole = {duration: total, fill: 'both'};
  const offsets = SHAPE.map(frame => frame.t);
  // 아래 면의 그늘: 드러나는 쪽은 장이 들릴 때, 덮이는 쪽은 장이 내려앉을 때 짙다
  const master = under.animate([0, .5, .85, .35, 0, 0].map((opacity, j) => ({offset: offsets[j], opacity})), whole);
  anims.push(master, land.animate([0, 0, .2, .85, .3, 0].map((opacity, j) => ({offset: offsets[j], opacity})), whole));
  // 책상 위 그림자: 빛이 왼쪽 위에서 오므로 늘 오른쪽 아래로 진다. 장이 세워질 때 책 아래로 삐져나온다.
  anims.push(cast.firstChild.animate([
    {opacity: 0, transform: 'translate(0, 0) scaleX(1)'},
    {opacity: .5, transform: 'translate(10px, 8px) scaleX(1)'},
    {opacity: .55, transform: 'translate(34px, 28px) scaleX(.42)'},
    {opacity: .4, transform: 'translate(14px, 18px) scaleX(-.8)'},
    {opacity: .12, transform: 'translate(4px, 6px) scaleX(-1)'},
    {opacity: 0, transform: 'translate(0, 0) scaleX(-1)'},
  ].map((frame, j) => ({...frame, offset: offsets[j], easing: easingOf(SHAPE[j])})), whole));

  let done = false, after = null;
  const handle = {
    from, to, total,
    end() {
      if (done) return;
      done = true;
      anims.forEach(anim => { anim.onfinish = null; anim.cancel(); });
      flips.remove(); under.remove(); land.remove(); cast.remove();
      fromSec.classList.remove('is-turning-out');
      fromSec.style.clipPath = '';
      toSec.style.clipPath = '';
      deck.classList.remove('is-turning');
      if (flipping === handle) flipping = null;
      if (after) after();
      else if (focus) toSec.querySelector('h3')?.focus({preventScroll: true});
    },
    // 끌어서 넘기기: 0~1 사이 위치로 멈춰 세운다
    seek(p) { anims.forEach(anim => { anim.pause(); anim.currentTime = Math.max(0, Math.min(.999, p)) * total; }); },
    release(commit, then) {
      after = then || null;
      master.onfinish = () => handle.end();
      anims.forEach(anim => { anim.playbackRate = commit ? 1 : -1.4; anim.play(); });
    },
  };
  if (drag) handle.seek(0);
  else master.onfinish = () => handle.end();
  flipping = handle;
  return handle;
}

export function goTo(n, {focus = false, instant = false, drag = false, keep = false} = {}) {
  if (closed) {                            // 뒤표지가 덮여 있으면 먼저 책을 다시 펼친다
    if (n > LAST) return null;
    const target = Math.max(0, Math.min(LAST, n));
    reopen(instant || !moving(), () => { if (target !== state.i) goTo(target, {focus}); else if (focus) secs[state.i].querySelector('h3')?.focus({preventScroll: true}); });
    return null;
  }
  if (n > LAST && state.i === LAST && canClose()) { closeBook(instant); return null; }
  n = Math.max(0, Math.min(LAST, n));
  if (flipping) flipping.end();            // 넘기는 중 새 요청: 지금 넘김을 끝 상태로 마치고 새 넘김을 시작
  const from = state.i;
  const moved = n !== from;
  state.i = n;
  document.documentElement.style.setProperty('--gp-i', n);
  secs.forEach((sec, k) => { sec.inert = k !== n; sec.classList.toggle('is-open', k === n); });
  if (moved) {
    lockUntil = performance.now() + TURN_MS + 40;
    if (!keep) secs[n].querySelectorAll('.gp-pl, .gp-pr').forEach(side => { side.scrollTop = 0; });
  }
  renderNav();
  history.replaceState(null, '', location.pathname + location.search + '#' + TABS[n]);
  if (moved && !instant && moving()) return startFlip(from, n, focus, drag);
  if (focus) setTimeout(() => secs[n].querySelector('h3')?.focus({preventScroll: true}), 60);
  return null;
}

/* ---------- 끌어서 넘기기(PC 마우스): 면 바깥 여백을 잡고 끌면 장이 손을 따라 넘어간다 ---------- */
const GRAB = 56;                           // 면 바깥 가장자리에서 잡을 수 있는 폭(px)
function grabSide(event) {
  if (!moving() || closed || flipping || event.pointerType === 'touch') return 0;
  if (!(event.target instanceof Element) || event.target.closest('button, a, input, textarea, select, label, summary, [tabindex], .card')) return 0;
  const rect = deck.getBoundingClientRect();
  const pane = secs[state.i].querySelector(event.clientX > rect.left + rect.width / 2 ? '.gp-pr' : '.gp-pl');
  const bar = pane ? pane.offsetWidth - pane.clientWidth : 0;     // 오른쪽 면의 스크롤 막대는 잡지 않는다
  if (event.clientX >= rect.right - GRAB && event.clientX < rect.right - bar && state.i < LAST) return 1;
  if (event.clientX <= rect.left + GRAB && state.i > 0) return -1;
  return 0;
}
// 손의 가로 위치 → 장 각도 → 넘김 진행(0~1)
function progressAt(angle) {
  for (let j = 1; j < SHAPE.length; j++) {
    const a = -SHAPE[j - 1].root, b = -SHAPE[j].root;
    if (angle <= b) return SHAPE[j - 1].t + (SHAPE[j].t - SHAPE[j - 1].t) * Math.max(0, (angle - a) / (b - a || 1));
  }
  return .999;
}
let drag = null;
deck.addEventListener('pointerdown', event => {
  if (event.button !== 0) return;
  const side = grabSide(event);
  if (!side) return;
  event.preventDefault();
  drag = {side, id: event.pointerId, x: event.clientX, t: performance.now(), v: 0, handle: null, from: state.i};
  deck.setPointerCapture(event.pointerId);
  deck.style.cursor = 'grabbing';
});
deck.addEventListener('pointermove', event => {
  if (!drag) { deck.style.cursor = grabSide(event) ? 'grab' : ''; return; }
  if (event.pointerId !== drag.id) return;
  const d = (event.clientX - drag.x) * -drag.side;            // 제본선 쪽으로 간 거리
  if (!drag.handle) {
    if (d < 6) return;
    drag.handle = goTo(drag.from + drag.side, {drag: true});
    if (!drag.handle) { drag = null; deck.style.cursor = ''; return; }
  }
  const half = deck.clientWidth / 2;
  const angle = Math.acos(Math.max(-1, Math.min(1, 1 - d / half))) * 180 / Math.PI;
  const now = performance.now();
  drag.v = (d - (drag.d || 0)) / Math.max(1, now - drag.t);
  drag.d = d; drag.t = now; drag.angle = angle;
  drag.handle.seek(progressAt(angle));
});
function dragEnd(event) {
  if (!drag || event.pointerId !== drag.id) return;
  const {handle, from, angle = 0, v, t: lastMove} = drag;
  drag = null;
  deck.style.cursor = '';
  if (!handle) return;
  // 절반 가까이 넘겼거나, 놓기 직전까지 빠르게 밀고 있었으면(멈췄다 놓으면 아님) 넘긴다
  const flick = v > .5 && performance.now() - lastMove < 90;
  const commit = event.type === 'pointerup' && (angle > 70 || flick);
  lockUntil = performance.now() + 400;
  if (commit) handle.release(true, () => secs[state.i].querySelector('h3')?.focus({preventScroll: true}));
  else handle.release(false, () => goTo(from, {instant: true, keep: true}));
}
deck.addEventListener('pointerup', dragEnd);
deck.addEventListener('pointercancel', dragEnd);

/* ---------- 표지(PC·동작 줄이기 아닐 때·탭 한 번에 한 번): 로그인하면 저절로 열린다 ---------- */
// 레퍼런스 속도: 닫힌 책이 책상에 놓이고(0.45초) 잠깐 멈춘 뒤, 앞표지가 제본선을 축으로 1.7초 동안 열리며
// 책 전체가 가운데로 미끄러진다. 표지 안쪽 면은 첫 펼침면의 왼쪽 면이라, 다 열리면 그대로 이어진다.
const COVER_KEY = 'gp-cover-seen';
const COVER = {drop: 450, hold: 300, open: 1700};
function coverSeen() { try { return !!sessionStorage.getItem(COVER_KEY); } catch (error) { return false; } }
export function coverMark(on) { try { if (on) sessionStorage.setItem(COVER_KEY, '1'); else sessionStorage.removeItem(COVER_KEY); } catch (error) { /* 저장소를 못 써도 표지는 그냥 보여 준다 */ } }

function sprout(className) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', '0 0 64 64');
  svg.setAttribute('class', className);
  for (const d of ['M32 56V30', 'M32 34C32 22 22 14 10 16c0 12 8 20 22 18z', 'M32 28c0-10 8-18 20-18 0 10-7 17-20 18z', 'M20 56h24']) {
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    path.setAttribute('d', d);
    svg.append(path);
  }
  return svg;
}
// 하드커버 한 장: 앞(a)·뒤(b) 두 면. 제본선(왼쪽 끝)을 축으로 돈다.
function board(a, b) {
  const item = node('div', null, 'gp-board');
  const sideA = node('div', null, 'gp-board-a'), sideB = node('div', null, 'gp-board-b');
  const shadeA = node('div', null, 'gp-shade'), shadeB = node('div', null, 'gp-shade');
  sideA.append(a, shadeA);
  sideB.append(b, shadeB);
  item.append(sideA, sideB);
  return {item, shadeA, shadeB};
}
const BOARD_SHADE_A = [{opacity: 0}, {opacity: .38, offset: .5}, {opacity: .38}];
const BOARD_SHADE_B = [{opacity: .45}, {opacity: .45, offset: .5}, {opacity: 0}];

export function maybeCover() {
  if (coverShown || coverActive || !book.matches || reduce.matches || coverSeen()) return;
  coverShown = true;
  coverActive = true;
  const W = deck.clientWidth;
  const name = String(home?.guardian?.name || '').trim() || '보호자';
  const wrap = node('div', null, 'gp-cover');
  wrap.id = 'gp-cover';
  wrap.setAttribute('aria-hidden', 'true');
  const outside = node('div', null, 'gp-cover-out');
  const kind = node('p', null, 'gp-cover-kind');
  kind.append(mark('보호자 포털', 'y'));
  outside.append(sprout('gp-cover-sprout'), node('p', '생각쑥쑥', 'gp-cover-title'), kind, node('p', name + '님의 배움 책', 'gp-cover-name'));
  const inside = face(secs[state.i], 0, W / 2, W, 'b-page', 0);
  const cover = board(outside, inside);
  wrap.append(cover.item);
  portal.insertBefore(wrap, deck.nextSibling);
  restoreScroll([inside]);
  portal.classList.add('gp-opening');
  portal.inert = true;
  const start = COVER.drop + COVER.hold, all = start + COVER.open;
  const slide = [{translate: '-75% 0'}, {translate: '-75% 0', offset: start / all, easing: 'cubic-bezier(.45,0,.25,1)'}, {translate: '-50% 0'}];
  const timing = {duration: all, fill: 'both'};
  const open = {duration: COVER.open, delay: start, fill: 'both', easing: 'cubic-bezier(.5,.05,.25,1)'};
  // 책이 책상 위로 내려앉는다(돌아가는 표지에 투명도를 주면 3D가 납작해지므로 표지 묶음과 책 전체에 준다)
  const drop = [{opacity: 0, transform: 'translateY(-18px) scale(1.035)'}, {opacity: 1, offset: 160 / all}, {transform: 'none', offset: COVER.drop / all, easing: 'cubic-bezier(.2,.7,.3,1)'}, {opacity: 1, transform: 'none'}];
  const anims = [
    wrap.animate(slide, timing), deck.animate(slide, timing),
    wrap.animate(drop, timing), deck.animate(drop, timing),
    cover.item.animate([{transform: 'rotateY(0deg)'}, {transform: 'rotateY(-180deg)'}], open),
    cover.shadeA.animate(BOARD_SHADE_A, open), cover.shadeB.animate(BOARD_SHADE_B, open),
  ];
  let done = false;
  const end = () => {
    if (done) return;
    done = true;
    clearTimeout(refresh);
    anims.forEach(anim => { anim.onfinish = null; anim.cancel(); });
    document.removeEventListener('pointerdown', end, true);
    document.removeEventListener('keydown', skipKey, true);
    wrap.remove();
    portal.classList.remove('gp-opening');
    portal.inert = false;
    coverActive = false;
    coverMark(true);
    secs[state.i].querySelector('h3')?.focus({preventScroll: true});
  };
  const skipKey = event => { event.stopPropagation(); end(); };   // 건너뛰는 키가 장 넘김으로 이어지지 않게
  anims[0].onfinish = end;
  // 표지 안쪽 면(첫 펼침면의 왼쪽 면)은 표지가 세워질 때 다시 복제한다: 그사이 메시지·통신문이 도착했을 수 있다
  const refresh = setTimeout(() => {
    if (done) return;
    const fresh = face(secs[state.i], 0, W / 2, W, 'b-page', 0);
    inside.replaceWith(fresh);
    restoreScroll([fresh]);
  }, start + COVER.open * .4);
  document.addEventListener('pointerdown', end, true);   // 아무 곳이나 누르거나 아무 키나 누르면 건너뛴다
  document.addEventListener('keydown', skipKey, true);
}

/* ---------- 뒤표지(PC): 마지막 장(내 정보)에서 한 장 더 넘기면 책이 덮인다 ---------- */
export const isClosed = () => !!closed;
export const canClose = () => book.matches && !portal.hidden && !coverActive;
const CLOSE_MS = 900;

function closeBook(instant) {
  if (closed || !canClose()) return;
  if (flipping) flipping.end();
  const W = deck.clientWidth;
  const wrap = node('div', null, 'gp-end');
  wrap.id = 'gp-back';
  const outside = node('div', null, 'gp-cover-out is-back');
  outside.setAttribute('aria-hidden', 'true');
  outside.append(sprout('gp-cover-sprout'), node('p', '생각쑥쑥', 'gp-cover-title'), node('p', '학교와 가정이 함께 읽는 배움 책', 'gp-cover-name'));
  const inside = face(secs[LAST], W / 2, W / 2, W, 'b-page', 0);
  inside.setAttribute('aria-hidden', 'true');
  inside.inert = true;
  const back = board(inside, outside);
  back.item.setAttribute('aria-hidden', 'true');
  const text = node('div', null, 'gp-end-text');
  text.setAttribute('role', 'region');
  text.setAttribute('aria-label', '뒤표지');
  const title = node('h3', '마지막 장까지 넘기셨어요');
  title.tabIndex = -1;
  const again = button('첫 장(홈)부터 다시 보기', 'primary'), last = button('마지막 장으로 돌아가기', 'secondary');
  again.addEventListener('click', () => goTo(0, {focus: true}));
  last.addEventListener('click', () => goTo(LAST, {focus: true}));
  const actions = node('div', null, 'gp-end-actions');
  actions.append(again, last);
  text.append(node('p', '뒤표지', 'eyebrow'), title, node('p', '새 소식이 오면 첫 장 홈의 ‘확인할 것’에 먼저 보여 드려요.', 'gp-end-lede'), actions);
  wrap.append(back.item, text);
  portal.insertBefore(wrap, deck.nextSibling);
  restoreScroll([inside]);
  portal.classList.add('gp-closed');
  deck.inert = true;
  closed = {wrap, back, text, anims: []};
  renderNav();
  if (!instant && moving()) {
    const timing = {duration: CLOSE_MS, fill: 'both', easing: 'cubic-bezier(.45,.05,.25,1)'};
    closed.anims = [
      back.item.animate([{transform: 'rotateY(0deg)'}, {transform: 'rotateY(-180deg)'}], timing),
      back.shadeA.animate(BOARD_SHADE_A, timing), back.shadeB.animate(BOARD_SHADE_B, timing),
      text.animate([{opacity: 0, transform: 'translateX(-12px)'}, {opacity: 0, transform: 'translateX(-12px)', offset: .6}, {opacity: 1, transform: 'none'}], {duration: CLOSE_MS + 250, fill: 'both', easing: 'ease-out'}),
    ];
    hush(closed.anims[0]);
  }
  else back.item.style.transform = 'rotateY(-180deg)';
  title.focus({preventScroll: true});
}

// 뒤표지가 덮이거나 펴지는 동안 책상의 나뭇잎 그림자를 멈춘다(그만큼 가볍게)
function hush(anim) {
  portal.classList.add('gp-shutting');
  const done = () => portal.classList.remove('gp-shutting');
  anim.finished.then(done, done);
}

function reopen(instant, then) {
  if (!closed || closed.leaving) return;
  const {wrap, back, text} = closed;
  closed.leaving = true;
  closed.anims.forEach(anim => anim.cancel());
  const finish = () => {
    wrap.remove();
    portal.classList.remove('gp-closed');
    deck.inert = false;
    closed = null;
    renderNav();
    if (then) then();
  };
  if (instant) { finish(); return; }
  const timing = {duration: CLOSE_MS * .8, fill: 'both', easing: 'cubic-bezier(.45,.05,.25,1)'};
  text.animate([{opacity: 1}, {opacity: 0}], {duration: 200, fill: 'both'});
  const flip = back.item.animate([{transform: 'rotateY(-180deg)'}, {transform: 'rotateY(0deg)'}], timing);
  back.shadeA.animate([...BOARD_SHADE_A].reverse(), timing);
  back.shadeB.animate([...BOARD_SHADE_B].reverse(), timing);
  hush(flip);
  flip.onfinish = finish;
}
// 로그아웃하거나 휴대폰 크기로 바뀌면 덮인 책을 바로 편다
export function resetBook() { if (closed) reopen(true); }
book.addEventListener('change', () => { if (!book.matches) resetBook(); });

document.querySelectorAll('[data-turn]').forEach(arrow => {
  // 덮인 책에서 ← 화살표는 마지막 장(내 정보)을 다시 편다
  arrow.addEventListener('click', () => goTo(closed ? LAST : state.i + Number(arrow.dataset.turn), {focus: true}));
});

// 책에서는 책상(책 밖)에서 굴려도 오른쪽 면 기준으로 넘어간다. 휴대폰에서는 지금처럼 덱 위에서만.
portal.addEventListener('wheel', event => {
  if (!book.matches && !deck.contains(event.target)) return;
  if (event.target instanceof Element && event.target.closest('.gp-top')) return;   // 자녀 칩 줄 위에서는 넘기지 않는다
  if (Math.abs(event.deltaY) < Math.abs(event.deltaX) || Math.abs(event.deltaY) < 2) return;
  const now = performance.now(), gap = now - lastWheel; lastWheel = now;
  if (closed) {
    event.preventDefault();
    if (event.deltaY < 0 && now >= lockUntil && gap >= 180) { lockUntil = now + 900; goTo(LAST); }
    return;
  }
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
  if (closed) {                            // 덮인 책: ←, Esc, PageUp으로 다시 편다
    if (['ArrowLeft', 'Escape', 'PageUp'].includes(event.key) && !event.target.closest('input, textarea, select')) {
      event.preventDefault();
      goTo(LAST, {focus: true});
    }
    return;
  }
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
