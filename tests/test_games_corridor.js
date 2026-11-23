'use strict';
// GMHALL: the pure calculations of the corridor scene (games-corridor.js): the path, the camera, where the pictures hang, the order they are put in,
// the breathing of an open room, the 0.6 second entrance and the rules for turning the scene off. No WebGL, no browser. The scene itself is
// checked in the browser (tests/test_games_hall_ui.js with a fake scene, and by eye).
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');

const site = path.join(__dirname, '..', 'cloud', 'site');
let c;
test.before(async () => { c = await import(pathToFileURL(path.join(site, 'games-corridor.js')).href); });
const near = (a, b, eps = 1e-9) => assert.ok(Math.abs(a - b) <= eps, a + ' ~ ' + b);
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];

test('pathAt: a gentle second-order curve; the same p is always the same place', () => {
  const o = c.pathAt(0);
  assert.deepEqual([o.x, o.z, o.yaw], [0, -0, 0]);
  const a = c.pathAt(5), b = c.pathAt(5);
  assert.deepEqual(a, b);
  near(a.z, -5 * c.SPACING);
  near(a.x, 0.5 * c.BEND * (5 * c.SPACING) ** 2);
  // second order: the sideways shift grows with the square of the distance
  near(c.pathAt(10).x / c.pathAt(5).x, 4, 1e-9);
  assert.ok(c.pathAt(10).yaw > c.pathAt(5).yaw && c.pathAt(10).yaw < 0.6, 'the bend is gentle');
  assert.equal(c.pathAt(NaN).s, 0);
  assert.equal(c.pathAt(undefined).x, 0);
});

test('frameAt: forward and right stay perpendicular unit vectors along the whole corridor', () => {
  for (const p of [0, 0.5, 3, 9.7, 20]) {
    const { f, r } = c.frameAt(p);
    near(dot(f, f), 1); near(dot(r, r), 1); near(dot(f, r), 0);
    assert.ok(f[2] < 0, 'forward is -z');
  }
});

test('placeOrder: open rooms first, everything else keeps the list order', () => {
  const games = [{ id: 'a' }, { id: 'b', running: true }, { id: 'c' }, { id: 'd', running: true }, { id: 'e' }];
  assert.deepEqual(c.placeOrder(games), [1, 3, 0, 2, 4]);
  assert.deepEqual(c.placeOrder([]), []);
  assert.deepEqual(c.placeOrder([{ id: 'a' }, { id: 'b' }]), [0, 1], 'no open room: unchanged');
  assert.deepEqual(c.placeOrder([{ running: true }, { running: true }]), [0, 1], 'all open: still list order');
  assert.deepEqual(c.placeOrder(null), []);
  assert.deepEqual(c.placeOrder([null, { running: true }]), [1, 0], 'a hole in the list never throws');
});

test('placeOrder agrees with the HTML layer (games-hall.js orderGames)', () => {
  const hall = require(path.join(site, 'games-hall.js'));
  const games = Array.from({ length: 12 }, (_, i) => ({ id: 'g' + i, running: i % 4 === 1 }));
  const byCorridor = c.placeOrder(games).map(i => games[i].id);
  assert.deepEqual(hall.orderGames(games).map(g => g.id), byCorridor);
});

test('surfaceOf: walls take turns, now and then the ceiling and the floor; the first four are walls', () => {
  assert.deepEqual([0, 1, 2, 3].map(c.surfaceOf), ['left', 'right', 'left', 'right']);
  const surfaces = Array.from({ length: 40 }, (_, k) => c.surfaceOf(k));
  assert.equal(surfaces[4], 'ceiling'); assert.equal(surfaces[9], 'ceiling'); assert.equal(surfaces[6], 'floor'); assert.equal(surfaces[13], 'floor');
  const walls = surfaces.filter(s => s === 'left' || s === 'right').length;
  assert.ok(walls > surfaces.length * 0.6, 'mostly walls');
  assert.ok(surfaces.includes('ceiling') && surfaces.includes('floor'));
  for (const s of surfaces) assert.ok(['left', 'right', 'ceiling', 'floor'].includes(s));
});

