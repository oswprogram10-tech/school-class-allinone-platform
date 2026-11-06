'use strict';
// Public pages use Korean eyebrow labels; no English uppercase heading should
// remain on the three pages named by the UI audit.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.join(__dirname, '..');
const pages = ['school-admin.html', 'guardian.html', 'apps.html'];

for (const page of pages) {
  test(`Public page ${page}: eyebrow labels stay Korean`, () => {
    const html = fs.readFileSync(path.join(root, 'cloud', 'site', page), 'utf8');
    const labels = [...html.matchAll(/class="eyebrow"[^>]*>([^<]*)</g)]
      .map(match => match[1].trim());
    assert.ok(labels.length > 0, `${page} keeps its eyebrow label`);
    for (const label of labels) {
      assert.doesNotMatch(label, /\b[A-Z]{3,}\b/, `${page} eyebrow is not English: ${label}`);
    }
  });
}
