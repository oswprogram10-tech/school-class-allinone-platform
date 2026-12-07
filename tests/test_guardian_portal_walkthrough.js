'use strict';
// Guardian portal walkthrough (plan 5-4-0): pins what cloud/site/guardian.js shows and sends, so the file can be split
// later without changing a single assertion here. Only what is visible on the page (element records, texts, hashes)
// and what is sent to the server (the recorded requests) is checked: no function names, file names or globals.
// The page runs in a real browser against the local synthetic server in z7_guardian_site.js (state.answer hook);
// all names, addresses and dates are made up, the browser clock is frozen at 2026-10-14 10:30 KST (a Wednesday), and
// nothing may leave 127.0.0.1.
//
// The "records" (screen snapshots) are compared with tests/fixtures/guardian_portal_walkthrough.json. To (re)create
// that file run the WHOLE file once with GUARDIAN_WALKTHROUGH_WRITE=1; a normal run only reads and compares, and a
// missing file or a missing key fails.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');
const site = require('./z7_guardian_site');
const browserOptions = require('./browser_launch_options');

const FIXTURE = path.join(__dirname, 'fixtures', 'guardian_portal_walkthrough.json');
const WRITE = process.env.GUARDIAN_WALKTHROUGH_WRITE === '1';
const CLOCK_START = '2026-10-14T10:29:00+09:00';
const CLOCK_FIXED = '2026-10-14T10:30:00+09:00';

// ---------------------------------------------------------------- reference records

function loadFixture() {
  return fs.existsSync(FIXTURE) ? JSON.parse(fs.readFileSync(FIXTURE, 'utf8')) : null;
}
function writeFixture(data) {
  const body = Object.keys(data).sort().map(key => `  ${JSON.stringify(key)}: [\n${data[key].map(entry => '    ' + JSON.stringify(entry)).join(',\n')}\n  ]`).join(',\n');
  fs.mkdirSync(path.dirname(FIXTURE), { recursive: true });
  fs.writeFileSync(FIXTURE, `{\n${body}\n}\n`);
}
if (WRITE) writeFixture({});

function expectRecord(name, actual) {
  assert.ok(Array.isArray(actual) && actual.length > 0, `${name}: the target element exists and has content`);
  if (WRITE) {
    const current = loadFixture() || {};
    current[name] = actual;
    writeFixture(current);
    return;
  }
  const fixture = loadFixture();
  assert.ok(fixture, 'reference file tests/fixtures/guardian_portal_walkthrough.json is missing (create it with GUARDIAN_WALKTHROUGH_WRITE=1)');
  assert.ok(name in fixture, `reference record "${name}" is missing from the reference file`);
  assert.deepEqual(actual, fixture[name], `screen record "${name}" differs from the reference`);
}

// record = every element under (and including) the target, in document order:
// [tag, class, own text, {hidden, disabled, type, href, aria-*, role, data-*, id, value, checked, open}]
const snapshot = (page, selector) => page.evaluate(sel => {
  const root = document.querySelector(sel);
  if (!root) return null;
  const FORM = new Set(['INPUT', 'SELECT', 'TEXTAREA']);
  return [root, ...root.querySelectorAll('*')].map(el => {
    const attrs = {};
    for (const name of el.getAttributeNames().sort()) {
      if (name === 'id' || name === 'type' || name === 'href' || name === 'role' || name.startsWith('aria-') || name.startsWith('data-')) attrs[name] = el.getAttribute(name);
    }
    if (el.hidden === true) attrs.hidden = true;
    if (el.disabled === true) attrs.disabled = true;
    if (el.open === true) attrs.open = true;
    if (FORM.has(el.tagName)) {
      if (el.value) attrs.value = el.value;
      if (el.checked) attrs.checked = true;
    }
    const sorted = {};
    for (const key of Object.keys(attrs).sort()) sorted[key] = attrs[key];
    const text = [...el.childNodes].filter(item => item.nodeType === 3).map(item => item.textContent).join('').trim();
    return [el.tagName.toLowerCase(), el.getAttribute('class') || '', text, sorted];
  });
}, selector);

// ---------------------------------------------------------------- synthetic server answers

const clone = value => JSON.parse(JSON.stringify(value));
const NOTICE_TEXT = '읽음만으로 동의가 되지 않습니다. 앱 회신은 학교의 공식 출처를 대체하지 않으며 법적 전자서명이나 공식 동의로 인정되지 않습니다.';
const CHOICES = {
  consent: [{ value: 'acknowledge', label: '확인' }, { value: 'agree', label: '동의' }, { value: 'disagree', label: '미동의' }],
  notice: [{ value: 'acknowledge', label: '확인' }],
};
const CHOICE_LABEL = { acknowledge: '확인', agree: '동의', disagree: '미동의' };
const VERSION_CHANGED = '가정통신문이 수정되었거나 발행 취소되었습니다. 새 내용을 확인한 뒤 다시 시도해 주세요.';

function notice(id, title, kind, published, extra = {}) {
  return { id, title, content: title + ' 내용입니다. 자세한 일정은 아래를 확인해 주세요.', kind, version: 1, status: 'published', published_at: published, read_at: null, reply: null, choices: CHOICES[kind], notice: NOTICE_TEXT, ...extra };
}

