'use strict';
// Z6 co-teacher screen: bundle -> actions, pre-selected bundle, status chips, the new menu entry, the
// slimmed-down 수업 운영 기록 screen, and the received-invite / owner / shared-class sections. Controlled VM
// test with a tiny fake DOM and synthetic data; nothing real is reachable.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');
const read = file => fs.readFileSync(path.join(root, file), 'utf8');
const essay = read('학생용_프로그램/essay.js');
const lanFoundation = read('학생용_프로그램/essay-foundation.js');
const cloudLearning = read('cloud/site/cloud-learning-ui.js');

class Node {
  constructor(tag) { this.tag = tag; this.children = []; this.className = ''; this.textContent = ''; this.parent = null; this.value = ''; this.name = ''; this.checked = false; this.hidden = false; }
  append(...items) { items.forEach(item => { if (item instanceof Node) item.parent = this; this.children.push(item); }); }
  replaceChildren(...items) { this.children = []; this.append(...items); }
  insertBefore(node, ref) { node.parent = this; const i = this.children.indexOf(ref); this.children.splice(i < 0 ? this.children.length : i, 0, node); }
  get parentNode() { return this.parent; }
  all() { return this.children.flatMap(child => (child instanceof Node ? [child, ...child.all()] : [])); }
  text() { return [this.textContent, ...this.children.map(child => (child instanceof Node ? child.text() : String(child)))].join(' '); }
  buttons() { return this.all().filter(n => n.tag === 'button'); }
  button(label) { return this.buttons().find(n => n.textContent === label); }
  named(name) { return this.all().find(n => n.name === name); }
}

function slice(startMarker, endMarker) {
  const a = essay.indexOf(startMarker), b = essay.indexOf(endMarker);
  assert.ok(a > 0 && b > a, `${startMarker} found`);
  return essay.slice(a, b + endMarker.length);
}

const SUBJECTS = ['국어', '수학', '사회', '과학', '영어', '도덕', '실과', '체육', '음악', '미술', '바른 생활', '슬기로운 생활', '즐거운 생활'];

function harness({ cloud = true, classes = [], grants = {}, invites = [], confirmAnswer = true, invitesError = false } = {}) {
  const calls = [], state = { notices: [], confirms: [], renders: [], refreshes: 0, classId: classes[0]?.id || '' };
  const context = vm.createContext({
    console, Date, Math, Number, String, Array, Object, JSON, Set, Error, Promise,
    document: { createTextNode: text => text },
    SUBJECT_OPTIONS: SUBJECTS,
    classes, classId: state.classId,
    isCloudMode: () => cloud,
    el: (tag, text, attrs) => { const node = new Node(tag); node.textContent = text === undefined || text === null ? '' : text; Object.assign(node, attrs || {}); return node; },
    add: (parent, ...nodes) => { parent.append(...nodes); return parent; },
    button: (label, action, secondary) => { const node = new Node('button'); node.textContent = label; node.action = action; node.secondary = !!secondary; return node; },
    field: (parent, label, name, value, type) => {
      const node = new Node(type === 'select' ? 'select' : 'input'); node.name = name; node.label = label; node.type = type || 'text'; node.value = value || '';
      if (type === 'select') node.options = [];
      parent.append(node); return node;
    },
    option: (select, value, label) => { select.options.push([value, label]); },
    foldCard: (parent, title, open) => { const box = new Node('details'); box.title = title; box.open = open; parent.append(box); return box; },
    card: (parent, title) => { const box = new Node('section'); box.title = title; if (title) box.textContent = title; parent.append(box); return box; },
    empty: (parent, message) => { parent.append(Object.assign(new Node('p'), { textContent: message })); },
    appConfirm: async message => { state.confirms.push(message); return confirmAnswer; },
    notice: (message, error) => state.notices.push([message, !!error]),
    refresh: async () => { state.refreshes += 1; },
    render: async view => { state.renders.push(view); },
    setClassId: id => { state.classId = id; context.classId = id; },
    api: async (route, data) => {
      calls.push({ route, data });
      const key = route.split('?')[0];
      if (key === 'my-class-invites') { if (invitesError) throw new Error('boom'); return JSON.parse(JSON.stringify(invites)); }
      if (key === 'class-grants') return JSON.parse(JSON.stringify(grants[decodeURIComponent(route.split('class_id=')[1])] || []));
      return { revision: 1 };
    },
  });
  vm.runInContext(slice('// z6-start', '// z6-end'), context);
  return { context, calls, state, run: code => vm.runInContext(code, context) };
}

