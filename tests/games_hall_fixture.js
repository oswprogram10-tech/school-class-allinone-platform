'use strict';
// GMHALL: a local synthetic game console page for the corridor tests. Every API call is answered by this file, the corridor scene
// module is replaced by a fake that records what the page asks of it (unless corridor:'real'), and no Firebase, network, real account
// or deployment is touched. Needs playwright (NODE_PATH) and a Chromium (TEST_BROWSER_EXECUTABLE), like the other browser tests.
const fs = require('node:fs');
const path = require('node:path');

const root = path.resolve(__dirname, '..');
const origin = 'https://games-hall.invalid';

const MODES = ['together', 'browser', 'content'];
/* n games for the selected class. open: ids (by index) that have a room open. Synthetic names only. */
function makeGames(count, open = []) {
  return Array.from({ length: count }, (_, i) => {
    const mode = MODES[i % 3];
    const row = {
      id: 'game-' + i, title: '합성 게임 ' + (i + 1), is_builtin: i % 2 === 0, module_status: i % 2 === 0 ? null : 'installed',
      version: '1.' + i, studentPath: '/api/games/game-' + i + '/content/index.html',
      runtime_type: mode === 'together' ? 'bundled-engine' : 'static', engine_configured: true, server_games_enabled: true,
      running: open.includes(i), room_code: open.includes(i) ? '4' + String(i).padStart(3, '0') : null, participant_count: open.includes(i) ? 10 + i : 0,
      subject: '수학', grade_band: '4학년', description: i === 0 ? '합성 한 줄 소개 ' + (i + 1) : '',
    };
    if (mode === 'content') Object.assign(row, { runtime_type: 'content-game', content_mode: true });
    return row;
  });
}

// What the page gets for /games-corridor.js: it records every call so the tests can read them back.
const FAKE_CORRIDOR = `
export function placeOrder(games) {
  const open = [], rest = [];
  games.forEach((g, i) => (g && g.running ? open : rest).push(i));
  return open.concat(rest);
}
export async function mountCorridor(host, games, opts) {
  const log = window.__corridor = { games, opts, progress: [], rooms: [], detached: [], reattached: 0, replays: 0, paused: 0, resumed: 0, destroyed: 0, total: [], skips: 0 };
  window.__mounts = (window.__mounts || 0) + 1;
  const canvas = document.createElement('canvas'); canvas.setAttribute('aria-hidden', 'true'); canvas.className = 'gm-corridor-canvas';
  host.append(canvas);
  if (opts.onReady) opts.onReady();
  return {
    setProgress(p, o) { log.progress.push(p); }, setRooms(r) { log.rooms.push([...r]); }, setTotal(t) { log.total.push(t); },
    focusGame() {}, detach(k) { log.detached.push(k); return Promise.resolve(); }, reattach() { log.reattached += 1; return Promise.resolve(); },
    pause() { log.paused += 1; }, resume() { log.resumed += 1; }, replayIntro() { log.replays += 1; }, skipIntro() { log.skips += 1; },
    destroy() { log.destroyed += 1; canvas.remove(); },
    projectGame() { return { x: 0, y: 0, width: 10, height: 10 }; }, projectDoor() { return { x: 0, y: 0, width: 10, height: 10 }; }, stats() { return {}; },
  };
}`;

/* GMDOOR: the same fake plus the door-transition calls (beginDoor / setDoor / endDoor / current). Every call is recorded in window.__corridor.door. */
const FAKE_CORRIDOR_DOOR = FAKE_CORRIDOR
  .replace('window.__corridor = {', 'window.__corridor = { door: { begin: [], sets: [], ends: [], endRenders: [] }, ')
  .replace('  return {\n    setProgress(p, o) { log.progress.push(p); },', '  let cur = 0;\n  return {\n    setProgress(p, o) { log.progress.push(p); cur = p; },')
  .replace('    projectGame()', '    beginDoor(o) { log.door.begin.push(o && o.progress); cur = o && o.progress; return { count: games.length }; }, setDoor(st) { log.door.sets.push(st.t); },\n    endDoor(o) { log.door.ends.push(1); log.door.endRenders.push(!o || o.render !== false); }, current() { return cur; },\n    projectGame()');

