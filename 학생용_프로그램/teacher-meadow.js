/* 교사 로그인 성공 → 3D 줄기 장면 → 잎이 앉음 → 들판 전체 → 대시보드 (교사 로그인 전환 3단계)
 * 계획: docs/design/login-leaf-transition-plan.md 2-3, 4
 *
 *   TeacherMeadow.preload();                 // 로그인 버튼을 누른 순간: three.js·장면 코드를 미리 받는다
 *   const intro = TeacherMeadow.play();      // 로그인 카드가 화면 가득 커진 직후
 *   await intro.reveal;                      // 대시보드를 보여 줄 때 (줄기 → 전체로 물러나는 중)
 *   intro.toBackground();                    // 장면을 대시보드 뒤 배경으로 내린다
 *
 * 빠른 입장: 그 기기에서 그날 첫 로그인(introDue() === true)만 위 연출을 보여 주고, 같은 날 두 번째부터는 연출 없이 대시보드를 먼저 띄운다.
 *   장면은 resume() → startBackground() 가 대시보드 뒤에서 만들어 서서히 나타낸다(is-fading-in).
 * prepare(): 로그인 응답 직후 부른다. 연출할 날이면 장면·날씨를 미리 만들어 카드 연출·대시보드 자료 기다리는 시간과 겹친다(보이지 않는 캔버스 is-preparing).
 *
 * WebGL이 없거나 불러오기에 실패하면 장면 없이 곧바로 reveal 된다(기존 화면 그대로).
 * 클릭·Esc·Enter·Space로 전환을 건너뛸 수 있다.
 * localStorage 'thinkgrow-meadow' = 'off' 이면 3D를 쓰지 않는다. 'still' 이면 배경을 멈춰 둔다.
 *
 * 날씨(4단계): 로그인 직후 서버 /api/essay/weather(기상청 동네예보 캐시, cloud/weather.py)에 묻고 30분마다 다시 묻는다.
 * 서버가 날씨를 모르면(키 없음·실패·교실 서버) 맑음 + 실제 시각만 반영한다. 시각은 장면이 기기 시계를 따른다.
 * 확인용 강제값: 주소 ?meadow-weather=snow 또는 localStorage 'thinkgrow-meadow-weather'.
 *
 * 날씨 위치: 대시보드 왼쪽 아래 단추에서 교사가 시·도를 고르거나 '현재 위치 사용'을 누른다.
 * 이 기기(localStorage 'thinkgrow-meadow-location')에 5km 격자 번호만 저장하고 서버에도 격자 번호만 보낸다.
 * 고르지 않으면 서버 기본 위치(THINKGROW_WEATHER_LAT/LON).
 *
 * 마무리(5단계):
 *  - 사진 대체 화면: WebGL이 없거나 장면을 불러오지 못했거나, 가장 낮은 성능 단계에서도 초당 10프레임이 안 나오면
 *    3D 대신 날씨 사진(meadow-photos/<날씨>.webp) 한 장을 배경으로 둔다.
 *  - 대시보드에서는 장면의 자동 성능 단계가 멈추므로(30fps 제한) 여기서 3초마다 프레임을 보고 단계를 낮춘다.
 *    확인용으로 주소에 ?meadow-tier=high|medium|low 를 붙이면 그 단계로 고정하고 자동 조정을 하지 않는다.
 *  - 설정의 '배경 움직임'(setPreference)과 고대비 전환은 로그인한 채로 곧바로 반영한다.
 *
 * 창유리 날씨 효과: 대시보드 배경으로 내릴 때만 world.setGlass(true) (전환 중에는 켜지 않는다).
 * 대시보드 첫 화면(body.dashboard-view) 카드 위에는 createCardGlass 가 방울을 살짝 얹는다(2D 캔버스 .meadow-card-glass).
 * 새 호출은 모두 ?. 로 부른다: 장면 모듈이 옛것이거나 가짜여도 깨지지 않는다.
 */