test('artPose: pictures hang on the surface they are given, facing the middle of the corridor', () => {
  for (let k = 0; k < 24; k += 1) {
    const pose = c.artPose(k);
    const { x, y, z } = pose.axes;
    near(dot(x, x), 1); near(dot(y, y), 1); near(dot(z, z), 1);
    near(dot(cross(x, y), z), 1, 1e-9);                      // a proper (not mirrored) basis
    const center = c.pathAt(k + c.ART_AHEAD / c.SPACING);
    const toMiddle = [center.x - pose.position[0], 0, center.z - pose.position[2]];
    if (pose.surface === 'left' || pose.surface === 'right') {
      assert.ok(dot(z, toMiddle) > 0, 'faces the middle');
      near(dot(y, [0, 1, 0]), 1);                            // upright
      assert.ok(Math.abs(Math.hypot(...toMiddle) - c.HALF_W) < 0.02, 'on the wall');
      assert.ok(pose.position[1] > 0.5 && pose.position[1] < c.HEIGHT - 0.5);
    } else if (pose.surface === 'ceiling') {
      near(pose.position[1], c.HEIGHT - 0.014); near(z[1], -1);
    } else { near(pose.position[1], 0.014); near(z[1], 1); }
  }
  const phone = c.artPose(0, { phone: true }), desk = c.artPose(0);
  assert.ok(phone.w > desk.w && phone.h > desk.h, 'bigger on a phone');
  near(desk.w / desk.h, 4 / 3);
});

test('cameraAt: walks the path, looks toward the wall that holds the picture, same p same pose', () => {
  const a = c.cameraAt(2, { count: 8 }), b = c.cameraAt(2, { count: 8 });
  assert.deepEqual(a, b);
  assert.equal(c.cameraAt(2, { count: 8 }).fov, 54);
  assert.equal(c.cameraAt(2, { count: 8, phone: true }).fov, 62);
  // picture 2 is on the left wall: the camera steps right and looks to the left of the corridor
  const { r } = c.frameAt(2);
  const side = dot([a.target[0] - a.position[0], 0, a.target[2] - a.position[2]], r);
  assert.ok(side < 0, 'looks left');
  const right = c.cameraAt(3, { count: 8 });
  const rr = c.frameAt(3).r;
  assert.ok(dot([right.target[0] - right.position[0], 0, right.target[2] - right.position[2]], rr) > 0, 'looks right');
  // between two pictures the look glides (smooth), never jumps
  let prev = c.cameraAt(2, { count: 8 }).target;
  for (let p = 2.05; p <= 3; p += 0.05) {
    const t = c.cameraAt(p, { count: 8 }).target;
    assert.ok(Math.hypot(t[0] - prev[0], t[1] - prev[1], t[2] - prev[2]) < 0.45, 'smooth at ' + p.toFixed(2));
    prev = t;
  }
  // moving forward moves the eye forward
  assert.ok(c.cameraAt(4).position[2] < c.cameraAt(3).position[2]);
  // before the start and past the door are clamped by the caller; bad numbers never throw
  assert.doesNotThrow(() => c.cameraAt(NaN)); assert.doesNotThrow(() => c.cameraAt(-3, { count: 2 }));
  // the eye stays inside the corridor
  for (let p = 0; p <= 20; p += 0.25) {
    const cam = c.cameraAt(p, { count: 20 });
    const ctr = c.pathAt(p), rv = c.frameAt(p).r;
    assert.ok(Math.abs(dot([cam.position[0] - ctr.x, 0, cam.position[2] - ctr.z], rv)) < c.HALF_W - 0.5);
    assert.ok(cam.position[1] > 1 && cam.position[1] < 2);
  }
});

test('doorPose: the door waits at the end, farther away in an empty corridor', () => {
  const d = c.doorPose(8), last = c.pathAt(8);
  assert.ok(d.position[2] < last.z, 'past the last game');
  assert.ok(Math.abs(d.position[2] - last.z + c.DOOR_AHEAD) < 0.3);
  const empty = c.doorPose(0);
  assert.ok(Math.abs(empty.position[2]) > c.DOOR_AHEAD, 'an empty corridor puts it farther away so it glows small');
  assert.doesNotThrow(() => c.doorPose(NaN));
  assert.equal(c.doorText(32), '전체 게임 32');
  assert.equal(c.doorText(0), '전체 게임 0');
  assert.equal(c.doorText(undefined), '전체 게임 0');
  assert.equal(c.doorText(-4), '전체 게임 0');
});

