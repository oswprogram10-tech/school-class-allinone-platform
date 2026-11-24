'use strict';
// Controlled DOM/VM checks for the B21/B22 app launcher. No browser, network,
// Firebase project, real account, deployment or production validation.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');

class Node {
  constructor(tag) {
    this.tagName = tag;
    this.children = [];
    this._text = '';
    this.attributes = {};
    this.className = '';
    this.disabled = false;
    this.hidden = false;
    this.listeners = {};
  }
  set textContent(value) { this._text = String(value ?? ''); this.children = []; }
  get textContent() { return this._text + this.children.map(child => child.textContent).join(''); }
  setAttribute(key, value) { this.attributes[key] = String(value); }
  getAttribute(key) { return Object.hasOwn(this.attributes, key) ? this.attributes[key] : null; }
  append(...values) {
    for (const value of values) {
      if (value instanceof Node) this.children.push(value);
      else { const text = new Node('#text'); text._text = String(value); this.children.push(text); }
    }
  }
  replaceChildren(...values) { this.children = []; this._text = ''; this.append(...values); }
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }
  removeEventListener() {}
  click() { if (!this.disabled) for (const fn of this.listeners.click || []) fn({ type: 'click' }); }
}

// Load-time document deliberately has no #apps-list so the script defines its
// API without auto-booting. Tests then swap in a document with the real ids.
function makeDocument(autoIds = []) {
  const elements = {};
  const doc = {
    elements,
    getElementById(id) {
      if (!elements[id] && autoIds.includes(id)) elements[id] = new Node(id === 'apps-list' ? 'div' : 'p');
      return elements[id] || null;
    },
    createElement(tag) { return new Node(tag); },
  };
  for (const id of autoIds) doc.getElementById(id);
  return doc;
}

function load({ autoIds = [], fetchImpl = null, withCatalog = true } = {}) {
  const context = vm.createContext({
    console, URL,
    document: makeDocument(),
    fetch: fetchImpl || (async () => { throw new Error('UNMOCKED FETCH'); }),
  });
  context.window = context;
  if (withCatalog) {
    vm.runInContext(fs.readFileSync(path.join(root, 'cloud/site/apps-catalog.js'), 'utf8'), context);
  }
  vm.runInContext(fs.readFileSync(path.join(root, 'cloud/site/apps.js'), 'utf8'), context);
  const page = makeDocument(autoIds);
  context.document = page;
  return { context, page, api: context.ThinkGrowApps, run: code => vm.runInContext(code, context) };
}

function all(node, tag = null) {
  const results = [];
  const visit = current => {
    for (const child of current.children) {
      if (!tag || child.tagName === tag) results.push(child);
      visit(child);
    }
  };
  visit(node);
  return results;
}

const tick = () => new Promise(resolve => setImmediate(resolve));

async function test(name, fn) {
  try { await fn(); console.log('ok - ' + name); }
  catch (error) { console.error('not ok - ' + name); throw error; }
}

function response(status, body) {
  return { ok: status >= 200 && status < 300, status, json: async () => body };
}

