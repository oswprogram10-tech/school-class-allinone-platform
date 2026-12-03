'use strict';
// Z4: shared SVG graphs, the pure student status rows of the 06 card, and the statistics canvas replacement.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');
const read = file => fs.readFileSync(path.join(root, file), 'utf8').split('\r\n').join('\n');
const essay = read('학생용_프로그램/essay.js');
// dashboard(parent) (the '오늘' screen) lives in essay-dashboard.js, loaded right after essay.js (plan 5-3).
const dashboard = read('학생용_프로그램/essay-dashboard.js');
const extra = read('학생용_프로그램/essay-extra.js');
const css = read('학생용_프로그램/essay.css');

class Node {
  constructor(tag) { this.tag = tag; this.children = []; this.attrs = {}; this.textContent = ''; this.className = ''; }
  setAttribute(key, value) { this.attrs[key] = String(value); }
  append(...items) { this.children.push(...items); }
  all() { return this.children.flatMap(child => [child, ...child.all()]); }
  find(tag) { return this.all().filter(node => node.tag === tag); }
}

function load() {
  const start = essay.indexOf('// tg-svg-start');
  const end = essay.indexOf('// tg-svg-end');
  assert.ok(start > 0 && end > start, 'svg block found');
  const context = vm.createContext({
    console,
    document: {
      createElementNS: (ns, tag) => { assert.equal(ns, 'http://www.w3.org/2000/svg'); return new Node(tag); },
      createElement: tag => new Node(tag),
    },
  });
  vm.runInContext(essay.slice(start, end) + '\nthis.tgBarSvg=tgBarSvg;this.tgLineSvg=tgLineSvg;this.studentStatusRows=studentStatusRows;', context);
  return context;
}
const g = load();
const asText = node => JSON.stringify([node.attrs, node.all().map(n => n.attrs)]);
const hasHex = text => /#[0-9a-fA-F]{3,6}/.test(text);

test('tgBarSvg: empty total draws one empty cell, with role, aria-label and title', () => {
  const svg = g.tgBarSvg([{ value: 0, kind: 'done' }, { value: 0, kind: 'miss' }], { label: '없음' });
  assert.equal(svg.attrs.role, 'img');
  assert.equal(svg.attrs['aria-label'], '없음');
  assert.equal(svg.attrs.viewBox, '0 0 120 10');
  assert.equal(svg.find('title')[0].textContent, '없음');
  const rects = svg.find('rect');
  assert.equal(rects.length, 1);
  assert.equal(rects[0].attrs.class, 'tg-svg-empty');
  assert.ok(!hasHex(asText(svg)));
});

test('tgBarSvg: parts are proportional and zero parts are skipped', () => {
  const svg = g.tgBarSvg([{ value: 1, kind: 'done' }, { value: 3, kind: 'miss' }, { value: 0, kind: 'help' }], { label: 'x', width: 100 });
  const rects = svg.find('rect');
  assert.deepEqual(rects.map(r => r.attrs.class), ['tg-svg-done', 'tg-svg-miss']);
  assert.equal(Number(rects[0].attrs.width), 25);
  assert.equal(Number(rects[1].attrs.width), 75);
  assert.equal(g.tgBarSvg(undefined, { label: 'n' }).find('rect').length, 1);
});

const pts = n => Array.from({ length: n }, (_, i) => ({ x: `${i + 1}/1`, y: (i + 1) / n, title: `점 ${i + 1}` }));
const xTexts = wrap => wrap.find('svg')[0].find('text').filter(t => /^\d+\/1$/.test(t.textContent));

test('tgLineSvg: circle counts, polyline only from two points, no hex colour', () => {
  for (const n of [1, 3, 12]) {
    const wrap = g.tgLineSvg(pts(n), { label: `그래프 ${n}` });
    const svg = wrap.find('svg')[0];
    assert.equal(svg.find('circle').length, n);
    assert.equal(svg.find('polyline').length, n > 1 ? 1 : 0);
    assert.equal(svg.attrs.role, 'img');
    assert.equal(svg.attrs['aria-label'], `그래프 ${n}`);
    assert.equal(svg.attrs.viewBox, '0 0 640 200');
    assert.ok(svg.find('circle').every(c => c.find('title').length === 1 && c.attrs.r === '4'));
    assert.ok(!hasHex(asText(wrap)));
  }
});

test('tgLineSvg: axis labels 0/50%/100%; x labels all up to 8 points, otherwise first, middle, last', () => {
  const small = g.tgLineSvg(pts(8), { label: 'a' });
  assert.deepEqual(small.find('svg')[0].find('text').map(t => t.textContent).slice(0, 3), ['0', '50%', '100%']);
  assert.equal(xTexts(small).length, 8);
  const big = g.tgLineSvg(pts(12), { label: 'a' });
  assert.deepEqual(xTexts(big).map(t => t.textContent), ['1/1', '6/1', '12/1']);
});

