'use strict';
// Actual game parser, catalogue IDs/scales and synthetic placement round trips.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const collection=path.resolve(__dirname,'..'),game=path.resolve(collection,'../../../..');
global.THREE=require(path.join(game,'vendor/three.min.js'));require(path.join(game,'src/glb-loader.js'));
const A=require(path.join(game,'src/assets.js')),L=require(path.join(game,'src/lessons.js')),M=require(path.join(game,'src/map.js'));
const read=p=>JSON.parse(fs.readFileSync(p,'utf8'));
const rows=read(path.join(collection,'manifest.json')).assets;
const catalog=read(path.join(game,'assets/asset-catalog.json'));
const before=read(path.resolve(game,'../../.mece/runs/EW-PEOPLE-ANIMALS-20261027/catalog-before.json'));
const keyed=c=>new Map(c.assets.map(r=>[r[c.fields.indexOf('path')],r]));
const old=keyed(before),current=keyed(catalog),byPath=new Map(A.list().filter(s=>s.glb).map(s=>[s.glb.url,s]));
const results=[];
assert.equal(rows.length,448);assert.equal(catalog.assetCount,before.assetCount);
for(const r of rows){
 const file=path.join(game,r.libraryPath),buffer=fs.readFileSync(file);
 assert.equal(crypto.createHash('sha256').update(buffer).digest('hex'),r.fileSHA256);
 const parsed=global.EduGLBLoader.parse(buffer.buffer.slice(buffer.byteOffset,buffer.byteOffset+buffer.byteLength));
 const box=new THREE.Box3().setFromObject(parsed.scene),dimensions=r.dimensionsGameUnits;
 assert(Math.abs(box.min.y)<1e-6,r.assetId+' contact');
 for(const [axis,key]of[['x','width'],['y','height'],['z','depth']])assert(Math.abs(box.max[axis]-box.min[axis]-dimensions[key])<.00006,r.assetId+' bounds');
 let tris=0;
 for(const mesh of parsed.meshes){
  const g=mesh.geometry,p=g.attributes.position.array,n=g.attributes.normal.array,c=g.attributes.color.array,idx=g.index.array;
  for(const x of p)assert(Number.isFinite(x));for(const x of c)assert(Number.isFinite(x)&&x>=0&&x<=1);
  for(let i=0;i<idx.length;i+=3){
   const a=idx[i]*3,b=idx[i+1]*3,d=idx[i+2]*3;
   const ux=p[b]-p[a],uy=p[b+1]-p[a+1],uz=p[b+2]-p[a+2],vx=p[d]-p[a],vy=p[d+1]-p[a+1],vz=p[d+2]-p[a+2];
   const cx=uy*vz-uz*vy,cy=uz*vx-ux*vz,cz=ux*vy-uy*vx,len=Math.hypot(cx,cy,cz);
   assert(len>1e-10,r.assetId+' degenerate');assert((cx*n[a]+cy*n[a+1]+cz*n[a+2])/len>.998,r.assetId+' normal');
  }
  tris+=idx.length/3;g.dispose();mesh.material.dispose();
 }
 assert.equal(tris,r.triangles);
 const spec=byPath.get(r.libraryPath);assert(spec,r.assetId+' selectable');
 assert.equal(current.get(r.libraryPath)?.[0],old.get(r.libraryPath)?.[0],r.assetId+' persistent ID');
 for(const k of['width','height','depth'])assert(Math.abs(spec.dimensions[k]-dimensions[k]*spec.glb.modelScale)<.0002,r.assetId+' scaled dimensions');
 let lesson=L.defaultLesson();lesson.map={...M.defaults(),shape:'rectangle',relief:'flat',elevation:0,roadMode:'manual',roadGraph:{version:1,
  nodes:[{id:'spawn',x:0,z:0},{id:'north',x:0,z:-12},{id:'south',x:0,z:24},{id:'west',x:-18,z:-14.4},{id:'east',x:18,z:-14.4},{id:'east-pond',x:18,z:12}],
  segments:[{id:'s1',from:'spawn',to:'north'},{id:'s2',from:'spawn',to:'south'},{id:'s3',from:'north',to:'west'},{id:'s4',from:'north',to:'east'},{id:'s5',from:'east',to:'east-pond'}]}};lesson.features=[];
 lesson.assets=[{id:'synthetic-refined-model',assetId:spec.id,type:spec.legacyType,x:-60,z:60,rotation:0,scale:1}];
 let restored;try{restored=L.validate(JSON.parse(JSON.stringify(L.validate(lesson))))}catch(e){throw Error(r.assetId+' synthetic placement: '+e.message)}
 assert.equal(restored.assets[0].assetId,spec.id);
 results.push({assetId:r.assetId,path:r.libraryPath,parser:'pass',catalogueAndStableID:'pass',scale:'pass',syntheticPlacement:'pass'});
}
const report={allPassed:true,count:results.length,characters:rows.filter(r=>r.groupKind==='characters').length,animals:rows.filter(r=>r.groupKind==='animals').length,checks:results};
fs.writeFileSync(path.join(collection,'game-validation.json'),JSON.stringify(report,null,2)+'\n');
console.log(JSON.stringify({...report,checks:undefined}));
