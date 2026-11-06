// A10: synthetic entry checks for inquiry.html?activity_id=<id>.
// The real inquiry.js controller runs against a small DOM and recorded fetch.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

class Element {
  constructor(tag) {
    this.tagName = tag.toUpperCase();
    this.children = [];
    this.value = '';
    this.textContent = '';
    this.hidden = false;
    this.listeners = {};
  }
  append(...nodes) { nodes.forEach(n => { if (n && typeof n === 'object') n.parentElement = this; this.children.push(n); }); }
  replaceChildren(...nodes) { this.children = []; this.append(...nodes); }
  addEventListener(type, fn) { this.listeners[type] = fn; }
  setAttribute(k, v) { this[k] = v; }
  getAttribute(k) { return this[k]; }
  querySelector(sel) { return this.children.find(n => n.tagName === sel.toUpperCase()) || null; }
  querySelectorAll() { return []; }
}

function response(status, payload) {
  return { ok: status >= 200 && status < 300, status, json: async () => payload };
}

function flush() {
  return new Promise(resolve => setImmediate(resolve));
}

function harness({ search, workspaceResponses = [], joinResponse, loginResponse } = {}) {
  const ids = [
    'notice', 'studentLoginPrompt', 'entrySection', 'workspaceSection',
    'identity', 'logout', 'inputEntryCode', 'joinCodeForm', 'studentLoginForm',
  ];
  const elements = {};
  ids.forEach(id => { elements[id] = new Element(id === 'inputEntryCode' ? 'input' : 'div'); });
  elements.workspaceSection.hidden = true;
  elements.studentLoginPrompt.hidden = true;
  const requests = [];
  const windowListeners = {};
  const location = { search: search || '', reloadCount: 0, reload() { this.reloadCount += 1; } };
  const windowObject = {
    location,
    addEventListener(type, fn) { windowListeners[type] = fn; },
    removeEventListener() {},
  };
  const context = vm.createContext({
    console,
    URLSearchParams,
    document: {
      getElementById: id => elements[id] || null,
      querySelectorAll: () => [],
      createElement: tag => new Element(tag),
    },
    window: windowObject,
    location,
    setTimeout: () => 0,
    clearTimeout() {},
    setInterval: () => 0,
    clearInterval() {},
    confirm: () => true,
    appConfirm: async () => true,
    appAlert() {},
    appPrompt: async (_message, options) => options?.value ?? '',
    fetch: async (url, options = {}) => {
      requests.push({ url, options });
      if (url.startsWith('/api/inquiry/workspace')) {
        const next = workspaceResponses.shift() || response(403, { error: '아직 모둠에 배정되지 않았습니다. 선생님께 문의해 주세요.' });
        return next;
      }
      if (url === '/api/inquiry/join') return joinResponse || response(401, { error: '로그인이 필요합니다.' });
      if (url === '/api/essay/login') return loginResponse || response(200, { id: 's1', role: 'student' });
      if (url === '/api/session') return response(401, { valid: false });
      return response(404, { error: 'not found' });
    },
  });
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../학생용_프로그램/inquiry.js'), 'utf8'), context);
  return { context, elements, requests, location, windowListeners };
}

async function start(config) {
  const h = harness(config);
  await h.windowListeners.DOMContentLoaded();
  await flush();
  return h;
}

function workspaceRequests(h) {
  return h.requests.filter(r => r.url.startsWith('/api/inquiry/workspace'));
}

test('A10 direct activity entry uses the workspace API and never code joining', async () => {
  const h = await start({
    search: '?activity_id=act_denied',
    workspaceResponses: [response(401, { error: '로그인이 필요합니다.' })],
  });
  assert.equal(workspaceRequests(h).length, 1);
  assert.equal(workspaceRequests(h)[0].url, '/api/inquiry/workspace?activity_id=act_denied');
  assert.ok(!h.requests.some(r => r.url === '/api/inquiry/join'));
  assert.equal(h.elements.studentLoginPrompt.hidden, false);
  assert.match(h.elements.notice.textContent, /학생 로그인/);
  assert.equal(h.elements.workspaceSection.hidden, true);
});

test('A10 tampered activity_id is denied by the server and stays closed', async () => {
  const h = await start({
    search: '?activity_id=act_other_student',
    workspaceResponses: [response(403, { error: '아직 모둠에 배정되지 않았습니다. 선생님께 문의해 주세요.' })],
  });
  assert.equal(workspaceRequests(h)[0].url, '/api/inquiry/workspace?activity_id=act_other_student');
  assert.match(h.elements.notice.textContent, /배정되지 않았습니다/);
  assert.equal(h.elements.workspaceSection.hidden, true);
  assert.equal(h.elements.studentLoginPrompt.hidden, true);
  assert.ok(!h.requests.some(r => r.url === '/api/inquiry/join'));
});

test('A10 login resumes the original activity_id', async () => {
  const h = await start({
    search: '?activity_id=act_resume',
    workspaceResponses: [
      response(401, { error: '로그인이 필요합니다.' }),
      response(403, { error: '아직 모둠에 배정되지 않았습니다. 선생님께 문의해 주세요.' }),
    ],
  });
  assert.equal(h.elements.studentLoginPrompt.hidden, false);
  h.elements.studentLoginForm.login = { value: 'sky01' };
  h.elements.studentLoginForm.password = { value: 'pwd1' };
  await h.elements.studentLoginForm.listeners.submit({
    preventDefault() {},
    target: h.elements.studentLoginForm,
  });
  await flush();
  const workspace = workspaceRequests(h);
  assert.equal(workspace.length, 2);
  assert.equal(workspace[0].url, '/api/inquiry/workspace?activity_id=act_resume');
  assert.equal(workspace[1].url, '/api/inquiry/workspace?activity_id=act_resume');
  assert.ok(h.requests.some(r => r.url === '/api/essay/login'));
  assert.equal(h.location.reloadCount, 0);
});

test('A10 existing code joining is preserved when no activity_id is present', async () => {
  const h = await start({
    search: '?code=abc123',
    joinResponse: response(401, { error: '로그인이 필요합니다.' }),
  });
  assert.equal(workspaceRequests(h).length, 0);
  const join = h.requests.find(r => r.url === '/api/inquiry/join');
  assert.ok(join);
  assert.deepEqual(JSON.parse(join.options.body), { code: 'ABC123' });
  assert.equal(h.elements.inputEntryCode.value, 'ABC123');
  assert.equal(h.elements.studentLoginPrompt.hidden, false);
  assert.match(h.elements.notice.textContent, /모둠에 참여하려면 먼저 학생 로그인/);
});
