'use strict';

const crypto = require('node:crypto');
const fs = require('node:fs');
const http = require('node:http');
const net = require('node:net');
const path = require('node:path');
const {spawn, spawnSync} = require('node:child_process');

const ROOT = path.resolve(__dirname, '..');
const PYTHON = process.env.PYTHON || 'python';
const HOSTING = path.join(ROOT, 'dist', 'firebase', 'hosting');
const EMULATOR_PORTS = [9099, 8085, 9199, 4401, 4501];
const AUTH_HOST = '127.0.0.1:9099';
const FIRESTORE_HOST = '127.0.0.1:8085';
const STORAGE_HOST = '127.0.0.1:9199';
const LOG_LIMIT = 8000;

function appendLog(state, chunk) {
  state.value = (state.value + chunk.toString()).slice(-LOG_LIMIT);
}

function spawnError(label, state) {
  return new Error(label + (state.value ? ':\n' + state.value : ''));
}

function waitForExit(child, timeout = 15000) {
  if (!child || child.exitCode !== null || child.signalCode) return Promise.resolve();
  return new Promise(resolve => {
    let timer;
    const done = () => { clearTimeout(timer); resolve(); };
    child.once('exit', done);
    timer = setTimeout(done, timeout);
  });
}

function killProcessTree(child) {
  if (!child || !Number.isInteger(child.pid) || child.pid <= 0) return;
  try {
    spawnSync('taskkill', ['/PID', String(child.pid), '/T', '/F'], {stdio: 'ignore', windowsHide: true});
  } catch {}
}

async function stopProcess(child, signal, timeout = 15000) {
  if (!child || (child.exitCode !== null && !child.signalCode)) return;
  if (process.platform === 'win32') {
    // taskkill /T /F prevents orphaned Java emulator processes on Windows.
    killProcessTree(child);
    await waitForExit(child, timeout);
    if (child.exitCode === null && !child.signalCode) {
      killProcessTree(child);
      await waitForExit(child, 5000);
    }
    return;
  }
  try { child.kill(signal); } catch {}
  await waitForExit(child, timeout);
  if (child.exitCode === null && !child.signalCode) {
    try { child.kill('SIGKILL'); } catch {}
    await waitForExit(child, 5000);
  }
}

function canBind(port) {
  return new Promise((resolve, reject) => {
    const probe = net.createServer();
    const fail = error => { probe.close(() => reject(error)); };
    probe.once('error', fail);
    probe.listen(port, '127.0.0.1', () => probe.close(error => error ? reject(error) : resolve(true)));
  });
}

async function requirePortsAvailable(ports) {
  const unavailable = [];
  for (const port of ports) {
    try { await canBind(port); } catch { unavailable.push(port); }
  }
  if (unavailable.length) {
    throw new Error('Required local port(s) unavailable: ' + unavailable.join(', ') +
      '. No process was stopped; free these ports and retry.');
  }
}

function unusedPort() {
  return new Promise((resolve, reject) => {
    const probe = net.createServer();
    probe.once('error', reject);
    probe.listen(0, '127.0.0.1', () => {
      const port = probe.address().port;
      probe.close(error => error ? reject(error) : resolve(port));
    });
  });
}

function httpProbe(url, timeout = 1500) {
  return new Promise((resolve, reject) => {
    const request = http.get(url, response => {
      response.resume();
      response.once('end', () => resolve(response.statusCode));
    });
    request.setTimeout(timeout, () => request.destroy(new Error('timeout')));
    request.once('error', reject);
  });
}

async function waitForHttp(url, {child, logs, label, timeout = 120000, status} = {}) {
  const started = Date.now();
  let lastError = null;
  while (Date.now() - started < timeout) {
    if (child && (child.exitCode !== null || child.signalCode)) {
      const exit = child.exitCode !== null ? ' with code ' + child.exitCode : ' after ' + child.signalCode;
      throw spawnError(label + ' exited' + exit, logs);
    }
    try {
      const code = await httpProbe(url);
      if (status ? status(code) : code !== undefined) return code;
    } catch (error) {
      lastError = error;
    }
    await new Promise(resolve => setTimeout(resolve, 250));
  }
  throw spawnError(label + ' did not become ready' + (lastError ? ' (' + lastError.message + ')' : ''), logs);
}

function preparedHosting() {
  const entry = path.join(HOSTING, 'teacher', 'essay.html');
  if (fs.existsSync(entry)) return;
  const result = spawnSync(PYTHON, ['-B', 'scripts/firebase_prepare.py'], {cwd: ROOT, stdio: 'inherit'});
  if (result.error) throw result.error;
  if (result.status !== 0) throw new Error('Hosting preparation failed with exit code ' + result.status);
  if (!fs.existsSync(entry)) throw new Error('Hosting preparation did not create ' + entry);
}

