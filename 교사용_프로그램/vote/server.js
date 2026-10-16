'use strict';

const express = require('express');
const http = require('http');
const { Server } = require('socket.io');
const path = require('path');
const fs = require('fs');
const os = require('os');
const crypto = require('crypto');
const child_process = require('child_process');
const QRCode = require('qrcode');

const app = express();
const server = http.createServer(app);

const PORT = parseInt(process.env.VOTE_PORT || '3100', 10);
const HOST = '127.0.0.1';
const AUTH_SECRET = process.env.CLASSROOM_AUTH_SECRET || '';
const PUBLIC_HOST = process.env.CLASSROOM_PUBLIC_HOST || getLocalIpAddress();
const PUBLIC_PORT = process.env.CLASSROOM_PUBLIC_PORT || '8000';
const PROTOCOL = process.env.CLASSROOM_PROTOCOL || 'http';

// Graceful child process termination when managed by Python parent
if (process.env.CLASSROOM_MANAGED_CHILD === '1' || process.env.VOTE_MANAGED === '1') {
  process.stdin.on('end', () => process.exit(0));
  process.stdin.on('error', () => process.exit(0));
  process.stdin.resume();
}

function getLocalIpAddress() {
  const interfaces = os.networkInterfaces();
  for (const name of Object.keys(interfaces)) {
    for (const net of interfaces[name]) {
      if (net.family === 'IPv4' && !net.internal) {
        return net.address;
      }
    }
  }
  return 'localhost';
}

let lastGeneratedCode = '';
function generate6DigitCode() {
  let code;
  do {
    code = crypto.randomInt(100000, 1000000).toString();
  } while (code === lastGeneratedCode);
  lastGeneratedCode = code;
  return code;
}

function timingSafeMatch(a, b) {
  if (typeof a !== 'string' || typeof b !== 'string') return false;
  const bufA = Buffer.from(a.trim());
  const bufB = Buffer.from(b.trim());
  if (bufA.length !== bufB.length) return false;
  return crypto.timingSafeEqual(bufA, bufB);
}

function verifyAuthToken(token) {
  if (!token || !AUTH_SECRET) return null;
  try {
    const parts = token.split('.');
    if (parts.length < 3) return null;
    const role = parts[0];
    const expiresStr = parts[1];
    const signature = parts[2];
    const expires = parseInt(expiresStr, 10);
    if (isNaN(expires) || expires < Date.now() / 1000) return null;
    const expected = crypto.createHmac('sha256', AUTH_SECRET).update(`${role}.${expiresStr}`).digest('hex');
    if (signature.length !== expected.length || !crypto.timingSafeEqual(Buffer.from(signature), Buffer.from(expected))) {
      return null;
    }
    return { role, expires };
  } catch {
    return null;
  }
}

// -----------------------------------------------------------------------------
// Database Persistence (SQLite via node:sqlite with strict operational exit)
// -----------------------------------------------------------------------------
const dbPath = process.env.VOTE_DB_PATH || path.join(__dirname, '..', '..', '서버', 'data', 'vote.sqlite3');
let db = null;

try {
  const { DatabaseSync } = require('node:sqlite');
  fs.mkdirSync(path.dirname(dbPath), { recursive: true });
  db = new DatabaseSync(dbPath);
  db.exec('PRAGMA journal_mode = WAL;');
  db.exec('PRAGMA foreign_keys = ON;');
  db.exec(`
    CREATE TABLE IF NOT EXISTS schema_meta (
      key TEXT PRIMARY KEY,
      value TEXT NOT NULL
    );
    INSERT OR IGNORE INTO schema_meta (key, value) VALUES ('schema_version', '1');
    INSERT OR IGNORE INTO schema_meta (key, value) VALUES ('retention_policy_status', 'unconfigured');
    INSERT OR IGNORE INTO schema_meta (key, value) VALUES ('retention_policy_period', 'manual_only');
    INSERT OR IGNORE INTO schema_meta (key, value) VALUES ('retention_policy_reason', '');
    INSERT OR IGNORE INTO schema_meta (key, value) VALUES ('retention_policy_updated_at', '');
    INSERT OR IGNORE INTO schema_meta (key, value) VALUES ('auto_delete_enabled', '0');
    INSERT OR IGNORE INTO schema_meta (key, value) VALUES ('last_auto_purge_at', '');
    INSERT OR IGNORE INTO schema_meta (key, value) VALUES ('last_auto_purge_count', '0');

    CREATE TABLE IF NOT EXISTS polls (
      id TEXT PRIMARY KEY,
      join_code TEXT NOT NULL,
      title TEXT NOT NULL,
      description TEXT NOT NULL DEFAULT '',
      allow_multiple INTEGER NOT NULL DEFAULT 0,
      status TEXT NOT NULL DEFAULT 'open',
      total_voters INTEGER NOT NULL DEFAULT 0,
      show_results INTEGER NOT NULL DEFAULT 0,
      created_at TEXT NOT NULL,
      updated_at TEXT NOT NULL,
      created_by TEXT,
      class_id TEXT
    );

    CREATE TABLE IF NOT EXISTS poll_options (
      poll_id TEXT NOT NULL,
      id TEXT NOT NULL,
      text TEXT NOT NULL,
      color TEXT NOT NULL,
      votes INTEGER NOT NULL DEFAULT 0,
      display_order INTEGER NOT NULL DEFAULT 0,
      PRIMARY KEY (poll_id, id),
      FOREIGN KEY (poll_id) REFERENCES polls(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS poll_voter_hashes (
      poll_id TEXT NOT NULL,
      token_hash TEXT NOT NULL,
      created_at TEXT NOT NULL,
      PRIMARY KEY (poll_id, token_hash),
      FOREIGN KEY (poll_id) REFERENCES polls(id) ON DELETE CASCADE
    );
  `);
} catch (err) {
  if (process.env.VOTE_TEST_MEMORY_MODE === '1') {
    console.warn('[VoteServer] SQLite persistence unavailable; operating in explicit test memory mode:', err.message);
    db = null;
  } else {
    console.error(`[VoteServer] Fatal error initializing SQLite database at ${dbPath}: ${err.message}`);
    process.exit(1);
  }
}

