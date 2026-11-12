/**
 * 스마트 도넛 카운티 - 무설치 경량 교실 서버 (server.js)
 * 외부 npm 패키지 의존성 없이 Node.js 순수 내장 모듈(http, fs, path, os)만으로 동작합니다.
 * 교사와 학생 간의 실시간 룸 생성, QR 접속, 원격 통제 및 상태 동기화를 처리합니다.
 */

const http = process.env.CLASSROOM_TLS_CERT ? require('https') : require('http');
const fs = require('fs');
const path = require('path');
const os = require('os');
const security = require('../../서버/classroom_security');

const PORT = Number(process.env.CLASSROOM_GAME_PORT || 3000);

// 방 관리 데이터베이스 (인메모리)
// rooms[pin] = { pin, title, teacherId, quizData, state: 'lobby'|'playing'|'paused'|'ended', students: { [id]: { id, name, radius, stage, correctCount, wrongCount, lastUpdate } } }
const rooms = {};

// SSE (Server-Sent Events) 클라이언트 연결 관리
// clients[id] = { res, role: 'teacher'|'student', pin }
const clients = {};

// 로컬 IP 주소 자동 탐색 (교실 Wi-Fi / LAN IP)
function getLocalIPAddress() {
  const interfaces = os.networkInterfaces();
  for (const name of Object.keys(interfaces)) {
    for (const iface of interfaces[name]) {
      if (iface.family === 'IPv4' && !iface.internal) {
        return iface.address;
      }
    }
  }
  return 'localhost';
}

const LOCAL_IP = getLocalIPAddress();

// Students who left a room: kept only for the results export (plan 3.2).
// departed[pin][studentId] = last known student record
const departed = {};

// Common results export: one row per student per room (newest room first).
function exportResults() {
  const rows = [];
  const list = Object.values(rooms).sort((a, b) => (b.createdAt || 0) - (a.createdAt || 0));
  for (const room of list) {
    const seen = new Set();
    const add = (s, present) => {
      seen.add(s.id);
      rows.push({ id: s.id, room: room.pin, name: s.name || '익명 학생', stage: s.stage || 1,
        correct: s.correctCount || 0, wrong: s.wrongCount || 0, size: s.radius || 0,
        connected: present && s.connected !== false });
    };
    Object.values(room.students || {}).forEach(s => add(s, true));
    Object.values(departed[room.pin] || {}).forEach(s => { if (!seen.has(s.id)) add(s, false); });
  }
  return {
    title: '도넛 카운티',
    summary: { rooms: list.length, students: rows.length,
      roomStates: Object.fromEntries(list.map(r => [r.pin, r.state])) },
    columns: [
      { key: 'room', label: '방' }, { key: 'name', label: '이름' }, { key: 'stage', label: '단계' },
      { key: 'correct', label: '맞힌 수' }, { key: 'wrong', label: '틀린 수' }, { key: 'size', label: '도넛 크기' },
      { key: 'connected', label: '접속 중' },
    ],
    rows,
  };
}

// 정적 파일 MIME 타입 매핑
const MIME_TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.svg': 'image/svg+xml'
};

// 방 브로드캐스트 (해당 방의 모든 교사 및 학생에게 이벤트 전송)
function broadcastToRoom(pin, event, data) {
  const msg = `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`;
  for (const [id, client] of Object.entries(clients)) {
    if (client.pin === pin && !client.res.writableEnded) {
      try {
        client.res.write(msg);
      } catch (err) {
        delete clients[id];
      }
    }
  }
}

