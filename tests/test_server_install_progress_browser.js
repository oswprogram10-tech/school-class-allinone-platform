'use strict';
// GAME-V4b: install progress for server games, in the marketplace copy dialog and on the teacher's own
// install button. Local synthetic pages only (every API call is answered by this file); no Firebase, no
// deployment. Needs playwright (NODE_PATH) and a Chromium (TEST_BROWSER_EXECUTABLE), like the other browser tests.
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const launch = require('./browser_launch_options.js');

const root = path.resolve(__dirname, '..');
const origin = 'https://install-progress.invalid';
const calls = [];
const errors = [];
let installMode = 'ok';          // ok | fail | fail-once
let installFailures = 0;
let release = null;              // resolves the pending request
let installedDone = false;

function fileFor(pathname) {
  for (const base of ['cloud/site', '']) {
    const full = path.join(root, base, decodeURIComponent(pathname));
    if (fs.statSync(full, { throwIfNoEntry: false })?.isFile()) return full;
  }
  return null;
}

async function assets(route) {
  const url = new URL(route.request().url());
  const file = fileFor(url.pathname);
  if (!file) return route.fulfill({ status: 404, body: 'not found' });
  const type = file.endsWith('.css') ? 'text/css' : file.endsWith('.js') ? 'text/javascript' : 'text/html';
  return route.fulfill({ contentType: type + '; charset=utf-8', body: fs.readFileSync(file) });
}

const serverSubmission = {
  id: 'sub-srv-1', runtime_type: 'server', status: 'deployed', is_owner: true, title: '서버 퀴즈', version: '1.0.0',
  visibility: 'private', manifest: { resources: {} }, created_at: '2026-11-01T00:00:00Z',
};

async function api(route) {
  const request = route.request();
  const url = new URL(request.url());
  const p = url.pathname;
  const body = request.postDataJSON?.();
  calls.push({ path: p, method: request.method(), body });
  let status = 200;
  let value = {};
  if (p === '/api/essay/session') value = { role: 'teacher', id: 'synthetic-teacher', name: '합성 교사' };
  else if (p === '/api/essay/classes') value = [{ id: 'c1', name: '3학년 2반' }];
  else if (p === '/api/marketplace/search') value = { items: [], next_cursor: null };
  else if (p === '/api/marketplace/copy-and-assign' || p === '/api/games/server-submissions/sub-srv-1/install') {
    // The request stays open until the test lets it go, so the in-progress screen can be looked at.
    await new Promise(resolve => { release = resolve; });
    if (installMode === 'fail' || (installMode === 'fail-once' && installFailures++ === 0)) {
      status = 502;
      value = { error: '게임 서버를 만들지 못했습니다. 잠시 후 다시 시도해 주세요.' };
    } else if (p === '/api/marketplace/copy-and-assign') {
      value = { duplicate: body.idempotency_key === 'used-key', copy: { module_id: 'server-install-1', runnable: true,
        install_contract: 'install_server_game' }, assignment: {}, visible_to_students: false };
    } else {
      installedDone = true;
      value = { success: true, install_id: 'server-install-1' };
    }
  } else if (p === '/api/games/server-submissions') value = { submissions: [serverSubmission], reviewer: false };
  else if (p === '/api/games/server-submissions/sub-srv-1') value = serverSubmission;
  else if (p === '/api/games/submissions') value = { submissions: [], reviewer: false };
  else if (p === '/api/games/status') value = { games: [] };
  else if (p === '/api/games/usage') value = {};
  else if (p === '/api/games/catalog' || p === '/api/games/shares' || p === '/api/games/shares/mine') value = { catalog: [], shares: [] };
  else if (p === '/api/games/reports') value = { reports: [] };
  return route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(value) });
}

async function letRequestFinish(page) {
  await page.waitForFunction(() => true);
  for (let i = 0; i < 50 && !release; i++) await page.waitForTimeout(20);
  assert.ok(release, 'the request reached the fake server');
  const done = release;
  release = null;
  done();
}

async function newPage(browser, target) {
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  await context.route('**/*', async route => {
    const url = new URL(route.request().url());
    return url.pathname.startsWith('/api/') ? api(route) : assets(route);
  });
  const page = await context.newPage();
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(origin + target);
  return page;
}

const SERVER_ITEM = "{ type: 'game', runtime: 'server', id: 's1', title: '서버 퀴즈', version: '1.0.0' }";

