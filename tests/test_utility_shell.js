'use strict';
// X1: shared utility-screen shell, setClassId event, and helpers in essay.js.
// Functions are cut out of essay.js and run in a VM with a tiny fake DOM.
// Synthetic values only; no browser or network.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '..', '학생용_프로그램', 'essay.js'), 'utf8');

function cutFunction(name) {
  const start = source.search(new RegExp('^(async )?function ' + name + '\\(', 'm'));
  assert.ok(start >= 0, name + ' exists in essay.js');
  let i = source.indexOf('{', source.indexOf(')', start));
  let depth = 0;
  for (; i < source.length; i++) {
    if (source[i] === '{') depth++;
    else if (source[i] === '}' && --depth === 0) return source.slice(start, i + 1);
  }
  throw new Error('unterminated ' + name);
}
function cutLine(prefix) {
  const m = source.match(new RegExp('^' + prefix + '.*$', 'm'));
  assert.ok(m, prefix + ' exists in essay.js');
  return m[0];
}

class Node {
  constructor(tag) { this.tagName = tag.toUpperCase(); this.children = []; this.className = ''; this.value = ''; this.onchange = null; this._text = ''; }
  set textContent(v) { this._text = String(v); this.children = []; }
  get textContent() { return this._text + this.children.map(c => c.textContent).join(''); }
  append(...nodes) { nodes.forEach(n => this.children.push(n)); }
  replaceChildren(...nodes) { this.children = nodes; }
  descendants() { return this.children.flatMap(c => [c, ...c.descendants()]); }
  hasClass(c) { return this.className.split(/\s+/).includes(c); }
  matches(part) {
    const [tag, ...cls] = part.split('.');
    return (!tag || this.tagName === tag.toUpperCase()) && cls.every(c => this.hasClass(c));
  }
  // Descendant selector such as "div.workspace-toolbar select" (self not included).
  find(sel) {
    let pool = [this];
    for (const part of sel.trim().split(/\s+/)) {
      const next = new Set();
      pool.forEach(n => n.descendants().forEach(d => { if (d.matches(part)) next.add(d); }));
      pool = [...next];
    }
    return pool[0] || null;
  }
}

function makeEnv({ role = 'teacher', classId = 'c1' } = {}) {
  const workspace = new Node('div');
  const events = [];
  const doc = {
    createElement: tag => new Node(tag),
    querySelector: sel => workspace.find(sel),
    listeners: [],
    addEventListener(type, fn) { this.listeners.push({ type, fn }); },
    removeEventListener(type, fn) { this.listeners = this.listeners.filter(l => !(l.type === type && l.fn === fn)); },
    dispatchEvent(e) { events.push(e); this.listeners.filter(l => l.type === e.type).forEach(l => l.fn(e)); return true; },
  };
  const calls = { render: 0, errors: [] };
  const ctx = {
    document: doc, role, classId,
    classes: [{ id: 'c1', name: '1반' }, { id: 'c2', name: '2반' }],
    navContext: { group: '', label: '' },
    beforeNavigate: async () => {},
    showError: e => calls.errors.push(e),
    render: async () => { calls.render++; },
    $: id => (id === 'workspace' ? workspace : null),
    CustomEvent: class { constructor(type, init) { this.type = type; this.detail = init && init.detail; } },
    Object, Array,
  };
  vm.createContext(ctx);
  const code = [
    'el', 'add', 'option', 'card', 'setNavContext', 'setClassId', 'buildPageContext',
    'buildWorkspaceToolbar', 'mountUtilityShell', 'watchClassChange', 'section', 'labelled', 'helpNote', 'statusText',
  ].map(cutFunction).join('\n') + '\n' +
    cutLine('const statusNames=') + '\n' + cutLine('const extraStatusNames=') + '\n' + cutLine('const CLASS_CHANGE_EVENT=') + '\n' +
    'this.setClassId=setClassId;this.getClassId=()=>classId;this.mountUtilityShell=mountUtilityShell;this.watchClassChange=watchClassChange;' +
    'this.helpNote=helpNote;this.statusText=statusText;this.section=section;this.labelled=labelled;';
  vm.runInContext(code, ctx);
  return { ctx, workspace, events, calls, doc };
}

test('setClassId: one event only when the value changes', () => {
  const { ctx, events } = makeEnv();
  ctx.setClassId('c2');
  assert.equal(events.length, 1);
  assert.equal(events[0].type, 'thinkgrow:classchange');
  assert.equal(events[0].detail.classId, 'c2');
  ctx.setClassId('c2');
  assert.equal(events.length, 1);
});

test('setClassId: silent never emits but still sets the value', () => {
  const { ctx, events } = makeEnv();
  ctx.setClassId('c2', { silent: true });
  assert.equal(events.length, 0);
  assert.equal(ctx.getClassId(), 'c2');
});

test('setClassId: skips quietly without CustomEvent', () => {
  const { ctx, events } = makeEnv();
  ctx.CustomEvent = undefined;
  ctx.setClassId('c2');
  assert.equal(events.length, 0);
  assert.equal(ctx.getClassId(), 'c2');
});

test('mountUtilityShell: teacher gets toolbar, class select and view', () => {
  const { ctx, workspace } = makeEnv();
  const content = ctx.mountUtilityShell('학급 운영', '학급 포인트', { className: 'points' });
  assert.ok(workspace.find('div.workspace-toolbar'));
  assert.ok(workspace.find('div.workspace-toolbar div.page-context'));
  const select = workspace.find('label.class-picker select');
  assert.ok(select);
  assert.equal(select.value, 'c1');
  assert.equal(select.children.length, 3);
  assert.ok(content.hasClass('utility-view') && content.hasClass('points'));
  assert.ok(workspace.children.includes(content));
});

