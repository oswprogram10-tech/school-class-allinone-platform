// Z5 behaviour check and screenshots: seating drag and drop in the teacher app, against the isolated
// device_server fixture. The cloud-only seating module is loaded into the LAN page and `api` is
// replaced with synthetic answers (3 rows x 4 cols, one blocked seat, 5 students); nothing real is
// reachable. Every request must go to the local fixture server, and none to a seating-* endpoint.
// Checks: mouse drag (1280px), touch drag and tap (390px, hasTouch), keyboard (Tab, Enter), blocked
// seat refusal, save payload, no page-wide horizontal overflow, vertical scroll still works.
// Shots: seating-grid, seating-dragging, seating-unseated-390.
// Usage: node tests/capture_z5.js [--dark]
const { chromium } = require('playwright');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const assert = require('node:assert/strict');

const root = path.resolve(__dirname, '..');
const browserOptions = require('./browser_launch_options');
const port = process.env.TEST_PORT || `87${String(Date.now()).slice(-2)}`;
const out = process.env.CAPTURE_OUT || path.join(os.tmpdir(), 'screens-z5');
const fixtureDirectory = process.env.TEST_FIXTURE_DIRECTORY || path.join(os.tmpdir(), 'capture-z5-fixture');
const base = `http://127.0.0.1:${port}`;
fs.mkdirSync(out, { recursive: true });
fs.mkdirSync(fixtureDirectory, { recursive: true });
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
const seatingSource = fs.readFileSync(path.join(root, 'cloud', 'site', 'cloud-seating-ui.js'), 'utf8');

const STATE = {
  role: 'teacher', class_id: 'syn-1', class_name: '3학년 1반', revision: 4, randomized: false,
  layout: { rows: 3, cols: 4, blocked: ['3-4'] },
  assignments: [{ student_id: 's1', row: 1, col: 1 }, { student_id: 's2', row: 1, col: 2 }],
  groups: [{ id: 'g1', name: '1모둠', student_ids: ['s1'] }],
  roster: [
    { student_id: 's1', number: '1', name: '가나' }, { student_id: 's2', number: '2', name: '다라' },
    { student_id: 's3', number: '3', name: '마바' }, { student_id: 's4', number: '4', name: '사아' },
    { student_id: 's5', number: '5', name: '자차' },
  ],
  history: [],
};

async function prepare(page, fixture) {
  await page.goto(`${base}/교사용_프로그램/essay.html`);
  await page.locator('#login-form input[name=login]').fill(fixture.teacher.login);
  await page.locator('#login-form input[name=password]').fill(fixture.teacher.password || fixture.teacher.code);
  await page.locator('#login-form button').click();
  await page.locator('#workspace').waitFor({ state: 'visible', timeout: 30000 });
  await page.locator('#auth').waitFor({ state: 'hidden', timeout: 30000 });
  await page.evaluate(({ source, state }) => {
    classes = [{ id: 'syn-1', name: '3학년 1반', active: true, owner: true }];
    classId = 'syn-1';
    isCloudMode = () => true;
    window.__saved = [];
    window.api = async function syntheticApi(route, data) {
      const key = String(route).split('?')[0];
      if (key === 'seating-state') return JSON.parse(JSON.stringify(state));
      if (key === 'seating-save') { window.__saved.push(data); return { status: 'saved' }; }
      return {};
    };
    (0, eval)(source);
  }, { source: seatingSource, state: STATE });
  await page.evaluate(() => openUtilityPanel('seating', '수업하기', '자리 배치'));
  await page.locator('.seating-chip-student').first().waitFor({ timeout: 15000 });
}

const chipOf = (page, text) => page.locator('.seating-chip-student', { hasText: text });
const seat = (page, key) => page.locator(`.seating-seat[data-seat="${key}"]`);
const zone = page => page.locator('.seating-unseated');

