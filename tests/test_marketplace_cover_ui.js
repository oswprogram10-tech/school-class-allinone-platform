'use strict';
// MKCOVER: the pure parts of the cover picker and the page wiring (which page loads which script).
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.join(__dirname, '..');
const site = path.join(root, 'cloud', 'site');
const read = (...parts) => fs.readFileSync(path.join(...parts), 'utf8');
const cover = require(path.join(site, 'marketplace-cover.js'));
const { originalAspect, cropRect, outputSize, moveByKey, extractTokens, MAX_BYTES, LONG_SIDE, QUALITIES } = cover;

// The server accepts a height over width between 0.75 and 1.5, long side at most 960.
const serverAccepts = ({ w, h }) => w >= 1 && h >= 1 && Math.max(w, h) <= 960 && 4 * h >= 3 * w && 2 * h <= 3 * w;

test('limits match the server: 300KB, long side 960, quality steps 0.85 -> 0.7 -> 0.55', () => {
  assert.equal(MAX_BYTES, 300 * 1024);
  assert.equal(LONG_SIDE, 960);
  assert.deepEqual(QUALITIES, [0.85, 0.7, 0.55]);
});

test('originalAspect: keeps the picture ratio inside 2:3 .. 4:3 and clamps the rest', () => {
  assert.deepEqual(originalAspect(600, 800), { w: 600, h: 800 });
  assert.deepEqual(originalAspect(400, 300), { w: 400, h: 300 });
  assert.deepEqual(originalAspect(400, 600), { w: 400, h: 600 });
  assert.deepEqual(originalAspect(100, 1000), { w: 2, h: 3 }, 'a very tall picture becomes 2:3');
  assert.deepEqual(originalAspect(1000, 100), { w: 4, h: 3 }, 'a very wide picture becomes 4:3');
  assert.deepEqual(originalAspect(400, 601), { w: 2, h: 3 });
  assert.deepEqual(originalAspect(400, 299), { w: 4, h: 3 });
  assert.deepEqual(originalAspect(0, 0), { w: 3, h: 4 });
});

test('cropRect: the largest frame of the aspect, placed along the free axis', () => {
  // A wide picture cut to 3:4: full height, narrower width, free to move left and right.
  const a = cropRect(1600, 800, { w: 3, h: 4 }, 0, 0.5);
  assert.deepEqual(a, { x: 0, y: 0, w: 600, h: 800 });
  assert.equal(cropRect(1600, 800, { w: 3, h: 4 }, 1, 0.5).x, 1000);
  assert.equal(cropRect(1600, 800, { w: 3, h: 4 }, 0.5, 0.5).x, 500);
  // A tall picture cut to 3:4: full width, free to move up and down.
  const b = cropRect(600, 1600, { w: 3, h: 4 }, 0.5, 1);
  assert.deepEqual(b, { x: 0, y: 800, w: 600, h: 800 });
  // The same aspect as the picture leaves no room: the position does not matter.
  assert.deepEqual(cropRect(600, 800, { w: 600, h: 800 }, 0.9, 0.1), { x: 0, y: 0, w: 600, h: 800 });
  // Positions outside 0..1 are held inside the picture.
  const c = cropRect(1600, 800, { w: 3, h: 4 }, 5, -3);
  assert.deepEqual([c.x, c.y], [1000, 0]);
  for (const [iw, ih] of [[1, 1], [3, 1000], [1000, 3], [4000, 3000]]) {
    for (const aspect of [{ w: 3, h: 4 }, { w: 4, h: 3 }, { w: 2, h: 3 }]) {
      const r = cropRect(iw, ih, aspect, 0.3, 0.7);
      assert.ok(r.w >= 1 && r.h >= 1 && r.x >= 0 && r.y >= 0 && r.x + r.w <= iw && r.y + r.h <= ih, JSON.stringify([iw, ih, aspect, r]));
    }
  }
});

test('outputSize: long side at most 960 and always a ratio the server accepts', () => {
  assert.deepEqual(outputSize(600, 800), { w: 600, h: 800 }, 'a small crop is not enlarged');
  assert.deepEqual(outputSize(3000, 4000), { w: 720, h: 960 });
  assert.deepEqual(outputSize(4000, 3000), { w: 960, h: 720 });
  assert.deepEqual(outputSize(2000, 3000), { w: 640, h: 960 });
  assert.deepEqual(outputSize(960, 960), { w: 960, h: 960 });
  for (const [w, h] of [[1, 1], [1, 2], [2, 1], [333, 444], [4001, 3001], [2001, 3001], [2999, 2000], [100, 150], [100, 75]]) {
    const out = outputSize(w, h);
    assert.ok(serverAccepts(out), JSON.stringify([w, h, out]));
  }
  // Every crop the picker can make passes the server check, whatever the picture is.
  for (const [iw, ih] of [[4032, 3024], [3024, 4032], [1920, 1080], [1080, 1920], [500, 5000], [5000, 500], [7, 9]]) {
    for (const aspect of [originalAspect(iw, ih), { w: 3, h: 4 }]) {
      const r = cropRect(iw, ih, aspect, 0.5, 0.5);
      assert.ok(serverAccepts(outputSize(r.w, r.h)), JSON.stringify([iw, ih, aspect, r]));
    }
  }
});