test('mountUtilityShell: classPicker:false and student have no select', () => {
  let env = makeEnv();
  env.ctx.mountUtilityShell('설정', '화면 설정', { classPicker: false });
  assert.equal(env.workspace.find('select'), null);
  assert.ok(env.workspace.find('div.page-context'));
  env = makeEnv({ role: 'student' });
  const content = env.ctx.mountUtilityShell('내 수업', '그림 비밀번호');
  assert.equal(env.workspace.find('select'), null);
  assert.ok(env.workspace.find('div.page-context'));
  assert.ok(content.hasClass('utility-view'));
});

test('mountUtilityShell: missing workspace returns null', () => {
  const { ctx } = makeEnv();
  ctx.$ = () => null;
  assert.equal(ctx.mountUtilityShell('a', 'b'), null);
});

test('utility screen: changing class emits the event and does not render()', async () => {
  const { ctx, workspace, events, calls } = makeEnv();
  ctx.mountUtilityShell('학급 운영', '학급 포인트');
  const select = workspace.find('label.class-picker select');
  select.value = 'c2';
  await select.onchange();
  assert.equal(calls.render, 0);
  assert.equal(events.length, 1);
  assert.equal(events[0].detail.classId, 'c2');
});

test('utility screen: a failing beforeNavigate restores the select and reports', async () => {
  const { ctx, workspace, events, calls } = makeEnv();
  ctx.mountUtilityShell('학급 운영', '학급 포인트');
  ctx.beforeNavigate = async () => { throw new Error('unsaved'); };
  const select = workspace.find('label.class-picker select');
  select.value = 'c2';
  await select.onchange();
  assert.equal(select.value, 'c1');
  assert.equal(events.length, 0);
  assert.equal(calls.errors.length, 1);
});

test('helpNote: details only when long text exists', () => {
  const { ctx } = makeEnv();
  const parent = new Node('div');
  const a = ctx.helpNote(parent, '짧은 안내');
  assert.equal(a.find('details'), null);
  assert.equal(a.find('p').textContent, '짧은 안내');
  const b = ctx.helpNote(parent, '짧은 안내', '긴 설명');
  assert.equal(b.find('details summary').textContent, '자세히');
  const c = ctx.helpNote(parent, '짧은 안내', ['하나', '둘']);
  assert.equal(c.find('details').children.filter(n => n.tagName === 'P').length, 2);
  assert.ok(a.hasClass('utility-help'));
});

test('labelled and section shapes', () => {
  const { ctx } = makeEnv();
  const input = new Node('input');
  const label = ctx.labelled('이름', input);
  assert.equal(label.tagName, 'LABEL');
  assert.ok(label.hasClass('utility-field'));
  assert.equal(label.children[0].textContent, '이름');
  assert.equal(label.children[1], input);
  const parent = new Node('div');
  const box = ctx.section(parent, '제목', '설명');
  assert.ok(box.find('p.utility-help'));
  assert.equal(ctx.section(parent, '제목').find('p.utility-help'), null);
});

test('statusText: known, unknown and empty values', () => {
  const { ctx } = makeEnv();
  assert.equal(ctx.statusText('completed'), '완료');
  assert.equal(ctx.statusText('running'), '진행 중');
  assert.equal(ctx.statusText('stale'), '중단됨');
  assert.equal(ctx.statusText('graded'), '채점 완료');
  assert.equal(ctx.statusText('something_new'), '알 수 없음');
  assert.equal(ctx.statusText('toString'), '알 수 없음');
  assert.equal(ctx.statusText(''), '미시작');
  assert.equal(ctx.statusText(undefined), '미시작');
});

test('all classId writers go through setClassId', () => {
  const writers = source.split('\n').filter(l => /(^|[^.\w$])classId\s*=[^=]/.test(l));
  assert.equal(writers.length, 2, writers.join('\n'));
  assert.ok(writers.some(l => l.includes('let user')));
  assert.ok(writers.some(l => l.trim() === 'classId=next;'));
});

const tick = () => new Promise(resolve => setTimeout(resolve, 0));

test('watchClassChange: calls fn once with the new class while connected', async () => {
  const { ctx, doc } = makeEnv();
  const content = { isConnected: true };
  const seen = [];
  ctx.watchClassChange(content, id => seen.push(id));
  ctx.setClassId('c2');
  await tick();
  assert.deepEqual(seen, ['c2']);
  assert.equal(doc.listeners.length, 1);
});

test('watchClassChange: a detached screen is not redrawn and the listener is removed', async () => {
  const { ctx, doc } = makeEnv();
  const content = { isConnected: false };
  const seen = [];
  ctx.watchClassChange(content, id => seen.push(id));
  assert.equal(doc.listeners.length, 1);
  ctx.setClassId('c2');
  await tick();
  assert.deepEqual(seen, []);
  assert.equal(doc.listeners.length, 0);
});

test('watchClassChange: the returned function removes the listener', async () => {
  const { ctx, doc } = makeEnv();
  const content = { isConnected: true };
  const seen = [];
  const stop = ctx.watchClassChange(content, id => seen.push(id));
  stop();
  assert.equal(doc.listeners.length, 0);
  ctx.setClassId('c2');
  await tick();
  assert.deepEqual(seen, []);
});

test('watchClassChange: a failing fn is reported through showError', async () => {
  const { ctx, calls } = makeEnv();
  ctx.watchClassChange({ isConnected: true }, () => { throw new Error('boom'); });
  ctx.setClassId('c2');
  await tick();
  assert.equal(calls.errors.length, 1);
});