const owned = [{ id: 'c1', name: '3반', grade: '3', owner: true, active: true, permissions: [], subjects: [] },
  { id: 'c2', name: '5반', grade: '5', owner: true, active: true, permissions: [], subjects: [] }];
const sharedRoom = { id: 'x1', name: '6학년 2반', owner: false, active: true, owner_name: '김선생', permissions: ['read', 'assign', 'grade', 'vote'], subjects: [], expires_at: '2027-02-28T00:00:00+00:00' };

test('bundles map to actions; read is always included; vote is online only', () => {
  const online = harness({ cloud: true }).context, lan = harness({ cloud: false }).context;
  assert.deepEqual(online.coteacherActions('read', [], true), ['read']);
  assert.deepEqual(online.coteacherActions('assist', [], true), ['read', 'assign', 'grade', 'vote']);
  assert.deepEqual(lan.coteacherActions('assist', [], false), ['read', 'assign', 'grade']);
  assert.deepEqual(online.coteacherActions('subject', [], true), ['read', 'assign', 'grade', 'publish', 'analyze']);
  assert.deepEqual(online.coteacherActions('custom', ['assign', 'export'], true), ['read', 'assign', 'export']);
  assert.deepEqual(online.coteacherActions('custom', [], true), ['read']);
  assert.deepEqual([...online.coteacherActionKeys(true)].includes('vote'), true);
  assert.deepEqual([...lan.coteacherActionKeys(false)].includes('vote'), false);
});

test('an existing grant pre-selects its bundle, otherwise custom', () => {
  const { context } = harness({ cloud: true });
  assert.equal(context.coteacherBundleFor(['read'], [], true), 'read');
  assert.equal(context.coteacherBundleFor(['grade', 'read', 'assign', 'vote'], [], true), 'assist');
  assert.equal(context.coteacherBundleFor(['read', 'assign', 'grade'], [], true), 'custom', 'online assist includes vote');
  assert.equal(context.coteacherBundleFor(['read', 'assign', 'grade'], [], false), 'assist');
  assert.equal(context.coteacherBundleFor(['read', 'assign', 'grade', 'publish', 'analyze'], ['과학'], true), 'subject');
  assert.equal(context.coteacherBundleFor(['read', 'assign', 'grade', 'publish', 'analyze'], [], true), 'custom', 'subject bundle needs subjects');
  assert.equal(context.coteacherBundleFor(['read', 'export'], [], true), 'custom');
  assert.equal(context.coteacherPermissionText(['read', 'export'], [], true), '열람, CSV 다운로드');
  assert.equal(context.coteacherPermissionText(['read', 'assign', 'grade'], [], false), '보조');
});

test('status chips use the card wording; revoked and expired win over the invite state', () => {
  const { context } = harness();
  const now = Date.parse('2026-11-20T00:00:00Z');
  const label = grant => context.coteacherState(grant, now).label;
  assert.equal(label({ status: 'pending' }), '초대 보냄');
  assert.equal(label({ status: 'active' }), '수락함');
  assert.equal(label({}), '수락함', 'legacy documents without status read as accepted');
  assert.equal(label({ status: 'declined' }), '거절함');
  assert.equal(label({ status: 'active', revoked: true }), '철회됨');
  assert.equal(label({ status: 'pending', revoked: true }), '철회됨');
  assert.equal(label({ status: 'active', expires_at: '2026-11-19T00:00:00Z' }), '만료됨');
  assert.equal(label({ status: 'active', expires: Date.parse('2026-11-19T00:00:00Z') / 1000 }), '만료됨', 'LAN epoch seconds');
  assert.equal(label({ status: 'active', expires_at: '2026-12-19T00:00:00Z' }), '수락함');
});

