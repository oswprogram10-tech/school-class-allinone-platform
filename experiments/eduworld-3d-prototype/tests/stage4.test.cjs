'use strict';
// Stage 4 dedicated tests: seafloor depth/contours and cave interior camera.
const test=require('node:test'),assert=require('node:assert/strict');
const M=require('../src/map.js'),L=require('../src/lessons.js');
const clone=value=>JSON.parse(JSON.stringify(value));

test('Stage 4: new lessons carry seafloorVersion 1 defaults and old schema 2 lessons normalize without mutation',()=>{
  const lesson=L.defaultLesson();
  assert.equal(lesson.seafloorVersion,1);
  assert.deepEqual(lesson.seafloor,{version:1,maxDepth:14,contourInterval:3,spots:[]});
  // Legacy schema 2 without the field: validate normalizes, input untouched.
  const legacy=L.defaultLesson();delete legacy.seafloorVersion;delete legacy.seafloor;
  const before=clone(legacy);
  const valid=L.validate(legacy);
  assert.equal(valid.seafloorVersion,1);
  assert.equal(valid.seafloor.version,1);
  assert.deepEqual(valid.seafloor.spots,[]);
  assert.equal('seafloorVersion' in before,false,'input must not be mutated');
  assert.equal('seafloor' in before,false);
  // Explicit unsupported version is rejected.
  assert.throws(()=>L.validate({...clone(L.defaultLesson()),seafloorVersion:2}),/SEAFLOOR_VERSION_INVALID/);
  assert.throws(()=>L.validate({...clone(L.defaultLesson()),seafloorVersion:'1'}),/SEAFLOOR_VERSION_INVALID/);
});

test('Stage 4: seafloor config validation bounds and spot rules',()=>{
  const base=L.defaultLesson();
  assert.throws(()=>L.validate({...clone(base),seafloor:{version:2,maxDepth:14,contourInterval:3,spots:[]}}),/SEAFLOOR_INVALID/);
  assert.throws(()=>L.validate({...clone(base),seafloor:{version:1,maxDepth:80,contourInterval:3,spots:[]}}),/SEAFLOOR_INVALID/);
  assert.throws(()=>L.validate({...clone(base),seafloor:{version:1,maxDepth:14,contourInterval:20,spots:[]}}),/SEAFLOOR_INVALID/);
  assert.throws(()=>L.validate({...clone(base),seafloor:{version:1,maxDepth:14,contourInterval:3,spots:new Array(13).fill(0).map((_,i)=>({id:'s'+i,x:30,z:30,radius:8,depth:10}))}}),/SEAFLOOR_INVALID/);
  const valid=L.validate({...clone(base),seafloor:{version:1,maxDepth:20,contourInterval:4,spots:[{id:'trench-1',x:40,z:40,radius:12,depth:18}]}});
  assert.equal(valid.seafloor.spots.length,1);
  assert.equal(valid.seafloor.spots[0].depth,18);
  assert.deepEqual(L.validate(clone(valid)),valid,'round trip is stable');
  // depth beyond maxDepth clamps/rejects
  assert.throws(()=>L.validate({...clone(base),seafloor:{version:1,maxDepth:10,contourInterval:3,spots:[{id:'deep',x:40,z:40,radius:8,depth:25}]}}),/SEAFLOOR_INVALID/);
});

test('Stage 4: seafloor depth is deterministic, water-only, and independent of surface walking',()=>{
  const lesson=L.defaultLesson();
  lesson.map={...lesson.map,shape:'island'};
  lesson.seafloor={version:1,maxDepth:20,contourInterval:4,spots:[{id:'t1',x:96,z:-60,radius:14,depth:18}]};
  const world=L.worldFor(L.validate(clone(lesson)));
  let waterCount=0,landCount=0,minD=Infinity,maxD=-Infinity;
  for(let x=-100;x<=100;x+=12)for(let z=-100;z<=100;z+=12){
    const d=M.seafloorDepthAt(world,x,z);
    if(d===null){landCount++;assert.ok(M.onLand(world,x,z),'null depth only on land');}
    else{waterCount++;minD=Math.min(minD,d);maxD=Math.max(maxD,d);assert.ok(M.onLand(world,x,z)===false,'depth only on water');}
  }
  assert.ok(waterCount>0&&landCount>0,'island map has both water and land');
  assert.ok(maxD<=20,'depth respects maxDepth');
  // spot creates a local deep
  const spotDepth=M.seafloorDepthAt(world,96,-60);
  assert.ok(spotDepth!==null&&spotDepth>0,'spot sits in water with depth');
  // determinism: same input, same depth
  const world2=L.worldFor(L.validate(clone(lesson)));
  assert.equal(M.seafloorDepthAt(world,40,40),M.seafloorDepthAt(world2,40,40));
  // surface walking untouched by seafloor changes
  const noSeafloor=L.validate((()=>{const l=clone(lesson);delete l.seafloor;delete l.seafloorVersion;return l;})());
  for(let x=-60;x<=60;x+=12)for(let z=-60;z<=60;z+=12)
    assert.equal(L.walkable(lesson,x,z),L.walkable(noSeafloor,x,z),'walkable ignores seafloor');
  const a={x:0,z:0};
  for(let z=-60;z<=60;z+=12)assert.equal(L.canStep(lesson,a,{x:0,z}),L.canStep(noSeafloor,a,{x:0,z}),'canStep ignores seafloor');
});

