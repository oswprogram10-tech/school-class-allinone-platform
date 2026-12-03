'use strict';
// The online server sends an assignment's title as problem_title only; the
// classroom server sends title. Screens read title, so the list is aligned
// when it is loaded. Synthetic values only; no browser or network.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '..', '학생용_프로그램', 'essay.js'), 'utf8');
// weeklyCalendarView(parent) (the weekly calendar screen) lives in essay-weekly-calendar.js, loaded after essay.js (plan 5-3).
const weeklyCalendar = fs.readFileSync(path.join(__dirname, '..', '학생용_프로그램', 'essay-weekly-calendar.js'), 'utf8');
const match = source.match(/const withProblemTitles = [\s\S]*?: rows;/);

test('assignment list: problem_title fills a missing title', () => {
  assert.ok(match, 'withProblemTitles is defined in essay.js');
  const withProblemTitles = vm.runInNewContext(match[0] + '\nwithProblemTitles');
  const rows = withProblemTitles([
    { id: 'a1', problem_title: '합성 과제 제목' },
    { id: 'a2', title: '교실 서버 제목', problem_title: '다른 제목' },
    { id: 'a3' },
  ]);
  assert.equal(rows[0].title, '합성 과제 제목');
  assert.equal(rows[1].title, '교실 서버 제목');
  assert.equal(rows[2].title, undefined);
  assert.equal(withProblemTitles(null), null);
});

test('assignment list: both loaders apply it', () => {
  assert.match(source, /assignments = withProblemTitles\(await api\('assignments'\)\);/);
  assert.match(weeklyCalendar, /api\('assignments'\)\.then\(withProblemTitles\)/);
});
