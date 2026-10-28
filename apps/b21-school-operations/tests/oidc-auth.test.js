import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createOidcAuth } from '../src/auth/oidc-auth.js';

const REDIRECT = 'https://b21-school-operations-example.run.app/api/auth/oidc/callback';
const FLOW_COOKIE = 'b21_oidc_flow';
const SESSION_COOKIE = 'b21_session';

function oidcConfig() {
  return {
    sessionSeconds: 8 * 60 * 60,
    auth: Object.freeze({
      mode: 'thinkgrow_oidc',
      issuer: 'https://schoolclassscorecheck.web.app/api/oidc',
      clientId: 'synthetic-b21-client',
      clientSecret: 'synthetic-secret',
      redirectUri: REDIRECT
    })
  };
}

function memoryStore() {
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
    async createSession(session) {
      sessions.set(session.token, { ...session });
      return session;
    },
    async getSession(token) {
      const session = sessions.get(token);
      return session ? { ...session } : null;
    },
    async deleteSession(token) {
      return sessions.delete(token);
    }
  };
}

function fakeOidc({ claims = null, failExchange = false, invalidToken = false } = {}) {
  const calls = { authorization: [], exchange: [] };
  const dependencies = {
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

async function begin(auth, store) {
  const started = await auth.start();
  const flowId = decodeURIComponent(started.cookie.split(';')[0].split('=')[1]);
  return { started, flowId, flow: store.flows.get(flowId) };
}

function callback(auth, flowId, query = '?code=synthetic-code&state=synthetic-state') {
  return auth.callback(
    { headers: flowId ? { cookie: flowCookie(flowId) } : {} },
    new URL(REDIRECT + query)
  );
}

function sessionToken(result) {
  return decodeURIComponent(result.cookie.split(';')[0].slice(SESSION_COOKIE.length + 1));
}

test('B21 callback accepts a real Firestore Timestamp-shaped expiry', async () => {
  const store=memoryStore(), {dependencies}=fakeOidc({claims:{sub:'synthetic-admin',name:'합성 관리자',role:'school_admin',school_id:'synthetic-school'}});
  const auth=await createOidcAuth({config:oidcConfig(),store,dependencies});
  const {flowId}=await begin(auth,store);
  store.flows.get(flowId).expiresAt={toDate:()=>new Date(Date.now()+60000)};
  const result=await callback(auth,flowId);
  assert.match(result.cookie,/b21_session=/);
});

test('B21 OIDC start stores a single-use flow and sends exact PKCE authorization parameters', async () => {
  const { calls, dependencies } = fakeOidc();
  const store = memoryStore();
  const auth = await createOidcAuth({
    config: oidcConfig(),
    store,
    now: () => new Date('2026-10-28T00:00:00.000Z'),
    dependencies
  });

  const { started, flow } = await begin(auth, store);
  assert.equal(store.flows.size, 1);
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

test('B21 OIDC callback exchanges the code back-channel and issues an admin-only app session', async () => {
  let current = new Date('2026-10-28T00:00:00.000Z');
  const { calls, dependencies } = fakeOidc({
    claims: {
      sub: 'synthetic-admin', name: '합성 관리자', role: 'school_admin',
      school_id: 'synthetic-school'
    }
  });
  const store = memoryStore();
  const auth = await createOidcAuth({ config: oidcConfig(), store, now: () => current, dependencies });
  const { flowId, flow } = await begin(auth, store);

  const result = await callback(auth, flowId);
  assert.equal(calls.exchange.length, 1);
  assert.equal(calls.exchange[0].callbackUrl.origin + calls.exchange[0].callbackUrl.pathname, REDIRECT);
  assert.equal(calls.exchange[0].checks.pkceCodeVerifier, flow.verifier);
  assert.equal(calls.exchange[0].checks.expectedState, flow.state);
  assert.equal(calls.exchange[0].checks.expectedNonce, flow.nonce);
  assert.equal(store.flows.size, 0, 'authorization flow must be consumed once');
  assert.match(result.cookie, /^b21_session=/);
  assert.match(result.cookie, /HttpOnly/);
  assert.match(result.cookie, /SameSite=Lax/);
  assert.match(result.cookie, /Secure/);
  assert.match(result.cookie, /Max-Age=28800/);
  assert.match(result.flowCookie, /Max-Age=0/);

  const token = sessionToken(result);
  const session = await store.getSession(token);
  assert.equal(session.userId, 'synthetic-admin');
  assert.equal(session.name, '합성 관리자');
  assert.equal(session.role, 'school_admin');
  assert.deepEqual(session.schoolIds, ['synthetic-school']);
  assert.equal(session.activeSchoolId, 'synthetic-school');

  const resolved = await auth.resolve({ headers: { cookie: `${SESSION_COOKIE}=${encodeURIComponent(token)}` } });
  assert.equal(resolved.role, 'school_admin');

  current = new Date('2026-10-28T08:00:01.000Z');
  assert.equal(await auth.resolve({ headers: { cookie: `${SESSION_COOKIE}=${encodeURIComponent(token)}` } }), null);
  assert.equal(await store.getSession(token), null, 'expired session must be deleted');
});

test('B21 OIDC rejects teacher, student, and missing-school claims without creating a session', async () => {
  const store = memoryStore();
  let claims = {
    sub: 'synthetic-teacher', name: '합성 교사', role: 'teacher',
    school_id: 'synthetic-school'
  };
  const { dependencies } = fakeOidc();
  dependencies.authorizationCodeGrant = async () => ({ claims: () => claims });
  const auth = await createOidcAuth({ config: oidcConfig(), store, dependencies });

  for (const value of [
    claims,
    { ...claims, role: 'student' },
    { ...claims, role: 'school_admin', school_id: undefined }
  ]) {
    const { flowId } = await begin(auth, store);
    claims = value;
    await assert.rejects(
      () => callback(auth, flowId),
      error => error.status === 403
        && error.code === (value.role === 'school_admin' ? 'OIDC_SCHOOL_REQUIRED' : 'OIDC_ROLE_NOT_ALLOWED')
    );
    assert.equal(store.sessions.size, 0);
  }
});

test('B21 OIDC rejects a callback without its flow cookie or with an IdP error', async () => {
  const { dependencies } = fakeOidc();
  const store = memoryStore();
  const auth = await createOidcAuth({ config: oidcConfig(), store, dependencies });

  await assert.rejects(
    () => callback(auth, ''),
    error => error.status === 401 && error.code === 'OIDC_LOGIN_FAILED'
  );

  const { flowId } = await begin(auth, store);
  await assert.rejects(
    () => callback(auth, flowId, '?error=access_denied&state=synthetic-state'),
    error => error.status === 401 && error.code === 'OIDC_LOGIN_FAILED'
  );
  assert.equal(store.flows.size, 1, 'error response must not consume the stored flow');
});

test('B21 OIDC rejects invalid state/code exchange and malformed ID token claims', async () => {
  const store = memoryStore();
  const failed = await createOidcAuth({
    config: oidcConfig(), store, dependencies: fakeOidc({ failExchange: true }).dependencies
  });
  const first = await begin(failed, store);
  await assert.rejects(
    () => callback(failed, first.flowId, '?code=synthetic-code&state=tampered-state'),
    error => error.status === 401 && error.code === 'OIDC_CALLBACK_INVALID'
  );
  assert.equal(store.sessions.size, 0);

  const invalid = await createOidcAuth({
    config: oidcConfig(), store, dependencies: fakeOidc({ invalidToken: true }).dependencies
  });
  const second = await begin(invalid, store);
  await assert.rejects(
    () => callback(invalid, second.flowId),
    error => error.status === 401 && error.code === 'OIDC_TOKEN_INVALID'
  );
  assert.equal(store.sessions.size, 0);
});

test('B21 OIDC rejects an expired flow and a reused authorization code', async () => {
  const store = memoryStore();
  let current = new Date('2026-10-28T00:00:00.000Z');
  const auth = await createOidcAuth({
    config: oidcConfig(),
    store,
    now: () => current,
    dependencies: fakeOidc({
      claims: { sub: 'synthetic-admin', name: '합성 관리자', role: 'school_admin', school_id: 'synthetic-school' }
    }).dependencies
  });

  const expired = await begin(auth, store);
  current = new Date(Date.parse(expired.flow.expiresAt) + 1000);
  await assert.rejects(
    () => callback(auth, expired.flowId),
    error => error.status === 401 && error.code === 'OIDC_FLOW_EXPIRED'
  );

  const reused = await begin(auth, store);
  await callback(auth, reused.flowId);
  assert.equal(store.sessions.size, 1);
  await assert.rejects(
    () => callback(auth, reused.flowId),
    error => error.status === 401 && error.code === 'OIDC_FLOW_EXPIRED'
  );
  assert.equal(store.sessions.size, 1, 'replayed callback must not create a second session');
});

test('B21 app logout deletes only its own app session and clears the cookie', async () => {
  const store = memoryStore();
  const auth = await createOidcAuth({
    config: oidcConfig(),
    store,
    dependencies: fakeOidc({
      claims: { sub: 'synthetic-admin', name: '합성 관리자', role: 'school_admin', school_id: 'synthetic-school' }
    }).dependencies
  });
  const { flowId } = await begin(auth, store);
  const result = await callback(auth, flowId);
  const token = sessionToken(result);
  const session = await store.getSession(token);
  const other = { ...session, token: 'synthetic-other-session' };
  await store.createSession(other);

  const cookie = await auth.logout(session);
  assert.match(cookie, /^b21_session=;/);
  assert.match(cookie, /Max-Age=0/);
  assert.equal(await store.getSession(token), null);
  assert.equal((await store.getSession(other.token)).token, 'synthetic-other-session');
});
