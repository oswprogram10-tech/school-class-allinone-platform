'use strict';
// GAME-V0 measurement 1: does a sandboxed (opaque-origin) iframe reuse the HTTP cache?
//   a = iframe fetches the blob itself, b = parent document fetches it,
//   c = parent fetches and hands the ArrayBuffer to the iframe with postMessage (planned design).
// Usage (from any folder):
//   NODE_PATH=<repo>\node_modules node cache_probe.js [--repo <repo root>] [--browsers chromium,firefox,webkit] [--cases a,b,c]
// 127.0.0.1 only. Never uses page.route (that would disable the HTTP cache).
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');

const args = process.argv.slice(2);
const opt = (name, fallback) => { const i = args.indexOf('--' + name); return i >= 0 ? args[i + 1] : fallback; };
const REPO = path.resolve(opt('repo', path.resolve(__dirname, '..', '..', '..', '..')));
const BROWSERS = opt('browsers', 'chromium,firefox,webkit').split(',').map(s => s.trim()).filter(Boolean);
const TMP = path.join(REPO, 'tests', 'tmp_game_v0');
const OUT = path.join(TMP, 'cache_probe.json');
const BLOB_BYTES = 300 * 1024;
const RUN = crypto.randomBytes(4).toString('hex');
const CASES = opt('cases', 'a,b,c').split(',');

const pw = require('playwright');
let chromiumOptions = { headless: true, args: ['--disable-dev-shm-usage'] };
try { chromiumOptions = { ...require(path.join(REPO, 'tests', 'browser_launch_options')) }; } catch {
  if (process.env.TEST_BROWSER_EXECUTABLE) chromiumOptions.executablePath = process.env.TEST_BROWSER_EXECUTABLE;
}

function blobBytes(name) {
  const out = Buffer.alloc(BLOB_BYTES);
  let block = crypto.createHash('sha256').update('game-v0:' + name).digest();
  for (let at = 0; at < BLOB_BYTES; at += 32) { out.set(block.subarray(0, Math.min(32, BLOB_BYTES - at)), at); block = crypto.createHash('sha256').update(block).digest(); }
  return out;
}
const sha256 = buf => crypto.createHash('sha256').update(buf).digest('hex');

const PARENT = `<!doctype html><meta charset="utf-8"><title>parent</title><body><script>
const q = new URLSearchParams(location.search), mode = q.get('case'), blob = q.get('blob'), n = Number(q.get('n')) || 1;
window.__results = []; window.__done = false; window.__error = null;
async function sha(buf) { try { const d = await crypto.subtle.digest('SHA-256', buf); return [...new Uint8Array(d)].map(b => b.toString(16).padStart(2, '0')).join(''); } catch { return null; } }
function finish() { window.__done = true; }
async function fetchBuf() { const r = await fetch(blob); if (!r.ok) throw new Error('status ' + r.status); return r.arrayBuffer(); }
let frame = null;
if (mode !== 'b') {
  frame = document.createElement('iframe');
  frame.setAttribute('sandbox', 'allow-scripts allow-forms');
  frame.src = '/frame.html?case=' + mode + '&blob=' + encodeURIComponent(blob) + '&n=' + n;
}
window.addEventListener('message', ev => {
  if (!frame || ev.source !== frame.contentWindow) return;
  const d = ev.data || {};
  if (d.type === 'result') { window.__results.push(d); if (window.__results.length >= n) finish(); }
  if (d.type === 'error') { window.__error = d.message; finish(); }
  if (d.type === 'ready' && mode === 'c') (async () => {
    try { for (let i = 0; i < n; i++) { const buf = await fetchBuf(); frame.contentWindow.postMessage({ type: 'buf', i, buf }, '*', [buf]); } }
    catch (e) { window.__error = String(e); finish(); }
  })();
});
if (frame) document.body.appendChild(frame);
if (mode === 'b') (async () => {
  try { for (let i = 0; i < n; i++) { const buf = await fetchBuf(); window.__results.push({ i, len: buf.byteLength, sha: await sha(buf) }); } }
  catch (e) { window.__error = String(e); }
  finish();
})();
</script>`;

