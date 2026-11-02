'use strict';
// Phase-2 engine capacity probe: real gateway + real bundled engine processes,
// synthetic identities only, loopback only.
//
// Measures the observed default cap (THINKGROW_MAX_GAME_ENGINES), whether the
// fifth entry is rejected or queued, slot recovery after an engine exit,
// same-type reuse, different-type reuse, class isolation, and the EduWorld
// checkpoint scope guard. No browser, no network beyond 127.0.0.1, no uploads.
const fs = require('node:fs');
const http = require('node:http');
const os = require('node:os');
const path = require('node:path');
const { fork } = require('node:child_process');
const h = require('./game_execution_phase2_harness');

const RUN_DIR = path.resolve(__dirname, '..', '.mece', 'runs', 'game-execution-phase2-20261030');
fs.mkdirSync(RUN_DIR, { recursive: true });

const report = {
  started_at: new Date().toISOString(),
  kind: 'engine-capacity',
  environment: {
    host: os.hostname(),
    platform: process.platform,
    node: process.version,
    scope: 'loopback synthetic gateway + real bundled engine child processes',
    production_cloud_calls: false,
    real_accounts: false
  },
  checks: [],
  gaps: [],
  raw: {}
};

function check(name, ok, detail) {
  const row = { name, ok: Boolean(ok), detail: detail === undefined ? '' : String(detail) };
  report.checks.push(row);
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail !== undefined ? ' :: ' + detail : ''}`);
  if (!ok) throw Error(name + (detail !== undefined ? ': ' + detail : ''));
}

function gap(text) {
  report.gaps.push(text);
  console.log('GAP  ' + text);
}

function waitExit(child, timeout = 10000) {
  if (!child || child.exitCode !== null) return Promise.resolve();
  return new Promise(resolve => {
    const timer = setTimeout(resolve, timeout);
    const done = () => { clearTimeout(timer); resolve(); };
    child.once('exit', done);
    child.once('close', done);
  });
}

async function waitFor(predicate, label, timeout = 5000) {
  const started = Date.now();
  while (Date.now() - started < timeout) {
    if (predicate()) return true;
    await h.sleep(50);
  }
  throw Error('timeout waiting for ' + label);
}

function parseSetCookie(headers) {
  const raw = headers['set-cookie'];
  const first = Array.isArray(raw) ? raw[0] : raw;
  return String(first || '').split(';')[0];
}

// Local synthetic bridge. The shared harness backend returns one fixed game id;
// the capacity probe needs each synthetic session to select its own engine type.
function createCapacityBackend(secret) {
  const sessions = new Map();
  const leases = [];
  const checkpoints = [];
  const addSession = (token, value) => sessions.set(token, value);
  const server = http.createServer(async (req, res) => {
    const send = (status, value) => {
      res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
      res.end(JSON.stringify(value));
    };
    try {
      if (!req.url.startsWith('/internal/engines/')) return send(404, { error: 'not found' });
      if (req.headers.authorization !== 'Bearer ' + secret) return send(401, { error: 'bad bridge secret' });
      let raw = '';
      for await (const chunk of req) raw += chunk;
      const payload = raw ? JSON.parse(raw) : {};
      const action = req.url.split('/').pop();
      if (action === 'exchange') {
        const value = sessions.get(String(payload.token || ''));
        if (!value) return send(401, { error: 'invalid synthetic token' });
        return send(200, {
          session: payload.token,
          game_id: value.game_id,
          class_id: value.class_id,
          entry: value.entry,
          room_code: '4321'
        });
      }
      if (action === 'authorize') {
        const value = sessions.get(String(payload.session || ''));
        if (!value) return send(401, { error: 'session expired' });
        return send(200, {
          game_id: value.game_id, class_id: value.class_id, room_code: '4321', run_id: 'synthetic-run',
          role: value.role, actor_id: value.actor_id, display_name: value.display_name
        });
      }
      if (action === 'lease') {
        leases.push({ ...payload });
        return send(200, { fence: 1, run_id: payload.run_id, engine_revision: payload.engine_revision, state: null });
      }
      if (action === 'renew_lease') return send(200, {fence: 1});
      if (action === 'checkpoint') {
        checkpoints.push({ ...payload });
        return send(200, { saved: true });
      }
      return send(404, { error: 'unknown bridge action' });
    } catch (error) {
      send(500, { error: error.message });
    }
  });
  return { server, secret, sessions, addSession, leases, checkpoints };
}

async function launch(gateway, hosting, token) {
  const response = await h.httpRequest(gateway.origin + '/engine-launch', {
    method: 'POST',
    origin: hosting.origin,
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({ token, native_query: '' }).toString()
  });
  if (response.status !== 303) throw Error('launch failed for ' + token + ': ' + response.status + ' ' + response.text);
  return { location: response.headers.location, cookie: parseSetCookie(response.headers) };
}

async function enter(gateway, token) {
  const launched = await launch(gateway, gateway.hostingRef, token);
  const entry = await h.httpRequest(gateway.origin + launched.location, {
    cookie: launched.cookie,
    origin: gateway.origin
  });
  return { ...launched, entry };
}

async function enterPath(gateway, token, pathName) {
  const launched = await launch(gateway, gateway.hostingRef, token);
  const entry = await h.httpRequest(gateway.origin + launched.location.replace(/\/[^/]*$/, pathName), {
    cookie: launched.cookie,
    origin: gateway.origin
  });
  return { ...launched, entry };
}

function engineInfo(gateway, id, classId) {
  const engine = gateway.engines.get(id + '__' + classId);
  return engine ? { instance: engine.instance, port: engine.port, pid: engine.child.pid, ready: engine.ready, exitCode: engine.child.exitCode } : null;
}

function capacityFailure(response) {
  if (response.status !== 429) return false;
  try {
    const value = JSON.parse(response.text);
    return value.code === 'GAME_RUNTIME_CAPACITY';
  } catch { return false; }
}

async function probeSnapshotScope() {
  const root = path.resolve(__dirname, '..', 'experiments', 'eduworld-3d-prototype');
  const dataDir = fs.mkdtempSync(path.join(os.tmpdir(), 'thinkgrow-p2-eduworld-snapshot-'));
  const port = await h.freePort();
  const child = fork(path.resolve(root, '../../서버/game_worker.js'), ['eduworld-3d'], {
    cwd: root,
    stdio: ['ignore', 'ignore', 'ignore', 'ipc'],
    env: {
      PATH: process.env.PATH,
      SYSTEMROOT: process.env.SYSTEMROOT,
      TEMP: process.env.TEMP,
      TMP: process.env.TMP,
      THINKGROW_CLOUD_RUNTIME: '1',
      CLASSROOM_GAME_ID: 'eduworld-3d',
      CLASSROOM_GAME_SCOPE: JSON.stringify({ class_id: 'synthetic-class-a' }),
      CLASSROOM_GAME_INSTANCE: 'synthetic-capacity-instance',
      CLASSROOM_AUTH_SECRET: 'synthetic-capacity-secret',
      CLASSROOM_GAME_DATA_DIR: dataDir,
      CLASSROOM_GAME_PORT: String(port)
    }
  });
  const messages = [];
  child.on('message', message => messages.push(message));
  const waitFor = async (predicate, label, timeout = 10000) => {
    const started = Date.now();
    while (Date.now() - started < timeout) {
      const found = messages.find(predicate);
      if (found) return found;
      await h.sleep(50);
    }
    throw Error('timeout waiting for ' + label);
  };
  try {
    await h.sleep(800);
    const foreign = {
      schema: 1,
      classes: { 'synthetic-class-b': { id: 'synthetic-class-b' } },
      runs: {}, teachers: {}, sessions: {}, invites: {}, lessons: {}
    };
    child.send({ type: 'thinkgrow-restore', state: foreign });
    const rejected = await waitFor(message => message.type === 'thinkgrow-state', 'foreign restore response');
    const valid = { schema: 1, classes: {}, runs: {}, teachers: {}, sessions: {}, invites: {}, lessons: {} };
    child.send({ type: 'thinkgrow-restore', state: valid });
    const accepted = await waitFor(message => message.type === 'thinkgrow-restored', 'valid restore response');
    return {
      foreign_rejected: rejected.error === true,
      valid_accepted: Boolean(accepted),
      response: rejected,
      messages: messages.length
    };
  } finally {
    try { child.kill(); } catch {}
    await waitExit(child, 5000);
    for (let i = 0; i < 6; i += 1) {
      try { fs.rmSync(dataDir, { recursive: true, force: true }); } catch {}
      if (!fs.existsSync(dataDir)) break;
      await h.sleep(150);
    }
  }
}

(async () => {
  const hosting = await h.startHostingMock();
  let backend;
  let gateway;
  try {
    const classes = ['a', 'b', 'c', 'd', 'e', 'f'];
    const bridgeSecret = 'phase2-capacity-bridge-secret';
    backend = createCapacityBackend(bridgeSecret);
    for (const letter of classes) {
      const isDonut = letter === 'f';
      backend.addSession('cap-' + letter + '-teacher', {
        role: 'teacher', actor_id: 'cap-teacher-' + letter, display_name: '합성 교사 ' + letter,
        class_id: 'synthetic-class-' + letter,
        game_id: isDonut ? 'donut' : 'alley8',
        entry: isDonut ? '/teacher.html' : '/teacher/'
      });
      if (!isDonut) {
        backend.addSession('cap-' + letter + '-student', {
          role: 'student', actor_id: 'cap-pupil-' + letter, display_name: '합성 학생 ' + letter,
          class_id: 'synthetic-class-' + letter, game_id: 'alley8', entry: '/student/'
        });
      }
    }
    const backendPort = await h.listen(backend.server);
    gateway = await h.startGateway({ backendPort, secret: backend.secret, hostingOrigin: hosting.origin, maxEngines: 4 });
    gateway.hostingRef = hosting;
    report.raw.documented_cap = Number(process.env.THINKGROW_MAX_GAME_ENGINES) || 4;
    report.raw.effective_cap = 4;

    const firstEntries = [];
    for (const token of ['cap-a-teacher', 'cap-f-teacher', 'cap-b-teacher', 'cap-c-teacher']) {
      const started = Date.now();
      const result = await enter(gateway, token);
      firstEntries.push({ token, status: result.entry.status, location: result.location, ms: Date.now() - started });
      check(token + ' engine entry starts', result.entry.status === 200, JSON.stringify({ status: result.entry.status, ms: Date.now() - started, location: result.location }));
    }
    report.raw.first_entries = firstEntries;
    check('four concurrent class-scoped engine processes are running', gateway.engines.size === 4, JSON.stringify([...gateway.engines.keys()]));
    check('all four processes are real child processes with pids', [...gateway.engines.values()].every(e => Number.isInteger(e.child.pid) && e.child.exitCode === null), JSON.stringify([...gateway.engines.values()].map(e => ({ key: e.key, pid: e.child.pid, ready: e.ready }))));
    check('different engine types coexist as separate processes', gateway.engines.has('alley8__synthetic-class-a') && gateway.engines.has('donut__synthetic-class-f') && gateway.engines.get('donut__synthetic-class-f').id === 'donut',
      JSON.stringify([...gateway.engines.keys()]));

    const engineA = engineInfo(gateway, 'alley8', 'synthetic-class-a');
    await h.sleep(250);
    await enter(gateway, 'cap-a-teacher');
    const engineAAgain = engineInfo(gateway, 'alley8', 'synthetic-class-a');
    check('same-type/same-class entry reuses the running engine (no new process)',
      engineAAgain && engineA && engineAAgain.instance === engineA.instance && engineAAgain.pid === engineA.pid && gateway.engines.size === 4,
      JSON.stringify({ before: engineA, after: engineAAgain, count: gateway.engines.size }));

    const fifth = await enter(gateway, 'cap-e-teacher');
    report.raw.fifth = { status: fifth.entry.status, body: fifth.entry.text.slice(0, 300), engines: [...gateway.engines.keys()] };
    check('fifth concurrent entry is rejected, not queued', capacityFailure(fifth.entry) && gateway.engines.size === 4 && !gateway.engines.has('alley8__synthetic-class-e'),
      JSON.stringify(report.raw.fifth));
    const fifthAgain = await enter(gateway, 'cap-e-teacher');
    check('fifth entry remains rejected on immediate retry (no queue drain)', capacityFailure(fifthAgain.entry) && gateway.engines.size === 4, String(fifthAgain.entry.status));

    const cookieA = (await launch(gateway, hosting, 'cap-a-teacher')).cookie;
    const crossClass = await h.httpRequest(gateway.origin + '/play/alley8/class/synthetic-class-b/teacher/', { cookie: cookieA });
    check('class A engine cookie cannot open the class B engine path', [401, 403].includes(crossClass.status) && gateway.engines.size === 4,
      String(crossClass.status) + ' ' + crossClass.text.slice(0, 100));

    // Simulate an engine process crash and verify the gateway reclaims the
    // slot without requiring a request for the same class.
    const victim = gateway.engines.get('alley8__synthetic-class-a');
    const victimPid = victim.child.pid;
    // Force-kill the engine tree to simulate a crash. child.kill() alone did
    // not terminate the Windows child promptly in this harness.
    h.killProcessTree(victim.child);
    await waitExit(victim.child, 10000);
    await waitFor(() => !gateway.engines.has('alley8__synthetic-class-a'), 'crashed engine slot release');
    report.raw.after_crash = {
      killed_pid: victimPid,
      engine_still_in_map: gateway.engines.has('alley8__synthetic-class-a'),
      engines: [...gateway.engines.keys()]
    };
    check('crashed engine slot is released without same-room re-entry', !gateway.engines.has('alley8__synthetic-class-a') && gateway.engines.size === 3,
      JSON.stringify(report.raw.after_crash));

    // Verify that a different class can immediately take the released slot
    // without first requesting the crashed room again.
    const afterCrash = await enter(gateway, 'cap-e-teacher');
    const engineE = engineInfo(gateway, 'alley8', 'synthetic-class-e');
    report.raw.different_class_recovery = {
      status: afterCrash.entry.status,
      new_class_engine: engineE,
      engines: [...gateway.engines.keys()]
    };
    check('different class can claim the reclaimed slot', afterCrash.entry.status === 200 && engineE && gateway.engines.size === 4,
      JSON.stringify(report.raw.different_class_recovery));

    const snapshot = await probeSnapshotScope();
    report.raw.snapshot_scope = snapshot;
    check('EduWorld checkpoint restore rejects a foreign class scope', snapshot.foreign_rejected === true, JSON.stringify(snapshot));
    check('EduWorld checkpoint restore accepts the matching class scope', snapshot.valid_accepted === true, JSON.stringify(snapshot));
  } catch (error) {
    report.error = error.message;
    console.error(error.stack || error.message);
    process.exitCode = 1;
  } finally {
    if (gateway) {
      for (const engine of gateway.engines.values()) {
        try { engine.child.kill(); } catch {}
      }
      try { gateway.server.closeIdleConnections?.(); } catch {}
      await Promise.race([
        gateway.close().catch(() => {}),
        h.sleep(8000)
      ]);
      for (const engine of gateway.engines.values()) {
        try { h.killProcessTree(engine.child); } catch {}
      }
      try { gateway.server.close(); } catch {}
    }
    try { if (backend) backend.server.close(); } catch {}
    try { hosting.server.close(); } catch {}
    report.finished_at = new Date().toISOString();
    report.passed = report.checks.filter(row => row.ok).length;
    report.failed = report.checks.filter(row => !row.ok).length;
    fs.writeFileSync(path.join(RUN_DIR, 'capacity-result.json'), JSON.stringify(report, null, 2));
    const lines = ['# Engine capacity phase-2 run', '', 'Started: ' + report.started_at, '', 'Scope: ' + report.environment.scope, ''];
    for (const row of report.checks) lines.push(`- ${row.ok ? 'PASS' : 'FAIL'} ${row.name}${row.detail ? ` — ${row.detail}` : ''}`);
    for (const item of report.gaps) lines.push(`- GAP ${item}`);
    if (report.error) lines.push('', 'Error: ' + report.error);
    lines.push('', 'Summary: ' + report.passed + ' pass / ' + report.failed + ' fail');
    fs.writeFileSync(path.join(RUN_DIR, 'capacity-result.md'), lines.join('\n'));
  }
})().catch(error => { console.error(error.stack || error.message); process.exitCode = 1; });
