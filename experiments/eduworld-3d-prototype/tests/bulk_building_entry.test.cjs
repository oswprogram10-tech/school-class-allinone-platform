'use strict';
// User approved synthetic validation additions and execution on 2026-10-26.
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const A=require('../src/assets.js'),S=require('../src/spaces.js'),L=require('../src/lessons.js'),M=require('../src/map.js');
const {Classroom}=require('../server/classroom.cjs'),{Store}=require('../server/store.cjs');
const ROOT=path.resolve(__dirname,'..'),buildings=A.list().filter(spec=>spec.glb&&spec.category==='building'&&spec.interiorType!=='none');
function empty(){const lesson=L.defaultLesson();lesson.map={...M.defaults(),shape:'rectangle',relief:'flat',elevation:0};lesson.assets=[];lesson.features=[];delete lesson.interiors;delete lesson.interiorsVersion;return lesson;}
function place(specs){
 let lesson=empty();const spots=[];for(let z=-66;z<=66;z+=12)for(let x=-66;x<=66;x+=12)if(Math.hypot(x,z)>=14)spots.push({x,z});spots.sort((a,b)=>Math.hypot(a.x,a.z)-Math.hypot(b.x,b.z)||a.z-b.z||a.x-b.x);
 for(const [i,spec]of specs.entries()){
  let added=false;for(const scale of [.6,.5,.4]){for(const point of spots){const asset={id:'bulk-building-'+i,assetId:spec.id,type:'building',...point,rotation:i%4*90,scale};
   try{const next=L.validate({...lesson,assets:[...lesson.assets,asset]}),interiors=S.connect(next,L.worldFor(next),asset.id);lesson=L.validate({...next,interiorsVersion:1,interiors});added=true;break;}catch(e){if(!/ASSET|INTERIOR/.test(e.message))throw e;}}if(added)break;}
  assert(added,'no valid synthetic placement for '+spec.name);
 }
 return lesson;
}
test('every building maps to a room and library-folder names cannot misclassify unrelated buildings',()=>{
 assert(buildings.length>=175);for(const spec of buildings)assert(S.profileForAsset(spec)?.glb,spec.id);
 for(const spec of A.list().filter(x=>x.category!=='building'))assert.equal(S.profileForAsset(spec),null);
 const mapped=text=>S.profileForAsset({...A.get('glb:cottage'),id:'fixture:classification',name:text,sourceAssetId:text,englishName:text,package:{path:'assets/library/'+text+'.glb'}}).templateType;
 for(const [text,expected]of [['bld-res-minka','home'],['bld-com-bakery','cafe'],['bld-com-market','shop'],['bld-civ-firestation','office'],['bld-trn-station','transport'],['bld-med-clinic','clinic'],['bld-edu-school','learning'],['bld-civ-library','library'],['bld-civ-museum','culture'],['bld-ind-factory','workshop'],['bld-res-riad','courtyard'],['clock-tower','hall']])assert.equal(mapped(text),expected,text);
});

