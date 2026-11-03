'use strict';
const fs = require('fs');
const path = require('path');

const lessonsPath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/src/lessons.js');
let code = fs.readFileSync(lessonsPath, 'utf8');

// Replace validate(value) with validateDraft(value), checkReadiness(lesson), and validate(value)
const validateRegex = /function validate\(value\)\{[\s\S]*?return lesson;\s*\}/;

const newValidateCode = `function checkReadiness(lesson){
    const reasons=[];
    const missingLandmarks=[];
    const unreachableLandmarks=[];
    let spawnBlocked=false;
    const ids=new Set((lesson.landmarks||[]).map(p=>p.id));
    const required=[['park','공원'],['library','도서관'],['museum','박물관']];
    for(const [rid, rlabel] of required){
      if(!ids.has(rid)){
        missingLandmarks.push(rid);
        reasons.push('필수 목적지 부족: '+rlabel);
      }
    }
    if(!walkable(lesson,0,0)){
      spawnBlocked=true;
      reasons.push('시작 지점(0, 0)과 연결된 도로가 없습니다.');
    }
    for(const target of (lesson.landmarks||[])){
      if(!path(lesson,{x:0,z:0},target)){
        unreachableLandmarks.push(target.id);
        reasons.push('목적지에 도달할 수 없습니다: '+(target.name||target.id));
      }
    }
    return {ready:reasons.length===0,reasons,missingLandmarks,unreachableLandmarks,spawnBlocked};
  }
  function validateDraft(value){
    if(!value||typeof value!=='object'||Array.isArray(value)||new TextEncoder().encode(JSON.stringify(value)).byteLength>64000)fail('LESSON_INVALID');
    if(!((value.schema===1&&value.generatorVersion===Core.GENERATOR_VERSION)||(value.schema===2&&value.generatorVersion===MapGen.VERSION)))fail('LESSON_VERSION');
    if(typeof value.title!=='string'||!value.title.trim()||value.title.length>80||!SUBJECTS[value.subject])fail('LESSON_TITLE_OR_SUBJECT');
    const lesson={schema:value.schema,title:value.title.trim(),subject:value.subject,seed:Core.parseSeed(value.seed),generatorVersion:value.generatorVersion,landmarks:[],assets:[],closures:[],curriculum:{}};
    if(value.schema===2)lesson.map=MapGen.normalize(value.map);
    if(value.clearedTrees&&Array.isArray(value.clearedTrees)){
      lesson.clearedTrees=[...new Set(value.clearedTrees)].filter(x=>typeof x==='string'&&x.length<=64);
    }
    if(!Array.isArray(value.landmarks)||value.landmarks.length>12)fail('LANDMARKS_INVALID');
    const ids=new Set();
    for(const p of value.landmarks){
      if(!p||!/^[a-z][a-z0-9_-]{0,23}$/.test(p.id)||ids.has(p.id)||typeof p.name!=='string'||p.name.length>32||!p.name.trim()||!Number.isFinite(p.x)||!Number.isFinite(p.z))fail('LANDMARK_INVALID');
      ids.add(p.id);lesson.landmarks.push({id:p.id,name:p.name.trim(),x:p.x,z:p.z});
    }
    if(!Array.isArray(value.assets)||value.assets.length>(lesson.schema===2?200:40)||!Array.isArray(value.closures)||value.closures.length>(lesson.schema===2?100:24))fail('ASSETS_INVALID');
    const baseWorld=lesson.schema===2?MapGen.generate(lesson.seed,lesson.map):null,assetIds=new Set();
    for(const [index,item]of value.assets.entries()){
      if(!item||!Number.isFinite(item.x)||!Number.isFinite(item.z))fail('ASSET_PLACEMENT');
      if(lesson.schema===1){
        if(!['tree','building','sign'].includes(item.type)||!Number.isInteger(item.x)||!Number.isInteger(item.z)||Math.abs(item.x)>32||Math.abs(item.z)>32||Core.isWalkable(item.x,item.z))fail('ASSET_PLACEMENT');
        lesson.assets.push({type:item.type,x:item.x,z:item.z});
        continue;
      }
      const id=item.id??'prop-'+index,assetId=item.assetId??(item.type?'builtin:'+item.type:null),rotation=item.rotation??0,scale=item.scale??1;
      if(typeof id!=='string'||!/^[A-Za-z0-9_-]{1,64}$/.test(id)||assetIds.has(id)||!Number.isFinite(rotation)||!Number.isFinite(scale)||scale<.4||scale>2.5)fail('ASSET_TRANSFORM');
      if(!assetId||!Assets||!Assets.has(assetId))fail('ASSET_UNKNOWN');
      const spec=Assets.get(assetId);
      if(item.type&&!['tree','building','sign',spec.legacyType,spec.category].includes(item.type))fail('ASSET_TRANSFORM');
      assetIds.add(id);
      const angle=rotation*Math.PI/180,c=Math.cos(angle),s=Math.sin(angle),size=[spec.collision.width*scale,spec.collision.depth*scale],candidate=collisionBox({x:item.x,z:item.z,rotation,scale},spec);
      const stepsX=Math.max(1,Math.ceil(size[0]/2)),stepsZ=Math.max(1,Math.ceil(size[1]/2));
      for(let ix=0;ix<=stepsX;ix++)for(let iz=0;iz<=stepsZ;iz++){
        const u=-size[0]/2+size[0]*ix/stepsX,v=-size[1]/2+size[1]*iz/stepsZ,x=item.x+u*c+v*s,z=item.z-u*s+v*c;
        if(!MapGen.onLand(baseWorld,x,z)||MapGen.walkable(baseWorld,x,z))fail('ASSET_PLACEMENT');
      }
      for(const placed of lesson.assets){const placedSpec=Assets.get(placed.assetId);if(spec.collision.blocking!==false&&placedSpec?.collision?.blocking!==false&&placedSpec&&boxesOverlap(candidate,collisionBox(placed,placedSpec)))fail('ASSET_OVERLAP');}
      lesson.assets.push({id,type:spec.legacyType||item.type||'building',assetId,x:Math.round(item.x*100)/100,z:Math.round(item.z*100)/100,rotation:((rotation%360)+360)%360,scale});
    }
    const edges=new Set(),validEdges=baseWorld?new Set(baseWorld.segments.flatMap(edge=>[edge.id,MapGen.edgeKey(edge.a,edge.b)])):null;
    for(const edge of value.closures){
      if(!edge||!edge.a||!edge.b||![edge.a,edge.b].every(p=>Number.isFinite(p.x)&&Number.isFinite(p.z)))fail('CLOSURE_INVALID');
      const key=edgeKey(edge);
      if(lesson.schema===2?!validEdges.has(key):(![edge.a,edge.b].every(p=>Core.ROADS.includes(p.x)&&Core.ROADS.includes(p.z))||Math.abs(edge.a.x-edge.b.x)+Math.abs(edge.a.z-edge.b.z)!==12))fail('CLOSURE_INVALID');
      if(edges.has(key))fail('CLOSURE_DUPLICATE');edges.add(key);lesson.closures.push({a:{x:edge.a.x,z:edge.a.z},b:{x:edge.b.x,z:edge.b.z}});
    }
    if(value.schema===2){
     const seafloorVersion=value.seafloorVersion===undefined?1:value.seafloorVersion;
     if(seafloorVersion!==1)fail('SEAFLOOR_VERSION_INVALID');
     lesson.seafloorVersion=1;
     const rawSeafloor=value.seafloor;
     if(rawSeafloor===undefined||rawSeafloor===null){
      lesson.seafloor={version:1,maxDepth:14,contourInterval:3,spots:[]};
     }else{
      if(!rawSeafloor||typeof rawSeafloor!=='object'||Array.isArray(rawSeafloor)||rawSeafloor.version!==1)fail('SEAFLOOR_INVALID');
      const maxDepth=rawSeafloor.maxDepth===undefined?14:rawSeafloor.maxDepth;
      const contourInterval=rawSeafloor.contourInterval===undefined?3:rawSeafloor.contourInterval;
      if(!Number.isFinite(maxDepth)||maxDepth<3||maxDepth>40)fail('SEAFLOOR_INVALID');
      if(!Number.isFinite(contourInterval)||contourInterval<1||contourInterval>8)fail('SEAFLOOR_INVALID');
      const rawSpots=rawSeafloor.spots===undefined?[]:rawSeafloor.spots;
      if(!Array.isArray(rawSpots)||rawSpots.length>12)fail('SEAFLOOR_INVALID');
      const spotIds=new Set(),spots=[];
      for(const spot of rawSpots){
       if(!spot||typeof spot.id!=='string'||!/^[A-Za-z0-9_-]{1,64}$/.test(spot.id)||spotIds.has(spot.id))fail('SEAFLOOR_INVALID');
       spotIds.add(spot.id);
       if(!Number.isFinite(spot.x)||!Number.isFinite(spot.z)||!Number.isFinite(spot.radius)||spot.radius<4||spot.radius>30)fail('SEAFLOOR_INVALID');
       const depth=spot.depth===undefined?Math.min(maxDepth,20):spot.depth;
       if(!Number.isFinite(depth)||depth<1||depth>maxDepth)fail('SEAFLOOR_INVALID');
       spots.push({id:spot.id,x:Math.round(spot.x*10)/10,z:Math.round(spot.z*10)/10,
                   radius:Math.round(spot.radius*10)/10,depth:Math.round(depth*100)/100});
      }
      spots.sort((a,b)=>a.id<b.id?-1:1);
      lesson.seafloor={version:1,maxDepth:Math.round(maxDepth*10)/10,
                       contourInterval:Math.round(contourInterval*10)/10,spots};
     }
     const featuresVersion=value.featuresVersion===undefined?1:value.featuresVersion;
     if(featuresVersion!==1)fail('FEATURES_VERSION_INVALID');
     lesson.featuresVersion=1;
     lesson.features=[];
     const raw=value.features??[];
     if(!Array.isArray(raw)||raw.length>Terrain.LIMITS.features)fail('FEATURE_LIMIT');
     const rivers=baseWorld?.generatedRiver?[{generated:true,points:baseWorld.generatedRiver.points,width:baseWorld.generatedRiver.width}]:[],lakes=[],relief=[],caveLines=[];
     const spread=(x,z,radius)=>{let low=Infinity,high=-Infinity;for(let n=0;n<8;n++){const a=n*Math.PI/4,h=MapGen.heightAt(baseWorld,x+Math.cos(a)*radius,z+Math.sin(a)*radius);low=Math.min(low,h);high=Math.max(high,h);}return high-low;};
     const nearRiverLine=(x,z,delta)=>rivers.some(r=>MapGen.polylineDistance(x,z,r.points)<=delta);
     const checkLineShape=(item,onWater)=>{
      if(!Array.isArray(item.points)||item.points.length<2||item.points.length>16)fail('RIVER_SHAPE');
      const points=[];let length=0;
      for(const p of item.points){if(!p||!Number.isFinite(p.x)||!Number.isFinite(p.z))fail('RIVER_SHAPE');const x=Math.round(p.x*10)/10,z=Math.round(p.z*10)/10;if(MapGen.onLand(baseWorld,x,z)===onWater)fail('FEATURE_OFF_LAND');points.push({x,z});}
      for(let n=1;n<points.length;n++){const step=Math.hypot(points[n].x-points[n-1].x,points[n].z-points[n-1].z);if(step<6||step>48)fail('RIVER_SHAPE');length+=step;
       if(Math.abs(MapGen.heightAt(baseWorld,points[n].x,points[n].z)-MapGen.heightAt(baseWorld,points[n-1].x,points[n-1].z))/step>.6)fail('RIVER_TOO_STEEP');}
      if(length>420)fail('RIVER_SHAPE');
      return points;
     };
     for(const item of raw)if(item&&(item.type==='river'||item.type==='braided')&&Array.isArray(item.points)&&item.type==='river'){const pts=[];let bad=false;for(const p of item.points){if(!p||!Number.isFinite(p.x)||!Number.isFinite(p.z)){bad=true;break;}pts.push({x:Math.round(p.x*10)/10,z:Math.round(p.z*10)/10});}if(!bad&&pts.length>=2)rivers.push({points:pts,width:item.width??6});}
     for(const item of raw){
      if(!item||typeof item.id!=='string'||!/^[A-Za-z0-9_-]{1,64}$/.test(item.id)||lesson.features.some(f=>f.id===item.id))fail('FEATURE_INVALID');
      const usage=['river','line'].includes(item.type)?'line':['lake','area','dune','tidalflat'].includes(item.type)?'area':['waterfall','point'].includes(item.type)?'point':item.type==='braided'?'braided':null;
      if(!usage)fail('FEATURE_INVALID');
      const kind=item.type==='river'?'river':item.type==='lake'?(item.shape==='oxbow'?'oxbow':'lake'):item.type==='dune'?'dune':item.type==='tidalflat'?'tidalflat':item.type==='waterfall'?'waterfall':item.type==='braided'?(Terrain.BRAIDED[item.kind]?item.kind:null):['line','area','point'].includes(item.type)?item.kind:null;
      const spec=usage==='line'?Terrain.LINES[kind]:usage==='area'?Terrain.AREAS[kind]:usage==='braided'?Terrain.BRAIDED[kind]:Terrain.POINTS[kind];
      if(!kind||!spec)fail('FEATURE_INVALID');
      const feature={id:item.id,type:item.type};
      if(usage==='braided'){
       const width=item.width??(spec.width[0]+spec.width[1])/2,branches=item.branches??((spec.branches[0]+spec.branches[1])/2|0);
       if(!Array.isArray(item.points)||item.points.length!==2)fail('RIVER_SHAPE');
       const anchors=[];
       for(const p of item.points){if(!p||!Number.isFinite(p.x)||!Number.isFinite(p.z))fail('RIVER_SHAPE');const x=Math.round(p.x*10)/10,z=Math.round(p.z*10)/10;if(!MapGen.onLand(baseWorld,x,z))fail('FEATURE_OFF_LAND');anchors.push({x,z});}
       const step=Math.hypot(anchors[1].x-anchors[0].x,anchors[1].z-anchors[0].z);
       if(step<24||step>320)fail('RIVER_SHAPE');
       if(Math.abs(MapGen.heightAt(baseWorld,anchors[1].x,anchors[1].z)-MapGen.heightAt(baseWorld,anchors[0].x,anchors[0].z))/step>.5)fail('RIVER_TOO_STEEP');
       if(!Number.isFinite(width)||width<spec.width[0]||width>spec.width[1]||!Number.isInteger(branches)||branches<spec.branches[0]||branches>spec.branches[1])fail('RIVER_SHAPE');
       for(const a of anchors)if(nearRiverLine(a.x,a.z,10))fail('FEATURE_OVERLAP');
       feature.points=anchors;feature.width=Math.round(width*10)/10;feature.branches=branches;
       if(item.kind!==undefined)feature.kind=kind;
       rivers.push({braided:true,points:anchors,width:feature.width,branches,seed:Core.parseSeed(value.seed)});
      }else if(usage==='line'){
       const width=item.width??(spec.width[0]+spec.width[1])/2;
       if(!Number.isFinite(width)||width<spec.width[0]||width>spec.width[1])fail('RIVER_SHAPE');
       const points=checkLineShape(item,spec.layer==='sea');
       feature.points=points;feature.width=Math.round(width*10)/10;
       if(['line'].includes(item.type)){feature.kind=kind;if(spec.layer)feature.layer=spec.layer;}
       if(spec.blocks&&!rivers.some(r=>!r.braided&&r.points===points))rivers.push({points,width:feature.width});
       if(spec.layer==='cave')caveLines.push({points});
      }else if(usage==='area'){
       const rotation=Number(item.rotation??0),radius=item.radius??(spec.radius[0]+spec.radius[1])/2;
       if(!Number.isFinite(item.x)||!Number.isFinite(item.z)||!Number.isFinite(radius)||radius<spec.radius[0]||radius>spec.radius[1]||!Number.isFinite(rotation))fail('FEATURE_INVALID');
       const x=Math.round(item.x*10)/10,z=Math.round(item.z*10)/10,radius2=Math.round(radius*10)/10;
       const seaSide=spec.layer==='sea'||spec.need==='sea';
       if(MapGen.onLand(baseWorld,x,z)===seaSide)fail('FEATURE_OFF_LAND');
       if(spec.need==='flat')for(let n=0;n<8;n++){const a=n*Math.PI/4;if(!MapGen.onLand(baseWorld,x+Math.cos(a)*radius2,z+Math.sin(a)*radius2))fail('FEATURE_OFF_LAND');}
       const steepCode=kind==='dune'?'DUNE_TERRAIN':['lake','oxbow','glaciallake','craterlake'].includes(kind)?'LAKE_TERRAIN':spec.need==='coast'?'FLAT_TERRAIN':'FEATURE_STEEP';
       if(spec.seaReach?spread(x,z,radius2*.55)>spec.flatMax:spread(x,z,radius2)>spec.flatMax)fail(steepCode);
       if(spec.need==='coast'&&MapGen.distanceToWater(baseWorld,x,z)>radius2+(spec.coastMax||30))fail(kind==='dune'?'DUNE_NOT_COASTAL':'FLAT_NOT_COASTAL');
       if(spec.seaReach&&MapGen.distanceToWater(baseWorld,x,z)>radius2)fail('FLAT_NOT_COASTAL');
       if(spec.need==='river'&&!nearRiverLine(x,z,radius2+40))fail('FEATURE_NOT_NEAR_RIVER');
       if(item.type==='lake'){feature.shape=kind==='oxbow'?'oxbow':'round';feature.x=x;feature.z=z;feature.radius=radius2;feature.rotation=kind==='oxbow'?((rotation%360)+360)%360:0;}
       else if(item.type==='dune'||item.type==='tidalflat'){feature.x=x;feature.z=z;feature.radius=radius2;}
       else{feature.kind=kind;feature.x=x;feature.z=z;feature.radius=radius2;feature.rotation=((rotation%360)+360)%360;if(spec.layer)feature.layer=spec.layer;}
       if(spec.blocks)lakes.push({id:feature.id,x,z,radius:radius2});
       if(spec.relief)relief.push({id:feature.id,x,z,radius:radius2});
      }else{
       const size=item.size??(spec.size[0]+spec.size[1])/2;
       if(!Number.isFinite(item.x)||!Number.isFinite(item.z)||!Number.isFinite(size)||size<spec.size[0]||size>spec.size[1])fail('FEATURE_INVALID');
       const x=Math.round(item.x*10)/10,z=Math.round(item.z*10)/10,size2=Math.round(size*10)/10;
       const seaSide=spec.anchor==='sea'||spec.layer==='sea';
       if(MapGen.onLand(baseWorld,x,z)===seaSide)fail('FEATURE_OFF_LAND');
       if(spec.anchor==='coast'&&MapGen.distanceToWater(baseWorld,x,z)>30)fail('FEATURE_NOT_COASTAL');
       if(item.type==='waterfall'){feature.x=x;feature.z=z;}
       else{feature.kind=kind;feature.x=x;feature.z=z;feature.size=size2;if(Number.isFinite(item.rotation))feature.rotation=((Number(item.rotation)%360)+360)%360;if(spec.layer)feature.layer=spec.layer;}
       if(kind==='oasis')lakes.push({id:feature.id,x,z,radius:size2});
      }
      lesson.features.push(feature);
     }
     const nearWater=feature=>rivers.some(r=>MapGen.polylineDistance(feature.x,feature.z,r.points)<feature.radius+r.width/2+.5)||lakes.some(l=>l.id!==feature.id&&Math.hypot(l.x-feature.x,l.z-feature.z)<l.radius+feature.radius+.5)||relief.some(d=>d.id!==feature.id&&Math.hypot(d.x-feature.x,d.z-feature.z)<d.radius+feature.radius+.5);
     for(const feature of lesson.features){
      const usage=feature.type==='braided'?'braided':['river','line'].includes(feature.type)?'line':['lake','area','dune','tidalflat'].includes(feature.type)?'area':'point';
      const kind=feature.type==='river'?'river':feature.type==='lake'?(feature.shape==='oxbow'?'oxbow':'lake'):feature.type==='dune'?'dune':feature.type==='tidalflat'?'tidalflat':feature.type==='waterfall'?'waterfall':feature.type==='braided'?'braided':feature.kind;
      const spec=usage==='line'?Terrain.LINES[kind]:usage==='area'?Terrain.AREAS[kind]:usage==='braided'?Terrain.BRAIDED[kind]:Terrain.POINTS[kind];
      if(usage==='point'&&spec.anchor==='river'){
       if(!rivers.some(r=>MapGen.polylineDistance(feature.x,feature.z,r.points)<=5))fail('WATERFALL_NOT_ON_RIVER');
       if(lesson.features.some(f=>f!==feature&&f.type!=='line'&&f.type!=='area'&&['waterfall','pothole'].includes(f.type==='waterfall'?'waterfall':f.kind)&&Math.hypot(f.x-feature.x,f.z-feature.z)<6))fail('FEATURE_OVERLAP');
      }else if(usage==='point'&&spec.anchor==='cave'){
       if(!caveLines.some(c=>MapGen.polylineDistance(feature.x,feature.z,c.points)<=6))fail('FEATURE_NOT_IN_CAVE');
      }else if(usage==='braided'){
       if(lesson.features.some(f=>f!==feature&&f.type==='braided'&&f.width===feature.width&&f.branches===feature.branches&&f.points.every((p,n)=>p.x===feature.points[n].x&&p.z===feature.points[n].z)))fail('FEATURE_DUPLICATE');
      }else if(usage==='line'){
       if(lesson.features.some(f=>f!==feature&&['river','line'].includes(f.type)&&(feature.type==='river'?f.type==='river':f.type==='line'&&f.kind===kind)&&f.width===feature.width&&f.points.length===feature.points.length&&f.points.every((p,n)=>p.x===feature.points[n].x&&p.z===feature.points[n].z)))fail('FEATURE_DUPLICATE');
      }else if(usage==='area'){
       if(lesson.features.some(f=>f!==feature&&['lake','area','dune','tidalflat'].includes(f.type)&&(feature.type==='dune'?f.type==='dune':feature.type==='tidalflat'?f.type==='tidalflat':feature.type==='lake'?f.type==='lake'&&f.shape===feature.shape:f.kind===kind)&&Math.hypot(f.x-feature.x,f.z-feature.z)<.2&&Math.abs(f.radius-feature.radius)<.2))fail('FEATURE_DUPLICATE');
       if(spec.overlap==='strict'&&nearWater(feature))fail('FEATURE_OVERLAP');
       if(spec.overlap==='river'&&!nearRiverLine(feature.x,feature.z,feature.radius))fail('FEATURE_NOT_NEAR_RIVER');
       if(kind==='dune'&&baseWorld?.segments.some(edge=>MapGen.edgeDistance(feature.x,feature.z,edge)<feature.radius+2.5))fail('DUNE_ON_ROAD');
      }else{
       if(lesson.features.some(f=>f!==feature&&f.type==='point'&&f.kind===kind&&Math.hypot(f.x-feature.x,f.z-feature.z)<.2&&Math.abs((f.size||0)-(feature.size||0))<.2))fail('FEATURE_DUPLICATE');
      }
     }
     lesson.features.sort((a,b)=>a.id<b.id?-1:1);
     const processLessonsVersion=value.processLessonsVersion===undefined?1:value.processLessonsVersion;
     if(processLessonsVersion!==1)fail('PROCESS_VERSION_INVALID');
     lesson.processLessonsVersion=1;
     lesson.processLessons=[];
     const rawProc=value.processLessons??[];
     if(!Array.isArray(rawProc)||rawProc.length>4)fail('PROCESS_LIMIT');
     const procIds=new Set();
     for(const item of rawProc){
       if(!item||typeof item.id!=='string'||!/^[a-z0-9_-]{1,64}$/.test(item.id)||procIds.has(item.id))fail('PROCESS_INVALID');
       if(!['alluvial_fan_to_floodplain','meander_oxbow'].includes(item.kind))fail('PROCESS_KIND_INVALID');
       if(typeof item.title!=='string'||!item.title.trim()||item.title.length>60)fail('PROCESS_TITLE_INVALID');
       if(!item.focus||!Number.isFinite(item.focus.x)||!Number.isFinite(item.focus.z))fail('PROCESS_FOCUS_INVALID');
       const fx=Math.round(item.focus.x*10)/10,fz=Math.round(item.focus.z*10)/10;
       if(baseWorld&&!MapGen.onLand(baseWorld,fx,fz))fail('PROCESS_OFF_LAND');
       if(!Array.isArray(item.steps)||item.steps.length<2||item.steps.length>4)fail('PROCESS_STEPS_INVALID');
       const stepIds=new Set();
       const steps=[];
       for(const step of item.steps){
         if(!step||typeof step.id!=='string'||!/^[a-z0-9_-]{1,64}$/.test(step.id)||stepIds.has(step.id))fail('STEP_INVALID');
         if(typeof step.title!=='string'||!step.title.trim()||step.title.length>60)fail('STEP_TITLE_INVALID');
         if(typeof step.guide!=='string'||step.guide.length>300)fail('STEP_GUIDE_INVALID');
         if(typeof step.question!=='string'||step.question.length>300)fail('STEP_QUESTION_INVALID');
         if(!Number.isFinite(step.progress)||step.progress<0||step.progress>1)fail('STEP_PROGRESS_INVALID');
         const progress=Math.round(step.progress*1000)/1000;
         if(steps.length>0&&progress<steps[steps.length-1].progress)fail('STEP_PROGRESS_INVALID');
         stepIds.add(step.id);
         steps.push({id:step.id,title:step.title.trim(),guide:step.guide.trim(),question:step.question.trim(),progress});
       }
       procIds.add(item.id);
       lesson.processLessons.push({id:item.id,kind:item.kind,title:item.title.trim(),focus:{x:fx,z:fz},steps});
     }
    }
    const c=value.curriculum;
    if(!c||!Array.isArray(c.grades)||!c.grades.length||c.grades.some(n=>!Number.isInteger(n)||n<3||n>6)||typeof c.source!=='string'||c.source.length>400||!/^https:\\/\\//.test(c.source)||typeof c.standardCode!=='string'||c.standardCode.length>100||typeof c.notes!=='string'||c.notes.length>1000)fail('CURRICULUM_INVALID');
    lesson.curriculum={grades:[...new Set(c.grades)].sort(),source:c.source,standardCode:c.standardCode,reviewed:c.reviewed===true,notes:c.notes};
    if(value.interiors!==undefined||value.interiorsVersion!==undefined){lesson.interiors=Spaces.normalize(lesson,value.interiors===undefined?{bindings:[]}:value.interiors,value.interiorsVersion??1,worldFor(lesson));lesson.interiorsVersion=1;}
    return lesson;
  }
  function validate(value){
    const lesson=validateDraft(value);
    if(!Array.isArray(lesson.landmarks)||lesson.landmarks.length<3||lesson.landmarks.length>12)fail('LANDMARKS_INVALID');
    const readiness=checkReadiness(lesson);
    if(readiness.missingLandmarks.length>0)fail('REQUIRED_LANDMARKS');
    if(readiness.spawnBlocked)fail('SPAWN_BLOCKED');
    if(readiness.unreachableLandmarks.length>0)fail('DESTINATION_UNREACHABLE:'+readiness.unreachableLandmarks[0]);
    return lesson;
  }`;

