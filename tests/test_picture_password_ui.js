'use strict';
// Controlled DOM/VM checks for the optional picture-password UI and the QR
// lesson-entry credential fields. No browser, camera, upload, network, Firebase,
// real account, device, deployment or production validation is performed.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');

class Element {
  constructor(tag) {
    this.tagName = tag.toLowerCase(); this.children = []; this.dataset = {}; this._text = '';
    this._value = ''; this.disabled = false; this.hidden = false; this.maxLength = 0;
    this.style = {};
    const classes = new Set();
    this.classList = { add: v => classes.add(v), remove: v => classes.delete(v), contains: v => classes.has(v), toggle: (v, on) => on ? classes.add(v) : classes.delete(v) };
  }
  set textContent(value) { this._text = String(value ?? ''); this.children = []; }
  get textContent() { return this._text + this.children.map(child => child.textContent).join(''); }
  set value(value) { this._value = String(value ?? ''); }
  get value() { return this._value; }
  set innerHTML(_) { throw new Error('Unsafe HTML write'); }
  get innerHTML() { throw new Error('Unexpected HTML read'); }
  append(...values) {
    for (let child of values) {
      if (!(child instanceof Element)) { const text = new Element('#text'); text.textContent = child; child = text; }
      child.parentElement = this; this.children.push(child);
    }
  }
  replaceChildren(...values) { this.children = []; this._text = ''; this.append(...values); }
  remove() { if (this.parentElement) this.parentElement.children = this.parentElement.children.filter(child => child !== this); }
  querySelectorAll(selector) {
    const tags = selector.split(',').map(item => item.trim().toLowerCase());
    const results = [];
    const visit = node => { for (const child of node.children) { if (tags.includes(child.tagName)) results.push(child); visit(child); } };
    visit(this); return results;
  }
  querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
  setAttribute(key, value) { this[key] = value; }
  addEventListener() {}
  removeEventListener() {}
  dispatchEvent(event) { return this['on' + event.type]?.(event); }
  click() { if (!this.disabled) return this.onclick?.(); }
  focus() {}
}

const catalog = {
  version: 1, length: 5,
  icons: [
    { id: 'apple', label: '사과', glyph: 'A' }, { id: 'sun', label: '해', glyph: 'B' },
    { id: 'moon', label: '달', glyph: 'C' }, { id: 'star', label: '별', glyph: 'D' },
  ],
};

function makeDocument(ids, elements) {
  return {
    body: { dataset: { role: 'student' }, classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } } },
    getElementById: id => { if (!elements[id]) elements[id] = new Element('div'); return elements[id]; },
    createElement: tag => new Element(tag),
    createTextNode: text => { const node = new Element('span'); node.textContent = text; return node; },
    addEventListener() {},
  };
}

function claim(ids, elements) {
  for (const id of ids) elements[id] = new Element(id.includes('picture') ? 'button' : 'div');
}

function loadEssay() {
  const elements = {}, requests = [], accepted = [];
  claim(['notice', 'auth', 'workspace', 'identity', 'logout', 'login-form',
    'picture-login', 'picture-catalog', 'picture-sequence', 'picture-enter', 'picture-reset', 'picture-login-id'], elements);
  const context = vm.createContext({
    console, document: makeDocument(null, elements), URLSearchParams,
    location: { reload() {}, search: '' },
    setTimeout(fn) { queueMicrotask(fn); return 0; }, clearTimeout() {},
    setInterval() { return 0; }, clearInterval() {},
    navigator: { onLine: true },
    confirm: () => true,
    appConfirm: async () => true,
    appAlert() {},
    appPrompt: async (_message, options) => options?.value ?? '',
    fetch: async (url, options) => {
      const body = options?.body ? JSON.parse(options.body) : null;
      requests.push({ url, body });
      if (url.includes('/picture-catalog')) return { ok: true, status: 200, json: async () => catalog };
      if (url.includes('/picture-login')) {
        if (body?.sequence?.join(',') === 'apple,sun,moon,star,apple') return { ok: true, status: 200, json: async () => ({ id: 'student_1', name: '합성 학생', role: 'student' }) };
        return { ok: false, status: 401, json: async () => ({ error: '그림 비밀번호가 일치하지 않습니다.', code: 'INVALID_CREDENTIALS' }) };
      }
      if (url.includes('/picture-password')) return { ok: true, status: 200, json: async () => ({ enabled: false, length: 0, catalog_version: 1 }) };
      return { ok: true, status: 200, json: async () => ({}) };
    },
  });
  context.window = context; context.window.addEventListener = () => {}; context.window.removeEventListener = () => {};
  const source = fs.readFileSync(path.join(root, '학생용_프로그램/essay.js'), 'utf8');
  vm.runInContext(source.slice(0, source.indexOf("$('login-form').onsubmit=")), context);
  // Same bundle neighbour as in essay-app.js: the settings screen body.
  vm.runInContext(fs.readFileSync(path.join(root, '학생용_프로그램/essay-picture-password.js'), 'utf8'), context);
  vm.runInContext('var acceptedLogin=null; async function acceptLogin(authenticated){acceptedLogin=authenticated;}', context);
  return { context, elements, requests, accepted, run: code => vm.runInContext(code, context) };
}

