// Capture public-page screenshots for UI-PLT-04.
// Builds the Hosting output with scripts/firebase_prepare.prepare(), serves it
// with python -m http.server, and captures 9 pages x light/dark x 1280/390.
// Playwright only; no production data or network calls.
const { chromium } = require('playwright');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');

const root = path.resolve(__dirname, '..');
const browserOptions = require('./browser_launch_options');
const card = 'UI-PLT-04';
const out = path.join(root, 'docs', 'ui-screens', card);
const dist = path.join(root, 'dist', 'firebase', 'hosting');

function arg(name, fallback) {
  const index = process.argv.indexOf(name);
  return index === -1 ? fallback : process.argv[index + 1];
}

const pages = arg('--pages', 'school-admin,guardian,notifications,downloads,marketplace,offline-register,online-scope,apps,cloud-games')
  .split(',').map(value => value.trim()).filter(Boolean);
const widths = arg('--widths', '1280,390')
  .split(',').map(value => Number(value.trim())).filter(Boolean);
const port = process.env.TEST_PORT || `88${String(Date.now()).slice(-2)}`;
const base = `http://127.0.0.1:${port}`;

function prepare() {
  const result = spawn(process.env.PYTHON || 'python', ['-c',
    'from pathlib import Path; from scripts.firebase_prepare import prepare; '
    + 'prepare(Path("."), Path("dist/firebase"))',
  ], { cwd: root, stdio: 'inherit' });
  return new Promise((resolve, reject) => {
    result.on('exit', code => (code === 0 ? resolve() : reject(new Error(`prepare exited ${code}`))));
  });
}

async function waitForServer() {
  for (let attempt = 0; attempt < 80; attempt++) {
    try {
      const response = await fetch(base + '/school-admin.html');
      if (response.ok) return;
    } catch (error) {
      /* server still starting */
    }
    await new Promise(resolve => setTimeout(resolve, 250));
  }
  throw new Error('Static server did not start');
}

async function main() {
  await prepare();
  assert.ok(fs.existsSync(path.join(dist, 'tokens.css')), 'tokens.css missing from build');
  fs.mkdirSync(out, { recursive: true });

  const server = spawn(process.env.PYTHON || 'python', ['-m', 'http.server', port, '--bind', '127.0.0.1'],
    { cwd: dist, stdio: 'ignore' });
  const browser = await chromium.launch({ ...browserOptions, headless: true });
  try {
    await waitForServer();
    const context = await browser.newContext();
    const page = await context.newPage();
    page.on('pageerror', error => console.warn('page error:', error.message));
    page.on('dialog', dialog => dialog.dismiss());
    await page.route('**/api/**', route => {
      const path = new URL(route.request().url()).pathname;
      // Synthetic empty state: the static build has no API, so answer the
      // marketplace's boot calls instead of letting it bounce to login.
      const stub = {
        '/api/essay/session': { role: 'teacher', name: '합성 교사', email: 'synthetic@example.test' },
        '/api/marketplace/search': { items: [], next_cursor: null },
        '/api/marketplace/payments/config': { enabled: false },
        '/api/marketplace/reports': { reviewer: false },
      };
      if (!stub[path]) return route.continue();
      return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(stub[path]) });
    });
    for (const name of pages) {
      for (const theme of ['light', 'dark']) {
        await context.addInitScript(value => {
          try { localStorage.setItem('thinkgrow-theme', value); } catch (error) { /* storage unavailable */ }
        }, theme);
        for (const width of widths) {
          const height = width === 390 ? 844 : 900;
          await page.setViewportSize({ width, height });
          const response = await page.goto(`${base}/${name}.html`, { waitUntil: 'load' });
          assert.ok(response && response.ok(), `${name}.html did not load`);
          await page.locator('#theme-toggle').waitFor({ timeout: 10000 });
          await page.evaluate(() => document.fonts?.ready);
          await page.waitForTimeout(1200);
          const file = path.join(out, `${name}-${theme}-${width}.png`);
          await page.screenshot({ path: file });
          console.log(file);
        }
      }
    }
  } finally {
    await browser.close();
    server.kill();
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