function dataA() {
  return {
    home: {
      guardian: { name: '보호자', email: 'parent@example.test' },
      links: [
        { id: 'L1', class_id: 'C1', student_id: 'S1', class_name: '3학년 1반', student_name: '김하나', status: 'active',
          reports: [
            { id: 'R1', week_start: '2026-10-05', week_end: '2026-10-11', summary: '이번 주에는 분수 단원을 차근차근 익혔어요.', created_at: '2026-10-12T01:00:00.000Z',
              records: [{ title: '분수 덧셈 연습', subject: '수학', content: '분모가 같은 분수의 덧셈을 풀었어요.' }, { title: '독서 감상', content: '읽은 책의 줄거리를 말했어요.' }] },
            { id: 'R0', week_start: '2026-09-21', week_end: '2026-09-27', summary: '모둠 활동에 적극적으로 참여했어요.', created_at: '2026-09-28T01:00:00.000Z', records: [] },
          ],
          wellbeing_summaries: [{ id: 'W1', period_start: '2026-09-28', period_end: '2026-10-04', summary: '친구들과 즐겁게 지냈어요.', created_at: '2026-10-05T01:00:00.000Z' }] },
        { id: 'L2', class_id: 'C2', student_id: 'S2', class_name: '5학년 2반', student_name: '김둘', status: 'pending', reports: [] },
      ],
    },
    inbox: {
      guardian: { name: '보호자', email: 'parent@example.test' },
      links: [{
        id: 'L1', class_id: 'C1', class_name: '3학년 1반', student_name: '김하나', link_revision: 1,
        messages: [
          { id: 'm1', sender_role: 'teacher', body: '이번 주 수업 태도가 참 좋았습니다.', created_at: '2026-10-13T05:00:00.000Z', teacher_read_at: '2026-10-13T05:00:00.000Z', guardian_read_at: '2026-10-13T06:00:00.000Z', translations: {} },
          { id: 'm2', sender_role: 'guardian', body: '감사합니다. 집에서도 칭찬해 줄게요.', created_at: '2026-10-13T07:00:00.000Z', teacher_read_at: null, guardian_read_at: '2026-10-13T07:00:00.000Z', translations: {} },
          { id: 'm3', sender_role: 'teacher', body: '내일 체육복을 꼭 챙겨 주세요.', created_at: '2026-10-14T00:30:00.000Z', teacher_read_at: '2026-10-14T00:30:00.000Z', guardian_read_at: null,
            translations: { en: { language: 'en', text: 'Please bring the gym clothes tomorrow.', saved_at: '2026-10-14T00:31:00.000Z', edited: false } } },
        ],
        notices: [
          notice('N1', '가을 현장체험학습 참가 동의 안내', 'consent', '2026-10-14T00:00:00.000Z'),
          notice('N2', '독감 예방 접종 안내', 'notice', '2026-10-13T00:00:00.000Z', { read_at: '2026-10-13T03:00:00.000Z' }),
          notice('N5', '급식 식단 변경 안내', 'notice', '2026-10-12T00:00:00.000Z'),
          notice('N3', '학부모 상담 주간 안내', 'consent', '2026-10-10T00:00:00.000Z', { version: 2, read_at: '2026-10-10T03:00:00.000Z',
            reply: { choice: 'agree', choice_label: '동의', message: '목요일 오후가 좋습니다.', created_at: '2026-10-10T04:00:00.000Z', updated_at: '2026-10-10T04:00:00.000Z' } }),
          notice('N4', '학교 행사 일정 안내', 'notice', '2026-10-08T00:00:00.000Z', { read_at: '2026-10-08T03:00:00.000Z',
            reply: { choice: 'acknowledge', choice_label: '확인', message: '', created_at: '2026-10-08T04:00:00.000Z', updated_at: '2026-10-08T04:00:00.000Z' } }),
        ],
      }],
      notice: '메시지와 가정통신문은 교사가 승인한 연결에서만 보이며, 연결이 해제되면 즉시 보이지 않습니다. 앱 회신은 학교의 공식 출처나 법적 동의를 대체하지 않습니다.',
    },
  };
}

function dataB() {
  return {
    home: {
      guardian: { name: '다른보호자', email: 'second@example.test' },
      links: [{ id: 'L9', class_id: 'C9', student_id: 'S9', class_name: '4학년 4반', student_name: '최셋째', status: 'active', reports: [], wellbeing_summaries: [] }],
    },
    inbox: {
      guardian: { name: '다른보호자', email: 'second@example.test' },
      links: [{
        id: 'L9', class_id: 'C9', class_name: '4학년 4반', student_name: '최셋째', link_revision: 1,
        messages: [{ id: 'b1', sender_role: 'teacher', body: '다른 가정에 보내는 안내 메시지입니다.', created_at: '2026-10-14T00:10:00.000Z', teacher_read_at: null, guardian_read_at: null, translations: {} }],
        notices: [notice('B1', '4학년 4반 학급 안내', 'notice', '2026-10-14T00:00:00.000Z')],
      }],
      notice: '',
    },
  };
}

const ATTENDANCE = [
  { date: '2026-10-01', status: 'present', status_label: '출석' }, { date: '2026-10-02', status: 'absent', status_label: '결석' },
  { date: '2026-10-05', status: 'late', status_label: '지각' }, { date: '2026-10-06', status: 'present', status_label: '출석' },
  { date: '2026-10-07', status: 'early_leave', status_label: '조퇴' }, { date: '2026-10-08', status: 'present', status_label: '출석' },
];
const DISCLAIMER = '이 출결 기록은 교사가 직접 입력한 내부 참고 자료이며 학교의 공식 출결 기록이 아닙니다. 로그인·과제 제출·게임 참여 기록으로 출결을 자동 추정하지 않습니다.';
const CLASS_NOTES = {
  announcements: [
    { id: 'a1', title: '내일 준비물 안내', body: '체육복과 물병을 챙겨 주세요.\n비가 오면 교실 수업으로 바뀝니다.', published_at: '2026-10-13T00:00:00.000Z' },
    { id: 'a2', title: '현장체험학습 일정', body: '다음 주 금요일입니다.', published_at: '2026-10-10T00:00:00.000Z' },
  ],
  tasks: [
    { id: 't1', title: '독서록 쓰기', description: '읽은 책 한 권의 줄거리를 세 줄로 적어 옵니다.', due_at: '2026-10-16T00:00:00.000Z', student_state: '해야 함' },
    { id: 't2', title: '수학 익힘책 24쪽', description: '', due_at: '2026-10-13T00:00:00.000Z', student_state: '완료' },
  ],
};
const ABSENCE_NOTICES = [
  { id: 'n1', kind: 'absent', kind_label: '결석', date: '2026-10-15', time: null, note: '가족 행사', status: 'submitted', status_label: '보냄', revision: 1, created_at: '2026-10-13T01:00:00.000Z', can_cancel: true },
  { id: 'n2', kind: 'late', kind_label: '지각', date: '2026-10-13', time: '09:20', note: '', status: 'acknowledged', status_label: '선생님 확인', revision: 2, created_at: '2026-10-12T01:00:00.000Z', can_cancel: true },
  { id: 'n3', kind: 'early_leave', kind_label: '조퇴', date: '2026-10-11', time: '13:00', note: '', status: 'applied', status_label: '출결 반영됨', revision: 3, created_at: '2026-10-10T01:00:00.000Z', can_cancel: false },
];