test('moveByKey: arrows move 2% (10% with Shift), other keys do nothing, edges hold', () => {
  const start = { x: 0.5, y: 0.5 };
  assert.deepEqual(moveByKey(start, 'ArrowLeft', false), { x: 0.48, y: 0.5 });
  assert.deepEqual(moveByKey(start, 'ArrowRight', true), { x: 0.6, y: 0.5 });
  assert.deepEqual(moveByKey(start, 'ArrowUp', false), { x: 0.5, y: 0.48 });
  assert.deepEqual(moveByKey(start, 'ArrowDown', true), { x: 0.5, y: 0.6 });
  assert.equal(moveByKey(start, 'Enter', false), null);
  assert.deepEqual(moveByKey({ x: 0, y: 1 }, 'ArrowLeft', true), { x: 0, y: 1 });
  assert.deepEqual(moveByKey({ x: 0.97, y: 0.03 }, 'ArrowRight', false).x, 0.99);
  assert.equal(moveByKey({ x: 0.97, y: 0.5 }, 'ArrowRight', true).x, 1);
});

test('extractTokens: takes only the --mk-* values of marketplace.css, for pages that do not load it', () => {
  const css = read(site, 'marketplace.css');
  const tokens = extractTokens(css);
  for (const part of [tokens.light, tokens.dark]) {
    for (const name of ['--mk-kind-problem', '--mk-kind-game', '--mk-kind-material', '--mk-kind-content', '--mk-paper', '--mk-paper-grain']) {
      assert.match(part, new RegExp(name + '\\s*:\\s*#[0-9a-fA-F]{6}'));
    }
    assert.doesNotMatch(part, /--tg-/);
  }
  assert.notEqual(tokens.light, tokens.dark);
  assert.deepEqual(extractTokens(''), { light: '', dark: '' });
  assert.deepEqual(extractTokens('body { color: red }'), { light: '', dark: '' });
});

test('page wiring: the cover scripts load on the share screens only, never on student pages', () => {
  const market = read(site, 'marketplace.html');
  const games = read(site, 'cloud-games.html');
  for (const html of [market, games]) {
    assert.match(html, /marketplace-poster\.js/);
    assert.match(html, /marketplace-cover\.js/);
    assert.ok(html.indexOf('marketplace-poster.js') < html.indexOf('marketplace-cover.js'), 'the poster loads first');
  }
  assert.ok(market.indexOf('marketplace-cover.js') < market.indexOf('/marketplace.js'));
  assert.ok(games.indexOf('marketplace-cover.js') < games.indexOf('cloud-games-ui.js'));
  assert.match(market, /marketplace-cover\.css/);
  const studentDir = path.join(root, '학생용_프로그램');
  for (const name of fs.readdirSync(studentDir)) {
    if (!/\.(html|js)$/.test(name)) continue;
    assert.doesNotMatch(read(studentDir, name), /marketplace-cover|marketplace-poster|MarketCover|MarketPoster/, name);
  }
  for (const name of ['student-entry.html', 'student-entry.js', 'index.html']) {
    if (fs.existsSync(path.join(site, name))) assert.doesNotMatch(read(site, name), /marketplace-cover|marketplace-poster/, name);
  }
  // The teacher essay bundle gets the scripts through the Hosting build, for the teacher bundle only.
  const prepare = read(root, 'scripts', 'firebase_prepare.py');
  const teacherBlock = /if teacher:\r?\n((?:        .*\r?\n|\r?\n)+)/g;
  let found = false;
  for (const match of prepare.matchAll(teacherBlock)) {
    if (match[1].includes('marketplace-cover.js') && match[1].includes('marketplace-poster.js')) found = true;
  }
  assert.ok(found, 'both scripts are added inside an "if teacher:" block of essay_bundle');
  assert.equal((prepare.match(/"path": "\/marketplace-cover\.js"/g) || []).length, 1);
});

test('share screens: the cover cell is sent after the share exists and never fails the share', () => {
  const learning = read(site, 'cloud-learning-ui.js');
  const gamesJs = read(site, 'cloud-games.js');
  const market = read(site, 'marketplace.js');
  const publishAt = learning.indexOf("api('problem-share-publish'");
  assert.ok(publishAt > 0);
  assert.ok(learning.indexOf("problemCover.upload('problem'") > publishAt, 'problem cover goes after publish');
  assert.ok(gamesJs.indexOf("gameCover.upload('game'") > gamesJs.indexOf("'/api/games/shares/publish'"), 'game cover goes after publish');
  assert.ok(market.indexOf("materialCover.upload('class_material'") > market.indexOf('/api/class-materials/upload/complete'), 'material cover goes after upload');
  // The upload helper swallows failures into a status and the message names the later path.
  assert.match(read(site, 'marketplace-cover.js'), /status: 'failed'/);
  assert.match(read(site, 'marketplace-cover.js'), /표지는 나중에 내 자료에서 넣을 수 있습니다/);
  for (const text of [learning, gamesJs, market]) assert.doesNotMatch(text.slice(text.indexOf('MKCOVER')), /innerHTML/);
});

test('my materials and reviewer: the buttons exist with their texts', () => {
  const market = read(site, 'marketplace.js');
  for (const text of ['표지 넣기·바꾸기', '표지 지우기', '표지만 내리기']) assert.ok(market.includes(text), text);
  assert.match(market, /covers\.has\(key\)/, 'the clear button shows only when a cover exists');
  assert.match(market, /isReviewer && detail\.cover/, 'the reviewer button shows only for reviewers and a cover');
  const dialog = read(site, 'marketplace-cover.js');
  for (const text of ['표지 그림도 내가 쓸 권리가 있습니다', '학생 얼굴·이름처럼 개인정보가 보이는 그림은 쓰지 마세요.',
    '원래 비율', '세로 포스터(3:4)', '이 표지 쓰기', '자동 포스터 쓰기(표지 없음)']) assert.ok(dialog.includes(text), text);
  assert.match(dialog, /accept = 'image\/\*'/);
  assert.match(dialog, /rightsInput\.checked/);
});
