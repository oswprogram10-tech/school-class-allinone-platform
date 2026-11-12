/**
 * 8번 골목 - 교사 호스트 서버 (무설치 Node.js 내장 모듈 전용)
 */
'use strict';
const http = process.env.CLASSROOM_TLS_CERT ? require('https') : require('http');
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const os = require('os');
const security = require('../../서버/classroom_security');

// 디렉터리 경로 자동 탐색 (교사용 및 학생용 분리 구조 지원)
const TEACHER_DIR = fs.existsSync(path.join(__dirname, 'index.html'))
  ? __dirname
  : path.join(__dirname, '..', 'teacher');

let STUDENT_DIR = path.join(__dirname, '..', '..', '학생용_프로그램', 'alley8');
if (!fs.existsSync(STUDENT_DIR)) {
  STUDENT_DIR = path.join(__dirname, '..', 'student');
}

const PORT = Number(process.env.CLASSROOM_GAME_PORT || 8080);

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.svg': 'image/svg+xml',
};

let roomCode = generateRoomCode();
let quizData = loadDefaultQuizzes();
let students = new Map();
// Students who left this room: kept only for the results export, not shown live.
let departed = new Map();
let teacherSocket = null;
let sessionEnded = false;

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

const createServer=handler=>process.env.CLASSROOM_TLS_CERT?http.createServer(security.tlsOptions(),handler):http.createServer(handler);
const server = createServer((req, res) => {
  if (!security.gameAccess(req,res)) return;
  if(req.method==='GET'&&req.url==='/api/health'){res.writeHead(200,{'Content-Type':'application/json'});res.end(JSON.stringify({...security.healthIdentity(),roomCode}));return;}
  if(req.url==='/api/results'){security.sendResults(req,res,exportResults);return;}
  security.publicCors(req, res);
  // CORS 헤더 설정
  res.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type');

  if (req.method === 'OPTIONS') {
    res.writeHead(200);
    res.end();
    return;
  }

  let urlPath;
  try { urlPath = decodeURIComponent(req.url.split('?')[0]); }
  catch { res.writeHead(400); res.end('Invalid path'); return; }
  res.setHeader('X-Content-Type-Options', 'nosniff');

  // 1) 서버 상태 확인 API (/api/status)
  if (urlPath === '/api/status') {
    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
    res.end(JSON.stringify({
      ...security.healthIdentity(),
      status: 'online',
      roomCode: roomCode,
      studentsCount: students.size,
      ip: getLocalIP(),
      port: PORT
    }));
    return;
  }

  // 2) 정적 파일 라우팅
  const teacherRoute = urlPath === '/' || urlPath === '/teacher' || urlPath.startsWith('/teacher/');
  if (teacherRoute && !security.teacherPage(req, res)) return;
  let filePath;
  if (urlPath === '/' || urlPath === '/teacher' || urlPath === '/teacher/') {
    filePath = path.join(TEACHER_DIR, 'index.html');
  } else if (urlPath === '/student' || urlPath === '/student/') {
    filePath = path.join(STUDENT_DIR, 'index.html');
  } else if (urlPath.startsWith('/teacher/')) {
    filePath = path.join(TEACHER_DIR, urlPath.slice('/teacher/'.length));
  } else if (urlPath.startsWith('/student/')) {
    filePath = path.join(STUDENT_DIR, urlPath.slice('/student/'.length));
  } else {
    // 상대 경로: 교사용 또는 학생용 폴더에서 순차 탐색
    const inTeacher = path.join(TEACHER_DIR, urlPath);
    const inStudent = path.join(STUDENT_DIR, urlPath);
    if (fs.existsSync(inTeacher) && fs.statSync(inTeacher).isFile()) {
      filePath = inTeacher;
    } else if (fs.existsSync(inStudent) && fs.statSync(inStudent).isFile()) {
      filePath = inStudent;
    } else {
      filePath = inTeacher;
    }
  }

  const allowedTeacher = security.safeStaticFile(TEACHER_DIR, path.relative(TEACHER_DIR, filePath));
  const allowedStudent = security.safeStaticFile(STUDENT_DIR, path.relative(STUDENT_DIR, filePath));
  if (!allowedTeacher && !allowedStudent) { res.writeHead(403); res.end('Access Denied'); return; }
  if (allowedTeacher && !teacherRoute && !security.requireTeacher(req, res)) return;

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
  if (payloadLen === 126) {
    if (buf.length < 4) return null;
    payloadLen = buf.readUInt16BE(2); offset = 4;
  } else if (payloadLen === 127) {
    if (buf.length < 10) return null;
    const length = buf.readBigUInt64BE(2);
    if (length > 1024n * 1024n) throw new Error('Frame too large');
    payloadLen = Number(length); offset = 10;
  }
  if (!masked || payloadLen > 1024 * 1024) throw new Error('Invalid client frame');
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

// Common results export (plan 3.2): one row per student who joined this room.
function exportResults() {
  const rows = [];
  const add = (id, s, present) => rows.push({
    id, name: s.name || '익명', stage: s.stage || 0, status: s.status || 'playing',
    attempts: s.attempts || 0, wrong: (s.wrongQuestions || []).length,
    elapsedSec: s.finishedAt ? Math.floor((s.finishedAt - s.joinedAt) / 1000) : null,
    connected: present && !!s.socket,
  });
  students.forEach((s, id) => add(id, s, true));
  departed.forEach((s, id) => { if (!students.has(id)) add(id, s, false); });
  const wrongByQuestion = {};
  [...students.values(), ...departed.values()].forEach(s => (s.wrongQuestions || []).forEach(q => { wrongByQuestion[q] = (wrongByQuestion[q] || 0) + 1; }));
  return {
    title: '8번 골목',
    summary: { roomCode, sessionEnded, students: rows.length, finished: rows.filter(r => r.status === 'finished').length },
    columns: [
      { key: 'name', label: '이름' }, { key: 'stage', label: '도달 단계' }, { key: 'status', label: '상태' },
      { key: 'attempts', label: '시도' }, { key: 'wrong', label: '틀린 문제 수' }, { key: 'elapsedSec', label: '완주 시간(초)' },
      { key: 'connected', label: '접속 중' },
    ],
    rows,
    detail: { wrongByQuestion },
  };
}

function handleMessage(socket, raw, isTeacher) {
  let msg; try { msg = JSON.parse(raw); } catch { return; }
  if (!msg || typeof msg !== 'object' || Array.isArray(msg)) return;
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
      if (sessionEnded) {
        // A teacher-issued new code explicitly opens a fresh room after the
        // previous session was closed; old student progress stays in the final
        // stats the teacher already received, not in the new room roster.
        students = new Map();
        departed = new Map();
        sessionEnded = false;
      }
      roomCode = msg.code || generateRoomCode();
      wsSend(socket, JSON.stringify({ type: 'room_code_updated', roomCode }));
    } else if (type === 'end_session') {
      sessionEnded = true;
      const stats = computeStats();
      wsSend(socket, JSON.stringify({ type: 'final_stats', stats }));
      broadcastStudents(JSON.stringify({ type: 'session_ended' }));
    }
  } else {
    if (type === 'student_join') {
      if (sessionEnded) {
        wsSend(socket, JSON.stringify({ type: 'join_error', reason: '선생님이 이 게임 세션을 종료했습니다. 새 룸 코드가 나오면 다시 접속해 주세요.' })); return;
      }
      if (msg.roomCode !== roomCode) {
        wsSend(socket, JSON.stringify({ type: 'join_error', reason: '룸 코드가 올바르지 않습니다.' })); return;
      }
      const actor=socket._centralActor;
      if(process.env.THINKGROW_CLOUD_RUNTIME==='1'&&actor?.role!=='student'){wsSend(socket,JSON.stringify({type:'join_error',reason:'학생 계정이 필요합니다.'}));return;}
      const id = actor?.actor_id||crypto.randomBytes(4).toString('hex');
      socket._studentId = id;
      const old=actor&&students.get(id);
      if(old?.socket&&old.socket!==socket)old.socket.destroy();
      const state=old||{stage:0,status:'playing',attempts:0,wrongQuestions:[],joinedAt:Date.now(),finishedAt:null};
      state.socket=socket;state.name=actor?.display_name||msg.name||'익명';students.set(id,state);
      wsSend(socket, JSON.stringify({ type: 'join_ok', sessionId: id, quizData, progress:actor?{stage:state.stage,status:state.status,attempts:state.attempts}:undefined }));
      broadcastTeacher(JSON.stringify({ type: 'student_joined', id, name:state.name,stage:state.stage,status:state.status,attempts:state.attempts }));
    } else if (type === 'progress_update') {
      if (sessionEnded) {
        wsSend(socket, JSON.stringify({ type: 'session_ended' })); return;
      }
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
  if (!security.gameRequestAllowed(req)) { socket.end('HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n'); return; }
  const route = req.url.split('?')[0];
  const isTeacher = route === '/ws/teacher';
  if (!['/ws/teacher', '/ws/student'].includes(route) || !security.classroomOrigin(req)
      || (isTeacher && !security.validTeacher(req))) {
    socket.end('HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n'); return;
  }
  if (!req.headers['upgrade'] || req.headers['upgrade'].toLowerCase() !== 'websocket') { socket.destroy(); return; }
  if (!req.headers['sec-websocket-key']) { socket.destroy(); return; }
  wsHandshake(req, socket);
  socket._centralActor=process.env.THINKGROW_CLOUD_RUNTIME==='1'?security.proxyIdentity(req):null;
  socket.setKeepAlive(true);
  let buf = Buffer.alloc(0);
  socket.on('data', chunk => {
    try {
      buf = Buffer.concat([buf, chunk]);
      if (buf.length > 1024 * 1024 + 14) throw new Error('Frame too large');
      while (true) {
        const frame = wsParseFrame(buf); if (!frame) break;
        buf = buf.slice(frame.totalLength);
        if (frame.opcode === 1) handleMessage(socket, frame.payload.toString('utf8'), isTeacher);
        else if (frame.opcode === 8) socket.destroy();
      }
    } catch { socket.destroy(); }
  });
  socket.on('close', () => {
    if (isTeacher && socket === teacherSocket) teacherSocket = null;
    if (socket._studentId) {
      const pupil=students.get(socket._studentId);
      if(pupil?.socket!==socket)return;
      if(process.env.THINKGROW_CLOUD_RUNTIME==='1')pupil.socket=null;
      else{students.delete(socket._studentId);departed.set(socket._studentId,{...pupil,socket:null});}
      broadcastTeacher(JSON.stringify({ type: 'student_left', id: socket._studentId }));
    }
  });
  socket.on('error', () => socket.destroy());
});

if(process.env.THINKGROW_CLOUD_RUNTIME==='1')require('../../cloud/engine_state').attach(
  () => ({roomCode, quizData, sessionEnded, students:[...students.entries()].map(([id,s])=>[id,{...s,socket:null}])}),
  data => {if(data&&Array.isArray(data.quizData)&&Array.isArray(data.students)){roomCode=data.roomCode;quizData=data.quizData;sessionEnded=data.sessionEnded===true;students=new Map(data.students.map(([id,s])=>[id,{...s,socket:null}]));}}
);
server.listen(PORT, process.env.THINKGROW_CLOUD_RUNTIME==='1'?'127.0.0.1':'0.0.0.0', () => {
  const ip = getLocalIP();
  console.log('========================================');
  console.log('  8번 골목 - 교사 호스트 서버 시작!');
  console.log('========================================');
  console.log('  교사 대시보드: http://localhost:' + PORT + '/teacher/');
  console.log('  학생 접속 URL: http://' + ip + ':' + PORT + '/student/');
  console.log('========================================');
});