const FRAME = `<!doctype html><meta charset="utf-8"><title>frame</title><body><script>
const q = new URLSearchParams(location.search), mode = q.get('case'), blob = q.get('blob'), n = Number(q.get('n')) || 1;
async function sha(buf) { try { const d = await crypto.subtle.digest('SHA-256', buf); return [...new Uint8Array(d)].map(b => b.toString(16).padStart(2, '0')).join(''); } catch { return null; } }
function fnv(buf) { let h = 0x811c9dc5; const u = new Uint8Array(buf); for (let i = 0; i < u.length; i++) { h ^= u[i]; h = Math.imul(h, 0x01000193) >>> 0; } return h.toString(16); }
const info = { origin: String(self.origin), secure: window.isSecureContext, subtle: Boolean(globalThis.crypto && crypto.subtle) };
if (mode === 'a') (async () => {
  try {
    for (let i = 0; i < n; i++) { const r = await fetch(blob); if (!r.ok) throw new Error('status ' + r.status); const buf = await r.arrayBuffer(); parent.postMessage({ type: 'result', i, len: buf.byteLength, sha: await sha(buf), fnv: fnv(buf), info }, '*'); }
  } catch (e) { parent.postMessage({ type: 'error', message: String(e) }, '*'); }
})();
if (mode === 'c') {
  addEventListener('message', async ev => {
    const d = ev.data || {};
    if (d.type !== 'buf') return;
    parent.postMessage({ type: 'result', i: d.i, len: d.buf.byteLength, sha: await sha(d.buf), fnv: fnv(d.buf), info }, '*');
  });
  parent.postMessage({ type: 'ready' }, '*');
}
</script>`;

function listen(server) {
  return new Promise((resolve, reject) => { server.once('error', reject); server.listen(0, '127.0.0.1', () => resolve(server.address().port)); });
}