// HTTP 서버 생성
const createServer=handler=>process.env.CLASSROOM_TLS_CERT?http.createServer(security.tlsOptions(),handler):http.createServer(handler);
const server = createServer((req, res) => {
  if (!security.gameAccess(req,res)) return;
  if(req.method==='GET'&&req.url==='/api/health'){res.writeHead(200,{'Content-Type':'application/json'});res.end(JSON.stringify(security.healthIdentity()));return;}
  if(req.url==='/api/results'){security.sendResults(req,res,exportResults);return;}
  security.publicCors(req, res);
  // CORS 헤더 설정
  res.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type');

  if (req.method === 'OPTIONS') {
    res.writeHead(204);
    res.end();
    return;
  }

  const parsedUrl = new URL(req.url, `http://${req.headers.host || 'localhost'}`);
  const pathname = parsedUrl.pathname;
  if (!security.classroomOrigin(req)) { res.writeHead(403); res.end('Invalid origin'); return; }
  if (['/', '/teacher.html'].includes(pathname) && !security.teacherPage(req, res)) return;
  if (['/api/room/create', '/api/room/control'].includes(pathname) && !security.requireTeacher(req, res)) return;
  if (pathname === '/api/status') {
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ ...security.healthIdentity(), running: true, port: PORT }));
    return;
  }

  // ─── 1. SSE 실시간 스트림 연결 (/api/stream) ───
  if (pathname === '/api/stream') {
    const actor=process.env.THINKGROW_CLOUD_RUNTIME==='1'?security.proxyIdentity(req):null;
    const clientId = actor?.actor_id||parsedUrl.searchParams.get('clientId') || ('client_' + Date.now() + '_' + Math.random());
    const role = parsedUrl.searchParams.get('role') || 'student';
    const pin = parsedUrl.searchParams.get('pin');
    if (role === 'teacher' && !security.requireTeacher(req, res)) return;

    res.writeHead(200, {
      'Content-Type': 'text/event-stream',
      'Cache-Control': 'no-cache',
      'Connection': 'keep-alive',
    });

    clients[clientId] = { res, role, pin, id: clientId };
    res.write(`event: connected\ndata: ${JSON.stringify({ clientId, localIp: LOCAL_IP })}\n\n`);

    const heartbeat=setInterval(()=>{if(!res.writableEnded)res.write(': heartbeat\n\n');},2000);
    heartbeat.unref();
    res.on('close',()=>clearInterval(heartbeat));
    // 연결 종료 시 정리
    req.on('close', () => {
      clearInterval(heartbeat);
      delete clients[clientId];
      if (role === 'student' && pin && rooms[pin]) {
        if(process.env.THINKGROW_CLOUD_RUNTIME==='1'){
          if(rooms[pin].students[clientId])rooms[pin].students[clientId].connected=false;
        }else if(rooms[pin].students[clientId]){
          (departed[pin]=departed[pin]||{})[clientId]={...rooms[pin].students[clientId]};
          delete rooms[pin].students[clientId];
        }
        broadcastToRoom(pin, 'room_updated', rooms[pin]);
      }
    });
    return;
  }

  // ─── 2. 방 생성 (교사) (/api/room/create) ───
  if (pathname === '/api/room/create' && req.method === 'POST') {
    let body = '';
    req.on('data', chunk => body += chunk);
    req.on('end', () => {
      try {
        const data = JSON.parse(body || '{}');
        const pin = String(Math.floor(100000 + Math.random() * 900000)); // 6자리 랜덤 PIN

        rooms[pin] = {
          pin: pin,
          title: data.title || '스마트 도넛 카운티 퀴즈 배틀',
          teacherId: data.teacherId || 'teacher_1',
          timeLimit: data.timeLimit || 180,
          quizData: data.quizData || null,
          state: 'lobby', // 'lobby', 'playing', 'paused', 'ended'
          students: {},
          createdAt: Date.now()
        };

        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ success: true, pin, localIp: LOCAL_IP, room: rooms[pin] }));
      } catch (e) {
        res.writeHead(400, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ success: false, error: e.message }));
      }
    });
    return;
  }

  // ─── 3. 학생 방 입장 (/api/room/join) ───
  if (pathname === '/api/room/join' && req.method === 'POST') {
    const actor=process.env.THINKGROW_CLOUD_RUNTIME==='1'?security.proxyIdentity(req):null;
    if(process.env.THINKGROW_CLOUD_RUNTIME==='1'&&actor?.role!=='student'){res.writeHead(403);res.end(JSON.stringify({error:'학생 계정이 필요합니다.'}));return;}
    let body = '';
    req.on('data', chunk => body += chunk);
    req.on('end', () => {
      try {
        const { pin, studentName, studentId } = JSON.parse(body || '{}');
        const room = rooms[pin];
        if (!room) {
          res.writeHead(404, { 'Content-Type': 'application/json' });
          res.end(JSON.stringify({ success: false, message: '방 번호(PIN)가 존재하지 않습니다.' }));
          return;
        }

        const sid = actor?.actor_id||studentId || ('std_' + Date.now());
        room.students[sid] = actor&&room.students[sid]?{...room.students[sid],connected:true}:{
          id: sid,
          name: actor?.display_name||studentName || '익명 학생',
          radius: 40,
          stage: 1,
          correctCount: 0,
          wrongCount: 0,
          lastUpdate: Date.now()
        };

        // 교사에게 학생 입장 브로드캐스트
        broadcastToRoom(pin, 'room_updated', room);

        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ success: true, room, studentId: sid }));
      } catch (e) {
        res.writeHead(400, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ success: false, error: e.message }));
      }
    });
    return;
  }

  // ─── 4. 교사의 게임 통제 (시작, 일시정지, 종료 등) (/api/room/control) ───
  if (pathname === '/api/room/control' && req.method === 'POST') {
    let body = '';
    req.on('data', chunk => body += chunk);
    req.on('end', () => {
      try {
        const { pin, action, payload } = JSON.parse(body || '{}');
        const room = rooms[pin];
        if (!room) {
          res.writeHead(404, { 'Content-Type': 'application/json' });
          res.end(JSON.stringify({ success: false, message: '방이 없습니다.' }));
          return;
        }

        if (action === 'start') {
          room.state = 'playing';
          if (payload && payload.quizData) room.quizData = payload.quizData;
          broadcastToRoom(pin, 'game_started', { room });
        } else if (action === 'pause') {
          room.state = 'paused';
          broadcastToRoom(pin, 'game_paused', {});
        } else if (action === 'resume') {
          room.state = 'playing';
          broadcastToRoom(pin, 'game_resumed', {});
        } else if (action === 'end') {
          room.state = 'ended';
          broadcastToRoom(pin, 'game_ended', { leaderboard: Object.values(room.students) });
        } else if (action === 'next_stage') {
          broadcastToRoom(pin, 'force_next_stage', {});
        }

        broadcastToRoom(pin, 'room_updated', room);

        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ success: true, room }));
      } catch (e) {
        res.writeHead(400, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ success: false, error: e.message }));
      }
    });
    return;
  }

  // ─── 5. 학생의 실시간 상태 업데이트 (/api/student/update) ───
  if (pathname === '/api/student/update' && req.method === 'POST') {
    const actor=process.env.THINKGROW_CLOUD_RUNTIME==='1'?security.proxyIdentity(req):null;
    if(process.env.THINKGROW_CLOUD_RUNTIME==='1'&&actor?.role!=='student'){res.writeHead(403);res.end(JSON.stringify({error:'학생 계정이 필요합니다.'}));return;}
    let body = '';
    req.on('data', chunk => body += chunk);
    req.on('end', () => {
      try {
        const { pin, studentId:claimedId, radius, stage, correctCount, wrongCount } = JSON.parse(body || '{}');
        const studentId=actor?.actor_id||claimedId;
        if(actor&&claimedId&&claimedId!==actor.actor_id){res.writeHead(403);res.end(JSON.stringify({error:'다른 학생 기록은 변경할 수 없습니다.'}));return;}
        const room = rooms[pin];
        if (room && room.students[studentId]) {
          const s = room.students[studentId];
          s.radius = radius;
          s.stage = stage;
          s.correctCount = correctCount;
          s.wrongCount = wrongCount;
          s.lastUpdate = Date.now();

          // 교사에게 학생 현황 알림
          broadcastToRoom(pin, 'student_progress', { student: s });
        }
        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ success: true }));
      } catch (e) {
        res.writeHead(400, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ success: false }));
      }
    });
    return;
  }

  // ─── 6. 정적 웹 파일 서빙 (teacher.html, student.html 등) ───
  // Keep the public /student.html URL, but use the one maintained student page.
  const studentPage = pathname === '/student.html';
  const staticRoot = studentPage ? path.join(__dirname, '..', '..', '학생용_프로그램', 'donut') : __dirname;
  let safePath = studentPage ? '/index.html' : (pathname === '/' ? '/teacher.html' : pathname);
  let filePath = security.safeStaticFile(staticRoot, safePath.replace(/^\/+/, ''));

  // 디렉토리 탐색 방지
  if (!filePath) {
    res.writeHead(403);
    res.end('Access Denied');
    return;
  }

  fs.stat(filePath, (err, stats) => {
    if (err || !stats.isFile()) {
      res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
      res.end('404 Not Found: ' + pathname);
      return;
    }

    const ext = path.extname(filePath).toLowerCase();
    const contentType = MIME_TYPES[ext] || 'application/octet-stream';

    res.writeHead(200, { 'Content-Type': contentType });
    fs.createReadStream(filePath).pipe(res);
  });
});

// 서버 기동
if(process.env.THINKGROW_CLOUD_RUNTIME==='1')require('../../cloud/engine_state').attach(
  () => ({rooms}),
  data => {if(data?.rooms&&typeof data.rooms==='object'){for(const id of Object.keys(rooms))delete rooms[id];Object.assign(rooms,data.rooms);}}
);
server.listen(PORT, process.env.THINKGROW_CLOUD_RUNTIME==='1'?'127.0.0.1':'0.0.0.0', () => {
  console.log('\n======================================================');
  console.log('🍩 [스마트 도넛 카운티] 교실 멀티플레이어 서버 가동!');
  console.log('======================================================');
  console.log(`📌 교사용 관제 센터 : http://localhost:${PORT}/teacher.html`);
  console.log(`📌 학생용 접속 주소 : http://${LOCAL_IP}:${PORT}/student.html`);
  console.log(`📌 통합 런처 포털   : http://${LOCAL_IP}:${PORT}/`);
  console.log('======================================================\n');
});
