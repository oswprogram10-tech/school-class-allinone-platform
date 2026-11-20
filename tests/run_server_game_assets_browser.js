'use strict';
// GAME-V5: headless Chromium -> loopback gateway -> synthetic game server, plus a loopback
// fake bucket. The launch page fetches asset pack files for the sandboxed game iframe.
// Checks bytes, refusals, other windows, the game's own CSP, concurrency and the browser
// cache on a second visit. Synthetic bytes only; no network beyond 127.0.0.1.
const assert = require('node:assert/strict'), http = require('node:http'), crypto = require('node:crypto');
const {chromium} = require('playwright');
const {createServerGameGateway} = require('../cloud/server_game_gateway');
const listen = s => new Promise(resolve => s.listen(0, '127.0.0.1', () => resolve(s.address().port)));
const sha256 = bytes => crypto.createHash('sha256').update(bytes).digest('hex');

const GAME = `<!doctype html><html><head></head><body><p id="out">game</p><script>
window.hex = async buffer => Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', buffer)), b => b.toString(16).padStart(2, '0')).join('');
document.body.dataset.ready = '1';
</script></body></html>`;
// A second window on the launch page that tries to use the parent's fetcher.
const INTRUDER = `<!doctype html><html><head></head><body><script>
window.replies = [];
window.addEventListener('message', event => window.replies.push(event.data && event.data.type));
parent.postMessage({type: 'tg-asset', id: 'intruder', pack: 'eduworld-library', hash: '${'9'.repeat(64)}', kind: 'glb'}, '*');
document.body.dataset.ready = '1';
</script></body></html>`;

