import test from 'node:test';
import assert from 'node:assert/strict';
import { loadConfig } from '../src/config.js';
import { createFirestoreStore } from '../src/storage/firestore-store.js';

test('production OIDC only accepts B21 dedicated Firestore and exact callback settings', () => {
  const config = loadConfig({
    B21_ENV: 'production',
    B21_PUBLIC_ORIGIN: 'https://b21-school-operations-example.run.app',
    B21_STORAGE_TYPE: 'firestore',
    B21_FIRESTORE_DATABASE_ID: 'b21-school-operations',
    GOOGLE_CLOUD_PROJECT: 'synthetic-project',
    B21_AUTH_MODE: 'thinkgrow_oidc',
    B21_OIDC_ISSUER: 'https://schoolclassscorecheck.web.app/api/oidc',
    B21_OIDC_CLIENT_ID: 'synthetic-b21-client',
    B21_OIDC_CLIENT_SECRET: 'synthetic-secret',
    B21_OIDC_REDIRECT_URI: 'https://b21-school-operations-example.run.app/api/auth/oidc/callback'
  });
  assert.equal(config.storage.mode, 'firestore');
  assert.equal(config.storage.databaseId, 'b21-school-operations');
  assert.equal(config.auth.mode, 'thinkgrow_oidc');
  assert.throws(() => loadConfig({
    B21_ENV: 'production', B21_STORAGE_TYPE: 'firestore',
    B21_FIRESTORE_DATABASE_ID: '(default)', GOOGLE_CLOUD_PROJECT: 'synthetic-project'
  }), /B21 Firestore is production-only/);
});

test('B21 Firestore adapter refuses an injected client for another database', () => {
  assert.throws(() => createFirestoreStore({
    projectId: 'synthetic-project',
    databaseId: 'b21-school-operations',
    firestore: { databaseId: 'b22-transition-support' }
  }), /B21 refused Firestore database/);
});
