const assert = require('node:assert/strict');
const test = require('node:test');
const { createThinkGrowOidcProvider } = require('../src/auth/thinkgrow-oidc');

const REDIRECT = 'https://b22-transition-support-example.run.app/api/auth/oidc/callback';
const FLOW_COOKIE = 'b22_oidc_flow';
const SESSION_COOKIE = 'b22_session';

function oidcConfig() {
  return {
    oidc: Object.freeze({
      issuer: 'https://schoolclassscorecheck.web.app/api/oidc',
      clientId: 'synthetic-b22-client',
      clientSecret: 'synthetic-secret',
      redirectUri: REDIRECT
    })
  };
}

function memoryStorage() {
  const flows = new Map();
  const sessions = new Map();
  return {
    flows,
    sessions,
    async createAuthFlow(flow) {
      flows.set(flow.id, { ...flow });
      return flow;
    },
    async consumeAuthFlow(id) {
      const flow = flows.get(id);
      if (!flow) return null;
      flows.delete(id);
      return { ...flow };
    },
    async createAppSession(token, session) {
      sessions.set(token, { ...session });
      return session;
    },
    async getAppSession(token) {
      const session = sessions.get(token);
      return session ? { ...session, token } : null;
    },
    async deleteAppSession(token) {
      return sessions.delete(token);
    }
  };
}

function fakeOidc({ claims = null, failExchange = false, invalidToken = false } = {}) {
  const calls = { authorization: [], exchange: [] };
  const dependencies = {
    fetchSourceRoster: async () => [],
    discovery: async () => ({ metadata: { issuer: 'synthetic' } }),
    buildAuthorizationUrl: (_client, params) => {
      calls.authorization.push(params);
      return new URL('https://schoolclassscorecheck.web.app/api/oidc/authorize?'
        + new URLSearchParams(params).toString());
    },
    calculatePKCECodeChallenge: async verifier => 'synthetic-challenge:' + verifier.slice(0, 12),
    randomState: () => 'synthetic-state',
    randomNonce: () => 'synthetic-nonce',
    authorizationCodeGrant: async (_client, callbackUrl, checks) => {
      calls.exchange.push({ callbackUrl, checks });
      if (failExchange) throw new Error('synthetic state mismatch');
      if (invalidToken) return { claims() { throw new Error('synthetic invalid id token'); } };
      return { claims: () => claims };
    }
  };
  return { calls, dependencies };
}

function flowCookie(id) {
  return `${FLOW_COOKIE}=${encodeURIComponent(id)}`;
}

async function begin(provider, storage) {
  const started = await provider.start();
  const flowId = decodeURIComponent(started.cookie.split(';')[0].split('=')[1]);
  return { started, flowId, flow: storage.flows.get(flowId) };
}

function callback(provider, flowId, query = '?code=synthetic-code&state=synthetic-state') {
  return provider.callback(
    { headers: flowId ? { cookie: flowCookie(flowId) } : {} },
    new URL(REDIRECT + query)
  );
}

function sessionToken(result) {
  return decodeURIComponent(result.cookie.split(';')[0].slice(SESSION_COOKIE.length + 1));
}

test('B22 callback accepts a real Firestore Timestamp-shaped expiry', async () => {
  const storage=memoryStorage(), {dependencies}=fakeOidc({claims:{sub:'synthetic-student',name:'합성 학생',role:'student'}});
  const provider=createThinkGrowOidcProvider({config:oidcConfig(),storage,dependencies});
  const {flowId}=await begin(provider,storage);
  storage.flows.get(flowId).expiresAt={toDate:()=>new Date(Date.now()+60000)};
  const result=await callback(provider,flowId);
  assert.match(result.cookie,/b22_session=/);
});

