'use strict';

// Synthetic in-process regression for Pico's room lifecycle protocol. The
// production listener and WebSocket implementation are stubbed so this test
// needs no local port, account, external service, or persistent app data.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { EventEmitter } = require('node:events');
const { test } = require('node:test');

const repoRoot = path.resolve(__dirname, '..');
const picoRoot = path.join(repoRoot, '교사용_프로그램', 'pico');

class FakeHttpServer {
  constructor(handler) { this.handler = handler; }
  listen() {}
}

class FakeWebSocketServer extends EventEmitter {
  constructor() { super(); FakeWebSocketServer.current = this; }
}

class FakeSocket extends EventEmitter {
  constructor() {
    super();
    this.OPEN = 1;
    this.readyState = this.OPEN;
    this.messages = [];
    this.isTeacher = false;
  }
  send(data, callback) {
    if (this.readyState !== this.OPEN) return;
    this.messages.push(JSON.parse(String(data)));
    if (callback) callback();
  }
  close() { this.readyState = 3; this.emit('close'); }
  terminate() { this.close(); }
  receive(event) { this.emit('message', JSON.stringify(event)); }
  take(event) {
    const index = this.messages.findIndex(message => message.event === event);
    return index < 0 ? undefined : this.messages.splice(index, 1)[0];
  }
}

function loadPicoServer() {
  FakeWebSocketServer.current = null;
  const fakeHttp = { createServer: handler => new FakeHttpServer(handler) };
  const fakeWs = { WebSocketServer: FakeWebSocketServer };
  const fakeSecurity = {
    gameAccess: () => true,
    publicCors() {},
    teacherPage: () => true,
    requireTeacher: () => true,
    validTeacher: req => req.headers.cookie === 'teacher=1',
    classroomOrigin: () => true,
    healthIdentity: () => ({ accessMode: 'synthetic-test' })
  };
  const module = { exports: {} };
  const sandboxProcess = { env: { PICO_PORT: '5000', THINKGROW_CLOUD_RUNTIME: '' } };
  const source = fs.readFileSync(path.join(picoRoot, 'server.js'), 'utf8');
  const run = new Function('require', 'module', 'exports', 'process', source);
  run(request => {
    if (request === 'http') return fakeHttp;
    if (request === 'https') return fakeHttp;
    if (request === 'ws') return fakeWs;
    if (request === '../../서버/classroom_security') return fakeSecurity;
    return require(request);
  }, module, module.exports, sandboxProcess);
  assert.ok(FakeWebSocketServer.current, 'Pico should initialize its WebSocket handler');
  return FakeWebSocketServer.current;
}

function connectSynthetic(wss, teacher = false) {
  const socket = new FakeSocket();
  const req = {
    headers: { cookie: teacher ? 'teacher=1' : '' },
    socket: { encrypted: false, remoteAddress: '127.0.0.1' }
  };
  wss.emit('connection', socket, req);
  return socket;
}

test('Pico teacher can pause, resume, end a room, and prevent re-entry', async () => {
  const teacherHtml = fs.readFileSync(path.join(picoRoot, 'dashboard.html'), 'utf8');
  const studentHtml = fs.readFileSync(path.join(repoRoot, '학생용_프로그램', 'pico', 'index.html'), 'utf8');
  assert.match(teacherHtml, /function pauseAllStages\s*\(/, 'the visible pause button must have a handler');
  assert.match(teacherHtml, /function endAllSessions\s*\(/, 'teacher UI must expose a stop/end handler');
  assert.match(studentHtml, /event === 'STAGE_PAUSE_SIGNAL'/, 'student UI must receive pause state');
  assert.match(studentHtml, /event === 'STAGE_END_SIGNAL'/, 'student UI must receive end state');
  assert.match(studentHtml, /for \(let r = 15; r < this\.ROWS - 1; r\+\+\)/, 'the central obstacle must stay within the real jump height');
  for (const [label, html] of [['teacher dashboard', teacherHtml], ['student page', studentHtml]]) {
    const inlineScripts = [...html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/gi)].map(match => match[1]).filter(Boolean);
    assert.ok(inlineScripts.length, `${label} should contain inline scripts`);
    for (const script of inlineScripts) assert.doesNotThrow(() => new Function(script), `${label} inline script parses`);
  }

  const wss = loadPicoServer();
  const teacher = connectSynthetic(wss, true);
  const student = connectSynthetic(wss);
  teacher.receive({ event: 'REGISTER_TEACHER_DASHBOARD' });
  const initialized = teacher.take('INIT_DASHBOARD_STATE');
  assert.ok(initialized);
  const joinCode = initialized.joinCodes['1'];
  assert.match(joinCode, /^\d{4}$/);

  student.receive({ event: 'JOIN_GROUP_REQUEST', groupId: 1, joinCode, studentName: '합성 학생' });
  assert.equal(student.take('JOIN_GROUP_SUCCESS').groupId, 1);
  teacher.take('DASHBOARD_UPDATE_GROUPS');

  teacher.receive({ event: 'START_STAGE_COMMAND', groupId: 1 });
  assert.equal(student.take('STAGE_START_SIGNAL').resume, false);
  teacher.take('DASHBOARD_UPDATE_GROUPS');

  teacher.receive({ event: 'PAUSE_STAGE_COMMAND', groupId: 1 });
  const pause = student.take('STAGE_PAUSE_SIGNAL');
  assert.ok(pause, 'pause command should reach the active student');
  assert.ok(pause.elapsedSeconds >= 0);
  teacher.take('DASHBOARD_UPDATE_GROUPS');

  teacher.receive({ event: 'START_STAGE_COMMAND', groupId: 1 });
  const resume = student.take('STAGE_START_SIGNAL');
  assert.equal(resume.resume, true, 'resuming a paused run should preserve game state');
  assert.equal(resume.stageId, 1);
  teacher.take('DASHBOARD_UPDATE_GROUPS');

  student.receive({ event: 'END_GROUP_SESSION', groupId: 1 });
  assert.match(student.take('ERROR').message, /교사 권한/);

  student.receive({ event: 'STAGE_CLEARED_EVENT', elapsedSeconds: 99999 });
  const clear = teacher.take('LOG_STAGE_CLEARED');
  assert.ok(clear, 'the running synthetic student should clear the stage');
  assert.ok(clear.groups['1'].clearedStages[0].rawSeconds < 10, 'server should use its own timer, not the supplied client duration');

  teacher.receive({ event: 'END_GROUP_SESSION', groupId: 1 });
  const ended = student.take('STAGE_END_SIGNAL');
  assert.match(ended.message, /게임을 종료/);
  assert.equal(student.readyState, 3, 'active student connection should close on teacher end');
  const update = teacher.take('DASHBOARD_UPDATE_GROUPS');
  assert.equal(update.groups['1'].status, 'CLOSED');
  assert.equal(update.groups['1'].isClosed, true);
  assert.deepEqual(update.groups['1'].members, []);

  const lateStudent = connectSynthetic(wss);
  lateStudent.receive({ event: 'JOIN_GROUP_REQUEST', groupId: 1, joinCode, studentName: '합성 재입장 학생' });
  const rejected = lateStudent.take('JOIN_GROUP_REJECTED');
  assert.equal(rejected.code, 'SESSION_CLOSED');
  assert.match(rejected.message, /게임을 종료/);
});
