// Z3 screenshots: 관찰 기록 입력 forms of the teacher app against the isolated device_server fixture.
// The real LAN routes (observation-create, growth-timeline) run end to end on a synthetic
// database; no real server or production data is reachable.
// Shots: timeline-form, timeline-after-save, roster-form.
// Usage: node tests/capture_z3.js [screen,screen] [--quick] [--dark] [--width=390]
//   --quick: 1280px only.  --dark: dark colour scheme.
const { chromium } = require('playwright');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');

const root = path.resolve(__dirname, '..');
const browserOptions = require('./browser_launch_options');
const port = process.env.TEST_PORT || `87${String(Date.now()).slice(-2)}`;
const out = process.env.CAPTURE_OUT || path.join(root, 'tmp', 'screens-z3');
const fixtureDirectory = process.env.TEST_FIXTURE_DIRECTORY || path.join(__dirname, 'tmp', 'capture-z3');
const base = `http://127.0.0.1:${port}`;
fs.mkdirSync(out, { recursive: true });
fs.mkdirSync(fixtureDirectory, { recursive: true });
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));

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

const studentIndex = width => (width === 390 ? 1 : 0);

async function openTimeline(page, fixture, width) {
  await page.evaluate(() => render('stage4'));
  await page.locator('select[name="tl_student"] option').nth(1).waitFor({ state: 'attached', timeout: 20000 });
  const student = fixture.students[studentIndex(width)];
  await page.locator('select[name="tl_student"]').selectOption(student.id);
  await page.locator('summary:has-text("관찰 기록 쓰기")').first().click();
  await page.locator('textarea[name^="observationNote"]').waitFor({ timeout: 10000 });
  return student;
}

async function saveObservation(page, note, standard, isPublic) {
  await page.locator('textarea[name^="observationNote"]').fill(note);
  await page.locator('input[name^="observationStandard"]').fill(standard);
  const box = page.locator('input[name^="observationPublic"]');
  assert.equal(await box.isChecked(), false, 'public check is off by default');
  if (isPublic) await box.check();
  await page.getByRole('button', { name: '관찰 기록 저장' }).click();
  await page.locator(`#notice:has-text("${isPublic ? '학생·보호자에게 공개됩니다' : '교사만 볼 수 있습니다'}")`).waitFor({ timeout: 15000 });
}

async function contrastOf(page, selector) {
  return page.locator(selector).first().evaluate(node => {
    const parse = text => { const m = text.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,\/]+/).filter(Boolean).map(Number); return { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 }; };
    const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b); };
    let back = { r: 255, g: 255, b: 255 };
    const chain = [];
    for (let n = node; n; n = n.parentElement) chain.push(n);
    for (const n of chain.reverse()) {
      const c = parse(getComputedStyle(n).backgroundColor);
      if (c && c.a > 0) back = { r: c.r * c.a + back.r * (1 - c.a), g: c.g * c.a + back.g * (1 - c.a), b: c.b * c.a + back.b * (1 - c.a) };
    }
    const fore = parse(getComputedStyle(node).color);
    const blend = { r: fore.r * fore.a + back.r * (1 - fore.a), g: fore.g * fore.a + back.g * (1 - fore.a), b: fore.b * fore.a + back.b * (1 - fore.a) };
    const a = lum(blend), b = lum(back);
    return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
  });
}

async function shoot(page, name, width, fixture) {
  if (name === 'timeline-form') {
    await openTimeline(page, fixture, width);
    assert.equal(await page.locator('input[name^="observationPublic"]').isChecked(), false);
    const holder = page.locator('textarea[name^="observationNote"]');
    await holder.scrollIntoViewIfNeeded();
    await noOverflow(page, width, name);
    return false;
  }
  if (name === 'timeline-after-save') {
    await openTimeline(page, fixture, width);
    await saveObservation(page, `합성 관찰 비공개 ${width}: 모둠 토의에서 친구 의견을 정리해 말함`, '[4국01-01]', false);
    await saveObservation(page, `합성 관찰 공개 ${width}: 자료를 비교해 차이를 설명함`, '', true);
    await page.locator('span.badge:text-is("학생·보호자 공개")').first().waitFor({ timeout: 15000 });
    assert.equal(await page.locator('span.badge:text-is("교사만")').count(), 1, 'one 교사만 badge');
    assert.equal(await page.locator('span.badge:text-is("학생·보호자 공개")').count(), 1, 'one 공개 badge');
    assert.equal(await page.locator('span.badge:has-text("성취기준 [4국01-01]")').count(), 1, 'standard badge');
    await page.locator('span.badge:has-text("교사 관찰: 2건")').waitFor({ timeout: 10000 });
    await page.locator('span.badge:text-is("교사만")').first().scrollIntoViewIfNeeded();
    for (const selector of ['.tl-summary', '.tl-item-summary', '.tl-item span.badge', '.s4-moe', '.s4-moe-note', '.s4-moe a']) {
      const ratio = await contrastOf(page, selector);
      assert.ok(ratio >= 4.5, `${name} ${width}px ${colorMode}: ${selector} contrast ${ratio.toFixed(2)} < 4.5`);
    }
    assert.ok(!(await page.locator('text=/verified/').count()), 'no raw English status');
    await page.locator('text=확인 상태: 확인됨').first().waitFor({ timeout: 5000 });
    await page.locator('.s4-moe').scrollIntoViewIfNeeded();
    await noOverflow(page, width, name);
    return false;
  }
  // roster-form
  await page.evaluate(() => render('classes'));
  const manage = page.locator('details.roster-manage').nth(studentIndex(width));
  await manage.locator('summary').waitFor({ timeout: 20000 });
  await manage.locator('summary').click();
  await manage.getByRole('button', { name: '관찰 기록 쓰기' }).click();
  await manage.locator('textarea[name^="observationNote"]').waitFor({ timeout: 10000 });
  assert.equal(await page.locator('textarea[name^="observationNote"]').count(), 1, 'only the opened student has a form (lazy)');
  assert.match(await manage.locator('.observation-form-student').textContent(), /학생 관찰 기록$/);
  await saveObservation(page, `합성 명단 관찰 ${width}`, '', false);
  await page.locator('#notice:has-text("성장 기록·생기부 → 근거 타임라인에서 볼 수 있습니다.")').waitFor({ timeout: 10000 });
  await manage.getByRole('button', { name: '관찰 기록 쓰기' }).click();
  assert.equal(await manage.locator('.roster-observation').isHidden(), true, 'second click folds the form');
  await manage.getByRole('button', { name: '관찰 기록 쓰기' }).click();
  await manage.locator('textarea[name^="observationNote"]').scrollIntoViewIfNeeded();
  await noOverflow(page, width, name);
  return false;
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
    const every = ['timeline-form', 'timeline-after-save', 'roster-form'];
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
        const full = await shoot(page, name, width, fixture);
        if (full !== null) {
          const file = path.join(out, `Z3-${name}-${colorMode}-${width}.png`);
          await page.screenshot({ path: file, fullPage: full });
          console.log(file);
        } else console.log(path.join(out, `Z3-${name}-${colorMode}-${width}.png`));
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
