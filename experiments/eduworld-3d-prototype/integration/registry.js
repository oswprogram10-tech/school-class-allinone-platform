'use strict';
// Consumed only by fixture checks and the patch generator. No live registry is changed.
const fs=require('node:fs');
const path=require('node:path');
const GAME=path.resolve(__dirname,'..');
const runtimeBase=['home.html','index.html','teacher.html','student.html','room.html','performance.html','map-lab.html','styles.css','classroom.css','assets/asset-catalog.json','server.cjs','server/store.cjs','server/classroom.cjs','server/spaces.cjs','server/platform.cjs','server/tasks.cjs','src/core.js','src/assets.js','src/spaces.js','src/interior-view.js','src/entry-controls.js','src/entry-editor.js','src/glb-loader.js','src/terrain.js','src/process.js','src/map.js','src/map-editor.js','src/map-lab.js','src/lessons.js','src/app.js','src/api.js','src/teacher.js','src/student.js','src/room.js','src/view.js','src/performance.js','vendor/three.min.js','vendor/THREE_LICENSE.txt'];
function findGlb(dir,root=GAME){
 const found=[];
 if(!fs.existsSync(dir))return found;
 for(const entry of fs.readdirSync(dir,{withFileTypes:true})){
  const full=path.join(dir,entry.name);
  if(entry.isSymbolicLink())continue;
  if(entry.isDirectory())found.push(...findGlb(full,root));
  else if(entry.isFile()&&entry.name.toLowerCase().endsWith('.glb'))found.push(path.relative(root,full).split(path.sep).join('/'));
 }
 return found;
}
const runtimeFiles=[...runtimeBase,...findGlb(path.join(GAME,'assets')).sort()];
function addRuntime(source){
 const needle="'edu-runner-3d':{port:13001,file:'교사용_프로그램/edu-runner-3d/server.js'}};";
 let updated=source;
 if(!updated.includes("'eduworld-3d':{port:13866,file:'experiments/eduworld-3d-prototype/server.cjs'}")){
  if(!updated.includes(needle))throw Error('GATEWAY_BASELINE_CHANGED');
  updated=updated.replace(needle,"'edu-runner-3d':{port:13001,file:'교사용_프로그램/edu-runner-3d/server.js'},'eduworld-3d':{port:13866,file:'experiments/eduworld-3d-prototype/server.cjs'}};");
 }
 if(!updated.includes("if(engine.id==='eduworld-3d')return raw;")){
  updated=updated.replace(/function rewriteHtml\(raw,engine,origin,hostingOrigin(?:,ctx)?\)\{/,"function rewriteHtml(raw,engine,origin,hostingOrigin){\n if(engine.id==='eduworld-3d')return raw; // Relative URLs and signed identity; no legacy inline bootstrap required.");
 }
 return updated;
}
module.exports={runtimeFiles,addRuntime,findGlb};
