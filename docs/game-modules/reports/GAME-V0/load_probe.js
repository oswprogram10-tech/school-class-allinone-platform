'use strict';
// GAME-V0 measurement 4: how many requests does one class (1 teacher + 30 students) hold open
// at the gateway at the same time? donut and eduworld-3d are run locally with synthetic users
// (no browser). alley8, pico and edu-runner-3d are filled from reading the client code and are
// printed as ESTIMATES by a small model at the end (never mixed with measured numbers).
// Usage:
//   node load_probe.js [--repo <repo root>] [--games donut,eduworld] [--students 30] [--seconds 60]
//        [--scenarios name:movers,...] [--eduworld-source <eduworld-3d-prototype folder that has assets/asset-catalog.json>]
// 127.0.0.1 only. Needs no npm packages. Own child processes are killed at the end.
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const net = require('node:net');
const crypto = require('node:crypto');
const { spawn, spawnSync } = require('node:child_process');

const args = process.argv.slice(2);
const opt = (name, fallback) => { const i = args.indexOf('--' + name); return i >= 0 ? args[i + 1] : fallback; };
const REPO = path.resolve(opt('repo', path.resolve(__dirname, '..', '..', '..', '..')));
const GAMES = opt('games', 'donut,eduworld').split(',').map(s => s.trim());
const STUDENTS = Number(opt('students', 30));
const SECONDS = Number(opt('seconds', 60));
const JOIN_STAGGER_MS = Number(opt('join-stagger-ms', 50));
const EDU_SOURCE = path.resolve(opt('eduworld-source', 'D:/ThinkGrow-Work/thinkgrow-school-apply/experiments/eduworld-3d-prototype'));
const GATEWAY_LATENCY_MS = Number(opt('gateway-latency-ms', 150)); // only for the Little's-law ESTIMATE rows
const TMP = path.join(REPO, 'tests', 'tmp_game_v0');
const OUT = path.join(TMP, 'load_probe.json');
const sleep = ms => new Promise(r => setTimeout(r, ms));
const now = () => performance.now();

// ---------- process helpers ----------
const children = new Set();
function killTree(child) {
  if (!child || !child.pid) return;
  if (process.platform === 'win32') { try { spawnSync('taskkill', ['/PID', String(child.pid), '/T', '/F'], { stdio: 'ignore', windowsHide: true }); } catch {} }
  else { try { child.kill('SIGTERM'); } catch {} }
}
function cleanup() { for (const c of children) killTree(c); children.clear(); }
process.on('exit', cleanup);
process.on('SIGINT', () => { cleanup(); process.exit(130); });
function freePort() {
  return new Promise((resolve, reject) => {
    const s = net.createServer(); s.once('error', reject);
    s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => resolve(p)); });
  });
}
function startNode(argv, { env, cwd }) {
  const child = spawn(process.execPath, argv, { cwd, env: { PATH: process.env.PATH, SYSTEMROOT: process.env.SYSTEMROOT, TEMP: process.env.TEMP, TMP: process.env.TMP, ...env }, stdio: ['ignore', 'pipe', 'pipe'], windowsHide: true });
  children.add(child);
  child.output = '';
  for (const stream of [child.stdout, child.stderr]) stream.on('data', d => { child.output += d.toString(); });
  return child;
}
async function waitFor(fn, ms, label) {
  const t = Date.now();
  while (Date.now() - t < ms) { const v = fn(); if (v) return v; await sleep(50); }
  throw new Error('timeout waiting for ' + label);
}

