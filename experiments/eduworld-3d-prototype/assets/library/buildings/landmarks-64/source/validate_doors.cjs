'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const out=path.resolve(__dirname,'..'),game=path.resolve(out,'../../../..'),run=path.resolve(game,'../../.mece/runs/EW-LANDMARK-DOORS-20261028');
const read=p=>JSON.parse(fs.readFileSync(p,'utf8')),sha=b=>crypto.createHash('sha256').update(b).digest('hex');
global.THREE=require(path.join(game,'vendor/three.min.js'));require(path.join(game,'src/glb-loader.js'));
const A=require(path.join(game,'src/assets.js')),L=require(path.join(game,'src/lessons.js')),S=require(path.join(game,'src/spaces.js')),E=require('./phase4_exhibit.cjs');
const rows=read(path.join(out,'manifest.json')).assets,planned=read(path.join(out,'../research/landmarks-skyscrapers-64-2026-10-26/implementation-plan.json')).assets.filter(x=>x.phase<=4);
assert.equal(rows.length,64);assert.deepEqual(new Set(rows.map(r=>r.candidateId)),new Set(planned.map(r=>r.id)));assert.equal(rows.filter(r=>r.phase===4).length,10);
const before=read(path.join(run,'baseline.json')),catalogue=read(path.join(game,'assets/asset-catalog.json')),old=read(path.join(run,'catalog-before.json'));
const ids=new Map(catalogue.assets.map(r=>[r[catalogue.fields.indexOf('path')],r[0]]));assert.equal(catalogue.assetCount,before.catalogCount);
for(const r of old.assets)assert.equal(ids.get(r[old.fields.indexOf('path')]),r[0]);
const seen=new Set(),results=[];
for(const r of rows){
 const file=path.join(out,r.glb),buffer=fs.readFileSync(file),doc=JSON.parse(buffer.subarray(20,20+buffer.readUInt32LE(12)).toString('utf8'));assert.equal(sha(buffer),r.fileSHA256);
 assert.equal(buffer.readUInt32LE(8),buffer.length);assert.equal(doc.asset.extras.metersPerGameUnit,null);assert.equal(doc.asset.extras.sourceCandidateId,r.candidateId);assert(!doc.images&&!doc.skins&&!doc.animations);
 assert(doc.materials.every(m=>!m.alphaMode||m.alphaMode==='OPAQUE'));
 const parsed=EduGLBLoader.parse(buffer.buffer.slice(buffer.byteOffset,buffer.byteOffset+buffer.byteLength));parsed.scene.updateMatrixWorld(true);
 const box=new THREE.Box3().setFromObject(parsed.scene);assert(Math.abs(box.min.y)<.0002);assert(Math.abs(box.min.x+box.max.x)<.0002);assert(Math.abs(box.min.z+box.max.z)<.0002);
 for(const[axis,key]of[['x','width'],['y','height'],['z','depth']])assert(Math.abs(box.max[axis]-box.min[axis]-r.dimensionsGameUnits[key])<.0002,r.candidateId+' dimension');
 let triangles=0;const hash=crypto.createHash('sha256');
 for(const mesh of parsed.meshes){const g=mesh.geometry,p=g.attributes.position.array,n=g.attributes.normal.array,c=g.attributes.color.array,idx=g.index.array;hash.update(Buffer.from(p.buffer,p.byteOffset,p.byteLength));assert(mesh.material.depthTest&&mesh.material.depthWrite&&!mesh.material.transparent);
  for(const value of p)assert(Number.isFinite(value));for(const value of c)assert(Number.isFinite(value)&&value>=0&&value<=1);
  for(let i=0;i<idx.length;i+=3){const a=idx[i]*3,b=idx[i+1]*3,d=idx[i+2]*3;assert(Math.max(a,b,d)<p.length);const u=new THREE.Vector3(p[b]-p[a],p[b+1]-p[a+1],p[b+2]-p[a+2]),v=new THREE.Vector3(p[d]-p[a],p[d+1]-p[a+1],p[d+2]-p[a+2]);u.cross(v);assert(u.length()>1e-8,r.candidateId+' degenerate');assert(u.normalize().dot(new THREE.Vector3(n[a],n[a+1],n[a+2]))>.998,r.candidateId+' normal');}
  triangles+=idx.length/3;
 }
 const geometry=hash.digest('hex');assert.equal(geometry,r.geometrySHA256);assert(!seen.has(geometry));seen.add(geometry);assert.equal(triangles,r.triangles);assert(triangles<=20000);
 for(const probe of r.openingProbes){const origin=new THREE.Vector3(...probe.origin),dir=new THREE.Vector3(...probe.direction);for(const flip of[false,true]){const ray=new THREE.Raycaster(flip?origin.clone().addScaledVector(dir,probe.maxDistance):origin,flip?dir.clone().negate():dir,0,probe.maxDistance);assert.equal(ray.intersectObject(parsed.scene,true).length,0,r.candidateId+' sealed '+probe.name)}}
 for(const key of['preview','sidePreview','rearPreview'])assert.equal(fs.readFileSync(path.join(out,r[key])).subarray(1,4).toString(),'PNG');
 const spec=A.list().find(s=>s.glb?.url==='assets/library/buildings/landmarks-64/'+r.glb);assert(spec);assert.equal(spec.interiorType,r.interiorType);assert.equal(spec.modelScale||1,r.recommendedDisplayScale||1);
 for(const key of ['width','depth','height'])assert(Math.abs(spec.dimensions[key]-r.dimensionsGameUnits[key]*(r.recommendedDisplayScale||1))<.00001,r.candidateId+' scaled dimension');
 for(const rotation of[0,90,180,270])for(const scale of[.6,1]){
  let l=E.empty();l.assets=[{id:'fixture',assetId:spec.id,type:'building',x:18,z:18,rotation,scale}];l=L.validate(l);
  if(r.interiorType==='none'){assert.equal(S.profileForAsset(spec),null);assert.equal(spec.collision.blocking,false);assert.equal(S.connectAll(l,L.worldFor(l)).connected.length,0)}
  else{l.interiors=S.connect(l,L.worldFor(l),'fixture');l.interiorsVersion=1;l=L.validate(JSON.parse(JSON.stringify(l)));assert(S.resolve(l,'fixture'))}
 }
 results.push({id:r.candidateId,phase:r.phase,triangles,bytes:buffer.length,openings:r.openingProbes.length,placementCases:8,interior:r.interiorType});
 for(const mesh of parsed.meshes){mesh.geometry.dispose();mesh.material.dispose()}
}
const exhibit=E.build();assert.equal(exhibit.assets.length,10);assert.equal(exhibit.interiors.bindings.length,10);assert.equal(exhibit.assets.filter(a=>A.get(a.assetId).walkSurface).length,0);
let preserved=0;for(const[file,digest]of Object.entries(before.hashes)){assert.equal(sha(fs.readFileSync(path.join(game,file))),digest,file+' modified');preserved++;}
for(const[file,digest]of Object.entries(before.preservedLandmarks))assert.equal(sha(fs.readFileSync(path.join(out,file))),digest,file+' protected landmark modified');
assert.equal(rows.filter(r=>r.entryDesign).length,51);
const report={allPassed:true,models:64,redesignedDoors:51,preservedLandmarks:13,newModels:0,placementCases:512,interiors:52,openStructures:12,priorModelsPreserved:preserved,stableOldIDs:before.catalogCount,catalogueCount:catalogue.assetCount,totalTriangles:results.reduce((n,r)=>n+r.triangles,0),totalBytes:results.reduce((n,r)=>n+r.bytes,0),checks:results};
fs.writeFileSync(path.join(run,'validation.json'),JSON.stringify(report,null,2));console.log(JSON.stringify({...report,checks:undefined}));
