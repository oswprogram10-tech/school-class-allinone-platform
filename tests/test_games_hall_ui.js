'use strict';
// GMHALL: the game console's first screen, the corridor. Local synthetic pages only (every API call is answered by tests/games_hall_fixture.js and the
// corridor scene module is replaced by a fake that records what the page asks of it), so there is no WebGL, no Firebase, no network and no deployment here.
// Needs playwright (NODE_PATH) and a Chromium (TEST_BROWSER_EXECUTABLE), like the other browser tests.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { makeGames, withPage, root } = require('./games_hall_fixture.js');

let playwright = null;
try { playwright = require('playwright'); } catch { /* the static checks below still run */ }
const browserTest = (name, fn) => test(name, { skip: playwright ? false : 'playwright is not installed', timeout: 90000 }, fn);

const site = path.join(root, 'cloud', 'site');
const css = fs.readFileSync(path.join(site, 'cloud-games.css'), 'utf8');
const hallSource = fs.readFileSync(path.join(site, 'games-hall.js'), 'utf8');
const html = fs.readFileSync(path.join(site, 'cloud-games.html'), 'utf8');

const ready = page => page.waitForFunction(() => window.CloudGamesOps && window.CloudGamesOps.attached && (document.body.dataset.hallView || window.GameConsoleUI.current() !== 'operation'), null, { timeout: 15000 });
const corridorReady = async page => { await ready(page); await page.waitForFunction(() => window.__corridor, null, { timeout: 15000 }); };
const settle = page => page.waitForTimeout(250);

