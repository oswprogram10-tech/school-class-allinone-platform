// Student page start-up: the assignment list is asked for together with the session check
// (plan 3-a-6b). Runs the real essay.js and the scripts loaded after it with a scripted fetch;
// synthetic data only, no browser or network.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

class Element {
  constructor(tag) { this.tagName=tag.toUpperCase();this.children=[];this.value='';this.textContent='';this.disabled=false;this.dataset={};this.style={}; }
  append(...nodes) { nodes.forEach(n=>{if(n&&typeof n==='object')n.parentElement=this;this.children.push(n);}); }
  prepend(...nodes) { nodes.slice().reverse().forEach(n=>{if(n&&typeof n==='object')n.parentElement=this;this.children.unshift(n);}); }
  replaceChildren(...nodes) {this.children=[];this.append(...nodes);}
  remove() {if(this.parentElement)this.parentElement.children=this.parentElement.children.filter(n=>n!==this);}
  dispatchEvent(evt) { if(evt&&evt.type==='input'&&typeof this.oninput==='function') this.oninput(evt); }
  addEventListener(type, fn) { (this.listeners = this.listeners || {})[type] = fn; }
  setAttribute(k, v) { this[k] = v; }
  getAttribute(k) { return this[k]; }
  querySelector(sel) {
    const match = sel.toUpperCase();
    const search = (node) => {
      for (const child of node.children) {
        if (child instanceof Element) {
          if (child.tagName === match || (sel === 'button:not([type]),button[type="submit"]' && child.tagName === 'BUTTON' && (!child.type || child.type === 'submit')) || (sel.startsWith('.') && (child.className || '').split(' ').includes(sel.slice(1)))) return child;
          const res = search(child);
          if (res) return res;
        }
      }
      return null;
    };
    return search(this);
  }
  querySelectorAll(sel) {
    const match = sel.toUpperCase();
    const results = [];
    const search = (node) => {
      for (const child of node.children) {
        if (child instanceof Element) {
          if (child.tagName === match || (sel.startsWith('.') && (child.className || '').split(' ').includes(sel.slice(1)))) results.push(child);
          search(child);
        }
      }
    };
    search(this);
    return results;
  }
}

const FILES = ['essay.js','essay-dashboard.js','essay-weekly-calendar.js','essay-problem.js','essay-ai-authoring.js','essay-student-answer.js','essay-student-home.js'];
const settle = async () => { for (let i = 0; i < 60; i++) await new Promise(resolve => setImmediate(resolve)); };
const deferred = () => { let resolve; const promise = new Promise(r => { resolve = r; }); return { promise, resolve }; };
const reply = (status, body) => ({ ok: status >= 200 && status < 300, status, json: async () => body });

// routes[name] is a function (call number, from 1) returning a reply or a promise of one.
function page(role, routes) {
  const elements = {};
  ['notice','workspace','auth','identity','logout','login-form','register-form','recovery-form'].forEach(id => {
    elements[id] = new Element('div');
    elements[id].append(new Element('button'));
  });
  const requests = [], counts = {};
  const context = vm.createContext({
    console, document: { body: { dataset: { role } }, getElementById: id => elements[id], createElement: tag => new Element(tag), createElementNS: (ns, tag) => new Element(tag), createTextNode: text => { const e = new Element('span'); e.textContent = text; return e; } },
    window: { addEventListener() {}, removeEventListener() {} }, location: { reload() {}, search: '' }, navigator: { onLine: true }, confirm: () => true,
    appConfirm: async () => true, appAlert() {}, appPrompt: async (_m, o) => o?.value ?? '', crypto: { randomUUID: require('node:crypto').randomUUID },
    setTimeout: () => 1, clearTimeout() {}, setInterval: () => 1, clearInterval() {},
    fetch: async (url) => {
      const name = String(url).split('/api/essay/')[1].split('?')[0];
      requests.push(name); counts[name] = (counts[name] || 0) + 1;
      const route = routes[name];
      return route ? route(counts[name]) : reply(200, []);
    }
  });
  const load = () => { for (const file of FILES) vm.runInContext(fs.readFileSync(path.join(__dirname, '..', '학생용_프로그램', file), 'utf8'), context); };
  const count = name => requests.filter(r => r === name).length;
  const list = () => JSON.parse(JSON.stringify(vm.runInContext('assignments', context)));
  return { context, elements, requests, count, list, load };
}
const rows = id => [{ id, title: '과제 ' + id }];
const student = { id: 's1', role: 'student', name: '합성 학생' };

async function noUnhandled(run) {
  const seen = [];
  const handler = reason => seen.push(reason);
  process.on('unhandledRejection', handler);
  try { await run(); await settle(); } finally { process.off('unhandledRejection', handler); }
  assert.deepEqual(seen, [], 'no unhandled rejection');
}

test('student with a session: assignments is asked before the session answers, once, and its answer is shown', async () => {
  const session = deferred();
  const p = page('student', { session: () => session.promise, assignments: () => reply(200, rows('early')) });
  await noUnhandled(async () => {
    p.load(); await settle();
    assert.equal(p.count('session'), 1);
    assert.equal(p.count('assignments'), 1, 'asked while the session is still pending');
    session.resolve(reply(200, student)); await settle();
    assert.equal(p.count('assignments'), 1, 'asked exactly once in total');
    assert.deepEqual(p.list(), rows('early'));
    assert.equal(p.elements.workspace.hidden, false);
  });
});

test('student with a session: a wrapped refresh (as cloud-learning-ui does) still uses the early answer once', async () => {
  const session = deferred();
  const p = page('student', { session: () => session.promise, assignments: () => reply(200, rows('early')) });
  p.load(); await settle();
  vm.runInContext('{const base=refresh; refresh=async function(){return base.apply(this,arguments);};}', p.context);
  session.resolve(reply(200, student)); await settle();
  assert.equal(p.count('assignments'), 1);
  assert.deepEqual(p.list(), rows('early'));
});

