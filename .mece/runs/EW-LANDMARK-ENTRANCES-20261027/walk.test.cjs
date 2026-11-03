'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const game=path.resolve(__dirname,'../../../experiments/eduworld-3d-prototype');
const A=require(path.join(game,'src/assets.js')),S=require(path.join(game,'src/spaces.js')),L=require(path.join(game,'src/lessons.js')),M=require(path.join(game,'src/map.js'));
const {Classroom}=require(path.join(game,'server/classroom.cjs')),{Store}=require(path.join(game,'server/store.cjs'));
const spec=A.list().find(s=>s.sourceAssetId==='ew3d-landmark-her-09-v1');
function setup(rotation=0,scale=1){
 const l=L.defaultLesson();l.map={...M.defaults(),shape:'rectangle',relief:'flat',elevation:0,roadMode:'manual',roadGraph:{version:1,nodes:[{id:'west',x:-96,z:0},{id:'spawn',x:0,z:0},{id:'east',x:96,z:0}],segments:[{id:'w',from:'west',to:'spawn'},{id:'e',from:'spawn',to:'east'}]}};l.landmarks=l.landmarks.map((p,i)=>({...p,x:-60+i*24,z:0}));l.features=[];l.assets=[{id:'pavilion',assetId:spec.id,type:'building',x:36,z:36,rotation,scale}];delete l.interiors;delete l.interiorsVersion;
 const lesson=L.validate(l),world=L.worldFor(lesson),asset=lesson.assets[0],ground=M.heightAt(world,asset.x,asset.z);return{lesson,world,asset,ground,base:ground+.02,profile:spec.walkSurface,actor:{...S.walkEntryFor(lesson,world,asset.id),spaceId:'outdoor'}};
}
function go(f,x,z){return S.moveActor(f.lesson,f.world,f.actor,S.transform(f.asset,{x,z}));}
function climb(f){const s=f.profile.stairs,x=(s.minX+s.maxX)/2;for(let z=s.maxZ+.75;z>=s.minZ-.3;z-=.055)assert(go(f,x,z),'climb rejected '+z);return f.actor.y;}
test('each rotation/scale climbs the real treads, reaches the deck and descends to ground',()=>{
 assert(spec.walkSurface);const T=require(path.join(game,'vendor/three.min.js'));global.THREE=T;require(path.join(game,'src/glb-loader.js'));
 const file=fs.readFileSync(path.join(game,spec.glb.url)),parsed=EduGLBLoader.parse(file.buffer.slice(file.byteOffset,file.byteOffset+file.byteLength));
 for(const rotation of[0,45,90,180,270])for(const scale of[.6,1,1.25]){
  const f=setup(rotation,scale),s=f.profile.stairs,heights=new Set();
  parsed.scene.position.set(f.asset.x,f.base,f.asset.z);parsed.scene.rotation.y=rotation*Math.PI/180;parsed.scene.scale.setScalar(scale);parsed.scene.updateMatrixWorld(true);
  for(let z=s.maxZ+.75;z>=s.minZ-.3;z-=.055){assert(go(f,0,z),'up '+rotation+' '+scale+' '+z);heights.add(Math.round((f.actor.y-f.base)/scale*1000));
   if(z<s.maxZ-.01&&z>s.minZ+.01){const ray=new T.Raycaster(new T.Vector3(f.actor.x,f.actor.y+.025,f.actor.z),new T.Vector3(0,-1,0),0,.08);assert(ray.intersectObject(parsed.scene,true).length,'feet above real tread');}
  }
  assert(heights.size>=20);assert(Math.abs(f.actor.y-(f.base+s.height*scale))<.001);
  assert(S.walkLocation(f.lesson,f.world,f.actor).includes('마루'));
  for(let z=s.minZ-.25;z<=s.maxZ+.75;z+=.055)assert(go(f,0,z),'down '+rotation+' '+scale+' '+z);
  assert(Math.abs(f.actor.y-f.ground)<.001);
 }
 for(const mesh of parsed.meshes){mesh.geometry.dispose();mesh.material.dispose()}
});
test('ground actors do not snap to the deck or enter a solid stair halfway up',()=>{
 const f=setup(),d=f.profile.deck,s=f.profile.stairs;
 let p=S.transform(f.asset,{x:0,z:(d.minZ+d.maxZ)/2});Object.assign(f.actor,p,{y:f.ground});
 assert(go(f,.1,(d.minZ+d.maxZ)/2));assert.equal(f.actor.y,f.ground);
 p=S.transform(f.asset,{x:1.3,z:(s.minZ+s.maxZ)/2});Object.assign(f.actor,p,{y:f.ground});
 assert.equal(go(f,.75,(s.minZ+s.maxZ)/2),false);assert.equal(f.actor.y,f.ground);
});
test('upper edges and columns block movement, and actor height survives JSON restore',()=>{
 const f=setup();climb(f);const d=f.profile.deck;assert(go(f,0,d.maxZ-2));
 for(let x=.05;x<9;x+=.05)go(f,x,d.maxZ-2);
 assert(S.local(f.asset,f.actor).x<=d.maxX-S.RADIUS+.001);assert(Math.abs(f.actor.y-(f.base+d.height))<.001);
 assert.equal(go(f,d.maxX+1,d.maxZ-2),false);
 const restored=L.validate(JSON.parse(JSON.stringify(f.lesson))),actor=JSON.parse(JSON.stringify(f.actor));
 assert.equal(S.surfaceHeight(restored,L.worldFor(restored),actor),f.actor.y);
});
test('authoritative classroom movement ascends/descends, rejects forged height and retains shared world identity',()=>{
 for(const mode of ['explore','lesson']){
 const f=setup(180,1);let now=100000;const store=new Store(null,{memory:true}),model=new Classroom(store,{now:()=>now,randomInt:()=>0});
 const teacher=model.register({username:'stairs.synthetic',name:'합성 교사',pass:'Synthetic-stairs-only-password'}).actor;
 const row=model.createClass(teacher,{title:'합성 계단 학급',names:['합성 학생1','합성 학생2']}),students=row.students.map(s=>model.join({classCode:row.code,studentCode:s.code}).actor),student=students[mode==='explore'?0:1],tab=mode==='explore'?'stairs-tab':'stairs-tab-2';
 const lesson=model.createLesson(teacher,f.lesson);students.forEach((s,i)=>model.connect(s,i?'stairs-tab-2':'stairs-tab'));const run=model.start(teacher,{classId:row.id,lessonId:lesson.id,practice:true,mode}).run,raw=model.data.runs[run.id],actor=raw.actors[student.id];Object.assign(actor,f.actor);
 function move(z){now+=100;return model.command(student,{classId:row.id,runId:run.id,requestId:crypto.randomUUID(),round:raw.pairs.find(p=>p.members.includes(student.id))?.round,action:'move',spaceEpoch:actor.spaceEpoch,seq:actor.lastSeq+1,x:0,z,y:99999},tab);}
 for(let i=0;i<22;i++)move(1);assert(Math.abs(actor.y-(f.base+f.profile.deck.height))<.01);assert.equal(actor.spaceId,'outdoor');
 for(let i=0;i<26;i++)move(-1);assert(Math.abs(actor.y-f.ground)<.01);assert(actor.y!==99999);
 const saved=JSON.parse(JSON.stringify(model.data));assert.equal(saved.runs[run.id].actors[student.id].y,actor.y);
 }
});
test('other six pilot GLBs and existing catalogue IDs stay stable',()=>{
 const baseline=JSON.parse(fs.readFileSync(path.join(__dirname,'baseline.json'),'utf8'));
 for(const[file,sha]of Object.entries(baseline.hashes))if(!file.includes('CUL-03/')&&!file.includes('HER-09/'))assert.equal(crypto.createHash('sha256').update(fs.readFileSync(path.join(game,file))).digest('hex'),sha);
 const catalogue=JSON.parse(fs.readFileSync(path.join(game,'assets/asset-catalog.json'),'utf8')),paths=new Map(catalogue.assets.map(r=>[r[0],r[15]]));
 assert.equal(catalogue.assetCount,Object.keys(baseline.oldCatalogueIDs).length);
 for(const[id,p]of Object.entries(baseline.oldCatalogueIDs))assert.equal(paths.get(id),p);
});
