import { createServer } from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadConfig } from '../src/config.js';
import { createApp } from '../src/app.js';
import { createDevAuth } from '../src/auth/dev-auth.js';
import { createNotConfiguredAuth } from '../src/auth/not-configured-auth.js';
import { createStateStore } from '../src/storage/state-store.js';
import { createUnconfiguredStore } from '../src/storage/unconfigured-store.js';

export const appRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
export const FIXED_NOW = () => new Date('2026-10-28T03:00:00.000Z');

export async function startApp({ env = {}, store = null, now = FIXED_NOW, neisFetchImpl = globalThis.fetch } = {}) {
  const config = loadConfig({ B21_ENV: 'test', B21_DEV_AUTH: '1', B21_DEV_STORAGE: 'file', ...env });
  const activeStore = store || (config.storage.mode === 'development-file'
    ? createStateStore({ mode: 'memory' })
    : createUnconfiguredStore());
  const auth = config.auth.mode === 'development'
    ? createDevAuth({ store: activeStore, config, now })
    : createNotConfiguredAuth();

  const app = createApp({
    config,
    auth,
    store: activeStore,
    publicDir: path.join(appRoot, 'public'),
    neisFetchImpl,
    now,
    logger: { error() {} }
  });

  const server = createServer(app);
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const base = `http://127.0.0.1:${server.address().port}`;

  return {
    base,
    config,
    auth,
    store: activeStore,
    async close() {
      await new Promise(resolve => server.close(resolve));
    }
  };
}

export function makeClient(base) {
  let cookie = '';

  async function request(urlPath, { method = 'GET', body, origin = base, headers = {} } = {}) {
    const finalHeaders = { Accept: 'application/json', ...headers };
    if (cookie) finalHeaders.Cookie = cookie;
    if (body !== undefined && finalHeaders['Content-Type'] === undefined) {
      finalHeaders['Content-Type'] = 'application/json';
    }
    if (method !== 'GET' && finalHeaders.Origin === undefined) {
      finalHeaders.Origin = origin;
    }
    const response = await fetch(base + urlPath, {
      method,
      headers: finalHeaders,
      body: body === undefined ? undefined : (typeof body === 'string' ? body : JSON.stringify(body)),
      redirect: 'manual'
    });
    const setCookies = response.headers.getSetCookie ? response.headers.getSetCookie() : [];
    for (const value of setCookies) {
      const pair = value.split(';')[0];
      if (pair.startsWith('b21_session=')) {
        const token = pair.slice('b21_session='.length);
        cookie = token ? pair : '';
      }
    }
    let data = null;
    try {
      data = await response.json();
    } catch {
      data = null;
    }
    return { status: response.status, data, headers: response.headers, setCookies };
  }

  async function login(accountId, schoolId) {
    return request('/api/auth/dev-login', {
      method: 'POST',
      body: schoolId ? { accountId, schoolId } : { accountId }
    });
  }

  return {
    request,
    login,
    get base() {
      return base;
    },
    get cookie() {
      return cookie;
    }
  };
}

export async function withApp(options, run) {
  const app = await startApp(options);
  try {
    await run(app);
  } finally {
    await app.close();
  }
}
