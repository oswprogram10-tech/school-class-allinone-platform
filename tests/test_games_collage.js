'use strict';
// GMCOLLAGE: the game console's "all games" collage and the plain share / management page. Local synthetic pages only (every API call is answered by
// tests/games_hall_fixture.js and the corridor scene is replaced by a fake), so there is no WebGL, no Firebase, no network and no deployment here.
// The first half is pure Node (classification, layouts, filters); the second half needs playwright (NODE_PATH) and a Chromium, like the other browser tests.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { makeGames, withPage, root } = require('./games_hall_fixture.js');

let playwright = null;
try { playwright = require('playwright'); } catch { /* the pure checks below still run */ }
const browserTest = (name, fn) => test(name, { skip: playwright ? false : 'playwright is not installed', timeout: 120000 }, fn);

const site = path.join(root, 'cloud', 'site');
const collage = require(path.join(site, 'games-collage.js'));
const css = fs.readFileSync(path.join(site, 'cloud-games.css'), 'utf8');
const source = fs.readFileSync(path.join(site, 'games-collage.js'), 'utf8');
const html = fs.readFileSync(path.join(site, 'cloud-games.html'), 'utf8');
const ui = fs.readFileSync(path.join(site, 'cloud-games-ui.js'), 'utf8');

// ---- fixtures
const items = (spec, start = 0) => spec.flatMap(([mode, count], g) => Array.from({ length: count }, (_, i) => ({ key: mode + ':' + (start + g * 100 + i), mode, title: mode + ' ' + i })));
const groupsOf = list => collage.groupItems(list).map(group => ({ key: group.key, count: group.count, items: group.items.map(item => ({ key: item.key })) }));

