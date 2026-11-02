'use strict';
// 서버의 실제 HTTP/WS 콜백을 메모리 입출력에 연결한다. 포트나 기존 수업을 건드리지 않는다.
const assert = require('node:assert/strict');
const test = require('node:test');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { EventEmitter } = require('node:events');
const { Writable } = require('node:stream');
const { createRequire } = require('node:module');
process.env.CLASSROOM_AUTH_SECRET = 'regression-test-secret';
const root = path.resolve(__dirname, '..');
const security = require('../서버/classroom_security');

function loadGame(relative, real = false) {
  const filename = path.join(root, relative);
  const nativeRequire = createRequire(filename);
  let httpServer, webSocketServer;
  class WSS extends EventEmitter {
    constructor() { super(); webSocketServer = this; }
  }
  const context = vm.createContext({
    module: {exports: {}}, Buffer, URL, console: { log() {}, error() {} }, process,
    __dirname: path.dirname(filename),
    require(name) {
      if (name === 'http') return { createServer(callback) {
        httpServer = real ? require('node:http').createServer(callback) : new EventEmitter();
        httpServer.callback = callback;
        httpServer.listen = () => httpServer;
        return httpServer;
      } };
      if (name === 'ws') {
        if (!real) return { WebSocketServer: WSS };
        const NativeWSS = nativeRequire('ws').WebSocketServer;
        return { WebSocketServer: class extends NativeWSS {
          constructor(options) { super(options); webSocketServer = this; }
        } };
      }
      return nativeRequire(name);
    }
  });
  vm.runInContext(fs.readFileSync(filename, 'utf8'), context, { filename });
  return { context, httpServer, webSocketServer };
}

function req(port, url, options = {}) {
  return Object.assign(new EventEmitter(), {
    url, method: options.method || 'GET',
    headers: { host: `localhost:${port}`, ...options.headers },
    socket: { remoteAddress: options.peer || '192.168.0.20' }
  });
}

function http(game, port, url, options = {}) {
  return new Promise((resolve, reject) => {
    const headers = {};
    const chunks = [];
    const response = Object.assign(new Writable({
      write(chunk, encoding, callback) { chunks.push(Buffer.from(chunk)); callback(); },
      final(callback) { resolve({ status: response.status, headers, body: Buffer.concat(chunks).toString() }); callback(); }
    }), {
      status: 200,
      setHeader(name, value) { headers[name.toLowerCase()] = value; },
      writeHead(status, values = {}) {
        this.status = status;
        for (const [name, value] of Object.entries(values)) this.setHeader(name, value);
      }
    });
    response.on('error', reject);
    try {
      const request = req(port, url, options);
      game.httpServer.callback(request, response);
      if (options.method === 'POST') {
        request.emit('data', Buffer.from(JSON.stringify(options.body || {})));
        request.emit('end');
      }
    } catch (error) { reject(error); }
  });
}

class Socket extends EventEmitter {
  constructor() { super(); this.writes = []; this.destroyed = false; this.sent = []; this.OPEN = this.readyState = 1; }
  write(value) { this.writes.push(value); }
  end(value) { this.write(value); this.destroyed = true; }
  destroy() { this.destroyed = true; }
  setKeepAlive() {}
  send(value) { this.sent.push(JSON.parse(value)); }
  close() { this.destroyed = true; }
  terminate() { this.destroyed = true; }
}

function upgrade(game, route, cookie, origin = 'http://localhost:8080') {
  const socket = new Socket();
  const request = req(8080, route, { headers: {
    upgrade: 'websocket', 'sec-websocket-key': 'dGhlIHNhbXBsZSBub25jZQ==',
    origin, ...(cookie ? { cookie } : {})
  } });
  game.httpServer.emit('upgrade', request, socket);
  return socket;
}

