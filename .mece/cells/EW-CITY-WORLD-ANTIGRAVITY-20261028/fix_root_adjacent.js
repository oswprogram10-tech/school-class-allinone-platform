'use strict';
const fs = require('fs');
const path = require('path');

const p = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/src/map-editor.js');
let code = fs.readFileSync(p, 'utf8');

code = code.replace(
  "root.insertAdjacentHTML('afterbegin',",
  "root?.insertAdjacentHTML?.('afterbegin',"
);

fs.writeFileSync(p, code, 'utf8');
console.log('root.insertAdjacentHTML guarded.');
