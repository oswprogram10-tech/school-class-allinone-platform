// Y2 screenshots: online backup card with synthetic data only (isolated device_server fixture).
// Shots: settings (schedule saved in UTC shows in Korean time), history (25 runs: first 10 + "more" button).
// The cloud backup module is loaded into the LAN page and `api` is replaced with synthetic answers.
// Usage: node tests/capture_backlog_y2.js [screen,screen] [--quick] [--dark]
const { chromium } = require('playwright');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');

const root = path.resolve(__dirname, '..');
const browserOptions = require('./browser_launch_options');
const port = process.env.TEST_PORT || `87${String(Date.now()).slice(-2)}`;
const out = process.env.CAPTURE_OUT || path.join(root, 'tmp', 'screens-backlog-y2');
const fixtureDirectory = process.env.TEST_FIXTURE_DIRECTORY || path.join(__dirname, 'tmp', 'capture-backlog-y2');
const base = `http://127.0.0.1:${port}`;
fs.mkdirSync(out, { recursive: true });
fs.mkdirSync(fixtureDirectory, { recursive: true });
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
const backupSource = fs.readFileSync(path.join(root, 'cloud', 'site', 'cloud-backup-ui.js'), 'utf8');

const POLICY = {
  revision: 3, enabled: true, backup_on_lesson_close: false, schedulable: true,
  schedule: { cadence: 'weekly', timezone: 'UTC', time_of_day: '15:00', weekday: 'mon' },
  retention: { status: 'confirmed', days: 90, basis: '합성 시험 자료', manual_hold: false },
  privacy_basis: { status: 'confirmed', note: '합성 시험 자료' },
  school_confirmation: { status: 'confirmed', source: '합성 시험 자료' },
};
const RUNS = Array.from({ length: 25 }, (_, i) => ({
  run_id: `syn-run-${i}`, idempotency_key: `syn-key-${i}`, status: 'complete', documents: 40 + i, media_objects: i % 4,
  created_at: new Date(Date.UTC(2026, 10, 19, 15, 0) - i * 86400000).toISOString(), source: i % 5 === 0 ? 'lesson-close' : 'manual',
}));
const SYNTHETIC = { 'backup-policy': POLICY, 'backup-runs': RUNS, 'backup-expiry-review': { configured: true, items: [] } };

async function prepare(page, fixture) {
  await page.goto(`${base}/교사용_프로그램/essay.html`);
  await page.locator('#login-form input[name=login]').fill(fixture.teacher.login);
  await page.locator('#login-form input[name=password]').fill(fixture.teacher.password || fixture.teacher.code);
  await page.locator('#login-form button').click();
  await page.locator('#workspace').waitFor({ state: 'visible', timeout: 30000 });
  await page.locator('#auth').waitFor({ state: 'hidden', timeout: 30000 });
  await page.evaluate(({ backupSource, table }) => {
    teacherSetup = { ...(teacherSetup || {}), cloud: { data_access_allowed: true } };
    window.api = async function syntheticApi(route) {
      const key = String(route).split('?')[0];
      return key in table ? JSON.parse(JSON.stringify(table[key])) : {};
    };
    (0, eval)(backupSource + ';window.cloudBackupPanel=cloudBackupPanel;');
    const host = document.querySelector('#workspace');
    host.replaceChildren();
    const page = document.createElement('div');
    host.append(page);
    window.__y2 = window.cloudBackupPanel(page);
  }, { backupSource, table: SYNTHETIC });
  await page.evaluate(() => window.__y2);
  await page.waitForTimeout(500);
}

async function shoot(page, name) {
  if (name === 'settings') {
    assert.equal(await page.locator('select[name="cloudBackupTimezone"]').count(), 0, 'timezone select is gone');
    assert.equal(await page.locator('select[name="cloudBackupTime"] option').count(), 24);
    assert.equal(await page.locator('select[name="cloudBackupTime"]').inputValue(), '00:00', 'UTC 15:00 shows as 00:00');
    assert.equal(await page.locator('select[name="cloudBackupWeekday"]').inputValue(), 'tue', 'weekday moves one day');
    await page.locator('select[name="cloudBackupCadence"]').scrollIntoViewIfNeeded();
    return false;
  }
  const more = page.getByRole('button', { name: /이전 기록 10개 더 보기 \(남은 15개\)/ });
  await more.waitFor({ timeout: 10000 });
  await more.scrollIntoViewIfNeeded();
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
    const only = pick ? pick.split(',') : ['settings', 'history'];
    for (const name of only) {
      for (const width of quick ? [1280] : [1280, 390]) {
        const context = await browser.newContext({
          viewport: { width, height: width === 390 ? 844 : 900 }, locale: 'ko-KR', timezoneId: 'Asia/Seoul',
          colorScheme: dark ? 'dark' : 'light', isMobile: width === 390, hasTouch: width === 390,
        });
        await context.addInitScript(() => { try { localStorage.setItem('thinkgrow-meadow', 'off'); } catch (e) { /* optional */ } });
        const page = await context.newPage();
        page.on('pageerror', error => errors.push(`${name} ${width}: ${error.message}`));
        await prepare(page, fixture);
        const full = await shoot(page, name);
        const file = path.join(out, `Y2-${name}-${dark ? 'dark' : 'light'}-${width}.png`);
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
