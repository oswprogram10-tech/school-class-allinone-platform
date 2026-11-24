'use strict';
// MENU-M1: teacher menu order, names and descriptions. Source-level and VM checks only.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const nl = text => text.split(String.fromCharCode(13, 10)).join(String.fromCharCode(10));
const essay = nl(fs.readFileSync(path.join(root, '학생용_프로그램', 'essay.js'), 'utf8'));
const diagUi = nl(fs.readFileSync(path.join(root, 'cloud', 'site', 'cloud-classroom-diagnostics-ui.js'), 'utf8'));

function sliceFunction(name) {
  const start = essay.indexOf(`function ${name}(`);
  assert.ok(start >= 0, name);
  const end = essay.indexOf('\n}\n', start);
  return essay.slice(start, end + 3);
}

function navContext(cloud, withCourses = true) {
  const context = vm.createContext({ console, window: { THINK_GROW_CLOUD: cloud, THINK_GROW_CLOUD_GAME_LINKS: cloud } });
  const layout = essay.slice(essay.indexOf('const TEACHER_NAV_LAYOUT'), essay.indexOf('function teacherNavKeys'));
  const heroStart = essay.indexOf('const TEACHER_HERO_COPY');
  const hero = essay.slice(heroStart, essay.indexOf('};', heroStart) + 2);
  vm.runInContext(['function isCloudMode(){ return window.THINK_GROW_CLOUD === true; }',
    'function classroomDiagnosisView(){}', withCourses ? 'function coursesView(){}' : '',
    sliceFunction('teacherNavGroups'), layout, sliceFunction('teacherNavKeys'),
    sliceFunction('arrangeTeacherNav'), hero].join('\n'), context);
  return context;
}

// extra(groups) may push fake items from "other modules" before arranging.
function arranged(cloud, extra, withCourses = true) {
  const ctx = navContext(cloud, withCourses);
  ctx.extra = extra || (() => {});
  return vm.runInContext('(() => { const g = teacherNavGroups(); extra(g); return arrangeTeacherNav(g); })()', ctx);
}
const keys = (groups, id) => Array.from(groups.find(group => group.id === id).items
  , item => item.view || (item.utility && "u:" + item.utility) || (item.id && "#" + item.id) || item.href);

const tests = [];
const test = (name, fn) => tests.push([name, fn]);

test('online: live and prepare order', () => {
  const groups = arranged(true);
  assert.deepEqual(keys(groups, 'live'), ['calendar', 'diagnostics', 'videos', '#cloud-game-link', '#cloud-vote-link']);
  assert.deepEqual(keys(groups, 'prepare').slice(0, 6), ['curriculum', 'problems', 'u:inquiry', 'courses', '#marketplace-link']);
});

test('MENU-M5: classroom PC (no coursesView) keeps 수업 템플릿 and has no 수업 설계', () => {
  const groups = arranged(false, null, false);
  const prepare = keys(groups, 'prepare');
  assert.ok(prepare.includes('templates') && !prepare.includes('courses'), prepare.join());
  const item = groups.find(group => group.id === 'prepare').items.find(entry => entry.view === 'templates');
  assert.equal(item.label, '수업 템플릿');
  const online = groups.length && arranged(true).find(group => group.id === 'prepare').items;
  assert.ok(!online.some(entry => entry.view === 'templates'));
  assert.equal(online.find(entry => entry.view === 'courses').label, '수업 설계');
});

test('class order with fake items from other modules', () => {
  const groups = arranged(true, g => {
    const get = id => g.find(group => group.id === id).items;
    ['seating', 'attendance', 'wellbeing', 'points', 'class-showcase'].forEach(u => get('learn').push({ utility: u, label: u }));
    get('settings').push({ utility: 'guardian-sharing', label: 'g' });
    get('live').push({ utility: 'class-focus', label: 'f' });
  });
  assert.deepEqual(keys(groups, 'class'), ['classes', 'u:seating', 'u:guardian-sharing', 'u:attendance', 'u:wellbeing', 'u:points', 'u:class-showcase', 'coteachers', 'foundation']);
  const live = keys(groups, 'live');
  assert.equal(live.indexOf('u:class-focus'), live.indexOf('diagnostics') + 1);
});

test('no jigsaw menu item or layout key', () => {
  for (const cloud of [true, false]) {
    const groups = arranged(cloud);
    assert.ok(!groups.flatMap(group => group.items || []).some(item => item.utility === 'inquiry-jigsaw'));
  }
  const layout = essay.slice(essay.indexOf('const TEACHER_NAV_LAYOUT'), essay.indexOf('const TEACHER_NAV_RENAME'));
  assert.ok(!layout.includes('u:inquiry-jigsaw'));
});

test('names and descriptions', () => {
  const all = arranged(true).flatMap(group => group.items || []);
  const by = fn => all.find(fn);
  const calendar = by(i => i.view === 'calendar');
  assert.deepEqual([calendar.label, calendar.description], ['시간표·달력', '주·월·학년도 보기, 과제 마감과 학사 일정']);
  const diag = by(i => i.view === 'diagnostics');
  assert.deepEqual([diag.label, diag.description], ['생각 모으기', '수업 중 학생 생각 바로 확인']);
  const inquiry = by(i => i.utility === 'inquiry');
  assert.deepEqual([inquiry.label, inquiry.description], ['함께 탐구실', '모둠 탐구 활동방, 직소 협동학습 포함']);
  assert.equal(by(i => i.id === 'cloud-game-link').description, '수업 게임 방 열기, 전체 게임, 공유·관리');
  assert.equal(by(i => i.id === 'marketplace-link').description, '인기 자료와 게임·문항·수업 자료 찾고 올리기');
  assert.match(essay, /calendar:\['수업','시간표·달력'\]/);
  assert.match(essay, /diagnostics:\['수업','생각 모으기'\]/);
  assert.match(essay, /\{utility:'inquiry', label:'함께 탐구실'/);
});

test('classroom PC: live ends with ./ and inquiry is in prepare', () => {
  const groups = arranged(false);
  assert.equal(keys(groups, 'live').at(-1), './');
  assert.ok(keys(groups, 'prepare').includes('u:inquiry'));
  assert.ok(!keys(groups, 'live').includes('u:inquiry'));
});

test('descriptions are one line, 30 chars or fewer', () => {
  for (const cloud of [true, false]) {
    for (const group of arranged(cloud)) for (const item of group.items || []) {
      if (!item.description) continue;
      assert.ok(!/[\r\n]/.test(item.description), item.label);
      assert.ok(item.description.length <= 30, `${item.label}: ${item.description.length}`);
    }
  }
});

test('hero copy', () => {
  const ctx = navContext(true);
  assert.ok(!vm.runInContext('TEACHER_HERO_COPY.live', ctx).includes('탐구'));
  assert.ok(vm.runInContext('TEACHER_HERO_COPY.prepare', ctx).includes('탐구'));
});

test('diagnostics card title renamed', () => {
  assert.equal((diagUi.match(/실시간 생각 진단/g) || []).length, 0);
  assert.equal((diagUi.match(/'생각 모으기'/g) || []).length, 2);
});

let failed = 0;
for (const [name, fn] of tests) {
  try { fn(); console.log(`ok - ${name}`); } catch (error) { failed += 1; console.log(`not ok - ${name}\n${error.stack}`); }
}
if (failed) process.exitCode = 1;