// logged-in state, per-user data, and the answers; every answer is a fresh copy so the page cannot change fixtures
function makeFixture({ loggedIn }) {
  const fx = { loggedIn, user: 'A', data: { A: dataA(), B: dataB() }, conflict: null };
  const unauthorized = [401, { error: '보호자 로그인이 필요합니다.', code: 'AUTH_REQUIRED' }];
  const mine = () => fx.data[fx.user];
  const findNotice = id => mine().inbox.links[0].notices.find(item => item.id === id);
  fx.answer = (name, method, query, body) => {
    if (name === 'login' && method === 'POST') {
      if (body.password === 'wrong-password-0000') return [401, { error: '이메일 또는 비밀번호를 확인해 주세요.', code: 'INVALID_CREDENTIALS' }];
      if (body.email === 'unverified@example.test') return [403, { error: '보호자 이메일 인증을 먼저 완료해 주세요.', code: 'EMAIL_VERIFICATION_REQUIRED' }];
      fx.loggedIn = true;
      fx.user = body.email === 'second@example.test' ? 'B' : 'A';
      return [200, { id: 'g-' + fx.user, role: 'guardian', name: '보호자', login: body.email }];
    }
    if (name === 'logout' && method === 'POST') { fx.loggedIn = false; return [200, {}]; }
    if (name === 'register' && method === 'POST') {
      if (body.email === 'exists@example.test') return [409, { error: '이미 등록된 이메일입니다.', code: 'ACCOUNT_EXISTS' }];
      return [201, { status: 'pending_email_verification', verification_email_sent: true, message: '인증 메일을 보냈습니다. 이메일 인증을 마친 뒤 보호자 화면에서 로그인해 주세요. 교사 승인 후 자녀 기록을 볼 수 있습니다.' }];
    }
    if (name === 'password-reset' && method === 'POST') {
      if (body.email === 'limit@example.test') return [429, { error: '요청이 너무 많습니다. 잠시 뒤 다시 시도해 주세요.', code: 'RATE_LIMITED' }];
      return [200, { status: 'accepted', message: '해당 계정이 있으면 비밀번호 재설정 안내를 보냈습니다.' }];
    }
    if (!fx.loggedIn) return unauthorized;
    if (name === 'home') return [200, clone(mine().home)];
    if (name === 'inbox') return [200, clone(mine().inbox)];
    if (name === 'attendance') {
      const month = query.get('month');
      const days = month === '2026-10' ? ATTENDANCE : [];
      const counts = { absent: 0, late: 0, early_leave: 0, present: 0 };
      days.forEach(day => { counts[day.status] += 1; });
      return [200, { month, days, counts, disclaimer: DISCLAIMER }];
    }
    if (name === 'class-notes') return [200, clone(CLASS_NOTES)];
    if (name === 'absence-notices') return [200, { notices: clone(ABSENCE_NOTICES) }];
    if (name === 'accept-invite' && method === 'POST') {
      if (body.invite_code === 'BAD-CODE-0000') return [400, { error: '초대 코드가 만료되었거나 현재 이메일과 일치하지 않습니다.', code: 'INVITE_INVALID' }];
      return [200, { status: 'pending_teacher_approval', message: '자녀 연결을 요청했습니다. 담당 교사의 승인을 기다려 주세요.' }];
    }
    const link = mine().inbox && mine().inbox.links[0];
    if (name === 'inbox-read' && method === 'POST') {
      let marked = 0;
      for (const message of link.messages) if (message.sender_role === 'teacher' && !message.guardian_read_at) { message.guardian_read_at = '2026-10-14T01:30:00.000Z'; marked += 1; }
      return [200, { status: 'read', marked }];
    }
    if (name === 'message-reply' && method === 'POST') {
      link.messages.push({ id: 'm' + (link.messages.length + 1), sender_role: 'guardian', body: body.body, created_at: '2026-10-14T01:30:00.000Z', teacher_read_at: null, guardian_read_at: '2026-10-14T01:30:00.000Z', translations: {} });
      return [200, { status: 'sent', message: { id: 'mx', sender_role: 'guardian', body: body.body } }];
    }
    if ((name === 'notice-read' || name === 'notice-reply') && method === 'POST') {
      const target = findNotice(body.notice_id);
      if (fx.conflict === name) {
        // the teacher edited the notice meanwhile: next version, new text, old reply gone
        fx.conflict = null;
        Object.assign(target, { version: target.version + 1, content: '수정된 안내 내용입니다.', reply: null, read_at: null });
        return [409, { error: VERSION_CHANGED, code: 'NOTICE_VERSION_CHANGED' }];
      }
      if (name === 'notice-read') {
        target.read_at = '2026-10-14T01:30:00.000Z';
        return [200, { status: 'read', notice_id: target.id, version: target.version }];
      }
      target.reply = { choice: body.choice, choice_label: CHOICE_LABEL[body.choice], message: body.message, created_at: '2026-10-14T01:30:00.000Z', updated_at: '2026-10-14T01:30:00.000Z' };
      return [200, { status: 'replied', notice_id: target.id, version: target.version, choice: body.choice, choice_label: CHOICE_LABEL[body.choice], updated_at: '2026-10-14T01:30:00.000Z' }];
    }
    return undefined;
  };
  return fx;
}

// ---------------------------------------------------------------- browser harness

async function until(check, label, timeout = 15000) {
  const end = Date.now() + timeout;
  for (;;) {
    const value = await check();
    if (value) return value;
    if (Date.now() > end) throw new Error('timed out waiting for: ' + label);
    await new Promise(resolve => setTimeout(resolve, 25));
  }
}

// ready: 'portal' waits until home and inbox are drawn, 'auth' until the failed first home call is back
async function withWalkthrough(fn, { width = 1280, url = '/guardian.html', loggedIn = true, ready = loggedIn ? 'portal' : 'auth' } = {}) {
  const fx = makeFixture({ loggedIn });
  const server = await site.start({ ...site.syntheticState(), requests: [], answer: fx.answer });
  const browser = await chromium.launch(browserOptions);
  try {
    const context = await browser.newContext({ viewport: { width, height: 900 }, locale: 'ko-KR', timezoneId: 'Asia/Seoul', reducedMotion: 'reduce' });
    await context.addInitScript(() => {
      try { localStorage.setItem('thinkgrow-theme', 'light'); } catch (error) { /* optional */ }
      try { sessionStorage.setItem('gp-cover-seen', '1'); } catch (error) { /* optional */ }
    });
    // frozen clock: Date.now() stays at 2026-10-14 10:30 KST and page timers (toast, focus delay) only run on clock.runFor
    await context.clock.install({ time: CLOCK_START });
    await context.clock.pauseAt(CLOCK_FIXED);
    const page = await context.newPage();
    page.setDefaultTimeout(15000);
    const external = [], errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('request', request => {
      const target = request.url();
      if (!target.startsWith(server.base) && !target.startsWith('data:')) external.push(target);
    });
    await page.goto(server.base + url);
    if (ready === 'portal') {
      await until(() => names(server).includes('inbox'), 'the first inbox request');
      await page.locator('.gp-dots [data-guardian-tab="messages"] .gp-count').waitFor({ state: 'attached' });
    } else if (ready === 'auth') {
      await until(() => names(server).includes('home'), 'the first home request');
      await page.locator('#auth-panel').waitFor({ state: 'visible' });
    }
    await fn({ page, server, fx, clock: context.clock });
    assert.deepEqual(external, [], 'nothing left the local synthetic server');
    assert.deepEqual(errors, [], 'no page errors');
  } finally {
    await browser.close();
    await server.close();
  }
}

const names = server => server.state.requests.map(item => item.name);
const sent = (server, name) => server.state.requests.filter(item => item.name === name);
const toastIs = (page, text) => page.waitForFunction(expected => document.getElementById('portal-status').textContent === expected, text);
const statusIs = (page, text) => page.waitForFunction(expected => document.getElementById('auth-status').textContent === expected, text);
const toast = page => page.evaluate(() => document.getElementById('portal-status').textContent);
const hashOf = page => page.evaluate(() => location.hash);
const value = (page, selector) => page.locator(selector).inputValue();
const dot = (page, tab) => page.locator(`.gp-dots [data-guardian-tab="${tab}"]`);
const openSpread = page => page.evaluate(() => [...document.querySelectorAll('.gp-sec.is-open')].map(sec => sec.getAttribute('aria-label')));
const count = (page, tab) => page.locator(`.gp-dots [data-guardian-tab="${tab}"] .gp-count`).evaluateAll(list => list.map(item => item.textContent));
const panelOpen = page => page.evaluate(() => document.getElementById('gp-panel').open);
const blurFocus = page => page.evaluate(() => { if (document.activeElement) document.activeElement.blur(); });

