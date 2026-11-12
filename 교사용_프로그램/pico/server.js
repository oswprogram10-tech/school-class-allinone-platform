const http = process.env.CLASSROOM_TLS_CERT ? require('https') : require('http');
const fs = require('fs');
const path = require('path');
const os = require('os');
const crypto = require('crypto');
const { WebSocketServer } = require('ws');
const security = require('../../서버/classroom_security');

const PORT = process.env.PICO_PORT ? parseInt(process.env.PICO_PORT) : 5000;

// 교내 로컬 IP 확인
function getLocalIp() {
  const interfaces = os.networkInterfaces();
  for (const name of Object.keys(interfaces)) {
    for (const iface of interfaces[name]) {
      if (iface.family === 'IPv4' && !iface.internal) {
        return iface.address;
      }
    }
  }
  return '127.0.0.1';
}

const LOCAL_IP = getLocalIp();

// 전역 세션 및 룸 상태 관리
const sessionState = {
  subject: 'MATH',
  grade: 4,
  unitTitle: '4학년 1학기: 괄호와 곱셈 퍼즐',
  totalGroups: 6,
  startTime: null,
  groups: {}
};

const joinCodes = {};
const issuedJoinCodes = new Set();
for (let i = 1; i <= sessionState.totalGroups; i++) {
  let code;
  do { code = String(crypto.randomInt(0, 10000)).padStart(4, '0'); } while (issuedJoinCodes.has(code));
  issuedJoinCodes.add(code);
  joinCodes[i] = code;
}

// 1~6모둠 초기화
for (let i = 1; i <= sessionState.totalGroups; i++) {
  sessionState.groups[i] = {
    groupId: i,
    members: [],
    currentStage: 1,
    stageStartTime: null,
    stageElapsedSeconds: 0,
    isStarted: false,
    isClosed: false,
    clearedStages: [], // [{ stageId: 1, clearTimeStr: '01:25', rawSeconds: 85.0 }]
    totalSeconds: 0,
    status: 'WAITING' // WAITING, IN_PROGRESS, PAUSED, CLEARED, CLOSED, STUCK
  };
}

// 결과 내보내기용 참여 기록 (계획 3.2): 모둠을 떠난 학생도 이름을 남긴다.
// participants[groupId] = Set(studentName)
const participants = {};
function noteParticipant(groupId, name) {
  (participants[groupId] = participants[groupId] || new Set()).add(name);
}

// 공통 결과 내보내기: 모둠마다 한 줄.
function exportResults() {
  const rows = Object.values(sessionState.groups).map(g => {
    const names = new Set([...(participants[g.groupId] || []), ...g.members.map(m => m.name)]);
    return {
      id: String(g.groupId), group: `${g.groupId}모둠`, members: [...names].join(' / '),
      memberCount: names.size, cleared: g.clearedStages.length, currentStage: g.currentStage,
      totalSeconds: Math.round(g.totalSeconds), status: g.status,
      stages: g.clearedStages.map(s => ({ stageId: s.stageId, seconds: Math.round(s.rawSeconds) })),
    };
  }).filter(r => r.memberCount > 0 || r.cleared > 0);
  return {
    title: '피코 파크',
    summary: { subject: sessionState.subject, grade: sessionState.grade, unitTitle: sessionState.unitTitle,
      groups: rows.length, students: rows.reduce((n, r) => n + r.memberCount, 0) },
    columns: [
      { key: 'group', label: '모둠' }, { key: 'members', label: '참여 학생' }, { key: 'cleared', label: '클리어 단계 수' },
      { key: 'currentStage', label: '현재 단계' }, { key: 'totalSeconds', label: '총 소요(초)' }, { key: 'status', label: '상태' },
    ],
    rows,
  };
}

