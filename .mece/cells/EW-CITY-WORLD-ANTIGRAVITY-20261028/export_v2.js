const fs = require('fs');
const path = require('path');

const mapPath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/src/map.js');
let code = fs.readFileSync(mapPath, 'utf8');

code = code.replace(
  "normalizeRoadGraph,sampleCurve,",
  "normalizeRoadGraph,normalizeRoadGraphV2,sampleCurve,"
);

fs.writeFileSync(mapPath, code, 'utf8');
console.log('normalizeRoadGraphV2 exported from src/map.js');