// ---- WCAG contrast
const lum = ([r, g, b]) => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x + 0.05) / (y + 0.05); };
const parse = text => {
  const m = text.replace(/^color\(srgb/, '').match(/[\d.]+/g).map(Number);
  const k = text.startsWith('color(') ? 255 : 1;        // color(srgb 0.75 0.75 0.75) is 0..1
  return [m[0] * k, m[1] * k, m[2] * k, m.length >= 4 ? m[3] : 1];
};
const over = (fg, bg) => [0, 1, 2].map(i => fg[i] * fg[3] + bg[i] * (1 - fg[3]));
/* The computed color of the first element matching selector, as [r,g,b,a] (any CSS color syntax: the canvas serializes it). */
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

test('colors: the hall block adds five hex colors only (hall black, cream door, three kind colors) and no other', () => {
  const block = css.slice(css.indexOf('/* GMHALL'), css.indexOf('/* GMCOLLAGE'));   // GMCOLLAGE adds its own three colors after this block
  const hexes = block.match(/#[0-9a-fA-F]{3,8}\b/g) || [];
  assert.equal(hexes.length, 5, 'five new hex colors');
  for (const name of ['--hall-black', '--hall-door', '--hall-kind-together', '--hall-kind-browser', '--hall-kind-content']) {
    assert.match(block, new RegExp(name + '\\s*:\\s*#[0-9a-fA-F]{6}\\s*;'), name);
  }
  assert.equal(new Set(hexes.map(h => h.toLowerCase())).size, 5, 'five different colors');
  assert.doesNotMatch(hallSource, /#[0-9a-fA-F]{3,8}\b/, 'the HTML layer invents no color');
  assert.doesNotMatch(hallSource, /thinkgrow-theme|localStorage|sessionStorage/, 'the corridor never reads or writes the theme store');
  assert.match(html, /<script defer src="\/games-hall\.js"><\/script>/);
  assert.doesNotMatch(html, /id="theme-toggle"[^>]*hall/, 'no theme switch in the hall bar');
  const bar = html.slice(html.indexOf('id="hall-bar"'), html.indexOf('</div>', html.indexOf('hall-pills')) + 6);
  assert.doesNotMatch(bar, /theme/, 'the hall bar has no theme switch');
});

test('pure helpers of the HTML layer', () => {
  const h = require(path.join(site, 'games-hall.js'));
  assert.equal(h.viewFor('operation'), 'hall'); assert.equal(h.viewFor('explore'), 'tab'); assert.equal(h.viewFor('library'), 'tab'); assert.equal(h.viewFor('manage'), 'tab');
  assert.equal(h.counterText(2, 8), '03 / 08'); assert.equal(h.counterText(0, 15), '01 / 15'); assert.equal(h.counterText(11, 12), '12 / 12');
  assert.equal(h.infoLine({ mode: 'together', subject: '수학', grade: '4학년' }), '함께 하는 게임 · 수학 · 4학년');
  assert.equal(h.infoLine({ mode: 'content' }), '문항 활동');
  assert.equal(h.roomLine({ running: true, participants: 18 }), '열린 방 · 참여 18명');
  assert.equal(h.roomLine({ running: true, participants: null }), '열린 방');
  assert.equal(h.roomLine({ running: false, participants: 4 }), '');
  assert.equal(h.liveText(2, { title: '분수 놀이', running: true }), '3번째, 분수 놀이, 열린 방');
  assert.equal(h.liveText(0, { title: '분수 놀이' }), '1번째, 분수 놀이');
  assert.equal(h.moveIndex(0, -1, 5), 0); assert.equal(h.moveIndex(4, 1, 5), 4); assert.equal(h.moveIndex(1, 1, 5), 2); assert.equal(h.moveIndex(0, 1, 0), 0);
  assert.equal(h.doorLabel(32), '전체 게임 32');
  // the spec table drops lines that have no value
  assert.deepEqual(h.specRows({ mode: 'browser' }), [['플레이 방식', '브라우저 게임']]);
  const rows = h.specRows({ mode: 'together', subject: '수학', grade: '4학년', running: true, participants: 18, runtimeType: 'bundled-engine', lastOpenedAt: '2026-11-20T09:00:00+09:00' }).map(r => r[0]);
  assert.deepEqual(rows, ['플레이 방식', '교과', '학년', '인원', '실행 방식', '마지막으로 연 날']);
  // buttons of the panel
  const kinds = (game, hasClass = true) => h.actionsFor(game, hasClass).map(a => a.kind);
  assert.deepEqual(kinds({ mode: 'together' }), ['start']);
  assert.deepEqual(kinds({ mode: 'together', running: true, roomCode: '4321' }), ['qr', 'stop']);
  assert.deepEqual(kinds({ mode: 'together', running: true, roomCode: '4321', canTeacherLaunch: true }), ['qr', 'launch', 'stop']);
  assert.deepEqual(kinds({ mode: 'content', contentMode: true }), ['content']);
  assert.deepEqual(kinds({ mode: 'together' }, false), ['note']);
  assert.deepEqual(kinds({ mode: 'together', issue: '설정 안 됨' }), ['note', 'recheck']);
  // the reasons to show the list screen instead of the corridor
  assert.equal(h.fallbackReason({}), null);
  assert.equal(h.fallbackReason({ off: true }), 'off');
  assert.equal(h.fallbackReason({ highContrast: true }), 'contrast');
  assert.equal(h.fallbackReason({ reduced: true }), 'reduced');
  assert.equal(h.fallbackReason({ memory: 2 }), 'low-end');
  assert.equal(h.fallbackReason({ cores: 2 }), 'low-end');
  assert.equal(h.fallbackReason({ memory: 4, cores: 4 }), null);
  assert.equal(h.fallbackReason({ failed: true }), 'failed');
  assert.equal(h.fallbackReason({ memory: 1, force: true }), null, 'the test flag skips the device check only');
  assert.equal(h.sameGames([{ id: 'a' }, { id: 'b' }], [{ id: 'b' }, { id: 'a' }]), true);
  assert.equal(h.sameGames([{ id: 'a' }], [{ id: 'a' }, { id: 'b' }]), false);
  assert.deepEqual(h.orderGames([{ id: 'a' }, { id: 'b', running: true }]).map(g => g.id), ['b', 'a']);
});

browserTest('address: none and #operation open the corridor; #explore, #library and #manage stay as they are', async () => {
  for (const [url, hall, tab] of [['/cloud-games.html', true], ['/cloud-games.html#operation', true], ['/cloud-games.html#explore', false, 'explore'],
    ['/cloud-games.html#library', false, 'library'], ['/cloud-games.html#manage', false, 'manage']]) {
    await withPage(playwright, { url }, async (page, state) => {
      await ready(page);
      await settle(page);
      const seen = await page.evaluate(() => ({
        hall: document.body.classList.contains('hall-corridor'), on: document.body.classList.contains('hall-on'),
        tabs: document.querySelectorAll('.console-tabs, [role="tab"]').length, header: getComputedStyle(document.getElementById('gm-bar')).display,
        stage: getComputedStyle(document.getElementById('hall')).display, bar: getComputedStyle(document.getElementById('hall-bar')).display,
        theme: document.getElementById('theme-toggle') ? 'present' : 'none', current: window.GameConsoleUI.current(),
      }));
      assert.equal(seen.hall, hall, url + ' corridor');
      if (hall) {
        assert.equal(seen.current, 'operation');
        assert.equal(seen.header, 'none', 'the shared top bar is not in the corridor'); assert.equal(seen.tabs, 0, 'there is no row of four tabs any more');
        assert.notEqual(seen.stage, 'none'); assert.notEqual(seen.bar, 'none');
        assert.equal(seen.theme, 'none', 'no theme switch in the corridor');
        assert.equal(await page.locator('#hall-bar #theme-toggle').count(), 0);
        assert.equal(state.corridorRequests, 1);
      } else {
        assert.equal(seen.on, false); assert.equal(seen.current, tab);
        assert.notEqual(seen.header, 'none', 'the shared top bar shows on the other screens'); assert.equal(seen.stage, 'none'); assert.equal(seen.bar, 'none');
        assert.equal(await page.locator(tab === 'manage' ? '#panel-manage' : '#gm-collage').isVisible(), true, 'the library is the collage with my games only');
        assert.equal(state.corridorRequests, 0, 'the scene module is not even asked for');
      }
    });
  }
});

browserTest('open rooms come first and show a dot and the room line; the door shows the number of all games', async () => {
  await withPage(playwright, { games: makeGames(5, [3, 1]), catalog: [{ id: 'c1' }, { id: 'c2' }], shares: [{ id: 's1' }, { id: 's2' }, { id: 's3' }] }, async (page, state) => {
    await corridorReady(page);
    await settle(page);
    const ids = await page.evaluate(() => window.__corridor.games.map(g => g.id));
    assert.deepEqual(ids, ['game-1', 'game-3', 'game-0', 'game-2', 'game-4'], 'open rooms in front, then the list order');
    assert.equal(await page.locator('#hall-index > li').count(), 6, 'five games and the door');
    assert.equal(await page.locator('#hall-index .hall-index-dot').count(), 2);
    assert.equal(await page.locator('#hall-counter').textContent(), '01 / 05');
    assert.equal(await page.locator('#hall-name').textContent(), '합성 게임 2');
    assert.equal(await page.locator('#hall-meta-text').textContent(), '브라우저 게임 · 수학 · 4학년');
    assert.equal(await page.locator('#hall-room').textContent(), '열린 방 · 참여 11명');
    assert.equal(await page.locator('#hall-room').isVisible(), true);
    assert.equal(await page.locator('#hall-swatch').getAttribute('data-kind'), 'browser');
    const total = await page.evaluate(() => window.__corridor.opts.total);
    assert.equal(total, 3 + 2 + 3, 'built-in games + approved catalog + shared games');
    assert.equal(await page.locator('#hall-index > li:last-child button').getAttribute('aria-label'), '전체 게임 8 문 앞으로');
    // the read-out list is an <ol>, the canvas is hidden from assistive technology, the live region is polite
    assert.equal(await page.locator('ol#hall-index').count(), 1);
    assert.equal(await page.locator('#hall-host canvas').getAttribute('aria-hidden'), 'true');
    assert.equal(await page.locator('#hall-live').getAttribute('aria-live'), 'polite');
    assert.equal(await page.locator('#hall-info').getAttribute('aria-hidden'), 'true');
    assert.equal(await page.locator('#hall-panel').getAttribute('aria-modal'), 'false');
    // a third game, not open: no room line
    await page.locator('#hall-index > li:nth-child(3) button').click();
    await page.waitForFunction(() => document.getElementById('hall-counter').textContent === '03 / 05');
    assert.equal(await page.locator('#hall-room').isVisible(), false);
    assert.deepEqual(state.errors, []);
  });
});

browserTest('no game for the class: an empty corridor with a note and the button to all games', async () => {
  await withPage(playwright, { games: [] }, async (page, state) => {
    await corridorReady(page);
    await settle(page);
    assert.equal(await page.locator('#hall-empty').isVisible(), true);
    assert.match(await page.locator('#hall-empty').textContent(), /전체 게임에서 게임을 담아 주세요/);
    assert.equal(await page.locator('#hall-info').isVisible(), false);
    assert.equal(await page.locator('#hall-index').isVisible(), false);
    assert.equal(await page.evaluate(() => window.__corridor.games.length), 0);
    await page.locator('#hall-empty').getByRole('button', { name: '전체 게임', exact: true }).click();
    await page.locator('#gm-collage').waitFor({ state: 'visible', timeout: 3000 });
    assert.equal(await page.evaluate(() => location.hash), '#explore');
    assert.equal(await page.evaluate(() => document.body.classList.contains('hall-on')), false);
    assert.deepEqual(state.errors, []);
  });
});

browserTest('keyboard: arrow down moves on and is announced, Enter opens the panel, the panel opens a room through the console functions, Esc closes', async () => {
  await withPage(playwright, { games: makeGames(5, [1]) }, async (page, state) => {
    await corridorReady(page);
    await settle(page);
    await page.keyboard.press('ArrowDown');
    await page.waitForFunction(() => document.getElementById('hall-live').textContent.length > 0);
    assert.equal(await page.locator('#hall-live').textContent(), '2번째, 합성 게임 1', 'ordered second: the first game of the list, not open');
    assert.equal(await page.locator('#hall-counter').textContent(), '02 / 05');
    await page.keyboard.press('ArrowUp');
    await page.waitForFunction(() => document.getElementById('hall-live').textContent === '1번째, 합성 게임 2, 열린 방');
    await page.keyboard.press('ArrowDown');
    await page.waitForFunction(() => document.getElementById('hall-counter').textContent === '02 / 05');
    await page.keyboard.press('Enter');
    await page.locator('#hall-panel').waitFor({ state: 'visible' });
    assert.deepEqual(await page.evaluate(() => window.__corridor.detached), [1], 'the picture is taken off the wall');
    assert.equal(await page.evaluate(() => !!document.activeElement.closest('#hall-panel')), true, 'focus goes into the panel');
    assert.equal(await page.locator('#hall-panel h2').textContent(), '합성 게임 1');
    assert.equal(await page.locator('#hall-panel-desc').textContent(), '합성 한 줄 소개 1');
    const dts = await page.locator('#hall-spec dt').allTextContents();
    assert.deepEqual(dts, ['플레이 방식', '교과', '학년', '실행 방식'], 'lines without a value are left out (no people / time / last opened)');
    // the big button opens the room: the same start call, the same refresh and the same QR dialog as the console
    await page.getByRole('button', { name: '게임 방 열기', exact: true }).click();
    await page.locator('#game-room-dialog[open]').waitFor();
    const start = state.calls.find(call => call.path === '/api/games/game-0/start');
    assert.deepEqual(start.body, { class_id: 'c1' });
    assert.match(await page.locator('#game-room-detail').textContent(), /학급 방 코드: 4321/);
    assert.equal(await page.locator('#game-room-detail .game-join-qr canvas').count(), 1, 'the real QR renderer');
    assert.match(await page.locator('#notice').textContent(), /학급 게임 방을 열었습니다/);
    await page.keyboard.press('Escape');
    assert.equal(await page.locator('#game-room-dialog').isVisible(), false);
    await page.waitForFunction(() => !!document.activeElement.closest('#hall-panel'), null, { timeout: 2000 });   // the keyboard place stays inside the panel after the dialog closes
    // the panel now offers the QR and the close button
    await page.getByRole('button', { name: '참여 QR·코드 보기', exact: true }).waitFor();
    await page.getByRole('button', { name: '방 닫기', exact: true }).waitFor();
    const rooms = await page.evaluate(() => window.__corridor.rooms.at(-1));
    assert.deepEqual(rooms.sort(), ['game-0', 'game-1'], 'the scene is told about the new open room');
    assert.equal(await page.evaluate(() => window.__mounts), 1, 'opening a room does not put the pictures in a new order');
    assert.deepEqual(await page.evaluate(() => window.__corridor.games.map(g => g.id)).then(a => a.slice(0, 2)), ['game-1', 'game-0']);
    await page.getByRole('button', { name: '참여 QR·코드 보기', exact: true }).click();
    await page.locator('#game-room-dialog[open]').waitFor();
    await page.keyboard.press('Escape');
    // closing the room
    await page.getByRole('button', { name: '방 닫기', exact: true }).click();
    await page.getByRole('button', { name: '게임 방 열기', exact: true }).waitFor();
    assert.ok(state.calls.some(call => call.path === '/api/games/game-0/stop' && call.body.class_id === 'c1'));
    assert.match(await page.locator('#notice').textContent(), /게임 방을 닫았습니다/);
    // Esc closes the panel and puts the picture back
    const before = await page.evaluate(() => window.__corridor.reattached);
    await page.keyboard.press('Escape');
    await page.locator('#hall-panel').waitFor({ state: 'hidden' });
    assert.equal(await page.evaluate(() => window.__corridor.reattached), before + 1);
    assert.deepEqual(state.errors, []);
  });
});

browserTest('Enter on a content activity offers the question-set link, not a room', async () => {
  await withPage(playwright, { games: makeGames(3, []) }, async (page, state) => {
    await corridorReady(page);
    await page.locator('#hall-index > li:nth-child(3) button').click();     // game-2: content mode
    await page.waitForFunction(() => document.getElementById('hall-counter').textContent === '03 / 03');
    await page.keyboard.press('Enter');
    await page.locator('#hall-panel').waitFor({ state: 'visible' });
    const link = page.getByRole('link', { name: '문항 세트 만들기 / 모드 시작' });
    assert.match(await link.getAttribute('href'), /^\/game-content-teacher\.html\?class_id=c1$/);
    assert.equal(await page.getByRole('button', { name: '게임 방 열기' }).count(), 0);
    assert.equal(await page.locator('#hall-next').count(), 0, 'the last game has no next game');
  });
});

browserTest('"next game" closes the panel, walks on and opens the next one', async () => {
  await withPage(playwright, { games: makeGames(4, []) }, async (page, state) => {
    await corridorReady(page);
    await page.keyboard.press('Enter');
    await page.locator('#hall-panel h2').filter({ hasText: '합성 게임 1' }).waitFor();
    await page.locator('#hall-next').click();
    await page.locator('#hall-panel h2').filter({ hasText: '합성 게임 2' }).waitFor({ timeout: 5000 });
    assert.deepEqual(await page.evaluate(() => window.__corridor.detached), [0, 1]);
    assert.ok(await page.evaluate(() => window.__corridor.reattached) >= 1);
    // the X button closes too
    await page.locator('#hall-panel-close').click();
    await page.locator('#hall-panel').waitFor({ state: 'hidden' });
  });
});

for (const [name, options] of [
  ['the scene is turned off (flag)', { flags: { __GM_CORRIDOR_OFF__: true } }],
  ['prefers-reduced-motion', { reducedMotion: 'reduce' }],
  ['high contrast', { init: () => document.addEventListener('DOMContentLoaded', () => document.body.classList.add('theme-high-contrast')) }],
  ['forced colors', { forcedColors: 'active' }],
  ['a device with 2 GB of memory', { init: () => Object.defineProperty(navigator, 'deviceMemory', { get: () => 2 }) }],
  ['two cores', { init: () => Object.defineProperty(navigator, 'hardwareConcurrency', { get: () => 2 }) }],
]) {
  browserTest('list screen instead of the corridor: ' + name, async () => {
    await withPage(playwright, { games: makeGames(4, [1]), ...options }, async (page, state) => {
      await ready(page);
      await page.locator('#games .card').first().waitFor();
      assert.equal(await page.evaluate(() => document.body.classList.contains('hall-fallback')), true);
      assert.equal(await page.evaluate(() => document.body.classList.contains('hall-corridor')), false);
      assert.equal(await page.locator('#hall').isVisible(), false);
      assert.equal(state.corridorRequests, 0, 'the scene module is never loaded');
      // the same console cells with their same ids and their same behavior
      for (const id of ['game-class-select', 'active-games', 'active-room-count', 'game-status-refresh', 'games', 'game-report', 'game-report-refresh', 'game-report-section', 'panel-operation']) {
        assert.equal(await page.locator('#' + id).count(), 1, '#' + id);
      }
      assert.equal(await page.locator('#panel-operation').isVisible(), true);
      assert.equal(await page.locator('#game-class-select').isVisible(), true, 'the class select sits in the bar pill');
      assert.equal(await page.locator('#hall-bar #game-class-select').count(), 1);
      assert.equal(await page.locator('#active-games #console-game-game-1').count(), 1, 'the open room is in the open rooms');
      assert.equal(await page.locator('#active-room-count').textContent(), '1개');
      await page.locator('#console-game-game-0').getByRole('button', { name: '학급 방 열기 · QR/코드 만들기', exact: true }).click();
      await page.locator('#game-room-dialog[open]').waitFor();
      assert.deepEqual(state.calls.find(call => call.path === '/api/games/game-0/start').body, { class_id: 'c1' });
      await page.keyboard.press('Escape');
      await page.locator('#active-room-count').filter({ hasText: '2개' }).waitFor();
      await page.locator('#hall-explore').click();
      await page.locator('#gm-bar').waitFor({ state: 'visible' });                // the collage, or the plain lists in high contrast
      await page.waitForFunction(() => window.GameConsoleUI.current() === 'explore');
      assert.deepEqual(state.errors, []);
    });
  });
}

browserTest('list screen when reduced motion or high contrast is switched on while the corridor is open', async () => {
  await withPage(playwright, { games: makeGames(4, [1]) }, async (page, state) => {
    await corridorReady(page);
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await page.waitForFunction(() => document.body.dataset.hallView === 'fallback');
    assert.equal(await page.evaluate(() => document.body.dataset.hallReason), 'reduced');
    assert.equal(await page.evaluate(() => window.__corridor.destroyed), 1, 'the scene is taken down');
    await page.locator('#games .card').first().waitFor();
    // and back to the corridor when it is switched off again
    await page.emulateMedia({ reducedMotion: 'no-preference' });
    await page.waitForFunction(() => document.body.dataset.hallView === 'corridor');
    assert.equal(await page.locator('#hall').isVisible(), true);
    await page.evaluate(() => document.body.classList.add('theme-high-contrast'));
    await page.waitForFunction(() => document.body.dataset.hallView === 'fallback');
    assert.equal(await page.evaluate(() => document.body.dataset.hallReason), 'contrast');
    assert.deepEqual(state.errors, []);
  });
});

browserTest('list screen instead of the corridor: the scene module fails to load', async () => {
  await withPage(playwright, { corridor: 'fail', games: makeGames(3, []) }, async (page, state) => {
    await ready(page);
    await page.locator('#games .card').first().waitFor();
    assert.equal(await page.evaluate(() => document.body.dataset.hallView), 'fallback');
    assert.equal(await page.evaluate(() => document.body.dataset.hallReason), 'failed');
    assert.equal(await page.locator('#panel-operation').isVisible(), true);
    assert.equal(state.corridorRequests, 1);
  });
});

browserTest('the corridor does not use the saved theme: dark, light or none, it is the same black, and it writes no theme value', async () => {
  for (const saved of ['dark', 'light', null]) {
    await withPage(playwright, {
      init: saved ? `localStorage.setItem('thinkgrow-theme', '${saved}'); window.__sets = []; const set = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { window.__sets.push(k); return set.call(this, k, v); };`
        : `window.__sets = []; const set = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { window.__sets.push(k); return set.call(this, k, v); };`,
    }, async (page) => {
      await corridorReady(page);
      await settle(page);
      const body = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);
      assert.equal(body, 'rgb(11, 11, 14)', 'the corridor black for the saved theme ' + saved);
      await page.keyboard.press('ArrowDown'); await page.keyboard.press('Enter');
      await page.locator('#hall-panel').waitFor();
      await page.keyboard.press('Escape');
      await page.locator('#hall-report').click();
      await page.keyboard.press('Escape');
      assert.deepEqual((await page.evaluate(() => window.__sets)).filter(key => key === 'thinkgrow-theme'), [], 'no theme value is written');
    });
  }
});

browserTest('"전체 게임" goes to #explore with a 0.2 second fade; the bar button "게임 관제실" comes back to the entrance', async () => {
  await withPage(playwright, { games: makeGames(5, [2]) }, async (page, state) => {
    await corridorReady(page);
    await page.keyboard.press('ArrowDown');
    await page.keyboard.press('ArrowDown');
    await page.waitForFunction(() => document.getElementById('hall-counter').textContent === '03 / 05');
    await page.locator('#hall-explore').click();
    assert.equal(await page.evaluate(() => document.body.classList.contains('hall-leaving')), true, 'fading out');
    await page.locator('#gm-collage').waitFor({ state: 'visible', timeout: 3000 });
    assert.equal(await page.evaluate(() => location.hash), '#explore');
    assert.equal(await page.evaluate(() => window.GameConsoleUI.current()), 'explore');
    assert.equal(await page.locator('#hall').isVisible(), false);
    assert.equal(await page.locator('#gm-bar').isVisible(), true);
    assert.equal(await page.evaluate(() => document.getElementById('game-class-select').parentElement.id), 'controls', 'the class select is back in its own place');
    const replays = await page.evaluate(() => window.__corridor.replays);
    await page.locator('#gm-to-hall').click();
    await page.locator('#hall').waitFor({ state: 'visible' });
    assert.equal(await page.locator('#hall-counter').textContent(), '01 / 05', 'always the entrance, never the last place');
    await page.waitForFunction(r => window.__corridor.replays > r, replays);
    assert.equal(await page.evaluate(() => window.__corridor.progress.at(-1)), 0);
    assert.equal(await page.evaluate(() => scrollY), 0);
    assert.equal(await page.evaluate(() => document.getElementById('hall-class-slot').contains(document.getElementById('game-class-select'))), true);
    assert.equal(await page.evaluate(() => window.__mounts), 1, 'the same scene is shown again');
    assert.deepEqual(state.errors, []);
  });
});

browserTest('switching the class lays the corridor out again from the entrance', async () => {
  await withPage(playwright, { gamesByClass: {
    c1: makeGames(3, []), c2: makeGames(4, [2]).map(game => ({ ...game, id: 'b-' + game.id })),
  } }, async (page, state) => {
    await corridorReady(page);
    assert.equal(await page.locator('#hall-counter').textContent(), '01 / 03');
    await page.locator('#game-class-select').selectOption('c2');
    await page.waitForFunction(() => window.__corridor.games.length === 4);
    assert.deepEqual(await page.evaluate(() => window.__corridor.games.map(g => g.id)), ['b-game-2', 'b-game-0', 'b-game-1', 'b-game-3']);
    assert.equal(await page.locator('#hall-counter').textContent(), '01 / 04');
    assert.equal(await page.locator('#hall-room').textContent(), '열린 방 · 참여 12명');
    assert.ok(state.calls.some(call => call.path === '/api/games/status' && call.query === '?class_id=c2'));
    assert.equal(await page.evaluate(() => window.__mounts), 2);
  });
});

browserTest('the learning report button opens the console report as a bottom sheet and Esc closes it', async () => {
  await withPage(playwright, {}, async (page, state) => {
    await corridorReady(page);
    assert.equal(await page.locator('#game-report-section').isVisible(), false);
    const before = state.calls.filter(call => call.path === '/api/games/report').length;
    await page.locator('#hall-report').click();
    await page.locator('#game-report-section').waitFor({ state: 'visible' });
    assert.equal(await page.locator('#hall-report').getAttribute('aria-expanded'), 'true');
    await page.waitForTimeout(200);
    assert.ok(state.calls.filter(call => call.path === '/api/games/report').length > before, 'the report is requested again');
    assert.match(await page.locator('#game-report').textContent(), /합성 리포트/);
    const box = await page.locator('#game-report-section').boundingBox();
    assert.ok(box.y + box.height >= 790, 'a sheet at the bottom of the screen');
    await page.keyboard.press('Escape');
    await page.locator('#game-report-section').waitFor({ state: 'hidden' });
    assert.equal(await page.locator('#hall-report').getAttribute('aria-expanded'), 'false');
    await page.locator('#hall-report').click();
    await page.locator('#hall-report-close').click();
    await page.locator('#game-report-section').waitFor({ state: 'hidden' });
  });
});

browserTest('no horizontal scroll at 390, 768 and 1280, in the corridor, with the panel and the report open, and in the list screen', async () => {
  for (const width of [390, 768, 1280]) {
    const viewport = { width, height: width === 390 ? 844 : 900 };
    await withPage(playwright, { viewport, games: makeGames(6, [0, 3]) }, async (page) => {
      await corridorReady(page);
      await settle(page);
      const wide = () => page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: innerWidth, body: document.body.scrollWidth }));
      let m = await wide(); assert.ok(m.scroll <= m.width, 'corridor ' + width + ' ' + JSON.stringify(m));
      await page.keyboard.press('Enter');
      await page.locator('#hall-panel').waitFor();
      m = await wide(); assert.ok(m.scroll <= m.width, 'panel ' + width + ' ' + JSON.stringify(m));
      await page.keyboard.press('Escape');
      await page.locator('#hall-report').click();
      await page.locator('#game-report-section').waitFor();
      m = await wide(); assert.ok(m.scroll <= m.width, 'report ' + width + ' ' + JSON.stringify(m));
      const bar = await page.locator('#hall-bar').boundingBox();
      assert.ok(bar.x >= 0 && bar.x + bar.width <= width + 1, 'the bar fits');
    });
    await withPage(playwright, { viewport, games: makeGames(6, [0, 3]), flags: { __GM_CORRIDOR_OFF__: true } }, async (page) => {
      await ready(page);
      await page.locator('#games .card').first().waitFor();
      const m = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: innerWidth }));
      assert.ok(m.scroll <= m.width, 'list screen ' + width + ' ' + JSON.stringify(m));
    });
  }
});

