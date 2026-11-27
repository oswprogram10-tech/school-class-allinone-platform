'use strict';
// LOADFEEL: loading indicators and no old-UI flash on the teacher dashboard, the game console and the marketplace.
// Controlled VM checks with fakes only: no browser, WebGL, network, account or deployment is involved.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');
const read = (...parts) => fs.readFileSync(path.join(root, ...parts), 'utf8').replace(/\r\n/g, '\n');
const spinnerCss = read('학생용_프로그램', 'loading-spinner.css');
const teacherHtml = read('교사용_프로그램', 'essay.html');
const consoleHtml = read('cloud', 'site', 'cloud-games.html');
const marketHtml = read('cloud', 'site', 'marketplace.html');
const essayJs = read('학생용_프로그램', 'essay.js');
const meadowSource = read('학생용_프로그램', 'teacher-meadow.js');
const hallSource = read('cloud', 'site', 'games-hall.js');
const marketJs = read('cloud', 'site', 'marketplace.js');
const marketCss = read('cloud', 'site', 'marketplace.css');

const SPINNER_LINK = '<link rel="stylesheet" href="/학생용_프로그램/loading-spinner.css">';

/* ------------------------------------------------------------------ shared stylesheet and links */
test('loading-spinner.css: ring spinner, wrappers, reduced motion pulse, no fixed colors', () => {
  assert.match(spinnerCss, /\.tg-spinner\s*\{/);
  assert.match(spinnerCss, /--tg-spinner-size:\s*28px/);
  assert.match(spinnerCss, /animation:\s*tg-spinner-turn 0\.9s linear infinite/);
  assert.match(spinnerCss, /\.tg-loading\s*\{/);
  assert.match(spinnerCss, /\.tg-loading--screen\s*\{[^}]*position:\s*fixed[^}]*inset:\s*0/);
  assert.match(spinnerCss, /\.tg-loading--inline/);
  const reduced = spinnerCss.match(/@media \(prefers-reduced-motion: reduce\)\s*\{[^@]*?\}\s*\}/);
  assert.ok(reduced, 'a prefers-reduced-motion rule exists');
  assert.match(reduced[0], /tg-spinner-pulse 2s/);
  assert.doesNotMatch(reduced[0], /rotate|tg-spinner-turn/);
  assert.match(spinnerCss, /currentColor/);
  assert.doesNotMatch(spinnerCss, /rgba?\(|#[0-9a-fA-F]{3,8}\b/, 'no fixed rgb()/rgba()/#hex colors');
});

test('the three pages link loading-spinner.css', () => {
  for (const [name, html] of [['teacher essay.html', teacherHtml], ['cloud-games.html', consoleHtml], ['marketplace.html', marketHtml]]) {
    assert.ok(html.includes(SPINNER_LINK), name + ' links the shared spinner stylesheet');
  }
});

test('the spinner stylesheet is inside the folders the LAN server, release bundle and Hosting copy as a whole', () => {
  assert.ok(fs.existsSync(path.join(root, '학생용_프로그램', 'loading-spinner.css')));
  const release = read('scripts', 'build_release.py');
  assert.match(release, /ROOT_DIRS = \{[^}]*"학생용_프로그램"/);
  const prepare = read('scripts', 'firebase_prepare.py');
  assert.match(prepare, /for folder in \("교사용_프로그램", "학생용_프로그램"\)/);
});

/* ------------------------------------------------------------------ teacher dashboard */
test('teacher essay.html: #auth-boot has an aria-hidden spinner and keeps its sentence', () => {
  const boot = teacherHtml.match(/<div id="auth-boot"[\s\S]*?<\/div>/);
  assert.ok(boot);
  assert.match(boot[0], /role="status" aria-live="polite"/);
  assert.match(boot[0], /<span class="tg-spinner[^"]*" aria-hidden="true"><\/span>/);
  assert.match(boot[0], /교사 배움터를 준비하고 있습니다\./);
});

test('essay.js asks TeacherMeadow.prepareBackground() after the session check and before start()', () => {
  const at = essayJs.indexOf("api('session').then(async r=>{");
  assert.ok(at > 0);
  const line = essayJs.slice(at, essayJs.indexOf('\n', at));
  const prepare = line.indexOf('TeacherMeadow.prepareBackground?.()');
  const start = line.indexOf('await start()');
  assert.ok(prepare > 0 && start > prepare, 'prepareBackground comes before start()');
  assert.match(line, /r\?\.role==='teacher'/);
  // the first-login intro flow is unchanged
  assert.match(essayJs, /TeacherMeadow\.prepare\?\.\(\);const intro=playTeacherLoginSuccess/);
});

const source = meadowSource.replace('import(SCENE_URL)', 'importScene(SCENE_URL)');
assert.equal(source.split('importScene(SCENE_URL)').length, 2);

function classList() {
  const names = new Set();
  return { add: (...v) => v.forEach(n => names.add(n)), remove: (...v) => v.forEach(n => names.delete(n)), contains: n => names.has(n), toggle: n => (names.has(n) ? names.delete(n) : names.add(n)), list: () => [...names] };
}
function element(tag) {
  const list = classList(); // className and classList stay in step, like a real element
  return {
    tagName: tag, classList: list, style: { props: {}, setProperty(k, v) { this.props[k] = v; } }, children: [], dataset: {}, removed: false,
    get className() { return list.list().join(' '); }, set className(v) { String(v).split(/\s+/).filter(Boolean).forEach(n => list.add(n)); },
    setAttribute() {}, addEventListener() {}, removeEventListener() {}, remove() { this.removed = true; }, append(...c) { this.children.push(...c); },
    getContext: () => (tag === 'canvas' ? {} : null),
  };
}
// the weather-place button builds real DOM when the scene goes to the background; any property of this stand-in is another stand-in
const stub = () => new Proxy(function () {}, { get: (t, k) => (k === 'classList' ? classList() : k === 'style' ? {} : k === 'textContent' || k === 'value' ? '' : stub()), apply: () => stub(), set: () => true });

async function loadMeadow({ scene, store = {}, asyncScene = true, now } = {}) {
  const timers = [];
  const world = {
    disposed: 0, paused: [], weather: [],
    setWeather(p) { this.weather.push(p); }, setView() {}, setFpsCap() {}, setPaused(p) { this.paused.push(p); }, setTier() {}, setGlass() {}, dispose() { this.disposed++; }, info: () => ({ fps: 60, tier: 'high' }),
  };
  const body = element('body');
  const calls = { scenes: 0, imports: 0 };
  const images = [];
  const createMeadowScene = scene ? (c, o) => { calls.scenes++; return scene(c, o, world); } : (asyncScene ? async () => { calls.scenes++; return world; } : () => { calls.scenes++; return world; });
  const makeEl = tag => Object.assign(element(tag), { querySelector: () => stub() });
  const context = {
    importScene: async () => { calls.imports++; return { createMeadowScene }; },
    console: { log() {}, warn() {}, error() {} }, URLSearchParams, Promise, Math, JSON, Date: now ? class extends Date { constructor(...a) { super(...(a.length ? a : [now])); } } : Date,
    Image: class { set src(v) { images.push(v); } },
    document: { hidden: false, body, createElement: makeEl, addEventListener() {}, removeEventListener() {}, querySelector: () => null, querySelectorAll: () => [] },
    localStorage: { getItem: k => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); }, removeItem: k => { delete store[k]; } },
    location: { search: '' },
    matchMedia: () => ({ matches: false, addEventListener() {} }),
    fetch: async () => ({ ok: false }),
    requestAnimationFrame: fn => fn(),
    setTimeout: (fn, ms, ...args) => { const t = { fn, ms, args, done: false }; timers.push(t); return t; },
    clearTimeout: t => { if (t) t.done = true; },
    setInterval: () => 0, clearInterval() {},
    MutationObserver: class { observe() {} disconnect() {} },
    innerWidth: 1280, innerHeight: 720,
  };
  context.window = context;
  vm.runInNewContext(source, context, { filename: 'teacher-meadow.js' });
  const run = ms => { for (const t of timers.filter(t => !t.done && t.ms <= ms)) { t.done = true; t.fn(...t.args); } };
  const placeholders = () => body.children.filter(c => c.classList.contains('is-placeholder'));
  const canvas = () => body.children.find(c => c.tagName === 'canvas');
  return { meadow: context.TeacherMeadow, world, calls, body, run, placeholders, canvas, images };
}
const settle = async () => { for (let i = 0; i < 20; i++) await new Promise(r => setImmediate(r)); };