// In-memory runtime state
let currentPoll = null;
const voterTokenHashes = new Set();

function initOrLoadState() {
  if (db) {
    try {
      const pollRow = db.prepare('SELECT * FROM polls ORDER BY created_at DESC LIMIT 1').get();
      if (pollRow) {
        const optionRows = db.prepare('SELECT * FROM poll_options WHERE poll_id = ? ORDER BY display_order ASC').all(pollRow.id);
        const hashRows = db.prepare('SELECT token_hash FROM poll_voter_hashes WHERE poll_id = ?').all(pollRow.id);

        currentPoll = {
          id: pollRow.id,
          joinCode: pollRow.join_code,
          title: pollRow.title,
          description: pollRow.description,
          options: optionRows.map(o => ({
            id: o.id,
            text: o.text,
            votes: o.votes,
            color: o.color
          })),
          allowMultiple: Boolean(pollRow.allow_multiple),
          status: pollRow.status,
          totalVoters: pollRow.total_voters,
          showResultsToStudents: Boolean(pollRow.show_results),
          createdAt: pollRow.created_at,
          createdBy: pollRow.created_by,
          classId: pollRow.class_id
        };

        voterTokenHashes.clear();
        for (const r of hashRows) {
          voterTokenHashes.add(r.token_hash);
        }
        return;
      }
    } catch (err) {
      console.warn('[VoteServer] Error reading from SQLite; initializing default poll:', err.message);
    }
  }

  // Default initial poll
  currentPoll = {
    id: 'poll_' + Date.now(),
    joinCode: generate6DigitCode(),
    title: '오늘의 학급 투표 🗳️',
    description: '가장 마음에 드는 항목을 골라주세요! (익명 투표)',
    options: [
      { id: 'opt_1', text: '1번 후보 / 안건 A', votes: 0, color: '#FF6384' },
      { id: 'opt_2', text: '2번 후보 / 안건 B', votes: 0, color: '#36A2EB' },
      { id: 'opt_3', text: '3번 후보 / 안건 C', votes: 0, color: '#FFCE56' },
      { id: 'opt_4', text: '4번 후보 / 안건 D', votes: 0, color: '#4BC0C0' }
    ],
    allowMultiple: false,
    status: 'open',
    totalVoters: 0,
    showResultsToStudents: false,
    createdAt: new Date().toISOString()
  };
  voterTokenHashes.clear();

  persistCurrentPoll();
}

function persistCurrentPoll() {
  if (!db || !currentPoll) return;
  try {
    const now = new Date().toISOString();
    db.exec('BEGIN TRANSACTION;');
    const insertPoll = db.prepare(`
      INSERT OR REPLACE INTO polls (id, join_code, title, description, allow_multiple, status, total_voters, show_results, created_at, updated_at, created_by, class_id)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    `);
    insertPoll.run(
      currentPoll.id,
      currentPoll.joinCode,
      currentPoll.title,
      currentPoll.description || '',
      currentPoll.allowMultiple ? 1 : 0,
      currentPoll.status,
      currentPoll.totalVoters,
      currentPoll.showResultsToStudents ? 1 : 0,
      currentPoll.createdAt || now,
      now,
      currentPoll.createdBy || null,
      currentPoll.classId || null
    );

    db.prepare('DELETE FROM poll_options WHERE poll_id = ?').run(currentPoll.id);
    const insertOpt = db.prepare(`
      INSERT INTO poll_options (poll_id, id, text, color, votes, display_order)
      VALUES (?, ?, ?, ?, ?, ?)
    `);
    currentPoll.options.forEach((opt, idx) => {
      insertOpt.run(currentPoll.id, opt.id, opt.text, opt.color, opt.votes, idx);
    });
    db.exec('COMMIT;');
  } catch (err) {
    try { db.exec('ROLLBACK;'); } catch (_) {}
    console.error('[VoteServer] Error persisting poll to SQLite:', err.message);
    throw err;
  }
}

function persistVoteSubmission(pollId, selectedOptionIds, tokenHash) {
  if (!db) return;
  try {
    db.exec('BEGIN TRANSACTION;');
    const now = new Date().toISOString();
    const updateOpt = db.prepare('UPDATE poll_options SET votes = votes + 1 WHERE poll_id = ? AND id = ?');
    for (const optId of selectedOptionIds) {
      updateOpt.run(pollId, optId);
    }
    db.prepare('UPDATE polls SET total_voters = total_voters + 1, updated_at = ? WHERE id = ?').run(now, pollId);
    db.prepare('INSERT OR IGNORE INTO poll_voter_hashes (poll_id, token_hash, created_at) VALUES (?, ?, ?)').run(pollId, tokenHash, now);
    db.exec('COMMIT;');
  } catch (err) {
    try { db.exec('ROLLBACK;'); } catch (_) {}
    console.error('[VoteServer] Error recording vote in SQLite:', err.message);
    throw err;
  }
}

function persistResetVotes(pollId) {
  if (!db) return;
  try {
    db.exec('BEGIN TRANSACTION;');
    const now = new Date().toISOString();
    db.prepare('UPDATE poll_options SET votes = 0 WHERE poll_id = ?').run(pollId);
    db.prepare('UPDATE polls SET total_voters = 0, updated_at = ? WHERE id = ?').run(now, pollId);
    db.prepare('DELETE FROM poll_voter_hashes WHERE poll_id = ?').run(pollId);
    db.exec('COMMIT;');
  } catch (err) {
    try { db.exec('ROLLBACK;'); } catch (_) {}
    console.error('[VoteServer] Error resetting votes in SQLite:', err.message);
    throw err;
  }
}

