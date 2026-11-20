'use strict';
// GAME-V13b: the server-game review screen shows what the manifest asks for ("이 게임이 신청한 것"), in the
// submitter's preview and in the reviewer's detail, with a one-line summary next to the approve buttons.
// Local synthetic pages only (every API call is answered by this file). Needs playwright (NODE_PATH) and a
// Chromium (TEST_BROWSER_EXECUTABLE), like the other browser tests.
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const launch = require('./browser_launch_options.js');

const root = path.resolve(__dirname, '..');
const origin = 'https://server-permissions.invalid';
const errors = [];
const dialogs = [];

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

const base = { runtime_type: 'server', visibility: 'private', version: '1.0.0', created_at: '2026-11-01T00:00:00Z', is_owner: false, reviewer_view: true };
const fullManifest = {
  runtime: { engine: 'node:20', port: 8080, entrypoint: 'node server.js' }, resources: { timeout_seconds: 900 },
  permissions: { identity: 'display_name', content_sharing: ['question_set', 'word_list'] },
  ui: { modals: true, pointer_lock: true, fullscreen: true, downloads: true },
  asset_packs: [{ id: 'eduworld-core', version: '1.2.0' }], storage: { persists_data: true },
};
const XSS = '<script>window.__pwned=1</script>';
const evilManifest = {
  runtime: {}, resources: {}, permissions: { content_sharing: [XSS] }, asset_packs: [{ id: XSS, version: '<img src=x onerror=window.__pwned=1>' }],
};
const submissions = {
  'sub-srv-full': { ...base, id: 'sub-srv-full', title: '모두 신청', status: 'pending_review', manifest: fullManifest },
  'sub-srv-old': { ...base, id: 'sub-srv-old', title: '옛 제출물', status: 'built', manifest: { runtime: {}, resources: {} } },
  'sub-srv-evil': { ...base, id: 'sub-srv-evil', title: '스크립트', status: 'pending_review', manifest: evilManifest },
  'sub-srv-ownerless': { ...base, id: 'sub-srv-ownerless', title: '알려 준 경우', status: 'pending_review', owner_is_operator: false,
    manifest: { runtime: {}, resources: {}, permissions: { identity: 'display_name' } } },
  'sub-srv-nomanifest': { ...base, id: 'sub-srv-nomanifest', title: '매니페스트 없음', status: 'pending_review', manifest: null },
};
let inspectManifest = fullManifest;

async function api(route) {
  const request = route.request();
  const p = new URL(request.url()).pathname;
  let value = {};
  if (p === '/api/essay/session') value = { role: 'teacher', id: 'synthetic-teacher', name: '합성 교사' };
  else if (p === '/api/essay/classes') value = [{ id: 'c1', name: '3학년 2반' }];
  else if (p === '/api/games/server-submissions') value = { submissions: Object.values(submissions), reviewer: true };
  else if (p === '/api/games/server-submissions/inspect') value = { valid: true, title: '검사 게임', manifest: inspectManifest, file_count: 3, package_bytes: 1024, package_hash: 'h', content_hash: 'c', reasons: [] };
  else if (p.startsWith('/api/games/server-submissions/') && submissions[p.split('/').pop()]) value = submissions[p.split('/').pop()];
  else if (p === '/api/games/submissions' || p === '/api/games/submissions/review' || p === '/api/games/server-submissions/review') value = { submissions: [], reviewer: true };
  else if (p === '/api/games/status') value = { games: [] };
  else if (p === '/api/games/catalog' || p === '/api/games/shares' || p === '/api/games/shares/mine') value = { catalog: [], shares: [] };
  else if (p === '/api/games/reports') value = { reports: [] };
  return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(value) });
}

async function newPage(browser) {
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  await context.route('**/*', async route => new URL(route.request().url()).pathname.startsWith('/api/') ? api(route) : assets(route));
  const page = await context.newPage();
  page.on('pageerror', error => errors.push(error.message));
  page.on('dialog', dialog => { dialogs.push(dialog.message()); dialog.dismiss(); });
  await page.goto(origin + '/cloud-games.html#manage');
  await page.waitForFunction(() => typeof document.getElementById('tab-manage') === 'object');
  return page;
}

async function openDetail(page, title) {
  const card = page.locator('#my-submissions section.card').filter({ hasText: title });
  await card.getByRole('button', { name: '제출 상세와 검증 결과 보기' }).first().click();
  const detail = page.locator('#submission-detail');
  await detail.locator('h3').filter({ hasText: title }).waitFor();
  return detail;
}

