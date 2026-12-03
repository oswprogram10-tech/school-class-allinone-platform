// A03: synthetic UI checks for the weekly calendar built from stored schedule
// fields only. Runs the real essay.js controller with a small DOM and no network.
//
// CALENDAR_TEST_TODAY (for example 2026-11-30T10:00:00+09:00) pins "now" for this file and for the
// essay.js / teacher-calendar.js code it runs in the vm context. Unset, the real clock is used.
// tests/test_week_calendar_dates.js runs this file once per pinned date.
const FIXED_TODAY_MS = process.env.CALENDAR_TEST_TODAY ? new Date(process.env.CALENDAR_TEST_TODAY).getTime() : NaN;
const FixedDate = Number.isNaN(FIXED_TODAY_MS) ? null : class extends Date {
  constructor(...args) {
    if (args.length === 0) super(FIXED_TODAY_MS);
    else super(...args);
  }
  static now() { return FIXED_TODAY_MS; }
};
if (process.env.CALENDAR_TEST_TODAY && !FixedDate) throw new Error('CALENDAR_TEST_TODAY is not a valid date: ' + process.env.CALENDAR_TEST_TODAY);
if (FixedDate) globalThis.Date = FixedDate;
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

class Element {
  constructor(tag) {
    this.tagName = tag.toUpperCase();
    this.children = [];
    this.value = '';
    this._text = '';
    this.disabled = false;
    this.dataset = {};
    this.style = {};
    this.hidden = false;
    this.className = '';
    const classes = new Set();
    this.classList = {
      add: value => classes.add(value),
      remove: value => classes.delete(value),
      contains: value => classes.has(value),
      toggle: (value, on) => on ? classes.add(value) : classes.delete(value),
    };
  }
  set textContent(value) { this._text = String(value ?? ''); this.children = []; }
  get textContent() { return this._text + this.children.map(node => node instanceof Element ? node.textContent : String(node ?? '')).join(''); }
  append(...nodes) {
    nodes.forEach(node => {
      if (node && typeof node === 'object') node.parentElement = this;
      this.children.push(node);
    });
  }
  replaceChildren(...nodes) { this.children = []; this.append(...nodes); }
  setAttribute(name, value) { this[name] = value; }
  getAttribute(name) { return this[name]; }
  focus() {}
  querySelector(selector) {
    const match = selector.toUpperCase();
    const search = node => {
      for (const child of node.children) {
        if (child instanceof Element) {
          if (child.tagName === match || (selector.startsWith('.') && (child.className || '').split(' ').includes(selector.slice(1)))) return child;
          const found = search(child);
          if (found) return found;
        }
      }
      return null;
    };
    return search(this);
  }
}

function all(root) {
  return [root, ...root.children.filter(node => node instanceof Element).flatMap(all)];
}

function response(status, payload) {
  return { ok: status >= 200 && status < 300, status, json: async () => payload };
}

// Mimic the class-scoped server query: a teacher call must only see that class.
function scoped(rows, url) {
  const match = /[?&]class_id=([^&]+)/.exec(url);
  if (!match) return rows;
  const id = decodeURIComponent(match[1]);
  return rows.filter(row => row.class_id === id);
}

function weekStart() {
  const now = new Date();
  const monday = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const weekday = monday.getDay();
  monday.setDate(monday.getDate() + (weekday === 0 ? -6 : 1 - weekday));
  return monday;
}

function at(dayOffset, hour, minute = 0) {
  const monday = weekStart();
  return new Date(monday.getFullYear(), monday.getMonth(), monday.getDate() + dayOffset, hour, minute).toISOString();
}

function harness(options = {}) {
  const elements = {};
  for (const id of ['workspace', 'notice', 'auth', 'identity', 'logout', 'login-form', 'register-form', 'recovery-form']) {
    elements[id] = new Element('div');
    elements[id].append(new Element('button'));
  }
  elements.workspace.hidden = false;
  const calls = [];
  const writes = [];
  const context = vm.createContext({
    console,
    ...(FixedDate ? { Date: FixedDate } : {}),
    document: {
      body: { dataset: { role: options.role || 'teacher' }, classList: { add() {}, remove() {}, toggle() {} }, append() {} },
      getElementById: id => elements[id] || null,
      createElement: tag => new Element(tag),
      createTextNode: text => { const node = new Element('span'); node.textContent = text; return node; },
      querySelector: () => null,
    },
    window: {
      THINK_GROW_CLOUD: options.cloud === true,
      addEventListener() {},
      removeEventListener() {},
      location: { assign() {}, reload() {} },
    },
    location: { search: '', reload() {}, assign() {} },
    confirm: () => true,
    appConfirm: async () => true,
    appAlert() {},
    appPrompt: async (_message, options) => options?.value ?? '',
    crypto: { randomUUID: () => 'test-uuid' },
    localStorage: options.storage,
    setTimeout: () => 0,
    clearTimeout() {},
    setInterval: () => 0,
    clearInterval() {},
    FormData: class { constructor() {} },
    fetch: async (url, init) => {
      calls.push(url);
      if (url.includes('korean-holidays.json')) return response(200, options.holidayData || { years: {} });
      if (url.includes('/api/essay/schedule-save') || url.includes('/api/essay/schedule-delete')) {
        const body = init && init.body ? JSON.parse(init.body) : {};
        writes.push({url, body});
        if (options.failSaveFor && body.class_id === options.failSaveFor) return response(409, { error: '같은 날짜에 동일한 학사 일정이 이미 있습니다.' });
        return response(200, {id: body.id || 'saved', status: 'saved'});
      }
      if (url.includes('/api/essay/assignments')) {
        if (options.assignmentError) return response(500, { error: '과제 조회 실패' });
        return response(200, options.assignments || []);
      }
      if (url.includes('/api/essay/general-tasks')) {
        if (options.taskError) return response(500, { error: '일반 과제 조회 실패' });
        return response(200, scoped(options.tasks || [], url));
      }
      if (url.includes('/api/essay/announcements')) {
        if (options.announcementError) return response(500, { error: '알림장 조회 실패' });
        return response(200, scoped(options.announcements || [], url));
      }
      if (url.includes('/api/essay/schedules')) {
        if (options.scheduleError) return response(500, { error: '일정 조회 실패' });
        return response(200, {
          entries: options.schedules || [],
          classes: options.classes || [],
          limits: { max_period: 12 },
        });
      }
      if (url.includes('/api/essay/classes')) return response(200, options.classes || []);
      return response(404, { error: 'not found' });
    },
  });
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../학생용_프로그램/essay.js'), 'utf8'), context);
  // weeklyCalendarView() lives in essay-weekly-calendar.js, which the page runs after essay.js (plan 5-3).
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../학생용_프로그램/essay-weekly-calendar.js'), 'utf8'), context);
  // CALMONTH: only the teacher page loads teacher-calendar.js; tests opt in with calendar: true.
  if (options.calendar) vm.runInContext(fs.readFileSync(path.join(__dirname, '../학생용_프로그램/teacher-calendar.js'), 'utf8'), context);
  return { context, elements, calls, writes };
}

async function openCalendar(options = {}) {
  const h = harness(options);
  vm.runInContext(`user={id:'${options.role === 'student' ? 's1' : 't1'}',role:'${options.role || 'teacher'}'};
    classes=${JSON.stringify(options.classes || [])};
    assignments=${JSON.stringify(options.assignments || [])};`, h.context);
  await vm.runInContext(`weeklyCalendarView($('workspace'))`, h.context);
  return h;
}

