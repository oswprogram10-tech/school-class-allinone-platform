import { randomBytes } from 'node:crypto';
import { AppError } from '../errors.js';
import { clearSessionCookie, parseCookies, SESSION_COOKIE, sessionCookie } from './cookies.js';
import { DEV_ACCOUNTS, findDevAccount } from './dev-accounts.js';

/**
 * 개발용 쿠키 세션 인증. config.auth.mode === 'development'일 때만 생성된다.
 * 사용자·역할·학교는 계정 정의와 서버 세션에서만 결정하며, 요청 본문이나
 * 쿼리의 school_id/role을 권한 근거로 사용하지 않는다.
 */
export function createDevAuth({ store, config, accounts = DEV_ACCOUNTS, now = () => new Date() }) {
  const accountsById = new Map(accounts.map(item => [item.id, item]));

  async function resolve(req) {
    const token = parseCookies(req.headers.cookie || '')[SESSION_COOKIE];
    if (!token) return null;
    const session = await store.getSession(token);
    if (!session) return null;
    const expiresAt = Date.parse(session.expiresAt);
    if (!Number.isFinite(expiresAt) || expiresAt <= now().getTime()) {
      await store.deleteSession(token);
      return null;
    }
    return session;
  }

  async function login({ accountId, schoolId } = {}) {
    const account = findDevAccount(accountId) || accountsById.get(String(accountId || '').trim()) || null;
    if (!account) {
      throw new AppError(400, 'UNKNOWN_DEV_ACCOUNT', '개발용 계정을 선택해 주세요.');
    }
    let active = account.schools[0];
    if (schoolId) {
      active = account.schools.find(school => school.id === schoolId) || null;
      if (!active) {
        throw new AppError(403, 'SCHOOL_NOT_ALLOWED', '이 계정에 허용되지 않은 학교입니다.');
      }
    }

    const createdAt = now();
    const session = {
      token: randomBytes(32).toString('base64url'),
      userId: account.id,
      name: account.name,
      role: account.role,
      schoolIds: account.schools.map(school => school.id),
      schools: account.schools.map(school => ({ ...school })),
      activeSchoolId: active.id,
      createdAt: createdAt.toISOString(),
      expiresAt: new Date(createdAt.getTime() + config.sessionSeconds * 1000).toISOString()
    };
    await store.createSession(session);
    return {
      session,
      cookie: sessionCookie(session.token, {
        maxAge: config.sessionSeconds,
        secure: config.production
      })
    };
  }

  async function switchSchool(session, schoolId) {
    const target = session.schools.find(school => school.id === schoolId) || null;
    if (!target) {
      throw new AppError(403, 'SCHOOL_NOT_ALLOWED', '이 계정에 허용되지 않은 학교입니다.');
    }
    const updated = { ...session, activeSchoolId: target.id };
    await store.updateSession(updated);
    return updated;
  }

  async function logout(session) {
    if (session) await store.deleteSession(session.token);
    return clearSessionCookie({ secure: config.production });
  }

  return {
    mode: 'development',
    accounts,
    resolve,
    login,
    switchSchool,
    logout
  };
}
