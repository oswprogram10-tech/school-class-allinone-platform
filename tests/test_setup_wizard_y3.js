// Y3-1: first-run setup wizard has 3 steps (school/devices, privacy, AI/finish).
// Synthetic fake DOM only; essay-setup.js runs in a vm sandbox.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.join(__dirname, '..');

function node(tag, text, attrs) {
  return Object.assign({ tag, text, children: [], hidden: false, className: '', attrs: {},
    append(...c) { this.children.push(...c); },
    addEventListener() {}, setAttribute(k, v) { this.attrs[k] = v; }, removeAttribute(k) { delete this.attrs[k]; } }, attrs || {});
}
function txt(n) { return n.textContent !== undefined ? n.textContent : n.text; }
function walk(n, out = []) { out.push(n); for (const c of n.children || []) if (c && typeof c === 'object') walk(c, out); return out; }

const SETUP = (extra = {}) => ({
  revision: 4, completed: false, measurements: { count: 0 }, policy: { retention: '', approved: false },
  document: { school: '합성초', devices: { pc: 1, phone: 2, chromebook: 0, tablet: 0 }, device_test: { status: 'not_tested', date: '', notes: '' },
    network: { name: '', status: 'not_tested', date: '', notes: '', tested_devices: 0 }, login_target_seconds: 3, acknowledged: false, ...(extra.document || {}) },
  ...(extra.top || {}),
});

async function open({ cloud = false, setup = SETUP(), ai = async () => ({ has_key: false, providers: [] }), network = false } = {}) {
  const calls = [], fields = {}, buttons = [], notices = [];
  let diag = null;
  const window = { THINK_GROW_CLOUD: cloud };
  const ctx = vm.createContext({
    window, location: { protocol: 'https:', hostname: 'example.test' }, Number, Object, Array, String,
    isCloudMode: () => window.THINK_GROW_CLOUD === true,
    el: node,
    card: (parent, title) => { const box = node('section', title); parent.append(box); return box; },
    add: (parent, ...c) => parent.append(...c),
    empty: (parent, message) => parent.append(node('p', message)),
    helpNote: (parent, a) => parent.append(node('p', a)),
    button: (label, action, secondary) => { const b = node('button', label, { onclick: action, secondary }); buttons.push(b); return b; },
    field: (parent, label, name, value, type) => {
      const f = node(type === 'select' ? 'select' : 'input', null, { name, label, type, value: value == null ? '' : value, checked: false, options: [] });
      fields[name] = f; parent.append(f); return f;
    },
    option: (select, value, label) => select.options.push({ value, label }),
    setupPolicyLabels: [['retention', '보유 기간']],
    appConfirm: async () => true, notice: m => notices.push(m), render: async () => {},
    beforeNavigate: async () => {},
    api: async (route, body) => {
      calls.push({ route, body });
      if (route === 'teacher-setup') return setup;
      if (route === 'teacher-setup-save') return setup;
      if (route === 'ai-settings') return ai();
      return {};
    },
  });
  if (network) vm.runInContext('var cloudNetworkDiagnosticsPanel=async function(parent,cb,name){__diag.parent=parent;__diag.cb=cb;__diag.name=name;};', Object.assign(ctx, { __diag: (diag = {}) }) && ctx);
  vm.runInContext(fs.readFileSync(path.join(root, '학생용_프로그램', 'essay-setup.js'), 'utf8'), ctx);
  const parent = node('div');
  await ctx.onboardingView(parent);
  const all = walk(parent);
  const sections = all.filter(n => n.tag === 'section' && !n.text && n.children.length !== undefined);
  const byLabel = l => buttons.find(b => b.text === l);
  const progress = all.find(n => n.className === 'setup-progress-text');
  return { ctx, calls, fields, buttons, notices, parent, all, byLabel, progress, diag, sections };
}

const pagesOf = h => h.all.filter(c => c.tag === 'section' && !c.text);

test('three steps and progress text', async () => {
  const h = await open();
  const items = h.all.find(n => n.className === 'setup-steps').children;
  assert.equal(items.length, 3);
  assert.deepEqual(items.map(i => i.children[1].text), ['학교·기기', '개인정보', 'AI·마무리']);
  assert.equal(h.progress.textContent, '1 / 3 단계');
  assert.equal(pagesOf(h).length, 3);
  assert.equal(h.all.some(n => n.text === '2. 로그인 표시 시간 목표'), false);
  assert.equal(h.fields.loginTarget, undefined);
});

