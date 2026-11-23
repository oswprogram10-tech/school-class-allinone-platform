'use strict';
// CALMONTH: month grid for the teacher calendar (teacher page only). CALYEAR adds the school-year view.
// CALHOLI adds national holidays (korean-holidays.json) and school-calendar days (vacation, closure, ...).
// Pure helpers (no DOM) plus renderMonth(), which builds the grid with the
// element helper essay.js hands over. Weeks start on Monday; assignments are
// paired by keyPrefix and drawn as bars that are cut at every week edge.
(function (root) {
  const DAY_MS = 86400000;
  const WEEKDAYS = ['월', '화', '수', '목', '금', '토', '일'];
  const MAX_LINES = 3;

  function pad(value) { return String(value).padStart(2, '0'); }
  function dayStart(date) { return new Date(date.getFullYear(), date.getMonth(), date.getDate()); }
  function addDays(date, count) { return new Date(date.getFullYear(), date.getMonth(), date.getDate() + count); }
  function diffDays(from, to) { return Math.round((dayStart(to).getTime() - dayStart(from).getTime()) / DAY_MS); }
  function dayKey(date) { return date.getFullYear() + '-' + pad(date.getMonth() + 1) + '-' + pad(date.getDate()); }
  function timeOf(date) { return pad(date.getHours()) + ':' + pad(date.getMinutes()); }
  function dayLabel(date) { return (date.getMonth() + 1) + '월 ' + date.getDate() + '일'; }

  // ---- CALHOLI: holidays and school-calendar days -------------------------------------------
  const HOLIDAY_URL = '/학생용_프로그램/korean-holidays.json';
  const ACADEMIC_LABELS = { vacation: '방학', closure: '재량휴업일', anniversary: '개교기념일', term_start: '학기 시작', term_end: '학기 끝', other: '기타' };
  const MAX_BANDS = 2;
  let holidayLoad = null;

  function academicTypeLabel(type) { return ACADEMIC_LABELS[type] || '학사 일정'; }

  // Reads the bundled file once. Any failure (offline, missing file, bad JSON) gives an empty list, no message.
  function loadHolidays() {
    if (!holidayLoad) {
      holidayLoad = (async () => {
        const empty = { years: {} };
        try {
          if (typeof fetch !== 'function') return empty;
          const response = await fetch(HOLIDAY_URL);
          if (!response || !response.ok) return empty;
          const data = await response.json();
          return data && typeof data === 'object' && data.years && typeof data.years === 'object' ? data : empty;
        } catch (error) { return empty; }
      })();
    }
    return holidayLoad;
  }

  // Map<dayKey, {name, substitute}> from the file data.
  function holidayMap(data) {
    const map = new Map();
    const years = data && typeof data === 'object' && data.years && typeof data.years === 'object' ? data.years : {};
    Object.keys(years).forEach(year => {
      const days = years[year] && Array.isArray(years[year].days) ? years[year].days : [];
      days.forEach(day => {
        if (!day || typeof day.date !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(day.date) || map.has(day.date)) return;
        map.set(day.date, { name: String(day.name || '공휴일'), substitute: day.substitute === true });
      });
    });
    return map;
  }

  // 'verified', 'provisional' or 'missing' for one calendar year.
  function holidayStatus(data, year) {
    const entry = data && data.years ? data.years[String(year)] : null;
    if (!entry || !Array.isArray(entry.days)) return 'missing';
    return entry.status === 'provisional' ? 'provisional' : 'verified';
  }

  // Small note above the year view: unknown years and provisional years.
  function holidayNotice(data, years) {
    const list = Array.isArray(years) ? years : [];
    const parts = [];
    if (list.some(year => holidayStatus(data, year) === 'missing')) parts.push('이 해의 공휴일 정보가 아직 없습니다.');
    const provisional = list.filter(year => holidayStatus(data, year) === 'provisional');
    if (provisional.length) parts.push(provisional.join('·') + '년 공휴일은 잠정입니다.');
    return parts.join(' ');
  }

  function isAcademicEvent(event) { return !!event && typeof event.kind === 'string' && event.kind.indexOf('academic-') === 0; }
  function parseDayKey(value) {
    const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(value || ''));
    if (!match) return null;
    const date = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
    return date.getMonth() === Number(match[2]) - 1 ? date : null;
  }

  // School-calendar events ({kind:'academic-<type>', keyPrefix, title, spanStart, spanEnd}) as whole-day spans.
  function academicSpans(events) {
    const spans = [];
    (Array.isArray(events) ? events : []).forEach(event => {
      if (!isAcademicEvent(event) || !(event.spanStart instanceof Date) || !(event.spanEnd instanceof Date)) return;
      const start = dayStart(event.spanStart);
      const end = dayStart(event.spanEnd);
      if (end.getTime() < start.getTime()) return;
      spans.push({ key: event.keyPrefix || event.title, title: event.title, type: event.kind.slice('academic-'.length), start, end, event });
    });
    spans.sort((left, right) => left.start - right.start || String(left.key).localeCompare(String(right.key)));
    return spans;
  }

  function spansOnDay(spans, date) {
    const time = dayStart(date).getTime();
    return (Array.isArray(spans) ? spans : []).filter(span => span.start.getTime() <= time && time <= span.end.getTime());
  }

  function spanRange(span) {
    return span.start.getTime() === span.end.getTime() ? dayLabel(span.start) : dayLabel(span.start) + '~' + dayLabel(span.end);
  }

  // Weeks (Monday first) that cover the month: [{start:Date, days:[Date x7]}].
  function monthMatrix(year, month) {
    const first = new Date(year, month, 1);
    const lead = (first.getDay() + 6) % 7;
    const last = new Date(year, month + 1, 0);
    const weeks = [];
    let start = new Date(year, month, 1 - lead);
    while (start.getTime() <= last.getTime()) {
      const days = [];
      for (let index = 0; index < 7; index += 1) days.push(addDays(start, index));
      weeks.push({ start, days });
      start = addDays(start, 7);
    }
    return weeks;
  }

  // Pairs assignment-start and assignment-due by keyPrefix. Unpaired events stay chips.
  function assignmentBars(events) {
    const list = Array.isArray(events) ? events : [];
    const starts = new Map();
    const dues = new Map();
    list.forEach(event => {
      if (!event || !event.keyPrefix || !(event.when instanceof Date)) return;
      if (event.kind === 'assignment-start' && !starts.has(event.keyPrefix)) starts.set(event.keyPrefix, event);
      if (event.kind === 'assignment-due' && !dues.has(event.keyPrefix)) dues.set(event.keyPrefix, event);
    });
    const used = new Set();
    const bars = [];
    starts.forEach((startEvent, key) => {
      const dueEvent = dues.get(key);
      if (!dueEvent) return;
      used.add(startEvent);
      used.add(dueEvent);
      let first = dayStart(startEvent.when);
      let second = dayStart(dueEvent.when);
      if (second.getTime() < first.getTime()) { const swap = first; first = second; second = swap; }
      const bar = { key, title: startEvent.title, start: first, end: second, startEvent, dueEvent };
      if (first.getTime() === second.getTime()) bar.sameDay = true;
      bars.push(bar);
    });
    bars.sort((left, right) => left.start - right.start || String(left.key).localeCompare(String(right.key)));
    return { bars, chipEvents: list.filter(event => !used.has(event)) };
  }

  // Cuts every bar at the week edges. One lane per bar for the whole month; longer bars sit higher.
  function layoutLanes(bars, weeks) {
    if (!Array.isArray(weeks) || !weeks.length) return [];
    const gridStart = weeks[0].start;
    const total = weeks.length * 7;
    const info = (Array.isArray(bars) ? bars : []).map(bar => ({
      bar,
      rawStart: diffDays(gridStart, bar.start),
      rawEnd: diffDays(gridStart, bar.end),
    })).filter(item => item.rawEnd >= 0 && item.rawStart <= total - 1);
    const order = info.slice().sort((left, right) =>
      (right.rawEnd - right.rawStart) - (left.rawEnd - left.rawStart)
      || left.rawStart - right.rawStart
      || String(left.bar.key).localeCompare(String(right.bar.key)));
    const lanes = [];
    order.forEach(item => {
      const from = Math.max(item.rawStart, 0);
      const to = Math.min(item.rawEnd, total - 1);
      let lane = 0;
      while (lane < lanes.length && lanes[lane].some(range => !(to < range[0] || from > range[1]))) lane += 1;
      if (lane === lanes.length) lanes.push([]);
      lanes[lane].push([from, to]);
      item.lane = lane;
    });
    const pieces = [];
    weeks.forEach((week, weekIndex) => {
      const base = weekIndex * 7;
      info.forEach(item => {
        if (item.rawEnd < base || item.rawStart > base + 6) return;
        pieces.push({
          bar: item.bar,
          week: weekIndex,
          colStart: Math.max(item.rawStart, base) - base,
          colEnd: Math.min(item.rawEnd, base + 6) - base,
          lane: item.lane,
          capStart: item.rawStart >= base,
          capEnd: item.rawEnd <= base + 6,
        });
      });
    });
    pieces.sort((left, right) => left.week - right.week || left.lane - right.lane || left.colStart - right.colStart);
    return pieces;
  }

  // School year runs March to February; January and February belong to the year before.
  function schoolYearOf(date) {
    return date.getMonth() >= 2 ? date.getFullYear() : date.getFullYear() - 1;
  }

  // CALYEAR: the twelve months of a school year, March of `year` to February of `year + 1`.
  function schoolYearMonths(year) {
    const months = [];
    for (let index = 0; index < 12; index += 1) {
      const raw = 2 + index;
      months.push(raw < 12 ? { year, month: raw } : { year: year + 1, month: raw - 12 });
    }
    return months;
  }

  // Same order as the legend above the calendar.
  const KIND_ORDER = ['assignment-start', 'assignment-due', 'task-due', 'announcement', 'timetable', 'schedule-game', 'schedule-inquiry', 'schedule-activity'];

  // Map<dayKey, kinds[]>: the kinds of events on each day, once each, in legend order.
  // Assignments only mark their start day and their due day (no bar).
  function dayKinds(events) {
    const seen = new Map();
    (Array.isArray(events) ? events : []).forEach(event => {
      if (!event || !(event.when instanceof Date) || !event.kind) return;
      const key = dayKey(event.when);
      if (!seen.has(key)) seen.set(key, new Set());
      seen.get(key).add(event.kind);
    });
    const result = new Map();
    seen.forEach((kinds, key) => {
      const known = KIND_ORDER.filter(kind => kinds.has(kind));
      const other = Array.from(kinds).filter(kind => KIND_ORDER.indexOf(kind) < 0).sort();
      result.set(key, known.concat(other));
    });
    return result;
  }

  function fallbackElement(tag, value, props) {
    const node = document.createElement(tag);
    if (value !== undefined && value !== null) node.textContent = value;
    return Object.assign(node, props || {});
  }

  function barLabel(bar) {
    return '과제 ' + bar.title + ', ' + dayLabel(bar.start) + ' 시작, ' + dayLabel(bar.end) + ' 마감';
  }

  // Builds the grid into host. options: {year, month, events, today, selectedKey, focusKey,
  // onSelectDay(date), onOpenBar(bar), onMoveMonth(date), el}.
  function renderMonth(host, options) {
    const opts = options || {};
    const make = typeof opts.el === 'function' ? opts.el : fallbackElement;
    const year = opts.year;
    const month = opts.month;
    const allEvents = Array.isArray(opts.events) ? opts.events : [];
    const events = allEvents.filter(event => !isAcademicEvent(event));
    const holidays = opts.holidays instanceof Map ? opts.holidays : new Map();
    const spans = academicSpans(allEvents);
    const bandSpans = spans.filter(span => span.end.getTime() > span.start.getTime());
    const singleSpans = spans.filter(span => span.end.getTime() === span.start.getTime());
    const today = opts.today instanceof Date ? opts.today : new Date();
    const todayKey = dayKey(today);
    const weeks = monthMatrix(year, month);
    const paired = assignmentBars(events);
    const pieces = layoutLanes(paired.bars, weeks);
    const bandPieces = layoutLanes(bandSpans, weeks).filter(piece => piece.lane < MAX_BANDS);
    const laneOfBar = new Map();
    pieces.forEach(piece => laneOfBar.set(piece.bar.key, piece.lane));
    const monthKeys = [];
    weeks.forEach(week => week.days.forEach(day => { if (day.getMonth() === month) monthKeys.push(dayKey(day)); }));
    const wanted = opts.focusKey || opts.selectedKey;
    let rovingKey = monthKeys.indexOf(wanted) >= 0 ? wanted : monthKeys[0];
    const buttons = new Map();

    const grid = make('div', null, { className: 'tcal-month' });
    grid.setAttribute('role', 'grid');
    grid.setAttribute('aria-label', year + '년 ' + (month + 1) + '월');
    const head = make('div', null, { className: 'tcal-head' });
    head.setAttribute('role', 'row');
    WEEKDAYS.forEach(name => {
      const cell = make('div', name, { className: 'tcal-colhead' });
      cell.setAttribute('role', 'columnheader');
      head.append(cell);
    });
    grid.append(head);

    function setRoving(key, focus) {
      if (rovingKey && buttons.get(rovingKey)) buttons.get(rovingKey).setAttribute('tabindex', '-1');
      rovingKey = key;
      const target = buttons.get(key);
      if (!target) return;
      target.setAttribute('tabindex', '0');
      if (focus) target.focus();
    }
    function dateOfKey(key) {
      const match = /^(\d+)-(\d+)-(\d+)$/.exec(String(key));
      return match ? new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3])) : null;
    }
    // Moves the roving focus; a day outside the shown month hands over to onMoveMonth.
    function go(date) {
      if (date.getMonth() === month && date.getFullYear() === year) setRoving(dayKey(date), true);
      else if (typeof opts.onMoveMonth === 'function') opts.onMoveMonth(date);
    }
    function pageMonth(date, step) {
      const target = new Date(date.getFullYear(), date.getMonth() + step, 1);
      const last = new Date(target.getFullYear(), target.getMonth() + 1, 0).getDate();
      return new Date(target.getFullYear(), target.getMonth(), Math.min(date.getDate(), last));
    }
    function onKey(event) {
      const holder = event.target && event.target.closest ? event.target.closest('[data-date]') : event.target;
      const key = holder && holder.dataset ? holder.dataset.date : null;
      const date = key ? dateOfKey(key) : null;
      if (!date) return;
      const weekday = (date.getDay() + 6) % 7;
      let target = null;
      switch (event.key) {
        case 'ArrowLeft': target = addDays(date, -1); break;
        case 'ArrowRight': target = addDays(date, 1); break;
        case 'ArrowUp': target = addDays(date, -7); break;
        case 'ArrowDown': target = addDays(date, 7); break;
        case 'Home': target = addDays(date, -weekday); break;
        case 'End': target = addDays(date, 6 - weekday); break;
        case 'PageUp': target = pageMonth(date, -1); break;
        case 'PageDown': target = pageMonth(date, 1); break;
        case 'Enter':
        case ' ':
        case 'Spacebar':
          if (event.preventDefault) event.preventDefault();
          if (typeof opts.onSelectDay === 'function') opts.onSelectDay(date);
          return;
        default: return;
      }
      if (event.preventDefault) event.preventDefault();
      go(target);
    }
    grid.onkeydown = onKey;

    weeks.forEach((week, weekIndex) => {
      const weekPieces = pieces.filter(piece => piece.week === weekIndex);
      const laneRows = weekPieces.length ? Math.min(MAX_LINES, Math.max(...weekPieces.map(piece => piece.lane)) + 1) : 0;
      const weekBands = bandPieces.filter(piece => piece.week === weekIndex);
      const bandRows = weekBands.length ? Math.max(...weekBands.map(piece => piece.lane)) + 1 : 0;
      const wrap = make('div', null, { className: 'tcal-week' });
      wrap.setAttribute('role', 'presentation');
      wrap.setAttribute('data-lanes', String(laneRows));
      wrap.setAttribute('data-alanes', String(bandRows));
      const row = make('div', null, { className: 'tcal-row' });
      row.setAttribute('role', 'row');

      week.days.forEach(day => {
        const key = dayKey(day);
        const inMonth = day.getMonth() === month;
        const dayEvents = events.filter(event => event.when instanceof Date && dayKey(event.when) === key);
        const covering = paired.bars.filter(bar => bar.start.getTime() <= day.getTime() && day.getTime() <= bar.end.getTime());
        const hiddenBars = covering.filter(bar => (laneOfBar.get(bar.key) || 0) >= MAX_LINES).length;
        const daySingles = singleSpans.filter(span => dayKey(span.start) === key);
        const chips = daySingles.concat(paired.chipEvents.filter(event => dayKey(event.when) === key && !isAcademicEvent(event)));
        const slots = Math.max(0, MAX_LINES - laneRows);
        const shown = chips.slice(0, slots);
        const more = chips.length - shown.length + hiddenBars;
        const holiday = holidays.get(key);
        const daySpans = spansOnDay(spans, day);

        const cell = make('div', null, { className: 'tcal-cell' });
        cell.setAttribute('role', 'gridcell');
        cell.setAttribute('data-date', key);
        cell.dataset.date = key;
        if (!inMonth) cell.classList.add('is-other-month');
        if (key === todayKey) cell.classList.add('is-today');
        if (holiday) cell.classList.add('is-holiday');
        const selected = key === opts.selectedKey;
        if (selected) cell.classList.add('is-selected');
        cell.setAttribute('aria-selected', selected ? 'true' : 'false');

        const parts = [dayLabel(day)];
        if (dayEvents.length) parts.push('일정 ' + dayEvents.length + '개');
        if (covering.length) parts.push('걸친 과제 ' + covering.length + '개');
        if (holiday) parts.push('공휴일 ' + holiday.name);
        daySpans.forEach(span => parts.push(span.title));
        const dayButton = make('button', null, { type: 'button', className: 'tcal-day' });
        dayButton.setAttribute('aria-label', parts.join(', '));
        dayButton.setAttribute('tabindex', key === rovingKey ? '0' : '-1');
        dayButton.dataset.date = key;
        dayButton.setAttribute('data-date', key);
        const dayHead = make('span', null, { className: 'tcal-dayhead' });
        dayHead.append(make('span', String(day.getDate()), { className: 'tcal-daynum' }));
        if (holiday) dayHead.append(make('span', holiday.name, { className: 'tcal-hname' }));
        dayButton.append(dayHead);
        const chipBox = make('span', null, { className: 'tcal-chips' });
        shown.forEach(event => {
          if (event.type && event.start) {
            const academicChip = make('span', null, { className: 'tcal-chip tcal-chip-academic' });
            academicChip.append(make('span', null, { className: 'tcal-dot tcal-dot-academic' }), make('span', event.title, { className: 'tcal-chip-title' }));
            chipBox.append(academicChip);
            return;
          }
          const chip = make('span', null, { className: 'tcal-chip tcal-chip-' + event.kind });
          chip.append(make('span', null, { className: 'tcal-dot tcal-dot-' + event.kind }));
          const time = timeOf(event.when);
          if (time !== '00:00') chip.append(make('span', time, { className: 'tcal-chip-time' }));
          chip.append(make('span', event.title, { className: 'tcal-chip-title' }));
          chipBox.append(chip);
        });
        if (more > 0) {
          const moreNode = make('span', null, { className: 'tcal-more' });
          moreNode.append(make('span', '+' + more, { className: 'tcal-more-n' }), make('span', '개 더', { className: 'tcal-more-rest' }));
          chipBox.append(moreNode);
        }
        dayButton.append(chipBox);
        dayButton.onclick = () => { if (typeof opts.onSelectDay === 'function') opts.onSelectDay(day); };
        buttons.set(key, dayButton);
        cell.append(dayButton);
        row.append(cell);
      });
      wrap.append(row);

      const layer = make('div', null, { className: 'tcal-bars' });
      layer.setAttribute('role', 'presentation');
      weekPieces.filter(piece => piece.lane < MAX_LINES).forEach(piece => {
        const bar = piece.bar;
        const count = diffDays(bar.start, bar.end) + 1;
        const t0 = Math.round((diffDays(bar.start, week.days[piece.colStart]) / count) * 1000) / 10;
        const t1 = Math.round(((diffDays(bar.start, week.days[piece.colEnd]) + 1) / count) * 1000) / 10;
        const classes = ['tcal-bar'];
        if (piece.capStart) classes.push('is-cap-start');
        if (piece.capEnd) classes.push('is-cap-end');
        if (bar.sameDay) classes.push('is-same-day');
        const node = make('button', null, { type: 'button', className: classes.join(' ') });
        node.setAttribute('style', 'grid-column:' + (piece.colStart + 1) + ' / ' + (piece.colEnd + 2)
          + ';grid-row:' + (piece.lane + 1) + ';--tcal-t0:' + t0 + ';--tcal-t1:' + t1);
        node.setAttribute('aria-label', barLabel(bar));
        node.setAttribute('tabindex', '-1');
        node.dataset.barKey = bar.key;
        node.append(make('span', bar.title, { className: 'tcal-bar-name' }));
        if (piece.capEnd && bar.dueEvent) node.append(make('span', timeOf(bar.dueEvent.when), { className: 'tcal-bar-time' }));
        node.onclick = () => { if (typeof opts.onOpenBar === 'function') opts.onOpenBar(bar); };
        layer.append(node);
      });
      wrap.append(layer);
      if (weekBands.length) {
        const bandLayer = make('div', null, { className: 'tcal-academic' });
        bandLayer.setAttribute('role', 'presentation');
        weekBands.forEach(piece => {
          const span = piece.bar;
          const classes = ['tcal-aband', 'tcal-aband-' + span.type];
          if (piece.capStart) classes.push('is-cap-start');
          if (piece.capEnd) classes.push('is-cap-end');
          const node = make('button', null, { type: 'button', className: classes.join(' ') });
          node.setAttribute('style', 'grid-column:' + (piece.colStart + 1) + ' / ' + (piece.colEnd + 2) + ';grid-row:' + (piece.lane + 1));
          node.setAttribute('aria-label', '학사 일정 ' + span.title + ', ' + spanRange(span));
          node.setAttribute('tabindex', '-1');
          node.dataset.academicKey = String(span.key);
          node.append(make('span', span.title, { className: 'tcal-aband-name' }));
          const pickDay = week.days[piece.colStart];
          node.onclick = () => { if (typeof opts.onSelectDay === 'function') opts.onSelectDay(pickDay); };
          bandLayer.append(node);
        });
        wrap.append(bandLayer);
      }
      grid.append(wrap);
    });

    host.replaceChildren(grid);
    if (opts.focusKey && buttons.get(opts.focusKey)) buttons.get(opts.focusKey).focus();
    return grid;
  }

  const YEAR_DOTS = 3;

  // CALYEAR: one school year as twelve small month grids.
  // options: {schoolYear, events, today, focusKey, onOpenMonth(year, month), onOpenDay(date),
  // onMoveYear(step, date), el}. Everything is built off-screen and added with one replaceChildren.
  function renderYear(host, options) {
    const opts = options || {};
    const make = typeof opts.el === 'function' ? opts.el : fallbackElement;
    const schoolYear = opts.schoolYear;
    const allEvents = Array.isArray(opts.events) ? opts.events : [];
    const events = allEvents.filter(event => !isAcademicEvent(event));
    const holidays = opts.holidays instanceof Map ? opts.holidays : new Map();
    const spans = academicSpans(allEvents);
    const today = opts.today instanceof Date ? opts.today : new Date();
    const todayKey = dayKey(today);
    const kindsByDay = dayKinds(events);
    const countByDay = new Map();
    const countByMonth = new Map();
    events.forEach(event => {
      if (!event || !(event.when instanceof Date)) return;
      const key = dayKey(event.when);
      countByDay.set(key, (countByDay.get(key) || 0) + 1);
      const monthKey = event.when.getFullYear() + '-' + pad(event.when.getMonth() + 1);
      countByMonth.set(monthKey, (countByMonth.get(monthKey) || 0) + 1);
    });
    const months = schoolYearMonths(schoolYear);
    const firstKey = dayKey(new Date(months[0].year, months[0].month, 1));
    const lastKey = dayKey(new Date(months[11].year, months[11].month + 1, 0));
    const buttons = new Map();
    const rovingOfMonth = new Map();
    // CALHOLI: vacation shading, term flags and one dot for the other school-calendar days.
    const vacationDays = new Set();
    const termStarts = new Set();
    const termEnds = new Set();
    const academicNames = new Map();
    spans.forEach(span => {
      if (span.type === 'term_start') termStarts.add(dayKey(span.start));
      if (span.type === 'term_end') termEnds.add(dayKey(span.end));
      for (let day = span.start; day.getTime() <= span.end.getTime(); day = addDays(day, 1)) {
        const key = dayKey(day);
        if (key < firstKey || key > lastKey) continue;
        if (span.type === 'vacation') vacationDays.add(key);
        else if (span.type !== 'term_start' && span.type !== 'term_end') {
          const list = kindsByDay.get(key) || [];
          if (list.indexOf('academic') < 0) list.push('academic');
          kindsByDay.set(key, list);
        }
        if (!academicNames.has(key)) academicNames.set(key, []);
        academicNames.get(key).push(span.title);
      }
    });

    const root = make('div', null, { className: 'tcal-year' });
    root.setAttribute('role', 'group');
    root.setAttribute('aria-label', schoolYear + '학년도');
    root.append(make('h3', schoolYear + '학년도', { className: 'tcal-year-title' }));
    const holidayNote = holidayNotice(opts.holidayData, [schoolYear, schoolYear + 1]);
    if (holidayNote && opts.holidayData) root.append(make('p', holidayNote, { className: 'tcal-year-holiday-note' }));
    const gridBox = make('div', null, { className: 'tcal-year-grid' });
    const useFragment = typeof document !== 'undefined' && document && typeof document.createDocumentFragment === 'function';
    const fragment = useFragment ? document.createDocumentFragment() : null;

    function dateOfKey(key) {
      const match = /^(\d+)-(\d+)-(\d+)$/.exec(String(key));
      return match ? new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3])) : null;
    }
    function monthIndexOf(key) { return String(key).slice(0, 7); }
    function setRoving(key, focus) {
      const month = monthIndexOf(key);
      const old = rovingOfMonth.get(month);
      if (old && old !== key && buttons.get(old)) buttons.get(old).setAttribute('tabindex', '-1');
      rovingOfMonth.set(month, key);
      const target = buttons.get(key);
      if (!target) return;
      target.setAttribute('tabindex', '0');
      if (focus) target.focus();
    }
    function go(date) {
      const key = dayKey(date);
      if (key < firstKey || key > lastKey) {
        if (typeof opts.onMoveYear === 'function') opts.onMoveYear(key < firstKey ? -1 : 1, date);
        return;
      }
      setRoving(key, true);
    }
    function shiftYear(date, step) {
      const last = new Date(date.getFullYear() + step, date.getMonth() + 1, 0).getDate();
      return new Date(date.getFullYear() + step, date.getMonth(), Math.min(date.getDate(), last));
    }
    gridBox.onkeydown = event => {
      const holder = event.target && event.target.closest ? event.target.closest('[data-date]') : event.target;
      const key = holder && holder.dataset ? holder.dataset.date : null;
      const date = key ? dateOfKey(key) : null;
      if (!date) return;
      const weekday = (date.getDay() + 6) % 7;
      const monthFirst = new Date(date.getFullYear(), date.getMonth(), 1);
      const monthLast = new Date(date.getFullYear(), date.getMonth() + 1, 0);
      let target = null;
      switch (event.key) {
        case 'ArrowLeft': target = addDays(date, -1); break;
        case 'ArrowRight': target = addDays(date, 1); break;
        case 'ArrowUp': target = addDays(date, -7); break;
        case 'ArrowDown': target = addDays(date, 7); break;
        case 'Home': target = addDays(date, -weekday); if (target < monthFirst) target = monthFirst; break;
        case 'End': target = addDays(date, 6 - weekday); if (target > monthLast) target = monthLast; break;
        case 'PageUp':
        case 'PageDown':
          if (event.preventDefault) event.preventDefault();
          if (typeof opts.onMoveYear === 'function') opts.onMoveYear(event.key === 'PageUp' ? -1 : 1, shiftYear(date, event.key === 'PageUp' ? -1 : 1));
          return;
        case 'Enter':
        case ' ':
        case 'Spacebar':
          if (event.preventDefault) event.preventDefault();
          if (typeof opts.onOpenDay === 'function') opts.onOpenDay(date);
          return;
        default: return;
      }
      if (event.preventDefault) event.preventDefault();
      go(target);
    };

    months.forEach(item => {
      const monthKey = item.year + '-' + pad(item.month + 1);
      const wantsYear = item.year !== schoolYear;
      const section = make('section', null, { className: 'tcal-ymonth' });
      const nameText = (wantsYear ? item.year + '년 ' : '') + (item.month + 1) + '월';
      const nameButton = make('button', nameText, { type: 'button', className: 'tcal-ymonth-name' });
      const monthSpans = spans.filter(span => dayKey(span.start).slice(0, 7) <= monthKey && monthKey <= dayKey(span.end).slice(0, 7));
      nameButton.setAttribute('aria-label', nameText + ', 일정 ' + (countByMonth.get(monthKey) || 0) + '개'
        + monthSpans.map(span => ', ' + span.title + ' ' + spanRange(span)).join(''));
      nameButton.onclick = () => { if (typeof opts.onOpenMonth === 'function') opts.onOpenMonth(item.year, item.month); };
      section.append(nameButton);

      const grid = make('div', null, { className: 'tcal-ymonth-grid' });
      grid.setAttribute('role', 'grid');
      grid.setAttribute('aria-label', item.year + '년 ' + (item.month + 1) + '월');
      const head = make('div', null, { className: 'tcal-yhead' });
      head.setAttribute('role', 'row');
      WEEKDAYS.forEach(name => {
        const cell = make('div', name, { className: 'tcal-ycolhead' });
        cell.setAttribute('role', 'columnheader');
        head.append(cell);
      });
      grid.append(head);
      const wanted = todayKey.slice(0, 7) === monthKey ? todayKey : monthKey + '-01';
      rovingOfMonth.set(monthKey, wanted);
      monthMatrix(item.year, item.month).forEach(week => {
        const row = make('div', null, { className: 'tcal-yrow' });
        row.setAttribute('role', 'row');
        week.days.forEach(day => {
          const cell = make('div', null, { className: 'tcal-ycell' });
          cell.setAttribute('role', 'gridcell');
          if (day.getMonth() !== item.month) {
            cell.classList.add('is-blank');
            row.append(cell);
            return;
          }
          const key = dayKey(day);
          const count = countByDay.get(key) || 0;
          const dayButton = make('button', null, { type: 'button', className: 'tcal-yday' });
          const holiday = holidays.get(key);
          const names = academicNames.get(key) || [];
          dayButton.setAttribute('aria-label', dayLabel(day) + (count ? ', 일정 ' + count + '개' : '')
            + (holiday ? ', 공휴일 ' + holiday.name : '') + names.map(name => ', ' + name).join(''));
          if (holiday) dayButton.classList.add('is-holiday');
          if (vacationDays.has(key)) dayButton.classList.add('is-vacation');
          if (termStarts.has(key)) dayButton.classList.add('is-term-start');
          if (termEnds.has(key)) dayButton.classList.add('is-term-end');
          dayButton.setAttribute('tabindex', key === wanted ? '0' : '-1');
          dayButton.dataset.date = key;
          dayButton.setAttribute('data-date', key);
          if (key === todayKey) dayButton.classList.add('is-today');
          else if (key < todayKey) dayButton.classList.add('is-past');
          dayButton.append(make('span', String(day.getDate()), { className: 'tcal-ynum' }));
          const dots = make('span', null, { className: 'tcal-ydots' });
          (kindsByDay.get(key) || []).slice(0, YEAR_DOTS).forEach(kind => {
            dots.append(make('span', null, { className: 'tcal-ydot tcal-dot-' + kind }));
          });
          dayButton.append(dots);
          dayButton.onclick = () => { if (typeof opts.onOpenDay === 'function') opts.onOpenDay(day); };
          buttons.set(key, dayButton);
          cell.append(dayButton);
          row.append(cell);
        });
        grid.append(row);
      });
      section.append(grid);
      (fragment || gridBox).append(section);
    });
    if (fragment) gridBox.append(fragment);
    root.append(gridBox);
    host.replaceChildren(root);
    if (opts.focusKey && buttons.get(opts.focusKey)) setRoving(opts.focusKey, true);
    return root;
  }

  const api = {
    monthMatrix, assignmentBars, layoutLanes, schoolYearOf, renderMonth, schoolYearMonths, dayKinds, renderYear,
    loadHolidays, holidayMap, holidayStatus, holidayNotice, academicSpans, spansOnDay, spanRange, academicTypeLabel, parseDayKey, isAcademicEvent,
  };
  if (root && typeof root === 'object') root.TeacherCalendar = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : null);
