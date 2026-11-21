'use strict';
// Z7: guardian portal (attendance / class notes / absence notice form) and the teacher attendance screen's
// guardian-notice box. The guardian page runs in a real browser against a local synthetic server (no real
// accounts, no network beyond 127.0.0.1); the teacher module runs in a small fake-DOM sandbox.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { chromium } = require('playwright');
const site = require('./z7_guardian_site');
const browserOptions = require('./browser_launch_options');

const root = path.resolve(__dirname, '..');

async function withPortal(fn, { width = 1280 } = {}) {
  const server = await site.start();
  const browser = await chromium.launch(browserOptions);
  try {
    const context = await browser.newContext({ viewport: { width, height: 900 }, locale: 'ko-KR', timezoneId: 'Asia/Seoul' });
    await context.addInitScript(() => { try { localStorage.setItem('thinkgrow-theme', 'light'); } catch (error) { /* optional */ } });
    const page = await context.newPage();
    const external = [], errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('request', request => {
      const url = request.url();
      if (!url.startsWith(server.base) && !url.startsWith('data:')) external.push(url);
    });
    await page.goto(server.base + '/guardian.html#records');
    await page.locator('[data-sl-block]').first().waitFor({ timeout: 15000 });
    await fn({ page, server });
    assert.deepEqual(external, [], 'nothing left the local synthetic server');
    assert.deepEqual(errors, [], 'no page errors');
  } finally {
    await browser.close();
    await server.close();
  }
}

const block = page => page.locator('[data-sl-block="L1"]');
const section = (page, key) => block(page).locator(`details[data-sl="${key}"]`);
async function openSection(page, key) {
  const fold = section(page, key);
  if (!(await fold.evaluate(node => node.open))) await fold.locator('summary').click();
  await fold.locator('.gp-sl-body').waitFor({ timeout: 10000 });
  return fold;
}

test('only an approved child gets the three folds; pending links get none', async () => {
  await withPortal(async ({ page }) => {
    assert.equal(await page.locator('[data-sl-block]').count(), 1);
    assert.deepEqual(await block(page).locator('details.gp-sl-sec > summary').allInnerTexts(), ['출결', '알림장·과제', '결석·지각·조퇴 알리기']);
    assert.equal(await page.locator('.child-card', { hasText: '김둘' }).locator('[data-sl-block]').count(), 0);
  });
});

test('the time field is shown only for 지각 and 조퇴; the memo counter and 200 character cap work', async () => {
  await withPortal(async ({ page }) => {
    const fold = await openSection(page, 'notice');
    const time = fold.locator('.gp-sl-time');
    assert.ok((await fold.locator('.gp-sl-warn').innerText()).includes('아픈 곳·진료 내용 같은 건강 정보는 적지 마세요.'));
    assert.equal(await time.isHidden(), true, '결석 has no time');
    await fold.locator('.gp-sl-kind', { hasText: '지각' }).click();
    assert.equal(await time.isVisible(), true, '지각 shows time');
    await fold.locator('.gp-sl-kind', { hasText: '조퇴' }).click();
    assert.equal(await time.isVisible(), true, '조퇴 shows time');
    await fold.locator('.gp-sl-kind', { hasText: '결석' }).click();
    assert.equal(await time.isHidden(), true, 'back to 결석 hides time');
    assert.equal((await fold.locator('.gp-sl-counter').innerText()).trim(), '0/200자');
    await fold.locator('textarea[name=note]').fill('가나다라마');
    assert.equal((await fold.locator('.gp-sl-counter').innerText()).trim(), '5/200자');
    assert.equal(await fold.locator('textarea[name=note]').getAttribute('maxlength'), '200');
    const date = fold.locator('input[name=date]');
    const today = site.kst(0);
    assert.equal(await date.inputValue(), today, 'date defaults to today (KST)');
    assert.equal(await date.getAttribute('min'), site.kst(-7));
    assert.equal(await date.getAttribute('max'), site.kst(30));
  });
});

