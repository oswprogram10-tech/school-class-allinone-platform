'use strict';
// Static contracts that protect the online execution handoff and exit routes.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const read = name => fs.readFileSync(path.join(__dirname, '..', name), 'utf8');

test('server-game tickets move through one-time sessionStorage, never the URL', () => {
  const consoleSource = read('cloud/site/cloud-games.js');
  const entrySource = read('cloud/site/game-entry.js');
  const serverEntry = read('cloud/site/game-server-entry.js');
  // The student app's own game list ("학급 게임 참여") enters server games too (2026-11-30 rehearsal:
  // it put the ticket in the hash, which game-server-entry never reads).
  const learnerEntry = read('학생용_프로그램/game-entry.js');
  for (const source of [consoleSource, entrySource, learnerEntry]) {
    assert.match(source, /sessionStorage\.setItem\('thinkgrow\.serverGameTicket'/);
    assert.doesNotMatch(source, /hash\s*=\s*new URLSearchParams\(\{\s*ticket/);
    assert.doesNotMatch(source, /[?&]ticket=/);
  }
  assert.match(serverEntry, /sessionStorage\.getItem\('thinkgrow\.serverGameTicket'\)/);
  assert.match(serverEntry, /sessionStorage\.removeItem\('thinkgrow\.serverGameTicket'\)/);
  assert.doesNotMatch(serverEntry, /get\('ticket'\)/);
  assert.doesNotMatch(serverEntry, /location\.hash/);
  assert.match(serverEntry, /history\.replaceState\(null, '', window\.location\.pathname\)/);
});

test('teacher console exposes concrete environment reasons, retry, and a safe preview route', () => {
  const source = read('cloud/site/cloud-games.js');
  assert.match(source, /THINKGROW_ENGINE_ORIGIN/);
  assert.match(source, /THINKGROW_ENGINE_BRIDGE_SECRET/);
  assert.match(source, /THINKGROW_SERVER_GAMES_ENABLED/);
  assert.match(source, /실행 환경 다시 확인/);
  assert.match(source, /실행 환경 미설정/);
  // GAME-T5: a built-in product game previews through the teacher's admission ticket, not a Hosting copy.
  assert.match(source, /'\/content-grant'/);
  assert.match(source, /window\.open\(grant\.path,'_blank','noopener'\)/);
  assert.doesNotMatch(source, /return','console'/);
  assert.doesNotMatch(source, /mini-scores/);
});

test('student surfaces always offer a return route', () => {
  const contentStudent = read('cloud/site/game-content-student.html');
  assert.match(contentStudent, /<header>[\s\S]*?href="\/학생용_프로그램\/essay\.html"/);
  const serverEntry = read('cloud/site/game-server-entry.html');
  assert.match(serverEntry, /href="\/학생용_프로그램\/essay\.html"/);
  assert.match(serverEntry, /href="\/game-entry\.html"/);
});

test('server game launch page sends its origin so the gateway origin check can pass', () => {
  // Hosting serves every page with Referrer-Policy: no-referrer; a cross-origin form POST then carries
  // "Origin: null" (Fetch spec), which server_game_gateway.js refuses. The page overrides it for itself only.
  const serverEntry = read('cloud/site/game-server-entry.html');
  assert.match(serverEntry, /<meta name="referrer" content="strict-origin">/);
  const gateway = read('cloud/server_game_gateway.js');
  assert.match(gateway, /req\.headers\.origin!==hostingOrigin/);
  const entry = read('cloud/site/game-server-entry.js');
  assert.match(entry, /form\.method = 'POST'/);
  assert.match(entry, /history\.replaceState\(null, '', window\.location\.pathname\)/);
});

test('engine launch pages send their origin so the /engine-launch origin check can pass', () => {
  // Same Origin rule as above: the bundled-engine launch is a cross-origin form POST to /engine-launch,
  // which games_runtime.js refuses unless Origin is the Hosting origin.
  const runtime = read('cloud/games_runtime.js');
  assert.match(runtime, /req\.url==='\/engine-launch'[\s\S]{0,200}req\.headers\.origin!==hostingOrigin/);
  for (const [page, script] of [['cloud/site/cloud-games.html', 'cloud/site/cloud-games.js'], ['cloud/site/game-entry.html', 'cloud/site/game-entry.js']]) {
    assert.match(read(page), /<meta name="referrer" content="strict-origin">/, page);
    assert.match(read(script), /engine-ticket/, script);
  }
  assert.match(read('cloud/site/cloud-games.js'), /form\.method='POST'/);
});

test('uploaded static games are entered through a content grant after join', () => {
  const source = read('cloud/site/game-entry.js');
  const join = source.indexOf("'/join'");
  const grant = source.indexOf("'/content-grant'");
  assert.ok(join > 0 && grant > join, 'content-grant must be requested after join');
  assert.match(source, /selected\.path\.startsWith\('\/api\/games\/'\)/);
  assert.match(source, /openGame\(localModulePath\(grant\)\)/);
});

test('static games start through the play shell with the path in sessionStorage, never the URL', () => {
  const source = read('cloud/site/game-entry.js');
  assert.match(source, /sessionStorage\.setItem\('thinkgrow\.playTarget',JSON\.stringify\(\{game_id:id,class_id:classId,path,title/);
  assert.match(source, /location\.replace\('\/game-play\.html'\)/);
  // Both static branches (a product's grant path and a direct path) use the same helper.
  assert.match(source, /openGame\(localModulePath\(grant\)\)/);
  assert.match(source, /openGame\(localModulePath\(selected\)\)/);
  assert.doesNotMatch(source, /game-play\.html[?#]/);
  // Quiz, engine and server-game routes are untouched.
  assert.match(source, /location\.replace\(target\.pathname\+target\.search\);return;/);
  assert.match(source, /location\.replace\('\/game-server-entry\.html'\)/);
});

test('play shell checks the path prefix, watches room-status and removes the iframe on a close signal', () => {
  const html = read('cloud/site/game-play.html');
  const source = read('cloud/site/game-play.js');
  assert.match(html, /<iframe id="game-frame"[^>]*allow="fullscreen; autoplay"/);
  assert.doesNotMatch(html, /<iframe[^>]*sandbox/);
  assert.match(html, /<section id="play-ended" role="alert" hidden>/);
  assert.match(html, /href="\/학생용_프로그램\/essay\.html"/);
  // GAME-T5: only product content paths (no /games/ or /play/ copies).
  assert.doesNotMatch(source, /startsWith\('\/games\/'\)/);
  assert.doesNotMatch(source, /startsWith\('\/play\/'\)/);
  assert.match(source, /'\/api\/games\/'\+gameId\+'\/content\/g\/'/);
  assert.match(source, /\/room-status\?class_id=/);
  assert.match(source, /cache:'no-store'/);
  assert.match(source, /POLL_MS=10000/);
  assert.match(source, /visibilitychange/);
  assert.match(source, /frame\.remove\(\)/);
  for (const code of ['ROOM_NOT_FOUND', 'ROOM_NOT_JOINED', 'GAME_REVOKED', 'ROOM_STOPPED']) assert.match(source, new RegExp(code));
  // The key must outlive a reload; it is removed only when the game ends.
  assert.doesNotMatch(source, /getItem\(KEY\)[^;]*removeItem/);
  assert.match(source, /function finish[\s\S]*clearTarget\(\)/);
});

test('play shell is a module that takes SDK messages only from the game frame and never trusts event.origin', () => {
  const html = read('cloud/site/game-play.html');
  const source = read('cloud/site/game-play.js');
  assert.match(html, /<script type="module" src="\/game-play\.js"><\/script>/);
  assert.doesNotMatch(html, /<script defer/);
  assert.match(source, /^import \{[^}]*\} from '\/game-shell-core\.mjs';/m);
  assert.match(source, /event\.source!==frame\.contentWindow/);
  assert.doesNotMatch(source, /event\.origin/);
  assert.match(source, /postMessage\(message,'\*'\)/);
  assert.match(source, /sdk-progress/);
  assert.match(source, /sdk-result/);
  assert.match(source, /play-session/);
  // No session, ticket, real name or student id is put into start info or replies.
  const start = source.slice(source.indexOf('startInfo:'), source.indexOf('startInfo:') + 260);
  assert.doesNotMatch(start, /cookie|grant|ticket|name|student/i);
  // The shell never sends pause/resume yet; end goes out only before a close/revoke removal.
  assert.doesNotMatch(source, /type:'pause'|type:'resume'/);
  assert.match(source, /type:'end'/);
});

test('quiz student screen watches the room and ignores a completed class goal', () => {
  const source = read('cloud/site/cloud-game-content-student.js');
  assert.match(source, /room-status\?class_id=/);
  assert.match(source, /POLL_MS=10000/);
  assert.match(source, /body\.status==='stopped'/);
  assert.doesNotMatch(source, /status==='completed'/);
  assert.match(source, /선생님이 게임을 종료했습니다\. 이미 제출한 답은 저장되어 있습니다\./);
  assert.match(source, /visibilitychange/);
});