function maskedFrame(value) {
  const payload = Buffer.from(JSON.stringify(value));
  const mask = Buffer.from([1, 2, 3, 4]);
  const header = payload.length < 126 ? Buffer.from([0x81, 0x80 | payload.length])
    : Buffer.from([0x81, 0xfe, payload.length >> 8, payload.length & 255]);
  const encoded = Buffer.from(payload.map((byte, index) => byte ^ mask[index % 4]));
  return Buffer.concat([header, mask, encoded]);
}

test('teacher session bootstrap requires loopback peer and trusted Host', () => {
  const local = req(8080, '/teacher/', { peer: '127.0.0.1' });
  let cookie;
  assert.equal(security.teacherPage(local, { setHeader(name, value) { if (name === 'Set-Cookie') cookie = value; } }), true);
  assert.match(cookie, /classroom_teacher_8080=.*HttpOnly; SameSite=Strict/);
  assert.equal(security.validTeacher(req(8080, '/ws/teacher', { headers: { cookie } })), true);
  assert.equal(security.validTeacher(req(8080, '/', { headers: { cookie: cookie.replace('teacher.', 'student.') } })), false);
  assert.equal(security.localTeacher(req(8080, '/', { peer: '192.168.1.3' })), false);
  assert.equal(security.localTeacher(req(8080, '/', { peer: '127.0.0.1', headers: { host: 'evil.example:8080' } })), false);
  assert.equal(security.validTeacher(req(8080, '/', { headers: { cookie, origin: 'https://evil.example' } })), false);
});

test('classroom cross-port student traffic is allowed, unrelated sites are rejected', () => {
  assert.equal(security.classroomOrigin(req(3000, '/', { headers: { origin: 'http://localhost:8000' } })), true);
  assert.equal(security.classroomOrigin(req(3000, '/', { headers: { origin: 'http://evil.example:8000' } })), false);
  assert.equal(security.classroomOrigin(req(3000, '/', { headers: { origin: 'http://localhost:9000' } })), false);
});

test('encrypted classroom origin and teacher cookies retain TLS boundaries', () => {
  const request=req(3000,'/teacher.html',{peer:'127.0.0.1',headers:{origin:'https://localhost:3000'}});request.socket.encrypted=true;
  let cookie;assert(security.teacherPage(request,{setHeader(name,value){if(name==='Set-Cookie')cookie=value;}}));assert.match(cookie,/; Secure/);
  assert(security.sameOrigin(request));request.headers.origin='https://localhost:8000';assert(security.classroomOrigin(request));
  request.headers.origin='http://localhost:8000';assert(!security.classroomOrigin(request));
});

test('static file validation blocks traversal, server source and package metadata', () => {
  const base = path.join(root, '교사용_프로그램/alley8');
  for (const target of ['../../README.md', '../pico/server.js', 'server.js', '.git/config', 'package.json']) {
    assert.equal(security.safeStaticFile(base, target), null, target);
  }
  assert.equal(security.safeStaticFile(base, 'js/teacher.js'), path.join(base, 'js/teacher.js'));
});

test('alley teacher WebSocket requires a valid session', async () => {
  const game = loadGame('교사용_프로그램/alley8/server.js');
  assert.equal(upgrade(game, '/ws/teacher').destroyed, true);
  assert.equal(upgrade(game, '/ws/teacher/fake').destroyed, true);
  assert.equal((await http(game, 8080, '/teacher/')).status, 403);
  const page = await http(game, 8080, '/teacher/', { peer: '127.0.0.1' });
  assert.equal(page.status, 200);
  const teacher = upgrade(game, '/ws/teacher', page.headers['set-cookie']);
  assert.equal(teacher.destroyed, false);
  teacher.emit('data', maskedFrame({ type: 'teacher_init' }));
  assert.ok(teacher.writes.length > 1);
  assert.equal((await http(game, 8080, '/student/../../서버/start_server.py')).status, 403);
});