function emulatorEnvironment() {
  const env = {...process.env};
  for (const name of ['GOOGLE_APPLICATION_CREDENTIALS', 'FIREBASE_TOKEN', 'FIREBASE_CONFIG',
    'FIREBASE_AUTH_EMULATOR_HOST', 'FIRESTORE_EMULATOR_HOST', 'FIREBASE_STORAGE_EMULATOR_HOST',
    'STORAGE_EMULATOR_HOST', 'ESSAY_DB_PATH']) delete env[name];
  const runtime = path.join(ROOT, 'tmp', 'firebase-runtime');
  env.THINKGROW_ENV = 'emulator';
  env.GCLOUD_PROJECT = 'demo-think-grow';
  env.GOOGLE_CLOUD_PROJECT = 'demo-think-grow';
  env.CI = '1';
  env.FIREBASE_EMULATORS_PATH = path.join(runtime, 'emulators');
  env.XDG_CONFIG_HOME = path.join(runtime, 'config');
  env.FIREBASE_CLI_DISABLE_UPDATE_CHECK = 'true';
  env.PYTHONIOENCODING = 'utf-8';
  env.FIREBASE_AUTH_EMULATOR_HOST = AUTH_HOST;
  env.FIRESTORE_EMULATOR_HOST = FIRESTORE_HOST;
  env.FIREBASE_STORAGE_EMULATOR_HOST = STORAGE_HOST;
  env.STORAGE_EMULATOR_HOST = 'http://' + STORAGE_HOST;
  return env;
}

function apiEnvironment(origin, port, emulators) {
  const env = {...process.env,
    THINKGROW_ENV: 'emulator',
    GCLOUD_PROJECT: 'demo-think-grow',
    GOOGLE_CLOUD_PROJECT: 'demo-think-grow',
    PORT: String(port),
    THINKGROW_PUBLIC_ORIGIN: origin,
    PYTHONIOENCODING: 'utf-8',
  };
  for (const name of ['GOOGLE_APPLICATION_CREDENTIALS', 'FIREBASE_TOKEN', 'ESSAY_DB_PATH']) delete env[name];
  for (const name of ['FIREBASE_AUTH_EMULATOR_HOST', 'FIRESTORE_EMULATOR_HOST',
    'FIREBASE_STORAGE_EMULATOR_HOST', 'STORAGE_EMULATOR_HOST']) delete env[name];
  if (emulators) {
    env.FIREBASE_AUTH_EMULATOR_HOST = AUTH_HOST;
    env.FIRESTORE_EMULATOR_HOST = FIRESTORE_HOST;
    env.FIREBASE_STORAGE_EMULATOR_HOST = STORAGE_HOST;
    env.STORAGE_EMULATOR_HOST = 'http://' + STORAGE_HOST;
  }
  return env;
}

async function startOnlineStack({emulators = true} = {}) {
  preparedHosting();
  if (emulators) await requirePortsAvailable(EMULATOR_PORTS);
  let emulatorProcess = null;
  let apiProcess = null;
  const emulatorLogs = {value: ''};
  const apiLogs = {value: ''};
  try {
    if (emulators) {
      const emulatorEnv = emulatorEnvironment();
      const cli = path.join(ROOT, 'cloud', 'node_modules', 'firebase-tools', 'lib', 'bin', 'firebase.js');
      emulatorProcess = spawn('node', [cli, 'emulators:start', '--config', 'cloud/firebase.json',
        '--project', 'demo-think-grow', '--only', 'auth,firestore,storage', '--non-interactive'],
      {cwd: ROOT, env: emulatorEnv, stdio: ['ignore', 'pipe', 'pipe']});
      emulatorProcess.stdout.on('data', chunk => appendLog(emulatorLogs, chunk));
      emulatorProcess.stderr.on('data', chunk => appendLog(emulatorLogs, chunk));
      emulatorProcess.once('error', error => appendLog(emulatorLogs, error));
      await Promise.all([
        waitForHttp('http://127.0.0.1:9099/', {child: emulatorProcess, logs: emulatorLogs, label: 'Firebase emulators'}),
        waitForHttp('http://127.0.0.1:8085/', {child: emulatorProcess, logs: emulatorLogs, label: 'Firebase emulators'}),
        waitForHttp('http://127.0.0.1:9199/', {child: emulatorProcess, logs: emulatorLogs, label: 'Firebase emulators'}),
      ]);
    }
    const port = await unusedPort();
    const origin = 'http://127.0.0.1:' + port;
    apiProcess = spawn(PYTHON, ['-B', '-m', 'cloud.api_server', '--static-root', HOSTING],
      {cwd: ROOT, env: apiEnvironment(origin, port, emulators), stdio: ['ignore', 'pipe', 'pipe']});
    apiProcess.stdout.on('data', chunk => appendLog(apiLogs, chunk));
    apiProcess.stderr.on('data', chunk => appendLog(apiLogs, chunk));
    apiProcess.once('error', error => appendLog(apiLogs, error));
    await waitForHttp(origin + '/healthz', {child: apiProcess, logs: apiLogs, label: 'Cloud API',
      timeout: 30000, status: code => code === 200});
    let stopPromise;
    const stop = () => {
      if (!stopPromise) {
        stopPromise = (async () => {
          await stopProcess(apiProcess, 'SIGTERM');
          await stopProcess(emulatorProcess, 'SIGINT', 30000);
        })();
      }
      return stopPromise;
    };
    return {origin, stop};
  } catch (error) {
    await stopProcess(apiProcess, 'SIGTERM');
    await stopProcess(emulatorProcess, 'SIGINT', 30000);
    if (error && error.message && !error.message.includes('Firebase emulators') && emulatorLogs.value) {
      error.message += '\nFirebase emulator log:\n' + emulatorLogs.value;
    }
    throw error;
  }
}