function persistAdjustVote(pollId, optionId, delta) {
  if (!db) return;
  try {
    db.exec('BEGIN TRANSACTION;');
    const now = new Date().toISOString();
    db.prepare('UPDATE poll_options SET votes = MAX(0, votes + ?) WHERE poll_id = ? AND id = ?').run(delta, pollId, optionId);
    db.prepare('UPDATE polls SET total_voters = MAX(0, total_voters + ?), updated_at = ? WHERE id = ?').run(delta, now, pollId);
    db.exec('COMMIT;');
  } catch (err) {
    try { db.exec('ROLLBACK;'); } catch (_) {}
    console.error('[VoteServer] Error adjusting vote in SQLite:', err.message);
    throw err;
  }
}

// -----------------------------------------------------------------------------
// Retention Policy Helper Functions & Auto-Purge Implementation
// -----------------------------------------------------------------------------
function getRetentionPolicy() {
  if (!db) {
    return {
      status: 'unconfigured',
      period: 'manual_only',
      reason: '',
      updatedAt: null,
      autoDeleteEnabled: false,
      lastAutoPurgeAt: null,
      lastAutoPurgeCount: 0,
      purpose: '기기당 1회 중복 투표 방지를 위해 브라우저 토큰의 단방향 SHA-256 해시값만 저장합니다.'
    };
  }
  try {
    const rows = db.prepare("SELECT key, value FROM schema_meta WHERE key IN ('retention_policy_status', 'retention_policy_period', 'retention_policy_reason', 'retention_policy_updated_at', 'auto_delete_enabled', 'last_auto_purge_at', 'last_auto_purge_count')").all();
    const meta = {};
    rows.forEach(r => meta[r.key] = r.value);
    return {
      status: meta.retention_policy_status || 'unconfigured',
      period: meta.retention_policy_period || 'manual_only',
      reason: meta.retention_policy_reason || '',
      updatedAt: meta.retention_policy_updated_at || null,
      autoDeleteEnabled: meta.auto_delete_enabled === '1',
      lastAutoPurgeAt: meta.last_auto_purge_at || null,
      lastAutoPurgeCount: parseInt(meta.last_auto_purge_count || '0', 10),
      purpose: '기기당 1회 중복 투표 방지를 위해 브라우저 토큰의 단방향 SHA-256 해시값만 저장합니다.'
    };
  } catch (err) {
    return {
      status: 'unconfigured',
      period: 'manual_only',
      reason: '',
      updatedAt: null,
      autoDeleteEnabled: false,
      lastAutoPurgeAt: null,
      lastAutoPurgeCount: 0,
      purpose: '기기당 1회 중복 투표 방지를 위해 브라우저 토큰의 단방향 SHA-256 해시값만 저장합니다.'
    };
  }
}

function getCurrentSemesterCutoff(nowDate = new Date()) {
  const kstOffsetMs = 9 * 60 * 60 * 1000;
  const kstDate = new Date(nowDate.getTime() + kstOffsetMs);
  const year = kstDate.getUTCFullYear();
  const month = kstDate.getUTCMonth() + 1; // 1-indexed (1 ~ 12)

  let cutoffYear = year;
  let cutoffMonth = 3;

  if (month >= 3 && month <= 8) {
    // 1학기 (3월 ~ 8월): 이전 학기(전년도 2학기)는 2월 말일에 종료되었으므로 3월 1일 00:00 KST 이전 생성 해시 만료
    cutoffYear = year;
    cutoffMonth = 3;
  } else if (month >= 9 && month <= 12) {
    // 2학기 (9월 ~ 12월): 1학기는 8월 31일에 종료되었으므로 9월 1일 00:00 KST 이전 생성 해시 만료
    cutoffYear = year;
    cutoffMonth = 9;
  } else {
    // 2학기 (1월 ~ 2월): 1학기는 전년도 8월 31일에 종료되었으므로 전년도 9월 1일 00:00 KST 이전 생성 해시 만료
    cutoffYear = year - 1;
    cutoffMonth = 9;
  }

  // KST cutoff: cutoffYear-cutoffMonth-01 00:00:00 KST -> UTC Date
  const cutoffUtc = new Date(Date.UTC(cutoffYear, cutoffMonth - 1, 1, 0, 0, 0) - kstOffsetMs);
  return cutoffUtc.toISOString();
}