(function () {
  'use strict';

  const SCENE_URL = '/학생용_프로그램/meadow-scene.js';
  const PREF_KEY = 'thinkgrow-meadow';
  const DASHBOARD_FPS = 30;
  const WEATHER_URL = '/api/essay/weather';
  const WEATHER_REFRESH_MS = 30 * 60 * 1000;
  const WEATHER_WAIT_MS = 700;
  // 전환(대시보드는 착륙 시작 5.9초 뒤, 전체 6.5초) 중 대시보드를 보여 주기까지 기다리는 최대 시간(5.9초 + 여유)
  const REVEAL_LIMIT_MS = 8500;
  // 전환을 시작한 때(play)부터 대시보드를 보여 주기까지의 절대 상한. 3D 모듈 받기·장면 만들기가 느린 기기
  // (그래픽 가속이 없는 PC 등)에서도 로그인 뒤 이 시간 안에 대시보드가 나오고, 남은 전환은 건너뛴다.
  const LOGIN_REVEAL_DEADLINE_MS = 8000;
  const LOCATION_KEY = 'thinkgrow-meadow-location';
  const INTRO_DAY_KEY = 'thinkgrow-meadow-intro-day';
  // 시·도청 자리의 5km 격자 (cloud/weather.py latlon_to_grid 로 계산)
  const REGIONS = [['서울', 60, 127], ['부산', 98, 76], ['대구', 89, 91], ['인천', 55, 124], ['광주', 58, 74], ['대전', 67, 100],
    ['울산', 102, 84], ['세종', 66, 103], ['경기', 60, 120], ['강원', 73, 134], ['충북', 69, 107], ['충남', 55, 107],
    ['전북', 63, 89], ['전남', 51, 67], ['경북', 87, 106], ['경남', 91, 77], ['제주', 53, 38]];
  const PHOTO_DIR = '/학생용_프로그램/meadow-photos/';
  const WATCH_MS = 3000;
  const PLACEHOLDER_FADE_MS = 700; // 캔버스 서서히 나타나기(0.6초)가 끝난 뒤 자리 사진을 지운다
  // 카드 방울을 얹을 곳: 대시보드 첫 화면의 히어로 창과 그 아래 카드 묶음
  const CARD_SELECTOR = '.teacher-hero-window, #workspace .teacher-hero-more > :is(.dashboard-intro, section.card, .dashboard-split, .setup-callout)';
  const WEATHER_LABELS = { sunny: '맑음', partly_cloudy: '구름 조금', overcast: '흐림', light_rain: '약한 비', heavy_rain: '강한 비',
    thunderstorm: '뇌우', fog: '안개', windy: '강풍', snow: '눈', rainbow: '무지개' };

  let modulePromise = null;
  let world = null;
  let worldPromise = null;   // 만드는 중이거나 다 만든 장면(한 번만 만든다: prepare/play/startBackground 가 함께 기다린다)
  let buildToken = null;     // 만드는 중인 장면의 취소 신호 { cancelled }
  let preparedWeather = null; // prepare() 가 미리 시작한 날씨 요청
  let glOk = false;          // WebGL 이 된다는 것을 한 번 확인했으면 다시 묻지 않는다
  let canvas = null;
  let cancelled = false;
  let weatherTimer = 0;
  let lastWeather = null;
  let place = null;
  let photo = null;          // 사진 대체 화면 요소
  let placeholder = null;    // 자리 사진: 장면이 다 만들어질 때까지 깔아 두는 날씨 사진(장면이 되면 지운다. photo 와는 다르다)
  let placeholderTimer = 0;
  let wantPhoto = false;     // 3D를 못 써서 사진으로 대신할 때
  let dashboardReady = false; // 대시보드 배경까지 내려왔는지 (설정·고대비를 곧바로 반영할 때 씀)
  let watchTimer = 0;
  let panelTimer = 0;        // 멈춘 배경에서 유리판 위치를 살피는 타이머 (B1)
  let slowCount = 0;
  let landingAbort = null;   // 착륙 연출 도중 장면이 걷힐 때 그 연출의 타이머·리스너를 정리하는 함수
  let starting = false;
  let cardGlass = null;      // 카드 위 물방울 (createCardGlass)
  let cardCanvas = null;
  let cardObserver = null;

  function savedLocation() {
    try {
      const v = JSON.parse(localStorage.getItem(LOCATION_KEY) || 'null');
      if (v && Number.isInteger(v.nx) && Number.isInteger(v.ny) && typeof v.label === 'string') return v;
    } catch (e) { /* 저장값이 깨졌으면 기본 위치 */ }
    return null;
  }

  function saveLocation(value) {
    try {
      if (value) localStorage.setItem(LOCATION_KEY, JSON.stringify(value));
      else localStorage.removeItem(LOCATION_KEY);
    } catch (e) { /* 저장 못 해도 지금 화면에는 적용 */ }
  }

  /** 위·경도 → 기상청 5km 격자 (cloud/weather.py latlon_to_grid 와 같은 식) */
  function latLonToGrid(lat, lon) {
    const RE = 6371.00877 / 5.0, D = Math.PI / 180;
    const s1 = 30 * D, s2 = 60 * D, olon = 126 * D, olat = 38 * D;
    const sn = Math.log(Math.cos(s1) / Math.cos(s2)) / Math.log(Math.tan(Math.PI / 4 + s2 / 2) / Math.tan(Math.PI / 4 + s1 / 2));
    const sf = Math.pow(Math.tan(Math.PI / 4 + s1 / 2), sn) * Math.cos(s1) / sn;
    const ro = RE * sf / Math.pow(Math.tan(Math.PI / 4 + olat / 2), sn);
    const ra = RE * sf / Math.pow(Math.tan(Math.PI / 4 + lat * D / 2), sn);
    let theta = lon * D - olon;
    if (theta > Math.PI) theta -= 2 * Math.PI;
    if (theta < -Math.PI) theta += 2 * Math.PI;
    theta *= sn;
    return { nx: Math.floor(ra * Math.sin(theta) + 43 + 0.5), ny: Math.floor(ro - ra * Math.cos(theta) + 136 + 0.5) };
  }

  function forcedWeather() {
    try { const q = new URLSearchParams(location.search).get('meadow-weather'); if (q) return q; } catch (e) { /* 주소 해석 실패 무시 */ }
    try { return localStorage.getItem('thinkgrow-meadow-weather') || ''; } catch (e) { return ''; }
  }

  /** 서버에 날씨를 묻는다. 실패하면 null (장면은 지금 날씨 그대로) */
  async function fetchWeather() {
    const forced = forcedWeather();
    if (forced) return { preset: forced, wind_level: null };
    try {
      const loc = savedLocation();
      const url = loc ? `${WEATHER_URL}?nx=${loc.nx}&ny=${loc.ny}` : WEATHER_URL;
      const response = await fetch(url, { credentials: 'same-origin', headers: { Accept: 'application/json' } });
      if (!response.ok) return null;
      const data = await response.json();
      return data && typeof data.preset === 'string' ? data : null;
    } catch (e) { return null; }
  }

  function applyWeather(weather, instant) {
    lastWeather = weather;
    updatePlace();
    if (photo && weather) setPhoto(weather.preset);
    if (placeholder && weather) paintPhoto(placeholder, weather.preset);
    if (!world || !weather) return;
    world.setWeather(weather.preset, { instant, wind: typeof weather.wind_level === 'number' ? weather.wind_level : null });
    cardGlass?.setWeather?.(weather.preset, typeof weather.wind_level === 'number' ? weather.wind_level : null);
  }

  function startWeatherRefresh() {
    clearInterval(weatherTimer);
    weatherTimer = setInterval(async () => applyWeather(await fetchWeather(), false), WEATHER_REFRESH_MS);
  }

  function pref() {
    try { return localStorage.getItem(PREF_KEY) || 'on'; } catch (e) { return 'on'; }
  }

  /** 배경을 쓸 수 있는지 (끄기·고대비가 아니면). 3D가 안 되면 사진으로 대신한다. */
  function allowed() {
    return pref() !== 'off' && !document.body.classList.contains('theme-high-contrast');
  }

  function forcedTier() {
    try { const t = new URLSearchParams(location.search).get('meadow-tier'); return ['high', 'medium', 'low'].includes(t) ? t : ''; } catch (e) { return ''; }
  }

  /** 3D 장면을 쓸 수 있는지 */
  function enabled() {
    if (!allowed()) return false;
    if (glOk) return true;
    try {
      const c = document.createElement('canvas');
      glOk = !!(c.getContext('webgl2') || c.getContext('webgl'));
      return glOk;
    } catch (e) { return false; }
  }

  function todayKey() {
    const d = new Date();
    const two = (n) => String(n).padStart(2, '0');
    return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`;
  }

  /** 이 기기에서 오늘 첫 연출을 보여 줄 차례인지. 같은 날 두 번째 로그인부터는 false (연출 없이 대시보드 먼저) */
  function introDue() {
    if (!enabled() || pref() !== 'on' || matchMedia('(prefers-reduced-motion: reduce)').matches) return false;
    try { return localStorage.getItem(INTRO_DAY_KEY) !== todayKey(); } catch (e) { return true; }
  }

  function markIntroDay() {
    try { localStorage.setItem(INTRO_DAY_KEY, todayKey()); } catch (e) { /* 저장 못 하면 다음에도 연출한다 */ }
  }

  function preload() {
    if (!enabled()) return null;
    if (!modulePromise) {
      modulePromise = import(SCENE_URL).catch((error) => {
        console.warn('3D 장면을 불러오지 못했습니다.', error);
        modulePromise = null;
        return null;
      });
    }
    return modulePromise;
  }

  // ---- 카드 위 물방울 ----
  /** 대시보드 첫 화면에서 보이는 카드들의 뷰포트 사각형. 위쪽 고정 줄(.teacher-hero-top) 아래로 스크롤된 부분은 clipTop 으로 잘라 낸다 */
  function cardRects() {
    if (!document.body.classList.contains('dashboard-view')) return [];
    const vw = innerWidth, vh = innerHeight;
    const clipTop = document.querySelector('.teacher-hero-top')?.getBoundingClientRect().bottom || 0;
    const rects = [];
    document.querySelectorAll(CARD_SELECTOR).forEach((el, i) => {
      const b = el.getBoundingClientRect();
      if (b.width <= 0 || b.height <= 0 || b.bottom <= 0 || b.top >= vh || b.right <= 0 || b.left >= vw) return;
      rects.push({ key: i, x: b.left, y: b.top, w: b.width, h: b.height, r: 24, clipTop });
    });
    return rects;
  }

  /** B1 유리판 굴절: 들판 위에 놓인 교사 화면의 유리판(작업 영역, 메뉴 막대, 옆 메뉴, 대시보드 창)의 뷰포트 사각형.
   *  고대비·투명도 줄이기·대비 높이기·배경이 아닐 때는 빈 목록(굴절 끔). 둥근 모서리는 요소마다 한 번만 읽는다 */
  const PANEL_SELECTOR = 'body.teacher-app-view #workspace, body.teacher-app-view.tsb-ready .tsb, header.app-header .header-inner, ' + CARD_SELECTOR;
  const panelRadius = new WeakMap();
  let solidQuery = null;
  function radiusOf(el, b) {
    let r = panelRadius.get(el);
    if (r === undefined) {
      const read = (cs) => parseFloat(cs?.borderTopLeftRadius) || 0;
      r = Math.max(read(getComputedStyle(el, '::before')), read(getComputedStyle(el)));
      panelRadius.set(el, r);
    }
    return Math.min(r, b.width / 2, b.height / 2);
  }
  function panelRects() {
    const body = document.body;
    if (!body.classList.contains('teacher-meadow-on') || body.classList.contains('theme-high-contrast') || !canvas?.classList.contains('is-background')) return [];
    try { solidQuery = solidQuery || matchMedia('(prefers-reduced-transparency: reduce), (prefers-contrast: more)'); if (solidQuery.matches) return []; } catch (e) { /* 지원하지 않으면 굴절 유지 */ }
    const vw = innerWidth, vh = innerHeight, rects = [];
    for (const el of document.querySelectorAll(PANEL_SELECTOR)) {
      if (rects.length >= 8) break;
      const b = el.getBoundingClientRect();
      if (b.width < 24 || b.height < 24 || b.bottom <= 0 || b.top >= vh || b.right <= 0 || b.left >= vw) continue;
      rects.push({ x: b.left, y: b.top, w: b.width, h: b.height, r: radiusOf(el, b) });
    }
    return rects;
  }

  /** B4 안개 날 결로: 대시보드 첫 화면에서 배경이 내려와 있을 때만 낀다(학생·다른 화면은 없음) */
  function condenseOn() {
    const body = document.body;
    return !!(dashboardReady && canvas?.classList.contains('is-background') && body.classList.contains('dashboard-view')
      && !body.classList.contains('theme-high-contrast'));
  }

  /** B4: 빈 배경(카드·머리글·옆 메뉴·글자·누를 수 있는 것이 아닌 곳)을 끌면 결로를 닦는다. 터치는 스크롤을 막지 않는다 */
  const WIPE_BLOCK = CARD_SELECTOR + ', header, .tsb, .teacher-hero-top, .meadow-place, .toolkit-launcher, a, button, input, select, textarea, label, summary, '
    + '[contenteditable], [role], [tabindex], h1, h2, h3, h4, p, li, span, strong, em, img, svg, canvas.meadow-card-glass, dialog';
  let wiping = false;
  function wipeTarget(t) {
    return !!(t && t.nodeType === 1 && condenseOn() && !t.closest(WIPE_BLOCK));
  }
  function onWipeDown(e) {
    wiping = false;
    if (e.button !== 0 || !world?.wipe || !wipeTarget(e.target)) return;
    if (!world.wipe(e.clientX, e.clientY, true)) return;
    wiping = true;
    if (e.pointerType === 'mouse') e.preventDefault(); // 끄는 동안 글자 선택이 생기지 않게
  }
  function onWipeMove(e) {
    if (!wiping) return;
    if (!(e.buttons & 1) || !world?.wipe || !world.wipe(e.clientX, e.clientY)) wiping = false;
  }
  function onWipeEnd() { wiping = false; }
  document.addEventListener('pointerdown', onWipeDown);
  document.addEventListener('pointermove', onWipeMove, { passive: true });
  document.addEventListener('pointerup', onWipeEnd);
  document.addEventListener('pointercancel', onWipeEnd);

  /** B5 물결: 마지막으로 누른 자리(없으면 화면 가운데)에서 고리 하나. high 단계 들판은 배경까지 물결치고, 어디서나 유리 위에 옅은 고리(CSS).
   *  움직임 줄이기·고대비·배경 '멈춰 두기'·'끄기'에서는 없다. 소리는 내지 않는다 */
  let lastPress = null;
  document.addEventListener('pointerdown', (e) => { lastPress = { x: e.clientX, y: e.clientY, t: Date.now() }; }, { capture: true, passive: true });
  function ripple(x, y) {
    const body = document.body;
    if (!body || body.getAttribute('data-role') !== 'teacher' || body.classList.contains('theme-high-contrast') || pref() !== 'on') return false;
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return false;
    if (typeof x !== 'number' || typeof y !== 'number') {
      const recent = lastPress && Date.now() - lastPress.t < 60000;
      x = recent ? lastPress.x : innerWidth / 2; y = recent ? lastPress.y : innerHeight / 2;
    }
    if (backgroundShown()) world.ripple?.(x, y);
    const ring = document.createElement('div');
    ring.className = 'meadow-ripple';
    ring.setAttribute('aria-hidden', 'true');
    ring.style.left = x + 'px';
    ring.style.top = y + 'px';
    ring.addEventListener('animationend', () => ring.remove(), { once: true });
    setTimeout(() => ring.remove(), 2000); // 애니메이션이 돌지 않는 환경에서도 남지 않게
    body.append(ring);
    return true;
  }

  /** 대시보드 배경이 내려와 있고 첫 화면(dashboard-view)이며 고대비가 아닐 때만 돌린다 */
  function syncCardGlass() {
    const body = document.body;
    cardGlass?.setRunning?.(!!(dashboardReady && canvas?.classList.contains('is-background')
      && body.classList.contains('dashboard-view') && !body.classList.contains('theme-high-contrast')));
  }

  function buildCardGlass(mod) {
    if (cardGlass || !world || typeof mod?.createCardGlass !== 'function') return;
    try {
      cardCanvas = document.createElement('canvas');
      cardCanvas.className = 'meadow-card-glass';
      cardCanvas.setAttribute('aria-hidden', 'true');
      document.body.append(cardCanvas);
      cardGlass = mod.createCardGlass(cardCanvas, { getRects: cardRects, reduced: pref() !== 'on' || matchMedia('(prefers-reduced-motion: reduce)').matches });
      if (lastWeather) cardGlass?.setWeather?.(lastWeather.preset, typeof lastWeather.wind_level === 'number' ? lastWeather.wind_level : null);
      cardObserver = new MutationObserver(syncCardGlass);
      cardObserver.observe(document.body, { attributes: true, attributeFilter: ['class'] });
    } catch (error) {
      console.warn('카드 물방울을 만들지 못했습니다.', error);
      removeCardGlass();
    }
  }

  function removeCardGlass() {
    cardObserver?.disconnect();
    cardGlass?.dispose?.();
    cardCanvas?.remove();
    cardObserver = null;
    cardGlass = null;
    cardCanvas = null;
  }

  /** 장면을 한 번만 만든다. 만드는 중이면 같은 약속을 돌려준다. 못 만들면 null. keepPaused: 다 만들자마자 멈춰 둔다 */
  function ensureWorld(mod, { keepPaused = false } = {}) {
    if (world) return Promise.resolve(world);
    if (worldPromise) return worldPromise;
    const el = document.createElement('canvas');
    el.className = 'teacher-meadow-canvas';
    el.classList.add('is-preparing');
    el.setAttribute('aria-hidden', 'true');
    document.body.append(el);
    canvas = el;
    const token = { cancelled: false };
    buildToken = token;
    const tier = forcedTier();
    const promise = (async () => {
      let made = null;
      try {
        made = await mod.createMeadowScene(el, { weather: 'sunny', ...(tier ? { tier } : {}), isCancelled: () => token.cancelled });
      } catch (error) {
        console.warn('3D 장면을 만들지 못했습니다.', error);
      }
      if (token.cancelled) { made?.dispose?.(); return null; }
      if (!made) {
        el.remove();
        if (canvas === el) canvas = null;
        if (buildToken === token) { worldPromise = null; buildToken = null; } // 다음에 다시 시도할 수 있게
        return null;
      }
      world = made;
      markGlassTier(made.info?.().tier);
      if (keepPaused) made.setPaused?.(true); // 장면을 보여 줄 때(playLanding)나 배경으로 내릴 때 다시 움직인다
      buildCardGlass(mod);
      return made;
    })();
    if (buildToken === token) worldPromise = promise; // (동기로 이미 실패했으면 남기지 않는다)
    return promise;
  }

  /** 로그인 응답 직후: 연출할 날이면 장면과 날씨를 미리 준비한다 (보이지 않는 캔버스) */
  function prepare() {
    if (world || worldPromise || !introDue()) return;
    preparedWeather = fetchWeather();
    const loading = preload();
    if (!loading) return;
    loading.then((mod) => { if (mod && !world && !worldPromise) return ensureWorld(mod, { keepPaused: true }); });
  }

  /** 들판 배경을 대시보드가 뜨기 전에 미리 만든다(세션 확인 직후, 데이터를 불러오는 동안). 보이지 않는 캔버스(is-preparing)와 날씨 요청을 미리 시작한다 */
  function prepareBackground() {
    if (world || worldPromise || !allowed()) return;
    if (!preparedWeather) {
      const asking = fetchWeather();
      preparedWeather = asking;
      asking.then((weather) => { if (weather && preparedWeather === asking) { applyWeather(weather, true); prefetchPhoto(weather.preset); } });
    }
    prefetchPhoto('sunny'); // 자리 사진이 바로 그려지도록 사진을 미리 받아 둔다
    const loading = preload();
    if (!loading) return;
    loading.then((mod) => { if (mod && !world && !worldPromise && allowed()) return ensureWorld(mod, { keepPaused: true }); });
  }

  // ---- 날씨 위치 단추 (대시보드 왼쪽 아래) ----
  function placeName() { return savedLocation()?.label || '기본 위치'; }

  function updatePlace() {
    if (!place) return;
    const preset = lastWeather?.preset;
    place.weather.textContent = preset && WEATHER_LABELS[preset] ? WEATHER_LABELS[preset] : '날씨 정보 없음';
    place.name.textContent = placeName();
    const loc = savedLocation();
    const here = !!(loc && loc.label === '현재 위치');
    place.hereOption.hidden = !here;
    place.select.value = !loc ? '' : (here ? 'here' : 'r:' + loc.label);
  }

  async function changeLocation(value) {
    saveLocation(value);
    updatePlace();
    place.note.textContent = '날씨를 불러오는 중이에요.';
    const weather = await fetchWeather();
    applyWeather(weather, false);
    if (place) place.note.textContent = weather ? `${placeName()} 날씨로 바꿨어요.` : '날씨를 불러오지 못했어요. 장면은 지금 날씨 그대로 둡니다.';
  }

  function useCurrentPosition() {
    if (!navigator.geolocation) { place.note.textContent = '이 기기에서는 현재 위치를 쓸 수 없어요. 목록에서 골라 주세요.'; return; }
    place.note.textContent = '현재 위치를 확인하는 중이에요.';
    navigator.geolocation.getCurrentPosition((pos) => {
      const grid = latLonToGrid(pos.coords.latitude, pos.coords.longitude);
      if (grid.nx < 1 || grid.nx > 149 || grid.ny < 1 || grid.ny > 253) { place.note.textContent = '기상청 예보 범위 밖이에요. 목록에서 골라 주세요.'; return; }
      changeLocation({ label: '현재 위치', nx: grid.nx, ny: grid.ny });  // 정확한 위·경도는 저장하지 않는다
    }, () => { if (place) place.note.textContent = '위치를 가져오지 못했어요. 목록에서 골라 주세요.'; },
    { enableHighAccuracy: false, timeout: 10000, maximumAge: 60 * 60 * 1000 });
  }

  function setPlaceOpen(open) {
    if (!place) return;
    place.panel.hidden = !open;
    place.toggle.setAttribute('aria-expanded', String(open));
    if (open) place.select.focus();
  }

  function onOutside(e) { if (place && !place.panel.hidden && !place.root.contains(e.target)) setPlaceOpen(false); }

  function buildPlace() {
    if (place) return;
    const root = document.createElement('div');
    root.className = 'meadow-place';
    root.innerHTML = `
      <button type="button" class="meadow-place-toggle" aria-expanded="false" aria-controls="meadow-place-panel" aria-label="배경 날씨 위치 바꾸기">
        <span class="meadow-place-weather"></span><span class="meadow-place-name"></span>
      </button>
      <div class="meadow-place-panel" id="meadow-place-panel" role="group" aria-label="배경 날씨 위치" hidden>
        <label class="meadow-place-label" for="meadow-place-select">배경 날씨 위치</label>
        <select id="meadow-place-select"></select>
        <button type="button" class="secondary meadow-place-here">현재 위치 사용</button>
        <p class="meadow-place-note" role="status"></p>
      </div>`;
    const select = root.querySelector('select');
    const add = (value, text) => { const o = document.createElement('option'); o.value = value; o.textContent = text; select.append(o); return o; };
    add('', '기본 위치 (서버 설정)');
    const hereOption = add('here', '현재 위치');
    REGIONS.forEach(([label]) => add('r:' + label, label));
    place = {
      root, select, hereOption,
      toggle: root.querySelector('.meadow-place-toggle'),
      panel: root.querySelector('.meadow-place-panel'),
      weather: root.querySelector('.meadow-place-weather'),
      name: root.querySelector('.meadow-place-name'),
      note: root.querySelector('.meadow-place-note'),
    };
    place.toggle.addEventListener('click', () => setPlaceOpen(place.panel.hidden));
    select.addEventListener('change', () => {
      const v = select.value;
      if (v === 'here') return;
      const region = REGIONS.find(([label]) => 'r:' + label === v);
      changeLocation(region ? { label: region[0], nx: region[1], ny: region[2] } : null);
    });
    root.querySelector('.meadow-place-here').addEventListener('click', useCurrentPosition);
    root.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !place.panel.hidden) { e.stopPropagation(); setPlaceOpen(false); place.toggle.focus(); } });
    document.addEventListener('pointerdown', onOutside, true);
    document.body.append(root);
    updatePlace();
    place.narrow = matchMedia('(max-width: 1100px)');
    // Safari 13 이하 MediaQueryList에는 addEventListener가 없다
    if (place.narrow.addEventListener) place.narrow.addEventListener('change', dockPlace); else place.narrow.addListener?.(dockPlace);
    // 대시보드를 다시 그리면 위쪽 줄이 새로 만들어지므로 그때마다 다시 넣는다
    place.observer = new MutationObserver(dockPlace);
    place.observer.observe(document.body, { childList: true, subtree: true });
    dockPlace();
  }

  /** 좁은 화면에서는 떠 있는 단추 대신 대시보드 위쪽 줄 안에, 넓은 화면에서는 body(오른쪽 위 고정)에 둔다 */
  function dockPlace() {
    if (!place) return;
    const bar = place.narrow.matches ? document.querySelector('.teacher-hero-top') : null;
    const parent = bar || document.body;
    if (place.root.parentNode !== parent) parent.append(place.root);
  }

  function removePlace() {
    if (!place) return;
    document.removeEventListener('pointerdown', onOutside, true);
    place.observer.disconnect();
    if (place.narrow.removeEventListener) place.narrow.removeEventListener('change', dockPlace); else place.narrow.removeListener?.(dockPlace);
    place.root.remove();
    place = null;
  }


  // ---- 사진 대체 화면 ----
  function paintPhoto(el, preset) {
    const key = WEATHER_LABELS[preset] ? preset : 'sunny';
    if (el.dataset.weather === key) return;
    el.dataset.weather = key;
    const url = PHOTO_DIR + key + '.webp';
    const img = new Image();
    img.onload = () => { if (el.dataset.weather === key) el.style.backgroundImage = `url("${url}")`; };
    img.src = url;
  }

  function prefetchPhoto(preset) {
    try { new Image().src = PHOTO_DIR + (WEATHER_LABELS[preset] ? preset : 'sunny') + '.webp'; } catch (e) { /* 미리 받기 실패는 무시 */ }
  }

  function setPhoto(preset) {
    if (photo) paintPhoto(photo, preset);
  }

  function showPhoto() {
    if (!photo) {
      if (placeholder) { // 자리 사진이 이미 깔려 있으면 그대로 사진 대체 화면이 된다
        photo = placeholder;
        placeholder = null;
        clearTimeout(placeholderTimer);
        photo.classList.remove('is-placeholder');
      } else {
        photo = document.createElement('div');
        photo.className = 'teacher-meadow-photo';
        photo.setAttribute('aria-hidden', 'true');
        document.body.append(photo);
      }
    }
    setPhoto(lastWeather?.preset || 'sunny');
  }

  /** 장면이 만들어지는 동안 날씨 사진을 자리에 깔고 배경(teacher-meadow-on)을 먼저 켠다 */
  function showPlaceholder() {
    if (!placeholder) {
      placeholder = document.createElement('div');
      placeholder.className = 'teacher-meadow-photo is-placeholder';
      placeholder.setAttribute('aria-hidden', 'true');
      document.body.append(placeholder);
    }
    paintPhoto(placeholder, lastWeather?.preset || 'sunny');
    placeholder.style.setProperty?.('--meadow-day', dayFactor().toFixed(3)); // login-leaf.css 가 이 값으로 밤에 어둡고 차갑게 만든다
    document.body.classList.add('teacher-meadow-on');
  }

  /** 장면(meadow-scene.js sunState)과 같은 기기 시계로 낮 정도(0 밤 ~ 1 낮)를 구한다. 자리 사진이 밤에도 낮 사진으로 보이다 밤 장면으로 바뀌지 않게 한다 */
  function dayFactor(now = new Date()) {
    const h = now.getHours() + now.getMinutes() / 60;
    const elev = 60 * Math.sin(Math.PI * (h - 6) / 12);
    const t = Math.min(Math.max((elev + 6) / 10, 0), 1);
    return t * t * (3 - 2 * t);
  }

  function removePlaceholder() {
    clearTimeout(placeholderTimer);
    placeholderTimer = 0;
    placeholder?.remove();
    placeholder = null;
  }

  function removeWorld() {
    if (landingAbort) landingAbort(); // 연출 도중 걷히면 타이머·리스너를 정리하고 reveal/done을 푼다
    clearInterval(watchTimer);
    clearInterval(panelTimer);
    removeCardGlass();
    if (buildToken) buildToken.cancelled = true; // 만드는 중이면 멈추고 걷어낸다
    buildToken = null;
    worldPromise = null;
    preparedWeather = null;
    if (world) world.dispose();
    canvas?.remove();
    world = null;
    canvas = null;
  }

  /** 유리 가볍게(리퀴드 글래스 Q6): 장면이 가장 낮은 성능 단계면 body에 data-glass-tier="low"를 달아
   *  essay.css가 흐림 층을 줄이게 한다. 그 밖의 단계·배경을 걷을 때는 뗀다 */
  function markGlassTier(tier) {
    const data = document.body && document.body.dataset;
    if (!data) return;
    if (tier === 'low') data.glassTier = 'low';
    else delete data.glassTier;
  }

  /** 대시보드에서 프레임을 보고 성능 단계를 낮추고, 가장 낮은 단계도 버거우면 사진으로 바꾼다 */
  function startWatch() {
    clearInterval(watchTimer);
    slowCount = 0;
    if (forcedTier()) return;
    watchTimer = setInterval(() => {
      if (!world || document.hidden || pref() !== 'on') { slowCount = 0; return; }
      const { fps, tier } = world.info();
      markGlassTier(tier); // 장면이 스스로 단계를 바꿨을 때도 따라간다
      if (!fps) return;
      const limit = tier === 'low' ? 10 : 18;
      slowCount = fps < limit ? slowCount + 1 : 0;
      if (slowCount < 2) return;
      slowCount = 0;
      if (tier !== 'low') { const next = tier === 'high' ? 'medium' : 'low'; world.setTier(next); markGlassTier(next); return; }
      removeWorld();
      wantPhoto = true;
      showPhoto();
    }, WATCH_MS);
  }

  /** 배경을 모두 걷는다 (끄기·고대비·로그인 취소) */
  function teardown() {
    clearInterval(weatherTimer);
    markGlassTier('');
    document.body.classList.remove('teacher-meadow-on');
    removePlace();
    removeWorld();
    photo?.remove();
    photo = null;
    removePlaceholder();
  }

  /** 로그인한 채로 배경을 다시 켤 때 (설정에서 다시 켜기, 고대비 해제): 전환 없이 들판 전체 장면으로 */
  async function startBackground() {
    if (starting || photo || backgroundShown() || !allowed()) return;
    starting = true;
    try {
      showPlaceholder(); // 장면이 됐든 아니든 날씨 사진을 먼저 깔아 대시보드가 처음부터 들판 배경 + 유리 카드 모양이 되게(장면은 그 위로 나타난다)
      const mod = await (preload() || Promise.resolve(null));
      if (!dashboardReady || !allowed() || photo || backgroundShown()) return;
      const w = mod ? await ensureWorld(mod) : null;
      if (!dashboardReady || !allowed() || photo) return; // 만드는 사이 취소·끄기·고대비가 됐다
      wantPhoto = !w;
      w?.setView('wide');
      applyWeather(lastWeather || await (preparedWeather || fetchWeather()), true);
      startWeatherRefresh();
      toBackground({ fade: true });
    } finally { starting = false; }
  }

  /** 장면 캔버스가 이미 대시보드 배경으로 내려와 있는지 */
  function backgroundShown() {
    return !!(world && canvas?.classList.contains('is-background'));
  }

  /** fade: 대시보드를 먼저 띄운 뒤 장면을 만든 경우, 캔버스를 서서히 나타낸다(전체 연출 뒤에는 곧바로 바뀐다) */
  function toBackground({ fade = false } = {}) {
    if (!canvas && !wantPhoto) return;
    dashboardReady = true;
    if (canvas) {
      canvas.classList.remove('is-intro', 'is-preparing');
      canvas.classList.add('is-background');
      if (fade === true) canvas.classList.add('is-fading-in');
      world?.setFpsCap(DASHBOARD_FPS);
      if (pref() === 'still') { world?.setPaused(true); cardGlass?.setReduced?.(true); }
      else world?.setPaused?.(false); // 미리 만들어 멈춰 둔 장면이 연출 없이 배경으로 올 때(움직임 줄이기·숨은 창)
      world?.setGlass?.(true); // 창유리 효과는 배경으로 내릴 때부터 (전환 중에는 끈 채로)
      world?.setPanels?.(panelRects); // B1 유리판 가장자리 굴절 (high 단계에서만 그려진다)
      clearInterval(panelTimer);
      panelTimer = setInterval(() => { // 멈춘 배경의 판 위치(B1)와 결로를 낄 화면인지(B4)를 살핀다
        if (document.hidden) return;
        world?.setCondense?.(condenseOn());
        world?.checkPanels?.();
      }, 200);
      world?.setCondense?.(condenseOn());
      if (placeholder) { // 캔버스가 자리 사진 위로 나타난 뒤 자리 사진을 지운다
        if (fade === true) { clearTimeout(placeholderTimer); placeholderTimer = setTimeout(removePlaceholder, PLACEHOLDER_FADE_MS); }
        else removePlaceholder();
      }
      syncCardGlass();
      startWatch();
    } else {
      showPhoto();
    }
    document.body.classList.add('teacher-meadow-on');
    buildPlace();
  }

  /** 줄기 장면부터 전환을 재생한다. reveal: 대시보드를 보여 줄 때 resolve. done: 전환이 끝날 때 resolve. */
  function play() {
    let resolveReveal, doneResolve, revealed = false, deadline = null;
    const reveal = new Promise((r) => { resolveReveal = r; });
    const done = new Promise((r) => { doneResolve = r; });
    const revealResolve = () => {
      if (revealed) return;
      revealed = true;
      clearTimeout(deadline);
      resolveReveal();
    };
    const handle = { reveal, done, toBackground, skip() {} };
    const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
    // 상한이 지나면 전환이 어디까지 왔든 건너뛰고 대시보드를 보여 준다(장면이 아직 없으면 그냥 보여 준다).
    deadline = setTimeout(() => { if (!revealed) { handle.skip(); revealResolve(); } }, LOGIN_REVEAL_DEADLINE_MS);

    cancelled = false;
    wantPhoto = false;
    const weatherPromise = preparedWeather || (allowed() ? fetchWeather() : Promise.resolve(null));
    preparedWeather = null;
    (async () => {
      const mod = await (preload() || Promise.resolve(null));
      if (cancelled) { revealResolve(); doneResolve(); return; }
      const w = mod ? await ensureWorld(mod) : null;
      if (cancelled) { revealResolve(); doneResolve(); return; } // 만드는 사이 취소됐다
      if (!w) {
        // 3D를 못 쓰면 전환 없이 곧바로 대시보드, 배경은 날씨 사진
        if (allowed()) {
          wantPhoto = true;
          weatherPromise.then((weather) => { if (!cancelled) { applyWeather(weather, true); startWeatherRefresh(); } });
        }
        revealResolve(); doneResolve(); return;
      }
      // 날씨는 잠깐만 기다린다(전환을 늦추지 않게). 늦게 오면 그때 천천히 바뀐다.
      let weatherApplied = false;
      const early = await Promise.race([weatherPromise, new Promise((r) => setTimeout(r, WEATHER_WAIT_MS, undefined))]);
      if (early !== undefined) { applyWeather(early, true); weatherApplied = true; }
      else weatherPromise.then((late) => { if (!weatherApplied) applyWeather(late, false); });
      startWeatherRefresh();
      if (cancelled) { revealResolve(); doneResolve(); return; }
      // 움직임 줄이기, 또는 창이 가려진 상태(장면이 멈춰 있어 전환이 끝나지 않는다)면 곧바로 들판 전체로
      // 상한이 먼저 지나 대시보드가 이미 나왔으면 전환을 시작하지 않고 들판 전체로 둔다.
      // 장면이 대시보드보다 늦게 만들어졌으면(그때는 배경으로 내릴 캔버스가 없었다) 지금 서서히 배경으로 내린다.
      if (revealed && !reduce && !document.hidden) {
        w.setView('wide');
        if (!dashboardReady) toBackground({ fade: true });
        doneResolve();
        return;
      }
      if (reduce || document.hidden) { w.setView('wide'); revealResolve(); doneResolve(); return; }
      canvas.classList.remove('is-preparing');
      canvas.classList.add('is-intro');
      // 한 프레임 그린 뒤 빛 속에서 장면이 떠오르게
      requestAnimationFrame(() => canvas.classList.add('is-visible'));
      if (landingAbort) landingAbort(); // 앞선 연출이 아직 남아 있으면(연출 도중 다시 로그인) 그것부터 정리한다
      const cv = canvas; // 연출 도중 장면이 걷혀 canvas가 null이 되어도 리스너를 뗄 수 있게 잡아 둔다
      const stop = () => { if (world === w) w.skip(); }; // 걷힌 장면의 skip()은 부르지 않는다
      const onKey = (e) => { if (['Escape', 'Enter', ' '].includes(e.key)) { e.preventDefault(); stop(); } };
      const onHide = () => { if (document.hidden) stop(); };
      document.addEventListener('keydown', onKey, true);
      document.addEventListener('visibilitychange', onHide);
      cv.addEventListener('click', stop);
      handle.skip = stop;
      // 장면이 너무 느리게 그려져도 대시보드는 정해진 시간 안에 보여 준다(남은 전환은 건너뛴다).
      const revealLimit = setTimeout(() => { if (world === w) stop(); }, REVEAL_LIMIT_MS);
      const cleanup = () => {
        clearTimeout(revealLimit);
        document.removeEventListener('keydown', onKey, true);
        document.removeEventListener('visibilitychange', onHide);
        cv.removeEventListener('click', stop);
        if (landingAbort === abort) landingAbort = null;
      };
      const abort = () => { cleanup(); revealResolve(); doneResolve(); };
      landingAbort = abort;
      markIntroDay(); // 오늘의 첫 연출을 시작한다(같은 날 두 번째 로그인부터는 연출 없이)
      w.playLanding({
        onReveal: () => { clearTimeout(revealLimit); revealResolve(); },
        onDone: () => { cleanup(); doneResolve(); },
      });
    })();
    return handle;
  }

  /** 로그인 뒤 오류 등으로 전환을 멈출 때: 장면을 걷어낸다 */
  function cancel() {
    cancelled = true;
    dashboardReady = false;
    wantPhoto = false;
    teardown();
  }

  // 고대비를 켜고 끄면 곧바로 배경을 걷거나 다시 켠다 (essay-stage2.js applyViewSettings 가 body class를 바꾼다)
  let contrastOn = document.body?.classList.contains('theme-high-contrast');
  function watchContrast() {
    new MutationObserver(() => {
      const on = document.body.classList.contains('theme-high-contrast');
      if (on === contrastOn) return;
      contrastOn = on;
      if (!dashboardReady) return;
      if (on) teardown(); else startBackground();
    }).observe(document.body, { attributes: true, attributeFilter: ['class'] });
  }
  if (document.body) watchContrast(); else document.addEventListener('DOMContentLoaded', () => { contrastOn = document.body.classList.contains('theme-high-contrast'); watchContrast(); });

  window.TeacherMeadow = {
    preload,
    prepare,
    prepareBackground,
    introDue,
    play,
    cancel,
    /** 이미 로그인된 채로 화면을 열었을 때(새로고침·다시 열기): 전환 없이 배경만 켠다 */
    resume() {
      if (dashboardReady || starting || photo || backgroundShown() || !allowed()) return;
      dashboardReady = true;
      startBackground();
    },
    enabled,
    /** 배경 움직임: 'on'(움직이기) | 'still'(멈춰 두기) | 'off'(끄기). 로그인한 채로 곧바로 반영 */
    setPreference(value) {
      if (!['on', 'still', 'off'].includes(value)) return;
      try { localStorage.setItem(PREF_KEY, value); } catch (e) { /* 저장 못 해도 지금 화면에는 적용 */ }
      if (value === 'off') { teardown(); return; }
      world?.setPaused(value !== 'on');
      cardGlass?.setReduced?.(value !== 'on' || matchMedia('(prefers-reduced-motion: reduce)').matches);
      if (dashboardReady) startBackground();
    },
    preference: pref,
    /** B5: 중요한 일을 마쳤을 때 물결 한 번 (x, y 뷰포트 CSS px, 없으면 마지막으로 누른 자리) */
    ripple,
    get world() { return world; },
    /** 지금 배경: 'scene' | 'photo' | 'none' */
    get mode() { return world ? 'scene' : photo ? 'photo' : 'none'; },
    /** 지금 날씨를 다시 묻고 반영한다 */
    async refreshWeather() { applyWeather(await fetchWeather(), false); },
  };

  // 확인용: 주소에 ?meadow-debug=1 이 있을 때만 연다. 착륙 연출을 그 시각(초)의 한 장면으로 멈춰 보여 준다.
  //   await TeacherMeadow.debugLanding(2.5)   // 장면을 만들고(없으면) 캔버스를 대시보드 위로 올려 2.5초 장면을 그린다 (로그인한 뒤여도 된다)
  //   await TeacherMeadow.debugLanding(null)  // 원래 화면(대시보드 뒤 배경 또는 보이지 않는 준비 상태)으로 돌아온다
  function debugEnabled() {
    try { return new URLSearchParams(location.search).get('meadow-debug') === '1'; } catch (e) { return false; }
  }
  if (debugEnabled()) {
    window.TeacherMeadow.debugLanding = async function debugLanding(seconds) {
      if (seconds === null || seconds === undefined) {
        world?.debugLanding?.(null);
        if (canvas) {
          canvas.style.transition = '';
          canvas.classList.remove('is-intro', 'is-visible');
          canvas.classList.add(dashboardReady ? 'is-background' : 'is-preparing');
        }
        return true;
      }
      const mod = await (preload() || Promise.resolve(null));
      const w = mod ? await ensureWorld(mod) : null;
      if (!w || !canvas || typeof w.debugLanding !== 'function') return false;
      canvas.style.transition = 'none'; // 서서히 나타나지 않고 바로 그 장면이 보이게
      canvas.classList.remove('is-preparing', 'is-background', 'is-fading-in');
      canvas.classList.add('is-intro', 'is-visible');
      w.debugLanding(Number(seconds));
      await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      return true;
    };
  }
})();