function nodes(h, className) {
  return all(h.elements.workspace).filter(node => node.className === className);
}
function buttonByText(h, text) {
  return all(h.elements.workspace).find(node => node.tagName === 'BUTTON' && node.textContent === text);
}
function dayNode(h, date) {
  return nodes(h, 'week-calendar-day').find(node => node.dataset.date === date);
}

test('A03 teacher week uses only stored assignment, task and announcement schedule fields', async () => {
  const monday = weekStart();
  const dayKey = date => {
    const pad = value => String(value).padStart(2, '0');
    return date.getFullYear() + '-' + pad(date.getMonth() + 1) + '-' + pad(date.getDate());
  };
  const mondayKey = dayKey(monday);
  const task1 = { id: 'task1', class_id: 'c1', title: '준비물 챙기기', due_at: at(1, 10), status: 'published' };
  const task2 = { id: 'task2', class_id: 'c2', title: '2반 과제', due_at: at(3, 11), status: 'published' };
  const h = await openCalendar({
    role: 'teacher',
    classes: [{ id: 'c1', name: '1반' }, { id: 'c2', name: '2반' }],
    assignments: [
      { id: 'a1', class_id: 'c1', title: '상태 변화 관찰', state: 'active', starts_at: at(0, 9), due_at: at(2, 15) },
      { id: 'a2', class_id: 'c1', title: '다음 주 과제', state: 'scheduled', starts_at: at(7, 9), due_at: at(8, 15) },
      { id: 'a3', class_id: 'c2', title: '날짜 없는 과제', state: 'active' },
    ],
    tasks: [task1, task2],
    announcements: [
      { id: 'n1', class_id: 'c1', title: '현장학습 안내', status: 'published', published_at: at(4, 8) },
      { id: 'n2', class_id: 'c1', title: '아직 초안', status: 'draft' },
    ],
  });

  assert.equal(nodes(h, 'week-calendar-day').length, 7);
  const mondayEvents = all(dayNode(h, mondayKey)).filter(node => node.className.startsWith('week-event '));
  assert.equal(mondayEvents.length, 1);
  assert.ok(mondayEvents[0].textContent.includes('상태 변화 관찰'));
  assert.ok(mondayEvents[0].textContent.includes('09:00'));
  assert.ok(mondayEvents[0].textContent.includes('과제 시작'));
  assert.ok(mondayEvents[0].textContent.includes('1반'));
  assert.equal(all(h.elements.workspace).filter(node => node.textContent === '다음 주 과제').length, 0,
    'next week events must stay out of this week');
  assert.equal(all(h.elements.workspace).filter(node => node.textContent === '아직 초안').length, 0,
    'a non-published announcement must not appear as a calendar event');
  assert.ok(nodes(h, 'week-calendar-summary')[0].textContent.includes('이번 주 저장된 일정 5개'));
  assert.ok(nodes(h, 'week-calendar-note').some(node => node.textContent.includes('과제 1개')));
  assert.ok(nodes(h, 'week-calendar-note').some(node => node.textContent.includes('시간표는 요일·교시')));
  assert.ok(nodes(h, 'week-calendar-note').some(node => node.textContent.includes('게임·탐구 일정')));
  assert.ok(h.calls.some(url => url.includes('/api/essay/general-tasks?class_id=c1')));
  assert.ok(h.calls.some(url => url.includes('/api/essay/general-tasks?class_id=c2')));
  assert.equal(h.calls.some(url => url.includes('/api/essay/general-tasks') && !url.includes('class_id=')), false);
});

test('A03 student calendar shows own task and announcement sources without class-scoped teacher calls', async () => {
  const monday = weekStart();
  const pad = value => String(value).padStart(2, '0');
  // Date arithmetic, not monday.getDate() + 1: on a Monday the 30th that would build 2026-11-31.
  const tuesdayDate = new Date(monday.getFullYear(), monday.getMonth(), monday.getDate() + 1);
  const tuesdayKey = [tuesdayDate.getFullYear(), pad(tuesdayDate.getMonth() + 1), pad(tuesdayDate.getDate())].join('-');
  const h = await openCalendar({
    role: 'student',
    assignments: [{ id: 'a1', class_id: 'c1', title: '내 과제', state: 'active', due_at: at(1, 13) }],
    tasks: [{ id: 't1', class_id: 'c1', title: '내 일반 과제', due_at: at(1, 10), record: { status: 'assigned' } }],
    announcements: [{ id: 'n1', class_id: 'c1', title: '내 알림', status: 'published', published_at: at(1, 8), read_status: {} }],
  });
  const tuesday = dayNode(h, tuesdayKey);
  const text = all(tuesday).map(node => node.textContent).join(' | ');
  assert.ok(text.includes('내 과제'));
  assert.ok(text.includes('내 일반 과제'));
  assert.ok(text.includes('내 알림'));
  assert.ok(text.includes('확인 필요'));
  assert.ok(text.includes('과제 마감'));
  assert.ok(text.includes('일반 과제 마감'));
  assert.ok(text.includes('알림장 게시'));
  assert.equal(h.calls.some(url => url.includes('/api/essay/general-tasks?class_id=')), false);
  assert.equal(h.calls.some(url => url.includes('/api/essay/announcements?class_id=')), false);
});

test('A03 week controls move the range without inventing events', async () => {
  const h = await openCalendar({
    role: 'teacher',
    classes: [{ id: 'c1', name: '1반' }],
    assignments: [{ id: 'a1', class_id: 'c1', title: '이번 주 과제', state: 'active', due_at: at(2, 15) }],
  });
  const before = nodes(h, 'week-calendar-range')[0].textContent;
  await buttonByText(h, '다음 주').onclick();
  const after = nodes(h, 'week-calendar-range')[0].textContent;
  assert.notEqual(before, after);
  assert.equal(all(h.elements.workspace).some(node => node.textContent === '이번 주 과제'), false);
  assert.ok(nodes(h, 'week-calendar-empty-week')[0].textContent.includes('임의로 채우지 않았습니다'));
  await buttonByText(h, '이번 주').onclick();
  assert.ok(all(h.elements.workspace).some(node => node.textContent === '이번 주 과제'));
});

test('A03 partial source failure keeps successful events and reports the failure', async () => {
  const h = await openCalendar({
    role: 'teacher',
    classes: [{ id: 'c1', name: '1반' }],
    assignmentError: true,
    tasks: [{ id: 't1', class_id: 'c1', title: '살아 있는 일정', due_at: at(0, 10), status: 'published' }],
  });
  assert.ok(all(h.elements.workspace).some(node => node.textContent === '살아 있는 일정'));
  const warning = nodes(h, 'week-calendar-warning')[0];
  assert.ok(warning);
  assert.ok(warning.textContent.includes('과제 일정을 불러오지 못했습니다'));
  assert.equal(nodes(h, 'week-calendar-empty-week').length, 0,
    'a source failure must not be rendered as an empty week');
});

test('A03 complete source failure is an explicit warning, not a zero-event claim', async () => {
  const h = await openCalendar({ role: 'teacher', classes: [{ id: 'c1', name: '1반' }], assignmentError: true, taskError: true, announcementError: true, scheduleError: true });
  assert.ok(nodes(h, 'week-calendar-warning')[0].textContent.includes('일부 일정을 불러오지 못했습니다'));
  assert.equal(nodes(h, 'week-calendar-empty-week').length, 0);
  assert.ok(nodes(h, 'week-calendar-summary')[0].textContent.startsWith('이번 주 저장된 일정 0개'));
});

