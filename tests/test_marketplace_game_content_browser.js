'use strict';
// GAME-S5: game content shares on the marketplace screen. Local synthetic pages only (every API call is
// answered by this file); no Firebase, no deployment. Needs playwright (NODE_PATH) and a Chromium
// (TEST_BROWSER_EXECUTABLE), like the other browser tests.
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const launch = require('./browser_launch_options.js');

const root = path.resolve(__dirname, '..');
const origin = 'https://game-content.invalid';
const calls = [];
const errors = [];
const XSS = '<img src=x onerror="window.__xss=1"><script>window.__xss=1</script>';
let reviewer = false;
let contentItems = [];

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

const ID_A = 'a'.repeat(64);   // someone else's, known game
const ID_B = 'b'.repeat(64);   // my own, unknown game and kind, hostile text
const ID_C = 'c'.repeat(64);

function row(id, extra) {
  return { type: 'game_content', id, title: '문제 세트 1', description: '설명', subject: '수학', grade_band: '초3-4',
    tags: ['분수'], game_id: 'tg-edu-runner-3d', kind: 'question_set', bytes: 120, published_at: '2026-11-18T01:00:00Z',
    is_owner: false, ...extra };
}

async function api(route) {
  const request = route.request();
  const url = new URL(request.url());
  const p = url.pathname;
  const body = request.postDataJSON?.();
  calls.push({ path: p, method: request.method(), body, search: url.search });
  let status = 200;
  let value = {};
  if (p === '/api/essay/session') value = { role: 'teacher', id: 'synthetic-teacher', name: '합성 교사' };
  else if (p === '/api/marketplace/payments/config') value = { enabled: false };
  else if (p === '/api/marketplace/reports') {
    value = reviewer ? { reviewer: true, reports: [
      { id: 'r1', report_type: 'game_content', share_title: '신고된 자료', status: 'open', reporter_id: 't9',
        created_at: '2026-11-19T00:00:00Z', reason: XSS },
      { id: 'r2', report_type: 'game_content', share_title: '내려간 자료', status: 'withdrawn', reporter_id: 't9',
        created_at: '2026-11-18T00:00:00Z', reason: '이유', review_note: '확인' },
      { id: 'r3', report_type: 'problem', share_title: '문항', status: 'open', reporter_id: 't9',
        created_at: '2026-11-17T00:00:00Z', reason: '이유' }] } : { reviewer: false, reports: [] };
  } else if (p.startsWith('/api/marketplace/reports/') && p.endsWith('/review')) value = { id: 'r1', status: body.decision };
  else if (p === '/api/marketplace/search') {
    const type = url.searchParams.get('type');
    const items = type === 'game_content' || type === 'all' ? contentItems : [];
    value = { items, next_cursor: null };
  } else if (p === '/api/marketplace/item') {
    const id = url.searchParams.get('id');
    const base = contentItems.find(item => item.id === id);
    if (url.searchParams.get('type') !== 'game_content' || !base) { status = 404; value = { error: '없음' }; }
    else value = { ...base, author_name: base.author_name || '김교사', game_version: '1.2.0', content_sha256: 'f'.repeat(64),
      import_count: 3, can_download: false, import_guide: base.import_guide === undefined
        ? "이 게임을 열어 '나눔에서 가져오기'에서 받으세요." : base.import_guide };
  } else if (/^\/api\/marketplace\/game_content\/[0-9a-f]{64}\/report$/.test(p)) value = { id: 'rep', status: 'open', already_reported: false };
  else if (p === '/api/essay/game-content-share-withdraw') value = { id: body.id, status: 'withdrawn' };
  else if (p === '/api/essay/my-game-content-shares') value = { items: [
    { id: ID_A, title: '내 자료', game_id: 'tg-eduworld-3d', kind: 'lesson', game_version: '1.0.0', published_at: '2026-11-18T01:00:00Z', status: 'published', hidden: false },
    { id: ID_B, title: '숨은 자료', game_id: 'tg-edu-runner-3d', kind: 'question_set', game_version: '1.0.0', published_at: '2026-11-17T01:00:00Z', status: 'hidden', hidden: true },
    { id: ID_C, title: '철회 자료', game_id: 'x', kind: 'y', game_version: '1.0.0', published_at: '2026-11-16T01:00:00Z', status: 'withdrawn', hidden: false }] };
  else if (p === '/api/essay/my-problem-shares') value = { shares: [] };
  else if (p === '/api/marketplace/collections') value = { collections: [] };
  return route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(value) });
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

