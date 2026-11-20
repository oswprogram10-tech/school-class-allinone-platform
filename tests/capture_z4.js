// Z4 screenshots: 06 학생 현황 card and the SVG score graph of the teacher app against the isolated
// device_server fixture. The roster, submissions, help requests and statistics are overlaid with
// synthetic data through request interception (6 students, partial submissions, 2 help requests);
// nothing real is reachable.
// Shots: dashboard-students, dashboard-students-sorted, stats-svg.
// Usage: node tests/capture_z4.js [screen,screen] [--quick] [--dark] [--width=390]
//   --quick: 1280px light only (ignores --dark).  --dark: dark colour scheme.
const { chromium } = require('playwright');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');

const root = path.resolve(__dirname, '..');
const browserOptions = require('./browser_launch_options');
const port = process.env.TEST_PORT || `87${String(Date.now()).slice(-2)}`;
const out = process.env.CAPTURE_OUT || path.join(root, 'tmp', 'screens-z4');
const fixtureDirectory = process.env.TEST_FIXTURE_DIRECTORY || path.join(__dirname, 'tmp', 'capture-z4');
const base = `http://127.0.0.1:${port}`;
fs.mkdirSync(out, { recursive: true });
fs.mkdirSync(fixtureDirectory, { recursive: true });
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
let colorMode = 'light';

const SYNTH_COUNT = 6;
// Synthetic helps: students index 2 and 4 (numbers 3 and 5).
const HELP_INDEXES = [2, 4];

function roster(fixture) {
  return fixture.students.slice(0, SYNTH_COUNT).map((s, i) => ({ id: s.id, name: `시험 학생 ${String(i + 1).padStart(2, '0')}`, number: String(i + 1) }));
}

async function installRoutes(page, fixture, withStatistics) {
  const students = roster(fixture);
  const json = (route, body) => route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
  await page.route('**/api/essay/students?class_id=*', route => json(route, students));
  await page.route('**/api/essay/help-requests?class_id=*', route => json(route, {
    class_id: fixture.class_id, class_name: '가상 학급',
    items: HELP_INDEXES.map((index, n) => ({
      id: `h${n}`, class_id: fixture.class_id, student_id: students[index].id, student_name: students[index].name,
      context_type: 'assignment', context_title: '증발 설명하기', status: 'requested', active: true, requested_at: '2026-11-19T01:00:00Z',
    })),
  }));
  let call = 0;
  await page.route('**/api/essay/submissions?assignment_id=*', async route => {
    const response = await route.fetch();
    const report = await response.json();
    const order = call++;
    report.students = students.map((s, i) => ({
      student_id: s.id, name: s.name, number: s.number,
      submission_status: (i + order) % 3 === 0 ? 'submitted' : 'not_submitted',
      grading_status: 'ungraded', submitted_at: null,
    }));
    await json(route, report);
  });
  if (withStatistics) {
    const records = [0.4, 0.55, 0.5, 0.75, 0.9].map((ratio, i) => ({
      student_id: students[0].id, student: students[0].name, at: `2026-11-${String(5 + i * 3).padStart(2, '0')}T01:00:00Z`,
      total: Math.round(ratio * 20), maximum: 20, scores: { r1: Math.round(ratio * 20) }, version: i + 1, public: true, feedback: '합성 피드백', level: null,
    }));
    await page.route('**/api/essay/statistics?class_id=*', route => json(route, {
      comparison_rule: '합성 시험 자료입니다.',
      groups: [{ problem: '증발 설명하기', mode: 'score', rubrics: [{ id: 'r1', label: '설명', max_score: 20 }], records, choices: {} }],
    }));
  }
}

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

async function assertSvgColours(page, name) {
  const html = await page.evaluate(() => Array.from(document.querySelectorAll('svg.tg-svg')).map(svg => svg.outerHTML).join('\n'));
  assert.ok(html.length > 0, `${name}: tg svg present`);
  assert.ok(!html.includes('fill="#'), `${name}: no hex fill in SVG`);
  assert.ok(!html.includes('stroke="#'), `${name}: no hex stroke in SVG`);
}

async function openStudents(page) {
  await page.evaluate(() => render('dashboard'));
  await page.locator('.dashboard-student-row').first().waitFor({ timeout: 30000 });
  assert.equal(await page.locator('.dashboard-student-row').count(), SYNTH_COUNT, '06 card has one row per student');
  assert.equal(await page.locator('.dashboard-student-help-badge').count(), HELP_INDEXES.length, 'help badge count matches synthetic data');
}

async function shoot(page, name, width) {
  if (name === 'dashboard-students' || name === 'dashboard-students-sorted') {
    await openStudents(page);
    if (name === 'dashboard-students-sorted') {
      await page.locator('.dashboard-student-sort').selectOption('attention');
      const firstTwo = await page.locator('.dashboard-student-row').evaluateAll(rows => rows.slice(0, 2).map(row => !!row.querySelector('.dashboard-student-help-badge')));
      assert.deepEqual(firstTwo, [true, true], 'helped students come first');
    }
    await assertSvgColours(page, name);
    // The done colour of the bar follows --tg-accent in the current theme.
    const [done, accent] = await page.evaluate(() => {
      const rect = document.querySelector('.dashboard-student-row .tg-svg-done');
      const probe = document.createElement('i');
      probe.style.cssText = 'position:absolute;background-color:var(--tg-accent)';
      document.body.append(probe);
      const accentColour = getComputedStyle(probe).backgroundColor;
      probe.remove();
      return [rect ? getComputedStyle(rect).fill : null, accentColour];
    });
    assert.ok(done, 'a done bar part exists');
    assert.equal(done, accent, `${name} ${colorMode}: bar done colour equals --tg-accent`);
    await page.locator('.dashboard-students-card').scrollIntoViewIfNeeded();
    await noOverflow(page, width, name);
    return;
  }
  // stats-svg
  await page.evaluate(() => render('statistics'));
  await page.locator('select[name="statStudent"] option').nth(1).waitFor({ state: 'attached', timeout: 20000 });
  await page.locator('select[name="statStudent"]').selectOption({ index: 1 });
  await page.locator('svg.tg-svg-line-chart').first().waitFor({ timeout: 15000 });
  assert.equal(await page.locator('svg.tg-svg-line-chart circle').count(), 5, 'five score points');
  assert.equal(await page.locator('canvas').count(), 0, 'no canvas left');
  await assertSvgColours(page, name);
  await page.locator('svg.tg-svg-line-chart').first().scrollIntoViewIfNeeded();
  await noOverflow(page, width, name);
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
    const quick = args.includes('--quick');
    if (args.includes('--dark') && !quick) colorMode = 'dark';
    const pick = args.find(arg => !arg.startsWith('--'));
    const every = ['dashboard-students', 'dashboard-students-sorted', 'stats-svg'];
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
        await installRoutes(page, fixture, name === 'stats-svg');
        await prepare(page, fixture);
        await shoot(page, name, width);
        const file = path.join(out, `Z4-${name}-${colorMode}-${width}.png`);
        await page.screenshot({ path: file, fullPage: false });
        console.log(file);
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