async function login(page, email, password = 'correct-password-0000') {
  await page.locator('#login-form input[name=email]').fill(email);
  await page.locator('#login-form input[name=password]').fill(password);
  await page.locator('#login-form [type=submit]').click();
}
async function readyAfterLogin(page, server, total) {
  await until(() => names(server).length >= total, 'requests after login');
  await page.locator('.gp-dots [data-guardian-tab="messages"] .gp-count').waitFor({ state: 'attached' });
}
async function openRow(page, panelId, text) {
  await page.locator(`#${panelId} .gp-row`, { hasText: text }).click();
  await page.waitForFunction(() => document.getElementById('gp-panel').open);
  await page.locator('#gp-panel .gp-panel-body').waitFor();
}
async function closePanel(page) {
  await page.locator('#gp-panel .gp-close').click();
  await page.waitForFunction(() => !document.getElementById('gp-panel').open);
}

// ---------------------------------------------------------------- 1. before login

test('no session: the first home call is refused, the login screen stays, nothing else is requested; login and register tabs', async () => {
  await withWalkthrough(async ({ page, server }) => {
    assert.deepEqual(server.state.requests.map(item => [item.method, item.name]), [['GET', 'home']], 'a 401 on home stops the start: no inbox call');
    assert.equal(await page.locator('#auth-panel').isVisible(), true);
    assert.equal(await page.locator('#portal-content').isHidden(), true);
    assert.equal(await page.evaluate(() => document.body.classList.contains('gp-in-portal')), false);
    assert.equal(await page.locator('#auth-status').textContent(), '', 'a failed silent start shows no message');
    assert.equal(await hashOf(page), '#home');
    expectRecord('auth-login-tab', await snapshot(page, '#auth-panel'));
    await page.locator('.tab[data-mode=register]').click();
    await page.waitForFunction(() => !document.getElementById('register-form').hidden);
    assert.equal(await page.locator('#login-form').isHidden(), true);
    assert.equal(await page.locator('#auth-title').textContent(), '초대 코드로 가입');
    expectRecord('auth-register-tab', await snapshot(page, '#auth-panel'));
    await page.locator('.tab[data-mode=login]').click();
    await page.waitForFunction(() => !document.getElementById('login-form').hidden);
    assert.equal(names(server).length, 1, 'switching tabs sends nothing');
  }, { loggedIn: false });
});

// ---------------------------------------------------------------- 2. login

test('login: failure keeps the typed values and shows the server text; unverified e-mail has its own text; success loads home then inbox', async () => {
  await withWalkthrough(async ({ page, server }) => {
    await login(page, 'parent@example.test', 'wrong-password-0000');
    await statusIs(page, '이메일 또는 비밀번호를 확인해 주세요.');
    assert.equal(await value(page, '#login-form input[name=email]'), 'parent@example.test');
    assert.equal(await value(page, '#login-form input[name=password]'), 'wrong-password-0000', 'the password stays after a failure');
    assert.equal(await page.locator('#login-form [type=submit]').isDisabled(), false, 'the button is usable again');
    assert.deepEqual(server.state.requests.map(item => item.name), ['home', 'login'], 'a failed login is not followed by home or inbox');
    assert.deepEqual(server.state.requests[1].body, { email: 'parent@example.test', password: 'wrong-password-0000' });
    assert.equal(await page.locator('#portal-content').isHidden(), true);

    await login(page, 'unverified@example.test');
    await statusIs(page, '이메일 인증이 필요합니다. 인증 메일의 링크를 누른 뒤 다시 로그인해 주세요.');
    assert.equal(sent(server, 'login').length, 2);

    await login(page, 'parent@example.test');
    await readyAfterLogin(page, server, 6);
    assert.deepEqual(server.state.requests.slice(0, 3).map(item => item.name), ['home', 'login', 'login']);
    assert.deepEqual(server.state.requests.slice(3).map(item => [item.method, item.name, item.body]), [
      ['POST', 'login', { email: 'parent@example.test', password: 'correct-password-0000' }], ['GET', 'home', null], ['GET', 'inbox', null]]);
    assert.equal(await page.locator('#auth-panel').isHidden(), true);
    assert.equal(await page.locator('#portal-content').isVisible(), true);
    assert.equal(await page.locator('#auth-status').textContent(), '');
    assert.equal(await value(page, '#login-form input[name=password]'), '', 'the password field is cleared after a success');
    assert.equal(await page.evaluate(() => document.body.classList.contains('gp-in-portal')), true);
    assert.equal(await hashOf(page), '#home');
    assert.equal(await page.locator('#guardian-name').textContent(), '보호자');
  }, { loggedIn: false });
});

// ---------------------------------------------------------------- 3. register, password reset, invite code

test('register: ?invite= fills the sign-up form, the POST carries all four fields, success clears all but the invite code; an existing account goes to login', async () => {
  await withWalkthrough(async ({ page, server }) => {
    assert.equal(await page.locator('.tab[data-mode=register]').getAttribute('aria-selected'), 'true', 'a link with ?invite= opens the sign-up tab');
    assert.equal(await page.locator('#register-form').isVisible(), true);
    assert.equal(await value(page, '#register-form input[name=invite_code]'), 'INV-TEST-0001');
    assert.equal(await value(page, '#accept-invite-form input[name=invite_code]'), 'INV-TEST-0001', 'the connect form on 내 정보 is filled too');
    const form = '#register-form ';
    await page.locator(form + 'input[name=name]').fill('가입 테스트');
    await page.locator(form + 'input[name=email]').fill('new@example.test');
    await page.locator(form + 'input[name=password]').fill('long-password-0001');
    await page.locator(form + '[type=submit]').click();
    await statusIs(page, '인증 메일을 보냈습니다. 이메일 인증을 마친 뒤 보호자 화면에서 로그인해 주세요. 교사 승인 후 자녀 기록을 볼 수 있습니다. 인증 메일이 보이지 않으면 아래에서 다시 보내 주세요.');
    assert.deepEqual(sent(server, 'register').map(item => item.body), [{ name: '가입 테스트', invite_code: 'INV-TEST-0001', email: 'new@example.test', password: 'long-password-0001' }]);
    assert.deepEqual(await Promise.all(['name', 'email', 'password'].map(key => value(page, form + `input[name=${key}]`))), ['', '', '']);
    assert.equal(await value(page, form + 'input[name=invite_code]'), 'INV-TEST-0001', 'the invite code from the address is put back');
    assert.equal(await page.locator('#register-form').isVisible(), true, 'stays on the sign-up tab');

    // an e-mail that already has an account: back to login with an explanation, no "success" text
    await page.locator(form + 'input[name=name]').fill('가입 테스트');
    await page.locator(form + 'input[name=email]').fill('exists@example.test');
    await page.locator(form + 'input[name=password]').fill('long-password-0001');
    await page.locator(form + '[type=submit]').click();
    await statusIs(page, '이 이메일로 이미 계정이 있습니다. 로그인한 뒤 초대 코드를 연결하면 교사 승인 요청이 등록됩니다.');
    assert.equal(await page.locator('#login-form').isVisible(), true);
    assert.equal(await page.locator('#register-form').isHidden(), true);
    assert.equal(sent(server, 'register').length, 2);
    assert.deepEqual(names(server).filter(name => name !== 'register'), ['home'], 'no login or home call yet');

    // after login the guardian lands on 내 정보 with the code in the connect form; nothing is sent automatically
    await login(page, 'parent@example.test');
    await readyAfterLogin(page, server, 6);
    await page.waitForFunction(() => location.hash === '#me');
    assert.deepEqual(await openSpread(page), ['내 정보']);
    assert.equal(await value(page, '#accept-invite-form input[name=invite_code]'), 'INV-TEST-0001');
    assert.equal(sent(server, 'accept-invite').length, 0, 'the code is only filled in; the guardian presses the button');
  }, { url: '/guardian.html?invite=INV-TEST-0001', loggedIn: false });
});

