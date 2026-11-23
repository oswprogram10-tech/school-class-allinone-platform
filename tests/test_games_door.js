'use strict';
// GMDOOR: the pure calculation of the corridor <-> collage transition ("through the door into the light").
// Every stage is a function of one progress value t, so the same t gives the same picture forwards and backwards. Needs no browser.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const site = path.resolve(__dirname, '..', 'cloud', 'site');
const door = require(path.join(site, 'games-door.js'));
const { doorState, flightRect, scrollT, releaseTarget, DOOR_S } = door;
const near = (a, b, eps = 1e-9) => assert.ok(Math.abs(a - b) <= eps, a + ' vs ' + b);
const at = seconds => seconds / DOOR_S;

test('the timetable is 1.3 seconds', () => {
  assert.equal(DOOR_S, 1.3);
  assert.equal(door.DOOR_MS, 1300);
});

test('t=0 is the corridor as it was; t=1 is the whole collage with the grid gone', () => {
  const a = doorState(0, 5, 40);
  assert.equal(a.cameraIn, 0);
  assert.equal(a.tint, 0);
  assert.equal(a.glow, 0);
  assert.equal(a.cover, 0);
  assert.equal(a.gridAlpha, 1);
  assert.equal(a.gridWidth, 1);
  assert.equal(a.lineMix, 0);
  assert.equal(a.canvasOpacity, 1);
  assert.equal(a.canvasOff, false);
  assert.equal(a.sceneOff, false);
  assert.equal(a.sceneUi, 1);
  assert.ok(a.fly.every(v => v === 0));
  assert.ok(a.handoff.every(v => v === false));
  assert.ok(a.landed.every(v => v === false));
  assert.equal(a.rest, 0);
  assert.equal(a.draw, 0);
  assert.equal(a.bars, 0);
  const z = doorState(1, 5, 40);
  assert.equal(z.cameraIn, 1);
  assert.equal(z.tint, 1);
  assert.equal(z.cover, 1);
  assert.equal(z.gridAlpha, 0, 'no grid at the end');
  assert.ok(z.gridWidth < 1);
  assert.equal(z.lineMix, 1);
  assert.equal(z.canvasOpacity, 0);
  assert.equal(z.canvasOff, true);
  assert.equal(z.sceneUi, 0);
  assert.ok(z.fly.every(v => v === 1), 'every picture has landed');
  assert.ok(z.landed.every(v => v === true));
  assert.equal(z.rest, 1, 'the other games are all shown');
  assert.equal(z.draw, 1, 'the lines are all drawn');
  assert.equal(z.bars, 1);
  assert.equal(z.restCount, 35);
});

test('the same t gives the same values every time (forwards and rewinding), with no clock or random state', () => {
  const ts = [0, 0.13, 0.31, 0.5, 0.64, 0.8, 0.93, 1];
  const forward = ts.map(t => doorState(t, 15, 48));
  const back = ts.slice().reverse().map(t => doorState(t, 15, 48)).reverse();
  assert.deepEqual(forward, back);
  assert.deepEqual(doorState(0.37, 3, 9), doorState(0.37, 3, 9));
  assert.deepEqual(doorState(-3, 4, 8), doorState(0, 4, 8));
  assert.deepEqual(doorState(9, 4, 8), doorState(1, 4, 8));
  assert.deepEqual(doorState(NaN, 4, 8), doorState(0, 4, 8));
  assert.deepEqual(doorState(0.5), doorState(0.5, 0, 0), 'no games: nothing to fly, still a valid state');
  assert.deepEqual(flightRect(0.4, { x: 1, y: 2, w: 30, h: 20 }, { x: 300, y: 200, w: 120, h: 90 }, 1), flightRect(0.4, { x: 1, y: 2, w: 30, h: 20 }, { x: 300, y: 200, w: 120, h: 90 }, 1));
});

test('the camera goes through the door in the first 0.4 seconds and the cream veil fills the screen from 0.3 to 0.7', () => {
  near(doorState(at(0.4), 3, 9).cameraIn, 1);
  assert.ok(doorState(at(0.2), 3, 9).cameraIn > 0 && doorState(at(0.2), 3, 9).cameraIn < 1);
  assert.equal(doorState(at(0.3), 3, 9).cover, 0);
  assert.equal(doorState(at(0.7), 3, 9).cover, 1);
  assert.ok(doorState(at(0.5), 3, 9).cover > 0.4 && doorState(at(0.5), 3, 9).cover < 0.6);
  assert.equal(doorState(at(0.7), 3, 9).glow, 1);
  assert.ok(doorState(at(0.4), 3, 9).tint === 1, 'the frame around the door has turned cream');
});

test('the white grid gets thinner and fainter from 0.3 to 1.1 and the canvas is taken away at 1.1 seconds', () => {
  assert.equal(doorState(at(0.3), 3, 9).gridAlpha, 1);
  assert.equal(doorState(at(1.1), 3, 9).gridAlpha, 0);
  assert.ok(doorState(at(0.7), 3, 9).gridAlpha < 1 && doorState(at(0.7), 3, 9).gridAlpha > 0);
  assert.ok(doorState(at(0.7), 3, 9).gridWidth < 1);
  assert.equal(doorState(at(1.09), 3, 9).canvasOff, false);
  assert.equal(doorState(at(1.1), 3, 9).canvasOff, true);
  assert.equal(doorState(at(0.9), 3, 9).canvasOpacity, 1);
  assert.equal(doorState(at(1.1), 3, 9).canvasOpacity, 0);
  assert.equal(doorState(at(0.74), 3, 9).sceneOff, false);
  assert.equal(doorState(at(0.76), 3, 9).sceneOff, true, 'once the veil covers everything the 3D is not drawn any more');
  assert.equal(doorState(at(0.25), 3, 9).sceneUi, 0);
});

