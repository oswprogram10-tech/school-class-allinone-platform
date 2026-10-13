/**
 * 8번 골목 - 교사 호스트 서버 (무설치 Node.js 내장 모듈 전용)
 */
'use strict';
const http = require('http');
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const os = require('os');

const ROOT = path.join(__dirname, '..');
const PORT = 8080;

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.png': 'image/png',
};

let roomCode = generateRoomCode();
let quizData = loadDefaultQuizzes();
let students = new Map();
let teacherSocket = null;

function generateRoomCode() {
  return String(Math.floor(1000 + Math.random() * 9000));
}

function loadDefaultQuizzes() {
  try {
    const p = path.join(__dirname, 'data', 'default_quizzes.json');
    return JSON.parse(fs.readFileSync(p, 'utf8'));
  } catch (e) { return []; }
}

function getLocalIP() {
  const ifaces = os.networkInterfaces();
  for (const name of Object.keys(ifaces)) {
    for (const iface of ifaces[name]) {
      if (iface.family === 'IPv4' && !iface.internal) return iface.address;
    }
  }
  return '127.0.0.1';
}

const server = http.createServer((req, res) => {
  let urlPath = req.url.split('?')[0];
  if (urlPath === '/' || urlPath === '/teacher' || urlPath === '/teacher/') urlPath = '/teacher/index.html';
  else if (urlPath === '/student' || urlPath === '/student/') urlPath = '/student/index.html';
  const filePath = path.join(ROOT, urlPath);
  const ext = path.extname(filePath);
  const contentType = MIME[ext] || 'application/octet-stream';
  fs.readFile(filePath, (err, data) => {
    if (err) { res.writeHead(404); res.end('404 Not Found'); return; }
    res.writeHead(200, { 'Content-Type': contentType });
    res.end(data);
  });
});