test('A03 teacher timetable and dated game/inquiry schedules render inside the calendar', async () => {
  const h = await openCalendar({
    role: 'teacher',
    classes: [{ id: 'c1', name: '1반' }],
    schedules: [
      { id: 'slot1', class_id: 'c1', class_name: '1반', kind: 'timetable', title: '과학', weekday: 1, period: 3, start_time: '09:50', end_time: '10:30' },
      { id: 'g1', class_id: 'c1', class_name: '1반', kind: 'game', title: '분류 게임', starts_at: at(1, 10), activity_id: 'game_1' },
      { id: 'i1', class_id: 'c1', class_name: '1반', kind: 'inquiry', title: '물의 여행', starts_at: at(2, 13) },
      { id: 'a1', class_id: 'c1', class_name: '1반', kind: 'activity', title: '모둠 발표', starts_at: at(2, 14) },
    ],
  });
  const timetableText = all(nodes(h, 'week-timetable')[0]).map(node => node.textContent).join(' | ');
  assert.ok(timetableText.includes('주간 시간표'));
  assert.ok(timetableText.includes('과학'));
  assert.ok(timetableText.includes('09:50–10:30'));
  assert.ok(timetableText.includes('1반'));
  assert.equal(nodes(h, 'week-timetable-table').length, 1);
  assert.ok(buttonByText(h, '수정'), 'a teacher can edit an existing timetable slot');
  const gameCard = all(h.elements.workspace).find(node => node.className === 'week-event week-event-schedule-game');
  assert.ok(gameCard && gameCard.textContent.includes('분류 게임'));
  assert.ok(gameCard.textContent.includes('활동 연결됨'));
  const inquiryCard = all(h.elements.workspace).find(node => node.className === 'week-event week-event-schedule-inquiry');
  assert.ok(inquiryCard.textContent.includes('활동 연결 미정'));
  assert.ok(nodes(h, 'week-calendar-summary')[0].textContent.includes('게임 일정 1'));
  assert.ok(nodes(h, 'week-calendar-summary')[0].textContent.includes('탐구 일정 1'));
  assert.ok(nodes(h, 'week-calendar-summary')[0].textContent.includes('주간 시간표 1칸'));
  assert.equal(nodes(h, 'schedule-editor')[0].hidden, false);
});

test('H teacher schedule editor keeps each label attached to its own input', async () => {
  const h = await openCalendar({ role: 'teacher', classes: [{ id: 'c1', name: '1반' }] });
  const editor = nodes(h, 'schedule-editor')[0];
  const expected = {
    schedule_class_id: '학급', schedule_kind: '종류', schedule_title: '제목·과목', schedule_weekday: '요일',
    schedule_period: '교시', schedule_start_time: '시작 시각', schedule_end_time: '종료 시각',
    schedule_starts_at: '날짜·시작 시각', schedule_ends_at: '날짜·종료 시각(선택)',
    schedule_activity_id: '연결 활동 ID(선택)', schedule_notes: '메모(선택)',
  };
  const inputs = all(editor).filter(node => ['INPUT', 'TEXTAREA', 'SELECT'].includes(node.tagName));
  Object.entries(expected).forEach(([name, label]) => {
    const input = inputs.find(node => node.name === name);
    assert.ok(input, name);
    assert.equal(input.parentElement.tagName, 'LABEL', name);
    assert.ok(input.parentElement.textContent.startsWith(label), name + ' label');
  });
  const order = all(editor).filter(node => node.tagName === 'LABEL').map(node => node.textContent.slice(0, 2));
  assert.equal(all(editor).find(node => node.tagName === 'H3').textContent, '시간표·활동 일정 등록');
  assert.ok(order.length >= 11);
});

test('A03 student calendar is read-only and never shows another class schedule', async () => {
  const h = await openCalendar({
    role: 'student',
    schedules: [
      { id: 'slot1', class_id: 'c1', class_name: '1반', kind: 'timetable', title: '과학', weekday: 1, period: 3 },
      { id: 'g1', class_id: 'c1', class_name: '1반', kind: 'game', title: '분류 게임', starts_at: at(1, 10), activity_id: 'game_1' },
    ],
  });
  assert.equal(nodes(h, 'schedule-editor')[0].hidden, true);
  assert.equal(buttonByText(h, '수정'), undefined);
  assert.equal(buttonByText(h, '일정 저장'), undefined);
  assert.ok(all(nodes(h, 'week-timetable')[0]).some(node => node.textContent === '과학'));
  assert.ok(all(h.elements.workspace).some(node => node.textContent === '분류 게임'));
});

test('A03 teacher save sends only the entered values and a stable edit id', async () => {
  const h = await openCalendar({
    role: 'teacher',
    classes: [{ id: 'c1', name: '1반' }],
    schedules: [{ id: 'g1', class_id: 'c1', class_name: '1반', kind: 'game', title: '분류 게임', starts_at: at(1, 10), activity_id: 'game_1' }],
  });
  const edit = buttonByText(h, '수정');
  assert.equal(edit, undefined, 'dated schedule cards use 일정 수정, not the timetable 수정 button');
  const cardEdit = all(h.elements.workspace).find(node => node.tagName === 'BUTTON' && node.textContent === '일정 수정');
  await cardEdit.onclick();
  const editor = nodes(h, 'schedule-editor')[0];
  const inputs = all(editor).filter(node => node.tagName === 'INPUT' || node.tagName === 'TEXTAREA' || node.tagName === 'SELECT');
  const title = inputs.find(node => node.name === 'schedule_title');
  assert.equal(title.value, '분류 게임');
  const starts = inputs.find(node => node.name === 'schedule_starts_at');
  assert.ok(starts.value.includes('T'));
  title.value = '분류 게임(수정)';
  await buttonByText(h, '일정 저장').onclick();
  assert.equal(h.writes.length, 1);
  assert.equal(h.writes[0].body.id, 'g1');
  assert.equal(h.writes[0].body.kind, 'game');
  assert.equal(h.writes[0].body.title, '분류 게임(수정)');
  assert.ok(h.writes[0].body.starts_at.endsWith('Z'));
});

// ---- CALMONTH: teacher week / month / year switch ----
const VIEW_KEY = 'thinkgrow-teacher-calendar-view';
function memoryStorage(initial) {
  const store = initial ? { [VIEW_KEY]: initial } : {};
  return { store, getItem: key => (key in store ? store[key] : null), setItem: (key, value) => { store[key] = String(value); } };
}
function monthAt(date, hour = 9) {
  const now = new Date();
  return new Date(now.getFullYear(), now.getMonth(), date, hour).toISOString();
}
function byRole(h, role) { return all(h.elements.workspace).filter(node => node.role === role); }
function withClass(h, name) { return all(h.elements.workspace).filter(node => String(node.className).split(' ').includes(name)); }
function monthGrid(h) { return byRole(h, 'grid')[0]; }
function monthLabel(offset = 0) {
  const now = new Date();
  const date = new Date(now.getFullYear(), now.getMonth() + offset, 1);
  return date.getFullYear() + '년 ' + (date.getMonth() + 1) + '월';
}
function dayButton(h, key) { return all(h.elements.workspace).find(node => node.tagName === 'BUTTON' && node['data-date'] === key); }
function keyOf(year, month, date) { return year + '-' + String(month + 1).padStart(2, '0') + '-' + String(date).padStart(2, '0'); }
// The month grid reserves a bar lane for a whole week row, so the long assignment must not end
// in the same Monday-to-Sunday row as the day with five tasks (the 20th). That happens only when
// the 14th is a Monday (the 20th is then the Sunday of that row), so end on the 13th in that month.
const LONG_END = new Date(new Date().getFullYear(), new Date().getMonth(), 14).getDay() === 1 ? 13 : 14;
const monthFixture = {
  role: 'teacher',
  calendar: true,
  classes: [{ id: 'c1', name: '1반' }],
  assignments: [
    { id: 'a1', class_id: 'c1', title: '긴 과제', state: 'active', starts_at: monthAt(3), due_at: monthAt(LONG_END, 15) },
    { id: 'a2', class_id: 'c1', title: '같은 날 과제', state: 'active', starts_at: monthAt(8, 9), due_at: monthAt(8, 17) },
    { id: 'a3', class_id: 'c1', title: '시작만 있는 과제', state: 'active', starts_at: monthAt(21) },
  ],
  tasks: [1, 2, 3, 4, 5].map(index => ({ id: 't' + index, class_id: 'c1', title: '할 일 ' + index, due_at: monthAt(20, 8 + index), status: 'published' })),
};

