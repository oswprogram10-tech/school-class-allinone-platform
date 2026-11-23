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

// ---- CALHOLI: holidays and school-calendar days ------------------------------------------------
const fs = require('node:fs');
const cal = require(path.join(__dirname, '../학생용_프로그램/teacher-calendar.js'));
const holidayFile = JSON.parse(fs.readFileSync(path.join(__dirname, '../학생용_프로그램/korean-holidays.json'), 'utf8'));

class Node {
  constructor(tag) { this.tagName = tag; this.children = []; this.className = ''; this.attrs = {}; this.dataset = {}; this._text = ''; const set = new Set(); this.classList = { add: value => set.add(value), contains: value => set.has(value) }; this.classSet = set; }
  set textContent(value) { this._text = String(value); this.children = []; }
  get textContent() { return this._text + this.children.map(node => node.textContent).join(''); }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = nodes; }
  setAttribute(name, value) { this.attrs[name] = String(value); }
  hasClass(name) { return this.classSet.has(name) || this.className.split(' ').includes(name); }
}
function fakeEl(tag, value, props) { const node = new Node(tag); if (value !== undefined && value !== null) node.textContent = value; return Object.assign(node, props || {}); }
function walk(node, list = []) { list.push(node); node.children.forEach(child => walk(child, list)); return list; }
function withClass(root, name) { return walk(root).filter(node => node.hasClass(name)); }
function academic(id, type, title, from, to) {
  return { keyPrefix: 'schedule:' + id, kind: 'academic-' + type, title, when: from, spanStart: from, spanEnd: to };
}
const renderTo = (kind, options) => { const host = new Node('div'); cal[kind](host, { el: fakeEl, today: new Date(2026, 5, 1), ...options }); return host; };

test('holidayMap keys days by YYYY-MM-DD and marks substitute holidays', () => {
  const map = cal.holidayMap({ years: { 2026: { status: 'verified', days: [
    { date: '2026-03-01', name: '3.1절', substitute: false },
    { date: '2026-03-02', name: '대체공휴일(3.1절)', substitute: true },
    { date: '2026-3-3', name: '형식 틀림' },
  ] } } });
  assert.equal(map.size, 2);
  assert.deepEqual(map.get('2026-03-02'), { name: '대체공휴일(3.1절)', substitute: true });
  assert.equal(map.get('2026-03-01').substitute, false);
  assert.equal(cal.holidayMap(null).size, 0);
  assert.equal(cal.holidayMap({}).size, 0);
});

