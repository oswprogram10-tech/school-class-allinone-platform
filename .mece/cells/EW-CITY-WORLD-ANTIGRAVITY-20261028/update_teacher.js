const fs = require('fs');
const path = require('path');

const teacherPath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/src/teacher.js');
let code = fs.readFileSync(teacherPath, 'utf8');

// Replace validate with validateDraft in readDraft
code = code.replace(
  "return Lessons.validate(draft);",
  "return Lessons.validateDraft(draft);"
);

// Replace validate with validateDraft in import-lesson
code = code.replace(
  "draft=Lessons.validate(JSON.parse(await file.text()));",
  "draft=Lessons.validateDraft(JSON.parse(await file.text()));"
);

fs.writeFileSync(teacherPath, code, 'utf8');
console.log('src/teacher.js successfully updated.');