test('CALMONTH teacher with the calendar script gets a 주·월·년 switch and starts on the week', async () => {
  const storage = memoryStorage();
  const h = await openCalendar({ ...monthFixture, storage });
  const radios = byRole(h, 'radio');
  assert.deepEqual(radios.map(node => node.textContent), ['주', '월', '년']);
  assert.deepEqual(radios.map(node => node['aria-checked']), ['true', 'false', 'false']);
  assert.equal(withClass(h, 'tcal-switch')[0].role, 'radiogroup');
  assert.equal(withClass(h, 'tcal-switch')[0]['aria-label'], '달력 보기');
  assert.equal(nodes(h, 'week-calendar-grid')[0].hidden, false);
  assert.equal(nodes(h, 'week-timetable')[0].hidden, false);
  assert.equal(monthGrid(h), undefined, 'no month grid is drawn while the week shows');
  assert.ok(buttonByText(h, '이전 주') && buttonByText(h, '이번 주') && buttonByText(h, '다음 주'));
});

test('CALMONTH choosing 월 draws the grid, hides the week grid and renames the buttons', async () => {
  const storage = memoryStorage();
  const h = await openCalendar({ ...monthFixture, storage });
  await buttonByText(h, '월').onclick();
  const grid = monthGrid(h);
  assert.ok(grid, 'a role=grid month grid');
  assert.equal(grid['aria-label'], monthLabel());
  assert.equal(nodes(h, 'week-calendar-grid')[0].hidden, true);
  assert.equal(nodes(h, 'week-timetable')[0].hidden, true);
  assert.equal(byRole(h, 'columnheader').map(node => node.textContent).join(''), '월화수목금토일');
  // One header row plus one row per Monday-to-Sunday week of the month (four in a February that starts on a Monday).
  const monthStart = new Date(new Date().getFullYear(), new Date().getMonth(), 1);
  const monthDays = new Date(monthStart.getFullYear(), monthStart.getMonth() + 1, 0).getDate();
  assert.equal(byRole(h, 'row').length, 1 + Math.ceil(((monthStart.getDay() + 6) % 7 + monthDays) / 7));
  assert.ok(byRole(h, 'gridcell').length >= 28 && byRole(h, 'gridcell').length % 7 === 0);
  assert.ok(buttonByText(h, '이전 달') && buttonByText(h, '이번 달') && buttonByText(h, '다음 달'));
  assert.equal(buttonByText(h, '이전 주'), undefined);
  assert.equal(nodes(h, 'week-calendar-range')[0].textContent, monthLabel());
  assert.ok(nodes(h, 'week-calendar-summary')[0].textContent.startsWith('이번 달 저장된 일정'));
  assert.equal(storage.store[VIEW_KEY], 'month');
  assert.deepEqual(byRole(h, 'radio').map(node => node['aria-checked']), ['false', 'true', 'false']);
  await buttonByText(h, '다음 달').onclick();
  assert.equal(monthGrid(h)['aria-label'], monthLabel(1));
  await buttonByText(h, '이번 달').onclick();
  assert.equal(monthGrid(h)['aria-label'], monthLabel());
});

test('CALMONTH the remembered view opens first; a failing storage falls back to the week', async () => {
  const remembered = await openCalendar({ ...monthFixture, storage: memoryStorage('month') });
  assert.ok(monthGrid(remembered));
  assert.equal(nodes(remembered, 'week-calendar-grid')[0].hidden, true);
  const broken = {
    getItem() { throw new Error('storage blocked'); },
    setItem() { throw new Error('storage blocked'); },
  };
  const h = await openCalendar({ ...monthFixture, storage: broken });
  assert.equal(monthGrid(h), undefined);
  assert.equal(nodes(h, 'week-calendar-grid')[0].hidden, false);
  await buttonByText(h, '월').onclick();
  assert.ok(monthGrid(h), 'switching still works when nothing can be saved');
  const nothing = await openCalendar({ ...monthFixture });
  assert.equal(monthGrid(nothing), undefined, 'no localStorage at all means the week');
});

test('CALMONTH month grid shows bars, chips and a +n개 더 line, with reading names', async () => {
  const h = await openCalendar({ ...monthFixture, storage: memoryStorage('month') });
  const now = new Date();
  const month = now.getMonth() + 1;
  const bars = withClass(h, 'tcal-bar');
  assert.ok(bars.length >= 2, 'the long assignment and the same-day assignment are bars');
  assert.ok(bars.some(node => node['aria-label'] === '과제 긴 과제, ' + month + '월 3일 시작, ' + month + '월 ' + LONG_END + '일 마감'));
  assert.ok(bars.some(node => node['aria-label'] === '과제 같은 날 과제, ' + month + '월 8일 시작, ' + month + '월 8일 마감'));
  assert.equal(withClass(h, 'is-same-day').length, 1);
  assert.ok(bars.every(node => node.tagName === 'BUTTON'));
  const chipTitles = withClass(h, 'tcal-chip-title').map(node => node.textContent);
  assert.ok(chipTitles.includes('시작만 있는 과제'), 'an unpaired start stays a chip');
  assert.ok(chipTitles.includes('할 일 1'));
  assert.equal(chipTitles.includes('긴 과제'), false, 'a bar is not repeated as a chip');
  const more = withClass(h, 'tcal-more');
  assert.ok(more.some(node => node.textContent === '+2개 더'), 'five tasks on one day, three lines shown');
  assert.equal(withClass(h, 'tcal-chip').filter(node => node.className.includes('tcal-chip-task-due')).length, 3);
  const cell = dayButton(h, keyOf(now.getFullYear(), now.getMonth(), 20));
  assert.equal(cell['aria-label'], month + '월 20일, 일정 5개');
  const longDay = dayButton(h, keyOf(now.getFullYear(), now.getMonth(), 10));
  assert.equal(longDay['aria-label'], month + '월 10일, 걸친 과제 1개');
});

