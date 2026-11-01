'use strict';
// Actual game parser, geometry, stable catalogue and synthetic ground entry checks.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const out=path.resolve(__dirname,'..'),game=path.resolve(out,'../../../..'),project=path.resolve(game,'../..');
const run=path.join(project,'.mece/runs/EW-LANDMARK-PILOT-20261027');
global.THREE=require(path.join(game,'vendor/three.min.js'));require(path.join(game,'src/glb-loader.js'));
const A=require(path.join(game,'src/assets.js')),L=require(path.join(game,'src/lessons.js')),M=require(path.join(game,'src/map.js')),S=require(path.join(game,'src/spaces.js'));
const manifest=JSON.parse(fs.readFileSync(path.join(out,'manifest.json'),'utf8')),read=p=>JSON.parse(fs.readFileSync(p,'utf8'));
const baseline=read(path.join(run,'baseline.json')),prior=read(path.join(run,'catalog-before.json'));
const current=read(path.join(game,'assets/asset-catalog.json')),cat=new Map(current.assets.map(r=>[r[current.fields.indexOf('path')],r[current.fields.indexOf('id')]]));
for(const r of prior.assets)assert.equal(cat.get(r[prior.fields.indexOf('path')]),r[prior.fields.indexOf('id')]);
assert.equal(current.assetCount,prior.assetCount+8);
assert.equal(manifest.assets.length,8);const hashes=new Set(),checks=[];
function empty(){let l=L.defaultLesson();l.title='랜드마크 합성 검토 지도';l.map={...M.defaults(),shape:'rectangle',relief:'flat',elevation:0,roadMode:'manual',roadGraph:{version:1,nodes:[{id:'west',x:-96,z:0},{id:'spawn',x:0,z:0},{id:'east',x:96,z:0}],segments:[{id:'west-road',from:'west',to:'spawn',width:6.4},{id:'east-road',from:'spawn',to:'east',width:6.4}]}};l.assets=[];l.features=[];delete l.interiors;delete l.interiorsVersion;return l;}
const baseEmpty=empty;
empty=function(){const l=baseEmpty();l.landmarks=l.landmarks.map((p,i)=>({...p,x:-60+i*24,z:0}));return l;};
const placements=[];
for(const [i,r]of manifest.assets.entries()){
 const file=path.join(out,r.glb),bytes=fs.readFileSync(file),doc=JSON.parse(bytes.subarray(20,20+bytes.readUInt32LE(12)).toString('utf8'));
 assert.equal(bytes.readUInt32LE(0),0x46546c67);assert.equal(bytes.readUInt32LE(8),bytes.length);
 assert.equal(crypto.createHash('sha256').update(bytes).digest('hex'),r.fileSHA256);
 assert.equal(doc.asset.extras.sourceCandidateId,r.candidateId);assert.equal(doc.asset.extras.metersPerGameUnit,null);
 assert(doc.materials.every(m=>!m.alphaMode||m.alphaMode==='OPAQUE'));assert(!doc.images);assert(!doc.animations);assert(!doc.skins);
 const parsed=EduGLBLoader.parse(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength));parsed.scene.updateMatrixWorld(true);
 const bounds=new THREE.Box3().setFromObject(parsed.scene);
 assert(Math.abs(bounds.min.y)<.0002);assert(Math.abs(bounds.min.x+bounds.max.x)<.0002);assert(Math.abs(bounds.min.z+bounds.max.z)<.0002);
 for(const [axis,key]of[['x','width'],['y','height'],['z','depth']])assert(Math.abs(bounds.max[axis]-bounds.min[axis]-r.dimensionsGameUnits[key])<.0002);
 let triangles=0;const hash=crypto.createHash('sha256');
 for(const mesh of parsed.meshes){
  const g=mesh.geometry,p=g.attributes.position.array,n=g.attributes.normal.array,c=g.attributes.color.array,idx=g.index.array;
  hash.update(Buffer.from(p.buffer,p.byteOffset,p.byteLength));
  for(const value of p)assert(Number.isFinite(value));for(const value of c)assert(Number.isFinite(value)&&value>=0&&value<=1);
  assert(mesh.material.depthTest&&mesh.material.depthWrite&&!mesh.material.transparent);
  for(let t=0;t<idx.length;t+=3){
   const a=idx[t]*3,b=idx[t+1]*3,c=idx[t+2]*3;assert(Math.max(a,b,c)<p.length);
   const u=new THREE.Vector3(p[b]-p[a],p[b+1]-p[a+1],p[b+2]-p[a+2]),v=new THREE.Vector3(p[c]-p[a],p[c+1]-p[a+1],p[c+2]-p[a+2]),normal=u.cross(v);
   assert(normal.length()>1e-8,r.candidateId+' degenerate');normal.normalize();assert(normal.dot(new THREE.Vector3(n[a],n[a+1],n[a+2]))>.998,r.candidateId+' normal');
  }
  triangles+=idx.length/3;
 }
 const digest=hash.digest('hex');assert.equal(digest,r.geometrySHA256);assert(!hashes.has(digest));hashes.add(digest);assert.equal(triangles,r.triangles);assert(triangles<=20000);
 const opening=[];
 for(const probe of r.openingProbes){
  // Both directions prevent a reversed face from hiding an accidentally sealed void.
  const start=new THREE.Vector3(...probe.origin),direction=new THREE.Vector3(...probe.direction).normalize();
  for(const flip of[false,true]){
   const origin=flip?start.clone().addScaledVector(direction,probe.maxDistance):start;
   const ray=new THREE.Raycaster(origin,flip?direction.clone().negate():direction,0,probe.maxDistance);
   const hits=ray.intersectObject(parsed.scene,true);assert.equal(hits.length,0,r.candidateId+' sealed '+probe.name+' '+hits[0]?.point.toArray());
  }
  opening.push(probe.name);
 }
 for(const key of['preview','sidePreview','rearPreview'])assert(fs.existsSync(path.join(out,r[key])));
 const relative='assets/library/buildings/landmarks-64/'+r.glb,spec=A.list().find(x=>x.glb?.url===relative);assert(spec,r.assetId+' game selection');
 assert.equal(spec.interiorType,r.interiorType);assert.equal(spec.collision.blocking,r.interiorType!=='none');
 const scenarios=[];
 for(const rotation of[0,90,180,270])for(const scale of[.6,1]){
  let lesson=empty();const instance={id:'landmark-'+i,assetId:spec.id,type:'building',x:36,z:12,rotation,scale};lesson.assets=[instance];lesson=L.validate(lesson);
  if(r.interiorType==='none'){
   assert.equal(S.profileForAsset(spec),null);const result=S.connectAll(lesson,L.worldFor(lesson));assert.equal(result.connected.length,0);assert.equal(result.failed.length,0);
  }else{
   assert.equal(S.profileForAsset(spec).templateType,r.interiorType);lesson.interiors=S.connect(lesson,L.worldFor(lesson),instance.id);lesson.interiorsVersion=1;
   const restored=L.validate(JSON.parse(JSON.stringify(lesson))),binding=S.resolve(restored,instance.id);assert(binding);
   const spawn=S.spawn(binding.profile);assert(spawn);assert(S.interiorWalkable(binding.profile,spawn.x,spawn.z));
  }
  scenarios.push({rotation,scale,pass:true});
 }
 placements.push({id:'landmark-'+i,assetId:spec.id,type:'building',x:-66+(i%4)*44,z:i<4?-18:18,rotation:i<4?0:180,scale:1});
 checks.push({candidateId:r.candidateId,assetId:spec.id,triangles,bytes:bytes.length,openingProbes:opening,placementScenarios:scenarios,interiorType:r.interiorType});
 for(const mesh of parsed.meshes){mesh.geometry.dispose();mesh.material.dispose()}
}
let exhibit=empty();exhibit.assets=placements;exhibit=L.validate(exhibit);const connected=S.connectAll(exhibit,L.worldFor(exhibit));assert.equal(connected.connected.length,5);assert.equal(connected.failed.length,0);exhibit.interiors=connected.interiors;exhibit.interiorsVersion=1;exhibit=L.validate(exhibit);
fs.writeFileSync(path.join(out,'pilot-lesson.json'),JSON.stringify(exhibit,null,2));
let preserved=0;
for(const[file,digest]of Object.entries(baseline.glbHashes)){assert.equal(crypto.createHash('sha256').update(fs.readFileSync(path.join(game,file))).digest('hex'),digest,file+' prior model changed');preserved++;}
const report={allPassed:true,models:8,placementScenarios:64,entries:5,openStructures:3,priorModelsPreserved:preserved,stablePriorIDs:prior.assetCount,catalogueCount:current.assetCount,triangles:checks.reduce((a,r)=>a+r.triangles,0),bytes:checks.reduce((a,r)=>a+r.bytes,0),checks};
const outputRun=process.argv.includes('--entrances')?path.join(project,'.mece/runs/EW-LANDMARK-ENTRANCES-20261027'):run;
fs.writeFileSync(path.join(outputRun,'validation.json'),JSON.stringify(report,null,2));console.log(JSON.stringify({...report,checks:undefined}));