test('the cancel button shows only for 보냄 and 선생님 확인 notices; sending and cancelling hit the guardian routes', async () => {
  await withPortal(async ({ page, server }) => {
    const fold = await openSection(page, 'notice');
    await fold.locator('.gp-sl-row.notice').first().waitFor();
    const rows = await fold.locator('.gp-sl-row.notice').evaluateAll(list => list.map(row => ({
      text: row.querySelector('.pill').textContent, cancel: !!row.querySelector('[data-sl-cancel]')})));
    assert.deepEqual(rows.map(row => row.text), ['보냄', '선생님 확인', '출결 반영됨', '취소함']);
    assert.deepEqual(rows.map(row => row.cancel), [true, true, false, false]);

    // send a 지각 with a time
    await fold.locator('.gp-sl-kind', { hasText: '지각' }).click();
    await fold.locator('input[name=time]').fill('09:30');
    await fold.locator('textarea[name=note]').fill('버스가 늦어요');
    await fold.getByRole('button', { name: '선생님께 알리기' }).click();
    await page.waitForFunction(() => document.querySelectorAll('[data-sl="notice"] .gp-sl-row.notice').length === 5);
    const sent = server.state.requests.filter(item => item.name === 'absence-notice');
    assert.equal(sent.length, 1);
    assert.deepEqual(sent[0].body, { link_id: 'L1', kind: 'late', date: site.kst(0), note: '버스가 늦어요', time: '09:30' });
    assert.ok((await page.locator('#portal-status').innerText()).includes('선생님께 알렸습니다. 선생님이 확인하면 상태가 바뀝니다.'));

    // an 결석 never carries a time even if one was typed before switching
    const again = section(page, 'notice');
    await again.locator('.gp-sl-kind', { hasText: '조퇴' }).click();
    await again.locator('input[name=time]').fill('13:00');
    await again.locator('.gp-sl-kind', { hasText: '결석' }).click();
    await again.locator('input[name=date]').fill(site.kst(2));
    await again.getByRole('button', { name: '선생님께 알리기' }).click();
    await page.waitForFunction(() => document.querySelectorAll('[data-sl="notice"] .gp-sl-row.notice').length === 6);
    assert.equal('time' in server.state.requests.filter(item => item.name === 'absence-notice')[1].body, false);

    // cancel needs a second press
    const cancel = section(page, 'notice').locator('[data-sl-cancel="n1"]');
    await cancel.click();
    assert.equal(server.state.requests.some(item => item.name === 'absence-notice-cancel'), false, 'first press only asks');
    assert.equal((await section(page, 'notice').locator('[data-sl-cancel="n1"]').innerText()).trim(), '정말 취소');
    await section(page, 'notice').locator('[data-sl-cancel="n1"]').click();
    await page.waitForFunction(() => !document.querySelector('[data-sl-cancel="n1"]'));
    assert.deepEqual(server.state.requests.find(item => item.name === 'absence-notice-cancel').body, { id: 'n1', revision: 1 });
  });
});

test('attendance: month list shows only absent/late/early-leave days, counts present, stays inside six months', async () => {
  await withPortal(async ({ page, server }) => {
    const fold = await openSection(page, 'attendance');
    await fold.locator('.gp-sl-counts').waitFor();
    assert.deepEqual(await fold.locator('.gp-sl-counts .pill').allInnerTexts(), ['결석 1', '지각 1', '조퇴 1', '출석 3일']);
    assert.deepEqual(await fold.locator('.gp-sl-row b').allInnerTexts(), ['결석', '지각', '조퇴']);
    assert.ok((await fold.locator('.gp-sl-disclaimer').innerText()).includes('공식 출결 기록이 아닙니다'));
    assert.equal(await fold.locator('[data-sl-month=next]').isDisabled(), true, 'cannot go past this month');
    for (let step = 0; step < 6; step += 1) {
      await section(page, 'attendance').locator('[data-sl-month=prev]').click();
      await page.waitForFunction(count => document.querySelectorAll('[data-sl="attendance"] .empty-state, [data-sl="attendance"] .gp-sl-counts').length > 0 && !document.querySelector('[data-sl="attendance"] .gp-sl-body .empty-state')?.textContent.includes('불러오는'), step);
    }
    assert.equal(await section(page, 'attendance').locator('[data-sl-month=prev]').isDisabled(), true, 'six months back is the limit');
    const months = server.state.requests.filter(item => item.name === 'attendance').map(item => new URLSearchParams(item.query).get('month'));
    assert.equal(months.length, 7);
    assert.equal(new Set(months).size, 7);
  });
});

