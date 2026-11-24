// X2 screenshots and class-switch check: teacher app with synthetic data only (isolated device_server fixture).
// The LAN teacher build does not ship the cloud/site modules, so they are loaded into the page
// and `api` is replaced with synthetic answers. Nothing reaches a real server.
// Usage: node tests/capture_cross_screen_x2.js [screen,screen] [--quick]
//   --quick: meadow-off at 1280px only (plus the class-switch check).
const { chromium } = require('playwright');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');

const root = path.resolve(__dirname, '..');
const browserOptions = require('./browser_launch_options');
const port = process.env.TEST_PORT || `87${String(Date.now()).slice(-2)}`;
const base = `http://127.0.0.1:${port}`;
const out = process.env.CAPTURE_OUT || path.join(root, 'tmp', 'screens-cross-screen-x2');
const fixtureDirectory = process.env.TEST_FIXTURE_DIRECTORY || path.join(__dirname, 'tmp', 'capture-cross-screen-x2');
fs.mkdirSync(out, { recursive: true });
fs.mkdirSync(fixtureDirectory, { recursive: true });
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
const MODULES = ['class-focus', 'class-points', 'class-showcase', 'seating', 'adaptive-diagnostics', 'ai-tutoring',
  'attendance-teacher', 'guardian-teacher', 'interactive-materials', 'wellbeing'];
const sources = MODULES.map(name => fs.readFileSync(path.join(root, 'cloud', 'site', `cloud-${name}-ui.js`), 'utf8'));

const SYNTHETIC = {
  'wellbeing-classes': { classes: [
    { class_id: 'syn-1', name: '3학년 1반', role: 'owner' }, { class_id: 'syn-2', name: '3학년 2반', role: 'owner' }] },
  'wellbeing-state': { class_name: '3학년 2반', notice: '교사가 직접 확인한 기록만 모읍니다.', role: 'owner',
    attention_count: 1, open_case_count: 0, students: [], history: [], retention: {} },
  attendance: { students: [
    { student_id: 's1', number: 1, name: '학생 가', status: '', revision: 0 },
    { student_id: 's2', number: 2, name: '학생 나', status: 'present', status_label: '출석', revision: 1 }],
  statuses: [{ value: 'present', label: '출석' }, { value: 'absent', label: '결석' }, { value: 'late', label: '지각' }] },
  students: [{ id: 's1', student_id: 's1', number: 1, name: '학생 가' }, { id: 's2', student_id: 's2', number: 2, name: '학생 나' }],
  'guardian/links': [],
  'guardian/reports': [],
  'interactive-materials': [],
  'interactive-material-runs': [],
  'ai-tutoring-activities': [],
  memberships: [],
  'focus-session-state': { active: false },
  'showcase-items': [],
  portfolio: [],
  'adaptive-paths': [],
  'adaptive-path-state': { paths: [], assignments: [], recommendations: [] },
  problems: [],
  curriculum: [],
};

const SCREENS = {
  'class-focus': ['class-focus', '수업', '수업 집중 모드'],
  'class-points': ['points', '우리 반', '학급 포인트'],
  'class-showcase': ['class-showcase', '우리 반', '학급 전시'],
  seating: ['seating', '우리 반', '자리 배치'],
  'adaptive-diagnostics': ['adaptive-diagnostics', '과제·평가', '적응형 진단'],
  'ai-tutoring': ['ai-tutoring', '과제·평가', 'AI 튜터링'],
  attendance: ['attendance', '우리 반', '출결 참고'],
  guardian: ['guardian-sharing', '우리 반', '보호자 연결·주간 공유'],
  quest: ['interactive-materials', '과제·평가', '퀘스트'],
  wellbeing: ['wellbeing', '우리 반', '마음 체크인·지원'],
};

