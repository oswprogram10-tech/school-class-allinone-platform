function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
}
const DEFAULT_QUIZ_DATA = [
  {"id":1,"subject":"생활안전","question":"횡단보도의 초록불이 깜빡일 때는 지금 바로 뛰어 건너야 한다.","answer":"X","explanation":"초록불이 깜빡일 때는 무리하게 건너지 말고, 다음 보행 신호를 안전선 뒤에서 기다려야 해요."},
  {"id":2,"subject":"과학","question":"식물은 햇빛을 받아 잎에서 스스로 영양분을 만든다.","answer":"O","explanation":"식물은 잎 속의 엽록체에서 햇빛, 물, 이산화탄소를 이용해 광합성을 하여 양분을 만듭니다."},
  {"id":3,"subject":"수학","question":"직사각형의 네 각의 크기의 합은 180도이다.","answer":"X","explanation":"직사각형의 네 각은 모두 90도(직각)이므로, 90° × 4 = 360도입니다."},
  {"id":4,"subject":"사회","question":"소방서는 우리 고장의 안전을 지켜주는 공공기관이다.","answer":"O","explanation":"소방서, 경찰서, 주민센터, 보건소 등은 주민들의 생활과 안전을 돕기 위해 세워진 공공기관입니다."},
  {"id":5,"subject":"환경","question":"투명 페트병은 비닐 라벨을 떼지 않고 그대로 분리배출해야 한다.","answer":"X","explanation":"투명 페트병은 내용물을 비우고 라벨 비닐을 깨끗이 떼어낸 뒤, 압착하여 따로 배출해야 재활용이 가능합니다."},
  {"id":6,"subject":"국어","question":"'감기 빨리 낳으세요'와 '나으세요' 중 맞는 표현은 '나으세요'이다.","answer":"O","explanation":"병이나 상처가 치료되는 것은 '낫다(나으세요)'이며, 아기나 알을 몸 밖으로 내보내는 것은 '낳다'입니다."},
  {"id":7,"subject":"디지털","question":"온라인 게임 채팅창에 내 전화번호나 집 주소를 알려주어도 안전하다.","answer":"X","explanation":"이름, 전화번호, 집 주소, 학교 등 개인정보는 온라인상에서 낯선 사람에게 절대 공개하면 안 됩니다."},
  {"id":8,"subject":"상식","question":"대한민국 국기(태극기)의 네 모서리 괘는 '건·곤·감·리'이다.","answer":"O","explanation":"태극기의 네 모서리 괘는 하늘(건), 땅(곤), 달과 물(감), 해와 불(리)을 상징하는 '건·곤·감·리'입니다."}
];

let ws = null;
let students = {};
let currentQuizData = [];
let sessionStats = null;
let reconnectTimer = null;

function renderStudentEntry(roomCode) {
  const code = String(roomCode || '').trim();
  const url = code
    ? (window.ClassroomGameURL
      ? ClassroomGameURL('/student/?room=' + encodeURIComponent(code))
      : `${location.origin}/student/?room=${encodeURIComponent(code)}`)
    : '';
  const label = document.getElementById('student-url');
  const qr = document.getElementById('student-entry-qr');
  if (label) label.textContent = url || '룸 코드 발급 대기 중';
  if (!qr) return;
  qr.replaceChildren();
  if (url && typeof QRCode !== 'undefined') {
    new QRCode(qr, { text: url, width: 144, height: 144, correctLevel: QRCode.CorrectLevel.M });
  } else if (url) {
    qr.textContent = 'QR 코드를 불러오지 못했습니다. 학생 주소를 사용하세요.';
  }
}

function connect() {
  const host = (location.port === '8080') ? location.host : (location.hostname + ':8080');
  const wsUrl = `${location.protocol==='https:'?'wss:':'ws:'}//${host}/ws/teacher`;
  ws = new WebSocket(wsUrl);

  ws.onopen = () => {
    document.getElementById('dot-status').classList.add('online');
    document.getElementById('server-status-text').textContent = '서버 연결됨';
    ws.send(JSON.stringify({ type: 'teacher_init' }));
    if(reconnectTimer) { clearInterval(reconnectTimer); reconnectTimer = null; }
  };

  ws.onmessage = (e) => {
    const msg = JSON.parse(e.data);
    switch(msg.type) {
      case 'server_info':
        document.getElementById('room-code-display').textContent = msg.roomCode;
        renderStudentEntry(msg.roomCode);
        currentQuizData = msg.quizData || [...DEFAULT_QUIZ_DATA];
        buildRail();
        renderQuizList();
        break;
      case 'room_code_updated':
        document.getElementById('room-code-display').textContent = msg.roomCode;
        renderStudentEntry(msg.roomCode);
        break;
      case 'student_list':
        students = {};
        msg.students.forEach(s => students[s.id] = s);
        renderAll();
        break;
      case 'student_joined':
      case 'student_update':
        students[msg.id] = msg;
        renderAll();
        break;
      case 'student_left':
        delete students[msg.id];
        renderAll();
        break;
      case 'quiz_saved':
        document.getElementById('quiz-edit-modal').classList.remove('active');
        renderQuizList();
        break;
      case 'final_stats':
      case 'all_finished':
        sessionStats = msg.stats;
        showStats(msg.stats);
        break;
    }
  };

  ws.onclose = () => {
    document.getElementById('dot-status').classList.remove('online');
    document.getElementById('server-status-text').textContent = '연결 끊김 (재연결 중...)';
    if(!reconnectTimer) reconnectTimer = setInterval(connect, 2500);
  };
}

