'use strict';
// Return-target allow list for the teacher login (safeLoginNext in essay.js). Synthetic values; no browser or network.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '..', '학생용_프로그램', 'essay.js'), 'utf8');
const match = source.match(/function safeLoginNext\(value\)\{[\s\S]*?\n\}/);

test('safeLoginNext accepts marketplace and OIDC authorize paths only', () => {
  assert.ok(match, 'safeLoginNext is defined in essay.js');
  const safe = vm.runInNewContext(match[0] + '\nsafeLoginNext');
  assert.equal(safe('/marketplace.html'), '/marketplace.html');
  assert.equal(safe('/marketplace.html#share'), '/marketplace.html#share');
  assert.equal(safe('/marketplace.html#tab=game_content'), '/marketplace.html#tab=game_content');
  assert.equal(safe('/marketplace.html#type=game_content&id=' + 'a'.repeat(64)), '/marketplace.html#type=game_content&id=' + 'a'.repeat(64));
  assert.equal(safe('/api/oidc/authorize?client_id=x'), '/api/oidc/authorize?client_id=x');
  assert.equal(safe('/api/oidc/authorize?client_id=x&state=a%2Fb'), '/api/oidc/authorize?client_id=x&state=a%2Fb');
  for (const bad of ['//evil.example/api/oidc/authorize?client_id=x', 'https://evil/api/oidc/authorize?client_id=x',
    '/api/oidc/token?client_id=x', '/api/oidc/authorize', '/api/oidc/authorize?x=1#frag', '/\evil.example/api/oidc/authorize?x=1',
    '', null, undefined, 'javascript:alert(1)']) {
    assert.equal(safe(bad), null, String(bad));
  }
});
