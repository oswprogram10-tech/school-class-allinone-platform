const fs = require('fs');
const path = require('path');

const regPath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/integration/registry.js');
let code = fs.readFileSync(regPath, 'utf8').replaceAll('\r\n', '\n');

const needle = 'if(!updated.includes("if(engine.id===\'eduworld-3d\')return raw;"))';
const startIdx = code.indexOf(needle);
if (startIdx !== -1) {
  const endIdx = code.indexOf('return updated;', startIdx);
  const replacement = `if(!updated.includes("if(engine.id==='eduworld-3d')return raw;")){
  updated=updated.replace(/function rewriteHtml\\(raw,engine,origin,hostingOrigin(?:,ctx)?\\)\\{/,"function rewriteHtml(raw,engine,origin,hostingOrigin){\\n if(engine.id==='eduworld-3d')return raw; // Relative URLs and signed identity; no legacy inline bootstrap required.");
 }
 `;
  code = code.slice(0, startIdx) + replacement + code.slice(endIdx);
  fs.writeFileSync(regPath, code, 'utf8');
  console.log('addRuntime successfully updated!');
} else {
  console.log('needle not found');
}
