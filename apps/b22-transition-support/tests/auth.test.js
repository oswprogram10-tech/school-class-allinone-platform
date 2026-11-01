/**
 * Unit Tests for B22 Auth Interfaces and Role Enforcement
 */

const test = require('node:test');
const assert = require('node:assert');
const {
  AuthProviderInterface,
  UnconfiguredAuthProvider,
  MockDevelopmentAuthProvider,
  FutureOIDCAuthProvider,
} = require('../src/auth/auth-interface');
const {
  ROLES,
  isValidRole,
  isStaffOrLiaison,
  isDesignatedLiaisonForSchool,
  sanitizeClientPayload,
} = require('../src/auth/roles');

test('AuthProviderInterface base class requires implementation', async () => {
  const base = new AuthProviderInterface();
  await assert.rejects(() => base.authenticateUser({}), /must be implemented/);
  await assert.rejects(() => base.createSession({}), /must be implemented/);
  await assert.rejects(() => base.revokeSession('token'), /must be implemented/);
});

test('UnconfiguredAuthProvider fails closed on all authentication requests', async () => {
  const unconfigured = new UnconfiguredAuthProvider();
  await assert.rejects(
    () => unconfigured.authenticateUser({ headers: { authorization: 'Bearer some_token' } }),
    /AUTH_UNCONFIGURED: 운영 인증 체계\(OIDC\/SSO\)가 아직 구성되지 않았습니다/
  );
  await assert.rejects(
    () => unconfigured.createSession({ id: 'any_user' }),
    /AUTH_UNCONFIGURED: 세션 생성 기능이 비활성화되어 있습니다/
  );
  await assert.rejects(
    () => unconfigured.revokeSession('token'),
    /AUTH_UNCONFIGURED: 세션 폐기 기능이 비활성화되어 있습니다/
  );
});

test('MockDevelopmentAuthProvider creates unpredictable tokens, rejects URL tokens, and enforces TTL', async () => {
  const auth = new MockDevelopmentAuthProvider({ sessionTtlMs: 50 }); // 50ms TTL for testing

  // 1. Verify no pre-populated static tokens exist
  assert.strictEqual(auth.sessions.size, 0, 'No static tokens should be pre-populated');

  // Attempting to authenticate with an old static token fails
  const staticAttempt = await auth.authenticateUser({
    headers: { authorization: 'Bearer mock_token_student_01' },
  });
  assert.strictEqual(staticAttempt, null);

  // 2. Dynamic session creation produces unpredictable token
  const targetUser = auth.users.get('student_01');
  const token = await auth.createSession(targetUser);
  assert.ok(token);
  assert.match(token, /^b22dev_[a-f0-9]{64}$/, 'Token must be unpredictable crypto hex string');

  // 3. Bearer header authentication succeeds
  const authUser = await auth.authenticateUser({
    headers: { authorization: `Bearer ${token}` },
  });
  assert.ok(authUser);
  assert.strictEqual(authUser.id, 'student_01');
  assert.strictEqual(authUser.role, 'student');

  // 4. URL query parameter token ('?mock_token=...') is strictly rejected
  const queryTokenAttempt = await auth.authenticateUser({
    headers: {},
    url: `/?mock_token=${token}`,
  });
  assert.strictEqual(queryTokenAttempt, null, 'URL query token must be rejected');

  // 5. Enforce TTL expiration
  await new Promise(r => setTimeout(r, 60)); // Wait for 60ms (> 50ms TTL)
  const expiredAttempt = await auth.authenticateUser({
    headers: { authorization: `Bearer ${token}` },
  });
  assert.strictEqual(expiredAttempt, null, 'Expired session token must be rejected');

  // 6. Test explicit session revocation
  const token2 = await auth.createSession(targetUser);
  assert.ok(await auth.authenticateUser({ headers: { authorization: `Bearer ${token2}` } }));
  await auth.revokeSession(token2);
  assert.strictEqual(await auth.authenticateUser({ headers: { authorization: `Bearer ${token2}` } }), null);
});

test('Legacy FutureOIDCAuthProvider remains fail-closed and is not the production provider', async () => {
  const oidc = new FutureOIDCAuthProvider();
  await assert.rejects(
    () => oidc.authenticateUser({ headers: { authorization: 'Bearer jwt_token' } }),
    /legacy placeholder is not the production OIDC provider/
  );
  await assert.rejects(
    () => oidc.createSession({ id: 'user' }),
    /Direct session creation without IdP token exchange is disallowed/
  );
});

test('Role enforcement and client payload sanitization rejects grade and role injection', () => {
  assert.strictEqual(isValidRole('student'), true);
  assert.strictEqual(isValidRole('staff'), true);
  assert.strictEqual(isValidRole('school_liaison'), true);
  assert.strictEqual(isValidRole('guardian'), false); // Guardian role explicitly rejected
  assert.strictEqual(isValidRole('admin'), false);

  assert.strictEqual(isStaffOrLiaison({ role: 'staff' }), true);
  assert.strictEqual(isStaffOrLiaison({ role: 'school_liaison' }), true);
  assert.strictEqual(isStaffOrLiaison({ role: 'student' }), false);

  assert.strictEqual(
    isDesignatedLiaisonForSchool({ role: 'school_liaison', school_id: 'mid_01' }, 'mid_01'),
    true
  );
  assert.strictEqual(
    isDesignatedLiaisonForSchool({ role: 'school_liaison', school_id: 'mid_02' }, 'mid_01'),
    false
  );
  assert.strictEqual(
    isDesignatedLiaisonForSchool({ role: 'staff', school_id: 'mid_01' }, 'mid_01'),
    false
  );

  // Client tampering payload test: client attempts to send grade/role/verification in request body
  const maliciousClientPayload = {
    role: 'school_liaison',
    grade: '6',
    stage: 'MID_1_TERM_1',
    period: 'MID_1_TERM_1',
    verified_by: 'Hacked Admin',
    verified_at: '2099-01-01',
    title: '정상 질문 제목',
    content: '내용입니다.',
  };
  const sanitized = sanitizeClientPayload(maliciousClientPayload);
  assert.strictEqual(sanitized.role, undefined);
  assert.strictEqual(sanitized.grade, undefined);
  assert.strictEqual(sanitized.stage, undefined);
  assert.strictEqual(sanitized.period, undefined);
  assert.strictEqual(sanitized.verified_by, undefined);
  assert.strictEqual(sanitized.verified_at, undefined);
  assert.strictEqual(sanitized.title, '정상 질문 제목');
  assert.strictEqual(sanitized.content, '내용입니다.');
});
