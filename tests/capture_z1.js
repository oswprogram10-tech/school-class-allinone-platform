// Z1 screenshots: teacher app with synthetic data only (isolated device_server fixture).
// Shots: roster-csv, external-links, jigsaw-create, assignment-row, anonymous-focus, nav-learn.
// Cloud-only modules are loaded into the LAN page and `api` is replaced with synthetic answers;
// every /api request is intercepted. Nothing reaches a real server.
// Usage: node tests/capture_z1.js [screen,screen] [--quick] [--dark]
//   --quick: 1280px only.  --dark: dark colour scheme.
const { chromium } = require('playwright');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');

const root = path.resolve(__dirname, '..');
const browserOptions = require('./browser_launch_options');
const port = process.env.TEST_PORT || `87${String(Date.now()).slice(-2)}`;
const out = process.env.CAPTURE_OUT || path.join(root, 'tmp', 'screens-z1');
const fixtureDirectory = process.env.TEST_FIXTURE_DIRECTORY || path.join(__dirname, 'tmp', 'capture-z1');
const base = `http://127.0.0.1:${port}`;
fs.mkdirSync(out, { recursive: true });
fs.mkdirSync(fixtureDirectory, { recursive: true });
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
const externalSource = fs.readFileSync(path.join(root, 'cloud', 'site', 'cloud-external-links-ui.js'), 'utf8');
const inquirySource = fs.readFileSync(path.join(root, '교사용_프로그램', 'inquiry.js'), 'utf8');

const NOW = new Date().toISOString();
const SYNTHETIC = {
  classes: [{ id: 'syn-1', name: '3학년 1반', active: true, owner: true }, { id: 'syn-2', name: '3학년 2반', active: true, owner: true }],
  students: [{ id: 's1', login: 'syn-01', number: 1, name: '학생 가' }, { id: 's2', login: 'syn-02', number: 2, name: '학생 나' }],
  problems: [{ id: 'p1', title: '합성 서술 문항', type: 'essay', prompt: '합성 문항입니다.' }],
  assignments: [{
    id: 'a1', class_id: 'syn-2', problem_id: 'p1', title: '합성 서술 과제', state: 'published',
    due_at: new Date(Date.now() + 86400000).toISOString(), created_at: NOW,
  }],
  'external-links': {
    class_id: 'syn-2', school_id: 'school-a', can_manage: true, default_expiry_days: 1, max_expiry_days: 365,
    links: [{ id: 'l1', title: '합성 과학 탐구', host: 'classroom.example.test', notice: '수업 시간에만 엽니다.', expires_at: NOW }],
    hosts: [{ id: 'h1', host: 'classroom.example.test', status: 'active', purpose: '수업', decided_at: NOW }],
  },
  submissions: {
    assignment: { id: 'a1', class_id: 'syn-2', title: '합성 서술 과제', state: 'published' },
    problem: { id: 'p1', title: '합성 서술 문항', type: 'essay', prompt: '합성 문항입니다.' },
    students: [
      { student_id: 's1', number: 1, name: '학생 가', submission_status: 'submitted', grading_status: 'ungraded', current_version: 1 },
      { student_id: 's2', number: 2, name: '학생 나', submission_status: 'not_started', grading_status: 'ungraded', current_version: 0 },
    ],
  },
  'anonymous-compare': {
    candidates: [{ student_id: 's1', number: 1, name: '학생 가', word_count: 42, version: 1 }],
    limits: {}, expiry_notice: '링크는 만료되면 닫힙니다.', warnings: [],
  },
  'peer-reviews-teacher': [],
  'inquiry/classes': [{ id: 'syn-2', name: '3학년 2반', student_count: 2 }],
};