test('split extended WebSocket headers wait for more bytes and preserve student join', () => {
  const game = loadGame('교사용_프로그램/alley8/server.js');
  const roomCode = vm.runInContext('roomCode', game.context);
  const student = upgrade(game, '/ws/student', null, 'http://localhost:8000');
  const frame = maskedFrame({ type: 'student_join', roomCode, name: 'Student', padding: 'x'.repeat(150) });
  for (let index = 0; index < 8; index++) {
    student.emit('data', frame.subarray(index, index + 1));
    assert.equal(student.destroyed, false);
  }
  student.emit('data', frame.subarray(8));
  assert.equal(typeof student._studentId, 'string');
  const parser = vm.runInContext('wsParseFrame', game.context);
  assert.equal(parser(Buffer.from([0x81, 0xff])), null);
  assert.equal(parser(Buffer.from([0x81, 0xfe])), null);
});

test('invalid or oversized frames close only the offending socket', () => {
  const game = loadGame('교사용_프로그램/alley8/server.js');
  const invalid = upgrade(game, '/ws/student');
  invalid.emit('data', Buffer.from([0x81, 0])); // unmasked client frame
  assert.equal(invalid.destroyed, true);
  const oversized = upgrade(game, '/ws/student');
  oversized.emit('data', Buffer.from([0x81, 0xff, 0, 0, 0, 0, 0, 0x20, 0, 0]));
  assert.equal(oversized.destroyed, true);
  const next = upgrade(game, '/ws/student');
  assert.equal(next.destroyed, false);
  next.emit('data', maskedFrame(null));
  assert.equal(next.destroyed, false);
});

test('pico students cannot register as teachers or execute teacher commands', async () => {
  const game = loadGame('교사용_프로그램/pico/server.js');
  const student = new Socket();
  game.webSocketServer.emit('connection', student, req(5000, '/', { headers: { origin: 'http://localhost:8000' } }));
  student.emit('message', JSON.stringify({ event: 'REGISTER_TEACHER_DASHBOARD' }));
  student.emit('message', JSON.stringify({ event: 'START_STAGE_COMMAND', groupId: 0 }));
  assert.equal(student.sent.filter(m => m.event === 'ERROR').length, 2);
  assert.equal(vm.runInContext('sessionState.groups[1].isStarted', game.context), false);
  const joinCode = vm.runInContext('joinCodes[1]', game.context);
  student.emit('message', JSON.stringify({ event: 'JOIN_GROUP_REQUEST', groupId: 1, studentName: 'Student', joinCode }));
  assert.ok(student.sent.some(m => m.event === 'JOIN_GROUP_SUCCESS'));
  const page = await http(game, 5000, '/dashboard', { peer: '127.0.0.1' });
  const teacher = new Socket();
  game.webSocketServer.emit('connection', teacher, req(5000, '/', { headers: { cookie: page.headers['set-cookie'] } }));
  teacher.emit('message', JSON.stringify({ event: 'REGISTER_TEACHER_DASHBOARD' }));
  teacher.emit('message', JSON.stringify({ event: 'START_STAGE_COMMAND', groupId: 0 }));
  assert.equal(vm.runInContext('sessionState.groups[1].isStarted', game.context), true);
});

test('donut permits student joins across ports but protects creation and control', async () => {
  const game = loadGame('교사용_프로그램/donut/server.js');
  for (const url of ['/api/room/create', '/api/room/control']) {
    assert.equal((await http(game, 3000, url, { method: 'POST', body: {} })).status, 403);
  }
  const status = await http(game, 3000, '/api/status', { headers: { origin: 'http://localhost:8000' } });
  assert.equal(status.status, 200);
  assert.equal(status.headers['access-control-allow-origin'], 'http://localhost:8000');
  const page = await http(game, 3000, '/teacher.html', { peer: '127.0.0.1' });
  const cookie = page.headers['set-cookie'];
  const created = await http(game, 3000, '/api/room/create', { method: 'POST', headers: { cookie }, body: {} });
  const pin = JSON.parse(created.body).pin;
  const joined = await http(game, 3000, '/api/room/join', { method: 'POST', headers: { origin: 'http://localhost:8000' }, body: { pin, studentName: 'Student', studentId: 'STD-01' } });
  assert.equal(joined.status, 200);
  const denied = await http(game, 3000, '/api/room/control', { method: 'POST', body: { pin, action: 'start' } });
  assert.equal(denied.status, 403);
  const started = await http(game, 3000, '/api/room/control', { method: 'POST', headers: { cookie }, body: { pin, action: 'start' } });
  assert.equal(JSON.parse(started.body).room.state, 'playing');
});