browserTest('contrast: text and buttons on the dark corridor and on the cream list screen pass WCAG AA', async () => {
  const lines = [];
  await withPage(playwright, { games: makeGames(5, [1]) }, async (page) => {
    await corridorReady(page);
    await page.keyboard.press('Enter');
    await page.locator('#hall-panel').waitFor();
    await page.waitForTimeout(500);
    const black = await varColor(page, '--hall-black');
    const door = await varColor(page, '--hall-door');
    const pairs = [
      ['info: counter', '#hall-counter'], ['info: big name', '#hall-name'], ['info: line', '#hall-meta-text'], ['info: room line', '#hall-room'],
      ['bar: title', '.hall-title'], ['bar: pill', '#hall-explore'], ['bar: link pill', '.hall-pills a'], ['bar: class select', '#game-class-select'],
      ['index: current name', '.hall-index button[aria-current="true"]'], ['hint', '#hall-hint'],
      ['panel: kicker', '#hall-panel-kicker'], ['panel: title', '#hall-panel h2'], ['panel: description (muted)', '#hall-panel-desc'], ['panel: spec key (muted)', '#hall-spec dt'],
      ['panel: spec value', '#hall-spec dd'], ['panel: pill button', '#hall-next'], ['panel: close', '#hall-panel-close'],
    ];
    for (const [label, selector] of pairs) {
      const fg = over(await colorOf(page, selector), black);
      const r = ratio(fg.map(Math.round), black);
      lines.push(label.padEnd(30) + r.toFixed(2) + ':1');
      assert.ok(r >= 4.5, label + ' ' + r.toFixed(2));
    }
    // the notice toast and the QR dialog (both are the console's own, shown over the corridor)
    await page.evaluate(() => { window.CloudGamesOps.say('합성 알림 문장'); window.CloudGamesOps.showRoom('game-1'); });
    await page.locator('#game-room-dialog[open]').waitFor();
    for (const [label, selector, bgSelector] of [['toast: notice text', '#notice', '#notice'], ['dialog: title', '#game-room-title', '#game-room-dialog'],
      ['dialog: room code line', '#game-room-detail p', '#game-room-dialog'], ['dialog: participation link', '#game-room-detail a', '#game-room-dialog'], ['dialog: close button', '#game-room-dialog button', '#game-room-dialog']]) {
      const bg = await colorOf(page, bgSelector, 'backgroundColor');
      const r = ratio(over(await colorOf(page, selector), bg).map(Math.round), bg.slice(0, 3).map(Math.round));
      lines.push(label.padEnd(30) + r.toFixed(2) + ':1'); assert.ok(r >= 4.5, label + ' ' + r.toFixed(2));
    }
    // the big cream button carries black text on the cream door color
    const big = ratio(await colorOf(page, '#hall-panel .hall-big'), await colorOf(page, '#hall-panel .hall-big', 'backgroundColor'));
    lines.push('panel: big button (black on cream)'.padEnd(30) + big.toFixed(2) + ':1'); assert.ok(big >= 4.5);
    // kind colors next to text: 3:1 for graphics
    for (const kind of ['together', 'browser', 'content']) {
      const r = ratio(await varColor(page, '--hall-kind-' + kind), black);
      lines.push(('kind color ' + kind + ' on black (graphic)').padEnd(30) + r.toFixed(2) + ':1'); assert.ok(r >= 3, kind + ' ' + r.toFixed(2));
    }
    // white lines of the grid (rgba .55 on black) against black: 3:1
    const line = ratio(over([255, 255, 255, 0.55], black).map(Math.round), black);
    lines.push('grid line white 55% on black'.padEnd(30) + line.toFixed(2) + ':1'); assert.ok(line >= 3);
    const doorOnBlack = ratio(door, black);
    lines.push('cream door on black'.padEnd(30) + doorOnBlack.toFixed(2) + ':1'); assert.ok(doorOnBlack >= 3);
  });
  await withPage(playwright, { games: makeGames(5, [1]).map(game => (game.id === 'game-3' ? { ...game, runtime_type: 'server', server_games_enabled: false } : game)), flags: { __GM_CORRIDOR_OFF__: true } }, async (page) => {
    await ready(page);
    await page.locator('#games .card').first().waitFor();
    // the warning badge is the one of a server game whose runtime is switched off (engine games no longer raise it)
    assert.match(await page.locator('#console-game-game-3 .game-badge').getAttribute('class'), /is-blocked/);
    await page.evaluate(() => window.CloudGamesOps.say('합성 알림 문장'));
    const cream = await varColor(page, '--hall-door');
    for (const [label, selector] of [['list: bar title', '.hall-title'], ['list: pill', '#hall-explore'], ['list: section title', '#panel-operation h2'], ['list: card title', '#console-game-game-0 .game-title'],
      ['list: card meta (muted)', '#console-game-game-0 .game-meta'], ['list: button', '#console-game-game-0 .game-actions button'], ['list: description (muted)', '.section-description'],
      ['list: running badge', '#console-game-game-1 .game-badge'], ['list: not-running badge', '#console-game-game-0 .game-badge'],
      ['list: blocked badge (warning)', '#console-game-game-3 .game-badge'], ['list: notice toast', '#notice']]) {
      const own = await colorOf(page, selector === '#notice' ? '#notice' : '#hall-bar', 'backgroundColor');
      const ground = own[3] === 1 ? own : cream;
      const fg = over(await colorOf(page, selector), ground);
      const r = ratio(fg.map(Math.round), ground.slice(0, 3).map(Math.round));
      lines.push(label.padEnd(30) + r.toFixed(2) + ':1'); assert.ok(r >= 4.5, label + ' ' + r.toFixed(2));
    }
  });
  console.log('# contrast (WCAG)\n# ' + lines.join('\n# '));
});

