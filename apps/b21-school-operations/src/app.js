import { AppError } from './errors.js';
import { accessFor } from './permissions.js';
import { kstMonth, kstToday } from './time.js';
import { parseDateQuery, parseMonthQuery } from './validation.js';
import { createScheduleService } from './domain/schedules.js';
import { createMealService } from './domain/meals.js';
import { createNeisOpenApi } from './domain/neis-openapi.js';
import {
  assertSameOrigin,
  createStaticHandler,
  readJsonBody,
  sendError,
  sendJson,
  sendText,
  setSecurityHeaders
} from './http.js';

function publicAccount(account) {
  return {
    id: account.id,
    name: account.name,
    role: account.role,
    schools: account.schools.map(school => ({ id: school.id, name: school.name }))
  };
}

function publicSession(session) {
  return {
    id: session.userId,
    name: session.name,
    role: session.role,
    schoolIds: session.schoolIds,
    activeSchoolId: session.activeSchoolId,
    schools: session.schools
  };
}

function notAllowed(method) {
  return new AppError(405, 'METHOD_NOT_ALLOWED', `${method} 요청은 지원하지 않습니다.`);
}

/**
 * B21 HTTP 앱. 인증·저장소는 주입된 어댑터만 사용하며, 라우터 자체는
 * 요청의 school_id/role을 권한 근거로 읽지 않는다.
 */
