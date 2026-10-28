import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createApp } from './app.js';
import { createDevAuth } from './auth/dev-auth.js';
import { createNotConfiguredAuth } from './auth/not-configured-auth.js';
import { findDevAccount } from './auth/dev-accounts.js';
import { createDevFileStore } from './storage/dev-file-store.js';
import { createUnconfiguredStore } from './storage/unconfigured-store.js';
import { createFirestoreStore } from './storage/firestore-store.js';
import { createOidcAuth } from './auth/oidc-auth.js';

const defaultAppRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

/**
 * 설정에 따라 인증·저장소 어댑터를 고르고 앱을 조립한다. 운영 모드나
 * 플래그가 빠진 비운영 모드에서는 미설정 어댑터를 사용해 보호 기능을
 * 503으로 닫는다. 개발용 파일 저장과 합성 위임은 두 개발 플래그가 모두
 * 켜진 경우에만 동작한다.
 */
export async function createRuntime({
  config,
  appRoot = defaultAppRoot,
  now = () => new Date(),
  logger = console
} = {}) {
  if (!config) throw new Error('createRuntime requires a config');

  const store = config.storage.mode === 'development-file'
    ? await createDevFileStore(config.storage.file || path.join(appRoot, 'var', 'dev-data.json'))
    : config.storage.mode === 'firestore'
      ? createFirestoreStore(config.storage)
      : createUnconfiguredStore();

  const auth = config.auth.mode === 'development'
    ? createDevAuth({ store, config, now })
    : config.auth.mode === 'thinkgrow_oidc'
      ? await createOidcAuth({ config, store, now })
      : createNotConfiguredAuth();

  const seededDelegatedStaff = [];
  if (config.auth.mode === 'development' && config.storage.mode === 'development-file') {
    for (const accountId of config.devDelegatedStaff) {
      const account = findDevAccount(accountId);
      if (!account || account.schools.length === 0) continue;
      const added = await store.addStaffGrant({
        schoolId: account.schools[0].id,
        userId: account.id,
        grantedBy: 'dev-seed',
        createdAt: now().toISOString()
      });
      if (added) seededDelegatedStaff.push(account.id);
    }
  }

  const app = createApp({
    config,
    auth,
    store,
    publicDir: path.join(appRoot, 'public'),
    now,
    logger
  });

  return { config, auth, store, app, seededDelegatedStaff };
}