function all(node, tag = null) {
  const results = [];
  const visit = current => {
    for (const child of current.children) {
      if (!tag || child.tagName === tag) results.push(child);
      visit(child);
    }
  };
  visit(node); return results;
}
const tick = () => new Promise(resolve => setImmediate(resolve));

async function forAtMost(check, limit = 20) {
  for (let attempt = 0; attempt < limit; attempt += 1) {
    if (await check()) return true;
    await tick();
  }
  return false;
}

async function test(name, fn) {
  try { await fn(); console.log('ok - ' + name); }
  catch (error) { console.error('not ok - ' + name); throw error; }
}

(async () => {
  await test('picture login needs five ordered taps and keeps the numeric login form', async () => {
    const h = loadEssay();
    h.elements['picture-login-id'].value = 'student_1';
    h.run('user=null; initPictureLogin();');
    assert.equal(h.requests.some(request => request.url.includes('/picture-catalog')), false);
    h.elements['picture-login'].open = true;
    h.elements['picture-login'].dispatchEvent({ type: 'toggle' });
    assert.equal(await forAtMost(() => all(h.elements['picture-catalog'], 'button').length === 4), true);
    const grid = all(h.elements['picture-catalog'], 'button');
    for (const [index, id] of ['apple', 'sun', 'moon', 'star'].entries()) {
      assert.equal(grid[index].dataset.iconId, id);
      await grid[index].click();
    }
    assert.match(h.elements['picture-sequence'].textContent, /1개 더 골라 주세요/);
    await h.elements['picture-enter'].onclick();
    assert.equal(h.requests.filter(request => request.url.includes('/picture-login')).length, 0);
    assert.match(h.elements.notice.textContent, /5개 순서대로/);

    await grid[0].click(); // fifth tap reuses a catalog icon; the backend requires two distinct icons.
    assert.match(h.elements['picture-sequence'].textContent, /사과 → 해 → 달 → 별 → 사과/);
    await h.elements['picture-enter'].onclick();
    assert.equal(await forAtMost(() => h.run('acceptedLogin')?.id === 'student_1'), true);
    const sent = h.requests.find(request => request.url.includes('/picture-login'));
    assert.deepEqual(sent.body, { login: 'student_1', sequence: ['apple', 'sun', 'moon', 'star', 'apple'] });
    assert.equal(h.elements['picture-login-id'].value, '');
    assert.equal(h.elements['login-form'].hidden, false);
    assert.equal(h.run('user'), null); // the stub records the profile; the real acceptLogin assigns it.

    h.elements['picture-login-id'].value = 'student_1';
    for (const id of ['apple', 'sun', 'moon', 'star', 'moon']) {
      await all(h.elements['picture-catalog'], 'button').find(button => button.dataset.iconId === id).click();
    }
    await h.elements['picture-enter'].onclick();
    assert.match(h.elements.notice.textContent, /일치하지 않습니다/);
    assert.equal(h.elements['picture-enter'].disabled, false);
  });

  await test('picture settings require the current numeric code for set and disable', async () => {
    const h = loadEssay();
    h.run('window.THINK_GROW_CLOUD=true; user={id:"student_1",role:"student"};');
    const status = { enabled: false, length: 0, catalog_version: 1 };
    h.context.fetch = async (url, options) => {
      const body = options?.body ? JSON.parse(options.body) : null;
      h.requests.push({ url, body });
      if (url.includes('/picture-catalog')) return { ok: true, status: 200, json: async () => catalog };
      if (url.includes('/picture-password')) {
        if (body.action === 'status') return { ok: true, status: 200, json: async () => ({ ...status }) };
        if (body.password !== '123456') return { ok: false, status: 401, json: async () => ({ error: '현재 접속 코드를 확인해 주세요.' }) };
        if (body.action === 'set') { status.enabled = true; status.length = 5; }
        if (body.action === 'disable') { status.enabled = false; status.length = 0; }
        return { ok: true, status: 200, json: async () => ({ ...status, catalog_version: 1 }) };
      }
      return { ok: true, status: 200, json: async () => ({}) };
    };
    h.run('var mount=document.createElement("main");');
    await h.run('studentPicturePasswordView(mount);');
    await forAtMost(() => all(h.run('mount'), 'button').length >= 8);
    const box = h.run('mount');
    assert.match(box.textContent, /사용하지 않습니다/);
    assert.match(box.textContent, /사진·카메라·얼굴 인식은 사용하지 않습니다/);
    assert.match(box.textContent, /QR 입장 카드는 로그인 화면을 여는 데만/);
    const inputs = all(box, 'input');
    assert.equal(inputs.length, 1);
    assert.equal(inputs[0].maxLength, 6);
    const grid = all(box, 'button').filter(button => button.dataset.iconId);
    assert.equal(grid.length, 4);
    inputs[0].value = '123456';
    for (const id of ['apple', 'sun', 'moon', 'star', 'apple']) {
      await grid.find(button => button.dataset.iconId === id).click();
    }
    const save = all(box, 'button').find(button => button.textContent === '그림 비밀번호 설정');
    assert.ok(save);
    await save.click();
    await forAtMost(() => h.requests.some(request => request.body?.action === 'set'));
    const setRequest = h.requests.find(request => request.body?.action === 'set');
    assert.deepEqual(setRequest.body, { action: 'set', password: '123456', sequence: ['apple', 'sun', 'moon', 'star', 'apple'] });
    assert.match(box.textContent, /사용 중입니다/);
    assert.equal(inputs[0].value, '');

    inputs[0].value = '000000';
    const disable = all(box, 'button').find(button => button.textContent === '그림 비밀번호 끄기');
    await disable.click();
    await forAtMost(() => h.elements.notice.textContent.includes('현재 접속 코드'));
    assert.match(h.elements.notice.textContent, /현재 접속 코드/);
    assert.equal(status.enabled, true);

    inputs[0].value = '123456';
    await disable.click();
    await forAtMost(() => !status.enabled);
    assert.equal(status.enabled, false);
    assert.equal(inputs[0].value, '');
    assert.match(box.textContent, /사용하지 않습니다/);
  });

  await test('picture settings ignore late responses after the student leaves the screen', async () => {
    const h = loadEssay();
    h.run('window.THINK_GROW_CLOUD=true; user={id:"student_1",role:"student"};');
    const pending = [];
    h.context.fetch = (url, options) => new Promise(resolve => pending.push({ url, resolve }));
    h.run('var mount=document.createElement("main");');
    const opened = h.run('studentPicturePasswordView(mount)');
    await forAtMost(() => pending.length === 2);
    const box = h.run('mount');
    const before = box.textContent;
    assert.match(before, /설정 상태를 확인하는 중이에요/);
    await h.run('leaveCurrentView()');
    pending.find(item => item.url.includes('/picture-password')).resolve({ ok: true, status: 200, json: async () => ({ enabled: true, length: 5, catalog_version: 1 }) });
    pending.find(item => item.url.includes('/picture-catalog')).resolve({ ok: true, status: 200, json: async () => catalog });
    await opened;
    assert.equal(box.textContent, before);
    assert.equal(all(box, 'button').filter(button => button.dataset.iconId).length, 0);
  });

  await test('picture settings are exposed only in cloud navigation', async () => {
    const h = loadEssay();
    h.run('window.THINK_GROW_CLOUD=true;');
    const cloud = h.run('JSON.stringify(studentNavGroups())');
    assert.match(cloud, /"utility":"picture"/);
    h.run('window.THINK_GROW_CLOUD=false;');
    const local = h.run('JSON.stringify(studentNavGroups())');
    assert.doesNotMatch(local, /"utility":"picture"/);
  });

  await test('QR lesson entry sends the numeric credential with the one-time token', async () => {
    const elements = {};
    for (const id of ['enter', 'message', 'student-login', 'student-code']) elements[id] = new Element(id === 'enter' ? 'button' : 'div');
    elements.enter.disabled = false;
    const requests = [];
    const context = vm.createContext({
      console, URLSearchParams,
      document: makeDocument(null, elements),
      location: { hash: '#token=synthetic-token', pathname: '/학생용_프로그램/lesson-entry.html', replace(url) { this.replaced = url; } },
      history: { replaceState() {} },
      fetch: async (url, options) => {
        requests.push({ url, body: JSON.parse(options.body) });
        return { ok: true, status: 200, json: async () => ({ id: 'student_1' }) };
      },
    });
    vm.runInContext(fs.readFileSync(path.join(root, '학생용_프로그램/lesson-entry.js'), 'utf8'), context);
    elements['student-login'].value = 'student_1';
    elements['student-code'].value = '123456';
    await elements.enter.onclick();
    assert.deepEqual(requests[0].body, { token: 'synthetic-token', login: 'student_1', password: '123456' });
    assert.equal(context.location.replaced, 'essay.html');
  });

  console.log('picture password UI checks passed');
})().catch(error => { console.error(error); process.exitCode = 1; });