test('teacher-meadow.js exports prepareBackground', async () => {
  const { meadow } = await loadMeadow();
  assert.equal(typeof meadow.prepareBackground, 'function');
});

test('prepareBackground() then resume(): placeholder first, scene fades in over it, placeholder removed after the fade', async () => {
  const { meadow, calls, body, placeholders, canvas, world, run, images } = await loadMeadow();
  meadow.prepareBackground();
  assert.ok(images.some(s => /sunny\.webp$/.test(s)), 'the sunny photo is prefetched');
  await settle();
  assert.equal(calls.scenes, 1, 'the scene is made while the dashboard data loads');
  assert.ok(canvas().classList.contains('is-preparing'), 'hidden canvas while preparing');
  assert.deepEqual(world.paused, [true]);
  assert.equal(body.classList.contains('teacher-meadow-on'), false, 'the dashboard is not touched before resume()');
  meadow.resume();
  await settle();
  assert.equal(calls.scenes, 1, 'resume() reuses the prepared scene');
  assert.equal(placeholders().length, 1, 'the placeholder is laid first even when the scene is ready');
  assert.ok(body.classList.contains('teacher-meadow-on'));
  assert.ok(canvas().classList.contains('is-background'));
  assert.ok(canvas().classList.contains('is-fading-in'));
  assert.equal(placeholders()[0].removed, false);
  run(700);
  assert.equal(placeholders()[0].removed, true, 'removed after the fade timer');
  assert.equal(canvas().classList.contains('is-preparing'), false);
  assert.equal(meadow.mode, 'scene');
});

