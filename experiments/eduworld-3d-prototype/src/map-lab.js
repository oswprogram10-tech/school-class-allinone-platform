(() => {
 'use strict';const $=s=>document.querySelector(s),L=window.EduLessons;let lesson=window.EduEntryLesson?L.validate(window.EduEntryLesson):window.EduEntryPilot?window.EduSpaces.pilot(L.defaultLesson(),L.validate):L.defaultLesson();
 const notice=(text,error=false)=>{$('#lab-status').textContent=text;$('#lab-status').classList.toggle('error',error);};
 function details(){const world=L.worldFor(lesson);$('#lab-seed').value=lesson.seed;$('#lab-details').textContent=JSON.stringify({version:'0.4.0',schema:lesson.schema,seed:lesson.seed,map:lesson.map||null,hash:world.fingerprint,bounds:world.bounds||{minX:-42,maxX:42,minZ:-42,maxZ:42},landCells:world.terrain?.cells.filter(Boolean).length||null,roadSegments:world.segments?.length||null,minimumHeight:world.terrain?Math.min(...world.terrain.heights):0,maximumHeight:world.terrain?Math.max(...world.terrain.heights):0,props:lesson.assets.length,terrainFeatures:(lesson.features||[]).length,generatedRiver:world.generatedRiver?'yes':'no'},null,2);}
 const editor=new window.EduMapEditor($('#lab-editor'),{lesson,onChange:value=>{lesson=value;details();},onNotice:notice});details();
 const safe=fn=>async()=>{try{await fn();}catch(error){notice(error.message,true);}};
 $('#lab-generate').addEventListener('click',safe(()=>editor.changeSeed(window.EduWorldCore.parseSeed($('#lab-seed').value.trim()))));$('#lab-next').addEventListener('click',safe(()=>editor.changeSeed((lesson.seed+17)>>>0)));
 $('#lab-export').addEventListener('click',safe(()=>window.EduApi.download('eduworld-terrain-'+lesson.seed+'.json',L.validate(lesson))));
 $('#lab-import').addEventListener('change',safe(async()=>{const file=$('#lab-import').files[0];if(!file)return;if(file.size>64000)throw Error('수업 JSON은 64KB 이하로 준비해 주세요.');lesson=L.validate(JSON.parse(await file.text()));editor.setLesson(lesson);details();$('#lab-import').value='';notice('수업을 불러왔습니다. 기존 수업 파일은 변경하지 않았습니다.');}));
 window.addEventListener('pagehide',event=>{if(!event.persisted)editor.dispose();});
})();