test('pictures fly nearest first, 0.04 seconds apart, starting at 0.5 seconds and all landed by 1.3 (n = 3 and 15)', () => {
  for (const n of [3, 15]) {
    const s = doorState(1, n, 48);
    near(s.start[0], 0.5);
    for (let r = 1; r < n; r += 1) near(s.start[r] - s.start[r - 1], 0.04, 1e-9);
    // before its start a picture has not moved; at the start it is handed over to the HTML copy
    assert.equal(doorState(at(0.49), n, 48).handoff[0], false);
    assert.equal(doorState(at(0.5), n, 48).handoff[0], true);
    assert.equal(doorState(at(0.5), n, 48).fly[0], 0);
    // the nearest picture flies first
    const mid = doorState(at(0.6), n, 48);
    assert.ok(mid.fly[0] > mid.fly[1] && mid.fly[1] >= mid.fly[2]);
    assert.ok(doorState(at(1.3), n, 48).landed.every(Boolean));
  }
  assert.equal(doorState(1, 3, 9).start.length, 3);
  // n=3: all landed by about 1.1
  assert.ok(doorState(at(1.1), 3, 9).landed.every(Boolean));
  // a long corridor squeezes the gap so every picture still lands by 1.3
  const long = doorState(1, 40, 80);
  near(long.start.at(-1) - long.start[0], 0.6, 1e-9);
  assert.ok(long.landed.every(Boolean));
});

test('the rest of the games appear, the lines are drawn and the bars come in from 0.9 seconds', () => {
  assert.equal(doorState(at(0.9), 3, 9).draw, 0, 'the lines start being drawn at 0.9, not before');
  assert.ok(doorState(at(0.95), 3, 9).draw > 0);
  assert.equal(doorState(at(0.89), 3, 9).rest, 0);
  assert.equal(doorState(at(1.3), 3, 9).draw, 1);
  assert.ok(doorState(at(1.1), 3, 9).bars > 0 && doorState(at(1.1), 3, 9).bars < 1);
});

test('a flying picture ends exactly on the collage place (pixel for pixel) and starts exactly where it began', () => {
  const from = { x: 600.5, y: 300.25, w: 40, h: 30 }, to = { x: 133.75, y: 410.5, w: 176, h: 132 };
  for (const side of [1, -1]) {
    const a = flightRect(0, from, to, side), b = flightRect(1, from, to, side);
    near(a.x, from.x); near(a.y, from.y); near(a.w, from.w); near(a.h, from.h); near(a.rot, 0);
    near(b.x, to.x); near(b.y, to.y); near(b.w, to.w); near(b.h, to.h); near(b.rot, 0);
    const mid = flightRect(0.5, from, to, side);
    assert.ok(Math.abs(mid.rot) > 1, 'a slight turn on the way');
  }
  const l = flightRect(0.5, from, to, 1), r = flightRect(0.5, from, to, -1);
  assert.ok(l.y !== r.y || l.x !== r.x, 'the two sides curve the other way');
});

test('scroll: the length past the door is t, and letting go at 0.5 or more goes on, below goes back', () => {
  assert.equal(door.TAIL_VH, 0.6);
  assert.equal(scrollT(-5, 480), 0);
  assert.equal(scrollT(0, 480), 0);
  near(scrollT(240, 480), 0.5);
  assert.equal(scrollT(999, 480), 1);
  assert.equal(scrollT(10, 0), 0);
  assert.equal(scrollT(NaN, 480), 0);
  assert.equal(releaseTarget(0.4), 0);
  assert.equal(releaseTarget(0.5), 1);
  assert.equal(releaseTarget(0.6), 1);
  assert.equal(door.RELEASE_MS, 150);
  assert.equal(door.SNAP_MS, 300);
});

test('no new hex color, no new wording: the files only use the existing look and the reading sentences', () => {
  const source = fs.readFileSync(path.join(site, 'games-door.js'), 'utf8');
  const css = fs.readFileSync(path.join(site, 'cloud-games.css'), 'utf8');
  assert.doesNotMatch(source, /#[0-9a-fA-F]{3,8}\b/, 'games-door.js invents no color');
  const block = css.slice(css.indexOf('/* GMDOOR'));
  assert.ok(block.length > 100, 'the GMDOOR style block exists');
  assert.doesNotMatch(block, /#[0-9a-fA-F]{3,8}\b/, 'the GMDOOR style block invents no color');
  // the only Korean sentences that reach the screen are the two reading lines (a count and the place)
  const spoken = [...source.matchAll(/say\(('[^)]*)\)/g)].map(m => m[1]);
  assert.equal(spoken.length, 1, 'one reading line here (the other is in the corridor file)');
  assert.match(spoken[0], /전체 게임/);
});
