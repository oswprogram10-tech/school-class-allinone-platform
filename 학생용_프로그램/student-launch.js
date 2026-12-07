/* 학생 첫 화면 전환 (student-launch.css와 짝, 학생 essay.html에서만 읽음).
   움직임 수치는 brand.dropbox.com 첫 화면에서 잰 값을 그대로 씀
   (시안: experiments/student-login-transition/index.html).

   essay.js가 부르는 것 (없으면 essay.js는 예전대로 동작):
     StudentLaunch.active()        이 전환을 써도 되는지(학생 화면, 고대비 아님)
     StudentLaunch.intro()         로그인 화면이 보일 때 첫 등장. 처리했으면 true
     StudentLaunch.success(name)   초록 ✓ 결과 창 → 잠시 뒤 끝나는 Promise
     StudentLaunch.fail(error)     빨강 ✕ 결과 창 → 로그인으로 되돌린 뒤 true
     StudentLaunch.reset()         결과 창 없이 로그인 상태로
     StudentLaunch.board(el)       시작 타일 판이 그려질 때
     StudentLaunch.playIn()        로그인 뒤 타일이 사방에서 모여드는 전환
     StudentLaunch.enlarge(tile)   누른 타일이 화면 전체로 커짐 → 원래 색(또는 null) */
