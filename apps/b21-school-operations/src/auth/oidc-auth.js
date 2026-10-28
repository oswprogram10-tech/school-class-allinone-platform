import { randomBytes } from 'node:crypto';
import {
  authorizationCodeGrant, buildAuthorizationUrl, calculatePKCECodeChallenge,
  ClientSecretBasic, discovery, randomNonce, randomState
} from 'openid-client';
import { AppError } from '../errors.js';
import { clearSessionCookie, parseCookies, SESSION_COOKIE, sessionCookie } from './cookies.js';

const FLOW_COOKIE = 'b21_oidc_flow';
const FLOW_SECONDS = 300;

function cookie(token, { maxAge, secure, name = FLOW_COOKIE }) {
  return `${name}=${encodeURIComponent(token)}; Path=/; HttpOnly; SameSite=Lax; Max-Age=${maxAge}${secure ? '; Secure' : ''}`;
}

function clearFlowCookie(secure) {
  return `${FLOW_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0; Expires=Thu, 01 Jan 1970 00:00:00 GMT${secure ? '; Secure' : ''}`;
}

function getClaims(tokenSet) {
  try { return tokenSet.claims(); }
  catch { throw new AppError(401, 'OIDC_TOKEN_INVALID', 'ThinkGrow 로그인 확인을 완료하지 못했습니다. 다시 시도해 주세요.'); }
}

export async function createOidcAuth({
  config, store, now = () => new Date(),
  // Only tests supply these. Production always uses the openid-client defaults.
  dependencies = {}
}) {
  if (config.auth.mode !== 'thinkgrow_oidc') throw new Error('B21 OIDC is not configured');
  const discover = dependencies.discovery || discovery;
  const buildUrl = dependencies.buildAuthorizationUrl || buildAuthorizationUrl;
  const exchange = dependencies.authorizationCodeGrant || authorizationCodeGrant;
  const challengeFor = dependencies.calculatePKCECodeChallenge || calculatePKCECodeChallenge;
  const newState = dependencies.randomState || randomState;
  const newNonce = dependencies.randomNonce || randomNonce;
  let clientPromise;
  const getClient = () => clientPromise ||= discover(
    new URL(config.auth.issuer),
    config.auth.clientId,
    { redirect_uris: [config.auth.redirectUri], response_types: ['code'], token_endpoint_auth_method: 'client_secret_basic' },
    ClientSecretBasic(config.auth.clientSecret)
  );

  async function resolve(req) {
    const token = parseCookies(req.headers.cookie || '')[SESSION_COOKIE];
    if (!token) return null;
    const session = await store.getSession(token);
    if (!session) return null;
    if (!Number.isFinite(Date.parse(session.expiresAt)) || Date.parse(session.expiresAt) <= now().getTime()) {
      await store.deleteSession(token);
      return null;
    }
    return session;
  }

  async function start() {
    const client = await getClient();
    const flowId = randomBytes(32).toString('base64url');
    const state = newState();
    const nonce = newNonce();
    const verifier = randomBytes(32).toString('base64url');
    const challenge = await challengeFor(verifier);
    const issuedAt = now();
    await store.createAuthFlow({
      id: flowId, state, nonce, verifier,
      createdAt: issuedAt.toISOString(),
      expiresAt: new Date(issuedAt.getTime() + FLOW_SECONDS * 1000).toISOString()
    });
    const target = buildUrl(client, {
      redirect_uri: config.auth.redirectUri,
      response_type: 'code',
      scope: 'openid profile',
      state,
      nonce,
      code_challenge: challenge,
      code_challenge_method: 'S256'
    });
    return { location: target.href, cookie: cookie(flowId, { maxAge: FLOW_SECONDS, secure: true }) };
  }

  async function callback(req, url) {
    const client = await getClient();
    const flowId = parseCookies(req.headers.cookie || '')[FLOW_COOKIE];
    if (!flowId || url.searchParams.has('error')) throw new AppError(401, 'OIDC_LOGIN_FAILED', 'ThinkGrow 로그인을 완료하지 못했습니다. 다시 시도해 주세요.');
    const flow = await store.consumeAuthFlow(flowId);
    if (!flow) throw new AppError(401, 'OIDC_FLOW_EXPIRED', '로그인 요청이 만료되었습니다. 다시 시도해 주세요.');
    const flowExpiry = flow.expiresAt?.toDate ? flow.expiresAt.toDate().getTime() : Date.parse(flow.expiresAt);
    if (!Number.isFinite(flowExpiry) || flowExpiry <= now().getTime()) {
      throw new AppError(401, 'OIDC_FLOW_EXPIRED', '로그인 요청이 만료되었습니다. 다시 시도해 주세요.');
    }
    let tokens;
    try {
      const callbackUrl = new URL(config.auth.redirectUri);
      callbackUrl.search = url.search;
      tokens = await exchange(client, callbackUrl, {
        pkceCodeVerifier: flow.verifier,
        expectedState: flow.state,
        expectedNonce: flow.nonce
      });
    } catch {
      throw new AppError(401, 'OIDC_CALLBACK_INVALID', '로그인 응답을 확인하지 못했습니다. 다시 시도해 주세요.');
    }
    const claims = getClaims(tokens);
    if (claims.role !== 'school_admin' || typeof claims.sub !== 'string' || !claims.sub
        || typeof claims.name !== 'string' || !claims.name) {
      throw new AppError(403, 'OIDC_ROLE_NOT_ALLOWED', 'B21은 활성 학교 소속 학교 관리자만 이용할 수 있습니다.');
    }
    const schoolId = typeof claims.school_id === 'string' ? claims.school_id : '';
    if (!schoolId) throw new AppError(403, 'OIDC_SCHOOL_REQUIRED', '활성 학교 소속을 확인한 뒤 이용해 주세요.');
    const issuedAt = now();
    const session = {
      token: randomBytes(32).toString('base64url'),
      userId: claims.sub,
      name: claims.name,
      role: 'school_admin',
      schoolIds: [schoolId],
      schools: [{ id: schoolId, name: '' }],
      activeSchoolId: schoolId,
      createdAt: issuedAt.toISOString(),
      expiresAt: new Date(issuedAt.getTime() + config.sessionSeconds * 1000).toISOString()
    };
    await store.createSession(session);
    return {
      cookie: sessionCookie(session.token, { maxAge: config.sessionSeconds, secure: true }),
      flowCookie: clearFlowCookie(true)
    };
  }

  async function logout(session) {
    if (session) await store.deleteSession(session.token);
    return clearSessionCookie({ secure: true });
  }

  return {
    mode: 'thinkgrow_oidc',
    accounts: [],
    resolve,
    start,
    callback,
    logout,
    async switchSchool() { throw new AppError(403, 'SCHOOL_SWITCH_DISABLED', '학교 변경은 ThinkGrow에서 다시 인증해 주세요.'); }
  };
}