test('donut keeps student.html public URL with the canonical student source', async () => {
  const game = loadGame('교사용_프로그램/donut/server.js');
  const page = await http(game, 3000, '/student.html');
  assert.equal(page.status, 200);
  assert.equal(page.body, fs.readFileSync(path.join(root, '학생용_프로그램/donut/index.html'), 'utf8'));
});

test('legacy page aliases keep query and fragment without obsolete page copies', () => {
  const aliases = {
    '교사용_프로그램/교사용_프로그램.html': 'index.html',
    '학생용_프로그램/학생용_프로그램.html': 'index.html',
    '학생용_프로그램/pico/student.html': 'index.html',
    '학생용_프로그램/donut/student.html': 'index.html',
    '교사용_프로그램/pico/studio/index.html': '../studio.html',
    '교사용_프로그램/donut/student.html': '../../학생용_프로그램/donut/index.html'
  };
  for (const [file, target] of Object.entries(aliases)) {
    const source = fs.readFileSync(path.join(root, file), 'utf8');
    let destination;
    const location = {search:'?name=test&pin=123456',hash:'#record',replace(value){destination=value;}};
    const script = source.match(/<script>([\s\S]*?)<\/script>/)[1];
    vm.runInNewContext(script, {location});
    assert.equal(destination,target+location.search+location.hash);
    assert(fs.existsSync(path.resolve(path.dirname(path.join(root,file)),target)));
    assert(source.length<700,file);
  }
});

test('changed browser scripts compile and escaping treats markup as text', () => {
  const files = ['교사용_프로그램/index.html', '학생용_프로그램/index.html',
    '교사용_프로그램/donut/teacher.html', '교사용_프로그램/pico/dashboard.html',
    '학생용_프로그램/donut/index.html'];
  for (const file of files) {
    const source = fs.readFileSync(path.join(root, file), 'utf8');
    for (const match of source.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/gi)) {
      assert.doesNotThrow(() => new vm.Script(match[1]), file);
    }
    if (source.includes('function escapeHtml')) {
      const helper = source.slice(source.indexOf('function escapeHtml'), source.indexOf('\n}', source.indexOf('function escapeHtml')) + 2);
      const escape = vm.runInNewContext(helper + '; escapeHtml');
      assert.equal(escape('<img src=x onerror="alert(1)">'), '&lt;img src=x onerror=&quot;alert(1)&quot;&gt;');
    }
  }
  assert.doesNotThrow(() => new vm.Script(fs.readFileSync(path.join(root, '교사용_프로그램/alley8/js/teacher.js'), 'utf8')));
});

test('main dashboard puts student name and answer in text nodes', () => {
  const source = fs.readFileSync(path.join(root, '교사용_프로그램/index.html'), 'utf8');
  const render = source.slice(source.indexOf('  function render() {'), source.indexOf('  // 모바일 & 태블릿'));
  const nodes = new Map();
  function element() {
    const children = new Map();
    return { innerHTML: '', textContent: '', style: {}, querySelector(selector) {
      if (!children.has(selector)) children.set(selector, element());
      return children.get(selector);
    }, appendChild(child) { this.child = child; } };
  }
  const document = { getElementById(id) { if (!nodes.has(id)) nodes.set(id, element()); return nodes.get(id); }, createElement: element };
  const payload = '<img src=x onerror="alert(1)">';
  vm.runInNewContext(render + '\nrender();', {
    document, students: [{ student_id: 'STD-01', student_name: payload, student_submission: payload }],
    selectedId: null, filter: 'all', renderDetail() {}, setTimeout() {}
  });
  const card = nodes.get('studentList').child;
  assert.equal(card.querySelector('.student-name').textContent, payload);
  assert.equal(card.querySelector('.submission-preview').textContent, payload);
  assert.equal(card.innerHTML.includes(payload), false);
});