async function prepare(page, fixture) {
  await page.route('**/api/inquiry/**', route => {
    const url = route.request().url();
    const body = url.includes('/classes') ? SYNTHETIC['inquiry/classes']
      : url.includes('/activities') ? [] : url.includes('available-resources') ? { quizzes: [], games: [] } : {};
    route.fulfill({ contentType: 'application/json', body: JSON.stringify(body) });
  });
  await page.goto(`${base}/교사용_프로그램/essay.html`);
  await page.locator('#login-form input[name=login]').fill(fixture.teacher.login);
  await page.locator('#login-form input[name=password]').fill(fixture.teacher.password || fixture.teacher.code);
  await page.locator('#login-form button').click();
  await page.locator('#workspace').waitFor({ state: 'visible', timeout: 30000 });
  await page.locator('#auth').waitFor({ state: 'hidden', timeout: 30000 });
  // After sign-in, answer the screens' own requests with synthetic data; everything else stays on the isolated fixture server.
  await page.route('**/api/essay/*', route => {
    const key = new URL(route.request().url()).pathname.split('/').at(-1);
    if (key in SYNTHETIC && route.request().method() === 'GET') {
      return route.fulfill({ contentType: 'application/json', body: JSON.stringify(SYNTHETIC[key]) });
    }
    return route.continue();
  });
  await page.evaluate(({ externalSource, inquirySource, table }) => {
    classes = [{ id: 'syn-1', name: '3학년 1반', active: true, owner: true }, { id: 'syn-2', name: '3학년 2반', active: true, owner: true }];
    classId = 'syn-2';
    assignments = JSON.parse(JSON.stringify(table.assignments));
    problems = JSON.parse(JSON.stringify(table.problems));
    isCloudMode = () => true;
    window.api = async function syntheticApi(route) {
      const key = String(route).split('?')[0];
      return key in table ? JSON.parse(JSON.stringify(table[key])) : {};
    };
    (0, eval)(externalSource);
    if (!window.ThinkGrowInquiryTeacher) (0, eval)(inquirySource);
  }, { externalSource, inquirySource, table: SYNTHETIC });
}

async function noOverflow(page, width, name) {
  const [scroll, inner] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
  assert.ok(scroll <= inner, `${name} ${width}px: horizontal overflow ${scroll} > ${inner}`);
}

// Returns true when the whole page should be captured.
async function shoot(page, name, width) {
  if (name === 'roster-csv') {
    await page.evaluate(() => render('classes'));
    await page.locator('#workspace .fold-card').first().waitFor({ timeout: 15000 });
    await page.locator('summary:has-text("학생 명부 CSV 가져오기")').click();
    const input = page.locator('input[name="rosterCsv"]');
    await input.waitFor({ timeout: 10000 });
    assert.equal(await input.evaluate(node => node.parentElement.tagName), 'LABEL', 'CSV input stays inside its label');
    const box = await input.evaluate(node => { const a = node.getBoundingClientRect(), c = node.closest('.card').getBoundingClientRect(); return { right: a.right, cardRight: c.right }; });
    assert.ok(box.right <= box.cardRight + 0.5, `CSV input inside card (${box.right} <= ${box.cardRight})`);
    await noOverflow(page, width, name);
    return true;
  }
  if (name === 'external-links') {
    await page.evaluate(() => openUtilityPanel('external-links', '수업 자료', '외부 수업 링크'));
    await page.locator('.external-links-page').waitFor({ timeout: 15000 });
    await page.locator('text=합성 과학 탐구').waitFor({ timeout: 10000 });
    await noOverflow(page, width, name);
    return true;
  }
  if (name === 'jigsaw-create') {
    await page.evaluate(() => openUtilityPanel('inquiry-jigsaw', '수업', '직소 협동학습'));
    await page.locator('#inq-activityModal:not([hidden])').waitFor({ timeout: 15000 });
    const geometry = await page.evaluate(() => {
      const overlay = document.querySelector('#inq-activityModal');
      const content = overlay.querySelector('.modal-content');
      const o = overlay.getBoundingClientRect(), c = content.getBoundingClientRect();
      const hit = document.elementFromPoint(window.innerWidth / 2, Math.max(0, c.top) + 10);
      return { oTop: o.top, oHeight: o.height, cTop: c.top, cBottom: c.bottom, inner: window.innerHeight, hitInside: Boolean(hit && content.contains(hit)) };
    });
    assert.equal(geometry.oTop, 0, 'modal overlay starts at the top of the screen');
    assert.equal(geometry.oHeight, geometry.inner, 'modal overlay covers the screen');
    assert.ok(geometry.cTop >= 0 && geometry.cBottom <= geometry.inner, `modal content inside the screen ${JSON.stringify(geometry)}`);
    assert.ok(geometry.hitInside, 'top menu is not drawn over the modal');
    assert.equal(await page.locator('#inq-formMode').inputValue(), 'jigsaw');
    assert.equal(await page.locator('#inq-jigsawTopicsConfigField').isVisible(), true, 'jigsaw topics field visible');
    assert.equal(await page.evaluate(() => document.activeElement && document.activeElement.id), 'inq-formTitle', 'title focused');
    await noOverflow(page, width, name);
    return false;
  }
  if (name === 'assignment-row') {
    await page.evaluate(() => render('assignments'));
    const button = page.getByRole('button', { name: '익명 비교 화면' }).first();
    await button.waitFor({ timeout: 15000 }).catch(async error => {
      console.error('assignments screen text:', (await page.locator('#workspace').innerText()).slice(0, 600), await page.locator('#notice').innerText().catch(() => ''));
      throw error;
    });
    await noOverflow(page, width, name);
    return true;
  }
  if (name === 'anonymous-focus') {
    await page.evaluate(() => render('assignments'));
    const button = page.getByRole('button', { name: '익명 비교 화면' }).first();
    await button.waitFor({ timeout: 15000 });
    await button.click();
    const heading = page.locator('[data-panel="anonymous-compare"] h2').first();
    await heading.waitFor({ timeout: 15000 });
    await page.waitForTimeout(600);
    assert.equal(await heading.evaluate(node => node === document.activeElement), true,
      'anonymous card title focused; active=' + await page.evaluate(() => { const a = document.activeElement; return a && (a.tagName + ' ' + (a.closest('[role=dialog],dialog') || a.parentElement).textContent.slice(0, 200)); }));
    const top = await heading.evaluate(node => node.getBoundingClientRect().top);
    assert.ok(top >= 0 && top < 400, `anonymous card near the top of the viewport (${top})`);
    await noOverflow(page, width, name);
    return false;
  }
  // nav-learn: open the 과제·평가 menu group.
  await page.evaluate(() => render('dashboard'));
  await page.waitForTimeout(500);
  const menu = page.getByRole('button', { name: /과제·평가/ }).first();
  await menu.waitFor({ timeout: 15000 });
  await menu.click();
  await page.evaluate(() => render('assignments'));
  await page.locator('text=종이 카드로 모으기 (시험 중)').first().waitFor({ timeout: 10000 });
  return false;
}

