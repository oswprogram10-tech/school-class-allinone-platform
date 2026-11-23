'use strict';
// MKCOVER: the pure parts of the auto poster (ratio, title layout) and the color contract.
// The drawing itself needs a canvas; it is checked in the browser, not here.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const site = path.join(__dirname, '..', 'cloud', 'site');
const poster = require(path.join(site, 'marketplace-poster.js'));
const { ratio, heightFor, layoutTitle, sourceLabel, metaLine, unitWidth } = poster;

const row = (type, title = '짧은 제목', extra = {}) => ({ type, title, ...extra });
const widthOf = text => Array.from(text).reduce((sum, ch) => sum + unitWidth(ch), 0);

test('ratio: each kind has its own poster ratio (width:height)', () => {
  assert.deepEqual(ratio(row('problem')), { w: 3, h: 4 });
  assert.deepEqual(ratio(row('game')), { w: 4, h: 5 });
  assert.deepEqual(ratio(row('class_material')), { w: 2, h: 3 });
  assert.deepEqual(ratio(row('game_content')), { w: 1, h: 1 });
  assert.deepEqual(ratio(row('unknown-kind')), { w: 3, h: 4 }, 'an unknown kind falls back to the problem ratio');
  assert.deepEqual(ratio(null), { w: 3, h: 4 });
});

test('ratio: a title over 18 characters goes one step taller inside the same kind', () => {
  const eighteen = '가'.repeat(18), nineteen = '가'.repeat(19);
  for (const type of ['problem', 'game', 'class_material', 'game_content']) {
    assert.deepEqual(ratio(row(type, eighteen)), ratio(row(type)), type + ' at exactly 18 keeps its ratio');
  }
  assert.deepEqual(ratio(row('problem', nineteen)), { w: 2, h: 3 });
  assert.deepEqual(ratio(row('game', nineteen)), { w: 3, h: 4 });
  assert.deepEqual(ratio(row('class_material', nineteen)), { w: 2, h: 3 }, '2:3 stays 2:3');
  assert.deepEqual(ratio(row('game_content', nineteen)), { w: 4, h: 5 });
  // Characters are counted by code point, so an emoji is one character.
  assert.deepEqual(ratio(row('problem', '😀'.repeat(18))), { w: 3, h: 4 });
  assert.deepEqual(ratio(row('problem', '😀'.repeat(19))), { w: 2, h: 3 });
});

test('ratio: a cover wins over the kind ratio, including for long titles', () => {
  assert.deepEqual(ratio(row('game', '가'.repeat(30), { cover: { w: 600, h: 800, v: 'a' } })), { w: 600, h: 800 });
  assert.deepEqual(ratio(row('problem', '제목', { cover: { w: 960, h: 720, v: 'a' } })), { w: 960, h: 720 });
  assert.deepEqual(ratio(row('problem', '제목', { cover: null })), { w: 3, h: 4 });
  assert.deepEqual(ratio(row('problem', '제목', { cover: { w: 0, h: 0 } })), { w: 3, h: 4 }, 'a broken cover is ignored');
  assert.equal(heightFor(row('problem', '제목', { cover: { w: 600, h: 800, v: 'a' } }), 96), 128);
  assert.equal(heightFor(row('game_content'), 96), 96);
});

test('layoutTitle: short titles stay on one line, spaces are tidied', () => {
  assert.deepEqual(layoutTitle('곱셈 놀이', 10, 3), ['곱셈 놀이']);
  assert.deepEqual(layoutTitle('  곱셈   놀이  ', 10, 3), ['곱셈 놀이']);
  assert.deepEqual(layoutTitle('', 10, 3), ['(제목 없음)']);
  assert.deepEqual(layoutTitle(null, 10, 3), ['(제목 없음)']);
});

test('layoutTitle: breaks at a space when it can, inside a word when it must', () => {
  assert.deepEqual(layoutTitle('물의 순환 과정 관찰하기', 8, 4), ['물의 순환 과정', '관찰하기']);
  assert.deepEqual(layoutTitle('가나다라마바사아자차카타', 5, 4), ['가나다라마', '바사아자차', '카타']);
  const lines = layoutTitle('the quick brown fox jumps over the lazy dog', 8, 8);
  assert.ok(lines.length >= 3);
  for (const line of lines) assert.ok(widthOf(line) <= 8 + 1e-9, line + ' fits the line');
  assert.equal(lines.join(' '), 'the quick brown fox jumps over the lazy dog', 'nothing is lost or split inside a short word');
});