test('CALMONTH picking a day fills the side panel and 이 주 보기 goes to that week', async () => {
  const storage = memoryStorage('month');
  const h = await openCalendar({ ...monthFixture, storage });
  const now = new Date();
  const month = now.getMonth() + 1;
  assert.equal(withClass(h, 'tcal-side-title')[0].textContent.startsWith(month + '월 ' + now.getDate() + '일 ('), true,
    'today is picked when the month opens');
  dayButton(h, keyOf(now.getFullYear(), now.getMonth(), 20)).onclick();
  assert.equal(withClass(h, 'tcal-side-title')[0].textContent.startsWith(month + '월 20일 ('), true);
  const side = withClass(h, 'tcal-side')[0];
  assert.equal(all(side).filter(node => node.className && node.className.startsWith('week-event ')).length, 5);
  dayButton(h, keyOf(now.getFullYear(), now.getMonth(), 10)).onclick();
  const side2 = withClass(h, 'tcal-side')[0];
  const barLine = all(side2).find(node => node.className === 'tcal-side-bar-text');
  assert.equal(barLine.textContent, '과제 긴 과제 · ' + month + '월 3일 시작 · ' + month + '월 ' + LONG_END + '일 마감');
  assert.ok(all(side2).some(node => node.tagName === 'BUTTON' && node.textContent === '과제 열기'));
  await all(side2).find(node => node.tagName === 'BUTTON' && node.textContent === '이 주 보기').onclick();
  assert.equal(withClass(h, 'tcal-month-view')[0].hidden, true);
  assert.equal(nodes(h, 'week-calendar-grid')[0].hidden, false);
  assert.ok(buttonByText(h, '이전 주'));
  assert.equal(storage.store[VIEW_KEY], 'week');
  const days = nodes(h, 'week-calendar-day').map(node => node.dataset.date);
  assert.ok(days.includes(keyOf(now.getFullYear(), now.getMonth(), 10)), 'the week that holds the picked day');
});

test('CALMONTH clicking a bar picks its start day and lists that assignment first', async () => {
  const h = await openCalendar({ ...monthFixture, storage: memoryStorage('month') });
  const bar = withClass(h, 'tcal-bar').find(node => node['aria-label'].startsWith('과제 긴 과제'));
  bar.onclick();
  const now = new Date();
  assert.equal(withClass(h, 'tcal-side-title')[0].textContent.startsWith((now.getMonth() + 1) + '월 3일 ('), true);
  assert.equal(withClass(h, 'tcal-side-bar')[0].className, 'tcal-side-bar is-focus');
});

test('CALMONTH keyboard: arrows rove, the month edge turns the page, Enter picks', async () => {
  const h = await openCalendar({ ...monthFixture, storage: memoryStorage('month') });
  const now = new Date();
  const y = now.getFullYear(), m = now.getMonth();
  const press = (key, date) => monthGrid(h).onkeydown({ key, target: { dataset: { date } }, preventDefault() {} });
  assert.equal(dayButton(h, keyOf(y, m, now.getDate()))['tabindex'], '0', 'only the picked day is a tab stop');
  assert.equal(dayButton(h, keyOf(y, m, now.getDate() === 1 ? 2 : 1))['tabindex'], '-1');
  press('ArrowRight', keyOf(y, m, 10));
  assert.equal(dayButton(h, keyOf(y, m, 11))['tabindex'], '0');
  press('Enter', keyOf(y, m, 11));
  assert.equal(withClass(h, 'tcal-side-title')[0].textContent.startsWith((m + 1) + '월 11일 ('), true);
  const last = new Date(y, m + 1, 0).getDate();
  press('ArrowRight', keyOf(y, m, last));
  assert.equal(monthGrid(h)['aria-label'], monthLabel(1), 'moving past the last day opens the next month');
  assert.equal(withClass(h, 'tcal-side-title')[0].textContent.endsWith('1일 (' + ['일', '월', '화', '수', '목', '금', '토'][new Date(y, m + 1, 1).getDay()] + ')'), true);
  const next = new Date(y, m + 1, 1);
  press('PageUp', keyOf(next.getFullYear(), next.getMonth(), 1));
  assert.equal(monthGrid(h)['aria-label'], monthLabel(0));
  press('PageDown', keyOf(y, m, 15));
  assert.equal(monthGrid(h)['aria-label'], monthLabel(1));
});

// ---- CALYEAR: teacher school-year view ----
function schoolYearNow(offset = 0) {
  const now = new Date();
  return (now.getMonth() >= 2 ? now.getFullYear() : now.getFullYear() - 1) + offset;
}
function yearGrids(h) { return byRole(h, 'grid'); }
function yearTitle(h) { return withClass(h, 'tcal-year-title')[0].textContent; }
const yearFixture = {
  ...monthFixture,
  schedules: [
    { id: 'g1', class_id: 'c1', class_name: '1반', kind: 'game', title: '분류 게임', starts_at: monthAt(12, 10) },
    { id: 'i1', class_id: 'c1', class_name: '1반', kind: 'inquiry', title: '물의 여행', starts_at: monthAt(12, 13) },
  ],
};

test('CALYEAR 년 draws the twelve months of the school year and is remembered', async () => {
  const storage = memoryStorage();
  const h = await openCalendar({ ...yearFixture, storage });
  await buttonByText(h, '년').onclick();
  const year = schoolYearNow();
  assert.equal(storage.store[VIEW_KEY], 'year');
  assert.equal(yearGrids(h).length, 12, 'one role=grid per small month');
  assert.equal(yearGrids(h)[0]['aria-label'], year + '년 3월');
  assert.equal(yearGrids(h)[11]['aria-label'], (year + 1) + '년 2월');
  assert.equal(yearTitle(h), year + '학년도');
  assert.equal(nodes(h, 'week-calendar-range')[0].textContent, year + '학년도 (' + year + '년 3월 – ' + (year + 1) + '년 2월)');
  assert.ok(buttonByText(h, '이전 학년도') && buttonByText(h, '이번 학년도') && buttonByText(h, '다음 학년도'));
  assert.equal(buttonByText(h, '이전 주'), undefined);
  assert.ok(nodes(h, 'week-calendar-summary')[0].textContent.startsWith('이번 학년도 저장된 일정 '));
  assert.equal(nodes(h, 'week-calendar-grid')[0].hidden, true);
  assert.equal(withClass(h, 'tcal-year-view')[0].hidden, false);
  assert.equal(withClass(h, 'tcal-year-note').length, 0, 'the placeholder is gone');
  assert.deepEqual(byRole(h, 'radio').map(node => node['aria-checked']), ['false', 'false', 'true']);
  const names = withClass(h, 'tcal-ymonth-name').map(node => node.textContent);
  assert.equal(names.length, 12);
  assert.equal(names[0], '3월');
  assert.equal(names[10], (year + 1) + '년 1월');
  assert.equal(names[11], (year + 1) + '년 2월');
  await buttonByText(h, '주').onclick();
  assert.equal(withClass(h, 'tcal-year-view')[0].hidden, true);
  assert.equal(nodes(h, 'week-calendar-grid')[0].hidden, false);
});

test('CALYEAR the remembered 년 opens the year first', async () => {
  const h = await openCalendar({ ...yearFixture, storage: memoryStorage('year') });
  assert.equal(yearGrids(h).length, 12);
  assert.equal(yearTitle(h), schoolYearNow() + '학년도');
  assert.equal(nodes(h, 'week-calendar-grid')[0].hidden, true);
});

test('CALYEAR the school-year buttons move by one year and 이번 학년도 comes back', async () => {
  const h = await openCalendar({ ...yearFixture, storage: memoryStorage('year') });
  await buttonByText(h, '다음 학년도').onclick();
  assert.equal(yearTitle(h), schoolYearNow(1) + '학년도');
  await buttonByText(h, '다음 학년도').onclick();
  assert.equal(yearTitle(h), schoolYearNow(2) + '학년도');
  await buttonByText(h, '이전 학년도').onclick();
  assert.equal(yearTitle(h), schoolYearNow(1) + '학년도');
  await buttonByText(h, '이번 학년도').onclick();
  assert.equal(yearTitle(h), schoolYearNow() + '학년도');
});

