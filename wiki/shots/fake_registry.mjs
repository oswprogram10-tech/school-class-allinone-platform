// Local stand-in for the separately deployed school registry (thinkgrow-admin).
// Synthetic requests only; listens on 127.0.0.1 and is used by the wiki photo run.
import http from 'node:http';
import crypto from 'node:crypto';

const PORT = Number(process.env.FAKE_REGISTRY_PORT || 5290);
const SCHOOL_ID = process.env.FAKE_SCHOOL_ID || 'school-demo-1';
const day = 86400000;
const iso = (offset = 0) => new Date(Date.now() + offset).toISOString();
const key = () => crypto.randomBytes(24).toString('base64url');

const requests = new Map();
function add(id, name, email, status, extra = {}) {
  requests.set(id, {
    request_id: id, name, email, status, revision: 1, school_id: SCHOOL_ID,
    created_at: iso(-2 * day), request_expires_at: iso(5 * day), approval_expires_at: null,
    decided_at: null, public_reason: null, applicant_key: key(), ...extra,
  });
}
add('req-demo-0001', '오새봄', 'saebom@example.invalid', 'pending', { created_at: iso(-3600000 * 5) });
add('req-demo-0002', '배한결', 'hangyeol@example.invalid', 'pending', { created_at: iso(-3600000 * 30) });
add('req-demo-0003', '유가람', 'garam@example.invalid', 'pending', { created_at: iso(-3600000 * 54) });
add('req-demo-0004', '신다온', 'daon@example.invalid', 'approved', { decided_at: iso(-day), approval_expires_at: iso(6 * day), revision: 2 });
add('req-demo-0005', '표나리', 'teacher2@example.invalid', 'completed', { decided_at: iso(-6 * day), revision: 3 });
add('req-demo-0006', '한여름', 'summer@example.invalid', 'rejected', { decided_at: iso(-3 * day), public_reason: '학교 이름이 신청 정보와 달라 확인이 필요합니다.', revision: 2 });

let failList = false;
const view = (r) => Object.fromEntries(['request_id', 'name', 'email', 'status', 'created_at', 'request_expires_at', 'approval_expires_at', 'decided_at', 'public_reason', 'revision'].map((k) => [k, r[k]]));

function body(req) {
  return new Promise((resolve) => {
    const chunks = [];
    req.on('data', (c) => chunks.push(c));
    req.on('end', () => { try { resolve(JSON.parse(Buffer.concat(chunks).toString() || '{}')); } catch { resolve({}); } });
  });
}
const send = (res, status, data) => { res.writeHead(status, { 'Content-Type': 'application/json' }); res.end(JSON.stringify(data)); };

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, 'http://127.0.0.1');
  const p = url.pathname;
  let m;
  if (req.method === 'GET' && (m = p.match(/^\/api\/internal\/schools\/([^/]+)\/admin-status$/))) {
    return send(res, 200, { school_id: decodeURIComponent(m[1]), status: 'active' });
  }
  if (req.method === 'GET' && p === '/__control/fail-list') { failList = url.searchParams.get('on') === '1'; return send(res, 200, { failList }); }
  const data = await body(req);
  if (p === '/api/internal/school-admin/join-requests/list') {
    if (failList) return send(res, 503, { error: 'down' });
    const rows = [...requests.values()].filter((r) => r.status === data.status);
    const pending = [...requests.values()].filter((r) => r.status === 'pending').length;
    return send(res, 200, { requests: rows.map(view), pending_count: pending });
  }
  if ((m = p.match(/^\/api\/internal\/school-admin\/join-requests\/([^/]+)\/(approve|reject|revoke-approval)$/))) {
    const r = requests.get(m[1]);
    if (!r) return send(res, 404, {});
    if (r.revision !== data.expected_revision) return send(res, 409, { detail: '신청 상태가 변경되었습니다.' });
    r.status = { approve: 'approved', reject: 'rejected', 'revoke-approval': 'revoked' }[m[2]];
    r.revision += 1; r.decided_at = iso();
    if (m[2] === 'reject') r.public_reason = data.public_reason || null;
    if (m[2] === 'approve') r.approval_expires_at = iso(7 * day);
    return send(res, 200, view(r));
  }
  if (p === '/api/internal/school-applications') return send(res, 200, { status: 'pending' });
  if (p === '/api/internal/teacher-applications/preview') return send(res, 200, { school_name: '가상초등학교', region: '서울' });
  if (p === '/api/internal/teacher-applications') {
    const id = 'req-' + crypto.randomBytes(6).toString('hex');
    add(id, data.name, data.email, 'pending');
    const r = requests.get(id);
    return send(res, 200, { request_id: id, applicant_key: r.applicant_key, status: 'pending', request_expires_at: r.request_expires_at });
  }
  if ((m = p.match(/^\/api\/internal\/teacher-applications\/([^/]+)\/(status|withdraw)$/))) {
    const r = requests.get(m[1]);
    if (!r || r.applicant_key !== data.applicant_key) return send(res, 404, {});
    if (m[2] === 'withdraw') { r.status = 'withdrawn'; }
    return send(res, 200, {
      request_id: r.request_id, status: r.status, school_name: '가상초등학교', public_reason: r.public_reason,
      approval_expires_at: r.approval_expires_at, approval_revision: r.revision,
    });
  }
  if (p === '/__control/requests') return send(res, 200, [...requests.values()]);
  return send(res, 404, { error: 'unknown' });
});
server.listen(PORT, '127.0.0.1', () => console.log('FAKE_REGISTRY_READY ' + PORT));
