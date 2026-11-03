import assert from 'node:assert/strict';
import http from 'node:http';
import { Readable } from 'node:stream';
import { test } from 'node:test';
import { JSON_BODY_LIMIT, readJsonBody } from '../src/http.js';
import { makeClient, startApp } from './support.js';

function rawRequest(base, path, { method = 'GET', headers = {}, body } = {}) {
  return new Promise((resolve, reject) => {
    const url = new URL(base);
    const request = http.request({
      hostname: url.hostname,
      port: url.port,
      path,
      method,
      headers
    }, response => {
      const chunks = [];
      response.on('data', chunk => chunks.push(chunk));
      response.on('end', () => resolve({
        status: response.statusCode,
        headers: response.headers,
        body: Buffer.concat(chunks).toString('utf8')
      }));
    });
    request.on('error', reject);
    if (body) request.write(body);
    request.end();
  });
}

test('정적 화면은 보안 헤더와 함께 제공된다', async () => {
  const app = await startApp();
  try {
    const page = await rawRequest(app.base, '/');
    assert.equal(page.status, 200);
    assert.match(page.headers['content-type'], /text\/html/);
    assert.match(page.headers['content-security-policy'], /default-src 'self'/);
    assert.match(page.headers['content-security-policy'], /frame-ancestors 'none'/);
    assert.match(page.headers['content-security-policy'], /script-src 'self'/);
    assert.doesNotMatch(page.headers['content-security-policy'], /unsafe-inline|unsafe-eval/);
    assert.equal(page.headers['x-content-type-options'], 'nosniff');
    assert.equal(page.headers['referrer-policy'], 'no-referrer');
    assert.equal(page.headers['cache-control'], 'no-store');
    assert.match(page.body, /B21 학교 운영/);

    const css = await rawRequest(app.base, '/styles.css');
    assert.equal(css.status, 200);
    assert.match(css.headers['content-type'], /text\/css/);

    const js = await rawRequest(app.base, '/app.js');
    assert.equal(js.status, 200);
    assert.match(js.headers['content-type'], /javascript/);

    const head = await rawRequest(app.base, '/', { method: 'HEAD' });
    assert.equal(head.status, 200);
    assert.equal(head.body, '');
  } finally {
    await app.close();
  }
});

test('정적 파일의 상위 경로 이동과 없는 파일은 404로 닫힌다', async () => {
  const app = await startApp();
  try {
    const traversal = await rawRequest(app.base, '/..%2fpackage.json');
    assert.equal(traversal.status, 404);
    assert.doesNotMatch(traversal.body, /b21-school-operations/);

    const encoded = await rawRequest(app.base, '/%2e%2e/%2e%2e/package.json');
    assert.equal(encoded.status, 404);

    const missing = await rawRequest(app.base, '/missing.html');
    assert.equal(missing.status, 404);

    const directory = await rawRequest(app.base, '/');
    assert.equal(directory.status, 200);

    const wrongMethod = await rawRequest(app.base, '/', { method: 'POST' });
    assert.equal(wrongMethod.status, 405);
  } finally {
    await app.close();
  }
});

test('상태 변경 요청은 같은 출처 Origin이 있어야 한다', async () => {
  const app = await startApp();
  try {
    const noOrigin = await rawRequest(app.base, '/api/auth/dev-login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ accountId: 'admin.alpha' })
    });
    assert.equal(noOrigin.status, 403);
    assert.match(noOrigin.body, /ORIGIN_REQUIRED/);

    const client = makeClient(app.base);
    const wrongOrigin = await client.request('/api/auth/dev-login', {
      method: 'POST',
      body: { accountId: 'admin.alpha' },
      origin: 'https://attacker.example'
    });
    assert.equal(wrongOrigin.status, 403);
    assert.equal(wrongOrigin.data.error.code, 'ORIGIN_NOT_ALLOWED');

    const allowed = await client.request('/api/auth/dev-login', {
      method: 'POST',
      body: { accountId: 'admin.alpha' }
    });
    assert.equal(allowed.status, 200);
  } finally {
    await app.close();
  }
});

test('읽기 요청은 Origin 없이도 허용되지만 쓰기 API는 인증이 필요하다', async () => {
  const app = await startApp();
  try {
    const health = await rawRequest(app.base, '/api/health');
    assert.equal(health.status, 200);
    assert.match(health.headers['content-type'], /application\/json/);

    const config = await rawRequest(app.base, '/api/config');
    assert.equal(config.status, 200);
    const parsed = JSON.parse(config.body);
    assert.equal(parsed.environment, 'test');
    assert.equal(parsed.devAccounts.length, 5);

    const write = await rawRequest(app.base, '/api/schedules', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Origin: app.base
      },
      body: JSON.stringify({ title: '무단 등록', date: '2026-10-28' })
    });
    assert.equal(write.status, 401);
  } finally {
    await app.close();
  }
});

test('본문 파서는 크기·형식·미디어 타입 오류를 구분한다', async () => {
  const tooLarge = Readable.from([Buffer.alloc(JSON_BODY_LIMIT + 1, 97)]);
  tooLarge.headers = { 'content-type': 'application/json' };
  await assert.rejects(readJsonBody(tooLarge), error => error.status === 413 && error.code === 'PAYLOAD_TOO_LARGE');

  const invalid = Readable.from([Buffer.from('{not json')]);
  invalid.headers = { 'content-type': 'application/json' };
  await assert.rejects(readJsonBody(invalid), error => error.status === 400 && error.code === 'INVALID_JSON');

  const array = Readable.from([Buffer.from('[]')]);
  array.headers = { 'content-type': 'application/json' };
  await assert.rejects(readJsonBody(array), error => error.status === 400 && error.code === 'INVALID_JSON');

  const wrongType = Readable.from([Buffer.from('title=hello')]);
  wrongType.headers = { 'content-type': 'application/x-www-form-urlencoded' };
  await assert.rejects(readJsonBody(wrongType), error => error.status === 415 && error.code === 'UNSUPPORTED_MEDIA_TYPE');

  const empty = Readable.from([]);
  empty.headers = {};
  assert.deepEqual(await readJsonBody(empty), {});
});

test('잘못된 JSON 요청과 지원하지 않는 API 경로를 처리한다', async () => {
  const app = await startApp();
  try {
    const client = makeClient(app.base);
    await client.login('admin.alpha');

    const malformed = await rawRequest(app.base, '/api/schedules', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Origin: app.base,
        Cookie: client.cookie
      },
      body: '{'
    });
    assert.equal(malformed.status, 400);
    assert.match(malformed.body, /INVALID_JSON/);

    const unknown = await client.request('/api/unknown');
    assert.equal(unknown.status, 404);
    assert.equal(unknown.data.error.code, 'NOT_FOUND');

    const wrongMethod = await client.request('/api/schedules', { method: 'PUT', body: {} });
    assert.equal(wrongMethod.status, 405);
    assert.equal(wrongMethod.data.error.code, 'METHOD_NOT_ALLOWED');
  } finally {
    await app.close();
  }
});
