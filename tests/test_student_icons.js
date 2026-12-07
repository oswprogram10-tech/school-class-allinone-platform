// 학생 화면 선 아이콘(student-icons.js)과 움직임 CSS가 서로 맞는지 확인한다.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const root = path.join(__dirname, '..');
const dir = path.join(root, '학생용_프로그램');
const source = fs.readFileSync(path.join(dir, 'student-icons.js'), 'utf8');
const css = fs.readFileSync(path.join(dir, 'student-tile.css'), 'utf8');
const essay = fs.readFileSync(path.join(dir, 'essay.js'), 'utf8');

function fakeNode(tag) {
  return {tag, attrs: {}, children: [], dataset: {},
    setAttribute(k, v) { this.attrs[k] = String(v); }, append(...nodes) { this.children.push(...nodes); }};
}
function load() {
  const listeners = [];
  const document = {readyState: 'complete', body: null, createElementNS: (ns, tag) => fakeNode(tag),
    addEventListener: (type) => listeners.push(type), querySelectorAll: () => [], querySelector: () => null};
  const window = {};
  vm.runInNewContext(source, {window, document, setTimeout, clearTimeout});
  return {window, listeners};
}

test('student icons build Lucide-style line svgs with a motion', () => {
  const {window, listeners} = load();
  assert.equal(typeof window.studentIcon, 'function');
  assert.ok(listeners.includes('pointerdown') && listeners.includes('keydown'));
  const svg = window.studentIcon('bell', 'metro-tile-icon');
  assert.equal(svg.attrs.viewBox, '0 0 24 24');
  assert.equal(svg.attrs['stroke-width'], '2');
  assert.equal(svg.attrs['stroke-linecap'], 'round');
  assert.equal(svg.attrs['aria-hidden'], 'true');
  assert.equal(svg.attrs.class, 'sicon metro-tile-icon');
  assert.equal(svg.dataset.motion, 'ring');
  assert.ok(svg.children.length > 0 && svg.children.every(child => child.attrs.pathLength === '1'));
  const lock = window.studentIcon('lock');
  assert.equal(lock.children.filter(child => child.attrs.class === 'sicon-accent').length, 1);
});

test('every start-tile icon name has a line icon', () => {
  const {window} = load();
  const block = essay.match(/const METRO_ICONS = \{([\s\S]*?)\n\};/)[1];
  const names = [...block.matchAll(/^\s*(\w+):'/gm)].map(m => m[1]);
  assert.ok(names.length > 10);
  for (const name of names) assert.ok(window.studentIconKey(name), name);
});

test('every motion used by an icon has CSS and keyframes', () => {
  const motions = new Set(Object.values(JSON.parse(source.match(/const MOTION = (\{[^;]*\});/)[1])));
  for (const motion of motions) {
    assert.match(css, new RegExp(`\\.sicon\\[data-motion="${motion}"\\]`), motion);
  }
  for (const name of [...css.matchAll(/--sicon-[ab]: (sicon-[\w-]+)/g)].map(m => m[1])) {
    assert.match(css, new RegExp(`@keyframes ${name} `), name);
  }
  assert.match(css, /@media \(hover: hover\) and \(pointer: fine\)/);
  assert.match(css, /prefers-reduced-motion: reduce\)[\s\S]*\.sicon > \* \{ animation: none !important; \}/);
});

test('emoji map points only at bundled icons, and the license notice ships with them', () => {
  const icons = JSON.parse(source.match(/const ICONS = (\{.*?\});\n/)[1]);
  const emoji = source.match(/const EMOJI = \{([\s\S]*?)\};/)[1];
  for (const [, name] of emoji.matchAll(/'[^']+': '([\w-]+)'/g)) assert.ok(icons[name], name);
  const notice = fs.readFileSync(path.join(dir, 'vendor', 'lucide-LICENSE.txt'), 'utf8');
  assert.match(notice, /ISC License/);
  assert.match(notice, /Cole Bemis/);
  assert.match(source, /ISC/);
});

test('student pages load the icons before the page script', () => {
  for (const file of ['essay.html', 'inquiry.html', 'video-activity.html', 'game-entry.html']) {
    const html = fs.readFileSync(path.join(dir, file), 'utf8');
    const icons = html.indexOf('student-icons.js');
    assert.ok(icons > 0, file);
    const next = Math.max(html.indexOf('student-page.js'), html.indexOf('student-launch.js'));
    assert.ok(next > icons, file);
  }
  assert.match(fs.readFileSync(path.join(dir, 'sw.js'), 'utf8'), /'student-icons\.js'/);
});
