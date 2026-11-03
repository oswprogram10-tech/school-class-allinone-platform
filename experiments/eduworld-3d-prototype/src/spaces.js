(function(root,factory){const api=factory(typeof module==='object'&&module.exports?require('./map.js'):root.EduMap,typeof module==='object'&&module.exports?require('./assets.js'):root.EduAssets);if(typeof module==='object'&&module.exports)module.exports=api;else root.EduSpaces=api;})(typeof globalThis!=='undefined'?globalThis:this,function(MapGen,Assets){
 'use strict';
 const VERSION=1,RADIUS=.35,ACCESS_WIDTH=1.8,MAX_BINDINGS=200;
 const round=n=>Math.round(n*10000)/10000,clone=x=>JSON.parse(JSON.stringify(x)),fail=c=>{throw Error(c);};
 function profile(id,name,assetId,width,depth,items,courtyard=false){
  const boxes=[{name:'floor',x:0,y:-.12,z:0,width,height:.12,depth,color:'#D7C5A2',solid:false},
   {name:'wall-north',x:0,y:0,z:-depth/2,width,height:3,depth:.15,color:'#EEE4CF',solid:true},
   {name:'wall-west',x:-width/2,y:0,z:0,width:.15,height:3,depth,color:'#EEE4CF',solid:true},
   {name:'wall-east',x:width/2,y:0,z:0,width:.15,height:3,depth,color:'#EEE4CF',solid:true}];
  for(const sign of [-1,1])boxes.push({name:'wall-south-'+(sign<0?'left':'right'),x:sign*(width/4+.3),y:0,z:depth/2,width:width/2-.6,height:3,depth:.15,color:'#EEE4CF',solid:true});
  boxes.push({name:'door-lintel',x:0,y:2.7,z:depth/2,width:1.2,height:.3,depth:.15,color:'#CCB894',solid:false});
  items.forEach((item,i)=>boxes.push({name:item.name||'furniture-'+i,y:0,height:.8,color:'#B89B73',solid:true,...item}));
  return {id,name,assetId,version:1,width,depth,height:3,spawn:{x:0,y:0,z:depth/2-.9},exit:{x:0,z:depth/2-.48},exitRadius:.95,glb:'assets/interiors/'+id+'-v1.glb',courtyard,boxes};
 }
 const PROFILES={
  'pilot-library':profile('pilot-library','도서관 체험 실내','glb:library-neighborhood',5.8,5.8,[
   {name:'shelf-left',x:-2.35,z:-.6,width:.45,depth:2.6,height:1.8,color:'#A68C67'},
   {name:'shelf-back',x:0,z:-2.35,width:2.6,depth:.4,height:1.8,color:'#A68C67'},
   {name:'reading-table',x:.9,z:-.3,width:1.15,depth:.9,height:.75,color:'#CAB382'},
   {name:'counter',x:2.3,z:1.3,width:.45,depth:1.0,height:.9,color:'#90ACA0'}]),
  'pilot-home':profile('pilot-home','주택 체험 실내','glb:cottage',4.9,4.7,[
   {name:'bed',x:-1.4,z:-1.2,width:1.1,depth:1.7,height:.5,color:'#A8C9C0'},
   {name:'kitchen',x:1.55,z:-1.8,width:1.2,depth:.55,height:.9,color:'#E0CEAF'},
   {name:'table',x:1.25,z:.1,width:.8,depth:.7,height:.7,color:'#BCA279'}]),
  'pilot-courtyard':profile('pilot-courtyard','중정 주택 체험 실내','glb:regional-hanok-004',4.9,5,[
   {name:'garden',x:0,z:-.15,width:1.15,depth:1.2,height:.35,color:'#9CA977'},
   {name:'bench',x:-1.8,z:-1.2,width:.4,depth:1.3,height:.5,color:'#BDA06F'},
   {name:'cabinet',x:1.7,z:-1.8,width:.9,depth:.45,height:1.4,color:'#BD9F74'}],true)
 };
 // One rendered room per function; placed buildings still have separate space IDs.
 function table(name,x,z,width=1.5,depth=.9,color='#C6AA7D'){
  const parts=[{name:name+'-top',x,z,y:.72,width,depth,height:.12,color,solid:true}];
  for(const dx of [-1,1])for(const dz of [-1,1])parts.push({name:name+'-leg-'+dx+'-'+dz,x:x+dx*(width/2-.12),z:z+dz*(depth/2-.12),width:.12,depth:.12,height:.72,color:'#967E5F',solid:false});
  return parts;
 }
 function shelf(name,x,z,width=1.8,depth=.45){
  const parts=[{name:name+'-case',x,z,width,depth,height:1.85,color:'#B49B77'}];
  for(let row=0;row<3;row++)for(let col=0;col<5;col++)parts.push({name:name+'-book-'+row+'-'+col,x:x-width/2+.17+col*(width-.3)/5,z:z+depth/2+.015,y:.22+row*.5,width:(width-.4)/5,depth:.05,height:.35,color:['#91AC9B','#B9866D','#CABA83','#8EA7BC','#B9A3BE'][col],solid:false});
  return parts;
 }
 function bench(name,x,z,width=1.8){return[{name:name+'-seat',x,z,y:.38,width,depth:.55,height:.15,color:'#A4B7A4'},
  {name:name+'-back',x,z:z-.23,y:.5,width,depth:.1,height:.45,color:'#8CA590'},
  {name:name+'-base',x,z,width:width-.25,depth:.4,height:.38,color:'#9D8C72',solid:false}];}
 function template(type,name,width,depth,items,floor='#D7C5A2',courtyard=false){
  const p=profile('shared-'+type,name,null,width,depth,items,courtyard);p.templateType=type;
  p.boxes[0].color=floor;PROFILES[p.id]=p;
 }
 template('home','주거 실내',7,7,[
  {name:'bed-base',x:-2,z:-1.7,width:1.5,depth:2.1,height:.3,color:'#AF9879'},
  {name:'bed-cover',x:-2,z:-1.7,y:.3,width:1.48,depth:2.05,height:.2,color:'#ACC9C0',solid:false},
  {name:'bed-pillow',x:-2,z:-2.4,y:.5,width:1.15,depth:.45,height:.14,color:'#F1E8D4',solid:false},
  {name:'kitchen',x:2.4,z:-2.8,width:1.7,depth:.65,height:.85,color:'#DFCEAF'},
  ...table('dining',-2,1.2,1.4,.9),...shelf('cabinet',2.65,-.8,1.1,.45)]);
 template('courtyard','마당·중정 주거 실내',9,9,[
  {name:'garden-border',x:0,z:-.6,width:2.2,depth:2.2,height:.22,color:'#A99474'},
  {name:'garden',x:0,z:-.6,y:.22,width:2,depth:2,height:.15,color:'#A7B68A',solid:false},
  ...bench('garden-seat',-2.9,0,2),...table('tea',2.8,1.1,1.4,.9),...shelf('storage',2.4,-3.5,2,.5)],'#D8CEAF',true);
 template('shop','상점 실내',8,8,[...shelf('shelf-left',-2.7,-1.1,1.5,.55),...shelf('shelf-right',2.7,-1.1,1.5,.55),
  {name:'sales-counter',x:2.1,z:2.4,width:2,depth:.7,height:.9,color:'#A8BBB0'},
  ...table('display',-2.4,1.6,1.3,1),...shelf('back-stock',0,-3.3,2.7,.5)],'#D7D2BA');
 template('cafe','식당·카페 실내',9,8,[...table('table-left',-2.6,.4),...table('table-right',2.6,.4),
  ...bench('seat-left',-2.6,-.6,1.7),...bench('seat-right',2.6,-.6,1.7),
  {name:'kitchen-counter',x:0,z:-3.2,width:5,depth:.65,height:.9,color:'#B3C2B3'},
  {name:'service-cabinet',x:-3.5,z:2.1,width:.6,depth:1.4,height:1.35,color:'#C6AB87'}]);
 template('learning','학교·교육 실내',10,9,[...table('desk-a',-2.4,1.1),...table('desk-b',2.4,1.1),...table('desk-c',-2.4,-1.2),...table('desk-d',2.4,-1.2),
  {name:'board',x:0,z:-4.32,y:1,width:4,depth:.08,height:1.3,color:'#678D7B',solid:false},
  ...table('teacher',-2.6,-3,1.9,.7),...shelf('learning-shelf',3.6,-3.5,1.5,.5)],'#D5CEAD');
 template('library','도서관·열람 실내',10,9,[...shelf('books-left',-3.6,-2,2.2,.55),...shelf('books-right',3.6,-2,2.2,.55),...shelf('books-back',0,-3.8,3.6,.5),
  ...table('reading-a',-2.6,1,1.8,1.2),...table('reading-b',2.6,1,1.8,1.2)],'#D8CAB0');
 template('culture','전시·문화 실내',10,10,[
  {name:'display-left',x:-3.3,z:-1.4,width:1.4,depth:1.2,height:.65,color:'#C6B998'},
  {name:'exhibit-left',x:-3.3,z:-1.4,y:.65,width:.7,depth:.7,height:.8,color:'#A2B4BF',solid:false},
  {name:'display-right',x:3.3,z:-1.4,width:1.4,depth:1.2,height:.65,color:'#C6B998'},
  {name:'exhibit-right',x:3.3,z:-1.4,y:.65,width:.6,depth:.6,height:1.1,color:'#B7A5B9',solid:false},
  {name:'wall-art',x:0,z:-4.78,y:.9,width:3,depth:.08,height:1.7,color:'#A7BFA9',solid:false},...bench('viewing-seat',-3.3,2,2)],'#DCD8C6');
 template('clinic','의료·보건 실내',9,9,[
  {name:'exam-bed',x:-2.8,z:-2,width:1.3,depth:2.1,height:.65,color:'#BBCFD0'},
  {name:'exam-pillow',x:-2.8,z:-2.6,y:.65,width:1.1,depth:.4,height:.15,color:'#EEE9DB',solid:false},
  ...table('consulting',2.6,-1.6,1.7,.9,'#B7C9BD'),...bench('waiting',-2.5,2,2),
  ...shelf('medical-cabinet',2.6,-3.7,2,.5)],'#D7E1D7');
 template('office','공공시설·사무 실내',10,9,[...table('office-a',-2.8,-1.7,1.9,.9),...table('office-b',2.8,-1.7,1.9,.9),
  {name:'reception',x:2.8,z:2.6,width:2.2,depth:.75,height:.95,color:'#A8BCAF'},
  ...bench('waiting',-2.8,2,2),...shelf('documents',0,-3.8,2.5,.5)],'#D7D2BA');
 template('workshop','작업장·창고 실내',11,10,[...table('workbench-left',-3.6,-.4,2,1.2,'#B39A79'),...table('workbench-right',3.6,-.4,2,1.2,'#B39A79'),
  {name:'equipment',x:-3.5,z:-3.6,width:1.9,depth:1.2,height:1.4,color:'#8FA7A5'},
  {name:'crate-a',x:3.8,z:-3.7,width:1.2,depth:1.2,height:.95,color:'#C0AA83'},
  {name:'crate-b',x:3.8,z:2.4,width:1.2,depth:1.2,height:.75,color:'#C8B58E'}],'#CAC8B6');
 template('transport','역·교통시설 실내',12,10,[...bench('waiting-left',-3.6,.5,3),...bench('waiting-right',3.6,.5,3),
  {name:'ticket-counter',x:-3.5,z:-3.8,width:3,depth:.8,height:1,color:'#A5BBB1'},
  {name:'information',x:2.9,z:-4.7,y:1,width:3,depth:.1,height:1.4,color:'#829DA7',solid:false},
  {name:'luggage',x:4.8,z:3,width:.8,depth:1.2,height:.85,color:'#B6A383'}],'#D4D5C3');
 template('hall','공용 홀 실내',10,9,[...bench('hall-seat-left',-3.3,.8,2),...bench('hall-seat-right',3.3,.8,2),
  {name:'platform',x:0,z:-3.6,width:4,depth:1,height:.28,color:'#C2AC83'},
  {name:'planter-left',x:-4,z:-3.5,width:.65,depth:.65,height:.65,color:'#9FB48D'},
  {name:'planter-right',x:4,z:-3.5,width:.65,depth:.65,height:.65,color:'#9FB48D'}]);
 function profileForAsset(assetId){
  const spec=typeof assetId==='string'?Assets.get(assetId):assetId;if(!spec||spec.category!=='building'||spec.interiorType==='none')return null;
  const exact=Object.values(PROFILES).find(p=>p.assetId===spec.id);if(exact)return exact;
  if(PROFILES['shared-'+spec.interiorType])return PROFILES['shared-'+spec.interiorType];
  const text=[spec.sourceAssetId,spec.id,spec.name,spec.englishName,spec.package?.path?.replace(/^assets\/library\//,'')].filter(Boolean).join(' ').toLowerCase();
  const rules=[['courtyard',/hanok|riad|patio|courtyard|tulou|중정|마당/],['library',/library|bookshop|도서관|서점/],
   ['home',/bld-res-|regional-housing|cottage|apartment|residence|주택|아파트|농가/],['clinic',/bld-med-|hospital|clinic|dentist|병원|보건|의료/],
   ['transport',/bld-trn-|(?:^|[\s/_-])(?:station|terminal|airport)(?=$|[\s/_-])|교통|기차역|터미널/],['cafe',/bakery|cafe|restaurant|diner|pizza|tea-house|식당|카페|베이커리|음식/],
   ['learning',/bld-edu-|school|academy|classroom|kindergarten|observatory|학교|교육|교실|천문대/],['culture',/museum|gallery|theater|theatre|cinema|박물관|전시|미술관|극장/],
   ['workshop',/bld-ind-|workshop|factory|warehouse|windmill|barn|작업|공장|창고|방앗간/],['office',/office|cityhall|courthouse|police|firestation|bank|postoffice|청사|관공서|사무|소방서|우체국/],
   ['shop',/bld-com-|shop|store|market|상점|가게|시장/]];
  return PROFILES['shared-'+(rules.find(([,pattern])=>pattern.test(text))?.[0]||'hall')];
 }
 function compatible(spec,p){return !!spec&&!!p&&(p.assetId?spec.id===p.assetId:profileForAsset(spec)?.id===p.id);}
 function entranceFor(spec,override=null){
  const source=override||spec.entrance||{x:0,z:spec.dimensions.depth/2,source:'inferred-front'};
  return{x:source.x,z:source.z,normalX:source.normalX??0,normalZ:source.normalZ??1,source:override?'manual':source.source||'registered'};
 }
 function normalizeEntrance(spec,value){
  if(!value||!Number.isFinite(value.x)||!Number.isFinite(value.z)||Math.abs(value.x)>spec.dimensions.width/2+1||Math.abs(value.z)>spec.dimensions.depth/2+1||
   ![[0,1],[0,-1],[1,0],[-1,0]].some(([x,z])=>x===value.normalX&&z===value.normalZ))fail('INTERIOR_ENTRANCE_INVALID');
  return{x:round(value.x),z:round(value.z),normalX:value.normalX,normalZ:value.normalZ};
 }
 function freeze(v){Object.values(v).forEach(x=>{if(x&&typeof x==='object'&&!Object.isFrozen(x))freeze(x);});return Object.freeze(v);}freeze(PROFILES);
 function transform(asset,point){const a=(asset.rotation||0)*Math.PI/180,c=Math.cos(a),s=Math.sin(a),scale=asset.scale||1;return{x:round(asset.x+(point.x*c+point.z*s)*scale),z:round(asset.z+(-point.x*s+point.z*c)*scale)};}
 function local(asset,p){const a=(asset.rotation||0)*Math.PI/180,c=Math.cos(a),s=Math.sin(a),scale=asset.scale||1,dx=(p.x-asset.x)/scale,dz=(p.z-asset.z)/scale;return{x:dx*c-dz*s,z:dx*s+dz*c};}
 function bindingList(lesson){return lesson.interiors?.bindings||[];}
 function resolve(lesson,instanceId){
  const binding=bindingList(lesson).find(b=>b.instanceId===instanceId),asset=lesson.assets.find(a=>a.id===instanceId),spec=asset&&Assets.get(asset.assetId),p=binding&&PROFILES[binding.profileId];
  if(!binding||!asset||!compatible(spec,p))return null;
  const entrance=entranceFor(spec,binding.entrance),n={x:entrance.normalX,z:entrance.normalZ},scale=asset.scale||1;
  let localOutside;
  // Existing three pilot bindings keep their original doorway/corridor coordinates.
  if(p.assetId&&!binding.entrance)localOutside={x:entrance.x,z:Math.max(entrance.z,spec.collision.depth/2)+.9};
  else {const extent=Math.abs(n.x)*spec.collision.width/2+Math.abs(n.z)*spec.collision.depth/2,gap=Math.max(0,extent-entrance.x*n.x-entrance.z*n.z)+1.05/scale;
   localOutside={x:entrance.x+n.x*gap,z:entrance.z+n.z*gap};}
  const outside=transform(asset,localOutside),worldNormal=transform({...asset,x:0,z:0,scale:1},n);
  return {binding,asset,spec,profile:p,entrance,outside,outward:worldNormal,door:transform(asset,entrance),spaceId:'interior:'+instanceId};
 }
 function bySpace(lesson,spaceId){return typeof spaceId==='string'&&spaceId.startsWith('interior:')?resolve(lesson,spaceId.slice(9)):null;}
 function circleBox(x,z,box,r=RADIUS){const dx=Math.max(Math.abs(x-box.x)-box.width/2,0),dz=Math.max(Math.abs(z-box.z)-box.depth/2,0);return dx*dx+dz*dz<r*r-1e-8;}
 function interiorWalkable(p,x,z){return Number.isFinite(x)&&Number.isFinite(z)&&Math.abs(x)<=p.width/2-RADIUS-.08&&Math.abs(z)<=p.depth/2-RADIUS-.08&&!p.boxes.some(b=>b.solid&&circleBox(x,z,b));}
 function obstacle(lesson,x,z,ignore=null){return lesson.assets.some(a=>{if(a.id===ignore)return false;const s=Assets.get(a.assetId);if(!s||s.collision.blocking===false)return false;const p=local(a,{x,z});return circleBox(p.x,p.z,{x:0,z:0,width:s.collision.width,depth:s.collision.depth},RADIUS/(a.scale||1));});}
 const walkCache=new WeakMap();
 function walkRows(lesson,world){
  const cached=walkCache.get(lesson);if(cached?.world===world)return cached.rows;
  const rows=[];
  for(const asset of lesson.assets){const spec=Assets.get(asset.assetId),data=spec?.walkSurface;if(!data)continue;
   const scale=(asset.scale||1)*(spec.modelScale||1),angle=(asset.rotation||0)*Math.PI/180,c=Math.cos(angle),s=Math.sin(angle),w=spec.collision.width*(asset.scale||1),d=spec.collision.depth*(asset.scale||1);
   // Exactly the same four terrain samples and offset as GLB placement in view.
   const base=Math.max(...[-1,1].flatMap(dx=>[-1,1].map(dz=>MapGen.heightAt(world,asset.x+dx*w/2*c-dz*d/2*s,asset.z+dx*w/2*s+dz*d/2*c))))+.02;
   rows.push({asset,spec,data,scale,base,placement:{...asset,scale}});
  }
  walkCache.set(lesson,{world,rows});return rows;
 }
 function inRect(p,r,marginX=0,marginZ=marginX){return p.x>=r.minX+marginX-1e-7&&p.x<=r.maxX-marginX+1e-7&&p.z>=r.minZ+marginZ-1e-7&&p.z<=r.maxZ-marginZ+1e-7;}
 function walkBlocked(row,p,height){const radius=RADIUS/row.scale,foot=(height-row.base)/row.scale;
  return row.data.obstacles.some(o=>foot<o.maxY-.025&&foot+2.38/row.scale>o.minY+.025&&(o.radius?Math.hypot(p.x-o.x,p.z-o.z)<o.radius+radius:circleBox(p.x,p.z,o,radius)));
 }
 function choicesAt(rows,x,z){const result=[];
  for(const row of rows){const p=local(row.placement,{x,z}),radius=RADIUS/row.scale;
   if(inRect(p,row.data.deck,radius))result.push({row,p,kind:'deck',height:row.base+row.data.deck.height*row.scale});
   if(inRect(p,row.data.stairs,radius,0)){const r=row.data.stairs,t=Math.max(0,Math.min(1,(r.maxZ-p.z)/(r.maxZ-r.minZ))),step=Math.ceil(t*r.steps-1e-8);
    result.push({row,p,kind:'stairs',height:row.base+Math.max(0,step)/r.steps*r.height*row.scale});}
  }
  return result;
 }
 function currentSupport(rows,actor){if(!Number.isFinite(actor.y))return null;return choicesAt(rows,actor.x,actor.z).filter(c=>Math.abs(c.height-actor.y)<.045*c.row.scale+.007).sort((a,b)=>Math.abs(a.height-actor.y)-Math.abs(b.height-actor.y))[0]||null;}
 function groundWalkable(lesson,world,x,z){
  if(!Number.isFinite(x)||!Number.isFinite(z)||!MapGen.onLand(world,x,z)||MapGen.inWater(world,x,z)||MapGen.closureCollision(x,z,lesson.closures)||obstacle(lesson,x,z))return false;
  const rows=walkRows(lesson,world),ground=MapGen.heightAt(world,x,z);
  for(const row of rows){const p=local(row.placement,{x,z});
   if((inRect(p,row.data.approach,RADIUS/row.scale,0)||inRect(p,row.data.deck,RADIUS/row.scale))&&!walkBlocked(row,p,ground))return true;
  }
  return MapGen.walkable(world,x,z,lesson.closures)||bindingList(lesson).some(b=>MapGen.polylineDistance(x,z,b.approach)<=ACCESS_WIDTH/2-RADIUS);
 }
 function movement(lesson,world,actor,to){
  if((actor.spaceId||'outdoor')!=='outdoor'){const r=bySpace(lesson,actor.spaceId);return r&&interiorWalkable(r.profile,to.x,to.z)?{height:0}:null;}
  if(!Number.isFinite(to.x)||!Number.isFinite(to.z)||!MapGen.onLand(world,to.x,to.z)||MapGen.inWater(world,to.x,to.z)||MapGen.closureCollision(to.x,to.z,lesson.closures)||obstacle(lesson,to.x,to.z))return null;
  const rows=walkRows(lesson,world),current=currentSupport(rows,actor),choices=choicesAt(rows,to.x,to.z),ground=MapGen.heightAt(world,to.x,to.z),dist=Math.hypot(to.x-actor.x,to.z-actor.z);
  if(current){
   const maxStep=.22*current.row.scale+.025;
   const next=choices.find(c=>c.row.asset.id===current.row.asset.id&&Math.abs(c.height-actor.y)<=maxStep+dist*MapGen.MAX_GRADE&&!walkBlocked(c.row,c.p,c.height));
   if(next)return{height:next.height};
   const p=local(current.row.placement,to);
   if(current.kind==='stairs'&&p.z>=current.row.data.stairs.maxZ-.01&&Math.abs(actor.y-ground)<=maxStep&&groundWalkable(lesson,world,to.x,to.z))return{height:ground};
   return null; // Stay on the deck/flight; no falling through a railing or side.
  }
  if(Number.isFinite(actor.y)&&actor.y>MapGen.heightAt(world,actor.x,actor.z)+.30)return null;
  for(const c of choices){const p=local(c.row.placement,actor),maxStep=.22*c.row.scale+.025;
   if(c.kind==='stairs'&&p.z>=c.row.data.stairs.maxZ-.01&&c.height-ground<=maxStep&&!walkBlocked(c.row,c.p,c.height))return{height:c.height};
  }
  // Ground actors remain under a raised deck. Solid stair volumes cannot be
  // entered from below or used to jump sideways onto the middle of a flight.
  if(choices.some(c=>c.kind==='stairs'&&c.height-ground>.025))return null;
  if(!groundWalkable(lesson,world,to.x,to.z))return null;
  return dist<1e-8||Math.abs(ground-MapGen.heightAt(world,actor.x,actor.z))<=dist*MapGen.MAX_GRADE+.002?{height:ground}:null;
 }
 function moveActor(lesson,world,actor,to){const result=movement(lesson,world,actor,to);if(!result)return false;actor.x=to.x;actor.z=to.z;actor.y=result.height;return true;}
 function surfaceHeight(lesson,world,actor){return currentSupport(walkRows(lesson,world),actor)?.height??MapGen.heightAt(world,actor.x,actor.z);}
 function nearWalkSurface(lesson,world,actor,to=actor){return walkRows(lesson,world).some(row=>[actor,to].some(point=>{const p=local(row.placement,point);return['deck','stairs','approach'].some(k=>inRect(p,row.data[k]));}));}
 function walkLocation(lesson,world,actor){const current=currentSupport(walkRows(lesson,world),actor);return current?current.row.data.name.replace('계단·마루',current.kind==='deck'?'마루':'계단'):null;}
 function walkFocus(lesson,world,actor){const current=actor&&currentSupport(walkRows(lesson,world),actor);return current&&actor.y>current.row.base+.8*current.row.scale?current.row.asset.id:null;}
 function walkEntryFor(lesson,world,instanceId){const row=walkRows(lesson,world).find(r=>r.asset.id===instanceId);if(!row)return null;const q=transform(row.placement,{x:(row.data.stairs.minX+row.data.stairs.maxX)/2,z:row.data.stairs.maxZ+.8});if(!groundWalkable(lesson,world,q.x,q.z))fail('INTERIOR_ACCESS_BLOCKED');return{x:q.x,y:MapGen.heightAt(world,q.x,q.z),z:q.z};}
 function hasWalkSurfaces(lesson){return lesson.assets.some(a=>Boolean(Assets.get(a.assetId)?.walkSurface));}
 function outdoorWalkable(lesson,world,x,z){
  return groundWalkable(lesson,world,x,z);
 }
 function canMove(lesson,world,actor,to){
  return Boolean(movement(lesson,world,actor,to));
 }
 function checkFootprint(lesson,world,asset,spec){
  for(let ix=0;ix<=4;ix++)for(let iz=0;iz<=4;iz++){const q=transform(asset,{x:spec.collision.width*(ix/4-.5),z:spec.collision.depth*(iz/4-.5)});
   if(!MapGen.onLand(world,q.x,q.z)||MapGen.inWater(world,q.x,q.z)||MapGen.walkable(world,q.x,q.z,lesson.closures)||obstacle(lesson,q.x,q.z,asset.id))fail('INTERIOR_ACCESS_BLOCKED');}
 }
 function normalize(lesson,value,version,world){
  if(version!==1)fail('INTERIORS_VERSION_INVALID');
  if(lesson.schema!==2||!value||!Array.isArray(value.bindings)||value.bindings.length>MAX_BINDINGS)fail('INTERIORS_INVALID');
  const result={bindings:[]},seen=new Set();
  for(const b of value.bindings){
   if(!b||typeof b.instanceId!=='string'||seen.has(b.instanceId)||!PROFILES[b.profileId]||!Array.isArray(b.approach)||b.approach.length<2||b.approach.length>8)fail('INTERIORS_INVALID');
   const asset=lesson.assets.find(a=>a.id===b.instanceId),p=PROFILES[b.profileId];
   const spec=asset&&Assets.get(asset.assetId);if(!compatible(spec,p))fail('INTERIOR_ASSET_MISMATCH');
   const binding={instanceId:b.instanceId,profileId:b.profileId,...(b.entrance!==undefined?{entrance:normalizeEntrance(spec,b.entrance)}:{})};
   const approach=b.approach.map(a=>{if(!a||!Number.isFinite(a.x)||!Number.isFinite(a.z))fail('INTERIOR_ACCESS_INVALID');return{x:round(a.x),z:round(a.z)};});
   const candidate={...lesson,interiors:{bindings:[{...binding,approach}]}},entry=resolve(candidate,b.instanceId),start=approach[0],end=approach.at(-1);
   if(!MapGen.walkable(world,start.x,start.z,lesson.closures)||!MapGen.path(world,{x:0,z:0},start,lesson.closures)||Math.hypot(end.x-entry.outside.x,end.z-entry.outside.z)>.05)fail('INTERIOR_ACCESS_INVALID');
   // Entry-enabled footprints use the same Y rotation as the renderer; legacy placements are not rewritten.
   checkFootprint(lesson,world,asset,spec);
   let length=0;
   for(let i=1;i<approach.length;i++){
    const a=approach[i-1],c=approach[i],dist=Math.hypot(c.x-a.x,c.z-a.z);length+=dist;
    if(dist<.05||length>36)fail('INTERIOR_ACCESS_INVALID');
    for(let n=0,steps=Math.ceil(dist/.2);n<=steps;n++){
     const t=n/steps,x=a.x+(c.x-a.x)*t,z=a.z+(c.z-a.z)*t;
     // Check the entire access corridor, not only its centre line.
     for(const side of [-1,0,1]){const xx=x+(c.z-a.z)/dist*ACCESS_WIDTH/2*side,zz=z-(c.x-a.x)/dist*ACCESS_WIDTH/2*side;if(!MapGen.onLand(world,xx,zz)||MapGen.inWater(world,xx,zz)||MapGen.closureCollision(xx,zz,lesson.closures)||obstacle(lesson,xx,zz))fail('INTERIOR_ACCESS_BLOCKED');}
     if(n){const pt=(n-1)/steps,prev={x:a.x+(c.x-a.x)*pt,z:a.z+(c.z-a.z)*pt};if(Math.abs(MapGen.heightAt(world,x,z)-MapGen.heightAt(world,prev.x,prev.z))>dist/steps*MapGen.MAX_GRADE+.002)fail('INTERIOR_ACCESS_BLOCKED');}
    }
   }
   seen.add(b.instanceId);result.bindings.push({...binding,approach});
  }
  return result;
 }
 function connect(lesson,world,instanceId,profileId,entranceOverride){
  const asset=lesson.assets.find(a=>a.id===instanceId),spec=asset&&Assets.get(asset.assetId),p=profileId?PROFILES[profileId]:profileForAsset(spec);
  if(!compatible(spec,p))fail('INTERIOR_ASSET_MISMATCH');
  const previous=bindingList(lesson).find(b=>b.instanceId===instanceId),rawEntrance=entranceOverride===undefined?previous?.entrance:entranceOverride;
  const binding={instanceId,profileId:p.id,...(rawEntrance?{entrance:normalizeEntrance(spec,rawEntrance)}:{})};
  const bindings=bindingList(lesson).filter(b=>b.instanceId!==instanceId),draft={...lesson,interiors:{bindings:[...bindings,{...binding,approach:[]}]}},entry=resolve(draft,instanceId);
  if(!entry)fail('INTERIOR_ASSET_MISMATCH');
  checkFootprint(lesson,world,asset,spec);
  const candidates=[],seen=new Set();
  const add=(x,z)=>{const a={x:round(x),z:round(z)},d=Math.hypot(a.x-entry.outside.x,a.z-entry.outside.z),key=a.x+','+a.z;
   if(!seen.has(key)&&d>.05&&d<30&&MapGen.walkable(world,a.x,a.z,lesson.closures)){seen.add(key);candidates.push({a,d});}};
  // Project onto existing road polylines instead of scanning thousands of grid points.
  for(const edge of world.segments||[]){const points=edge.points?.length>1?edge.points:[edge.a,edge.b];
   for(let i=1;i<points.length;i++){const a=points[i-1],b=points[i],dx=b.x-a.x,dz=b.z-a.z,length2=dx*dx+dz*dz;if(length2<1e-8)continue;
    const t=Math.max(0,Math.min(1,((entry.outside.x-a.x)*dx+(entry.outside.z-a.z)*dz)/length2));
    for(const s of [t,0,.25,.5,.75,1])add(a.x+dx*s,a.z+dz*s);}}
  candidates.sort((a,b)=>a.d-b.d||a.a.x-b.a.x||a.a.z-b.a.z);
  const lead={x:round(entry.outside.x+entry.outward.x*2),z:round(entry.outside.z+entry.outward.z*2)};
  for(const {a}of candidates.slice(0,96)){
   const paths=[[a,entry.outside],[a,{x:a.x,z:entry.outside.z},entry.outside],[a,{x:entry.outside.x,z:a.z},entry.outside],
    [a,{x:a.x,z:lead.z},lead,entry.outside],[a,{x:lead.x,z:a.z},lead,entry.outside]];
   for(const path of paths){const approach=path.filter((point,index)=>!index||Math.hypot(point.x-path[index-1].x,point.z-path[index-1].z)>.05);
    if(approach.length<2)continue;
    try{const checked=normalize(lesson,{bindings:[{...binding,approach}]},1,world);return{bindings:[...bindings,...checked.bindings]};}
    catch(error){if(!error.message.startsWith('INTERIOR'))throw error;}}
  }
  fail('INTERIOR_ACCESS_BLOCKED');
 }
 function connectAll(lesson,world,{instanceIds=null}={}){
  const ids=instanceIds&&new Set(instanceIds),result={interiors:clone(lesson.interiors||{bindings:[]}),connected:[],existing:[],failed:[]};
  for(const asset of lesson.assets){if(ids&&!ids.has(asset.id))continue;const spec=Assets.get(asset.assetId),p=profileForAsset(spec);if(!p)continue;
   if(result.interiors.bindings.some(b=>b.instanceId===asset.id)){result.existing.push(asset.id);continue;}
   try{if(result.interiors.bindings.length>=MAX_BINDINGS)fail('INTERIORS_INVALID');result.interiors=connect({...lesson,interiors:result.interiors},world,asset.id,p.id);result.connected.push(asset.id);}
   catch(error){if(!error.message.startsWith('INTERIOR'))throw error;result.failed.push({instanceId:asset.id,name:spec.name,code:error.message});}}
  return result;
 }
 function nearest(lesson,actor){if((actor.spaceId||'outdoor')!=='outdoor')return null;return bindingList(lesson).map(b=>resolve(lesson,b.instanceId)).filter(Boolean).filter(r=>Math.hypot(actor.x-r.outside.x,actor.z-r.outside.z)<=1.15).sort((a,b)=>Math.hypot(actor.x-a.outside.x,actor.z-a.outside.z)-Math.hypot(actor.x-b.outside.x,actor.z-b.outside.z))[0]||null;}
 function spawn(p,index=0){const list=[];for(let z=p.depth/2-.65;z>-p.depth/2+.5;z-=.78)for(let x=-p.width/2+.6;x<p.width/2-.5;x+=.78)if(interiorWalkable(p,x,z))list.push({x:round(x),y:0,z:round(z)});list.sort((a,b)=>Math.hypot(a.x-p.spawn.x,a.z-p.spawn.z)-Math.hypot(b.x-p.spawn.x,b.z-p.spawn.z));return list[index%list.length]||clone(p.spawn);}
 function safeOutside(lesson,world,entry){
  for(const point of [entry.outside,...entry.binding.approach.slice().reverse(),{x:0,z:0}])if(outdoorWalkable(lesson,world,point.x,point.z))return{x:point.x,y:MapGen.heightAt(world,point.x,point.z),z:point.z};
  fail('INTERIOR_EXIT_BLOCKED');
 }
 function pilot(base,validate){
  const lesson=clone(base);lesson.title='건물 출입 체험 지도';lesson.map={...MapGen.defaults(),shape:'rectangle',relief:'flat',elevation:0,terrain:'standard'};lesson.assets=[];lesson.features=[];lesson.interiorsVersion=1;lesson.interiors={bindings:[]};
  const world=MapGen.generate(lesson.seed,lesson.map);
  const choices=[['pilot-library',0,1],['pilot-home',45,.8],['pilot-courtyard',0,1]];
  const spots=[];for(let z=-42;z<=42;z+=12)for(let x=-42;x<=42;x+=12)if(Math.hypot(x,z)>=14)spots.push({x,z});spots.sort((a,b)=>Math.hypot(a.x,a.z)-Math.hypot(b.x,b.z)||a.z-b.z||a.x-b.x);
  for(const [id,rotation,scale]of choices){let placed=false;
   for(const {x,z}of spots){if(placed)break;
    const a={id:'entry-'+id,assetId:PROFILES[id].assetId,type:'building',x,z,rotation,scale};
    try{const next={...lesson,assets:[...lesson.assets,a]};const checked=validate(next);checked.interiorsVersion=1;checked.interiors=connect(checked,MapGen.generate(checked.seed,checked.map),a.id,id);validate(checked);Object.assign(lesson,checked);placed=true;}catch{}
   }
   if(!placed)fail('INTERIOR_PILOT_PLACEMENT');
  }
  return validate(lesson);
 }
 return Object.freeze({VERSION,RADIUS,ACCESS_WIDTH,MAX_BINDINGS,PROFILES,profileForAsset,entranceFor,transform,local,bindingList,resolve,bySpace,interiorWalkable,outdoorWalkable,canMove,moveActor,surfaceHeight,nearWalkSurface,walkLocation,walkFocus,walkEntryFor,hasWalkSurfaces,normalize,connect,connectAll,nearest,spawn,safeOutside,pilot});
});