// ---------- measurement helpers ----------
class Gauge {
  constructor() { this.open = { sse: 0, short: 0 }; this.reset(); }
  total() { return this.open.sse + this.open.short; }
  tick() { const n = now(), dt = n - this.last; this.area += this.total() * dt; this.areaShort += this.open.short * dt; this.last = n; }
  change(kind, d) {
    this.tick(); this.open[kind] += d;
    this.max = Math.max(this.max, this.total()); this.maxShort = Math.max(this.maxShort, this.open.short);
    if (d > 0 && this.recording) { this.started[kind]++; const b = Math.floor((now() - this.t0) / 1000); this.buckets[b] = (this.buckets[b] || 0) + (kind === 'short' ? 1 : 0); }
  }
  reset() { this.last = now(); this.t0 = this.last; this.area = 0; this.areaShort = 0; this.max = this.total(); this.maxShort = this.open.short; this.started = { sse: 0, short: 0 }; this.buckets = []; this.recording = true; this.statuses = {}; }
  report(seconds) {
    this.tick();
    const dur = (this.last - this.t0) / 1000;
    const full = [];
    for (let i = 0; i < Math.floor(dur); i++) full.push(this.buckets[i] || 0);
    return {
      windowSeconds: Number(dur.toFixed(1)),
      concurrentMax: this.max, concurrentMean: Number((this.area / (dur * 1000)).toFixed(2)),
      shortConcurrentMax: this.maxShort, shortConcurrentMean: Number((this.areaShort / (dur * 1000)).toFixed(3)),
      sseOpenAtEnd: this.open.sse,
      shortRequestsStarted: this.started.short, sseOpensStarted: this.started.sse,
      shortPerSecondMean: Number((this.started.short / dur).toFixed(2)), shortPerSecondMax: full.length ? Math.max(...full) : 0,
      statuses: this.statuses,
    };
  }
}
const agent = new http.Agent({ keepAlive: true, maxSockets: Infinity });

function call(gauge, port, method, urlPath, { headers = {}, json } = {}) {
  return new Promise(resolve => {
    const body = json === undefined ? null : Buffer.from(JSON.stringify(json));
    const req = http.request({ host: '127.0.0.1', port, method, path: urlPath, agent, headers: { ...(body ? { 'Content-Type': 'application/json', 'Content-Length': body.length } : {}), ...headers } });
    let done = false;
    const finish = result => { if (done) return; done = true; gauge.change('short', -1); resolve(result); };
    gauge.change('short', +1);
    req.on('response', res => {
      const parts = [];
      res.on('data', d => parts.push(d));
      res.on('end', () => {
        gauge.statuses[res.statusCode] = (gauge.statuses[res.statusCode] || 0) + 1;
        const text = Buffer.concat(parts).toString('utf8');
        let value = null; try { value = JSON.parse(text); } catch {}
        finish({ status: res.statusCode, headers: res.headers, text, value });
      });
      res.on('error', () => finish({ status: 0 }));
    });
    req.on('error', () => finish({ status: 0 }));
    req.setTimeout(15000, () => req.destroy());
    if (body) req.write(body);
    req.end();
  });
}

function openStream(gauge, port, urlPath, headers = {}) {
  const stream = { bytes: 0, events: 0, status: 0, closed: false, windowStartBytes: 0 };
  let req;
  stream.ready = new Promise(resolve => {
    req = http.request({ host: '127.0.0.1', port, method: 'GET', path: urlPath, agent: new http.Agent({ keepAlive: false }), headers: { Accept: 'text/event-stream', ...headers } });
    gauge.change('sse', +1);
    let released = false;
    const release = () => { if (!released) { released = true; gauge.change('sse', -1); stream.closed = true; } };
    req.on('response', res => {
      stream.status = res.statusCode;
      gauge.statuses[res.statusCode] = (gauge.statuses[res.statusCode] || 0) + 1;
      if (res.statusCode !== 200) { res.resume(); res.on('end', () => { release(); resolve(stream); }); return; }
      res.on('data', d => { stream.bytes += d.length; stream.lastChunk = d.length; const t = d.toString('latin1'); let at = t.indexOf('\n\n'); while (at >= 0) { stream.events++; at = t.indexOf('\n\n', at + 2); } });
      res.on('end', release); res.on('close', release); res.on('error', release);
      resolve(stream);
    });
    req.on('error', () => { release(); resolve(stream); });
    req.end();
    stream.close = () => { try { req.destroy(); } catch {} };
  });
  return stream;
}

const cookieJar = () => ({ jar: {}, header() { return Object.entries(this.jar).map(([k, v]) => k + '=' + v).join('; '); }, absorb(res) { const raw = res.headers && res.headers['set-cookie']; for (const c of raw || []) { const first = c.split(';')[0], at = first.indexOf('='); this.jar[first.slice(0, at)] = first.slice(at + 1); } } });

