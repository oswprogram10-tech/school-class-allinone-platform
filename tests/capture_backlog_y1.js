// Y1 screenshots: teacher app with synthetic data only (isolated device_server fixture).
// Shots: class-create grade select, roster CSV EUC-KR preview, focus mode running / not running,
// classroom-tool timer idle / time up. Cloud-only modules are loaded into the LAN page and `api`
// is replaced with synthetic answers; toolkit requests are intercepted. Nothing reaches a real server.
// Usage: node tests/capture_backlog_y1.js [screen,screen] [--quick] [--dark]
//   screens: class-create, roster-csv, focus-active, focus-idle, timer-idle, timer-done
//   --quick: 1280px only.  --dark: dark colour scheme.
const { chromium } = require('playwright');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');

const root = path.resolve(__dirname, '..');
const browserOptions = require('./browser_launch_options');
const port = process.env.TEST_PORT || `87${String(Date.now()).slice(-2)}`;
const out = process.env.CAPTURE_OUT || path.join(root, 'tmp', 'screens-backlog-y1');
const fixtureDirectory = process.env.TEST_FIXTURE_DIRECTORY || path.join(__dirname, 'tmp', 'capture-backlog-y1');
const base = `http://127.0.0.1:${port}`;
fs.mkdirSync(out, { recursive: true });
fs.mkdirSync(fixtureDirectory, { recursive: true });
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
const focusSource = fs.readFileSync(path.join(root, 'cloud', 'site', 'cloud-class-focus-ui.js'), 'utf8');
const toolkitSource = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-toolkit.js'), 'utf8');

// Synthetic EUC-KR (CP949) CSV: header row and two student rows. Not valid UTF-8.
const EUC_KR_CSV = Buffer.from([0xc0, 0xcc, 0xb8, 0xa7, 0x2c, 0xb9, 0xf8, 0xc8, 0xa3, 0x0a,
  0xc7, 0xd0, 0xbb, 0xfd, 0xb0, 0xa1, 0x2c, 0x31, 0x0a, 0xc7, 0xd0, 0xbb, 0xfd, 0xb3, 0xaa, 0x2c, 0x32, 0x0a]);

const SYNTHETIC = {
  students: [{ id: 's1', login: 'syn-01', number: 1, name: '학생 가' }, { id: 's2', login: 'syn-02', number: 2, name: '학생 나' }],
  'roster-import-preview': {
    total_rows: 2, new_rows: 2, existing_rows: 0, conflict_rows: 0, error_rows: 0,
    mapping: { name: '이름', number: '번호' }, errors: [], preview_digest: 'synthetic',
    preview_rows: [{ line: 2, name: '학생가', number: '1', status: 'new' }, { line: 3, name: '학생나', number: '2', status: 'new' }],
  },
};

function toolkitState(timer) {
  return {
    class_id: 'syn-2', class_name: '3학년 2반', server_now: new Date().toISOString(), timer,
    focus: { active: false, message: '', page_scope: 'all', seconds_left: 0, ends_at: null, revision: 1 },
    board: { strokes: [], revision: 1 },
    picker: { roster: [{ id: 's1', number: '1', name: '학생 가', excluded: false }], excluded_ids: [], last_picked_id: null, revision: 1 },
  };
}
const TIMERS = {
  'timer-idle': { state: 'idle', active: false, duration_seconds: 0, remaining_seconds: 0, seconds_left: 0, ends_at: null, revision: 1 },
  'timer-done': { state: 'running', active: true, duration_seconds: 300, remaining_seconds: 0, seconds_left: 0, ends_at: new Date(Date.now() - 1000).toISOString(), revision: 2 },
};