export function createApp({
  config,
  auth,
  store,
  publicDir,
  neisFetchImpl = globalThis.fetch,
  now = () => new Date(),
  logger = console
}) {
  const serveStatic = createStaticHandler(publicDir);
  const schedules = createScheduleService({ store, now });
  const meals = createMealService({ store, now });
  const neis = createNeisOpenApi({ apiKey: config.neis?.apiKey, store, fetchImpl: neisFetchImpl, now });

  async function requireSession(req) {
    const session = await auth.resolve(req);
    if (!session) {
      throw new AppError(401, 'AUTH_REQUIRED', '로그인이 필요합니다.');
    }
    return session;
  }

  async function sessionPayload(session) {
    const access = await accessFor(store, session);
    return {
      signedIn: true,
      user: publicSession(session),
      access,
      today: kstToday(now())
    };
  }

  async function handleAuth(req, res, parts, url) {
    const action = parts[2];

    if (action === 'oidc' && parts[3] === 'start' && req.method === 'GET' && auth.mode === 'thinkgrow_oidc') {
      const result = await auth.start();
      res.statusCode = 302;
      res.setHeader('Location', result.location);
      res.setHeader('Set-Cookie', result.cookie);
      res.setHeader('Cache-Control', 'no-store');
      return res.end();
    }

    if (action === 'oidc' && parts[3] === 'callback' && req.method === 'GET' && auth.mode === 'thinkgrow_oidc') {
      const result = await auth.callback(req, url);
      res.statusCode = 302;
      res.setHeader('Location', '/');
      res.setHeader('Set-Cookie', [result.cookie, result.flowCookie]);
      res.setHeader('Cache-Control', 'no-store');
      return res.end();
    }

    if (action === 'dev-login' && req.method === 'POST') {
      if (auth.mode !== 'development') {
        throw new AppError(503, 'AUTH_NOT_CONFIGURED',
          '운영 로그인이 아직 연결되지 않았습니다. ThinkGrow SSO 연동 설정이 필요합니다.');
      }
      const body = await readJsonBody(req);
      const result = await auth.login({ accountId: body.accountId, schoolId: body.schoolId });
      res.setHeader('Set-Cookie', result.cookie);
      return sendJson(res, 200, await sessionPayload(result.session));
    }

    if (action === 'logout' && req.method === 'POST') {
      const session = await auth.resolve(req);
      const cookie = await auth.logout(session);
      res.setHeader('Set-Cookie', cookie);
      return sendJson(res, 200, { signedIn: false });
    }

    if (action === 'school' && req.method === 'POST') {
      const session = await requireSession(req);
      const body = await readJsonBody(req);
      const updated = await auth.switchSchool(session, String(body.schoolId || ''));
      return sendJson(res, 200, await sessionPayload(updated));
    }

    throw notAllowed(req.method);
  }

  async function handleSchedules(req, res, parts, url) {
    if (parts.length === 2) {
      if (req.method === 'GET') {
        const session = await requireSession(req);
        const access = await accessFor(store, session);
        const month = parseMonthQuery(url.searchParams.get('month')) || kstMonth(now());
        const date = parseDateQuery(url.searchParams.get('date'));
        const items = await schedules.list({ access, month, date });
        return sendJson(res, 200, {
          items,
          month,
          date,
          permissions: { canRead: access.canRead, canWrite: access.canWrite }
        });
      }
      if (req.method === 'POST') {
        const session = await requireSession(req);
        const access = await accessFor(store, session);
        const body = await readJsonBody(req);
        const record = await schedules.create({ access, session, input: body });
        return sendJson(res, 201, { item: record });
      }
      throw notAllowed(req.method);
    }

    if (parts.length === 3) {
      const session = await requireSession(req);
      const access = await accessFor(store, session);
      const id = parts[2];

      if (req.method === 'GET') {
        return sendJson(res, 200, { item: await schedules.get({ access, id }) });
      }
      if (req.method === 'PATCH') {
        const body = await readJsonBody(req);
        const record = await schedules.update({ access, session, id, input: body });
        return sendJson(res, 200, { item: record });
      }
      if (req.method === 'DELETE') {
        return sendJson(res, 200, { result: await schedules.remove({ access, session, id }) });
      }
      throw notAllowed(req.method);
    }

    throw new AppError(404, 'NOT_FOUND', '요청한 경로를 찾을 수 없습니다.');
  }

  async function handleMeals(req, res, parts, url) {
    if (parts.length === 2) {
      if (req.method === 'GET') {
        const session = await requireSession(req);
        const access = await accessFor(store, session);
        const month = parseMonthQuery(url.searchParams.get('month')) || kstMonth(now());
        const date = parseDateQuery(url.searchParams.get('date'));
        const items = await meals.list({ access, month, date });
        return sendJson(res, 200, {
          items,
          month,
          date,
          permissions: { canRead: access.canRead, canWrite: access.canWrite }
        });
      }
      if (req.method === 'POST') {
        const session = await requireSession(req);
        const access = await accessFor(store, session);
        const body = await readJsonBody(req);
        const record = await meals.create({ access, session, input: body });
        return sendJson(res, 201, { item: record });
      }
      throw notAllowed(req.method);
    }

    if (parts.length === 3) {
      const session = await requireSession(req);
      const access = await accessFor(store, session);
      const id = parts[2];

      if (req.method === 'GET') {
        return sendJson(res, 200, { item: await meals.get({ access, id }) });
      }
      if (req.method === 'PATCH') {
        const body = await readJsonBody(req);
        const record = await meals.update({ access, session, id, input: body });
        return sendJson(res, 200, { item: record });
      }
      if (req.method === 'DELETE') {
        return sendJson(res, 200, { result: await meals.remove({ access, session, id }) });
      }
      throw notAllowed(req.method);
    }

    throw new AppError(404, 'NOT_FOUND', '요청한 경로를 찾을 수 없습니다.');
  }

  async function handleNeis(req, res, parts, url) {
    const session = await requireSession(req);
    const access = await accessFor(store, session);
    if (!access.canRead) {
      throw new AppError(403, access.reason || 'READ_NOT_ALLOWED', '이 학교의 나이스 공개자료를 볼 권한이 없습니다.');
    }

    if (parts.length === 3 && parts[2] === 'schools' && req.method === 'GET') {
      const items = await neis.searchSchools({ query: url.searchParams.get('query') });
      return sendJson(res, 200, { items });
    }

    if (parts.length === 3 && parts[2] === 'school' && req.method === 'GET') {
      const item = await neis.getLinkedSchool({ schoolId: access.schoolId });
      return sendJson(res, 200, { item });
    }

    if (parts.length === 3 && parts[2] === 'school' && req.method === 'PUT') {
      if (!access.canWrite) throw new AppError(403, 'WRITE_NOT_ALLOWED', '학교 관리자만 나이스 학교 연결을 변경할 수 있습니다.');
      const body = await readJsonBody(req);
      const item = await neis.linkSchool({
        schoolId: access.schoolId,
        officeCode: body.officeCode,
        schoolCode: body.schoolCode
      });
      return sendJson(res, 200, { item });
    }

    if (parts.length === 3 && parts[2] === 'school-info' && req.method === 'GET') {
      const item = await neis.getSchoolInfo({ schoolId: access.schoolId });
      return sendJson(res, 200, { item });
    }

    if (parts.length === 3 && parts[2] === 'calendar' && req.method === 'GET') {
      const month = parseMonthQuery(url.searchParams.get('month')) || kstMonth(now());
      const items = await neis.getCalendar({ schoolId: access.schoolId, month });
      return sendJson(res, 200, { items, month, source: 'NEIS', checkedAt: now().toISOString() });
    }

    if (parts.length === 3 && parts[2] === 'meals' && req.method === 'GET') {
      const date = parseDateQuery(url.searchParams.get('date')) || kstToday(now());
      const items = await neis.getMeals({ schoolId: access.schoolId, date });
      return sendJson(res, 200, { items, date, source: 'NEIS', checkedAt: now().toISOString() });
    }

    if (parts.length === 3 && parts[2] === 'timetable' && req.method === 'GET') {
      const date = parseDateQuery(url.searchParams.get('date')) || kstToday(now());
      const items = await neis.getTimetable({
        schoolId: access.schoolId,
        date,
        grade: url.searchParams.get('grade'),
        className: url.searchParams.get('class')
      });
      return sendJson(res, 200, { items, date, source: 'NEIS', checkedAt: now().toISOString() });
    }

    throw new AppError(404, 'NOT_FOUND', '요청한 나이스 공개자료 경로를 찾을 수 없습니다.');
  }

  async function handleApi(req, res, url) {
    if (req.method !== 'GET' && req.method !== 'HEAD') {
      assertSameOrigin(req, config);
    }

    const parts = url.pathname.split('/').filter(Boolean);

    if (parts.length === 2 && parts[1] === 'health' && req.method === 'GET') {
      return sendJson(res, 200, {
        ok: true,
        app: config.appId,
        environment: config.environment,
        auth: auth.mode,
        storage: store.mode
      });
    }

    if (parts.length === 2 && parts[1] === 'config' && req.method === 'GET') {
      return sendJson(res, 200, {
        app: config.appId,
        environment: config.environment,
        auth: { mode: auth.mode },
        storage: { mode: store.mode },
        today: kstToday(now()),
        devAccounts: auth.mode === 'development' && config.storage.mode === 'development-file'
          ? auth.accounts.map(publicAccount)
          : []
      });
    }

    if (parts.length === 2 && parts[1] === 'session' && req.method === 'GET') {
      const session = await requireSession(req);
      return sendJson(res, 200, await sessionPayload(session));
    }

    if (parts[1] === 'auth') {
      if (parts.length !== 3 && !(parts.length === 4 && parts[2] === 'oidc')) {
        throw new AppError(404, 'NOT_FOUND', '요청한 API 경로를 찾을 수 없습니다.');
      }
      return handleAuth(req, res, parts, url);
    }
    if (parts[1] === 'schedules') {
      return handleSchedules(req, res, parts, url);
    }
    if (parts[1] === 'meals') {
      return handleMeals(req, res, parts, url);
    }
    if (parts[1] === 'neis') {
      return handleNeis(req, res, parts, url);
    }

    throw new AppError(404, 'NOT_FOUND', '요청한 API 경로를 찾을 수 없습니다.');
  }

  return async function handler(req, res) {
    setSecurityHeaders(res);
    let url;
    try {
      url = new URL(req.url || '/', 'http://localhost');
    } catch {
      return sendText(res, 400, '잘못된 요청 주소입니다.');
    }

    if (url.pathname.startsWith('/api/')) {
      try {
        await handleApi(req, res, url);
      } catch (error) {
        sendError(res, error, logger);
      }
      return;
    }

    try {
      await serveStatic(req, res, url.pathname);
    } catch (error) {
      if (error instanceof AppError && error.status === 404) {
        sendText(res, 404, '파일을 찾을 수 없습니다.');
        return;
      }
      if (error instanceof AppError && error.status === 405) {
        sendText(res, 405, '지원하지 않는 요청 방식입니다.');
        return;
      }
      sendError(res, error, logger);
    }
  };
}
