// X5a: teacher "함께 탐구실" module (mount/unmount in the teacher app) and the ?view=inquiry address handling.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { chromium } = require('playwright');
const browserOptions = require('./browser_launch_options');

const root = path.resolve(__dirname, '..');
const inquirySource = fs.readFileSync(path.join(root, '교사용_프로그램', 'inquiry.js'), 'utf8');
const essaySource = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay.js'), 'utf8');
// dashboard(parent) (the '오늘' screen) lives in essay-dashboard.js, loaded right after essay.js (plan 5-3).
const dashboardSource = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-dashboard.js'), 'utf8');
// weeklyCalendarView(parent) (the weekly calendar screen) lives in essay-weekly-calendar.js, loaded after essay.js (plan 5-3).
const weeklyCalendarSource = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-weekly-calendar.js'), 'utf8');
// problemView(parent) (the teacher's problem authoring screen) lives in essay-problem.js, loaded after essay.js (plan 5-3).
const problemScreenSource = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-problem.js'), 'utf8');
// openAIAuthoringModal(...) (the AI authoring dialog) lives in essay-ai-authoring.js, loaded after essay.js (plan 5-3).
const aiAuthoringScreenSource = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-ai-authoring.js'), 'utf8');
// studentAnswer(parent, id, options) (the student's answer screen) lives in essay-student-answer.js, loaded after essay.js (plan 5-3).
const studentAnswerScreenSource = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-student-answer.js'), 'utf8');
// studentHome(parent) (the student's home screen) lives in essay-student-home.js, loaded after essay.js (plan 5-3).
const studentHomeScreenSource = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-student-home.js'), 'utf8');
// studentCoursesView(parent) (the student's courses screen) lives in essay-student-courses.js, loaded after essay.js (plan 5-3).
const studentCoursesScreenSource = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-student-courses.js'), 'utf8');

