// Edu-Runner 3D 서버: REST(인증/맵/룸/QR) + Socket.io(실시간 룸/관제) + Prisma(DB)
const express = require('express');
const http = require('http');
const path = require('path');
const fs = require('fs');
const { fileURLToPath } = require('node:url');
const { DatabaseSync } = require('node:sqlite');
const crypto = require('crypto');
const { promisify } = require('util');
const QRCode = require('qrcode');
const { Server } = require('socket.io');
const { PrismaClient } = require('@prisma/client');
const security = require('../../서버/classroom_security');
const Rules = require('./public/js/game-rules');

const PORT = process.env.PORT || 3000;
let DATABASE_URL = process.env.DATABASE_URL;
let DATABASE_FILE;
if (process.env.CLASSROOM_GAME_DATA_DIR) {
  const dataDir = process.env.CLASSROOM_GAME_DATA_DIR;
  fs.mkdirSync(dataDir, { recursive: true });
  DATABASE_FILE = path.join(dataDir, 'edu-runner.sqlite');
  DATABASE_URL = `file:${DATABASE_FILE.replace(/\\/g, '/')}`;
} else if (DATABASE_URL && DATABASE_URL.startsWith('file:')) {
  DATABASE_FILE = fileURLToPath(new URL(DATABASE_URL));
} else {
  const dataDir = path.join(__dirname, 'data');
  fs.mkdirSync(dataDir, { recursive: true });
  DATABASE_FILE = path.join(dataDir, 'edu-runner.sqlite');
  DATABASE_URL = `file:${DATABASE_FILE.replace(/\\/g, '/')}`;
}
fs.mkdirSync(path.dirname(DATABASE_FILE), { recursive: true });
process.env.DATABASE_URL = DATABASE_URL;
const ROOM_TTL_MS = 3 * 60 * 60 * 1000; // 룸 TTL 3시간
const SESSION_TTL_MS = 14 * 24 * 60 * 60 * 1000; // 로그인 유지 14일
const COOKIE = 'er_session';
const scrypt = promisify(crypto.scrypt);

process.on('uncaughtException', err => console.error('[UncaughtException]', err));
process.on('unhandledRejection', reason => console.error('[UnhandledRejection]', reason));

const prisma = new PrismaClient();
const app = express();
const server = http.createServer(app);
const io = new Server(server);

app.use(express.json({ limit: '2mb' }));
if(process.env.THINKGROW_CLOUD_RUNTIME==='1')app.use((req,res,next)=>{
  if(!security.gameAccess(req,res))return;
  if(/^\/api\/auth\/(register|login|logout)\/?$/.test(req.path))return res.status(403).json({error:'통합 학급 계정을 사용해 주세요.'});
  next();
});
// React 빌드 결과(dist, public 내용 포함)가 있으면 그것을, 없으면 public을 서빙 (개발 시엔 `npm run dev`)
const BUILT_DIR = path.join(__dirname, 'frontend_build');
const LEGACY_DIST_DIR = path.join(__dirname, 'dist');
const STATIC_DIR = fs.existsSync(path.join(BUILT_DIR, 'index.html')) ? BUILT_DIR
  : fs.existsSync(path.join(LEGACY_DIST_DIR, 'index.html')) ? LEGACY_DIST_DIR : path.join(__dirname, 'public');
app.use(express.static(STATIC_DIR));
app.use('/vendor/three', express.static(path.join(__dirname, 'node_modules/three/build')));

app.get('/api/health', (req, res) => {
  if (!security.gameAccess(req, res)) return;
  res.json(security.healthIdentity());
});

// Common results export (plan 3.2): only the teacher-PC runtime may read it.
// One row per student per open room, newest room first.
app.get('/api/results', (req, res) => {
  security.sendResults(req, res, () => {
    const list = [...rooms.values()].sort((a, b) => b.createdAt - a.createdAt).map(roomSnapshot);
    const rows = [];
    list.forEach(r => r.students.forEach(s => rows.push({
      id: s.studentId, room: r.roomCode, map: r.title, name: s.nickname, correct: s.correct, total: r.total,
      score: s.score, lives: s.lives, finished: s.finished, eliminated: s.eliminated, endReason: s.endReason || null,
      connected: s.connected,
    })));
    return {
      title: '에듀 러너 3D',
      summary: { rooms: list.length, students: rows.length,
        roomStates: Object.fromEntries(list.map(r => [r.roomCode, r.status])) },
      columns: [
        { key: 'room', label: '방' }, { key: 'map', label: '맵' }, { key: 'name', label: '닉네임' },
        { key: 'correct', label: '맞힌 수' }, { key: 'total', label: '문제 수' }, { key: 'score', label: '점수' },
        { key: 'finished', label: '완주' }, { key: 'endReason', label: '종료 사유' },
      ],
      rows,
      detail: { weakQuestions: Object.fromEntries(list.map(r => [r.roomCode, r.weak])) },
    };
  });
});

