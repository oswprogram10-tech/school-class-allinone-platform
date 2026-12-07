// 학생 화면 글꼴(Asta Sans)이 저장소 안에서만 불러와지고, 라이선스 고지와 함께 실리는지 확인한다.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');

const dir = path.join(__dirname, '..', '학생용_프로그램');
const tile = fs.readFileSync(path.join(dir, 'student-tile.css'), 'utf8');
const fontCss = tile.match(/^@import url\("([^"]+)"\);/)[1];
const fontDir = path.join(dir, path.dirname(fontCss));

test('student tile CSS imports the bundled font first and uses it only for student tiles', () => {
  assert.match(fontCss, /^vendor\/fonts\/asta-sans-[\d.]+\/asta-sans\.css$/);
  assert.match(tile, /body\.student-tile:not\(\.theme-high-contrast\) \{[^}]*--tg-font: "Asta Sans",[^}]*font-family: var\(--tg-font\);/);
  assert.doesNotMatch(tile, /fonts\.(googleapis|gstatic)\.com/);
});

test('every font piece named in the font CSS ships with it, under the OFL notice', () => {
  const css = fs.readFileSync(path.join(dir, fontCss), 'utf8');
  const faces = css.match(/@font-face \{[^}]*\}/g);
  assert.ok(faces.length > 50);
  for (const face of faces) {
    assert.match(face, /font-family: 'Asta Sans';/);
    assert.match(face, /unicode-range: /);
    const file = face.match(/url\(\.\/([\w.-]+\.woff2)\)/)[1];
    assert.ok(fs.statSync(path.join(fontDir, file)).size > 0, file);
  }
  assert.doesNotMatch(css, /url\(\s*['"]?https?:/);
  // Every one of the 11,172 hangul syllables (가–힣) and basic Latin letters and digits must have a piece.
  const covered = new Set();
  for (const [, ranges] of css.matchAll(/unicode-range: ([^;]+)/g)) {
    for (const part of ranges.split(',')) {
      const [a, b = a] = part.trim().slice(2).split('-').map(v => parseInt(v, 16));
      for (let c = a; c <= b; c++) covered.add(c);
    }
  }
  for (let c = 0xac00; c <= 0xd7a3; c++) assert.ok(covered.has(c), c.toString(16));
  for (const ch of 'Aa0') assert.ok(covered.has(ch.codePointAt(0)), ch);
  // The hosting build drops .txt files, so the full notice also rides in the CSS header that always ships with the fonts.
  for (const notice of [fs.readFileSync(path.join(fontDir, 'OFL.txt'), 'utf8'), css.slice(0, css.indexOf('@font-face'))]) {
    assert.match(notice, /SIL Open Font License, Version 1\.1/);
    assert.match(notice, /Asta Sans Project Authors/);
    assert.match(notice, /PERMISSION & CONDITIONS/);
  }
});

test('the service worker keeps the font CSS with the app shell', () => {
  const worker = fs.readFileSync(path.join(dir, 'sw.js'), 'utf8');
  assert.ok(worker.includes(`'${fontCss}'`));
});
