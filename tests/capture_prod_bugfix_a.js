// BUGFIX-A screenshots: teacher app with synthetic data only (isolated device_server fixture).
// The LAN teacher build does not ship the cloud/site modules, so they are loaded into the page
// and `api` is replaced with synthetic answers. Nothing reaches a real server.
const { chromium } = require('playwright');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');

const root = path.resolve(__dirname, '..');
const browserOptions = require('./browser_launch_options');
const port = process.env.TEST_PORT || `88${String(Date.now()).slice(-2)}`;
const base = `http://127.0.0.1:${port}`;
const out = path.join(root, 'docs', 'design', 'screens', 'prod-bugfix-2026-11-18');
const fixtureDirectory = process.env.TEST_FIXTURE_DIRECTORY || path.join(__dirname, 'tmp', 'capture-prod-bugfix-a');
fs.mkdirSync(out, { recursive: true });
fs.mkdirSync(fixtureDirectory, { recursive: true });
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
const modules = ['attendance-teacher', 'guardian-teacher', 'wellbeing', 'ai-tutoring', 'interactive-materials']
  .map(name => fs.readFileSync(path.join(root, 'cloud', 'site', `cloud-${name}-ui.js`), 'utf8'));

const SYNTHETIC = {
  'wellbeing-classes': () => ({ classes: [
    { class_id: 'syn-1', name: '3학년 1반', role: 'owner' }, { class_id: 'syn-2', name: '3학년 2반', role: 'owner' }] }),
  'wellbeing-state': () => ({ class_name: '3학년 2반', notice: '교사가 직접 확인한 기록만 모읍니다.', role: 'owner',
    attention_count: 1, open_case_count: 0, students: [], history: [], retention: {} }),
  attendance: () => ({ students: [
    { student_id: 's1', number: 1, name: '학생 가', status: '', revision: 0 },
    { student_id: 's2', number: 2, name: '학생 나', status: 'present', status_label: '출석', revision: 1 }],
  statuses: [{ value: 'present', label: '출석' }, { value: 'absent', label: '결석' }, { value: 'late', label: '지각' }, { value: 'early', label: '조퇴' }] }),
  students: () => [{ id: 's1', student_id: 's1', number: 1, name: '학생 가' }, { id: 's2', student_id: 's2', number: 2, name: '학생 나' }],
  'guardian/links': () => [],
  'guardian/reports': () => [],
  'interactive-materials': () => [],
  'interactive-material-runs': () => [],
  'ai-tutoring-activities': () => [],
};

async function prepare(page, fixture, state) {
  await page.goto(`${base}/교사용_프로그램/essay.html`);
  await page.locator('#login-form input[name=login]').fill(fixture.teacher.login);
  await page.locator('#login-form input[name=password]').fill(fixture.teacher.password || fixture.teacher.code);
  await page.locator('#login-form button').click();
  await page.locator('#workspace').waitFor({ state: 'visible', timeout: 20000 });
  await page.locator('#auth').waitFor({ state: 'hidden', timeout: 20000 });
  await page.getByRole('heading', { name: '프로그램 전체 현황', exact: true }).waitFor({ timeout: 20000 }).catch(() => {});
  await page.evaluate(sources => {
    const realApi = api;
    window.__synthetic = path => path;
    classes = [{ id: 'syn-1', name: '3학년 1반', active: true }, { id: 'syn-2', name: '3학년 2반', active: true }];
    classId = 'syn-2';
    window.api = async function syntheticApi(route) {
      const key = String(route).split('?')[0];
      const table = window.__table || {};
      if (table[key]) return table[key]();
      return {};
    };
    for (const source of sources) (0, eval)(source);
  }, modules);
  await page.evaluate(table => {
    // Rebuild the lookup inside the page from plain data.
    window.__table = Object.fromEntries(Object.entries(table).map(([key, value]) => [key, () => value]));
  }, Object.fromEntries(Object.entries(SYNTHETIC).map(([key, fn]) => [key, fn()])));
  if (state === 'high-contrast') await page.evaluate(() => document.body.classList.add('theme-high-contrast'));
}

const SCREENS = {
  attendance: async page => { await page.evaluate(() => openUtilityPanel('attendance', '우리 반', '오늘 출결 참고')); await page.locator('.attendance-card').first().waitFor(); },
  guardian: async page => { await page.evaluate(() => openUtilityPanel('guardian-sharing', '우리 반', '보호자 연결·주간 공유')); await page.locator('.guardian-share-card').first().waitFor(); },
  wellbeing: async page => { await page.evaluate(() => openUtilityPanel('wellbeing', '우리 반', '마음 체크인·지원')); await page.locator('.wb-page select').first().waitFor(); },
  tutoring: async page => { await page.evaluate(() => openUtilityPanel('ai-tutoring', '수업하기', 'AI 튜터링')); await page.locator('.tutor-page label select').first().waitFor(); },
  quest: async page => {
    await page.evaluate(() => openUtilityPanel('interactive-materials', '수업하기', '인터랙티브 퀘스트'));
    await page.getByRole('button', { name: '새 퀘스트 만들기' }).click();
    await page.getByText('새 퀘스트 제작').waitFor();
  },
};

(async () => {
  let server, browser;
  try {
    server = spawn(process.env.PYTHON || 'python', ['-B', 'tests/device_server.py', '--port', port,
      '--results', fixtureDirectory, '--parent-pipe'], { cwd: root, stdio: ['pipe', 'pipe', 'pipe'] });
    let ready = false;
    server.stdout.on('data', data => { if (data.toString().includes('TEST_READY')) ready = true; });
    server.stderr.on('data', data => process.stderr.write(data));
    for (let i = 0; i < 600 && !ready; i++) { if (server.exitCode !== null) throw new Error('Test server exited'); await delay(500); }
    assert(ready, 'Test server startup timeout');
    const fixture = JSON.parse(fs.readFileSync(path.join(fixtureDirectory, 'fixture.json'), 'utf8'));
    browser = await chromium.launch(browserOptions);
    const only = process.argv[2] ? process.argv[2].split(',') : Object.keys(SCREENS);
    for (const state of ['meadow-on', 'meadow-off', 'high-contrast']) {
      for (const name of only) {
        for (const width of [1280, 390]) {
          const context = await browser.newContext({ viewport: { width, height: width === 390 ? 844 : 900 }, locale: 'ko-KR', timezoneId: 'Asia/Seoul', isMobile: width === 390, hasTouch: width === 390 });
          await context.addInitScript(value => { try { localStorage.setItem('thinkgrow-meadow', value); } catch (e) {} }, state === 'meadow-on' ? 'on' : 'off');
          const page = await context.newPage();
          page.on('pageerror', error => console.error('pageerror', name, error.message));
          await prepare(page, fixture, state);
          await SCREENS[name](page);
          await page.waitForTimeout(500);
          const file = path.join(out, `A-${name}-${state}-${width}.png`);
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
