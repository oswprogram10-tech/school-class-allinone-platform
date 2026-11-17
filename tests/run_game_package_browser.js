'use strict';
// Headless Chrome check: a package built in the games repository (thinkgrow-games) runs in the real
// built student shell (game-play.html), framed from a local "game site" origin with the real content
// headers, against fake APIs. Not part of the app's CI list (it needs a zip from the games repository).
//
//   node tests/run_game_package_browser.js <package.zip> [--click "<button text>"]
//
// Checks: the iframe is sandboxed and comes from the game origin, the frame shows the game (#root or body),
// the frame logs no CSP violation or error. With --click the named button is pressed in the frame; then a
// sdk-result must reach the fake API and the shell must show "게임을 마쳤습니다.".
// A screenshot goes to tmp/ (ignored by git) for later screen checks.
//
// Reuses the fake app server (shellApp) and Chrome/CDP helpers of tests/run_game_sandbox_browser.js.
const http = require('node:http'), fs = require('node:fs'), path = require('node:path'), os = require('node:os');
const { spawnSync } = require('node:child_process');
const base = require('./run_game_sandbox_browser.js');
const { ROOT, shellState, buildSite, contentHeaders, gameHeadersFor, shellApp, serveFile, inside, chromeLaunch, cdp, killProcessTree, sleep } = base;

const TOKEN = 'tok0123456789abcdef0123';

function usage() {
  console.error('usage: node tests/run_game_package_browser.js <package.zip> [--click "<button text>"]');
  process.exit(2);
}

function parseArgs(argv) {
  const args = { zip: null, click: null };
  for (let i = 0; i < argv.length; i += 1) {
    if (argv[i] === '--click') { args.click = argv[i + 1]; i += 1; if (!args.click) usage(); }
    else if (argv[i].startsWith('--')) usage();
    else if (!args.zip) args.zip = argv[i];
    else usage();
  }
  if (!args.zip || !fs.existsSync(args.zip) || !fs.statSync(args.zip).isFile()) usage();
  return args;
}

function extractZip(zip, dest) {
  const run = spawnSync(process.env.PYTHON || 'python', ['-X', 'utf8', '-c',
    'import sys,zipfile;zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])', zip, dest],
  { encoding: 'utf8', windowsHide: true, env: { ...process.env, PYTHONUTF8: '1' } });
  if (run.status !== 0) throw Error('could not unpack the package: ' + run.stderr);
  return JSON.parse(fs.readFileSync(path.join(dest, 'manifest.json'), 'utf8'));
}

