'use strict';
// Z7 test helper: serves the guardian portal files (cloud/site) from a throw-away local HTTP server and answers
// every /api/essay/guardian/* call with synthetic data. Nothing real is reachable; the server only listens on
// 127.0.0.1 and records each request so tests can assert what was (not) sent.
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');

const root = path.resolve(__dirname, '..');
const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8' };

const kst = days => new Date(Date.now() + 9 * 3600 * 1000 + days * 86400000).toISOString().slice(0, 10);

function syntheticState() {
  const month = kst(0).slice(0, 7);
  return {
    requests: [],
    notices: [
      { id: 'n1', kind: 'absent', kind_label: '결석', date: kst(1), time: null, note: '가족 행사', status: 'submitted', status_label: '보냄', revision: 1, created_at: new Date().toISOString(), can_cancel: true },
      { id: 'n2', kind: 'late', kind_label: '지각', date: kst(-1), time: '09:20', note: '', status: 'acknowledged', status_label: '선생님 확인', revision: 2, created_at: new Date().toISOString(), can_cancel: true },
      { id: 'n3', kind: 'early_leave', kind_label: '조퇴', date: kst(-3), time: '13:00', note: '', status: 'applied', status_label: '출결 반영됨', revision: 3, created_at: new Date().toISOString(), can_cancel: false },
      { id: 'n4', kind: 'absent', kind_label: '결석', date: kst(-5), time: null, note: '', status: 'cancelled', status_label: '취소함', revision: 2, created_at: new Date().toISOString(), can_cancel: false },
    ],
    attendanceByMonth: {
      [month]: [
        { date: `${month}-03`, status: 'absent', status_label: '결석' },
        { date: `${month}-04`, status: 'present', status_label: '출석' },
        { date: `${month}-10`, status: 'late', status_label: '지각' },
        { date: `${month}-11`, status: 'present', status_label: '출석' },
        { date: `${month}-12`, status: 'early_leave', status_label: '조퇴' },
        { date: `${month}-13`, status: 'present', status_label: '출석' },
      ],
    },
  };
}

function monthCounts(days) {
  const counts = { absent: 0, late: 0, early_leave: 0, present: 0 };
  days.forEach(item => { counts[item.status] += 1; });
  return counts;
}

