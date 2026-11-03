// 환경 설정은 명시적으로만 읽는다. B21_ENV가 없으면 운영(fail-closed)으로
// 시작하고, 개발용 인증과 개발용 파일 저장소는 각각 명시적 플래그가 있을
// 때만 켠다. 운영 모드에서는 어떤 개발용 플래그도 효력을 갖지 않는다.
const ENVIRONMENTS = new Set(['development', 'test', 'production']);
const DEFAULT_ENVIRONMENT = 'production';
const DEFAULT_PORT = 4100;

function readEnvironment(value) {
  const text = String(value ?? '').trim();
  if (!text) return DEFAULT_ENVIRONMENT;
  if (!ENVIRONMENTS.has(text)) {
    throw new Error(`B21_ENV "${text}" is not supported. Use one of: ${[...ENVIRONMENTS].join(', ')}`);
  }
  return text;
}

function parseDevAuth(value) {
  const text = String(value ?? '').trim();
  if (!text || text === '0') return false;
  if (text === '1') return true;
  throw new Error('B21_DEV_AUTH must be "1" or "0" when set');
}

function parseDevStorage(value) {
  const text = String(value ?? '').trim().toLowerCase();
  if (!text || text === '0') return false;
  if (text === 'file') return true;
  throw new Error('B21_DEV_STORAGE must be "file" or "0" when set');
}

function parsePort(value) {
  const port = Number.parseInt(value ?? String(DEFAULT_PORT), 10);
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    throw new Error('B21_PORT must be an integer between 1 and 65535');
  }
  return port;
}

function parseList(value) {
  return String(value || '')
    .split(',')
    .map(item => item.trim())
    .filter(Boolean);
}

export function loadConfig(env = process.env) {
  const environment = readEnvironment(env.B21_ENV);
  const production = environment === 'production';

  // 운영에서는 아래 플래그를 읽지도 않는다. 값이 무엇이든 개발 인증·합성
  // 위임·개발용 파일 저장을 켤 수 없다.
  const devAuthEnabled = !production && parseDevAuth(env.B21_DEV_AUTH);
  const devStorageEnabled = !production && parseDevStorage(env.B21_DEV_STORAGE);

  // Cloud Run supplies PORT and requires the ingress container to bind all
  // interfaces. Local runs remain loopback-only unless explicitly overridden.
  const host = String(env.B21_HOST || (env.PORT ? '0.0.0.0' : '127.0.0.1')).trim();
  const publicOrigin = String(env.B21_PUBLIC_ORIGIN || '').trim();
  if (publicOrigin && !/^https?:\/\/[^/\s]+$/.test(publicOrigin)) {
    throw new Error('B21_PUBLIC_ORIGIN must be an http(s) origin without a path');
  }

  const storageType = String(env.B21_STORAGE_TYPE || '').trim();
  if (storageType && storageType !== 'firestore') throw new Error('B21_STORAGE_TYPE must be firestore when set');
  const firestoreDatabaseId = String(env.B21_FIRESTORE_DATABASE_ID || '').trim();
  const firestoreProjectId = String(env.GOOGLE_CLOUD_PROJECT || env.GCLOUD_PROJECT || '').trim();
  if (storageType === 'firestore' && (!production || firestoreDatabaseId !== 'b21-school-operations' || !firestoreProjectId)) {
    throw new Error('B21 Firestore is production-only and requires B21_FIRESTORE_DATABASE_ID=b21-school-operations and GOOGLE_CLOUD_PROJECT');
  }

  const authMode = String(env.B21_AUTH_MODE || '').trim();
  if (authMode && authMode !== 'thinkgrow_oidc') throw new Error('B21_AUTH_MODE must be thinkgrow_oidc when set');
  const oidc = authMode === 'thinkgrow_oidc' ? Object.freeze({
    issuer: String(env.B21_OIDC_ISSUER || '').trim(),
    clientId: String(env.B21_OIDC_CLIENT_ID || '').trim(),
    clientSecret: String(env.B21_OIDC_CLIENT_SECRET || '').trim(),
    redirectUri: String(env.B21_OIDC_REDIRECT_URI || '').trim()
  }) : null;
  if (oidc) {
    let issuer;
    try { issuer = new URL(oidc.issuer); } catch { issuer = null; }
    const expectedRedirect = `${publicOrigin}/api/auth/oidc/callback`;
    if (!production || !publicOrigin.startsWith('https://') || !issuer || issuer.protocol !== 'https:'
        || issuer.username || issuer.password || issuer.search || issuer.hash || issuer.pathname !== '/api/oidc'
        || !oidc.clientId || !oidc.clientSecret || oidc.redirectUri !== expectedRedirect
        || storageType !== 'firestore') {
      throw new Error('B21 OIDC requires production HTTPS origins, the exact callback URI, and the dedicated Firestore adapter');
    }
  }

  return Object.freeze({
    appId: 'b21-school-operations',
    environment,
    production,
    host,
    // The platform-provided PORT takes precedence over the local override.
    port: parsePort(env.PORT || env.B21_PORT),
    publicOrigin,
    // 인증키는 서버에서만 사용하고 /api/config 응답에는 포함하지 않는다.
    neis: Object.freeze({ apiKey: String(env.NEIS_OPENAPI_KEY || '').trim() }),
    sessionSeconds: 8 * 60 * 60,
    // 운영 저장소는 아직 준비되지 않았다. 개발용 파일 저장도 명시적
    // B21_DEV_STORAGE=file이 있을 때만 선택한다.
    storage: devStorageEnabled
      ? Object.freeze({
          mode: 'development-file',
          file: String(env.B21_DEV_DATA_FILE || '').trim()
        })
      : storageType === 'firestore'
        ? Object.freeze({ mode: 'firestore', projectId: firestoreProjectId, databaseId: firestoreDatabaseId })
        : Object.freeze({ mode: 'not_configured' }),
    auth: devAuthEnabled
      ? Object.freeze({ mode: 'development' })
      : oidc
        ? Object.freeze({ mode: 'thinkgrow_oidc', ...oidc })
        : Object.freeze({ mode: 'not_configured' }),
    // 합성 위임은 개발 인증과 개발 저장소가 모두 켜진 경우에만 의미가 있다.
    // 운영에서는 항상 빈 목록이다.
    devDelegatedStaff: devAuthEnabled && devStorageEnabled
      ? Object.freeze(parseList(env.B21_DEV_DELEGATED_STAFF))
      : Object.freeze([])
  });
}
