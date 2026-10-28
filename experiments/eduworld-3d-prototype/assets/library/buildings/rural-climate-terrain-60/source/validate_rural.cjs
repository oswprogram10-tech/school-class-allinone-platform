'use strict';
// Deliverable verification through the actual game loader, catalog, lesson and entry API.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const root=path.resolve(__dirname,'..'),game=path.resolve(root,'../../../..');
global.THREE=require(path.join(game,'vendor/three.min.js'));
require(path.join(game,'src/glb-loader.js'));
const A=require(path.join(game,'src/assets.js')),L=require(path.join(game,'src/lessons.js')),M=require(path.join(game,'src/map.js')),S=require(path.join(game,'src/spaces.js'));
const manifest=JSON.parse(fs.readFileSync(path.join(root,'manifest.json'),'utf8'));
assert.equal(manifest.assets.length,60);
const geometries=new Set(),checks=[];
for(const r of manifest.assets){
 const bytes=fs.readFileSync(path.join(root,r.glb));
 assert.equal(bytes.readUInt32LE(0),0x46546c67);assert.equal(bytes.readUInt32LE(8),bytes.length);
 const doc=JSON.parse(bytes.subarray(20,20+bytes.readUInt32LE(12)).toString('utf8'));
 assert.equal(doc.images?.length||0,0);assert.equal(doc.asset.extras.metersPerGameUnit,null);
 assert(doc.materials.every(m=>!m.alphaMode||m.alphaMode==='OPAQUE'));
 assert.equal(crypto.createHash('sha256').update(bytes).digest('hex'),r.fileSHA256);
 const parsed=global.EduGLBLoader.parse(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength));
 const box=new THREE.Box3().setFromObject(parsed.scene);assert(Math.abs(box.min.y)<1e-4);assert(Math.abs(box.min.x+box.max.x)<1e-4);assert(Math.abs(box.min.z+box.max.z)<1e-4);
 for(const [axis,key]of[['x','width'],['y','height'],['z','depth']])assert(Math.abs(box.max[axis]-box.min[axis]-r.dimensions[key])<.0002,r.name+' bounds');
 const hash=crypto.createHash('sha256');let triangles=0;
 for(const mesh of parsed.meshes){
  const g=mesh.geometry,p=g.attributes.position.array,n=g.attributes.normal.array,c=g.attributes.color.array,idx=g.index.array;
  hash.update(Buffer.from(p.buffer,p.byteOffset,p.byteLength));assert([...p,...n].every(Number.isFinite));assert([...c].every(x=>Number.isFinite(x)&&x>=0&&x<=1));
  for(let i=0;i<idx.length;i+=3){
   const [a,b,d]=[idx[i]*3,idx[i+1]*3,idx[i+2]*3],u=[p[b]-p[a],p[b+1]-p[a+1],p[b+2]-p[a+2]],v=[p[d]-p[a],p[d+1]-p[a+1],p[d+2]-p[a+2]],cross=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]],len=Math.hypot(...cross);
   assert(len>1e-8,r.name+' degenerate triangle');assert((cross[0]*n[a]+cross[1]*n[a+1]+cross[2]*n[a+2])/len>.998,r.name+' normal');
  }
  triangles+=idx.length/3;mesh.geometry.dispose();mesh.material.dispose();
 }
 const digest=hash.digest('hex');assert.equal(digest,r.geometrySHA256);assert(!geometries.has(digest),r.name+' duplicate');geometries.add(digest);assert.equal(triangles,r.triangles);
 const url='assets/library/buildings/rural-climate-terrain-60/'+r.glb,spec=A.list().find(a=>a.glb?.url===url);assert(spec,r.name+' catalog');
 assert.equal(spec.entrance.x,r.entrance.x);assert.equal(spec.entrance.z,r.entrance.z);assert.equal(S.profileForAsset(spec).templateType,r.interiorType);
 let connected=false,lastError;
 for(const scale of [1,.6]){for(const z of [-18,-30,18,30]){for(const x of [-18,-30,18,30]){
  let lesson=L.defaultLesson();lesson.map={...M.defaults(),shape:'rectangle',relief:'flat',elevation:0};lesson.features=[];lesson.assets=[{id:'rural-synthetic',assetId:spec.id,type:'building',x,z,rotation:0,scale}];delete lesson.interiors;delete lesson.interiorsVersion;
  try{lesson=L.validate(lesson);lesson.interiors=S.connect(lesson,L.worldFor(lesson),'rural-synthetic');lesson.interiorsVersion=1;const checked=L.validate(JSON.parse(JSON.stringify(lesson)));assert(S.resolve(checked,'rural-synthetic'));connected=true;break;}catch(e){lastError=e;}
 }if(connected)break;}if(connected)break;}
 assert(connected,r.name+' cannot connect: '+lastError?.message);
 for(const p of [r.preview,r.rearPreview])assert.equal(fs.readFileSync(path.join(root,p)).subarray(1,4).toString('ascii'),'PNG');
 checks.push({name:r.name,triangles,bytes:bytes.length,geometry:'pass',catalog:'pass',syntheticGroundEntry:'pass',specialEnvironment:r.placement.runtime});
}
assert.equal(new Set(manifest.assets.map(r=>r.family)).size,6);
const gallery=fs.readFileSync(path.join(root,'gallery.html'),'utf8');assert.equal((gallery.match(/<article /g)||[]).length,60);
const report={count:checks.length,totalTriangles:checks.reduce((n,r)=>n+r.triangles,0),totalBytes:checks.reduce((n,r)=>n+r.bytes,0),pass:true,checks};
fs.writeFileSync(path.join(root,'validation-report.json'),JSON.stringify(report,null,2)+'\n');
console.log(JSON.stringify({count:report.count,totalTriangles:report.totalTriangles,totalBytes:report.totalBytes,pass:true}));
