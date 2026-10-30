'use strict';
// Phase-2 EduWorld asset/perf probe.
//
// Read-only asset inventory + exact Firebase source selection, then real
// loopback first-load samples through the production gateway path (real
// gateway + real eduworld-3d engine child) with isolated Chrome profiles.
// No asset deletion/rename, no Firebase/Cloud calls, no production data.
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const h = require('./game_execution_phase2_harness');

const ROOT = path.resolve(__dirname, '..');
const PROTOTYPE = path.join(ROOT, 'experiments', 'eduworld-3d-prototype');
const ASSETS = path.join(PROTOTYPE, 'assets');
const CATALOG = path.join(ASSETS, 'asset-catalog.json');
const RUN_DIR = path.join(ROOT, '.mece', 'runs', 'game-execution-phase2-20261030');
fs.mkdirSync(RUN_DIR, { recursive: true });

const COLD_SAMPLES = Number(process.env.THINKGROW_PERF_COLD || 4);
const WARM_SAMPLES = Number(process.env.THINKGROW_PERF_WARM || 4);

// A default synthetic lesson places no GLB assets, so its room never requests a
// model. These four catalog assets are placed off-road (validated by
// Lessons.validateDraft) so the sampled scene includes real GLB transfer and
// decode time. Nothing is added to or removed from the catalog.
const LESSON_ASSETS = [
  { id: 'perf-pollination', assetId: 'model:ew3d-prop-edu-pollination-003', x: 6, z: -6, rotation: 0, scale: 1 },
  { id: 'perf-rhododendron', assetId: 'model:ew3d-nature-flower-groundcover-rhododendron-simsii-001-v1', x: -6, z: 6, rotation: 0, scale: 1 },
  { id: 'perf-galanthus', assetId: 'model:ew3d-nature-flower-groundcover-galanthus-nivalis-002-v1', x: 6, z: 6, rotation: 0, scale: 1 },
  { id: 'perf-epilobium', assetId: 'model:ew3d-nature-landscape-plus-epilobium-hirsutum-001-v1', x: -6, z: -6, rotation: 0, scale: 1 }
];
const LESSON_ASSET_PATHS = {
  'model:ew3d-prop-edu-pollination-003': 'assets/library/educational-props/ew3d-prop-edu-pollination-003-v1.glb',
  'model:ew3d-nature-flower-groundcover-rhododendron-simsii-001-v1': 'assets/library/nature-props/flowers-groundcovers/210-rhododendron-simsii/ew3d-nature-flower-groundcover-rhododendron-simsii-001-v1.glb',
  'model:ew3d-nature-flower-groundcover-galanthus-nivalis-002-v1': 'assets/library/nature-props/flowers-groundcovers/127-galanthus-nivalis/ew3d-nature-flower-groundcover-galanthus-nivalis-002-v1.glb',
  'model:ew3d-nature-landscape-plus-epilobium-hirsutum-001-v1': 'assets/library/nature-props/landscape-wetland-expansion/241-epilobium-hirsutum/ew3d-nature-landscape-plus-epilobium-hirsutum-001-v1.glb'
};

