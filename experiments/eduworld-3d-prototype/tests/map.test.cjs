'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),M=require('../src/map.js'),L=require('../src/lessons.js'),C=require('../src/core.js');
const clone=value=>JSON.parse(JSON.stringify(value));
test('20 by 20 means 400 terrain cells spanning 240 units, and sizes are bounded',()=>{
 const world=M.generate(731204,{...M.defaults(),shape:'rectangle'});assert.equal(world.terrain.cells.length,400);assert.equal(world.terrain.cells.filter(Boolean).length,400);assert.equal(world.terrain.heights.length,441);assert.equal(world.bounds.maxX-world.bounds.minX,240);assert.equal(world.bounds.maxZ-world.bounds.minZ,240);
 for(const width of [0,5,21,200,6.5,'20'])assert.throws(()=>M.generate(1,{...M.defaults(),width}),/MAP_SIZE/);
});
test('same seed and canonical edits reproduce heights, land outline, streets and fingerprint',()=>{
 const settings=M.defaults(),one=M.generate(731204,settings),two=M.generate(731204,clone(settings));assert.deepEqual(one.terrain,two.terrain);assert.deepEqual(one.segments,two.segments);assert.equal(one.terrainHash,two.terrainHash);
 const edits=[{i:10,j:10,height:5.1},{i:11,j:10,height:5.2}];assert.equal(M.generate(1,{...settings,heightEdits:edits}).terrainHash,M.generate(1,{...settings,heightEdits:[...edits].reverse()}).terrainHash);
});
test('seeds change actual street connectivity and coastline, rather than only colors',()=>{
 const one=M.generate(731204,M.defaults()),two=M.generate(731221,M.defaults());assert.notDeepEqual(one.segments.map(e=>e.id),two.segments.map(e=>e.id));assert.notDeepEqual(one.terrain.cells,two.terrain.cells);assert.notDeepEqual(one.terrain.heights,two.terrain.heights);
});
test('all outline, relief and street presets retain connected lesson routes at small and large sizes',()=>{
 for(const size of [6,12,20])for(const shape of Object.keys(M.SHAPES))for(const relief of Object.keys(M.RELIEFS))for(const seed of [0,731204]){
  const lesson=L.defaultLesson();lesson.seed=seed;lesson.map={...M.defaults(),width:size,depth:size,shape,relief,elevation:24};const valid=L.validate(lesson),world=L.worldFor(valid);assert.equal(world.nodeById.size,world.nodes.length);assert.ok(world.segments.length>=world.nodes.length-1);
  for(const landmark of valid.landmarks)assert.ok(L.path(valid,{x:0,z:0},landmark),[size,shape,relief,seed,landmark.id].join(':'));
 }
 for(const layout of Object.keys(M.LAYOUTS))L.validate({...L.defaultLesson(),map:{...M.defaults(),layout}});
});
test('relief changes the rendered triangle height field and interpolation exactly at vertices',()=>{
 const map=M.defaults(),flat=M.generate(1,{...map,relief:'flat'}),hill=M.generate(1,map);assert.equal(new Set(flat.terrain.heights).size,1);assert.ok(Math.max(...hill.terrain.heights)-Math.min(...hill.terrain.heights)>1);
 for(let j=0;j<=20;j++)for(let i=0;i<=20;i++)assert.ok(Math.abs(M.heightAt(hill,hill.bounds.minX+i*12,hill.bounds.minZ+j*12)-hill.terrain.heights[j*21+i])<1e-8);
});
test('land and height edits survive JSON round trips and affect map fingerprints',()=>{
 const lesson=L.defaultLesson(),world=L.worldFor(lesson),copy=clone(lesson);copy.map.heightEdits=[{i:10,j:10,height:M.heightAt(world,0,0)+1}];const raised=L.validate(copy);assert.equal(L.heightAt(raised,0,0),Math.round((L.heightAt(lesson,0,0)+1)*1000)/1000);assert.notEqual(L.worldFor(raised).fingerprint,world.fingerprint);assert.deepEqual(L.validate(clone(raised)),raised);
 copy.map.cellEdits=[{i:0,j:0,land:true}];assert.equal(L.worldFor(L.validate(copy)).terrain.cells[0],true);
});
test('spawn deletion, unsafe steep roads, malformed overrides and disconnected destinations are rejected',()=>{
 const lesson=L.defaultLesson(),bad=clone(lesson);bad.map.cellEdits=[{i:10,j:10,land:false}];assert.throws(()=>L.validate(bad),/MAP_SPAWN_REMOVED/);
 bad.map.cellEdits=[];bad.map.heightEdits=[{i:10,j:10,height:16}];assert.throws(()=>L.validate(bad),/MAP_ROAD_TOO_STEEP/);
 for(const edit of [{i:21,j:0,height:1},{i:1,j:1,height:Infinity},{i:1.1,j:1,height:1},{i:1,j:1,height:-1}])assert.throws(()=>M.normalize({...M.defaults(),heightEdits:[edit]}));
 const blocked=L.defaultLesson();blocked.closures=[{a:{x:0,z:-12},b:{x:0,z:0}},{a:{x:0,z:-12},b:{x:0,z:-24}},{a:{x:0,z:-12},b:{x:-12,z:-12}},{a:{x:0,z:-12},b:{x:12,z:-12}}];assert.throws(()=>L.validate(blocked),/DESTINATION_UNREACHABLE/);
});
test('new props have independent identity, position, rotation and scale, with ground and road constraints',()=>{
 const lesson=L.defaultLesson();lesson.assets=[{id:'new-model-slot',assetId:'builtin:building',type:'building',x:18,z:18,rotation:35,scale:.8}];const valid=L.validate(lesson);assert.equal(valid.assets[0].rotation,35);assert.equal(valid.assets[0].scale,.8);assert.equal(valid.assets[0].assetId,'builtin:building');
 for(const change of [{x:0,z:0},{x:9999},{scale:12},{rotation:Infinity},{assetId:'https://not-allowed.example/model.glb'}])assert.throws(()=>L.validate({...lesson,assets:[{...lesson.assets[0],...change}]}));
});
test('legacy lessons remain flat and preserve the original generator and saved layout',()=>{
 const old=L.legacyDefault(),before=JSON.stringify(old),valid=L.validate(clone(old));assert.equal(valid.schema,1);assert.equal(valid.generatorVersion,C.GENERATOR_VERSION);assert.equal(L.heightAt(valid,0,0),0);assert.equal(L.worldFor(valid).terrain,undefined);assert.equal(JSON.stringify(old),before);assert.equal(L.worldFor(valid).buildings.length,33);
});
test('a slope-aware step and safety program use server terrain and reject closed segments',()=>{
 const lesson=L.defaultLesson('safety'),a={x:0,z:0},b={x:-.1,z:0};assert.ok(L.canStep(lesson,a,b));const result=L.program(lesson,['left','forward']);assert.equal(result.x,-12);assert.equal(result.y,L.heightAt(lesson,-12,0));assert.ok(result.y>0);lesson.closures=[{a:{x:0,z:0},b:{x:-12,z:0}}];assert.equal(L.canStep(lesson,{x:-2.2,z:0},{x:-2.4,z:0}),false);assert.throws(()=>L.program(lesson,['left','forward']),/UNSAFE_ROUTE/);
});
