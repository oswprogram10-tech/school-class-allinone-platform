// X5a: LAN check and screenshots of "함께 탐구실" inside the teacher app (synthetic data, isolated device_server fixture).
// 1) A synthetic teacher signs in; /api/inquiry/* must answer 200 for that session (no extra auth path).
// 2) The old address inquiry.html?activity_id=<id> must open the screen inside the teacher app and clean the address.
// 3) Screenshots at 1280 and 390: activity list and one activity's control room.
// Usage: node tests/capture_cross_screen_x5.js    (output: tmp/screens-cross-screen-x5 or CAPTURE_OUT)
const { chromium } = require('playwright');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');

const root = path.resolve(__dirname, '..');
const browserOptions = require('./browser_launch_options');
const port = process.env.TEST_PORT || `87${String(Date.now()).slice(-2)}`;
const base = `http://127.0.0.1:${port}`;
const out = process.env.CAPTURE_OUT || path.join(root, 'tmp', 'screens-cross-screen-x5');
const fixtureDirectory = process.env.TEST_FIXTURE_DIRECTORY || path.join(__dirname, 'tmp', 'capture-cross-screen-x5');
fs.mkdirSync(out, { recursive: true });
fs.mkdirSync(fixtureDirectory, { recursive: true });
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));

async function login(page, fixture, url) {
  await page.goto(url);
  await page.locator('#login-form input[name=login]').fill(fixture.teacher.login);
  await page.locator('#login-form input[name=password]').fill(fixture.teacher.password || fixture.teacher.code);
  await page.locator('#login-form button').click();
  await page.locator('#workspace').waitFor({ state: 'visible', timeout: 30000 });
  await page.locator('#auth').waitFor({ state: 'hidden', timeout: 30000 });
}

async function post(page, route, body) {
  return page.evaluate(async ([route, body]) => {
    const res = await fetch(route, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    return { status: res.status, data: await res.json().catch(() => ({})) };
  }, [route, body]);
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

    const context = await browser.newContext({ viewport: { width: 1280, height: 900 }, locale: 'ko-KR', timezoneId: 'Asia/Seoul' });
    await context.addInitScript(() => { try { localStorage.setItem('thinkgrow-meadow', 'off'); } catch (e) {} });
    const page = await context.newPage();
    page.on('pageerror', error => errors.push(error.message));
    await login(page, fixture, `${base}/교사용_프로그램/essay.html`);

    // The synthetic teacher has not finished the first-run setup; finish it so the first screen is the normal one.
    const setup = await page.evaluate(async () => (await fetch('/api/essay/teacher-setup')).json());
    const saved = await post(page, '/api/essay/teacher-setup-save', { revision: setup.revision, complete: true,
      document: { ...setup.document, school: '가상 학교', acknowledged: true } });
    assert.equal(saved.status, 200, JSON.stringify(saved.data));

    // 1) LAN: the teacher-app session opens /api/inquiry/*.
    const classes = await page.evaluate(async () => { const r = await fetch('/api/inquiry/classes'); return { status: r.status, body: await r.json().catch(() => null) }; });
    const list = await page.evaluate(async () => { const r = await fetch('/api/inquiry/activities'); return { status: r.status, body: await r.json().catch(() => null) }; });
    console.log(`LAN /api/inquiry/classes -> ${classes.status}, /api/inquiry/activities -> ${list.status}`);
    assert.equal(classes.status, 200, 'LAN inquiry classes request failed');
    assert.equal(list.status, 200, 'LAN inquiry activities request failed');

    // Synthetic activity (stored only in the isolated fixture database).
    const created = await post(page, '/api/inquiry/activity-create', {
      class_id: fixture.class_id, title: '[가상] 물의 증발과 우리 생활', learning_goal: '증발 조건을 탐구한다.', guide: '카드를 쓰고 토의한다.',
      expected_duration: 40, stages: ['문제 탐색', '모둠 토의', '결론 도출'], mission_config: { type: 'none' }, mode: 'standard' });
    assert([200, 201].includes(created.status), JSON.stringify(created.data));
    const activityId = created.data.id || created.data.activity?.id;
    assert(activityId, 'activity id missing: ' + JSON.stringify(created.data));
    await post(page, '/api/inquiry/groups-auto', { activity_id: activityId, group_size: 5, method: 'random' });

    // Menu entry opens the screen inside the teacher app; the class picker stays.
    await page.evaluate(() => openUtilityPanel('inquiry', '수업', '함께 탐구실'));
    await page.locator('.inquiry-view .inq-activity-card').first().waitFor({ timeout: 15000 });
    assert.equal(await page.locator('.workspace-toolbar .class-picker select').count(), 1, 'class picker missing');
    assert.equal(await page.locator('.inquiry-view #classSelect').count(), 0, 'own class select must be gone');
    assert.equal(await page.locator('.inquiry-view [id]:not([id^="inq-"])').count(), 0, 'every id inside the screen carries inq-');
    await page.waitForTimeout(500);
    await page.screenshot({ path: path.join(out, 'X5a-inquiry-list-1280.png'), fullPage: true });
    console.log('list 1280 ok');

    // 2) Old address, signed in: opens the control room of that activity and cleans the address.
    await page.goto(`${base}/교사용_프로그램/inquiry.html?activity_id=${activityId}`);
    await page.locator('.inquiry-view #inq-workspaceSection:not([hidden])').waitFor({ timeout: 30000 });
    const address = await page.evaluate(() => location.pathname + location.search);
    assert(!address.includes('view=') && !address.includes('activity_id'), 'address not cleaned: ' + address);
    await page.waitForTimeout(800);
    await page.screenshot({ path: path.join(out, 'X5a-inquiry-room-1280.png'), fullPage: true });
    console.log('old address -> room ok (' + address + ')');
    await context.close();

    // 3) 390 px: sign in again at phone size.
    const phone = await browser.newContext({ viewport: { width: 390, height: 844 }, locale: 'ko-KR', timezoneId: 'Asia/Seoul', isMobile: true, hasTouch: true });
    await phone.addInitScript(() => { try { localStorage.setItem('thinkgrow-meadow', 'off'); } catch (e) {} });
    const small = await phone.newPage();
    small.on('pageerror', error => errors.push(error.message));
    await login(small, fixture, `${base}/교사용_프로그램/essay.html`);
    await small.evaluate(() => openUtilityPanel('inquiry', '수업', '함께 탐구실'));
    await small.locator('.inquiry-view .inq-activity-card').first().waitFor({ timeout: 15000 });
    await small.waitForTimeout(500);
    await small.screenshot({ path: path.join(out, 'X5a-inquiry-list-390.png'), fullPage: true });
    await small.evaluate(id => { window.__id = id; }, activityId);
    await small.locator('.btn-open-workspace').first().click();
    await small.locator('.inquiry-view #inq-workspaceSection:not([hidden])').waitFor({ timeout: 15000 });
    await small.waitForTimeout(800);
    await small.screenshot({ path: path.join(out, 'X5a-inquiry-room-390.png'), fullPage: true });
    const overflow = await small.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    console.log('390 horizontal overflow px: ' + overflow);
    await phone.close();
  } finally {
    if (browser) await browser.close().catch(() => {});
    if (server && server.exitCode === null) server.stdin.end();
  }
  if (errors.length) { console.error('page errors:\n' + errors.join('\n')); process.exitCode = 1; }
})().catch(error => { console.error(error); process.exitCode = 1; });
