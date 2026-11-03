'use strict';
const fs = require('fs');
const path = require('path');

const p = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/src/map-editor.js');
let code = fs.readFileSync(p, 'utf8');

code = code.replace(
  "this.$('road-manual').insertAdjacentHTML",
  "this.$('road-manual')?.insertAdjacentHTML?."
);
code = code.replace(
  "this.$('river-width').closest('.map-tools').insertAdjacentHTML",
  "this.$('river-width')?.closest?.('.map-tools')?.insertAdjacentHTML?."
);
code = code.replace(
  "this.$('snap').closest('.row').insertAdjacentHTML",
  "this.$('snap')?.closest?.('.row')?.insertAdjacentHTML?."
);
code = code.replace(
  "this.$('tool').closest('.map-tools').insertAdjacentHTML",
  "this.$('tool')?.closest?.('.map-tools')?.insertAdjacentHTML?."
);

fs.writeFileSync(p, code, 'utf8');
console.log('Optional chaining applied in map-editor.js');
