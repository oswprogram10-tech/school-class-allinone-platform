// X3 screenshots: the teacher 'today' screen (1280x800, 390x844) and /cloud/site/apps.html.
// Teacher login uses the isolated device_server fixture (synthetic data only).
// Checks: the '지금 처리할 일' card head is inside the first 1280x800 screen, and no page overflows at 390px.
// apps.html is a cloud page; if device_server does not serve it, it is opened as a static file.
// Usage: node tests/capture_cross_screen_x3.js
const { chromium } = require('playwright');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { pathToFileURL } = require('node:url');

const root = path.resolve(__dirname, '..');
const browserOptions = require('./browser_launch_options');
const port = process.env.TEST_PORT || `87${String(Date.now()).slice(-2)}`;
const base = `http://127.0.0.1:${port}`;
const out = process.env.CAPTURE_OUT || path.join(root, 'tmp', 'screens-cross-screen-x3');
const fixtureDirectory = process.env.TEST_FIXTURE_DIRECTORY || path.join(__dirname, 'tmp', 'capture-cross-screen-x3');
fs.mkdirSync(out, { recursive: true });
fs.mkdirSync(fixtureDirectory, { recursive: true });
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));

async function login(page, fixture) {
  await page.goto(`${base}/교사용_프로그램/essay.html`);
  await page.locator('#login-form input[name=login]').fill(fixture.teacher.login);
  await page.locator('#login-form input[name=password]').fill(fixture.teacher.password || fixture.teacher.code);
  await page.locator('#login-form button').click();
  await page.locator('#workspace').waitFor({ state: 'visible', timeout: 30000 });
  await page.locator('#auth').waitFor({ state: 'hidden', timeout: 30000 });
  // The fixture teacher lands on setup first; open the '오늘' screen the way the menu does.
  await page.evaluate(() => render('dashboard'));
  await page.locator('.teacher-site-hero').waitFor({ timeout: 30000 });
  await page.waitForTimeout(1500);
}

(async () => {
  let server, browser, staticServer;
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

    for (const [width, height] of [[1280, 800], [390, 844]]) {
      const context = await browser.newContext({ viewport: { width, height }, locale: 'ko-KR', timezoneId: 'Asia/Seoul', isMobile: width === 390, hasTouch: width === 390 });
      await context.addInitScript(() => { try { localStorage.setItem('thinkgrow-meadow', 'off'); } catch (e) {} });
      const page = await context.newPage();
      page.on('pageerror', error => errors.push(`today ${width}: ${error.message}`));
      await login(page, fixture);
      const file = path.join(out, `X3-today-${width}.png`);
      await page.screenshot({ path: file });
      await page.screenshot({ path: path.join(out, `X3-today-${width}-full.png`), fullPage: true });
      console.log(file);
      const facts = await page.evaluate(() => {
        const heading = Array.from(document.querySelectorAll('.teacher-hero-more h2, .teacher-hero-more h3'))
          .find(node => node.textContent.trim() === '지금 처리할 일');
        const rect = heading && heading.getBoundingClientRect();
        const fold = document.querySelector('.teacher-hero-groups');
        return {
          headBottom: rect ? Math.round(rect.bottom) : null, innerHeight,
          foldOpen: fold ? fold.open : null,
          moreBeforeFold: !!fold && !!(document.getElementById('teacher-hero-more').compareDocumentPosition(fold) & Node.DOCUMENT_POSITION_FOLLOWING),
          overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
          rows: Array.from(document.querySelectorAll('.teacher-hero-row-label')).map(n => n.textContent)
        };
      });
      console.log(`today ${width}x${height}:`, JSON.stringify(facts));
      assert.equal(facts.foldOpen, false, 'menu-group fold starts closed');
      assert.equal(facts.moreBeforeFold, true, 'overview comes before the fold');
      assert.equal(facts.rows[0], '지금 할 일');
      assert(facts.overflow <= 0, `horizontal overflow ${facts.overflow}px at ${width}`);
      if (width === 1280) assert(facts.headBottom !== null && facts.headBottom <= height, `'지금 처리할 일' head not in first screen (bottom ${facts.headBottom})`);
      // A group row opens the fold and scrolls to that group.
      await page.locator('#teacher-hero-row-class').click();
      await page.waitForTimeout(900);
      assert.equal(await page.evaluate(() => document.querySelector('.teacher-hero-groups').open), true, 'group row opens the fold');
      await page.screenshot({ path: path.join(out, `X3-today-${width}-groups.png`) });
      await context.close();
    }

    // Apps list: device_server does not serve cloud/site, so a tiny static server maps
    // /x to cloud/site/x (or the repo root for /학생용_프로그램/theme.js), like the cloud host does.
    let appsUrl = `${base}/apps.html`;
    const served = !!(await fetch(`${base}/cloud/site/apps.html`).then(r => r.ok).catch(() => false));
    const types = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css' };
    staticServer = require('node:http').createServer((req, res) => {
      const name = decodeURIComponent(req.url.split('?')[0]).replace(/^\/+/, '');
      const file = [path.join(root, 'cloud', 'site', name), path.join(root, name)].find(f => f.startsWith(root) && fs.existsSync(f) && fs.statSync(f).isFile());
      if (!file) { res.writeHead(404); res.end(); return; }
      res.writeHead(200, { 'content-type': (types[path.extname(file)] || 'application/octet-stream') + '; charset=utf-8' });
      res.end(fs.readFileSync(file));
    });
    await new Promise(resolve => staticServer.listen(0, '127.0.0.1', resolve));
    appsUrl = `http://127.0.0.1:${staticServer.address().port}/apps.html`;
    console.log(`apps.html not served by device_server (probe ok=${served}); opened through a static server: ${appsUrl}`);
    for (const [width, height, scheme] of [[1280, 800, 'light'], [390, 844, 'light'], [1280, 800, 'dark']]) {
      const context = await browser.newContext({ viewport: { width, height }, locale: 'ko-KR', isMobile: width === 390, colorScheme: scheme });
      await context.addInitScript(value => { try { localStorage.setItem('thinkgrow-theme', value); } catch (e) {} }, scheme);
      const page = await context.newPage();
      page.on('pageerror', error => errors.push(`apps ${width}: ${error.message}`));
      await page.goto(appsUrl);
      await page.waitForTimeout(1200);
      const file = path.join(out, `X3-apps-${width}-${scheme}.png`);
      await page.screenshot({ path: file, fullPage: true });
      console.log(file, 'served=' + served);
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      assert(overflow <= 0, `apps overflow ${overflow}px at ${width}`);
      await context.close();
    }
  } finally {
    if (staticServer) staticServer.close();
    if (browser) await browser.close().catch(() => {});
    if (server && server.exitCode === null) server.stdin.end();
  }
  if (errors.length) { console.error('page errors:\n' + errors.join('\n')); process.exitCode = 1; }
})().catch(error => { console.error(error); process.exitCode = 1; });