test('inquiry.js has no auto start, own login, class select or fixed colors', () => {
  assert.doesNotMatch(inquirySource, /DOMContentLoaded/);
  assert.doesNotMatch(inquirySource, /loginForm|authSection|classSelect|api\/essay\/login/);
  assert.doesNotMatch(inquirySource, /#[0-9a-fA-F]{3,8}\b|\brgba?\(/);
  assert.doesNotMatch(inquirySource.replace(/\/\/.*$/gm, ''), /\b(window\.)?(confirm|alert|prompt)\(/);
  assert.match(inquirySource, /window\.ThinkGrowInquiryTeacher = \{ mount, unmount \}/);
});

test('every id in the template carries the inq- prefix', () => {
  const template = inquirySource.slice(inquirySource.indexOf('const TEMPLATE = `'), inquirySource.indexOf('// Mount / unmount'));
  const ids = [...template.matchAll(/\bid="([^"]+)"/g)].map(match => match[1]);
  assert.ok(ids.length > 50);
  for (const id of ids) assert.match(id, /^inq-/, id);
  for (const match of template.matchAll(/\b(?:for|aria-labelledby)="([^"]+)"/g)) assert.match(match[1], /^inq-/, match[1]);
});

test('essay.js: team menu entry is a utility, student menu keeps the page link', () => {
  const teacher = essaySource.slice(essaySource.indexOf('function teacherNavGroups'), essaySource.indexOf('const TEACHER_NAV_LAYOUT'));
  assert.match(teacher, /\{utility:'inquiry', label:'함께 탐구실'/);
  assert.doesNotMatch(teacher, /href:'inquiry\.html'/);
  const student = essaySource.slice(essaySource.indexOf('function studentNavGroups'));
  assert.match(student, /href:'inquiry\.html'/);
  assert.match(essaySource, /prepare:\[[^\]]*'u:inquiry'/);
  assert.doesNotMatch(essaySource + dashboardSource + weeklyCalendarSource + problemScreenSource + aiAuthoringScreenSource + studentAnswerScreenSource + studentHomeScreenSource + studentCoursesScreenSource, /live:\[[^\]]*'u:inquiry'/);
});

function loadParser(location) {
  const start = essaySource.indexOf('const TEACHER_URL_VIEWS');
  const end = essaySource.indexOf('// 교사 로그인 뒤 첫 화면을 고를 때');
  const context = { URLSearchParams, window: { ThinkGrowInquiryTeacher: {} }, Object, Boolean };
  vm.createContext(context);
  vm.runInContext(essaySource.slice(start, end) + '\nthis.parse = parseTeacherViewParam;', context);
  return context.parse;
}

test('?view=inquiry parsing: allowed characters only, unknown views ignored', () => {
  const parse = loadParser();
  assert.deepEqual({ ...parse('?view=inquiry') }, { view: 'inquiry', activityId: '', rest: '' });
  assert.equal(parse('?view=inquiry&activity_id=ab_C-9').activityId, 'ab_C-9');
  assert.equal(parse('?view=inquiry&activity_id=a%20b').activityId, '');
  assert.equal(parse('?view=inquiry&activity_id=../x').activityId, '');
  assert.equal(parse('?view=inquiry&activity_id=a"><script>').activityId, '');
  assert.equal(parse('?view=unknown'), null);
  assert.equal(parse('?view=__proto__'), null);
  assert.equal(parse('?view=constructor'), null);
  assert.equal(parse(''), null);
  assert.equal(parse('?activity_id=abc'), null);
  assert.equal(parse('?view=inquiry&keep=1&activity_id=z').rest, '?keep=1');
});

test('mount draws only inside root, unmount clears the poll timer and listener', async () => {
  const browser = await chromium.launch(browserOptions);
  try {
    const page = await browser.newPage();
    await page.setContent('<body><div id="outside"></div><div id="root"></div></body>');
    await page.evaluate(() => {
      window.__calls = [];
      window.__intervals = new Set();
      const set = window.setInterval.bind(window), clear = window.clearInterval.bind(window);
      window.setInterval = (fn, ms) => { const id = set(fn, ms); window.__intervals.add(id); return id; };
      window.clearInterval = id => { window.__intervals.delete(id); clear(id); };
      const added = [], removed = [];
      const add = window.addEventListener.bind(window), remove = window.removeEventListener.bind(window);
      window.addEventListener = (type, fn, o) => { if (type === 'keydown') added.push(fn); add(type, fn, o); };
      window.removeEventListener = (type, fn, o) => { if (type === 'keydown') removed.push(fn); remove(type, fn, o); };
      window.__keys = { added, removed };
      window.appConfirm = async () => true;
      window.classId = 'c1';
      const activity = { id: 'act1', class_id: 'c1', class_name: '1반', title: '<b>제목</b>', learning_goal: '목표', status: 'waiting',
        expected_duration: 40, group_count: 0, member_count: 0, entry_code: 'ABC123', stages: ['a', 'b'], current_stage_index: 0 };
      window.fetch = async url => {
        window.__calls.push(String(url));
        const body = String(url).startsWith('/api/inquiry/classes') ? [{ id: 'c1', name: '1반', student_count: 3 }]
          : String(url).startsWith('/api/inquiry/available-resources') ? { quizzes: [], games: [] }
          : String(url).startsWith('/api/inquiry/activities') ? [activity]
          : String(url).startsWith('/api/inquiry/summary') ? { activity, groups: [], exit_tickets: [], student_count: 3 } : {};
        return { ok: true, status: 200, json: async () => body };
      };
    });
    await page.addScriptTag({ content: inquirySource });
    await page.evaluate(() => window.ThinkGrowInquiryTeacher.mount(document.getElementById('root'), { activityId: 'act1' }));
    const state = await page.evaluate(() => ({
      outside: document.getElementById('outside').children.length,
      rootIds: [...document.querySelectorAll('#root [id]')].filter(e => !e.id.startsWith('inq-')).map(e => e.id),
      strayInq: [...document.querySelectorAll('[id^="inq-"]')].filter(e => !document.getElementById('root').contains(e)).length,
      workspaceVisible: !document.querySelector('#inq-workspaceSection').hidden,
      title: document.querySelector('#inq-activeActivityTitle').textContent,
      timers: window.__intervals.size,
      keydownAdded: window.__keys.added.length,
    }));
    assert.equal(state.outside, 0);
    assert.deepEqual(state.rootIds, []);
    assert.equal(state.strayInq, 0);
    assert.equal(state.workspaceVisible, true);
    assert.equal(state.title, '<b>제목</b>', 'user text stays text');
    assert.equal(state.timers, 1);
    assert.equal(state.keydownAdded, 1);
    const after = await page.evaluate(() => {
      const before = window.__calls.length;
      window.ThinkGrowInquiryTeacher.unmount();
      return { timers: window.__intervals.size, removed: window.__keys.removed.length, before };
    });
    assert.equal(after.timers, 0);
    assert.equal(after.removed, 1);
    await page.waitForTimeout(100);
    const later = await page.evaluate(() => window.__calls.length);
    assert.equal(later, after.before, 'no request after unmount');
  } finally {
    await browser.close();
  }
});