test('B22 OIDC start stores a single-use flow and sends exact PKCE authorization parameters', async () => {
  const { calls, dependencies } = fakeOidc();
  const storage = memoryStorage();
  const provider = createThinkGrowOidcProvider({
    config: oidcConfig(),
    storage,
    now: () => new Date('2026-10-28T00:00:00.000Z'),
    dependencies
  });

  const { started, flow } = await begin(provider, storage);
  assert.equal(storage.flows.size, 1);
  assert.equal(flow.state, 'synthetic-state');
  assert.equal(flow.nonce, 'synthetic-nonce');
  assert.equal(flow.expiresAt, '2026-10-28T00:05:00.000Z');
  assert.equal(calls.authorization.length, 1);

  const location = new URL(started.location);
  assert.equal(location.origin + location.pathname, 'https://schoolclassscorecheck.web.app/api/oidc/authorize');
  assert.equal(location.searchParams.get('redirect_uri'), REDIRECT);
  assert.equal(location.searchParams.get('response_type'), 'code');
  assert.equal(location.searchParams.get('scope'), 'openid profile');
  assert.equal(location.searchParams.get('state'), flow.state);
  assert.equal(location.searchParams.get('nonce'), flow.nonce);
  assert.equal(location.searchParams.get('code_challenge'), 'synthetic-challenge:' + flow.verifier.slice(0, 12));
  assert.equal(location.searchParams.get('code_challenge_method'), 'S256');
  assert.match(started.cookie, /HttpOnly/);
  assert.match(started.cookie, /SameSite=Lax/);
  assert.match(started.cookie, /Secure/);
  assert.match(started.cookie, /Max-Age=300/);
});

test('B22 OIDC maps teacher to staff and student to student without inventing claims', async () => {
  for (const [thinkGrowRole, appRole] of [['teacher', 'staff'], ['student', 'student']]) {
    let current = new Date('2026-10-28T00:00:00.000Z');
    const { calls, dependencies } = fakeOidc({
      claims: {
        sub: 'synthetic-' + thinkGrowRole, name: '합성 사용자', role: thinkGrowRole,
        school_id: 'synthetic-school'
      }
    });
    const storage = memoryStorage();
    const provider = createThinkGrowOidcProvider({
      config: oidcConfig(), storage, now: () => current, dependencies
    });
    const { flowId, flow } = await begin(provider, storage);

    const result = await callback(provider, flowId);
    assert.equal(calls.exchange.length, 1);
    assert.equal(calls.exchange[0].checks.pkceCodeVerifier, flow.verifier);
    assert.equal(calls.exchange[0].checks.expectedState, flow.state);
    assert.equal(calls.exchange[0].checks.expectedNonce, flow.nonce);
    assert.equal(storage.flows.size, 0);
    assert.match(result.cookie, /^b22_session=/);
    assert.match(result.cookie, /HttpOnly/);
    assert.match(result.cookie, /SameSite=Lax/);
    assert.match(result.cookie, /Secure/);
    assert.match(result.cookie, /Max-Age=28800/);
    assert.match(result.flowCookie, /Max-Age=0/);

    const token = sessionToken(result);
    const session = await storage.getAppSession(token);
    assert.deepEqual(
      { id: session.id, name: session.name, role: session.role, school_id: session.school_id },
      { id: 'synthetic-' + thinkGrowRole, name: '합성 사용자', role: appRole, school_id: 'synthetic-school' }
    );
    assert.equal(Object.hasOwn(session, 'grade'), false);
    assert.equal(Object.hasOwn(session, 'guardian'), false);

    const user = await provider.authenticateUser({
      headers: { cookie: `${SESSION_COOKIE}=${encodeURIComponent(token)}` }
    });
    assert.deepEqual(user, {
      id: 'synthetic-' + thinkGrowRole, name: '합성 사용자', role: appRole,
      identity_source: 'thinkgrow_oidc',
      ...(appRole === 'staff' ? {roster_snapshot: session.roster_snapshot} : {}),
      school_id: 'synthetic-school'
    });

    current = new Date('2026-10-28T08:00:01.000Z');
    assert.equal(await provider.authenticateUser({
      headers: { cookie: `${SESSION_COOKIE}=${encodeURIComponent(token)}` }
    }), null);
    assert.equal(await storage.getAppSession(token), null, 'expired app session must be deleted');
  }
});

test('B22 OIDC rejects school_admin and unsupported claims without creating a session', async () => {
  const storage = memoryStorage();
  let claims = {
    sub: 'synthetic-admin', name: '합성 관리자', role: 'school_admin',
    school_id: 'synthetic-school'
  };
  const { dependencies } = fakeOidc();
  dependencies.authorizationCodeGrant = async () => ({ claims: () => claims });
  const provider = createThinkGrowOidcProvider({ config: oidcConfig(), storage, dependencies });

  for (const value of [claims, { ...claims, role: 'guardian' }, { ...claims, role: 'teacher', sub: '' }]) {
    const { flowId } = await begin(provider, storage);
    claims = value;
    await assert.rejects(
      () => callback(provider, flowId),
      error => error.statusCode === (value.sub === '' ? 401 : 403)
        && error.code === (value.sub === '' ? 'OIDC_LOGIN_INVALID' : 'OIDC_ROLE_NOT_ALLOWED')
    );
    assert.equal(storage.sessions.size, 0);
  }
});