// ---------- donut ----------
async function runDonut() {
  const shim = path.join(TMP, 'loopback_shim.js');
  fs.writeFileSync(shim, "const net=require('net');const orig=net.Server.prototype.listen;net.Server.prototype.listen=function(...a){if(a.length&&typeof a[1]==='string'&&a[1]==='0.0.0.0')a[1]='127.0.0.1';return orig.apply(this,a);};\n");
  const port = await freePort();
  const dir = path.join(REPO, '교사용_프로그램', 'donut');
  const child = startNode(['-r', shim, path.join(dir, 'server.js')], { cwd: dir, env: { CLASSROOM_GAME_PORT: String(port) } });
  await waitFor(() => /가동/.test(child.output) || null, 15000, 'donut start');
  const gauge = new Gauge();
  const teacher = cookieJar();
  const timers = [];
  const streams = [];
  try {
    const page = await call(gauge, port, 'GET', '/teacher.html'); teacher.absorb(page);
    const tHeaders = () => ({ Cookie: teacher.header() });
    const created = await call(gauge, port, 'POST', '/api/room/create', { headers: tHeaders(), json: { title: 'GAME-V0 probe' } });
    const pin = created.value && created.value.pin; if (!pin) throw new Error('room create failed ' + created.status);
    const tSse = openStream(gauge, port, `/api/stream?role=teacher&pin=${pin}&clientId=teacher_probe`, tHeaders()); streams.push(tSse); await tSse.ready;
    const students = [];
    for (let i = 0; i < STUDENTS; i++) {
      const id = 'probe_s' + i;
      await call(gauge, port, 'GET', '/student.html');
      const join = await call(gauge, port, 'POST', '/api/room/join', { json: { pin, studentName: 'S' + i, studentId: id } });
      if (!join.value || !join.value.success) throw new Error('join failed ' + join.status);
      const sse = openStream(gauge, port, `/api/stream?role=student&pin=${pin}&clientId=${id}`); streams.push(sse); await sse.ready;
      students.push({ id, sse, correct: 0 });
      if (JOIN_STAGGER_MS) await sleep(JOIN_STAGGER_MS);
    }
    const joinPeak = { concurrentMax: gauge.max, shortConcurrentMax: gauge.maxShort };
    await call(gauge, port, 'POST', '/api/room/control', { headers: tHeaders(), json: { pin, action: 'start' } });
    // measurement window starts here: all clients connected, game started
    await sleep(500);
    gauge.reset();
    for (const s of students) s.sse.windowStartBytes = s.sse.bytes;
    // client model, from 학생용_프로그램/donut/index.html: /api/status every 3500 ms (never stopped),
    // /api/student/update after each answer (assumed one answer per ~5 s, +-40%).
    for (const s of students) {
      const poll = () => { call(gauge, port, 'GET', '/api/status'); };
      timers.push(setTimeout(() => { poll(); timers.push(setInterval(poll, 3500)); }, Math.random() * 3500));
      const answer = () => {
        s.correct++;
        call(gauge, port, 'POST', '/api/student/update', { json: { pin, studentId: s.id, radius: 40 + s.correct, stage: 1 + (s.correct % 5), correctCount: s.correct, wrongCount: 0 } });
        timers.push(setTimeout(answer, 5000 * (0.6 + Math.random() * 0.8)));
      };
      timers.push(setTimeout(answer, Math.random() * 5000));
    }
    await sleep(SECONDS * 1000);
    const report = gauge.report();
    const perStudent = students.map(s => (s.sse.bytes - s.sse.windowStartBytes) / report.windowSeconds);
    const teacherBytes = tSse.bytes;
    return {
      mode: 'measured (LAN-mode engine bound to 127.0.0.1, no gateway)',
      users: { teacher: 1, students: STUDENTS },
      joinPhasePeak: joinPeak,
      ...report,
      studentSseBytesPerSecondMean: Number((perStudent.reduce((a, b) => a + b, 0) / perStudent.length).toFixed(0)),
      studentSseBytesPerSecondMax: Number(Math.max(...perStudent).toFixed(0)),
      assumptions: ['/api/status every 3.5 s per student (client code never stops it)', 'one /api/student/update per ~5 s per student (assumed answer pace)', 'EventSource never reconnects in the window (donut server never ends a stream; the planned 300 s request limit is not simulated)'],
      littleEstimate: littleEstimate(report),
    };
  } finally {
    timers.forEach(t => { clearTimeout(t); clearInterval(t); });
    for (const s of streams) s.close && s.close();
    killTree(child); children.delete(child);
  }
}

