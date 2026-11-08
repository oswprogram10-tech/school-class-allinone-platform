/* 로그인 창이 그 자리에서 "로그인 중" 화면으로 바뀐다 + 잎사귀 비행 (교사 로그인 전환 2단계)
 * 계획: docs/design/login-leaf-transition-plan.md 2-1 ~ 2-4, 5-2
 *
 * 별도 창을 띄우지 않는다. 로그인 카드(host) 안의 내용을 잠시 감추고 같은 카드 안에 대기 화면을 그린다.
 *
 * 쓰는 법
 *   const run = LoginLeaf.start({ host: 로그인카드, onRetry, onForgot, onResubmit });
 *   await run.success();   // 잎이 빠져나가고 로그인 카드가 화면 가득 커진다 → 다음 장면을 깔고
 *   run.close();           // 카드를 원래대로 되돌린다
 *   또는 await run.fail(error);  // 카드 안에서 잎이 시들어 떨어지고 안내 + 버튼 두 개.
 *                                // "다시 입력하기"를 누르면 카드가 로그인 입력 화면으로 돌아온다.
 *
 * 응답이 아무리 빨라도 대기 화면은 MIN_WAIT_MS 동안 보여 준다.
 */
(function () {
  'use strict';

  const MIN_WAIT_MS = 900;
  const SLOW_MS = 8000;
  const SWAP_MS = 170;
  const ENTER_MS = 700;
  const EXIT_MS = 520;
  const FALL_MS = 1100;
  const EXPAND_MS = 520;

  const LEAF_SVG = '<svg viewBox="0 0 40 64" aria-hidden="true" focusable="false">'
    + '<defs><linearGradient x1="0" y1="0" x2="1" y2="1">'
    + '<stop offset="0" class="leaf-login-stop-a"/><stop offset="1" class="leaf-login-stop-b"/></linearGradient></defs>'
    + '<path d="M20 62 L20 56" class="leaf-login-stem"/>'
    + '<path d="M20 57 C30 50 33 24 20 2 C7 24 10 50 20 57 Z" class="leaf-login-blade"/>'
    + '<path d="M20 55 L20 9 M20 40 L27 31 M20 40 L13 31 M20 28 L26 20 M20 28 L14 20" class="leaf-login-vein"/>'
    + '</svg>';

  // 초록 → 노랑 → 갈색
  const COLORS = [
    [[94, 214, 140], [38, 150, 88]],
    [[234, 200, 78], [196, 152, 44]],
    [[160, 108, 60], [104, 70, 38]],
  ];

  const lerp = (a, b, t) => a + (b - a) * t;
  const clamp01 = (t) => Math.max(0, Math.min(1, t));
  const easeInOut = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
  const easeIn = (t) => t * t * t;
  const rgb = (c) => `rgb(${c.map(Math.round).join(',')})`;
  const mix = (a, b, t) => a.map((v, i) => lerp(v, b[i], t));
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));

  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }

  function bezier(p0, p1, p2, p3, t) {
    const u = 1 - t;
    return u * u * u * p0 + 3 * u * u * t * p1 + 3 * u * t * t * p2 + t * t * t * p3;
  }

  function isNetworkError(error) {
    if (!error) return false;
    if (error.network) return true;
    return error.status == null && (error.name === 'TypeError' || /fetch|network|Failed to/i.test(String(error.message || '')));
  }

  const HOST_STYLE_KEYS = ['position', 'top', 'left', 'width', 'height', 'minHeight', 'margin', 'zIndex', 'transition', 'borderRadius', 'maxWidth'];

  function start(opts = {}) {
    const host = opts.host;
    if (!host) throw new Error('LoginLeaf.start: host(로그인 카드)가 필요합니다.');
    const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
    const plain = document.body.classList.contains('theme-high-contrast');
    const still = reduce || plain;
    const startedAt = performance.now();
    const savedStyle = {};
    for (const k of HOST_STYLE_KEYS) savedStyle[k] = host.style[k];

    // ---- 카드 안에 넣을 대기 화면 ----
    const view = el('div', 'leaf-login-view');
    view.tabIndex = -1;
    const stage = el('div', 'leaf-login-stage');
    stage.setAttribute('aria-hidden', 'true');
    const status = el('p', 'leaf-login-label');
    status.setAttribute('role', 'status');
    status.append('로그인 중');
    const dots = el('span', 'leaf-login-dots');
    dots.setAttribute('aria-hidden', 'true');
    dots.append(el('i', null, '.'), el('i', null, '.'), el('i', null, '.'));
    status.append(dots, el('span', 'leaf-login-sr', '...'));
    const slow = el('p', 'leaf-login-slow', '연결이 느려요. 조금만 기다려 주세요.');
    slow.hidden = true;
    const result = el('div', 'leaf-login-result');
    result.hidden = true;
    const title = el('p', 'leaf-login-title');
    title.setAttribute('role', 'alert');
    const reason = el('p', 'leaf-login-reason');
    const actions = el('div', 'leaf-login-actions');
    result.append(title, reason, actions);
    view.append(stage, status, slow, result);

    const leaf = el('div', 'leaf-login-leaf');
    leaf.innerHTML = LEAF_SVG;
    const gid = 'leaf-login-grad-' + Math.random().toString(36).slice(2, 8);
    leaf.querySelector('linearGradient').id = gid;
    leaf.querySelector('.leaf-login-blade').setAttribute('fill', `url(#${gid})`);
    const stopA = leaf.querySelector('.leaf-login-stop-a');
    const stopB = leaf.querySelector('.leaf-login-stop-b');

    // ---- 상태 ----
    let phase = 'swap'; // swap → enter → hover → exit | fall → done
    let phaseAt = startedAt;
    let raf = 0;
    let pos = { x: -60, y: 0, r: 0 };
    let from = null;
    let wither = 0;
    let finishPhase = null;
    let closed = false;
    let failed = false;
    const slowTimer = setTimeout(() => { if (phase === 'enter' || phase === 'hover') slow.hidden = false; }, SLOW_MS);

    function setColor(t) {
      const c = t < 0.5 ? [mix(COLORS[0][0], COLORS[1][0], t * 2), mix(COLORS[0][1], COLORS[1][1], t * 2)]
        : [mix(COLORS[1][0], COLORS[2][0], (t - 0.5) * 2), mix(COLORS[1][1], COLORS[2][1], (t - 0.5) * 2)];
      stopA.setAttribute('stop-color', rgb(c[0]));
      stopB.setAttribute('stop-color', rgb(c[1]));
    }
    setColor(0);

    function stageBox() {
      const r = stage.getBoundingClientRect();
      return { cx: r.left + r.width / 2, cy: r.top + r.height / 2, w: r.width, h: r.height, bottom: r.bottom, left: r.left };
    }

    // 카드 안 8자 비행. t는 초.
    function hoverAt(t) {
      const s = stageBox();
      const a = t * 1.9;
      const ax = Math.min(s.w * 0.3, 110), ay = Math.min(s.h * 0.26, 34);
      const x = s.cx + Math.sin(a) * ax;
      const y = s.cy + Math.sin(a * 2) * ay * 0.6 + Math.sin(t * 5.3) * 3;
      const heading = Math.atan2(Math.cos(a * 2) * ay * 1.2, Math.cos(a) * ax) * 180 / Math.PI;
      return { x, y, r: heading * 0.35 + 90 + Math.sin(t * 7) * 12 };
    }

    function place(p) {
      pos = p;
      leaf.style.transform = `translate3d(${p.x}px, ${p.y}px, 0) translate(-50%, -50%) rotate(${p.r}deg) scale(${1 - wither * 0.22}, 1)`;
    }

    function tick(now) {
      raf = 0;
      if (closed) return;
      if (phase === 'enter') {
        const k = clamp01((now - phaseAt) / ENTER_MS);
        const s = stageBox();
        const target = hoverAt(0);
        const startY = Math.min(innerHeight - 40, s.cy + 120);
        const e = easeInOut(k);
        const x = bezier(-50, s.left * 0.4, s.left + s.w * 0.1, target.x, e);
        const y = bezier(startY, startY - 140, s.cy - 70, target.y, e) + Math.sin(k * Math.PI * 3) * 14 * (1 - k);
        place({ x, y, r: lerp(-40, target.r, e) + Math.sin(k * 9) * 25 * (1 - k) });
        if (k >= 1) { phase = 'hover'; phaseAt = now; }
      } else if (phase === 'hover') {
        place(hoverAt((now - phaseAt) / 1000));
      } else if (phase === 'exit') {
        const e = easeIn(clamp01((now - phaseAt) / EXIT_MS));
        const x = bezier(from.x, from.x + 60, innerWidth * 0.85, innerWidth + 80, e);
        const y = bezier(from.y, from.y - 40, innerHeight * 0.1, -90, e);
        place({ x, y, r: from.r + e * 220 });
        if (e >= 1) { phase = 'done'; finishPhase?.(); }
      } else if (phase === 'fall') {
        const ms = now - phaseAt;
        // 0~150ms 멈칫, 150~600ms 시듦, 300~1100ms 빙글 돌며 떨어짐
        const shake = ms < 150 ? Math.sin(ms / 150 * Math.PI * 4) * 4 : 0;
        wither = clamp01((ms - 150) / 450);
        setColor(wither);
        const k = clamp01((ms - 300) / (FALL_MS - 300));
        const s = stageBox();
        const floorY = s.bottom - 14;
        const x = from.x + Math.sin(k * Math.PI * 2.5) * 34 * (1 - k) + (s.cx + 18 - from.x) * k + shake;
        const y = lerp(from.y, floorY, k * k);
        place({ x, y, r: k >= 1 ? 74 : from.r + k * 520 * (1 - k * 0.25) });
        if (k >= 1) { phase = 'done'; dust(x, floorY); finishPhase?.(); }
      }
      if (phase !== 'done') raf = requestAnimationFrame(tick);
    }

    function dust(x, y) {
      if (still) return;
      for (let i = 0; i < 7; i++) {
        const d = el('span', 'leaf-login-dust');
        const a = Math.PI + (i / 6) * Math.PI;
        d.style.left = x + 'px';
        d.style.top = y + 'px';
        d.style.setProperty('--dx', Math.cos(a) * (14 + Math.random() * 16) + 'px');
        d.style.setProperty('--dy', Math.sin(a) * (6 + Math.random() * 8) + 'px');
        document.body.append(d);
        setTimeout(() => d.remove(), 700);
      }
    }

    // ---- 로그인 입력 → 대기 화면으로 바꾸기 ----
    // 카드 높이를 고정해 내용이 바뀌어도 카드 크기가 튀지 않게 한다.
    // 로그인 카드가 화면보다 길면(설명 문단 등) 대기 화면은 적당한 높이로 줄인다.
    host.style.minHeight = Math.min(host.getBoundingClientRect().height, 460) + 'px';
    host.classList.add('leaf-login-host', 'is-leaving-form');
    if (plain) host.classList.add('is-plain');
    const ready = (async () => {
      if (!still) await wait(SWAP_MS);
      if (closed) return;
      host.classList.remove('is-leaving-form');
      host.classList.add('is-busy');
      host.append(view);
      view.focus({ preventScroll: true });
      document.body.append(leaf);
      if (still) {
        phase = 'hover';
        const p = hoverAt(0);
        place({ x: p.x, y: p.y, r: 90 });
        leaf.classList.add('is-still');
      } else {
        phase = 'enter';
        phaseAt = performance.now();
        raf = requestAnimationFrame(tick);
      }
    })();
    const onResize = () => { if (still && phase === 'hover') { const p = hoverAt(0); place({ x: p.x, y: p.y, r: 90 }); } };
    addEventListener('resize', onResize);

    async function waitMin() {
      await ready;
      const left = MIN_WAIT_MS - (performance.now() - startedAt);
      if (left > 0) await wait(left);
      while (phase === 'enter' && !closed) await wait(40);
    }

    function runPhase(name) {
      return new Promise((resolve) => {
        from = { ...pos };
        phase = name;
        phaseAt = performance.now();
        finishPhase = resolve;
        if (!raf) raf = requestAnimationFrame(tick);
      });
    }

    function onKey(e) {
      if (e.key === 'Escape' && failed) { e.preventDefault(); retry(); }
    }

    function retry() {
      close();
      opts.onRetry?.();
    }

    // 카드를 로그인 입력 화면으로 되돌린다
    function close() {
      if (closed) return;
      closed = true;
      clearTimeout(slowTimer);
      cancelAnimationFrame(raf);
      removeEventListener('resize', onResize);
      document.removeEventListener('keydown', onKey, true);
      view.remove();
      leaf.remove();
      host.classList.remove('leaf-login-host', 'is-leaving-form', 'is-busy', 'is-expanding', 'is-plain');
      for (const k of HOST_STYLE_KEYS) host.style[k] = savedStyle[k];
    }

    return {
      host,
      /** 성공: 잎이 오른쪽 위로 빠져나가고 로그인 카드가 화면 가득 커지며 빛이 번진다. 끝나면 resolve. */
      async success() {
        await waitMin();
        if (closed) return;
        clearTimeout(slowTimer);
        slow.hidden = true;
        status.textContent = '로그인했어요';
        if (still) { leaf.remove(); return; }
        const exit = runPhase('exit');
        await wait(120);
        if (closed) return;
        // 카드를 지금 자리에 띄운 뒤 화면 전체로 키운다
        const r = host.getBoundingClientRect();
        Object.assign(host.style, {
          position: 'fixed', top: r.top + 'px', left: r.left + 'px', width: r.width + 'px', height: r.height + 'px',
          minHeight: '0', maxWidth: 'none', margin: '0', zIndex: '1100', transition: 'none',
        });
        void host.offsetWidth;
        const ease = 'cubic-bezier(.7, 0, .3, 1)';
        host.style.transition = ['top', 'left', 'width', 'height'].map((p) => `${p} ${EXPAND_MS}ms ${ease}`).join(', ') + `, border-radius ${EXPAND_MS}ms ease`;
        Object.assign(host.style, { top: '0px', left: '0px', width: '100vw', height: '100vh', borderRadius: '0' });
        host.classList.add('is-expanding');
        await Promise.all([exit, wait(EXPAND_MS)]);
        leaf.remove();
      },
      /** 실패: 카드 안에서 시들어 떨어진 뒤 안내와 버튼 두 개를 보여 준다. */
      async fail(error) {
        await waitMin();
        if (closed) return;
        clearTimeout(slowTimer);
        slow.hidden = true;
        const network = isNetworkError(error);
        if (still) { wither = 1; setColor(1); }
        else await runPhase('fall');
        if (closed) return;
        // 떨어진 잎을 카드 안으로 옮겨, 내용이 바뀌어도 바닥에 붙어 있게 한다
        cancelAnimationFrame(raf); raf = 0;
        leaf.classList.add('is-landed');
        leaf.style.transform = 'translate(-50%, -50%) rotate(74deg) scale(0.78, 1)';
        stage.append(leaf);
        status.hidden = true;
        stage.classList.add('is-fallen');
        title.textContent = network ? '서버에 연결하지 못했어요' : '로그인하지 못했어요';
        reason.textContent = network ? '인터넷 연결을 확인해 주세요.' : String(error?.message || '로그인 ID와 비밀번호를 다시 확인해 주세요.');
        actions.replaceChildren();
        const again = el('button', null, '다시 입력하기');
        again.type = 'button';
        again.onclick = retry;
        let second;
        if (network && opts.onResubmit) {
          second = el('button', 'secondary', '다시 시도하기');
          second.onclick = () => { close(); opts.onResubmit(); };
        } else {
          second = el('button', 'secondary', '비밀번호를 잊었어요');
          second.onclick = () => { close(); opts.onForgot?.(); };
        }
        second.type = 'button';
        actions.append(again, second);
        result.hidden = false;
        failed = true;
        document.addEventListener('keydown', onKey, true);
        again.focus();
      },
      close,
    };
  }

  window.LoginLeaf = { start, MIN_WAIT_MS };
})();