(async () => {
  await test('catalog declares deployed app URLs and available readiness', () => {
    const { context } = load();
    const catalog = context.THINK_GROW_APP_CATALOG;
    assert.equal(catalog.version, 1);
    assert.equal(Object.isFrozen(catalog), true);
    assert.equal(Object.isFrozen(catalog.apps), true);
    assert.equal(catalog.apps.length, 2);
    const ids = Array.from(catalog.apps, app => app.id);
    assert.deepEqual(ids, ['b21-school-operations', 'b22-transition-support']);
    assert.equal(new Set(ids).size, 2);
    for (const app of catalog.apps) {
      assert.equal(Object.isFrozen(app), true);
      assert.equal(app.status, 'available');
      assert.match(app.entryUrl, /^https:\/\//);
      assert.ok(app.name && app.summary && app.audience);
      assert.ok(Array.isArray(app.eligibleRoles) && app.eligibleRoles.length > 0);
      assert.ok(Array.isArray(app.audienceRoles) && app.audienceRoles.length > 0);
    }
    assert.equal(catalog.apps[0].code, 'B21');
    assert.equal(catalog.apps[1].code, 'B22');
  });

  await test('catalog never assigns B21 to plain teachers or B22 to guardians', () => {
    const { context } = load();
    const [b21, b22] = context.THINK_GROW_APP_CATALOG.apps;
    assert.deepEqual([...b21.audienceRoles], ['school_admin']);
    assert.deepEqual([...b21.eligibleRoles], ['school_admin']);
    assert.deepEqual([...b22.audienceRoles], ['student', 'teacher']);
    assert.deepEqual([...b22.eligibleRoles], ['student', 'teacher']);
    assert.equal(b21.audienceRoles.includes('teacher'), false);
    assert.equal(b21.eligibleRoles.includes('teacher'), false);
    assert.equal(b22.eligibleRoles.includes('guardian'), false);
  });

  await test('entry URL validation accepts only absolute credential-free HTTPS', () => {
    const { api } = load();
    assert.equal(api.validateEntryUrl('https://b21.example.org'), 'https://b21.example.org/');
    assert.equal(api.validateEntryUrl('  https://b22.example.org/start  '), 'https://b22.example.org/start');
    assert.equal(api.validateEntryUrl('https://b22.example.org/a?x=1#top'), 'https://b22.example.org/a?x=1#top');
    for (const bad of ['', '   ', 'http://b21.example.org/', '//b21.example.org/',
      '/apps.html', 'javascript:alert(1)', 'data:text/html,x', 'ftp://example.org/',
      'https://user:pass@example.org/', 'https://user@example.org/',
      'https://', 'not a url', 'https://example.org/\u0000', 'https://example.org/path\nmore',
      null, undefined, 42, {}, 'https://example.org/' + 'a'.repeat(2100)]) {
      assert.equal(api.validateEntryUrl(bad), '', 'expected rejection: ' + String(bad).slice(0, 40));
    }
  });

  await test('status resolution fails closed and paused never links', () => {
    const { api } = load();
    assert.equal(api.effectiveStatus({ status: 'planned', entryUrl: 'https://a.example.org/' }), 'planned');
    assert.equal(api.effectiveStatus({ status: 'available', entryUrl: 'https://a.example.org/' }), 'available');
    assert.equal(api.effectiveStatus({ status: 'available', entryUrl: '' }), 'planned');
    assert.equal(api.effectiveStatus({ status: 'available', entryUrl: 'http://a.example.org/' }), 'planned');
    assert.equal(api.effectiveStatus({ status: 'available', entryUrl: 'https://u:p@a.example.org/' }), 'planned');
    assert.equal(api.effectiveStatus({ status: 'paused', entryUrl: 'https://a.example.org/' }), 'paused');
    assert.equal(api.effectiveStatus({ status: 'deployed', entryUrl: 'https://a.example.org/' }), 'planned');
    assert.equal(api.effectiveStatus(null), 'planned');
    assert.equal(api.statusLabel({ status: 'available', entryUrl: '' }), '준비 중');
    assert.equal(api.statusLabel({ status: 'paused', entryUrl: '' }), '일시 중지');
  });

  await test('role filtering exposes only roles the session proves', () => {
    const { context, api } = load();
    const apps = context.THINK_GROW_APP_CATALOG.apps;
    const idsFor = role => Array.from(api.eligibleApps(apps, role), app => app.id);
    assert.deepEqual(idsFor('teacher'), ['b22-transition-support']);
    assert.deepEqual(idsFor('student'), ['b22-transition-support']);
    assert.deepEqual(idsFor('school_admin'), ['b21-school-operations']);
    assert.deepEqual(idsFor('guardian'), []);
    assert.deepEqual(idsFor('platform_operator'), []);
    assert.deepEqual(idsFor(''), []);
    assert.deepEqual(idsFor(null), []);
    assert.equal(api.eligibleApps(null, 'teacher').length, 0);
  });

  await test('rendered ready app exposes a noopener noreferrer HTTPS link', () => {
    const { page, api } = load({ autoIds: ['apps-list'] });
    const apps = [{ id: 'x', code: 'X', name: '시험 앱', summary: '요약', audience: '교사',
      eligibleRoles: ['teacher'], status: 'available', entryUrl: 'https://x.example.org/open' }];
    api.renderApps(page, page.elements['apps-list'], { role: 'teacher' }, apps);
    const card = all(page.elements['apps-list'], 'article')[0];
    assert.equal(card.getAttribute('data-app-status'), 'available');
    const link = all(card, 'a')[0];
    assert.equal(link.getAttribute('href'), 'https://x.example.org/open');
    assert.equal(link.getAttribute('target'), '_blank');
    assert.equal(link.getAttribute('rel'), 'noopener noreferrer');
    assert.equal(link.getAttribute('referrerpolicy'), 'no-referrer');
    assert.equal(all(card, 'button').length, 0);
    assert.match(card.textContent, /이용 대상/);
    assert.match(card.textContent, /시험 앱/);
    assert.match(card.textContent, /생각쑥쑥으로 로그인/);
    assert.match(card.textContent, /앱으로 돌아옵니다/);
    assert.doesNotMatch(card.textContent, /별도로 로그인해야 하며/);
  });

  await test('planned and invalid-url apps render a disabled button and no link', () => {
    const { page, api } = load({ autoIds: ['apps-list'] });
    const apps = [
      { id: 'p', code: 'P', name: '준비 앱', audience: '교사', eligibleRoles: ['teacher'],
        status: 'planned', entryUrl: '' },
      { id: 'i', code: 'I', name: '잘못된 주소 앱', audience: '교사', eligibleRoles: ['teacher'],
        status: 'available', entryUrl: 'http://insecure.example.org/' },
      { id: 's', code: 'S', name: '중지 앱', audience: '교사', eligibleRoles: ['teacher'],
        status: 'paused', entryUrl: 'https://paused.example.org/' },
    ];
    api.renderApps(page, page.elements['apps-list'], { role: 'teacher' }, apps);
    const cards = all(page.elements['apps-list'], 'article');
    assert.equal(cards.length, 3);
    assert.deepEqual(cards.map(card => card.getAttribute('data-app-status')),
      ['planned', 'planned', 'paused']);
    assert.equal(all(page.elements['apps-list'], 'a').length, 0);
    for (const card of cards) {
      const buttons = all(card, 'button');
      assert.equal(buttons.length, 1);
      assert.equal(buttons[0].disabled, true);
    }
    assert.equal(all(cards[0], 'button')[0].textContent, '준비 중');
    assert.equal(all(cards[2], 'button')[0].textContent, '일시 중지');
  });

  await test('empty role result renders an explanatory empty state, not a card', () => {
    const { page, api } = load({ autoIds: ['apps-list'] });
    api.renderApps(page, page.elements['apps-list'], { role: 'guardian' }, []);
    assert.equal(all(page.elements['apps-list'], 'article').length, 0);
    assert.match(page.elements['apps-list'].textContent, /이용할 수 있는 앱이 없습니다/);
  });

  await test('signed-out state offers login links and no app cards', () => {
    const { page, api } = load({ autoIds: ['apps-list'] });
    api.renderSignedOut(page, page.elements['apps-list']);
    const links = all(page.elements['apps-list'], 'a');
    assert.deepEqual(links.map(link => link.getAttribute('href')),
      ['/교사용_프로그램/essay.html', '/학생용_프로그램/essay.html', '/school-admin.html']);
    assert.equal(all(page.elements['apps-list'], 'article').length, 0);
  });

  await test('guardian state explains that guardian access is undecided', () => {
    const { page, api } = load({ autoIds: ['apps-list'] });
    api.renderGuardian(page, page.elements['apps-list'], { role: 'guardian', name: '합성 보호자' });
    assert.match(page.elements['apps-list'].textContent, /보호자 계정으로는 아직 이용할 수 있는 앱이 없습니다/);
    assert.match(page.elements['apps-list'].textContent, /합성 보호자/);
    assert.equal(all(page.elements['apps-list'], 'article').length, 0);
  });

  await test('booting a teacher session renders only the B22 link', async () => {
    const calls = [];
    const h = load({
      autoIds: ['apps-list', 'apps-status', 'apps-identity'],
      fetchImpl: async url => {
        calls.push(url);
        if (url === '/api/essay/session') {
          return response(200, { id: 't1', role: 'teacher', name: '합성 교사', school_name: '합성초' });
        }
        throw new Error('guardian endpoint must not be called for a teacher');
      },
    });
    await h.api.init();
    assert.deepEqual(calls, ['/api/essay/session']);
    assert.match(h.page.elements['apps-identity'].textContent, /합성 교사/);
    assert.match(h.page.elements['apps-identity'].textContent, /교사/);
    assert.match(h.page.elements['apps-status'].textContent, /1개의 앱/);
    const cards = all(h.page.elements['apps-list'], 'article');
    assert.equal(cards.length, 1);
    assert.equal(cards[0].getAttribute('data-app-id'), 'b22-transition-support');
    assert.equal(all(cards[0], 'a')[0].getAttribute('href'), 'https://b22-transition-support-hsadavgjkq-uc.a.run.app/');
    assert.match(cards[0].textContent, /초6 진학 준비/);
    assert.match(cards[0].textContent, /초등학교 6학년 2학기/);
  });

  await test('booting a school admin session renders only the B21 link', async () => {
    const h = load({
      autoIds: ['apps-list', 'apps-status', 'apps-identity'],
      fetchImpl: async url => {
        if (url === '/api/essay/session') {
          return response(200, { id: 'a1', role: 'school_admin', name: '합성 관리자',
            school_id: 'school-1', school_name: '합성초' });
        }
        throw new Error('unexpected ' + url);
      },
    });
    await h.api.init();
    const cards = all(h.page.elements['apps-list'], 'article');
    assert.equal(cards.length, 1);
    assert.equal(cards[0].getAttribute('data-app-id'), 'b21-school-operations');
    assert.equal(all(cards[0], 'a')[0].getAttribute('href'), 'https://b21-school-operations-hsadavgjkq-uc.a.run.app/');
    assert.match(h.page.elements['apps-status'].textContent, /1개의 앱/);
  });

  await test('a guardian session falls back to the guardian endpoint', async () => {
    const calls = [];
    const h = load({
      autoIds: ['apps-list', 'apps-status', 'apps-identity'],
      fetchImpl: async url => {
        calls.push(url);
        if (url === '/api/essay/session') return response(401, { code: 'AUTH_REQUIRED' });
        if (url === '/api/essay/guardian/session') {
          return response(200, { id: 'g1', role: 'guardian', name: '합성 보호자', login: 'g@example.test' });
        }
        throw new Error('unexpected ' + url);
      },
    });
    await h.api.init();
    assert.deepEqual(calls, ['/api/essay/session', '/api/essay/guardian/session']);
    assert.match(h.page.elements['apps-status'].textContent, /보호자 계정/);
    assert.equal(all(h.page.elements['apps-list'], 'article').length, 0);
  });

  await test('guardian endpoint server error keeps the unavailable retry state', async () => {
    const h = load({
      autoIds: ['apps-list', 'apps-status', 'apps-identity'],
      fetchImpl: async url => {
        if (url === '/api/essay/session') return response(401, { code: 'AUTH_REQUIRED' });
        if (url === '/api/essay/guardian/session') return response(503, { code: 'UNAVAILABLE' });
        throw new Error('unexpected ' + url);
      },
    });
    await h.api.init();
    assert.match(h.page.elements['apps-status'].textContent, /확인하지 못했습니다/);
    assert.doesNotMatch(h.page.elements['apps-status'].textContent, /로그인이 필요합니다/);
    assert.equal(all(h.page.elements['apps-list'], 'a').length, 0);
    const buttons = all(h.page.elements['apps-list'], 'button');
    assert.equal(buttons.length, 1);
    assert.equal(buttons[0].textContent, '다시 확인');
  });

  await test('guardian endpoint network failure keeps the unavailable retry state', async () => {
    const h = load({
      autoIds: ['apps-list', 'apps-status', 'apps-identity'],
      fetchImpl: async url => {
        if (url === '/api/essay/session') return response(401, { code: 'AUTH_REQUIRED' });
        throw new Error('offline');
      },
    });
    await h.api.init();
    assert.match(h.page.elements['apps-status'].textContent, /확인하지 못했습니다/);
    assert.doesNotMatch(h.page.elements['apps-status'].textContent, /로그인이 필요합니다/);
    assert.equal(all(h.page.elements['apps-list'], 'a').length, 0);
  });

  await test('guardian endpoint 403 is still treated as signed out', async () => {
    const h = load({
      autoIds: ['apps-list', 'apps-status', 'apps-identity'],
      fetchImpl: async url => {
        if (url === '/api/essay/session') return response(401, { code: 'AUTH_REQUIRED' });
        return response(403, { code: 'ACCOUNT_INACTIVE' });
      },
    });
    await h.api.init();
    assert.match(h.page.elements['apps-status'].textContent, /로그인이 필요합니다/);
    assert.equal(all(h.page.elements['apps-list'], 'a').length, 3);
  });

  await test('guardian payload without the guardian role is treated as signed out', async () => {
    const h = load({
      autoIds: ['apps-list', 'apps-status', 'apps-identity'],
      fetchImpl: async url => {
        if (url === '/api/essay/session') return response(401, { code: 'AUTH_REQUIRED' });
        return response(200, { id: 'x1', role: 'teacher', name: '합성 교사' });
      },
    });
    await h.api.init();
    assert.match(h.page.elements['apps-status'].textContent, /로그인이 필요합니다/);
    assert.equal(all(h.page.elements['apps-list'], 'a').length, 3);
  });

  await test('signed-out session shows login links', async () => {
    const h = load({
      autoIds: ['apps-list', 'apps-status', 'apps-identity'],
      fetchImpl: async url => response(401, { code: 'AUTH_REQUIRED' }),
    });
    await h.api.init();
    assert.match(h.page.elements['apps-status'].textContent, /로그인이 필요합니다/);
    assert.equal(all(h.page.elements['apps-list'], 'a').length, 3);
    assert.equal(all(h.page.elements['apps-list'], 'article').length, 0);
  });

  await test('server error is reported as unavailable with a retry control', async () => {
    const h = load({
      autoIds: ['apps-list', 'apps-status', 'apps-identity'],
      fetchImpl: async url => {
        if (url === '/api/essay/session') return response(500, { code: 'INTERNAL' });
        return response(401, {});
      },
    });
    await h.api.init();
    assert.match(h.page.elements['apps-status'].textContent, /확인하지 못했습니다/);
    const buttons = all(h.page.elements['apps-list'], 'button');
    assert.equal(buttons.length, 1);
    assert.equal(buttons[0].textContent, '다시 확인');
  });

  await test('network failure is reported as unavailable', async () => {
    const h = load({
      autoIds: ['apps-list', 'apps-status', 'apps-identity'],
      fetchImpl: async () => { throw new Error('offline'); },
    });
    await h.api.init();
    assert.match(h.page.elements['apps-status'].textContent, /확인하지 못했습니다/);
    assert.equal(all(h.page.elements['apps-list'], 'button').length, 1);
  });

  await test('malformed 200 response is treated as unavailable, not signed out', async () => {
    const h = load({
      autoIds: ['apps-list', 'apps-status', 'apps-identity'],
      fetchImpl: async url => {
        if (url === '/api/essay/session') {
          return { ok: true, status: 200, json: async () => { throw new Error('bad json'); } };
        }
        return response(401, {});
      },
    });
    await h.api.init();
    assert.match(h.page.elements['apps-status'].textContent, /확인하지 못했습니다/);
    assert.equal(all(h.page.elements['apps-list'], 'button').length, 1);
  });

  await test('role-less 200 payload is treated as signed out', async () => {
    const h = load({
      autoIds: ['apps-list', 'apps-status', 'apps-identity'],
      fetchImpl: async url => (url === '/api/essay/session' ? response(200, {}) : response(401, {})),
    });
    await h.api.init();
    assert.match(h.page.elements['apps-status'].textContent, /로그인이 필요합니다/);
    assert.equal(all(h.page.elements['apps-list'], 'article').length, 0);
  });

  await test('missing catalog is reported as unavailable instead of an empty account', async () => {
    const h = load({
      autoIds: ['apps-list', 'apps-status', 'apps-identity'],
      withCatalog: false,
      fetchImpl: async url => (url === '/api/essay/session'
        ? response(200, { id: 't1', role: 'teacher', name: '합성 교사' })
        : response(401, {})),
    });
    await h.api.init();
    assert.match(h.page.elements['apps-status'].textContent, /앱 목록을 불러오지 못했습니다/);
    assert.equal(all(h.page.elements['apps-list'], 'article').length, 0);
    assert.equal(all(h.page.elements['apps-list'], 'button').length, 1);
  });

  await test('cloud launcher adds no teacher menu item (MENU-M8) and keeps the student group', () => {
    const context = vm.createContext({ console });
    context.window = context;
    let teacherCalls = 0, studentCalls = 0;
    context.teacherNavGroups = () => { teacherCalls += 1; return [{ id: 'prepare', items: [{ view: 'problems' }] }]; };
    context.studentNavGroups = () => { studentCalls += 1; return [{ id: 'student-records', items: [] }]; };
    vm.runInContext(fs.readFileSync(path.join(root, 'cloud/site/cloud-app-launcher-ui.js'), 'utf8'), context);
    const teacher = vm.runInContext('teacherNavGroups()', context);
    const student = vm.runInContext('studentNavGroups()', context);
    assert.equal(teacher.some(group => group.id === 'apps'), false);
    const prepare = teacher.find(group => group.id === 'prepare');
    assert.deepEqual(Array.from(prepare.items, item => item.view), ['problems']);
    const apps = student.filter(group => group.id === 'apps');
    assert.equal(apps.length, 1);
    assert.deepEqual(Array.from(apps[0].items, item => item.href), ['/apps.html']);
    assert.equal(teacherCalls, 1, 'teacherNavGroups is not wrapped any more');
    assert.equal(studentCalls, 1);
    assert.equal(vm.runInContext('teacherNavGroups().find(g=>g.id==="prepare").items.filter(i=>i.href==="/apps.html").length', context), 0);
  });

  await test('cloud launcher no-ops when LAN nav functions are absent', () => {
    const context = vm.createContext({ console });
    context.window = context;
    assert.doesNotThrow(() => vm.runInContext(
      fs.readFileSync(path.join(root, 'cloud/site/cloud-app-launcher-ui.js'), 'utf8'), context));
  });

  await test('apps page keeps user-facing copy free of implementation details', () => {
    const html = fs.readFileSync(path.join(root, 'cloud/site/apps.html'), 'utf8');
    assert.match(html, /src="\/apps-catalog\.js"/);
    assert.match(html, /src="\/apps\.js"/);
    assert.match(html, /href="\/apps\.css"/);
    assert.match(html, /id="apps-list"/);
    assert.match(html, /id="apps-status"/);
    assert.doesNotMatch(html, /localStorage|sessionStorage/);
    assert.doesNotMatch(html, /__session|HttpOnly|SameSite/);
    const main = html.slice(html.indexOf('<main'), html.indexOf('</main>'));
    assert.doesNotMatch(main, /apps-catalog\.js|docs\/app-integration-contract\.md|<code>/);
    assert.match(main, /로그인 후 이용할 수 있는 앱/);
    assert.doesNotMatch(main, /앱 준비 상태/);
    assert.doesNotMatch(main, /자동 로그인\(SSO\)은 <strong>연결되지 않았습니다<\/strong>/);
    assert.doesNotMatch(main, /별도로 로그인해야 할 수 있습니다/);
    assert.match(html, /이용 권한이 자동으로 생기지는 않으며/);
  });

  await test('X3: no B21/B22 codes or fixed colors on the app list screens', () => {
    const strip = text => text.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '').replace(/<!--[\s\S]*?-->/g, '');
    for (const name of ['apps.html', 'apps.js', 'apps.css', 'cloud-app-launcher-ui.js']) {
      const text = strip(fs.readFileSync(path.join(root, 'cloud/site', name), 'utf8'));
      assert.doesNotMatch(text, /B2[12]/, name);
    }
    // The catalog keeps a `code` data field (tests and servers read it); no other line may carry a code.
    const catalog = strip(fs.readFileSync(path.join(root, 'cloud/site/apps-catalog.js'), 'utf8'));
    for (const line of catalog.split(/\r?\n/)) if (!/^\s*code: 'B2[12]',$/.test(line)) assert.doesNotMatch(line, /B2[12]/, line);
    const css = strip(fs.readFileSync(path.join(root, 'cloud/site/apps.css'), 'utf8'));
    assert.doesNotMatch(css, /#[0-9a-fA-F]{3,8}|rgba?\(/);
    const html = fs.readFileSync(path.join(root, 'cloud/site/apps.html'), 'utf8');
    assert.match(html, /교사 화면으로 돌아가기/);
    assert.doesNotMatch(html, /학생 화면<\/a>/);
  });

  await test('MENU-M15: only the teacher bundle carries the app scripts, before the external links module', () => {
    const prepare = fs.readFileSync(path.join(root, 'scripts/firebase_prepare.py'), 'utf8').replace(/\r\n/g, '\n');
    const start = prepare.indexOf('def essay_bundle');
    const bundle = prepare.slice(start, prepare.indexOf('\ndef ', start + 1));
    const block = '    if teacher:\n        modules.append({"path": "/apps-catalog.js"';
    assert.ok(bundle.includes(block), 'catalog is added inside an if teacher: block');
    const catalogAt = bundle.indexOf('"/apps-catalog.js"');
    const appsAt = bundle.indexOf('"/apps.js"');
    const externalAt = bundle.indexOf('"/cloud-external-links-ui.js"');
    assert.ok(catalogAt > 0 && catalogAt < appsAt && appsAt < externalAt);
    assert.equal(bundle.split('"/apps.js"').length, 2);
    assert.equal(bundle.split('"/apps-catalog.js"').length, 2);
    const between = bundle.slice(appsAt, externalAt).split('\n');
    assert.equal(between.length, 2, 'the next line after apps.js is the external links module');
    assert.ok(between[1].startsWith('    modules.append('), 'external links module is outside if teacher:');
  });

  await test('hosting prepare keeps the app files and bundles the cloud launcher', () => {
    const prepare = fs.readFileSync(path.join(root, 'scripts/firebase_prepare.py'), 'utf8');
    assert.match(prepare, /\/cloud-app-launcher-ui\.js/);
    assert.match(prepare, /WEB_EXTENSIONS = \{[^}]*"\.html"[^}]*"\.js"/);
    assert.match(prepare, /WEB_EXTENSIONS = \{[^}]*"\.css"/);
  });
})();