function cookieValue(response) {
  const values = typeof response.headers.getSetCookie === 'function' ? response.headers.getSetCookie() :
    [response.headers.get('set-cookie') || ''];
  const match = values.join(';').match(/__session=([^;]+)/);
  if (!match) throw new Error('Login did not return a session cookie');
  return match[1];
}

async function apiRequest(origin, pathname, {method = 'GET', body, cookie} = {}) {
  const headers = {Origin: origin};
  if (cookie) headers.Cookie = '__session=' + cookie;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const response = await fetch(origin + pathname, {method, headers,
    body: body === undefined ? undefined : JSON.stringify(body)});
  let data = null;
  try { data = await response.json(); } catch {}
  if (!response.ok) throw new Error(`${method} ${pathname} failed (${response.status}): ${JSON.stringify(data)}`);
  return {data, response};
}

async function createClassFixture(origin, {students = 35} = {}) {
  if (!Number.isInteger(students) || students < 0) throw new Error('students must be a non-negative integer');
  const suffix = crypto.randomBytes(10).toString('hex');
  const teacher = {login: `teacher-${suffix}@example.invalid`, password: `Synthetic-Password-${crypto.randomBytes(14).toString('hex')}!`};
  const registered = await apiRequest(origin, '/api/essay/register', {method: 'POST', body: {
    name: '합성 시험 교사', login: teacher.login, password: teacher.password,
  }});
  const teacher_id = registered.data.id;
  const loggedIn = await apiRequest(origin, '/api/essay/login', {method: 'POST', body: teacher});
  const cookie = cookieValue(loggedIn.response);
  const createdClass = await apiRequest(origin, '/api/essay/class', {method: 'POST', cookie,
    body: {name: '가상 35명 시험 학급'}});
  const class_id = createdClass.data.id;
  const roster = [];
  for (let index = 1; index <= students; index++) {
    const result = await apiRequest(origin, '/api/essay/student', {method: 'POST', cookie,
      body: {class_id, name: `시험 학생 ${String(index).padStart(2, '0')}`, number: String(index)}});
    roster.push({id: result.data.id, name: `시험 학생 ${String(index).padStart(2, '0')}`, number: String(index),
      login: result.data.login, code: result.data.code});
  }
  const problemPayload = {problem: {title: '증발 설명하기', subject: '과학',
    body: '햇볕에 둔 컵의 물이 줄어드는 이유를 설명해 주세요.', model_answer: '비공개 모범 답안: 증발',
    teacher_memo: '비공개 교사 메모', hint: '물의 상태 변화를 떠올려 보세요.', show_hint: false},
    rubrics: [{label: '개념 이해', max_score: 4, level_guide: {'0': '개념 없음', '4': '증발 설명'}},
      {label: '이유 설명', max_score: 6}]};
  const problem = (await apiRequest(origin, '/api/essay/problem', {method: 'POST', cookie, body: problemPayload})).data;
  const second = (await apiRequest(origin, '/api/essay/problem', {method: 'POST', cookie, body: {
    problem: {title: '탐구 이어가기', subject: '과학', body: '물의 양을 비교하려면 무엇을 같게 해야 할까요?'},
    rubrics: [{label: '비교 조건', max_score: 10}],
  }})).data;
  const assignment = (await apiRequest(origin, '/api/essay/assignment', {method: 'POST', cookie,
    body: {class_id, problem_id: problem.id}})).data;
  const bundle = (await apiRequest(origin, '/api/essay/bundle', {method: 'POST', cookie,
    body: {title: '두 문항 탐구', class_id, problem_ids: [problem.id, second.id]}})).data;
  return {teacher, teacher_id, class_id, students: roster, assignment_id: assignment.id, problem,
    bundle_id: bundle && bundle.id ? bundle.id : null};
}

module.exports = {startOnlineStack, createClassFixture, unusedPort};
