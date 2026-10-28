'use strict';
// User-authorised synthetic checks: asset files, temporary fixtures, memory-only Store.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const root=path.resolve(__dirname,'..'),game=path.resolve(root,'../../../..'),project=path.resolve(game,'../..'),run=path.join(project,'.mece/runs/EW-FACILITY-PRODUCTION-20261027');
const read=p=>JSON.parse(fs.readFileSync(p,'utf8').replace(/^\uFEFF/,'')),sha=b=>crypto.createHash('sha256').update(b).digest('hex');
global.THREE=require(path.join(game,'vendor/three.min.js'));require(path.join(game,'src/glb-loader.js'));
const A=require(path.join(game,'src/assets.js')),L=require(path.join(game,'src/lessons.js')),M=require(path.join(game,'src/map.js')),S=require(path.join(game,'src/spaces.js'));
const {Classroom}=require(path.join(game,'server/classroom.cjs')),{Store}=require(path.join(game,'server/store.cjs'));
const manifest=read(path.join(root,'manifest.json')),plan=read(path.join(root,'production-plan.json')),baseline=read(path.join(run,'preservation-baseline.json'));
assert.equal(manifest.assets.length,430);assert.equal(plan.types.length,551);assert.equal(plan.types.filter(x=>x.assetUnit==='한정 부지 세트').length,121);
const byPath=new Map(A.list().filter(x=>x.glb).map(x=>[x.glb.url,x])),unique=new Set(),results=[],lessons=[];
function empty(){let l=L.defaultLesson();l.map={...M.defaults(),shape:'rectangle',relief:'flat',elevation:0,roadMode:'manual',roadGraph:{version:1,nodes:[{id:'north',x:0,z:-80},{id:'south',x:0,z:80}],segments:[{id:'spine',from:'north',to:'south',width:6.4}]}};l.landmarks=[{id:'park',name:'합성 공원',x:0,z:20},{id:'library',name:'합성 도서관',x:0,z:40},{id:'museum',name:'합성 박물관',x:0,z:60}];l.features=[];l.assets=[];delete l.interiors;delete l.interiorsVersion;return l}
function fixture(spec,rotation,scale){let last;
 for(const z of[-18,-30,18,30])for(const x of[-18,-30,18,30]){
  let l=empty();l.assets=[{id:'facility-fixture',assetId:spec.id,type:spec.category==='building'?'building':'prop',x,z,rotation,scale}];
  try{l=L.validate(l);if(spec.category==='building'){l.interiors=S.connect(l,L.worldFor(l),'facility-fixture');l.interiorsVersion=1}return L.validate(JSON.parse(JSON.stringify(l)))}catch(e){last=e}
 }throw Error('Fixture '+spec.id+': '+last?.stack)
}
for(const r of manifest.assets){
 const file=path.join(root,r.glb),bytes=fs.readFileSync(file),meta=read(file.replace(/\.glb$/,'.asset.json'));
 assert.equal(bytes.readUInt32LE(0),0x46546c67);assert.equal(bytes.readUInt32LE(4),2);assert.equal(bytes.readUInt32LE(8),bytes.length);assert.equal(sha(bytes),r.fileSHA256);
 const doc=JSON.parse(bytes.subarray(20,20+bytes.readUInt32LE(12)).toString('utf8'));
 assert.equal(doc.images?.length||0,0);assert.equal(doc.asset.extras.metersPerGameUnit,null);assert.equal(doc.asset.extras.researchId,r.researchId);assert.equal(meta.isPlacementSet,false);assert.equal(meta.walkSurface,null);
 assert.equal(doc.asset.extras.upAxis,'+Y');assert.equal(doc.asset.extras.frontAxis,'+Z');assert(doc.materials.every(m=>(m.alphaMode||'OPAQUE')==='OPAQUE'));
 const parsed=EduGLBLoader.parse(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength)),bounds=new THREE.Box3().setFromObject(parsed.scene);
 assert(Math.abs(bounds.min.y)<.00025,r.name+' ground');assert(Math.abs(bounds.min.x+bounds.max.x)<.00025,r.name+' X centre');assert(Math.abs(bounds.min.z+bounds.max.z)<.00025,r.name+' Z centre');
 for(const[axis,dim]of[['x','width'],['y','height'],['z','depth']])assert(Math.abs(bounds.max[axis]-bounds.min[axis]-r.dimensions[dim])<.00035,r.name+' dimensions');
 let triangles=0;const hash=crypto.createHash('sha256');
 for(const mesh of parsed.meshes){const g=mesh.geometry,p=g.attributes.position.array,n=g.attributes.normal.array,c=g.attributes.color.array,idx=g.index.array;hash.update(Buffer.from(p.buffer,p.byteOffset,p.byteLength));
  for(const v of p)assert(Number.isFinite(v));for(const v of n)assert(Number.isFinite(v));for(const v of c)assert(Number.isFinite(v)&&v>=0&&v<=1);
  assert(!mesh.material.transparent&&mesh.material.opacity===1&&mesh.material.depthTest&&mesh.material.depthWrite,r.name+' opaque depth');
  for(let i=0;i<idx.length;i+=3){let a=idx[i]*3,b=idx[i+1]*3,d=idx[i+2]*3;assert(Math.max(a,b,d)+2<p.length);const ux=p[b]-p[a],uy=p[b+1]-p[a+1],uz=p[b+2]-p[a+2],vx=p[d]-p[a],vy=p[d+1]-p[a+1],vz=p[d+2]-p[a+2],cross=[uy*vz-uz*vy,uz*vx-ux*vz,ux*vy-uy*vx],len=Math.hypot(...cross);assert(len>1e-8,r.name+' degenerate');assert((cross[0]*n[a]+cross[1]*n[a+1]+cross[2]*n[a+2])/len>.997,r.name+' normals')}
  triangles+=idx.length/3;g.dispose();mesh.material.dispose();
 }
 const digest=hash.digest('hex');assert.equal(digest,r.geometrySHA256);assert(!unique.has(digest),'duplicate '+r.name);unique.add(digest);assert.equal(triangles,r.triangles);
 const spec=byPath.get(r.gamePath);assert(spec,r.name+' registration');assert.equal(spec.sourceAssetId,r.assetId);assert.equal(spec.category,r.catalogueCategory==='building'?'building':'prop');
 assert.equal(spec.libraryGroup,r.catalogueCategory==='building'?'건물':r.catalogueCategory==='interior-module'?'실내 가구·소품':'거리 시설물');
 assert.equal(spec.walkSurface,null);assert.equal(spec.modelScale||1,1);
 let l;
 for(const rot of[0,90,180,270])for(const scale of[1,.6])l=fixture(spec,rot,scale);
 if(spec.category==='building'){
  assert.equal(spec.entrance.x,r.entrance.x);assert.equal(spec.entrance.z,r.entrance.z);assert.equal(S.profileForAsset(spec).templateType,r.interiorType);assert.equal(r.entrance.y,0);
  const e=S.resolve(l,'facility-fixture');assert(e&&S.outdoorWalkable(l,L.worldFor(l),e.outside.x,e.outside.z));lessons.push({lesson:l,row:r});
 }else assert.equal(S.profileForAsset(spec),null);
 for(const key of['preview','frontPreview','sidePreview'])assert.equal(fs.readFileSync(path.join(root,r[key])).subarray(1,4).toString('ascii'),'PNG');
 assert(fs.existsSync(file.replace(/\.glb$/,'.DESIGN.md')));results.push({id:r.researchId,name:r.name,category:spec.category,group:spec.libraryGroup,triangles,geometry:'pass',catalog:'pass',placementRotations:4,placementScales:2,restore:'pass'});
 if(results.length%50===0)console.log('GEOMETRY/CATALOG/PLACEMENT '+results.length+'/430');
}
assert.equal(lessons.length,250);
let now=10000;
for(let i=0;i<lessons.length;i++){
 // Each facility gets a fresh isolated memory fixture; respect the product's archive limit.
 const model=new Classroom(new Store(null,{memory:true}),{now:()=>now,randomInt:()=>0}),teacher=model.register({username:'facility.synthetic.teacher',name:'합성 교사',pass:'Facility-430-Synthetic-Password'}).actor;
 const cls=model.createClass(teacher,{title:'시설430 합성검증',names:['합성1','합성2']}),actor=model.join({classCode:cls.code,studentCode:cls.students[0].code}).actor;model.connect(actor,'facility-synthetic');
 const{lesson:l,row:r}=lessons[i];let saved=model.createLesson(teacher,l);saved=model.saveLesson(teacher,saved.id,l,saved.version);const started=model.start(teacher,{classId:cls.id,lessonId:saved.id,practice:true,mode:'explore'}),raw=model.data.runs[started.run.id],e=S.resolve(l,'facility-fixture');Object.assign(raw.actors[actor.id],e.outside);
 const send=(action,data={})=>{now+=200;const a=raw.actors[actor.id];return model.command(actor,{classId:cls.id,runId:raw.id,requestId:crypto.randomUUID(),action,seq:a.lastSeq+1,spaceEpoch:a.spaceEpoch,...data},'facility-synthetic')};
 const prepared=send('enter_prepare',{instanceId:'facility-fixture'});assert.equal(prepared.profileId,e.profile.id);send('enter_commit',{token:prepared.token});assert.equal(raw.actors[actor.id].spaceId,'interior:facility-fixture');assert(S.interiorWalkable(e.profile,raw.actors[actor.id].x,raw.actors[actor.id].z));send('return_to_entry');send('exit');assert.equal(raw.actors[actor.id].spaceId,'outdoor');model.control(teacher,{classId:cls.id,runId:raw.id,action:'end'});
 results.find(x=>x.id===r.researchId).authoritativeEntryExit='pass';if((i+1)%40===0)console.log('MEMORY SERVER ENTRY '+(i+1)+'/250');
}
function rawGeometryHash(bytes){const doc=JSON.parse(bytes.subarray(20,20+bytes.readUInt32LE(12)).toString('utf8'));let offset=12,bin;while(offset+8<=bytes.length){const n=bytes.readUInt32LE(offset),type=bytes.readUInt32LE(offset+4);if(type===0x004e4942)bin=bytes.subarray(offset+8,offset+8+n);offset+=8+n}const hash=crypto.createHash('sha256');for(const m of doc.meshes||[])for(const pr of m.primitives||[]){const a=doc.accessors[pr.attributes.POSITION],b=doc.bufferViews[a.bufferView];if(a.componentType!==5126||a.type!=='VEC3')return null;const start=(b.byteOffset||0)+(a.byteOffset||0),stride=b.byteStride||12;if(stride===12)hash.update(bin.subarray(start,start+a.count*12));else for(let i=0;i<a.count;i++)hash.update(bin.subarray(start+i*stride,start+i*stride+12))}return hash.digest('hex')}
let preserved=0;for(const prior of baseline.files){const bytes=fs.readFileSync(path.join(game,prior.path));assert.equal(sha(bytes),prior.sha256,'existing file '+prior.path);assert(!unique.has(rawGeometryHash(bytes)),'new model duplicates previous geometry '+prior.path);preserved++}
const rows=c=>(c.assets||[]).map(x=>Array.isArray(x)?Object.fromEntries(c.fields.map((f,i)=>[f,x[i]])):x),current=new Map(rows(read(path.join(game,'assets/asset-catalog.json'))).map(x=>[x.path,x.id]));let idsPreserved=0;for(const p of rows(baseline.catalog)){assert.equal(current.get(p.path),p.id,'existing id '+p.id);idsPreserved++}
const mapping=read(path.join(root,'original-plan-mapping.json'));assert.equal(mapping.length,551);assert.equal(new Set(mapping.map(x=>x.id)).size,551);assert.equal(new Set(mapping.map(x=>x.proposedAssetId)).size,551);for(const r of plan.types.filter(x=>x.assetUnit==='한정 부지 세트'))assert(!fs.existsSync(path.join(game,r.plannedPath)),'unapproved set created');
const report={pass:true,count:430,buildings:250,interiorModules:80,outdoorEquipment:100,uniquePositionStreams:430,placementCases:3440,authoritativeEntryExit:250,existingFilesPreserved:preserved,existingIdsPreserved:idsPreserved,pendingSetsUncreated:121,totalTriangles:manifest.assets.reduce((n,r)=>n+r.triangles,0),totalBytes:manifest.assets.reduce((n,r)=>n+r.bytes,0),checks:results};fs.writeFileSync(path.join(run,'validation-report.json'),JSON.stringify(report,null,2));console.log(JSON.stringify({...report,checks:undefined}));