async function seatsByName(page) {
  return page.evaluate(() => {
    const out = {};
    document.querySelectorAll('.seating-seat[data-seat]').forEach(cellNode => {
      cellNode.querySelectorAll('.seating-chip-student').forEach(c => { out[c.textContent.replace(/^\d+번 /, '')] = cellNode.getAttribute('data-seat'); });
    });
    document.querySelectorAll('.seating-unseated .seating-chip-student').forEach(c => { out[c.textContent.replace(/^\d+번 /, '')] = ''; });
    return out;
  });
}

async function saved(page) {
  await page.getByRole('button', { name: '좌석표 저장' }).click();
  await page.waitForFunction(() => window.__saved.length > 0);
  const data = await page.evaluate(() => window.__saved.splice(0).pop());
  assert.equal(data.class_id, 'syn-1');
  assert.equal(data.expected_revision, 4);
  return Object.fromEntries(data.assignments.map(item => [item.student_id, `${item.row}-${item.col}`]));
}

async function noOverflow(page, width, name) {
  const [scroll, inner] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
  assert.ok(scroll <= inner, `${name} ${width}px: horizontal overflow ${scroll} > ${inner}`);
}

async function center(locator) {
  await locator.evaluate(node => node.scrollIntoView({ block: 'center', inline: 'center' }));
  const box = await locator.boundingBox();
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
}

// Pointer drag with real mouse events (1280px).
async function mouseDrag(page, from, to, { hold = false } = {}) {
  const a = await center(from);
  await page.mouse.move(a.x, a.y);
  await page.mouse.down();
  await page.mouse.move(a.x + 8, a.y + 8, { steps: 3 });
  const b = await center(to);
  await page.mouse.move(b.x, b.y, { steps: 8 });
  if (hold) return;
  await page.mouse.up();
}

// Touch drag: dispatch touch pointer events through the DevTools protocol.
async function touchDrag(page, client, from, to) {
  const a = await center(from);
  await client.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: a.x, y: a.y }] });
  await client.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: a.x + 10, y: a.y + 4 }] });
  const b = await center(to);
  await client.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: b.x, y: b.y }] });
  await client.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
}

async function dismissNotice(page) {
  const dialog = page.locator('#app-notice-dialog[open] .app-notice-confirm');
  await dialog.waitFor({ timeout: 5000 });
  await dialog.click();
}

async function run1280(page, dark) {
  const tag = dark ? 'dark' : 'light';
  assert.equal(await page.locator('details.seating-fold').evaluate(node => node.open), false, 'select list is folded');
  assert.equal(await page.locator('.seating-fold > summary').innerText(), '목록으로 고르기');
  assert.equal(await page.locator('.seating-chip-student').first().evaluate(node => getComputedStyle(node).touchAction), 'none', 'chip touch-action');
  await page.screenshot({ path: path.join(out, `Z5-seating-grid-${tag}-1280.png`), fullPage: true });

  // Unseated -> 1-1 (occupied by s1): swap, s1 becomes unseated.
  await mouseDrag(page, chipOf(page, '마바'), seat(page, '1-1'));
  assert.deepEqual(await seatsByName(page), { 가나: '', 다라: '1-2', 마바: '1-1', 사아: '', 자차: '' });
  // 1-1 -> 1-2 (occupied): swap.
  await mouseDrag(page, chipOf(page, '마바'), seat(page, '1-2'));
  assert.deepEqual(await seatsByName(page), { 가나: '', 다라: '1-1', 마바: '1-2', 사아: '', 자차: '' });
  // Dragging screenshot (button held over a seat).
  await mouseDrag(page, chipOf(page, '사아'), seat(page, '2-2'), { hold: true });
  assert.equal(await page.locator('.seating-drag-ghost').count(), 1, 'ghost while dragging');
  assert.ok(await seat(page, '2-2').evaluate(node => node.classList.contains('is-drop-target')), 'target highlighted');
  await page.screenshot({ path: path.join(out, `Z5-seating-dragging-${tag}-1280.png`) });
  await page.mouse.up();
  assert.equal((await seatsByName(page)).사아, '2-2');
  assert.equal(await page.locator('.seating-drag-ghost').count(), 0, 'ghost removed');
  // Blocked seat is refused.
  await mouseDrag(page, chipOf(page, '자차'), seat(page, '3-4'));
  await dismissNotice(page);
  assert.equal((await seatsByName(page)).자차, '', 'blocked seat refused');
  // Back to the unseated zone.
  await mouseDrag(page, chipOf(page, '사아'), zone(page));
  assert.equal((await seatsByName(page)).사아, '');
  assert.deepEqual(await saved(page), { s2: '1-1', s3: '1-2' }, 'save payload');
  await noOverflow(page, 1280, 'seating');
}

