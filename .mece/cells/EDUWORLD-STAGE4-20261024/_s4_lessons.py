# -*- coding: utf-8 -*-
p='experiments/eduworld-3d-prototype/src/lessons.js'
s=open(p,encoding='utf-8').read()

# 1. defaultLesson: seafloor version + defaults
old="""return {schema:2,map:MapGen.defaults(),title:SUBJECTS[subject]+' 연습',subject,seed:Core.parseSeed(seed),generatorVersion:MapGen.VERSION,landmarks:clone(POIS),assets:[],featuresVersion:1,features:[],closures:[],processLessonsVersion:1,processLessons:clone(DEFAULT_PROCESS_LESSONS),curriculum:"""
new="""return {schema:2,map:MapGen.defaults(),title:SUBJECTS[subject]+' 연습',subject,seed:Core.parseSeed(seed),generatorVersion:MapGen.VERSION,landmarks:clone(POIS),assets:[],featuresVersion:1,features:[],closures:[],seafloorVersion:1,seafloor:{version:1,maxDepth:14,contourInterval:3,spots:[]},processLessonsVersion:1,processLessons:clone(DEFAULT_PROCESS_LESSONS),curriculum:"""
assert old in s; s=s.replace(old,new,1)

# 2. validate: seafloor version contract + spot validation, right after features block
old2="""    if(value.schema===2){
     const featuresVersion=value.featuresVersion===undefined?1:value.featuresVersion;
     if(featuresVersion!==1)fail('FEATURES_VERSION_INVALID');
     lesson.featuresVersion=1;"""
new2="""    if(value.schema===2){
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
     lesson.featuresVersion=1;"""
assert old2 in s; s=s.replace(old2,new2,1)

# 3. fingerprint: include seafloor only when it has content (spots), preserving
#    legacy fingerprints for lessons without teacher seafloor edits
old3="""...(lesson.features?.length?{features:lesson.features}:{}),...(lesson.map?.roadMode==='manual'?{roadMode:'manual',roadGraph:lesson.map.roadGraph}:{})"""
new3="""...(lesson.features?.length?{features:lesson.features}:{}),...(lesson.seafloor?.spots?.length?{seafloor:lesson.seafloor}:{}),...(lesson.map?.roadMode==='manual'?{roadMode:'manual',roadGraph:lesson.map.roadGraph}:{})"""
assert old3 in s; s=s.replace(old3,new3,1)

# 4. worldFor: attach seafloor config to the derived world
old4="""  if(lesson.schema===2){world.features=clone(lesson.features||[]);"""
new4="""  if(lesson.schema===2){world.features=clone(lesson.features||[]);MapGen.attachSeafloor(world,lesson.seafloor);"""
assert old4 in s; s=s.replace(old4,new4,1)
open(p,'w',encoding='utf-8').write(s)
print('lessons ok')