io.engine.use((req, res, next) => {
  if (!security.gameAccess(req, res)) return;
  next();
});

const uid = () => crypto.randomUUID();
const sha256 = s => crypto.createHash('sha256').update(s).digest('hex');
const log = e => console.error(e);

/* ---------------- 인증 (이메일 + 비밀번호, 해시는 DB 저장, 세션 쿠키) ---------------- */
async function hashPassword(pw) {
  const salt = crypto.randomBytes(16);
  const h = await scrypt(pw, salt, 64);
  return `scrypt$${salt.toString('hex')}$${h.toString('hex')}`;
}
async function verifyPassword(pw, stored) {
  const [, s, h] = String(stored).split('$');
  if (!s || !h) return false;
  const calc = await scrypt(pw, Buffer.from(s, 'hex'), 64);
  return crypto.timingSafeEqual(calc, Buffer.from(h, 'hex'));
}
function readCookie(req, name) {
  const m = (req.headers.cookie || '').split(';').map(c => c.trim()).find(c => c.startsWith(name + '='));
  return m ? decodeURIComponent(m.slice(name.length + 1)) : null;
}
function setSessionCookie(res, token, maxAgeMs) {
  const secure = process.env.NODE_ENV === 'production' ? '; Secure' : '';
  res.setHeader('Set-Cookie', `${COOKIE}=${token}; HttpOnly; SameSite=Lax; Path=/; Max-Age=${Math.floor(maxAgeMs / 1000)}${secure}`);
}
async function startSession(res, teacherId) {
  const token = crypto.randomBytes(32).toString('hex');
  await prisma.session.create({ data: { tokenHash: sha256(token), teacherId, expiresAt: new Date(Date.now() + SESSION_TTL_MS) } });
  setSessionCookie(res, token, SESSION_TTL_MS);
}
const publicTeacher = t => ({ id: t.id, email: t.email, displayName: t.displayName, schoolName: t.schoolName });

// 모든 /api 요청에서 쿠키로 교사 식별 (없으면 req.teacher = null)
app.use('/api', async (req, _res, next) => {
  if (!security.gameAccess(req, _res)) return;
  req.teacher = null;
  if(process.env.THINKGROW_CLOUD_RUNTIME==='1'){
    const actor=security.proxyIdentity(req);
    if(actor?.role==='teacher'){
      req.teacher=await prisma.teacher.upsert({where:{id:actor.actor_id},
        create:{id:actor.actor_id,email:actor.actor_id+'@thinkgrow.invalid',displayName:actor.display_name,passwordHash:'central-auth-only'},
        update:{displayName:actor.display_name}});
    }
    return next();
  }
  const token = readCookie(req, COOKIE);
  if (token) {
    const s = await prisma.session.findUnique({ where: { tokenHash: sha256(token) }, include: { teacher: true } });
    if (s && s.expiresAt > new Date()) req.teacher = s.teacher;
  }
  next();
});
const requireAuth = (req, res, next) => (req.teacher ? next() : res.status(401).json({ error: '로그인이 필요합니다.' }));

// 로그인 무차별 대입 방지 (IP+이메일당 10분 5회)
const attempts = new Map();
function throttled(key) {
  const a = attempts.get(key);
  return a && a.n >= 5 && a.until > Date.now();
}
function noteFail(key) {
  const a = attempts.get(key);
  attempts.set(key, a && a.until > Date.now() ? { n: a.n + 1, until: a.until } : { n: 1, until: Date.now() + 10 * 60 * 1000 });
}

app.post('/api/auth/register', async (req, res) => {
  const email = String(req.body.email || '').trim().toLowerCase();
  const password = String(req.body.password || '');
  const displayName = String(req.body.displayName || '').trim().slice(0, 20);
  const schoolName = String(req.body.schoolName || '').trim().slice(0, 40) || null;
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) return res.status(400).json({ error: '올바른 이메일을 입력하세요.' });
  if (password.length < 8) return res.status(400).json({ error: '비밀번호는 8자 이상이어야 합니다.' });
  if (!displayName) return res.status(400).json({ error: '표시 이름을 입력하세요.' });
  if (await prisma.teacher.findUnique({ where: { email } })) return res.status(409).json({ error: '이미 가입된 이메일입니다.' });
  const t = await prisma.teacher.create({ data: { email, displayName, schoolName, passwordHash: await hashPassword(password) } });
  await startSession(res, t.id);
  res.json(publicTeacher(t));
});