test('CALYEAR a month name opens that month; the day buttons have reading names', async () => {
  const storage = memoryStorage('year');
  const h = await openCalendar({ ...yearFixture, storage });
  const year = schoolYearNow();
  const nameButton = withClass(h, 'tcal-ymonth-name')[0];
  assert.ok(/^3월, 일정 \d+개$/.test(nameButton['aria-label']));
  const now = new Date();
  const thisMonthName = withClass(h, 'tcal-ymonth-name').find(node => node['aria-label'].replace(/^\d+년 /, '').startsWith((now.getMonth() + 1) + '월, '));
  assert.ok(thisMonthName['aria-label'].endsWith('개'));
  const twelfth = dayButton(h, keyOf(now.getFullYear(), now.getMonth(), 12));
  assert.equal(twelfth['aria-label'], (now.getMonth() + 1) + '월 12일, 일정 2개');
  assert.equal(dayButton(h, keyOf(now.getFullYear(), now.getMonth(), 11))['aria-label'], (now.getMonth() + 1) + '월 11일', 'an empty day is still a button');
  await nameButton.onclick();
  assert.equal(storage.store[VIEW_KEY], 'month');
  assert.equal(yearGrids(h).length, 1);
  assert.equal(monthGrid(h)['aria-label'], year + '년 3월');
  assert.equal(withClass(h, 'tcal-year-view')[0].hidden, true);
  assert.equal(withClass(h, 'tcal-month-view')[0].hidden, false);
  assert.ok(buttonByText(h, '이전 달'));
});

test('CALYEAR a January name opens that January of the next calendar year', async () => {
  const h = await openCalendar({ ...yearFixture, storage: memoryStorage('year') });
  const year = schoolYearNow();
  await buttonByText(h, (year + 1) + '년 1월').onclick();
  assert.equal(monthGrid(h)['aria-label'], (year + 1) + '년 1월');
});

test('CALYEAR a day opens its month with that day picked', async () => {
  const h = await openCalendar({ ...yearFixture, storage: memoryStorage('year') });
  const now = new Date();
  await dayButton(h, keyOf(now.getFullYear(), now.getMonth(), 12)).onclick();
  assert.equal(monthGrid(h)['aria-label'], monthLabel());
  assert.equal(withClass(h, 'tcal-side-title')[0].textContent.startsWith((now.getMonth() + 1) + '월 12일 ('), true);
  assert.equal(dayButton(h, keyOf(now.getFullYear(), now.getMonth(), 12))['tabindex'], '0');
});

test('CALYEAR dots follow the legend order, at most three, and the legend colour classes', async () => {
  const h = await openCalendar({ ...yearFixture, assignments: [
    ...monthFixture.assignments,
    { id: 'a9', class_id: 'c1', title: '같은 날 둘', state: 'active', starts_at: monthAt(12, 8), due_at: monthAt(12, 17) },
  ], storage: memoryStorage('year') });
  const now = new Date();
  const button = dayButton(h, keyOf(now.getFullYear(), now.getMonth(), 12));
  const dots = all(button).filter(node => String(node.className).startsWith('tcal-ydot '));
  assert.deepEqual(dots.map(node => node.className), ['tcal-ydot tcal-dot-assignment-start', 'tcal-ydot tcal-dot-assignment-due', 'tcal-ydot tcal-dot-schedule-game'],
    '4 kinds (start, due, game, inquiry) show only the first three');
  const eighth = dayButton(h, keyOf(now.getFullYear(), now.getMonth(), 20));
  assert.equal(all(eighth).filter(node => String(node.className).startsWith('tcal-ydot ')).length, 1, 'five tasks of one kind are one dot');
});

test('CALYEAR today is marked and other-month cells are empty', async () => {
  const h = await openCalendar({ ...yearFixture, storage: memoryStorage('year') });
  const now = new Date();
  const today = dayButton(h, keyOf(now.getFullYear(), now.getMonth(), now.getDate()));
  assert.equal(today.classList.contains('is-today'), true);
  const blanks = withClass(h, 'tcal-ycell').filter(node => node.classList.contains('is-blank'));
  assert.ok(blanks.length > 0);
  assert.ok(blanks.every(node => node.children.length === 0 && node.textContent === ''));
  const yesterday = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1);
  if (yesterday.getMonth() === now.getMonth() || schoolYearNow() === (yesterday.getMonth() >= 2 ? yesterday.getFullYear() : yesterday.getFullYear() - 1)) {
    const past = dayButton(h, keyOf(yesterday.getFullYear(), yesterday.getMonth(), yesterday.getDate()));
    assert.equal(past.classList.contains('is-past'), true);
  }
});

test('CALYEAR keyboard: arrows rove, the month end hands over, Page Up/Down change the year, Enter opens', async () => {
  const h = await openCalendar({ ...yearFixture, storage: memoryStorage('year') });
  const year = schoolYearNow();
  const grid = withClass(h, 'tcal-year-grid')[0];
  const press = (key, date) => grid.onkeydown({ key, target: { dataset: { date } }, preventDefault() {} });
  assert.equal(dayButton(h, keyOf(year, 2, 1))['tabindex'], '0', 'each month grid has one tab stop');
  press('ArrowRight', keyOf(year, 2, 1));
  assert.equal(dayButton(h, keyOf(year, 2, 2))['tabindex'], '0');
  assert.equal(dayButton(h, keyOf(year, 2, 1))['tabindex'], '-1');
  press('ArrowRight', keyOf(year, 2, 31));
  assert.equal(dayButton(h, keyOf(year, 3, 1))['tabindex'], '0', 'past the last day goes on to the next month grid');
  press('ArrowLeft', keyOf(year, 3, 1));
  assert.equal(dayButton(h, keyOf(year, 2, 31))['tabindex'], '0');
  press('ArrowDown', keyOf(year, 2, 10));
  assert.equal(dayButton(h, keyOf(year, 2, 17))['tabindex'], '0');
  press('PageDown', keyOf(year, 5, 15));
  assert.equal(yearTitle(h), (year + 1) + '학년도');
  press('PageUp', keyOf(year + 1, 5, 15));
  assert.equal(yearTitle(h), year + '학년도');
  press('ArrowRight', keyOf(year + 1, 1, new Date(year + 1, 2, 0).getDate()));
  assert.equal(yearTitle(h), (year + 1) + '학년도', 'past the last day of February opens the next school year');
  press('Enter', keyOf(year + 1, 2, 1));
  assert.equal(monthGrid(h)['aria-label'], (year + 1) + '년 3월');
});

test('CALYEAR month to year keeps the school year of the month; week to year uses the Monday', async () => {
  const now = new Date();
  const h = await openCalendar({ ...yearFixture, storage: memoryStorage('month') });
  const toJanuary = (12 - now.getMonth()) % 12 || 12;
  for (let step = 0; step < toJanuary; step += 1) await buttonByText(h, '다음 달').onclick();
  const january = new Date(now.getFullYear(), now.getMonth() + toJanuary, 1);
  assert.equal(january.getMonth(), 0);
  await buttonByText(h, '년').onclick();
  assert.equal(yearTitle(h), (january.getFullYear() - 1) + '학년도', 'January belongs to the school year before');
  await buttonByText(h, '월').onclick();
  assert.equal(monthGrid(h)['aria-label'], monthLabel(toJanuary), 'the month switch goes back to the month of the cursor');
  const w = await openCalendar({ ...yearFixture, storage: memoryStorage() });
  for (let step = 0; step < 60; step += 1) await buttonByText(w, '다음 주').onclick();
  const monday = weekStart();
  monday.setDate(monday.getDate() + 60 * 7);
  await buttonByText(w, '년').onclick();
  assert.equal(yearTitle(w), (monday.getMonth() >= 2 ? monday.getFullYear() : monday.getFullYear() - 1) + '학년도');
});

