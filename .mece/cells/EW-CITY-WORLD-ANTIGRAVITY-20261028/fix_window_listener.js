const fs = require('fs');
const path = require('path');

const editorPath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/src/map-editor.js');
let code = fs.readFileSync(editorPath, 'utf8');

code = code.replace(
  "window.addEventListener('keydown',event=>{",
  "if(typeof window!=='undefined'&&typeof window.addEventListener==='function')window.addEventListener('keydown',event=>{"
);

fs.writeFileSync(editorPath, code, 'utf8');
console.log('window.addEventListener guarded in src/map-editor.js');