test('class notes: announcements unfold and tasks show the child state', async () => {
  await withPortal(async ({ page }) => {
    const fold = await openSection(page, 'notes');
    await fold.locator('.gp-sl-note').first().waitFor();
    assert.deepEqual(await fold.locator('.gp-sl-note > summary > b').allInnerTexts(), ['내일 준비물 안내', '현장체험학습 일정', '독서록 쓰기', '수학 익힘책 24쪽']);
    assert.deepEqual(await fold.locator('.gp-sl-note .pill').allInnerTexts(), ['해야 함', '완료']);
    const first = fold.locator('.gp-sl-note').first();
    assert.equal(await first.locator('.gp-sl-text').isHidden(), true, 'body folded');
    await first.locator('summary').click();
    assert.ok((await first.locator('.gp-sl-text').innerText()).includes('체육복과 물병'));
  });
});

test('no horizontal overflow at 390px with all three folds open', async () => {
  await withPortal(async ({ page }) => {
    for (const key of ['attendance', 'notes', 'notice']) await openSection(page, key);
    const [scroll, inner] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
    assert.ok(scroll <= inner, `overflow ${scroll} > ${inner}`);
    const wide = await page.evaluate(() => [...document.querySelectorAll('.gp-sl, .gp-sl *')].filter(node => node.tagName !== 'LEGEND' && node.scrollWidth > node.clientWidth + 1 && getComputedStyle(node).overflow !== 'auto').map(node => node.className).slice(0, 5));
    assert.deepEqual(wide, []);
  }, { width: 390 });
});

// ---------------------------------------------------------------- teacher attendance screen (fake DOM sandbox)

class Node {
  constructor(tag) { this.tag = tag; this.children = []; this.className = ''; this._text = ''; this.value = ''; this.listeners = {}; this.disabled = false; this.attrs = {}; this.parent = null; }
  set textContent(value) { this._text = String(value); this.children = []; }
  get textContent() { return this._text + this.children.map(child => child.textContent).join(''); }
  append(...items) { items.forEach(item => { if (item instanceof Node) item.parent = this; this.children.push(item); }); }
  replaceChildren(...items) { this.children = []; this.append(...items); }
  setAttribute(key, value) { this.attrs[key] = value; }
  addEventListener(type, handler) { (this.listeners[type] = this.listeners[type] || []).push(handler); }
  remove() { if (this.parent) this.parent.children = this.parent.children.filter(child => child !== this); }
  all() { return this.children.flatMap(child => [child, ...child.all()]); }
  find(predicate) { return this.all().filter(predicate); }
  querySelectorAll(selector) { const cls = selector.replace(/^\./, ''); return this.all().filter(node => String(node.className).split(' ').includes(cls)); }
}
function el(tag, value, props = {}) {
  const node = new Node(tag);
  if (value !== undefined && value !== null) node.textContent = value;
  Object.assign(node, props);
  return node;
}

