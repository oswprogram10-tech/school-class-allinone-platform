'use strict';
// Static checks for the teacher marketplace UI. These do not replace a real
// browser run or a live approval/deployment check; they catch removed actions,
// unsafe HTML, and wording that would claim a server game is runnable before
// the server-side approval/install contract has succeeded.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.join(__dirname, '..');
const script = fs.readFileSync(path.join(root, 'cloud', 'site', 'marketplace.js'), 'utf8');
const html = fs.readFileSync(path.join(root, 'cloud', 'site', 'marketplace.html'), 'utf8');

test('A16 server game detail offers approved install-and-assign and keeps download', () => {
  // The server-game branch no longer hides the action behind "file only".
  assert.match(script, /detail\.runtime === 'server'/);
  assert.match(script, /수업에 추가하고 바로 배정/);
  assert.match(script, /승인된 서버형 실행본을 수업에 추가하고 선택한 학급에 성찰 활동을 배정할까요/);
  assert.match(script, /openCopy\(detail\)/);
  assert.match(script, /\/api\/marketplace\/copy-and-assign/);
  assert.doesNotMatch(script, /SERVER_GAME_SOURCE_ONLY/);
  assert.doesNotMatch(script, /이 화면에서는 실행하거나 설치하지 않으며/);
  // The copy-and-assign response explains the install contract and room launch.
  assert.match(script, /install_contract === 'install_server_game'/);
  assert.match(script, /게임 관제실에서 이 게임 ID로 학급 방을 열어 진행하세요/);
  // Download stays available for every kind of item.
  assert.match(script, /'파일 다운로드'/);
  assert.match(script, /download\(kind, detail\.id, detail\.version\)/);
  // Detail text distinguishes approved install from unverified runnable claims.
  assert.match(script, /승인·배포 해시가 일치할 때만 내 계정에 실행본을 수업에 추가할 수 있습니다/);
  assert.match(script, /승인된 격리 실행 환경/);
  assert.match(script, /철회·미승인·실행 불가 상태이면 수업에 추가되지 않습니다/);
  // UI output stays text-only.
  assert.doesNotMatch(script, /innerHTML/);
});

test('A16 copy dialog carries the server install warning and existing confirmation', () => {
  assert.match(html, /id="copy-dialog"/);
  assert.match(html, /id="copy-reviewed"/);
  assert.match(html, /내용·출처·검토 상태를 확인했습니다/);
  assert.match(script, /승인된 서버형 실행본을 수업에 추가한 뒤 배정합니다/);
  assert.match(script, /if \(!\$\('copy-reviewed'\)\.checked\)/);
  // The shared dialog names the action by item: server games are installed, everything else copied.
  assert.match(html, /id="copy-submit"/);
  assert.match(script, /\$\('copy-title'\)\.textContent = serverInstall \? '수업에 추가하고 바로 배정' : '복사 후 바로 배정'/);
  assert.match(script, /\$\('copy-submit'\)\.textContent = serverInstall \? '수업에 추가하고 배정' : '복사 후 배정'/);
});

test('A15 marketplace detail separates recorded "none" from unrecorded metadata', () => {
  assert.match(script, /fit\.devices_recorded === false \? '미기록'/);
  assert.match(script, /fit\.materials_recorded === false \? '미기록'/);
  assert.match(script, /'기록상 필요 없음'/);
  assert.match(script, /metadata_source === 'author'/);
  assert.match(script, /게시자 입력 \(검토자 확인 아님\)/);
  assert.match(script, /metadata_provenance/);
  assert.match(script, /standard_ids/);
});

const cloudGamesScript = fs.readFileSync(path.join(root, 'cloud', 'site', 'cloud-games.js'), 'utf8');

