'use strict';
// Consumed only by fixture checks and the patch generator. No live registry is changed.
const runtimeFiles=['home.html','index.html','teacher.html','student.html','room.html','performance.html','map-lab.html','styles.css','classroom.css','server.cjs','server/store.cjs','server/classroom.cjs','server/platform.cjs','server/tasks.cjs','src/core.js','src/map.js','src/map-editor.js','src/map-lab.js','src/lessons.js','src/app.js','src/api.js','src/teacher.js','src/student.js','src/room.js','src/view.js','src/performance.js','vendor/three.min.js','vendor/THREE_LICENSE.txt'];
function addRuntime(source){
 const needle="'edu-runner-3d':{port:13001,file:'교사용_프로그램/edu-runner-3d/server.js'}};";
 if(!source.includes(needle))throw Error('GATEWAY_BASELINE_CHANGED');
 return source.replace(needle,"'edu-runner-3d':{port:13001,file:'교사용_프로그램/edu-runner-3d/server.js'},'eduworld-3d':{port:13866,file:'experiments/eduworld-3d-prototype/server.cjs'}};")
 .replace('function rewriteHtml(raw,engine,origin,hostingOrigin){',"function rewriteHtml(raw,engine,origin,hostingOrigin){\n if(engine.id==='eduworld-3d')return raw; // Relative URLs and signed identity; no legacy inline bootstrap required.");
}
module.exports={runtimeFiles,addRuntime};