test('tgLineSvg: has a 표로 보기 table with one row per point', () => {
  const wrap = g.tgLineSvg(pts(3), { label: 'a' });
  const details = wrap.find('details')[0];
  assert.ok(details);
  assert.equal(details.find('summary')[0].textContent, '표로 보기');
  assert.equal(details.find('tr').length, 4);
});

const students = [{ id: 's1', number: 1, name: '가' }, { id: 's2', number: 2, name: '나' }, { id: 's3', number: 3, name: '다' }, { id: 's4', number: 4, name: '라' }];
const assignments = [{ id: 'a1' }, { id: 'a2' }];
const reports = new Map([
  ['a1', { students: [{ student_id: 's1', submission_status: 'submitted' }, { student_id: 's2', submission_status: 'not_submitted' }, { student_id: 's3', submission_status: 'resubmission_complete' }] }],
  ['a2', { students: [{ student_id: 's1', submission_status: 'not_submitted' }, { student_id: 's2', submission_status: 'not_submitted' }] }],
]);
const help = (more = {}) => ({ category: 'help', count: 1, ...more });

test('studentStatusRows: target assignments, submitted and help counts', () => {
  const rows = g.studentStatusRows(students, assignments, reports, [help({ studentId: 's2' }), help({ studentId: 's2' }), help({ studentId: 's1', count: 0 }), { category: 'missing', count: 3, studentId: 's1' }]);
  const by = Object.fromEntries(rows.map(r => [r.id, r]));
  assert.deepEqual([by.s1.total, by.s1.submitted, by.s1.missing, by.s1.help], [2, 1, 1, 0]);
  assert.deepEqual([by.s2.total, by.s2.submitted, by.s2.help], [2, 0, 2]);
  assert.deepEqual([by.s3.total, by.s3.submitted], [1, 1]);
  assert.deepEqual([by.s4.total, by.s4.submitted, by.s4.help], [0, 0, 0]);
  assert.deepEqual(rows.map(r => r.number), [1, 2, 3, 4]);
});

test('studentStatusRows: unloaded reports are counted as unknown, not as missing', () => {
  const rows = g.studentStatusRows(students, [...assignments, { id: 'a3' }], reports, []);
  assert.ok(rows.every(r => r.unknown === 1));
  assert.equal(rows.find(r => r.id === 's1').total, 2);
});

test('studentStatusRows: helps without student_id match by name', () => {
  const rows = g.studentStatusRows(students, assignments, reports, [help({ studentId: '', studentName: '다' }), help({ studentName: '없는 학생' })]);
  assert.equal(rows.find(r => r.id === 's3').help, 1);
  assert.equal(rows.reduce((n, r) => n + r.help, 0), 1);
});

test('studentStatusRows: attention sort is help desc, missing desc, number', () => {
  const rows = g.studentStatusRows(students, assignments, reports, [help({ studentId: 's3' }), help({ studentId: 's3' }), help({ studentId: 's1' })], 'attention');
  assert.deepEqual(rows.map(r => r.id), ['s3', 's1', 's2', 's4']);
  const noHelp = g.studentStatusRows(students, assignments, reports, [], 'attention');
  assert.deepEqual(noHelp.map(r => r.id), ['s2', 's1', 's3', 's4']);
});

test('dashboard wiring: 06 card sits before 05, student ids are kept, no score in the card', () => {
  assert.ok(dashboard.indexOf("'06 · 학생'") > dashboard.indexOf("'04 · 설정'"));
  assert.ok(dashboard.indexOf("'06 · 학생'") < dashboard.indexOf("'05 · 바로가기'"));
  assert.match(dashboard, /studentId:request\.student_id\|\|''/);
  assert.match(dashboard, /renderReadiness\(\);renderStudents\(\);renderFeatures\(\);/);
  const body = dashboard.slice(dashboard.indexOf('function renderStudents()'), dashboard.indexOf('function renderFeatures()'));
  assert.ok(!/score|level|answer/.test(body));
});

test('SVG css uses tokens only', () => {
  const block = css.slice(css.indexOf('/* Z4:')).replace(/ /g, '');
  ['tg-svg-done{fill:var(--tg-accent)', 'tg-svg-miss{fill:var(--tg-danger-soft)', 'tg-svg-help{fill:var(--tg-warning)', 'tg-svg-empty{fill:var(--tg-surface-2)', 'tg-svg-dot{fill:var(--tg-accent)']
    .forEach(rule => assert.ok(block.includes(rule), rule));
  assert.ok(!hasHex(block));
});

test('statistics uses tgLineSvg, no canvas or fixed colour', () => {
  assert.ok(!extra.includes("getContext('2d')"));
  assert.ok(!extra.includes('#216747'));
  assert.ok(extra.includes('tgLineSvg('));
});