function purgeExpiredHashesIfEnabled() {
  if (!db) return { purged: 0 };
  const policy = getRetentionPolicy();
  if (policy.status !== 'configured' || !policy.autoDeleteEnabled) {
    return { purged: 0, reason: 'Auto delete disabled or policy unconfigured' };
  }

  const period = policy.period;
  if (period === 'manual_only') {
    return { purged: 0, reason: 'Manual only retention period' };
  }

  const now = Date.now();

  try {
    let whereClause = '';
    let params = [];

    if (period === 'session_end') {
      // 수업 종료 시까지 보관: 투표가 마감(closed)된 투표의 해시 중 1시간 이상 경과한 해시만 정리.
      // 열려 있는(open) 투표의 해시는 중복 투표 방지를 위해 생성 시각과 무관하게 절대 자동 삭제하지 않음.
      const oneHourAgo = new Date(now - 1 * 60 * 60 * 1000).toISOString();
      whereClause = "WHERE poll_id IN (SELECT id FROM polls WHERE status = 'closed') AND created_at < ?";
      params = [oneHourAgo];
    } else if (period === 'semester') {
      // 학기 종료 시까지 보관: 대한민국 학기 기준(1학기: 8월 31일 종료, 2학기: 2월 말일 종료).
      // 현재 진행 중인 학기 이전에 생성된 해시만 만료 정리. 현재 학기 중 생성된 해시는 안전하게 보존.
      const cutoffDate = getCurrentSemesterCutoff(new Date(now));
      whereClause = "WHERE created_at < ?";
      params = [cutoffDate];
    } else if (period === '1_day') {
      const thresholdDate = new Date(now - 24 * 60 * 60 * 1000).toISOString();
      whereClause = "WHERE created_at < ?";
      params = [thresholdDate];
    } else if (period === '7_days') {
      const thresholdDate = new Date(now - 7 * 24 * 60 * 60 * 1000).toISOString();
      whereClause = "WHERE created_at < ?";
      params = [thresholdDate];
    }

    const countRow = db.prepare(`SELECT COUNT(*) as count FROM poll_voter_hashes ${whereClause}`).get(...params);
    const purgedCount = countRow ? countRow.count : 0;

    if (purgedCount > 0) {
      db.exec('BEGIN TRANSACTION;');
      db.prepare(`DELETE FROM poll_voter_hashes ${whereClause}`).run(...params);
      const upsert = db.prepare('INSERT OR REPLACE INTO schema_meta (key, value) VALUES (?, ?)');
      upsert.run('last_auto_purge_at', new Date().toISOString());
      upsert.run('last_auto_purge_count', String(purgedCount));
      db.exec('COMMIT;');

      if (currentPoll) {
        const remaining = db.prepare('SELECT token_hash FROM poll_voter_hashes WHERE poll_id = ?').all(currentPoll.id);
        voterTokenHashes.clear();
        for (const r of remaining) {
          voterTokenHashes.add(r.token_hash);
        }
      }
    }

    return { purged: purgedCount, timestamp: new Date().toISOString() };
  } catch (err) {
    try { db.exec('ROLLBACK;'); } catch (_) {}
    console.error('[VoteServer] Error during auto-purge:', err.message);
    return { purged: 0, error: err.message };
  }
}

function saveRetentionPolicy({ period, reason, autoDeleteEnabled }) {
  if (!db) return;
  const now = new Date().toISOString();
  db.exec('BEGIN TRANSACTION;');
  const upsert = db.prepare('INSERT OR REPLACE INTO schema_meta (key, value) VALUES (?, ?)');
  upsert.run('retention_policy_status', 'configured');
  upsert.run('retention_policy_period', String(period || 'manual_only'));
  upsert.run('retention_policy_reason', String(reason || ''));
  upsert.run('retention_policy_updated_at', now);
  upsert.run('auto_delete_enabled', autoDeleteEnabled ? '1' : '0');
  db.exec('COMMIT;');

  if (autoDeleteEnabled) {
    purgeExpiredHashesIfEnabled();
  }
}

initOrLoadState();

// Periodic Auto-purge check every 5 minutes
const autoPurgeTimer = setInterval(() => {
  try { purgeExpiredHashesIfEnabled(); } catch (_) {}
}, 5 * 60 * 1000);
if (autoPurgeTimer.unref) autoPurgeTimer.unref();

// -----------------------------------------------------------------------------
// In-Memory Rate Limiter for Verify-Code (Per-Client-IP via X-Forwarded-For)
// -----------------------------------------------------------------------------
const verifyAttempts = new Map(); // key -> { count: number, resetAt: number }
const RATE_LIMIT_WINDOW_MS = 60 * 1000;
const RATE_LIMIT_MAX_ATTEMPTS = 5;

function getClientKey(req) {
  const xForwardedFor = req.headers['x-forwarded-for'];
  let rawIp = '127.0.0.1';
  if (xForwardedFor) {
    rawIp = xForwardedFor.split(',')[0].trim();
  } else if (req.socket.remoteAddress) {
    rawIp = req.socket.remoteAddress;
  }
  return crypto.createHash('sha256').update(rawIp).digest('hex').slice(0, 16);
}

function checkRateLimit(clientKey) {
  const now = Date.now();
  const entry = verifyAttempts.get(clientKey);
  if (!entry || now > entry.resetAt) {
    verifyAttempts.set(clientKey, { count: 1, resetAt: now + RATE_LIMIT_WINDOW_MS });
    return { allowed: true };
  }
  if (entry.count >= RATE_LIMIT_MAX_ATTEMPTS) {
    const waitSec = Math.ceil((entry.resetAt - now) / 1000);
    return { allowed: false, waitSec };
  }
  entry.count += 1;
  return { allowed: true };
}

function resetRateLimit(clientKey) {
  verifyAttempts.delete(clientKey);
}

// -----------------------------------------------------------------------------
// Middleware & Routes
// -----------------------------------------------------------------------------
app.use(express.json({ limit: '100kb' }));

// CORS Origin Filter
function isAllowedOrigin(origin) {
  if (!origin) return true;
  try {
    const parsed = new URL(origin);
    if (['localhost', '127.0.0.1', '::1'].includes(parsed.hostname)) return true;
    if (parsed.hostname === PUBLIC_HOST) return true;
    return false;
  } catch {
    return false;
  }
}

app.use((req, res, next) => {
  const origin = req.headers.origin;
  if (origin) {
    if (isAllowedOrigin(origin)) {
      res.setHeader('Access-Control-Allow-Origin', origin);
      res.setHeader('Access-Control-Allow-Credentials', 'true');
      res.setHeader('Access-Control-Allow-Headers', 'Content-Type, X-Classroom-Vote-Role, X-Classroom-Vote-Auth, X-Classroom-Public-Origin, X-Forwarded-For');
      res.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
    } else {
      return res.status(403).json({ error: '허용되지 않은 출처(Origin)입니다.' });
    }
  }
  if (req.method === 'OPTIONS') {
    return res.sendStatus(204);
  }
  next();
});