test('resume() before the scene is ready: placeholder photo and teacher-meadow-on at once, then the canvas fades in and the placeholder goes', async () => {
  let release;
  const { meadow, body, placeholders, canvas, world, run } = await loadMeadow({ scene: (c, o, w) => new Promise(r => { release = () => r(w); }) });
  meadow.resume();
  assert.ok(body.classList.contains('teacher-meadow-on'), 'the first frame already has the meadow background class');
  assert.equal(placeholders().length, 1, 'a weather photo is laid down at once');
  assert.match(placeholders()[0].className, /teacher-meadow-photo is-placeholder/);
  assert.equal(meadow.mode, 'none', 'a placeholder is not the photo fallback mode');
  await settle();
  assert.equal(placeholders().length, 1, 'still waiting for the scene');
  release();
  await settle();
  assert.ok(canvas().classList.contains('is-background'));
  assert.ok(canvas().classList.contains('is-fading-in'), 'the canvas fades in over the placeholder');
  assert.equal(placeholders()[0].removed, false, 'the placeholder stays until the fade is over');
  run(700);
  assert.equal(placeholders()[0].removed, true, 'then the placeholder is removed');
  assert.equal(meadow.mode, 'scene');
  assert.equal(world.disposed, 0);
});

test('placeholder follows the device clock like the scene: night is dark, noon is full day', async () => {
  const at = async (h, m = 0) => {
    const RealDate = Date;
    const { meadow, placeholders } = await loadMeadow({ scene: () => new Promise(() => {}), now: new RealDate(2026, 10, 27, h, m).getTime() });
    meadow.resume();
    await settle();
    return Number(placeholders()[0].style.props['--meadow-day']);
  };
  assert.ok((await at(21)) < 0.01, '21:00 is dark');
  assert.equal(await at(12), 1, '12:00 is full day');
  const dawn = await at(6, 0);
  assert.ok(dawn > 0 && dawn < 1, 'twilight is in between');
  assert.match(read('학생용_프로그램', 'login-leaf.css'), /\.teacher-meadow-photo\.is-placeholder \{[^}]*filter: brightness\(calc\(0\.28 \+ 0\.72 \* var\(--meadow-day\)\)\)/);
});

