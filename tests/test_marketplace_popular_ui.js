'use strict';
// MKFLOOR: the popular-materials first screen on the marketplace page. Local synthetic pages only (every API call is
// answered by this file and the floor scene module is replaced by a fake that records what the page asks of it), so
// there is no three.js, no WebGL, no Firebase and no deployment here. Needs playwright (NODE_PATH) and a Chromium
// (TEST_BROWSER_EXECUTABLE), like the other browser tests.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

let playwright = null;
try { playwright = require('playwright'); } catch { /* the static checks below still run */ }

const root = path.resolve(__dirname, '..');
const origin = 'https://market-floor.invalid';
const site = path.join(root, 'cloud', 'site');
const popularSource = fs.readFileSync(path.join(site, 'marketplace-popular.js'), 'utf8');
const scriptSource = fs.readFileSync(path.join(site, 'marketplace.js'), 'utf8');
const html = fs.readFileSync(path.join(site, 'marketplace.html'), 'utf8');
const css = fs.readFileSync(path.join(site, 'marketplace.css'), 'utf8');
const floorSource = fs.readFileSync(path.join(site, 'marketplace-floor.js'), 'utf8');

const KINDS = ['problem', 'game', 'class_material', 'game_content'];
const NAMES = ['김선생', '이교사', '박해커'];
function makeItems(count) {
  return Array.from({ length: count }, (_, i) => {
    const type = KINDS[i % 4];
    const id = type === 'game_content' ? String(i).padStart(64, 'c') : type.slice(0, 1).repeat(2) + String(i).padStart(62, '0');
    const row = { type, id, title: '인기 자료 ' + (i + 1), description: '설명 ' + (i + 1), subject: '수학', grade_band: '5학년',
      version: 1, published_at: '2026-11-18T01:00:00Z', is_owner: false, author_name: NAMES[i % 3], tags: [],
      source_label: i % 4 === 3 ? '생각쑥쑥 기본 제공' : '선생님 공유',
      popular: { rank: i + 1, teachers: i % 5 === 4 ? null : 14 - i, featured: i % 5 === 4 }, cover: null };
    if (type === 'game') Object.assign(row, { source_type: 'published', runtime: 'static', category: '수학 게임' });
    if (type === 'game_content') Object.assign(row, { game_id: 'tg-edu-runner-3d', kind: 'question_set' });
    if (type === 'class_material') Object.assign(row, { subtype: 'pdf' });
    return row;
  });
}

// What the page gets for /marketplace-floor.js: it records every call so the tests can read them back.
const FAKE_FLOOR = `
export async function mountFloor(host, items, opts) {
  const log = window.__floor = { items, opts, progress: [], themes: [], paused: 0, resumed: 0, destroyed: 0, picked: [], down: 0, held: [] };
  window.__mounts = (window.__mounts || 0) + 1;
  const canvas = document.createElement('canvas'); canvas.setAttribute('aria-hidden', 'true'); canvas.className = 'mk-floor-canvas';
  host.append(canvas);
  return {
    setProgress(p) { log.progress.push(p); }, setTheme(dark, o) { log.themes.push([dark, o]); },
    pause() { log.paused += 1; }, resume() { log.resumed += 1; }, destroy() { log.destroyed += 1; canvas.remove(); },
    projectPoster() { return { x: 0, y: 0, width: 10, height: 10 }; },
    pickUp(i) { log.picked.push(i); return Promise.resolve(); }, putDown() { log.down += 1; return Promise.resolve(); },
    setHeldVisible(v) { log.held.push(v); }, stats() { return {}; },
  };
}`;

function fileFor(pathname) {
  for (const base of ['cloud/site', '']) {
    const full = path.join(root, base, decodeURIComponent(pathname));
    if (fs.statSync(full, { throwIfNoEntry: false })?.isFile()) return full;
  }
  return null;
}

async function withPage(options, run) {
  const launch = require('./browser_launch_options.js');
  const browser = await playwright.chromium.launch(launch);
  const all = makeItems(12);
  const state = { all, popular: all.slice(0, options.count ?? 10), reviewer: Boolean(options.reviewer), featured: [], calls: [], floorRequests: 0,
    floor: options.floor || 'fake', errors: [], popularStatus: 200 };
  try {
    const context = await browser.newContext({ viewport: options.viewport || { width: 1280, height: 800 }, reducedMotion: options.reducedMotion });
    await context.route('**/*', async route => {
      const url = new URL(route.request().url());
      const p = url.pathname;
      if (!p.startsWith('/api/')) {
        if (p === '/marketplace-floor.js') {
          state.floorRequests += 1;
          if (state.floor === 'fail') return route.fulfill({ status: 500, body: 'boom' });
          if (state.floor === 'real') { /* fall through to the real file */ } else return route.fulfill({ contentType: 'text/javascript; charset=utf-8', body: state.floor === 'tr' ? FAKE_FLOOR_TR : FAKE_FLOOR });
        }
        const file = fileFor(p);
        if (!file) return route.fulfill({ status: 404, body: 'not found' });
        const type = file.endsWith('.css') ? 'text/css' : file.endsWith('.js') ? 'text/javascript' : 'text/html';
        return route.fulfill({ contentType: type + '; charset=utf-8', body: fs.readFileSync(file) });
      }
      const body = route.request().postDataJSON?.();
      state.calls.push({ path: p, method: route.request().method(), body, search: url.search });
      let status = 200, value = {};
      if (p === '/api/essay/session') value = { role: 'teacher', id: 'synthetic-teacher', name: '합성 교사' };
      else if (p === '/api/marketplace/payments/config') value = { enabled: false };
      else if (p === '/api/marketplace/reports') value = { reviewer: state.reviewer, reports: [] };
      else if (p === '/api/marketplace/popular') { status = state.popularStatus; value = status === 200 ? { items: state.popular, count: state.popular.length } : { error: 'x' }; }
      else if (p === '/api/marketplace/featured') {
        if (!state.reviewer) { status = 403; value = { error: '검토자만', code: 'GAME_REVIEWER_REQUIRED' }; }
        else value = { items: state.featured, count: state.featured.length };
      } else if (p === '/api/marketplace/featured/save') {
        const at = state.featured.findIndex(f => f.kind === body.kind && f.share_id === body.share_id);
        const entry = { kind: body.kind, share_id: body.share_id, order: body.order ?? (at >= 0 ? state.featured[at].order : state.featured.length),
          ends_at: 'ends_at' in body ? body.ends_at : (at >= 0 ? state.featured[at].ends_at : null), expired: false,
          title: (state.all.find(r => r.id === body.share_id) || {}).title || '추천', visible: true };
        if (at >= 0) state.featured[at] = entry; else state.featured.push(entry);
        value = { ...body, updated: at >= 0 };
      } else if (p === '/api/marketplace/featured/remove') {
        state.featured = state.featured.filter(f => !(f.kind === body.kind && f.share_id === body.share_id)); value = { removed: true };
      } else if (p === '/api/marketplace/collections') value = { collections: [] };
      else if (p === '/api/marketplace/search') {
        const type = url.searchParams.get('type');
        const items = type === 'all' ? state.all : state.all.filter(r => r.type === type);
        value = { items: items.slice(0, Number(url.searchParams.get('page_size') || 20)), next_cursor: null };
      } else if (p === '/api/marketplace/item') {
        const found = state.all.find(r => r.id === url.searchParams.get('id'));
        if (!found) { status = 404; value = { error: '없음' }; } else value = { ...found, package: { files: [] }, fit: {} };
      }
      if (state.gate && state.gate[p]) await state.gate[p];   // a test may hold one answer back
      return route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(value) });
    });
    const page = await context.newPage();
    page.on('pageerror', error => state.errors.push(error.message));
    // every address is opened in a fresh document (a hash-only change would not reload the page)
    await run({ page, state, context, open: async target => { await page.goto('about:blank'); await page.goto(origin + target); } });
  } finally {
    await browser.close();
  }
  return state.errors;
}
const skip = !playwright && 'playwright is not installed';
const floorLog = page => page.evaluate(() => {
  const log = window.__floor;
  return log && { progress: log.progress.length, paused: log.paused, resumed: log.resumed, destroyed: log.destroyed, picked: log.picked, down: log.down, held: log.held,
    items: log.items.length, phone: log.opts.phone, dark: log.opts.dark };
});
const sceneShown = page => page.evaluate(() => !document.getElementById('popular-scene').hidden);
const blurFocus = page => page.evaluate(() => document.activeElement && document.activeElement.blur());
const mainShown = page => page.evaluate(() => !document.getElementById('all-materials').hidden);