// ---- WCAG contrast (same helpers as the other UI tests)
const lum = ([r, g, b]) => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x + 0.05) / (y + 0.05); };
const parse = text => {
  const m = text.replace(/^color\(srgb/, '').match(/[\d.]+/g).map(Number);
  const k = text.startsWith('color(') ? 255 : 1;
  return [m[0] * k, m[1] * k, m[2] * k, m.length >= 4 ? m[3] : 1];
};
const over = (fg, bg) => [0, 1, 2].map(i => fg[i] * fg[3] + bg[i] * (1 - fg[3]));
async function colorOf(page, selector, prop = 'color') {
  const text = await page.evaluate(([sel, p]) => {
    const node = document.querySelector(sel);
    if (!node) return null;
    const ctx = document.createElement('canvas').getContext('2d');
    ctx.fillStyle = '#000';
    ctx.fillStyle = getComputedStyle(node)[p];
    return ctx.fillStyle;
  }, [selector, prop]);
  assert.ok(text, 'no element ' + selector);
  return text.startsWith('#') ? [parseInt(text.slice(1, 3), 16), parseInt(text.slice(3, 5), 16), parseInt(text.slice(5, 7), 16), 1] : parse(text);
}
const varColor = (page, name) => page.evaluate(n => {
  const ctx = document.createElement('canvas').getContext('2d'); ctx.fillStyle = getComputedStyle(document.body).getPropertyValue(n).trim() || '#000'; return ctx.fillStyle;
}, name).then(text => [parseInt(text.slice(1, 3), 16), parseInt(text.slice(3, 5), 16), parseInt(text.slice(5, 7), 16), 1]);

// ---- the browser fixture: 9 games for the class (even = built-in, odd = installed), 2 catalog entries, 2 shares, 1 built-in that is not added yet
function world(extra = {}) {
  const games = makeGames(9, [1]);
  const builtinCatalog = games.filter(g => g.is_builtin).map(g => ({ id: g.id, title: g.title, runtime_type: g.runtime_type, content_mode: Boolean(g.content_mode), in_library: true, description: g.description }))
    .concat([{ id: 'extra-b', title: '담지 않은 기본 게임', runtime_type: 'static', content_mode: false, in_library: false, description: '합성 기본 게임' }]);
  const catalog = [
    { id: 'cat-1', name: '카탈로그 퍼즐', category: '퍼즐', version: '1.0.0', description: '합성 카탈로그 설명', can_install: true, runtime_type: 'static', grade_band: '3학년', subject: '과학', has_rollback: true },
    { id: 'cat-2', name: '검토 중 게임', category: '퍼즐', version: '1.0.0', description: '', can_install: false, requires_operator_approval: true, runtime_type: 'static', unavailable_reason: '운영자 확인 후 이용할 수 있습니다.' },
  ];
  const shares = [
    { id: 'sh-1', title: '공유 게임 하나', version: '1.0.0', runtime_type: 'static', grade_band: '4학년', subject: '수학', description: '공유 설명', tags: ['곱셈'], is_owner: false },
    { id: 'sh-2', title: '내가 올린 게임', version: '1.0.0', runtime_type: 'static', grade_band: '5학년', subject: '국어', description: '', is_owner: true },
  ];
  return { games, builtinCatalog, catalog, shares, corridor: 'fake', ...extra };
}
const ready = page => page.waitForFunction(() => window.CloudGamesOps && window.CloudGamesOps.attached && window.GamesCollageUI && (window.__gmCollage || window.GameConsoleUI.current() === 'manage' || window.GameConsoleUI.current() === 'operation' || document.body.classList.contains('gm-list')), null, { timeout: 15000 });
const settle = (page, ms = 700) => page.waitForTimeout(ms);
const model = page => page.evaluate(() => window.GamesCollageUI.model);
const stateOf = page => page.evaluate(() => window.__gmCollage.state());

// ===================================================================== pure
test('classify: gameMode results become the four play-style names', () => {
  assert.equal(collage.classify({ content_mode: true, runtime_type: 'content-game' }), '문항 활동');
  assert.equal(collage.classify({ runtime_type: 'bundled-engine' }), '함께 하는 게임');
  assert.equal(collage.classify({ runtime_type: 'server' }), '함께 하는 게임');
  assert.equal(collage.classify({ runtime_type: 'static' }), '브라우저 게임');
  assert.equal(collage.classify({}), '기타');
  assert.equal(collage.classify({ mode: '' }), '기타');
  assert.equal(collage.classify({ runtime_type: 'something-new' }), '기타');
  assert.equal(collage.classify('content'), '문항 활동');
  assert.equal(collage.classify('server'), '함께 하는 게임');
  assert.equal(collage.classify('static'), '브라우저 게임');
  assert.equal(collage.classify(''), '기타');
  assert.equal(collage.classify(null), '기타');
  assert.equal(collage.classify({ mode: 'together' }), '함께 하는 게임');
  assert.equal(collage.classify({ content_mode: true, mode: 'browser' }), '문항 활동', 'content comes first, like gameMode');
});

test('groups: the first three names always show, the fourth only when something is in it; the superscript is the count; the order is the linear order', () => {
  const list = [...items([['together', 3], ['browser', 5], ['content', 2]])];
  const groups = collage.groupItems(list);
  assert.deepEqual(groups.map(g => g.name), ['함께 하는 게임', '브라우저 게임', '문항 활동']);
  assert.deepEqual(groups.map(g => g.count), [3, 5, 2]);
  const withOther = collage.groupItems([...list, { key: 'x', mode: '' }]);
  assert.deepEqual(withOther.map(g => g.name), ['함께 하는 게임', '브라우저 게임', '문항 활동', '기타']);
  assert.equal(withOther[3].count, 1);
  const empty = collage.groupItems([]);
  assert.deepEqual(empty.map(g => g.count), [0, 0, 0], 'zero games: three names, no 기타');
  // a mixed input order: the order of the collage (= Tab order) is the group order, the input order inside a group
  const mixed = [{ key: 'b1', mode: 'browser' }, { key: 't1', mode: 'together' }, { key: 'c1', mode: 'content' }, { key: 'b2', mode: 'browser' }, { key: 'o1', mode: '' }, { key: 't2', mode: 'together' }];
  assert.deepEqual(collage.orderOf(mixed).map(i => i.key), ['t1', 't2', 'b1', 'b2', 'c1', 'o1']);
});

test('scatterLayout: the same seed gives the same places, nothing overlaps, everything stays on the board', () => {
  for (const count of [5, 12, 40, 90]) {
    const list = items([['together', Math.ceil(count * 0.3)], ['browser', Math.ceil(count * 0.5)], ['content', Math.floor(count * 0.2)], ['', 3]]);
    const groups = groupsOf(list), size = collage.boardSize(list.length);
    const a = collage.scatterLayout(groups, 20261122, size), b = collage.scatterLayout(groups, 20261122, size), c = collage.scatterLayout(groups, 7, size);
    assert.deepEqual(a, b, count + ': same seed, same places');
    assert.notDeepEqual(a.items, c.items, count + ': another seed, other places');
    const keys = Object.keys(a.items);
    assert.equal(keys.length, list.length);
    assert.ok(a.overlap <= 0.02, count + ': picture overlap ' + a.overlap);
    const boxes = [...keys.map(k => a.items[k]), ...Object.values(a.labels)];
    for (const box of boxes) assert.ok(box.x >= 0 && box.y >= 0 && box.x + box.w <= size.width && box.y + box.h <= size.height, count + ': on the board');
    for (let i = 0; i < boxes.length; i += 1) for (let j = i + 1; j < boxes.length; j += 1) assert.equal(collage.overlapArea(boxes[i], boxes[j]), 0, count + ': no overlap including the names');
    assert.ok(new Set(keys.map(k => a.items[k].size)).size === 3 || count < 10, count + ': three picture sizes');
  }
  // a phone scales the pictures and the board down together and still has no overlap
  for (const count of [6, 45]) {
    const list = items([['together', Math.ceil(count * 0.3)], ['browser', Math.ceil(count * 0.5)], ['content', Math.floor(count * 0.2)]]);
    const small = collage.scatterLayout(groupsOf(list), 20261122, collage.boardSize(list.length, 0.7), 0.7), full = collage.scatterLayout(groupsOf(list), 20261122, collage.boardSize(list.length));
    assert.ok(small.width < full.width && small.overlap <= 0.02, count + ': phone board is smaller with no overlap');
    const widest = Math.max(...Object.values(small.items).map(b => b.w)); assert.ok(widest <= Math.round(collage.SIZES[2].w * 0.7));
    const boxes = [...Object.values(small.items), ...Object.values(small.labels)];
    for (let i = 0; i < boxes.length; i += 1) for (let j = i + 1; j < boxes.length; j += 1) assert.equal(collage.overlapArea(boxes[i], boxes[j]), 0, count + ': phone: no overlap including the names');
  }
  // the board is about three times the area the games need
  const size = collage.boardSize(40);
  assert.ok(size.width * size.height >= 40 * 300 * 260 * 2.9 && size.width * size.height <= 40 * 300 * 260 * 3.2);
  assert.ok(collage.boardSize(0).width >= 1200 && collage.boardSize(1).height >= 800, 'a small board is still a board');
  // pictures of one play style gather around their name
  const list = items([['together', 6], ['browser', 6], ['content', 6]]);
  const layout = collage.scatterLayout(groupsOf(list), 1, collage.boardSize(18));
  const centre = box => [box.x + box.w / 2, box.y + box.h / 2];
  for (const mode of ['together', 'browser', 'content']) {
    const [lx, ly] = centre(layout.labels[mode]);
    const dist = box => Math.hypot(centre(box)[0] - lx, centre(box)[1] - ly);
    const own = list.filter(i => i.mode === mode).map(i => dist(layout.items[i.key]));
    const other = list.filter(i => i.mode !== mode).map(i => dist(layout.items[i.key]));
    assert.ok(Math.max(...own) < Math.max(...other), mode + ': its pictures stay closer than the others on average');
  }
});

test('linearLayout: one band per play style in the fixed order, a name above each band, wrapping at the width', () => {
  const list = items([['together', 4], ['browser', 9], ['content', 2]]);
  const groups = groupsOf(list);
  const wide = collage.linearLayout(groups, 1280), narrow = collage.linearLayout(groups, 390);
  const ys = mode => list.filter(i => i.mode === mode).map(i => wide.items[i.key].y);
  assert.ok(wide.labels.together.y < Math.min(...ys('together')) && Math.max(...ys('together')) < wide.labels.browser.y, 'together above browser');
  assert.ok(wide.labels.browser.y < Math.min(...ys('browser')) && Math.max(...ys('browser')) < wide.labels.content.y, 'browser above content');
  assert.ok(Math.min(...ys('content')) > wide.labels.content.y);
  for (const layout of [wide, narrow]) {
    for (const box of Object.values(layout.items)) assert.ok(box.x >= 0 && box.x + box.w <= layout.width, 'inside the width ' + layout.width);
    const boxes = Object.values(layout.items);
    for (let i = 0; i < boxes.length; i += 1) for (let j = i + 1; j < boxes.length; j += 1) assert.equal(collage.overlapArea(boxes[i], boxes[j]), 0);
  }
  assert.ok(narrow.cols >= 1 && narrow.cols < wide.cols, 'fewer columns on a phone');
  assert.ok(narrow.height > wide.height, 'a phone is taller');
  // inside a band the pictures run left to right in the input order
  const together = list.filter(i => i.mode === 'together').map(i => wide.items[i.key]);
  assert.deepEqual(together.map(b => b.x), [...together.map(b => b.x)].sort((a, b) => a - b));
  const nothing = collage.linearLayout(collage.groupItems([]).map(g => ({ key: g.key, count: 0, items: [] })), 800);
  assert.ok(nothing.height > 0 && Object.keys(nothing.items).length === 0);
});

test('matches: source, grade, subject, play style, "my games only" and the search text', () => {
  const g = { key: 'a', source: 'builtin', mode: 'together', grade: '4학년', subject: '수학', mine: true, title: '분수 스피드', description: '분수를 빨리', search: '분수 스피드\u0001분수를 빨리' };
  const m = (c) => collage.matches(g, c);
  assert.equal(m({}), true);
  assert.equal(m({ source: 'all' }), true);
  assert.equal(m({ source: 'builtin' }), true); assert.equal(m({ source: 'shared' }), false); assert.equal(m({ source: 'catalog' }), false);
  assert.equal(m({ grade: '4학년' }), true); assert.equal(m({ grade: '3학년' }), false);
  assert.equal(m({ subject: '수학' }), true); assert.equal(m({ subject: '과학' }), false);
  assert.equal(m({ mode: 'together' }), true); assert.equal(m({ mode: 'browser' }), false);
  assert.equal(m({ mine: true }), true); assert.equal(collage.matches({ ...g, mine: false }, { mine: true }), false);
  assert.equal(m({ query: '분수' }), true); assert.equal(m({ query: '  빨리 ' }), true); assert.equal(m({ query: '없는말' }), false);
  assert.equal(m({ source: 'builtin', grade: '4학년', mine: true, query: '스피드' }), true);
  assert.equal(collage.matches({ ...g, mode: '' }, { mode: 'together' }), false);
  assert.equal(collage.matches({ ...g, source: 'own' }, { source: 'all' }), true, 'an installed game with no origin shows under "all"');
});

test('texts: caption, clock, count line, addresses', () => {
  assert.equal(collage.captionText({ title: '분수 스피드', grade: '4학년', subject: '수학', source: 'builtin', mine: true }, 12), '12 · 분수 스피드 · 4학년 수학 · 기본 제공 · 내 게임');
  assert.equal(collage.captionText({ title: '이름만', source: 'shared', mine: false }, 3), '3 · 이름만 · 교사 공유');
  assert.equal(collage.captionText({ title: '내 것', source: 'own', mine: true }, 1), '1 · 내 것 · 내 게임');
  assert.equal(collage.clockText(new Date(2026, 10, 22, 9, 5)), '09:05');
  assert.equal(collage.footText(32), '게임 32개 · 끌어서 둘러보기');
  const view = hash => collage.addressView(hash);
  assert.equal(view(''), 'operation'); assert.equal(view('#operation'), 'operation'); assert.equal(view('#explore'), 'explore'); assert.equal(view('#all'), 'explore');
  assert.equal(view('#library'), 'library'); assert.equal(view('#manage'), 'manage'); assert.equal(view('#share'), 'manage'); assert.equal(view('#server-submissions'), 'manage'); assert.equal(view('#nothing'), 'operation');
});

test('static checks: three new hex colors, no theme store, no tabs row, scripts and addresses in place', () => {
  const block = css.slice(css.indexOf('/* GMCOLLAGE'));
  const hexes = block.match(/#[0-9a-fA-F]{3,8}\b/g) || [];
  assert.equal(hexes.length, 3, 'three new hex colors: paper, ink, line');
  for (const name of ['--gm-paper', '--gm-ink', '--gm-line']) assert.match(block, new RegExp(name + '\\s*:\\s*#[0-9a-fA-F]{6}\\s*;'), name);
  assert.doesNotMatch(source, /#[0-9a-fA-F]{3,8}\b/, 'the script invents no color');
  assert.doesNotMatch(source, /thinkgrow-theme|localStorage|sessionStorage/, 'the collage never reads or writes the theme store');
  assert.doesNotMatch(source, /\bimport\s*\(|https?:\/\/(?!www\.w3\.org\/2000\/svg)/, 'no library and no outside address (only the SVG namespace name)');
  assert.doesNotMatch(source, /theme:\s*'corridor'/, 'the collage and lightbox never use the dark corridor poster');
  assert.match(source, /theme:\s*'light'/, 'they use the light poster');
  assert.match(html, /class="gm-brand"[^>]*aria-label="[^"]+"[^>]*title="[^"]+"[^>]*>[^]*?생각쑥쑥/, 'the brand link says where it goes');
  assert.match(html, /<script defer src="\/games-collage\.js"><\/script>/);
  assert.doesNotMatch(html, /data-console-tab|console-tabs|id="tab-/, 'the row of four tabs is gone');
  assert.doesNotMatch(ui, /data-console-tab|\[role="tab"\]/);
  assert.match(ui, /popstate/); assert.match(ui, /pushState/);
  assert.match(block, /word-break:\s*keep-all/, 'Korean titles keep their words');
  // wide tracking and capitals stay on the small labels (tags, count line, section captions); never on game names or button text
  for (const [, selector, rule] of [...block.matchAll(/([^{}]+)\{([^{}]*letter-spacing:\s*\.(?:0[6-9]|1\d|2\d)em[^{}]*)\}/g)]) {
    assert.doesNotMatch(selector, /\.gm-item(?![^,]*tag)|\.gm-cap|\.gm-pill|\.gm-switch|\.gm-lb h2|button|\.gm-lb-desc/, 'no wide tracking on: ' + selector.trim());
  }
  assert.doesNotMatch(block, /text-transform:\s*uppercase/, 'no forced capitals');
});

// ===================================================================== browser
browserTest('addresses: none and #operation = corridor; #explore and #all = collage; #library = collage + my games only; #manage and the old #share = management page', async () => {
  const cases = [
    ['/cloud-games.html', 'operation', false], ['/cloud-games.html#operation', 'operation', false], ['/cloud-games.html#explore', 'explore', false], ['/cloud-games.html#all', 'explore', false],
    ['/cloud-games.html#library', 'library', true], ['/cloud-games.html#manage', 'manage', false], ['/cloud-games.html?class_id=c1#share', 'manage', false], ['/cloud-games.html#server-submissions', 'manage', false],
  ];
  for (const [url, view, mine] of cases) {
    await withPage(playwright, { url, ...world() }, async (page, state) => {
      await page.waitForFunction(() => window.CloudGamesOps && window.CloudGamesOps.attached, null, { timeout: 15000 });
      await settle(page, 900);
      const seen = await page.evaluate(() => ({
        view: window.GameConsoleUI.current(), body: document.body.className, bar: getComputedStyle(document.getElementById('gm-bar')).display, hall: document.body.classList.contains('hall-on'),
        collage: document.getElementById('gm-collage') && getComputedStyle(document.getElementById('gm-collage')).display, manage: getComputedStyle(document.getElementById('panel-manage')).display,
        mine: document.getElementById('gm-mine-only').checked, tabs: document.querySelectorAll('[role="tab"], .console-tabs').length, items: document.querySelectorAll('.gm-item').length,
        shareTop: Math.round(document.getElementById('share').getBoundingClientRect().top),
      }));
      assert.equal(seen.view, view, url);
      assert.equal(seen.tabs, 0, 'no tab row');
      if (view === 'operation') { assert.equal(seen.bar, 'none'); assert.equal(seen.hall, true); assert.equal(seen.items, 0, 'the collage is not even mounted'); }
      else if (view === 'manage') {
        assert.notEqual(seen.bar, 'none'); assert.equal(seen.manage !== 'none', true); assert.match(seen.body, /gm-light/); assert.doesNotMatch(seen.body, /gm-collage/);
        if (/share|server-submissions/.test(url)) assert.ok(seen.shareTop < 400 || url.includes('server'), '#share scrolls to the share form, top at ' + seen.shareTop);
      } else {
        assert.notEqual(seen.bar, 'none'); assert.match(seen.body, /gm-light/); assert.match(seen.body, /gm-collage/); assert.equal(seen.mine, mine, url + ' my games only');
        assert.ok(seen.items > 8, 'games are on the board');
        assert.equal(seen.manage, 'none');
      }
      assert.deepEqual(state.errors, [], url);
    });
  }
});

browserTest('moving between screens pushes history; back returns to the screen before; refresh stays on the address', async () => {
  await withPage(playwright, { url: '/cloud-games.html#operation', ...world() }, async (page) => {
    await ready(page);
    await settle(page);
    const before = await page.evaluate(() => history.length);
    await page.locator('#hall-explore').click();
    await page.waitForFunction(() => window.GameConsoleUI.current() === 'explore');
    await ready(page); await settle(page, 400);
    await page.locator('#gm-to-manage').click();
    await page.waitForFunction(() => window.GameConsoleUI.current() === 'manage');
    assert.equal(await page.evaluate(() => location.hash), '#manage');
    assert.ok(await page.evaluate(() => history.length) >= before + 2, 'each move is a history entry');
    await page.goBack();
    await page.waitForFunction(() => window.GameConsoleUI.current() === 'explore');
    assert.equal(await page.evaluate(() => location.hash), '#explore');
    assert.equal(await page.locator('#gm-collage').isVisible(), true);
    await page.goBack();
    await page.waitForFunction(() => window.GameConsoleUI.current() === 'operation');
    assert.equal(await page.evaluate(() => document.body.classList.contains('hall-on')), true, 'the corridor is back');
    await page.goForward();
    await page.waitForFunction(() => window.GameConsoleUI.current() === 'explore');
    await page.reload();
    await ready(page);
    assert.equal(await page.evaluate(() => window.GameConsoleUI.current()), 'explore', 'a refresh follows the address');
  });
});

browserTest('the board: DOM order = linear order = Tab order; groups are named; superscript counts; each picture has the caption text', async () => {
  await withPage(playwright, { url: '/cloud-games.html#explore', ...world() }, async (page, state) => {
    await ready(page); await settle(page);
    const info = await page.evaluate(() => {
      const keys = [...document.querySelectorAll('.gm-item')].map(n => n.dataset.key);
      const ordered = window.__gmCollage.ordered().map(r => r.item.key);
      const groups = [...document.querySelectorAll('.gm-group')].map(g => ({ role: g.getAttribute('role'), label: g.getAttribute('aria-label'), sup: g.querySelector('sup').textContent, text: g.querySelector('.gm-label-text').textContent, n: g.querySelectorAll('.gm-item').length }));
      const first = document.querySelector('.gm-item');
      return { keys, ordered, groups, aria: first.getAttribute('aria-label'), cap: first.querySelector('.gm-cap').textContent, hasImg: Boolean(first.querySelector('img')), lazy: first.querySelector('img').loading, w: first.style.width };
    });
    assert.deepEqual(info.keys, info.ordered, 'DOM order is the linear order');
    assert.deepEqual(info.groups.map(g => g.role), info.groups.map(() => 'group'));
    assert.deepEqual(info.groups.map(g => g.text), ['함께 하는 게임', '브라우저 게임', '문항 활동']);
    for (const g of info.groups) { assert.equal(g.sup, String(g.n)); assert.equal(g.label, g.text + ' ' + g.n + '개'); }
    assert.match(info.aria, /^1 · .+/); assert.equal(info.aria, info.cap); assert.equal(info.lazy, 'lazy'); assert.match(info.w, /px$/, 'the size is fixed up front');
    // Tab walks in that order
    await page.locator('.gm-item').first().focus();
    const walked = [];
    for (let i = 0; i < 4; i += 1) { walked.push(await page.evaluate(() => document.activeElement.dataset.key)); await page.keyboard.press('Tab'); }
    assert.deepEqual(walked, info.keys.slice(0, 4), 'Tab follows the linear order');
    // a focused picture that is off screen moves the board so that it shows
    await page.evaluate(() => window.__gmCollage.focus(window.__gmCollage.ordered().slice(-1)[0].item.key));
    await settle(page, 500);
    const box = await page.evaluate(() => { const r = document.activeElement.getBoundingClientRect(); return { l: r.left, t: r.top, r: r.right, b: r.bottom, w: innerWidth, h: innerHeight }; });
    assert.ok(box.l >= 0 && box.r <= box.w + 1 && box.t >= 60 && box.b <= box.h + 1, 'the focused picture is on screen ' + JSON.stringify(box));
    assert.deepEqual(state.errors, []);
  });
});

browserTest('dragging moves one board by transform only; the places are not computed while dragging; a click without moving opens the lightbox', async () => {
  await withPage(playwright, { url: '/cloud-games.html#explore', ...world() }, async (page, state) => {
    await ready(page); await settle(page);
    await page.evaluate(() => {
      const board = document.querySelector('.gm-board');
      window.__pos = [...document.querySelectorAll('.gm-item')].map(n => n.style.transform + n.style.width);
      window.__writes = 0;
      const items = [...document.querySelectorAll('.gm-item, .gm-label')];
      new MutationObserver(records => { window.__writes += records.filter(r => r.target !== board && r.attributeName === 'style').length; }).observe(document.getElementById('gm-stage'), { attributes: true, attributeFilter: ['style'], subtree: true });
      window.__boardBefore = board.style.transform;
    });
    const before = await page.evaluate(() => window.__boardBefore);
    await page.mouse.move(640, 420);
    await page.mouse.down();
    for (let i = 1; i <= 8; i += 1) await page.mouse.move(640 - i * 20, 420 - i * 9);
    await page.waitForFunction(() => document.querySelector('.gm-col').classList.contains('is-dragging'));
    await page.mouse.up();
    await settle(page, 500);
    const after = await page.evaluate(() => ({ board: document.querySelector('.gm-board').style.transform, pos: [...document.querySelectorAll('.gm-item')].map(n => n.style.transform + n.style.width), writes: window.__writes, lightbox: !document.getElementById('gm-lb').hidden }));
    assert.notEqual(after.board, before, 'the board moved');
    assert.deepEqual(after.pos, await page.evaluate(() => window.__pos), 'no picture was moved or resized by the drag');
    assert.equal(after.writes, 0, 'no picture, name or line was positioned during the drag: only the board transform changed');
    assert.equal(after.lightbox, false, 'a drag that ends over a picture is not a click');
    // the wheel moves the board too
    const w0 = await page.evaluate(() => window.__gmCollage.state().view);
    await page.mouse.move(640, 420); await page.mouse.wheel(0, 150); await settle(page, 200);
    const w1 = await page.evaluate(() => window.__gmCollage.state().view);
    assert.ok(w1.y < w0.y || w1.x !== w0.x, 'the wheel pans');
    // a click without moving opens the lightbox
    const target = page.locator('.gm-item:not(.is-dim)').first();
    await page.evaluate(() => window.__gmCollage.focus(window.__gmCollage.ordered()[0].item.key));
    await settle(page, 450);
    await target.click();
    await page.locator('#gm-lb').waitFor({ state: 'visible' });
    assert.deepEqual(state.errors, []);
  });
});

browserTest('hovering a picture: only it is sharp, the others fade and blur, its line gets darker, the caption shows; reduced motion fades without blur', async () => {
  for (const reduced of [false, true]) {
    await withPage(playwright, { url: '/cloud-games.html#explore', reducedMotion: reduced ? 'reduce' : 'no-preference', ...world() }, async (page, state) => {
      await ready(page); await settle(page);
      if (reduced) assert.equal(await page.evaluate(() => window.__gmCollage.mode), 'linear', 'reduced motion starts in the tidy view');
      else await page.locator('#gm-mode').click();                 // tidy: every picture is on screen and hoverable
      await settle(page, 900);
      const tidy = page.locator('.gm-item').nth(1);
      await tidy.hover();
      await settle(page, 450);
      const seen = await page.evaluate(() => {
        const items = [...document.querySelectorAll('.gm-item')], hot = items.filter(n => n.classList.contains('is-hot'));
        const other = items.find(n => !n.classList.contains('is-hot') && !n.classList.contains('is-dim'));
        const line = [...document.querySelectorAll('.gm-line')].find(n => n.classList.contains('is-on'));
        const lines = [...document.querySelectorAll('.gm-line')].filter(n => !n.classList.contains('is-on'));
        return { hot: hot.length, hotFilter: getComputedStyle(hot[0]).filter, hotOpacity: getComputedStyle(hot[0]).opacity, otherFilter: getComputedStyle(other).filter, otherOpacity: getComputedStyle(other).opacity,
          cap: getComputedStyle(hot[0].querySelector('.gm-cap')).opacity, capText: hot[0].querySelector('.gm-cap').textContent, lineOn: line ? Number(getComputedStyle(line).opacity) : 0, lineOff: lines.length ? Number(getComputedStyle(lines[0]).opacity) : 1, width: line && getComputedStyle(line).strokeWidth };
      });
      assert.equal(seen.hot, 1);
      assert.equal(seen.hotFilter, 'none'); assert.equal(seen.hotOpacity, '1');
      assert.equal(Number(seen.otherOpacity), 0.35);
      if (reduced) assert.equal(seen.otherFilter, 'none', 'no blur with reduced motion'); else assert.match(seen.otherFilter, /blur\(1px\)/);
      assert.equal(seen.cap, '1'); assert.match(seen.capText, /^2 · .+ · .+/);
      assert.ok(seen.lineOn > seen.lineOff, 'its line is the dark one');
      await page.mouse.move(5, 300);
      await settle(page, 400);
      assert.equal(await page.evaluate(() => document.querySelectorAll('.gm-item.is-hot').length), 0);
      assert.deepEqual(state.errors, []);
    });
  }
});

browserTest('scattered <-> tidy: the same pictures move (0.6 s), lines follow, the switch is a role=switch; the scattered places survive a reload', async () => {
  let first;
  await withPage(playwright, { url: '/cloud-games.html#explore', ...world() }, async (page, state) => {
    await ready(page); await settle(page);
    const sw = page.locator('#gm-mode');
    assert.equal(await sw.getAttribute('role'), 'switch');
    assert.equal(await sw.getAttribute('aria-checked'), 'false');
    first = await page.evaluate(() => [...document.querySelectorAll('.gm-item')].map(n => n.dataset.key + n.style.transform));
    const nodes = await page.evaluate(() => { window.__same = [...document.querySelectorAll('.gm-item')]; return window.__same.length; });
    await sw.click();
    assert.equal(await page.evaluate(() => document.querySelector('.gm-col').classList.contains('is-flip')), true, 'FLIP running');
    assert.equal(await sw.getAttribute('aria-checked'), 'true');
    await page.waitForFunction(() => !document.querySelector('.gm-col').classList.contains('is-flip'), null, { timeout: 3000 });
    const tidy = await page.evaluate(() => ({ same: [...document.querySelectorAll('.gm-item')].every((n, i) => n === window.__same[i]), pos: [...document.querySelectorAll('.gm-item')].map(n => n.dataset.key + n.style.transform), lines: document.querySelectorAll('.gm-line').length, items: document.querySelectorAll('.gm-item').length }));
    assert.ok(tidy.same, 'the very same elements moved');
    assert.notDeepEqual(tidy.pos, first);
    assert.equal(tidy.lines, tidy.items, 'one line per picture again');
    const ys = await page.evaluate(() => ['together', 'browser', 'content'].map(k => Math.min(...[...document.querySelectorAll('.gm-group[data-kind="' + k + '"] .gm-item')].map(n => Number((n.style.transform.match(/,\s*(-?\d+)px/) || [0, 1e9])[1])))));
    assert.ok(ys[0] < ys[1] && ys[1] < ys[2], 'bands in the fixed order ' + ys);
    await sw.click();
    await page.waitForFunction(() => !document.querySelector('.gm-col').classList.contains('is-flip'), null, { timeout: 3000 });
    assert.deepEqual(await page.evaluate(() => [...document.querySelectorAll('.gm-item')].map(n => n.dataset.key + n.style.transform)), first, 'back to the very same places');
    assert.deepEqual(state.errors, []);
  });
  await withPage(playwright, { url: '/cloud-games.html#explore', ...world() }, async (page) => {
    await ready(page); await settle(page);
    assert.deepEqual(await page.evaluate(() => [...document.querySelectorAll('.gm-item')].map(n => n.dataset.key + n.style.transform)), first, 'a fresh page puts every picture in the same place');
  });
});

browserTest('conditions and search: what does not match fades (opacity .12) and loses its line; "my games only" keeps installed ones; a tidy view keeps only the matches in rows', async () => {
  await withPage(playwright, { url: '/cloud-games.html#explore', ...world() }, async (page, state) => {
    await ready(page); await settle(page);
    const total = (await model(page)).items.length;
    const dims = () => page.evaluate(() => ({ dim: document.querySelectorAll('.gm-item.is-dim').length, lines: document.querySelectorAll('.gm-line').length, items: document.querySelectorAll('.gm-item').length, opacity: [...document.querySelectorAll('.gm-item.is-dim')].map(n => getComputedStyle(n).opacity)[0], count: document.getElementById('gm-count').textContent }));
    assert.equal((await dims()).dim, 0);
    await page.locator('#gm-cond-btn').click();
    await page.locator('#game-source-filter').selectOption('shared');
    await settle(page, 800);
    let d = await dims();
    const shared = (await model(page)).items.filter(i => i.source === 'shared').length;
    assert.equal(d.items - d.dim, shared); assert.equal(d.lines, shared, 'lines of the dimmed pictures are gone'); assert.equal(d.opacity, '0.12'); assert.equal(d.count, '게임 ' + shared + '개 · 끌어서 둘러보기');
    await page.locator('#game-source-filter').selectOption('builtin');
    await settle(page, 800);
    d = await dims();
    assert.equal(d.items - d.dim, (await model(page)).items.filter(i => i.source === 'builtin').length);
    await page.locator('#game-source-filter').selectOption('all');
    await page.locator('#game-mode-filter').selectOption('content');
    await settle(page, 800);
    d = await dims();
    assert.equal(d.items - d.dim, (await model(page)).items.filter(i => i.mode === 'content').length, 'play style filter');
    await page.locator('#game-mode-filter').selectOption('');
    await page.locator('#game-grade-filter').selectOption('4학년');
    await settle(page, 800);
    d = await dims();
    assert.equal(d.items - d.dim, (await model(page)).items.filter(i => i.grade === '4학년').length, 'grade filter');
    await page.locator('#game-grade-filter').selectOption('');
    await page.locator('#gm-mine-only').check();
    await settle(page, 800);
    d = await dims();
    const mine = (await model(page)).items.filter(i => i.mine).length;
    assert.equal(d.items - d.dim, mine, 'my games only'); assert.ok(mine > 0 && mine < total);
    await page.locator('#gm-mine-only').uncheck();
    await page.keyboard.press('Escape');
    await page.getByRole('searchbox', { name: '게임 검색', exact: true }).fill('곱셈');
    await settle(page, 800);
    d = await dims();
    assert.equal(d.items - d.dim, 1, 'search finds the shared game by its tag');
    await page.getByRole('searchbox', { name: '게임 검색', exact: true }).fill('없는게임이름');
    await settle(page, 800);
    assert.equal(await page.locator('#gm-empty').isVisible(), true);
    await page.getByRole('searchbox', { name: '게임 검색', exact: true }).fill('');
    await settle(page, 800);
    assert.equal(await page.locator('#gm-empty').isVisible(), false);
    // tidy view: the matches sit in rows, the rest stays dim
    await page.locator('#gm-mode').click();
    await page.locator('#gm-cond-btn').click();
    await page.locator('#game-source-filter').selectOption('catalog');
    await settle(page, 900);
    const rows = await page.evaluate(() => { const ys = new Set(); for (const n of document.querySelectorAll('.gm-item:not(.is-dim)')) ys.add(n.style.transform.match(/,\s*(-?\d+)px/)[1]); return { rows: ys.size, shown: document.querySelectorAll('.gm-item:not(.is-dim)').length }; });
    assert.equal(rows.shown, (await model(page)).items.filter(i => i.source === 'catalog').length);
    assert.ok(rows.rows >= 1);
    // scattered, filtered: the survivors gather in the middle of the board
    await page.locator('#gm-mode').click();
    await page.waitForFunction(() => !document.querySelector('.gm-col').classList.contains('is-flip'));
    const centre = await page.evaluate(() => { const s = window.__gmCollage.state(); const live = Object.values(s.items).filter(i => !i.dim); const cx = live.reduce((a, i) => a + i.x + i.w / 2, 0) / live.length, cy = live.reduce((a, i) => a + i.y + i.h / 2, 0) / live.length; return { cx, cy, w: s.board.width, h: s.board.height }; });
    assert.ok(Math.abs(centre.cx - centre.w / 2) < centre.w * 0.2 && Math.abs(centre.cy - centre.h / 2) < centre.h * 0.2, 'the matches are in the middle ' + JSON.stringify(centre));
    assert.deepEqual(state.errors, []);
  });
});

browserTest('lightbox: previous / next in the tidy order, numbers, arrows and Esc, buttons call the same install / add / copy / restore functions, then "복도에서 보기"', async () => {
  await withPage(playwright, { url: '/cloud-games.html#explore', ...world() }, async (page, state) => {
    await ready(page); await settle(page);
    const rows = await page.evaluate(() => window.__gmCollage.ordered().map(r => ({ key: r.item.key, title: r.item.title, number: r.number })));
    // open the third one
    await page.evaluate(k => window.GamesCollageUI.openLightbox(k), rows[2].key);
    const lb = page.locator('#gm-lb');
    await lb.waitFor({ state: 'visible' });
    assert.equal(await page.locator('#gm-lb-num').textContent(), '3 / ' + rows.length);
    assert.equal(await page.locator('#gm-lb-title').textContent(), rows[2].title);
    await page.locator('#gm-lb-next').click();
    assert.equal(await page.locator('#gm-lb-num').textContent(), '4 / ' + rows.length);
    await page.keyboard.press('ArrowRight');
    assert.equal(await page.locator('#gm-lb-title').textContent(), rows[4].title);
    await page.keyboard.press('ArrowLeft'); await page.keyboard.press('ArrowLeft'); await page.locator('#gm-lb-prev').click();
    assert.equal(await page.locator('#gm-lb-title').textContent(), rows[1].title);
    await page.keyboard.press('ArrowLeft');
    assert.equal(await page.locator('#gm-lb-prev').isDisabled(), true, 'first one: no previous');
    assert.equal(await page.locator('#gm-lb-num').textContent(), '1 / ' + rows.length);
    // the meta line is: source · grade · subject
    assert.match(await page.locator('#gm-lb-meta').textContent(), /^(기본 제공|승인 카탈로그|교사 공유|내 게임)( · .+)*$/);
    await page.keyboard.press('Escape');
    await lb.waitFor({ state: 'hidden' });
    assert.equal(await page.evaluate(() => document.activeElement.classList.contains('gm-item')), true, 'focus goes back to the picture');

    const open = async title => { const key = (await page.evaluate(() => window.__gmCollage.ordered().map(r => [r.item.key, r.item.title]))).find(([, t]) => t === title)[0]; await page.evaluate(k => window.GamesCollageUI.openLightbox(k), key); await lb.waitFor({ state: 'visible' }); };
    const calls = path => state.calls.filter(c => c.path === path || c.path.startsWith(path));
    // catalog game: install
    await open('카탈로그 퍼즐');
    await page.locator('#gm-lb-actions').getByRole('button', { name: '내 게임에 추가', exact: true }).click();
    await page.waitForFunction(() => window.CloudGamesOps.collage().items.some(i => i.catalogId === 'cat-1' && i.mine));
    assert.equal(calls('/api/games/install').length, 1); assert.deepEqual(calls('/api/games/install')[0].body, { catalog_id: 'cat-1' }, 'the same catalog id call the list button makes');
    await page.locator('#gm-lb-actions').getByRole('button', { name: '이전 버전 복원', exact: true }).waitFor();
    // restore: the same confirmation dialog, then the same rollback call
    await page.locator('#gm-lb-actions').getByRole('button', { name: '이전 버전 복원', exact: true }).click();
    await page.locator('#app-dialog-ok').click();
    await page.waitForFunction(() => true);
    await settle(page, 300);
    const rollback = calls('/api/games/inst-cat-1/rollback');
    assert.equal(rollback.length, 1); assert.deepEqual(rollback[0].body, { target_version: '0.9.0' });
    // built-in that is not in the class yet: add, then "복도에서 보기" appears
    await open('담지 않은 기본 게임');
    assert.equal(await page.locator('#gm-lb-actions').getByRole('button', { name: '복도에서 보기', exact: true }).count(), 0, 'not in the corridor yet');
    await page.locator('#gm-lb-actions').getByRole('button', { name: '이 학급에 담기', exact: true }).click();
    await page.locator('#gm-lb-actions').getByRole('button', { name: '복도에서 보기', exact: true }).waitFor();
    assert.equal(calls('/api/games/extra-b/library-add').length, 1);
    assert.equal(await page.locator('#gm-lb-actions').getByRole('button', { name: '이 학급에 담기', exact: true }).count(), 0);
    // shared game: detail and copy keep the review gate
    await open('공유 게임 하나');
    await page.locator('#gm-lb-actions').getByRole('button', { name: '상세 보기', exact: true }).click();
    await page.locator('#gm-lb-detail').getByRole('button', { name: '확인한 게임을 내 설치 목록으로 복사', exact: true }).waitFor();
    assert.equal(await page.locator('#gm-lb-detail').getByRole('button', { name: '확인한 게임을 내 설치 목록으로 복사', exact: true }).isDisabled(), true, 'the explicit review gate stays');
    await page.locator('#gm-lb-actions').getByRole('button', { name: '복사', exact: true }).click();
    await page.waitForFunction(() => document.activeElement && document.activeElement.id === 'shareInstallAck', null, { timeout: 4000 });   // 복사 leads to the review checkbox
    await page.locator('#shareInstallAck').check();
    await page.locator('#gm-lb-detail').getByRole('button', { name: '확인한 게임을 내 설치 목록으로 복사', exact: true }).click();
    await page.waitForFunction(() => window.CloudGamesOps.collage().items.some(i => i.shareId === 'sh-1' && i.mine));
    assert.equal(calls('/api/games/shares/sh-1/install').length, 1); assert.deepEqual(calls('/api/games/shares/sh-1/install')[0].body, { reviewed: true });
    // the owner's own share has no copy button
    await open('내가 올린 게임');
    assert.equal(await page.locator('#gm-lb-actions').getByRole('button', { name: '복사', exact: true }).count(), 0);
    // "복도에서 보기": #operation, the corridor, in front of that game
    await open('담지 않은 기본 게임');
    await page.locator('#gm-lb-actions').getByRole('button', { name: '복도에서 보기', exact: true }).click();
    await page.waitForFunction(() => window.GameConsoleUI.current() === 'operation' && window.GameHall && window.GameHall.view === 'corridor' && window.GameHall.games.length > 0, null, { timeout: 8000 });
    await settle(page, 600);
    const hall = await page.evaluate(() => ({ hash: location.hash, current: window.GameHall.current, ids: window.GameHall.games.map(g => g.id), name: document.getElementById('hall-name').textContent, lastProgress: window.__corridor.progress.slice(-1)[0], light: document.body.classList.contains('gm-light') }));
    assert.equal(hall.hash, '#operation'); assert.equal(hall.light, false, 'the corridor is dark again');
    assert.equal(hall.ids[hall.current], 'extra-b', 'standing in front of that game');
    assert.equal(hall.name, '담지 않은 기본 게임');
    assert.equal(hall.lastProgress, hall.current);
    assert.deepEqual(state.errors, []);
  });
});

browserTest('reduced motion opens in the tidy view with no effects; high contrast shows the plain lists instead of the collage', async () => {
  await withPage(playwright, { url: '/cloud-games.html#explore', reducedMotion: 'reduce', ...world() }, async (page, state) => {
    await ready(page); await settle(page);
    assert.equal(await page.evaluate(() => window.__gmCollage.mode), 'linear');
    assert.equal(await page.locator('#gm-mode').getAttribute('aria-checked'), 'true');
    await page.locator('#gm-mode').click();                                  // switching is allowed; it happens at once
    assert.equal(await page.evaluate(() => document.querySelector('.gm-col').classList.contains('is-flip')), false);
    assert.equal(await page.evaluate(() => window.__gmCollage.mode), 'scatter');
    assert.deepEqual(state.errors, []);
  });
  for (const how of ['forced', 'class']) {
    await withPage(playwright, { url: '/cloud-games.html#explore', forcedColors: how === 'forced' ? 'active' : undefined, ...world() }, async (page, state) => {
      await page.waitForFunction(() => window.CloudGamesOps && window.CloudGamesOps.attached, null, { timeout: 15000 });
      if (how === 'class') await page.evaluate(() => { document.body.classList.add('theme-high-contrast'); });
      await settle(page, 900);
      const seen = await page.evaluate(() => ({ body: document.body.className, collage: getComputedStyle(document.getElementById('gm-collage')).display, groups: ['builtin-section', 'catalog-section', 'shared-section'].map(id => getComputedStyle(document.getElementById(id)).display),
        cards: document.querySelectorAll('#builtin-catalog .card, #catalog .card, #shared-games .card').length, installed: getComputedStyle(document.getElementById('panel-library')).display, mounted: document.querySelectorAll('.gm-item').length }));
      assert.match(seen.body, /gm-list/, how); assert.equal(seen.collage, 'none', how);
      assert.deepEqual(seen.groups, ['block', 'block', 'block'], 'three groups: built-in, catalog, shared');
      assert.ok(seen.cards >= 6, how + ' the plain cards are there'); assert.notEqual(seen.installed, 'none', 'and "my games"');
      assert.equal(seen.mounted, 0, 'the collage is not built');
      // the detail box sits under the shared group in the list
      assert.equal(await page.evaluate(() => document.getElementById('share-detail').parentElement.id), 'gm-list-detail');
      await page.locator('#shared-games').getByRole('button', { name: '상세 내용과 검증 결과 보기', exact: true }).first().click();
      await page.locator('#share-detail').getByRole('button', { name: '상세 닫기', exact: true }).waitFor();
      assert.equal(await page.locator('#share-detail').isVisible(), true);
      // the old filter ids still drive the lists
      await page.locator('#gm-cond-btn').click();
      await page.locator('#game-source-filter').selectOption('shared');
      assert.equal(await page.locator('#catalog-section').isVisible(), false); assert.equal(await page.locator('#shared-section').isVisible(), true);
      assert.deepEqual(state.errors, [], how);
    });
  }
});

browserTest('the phone: 390 wide has no sideways scroll on the collage (tidy and scattered), the lightbox and the management page; the foot folds', async () => {
  await withPage(playwright, { url: '/cloud-games.html#explore', viewport: { width: 390, height: 780 }, ...world() }, async (page, state) => {
    await ready(page); await settle(page);
    const wide = () => page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: innerWidth, bodyScroll: document.body.scrollWidth, over: [...document.querySelectorAll('.gm-bar, .gm-foot, .gm-collage')].map(n => Math.round(n.getBoundingClientRect().right)).filter(r => r > innerWidth + 1) }));
    let w = await wide(); assert.ok(w.scroll <= w.width + 1 && w.over.length === 0, 'scattered ' + JSON.stringify(w));
    await page.locator('#gm-mode').click(); await settle(page, 900);
    w = await wide(); assert.ok(w.scroll <= w.width + 1 && w.over.length === 0, 'tidy ' + JSON.stringify(w));
    const lay = await page.evaluate(() => Object.values(window.__gmCollage.state().items).map(i => i.x + i.w));
    assert.ok(Math.max(...lay) <= 390, 'the tidy rows fit 390');
    // the foot is folded: only the switch and a button; "정보" opens the class name, the time and the count
    assert.equal(await page.locator('#gm-foot-toggle').isVisible(), true);
    assert.equal(await page.locator('#gm-count').isVisible(), false);
    await page.locator('#gm-foot-toggle').click();
    assert.equal(await page.locator('#gm-count').isVisible(), true); assert.equal(await page.locator('#gm-clock').isVisible(), true);
    await page.locator('#gm-foot-toggle').click();
    await page.evaluate(() => window.GamesCollageUI.openLightbox(window.GamesCollageUI.collage.ordered()[0].item.key));
    await page.locator('#gm-lb').waitFor({ state: 'visible' }); await settle(page, 300);
    w = await wide(); assert.ok(w.scroll <= w.width + 1, 'lightbox ' + JSON.stringify(w));
    for (const id of ['gm-lb-close', 'gm-lb-next']) { const box = await page.locator('#' + id).boundingBox(); assert.ok(box.x >= 0 && box.x + box.width <= 390, id + ' inside'); }
    await page.keyboard.press('Escape');
    await page.locator('#gm-to-manage').click(); await settle(page, 900);
    w = await wide(); assert.ok(w.scroll <= w.width + 1, 'manage ' + JSON.stringify(w));
    assert.deepEqual(state.errors, []);
  });
});

browserTest('colors: the collage, the share / management page and the lists are always the pale cream, whatever the theme store says; AA contrast for text, buttons and inputs', async () => {
  await withPage(playwright, { url: '/cloud-games.html#explore', ...world(), init: () => { try { localStorage.setItem('thinkgrow-theme', 'dark'); } catch { /* storage may be blocked */ } } }, async (page, state) => {
    await ready(page); await settle(page);
    assert.equal(await page.evaluate(() => document.documentElement.dataset.theme), 'dark', 'the theme store says dark');
    const paper = await varColor(page, '--gm-paper'), ink = await varColor(page, '--gm-ink'), line = await varColor(page, '--gm-line');
    assert.deepEqual(await colorOf(page, 'body', 'backgroundColor'), paper, 'the page is the cream whatever the theme');
    const rows = [];
    const check = (label, fg, bg, min = 4.5) => { const r = ratio(over(fg, bg), bg); rows.push(label.padEnd(34) + r.toFixed(2) + ':1'); assert.ok(r >= min, label + ' ' + r.toFixed(2) + ' < ' + min); };
    check('ink on paper', ink, paper);
    check('line (borders, graphics) on paper', line, paper, 3);
    check('bar pill text', await colorOf(page, '#gm-to-hall'), await colorOf(page, '#gm-bar', 'backgroundColor'));
    check('bar pill border', await colorOf(page, '#gm-to-hall', 'borderTopColor'), paper, 3);
    check('search text', await colorOf(page, '#gameShareSearch'), paper);
    check('search border', await colorOf(page, '#gameShareSearch', 'borderTopColor'), paper, 3);
    check('label (play style name)', await colorOf(page, '.gm-label'), paper);
    check('foot text', await colorOf(page, '#gm-count'), paper);
    check('switch text on the chosen side', await colorOf(page, '.gm-switch-b'), await colorOf(page, '.gm-switch-b', 'backgroundColor'));
    check('switch text on the other side', await colorOf(page, '.gm-switch-a'), paper);
    check('tag text on the white chip', await colorOf(page, '.gm-tag'), await colorOf(page, '.gm-tag', 'backgroundColor'));
    for (const kind of ['together', 'browser', 'content']) {
      const chip = await page.evaluate(k => { const n = document.querySelector('.gm-item[data-kind="' + k + '"] .gm-tag-mine'); return n ? n.closest('.gm-item').dataset.key : null; }, kind);
      if (chip) check('"내 게임" tag on ' + kind + ' color', await colorOf(page, '.gm-item[data-kind="' + kind + '"] .gm-tag-mine'), await colorOf(page, '.gm-item[data-kind="' + kind + '"] .gm-tag-mine', 'backgroundColor'));
    }
    await page.locator('.gm-item').first().focus();
    await page.evaluate(() => document.querySelector('.gm-item').classList.add('is-hot'));
    check('hover caption', await colorOf(page, '.gm-cap'), await colorOf(page, '.gm-cap', 'backgroundColor'));
    // conditions panel
    await page.locator('#gm-cond-btn').click();
    check('condition label', await colorOf(page, '#gm-cond-panel label'), await colorOf(page, '#gm-cond-panel', 'backgroundColor'));
    check('condition note (muted)', await colorOf(page, '#gm-cond-panel p'), await colorOf(page, '#gm-cond-panel', 'backgroundColor'));
    check('select text', await colorOf(page, '#game-source-filter'), await colorOf(page, '#game-source-filter', 'backgroundColor'));
    check('select border', await colorOf(page, '#game-source-filter', 'borderTopColor'), paper, 3);
    await page.keyboard.press('Escape');
    // lightbox
    await page.evaluate(() => window.GamesCollageUI.openLightbox(window.GamesCollageUI.collage.ordered()[0].item.key));
    await settle(page, 300);
    check('lightbox title', await colorOf(page, '#gm-lb-title'), paper);
    check('lightbox meta', await colorOf(page, '#gm-lb-meta'), paper);
    check('lightbox description (muted)', await colorOf(page, '#gm-lb-desc'), paper);
    check('lightbox main button', await colorOf(page, '#gm-lb-actions .gm-pill-main'), await colorOf(page, '#gm-lb-actions .gm-pill-main', 'backgroundColor'));
    check('lightbox close', await colorOf(page, '#gm-lb-close'), paper);
    await page.keyboard.press('Escape');
    // management page
    await page.locator('#gm-to-manage').click(); await settle(page, 900);
    assert.deepEqual(await colorOf(page, 'body', 'backgroundColor'), paper);
    check('page title', await colorOf(page, '#console-title'), paper);
    check('section title', await colorOf(page, '#panel-manage h2'), paper);
    check('section text (muted)', await colorOf(page, '#panel-manage .section-description'), paper);
    check('paragraph', await colorOf(page, '#share p'), paper);
    check('pill button', await colorOf(page, '#share-publish button'), paper);
    check('pill button border', await colorOf(page, '#share-publish button', 'borderTopColor'), paper, 3);
    check('input text', await colorOf(page, '#submission-form input[type="text"], #shareGameDescription'), await colorOf(page, '#shareGameDescription', 'backgroundColor'));
    check('input border', await colorOf(page, '#shareGameDescription', 'borderTopColor'), paper, 3);
    check('link', await colorOf(page, '#share > a'), paper);
    check('inline box note (was a fixed grey)', await colorOf(page, '.submission-visibility-select p'), paper);
    check('disabled-looking submit', await colorOf(page, '#submission-form button'), paper, 3);
    // the room dialog follows the screen it is opened on
    await page.evaluate(() => window.GameConsoleUI.openRoom('합성'));
    check('dialog text', await colorOf(page, '#game-room-dialog h2'), await colorOf(page, '#game-room-dialog', 'backgroundColor'));
    assert.deepEqual(await colorOf(page, '#game-room-dialog', 'backgroundColor'), paper, 'the dialog is cream on the cream screens');
    await page.evaluate(() => window.GameConsoleUI.closeRoom());
    // no theme switch anywhere on these screens
    assert.equal(await page.locator('#theme-toggle').count(), 0);
    assert.deepEqual(await page.evaluate(() => localStorage.getItem('thinkgrow-theme')), 'dark', 'the page did not touch the theme store');
    console.log('# contrast (WCAG)\n# ' + rows.join('\n# '));
    assert.deepEqual(state.errors, []);
  });
  // the room dialog on the corridor stays dark
  await withPage(playwright, { url: '/cloud-games.html#operation', ...world() }, async page => {
    await page.waitForFunction(() => document.body.dataset.hallView, null, { timeout: 15000 });
    await page.evaluate(() => window.GameConsoleUI.openRoom('합성'));
    const bg = await colorOf(page, '#game-room-dialog', 'backgroundColor');
    assert.ok(lum(bg) < 0.05, 'dark dialog in the corridor');
  });
});

browserTest('the corridor scene file is untouched apart from what GMHALL made; the collage asks nothing of the server by itself', async () => {
  await withPage(playwright, { url: '/cloud-games.html#explore', ...world() }, async (page, state) => {
    await ready(page); await settle(page);
    const before = state.calls.length;
    await page.locator('#gm-mode').click(); await page.mouse.move(600, 400); await page.mouse.wheel(0, 200); await page.locator('#gm-cond-btn').click(); await page.locator('#game-grade-filter').selectOption('4학년');
    await settle(page, 900);
    assert.equal(state.calls.length, before, 'moving, switching and filtering make no request');
    assert.equal(state.corridorRequests, 0, 'the corridor module is not asked for while the collage is open');
  });
});

// ===================================================================== GMDOOR: collage -> corridor (backwards) and what the collage does when the pictures land
const doorOn = (extra = {}) => world({ corridor: 'fake-door', ...extra });
const doorLogC = page => page.evaluate(() => ({ begin: window.__corridor.door.begin.slice(), ends: window.__corridor.door.ends.length, endRenders: window.__corridor.door.endRenders.slice(), replays: window.__corridor.replays, paused: window.__corridor.paused, resumed: window.__corridor.resumed }));
const doorDone = (page, tab) => page.waitForFunction(t => !window.GamesDoor.running && window.GameConsoleUI.current() === t, tab, { timeout: 10000 });
const toCollage = async page => {
  await page.waitForFunction(() => window.__corridor && document.body.dataset.hallView === 'corridor', null, { timeout: 15000 });
  await page.waitForTimeout(300);
  await page.locator('#hall-explore').click();
  await doorDone(page, 'explore');
  await page.waitForTimeout(300);
};

browserTest('door: "게임 관제실" plays it backwards, ends at the corridor entrance with no entrance replay, the focus on the current game and one reading line', async () => {
  await withPage(playwright, doorOn(), async (page, state) => {
    await ready(page);
    await toCollage(page);
    const before = await doorLogC(page);
    await page.evaluate(() => { window.__liveTexts = []; new MutationObserver(() => window.__liveTexts.push(document.getElementById('gm-door-live').textContent)).observe(document.getElementById('gm-door-live'), { childList: true, characterData: true, subtree: true }); });
    await page.locator('#gm-to-hall').click();
    assert.equal(await page.evaluate(() => window.GamesDoor.running), true, 'it plays');
    assert.equal(await page.evaluate(() => window.GamesDoor.state.type), 'back');
    assert.equal(await page.evaluate(() => window.GamesDoor.state.dir), -1);
    await doorDone(page, 'operation');
    const log = await doorLogC(page);
    assert.equal(log.begin.at(-1), 0, 'the camera is put at the corridor entrance');
    assert.equal(log.replays, before.replays, 'the 0.6 second entrance is for the first time only');
    assert.equal(log.ends, before.ends + 1);
    assert.equal(log.endRenders.at(-1), false);
    assert.ok(log.resumed > before.resumed, 'the scene was woken up before the first frame');
    assert.equal(await page.evaluate(() => location.hash), '#operation');
    assert.equal(await page.locator('#hall').isVisible(), true);
    assert.equal(await page.locator('#hall-counter').textContent(), '01 / 09');
    assert.equal(await page.evaluate(() => document.body.classList.contains('gm-door')), false);
    assert.equal(await page.evaluate(() => document.getElementById('hall-class-slot').contains(document.getElementById('game-class-select'))), true);
    const focus = await page.evaluate(() => ({ aria: document.activeElement.getAttribute('aria-current'), inIndex: !!document.activeElement.closest('#hall-index') }));
    assert.deepEqual(focus, { aria: 'true', inIndex: true }, 'the focus is on the current game in the list');
    await page.waitForFunction(() => window.__liveTexts.some(text => /^게임 관제실, 1번째, /.test(text)));
    assert.equal(await page.evaluate(() => window.__liveTexts.filter(text => text).length), 1, 'read once');
    assert.equal(await page.evaluate(() => window.__mounts), 1, 'the same scene came back');
    assert.deepEqual(state.errors, []);
  });
});

browserTest('door: the lightbox "복도에서 보기" plays it backwards and ends in front of that game; the browser back button plays it too', async () => {
  await withPage(playwright, doorOn(), async (page, state) => {
    await ready(page);
    await toCollage(page);
    await page.evaluate(() => window.GamesCollageUI.openLightbox('b:game-4', null));
    await page.locator('#gm-lb').waitFor({ state: 'visible' });
    const replays = (await doorLogC(page)).replays;
    await page.getByRole('button', { name: '복도에서 보기', exact: true }).click();
    assert.equal(await page.evaluate(() => window.GamesDoor.state && window.GamesDoor.state.type), 'back');
    await doorDone(page, 'operation');
    const log = await doorLogC(page);
    assert.equal(log.begin.at(-1), 4, 'game-4 is the fifth game of the corridor (the open room game-1 comes first)');
    assert.equal(log.replays, replays);
    assert.equal(await page.locator('#hall-counter').textContent(), '05 / 09');
    assert.equal(await page.locator('#hall-name').textContent(), '합성 게임 5');
    assert.equal(await page.evaluate(() => document.activeElement.getAttribute('aria-current')), 'true');
    assert.equal(await page.locator('#gm-lb').isVisible(), false, 'the lightbox is closed');
    // forward again and then the browser back button
    await page.locator('#hall-explore').click();
    await doorDone(page, 'explore');
    assert.equal(await page.evaluate(() => location.hash), '#explore');
    await page.goBack();
    await page.waitForFunction(() => window.GamesDoor.running);
    assert.equal(await page.evaluate(() => window.GamesDoor.state.type), 'back');
    await doorDone(page, 'operation');
    assert.equal(await page.locator('#hall').isVisible(), true);
    assert.equal((await doorLogC(page)).replays, replays, 'still no entrance replay');
    assert.deepEqual(state.errors, []);
  });
});

browserTest('door: two requests while it plays run it once; reduced motion, 3D off, a direct address and a corridor scene that is gone use the plain 0.2 second change', async () => {
  await withPage(playwright, doorOn(), async (page, state) => {
    await ready(page);
    await toCollage(page);
    const before = (await doorLogC(page)).begin.length;
    await page.locator('#gm-to-hall').click();
    const answers = await page.evaluate(() => [window.GamesDoor.back({ origin: 'button' }), window.GamesDoor.back({ origin: 'button' })]);
    assert.deepEqual(answers, [true, true]);
    await doorDone(page, 'operation');
    assert.equal((await doorLogC(page)).begin.length, before + 1, 'one run');
    assert.deepEqual(state.errors, []);
  });
  for (const [name, options] of [['reduced motion', { reducedMotion: 'reduce' }], ['3D off', { flags: { __GM_CORRIDOR_OFF__: true } }]]) {
    await withPage(playwright, doorOn({ url: '/cloud-games.html#explore', ...options }), async (page, state) => {
      await ready(page);
      await settle(page);
      await page.locator('#gm-to-hall').click();
      await page.waitForFunction(() => window.GameConsoleUI.current() === 'operation');
      assert.equal(await page.evaluate(() => window.GamesDoor.calls), 0, name);
      assert.equal(await page.evaluate(() => document.body.dataset.hallView), 'fallback', name);
      assert.deepEqual(state.errors, []);
    });
  }
  // opened straight on #explore with the 3D on: there is no corridor scene yet, so going to the corridor is the plain change (and the corridor shows its own entrance)
  await withPage(playwright, doorOn({ url: '/cloud-games.html#explore' }), async (page, state) => {
    await ready(page);
    await settle(page);
    assert.equal(await page.evaluate(() => window.GamesDoor.calls), 0, 'a direct address plays nothing');
    await page.locator('#gm-to-hall').click();
    await page.waitForFunction(() => window.GameConsoleUI.current() === 'operation' && document.body.dataset.hallView === 'corridor');
    assert.equal(await page.evaluate(() => window.GamesDoor.calls), 0, 'no scene to come back to, so no door');
    assert.equal(await page.locator('#hall-counter').textContent(), '01 / 09');
    assert.deepEqual(state.errors, []);
  });
});

browserTest('door: the pictures land exactly on the collage places after a window size change, a faded (filtered) game lands faded, and the collage is not laid out again at the end', async () => {
  await withPage(playwright, doorOn({ viewport: { width: 1280, height: 800 } }), async (page, state) => {
    await ready(page);
    await page.waitForFunction(() => window.__corridor && document.body.dataset.hallView === 'corridor');
    await page.setViewportSize({ width: 1090, height: 700 });                 // the size changed before the transition starts
    await page.waitForTimeout(400);
    await page.evaluate(() => { const select = document.getElementById('game-subject-filter'); select.value = '과학'; select.dispatchEvent(new Event('change', { bubbles: true })); });
    await page.waitForTimeout(300);
    await page.locator('#hall-explore').click();
    await doorDone(page, 'explore');
    const rows = await page.evaluate(() => window.GamesDoor.lastRun.items.map(entry => {
      const r = entry.el.getBoundingClientRect();
      return { last: entry.last, now: { x: r.left, y: r.top, w: r.width, h: r.height }, dim: entry.el.classList.contains('is-dim'), opacity: getComputedStyle(entry.el).opacity };
    }));
    assert.equal(rows.length, 9);
    for (const row of rows) {
      for (const key of ['x', 'y', 'w', 'h']) assert.ok(Math.abs(row.last[key] - row.now[key]) < 0.5, key + ' ' + row.last[key] + ' vs ' + row.now[key]);
    }
    assert.ok(rows.every(row => row.dim && row.opacity === '0.12'), 'the games the condition left out are faded after landing');
    // the view was not reset when the collage took over
    const view = await page.evaluate(() => window.__gmCollage.state().view);
    await page.waitForTimeout(700);
    assert.deepEqual(await page.evaluate(() => window.__gmCollage.state().view), view);
    assert.deepEqual(state.errors, []);
  });
});

browserTest('door: on a phone (390) it plays both ways without sideways scrolling', async () => {
  await withPage(playwright, doorOn({ viewport: { width: 390, height: 780 } }), async (page, state) => {
    await ready(page);
    await toCollage(page);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1));
    await page.locator('#gm-to-hall').click();
    for (let i = 0; i < 6; i += 1) {
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1 && document.body.scrollWidth <= window.innerWidth + 1), 'frame ' + i);
      await page.waitForTimeout(200);
    }
    await doorDone(page, 'operation');
    assert.equal(await page.locator('#hall-counter').textContent(), '01 / 09');
    assert.deepEqual(state.errors, []);
  });
});