test('CALMONTH week to month uses the Monday of the viewed week', async () => {
  const h = await openCalendar({ ...monthFixture, storage: memoryStorage() });
  await buttonByText(h, '다음 주').onclick();
  const monday = weekStart();
  monday.setDate(monday.getDate() + 7);
  await buttonByText(h, '월').onclick();
  assert.equal(monthGrid(h)['aria-label'], monday.getFullYear() + '년 ' + (monday.getMonth() + 1) + '월');
  await buttonByText(h, '주').onclick();
  assert.equal(withClass(h, 'tcal-month-view')[0].hidden, true);
  assert.ok(buttonByText(h, '이전 주'));
});

test('CALMONTH students and teachers without the script keep the plain week view', async () => {
  const student = await openCalendar({ role: 'student', calendar: true, storage: memoryStorage('month'),
    assignments: [{ id: 'a1', class_id: 'c1', title: '내 과제', state: 'active', due_at: at(1, 13) }] });
  assert.equal(byRole(student, 'radio').length, 0);
  assert.equal(withClass(student, 'tcal-switch').length, 0);
  assert.equal(monthGrid(student), undefined);
  assert.ok(buttonByText(student, '이전 주') && buttonByText(student, '다음 주'));
  const teacher = await openCalendar({ role: 'teacher', storage: memoryStorage('month'), classes: [{ id: 'c1', name: '1반' }] });
  assert.equal(byRole(teacher, 'radio').length, 0);
  assert.equal(monthGrid(teacher), undefined);
  assert.ok(buttonByText(teacher, '이전 주'));
});

// ---- CALHOLI: holidays and school-calendar days on the teacher calendar ----
const pad2 = value => String(value).padStart(2, '0');
const keyOfDate = date => date.getFullYear() + '-' + pad2(date.getMonth() + 1) + '-' + pad2(date.getDate());
const shiftDay = (date, count) => new Date(date.getFullYear(), date.getMonth(), date.getDate() + count);
const holidayRooms = [{ id: 'c1', name: '1반' }, { id: 'c2', name: '2반' }];

function editorParts(h) {
  const editor = nodes(h, 'schedule-editor')[0];
  const input = name => all(editor).find(node => node.name === name);
  const group = name => all(editor).filter(node => node.className === 'schedule-fields').find(box => all(box).includes(input(name)));
  return { editor, input, group, allBox: all(editor).find(node => node.className === 'schedule-all-classes') };
}
function pickAcademic(parts) {
  parts.input('schedule_kind').value = 'academic';
  parts.input('schedule_kind').onchange();
}

test('CALHOLI teacher editor offers 학사 일정 and shows only the date fields for it', async () => {
  const h = await openCalendar({ role: 'teacher', calendar: true, classes: holidayRooms });
  const parts = editorParts(h);
  assert.ok(all(parts.input('schedule_kind')).some(node => node.textContent === '학사 일정'));
  parts.input('schedule_kind').value = 'timetable';
  parts.input('schedule_kind').onchange();
  assert.equal(parts.group('schedule_weekday').hidden, false);
  assert.equal(parts.group('schedule_starts_on').hidden, true);
  pickAcademic(parts);
  assert.equal(parts.group('schedule_starts_on').hidden, false);
  assert.equal(parts.group('schedule_weekday').hidden, true);
  assert.equal(parts.group('schedule_starts_at').hidden, true);
  assert.equal(parts.allBox.hidden, false, 'new entries can go to every class');
  const labels = all(parts.group('schedule_starts_on')).filter(node => node.tagName === 'LABEL').map(node => node.textContent);
  assert.ok(labels.some(text => text.startsWith('세부 종류')) && labels.some(text => text.startsWith('시작 날짜')) && labels.some(text => text.startsWith('끝 날짜')));
  assert.ok(labels.some(text => text.startsWith('내 학급 모두에 넣기')));
  ['방학', '재량휴업일', '개교기념일', '학기 시작', '학기 끝', '기타'].forEach(label => assert.ok(all(parts.input('schedule_academic_type')).some(node => node.textContent === label), label));
});

test('CALHOLI 내 학급 모두에 넣기 saves once per class with only date fields', async () => {
  const h = await openCalendar({ role: 'teacher', calendar: true, classes: holidayRooms });
  const parts = editorParts(h);
  pickAcademic(parts);
  parts.input('schedule_title').value = '여름방학';
  parts.input('schedule_academic_type').value = 'vacation';
  parts.input('schedule_starts_on').value = '2026-07-24';
  parts.input('schedule_ends_on').value = '2026-08-16';
  parts.input('schedule_all_classes').checked = true;
  await buttonByText(h, '일정 저장').onclick();
  assert.equal(h.writes.length, 2);
  assert.deepEqual(h.writes.map(write => write.body.class_id).sort(), ['c1', 'c2']);
  h.writes.forEach(write => {
    assert.equal(write.body.kind, 'academic');
    assert.equal(write.body.academic_type, 'vacation');
    assert.equal(write.body.starts_on, '2026-07-24');
    assert.equal(write.body.ends_on, '2026-08-16');
    assert.equal(write.body.starts_at, undefined);
    assert.equal(write.body.weekday, undefined);
  });
  assert.ok(h.elements.notice.textContent.includes('2개 학급'));
});

test('CALHOLI without the all-classes box only the chosen class is saved, and an empty end date repeats the start', async () => {
  const h = await openCalendar({ role: 'teacher', calendar: true, classes: holidayRooms });
  const parts = editorParts(h);
  pickAcademic(parts);
  parts.input('schedule_title').value = '개교기념일';
  parts.input('schedule_academic_type').value = 'anniversary';
  parts.input('schedule_starts_on').value = '2026-10-05';
  parts.input('schedule_class_id').value = 'c2';
  await buttonByText(h, '일정 저장').onclick();
  assert.equal(h.writes.length, 1);
  assert.equal(h.writes[0].body.class_id, 'c2');
  assert.equal(h.writes[0].body.ends_on, '2026-10-05');
});

test('CALHOLI the editor stops an end date before the start and a span over 120 days', async () => {
  const h = await openCalendar({ role: 'teacher', calendar: true, classes: holidayRooms });
  const parts = editorParts(h);
  pickAcademic(parts);
  parts.input('schedule_title').value = '방학';
  parts.input('schedule_starts_on').value = '2026-08-16';
  parts.input('schedule_ends_on').value = '2026-07-24';
  await buttonByText(h, '일정 저장').onclick();
  assert.ok(h.elements.notice.textContent.includes('끝 날짜는 시작 날짜와 같거나 이후'));
  parts.input('schedule_starts_on').value = '2026-01-01';
  parts.input('schedule_ends_on').value = '2026-05-01';
  await buttonByText(h, '일정 저장').onclick();
  assert.ok(h.elements.notice.textContent.includes('최대 120일'));
  parts.input('schedule_ends_on').value = '2026-04-30';
  await buttonByText(h, '일정 저장').onclick();
  assert.equal(h.writes.length, 1, 'only the 120-day span was sent');
});

test('CALHOLI a failed class is named in the notice and the others stay saved', async () => {
  const h = await openCalendar({ role: 'teacher', calendar: true, classes: holidayRooms, failSaveFor: 'c2' });
  const parts = editorParts(h);
  pickAcademic(parts);
  parts.input('schedule_title').value = '여름방학';
  parts.input('schedule_starts_on').value = '2026-07-24';
  parts.input('schedule_all_classes').checked = true;
  await buttonByText(h, '일정 저장').onclick();
  assert.equal(h.writes.length, 2);
  const text = h.elements.notice.textContent;
  assert.ok(text.includes('1개 학급') && text.includes('2반'), text);
  assert.ok(h.calls.filter(url => url.includes('/api/essay/schedules')).length >= 2, 'the list is loaded again');
});