async function runKeyboard(page) {
  // Tab to a chip, Enter picks it; Tab to a seat, Enter places it.
  await chipOf(page, '자차').focus();
  await page.keyboard.press('Enter');
  assert.equal(await chipOf(page, '자차').getAttribute('aria-pressed'), 'true');
  assert.match(await page.locator('.seating-live').innerText(), /5번 자차 선택됨\. 옮길 좌석을 누르세요\. Esc로 취소\./);
  await page.keyboard.press('Escape');
  assert.equal(await chipOf(page, '자차').getAttribute('aria-pressed'), 'false', 'Esc cancels');
  await chipOf(page, '자차').focus();
  await page.keyboard.press('Space');
  assert.equal(await chipOf(page, '자차').getAttribute('aria-pressed'), 'true');
  // Walk forward with Tab until a seat cell has focus, then check it is the cell that gets Enter.
  await seat(page, '2-1').focus();
  await page.keyboard.press('Enter');
  assert.equal((await seatsByName(page)).자차, '2-1');
  assert.match(await page.locator('.seating-live').innerText(), /5번 자차 → 2행 1열/);
  // After a placement the focus stays on the moved student's chip (the board is redrawn).
  assert.equal(await page.evaluate(() => document.activeElement.getAttribute('data-student')), 's5', 'focus kept on the chip');
  // Every seat is a keyboard-reachable control.
  assert.equal(await page.locator('.seating-seat[role="button"][tabindex="0"]').count(), 12, 'all seats focusable');
  // Tab from the Enter-picked flow: chip, then seats are reached by Tab alone.
  await chipOf(page, '마바').focus();
  await page.keyboard.press('Enter');
  let reached = null;
  for (let i = 0; i < 40 && reached === null; i += 1) {
    await page.keyboard.press('Tab');
    reached = await page.evaluate(() => { const a = document.activeElement; return a.getAttribute('data-seat') === '1-3' ? '1-3' : null; });
  }
  assert.equal(reached, '1-3', 'Tab reaches seat 1-3');
  await page.keyboard.press('Enter');
  assert.equal((await seatsByName(page)).마바, '1-3', 'Tab then Enter places');
  assert.deepEqual(await saved(page), { s1: '1-1', s2: '1-2', s3: '1-3', s5: '2-1' }, 'keyboard save payload');
}

