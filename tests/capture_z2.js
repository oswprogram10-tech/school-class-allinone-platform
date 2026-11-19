// Z2 screenshots: 학급 관리 card of the teacher app against the isolated device_server fixture.
// The real LAN routes (class-update, class-archive, archived-classes) run end to end on a synthetic
// database; no real server or production data is reachable.
// Shots: class-manage-open, class-manage-saved, class-manage-archived, records-archive-guide.
// Usage: node tests/capture_z2.js [screen,screen] [--quick] [--dark] [--width=390]
//   --quick: 1280px only.  --dark: dark colour scheme.
const { chromium } = require('playwright');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');

const root = path.resolve(__dirname, '..');
const browserOptions = require('./browser_launch_options');
const port = process.env.TEST_PORT || `87${String(Date.now()).slice(-2)}`;
const out = process.env.CAPTURE_OUT || path.join(root, 'tmp', 'screens-z2');
const fixtureDirectory = process.env.TEST_FIXTURE_DIRECTORY || path.join(__dirname, 'tmp', 'capture-z2');
const base = `http://127.0.0.1:${port}`;
fs.mkdirSync(out, { recursive: true });
fs.mkdirSync(fixtureDirectory, { recursive: true });
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
const newName = width => `합성 저장 시험 학급 ${width}`;

async function prepare(page, fixture) {
  await page.goto(`${base}/교사용_프로그램/essay.html`);
  await page.locator('#login-form input[name=login]').fill(fixture.teacher.login);
  await page.locator('#login-form input[name=password]').fill(fixture.teacher.password || fixture.teacher.code);
  await page.locator('#login-form button').click();
  await page.locator('#workspace').waitFor({ state: 'visible', timeout: 30000 });
  await page.locator('#auth').waitFor({ state: 'hidden', timeout: 30000 });
}

async function noOverflow(page, width, name) {
  const [scroll, inner] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
  assert.ok(scroll <= inner, `${name} ${width}px: horizontal overflow ${scroll} > ${inner}`);
}

async function openClasses(page) {
  await page.evaluate(() => render('classes'));
  await page.locator('summary:has-text("학급 관리")').waitFor({ timeout: 20000 });
}

async function openCard(page) {
  await openClasses(page);
  await page.locator('summary:has-text("학급 관리")').click();
  await page.locator('input[name="manageName"]').waitFor({ timeout: 10000 });
  await page.locator('text=보관된 학급').first().waitFor({ timeout: 10000 });
}

const pickerLabel = page => page.locator('.class-picker select').evaluate(select => select.selectedOptions[0]?.textContent || '');

