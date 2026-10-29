'use strict';
// Verify that the authenticated game gateway preserves caching only for the
// immutable public EduWorld GLB library assets. Everything is loopback-only.
const fs = require('node:fs');
const path = require('node:path');
const h = require('./game_execution_phase2_harness');

const ROOT = path.resolve(__dirname, '..');
const RUN_DIR = path.join(ROOT, '.mece', 'runs', 'game-execution-phase2-20261030');
fs.mkdirSync(RUN_DIR, { recursive: true });

function smallestGlb(dir, base = dir, best = null) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isSymbolicLink()) throw Error('symlink in asset tree');
    if (entry.isDirectory()) best = smallestGlb(full, base, best);
    else if (entry.isFile() && entry.name.toLowerCase().endsWith('.glb')) {
      const row = { path: path.relative(base, full).split(path.sep).join('/'), bytes: fs.statSync(full).size };
      if (!best || row.bytes < best.bytes) best = row;
    }
  }
  return best;
}

function cookieValue(headers) {
  const row = (headers['set-cookie'] || [])[0] || '';
  return String(row).split(';')[0];
}

const result = { started_at: new Date().toISOString(), scope: 'loopback synthetic identity + real bundled EduWorld static server', checks: [], production_cloud_calls: false, real_accounts: false };
function check(name, ok, detail) {
  result.checks.push({ name, ok: Boolean(ok), detail });
  console.log((ok ? 'PASS ' : 'FAIL ') + name + (detail ? ' :: ' + detail : ''));
  if (!ok) throw Error(name + (detail ? ': ' + detail : ''));
}

(async () => {
  const hosting = await h.startHostingMock();
  const backend = h.createSyntheticBackend({ gameId: 'eduworld-3d', entries: { teacher: '/teacher.html', student: '/student.html' } });
  let gateway;
  try {
    const backendPort = await h.listen(backend.server);
    gateway = await h.startGateway({ backendPort, secret: backend.secret, hostingOrigin: hosting.origin, maxEngines: 1 });
    const launch = await h.httpRequest(gateway.origin + '/engine-launch', {
      method: 'POST', origin: hosting.origin,
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: new URLSearchParams({ token: 'teacher-session', native_query: '' }).toString()
    });
    check('synthetic teacher exchange issues scoped engine cookie', launch.status === 303 && Boolean(cookieValue(launch.headers)), String(launch.status));
    const cookie = cookieValue(launch.headers);
    const asset = smallestGlb(path.join(ROOT, 'experiments', 'eduworld-3d-prototype', 'assets'));
    if (!asset) throw Error('no GLB asset found');
    const assetUrl = gateway.origin + '/play/eduworld-3d/class/synthetic-class-a/assets/' + asset.path;
    const first = await h.httpRequest(assetUrl, { cookie });
    const second = await h.httpRequest(assetUrl, { cookie });
    const expected = 'public, max-age=31536000, immutable';
    result.asset = { path: asset.path, size_bytes: asset.bytes, first_status: first.status, second_status: second.status,
      first_cache_control: first.headers['cache-control'], second_cache_control: second.headers['cache-control'] };
    check('EduWorld public GLB keeps immutable cache policy through gateway', first.status === 200 && second.status === 200 && first.headers['cache-control'] === expected && second.headers['cache-control'] === expected, JSON.stringify(result.asset));
    const page = await h.httpRequest(gateway.origin + '/play/eduworld-3d/class/synthetic-class-a/teacher.html', { cookie });
    check('teacher HTML remains no-store', page.status === 200 && page.headers['cache-control'] === 'no-store', String(page.status) + ' ' + String(page.headers['cache-control']));
    result.passed = result.checks.filter(row => row.ok).length;
    result.failed = result.checks.filter(row => !row.ok).length;
  } catch (error) {
    result.error = error.message;
    process.exitCode = 1;
    console.error(error.stack || error.message);
  } finally {
    if (gateway) {
      await Promise.race([gateway.close().catch(() => {}), h.sleep(8000)]);
      for (const engine of gateway.engines.values()) h.killProcessTree(engine.child);
      try { gateway.server.close(); } catch {}
    }
    try { backend.server.close(); } catch {}
    try { hosting.server.close(); } catch {}
    result.finished_at = new Date().toISOString();
    result.passed ??= result.checks.filter(row => row.ok).length;
    result.failed ??= result.checks.filter(row => !row.ok).length;
    fs.writeFileSync(path.join(RUN_DIR, 'eduworld-cache-result.json'), JSON.stringify(result, null, 2));
    fs.writeFileSync(path.join(RUN_DIR, 'eduworld-cache-result.md'), [
      '# EduWorld gateway cache phase-2 run', '',
      'Scope: synthetic identity, loopback gateway and real EduWorld static server.', '',
      ...result.checks.map(row => `- ${row.ok ? 'PASS' : 'FAIL'} ${row.name}${row.detail ? ' — ' + row.detail : ''}`),
      '', `Summary: ${result.passed} pass / ${result.failed} fail`,
      result.asset ? `Asset: ${result.asset.path} (${result.asset.size_bytes} bytes) with ${result.asset.first_cache_control}.` : '',
      'Production/cloud access: none.'
    ].filter(Boolean).join('\n'));
  }
})().catch(error => { console.error(error.stack || error.message); process.exitCode = 1; });
