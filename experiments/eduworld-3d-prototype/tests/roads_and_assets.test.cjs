'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const M = require('../src/map.js');
const L = require('../src/lessons.js');
const C = require('../src/core.js');
const Assets = require('../src/assets.js');

const clone = value => JSON.parse(JSON.stringify(value));

test('Stage 2: Asset registry tracks built-in and blockout assets with metadata', () => {
  assert.equal(Assets.has('builtin:tree'), true);
  assert.equal(Assets.has('builtin:building'), true);
  assert.equal(Assets.has('builtin:sign'), true);
  assert.equal(Assets.has('blockout:community_center'), true);
  assert.equal(Assets.has('blockout:clock_tower'), true);
  assert.equal(Assets.has('non_existent:asset'), false);

  const cc = Assets.get('blockout:community_center');
  assert.equal(cc.category, 'building');
  assert.equal(cc.dimensions.width, 6.0);
  assert.equal(cc.dimensions.depth, 6.0);
  assert.equal(cc.collision.width, 5.6);
  assert.equal(cc.collision.depth, 5.6);
  assert.ok(cc.entrance);
  assert.equal(cc.entrance.z, 2.9);
  assert.ok(cc.license.license.includes('CC-BY'));

  const tower = Assets.get('blockout:clock_tower');
  assert.equal(tower.category, 'prop');
  assert.equal(tower.dimensions.height, 7.2);
  assert.equal(tower.collision.width, 2.2);

  const list = Assets.list();
  assert.ok(list.length >= 5);
});

test('Stage 2: Lessons accept registered blockout models and reject unknown assets', () => {
  const lesson = L.defaultLesson();
  lesson.map.shape = 'rectangle';
  lesson.map.relief = 'flat';
  lesson.map.elevation = 0;
  lesson.map.roadMode = 'manual';
  lesson.map.roadGraph = {
    version: 1,
    nodes: [
      { id: 'spawn', x: 0, z: 0 },
      { id: 'north', x: 0, z: -12 },
      { id: 'south', x: 0, z: 24 },
      { id: 'west', x: -18, z: -14.4 },
      { id: 'east', x: 18, z: -14.4 },
      { id: 'east-pond', x: 18, z: 12 }
    ],
    segments: [
      { id: 's1', from: 'spawn', to: 'north' },
      { id: 's2', from: 'spawn', to: 'south' },
      { id: 's3', from: 'north', to: 'west' },
      { id: 's4', from: 'north', to: 'east' },
      { id: 's5', from: 'east', to: 'east-pond' }
    ]
  };
  lesson.assets = [
    {
      id: 'community-hall-01',
      assetId: 'blockout:community_center',
      x: 36,
      z: 36,
      rotation: 45,
      scale: 1.0
    },
    {
      id: 'square-clock-01',
      assetId: 'blockout:clock_tower',
      x: -36,
      z: 36,
      rotation: 90,
      scale: 0.9
    }
  ];

  const valid = L.validate(lesson);
  assert.equal(valid.assets.length, 2);
  assert.equal(valid.assets[0].assetId, 'blockout:community_center');
  assert.equal(valid.assets[0].rotation, 45);
  assert.equal(valid.assets[0].scale, 1.0);
  assert.equal(valid.assets[1].assetId, 'blockout:clock_tower');

  // JSON round-trip preservation
  const roundTripped = L.validate(clone(valid));
  assert.deepEqual(roundTripped.assets, valid.assets);

  // Unknown asset ID must be rejected
  const badAsset = clone(lesson);
  badAsset.assets[0].assetId = 'unknown:custom_model';
  assert.throws(() => L.validate(badAsset), /ASSET_TRANSFORM|ASSET_UNKNOWN/);

  // CDN or external URLs rejected
  const cdnAsset = clone(lesson);
  cdnAsset.assets[0].assetId = 'https://external-cdn.invalid/model.glb';
  assert.throws(() => L.validate(cdnAsset), /ASSET_TRANSFORM|ASSET_UNKNOWN/);
});