async function run390(page, context, dark) {
  const tag = dark ? 'dark' : 'light';
  const client = await context.newCDPSession(page);
  await noOverflow(page, 390, 'seating initial');
  // Vertical scroll is not blocked when not dragging: touch scroll on a seat cell area moves the page.
  const before = await page.evaluate(() => window.scrollY);
  // A finger swipe that starts on an empty seat (not on a chip) must scroll the page.
  await page.evaluate(() => window.scrollTo(0, 0));
  const box = await seat(page, '1-3').boundingBox();
  const sx = box.x + box.width / 2, sy = box.y + box.height / 2;
  await client.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: sx, y: sy }] });
  for (let i = 1; i <= 10; i += 1) {
    await client.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: sx, y: sy - i * 12 }] });
    await delay(16);
  }
  await client.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
  await delay(300);
  const after = await page.evaluate(() => window.scrollY);
  assert.ok(after > before, `vertical scroll works (${before} -> ${after})`);
  await page.evaluate(() => window.scrollTo(0, 0));
  assert.equal(await page.locator('.seating-grid').evaluate(node => getComputedStyle(node).touchAction), 'pan-x pan-y');
  // Unseated zone is sticky at the bottom, at most 40vh.
  const zoneStyle = await zone(page).evaluate(node => { const s = getComputedStyle(node); return { position: s.position, bottom: s.bottom, max: parseFloat(s.maxHeight), h: node.getBoundingClientRect().height }; });
  assert.equal(zoneStyle.position, 'sticky');
  assert.ok(zoneStyle.max <= 844 * 0.4 + 1, 'max-height 40vh');
  assert.ok(zoneStyle.h <= 844 * 0.4 + 1, 'unseated zone height within 40vh');
  assert.equal(await seat(page, '1-1').evaluate(node => node.getBoundingClientRect().width >= 60), true, 'seat min width 64px (minus border)');
  await page.screenshot({ path: path.join(out, `Z5-seating-unseated-390-${tag}.png`) });

  // Touch tap then tap.
  await chipOf(page, '마바').tap();
  assert.equal(await chipOf(page, '마바').getAttribute('aria-pressed'), 'true');
  await seat(page, '1-3').locator('.seating-seat-label').tap();
  assert.equal((await seatsByName(page)).마바, '1-3', 'tap-tap places');
  // Touch drag from the unseated zone onto an occupied seat (swap) at 390px.
  await touchDrag(page, client, chipOf(page, '사아'), seat(page, '1-1'));
  await delay(200);
  assert.deepEqual(await seatsByName(page), { 가나: '', 다라: '1-2', 마바: '1-3', 사아: '1-1', 자차: '' }, 'touch drag swaps');
  // Touch drag onto the blocked seat is refused.
  await touchDrag(page, client, chipOf(page, '자차'), seat(page, '3-4'));
  await dismissNotice(page);
  assert.equal((await seatsByName(page)).자차, '', 'blocked refused on touch');
  assert.deepEqual(await saved(page), { s2: '1-2', s3: '1-3', s4: '1-1' }, 'touch save payload');
  await noOverflow(page, 390, 'seating after moves');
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
    const dark = process.argv.includes('--dark');
    for (const mode of ['1280', '1280-keyboard', '390']) {
      const mobile = mode === '390';
      const context = await browser.newContext({
        viewport: { width: mobile ? 390 : 1280, height: mobile ? 844 : 900 }, locale: 'ko-KR', timezoneId: 'Asia/Seoul',
        colorScheme: dark ? 'dark' : 'light', isMobile: mobile, hasTouch: mobile,
      });
      await context.addInitScript(() => { try { localStorage.setItem('thinkgrow-meadow', 'off'); } catch (e) { /* optional */ } });
      const page = await context.newPage();
      const foreign = [], seatingCalls = [];
      page.on('request', request => {
        const url = new URL(request.url());
        if (!['127.0.0.1', 'localhost'].includes(url.hostname) && !['data:', 'blob:'].includes(url.protocol)) foreign.push(request.url());
        if (/\/api\/essay\/seating-/.test(url.pathname)) seatingCalls.push(url.pathname);
      });
      page.on('pageerror', error => errors.push(`${mode}: ${error.message}`));
      await prepare(page, fixture);
      if (mode === '1280') await run1280(page, dark);
      else if (mode === '1280-keyboard') await runKeyboard(page);
      else await run390(page, context, dark);
      assert.deepEqual(foreign, [], `${mode}: no request leaves the local fixture server`);
      assert.deepEqual(seatingCalls, [], `${mode}: no seating request reaches a server`);
      console.log(`ok ${mode}`);
      await context.close();
    }
    console.log('screens in ' + out);
  } finally {
    if (browser) await browser.close().catch(() => {});
    if (server && server.exitCode === null) server.stdin.end();
  }
  if (errors.length) { console.error('page errors:\n' + errors.join('\n')); process.exitCode = 1; }
})().catch(error => { console.error(error); process.exitCode = 1; });