async function prepare(page, fixture, name) {
  if (name.startsWith('timer-')) {
    await page.route('**/api/essay/toolkit-state*', route => route.fulfill({ contentType: 'application/json', body: JSON.stringify(toolkitState(TIMERS[name])) }));
  }
  await page.goto(`${base}/교사용_프로그램/essay.html`);
  await page.locator('#login-form input[name=login]').fill(fixture.teacher.login);
  await page.locator('#login-form input[name=password]').fill(fixture.teacher.password || fixture.teacher.code);
  await page.locator('#login-form button').click();
  await page.locator('#workspace').waitFor({ state: 'visible', timeout: 30000 });
  await page.locator('#auth').waitFor({ state: 'hidden', timeout: 30000 });
  await page.evaluate(({ focusSource, table, active }) => {
    classes = [{ id: 'syn-1', name: '3학년 1반', active: true, owner: true }, { id: 'syn-2', name: '3학년 2반', active: true, owner: true }];
    classId = 'syn-2';
    isCloudMode = () => true;
    window.api = async function syntheticApi(route) {
      const key = String(route).split('?')[0];
      if (key === 'focus-session-state') {
        return active
          ? { active: true, activity_type: 'custom', activity_title: '조용히 읽기', instruction_note: '25분 동안 읽고 질문은 도움 요청을 눌러요.', ends_at: '14:30' }
          : { active: false };
      }
      return key in table ? JSON.parse(JSON.stringify(table[key])) : {};
    };
    (0, eval)(focusSource);
  }, { focusSource, table: SYNTHETIC, active: name === 'focus-active' });
}

// Returns true when the whole page should be captured, false for a viewport capture.
async function shoot(page, name) {
  if (name === 'class-create' || name === 'roster-csv') {
    await page.evaluate(() => render('classes'));
    await page.locator('#workspace .fold-card').first().waitFor({ timeout: 15000 });
    await page.waitForTimeout(500);
    if (name === 'class-create') {
      await page.locator('details:has(select[name="grade"])').evaluate(node => { node.open = true; });
      const grade = page.locator('select[name="grade"]');
      assert.equal(await grade.locator('option').count(), 7, 'grade select has the blank choice plus grades 1-6');
      await grade.selectOption('3');
    } else {
      await page.locator('summary:has-text("학생 명부 CSV 가져오기")').click();
      await page.locator('input[name="rosterCsv"]').setInputFiles({ name: 'synthetic-euckr.csv', mimeType: 'text/csv', buffer: EUC_KR_CSV });
      await page.locator('[role="status"]:has-text("한글(EUC-KR) 파일로 읽었습니다.")').waitFor({ timeout: 10000 });
      assert.equal(await page.locator('select[name="rosterNameColumn"]').inputValue(), '이름');
      await page.getByRole('button', { name: '명부 미리보기' }).click();
      await page.locator('[role="status"]:has-text("미리보기를 확인한 뒤")').waitFor({ timeout: 10000 });
    }
    return true;
  }
  if (name.startsWith('focus-')) {
    await page.evaluate(() => openUtilityPanel('class-focus', '수업', '수업 집중 모드'));
    await page.locator('.utility-view').first().waitFor({ timeout: 15000 });
    await page.waitForTimeout(700);
    const start = page.getByRole('button', { name: '수업 집중 모드 시작' });
    const end = page.getByRole('button', { name: '수업 집중 모드 종료' });
    assert.equal(await start.isHidden(), name === 'focus-active', `${name}: start button`);
    assert.equal(await end.isHidden(), name === 'focus-idle', `${name}: end button`);
    return true;
  }
  // timer-*: open the classroom tools panel (an overlay, so a viewport capture).
  await page.addScriptTag({ content: toolkitSource });
  await page.evaluate(() => window.EssayToolkit.ready);
  await page.evaluate(() => window.EssayToolkit.open());
  await page.waitForTimeout(700);
  const text = await page.locator('.toolkit-timer-display').innerText();
  assert.equal(text, name === 'timer-idle' ? '05:00' : '시간 끝', `${name}: timer text`);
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
    const pick = args.find(arg => !arg.startsWith('--'));
    const every = ['class-create', 'roster-csv', 'focus-active', 'focus-idle', 'timer-idle', 'timer-done'];
    const only = pick ? pick.split(',') : every;
    for (const name of only) {
      for (const width of quick ? [1280] : [1280, 390]) {
        const context = await browser.newContext({
          viewport: { width, height: width === 390 ? 844 : 900 }, locale: 'ko-KR', timezoneId: 'Asia/Seoul',
          colorScheme: dark ? 'dark' : 'light', isMobile: width === 390, hasTouch: width === 390,
        });
        await context.addInitScript(() => { try { localStorage.setItem('thinkgrow-meadow', 'off'); } catch (e) { /* optional */ } });
        const page = await context.newPage();
        page.on('pageerror', error => errors.push(`${name} ${width}: ${error.message}`));
        await prepare(page, fixture, name);
        const full = await shoot(page, name);
        const file = path.join(out, `Y1-${name}-${dark ? 'dark' : 'light'}-${width}.png`);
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