test('connect an invite code: a refused code keeps the field and shows the reason; a good code is sent, the portal reloads and the answer is shown', async () => {
  await withWalkthrough(async ({ page, server }) => {
    await page.locator('.gp-dots [data-guardian-tab="me"]').click();
    await page.waitForFunction(() => location.hash === '#me');
    const field = '#accept-invite-form input[name=invite_code]';
    const before = names(server).length;
    await page.locator(field).fill('BAD-CODE-0000');
    await page.locator('#accept-invite-form [type=submit]').click();
    await toastIs(page, '초대 코드가 만료되었거나 현재 이메일과 일치하지 않습니다.');
    assert.deepEqual(server.state.requests.slice(before).map(item => [item.name, item.body]), [['accept-invite', { invite_code: 'BAD-CODE-0000' }]], 'a refusal does not reload the portal');
    assert.equal(await value(page, field), 'BAD-CODE-0000');

    await page.locator(field).fill('  GOOD-CODE-0001  ');
    await page.locator('#accept-invite-form [type=submit]').click();
    await toastIs(page, '자녀 연결을 요청했습니다. 담당 교사의 승인을 기다려 주세요.');
    assert.deepEqual(server.state.requests.slice(before + 1).map(item => [item.name, item.body]), [['accept-invite', { invite_code: 'GOOD-CODE-0001' }], ['home', null], ['inbox', null]], 'the code is trimmed; home and inbox are loaded again');
    assert.equal(await value(page, field), '', 'the field is emptied');
    assert.equal(await page.locator('#accept-invite-form [type=submit]').isDisabled(), false);
  });
});

test('password reset: needs an e-mail first (nothing sent), then sends only the e-mail and shows the server text or the refusal', async () => {
  await withWalkthrough(async ({ page, server }) => {
    await page.locator('#reset-password').click();
    await statusIs(page, '먼저 가입한 이메일을 입력해 주세요.');
    assert.deepEqual(names(server), ['home'], 'no request without an e-mail');
    await page.locator('#login-form input[name=email]').fill('limit@example.test');
    await page.locator('#reset-password').click();
    await statusIs(page, '요청이 너무 많습니다. 잠시 뒤 다시 시도해 주세요.');
    await page.locator('#login-form input[name=email]').fill('parent@example.test');
    await page.locator('#reset-password').click();
    await statusIs(page, '해당 계정이 있으면 비밀번호 재설정 안내를 보냈습니다.');
    assert.deepEqual(sent(server, 'password-reset').map(item => [item.method, item.body]), [['POST', { email: 'limit@example.test' }], ['POST', { email: 'parent@example.test' }]]);
    assert.equal(await page.locator('#portal-content').isHidden(), true);
  }, { loggedIn: false });
});

// ---------------------------------------------------------------- 4. screens after login

test('start with a session: home then inbox once each; the five menus, the menu strip and the kid picker match the reference records', async () => {
  await withWalkthrough(async ({ page, server }) => {
    assert.deepEqual(server.state.requests.map(item => [item.method, item.name, item.query]), [['GET', 'home', ''], ['GET', 'inbox', '']]);
    assert.equal(await page.locator('#auth-panel').isHidden(), true);
    assert.deepEqual(await openSpread(page), ['홈']);
    assert.deepEqual([await count(page, 'messages'), await count(page, 'notices'), await count(page, 'home')], [['1'], ['3'], []], 'one unread conversation, three notices waiting for a reply');
    expectRecord('home-panel', await snapshot(page, '#home-panel'));
    expectRecord('menu-strip-home', await snapshot(page, '.gp-book-nav'));
    expectRecord('menu-dock-home', await snapshot(page, '.gp-dock'));
    expectRecord('kids-all', await snapshot(page, '#gp-kids'));
    expectRecord('kid-sheet', await snapshot(page, '#gp-kid-sheet'));

    await dot(page, 'records').click();
    await page.waitForFunction(() => location.hash === '#records');
    expectRecord('records-panel-folds-closed', await snapshot(page, '#records-panel'));
    // open the three school-life folds one after the other and wait until each is filled
    const fold = key => page.locator(`[data-sl-block="L1"] details[data-sl="${key}"]`);
    await fold('attendance').locator('summary').click();
    await page.locator('[data-sl="attendance"] .gp-sl-counts').waitFor();
    await fold('notes').locator('summary').click();
    await page.locator('[data-sl="notes"] .gp-sl-note').first().waitFor();
    await fold('notice').locator('summary').click();
    await page.locator('[data-sl="notice"] .gp-sl-row.notice').first().waitFor();
    assert.deepEqual(server.state.requests.slice(2).map(item => [item.name, item.query]), [
      ['attendance', '?link_id=L1&month=2026-10'], ['class-notes', '?link_id=L1'], ['absence-notices', '?link_id=L1']]);
    expectRecord('records-panel', await snapshot(page, '#records-panel'));
    expectRecord('menu-strip-records', await snapshot(page, '.gp-book-nav'));

    await dot(page, 'messages').click();
    await page.waitForFunction(() => location.hash === '#messages');
    expectRecord('messages-panel', await snapshot(page, '#messages-panel'));
    await dot(page, 'notices').click();
    await page.waitForFunction(() => location.hash === '#notices');
    expectRecord('notices-panel', await snapshot(page, '#notices-panel'));
    await dot(page, 'me').click();
    await page.waitForFunction(() => location.hash === '#me');
    expectRecord('me-panel', await snapshot(page, '#me-panel'));
    expectRecord('menu-strip-me', await snapshot(page, '.gp-book-nav'));
    assert.equal(names(server).length, 5, 'moving between menus sent nothing more');
  });
});