function getPublicOrigin(req) {
  if (req.headers['x-classroom-public-origin']) {
    return req.headers['x-classroom-public-origin'];
  }
  const proto = req.headers['x-forwarded-proto'] || PROTOCOL;
  const host = req.headers['x-forwarded-host'] || req.headers.host || `${PUBLIC_HOST}:${PUBLIC_PORT}`;
  return `${proto}://${host}`;
}

function isTeacherRequest(req) {
  const roleHeader = req.headers['x-classroom-vote-role'];
  const authHeader = req.headers['x-classroom-vote-auth'];
  if (roleHeader === 'teacher' && authHeader) {
    const verified = verifyAuthToken(authHeader);
    if (verified && verified.role === 'teacher') return true;
  }
  if (!AUTH_SECRET && ['127.0.0.1', '::1', '::ffff:127.0.0.1'].includes(req.socket.remoteAddress)) {
    if (roleHeader === 'teacher' || req.query.role === 'teacher') return true;
  }
  return false;
}

// Router to handle both '/' and '/vote/' mount points
const voteRouter = express.Router();

voteRouter.get('/api/health', (req, res) => {
  res.json({
    status: 'ok',
    service: 'vote-roulette',
    port: PORT,
    sqlite: Boolean(db),
    poll_id: currentPoll ? currentPoll.id : null
  });
});

// Participation Code & QR API: Restricted to Teachers Only
voteRouter.get('/api/server-info', async (req, res) => {
  if (!isTeacherRequest(req)) {
    return res.status(403).json({
      error: '교사 권한이 필요합니다. 6자리 참여 코드와 QR 이미지는 교사에게만 제공됩니다.'
    });
  }

  const publicOrigin = getPublicOrigin(req);
  const studentUrl = `${publicOrigin}/student.html?code=${currentPoll.joinCode}`;
  const directUrl = `${publicOrigin}/student.html`;

  try {
    const qrDataUrl = await QRCode.toDataURL(studentUrl, {
      width: 300,
      margin: 2,
      color: {
        dark: '#1e293b',
        light: '#ffffff'
      }
    });
    res.json({
      localIp: PUBLIC_HOST,
      port: PUBLIC_PORT,
      joinCode: currentPoll.joinCode,
      studentUrl,
      directUrl,
      qrDataUrl,
      showResultsToStudents: currentPoll.showResultsToStudents
    });
  } catch (err) {
    res.status(500).json({ error: 'QR 코드 생성 실패' });
  }
});

// Retention Policy Metadata API
voteRouter.get('/api/retention-policy', (req, res) => {
  res.json(getRetentionPolicy());
});

// Save / Confirm Retention Policy (Teacher Only)
voteRouter.post('/api/retention-policy', (req, res) => {
  if (!isTeacherRequest(req)) {
    return res.status(403).json({ error: '교사 권한이 필요합니다.' });
  }

  const { period, reason, autoDeleteEnabled } = req.body || {};
  const allowedPeriods = ['manual_only', 'session_end', '1_day', '7_days', 'semester'];
  if (!period || !allowedPeriods.includes(period)) {
    return res.status(400).json({ error: '유효한 보존 기간 옵션을 선택해주세요.' });
  }

  try {
    saveRetentionPolicy({
      period,
      reason: (reason || '').trim().slice(0, 500),
      autoDeleteEnabled: Boolean(autoDeleteEnabled)
    });
    const updated = getRetentionPolicy();
    res.json({
      success: true,
      message: '데이터 보유 정책이 성공적으로 설정·확정되었습니다.',
      policy: updated
    });
  } catch (err) {
    res.status(500).json({ error: '보유 정책 저장 실패: ' + err.message });
  }
});

// Manual trigger for auto-purge check (Teacher Only)
voteRouter.post('/api/run-auto-purge', (req, res) => {
  if (!isTeacherRequest(req)) {
    return res.status(403).json({ error: '교사 권한이 필요합니다.' });
  }
  const result = purgeExpiredHashesIfEnabled();
  res.json({ success: true, ...result });
});

// Clear Voter Hashes (Teacher Only, Requires Policy to be Configured First)
voteRouter.post('/api/clear-voter-hashes', (req, res) => {
  if (!isTeacherRequest(req)) {
    return res.status(403).json({ error: '교사 권한이 필요합니다.' });
  }

  const policy = getRetentionPolicy();
  if (policy.status !== 'configured') {
    return res.status(400).json({
      success: false,
      error: '보유 정책 미설정: 먼저 데이터 보유 정책을 입력·확정한 후 토큰 해시를 정리할 수 있습니다.'
    });
  }

  const targetPollId = (req.body && req.body.pollId) || (currentPoll ? currentPoll.id : null);

  try {
    if (db) {
      db.exec('BEGIN TRANSACTION;');
      if (targetPollId) {
        db.prepare('DELETE FROM poll_voter_hashes WHERE poll_id = ?').run(targetPollId);
      } else {
        db.prepare('DELETE FROM poll_voter_hashes').run();
      }
      db.exec('COMMIT;');
    }
    if (!targetPollId || (currentPoll && currentPoll.id === targetPollId)) {
      voterTokenHashes.clear();
    }
    res.json({
      success: true,
      message: '중복 투표 방지용 토큰 해시가 안전하게 삭제되었습니다. 투표 집계 결과는 온전히 보존됩니다.'
    });
  } catch (err) {
    if (db) { try { db.exec('ROLLBACK;'); } catch (_) {} }
    res.status(500).json({ error: '토큰 해시 삭제 실패: ' + err.message });
  }
});