test('step navigation, draft save and finish save work', async () => {
  const h = await open();
  const [p1, p2, p3] = pagesOf(h);
  const next = h.byLabel('다음 단계'), prev = h.byLabel('이전 단계'), finish = h.byLabel('설정 저장 후 시작'), draft = h.byLabel('임시 저장하고 나중에 설정');
  assert.deepEqual([p1.hidden, p2.hidden, p3.hidden], [false, true, true]);
  assert.equal(prev.hidden, true); assert.equal(finish.hidden, true); assert.equal(next.hidden, false);
  next.onclick();
  assert.equal(h.progress.textContent, '2 / 3 단계');
  assert.deepEqual([p1.hidden, p2.hidden, p3.hidden], [true, false, true]);
  assert.ok(walk(p2).some(n => n.text === '2. 내 학급 개인정보 처리 설정'));
  assert.ok(walk(p2).some(n => n.name === 'retention'));
  assert.equal(finish.hidden, true);
  next.onclick();
  assert.equal(h.progress.textContent, '3 / 3 단계');
  assert.deepEqual([p1.hidden, p2.hidden, p3.hidden], [true, true, false]);
  assert.equal(next.hidden, true); assert.equal(finish.hidden, false); assert.equal(prev.hidden, false);
  assert.ok(walk(p3).some(n => n.name === 'setupAcknowledged'), 'acknowledge box is on the last step');
  prev.onclick();
  assert.equal(h.progress.textContent, '2 / 3 단계');
  await draft.onclick();
  let save = h.calls.filter(c => c.route === 'teacher-setup-save');
  assert.equal(save.length, 1); assert.equal(save[0].body.complete, false);
  assert.match(h.notices.at(-1), /임시 저장/);
  await finish.onclick();
  save = h.calls.filter(c => c.route === 'teacher-setup-save');
  assert.equal(save.length, 2); assert.equal(save[1].body.complete, true);
  assert.match(h.notices.at(-1), /개인 운영 설정을 저장/);
});

test('LAN: ai_account is sent and login target keeps the saved value', async () => {
  const h = await open({ setup: SETUP({ document: { login_target_seconds: 7 } }), ai: async () => ({ revision: 2, provider_id: 'openai', has_key: true, account_enabled: true, server_allowed: true, providers: [{ provider_id: 'openai', name: 'OpenAI', has_key: true, model: 'm', default_model: 'm' }] }) });
  assert.ok(h.fields.aiProviderKey, 'LAN keeps the key field');
  h.fields.aiProviderKey.value = 'sk-synthetic';
  await h.byLabel('설정 저장 후 시작').onclick();
  const body = h.calls.find(c => c.route === 'teacher-setup-save').body;
  assert.equal(body.document.login_target_seconds, 7);
  assert.equal(body.ai_account.api_key, 'sk-synthetic');
  assert.equal(body.ai_account.provider_id, 'openai');
  assert.equal(body.ai_account.revision, 2);
  assert.equal(h.fields.aiProviderKey.value, '', 'key is cleared after save');
});

test('login target falls back to 3 when nothing is saved', async () => {
  for (const value of [undefined, 0, null]) {
    const setup = SETUP(); if (value === undefined) delete setup.document.login_target_seconds; else setup.document.login_target_seconds = value;
    const h = await open({ setup });
    await h.byLabel('설정 저장 후 시작').onclick();
    assert.equal(h.calls.find(c => c.route === 'teacher-setup-save').body.document.login_target_seconds, 3);
  }
});

test('online: no key fields, status line, no ai_account', async () => {
  const h = await open({ cloud: true, ai: async () => ({ has_key: true, provider_id: 'claude', providers: [{ provider_id: 'claude', name: 'Claude' }] }) });
  for (const name of ['aiProvider', 'aiProviderKey', 'aiProviderModel', 'aiProviderEnabled', 'removeProviderKey']) assert.equal(h.fields[name], undefined, name);
  const texts = h.all.map(txt).filter(Boolean);
  assert.ok(texts.includes('AI 연결됨 · Claude'));
  assert.ok(texts.includes('AI 연결 키는 설정 → AI·개인정보 → AI 연결 상태에서 넣고 바꿉니다. 지금 하지 않아도 됩니다.'));
  h.fields.setupAcknowledged.checked = true;
  await h.byLabel('설정 저장 후 시작').onclick();
  const body = h.calls.find(c => c.route === 'teacher-setup-save').body;
  assert.equal('ai_account' in body, false);
  assert.equal(body.document.acknowledged, true);
  assert.equal(body.document.login_target_seconds, 3);
});