(async () => {
  const browser = await chromium.launch(launch);
  try {
    // 1) empty state: the tab is there, the old tabs are untouched
    contentItems = [];
    let page = await newPage(browser, '/marketplace.html#tab=game_content');
    await page.locator('#market-status').filter({ hasText: '아직 나눈 게임 자료가 없습니다.' }).waitFor();
    assert.equal(await page.locator('.tab[data-tab="game_content"]').textContent(), '게임 자료');
    assert.equal(await page.locator('.tab[data-tab="game_content"]').getAttribute('aria-selected'), 'true');
    assert.equal(await page.locator('#fit-row').isHidden(), true, 'fit filters do not apply to game content');
    assert.equal(calls.some(c => c.path === '/api/marketplace/search' && c.search.includes('type=game_content')), true);
    await page.locator('.tab[data-tab="all"]').click();
    // MKMAIN: 'all' with no text or condition is the rows screen now; with nothing shared it says so.
    await page.locator('#market-status').filter({ hasText: '아직 공유된 자료가 없습니다.' }).waitFor();
    assert.equal(await page.locator('#fit-row').evaluate(el => el.hidden), false);
    await page.locator('.tab[data-tab="problem"]').click();
    await page.locator('.tab[data-tab="problem"][aria-selected="true"]').waitFor();
    await page.context().close();

    // 2) cards, hostile text, unknown game and kind
    contentItems = [
      row(ID_A),
      row(ID_B, { title: XSS, description: XSS, tags: [XSS], game_id: 'tg-future<b>x</b>', kind: 'new_kind', is_owner: true,
        author_name: XSS }),
      row(ID_C, { game_id: 'tg-eduworld-3d', kind: 'lesson', import_guide: '' }),
    ];
    page = await newPage(browser, '/marketplace.html#tab=game_content');
    await page.locator('.market-card').nth(2).waitFor();
    const cards = page.locator('.market-card');
    assert.equal(await cards.count(), 3);
    // MKMAIN: the kind is the first part of the info line (with its colour dot) instead of a badge.
    assert.match(await cards.nth(0).locator('.mk-card-kind').textContent(), /^게임 자료 · /);
    assert.equal(await cards.nth(0).locator('.mk-dot').getAttribute('data-kind'), 'game_content');
    const first = await cards.nth(0).textContent();
    assert.match(first, /에듀런 3D · 문제 세트/);
    assert.match(first, /수학/);
    assert.match(first, /초3-4/);
    // MKMAIN: the poster card shows no tags (the detail does).
    assert.doesNotMatch(first, /검토 확인 불가|ZIP|다운로드/);
    assert.match(await cards.nth(2).textContent(), /EduWorld 3D · 수업/);
    // unknown ids are shown as they are, as text
    assert.match(await cards.nth(1).textContent(), /tg-future<b>x<\/b> · new_kind/);
    // MKCOVER: every card now has its own cover cell image (alt ends with 표지); only elements made from the text count.
    assert.equal(await cards.nth(1).locator('img:not([alt$="표지"]), script, b').count(), 0, 'no element was made from the text');
    assert.equal(await cards.nth(1).locator('.mine-tag').count(), 1);
    assert.equal(await page.evaluate(() => window.__xss), undefined);

    // 3) detail of someone else's: no download or copy, guide, report path
    await cards.nth(0).locator('.mk-card-btn').click();
    const detail = page.locator('#detail-body');
    await detail.getByText('올린 사람').waitFor();
    const text = await detail.textContent();
    assert.match(text, /김교사/);
    assert.match(text, /가져간 횟수/);
    assert.match(text, /3번/);
    assert.match(text, /나눔에서 가져오기/);
    for (const label of ['파일 다운로드', '복사', '내 문제은행', '내 게임에 추가', '컬렉션']) {
      assert.doesNotMatch(text, new RegExp(label), label + ' must not be offered');
    }
    assert.equal(await detail.getByRole('button').filter({ hasText: /다운로드|복사|가져오기|수업에 추가/ }).count(), 0);
    assert.equal(await detail.getByRole('button', { name: '나눔 철회' }).count(), 0);
    assert.match(page.url(), /#.*id=a{64}.*type=game_content|#.*type=game_content.*id=a{64}/);
    await detail.getByRole('button', { name: '게임 자료 신고' }).click();   // empty reason: nothing sent
    assert.equal(calls.some(c => c.path.endsWith('/report')), false);
    await page.locator('#confirm-ok').click();
    await detail.locator('textarea').fill('부적절한 내용');
    await detail.getByRole('button', { name: '게임 자료 신고' }).click();
    await page.locator('#confirm-ok').click();
    await page.locator('#market-status').filter({ hasText: '신고를 접수했습니다' }).waitFor();
    const report = calls.find(c => c.path === `/api/marketplace/game_content/${ID_A}/report`);
    assert.ok(report, 'the game content report path is called');
    assert.deepEqual(report.body, { reason: '부적절한 내용' });
    await page.locator('#detail-close').click();

    // 4) detail of mine with hostile text: withdraw, no report; the text stays text
    await cards.nth(1).locator('.mk-card-btn').click();
    await detail.getByText('올린 사람').waitFor();
    assert.equal(await detail.locator('img:not([alt$="표지"]), script').count(), 0);  // MKCOVER: the detail shows its cover cell
    assert.match(await detail.textContent(), /<img src=x onerror=/);
    assert.equal(await detail.getByRole('button', { name: '게임 자료 신고' }).count(), 0);
    await detail.getByRole('button', { name: '나눔 철회' }).click();
    await page.locator('#confirm-ok').click();
    await page.waitForFunction(() => !document.getElementById('detail-dialog').open);
    const withdraw = calls.find(c => c.path === '/api/essay/game-content-share-withdraw');
    assert.deepEqual(withdraw.body, { id: ID_B });
    assert.equal(await page.evaluate(() => window.__xss), undefined);

    // the server's own guide is replaced by the default one when it is empty
    await cards.nth(2).locator('.mk-card-btn').click();
    await detail.getByText('올린 사람').waitFor();
    assert.match(await detail.textContent(), /마켓에서 EduWorld 3D을\(를\) 수업에 추가한 뒤, 게임의 교사 화면 '나눔' 탭에서 이 제목을 찾아 가져오세요/);
    await page.locator('#detail-close').click();

    // 5) mine list
    await page.locator('#mine-menu-button').click();   // MKMAIN: 내 자료 is in the 내 자료 menu now
    await page.locator('#open-mine').click();
    await page.locator('#mine-body').getByText('게임 자료 나눔').waitFor();
    const mine = await page.locator('#mine-body').textContent();
    assert.match(mine, /내 자료 \(EduWorld 3D · 수업\)/);
    assert.match(mine, /숨은 자료 \(에듀런 3D · 문제 세트\)/);
    assert.match(mine, /운영자가 숨김/);
    assert.match(mine, /철회됨/);
    await page.context().close();

    // 6) direct link: the detail opens from the address; a login return keeps the same hash
    page = await newPage(browser, `/marketplace.html#tab=game_content&id=${ID_A}&type=game_content`);
    await page.locator('#detail-body').getByText('올린 사람').waitFor();
    assert.equal(await page.locator('#detail-dialog').evaluate(el => el.open), true);
    const item = calls.filter(c => c.path === '/api/marketplace/item').pop();
    assert.equal(item.search, `?type=game_content&id=${ID_A}`);
    await page.context().close();
    // a bad id from the address is a plain error, not a crash
    page = await newPage(browser, `/marketplace.html#type=game_content&id=${'d'.repeat(64)}`);
    await page.locator('#market-status').filter({ hasText: '없음' }).waitFor();
    await page.context().close();

    // 7) report review screen
    reviewer = true;
    page = await newPage(browser, '/marketplace.html');
    await page.locator('#more-menu-button').click();   // MKMAIN: 자료 신고 검토 is in the 더 보기 menu now
    await page.locator('#open-reports').waitFor({ state: 'visible' });
    await page.locator('#open-reports').click();
    const reports = page.locator('#report-body');
    await reports.getByText('게임 자료 · 신고된 자료').waitFor();
    const reportText = await reports.textContent();
    assert.match(reportText, /게임 자료 · 내려간 자료/);
    assert.match(reportText, /상태: 접수/);
    assert.match(reportText, /상태: 숨김 처리/);
    assert.match(reportText, /문항 · 문항/);
    assert.equal(await reports.locator('img, script').count(), 0);
    assert.equal(await page.evaluate(() => window.__xss), undefined);
    const sections = reports.locator('section');
    assert.equal(await sections.nth(0).getByRole('button', { name: '숨김으로 처리' }).count(), 1);
    assert.equal(await sections.nth(0).getByRole('button', { name: '게시 중단으로 처리' }).count(), 0);
    assert.equal(await sections.nth(2).getByRole('button', { name: '게시 중단으로 처리' }).count(), 1);
    await sections.nth(0).getByRole('button', { name: '숨김으로 처리' }).click();
    assert.match(await page.locator('#confirm-message').textContent(), /게임 자료를 숨길까요/);
    await page.locator('#confirm-ok').click();
    await page.locator('#market-status').filter({ hasText: '게임 자료 숨김을 기록했습니다' }).waitFor();
    const review = calls.find(c => c.path === '/api/marketplace/reports/r1/review');
    assert.equal(review.body.decision, 'withdrawn');
    await page.context().close();

    assert.deepEqual(errors, []);
    console.log('PASS marketplace game content: tab, cards, detail, report, withdraw, mine, direct link, report review');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