test('kid picker: choosing one child (approved, then waiting for approval) redraws every menu from the same data without new requests', async () => {
  await withWalkthrough(async ({ page, server }) => {
    const before = names(server).length;
    await page.locator('#gp-kids .gp-kid', { hasText: '김하나' }).click();
    await page.waitForFunction(() => document.querySelector('#gp-kids .gp-kid[aria-pressed="true"]').textContent.includes('김하나'));
    expectRecord('kids-picked-active', await snapshot(page, '#gp-kids'));
    expectRecord('home-panel-kid-active', await snapshot(page, '#home-panel'));
    assert.deepEqual(await count(page, 'notices'), ['3']);
    await page.locator('#gp-kids .gp-kid', { hasText: '김둘' }).click();
    await page.waitForFunction(() => document.querySelector('#gp-kids .gp-kid[aria-pressed="true"]').textContent.includes('김둘'));
    expectRecord('kids-picked-pending', await snapshot(page, '#gp-kids'));
    expectRecord('home-panel-kid-pending', await snapshot(page, '#home-panel'));
    assert.deepEqual([await count(page, 'messages'), await count(page, 'notices')], [[], []], 'a child without approval has nothing to check');
    assert.equal(await page.locator('#children-list .child-card').count(), 1);
    await page.locator('#gp-kids .gp-kid.all').click();
    await page.waitForFunction(() => document.querySelector('#gp-kids .gp-kid.all').getAttribute('aria-pressed') === 'true');
    assert.deepEqual(await count(page, 'notices'), ['3']);
    assert.equal(names(server).length, before, 'picking a child never calls the server');
  });
});

// ---------------------------------------------------------------- 5. detail sheet: conversation

test('conversation: opening it sends nothing; the read button sends inbox-read once; reply sends the trimmed text; the sheet and toast behave', async () => {
  await withWalkthrough(async ({ page, server, clock }) => {
    await dot(page, 'messages').click();
    await page.waitForFunction(() => location.hash === '#messages');
    const before = names(server).length;
    await openRow(page, 'messages-panel', '김하나 담당 교사');
    assert.equal(names(server).length, before, 'opening a conversation does not mark it read');
    expectRecord('thread-panel', await snapshot(page, '#gp-panel'));
    assert.equal(await page.evaluate(() => document.getElementById('portal-status').parentElement.id), 'gp-panel', 'toasts show inside the open sheet');

    // an empty reply is refused on the page
    await page.locator('#gp-panel [type=submit]').click();
    await toastIs(page, '보낼 메시지를 입력해 주세요.');
    assert.equal(names(server).length, before);

    await page.locator('[data-read-link="L1"]').click();
    await toastIs(page, '이 대화의 새 메시지만 읽음으로 표시했습니다.');
    await page.locator('[data-read-link="L1"]').waitFor({ state: 'detached' });
    assert.deepEqual(server.state.requests.slice(before).map(item => [item.name, item.body]), [['inbox-read', { link_id: 'L1' }], ['inbox', null]]);
    assert.deepEqual(await count(page, 'messages'), [], 'the unread number is gone');
    assert.equal(await panelOpen(page), true, 'the sheet stays open');
    expectRecord('thread-panel-after-read', await snapshot(page, '#gp-panel'));

    await page.locator('#gp-reply-text').fill('  네, 확인했습니다.  ');
    await page.locator('#gp-panel [type=submit]').click();
    await toastIs(page, '메시지를 보냈습니다.');
    await page.locator('#gp-panel .message-row.from-guardian').nth(1).waitFor();
    assert.deepEqual(sent(server, 'message-reply').map(item => item.body), [{ link_id: 'L1', body: '네, 확인했습니다.' }]);
    assert.equal(await value(page, '#gp-reply-text'), '', 'the box is emptied');
    assert.equal(await page.locator('#gp-panel .message-row').last().locator('.message-body').textContent(), '네, 확인했습니다.');
    assert.deepEqual(names(server).slice(-1), ['inbox'], 'the inbox is read again after a reply');

    await clock.runFor(5000);
    assert.equal(await toast(page), '', 'the toast goes away after five seconds');
    await closePanel(page);
    await page.waitForFunction(() => document.getElementById('portal-status').parentElement.id === 'portal-content');
  });
});

// ---------------------------------------------------------------- 6. detail sheet: notices

test('notice that needs a reply: read button, pick, cancel, reply; then the already-replied notice shows the saved answer', async () => {
  await withWalkthrough(async ({ page, server }) => {
    await dot(page, 'notices').click();
    await page.waitForFunction(() => location.hash === '#notices');
    const before = names(server).length;
    await openRow(page, 'notices-panel', '가을 현장체험학습');
    assert.equal(names(server).length, before, 'opening a notice sends no read request');
    expectRecord('notice-panel-consent-unread', await snapshot(page, '#gp-panel'));

    await page.locator('[data-read-notice="N1"]').click();
    await toastIs(page, '이 가정통신문만 읽음으로 기록했습니다. 읽음은 동의와 별개입니다.');
    await page.locator('[data-read-notice="N1"]').waitFor({ state: 'detached' });
    assert.deepEqual(server.state.requests.slice(before).map(item => [item.name, item.body]), [['notice-read', { link_id: 'L1', notice_id: 'N1', version: 1 }], ['inbox', null]]);
    assert.equal(sent(server, 'notice-reply').length, 0, 'reading is not replying');

    await page.locator('#gp-panel [data-choice="agree"]').click();
    await page.locator('#gp-panel .notice-reply-form textarea').waitFor();
    expectRecord('notice-panel-consent-picked', await snapshot(page, '#gp-panel'));
    await page.locator('#gp-panel .notice-split .secondary').click();
    await page.locator('#gp-panel .notice-reply-form textarea').waitFor({ state: 'detached' });
    assert.equal(await page.locator('#gp-panel [data-choice="agree"]').getAttribute('aria-pressed'), 'false', 'cancel drops the pick');
    assert.equal(sent(server, 'notice-reply').length, 0);

    await page.locator('#gp-panel [data-choice="disagree"]').click();
    await page.locator('#gp-panel .notice-reply-form textarea').fill('  참석이 어렵습니다.  ');
    await page.locator('#gp-panel .notice-split [type=submit]').click();
    await toastIs(page, '회신을 저장했습니다. 앱 회신은 학교의 공식 동의나 법적 전자서명을 대체하지 않습니다.');
    await page.locator('#gp-panel .notice-reply-state').waitFor();
    assert.deepEqual(sent(server, 'notice-reply').map(item => item.body), [{ link_id: 'L1', notice_id: 'N1', version: 1, choice: 'disagree', message: '참석이 어렵습니다.' }]);
    assert.deepEqual(names(server).slice(-1), ['inbox']);
    assert.equal(await panelOpen(page), true);
    assert.equal(await page.locator('#gp-panel .notice-reply-form textarea').count(), 0, 'the pick is cleared after sending');
    expectRecord('notice-panel-consent-replied', await snapshot(page, '#gp-panel'));
    await closePanel(page);
    assert.deepEqual(await count(page, 'notices'), ['2'], 'one fewer notice waits for a reply');

    // a notice that was answered earlier
    await openRow(page, 'notices-panel', '학부모 상담 주간');
    expectRecord('notice-panel-replied', await snapshot(page, '#gp-panel'));
    assert.equal(await page.locator('#gp-panel .notice-reply-state').textContent(), '내 회신: 동의 · ' + await page.evaluate(() => new Date('2026-10-10T04:00:00.000Z').toLocaleString('ko-KR', { month: 'long', day: 'numeric', hour: 'numeric', minute: '2-digit' })));
    assert.equal(await page.locator('#gp-panel legend').textContent(), '회신 바꾸기');
    assert.equal(sent(server, 'notice-read').length, 1, 'a notice that was already read has no read button');
  });
});