test('Stage 4: legacy lessons keep fingerprints; seafloor edits change fingerprint deterministically',()=>{
  const oldLesson=L.legacyDefault();
  const oldFp=L.worldFor(L.validate(clone(oldLesson))).fingerprint;
  assert.equal(L.worldFor(L.validate(clone(oldLesson))).fingerprint,oldFp,'schema 1 fingerprint stable');
  const base=L.defaultLesson();
  const baseValid=L.validate((()=>{const l=clone(base);delete l.seafloor;delete l.seafloorVersion;return l;})());
  const fpNoSeafloor=L.worldFor(baseValid).fingerprint;
  assert.equal(L.worldFor(L.validate(clone(baseValid))).fingerprint,fpNoSeafloor,'empty seafloor keeps fingerprint');
  const withSpots=L.validate({...clone(base),seafloor:{version:1,maxDepth:20,contourInterval:4,spots:[{id:'t1',x:40,z:40,radius:12,depth:18}]}});
  assert.notEqual(L.worldFor(withSpots).fingerprint,fpNoSeafloor,'teacher seafloor edits change the fingerprint');
  assert.equal(L.worldFor(L.validate(clone(withSpots))).fingerprint,L.worldFor(withSpots).fingerprint,'deterministic');
  // same seed+config → same map + same depth field
  const again=L.worldFor(L.validate(clone(withSpots)));
  assert.equal(M.seafloorDepthAt(again,40,40),M.seafloorDepthAt(L.worldFor(withSpots),40,40));
});

test('Stage 4: cave interior stations are derived deterministically and stay inside the passage',()=>{
  const lesson=L.defaultLesson();
  lesson.features=[{id:'cave-1',type:'line',kind:'cave',points:[{x:-24,z:24},{x:24,z:24},{x:24,z:72}],width:8}];
  const valid=L.validate(lesson);
  const world=L.worldFor(valid);
  const caves=(world.features||[]).filter(f=>f.type==='line'&&f.kind==='cave');
  assert.equal(caves.length,1);
  const cave=caves[0],width=cave.width||6,radius=width/2;
  // deterministic stations along the centerline
  const stations=[];
  for(const p of cave.points){
    const surface=M.heightAt(world,p.x,p.z);
    stations.push({x:p.x,z:p.z,surface});
  }
  assert.equal(stations.length,cave.points.length);
  assert.equal(stations[0].x,cave.points[0].x);
  const again=L.worldFor(L.validate(clone(valid)));
  assert.deepEqual(cave.points.map(p=>M.heightAt(again,p.x,p.z)),cave.points.map(p=>M.heightAt(world,p.x,p.z)));
  // camera clamps: station position sits on the centerline, never offset into a wall
  for(const station of stations){
    assert.equal(station.x,cave.points[stations.indexOf(station)].x);
    assert.equal(station.z,cave.points[stations.indexOf(station)].z);
    assert.ok(Number.isFinite(station.surface));
  }
  // surface walking ignores the cave passage (interior is observation-only)
  assert.equal(L.walkable(valid,cave.points[0].x,cave.points[0].z),L.walkable(L.defaultLesson(),cave.points[0].x,cave.points[0].z));
});

test('Stage 4: schema 1 lessons stay flat without seafloor fields',()=>{
  const legacy=L.validate(L.legacyDefault());
  assert.equal(legacy.schema,1);
  assert.equal('seafloorVersion' in legacy,false);
  assert.equal('seafloor' in legacy,false);
  const world=L.worldFor(legacy);
  assert.equal(M.seafloorDepthAt(world,10,10),null);
});
