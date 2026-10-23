(function(root,factory){const api=factory(typeof module==='object'&&module.exports?require('./core.js'):root.EduWorldCore,typeof module==='object'&&module.exports?require('./map.js'):root.EduMap);if(typeof module==='object'&&module.exports)module.exports=api;else root.EduLessons=api;})(typeof globalThis!=='undefined'?globalThis:this,function(Core,MapGen){
  'use strict';
  const SUBJECTS={english:'영어 길 안내',social:'사회 · 우리 동네',math:'수학 · 쌓기나무',science:'과학 · 먹이 관계',safety:'안전 · 경로 코딩'};
  const POIS=[{id:'park',name:'공원',x:0,z:-12},{id:'library',name:'도서관',x:-18,z:-14.4},{id:'museum',name:'박물관',x:18,z:-14.4},{id:'pond',name:'연못',x:18,z:12},{id:'shelter',name:'집결지',x:0,z:24}];
  const SOURCE='https://www.ncic.re.kr/bbs/eduNotice2022/list.do';
  function fail(code){throw Error(code);}
  function clone(value){return JSON.parse(JSON.stringify(value));}
  function defaultLesson(subject='english',seed=731204){
    if(!SUBJECTS[subject])fail('SUBJECT_INVALID');
    return {schema:2,map:MapGen.defaults(),title:SUBJECTS[subject]+' 연습',subject,seed:Core.parseSeed(seed),generatorVersion:MapGen.VERSION,landmarks:clone(POIS),assets:[],closures:[],curriculum:{grades:subject==='math'?[5,6]:subject==='english'?[5,6]:[3,4],standardCode:'',source:SOURCE,reviewed:false,notes:'직접 제작한 연습 자료. 성취기준 코드와 학년 적합성은 교사가 원문을 대조해 검수합니다.'}};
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
  function validate(value){
    if(!value||typeof value!=='object'||Array.isArray(value)||new TextEncoder().encode(JSON.stringify(value)).byteLength>64000)fail('LESSON_INVALID');
    if(!((value.schema===1&&value.generatorVersion===Core.GENERATOR_VERSION)||(value.schema===2&&value.generatorVersion===MapGen.VERSION)))fail('LESSON_VERSION');
    if(typeof value.title!=='string'||!value.title.trim()||value.title.length>80||!SUBJECTS[value.subject])fail('LESSON_TITLE_OR_SUBJECT');
    const lesson={schema:value.schema,title:value.title.trim(),subject:value.subject,seed:Core.parseSeed(value.seed),generatorVersion:value.generatorVersion,landmarks:[],assets:[],closures:[],curriculum:{}};
    if(value.schema===2)lesson.map=MapGen.normalize(value.map);
    if(!Array.isArray(value.landmarks)||value.landmarks.length<3||value.landmarks.length>12)fail('LANDMARKS_INVALID');
    const ids=new Set();
    for(const p of value.landmarks){
      if(!p||!/^[a-z][a-z0-9_-]{0,23}$/.test(p.id)||ids.has(p.id)||typeof p.name!=='string'||p.name.length>32||!p.name.trim()||!Number.isFinite(p.x)||!Number.isFinite(p.z))fail('LANDMARK_INVALID');
      ids.add(p.id);lesson.landmarks.push({id:p.id,name:p.name.trim(),x:p.x,z:p.z});
    }
    if(!['park','library','museum'].every(id=>ids.has(id)))fail('REQUIRED_LANDMARKS');
    if(!Array.isArray(value.assets)||value.assets.length>(lesson.schema===2?200:40)||!Array.isArray(value.closures)||value.closures.length>(lesson.schema===2?100:24))fail('ASSETS_INVALID');
    const baseWorld=lesson.schema===2?MapGen.generate(lesson.seed,lesson.map):null,assetIds=new Set();
    for(const [index,item]of value.assets.entries()){
      if(!item||!['tree','building','sign'].includes(item.type)||!Number.isFinite(item.x)||!Number.isFinite(item.z))fail('ASSET_PLACEMENT');
      if(lesson.schema===1){if(!Number.isInteger(item.x)||!Number.isInteger(item.z)||Math.abs(item.x)>32||Math.abs(item.z)>32||Core.isWalkable(item.x,item.z))fail('ASSET_PLACEMENT');lesson.assets.push({type:item.type,x:item.x,z:item.z});continue;}
      const id=item.id??'prop-'+index,assetId=item.assetId??'builtin:'+item.type,rotation=item.rotation??0,scale=item.scale??1;
      if(typeof id!=='string'||!/^[A-Za-z0-9_-]{1,64}$/.test(id)||assetIds.has(id)||assetId!=='builtin:'+item.type||!Number.isFinite(rotation)||!Number.isFinite(scale)||scale<.4||scale>2.5)fail('ASSET_TRANSFORM');assetIds.add(id);
      const angle=rotation*Math.PI/180,c=Math.cos(angle),s=Math.sin(angle),size=item.type==='building'?[4.5,4.5]:item.type==='tree'?[.6,.6]:[1.6,.25];
      for(const u of [-.5,0,.5])for(const v of [-.5,0,.5]){const x=item.x+(u*size[0]*c-v*size[1]*s)*scale,z=item.z+(u*size[0]*s+v*size[1]*c)*scale;if(!MapGen.onLand(baseWorld,x,z)||MapGen.walkable(baseWorld,x,z))fail('ASSET_PLACEMENT');}
      lesson.assets.push({id,type:item.type,assetId,x:Math.round(item.x*100)/100,z:Math.round(item.z*100)/100,rotation:((rotation%360)+360)%360,scale});
    }
    const edges=new Set(),validEdges=baseWorld?new Set(baseWorld.segments.map(edge=>edge.id)):null;
    for(const edge of value.closures){
      if(!edge||!edge.a||!edge.b||![edge.a,edge.b].every(p=>Number.isFinite(p.x)&&Number.isFinite(p.z)))fail('CLOSURE_INVALID');
      const key=edgeKey(edge);
      if(lesson.schema===2?!validEdges.has(key):(![edge.a,edge.b].every(p=>Core.ROADS.includes(p.x)&&Core.ROADS.includes(p.z))||Math.abs(edge.a.x-edge.b.x)+Math.abs(edge.a.z-edge.b.z)!==12))fail('CLOSURE_INVALID');
      if(edges.has(key))fail('CLOSURE_DUPLICATE');edges.add(key);lesson.closures.push({a:{x:edge.a.x,z:edge.a.z},b:{x:edge.b.x,z:edge.b.z}});
    }
    if(!walkable(lesson,0,0))fail('SPAWN_BLOCKED');
    for(const target of lesson.landmarks)if(!path(lesson,{x:0,z:0},target))fail('DESTINATION_UNREACHABLE:'+target.id);
    const c=value.curriculum;
    if(!c||!Array.isArray(c.grades)||!c.grades.length||c.grades.some(n=>!Number.isInteger(n)||n<3||n>6)||typeof c.source!=='string'||c.source.length>400||!/^https:\/\//.test(c.source)||typeof c.standardCode!=='string'||c.standardCode.length>100||typeof c.notes!=='string'||c.notes.length>1000)fail('CURRICULUM_INVALID');
    lesson.curriculum={grades:[...new Set(c.grades)].sort(),source:c.source,standardCode:c.standardCode,reviewed:c.reviewed===true,notes:c.notes};
    return lesson;
  }
  const worlds=new Map();
  function worldFor(lesson){
    const cacheKey=JSON.stringify(lesson);if(worlds.has(cacheKey))return worlds.get(cacheKey);
    const world=lesson.schema===2?{...MapGen.generate(lesson.seed,lesson.map)}:Core.generateWorld(lesson.seed);
    world.landmarks=Object.fromEntries(lesson.landmarks.map(p=>[p.id,p]));world.assets=clone(lesson.assets);world.closures=clone(lesson.closures);
    world.fingerprint=lesson.schema===2?Core.fingerprint({generator:MapGen.VERSION,terrain:world.terrainHash,landmarks:lesson.landmarks,assets:lesson.assets,closures:lesson.closures}):Core.fingerprint({generator:world.generatorVersion,lesson,buildings:world.buildings,trees:world.trees});
    if(worlds.size>=24)worlds.delete(worlds.keys().next().value);worlds.set(cacheKey,world);return world;
  }
  function heightAt(lesson,x,z){return lesson.schema===2?MapGen.heightAt(worldFor(lesson),x,z):0;}
  function canStep(lesson,from,to){return lesson.schema===2?MapGen.canStep(worldFor(lesson),from,to,lesson.closures):walkable(lesson,to.x,to.z);}
  function legacyDefault(subject='english',seed=731204){const lesson=defaultLesson(subject,seed);lesson.schema=1;lesson.generatorVersion=Core.GENERATOR_VERSION;delete lesson.map;return lesson;}
  function program(lesson,commands){
    if(!Array.isArray(commands)||commands.length<1||commands.length>24||commands.some(c=>!['forward','left','right'].includes(c)))fail('PROGRAM_INVALID');
    let x=0,z=0,heading=0;const trail=[{x,z}];const vectors=[[0,-1],[1,0],[0,1],[-1,0]];
    for(const c of commands){if(c==='left')heading=(heading+3)%4;else if(c==='right')heading=(heading+1)%4;else {const [dx,dz]=vectors[heading];for(let i=0;i<12;i++){x+=dx;z+=dz;if(!canStep(lesson,{x:x-dx,z:z-dz},{x,z}))fail('UNSAFE_ROUTE');trail.push({x,z});}}}
    return {x,y:heightAt(lesson,x,z),z,heading,trail};
  }
  return {SUBJECTS,POIS,SOURCE,clone,defaultLesson,legacyDefault,validate,walkable,canStep,heightAt,path,worldFor,program,edgeKey};
});