test('CALHOLI week view hangs holiday and school-day names under the weekday heading', async () => {
  const monday = weekStart();
  const holidayData = { years: { [monday.getFullYear()]: { status: 'verified', days: [{ date: keyOfDate(shiftDay(monday, 1)), name: '시험 공휴일', substitute: false }] } } };
  const h = await openCalendar({
    role: 'teacher', calendar: true, classes: holidayRooms, holidayData,
    schedules: [{ id: 'v1', class_id: 'c1', class_name: '1반', kind: 'academic', title: '여름방학', academic_type: 'vacation', starts_on: keyOfDate(monday), ends_on: keyOfDate(shiftDay(monday, 2)) }],
  });
  const tuesday = dayNode(h, keyOfDate(shiftDay(monday, 1)));
  const tags = all(tuesday).filter(node => String(node.className).startsWith('tcal-week-tag '));
  assert.deepEqual(tags.map(node => node.textContent), ['시험 공휴일', '여름방학']);
  assert.equal(all(dayNode(h, keyOfDate(shiftDay(monday, 3)))).filter(node => String(node.className).startsWith('tcal-week-tag ')).length, 0);
  assert.equal(all(tuesday).filter(node => String(node.className).startsWith('week-event ')).length, 0, 'a school day is not an event card');
  assert.ok(nodes(h, 'week-calendar-summary')[0].textContent.includes('이번 주 저장된 일정 0개'));
  assert.ok(withClass(h, 'week-calendar-key-holiday').length === 1 && withClass(h, 'week-calendar-key-academic').length === 1, 'the legend names both');
});

test('CALHOLI month view puts the holiday and the school day on top of the side panel, and 일정 수정 opens the editor', async () => {
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const holidayData = { years: { [today.getFullYear()]: { status: 'verified', days: [{ date: keyOfDate(today), name: '시험 공휴일', substitute: false }] } } };
  const h = await openCalendar({
    role: 'teacher', calendar: true, storage: memoryStorage('month'), classes: holidayRooms, holidayData,
    schedules: [{ id: 'v1', class_id: 'c1', class_name: '1반', kind: 'academic', title: '여름방학', academic_type: 'vacation', starts_on: keyOfDate(shiftDay(today, -2)), ends_on: keyOfDate(shiftDay(today, 2)) }],
  });
  const side = withClass(h, 'tcal-side')[0];
  const lines = all(side).filter(node => ['tcal-side-holiday', 'tcal-side-academic'].includes(node.className));
  assert.deepEqual(lines.map(node => node.className), ['tcal-side-holiday', 'tcal-side-academic']);
  assert.ok(lines[0].textContent.includes('시험 공휴일'));
  assert.ok(lines[1].textContent.includes('여름방학') && lines[1].textContent.includes('방학'));
  assert.ok(withClass(h, 'tcal-cell').find(node => node.dataset.date === keyOfDate(today)).classList.contains('is-holiday'));
  assert.ok(withClass(h, 'tcal-aband').length >= 1);
  const edit = all(lines[1]).find(node => node.tagName === 'BUTTON' && node.textContent === '일정 수정');
  await edit.onclick();
  const parts = editorParts(h);
  assert.equal(parts.input('schedule_kind').value, 'academic');
  assert.equal(parts.input('schedule_title').value, '여름방학');
  assert.equal(parts.input('schedule_starts_on').value, keyOfDate(shiftDay(today, -2)));
  assert.equal(parts.input('schedule_ends_on').value, keyOfDate(shiftDay(today, 2)));
  assert.equal(parts.allBox.hidden, true, 'the all-classes box is for new entries only');
  parts.input('schedule_title').value = '여름방학(수정)';
  await buttonByText(h, '일정 저장').onclick();
  assert.equal(h.writes.length, 1);
  assert.equal(h.writes[0].body.id, 'v1');
  assert.equal(h.writes[0].body.class_id, 'c1');
});

test('CALHOLI a student never gets a card or a holiday request for school days that slip into the list', async () => {
  const h = await openCalendar({
    role: 'student',
    schedules: [
      { id: 'slot1', class_id: 'c1', class_name: '1반', kind: 'timetable', title: '과학', weekday: 1, period: 3 },
      { id: 'v1', class_id: 'c1', class_name: '1반', kind: 'academic', title: '여름방학', academic_type: 'vacation', starts_on: keyOfDate(weekStart()), ends_on: keyOfDate(shiftDay(weekStart(), 3)) },
    ],
  });
  assert.equal(all(h.elements.workspace).some(node => String(node.textContent).includes('여름방학')), false);
  assert.equal(nodes(h, 'week-calendar-day').some(node => all(node).some(item => String(item.className).startsWith('week-event '))), false);
  assert.equal(h.calls.some(url => url.includes('korean-holidays')), false);
  assert.equal(withClass(h, 'week-calendar-key-academic').length, 0);
  assert.ok(all(nodes(h, 'week-timetable')[0]).some(node => node.textContent === '과학'));
});

// ---- MENU-M12: the academic-schedule fields point to the student list for the class term ----
function termLinkOf(h) {
  return all(nodes(h, 'schedule-editor')[0]).find(node => node.className === 'schedule-term-link');
}

test('MENU-M12 online: the term note and button show with 학사 일정 and hide for other kinds; the button opens classes', async () => {
  const h = await openCalendar({ role: 'teacher', calendar: true, cloud: true, classes: holidayRooms });
  const rendered = [];
  h.context.render = view => { rendered.push(view); };
  const parts = editorParts(h);
  const link = termLinkOf(h);
  assert.ok(link, 'the note exists online');
  const academic = all(parts.editor).find(node => node.className === 'schedule-fields' && all(node).includes(link));
  assert.ok(academic, 'the note sits inside the academic fields');
  assert.equal(academic.hidden, true, 'hidden with the other kinds');
  pickAcademic(parts);
  assert.equal(academic.hidden, false);
  const text = all(link).map(node => node.textContent).join(' | ');
  assert.ok(text.includes('학급의 학년도·학기(1학기/2학기)는 우리 반 → 학생 명단·로그인에서 따로 정합니다.'), text);
  assert.ok(text.includes('여기에 학기 날짜를 넣어도 저절로 바뀌지 않습니다.'), text);
  const open = all(link).find(node => node.tagName === 'BUTTON');
  assert.equal(open.textContent, '학생 명단·로그인 열기');
  await open.onclick();
  assert.deepEqual(rendered, ['classes']);
  parts.input('schedule_kind').value = 'timetable';
  parts.input('schedule_kind').onchange();
  assert.equal(academic.hidden, true);
  // The note adds no input, no h3 and none of the guarded class names.
  assert.equal(all(link).filter(node => ['INPUT', 'SELECT', 'TEXTAREA', 'H3'].includes(node.tagName)).length, 0);
  assert.ok(all(link).every(node => node.className !== 'schedule-fields' && node.className !== 'schedule-all-classes'));
});

test('MENU-M12 classroom PC: no term note and no button', async () => {
  const h = await openCalendar({ role: 'teacher', calendar: true, classes: holidayRooms });
  assert.equal(termLinkOf(h), undefined);
  assert.equal(all(nodes(h, 'schedule-editor')[0]).some(node => node.tagName === 'BUTTON' && node.textContent === '학생 명단·로그인 열기'), false);
  assert.equal(all(nodes(h, 'schedule-editor')[0]).some(node => String(node.textContent).includes('학기 날짜를 넣어도')), false);
});
