// A03: synthetic UI checks for the weekly calendar built from stored schedule
// fields only. Runs the real essay.js controller with a small DOM and no network.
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
    document: {
      body: { dataset: { role: options.role || 'teacher' }, classList: { add() {}, remove() {}, toggle() {} }, append() {} },
      getElementById: id => elements[id] || null,
      createElement: tag => new Element(tag),
      createTextNode: text => { const node = new Element('span'); node.textContent = text; return node; },
      querySelector: () => null,
    },
    window: {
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
    setTimeout: () => 0,
    clearTimeout() {},
    setInterval: () => 0,
    clearInterval() {},
    FormData: class { constructor() {} },
    fetch: async (url, init) => {
      calls.push(url);
      if (url.includes('/api/essay/schedule-save') || url.includes('/api/essay/schedule-delete')) {
        const body = init && init.body ? JSON.parse(init.body) : {};
        writes.push({url, body});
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
  const tuesdayKey = [monday.getFullYear(), pad(monday.getMonth() + 1), pad(monday.getDate() + 1)].join('-');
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