if(!validateRegex.test(code)) throw new Error('validate regex not matched');
code = code.replace(validateRegex, newValidateCode);

// In worldFor(lesson), preserve clearedTrees in fingerprint
code = code.replace(
  "world.landmarks=Object.fromEntries(lesson.landmarks.map(p=>[p.id,p]));world.assets=clone(lesson.assets);world.closures=clone(lesson.closures);",
  "world.landmarks=Object.fromEntries((lesson.landmarks||[]).map(p=>[p.id,p]));world.assets=clone(lesson.assets||[]);world.closures=clone(lesson.closures||[]);world.clearedTrees=new Set(lesson.clearedTrees||[]);"
);

code = code.replace(
  "closures:lesson.closures,",
  "closures:lesson.closures,...(lesson.clearedTrees?.length?{clearedTrees:lesson.clearedTrees}:{}),"
);

// Update export object to include validateDraft and checkReadiness
code = code.replace(
  "return {SUBJECTS,POIS,SOURCE,DEFAULT_PROCESS_LESSONS,clone,defaultLesson,legacyDefault,validate,",
  "return {SUBJECTS,POIS,SOURCE,DEFAULT_PROCESS_LESSONS,clone,defaultLesson,legacyDefault,validate,validateDraft,checkReadiness,"
);

fs.writeFileSync(lessonsPath, code, 'utf8');
console.log('src/lessons.js successfully updated.');