// Online Backup API (Teacher Only) via vote_ops.py
voteRouter.post('/api/backup', (req, res) => {
  if (!isTeacherRequest(req)) {
    return res.status(403).json({ error: '교사 권한이 필요합니다.' });
  }

  if (!fs.existsSync(dbPath)) {
    return res.status(404).json({ error: '백업할 원본 데이터베이스 파일이 없습니다.' });
  }

  try {
    const backupDir = path.join(path.dirname(dbPath), 'backups');
    fs.mkdirSync(backupDir, { recursive: true });

    const now = new Date();
    const pad = (n) => String(n).padStart(2, '0');
    const ts = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}_${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}`;
    const destPath = path.join(backupDir, `vote_backup_${ts}.sqlite3`);

    // Execute verified online backup and integrity check via vote_ops.py
    const pythonExe = process.env.PYTHON_EXECUTABLE || (process.platform === 'win32' ? 'python' : 'python3');
    const projectRoot = path.join(__dirname, '..', '..');

    const result = child_process.spawnSync(pythonExe, [
      '-m', '서버.vote_ops', 'backup',
      '--dest', destPath,
      '--db', dbPath,
      '--json'
    ], {
      cwd: projectRoot,
      encoding: 'utf-8',
      timeout: 15000,
      env: { ...process.env, PYTHONPATH: '.' }
    });

    if (result.status === 0 && result.stdout) {
      let parsed;
      try {
        parsed = JSON.parse(result.stdout.trim());
      } catch {
        parsed = { status: 'success', destination: destPath, bytes: fs.statSync(destPath).size };
      }
      return res.json({
        success: true,
        message: '온라인 스냅샷 백업 및 무결성 검증이 완료되었습니다.',
        backup: {
          filename: path.basename(destPath),
          path: destPath,
          sizeBytes: parsed.bytes || fs.statSync(destPath).size,
          pollCount: parsed.poll_count,
          createdAt: parsed.timestamp || now.toISOString()
        }
      });
    } else {
      const errOut = (result.stderr || result.stdout || '').trim();
      console.error('[VoteServer] Online backup error via vote_ops:', errOut);
      return res.status(500).json({ error: '온라인 백업 도구 실행 실패: ' + errOut });
    }
  } catch (err) {
    res.status(500).json({ error: '백업 생성 실패: ' + err.message });
  }
});

// Backup Status API (Teacher Only)
voteRouter.get('/api/backup-status', (req, res) => {
  if (!isTeacherRequest(req)) {
    return res.status(403).json({ error: '교사 권한이 필요합니다.' });
  }

  try {
    const backupDir = path.join(path.dirname(dbPath), 'backups');
    if (!fs.existsSync(backupDir)) {
      return res.json({ totalBackups: 0, latest: null, backups: [] });
    }

    const files = fs.readdirSync(backupDir)
      .filter(f => f.startsWith('vote_backup_') && f.endsWith('.sqlite3'))
      .sort().reverse();

    const backups = files.map(filename => {
      const p = path.join(backupDir, filename);
      const stat = fs.statSync(p);
      return {
        filename,
        sizeBytes: stat.size,
        createdAt: stat.mtime.toISOString()
      };
    });

    res.json({
      totalBackups: backups.length,
      latest: backups[0] || null,
      backups: backups.slice(0, 10)
    });
  } catch (err) {
    res.status(500).json({ error: '백업 상태 조회 실패: ' + err.message });
  }
});

voteRouter.post('/api/verify-code', (req, res) => {
  const clientKey = getClientKey(req);
  const rateCheck = checkRateLimit(clientKey);
  if (!rateCheck.allowed) {
    return res.status(429).json({
      success: false,
      message: `너무 많은 시도가 있었습니다. ${rateCheck.waitSec}초 후 다시 시도해주세요.`
    });
  }

  const { code } = req.body;
  if (!code) {
    return res.status(400).json({ success: false, message: '코드를 입력해주세요.' });
  }

  const cleanInput = code.toString().trim();
  if (timingSafeMatch(cleanInput, currentPoll.joinCode)) {
    resetRateLimit(clientKey);
    const sanitizedPoll = getSanitizedPollForStudent();
    return res.json({
      success: true,
      poll: sanitizedPoll
    });
  } else {
    return res.status(400).json({
      success: false,
      message: '올바른 6자리 참여 코드가 아닙니다. 선생님 화면의 코드를 확인해주세요.'
    });
  }
});

voteRouter.get('/api/poll', (req, res) => {
  if (isTeacherRequest(req)) {
    return res.json(getFullPollForTeacher());
  }
  return res.json(getSanitizedPollForStudent());
});

// Clean student representation: only includes totals if teacher enabled results sharing
function getSanitizedPollForStudent() {
  const totalVotes = currentPoll.options.reduce((sum, opt) => sum + opt.votes, 0);
  return {
    id: currentPoll.id,
    title: currentPoll.title,
    description: currentPoll.description,
    allowMultiple: currentPoll.allowMultiple,
    status: currentPoll.status,
    totalVoters: currentPoll.showResultsToStudents ? currentPoll.totalVoters : null,
    totalVotes: currentPoll.showResultsToStudents ? totalVotes : null,
    showResultsToStudents: currentPoll.showResultsToStudents,
    options: currentPoll.options.map(opt => ({
      id: opt.id,
      text: opt.text,
      color: opt.color,
      votes: currentPoll.showResultsToStudents ? opt.votes : null
    }))
  };
}

function getFullPollForTeacher() {
  const totalVotes = currentPoll.options.reduce((sum, opt) => sum + opt.votes, 0);
  return {
    ...currentPoll,
    totalVotes
  };
}

// Serve static assets
voteRouter.use(express.static(path.join(__dirname, 'public')));

// URL Aliases
voteRouter.get('/teacher', (req, res) => {
  res.sendFile(path.join(__dirname, 'public', 'index.html'));
});

voteRouter.get('/student', (req, res) => {
  res.sendFile(path.join(__dirname, 'public', 'student.html'));
});

voteRouter.get('/student.html', (req, res) => {
  res.sendFile(path.join(__dirname, 'public', 'student.html'));
});

voteRouter.get('/vote.html', (req, res) => {
  const query = req.url.includes('?') ? req.url.slice(req.url.indexOf('?')) : '';
  res.redirect('/student.html' + query);
});

app.use('/vote', voteRouter);
app.use('/', voteRouter);

// -----------------------------------------------------------------------------
// Socket.IO Communication
// -----------------------------------------------------------------------------
const io = new Server(server, {
  path: '/vote/socket.io',
  cors: {
    origin: (origin, callback) => {
      if (isAllowedOrigin(origin)) {
        callback(null, true);
      } else {
        callback(new Error('Origin not allowed by CORS'));
      }
    }
  }
});

io.use((socket, next) => {
  const authHeader = socket.handshake.headers['x-classroom-vote-auth'] || socket.handshake.auth?.token;
  const roleHeader = socket.handshake.headers['x-classroom-vote-role'] || socket.handshake.auth?.role;
  let isTeacher = false;

  if (authHeader) {
    const verified = verifyAuthToken(authHeader);
    if (verified && verified.role === 'teacher') {
      isTeacher = true;
    }
  } else if (!AUTH_SECRET && ['127.0.0.1', '::1', '::ffff:127.0.0.1'].includes(socket.handshake.address)) {
    if (roleHeader === 'teacher' || socket.handshake.query?.role === 'teacher') {
      isTeacher = true;
    }
  }

  socket.data.isTeacher = isTeacher;
  if (isTeacher) {
    socket.join('admin');
  }
  next();
});

io.on('connection', (socket) => {
  if (socket.data.isTeacher) {
    socket.emit('poll:state', getFullPollForTeacher());
  }

  // Voter registration into room after joinCode verification
  socket.on('voter:join', ({ joinCode }, callback) => {
    if (!joinCode || !timingSafeMatch(joinCode.toString(), currentPoll.joinCode)) {
      if (typeof callback === 'function') callback({ success: false, message: '참여 코드가 일치하지 않습니다.' });
      return;
    }
    socket.join('voters');
    socket.data.verifiedCode = currentPoll.joinCode;
    const sanitized = getSanitizedPollForStudent();
    socket.emit('poll:state', sanitized);
    if (typeof callback === 'function') callback({ success: true, poll: sanitized });
  });

  // ---------------------------------------------------------------------------
  // Teacher Admin Operations (Protected)
  // ---------------------------------------------------------------------------
  socket.on('admin:create_poll', (data, callback) => {
    if (!socket.data.isTeacher) {
      if (typeof callback === 'function') callback({ success: false, message: '교사 권한이 필요합니다.' });
      return;
    }

    if (!data || typeof data !== 'object') return;
    const title = (data.title || '새 익명 투표').trim().slice(0, 100);
    const description = (data.description || '').trim().slice(0, 500);

    if (!Array.isArray(data.options) || data.options.length < 2 || data.options.length > 20) {
      if (typeof callback === 'function') callback({ success: false, message: '선택지는 2개 이상 20개 이하로 지정해야 합니다.' });
      return;
    }

    const defaultColors = [
      '#FF6384', '#36A2EB', '#FFCE56', '#4BC0C0',
      '#9966FF', '#FF9F40', '#E7E9ED', '#22C55E',
      '#EC4899', '#8B5CF6', '#F59E0B', '#06B6D4'
    ];

    const prevPoll = currentPoll;
    currentPoll = {
      id: 'poll_' + Date.now(),
      joinCode: generate6DigitCode(),
      title,
      description,
      options: data.options.map((opt, idx) => ({
        id: 'opt_' + (idx + 1),
        text: String(opt).trim().slice(0, 100),
        votes: 0,
        color: defaultColors[idx % defaultColors.length]
      })),
      allowMultiple: Boolean(data.allowMultiple),
      status: 'open',
      totalVoters: 0,
      showResultsToStudents: Boolean(data.showResultsToStudents),
      createdAt: new Date().toISOString()
    };

    try {
      persistCurrentPoll();
    } catch (err) {
      currentPoll = prevPoll;
      if (typeof callback === 'function') callback({ success: false, message: '투표 저장 실패' });
      return;
    }

    voterTokenHashes.clear();

    io.to('admin').emit('poll:state', getFullPollForTeacher());
    io.to('voters').emit('poll:state', getSanitizedPollForStudent());

    if (typeof callback === 'function') callback({ success: true, poll: getFullPollForTeacher() });
  });

  socket.on('admin:refresh_code', (data, callback) => {
    if (!socket.data.isTeacher) return;
    const oldCode = currentPoll.joinCode;
    currentPoll.joinCode = generate6DigitCode();
    try {
      persistCurrentPoll();
    } catch (err) {
      currentPoll.joinCode = oldCode;
      if (typeof callback === 'function') callback({ success: false, message: '코드 저장 실패' });
      return;
    }

    io.to('admin').emit('poll:state', getFullPollForTeacher());
    if (typeof callback === 'function') callback({ success: true, joinCode: currentPoll.joinCode });
  });

  socket.on('admin:close_poll', () => {
    if (!socket.data.isTeacher) return;
    currentPoll.status = 'closed';
    try {
      persistCurrentPoll();
    } catch (_) {}

    io.to('admin').emit('poll:closed', getFullPollForTeacher());
    io.to('voters').emit('poll:closed', getSanitizedPollForStudent());
  });

  socket.on('admin:reopen_poll', () => {
    if (!socket.data.isTeacher) return;
    currentPoll.status = 'open';
    try {
      persistCurrentPoll();
    } catch (_) {}

    io.to('admin').emit('poll:reopened', getFullPollForTeacher());
    io.to('voters').emit('poll:reopened', getSanitizedPollForStudent());
  });

  socket.on('admin:reset_votes', () => {
    if (!socket.data.isTeacher) return;
    try {
      persistResetVotes(currentPoll.id);
    } catch (err) {
      return;
    }
    currentPoll.options.forEach(opt => opt.votes = 0);
    currentPoll.totalVoters = 0;
    voterTokenHashes.clear();

    io.to('admin').emit('poll:state', getFullPollForTeacher());
    io.to('voters').emit('poll:state', getSanitizedPollForStudent());
  });

  socket.on('admin:adjust_vote', ({ optionId, delta }) => {
    if (!socket.data.isTeacher) return;
    const numDelta = parseInt(delta, 10);
    if (isNaN(numDelta) || numDelta < -100 || numDelta > 100) return;

    const target = currentPoll.options.find(o => o.id === optionId);
    if (target) {
      try {
        persistAdjustVote(currentPoll.id, optionId, numDelta);
      } catch (err) {
        return;
      }
      target.votes = Math.max(0, target.votes + numDelta);
      currentPoll.totalVoters = Math.max(0, currentPoll.totalVoters + numDelta);

      io.to('admin').emit('poll:updated', getFullPollForTeacher());
      if (currentPoll.showResultsToStudents) {
        io.to('voters').emit('poll:updated', getSanitizedPollForStudent());
      }
    }
  });

  socket.on('admin:toggle_show_results', ({ show }, callback) => {
    if (!socket.data.isTeacher) return;
    currentPoll.showResultsToStudents = Boolean(show);
    try {
      persistCurrentPoll();
    } catch (_) {}

    io.to('admin').emit('poll:state', getFullPollForTeacher());
    io.to('voters').emit('poll:state', getSanitizedPollForStudent());
    if (typeof callback === 'function') callback({ success: true, showResultsToStudents: currentPoll.showResultsToStudents });
  });

  socket.on('host:roulette_spin', (spinData) => {
    if (!socket.data.isTeacher) return;
    io.to('voters').emit('client:roulette_spin', spinData);
  });

  // ---------------------------------------------------------------------------
  // Student Anonymous Vote Submission
  // ---------------------------------------------------------------------------
  socket.on('voter:submit', ({ token, selectedOptionIds, joinCode }, callback) => {
    const cb = typeof callback === 'function' ? callback : () => {};

    if (currentPoll.status !== 'open') {
      return cb({ success: false, message: '현재 투표가 마감되었습니다.' });
    }

    if (!joinCode || !timingSafeMatch(joinCode.toString(), currentPoll.joinCode)) {
      return cb({ success: false, message: '올바른 6자리 참여 코드가 필요합니다.' });
    }

    if (!token || typeof token !== 'string' || token.trim().length < 5) {
      return cb({ success: false, message: '유효한 익명 투표 토큰이 필요합니다.' });
    }

    const tokenHash = crypto.createHash('sha256').update(token.trim()).digest('hex');

    if (voterTokenHashes.has(tokenHash)) {
      return cb({ success: false, message: '이미 이 기기에서 투표를 완료하셨습니다.' });
    }

    if (!Array.isArray(selectedOptionIds) || selectedOptionIds.length === 0) {
      return cb({ success: false, message: '최소 1개 이상의 항목을 선택해주세요.' });
    }

    if (!currentPoll.allowMultiple && selectedOptionIds.length > 1) {
      return cb({ success: false, message: '단일 선택 투표입니다. 1개만 선택해주세요.' });
    }

    const uniqueIds = new Set(selectedOptionIds);
    if (uniqueIds.size !== selectedOptionIds.length) {
      return cb({ success: false, message: '중복된 항목이 선택되었습니다.' });
    }

    for (const optId of selectedOptionIds) {
      if (!currentPoll.options.some(o => o.id === optId)) {
        return cb({ success: false, message: '선택한 항목을 찾을 수 없습니다.' });
      }
    }

    // Persist to database FIRST
    try {
      persistVoteSubmission(currentPoll.id, selectedOptionIds, tokenHash);
    } catch (err) {
      return cb({ success: false, message: '투표 기록 저장 실패: 데이터베이스 오류가 발생했습니다.' });
    }

    // Update in-memory state ONLY AFTER SUCCESSFUL DB COMMIT
    for (const optId of selectedOptionIds) {
      const opt = currentPoll.options.find(o => o.id === optId);
      if (opt) {
        opt.votes += 1;
      }
    }
    currentPoll.totalVoters += 1;
    voterTokenHashes.add(tokenHash);

    // Broadcast
    io.to('admin').emit('poll:updated', getFullPollForTeacher());
    if (currentPoll.showResultsToStudents) {
      io.to('voters').emit('poll:updated', getSanitizedPollForStudent());
    }

    cb({ success: true, message: '익명 투표가 성공적으로 완료되었습니다!' });
  });
});

server.listen(PORT, HOST, () => {
  console.log(`[VoteServer] Anonymous vote and roulette running on http://${HOST}:${PORT}`);
  console.log(`[VoteServer] Public origin configured: ${PROTOCOL}://${PUBLIC_HOST}:${PUBLIC_PORT}`);
  console.log(`[VoteServer] Join code: ${currentPoll ? currentPoll.joinCode : '-'}`);
});

module.exports = {
  app, server, io, initOrLoadState, resetRateLimit,
  getRetentionPolicy, saveRetentionPolicy, purgeExpiredHashesIfEnabled
};
