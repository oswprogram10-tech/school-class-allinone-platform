'use strict';
// MENU-M13: notifications.js shows 'use the login address' only to teachers. Fake-DOM VM, no browser, no server.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(root, 'cloud', 'site', 'notifications.js'), 'utf8');
const html = fs.readFileSync(path.join(root, 'cloud', 'site', 'notifications.html'), 'utf8');
const essay = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay.js'), 'utf8');
// dashboard(parent) (the '오늘' screen) lives in essay-dashboard.js, loaded right after essay.js (plan 5-3).
const dashboard = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-dashboard.js'), 'utf8');
// weeklyCalendarView(parent) (the weekly calendar screen) lives in essay-weekly-calendar.js, loaded after essay.js (plan 5-3).
const weeklyCalendar = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-weekly-calendar.js'), 'utf8');
// problemView(parent) (the teacher's problem authoring screen) lives in essay-problem.js, loaded after essay.js (plan 5-3).
const problemScreen = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-problem.js'), 'utf8');
// openAIAuthoringModal(...) (the AI authoring dialog) lives in essay-ai-authoring.js, loaded after essay.js (plan 5-3).
const aiAuthoringScreen = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-ai-authoring.js'), 'utf8');
// studentAnswer(parent, id, options) (the student's answer screen) lives in essay-student-answer.js, loaded after essay.js (plan 5-3).
const studentAnswerScreen = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-student-answer.js'), 'utf8');
// studentHome(parent) (the student's home screen) lives in essay-student-home.js, loaded after essay.js (plan 5-3).
const studentHomeScreen = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-student-home.js'), 'utf8');
// studentCoursesView(parent) (the student's courses screen) lives in essay-student-courses.js, loaded after essay.js (plan 5-3).
const studentCoursesScreen = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-student-courses.js'), 'utf8');
const tick = () => new Promise(resolve => setImmediate(resolve));
const IDS = ['notice', 'push-state', 'email-state', 'push-toggle', 'request-code', 'email-consent', 'use-account-email',
  'account-email-help', 'email', 'change-email', 'email-disable', 'code-row', 'code', 'verify-code'];

function makeHarness(settings) {
  const nodes = {};
  IDS.forEach(id => {
    nodes[id] = { id, hidden: false, disabled: false, value: '', checked: false, textContent: '', placeholder: '',
      listeners: {}, classList: { toggle() {} }, addEventListener(type, fn) { this.listeners[type] = fn; }, focus() {} };
  });
  nodes['use-account-email'].hidden = true;
  nodes['account-email-help'].hidden = true;
  const calls = [];
  let reply = { ok: true, status: 200, body: settings };
  const context = vm.createContext({
    document: { getElementById: id => nodes[id] },
    navigator: {}, window: {}, console,
    fetch: async (url, options = {}) => {
      calls.push({ url, method: options.method, body: options.body ? JSON.parse(options.body) : undefined });
      const current = options.method === 'POST' ? reply : { ok: true, body: settings };
      return { ok: current.ok !== false, json: async () => current.body };
    },
  });
  vm.runInContext(source, context);
  return { nodes, calls, setReply: value => { reply = value; } };
}

const base = { role: 'teacher', push_available: false, push_subscription_count: 0, email_consent: false,
  email_digest_enabled: false, email_verified: false, email_masked: '', email_available: true, email_batch_time: '6pm' };

test('1. teacher with mail set up and no verified address sees the button, disabled until consent', async () => {
  const h = makeHarness({ ...base });
  await tick(); await tick();
  const button = h.nodes['use-account-email'];
  assert.equal(button.hidden, false);
  assert.equal(h.nodes['account-email-help'].hidden, false);
  assert.equal(button.disabled, true);
  h.nodes['email-consent'].checked = true;
  await h.nodes['email-consent'].listeners.change();
  assert.equal(button.disabled, false);
});

test('2. students, guardians, unavailable mail and verified addresses hide it; change-email shows it', async () => {
  for (const patch of [{ role: 'student' }, { role: 'guardian' }, { email_available: false },
    { email_verified: true, email_consent: true, email_digest_enabled: true, email_masked: 'a•••@b.co' }]) {
    const h = makeHarness({ ...base, ...patch });
    await tick(); await tick();
    assert.equal(h.nodes['use-account-email'].hidden, true, JSON.stringify(patch));
    assert.equal(h.nodes['account-email-help'].hidden, true, JSON.stringify(patch));
  }
  const h = makeHarness({ ...base, email_verified: true, email_consent: true, email_digest_enabled: true, email_masked: 'a•••@b.co' });
  await tick(); await tick();
  h.nodes['change-email'].listeners.click();
  assert.equal(h.nodes['use-account-email'].hidden, false);
  assert.equal(h.nodes['use-account-email'].disabled, false);
});

test('3. click posts consent and digest only; success renders verified, 409 shows the server sentence', async () => {
  const h = makeHarness({ ...base });
  await tick(); await tick();
  h.nodes['email-consent'].checked = true;
  await h.nodes['email-consent'].listeners.change();
  h.setReply({ ok: true, body: { ...base, email_verified: true, email_consent: true, email_digest_enabled: true, email_masked: 't•••@e.com' } });
  await h.nodes['use-account-email'].listeners.click();
  const post = h.calls.find(call => call.method === 'POST');
  assert.equal(post.url, '/api/essay/notifications/email-use-account');
  assert.deepEqual(post.body, { email_consent: true, email_digest_enabled: true });
  assert.match(h.nodes['email-state'].textContent, /t•••@e\.com/);
  assert.equal(h.nodes['notice'].textContent, '로그인 주소로 요약 이메일을 받습니다.');
  assert.equal(h.nodes['use-account-email'].hidden, true);

  const h2 = makeHarness({ ...base });
  await tick(); await tick();
  h2.nodes['email-consent'].checked = true;
  await h2.nodes['email-consent'].listeners.change();
  h2.setReply({ ok: false, status: 409, body: { error: '로그인 주소 인증을 먼저 마쳐 주세요.' } });
  await h2.nodes['use-account-email'].listeners.click();
  assert.equal(h2.nodes['notice'].textContent, '로그인 주소 인증을 먼저 마쳐 주세요.');
  assert.equal(h2.nodes['use-account-email'].disabled, false);
});

test('4. html keeps the old ids and hides the new elements by default; account screen copy updated', () => {
  assert.match(html, /id="use-account-email"[^>]*hidden/);
  assert.match(html, /id="account-email-help"[^>]*hidden/);
  ['request-code', 'email', 'email-consent', 'verify-code', 'change-email', 'email-disable'].forEach(id => assert.ok(html.includes(`id="${id}"`), id));
  assert.ok(essay.includes("'로그인 주소로 받기'를 눌러 인증번호 없이 요약 이메일을 켤 수 있습니다."));
  assert.ok(!(essay + dashboard + weeklyCalendar + problemScreen + aiAuthoringScreen + studentAnswerScreen + studentHomeScreen + studentCoursesScreen).includes('같은 주소여도 한 번씩 필요합니다'));
});
