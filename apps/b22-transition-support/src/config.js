/**
 * B22 Transition Support App Configuration
 *
 * Enforces safe defaults:
 * - Production by default (B22_ENV=production).
 * - Mock authentication is ONLY enabled when B22_ENV=development AND B22_ENABLE_MOCK_AUTH=true.
 * - In production, mock authentication, synthetic users, and local JSON file storage are strictly rejected.
 * - Safe CORS origin filtering without wildcards.
 */

function resolveConfig(overrides = {}) {
  const env = overrides.env || process.env.B22_ENV || 'production';
  const isDev = env === 'development';

  // Explicit flag check: mock auth is only permissible in development mode
  const rawMockFlag = overrides.enableMockAuth !== undefined
    ? Boolean(overrides.enableMockAuth)
    : (process.env.B22_ENABLE_MOCK_AUTH === 'true');
  const enableMockAuth = isDev && rawMockFlag;

  // Storage selection validation
  const rawStorageType = overrides.storageType || process.env.B22_STORAGE_TYPE || (isDev ? 'in_memory' : 'none');
  if (!isDev && rawStorageType === 'json_file') {
    throw new Error('CONFIG_ERROR: Local JSON file storage is forbidden in production environment.');
  }
  if (!['in_memory', 'json_file', 'none', 'firestore'].includes(rawStorageType)) {
    throw new Error('CONFIG_ERROR: Unsupported B22_STORAGE_TYPE.');
  }
  const databaseId = overrides.databaseId || process.env.B22_FIRESTORE_DATABASE_ID || '';
  const projectId = overrides.projectId || process.env.GOOGLE_CLOUD_PROJECT || process.env.GCLOUD_PROJECT || '';
  if (rawStorageType === 'firestore' && (isDev || databaseId !== 'b22-transition-support' || !projectId)) {
    throw new Error('CONFIG_ERROR: B22 Firestore is production-only and requires databaseId=b22-transition-support and GOOGLE_CLOUD_PROJECT.');
  }

  const authMode = overrides.authMode || process.env.B22_AUTH_MODE || '';
  if (authMode && authMode !== 'thinkgrow_oidc') throw new Error('CONFIG_ERROR: B22_AUTH_MODE must be thinkgrow_oidc when set.');
  const oidc = authMode === 'thinkgrow_oidc' ? {
    issuer: overrides.oidcIssuer || process.env.B22_OIDC_ISSUER || '',
    clientId: overrides.oidcClientId || process.env.B22_OIDC_CLIENT_ID || '',
    clientSecret: overrides.oidcClientSecret || process.env.B22_OIDC_CLIENT_SECRET || '',
    redirectUri: overrides.oidcRedirectUri || process.env.B22_OIDC_REDIRECT_URI || '',
  } : null;
  if (oidc) {
    const publicOrigin = overrides.publicOrigin || process.env.B22_PUBLIC_ORIGIN || '';
    const expectedRedirect = `${publicOrigin}/api/auth/oidc/callback`;
    let originUrl; let issuerUrl;
    try { originUrl = new URL(publicOrigin); } catch { originUrl = null; }
    try { issuerUrl = new URL(oidc.issuer); } catch { issuerUrl = null; }
    if (env !== 'production' || !originUrl || originUrl.protocol !== 'https:' || originUrl.origin !== publicOrigin
        || !issuerUrl || issuerUrl.protocol !== 'https:' || issuerUrl.username || issuerUrl.password
        || issuerUrl.search || issuerUrl.hash || issuerUrl.pathname !== '/api/oidc'
        || !oidc.clientId || !oidc.clientSecret || oidc.redirectUri !== expectedRedirect || rawStorageType !== 'firestore') {
      throw new Error('CONFIG_ERROR: B22 OIDC requires production HTTPS origins, the exact callback URI, and dedicated Firestore.');
    }
  }

  // CORS Allowed Origins
  let allowedOrigins = [];
  if (overrides.allowedOrigins) {
    allowedOrigins = Array.isArray(overrides.allowedOrigins)
      ? overrides.allowedOrigins
      : [overrides.allowedOrigins];
  } else if (process.env.B22_ALLOWED_ORIGINS) {
    allowedOrigins = process.env.B22_ALLOWED_ORIGINS
      .split(',')
      .map(s => s.trim())
      .filter(Boolean);
  }

  // Ensure no wildcards in allowedOrigins
  if (allowedOrigins.includes('*')) {
    throw new Error('CONFIG_ERROR: Wildcard (*) is not permitted in allowed origins.');
  }

  const assignedPort = overrides.port ?? process.env.PORT;
  const port = Number(assignedPort === undefined || assignedPort === null ? 3022 : assignedPort);
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    throw new Error('CONFIG_ERROR: PORT must be an integer between 1 and 65535.');
  }
  // Cloud Run sets PORT and requires 0.0.0.0; local runs stay loopback-only.
  const hasAssignedPort = overrides.port !== undefined || Boolean(process.env.PORT);
  const host = overrides.host || process.env.B22_HOST || (hasAssignedPort ? '0.0.0.0' : '127.0.0.1');

  return {
    env,
    isDev,
    enableMockAuth,
    storageType: rawStorageType,
    storageProjectId: projectId,
    storageDatabaseId: databaseId,
    authMode: oidc ? 'thinkgrow_oidc' : (enableMockAuth ? 'development' : 'not_configured'),
    oidc,
    publicOrigin: overrides.publicOrigin || process.env.B22_PUBLIC_ORIGIN || '',
    storagePath: overrides.storagePath || process.env.B22_STORAGE_PATH,
    allowedOrigins,
    host,
    port,
  };
}

module.exports = {
  resolveConfig,
};
