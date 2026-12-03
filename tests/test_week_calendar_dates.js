// Runs tests/test_week_calendar.js once per pinned "today" (CALENDAR_TEST_TODAY) so the weekly,
// month and year calendar checks no longer depend on the day they happen to run. A failure names
// the date and the failing lines of the child run.
const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const TARGET = path.join(__dirname, 'test_week_calendar.js');

// Inside a node --test run this variable makes a child node --test emit a binary stream and report
// success without running the file, so the child must not inherit it.
const childEnv = { ...process.env };
delete childEnv.NODE_TEST_CONTEXT;

// [local date, weekday, why it is worth pinning]
const DATES = [
  ['2026-12-01', 'Tuesday', 'first of the month'],
  ['2026-11-30', 'Monday', 'last of the month and a Monday: the week spans two months'],
  ['2026-12-02', 'Wednesday', 'the day the Tuesday key and the month switch used to fail'],
  ['2026-12-31', 'Thursday', 'end of the year'],
  ['2027-01-01', 'Friday', 'new year: the Monday of this week is in the year before'],
  ['2027-02-28', 'Sunday', 'last of February'],
  ['2028-02-29', 'Tuesday', 'leap day'],
  ['2026-03-01', 'Sunday', 'first day of the month the school year changes'],
];

for (const [date, weekday, why] of DATES) {
  test('week calendar tests pass when today is ' + date + ' (' + weekday + ', ' + why + ')', () => {
    // The reporter is named because the default differs between Node versions (tap on 22, spec on 24 when
    // the output is not a terminal) and the checks below read tap lines.
    const result = spawnSync(process.execPath, ['--test', '--test-reporter=tap', TARGET], {
      encoding: 'utf8',
      timeout: 240000,
      env: { ...childEnv, TZ: 'Asia/Seoul', CALENDAR_TEST_TODAY: date + 'T10:00:00+09:00' },
    });
    const output = (result.stdout || '') + (result.stderr || '');
    const failing = output.split('\n').filter(line => /^\s*not ok /.test(line) || /^# (pass|fail) /.test(line));
    assert.match(output, /^# tests [1-9]\d*$/m, 'the child run reported no tests for today = ' + date + ' (it did not run the file)');
    assert.equal(result.status, 0,
      'tests/test_week_calendar.js failed with today = ' + date + ' (' + weekday + ')'
      + (result.error ? ': ' + result.error.message : '') + '\n' + failing.join('\n'));
  });
}