test('Stage 1: Versioned manual road graph creation, validation and normalization', () => {
  const validGraph = {
    version: 1,
    nodes: [
      { id: 'n-spawn', x: 0, z: 0 },
      { id: 'n-east', x: 18, z: 0 },
      { id: 'n-north', x: 0, z: -18 }
    ],
    segments: [
      { id: 's-east', from: 'n-spawn', to: 'n-east', width: 6.4 },
      { id: 's-north', from: 'n-spawn', to: 'n-north', width: 6.4 }
    ]
  };

  const normalized = M.normalizeRoadGraph(validGraph);
  assert.equal(normalized.version, 1);
  assert.equal(normalized.nodes.length, 3);
  assert.equal(normalized.segments.length, 2);

  // Rejects invalid version
  assert.throws(() => M.normalizeRoadGraph({ ...validGraph, version: 2 }), /ROAD_GRAPH_INVALID/);

  // Rejects missing nodes or segments
  assert.throws(() => M.normalizeRoadGraph({ version: 1, nodes: [] }), /ROAD_GRAPH_INVALID/);

  // Rejects duplicate node IDs
  assert.throws(() => M.normalizeRoadGraph({
    version: 1,
    nodes: [{ id: 'n1', x: 0, z: 0 }, { id: 'n1', x: 12, z: 0 }],
    segments: []
  }), /ROAD_GRAPH_INVALID/);

  // Rejects self-loops
  assert.throws(() => M.normalizeRoadGraph({
    version: 1,
    nodes: [{ id: 'n1', x: 0, z: 0 }],
    segments: [{ id: 's1', from: 'n1', to: 'n1' }]
  }), /ROAD_GRAPH_INVALID/);

  // Rejects duplicate segments between same nodes
  assert.throws(() => M.normalizeRoadGraph({
    version: 1,
    nodes: [{ id: 'n1', x: 0, z: 0 }, { id: 'n2', x: 12, z: 0 }],
    segments: [
      { id: 's1', from: 'n1', to: 'n2' },
      { id: 's2', from: 'n2', to: 'n1' }
    ]
  }), /ROAD_GRAPH_INVALID/);

  // Rejects width out of 4~12 range
  assert.throws(() => M.normalizeRoadGraph({
    version: 1,
    nodes: [{ id: 'n1', x: 0, z: 0 }, { id: 'n2', x: 12, z: 0 }],
    segments: [{ id: 's1', from: 'n1', to: 'n2', width: 15 }]
  }), /ROAD_GRAPH_INVALID/);
});

test('Stage 1: Server rejects invalid manual road placement (off land, steep slope, disconnected)', () => {
  const lesson = L.defaultLesson();
  lesson.map.shape = 'rectangle';
  lesson.map.roadMode = 'manual';

  // 1. Node in water / off land (rectangle is 240x240, coords beyond bounds or in sea)
  const offLandLesson = clone(lesson);
  offLandLesson.map.roadGraph = {
    version: 1,
    nodes: [
      { id: 'n-spawn', x: 0, z: 0 },
      { id: 'n-sea', x: 999, z: 999 }
    ],
    segments: [
      { id: 's1', from: 'n-spawn', to: 'n-sea' }
    ]
  };
  assert.throws(() => L.validate(offLandLesson), /ROAD_NODE_OUT_OF_BOUNDS|ROAD_NODE_OFF_LAND/);

  // 2. Disconnected spawn: road network that doesn't cover spawn (0, 0)
  const noSpawnLesson = clone(lesson);
  noSpawnLesson.map.roadGraph = {
    version: 1,
    nodes: [
      { id: 'n-away1', x: 30, z: 30 },
      { id: 'n-away2', x: 42, z: 30 }
    ],
    segments: [
      { id: 's1', from: 'n-away1', to: 'n-away2' }
    ]
  };
  assert.throws(() => L.validate(noSpawnLesson), /SPAWN_BLOCKED/);

  // 3. Unreachable POI/landmark
  const disconnectedPoiLesson = clone(lesson);
  disconnectedPoiLesson.map.roadGraph = {
    version: 1,
    nodes: [
      { id: 'n-spawn', x: 0, z: 0 },
      { id: 'n-east', x: 12, z: 0 }
    ],
    segments: [
      { id: 's1', from: 'n-spawn', to: 'n-east' }
    ]
  };
  // POIs like library (x:-18, z:-14.4) or museum (x:18, z:-14.4) are disconnected
  assert.throws(() => L.validate(disconnectedPoiLesson), /DESTINATION_UNREACHABLE/);

  // 4. Steep slope on manual road segment exceeding MAX_GRADE
  const steepLesson = clone(lesson);
  steepLesson.map.heightEdits = [{ i: 10, j: 10, height: 18 }]; // vertex (0,0) sharply elevated
  steepLesson.map.roadGraph = {
    version: 1,
    nodes: [
      { id: 'n0', x: 0, z: 0 },
      { id: 'n1', x: 6, z: 0 }
    ],
    segments: [
      { id: 's1', from: 'n0', to: 'n1' }
    ]
  };
  assert.throws(() => L.validate(steepLesson), /MAP_ROAD_TOO_STEEP/);
});