test('explicit open structures opt out of interior inference and bulk binding',()=>{
 const source={...A.get('glb:cottage'),id:'fixture:open-platform',name:'열린 정류장',interiorType:'none'};
 assert.equal(S.profileForAsset(source),null);
 for(const spec of A.list().filter(x=>x.interiorType==='none'))assert.equal(S.profileForAsset(spec),null,spec.name);
});
test('62 authored housing entrances survive compact catalog registration and display scale',()=>{
 const dir=path.join(ROOT,'assets/library/buildings/regional-housing-62');let count=0;
 function walk(folder){for(const file of fs.readdirSync(folder,{withFileTypes:true})){const full=path.join(folder,file.name);if(file.isDirectory())walk(full);else if(file.name.endsWith('.asset.json')){
  const meta=JSON.parse(fs.readFileSync(full,'utf8').replace(/^\uFEFF/,''));if(!meta.entrance)continue;
  const modelPath=path.relative(ROOT,full.replace(/\.asset\.json$/,'.glb')).split(path.sep).join('/'),spec=buildings.find(x=>x.glb.url===modelPath);assert(spec,modelPath);
  assert.equal(spec.entrance.x,Math.round(meta.entrance.x*(spec.modelScale||1)*1e6)/1e6);assert.equal(spec.entrance.z,Math.round(meta.entrance.z*(spec.modelScale||1)*1e6)/1e6);count++;
 }}}
 walk(dir);assert.equal(count,62);
});
test('shared rooms have 30 unique reachable spawns and an open route to their exit',()=>{
 const templates=Object.values(S.PROFILES).filter(p=>p.templateType);assert.equal(templates.length,12);
 for(const p of templates){
  const starts=Array.from({length:30},(_,i)=>S.spawn(p,i));assert.equal(new Set(starts.map(v=>v.x+','+v.z)).size,30,p.id);
  const step=.25,cols=Math.floor(p.width/step),rows=Math.floor(p.depth/step),cell=(x,z)=>({x:-p.width/2+x*step,z:-p.depth/2+z*step}),reachable=new Set(),queue=[];
  for(let z=0;z<=rows;z++)for(let x=0;x<=cols;x++){const q=cell(x,z);if(Math.hypot(q.x-p.exit.x,q.z-p.exit.z)<.4&&S.interiorWalkable(p,q.x,q.z)){const k=x+','+z;reachable.add(k);queue.push([x,z]);}}
  for(let head=0;head<queue.length;head++){const [x,z]=queue[head];for(const [dx,dz]of [[1,0],[-1,0],[0,1],[0,-1]]){const xx=x+dx,zz=z+dz,k=xx+','+zz;if(xx<0||xx>cols||zz<0||zz>rows||reachable.has(k))continue;const q=cell(xx,zz);if(S.interiorWalkable(p,q.x,q.z)){reachable.add(k);queue.push([xx,zz]);}}}
  for(const start of starts){assert(S.interiorWalkable(p,start.x,start.z));assert(queue.some(([x,z])=>{const q=cell(x,z);return Math.hypot(q.x-start.x,q.z-start.z)<.4;}),p.id+' isolated spawn');}
 }
});
test('every catalogue building can bind to its authored or inferred entrance on a synthetic map',()=>{
 const started=performance.now();for(const spec of buildings){const lesson=place([spec]),entry=S.resolve(lesson,lesson.assets[0].id);assert(entry,spec.name);assert(S.outdoorWalkable(lesson,L.worldFor(lesson),entry.outside.x,entry.outside.z));assert.equal(S.profileForAsset(spec).id,entry.profile.id);}
 console.log('BULK_ENTRY_CATALOG '+JSON.stringify({buildings:buildings.length,templates:12,elapsedMs:Math.round(performance.now()-started)}));
});
test('batch connection preserves the input, reports an inaccessible door, and is idempotent',()=>{
 const specs=buildings.filter(x=>S.profileForAsset(x).id==='shared-home').slice(0,2),lesson=place(specs),world={...L.worldFor(lesson)},first=S.resolve(lesson,lesson.assets[0].id);
 delete lesson.interiors;delete lesson.interiorsVersion;const original=JSON.stringify(lesson);
 M.attachWater(world,{rivers:[],lakes:[{x:first.outside.x,z:first.outside.z,radius:2,shape:'round'}]});
 const result=S.connectAll(lesson,world);assert.equal(JSON.stringify(lesson),original);assert.equal(result.connected.length,1);assert.equal(result.failed.length,1);assert.equal(result.failed[0].instanceId,first.asset.id);
 const again=S.connectAll({...lesson,interiors:result.interiors},world);assert.equal(again.connected.length,0);assert.equal(again.existing.length,1);assert.equal(again.failed.length,1);
});
test('manual side entrances persist with safe world clearance and reject faraway coordinates or wrong room types',()=>{
 const source=buildings.find(x=>S.profileForAsset(x).id==='shared-home'),lesson=place([source]),asset=lesson.assets[0],spec=A.get(asset.assetId),override={x:spec.collision.width/2,z:0,normalX:1,normalZ:0};
 asset.scale=.4;
 lesson.interiors=S.connect(lesson,L.worldFor(lesson),asset.id,null,override);const checked=L.validate(JSON.parse(JSON.stringify(lesson))),entry=S.resolve(checked,asset.id),local=S.local(asset,entry.outside);
 assert(Math.abs((local.x-spec.collision.width/2)*asset.scale-1.05)<.001);assert.equal(entry.binding.entrance.normalX,1);assert.equal(entry.entrance.source,'manual');
 assert.throws(()=>S.connect(checked,L.worldFor(checked),asset.id,null,{...override,x:1e6}),/INTERIOR_ENTRANCE_INVALID/);
 assert.throws(()=>S.normalize(checked,{bindings:[{...entry.binding,profileId:'shared-clinic'}]},1,L.worldFor(checked)),/INTERIOR_ASSET_MISMATCH/);
});
test('different building models share a template while authoritative entry and exit isolate their instances',()=>{
 const specs=buildings.filter(x=>S.profileForAsset(x).id==='shared-home').slice(0,2),input=place(specs);let now=10000;
 const model=new Classroom(new Store(null,{memory:true}),{now:()=>now,randomInt:()=>0}),teacher=model.register({username:'bulk.teacher',name:'합성 교사',pass:'Bulk-entry-synthetic-password'}).actor;
 const room=model.createClass(teacher,{title:'합성 일괄 출입',names:['합성1','합성2']}),saved=model.createLesson(teacher,input),actors=room.students.map((student,i)=>{const actor=model.join({classCode:room.code,studentCode:student.code}).actor;model.connect(actor,'bulk-tab-'+i);return actor;});
 const run=model.start(teacher,{classId:room.id,lessonId:saved.id,practice:true,mode:'explore'}).run,raw=model.data.runs[run.id];
 function send(i,action,data={}){now+=100;const a=raw.actors[actors[i].id];return model.command(actors[i],{classId:room.id,runId:run.id,requestId:crypto.randomUUID(),action,spaceEpoch:a.spaceEpoch,seq:a.lastSeq+1,...data},'bulk-tab-'+i);}
 for(let i=0;i<2;i++){const entry=S.resolve(input,input.assets[i].id);Object.assign(raw.actors[actors[i].id],entry.outside);const prepared=send(i,'enter_prepare',{instanceId:entry.asset.id});assert.equal(prepared.profileId,'shared-home');send(i,'enter_commit',{token:prepared.token});send(i,'move',{x:1,z:0});}
 const [a,b]=actors.map(x=>raw.actors[x.id]);assert.notEqual(a.spaceId,b.spaceId);assert.equal(S.bySpace(input,a.spaceId).profile.glb,S.bySpace(input,b.spaceId).profile.glb);
 send(0,'return_to_entry');send(0,'exit');assert.equal(a.spaceId,'outdoor');assert(b.spaceId.startsWith('interior:'));assert(S.interiorWalkable(S.bySpace(input,b.spaceId).profile,b.x,b.z));
});