async function prepare(page, fixture, state) {
  await page.goto(`${base}/교사용_프로그램/essay.html`);
  await page.locator('#login-form input[name=login]').fill(fixture.teacher.login);
  await page.locator('#login-form input[name=password]').fill(fixture.teacher.password || fixture.teacher.code);
  await page.locator('#login-form button').click();
  await page.locator('#workspace').waitFor({ state: 'visible', timeout: 30000 });
  await page.locator('#auth').waitFor({ state: 'hidden', timeout: 30000 });
  await page.evaluate(({ sources, table }) => {
    classes = [{ id: 'syn-1', name: '3학년 1반', active: true }, { id: 'syn-2', name: '3학년 2반', active: true }];
    classId = 'syn-2';
    window.__calls = [];
    window.api = async function syntheticApi(route) {
      window.__calls.push(String(route));
      let key = String(route).split('?')[0];
      if (key.startsWith('class-points') && !(key in table)) return { students: [], behaviors: [], rewards: [], ledger: [], settings: {} };
      if (key.startsWith('seating') && !(key in table)) return { layout: null, seats: [], students: [], history: [] };
      return key in table ? JSON.parse(JSON.stringify(table[key])) : {};
    };
    for (const source of sources) (0, eval)(source);
  }, { sources, table: SYNTHETIC });
  if (state === 'high-contrast') await page.evaluate(() => document.body.classList.add('theme-high-contrast'));
}

async function open(page, name) {
  const [kind, group, label] = SCREENS[name];
  await page.evaluate(([kind, group, label]) => openUtilityPanel(kind, group, label), [kind, group, label]);
  await page.locator('.utility-view').first().waitFor({ timeout: 15000 });
  await page.waitForTimeout(700);
}

// Changing the top class picker must reopen the screen (new .utility-view) and keep the picker on the new class.
async function classSwitch(page, name) {
  const picker = page.locator('.workspace-toolbar .class-picker select');
  assert.equal(await picker.count(), 1, `${name}: top class picker missing`);
  await page.evaluate(() => { document.querySelector('.utility-view').dataset.mark = 'old'; window.__calls.length = 0; });
  await picker.selectOption('syn-1');
  await page.locator('.utility-view:not([data-mark])').first().waitFor({ timeout: 15000 });
  const state = await page.evaluate(() => ({ classId, picker: document.querySelector('.class-picker select')?.value,
    calls: window.__calls.slice(), inner: document.querySelectorAll('.utility-view select').length }));
  assert.equal(state.classId, 'syn-1', `${name}: classId not switched`);
  assert.equal(state.picker, 'syn-1', `${name}: picker not on new class`);
  return state;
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
    for (let i = 0; i < 600 && !ready; i++) { if (server.exitCode !== null) throw new Error('Test server exited'); await delay(500); }
    assert(ready, 'Test server startup timeout');
    const fixture = JSON.parse(fs.readFileSync(path.join(fixtureDirectory, 'fixture.json'), 'utf8'));
    browser = await chromium.launch(browserOptions);
    const args = process.argv.slice(2);
    const quick = args.includes('--quick');
    const pick = args.find(arg => !arg.startsWith('--'));
    const only = pick ? pick.split(',') : Object.keys(SCREENS);
    const hc = args.includes('--hc');
    const states = hc ? ['high-contrast'] : quick ? ['meadow-off'] : ['meadow-on', 'meadow-off', 'high-contrast'];
    const widths = quick ? [1280] : [1280, 390];
    for (const state of states) {
      for (const name of only) {
        for (const width of widths) {
          const context = await browser.newContext({ viewport: { width, height: width === 390 ? 844 : 900 }, locale: 'ko-KR', timezoneId: 'Asia/Seoul', isMobile: width === 390, hasTouch: width === 390 });
          await context.addInitScript(value => { try { localStorage.setItem('thinkgrow-meadow', value); } catch (e) {} }, state === 'meadow-on' ? 'on' : 'off');
          const page = await context.newPage();
          page.on('pageerror', error => errors.push(`${name} ${state} ${width}: ${error.message}`));
          await prepare(page, fixture, state);
          await open(page, name);
          const file = path.join(out, `X2-${name}-${state}-${width}.png`);
          await page.screenshot({ path: file, fullPage: true });
          console.log(file);
          if (state === states[0] && width === widths[0]) {
            const result = await classSwitch(page, name);
            console.log(`switch ${name}: ok, inner selects=${result.inner}, calls=${result.calls.slice(0, 4).join(' | ')}`);
          }
          await context.close();
        }
      }
    }
  } finally {
    if (browser) await browser.close().catch(() => {});
    if (server && server.exitCode === null) server.stdin.end();
  }
  if (errors.length) { console.error('page errors:\n' + errors.join('\n')); process.exitCode = 1; }
})().catch(error => { console.error(error); process.exitCode = 1; });
