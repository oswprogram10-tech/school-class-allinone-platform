(function (root, factory) {
  'use strict';
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.EduWorldCore = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  const GENERATOR_VERSION = '0.2.0';
  const ROADS = Object.freeze([-36, -24, -12, 0, 12, 24, 36]);
  const CENTERS = [-30, -18, -6, 6, 18, 30];
  const PALETTE = [0xc69780, 0xc5b17c, 0x91ada0, 0xb0a2bd, 0xd3a27a, 0x95a9b9, 0xb4b69a];
  const LANDMARKS = Object.freeze({
    square: Object.freeze({ x: 0, z: 0, name: '광장' }),
    park: Object.freeze({ x: 0, z: -12, name: '공원' }),
    library: Object.freeze({ x: -18, z: -14.4, name: '도서관 입구' }),
  });
  const MOVEMENT_STAGES = new Set(['to-park', 'to-library']);
  const SPEED = 5.4;

  function parseSeed(value) {
    if (typeof value !== 'number' && typeof value !== 'string') throw new Error('SEED_INVALID');
    if (typeof value === 'string' && !/^\d{1,10}$/.test(value)) throw new Error('SEED_INVALID');
    const number = Number(value);
    if (value === null || value === undefined || value === '' || typeof value === 'boolean' || !Number.isInteger(number) || number < 0 || number > 0xFFFFFFFF) throw new Error('SEED_INVALID');
    return number;
  }

  function randomFor(value) {
    let state = parseSeed(value);
    return () => {
      state = (state + 0x6D2B79F5) >>> 0;
      let t = state;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function fingerprint(value) {
    let hash = 0x811c9dc5;
    const text = JSON.stringify(value);
    for (let i = 0; i < text.length; i++) hash = Math.imul(hash ^ text.charCodeAt(i), 0x01000193);
    return (hash >>> 0).toString(16).padStart(8, '0');
  }

  function generateWorld(seedValue) {
    const seed = parseSeed(seedValue);
    const random = randomFor(seed);
    const buildings = [];
    const trees = [];
    for (const x of CENTERS) {
      for (const z of CENTERS) {
        if ((x === 6 && z === -18) || (x === -18 && z === -18) || (x === -6 && z === 6)) continue;
        const building = {
          x: x + (random() - .5) * .2, z: z + (random() - .5) * .2,
          width: 4.5 + random() * .4, depth: 4.5 + random() * .4,
          height: 2.7 + random() * 2.8,
          color: PALETTE[Math.floor(random() * PALETTE.length)],
          roof: random() > .5 ? 0x779080 : 0xa58267,
        };
        buildings.push(building);
        if (random() > .48) trees.push({ x: x + 2.5, z: z - 2.65, scale: .55 + random() * .2, color: 0x789968 });
      }
    }
    const world = {
      seed, generatorVersion: GENERATOR_VERSION, roads: [...ROADS], buildings, trees,
      landmarks: LANDMARKS,
      route: [{ x: 0, z: 0 }, { x: 0, z: -12 }, { x: -18, z: -12 }, { x: -18, z: -14.4 }],
    };
    world.fingerprint = fingerprint(world);
    return world;
  }

  function isWalkable(x, z) {
    if (!Number.isFinite(x) || !Number.isFinite(z) || Math.abs(x) > 39.2 || Math.abs(z) > 39.2) return false;
    const nearStreet = value => ROADS.some(line => Math.abs(line - value) <= 3.05);
    return nearStreet(x) || nearStreet(z);
  }

  function gridPath(start, finish) {
    const valid = p => p && ROADS.includes(p.x) && ROADS.includes(p.z);
    if (!valid(start) || !valid(finish)) return null;
    const key = p => p.x + ',' + p.z;
    const queue = [{ x: start.x, z: start.z }];
    const visited = new Map([[key(start), null]]);
    for (let cursor = 0; cursor < queue.length; cursor++) {
      const current = queue[cursor];
      if (key(current) === key(finish)) {
        const result = [];
        let node = current;
        while (node) { result.unshift(node); node = visited.get(key(node)); }
        return result;
      }
      for (const [dx, dz] of [[0,-12],[-12,0],[12,0],[0,12]]) {
        const next = { x: current.x + dx, z: current.z + dz };
        if (valid(next) && !visited.has(key(next))) {
          visited.set(key(next), current);
          queue.push(next);
        }
      }
    }
    return null;
  }

  function createSession() {
    return { stage: 'to-park', x: 0, z: 0, heading: Math.PI, wrongAnswers: 0, distance: 0, elapsed: 0, reachedPark: false, completed: false };
  }

  function canMove(session) { return MOVEMENT_STAGES.has(session.stage); }
  function activeGoal(session) {
    if (session.stage === 'to-park') return LANDMARKS.park;
    if (session.stage === 'to-library') return LANDMARKS.library;
    return null;
  }

  function step(session, input, seconds) {
    const next = { ...session };
    if (!canMove(session)) return next;
    if (!Number.isFinite(seconds) || seconds <= 0) return next;
    const delta = Math.min(seconds, .05);
    const dx = Number.isFinite(input.x) ? input.x : 0;
    const dz = Number.isFinite(input.z) ? input.z : 0;
    const magnitude = Math.hypot(dx, dz);
    next.elapsed += delta;
    if (magnitude > 0) {
      const vx = dx / Math.max(1, magnitude);
      const vz = dz / Math.max(1, magnitude);
      const candidateX = next.x + vx * SPEED * delta;
      const candidateZ = next.z + vz * SPEED * delta;
      if (isWalkable(candidateX, next.z)) next.x = candidateX;
      if (isWalkable(next.x, candidateZ)) next.z = candidateZ;
      next.distance += Math.hypot(next.x - session.x, next.z - session.z);
      next.heading = Math.atan2(vx, vz);
    }
    const goal = activeGoal(next);
    if (goal && Math.hypot(next.x - goal.x, next.z - goal.z) < 1.25) {
      if (next.stage === 'to-park') {
        next.stage = 'choose-turn';
        next.reachedPark = true;
      } else {
        next.stage = 'complete';
        next.completed = true;
      }
    }
    return next;
  }

  function answer(session, choice) {
    if (session.stage !== 'choose-turn') return { ...session };
    if (choice === 'left') return { ...session, stage: 'to-library' };
    if (choice === 'right' || choice === 'back') return { ...session, wrongAnswers: session.wrongAnswers + 1 };
    return { ...session };
  }

  return Object.freeze({ GENERATOR_VERSION, ROADS, LANDMARKS, SPEED, parseSeed, randomFor, generateWorld, fingerprint, isWalkable, gridPath, createSession, canMove, activeGoal, step, answer });
});
