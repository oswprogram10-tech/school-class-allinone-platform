'use strict';
/* 게임 관제실 첫 화면 '복도' — 장면 바깥의 HTML 층 (GMHALL).
   레퍼런스: Oversight Supply 'Corridor'(유료)의 느낌만 참고했다. 코드·그림·글을 가져오지 않았다.
   three.js r170 (MIT, 학생용_프로그램/vendor/three/LICENSE)는 games-corridor.js 가 불러온다. 이 파일은 three 를 모른다.

   맡은 일: 03 / 08·큰 이름·정보 한 줄, 오른쪽 목차 줄(<ol>), 설명 판, 빈 복도 안내, 대체 목록(3D 끔·움직임 줄이기·고대비) 전환,
   스크롤 진행값 p 읽기, 키보드(위·아래 화살표, Enter, Esc)와 aria-live 읽기, 게임 그림 고르기(기본 제공 그림·공유 표지·자동 포스터).
   방 열기·닫기·QR·참여 코드·상태 새로고침·리포트는 새로 만들지 않고 cloud-games.js 가 내보낸 window.CloudGamesOps 를 그대로 부른다.
   복도는 늘 어둡고 테마 스위치가 없으며 테마 저장 값은 읽지도 쓰지도 않는다. 캔버스는 aria-hidden 이다. */