function answer(state, name, method, query, body) {
  const link = { guardian: { id: 'g1', email: 'parent@example.test', name: '보호자' } };
  if (name === 'home') {
    return [200, {
      ...link,
      links: [
        { id: 'L1', student_name: '김하나', class_name: '3학년 1반', status: 'active', reports: [], wellbeing_summaries: [] },
        { id: 'L2', student_name: '김둘', class_name: '5학년 2반', status: 'pending', reports: [], wellbeing_summaries: [] },
      ],
    }];
  }
  if (name === 'inbox') {
    // one unread teacher message and eight notices waiting for a reply, so the nav badges and the scrolling pages have something to show
    const messages = [
      { id: 'm1', sender_role: 'teacher', body: '오늘 수업 시간에 발표를 아주 잘했어요. 집에서도 칭찬해 주세요.', created_at: new Date(Date.now() - 3600000).toISOString(), guardian_read_at: null },
    ];
    const notices = Array.from({ length: 8 }, (_, index) => ({
      id: 'c' + (index + 1), title: `${index + 1}번째 가정통신문: 현장체험학습 안내`, kind: index % 2 ? 'consent' : 'notice', version: 1,
      published_at: new Date(Date.now() - index * 86400000).toISOString(), read_at: index > 3 ? new Date().toISOString() : null, reply: null,
    }));
    return [200, { links: [{ id: 'L1', student_name: '김하나', class_name: '3학년 1반', status: 'active', messages, notices }], notice: '' }];
  }
  if (name === 'attendance') {
    const month = query.get('month') || kst(0).slice(0, 7);
    const days = state.attendanceByMonth[month] || [];
    return [200, { month, days, counts: monthCounts(days), disclaimer: '이 출결 기록은 교사가 직접 입력한 내부 참고 자료이며 학교의 공식 출결 기록이 아닙니다. 로그인·과제 제출·게임 참여 기록으로 출결을 자동 추정하지 않습니다.' }];
  }
  if (name === 'class-notes') {
    return [200, {
      announcements: [
        { id: 'a1', title: '내일 준비물 안내', body: '체육복과 물병을 챙겨 주세요.\n비가 오면 교실 수업으로 바뀝니다.', published_at: new Date(Date.now() - 86400000).toISOString() },
        { id: 'a2', title: '현장체험학습 일정', body: '다음 주 금요일입니다.', published_at: new Date(Date.now() - 4 * 86400000).toISOString() },
      ],
      tasks: [
        { id: 't1', title: '독서록 쓰기', description: '읽은 책 한 권의 줄거리를 세 줄로 적어 옵니다.', due_at: new Date(Date.now() + 2 * 86400000).toISOString(), student_state: '해야 함' },
        { id: 't2', title: '수학 익힘책 24쪽', description: '', due_at: new Date(Date.now() - 86400000).toISOString(), student_state: '완료' },
      ],
    }];
  }
  if (name === 'logout' && method === 'POST') return [200, { ok: true }];
  if (name === 'absence-notices') return [200, { notices: state.notices.slice() }];
  if (name === 'absence-notice' && method === 'POST') {
    const created = {
      id: 'n' + (state.notices.length + 1), kind: body.kind, kind_label: { absent: '결석', late: '지각', early_leave: '조퇴' }[body.kind],
      date: body.date, time: body.time || null, note: body.note || '', status: 'submitted', status_label: '보냄', revision: 1,
      created_at: new Date().toISOString(), can_cancel: true,
    };
    state.notices.unshift(created);
    return [200, { status: 'submitted', notice: created, message: '선생님께 알렸습니다. 선생님이 확인하면 상태가 바뀝니다.' }];
  }
  if (name === 'absence-notice-cancel' && method === 'POST') {
    const found = state.notices.find(item => item.id === body.id);
    if (!found) return [404, { error: '알림을 찾을 수 없습니다.', code: 'NOT_FOUND' }];
    Object.assign(found, { status: 'cancelled', status_label: '취소함', can_cancel: false, revision: found.revision + 1 });
    return [200, { status: 'cancelled', notice: found }];
  }
  return [404, { error: '요청한 화면을 찾을 수 없습니다.' }];
}

function start(state = syntheticState()) {
  const server = http.createServer((req, res) => {
    const url = new URL(req.url, 'http://127.0.0.1');
    const pathname = decodeURIComponent(url.pathname);
    if (pathname.startsWith('/api/')) {
      let raw = '';
      req.on('data', chunk => { raw += chunk; });
      req.on('end', () => {
        const body = raw ? JSON.parse(raw) : null;
        const name = pathname.replace('/api/essay/guardian/', '');
        state.requests.push({ method: req.method, name, query: url.search, body });
        // optional hook: a test may answer first; it returns [status, payload], or undefined to fall through to answer()
        const hooked = typeof state.answer === 'function' ? state.answer(name, req.method, url.searchParams, body) : undefined;
        const [status, payload] = hooked || answer(state, name, req.method, url.searchParams, body);
        res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8' });
        res.end(JSON.stringify(payload));
      });
      return;
    }
    let file = pathname === '/' ? '/guardian.html' : pathname;
    file = file.startsWith('/학생용_프로그램/') ? path.join(root, file) : path.join(root, 'cloud', 'site', file);
    if (!file.startsWith(root) || !fs.existsSync(file) || !fs.statSync(file).isFile()) { res.writeHead(404); res.end('not found'); return; }
    res.writeHead(200, { 'Content-Type': MIME[path.extname(file)] || 'application/octet-stream' });
    res.end(fs.readFileSync(file));
  });
  return new Promise(resolve => {
    server.listen(0, '127.0.0.1', () => resolve({
      base: `http://127.0.0.1:${server.address().port}`,
      state,
      close: () => new Promise(done => server.close(done)),
    }));
  });
}

module.exports = { start, syntheticState, kst };
