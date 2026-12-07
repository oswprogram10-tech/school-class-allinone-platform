#!/usr/bin/env node
// 학생 화면 글꼴(Asta Sans)을 저장소 안에 직접 넣는다. 외부 글꼴 서버(CDN)를 부르지 않으려고 쓴다.
//
// 쓰는 법 (작업 폴더 밖 임시 폴더에서):
//   npm pack @fontsource-variable/asta-sans@5.3.1 && tar -xzf fontsource-variable-asta-sans-5.3.1.tgz
//   node scripts/build_student_font.js <풀어 놓은 폴더>/package
//
// 출처: Google Fonts의 Asta Sans(42dot, SIL Open Font License 1.1)를 Fontsource가 유니코드 구간별
// woff2 조각으로 나눈 묶음. 브라우저는 화면에 나온 글자가 든 조각만 내려받는다.
// 결과: 학생용_프로그램/vendor/fonts/asta-sans-<버전>/ 아래 woff2 조각, asta-sans.css, OFL.txt
'use strict';
const fs = require('fs');
const path = require('path');

const source = process.argv[2];
if (!source) { console.error('사용법: node scripts/build_student_font.js <fontsource 패키지 폴더>'); process.exit(1); }
const pkg = JSON.parse(fs.readFileSync(path.join(source, 'package.json'), 'utf8'));
if (pkg.name !== '@fontsource-variable/asta-sans') throw new Error('예상한 묶음이 아닙니다: ' + pkg.name);
if (pkg.license !== 'OFL-1.1') throw new Error('라이선스가 OFL-1.1이 아닙니다: ' + pkg.license);

const root = path.join(__dirname, '..');
const folder = 'asta-sans-' + pkg.version;
const target = path.join(root, '학생용_프로그램', 'vendor', 'fonts', folder);
fs.rmSync(target, {recursive: true, force: true});
fs.mkdirSync(target, {recursive: true});

// 기울임꼴은 쓰지 않으므로 똑바로 선 글꼴(normal)만 옮긴다.
const css = fs.readFileSync(path.join(source, 'index.css'), 'utf8');
const blocks = css.match(/@font-face\s*\{[^}]*\}/g) || [];
const out = [];
for (const block of blocks) {
  if (!/font-style:\s*normal/.test(block)) continue;
  const file = block.match(/url\(\.\/files\/([\w.-]+\.woff2)\)/)[1];
  fs.copyFileSync(path.join(source, 'files', file), path.join(target, file));
  out.push(block
    .replace(/font-family:\s*'[^']+'/, "font-family: 'Asta Sans'")
    .replace(/url\(\.\/files\//, 'url(./')
    .replace(/font-display:\s*\w+/, 'font-display: swap'));
}
if (out.length < 50) throw new Error('글꼴 조각이 너무 적습니다: ' + out.length);

// 배포 빌드(scripts/firebase_prepare.py)는 .txt를 싣지 않으므로, 글꼴과 늘 함께 실리는 이 CSS 머리에
// OFL 고지 전문을 넣는다(OFL은 사람이 읽을 수 있는 머리글로 고지를 싣는 것을 허용한다).
const license = fs.readFileSync(path.join(source, 'LICENSE'), 'utf8').trim();
if (license.includes('*/')) throw new Error('라이선스 글에 CSS 주석 끝 표시가 있습니다');
const header = `/* Asta Sans ${pkg.version} — 학생 화면 글꼴. scripts/build_student_font.js가 만든 파일이니 손으로 고치지 않는다.
   조각 나누기: Fontsource (https://fontsource.org). 아래는 글꼴 라이선스 전문이다(같은 폴더 OFL.txt와 같음).

${license}
*/\n`;
fs.writeFileSync(path.join(target, 'asta-sans.css'), header + out.join('\n') + '\n');
fs.copyFileSync(path.join(source, 'LICENSE'), path.join(target, 'OFL.txt'));
console.log(`${folder}: 글꼴 조각 ${out.length}개를 옮겼습니다.`);
