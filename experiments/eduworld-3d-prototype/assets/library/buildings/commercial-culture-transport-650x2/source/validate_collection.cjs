'use strict';
// Verify delivered files through production parsing, catalog, lesson and entry code.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const root=path.resolve(__dirname,'..'),game=path.resolve(root,'../../../..');
global.THREE=require(path.join(game,'vendor/three.min.js'));require(path.join(game,'src/glb-loader.js'));
const A=require(path.join(game,'src/assets.js')),L=require(path.join(game,'src/lessons.js')),M=require(path.join(game,'src/map.js')),S=require(path.join(game,'src/spaces.js'));
const manifest=JSON.parse(fs.readFileSync(path.join(root,'manifest.json'),'utf8'));
const source=JSON.parse(fs.readFileSync(path.join(root,'../research/commercial-culture-transport-2026-10-26/catalog.json'),'utf8'));
assert.equal(source.types.length,650);assert.equal(manifest.assets.length,1300);
const allSpecs=A.list(),byPath=new Map(allSpecs.filter(a=>a.glb).map(a=>[a.glb.url,a])),geometryHashes=new Set(),pairs=new Map(),results=[];
let totalTriangles=0,totalBytes=0,entries=0,open=0;
const read=file=>JSON.parse(fs.readFileSync(file,'utf8'));
for(const r of manifest.assets){
 const file=path.join(root,r.glb),bytes=fs.readFileSync(file),meta=read(file.replace(/\.glb$/,'.asset.json'));
 assert.equal(bytes.readUInt32LE(0),0x46546c67);assert.equal(bytes.readUInt32LE(4),2);assert.equal(bytes.readUInt32LE(8),bytes.length);
 const doc=JSON.parse(bytes.subarray(20,20+bytes.readUInt32LE(12)).toString('utf8'));
 assert.equal(doc.images?.length||0,0);assert(doc.materials.every(m=>!m.alphaMode||m.alphaMode==='OPAQUE'));
 assert.equal(doc.asset.extras.metersPerGameUnit,null);assert.equal(doc.asset.extras.sourceCandidateId,r.candidateId);
 assert.equal(crypto.createHash('sha256').update(bytes).digest('hex'),r.fileSHA256);
 assert.equal(meta.candidateId,r.candidateId);assert.equal(meta.variant,r.variant);
 const parsed=global.EduGLBLoader.parse(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength)),box=new THREE.Box3().setFromObject(parsed.scene);
 assert(Math.abs(box.min.y)<.0002,r.assetId+' bottom');assert(Math.abs(box.min.x+box.max.x)<.0002);assert(Math.abs(box.min.z+box.max.z)<.0002);
 for(const [axis,dim]of[['x','width'],['y','height'],['z','depth']])assert(Math.abs(box.max[axis]-box.min[axis]-r.dimensions[dim])<.0002,r.assetId+' bounds');
 let triangles=0;const hash=crypto.createHash('sha256');
 for(const mesh of parsed.meshes){
  const g=mesh.geometry,p=g.attributes.position.array,n=g.attributes.normal.array,c=g.attributes.color.array,idx=g.index.array;
  hash.update(Buffer.from(p.buffer,p.byteOffset,p.byteLength));
  for(const value of p)assert(Number.isFinite(value));for(const value of n)assert(Number.isFinite(value));for(const value of c)assert(Number.isFinite(value)&&value>=0&&value<=1);
  for(let i=0;i<idx.length;i+=3){
   assert(idx[i]<p.length/3&&idx[i+1]<p.length/3&&idx[i+2]<p.length/3);
   const a=idx[i]*3,b=idx[i+1]*3,d=idx[i+2]*3,ux=p[b]-p[a],uy=p[b+1]-p[a+1],uz=p[b+2]-p[a+2],vx=p[d]-p[a],vy=p[d+1]-p[a+1],vz=p[d+2]-p[a+2],cx=uy*vz-uz*vy,cy=uz*vx-ux*vz,cz=ux*vy-uy*vx,len=Math.hypot(cx,cy,cz);
   assert(len>1e-8,r.assetId+' degenerate');assert((cx*n[a]+cy*n[a+1]+cz*n[a+2])/len>.998,r.assetId+' normals');
  }
  triangles+=idx.length/3;mesh.geometry.dispose();mesh.material.dispose();
 }
 const geometry=hash.digest('hex');assert.equal(geometry,r.geometrySHA256);assert(!geometryHashes.has(geometry),r.assetId+' duplicate geometry');geometryHashes.add(geometry);
 assert.equal(triangles,r.triangles);totalTriangles+=triangles;totalBytes+=bytes.length;
 if(!pairs.has(r.candidateId))pairs.set(r.candidateId,[]);pairs.get(r.candidateId).push(r);
 for(const name of[r.preview,r.rearPreview])assert.equal(fs.readFileSync(path.join(root,name)).subarray(1,4).toString('ascii'),'PNG');
 const spec=byPath.get('assets/library/buildings/commercial-culture-transport-650x2/'+r.glb);assert(spec,r.assetId+' catalog missing');
 assert.equal(spec.entrance.x,r.entrance.x);assert.equal(spec.entrance.z,r.entrance.z);assert.equal(spec.interiorType,r.interiorType);
 assert(Math.abs(r.entrance.x)<=r.dimensions.width/2+1&&Math.abs(r.entrance.z)<=r.dimensions.depth/2+1,r.assetId+' door bounds');
 let placed=false,lastError;
 for(const scale of[.6,.5,.4]){for(const z of[-18,-30,18,30]){for(const x of[-18,-30,18,30]){
  let lesson=L.defaultLesson();lesson.map={...M.defaults(),shape:'rectangle',relief:'flat',elevation:0};lesson.features=[];lesson.assets=[{id:'fixture-building',assetId:spec.id,type:'building',x,z,rotation:0,scale}];delete lesson.interiors;delete lesson.interiorsVersion;
  try{
   lesson=L.validate(lesson);
   if(r.interiorType==='none'){
    assert.equal(S.profileForAsset(spec),null);assert.equal(spec.collision.blocking,false);
    const batch=S.connectAll(lesson,L.worldFor(lesson));assert.equal(batch.connected.length,0);assert.equal(batch.failed.length,0);
   }else{
    assert.equal(S.profileForAsset(spec).templateType,r.interiorType);
    lesson.interiors=S.connect(lesson,L.worldFor(lesson),'fixture-building');lesson.interiorsVersion=1;
    const restored=L.validate(JSON.parse(JSON.stringify(lesson)));assert(S.resolve(restored,'fixture-building'));
   }
   placed=true;break;
  }catch(e){lastError=e;}
 }if(placed)break;}if(placed)break;}
 assert(placed,r.assetId+' placement/entry: '+lastError?.stack);
 if(r.interiorType==='none')open++;else entries++;
 results.push({candidateId:r.candidateId,variant:r.variant,assetId:spec.id,triangles,geometry:'pass',catalog:'pass',groundPlacement:'pass',entry:r.interiorType==='none'?'explicitly excluded':'synthetic bind and JSON restore pass'});
 if(results.length%100===0)console.log('CHECKED '+results.length+'/1300');
}
for(const item of source.types){const variants=pairs.get(item.id);assert.equal(variants?.length,2,item.id);assert.deepEqual(variants.map(r=>r.variant).sort(),['A','B']);assert.notEqual(variants[0].geometrySHA256,variants[1].geometrySHA256)}
assert.equal(pairs.size,650);assert.equal(geometryHashes.size,1300);
const report={pass:true,count:1300,candidateCount:650,geometryUnique:1300,entries,openStructures:open,totalTriangles,totalBytes,checks:results};
fs.writeFileSync(path.join(root,'validation-report.json'),JSON.stringify(report,null,2)+'\n');
console.log(JSON.stringify({...report,checks:undefined}));