test('Teacher submission and marketplace status badges distinguish all 8 states and visibility', () => {
  // Submission visibility controls in cloud-games.js
  assert.match(cloudGamesScript, /submission-visibility-select/);
  assert.match(cloudGamesScript, /마켓플레이스 공개/);
  assert.match(cloudGamesScript, /비공개 \(제출자·권한 있는 검토자만 열람\)/);
  assert.doesNotMatch(cloudGamesScript, /비공개 \(본인 전용\)/);
  assert.match(cloudGamesScript, /pkgVisibility/);
  assert.match(cloudGamesScript, /let packageVisibility = 'private'/);
  assert.match(cloudGamesScript, /radPrivate\.checked = true/);
  assert.match(cloudGamesScript, /packageVisibility='private';radPrivate\.checked=true/);
  assert.match(cloudGamesScript, /비공개 \(기본값/);
  assert.doesNotMatch(cloudGamesScript, /마켓플레이스 공개 \(기본\)/);
  assert.match(cloudGamesScript, /rights_confirmed/);
  assert.match(cloudGamesScript, /serverSharePrivacyRe/);
  assert.match(cloudGamesScript, /staticReSharePrivacy/);
  assert.match(cloudGamesScript, /privacy_reviewed:privacy\.input\.checked/);

  // Status badge distinctions in cloud-games.js
  assert.match(cloudGamesScript, /검토 대기/);
  assert.match(cloudGamesScript, /검토 거절/);
  assert.match(cloudGamesScript, /빌드 대기·진행/);
  assert.match(cloudGamesScript, /빌드 완료·최종 승인 대기/);
  assert.match(cloudGamesScript, /배포 대기/);
  assert.match(cloudGamesScript, /배포 실패/);
  assert.match(cloudGamesScript, /비공개 승인 완료/);
  assert.match(cloudGamesScript, /마켓플레이스 게시 완료/);
  assert.match(cloudGamesScript, /게시 철회/);

  // Marketplace detail distinguishes publication, downloadability, and ThinkGrow runnable status
  assert.match(script, /공개 게시 상태/);
  assert.match(script, /다운로드 가능 여부/);
  assert.match(script, /ThinkGrow 서버 실행 가능 여부/);
  assert.match(script, /실행 준비 미완료 사유/);
});

function sourceFunction(name, params) {
  const match = new RegExp('function ' + name + '\\(' + params + '\\) \\{([\\s\\S]*?)\\n\\}').exec(script);
  assert.ok(match, name + ' is missing from marketplace.js');
  return new Function(...params.split(',').map(value => value.trim()), match[1]);
}

test('Marketplace: the conditions live in a side panel (bottom sheet on a phone); search and chips stay outside', () => {
  const panelStart = html.indexOf('<dialog id="filter-panel"');
  const panelEnd = html.indexOf('</dialog>', panelStart);
  assert.ok(panelStart > -1 && panelEnd > panelStart, 'filters are wrapped in the filter panel dialog');
  assert.doesNotMatch(html, /<details/, 'the folded section is gone');
  assert.doesNotMatch(html, /id="more-filters"/);
  assert.ok(html.indexOf('id="search-form"') < panelStart);
  assert.ok(html.indexOf('role="tablist"') < panelStart);
  for (const id of ['filter-row', 'fit-row', 'reset-filters', 'filter-subject', 'filter-grade', 'filter-qtype']) {
    const at = html.indexOf('id="' + id + '"');
    assert.ok(at > panelStart && at < panelEnd, id + ' stays inside the filter panel');
  }
  assert.match(html, /<dialog id="filter-panel"[^>]*>/);
  assert.doesNotMatch(/<dialog id="filter-panel"[^>]*>/.exec(html)[0], /\bopen\b/, 'the panel starts closed');
});

test('Marketplace: active filter count follows the search params rules', () => {
  const count = sourceFunction('activeFilterCount', 's');
  assert.equal(count({}), 0);
  assert.equal(count({ subject: '과학', device: 'unknown' }), 2);
  assert.equal(count({ q: '태양계' }), 0);
  assert.equal(count({ tab: 'problem', material_subtype: 'pdf' }), 0);
  assert.equal(count({ tab: 'class_material', material_subtype: 'pdf' }), 1);
  assert.equal(count({ tab: 'class_material', material_subtype: 'pdf', app_kind: 'web_app' }), 2);
});

test("Marketplace: '미기록' is sent as unknown and shown back as 미기록", () => {
  const toValue = sourceFunction('fitFilterValue', 'text');
  const toLabel = sourceFunction('fitFilterLabel', 'value');
  assert.equal(toValue(' 미기록 '), 'unknown');
  assert.equal(toValue('태블릿'), '태블릿');
  assert.equal(toValue(''), '');
  assert.equal(toLabel('unknown'), '미기록');
  assert.equal(toLabel('태블릿'), '태블릿');
});

test('Marketplace: no developer wording on the main screen', () => {
  assert.doesNotMatch(html, /미기록=unknown/);
  assert.doesNotMatch(html, /테스트 결제 내역/);
  assert.doesNotMatch(script, /테스트 결제 내역/);
  const button = /<button[^>]*id="open-payment-orders"[^>]*>([^<]*)<\/button>/.exec(html);
  assert.ok(button, 'the payment orders button exists');
  assert.equal(button[1].trim(), '결제 내역');
  assert.match(button[0], /\bhidden\b/);
  assert.match(script, /\$\('open-payment-orders'\)\.hidden = paymentConfig\.enabled/);
});

test('Marketplace: material subtype and app kind reach the search state', () => {
  const toState = sourceFunction('materialFilterState', 'subtype, appKind');
  assert.deepEqual(toState('pdf', 'web_app'), { material_subtype: 'pdf', app_kind: '' });
  assert.deepEqual(toState('app', 'web_app'), { material_subtype: 'app', app_kind: 'web_app' });
  assert.deepEqual(toState('', ''), { material_subtype: '', app_kind: '' });
  const commonChange = script.slice(
    script.indexOf("for (const id of ['filter-subject'"),
    script.indexOf("$('filter-category').addEventListener"));
  assert.match(commonChange, /materialFilterState\(/);
});

test('Marketplace: app kind is shown only for the app subtype', () => {
  const visibility = /function applyFilterVisibility\(\) \{([\s\S]*?)\n\}/.exec(script);
  assert.ok(visibility, 'applyFilterVisibility is missing from marketplace.js');
  assert.match(visibility[1], /filter-app-kind-wrap/);
  assert.match(visibility[1], /material_subtype !== 'app'/);
});

const appConverterScript = fs.readFileSync(path.join(root, 'cloud', 'site', 'app-converter.js'), 'utf8');
const confirmScript = fs.readFileSync(path.join(root, 'cloud', 'site', 'market-confirm.js'), 'utf8');

function stripComments(source) {
  return source.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/.*$/gm, '');
}

test('Marketplace: no browser confirm or alert dialogs remain', () => {
  const marketplaceCode = stripComments(script);
  const converterCode = stripComments(appConverterScript);
  assert.doesNotMatch(marketplaceCode, /\b(window\.)?(confirm|alert)\(/);
  assert.doesNotMatch(converterCode, /\b(window\.)?(confirm|alert)\(/);
  assert.doesNotMatch(marketplaceCode, /\b(window\.)?prompt\(/);
  assert.doesNotMatch(converterCode, /\b(window\.)?prompt\(/);
  assert.equal((marketplaceCode.match(/await marketPrompt\(/g) || []).length, 3);
  const calls = (marketplaceCode.match(/marketConfirm\(/g) || []).length
    + (converterCode.match(/marketConfirm\(/g) || []).length;
  assert.ok(calls >= 13, 'marketConfirm is used for every confirmation (' + calls + ')');
  for (const id of ['confirm-dialog', 'confirm-ok', 'confirm-cancel', 'confirm-field', 'confirm-input']) {
    assert.match(html, new RegExp('id="' + id + '"'));
  }
  const confirmAt = html.indexOf('src="/market-confirm.js"');
  assert.ok(confirmAt > -1, 'market-confirm.js is loaded');
  assert.ok(confirmAt < html.indexOf('src="/marketplace.js"'), 'market-confirm.js loads before marketplace.js');
  assert.ok(confirmAt < html.indexOf('src="/app-converter.js"'), 'market-confirm.js loads before app-converter.js');
});

test('Marketplace: confirm dialog resolves true on OK and false on cancel or Esc', async () => {
  const vm = require('node:vm');
  function fakeElement() {
    const handlers = new Map();
    return {
      hidden: false, textContent: '', open: false, focused: 0, closeCalls: 0,
      classList: {
        values: new Set(),
        add(name) { this.values.add(name); },
        remove(name) { this.values.delete(name); },
        contains(name) { return this.values.has(name); },
      },
      addEventListener(type, handler) {
        const list = handlers.get(type) || [];
        list.push(handler);
        handlers.set(type, list);
      },
      removeEventListener(type, handler) {
        const list = handlers.get(type) || [];
        const index = list.indexOf(handler);
        if (index > -1) list.splice(index, 1);
      },
      emit(type, event = { preventDefault() {} }) {
        for (const handler of [...(handlers.get(type) || [])]) handler(event);
      },
      showModal() { this.open = true; },
      close() { this.open = false; this.closeCalls += 1; },
      focus() { this.focused += 1; },
    };
  }
  const dialog = fakeElement(), title = fakeElement(), message = fakeElement(),
    ok = fakeElement(), cancel = fakeElement(), opener = fakeElement();
  const context = { window: {}, document: { activeElement: opener, getElementById: () => null } };
  vm.runInNewContext(confirmScript, context);
  const ask = context.window.createMarketConfirm({ dialog, title, message, ok, cancel });

  let answer = ask('삭제할까요?', { okLabel: '삭제', danger: true });
  assert.equal(title.textContent, '확인');
  assert.equal(message.textContent, '삭제할까요?');
  assert.equal(ok.textContent, '삭제');
  assert.equal(ok.classList.contains('pill-danger'), true);
  ok.emit('click');
  assert.equal(await answer, true);
  assert.equal(dialog.closeCalls, 1);
  assert.equal(opener.focused, 1);

  answer = ask('취소할까요?');
  assert.equal(ok.classList.contains('pill-danger'), false);
  cancel.emit('click');
  assert.equal(await answer, false);

  answer = ask('Esc로 닫을까요?');
  dialog.emit('cancel');
  assert.equal(await answer, false);

  answer = ask('알림입니다.', { alertOnly: true, okLabel: '확인' });
  assert.equal(cancel.hidden, true);
  ok.emit('click');
  assert.equal(await answer, true);
});

test('Marketplace: prompt mode resolves the typed text on OK and null on cancel or Esc', async () => {
  const vm = require('node:vm');
  function fakeElement() {
    const handlers = new Map();
    return {
      hidden: false, textContent: '', value: '', open: false, focused: 0,
      classList: { values: new Set(), add(n) { this.values.add(n); }, remove(n) { this.values.delete(n); } },
      addEventListener(type, h) { handlers.set(type, [...(handlers.get(type) || []), h]); },
      removeEventListener(type, h) { handlers.set(type, (handlers.get(type) || []).filter(x => x !== h)); },
      emit(type, event = { preventDefault() {} }) { for (const h of [...(handlers.get(type) || [])]) h(event); },
      showModal() { this.open = true; },
      close() { this.open = false; },
      focus() { this.focused += 1; },
    };
  }
  const [dialog, title, message, ok, cancel, field, input] = Array.from({ length: 7 }, fakeElement);
  const context = { window: {}, document: { activeElement: null, getElementById: () => null } };
  vm.runInNewContext(confirmScript, context);
  const ask = context.window.createMarketConfirm({ dialog, title, message, ok, cancel, field, input });

  let answer = ask('승인 의견?', { prompt: { value: '확인 완료' } });
  assert.equal(field.hidden, false);
  assert.equal(input.value, '확인 완료');
  assert.equal(input.focused, 1);
  input.value = '서명 확인';
  ok.emit('click');
  assert.equal(await answer, '서명 확인');

  answer = ask('반려 사유?', { prompt: {} });
  assert.equal(input.value, '');
  cancel.emit('click');
  assert.equal(await answer, null);

  answer = ask('환불 사유?', { prompt: {} });
  dialog.emit('cancel');
  assert.equal(await answer, null);

  answer = ask('그냥 확인?');
  assert.equal(field.hidden, true);
  ok.emit('click');
  assert.equal(await answer, true);
});

test('Marketplace: app kind select is cleared when the subtype is not app', () => {
  const commonChange = script.slice(
    script.indexOf("for (const id of ['filter-subject'"),
    script.indexOf("$('filter-category').addEventListener"));
  assert.match(commonChange, /\$\('filter-app-kind'\)\.value = ''/);
  assert.ok(commonChange.indexOf("$('filter-app-kind').value = ''")
    > commonChange.indexOf('materialFilterState('));
});

test('GAME-V4b: server game install shows progress, locks the button and retries with the same key', () => {
  assert.match(script, /게임 서버를 준비하는 중입니다\. 1분쯤 걸립니다\./);
  assert.match(script, /submitButton\.disabled = true/);
  assert.match(script, /state\.copyAttempt = \{ fingerprint, key: newIdempotencyKey\(\) \}/);
  assert.match(script, /textContent: '다시 시도'/);
  assert.match(cloudGamesScript, /게임 서버를 준비하는 중입니다\. 1분쯤 걸립니다\./);
  assert.match(cloudGamesScript, /const retryBtn=node\('button','다시 시도'\)/);
  assert.match(cloudGamesScript, /if\(installing\)return;/);
  // the existing notice is used; no new alert or confirm
  assert.doesNotMatch(script, /alert\(|confirm\(/);
  assert.doesNotMatch(cloudGamesScript, /alert\(/);
});

test('GAME-S5: game content tab, labels and detail without download or copy', () => {
  assert.match(html, /data-tab="game_content"[^>]*>게임 자료</);
  assert.match(script, /'class_material', 'game_content'\]\.includes\(params\.get\('tab'\)\)/);
  assert.match(script, /'class_material', 'game_content'\]\.includes\(params\.get\('type'\)\)/);
  assert.ok(script.includes("'tg-edu-runner-3d': '에듀런 3D'") && script.includes("'tg-eduworld-3d': 'EduWorld 3D'"));
  assert.ok(script.includes("question_set: '문제 세트'") && script.includes("lesson: '수업'"));
  const detail = /function renderGameContentDetail\(detail\) \{([\s\S]*?)\r?\n\}\r?\n/.exec(script);
  assert.ok(detail, 'renderGameContentDetail exists');
  assert.doesNotMatch(detail[1], /download\(|openCopy|파일 다운로드|\/install|collectionControl/);
  assert.match(detail[1], /game-content-share-withdraw/);
  assert.match(detail[1], /game_content\/' \+ encodeURIComponent\(detail\.id\) \+ '\/report/);
  assert.doesNotMatch(detail[1], /innerHTML/);
  assert.match(script, /아직 나눈 게임 자료가 없습니다\./);
  assert.match(script, /my-game-content-shares/);
  assert.match(script, /hidden: '운영자가 숨김'/);
  assert.match(script, /game_content: '게임 자료'/);
  assert.match(script, /'숨김으로 처리'/);
  assert.doesNotMatch(script, /중학|고등학/);
});

/* ===================================================================== MKMAIN */
const cssText = fs.readFileSync(path.join(root, 'cloud', 'site', 'marketplace.css'), 'utf8');

test('MKMAIN: every id marketplace.js uses is still in the page, and the new parts are there', () => {
  const used = new Set();
  for (const match of script.matchAll(/\$\('([a-z0-9-]+)'\)/g)) used.add(match[1]);
  for (const match of (script + fs.readFileSync(path.join(root, 'cloud', 'site', 'app-converter.js'), 'utf8')).matchAll(/\$\("([a-z0-9-]+)"\)/g)) used.add(match[1]);
  const optional = new Set(['filter-material-subtype', 'filter-app-kind', 'share-material-btn', 'material-upload-progress',
    'material-upload-bar', 'material-upload-status', 'material-app-kind-row', 'material-subtype', 'material-app-kind', 'clear-chips', 'empty-share']);
  for (const id of used) {
    if (optional.has(id) || id.startsWith("material-")) continue; // older fallbacks next to the mat-* ids
    assert.match(html, new RegExp('id="' + id + '"'), id + ' is missing from marketplace.html');
  }
  for (const id of ['open-popular', 'open-share', 'open-mine', 'open-collections', 'open-payment-orders', 'open-converter', 'open-reports',
    'theme-toggle', 'session-state', 'filter-panel', 'open-filters', 'filter-apply', 'sort-group', 'row-view', 'result-grid', 'more-button',
    'detail-dialog', 'detail-next', 'menu-sheet', 'open-sheet']) assert.match(html, new RegExp('id="' + id + '"'), id);
});

test('MKMAIN: top bar buttons, menus and the hidden popular button', () => {
  const popular = /<button[^>]*id="open-popular"[^>]*>([^<]*)<\/button>/.exec(html);
  assert.ok(popular && /\bhidden\b/.test(popular[0]) && popular[1] === '인기 자료', 'open-popular exists and is hidden (the scene is MKFLOOR)');
  assert.doesNotMatch(html, /추천에 넣기|추천에서 빼기|featured/, 'reviewer picks are MKFLOOR');
  for (const id of ['mine-menu-button', 'more-menu-button']) {
    assert.match(new RegExp('<button[^>]*id="' + id + '"[^>]*>').exec(html)[0], /aria-haspopup="menu"[^>]*aria-expanded="false"|aria-expanded="false"[^>]*aria-haspopup="menu"/);
  }
  assert.equal((html.match(/role="menu"/g) || []).length, 2);
  const mine = html.slice(html.indexOf('id="mine-menu"'), html.indexOf('id="theme-toggle"'));
  for (const id of ['open-mine', 'open-collections', 'open-payment-orders']) assert.match(mine, new RegExp('id="' + id + '"'));
  const more = html.slice(html.indexOf('id="more-menu"'), html.indexOf('id="open-sheet"'));
  for (const text of ['open-converter', '게임 관제실', '서비스 홈', 'open-reports']) assert.ok(more.includes(text), text);
  // The way back to the teacher workspace is a visible pill at the end of the header row, not hidden in '더 보기'.
  const moreMenu = html.slice(html.indexOf('id="more-menu"'), html.indexOf('</div>', html.indexOf('id="more-menu"')));
  assert.ok(!moreMenu.includes('essay.html'), 'teacher workspace link is not inside 더 보기');
  assert.match(html, /<a class="mk-pill mk-desk mk-home" href="\/교사용_프로그램\/essay\.html">교사 배움터<\/a>\s*<button class="mk-pill mk-phone" type="button" id="open-sheet"/);
  assert.match(/<button[^>]*id="open-reports"[^>]*>/.exec(html)[0], /\bhidden\b/, 'review button keeps its hidden-until-reviewer rule');
  assert.match(script, /\$\('open-reports'\)\.hidden = reportAccess\.reviewer !== true/);
});

test('MKMAIN: the theme button is the THEMESW switch', () => {
  assert.match(html, /href="\/학생용_프로그램\/theme-switch\.css"/);
  assert.match(html, /<script defer src="\/학생용_프로그램\/theme-switch\.js"><\/script>/);
  assert.match(/<button[^>]*id="theme-toggle"[^>]*>/.exec(html)[0], /\bdata-theme-switch\b/);
  assert.ok(html.indexOf('/tokens.css') < html.indexOf('/학생용_프로그램/theme.js'));
});

test('MKMAIN: page styling is scoped to body.market-page and uses no new hex colour', () => {
  assert.match(html, /<body class="market-page">/);
  const at = cssText.lastIndexOf('/*', cssText.indexOf('MKMAIN: 새 본 메뉴'));
  assert.ok(at > 0);
  const rules = cssText.slice(at).replace(/\/\*[\s\S]*?\*\//g, '');
  const selectors = [];
  for (const match of rules.matchAll(/(^|\})\s*([^{}@]+)\{/g)) selectors.push(match[2].trim());
  for (const selector of selectors) {
    if (/^(\d+%|from|to)$/.test(selector)) continue;
    for (const part of selector.split(',')) {
      const text = part.trim();
      assert.ok(/^(body\.market-page|:root(\[data-theme="dark"\])? body\.market-page|:root\b|\.mk-|\.dialog-body \.mk-)/.test(text) || /^@/.test(text),
        'unscoped selector in the MKMAIN block: ' + text);
    }
  }
  const hexes = new Set((cssText.match(/#[0-9a-fA-F]{6}\b/g) || []).map(value => value.toLowerCase()));
  const allowed = new Set(['#2f7a5c', '#b8532f', '#3566a8', '#7a52a8', '#f6efe0', '#c9bba0', '#5cc49b', '#e58a63', '#7fa8e6', '#b898e6',
    '#2b2823', '#4d463a', '#efe8d6', '#1c1713', '#b3261e']);
  for (const value of hexes) assert.ok(allowed.has(value), 'new hex colour ' + value);
  assert.match(cssText, /--mk-bg:\s*#efe8d6/);
  assert.match(cssText, /--mk-bg-dark:\s*#1c1713/);
  assert.doesNotMatch(cssText, /(^|[\s;{])columns\s*:|column-count/, 'no CSS columns');
});

test('MKMAIN: masonry is its own script, loaded before marketplace.js, and the page keeps the sort order in the DOM', () => {
  assert.ok(html.indexOf('/marketplace-masonry.js') > html.indexOf('/marketplace-cover.js'));
  assert.ok(html.indexOf('/marketplace-masonry.js') < html.indexOf('/marketplace.js"'));
  assert.match(script, /window\.MarketMasonry\.place\(grid, cards/);
  assert.match(script, /번째 자료/);
  assert.doesNotMatch(script, /innerHTML/);
});

test('MKMAIN: popular sort sends sort=popular and the rows use page_size 12', () => {
  assert.match(script, /params\.set\('sort', state\.sort === 'popular' \? 'popular' : 'newest'\)/);
  assert.match(script, /sort: 'newest', page_size: '12'/);
  assert.match(script, /popular_window_days/);
  assert.match(script, /next_cursor/);
});

/* MKMAIN browser checks: synthetic pages only (every API call is answered here); needs playwright (NODE_PATH). */
let playwright = null;
try { playwright = require('playwright'); } catch { playwright = null; }

const MKORIGIN = 'https://market-main.invalid';
function mkFileFor(pathname) {
  for (const base of ['cloud/site', '']) {
    const full = path.join(root, base, decodeURIComponent(pathname));
    if (fs.statSync(full, { throwIfNoEntry: false })?.isFile()) return full;
  }
  return null;
}
function mkRow(type, n, extra = {}) {
  const id = type.slice(0, 1).repeat(2) + String(n).padStart(62, '0');
  const row = { type, id, title: `${type} 자료 ${n}`, description: '설명', subject: n % 2 ? '과학' : '수학', grade_band: '5학년',
    version: 1, published_at: '2026-11-18T01:00:00Z', is_owner: false, author_name: '김선생', tags: ['태그'] };
  if (type === 'game') Object.assign(row, { source_type: 'published', runtime: 'static', category: '수학 게임' });
  if (type === 'game_content') Object.assign(row, { game_id: 'tg-edu-runner-3d', kind: 'question_set' });
  if (type === 'class_material') Object.assign(row, { subtype: 'pdf' });
  return Object.assign(row, extra);
}

async function withMarket(browserOptions, data, run) {
  const { chromium } = playwright;
  const launch = require('./browser_launch_options.js');
  const browser = await chromium.launch(launch);
  const calls = [];
  const errors = [];
  try {
    const context = await browser.newContext(browserOptions);
    await context.route('**/*', async route => {
      const url = new URL(route.request().url());
      if (!url.pathname.startsWith('/api/')) {
        const file = mkFileFor(url.pathname);
        if (!file) return route.fulfill({ status: 404, body: 'not found' });
        const type = file.endsWith('.css') ? 'text/css' : file.endsWith('.js') ? 'text/javascript' : 'text/html';
        return route.fulfill({ contentType: type + '; charset=utf-8', body: fs.readFileSync(file) });
      }
      calls.push({ path: url.pathname, search: url.search, params: Object.fromEntries(url.searchParams) });
      let value = {};
      if (url.pathname === '/api/essay/session') value = { role: 'teacher', id: 'synthetic-teacher', name: '합성 교사' };
      else if (url.pathname === '/api/marketplace/payments/config') value = { enabled: false };
      else if (url.pathname === '/api/marketplace/reports') value = { reviewer: false, reports: [] };
      else if (url.pathname === '/api/marketplace/collections') value = { collections: [] };
      else if (url.pathname === '/api/marketplace/search') value = data.search(Object.fromEntries(url.searchParams));
      else if (url.pathname === '/api/marketplace/item') {
        const id = url.searchParams.get('id');
        const found = data.all().find(row => row.id === id);
        return route.fulfill({ status: found ? 200 : 404, contentType: 'application/json',
          body: JSON.stringify(found ? { ...found, package: { files: [] }, fit: {} } : { error: '없음' }) });
      }
      return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(value) });
    });
    const page = await context.newPage();
    page.on('pageerror', error => errors.push(error.message));
    await run({ page, calls, errors, context, open: async target => { await page.goto(MKORIGIN + target); } });
  } finally {
    await browser.close();
  }
  return errors;
}

test('MKMAIN browser: rows, grid, popular, condition chips, back button, next material and masonry', { skip: !playwright && 'playwright is not installed' }, async () => {
  const kinds = { problem: 5, game: 4, class_material: 0, game_content: 3 };
  const byKind = {};
  for (const [kind, count] of Object.entries(kinds)) byKind[kind] = Array.from({ length: count }, (_, i) => mkRow(kind, i + 1));
  byKind.game[0] = mkRow('game', 1, { source_type: 'builtin', in_library: false, title: '기본 게임' });
  byKind.problem[1] = mkRow('problem', 2, { is_owner: true, author_name: '이선생' });
  const everything = () => Object.values(byKind).flat();
  const data = {
    all: everything,
    search: params => {
      const wanted = params.type === 'all' ? everything() : byKind[params.type] || [];
      let items = wanted.filter(row => !params.q || row.title.includes(params.q));
      if (params.subject) items = items.filter(row => row.subject === params.subject);
      if (params.grade) items = items.filter(row => row.grade_band === params.grade);
      if (params.sort === 'popular') {
        return { items: items.slice(0, 3).map((row, i) => ({ ...row, popular: { teachers: 12 - i } })), next_cursor: null, page_size: 20, popular_window_days: 30 };
      }
      const size = Number(params.page_size || 20);
      const start = params.cursor ? Number(params.cursor.slice(2)) : 0;
      const page = items.slice(start, start + size);
      return { items: page, next_cursor: start + size < items.length ? 'c:' + (start + size) : null, page_size: size };
    },
  };
  const errors = await withMarket({ viewport: { width: 1280, height: 900 } }, data, async ({ page, calls, open }) => {
    const searches = () => calls.filter(c => c.path === '/api/marketplace/search');
    // 1) no search text, 'all', no condition, newest: one request per kind, rows drawn, empty row hidden
    await open('/marketplace.html');
    await page.locator('.mk-row').first().waitFor();
    await page.waitForFunction(() => document.querySelectorAll('#row-view .mk-card').length === 12);
    // LOADFEEL: empty rows keep their placeholders until all four rows are done, then are hidden once
    await page.waitForFunction(() => document.querySelector('.mk-row[data-kind="class_material"]')?.hidden === true);
    const first = searches().slice(0, 4);
    assert.deepEqual(first.map(c => c.params.type).sort(), ['class_material', 'game', 'game_content', 'problem']);
    for (const call of first) {
      assert.equal(call.params.page_size, '12'); assert.equal(call.params.sort, 'newest');
      assert.equal(call.params.q, undefined); assert.equal(call.params.subject, undefined);
    }
    assert.deepEqual(await page.locator('.mk-row:not([hidden]) .mk-row-title').allTextContents(), ['새로 올라온 문항', '새 게임', '게임 자료']);
    assert.equal(await page.locator('.mk-row[data-kind="class_material"]').isHidden(), true, 'an empty row is hidden');
    assert.equal(await page.locator('#result-grid').isHidden(), true);
    assert.equal(await page.locator('#open-popular').isHidden(), true);
    // names are never shown; the source is right
    const rowsText = await page.locator('#row-view').textContent();
    assert.doesNotMatch(rowsText, /김선생|이선생/);
    assert.match(await page.locator('.mk-row[data-kind="game"] .mk-card').first().textContent(), /생각쑥쑥 기본 제공/);
    assert.match(await page.locator('.mk-row[data-kind="game"] .mk-card').first().textContent(), /게임 관제실에 아직 없음/);
    assert.match(await page.locator('.mk-row[data-kind="problem"] .mk-card').nth(2).textContent(), /선생님 공유/);
    assert.match(await page.locator('.mk-row[data-kind="problem"] .mk-card').nth(2).textContent(), /3번째 자료/);
    assert.equal(await page.locator('.mk-row[data-kind="problem"] .mk-card').nth(1).locator('.mine-tag').count(), 1);
    // arrows inside a row: one Tab stop, arrow keys move
    const row = page.locator('.mk-row[data-kind="problem"]');
    assert.equal(await row.locator('.mk-card-btn[tabindex="0"]').count(), 1);
    await row.locator('.mk-card-btn').first().focus();
    await page.keyboard.press('ArrowRight');
    assert.equal(await page.evaluate(() => document.activeElement.closest('.mk-card').dataset.id), byKind.problem[1].id);
    await page.keyboard.press('ArrowLeft');
    assert.equal(await page.evaluate(() => document.activeElement.closest('.mk-card').dataset.id), byKind.problem[0].id);
    assert.equal(await row.getByRole('button', { name: '새로 올라온 문항 다음 카드' }).count(), 1);
    assert.equal(await row.getByRole('button', { name: '새로 올라온 문항 이전 카드' }).count(), 1);

    // 2) '모두 보기': ?tab= in the address and the grid; back goes to the rows
    const before = searches().length;
    await page.locator('.mk-row[data-kind="game"] .mk-row-all').click();
    await page.waitForFunction(() => document.querySelectorAll('#result-grid .mk-card').length === 4);
    assert.match(page.url(), /\?tab=game/);
    assert.equal(await page.locator('#row-view').isHidden(), true);
    assert.equal(await page.locator('.tab[data-tab="game"]').getAttribute('aria-selected'), 'true');
    const gridCall = searches().slice(before).find(c => c.params.type === 'game');
    assert.equal(gridCall.params.sort, 'newest'); assert.equal(gridCall.params.page_size, '20');
    await page.goBack();
    await page.waitForFunction(() => !document.getElementById('row-view').hidden);
    assert.equal(await page.locator('.tab[data-tab="all"]').getAttribute('aria-selected'), 'true');
    await page.goForward();
    await page.waitForFunction(() => document.querySelectorAll('#result-grid .mk-card').length === 4);

    // 3) a chip choice and a search text give the grid
    await page.locator('.tab[data-tab="all"]').click();
    await page.waitForFunction(() => !document.getElementById('row-view').hidden);
    await page.locator('.tab[data-tab="problem"]').click();
    await page.waitForFunction(() => document.querySelectorAll('#result-grid .mk-card').length === 5);
    await page.locator('.tab[data-tab="all"]').click();
    await page.locator('#search-input').fill('자료 2');
    await page.keyboard.press('Enter');
    await page.waitForFunction(() => document.querySelectorAll('#result-grid .mk-card').length === 3);
    assert.equal(searches().pop().params.type, 'all');
    assert.equal(searches().pop().params.q, '자료 2');
    // the grid cards are placed by the masonry: absolute, the DOM keeps the sort order, 4 columns at 1280
    const placed = await page.evaluate(() => Array.from(document.querySelectorAll('#result-grid .mk-card')).map(el => ({
      id: el.dataset.id, pos: getComputedStyle(el).position })));
    assert.ok(placed.every(p => p.pos === 'absolute'));
    assert.deepEqual(placed.map(p => p.id), everything().filter(item => item.title.includes('자료 2')).map(item => item.id));
    assert.equal(await page.locator('#result-grid').getAttribute('data-mk-cols'), '4');
    // the search text is a chip; its x clears only it and the rows come back
    await page.locator('.mk-chosen-chip').first().click();
    await page.waitForFunction(() => !document.getElementById('row-view').hidden);
    assert.equal(await page.locator('#search-input').inputValue(), '');

    // 4) popular order: sort=popular, the 30-day note, the teacher count
    await page.getByRole('radio', { name: '인기순' }).click();
    await page.waitForFunction(() => document.querySelectorAll('#result-grid .mk-card').length === 3);
    assert.equal(searches().pop().params.sort, 'popular');
    assert.match(await page.locator('#popular-note').textContent(), /최근 30일 동안 쓰인 자료만 보입니다/);
    assert.equal(await page.locator('#popular-note').isVisible(), true);
    assert.match(await page.locator('#result-grid .mk-card').first().textContent(), /담은 선생님 12명/);
    assert.match(page.url(), /sort=popular/);
    await page.getByRole('radio', { name: '최신순' }).click();
    await page.waitForFunction(() => !document.getElementById('row-view').hidden);
    assert.equal(await page.locator('#popular-note').isHidden(), true);

    // 5) condition panel and chosen chips: only the clicked chip's condition is cleared
    await page.locator('#open-filters').click();
    assert.equal(await page.locator('#filter-panel').evaluate(el => el.open), true);
    await page.locator('#filter-subject').fill('과학');
    await page.locator('#filter-grade').fill('5학년');
    await page.locator('#filter-grade').blur();
    await page.waitForFunction(() => document.querySelectorAll('.mk-chosen-chip').length === 2);
    await page.locator('#filter-apply').click();
    assert.equal(await page.locator('#filter-panel').evaluate(el => el.open), false);
    await page.waitForFunction(() => !document.getElementById('result-grid').hidden);
    const chips = await page.locator('.mk-chosen-chip').allTextContents();
    assert.deepEqual(chips.map(text => text.replace(/\s+/g, '')), ['과학×', '5학년×']);
    assert.equal(await page.locator('#open-filters .filter-count').textContent(), '2');
    let last = searches().pop();
    assert.equal(last.params.subject, '과학'); assert.equal(last.params.grade, '5학년');
    await page.getByRole('button', { name: '과학 조건 지우기' }).click();
    await page.waitForFunction(() => document.querySelectorAll('.mk-chosen-chip').length === 1);
    last = searches().pop();
    assert.equal(last.params.subject, undefined); assert.equal(last.params.grade, '5학년');
    assert.equal(await page.locator('#filter-subject').inputValue(), '');
    assert.equal(await page.locator('#filter-grade').inputValue(), '5학년');
    await page.locator('#clear-chips').click();
    await page.waitForFunction(() => !document.getElementById('row-view').hidden);

    // 6) the detail: next material follows the grid order and hides at the end
    await page.locator('.tab[data-tab="problem"]').click();
    await page.waitForFunction(() => document.querySelectorAll('#result-grid .mk-card').length === 5);
    await page.locator('#result-grid .mk-card-btn').nth(3).click();
    await page.locator('#detail-dialog[open]').waitFor();
    await page.locator('.mk-pick-title').filter({ hasText: byKind.problem[3].title }).waitFor();
    assert.equal(await page.locator('#detail-next').textContent(), '다음 자료: ' + byKind.problem[4].title);
    assert.equal(await page.locator('.mk-pick-poster').count(), 1);
    await page.locator('#detail-next').click();
    await page.locator('.mk-pick-title').filter({ hasText: byKind.problem[4].title }).waitFor();
    assert.equal(await page.locator('#detail-next-wrap').isHidden(), true, 'the last material has no next');
    await page.keyboard.press('Escape');
    await page.waitForFunction(() => !document.getElementById('detail-dialog').open);
  });
  assert.deepEqual(errors, []);
});

test('MKMAIN browser: more button keeps placed cards, empty state, menus, panel focus and a phone without sideways scroll', { skip: !playwright && 'playwright is not installed' }, async () => {
  let items = Array.from({ length: 45 }, (_, i) => mkRow('problem', i + 1, i % 4 === 0 ? { cover: { w: 3, h: 4, v: 'abc' } } : {}));
  const data = {
    all: () => items,
    search: params => {
      const size = Number(params.page_size || 20);
      const start = params.cursor ? Number(params.cursor.slice(2)) : 0;
      return { items: items.slice(start, start + size), next_cursor: start + size < items.length ? 'c:' + (start + size) : null, page_size: size };
    },
  };
  const errors = await withMarket({ viewport: { width: 1280, height: 900 } }, data, async ({ page, calls, open }) => {
    await open('/marketplace.html?tab=game#tab=problem');
    await page.waitForFunction(() => document.querySelectorAll('#result-grid .mk-card').length === 20);
    assert.equal(await page.locator('.tab[data-tab="problem"]').getAttribute('aria-selected'), 'true', 'the hash tab wins over ?tab=');
    const snapshot = () => page.evaluate(() => Array.from(document.querySelectorAll('#result-grid .mk-card')).map(el => [el.dataset.id, el.style.left, el.style.top, el.style.width]));
    const firstPage = await snapshot();
    // every card has its height before any picture arrives: the poster cell has an aspect-ratio
    assert.ok(await page.evaluate(() => Array.from(document.querySelectorAll('#result-grid .mk-card-cover')).every(el => /\//.test(el.style.aspectRatio))));
    assert.equal(await page.locator('#more-button').textContent(), '더 보기');
    await page.locator('#more-button').click();
    await page.waitForFunction(() => document.querySelectorAll('#result-grid .mk-card').length === 40);
    const secondPage = await snapshot();
    assert.deepEqual(secondPage.slice(0, 20), firstPage, 'cards already placed did not move');
    const cursorCall = calls.filter(c => c.path === '/api/marketplace/search').pop();
    assert.equal(cursorCall.params.cursor, 'c:20');
    assert.equal(new Set(secondPage.map(row => row[1])).size, 4, 'four columns at 1280');
    // a narrower window changes the column count and places the cards again (tablet 3, phone 2)
    await page.setViewportSize({ width: 800, height: 900 });
    await page.waitForFunction(() => document.getElementById('result-grid').dataset.mkCols === '3');
    await page.setViewportSize({ width: 390, height: 800 });
    await page.waitForFunction(() => document.getElementById('result-grid').dataset.mkCols === '2');
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true, 'no sideways scroll on a phone');
    // phone top bar: the sheet holds every button and each one presses its twin
    assert.equal(await page.locator('#open-share').isHidden(), true);
    await page.locator('#open-sheet').click();
    assert.equal(await page.locator('#menu-sheet').evaluate(el => el.open), true);
    const sheet = await page.locator('#menu-sheet').innerText();
    for (const text of ['자료 공유하기', '내 자료', '내 컬렉션', '앱 변환기', '교사 배움터', '게임 관제실', '서비스 홈']) assert.match(sheet, new RegExp(text));
    assert.equal(await page.locator('[data-proxy="open-reports"]').isHidden(), true);
    await page.locator('[data-proxy="open-share"]').click();
    await page.locator('#share-dialog[open]').waitFor();
    await page.locator('#share-close').click();
    assert.equal(await page.evaluate(() => document.activeElement.id), 'open-sheet', 'the focus goes back to the menu button');
  });
  assert.deepEqual(errors, []);

  items = [];
  const menuErrors = await withMarket({ viewport: { width: 1280, height: 900 } }, { all: () => items, search: () => ({ items: [], next_cursor: null }) }, async ({ page, open }) => {
    await open('/marketplace.html');
    await page.locator('.mk-empty').waitFor();
    assert.match(await page.locator('.mk-empty').textContent(), /아직 공유된 자료가 없습니다/);
    await page.locator('#empty-share').click();
    await page.locator('#share-dialog[open]').waitFor();
    await page.keyboard.press('Escape');
    // menus: aria-expanded, Esc gives the focus back to the button, a press outside closes
    const button = page.locator('#mine-menu-button');
    assert.equal(await button.getAttribute('aria-expanded'), 'false');
    await button.click();
    assert.equal(await button.getAttribute('aria-expanded'), 'true');
    assert.equal(await page.evaluate(() => document.activeElement.id), 'open-mine');
    await page.keyboard.press('ArrowDown');
    assert.equal(await page.evaluate(() => document.activeElement.id), 'open-collections');
    await page.keyboard.press('Escape');
    assert.equal(await button.getAttribute('aria-expanded'), 'false');
    assert.equal(await page.evaluate(() => document.activeElement.id), 'mine-menu-button');
    await page.locator('#more-menu-button').click();
    assert.equal(await page.locator('#more-menu').isVisible(), true);
    await page.mouse.click(40, 400);
    assert.equal(await page.locator('#more-menu').isHidden(), true);
    // an item closes the menu and opens its dialog; closing the dialog returns to the menu button
    await button.click();
    await page.locator('#open-collections').click();
    await page.locator('#collections-dialog[open]').waitFor();
    await page.keyboard.press('Escape');
    assert.equal(await page.evaluate(() => document.activeElement.id), 'mine-menu-button');
    // the condition panel closes with Esc and gives the focus back
    await page.locator('#open-filters').click();
    await page.keyboard.press('Escape');
    assert.equal(await page.locator('#filter-panel').evaluate(el => el.open), false);
    assert.equal(await page.evaluate(() => document.activeElement.id), 'open-filters');
    assert.equal(await page.locator('#theme-toggle').getAttribute('role'), 'switch');
  });
  assert.deepEqual(menuErrors, []);
});