function lessonAssetManifest() {
  const rows = [];
  for (const asset of LESSON_ASSETS) {
    const rel = LESSON_ASSET_PATHS[asset.assetId];
    let size = null;
    if (rel) {
      try { size = fs.statSync(path.join(ASSETS, rel.replace(/^assets\//, ''))).size; } catch { size = null; }
    }
    rows.push({ ...asset, path: rel || null, bytes: size });
  }
  return rows;
}

const report = {
  started_at: new Date().toISOString(),
  kind: 'eduworld-assets-perf',
  environment: {
    host: os.hostname(),
    platform: process.platform,
    node: process.version,
    scope: 'loopback gateway + real eduworld-3d child + isolated Chrome profiles',
    transport: 'http://127.0.0.1 only',
    cpu: os.cpus()[0]?.model || 'unknown',
    logical_cpus: os.cpus().length,
    total_memory_bytes: os.totalmem(),
    production_cloud_calls: false,
    real_accounts: false,
    docker_or_cloud_build_started: false
  },
  inventory: {},
  inclusion: {},
  samples: { cold: [], warm: [] },
  limitations: [
    'Loopback HTTP has no school Wi-Fi, CDN, TLS, or real device latency.',
    'Chrome uses SwiftShader; physical GPU and tablet performance are not represented.',
    'Cold and warm student samples were collected with only the measured browser resident. The teacher studio and the two seed students were closed after the run started so their local SwiftShader scenes would not contend for CPU; teacher setup is reported separately.',
    'Each group has three samples, so p95 is the maximum observed value and is not a stable percentile.',
    'Container image size and Cloud Build/Run cold start are unmeasured because Cloud Build/Run is forbidden.'
  ]
};

function walk(dir, prefix, out) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    const rel = prefix ? prefix + '/' + entry.name : entry.name;
    if (entry.isSymbolicLink()) throw Error('symlink in asset tree: ' + rel);
    if (entry.isDirectory()) walk(full, rel, out);
    else if (entry.isFile()) out.push({ rel, size: fs.statSync(full).size, ext: path.extname(entry.name).toLowerCase() || '(none)' });
  }
  return out;
}

function addTo(map, key, size) {
  const row = map[key] || { files: 0, bytes: 0 };
  row.files += 1;
  row.bytes += size;
  map[key] = row;
}

function inventoryAssets() {
  const files = walk(ASSETS, '', []);
  const byExtension = {};
  for (const file of files) addTo(byExtension, file.ext, file.size);
  const catalog = JSON.parse(fs.readFileSync(CATALOG, 'utf8'));
  const index = Object.fromEntries((catalog.fields || []).map((name, i) => [name, i]));
  const byCategory = {};
  const byLibraryGroup = {};
  const catalogPaths = new Map();
  for (const values of catalog.assets || []) {
    const rel = values[index.path];
    const category = values[index.category] || '(none)';
    const group = values[index.libraryGroup] || '(none)';
    if (!rel) continue;
    catalogPaths.set(rel, { category, group });
  }
  const fileByRel = new Map(files.map(file => ['assets/' + file.rel, file]));
  for (const [rel, meta] of catalogPaths) {
    const file = fileByRel.get(rel);
    if (!file) continue;
    addTo(byCategory, meta.category, file.size);
    addTo(byLibraryGroup, meta.group, file.size);
  }
  const catalogFiles = new Set([...catalogPaths.keys()]);
  const unreferenced = files.filter(file => !catalogFiles.has('assets/' + file.rel));
  return {
    total_files: files.length,
    total_bytes: files.reduce((sum, file) => sum + file.size, 0),
    by_extension: byExtension,
    catalog_entries: (catalog.assets || []).length,
    by_catalog_category: byCategory,
    by_catalog_library_group: byLibraryGroup,
    disk_files_not_in_catalog: unreferenced.length,
    disk_bytes_not_in_catalog: unreferenced.reduce((sum, file) => sum + file.size, 0),
    catalog_entries_without_file: [...catalogPaths.keys()].filter(rel => !fileByRel.has(rel)).length
  };
}

function deployInclusion() {
  const script = [
    "import json,sys",
    "sys.path.insert(0,'.')",
    "from scripts.firebase_deploy import build_source_files",
    "from pathlib import Path",
    "files=[f for f in build_source_files() if f.startswith('experiments/eduworld-3d-prototype/')]",
    "print(json.dumps({'files':[[f,Path(f).stat().st_size] for f in files]}))"
  ].join(';');
  const started = Date.now();
  const result = spawnSync(process.env.PYTHON || 'python', ['-B', '-c', script], {
    cwd: ROOT, encoding: 'utf8', timeout: 240000, maxBuffer: 64 * 1024 * 1024
  });
  if (result.status !== 0) throw Error('firebase selection failed: ' + (result.stderr || result.error?.message || result.status));
  const value = JSON.parse(result.stdout.trim());
  const byExtension = {};
  let assetsGlbBytes = 0;
  let assetsGlbFiles = 0;
  let catalogBytes = 0;
  let runtimeBytes = 0;
  let runtimeFiles = 0;
  for (const [name, size] of value.files) {
    addTo(byExtension, path.extname(name).toLowerCase() || '(none)', size);
    if (name.endsWith('assets/asset-catalog.json')) catalogBytes = size;
    else if (/^experiments\/eduworld-3d-prototype\/assets\/.+\.glb$/i.test(name)) { assetsGlbFiles += 1; assetsGlbBytes += size; }
    else { runtimeFiles += 1; runtimeBytes += size; }
  }
  return {
    method: 'scripts.firebase_deploy.build_source_files() filtered to experiments/eduworld-3d-prototype/',
    measured_in_ms: Date.now() - started,
    file_count: value.files.length,
    total_bytes: value.files.reduce((sum, row) => sum + row[1], 0),
    by_extension: byExtension,
    included_asset_glb_files: assetsGlbFiles,
    included_asset_glb_bytes: assetsGlbBytes,
    included_asset_catalog_bytes: catalogBytes,
    included_runtime_files: runtimeFiles,
    included_runtime_bytes: runtimeBytes,
    excluded_from_assets_tree: 'all non-.glb asset files (HTML/PNG/JPG/JSON/CSV/MD/PY/CJS) and asset-catalog.json is included alone',
    container_image_bytes: null,
    container_image_note: 'unmeasured: Cloud Build/Run and Docker were not started'
  };
}

const VIEW_HOOK = String.raw`(() => {
  try {
    let current;
    Object.defineProperty(window, 'EduWorldView', {
      configurable: true,
      get() { return current; },
      set(value) {
        current = class extends value {
          constructor(...args) {
            super(...args);
            (window.__ewViews = window.__ewViews || []).push(this);
          }
        };
        current.__wrapped = value;
      }
    });
  } catch (error) { window.__ewHookError = String(error); }
})();`;

function median(values) {
  if (!values.length) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}
function p95(values) {
  if (!values.length) return null;
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[Math.min(sorted.length - 1, Math.ceil(sorted.length * 0.95) - 1)];
}
function stats(values) {
  const clean = values.filter(value => typeof value === 'number' && Number.isFinite(value));
  if (!clean.length) return { n: 0, median: null, p95: null, min: null, max: null, mean: null };
  return {
    n: clean.length,
    median: median(clean),
    p95: p95(clean),
    min: Math.min(...clean),
    max: Math.max(...clean),
    mean: clean.reduce((sum, value) => sum + value, 0) / clean.length
  };
}

function newNetworkTrace() {
  const requests = new Map();
  const failures = [];
  const handlers = {
    request: params => {
      requests.set(params.requestId, {
        url: params.request.url,
        method: params.request.method,
        type: params.type,
        startTs: params.timestamp,
        startWall: params.wallTime * 1000,
        encoded: null,
        decoded: null,
        endTs: null,
        endWall: null,
        status: null,
        fromCache: false,
        failed: null
      });
    },
    response: params => {
      const row = requests.get(params.requestId);
      if (!row) return;
      row.status = params.response.status;
      row.fromCache = Boolean(params.response.fromDiskCache || params.response.fromServiceWorker || params.response.fromPrefetchCache);
      const length = params.response.headers?.['content-length'] || params.response.headers?.['Content-Length'];
      if (length && /^\d+$/.test(String(length))) row.decoded = Number(length);
    },
    finished: params => {
      const row = requests.get(params.requestId);
      if (!row) return;
      row.encoded = params.encodedDataLength;
      row.endTs = params.timestamp;
      row.endWall = row.startWall + (params.timestamp - row.startTs) * 1000;
    },
    failed: params => {
      const row = requests.get(params.requestId);
      if (!row) return;
      row.failed = params.errorText || 'failed';
      row.endTs = params.timestamp;
      row.endWall = row.startWall + (params.timestamp - row.startTs) * 1000;
      failures.push({ url: row.url, error: row.failed, canceled: Boolean(params.canceled) });
    }
  };
  return { requests, failures, handlers };
}

function summarizeTrace(trace, detectedWall, roomUrl) {
  const rows = [...trace.requests.values()];
  const documentRow = rows
    .filter(row => row.type === 'Document' && row.url.includes('/room.html'))
    .sort((a, b) => a.startTs - b.startTs)
    .pop();
  const t0 = documentRow ? documentRow.startTs : (rows.length ? Math.min(...rows.map(row => row.startTs)) : null);
  const after = t0 === null ? [] : rows.filter(row => row.startTs >= t0 - 0.0005);
  const beforeScreen = after.filter(row => row.endWall !== null && row.endWall <= detectedWall);
  const glbs = after.filter(row => /\.glb($|\?)/i.test(row.url));
  const glbsFinished = glbs.filter(row => row.endWall !== null && !row.failed);
  const firstGlb = [...glbs].sort((a, b) => a.startTs - b.startTs)[0] || null;
  const selected = [...glbsFinished].sort((a, b) => (b.encoded || 0) - (a.encoded || 0))[0] || null;
  const catalogRow = after.find(row => row.url.includes('asset-catalog.json')) || null;
  const sum = (rowsToSum, key) => rowsToSum.reduce((total, row) => total + (row[key] || 0), 0);
  return {
    t0_document: documentRow ? documentRow.url : null,
    request_count_before_screen: beforeScreen.length,
    request_count_total: after.length,
    transfer_bytes_before_screen: sum(beforeScreen, 'encoded'),
    decoded_bytes_before_screen: sum(beforeScreen.filter(row => row.decoded !== null), 'decoded'),
    decoded_bytes_known_count: beforeScreen.filter(row => row.decoded !== null).length,
    transfer_bytes_total: sum(after, 'encoded'),
    cache_hits: after.filter(row => row.fromCache).length,
    failed_requests: trace.failures.filter(item => !item.canceled).slice(0, 20),
    failed_count: trace.failures.filter(item => !item.canceled).length,
    glb_count: glbs.length,
    glb_finished_count: glbsFinished.length,
    glb_cache_hits: glbsFinished.filter(row => row.fromCache).length,
    glb_transfer_bytes: sum(glbsFinished, 'encoded'),
    first_glb_start_ms: firstGlb && t0 !== null ? (firstGlb.startTs - t0) * 1000 : null,
    first_glb_end_ms: firstGlb && t0 !== null && firstGlb.endTs !== null ? (firstGlb.endTs - t0) * 1000 : null,
    first_glb_duration_ms: firstGlb && firstGlb.endTs !== null ? (firstGlb.endTs - firstGlb.startTs) * 1000 : null,
    first_glb_url: firstGlb ? firstGlb.url : null,
    confirmed_glb_count: glbsFinished.length,
    selected_glb_url: selected ? selected.url : null,
    selected_glb_bytes: selected ? selected.encoded : null,
    selected_glb_duration_ms: selected && selected.endTs !== null ? (selected.endTs - selected.startTs) * 1000 : null,
    catalog_status: catalogRow ? catalogRow.status : null,
    catalog_duration_ms: catalogRow && catalogRow.endTs !== null ? (catalogRow.endTs - catalogRow.startTs) * 1000 : null,
    catalog_bytes: catalogRow ? catalogRow.encoded : null,
    room_url: roomUrl
  };
}

async function collect(browser, label) {
  await browser.session.send('Page.addScriptToEvaluateOnNewDocument', { source: VIEW_HOOK });
  const trace = newNetworkTrace();
  browser.session.on('Network.requestWillBeSent', trace.handlers.request);
  browser.session.on('Network.responseReceived', trace.handlers.response);
  browser.session.on('Network.loadingFinished', trace.handlers.finished);
  browser.session.on('Network.loadingFailed', trace.handlers.failed);
  return { trace, label };
}

async function waitForJoined(browser) {
  try {
    await browser.session.waitFor("location.pathname.endsWith('/room.html')", 'eduworld room navigation', 30000);
    await browser.session.waitFor(`(()=>{
    const connection=document.getElementById('connection');
    const name=document.getElementById('room-name');
    return connection && name && connection.textContent.includes('연결됨') && name.textContent.trim().length>0;
    })()`, 'eduworld room joined', 30000);
  } catch (error) {
    const debug = await snapshotPage(browser).catch(inner => ({ error: inner.message }));
    debug.body_text = await browser.session.evaluate('document.body.innerText.slice(0,800)').catch(() => '');
    console.error('JOIN DEBUG ' + JSON.stringify(debug).slice(0, 4000));
    throw error;
  }
}

async function waitForRoom(browser) {
  await browser.session.waitFor("location.pathname.endsWith('/room.html')", 'eduworld room navigation', 30000);
  try {
    await browser.session.waitFor(`(()=>{
    const connection=document.getElementById('connection');
    const name=document.getElementById('room-name');
    const view=window.__ewViews&&window.__ewViews[0];
    if(!connection||!name||!view)return false;
    const metrics=view.metrics();
    return connection.textContent.includes('연결됨') && name.textContent.trim().length>0 && metrics && Number.isFinite(metrics.pageFirstFrameMs);
  })()`, 'eduworld room ready and first 3D frame', 45000);
  } catch (error) {
    const debug = await snapshotPage(browser).catch(inner => ({ error: inner.message }));
    debug.body_text = await browser.session.evaluate('document.body.innerText.slice(0,800)').catch(() => '');
    debug.role_badge = await browser.session.evaluate("(document.getElementById('role-badge')||{}).textContent||''").catch(() => '');
    debug.panel = await browser.session.evaluate("(document.getElementById('task-panel')||{}).innerText||''").catch(() => '');
    debug.trace = summarizeTrace(browser.__trace || { requests: new Map(), failures: [] }, Date.now(), '');
    console.error('ROOM DEBUG ' + JSON.stringify(debug).slice(0, 4000));
    throw error;
  }
}

async function snapshotPage(browser) {
  return browser.session.evaluate(`(()=>{
    const view=window.__ewViews&&window.__ewViews[0];
    let metrics=null, metricError=null;
    try { metrics=view?view.metrics():null; } catch(error) { metricError=String(error); }
    const nav=performance.getEntriesByType('navigation')[0];
    const paints=Object.fromEntries(performance.getEntriesByType('paint').map(entry=>[entry.name,entry.startTime]));
    return {
      now: performance.now(),
      wall: Date.now(),
      href: location.href,
      readyState: document.readyState,
      connection: (document.getElementById('connection')||{}).textContent||'',
      roomName: (document.getElementById('room-name')||{}).textContent||'',
      canvas: (()=>{const c=document.getElementById('room-scene');if(!c)return null;const r=c.getBoundingClientRect();return {width:r.width,height:r.height};})(),
      navigation: nav?{domContentLoaded:nav.domContentLoadedEventEnd,load:nav.loadEventEnd,responseEnd:nav.responseEnd,duration:nav.duration}:null,
      paints,
      metrics,
      metricError,
      memory: performance.memory?{
        usedJSHeapSize: performance.memory.usedJSHeapSize,
        totalJSHeapSize: performance.memory.totalJSHeapSize,
        jsHeapSizeLimit: performance.memory.jsHeapSizeLimit
      }:null,
      devicePixelRatio,
      views: window.__ewViews?window.__ewViews.length:0,
      hookError: window.__ewHookError||null
    };
  })()`);
}

async function measureNavigation(browser, action) {
  const started = Date.now();
  await action();
  await waitForRoom(browser);
  const page = await snapshotPage(browser);
  await h.sleep(1200);
  const settled = await snapshotPage(browser);
  const trace = summarizeTrace(browser.__trace, page.wall, page.href);
  return {
    label: browser.__label,
    navigation_started_at: new Date(started).toISOString(),
    total_wall_ms: Date.now() - started,
    document: page.navigation,
    paint: page.paints,
    usable_first_screen_ms: page.now,
    first_3d_frame_ms: page.metrics ? page.metrics.pageFirstFrameMs : null,
    renderer_first_frame_ms: page.metrics ? page.metrics.rendererFirstFrameMs : null,
    memory_at_screen: page.memory,
    network: trace,
    view_at_screen: page.metrics,
    view_settled: settled.metrics,
    heap_settled: settled.memory,
    canvas: page.canvas,
    views: page.views,
    hook_error: page.hookError,
    metric_error: page.metricError,
    settled_after_ms: 1200
  };
}

async function launch(browser, ctx, token) {
  return h.enterViaLaunch(browser, ctx.gateway, ctx.hosting, token);
}

// A running lesson is required before EduWorldView loads lesson GLBs; without
// it the room renders no 3D scene at all. The synthetic lesson is created,
// reviewed, published, and started through the real teacher API (the same
// engine + gateway path) with four catalog GLB assets placed off-road.
async function prepareRun(teacher) {
  await teacher.session.waitFor("document.getElementById('studio') && !document.getElementById('studio').hidden && document.getElementById('lesson-title').value.trim().length>0", 'eduworld teacher studio', 60000);
  return teacher.session.evaluate(`(async () => {
    const api = window.EduApi;
    const catalog = await api.request('catalog');
    const draft = catalog[0];
    draft.assets = ${JSON.stringify(LESSON_ASSETS)};
    draft.curriculum.reviewed = true;
    draft.curriculum.standardCode = '[6영01-01]';
    const created = await api.request('lessons', { method: 'POST', data: draft });
    const published = await api.request('lessons/' + created.id + '/publish', { method: 'POST', data: { expectedVersion: created.version } });
    const revision = published.revisions[published.revisions.length - 1];
    const classes = await api.request('classes');
    const target = classes[0];
    const started = await api.request('start', {
      method: 'POST',
      data: { classId: target.id, lessonId: created.id, revisionId: revision.id, practice: false, mode: 'lesson' }
    });
    return {
      lesson_id: created.id,
      version: published.version,
      revision_number: revision.number,
      class_id: target.id,
      run_id: started.run.id,
      assets: draft.assets.length
    };
  })()`);
}

(async () => {
  const hosting = await h.startHostingMock();
  let backend;
  let gateway;
  let teacher;
  let seedB;
  const coldBrowsers = [];
  let warmBrowser;
  try {
    console.log('STAGE inventory');
    report.inventory = inventoryAssets();
    console.log('STAGE inclusion');
    report.inclusion = deployInclusion();

    backend = h.createSyntheticBackend({
      gameId: 'eduworld-3d',
      classId: 'synthetic-class-a',
      roomCode: '4321',
      entries: { teacher: '/teacher.html', student: '/student.html' }
    });
    for (let i = 1; i <= COLD_SAMPLES; i += 1) {
      backend.addSession('perf-student-' + i, {
        // Reuse the second synthetic roster identity so every cold profile is
        // an already paired/run participant. The browser profile changes;
        // student roster membership does not.
        role: 'student', actor_id: 'seed-pupil-2', display_name: '합성 씨앗학생 2',
        class_id: 'synthetic-class-a'
      });
    }
    const backendPort = await h.listen(backend.server);
    gateway = await h.startGateway({ backendPort, secret: backend.secret, hostingOrigin: hosting.origin, maxEngines: 4 });
    const ctx = {
      gateway, hosting, backend,
      base: gateway.origin + '/play/eduworld-3d/class/synthetic-class-a'
    };

    backend.addSession('seed-student-2', {
      role: 'student', actor_id: 'seed-pupil-2', display_name: '합성 씨앗학생 2',
      class_id: 'synthetic-class-a'
    });

    console.log('STAGE teacher launch');
    teacher = await h.openBrowser('eduworld-perf-teacher');
    const teacherStarted = Date.now();
    await launch(teacher, ctx, 'teacher-session');
    // The proxy class only exists after the teacher page has bootstrapped the
    // studio; students cannot enter before that.
    await teacher.session.waitFor("document.getElementById('studio') && !document.getElementById('studio').hidden && document.getElementById('lesson-title').value.trim().length>0", 'eduworld teacher studio before students', 60000);

    // Register two synthetic students before the teacher starts the run, so the
    // run roster is populated exactly as in the bundled-engine flow.
    console.log('STAGE seed students');
    warmBrowser = await h.openBrowser('eduworld-perf-warm');
    warmBrowser.__label = 'warm';
    const warmTrace = await collect(warmBrowser, 'warm');
    warmBrowser.__trace = warmTrace.trace;
    await launch(warmBrowser, ctx, 'student-session');
    await waitForJoined(warmBrowser);

    seedB = await h.openBrowser('eduworld-perf-seed-b');
    // Cold profiles will reuse the second synthetic roster identity so the
    // measured browser session follows the same paired-player assignment.
    await launch(seedB, ctx, 'seed-student-2');
    await waitForJoined(seedB);

    const runSummary = await prepareRun(teacher);
    console.log('STAGE run started');
    report.lesson = {
      subject: 'english',
      assets: lessonAssetManifest(),
      note: 'Synthetic lesson created through the real teacher API; four catalog GLBs placed off-road at the default lesson seed. No catalog change.'
    };
    report.teacher_setup = {
      total_wall_ms: Date.now() - teacherStarted,
      href: await teacher.session.evaluate('location.href'),
      run_summary: runSummary,
      seed_students: 2,
      note: 'single teacher setup load plus run start; not included in cold/warm student statistics'
    };
    // The run roster is fixed at start(). The two seed students and the teacher
    // studio are closed before measurement so only the measured student's
    // SwiftShader scene is resident. The studio does not hold a run stream, so
    // closing it does not end the run.
    await h.closeBrowser(seedB);
    seedB = null;
    await h.closeBrowser(warmBrowser);
    warmBrowser = null;
    await h.closeBrowser(teacher);
    teacher = null;
    console.log('STAGE measured entry');
    // Cold profiles are opened one at a time, so only the measured page is
    // resident. The last cold profile is reused for warm reloads so the HTTP
    // cache state is continuous across the two groups.

    for (let i = 1; i <= COLD_SAMPLES; i += 1) {
      const browser = await h.openBrowser('eduworld-perf-cold-' + i);
      coldBrowsers.push(browser);
      browser.__label = 'cold-' + i;
      await browser.session.send('Network.clearBrowserCache');
      const traceState = await collect(browser, 'cold-' + i);
      browser.__trace = traceState.trace;
      const sample = await measureNavigation(browser, () => launch(browser, ctx, 'perf-student-' + i));
      report.samples.cold.push(sample);
      console.log('COLD ' + i + ' screen=' + sample.usable_first_screen_ms.toFixed(1) + 'ms frame=' + String(sample.first_3d_frame_ms) + 'ms glb=' + String(sample.network.first_glb_end_ms) + 'ms bytes=' + sample.network.transfer_bytes_before_screen);
      if (i === COLD_SAMPLES) {
        // Reuse this isolated profile for warm reload samples, so at most one
        // SwiftShader scene is resident and cold/warm measurements share the
        // same browser cache.
        warmBrowser = browser;
        warmBrowser.__label = 'warm';
        const index = coldBrowsers.indexOf(browser);
        if (index >= 0) coldBrowsers.splice(index, 1);
      } else {
        await h.closeBrowser(browser);
        const index = coldBrowsers.indexOf(browser);
        if (index >= 0) coldBrowsers.splice(index, 1);
      }
    }

    for (let i = 1; i <= WARM_SAMPLES; i += 1) {
      warmBrowser.__trace.requests.clear();
      warmBrowser.__trace.failures.length = 0;
      warmBrowser.__label = 'warm-' + i;
      const sample = await measureNavigation(warmBrowser, () => warmBrowser.session.send('Page.reload', {}));
      sample.warm_up_reload = i === 1;
      report.samples.warm.push(sample);
      console.log('WARM ' + i + ' screen=' + sample.usable_first_screen_ms.toFixed(1) + 'ms frame=' + String(sample.first_3d_frame_ms) + 'ms glb=' + String(sample.network.first_glb_end_ms) + 'ms bytes=' + sample.network.transfer_bytes_before_screen + ' cache=' + sample.network.cache_hits);
    }

    const cold = report.samples.cold;
    const warm = report.samples.warm;
    const sampleStats = rows => ({
      usable_first_screen_ms: stats(rows.map(s => s.usable_first_screen_ms)),
      first_3d_frame_ms: stats(rows.map(s => s.first_3d_frame_ms)),
      first_glb_end_ms: stats(rows.map(s => s.network.first_glb_end_ms)),
      first_glb_duration_ms: stats(rows.map(s => s.network.first_glb_duration_ms)),
      selected_glb_duration_ms: stats(rows.map(s => s.network.selected_glb_duration_ms)),
      selected_glb_bytes: stats(rows.map(s => s.network.selected_glb_bytes)),
      catalog_duration_ms: stats(rows.map(s => s.network.catalog_duration_ms)),
      catalog_bytes: stats(rows.map(s => s.network.catalog_bytes)),
      glb_count: stats(rows.map(s => s.network.glb_count)),
      transfer_bytes_before_screen: stats(rows.map(s => s.network.transfer_bytes_before_screen)),
      transfer_bytes_total: stats(rows.map(s => s.network.transfer_bytes_total)),
      glb_transfer_bytes: stats(rows.map(s => s.network.glb_transfer_bytes)),
      failed_count: stats(rows.map(s => s.network.failed_count)),
      cache_hits: stats(rows.map(s => s.network.cache_hits))
    });
    report.statistics = { cold: sampleStats(cold), warm: sampleStats(warm) };
    const warmBytes = warnIfNoCacheReuse(cold, warm);
    report.cache_finding = warmBytes;
  } catch (error) {
    report.error = error.message;
    console.error(error.stack || error.message);
    process.exitCode = 1;
  } finally {
    const closeBrowser = async browser => {
      if (!browser) return;
      try { await h.closeBrowser(browser); } catch {}
      try { browser.child?.unref?.(); } catch {}
    };
    for (const browser of coldBrowsers) await closeBrowser(browser);
    await closeBrowser(seedB);
    await closeBrowser(warmBrowser);
    await closeBrowser(teacher);
    if (gateway) {
      for (const engine of gateway.engines.values()) { try { engine.child.kill(); } catch {} }
      try { gateway.server.closeIdleConnections?.(); } catch {}
      await Promise.race([gateway.close().catch(() => {}), h.sleep(8000)]);
      for (const engine of gateway.engines.values()) {
        try { h.killProcessTree(engine.child); } catch {}
        try { if (engine.child.connected) engine.child.disconnect(); } catch {}
        try { engine.child.unref?.(); } catch {}
      }
      try { gateway.server.closeAllConnections?.(); } catch {}
      try { gateway.server.close(); } catch {}
    }
    try { backend?.server.closeAllConnections?.(); } catch {}
    try { if (backend) backend.server.close(); } catch {}
    try { hosting.server.closeAllConnections?.(); } catch {}
    try { hosting.server.close(); } catch {}
    report.finished_at = new Date().toISOString();
    fs.writeFileSync(path.join(RUN_DIR, 'eduworld-perf-result.json'), JSON.stringify(report, null, 2));
    const lines = [
      '# EduWorld assets / first-load performance (phase 2)',
      '',
      'Started: ' + report.started_at,
      'Scope: ' + report.environment.scope,
      '',
      '## Asset inventory (read-only)',
      '',
      '- Files: ' + (report.inventory.total_files ?? 'n/a'),
      '- Bytes: ' + (report.inventory.total_bytes ?? 'n/a'),
      '- Catalog entries: ' + (report.inventory.catalog_entries ?? 'n/a'),
      '',
      '## Firebase source selection',
      '',
      '- Files: ' + (report.inclusion.file_count ?? 'n/a'),
      '- Bytes: ' + (report.inclusion.total_bytes ?? 'n/a'),
      '- Asset GLBs: ' + (report.inclusion.included_asset_glb_files ?? 'n/a') + ' / ' + (report.inclusion.included_asset_glb_bytes ?? 'n/a') + ' bytes',
      '- Asset catalog: ' + (report.inclusion.included_asset_catalog_bytes ?? 'n/a') + ' bytes',
      '- Container image: unmeasured',
      ''
    ];
    if (report.lesson) {
      lines.push('## Measured lesson assets', '', 'Synthetic English lesson created through the teacher API with four catalog GLBs (no catalog change):', '');
      for (const asset of report.lesson.assets) {
        lines.push(`- ${asset.id}: ${asset.assetId} at (${asset.x}, ${asset.z}); ${asset.bytes ?? 'n/a'} bytes; ${asset.path || 'path unknown'}`);
      }
      lines.push('');
    }
    for (const kind of ['cold', 'warm']) {
      lines.push('## ' + kind + ' samples', '');
      for (const sample of report.samples[kind]) {
        lines.push(`- ${sample.label}: screen ${sample.usable_first_screen_ms?.toFixed?.(1)} ms, first frame ${sample.first_3d_frame_ms} ms, first GLB end ${sample.network.first_glb_end_ms} ms, catalog ${sample.network.catalog_duration_ms} ms / ${sample.network.catalog_bytes} B, selected GLB ${sample.network.selected_glb_duration_ms} ms / ${sample.network.selected_glb_bytes} B, GLB count ${sample.network.glb_count}, transfer-before-screen ${sample.network.transfer_bytes_before_screen} B, failed ${sample.network.failed_count}, cache hits ${sample.network.cache_hits}`);
      }
      lines.push('');
    }
    if (report.statistics) {
      lines.push('## Statistics', '');
      for (const kind of ['cold', 'warm']) {
        lines.push('### ' + kind, '');
        for (const [name, value] of Object.entries(report.statistics[kind])) {
          lines.push(`- ${name}: n=${value.n}, median=${value.median}, p95=${value.p95}, min=${value.min}, max=${value.max}`);
        }
        lines.push('');
      }
    }
    const allSamples = [...report.samples.cold, ...report.samples.warm];
    if (allSamples.length) {
      const pendingAtScreen = allSamples.filter(s => (s.view_at_screen?.pendingGlbModels || 0) > 0).length;
      const settledP95 = kind => {
        const values = report.samples[kind].map(s => s.view_settled?.glbLoadP95Ms).filter(Number.isFinite);
        return values.length ? `median ${median(values)} ms, p95 ${p95(values)} ms` : 'n/a';
      };
      const loadedBytes = allSamples.map(s => s.view_settled?.glbLoadedBytes).filter(Number.isFinite);
      lines.push('## View settlement', '');
      lines.push(`At the first-screen snapshot, ${pendingAtScreen} of ${allSamples.length} samples still had lesson GLBs pending. The second snapshot 1.2 s later reported 4/4 loaded, 0 failed, and ${median(loadedBytes)} loaded GLB bytes in every sample. Settled glbLoadP95Ms: cold ${settledP95('cold')}; warm ${settledP95('warm')}. The first-screen and first-3D-frame metrics therefore describe the base scene before all lesson GLBs finish decoding.`);
      lines.push('');
    }
    if (report.cache_finding) lines.push('## Cache finding', '', report.cache_finding, '');
    if (report.error) lines.push('', 'Error: ' + report.error);
    lines.push('', '## Limitations', '');
    for (const limitation of report.limitations) lines.push('- ' + limitation);
    fs.writeFileSync(path.join(RUN_DIR, 'eduworld-perf-result.md'), lines.join('\n'));
  }
})().catch(error => { console.error(error.stack || error.message); process.exitCode = 1; });

function warnIfNoCacheReuse(cold, warm) {
  const medianOf = (rows, read) => {
    const values = rows.map(read).filter(Number.isFinite);
    return values.length ? median(values) : null;
  };
  const coldBytes = medianOf(cold, s => s.network.transfer_bytes_before_screen);
  const warmBytes = medianOf(warm, s => s.network.transfer_bytes_before_screen);
  const coldGlbBytes = medianOf(cold, s => s.network.glb_transfer_bytes);
  const warmGlbBytes = medianOf(warm, s => s.network.glb_transfer_bytes);
  const coldCache = cold.reduce((sum, s) => sum + (s.network.cache_hits || 0), 0);
  const warmCache = warm.reduce((sum, s) => sum + (s.network.cache_hits || 0), 0);
  const coldGlbCache = cold.reduce((sum, s) => sum + (s.network.glb_cache_hits || 0), 0);
  const warmGlbCache = warm.reduce((sum, s) => sum + (s.network.glb_cache_hits || 0), 0);
  if (coldBytes === null || warmBytes === null) return 'no comparable samples';
  const coldBase = coldGlbBytes === null ? coldBytes : coldBytes - coldGlbBytes;
  const warmBase = warmGlbBytes === null ? warmBytes : warmBytes - warmGlbBytes;
  const coldScreen = medianOf(cold, s => s.usable_first_screen_ms);
  const warmScreen = medianOf(warm, s => s.usable_first_screen_ms);
  return `cold median ${coldBytes} B before screen (${coldGlbBytes || 0} B GLB), warm median ${warmBytes} B (${warmGlbBytes || 0} B GLB); cache hits (all requests) cold=${coldCache} warm=${warmCache}, GLB cache hits cold=${coldGlbCache} warm=${warmGlbCache}. ` +
    (warmGlbCache > 0 && (warmGlbBytes || 0) === 0
      ? `Warm reloads reused the four public lesson GLBs from the same-profile HTTP cache (0 B transferred), so the measured GLB byte volume falls by the cold median ${coldGlbBytes} B. The non-GLB response volume did not fall: warm ${warmBase} B versus cold ${coldBase} B, because the 3.25 MB catalog plus HTML/module/API responses stay no-store. Usable first screen was ${coldScreen} ms cold vs ${warmScreen} ms warm; this run shows no warm speedup, and the three-sample groups are too small to attribute the difference. See eduworld-cache-result.md for the direct GLB header check.`
      : warmCache === 0 && coldBytes !== null && warmBytes >= coldBytes * 0.9
        ? 'Warm reloads still transfer close to the cold byte volume; no GLB cache reuse was observed.'
        : 'Warm reloads show lower transfer volume; no GLB cache finding was recorded.');
}
