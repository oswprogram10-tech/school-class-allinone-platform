/**
 * End-to-End HTTP Integration Tests for B22 API Server
 *
 * Verifies:
 * 1. Safe Defaults: Production by default, fail-closed unconfigured behavior (503), 403 on mock endpoints.
 * 2. Development-Only Mock Auth: Requires BOTH B22_ENV=development AND B22_ENABLE_MOCK_AUTH=true.
 * 3. Token Handling: Bearer-only, unpredictable crypto tokens, rejection of URL query tokens.
 * 4. Storage Selection: JSON file storage rejected in production mode.
 * 5. CORS Enforcement: Strict origin matching, wildcard prohibition, 403 on disallowed origins.
 * 6. Workflows & Safeguards: Student, Staff, and Liaison workflows with PII protection.
 */

const test = require('node:test');
const assert = require('node:assert');
const { createServer } = require('../src/server');

test('Safe Defaults: Default server instance runs in production mode and fails closed', async () => {
  // Create server with default options (no dev flag, no storage/auth overrides)
  const app = createServer();
  const addr = await app.listen(0, '127.0.0.1');
  const baseUrl = `http://127.0.0.1:${addr.port}`;

  try {
    // 1. Health check & security headers
    const healthRes = await fetch(`${baseUrl}/api/health`);
    assert.strictEqual(healthRes.status, 200);
    const healthJson = await healthRes.json();
    assert.strictEqual(healthJson.env, 'production');
    assert.strictEqual(healthRes.headers.get('x-content-type-options'), 'nosniff');
    assert.strictEqual(healthRes.headers.get('x-frame-options'), 'DENY');

    // 2. /api/config indicates mock auth is disabled and production services are unconfigured
    const configRes = await fetch(`${baseUrl}/api/config`);
    assert.strictEqual(configRes.status, 200);
    const configJson = await configRes.json();
    assert.strictEqual(configJson.env, 'production');
    assert.strictEqual(configJson.mock_auth_enabled, false);
    assert.strictEqual(configJson.auth_configured, false);
    assert.strictEqual(configJson.storage_configured, false);

    // 3. Mock endpoints are strictly blocked with 403 Forbidden
    const synthRes = await fetch(`${baseUrl}/api/auth/synthetic-users`);
    assert.strictEqual(synthRes.status, 403);
    const synthJson = await synthRes.json();
    assert.strictEqual(synthJson.error, 'MOCK_AUTH_DISABLED');

    const mockLoginRes = await fetch(`${baseUrl}/api/auth/mock-login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ user_id: 'student_01' }),
    });
    assert.strictEqual(mockLoginRes.status, 403);
    const mockLoginJson = await mockLoginRes.json();
    assert.strictEqual(mockLoginJson.error, 'MOCK_AUTH_DISABLED');

    // 4. Protected API in unconfigured mode fails closed with 503 AUTH_UNCONFIGURED (without or with token)
    const noTokenRes = await fetch(`${baseUrl}/api/student/dashboard`);
    assert.strictEqual(noTokenRes.status, 503);
    const noTokenJson = await noTokenRes.json();
    assert.strictEqual(noTokenJson.error, 'AUTH_UNCONFIGURED');

    const withTokenRes = await fetch(`${baseUrl}/api/student/dashboard`, {
      headers: { Authorization: 'Bearer some_unconfigured_token' },
    });
    assert.strictEqual(withTokenRes.status, 503);
    const withTokenJson = await withTokenRes.json();
    assert.strictEqual(withTokenJson.error, 'AUTH_UNCONFIGURED');
  } finally {
    await app.close();
  }
});

test('OIDC callback preserves typed 401 and 403 responses instead of becoming an internal error', async () => {
  const authProvider = {
    mode: 'thinkgrow_oidc',
    authenticateUser: async () => null,
    callback: async () => {
      const error = new Error('합성 역할 거부');
      error.code = 'OIDC_ROLE_NOT_ALLOWED';
      error.statusCode = 403;
      throw error;
    }
  };
  const app = createServer({ env: 'production', authProvider });
  const addr = await app.listen(0, '127.0.0.1');
  try {
    const response = await fetch(`http://127.0.0.1:${addr.port}/api/auth/oidc/callback?code=synthetic&state=synthetic`);
    assert.equal(response.status, 403);
    assert.deepEqual(await response.json(), { error: 'OIDC_ROLE_NOT_ALLOWED', message: '합성 역할 거부' });
  } finally {
    await app.close();
  }
});

test('Mock Feature Restriction: Production rejects mock auth even with flag, and dev requires both flags', async () => {
  // Case A: Production mode with enableMockAuth: true -> STILL REJECTED
  assert.strictEqual(
    createServer({ env: 'production', enableMockAuth: true }).config.enableMockAuth,
    false,
    'Production mode must reject enableMockAuth flag'
  );

  // Case B: Development mode with enableMockAuth: false -> REJECTED
  assert.strictEqual(
    createServer({ env: 'development', enableMockAuth: false }).config.enableMockAuth,
    false
  );

  // Case C: Development mode with enableMockAuth: true -> ENABLED
  assert.strictEqual(
    createServer({ env: 'development', enableMockAuth: true }).config.enableMockAuth,
    true
  );

  // Case D: In production, attempting to select JSON file storage throws CONFIG_ERROR
  assert.throws(
    () => createServer({ env: 'production', storageType: 'json_file' }),
    /CONFIG_ERROR: Local JSON file storage is forbidden in production environment/
  );
});

test('CORS Policy: Strict origin matching and preflight failure for unallowed origins', async () => {
  const allowedOrigin = 'https://schoolclassscorecheck.web.app';
  const app = createServer({
    env: 'development',
    enableMockAuth: true,
    allowedOrigins: [allowedOrigin],
  });
  const addr = await app.listen(0, '127.0.0.1');
  const baseUrl = `http://127.0.0.1:${addr.port}`;

  try {
    // 1. Wildcard origin prohibition in configuration
    assert.throws(
      () => createServer({ allowedOrigins: ['*'] }),
      /CONFIG_ERROR: Wildcard \(\*\) is not permitted in allowed origins/
    );

    // 2. Preflight with allowed origin succeeds with 204 and CORS headers
    const allowedPreflight = await fetch(`${baseUrl}/api/health`, {
      method: 'OPTIONS',
      headers: {
        Origin: allowedOrigin,
        'Access-Control-Request-Method': 'GET',
      },
    });
    assert.strictEqual(allowedPreflight.status, 204);
    assert.strictEqual(allowedPreflight.headers.get('access-control-allow-origin'), allowedOrigin);
    assert.ok(allowedPreflight.headers.get('access-control-allow-methods'));

    // 3. Preflight with unallowed origin is rejected with 403 Forbidden without CORS headers
    const badOrigin = 'https://malicious.attacker.org';
    const disallowedPreflight = await fetch(`${baseUrl}/api/health`, {
      method: 'OPTIONS',
      headers: {
        Origin: badOrigin,
        'Access-Control-Request-Method': 'GET',
      },
    });
    assert.strictEqual(disallowedPreflight.status, 403);
    assert.strictEqual(disallowedPreflight.headers.get('access-control-allow-origin'), null);

    // 4. Server without allowed origins rejects cross-origin preflight
    const noCorsApp = createServer({ env: 'development', enableMockAuth: true, allowedOrigins: [] });
    const noCorsAddr = await noCorsApp.listen(0, '127.0.0.1');
    try {
      const res = await fetch(`http://127.0.0.1:${noCorsAddr.port}/api/health`, {
        method: 'OPTIONS',
        headers: { Origin: allowedOrigin },
      });
      assert.strictEqual(res.status, 403);
    } finally {
      await noCorsApp.close();
    }
  } finally {
    await app.close();
  }
});

test('Development Mode: Bearer token generation, URL token rejection, and workflows', async () => {
  const app = createServer({
    env: 'development',
    enableMockAuth: true,
  });
  const addr = await app.listen(0, '127.0.0.1');
  const baseUrl = `http://127.0.0.1:${addr.port}`;

  try {
    // 1. Synthetic user list in dev mode
    const usersRes = await fetch(`${baseUrl}/api/auth/synthetic-users`);
    assert.strictEqual(usersRes.status, 200);
    const usersJson = await usersRes.json();
    assert.ok(usersJson.users.length > 0);
    assert.ok(usersJson.users[0].name.includes('[모의]'));

    // 2. Mock login issues unpredictable token
    const loginRes = await fetch(`${baseUrl}/api/auth/mock-login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ user_id: 'student_01' }),
    });
    assert.strictEqual(loginRes.status, 200);
    const loginJson = await loginRes.json();
    const token = loginJson.token;
    assert.ok(token);
    assert.match(token, /^b22dev_[a-f0-9]{64}$/, 'Token must be unpredictable crypto hex string');

    // 3. In dev mode, protected endpoint without token returns 401 Unauthorized
    const noTokenDevRes = await fetch(`${baseUrl}/api/student/dashboard`);
    assert.strictEqual(noTokenDevRes.status, 401);

    // 4. URL query parameter token is REJECTED with 401
    const queryAttempt = await fetch(`${baseUrl}/api/student/dashboard?mock_token=${token}`);
    assert.strictEqual(queryAttempt.status, 401, 'URL query token must return 401');

    // 5. Valid Bearer token succeeds
    const dashRes = await fetch(`${baseUrl}/api/student/dashboard`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    assert.strictEqual(dashRes.status, 200);
    const dashData = await dashRes.json();
    assert.strictEqual(dashData.has_group, true);
    assert.strictEqual(dashData.group.period, 'ELEM_6_TERM_2');
    assert.strictEqual(dashData.guide_status.mode, 'PRE_ASSIGNMENT');

    // 6. Checklist toggle
    const toggleRes = await fetch(`${baseUrl}/api/student/checklist/toggle`, {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        activity_id: 'act_daily_flow',
        item_id: 'c1',
        checked: true,
      }),
    });
    assert.strictEqual(toggleRes.status, 200);
    const toggleJson = await toggleRes.json();
    assert.ok(toggleJson.checked_items.includes('c1'));

    // 7. Reflection: Sensitive PII rejected (400), Safe reflection stored (201)
    const piiRes = await fetch(`${baseUrl}/api/student/reflections`, {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        activity_id: 'act_daily_flow',
        content: '제 주민번호는 123456-1234567 입니다.',
      }),
    });
    assert.strictEqual(piiRes.status, 400);

    const safeReflRes = await fetch(`${baseUrl}/api/student/reflections`, {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        activity_id: 'act_daily_flow',
        content: '수업 시간 45분에 맞춰 집중하는 연습을 해보았다.',
      }),
    });
    assert.strictEqual(safeReflRes.status, 201);

    // 8. Staff login & group management
    const staffLoginRes = await fetch(`${baseUrl}/api/auth/mock-login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ user_id: 'staff_01' }),
    });
    const staffToken = (await staffLoginRes.json()).token;

    const staffGroupsRes = await fetch(`${baseUrl}/api/staff/groups`, {
      headers: { Authorization: `Bearer ${staffToken}` },
    });
    assert.strictEqual(staffGroupsRes.status, 200);

    // 9. Liaison guide publishing with verified stamp
    const liaisonLoginRes = await fetch(`${baseUrl}/api/auth/mock-login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ user_id: 'liaison_mid01' }),
    });
    const liaisonToken = (await liaisonLoginRes.json()).token;

    const publishRes = await fetch(`${baseUrl}/api/liaison/schools/mid_school_01/guide/publish`, {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${liaisonToken}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        school_name: '[가상] 푸른중학교',
        guide_content: {
          daily_schedule: '등교: 08:40까지',
          supplies_info: '실내화, 개인 물통',
        },
        notice: '개정된 신입생 수칙 반영',
      }),
    });
    assert.strictEqual(publishRes.status, 200);
    const publishJson = await publishRes.json();
    assert.strictEqual(publishJson.published, true);
    assert.ok(publishJson.verified_by);
    assert.ok(publishJson.verified_at);
  } finally {
    await app.close();
  }
});
