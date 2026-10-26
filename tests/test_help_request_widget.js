// Synthetic DOM/VM test for the A09 student help-request widget.
// No network, browser, or production data is used.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

class Element {
  constructor(tag) {
    this.tagName = tag.toUpperCase();
    this.children = [];
    this.textContent = '';
    this.className = '';
    this.disabled = false;
    this.hidden = false;
    this.dataset = {};
    this.attributes = {};
    this.listeners = {};
  }
  append(...nodes) {
    nodes.forEach(node => {
      if (node && typeof node === 'object') node.parentElement = this;
      this.children.push(node);
    });
  }
  setAttribute(name, value) { this.attributes[name] = value; }
  addEventListener(type, handler) { (this.listeners[type] ||= []).push(handler); }
  click() { (this.listeners.click || []).forEach(handler => handler({ currentTarget: this })); }
}

function all(root) {
  return [root, ...root.children.filter(node => node instanceof Element).flatMap(all)];
}

function deferred() {
  let resolve;
  const promise = new Promise(done => { resolve = done; });
  return { promise, resolve };
}

function harness() {
  const body = new Element('body');
  const requests = [];
  let responses = [];
  const context = vm.createContext({
    console,
    document: {
      body,
      createElement: tag => new Element(tag),
    },
    window: {},
    URLSearchParams,
    fetch: async (url, options = {}) => {
      requests.push({
        url,
        method: options.method || 'GET',
        body: options.body ? JSON.parse(options.body) : null,
      });
      const next = responses.shift();
      if (!next) throw new Error('UNMOCKED FETCH ' + url);
      return next;
    },
  });
  vm.runInContext(
    fs.readFileSync(path.join(__dirname, '../학생용_프로그램/help-request-widget.js'), 'utf8'),
    context
  );
  return { context, requests, body, respond: (...items) => { responses = items; } };
}

function ok(value) {
  return { ok: true, status: 200, json: async () => value };
}

function fail(status, message) {
  return { ok: false, status, json: async () => ({ error: message }) };
}

async function settle() {
  await new Promise(resolve => setImmediate(resolve));
  await new Promise(resolve => setImmediate(resolve));
}

function widget(h, options = {}) {
  const host = new Element('div');
  const instance = h.context.window.StudentHelpRequestWidget.create({
    host,
    contextType: 'assignment',
    contextId: 'assign_1',
    classId: 'class_1',
    title: '수업 중 도움 요청',
    ...options,
  });
  return { host, instance };
}

test('student widget distinguishes loading, empty, requested, acknowledged, and resolved', async () => {
  const h = harness();
  h.respond(ok({ items: [] }));
  const { host, instance } = widget(h);
  const status = () => all(host).find(node => (node.className || '').split(' ').includes('student-help-status'));
  const button = () => all(host).find(node => (node.className || '').split(' ').includes('student-help-button'));

  assert.match(status().className, /is-loading/);
  await settle();
  assert.match(status().className, /is-empty/);
  assert.match(status().textContent, /아직 도움 요청을 보내지 않았습니다/);
  assert.equal(button().disabled, false);

  h.respond(ok({
    created: true,
    request: {
      id: 'hr1_demo_assign_1_s1', status: 'requested',
      requested_at: '2026-10-25T01:00:00Z', request_count: 1,
    },
    message: '도움 요청을 보냈습니다. 선생님이 확인하면 알려드릴게요.',
  }));
  button().click();
  await settle();
  assert.equal(h.requests.filter(row => row.method === 'POST').length, 1);
  assert.match(status().textContent, /도움 요청을 보냈습니다/);
  assert.match(status().className, /is-requested/);
  assert.equal(button().disabled, true);
  assert.equal(button().textContent, '도움 요청 접수됨');

  h.respond(ok({
    items: [{
      id: 'hr1_demo_assign_1_s1', context_type: 'assignment', context_id: 'assign_1',
      status: 'acknowledged',
      requested_at: '2026-10-25T01:00:00Z', acknowledged_at: '2026-10-25T01:02:00Z',
      acknowledged_by: '김선생', request_count: 1,
    }],
  }));
  await instance.reload();
  await settle();
  assert.match(status().textContent, /선생님이 확인했습니다/);
  assert.match(status().className, /is-acknowledged/);
  assert.equal(button().disabled, true);
  assert.equal(button().textContent, '선생님 확인 완료');

  h.respond(ok({
    items: [{
      id: 'hr1_demo_assign_1_s1', context_type: 'assignment', context_id: 'assign_1',
      status: 'resolved',
      requested_at: '2026-10-25T01:00:00Z', acknowledged_at: '2026-10-25T01:02:00Z',
      resolved_at: '2026-10-25T01:05:00Z', resolved_by: '김선생', request_count: 1,
    }],
  }));
  await instance.reload();
  await settle();
  assert.match(status().textContent, /지원 완료/);
  assert.match(status().textContent, /김선생 선생님/);
  assert.match(status().className, /is-resolved/);
  assert.equal(button().disabled, false);
  assert.equal(button().textContent, '도움 요청 다시 보내기');
});

