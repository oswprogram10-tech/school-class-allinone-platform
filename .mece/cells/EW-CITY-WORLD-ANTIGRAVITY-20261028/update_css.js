const fs = require('fs');
const path = require('path');

const cssPath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/classroom.css');
let css = fs.readFileSync(cssPath, 'utf8');

const extraCss = `
/* Readiness and Demo UI Styles */
.tag.ready{background:#e2f0d9;color:#385723;border:1px solid #b8dbab;font-weight:700}
.tag.draft{background:#fff2cc;color:#7f6000;border:1px solid #ffe082}
.demo-card{background:#f8f4fc;border:1px solid #d8c7ed}
.demo-card h2{color:#5b2e8a}
.demo-banner{background:#f0e6fa;border:1px solid #c9aee6;color:#4f267a;padding:10px 14px;border-radius:10px;margin-bottom:12px;display:flex;align-items:center;justify-content:space-between;gap:8px}
[data-map="snap-bar"]{margin-top:8px;padding:8px 12px;background:#f3f6ee;border:1px solid #dce5d4;border-radius:9px}
[data-map="road-bar"]{margin-top:8px;padding:8px 12px;background:#fdfaf2;border:1px solid #ebd9ba;border-radius:9px}
[data-map="walk-bar"]{margin-top:8px;padding:8px 12px;background:#edf5ee;border:1px solid #cde0d0;border-radius:9px}
`;

if (!css.includes('.tag.ready')) {
  css += extraCss;
  fs.writeFileSync(cssPath, css, 'utf8');
  console.log('classroom.css updated with readiness and demo styles.');
}
