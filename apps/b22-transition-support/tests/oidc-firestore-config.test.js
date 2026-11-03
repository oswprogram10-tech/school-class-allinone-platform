const test = require('node:test');
const assert = require('node:assert/strict');
const { resolveConfig } = require('../src/config');
const { FirestoreStorageAdapter } = require('../src/storage/firestore-storage');

test('production OIDC only accepts B22 dedicated Firestore and exact callback settings', () => {
  const config = resolveConfig({
    env: 'production',
    publicOrigin: 'https://b22-transition-support-example.run.app',
    storageType: 'firestore', databaseId: 'b22-transition-support', projectId: 'synthetic-project',
    authMode: 'thinkgrow_oidc',
    oidcIssuer: 'https://schoolclassscorecheck.web.app/api/oidc',
    oidcClientId: 'synthetic-b22-client', oidcClientSecret: 'synthetic-secret',
    oidcRedirectUri: 'https://b22-transition-support-example.run.app/api/auth/oidc/callback'
  });
  assert.equal(config.storageType, 'firestore');
  assert.equal(config.storageDatabaseId, 'b22-transition-support');
  assert.equal(config.authMode, 'thinkgrow_oidc');
  assert.throws(() => resolveConfig({
    env: 'production', storageType: 'firestore', databaseId: '(default)', projectId: 'synthetic-project'
  }), /B22 Firestore is production-only/);
});

test('B22 Firestore adapter refuses an injected client for another database', () => {
  assert.throws(() => new FirestoreStorageAdapter({
    projectId: 'synthetic-project', databaseId: 'b22-transition-support',
    firestore: { databaseId: 'b21-school-operations' }
  }), /B22 refused Firestore database/);
});
