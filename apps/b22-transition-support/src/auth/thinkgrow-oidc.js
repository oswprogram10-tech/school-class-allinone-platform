const crypto = require('node:crypto');
const {fetchSourceRoster} = require('./source-roster');
const {
  authorizationCodeGrant, buildAuthorizationUrl, calculatePKCECodeChallenge,
  ClientSecretBasic, discovery, randomNonce, randomState
} = require('openid-client');

const FLOW_COOKIE = 'b22_oidc_flow';
const SESSION_COOKIE = 'b22_session';
const FLOW_SECONDS = 300;
const SESSION_SECONDS = 8 * 60 * 60;

function parseCookies(header = '') {
  const result = {};
  for (const part of String(header).split(';')) {
    const index = part.indexOf('=');
    if (index < 1) continue;
    const key = part.slice(0, index).trim();
    try { result[key] = decodeURIComponent(part.slice(index + 1).trim()); }
    catch { result[key] = part.slice(index + 1).trim(); }
  }
  return result;
}

function makeCookie(name, value, maxAge) {
  return `${name}=${encodeURIComponent(value)}; Path=/; HttpOnly; SameSite=Lax; Secure; Max-Age=${maxAge}`;
}

function clearCookie(name) {
  return `${name}=; Path=/; HttpOnly; SameSite=Lax; Secure; Max-Age=0; Expires=Thu, 01 Jan 1970 00:00:00 GMT`;
}

function invalid(message = 'ThinkGrow 로그인 응답을 확인하지 못했습니다. 다시 시도해 주세요.') {
  const error = new Error(message); error.statusCode = 401; error.code = 'OIDC_LOGIN_INVALID'; return error;
}

function createThinkGrowOidcProvider({ config, storage, now = () => new Date(), dependencies = {} }) {
  const discover = dependencies.discovery || discovery;
  const buildUrl = dependencies.buildAuthorizationUrl || buildAuthorizationUrl;
  const exchange = dependencies.authorizationCodeGrant || authorizationCodeGrant;
  const challengeFor = dependencies.calculatePKCECodeChallenge || calculatePKCECodeChallenge;
  const newState = dependencies.randomState || randomState;
  const newNonce = dependencies.randomNonce || randomNonce;
  let clientPromise;
  const getClient = () => clientPromise ||= discover(
    new URL(config.oidc.issuer),
    config.oidc.clientId,
    { redirect_uris: [config.oidc.redirectUri], response_types: ['code'], token_endpoint_auth_method: 'client_secret_basic' },
    ClientSecretBasic(config.oidc.clientSecret)
  );

  async function start() {
    const client = await getClient();
    const flowId = crypto.randomBytes(32).toString('base64url');
    const state = newState();
    const nonce = newNonce();
    const verifier = crypto.randomBytes(32).toString('base64url');
    const challenge = await challengeFor(verifier);
    const created = now();
    await storage.createAuthFlow({ id: flowId, state, nonce, verifier,
      createdAt: created.toISOString(), expiresAt: new Date(created.getTime() + FLOW_SECONDS * 1000).toISOString() });
    const target = buildUrl(client, {
      redirect_uri: config.oidc.redirectUri, response_type: 'code', scope: 'openid profile',
      state, nonce, code_challenge: challenge, code_challenge_method: 'S256'
    });
    return { location: target.href, cookie: makeCookie(FLOW_COOKIE, flowId, FLOW_SECONDS) };
  }

  async function callback(req, url) {
    const flowId = parseCookies(req.headers.cookie)[FLOW_COOKIE];
    if (!flowId || url.searchParams.has('error')) throw invalid();
    const flow = await storage.consumeAuthFlow(flowId);
    if (!flow) throw invalid('로그인 요청이 만료되었습니다. 다시 시작해 주세요.');
    const flowExpiry = flow.expiresAt?.toDate ? flow.expiresAt.toDate().getTime() : Date.parse(flow.expiresAt);
    if (!Number.isFinite(flowExpiry) || flowExpiry <= now().getTime()) {
      throw invalid('로그인 요청이 만료되었습니다. 다시 시작해 주세요.');
    }
    const client = await getClient();
    const callbackUrl = new URL(config.oidc.redirectUri);
    callbackUrl.search = url.search;
    let tokens;
    try {
      tokens = await exchange(client, callbackUrl, {
        pkceCodeVerifier: flow.verifier, expectedState: flow.state, expectedNonce: flow.nonce
      });
    } catch { throw invalid(); }
    let claims;
    try { claims = tokens.claims(); } catch { throw invalid(); }
    if (typeof claims.sub !== 'string' || !claims.sub || typeof claims.name !== 'string' || !claims.name) throw invalid();
    let role;
    if (claims.role === 'teacher') role = 'staff';
    else if (claims.role === 'student') role = 'student';
    else throw Object.assign(invalid('B22은 ThinkGrow 교사 또는 학생 계정으로 이용할 수 있습니다.'), { statusCode: 403, code: 'OIDC_ROLE_NOT_ALLOWED' });
    const sessionToken = crypto.randomBytes(32).toString('base64url');
    const issued = now();
    const user = { id: claims.sub, name: claims.name, role,
      ...(typeof claims.school_id === 'string' && claims.school_id ? { school_id: claims.school_id } : {}) };
    if (role === 'staff') {
      const classes = await (dependencies.fetchSourceRoster || fetchSourceRoster)(config.oidc.issuer, tokens.access_token, claims.sub);
      user.roster_snapshot = {classes, expires_at: new Date(issued.getTime() + FLOW_SECONDS * 1000).toISOString()};
    }
    user.identity_source = 'thinkgrow_oidc';
    await storage.createAppSession(sessionToken, { ...user,
      created_at: issued.toISOString(), expires_at: new Date(issued.getTime() + SESSION_SECONDS * 1000).toISOString() });
    return { cookie: makeCookie(SESSION_COOKIE, sessionToken, SESSION_SECONDS), flowCookie: clearCookie(FLOW_COOKIE) };
  }

  async function authenticateUser(req) {
    const token = parseCookies(req.headers?.cookie)[SESSION_COOKIE];
    if (!token) return null;
    const session = await storage.getAppSession(token);
    if (!session) return null;
    const expiry = Date.parse(session.expires_at);
    if (!Number.isFinite(expiry) || expiry <= now().getTime()) {
      await storage.deleteAppSession(token); return null;
    }
    return { id: session.id, name: session.name, role: session.role,
      identity_source: 'thinkgrow_oidc',
      ...(session.role === 'staff' ? {roster_snapshot: session.roster_snapshot} : {}),
      ...(session.school_id ? { school_id: session.school_id } : {}) };
  }

  async function logout(req) {
    const token = parseCookies(req.headers?.cookie)[SESSION_COOKIE];
    if (token) await storage.deleteAppSession(token);
    return clearCookie(SESSION_COOKIE);
  }

  return { mode: 'thinkgrow_oidc', start, callback, authenticateUser, logout,
    async createSession() { throw new Error('OIDC direct session creation is not allowed.'); },
    async revokeSession(token) { return storage.deleteAppSession(token); } };
}

module.exports = { createThinkGrowOidcProvider, B22_SESSION_COOKIE: SESSION_COOKIE };
