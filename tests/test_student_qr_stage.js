'use strict';
// QRBTN: the header "학생 QR" button and the classroom full-screen QR view (cloud-learning-ui.js).
// Controlled VM test with a tiny fake DOM and synthetic data; no account, network or real QR library.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(root, 'cloud/site/cloud-learning-ui.js'), 'utf8').replace(/\r\n/g, '\n');
const START = '  // Student QR button in the header and the classroom full-screen view (QRBTN).';
const END = '  const baseClassView = classView;';
const a = source.indexOf(START), b = source.indexOf(END);
assert.ok(a > 0 && b > a, 'QRBTN block found');
const block = source.slice(a, b);

class Node {
  constructor(tag, doc) {
    this.tag = tag; this.doc = doc; this.children = []; this.attrs = {}; this.dataset = {}; this.parent = null;
    this.textContent = ''; this.hidden = false; this.disabled = false; this.value = ''; this.className = ''; this.inert = false;
    this.listeners = {};
  }
  append(...items) { items.forEach(i => { if (i instanceof Node) { i.parent = this; this.children.push(i); } }); }
  replaceChildren(...items) { this.children = []; this.append(...items); }
  remove() { if (this.parent) this.parent.children = this.parent.children.filter(c => c !== this); this.parent = null; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }
  focus() { this.doc.activeElement = this; }
  click(target = this) { (this.listeners.click || []).forEach(fn => fn({ target })); if (this.onclick) this.onclick({ target }); }
  all() { return this.children.flatMap(c => [c, ...c.all()]); }
  find(pred) { return this.all().find(pred); }
  text() { return [this.textContent, ...this.children.map(c => c.text())].join(' '); }
  get classList() {
    const node = this;
    return { contains: n => node.className.split(' ').includes(n) };
  }
}

function harness({ classes = [{ id: 'c1', name: '3반' }], statuses = {}, statusFails = false, pageUrl = 'https://school.example/essay.html', qr = true, role = 'teacher' } = {}) {
  const calls = [], renders = [], notices = [], qrDraws = [], docListeners = {}, winListeners = {};
  const doc = { activeElement: null };
  const workspace = new Node('div', doc), header = new Node('header', doc), footer = new Node('footer', doc), btn = new Node('button', doc);
  btn.hidden = true;
  const bodyClasses = new Set();
  Object.assign(doc, {
    body: Object.defineProperty(new Node('body', doc), 'classList', { value: { add: n => bodyClasses.add(n), remove: n => bodyClasses.delete(n), contains: n => bodyClasses.has(n) } }),
    getElementById: id => (id === 'workspace' ? workspace : id === 'student-qr' ? btn : null),
    querySelector: sel => (sel === 'header.app-header' ? header : sel === 'footer' ? footer : null),
    addEventListener: (t, fn) => { (docListeners[t] ||= []).push(fn); },
    removeEventListener: (t, fn) => { docListeners[t] = (docListeners[t] || []).filter(f => f !== fn); },
    createElement: tag => new Node(tag, doc),
  });
  let urlResult = pageUrl;
  const context = vm.createContext({
    console, Math, Promise, Array, Object, String, URL, Error, JSON,
    document: doc, innerWidth: 1920, innerHeight: 1080,
    window: { addEventListener: (t, fn) => { (winListeners[t] ||= []).push(fn); }, removeEventListener: (t, fn) => { winListeners[t] = (winListeners[t] || []).filter(f => f !== fn); }, print() { calls.push({ print: true }); }, getSelection: () => ({ removeAllRanges() {}, addRange() {} }) },
    navigator: { clipboard: { writeText: async () => { calls.push({ copied: true }); } } },
    role, classes, classId: classes[0]?.id || '',
    el: (tag, text, props) => { const n = new Node(tag, doc); if (text !== undefined && text !== null) n.textContent = text; Object.assign(n, props || {}); return n; },
    button: (label, action, secondary) => { const n = new Node('button', doc); n.textContent = label; n.action = action; return n; },
    notice: (m, e) => notices.push([m, !!e]),
    showError: e => { calls.push({ error: e.message }); },
    render: async v => { renders.push(v); },
    setClassId: id => { context.classId = id; },
    studentLoginPageUrl: async () => { if (!urlResult) throw new Error('학생 입장 주소가 없습니다.'); return new URL(urlResult); },
    api: async (route, data) => {
      calls.push({ route, data });
      if (route === 'class-signin-link' && data.op === 'status') {
        if (statusFails) throw new Error('boom');
        return statuses[data.class_id] || { active: false };
      }
      throw new Error('unexpected api ' + route);
    },
    refresh: async () => {}, showLoginView: () => {},
  });
  if (qr) context.QRCode = Object.assign(function (holder, opts) { qrDraws.push(opts); holder.append(new Node('canvas', doc)); }, { CorrectLevel: { M: 'M' } });
  vm.runInContext(block + '\nthis.api2={initStudentQrButton,openStudentQr};', context);
  const stage = () => doc.body.children.find(c => c.classList.contains('student-qr-stage'));
  const key = (k, extra = {}) => { const e = { key: k, prevented: false, preventDefault() { this.prevented = true; }, ...extra }; (docListeners.keydown || []).forEach(fn => fn(e)); return e; };
  return { context, calls, renders, notices, qrDraws, doc, btn, workspace, header, footer, stage, key, bodyClasses, winListeners, setUrl: v => { urlResult = v; } };
}

