(function (root, factory) {
  'use strict';
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.EduProcess = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  // Deterministic, view-only process demonstrations. Each process transforms the world's
  // height grid or derives a transient process scene without touching the saved lesson.
  const CLAMP_MIN = .6, CLAMP_MAX = 32;
  const round = n => Math.round(n * 1000) / 1000;

  function grid(world) {
    const { width: w, depth: h, heights } = world.terrain, b = world.bounds;
    return {
      w, h, b, at(i, j) { return heights[j * (w + 1) + i]; },
      vertex(i, j) { return { x: b.minX + i * 12, z: b.minZ + j * 12 }; },
    };
  }

  function toEdits(world, transform) {
    const g = grid(world), edits = [];
    for (let j = 0; j <= g.h; j++) for (let i = 0; i <= g.w; i++) {
      const next = transform(g.at(i, j), g.vertex(i, j), i, j);
      if (Math.abs(next - g.at(i, j)) > 1e-4) edits.push({ i, j, height: round(Math.max(CLAMP_MIN, Math.min(CLAMP_MAX, next))) });
    }
    return edits;
  }

  function apply(kind, world, x, z, t) {
    const g = grid(world);
    if (kind === 'erosion') {
      let heights = [...world.terrain.heights];
      const passes = Math.round(t * 10);
      for (let p = 0; p < passes; p++) {
        const next = [...heights];
        for (let j = 0; j <= g.h; j++) for (let i = 0; i <= g.w; i++) {
          const n = j * (g.w + 1) + i; let sum = 0, count = 0;
          for (const [di, dj] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
            const ni = i + di, nj = j + dj;
            if (ni < 0 || nj < 0 || ni > g.w || nj > g.h) continue;
            sum += heights[nj * (g.w + 1) + ni]; count++;
          }
          const mean = sum / count;
          next[n] = heights[n] > mean + .5 ? mean + .5 : heights[n] < mean - .5 ? mean - .5 : (heights[n] + mean) / 2;
        }
        heights = next;
      }
      return toEdits(world, (current, vertex, i, j) => heights[j * (g.w + 1) + i]);
    }
    if (kind === 'weathering') {
      let mean = 0; for (const value of world.terrain.heights) mean += value; mean /= world.terrain.heights.length;
      const factor = 1 - t * .8;
      return toEdits(world, current => mean + (current - mean) * factor);
    }
    if (kind === 'eruption') {
      return toEdits(world, (current, vertex) => {
        const d = Math.hypot(vertex.x - x, vertex.z - z);
        if (d >= 44) return current;
        const rise = 12 * t * Math.pow(1 - d / 44, 1.5);
        return current + (d < 12 ? rise - 2.2 * t * (1 - d / 12) : rise);
      });
    }
    if (kind === 'landslide') {
      return toEdits(world, (current, vertex) => {
        const d = Math.hypot(vertex.x - x, vertex.z - z);
        if (d < 22) return current - 2.4 * t * (1 - d / 22);
        if (d < 36) return current + 1.5 * t * (1 - (d - 22) / 14);
        return current;
      });
    }
    if (kind === 'glacier') {
      return toEdits(world, (current, vertex, i, j) => {
        let lowest = current;
        for (const [di, dj] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
          const ni = i + di, nj = j + dj;
          if (ni < 0 || nj < 0 || ni > g.w || nj > g.h) continue;
          lowest = Math.min(lowest, g.at(ni, nj));
        }
        return current - (current - lowest) * .55 * t;
      });
    }
    if (kind === 'valleyglacier') {
      return toEdits(world, (current, vertex) => {
        const dx = vertex.x - x, dz = vertex.z - z, d = Math.hypot(dx, dz);
        if (d >= 72) return current;
        const along = d > 1e-6 ? (dx * .7071 + dz * .7071) / d : 0;
        const front = 20 + t * 36;
        if (along < 0) return current + Math.min(2.2, 2.2 * t) * (1 + along / 40);
        const reach = Math.max(0, 1 - Math.abs(d - front) / 26);
        const carved = 2.6 * t * reach;
        return current - carved + carved * .3;
      });
    }
    if (kind === 'hotspot') {
      return toEdits(world, (current, vertex) => {
        const dx = vertex.x - x, dz = vertex.z - z, d = Math.hypot(dx, dz);
        const ring = Math.round(d / 14);
        if (ring < 1 || ring > 6) return current;
        const centerDist = Math.abs(d - ring * 14);
        if (centerDist > 7) return current;
        const age = (ring - 1) / 5, peak = (1 - age * .6) * 4.2 * t;
        return current + peak * (1 - Math.pow(centerDist / 7, 2));
      });
    }
    return [];
  }

  // Derive transient 3D process scene without modifying saved lessons or baseline world.
  function deriveScene(world, processState) {
    if (!world || !world.terrain || !processState) return null;
    const kind = processState.kind;
    const focus = processState.focus || { x: 0, z: 0 };
    const fx = Math.round((focus.x || 0) * 10) / 10;
    const fz = Math.round((focus.z || 0) * 10) / 10;
    const stepIndex = Number.isInteger(processState.stepIndex) ? processState.stepIndex : 0;

    if (kind === 'alluvial_fan_to_floodplain') {
      if (stepIndex === 0) {
        // Step 0: Base mountain valley stream exiting towards downstream plain.
        const g = grid(world), edits = [];
        for (let j = 0; j <= g.h; j++) for (let i = 0; i <= g.w; i++) {
          const v = g.vertex(i, j);
          const dx = v.x - fx, dz = v.z - (fz - 6);
          const dist = Math.hypot(dx, dz);
          if (dist < 32 && dz < 0) {
            const side = Math.abs(dx);
            if (side > 4) {
              const lift = Math.min(4.5, (side - 4) * 0.35);
              edits.push({ i, j, height: round(g.at(i, j) + lift) });
            }
          }
        }
        return {
          heightEdits: edits,
          features: [],
          water: {
            rivers: [{
              points: [
                { x: fx - 4, z: fz - 26 },
                { x: fx - 2, z: fz - 16 },
                { x: fx, z: fz - 6 },
                { x: fx + 2, z: fz + 8 },
                { x: fx + 4, z: fz + 26 }
              ],
              width: 5
            }],
            lakes: []
          }
        };
      }
      if (stepIndex === 1) {
        // Step 1: Alluvial fan deposition cone at valley mouth and braided distributary branches.
        const g = grid(world), edits = [];
        for (let j = 0; j <= g.h; j++) for (let i = 0; i <= g.w; i++) {
          const v = g.vertex(i, j);
          const dx = v.x - fx, dz = v.z - (fz - 6);
          const dist = Math.hypot(dx, dz);
          if (dz >= 0 && dist < 30) {
            const angle = Math.atan2(dx, dz);
            if (Math.abs(angle) < Math.PI * 0.48) {
              const cone = (1 - dist / 30);
              const lift = 2.4 * Math.pow(cone, 1.2) * Math.cos(angle * 1.6);
              if (lift > 0.05) edits.push({ i, j, height: round(g.at(i, j) + lift) });
            }
          } else if (dist < 32 && dz < 0) {
            const side = Math.abs(dx);
            if (side > 4) {
              const lift = Math.min(4.5, (side - 4) * 0.35);
              edits.push({ i, j, height: round(g.at(i, j) + lift) });
            }
          }
        }
        return {
          heightEdits: edits,
          features: [
            { id: 'proc_fan_sand', type: 'area', kind: 'sandflat', x: fx, z: fz + 6, radius: 14 }
          ],
          water: {
            rivers: [
              {
                points: [
                  { x: fx, z: fz - 6 },
                  { x: fx - 6, z: fz + 4 },
                  { x: fx - 14, z: fz + 20 }
                ],
                width: 3.5
              },
              {
                points: [
                  { x: fx, z: fz - 6 },
                  { x: fx + 1, z: fz + 6 },
                  { x: fx + 2, z: fz + 24 }
                ],
                width: 4
              },
              {
                points: [
                  { x: fx, z: fz - 6 },
                  { x: fx + 8, z: fz + 5 },
                  { x: fx + 15, z: fz + 20 }
                ],
                width: 3.5
              }
            ],
            lakes: []
          }
        };
      }
      // Step 2: Floodplain basin formation and meandering downstream river.
      const g = grid(world), edits = [];
      for (let j = 0; j <= g.h; j++) for (let i = 0; i <= g.w; i++) {
        const v = g.vertex(i, j);
        const dx = v.x - fx, dz = v.z - (fz + 16);
        const dist = Math.hypot(dx, dz);
        if (dist < 26) {
          const target = 2.0;
          const current = g.at(i, j);
          const diff = (target - current) * (1 - dist / 26) * 0.5;
          if (Math.abs(diff) > 0.05) edits.push({ i, j, height: round(current + diff) });
        }
      }
      return {
        heightEdits: edits,
        features: [
          { id: 'proc_floodplain', type: 'area', kind: 'floodplain', x: fx, z: fz + 16, radius: 18 }
        ],
        water: {
          rivers: [{
            points: [
              { x: fx, z: fz - 6 },
              { x: fx - 10, z: fz + 2 },
              { x: fx - 16, z: fz + 12 },
              { x: fx - 4, z: fz + 18 },
              { x: fx + 14, z: fz + 22 },
              { x: fx + 18, z: fz + 30 }
            ],
            width: 6
          }],
          lakes: []
        }
      };
    }

    if (kind === 'meander_oxbow') {
      if (stepIndex === 0) {
        // Step 0: Broad meandering river curves through plain with open neck.
        return {
          heightEdits: [],
          features: [
            { id: 'proc_meander_plain', type: 'area', kind: 'floodplain', x: fx, z: fz, radius: 18 }
          ],
          water: {
            rivers: [{
              points: [
                { x: fx - 26, z: fz - 18 },
                { x: fx - 12, z: fz - 16 },
                { x: fx + 16, z: fz - 10 },
                { x: fx - 14, z: fz + 6 },
                { x: fx + 12, z: fz + 16 },
                { x: fx + 26, z: fz + 18 }
              ],
              width: 5
            }],
            lakes: []
          }
        };
      }
      if (stepIndex === 1) {
        // Step 1: Active erosion and point bar deposition causes the meander neck to narrow dramatically.
        return {
          heightEdits: [],
          features: [
            { id: 'proc_pointbar_1', type: 'area', kind: 'sandflat', x: fx + 8, z: fz - 14, radius: 5 },
            { id: 'proc_pointbar_2', type: 'area', kind: 'sandflat', x: fx - 8, z: fz + 8, radius: 5 }
          ],
          water: {
            rivers: [{
              points: [
                { x: fx - 26, z: fz - 18 },
                { x: fx - 10, z: fz - 16 },
                { x: fx + 18, z: fz - 12 },
                { x: fx - 3, z: fz - 2 },
                { x: fx - 18, z: fz + 4 },
                { x: fx + 3, z: fz + 2 },
                { x: fx + 14, z: fz + 14 },
                { x: fx + 26, z: fz + 18 }
              ],
              width: 5
            }],
            lakes: []
          }
        };
      }
      // Step 2: Chute cutoff forms a straight active river channel and leaves the abandoned oxbow lake.
      return {
        heightEdits: [],
        features: [
          { id: 'proc_plug_1', type: 'area', kind: 'sandflat', x: fx - 4, z: fz - 4, radius: 3 },
          { id: 'proc_plug_2', type: 'area', kind: 'sandflat', x: fx + 2, z: fz + 3, radius: 3 },
          { id: 'proc_plain_final', type: 'area', kind: 'floodplain', x: fx, z: fz, radius: 18 }
        ],
        water: {
          rivers: [{
            points: [
              { x: fx - 26, z: fz - 18 },
              { x: fx - 12, z: fz - 8 },
              { x: fx, z: fz },
              { x: fx + 12, z: fz + 8 },
              { x: fx + 26, z: fz + 18 }
            ],
            width: 6
          }],
          lakes: [
            { shape: 'oxbow', x: fx - 8, z: fz - 2, radius: 11, rotation: 125 }
          ]
        }
      };
    }

    return null;
  }

  return Object.freeze({ apply, deriveScene });
});
