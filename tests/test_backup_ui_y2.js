// Y2: backup history is shown 10 at a time; backup time is shown and saved in Korean time.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.join(__dirname, '..');

function node(tag, text, attrs) {
  return { tag, text, ...attrs, value: '', children: [], append(...c) { this.children.push(...c); }, replaceChildren(...c) { this.children = c; } };
}
function walk(n, out = []) { out.push(n); for (const c of n.children || []) if (c && typeof c === 'object') walk(c, out); return out; }

function load(extra = {}) {
  const calls = [], fields = {}, buttons = [];
  const ctx = vm.createContext({
    window: {}, crypto: { randomUUID: () => 'x' },
    el: node,
    card: (parent, title) => { const box = node('section', title); parent.append(box); return box; },
    button: (label, action) => { const b = node('button', label); b.click = action; buttons.push(b); return b; },
    field: (parent, label, name, value, type) => { const f = node(type === 'select' ? 'select' : 'input', null, { name, label, checked: false, options: [], addEventListener() {} }); f.append = c => f.options.push(c); fields[name] = f; parent.append(f); return f; },
    option: (select, value, label) => select.options.push({ value, label }),
    empty: (parent, message) => parent.append(node('p', message)),
    helpNote() {}, stamp: v => String(v), statusText: v => v, notice() {}, appConfirm: async () => true,
    teacherSetup: { cloud: { data_access_allowed: true } },
    onboardingView: async () => {},
    api: async (action, body) => { calls.push({ action, body }); return extra.api ? extra.api(action, body) : {}; },
  });
  vm.runInContext(fs.readFileSync(path.join(root, 'cloud/site/cloud-backup-ui.js'), 'utf8'), ctx);
  return { ctx, calls, fields, buttons };
}

const policy = schedule => ({
  revision: 1, enabled: true, backup_on_lesson_close: false, schedulable: true, schedule,
  retention: { status: 'undecided', days: null, basis: '', manual_hold: false },
  privacy_basis: { status: 'undecided', note: '' }, school_confirmation: { status: 'unknown', source: '' },
});

test('schedule conversion to Korean time', () => {
  const { ctx } = load();
  const f = s => ctx.window.ThinkGrowBackupUi.backupScheduleToKst(s);
  assert.deepEqual({ ...f({ timezone: 'UTC', time_of_day: '15:00', weekday: 'mon' }) }, { time_of_day: '00:00', weekday: 'tue', note: '' });
  assert.deepEqual({ ...f({ timezone: 'UTC+09:00', time_of_day: '02:00', weekday: 'wed' }) }, { time_of_day: '02:00', weekday: 'wed', note: '' });
  assert.equal(f({ timezone: 'UTC', time_of_day: '00:00', weekday: 'mon' }).time_of_day, '09:00');
  assert.equal(f({}).time_of_day, '09:00');
  const odd = f({ timezone: 'UTC+05:30', time_of_day: '10:00', weekday: 'mon' });
  assert.equal(odd.time_of_day, '13:00');
  assert.match(odd.note, /정각으로 맞춰집니다/);
  const named = f({ timezone: 'America/New_York', time_of_day: '10:00', weekday: 'fri' });
  assert.equal(named.time_of_day, '10:00');
  assert.equal(named.weekday, 'fri');
  assert.match(named.note, /저장된 시간대: America\/New_York\. 저장하면 한국 시간으로 바뀝니다\./);
  assert.equal(f({ timezone: 'UTC-05:00', time_of_day: '20:00', weekday: 'sun' }).weekday, 'mon');
  assert.equal(f({ timezone: 'UTC+10:00', time_of_day: '00:00', weekday: 'mon' }).weekday, 'sun', 'going back a day wraps the week');
});

test('time labels', () => {
  const { ctx } = load();
  const label = ctx.window.ThinkGrowBackupUi.kstTimeLabel;
  assert.equal(label('00:00'), '오전 0시(자정)');
  assert.equal(label('01:00'), '오전 1시');
  assert.equal(label('12:00'), '오후 12시(정오)');
  assert.equal(label('13:00'), '오후 1시');
  assert.equal(label('23:00'), '오후 11시');
});

test('settings form: no timezone select, 24 hours, UTC value shown in Korean time, saved as UTC+09:00', async () => {
  const saved = policy({ cadence: 'weekly', timezone: 'UTC', time_of_day: '15:00', weekday: 'mon' });
  const { ctx, calls, fields, buttons } = load({ api: (a, b) => a === 'backup-policy' ? saved : a === 'backup-policy-save' ? { ...saved, schedule: b.schedule } : [] });
  const box = node('div');
  await ctx.cloudBackupPanel(box);
  assert.equal(fields.cloudBackupTimezone, undefined);
  const time = fields.cloudBackupTime;
  assert.equal(time.label, '자동 백업 시각 (한국 시간)');
  assert.equal(time.options.length, 24);
  assert.equal(time.options[0].value, '00:00');
  assert.equal(time.options[23].value, '23:00');
  assert.equal(time.value, '00:00');
  assert.equal(fields.cloudBackupWeekday.value, 'tue');
  const status = walk(box).find(n => n.tag === 'p' && n.role === 'status');
  assert.match(status.textContent, /매주 화요일 한국 시간 오전 0시\(자정\) 이후/);
  await buttons.find(b => b.text === '내 백업 정책 저장').click();
  const save = calls.find(c => c.action === 'backup-policy-save');
  assert.equal(save.body.schedule.timezone, 'UTC+09:00');
  assert.equal(save.body.schedule.time_of_day, '00:00');
  assert.equal(save.body.schedule.weekday, 'tue');
});

function runs(n) {
  return Array.from({ length: n }, (_, i) => ({ run_id: 'r' + i, created_at: 'T' + i, status: 'complete', documents: 1, media_objects: 0 }));
}
async function history(n) {
  const { ctx, buttons } = load({ api: a => a === 'backup-policy' ? policy({ cadence: 'daily', timezone: 'UTC+09:00', time_of_day: '02:00', weekday: 'mon' }) : a === 'backup-runs' ? runs(n) : { configured: false } });
  const box = node('div');
  await ctx.cloudBackupPanel(box);
  const rows = () => walk(box).filter(c => c.tag === 'section' && /^T\d+ ·/.test(c.text || '')).length;
  const more = () => buttons.filter(b => /이전 기록 10개 더 보기/.test(b.text)).pop();
  const texts = () => walk(box).filter(c => c.tag === 'p').map(c => c.text);
  return { rows, more, texts, buttons };
}

test('25 runs grow 10 -> 20 -> 25 and the button disappears', async () => {
  const h = await history(25);
  assert.equal(h.rows(), 10);
  assert.ok(h.texts().includes('백업 기록 25개 · 최근 순'));
  assert.equal(h.more().text, '이전 기록 10개 더 보기 (남은 15개)');
  await h.more().click();
  assert.equal(h.rows(), 20);
  assert.equal(h.more().text, '이전 기록 10개 더 보기 (남은 5개)');
  await h.more().click();
  assert.equal(h.rows(), 25);
  assert.ok(!h.texts().some(t => /이전 기록 10개/.test(t)));
});

test('5 runs show no more button', async () => {
  const h = await history(5);
  assert.equal(h.rows(), 5);
  assert.equal(h.buttons.filter(b => /이전 기록/.test(b.text)).length, 0);
});
