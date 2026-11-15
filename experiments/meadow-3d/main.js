import { createMeadowScene, createCardGlass, WEATHER, WEATHER_KEYS, TIER_KEYS } from './meadow-scene.js';

// 사용자 사진(저장소 밖): D:\ThinkGrow-Work 를 웹 루트로 띄우면 보인다. 없으면 비교·대체 화면만 빈다.
const PHOTO_BASE = '../../../design-drafts/login-leaf/weather-photos/';
const TIER_LABEL = { auto: '자동', high: '높음', medium: '보통', low: '낮음' };

const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
let weather = WEATHER[params.get('w')] ? params.get('w') : 'sunny';
let world = null;

function photoUrl(key) { return PHOTO_BASE + WEATHER[key].photo + '.jpg'; }

try {
  world = createMeadowScene($('scene'), {
    weather,
    tier: params.get('tier') || 'auto',
    onStats: (s) => {
      const g = s.glass;
      $('stat').textContent = `${s.fps.toFixed(0)} fps · 단계 ${TIER_LABEL[s.tier]}${s.autoTier ? '(재는 중)' : ''} · 그리기 ${s.calls}회 · 삼각형 ${(s.triangles / 1000).toFixed(0)}k · 유리 ${g.mode}${g.mode === 'off' ? '' : ` ${g.drops}방울 ${g.flakes}송이 ${g.active ? '합성' : '건너뜀'} ${g.ms.toFixed(2)}ms`}`;
      if ($('hour-now').checked) { $('hour').value = s.hour.toFixed(2); showHour(s.hour); }
    },
  });
} catch (e) {
  showFallback(true);
}

// 날씨 단추
for (const key of WEATHER_KEYS) {
  const b = document.createElement('button');
  b.type = 'button'; b.textContent = WEATHER[key].label; b.dataset.w = key;
  b.setAttribute('aria-pressed', String(key === weather));
  b.onclick = () => setWeather(key);
  $('weather').append(b);
}
function setWeather(key) {
  weather = key;
  world?.setWeather(key);
  cardGlass?.setWeather(key);
  for (const b of $('weather').children) b.setAttribute('aria-pressed', String(b.dataset.w === key));
  $('photo').src = photoUrl(key);
  if (!$('fallback').hidden) $('fallback').style.backgroundImage = `url("${photoUrl(key)}")`;
  const u = new URL(location.href); u.searchParams.set('w', key); history.replaceState(null, '', u);
}

// 시각
function showHour(h) {
  const hh = Math.floor(h) % 24, mm = Math.round((h - Math.floor(h)) * 60);
  $('hour-out').textContent = `${String(hh).padStart(2, '0')}:${String(mm % 60).padStart(2, '0')}`;
}
$('hour').oninput = () => {
  $('hour-now').checked = false;
  const h = Number($('hour').value);
  world?.setHour(h); showHour(h);
};
$('hour-now').onchange = () => { if ($('hour-now').checked) world?.setHour(null); else world?.setHour(Number($('hour').value)); };
if (params.has('h')) { $('hour-now').checked = false; $('hour').value = params.get('h'); world?.setHour(Number(params.get('h'))); showHour(Number(params.get('h'))); }

// 카메라
$('play').onclick = () => {
  $('dash').hidden = true;
  $('bloom').classList.remove('on'); void $('bloom').offsetWidth; $('bloom').classList.add('on');
  world?.playLanding({ onReveal: () => { if ($('dash-on').checked) { $('dash').hidden = false; } } });
};
document.querySelectorAll('[data-view]').forEach((b) => { b.onclick = () => world?.setView(b.dataset.view); });
if (params.get('view')) world?.setView(params.get('view'));

// 성능 단계
for (const t of ['auto', ...TIER_KEYS]) {
  const b = document.createElement('button');
  b.type = 'button'; b.textContent = TIER_LABEL[t]; b.dataset.t = t;
  b.setAttribute('aria-pressed', String(t === (params.get('tier') || 'auto')));
  b.onclick = () => { world?.setTier(t); for (const x of $('tiers').children) x.setAttribute('aria-pressed', String(x === b)); };
  $('tiers').append(b);
}

$('dash-mode').onchange = () => world?.setFpsCap($('dash-mode').checked ? 30 : 0);
$('motion-off').onchange = () => { world?.setPaused($('motion-off').checked); cardGlass?.setReduced($('motion-off').checked); };
$('glass-on').onchange = () => world?.setGlass($('glass-on').checked);
world?.setGlass($('glass-on').checked);

// "대시보드 글자 얹어보기"를 켜면 가짜 카드 2개 위에 카드 방울(createCardGlass)을 붙인다
let cardGlass = null;
function cardRects() {
  return ['fake-card-1', 'fake-card-2'].map((id, i) => { const b = $(id).getBoundingClientRect(); return { key: i, x: b.left, y: b.top, w: b.width, h: b.height, r: 24 }; });
}
function syncCards() {
  const on = $('dash-on').checked;
  $('fake-card-1').hidden = $('fake-card-2').hidden = $('card-glass').hidden = !on;
  if (on && !cardGlass) {
    cardGlass = createCardGlass($('card-glass'), { getRects: cardRects, reduced: $('motion-off').checked });
    cardGlass.setWeather(weather);
  }
  cardGlass?.setRunning(on);
}
window.cardGlass = () => cardGlass;
$('dash-on').onchange = () => { $('dash').hidden = !$('dash-on').checked; $('shade').hidden = !$('dash-on').checked; syncCards(); };
$('fallback-on').onchange = () => showFallback($('fallback-on').checked);
$('photo-mix').oninput = () => {
  const v = Number($('photo-mix').value);
  $('photo-out').textContent = v + '%';
  $('photo').hidden = v === 0;
  $('photo').style.opacity = v / 100;
};
$('collapse').onclick = () => {
  const open = $('panel-body').hidden;
  $('panel-body').hidden = !open;
  $('collapse').setAttribute('aria-expanded', String(open));
  $('collapse').textContent = open ? '접기' : '펴기';
};

function showFallback(on) {
  $('fallback').hidden = !on;
  $('scene').style.visibility = on ? 'hidden' : '';
  if (on) $('fallback').style.backgroundImage = `url("${photoUrl(weather)}")`;
  world?.setPaused(on || $('motion-off').checked);
}

$('photo').src = photoUrl(weather);
if (params.get('dash') === '1') { $('dash-on').checked = true; $('dash').hidden = false; $('shade').hidden = false; syncCards(); }
if (params.get('panel') === '0') $('collapse').click();
window.meadow = world; // 확인용
