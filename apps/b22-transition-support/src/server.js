/**
 * B22 Transition Support Standalone HTTP Server
 *
 * Provides REST API and static asset serving with:
 * - Safe defaults: Production mode by default; fail-closed behavior when unconfigured.
 * - Development-restricted mock authentication: Mock endpoints are ONLY accessible when
 *   B22_ENV=development AND B22_ENABLE_MOCK_AUTH=true.
 * - Strict CORS policy: No wildcards; only explicit allowed origins respond to cross-origin requests.
 * - Development access tokens never appear in URLs; production OIDC uses an app-owned HttpOnly cookie.
 * - Firestore and OIDC dependencies are loaded only for explicitly configured production mode.
 */

const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { resolveConfig } = require('./config');
const {
  UnconfiguredAuthProvider,
  MockDevelopmentAuthProvider,
} = require('./auth/auth-interface');
const {
  UnconfiguredStorageAdapter,
} = require('./storage/storage-interface');
const { InMemoryStorageAdapter } = require('./storage/in-memory-storage');
const { JsonFileStorageAdapter } = require('./storage/json-file-storage');
const { FirestoreStorageAdapter } = require('./storage/firestore-storage');
const { createThinkGrowOidcProvider } = require('./auth/thinkgrow-oidc');
const { TransitionService } = require('./domain/transition-service');
const { sanitizeClientPayload } = require('./auth/roles');
const {sourceClasses} = require('./auth/source-roster');