test('resume() when the scene cannot be made: the placeholder becomes the photo fallback', async () => {
  const { meadow, body, placeholders, run } = await loadMeadow({ scene: () => { throw new Error('webgl-unavailable'); } });
  meadow.resume();
  await settle();
  const el = placeholders()[0];
  assert.equal(el, undefined, 'it no longer carries the placeholder class');
  const photo = body.children.find(c => /teacher-meadow-photo/.test(c.className));
  assert.ok(photo && !photo.removed);
  assert.equal(/is-placeholder/.test(photo.className), false);
  assert.ok(body.classList.contains('teacher-meadow-on'));
  assert.equal(meadow.mode, 'photo');
  run(5000);
  assert.equal(photo.removed, false, 'the photo stays as the fallback screen');
});

test('cancel() and preference off remove the placeholder and the body class', async () => {
  for (const how of ['cancel', 'off']) {
    const { meadow, body, placeholders } = await loadMeadow({ scene: () => new Promise(() => {}) });
    meadow.resume();
    await settle();
    const el = placeholders()[0];
    assert.ok(el && !el.removed);
    if (how === 'cancel') meadow.cancel(); else meadow.setPreference('off');
    assert.equal(el.removed, true, how);
    assert.equal(body.classList.contains('teacher-meadow-on'), false, how);
  }
});

test('prepareBackground() does nothing when the background is off', async () => {
  const { meadow, calls } = await loadMeadow({ store: { 'thinkgrow-meadow': 'off' } });
  meadow.prepareBackground();
  await settle();
  assert.equal(calls.scenes, 0);
  assert.equal(calls.imports, 0);
});

