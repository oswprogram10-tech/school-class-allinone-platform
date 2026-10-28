import assert from 'node:assert/strict';
import { test } from 'node:test';
import { makeClient, startApp } from './support.js';

test('개발 로그인은 HttpOnly Lax 세션 쿠키와 학교 관리자 권한을 돌려준다', async () => {
  const app = await startApp();
  try {
    const client = makeClient(app.base);
    const result = await client.login('admin.alpha');
    assert.equal(result.status, 200);
    assert.equal(result.data.signedIn, true);
    assert.equal(result.data.user.role, 'school_admin');
    assert.equal(result.data.user.activeSchoolId, 'school-alpha');
    assert.deepEqual(result.data.user.schoolIds, ['school-alpha']);
    assert.equal(result.data.access.canRead, true);
    assert.equal(result.data.access.canWrite, true);

    const setCookie = result.setCookies.join('\n');
    assert.match(setCookie, /HttpOnly/);
    assert.match(setCookie, /SameSite=Lax/);
    assert.match(setCookie, /Max-Age=28800/);
    assert.doesNotMatch(setCookie, /Secure/);

    const session = await client.request('/api/session');
    assert.equal(session.status, 200);
    assert.equal(session.data.user.id, 'admin.alpha');
  } finally {
    await app.close();
  }
});

test('세션 쿠키 없이 보호된 API를 부르면 401 AUTH_REQUIRED', async () => {
  const app = await startApp();
  try {
    const client = makeClient(app.base);
    for (const path of ['/api/session', '/api/schedules', '/api/meals']) {
      const result = await client.request(path);
      assert.equal(result.status, 401, path);
      assert.equal(result.data.error.code, 'AUTH_REQUIRED', path);
    }
  } finally {
    await app.close();
  }
});

test('로그아웃은 서버 세션과 쿠키를 지운다', async () => {
  const app = await startApp();
  try {
    const client = makeClient(app.base);
    await client.login('admin.alpha');
    assert.notEqual(client.cookie, '');

    const logout = await client.request('/api/auth/logout', { method: 'POST', body: {} });
    assert.equal(logout.status, 200);
    assert.equal(logout.data.signedIn, false);
    assert.equal(client.cookie, '');
    assert.match(logout.setCookies.join('\n'), /Max-Age=0/);

    const session = await client.request('/api/session');
    assert.equal(session.status, 401);
  } finally {
    await app.close();
  }
});

test('여러 학교 관리자는 소속 학교 사이에서만 전환할 수 있다', async () => {
  const app = await startApp();
  try {
    const client = makeClient(app.base);
    const login = await client.login('admin.multi');
    assert.deepEqual(login.data.user.schoolIds.sort(), ['school-alpha', 'school-beta']);
    assert.equal(login.data.user.activeSchoolId, 'school-alpha');

    const toBeta = await client.request('/api/auth/school', {
      method: 'POST',
      body: { schoolId: 'school-beta' }
    });
    assert.equal(toBeta.status, 200);
    assert.equal(toBeta.data.user.activeSchoolId, 'school-beta');

    const toAlpha = await client.request('/api/auth/school', {
      method: 'POST',
      body: { schoolId: 'school-alpha' }
    });
    assert.equal(toAlpha.status, 200);
    assert.equal(toAlpha.data.user.activeSchoolId, 'school-alpha');

    const toGamma = await client.request('/api/auth/school', {
      method: 'POST',
      body: { schoolId: 'school-gamma' }
    });
    assert.equal(toGamma.status, 403);
    assert.equal(toGamma.data.error.code, 'SCHOOL_NOT_ALLOWED');
  } finally {
    await app.close();
  }
});