(async () => {
  const browser = await chromium.launch(launch);
  try {
    const page = await newPage(browser);

    // every item asked for: all lines, the operator-only note on the two operator-only lines, the summary
    let detail = await openDetail(page, '모두 신청');
    const box = detail.locator('.requested-permissions');
    assert.equal(await box.locator('h4').textContent(), '이 게임이 신청한 것');
    const lines = await box.locator('li').allTextContents();
    const joined = lines.join('\n');
    assert.match(joined, /학생·교사의 실제 이름을 게임 서버가 받습니다 운영자가 낸 게임만 승인됩니다\./);
    assert.ok(!/승인하면 거부됩니다/.test(joined), 'without owner info the stronger sentence is never shown');
    assert.match(joined, /브라우저 알림 창\(alert·confirm\)을 띄울 수 있습니다/);
    assert.match(joined, /마우스 포인터를 잠글 수 있습니다/);
    assert.match(joined, /전체 화면으로 바꿀 수 있습니다/);
    assert.match(joined, /파일을 내려받게 할 수 있습니다/);
    assert.match(joined, /자료 묶음을 받습니다: eduworld-core@1\.2\.0/);
    assert.match(joined, /교사가 만든 자료를 다른 교사와 나눌 수 있습니다: question_set, word_list 운영자가 낸 게임만 승인됩니다\./);
    assert.match(joined, /연결을 최대 15분 유지합니다/);
    assert.match(joined, /학급별 데이터를 서버에 보관합니다/);
    assert.ok(!/별명만 받습니다/.test(joined));
    assert.equal(await box.locator('p').count(), 0, 'no "nothing requested" line when something was requested');
    // 2 operator-only notes, in the lines that ask for them
    assert.equal(await box.locator('li strong').count(), 2);
    // summary next to the build-approval button
    const summary = '실제 이름 전달, 알림 창, 포인터 잠금, 전체 화면, 파일 내려받기, 자료 묶음, 자료 나눔(question_set, word_list), 연결 15분 유지, 학급 데이터 보관을(를) 신청한 게임입니다.';
    assert.equal(await detail.locator('p', { hasText: '을(를) 신청한 게임입니다.' }).textContent(), summary);
    const approveButton = detail.getByRole('button', { name: '이 제출의 빌드 승인' });
    assert.equal(await approveButton.evaluate(b => b.previousElementSibling.textContent), summary, 'the summary is the line right above the approve button');

    // an old submission asked for nothing; final approval shows the plain sentence
    detail = await openDetail(page, '옛 제출물');
    assert.equal(await detail.locator('.requested-permissions li').allTextContents().then(a => a.join('|')), '별명만 받습니다');
    assert.equal(await detail.locator('.requested-permissions p').textContent(), '추가로 신청한 것이 없습니다.');
    assert.equal(await detail.locator('p', { hasText: '추가로 신청한 것이 없는 게임입니다.' }).count(), 1);
    await detail.getByRole('button', { name: '빌드 아티팩트 및 불변 해시 최종 승인' }).waitFor();

    // a manifest that is missing altogether does not break the screen
    detail = await openDetail(page, '매니페스트 없음');
    assert.equal(await detail.locator('.requested-permissions p').textContent(), '추가로 신청한 것이 없습니다.');

    // if the server ever says the submitter is not the operator, the sentence gets stronger
    detail = await openDetail(page, '알려 준 경우');
    assert.match(await detail.locator('.requested-permissions li').first().textContent(), /운영자가 낸 게임만 승인됩니다\. 승인하면 거부됩니다\./);

    // submitter-written values are text, never markup
    detail = await openDetail(page, '스크립트');
    const evilText = await detail.locator('.requested-permissions').textContent();
    assert.ok(evilText.includes(XSS + '@<img src=x onerror=window.__pwned=1>'), 'asset pack id@version shown literally');
    assert.ok(evilText.includes('나눌 수 있습니다: ' + XSS));
    assert.equal(await detail.locator('.requested-permissions script, .requested-permissions img').count(), 0);
    assert.equal(await page.evaluate(() => window.__pwned), undefined, 'nothing ran');

    // the submitter's own preview (inspect result) shows the same block
    await page.locator('input[name="pkgType"][value="server"]').check();
    inspectManifest = fullManifest;
    await page.locator('#gameSubmissionFile').setInputFiles({ name: 'game.zip', mimeType: 'application/zip', buffer: Buffer.from('PK') });
    const preview = page.locator('#submission-inspect-result');
    await preview.locator('.requested-permissions').waitFor();
    assert.match(await preview.locator('.requested-permissions').textContent(), /학생·교사의 실제 이름을 게임 서버가 받습니다 운영자가 낸 게임만 승인됩니다\./);
    assert.match(await preview.locator('.requested-permissions').textContent(), /자료 묶음을 받습니다: eduworld-core@1\.2\.0/);

    inspectManifest = evilManifest;
    await page.locator('input[name="pkgType"][value="server"]').check();
    await page.locator('#gameSubmissionFile').setInputFiles({ name: 'evil.zip', mimeType: 'application/zip', buffer: Buffer.from('PK') });
    await preview.locator('.requested-permissions').waitFor();
    assert.ok((await preview.locator('.requested-permissions').textContent()).includes(XSS));
    assert.equal(await page.evaluate(() => window.__pwned), undefined);

    inspectManifest = { runtime: {}, resources: {} };
    await page.locator('input[name="pkgType"][value="server"]').check();
    await page.locator('#gameSubmissionFile').setInputFiles({ name: 'plain.zip', mimeType: 'application/zip', buffer: Buffer.from('PK') });
    await preview.locator('.requested-permissions p').waitFor();
    assert.equal(await preview.locator('.requested-permissions p').textContent(), '추가로 신청한 것이 없습니다.');

    assert.deepEqual(dialogs, []);
    assert.deepEqual(errors, []);
    console.log('PASS server game permissions: preview, reviewer detail, approve-button summary, text-only values');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