(async () => {
  let server, browser;
  const errors = [];
  try {
    server = spawn(process.env.PYTHON || 'python', ['-B', 'tests/device_server.py', '--port', port,
      '--results', fixtureDirectory, '--parent-pipe'], { cwd: root, stdio: ['pipe', 'pipe', 'pipe'] });
    let ready = false;
    server.stdout.on('data', data => { if (data.toString().includes('TEST_READY')) ready = true; });
    server.stderr.on('data', data => process.stderr.write(data));
    for (let i = 0; i < 600 && !ready; i++) {
      if (server.exitCode !== null) throw new Error('Test server exited');
      await delay(500);
    }
    assert(ready, 'Test server startup timeout');
    const fixture = JSON.parse(fs.readFileSync(path.join(fixtureDirectory, 'fixture.json'), 'utf8'));
    browser = await chromium.launch(browserOptions);
    const args = process.argv.slice(2);
    const quick = args.includes('--quick'), dark = args.includes('--dark');
    const pick = args.find(arg => !arg.startsWith('--'));  // --width=390 limits to one width
    const every = ['roster-csv', 'external-links', 'jigsaw-create', 'assignment-row', 'anonymous-focus', 'nav-learn'];
    const only = pick ? pick.split(',') : every;
    for (const name of only) {
      const onlyWidth = (args.find(arg => arg.startsWith('--width=')) || '').slice(8);
      for (const width of onlyWidth ? [Number(onlyWidth)] : quick ? [1280] : [1280, 390]) {
        const context = await browser.newContext({
          viewport: { width, height: width === 390 ? 844 : 900 }, locale: 'ko-KR', timezoneId: 'Asia/Seoul',
          colorScheme: dark ? 'dark' : 'light', isMobile: width === 390, hasTouch: width === 390,
        });
        await context.addInitScript(() => { try { localStorage.setItem('thinkgrow-meadow', 'off'); } catch (e) { /* optional */ } });
        const page = await context.newPage();
        page.on('pageerror', error => errors.push(`${name} ${width}: ${error.message}`));
        await prepare(page, fixture);
        const full = await shoot(page, name, width);
        const file = path.join(out, `Z1-${name}-${dark ? 'dark' : 'light'}-${width}.png`);
        await page.screenshot({ path: file, fullPage: full });
        console.log(file);
        await context.close();
      }
    }
  } finally {
    if (browser) await browser.close().catch(() => {});
    if (server && server.exitCode === null) server.stdin.end();
  }
  if (errors.length) { console.error('page errors:\n' + errors.join('\n')); process.exitCode = 1; }
})().catch(error => { console.error(error); process.exitCode = 1; });