(async () => {
  const browser = await chromium.launch(launch);
  try {
    // ---- marketplace copy dialog -------------------------------------------------------------
    let page = await newPage(browser, '/marketplace.html');
    await page.waitForFunction(() => typeof openCopy === 'function' && document.getElementById('copy-dialog'));
    await page.evaluate(`openCopy(${SERVER_ITEM})`);
    await page.locator('#copy-class option[value="c1"]').waitFor({ state: 'attached' });
    // Server games are installed, not copied: the dialog says so (2026-11-30 rehearsal).
    assert.equal(await page.locator('#copy-title').textContent(), '수업에 추가하고 바로 배정');
    assert.equal(await page.locator('#copy-form button[type="submit"]').textContent(), '수업에 추가하고 배정');
    await page.locator('#copy-class').selectOption('c1');
    await page.locator('#copy-reviewed').check();
    const submit = page.locator('#copy-form button[type="submit"]');

    installMode = 'fail-once';
    await submit.click();
    await page.locator('#copy-result').filter({ hasText: '게임 서버를 준비하는 중입니다. 1분쯤 걸립니다.' }).waitFor();
    assert.equal(await submit.isDisabled(), true, 'the button is locked while the server is being made');
    assert.equal(await page.locator('#copy-result').evaluate(el => el.classList.contains('busy')), true);
    await submit.click({ force: true }).catch(() => {});
    for (let i = 0; i < 50 && !release; i++) await page.waitForTimeout(20);
    assert.equal(calls.filter(c => c.path === '/api/marketplace/copy-and-assign').length, 1, 'a second click sends nothing');
    await letRequestFinish(page);
    await page.locator('#copy-result .copy-retry').waitFor();
    assert.match(await page.locator('#copy-result').textContent(), /게임 서버를 만들지 못했습니다/);
    assert.equal(await submit.isDisabled(), false);
    const firstKey = calls.find(c => c.path === '/api/marketplace/copy-and-assign').body.idempotency_key;

    await page.locator('#copy-result .copy-retry').click();
    await page.locator('#copy-result').filter({ hasText: '1분쯤 걸립니다' }).waitFor();
    assert.equal(await page.locator('#copy-result .copy-retry').count(), 0, 'the retry button is gone while it runs');
    await letRequestFinish(page);
    await page.locator('#copy-result').filter({ hasText: '서버형 게임은 승인된 실행본을 수업에 추가했습니다' }).waitFor();
    const keys = calls.filter(c => c.path === '/api/marketplace/copy-and-assign').map(c => c.body.idempotency_key);
    assert.equal(keys.length, 2);
    assert.equal(keys[0], firstKey);
    assert.equal(keys[1], firstKey, 'the retry sends the same idempotency key, so the server finishes the same job');
    assert.equal(await page.locator('#copy-result').evaluate(el => el.classList.contains('busy')), false);

    // a changed form is a different request: new key
    await submit.click();
    await letRequestFinish(page);
    await page.locator('#copy-result').filter({ hasText: '수업에 추가했습니다' }).waitFor();
    const third = calls.filter(c => c.path === '/api/marketplace/copy-and-assign').map(c => c.body.idempotency_key)[2];
    assert.notEqual(third, firstKey, 'after a success the next request is new');

    // a non-server item keeps the old wording and gets no retry button
    await page.evaluate("openCopy({ type: 'game', runtime: 'static', id: 's2', title: '정적', version: '1.0.0' })");
    await page.locator('#copy-class option[value="c1"]').waitFor({ state: 'attached' });
    await page.locator('#copy-class').selectOption('c1');
    await page.locator('#copy-reviewed').check();
    installMode = 'fail';
    await submit.click();
    await page.locator('#copy-result').filter({ hasText: '원본을 확인하고 사본을 만든 뒤 배정하는 중입니다' }).waitFor();
    await letRequestFinish(page);
    await page.locator('#copy-result').filter({ hasText: '다시 시도해 주세요' }).waitFor();
    assert.equal(await page.locator('#copy-result .copy-retry').count(), 0);
    await page.context().close();

    // ---- teacher's own install button -------------------------------------------------------------
    installMode = 'fail-once';
    installFailures = 0;
    page = await newPage(browser, '/cloud-games.html#manage');
    await page.waitForFunction(() => typeof document.getElementById('tab-manage') === 'object');
    await page.getByRole('button', { name: '제출 상세와 검증 결과 보기' }).first().click();
    const install = page.getByRole('button', { name: '배포된 게임을 수업에 추가', exact: true });
    await install.waitFor();
    assert.equal(await install.isDisabled(), true, 'locked until the check box is ticked');
    await page.locator('#serverInstallAck').check();
    assert.equal(await install.isEnabled(), true);

    await install.click();
    const progress = page.locator('.server-install-progress');
    await progress.filter({ hasText: '게임 서버를 준비하는 중입니다. 1분쯤 걸립니다.' }).waitFor();
    assert.equal(await progress.getAttribute('role'), 'status');
    assert.equal(await install.isDisabled(), true, 'locked while the request runs');
    await install.click({ force: true }).catch(() => {});
    for (let i = 0; i < 50 && !release; i++) await page.waitForTimeout(20);
    assert.equal(calls.filter(c => c.path.endsWith('/sub-srv-1/install')).length, 1);
    await letRequestFinish(page);
    await progress.filter({ hasText: '게임 서버를 만들지 못했습니다' }).waitFor();
    const retry = page.getByRole('button', { name: '다시 시도', exact: true });
    await retry.waitFor();
    assert.equal(await install.isEnabled(), true);

    await retry.click();
    await progress.filter({ hasText: '1분쯤 걸립니다' }).waitFor();
    assert.equal(await retry.isHidden(), true);
    await letRequestFinish(page);
    await page.locator('#notice').filter({ hasText: '내 계정에 서버형 게임을 성공적으로 설치했습니다' }).waitFor();
    assert.equal(installedDone, true);
    assert.equal(calls.filter(c => c.path.endsWith('/sub-srv-1/install')).length, 2);
    await page.context().close();

    assert.deepEqual(errors, []);
    console.log('PASS install progress: marketplace dialog and teacher install button (9 checks groups)');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