test('notice edited by the teacher meanwhile (409 NOTICE_VERSION_CHANGED): the page says so, forgets the pick and shows the new version', async () => {
  await withWalkthrough(async ({ page, server, fx }) => {
    await dot(page, 'notices').click();
    await page.waitForFunction(() => location.hash === '#notices');
    // reply conflict on a notice that was read
    await openRow(page, 'notices-panel', '독감 예방 접종');
    await page.locator('#gp-panel [data-choice="acknowledge"]').click();
    await page.locator('#gp-panel .notice-split [type=submit]').waitFor();
    fx.conflict = 'notice-reply';
    const before = names(server).length;
    await page.locator('#gp-panel .notice-split [type=submit]').click();
    await toastIs(page, '가정통신문이 수정되었거나 발행 취소되었습니다. 새 내용을 확인한 뒤 다시 회신해 주세요.');
    await page.waitForFunction(() => document.querySelector('#gp-panel .notice-card h4').textContent.includes('2차'));
    assert.deepEqual(server.state.requests.slice(before).map(item => [item.name, item.body ? item.body.version : null]), [['notice-reply', 1], ['inbox', null]]);
    assert.equal(await page.locator('#gp-panel .notice-reply-form textarea').count(), 0, 'the old pick is gone');
    assert.equal(await page.locator('#gp-panel [data-choice="acknowledge"]').getAttribute('aria-pressed'), 'false');
    assert.ok((await page.locator('#gp-panel .notice-content').textContent()).includes('수정된 안내 내용입니다.'), 'the new text is shown');
    expectRecord('notice-panel-version-changed', await snapshot(page, '#gp-panel'));
    await closePanel(page);

    // read conflict on an unread notice
    await openRow(page, 'notices-panel', '급식 식단 변경');
    fx.conflict = 'notice-read';
    const mark = names(server).length;
    await page.locator('[data-read-notice="N5"]').click();
    await toastIs(page, '가정통신문이 수정되었거나 발행 취소되었습니다. 새 내용을 확인한 뒤 다시 읽어 주세요.');
    await page.waitForFunction(() => document.querySelector('#gp-panel .notice-card h4').textContent.includes('2차'));
    assert.deepEqual(names(server).slice(mark), ['notice-read', 'inbox']);
    assert.equal(await page.locator('[data-read-notice="N5"]').isEnabled(), true, 'the read button can be used again');
    assert.equal(await panelOpen(page), true);
  });
});

// ---------------------------------------------------------------- 7. menu moves

test('menu moves: a #hash address, the arrows, the dots and the left/right keys change the visible menu and the address, and never call the server', async () => {
  await withWalkthrough(async ({ page, server }) => {
    assert.deepEqual(await openSpread(page), ['메시지']);
    assert.equal(await hashOf(page), '#messages');
    assert.equal(await dot(page, 'messages').getAttribute('aria-current'), 'true');
    assert.equal((await page.locator('.gp-dots-now').textContent()).replace(/\s+/g, ' ').trim(), '03 메시지');
    assert.deepEqual(names(server), ['home', 'inbox'], 'opening a menu by address sends no read request');
    const total = names(server).length;
    const expectAt = async (hash, label) => {
      await page.waitForFunction(expected => location.hash === expected, hash);
      assert.deepEqual(await openSpread(page), [label]);
      assert.equal(await page.locator('.gp-dots [aria-current="true"]').count(), 1);
    };

    await page.locator('.gp-turn.next').click();
    await expectAt('#notices', '가정통신문');
    assert.equal(await page.locator('.gp-turn.next').getAttribute('aria-label'), '다음 장: 내 정보');
    assert.equal(await page.locator('.gp-turn.prev').getAttribute('aria-label'), '이전 장: 메시지');
    await page.locator('.gp-turn.prev').click();
    await page.locator('.gp-turn.prev').click();
    await expectAt('#records', '주간 기록');
    await dot(page, 'me').click();
    await expectAt('#me', '내 정보');
    // PC 펼친 책: 마지막 장 다음은 뒤표지(책 덮기)
    assert.equal(await page.locator('.gp-turn.next').isDisabled(), false);
    assert.equal(await page.locator('.gp-turn.next').getAttribute('aria-label'), '다음 장: 뒤표지(책 덮기)');
    await dot(page, 'home').click();
    await expectAt('#home', '홈');
    assert.equal(await page.locator('.gp-turn.prev').isDisabled(), true);

    await blurFocus(page);
    await page.keyboard.press('ArrowRight');
    await expectAt('#records', '주간 기록');
    await blurFocus(page);
    await page.keyboard.press('ArrowRight');
    await expectAt('#messages', '메시지');
    await blurFocus(page);
    await page.keyboard.press('ArrowLeft');
    await expectAt('#records', '주간 기록');
    await blurFocus(page);
    await page.keyboard.press('ArrowLeft');
    await blurFocus(page);
    await page.keyboard.press('ArrowLeft');
    await expectAt('#home', '홈');

    // the home stat buttons move too
    await page.locator('#home-panel .gp-stat', { hasText: '회신할 통신문' }).click();
    await expectAt('#notices', '가정통신문');
    assert.equal(names(server).length, total, 'no menu move sent a request');
  }, { url: '/guardian.html#messages' });
});

test('menu moves: an unknown #hash opens the first menu and rewrites the address', async () => {
  await withWalkthrough(async ({ page, server }) => {
    assert.deepEqual(await openSpread(page), ['홈']);
    assert.equal(await hashOf(page), '#home');
    assert.deepEqual(names(server), ['home', 'inbox']);
  }, { url: '/guardian.html#nowhere' });
});

// ---------------------------------------------------------------- 8. logout