test('알 수 없는 개발 계정과 다른 학교 지정은 거부된다', async () => {
  const app = await startApp();
  try {
    const client = makeClient(app.base);
    const unknown = await client.login('admin.unknown');
    assert.equal(unknown.status, 400);
    assert.equal(unknown.data.error.code, 'UNKNOWN_DEV_ACCOUNT');

    const wrongSchool = await client.login('admin.alpha', 'school-beta');
    assert.equal(wrongSchool.status, 403);
    assert.equal(wrongSchool.data.error.code, 'SCHOOL_NOT_ALLOWED');
  } finally {
    await app.close();
  }
});

test('위임 없는 교직원은 읽기 권한도 얻지 못한다', async () => {
  const app = await startApp();
  try {
    const client = makeClient(app.base);
    const login = await client.login('staff.alpha');
    assert.equal(login.status, 200);
    assert.equal(login.data.user.role, 'staff');
    assert.equal(login.data.access.canRead, false);
    assert.equal(login.data.access.canWrite, false);
    assert.equal(login.data.access.reason, 'STAFF_NOT_DELEGATED');

    const list = await client.request('/api/schedules?month=2026-10');
    assert.equal(list.status, 403);
    assert.equal(list.data.error.code, 'STAFF_NOT_DELEGATED');
  } finally {
    await app.close();
  }
});

test('세션은 8시간이 지나면 만료되고 서버에서도 제거된다', async () => {
  let clock = new Date('2026-10-28T00:00:00.000Z');
  const app = await startApp({ now: () => clock });
  try {
    const client = makeClient(app.base);
    await client.login('admin.alpha');
    const token = client.cookie.slice('b21_session='.length);
    assert.ok(token);
    assert.ok(await app.store.getSession(token));

    clock = new Date('2026-10-28T07:59:59.000Z');
    assert.equal((await client.request('/api/session')).status, 200);

    clock = new Date('2026-10-28T08:00:01.000Z');
    assert.equal((await client.request('/api/session')).status, 401);
    assert.equal(await app.store.getSession(token), null);
  } finally {
    await app.close();
  }
});

test('만료 시각이 잘못된 세션은 허용하지 않고 제거한다', async () => {
  const app = await startApp();
  try {
    const client = makeClient(app.base);
    await client.login('admin.alpha');
    const token = client.cookie.slice('b21_session='.length);
    const session = await app.store.getSession(token);
    await app.store.updateSession({ ...session, expiresAt: 'not-a-date' });

    const result = await client.request('/api/session');
    assert.equal(result.status, 401);
    assert.equal(await app.store.getSession(token), null);
  } finally {
    await app.close();
  }
});

test('환경 변수가 비어 있으면 개발 인증·저장소 없이 503으로 닫힌다', async () => {
  const app = await startApp({
    env: { B21_ENV: '', B21_DEV_AUTH: '', B21_DEV_STORAGE: '' }
  });
  try {
    const client = makeClient(app.base);
    assert.equal(app.config.environment, 'production');
    assert.equal(app.auth.mode, 'not_configured');
    assert.equal(app.store.mode, 'not_configured');

    const health = await client.request('/api/health');
    assert.equal(health.status, 200);
    assert.equal(health.data.auth, 'not_configured');
    assert.equal(health.data.storage, 'not_configured');

    const config = await client.request('/api/config');
    assert.equal(config.status, 200);
    assert.deepEqual(config.data.devAccounts, []);
    assert.equal(config.data.auth.mode, 'not_configured');
    assert.equal(config.data.storage.mode, 'not_configured');

    const devLogin = await client.login('admin.alpha');
    assert.equal(devLogin.status, 503);
    assert.equal(devLogin.data.error.code, 'AUTH_NOT_CONFIGURED');
    assert.equal(devLogin.setCookies.length, 0);

    for (const path of ['/api/session', '/api/schedules', '/api/meals']) {
      const result = await client.request(path);
      assert.equal(result.status, 503, path);
      assert.equal(result.data.error.code, 'AUTH_NOT_CONFIGURED', path);
    }

    const create = await client.request('/api/schedules', {
      method: 'POST',
      body: { title: '차단되어야 하는 일정', date: '2026-10-28' }
    });
    assert.equal(create.status, 503);
    assert.equal(create.data.error.code, 'AUTH_NOT_CONFIGURED');
  } finally {
    await app.close();
  }
});

