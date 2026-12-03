// Inquiry page opened without a code or an activity: it asks who is signed in with the essay session,
// the same one its own login and logout use. Runs the real inquiry.js with a small fake page; synthetic data only.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

class Element {
  constructor(tag) { this.tagName = tag.toUpperCase(); this.children = []; this.value = ''; this.textContent = ''; this.hidden = false; this.listeners = {}; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = nodes; }
  addEventListener(type, fn) { this.listeners[type] = fn; }
  setAttribute(k, v) { this[k] = v; }
  getAttribute(k) { return this[k]; }
  querySelector() { return null; }
  querySelectorAll() { return []; }
}
const reply = (status, payload) => ({ ok: status >= 200 && status < 300, status, json: async () => payload });
const settle = async () => { for (let i = 0; i < 6; i++) await new Promise(resolve => setImmediate(resolve)); };

// session: a reply, or 'network' for a failed request.
async function open(session, search = '') {
  const elements = {};
  ['notice', 'studentLoginPrompt', 'entrySection', 'workspaceSection', 'identity', 'logout', 'inputEntryCode', 'joinCodeForm', 'studentLoginForm']
    .forEach(id => { elements[id] = new Element(id === 'inputEntryCode' ? 'input' : 'div'); });
  elements.logout.hidden = true; // as in inquiry.html
  const requests = [], listeners = {};
  const location = { search, reload() {} };
  const windowObject = { location, addEventListener(type, fn) { listeners[type] = fn; }, removeEventListener() {} };
  const context = vm.createContext({
    console, URLSearchParams, window: windowObject, location,
    document: { getElementById: id => elements[id] || null, querySelectorAll: () => [], createElement: tag => new Element(tag) },
    setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, clearInterval() {},
    confirm: () => true, appConfirm: async () => true, appAlert() {}, appPrompt: async () => '',
    fetch: async url => {
      requests.push(url);
      if (url === '/api/essay/session') { if (session === 'network') throw new Error('offline'); return session; }
      // What the online server answers for an address it does not have.
      return reply(503, { error: '온라인 기능을 준비하고 있습니다.', code: 'CLOUD_MIGRATION_PENDING' });
    },
  });
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../학생용_프로그램/inquiry.js'), 'utf8'), context);
  await listeners.DOMContentLoaded();
  await settle();
  return { elements, requests };
}

test('a signed-in student sees the student label and the logout button', async () => {
  const page = await open(reply(200, { id: 's1', role: 'student', name: '합성 학생' }));
  assert.equal(page.elements.identity.textContent, '학생');
  assert.equal(page.elements.logout.hidden, false);
});

test('the page asks the essay session once and never the classroom-PC-only /api/session', async () => {
  const page = await open(reply(200, { id: 's1', role: 'student', name: '합성 학생' }));
  assert.deepEqual(page.requests, ['/api/essay/session']);
});

test('nobody signed in (401): no label, logout stays hidden, no notice', async () => {
  const page = await open(reply(401, { error: '로그인이 필요합니다.' }));
  assert.equal(page.elements.identity.textContent, '');
  assert.equal(page.elements.logout.hidden, true);
  assert.equal(page.elements.notice.textContent, '');
});

test('a teacher session on the student inquiry page is not shown as a student', async () => {
  const page = await open(reply(200, { id: 't1', role: 'teacher', name: '합성 교사' }));
  assert.equal(page.elements.identity.textContent, '');
  assert.equal(page.elements.logout.hidden, true);
});

test('a server error or a failed request leaves the page as it was, without a notice', async () => {
  for (const session of [reply(503, { error: 'x' }), 'network']) {
    const page = await open(session);
    assert.equal(page.elements.identity.textContent, '');
    assert.equal(page.elements.logout.hidden, true);
    assert.equal(page.elements.notice.textContent, '');
  }
});

test('with a code or an activity in the address the session is not asked (unchanged)', async () => {
  for (const search of ['?code=ABC123', '?activity_id=act_1']) {
    const page = await open(reply(200, { id: 's1', role: 'student' }), search);
    assert.equal(page.requests.includes('/api/essay/session'), false);
  }
});