function littleEstimate(report) {
  const extra = report.shortPerSecondMean * GATEWAY_LATENCY_MS / 1000;
  return { note: `ESTIMATE, not measured: long connections + (short req/s x ${GATEWAY_LATENCY_MS} ms gateway latency)`, shortInFlightMean: Number(extra.toFixed(2)), totalMean: Number((report.sseOpenAtEnd + extra).toFixed(2)) };
}

// ---------- eduworld-3d ----------
function copyEduworld(destination) {
  fs.rmSync(destination, { recursive: true, force: true });
  const skip = new Set(['assets', 'node_modules', 'tests', '.git']);
  const from = path.join(REPO, 'experiments', 'eduworld-3d-prototype');
  const walk = (src, dst) => {
    fs.mkdirSync(dst, { recursive: true });
    for (const e of fs.readdirSync(src, { withFileTypes: true })) {
      if (skip.has(e.name) && src === from) continue;
      if (e.isDirectory()) walk(path.join(src, e.name), path.join(dst, e.name));
      else if (e.isFile()) fs.copyFileSync(path.join(src, e.name), path.join(dst, e.name));
    }
  };
  walk(from, destination);
  // src/assets.js does require('../assets/asset-catalog.json') at load time. The catalog is the only asset file copied (read from the original, which is not written to).
  fs.mkdirSync(path.join(destination, 'assets'), { recursive: true });
  fs.copyFileSync(path.join(EDU_SOURCE, 'assets', 'asset-catalog.json'), path.join(destination, 'assets', 'asset-catalog.json'));
}

