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
  for (const source of [consoleSource, entrySource]) {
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
  assert.match(source, /previewUrl\.searchParams\.set\('return','console'\)/);
  assert.match(source, /preview\.target='_blank'/);
  assert.match(source, /preview\.rel='noopener'/);
});

test('student surfaces always offer a return route', () => {
  const contentStudent = read('cloud/site/game-content-student.html');
  assert.match(contentStudent, /<header>[\s\S]*?href="\/학생용_프로그램\/essay\.html"/);
  const serverEntry = read('cloud/site/game-server-entry.html');
  assert.match(serverEntry, /href="\/학생용_프로그램\/essay\.html"/);
  assert.match(serverEntry, /href="\/game-entry\.html"/);
});

test('uploaded static games are entered through a content grant after join', () => {
  const source = read('cloud/site/game-entry.js');
  const join = source.indexOf("'/join'");
  const grant = source.indexOf("'/content-grant'");
  assert.ok(join > 0 && grant > join, 'content-grant must be requested after join');
  assert.match(source, /selected\.path\.startsWith\('\/api\/games\/'\)/);
  assert.match(source, /location\.replace\(localModulePath\(grant\)\)/);
});
