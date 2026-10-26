'use strict';
// Checks the delivered bytes through the prototype's actual GLB parser and registry.
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const root = path.resolve(__dirname, '..');
const game = path.resolve(root, '../../../..');
global.THREE = require(path.join(game, 'vendor/three.min.js'));
require(path.join(game, 'src/glb-loader.js'));
const registry = require(path.join(game, 'src/assets.js'));
const manifest = JSON.parse(fs.readFileSync(path.join(root, 'manifest.json'), 'utf8'));
assert.equal(manifest.count, 62);
assert.equal(manifest.assets.length, 62);
const hashes = new Set(), families = new Set(), ids = new Set();
const checks = [];
let totalBytes = 0, totalTriangles = 0;
for (const row of manifest.assets) {
  const file = path.join(root, row.glb), bytes = fs.readFileSync(file);
  assert.equal(bytes.readUInt32LE(0), 0x46546c67);
  assert.equal(bytes.readUInt32LE(4), 2);
  assert.equal(bytes.readUInt32LE(8), bytes.length);
  const jsonLength = bytes.readUInt32LE(12);
  const json = JSON.parse(bytes.subarray(20, 20 + jsonLength).toString('utf8'));
  assert.equal(json.materials.length, 3);
  assert.equal(json.images?.length || 0, 0);
  assert.equal(json.asset.extras.unitSystem, 'EduWorld game units; raw numeric coordinates are preserved');
  assert.equal(json.asset.extras.metersPerGameUnit, null);
  assert.equal(json.asset.extras.styleFamily, row.family);
  assert.equal(json.asset.extras.interiorEntry, 'deferred; external display model');
  assert.equal(crypto.createHash('sha256').update(bytes).digest('hex'), row.fileSHA256);
  const model = global.EduGLBLoader.parse(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength));
  const box = new global.THREE.Box3().setFromObject(model.scene);
  assert(Math.abs(box.min.y) < 1e-5, row.name + ': grounding');
  assert(Math.abs(box.min.x + box.max.x) < 1e-5, row.name + ': x pivot');
  assert(Math.abs(box.min.z + box.max.z) < 1e-5, row.name + ': z pivot');
  for (const [axis, dimension] of [['x','width'], ['y','height'], ['z','depth']]) {
    assert(Math.abs(box.max[axis] - box.min[axis] - row.dimensions[dimension]) < 1.1e-4, row.name + ': bounds');
  }
  let triangles = 0;
  const geometry = crypto.createHash('sha256');
  for (const mesh of model.meshes) {
    const g = mesh.geometry;
    const p = g.attributes.position.array, n = g.attributes.normal.array, c = g.attributes.color.array;
    const indices = g.index.array;
    const vertexCount = g.attributes.position.count;
    assert.equal(g.attributes.normal.count, vertexCount);
    assert.equal(g.attributes.color.count, vertexCount);
    assert.equal(indices.length % 3, 0);
    geometry.update(Buffer.from(p.buffer, p.byteOffset, p.byteLength));
    assert(Array.from(p).every(Number.isFinite));
    assert(Array.from(n).every(Number.isFinite));
    assert(Array.from(c).every(v => Number.isFinite(v) && v >= 0 && v <= 1));
    assert(Array.from(indices).every(v => v < vertexCount));
    for (let t = 0; t < indices.length; t += 3) {
      const ia = indices[t] * 3, ib = indices[t + 1] * 3, ic = indices[t + 2] * 3;
      const u = [p[ib]-p[ia],p[ib+1]-p[ia+1],p[ib+2]-p[ia+2]];
      const v = [p[ic]-p[ia],p[ic+1]-p[ia+1],p[ic+2]-p[ia+2]];
      const cross = [u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]];
      const area2 = Math.hypot(...cross);
      assert(area2 > 1e-9, row.name + ': non-degenerate faces');
      const dot = (cross[0]*n[ia]+cross[1]*n[ia+1]+cross[2]*n[ia+2])/area2;
      assert(dot > 0.999, row.name + ': face-normal agreement');
    }
    triangles += indices.length / 3;
  }
  const fingerprint = geometry.digest('hex');
  assert.equal(fingerprint, row.geometrySHA256, row.name + ': geometry hash');
  assert(!hashes.has(fingerprint), row.name + ': unique geometry'); hashes.add(fingerprint);
  assert(!ids.has(row.assetId)); ids.add(row.assetId);
  registry.register(row.registrySpec);
  assert(registry.has(row.assetId));
  assert.equal(triangles, row.triangles);
  for (const preview of [row.preview, row.rearPreview]) {
    const image = fs.readFileSync(path.join(root, preview));
    assert.equal(image.subarray(1,4).toString('ascii'), 'PNG');
  }
  families.add(row.family);
  totalBytes += bytes.length; totalTriangles += triangles;
  checks.push({name:row.name,assetId:row.assetId,glb:row.glb,triangles,bytes:bytes.length,
    glbParser:'pass',registrySpecification:'pass',boundsAndGrounding:'pass',indicesAndNormals:'pass',
    finiteLinearColors:'pass',geometryUniqueness:'pass',previewFiles:'pass'});
  for (const mesh of model.meshes) { mesh.geometry.dispose(); mesh.material.dispose(); }
}
assert.equal(families.size, 17);
const gallery = fs.readFileSync(path.join(root,'gallery.html'),'utf8');
assert.equal((gallery.match(/<article /g) || []).length, 62);
for (const row of manifest.assets) assert(gallery.includes(row.glb));
const specs = JSON.parse(fs.readFileSync(path.join(root, 'registration-specs.json'),'utf8'));
assert.equal(specs.length, 62);
const report = {createdDate:'2026-10-26',status:'pass',models:62,families:17,uniqueGeometry:hashes.size,
  totalBytes,totalTriangles,minTriangles:Math.min(...checks.map(r=>r.triangles)),maxTriangles:Math.max(...checks.map(r=>r.triangles)),
  parser:'existing prototype src/glb-loader.js',registration:'in-memory validation only; game source unchanged',
  visualReview:'contact sheets and two-angle mesh renders; see review-notes.md',checks};
fs.writeFileSync(path.join(root,'validation-report.json'),JSON.stringify(report,null,2));
console.log(JSON.stringify({status:report.status,models:62,families:17,uniqueGeometry:hashes.size,
  totalMiB:+(totalBytes/1048576).toFixed(2),triangleRange:[report.minTriangles,report.maxTriangles]}));