function fileFor(pathname) {
  for (const base of ['cloud/site', '']) {
    const full = path.join(root, base, decodeURIComponent(pathname));
    if (fs.statSync(full, { throwIfNoEntry: false })?.isFile()) return full;
  }
  return null;
}
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.webp': 'image/webp', '.png': 'image/png', '.json': 'application/json' };

/* options: games (rows), classes, corridor 'fake' | 'fake-door' | 'real' | 'fail', viewport, reducedMotion, init (script run before the page),
   flags (window flags set before the page), url (default /cloud-games.html), launch (playwright launch options override),
   contextOptions (extra browser context options), beforeGoto(page, context) (runs just before the page is opened: the recordings install a virtual clock there) */
async function withPage(playwright, options, run) {
  const launch = Object.assign({}, require('./browser_launch_options.js'), options.launch || {});
  const browser = await playwright.chromium.launch(launch);
  const state = {
    games: options.games || makeGames(5, [1]), classes: options.classes || [{ id: 'c1', name: '합성 학급 A' }, { id: 'c2', name: '합성 학급 B' }],
    gamesByClass: options.gamesByClass || null, calls: [], corridor: options.corridor || 'fake', corridorRequests: 0, errors: [], consoleErrors: [], artRequests: [],
    catalog: options.catalog || [], shares: options.shares || [], builtinCatalog: options.builtinCatalog || null,
    submissions: options.submissions || [], reviewer: Boolean(options.reviewer), reviewList: options.reviewList || [], reports: options.reports || [],
  };
  try {
    const context = await browser.newContext({ viewport: options.viewport || { width: 1280, height: 800 }, reducedMotion: options.reducedMotion, forcedColors: options.forcedColors, ...(options.contextOptions || {}) });
    await context.route('**/*', async route => {
      const url = new URL(route.request().url());
      const p = url.pathname;
      if (!p.startsWith('/api/')) {
        if (p === '/games-corridor.js') {
          state.corridorRequests += 1;
          if (state.corridor === 'fail') return route.fulfill({ status: 500, body: 'boom' });
          if (state.corridor === 'fake') return route.fulfill({ contentType: 'text/javascript; charset=utf-8', body: FAKE_CORRIDOR });
          if (state.corridor === 'fake-door') return route.fulfill({ contentType: 'text/javascript; charset=utf-8', body: FAKE_CORRIDOR_DOOR });
        }
        if (p.startsWith('/game-art/')) state.artRequests.push(p);
        const file = fileFor(p);
        if (!file) return route.fulfill({ status: 404, body: 'not found' });
        const type = TYPES[path.extname(file)] || 'application/octet-stream';
        return route.fulfill({ contentType: type + (type.startsWith('text') ? '; charset=utf-8' : ''), body: fs.readFileSync(file) });
      }
      const body = route.request().postDataJSON?.() ?? undefined;
      state.calls.push({ path: p, method: route.request().method(), body, query: url.search });
      let value = {}, code = 200;
      if (p === '/api/essay/session') value = { role: 'teacher', id: 'synthetic-teacher' };
      else if (p === '/api/essay/classes') value = state.classes;
      else if (p === '/api/games/status') {
        const cls = url.searchParams.get('class_id');
        const rows = (state.gamesByClass && state.gamesByClass[cls]) || state.games;
        value = { games: rows.map(game => ({ ...game })) };
        if (state.builtinCatalog) value.builtin_catalog = state.builtinCatalog.map(row => ({ ...row }));
      } else if (p === '/api/games/usage') value = { storage_bytes: 1024, storage_limit_bytes: 10485760, daily_download_bytes: 2048, daily_download_limit_bytes: 104857600 };
      else if (p === '/api/games/catalog') value = { catalog: state.catalog };
      else if (p === '/api/games/shares') value = { shares: state.shares };
      else if (p === '/api/games/shares/mine') value = { shares: [] };
      else if (p === '/api/games/submissions') value = { submissions: state.submissions, reviewer: state.reviewer };
      else if (p === '/api/games/server-submissions') value = { submissions: [], reviewer: state.reviewer };
      else if (p === '/api/games/submissions/review') value = { submissions: state.reviewList };
      else if (p.endsWith('/review')) value = { submissions: [] };
      else if (p === '/api/games/reports') value = { reports: state.reports };
      else if (p === '/api/games/report') value = { class_id: url.searchParams.get('class_id'), scope_note: '합성 리포트', games: [] };
      else if (p === '/api/marketplace/cover') return route.fulfill({ status: 404, body: '' });
      else if (p === '/api/games/install') {                                   // GMCOLLAGE: the collage installs through the same call as the list
        const id = 'inst-' + body.catalog_id, entry = state.catalog.find(item => item.id === body.catalog_id) || {};
        state.games.push({ id, title: entry.name || id, is_builtin: false, module_status: 'installed', source_module_id: body.catalog_id, catalog_id: body.catalog_id, version: entry.version || '1.0.0',
          runtime_type: 'static', running: false, room_code: null, participant_count: 0, has_rollback: Boolean(entry.has_rollback), previous_version: entry.has_rollback ? '0.9.0' : null });
      } else if (p.match(/^\/api\/games\/shares\/[^/]+\/install$/)) {
        const id = decodeURIComponent(p.split('/')[4]), entry = state.shares.find(item => item.id === id) || {};
        state.games.push({ id: 'inst-' + id, title: entry.title || id, is_builtin: false, module_status: 'installed', shared_share_id: id, shared: true, version: entry.version || '1.0.0',
          runtime_type: 'static', running: false, room_code: null, participant_count: 0 });
        value = { already_installed: false };
      } else if (p.match(/^\/api\/games\/shares\/[^/]+$/) && !['mine', 'publish', 'withdraw'].includes(p.split('/')[4])) {
        const id = decodeURIComponent(p.split('/')[4]), entry = state.shares.find(item => item.id === id) || { id };
        value = { ...entry, package: { manifest: {}, verification: { zip_inspection: 'passed', manifest_identity: 'matched', entry_file: 'present', sha256: 'pinned' }, files: [] } };
      } else if (p.match(/^\/api\/games\/[^/]+\/library-(add|remove)$/) && state.builtinCatalog) {
        const [, id, which] = p.match(/^\/api\/games\/([^/]+)\/library-(add|remove)$/);
        const row = state.builtinCatalog.find(item => item.id === id);
        if (row) row.in_library = which === 'add';
        state.games = state.games.filter(item => item.id !== id);
        if (which === 'add' && row) state.games.push({ id, title: row.title, is_builtin: true, module_status: null, version: '1.0', runtime_type: row.runtime_type || 'static', content_mode: Boolean(row.content_mode),
          running: false, room_code: null, participant_count: 0, engine_configured: true, server_games_enabled: true, studentPath: '/api/games/' + id + '/content/index.html' });
      } else if (p.match(/^\/api\/games\/[^/]+\/(start|stop|release)$/)) {
        const [, id, action] = p.match(/^\/api\/games\/([^/]+)\/(start|stop|release)$/);
        const rows = state.games;
        const game = rows.find(item => item.id === id);
        if (game) { game.running = action === 'start'; game.room_code = action === 'start' ? '4321' : null; game.participant_count = action === 'start' ? 3 : 0; }
      }
      await route.fulfill({ status: code, contentType: 'application/json', body: JSON.stringify(value) });
    });
    const page = await context.newPage();
    page.on('pageerror', error => state.errors.push(error.message));
    page.on('console', message => { if (message.type() === 'error') state.consoleErrors.push(message.text()); });
    for (const [name, value] of Object.entries(options.flags || {})) await page.addInitScript(([k, v]) => { window[k] = v; }, [name, value]);
    if (options.init) await page.addInitScript(options.init);
    if (options.beforeGoto) await options.beforeGoto(page, context);
    await page.goto(origin + (options.url || '/cloud-games.html'));
    return await run(page, state, context);
  } finally { await browser.close(); }
}

module.exports = { root, origin, makeGames, withPage, FAKE_CORRIDOR, FAKE_CORRIDOR_DOOR, fileFor };
