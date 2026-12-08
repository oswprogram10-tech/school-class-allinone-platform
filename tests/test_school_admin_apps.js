'use strict';
// The school administrator site lists the catalog apps a school admin may open (B21),
// like the teacher's "외부 링크·앱" screen. Static checks plus the two pure helpers run in a VM.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');
const read = rel => fs.readFileSync(path.join(root, rel), 'utf8');

function helpers(catalogSource) {
  const source = read('cloud/site/school-admin.js');
  const start = source.indexOf('  function schoolAdminApps() {');
  const end = source.indexOf('  function renderAppsSection() {');
  assert.ok(start > 0 && end > start, 'helpers exist');
  const context = vm.createContext({ window: {}, URL });
  vm.runInContext(catalogSource, context);
  vm.runInContext(source.slice(start, end) + '\nthis.api = { schoolAdminApps, appEntryUrl };', context);
  return context.api;
}

test('the school admin page loads the app catalog before its own script', () => {
  const page = read('cloud/site/school-admin.html');
  const catalog = page.indexOf('<script src="/apps-catalog.js" defer></script>');
  assert.ok(catalog > 0);
  assert.ok(catalog < page.indexOf('/school-admin.js'));
});

test('the sites branch also shows the apps, named like the teacher screen', () => {
  const source = read('cloud/site/school-admin.js');
  assert.match(source, /\{ id: "sites", name: "외부 사이트·앱",/);
  assert.match(source, /branch === "sites"\) \{ renderSites\(\); \$\("panel-sites"\)\.appendChild\(renderAppsSection\(\)\); \}/);
  assert.match(source, /target: "_blank", rel: "noopener noreferrer"/);
});

test('only school_admin apps are listed, so B21 is shown and B22 is not', () => {
  const api = helpers(read('cloud/site/apps-catalog.js'));
  const apps = api.schoolAdminApps();
  assert.deepEqual(Array.from(apps, app => app.id), ['b21-school-operations']);
  assert.match(api.appEntryUrl(apps[0]), /^https:\/\/b21-school-operations-[a-z0-9-]+\.a\.run\.app\/$/);
});

test('an app without a safe HTTPS address or not available never links', () => {
  const api = helpers('window.THINK_GROW_APP_CATALOG = {apps: []};');
  assert.equal(api.schoolAdminApps().length, 0);
  const base = { status: 'available', eligibleRoles: ['school_admin'] };
  for (const entryUrl of ['http://example.org/', 'javascript:alert(1)', 'https://user:pw@example.org/', '/apps.html', '', 'https://exa\nmple.org/']) {
    assert.equal(api.appEntryUrl(Object.assign({ entryUrl }, base)), '', entryUrl);
  }
  assert.equal(api.appEntryUrl({ status: 'paused', entryUrl: 'https://example.org/' }), '');
  assert.equal(api.appEntryUrl({ status: 'available', entryUrl: 'https://example.org/x' }), 'https://example.org/x');
});