function teacherHarness({ today = '2026-11-20', noticesError = false } = {}) {
  const calls = [];
  const day = { 'syn-1|2026-11-19': { status: null, revision: 0 } };
  const notices = [
    { id: 'n1', student_id: 's1', student_name: '김하나', kind: 'absent', kind_label: '결석', date: '2026-11-19', time: null, note: '가족 행사', status: 'submitted', revision: 1 },
    { id: 'n2', student_id: 's2', student_name: '이둘', kind: 'late', kind_label: '지각', date: '2026-11-20', time: '09:20', note: '', status: 'acknowledged', revision: 2 },
    { id: 'n3', student_id: 's1', student_name: '김하나', kind: 'early_leave', kind_label: '조퇴', date: '2026-11-25', time: null, note: '', status: 'submitted', revision: 1 },
    { id: 'n4', student_id: 's2', student_name: '이둘', kind: 'absent', kind_label: '결석', date: '2026-11-18', time: null, note: '', status: 'applied', revision: 3 },
  ];
  const state = { notices, attendance: { 's1|2026-11-19': { status: null, revision: 0 }, 's1|2026-11-20': { status: null, revision: 0 }, 's2|2026-11-20': { status: 'present', revision: 2 } } };
  const names = { s1: '김하나', s2: '이둘' };
  const workspace = el('div');
  const labels = { present: '출석', absent: '결석', late: '지각', early_leave: '조퇴' };
  const context = {
    el, console, URLSearchParams, Promise, Date, Array, Object, String, Map, Set, Number, JSON, Error, encodeURIComponent, decodeURIComponent,
    add(parent, ...nodes) { parent.append(...nodes); return parent; },
    card(parent, title, description) { const box = el('section', null, { className: 'card' }); if (title) box.append(el('h2', title)); if (description) box.append(el('p', description)); parent.append(box); return box; },
    button(label, action, secondary) { return el('button', label, { action, secondary }); },
    option(select, value, label) { select.append(el('option', label, { value })); },
    labelled(text, control) { const label = el('label', text); label.append(control); return label; },
    empty(parent, message) { parent.append(el('p', message)); },
    teacherNavGroups: () => [{ id: 'learn', items: [] }],
    openUtilityPanel: async () => {},
    beforeNavigate: async () => {}, cleanup: () => {}, leaveCurrentView: async () => {},
    showError: error => { throw error; },
    notice: message => calls.push({ notice: message }),
    appConfirm: async message => { calls.push({ confirm: message }); return true; },
    classes: [{ id: 'syn-1', name: '3학년 1반', active: true }], classId: 'syn-1',
    renderPrimaryNav() {}, watchClassChange: () => () => {},
    mountUtilityShell: () => workspace,
    document: { createElement: () => ({ append() {} }), head: { append() {} } },
    api: async (route, data) => {
      const [key, query = ''] = route.split('?');
      const params = new URLSearchParams(query);
      calls.push({ route: key, query: Object.fromEntries(params), data });
      if (key === 'absence-notices') {
        if (noticesError) throw new Error('boom');
        return { notices: JSON.parse(JSON.stringify(state.notices.filter(item => item.status !== 'cancelled'))) };
      }
      if (key === 'attendance') {
        const date = params.get('date');
        return {
          date, statuses: Object.entries(labels).map(([value, label]) => ({ value, label })),
          students: ['s1', 's2'].map(id => { const row = state.attendance[`${id}|${date}`] || { status: null, revision: 0 };
            return { student_id: id, name: names[id], number: id.slice(1), status: row.status, status_label: row.status ? labels[row.status] : null, revision: row.revision }; }),
        };
      }
      if (key === 'absence-notice-ack') { const item = state.notices.find(row => row.id === data.id); item.status = 'acknowledged'; item.revision += 1; return { revision: item.revision }; }
      if (key === 'absence-notice-apply') {
        const item = state.notices.find(row => row.id === data.id);
        const slot = state.attendance[`${item.student_id}|${item.date}`] || { status: null, revision: 0 };
        if (slot.revision !== data.attendance_revision) { const error = new Error('stale'); error.code = 'ATTENDANCE_REVISION_CONFLICT'; throw error; }
        state.attendance[`${item.student_id}|${item.date}`] = { status: item.kind, revision: slot.revision + 1 };
        item.status = 'applied';
        return { message: '출결 참고 기록에 반영했습니다. 학교의 공식 출결 시스템에는 반영되지 않습니다.' };
      }
      return {};
    },
  };
  vm.createContext(context);
  context.window = context;
  // todayKst() inside the module uses Date.now(); pin it to the test day.
  const RealDate = Date;
  context.Date = class extends RealDate { static now() { return new RealDate(`${today}T03:00:00Z`).getTime(); } };
  vm.runInContext(fs.readFileSync(path.join(root, 'cloud/site/cloud-attendance-teacher-ui.js'), 'utf8'), context);
  return { context, calls, state, workspace };
}

// Objects made inside the vm sandbox have another prototype; compare their JSON form.
const plain = value => JSON.parse(JSON.stringify(value));
const rowOf = (workspace, id) => workspace.find(node => node.attrs && node.attrs['data-notice-id'] === id)[0];
const buttonsOf = row => row.find(node => node.tag === 'button').map(node => node.textContent);
async function open(h) {
  await h.context.openUtilityPanel('attendance', '우리 반', '출결 참고');
  await new Promise(resolve => setTimeout(resolve, 20));
}
const selects = h => h.workspace.find(node => node.tag === 'select');