test('the button shows only when the student login address can be made, and binds once', async () => {
  const ok = harness();
  await ok.context.api2.initStudentQrButton(); await ok.context.api2.initStudentQrButton();
  assert.equal(ok.btn.hidden, false);
  assert.equal(ok.btn.listeners.click.length, 1, 'dataset.bound blocks double binding');
  const bad = harness({ pageUrl: '' });
  await bad.context.api2.initStudentQrButton();
  assert.equal(bad.btn.hidden, true);
  assert.deepEqual(bad.calls.filter(c => c.error), [], 'no error is shown');
  const student = harness({ role: 'student' });
  await student.context.api2.initStudentQrButton();
  assert.equal(student.btn.hidden, true);
});

test('the view opens on the student login tab; the link tab needs an active class link', async () => {
  const off = harness({ statuses: { c1: { active: false } } });
  await off.context.api2.openStudentQr(off.btn);
  const stage = off.stage();
  assert.equal(stage.getAttribute('role'), 'dialog');
  assert.equal(stage.getAttribute('aria-modal'), 'true');
  const tabs = stage.all().filter(n => n.getAttribute('role') === 'tab');
  assert.deepEqual(tabs.map(t => t.textContent), ['학생 로그인', '반 로그인 링크']);
  assert.equal(tabs[0].getAttribute('aria-selected'), 'true');
  assert.equal(tabs[1].hidden, true, 'no link tab while the link is off');
  assert.equal(off.qrDraws.at(-1).text, 'https://school.example/essay.html');
  assert.equal(off.qrDraws.at(-1).correctLevel, 'M');
  assert.equal(off.qrDraws.at(-1).width, Math.floor(Math.min(1080 * 0.6, 1920 * 0.8)));
  const on = harness({ statuses: { c1: { active: true, token: 'TOKEN-ABC' } } });
  await on.context.api2.openStudentQr(on.btn);
  const onTabs = on.stage().all().filter(n => n.getAttribute('role') === 'tab');
  assert.equal(onTabs[1].hidden, false);
  assert.equal(onTabs[0].getAttribute('aria-selected'), 'true');
});