test('menu: coteachers sits right before foundation, which is renamed and loses the co-teacher wording', () => {
  const src = slice('function teacherNavGroups(){', 'const TEACHER_NAV_RENAME').replace(/const TEACHER_NAV_RENAME$/, '');
  const context = vm.createContext({ isCloudMode: () => true, window: { THINK_GROW_CLOUD_GAME_LINKS: true } });
  vm.runInContext(src + '\nthis.groups=teacherNavGroups();this.layout=TEACHER_NAV_LAYOUT;', context);
  const classGroup = context.groups.find(g => g.id === 'class');
  const item = classGroup.items.find(i => i.view === 'coteachers');
  assert.deepEqual({ ...item }, { view: 'coteachers', label: '공동 교사', description: '내 학급의 공동 교사 초대·권한, 나와 공유된 학급' });
  const foundation = classGroup.items.find(i => i.view === 'foundation');
  assert.equal(foundation.label, '수업 운영 기록');
  assert.ok(!foundation.description.includes('공동 교사'));
  const layout = context.layout.class, at = layout.indexOf('coteachers');
  assert.ok(at >= 0 && layout[at + 1] === 'foundation', 'coteachers directly before foundation');
  assert.match(essay, /coteachers:\['우리 반','공동 교사'\]/);
  assert.match(essay, /foundation:\['우리 반','수업 운영 기록'\]/);
  assert.match(essay, /coteachers:coteacherView,/);
  assert.ok(!essay.includes('공동 교사·수업 기록'));
});

test('foundation (LAN and online) no longer carries the grant form', async () => {
  for (const [name, source] of [['LAN', lanFoundation], ['online', cloudLearning]]) {
    assert.ok(source.includes('공동 교사 화면 열기'), name + ' points to the new screen');
    assert.ok(!source.includes('class-grant-save'), name + ' no longer saves grants');
    assert.ok(!source.includes('grantLogin') && !source.includes('grantSubjects'), name + ' no grant fields');
    assert.ok(!source.includes('공동 교사 권한 저장'), name + ' no save button');
  }
  // run the LAN screen up to its first non-guide request
  const calls = [], parent = new Node('div');
  const context = vm.createContext({
    console, classId: 'c1', classes: [{ id: 'c1', owner: true, permissions: [], subjects: [] }],
    document: { body: { dataset: { role: 'teacher' } } }, location: { hash: '' },
    el: (tag, text) => Object.assign(new Node(tag), { textContent: text ?? '' }),
    add: (p, ...n) => { p.append(...n); return p; },
    card: (p, title) => { const b = new Node('section'); b.textContent = title; p.append(b); return b; },
    empty: (p, m) => p.append(Object.assign(new Node('p'), { textContent: m })),
    button: (label, action) => Object.assign(new Node('button'), { textContent: label, action }),
    render: async view => calls.push('render:' + view),
    api: async route => { calls.push(route); throw new Error('stop'); },
    statusText: v => v,
  });
  vm.runInContext(lanFoundation, context);
  await context.foundationView(parent).catch(() => {});
  assert.ok(!calls.some(c => String(c).startsWith('class-grants')), 'no class-grants request from foundation');
  assert.ok(parent.text().includes('수업 운영 기록') || parent.text().includes('공동 교사'));
  const open = parent.button('공동 교사 화면 열기');
  assert.ok(open); await open.action();
  assert.ok(calls.includes('render:coteachers'));
});

test('invite form: subject bundle without subjects never calls the api', async () => {
  const { context, calls, state } = harness({ cloud: true });
  const base = { classId: 'c1', login: 'a@b.kr', bundle: 'subject', checked: [], subjects: [], expires: '', revision: 0, cloud: true };
  assert.equal(await context.coteacherSendInvite(base), null);
  assert.equal(calls.length, 0);
  assert.match(state.notices.at(-1)[0], /교과를 하나 이상/);
  assert.equal(await context.coteacherSendInvite({ ...base, bundle: 'read', login: '  ' }), null);
  assert.equal(calls.length, 0);
  assert.equal(await context.coteacherSendInvite({ ...base, bundle: 'custom', checked: ['game'], subjects: ['과학'] }), null);
  assert.equal(calls.length, 0, 'game cannot be combined with subjects');
  await context.coteacherSendInvite({ ...base, subjects: ['과학'], expires: '2027-03-01', revision: 3 });
  assert.equal(calls.length, 1);
  assert.equal(calls[0].route, 'class-grant-save');
  assert.deepEqual(JSON.parse(JSON.stringify({ ...calls[0].data, expires: typeof calls[0].data.expires })), {
    class_id: 'c1', login: 'a@b.kr', subjects: ['과학'], actions: ['read', 'assign', 'grade', 'publish', 'analyze'], expires: 'string', revision: 3 });
  await context.coteacherSendInvite({ ...base, bundle: 'read' });
  assert.equal(calls[1].data.expires, null);
  assert.deepEqual(calls[1].data.actions, ['read']);
});