function buildRail() {
  const rail = document.getElementById('stage-rail');
  rail.innerHTML = '';
  for(let i=0; i<=9; i++) {
    const node = document.createElement('div');
    node.className = `stage-node ${i===9 ? 'exit' : ''}`;
    node.innerHTML = `
      <div class="stage-circle">${i===9 ? '탈출' : (i===0 ? '튜토' : i)}</div>
      <div id="avatars-${i}" class="student-avatars"></div>
    `;
    rail.appendChild(node);
  }
}

function renderRailAvatars() {
  for(let i=0; i<=9; i++) {
    const box = document.getElementById(`avatars-${i}`);
    if(box) box.innerHTML = '';
  }
  Object.values(students).forEach(s => {
    const stage = s.status === 'finished' ? 9 : (s.stage || 0);
    const box = document.getElementById(`avatars-${stage}`);
    if(box) {
      const tag = document.createElement('div');
      tag.className = 'student-tag';
      tag.textContent = s.name;
      box.appendChild(tag);
    }
  });
}

function renderStudentList() {
  const list = document.getElementById('student-list');
  list.innerHTML = '';
  Object.values(students).forEach(s => {
    const item = document.createElement('div');
    item.className = 'student-item';
    const init = s.name.charAt(0);
    const stageText = s.stage === 0 ? '튜토리얼' : `${s.stage}번 골목`;
    item.innerHTML = `
      <div class="student-avatar">${escapeHtml(init)}</div>
      <div class="student-info">
        <div class="student-name">${escapeHtml(s.name)}</div>
        <div class="student-meta">현재 ${escapeHtml(stageText)} | 시도: ${escapeHtml(s.attempts)}회</div>
      </div>
      <div class="student-status-badge ${escapeHtml(s.status)}">${s.status === 'finished' ? '탈출 성공' : '진행 중'}</div>
    `;
    list.appendChild(item);
  });
}

function renderCounters() {
  const total = Object.keys(students).length;
  const finished = Object.values(students).filter(s => s.status === 'finished').length;
  document.getElementById('cnt-total').textContent = total;
  document.getElementById('cnt-finished').textContent = finished;
  document.getElementById('cnt-playing').textContent = total - finished;
}

function renderAll() {
  renderRailAvatars();
  renderStudentList();
  renderCounters();
}

function renderQuizList() {
  const listView = document.getElementById('quiz-list-view');
  const editorList = document.getElementById('quiz-editor-list');
  listView.innerHTML = '';
  editorList.innerHTML = '';

  currentQuizData.forEach((q, idx) => {
    // List view
    const item = document.createElement('div');
    item.className = 'quiz-item';
    item.innerHTML = `
      <div class="quiz-item-header">
        <span class="quiz-subject">Q${idx+1}. ${escapeHtml(q.subject)}</span>
        <span class="quiz-answer">정답: ${escapeHtml(q.answer)}</span>
      </div>
      <div class="quiz-question">${escapeHtml(q.question)}</div>
      <div class="quiz-explanation">${escapeHtml(q.explanation)}</div>
    `;
    listView.appendChild(item);

    // Editor view
    const editCard = document.createElement('div');
    editCard.className = 'quiz-edit-card';
    editCard.innerHTML = `
      <div class="quiz-edit-row">
        <div><label>문제 번호/과목</label><input type="text" id="edit-subj-${idx}" value="${escapeHtml(q.subject)}"></div>
        <div><label>정답 (O 또는 X)</label>
          <select id="edit-ans-${idx}">
            <option value="O" ${q.answer==='O'?'selected':''}>O</option>
            <option value="X" ${q.answer==='X'?'selected':''}>X</option>
          </select>
        </div>
      </div>
      <label>질문</label><textarea id="edit-q-${idx}">${escapeHtml(q.question)}</textarea>
      <label>해설</label><textarea id="edit-exp-${idx}">${escapeHtml(q.explanation)}</textarea>
    `;
    editorList.appendChild(editCard);
  });
}

