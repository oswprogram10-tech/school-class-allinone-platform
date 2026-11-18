// Paper-card scan QR fallback: with no browser BarcodeDetector, the bundled reader loads on demand from the
// same origin, reads a synthetic QR image, and nothing leaves the origin. Synthetic data only.
// Usage: node tests/run_paper_card_qr_fallback.js [--shots]   (PNG shots go to CAPTURE_OUT or tmp/screens-paper-card-qr)
const { chromium } = require('playwright');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');

const root = path.resolve(__dirname, '..');
const browserOptions = require('./browser_launch_options');
const port = process.env.TEST_PORT || `88${String(Date.now()).slice(-2)}`;
const fixtureDirectory = process.env.TEST_FIXTURE_DIRECTORY || path.join(__dirname, 'tmp', 'paper-card-qr');
const out = process.env.CAPTURE_OUT || path.join(root, 'tmp', 'screens-paper-card-qr');
const base = `http://127.0.0.1:${port}`;
const pageUrl = `${base}/교사용_프로그램/paper-card-scan.html`;
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
fs.mkdirSync(fixtureDirectory, { recursive: true });
fs.mkdirSync(out, { recursive: true });

const core = require(path.join(root, '교사용_프로그램', 'paper-card-scan-core.js'));
const ANSWER = core.encodePayload(core.makeAnswerPayload('B'));
const STUDENT = core.encodePayload(core.makeTokenPayload('T'.repeat(24)));
const NEED_STUDENT = () => /학생 카드를 먼저 읽어 주세요/.test(document.querySelector('#scan-status').textContent);
const NEED_SESSION = () => /1단계에서 수업 세션/.test(document.querySelector('#scan-status').textContent);

// Draws the QR with the page's own qrcode.min.js, on a white margin so any reader can find it.
async function qrPng(page, text) {
  const data = await page.evaluate(async text => {
    const holder = document.createElement('div');
    new QRCode(holder, { text, width: 280, height: 280, correctLevel: QRCode.CorrectLevel.M });
    await new Promise(resolve => setTimeout(resolve, 100));
    const source = holder.querySelector('canvas') || holder.querySelector('img');
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = 400;
    const context = canvas.getContext('2d');
    context.fillStyle = '#fff';
    context.fillRect(0, 0, 400, 400);
    context.drawImage(source, 60, 60, 280, 280);
    return canvas.toDataURL('image/png').split(',')[1];
  }, text);
  return Buffer.from(data, 'base64');
}

function track(page) {
  const urls = [];
  page.on('request', request => urls.push(request.url()));
  return urls;
}
const outside = urls => urls.filter(url => !/^(data|blob|about):/.test(url) && new URL(url).origin !== base);
const vendorHits = (urls, name) => urls.filter(url => url.includes('vendor/barcode-detector/' + name));
async function open(page) {
  await page.goto(pageUrl);
  await page.locator('#card-image').waitFor();
}
async function feed(page, png, name) {
  await page.locator('#card-image').setInputFiles({ name, mimeType: 'image/png', buffer: png });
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
    browser = await chromium.launch(browserOptions);

    // 1. No browser detector: the bundled reader loads on first use and reads both card kinds.
    for (const width of [1280, 390]) {
      const context = await browser.newContext({ viewport: { width, height: width === 390 ? 844 : 900 }, locale: 'ko-KR',
        isMobile: width === 390, hasTouch: width === 390 });
      await context.addInitScript(() => { delete window.BarcodeDetector; });
      const page = await context.newPage();
      page.on('pageerror', error => errors.push(`${width}: ${error.message}`));
      const urls = track(page);
      await open(page);
      assert.equal(await page.evaluate(() => typeof window.BarcodeDetector), 'undefined');
      assert.equal(await page.locator('#card-image').isDisabled(), false, 'image input stays on');
      assert.equal(await page.locator('#start-camera').isDisabled(), false, 'camera button stays on');
      assert.match(await page.locator('#support-note').innerText(), /카드 번호를 직접 입력해 주세요/);
      assert.doesNotMatch(await page.locator('body').innerText(), /BarcodeDetector/);
      assert.equal(vendorHits(urls, 'polyfill.js').length, 0, 'nothing is loaded before the first scan');

      await feed(page, await qrPng(page, ANSWER), 'answer.png');
      await page.waitForFunction(NEED_STUDENT, null, { timeout: 30000 });
      await feed(page, await qrPng(page, STUDENT), 'student.png');
      await page.waitForFunction(NEED_SESSION, null, { timeout: 30000 });
      assert.equal(await page.evaluate(() => typeof window.BarcodeDetector), 'function', 'polyfill registered after loading');
      assert.equal(vendorHits(urls, 'polyfill.js').length, 1, 'polyfill script added once');
      assert.equal(vendorHits(urls, 'zxing_reader.wasm').length, 1, 'wasm comes from the same origin');
      assert.deepEqual(outside(urls), [], 'no request leaves the origin');
      assert.equal(urls.filter(url => /jsdelivr/i.test(url)).length, 0);
      const wasm = await page.request.get(`${base}/교사용_프로그램/vendor/barcode-detector/zxing_reader.wasm`);
      assert.equal(wasm.headers()['content-type'], 'application/wasm');
      if (process.argv.includes('--shots')) {
        await feed(page, await qrPng(page, ANSWER), 'answer.png');
        await page.waitForFunction(NEED_STUDENT, null, { timeout: 30000 });
        const section = page.locator('section.card', { has: page.locator('#scan-status') });
        await section.scrollIntoViewIfNeeded();
        const file = path.join(out, `paper-card-qr-fallback-${width}.png`);
        await section.screenshot({ path: file });
        console.log(file);
      }
      console.log(`fallback ok at ${width}`);
      await context.close();
    }

    // 2. Browser detector present: the bundled reader is never requested and the browser one is used.
    {
      const context = await browser.newContext({ locale: 'ko-KR' });
      await context.addInitScript(() => {
        window.BarcodeDetector = class {
          constructor(options) { window.__formats = options.formats; }
          async detect() { return [{ rawValue: '{"v":1,"kind":"answer","answer":"C"}' }]; }
        };
      });
      const page = await context.newPage();
      const urls = track(page);
      await open(page);
      await feed(page, await qrPng(page, ANSWER), 'answer.png');
      await page.waitForFunction(NEED_STUDENT, null, { timeout: 30000 });
      assert.deepEqual(await page.evaluate(() => window.__formats), ['qr_code']);
      assert.equal(vendorHits(urls, '').length, 0, 'no vendor file requested');
      assert.deepEqual(outside(urls), []);
      console.log('native detector path ok');
      await context.close();
    }

    // 3. Reader cannot load: plain-language message, manual input still there.
    {
      const context = await browser.newContext({ locale: 'ko-KR' });
      await context.addInitScript(() => { delete window.BarcodeDetector; });
      await context.route('**/vendor/barcode-detector/polyfill.js', route => route.fulfill({ status: 404, body: 'no' }));
      const page = await context.newPage();
      await open(page);
      await feed(page, await qrPng(page, ANSWER), 'answer.png');
      await page.waitForFunction(() => /QR 인식을 준비하지 못했습니다\. 카드 번호를 직접 입력해 주세요\./.test(document.querySelector('#scan-status').textContent), null, { timeout: 30000 });
      assert.equal(await page.locator('#manual-input').isVisible(), true);
      console.log('load failure message ok');
      await context.close();
    }
    assert.deepEqual(errors, [], 'no page errors');
    console.log('PASS paper card QR fallback');
  } finally {
    if (browser) await browser.close();
    if (server && server.exitCode === null) server.stdin.end();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