test('online: not connected and failing ai-settings still open the wizard', async () => {
  let h = await open({ cloud: true, ai: async () => ({ has_key: false, providers: [] }) });
  assert.ok(h.all.some(n => txt(n) === 'AI는 아직 연결하지 않았습니다.'));
  h = await open({ cloud: true, ai: async () => { throw new Error('boom'); } });
  assert.ok(h.all.some(n => txt(n) === 'AI 연결 상태를 확인하지 못했습니다.'));
  assert.equal(h.progress.textContent, '1 / 3 단계');
  await h.byLabel('임시 저장하고 나중에 설정').onclick();
  assert.equal('ai_account' in h.calls.find(c => c.route === 'teacher-setup-save').body, false);
});

test('device and network fields sit in one optional details block', async () => {
  let h = await open();
  const [p1] = pagesOf(h);
  const details = p1.children.filter(c => c.tag === 'details');
  assert.equal(details.length, 1);
  assert.equal(details[0].className, 'setup-optional');
  assert.equal(details[0].children[0].text, '기기·학교망 확인 기록 (선택)');
  assert.equal(details[0].open, false, 'folded when nothing was tested');
  const inside = walk(details[0]);
  for (const name of ['device_pc', 'device_phone', 'physicalStatus', 'networkStatus', 'networkName', 'networkCount']) assert.ok(inside.includes(h.fields[name]), name);
  assert.equal(p1.children[0], h.fields.setupSchool, 'school name stays on top');
  assert.equal(h.all.some(n => n.text === '1. 실물 기기·학교망 확인'), false);
  h = await open({ setup: SETUP({ document: { network: { name: '', status: 'passed', date: '2026-11-01', notes: 'x', tested_devices: 2 } } }) });
  assert.equal(walk(pagesOf(h)[0]).find(n => n.tag === 'details').open, true, 'open when a test is recorded');
  h = await open({ setup: SETUP({ document: { device_test: { status: 'needs_attention', date: '', notes: '' } } }) });
  assert.equal(walk(pagesOf(h)[0]).find(n => n.tag === 'details').open, true);
});

test('network diagnostics callback still fills the network fields', async () => {
  const h = await open({ network: true });
  const details = walk(pagesOf(h)[0]).find(n => n.tag === 'details');
  assert.equal(h.diag.parent, details, 'panel is drawn inside the details block');
  assert.equal(h.diag.name, h.fields.networkName);
  h.diag.cb({ status: 'passed', date: '2026-11-19', notes: '합성 확인', tested_devices: 3 });
  assert.equal(h.fields.networkStatus.value, 'passed');
  assert.equal(h.fields.networkDate.value, '2026-11-19');
  assert.equal(h.fields.networkNotes.value, '합성 확인');
  assert.equal(h.fields.networkCount.value, '3');
  await h.byLabel('설정 저장 후 시작').onclick();
  const doc = h.calls.find(c => c.route === 'teacher-setup-save').body.document;
  assert.equal(doc.network.status, 'passed'); assert.equal(doc.network.tested_devices, 3);
});

// Y3-2: the settings page has one AI home online.
test('AI provider card is LAN only; online status card starts with the one-home sentence', () => {
  const essay = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay.js'), 'utf8');
  assert.match(essay, /role==='teacher'&&!isCloudMode\(\)&&typeof stage4AiProviderCard==='function'\)stage4AiProviderCard\(ai\)/);
  const ui = fs.readFileSync(path.join(root, 'cloud', 'site', 'cloud-learning-ui.js'), 'utf8');
  const at = ui.indexOf("section(aiHost, 'AI 연결 상태'");
  assert.ok(at > 0);
  const firstLine = ui.slice(at).indexOf("el('p', 'AI 연결 키는 여기에서만 넣고 바꿉니다.')");
  assert.ok(firstLine > 0 && firstLine < ui.slice(at).indexOf("el('p', (settings.configured"));
  assert.equal((ui.match(/'AI 연결 설정'/g) || []).length, 0);
});