test('breathe: 2.4 second period between 0.5 and 1, steady when motion is reduced', () => {
  near(c.breathe(0), 0.5); near(c.breathe(c.BREATH_S / 2), 1); near(c.breathe(c.BREATH_S), 0.5);
  near(c.breathe(0.3), c.breathe(0.3 + c.BREATH_S * 3), 1e-9);
  for (let t = 0; t < 10; t += 0.1) { const v = c.breathe(t); assert.ok(v >= 0.5 - 1e-12 && v <= 1 + 1e-12); }
  assert.equal(c.breathe(1.1, true), 1);
  assert.equal(c.breathe(NaN), 0.5);
  assert.equal(c.BREATH_S, 2.4);
});

test('revealState: the grid lights from the front in 0.6 seconds and the end state is the finished state', () => {
  assert.equal(c.INTRO_MS, 600);
  const s0 = c.revealState(0), s5 = c.revealState(0.5), s1 = c.revealState(1);
  assert.equal(s0.lit, 0); assert.equal(s0.done, false); assert.equal(s0.art, 0); assert.equal(s0.door, 0);
  assert.ok(s5.lit > s0.lit && s5.lit < 1e3 && s5.art > 0 && s5.art < 1);
  assert.equal(s1.done, true); assert.equal(s1.dolly, 0); assert.equal(s1.art, 1); assert.equal(s1.door, 1); assert.ok(s1.lit >= 1000, 'fully lit');
  let prev = -1;
  for (let t = 0; t < 1; t += 0.05) { const lit = c.revealState(t).lit; assert.ok(lit >= prev, 'lit distance only grows'); prev = lit; }
  assert.deepEqual(c.revealState(5), s1);
  assert.deepEqual(c.revealState(-1), s0);
  assert.equal(c.revealState(NaN).done, true, 'an unknown time shows the finished corridor');
});

test('isLowEnd and shouldDegrade: the same rules as the marketplace floor', () => {
  assert.equal(c.isLowEnd({ memory: 2 }), true);
  assert.equal(c.isLowEnd({ memory: 1 }), true);
  assert.equal(c.isLowEnd({ cores: 2 }), true);
  assert.equal(c.isLowEnd({ memory: 4, cores: 4 }), false);
  assert.equal(c.isLowEnd({}), false);
  assert.equal(c.isLowEnd({ memory: 2.5, cores: 3 }), false, 'the boundary: > 2 is fine');
  const frames = ms => Array.from({ length: c.WARMUP_FRAMES + c.MEASURE_FRAMES }, () => ms);
  assert.equal(c.shouldDegrade(frames(24)), false, 'exactly 24 ms is fine');
  assert.equal(c.shouldDegrade(frames(24.5)), true);
  assert.equal(c.shouldDegrade(frames(16)), false);
  assert.equal(c.shouldDegrade(frames(30).slice(0, 100)), false, 'too few frames to judge');
  const warm = frames(10); for (let i = 0; i < c.WARMUP_FRAMES; i += 1) warm[i] = 400;
  assert.equal(c.shouldDegrade(warm), false, 'the first 30 frames are warm-up');
  assert.equal(c.SLOW_FRAME_MS, 24); assert.equal(c.MEASURE_FRAMES, 120);
});

test('artVisible: only pictures near the walker are drawn', () => {
  assert.equal(c.artVisible(3, 3), true);
  assert.equal(c.artVisible(3, 9), true);
  assert.equal(c.artVisible(0, 30), false);
  assert.equal(c.artVisible(10, 5), false);
  assert.equal(c.artVisible(10, 9), true);
});

test('the scene owns no color of its own and never touches the theme store', () => {
  const source = fs.readFileSync(path.join(site, 'games-corridor.js'), 'utf8');
  assert.doesNotMatch(source, /#[0-9a-fA-F]{3,8}\b/, 'no hex color in the scene module');
  assert.doesNotMatch(source, /thinkgrow-theme|localStorage|sessionStorage/);
  const hall = fs.readFileSync(path.join(site, 'games-hall.js'), 'utf8');
  assert.doesNotMatch(hall, /#[0-9a-fA-F]{3,8}\b/, 'no hex color in the HTML layer');
  assert.doesNotMatch(hall, /thinkgrow-theme|localStorage|sessionStorage/);
  assert.match(source, /three\.module\.min\.js/);
});