/* ------------------------------------------------------------------ game console */
test('cloud-games.html: the loading screen is plain HTML, visible from the first paint, black like the hall', () => {
  assert.ok(consoleHtml.includes(SPINNER_LINK));
  const at = consoleHtml.indexOf('id="console-loading"');
  assert.ok(at > 0 && at < consoleHtml.indexOf('<main'), 'the loading screen is before the page content');
  const tag = consoleHtml.slice(consoleHtml.lastIndexOf('<div', at), consoleHtml.indexOf('</div>', at));
  assert.match(tag, /class="tg-loading tg-loading--screen"/);
  assert.match(tag, /role="status" aria-live="polite"/);
  assert.doesNotMatch(tag.slice(0, tag.indexOf('>')), /hidden/, 'visible from the start');
  assert.match(tag, /<span class="tg-spinner" aria-hidden="true"><\/span>/);
  assert.match(tag, /게임 관제실을 여는 중입니다/);
  const css = read('cloud', 'site', 'cloud-games.css');
  assert.match(css, /#console-loading\s*\{[^}]*--tg-loading-bg:\s*var\(--hall-black\)/);
  assert.match(css, /#console-loading\s*\{[^}]*animation:\s*console-loading-expire/, 'a CSS-only expiry keeps it from blocking the page if the script never runs');
  assert.match(consoleHtml, /id="hall-loading"[^>]*class="[^"]*tg-loading--inline|class="[^"]*tg-loading--inline[^"]*"[^>]*id="hall-loading"/);
  assert.match(consoleHtml, /복도를 준비하는 중입니다/);
});

test('games-hall.js boot(): starts import(games-corridor.js) before ops.whenReady()', () => {
  const boot = hallSource.slice(hallSource.indexOf('async function boot()'));
  const imp = boot.indexOf("import('/games-corridor.js')");
  assert.ok(imp > 0);
  assert.ok(imp < boot.indexOf('ops.whenReady()'), 'the prefetch is armed before waiting');
  assert.match(boot, /document\.readyState === 'loading'\) document\.addEventListener\('DOMContentLoaded', schedulePrefetch/);
  assert.match(boot, /setTimeout\(startPrefetch, 0\)/);
  assert.match(boot, /loadScene: \(\) => corridorImport \|\| \(corridorImport = import\('\/games-corridor\.js'\)\)/);
});

const hallVmSource = hallSource.split("import('/games-corridor.js')").join('importCorridor()');

function hallEl(id, registry) {
  const el = {
    id, hidden: false, dataset: {}, style: { setProperty() {}, removeProperty() {} }, classList: classList(), children: [], textContent: '', className: '', value: '',
    append() {}, replaceChildren() {}, addEventListener() {}, removeEventListener() {}, setAttribute() {}, removeAttribute() {},
    querySelectorAll: () => [], querySelector: () => null, contains: () => false, focus() {}, getBoundingClientRect: () => ({ top: 0 }),
    clientHeight: 800, offsetParent: {}, parentNode: null,
    remove() { this.removed = true; registry.delete(id); },
  };
  return el;
}

/* Runs games-hall.js in a fake page. options: ops (null = no CloudGamesOps), tab ('operation' = hall), mountCorridor. */
function loadHall({ hasOps = true, tab = 'operation', mountCorridor, corridorNever = false } = {}) {
  const log = [];
  const timers = [];
  const registry = new Map();
  const get = id => {
    if (id === 'console-loading') return registry.get(id) || null;
    if (!registry.has(id)) registry.set(id, hallEl(id, registry));
    return registry.get(id);
  };
  registry.set('console-loading', hallEl('console-loading', registry));
  const loading = registry.get('console-loading');
  const body = hallEl('body', registry);
  body.classList = {
    ...classList(),
    add: (...v) => { v.forEach(n => body._names.add(n)); },
    remove: (...v) => { v.forEach(n => { if (n === 'hall-pending' && body._names.has(n)) log.push('pending-removed'); body._names.delete(n); }); },
    contains: n => body._names.has(n), toggle: (n, on) => { if (on) body._names.add(n); else body._names.delete(n); },
  };
  body._names = new Set();
  const origRemove = loading.remove;
  loading.remove = function () { log.push('loading-removed'); origRemove.call(this); };
  const gate = {};
  gate.ready = new Promise(r => { gate.resolve = r; });
  const snapshot = { classId: 'class-1', total: 2, games: [{ id: 'a', title: 'A' }, { id: 'b', title: 'B' }] };
  const ops = hasOps ? {
    snapshot: () => snapshot, subscribe() {}, guard: fn => fn(), whenReady: () => { log.push('whenReady'); return gate.ready; },
  } : undefined;
  const corridor = {
    placeOrder: games => games.map((g, i) => i),
    mountCorridor: mountCorridor || (async () => ({ destroy() {}, setProgress() {}, pause() {}, resume() {}, setRooms() {}, setTotal() {}, replayIntro() {} })),
  };
  const context = {
    importCorridor: () => { log.push('import'); return corridorNever ? new Promise(() => {}) : Promise.resolve(corridor); },
    console: { log() {}, warn() {} }, Promise, Math, JSON, Date, Set, Map, Number, String, Array, Object,
    navigator: { deviceMemory: 8, hardwareConcurrency: 8 },
    document: {
      hidden: false, body, documentElement: hallEl('html', registry), getElementById: get, createElement: tag => hallEl(tag, new Map()),
      addEventListener() {}, removeEventListener() {}, querySelector: () => null, querySelectorAll: () => [], createTextNode: t => ({ text: t }), activeElement: null,
    },
    getComputedStyle: () => ({ getPropertyValue: () => '', fontFamily: 'sans-serif' }),
    matchMedia: () => ({ matches: false, addEventListener() {} }),
    requestAnimationFrame: fn => fn(), scrollTo() {}, addEventListener() {}, innerHeight: 800, scrollY: 0,
    setTimeout: (fn, ms, ...args) => { const t = { fn, ms, args, done: false }; timers.push(t); return t; },
    clearTimeout: t => { if (t) t.done = true; },
    setInterval: () => 0, clearInterval() {},
    MutationObserver: class { observe() {} },
    Image: class {},
  };
  context.window = context;
  context.GameConsoleUI = { current: () => tab, activate() {}, listMode: () => false };
  if (ops) context.CloudGamesOps = ops;
  vm.runInNewContext(hallVmSource, context, { filename: 'games-hall.js' });
  const run = ms => { for (const t of timers.filter(t => !t.done && t.ms <= ms)) { t.done = true; t.fn(...t.args); } };
  return { log, loading, body, gate, run, get: id => registry.get(id), context, timers };
}

test('game console: the loading screen and hall-pending go only after hall.enter() has drawn the corridor menu', async () => {
  const page = loadHall();
  assert.deepEqual(page.log, ['whenReady'], 'the corridor prefetch waits one task after parsing');
  page.run(0);
  assert.deepEqual(page.log, ['whenReady', 'import'], 'the corridor code is requested while the teacher check is still pending');
  assert.equal(page.loading.removed, undefined, 'still showing while the data loads');
  assert.ok(page.body.classList.contains('hall-pending'));
  page.gate.resolve(true);
  await settle();
  assert.equal(page.loading.removed, true);
  assert.equal(page.body.classList.contains('hall-pending'), false);
  const order = page.log;
  assert.ok(order.indexOf('loading-removed') > order.indexOf('whenReady'));
  assert.ok(page.context.GameHall, 'the hall was created');
  assert.equal(page.context.GameHall.view, 'corridor', 'the corridor menu was drawn before the loading screen went');
  assert.equal(page.body.dataset.hallView, 'corridor');
});

test('game console: the hall stage shows its own spinner until the corridor canvas is mounted', async () => {
  let release;
  const page = loadHall({ mountCorridor: () => new Promise(r => { release = () => r({ destroy() {}, setProgress() {}, pause() {}, resume() {}, setRooms() {}, setTotal() {}, replayIntro() {} }); }) });
  page.gate.resolve(true);
  await settle();
  assert.equal(page.get('hall-loading').hidden, false, 'menu is up, canvas not yet');
  assert.equal(page.loading.removed, true, 'the full-screen loading screen is already gone');
  release();
  await settle();
  assert.equal(page.get('hall-loading').hidden, true);
});

test('game console: loading screen is removed on the early-return, not-ok, other-tab and timeout paths', async () => {
  const noOps = loadHall({ hasOps: false });
  assert.equal(noOps.loading.removed, true, 'no CloudGamesOps: the early return still ends the loading screen');

  const notOk = loadHall();
  notOk.gate.resolve(false);
  await settle();
  assert.equal(notOk.loading.removed, true);
  assert.equal(notOk.body.classList.contains('hall-pending'), false);
  assert.equal(notOk.context.GameHall, undefined, 'no hall when the console cannot be used');

  const contrast = loadHall();
  contrast.body.classList.add('theme-high-contrast'); // set after boot() but before the prefetch task, like a DOMContentLoaded handler
  contrast.run(0);
  assert.equal(contrast.log.includes('import'), false, 'a fallback reason found at that moment skips the prefetch');

  const other = loadHall({ tab: 'explore' });
  other.run(0);
  assert.equal(other.body.classList.contains('hall-pending'), false, 'not started on the hall');
  assert.equal(other.log.includes('import'), false, 'no corridor preload for another tab');
  other.gate.resolve(true);
  await settle();
  assert.equal(other.loading.removed, true, 'the tab is drawn: no waiting for the hall');

  const slow = loadHall();
  slow.run(25000); // whenReady never answers: the 25 s wait ends
  await settle();
  assert.equal(slow.loading.removed, true);
});

test('game console: the safety limit removes the loading screen even if the corridor code never arrives', async () => {
  const page = loadHall({ corridorNever: true });
  page.gate.resolve(true);
  await settle();
  assert.equal(page.loading.removed, undefined, 'enter() is still waiting for the corridor code');
  const limit = page.timers.find(t => !t.done && t.ms === 30000);
  assert.ok(limit, 'a 30 s safety timer is armed from the start');
  page.run(30000);
  assert.equal(page.loading.removed, true);
  assert.equal(page.body.classList.contains('hall-pending'), false);
});

/* ------------------------------------------------------------------ marketplace */
test('marketplace.html: a static loading block sits in the results area from the first paint', () => {
  assert.ok(marketHtml.includes(SPINNER_LINK));
  const at = marketHtml.indexOf('id="market-loading"');
  assert.ok(at > 0);
  assert.ok(at < marketHtml.indexOf('id="row-view"'));
  const tag = marketHtml.slice(marketHtml.lastIndexOf('<div', at), marketHtml.indexOf('</div>', at));
  assert.match(tag, /tg-loading--inline/);
  assert.match(tag, /role="status" aria-live="polite"/);
  assert.match(tag, /aria-hidden="true"/);
  assert.match(tag, /자료를 불러오는 중입니다/);
  assert.match(marketJs, /function showView\(view\) \{\n\s*\$\('market-loading'\)\?\.remove\(\);/);
  assert.match(marketCss, /\.mk-skeleton\s*\{[^}]*animation: mk-pulse/);
  assert.match(marketJs, /hold\.className = 'mk-skeleton'; hold\.setAttribute\('aria-hidden', 'true'\)/);
});

function between(text, from, to) {
  const start = text.indexOf(from);
  assert.ok(start >= 0, from);
  const end = text.indexOf(to, start);
  assert.ok(end > start, to);
  return text.slice(start, end + to.length);
}
const fillRowSource = between(marketJs, 'function fillRow(row) {', '\n}\n');
const searchRowsSource = between(marketJs, 'async function searchRows() {', '\n}\n');

function rowSection() {
  const track = { removed: [], removeAttribute(name) { this.removed.push(name); }, replaceChildren() { this.filled = true; } };
  return { hidden: false, track, querySelector: () => track };
}

test('fillRow: an empty row keeps its placeholders until the row is done', () => {
  const fillRow = new Function('setupRoving', 'updateRowNav', 'card', fillRowSource + '\nreturn fillRow;')(() => {}, () => {}, () => ({}));
  const early = { items: [], done: false, section: rowSection() };
  fillRow(early);
  assert.equal(early.section.hidden, false, 'not hidden while rows are still loading');
  assert.deepEqual(early.section.track.removed, [], 'still busy: the placeholders stay');
  const late = { items: [], done: true, section: rowSection() };
  fillRow(late);
  assert.equal(late.section.hidden, true);
  const filled = { items: [{ id: 1 }], done: false, section: rowSection() };
  fillRow(filled);
  assert.equal(filled.section.hidden, false);
  assert.equal(filled.section.track.filled, true);
  assert.deepEqual(filled.section.track.removed, ['aria-busy']);
});

test('searchRows: failed and empty rows are hidden once, only after all four rows are done', async () => {
  const fillRow = new Function('setupRoving', 'updateRowNav', 'card', fillRowSource + '\nreturn fillRow;')(() => {}, () => {}, () => ({}));
  const state = { items: [], nextCursor: null, rows: [] };
  const statusLine = { classList: { remove() {}, toggle() {} }, textContent: '' };
  const pending = {};
  const call = path => new Promise((resolve, reject) => { pending[new URLSearchParams(path.split('?')[1]).get('type')] = { resolve, reject }; });
  const shells = {};
  const rowShell = kind => (shells[kind] = rowSection());
  const rowView = { replaceChildren() {} };
  const hiddenLog = [];
  const make = new Function('deps', `
    const { state, clearViews, showView, moreButton, popularNote, setLoadingStatus, statusLine, ROW_KINDS, rowShell, rowView, call, fillRow, showRowsEmpty, popup, URLSearchParams } = deps;
    let searchToken = 0;
    ${searchRowsSource}
    return searchRows;`);
  const searchRows = make({
    state, clearViews() {}, showView() {}, moreButton: {}, popularNote: {}, setLoadingStatus() { hiddenLog.push('loading-status'); }, statusLine,
    ROW_KINDS: [['problem', 'P'], ['game', 'G'], ['class_material', 'C'], ['game_content', 'GC']], rowShell, rowView, call, fillRow,
    showRowsEmpty() {}, popup() {}, URLSearchParams,
  });
  const done = searchRows();
  await settle();
  assert.deepEqual(Object.keys(pending).sort(), ['class_material', 'game', 'game_content', 'problem']);
  assert.ok(hiddenLog.includes('loading-status'), 'the status line shows the loading state');
  pending.problem.resolve({ items: [{ id: 'p1' }] });
  pending.game.reject(new Error('boom'));
  pending.class_material.resolve({ items: [] });
  await settle();
  for (const kind of ['problem', 'game', 'class_material', 'game_content']) assert.equal(shells[kind].hidden, false, kind + ' is not hidden while the last row is pending');
  assert.equal(shells.problem.track.filled, true, 'a row that has items is drawn as it arrives');
  pending.game_content.resolve({ items: [{ id: 'g1' }] });
  await done;
  assert.equal(shells.problem.hidden, false);
  assert.equal(shells.game_content.hidden, false);
  assert.equal(shells.game.hidden, true, 'the failed row is hidden after all four are done');
  assert.equal(shells.class_material.hidden, true, 'the empty row is hidden after all four are done');
});

test('searchRows: the final pass does not rebuild rows that are already filled', async () => {
  const fillRow = new Function('setupRoving', 'updateRowNav', 'card', fillRowSource + '\nreturn fillRow;')(() => {}, () => {}, () => ({}));
  let fills = 0;
  const countingFill = row => { if (row.items.length) fills += 1; return fillRow(row); };
  const shells = {}, pending = {};
  const call = path => new Promise(resolve => { pending[new URLSearchParams(path.split('?')[1]).get('type')] = resolve; });
  const make = new Function('deps', `
    const { state, clearViews, showView, moreButton, popularNote, setLoadingStatus, statusLine, ROW_KINDS, rowShell, rowView, call, fillRow, showRowsEmpty, popup, URLSearchParams } = deps;
    let searchToken = 0;
    ${searchRowsSource}
    return searchRows;`);
  const searchRows = make({
    state: { items: [], rows: [] }, clearViews() {}, showView() {}, moreButton: {}, popularNote: {}, setLoadingStatus() {}, statusLine: { classList: { remove() {} } },
    ROW_KINDS: [['problem', 'P'], ['game', 'G']], rowShell: kind => (shells[kind] = rowSection()), rowView: { replaceChildren() {} }, call, fillRow: countingFill,
    showRowsEmpty() {}, popup() {}, URLSearchParams,
  });
  const done = searchRows();
  await settle();
  pending.problem({ items: [{ id: 'p' }] });
  await settle();
  assert.equal(fills, 1);
  pending.game({ items: [] });
  await done;
  assert.equal(fills, 1, 'the filled row is not rebuilt by the final pass');
  assert.equal(shells.game.hidden, true);
});

test('searchRows and search show the loading state in the status line with a small spinner', () => {
  assert.match(marketJs, /function setLoadingStatus\(message\) \{[\s\S]*tg-spinner tg-spinner--small[\s\S]*aria-hidden/);
  assert.equal((marketJs.match(/setLoadingStatus\('자료를 불러오는 중입니다…'\)/g) || []).length, 2, 'both the row mode and the grid mode');
});