// 1. HTTP 서버 (대시보드 웹 서빙, 스튜디오 서빙 & CSV 리포트 API)
const createServer=handler=>process.env.CLASSROOM_TLS_CERT?http.createServer(security.tlsOptions(),handler):http.createServer(handler);
const server = createServer((req, res) => {
  if (!security.gameAccess(req,res)) return;
  if(req.method==='GET'&&req.url==='/api/health'){res.writeHead(200,{'Content-Type':'application/json'});res.end(JSON.stringify(security.healthIdentity()));return;}
  if(req.url==='/api/results'){security.sendResults(req,res,exportResults);return;}
  security.publicCors(req, res);
  res.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type');

  if (req.method === 'OPTIONS') {
    res.writeHead(204);
    return res.end();
  }

  const parsedUrl = new URL(req.url, `http://${req.headers.host || 'localhost'}`);
  const pathname = parsedUrl.pathname;
  if (['/', '/dashboard', '/dashboard.html', '/studio', '/studio.html', '/studio/index.html'].includes(pathname)
      && !security.teacherPage(req, res)) return;
  if (pathname === '/api/report/csv' && !security.requireTeacher(req, res)) return;

  if (pathname === '/' || pathname === '/dashboard' || pathname === '/dashboard.html') {
    const dashPath = path.join(__dirname, 'dashboard.html');
    fs.readFile(dashPath, 'utf8', (err, data) => {
      if (err) {
        res.writeHead(500, { 'Content-Type': 'text/plain; charset=utf-8' });
        return res.end('대시보드 파일을 불러올 수 없습니다.');
      }
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
      res.end(data);
    });
  } else if (pathname === '/studio' || pathname === '/studio.html' || pathname === '/studio/index.html') {
    let studioPath = path.join(__dirname, 'studio.html');
    if (!fs.existsSync(studioPath)) {
      studioPath = path.join(__dirname, 'studio', 'index.html');
    }
    fs.readFile(studioPath, 'utf8', (err, data) => {
      if (err) {
        res.writeHead(500, { 'Content-Type': 'text/plain; charset=utf-8' });
        return res.end('스튜디오 파일을 불러올 수 없습니다.');
      }
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
      res.end(data);
    });
  } else if (pathname === '/student' || pathname === '/student.html') {
    const studentPath = path.join(__dirname, '..', '..', '학생용_프로그램', 'pico', 'index.html');
    if (fs.existsSync(studentPath)) {
      fs.readFile(studentPath, 'utf8', (err, data) => {
        if (err) {
          res.writeHead(500, { 'Content-Type': 'text/plain; charset=utf-8' });
          return res.end('학생용 플레이어 파일을 불러올 수 없습니다.');
        }
        res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
        res.end(data);
      });
      return;
    }
    res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
    res.end('학생용 플레이어를 찾을 수 없습니다.');
  } else if (pathname === '/api/status') {
    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
    res.end(JSON.stringify({
      ...security.healthIdentity(),
      running: true,
      port: PORT,
      ip: LOCAL_IP,
      sessionState: sessionState
    }));
  } else if (pathname === '/api/report/csv') {
    // CSV 결과 리포트 추출
    let csv = '\uFEFF모둠,과목,단원,조원 명단,클리어 스테이지 수,총 소요 시간,세부 기록\n';
    for (const gid of Object.keys(sessionState.groups)) {
      const g = sessionState.groups[gid];
      const membersStr = g.members.map(m => m.name).join(' / ') || '없음';
      const detailStr = g.clearedStages.map(s => `Stage ${s.stageId}(${s.clearTimeStr})`).join('; ') || '기록 없음';
      const totalMinutes = Math.floor(g.totalSeconds / 60);
      const totalSecs = Math.floor(g.totalSeconds % 60);
      const totalStr = `${totalMinutes}분 ${totalSecs}초`;
      csv += `${g.groupId}모둠,${sessionState.subject},"${sessionState.unitTitle}","${membersStr}",${g.clearedStages.length},"${totalStr}","${detailStr}"\n`;
    }
    res.writeHead(200, {
      'Content-Type': 'text/csv; charset=utf-8',
      'Content-Disposition': 'attachment; filename="edupark_class_report.csv"'
    });
    res.end(csv);
  } else {
    res.writeHead(404, { 'Content-Type': 'text/plain' });
    res.end('Not Found');
  }
});

// 2. WebSocket 서버 (모둠별 룸 분리 채널 및 패킷 릴레이)
const wss = new WebSocketServer({ server, verifyClient: ({req}) => security.gameRequestAllowed(req) && security.classroomOrigin(req) });

const teacherClients = new Set();
const studentClients = new Map(); // ws => { groupId, studentName, colorIdx }