test('widget reports a load failure instead of inventing zero requests', async () => {
  const h = harness();
  h.respond(fail(503, '합성 오류'));
  const { host } = widget(h);
  await settle();
  const nodes = all(host);
  const status = nodes.find(node => (node.className || '').split(' ').includes('student-help-status'));
  const retry = nodes.find(node => (node.className || '').split(' ').includes('student-help-retry'));
  assert.match(status.className || '', /is-error/);
  assert.match(status.textContent, /확인하지 못했습니다/);
  assert.doesNotMatch(status.textContent, /0/);
  assert.equal(retry.hidden, false);
});

test('widget shows a send error and never claims success', async () => {
  const h = harness();
  h.respond(ok({ items: [] }));
  const { host } = widget(h);
  await settle();
  const button = all(host).find(node => (node.className || '').split(' ').includes('student-help-button'));

  h.respond(fail(409, '이미 접수된 도움 요청이 있습니다.'));
  button.click();
  await settle();
  const status = all(host).find(node => (node.className || '').split(' ').includes('student-help-status'));
  assert.match(status.className, /is-error/);
  assert.match(status.textContent, /이미 접수된 도움 요청이 있습니다/);
  assert.equal(button.disabled, false);
});

test('a stale initial status response cannot erase a submitted request', async () => {
  const h = harness();
  const initial = deferred();
  h.respond(initial.promise);
  const { host } = widget(h);
  const status = () => all(host).find(node => (node.className || '').split(' ').includes('student-help-status'));
  const button = () => all(host).find(node => (node.className || '').split(' ').includes('student-help-button'));

  assert.match(status().className, /is-loading/);

  // A send starts while the initial (empty) status lookup is still in flight.
  h.respond(ok({
    created: true,
    request: {
      id: 'hr1_student_owned', status: 'requested',
      requested_at: '2026-10-25T01:00:00Z', request_count: 1,
    },
    message: '도움 요청을 보냈습니다. 선생님이 확인하면 알려드릴게요.',
  }));
  button().click();
  await settle();
  assert.match(status().textContent, /도움 요청을 보냈습니다/);
  assert.match(status().className, /is-requested/);

  // The older empty lookup resolves afterwards and must be ignored.
  initial.resolve(ok({ items: [] }));
  await settle();
  assert.match(status().textContent, /도움 요청을 보냈습니다/);
  assert.match(status().className, /is-requested/);
  assert.equal(button().disabled, true);
});

test('a stale failed status response cannot overwrite a submitted request', async () => {
  const h = harness();
  const initial = deferred();
  h.respond(initial.promise);
  const { host } = widget(h);
  const status = () => all(host).find(node => (node.className || '').split(' ').includes('student-help-status'));
  const button = () => all(host).find(node => (node.className || '').split(' ').includes('student-help-button'));

  h.respond(ok({
    created: true,
    request: { id: 'hr1_student_owned', status: 'requested', requested_at: '2026-10-25T01:00:00Z' },
    message: '도움 요청을 보냈습니다. 선생님이 확인하면 알려드릴게요.',
  }));
  button().click();
  await settle();

  initial.resolve(fail(503, '합성 지연 오류'));
  await settle();
  assert.match(status().className, /is-requested/);
  assert.doesNotMatch(status().className, /is-error/);
  assert.match(status().textContent, /도움 요청을 보냈습니다/);
});

test('widget filters status by its own context and sends an explicit request payload', async () => {
  const h = harness();
  h.respond(ok({
    items: [{
      id: 'hr1_demo_act_1_s1', context_type: 'inquiry', context_id: 'act_1',
      status: 'acknowledged', acknowledged_at: '2026-10-25T01:02:00Z',
    }],
  }));
  const { host } = widget(h);
  await settle();
  const status = all(host).find(node => (node.className || '').split(' ').includes('student-help-status'));
  assert.match(status.textContent, /아직 도움 요청을 보내지 않았습니다/);

  const button = all(host).find(node => (node.className || '').split(' ').includes('student-help-button'));
  h.respond(ok({
    created: true,
    request: { id: 'hr1_demo_assign_1_s1', status: 'requested', requested_at: '2026-10-25T01:00:00Z' },
  }));
  button.click();
  button.click();
  await settle();
  const post = h.requests.find(row => row.method === 'POST');
  assert.deepEqual(post.body, { context_type: 'assignment', context_id: 'assign_1', class_id: 'class_1' });
  assert.equal(h.requests[0].url, '/api/essay/my-help-requests?context_type=assignment&context_id=assign_1&class_id=class_1');

  const sent = h.requests.filter(row => row.method === 'POST');
  assert.equal(sent.length, 1);
});
