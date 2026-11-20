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
  assert.match(script, /설치 후 바로 배정/);
  assert.match(script, /승인된 서버형 실행본을 내 계정에 설치하고 선택한 학급에 성찰 활동을 배정할까요/);
  assert.match(script, /openCopy\(detail\)/);
  assert.match(script, /\/api\/marketplace\/copy-and-assign/);
  assert.doesNotMatch(script, /SERVER_GAME_SOURCE_ONLY/);
  assert.doesNotMatch(script, /이 화면에서는 실행하거나 설치하지 않으며/);
  // The copy-and-assign response explains the install contract and room launch.
  assert.match(script, /install_contract === 'install_server_game'/);
  assert.match(script, /게임 관제실에서 이 설치 ID로 학급 방을 열어 진행하세요/);
  // Download stays available for every kind of item.
  assert.match(script, /'파일 다운로드'/);
  assert.match(script, /download\(kind, detail\.id, detail\.version\)/);
  // Detail text distinguishes approved install from unverified runnable claims.
  assert.match(script, /승인·배포 해시가 일치할 때만 내 계정에 실행본을 설치할 수 있습니다/);
  assert.match(script, /승인된 격리 실행 환경/);
  assert.match(script, /철회·미승인·실행 불가 상태이면 설치되지 않습니다/);
  // UI output stays text-only.
  assert.doesNotMatch(script, /innerHTML/);
});

test('A16 copy dialog carries the server install warning and existing confirmation', () => {
  assert.match(html, /id="copy-dialog"/);
  assert.match(html, /id="copy-reviewed"/);
  assert.match(html, /내용·출처·검토 상태를 확인했습니다/);
  assert.match(script, /승인된 서버형 실행본을 설치한 뒤 배정합니다/);
  assert.match(script, /if \(!\$\('copy-reviewed'\)\.checked\)/);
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

test('Marketplace: search and type tabs stay outside the folded filters', () => {
  const detailsStart = html.indexOf('<details');
  const detailsEnd = html.indexOf('</details>', detailsStart);
  assert.ok(detailsStart > -1 && detailsEnd > detailsStart, 'filters are wrapped in details');
  assert.ok(html.indexOf('id="search-form"') < detailsStart);
  assert.ok(html.indexOf('class="tab-row"') < detailsStart);
  for (const id of ['filter-row', 'fit-row', 'reset-filters']) {
    const at = html.indexOf('id="' + id + '"');
    assert.ok(at > detailsStart && at < detailsEnd, id + ' stays inside the folded filters');
  }
  const openTag = /<details[^>]*id="more-filters"[^>]*>/.exec(html);
  assert.ok(openTag, 'the details id is unchanged');
  assert.doesNotMatch(openTag[0], /\bopen\b/, 'the filters start folded');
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