(function (root) {
  const STEP_VH = 0.7;                 // 게임 사이 스크롤 길이(화면 높이의 70%)
  const LEAVE_MS = 20000;              // 복도를 떠난 뒤 이 시간이 지나면 장면을 정리한다
  const FADE_MS = 200;                 // '전체 게임'으로 서서히
  const MODE_LABEL = { together: '함께 하는 게임', browser: '브라우저 게임', content: '문항 활동' };
  /* 기본 제공 게임 대표 그림이 있는 게임(cloud/site/game-art/<game_id>.webp). 없는 게임은 자동 포스터라서 요청 자체를 하지 않는다. */
  const ART_IDS = ['alley8', 'colorful-lab', 'donut', 'drawer-sort', 'edu-road', 'eduworld-3d', 'fraction_blitz', 'pico', 'shape-clippers', 'word_match'];

  /* ------------------------------------------------------------------ 순수 계산 (Node 에서도 시험) */
  const pad2 = n => String(n).padStart(2, '0');
  const modeLabel = mode => MODE_LABEL[mode] || MODE_LABEL.browser;
  const kindOf = game => (MODE_LABEL[game && game.mode] ? game.mode : 'browser');
  /* 어느 화면으로 열지: 복도는 '수업 운영' 탭(주소 없음·#operation)에서만. 나머지 탭은 지금 그대로. */
  function viewFor(tabName) { return tabName === 'operation' ? 'hall' : 'tab'; }
  /* 놓는 차례: 열린 방 게임이 앞, 그 안에서·나머지는 지금 목록 순서. games-corridor.js 의 placeOrder 와 같은 규칙이다. */
  function orderGames(games) {
    const list = Array.isArray(games) ? games : [];
    const open = [], rest = [];
    list.forEach(game => { (game && game.running ? open : rest).push(game); });
    return open.concat(rest);
  }
  const counterText = (index, count) => pad2(index + 1) + ' / ' + pad2(count);
  /* '함께 하는 게임 · 수학 · 4학년' */
  function infoLine(game) { return [modeLabel(game && game.mode), game && game.subject, game && game.grade].filter(Boolean).join(' · '); }
  /* 열린 방이면 '열린 방 · 참여 18명'(참여 수를 모르면 '열린 방') */
  function roomLine(game) {
    if (!game || !game.running) return '';
    return Number.isFinite(game.participants) ? '열린 방 · 참여 ' + game.participants + '명' : '열린 방';
  }
  /* 지금 게임이 바뀌면 읽어 주는 문장: '3번째, 이름, 열린 방' */
  function liveText(index, game) { return (index + 1) + '번째, ' + ((game && game.title) || '(제목 없음)') + (game && game.running ? ', 열린 방' : ''); }
  function moveIndex(index, delta, count) { return Math.min(Math.max(index + delta, 0), Math.max(count - 1, 0)); }
  const doorLabel = total => '전체 게임 ' + (Number.isFinite(total) ? Math.max(Math.floor(total), 0) : 0);
  function runLabel(game) {
    if (!game) return '';
    if (game.contentMode) return '서버 채점 문항';
    if (game.runtimeType === 'bundled-engine') return '교사 화면 + 학생 기기';
    if (game.runtimeType === 'server') return '서버형(격리 실행)';
    if (game.runtimeType === 'static') return '학생 기기 브라우저';
    return '';
  }
  function fmtDay(value) {
    if (!value) return '';
    const d = new Date(value);
    return Number.isNaN(d.getTime()) ? '' : d.getFullYear() + '. ' + (d.getMonth() + 1) + '. ' + d.getDate() + '.';
  }
  /* 설명 판 사양 표: 값이 없는 줄은 뺀다. */
  function specRows(game) {
    if (!game) return [];
    const rows = [
      ['플레이 방식', modeLabel(game.mode)], ['교과', game.subject], ['학년', game.grade],
      ['인원', game.running && Number.isFinite(game.participants) ? '참여 ' + game.participants + '명' : ''],
      ['걸리는 시간', game.duration], ['실행 방식', runLabel(game)], ['마지막으로 연 날', fmtDay(game.lastOpenedAt)],
    ];
    return rows.filter(row => row[1]).map(row => [row[0], String(row[1])]);
  }
  const DEFAULT_DESC = {
    together: '교사가 방을 열면 학생들이 QR·참여 코드로 들어와 함께 하는 게임이에요.',
    browser: '학생 기기의 브라우저에서 바로 실행하는 게임이에요.',
    content: '문항 세트를 서버에서 채점하는 문항 활동이에요.',
  };
  const descText = game => (game && game.description) || DEFAULT_DESC[kindOf(game)];
  /* 설명 판 큰 버튼 구성(순서대로). kind: 'start' | 'qr' | 'stop' | 'launch' | 'content' | 'recheck' | 'note' */
  function actionsFor(game, hasClass) {
    if (!game) return [];
    const out = [];
    if (game.contentMode) { out.push({ kind: 'content', label: '문항 세트 만들기 / 모드 시작' }); return out; }
    if (!hasClass) { out.push({ kind: 'note', label: '게임 방을 만들려면 학급을 선택해 주세요.' }); return out; }
    if (game.issue) {
      out.push({ kind: 'note', label: '실행할 수 없습니다: ' + game.issue });
      out.push({ kind: 'recheck', label: '실행 환경 다시 확인' });
      return out;
    }
    if (game.running) {
      if (game.retired) out.push({ kind: 'note', label: '이 게임은 마켓에서 수업에 추가해 쓰도록 바뀌었습니다. 방을 닫은 뒤 마켓에서 수업에 추가해 주세요.' });
      if (game.roomCode) out.push({ kind: 'qr', label: '참여 QR·코드 보기' });
      if (game.canTeacherLaunch) out.push({ kind: 'launch', label: '교사용 게임 화면 열기' });
      out.push({ kind: 'stop', label: '방 닫기' });
    } else out.push({ kind: 'start', label: '게임 방 열기' });
    return out;
  }
  /* 들판·마켓과 같은 기준: 기기 메모리 ≤2GB 또는 코어 ≤2. */
  function isLowEnd(env) {
    const mem = Number.isFinite(env && env.memory) ? env.memory : 8;
    const cores = Number.isFinite(env && env.cores) ? env.cores : 8;
    return mem <= 2 || cores <= 2;
  }
  /* 복도를 쓰지 않고 대체 목록으로 보일 이유(없으면 null). env: {off, highContrast, reduced, memory, cores, failed, force} */
  function fallbackReason(env) {
    env = env || {};
    if (env.off) return 'off';
    if (env.highContrast) return 'contrast';
    if (env.reduced) return 'reduced';
    if (env.failed) return 'failed';
    if (!env.force && isLowEnd({ memory: env.memory, cores: env.cores })) return 'low-end';
    return null;
  }
  /* 선택지가 바뀌었는지(순서 말고 구성): 같으면 다시 놓지 않고 열린 방만 반영한다. */
  function sameGames(a, b) {
    if (!a || !b || a.length !== b.length) return false;
    const key = list => list.map(game => game.id).sort().join('\u0001');
    return key(a) === key(b);
  }

  const exported = { viewFor, orderGames, counterText, infoLine, roomLine, liveText, moveIndex, doorLabel, specRows, actionsFor, descText,
    modeLabel, kindOf, runLabel, isLowEnd, fallbackReason, sameGames, ART_IDS, MODE_LABEL, STEP_VH };
  if (typeof module !== 'undefined' && module.exports) module.exports = exported;
  if (typeof document === 'undefined') return;

  /* ------------------------------------------------------------------ 브라우저 쪽 */
  const $ = id => document.getElementById(id);
  const el = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  };
  const body = document.body;
  const mq = query => (root.matchMedia ? root.matchMedia(query) : { matches: false, addEventListener() {} });
  const reducedNow = () => mq('(prefers-reduced-motion: reduce)').matches;
  const phoneNow = () => mq('(max-width: 700px)').matches;
  const contrastNow = () => body.classList.contains('theme-high-contrast') || mq('(forced-colors: active)').matches;

  function create(env) {
    const ops = env.ops;
    const bar = $('hall-bar'), section = $('hall'), stage = $('hall-stage'), host = $('hall-host');
    const indexList = $('hall-index'), info = $('hall-info'), live = $('hall-live'), hint = $('hall-hint');
    const panel = $('hall-panel'), doorBtn = $('hall-door'), emptyBox = $('hall-empty'), stageLoading = $('hall-loading');
    let snapshot = null, games = [], total = 0;
    let current = 0, progress = 0, atDoor = false;
    let active = false, view = 'none';          // view: 'corridor' | 'fallback' | 'none'
    let scene = null, mounting = null, mountToken = 0, sceneFailed = false;
    let panelIndex = -1, lastFocus = null, panelOpening = false;
    let pendingIndex = null, pendingTimer = 0, liveTimer = 0, scrollRaf = 0, leaveTimer = 0;
    let moduleCache = null, reason = null, sceneKey = '';
    let focusWanted = null;                       // GMCOLLAGE: '복도에서 보기' — 다음에 복도에 들어오면 이 게임 앞에 선다
    let tailOn = false;                           // GMDOOR: 문 앞 뒤 스크롤 칸
    let returnP = 0, placeFn = null;              // GMDOOR: 거꾸로 돌아올 때 서는 자리, 장면 모듈의 놓는 차례 함수

    /* LOADFEEL: 복도 메뉴는 떴는데 3D 복도 캔버스가 아직일 때만 무대에 '복도를 준비하는 중' 표시 */
    const setStageLoading = on => { if (stageLoading) stageLoading.hidden = !on; };
    const selectNode = () => $('game-class-select');
    const hasClass = () => Boolean(snapshot && snapshot.classId);
    const colors = () => {
      const cs = getComputedStyle(body), read = name => cs.getPropertyValue(name).trim();
      return { black: read('--hall-black'), door: read('--hall-door'), together: read('--hall-kind-together'), browser: read('--hall-kind-browser'), content: read('--hall-kind-content') };
    };

    /* ---- 막대 안 학급 고르기: 지금 select 를 알약 안으로 옮겼다가 돌려놓는다 */
    function seatSelect(into) {
      const select = selectNode();
      if (!select) return;
      const slot = into ? $('hall-class-slot') : $('controls');
      if (slot && select.parentNode !== slot) slot.append(select);
    }

    /* ---- 글자 층 */
    function buildIndex() {
      indexList.replaceChildren();
      games.forEach((game, i) => {
        const li = el('li');
        const button = el('button'); button.type = 'button'; button.dataset.i = String(i);
        button.setAttribute('aria-label', (i + 1) + '번째 ' + game.title + (game.running ? ', 열린 방' : ''));
        const line = el('span', 'hall-index-line'); line.setAttribute('aria-hidden', 'true');
        const text = el('span', 'hall-index-text', game.title);
        button.append(line, text);
        if (game.running) { const dot = el('span', 'hall-index-dot'); dot.dataset.kind = kindOf(game); dot.setAttribute('aria-hidden', 'true'); button.append(dot); }
        button.addEventListener('click', () => { if (i === current && !atDoor) openPanel(i); else walkTo(i); });
        li.append(button);
        indexList.append(li);
      });
      const li = el('li', 'hall-index-door');
      const button = el('button', 'hall-index-door-btn'); button.type = 'button'; button.dataset.i = String(games.length);
      button.setAttribute('aria-label', doorLabel(total) + ' 문 앞으로');
      const line = el('span', 'hall-index-line'); line.setAttribute('aria-hidden', 'true');
      button.append(line, el('span', 'hall-index-text', doorLabel(total)));
      button.addEventListener('click', () => walkTo(games.length));
      li.append(button);
      indexList.append(li);
      section.style.setProperty('--hall-steps', String(games.length));
      buildSnaps();
    }
    function buildSnaps() {
      syncTail();
      for (const old of section.querySelectorAll('.hall-snap')) old.remove();
      for (let i = 0; i <= games.length; i += 1) {
        const snap = el('span', 'hall-snap'); snap.setAttribute('aria-hidden', 'true');
        snap.style.top = 'calc(' + i + ' * ' + (STEP_VH * 100) + 'svh)';
        section.append(snap);
      }
      if (tailOn && games.length) {      // GMDOOR: 스크롤 칸 끝에도 멈춤 자리(휴대폰에서 끝까지 넘기거나 되돌아가거나)
        const end = el('span', 'hall-snap'); end.setAttribute('aria-hidden', 'true');
        end.style.top = 'calc(' + games.length + ' * ' + (STEP_VH * 100) + 'svh + ' + (root.GamesDoor.TAIL_VH * 100) + 'svh)';
        section.append(end);
      }
    }
    /* GMDOOR: 장면이 문 연출을 할 수 있고 게임이 있을 때만 문 앞 뒤에 스크롤 칸을 둔다. */
    function syncTail() {
      const want = Boolean(scene && typeof scene.beginDoor === 'function' && root.GamesDoor && games.length);
      if (want === tailOn) return;
      tailOn = want;
      if (want) section.style.setProperty('--hall-tail', (root.GamesDoor.TAIL_VH * 100) + 'svh'); else section.style.removeProperty('--hall-tail');
    }
    function renderInfo(animate) {
      const empty = !games.length;
      emptyBox.hidden = !empty;
      info.hidden = empty; indexList.hidden = empty; hint.hidden = empty;
      doorBtn.hidden = empty || !atDoor;
      doorBtn.textContent = doorLabel(total) + ' 열기';
      if (empty) return;
      const door = atDoor;
      const game = games[current];
      $('hall-counter').textContent = door ? 'END' : counterText(current, games.length);
      $('hall-name').textContent = door ? doorLabel(total) : game.title;
      $('hall-swatch').dataset.kind = door ? 'door' : kindOf(game);
      $('hall-swatch').hidden = door;
      $('hall-meta-text').textContent = door ? '게임 탐색으로 이어지는 문' : infoLine(game);
      const room = $('hall-room');
      const line = door ? '' : roomLine(game);
      room.textContent = line; room.hidden = !line;
      if (animate && !reducedNow()) { info.classList.remove('is-swap'); void info.offsetWidth; info.classList.add('is-swap'); }
      for (const button of indexList.querySelectorAll('button')) {
        const on = Number(button.dataset.i) === (door ? games.length : current);
        if (on) button.setAttribute('aria-current', 'true'); else button.removeAttribute('aria-current');
      }
    }
    function setCurrent(i, { announce = true } = {}) {
      const door = i >= games.length;
      const next = door ? games.length - 1 : moveIndex(i, 0, games.length);
      const changed = next !== current || door !== atDoor;
      current = Math.max(next, 0); atDoor = door && games.length > 0;
      if (!changed) return;
      renderInfo(true);
      if (announce) {
        clearTimeout(liveTimer);
        liveTimer = setTimeout(() => { live.textContent = atDoor ? doorLabel(total) : liveText(current, games[current]); }, 120);
      }
    }

    /* ---- 스크롤 진행값 p */
    const stepPx = () => Math.max(stage.clientHeight || root.innerHeight, 1) * STEP_VH;
    const sectionTop = () => section.getBoundingClientRect().top + root.scrollY;
    function readProgress() {
      scrollRaf = 0;
      if (!active || view !== 'corridor' || panelIndex >= 0) return;
      const G = root.GamesDoor;
      if (G && G.busyAuto) return;                  // GMDOOR: 연출이 스스로 돌아가는 동안은 스크롤을 읽지 않는다
      const top = section.getBoundingClientRect().top;
      progress = Math.min(Math.max(-top / stepPx(), 0), games.length);
      if (scene) scene.setProgress(progress);
      if (tailOn && G) G.scrub(-top - games.length * stepPx(), G.TAIL_VH * Math.max(stage.clientHeight || root.innerHeight, 1));   // GMDOOR: 문 앞을 지난 스크롤 양이 t
      if (pendingIndex !== null) {
        if (Math.abs(progress - pendingIndex) < 0.02) { pendingIndex = null; clearTimeout(pendingTimer); }
        else return void hint.classList.toggle('is-gone', -top > 24);
      }
      setCurrent(Math.round(progress));
      hint.classList.toggle('is-gone', -top > 24);
    }
    const onScroll = () => { if (!scrollRaf) scrollRaf = root.requestAnimationFrame(readProgress); };
    function walkTo(i) {
      const at = moveIndex(i, 0, games.length + 1);
      setCurrent(at);
      pendingIndex = at;
      clearTimeout(pendingTimer);
      pendingTimer = setTimeout(() => { pendingIndex = null; }, 1600);
      root.scrollTo({ top: sectionTop() + at * stepPx(), behavior: reducedNow() ? 'auto' : 'smooth' });
    }

    /* ---- 설명 판 */
    function swatch(game) { const s = el('span', 'hall-swatch'); s.dataset.kind = kindOf(game); s.setAttribute('aria-hidden', 'true'); return s; }
    function fillPanel(i) {
      const game = games[i];
      if (!game) return;
      const kicker = $('hall-panel-kicker');
      kicker.replaceChildren(swatch(game), document.createTextNode(infoLine(game)));
      $('hall-panel-title').textContent = game.title;
      $('hall-panel-desc').textContent = descText(game);
      const spec = $('hall-spec'); spec.replaceChildren();
      for (const [key, value] of specRows(game)) spec.append(el('dt', '', key), el('dd', '', value));
      const box = $('hall-panel-actions'); box.replaceChildren();
      const run = fn => async event => {
        const button = event.currentTarget;
        if (button.disabled) return;
        button.disabled = true;
        try { await ops.guard(fn); } finally { button.disabled = false; }
      };
      for (const item of actionsFor(game, hasClass())) {
        if (item.kind === 'note') { box.append(el('p', '', item.label)); continue; }
        if (item.kind === 'content') {
          const link = el('a', 'button hall-big', item.label);
          link.href = '/game-content-teacher.html' + (snapshot.classId ? '?class_id=' + encodeURIComponent(snapshot.classId) : '');
          box.append(link); continue;
        }
        const button = el('button', item.kind === 'start' || item.kind === 'qr' ? 'hall-big' : '', item.label);
        button.type = 'button';
        if (item.kind === 'start') button.addEventListener('click', run(() => ops.start(game.id)));
        else if (item.kind === 'qr') button.addEventListener('click', run(async () => ops.showRoom(game.id)));
        else if (item.kind === 'stop') button.addEventListener('click', run(() => ops.stop(game.id)));
        else if (item.kind === 'launch') button.addEventListener('click', run(() => ops.launch(game.id)));
        else if (item.kind === 'recheck') button.addEventListener('click', run(() => ops.refresh()));
        box.append(button);
      }
      if (i + 1 < games.length) {
        const next = el('button', '', '다음 게임'); next.type = 'button'; next.id = 'hall-next';
        next.addEventListener('click', () => nextGame());
        box.append(next);
      }
    }
    async function openPanel(i) {
      if (panelOpening || panelIndex === i || !games[i]) return;
      panelOpening = true;
      try {
        lastFocus = document.activeElement;
        panelIndex = i;
        fillPanel(i);
        panel.hidden = false;
        stage.classList.add('is-panel');
        if (scene) scene.detach(i);
        $('hall-panel-close').focus();
      } finally { panelOpening = false; }
    }
    function closePanel({ restore = true } = {}) {
      if (panelIndex < 0) return Promise.resolve();
      panelIndex = -1;
      panel.hidden = true;
      stage.classList.remove('is-panel');
      const done = scene ? scene.reattach() : Promise.resolve();
      if (restore) {
        const target = lastFocus && lastFocus.isConnected && lastFocus !== document.body ? lastFocus : indexList.querySelector('button[aria-current="true"]');
        if (target) target.focus({ preventScroll: true });
      }
      onScroll();
      return done;
    }
    async function nextGame() {
      const j = panelIndex + 1;
      if (!games[j]) return;
      await closePanel({ restore: false });
      walkTo(j);
      const t0 = Date.now();
      await new Promise(resolve => {
        const check = () => { if (!active || Math.abs(progress - j) < 0.06 || Date.now() - t0 > 1400) resolve(); else setTimeout(check, 60); };
        setTimeout(check, 120);
      });
      if (active && view === 'corridor') openPanel(j);
    }
    $('hall-panel-close').addEventListener('click', () => closePanel());

    /* ---- 게임 그림: 기본 제공 그림 → 공유 표지 → 자동 포스터 */
    async function loadImage(url) {
      const img = new Image();
      img.decoding = 'async';
      await new Promise((resolve, reject) => { img.onload = resolve; img.onerror = reject; img.src = url; });
      return img;
    }
    function shrink(img, px) {
      const long = Math.max(img.naturalWidth, img.naturalHeight);
      if (long <= px) return img;
      const k = px / long, canvas = document.createElement('canvas');
      canvas.width = Math.round(img.naturalWidth * k); canvas.height = Math.round(img.naturalHeight * k);
      canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height);
      return canvas;
    }
    async function artSource(game, px) {
      if (game.cover && root.MarketCover) {
        try { return shrink(await loadImage(root.MarketCover.coverUrl('game', game.cover.shareId, game.cover)), px); } catch { /* 표지를 못 읽으면 자동 포스터 */ }
      }
      if (game.isBuiltin && ART_IDS.includes(game.id)) {
        try { return shrink(await loadImage('/game-art/' + encodeURIComponent(game.id) + '.webp'), px); } catch { /* 그림이 없으면 자동 포스터 */ }
      }
      if (!root.MarketPoster) return null;
      await root.MarketPoster.fontsReady(getComputedStyle(body).fontFamily || 'sans-serif');
      const canvas = document.createElement('canvas');
      const row = { type: 'game', title: game.title, subject: game.subject, grade_band: game.grade, hall_kind: kindOf(game) };
      root.MarketPoster.draw(canvas, row, { theme: 'corridor', ratio: { w: 4, h: 3 }, width: Math.round(px / 2), dpr: 2 });
      return canvas;
    }

    /* ---- 장면 불러오기·끄기 */
    const loadModule = () => (moduleCache || (moduleCache = env.loadScene().then(module => { placeFn = module && module.placeOrder ? module.placeOrder : null; return module; })));
    function visibleNow() {
      return new Promise(resolve => {
        const ready = () => !document.hidden && section.offsetParent !== null;
        if (ready()) { resolve(); return; }
        const check = () => { if (ready()) { document.removeEventListener('visibilitychange', check); clearInterval(timer); resolve(); } };
        document.addEventListener('visibilitychange', check);
        const timer = setInterval(check, 300);
      });
    }
    function destroyScene() {
      if (root.GamesDoor && root.GamesDoor.running) root.GamesDoor.abort();          // GMDOOR: 연출 중이면 걷어 낸 뒤 정리한다
      mountToken += 1;
      if (scene) { try { scene.destroy(); } catch { /* 이미 정리됨 */ } scene = null; }
      buildSnaps();                                 // GMDOOR: 장면이 없으면 문 앞 뒤 스크롤 칸도 없다
      host.replaceChildren(); host.removeAttribute('data-state');
      setStageLoading(false);
      mounting = null;
    }
    function mountScene() {
      if (scene || mounting || view !== 'corridor') return mounting;
      const token = ++mountToken;
      mounting = (async () => {
        await visibleNow();
        if (token !== mountToken) return;
        const module = await loadModule();
        if (token !== mountToken) return;
        const mountedGames = games;
        const made = await module.mountCorridor(host, mountedGames, {
          phone: phoneNow(), reducedMotion: false, colors: colors(), total, loadArt: artSource, lineColor: getComputedStyle(body).getPropertyValue('--gm-line').trim(),
          onPick: i => { if (i === current && !atDoor && Math.abs(progress - i) < 0.3) openPanel(i); else walkTo(i); },
          onSlow: () => degrade('slow'),
        });
        if (token !== mountToken) { if (made) made.destroy(); return; }
        scene = made;
        sceneKey = mountedGames.map(game => game.id).join('');
        host.dataset.state = 'ready';
        setStageLoading(false);
        buildSnaps();                                                    // GMDOOR: 문 앞 뒤 스크롤 칸(장면이 문 연출을 할 수 있을 때)
        scene.setProgress(progress, { jump: true });
        if (!active) scene.pause();
      })().catch(error => {
        sceneFailed = true;
        if (token === mountToken) showFallback('failed');
        if (root.console) console.warn('복도 장면을 쓰지 못해 목록으로 보입니다.', error && error.message);
      }).finally(() => { mounting = null; });
      return mounting;
    }
    function degrade(why) { sceneFailed = true; showFallback(why); }

    /* ---- 화면 고르기 */
    const setBodyView = which => {
      body.classList.toggle('hall-on', which !== 'none');
      body.classList.toggle('hall-corridor', which === 'corridor');
      body.classList.toggle('hall-fallback', which === 'fallback');
    };
    function showFallback(why) {
      view = 'fallback'; reason = why;
      closePanel({ restore: false });
      destroyScene();
      document.documentElement.classList.remove('hall-snap-on');
      body.classList.remove('hall-report-open');
      body.dataset.hallView = 'fallback'; body.dataset.hallReason = why;
      setBodyView('fallback');
      bar.hidden = false; section.hidden = true;
      setStageLoading(false);
      seatSelect(true);
      $('hall-report').setAttribute('aria-expanded', 'false');
    }
    function showCorridor() {
      view = 'corridor'; reason = null;
      body.dataset.hallView = 'corridor'; body.removeAttribute('data-hall-reason');
      setBodyView('corridor');
      bar.hidden = false; section.hidden = false;
      setStageLoading(!scene);
      seatSelect(true);
      document.documentElement.classList.add('hall-snap-on');
      buildIndex();
      progress = 0; current = 0; atDoor = false;
      root.scrollTo({ top: 0, behavior: 'instant' });
      renderInfo(false);
      live.textContent = '';
      hint.classList.remove('is-gone');
    }
    function wantReason() {
      return fallbackReason({
        off: root.__GM_CORRIDOR_OFF__, highContrast: contrastNow(), reduced: reducedNow(), failed: sceneFailed,
        memory: navigator.deviceMemory, cores: navigator.hardwareConcurrency, force: root.__GM_CORRIDOR_FORCE__,
      });
    }
    /* 복도(수업 운영 탭)에 들어온다: 늘 입구에서 시작. */
    async function enter() {
      clearTimeout(leaveTimer);
      const doorReturn = Boolean(root.GamesDoor && root.GamesDoor.arriving && root.GamesDoor.arriving.dir < 0);   // GMDOOR: 문 너머에서 거꾸로 돌아왔다(등장 연출은 처음 들어올 때만)
      if (!doorReturn && root.GamesDoor && root.GamesDoor.running) root.GamesDoor.abort();
      active = true;
      body.classList.remove('hall-leaving');
      snapshot = ops.snapshot();
      total = snapshot.total;
      const why = wantReason();
      if (why) {
        showFallback(why);
        if (focusWanted) { const id = focusWanted; focusWanted = null; root.requestAnimationFrame(() => { const row = document.getElementById('console-game-' + id); if (row) row.scrollIntoView({ block: 'center' }); }); }
        return;
      }
      let sorted = null;
      try { const module = await loadModule(); sorted = module.placeOrder ? module.placeOrder(snapshot.games).map(i => snapshot.games[i]) : orderGames(snapshot.games); }
      catch (error) { sceneFailed = true; showFallback('failed'); if (root.console) console.warn('복도 장면을 불러오지 못해 목록으로 보입니다.', error && error.message); return; }
      if (!active) return;
      games = sorted;
      if (scene && sceneKey !== games.map(game => game.id).join('')) destroyScene();   // 놓는 차례가 달라졌으면 새로 놓는다
      if (scene) {                                   // 이미 있는 장면: 입구로 돌아가 등장 연출을 다시
        showCorridor();
        const focused = applyFocus();
        scene.setRooms(roomSet());
        scene.setTotal(total);
        scene.setProgress(progress, { jump: true });
        if (!focused && !doorReturn) scene.replayIntro();
        scene.resume();
        if (doorReturn) {
          const here = indexList.querySelector('button[aria-current="true"]');
          if (here) here.focus({ preventScroll: true });
          root.GamesDoor.say('게임 관제실, ' + liveText(current, games[current]));
          root.GamesDoor.arriving = null;
        }
      } else {
        showCorridor();
        applyFocus();
        mountScene();
      }
    }
    function leave() {
      active = false;
      closePanel({ restore: false });
      body.classList.remove('hall-report-open', 'hall-leaving');
      bar.hidden = true; section.hidden = true;
      setStageLoading(false);
      setBodyView('none');
      view = 'none';
      document.documentElement.classList.remove('hall-snap-on');
      seatSelect(false);
      if (scene) { scene.pause(); leaveTimer = setTimeout(() => { if (!active) destroyScene(); }, tailOn && root.GamesDoor ? root.GamesDoor.KEEP_MS : LEAVE_MS); }   // GMDOOR: 콜라주에서 거꾸로 돌아올 수 있게 더 오래 들고 있는다
    }
    /* GMCOLLAGE: 콜라주 라이트박스 '복도에서 보기' — 그 게임 앞(걸어가지 않고 바로)에 선다. */
    function applyFocus() {
      const id = focusWanted;
      focusWanted = null;
      if (!id || view !== 'corridor') return false;
      const i = games.findIndex(game => game.id === id);
      if (i < 0) return false;
      progress = i;
      setCurrent(i);
      root.scrollTo({ top: sectionTop() + i * stepPx(), behavior: 'instant' });
      return true;
    }
    const roomSet = () => new Set(games.filter(game => game.running).map(game => game.id));

    /* ---- 게임 관제실 상태가 바뀜(상태 새로고침·방 열기·닫기·학급 바꾸기) */
    function onOps() {
      if (!active) return;
      const next = ops.snapshot();
      const classChanged = !snapshot || snapshot.classId !== next.classId;
      const prev = games;
      snapshot = next;
      if (view !== 'corridor') { total = next.total; return; }
      const incoming = next.games;
      if (classChanged || !sameGames(prev, incoming)) { enter(); return; }
      // 같은 구성: 순서는 그대로 두고 열린 방·참여 수만 반영한다(걸어가다 그림이 옮겨 가지 않는다).
      const byId = new Map(incoming.map(game => [game.id, game]));
      games = prev.map(game => byId.get(game.id) || game);
      if (total !== next.total) { total = next.total; if (scene) scene.setTotal(total); }
      if (scene) scene.setRooms(roomSet());
      buildIndex();
      for (const button of indexList.querySelectorAll('button')) button.removeAttribute('aria-current');
      renderInfo(false);
      if (panelIndex >= 0) refillPanel();
    }
    /* 설명 판 버튼을 다시 만들 때(방이 열리거나 닫힘) 키보드 자리가 사라지지 않게 같은 판 안에서 이어 준다. */
    function refillPanel() {
      const had = panel.contains(document.activeElement);
      fillPanel(panelIndex);
      if (had && !panel.contains(document.activeElement)) (panel.querySelector('.hall-big') || $('hall-panel-close')).focus({ preventScroll: true });
    }
    $('game-room-dialog').addEventListener('close', () => {          // QR 대화 상자를 닫으면 눌렀던 버튼이 바뀌었을 수 있다
      if (active && panelIndex >= 0 && (!document.activeElement || document.activeElement === document.body)) (panel.querySelector('.hall-big') || $('hall-panel-close')).focus({ preventScroll: true });
    });

    /* ---- '전체 게임'(지금은 #explore, 0.2초 서서히) */
    let leaving = false;
    function goExplore() {
      if (leaving) return;
      if (view === 'corridor' && games.length && root.GamesDoor && root.GamesDoor.forward('button')) return;     // GMDOOR: 문 너머 빛으로
      leaving = true;
      const go = () => {
        leaving = false;
        if (root.GameConsoleUI) root.GameConsoleUI.activate('explore', true);
        body.classList.remove('hall-leaving');
        if (!reducedNow()) { body.classList.add('hall-arrive'); setTimeout(() => body.classList.remove('hall-arrive'), FADE_MS + 40); }
        root.scrollTo({ top: 0, behavior: 'instant' });
      };
      if (reducedNow() || view !== 'corridor') { go(); return; }
      body.classList.add('hall-leaving');
      setTimeout(go, FADE_MS);
    }
    $('hall-explore').addEventListener('click', goExplore);
    $('hall-empty-explore').addEventListener('click', goExplore);
    doorBtn.addEventListener('click', goExplore);

    /* ---- 학습 리포트: 아래 판으로 열고 닫는다 */
    function setReport(open) {
      body.classList.toggle('hall-report-open', open);
      $('hall-report').setAttribute('aria-expanded', String(open));
      if (open) { ops.guard(() => ops.refreshReport()); const sheet = $('game-report-section'); if (sheet) sheet.scrollTop = 0; $('hall-report-close').focus({ preventScroll: true }); }
      else $('hall-report').focus({ preventScroll: true });
    }
    $('hall-report').addEventListener('click', () => {
      if (view === 'corridor') setReport(!body.classList.contains('hall-report-open'));
      else { const sheet = $('game-report-section'); if (sheet) sheet.scrollIntoView({ behavior: 'auto', block: 'start' }); ops.guard(() => ops.refreshReport()); }
    });
    $('hall-report-close').addEventListener('click', () => setReport(false));

    /* ---- 키보드 */
    const typing = target => target && (/^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName) || target.isContentEditable);
    document.addEventListener('keydown', event => {
      if (!active || view !== 'corridor' || event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey) return;
      if (event.key === 'Escape') {
        if (document.querySelector('dialog[open]')) return;
        if (body.classList.contains('hall-report-open')) { event.preventDefault(); setReport(false); return; }
        if (panelIndex >= 0) { event.preventDefault(); closePanel(); }
        return;
      }
      if (document.querySelector('dialog[open]') || typing(event.target) || panelIndex >= 0) return;
      if (event.target.closest && event.target.closest('.hall-bar, #game-report-section')) return;
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        const at = atDoor ? games.length : current;
        walkTo(moveIndex(at, event.key === 'ArrowDown' ? 1 : -1, games.length + 1));
      } else if (event.key === 'Enter') {
        if (event.target.closest && event.target.closest('button, a')) return;
        event.preventDefault();
        if (atDoor) goExplore(); else if (games.length) openPanel(current);
      }
    });
    root.addEventListener('wheel', () => { pendingIndex = null; }, { passive: true });
    root.addEventListener('touchstart', () => { pendingIndex = null; }, { passive: true });
    root.addEventListener('scroll', onScroll, { passive: true });
    root.addEventListener('resize', onScroll, { passive: true });

    /* ---- 움직임 줄이기·고대비가 켜지면 대체 목록으로(바로) */
    function recheck() { if (active && view === 'corridor') { const why = wantReason(); if (why) showFallback(why); } else if (active && view === 'fallback' && !wantReason()) enter(); }
    for (const query of ['(prefers-reduced-motion: reduce)', '(forced-colors: active)']) { const m = mq(query); if (m.addEventListener) m.addEventListener('change', recheck); }
    if (typeof MutationObserver === 'function') new MutationObserver(recheck).observe(body, { attributes: true, attributeFilter: ['class'] });

    /* GMDOOR: 넘어가기 연출(games-door.js)이 쓰는 고리. 복도의 모양과 동작은 바꾸지 않는다. */
    const door = {
      ready: () => active && view === 'corridor' && Boolean(scene) && typeof scene.beginDoor === 'function' && !sceneFailed && games.length > 0,
      count: () => games.length, games: () => games, scene: () => scene,
      begin() {
        if (!door.ready()) return false;
        if (panelIndex >= 0) closePanel({ restore: false });
        pendingIndex = null; clearTimeout(pendingTimer);
        return true;
      },
      /* restore: 문 앞에서 못 넘기고 되돌아왔다 — 스크롤과 장면을 문 앞에 맞춘다 */
      finish({ restore = false } = {}) {
        if (!restore || !active || !scene) return;
        progress = games.length;
        root.scrollTo({ top: sectionTop() + games.length * stepPx(), behavior: 'instant' });
        scene.setProgress(progress, { jump: true });
        scene.resume();
      },
      /* 거꾸로: 콜라주 밑에 복도 칸을 미리 펴고 서는 자리(그 게임 앞 또는 입구)에 글자 층을 맞춘다. 돌아갈 장면이 없으면 false. */
      prepareReturn(focusId) {
        const ui = root.GameConsoleUI;
        if (!scene || mounting || sceneFailed || typeof scene.beginDoor !== 'function' || !ui || ui.listMode()) return false;
        const snap = ops.snapshot();
        const sorted = placeFn ? placeFn(snap.games).map(i => snap.games[i]) : orderGames(snap.games);
        if (!sorted.length || sceneKey !== sorted.map(game => game.id).join('')) return false;
        snapshot = snap; games = sorted; total = snap.total;
        const at = focusId ? games.findIndex(game => game.id === focusId) : -1;
        returnP = at >= 0 ? at : 0;
        scene.setRooms(roomSet()); scene.setTotal(total);
        buildIndex();
        progress = returnP; current = returnP; atDoor = false;
        renderInfo(false);
        live.textContent = ''; hint.classList.remove('is-gone');
        seatSelect(true);
        return true;
      },
      returnProgress: () => returnP,
      show() { section.hidden = false; bar.hidden = false; },
      hide() { section.hidden = true; bar.hidden = true; seatSelect(false); },
    };
    return {
      door,
      enter, leave, setReport, onOps,
      get view() { return view; }, get reason() { return reason; }, get scene() { return scene; }, get games() { return games; },
      get current() { return current; }, get active() { return active; },
      openPanel, closePanel, walkTo,
      focusById(id) { focusWanted = id; if (active && view === 'corridor' && applyFocus() && scene) scene.setProgress(progress, { jump: true }); },
    };
  }

  /* ------------------------------------------------------------------ 시작 */
  /* LOADFEEL: 처음부터 보이는 정적 로딩 화면(#console-loading)을 걷는다. 어느 길로 끝나든 한 번은 불리고, 안전 시간 상한도 둔다. */
  const LOADING_LIMIT_MS = 30000;
  const nextFrame = () => new Promise(resolve => {
    let done = false;
    const finish = () => { if (!done) { done = true; resolve(); } };
    if (typeof root.requestAnimationFrame === 'function') root.requestAnimationFrame(() => root.requestAnimationFrame(finish));
    setTimeout(finish, 400);                                   // 숨은 창에서는 프레임이 오지 않는다
  });
  function endLoading() {
    body.classList.remove('hall-pending');
    const screen = $('console-loading');
    if (screen) screen.remove();
  }
  async function boot() {
    const safety = setTimeout(endLoading, LOADING_LIMIT_MS);
    try {
      const ops = root.CloudGamesOps;
      if (!ops || !$('hall') || !root.GameConsoleUI) return;
      const startedOnHall = viewFor(root.GameConsoleUI.current()) === 'hall';
      if (startedOnHall) body.classList.add('hall-pending');      // 교사 확인·목록 불러오기 동안 지금 화면이 번쩍이지 않게
      /* 복도 장면 코드는 교사 확인·목록을 기다리는 동안 미리 받는다(복도를 쓸 수 있는 기기에서만). */
      let corridorImport = null;
      const startPrefetch = () => {
        if (corridorImport || !startedOnHall) return;
        if (fallbackReason({ off: root.__GM_CORRIDOR_OFF__, highContrast: contrastNow(), reduced: reducedNow(), memory: navigator.deviceMemory, cores: navigator.hardwareConcurrency, force: root.__GM_CORRIDOR_FORCE__ })) return;
        corridorImport = import('/games-corridor.js');
        corridorImport.catch(() => {});                           // 쓰이지 않아도 처리되지 않은 거부로 남지 않게(쓰는 쪽에서 다시 오류를 받는다)
      };
      /* 문서를 다 읽은 다음 한 틱 뒤에 시작한다(고대비 등 시작 시 바뀌는 설정을 본 뒤에 판단) */
      const schedulePrefetch = () => setTimeout(startPrefetch, 0);
      if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', schedulePrefetch, { once: true }); else schedulePrefetch();
      const ok = await Promise.race([ops.whenReady(), new Promise(resolve => setTimeout(() => resolve(false), 25000))]);
      if (!ok || !startedOnHall) endLoading();                    // 복도로 시작하지 않거나 못 쓰면 그 화면이 곧바로 보인다
      if (!ok) return;
      const hall = create({ ops, loadScene: () => corridorImport || (corridorImport = import('/games-corridor.js')) });
      root.GameHall = hall;
      ops.subscribe(hall.onOps);
      document.addEventListener('gameconsole:tab', event => {
        const name = event.detail && event.detail.name, previous = event.detail && event.detail.previous;
        if (viewFor(name) === 'hall') { if (!hall.active || previous !== 'operation') hall.enter(); } else hall.leave();
      });
      if (viewFor(root.GameConsoleUI.current()) === 'hall') {
        await hall.enter();
        await nextFrame();                                        // 복도 메뉴가 그려진 다음 프레임에 걷어 옛 목록이 한 프레임도 보이지 않게
      }
    } finally {
      clearTimeout(safety);
      endLoading();
    }
  }
  boot();
  root.GameHallTools = exported;
})(typeof window !== 'undefined' ? window : globalThis);
