'use strict';
// CALMONTH: month grid for the teacher calendar (teacher page only).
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
    const events = Array.isArray(opts.events) ? opts.events : [];
    const today = opts.today instanceof Date ? opts.today : new Date();
    const todayKey = dayKey(today);
    const weeks = monthMatrix(year, month);
    const paired = assignmentBars(events);
    const pieces = layoutLanes(paired.bars, weeks);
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
      const wrap = make('div', null, { className: 'tcal-week' });
      wrap.setAttribute('role', 'presentation');
      wrap.setAttribute('data-lanes', String(laneRows));
      const row = make('div', null, { className: 'tcal-row' });
      row.setAttribute('role', 'row');

      week.days.forEach(day => {
        const key = dayKey(day);
        const inMonth = day.getMonth() === month;
        const dayEvents = events.filter(event => event.when instanceof Date && dayKey(event.when) === key);
        const covering = paired.bars.filter(bar => bar.start.getTime() <= day.getTime() && day.getTime() <= bar.end.getTime());
        const hiddenBars = covering.filter(bar => (laneOfBar.get(bar.key) || 0) >= MAX_LINES).length;
        const chips = paired.chipEvents.filter(event => dayKey(event.when) === key);
        const slots = Math.max(0, MAX_LINES - laneRows);
        const shown = chips.slice(0, slots);
        const more = chips.length - shown.length + hiddenBars;

        const cell = make('div', null, { className: 'tcal-cell' });
        cell.setAttribute('role', 'gridcell');
        cell.setAttribute('data-date', key);
        cell.dataset.date = key;
        if (!inMonth) cell.classList.add('is-other-month');
        if (key === todayKey) cell.classList.add('is-today');
        const selected = key === opts.selectedKey;
        if (selected) cell.classList.add('is-selected');
        cell.setAttribute('aria-selected', selected ? 'true' : 'false');

        const parts = [dayLabel(day)];
        if (dayEvents.length) parts.push('일정 ' + dayEvents.length + '개');
        if (covering.length) parts.push('걸친 과제 ' + covering.length + '개');
        const dayButton = make('button', null, { type: 'button', className: 'tcal-day' });
        dayButton.setAttribute('aria-label', parts.join(', '));
        dayButton.setAttribute('tabindex', key === rovingKey ? '0' : '-1');
        dayButton.dataset.date = key;
        dayButton.setAttribute('data-date', key);
        dayButton.append(make('span', String(day.getDate()), { className: 'tcal-daynum' }));
        const chipBox = make('span', null, { className: 'tcal-chips' });
        shown.forEach(event => {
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
      grid.append(wrap);
    });

    host.replaceChildren(grid);
    if (opts.focusKey && buttons.get(opts.focusKey)) buttons.get(opts.focusKey).focus();
    return grid;
  }

  const api = { monthMatrix, assignmentBars, layoutLanes, schoolYearOf, renderMonth };
  if (root && typeof root === 'object') root.TeacherCalendar = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : null);
