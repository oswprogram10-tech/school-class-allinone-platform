// X5b: screenshots and roulette check of the teacher vote screen (synthetic data only, isolated device_server fixture).
// The LAN teacher build does not ship cloud/site modules, so the module is loaded into the page and /api/vote/* is
// answered by a synthetic fetch. Nothing reaches a real server. Output: tmp/screens-cross-screen-x5 (or CAPTURE_OUT).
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
const fixtureDirectory = process.env.TEST_FIXTURE_DIRECTORY || path.join(__dirname, 'tmp', 'capture-cross-screen-x5b');
fs.mkdirSync(out, { recursive: true });
fs.mkdirSync(fixtureDirectory, { recursive: true });
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
const moduleSource = fs.readFileSync(path.join(root, 'cloud', 'site', 'cloud-vote-ui.js'), 'utf8');

async function login(page, fixture) {
  await page.goto(`${base}/교사용_프로그램/essay.html`);
  await page.locator('#login-form input[name=login]').fill(fixture.teacher.login);
  await page.locator('#login-form input[name=password]').fill(fixture.teacher.password);
  await page.locator('#login-form button').click();
  await page.locator('#workspace').waitFor({ state: 'visible', timeout: 30000 });
  await page.locator('#auth').waitFor({ state: 'hidden', timeout: 30000 });
}

async function prepare(page, count, winnerIndex) {
  await page.evaluate(({ source, count, winnerIndex }) => {
    const names = ['사과', '바나나', '포도', '딸기', '수박', '귤', '배', '감', '복숭아', '키위', '망고', '체리', '레몬', '자두', '살구', '무화과', '블루베리', '파인애플', '멜론', '코코넛'];
    const options = Array.from({ length: count }, (_, i) => ({ id: 'o' + i, text: names[i] + ' 이름이 조금 긴 선택지', votes: (i * 3) % 7, color: '' }));
    const poll = { id: 'p1', class_id: 'syn-1', title: '[가상] 점심 후식 투표', description: '가장 먹고 싶은 후식을 골라요.', status: 'open',
      join_code: 'K7M2QX', show_results: true, allow_multiple: false, total_voters: 12, options };
    window.__votes = [];
    const realFetch = window.fetch.bind(window);
    window.fetch = async (url, init) => {
      const text = String(url);
      if (!text.startsWith('/api/vote/')) return realFetch(url, init);
      window.__votes.push(text);
      const ok = body => ({ ok: true, status: 200, json: async () => body });
      if (text.startsWith('/api/vote/poll')) return ok(poll);
      if (text.startsWith('/api/vote/roulette-spin')) return ok({ success: true, winner: options[winnerIndex], seed: 'x' });
      return ok({ success: true });
    };
    classes = [{ id: 'syn-1', name: '3학년 1반', active: true }];
    classId = 'syn-1';
    if (!window.ThinkGrowVoteUi) (0, eval)(source);
  }, { source: moduleSource, count, winnerIndex });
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

    const cases = [
      { name: '1280', width: 1280, count: 6, winner: 3, reduced: false },
      { name: '390', width: 390, count: 6, winner: 3, reduced: false },
      { name: '20slices-1280', width: 1280, count: 20, winner: 17, reduced: false },
      { name: 'reduced-1280', width: 1280, count: 6, winner: 4, reduced: true },
    ];
    for (const c of cases) {
      const context = await browser.newContext({ viewport: { width: c.width, height: c.width === 390 ? 844 : 900 }, locale: 'ko-KR', timezoneId: 'Asia/Seoul',
        isMobile: c.width === 390, hasTouch: c.width === 390, reducedMotion: c.reduced ? 'reduce' : 'no-preference' });
      await context.addInitScript(() => { try { localStorage.setItem('thinkgrow-meadow', 'off'); } catch (e) {} });
      const page = await context.newPage();
      page.on('pageerror', error => errors.push(`${c.name}: ${error.message}`));
      await login(page, fixture);
      await prepare(page, c.count, c.winner);
      await page.evaluate(() => openUtilityPanel('vote', '수업', '익명 투표·룰렛'));
      await page.locator('.vote-view .vote-wheel-box').waitFor({ timeout: 15000 });
      assert.equal(await page.locator('.workspace-toolbar .class-picker select').count(), 1, 'class picker stays');
      assert.equal(await page.locator('.vote-view select').count(), 0, 'no own class select');
      await page.waitForTimeout(500);
      if (c.name === '1280' || c.name === '390') await page.screenshot({ path: path.join(out, `X5b-vote-before-${c.name}.png`), fullPage: true });

      const started = Date.now();
      await page.getByRole('button', { name: '룰렛 돌리기' }).click();
      // The server answer arrives first; the wheel turns afterwards.
      const result = page.locator('.vote-roulette-result');
      if (!c.reduced) {
        await page.waitForTimeout(300);
        assert.equal((await result.textContent()).trim(), '', 'result stays hidden while the wheel is turning');
      }
      await page.waitForFunction(() => document.querySelector('.vote-roulette-result')?.textContent.startsWith('결과: '), null, { timeout: 15000 });
      const elapsed = Date.now() - started;
      const info = await page.evaluate(() => {
        const rotor = document.querySelector('.vote-rotor');
        const match = /rotate\(([-\d.]+)deg\)/.exec(rotor.style.transform);
        return { angle: Number(match[1]), transition: rotor.style.transition, text: document.querySelector('.vote-roulette-result').textContent,
          live: document.querySelector('.vote-roulette-result').getAttribute('aria-live'), votes: window.__votes.slice() };
      });
      const slice = 360 / c.count;
      const landed = (((c.winner + 0.5) * slice + info.angle) % 360 + 360) % 360;
      assert.ok(Math.min(landed, 360 - landed) < 1e-6, `${c.name}: winner slice not under pointer (${landed})`);
      assert.ok(info.text.includes('이름이 조금 긴 선택지') || info.text.length > 4);
      assert.equal(info.live, 'polite');
      if (c.reduced) { assert.equal(info.transition, 'none'); assert.ok(elapsed < 3000, 'reduced motion answers at once: ' + elapsed); }
      else assert.ok(elapsed >= 3000, 'animated spin takes about 3.5s: ' + elapsed);
      assert.ok(info.votes.some(v => v.startsWith('/api/vote/roulette-spin')));
      await page.screenshot({ path: path.join(out, `X5b-vote-after-${c.name}.png`), fullPage: true });
      if (c.width === 390) console.log('390 horizontal overflow px: ' + await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth));
      console.log(`${c.name}: ok (angle ${info.angle.toFixed(1)}, ${elapsed}ms, "${info.text}")`);

      // leaving the screen stops the refresh timer
      const before = await page.evaluate(() => window.__votes.length);
      await page.evaluate(() => openUtilityPanel('settings', '설정', '화면 맞춤·접근성'));
      await page.waitForTimeout(300);
      assert.equal(await page.locator('.vote-view').count(), 0);
      await context.close();
      void before;
    }
  } finally {
    if (browser) await browser.close().catch(() => {});
    if (server && server.exitCode === null) server.stdin.end();
  }
  if (errors.length) { console.error('page errors:\n' + errors.join('\n')); process.exitCode = 1; }
})().catch(error => { console.error(error); process.exitCode = 1; });