(async () => {
  let handler, browser, runtime, gateway, bucket;
  const id = 'f'.repeat(32), session = 'x'.repeat(43);
  const prefix = '/api/games/server-sessions/play/' + id + '/' + session;
  try {
    // Fake bucket: content-addressed files with the production cache and CORS headers.
    const files = new Map(), counts = new Map();
    let active = 0, peak = 0;
    const put = (path, bytes) => files.set(path, bytes);
    const glbs = Array.from({length: 30}, (_, n) => crypto.randomBytes(40 * 1024 + n));
    const hashes = glbs.map(sha256);
    glbs.forEach((bytes, n) => put('/blobs/' + hashes[n].slice(0, 2) + '/' + hashes[n] + '.glb', bytes));
    const listing = Buffer.from(JSON.stringify({categories: [{name: 'synthetic', count: 1}]}));
    const listingHash = sha256(listing);
    put('/blobs/' + listingHash.slice(0, 2) + '/' + listingHash + '.json', listing);
    const packJson = {pack: 'eduworld-library', version: 'v1', chunks: [{hash: listingHash}]};
    put('/packs/eduworld-library/v1/pack.json', Buffer.from(JSON.stringify(packJson)));
    const tamperedHash = sha256(Buffer.from('what the game expects'));
    put('/blobs/' + tamperedHash.slice(0, 2) + '/' + tamperedHash + '.glb', Buffer.from('something else'));
    bucket = http.createServer((req, res) => {
      const path = req.url.split('?')[0];
      counts.set(path, (counts.get(path) || 0) + 1);
      active++; peak = Math.max(peak, active);
      setTimeout(() => {
        active--;
        const bytes = files.get(path);
        const headers = {'Access-Control-Allow-Origin': '*', 'Cache-Control': 'public, max-age=31536000, immutable'};
        if (!bytes) {res.writeHead(404, headers); res.end(); return;}
        res.writeHead(200, {...headers, 'Content-Type': path.endsWith('.glb') ? 'model/gltf-binary' : 'application/json', 'Content-Length': bytes.length});
        res.end(bytes);
      }, 60);
    });
    const bucketOrigin = 'http://127.0.0.1:' + await listen(bucket);
    const requestsFor = predicate => [...counts].filter(([path]) => predicate(path)).reduce((sum, [, n]) => sum + n, 0);

    runtime = http.createServer((req, res) => {
      if (req.url === '/index.html') {res.writeHead(200, {'Content-Type': 'text/html'}); res.end(GAME);}
      else if (req.url === '/intruder.html') {res.writeHead(200, {'Content-Type': 'text/html'}); res.end(INTRUDER);}
      else {res.writeHead(404); res.end();}
    });
    const upstream = 'http://127.0.0.1:' + await listen(runtime);
    gateway = http.createServer((req, res) => {
      if (req.url === '/fixture') {res.writeHead(200, {'Content-Type': 'text/html'}); res.end('<form action="/server-game-launch" method="post"><input name="ticket" value="synthetic-ticket"><button>Enter game</button></form>'); return;}
      handler.handle(req, res).then(done => {if (!done) {res.writeHead(404); res.end();}});
    });
    const origin = 'http://127.0.0.1:' + await listen(gateway);
    const packs = [{id: 'eduworld-library', version: 'v1', base: bucketOrigin}];
    handler = createServerGameGateway({origin, hostingOrigin: origin, allowLocalUpstream: true, call: async action => {
      if (action === 'exchange') return {session_id: id, session, entry: '/index.html', ttl: 3600, role: 'student', class_id: 'synthetic-class', asset_packs: packs};
      return {origin: upstream, id_token: 'synthetic-token', asset_packs: packs, context: {role: 'student', class_id: 'synthetic-class', display_name: '플레이어-0000'}};
    }});

    browser = await chromium.launch(require('./browser_launch_options'));
    const context = await browser.newContext();
    const page = await context.newPage();
    const consoleLines = [];
    page.on('console', m => consoleLines.push(m.text()));
    const enter = async () => {
      await page.goto(origin + '/fixture');
      await page.getByRole('button', {name: 'Enter game'}).click();
      await page.frameLocator('iframe').locator('body[data-ready="1"]').waitFor({timeout: 15000});
      return page.frames().find(f => f.url().endsWith(prefix + '/index.html'));
    };
    const results = {};

    // ---- First visit ----
    let game = await enter();
    const launchCsp = await page.evaluate(() => document.querySelector('script') && document.querySelector('script').nonce ? 'nonce-script' : 'none');
    assert.equal(launchCsp, 'nonce-script');
    assert.deepEqual(await game.evaluate(() => ThinkgrowGame.assets.packs), [{id: 'eduworld-library', version: 'v1'}]);
    assert.equal(await game.evaluate(() => JSON.stringify(ThinkgrowGame).includes('127.0.0.1:')), false, 'the bucket address is not given to the game');
    assert.deepEqual(await game.evaluate(() => ThinkgrowGame.assets.manifest()), packJson);
    const one = await game.evaluate(async hash => {const b = await ThinkgrowGame.assets.load({hash}); return {length: b.byteLength, hash: await hex(b)};}, hashes[0]);
    assert.deepEqual(one, {length: glbs[0].length, hash: hashes[0]});
    const listed = await game.evaluate(async hash => new TextDecoder().decode(await ThinkgrowGame.assets.load({hash, kind: 'json'})), listingHash);
    assert.equal(listed, listing.toString());
    results.bytes = 'identical';

    // Refusals end in a rejected promise with a short code.
    const refusal = (options) => game.evaluate(async o => {try {await ThinkgrowGame.assets.load(o); return 'loaded';} catch (e) {return e.message;}}, options);
    const beforeRefusals = requestsFor(() => true);
    assert.equal(await refusal({hash: 'not-a-hash'}), 'asset bad-hash');
    assert.equal(await refusal({hash: hashes[0].toUpperCase()}), 'asset bad-hash');
    assert.equal(await refusal({pack: 'other-pack', hash: hashes[0]}), 'asset pack-not-approved');
    assert.equal(await refusal({hash: hashes[0], kind: 'png'}), 'asset bad-kind');
    assert.equal(requestsFor(() => true), beforeRefusals, 'refused requests never reach the bucket');
    assert.equal(await refusal({hash: tamperedHash}), 'asset hash-mismatch');
    results.refusals = 'bad-hash, pack-not-approved, bad-kind, hash-mismatch';

    // The game cannot reach the bucket itself: its CSP is unchanged.
    const direct = await game.evaluate(async url => {try {await fetch(url); return 'reached';} catch (e) {return 'blocked:' + e.name;}}, bucketOrigin + '/direct-probe');
    assert.match(direct, /^blocked:/);
    assert.equal(counts.get('/direct-probe') || 0, 0);
    results.directFetch = direct;

    // Other windows: the launch page itself and a second iframe on it. Neither gets a fetch.
    const intruderHash = '9'.repeat(64), pageHash = '8'.repeat(64);
    await page.evaluate(([hash, p]) => {
      window.postMessage({type: 'tg-asset', id: 'self', pack: 'eduworld-library', hash, kind: 'glb'}, '*');
      const frame = document.createElement('iframe');
      frame.setAttribute('sandbox', 'allow-scripts');
      frame.src = p + '/intruder.html';
      document.body.appendChild(frame);
    }, [pageHash, prefix]);
    await page.waitForFunction(() => document.getElementsByTagName('iframe').length === 2);
    let intruder;
    for (let n = 0; n < 100 && !intruder; n++) {
      intruder = page.frames().find(f => f.url().endsWith('/intruder.html'));
      if (!intruder) await new Promise(r => setTimeout(r, 50));
    }
    await intruder.locator('body[data-ready="1"]').waitFor({state: 'attached', timeout: 10000});
    await new Promise(r => setTimeout(r, 1500));
    assert.equal(requestsFor(path => path.includes(intruderHash) || path.includes(pageHash)), 0);
    assert.deepEqual(await intruder.evaluate(() => window.replies), []);
    results.otherWindows = 'ignored (launch page self-post, second iframe)';

    // Thirty at once: never more than six open requests at the bucket.
    peak = 0;
    const many = await game.evaluate(async list => Promise.all(list.map(async hash => hex(await ThinkgrowGame.assets.load({hash})))), hashes.slice(1));
    assert.deepEqual(many, hashes.slice(1));
    assert.ok(peak <= 6, 'peak ' + peak);
    results.peakConcurrent = peak;
    const firstVisit = Object.fromEntries(counts);

    // ---- Second visit: a new launch page in the same browser ----
    counts.clear();
    game = await enter();
    const again = await game.evaluate(async list => Promise.all(list.map(async hash => hex(await ThinkgrowGame.assets.load({hash})))), hashes);
    assert.deepEqual(again, hashes);
    assert.equal(await game.evaluate(async hash => new TextDecoder().decode(await ThinkgrowGame.assets.load({hash, kind: 'json'})), listingHash), listing.toString());
    assert.deepEqual(await game.evaluate(() => ThinkgrowGame.assets.manifest()), packJson);
    const secondVisitBlobs = requestsFor(path => path.startsWith('/blobs/'));
    const secondVisitPack = requestsFor(path => path.startsWith('/packs/'));
    assert.equal(secondVisitBlobs, 0, 'second visit fetched ' + JSON.stringify(Object.fromEntries(counts)));
    assert.equal(secondVisitPack, 0);
    results.secondVisitBucketRequests = {blobs: secondVisitBlobs, packJson: secondVisitPack};
    results.firstVisitBucketRequests = Object.values(firstVisit).reduce((a, b) => a + b, 0);
    await context.close();

    console.log(JSON.stringify(results, null, 1));
    const cspErrors = consoleLines.filter(l => /Content Security Policy|Refused/i.test(l));
    cspErrors.forEach(line => console.log('console: ' + line.slice(0, 200)));
    console.log(JSON.stringify({serverGameAssetsBrowser: 'passed', cspConsoleLines: cspErrors.length}));
  } finally {
    if (browser) await browser.close();
    if (handler) handler.close();
    for (const server of [gateway, runtime, bucket]) if (server) {server.closeAllConnections(); await new Promise(r => server.close(r));}
  }
})().catch(e => {console.error(e); process.exitCode = 1;});
