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
