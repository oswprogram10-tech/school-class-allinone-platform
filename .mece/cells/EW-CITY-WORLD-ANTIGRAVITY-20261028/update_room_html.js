const fs = require('fs');
const path = require('path');

const roomHtmlPath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/room.html');
let html = fs.readFileSync(roomHtmlPath, 'utf8');

if (!html.includes('id="follow-teacher"')) {
  html = html.replace(
    '<button id="reset-camera"',
    '<button id="follow-teacher" hidden>교사 따라 보기</button><button id="reset-camera"'
  );
  fs.writeFileSync(roomHtmlPath, html, 'utf8');
  console.log('room.html updated with #follow-teacher');
} else {
  console.log('#follow-teacher already in room.html');
}
