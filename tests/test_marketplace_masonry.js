'use strict';
// MKMAIN: the pure parts of the marketplace masonry (column count and the shortest-column assignment),
// and the DOM side with a fake container and fake cards (no browser needed).
const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');

const masonry = require(path.join(__dirname, '..', 'cloud', 'site', 'marketplace-masonry.js'));
const { columnsFor, assign, place, reset, columnOf } = masonry;

test('columnsFor: phone 2, tablet 3, desktop 4, with the edges 700/701 and 1023/1024', () => {
  assert.equal(columnsFor(390), 2);
  assert.equal(columnsFor(700), 2);
  assert.equal(columnsFor(701), 3);
  assert.equal(columnsFor(768), 3);
  assert.equal(columnsFor(1023), 3);
  assert.equal(columnsFor(1024), 4);
  assert.equal(columnsFor(1280), 4);
  assert.equal(columnsFor(0), 2, 'no width yet falls back to the phone layout');
  assert.equal(columnsFor(NaN), 2);
});

test('assign: each card goes into the shortest column, the left one on a tie, in the given order', () => {
  // extra 0 so the heights are just the ratios
  const a = assign([1, 1, 1, 1, 1], 4, null, 0);
  assert.deepEqual(a.columns, [0, 1, 2, 3, 0]);
  assert.deepEqual(a.heights, [2, 1, 1, 1]);
  // a tall first card sends the next ones to the other columns until they catch up
  const b = assign([2, 1, 1, 1, 1], 2, null, 0);
  assert.deepEqual(b.columns, [0, 1, 1, 0, 1]);
  assert.deepEqual(b.heights, [3, 3]);
  // the card order is the sort order: the result lists one column per card, in the same order
  assert.equal(assign([1.33, 1.5, 1, 1.25, 1.33, 1.5, 1], 3, null, 0).columns.length, 7);
  // one column, no cards, a bad count
  assert.deepEqual(assign([1, 2, 3], 1, null, 0).columns, [0, 0, 0]);
  assert.deepEqual(assign([], 3, null, 0), { columns: [], heights: [0, 0, 0] });
  assert.deepEqual(assign([1], 0, null, 0).columns, [0]);
  // a missing or bad ratio counts as 4:3 tall
  assert.deepEqual(assign([0, NaN], 2, null, 0).columns, [0, 1]);
});

test('assign: the fixed text block of a card (extra) changes which column is the shortest', () => {
  // every card also carries its text block, so many short cards add up faster than their posters alone
  const plain = assign([1, 0.5, 0.45, 0.2], 2, null, 0);
  assert.deepEqual(plain.columns, [0, 1, 1, 1]);
  const withText = assign([1, 0.5, 0.45, 0.2], 2, null, 0.4);
  assert.deepEqual(withText.columns, [0, 1, 1, 0]);
});

test('assign: later cards continue from the heights already filled and the earlier ones stay where they are', () => {
  const ratios = [1.33, 1.5, 1, 1.25, 1.33, 1.5, 1, 1.33, 1.25];
  const whole = assign(ratios, 4, null, 0.3);
  const head = assign(ratios.slice(0, 5), 4, null, 0.3);
  const tail = assign(ratios.slice(5), 4, head.heights, 0.3);
  assert.deepEqual(head.columns.concat(tail.columns), whole.columns, 'appending gives the same places as placing all at once');
  assert.deepEqual(tail.heights, whole.heights);
  // the earlier cards' columns are not part of the later result at all
  assert.equal(tail.columns.length, 4);
});

function fakeCard(ratio) { return { dataset: { mkRatio: String(ratio) }, style: {} }; }
function fakeContainer(width) { return { clientWidth: width, style: {}, dataset: {} }; }
const options = { width: 1000, textPx: 100, gap: 20 };

test('place: positions in pixels, DOM order untouched, and "more" only adds the new cards', () => {
  const box = fakeContainer(1000);
  const cards = [1.33, 1.5, 1, 1.25, 1.33, 1.5].map(fakeCard);
  place(box, cards.slice(0, 4), 4, options);
  const colWidth = (1000 - 20 * 3) / 4;
  assert.equal(box.dataset.mkCols, '4');
  assert.equal(cards[0].style.left, '0px');
  assert.equal(cards[1].style.left, colWidth + 20 + 'px');
  assert.equal(cards[3].style.left, 3 * (colWidth + 20) + 'px');
  assert.equal(cards[0].style.width, colWidth + 'px');
  assert.equal(cards[0].style.top, '0px');
  const placed = cards.slice(0, 4).map(card => ({ ...card.style }));
  // 'more': four columns, two new cards
  place(box, cards, 4, options);
  assert.deepEqual(cards.slice(0, 4).map(card => ({ ...card.style })), placed, 'cards already placed did not move');
  // the two new cards went under the shortest columns: card 2 (ratio 1) is the shortest column, then card 3
  assert.equal(columnOf(box, cards[4]), 2);
  assert.equal(columnOf(box, cards[5]), 3);
  assert.equal(cards[4].style.top, 1 * colWidth + 1 * (100 + 20) + 'px');
  // the container is as tall as its tallest column
  assert.equal(box.style.height, Math.ceil(Math.max(...cards.map(card => parseFloat(card.style.top) + Number(card.dataset.mkRatio) * colWidth + 100))) + 'px');
});

test('place: a new column count places every card again; a new width only recalculates the pixels', () => {
  const box = fakeContainer(1000);
  const cards = [1.33, 1.5, 1, 1.25, 1.33, 1.5, 1.25, 1].map(fakeCard);
  place(box, cards, 4, options);
  const four = cards.map((card, i) => columnOf(box, card));
  place(box, cards, 3, { ...options, width: 800 });
  assert.equal(box.dataset.mkCols, '3');
  const three = cards.map(card => columnOf(box, card));
  assert.ok(three.every(col => col >= 0 && col < 3));
  assert.notDeepEqual(three, four);
  place(box, cards, 3, { ...options, width: 760 });
  assert.deepEqual(cards.map(card => columnOf(box, card)), three, 'same column count keeps the columns');
  assert.equal(cards[0].style.width, (760 - 40) / 3 + 'px');
  reset(box);
  assert.equal(columnOf(box, cards[0]), -1);
});

test('place: a new list (a new first card) starts over', () => {
  const box = fakeContainer(1000);
  const one = [1.33, 1.5].map(fakeCard);
  place(box, one, 2, options);
  const two = [1, 1, 1].map(fakeCard);
  place(box, two, 2, options);
  assert.deepEqual(two.map(card => columnOf(box, card)), [0, 1, 0]);
  assert.equal(two[0].style.top, '0px');
});