browserTest('the corridor auto poster: dark ground, line pattern, the kind color frame; other themes are unchanged', async () => {
  await withPage(playwright, {}, async (page) => {
    await corridorReady(page);
    const out = await page.evaluate(() => {
      const results = {};
      const read = name => { const ctx = document.createElement('canvas').getContext('2d'); ctx.fillStyle = getComputedStyle(document.body).getPropertyValue(name).trim(); return ctx.fillStyle; };
      for (const kind of ['together', 'browser', 'content']) {
        const canvas = document.createElement('canvas');
        const ret = window.MarketPoster.draw(canvas, { type: 'game', title: '합성 포스터 ' + kind, subject: '수학', grade_band: '4학년', hall_kind: kind }, { theme: 'corridor', ratio: { w: 4, h: 3 }, width: 400, dpr: 1 });
        const g = canvas.getContext('2d');
        const px = (x, y) => '#' + [...g.getImageData(x, y, 1, 1).data].slice(0, 3).map(v => v.toString(16).padStart(2, '0')).join('');
        results[kind] = { same: ret === canvas, w: canvas.width, h: canvas.height, frame: px(1, 150), corner: px(20, 280), kindColor: read('--hall-kind-' + kind) };
      }
      const light = document.createElement('canvas'); window.MarketPoster.draw(light, { type: 'game', title: '합성' }, { width: 200, dpr: 1 });
      results.light = { w: light.width, h: light.height };
      return results;
    });
    for (const kind of ['together', 'browser', 'content']) {
      assert.equal(out[kind].same, true); assert.equal(out[kind].w, 400); assert.equal(out[kind].h, 300, '4:3');
      assert.equal(out[kind].frame, out[kind].kindColor, kind + ' frame uses the kind color');
    }
    assert.notEqual(out.together.frame, out.browser.frame);
    assert.deepEqual(out.light, { w: 200, h: 250 }, 'the marketplace game poster keeps its 4:5 ratio');
  });
});

