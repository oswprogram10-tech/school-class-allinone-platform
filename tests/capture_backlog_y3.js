// Y3 screenshots: 3-step setup wizard (online and LAN) and the online AI connection card, synthetic data only.
// Shots: online-step1 (details folded), online-step2, online-step3, lan-step3 (key fields), settings-ai (online AI card only).
// Online mode is imitated: THINK_GROW_CLOUD=true, cloud modules eval'd into the LAN page, `api` replaced with synthetic answers.
// Usage: node tests/capture_backlog_y3.js [screen,screen] [--quick] [--dark]
const { chromium } = require('playwright');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');

const root = path.resolve(__dirname, '..');
const browserOptions = require('./browser_launch_options');
const port = process.env.TEST_PORT || `87${String(Date.now()).slice(-2)}`;
const out = process.env.CAPTURE_OUT || path.join(root, 'tmp', 'screens-backlog-y3');
const fixtureDirectory = process.env.TEST_FIXTURE_DIRECTORY || path.join(__dirname, 'tmp', 'capture-backlog-y3');
const base = `http://127.0.0.1:${port}`;
fs.mkdirSync(out, { recursive: true });
fs.mkdirSync(fixtureDirectory, { recursive: true });
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
const read = name => fs.readFileSync(path.join(root, 'cloud', 'site', name), 'utf8');
const networkSource = read('cloud-network-diagnostics-ui.js');
const learningSource = read('cloud-learning-ui.js');

const SETUP = {
  revision: 3, completed: false, measurements: { count: 0 }, policy: { retention: '', approved: false },
  cloud: { data_access_allowed: false, storage_location: '합성 저장소', auth_location: '합성 인증', hosting_location: '합성 호스팅' },
  document: { school: '합성초등학교', devices: { pc: 2, phone: 1, chromebook: 0, tablet: 0 }, device_test: { status: 'not_tested', date: '', notes: '' },
    network: { name: '', status: 'not_tested', date: '', notes: '', tested_devices: 0 }, login_target_seconds: 3, acknowledged: false },
};
const AI = { has_key: true, configured: true, enabled: true, provider_id: 'anthropic', model: 'synthetic-model', revision: 1, policy_approved: false,
  providers: [{ provider_id: 'openai', name: 'OpenAI', has_key: false, default_model: 'gpt-x', model: 'gpt-x' }, { provider_id: 'anthropic', name: 'Claude', has_key: true, default_model: 'claude-x', model: 'synthetic-model' }] };
const TABLE = { 'teacher-setup': SETUP, 'ai-settings': AI, 'ai-providers': AI.providers, policy: {}, 'privacy-requests': [] };

async function prepare(page, fixture, name) {
  await page.goto(`${base}/교사용_프로그램/essay.html`);
  await page.locator('#login-form input[name=login]').fill(fixture.teacher.login);
  await page.locator('#login-form input[name=password]').fill(fixture.teacher.password || fixture.teacher.code);
  await page.locator('#login-form button').click();
  await page.locator('#workspace').waitFor({ state: 'visible', timeout: 30000 });
  await page.locator('#auth').waitFor({ state: 'hidden', timeout: 30000 });
  const online = name !== 'lan-step3';
  await page.evaluate(async ({ online, name, networkSource, learningSource, table }) => {
    document.body.classList.add('teacher-work-view');
    if (online) {
      window.THINK_GROW_CLOUD = true;
      window.api = async function syntheticApi(route) {
        const key = String(route).split('?')[0];
        return key in table ? JSON.parse(JSON.stringify(table[key])) : {};
      };
      (0, eval)(networkSource + ';window.cloudNetworkDiagnosticsPanel=cloudNetworkDiagnosticsPanel;');
    }
    const host = document.querySelector('#workspace');
    host.replaceChildren();
    const page = document.createElement('div');
    page.className = 'workspace-content';
    host.append(page);
    if (name === 'settings-ai') {
      (0, eval)(learningSource.replace('const CloudLearningUI', 'window.CloudLearningUI'));
      const ai = document.createElement('div');
      page.append(ai);
      await window.CloudLearningUI.operationsView(page, { data: document.createElement('div'), ai, records: document.createElement('div') });
      return;
    }
    await onboardingView(page);
    const steps = name === 'online-step2' ? 1 : name.endsWith('step3') ? 2 : 0;
    for (let i = 0; i < steps; i++) { [...page.querySelectorAll('button')].find(b => b.textContent === '다음 단계').click(); await new Promise(r => setTimeout(r, 300)); }
  }, { online, name, networkSource, learningSource, table: TABLE });
  await page.waitForTimeout(500);
}

async function shoot(page, name) {
  if (name === 'online-step1') {
    assert.equal(await page.locator('details.setup-optional').evaluate(d => d.open), false, 'details folded');
    assert.equal(await page.locator('details.setup-optional > summary').innerText(), '기기·학교망 확인 기록 (선택)');
    assert.equal(await page.locator('.setup-progress-text').innerText(), '1 / 3 단계');
  } else if (name === 'online-step3') {
    assert.equal(await page.locator('input[name=aiProviderKey]').count(), 0, 'no key field online');
    assert.match(await page.locator('#workspace').innerText(), /AI 연결됨 · Claude/);
  } else if (name === 'lan-step3') {
    assert.equal(await page.locator('input[name=aiProviderKey]').count(), 1, 'LAN keeps the key field');
  } else if (name === 'settings-ai') {
    assert.equal(await page.getByRole('heading', { name: 'AI 연결 설정' }).count(), 0);
    assert.equal(await page.getByRole('heading', { name: 'AI 연결 상태' }).count(), 1);
    await page.getByRole('heading', { name: 'AI 연결 상태' }).scrollIntoViewIfNeeded();
  }
  return name === 'online-step2' || name === 'online-step3' || name === 'lan-step3' || name === 'online-step1';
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
    const only = pick ? pick.split(',') : ['online-step1', 'online-step2', 'online-step3', 'lan-step3', 'settings-ai'];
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
        const file = path.join(out, `Y3-${name}-${dark ? 'dark' : 'light'}-${width}.png`);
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