async function main() {
  fs.mkdirSync(TMP, { recursive: true });
  const stats = new Map(); // path -> {total, conditional, notModified}
  const blobs = new Map(); // path -> {buf, etag}
  const getBlob = name => {
    if (!blobs.has(name)) { const buf = blobBytes(name); blobs.set(name, { buf, etag: '"' + sha256(buf).slice(0, 16) + '"', sha: sha256(buf) }); }
    return blobs.get(name);
  };
  const serverB = http.createServer((req, res) => {
    const url = new URL(req.url, 'http://x');
    const m = url.pathname.match(/^\/blob\/([A-Za-z0-9_-]+)\.bin$/);
    if (!m) { res.writeHead(404); res.end(); return; }
    const entry = getBlob(m[1]);
    const s = stats.get(url.pathname) || { total: 0, conditional: 0, notModified: 0 };
    s.total++;
    const inm = req.headers['if-none-match'];
    if (inm) s.conditional++;
    stats.set(url.pathname, s);
    const headers = { 'Cache-Control': 'public, max-age=31536000, immutable', 'Access-Control-Allow-Origin': '*', ETag: entry.etag, 'Content-Type': 'application/octet-stream' };
    if (inm && inm === entry.etag) { s.notModified++; res.writeHead(304, headers); res.end(); return; }
    res.writeHead(200, { ...headers, 'Content-Length': entry.buf.length });
    res.end(entry.buf);
  });
  const serverA = http.createServer((req, res) => {
    const url = new URL(req.url, 'http://x');
    const headers = { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' };
    if (url.pathname === '/parent.html') { res.writeHead(200, headers); res.end(PARENT); return; }
    if (url.pathname === '/frame.html') { res.writeHead(200, headers); res.end(FRAME); return; }
    res.writeHead(404); res.end();
  });
  const portB = await listen(serverB), portA = await listen(serverA);
  const baseA = 'http://127.0.0.1:' + portA, baseB = 'http://127.0.0.1:' + portB;
  const count = p => { const s = stats.get(p); return s ? { total: s.total, conditional: s.conditional } : { total: 0, conditional: 0 }; };

  const result = { run: RUN, startedAt: new Date().toISOString(), blobBytes: BLOB_BYTES, baseA, baseB, browsers: {} };
  const launchers = { chromium: pw.chromium, firefox: pw.firefox, webkit: pw.webkit };

  async function openContext(name, profile) {
    const options = name === 'chromium' ? { ...chromiumOptions } : { headless: true };
    return launchers[name].launchPersistentContext(profile, options);
  }

  async function runPhase(context, caseId, blobName, n) {
    const before = count('/blob/' + blobName + '.bin');
    const page = await context.newPage();
    const url = `${baseA}/parent.html?case=${caseId}&n=${n}&blob=${encodeURIComponent(baseB + '/blob/' + blobName + '.bin')}`;
    try {
      await page.goto(url, { waitUntil: 'load' });
      await page.waitForFunction(() => window.__done === true, null, { timeout: 30000 });
      await page.waitForTimeout(300);
      const state = await page.evaluate(() => ({ results: window.__results, error: window.__error }));
      const after = count('/blob/' + blobName + '.bin');
      const expected = getBlob(blobName);
      const ok = !state.error && state.results.length === n && state.results.every(r => r.len === BLOB_BYTES && (r.sha ? r.sha === expected.sha : true));
      return {
        bRequests: after.total - before.total, bConditional: after.conditional - before.conditional, fetches: n,
        bytesMatch: ok, error: state.error, frameInfo: state.results[0] && state.results[0].info,
        hashKind: state.results.some(r => r.sha) ? 'sha256' : 'none',
      };
    } finally { await page.close().catch(() => {}); }
  }

  for (const name of BROWSERS) {
    const entry = { notes: [], cases: {} };
    result.browsers[name] = entry;
    const profile = path.join(TMP, 'profile-' + name);
    fs.rmSync(profile, { recursive: true, force: true });
    for (const c of CASES) entry.cases[c] = {};
    let context;
    try {
      context = await openContext(name, profile);
      const page = await context.newPage();
      entry.userAgent = await page.evaluate(() => navigator.userAgent);
      entry.version = context.browser() && context.browser().version();
      await page.close();
      for (const c of CASES) {
        const blobName = `${RUN}-${name}-${c}`;
        entry.cases[c].blob = blobName;
        entry.cases[c].t1_same_document_twice = await runPhase(context, c, blobName, 2);
        entry.cases[c].t2_reopen_same_context = await runPhase(context, c, blobName, 1);
      }
      await context.close(); context = null;
      await new Promise(r => setTimeout(r, 500));
      context = await openContext(name, profile);
      for (const c of CASES) entry.cases[c].t3_after_restart = await runPhase(context, c, entry.cases[c].blob, 1);
    } catch (error) {
      entry.notes.push('failed: ' + (error && error.message || error).toString().split('\n')[0]);
    } finally {
      if (context) await context.close().catch(() => {});
    }
    if (name === 'webkit') entry.notes.push('Playwright WebKit build, not real Safari');
    if (name === 'firefox') entry.notes.push('Playwright Firefox build');
  }

  result.finishedAt = new Date().toISOString();
  result.blobRequestCounts = Object.fromEntries([...stats].map(([k, v]) => [k, v]));
  fs.writeFileSync(OUT, JSON.stringify(result, null, 2));
  // Compact table
  const rows = [];
  for (const [name, e] of Object.entries(result.browsers)) {
    for (const c of CASES) {
      const k = e.cases[c] || {};
      const f = p => k[p] ? `${k[p].bRequests}${k[p].bConditional ? '(' + k[p].bConditional + ' cond)' : ''}${k[p].bytesMatch ? '' : ' MISMATCH'}` : '-';
      rows.push(`${name.padEnd(9)} case ${c}  t1(2 fetches)=${f('t1_same_document_twice')}  t2=${f('t2_reopen_same_context')}  t3=${f('t3_after_restart')}`);
    }
    if (e.notes.length) rows.push(`${name}: ${e.notes.join('; ')}`);
  }
  console.log(rows.join('\n'));
  console.log('written', OUT);
  await new Promise(r => { serverA.closeAllConnections?.(); serverB.closeAllConnections?.(); serverA.close(() => serverB.close(r)); });
}

main().then(() => process.exit(0), error => { console.error(error); process.exit(1); });