test('B22 OIDC rejects a callback without its flow cookie or with an IdP error', async () => {
  const { dependencies } = fakeOidc();
  const storage = memoryStorage();
  const provider = createThinkGrowOidcProvider({ config: oidcConfig(), storage, dependencies });

  await assert.rejects(
    () => callback(provider, ''),
    error => error.statusCode === 401 && error.code === 'OIDC_LOGIN_INVALID'
  );

  const { flowId } = await begin(provider, storage);
  await assert.rejects(
    () => callback(provider, flowId, '?error=access_denied&state=synthetic-state'),
    error => error.statusCode === 401 && error.code === 'OIDC_LOGIN_INVALID'
  );
  assert.equal(storage.flows.size, 1, 'error response must not consume the stored flow');
});

test('B22 OIDC rejects invalid state/code exchange and malformed ID token claims', async () => {
  const storage = memoryStorage();
  const failed = createThinkGrowOidcProvider({
    config: oidcConfig(), storage, dependencies: fakeOidc({ failExchange: true }).dependencies
  });
  const first = await begin(failed, storage);
  await assert.rejects(
    () => callback(failed, first.flowId, '?code=synthetic-code&state=tampered-state'),
    error => error.statusCode === 401 && error.code === 'OIDC_LOGIN_INVALID'
  );
  assert.equal(storage.sessions.size, 0);

  const invalid = createThinkGrowOidcProvider({
    config: oidcConfig(), storage, dependencies: fakeOidc({ invalidToken: true }).dependencies
  });
  const second = await begin(invalid, storage);
  await assert.rejects(
    () => callback(invalid, second.flowId),
    error => error.statusCode === 401 && error.code === 'OIDC_LOGIN_INVALID'
  );
  assert.equal(storage.sessions.size, 0);
});

test('B22 OIDC rejects an expired flow and a reused authorization code', async () => {
  const storage = memoryStorage();
  let current = new Date('2026-10-28T00:00:00.000Z');
  const provider = createThinkGrowOidcProvider({
    config: oidcConfig(),
    storage,
    now: () => current,
    dependencies: fakeOidc({
      claims: { sub: 'synthetic-student', name: '합성 학생', role: 'student', school_id: 'synthetic-school' }
    }).dependencies
  });

  const expired = await begin(provider, storage);
  current = new Date(Date.parse(expired.flow.expiresAt) + 1000);
  await assert.rejects(
    () => callback(provider, expired.flowId),
    error => error.statusCode === 401 && error.code === 'OIDC_LOGIN_INVALID'
  );

  const reused = await begin(provider, storage);
  await callback(provider, reused.flowId);
  assert.equal(storage.sessions.size, 1);
  await assert.rejects(
    () => callback(provider, reused.flowId),
    error => error.statusCode === 401 && error.code === 'OIDC_LOGIN_INVALID'
  );
  assert.equal(storage.sessions.size, 1, 'replayed callback must not create a second session');
});

test('B22 app logout deletes only its own app session and clears the cookie', async () => {
  const storage = memoryStorage();
  const provider = createThinkGrowOidcProvider({
    config: oidcConfig(),
    storage,
    dependencies: fakeOidc({
      claims: { sub: 'synthetic-student', name: '합성 학생', role: 'student', school_id: 'synthetic-school' }
    }).dependencies
  });
  const { flowId } = await begin(provider, storage);
  const result = await callback(provider, flowId);
  const token = sessionToken(result);
  await storage.createAppSession('synthetic-other-session', {
    id: 'synthetic-other', name: '다른 사용자', role: 'student'
  });

  const cookie = await provider.logout({
    headers: { cookie: `${SESSION_COOKIE}=${encodeURIComponent(token)}` }
  });
  assert.match(cookie, /^b22_session=;/);
  assert.match(cookie, /Max-Age=0/);
  assert.equal(await storage.getAppSession(token), null);
  assert.equal((await storage.getAppSession('synthetic-other-session')).id, 'synthetic-other');
});