const listen = server => new Promise(resolve => server.listen(0, '127.0.0.1', () => resolve(server.address().port)));

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const work = fs.mkdtempSync(path.join(os.tmpdir(), 'thinkgrow-package-'));
  const pkgDir = path.join(work, 'package');
  const resources = { servers: [], chrome: null, session: null, build: null };
  let cleaned = false;
  const cleanup = async () => {
    if (cleaned) return;
    cleaned = true;
    try { resources.session?.close(); } catch {}
    killProcessTree(resources.chrome?.child);
    for (const server of resources.servers) { try { server.closeAllConnections?.(); server.close(); } catch {} }
    if (resources.build?.root) { try { fs.rmSync(resources.build.root, { recursive: true, force: true }); } catch {} }
    if (resources.chrome?.profile) {
      for (let attempt = 0; attempt < 6; attempt += 1) {
        await sleep(300);
        try { fs.rmSync(resources.chrome.profile, { recursive: true, force: true }); } catch {}
        if (!fs.existsSync(resources.chrome.profile)) break;
      }
    }
    try { fs.rmSync(work, { recursive: true, force: true }); } catch {}
  };
  const watchdog = setTimeout(() => {
    console.error('PACKAGE BROWSER FAIL timed out; cleaning up only this run');
    cleanup().finally(() => process.exit(1));
  }, Number(process.env.THINKGROW_BROWSER_TIMEOUT_MS || 240000));
  watchdog.unref?.();

  let failures = 0;
  const check = (ok, label) => { console.log((ok ? 'ok   ' : 'FAIL ') + label); if (!ok) failures += 1; };
  const waitFor = async (predicate, ms = 20000) => {
    const t0 = Date.now();
    while (Date.now() - t0 < ms) { try { if (await predicate()) return true; } catch {} await sleep(150); }
    return false;
  };

  try {
    const manifest = extractZip(args.zip, pkgDir);
    const gameId = manifest.id;
    const entry = manifest.entry || 'index.html';
    console.log(`package ${gameId}@${manifest.version} (${path.basename(args.zip)})`);
    resources.build = buildSite();

    // Fake game origin: the package files under the uploaded-game content path, real content headers.
    let appOrigin = '', gameOrigin = '';
    const contentRe = new RegExp('^/api/games/' + gameId.replace(/[^A-Za-z0-9_-]/g, '') + '/content/g/' + TOKEN + '/(.*)$');
    const served = [];
    const gameServer = http.createServer((req, res) => {
      const pathname = decodeURIComponent(new URL(req.url, 'http://127.0.0.1').pathname);
      const match = contentRe.exec(pathname);
      const file = match ? inside(pkgDir, match[1] || entry) : null;
      if (!file || !fs.existsSync(file) || !fs.statSync(file).isFile()) { res.writeHead(404); res.end(); return; }
      served.push(pathname);
      serveFile(res, file, { ...contentHeaders(appOrigin) });
    });
    const shellCtx = { build: resources.build, gameOrigin: '', headers: {}, contentHeaders: {} };
    const appServer = http.createServer((req, res) => {
      if (!shellApp(req, res, shellCtx)) { res.writeHead(404); res.end(); }
    });
    resources.servers.push(gameServer, appServer);
    const appPort = await listen(appServer), gamePort = await listen(gameServer);
    appOrigin = 'http://127.0.0.1:' + appPort;
    gameOrigin = 'http://127.0.0.1:' + gamePort;
    shellCtx.gameOrigin = gameOrigin;
    shellCtx.headers = gameHeadersFor(appOrigin);
    shellCtx.contentHeaders = contentHeaders(appOrigin);

    resources.chrome = await chromeLaunch();
    const targets = await (await fetch(`http://127.0.0.1:${resources.chrome.port}/json/list`)).json();
    const page = targets.find(item => item.type === 'page');
    if (!page) throw Error('no Chrome page target');
    const session = cdp(page.webSocketDebuggerUrl);
    resources.session = session;
    await session.opened;
    await session.send('Page.enable');
    await session.send('Runtime.enable');
    await session.send('Log.enable');
    await session.send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });

    // The sandboxed game frame (opaque origin) gets its own process, so it shows up as a child target.
    const children = new Map();
    session.on(message => {
      if (message.method === 'Target.attachedToTarget' || message.method === 'Target.targetInfoChanged') {
        const info = message.params.targetInfo;
        const sessionId = message.params.sessionId || (children.get(info.targetId) || {}).sessionId;
        if (info.type !== 'iframe' || !sessionId) return;
        const known = children.has(info.targetId);
        children.set(info.targetId, { sessionId, url: info.url });
        if (!known) for (const domain of ['Runtime', 'Log']) session.send(domain + '.enable', {}, sessionId).catch(() => {});
      }
    });
    await session.send('Target.setAutoAttach', { autoAttach: true, waitForDebuggerOnStart: false, flatten: true });

    // Frame problems: CSP violations, console errors, uncaught exceptions. (A missing favicon is not one,
    // and neither is the shell page's own stylesheet that this fake app does not serve.)
    const problems = [];
    session.on(message => {
      const p = message.params || {};
      if (message.method === 'Runtime.exceptionThrown') problems.push('exception: ' + (p.exceptionDetails?.exception?.description || p.exceptionDetails?.text));
      else if (message.method === 'Runtime.consoleAPICalled' && p.type === 'error') problems.push('console.error: ' + (p.args || []).map(a => a.value || a.description).join(' '));
      else if (message.method === 'Log.entryAdded' && (p.entry.level === 'error' || /content security policy|refused to/i.test(p.entry.text || ''))) {
        if (!/favicon|essay.css/.test(p.entry.url || '') && !/favicon/.test(p.entry.text || '')) problems.push(`log ${p.entry.source}: ${p.entry.text} ${p.entry.url || ''}`);
      }
    });

    const gamePath = `/api/games/${gameId}/content/g/${TOKEN}/${entry}`;
    const target = { game_id: gameId, class_id: 'class1', path: gamePath, title: manifest.name || gameId };
    shellState.room = 'running'; shellState.session = 'sdk';
    await session.send('Page.navigate', { url: appOrigin + '/shell-seed.html?t=' + encodeURIComponent(JSON.stringify(target)) });

    check(await waitFor(async () => served.includes(gamePath)), 'the game page was fetched from the game origin server');
    const frameInfo = await session.evaluate(`(() => { const f = document.getElementById('game-frame'); return f ? { src: f.getAttribute('src'), sandbox: f.getAttribute('sandbox') } : null; })()`);
    check(!!frameInfo && frameInfo.src === gameOrigin + gamePath, 'iframe src is the game origin: ' + (frameInfo && frameInfo.src));
    check(!!frameInfo && frameInfo.sandbox === 'allow-scripts allow-forms', 'iframe sandbox is "allow-scripts allow-forms"');

    // The sandboxed frame has no same-origin access for the page, so read it through its own target.
    const inFrame = async expression => {
      const child = [...children.values()].find(item => item.url.startsWith(gameOrigin));
      if (!child) throw Error('game frame not found');
      const result = await session.send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true }, child.sessionId);
      if (result.exceptionDetails) throw Error(result.exceptionDetails.text || 'frame evaluation failed');
      return result.result.value;
    };
    // A Vite game fills #root; a plain HTML game has no #root, so its body text must show.
    const shown = `(() => { const root = document.getElementById('root'); if (root) return root.children.length > 0; return !!document.body && document.body.innerText.trim().length > 0; })()`;
    check(await waitFor(async () => await inFrame(shown)), 'the frame shows the game (#root filled, or body text without #root)');
    await sleep(1500);

    // Screenshot of the opened game (before any click), for later screen checks.
    const tmpDir = path.join(ROOT, 'tmp');
    fs.mkdirSync(tmpDir, { recursive: true });
    const shot = await session.send('Page.captureScreenshot', { format: 'png' });
    const shotPath = path.join(tmpDir, `game-package-${gameId}.png`);
    fs.writeFileSync(shotPath, Buffer.from(shot.data, 'base64'));
    console.log('     screenshot: ' + path.relative(ROOT, shotPath));

    if (args.click) {
      const label = JSON.stringify(args.click);
      const find = `(() => { const b = [...document.querySelectorAll('button')].find(x => x.textContent.includes(${label})); if (!b) return null; const r = b.getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 }; })()`;
      check(await waitFor(async () => !!(await inFrame(find))), `button "${args.click}" is in the frame`);
      const inner = await inFrame(find);
      const outer = await session.evaluate(`(() => { const r = document.getElementById('game-frame').getBoundingClientRect(); return { x: r.x, y: r.y }; })()`);
      if (inner) {
        const x = outer.x + inner.x, y = outer.y + inner.y;
        for (const type of ['mouseMoved', 'mousePressed', 'mouseReleased']) {
          await session.send('Input.dispatchMouseEvent', { type, x, y, button: 'left', clickCount: type === 'mouseMoved' ? 0 : 1 });
        }
      }
      check(await waitFor(async () => shellState.results.length >= 1, 15000), 'a sdk-result reached the fake API');
      const result = shellState.results[0] || {};
      console.log('     sdk-result: ' + JSON.stringify(result));
      check(shellState.results.length === 1, 'exactly one sdk-result was sent');
      check(result.run_id === 'run-sdk-1' && result.class_id === 'class1', 'the result carries the run and class');
      check(Number.isFinite(result.score) && Number.isFinite(result.max_score) && result.max_score > 0 && result.score <= result.max_score, 'score and max_score are valid');
      const ended = await waitFor(async () => (await session.evaluate(`document.getElementById('play-ended-message') ? document.getElementById('play-ended-message').textContent : ''`)) === '게임을 마쳤습니다.', 15000);
      check(ended, 'the shell shows "게임을 마쳤습니다."');
    }

    check(problems.length === 0, 'no CSP violation, console error or exception' + (problems.length ? ': ' + problems.join(' | ') : ''));
  } catch (error) {
    console.error('ERROR ' + (error && error.message || error));
    failures += 1;
  } finally {
    clearTimeout(watchdog);
    await cleanup();
  }
  console.log(failures ? 'PACKAGE BROWSER FAIL' : 'PACKAGE BROWSER OK');
  process.exit(failures ? 1 : 0);
}

main();
