// Edge CDP fallback for tests/capture_public_screens.js when Playwright is not
// installed. Serves the isolated dist/firebase/hosting build and captures
// 9 public pages x light/dark x 1280/390. Synthetic/empty API states only.
const { spawn } = require('node:child_process');
const { existsSync, mkdirSync, mkdtempSync, readFileSync } = require('node:fs');
const { tmpdir } = require('node:os');
const { join, resolve } = require('node:path');

const root = resolve(__dirname, '..');

function arg(name, fallback) {
  const index = process.argv.indexOf(name);
  return index === -1 ? fallback : process.argv[index + 1];
}
const card = arg('--card', 'UI-PLT-04');
const output = join(root, 'docs', 'ui-screens', card);
const dist = join(root, 'dist', 'firebase', 'hosting');
const edge = join(process.env['ProgramFiles(x86)'] || 'C:/Program Files (x86)',
  'Microsoft/Edge/Application/msedge.exe');
const port = process.env.TEST_PORT || String(8960 + Math.floor(Math.random() * 30));
const base = `http://127.0.0.1:${port}`;

const selected = arg('--pages', 'school-admin,guardian,notifications,downloads,marketplace,offline-register,online-scope,apps,cloud-games')
  .split(',').map(value => value.trim()).filter(Boolean);
const widths = arg('--widths', '1280,390')
  .split(',').map(value => Number(value.trim())).filter(Boolean);

const sleep = ms => new Promise(resolveSleep => setTimeout(resolveSleep, ms));

function run(command, args, options) {
  return new Promise((resolveRun, reject) => {
    const child = spawn(command, args, options);
    child.on('error', reject);
    child.on('exit', code => (code === 0 ? resolveRun(child) : reject(new Error(`${command} exited ${code}`))));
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
    await sleep(250);
  }
  throw new Error('Static server did not start');
}

async function main() {
  mkdirSync(output, { recursive: true });
  await run(process.env.PYTHON || 'python', ['-c',
    'from pathlib import Path; from scripts.firebase_prepare import prepare; '
    + 'prepare(Path("."), Path("dist/firebase"))'], { cwd: root, stdio: 'inherit' });
  if (!existsSync(join(dist, 'tokens.css'))) throw new Error('tokens.css missing from build');

  const server = spawn(process.env.PYTHON || 'python',
    ['-m', 'http.server', port, '--bind', '127.0.0.1'], { cwd: dist, stdio: 'ignore' });
  const profile = mkdtempSync(join(tmpdir(), 'thinkgrow-public-capture-'));
  let browser, ws;
  let id = 0;
  const pending = new Map();
  const send = (method, params = {}) => new Promise((resolveCall, reject) => {
    pending.set(++id, { resolve: resolveCall, reject });
    ws.send(JSON.stringify({ id, method, params }));
  });
  const evaluate = async expression => {
    const result = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
    if (result.exceptionDetails) throw new Error(JSON.stringify(result.exceptionDetails));
    return result.result.value;
  };
  const waitFor = async (expression, limit = 200) => {
    for (let n = 0; n < limit; n++) {
      if (await evaluate(expression)) return true;
      await sleep(100);
    }
    throw new Error('Timed out waiting for ' + expression);
  };

  try {
    await waitForServer();
    browser = spawn(edge, ['--headless', '--disable-extensions', '--disable-gpu', '--no-first-run',
      '--remote-debugging-port=0', '--user-data-dir=' + profile, 'about:blank'],
    { windowsHide: true, stdio: 'ignore' });
    for (let n = 0; !existsSync(join(profile, 'DevToolsActivePort')); n++) {
      if (n > 150) throw new Error('Browser did not start');
      await sleep(100);
    }
    const debugPort = readFileSync(join(profile, 'DevToolsActivePort'), 'utf8').split('\n')[0];
    const tabs = await (await fetch('http://127.0.0.1:' + debugPort + '/json')).json();
    const tab = tabs.find(item => item.type === 'page' && item.url === 'about:blank');
    ws = new WebSocket(tab.webSocketDebuggerUrl);
    await new Promise(resolveOpen => ws.addEventListener('open', resolveOpen, { once: true }));
    ws.addEventListener('message', event => {
      const message = JSON.parse(event.data);
      if (message.method === 'Page.javascriptDialogOpening') {
        ws.send(JSON.stringify({
          id: ++id, method: 'Page.handleJavaScriptDialog', params: { accept: true },
        }));
        return;
      }
      if (message.method === 'Fetch.requestPaused') {
        const path = new URL(message.params.request.url).pathname;
        // Synthetic empty state: the static build has no API, so answer the
        // marketplace's boot calls instead of letting it bounce to login.
        const stub = {
          '/api/essay/session': { role: 'teacher', name: '합성 교사', email: 'synthetic@example.test' },
          '/api/marketplace/search': { items: [], next_cursor: null },
          '/api/marketplace/payments/config': { enabled: false },
          '/api/marketplace/reports': { reviewer: false },
        };
        if (stub[path]) {
          ws.send(JSON.stringify({
            id: ++id,
            method: 'Fetch.fulfillRequest',
            params: {
              requestId: message.params.requestId,
              responseCode: 200,
              responseHeaders: [{ name: 'Content-Type', value: 'application/json' }],
              body: Buffer.from(JSON.stringify(stub[path])).toString('base64'),
            },
          }));
        } else {
          ws.send(JSON.stringify({
            id: ++id, method: 'Fetch.continueRequest', params: { requestId: message.params.requestId },
          }));
        }
        return;
      }
      if (!message.id) return;
      const call = pending.get(message.id);
      if (!call) return;
      pending.delete(message.id);
      message.error ? call.reject(message.error) : call.resolve(message.result);
    });
    await send('Page.enable');
    await send('Runtime.enable');
    await send('Fetch.enable', {
      patterns: [{ urlPattern: '*://*/api/*', requestStage: 'Request' }],
    });

    for (const name of selected) {
      for (const theme of ['light', 'dark']) {
        for (const width of widths) {
          const height = width === 390 ? 844 : 900;
          await send('Emulation.setDeviceMetricsOverride', {
            width, height, deviceScaleFactor: 1, mobile: width < 500,
          });
          const url = `${base}/${name}.html`;
          await send('Page.navigate', { url });
          await waitFor("document.readyState === 'complete'");
          await evaluate(`(() => {
            try { localStorage.setItem('thinkgrow-theme', ${JSON.stringify(theme)}); } catch (error) {}
            return true;
          })()`);
          await send('Page.reload');
          await waitFor("document.readyState === 'complete'");
          await sleep(1200);
          const shot = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false });
          const file = join(output, `${name}-${theme}-${width}.png`);
          require('node:fs').writeFileSync(file, Buffer.from(shot.data, 'base64'));
          console.log(file);
        }
      }
    }
  } finally {
    try { if (ws) ws.close(); } catch (error) { /* ignore */ }
    if (browser) browser.kill();
    server.kill();
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