browserTest('what the HTML layer passes to the scene: games, colors from the stylesheet, and no thumbnails requested for games without a picture', async () => {
  await withPage(playwright, { games: makeGames(3, [0]) }, async (page, state) => {
    await corridorReady(page);
    const seen = await page.evaluate(() => ({ colors: window.__corridor.opts.colors, phone: window.__corridor.opts.phone, keys: Object.keys(window.CloudGamesOps).sort(), game: window.__corridor.games[0] }));
    assert.deepEqual(Object.keys(seen.colors).sort(), ['black', 'browser', 'content', 'door', 'together']);
    assert.equal(seen.colors.black, '#0b0b0e');
    assert.equal(seen.phone, false);
    for (const key of ['snapshot', 'start', 'stop', 'showRoom', 'launch', 'refresh', 'refreshReport', 'subscribe', 'whenReady']) assert.ok(seen.keys.includes(key), key);
    assert.equal(seen.game.id, 'game-0'); assert.equal(seen.game.running, true); assert.equal(seen.game.mode, 'together');
    // a poster is drawn for a game without a picture (no request to a missing file)
    const drawn = await page.evaluate(async () => { const canvas = await window.__corridor.opts.loadArt(window.__corridor.games[1], 1024); return { tag: canvas.tagName, w: canvas.width, h: canvas.height }; });
    assert.equal(drawn.tag, 'CANVAS'); assert.equal(drawn.w / drawn.h, 4 / 3);
  });
});