function collectQuizEdits() {
  const newQuiz = [];
  currentQuizData.forEach((_, idx) => {
    newQuiz.push({
      id: idx + 1,
      subject: document.getElementById(`edit-subj-${idx}`).value,
      question: document.getElementById(`edit-q-${idx}`).value,
      answer: document.getElementById(`edit-ans-${idx}`).value,
      explanation: document.getElementById(`edit-exp-${idx}`).value
    });
  });
  return newQuiz;
}

function showStats(stats) {
  const modal = document.getElementById('stats-modal');
  const rankView = document.getElementById('stats-ranking');
  const wrongView = document.getElementById('stats-wrong-bars');
  
  rankView.innerHTML = '';
  stats.ranking.forEach((r, idx) => {
    const medal = idx === 0 ? '🥇' : idx === 1 ? '🥈' : idx === 2 ? '🥉' : `${idx+1}위`;
    const timeStr = r.elapsedSec ? `${r.elapsedSec}초` : '-';
    const item = document.createElement('div');
    item.className = 'rank-item';
    item.innerHTML = `
      <div class="rank-medal">${medal}</div>
      <div class="rank-info">
        <div class="student-name">${escapeHtml(r.name)}</div>
        <div class="rank-meta">소요시간: ${escapeHtml(timeStr)} | 총 시도: ${escapeHtml(r.attempts)} | 상태: ${escapeHtml(r.status === 'finished'?'탈출':'진행중(Stage '+r.stage+')')}</div>
      </div>
    `;
    rankView.appendChild(item);
  });

  wrongView.innerHTML = '';
  const totalSt = stats.totalStudents || 1;
  Object.keys(stats.wrongByQuestion).forEach(qNum => {
    const count = stats.wrongByQuestion[qNum];
    const pct = Math.min(100, Math.round((count / totalSt) * 100));
    const row = document.createElement('div');
    row.className = 'wrong-bar-row';
    row.innerHTML = `
      <div class="wrong-label">Q${escapeHtml(qNum)}</div>
      <div class="wrong-bar-container"><div class="wrong-bar-fill" style="width:${pct}%"></div></div>
      <div class="wrong-count">${escapeHtml(count)}명</div>
    `;
    wrongView.appendChild(row);
  });

  modal.classList.add('active');
}

document.getElementById('btn-new-code').addEventListener('click', () => {
  if(confirm('새로운 룸 코드를 발급하시겠습니까? 기존 접속자는 유지됩니다.')) {
    ws.send(JSON.stringify({ type: 'new_room_code', code: '' }));
  }
});

document.getElementById('btn-end-session').addEventListener('click', () => {
  if(confirm('세션을 마감하면 학생들의 화면이 멈추고 결과를 집계합니다. 마감하시겠습니까?')) {
    ws.send(JSON.stringify({ type: 'end_session' }));
  }
});

document.getElementById('btn-open-quiz-edit').addEventListener('click', () => {
  document.getElementById('quiz-edit-modal').classList.add('active');
});

document.getElementById('btn-close-quiz-edit').addEventListener('click', () => {
  document.getElementById('quiz-edit-modal').classList.remove('active');
});

document.getElementById('btn-reset-quizzes').addEventListener('click', () => {
  if(confirm('모든 퀴즈를 기본값으로 되돌리시겠습니까?')) {
    currentQuizData = [...DEFAULT_QUIZ_DATA];
    renderQuizList();
  }
});

document.getElementById('btn-broadcast-quiz').addEventListener('click', () => {
  if(confirm('퀴즈를 저장하고 학생들에게 즉시 배포하시겠습니까?')) {
    const newData = collectQuizEdits();
    ws.send(JSON.stringify({ type: 'update_quiz', quizData: newData }));
  }
});

document.getElementById('btn-copy-url').addEventListener('click', () => {
  const url = document.getElementById('student-url').textContent;
  navigator.clipboard.writeText(url).then(() => alert('URL이 복사되었습니다.'));
});

document.getElementById('btn-close-stats').addEventListener('click', () => {
  document.getElementById('stats-modal').classList.remove('active');
});

document.getElementById('btn-download-stats').addEventListener('click', () => {
  if(!sessionStats) return;
  let txt = '=== 8번 골목 세션 결과 ===\n\n';
  txt += '[순위]\n';
  sessionStats.ranking.forEach((r, idx) => {
    const timeStr = r.elapsedSec ? `${r.elapsedSec}초` : '-';
    txt += `${idx+1}위: ${r.name} (상태: ${r.status}, 소요시간: ${timeStr}, 총 시도: ${r.attempts})\n`;
  });
  txt += '\n[자주 틀린 문제 (오답 횟수)]\n';
  Object.keys(sessionStats.wrongByQuestion).forEach(qNum => {
    txt += `Q${qNum}: ${sessionStats.wrongByQuestion[qNum]}회\n`;
  });
  const blob = new Blob([txt], { type: 'text/plain;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `8번골목_결과_${new Date().getTime()}.txt`;
  a.click();
  URL.revokeObjectURL(url);
});

connect();
