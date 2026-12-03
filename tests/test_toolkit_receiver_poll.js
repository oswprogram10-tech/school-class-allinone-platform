// Student toolkit receiver polling: quiet while signed out or hidden, unchanged otherwise.
// Runs the real essay-toolkit.js with a fake document, fetch and setInterval (no network).
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

class Element {
  constructor(tag) { this.tagName = tag.toUpperCase(); this.children = []; this.textContent = ''; this.dataset = {}; this.style = {}; }
  append(...nodes) { nodes.forEach(n => { if (n && typeof n === 'object') n.parentElement = this; this.children.push(n); }); }
  addEventListener() {}
}

const POLL_MS = 5000;
const settle = async () => { for (let i = 0; i < 8; i++) await new Promise(r => setImmediate(r)); };

// status: number or 'network'; the current value is read on every request.
function harness(initialStatus = 200) {
  const control = { status: initialStatus, hidden: false };
  const requests = [], intervals = [], listeners = {};
  const body = new Element('body');
  body.dataset = { role: 'student' };
  const document = {
    body,
    readyState: 'complete',
    get hidden() { return control.hidden; },
    getElementById: () => null,
    createElement: tag => new Element(tag),
    addEventListener(type, fn) { (listeners[type] = listeners[type] || []).push(fn); },
  };
  const context = vm.createContext({
    console,
    document,
    window: {},
    setTimeout: () => 0,
    clearTimeout() {},
    setInterval: (fn, ms) => { intervals.push({ fn, ms }); return intervals.length; },
    clearInterval() {},
    fetch: async url => {
      requests.push(url);
      if (control.status === 'network') throw new Error('offline');
      const status = control.status;
      return { ok: status >= 200 && status < 300, status, json: async () => (status === 200 ? [] : { error: 'x' }) };
    },
  });
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../학생용_프로그램/essay-toolkit.js'), 'utf8'), context);
  const stateRequests = () => requests.filter(u => String(u).includes('toolkit-state')).length;
  const poll = intervals.find(i => i.ms === POLL_MS);
  return {
    control, listeners, context, toolkit: () => context.window.EssayToolkit, stateRequests, poll,
    async cycle(n = 1) { for (let i = 0; i < n; i++) { poll.fn(); await settle(); } },
    visibility(hidden) { control.hidden = hidden; (listeners.visibilitychange || []).forEach(fn => fn({ type: 'visibilitychange' })); },
  };
}

test('signed-in visible tab polls at start and on every cycle, as before', async () => {
  const h = harness();
  await settle();
  assert.equal(h.stateRequests(), 1);
  await h.cycle(5);
  assert.equal(h.stateRequests(), 6);
});

test('a 401 pauses polling for 11 cycles and retries on the 12th, repeatedly', async () => {
  const h = harness(401);
  await settle();
  assert.equal(h.stateRequests(), 1);
  await h.cycle(11);
  assert.equal(h.stateRequests(), 1);
  await h.cycle(1);
  assert.equal(h.stateRequests(), 2);
  await h.cycle(11);
  assert.equal(h.stateRequests(), 2);
  await h.cycle(1);
  assert.equal(h.stateRequests(), 3);
});

test('a successful refreshReceiver after a 401 resumes polling every cycle', async () => {
  const h = harness();
  h.control.status = 401;
  await h.toolkit().refreshReceiver();
  const base = h.stateRequests();
  await h.cycle(3);
  assert.equal(h.stateRequests(), base);
  h.control.status = 200;
  await h.toolkit().refreshReceiver();
  const resumed = h.stateRequests();
  assert.equal(resumed, base + 1);
  await h.cycle(4);
  assert.equal(h.stateRequests(), resumed + 4);
});

test('a hidden tab makes no requests; becoming visible refreshes at once, then every cycle', async () => {
  const h = harness();
  await settle();
  const base = h.stateRequests();
  assert.ok(h.listeners.visibilitychange && h.listeners.visibilitychange.length === 1);
  h.visibility(true);
  await settle();
  assert.equal(h.stateRequests(), base);
  await h.cycle(6);
  assert.equal(h.stateRequests(), base);
  h.visibility(false);
  await settle();
  assert.equal(h.stateRequests(), base + 1);
  await h.cycle(3);
  assert.equal(h.stateRequests(), base + 4);
});

test('errors other than 401 do not count as signed out', async () => {
  for (const status of [500, 'network']) {
    const h = harness();
    h.control.status = status;
    await h.toolkit().refreshReceiver();
    const base = h.stateRequests();
    await h.cycle(3);
    assert.equal(h.stateRequests(), base + 3, 'status ' + status);
  }
});

test('refreshReceiver keeps its result contract', async () => {
  const h = harness();
  assert.deepEqual(await h.toolkit().refreshReceiver(), []);
  h.control.status = 401;
  assert.equal(await h.toolkit().refreshReceiver(), undefined);
  h.control.status = 500;
  assert.equal(await h.toolkit().refreshReceiver(), undefined);
});

test('essay.js wakes the receiver right after login, exactly once, inside start()', () => {
  const source = fs.readFileSync(path.join(__dirname, '../학생용_프로그램/essay.js'), 'utf8');
  const line = "try{if(role==='student')window.EssayToolkit?.refreshReceiver?.();}catch{}";
  assert.equal(source.split(line).length - 1, 1);
  const anchor = "$('logout').hidden=false; $('identity').textContent=user.name;\n  " + line + '\n';
  const at = source.indexOf(anchor);
  assert.ok(at > 0, 'new line must directly follow the logout/identity line');
  const startAt = source.indexOf('async function start(');
  const endAt = source.indexOf("$('workspace').hidden=false; await refresh();");
  assert.ok(startAt > 0 && startAt < at && at < endAt);
});