test('student, session 401: login screen stays, no unhandled rejection, form login asks again and uses the new answer', async () => {
  const p = page('student', {
    session: () => reply(401, { error: 'login' }),
    assignments: n => n === 1 ? reply(401, { error: 'login' }) : reply(200, rows('after-login'))
  });
  await noUnhandled(async () => {
    p.load(); await settle();
    assert.equal(p.count('assignments'), 1);
    assert.equal(p.elements.auth.hidden, false, 'login view shown');
    assert.notEqual(p.elements.workspace.hidden, false, 'workspace not shown');
    await vm.runInContext('acceptLogin(' + JSON.stringify(student) + ',null)', p.context);
    assert.equal(p.count('assignments'), 2, 'asked anew after the form login');
    assert.deepEqual(p.list(), rows('after-login'));
  });
});

test('student page with a teacher session: logout is called and a later student login does not use the early answer', async () => {
  const p = page('student', {
    session: () => reply(200, { id: 't1', role: 'teacher', name: '합성 교사' }),
    assignments: n => reply(200, rows(n === 1 ? 'early-teacher-page' : 'student-login'))
  });
  await noUnhandled(async () => {
    p.load(); await settle();
    assert.equal(p.count('logout'), 1);
    assert.equal(p.count('assignments'), 1);
    await vm.runInContext('acceptLogin(' + JSON.stringify(student) + ',null)', p.context);
    assert.equal(p.count('assignments'), 2);
    assert.deepEqual(p.list(), rows('student-login'));
  });
});

test('student: only the early assignments request fails (500) while the session works: refresh asks again', async () => {
  const p = page('student', {
    session: () => reply(200, student),
    assignments: n => n === 1 ? reply(500, { error: 'boom' }) : reply(200, rows('second'))
  });
  await noUnhandled(async () => {
    p.load(); await settle();
    assert.equal(p.count('assignments'), 2);
    assert.deepEqual(p.list(), rows('second'));
    assert.equal(p.elements.workspace.hidden, false);
  });
});

test('student: a refresh after start-up always asks anew', async () => {
  const p = page('student', {
    session: () => reply(200, student),
    assignments: n => reply(200, rows('n' + n))
  });
  p.load(); await settle();
  assert.equal(p.count('assignments'), 1);
  await vm.runInContext('refresh()', p.context);
  assert.equal(p.count('assignments'), 2);
  assert.deepEqual(p.list(), rows('n2'));
  await vm.runInContext('refresh()', p.context);
  assert.equal(p.count('assignments'), 3);
  assert.deepEqual(p.list(), rows('n3'));
});

test('teacher page: assignments is not asked before the session answers', async () => {
  const session = deferred();
  const p = page('teacher', { session: () => session.promise });
  p.load(); await settle();
  assert.equal(p.count('session'), 1);
  assert.equal(p.count('assignments'), 0);
  session.resolve(reply(401, { error: 'login' })); await settle();
});

test('student, session 401 although the early assignments call succeeded: a later form login does not use that early answer', async () => {
  const p = page('student', {
    session: () => reply(401, { error: 'login' }),
    assignments: n => reply(200, rows(n === 1 ? 'stale-early' : 'after-login'))
  });
  await noUnhandled(async () => {
    p.load(); await settle();
    await vm.runInContext('acceptLogin(' + JSON.stringify(student) + ',null)', p.context);
    assert.equal(p.count('assignments'), 2);
    assert.deepEqual(p.list(), rows('after-login'));
  });
});

test('student: the early answer is taken once even if refresh runs twice during start-up', async () => {
  const session = deferred();
  const p = page('student', { session: () => session.promise, assignments: n => reply(200, rows(n === 1 ? 'early' : 'fresh')) });
  p.load(); await settle();
  vm.runInContext('{const base=refresh; refresh=async function(){await base.apply(this,arguments); return base.apply(this,arguments);};}', p.context);
  session.resolve(reply(200, student)); await settle();
  assert.equal(p.count('assignments'), 2, 'early answer once, then one fresh request');
  assert.deepEqual(p.list(), rows('fresh'));
});

test('student: a form login while the page-load session check is still pending does not use the earlier list', async () => {
  const session = deferred();
  const p = page('student', { session: () => session.promise, assignments: n => reply(200, rows(n === 1 ? 'previous-cookie' : 'new-login')) });
  await noUnhandled(async () => {
    p.load(); await settle();
    assert.equal(p.count('assignments'), 1);
    await vm.runInContext('acceptLogin(' + JSON.stringify({ id: 's2', role: 'student', name: '합성 학생 2' }) + ',null)', p.context);
    assert.equal(p.count('assignments'), 2, 'asked anew for the account that just logged in');
    assert.deepEqual(p.list(), rows('new-login'));
    session.resolve(reply(401, { error: 'login' }));
  });
});

test('student: the early assignments request answers 401 after the session succeeded: handled once, not asked twice', async () => {
  const early = deferred(), offlineKey = deferred();
  const p = page('student', {
    session: () => reply(200, student),
    assignments: n => n === 1 ? early.promise : reply(200, rows('second')),
    'offline-key': () => offlineKey.promise
  });
  await noUnhandled(async () => {
    p.load(); await settle();
    early.resolve(reply(401, { error: '다시 로그인해 주세요.' })); await settle();
    assert.equal(p.count('assignments'), 1, 'the single 401 is final, as with the one request before');
    assert.equal(p.elements.auth.hidden, false, 'login view shown');
    assert.equal(vm.runInContext('resumeSession', p.context), true);
  });
});