test('logout: POST logout, back to an empty login screen, and the next guardian sees nothing of the previous one', async () => {
  await withWalkthrough(async ({ page, server }) => {
    // leave traces of guardian A: a picked child, a notice filter, opened school-life folds, a sheet that was open
    await page.locator('#gp-kids .gp-kid', { hasText: '김하나' }).click();
    await dot(page, 'notices').click();
    await page.locator('#notices-panel .gp-filter', { hasText: '회신 완료' }).click();
    await dot(page, 'records').click();
    await page.locator('[data-sl-block="L1"] details[data-sl="notes"] summary').click();
    await page.locator('[data-sl="notes"] .gp-sl-note').first().waitFor();
    await dot(page, 'messages').click();
    await openRow(page, 'messages-panel', '김하나 담당 교사');
    await page.evaluate(() => { document.getElementById('portal-status').textContent = '남은 알림'; });
    await closePanel(page);
    await dot(page, 'me').click();
    await page.waitForFunction(() => location.hash === '#me');

    const before = names(server).length;
    await page.locator('#logout').click();
    await page.locator('#auth-panel').waitFor({ state: 'visible' });
    assert.deepEqual(server.state.requests.slice(before).map(item => [item.method, item.name, item.body]), [['POST', 'logout', {}]]);
    assert.equal(await page.locator('#portal-content').isHidden(), true);
    assert.equal(await page.evaluate(() => document.body.classList.contains('gp-in-portal')), false);
    assert.equal(await hashOf(page), '#home');
    assert.equal(await page.locator('.tab[data-mode=login]').getAttribute('aria-selected'), 'true');
    assert.equal(await page.locator('#login-form').isVisible(), true);
    assert.deepEqual(await Promise.all(['email', 'password'].map(key => value(page, `#login-form input[name=${key}]`))), ['', ''], 'the login form is empty');
    assert.equal(await page.locator('#auth-status').textContent(), '');
    assert.equal(await toast(page), '', 'no leftover toast');
    expectRecord('auth-after-logout', await snapshot(page, '#auth-panel'));

    // guardian B logs in; hold B's inbox answer to see what is drawn while it is on its way
    let release;
    const held = new Promise(resolve => { release = resolve; });
    await page.route('**/api/essay/guardian/inbox', async route => { await held; await route.continue(); });
    await login(page, 'second@example.test');
    await page.locator('#portal-content').waitFor({ state: 'visible' });
    await page.waitForFunction(() => document.getElementById('guardian-name').textContent === '다른보호자');
    const wait = await page.evaluate(() => document.getElementById('portal-content').textContent);
    assert.ok(wait.includes('최셋째'), 'the new guardian child is drawn at once');
    for (const leftover of ['김하나', '김둘', '발표', '체육복', '현장체험학습', '독감']) assert.equal(wait.includes(leftover), false, `no "${leftover}" of the previous guardian while the inbox is loading`);
    assert.equal(await page.evaluate(() => document.querySelectorAll('#messages-panel .gp-row, #notices-panel .gp-row').length), 0, 'no message or notice rows before the inbox is back');
    release();
    await page.locator('.gp-dots [data-guardian-tab="messages"] .gp-count').waitFor({ state: 'attached' });
    const all = await page.evaluate(() => document.getElementById('portal-content').textContent);
    for (const leftover of ['김하나', '김둘', '보호자(나)', '체육복', '현장체험학습', '독감']) assert.equal(all.includes(leftover), false, `no "${leftover}" after the new login`);
    assert.ok(all.includes('다른 가정에 보내는 안내 메시지입니다.'));
    assert.equal(await page.locator('#gp-kids .gp-kid').count(), 0, 'one child: no kid picker chips');
    assert.equal(await page.evaluate(() => document.body.classList.contains('gp-one-kid')), true);
    assert.equal(await page.locator('details[data-sl]').evaluateAll(list => list.filter(item => item.open).length), 0, 'school-life folds are closed again');
    await dot(page, 'notices').click();
    assert.equal(await page.locator('#notices-panel .gp-filter[aria-pressed="true"]').textContent(), '전체 1', 'the notice filter is back to 전체');
    assert.equal(await panelOpen(page), false);
    assert.equal(await hashOf(page), '#notices');
  });
});

test('notice filters: each chip shows only its notices, marks itself pressed, and asks the server for nothing', async () => {
  await withWalkthrough(async ({ page, server }) => {
    await dot(page, 'notices').click();
    await page.waitForFunction(() => location.hash === '#notices');
    const before = names(server).length;
    const rows = () => page.locator('#notices-panel .gp-row').count();
    const chip = text => page.locator('#notices-panel .gp-filter', { hasText: text });
    const number = async text => Number((await chip(text).textContent()).replace(/\D+/g, ''));
    const [all, waiting, done] = [await number('전체'), await number('회신 필요'), await number('회신 완료')];
    assert.ok(waiting > 0 && done > 0 && waiting !== done, 'the synthetic data has both kinds, in different numbers');
    assert.equal(all, waiting + done);
    assert.equal(await rows(), all);
    for (const [label, expected] of [['회신 완료', done], ['회신 필요', waiting], ['전체', all]]) {
      await chip(label).click();
      await page.waitForFunction(text => document.querySelector('#notices-panel .gp-filter[aria-pressed="true"]').textContent.startsWith(text), label);
      assert.equal(await page.locator('#notices-panel .gp-filter[aria-pressed="true"]').count(), 1);
      assert.equal(await rows(), expected, label);
    }
    assert.equal(names(server).length, before, 'filtering sends nothing');
  });
});

// ---------------------------------------------------------------- 9. phone width

test('phone width (390): the home page and the menu strip match the reference records; the dock moves between menus without requests', async () => {
  await withWalkthrough(async ({ page, server }) => {
    assert.equal(await page.locator('.gp-dock').isVisible(), true);
    assert.equal(await page.locator('.gp-book-nav').isVisible(), false);
    assert.equal(await page.locator('#gp-kids').isVisible(), true);
    expectRecord('narrow-home-panel', await snapshot(page, '#home-panel'));
    expectRecord('narrow-menu-dock', await snapshot(page, '.gp-dock'));
    expectRecord('narrow-menu-strip', await snapshot(page, '.gp-book-nav'));
    expectRecord('narrow-kids', await snapshot(page, '#gp-kids'));
    await page.locator('.gp-dock [data-guardian-tab="notices"]').click();
    await page.waitForFunction(() => location.hash === '#notices');
    assert.deepEqual(await openSpread(page), ['가정통신문']);
    assert.equal(await page.locator('.gp-dock [data-guardian-tab="notices"]').getAttribute('aria-current'), 'true');
    await page.locator('#notices-panel .gp-next').click();
    await page.waitForFunction(() => location.hash === '#me');
    await page.locator('#me-panel .gp-next').click();
    await page.waitForFunction(() => location.hash === '#home');
    await page.locator('.gp-dock [data-guardian-tab="notices"]').click();
    await page.waitForFunction(() => location.hash === '#notices');
    await openRow(page, 'notices-panel', '가을 현장체험학습');
    expectRecord('narrow-notice-panel', await snapshot(page, '#gp-panel'));
    await closePanel(page);
    assert.deepEqual(names(server), ['home', 'inbox']);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true, 'no horizontal overflow');
  }, { width: 390 });
});
