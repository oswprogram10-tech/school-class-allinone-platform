// CALMONTH: pure helpers of the teacher month calendar (학생용_프로그램/teacher-calendar.js).
const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const { monthMatrix, assignmentBars, layoutLanes, schoolYearOf, schoolYearMonths, dayKinds } = require(path.join(__dirname, '../학생용_프로그램/teacher-calendar.js'));

const day = (month, date, hour = 9) => new Date(2026, month - 1, date, hour, 0);
function pair(id, startAt, dueAt, title) {
  const common = { keyPrefix: 'assignment:' + id, title: title || id };
  return [
    { ...common, kind: 'assignment-start', when: startAt },
    { ...common, kind: 'assignment-due', when: dueAt },
  ];
}
function barsOf(list) { return assignmentBars(list).bars; }

test('monthMatrix(2026, 10) is November starting on Monday October 26', () => {
  const weeks = monthMatrix(2026, 10);
  assert.equal(weeks.length, 6);
  assert.deepEqual([weeks[0].start.getFullYear(), weeks[0].start.getMonth(), weeks[0].start.getDate()], [2026, 9, 26]);
  weeks.forEach(week => {
    assert.equal(week.days.length, 7);
    assert.equal(week.days[0].getDay(), 1, 'every row starts on Monday');
    assert.equal(week.days[6].getDay(), 0, 'every row ends on Sunday');
  });
  assert.equal(weeks[5].start.getDate(), 30);
});

test('monthMatrix fits a month in five rows when it can and covers every day', () => {
  const february = monthMatrix(2027, 1);
  assert.equal(february.length, 4 + (february[0].days[0].getMonth() === 1 ? 0 : 1));
  assert.ok(february.length >= 4 && february.length <= 6);
  const october = monthMatrix(2026, 9);
  assert.equal(october.length, 5);
  const days = new Set(october.flatMap(week => week.days.map(item => item.getDate() + '/' + item.getMonth())));
  for (let date = 1; date <= 31; date += 1) assert.ok(days.has(date + '/9'));
});

test('assignmentBars pairs start and due by keyPrefix', () => {
  const [start, due] = pair('a1', day(11, 3), day(11, 14, 15), '관찰 보고서');
  const other = { keyPrefix: 'schedule:s1', kind: 'schedule-game', title: '게임', when: day(11, 5) };
  const result = assignmentBars([start, other, due]);
  assert.equal(result.bars.length, 1);
  const bar = result.bars[0];
  assert.equal(bar.key, 'assignment:a1');
  assert.equal(bar.title, '관찰 보고서');
  assert.equal(bar.start.getDate(), 3);
  assert.equal(bar.end.getDate(), 14);
  assert.equal(bar.startEvent, start);
  assert.equal(bar.dueEvent, due);
  assert.ok(!bar.sameDay);
  assert.deepEqual(result.chipEvents, [other], 'paired events leave the chip list');
});

test('assignmentBars makes a short sameDay bar when start and due share a day', () => {
  const [start, due] = pair('a2', day(11, 10, 9), day(11, 10, 17));
  const result = assignmentBars([start, due]);
  assert.equal(result.bars.length, 1);
  assert.equal(result.bars[0].sameDay, true);
  assert.equal(result.bars[0].start.getTime(), result.bars[0].end.getTime());
  assert.equal(result.chipEvents.length, 0);
});

test('assignmentBars keeps an unpaired start or due as a chip', () => {
  const [startOnly] = pair('a3', day(11, 4), day(11, 9));
  const [, dueOnly] = pair('a4', day(11, 4), day(11, 9));
  const result = assignmentBars([startOnly, dueOnly]);
  assert.equal(result.bars.length, 0);
  assert.deepEqual(result.chipEvents, [startOnly, dueOnly]);
});

test('layoutLanes cuts a bar that crosses a week into two pieces with the right caps', () => {
  const weeks = monthMatrix(2026, 10);
  const bars = barsOf(pair('a5', day(11, 5), day(11, 10)));
  const pieces = layoutLanes(bars, weeks);
  assert.equal(pieces.length, 2);
  const [first, second] = pieces;
  assert.equal(first.week, 1);
  assert.deepEqual([first.colStart, first.colEnd, first.capStart, first.capEnd], [3, 6, true, false]);
  assert.equal(second.week, 2);
  assert.deepEqual([second.colStart, second.colEnd, second.capStart, second.capEnd], [0, 1, false, true]);
  assert.equal(first.lane, second.lane, 'one lane for the whole bar');
});

test('layoutLanes inside one week is a single piece with both caps', () => {
  const pieces = layoutLanes(barsOf(pair('a6', day(11, 17), day(11, 19))), monthMatrix(2026, 10));
  assert.equal(pieces.length, 1);
  assert.deepEqual([pieces[0].colStart, pieces[0].colEnd, pieces[0].capStart, pieces[0].capEnd], [1, 3, true, true]);
});

