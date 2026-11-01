const fs = require('fs');
const path = require('path');

const filePath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/src/view.js');
let code = fs.readFileSync(filePath, 'utf8');

let normCode = code.replaceAll('\r\n', '\n');

const badLine = "const ground=(x,z)=>M.heightAt(world,x,z);if(world.terrain)this.terrain(world);this.buildBridgeStructures(world);else{";
const goodLine = "const ground=(x,z)=>M.heightAt(world,x,z);if(world.terrain){this.terrain(world);this.buildBridgeStructures(world);}else{";

if (!normCode.includes(badLine)) {
  console.error('badLine not found');
  process.exit(1);
}

normCode = normCode.replace(badLine, goodLine);

fs.writeFileSync(filePath, normCode.replaceAll('\n', '\r\n'), 'utf8');
console.log('Fixed if-else syntax in view.js');