test('real pico HTTP cookie authenticates the subsequent WebSocket connection', { timeout: 5000 }, async t => {
  const nativeHttp = require('node:http');
  const game = loadGame('교사용_프로그램/pico/server.js', true);
  const WebSocket = createRequire(path.join(root, '교사용_프로그램/pico/server.js'))('ws');
  const sockets = [];
  t.after(async () => {
    for (const socket of sockets) socket.terminate();
    for (const socket of game.webSocketServer.clients) socket.terminate();
    await new Promise(resolve => game.webSocketServer.close(resolve));
    await new Promise(resolve => game.httpServer.close(resolve));
  });
  try {
    await new Promise((resolve, reject) => {
      game.httpServer.once('error', reject);
      nativeHttp.Server.prototype.listen.call(game.httpServer, 0, '127.0.0.1', () => {
        game.httpServer.removeListener('error', reject);
        resolve();
      });
    });
  } catch (err) {
    if (err.code === 'EACCES' || err.code === 'EPERM' || err.code === 'EADDRINUSE') {
      t.skip(`Skipping raw socket listen test due to OS port binding restriction (${err.code}): ${err.message}`);
      return;
    }
    throw err;
  }
  const port = game.httpServer.address().port;
  const cookie = await new Promise((resolve, reject) => {
    nativeHttp.get({ hostname: '127.0.0.1', port, path: '/dashboard', headers: { Host: `localhost:${port}` } }, response => {
      assert.equal(response.statusCode, 200);
      response.resume();
      response.on('end', () => resolve(response.headers['set-cookie'][0].split(';')[0]));
    }).on('error', reject);
  }).catch(err => {
    const restriction = ['EACCES', 'EPERM', 'EADDRINUSE'].find(code =>
      err.code === code || err.cause?.code === code || String(err.message).includes(code)
    );
    if (restriction) {
      t.skip(`Skipping raw HTTP/WebSocket authentication assertion due to OS socket restriction (${restriction}): ${err.message}`);
      return null;
    }
    throw err;
  });
  if (!cookie) return;
  function connect(headers) {
    const socket = new WebSocket(`ws://127.0.0.1:${port}`, { headers: { Host: `localhost:${port}`, ...headers } });
    sockets.push(socket);
    return new Promise((resolve, reject) => { socket.once('open', () => resolve(socket)); socket.once('error', reject); });
  }
  async function connectOrSkipForOsRestriction(headers) {
    try {
      return await connect(headers);
    } catch (err) {
      const restriction = ['EACCES', 'EPERM', 'EADDRINUSE'].find(code =>
        err.code === code || err.cause?.code === code || String(err.message).includes(code)
      );
      if (restriction) {
        t.skip(`Skipping raw WebSocket connect assertion due to OS socket restriction (${restriction}): ${err.message}`);
        return null;
      }
      throw err;
    }
  }
  function command(socket, payload) {
    return new Promise((resolve, reject) => {
      socket.once('message', value => resolve(JSON.parse(value)));
      socket.once('error', reject);
      socket.send(JSON.stringify(payload));
    });
  }
  const teacher = await connectOrSkipForOsRestriction({ Cookie: cookie, Origin: `http://localhost:${port}` });
  if (!teacher) return;
  const init = await command(teacher, { event: 'REGISTER_TEACHER_DASHBOARD' });
  assert.equal(init.event, 'INIT_DASHBOARD_STATE');
  const joinCode = init.joinCodes ? init.joinCodes[1] : undefined;
  const student = await connectOrSkipForOsRestriction({ Origin: 'http://localhost:8000' });
  if (!student) return;
  assert.equal((await command(student, { event: 'START_STAGE_COMMAND', groupId: 0 })).event, 'ERROR');
  assert.equal((await command(student, { event: 'JOIN_GROUP_REQUEST', groupId: 1, studentName: 'Student', joinCode })).event, 'JOIN_GROUP_SUCCESS');
});
