const test = require('node:test');
const assert = require('node:assert/strict');
const { resolveConfig } = require('../src/config');

test('Cloud Run assigned port enables all-interface binding', () => {
  const config = resolveConfig({ env: 'production', port: 8080 });
  assert.equal(config.port, 8080);
  assert.equal(config.host, '0.0.0.0');
  assert.equal(config.storageType, 'none');
  assert.equal(config.enableMockAuth, false);
});

test('local default stays loopback-only and uses the development port', () => {
  const config = resolveConfig({ env: 'development', enableMockAuth: true });
  assert.equal(config.port, 3022);
  assert.equal(config.host, '127.0.0.1');
});

test('invalid server ports are rejected', () => {
  assert.throws(() => resolveConfig({ env: 'production', port: 0 }), /PORT must be an integer/);
  assert.throws(() => resolveConfig({ env: 'production', port: 65536 }), /PORT must be an integer/);
});