app.post('/api/auth/login', async (req, res) => {
  const email = String(req.body.email || '').trim().toLowerCase();
  const key = `${req.ip}|${email}`;
  if (throttled(key)) return res.status(429).json({ error: '시도 횟수가 많습니다. 10분 후 다시 시도하세요.' });
  const t = await prisma.teacher.findUnique({ where: { email } });
  // 계정 존재 여부와 무관하게 동일한 비용/메시지로 응답
  const ok = t ? await verifyPassword(String(req.body.password || ''), t.passwordHash) : (await scrypt('x', 'x', 64), false);
  if (!ok) { noteFail(key); return res.status(401).json({ error: '이메일 또는 비밀번호가 올바르지 않습니다.' }); }
  attempts.delete(key);
  await startSession(res, t.id);
  res.json(publicTeacher(t));
});

app.post('/api/auth/logout', async (req, res) => {
  const token = readCookie(req, COOKIE);
  if (token) await prisma.session.deleteMany({ where: { tokenHash: sha256(token) } });
  setSessionCookie(res, '', 0);
  res.json({ ok: true });
});

app.get('/api/auth/me', (req, res) => (req.teacher ? res.json(publicTeacher(req.teacher)) : res.status(401).json({ error: '로그인이 필요합니다.' })));

/* ---------------- 맵 ---------------- */
const SUBJECTS = ['국어', '수학', '사회', '과학', '영어', '음악', '미술', '체육', '기타'];
const GRADES = ['초등 1~2학년', '초등 3~4학년', '초등 5~6학년', '전학년']; // elementary only
const LICENSES = ['CC-BY', 'CC-BY-NC', 'CC-BY-NC-SA'];

const toApi = (m, tid) => ({
  id: m.id, shareSlug: m.shareSlug, title: m.title, description: m.description || '', gradeLevel: m.gradeLevel, subject: m.subject,
  tags: m.tags, license: m.license, allowFork: m.allowFork, isPublic: m.isPublic, rules: m.rules, questions: m.questions,
  forkedFromId: m.forkedFromId, playCount: m.playCount, forkCount: m.forkCount, createdAt: m.createdAt.toISOString(),
  authorName: (m.author && m.author.displayName) || '에듀런 팀', mine: !!tid && m.authorId === tid,
});
const withAuthor = { include: { author: { select: { displayName: true } } } };

function sanitizeMap(b) {
  const rules = b.rules || {};
  const questions = (Array.isArray(b.questions) ? b.questions : []).map((x, i) => ({
    id: x.id || uid(), order: i + 1,
    statement: String(x.statement || '').slice(0, 200),
    correctAnswer: x.correctAnswer === 'X' ? 'X' : 'O',
    explanation: String(x.explanation || '').slice(0, 200),
  })).filter(x => x.statement.trim());
  return {
    title: String(b.title || '제목 없는 퀴즈').slice(0, 60),
    description: String(b.description || '').slice(0, 300),
    gradeLevel: GRADES.includes(b.gradeLevel) ? b.gradeLevel : '전학년',
    subject: SUBJECTS.includes(b.subject) ? b.subject : '기타',
    tags: Array.isArray(b.tags) ? b.tags.map(String).slice(0, 8) : [],
    license: LICENSES.includes(b.license) ? b.license : 'CC-BY-NC',
    allowFork: b.allowFork !== false,
    isPublic: !!b.isPublic,
    rules: {
      timeLimit: Math.min(15, Math.max(5, +rules.timeLimit || 7)),
      speed: ['SLOW', 'NORMAL', 'FAST'].includes(rules.speed) ? rules.speed : 'NORMAL',
      maxLives: Math.min(5, Math.max(0, rules.maxLives === 0 ? 0 : +rules.maxLives || 3)), // 0 = 무제한
      theme: ['DESERT', 'FOREST', 'SPACE'].includes(rules.theme) ? rules.theme : 'DESERT',
      shuffle: !!rules.shuffle,
    },
    questions,
  };
}
const cleanSlug = s => String(s || '').toUpperCase().replace(/[^A-Z0-9-]/g, '').slice(0, 24);
async function uniqueSlug(want) {
  const s = cleanSlug(want) || 'MAP-' + crypto.randomBytes(3).toString('hex').toUpperCase();
  let out = s, n = 2;
  while (await prisma.sharedMap.findUnique({ where: { shareSlug: out } })) out = `${s}-${n++}`;
  return out;
}

app.get('/api/meta', (_req, res) => res.json({ SUBJECTS, GRADES, LICENSES }));