function wsHandshake(req, socket) {
  const key = req.headers['sec-websocket-key'];
  const accept = crypto.createHash('sha1')
    .update(key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').digest('base64');
  socket.write(
    'HTTP/1.1 101 Switching Protocols\r\n' +
    'Upgrade: websocket\r\nConnection: Upgrade\r\n' +
    'Sec-WebSocket-Accept: ' + accept + '\r\n\r\n'
  );
}

function wsParseFrame(buf) {
  if (buf.length < 2) return null;
  const masked = (buf[1] & 0x80) !== 0;
  let payloadLen = buf[1] & 0x7f;
  let offset = 2;
  if (payloadLen === 126) { payloadLen = buf.readUInt16BE(2); offset = 4; }
  else if (payloadLen === 127) { payloadLen = Number(buf.readBigUInt64BE(2)); offset = 10; }
  const needed = offset + (masked ? 4 : 0) + payloadLen;
  if (buf.length < needed) return null;
  let payload;
  if (masked) {
    const mask = buf.slice(offset, offset + 4); offset += 4;
    payload = Buffer.alloc(payloadLen);
    for (let i = 0; i < payloadLen; i++) payload[i] = buf[offset + i] ^ mask[i % 4];
  } else {
    payload = buf.slice(offset, offset + payloadLen);
  }
  return { opcode: buf[0] & 0x0f, payload, totalLength: needed };
}

function wsSend(socket, data) {
  if (!socket || socket.destroyed) return;
  const payload = Buffer.from(typeof data === 'string' ? data : JSON.stringify(data), 'utf8');
  const len = payload.length;
  let header;
  if (len < 126) header = Buffer.from([0x81, len]);
  else if (len < 65536) header = Buffer.from([0x81, 126, (len >> 8) & 0xff, len & 0xff]);
  else header = Buffer.from([0x81, 127, 0, 0, 0, 0, (len >> 24) & 0xff, (len >> 16) & 0xff, (len >> 8) & 0xff, len & 0xff]);
  try { socket.write(Buffer.concat([header, payload])); } catch (e) {}
}

function broadcastTeacher(msg) { if (teacherSocket) wsSend(teacherSocket, msg); }
function broadcastStudents(msg) { students.forEach(s => { if (s.socket) wsSend(s.socket, msg); }); }

function computeStats() {
  const list = [];
  students.forEach((s, id) => {
    list.push({ id, name: s.name, stage: s.stage, status: s.status, attempts: s.attempts,
      wrongQuestions: s.wrongQuestions, joinedAt: s.joinedAt, finishedAt: s.finishedAt,
      elapsedSec: s.finishedAt ? Math.floor((s.finishedAt - s.joinedAt) / 1000) : null });
  });
  list.sort((a, b) => {
    if (a.status === 'finished' && b.status !== 'finished') return -1;
    if (b.status === 'finished' && a.status !== 'finished') return 1;
    if (a.finishedAt && b.finishedAt) return a.finishedAt - b.finishedAt;
    return (b.stage || 0) - (a.stage || 0);
  });
  const wrongByQuestion = {};
  students.forEach(s => { (s.wrongQuestions || []).forEach(q => { wrongByQuestion[q] = (wrongByQuestion[q] || 0) + 1; }); });
  return { ranking: list, wrongByQuestion, totalStudents: students.size };
}

function handleMessage(socket, raw, isTeacher) {
  let msg; try { msg = JSON.parse(raw); } catch { return; }
  const { type } = msg;
  if (isTeacher) {
    if (type === 'teacher_init') {
      teacherSocket = socket;
      wsSend(socket, JSON.stringify({ type: 'server_info', roomCode, ip: getLocalIP(), port: PORT, quizData }));
      const list = [];
      students.forEach((s, id) => list.push({ id, name: s.name, stage: s.stage, status: s.status, attempts: s.attempts, finishedAt: s.finishedAt }));
      wsSend(socket, JSON.stringify({ type: 'student_list', students: list }));
    } else if (type === 'update_quiz') {
      quizData = msg.quizData;
      broadcastStudents(JSON.stringify({ type: 'quiz_update', quizData }));
      wsSend(socket, JSON.stringify({ type: 'quiz_saved' }));
    } else if (type === 'new_room_code') {
      roomCode = msg.code || generateRoomCode();
      wsSend(socket, JSON.stringify({ type: 'room_code_updated', roomCode }));
    } else if (type === 'end_session') {
      const stats = computeStats();
      wsSend(socket, JSON.stringify({ type: 'final_stats', stats }));
      broadcastStudents(JSON.stringify({ type: 'session_ended' }));
    }
  } else {
    if (type === 'student_join') {
      if (msg.roomCode !== roomCode) {
        wsSend(socket, JSON.stringify({ type: 'join_error', reason: '룸 코드가 올바르지 않습니다.' })); return;
      }
      const id = crypto.randomBytes(4).toString('hex');
      socket._studentId = id;
      students.set(id, { socket, name: msg.name || '익명', stage: 0, status: 'playing',
        attempts: 0, wrongQuestions: [], joinedAt: Date.now(), finishedAt: null });
      wsSend(socket, JSON.stringify({ type: 'join_ok', sessionId: id, quizData }));
      broadcastTeacher(JSON.stringify({ type: 'student_joined', id, name: msg.name || '익명', stage: 0, status: 'playing', attempts: 0 }));
    } else if (type === 'progress_update') {
      const id = socket._studentId;
      const s = students.get(id); if (!s) return;
      s.stage = msg.stage; s.status = msg.status || s.status; s.attempts = msg.attempts || s.attempts;
      if (msg.wrongQuestion) s.wrongQuestions.push(msg.wrongQuestion);
      if (msg.status === 'finished') s.finishedAt = Date.now();
      broadcastTeacher(JSON.stringify({ type: 'student_update', id, name: s.name, stage: s.stage, status: s.status, attempts: s.attempts, finishedAt: s.finishedAt }));
      const allDone = [...students.values()].every(st => st.status === 'finished');
      if (allDone && students.size > 0) {
        broadcastTeacher(JSON.stringify({ type: 'all_finished', stats: computeStats() }));
      }
    }
  }
}

server.on('upgrade', (req, socket) => {
  const isTeacher = req.url.includes('/ws/teacher');
  if (!req.headers['upgrade'] || req.headers['upgrade'].toLowerCase() !== 'websocket') { socket.destroy(); return; }
  wsHandshake(req, socket);
  socket.setKeepAlive(true);
  let buf = Buffer.alloc(0);
  socket.on('data', chunk => {
    buf = Buffer.concat([buf, chunk]);
    while (true) {
      const frame = wsParseFrame(buf); if (!frame) break;
      buf = buf.slice(frame.totalLength);
      if (frame.opcode === 1) handleMessage(socket, frame.payload.toString('utf8'), isTeacher);
      else if (frame.opcode === 8) socket.destroy();
    }
  });
  socket.on('close', () => {
    if (isTeacher && socket === teacherSocket) teacherSocket = null;
    if (socket._studentId) {
      students.delete(socket._studentId);
      broadcastTeacher(JSON.stringify({ type: 'student_left', id: socket._studentId }));
    }
  });
  socket.on('error', () => socket.destroy());
});

server.listen(PORT, '0.0.0.0', () => {
  const ip = getLocalIP();
  console.log('========================================');
  console.log('  8번 골목 - 교사 호스트 서버 시작!');
  console.log('========================================');
  console.log('  교사 대시보드: http://localhost:' + PORT + '/teacher/');
  console.log('  학생 접속 URL: http://' + ip + ':' + PORT + '/student/');
  console.log('========================================');
});