test('korean-holidays.json is well formed, ordered, and verified for 2026 and 2027', () => {
  assert.ok(holidayFile.source && holidayFile.checked_on);
  assert.equal(holidayFile.years['2026'].status, 'verified');
  assert.equal(holidayFile.years['2027'].status, 'verified');
  assert.equal(holidayFile.years['2028'].status, 'provisional');
  Object.entries(holidayFile.years).forEach(([year, entry]) => {
    const dates = entry.days.map(item => item.date);
    dates.forEach(date => {
      assert.match(date, /^\d{4}-\d{2}-\d{2}$/);
      assert.equal(date.slice(0, 4), year);
      assert.ok(cal.parseDayKey(date), date + ' is a real day');
    });
    assert.deepEqual(dates, dates.slice().sort(), year + ' is in date order');
    assert.equal(new Set(dates).size, dates.length, year + ' has no duplicate dates');
    entry.days.forEach(item => {
      assert.ok(item.name);
      assert.equal(typeof item.substitute, 'boolean');
      if (item.substitute) {
        assert.match(item.name, /^대체공휴일\(/);
        assert.ok(![0, 6].includes(cal.parseDayKey(item.date).getDay()), item.date + ' substitute is a weekday');
      }
    });
  });
});

test('korean-holidays.json matches the checked values for Seollal, Chuseok and substitutes', () => {
  const map = cal.holidayMap(holidayFile);
  const name = date => (map.get(date) || {}).name;
  // 2026: Seollal Feb 16-18 (day itself Feb 17), Chuseok Sep 24-26, no substitute for either.
  assert.deepEqual(['2026-02-16', '2026-02-17', '2026-02-18'].map(name), ['설날 연휴', '설날', '설날 연휴']);
  assert.deepEqual(['2026-09-24', '2026-09-25', '2026-09-26'].map(name), ['추석 연휴', '추석', '추석 연휴']);
  assert.equal(map.has('2026-02-19'), false);
  assert.equal(map.has('2026-09-28'), false);
  ['2026-03-02', '2026-05-25', '2026-08-17', '2026-10-05'].forEach(date => assert.equal(map.get(date).substitute, true, date));
  assert.equal(name('2026-05-01'), '노동절');
  assert.equal(name('2026-07-17'), '제헌절');
  assert.equal(name('2026-06-03'), '전국동시지방선거');
  // 2027: Seollal Feb 6-8 falls on a Sunday, so Feb 9 is the substitute; Chuseok Sep 14-16.
  assert.equal(name('2027-02-07'), '설날');
  assert.equal(map.get('2027-02-09').substitute, true);
  assert.deepEqual(['2027-09-14', '2027-09-15', '2027-09-16'].map(name), ['추석 연휴', '추석', '추석 연휴']);
  ['2027-05-03', '2027-07-19', '2027-08-16', '2027-10-04', '2027-10-11', '2027-12-27'].forEach(date => assert.equal(map.get(date).substitute, true, date));
  assert.equal(map.has('2027-06-07'), false, 'Memorial Day has no substitute');
  // 2028 (provisional): Chuseok overlaps Gaecheonjeol, so Oct 5 is the substitute.
  assert.equal(map.get('2028-10-05').substitute, true);
});

test('holidayNotice warns about unknown and provisional years only', () => {
  assert.equal(cal.holidayNotice(holidayFile, [2026, 2027]), '');
  assert.equal(cal.holidayNotice(holidayFile, [2027, 2028]), '2028년 공휴일은 잠정입니다.');
  assert.ok(cal.holidayNotice(holidayFile, [2029, 2030]).includes('이 해의 공휴일 정보가 아직 없습니다'));
  assert.ok(cal.holidayNotice({ years: {} }, [2026]).includes('이 해의 공휴일 정보가 아직 없습니다'));
  assert.equal(cal.holidayStatus(holidayFile, 2028), 'provisional');
  assert.equal(cal.holidayStatus(null, 2026), 'missing');
});

test('loadHolidays gives an empty list, without throwing, when the file cannot be read', async () => {
  const data = await cal.loadHolidays();
  assert.deepEqual(data, { years: {} });
});

test('academicSpans reads whole-day spans and ignores the rest', () => {
  const winter = academic('w', 'vacation', '겨울방학', new Date(2026, 11, 22), new Date(2027, 1, 20));
  const spans = cal.academicSpans([
    academic('b', 'closure', '재량휴업일', new Date(2026, 9, 5), new Date(2026, 9, 5)), winter,
    { kind: 'schedule-game', when: new Date(2026, 9, 1), title: '게임' },
    academic('bad', 'other', '거꾸로', new Date(2026, 9, 9), new Date(2026, 9, 1)),
  ]);
  assert.deepEqual(spans.map(span => span.key), ['schedule:b', 'schedule:w']);
  assert.equal(spans[1].type, 'vacation');
  assert.equal(cal.spanRange(spans[0]), '10월 5일');
  assert.equal(cal.spanRange(spans[1]), '12월 22일~2월 20일');
});

test('a winter vacation from December 22 to February 20 is cut into bands in each month', () => {
  const events = [academic('w', 'vacation', '겨울방학', new Date(2026, 11, 22), new Date(2027, 1, 20))];
  const pieceInfo = (year, month) => withClass(renderTo('renderMonth', { year, month, events }), 'tcal-aband')
    .map(node => ({ cap: [node.hasClass('is-cap-start'), node.hasClass('is-cap-end')], text: node.textContent }));
  const december = pieceInfo(2026, 11);
  assert.equal(december.length, 2, 'the 22nd to the 27th, then the last week of December');
  assert.deepEqual(december[0].cap, [true, false]);
  assert.deepEqual(december[1].cap, [false, false], 'it runs on past the month');
  assert.ok(december.every(piece => piece.text === '겨울방학'));
  const january = pieceInfo(2027, 0);
  assert.ok(january.length >= 4);
  const february = pieceInfo(2027, 1);
  assert.deepEqual(february[february.length - 1].cap, [false, true]);
  assert.equal(pieceInfo(2027, 2).length, 0, 'March is free of it');
});

test('month cells show a red holiday name and a one-day school day as a chip', () => {
  const map = cal.holidayMap(holidayFile);
  const host = renderTo('renderMonth', { year: 2026, month: 8, holidays: map, events: [academic('a', 'anniversary', '개교기념일', new Date(2026, 8, 14), new Date(2026, 8, 14))] });
  const cell = withClass(host, 'tcal-cell').find(node => node.dataset.date === '2026-09-25');
  assert.ok(cell.hasClass('is-holiday'));
  assert.equal(withClass(cell, 'tcal-hname')[0].textContent, '추석');
  assert.ok(withClass(cell, 'tcal-day')[0].attrs['aria-label'].includes('공휴일 추석'));
  const plain = withClass(host, 'tcal-cell').find(node => node.dataset.date === '2026-09-01');
  assert.equal(plain.hasClass('is-holiday'), false);
  assert.equal(withClass(plain, 'tcal-hname').length, 0);
  const chipCell = withClass(host, 'tcal-cell').find(node => node.dataset.date === '2026-09-14');
  assert.equal(withClass(chipCell, 'tcal-chip-academic').length, 1);
  assert.equal(withClass(chipCell, 'tcal-chip-academic')[0].textContent, '개교기념일');
  assert.equal(withClass(host, 'tcal-aband').length, 0, 'a one-day entry is a chip, not a band');
});

test('academic bands do not count toward the three assignment lines', () => {
  const events = [
    ...pair('a1', day(11, 3), day(11, 20, 15)), ...pair('a2', day(11, 4), day(11, 19, 15)),
    ...pair('a3', day(11, 5), day(11, 18, 15)), academic('v', 'vacation', '방학', new Date(2026, 10, 2), new Date(2026, 10, 27)),
  ];
  const host = renderTo('renderMonth', { year: 2026, month: 10, events });
  const week = withClass(host, 'tcal-week')[1];
  assert.equal(week.attrs['data-lanes'], '3');
  assert.equal(week.attrs['data-alanes'], '1');
  assert.equal(withClass(week, 'tcal-more').length, 0);
});

test('year view paints vacation days, flags term start and end, and reds holidays', () => {
  const winter = academic('w', 'vacation', '겨울방학', new Date(2026, 11, 22), new Date(2027, 1, 20));
  const events = [winter, academic('s', 'term_start', '개학', new Date(2026, 2, 2), new Date(2026, 2, 2)), academic('e', 'term_end', '종업식', new Date(2027, 1, 19), new Date(2027, 1, 19))];
  const host = renderTo('renderYear', { schoolYear: 2026, events, holidays: cal.holidayMap(holidayFile), holidayData: holidayFile });
  assert.equal(withClass(host, 'is-vacation').length, 10 + 31 + 20, 'Dec 22-31, all of January, Feb 1-20');
  assert.equal(withClass(host, 'is-term-start')[0].dataset.date, '2026-03-02');
  assert.equal(withClass(host, 'is-term-end')[0].dataset.date, '2027-02-19');
  const chuseok = withClass(host, 'tcal-yday').find(node => node.dataset.date === '2026-09-25');
  assert.ok(chuseok.hasClass('is-holiday'));
  assert.ok(chuseok.attrs['aria-label'].includes('공휴일 추석'));
  assert.equal(withClass(host, 'tcal-year-holiday-note').length, 0, '2026 and 2027 are verified');
  const names = withClass(host, 'tcal-ymonth-name');
  assert.ok(names.find(node => node.textContent === '2027년 1월').attrs['aria-label'].includes('겨울방학 12월 22일~2월 20일'));
  const next = renderTo('renderYear', { schoolYear: 2027, events, holidays: cal.holidayMap(holidayFile), holidayData: holidayFile });
  assert.equal(withClass(next, 'is-vacation').length, 0, 'a vacation inside one school year does not spill into the next');
  assert.equal(withClass(next, 'tcal-year-holiday-note')[0].textContent, '2028년 공휴일은 잠정입니다.');
  const unknown = renderTo('renderYear', { schoolYear: 2030, events: [], holidays: new Map(), holidayData: holidayFile });
  assert.ok(withClass(unknown, 'tcal-year-holiday-note')[0].textContent.includes('이 해의 공휴일 정보가 아직 없습니다'));
});