browserTest('game pictures: every built-in game that has a file is listed, and no listed file is missing', async () => {
  const dir = path.join(site, 'game-art');
  const files = fs.existsSync(dir) ? fs.readdirSync(dir).filter(name => name.endsWith('.webp')).map(name => name.slice(0, -5)).sort() : [];
  const listed = require(path.join(site, 'games-hall.js')).ART_IDS.slice().sort();
  assert.deepEqual(listed, files, 'ART_IDS in games-hall.js matches cloud/site/game-art/*.webp');
  for (const id of files) assert.ok(fs.statSync(path.join(dir, id + '.webp')).size <= 80 * 1024, id + ' is at most 80 KB');
});

// ---- the real scene module (three.js with a software GL): what the fake cannot show
const SOFT_GL = ['--disable-dev-shm-usage', '--enable-unsafe-swiftshader', '--use-angle=swiftshader', '--ignore-gpu-blocklist'];
const realScene = (name, options, fn) => browserTest('real scene: ' + name, async () => {
  await withPage(playwright, { corridor: 'real', flags: { __GM_CORRIDOR_FORCE__: true }, launch: { args: SOFT_GL }, ...options }, async (page, state, context) => {
    await page.waitForFunction(() => document.body.dataset.hallView, null, { timeout: 20000 });
    if (!(await page.evaluate(() => !!document.createElement('canvas').getContext('webgl2')))) { console.log('# no WebGL here: "' + name + '" is skipped'); return undefined; }
    return fn(page, state, context);
  });
});

realScene('draws only when needed, pauses when the corridor is left or the tab is hidden, and frees everything on destroy', { games: makeGames(5, []) }, async (page, state) => {
  await page.waitForSelector('#hall-host[data-state="ready"]', { timeout: 20000 });
  assert.equal(await page.evaluate(() => document.querySelector('#hall-host canvas').getAttribute('aria-hidden')), 'true');
  await page.waitForTimeout(1500);                                         // the 0.6 second entrance is over
  const drawn = () => page.evaluate(() => window.GameHall.scene.stats().drawn);
  const a = await drawn();
  await page.waitForTimeout(900);
  assert.equal(await drawn(), a, 'nothing moves and no room is open: no frame is drawn');
  assert.equal(await page.evaluate(() => window.GameHall.scene.stats().rendering), false);
  await page.keyboard.press('ArrowDown');                                   // walking draws frames again
  await page.waitForTimeout(900);
  const b = await drawn();
  assert.ok(b > a, 'walking draws');
  let still = b;
  for (let i = 0; i < 12; i += 1) {                                         // a software GL is slow: wait until the frame count stops growing
    await page.waitForTimeout(700);
    const now = await drawn();
    if (now === still) break;
    still = now;
  }
  await page.waitForTimeout(700);
  assert.equal(await drawn(), still, 'and stops again when it arrived');
  await page.locator('#hall-explore').click();                              // leaving the corridor pauses the scene
  await page.locator('#gm-collage').waitFor({ state: 'visible' });
  assert.equal(await page.evaluate(() => window.GameHall.scene.isPaused()), true);
  const c = await drawn();
  await page.waitForTimeout(600);
  assert.equal(await drawn(), c);
  await page.locator('#gm-to-hall').click();
  await page.waitForFunction(() => window.GameHall.scene && !window.GameHall.scene.isPaused());
  // destroy gives back the canvas
  assert.equal(await page.evaluate(() => { const scene = window.GameHall.scene; scene.destroy(); return document.querySelectorAll('#hall-host canvas').length; }), 0);
  assert.deepEqual(state.errors, []);
});

realScene('an open room keeps breathing, at most about 30 frames a second', { games: makeGames(5, [0]) }, async (page) => {
  await page.waitForSelector('#hall-host[data-state="ready"]', { timeout: 20000 });
  await page.waitForTimeout(1500);
  const before = await page.evaluate(() => window.GameHall.scene.stats().drawn);
  await page.waitForTimeout(2000);
  const frames = (await page.evaluate(() => window.GameHall.scene.stats().drawn)) - before;
  assert.ok(frames > 5, 'the open room breathes: ' + frames);
  assert.ok(frames <= 2 * 33 + 6, 'not faster than about 30 per second: ' + frames);
});

realScene('the entrance lights up in 0.6 seconds and a press or a scroll ends it at once', { games: makeGames(5, [1]) }, async (page) => {
  await page.waitForSelector('#hall-host[data-state="ready"]', { timeout: 20000 });
  assert.equal(await page.evaluate(() => { window.GameHall.scene.replayIntro(); return window.GameHall.scene.isIntroPlaying(); }), true, 'the entrance has just started');
  await page.mouse.click(600, 400);
  assert.equal(await page.evaluate(() => window.GameHall.scene.isIntroPlaying()), false, 'a press ends it');
  await page.evaluate(() => window.GameHall.scene.replayIntro());
  assert.equal(await page.evaluate(() => window.GameHall.scene.isIntroPlaying()), true);
  await page.mouse.wheel(0, 120);
  await page.waitForTimeout(200);
  assert.equal(await page.evaluate(() => window.GameHall.scene.isIntroPlaying()), false, 'a scroll ends it');
  await page.evaluate(() => window.GameHall.scene.replayIntro());
  await page.waitForTimeout(900);
  assert.equal(await page.evaluate(() => window.GameHall.scene.isIntroPlaying()), false, 'it ends by itself after 0.6 seconds');
});