function broadcastToTeacher(payload) {
  const msg = JSON.stringify(payload);
  for (const ws of teacherClients) {
    if (ws.readyState === ws.OPEN) {
      ws.send(msg);
    }
  }
}

function broadcastToRoom(groupId, payload, excludeWs = null) {
  const msg = JSON.stringify(payload);
  for (const [ws, info] of studentClients.entries()) {
    if (Number(info.groupId) === Number(groupId) && ws !== excludeWs && ws.readyState === ws.OPEN) {
      ws.send(msg);
    }
  }
}

wss.on('connection', (ws, req) => {
  if (!security.classroomOrigin(req)) { ws.close(1008, 'Invalid origin'); return; }
  ws.isTeacher = security.validTeacher(req);
  ws.centralActor=process.env.THINKGROW_CLOUD_RUNTIME==='1'?security.proxyIdentity(req):null;
  ws.on('error', () => ws.terminate());
  ws.on('message', (message) => {
    try {
      const data = JSON.parse(message);
      handleMessage(ws, data);
    } catch (e) {
      console.error('JSON 파싱 오류:', e);
    }
  });

  ws.on('close', () => {
    if (teacherClients.has(ws)) {
      teacherClients.delete(ws);
    } else if (studentClients.has(ws)) {
      const info = studentClients.get(ws);
      studentClients.delete(ws);
      
      // 모둠 명단에서 제거
      const grp = sessionState.groups[info.groupId];
      if (grp) {
        grp.members = grp.members.filter(m => m.name !== info.studentName);
        broadcastToTeacher({
          event: 'DASHBOARD_UPDATE_GROUPS',
          groups: sessionState.groups
        });
        broadcastToRoom(info.groupId, {
          event: 'PLAYER_DISCONNECTED',
          studentName: info.studentName
        });
      }
    }
  });
});