app.get('/api/maps', async (req, res) => {
  const tid = req.teacher && req.teacher.id;
  const { q: query, grade, subject, sort, mine } = req.query;
  if (mine === '1' && !tid) return res.status(401).json({ error: '로그인이 필요합니다.' });
  let list = await prisma.sharedMap.findMany({ where: mine === '1' ? { authorId: tid } : { isPublic: true }, ...withAuthor });
  const toArr = v => (v ? String(v).split(',').filter(Boolean) : []);
  const grades = toArr(grade), subjects = toArr(subject);
  if (grades.length) list = list.filter(m => grades.includes(m.gradeLevel) || m.gradeLevel === '전학년');
  if (subjects.length) list = list.filter(m => subjects.includes(m.subject));
  if (query) {
    const k = String(query).toLowerCase();
    list = list.filter(m => [m.title, m.description, m.shareSlug, ...m.tags].join(' ').toLowerCase().includes(k));
  }
  list.sort((a, b) => sort === 'latest' ? b.createdAt - a.createdAt : (b.playCount + b.forkCount * 3) - (a.playCount + a.forkCount * 3));
  res.json(list.map(m => toApi(m, tid)));
});

app.get('/api/maps/:idOrSlug', async (req, res) => {
  const key = req.params.idOrSlug, tid = req.teacher && req.teacher.id;
  const m = await prisma.sharedMap.findFirst({ where: { OR: [{ id: key }, { shareSlug: key.toUpperCase() }] }, ...withAuthor });
  if (!m || (!m.isPublic && m.authorId !== tid)) return res.status(404).json({ error: '맵을 찾을 수 없습니다.' });
  res.json(toApi(m, tid));
});

app.post('/api/maps', requireAuth, async (req, res) => {
  const c = sanitizeMap(req.body);
  if (!c.questions.length) return res.status(400).json({ error: '문항을 1개 이상 입력하세요.' });
  if (c.isPublic && !req.body.pledge) return res.status(400).json({ error: '저작권 서약에 동의해야 공개할 수 있습니다.' });
  const m = await prisma.sharedMap.create({ data: { ...c, authorId: req.teacher.id, shareSlug: await uniqueSlug(req.body.shareSlug) }, ...withAuthor });
  res.json(toApi(m, req.teacher.id));
});

app.put('/api/maps/:id', requireAuth, async (req, res) => {
  const m = await prisma.sharedMap.findUnique({ where: { id: req.params.id } });
  if (!m || m.authorId !== req.teacher.id) return res.status(403).json({ error: '수정 권한이 없습니다.' });
  const c = sanitizeMap(req.body);
  if (!c.questions.length) return res.status(400).json({ error: '문항을 1개 이상 입력하세요.' });
  if (c.isPublic && !m.isPublic && !req.body.pledge) return res.status(400).json({ error: '저작권 서약에 동의해야 공개할 수 있습니다.' });
  const data = { ...c };
  const want = cleanSlug(req.body.shareSlug);
  if (want && want !== m.shareSlug && !(await prisma.sharedMap.findUnique({ where: { shareSlug: want } }))) data.shareSlug = want;
  const u = await prisma.sharedMap.update({ where: { id: m.id }, data, ...withAuthor });
  res.json(toApi(u, req.teacher.id));
});

app.delete('/api/maps/:id', requireAuth, async (req, res) => {
  const m = await prisma.sharedMap.findUnique({ where: { id: req.params.id } });
  if (!m || m.authorId !== req.teacher.id) return res.status(403).json({ error: '삭제 권한이 없습니다.' });
  await prisma.sharedMap.delete({ where: { id: m.id } });
  res.json({ ok: true });
});

app.post('/api/maps/:id/fork', requireAuth, async (req, res) => {
  const tid = req.teacher.id;
  const src = await prisma.sharedMap.findUnique({ where: { id: req.params.id } });
  if (!src || (!src.isPublic && src.authorId !== tid)) return res.status(404).json({ error: '맵을 찾을 수 없습니다.' });
  if (!src.allowFork && src.authorId !== tid) return res.status(403).json({ error: '복제가 허용되지 않은 맵입니다.' });
  const [copy] = await prisma.$transaction([
    prisma.sharedMap.create({
      data: {
        authorId: tid, title: src.title + ' (복사본)', description: src.description, gradeLevel: src.gradeLevel, subject: src.subject, tags: src.tags,
        license: src.license, allowFork: src.allowFork, rules: src.rules, isPublic: false, forkedFromId: src.id,
        shareSlug: await uniqueSlug(src.shareSlug + '-COPY'),
        questions: src.questions.map(x => ({ ...x, id: uid() })),
      }, ...withAuthor,
    }),
    prisma.sharedMap.update({ where: { id: src.id }, data: { forkCount: { increment: 1 } } }),
  ]);
  res.json(toApi(copy, tid));
});

