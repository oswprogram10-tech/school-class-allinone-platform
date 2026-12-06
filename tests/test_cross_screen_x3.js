'use strict';
// X3: teacher '오늘' order, readiness card, menu groups and app list copy.
// Source-level and VM checks only: no browser, network or server.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const essay = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay.js'), 'utf8').split(String.fromCharCode(13, 10)).join(String.fromCharCode(10));
// dashboard(parent) (the '오늘' screen) lives in essay-dashboard.js, loaded right after essay.js (plan 5-3).
const dashboard = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-dashboard.js'), 'utf8').split(String.fromCharCode(13, 10)).join(String.fromCharCode(10));
// weeklyCalendarView(parent) (the weekly calendar screen) lives in essay-weekly-calendar.js, loaded after essay.js (plan 5-3).
const weeklyCalendar = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-weekly-calendar.js'), 'utf8').split(String.fromCharCode(13, 10)).join(String.fromCharCode(10));
// problemView(parent) (the teacher's problem authoring screen) lives in essay-problem.js, loaded after essay.js (plan 5-3).
const problemScreen = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-problem.js'), 'utf8').split(String.fromCharCode(13, 10)).join(String.fromCharCode(10));
// openAIAuthoringModal(...) (the AI authoring dialog) lives in essay-ai-authoring.js, loaded after essay.js (plan 5-3).
const aiAuthoringScreen = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-ai-authoring.js'), 'utf8').split(String.fromCharCode(13, 10)).join(String.fromCharCode(10));
// studentAnswer(parent, id, options) (the student's answer screen) lives in essay-student-answer.js, loaded after essay.js (plan 5-3).
const studentAnswerScreen = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-student-answer.js'), 'utf8').split(String.fromCharCode(13, 10)).join(String.fromCharCode(10));
// studentHome(parent) (the student's home screen) lives in essay-student-home.js, loaded after essay.js (plan 5-3).
const studentHomeScreen = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-student-home.js'), 'utf8').split(String.fromCharCode(13, 10)).join(String.fromCharCode(10));
// studentCoursesView(parent) (the student's courses screen) lives in essay-student-courses.js, loaded after essay.js (plan 5-3).
const studentCoursesScreen = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-student-courses.js'), 'utf8').split(String.fromCharCode(13, 10)).join(String.fromCharCode(10));
const launcher = fs.readFileSync(path.join(root, 'cloud', 'site', 'cloud-app-launcher-ui.js'), 'utf8');

// Cut one top-level function out of essay.js by its start and the next line that closes it at column 0.
function sliceFunction(name) {
  const start = essay.indexOf(`function ${name}(`);
  assert.ok(start >= 0, name);
  const end = essay.indexOf('\n}\n', start);
  return essay.slice(start, end + 3);
}

function navContext(cloud) {
  const context = vm.createContext({ console, window: { THINK_GROW_CLOUD: cloud } });
  const layout = essay.slice(essay.indexOf('const TEACHER_NAV_LAYOUT'), essay.indexOf('function teacherNavKeys'));
  vm.runInContext(['function isCloudMode(){ return window.THINK_GROW_CLOUD === true; }',
    sliceFunction('teacherNavGroups'), layout, sliceFunction('teacherNavKeys'), sliceFunction('arrangeTeacherNav'),
    sliceFunction('studentNavGroups')].join('\n'), context);
  vm.runInContext(launcher, context);
  return context;
}

const tests = [];
const test = (name, fn) => tests.push([name, fn]);

test('teacher menu has six groups besides 오늘, no apps group, no 앱 목록 item (MENU-M8), 외부 링크·앱 ends 수업 자료', () => {
  const groups = vm.runInContext('arrangeTeacherNav(teacherNavGroups())', navContext(true));
  const withItems = groups.filter(group => Array.isArray(group.items));
  assert.equal(withItems.length, 6);
  assert.equal(groups.some(group => group.id === 'apps'), false);
  assert.equal(groups.flatMap(group => group.items || []).filter(item => item.href === '/apps.html' || item.label === '앱 목록').length, 0);
  // The last key of 수업 자료 is the combined screen; the app list is reached from inside it.
  const layout = essay.slice(essay.indexOf('const TEACHER_NAV_LAYOUT'), essay.indexOf('function teacherNavKeys'));
  assert.match(layout, /prepare:\[[^\]]*'u:external-links'\]/);
  assert.ok(!layout.includes('/apps.html'));
});