test('online screen: received invites, owner classes, other-school note, shared classes', async () => {
  const grants = {
    c1: [
      { name: '박선생', login: 'park@x.kr', actions: ['read', 'assign', 'grade', 'vote'], subjects: [], status: 'pending', revoked: false, revision: 1, school_name: '나래초등학교', same_school: false, expires_at: null },
      { name: '이선생', login: 'lee@x.kr', actions: ['read'], subjects: ['과학'], status: 'active', revoked: false, revision: 4, school_name: null, same_school: null, expires_at: null },
    ],
    c2: [{ name: '최선생', login: 'choi@x.kr', actions: ['read'], subjects: [], status: 'declined', revoked: false, revision: 2, school_name: '가람초등학교', same_school: true }],
  };
  const invites = [{ class_id: 'z9', class_name: '4학년 1반', owner_name: '정선생', owner_school_name: '다온초등학교', actions: ['read', 'assign', 'grade', 'vote'], subjects: ['과학'], expires_at: '2027-02-01T00:00:00Z', invited_at: '2026-11-19T00:00:00Z', revision: 7 }];
  const h = harness({ cloud: true, classes: [...owned, sharedRoom], grants, invites });
  const parent = new Node('div');
  await h.context.coteacherView(parent);
  const text = parent.text();
  assert.match(text, /받은 초대/);
  assert.match(text, /4학년 1반/);
  assert.match(text, /정선생 · 다온초등학교/);
  assert.match(text, /받을 권한: 보조/);
  assert.match(text, /초대 보냄/);
  assert.match(text, /수락함/);
  assert.match(text, /거절함/);
  assert.match(text, /다른 학교 선생님입니다\. 학생 정보 공유가 학교 방침에 맞는지 확인해 주세요\./);
  assert.match(text, /학교 정보 없음/);
  assert.equal((text.match(/다른 학교 선생님입니다/g) || []).length, 1, 'only the other-school teacher gets the note');
  const folds = parent.all().filter(n => n.tag === 'details');
  assert.equal(folds.length, 2);
  assert.equal(folds[0].open, true, 'the picked class is open');
  assert.equal(folds[1].open, false);
  assert.match(text, /나와 공유된 학급/);
  assert.match(text, /대표 교사: 김선생/);
  assert.match(text, /내 권한: 보조/);
  assert.match(text, /종료일: 2027\.02\.2[78]/);
  // row buttons by state
  const [pendingFold, declinedFold] = [folds[0], folds[1]];
  assert.ok(pendingFold.button('초대 취소') && pendingFold.button('권한 바꾸기') && pendingFold.button('권한 철회'));
  assert.ok(declinedFold.button('다시 초대') && !declinedFold.button('권한 철회'));
  // shared class opens the class
  await parent.button('이 학급 열기').action();
  assert.equal(h.state.classId, 'x1'); assert.deepEqual(h.state.renders, ['dashboard']);
  // accept
  await parent.button('수락').action();
  const accept = h.calls.find(c => c.route === 'class-invite-respond');
  assert.deepEqual(JSON.parse(JSON.stringify(accept.data)), { class_id: 'z9', accept: true, revision: 7 });
  assert.equal(h.state.refreshes, 1); assert.equal(h.state.renders.at(-1), 'coteachers');
});

test('declining asks first; a "no" sends nothing', async () => {
  const invites = [{ class_id: 'z9', class_name: '4학년 1반', owner_name: '정선생', actions: ['read'], subjects: [], revision: 2 }];
  for (const answer of [false, true]) {
    const h = harness({ cloud: true, classes: owned, invites, confirmAnswer: answer });
    const parent = new Node('div'); await h.context.coteacherView(parent);
    await parent.button('거절').action();
    assert.equal(h.state.confirms.length, 1);
    const sent = h.calls.filter(c => c.route === 'class-invite-respond');
    assert.equal(sent.length, answer ? 1 : 0);
    if (answer) assert.equal(sent[0].data.accept, false);
  }
});