test('layoutTitle: too long a title ends with an ellipsis on the last allowed line', () => {
  const lines = layoutTitle('가나다라마바사아자차카타파하거너더러머버서어저처커터퍼허', 5, 3);
  assert.equal(lines.length, 3);
  assert.ok(lines[2].endsWith('…'));
  assert.ok(widthOf(lines[2]) <= 5, 'the ellipsis fits inside the line');
  assert.deepEqual(layoutTitle('가나다라마바사아자차', 5, 2), ['가나다라마', '바사아자차'], 'exactly full: no ellipsis');
  assert.deepEqual(layoutTitle('가나다라마바사아자차   ', 5, 2), ['가나다라마', '바사아자차'], 'trailing spaces are not leftover text');
  assert.ok(layoutTitle('가나다라마바사아자차카', 5, 2)[1].endsWith('…'));
  assert.deepEqual(layoutTitle('가나다라마바사', 5, 1), ['가나다라…']);
});

test('layoutTitle: bad numbers never throw and characters outside the BMP stay whole', () => {
  assert.equal(layoutTitle('가나다', 0, 0).length, 1);
  assert.equal(layoutTitle('가나다', NaN, NaN).length, 1);
  const lines = layoutTitle('😀😀😀😀😀😀', 3, 3);
  assert.deepEqual(lines, ['😀😀😀', '😀😀😀']);
  for (const line of lines) assert.ok(!/[\ud800-\udbff](?![\udc00-\udfff])/.test(line), 'no split surrogate pair');
});

test('source and meta lines: owner names never appear', () => {
  assert.equal(sourceLabel(row('game', 't', { runtime: 'builtin' })), '생각쑥쑥 기본 제공');
  assert.equal(sourceLabel(row('game', 't', { source_type: 'builtin' })), '생각쑥쑥 기본 제공');
  assert.equal(sourceLabel(row('problem')), '선생님 공유');
  assert.equal(sourceLabel(row('problem', 't', { source_label: '생각쑥쑥 기본 제공' })), '생각쑥쑥 기본 제공');
  assert.equal(metaLine(row('problem', 't', { subject: '과학', grade_band: '5학년' })), '과학 · 5학년');
  assert.equal(metaLine(row('problem', 't', { subject: '과학' })), '과학');
  assert.equal(metaLine(row('game')), '게임');
  assert.equal(metaLine(row('problem', 't', { author_name: '홍길동', owner_id: 'x' })), '문항');
});

test('colors: four kind colors and two paper colors per theme; no other hex is added', () => {
  const css = fs.readFileSync(path.join(site, 'marketplace.css'), 'utf8');
  const light = /:root\s*\{([^}]*)\}/.exec(css)[1];
  const dark = /:root\[data-theme="dark"\]\s*\{([^}]*)\}/.exec(css)[1];
  const names = ['--mk-kind-problem', '--mk-kind-game', '--mk-kind-material', '--mk-kind-content', '--mk-paper', '--mk-paper-grain'];
  for (const block of [light, dark]) {
    for (const name of names) assert.match(block, new RegExp(name + '\\s*:\\s*#[0-9a-fA-F]{6}\\s*;'));
    assert.equal((block.match(/#[0-9a-fA-F]{3,8}/g) || []).length, names.length, 'exactly six colors per theme');
  }
  // The new scripts and the new stylesheet invent no colors of their own.
  for (const file of ['marketplace-poster.js', 'marketplace-cover.js', 'marketplace-cover.css']) {
    const text = fs.readFileSync(path.join(site, file), 'utf8');
    assert.doesNotMatch(text, /#[0-9a-fA-F]{3,8}\b/, file + ' has no hex color');
    assert.doesNotMatch(text, /\brgba?\(|\bhsla?\(/, file + ' has no rgb/hsl color');
  }
  const source = fs.readFileSync(path.join(site, 'marketplace-poster.js'), 'utf8');
  for (const name of names) assert.ok(source.includes(name), name + ' is read by the poster');
});

test('GMHALL corridor variant: the three game kinds, their labels, and no color of its own', () => {
  assert.deepEqual(Object.keys(poster.HALL_LABEL), ['together', 'browser', 'content']);
  assert.equal(poster.HALL_LABEL.together, '함께 하는 게임');
  assert.equal(poster.hallKindOf({ hall_kind: 'content' }), 'content');
  assert.equal(poster.hallKindOf({ hall_kind: 'nope' }), 'browser', 'an unknown kind falls back to the browser game');
  assert.equal(poster.hallKindOf(null), 'browser');
  const source = fs.readFileSync(path.join(site, 'marketplace-poster.js'), 'utf8');
  assert.match(source, /opts\.theme === 'corridor'/, 'the corridor theme is a branch at the start of draw');
  for (const name of ['--hall-kind-together', '--hall-kind-browser', '--hall-kind-content', '--hall-black']) assert.ok(source.includes(name), name + ' is read from the stylesheet');
  // The other variants keep their way: ratio and marketplace kinds are untouched by the new variant.
  assert.deepEqual(poster.ratio({ type: 'game', title: '짧은 제목' }), { w: 4, h: 5 });
  assert.equal(poster.KIND_LABEL.game, '게임');
});

test('the public home styles are untouched by this card', () => {
  const home = fs.readFileSync(path.join(site, 'public-home.css'), 'utf8');
  assert.doesNotMatch(home, /--mk-/);
});
