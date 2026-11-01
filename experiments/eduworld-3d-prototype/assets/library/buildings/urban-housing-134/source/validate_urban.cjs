'use strict';
// Approved synthetic asset, catalogue, lesson, isolated memory-store entry checks.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const root=path.resolve(__dirname,'..'),game=path.resolve(root,'../../../..'),project=path.resolve(game,'../..');
const run=path.join(project,'.mece/runs/EW-URBAN-HOUSING-134-20261027');fs.mkdirSync(run,{recursive:true});
const read=p=>JSON.parse(fs.readFileSync(p,'utf8').replace(/^\uFEFF/,'')),sha=b=>crypto.createHash('sha256').update(b).digest('hex');
global.THREE=require(path.join(game,'vendor/three.min.js'));require(path.join(game,'src/glb-loader.js'));
const A=require(path.join(game,'src/assets.js')),L=require(path.join(game,'src/lessons.js')),M=require(path.join(game,'src/map.js')),S=require(path.join(game,'src/spaces.js'));
const {Classroom}=require(path.join(game,'server/classroom.cjs')),{Store}=require(path.join(game,'server/store.cjs'));
const manifest=read(path.join(root,'manifest.json')),plan=read(path.join(root,'input-specification.json'));
assert.equal(manifest.assets.length,134);assert.equal(plan.types.length,40);assert.equal(plan.totalModels,134);
const specs=A.list(),byPath=new Map(specs.filter(a=>a.glb).map(a=>[a.glb.url,a])),unique=new Set(),results=[],typeCounts={},lessons=[];
function empty(){const l=L.defaultLesson();l.map={...M.defaults(),shape:'rectangle',relief:'flat',elevation:0};l.features=[];l.assets=[];delete l.interiors;delete l.interiorsVersion;return l;}
function place(spec,rotation){let last;
 for(const scale of[1,.8,.6,.5,.4])for(const z of[-18,-30,18,30])for(const x of[-18,-30,18,30]){
  const l=empty();l.assets=[{id:'urban-fixture',assetId:spec.id,type:'building',x,z,rotation,scale}];
  try{const valid=L.validate(l);valid.interiors=S.connect(valid,L.worldFor(valid),'urban-fixture');valid.interiorsVersion=1;return L.validate(JSON.parse(JSON.stringify(valid)));}catch(e){last=e;}
 }throw Error(spec.name+' cannot place/connect: '+last?.stack);
}
for(const r of manifest.assets){
 const file=path.join(root,r.glb),bytes=fs.readFileSync(file),meta=read(file.replace(/\.glb$/,'.asset.json'));
 assert.equal(bytes.readUInt32LE(0),0x46546c67);assert.equal(bytes.readUInt32LE(4),2);assert.equal(bytes.readUInt32LE(8),bytes.length);
 const doc=JSON.parse(bytes.subarray(20,20+bytes.readUInt32LE(12)).toString('utf8'));
 assert.equal(doc.images?.length||0,0);assert.equal(doc.asset.extras.metersPerGameUnit,null);assert.equal(doc.asset.extras.typeNumber,r.typeNumber);
 assert.equal(doc.asset.extras.upAxis,'+Y');assert.equal(doc.asset.extras.frontAxis,'+Z');assert(doc.materials.every(m=>(m.alphaMode||'OPAQUE')==='OPAQUE'));
 assert.equal(sha(bytes),r.fileSHA256);assert.equal(meta.isPlacementSet,false);assert.equal(meta.independentCompleteBuilding,true);assert.equal(meta.walkSurface,null);
 const parsed=global.EduGLBLoader.parse(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength)),bounds=new THREE.Box3().setFromObject(parsed.scene);
 assert(Math.abs(bounds.min.y)<.0002,r.name+' ground origin');assert(Math.abs(bounds.min.x+bounds.max.x)<.0002);assert(Math.abs(bounds.min.z+bounds.max.z)<.0002);
 for(const[a,d]of[['x','width'],['y','height'],['z','depth']])assert(Math.abs(bounds.max[a]-bounds.min[a]-r.dimensions[d])<.0003,r.name+' dimensions');
 let tris=0;const hash=crypto.createHash('sha256');
 for(const mesh of parsed.meshes){
  const g=mesh.geometry,p=g.attributes.position.array,n=g.attributes.normal.array,c=g.attributes.color.array,idx=g.index.array;
  hash.update(Buffer.from(p.buffer,p.byteOffset,p.byteLength));for(const x of p)assert(Number.isFinite(x));for(const x of n)assert(Number.isFinite(x));for(const x of c)assert(Number.isFinite(x)&&x>=0&&x<=1);
  for(let i=0;i<idx.length;i+=3){
   assert(idx[i]<p.length/3&&idx[i+1]<p.length/3&&idx[i+2]<p.length/3);
   const a=idx[i]*3,b=idx[i+1]*3,d=idx[i+2]*3,ux=p[b]-p[a],uy=p[b+1]-p[a+1],uz=p[b+2]-p[a+2],vx=p[d]-p[a],vy=p[d+1]-p[a+1],vz=p[d+2]-p[a+2];
   const cross=[uy*vz-uz*vy,uz*vx-ux*vz,ux*vy-uy*vx],len=Math.hypot(...cross);
   assert(len>1e-8,r.name+' degenerate');assert((cross[0]*n[a]+cross[1]*n[a+1]+cross[2]*n[a+2])/len>.998,r.name+' normal direction');
  }
  tris+=idx.length/3;g.dispose();mesh.material.dispose();
 }
 const digest=hash.digest('hex');assert.equal(digest,r.geometrySHA256);assert(!unique.has(digest),r.name+' duplicate geometry');unique.add(digest);assert.equal(tris,r.triangles);
 const spec=byPath.get('assets/library/buildings/urban-housing-134/'+r.glb);assert(spec,r.name+' not registered');
 assert.equal(spec.entrance.x,r.entrance.x);assert.equal(spec.entrance.z,r.entrance.z);assert.equal(spec.modelScale||1,1);assert.equal(spec.walkSurface,null);
 assert.equal(S.profileForAsset(spec).templateType,r.interiorType);assert.equal(r.entrance.y,0,r.name+' must ground portal');
 const lesson=place(spec,(r.number%4)*90),entry=S.resolve(lesson,'urban-fixture');assert(entry);assert(S.outdoorWalkable(lesson,L.worldFor(lesson),entry.outside.x,entry.outside.z));
 lessons.push(lesson);
 for(const p of[r.preview,r.frontPreview,r.sidePreview])assert.equal(fs.readFileSync(path.join(root,p)).subarray(1,4).toString('ascii'),'PNG');
 typeCounts[r.typeNumber]=(typeCounts[r.typeNumber]||0)+1;results.push({number:r.number,typeNumber:r.typeNumber,name:r.name,id:spec.id,triangles:tris,bytes:bytes.length,geometry:'pass',catalog:'pass',groundPlacement:'pass',jsonRestore:'pass',entryProfile:entry.profile.id,rotation:lesson.assets[0].rotation,displayScale:lesson.assets[0].scale});
 if(results.length%20===0)console.log('GEOMETRY/PLACEMENT '+results.length+'/134');
}
for(const t of plan.types)assert.equal(typeCounts[t.typeNumber],t.variantCount,t.typeName+' original plan count');assert.equal(unique.size,134);
// Exercise authoritative enter_prepare/commit/return/exit for every new building.
let now=10000;const model=new Classroom(new Store(null,{memory:true}),{now:()=>now,randomInt:()=>0});
const teacher=model.register({username:'urban.synthetic.teacher',name:'합성 교사',pass:'Urban-134-synthetic-password'}).actor;
const cls=model.createClass(teacher,{title:'도시 주거 합성 검증',names:['합성1','합성2']});
const actor=model.join({classCode:cls.code,studentCode:cls.students[0].code}).actor;model.connect(actor,'urban-synthetic-tab');let saved;
for(let i=0;i<lessons.length;i++){
 const l=lessons[i];saved=saved?model.saveLesson(teacher,saved.id,l,saved.version):model.createLesson(teacher,l);
 const started=model.start(teacher,{classId:cls.id,lessonId:saved.id,practice:true,mode:'explore'}),raw=model.data.runs[started.run.id],entry=S.resolve(l,'urban-fixture');Object.assign(raw.actors[actor.id],entry.outside);
 const send=(action,data={})=>{now+=200;const a=raw.actors[actor.id];return model.command(actor,{classId:cls.id,runId:raw.id,requestId:crypto.randomUUID(),action,seq:a.lastSeq+1,spaceEpoch:a.spaceEpoch,...data},'urban-synthetic-tab')};
 const prepared=send('enter_prepare',{instanceId:'urban-fixture'});assert.equal(prepared.profileId,entry.profile.id);send('enter_commit',{token:prepared.token});assert.equal(raw.actors[actor.id].spaceId,'interior:urban-fixture');
 assert(S.interiorWalkable(entry.profile,raw.actors[actor.id].x,raw.actors[actor.id].z));send('return_to_entry');send('exit');assert.equal(raw.actors[actor.id].spaceId,'outdoor');
 model.control(teacher,{classId:cls.id,runId:raw.id,action:'end'});results[i].authoritativeEntryExit='pass';
 if((i+1)%20===0)console.log('SERVER ENTRY/EXIT '+(i+1)+'/134');
}
const baseline=read(path.join(run,'preservation-baseline.json'));let preserved=0;
const excludedPrefixes=['assets/library/buildings/landmarks-64/'];
for(const prior of baseline.files){if(excludedPrefixes.some(p=>prior.path.startsWith(p)))continue;assert.equal(sha(fs.readFileSync(path.join(game,prior.path))),prior.sha256,'existing file changed '+prior.path);preserved++;}
function catalogRows(c){return (c.assets||[]).map(a=>Array.isArray(a)?Object.fromEntries(c.fields.map((f,i)=>[f,a[i]])):a);}
const old=catalogRows(baseline.catalog),current=catalogRows(read(path.join(game,'assets/asset-catalog.json')));
const ids=new Map(current.map(a=>[a.path||a.glb?.url||a.package?.path,a.id]));let idsPreserved=0;
for(const prior of old){const oldPath=prior.path||prior.glb?.url||prior.package?.path;assert(oldPath&&prior.id,'baseline catalogue must contain actual path/id');if(excludedPrefixes.some(p=>oldPath.startsWith(p)))continue;assert.equal(ids.get(oldPath),prior.id,'existing catalogue ID changed '+prior.id);idsPreserved++;}
// Compare actual POSITION streams, not names or file-level hashes, with all prior GLBs.
function rawGeometryHash(bytes){
 const doc=JSON.parse(bytes.subarray(20,20+bytes.readUInt32LE(12)).toString('utf8'));let offset=12,bin;
 while(offset+8<=bytes.length){const length=bytes.readUInt32LE(offset),type=bytes.readUInt32LE(offset+4);if(type===0x004e4942)bin=bytes.subarray(offset+8,offset+8+length);offset+=8+length;}
 const hash=crypto.createHash('sha256');
 for(const m of doc.meshes||[])for(const prim of m.primitives||[]){const a=doc.accessors[prim.attributes.POSITION],b=doc.bufferViews[a.bufferView];if(a.componentType!==5126||a.type!=='VEC3')return null;const start=(b.byteOffset||0)+(a.byteOffset||0),stride=b.byteStride||12;if(stride===12)hash.update(bin.subarray(start,start+a.count*12));else for(let i=0;i<a.count;i++)hash.update(bin.subarray(start+i*stride,start+i*stride+12));}
 return hash.digest('hex');
}
let priorGeometryCompared=0;
for(const prior of baseline.files){if(excludedPrefixes.some(p=>prior.path.startsWith(p)))continue;const digest=rawGeometryHash(fs.readFileSync(path.join(game,prior.path)));if(!digest)continue;assert(!unique.has(digest),'new exact mesh duplicates prior '+prior.path);priorGeometryCompared++;}
assert.equal((fs.readFileSync(path.join(root,'gallery.html'),'utf8').match(/<article /g)||[]).length,134);
const report={pass:true,count:134,typeCount:40,uniqueGeometry:134,authoritativeEntries:134,authoritativeExits:134,existingFilesPreserved:preserved,existingIdsPreserved:idsPreserved,existingPositionStreamsCompared:priorGeometryCompared,concurrentlyOwnedExclusions:excludedPrefixes,totalTriangles:results.reduce((n,r)=>n+r.triangles,0),totalBytes:results.reduce((n,r)=>n+r.bytes,0),scope:'synthetic memory store only; shared single-floor interiors; no exterior stair/deck walkSurface or multi-floor interior claim',checks:results};
fs.writeFileSync(path.join(run,'validation-report.json'),JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify({...report,checks:undefined}));