test('no invites or a failed invite request hides the received-invite card', async () => {
  for (const opts of [{ invites: [] }, { invitesError: true }]) {
    const h = harness({ cloud: true, classes: owned, ...opts });
    const parent = new Node('div'); await h.context.coteacherView(parent);
    assert.doesNotMatch(parent.text(), /받은 초대/);
  }
  const lan = harness({ cloud: false, classes: owned });
  await lan.context.coteacherView(new Node('div'));
  assert.ok(!lan.calls.some(c => c.route === 'my-class-invites'), 'LAN never asks for invites');
});

test('cancel, revoke and re-invite use the right requests; LAN form says 권한 주기', async () => {
  const grants = { c1: [
    { name: '박선생', login: 'park@x.kr', actions: ['read'], subjects: [], status: 'pending', revision: 1 },
    { name: '이선생', login: 'lee@x.kr', actions: ['read'], subjects: [], status: 'active', revision: 4 },
    { name: '최선생', login: 'choi@x.kr', actions: ['read', 'assign'], subjects: [], status: 'declined', revision: 2 },
  ] };
  const h = harness({ cloud: true, classes: [owned[0]], grants });
  const parent = new Node('div'); await h.context.coteacherView(parent);
  await parent.button('초대 취소').action();
  await parent.button('권한 철회').action();
  const revokes = h.calls.filter(c => c.route === 'class-grant-save');
  assert.deepEqual(revokes.map(c => [c.data.login, c.data.revoked, c.data.revision]), [['park@x.kr', true, 1], ['lee@x.kr', true, 4]]);
  assert.equal(h.state.confirms.length, 2);
  // re-invite the decliner: form prefilled, revision of the old document is sent
  await parent.button('다시 초대').action();
  const form = parent.all().find(n => n.className === 'coteacher-form');
  assert.equal(form.named('coteacherLogin').value, 'choi@x.kr');
  assert.equal(form.named('coteacherBundle').value, 'custom', 'read+assign matches no bundle');
  await form.button('초대 보내기').action();
  const sent = h.calls.filter(c => c.route === 'class-grant-save').at(-1);
  assert.equal(sent.data.revision, 2); assert.deepEqual(sent.data.actions, ['read', 'assign']);
  assert.ok(!sent.data.revoked);
  assert.match(h.state.notices.at(-1)[0], /초대를 보냈습니다\. 상대 선생님이 수락하면 권한이 생깁니다\./);
  // LAN
  const lan = harness({ cloud: false, classes: [owned[0]], grants: { c1: [] } });
  const lanParent = new Node('div'); await lan.context.coteacherView(lanParent);
  await lanParent.button('공동 교사 초대').action();
  const lanForm = lanParent.all().find(n => n.className === 'coteacher-form');
  assert.ok(lanForm.button('권한 주기') && !lanForm.button('초대 보내기'));
  assert.ok(!lanForm.named('coteacherAction-vote'), 'LAN has no vote');
  assert.deepEqual(lanForm.all().filter(n => n.name === 'coteacherSubject').map(n => n.value), SUBJECTS);
  assert.equal(lanForm.named('coteacherBundle').value, 'assist');
  assert.deepEqual(lanForm.named('coteacherBundle').options.map(o => o[1]), ['열람만', '보조', '교과 전담', '직접 고르기']);
  lanForm.named('coteacherLogin').value = 'teacher2';
  await lanForm.button('권한 주기').action();
  assert.match(lan.state.notices.at(-1)[0], /권한을 주었습니다\./);
  assert.deepEqual(lan.calls.find(c => c.route === 'class-grant-save').data.actions, ['read', 'assign', 'grade']);
});

test('subjects offered are elementary subjects only', () => {
  const block = slice('// z6-start', '// z6-end');
  for (const banned of ['물리', '화학', '생명', '지구', '한국사', '통합사회', '통합과학', '중학', '고등']) assert.ok(!block.includes(banned));
  assert.deepEqual(SUBJECTS.length, 13);
});

test('colours in the Z6 css come only from --tg tokens', () => {
  const css = read('학생용_프로그램/essay.css'), at = css.indexOf('/* Z6:');
  assert.ok(at > 0);
  const z6 = css.slice(at);
  assert.ok(!/#[0-9a-fA-F]{3,8}\b/.test(z6), 'no hex colours');
  assert.ok(!/\b(rgb|rgba|hsl|hsla)\(/.test(z6), 'no colour functions');
});