/* ---------------------------------------------------------------- static checks */
test('MKFLOOR: the files, the structure and the credits', () => {
  assert.match(html, /<section id="popular-scene" class="mk-scene" aria-labelledby="popular-title"/);
  assert.match(html, /<section id="all-materials"/);
  assert.ok(html.indexOf('id="popular-scene"') < html.indexOf('id="all-materials"'), 'the scene comes first');
  assert.match(html, /<a class="skip-link" id="skip-all" href="#all-materials"[^>]*>모든 자료 찾기로 건너뛰기<\/a>/);
  assert.match(html, /<ol class="mk-scene-index" id="scene-index"/);
  assert.match(html, /id="scene-live" role="status" aria-live="polite"/);
  assert.match(html, /스크롤해 걸어가기 · 포스터를 눌러 집어 들기/);
  assert.ok(html.indexOf('src="/marketplace-popular.js"') > html.indexOf('src="/marketplace-masonry.js"') && html.indexOf('src="/marketplace-popular.js"') < html.indexOf('src="/marketplace.js"'));
  assert.match(scriptSource, /import\('\/marketplace-floor\.js'\)/);
  assert.doesNotMatch(popularSource, /import\('\/marketplace-floor\.js'\)/, 'the scene is imported by marketplace.js');
  assert.doesNotMatch(scriptSource + popularSource + floorSource, /innerHTML|insertAdjacentHTML|outerHTML/, 'text only');
  assert.match(popularSource.slice(0, 700), /Pavement/);
  assert.match(popularSource.slice(0, 700), /MIT/);
  assert.match(popularSource, /prefers-reduced-motion: reduce/);
  assert.match(popularSource, /navigator\.deviceMemory/);
  assert.match(popularSource, /5000/, 'drawing stops 5 seconds after leaving the scene');
  // the scene's canvas is not read out; the list and the live region are
  assert.match(floorSource, /canvas\.setAttribute\('aria-hidden', 'true'\)/);
  // a name never reaches the screen
  assert.doesNotMatch(popularSource, /author_name|teacher_name|owner_name/);
});