async function runEduworld(scenario) {
  // scenario: { name, movers }  movers = how many students hold a movement key all the time (10 Hz, one request at a time)
  const copy = path.join(TMP, 'eduworld-copy');
  if (!fs.existsSync(path.join(copy, 'server.cjs'))) copyEduworld(copy);
  const dataDir = path.join(TMP, 'eduworld-data-' + scenario.name);
  fs.rmSync(dataDir, { recursive: true, force: true });
  const port = await freePort();
  const child = startNode([path.join(copy, 'server.cjs')], { cwd: copy, env: { CLASSROOM_GAME_PORT: String(port), EDUWORLD_DATA_DIR: dataDir } });
  const setup = await waitFor(() => (child.output.match(/#setup=([A-Za-z0-9_-]+)/) || [])[1], 20000, 'eduworld start: ' + child.output.slice(0, 300));
  const Lessons = require(path.join(copy, 'src', 'lessons.js'));
  const gauge = new Gauge();
  const timers = [], streams = [];
  let stopped = false;
  const tabIdOf = () => crypto.randomUUID();
  try {
    const teacher = cookieJar();
    const base = { 'X-EduWorld-Request': '1' };
    const T = async (method, p, json, extra = {}) => { const r = await call(gauge, port, method, p, { headers: { ...base, Cookie: teacher.header(), ...extra }, json }); teacher.absorb(r); return r; };
    let r = await T('POST', '/api/register', { username: 'probe.teacher', name: 'probe', pass: 'Probe-only-password-2026' }, { 'X-Setup-Token': setup });
    if (r.status !== 200) throw new Error('register ' + r.status);
    const row = (await T('POST', '/api/classes', { title: 'probe', names: Array.from({ length: STUDENTS }, (_, i) => 'S' + (i + 1)) })).value;
    const lesson = (await T('POST', '/api/lessons', Lessons.defaultLesson('english'))).value;
    const students = [];
    for (const entry of row.students) {
      const jar = cookieJar();
      const joined = await call(gauge, port, 'POST', '/api/join', { headers: base, json: { classCode: row.code, studentCode: entry.code } }); jar.absorb(joined);
      const id = joined.value.actor.id;
      const s = { id, jar, tabId: tabIdOf(), seq: 0, busy: false, stream: null, cycles: 0 };
      s.headers = () => ({ ...base, 'X-EduWorld-Student': id, 'X-EduWorld-Tab': s.tabId, Cookie: s.jar.header() });
      const c = await call(gauge, port, 'POST', '/api/connect', { headers: s.headers(), json: { tabId: s.tabId } });
      if (c.status !== 200) throw new Error('connect ' + c.status);
      students.push(s);
    }
    const started = await T('POST', '/api/start', { classId: row.id, lessonId: lesson.id, practice: true });
    if (started.status !== 200) throw new Error('start ' + started.status + ' ' + started.text.slice(0, 100));
    const runId = started.value.run.id;
    const query = s => '/api/events?' + new URLSearchParams({ classId: row.id, tabId: s.tabId, student: s.id });
    // From server.cjs: in platform (proxy) mode the server ends every event stream after 15 s; src/room.js then waits
    // recoveryDelay = 500 ms, POSTs /api/connect {recover:true}, GETs /api/state and opens a new EventSource. The standalone
    // server used here never ends streams, so the client side is made to do the same cycle (CYCLE_MS = 0 turns it off).
    const CYCLE_MS = Number(opt('eduworld-sse-cycle-ms', 15000));
    const startStream = async (s, first) => {
      if (stopped) return;
      const sse = openStream(gauge, port, query(s), { Cookie: s.jar.header() }); s.stream = sse; streams.push(sse);
      await sse.ready;
      if (CYCLE_MS && !stopped) timers.push(setTimeout(async () => {
        if (stopped) return; sse.close(); s.cycles++;
        await sleep(500);
        if (stopped) return;
        await call(gauge, port, 'POST', '/api/connect', { headers: s.headers(), json: { tabId: s.tabId, recover: true } });
        await call(gauge, port, 'GET', '/api/state?' + new URLSearchParams({ classId: row.id }), { headers: s.headers() });
        startStream(s, false);
      }, CYCLE_MS));
    };
    const tab = tabIdOf();
    const tStream = openStream(gauge, port, '/api/events?' + new URLSearchParams({ classId: row.id, tabId: tab }), { Cookie: teacher.header() }); streams.push(tStream); await tStream.ready;
    for (const s of students) { await startStream(s, true); if (JOIN_STAGGER_MS) await sleep(JOIN_STAGGER_MS); }
    const joinPeak = { concurrentMax: gauge.max, shortConcurrentMax: gauge.maxShort };
    await sleep(1000);
    gauge.reset();
    
    const byteBase = new Map(streams.map(st => [st, st.bytes])), eventBase = new Map(streams.map(st => [st, st.events]));
    // teacher: room.html SSE (above) + teacher.html live() poll of /api/state every 1500 ms while the run panel is open (src/teacher.js)
    timers.push(setInterval(() => { T('GET', '/api/state?' + new URLSearchParams({ classId: row.id })); }, 1500));
    // students: runner clients post /api/command move every 100 ms, one at a time (src/room.js 'busy' flag)
    // runners are the odd positions in the default pairing (tests/load.test.cjs does the same); the worst case adds the even ones
    const order = [...students.filter((_, i) => i % 2 === 1), ...students.filter((_, i) => i % 2 === 0)];
    order.slice(0, scenario.movers).forEach((s, idx) => {
      const loop = async () => {
        if (stopped) return;
        if (!s.busy) {
          s.busy = true;
          await call(gauge, port, 'POST', '/api/command', { headers: s.headers(), json: { classId: row.id, runId, round: 0, requestId: crypto.randomUUID(), action: 'move', seq: ++s.seq, x: 1, z: 0 } });
          s.busy = false;
        }
      };
      timers.push(setTimeout(() => timers.push(setInterval(loop, 100)), idx * 7));
    });
    await sleep(SECONDS * 1000);
    stopped = true;
    const report = gauge.report();
    // bytes: sum over every stream object opened since the window began
    const allBytes = streams.reduce((n, st) => n + (st.bytes - (byteBase.get(st) || 0)), 0);
    return {
      mode: `measured (standalone engine on 127.0.0.1; 15 s event-stream cycle emulated by the client: ${CYCLE_MS ? 'on' : 'off'})`,
      scenario: scenario.name, movers: scenario.movers,
      users: { teacher: 1, students: STUDENTS },
      joinPhasePeak: joinPeak,
      ...report,
      sseCyclesInWindow: students.reduce((n, s) => n + s.cycles, 0),
      allSseBytesPerSecondPerClientMean: Number((allBytes / report.windowSeconds / (STUDENTS + 1)).toFixed(0)),
      eventsPerSecondPerClientMean: Number((streams.reduce((n, st) => n + (st.events - (eventBase.get(st) || 0)), 0) / report.windowSeconds / (STUDENTS + 1)).toFixed(1)),
      lastSnapshotChunkBytes: students[0].stream && students[0].stream.lastChunk,
      assumptions: ['teacher polls /api/state every 1.5 s (teacher.js) and also holds the room.html event stream', 'movers hold a key 100% of the time (10 Hz, one request in flight each)', 'lesson mode (practice run), snapshot size comes from the default english lesson'],
      littleEstimate: littleEstimate(report),
    };
  } finally {
    stopped = true;
    timers.forEach(t => { clearTimeout(t); clearInterval(t); });
    for (const s of streams) s.close && s.close();
    killTree(child); children.delete(child);
  }
}

// ---------- code-reading model for the three games that are not run ----------
function readingModel() {
  const n = STUDENTS + 1;
  const s = STUDENTS;
  return {
    note: 'ESTIMATE from reading client code, not measured. long = connections held open; short = requests per second',
    alley8: { long: n, shortPerSecond: Number((s / 1.8).toFixed(1)), basis: '1 WebSocket per client (/ws/student, /ws/teacher); student page polls GET /api/status every 1.8 s and never stops; progress goes over the WebSocket; students never reconnect, teacher retries every 2.5 s' },
    pico: { long: n, shortPerSecond: Number((s / 3.5).toFixed(1)), basis: '1 WebSocket per client; student page polls GET /api/status every 3.5 s and never stops; stage-clear events go over the WebSocket; no automatic reconnect' },
    'edu-runner-3d': { long: n, shortPerSecond: 0, basis: 'Socket.IO with default transports (long-poll first, then upgrade to WebSocket): about 3-4 short requests per client at connect, then 1 WebSocket; game events are emitted over the socket; Socket.IO reconnects automatically (1-5 s random delay) and room.js re-sends room:join' },
  };
}

async function main() {
  fs.mkdirSync(TMP, { recursive: true });
  const result = { startedAt: new Date().toISOString(), students: STUDENTS, seconds: SECONDS, node: process.version, games: {} };
  if (GAMES.includes('donut')) { console.log('donut ...'); result.games.donut = await runDonut(); console.log(JSON.stringify(result.games.donut)); }
  if (GAMES.includes('eduworld')) {
    result.games.eduworld = {};
    const scenarios = opt('scenarios', null) ? opt('scenarios').split(',').map(x => { const [name, movers] = x.split(':'); return { name, movers: Number(movers) }; }) : [{ name: 'lesson-15-runners', movers: Math.floor(STUDENTS / 2) }, { name: 'worst-all-30-moving', movers: STUDENTS }];
    for (const scenario of scenarios) {
      console.log('eduworld ' + scenario.name + ' ...');
      result.games.eduworld[scenario.name] = await runEduworld(scenario);
      console.log(JSON.stringify(result.games.eduworld[scenario.name]));
    }
  }
  result.codeReading = readingModel();
  result.finishedAt = new Date().toISOString();
  fs.writeFileSync(OUT, JSON.stringify(result, null, 2));
  console.log('written', OUT);
}

main().then(() => { cleanup(); agent.destroy(); process.exit(0); }, error => { console.error(error); cleanup(); process.exit(1); });