browserTest('real scene: WebGL that cannot start falls back to the list screen', async () => {
  await withPage(playwright, { corridor: 'real', games: makeGames(4, [1]), flags: { __GM_CORRIDOR_FORCE__: true }, launch: { args: ['--disable-dev-shm-usage', '--disable-3d-apis'] } }, async (page, state) => {
    await ready(page);
    await page.waitForFunction(() => document.body.dataset.hallView === 'fallback', null, { timeout: 15000 });
    assert.equal(await page.evaluate(() => document.body.dataset.hallReason), 'failed');
    await page.locator('#games .card').first().waitFor();
    assert.equal(await page.locator('#panel-operation').isVisible(), true);
    assert.equal(await page.locator('#hall').isVisible(), false);
    assert.equal(await page.locator('#hall-host canvas').count(), 0);
  });
});

// ===================================================================== GMDOOR: corridor -> collage "through the door into the light"
// The scene is the door-capable fake (beginDoor / setDoor / endDoor are recorded in window.__corridor.door); the real scene is checked at the end.
const doorWorld = (extra = {}) => ({ corridor: 'fake-door', games: makeGames(5, [2]), ...extra });
const doorLog = page => page.evaluate(() => ({ begin: window.__corridor.door.begin.slice(), sets: window.__corridor.door.sets.length, ends: window.__corridor.door.ends.length, endRenders: window.__corridor.door.endRenders.slice(), paused: window.__corridor.paused, resumed: window.__corridor.resumed }));
const doorIdle = page => page.waitForFunction(() => !window.GamesDoor.running, null, { timeout: 8000 });
const tailGeometry = page => page.evaluate(() => {
  const stage = document.getElementById('hall-stage'), section = document.getElementById('hall');
  return { top: section.getBoundingClientRect().top + scrollY, step: stage.clientHeight * 0.7, tail: stage.clientHeight * 0.6, n: window.GameHall.games.length };
});

browserTest('door: "전체 게임" plays the 1.3 second door transition, ends on #explore, stops the scene and puts the focus on the first category name', async () => {
  await withPage(playwright, doorWorld(), async (page, state) => {
    await corridorReady(page);
    await settle(page);
    await page.evaluate(() => { window.__liveTexts = []; new MutationObserver(() => window.__liveTexts.push(document.getElementById('gm-door-live').textContent)).observe(document.getElementById('gm-door-live'), { childList: true, characterData: true, subtree: true }); });
    const t0 = Date.now();
    await page.locator('#hall-explore').click();
    assert.equal(await page.evaluate(() => window.GamesDoor.running), true, 'the transition runs');
    assert.equal(await page.evaluate(() => document.body.classList.contains('gm-door')), true);
    assert.equal(await page.evaluate(() => document.body.classList.contains('hall-leaving')), false, 'not the 0.2 second fade');
    await doorIdle(page);
    const took = Date.now() - t0;
    assert.ok(took >= 1200 && took < 3500, 'about 1.3 seconds (plus the 0.4 second approach), took ' + took);
    assert.equal(await page.evaluate(() => location.hash), '#explore');
    assert.equal(await page.evaluate(() => window.GameConsoleUI.current()), 'explore');
    assert.equal(await page.evaluate(() => document.body.classList.contains('gm-door')), false, 'all temporary layers are gone');
    assert.equal(await page.locator('.gm-door-veil, .gm-door-clone').count(), 0);
    const log = await doorLog(page);
    assert.deepEqual(log.begin, [5], 'the scene is told to stand at the door (5 games)');
    assert.ok(log.sets > 3, 'drawn frame by frame: ' + log.sets);
    assert.equal(log.ends, 1);
    assert.equal(log.endRenders[0], false, 'no extra frame at the end');
    assert.ok(log.paused >= 1, 'the scene is stopped');
    assert.equal(await page.evaluate(() => window.__corridor.replays), 0, 'no entrance replay');
    // the focus is on the first category name; the count is read once
    const focus = await page.evaluate(() => ({ cls: document.activeElement.className, text: document.activeElement.textContent }));
    assert.match(focus.cls, /gm-label/);
    assert.match(focus.text, /함께 하는 게임/);
    await page.waitForFunction(() => window.__liveTexts.some(text => /^전체 게임 \d+개$/.test(text)));
    assert.equal(await page.evaluate(() => window.__liveTexts.filter(text => text).length), 1, 'read once');
    assert.equal(await page.locator('#gm-bar').isVisible(), true);
    assert.equal(await page.locator('#hall').isVisible(), false);
    assert.equal(await page.evaluate(() => document.getElementById('game-class-select').parentElement.id), 'controls');
    // every picture of the corridor games is in the collage, and what flew in sits exactly where the collage put it
    const placed = await page.evaluate(() => window.GamesDoor.lastRun.items.map(entry => ({ last: entry.last, now: (() => { const r = entry.el.getBoundingClientRect(); return { x: r.left, y: r.top, w: r.width, h: r.height }; })(), opacity: getComputedStyle(entry.el).opacity })));
    assert.equal(placed.length, 5);
    for (const row of placed) {
      assert.ok(row.last, 'every picture flew');
      for (const key of ['x', 'y', 'w', 'h']) assert.ok(Math.abs(row.last[key] - row.now[key]) < 0.5, key + ' ' + row.last[key] + ' vs ' + row.now[key]);
      assert.equal(row.opacity, '1');
    }
    assert.deepEqual(state.errors, []);
  });
});

browserTest('door: the same direction is ignored, and a wheel or another request while it plays jumps to the end state first and then continues', async () => {
  await withPage(playwright, doorWorld(), async (page, state) => {
    await corridorReady(page);
    await settle(page);
    await page.locator('#hall-explore').click();
    const twice = await page.evaluate(() => [window.GamesDoor.forward('button'), window.GamesDoor.forward('button')]);
    assert.deepEqual(twice, [true, true], 'handled, but nothing new starts');
    await doorIdle(page);
    assert.deepEqual((await doorLog(page)).begin, [5], 'one run only');
    assert.equal(await page.evaluate(() => window.GameConsoleUI.current()), 'explore');
    // a wheel while it plays jumps to the collage at once
    await page.locator('#gm-to-hall').click();
    await page.waitForFunction(() => window.GameConsoleUI.current() === 'operation' && !window.GamesDoor.running, null, { timeout: 8000 });
    await page.locator('#hall-counter').waitFor();
    await page.locator('#hall-explore').click();
    await page.waitForFunction(() => window.GamesDoor.running);
    await page.mouse.wheel(0, 20);
    await page.waitForFunction(() => window.GameConsoleUI.current() === 'explore', null, { timeout: 1000 });
    assert.equal(await page.evaluate(() => window.GamesDoor.running), false, 'skipped to the end state');
    assert.equal(await page.evaluate(() => document.body.classList.contains('gm-door')), false);
    // the other direction right after: the first one is finished at once (end state, its address), the new request is then answered normally
    await page.evaluate(() => window.GamesDoor.back({ origin: 'button' }));
    await page.waitForFunction(() => window.GamesDoor.running);
    const asked = await page.evaluate(() => ({ answer: window.GamesDoor.forward('button'), hash: location.hash, tab: window.GameConsoleUI.current(), running: window.GamesDoor.running }));
    assert.equal(asked.tab, 'operation', 'the back run was finished, not undone');
    assert.equal(asked.hash, '#operation');
    assert.equal(asked.answer, false, 'the corridor is not ready for another run this very moment: the caller changes the view directly');
    assert.equal(asked.running, false);
    assert.deepEqual(state.errors, []);
  });
});

