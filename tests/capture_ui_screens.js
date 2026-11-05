// Capture synthetic UI screenshots for a design card.
// Playwright + the isolated device_server fixture only; never production data.
const { chromium } = require('playwright');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');

const root = path.resolve(__dirname, '..');
const browserOptions = require('./browser_launch_options');

function arg(name, fallback) {
  const index = process.argv.indexOf(name);
  return index === -1 ? fallback : process.argv[index + 1];
}

const card = arg('--card', 'UI-PLT-01');
const screens = arg('--screens', 'teacher-login,student-login,teacher-dashboard,teacher-nav-open')
  .split(',').map(value => value.trim()).filter(Boolean);
const port = process.env.TEST_PORT || `87${String(Date.now()).slice(-2)}`;
const base = `http://127.0.0.1:${port}`;
const out = path.join(root, 'docs', 'ui-screens', card);
const fixtureDirectory = process.env.TEST_FIXTURE_DIRECTORY || path.join(__dirname, 'tmp', 'capture-ui');
fs.mkdirSync(out, { recursive: true });
fs.mkdirSync(fixtureDirectory, { recursive: true });

const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
let server, browser;

async function login(page, credentials, role = 'teacher') {
  await page.goto(`${base}/${role === 'teacher' ? '교사용_프로그램' : '학생용_프로그램'}/essay.html`);
  await page.locator('#login-form input[name=login]').fill(credentials.login);
  await page.locator('#login-form input[name=password]').fill(credentials.password || credentials.code);
  await page.locator('#login-form button').click();
  await page.locator('#workspace').waitFor({ state: 'visible', timeout: 20000 });
  await page.locator('#auth').waitFor({ state: 'hidden', timeout: 20000 });
}

async function teacherDashboard(page, fixture) {
  await login(page, fixture.teacher, 'teacher');
  const setup = page.getByRole('heading', { name: '처음 사용하기 · 교사 개인 운영 설정', exact: true });
  if (await setup.count() && await setup.isVisible().catch(() => false)) {
    await page.getByRole('button', { name: '임시 저장하고 나중에 설정', exact: true }).click();
  }
  await page.getByRole('heading', { name: '프로그램 전체 현황', exact: true }).waitFor({ timeout: 20000 });
  await page.locator('.dashboard-metric').first().waitFor();
  await page.waitForTimeout(200);
}

async function teacherView(page, fixture, view, ready) {
  await teacherDashboard(page, fixture);
  await page.evaluate(value => {
    classId = (Array.isArray(classes) && classes[0]) ? classes[0].id : classId;
    return render(value);
  }, view);
  if (ready) await page.locator(ready).first().waitFor({ timeout: 20000 });
  await page.waitForTimeout(400);
}

async function teacherGrading(page, fixture) {
  await teacherDashboard(page, fixture);
  await page.evaluate(async assignmentId => {
    const report = await api('submissions?assignment_id=' + encodeURIComponent(assignmentId));
    const student = report.students.find(item => item.version);
    if (!student) throw new Error('No submitted student in the synthetic fixture');
    const parent = document.querySelector('.workspace-content');
    parent.replaceChildren();
    await gradeView(parent, report, student);
  }, fixture.assignment_id);
  await page.locator('.grading-split-layout').first().waitFor({ timeout: 20000 });
  await page.waitForTimeout(400);
}

async function seedSubmission() {
  const context = await browser.newContext();
  try {
    const loginResponse = await context.request.post(`${base}/api/essay/login`, {
      data: { login: 'phone-test', password: 'synthetic-phone-password' },
    });
    assert(loginResponse.ok(), 'Synthetic student login failed');
    const answerResponse = await context.request.post(`${base}/api/essay/answer`, {
      data: {
        assignment_id: currentFixture.assignment_id,
        body: '물은 햇볕을 받으면 표면에서 천천히 증발합니다. 물방울이 수증기로 바뀌어 공기 중으로 흩어지기 때문에 컵에 남은 물의 양이 줄어듭니다.',
        structured_answer: null,
        expected_version: 0,
        submit: true,
        media_ids: [],
        request_id: `capture-${Date.now()}`,
      },
    });
    assert(answerResponse.ok(), 'Synthetic answer seed failed');
  } finally {
    await context.close();
  }
}