test('teacher attendance: notice box lists open notices with the right buttons and never touches attendance values', async () => {
  const h = teacherHarness();
  await open(h);
  const text = h.workspace.textContent;
  assert.ok(text.includes('보호자 알림'));
  assert.equal(rowOf(h.workspace, 'n4'), undefined, 'applied notices are not in the open list');
  assert.deepEqual(buttonsOf(rowOf(h.workspace, 'n1')), ['확인', '출결에 반영'], 'past, submitted');
  assert.deepEqual(buttonsOf(rowOf(h.workspace, 'n2')), ['출결에 반영'], 'today, already acknowledged');
  assert.deepEqual(buttonsOf(rowOf(h.workspace, 'n3')), ['확인'], 'future dates cannot be applied');
  assert.ok(rowOf(h.workspace, 'n1').textContent.includes('김하나 · 결석'));
  // nothing was written and no select changed just because notices exist
  assert.equal(h.calls.some(call => /absence-notice-(ack|apply)|attendance-save/.test(call.route || '')), false);
  assert.deepEqual(plain(selects(h).map(select => select.value)), ['', 'present'], 'today: 김하나 미기록, 이둘 출석');
  assert.deepEqual(plain(h.state.attendance['s1|2026-11-20']), { status: null, revision: 0 });
});

test('teacher attendance: student rows get a small badge for that day and the select keeps its value', async () => {
  const h = teacherHarness();
  await open(h);
  const badges = h.workspace.find(node => node.className === 'attendance-badge').map(node => node.textContent);
  assert.deepEqual(plain(badges), ['보호자 알림: 지각(확인함)'], 'only the 20th is shown and only for 이둘');
  assert.equal(selects(h)[1].value, 'present', 'the badge does not change the recorded status');
});

test('teacher attendance: 확인 only acknowledges; 출결에 반영 reads the day first, asks, then applies with that revision', async () => {
  const h = teacherHarness();
  await open(h);
  h.calls.length = 0;
  rowOf(h.workspace, 'n1').find(node => node.tag === 'button' && node.textContent === '확인')[0].action();
  await new Promise(resolve => setTimeout(resolve, 20));
  assert.deepEqual(plain(h.calls.filter(call => call.route === 'absence-notice-ack').map(call => call.data)), [{ id: 'n1', revision: 1 }]);
  assert.deepEqual(plain(h.state.attendance['s1|2026-11-19'] || { status: null, revision: 0 }), { status: null, revision: 0 }, 'ack leaves attendance alone');

  h.calls.length = 0;
  const apply = rowOf(h.workspace, 'n1').find(node => node.tag === 'button' && node.textContent === '출결에 반영')[0];
  await apply.action();
  await new Promise(resolve => setTimeout(resolve, 20));
  const order = h.calls.map(call => call.route || (call.confirm ? 'confirm' : 'notice'));
  assert.deepEqual(order.slice(0, 3), ['attendance', 'confirm', 'absence-notice-apply'], 'read the day, ask, then write');
  assert.ok(h.calls[1].confirm.includes('결석') && h.calls[1].confirm.includes('미기록'));
  assert.deepEqual(plain(h.calls[2].data), { id: 'n1', revision: 2, attendance_revision: 0 });
  assert.equal(h.state.attendance['s1|2026-11-19'].status, 'absent');
  // the table was reloaded for the notice's day and shows the applied value
  assert.equal(h.calls.filter(call => call.route === 'attendance').length >= 2, true);
  assert.equal(selects(h)[0].value, 'absent');
});

test('teacher attendance: a stale attendance revision shows a message, keeps the notice open and does not claim success', async () => {
  const h = teacherHarness();
  await open(h);
  h.state.attendance['s1|2026-11-19'] = { status: 'present', revision: 5 };
  // the table the teacher is looking at was read before this change; apply reads the day itself, so force a mismatch
  const apply = rowOf(h.workspace, 'n1').find(node => node.tag === 'button' && node.textContent === '출결에 반영')[0];
  const original = h.context.api;
  h.context.api = async (route, data) => {
    if (route.startsWith('attendance?')) { const result = await original(route, data); h.state.attendance['s1|2026-11-19'] = { status: 'late', revision: 6 }; return result; }
    return original(route, data);
  };
  await apply.action();
  await new Promise(resolve => setTimeout(resolve, 20));
  assert.ok(h.calls.some(call => call.notice && call.notice.includes('다른 창에서 먼저 바뀌었습니다')));
  assert.equal(h.state.notices.find(item => item.id === 'n1').status, 'submitted');
  assert.equal(h.state.attendance['s1|2026-11-19'].status, 'late', 'the other change was not overwritten');
});

