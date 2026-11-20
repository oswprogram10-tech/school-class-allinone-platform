'use strict';
// formatDuration of the showcase UI (the module exports it for this test). Run: node --test tests/test_showcase_format.js
const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const {formatDuration} = require(path.join(__dirname, '../cloud/site/cloud-class-showcase-ui.js'));

test('formatDuration', () => {
  assert.equal(formatDuration(5), '0:05');
  assert.equal(formatDuration(42), '0:42');
  assert.equal(formatDuration(83), '1:23');
  assert.equal(formatDuration(3599), '59:59');
  assert.equal(formatDuration(3600), '1:00:00');
  assert.equal(formatDuration(3723), '1:02:03');
  assert.equal(formatDuration(0), '0:00');
  assert.equal(formatDuration(41.6), '0:42');
  assert.equal(formatDuration(undefined), '0:00');
});