const SCREENS = {
  'teacher-login': async (page) => {
    await page.goto(`${base}/교사용_프로그램/essay.html`);
    await page.locator('#auth').waitFor({ state: 'visible' });
    await page.locator('#login-form').waitFor({ state: 'visible' });
  },
  'student-login': async (page) => {
    await page.goto(`${base}/학생용_프로그램/essay.html`);
    await page.locator('#auth').waitFor({ state: 'visible' });
    await page.locator('#login-form').waitFor({ state: 'visible' });
  },
  'teacher-dashboard': async (page) => {
    await teacherDashboard(page, currentFixture);
  },
  'teacher-classes': async (page) => {
    await teacherView(page, currentFixture, 'classes', '.roster-row');
  },
  'teacher-problems': async (page) => {
    await teacherView(page, currentFixture, 'problems', '.qtype-config-box, textarea');
  },
  'teacher-assignments': async (page) => {
    await teacherView(page, currentFixture, 'assignments', 'select');
  },
  'teacher-grading': async (page) => {
    await teacherGrading(page, currentFixture);
  },
  'teacher-records': async (page) => {
    await teacherView(page, currentFixture, 'records', 'a.button, .settings-panel');
  },
  'teacher-setup': async (page) => {
    await teacherView(page, currentFixture, 'setup', '#workspace h2');
  },
  'teacher-nav-open': async (page) => {
    await teacherDashboard(page, currentFixture);
    await page.getByRole('button', { name: '수업하기', exact: true }).click();
    await page.locator('#primary-nav-teacher-learn-menu').waitFor({ state: 'visible' });
    await page.waitForTimeout(200);
  },
};

let currentFixture;

(async () => {
  try {
    server = spawn(process.env.PYTHON || 'python', ['-B', 'tests/device_server.py', '--port', port,
      '--results', fixtureDirectory, '--parent-pipe'], { cwd: root, stdio: ['pipe', 'pipe', 'pipe'] });
    let ready = false;
    server.stdout.on('data', data => { if (data.toString().includes('TEST_READY')) ready = true; });
    server.stderr.on('data', data => process.stderr.write(data));
    for (let i = 0; i < 120 && !ready; i++) {
      if (server.exitCode !== null) throw new Error('Test server exited');
      await delay(500);
    }
    assert(ready, 'Test server startup timeout');
    currentFixture = JSON.parse(fs.readFileSync(path.join(fixtureDirectory, 'fixture.json'), 'utf8'));

    browser = await chromium.launch(browserOptions);
    await seedSubmission();
    for (const screen of screens) {
      assert(SCREENS[screen], `Unknown screen: ${screen}`);
      for (const theme of ['light', 'dark']) {
        for (const width of [1280, 390]) {
          const height = width === 390 ? 844 : 900;
          const context = await browser.newContext({
            viewport: { width, height }, locale: 'ko-KR', timezoneId: 'Asia/Seoul',
            isMobile: width === 390, hasTouch: width === 390,
          });
          await context.addInitScript(value => {
            try { localStorage.setItem('thinkgrow-theme', value); } catch (error) {}
          }, theme);
          const page = await context.newPage();
          await SCREENS[screen](page);
          const file = path.join(out, `${screen}-${theme}-${width}.png`);
          await page.screenshot({ path: file, fullPage: true });
          console.log(file);
          await context.close();
        }
      }
    }
  } finally {
    if (browser) await browser.close().catch(() => {});
    if (server && server.exitCode === null) server.stdin.end();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
