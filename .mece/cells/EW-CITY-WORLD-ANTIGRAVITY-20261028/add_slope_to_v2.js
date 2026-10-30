const fs = require('fs');
const path = require('path');

const mapPath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/src/map.js');
let code = fs.readFileSync(mapPath, 'utf8').replaceAll('\r\n', '\n');

// In normalizeRoadGraphV2:
const v2Target = "   const seg={id:s.id,from:s.from,to:s.to,width:round(width)};\n   seg.type=['ground','bridge','ramp'].includes(s.type)?s.type:'ground';";
const v2Replacement = `   const fn=nodes.find(n=>n.id===s.from),tn=nodes.find(n=>n.id===s.to);
   if(fn&&tn&&fn.y!==undefined&&tn.y!==undefined){
    const len=Math.hypot(tn.x-fn.x,tn.z-fn.z);
    if(len>1e-4&&Math.abs(tn.y-fn.y)/len>MAX_GRADE+.002)fail('ROAD_TOO_STEEP');
   }
   const seg={id:s.id,from:s.from,to:s.to,width:round(width)};
   seg.type=['ground','bridge','ramp'].includes(s.type)?s.type:'ground';`;

if (code.includes(v2Target)) {
  code = code.replace(v2Target, v2Replacement);
  fs.writeFileSync(mapPath, code, 'utf8');
  console.log('Slope check added to normalizeRoadGraphV2');
} else {
  console.log('v2Target not matched');
}