test('개발용 플래그가 일부만 있으면 부족한 쪽에서 503으로 닫힌다', async () => {
  const authOnly = await startApp({
    env: { B21_ENV: 'development', B21_DEV_AUTH: '1', B21_DEV_STORAGE: '' }
  });
  try {
    assert.equal(authOnly.auth.mode, 'development');
    assert.equal(authOnly.store.mode, 'not_configured');
    const client = makeClient(authOnly.base);
    const authOnlyConfig = await client.request('/api/config');
    assert.equal(authOnlyConfig.status, 200);
    assert.deepEqual(authOnlyConfig.data.devAccounts, []);
    const login = await client.login('admin.alpha');
    assert.equal(login.status, 503);
    assert.equal(login.data.error.code, 'STORAGE_NOT_CONFIGURED');
    assert.equal(login.setCookies.length, 0);
  } finally {
    await authOnly.close();
  }

  const storageOnly = await startApp({
    env: { B21_ENV: 'development', B21_DEV_AUTH: '', B21_DEV_STORAGE: 'file' }
  });
  try {
    const client = makeClient(storageOnly.base);
    assert.equal(storageOnly.auth.mode, 'not_configured');
    assert.equal(storageOnly.config.storage.mode, 'development-file');
    const login = await client.login('admin.alpha');
    assert.equal(login.status, 503);
    assert.equal(login.data.error.code, 'AUTH_NOT_CONFIGURED');
    const list = await client.request('/api/schedules');
    assert.equal(list.status, 503);
    assert.equal(list.data.error.code, 'AUTH_NOT_CONFIGURED');
  } finally {
    await storageOnly.close();
  }
});

test('운영 모드에서는 모든 개발용 플래그를 무시하고 503으로 닫는다', async () => {
  const app = await startApp({
    env: {
      B21_ENV: 'production',
      B21_DEV_AUTH: '1',
      B21_DEV_STORAGE: 'file',
      B21_DEV_DATA_FILE: 'should-not-be-used.json',
      B21_DEV_DELEGATED_STAFF: 'staff.delegated'
    }
  });
  try {
    const client = makeClient(app.base);
    assert.equal(app.auth.mode, 'not_configured');
    assert.equal(app.store.mode, 'not_configured');
    assert.deepEqual(app.config.devDelegatedStaff, []);

    const health = await client.request('/api/health');
    assert.equal(health.status, 200);
    assert.equal(health.data.auth, 'not_configured');
    assert.equal(health.data.storage, 'not_configured');

    const config = await client.request('/api/config');
    assert.equal(config.status, 200);
    assert.deepEqual(config.data.devAccounts, []);
    assert.equal(config.data.environment, 'production');

    const devLogin = await client.login('admin.alpha');
    assert.equal(devLogin.status, 503);
    assert.equal(devLogin.data.error.code, 'AUTH_NOT_CONFIGURED');
    assert.equal(devLogin.setCookies.length, 0);

    for (const path of ['/api/session', '/api/schedules', '/api/meals']) {
      const result = await client.request(path);
      assert.equal(result.status, 503, path);
      assert.equal(result.data.error.code, 'AUTH_NOT_CONFIGURED', path);
    }

    const create = await client.request('/api/schedules', {
      method: 'POST',
      body: { title: '차단되어야 하는 일정', date: '2026-10-28' }
    });
    assert.equal(create.status, 503);
    assert.equal(create.data.error.code, 'AUTH_NOT_CONFIGURED');
  } finally {
    await app.close();
  }
});

test('지원하지 않는 환경 이름은 서버 시작 전에 거부된다', async () => {
  await assert.rejects(
    startApp({ env: { B21_ENV: 'staging' } }),
    /B21_ENV "staging"/
  );
});