async function shoot(page, name, width) {
  if (name === 'class-manage-open') {
    await openCard(page);
    // the card is the last one on the screen
    const lastTitle = await page.evaluate(() => {
      const cards = [...document.querySelectorAll('#workspace .workspace-content > section.card')];
      return cards.at(-1)?.querySelector('summary')?.textContent.trim() || '';
    });
    assert.equal(lastTitle, '학급 관리', 'management card is last');
    assert.equal(await page.locator('select[name="manageGrade"] option').allTextContents().then(list => list.join('|')),
      '선택 안 함|초1|초2|초3|초4|초5|초6', 'grade choices are 초1~초6 only');
    await noOverflow(page, width, name);
    return true;
  }
  if (name === 'class-manage-saved') {
    await openCard(page);
    await page.locator('input[name="manageName"]').fill(newName(width));
    await page.locator('select[name="manageGrade"]').selectOption('4');
    await page.locator('input[name="manageSection"]').fill('7');
    await page.getByRole('button', { name: '학급 정보 저장' }).click();
    await page.locator('#notice:has-text("학급 정보를 저장했습니다.")').waitFor({ timeout: 15000 });
    assert.equal(await pickerLabel(page), newName(width), 'top class picker shows the new name');
    await page.locator('summary:has-text("학급 관리")').click();
    assert.equal(await page.locator('input[name="manageName"]').inputValue(), newName(width));
    assert.equal(await page.locator('select[name="manageGrade"]').inputValue(), '4');
    await noOverflow(page, width, name);
    return false;
  }
  if (name === 'class-manage-archived') {
    await openCard(page);
    const before = await pickerLabel(page);
    await page.getByRole('button', { name: '이 학급 보관' }).click();
    await page.locator('#app-dialog[open]').waitFor({ timeout: 10000 });
    await page.locator('#app-dialog-ok').click();
    await page.locator('#notice:has-text("학급을 보관했습니다.")').waitFor({ timeout: 15000 });
    const restore = page.getByRole('button', { name: '복원' }).first();
    await restore.waitFor({ timeout: 15000 });
    assert.ok(await page.locator('summary:has-text("새 학급 만들기")').count(), 'no-class screen shows the create form');
    assert.equal(await page.locator('summary:has-text("학급 관리")').count(), 0, 'no management card without a class');
    await noOverflow(page, width, name);
    await page.screenshot({ path: path.join(out, `Z2-${name}-${dark(page)}-${width}.png`), fullPage: true });
    await restore.click();
    await page.locator('#notice:has-text("학급을 복원했습니다.")').waitFor({ timeout: 15000 });
    assert.equal(await pickerLabel(page), before, 'restored class is selected again');
    await page.locator('summary:has-text("학급 관리")').waitFor({ timeout: 10000 });
    return null;  // already captured
  }
  // records-archive-guide
  await page.evaluate(() => render('records'));
  await page.locator('text=학급 보관·복원은 우리 반 → 학생 명단·로그인 → 학급 관리에서 합니다.').waitFor({ timeout: 20000 });
  assert.equal(await page.getByRole('button', { name: /^선택 학급 보관/ }).count(), 0, 'old archive button is gone');
  assert.equal(await page.getByRole('button', { name: /^보관 학급 복원/ }).count(), 0, 'old restore buttons are gone');
  const open = page.getByRole('button', { name: '학급 관리 열기' });
  await open.scrollIntoViewIfNeeded();
  await noOverflow(page, width, name);
  await page.screenshot({ path: path.join(out, `Z2-${name}-${dark(page)}-${width}.png`), fullPage: false });
  await open.click();
  await page.locator('summary:has-text("학급 관리")').waitFor({ timeout: 20000 });
  assert.ok(await page.locator('summary:has-text("새 학급 만들기")').count(), 'opens the 학생 명단·로그인 screen');
  return null;
}

let colorMode = 'light';
const dark = () => colorMode;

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
    const quick = args.includes('--quick');
    if (args.includes('--dark')) colorMode = 'dark';
    const pick = args.find(arg => !arg.startsWith('--'));
    const every = ['class-manage-open', 'class-manage-saved', 'class-manage-archived', 'records-archive-guide'];
    const only = pick ? pick.split(',') : every;
    const onlyWidth = (args.find(arg => arg.startsWith('--width=')) || '').slice(8);
    for (const name of only) {
      for (const width of onlyWidth ? [Number(onlyWidth)] : quick ? [1280] : [1280, 390]) {
        const context = await browser.newContext({
          viewport: { width, height: width === 390 ? 844 : 900 }, locale: 'ko-KR', timezoneId: 'Asia/Seoul',
          colorScheme: colorMode, isMobile: width === 390, hasTouch: width === 390,
        });
        await context.addInitScript(() => { try { localStorage.setItem('thinkgrow-meadow', 'off'); } catch (e) { /* optional */ } });
        const page = await context.newPage();
        const external = [];
        page.on('pageerror', error => errors.push(`${name} ${width}: ${error.message}`));
        page.on('request', request => { if (!request.url().startsWith(base) && !request.url().startsWith('data:') && !request.url().startsWith('blob:')) external.push(request.url()); });
        await prepare(page, fixture);
        const full = await shoot(page, name, width);
        if (full !== null) {
          const file = path.join(out, `Z2-${name}-${colorMode}-${width}.png`);
          await page.screenshot({ path: file, fullPage: full });
          console.log(file);
        } else console.log(path.join(out, `Z2-${name}-${colorMode}-${width}.png`));
        assert.deepEqual(external, [], `no request left the isolated fixture server: ${external.join(', ')}`);
        await context.close();
      }
    }
  } finally {
    if (browser) await browser.close().catch(() => {});
    if (server && server.exitCode === null) server.stdin.end();
  }
  if (errors.length) { console.error('page errors:\n' + errors.join('\n')); process.exitCode = 1; }
})().catch(error => { console.error(error); process.exitCode = 1; });