browserTest('door: reduced motion, the 3D-off flag, high contrast and a direct #explore address never play it (0.2 second fade or nothing)', async () => {
  for (const [name, options] of [['reduced motion', { reducedMotion: 'reduce' }], ['3D off', { flags: { __GM_CORRIDOR_OFF__: true } }], ['forced colors', { forcedColors: 'active' }]]) {
    await withPage(playwright, doorWorld(options), async (page, state) => {
      await ready(page);
      await settle(page);
      assert.equal(await page.evaluate(() => document.body.dataset.hallView), 'fallback', name);
      await page.locator('#hall-explore').click();
      await page.waitForFunction(() => window.GameConsoleUI.current() === 'explore');
      assert.equal(await page.evaluate(() => window.GamesDoor.calls), 0, name + ': the transition function was never called');
      assert.equal(await page.evaluate(() => window.GamesDoor.running), false);
      assert.equal(await page.evaluate(() => window.__corridor === undefined), true, name + ': no scene, so no door calls');
      assert.deepEqual(state.errors, []);
    });
  }
  await withPage(playwright, doorWorld({ url: '/cloud-games.html#explore' }), async (page, state) => {
    await ready(page);
    await settle(page);
    assert.equal(await page.evaluate(() => window.GameConsoleUI.current()), 'explore');
    assert.equal(await page.evaluate(() => window.GamesDoor.calls), 0, 'a direct address plays nothing');
    assert.equal(await page.evaluate(() => document.body.classList.contains('gm-door')), false);
    assert.equal(state.corridorRequests, 0);
  });
  // high contrast switched on while the corridor is open
  await withPage(playwright, doorWorld(), async (page) => {
    await corridorReady(page);
    await page.evaluate(() => document.body.classList.add('theme-high-contrast'));
    await page.waitForFunction(() => document.body.dataset.hallView === 'fallback');
    await page.locator('#hall-explore').click();
    await page.waitForFunction(() => window.GameConsoleUI.current() === 'explore');
    assert.equal(await page.evaluate(() => window.GamesDoor.calls), 0, 'high contrast');
  });
});

browserTest('door: scrolling past the door is the progress; stopping at 0.4 goes back, stopping at 0.6 goes through', async () => {
  await withPage(playwright, doorWorld(), async (page, state) => {
    await corridorReady(page);
    await settle(page);
    const g = await tailGeometry(page);
    assert.ok(g.tail > 100);
    assert.equal(await page.evaluate(() => document.getElementById('hall').style.getPropertyValue('--hall-tail')), '60svh', 'the scroll room after the door exists when the scene can play it');
    // 0.4 and let go: back to the door, nothing changes
    const mid = await page.evaluate(y => { window.scrollTo(0, y); return new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve(window.GamesDoor.state)))); }, g.top + g.n * g.step + 0.4 * g.tail);
    assert.ok(mid, 'the scroll started the transition');
    assert.equal(mid.mode, 'scrub');
    assert.ok(Math.abs(mid.t - 0.4) < 0.03, 't ' + mid.t);
    await doorIdle(page);
    assert.equal(await page.evaluate(() => window.GameConsoleUI.current()), 'operation');
    assert.equal(await page.evaluate(() => location.hash), '');
    assert.equal(await page.evaluate(() => document.body.classList.contains('gm-door')), false);
    let log = await doorLog(page);
    assert.equal(log.ends, 1);
    assert.equal(log.endRenders[0], true, 'the corridor is drawn again at the door');
    assert.ok(Math.abs(await page.evaluate(() => scrollY) - (g.top + g.n * g.step)) < 2, 'put back in front of the door');
    assert.equal(await page.locator('#hall-counter').textContent(), 'END');
    // scrolling in and then back out before letting go rewinds without going through
    await page.evaluate(y => window.scrollTo(0, y), g.top + g.n * g.step + 0.2 * g.tail);
    await page.waitForFunction(() => window.GamesDoor.running);
    await page.evaluate(y => window.scrollTo(0, y), g.top + g.n * g.step - 5);
    await page.waitForFunction(() => !window.GamesDoor.running, null, { timeout: 3000 });
    assert.equal(await page.evaluate(() => window.GameConsoleUI.current()), 'operation');
    // 0.6 and let go: through
    await page.evaluate(y => window.scrollTo(0, y), g.top + g.n * g.step + 0.6 * g.tail);
    await page.waitForFunction(() => window.GamesDoor.running);
    await page.waitForFunction(() => window.GameConsoleUI.current() === 'explore', null, { timeout: 5000 });
    assert.equal(await page.evaluate(() => location.hash), '#explore');
    assert.equal(await page.evaluate(() => window.GamesDoor.running), false);
    log = await doorLog(page);
    assert.equal(log.ends, 3, 'each run ended exactly once');
    assert.ok(log.paused >= 1);
    assert.deepEqual(state.errors, []);
  });
});

browserTest('door: a scene without the door calls keeps the 0.2 second fade and no extra scroll room; the door code adds no color', async () => {
  await withPage(playwright, { games: makeGames(5, [2]) }, async (page) => {            // the plain fake (no beginDoor)
    await corridorReady(page);
    await settle(page);
    assert.equal(await page.evaluate(() => document.getElementById('hall').style.getPropertyValue('--hall-tail')), '', 'no scroll room without door support');
    await page.locator('#hall-explore').click();
    assert.equal(await page.evaluate(() => document.body.classList.contains('hall-leaving')), true, 'the old fade');
    await page.waitForFunction(() => window.GameConsoleUI.current() === 'explore');
    assert.equal(await page.evaluate(() => window.GamesDoor.calls), 0);
  });
  const door = fs.readFileSync(path.join(site, 'games-door.js'), 'utf8');
  assert.doesNotMatch(door, /#[0-9a-fA-F]{3,8}\b/);
  assert.match(hallSource, /GMDOOR/);
});

browserTest('door: no horizontal scroll at 390 during or after the transition', async () => {
  await withPage(playwright, doorWorld({ viewport: { width: 390, height: 780 } }), async (page, state) => {
    await corridorReady(page);
    await settle(page);
    await page.locator('#hall-explore').click();
    for (let i = 0; i < 8; i += 1) {
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1 && document.body.scrollWidth <= window.innerWidth + 1), 'frame ' + i);
      await page.waitForTimeout(180);
    }
    await doorIdle(page);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1));
    assert.equal(await page.evaluate(() => window.GameConsoleUI.current()), 'explore');
    assert.deepEqual(state.errors, []);
  });
});

// the real scene (software GL): the door transition draws without errors and the corridor comes back in front of the same games
realScene('door: forward and back with the real scene (software GL), no errors, the corridor is drawn again at the entrance', { games: makeGames(5, [1]) }, async (page, state) => {
  await page.waitForSelector('#hall-host[data-state="ready"]', { timeout: 20000 });
  await page.waitForTimeout(1200);
  await page.locator('#hall-explore').click();
  await page.waitForFunction(() => window.GameConsoleUI.current() === 'explore' && !window.GamesDoor.running, null, { timeout: 20000 });
  assert.equal(await page.evaluate(() => window.GameHall.scene.isPaused()), true);
  await page.locator('#gm-to-hall').click();
  await page.waitForFunction(() => window.GameConsoleUI.current() === 'operation' && !window.GamesDoor.running, null, { timeout: 20000 });
  await page.waitForTimeout(400);
  assert.equal(await page.evaluate(() => window.GameHall.scene.isPaused()), false);
  assert.equal(await page.evaluate(() => window.GameHall.scene.isIntroPlaying()), false, 'the 0.6 second entrance is only for the first time');
  assert.equal(await page.locator('#hall-counter').textContent(), '01 / 05');
  assert.deepEqual(state.errors, []);
});
