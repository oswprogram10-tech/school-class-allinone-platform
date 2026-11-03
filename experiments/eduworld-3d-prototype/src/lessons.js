(function(root,factory){const api=factory(typeof module==='object'&&module.exports?require('./core.js'):root.EduWorldCore,typeof module==='object'&&module.exports?require('./map.js'):root.EduMap,typeof module==='object'&&module.exports?require('./terrain.js'):root.EduTerrain,typeof module==='object'&&module.exports?require('./assets.js'):root.EduAssets,typeof module==='object'&&module.exports?require('./spaces.js'):root.EduSpaces);if(typeof module==='object'&&module.exports)module.exports=api;else root.EduLessons=api;})(typeof globalThis!=='undefined'?globalThis:this,function(Core,MapGen,Terrain,Assets,Spaces){
  'use strict';
  const SUBJECTS={english:'영어 길 안내',social:'사회 · 우리 동네',math:'수학 · 쌓기나무',science:'과학 · 먹이 관계',safety:'안전 통합 주제 · 경로 코딩'};
  const POIS=[{id:'park',name:'공원',x:0,z:-12},{id:'library',name:'도서관',x:-18,z:-14.4},{id:'museum',name:'박물관',x:18,z:-14.4},{id:'pond',name:'연못',x:18,z:12},{id:'shelter',name:'집결지',x:0,z:24}];
  const SOURCE='https://ncic.re.kr/';
  const STARTER_GRADES={english:[5,6],social:[3,4],math:[5,6],science:[5,6],safety:[5,6]};
  const CURRICULUM_NOTES={
    english:'제안 학년 5~6. 친구에게 길을 안내하고 방향 표현을 듣고 수행하는 연습 자료입니다. 실제 수업 전 해당 학년 영어 성취기준 원문과 표현 난이도를 대조하세요.',
    social:'제안 학년 3~4. 시설의 기능을 설명하고 지도에서 알맞은 장소를 찾아가는 연습 자료입니다. 실제 지역의 시설·장소와 사회 성취기준을 대조하세요.',
    math:'제안 학년 5~6. 쌓기나무의 위치를 설명하고 3차원 모양을 구성하는 연습 자료입니다. 실제 수업 전 대상 학년 수학 성취기준과 도형 난이도를 대조하세요.',
    science:'제안 학년 5~6. 먹이에서 먹는 생물로 관계를 연결하는 연습 자료입니다. 생물 이름과 관계, 해당 학년 과학 성취기준을 원문과 함께 대조하세요.',
    safety:'제안 학년 5~6. 안전 상황을 알고리즘으로 경로화하는 통합 수업 예시입니다. 안전은 별도 교과가 아니며 정보·관련 교과·창의적 체험활동의 성취기준과 학교 안전교육 계획을 함께 대조하세요.'
  };
  const DEFAULT_PROCESS_LESSONS=[
    {
      id:'river_development',
      kind:'alluvial_fan_to_floodplain',
      title:'선상지에서 범람원으로 이어지는 하천 발달',
      focus:{x:0,z:-12},
      steps:[
        {id:'step_1',title:'1단계: 원래 지형',guide:'산지 골짜기 입구와 하류 평지를 관찰하세요. 경사가 급한 골짜기를 빠져나오는 물길의 모습을 살펴봅니다.',question:'경사가 급한 산지에서 평지로 이어지는 골짜기 입구의 지형 경사는 어떻게 달라지나요?',progress:0.0},
        {id:'step_2',title:'2단계: 선상지 퇴적',guide:'골짜기 입구에 부채꼴 모양으로 모래와 자갈이 쌓이고 물길이 여러 갈래로 갈라지는 모습을 관찰하세요.',question:'골짜기를 빠져나온 하천의 유속이 급격히 느려지면서 어떤 지형이 형성되나요?',progress:0.5},
        {id:'step_3',title:'3단계: 범람원 형성',guide:'하류의 넓고 평평한 평야와 굽이치는 하천, 하천 주변에 형성된 평야를 관찰하세요.',question:'하류 평야에서 하천이 곡류하고 홍수 시 퇴적이 반복되면서 어떤 지형이 발달하나요?',progress:1.0}
      ]
    },
    {
      id:'meander_oxbow',
      kind:'meander_oxbow',
      title:'곡류 절단과 우각호 형성',
      focus:{x:0,z:12},
      steps:[
        {id:'step_1',title:'1단계: 곡류 하천',guide:'평야를 크게 굽이쳐 흐르는 곡류 하천의 바깥쪽(공격사면)과 안쪽(포인트바)을 관찰하세요.',question:'굽이치는 하천의 바깥쪽과 안쪽에서는 각각 어떤 작용(침식/퇴적)이 활발할까요?',progress:0.0},
        {id:'step_2',title:'2단계: 목 좁아짐',guide:'공격사면의 계속된 침식으로 굽이치는 물길 사이의 좁은 목(neck)이 점점 더 가까워집니다.',question:'침식이 계속되면 마주 보는 하천의 굴곡부 사이의 거리는 어떻게 변하나요?',progress:0.5},
        {id:'step_3',title:'3단계: 절단된 하천과 우각호',guide:'홍수 등으로 물길이 직선으로 곧게 뚫리고, 남겨진 곡류 하도가 소뿔 모양의 호수로 분리됩니다.',question:'하천이 곧게 뚫린 후 원래의 물길이 분리되어 남은 호수를 무엇이라고 부를까요?',progress:1.0}
      ]
    }
  ];
  function fail(code){throw Error(code);}
  function clone(value){return JSON.parse(JSON.stringify(value));}
  function collisionBox(asset,spec){const rotation=(asset.rotation||0)*Math.PI/180,scale=asset.scale||1;return{x:asset.x,z:asset.z,rotation,width:spec.collision.width*scale,depth:spec.collision.depth*scale};}
  function boxesOverlap(a,b){
    const axes=[{x:Math.cos(a.rotation),z:-Math.sin(a.rotation)},{x:Math.sin(a.rotation),z:Math.cos(a.rotation)},{x:Math.cos(b.rotation),z:-Math.sin(b.rotation)},{x:Math.sin(b.rotation),z:Math.cos(b.rotation)}];
    for(const axis of axes){const center=Math.abs((b.x-a.x)*axis.x+(b.z-a.z)*axis.z),ra=a.width/2*Math.abs(Math.cos(a.rotation)*axis.x-Math.sin(a.rotation)*axis.z)+a.depth/2*Math.abs(Math.sin(a.rotation)*axis.x+Math.cos(a.rotation)*axis.z),rb=b.width/2*Math.abs(Math.cos(b.rotation)*axis.x-Math.sin(b.rotation)*axis.z)+b.depth/2*Math.abs(Math.sin(b.rotation)*axis.x+Math.cos(b.rotation)*axis.z);if(center>=ra+rb-1e-6)return false;}
    return true;
  }
  function defaultLesson(subject='english',seed=731204){
    if(!SUBJECTS[subject])fail('SUBJECT_INVALID');
    return {schema:2,map:MapGen.defaults(),title:SUBJECTS[subject]+' 연습',subject,seed:Core.parseSeed(seed),generatorVersion:MapGen.VERSION,landmarks:clone(POIS),assets:[],featuresVersion:1,features:[],closures:[],seafloorVersion:1,seafloor:{version:1,maxDepth:14,contourInterval:3,spots:[]},processLessonsVersion:1,processLessons:clone(DEFAULT_PROCESS_LESSONS),curriculum:{grades:[...STARTER_GRADES[subject]],standardCode:'',source:SOURCE,reviewed:false,notes:CURRICULUM_NOTES[subject]}};
  }
  function edgeKey(edge){return [edge.a,edge.b].map(p=>p.x+','+p.z).sort().join('|');}
  function edgeRect(edge){return {minX:Math.min(edge.a.x,edge.b.x)-3.1,maxX:Math.max(edge.a.x,edge.b.x)+3.1,minZ:Math.min(edge.a.z,edge.b.z)-3.1,maxZ:Math.max(edge.a.z,edge.b.z)+3.1,vertical:edge.a.x===edge.b.x};}
  function walkable(lesson,x,z){
    if(lesson.schema===2)return MapGen.walkable(worldFor(lesson),x,z,lesson.closures);
    if(!Core.isWalkable(x,z))return false;
    return !lesson.closures.some(edge=>{
      const midX=(edge.a.x+edge.b.x)/2,midZ=(edge.a.z+edge.b.z)/2;
      return edge.a.x===edge.b.x?Math.abs(x-midX)<3.15&&Math.abs(z-midZ)<3.8:Math.abs(z-midZ)<3.15&&Math.abs(x-midX)<3.8;
    });
  }
  function path(lesson,from,to){
    if(lesson.schema===2)return MapGen.path(worldFor(lesson),from,to,lesson.closures);
    if(!walkable(lesson,from.x,from.z)||!walkable(lesson,to.x,to.z))return null;
    const start={x:Math.round(from.x),z:Math.round(from.z)},goal={x:Math.round(to.x),z:Math.round(to.z)};
    const key=p=>p.x+','+p.z,queue=[start],visited=new Map([[key(start),null]]);
    for(let n=0;n<queue.length;n++){
      const current=queue[n];
      if(current.x===goal.x&&current.z===goal.z){const points=[];let item=current;while(item){points.unshift(item);item=visited.get(key(item));}points.push({x:to.x,z:to.z});return points;}
      for(const [dx,dz]of [[0,-1],[-1,0],[1,0],[0,1]]){const next={x:current.x+dx,z:current.z+dz};if(walkable(lesson,next.x,next.z)&&!visited.has(key(next))){visited.set(key(next),current);queue.push(next);}}
    }
    return null;
  }
  function checkReadiness(lesson){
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
    if(!c||!Array.isArray(c.grades)||!c.grades.length||c.grades.some(n=>!Number.isInteger(n)||n<3||n>6)||typeof c.source!=='string'||c.source.length>400||!/^https:\/\//.test(c.source)||typeof c.standardCode!=='string'||c.standardCode.length>100||typeof c.notes!=='string'||c.notes.length>1000)fail('CURRICULUM_INVALID');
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
  }
  const worlds=new Map();
 function worldFor(lesson){
  const cacheKey=JSON.stringify(lesson);if(worlds.has(cacheKey))return worlds.get(cacheKey);
  const world=lesson.schema===2?{...MapGen.generate(lesson.seed,lesson.map)}:Core.generateWorld(lesson.seed);
  world.landmarks=Object.fromEntries((lesson.landmarks||[]).map(p=>[p.id,p]));world.assets=clone(lesson.assets||[]);world.closures=clone(lesson.closures||[]);world.clearedTrees=new Set(lesson.clearedTrees||[]);
  if(world.clearedTrees.size>0&&world.trees){world.trees=world.trees.filter(t=>!world.clearedTrees.has(t.id));}
  if(lesson.schema===2){
   world.features=clone(lesson.features||[]);
   MapGen.attachSeafloor(world,lesson.seafloor);
   world.processLessons=clone(lesson.processLessons||[]);
   const rivers=world.generatedRiver?[{generated:true,points:world.generatedRiver.points,width:world.generatedRiver.width}]:[],lakes=[];
   for(const f of world.features){
    if(f.type==='river'||(f.type==='line'&&Terrain.LINES[f.kind]?.blocks))rivers.push({points:f.points,width:f.width});
    else if(f.type==='braided')rivers.push(...MapGen.braidedRivers(f,lesson.seed));
    else if(f.type==='lake'||(f.type==='area'&&Terrain.AREAS[f.kind]?.blocks))lakes.push({shape:f.shape||'round',x:f.x,z:f.z,radius:f.radius,rotation:f.rotation||0});
    else if(f.type==='point'&&f.kind==='oasis')lakes.push({shape:'round',x:f.x,z:f.z,radius:f.size});
   }
   MapGen.attachWater(world,{rivers,lakes});
  }
  world.fingerprint=lesson.schema===2?Core.fingerprint({generator:MapGen.VERSION,terrain:world.terrainHash,landmarks:lesson.landmarks,assets:lesson.assets,closures:lesson.closures,...(lesson.clearedTrees?.length?{clearedTrees:lesson.clearedTrees}:{}),...(lesson.features?.length?{features:lesson.features}:{}),...(lesson.seafloor?.spots?.length?{seafloor:lesson.seafloor}:{}),...(lesson.map?.roadMode==='manual'?{roadMode:'manual',roadGraph:lesson.map.roadGraph}:{}),...(lesson.interiors?.bindings?.length?{interiorsVersion:1,interiors:lesson.interiors}:{})}):Core.fingerprint({generator:world.generatorVersion,lesson,buildings:world.buildings,trees:world.trees});
  if(worlds.size>=24)worlds.delete(worlds.keys().next().value);worlds.set(cacheKey,world);return world;
 }
  function heightAt(lesson,x,z){return lesson.schema===2?MapGen.heightAt(worldFor(lesson),x,z):0;}
  function canStep(lesson,from,to){return lesson.schema===2?MapGen.canStep(worldFor(lesson),from,to,lesson.closures):walkable(lesson,to.x,to.z);}
  function legacyDefault(subject='english',seed=731204){const lesson=defaultLesson(subject,seed);lesson.schema=1;lesson.generatorVersion=Core.GENERATOR_VERSION;lesson.curriculum={grades:subject==='math'||subject==='english'?[5,6]:[3,4],standardCode:'',source:'https://www.ncic.re.kr/bbs/eduNotice2022/list.do',reviewed:false,notes:'직접 제작한 연습 자료. 성취기준 코드와 학년 적합성은 교사가 원문을 대조해 검수합니다.'};delete lesson.map;delete lesson.seafloorVersion;delete lesson.seafloor;delete lesson.featuresVersion;delete lesson.features;delete lesson.processLessonsVersion;delete lesson.processLessons;return lesson;}
  function program(lesson,commands){
    if(!Array.isArray(commands)||commands.length<1||commands.length>24||commands.some(c=>!['forward','left','right'].includes(c)))fail('PROGRAM_INVALID');
    let x=0,z=0,heading=0;const trail=[{x,z}];const vectors=[[0,-1],[1,0],[0,1],[-1,0]];
    for(const c of commands){if(c==='left')heading=(heading+3)%4;else if(c==='right')heading=(heading+1)%4;else {const [dx,dz]=vectors[heading];for(let i=0;i<12;i++){x+=dx;z+=dz;if(!canStep(lesson,{x:x-dx,z:z-dz},{x,z}))fail('UNSAFE_ROUTE');trail.push({x,z});}}}
    return {x,y:heightAt(lesson,x,z),z,heading,trail};
  }
  return {SUBJECTS,POIS,SOURCE,DEFAULT_PROCESS_LESSONS,clone,defaultLesson,legacyDefault,validate,validateDraft,checkReadiness,walkable,canStep,heightAt,path,worldFor,program,edgeKey};
});