(function () {
  'use strict';
  if (typeof window === 'undefined' || typeof document === 'undefined') return;
  const body = document.body;
  if (!body || !body.dataset || body.dataset.role !== 'student') return;

  const NS = 'http://www.w3.org/2000/svg';
  const LOGO = [
    'M100 298c56-26 108-24 156 8 48-32 100-34 156-8v104c-56-26-108-24-156 8-48-32-100-34-156-8V298Z',
    'M256 306v-96m0 30c-46 0-72-25-76-62 44-2 73 17 76 62Zm0-30c3-45 32-64 76-62-4 37-30 62-76 62Z'
  ];
  const CHECK = 'M12 25l8 8 16-18';
  const CROSS = 'M14 14l20 20M34 14 14 34';
  const EYE = 'M2 12s3.6-6 10-6 10 6 10 6-3.6 6-10 6S2 12 2 12zM12 9.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z';
  // 원본 값 그대로: 타일마다 날아오는 방향과 거리
  const DESKTOP = [[4, 2], [-0.1, 1], [-1, -0.1], [-4, 2], [4, -2], [1, 0.1], [0.1, -1], [-4, -2]];
  const MOBILE = [[2, 3], [-2, 3], [0.25, 1.5], [-1.5, 0.25], [1.5, -0.25], [-0.25, -1.5], [2, -3], [-2, -3]];
  const INITIAL_SCALE = 2;
  const RESIZE = '0.6s cubic-bezier(.5,0,.2,1)';
  const SQ2 = 'var(--launch-sq2)';

  function cubicBezier(x1, y1, x2, y2) {
    const cx = 3 * x1, bx = 3 * (x2 - x1) - cx, ax = 1 - cx - bx;
    const cy = 3 * y1, by = 3 * (y2 - y1) - cy, ay = 1 - cy - by;
    const sx = t => ((ax * t + bx) * t + cx) * t, sy = t => ((ay * t + by) * t + cy) * t;
    return x => {
      if (x <= 0) return 0;
      if (x >= 1) return 1;
      let lo = 0, hi = 1, t = x;
      for (let i = 0; i < 30; i++) { if (sx(t) < x) lo = t; else hi = t; t = (lo + hi) / 2; }
      return sy(t);
    };
  }
  const ease = cubicBezier(1, 0.25, 0.85, 1);
  const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
  const reduced = () => !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  const active = () => body.classList.contains('student-launch') && !body.classList.contains('theme-high-contrast');
  const narrow = () => window.innerWidth <= 991;
  const frame2 = fn => requestAnimationFrame(() => requestAnimationFrame(fn));

  function svg(viewBox, paths, className, measured) {
    const node = document.createElementNS(NS, 'svg');
    node.setAttribute('viewBox', viewBox);
    node.setAttribute('aria-hidden', 'true');
    node.setAttribute('focusable', 'false');
    if (className) node.setAttribute('class', className);
    paths.forEach(d => {
      const path = document.createElementNS(NS, 'path');
      path.setAttribute('d', d);
      if (measured) path.setAttribute('pathLength', '1');
      node.append(path);
    });
    return node;
  }
  function makeFrame() {
    const frame = document.createElement('div');
    frame.className = 'launch-frame';
    frame.setAttribute('aria-hidden', 'true');
    ['l', 'r', 't', 'b'].forEach(side => { const line = document.createElement('i'); line.className = side; frame.append(line); });
    return frame;
  }
  function makeResult() {
    const box = document.createElement('div');
    box.className = 'launch-result';
    const icon = svg('0 0 48 48', [CHECK], null, true);
    const title = document.createElement('p'); title.className = 'launch-result-title';
    const text = document.createElement('p'); text.className = 'launch-result-text';
    box.append(icon, title, text);
    return {box, path: icon.querySelector('path'), title, text};
  }

  // ---------------------------------------------------------------- 로그인
  let auth = null, panel = null, inner = null, frame = null, result = null, errorLine = null, form = null;
  let introTimer = 0;
  let pending = null; // 로그인 성공 뒤 타일 판이 이어 받을 결과 문구

  function init() {
    auth = document.getElementById('auth');
    panel = auth && auth.querySelector('.login-panel');
    inner = panel && panel.querySelector('.login-panel-inner');
    form = document.getElementById('login-form');
    if (!auth || !panel || !inner || !form) return;
    body.classList.add('student-launch');
    // 빈 칸으로 누르면 브라우저 기본 말풍선(기기 언어에 따라 영어)이 뜨므로 우리말 안내로 바꾼다.
    form.querySelectorAll('input[required]').forEach(input => {
      const message = input.name === 'login' ? '로그인 ID를 적어 주세요.' : '접속 코드를 적어 주세요.';
      input.addEventListener('invalid', () => { if (input.validity.valueMissing) input.setCustomValidity(message); });
      input.addEventListener('input', () => input.setCustomValidity(''));
    });
    frame = makeFrame();
    auth.insertBefore(frame, auth.firstChild);
    result = makeResult();
    result.box.setAttribute('role', 'status');
    result.box.setAttribute('aria-live', 'polite');
    const logo = document.createElement('div');
    logo.className = 'launch-logo';
    logo.setAttribute('aria-hidden', 'true');
    logo.append(svg('88 110 336 310', LOGO, null, true));
    panel.append(result.box, logo);
    auth.classList.add('launch-final');

    errorLine = document.createElement('p');
    errorLine.className = 'launch-error';
    errorLine.setAttribute('role', 'alert');
    form.after(errorLine);

    const code = form.querySelector('input[name="password"]');
    const codeLabel = code && code.closest('label');
    if (codeLabel) {
      const eye = document.createElement('button');
      eye.type = 'button';
      eye.className = 'launch-eye';
      eye.setAttribute('aria-label', '접속 코드 보기');
      eye.setAttribute('aria-pressed', 'false');
      const lineIcon = typeof window.studentIcon === 'function' ? window.studentIcon : null;
      if (lineIcon) eye.append(lineIcon('eye'));
      else {
        eye.append(svg('0 0 24 24', [EYE]));
        eye.querySelector('path').setAttribute('fill', 'none');
        eye.querySelector('path').setAttribute('stroke', 'currentColor');
        eye.querySelector('path').setAttribute('stroke-width', '1.8');
      }
      eye.addEventListener('click', event => {
        event.preventDefault();
        const show = code.type === 'password';
        code.type = show ? 'text' : 'password';
        // 보이는 중에는 '가리기' 눈(빗금)으로 바꾼다.
        if (lineIcon) eye.replaceChildren(lineIcon(show ? 'eye-off' : 'eye'));
        eye.setAttribute('aria-pressed', String(show));
        eye.setAttribute('aria-label', show ? '접속 코드 숨기기' : '접속 코드 보기');
      });
      codeLabel.append(eye);
    }
    form.addEventListener('input', clearError);
    inner.addEventListener('click', event => {
      if (event.target && event.target.closest && event.target.closest('.code-key, .login-who-name')) clearError();
    });
  }
  function clearError() {
    if (!panel) return;
    panel.classList.remove('is-error');
    if (errorLine) errorLine.textContent = '';
    form && form.querySelectorAll('input').forEach(input => input.removeAttribute('aria-invalid'));
  }
  function sizeSquare(size, transition) {
    panel.style.transition = transition || '';
    frame.style.transition = transition || '';
    panel.style.width = panel.style.height = size || '';
    frame.style.width = frame.style.height = size || '';
  }
  function setInert(on) {
    if ('inert' in inner) inner.inert = on;
    if (on) inner.setAttribute('aria-hidden', 'true'); else inner.removeAttribute('aria-hidden');
  }
  function showResult(ok, title, text) {
    panel.classList.add('is-result');
    panel.classList.toggle('is-ok', ok);
    panel.classList.toggle('is-bad', !ok);
    result.path.setAttribute('d', ok ? CHECK : CROSS);
    result.title.textContent = title;
    result.text.textContent = text;
    setInert(true);
    sizeSquare(SQ2, reduced() ? '' : RESIZE);
    result.box.classList.remove('draw');
    void result.box.offsetWidth;
    result.box.classList.add('draw');
  }
  function backToLogin(transition) {
    panel.classList.remove('is-result', 'is-ok', 'is-bad');
    sizeSquare('', transition);
    setInert(false);
  }

  function intro() {
    if (!active() || !auth) return false;
    clearTimeout(introTimer);
    pending = null;
    backToLogin('');
    if (reduced()) {
      auth.classList.remove('launch-in');
      auth.classList.add('launch-final');
      return true;
    }
    auth.classList.remove('launch-final', 'launch-in');
    void auth.offsetWidth;
    auth.classList.add('launch-in');
    frame2(() => auth.classList.add('launch-final'));
    introTimer = setTimeout(() => auth.classList.remove('launch-in'), 3100);
    return true;
  }
  function success(name) {
    if (!active() || !panel) return Promise.resolve();
    clearError();
    const who = String(name || '').trim();
    pending = {title: '로그인했어요', text: who ? who + ' 학생, 배움터를 열고 있어요.' : '배움터를 열고 있어요.'};
    showResult(true, pending.title, pending.text);
    return wait(reduced() ? 0 : 1500);
  }
  async function fail(error) {
    if (!active() || !panel) return false;
    pending = null;
    const message = (error && error.message) || '로그인 ID나 접속 코드를 확인해 주세요.';
    showResult(false, '로그인하지 못했어요', message);
    await wait(reduced() ? 900 : 1700);
    backToLogin(reduced() ? '' : RESIZE);
    panel.classList.add('is-error');
    errorLine.textContent = message;
    const code = form.querySelector('input[name="password"]');
    form.querySelectorAll('input').forEach(input => input.setAttribute('aria-invalid', 'true'));
    if (code) code.value = '';
    setTimeout(() => { try { code && code.focus({preventScroll: true}); } catch (e) { /* 포커스 실패는 무시 */ } }, reduced() ? 0 : 650);
    return true;
  }
  function reset() {
    pending = null;
    if (panel) backToLogin('');
  }

  // ---------------------------------------------------------------- 시작 타일
  let board = null, entering = null;

  function decorate(el) {
    const center = el.querySelector('.launch-center');
    if (!center || center.dataset.ready) return;
    center.dataset.ready = 'true';
    center.append(svg('88 110 336 310', LOGO, 'launch-center-logo'));
    const face = makeResult();
    center.append(face.box);
    center._face = face;
    const menu = document.createElement('div');
    menu.className = 'launch-menu';
    menu.id = 'launch-menu';
    menu.hidden = true;
    menu.setAttribute('role', 'group');
    menu.setAttribute('aria-label', '내 메뉴');
    const name = document.createElement('p');
    name.className = 'launch-menu-name';
    const theme = document.createElement('button');
    theme.type = 'button';
    const logout = document.createElement('button');
    logout.type = 'button';
    logout.textContent = '로그아웃';
    const shut = document.createElement('button');
    shut.type = 'button';
    shut.className = 'launch-menu-close';
    shut.textContent = '닫기';
    menu.append(name, theme, logout, shut);
    el.append(menu);
    center.setAttribute('aria-controls', 'launch-menu');
    const close = () => { menu.hidden = true; center.setAttribute('aria-expanded', 'false'); };
    const open = () => {
      const identity = document.getElementById('identity');
      const toggle = document.getElementById('theme-toggle');
      name.textContent = (identity && identity.textContent) || '';
      theme.textContent = (toggle && toggle.textContent) || '어두운 화면';
      theme.hidden = !toggle;
      menu.hidden = false;
      center.setAttribute('aria-expanded', 'true');
      theme.focus();
    };
    center.addEventListener('click', () => {
      if (el.classList.contains('is-entering')) return;
      if (menu.hidden) open(); else close();
    });
    theme.addEventListener('click', () => {
      const toggle = document.getElementById('theme-toggle');
      if (toggle) toggle.click();
      theme.textContent = (toggle && toggle.textContent) || theme.textContent;
    });
    logout.addEventListener('click', () => { close(); const button = document.getElementById('logout'); if (button) button.click(); });
    shut.addEventListener('click', () => { close(); center.focus(); });
    el.addEventListener('keydown', event => { if (event.key === 'Escape' && !menu.hidden) { close(); center.focus(); } });
    el.addEventListener('click', event => {
      if (!menu.hidden && !menu.contains(event.target) && !center.contains(event.target)) close();
    });
    el._closeMenu = close;
  }

  function measure(el, tiles) {
    const W = window.innerWidth, H = window.innerHeight, base = Math.max(W, H);
    return {
      cx: W / 2,
      cy: H / 2,
      sb: 0.05 + base / 5000,
      yeet: (base - 90) / 2 / INITIAL_SCALE,
      rects: tiles.map(t => ({x: t.offsetLeft, y: t.offsetTop, w: t.offsetWidth, h: t.offsetHeight}))
    };
  }
  function apply(state, e) {
    const scale = INITIAL_SCALE - (INITIAL_SCALE - 1) * e, fwd = e - 1, bwd = 1 - e;
    const T = narrow() ? MOBILE : DESKTOP;
    state.tiles.forEach((tile, i) => {
      const [x, y] = T[Math.min(i, 7)];
      const tx = (x > 0 ? fwd : bwd) * Math.abs(x * state.geo.yeet);
      const ty = (y > 0 ? fwd : bwd) * Math.abs(y * state.geo.yeet);
      const transform = 'scale(' + scale + ') translate(' + tx + 'px, ' + ty + 'px)';
      tile.style.transform = transform;
      const ghost = state.ghosts[i];
      if (ghost) { ghost.style.transform = transform; ghost.style.setProperty('--sc', String(scale)); }
    });
    const p = Math.max(0, (e - state.geo.sb) / (1 - state.geo.sb));
    const size = 'calc(' + SQ2 + ' - ' + p + ' * (' + SQ2 + ' - var(--launch-b)))';
    state.center.style.width = state.center.style.height = size;
    state.frame.style.width = state.frame.style.height = size;
    if (state.face) {
      state.face.box.style.transform = 'scale(' + (1 - p * 0.9) + ')';
      state.face.box.style.opacity = String(Math.max(0, 1 - p * 4));
    }
    if (state.logo) state.logo.style.opacity = String(Math.max(0, (p - 0.85) / 0.15));
    const lines = e > 0.95 ? 0.4 - ((e - 0.95) / 0.05) * 0.4 : 0.4;
    state.ghostLayer.style.opacity = String(lines);
    state.frame.style.opacity = String(lines / 0.4);
  }
  function prepare(el) {
    const tiles = Array.from(el.querySelectorAll('.launch-tile'));
    const center = el.querySelector('.launch-center');
    if (!tiles.length || !center) return null;
    el.classList.add('is-entering');
    const geo = measure(el, tiles);
    const ghostLayer = document.createElement('div');
    ghostLayer.className = 'launch-ghosts';
    ghostLayer.setAttribute('aria-hidden', 'true');
    const ghosts = tiles.map((tile, i) => {
      const r = geo.rects[i];
      const origin = ((r.x + r.w / 2) < geo.cx ? r.w : 0) + 'px ' + ((r.y + r.h / 2) < geo.cy ? r.h : 0) + 'px';
      tile.style.transformOrigin = origin;
      const ghost = document.createElement('div');
      ghost.className = 'launch-ghost';
      ghost.style.left = r.x + 'px';
      ghost.style.top = r.y + 'px';
      ghost.style.width = r.w + 'px';
      ghost.style.height = r.h + 'px';
      ghost.style.transformOrigin = origin;
      ghostLayer.append(ghost);
      return ghost;
    });
    el.insertBefore(ghostLayer, el.firstChild);
    const lines = makeFrame();
    el.append(lines);
    const face = center._face;
    if (face && pending) {
      face.path.setAttribute('d', CHECK);
      face.title.textContent = pending.title;
      face.text.textContent = pending.text;
      face.box.classList.add('draw');
    }
    const state = {el, tiles, ghosts, ghostLayer, frame: lines, center, face, logo: center.querySelector('.launch-center-logo'), geo};
    apply(state, geo.sb);
    return state;
  }
  function settle(state, focus) {
    const el = state ? state.el : board;
    if (!el) return;
    el.classList.remove('is-entering');
    if (state) {
      state.tiles.forEach(tile => { tile.style.transform = ''; tile.style.transformOrigin = ''; });
      state.ghostLayer.remove();
      state.frame.remove();
      state.center.style.width = state.center.style.height = '';
      if (state.face) { state.face.box.style.transform = ''; state.face.box.style.opacity = ''; }
      if (state.logo) state.logo.style.opacity = '';
    }
    if (focus) {
      const first = el.querySelector('.launch-tile');
      try { first && first.focus({preventScroll: true}); } catch (e) { /* 포커스 실패는 무시 */ }
    }
  }
  function boardReady(el) {
    if (!el) return;
    board = el;
    decorate(el);
    entering = null;
    if (pending && active() && !reduced()) entering = prepare(el);
  }
  function playIn() {
    const state = entering;
    const came = !!pending;
    entering = null;
    pending = null;
    if (!state || !state.el.isConnected) { settle(null, came); return Promise.resolve(); }
    const D = 2200, t0 = performance.now(), sb = state.geo.sb;
    return new Promise(resolve => {
      const step = now => {
        const lin = Math.min(1, (now - t0) / D);
        apply(state, sb + (1 - sb) * ease(lin));
        if (lin < 1 && state.el.isConnected) requestAnimationFrame(step);
        else { settle(state, true); resolve(); }
      };
      requestAnimationFrame(step);
    });
  }
  function enlarge(tile) {
    const el = tile && tile.closest && tile.closest('.launch-board');
    // '더 많은 활동' 타일은 판 아래에 있어 화면 전체로 키우지 않는다(essay.js의 색 덮개 전환을 쓴다).
    if (!el || !tile.classList.contains('launch-tile')) return Promise.resolve(null);
    if (!active() || reduced() || el.classList.contains('is-entering')) return Promise.resolve(null);
    if (el._closeMenu) el._closeMenu();
    const color = getComputedStyle(tile).backgroundColor;
    el.style.setProperty('--launch-scroll', el.scrollTop + 'px');
    el.classList.add('is-closing');
    tile.classList.add('is-enlarged');
    return wait(600).then(() => color);
  }

  init();
  window.StudentLaunch = {
    active: () => active() && !!panel,
    intro,
    success,
    fail,
    reset,
    board: boardReady,
    playIn,
    enlarge
  };
})();