test('the link tab hides the address text, shows the warning, and the QR holds the class token', async () => {
  const h = harness({ statuses: { c1: { active: true, token: 'TOKEN-ABC' } } });
  await h.context.api2.openStudentQr(h.btn);
  const stage = h.stage();
  const tab = stage.all().filter(n => n.getAttribute('role') === 'tab')[1];
  tab.click();
  const text = stage.text();
  assert.ok(!text.includes('TOKEN-ABC'), 'token never appears as text');
  assert.ok(!text.includes('school.example'), 'address text is hidden on the link tab');
  assert.ok(text.includes('이 QR을 교실 기기로 찍어 주세요.'));
  const warning = stage.find(n => n.className === 'student-qr-warning');
  assert.equal(warning.hidden, false);
  assert.equal(warning.textContent, '이 QR을 찍은 기기는 우리 반을 기억합니다. 교실 기기에서만 찍게 해 주세요.');
  assert.match(h.qrDraws.at(-1).text, /#class=TOKEN-ABC$/);
  const copy = stage.find(n => n.textContent === '주소 복사');
  assert.equal(copy.hidden, true, 'copy is only for the student login tab');
  stage.all().filter(n => n.getAttribute('role') === 'tab')[0].click();
  assert.equal(warning.hidden, true);
  assert.equal(copy.hidden, false);
  assert.ok(stage.text().includes('school.example/essay.html'));
  assert.ok(!stage.text().includes('https://'));
  const encoded = harness({ pageUrl: 'https://school.example/%ED%95%99%EC%83%9D/essay.html' });
  await encoded.context.api2.openStudentQr(encoded.btn);
  assert.ok(encoded.stage().text().includes('school.example/학생/essay.html'), 'the shown address is readable');
  assert.equal(encoded.qrDraws.at(-1).text, 'https://school.example/%ED%95%99%EC%83%9D/essay.html', 'the QR keeps the encoded address');
});

test('the view never issues or stops a link and never asks for students', async () => {
  const h = harness({ classes: [{ id: 'c1', name: '3반' }, { id: 'c2', name: '5반' }], statuses: { c1: { active: true, token: 'T1' }, c2: { active: false } } });
  await h.context.api2.openStudentQr(h.btn);
  const stage = h.stage();
  const picker = stage.find(n => n.tag === 'select');
  assert.equal(picker.hidden, false);
  picker.value = 'c2'; picker.onchange();
  await new Promise(r => setImmediate(r));
  stage.find(n => n.textContent === '주소 복사').click();
  await new Promise(r => setImmediate(r));
  const routes = h.calls.filter(c => c.route);
  assert.ok(routes.length >= 2);
  for (const c of routes) { assert.equal(c.route, 'class-signin-link'); assert.equal(c.data.op, 'status'); }
  const viewSource = block.slice(block.indexOf('async function openStudentQr'));
  assert.ok(!/op\s*:\s*'(issue|stop)'/.test(viewSource), 'no issue/stop call in the view code');
  assert.ok(!/api\('students|student_id|access_code|접속 코드/.test(viewSource), 'no student data in the view code');
  assert.deepEqual(h.calls.filter(c => c.copied).length, 1);
});

test('Esc closes the view, un-inerts the page and returns focus to the button', async () => {
  const h = harness();
  h.btn.hidden = false;
  await h.context.api2.openStudentQr(h.btn);
  assert.equal(h.workspace.inert, true); assert.equal(h.header.inert, true); assert.equal(h.footer.inert, true);
  const close = h.stage().find(n => n.getAttribute('aria-label') === '닫기');
  assert.equal(h.doc.activeElement, close, 'focus starts on the close button');
  const e = h.key('Escape');
  assert.equal(e.prevented, true);
  assert.equal(h.stage(), undefined);
  assert.equal(h.workspace.inert, false); assert.equal(h.header.inert, false);
  assert.equal(h.doc.activeElement, h.btn);
  assert.equal(h.winListeners.resize.length, 0, 'resize listener removed');
});

test('outside click and the close button close; clicks on the white box do not', async () => {
  const h = harness();
  h.btn.hidden = false;
  await h.context.api2.openStudentQr(h.btn);
  const stage = h.stage(), box = stage.find(n => n.className === 'student-qr-box');
  stage.click(box);
  assert.ok(h.stage(), 'box click keeps it open');
  stage.click(stage.find(n => n.className === 'student-qr-body'));
  assert.equal(h.stage(), undefined);
  await h.context.api2.openStudentQr(h.btn);
  h.stage().find(n => n.getAttribute('aria-label') === '닫기').click();
  assert.equal(h.stage(), undefined);
  assert.equal(h.doc.activeElement, h.btn);
});

test('Tab stays inside the view', async () => {
  const h = harness();
  await h.context.api2.openStudentQr(h.btn);
  const stage = h.stage();
  const last = stage.find(n => n.textContent === '학생 명단·로그인으로');
  last.focus();
  const e = h.key('Tab');
  assert.equal(e.prevented, true);
  assert.equal(h.doc.activeElement, stage.find(n => n.getAttribute('aria-label') === '닫기'));
  const back = h.key('Tab', { shiftKey: true });
  assert.equal(back.prevented, true);
  assert.equal(h.doc.activeElement, last);
});

test('print adds the print class; the list button closes and opens 학생 명단·로그인', async () => {
  const h = harness();
  await h.context.api2.openStudentQr(h.btn);
  const stage = h.stage();
  stage.find(n => n.textContent === '인쇄').click();
  assert.ok(h.bodyClasses.has('print-student-qr'));
  assert.ok(h.calls.some(c => c.print));
  stage.find(n => n.textContent === '학생 명단·로그인으로').click();
  assert.equal(h.stage(), undefined);
  assert.deepEqual(h.renders, ['classes']);
});

test('without the QR library the view shows the existing error text and a login link', async () => {
  const h = harness({ qr: false });
  await h.context.api2.openStudentQr(h.btn);
  const text = h.stage().text();
  assert.ok(text.includes('QR 표시 기능을 불러오지 못했습니다.'));
  assert.ok(h.stage().find(n => n.tag === 'a' && n.textContent === '학생 로그인 화면 열기'));
});

test('the signin section gets a "칠판에 띄우기" button and the stage is closed by refresh wrappers staying safe', () => {
  assert.match(source, /button\('칠판에 띄우기'/);
  assert.match(source, /await studentSigninTools\(box,top\)/);
});