function createServer(options = {}) {
  const config = resolveConfig(options);

  // 1. Determine Auth Provider
  let authProvider = options.authProvider;
  if (!authProvider) {
    if (config.enableMockAuth) {
      authProvider = new MockDevelopmentAuthProvider();
    } else if (config.authMode === 'thinkgrow_oidc') {
      // Constructed after storage below so app sessions and OIDC state stay in B22's DB.
      authProvider = null;
    } else {
      authProvider = new UnconfiguredAuthProvider();
    }
  }

  // 2. Determine Storage Adapter
  let storage = options.storage;
  if (!storage) {
    if (config.isDev) {
      if (config.storageType === 'json_file') {
        storage = new JsonFileStorageAdapter(config.storagePath, { env: config.env });
      } else {
        storage = new InMemoryStorageAdapter();
      }
    } else if (config.storageType === 'firestore') {
      storage = new FirestoreStorageAdapter({ projectId: config.storageProjectId, databaseId: config.storageDatabaseId });
    } else {
      // Production mode with no production storage configured -> fail-closed unconfigured adapter
      storage = new UnconfiguredStorageAdapter();
    }
  }

  if (!authProvider && config.authMode === 'thinkgrow_oidc') {
    authProvider = createThinkGrowOidcProvider({ config, storage, now: options.now || (() => new Date()) });
  }

  const transitionService = new TransitionService(storage);
  const publicDir = options.publicDir || path.join(__dirname, '..', 'public');

  const server = http.createServer(async (req, res) => {
    // 1. Security Headers
    res.setHeader('X-Content-Type-Options', 'nosniff');
    res.setHeader('X-Frame-Options', 'DENY');
    res.setHeader('Referrer-Policy', 'no-referrer');
    res.setHeader(
      'Content-Security-Policy',
      "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'"
    );

    const parsedUrl = new URL(req.url, `http://${req.headers.host || 'localhost'}`);
    const pathname = parsedUrl.pathname;
    const method = req.method.toUpperCase();

    if (authProvider?.mode === 'thinkgrow_oidc' && method !== 'GET' && method !== 'HEAD'
        && req.headers.origin !== config.publicOrigin) {
      res.writeHead(403, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
      res.end(JSON.stringify({ error: 'ORIGIN_FORBIDDEN', message: '허용된 앱 주소에서만 변경 요청을 할 수 있습니다.' }));
      return;
    }

    // 2. Strict CORS Handling (No wildcards)
    const requestOrigin = req.headers.origin;
    const isAllowedOrigin = requestOrigin && config.allowedOrigins.includes(requestOrigin);

    if (isAllowedOrigin) {
      res.setHeader('Access-Control-Allow-Origin', requestOrigin);
      res.setHeader('Vary', 'Origin');
    }

    if (method === 'OPTIONS') {
      if (isAllowedOrigin) {
        res.setHeader('Access-Control-Allow-Methods', 'GET, POST, PATCH, DELETE, OPTIONS');
        res.setHeader('Access-Control-Allow-Headers', 'Content-Type, Authorization');
        res.setHeader('Access-Control-Max-Age', '86400');
        res.writeHead(204);
        res.end();
        return;
      } else {
        // Unallowed cross-origin preflight: fail closed
        res.writeHead(403, { 'Content-Type': 'application/json; charset=utf-8' });
        res.end(JSON.stringify({ error: 'CORS_FORBIDDEN', message: '허용되지 않은 출처의 교차 출처 요청입니다.' }));
        return;
      }
    }

    // Helper functions
    const sendJson = (statusCode, data) => {
      res.writeHead(statusCode, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify(data));
    };

    const parseBody = () => {
      return new Promise((resolve, reject) => {
        let body = '';
        req.on('data', chunk => {
          body += chunk;
          if (body.length > 1024 * 512) { // 512KB cap
            reject(new Error('PAYLOAD_TOO_LARGE'));
          }
        });
        req.on('end', () => {
          if (!body) return resolve({});
          try {
            resolve(JSON.parse(body));
          } catch (e) {
            reject(new Error('INVALID_JSON'));
          }
        });
        req.on('error', reject);
      });
    };

    try {
      // -------------------------------------------------------------
      // Static File Serving
      // -------------------------------------------------------------
      if (!pathname.startsWith('/api/')) {
        let filePath = pathname === '/' ? path.join(publicDir, 'index.html') : path.join(publicDir, pathname);
        const resolvedPath = path.resolve(filePath);
        if (!resolvedPath.startsWith(path.resolve(publicDir))) {
          res.writeHead(403);
          res.end('Forbidden');
          return;
        }

        if (fs.existsSync(resolvedPath) && fs.statSync(resolvedPath).isFile()) {
          const ext = path.extname(resolvedPath).toLowerCase();
          const mimeTypes = {
            '.html': 'text/html; charset=utf-8',
            '.css': 'text/css; charset=utf-8',
            '.js': 'text/javascript; charset=utf-8',
            '.json': 'application/json; charset=utf-8',
            '.png': 'image/png',
          };
          res.writeHead(200, { 'Content-Type': mimeTypes[ext] || 'application/octet-stream' });
          fs.createReadStream(resolvedPath).pipe(res);
          return;
        } else {
          // Fallback to index.html for SPA if path has no file extension
          if (!path.extname(pathname)) {
            const indexPath = path.join(publicDir, 'index.html');
            if (fs.existsSync(indexPath)) {
              res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
              fs.createReadStream(indexPath).pipe(res);
              return;
            }
          }
          res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
          res.end('Not Found');
          return;
        }
      }

      // -------------------------------------------------------------
      // API Endpoints
      // -------------------------------------------------------------

      // Public / Health
      if (pathname === '/api/health' && method === 'GET') {
        sendJson(200, {
          status: 'ok',
          app: 'b22-transition-support',
          version: '1.0.0',
          env: config.env,
        });
        return;
      }

      // Public / App Configuration & Readiness Status
      if (pathname === '/api/config' && method === 'GET') {
        sendJson(200, {
          status: 'ok',
          app: 'b22-transition-support',
          env: config.env,
          mock_auth_enabled: config.enableMockAuth,
          auth_mode: config.authMode,
          auth_configured: !(authProvider instanceof UnconfiguredAuthProvider),
          storage_configured: !(storage instanceof UnconfiguredStorageAdapter),
        });
        return;
      }

      if (pathname === '/api/auth/oidc/start' && method === 'GET' && authProvider?.mode === 'thinkgrow_oidc') {
        const result = await authProvider.start();
        res.writeHead(302, { Location: result.location, 'Set-Cookie': result.cookie, 'Cache-Control': 'no-store' });
        res.end(); return;
      }
      if (pathname === '/api/auth/oidc/callback' && method === 'GET' && authProvider?.mode === 'thinkgrow_oidc') {
        const result = await authProvider.callback(req, parsedUrl);
        res.writeHead(302, { Location: '/', 'Set-Cookie': [result.cookie, result.flowCookie], 'Cache-Control': 'no-store' });
        res.end(); return;
      }
      if (pathname === '/api/auth/logout' && method === 'POST' && authProvider?.mode === 'thinkgrow_oidc') {
        const cookie = await authProvider.logout(req);
        res.setHeader('Set-Cookie', cookie);
        sendJson(200, { signed_in: false });
        return;
      }

      // =============================================================
      // Development-Only Mock Auth Endpoints
      // =============================================================

      if (pathname === '/api/auth/synthetic-users' && method === 'GET') {
        if (!config.enableMockAuth) {
          sendJson(403, {
            error: 'MOCK_AUTH_DISABLED',
            message: '모의 계정 기능은 개발 환경(B22_ENV=development) 및 개발 플래그(B22_ENABLE_MOCK_AUTH=true)가 모두 활성화된 경우에만 접근할 수 있습니다.',
          });
          return;
        }
        if (typeof authProvider.getSyntheticUsers === 'function') {
          sendJson(200, { users: authProvider.getSyntheticUsers() });
        } else {
          sendJson(200, { users: [] });
        }
        return;
      }

      if (pathname === '/api/auth/mock-login' && method === 'POST') {
        if (!config.enableMockAuth) {
          sendJson(403, {
            error: 'MOCK_AUTH_DISABLED',
            message: '모의 로그인 기능은 개발 환경(B22_ENV=development) 및 개발 플래그(B22_ENABLE_MOCK_AUTH=true)가 모두 활성화된 경우에만 접근할 수 있습니다.',
          });
          return;
        }
        const body = await parseBody();
        const userId = body.user_id;
        const users = authProvider.users;
        if (!users || !users.has(userId)) {
          sendJson(404, { error: 'USER_NOT_FOUND', message: '테스트 사용자를 찾을 수 없습니다.' });
          return;
        }
        const user = users.get(userId);
        const token = await authProvider.createSession(user);
        sendJson(200, { token, user });
        return;
      }

      // =============================================================
      // Protected API Routes: Authenticate Request
      // =============================================================

      let user = null;
      try {
        user = await authProvider.authenticateUser(req);
      } catch (authErr) {
        if (authErr.message && authErr.message.startsWith('AUTH_UNCONFIGURED:')) {
          sendJson(503, {
            error: 'AUTH_UNCONFIGURED',
            message: '운영 인증 체계(OIDC/SSO)가 아직 구성되지 않았습니다. 승인 및 연동 준비 후 제공됩니다.',
          });
          return;
        }
        throw authErr;
      }

      if (!user) {
        sendJson(401, { error: 'UNAUTHORIZED', message: '로그인이 필요합니다. ThinkGrow로 로그인해 주세요.' });
        return;
      }

      // Get current authenticated user
      if (pathname === '/api/auth/me' && method === 'GET') {
        const {roster_snapshot, ...profile} = user;
        sendJson(200, { user: profile });
        return;
      }
      if (pathname === '/api/staff/source-classes' && method === 'GET') {
        sendJson(200, {classes: sourceClasses(user)}); return;
      }
      if (pathname === '/api/staff/school-guides' && method === 'GET') {
        if (!['staff', 'school_liaison'].includes(user.role)) throw new Error('FORBIDDEN: 담당 교사만 안내를 확인할 수 있습니다.');
        const rows = await storage.listPublishedSchoolGuides();
        sendJson(200, {guides: rows.map(row => ({school_id: row.school_id, school_name: row.school_name}))}); return;
      }

      // =============================================================
      // Student Routes
      // =============================================================

      if (pathname === '/api/student/dashboard' && method === 'GET') {
        const dashboard = await transitionService.getStudentDashboard(user);
        sendJson(200, dashboard);
        return;
      }

      if (pathname === '/api/student/checklist/toggle' && method === 'POST') {
        const body = await parseBody();
        const { activity_id, item_id, checked } = body;
        const result = await transitionService.toggleChecklistItem(user, activity_id, item_id, Boolean(checked));
        sendJson(200, result);
        return;
      }

      if (pathname === '/api/student/reflections' && method === 'POST') {
        const body = await parseBody();
        const { activity_id, content } = sanitizeClientPayload(body);
        const result = await transitionService.submitReflection(user, activity_id, content);
        sendJson(201, result);
        return;
      }

      if (pathname === '/api/student/help-requests' && method === 'POST') {
        const body = await parseBody();
        const { category, title, content } = sanitizeClientPayload(body);
        const result = await transitionService.submitHelpRequest(user, { category, title, content });
        sendJson(201, result);
        return;
      }

      if (pathname === '/api/student/help-requests' && method === 'GET') {
        const requests = await storage.listHelpRequestsForStudent(user.id);
        sendJson(200, { help_requests: requests });
        return;
      }

      // =============================================================
      // Staff Routes
      // =============================================================

      if (pathname === '/api/staff/groups' && method === 'GET') {
        const groups = await transitionService.listStaffGroups(user);
        sendJson(200, { groups });
        return;
      }

      if (pathname === '/api/staff/groups' && method === 'POST') {
        const body = await parseBody();
        const sanitized = sanitizeClientPayload(body);
        const group = await transitionService.createTransitionGroup(user, {
          source_class_id: body.source_class_id,
          title: sanitized.title || body.title,
          school_id: sanitized.school_id || body.school_id,
          period: body.period,
          assignment_status: body.assignment_status,
          assigned_middle_school_id: body.assigned_middle_school_id,
        });
        sendJson(201, group);
        return;
      }

      // POST /api/staff/groups/:groupId/members
      const groupMemberMatch = pathname.match(/^\/api\/staff\/groups\/([^/]+)\/members$/);
      if (groupMemberMatch && method === 'POST') {
        const groupId = groupMemberMatch[1];
        const body = await parseBody();
        const result = await transitionService.addStudentToGroup(user, groupId, body.student_id, body.student_name);
        sendJson(201, result);
        return;
      }
      const removeMemberMatch = pathname.match(/^\/api\/staff\/groups\/([^/]+)\/members\/([^/]+)$/);
      if (removeMemberMatch && method === 'DELETE') {
        sendJson(200, await transitionService.removeStudentFromGroup(user, removeMemberMatch[1], removeMemberMatch[2])); return;
      }

      // PATCH /api/staff/groups/:groupId/assignment
      const groupAssignmentMatch = pathname.match(/^\/api\/staff\/groups\/([^/]+)\/assignment$/);
      if (groupAssignmentMatch && method === 'PATCH') {
        const groupId = groupAssignmentMatch[1];
        const body = await parseBody();
        const result = await transitionService.updateGroupAssignment(user, groupId, {
          assignment_status: body.assignment_status,
          assigned_middle_school_id: body.assigned_middle_school_id,
        });
        sendJson(200, result);
        return;
      }

      // GET /api/staff/groups/:groupId/progress
      const groupProgressMatch = pathname.match(/^\/api\/staff\/groups\/([^/]+)\/progress$/);
      if (groupProgressMatch && method === 'GET') {
        const groupId = groupProgressMatch[1];
        const result = await transitionService.getGroupProgressOverview(user, groupId);
        sendJson(200, result);
        return;
      }

      // GET /api/staff/groups/:groupId/help-requests
      const groupHelpRequestsMatch = pathname.match(/^\/api\/staff\/groups\/([^/]+)\/help-requests$/);
      if (groupHelpRequestsMatch && method === 'GET') {
        const groupId = groupHelpRequestsMatch[1];
        const requests = await transitionService.getGroupHelpRequests(user, groupId);
        sendJson(200, { help_requests: requests });
        return;
      }

      // POST /api/staff/help-requests/:requestId/respond
      const helpRespondMatch = pathname.match(/^\/api\/staff\/help-requests\/([^/]+)\/respond$/);
      if (helpRespondMatch && method === 'POST') {
        const requestId = helpRespondMatch[1];
        const body = await parseBody();
        const result = await transitionService.respondToHelpRequest(user, requestId, body.response);
        sendJson(200, result);
        return;
      }

      // =============================================================
      // School Liaison Routes (School Guides)
      // =============================================================

      // GET /api/liaison/schools/:schoolId/guide
      const liaisonGetGuideMatch = pathname.match(/^\/api\/liaison\/schools\/([^/]+)\/guide$/);
      if (liaisonGetGuideMatch && method === 'GET') {
        const schoolId = liaisonGetGuideMatch[1];
        const guide = await transitionService.getSchoolGuideForLiaison(user, schoolId);
        sendJson(200, guide);
        return;
      }

      // POST /api/liaison/schools/:schoolId/guide/draft
      const liaisonDraftGuideMatch = pathname.match(/^\/api\/liaison\/schools\/([^/]+)\/guide\/draft$/);
      if (liaisonDraftGuideMatch && method === 'POST') {
        const schoolId = liaisonDraftGuideMatch[1];
        const body = await parseBody();
        const saved = await transitionService.saveSchoolGuideDraft(user, schoolId, body);
        sendJson(200, saved);
        return;
      }

      // POST /api/liaison/schools/:schoolId/guide/publish
      const liaisonPublishGuideMatch = pathname.match(/^\/api\/liaison\/schools\/([^/]+)\/guide\/publish$/);
      if (liaisonPublishGuideMatch && method === 'POST') {
        const schoolId = liaisonPublishGuideMatch[1];
        const body = await parseBody();
        const published = await transitionService.publishSchoolGuide(user, schoolId, body);
        sendJson(200, published);
        return;
      }

      // Unmatched API endpoint
      sendJson(404, { error: 'NOT_FOUND', message: '요청한 엔드포인트를 찾을 수 없습니다.' });
    } catch (err) {
      const msg = err.message || '';
      if (String(err.code || '').startsWith('ROSTER_') && [403, 409].includes(err.statusCode)) {
        sendJson(err.statusCode, {error: err.code, message: msg});
      } else if (String(err.code || '').startsWith('OIDC_') && [400, 401, 403].includes(err.statusCode)) {
        sendJson(err.statusCode, { error: err.code, message: msg || 'ThinkGrow 로그인을 완료하지 못했습니다.' });
      } else if (msg.startsWith('STORAGE_UNCONFIGURED:')) {
        sendJson(503, { error: 'STORAGE_UNCONFIGURED', message: msg.replace('STORAGE_UNCONFIGURED:', '').trim() });
      } else if (msg.startsWith('AUTH_UNCONFIGURED:')) {
        sendJson(503, { error: 'AUTH_UNCONFIGURED', message: msg.replace('AUTH_UNCONFIGURED:', '').trim() });
      } else if (msg.startsWith('VALIDATION_ERROR:')) {
        sendJson(400, { error: 'VALIDATION_ERROR', message: msg.replace('VALIDATION_ERROR:', '').trim() });
      } else if (msg.startsWith('UNAUTHORIZED:')) {
        sendJson(401, { error: 'UNAUTHORIZED', message: msg.replace('UNAUTHORIZED:', '').trim() });
      } else if (msg.startsWith('FORBIDDEN:')) {
        sendJson(403, { error: 'FORBIDDEN', message: msg.replace('FORBIDDEN:', '').trim() });
      } else if (msg.startsWith('NOT_FOUND:')) {
        sendJson(404, { error: 'NOT_FOUND', message: msg.replace('NOT_FOUND:', '').trim() });
      } else {
        console.error('[Server Error]', err);
        sendJson(500, { error: 'INTERNAL_SERVER_ERROR', message: '서버 내부 오류가 발생했습니다.' });
      }
    }
  });

  return {
    server,
    config,
    authProvider,
    storage,
    transitionService,
    listen: (port, host) => {
      return new Promise((resolve, reject) => {
        server.listen(port !== undefined ? port : config.port, host || config.host, () => {
          const addr = server.address();
          resolve(addr);
        });
        server.on('error', reject);
      });
    },
    close: () => {
      return new Promise((resolve, reject) => {
        server.close(err => (err ? reject(err) : resolve()));
      });
    },
  };
}

// Allow direct execution: `node apps/b22-transition-support/src/server.js`
if (require.main === module) {
  try {
    const instance = createServer();
    instance.listen().then(addr => {
      console.log(`[B22 Transition Support App] Server listening at http://${addr.address}:${addr.port} (env: ${instance.config.env}, mockAuth: ${instance.config.enableMockAuth})`);
    }).catch(err => {
      console.error('Failed to start server:', err);
      process.exit(1);
    });
  } catch (err) {
    console.error('Configuration or Startup Error:', err.message);
    process.exit(1);
  }
}

module.exports = {
  createServer,
};