test('Stage 1: Teacher manual road connects landmarks and supports straight and curved segments', () => {
  const lesson = L.defaultLesson();
  lesson.map.shape = 'rectangle';
  lesson.map.relief = 'flat';
  lesson.map.elevation = 0;
  lesson.map.roadMode = 'manual';

  // Construct a manual road graph that connects spawn (0,0) to all landmarks
  // POIs: park(0, -12), library(-18, -14.4), museum(18, -14.4), pond(18, 12), shelter(0, 24)
  lesson.map.roadGraph = {
    version: 1,
    nodes: [
      { id: 'spawn', x: 0, z: 0 },
      { id: 'north', x: 0, z: -12 },
      { id: 'south', x: 0, z: 24 },
      { id: 'west', x: -18, z: -14.4 },
      { id: 'east', x: 18, z: -14.4 },
      { id: 'east-pond', x: 18, z: 12 }
    ],
    segments: [
      { id: 's-north', from: 'spawn', to: 'north', width: 6.4 },
      { id: 's-south', from: 'spawn', to: 'south', width: 6.4 },
      // Curved segment from north to west with control point
      { id: 's-west-curved', from: 'north', to: 'west', width: 6.4, controlPoints: [{ x: -9, z: -18 }] },
      // Curved segment from north to east with control point
      { id: 's-east-curved', from: 'north', to: 'east', width: 6.4, controlPoints: [{ x: 9, z: -18 }] },
      { id: 's-pond', from: 'east', to: 'east-pond', width: 6.4 }
    ]
  };

  const valid = L.validate(lesson);
  assert.equal(valid.map.roadMode, 'manual');
  assert.equal(valid.map.roadGraph.segments.length, 5);

  const world = L.worldFor(valid);
  assert.equal(world.nodes.length, 6);
  assert.equal(world.segments.length, 5);

  // Spawn (0,0) is walkable
  assert.equal(L.walkable(valid, 0, 0), true);

  // Curved segment is walkable along intermediate points
  assert.equal(M.walkable(world, -9, -16), true);

  // All landmarks are reachable via path
  for (const lm of valid.landmarks) {
    const route = L.path(valid, { x: 0, z: 0 }, lm);
    assert.ok(route, 'Reachable to ' + lm.id);
    assert.ok(route.length >= 2);
  }

  // Curve sampling in world.segments
  const curvedEdge = world.segments.find(s => s.id === 's-west-curved');
  assert.ok(curvedEdge.points.length > 2);
});

test('Stage 1: Reverting from manual road mode back to auto restores seed generation', () => {
  const lesson = L.defaultLesson();
  lesson.map.roadMode = 'manual';
  lesson.map.roadGraph = {
    version: 1,
    nodes: [
      { id: 'spawn', x: 0, z: 0 },
      { id: 'p1', x: 0, z: -12 }
    ],
    segments: [{ id: 's1', from: 'spawn', to: 'p1' }]
  };

  // Revert back to auto mode
  const reverted = clone(lesson);
  reverted.map.roadMode = 'auto';
  delete reverted.map.roadGraph;

  const validReverted = L.validate(reverted);
  const defaultLesson = L.validate(L.defaultLesson());

  // Worlds and fingerprints must match default auto generation
  const worldReverted = L.worldFor(validReverted);
  const worldDefault = L.worldFor(defaultLesson);

  assert.equal(worldReverted.terrainHash, worldDefault.terrainHash);
  assert.equal(worldReverted.fingerprint, worldDefault.fingerprint);
  assert.equal(worldReverted.segments.length, worldDefault.segments.length);
});

test('Stage 1 & 2: Integration packaging, manifests and runtime files are consistent', () => {
  const { runtimeFiles } = require('../integration/registry.js');
  assert.ok(runtimeFiles.includes('src/assets.js'));
  assert.ok(runtimeFiles.includes('src/map.js'));
  assert.ok(runtimeFiles.includes('src/lessons.js'));

  // Ensure assets.js file physically exists and parses cleanly
  const assetsPath = path.resolve(__dirname, '..', 'src', 'assets.js');
  assert.ok(fs.existsSync(assetsPath));
  assert.doesNotThrow(() => require(assetsPath));
});
