const fs = require('fs');
const path = require('path');

const labPath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/src/map-lab.js');
let code = fs.readFileSync(labPath, 'utf8');

code = code.replace(
  "window.EduApi.download('eduworld-terrain-'+lesson.seed+'.json',L.validate(lesson))",
  "window.EduApi.download('eduworld-terrain-'+lesson.seed+'.json',L.validateDraft(lesson))"
);

code = code.replace(
  "lesson=L.validate(JSON.parse(await file.text()));",
  "lesson=L.validateDraft(JSON.parse(await file.text()));"
);

fs.writeFileSync(labPath, code, 'utf8');
console.log('src/map-lab.js updated to use validateDraft for exports/imports.');
