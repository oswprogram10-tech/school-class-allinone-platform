const fs = require('fs');
const path = require('path');

const regPath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/integration/registry.js');
let code = fs.readFileSync(regPath, 'utf8');

const oldCheck = ` if(!updated.includes("if(engine.id==='eduworld-3d')return raw;"))
  updated=updated.replace('function rewriteHtml(raw,engine,origin,hostingOrigin){',"function rewriteHtml(raw,engine,origin,hostingOrigin){\\n if(engine.id==='eduworld-3d')return raw; // Relative URLs and signed identity; no legacy inline bootstrap required.");`;

const newCheck = ` if(!updated.includes("if(engine.id==='eduworld-3d')return raw;"))
  updated=updated.replace(/function rewriteHtml\\(raw,engine,origin,hostingOrigin(?:,ctx)?\\)\\{/,"function rewriteHtml(raw,engine,origin,hostingOrigin){\\n if(engine.id==='eduworld-3d')return raw; // Relative URLs and signed identity; no legacy inline bootstrap required.");`;

code = code.replace(oldCheck, newCheck);
fs.writeFileSync(regPath, code, 'utf8');
console.log('integration/registry.js addRuntime updated to handle optional ctx parameter.');