test('MKFLOOR: the new CSS adds no hex color', () => {
  const at = css.indexOf('MKFLOOR: 첫 화면');
  assert.ok(at > 0);
  const block = css.slice(at);
  assert.doesNotMatch(block, /#[0-9a-fA-F]{3,8}\b/);
  assert.doesNotMatch(block, /rgba?\(/);
  assert.match(block, /scroll-snap-type: y mandatory/);
  assert.match(block, /position: sticky/);
  assert.match(block, /100svh/);
  assert.match(block, /prefers-reduced-motion: reduce/);
  // no other page file gains the MKFLOOR block
  assert.doesNotMatch(fs.readFileSync(path.join(site, 'public-home.css'), 'utf8'), /mk-scene/);
});

/* ---------------------------------------------------------------- browser */
test('MKFLOOR: no materials means no scene, no popular button and the main menu straight away', { skip }, async () => {
  const errors = await withPage({ count: 0 }, async ({ page, state, open }) => {
    await open('/marketplace.html');
    await page.locator('.mk-row').first().waitFor();
    assert.equal(await sceneShown(page), false);
    assert.equal(await page.locator('#popular-fallback').isHidden(), true);
    assert.equal(await mainShown(page), true);
    assert.equal(await page.locator('#open-popular').isHidden(), true);
    assert.equal(await page.locator('#skip-all').isHidden(), true);
    assert.equal(state.floorRequests, 0, 'the scene module is never fetched');
    assert.equal(page.url(), origin + '/marketplace.html');
    // an empty answer and a failing answer do the same
    state.popularStatus = 500;
    await page.reload();
    await page.locator('.mk-row').first().waitFor();
    assert.equal(await sceneShown(page), false);
    assert.equal(state.floorRequests, 0);
  });
  assert.deepEqual(errors, []);
});

test('MKFLOOR: 10 materials: the scene opens first, with the rank, the index and the count', { skip }, async () => {
  const errors = await withPage({ count: 10 }, async ({ page, state, open }) => {
    await open('/marketplace.html');
    await page.waitForFunction(() => window.__floor);
    assert.equal(await sceneShown(page), true);
    assert.equal(await mainShown(page), false, 'the main menu waits behind the button');
    assert.equal(await page.locator('#scene-rank').textContent(), '01 / 10');
    assert.equal(await page.locator('#scene-title').textContent(), '인기 자료 1');
    assert.equal(await page.locator('#scene-index li').count(), 10);
    assert.equal(await page.locator('#popular-index-count').textContent(), '10');
    assert.match(await page.locator('#open-popular-index').textContent(), /목록\s*10/);
    assert.equal(await page.locator('#open-all').textContent(), '모든 자료 찾기');
    assert.equal(await page.locator('#skip-all').isHidden(), false);
    assert.equal(await page.locator('#open-popular').isHidden(), true, 'the top-bar button is for coming back');
    const log = await floorLog(page);
    assert.equal(log.items, 10);
    assert.equal(log.phone, false);
    assert.equal(state.floorRequests, 1);
    assert.equal(state.calls.some(c => c.path === '/api/marketplace/search'), false, 'the main menu is not searched while it is hidden');
    assert.equal(await page.locator('#scene-host canvas').getAttribute('aria-hidden'), 'true');
    // the scroll length is (n - 1) steps of 80svh plus one stage
    const sizes = await page.evaluate(() => ({ section: document.getElementById('popular-scene').offsetHeight, stage: document.getElementById('scene-stage').offsetHeight, vh: innerHeight }));
    assert.equal(sizes.stage, sizes.vh);
    assert.ok(Math.abs(sizes.section - (sizes.vh + 9 * 0.8 * sizes.vh)) < 2, 'section height ' + sizes.section);
    // scrolling gives the scene its progress p and changes the shown poster
    await page.evaluate(() => window.scrollTo(0, innerHeight * 0.8 * 2));
    await page.waitForFunction(() => document.getElementById('scene-rank').textContent === '03 / 10');
    assert.equal(await page.locator('#scene-title').textContent(), '인기 자료 3');
    const progress = await page.evaluate(() => window.__floor.progress.at(-1));
    assert.ok(Math.abs(progress - 2) < 0.05, 'p = ' + progress);
    // scrolling back rewinds: the same place gives the same p
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.waitForFunction(() => document.getElementById('scene-rank').textContent === '01 / 10');
    assert.ok(Math.abs(await page.evaluate(() => window.__floor.progress.at(-1))) < 0.01);
    // the hint goes away once you scroll
    await page.evaluate(() => window.scrollTo(0, 300));
    await page.waitForFunction(() => document.getElementById('scene-hint').classList.contains('is-gone'));
    // an index line scrolls to that material
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.locator('#scene-index .mk-index-btn').nth(4).click();
    await page.waitForFunction(() => document.getElementById('scene-rank').textContent === '05 / 10');
  });
  assert.deepEqual(errors, []);
});

test('MKFLOOR: 3 materials: 3 index lines and the badge says 3', { skip }, async () => {
  const errors = await withPage({ count: 3 }, async ({ page, open }) => {
    await open('/marketplace.html');
    await page.waitForFunction(() => window.__floor);
    assert.equal(await page.locator('#scene-index li').count(), 3);
    assert.equal(await page.locator('#popular-index-count').textContent(), '3');
    assert.equal(await page.locator('#scene-rank').textContent(), '01 / 03');
    const sizes = await page.evaluate(() => ({ section: document.getElementById('popular-scene').offsetHeight, vh: innerHeight }));
    assert.ok(Math.abs(sizes.section - sizes.vh * (1 + 2 * 0.8)) < 2);
  });
  assert.deepEqual(errors, []);
});

test('MKFLOOR: no name anywhere; the source, the teacher count and the pick tag are right', { skip }, async () => {
  const errors = await withPage({ count: 10 }, async ({ page, open }) => {
    await open('/marketplace.html');
    await page.waitForFunction(() => window.__floor);
    const seen = [];
    for (let i = 0; i < 10; i += 1) {
      await page.evaluate(i => window.scrollTo(0, innerHeight * 0.8 * i), i);
      await page.waitForFunction(i => document.getElementById('scene-rank').textContent === String(i + 1).padStart(2, '0') + ' / 10', i);
      seen.push({
        note: await page.locator('#scene-note').isHidden() ? '' : await page.locator('#scene-note').textContent(),
        source: await page.locator('#scene-source').textContent(),
        meta: await page.locator('#scene-meta-text').textContent(),
      });
    }
    assert.deepEqual(seen[0], { note: '담은 선생님 14명', source: '선생님 공유', meta: '문항 · 수학 · 5학년' });
    assert.equal(seen[3].source, '생각쑥쑥 기본 제공');
    assert.equal(seen[4].note, '추천', 'a pick has no teacher count, only the tag');
    assert.equal(seen[1].meta, '게임 · 수학 · 5학년');
    // the list panel and the picked-up panel
    await page.locator('#open-popular-index').click();
    await page.locator('#popular-list-items li').nth(9).waitFor();
    const listText = await page.locator('#popular-list').textContent();
    assert.equal(await page.locator('#popular-list-items li').count(), 10);
    assert.match(listText, /선생님 공유/);
    assert.match(listText, /생각쑥쑥 기본 제공/);
    await page.locator('#popular-list-close').click();
    await blurFocus(page);
    await page.keyboard.press('Enter');
    await page.locator('#pick-panel[open]').waitFor();
    const all = await page.locator('body').evaluate(body => body.innerText + ' ' + Array.from(document.querySelectorAll('[aria-label],[title],img[alt]')).map(e => e.getAttribute('aria-label') + e.getAttribute('title') + e.getAttribute('alt')).join(' '));
    for (const name of NAMES) assert.doesNotMatch(all, new RegExp(name), name + ' must not be on the screen');
  });
  assert.deepEqual(errors, []);
});

test('MKFLOOR: keyboard: arrow down moves on and is read out, Enter picks it up, Esc puts it down', { skip }, async () => {
  const errors = await withPage({ count: 10 }, async ({ page, open }) => {
    await open('/marketplace.html');
    await page.waitForFunction(() => window.__floor);
    await page.locator('body').click({ position: { x: 640, y: 400 } });
    await page.keyboard.press('ArrowDown');
    await page.waitForFunction(() => document.getElementById('scene-live').textContent === '2위, 인기 자료 2');
    assert.equal(await page.locator('#scene-index .mk-index-btn[aria-current="true"]').textContent(), '2위 인기 자료 2');
    assert.equal(await page.locator('#scene-rank').textContent(), '02 / 10');
    await page.keyboard.press('ArrowDown');
    await page.waitForFunction(() => document.getElementById('scene-live').textContent === '3위, 인기 자료 3');
    await page.keyboard.press('ArrowUp');
    await page.waitForFunction(() => document.getElementById('scene-live').textContent === '2위, 인기 자료 2');
    // Enter: the picked-up panel opens for this material
    await page.keyboard.press('Enter');
    await page.locator('#pick-panel[open]').waitFor();
    assert.equal(await page.locator('#pick-heading').textContent(), '인기 자료 2위');
    assert.equal(await page.locator('#pick-panel .mk-pick-title').textContent(), '인기 자료 2');
    assert.equal(await page.evaluate(() => window.__floor.picked.at(-1)), 1, 'the scene lifts poster 1 (the second)');
    assert.equal(await page.evaluate(() => document.getElementById('pick-panel').open), true);
    // the panel carries the pieces of the detail panel
    const panel = await page.locator('#pick-panel').textContent();
    for (const text of ['자세히 보기', '내 계정에 담기', '출처', '선생님 공유', '다음 인기 자료: 인기 자료 3']) assert.match(panel, new RegExp(text));
    assert.equal(await page.locator('#pick-close').getAttribute('aria-label'), '닫기');
    // Esc: closed, the poster is put down again
    await page.keyboard.press('Escape');
    await page.waitForFunction(() => !document.getElementById('pick-panel').open && window.__floor.down === 1);
    // arrows do nothing while typing in a field and are not taken over inside the top bar's menu
    await page.locator('#mine-menu-button').click();
    await page.locator('#open-mine').waitFor();
    await page.keyboard.press('ArrowDown');
    assert.equal(await page.locator('#scene-rank').textContent(), '02 / 10');
  });
  assert.deepEqual(errors, []);
});

test('MKFLOOR: the scene fails to load or the OS says reduce motion: the same 10 as a card list', { skip }, async () => {
  let errors = await withPage({ count: 10, floor: 'fail' }, async ({ page, state, open }) => {
    await open('/marketplace.html');
    await page.locator('#popular-fallback').waitFor({ state: 'visible' });
    assert.equal(state.floorRequests, 1);
    assert.equal(await sceneShown(page), false);
    assert.equal(await page.locator('.mk-fallback-item').count(), 10);
    assert.equal(await page.locator('.mk-fallback-item').first().locator('.mk-rank').textContent(), '01');
    assert.equal(await page.locator('.mk-fallback-item .mk-flag-pick').count(), 2, 'two picks (every fifth)');
    assert.equal(await page.locator('#popular-fallback-title').textContent(), '인기 자료');
    assert.equal(await mainShown(page), false);
    assert.match(await page.locator('.mk-fallback-item').first().locator('.mk-card-source').textContent(), /선생님 공유 · 담은 선생님 14명/);
    // a card opens the same picked-up panel, no scene, no detail dialog
    await page.locator('.mk-fallback-item').nth(2).locator('.mk-card-btn').click();
    await page.locator('#pick-panel[open]').waitFor();
    assert.equal(await page.locator('#pick-panel .mk-pick-title').textContent(), '인기 자료 3');
    assert.equal(await page.evaluate(() => document.getElementById('detail-dialog').open), false);
    await page.keyboard.press('Escape');
    // 모든 자료 찾기 from the list
    await page.locator('#open-all-fallback').click();
    await page.locator('.mk-row').first().waitFor();
    assert.equal(await page.locator('#popular-fallback').isHidden(), true);
  });
  assert.deepEqual(errors, []);
  errors = await withPage({ count: 10, reducedMotion: 'reduce' }, async ({ page, state, open }) => {
    await open('/marketplace.html');
    await page.locator('#popular-fallback').waitFor({ state: 'visible' });
    assert.equal(state.floorRequests, 0, 'with reduced motion the heavy module is not even fetched');
    assert.equal(await page.locator('.mk-fallback-item').count(), 10);
    assert.equal(await sceneShown(page), false);
  });
  assert.deepEqual(errors, []);
});

test('MKFLOOR: a poster pressed in the scene opens the picked-up panel; a slow scene is switched off', { skip }, async () => {
  const errors = await withPage({ count: 10 }, async ({ page, open }) => {
    await open('/marketplace.html');
    await page.waitForFunction(() => window.__floor);
    // the scene tells the page which poster was hit (any poster, not only the current one)
    await page.evaluate(() => window.__floor.opts.onPick(4));
    await page.locator('#pick-panel[open]').waitFor();
    assert.equal(await page.locator('#pick-panel .mk-pick-title').textContent(), '인기 자료 5');
    assert.deepEqual(await page.evaluate(() => window.__floor.held), [false]);
    await page.locator('#pick-close').click();
    await page.waitForFunction(() => !document.getElementById('pick-panel').open && window.__floor.down === 1);
    assert.deepEqual(await page.evaluate(() => window.__floor.held), [false, true]);
    // the next material from the panel
    await page.evaluate(() => window.__floor.opts.onPick(0));
    await page.locator('#pick-next').waitFor();
    await page.locator('#pick-next').click();
    await page.locator('#pick-panel[open]').waitFor();
    await page.waitForFunction(() => document.getElementById('pick-heading').textContent === '인기 자료 2위');
    await page.keyboard.press('Escape');
    // the first 120 frames averaged over 24 ms: the page destroys the scene and shows the card list
    await page.evaluate(() => window.__floor.opts.onSlow(40));
    await page.locator('#popular-fallback').waitFor({ state: 'visible' });
    assert.equal(await page.evaluate(() => window.__floor.destroyed), 1);
    assert.equal(await page.locator('.mk-fallback-item').count(), 10);
  });
  assert.deepEqual(errors, []);
});

test('MKFLOOR: addresses and the back button', { skip }, async () => {
  const errors = await withPage({ count: 10 }, async ({ page, state, open }) => {
    // '#all' and '?tab=' open the main menu first
    await open('/marketplace.html#all');
    await page.locator('.mk-row').first().waitFor();
    assert.equal(await sceneShown(page), false);
    assert.equal(state.floorRequests, 0, 'no scene module for an address that wants the main menu');
    assert.equal(await page.locator('#open-popular').isVisible(), true);
    assert.match(await page.locator('#open-popular').textContent(), /인기 자료\s*10/);
    await page.reload();
    await page.locator('.mk-row').first().waitFor();
    await open('/marketplace.html?tab=game');
    await page.locator('#result-grid .mk-card').first().waitFor();
    assert.equal(await sceneShown(page), false);
    assert.equal(await page.locator('.tab[data-tab="game"]').getAttribute('aria-selected'), 'true');
    // MKMAIN's own hash addresses still work
    await open('/marketplace.html#tab=problem');
    await page.locator('#result-grid .mk-card').first().waitFor();
    assert.equal(await sceneShown(page), false);
    await open('/marketplace.html#sort=popular');
    await page.locator('.mk-sort-item[data-sort="popular"][aria-checked="true"]').waitFor();
    assert.equal(await sceneShown(page), false);

    // the scene → 모든 자료 찾기 → back → scene
    await open('/marketplace.html#popular');
    await page.waitForFunction(() => window.__floor);
    assert.equal(await sceneShown(page), true);
    await page.evaluate(() => window.scrollTo(0, innerHeight * 0.8 * 3));
    await page.waitForFunction(() => document.getElementById('scene-rank').textContent === '04 / 10');
    await page.locator('#open-all').click();
    await page.locator('.mk-row').first().waitFor();
    assert.equal(await sceneShown(page), false);
    assert.equal(new URL(page.url()).hash, '#all');
    assert.equal(await page.locator('#open-popular').isVisible(), true);
    assert.equal(await page.locator('#skip-all').isHidden(), true);
    // a condition in the main menu keeps working and the address stays one the menu understands
    await page.locator('.tab[data-tab="problem"]').click();
    await page.waitForFunction(() => location.hash === '#tab=problem');
    await page.locator('.tab[data-tab="all"]').click();
    await page.waitForFunction(() => location.hash === '#all');
    assert.equal(await sceneShown(page), false);
    // back, back: problem tab, then the 모든 자료 찾기 step, then the scene
    await page.goBack();
    await page.waitForFunction(() => location.hash === '#tab=problem');
    assert.equal(await sceneShown(page), false);
    await page.goBack();
    await page.waitForFunction(() => location.hash === '#all');
    assert.equal(await sceneShown(page), false);
    await page.goBack();
    await page.waitForFunction(() => !document.getElementById('popular-scene').hidden);
    assert.equal(new URL(page.url()).hash, '#popular');
    assert.equal(await mainShown(page), false);
    assert.equal(await page.locator('#open-popular').isHidden(), true);
    // the scroll place comes back with the scene
    await page.waitForFunction(() => document.getElementById('scene-rank').textContent === '04 / 10');
    // forward goes on to the main menu again
    await page.goForward();
    await page.waitForFunction(() => !document.getElementById('all-materials').hidden);
    assert.equal(await sceneShown(page), false);
    // the top bar's 인기 자료 goes back to the scene and drops ?tab= and the hash
    await open('/marketplace.html?tab=game');
    await page.locator('#result-grid .mk-card').first().waitFor();
    await page.locator('#open-popular').click();
    await page.waitForFunction(() => !document.getElementById('popular-scene').hidden);
    assert.equal(new URL(page.url()).search, '');
    assert.equal(new URL(page.url()).hash, '');
    assert.equal(await mainShown(page), false);
    // the skip link goes to the main menu with no motion and moves the focus there
    await page.locator('#skip-all').focus();
    await page.keyboard.press('Enter');
    await page.waitForFunction(() => !document.getElementById('all-materials').hidden);
    assert.equal(await page.evaluate(() => document.activeElement.id), 'all-materials');
    assert.equal(new URL(page.url()).hash, '#tab=game', 'the conditions the page had are kept');
  });
  assert.deepEqual(errors, []);
});

test('MKFLOOR: drawing stops five seconds after leaving the scene, not before; coming back resumes', { skip }, async () => {
  const errors = await withPage({ count: 10 }, async ({ page, open }) => {
    await open('/marketplace.html');
    await page.waitForFunction(() => window.__floor);
    await page.locator('#open-all').click();
    await page.locator('.mk-row').first().waitFor();
    await page.waitForTimeout(1200);
    assert.equal((await floorLog(page)).paused, 0, 'still running one second after leaving');
    await page.goBack();
    await page.waitForFunction(() => !document.getElementById('popular-scene').hidden);
    await page.waitForTimeout(5600);
    assert.equal((await floorLog(page)).paused, 0, 'coming back within the five seconds cancels the stop');
    await page.locator('#open-all').click();
    await page.locator('.mk-row').first().waitFor();
    await page.waitForFunction(() => window.__floor.paused === 1, null, { timeout: 8000 });
    // and back again resumes
    await page.goBack();
    await page.waitForFunction(() => window.__floor.resumed >= 1);
  });
  assert.deepEqual(errors, []);
});

test('MKFLOOR: the theme switch reaches the scene; the scene is told the first theme', { skip }, async () => {
  const errors = await withPage({ count: 10 }, async ({ page, open }) => {
    await open('/marketplace.html');
    await page.waitForFunction(() => window.__floor);
    assert.equal((await floorLog(page)).dark, false);
    // the real scene listens to thinkgrow-themechange itself; the page does not hide the switch
    assert.equal(await page.locator('#theme-toggle').isVisible(), true);
    await page.locator('#theme-toggle').click();
    await page.waitForFunction(() => document.documentElement.dataset.theme === 'dark');
    await page.reload();
    await page.waitForFunction(() => window.__floor);
    assert.equal((await floorLog(page)).dark, true);
  });
  assert.deepEqual(errors, []);
});

test('MKFLOOR: reviewers (and only reviewers) manage the picks', { skip }, async () => {
  let errors = await withPage({ count: 10, reviewer: false }, async ({ page, state, open }) => {
    await open('/marketplace.html');
    await page.waitForFunction(() => window.__floor);
    assert.equal(state.calls.some(c => c.path === '/api/marketplace/featured'), true, 'the page asks the server');
    await page.locator('#open-popular-index').click();
    await page.locator('#popular-list-items li').nth(0).waitFor();
    assert.equal(await page.locator('#recommend-manage').isHidden(), true, '403 means no management box');
    await page.locator('#popular-list-close').click();
    await blurFocus(page);
    await page.keyboard.press('Enter');
    await page.locator('#pick-panel[open]').waitFor();
    assert.equal(await page.getByRole('button', { name: /추천에/ }).count(), 0);
    await page.keyboard.press('Escape');
    // the detail dialog (main menu) has no pick button either
    await page.locator('#open-all').click();
    await page.locator('.mk-row .mk-card-btn').first().click();
    await page.locator('#detail-dialog[open]').waitFor();
    assert.equal(await page.locator('#detail-dialog').getByRole('button', { name: /추천에/ }).count(), 0);
    assert.equal(state.calls.some(c => c.path.startsWith('/api/marketplace/featured/')), false);
  });
  assert.deepEqual(errors, []);

  errors = await withPage({ count: 10, reviewer: true }, async ({ page, state, open }) => {
    await open('/marketplace.html');
    await page.waitForFunction(() => window.__floor);
    const populars = () => state.calls.filter(c => c.path === '/api/marketplace/popular').length;
    assert.equal(populars(), 1);
    // put the first material on the picks from the picked-up panel
    await page.keyboard.press('Enter');
    await page.locator('#pick-panel[open]').waitFor();
    await page.locator('#pick-panel').getByRole('button', { name: '추천에 넣기' }).click();
    await page.waitForFunction(() => window.__mounts === 2);   // the scene is laid out again from the new answer
    const save = state.calls.find(c => c.path === '/api/marketplace/featured/save');
    assert.deepEqual(save.body, { kind: 'problem', share_id: 'pp' + '0'.repeat(62) });
    assert.equal(save.method, 'POST');
    await page.waitForFunction(() => document.getElementById('pick-panel').open && /추천에서 빼기/.test(document.getElementById('pick-panel').textContent));
    assert.equal(populars(), 2, 'the popular materials are read again');
    await page.keyboard.press('Escape');
    // the list panel now has the management box: order, end date and remove
    await page.locator('#open-popular-index').click();
    await page.locator('#recommend-manage').waitFor({ state: 'visible' });
    assert.equal(await page.locator('#recommend-list li').count(), 1);
    const row = page.locator('#recommend-list li').first();
    assert.equal(await row.locator('input[type="date"]').count(), 1);
    assert.equal(await row.getByRole('button', { name: /위로/ }).isDisabled(), true, 'the only pick cannot go up');
    assert.equal(await row.getByRole('button', { name: /아래로/ }).isDisabled(), true);
    // an end date
    await row.locator('input[type="date"]').fill('2099-12-31');
    await page.waitForFunction(() => window.__mounts === 3);
    await page.waitForFunction(() => document.querySelectorAll('#recommend-list li input[type="date"]').length === 1);
    const dated = state.calls.filter(c => c.path === '/api/marketplace/featured/save').at(-1);
    assert.match(dated.body.ends_at, /^2099-12-31T|^2100-01-01T/);
    assert.equal(dated.body.kind, 'problem');
    // a second pick, then the order buttons
    await page.locator('#popular-list-close').click();
    await page.evaluate(() => window.scrollTo(0, innerHeight * 0.8 * 1));
    await page.waitForFunction(() => document.getElementById('scene-rank').textContent === '02 / 10');
    await blurFocus(page);
    await page.keyboard.press('Enter');
    await page.locator('#pick-panel[open]').waitFor();
    await page.locator('#pick-panel').getByRole('button', { name: '추천에 넣기' }).click();
    await page.waitForFunction(() => /추천에서 빼기/.test(document.getElementById('pick-panel').textContent));
    await page.keyboard.press('Escape');
    await page.locator('#open-popular-index').click();
    await page.waitForFunction(() => document.querySelectorAll('#recommend-list li').length === 2);
    await page.locator('#recommend-list li').nth(1).getByRole('button', { name: /위로/ }).click();
    await page.waitForFunction(() => /인기 자료 2/.test(document.querySelector('#recommend-list li').textContent));
    const orders = state.calls.filter(c => c.path === '/api/marketplace/featured/save' && c.body.order !== undefined).map(c => c.body.order);
    assert.ok(orders.length >= 2, 'the order was saved for both picks');
    // remove
    await page.locator('#recommend-list li').first().getByRole('button', { name: /빼기/ }).click();
    await page.waitForFunction(() => document.querySelectorAll('#recommend-list li').length === 1);
    assert.equal(state.calls.some(c => c.path === '/api/marketplace/featured/remove'), true);
    await page.locator('#popular-list-close').click();
    // the main menu's detail panel has the pick button too
    await page.locator('#open-all').click();
    await page.locator('.mk-row .mk-card-btn').first().click();
    await page.locator('#detail-dialog[open]').waitFor();
    await page.locator('#detail-dialog').getByRole('button', { name: /추천에/ }).waitFor();
  });
  assert.deepEqual(errors, []);
});

test('MKFLOOR: a phone (390) never scrolls sideways: scene, card list and main menu', { skip }, async () => {
  const phone = { viewport: { width: 390, height: 844 } };
  const wide = page => page.evaluate(() => ({ doc: document.documentElement.scrollWidth, win: innerWidth, body: document.body.scrollWidth }));
  const errors = await withPage({ count: 10, ...phone }, async ({ page, open }) => {
    await open('/marketplace.html');
    await page.waitForFunction(() => window.__floor);
    assert.equal((await floorLog(page)).phone, true, 'the scene is told it is a phone');
    let w = await wide(page);
    assert.ok(w.doc <= w.win && w.body <= w.win, 'scene: ' + JSON.stringify(w));
    // the index is a row of dots at the bottom; the controls fit
    const box = await page.locator('#scene-index').boundingBox();
    assert.ok(box.x >= 0 && box.x + box.width <= 390 && box.y > 700, JSON.stringify(box));
    const actions = await page.locator('.mk-scene-actions').boundingBox();
    assert.ok(actions.x >= 0 && actions.x + actions.width <= 390);
    for (const id of ['open-popular-index', 'open-all']) { const b = await page.locator('#' + id).boundingBox(); assert.ok(b.height >= 44, id + ' is a 44px touch target'); }
    // one poster at a time: the page snaps on the scroll positions of the posters
    assert.equal(await page.evaluate(() => getComputedStyle(document.documentElement).scrollSnapType), 'y mandatory');
    assert.equal(await page.locator('.mk-snap').count(), 10);
    await page.locator('#open-popular-index').click();
    await page.locator('#popular-list-items li').first().waitFor();
    const list = await page.locator('#popular-list').boundingBox();
    assert.ok(list.x >= 0 && list.x + list.width <= 390 + 1 && list.y + list.height >= 843, 'the list panel is a bottom sheet');
    await page.locator('#popular-list-close').click();
    await blurFocus(page);
    await page.keyboard.press('Enter');
    await page.locator('#pick-panel[open]').waitFor();
    w = await wide(page);
    assert.ok(w.doc <= w.win, 'pick panel: ' + JSON.stringify(w));
    await page.keyboard.press('Escape');
    await page.locator('#open-all').click();
    await page.locator('.mk-row').first().waitFor();
    w = await wide(page);
    assert.ok(w.doc <= w.win, 'main menu: ' + JSON.stringify(w));
    assert.equal(await page.evaluate(() => getComputedStyle(document.documentElement).scrollSnapType), 'none', 'snapping is only for the scene');
  });
  assert.deepEqual(errors, []);
  const fallbackErrors = await withPage({ count: 10, floor: 'fail', ...phone }, async ({ page, open }) => {
    await open('/marketplace.html');
    await page.locator('#popular-fallback').waitFor({ state: 'visible' });
    await page.locator('.mk-fallback-item').nth(9).waitFor();
    const w = await wide(page);
    assert.ok(w.doc <= w.win && w.body <= w.win, 'card list: ' + JSON.stringify(w));
    // the row of cards slides sideways inside itself
    const list = await page.locator('#popular-fallback-list').evaluate(el => ({ scroll: el.scrollWidth, client: el.clientWidth, overflowX: getComputedStyle(el).overflowX }));
    assert.equal(list.overflowX, 'auto');
    assert.ok(list.scroll > list.client);
  });
  assert.deepEqual(fallbackErrors, []);
});

test('MKFLOOR: a tablet and a desktop keep the scene one screen high and the card list in 3 and 5 columns', { skip }, async () => {
  for (const [width, columns] of [[768, 3], [1280, 5]]) {
    const errors = await withPage({ count: 10, floor: 'fail', viewport: { width, height: 900 } }, async ({ page, open }) => {
      await open('/marketplace.html');
      await page.locator('#popular-fallback').waitFor({ state: 'visible' });
      await page.locator('.mk-fallback-item').nth(9).waitFor();
      const count = await page.locator('#popular-fallback-list').evaluate(el => getComputedStyle(el).gridTemplateColumns.split(' ').length);
      assert.equal(count, columns, width + 'px');
    });
    assert.deepEqual(errors, []);
  }
});

/* ---------------------------------------------------------------- MKTRANS: the transition between the scene and the main menu */
// The same fake scene, now with the three calls the transition makes (beginTransition, setTransition, endTransition).
// Every frame the page draws is recorded with its progress t, so the tests read the story back without a GPU.
const FAKE_FLOOR_TR = `
export async function mountFloor(host, items, opts) {
  const log = window.__floor = { items, opts, progress: [], themes: [], paused: 0, resumed: 0, destroyed: 0, picked: [], down: 0, held: [],
    begin: [], frames: [], ended: 0, order: [] };
  window.__mounts = (window.__mounts || 0) + 1;
  const canvas = document.createElement('canvas'); canvas.setAttribute('aria-hidden', 'true'); canvas.className = 'mk-floor-canvas';
  host.append(canvas);
  return {
    setProgress(p) { log.progress.push(p); }, setTheme(dark, o) { log.themes.push([dark, o]); },
    pause() { log.paused += 1; log.order.push('pause'); }, resume() { log.resumed += 1; log.order.push('resume'); },
    destroy() { log.destroyed += 1; canvas.remove(); },
    projectPoster() { return { x: 0, y: 0, width: 10, height: 10 }; },
    pickUp(i) { log.picked.push(i); return Promise.resolve(); }, putDown() { log.down += 1; return Promise.resolve(); },
    setHeldVisible(v) { log.held.push(v); }, stats() { return {}; },
    beginTransition(from) {
      const p = Math.round(from && Number.isFinite(from.progress) ? from.progress : 0);
      log.begin.push(p); log.order.push('begin');
      return { progress: p, count: Math.min(items.length - p, 6), aspect: 0.75 };
    },
    setTransition(st, rect) { log.frames.push({ t: st.t, handoff: st.handoff, rise: st.cameraRise, lift: st.posterLift.length, rect }); log.order.push('frame'); },
    endTransition() { log.ended += 1; log.order.push('end'); },
  };
}`;

const trLog = page => page.evaluate(() => {
  const log = window.__floor;
  return log && { begin: log.begin.slice(), frames: log.frames.map(f => ({ t: f.t, handoff: f.handoff, rise: f.rise, lift: f.lift, rect: f.rect })),
    ended: log.ended, paused: log.paused, resumed: log.resumed, order: log.order.slice() };
});
const hashIs = (page, hash) => page.waitForFunction(h => location.hash === h, hash, { timeout: 6000 });
const isScene = page => page.waitForFunction(() => !document.getElementById('popular-scene').hidden && document.getElementById('all-materials').hidden, null, { timeout: 6000 });
const trIdle = page => page.waitForFunction(() => !document.body.classList.contains('mk-tr') && !document.querySelector('.mk-tr-clone'), null, { timeout: 6000 });
const noTrStyle = page => page.evaluate(() => {
  const main = document.getElementById('all-materials');
  return { layer: main.classList.contains('mk-tr-layer'), top: main.style.getPropertyValue('--mk-tr-top'), vis: main.style.visibility,
    h1: document.querySelector('#all-materials h1').style.opacity, clone: document.querySelectorAll('.mk-tr-clone').length,
    cover: document.getElementById('scene-stage').style.getPropertyValue('--mk-cover-o'), arriving: document.getElementById('open-popular').classList.contains('is-arriving'),
    bump: document.getElementById('open-popular').style.getPropertyValue('--mk-bump') };
});

test('MKTRANS: the files, the real-DOM stack icon and count in the button, no hex color', () => {
  assert.match(html, /<script src="\/marketplace-transition\.js"><\/script>/);
  assert.ok(html.indexOf('src="/marketplace-transition.js"') < html.indexOf('src="/marketplace-popular.js"'), 'the pure module loads first');
  assert.match(html, /id="mk-tr-live" role="status" aria-live="polite"/);
  assert.match(html, /id="mk-main-wood"[^>]*aria-hidden="true"/);
  assert.match(scriptSource, /className: 'mk-stack-icon'/);
  assert.match(popularSource, /scene\.pause\(\);\s*\/\/ 1\.0초/);
  const at = css.indexOf('MKTRANS:');
  assert.ok(at > 0);
  const block = css.slice(at);
  assert.doesNotMatch(block, /#[0-9a-fA-F]{3,8}\b/);
  assert.doesNotMatch(block, /rgba?\(/);
  assert.match(block, /\.mk-tr-clone/);
  assert.match(block, /prefers-reduced-motion: reduce/);
  // the scroll room after the last poster only exists when the scene can play the transition
  assert.match(css, /var\(--mk-tail, 0px\)/);
});

test('MKTRANS: the stack icon and the count are real DOM in the popular button (after the main menu opens straight away)', { skip }, async () => {
  const errors = await withPage({ count: 10, floor: 'tr' }, async ({ page, open }) => {
    await open('/marketplace.html#all');
    await page.locator('.mk-row').first().waitFor();
    assert.equal(await page.locator('#open-popular .mk-stack-icon').count(), 1);
    assert.equal(await page.locator('#open-popular .mk-count').textContent(), '10');
    assert.equal(await page.locator('#open-popular').evaluate(b => b.classList.contains('is-arriving')), false);
  });
  assert.deepEqual(errors, []);
});

test('MKTRANS: 모든 자료 찾기 plays the transition (1.1 s), then #all, focus on the title, the scene stops drawing', { skip }, async () => {
  const errors = await withPage({ count: 10, floor: 'tr' }, async ({ page, state, open }) => {
    await open('/marketplace.html');
    await page.waitForFunction(() => window.__floor);
    const started = Date.now();
    await page.locator('#open-all').click();
    // while it runs: the scene is still there, the menu is a fixed layer, the copy of the top poster flies to the button's icon
    assert.equal(await sceneShown(page), true);
    assert.notEqual(new URL(page.url()).hash, '#all', 'the address changes at the end');
    await page.waitForFunction(() => document.body.classList.contains('mk-tr') && document.getElementById('all-materials').classList.contains('mk-tr-layer'));
    assert.equal(await page.locator('#open-popular').isVisible(), true, 'the button is there to fly into');
    await page.locator('.mk-tr-clone:not([hidden])').waitFor();
    // the copy ends on the very pixels of the icon in the button
    await page.waitForFunction(() => {
      const clone = document.querySelector('.mk-tr-clone:not([hidden])'), icon = document.querySelector('#open-popular .mk-stack-icon');
      if (!clone || !icon) return false;
      const a = clone.getBoundingClientRect(), b = icon.getBoundingClientRect();
      return Math.abs(a.left - b.left) < 0.6 && Math.abs(a.top - b.top) < 0.6 && Math.abs(a.width - b.width) < 0.6 && Math.abs(a.height - b.height) < 0.6;
    }, null, { timeout: 4000 });
    await hashIs(page, '#all');
    const took = Date.now() - started;
    assert.ok(took >= 900, 'the transition takes about 1.1 s, took ' + took);
    await trIdle(page);
    assert.equal(await sceneShown(page), false);
    assert.equal(await mainShown(page), true);
    assert.equal(await page.evaluate(() => document.activeElement.tagName + ':' + document.activeElement.textContent), 'H1:모든 자료');
    assert.equal(await page.locator('#mk-tr-live').textContent(), '모든 자료');
    assert.deepEqual(await noTrStyle(page), { layer: false, top: '', vis: '', h1: '', clone: 0, cover: '', arriving: false, bump: '' });
    assert.match(await page.locator('#open-popular').textContent(), /인기 자료\s*10/);
    assert.equal(await page.locator('#open-popular').isVisible(), true);
    const log = await trLog(page);
    assert.deepEqual(log.begin, [0], 'one start, from the first poster');
    assert.equal(log.paused, 1, 'drawing stops at the end');
    assert.ok(log.ended >= 1);
    assert.ok(log.order.indexOf('end') < log.order.lastIndexOf('pause'), 'the scene is released, then paused');
    // every frame is a function of t: first 0, last 1, never going back, the hand-over happens once
    const ts = log.frames.map(f => f.t);
    assert.equal(ts[0], 0);
    assert.equal(ts.at(-1), 1);
    for (let i = 1; i < ts.length; i += 1) assert.ok(ts[i] >= ts[i - 1], 'forwards only');
    assert.ok(ts.length >= 10, 'frames: ' + ts.length);
    assert.equal(log.frames.filter((f, i) => i && f.handoff !== log.frames[i - 1].handoff).length, 1);
    assert.equal(log.frames.at(-1).rise, 1);
    assert.equal(log.frames[0].lift, 6, 'six posters make the pile');
    assert.equal(state.floorRequests, 1);
  });
  assert.deepEqual(errors, []);
});

test('MKTRANS: 인기 자료 pill goes back the same story: first frame drawn first, resume(), the last poster seen, focus and reading', { skip }, async () => {
  const errors = await withPage({ count: 10, floor: 'tr' }, async ({ page, open }) => {
    await open('/marketplace.html');
    await page.waitForFunction(() => window.__floor);
    await page.evaluate(() => window.scrollTo(0, innerHeight * 0.8 * 3));
    await page.waitForFunction(() => document.getElementById('scene-rank').textContent === '04 / 10');
    await page.locator('#open-all').click();
    await hashIs(page, '#all');
    await trIdle(page);
    const forward = await trLog(page);
    assert.deepEqual(forward.begin, [3], 'the pile starts from the poster the visitor stood at');
    await page.locator('#open-popular').click();
    await isScene(page);
    await trIdle(page);
    const log = await trLog(page);
    assert.deepEqual(log.begin, [3, 3], 'back stands at the same poster');
    assert.ok(log.resumed >= 1, 'the scene is resumed');
    const back = log.frames.slice(forward.frames.length);
    assert.equal(back[0].t, 1, 'the first frame is drawn at the end state before it starts');
    assert.equal(back.at(-1).t, 0);
    for (let i = 1; i < back.length; i += 1) assert.ok(back[i].t <= back[i - 1].t, 'backwards only');
    const order = log.order.slice(forward.order.length);
    assert.ok(order.indexOf('resume') < order.indexOf('frame'), 'resume() comes before the first frame');
    assert.equal(await page.locator('#scene-rank').textContent(), '04 / 10');
    assert.equal(await page.locator('#open-popular').isHidden(), true, 'the pill is for coming back');
    assert.equal(new URL(page.url()).hash, '');
    assert.equal(await page.evaluate(() => document.activeElement.className + '|' + document.activeElement.textContent), 'mk-index-btn|4위 인기 자료 4');
    assert.equal(await page.locator('#mk-tr-live').textContent(), '인기 자료, 4위, 인기 자료 4');
    assert.deepEqual(await noTrStyle(page), { layer: false, top: '', vis: '', h1: '', clone: 0, cover: '', arriving: false, bump: '' });
    // the same place again: the page scroll is where poster 4 is
    const place = await page.evaluate(() => scrollY / (innerHeight * 0.8));
    assert.ok(Math.abs(place - 3) < 0.05, 'scroll place ' + place);
  });
  assert.deepEqual(errors, []);
});

test('MKTRANS: the back button plays it backwards too', { skip }, async () => {
  const errors = await withPage({ count: 10, floor: 'tr' }, async ({ page, open }) => {
    await open('/marketplace.html');
    await page.waitForFunction(() => window.__floor);
    await page.locator('#open-all').click();
    await hashIs(page, '#all');
    await trIdle(page);
    await page.goBack();
    await isScene(page);
    await trIdle(page);
    const log = await trLog(page);
    assert.deepEqual(log.begin, [0, 0], 'a first visit goes back to the first poster');
    assert.equal(log.frames.at(-1).t, 0);
    assert.equal(new URL(page.url()).hash, '');
    assert.equal(await page.locator('#scene-rank').textContent(), '01 / 10');
  });
  assert.deepEqual(errors, []);
});

test('MKTRANS: pressing 모든 자료 찾기 again while it plays is ignored: one start, one #all, one history step', { skip }, async () => {
  const errors = await withPage({ count: 10, floor: 'tr' }, async ({ page, open }) => {
    await open('/marketplace.html');
    await page.waitForFunction(() => window.__floor);
    const before = await page.evaluate(() => history.length);
    await page.locator('#open-all').click();
    await page.waitForTimeout(150);
    await page.locator('#open-all').click({ force: true });
    await page.locator('#open-all').click({ force: true });
    await hashIs(page, '#all');
    await trIdle(page);
    const log = await trLog(page);
    assert.equal(log.begin.length, 1, 'one start only');
    assert.equal(await page.evaluate(() => history.length), before + 1, 'one history step');
    assert.equal(log.frames.at(-1).t, 1);
  });
  assert.deepEqual(errors, []);
});

test('MKTRANS: another request while it plays jumps it to its end first, then is handled once', { skip }, async () => {
  const errors = await withPage({ count: 10, floor: 'tr' }, async ({ page, open }) => {
    await open('/marketplace.html');
    await page.waitForFunction(() => window.__floor);
    await page.locator('#open-all').click();
    await page.waitForFunction(() => document.body.classList.contains('mk-tr'));
    await page.waitForTimeout(200);
    // the top bar's pill (visible for the flight) asks for the scene while the scene is leaving
    await page.locator('#open-popular').click();
    await page.waitForFunction(() => window.__floor.begin.length === 2);
    const mid = await trLog(page);
    assert.ok(mid.frames.some(f => f.t === 1), 'the first one was jumped to its end state');
    assert.equal(new URL(page.url()).hash, '', 'the address is the scene again');
    await isScene(page);
    await trIdle(page);
    const log = await trLog(page);
    assert.deepEqual(log.begin, [0, 0]);
    assert.equal(log.frames.at(-1).t, 0);
    assert.equal(await page.locator('#scene-rank').textContent(), '01 / 10');
  });
  assert.deepEqual(errors, []);
});

test('MKTRANS: a window size change or a hidden tab jumps the transition to its end', { skip }, async () => {
  const errors = await withPage({ count: 10, floor: 'tr' }, async ({ page, open }) => {
    await open('/marketplace.html');
    await page.waitForFunction(() => window.__floor);
    await page.locator('#open-all').click();
    await page.waitForFunction(() => document.body.classList.contains('mk-tr'));
    await page.setViewportSize({ width: 1000, height: 700 });
    await hashIs(page, '#all');
    await trIdle(page);
    assert.equal(await mainShown(page), true);
    assert.equal((await trLog(page)).frames.at(-1).t, 1);
    // a hidden tab (the visibility event is faked: the page is told it is hidden)
    await page.goBack();
    await isScene(page);
    await trIdle(page);
    await page.locator('#open-all').click();
    await page.waitForFunction(() => document.body.classList.contains('mk-tr'));
    await page.evaluate(() => {
      Object.defineProperty(document, 'hidden', { configurable: true, get: () => true });
      document.dispatchEvent(new Event('visibilitychange'));
    });
    await hashIs(page, '#all');
    await trIdle(page);
    assert.equal(await mainShown(page), true);
  });
  assert.deepEqual(errors, []);
});

test('MKTRANS: scrolling past the last poster: let go at 0.4 and it goes back to 0, at 0.6 it goes on to the end', { skip }, async () => {
  const errors = await withPage({ count: 10, floor: 'tr' }, async ({ page, open }) => {
    await open('/marketplace.html');
    await page.waitForFunction(() => window.__floor);
    // 60svh more scroll after the last poster
    const sizes = await page.evaluate(() => ({ section: document.getElementById('popular-scene').offsetHeight, vh: innerHeight }));
    assert.ok(Math.abs(sizes.section - (sizes.vh * (1 + 9 * 0.8 + 0.6))) < 2, 'section ' + sizes.section);
    const lastAt = sizes.vh * 0.8 * 9, tail = sizes.vh * 0.6;
    // 0.4: stops (150 ms), goes back to 0 in 0.3 s
    await page.evaluate(y => window.scrollTo({ top: y, behavior: 'instant' }), lastAt + tail * 0.4);
    await page.waitForFunction(() => window.__floor.frames.length > 0 && window.__floor.frames.at(-1).t > 0.3);
    const mid = await trLog(page);
    assert.ok(Math.abs(mid.frames.find(f => f.t > 0.3).t - 0.4) < 0.02, 'the scroll amount is t');
    assert.deepEqual(mid.begin, [9], 'it starts from the last poster');
    await trIdle(page);
    assert.equal(await sceneShown(page), true);
    assert.equal(await mainShown(page), false);
    assert.equal(new URL(page.url()).hash, '');
    assert.equal((await trLog(page)).frames.at(-1).t, 0);
    assert.ok(Math.abs(await page.evaluate(() => scrollY) - lastAt) < 2, 'back on the last poster');
    assert.equal(await page.locator('#open-popular').isHidden(), true);
    assert.equal(await page.locator('#scene-rank').textContent(), '10 / 10');
    // 0.6: goes on to the end by itself
    await page.evaluate(y => window.scrollTo({ top: y, behavior: 'instant' }), lastAt + tail * 0.6);
    await hashIs(page, '#all');
    await trIdle(page);
    assert.equal(await sceneShown(page), false);
    assert.equal(await mainShown(page), true);
    assert.equal(await page.evaluate(() => scrollY), 0, 'the top of the main menu');
    assert.equal((await trLog(page)).frames.at(-1).t, 1);
    assert.equal(await page.evaluate(() => document.activeElement.textContent), '모든 자료');
    // scrolling all the way is the same as the button
    await page.goBack();
    await isScene(page);
    await trIdle(page);
    await page.evaluate(y => window.scrollTo({ top: y, behavior: 'instant' }), lastAt + tail);
    await hashIs(page, '#all');
    assert.equal(await mainShown(page), true);
  });
  assert.deepEqual(errors, []);
});

test('MKTRANS: 3 materials play it too, from the first poster', { skip }, async () => {
  const errors = await withPage({ count: 3, floor: 'tr' }, async ({ page, open }) => {
    await open('/marketplace.html');
    await page.waitForFunction(() => window.__floor);
    await page.locator('#open-all').click();
    await hashIs(page, '#all');
    await trIdle(page);
    const log = await trLog(page);
    assert.deepEqual(log.begin, [0]);
    assert.equal(log.frames[0].lift, 3, 'a pile of three');
    assert.match(await page.locator('#open-popular').textContent(), /인기 자료\s*3/);
  });
  assert.deepEqual(errors, []);
});

test('MKTRANS: reduced motion: no scene module, no transition, the list and the main menu change at once', { skip }, async () => {
  const errors = await withPage({ count: 10, floor: 'tr', reducedMotion: 'reduce' }, async ({ page, state, open }) => {
    await open('/marketplace.html');
    await page.locator('#popular-fallback').waitFor({ state: 'visible' });
    assert.equal(state.floorRequests, 0);
    await page.locator('#open-all-fallback').click();
    await page.locator('.mk-row').first().waitFor();
    assert.equal(await page.locator('#popular-fallback').isHidden(), true);
    assert.equal(await page.evaluate(() => document.body.classList.contains('mk-tr') || document.querySelectorAll('.mk-tr-clone').length > 0), false);
    assert.equal(await page.evaluate(() => typeof window.__floor), 'undefined');
    assert.match(await page.locator('#open-popular').textContent(), /인기 자료\s*10/);
    // the pill goes back without a transition too
    await page.locator('#open-popular').click();
    await page.locator('#popular-fallback').waitFor({ state: 'visible' });
    assert.equal(await page.evaluate(() => document.querySelectorAll('.mk-tr-clone').length), 0);
  });
  assert.deepEqual(errors, []);
});

test('MKTRANS: the skip link is still at once, with no transition', { skip }, async () => {
  const errors = await withPage({ count: 10, floor: 'tr' }, async ({ page, open }) => {
    await open('/marketplace.html');
    await page.waitForFunction(() => window.__floor);
    await page.locator('#skip-all').focus();
    await page.keyboard.press('Enter');
    await page.waitForFunction(() => !document.getElementById('all-materials').hidden && document.getElementById('popular-scene').hidden);
    assert.equal(await page.evaluate(() => document.activeElement.id), 'all-materials');
    assert.deepEqual((await trLog(page)).begin, [], 'the scene was not asked to play anything');
  });
  assert.deepEqual(errors, []);
});

test('MKTRANS: a phone (390) plays it without sideways scroll; the pile flies into the Menu button', { skip }, async () => {
  const errors = await withPage({ count: 10, floor: 'tr', viewport: { width: 390, height: 844 } }, async ({ page, open }) => {
    await open('/marketplace.html');
    await page.waitForFunction(() => window.__floor);
    const wide = () => page.evaluate(() => ({ doc: document.documentElement.scrollWidth, win: innerWidth }));
    await page.locator('#open-all').click();
    await page.locator('.mk-tr-clone:not([hidden])').waitFor();
    const during = await wide();
    assert.ok(during.doc <= during.win, 'during: ' + JSON.stringify(during));
    // the Menu button is on the screen (the top bar sticks for the flight) and the copy goes to it
    const menu = await page.locator('#open-sheet').boundingBox();
    assert.ok(menu && menu.y >= 0 && menu.y < 120, JSON.stringify(menu));
    await hashIs(page, '#all');
    await trIdle(page);
    const after = await wide();
    assert.ok(after.doc <= after.win, 'after: ' + JSON.stringify(after));
    await page.goBack();
    await isScene(page);
    await trIdle(page);
    const back = await wide();
    assert.ok(back.doc <= back.win, 'back: ' + JSON.stringify(back));
    assert.equal(await page.locator('#scene-rank').textContent(), '01 / 10');
  });
  assert.deepEqual(errors, []);
});

test('MKTRANS: the wood backdrop of the main menu is only kept in the dark theme', { skip }, async () => {
  const errors = await withPage({ count: 10, floor: 'tr' }, async ({ page, open }) => {
    await open('/marketplace.html#all');
    await page.locator('.mk-row').first().waitFor();
    assert.equal(await page.locator('#mk-main-wood').evaluate(e => getComputedStyle(e).opacity), '0', 'light: none');
    assert.equal(await page.evaluate(() => document.getElementById('mk-main-wood').style.backgroundImage === ''), true, 'light: not even drawn');
    await page.locator('#theme-toggle').click();
    await page.waitForFunction(() => document.documentElement.dataset.theme === 'dark');
    await page.waitForFunction(() => document.getElementById('mk-main-wood').classList.contains('is-on'));
    await page.waitForFunction(() => getComputedStyle(document.getElementById('mk-main-wood')).opacity === '0.22');
    assert.match(await page.evaluate(() => document.getElementById('mk-main-wood').style.backgroundImage), /^url\("data:image\/jpeg/);
    const box = await page.locator('#mk-main-wood').boundingBox();
    assert.equal(box.y, 0, 'it starts at the very top of the page');
    assert.match(await page.locator('#mk-main-wood').evaluate(e => getComputedStyle(e).backgroundSize), /^420px/);
    assert.equal(await page.locator('#mk-main-wood').evaluate(e => getComputedStyle(e).pointerEvents), 'none');
  });
  assert.deepEqual(errors, []);
});

test('boot: the three start calls are sent together, and the popular button waits for all of them', { skip }, async () => {
  const errors = await withPage({ count: 10, floor: 'tr' }, async ({ page, state, open }) => {
    let release;
    state.gate = { '/api/marketplace/reports': new Promise(resolve => { release = resolve; }) };
    await open('/marketplace.html#all');
    // the report answer is held back; the other two groups were not waiting for it
    const asked = path => state.calls.some(call => call.path === path);
    for (let i = 0; i < 100 && !(asked('/api/marketplace/payments/config') && asked('/api/marketplace/reports') && asked('/api/marketplace/featured')); i++) await page.waitForTimeout(20);
    assert.ok(asked('/api/marketplace/payments/config'), 'payment config asked while the report answer is pending');
    assert.ok(asked('/api/marketplace/popular') && asked('/api/marketplace/featured'), 'popular and featured asked while the report answer is pending');
    assert.equal(asked('/api/marketplace/search'), false, 'the list search waits for the three groups');
    await page.waitForTimeout(300);   // popular has answered by now
    assert.equal(await page.locator('#open-popular').isHidden(), true, 'the popular button is not shown before the popular screen is ready');
    release();
    await page.locator('.mk-row').first().waitFor();
    assert.equal(await page.locator('#open-popular').isVisible(), true);
    assert.equal(await page.locator('#open-popular .mk-count').textContent(), '10');
  });
  assert.deepEqual(errors, []);
});