test('layoutLanes cuts a bar that leaves the visible grid at its first and last cell', () => {
  const weeks = monthMatrix(2026, 10);
  const early = layoutLanes(barsOf(pair('early', new Date(2026, 9, 10, 9), day(11, 3))), weeks);
  assert.equal(early[0].week, 0);
  assert.equal(early[0].colStart, 0);
  assert.equal(early[0].capStart, false, 'the real start is outside the grid');
  assert.equal(early[early.length - 1].capEnd, true);
  const late = layoutLanes(barsOf(pair('late', day(11, 25), new Date(2026, 11, 20, 9))), weeks);
  const last = late[late.length - 1];
  assert.equal(last.week, weeks.length - 1);
  assert.equal(last.colEnd, 6);
  assert.equal(last.capEnd, false);
  assert.equal(late[0].capStart, true);
});

test('layoutLanes puts five overlapping bars on five different lanes', () => {
  const list = [];
  for (let index = 0; index < 5; index += 1) list.push(...pair('o' + index, day(11, 17), day(11, 19 + index)));
  const pieces = layoutLanes(barsOf(list), monthMatrix(2026, 10));
  const onTuesday = pieces.filter(piece => piece.week === 3 && piece.colStart <= 1 && piece.colEnd >= 1);
  assert.equal(onTuesday.length, 5);
  assert.equal(new Set(onTuesday.map(piece => piece.lane)).size, 5);
});

test('layoutLanes keeps one lane per bar in every week and puts the longer bar on top', () => {
  const weeks = monthMatrix(2026, 10);
  const short = pair('short', day(11, 4), day(11, 5));
  const long = pair('long', day(11, 3), day(11, 24));
  const pieces = layoutLanes(barsOf([...short, ...long]), weeks);
  const longLanes = new Set(pieces.filter(piece => piece.bar.key === 'assignment:long').map(piece => piece.lane));
  assert.equal(longLanes.size, 1, 'the long bar never changes lane');
  assert.ok(pieces.filter(piece => piece.bar.key === 'assignment:long').length >= 4);
  const shortLane = pieces.find(piece => piece.bar.key === 'assignment:short').lane;
  assert.ok([...longLanes][0] < shortLane, 'the longer bar sits higher');
});

test('layoutLanes lets bars that never meet share a lane', () => {
  const pieces = layoutLanes(barsOf([...pair('x', day(11, 3), day(11, 4)), ...pair('y', day(11, 20), day(11, 21))]), monthMatrix(2026, 10));
  assert.deepEqual(pieces.map(piece => piece.lane), [0, 0]);
});

test('layoutLanes ignores bars outside the grid and an empty grid', () => {
  const weeks = monthMatrix(2026, 10);
  const outside = barsOf(pair('far', new Date(2027, 2, 1, 9), new Date(2027, 2, 5, 9)));
  assert.deepEqual(layoutLanes(outside, weeks), []);
  assert.deepEqual(layoutLanes(outside, []), []);
});

test('schoolYearOf runs from March to February', () => {
  assert.equal(schoolYearOf(new Date(2027, 0, 15)), 2026);
  assert.equal(schoolYearOf(new Date(2026, 2, 1)), 2026);
  assert.equal(schoolYearOf(new Date(2026, 1, 28)), 2025);
  assert.equal(schoolYearOf(new Date(2026, 10, 22)), 2026);
});

test('schoolYearMonths(2026) is March 2026 to February 2027, twelve months', () => {
  const months = schoolYearMonths(2026);
  assert.equal(months.length, 12);
  assert.deepEqual(months[0], { year: 2026, month: 2 });
  assert.deepEqual(months[10], { year: 2027, month: 0 });
  assert.deepEqual(months[11], { year: 2027, month: 1 });
  assert.deepEqual(months.slice(0, 10).map(item => item.year), Array(10).fill(2026));
});

test('dayKinds gives each day its kinds once, in legend order', () => {
  const when = day(11, 3, 9);
  const kinds = dayKinds([
    { kind: 'schedule-game', when, title: 'g' },
    { kind: 'task-due', when: day(11, 3, 10), title: 't1' },
    { kind: 'task-due', when: day(11, 3, 11), title: 't2' },
    { kind: 'assignment-due', when, title: 'd' },
    { kind: 'assignment-start', when, title: 's' },
    { kind: 'announcement', when: day(11, 4, 8), title: 'n' },
  ]);
  assert.deepEqual(kinds.get('2026-11-03'), ['assignment-start', 'assignment-due', 'task-due', 'schedule-game']);
  assert.deepEqual(kinds.get('2026-11-04'), ['announcement']);
  assert.equal(kinds.get('2026-11-05'), undefined);
});

test('dayKinds marks an assignment on its start day and its due day only', () => {
  const kinds = dayKinds(pair('a1', day(11, 3), day(11, 14, 15)));
  assert.deepEqual(kinds.get('2026-11-03'), ['assignment-start']);
  assert.deepEqual(kinds.get('2026-11-14'), ['assignment-due']);
  assert.equal(kinds.size, 2, 'the days in between get no dot');
  assert.equal(dayKinds(null).size, 0);
});