test('teacher attendance: when notices cannot be loaded the rest of the screen still works', async () => {
  const h = teacherHarness({ noticesError: true });
  await open(h);
  assert.ok(h.workspace.textContent.includes('보호자 알림을 불러오지 못했습니다.'));
  assert.equal(selects(h).length, 2, 'the attendance table is still there');
});

async function overrideHome(page, patch) {
  await page.route('**/api/essay/guardian/home*', async route => {
    const response = await route.fetch();
    const body = await response.json();
    await route.fulfill({ response, json: patch(body) });
  });
  await page.reload();
  await page.locator('[data-sl-block], #guardian-name').first().waitFor({ state: 'attached', timeout: 15000 });
}

test('PC: the empty top band is removed with one child only; two children keep it', async () => {
  await withPortal(async ({ page }) => {
    assert.equal(await page.evaluate(() => document.body.classList.contains('gp-one-kid')), false, 'two children: no class');
    assert.equal(await page.locator('.gp-top').isVisible(), true);
    await overrideHome(page, body => ({ ...body, links: body.links.slice(0, 1) }));
    await page.waitForFunction(() => document.body.classList.contains('gp-one-kid'));
    assert.equal(await page.locator('.gp-top').isVisible(), false, 'band hidden on PC');
    assert.equal(await page.evaluate(() => getComputedStyle(document.getElementById('gp-deck')).top), '0px');
  });
});

test('PC: the band stays on a phone-width screen even with one child', async () => {
  await withPortal(async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 800 });
    await overrideHome(page, body => ({ ...body, links: body.links.slice(0, 1) }));
    await page.waitForFunction(() => document.body.classList.contains('gp-one-kid'));
    assert.equal(await page.locator('.gp-top').isVisible(), true, 'phone keeps the logo band');
  });
});

test('me: guardian name is big, email small; empty name falls back; markup is shown as text', async () => {
  await withPortal(async ({ page }) => {
    const read = () => page.evaluate(() => ({
      name: document.getElementById('guardian-name').textContent,
      html: document.getElementById('guardian-name').innerHTML,
      av: document.querySelector('.gp-av-me').textContent,
      email: document.getElementById('guardian-email').textContent,
      nameSize: parseFloat(getComputedStyle(document.getElementById('guardian-name')).fontSize),
      emailSize: parseFloat(getComputedStyle(document.getElementById('guardian-email')).fontSize),
    }));
    let got = await read();
    assert.equal(got.name, '보호자');
    assert.equal(got.email, 'parent@example.test');
    assert.ok(got.nameSize > got.emailSize, 'name larger than email');
    await overrideHome(page, body => ({ ...body, guardian: { ...body.guardian, name: '' } }));
    await page.waitForFunction(() => document.getElementById('guardian-name').textContent === '보호자');
    assert.equal((await read()).av, '보');
    await page.unroute('**/api/essay/guardian/home*');
    await overrideHome(page, body => ({ ...body, guardian: { ...body.guardian, name: '<b>박민수</b>' } }));
    await page.waitForFunction(() => document.getElementById('guardian-name').textContent.includes('박민수'));
    got = await read();
    assert.equal(got.name, '<b>박민수</b>');
    assert.ok(!got.html.includes('<b>'), 'no real tag was created');
    assert.equal(got.av, '<');
  });
});

test('colour rule: the teacher module and the guardian styles add no hex or rgb colours of their own', () => {
  const teacher = fs.readFileSync(path.join(root, 'cloud/site/cloud-attendance-teacher-ui.js'), 'utf8');
  assert.equal(/#[0-9a-fA-F]{3,8}\b/.test(teacher), false);
  assert.equal(/\brgba?\(/.test(teacher), false);
  const extra = fs.readFileSync(path.join(root, 'cloud/site/guardian-extra.css'), 'utf8');
  const z7 = extra.slice(extra.indexOf('(Z7)'));
  assert.equal(/#[0-9a-fA-F]{3,8}\b/.test(z7), false);
  assert.equal(/\brgba?\(/.test(z7), false);
});