test('teacher menu descriptions carry no development codes', () => {
  const groups = vm.runInContext('arrangeTeacherNav(teacherNavGroups())', navContext(true));
  for (const group of groups) for (const item of group.items || []) assert.doesNotMatch(item.description || '', /\b[ABW]\d{2}\b/, item.label);
});

test('student menu keeps its app group without codes', () => {
  const groups = vm.runInContext('studentNavGroups()', navContext(true));
  const apps = groups.find(group => group.id === 'apps');
  assert.ok(apps);
  assert.equal(apps.items[0].description, '학교에서 함께 쓰는 다른 앱 열기');
});

test('hero panel puts the overview before a closed menu-group fold', () => {
  const hero = sliceFunction('teacherSiteHero');
  assert.match(hero, /panel\.append\(more, groupsFold\)/);
  assert.match(hero, /el\('details', null, \{className:'teacher-hero-groups'\}\)/);
  assert.match(hero, /메뉴별 바로가기/);
  assert.doesNotMatch(hero, /padStart/);
  assert.doesNotMatch(hero, /teacher-hero-row-num/);
  assert.match(hero, /'지금 할 일'/);
  assert.match(hero, /if\(index > 0\) groupsFold\.open = true/);
  assert.doesNotMatch(hero, /slice\(0, 8\)/);
});

test('readiness card drops measurements and explains in plain words', () => {
  const body = dashboard.slice(dashboard.indexOf('function renderReadiness()'), dashboard.indexOf('function renderFeatures'));
  for (const bad of ['로그인 측정', '35명 동시 접속', 'p95', 'is-mono', '자가 보고', '자동 인증']) assert.ok(!body.includes(bad), bad);
  assert.ok(body.includes('처음 설정을 모두 마쳤습니다.'));
  assert.ok(dashboard.includes("card(parent,'처음 설정 남은 일','04 · 설정')"));
  assert.ok(!(essay + dashboard + weeklyCalendar + problemScreen + aiAuthoringScreen + studentAnswerScreen + studentHomeScreen + studentCoursesScreen).includes("'운영 준비 상태'"));
  const note = dashboard.slice(dashboard.indexOf('dashboardNote(readinessCard'), dashboard.indexOf('const readinessBody'));
  assert.doesNotMatch(note, /35명|p95|동시 접속/);
});

test('dock draws every item (no cap) and wraps', () => {
  const hero = sliceFunction('teacherSiteHero');
  assert.match(hero, /group\.items\.forEach\(item =>/);
  const css = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay.css'), 'utf8');
  assert.match(css, /\.teacher-hero-dock \{[^}]*flex-wrap: wrap/);
});

test('app list sources show no B21/B22 and apps.css has no fixed colors', () => {
  const strip = text => text.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');
  for (const name of ['apps.html', 'apps.js', 'apps.css', 'cloud-app-launcher-ui.js']) {
    assert.doesNotMatch(strip(fs.readFileSync(path.join(root, 'cloud', 'site', name), 'utf8')), /B2[12]/, name);
  }
  assert.doesNotMatch(strip(fs.readFileSync(path.join(root, 'cloud', 'site', 'apps.css'), 'utf8')), /#[0-9a-fA-F]{3,8}|rgba?\(/);
});

let failed = 0;
for (const [name, fn] of tests) {
  try { fn(); console.log(`ok - ${name}`); } catch (error) { failed += 1; console.log(`not ok - ${name}\n${error.stack}`); }
}
if (failed) process.exitCode = 1;