/* ---------------- QR (SVG) ---------------- */
app.get('/api/qr.svg', async (req, res) => {
  try {
    const svg = await QRCode.toString(String(req.query.text || ''), { type: 'svg', margin: 1, color: { dark: '#111111', light: '#ffffff' } });
    res.type('image/svg+xml').send(svg);
  } catch { res.status(400).end(); }
});

/* ---------------- 룸 (실시간 상태는 메모리, 세션 기록은 DB) ---------------- */
const rooms = new Map();
const CODE_CHARS = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
function newCode() {
  let c;
  do { c = Array.from({ length: 6 }, () => CODE_CHARS[crypto.randomInt(CODE_CHARS.length)]).join(''); } while (rooms.has(c));
  return c;
}
const BAD = ['시발', '씨발', '병신', '개새끼', '좆', '지랄', 'fuck', 'shit'];
function cleanNick(raw) {
  let n = String(raw || '').replace(/[<>&"'`]/g, '').trim().slice(0, 10);
  BAD.forEach(w => { n = n.replace(new RegExp(w, 'gi'), '*'.repeat(w.length)); });
  return n || '익명';
}
function roomSnapshot(r) {
  const players = [...r.players.values()];
  const total = r.map.questions.length;
  const stats = r.map.questions.map((qq, i) => {
    let correct = 0, answered = 0;
    players.forEach(p => { const a = p.answers[i]; if (a) { answered++; if (a.isCorrect) correct++; } });
    return { index: i, statement: qq.statement, answered, correct, rate: answered ? Math.round((correct / answered) * 100) : null };
  });
  const count = { waiting: 0, racing: 0, finished: 0, eliminated: 0, stopped: 0 };
  players.forEach(p => {
    if (p.eliminated) count.eliminated++;
    else if (p.finished) count.finished++;
    else if (r.status === 'FINISHED') count.stopped++;
    else if (r.status === 'RUNNING') count.racing++;
    else count.waiting++;
  });
  return {
    roomCode: r.code, status: r.status, title: r.map.title, total,
    studentCount: players.length, count, stats,
    weak: stats.filter(s => s.answered >= 1 && s.rate < 60).map(s => s.index),
    students: players.map(p => ({ studentId: p.id, nickname: p.nickname, connected: p.connected, qIndex: p.qIndex, lives: p.lives, score: p.score, finished: p.finished, eliminated: p.eliminated, endReason: p.endReason, correct: p.answers.filter(a => a && a.isCorrect).length })),
  };
}
function pushHost(r) { io.to(`host:${r.code}`).emit('dashboard:update', roomSnapshot(r)); }
function pushRoster(r) {
  const s = roomSnapshot(r);
  io.to(`host:${r.code}`).emit('room:roster_update', { studentCount: s.studentCount, students: s.students });
  pushHost(r);
}
function startPayload(r) { return { title: r.map.title, rules: r.map.rules, questions: r.map.questions, course: r.course }; }
const setStatus = (r, status) => { r.status = status; prisma.gameSession.update({ where: { roomCode: r.code }, data: { status } }).catch(log); };
function endRoom(r) {
  setStatus(r, 'FINISHED');
  for (const p of r.players.values()) if (!p.endReason) p.endReason = 'stopped';
}

app.post('/api/rooms', requireAuth, async (req, res) => {
  const m = await prisma.sharedMap.findUnique({ where: { id: String(req.body.mapId || '') }, ...withAuthor });
  if (!m || (!m.isPublic && m.authorId !== req.teacher.id)) return res.status(404).json({ error: '맵을 찾을 수 없습니다.' });
  const code = newCode();
  const map = toApi(m, req.teacher.id);
  if (map.rules.shuffle) map.questions.sort(() => Math.random() - 0.5);
  const hostToken = uid();
  await prisma.$transaction([
    prisma.gameSession.create({ data: { roomCode: code, mapId: m.id, teacherId: req.teacher.id, status: 'WAITING' } }),
    prisma.sharedMap.update({ where: { id: m.id }, data: { playCount: { increment: 1 } } }),
  ]);
  rooms.set(code, { code, mapId: m.id, teacherId: req.teacher.id, hostToken, map, course: Rules.createCourse(map), status: 'WAITING', players: new Map(), createdAt: Date.now() });
  res.json({ roomCode: code, hostToken });
});

// Only the authenticated owner can recover host credentials and classroom results.
app.get('/api/rooms', requireAuth, (req, res) => {
  res.json([...rooms.values()].filter(r => r.teacherId === req.teacher.id)
    .sort((a, b) => b.createdAt - a.createdAt)
    .map(r => ({ roomCode: r.code, hostToken: r.hostToken, title: r.map.title, status: r.status })));
});

app.get('/api/rooms/:code', (req, res) => {
  const r = rooms.get(req.params.code.toUpperCase());
  if (!r) return res.status(404).json({ error: '존재하지 않는 방 코드입니다.' });
  res.json({ roomCode: r.code, title: r.map.title, status: r.status });
});

setInterval(() => {
  const now = Date.now();
  for (const [c, r] of rooms) if (now - r.createdAt > ROOM_TTL_MS) {
    endRoom(r);
    rooms.delete(c); io.to(`host:${c}`).to(`room:${c}`).emit('room:closed');
  }
  prisma.session.deleteMany({ where: { expiresAt: { lt: new Date() } } }).catch(log); // 만료 세션 정리
}, 60 * 1000);

io.on('connection', socket => {
  // The gateway revalidates the central session for the lifetime of the socket.
  // The per-upgrade signature itself intentionally expires after 20 seconds.
  const centralActor=process.env.THINKGROW_CLOUD_RUNTIME==='1'?security.proxyIdentity(socket.request):null;
  const onObject = (name, handler) => socket.on(name, (data, callback) => {
    const ack = typeof callback === 'function' ? callback : () => {};
    if (!data || typeof data !== 'object' || Array.isArray(data)) return ack({ error: '요청 형식이 올바르지 않습니다.' });
    handler(data, ack);
  });
  // 교사(호스트) 입장
  onObject('host:join', ({ roomCode, hostToken }, ack) => {
    const r = rooms.get(String(roomCode || '').toUpperCase());
    if(process.env.THINKGROW_CLOUD_RUNTIME==='1'){
      const actor=centralActor;
      if(actor?.role!=='teacher'||r?.teacherId!==actor.actor_id)return ack({error:'교사 권한이 필요합니다.'});
    }
    if (!r || r.hostToken !== hostToken) return ack({ error: '방을 찾을 수 없습니다.' });
    socket.join(`host:${r.code}`);
    ack({ ok: true, snapshot: roomSnapshot(r) });
  });

  // Student identities require a private reconnect token, not a public roster ID.
  onObject('room:join', ({ roomCode, nickname, studentId, reconnectToken }, ack) => {
    const code = String(roomCode || '').toUpperCase().trim();
    const r = rooms.get(code);
    if (!r) return ack({ error: '존재하지 않는 방 코드입니다.' });
    const central=centralActor;
    if(process.env.THINKGROW_CLOUD_RUNTIME==='1'&&central?.role!=='student')return ack({error:'학생 권한이 필요합니다.'});
    if(central){studentId=r.players.has(central.actor_id)?central.actor_id:null;nickname=central.display_name;}
    let p = studentId && r.players.get(studentId);
    if (p) {
      if (!central&&(!reconnectToken || p.reconnectToken !== reconnectToken)) return ack({ error: '재접속 인증에 실패했습니다.' });
      p.connected = true; p.socketId = socket.id;
    }
    else {
      if (studentId) return ack({ error: '이전 학생 기록을 찾을 수 없습니다. 처음 화면에서 다시 입장하세요.' });
      if (r.status === 'FINISHED') return ack({ error: '이미 종료된 방입니다.' });
      let nick = cleanNick(nickname), n = 0, base = nick;
      const names = new Set([...r.players.values()].map(x => x.nickname));
      while (names.has(nick)) nick = `${base}(${++n})`;
      p = { ...Rules.createProgress(r.map.rules), id: central?.actor_id||uid(), reconnectToken: crypto.randomBytes(32).toString('hex'), nickname: nick, socketId: socket.id, connected: true,
        startedAt: r.status === 'RUNNING' ? Date.now() + Rules.COUNTDOWN_MS : null };
      r.players.set(p.id, p);
    }
    socket.data = { code, studentId: p.id };
    socket.join(`room:${code}`);
    ack({ ok: true, studentId: p.id, reconnectToken: p.reconnectToken, nickname: p.nickname, status: r.status, game: startPayload(r), progress: Rules.snapshot(p) });
    pushRoster(r);
  });

  // 교사: 레이스 시작/종료
  onObject('game:start_signal', ({ roomCode, hostToken }, ack) => {
    const r = rooms.get(String(roomCode || '').toUpperCase());
    if(process.env.THINKGROW_CLOUD_RUNTIME==='1'){
      const actor=centralActor;
      if(actor?.role!=='teacher'||r?.teacherId!==actor.actor_id)return ack({error:'교사 권한이 필요합니다.'});
    }
    if (!r || r.hostToken !== hostToken) return ack({ error: '권한 없음' });
    if (r.status !== 'WAITING') return ack({ error: '이미 시작했거나 종료된 방입니다.' });
    if (!r.players.size) return ack({ error: '접속한 학생이 없습니다.' });
    setStatus(r, 'RUNNING');
    for (const p of r.players.values()) p.startedAt = Date.now() + Rules.COUNTDOWN_MS;
    io.to(`room:${r.code}`).emit('game:started', startPayload(r));
    pushHost(r); ack({ ok: true });
  });
  onObject('game:end', ({ roomCode, hostToken }, ack) => {
    const r = rooms.get(String(roomCode || '').toUpperCase());
    if(process.env.THINKGROW_CLOUD_RUNTIME==='1'){
      const actor=centralActor;
      if(actor?.role!=='teacher'||r?.teacherId!==actor.actor_id)return ack({error:'교사 권한이 필요합니다.'});
    }
    if (!r || r.hostToken !== hostToken) return ack({ error: '권한 없음' });
    if (r.status === 'FINISHED') return ack({ ok: true });
    endRoom(r);
    for (const p of r.players.values()) io.to(p.socketId).emit('game:ended', { progress: Rules.snapshot(p) });
    pushHost(r); ack({ ok: true });
  });

  // Ignore all client score/life/correctness claims; derive them from validated actions.
  const playerEvent = kind => (event = {}, ack = () => {}) => {
    const r = rooms.get(socket.data.code);
    const p = r && r.players.get(socket.data.studentId);
    if (!p || p.socketId !== socket.id || (event.roomCode && event.roomCode !== r.code) || (event.studentId && event.studentId !== p.id)) return ack({ error: '학생 인증이 필요합니다.' });
    if (r.status !== 'RUNNING') return ack({ error: '진행 중인 수업이 아닙니다.' });
    if (kind === 'finish' && p.eliminated) return ack({ ok: true, progress: Rules.snapshot(p) });
    const error = Rules.applyEvent(r.map, r.course, p, kind, event);
    if (error) return ack({ error, progress: Rules.snapshot(p) });
    pushHost(r);
    ack({ ok: true, progress: Rules.snapshot(p) });
  };
  onObject('player:passed_gate', playerEvent('gate'));
  onObject('player:interaction', playerEvent('interaction'));
  onObject('player:finished', playerEvent('finish'));

  socket.on('disconnect', () => {
    const { code, studentId } = socket.data || {};
    const r = code && rooms.get(code);
    const p = r && r.players.get(studentId);
    if (p && p.socketId === socket.id) { p.connected = false; pushRoster(r); }
  });
});

// 처리되지 않은 오류는 JSON으로 응답 (Express 5는 async 오류를 여기로 전달)
app.use((err, _req, res, _next) => { log(err); res.status(500).json({ error: '서버 오류가 발생했습니다.' }); });

function ensureDatabaseSchema() {
  const db = new DatabaseSync(DATABASE_FILE);
  try {
    db.exec(`CREATE TABLE IF NOT EXISTS "_prisma_migrations" (
      "id" VARCHAR(36) NOT NULL PRIMARY KEY,
      "checksum" VARCHAR(64) NOT NULL,
      "finished_at" DATETIME,
      "migration_name" VARCHAR(255) NOT NULL,
      "logs" TEXT,
      "rolled_back_at" DATETIME,
      "started_at" DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      "applied_steps_count" INTEGER UNSIGNED NOT NULL DEFAULT 0
    )`);
    const migrationsDir = path.join(__dirname, 'prisma', 'migrations');
    const migrationNames = fs.readdirSync(migrationsDir, { withFileTypes: true })
      .filter(entry => entry.isDirectory()).map(entry => entry.name).sort();
    if (!migrationNames.length) throw new Error('게임 DB 마이그레이션 파일이 없습니다.');
    const applied = db.prepare('SELECT checksum FROM "_prisma_migrations" WHERE migration_name=? AND rolled_back_at IS NULL');
    const existingTables = db.prepare("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name <> '_prisma_migrations'").all();
    if (existingTables.length && migrationNames.every(name => !applied.get(name))) {
      throw new Error('마이그레이션 기록이 없는 기존 게임 DB는 자동 변경하지 않습니다.');
    }
    const insert = db.prepare(`INSERT INTO "_prisma_migrations"
      (id, checksum, finished_at, migration_name, started_at, applied_steps_count)
      VALUES (?, ?, CURRENT_TIMESTAMP, ?, CURRENT_TIMESTAMP, 1)`);
    for (const name of migrationNames) {
      const migrationFile = path.join(migrationsDir, name, 'migration.sql');
      const sql = fs.readFileSync(migrationFile, 'utf8');
      const checksum = crypto.createHash('sha256').update(sql).digest('hex');
      const record = applied.get(name);
      if (record) {
        if (record.checksum !== checksum) throw new Error(`적용된 DB 마이그레이션의 체크섬이 다릅니다: ${name}`);
        continue;
      }
      db.exec('BEGIN IMMEDIATE');
      try {
        db.exec(sql);
        insert.run(crypto.randomUUID(), checksum, name);
        db.exec('COMMIT');
      } catch (error) {
        db.exec('ROLLBACK');
        throw error;
      }
    }
  } finally {
    db.close();
  }
}

/* ---------------- 시작: 신규 DB만 초기화한 뒤 빈 DB에 샘플 맵 시드 ---------------- */
const q = (order, statement, correctAnswer, explanation) => ({ id: uid(), order, statement, correctAnswer, explanation });
async function seed() {
  if (await prisma.sharedMap.count()) return;
  const base = { authorId: null, tags: [], license: 'CC-BY', allowFork: true, isPublic: true };
  await prisma.sharedMap.create({ data: { ...base, shareSlug: 'SCI4-EARTH', title: '지구와 달 탐험', description: '초등 4학년 과학 형성평가 샘플', gradeLevel: '초등 3~4학년', subject: '과학', tags: ['지구', '달'],
    rules: { timeLimit: 7, speed: 'NORMAL', maxLives: 3, theme: 'DESERT', shuffle: false },
    questions: [
      q(1, '지구는 태양 주위를 돈다.', 'O', '지구는 태양 주위를 1년에 한 바퀴 공전합니다.'),
      q(2, '달은 스스로 빛을 낸다.', 'X', '달은 태양빛을 반사하여 빛나 보입니다.'),
      q(3, '낮과 밤은 지구의 자전 때문에 생긴다.', 'O', '지구가 하루에 한 바퀴 자전하여 낮과 밤이 생깁니다.'),
      q(4, '지구에서 가장 큰 바다는 대서양이다.', 'X', '가장 큰 바다는 태평양입니다.'),
      q(5, '물은 100℃에서 끓는다. (1기압)', 'O', '1기압에서 물의 끓는점은 100℃입니다.'),
    ] } });
  await prisma.sharedMap.create({ data: { ...base, shareSlug: 'MATH2-ODD', title: '홀수와 짝수 챌린지', description: '초등 2학년 수학', gradeLevel: '초등 1~2학년', subject: '수학', tags: ['수와 연산'],
    rules: { timeLimit: 8, speed: 'SLOW', maxLives: 5, theme: 'FOREST', shuffle: true },
    questions: [
      q(1, '7은 홀수이다.', 'O', '2로 나누어 나머지가 1이면 홀수입니다.'),
      q(2, '10은 홀수이다.', 'X', '10은 2로 나누어떨어지는 짝수입니다.'),
      q(3, '홀수 + 홀수 = 짝수', 'O', '3+5=8처럼 항상 짝수가 됩니다.'),
      q(4, '0은 짝수가 아니다.', 'X', '0은 2로 나누어떨어지므로 짝수입니다.'),
    ] } });
}
ensureDatabaseSchema();
if(process.env.THINKGROW_CLOUD_RUNTIME==='1')require('../../cloud/engine_state').attach(
  () => {
    // VACUUM INTO is a consistent SQLite snapshot, including outstanding WAL data.
    const target=path.join(path.dirname(DATABASE_FILE),'snapshot-'+crypto.randomUUID()+'.sqlite');
    const db=new DatabaseSync(DATABASE_FILE);
    try{
      db.exec("VACUUM INTO '"+target.replace(/'/g,"''")+"'");
      const raw=fs.readFileSync(target);if(raw.length>8*1024*1024)throw Error('Snapshot capacity exceeded');
      return {database:raw.toString('base64'),rooms:[...rooms].map(([code,r])=>[code,{...r,players:[...r.players].map(([id,p])=>[id,{...p,connected:false,socketId:null}])}])};
    }finally{db.close();if(fs.existsSync(target))fs.unlinkSync(target);}
  },
  state=>{if(!Array.isArray(state?.rooms))throw Error('Invalid room snapshot');rooms.clear();for(const [code,r]of state.rooms)rooms.set(code,{...r,players:new Map(r.players)});}
);
seed().then(() => server.listen(PORT, '127.0.0.1', () => console.log(`Edu-Runner 3D running: http://localhost:${server.address().port}`))).catch(e => { console.error(e); process.exit(1); });