function handleMessage(ws, data) {
  if (!data || typeof data !== 'object' || Array.isArray(data)) return;
  const teacherEvents = new Set([
    'REGISTER_TEACHER_DASHBOARD', 'CONFIG_SUBJECT_ROOM', 'START_STAGE_COMMAND',
    'PAUSE_STAGE_COMMAND', 'END_GROUP_SESSION', 'TEACHER_INTERVENE'
  ]);
  if (teacherEvents.has(data.event) && !ws.isTeacher) {
    ws.send(JSON.stringify({ event: 'ERROR', message: '교사 권한이 필요합니다.' }));
    return;
  }
  switch (data.event) {
    // [교사] 대시보드 등록
    case 'REGISTER_TEACHER_DASHBOARD': {
      teacherClients.add(ws);
      ws.send(JSON.stringify({
        event: 'INIT_DASHBOARD_STATE',
        sessionState: sessionState,
        joinCodes: ws.isTeacher ? joinCodes : undefined,
        localIp: LOCAL_IP,
        port: PORT
      }));
      break;
    }

    // [교사] 과목 및 룸 개설 설정 변경
    case 'CONFIG_SUBJECT_ROOM': {
      sessionState.subject = data.subject || 'MATH';
      sessionState.grade = data.grade || 4;
      sessionState.unitTitle = data.unitTitle || '';
      broadcastToTeacher({
        event: 'SESSION_CONFIG_CHANGED',
        sessionState: sessionState
      });
      break;
    }

    // [교사] 전체 또는 특정 모둠 스테이지 시작 신호
    case 'START_STAGE_COMMAND': {
      const targetGroup = data.groupId; // 0이면 전체 모둠
      const now = Date.now();
      
      const startGroup = (gid) => {
        const g = sessionState.groups[gid];
        if (g && !g.isClosed) {
          const resume = g.status === 'PAUSED';
          if (!resume) g.stageElapsedSeconds = 0;
          g.isStarted = true;
          g.status = 'IN_PROGRESS';
          g.stageStartTime = now;
          broadcastToRoom(gid, {
            event: 'STAGE_START_SIGNAL',
            stageId: g.currentStage,
            startTimestamp: now,
            resume,
            elapsedSeconds: g.stageElapsedSeconds
          });
        }
      };

      if (targetGroup === 0 || !targetGroup) {
        for (const gid of Object.keys(sessionState.groups)) startGroup(gid);
      } else {
        startGroup(targetGroup);
      }

      broadcastToTeacher({
        event: 'DASHBOARD_UPDATE_GROUPS',
        groups: sessionState.groups
      });
      break;
    }

    // [교사] 일시 정지: 현재 단계의 진행 시간과 게임 상태를 유지한다.
    case 'PAUSE_STAGE_COMMAND': {
      const targetGroup = Number(data.groupId);
      const pauseGroup = (gid) => {
        const g = sessionState.groups[gid];
        if (!g || g.isClosed || !g.isStarted) return;
        const now = Date.now();
        g.stageElapsedSeconds += Math.max(0, (now - g.stageStartTime) / 1000);
        g.stageStartTime = null;
        g.isStarted = false;
        g.status = 'PAUSED';
        broadcastToRoom(gid, {
          event: 'STAGE_PAUSE_SIGNAL',
          stageId: g.currentStage,
          elapsedSeconds: g.stageElapsedSeconds
        });
      };
      if (targetGroup === 0) {
        for (const gid of Object.keys(sessionState.groups)) pauseGroup(gid);
      } else {
        pauseGroup(targetGroup);
      }
      broadcastToTeacher({ event: 'DASHBOARD_UPDATE_GROUPS', groups: sessionState.groups });
      break;
    }

    // [교사] 세션 종료: 종료된 모둠은 같은 접속 코드로 다시 입장할 수 없다.
    case 'END_GROUP_SESSION': {
      const targetGroup = Number(data.groupId);
      const closeGroup = (gid) => {
        const g = sessionState.groups[gid];
        if (!g || g.isClosed) return;
        g.isClosed = true;
        g.isStarted = false;
        g.stageStartTime = null;
        g.stageElapsedSeconds = 0;
        g.status = 'CLOSED';
        const endedMessage = JSON.stringify({ event: 'STAGE_END_SIGNAL', message: '선생님이 이 모둠의 게임을 종료했습니다.' });
        for (const [client, info] of [...studentClients.entries()]) {
          if (Number(info.groupId) !== Number(gid)) continue;
          studentClients.delete(client);
          if (client.readyState === client.OPEN) {
            client.send(endedMessage, () => client.close(1000, 'teacher ended session'));
          } else {
            try { client.terminate(); } catch {}
          }
        }
        g.members = [];
      };
      if (targetGroup === 0) {
        for (const gid of Object.keys(sessionState.groups)) closeGroup(gid);
      } else {
        closeGroup(targetGroup);
      }
      broadcastToTeacher({ event: 'DASHBOARD_UPDATE_GROUPS', groups: sessionState.groups });
      break;
    }

    // [교사] 원격 개입: 힌트 발송 or 강제 문 개방
    case 'TEACHER_INTERVENE': {
      const gid = data.groupId;
      broadcastToRoom(gid, {
        event: 'TEACHER_COMMAND',
        action: data.action, // 'SEND_HINT' or 'FORCE_OPEN_DOOR'
        message: data.message
      });
      break;
    }

    // [학생] 모둠 방 입장 요청
    case 'JOIN_GROUP_REQUEST': {
      const gid = parseInt(data.groupId);
      const suppliedCode = String(data.joinCode || '');
      const grp = sessionState.groups[gid];
      if (!grp || !/^\d{4}$/.test(suppliedCode) || suppliedCode !== joinCodes[gid]) {
        ws.send(JSON.stringify({ event: 'JOIN_GROUP_REJECTED', message: '모둠 코드가 맞지 않습니다. 선생님이 안내한 QR 코드나 4자리 숫자를 확인해 주세요.' }));
        return;
      }
      if (grp.isClosed) {
        ws.send(JSON.stringify({ event: 'JOIN_GROUP_REJECTED', code: 'SESSION_CLOSED', message: '선생님이 이 모둠의 게임을 종료했습니다. 새 접속 안내를 받아 주세요.' }));
        return;
      }
      if(process.env.THINKGROW_CLOUD_RUNTIME==='1'&&ws.centralActor?.role!=='student'){ws.send(JSON.stringify({event:'ERROR',message:'학생 계정이 필요합니다.'}));return;}
      const studentName = ws.centralActor?.display_name||data.studentName || `학생_${Math.floor(Math.random()*1000)}`;
      const colorIdx = data.colorIndex || 0;

      studentClients.set(ws, { groupId: gid, studentName, colorIdx });
      noteParticipant(gid, studentName);

      if (grp) {
        if (!grp.members.some(m => m.name === studentName)) {
          grp.members.push({ name: studentName, colorIndex: colorIdx });
        }
      }

      ws.send(JSON.stringify({
        event: 'JOIN_GROUP_SUCCESS',
        groupId: gid,
        studentName: studentName,
        currentStage: grp ? grp.currentStage : 1,
        subject: sessionState.subject,
        unitTitle: sessionState.unitTitle
      }));

      // 룸 내 다른 동료들에게 입장 알림
      broadcastToRoom(gid, {
        event: 'NEW_PLAYER_JOINED',
        members: grp ? grp.members : []
      }, ws);

      // 교사 대시보드 인원 갱신
      broadcastToTeacher({
        event: 'DASHBOARD_UPDATE_GROUPS',
        groups: sessionState.groups
      });
      break;
    }

    // [학생] 위치/이동 동기화 (같은 모둠 내에만 초고속 릴레이)
    case 'PLAYER_POS_SYNC':
    case 'PLAYER_INPUT_SYNC':
    case 'BLOCK_SYNC': {
      const info = studentClients.get(ws);
      if (info) {
        broadcastToRoom(info.groupId, data, ws);
      }
      break;
    }

    // [학생] 스테이지 클리어 보고 (정밀 타이머 기록)
    case 'STAGE_CLEARED_EVENT': {
      const info = studentClients.get(ws);
      if (info) {
        const grp = sessionState.groups[info.groupId];
        if (grp && grp.isStarted) {
          const rawSec = Math.max(0, grp.stageElapsedSeconds + Math.max(0, (Date.now() - grp.stageStartTime) / 1000));
          const mins = Math.floor(rawSec / 60);
          const secs = Math.floor(rawSec % 60);
          const clearStr = `${mins < 10 ? '0' : ''}${mins}:${secs < 10 ? '0' : ''}${secs}`;

          grp.clearedStages.push({
            stageId: grp.currentStage,
            clearTimeStr: clearStr,
            rawSeconds: rawSec
          });
          grp.totalSeconds += rawSec;
          grp.currentStage += 1;
          grp.isStarted = false;
          grp.stageStartTime = null;
          grp.stageElapsedSeconds = 0;
          grp.status = 'CLEARED';

          // 교사 대시보드에 실시간 기록 로그 브로드캐스트
          broadcastToTeacher({
            event: 'LOG_STAGE_CLEARED',
            groupId: info.groupId,
            stageId: grp.currentStage - 1,
            clearTimeStr: clearStr,
            groups: sessionState.groups
          });

          // 룸 내 학생들에게 클리어 팡파레 브로드캐스트
          broadcastToRoom(info.groupId, {
            event: 'ROOM_STAGE_CLEARED_ANNOUNCEMENT',
            clearTimeStr: clearStr,
            nextStage: grp.currentStage
          });
        }
      }
      break;
    }
  }
}

if(process.env.THINKGROW_CLOUD_RUNTIME==='1')require('../../cloud/engine_state').attach(
  () => ({sessionState,joinCodes}),
  data => {if(data?.sessionState&&data.joinCodes){Object.assign(sessionState,data.sessionState);for(const key of Object.keys(joinCodes))delete joinCodes[key];Object.assign(joinCodes,data.joinCodes);}}
);
server.listen(PORT, process.env.THINKGROW_CLOUD_RUNTIME==='1'?'127.0.0.1':'0.0.0.0', () => {
  console.log('================================================================');
  console.log('🎮 [에듀 파크 (Edu-Park)] 교사 마스터 서버 & 룸 중계 시스템 구동 완료');
  console.log(`🌐 로컬 관제 대시보드:  http://localhost:${PORT}`);
  console.log(`🎨 맵 커스텀 스튜디오:  http://localhost:${PORT}/studio`);
  console.log(`🔌 웹소켓 룸 중계 포트: ws://${LOCAL_IP}:${PORT}`);
  console.log('================================================================');
});
