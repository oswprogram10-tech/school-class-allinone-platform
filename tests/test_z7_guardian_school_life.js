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

// motion: false (default) emulates reduced motion so the page turn and the cover stay off; cover: true lets the cover show
async function withPortal(fn, { width = 1280, motion = false, cover = false } = {}) {
  const server = await site.start();
  const browser = await chromium.launch(browserOptions);
  try {
    const context = await browser.newContext({ viewport: { width, height: 900 }, locale: 'ko-KR', timezoneId: 'Asia/Seoul', reducedMotion: motion ? 'no-preference' : 'reduce' });
    await context.addInitScript(skip => {
      try { localStorage.setItem('thinkgrow-theme', 'light'); } catch (error) { /* optional */ }
      try { if (skip && !sessionStorage.getItem('gp-cover-seen')) { sessionStorage.setItem('gp-cover-seen', '1'); } } catch (error) { /* optional */ }
    }, !cover);
    const page = await context.newPage();
    const external = [], errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('request', request => {
      const url = request.url();
      if (!url.startsWith(server.base) && !url.startsWith('data:')) external.push(url);
    });
    await page.goto(server.base + '/guardian.html#records');
    await page.locator('[data-sl-block]').first().waitFor({ state: cover ? 'attached' : 'visible', timeout: 15000 });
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

test('PC: the top band always shows the logo; the kid picker is empty with one child and filled with two', async () => {
  await withPortal(async ({ page }) => {
    assert.equal(await page.locator('.gp-top').isVisible(), true);
    assert.equal(await page.locator('.gp-top .brand').isVisible(), true);
    assert.equal(await page.evaluate(() => document.body.classList.contains('gp-one-kid')), false, 'two children: no class');
    assert.equal(await page.locator('#gp-kids .gp-kid').count() > 0, true, 'two children: picker chips');
    const band = await page.evaluate(() => {
      const top = document.querySelector('.gp-top').getBoundingClientRect(), brand = document.querySelector('.gp-top .brand').getBoundingClientRect();
      return { height: top.height, brandCenter: brand.left + brand.width / 2, width: innerWidth, border: getComputedStyle(document.querySelector('.gp-top')).borderBottomWidth };
    });
    assert.equal(band.height, 56);
    assert.equal(band.border, '0px');
    assert.ok(Math.abs(band.brandCenter - band.width / 2) < 2, 'logo is centred');
    await overrideHome(page, body => ({ ...body, links: body.links.slice(0, 1) }));
    await page.waitForFunction(() => document.body.classList.contains('gp-one-kid'));
    assert.equal(await page.locator('.gp-top').isVisible(), true, 'band stays with one child');
    assert.equal(await page.locator('.gp-top .brand').isVisible(), true);
    assert.equal(await page.locator('#gp-kids').evaluate(node => node.childElementCount), 0, 'picker is empty');
  });
});

test('phone-width screen keeps the logo band with one child too', async () => {
  await withPortal(async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 800 });
    await overrideHome(page, body => ({ ...body, links: body.links.slice(0, 1) }));
    await page.waitForFunction(() => document.body.classList.contains('gp-one-kid'));
    assert.equal(await page.locator('.gp-top').isVisible(), true, 'phone keeps the logo band');
  });
});

const hashOf = page => page.evaluate(() => location.hash);
const visibleSecs = page => page.evaluate(() => [...document.querySelectorAll('.gp-sec')].filter(sec => getComputedStyle(sec).visibility === 'visible').map(sec => sec.querySelector('.gp-in').id));
const inboxReady = page => page.waitForFunction(() => document.querySelector('.gp-dots [data-guardian-tab="messages"] .gp-count'));
// after a click on a dot or arrow the heading of the new spread takes focus (a moment later); arrow keys only turn pages while no button has focus
const headingFocused = page => page.waitForFunction(() => document.activeElement && document.activeElement.tagName === 'H3');

test('book: PC shows the book nav and no left rail; a phone shows the dock and no book nav', async () => {
  await withPortal(async ({ page }) => {
    assert.equal(await page.locator('.gp-rail').count(), 0);
    assert.equal(await page.locator('.gp-book-nav').isVisible(), true);
    assert.equal(await page.locator('.gp-dock').isVisible(), false);
    assert.equal(await page.locator('.gp-book-hint').isVisible(), true);
  });
  await withPortal(async ({ page }) => {
    assert.equal(await page.locator('.gp-dock').isVisible(), true);
    assert.equal(await page.locator('.gp-book-nav').isVisible(), false);
    assert.equal(await page.locator('.gp-gutter').isVisible(), false);
    assert.equal(await page.locator('.gp-fold').first().isVisible(), false);
  }, { width: 390 });
});

test('book: every spread has a left and a right page side by side, one spread visible at a time', async () => {
  await withPortal(async ({ page }) => {
    for (const tab of ['home', 'records', 'messages', 'notices', 'me']) {
      await page.locator(`.gp-dots [data-guardian-tab="${tab}"]`).click();
      await page.waitForFunction(name => location.hash === '#' + name, tab);
      const rect = await page.evaluate(() => {
        const sec = document.querySelector('.gp-sec.is-open');
        const l = sec.querySelector('.gp-pl').getBoundingClientRect(), r = sec.querySelector('.gp-pr').getBoundingClientRect();
        return { lt: l.top, rt: r.top, lr: l.right, rl: r.left, lw: l.width, rw: r.width, count: document.querySelectorAll('.gp-sec.is-open').length };
      });
      assert.equal(rect.lt, rect.rt, tab + ': same top');
      assert.ok(rect.lr <= rect.rl + 1, tab + ': left page ends where right page begins');
      assert.ok(rect.lw > 360 && rect.rw > 360, tab + ': pages are wide enough');
      assert.equal(rect.count, 1);
      assert.equal((await visibleSecs(page)).length, 1, tab + ': only one spread visible');
    }
  });
});

test('book: arrow key, arrows and dots turn the pages; the ends disable the arrows; labels name the destination', async () => {
  await withPortal(async ({ page }) => {
    await inboxReady(page);
    await page.locator('.gp-dots [data-guardian-tab="home"]').click();
    const prev = page.locator('.gp-turn.prev'), next = page.locator('.gp-turn.next');
    assert.equal(await prev.isDisabled(), true, 'first page: no previous');
    assert.equal(await prev.getAttribute('aria-label'), '이전 장');
    assert.equal(await next.getAttribute('aria-label'), '다음 장: 주간 기록');
    await headingFocused(page);
    await page.keyboard.press('ArrowRight');
    assert.equal(await hashOf(page), '#records');
    assert.deepEqual(await visibleSecs(page), ['records-panel']);
    assert.equal(await prev.getAttribute('aria-label'), '이전 장: 홈');
    await next.click();
    assert.equal(await hashOf(page), '#messages');
    assert.equal(await next.getAttribute('aria-label'), '다음 장: 가정통신문');
    await page.locator('.gp-dots [data-guardian-tab="notices"]').click();
    assert.equal(await hashOf(page), '#notices');
    assert.equal(await page.locator('.gp-dots [data-guardian-tab="notices"]').getAttribute('aria-current'), 'true');
    assert.equal((await page.locator('.gp-dots-now').innerText()).replace(/\s+/g, ' ').trim(), '04 가정통신문');
    await next.click();
    assert.equal(await hashOf(page), '#me');
    assert.equal(await next.isDisabled(), false, 'last page on PC: next closes the book (back cover)');
    assert.equal(await next.getAttribute('aria-label'), '다음 장: 뒤표지(책 덮기)');
    await headingFocused(page);
    await page.keyboard.press('ArrowRight');
    assert.equal(await hashOf(page), '#me', 'the arrow key closes the book on the last page');
    assert.equal(await page.locator('#gp-back').count(), 1);
    assert.equal(await next.isDisabled(), true, 'closed book: no next');
    await page.keyboard.press('ArrowLeft');
    assert.equal(await page.locator('#gp-back').count(), 0, 'the left arrow key opens it again');
    assert.equal(await hashOf(page), '#me');
    await headingFocused(page);
    await page.keyboard.press('ArrowLeft');
    assert.equal(await hashOf(page), '#notices');
    // a focused text field keeps its own arrow keys
    await page.locator('.gp-dots [data-guardian-tab="me"]').click();
    await headingFocused(page);
    await page.locator('#accept-invite-form input').focus();
    await page.keyboard.press('ArrowLeft');
    assert.equal(await hashOf(page), '#me');
  });
});

test('book: the messages and notices dots carry the number of things to check', async () => {
  await withPortal(async ({ page }) => {
    await inboxReady(page);
    assert.equal((await page.locator('.gp-dots [data-guardian-tab="messages"] .gp-count').innerText()).trim(), '1');
    assert.equal((await page.locator('.gp-dots [data-guardian-tab="notices"] .gp-count').innerText()).trim(), '8');
    assert.equal(await page.locator('.gp-dots [data-guardian-tab="home"] .gp-count').count(), 0);
  });
});

test('book: scroll the right page to its end, then one more wheel turns the page; before the end it does not', async () => {
  await withPortal(async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 640 });
    await inboxReady(page);
    await page.locator('.gp-dots [data-guardian-tab="notices"]').click();
    await page.waitForTimeout(900);
    const right = page.locator('#notices-panel .gp-pr');
    const box = await right.boundingBox();
    assert.ok(await right.evaluate(node => node.scrollHeight > node.clientHeight + 40), 'the right page overflows at this height');
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
    await page.mouse.wheel(0, 120);
    await page.waitForTimeout(300);
    assert.equal(await hashOf(page), '#notices', 'not at the end yet');
    assert.ok(await right.evaluate(node => node.scrollTop > 0), 'the page scrolled instead');
    await right.evaluate(node => { node.scrollTop = node.scrollHeight; });
    await page.waitForTimeout(500);
    await page.mouse.wheel(0, 120);
    await page.waitForFunction(() => location.hash === '#me');
    assert.deepEqual(await page.evaluate(() => [...document.querySelectorAll('#me-panel .gp-pl, #me-panel .gp-pr')].map(node => node.scrollTop)), [0, 0], 'a new spread starts at the top');
  });
});

test('book: wheel over the desk outside the book follows the right page', async () => {
  await withPortal(async ({ page }) => {
    await inboxReady(page);
    await page.locator('.gp-dots [data-guardian-tab="home"]').click();
    await page.waitForTimeout(900);
    await page.locator('#home-panel .gp-pr').evaluate(node => { node.scrollTop = node.scrollHeight; });
    await page.waitForTimeout(400);
    await page.mouse.move(20, 400);
    await page.mouse.wheel(0, 120);
    await page.waitForFunction(() => location.hash === '#records');
  });
});

test('phone: the home page orders the head, stats, the to-do card, then the latest message; messages keep head, guide, list', async () => {
  await withPortal(async ({ page }) => {
    await page.waitForFunction(() => document.querySelector('.gp-dock [data-guardian-tab="messages"] .gp-count'));
    await page.locator('.gp-dock [data-guardian-tab="home"]').click();
    await page.waitForFunction(() => location.hash === '#home');
    const tops = (page, selectors) => page.evaluate(list => list.map(selector => document.querySelector(selector).getBoundingClientRect().top), selectors);
    const order = await tops(page, ['#home-panel .gp-head', '#home-panel .gp-stats', '#home-panel .gp-todo', '#home-panel .gp-latest']);
    assert.deepEqual([...order].sort((a, b) => a - b), order, 'head, stats, to-do, latest message');
    await page.locator('.gp-dock [data-guardian-tab="messages"]').click();
    await page.waitForFunction(() => location.hash === '#messages');
    const msg = await tops(page, ['#messages-panel .gp-head', '#messages-panel .gp-guide', '#messages-panel .gp-list']);
    assert.deepEqual([...msg].sort((a, b) => a - b), msg);
    assert.equal(await page.locator('.gp-leaf, #gp-cover').count(), 0);
  }, { width: 390 });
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

// ---------------------------------------------------------------- GBOOK-2: page turn and cover

const leafGone = page => page.waitForFunction(() => !document.querySelector('.gp-leaf'), null, { timeout: 1500 });

test('turn: the next arrow makes a .gp-leaf without ids that is gone within a second, leaving one visible spread', async () => {
  await withPortal(async ({ page }) => {
    await inboxReady(page);
    await page.locator('.gp-dots [data-guardian-tab="home"]').click();
    await leafGone(page);
    await page.locator('.gp-turn.next').click();
    await page.waitForSelector('.gp-leaf');
    const mid = await page.evaluate(() => ({
      ids: document.querySelectorAll('.gp-leaf [id]').length,
      inert: document.querySelector('.gp-leaf').inert,
      hidden: document.querySelector('.gp-leaf').getAttribute('aria-hidden'),
      dupIds: [...document.querySelectorAll('[id]')].map(node => node.id).filter((id, index, all) => all.indexOf(id) !== index),
    }));
    assert.equal(mid.ids, 0, 'no id inside the leaf');
    assert.equal(mid.inert, true);
    assert.equal(mid.hidden, 'true');
    assert.deepEqual(mid.dupIds, [], 'no id twice');
    // 휘어 넘어가는 장: 제본선부터 이어 붙인 세로 띠 6개, 띠마다 앞면·뒷면
    assert.equal(await page.locator('.gp-leaf .gp-strip').count(), 6);
    assert.equal(await page.locator('.gp-leaf .gp-face.f-front').count(), 6);
    assert.equal(await page.locator('.gp-leaf .gp-face.f-back').count(), 6);
    await leafGone(page);
    assert.equal(await page.locator('.gp-floor, .gp-cast').count(), 0, 'shadows removed with the leaf');
    assert.equal(await hashOf(page), '#records');
    assert.deepEqual(await visibleSecs(page), ['records-panel']);
    assert.equal(await page.evaluate(() => document.querySelector('.gp-sec.is-open').style.clipPath), '', 'clip removed');
  }, { motion: true });
});

test('turn: pressing next again during a turn finishes it and starts the next; at most one leaf; ends two pages later', async () => {
  await withPortal(async ({ page }) => {
    await inboxReady(page);
    await page.locator('.gp-dots [data-guardian-tab="home"]').click();
    await leafGone(page);
    await page.locator('.gp-turn.next').click();
    await page.waitForSelector('.gp-leaf');
    await page.locator('.gp-turn.next').click();
    assert.ok(await page.locator('.gp-leaf').count() <= 1);
    await leafGone(page);
    assert.equal(await hashOf(page), '#messages');
    assert.deepEqual(await visibleSecs(page), ['messages-panel']);
  }, { motion: true });
});

test('turn: a dot three pages away riffles three leaves one after another; going back mirrors it', async () => {
  await withPortal(async ({ page }) => {
    await inboxReady(page);
    await page.locator('.gp-dots [data-guardian-tab="home"]').click();
    await leafGone(page);
    await page.locator('.gp-dots [data-guardian-tab="notices"]').click();
    await page.waitForSelector('.gp-leaf.dir-fwd');
    assert.equal(await page.locator('.gp-flips > .gp-leaf').count(), 3, 'one leaf per page passed (home → notices is three)');
    assert.equal(await page.locator('.gp-flips [id]').count(), 0);
    await leafGone(page);
    assert.equal(await hashOf(page), '#notices');
    await page.locator('.gp-turn.prev').click();
    await page.waitForSelector('.gp-leaf.dir-back');
    await leafGone(page);
    assert.equal(await hashOf(page), '#messages');
  }, { motion: true });
});

test('reduced motion: no leaf and no cover; pages change at once', async () => {
  await withPortal(async ({ page }) => {
    await inboxReady(page);
    assert.equal(await page.locator('#gp-cover').count(), 0);
    await page.locator('.gp-turn.next').click();
    assert.equal(await page.locator('.gp-leaf').count(), 0);
    assert.equal(await hashOf(page), '#messages', 'the page starts on 주간 기록 (#records), so next is 메시지');
    assert.deepEqual(await visibleSecs(page), ['messages-panel']);
  }, { cover: true });
});

test('cover: shows on first open, goes away by itself, does not come back after a reload in the same tab', async () => {
  await withPortal(async ({ page }) => {
    await page.waitForSelector('#gp-cover');
    assert.equal(await page.locator('#gp-cover').getAttribute('aria-hidden'), 'true');
    assert.equal(await page.evaluate(() => document.getElementById('portal-content').inert), true, 'portal is inert while the cover is up');
    // 레퍼런스 속도: 내려앉기 0.45초 + 멈춤 0.3초 + 열림 1.7초 = 약 2.45초. 그 전에는 아직 열리는 중이다.
    await page.waitForTimeout(1500);
    assert.equal(await page.locator('#gp-cover').count(), 1, 'still opening at 1.5s');
    await page.waitForFunction(() => !document.querySelector('#gp-cover'), null, { timeout: 2500 });
    assert.equal(await page.evaluate(() => document.getElementById('portal-content').inert), false);
    assert.equal(await page.evaluate(() => document.getElementById('portal-content').classList.contains('gp-opening')), false);
    assert.equal(await page.evaluate(() => sessionStorage.getItem('gp-cover-seen')), '1');
    await page.reload();
    await page.locator('[data-sl-block]').first().waitFor({ state: 'visible', timeout: 15000 });
    assert.equal(await page.locator('#gp-cover').count(), 0);
  }, { motion: true, cover: true });
});

test('cover: a click skips it at once; the guardian name is shown as plain text', async () => {
  await withPortal(async ({ page }) => {
    await page.waitForFunction(() => !document.querySelector('#gp-cover'), null, { timeout: 4000 });
    await page.evaluate(() => sessionStorage.clear());
    await overrideHome(page, body => ({ ...body, guardian: { ...body.guardian, name: '<b>박민수</b>' } }));
    await page.waitForSelector('#gp-cover');
    assert.equal(await page.locator('#gp-cover .gp-cover-out b').count(), 0, 'no real tag');
    assert.equal(await page.locator('#gp-cover .gp-cover-name').innerText(), '<b>박민수</b>님의 배움 책');
    assert.equal(await page.locator('#gp-cover [id]').count(), 0, 'the inside page copy has no ids');
    await page.mouse.click(300, 400);
    await page.waitForFunction(() => !document.querySelector('#gp-cover'), null, { timeout: 500 });
    assert.equal(await page.evaluate(() => document.getElementById('portal-content').inert), false);
    // logging out forgets that the cover was seen
    await page.locator('.gp-dots [data-guardian-tab="me"]').click();
    await page.locator('#logout').click();
    await page.waitForFunction(() => document.getElementById('portal-content').hidden);
    assert.equal(await page.evaluate(() => sessionStorage.getItem('gp-cover-seen')), null);
  }, { motion: true, cover: true });
});

test('phone: changing pages makes no leaf and no cover appears', async () => {
  await withPortal(async ({ page }) => {
    await page.waitForFunction(() => document.querySelector('.gp-dock [data-guardian-tab="messages"] .gp-count'));
    assert.equal(await page.locator('#gp-cover').count(), 0);
    await page.locator('.gp-dock [data-guardian-tab="messages"]').click();
    await page.waitForTimeout(150);
    assert.equal(await page.locator('.gp-leaf').count(), 0);
    assert.equal(await hashOf(page), '#messages');
  }, { width: 390, motion: true, cover: true });
});

test('back cover: one more turn after the last page closes the book; the left arrow, Esc or a button opens it again', async () => {
  await withPortal(async ({ page }) => {
    await inboxReady(page);
    await page.locator('.gp-dots [data-guardian-tab="me"]').click();
    await leafGone(page);
    assert.equal(await page.locator('.gp-turn.next').isDisabled(), false, 'next is the back cover on PC');
    assert.equal(await page.locator('.gp-turn.next').getAttribute('aria-label'), '다음 장: 뒤표지(책 덮기)');
    await page.locator('.gp-turn.next').click();
    await page.waitForSelector('#gp-back .gp-end-text');
    assert.equal(await page.evaluate(() => document.activeElement.textContent), '마지막 장까지 넘기셨어요');
    assert.equal(await page.evaluate(() => document.getElementById('gp-deck').inert), true, 'the hidden book cannot take focus');
    assert.equal(await page.locator('.gp-turn.next').isDisabled(), true);
    assert.equal(await page.locator('#gp-back [id]').count(), 0, 'only the wrapper has an id');
    assert.equal(await hashOf(page), '#me');
    await page.keyboard.press('Escape');
    await page.waitForFunction(() => !document.getElementById('gp-back'), null, { timeout: 1500 });
    assert.equal(await page.evaluate(() => document.getElementById('gp-deck').inert), false);
    assert.deepEqual(await visibleSecs(page), ['me-panel']);
    // 다시 덮고, '첫 장(홈)부터 다시 보기'로 펴면 홈까지 넘어간다
    await page.keyboard.press('ArrowRight');
    await page.waitForSelector('#gp-back .gp-end-text');
    await page.waitForTimeout(1200);
    await page.getByRole('button', { name: '첫 장(홈)부터 다시 보기' }).click();
    await page.waitForFunction(() => !document.getElementById('gp-back'), null, { timeout: 1500 });
    await leafGone(page);
    await page.waitForFunction(() => location.hash === '#home');
    assert.deepEqual(await visibleSecs(page), ['home-panel']);
  }, { motion: true });
});

test('back cover: reduced motion closes and opens at once; phones have no back cover', async () => {
  await withPortal(async ({ page }) => {
    await inboxReady(page);
    await page.locator('.gp-dots [data-guardian-tab="me"]').click();
    await page.locator('.gp-turn.next').click();
    assert.equal(await page.locator('#gp-back').count(), 1);
    await page.locator('.gp-turn.prev').click();
    assert.equal(await page.locator('#gp-back').count(), 0);
    assert.deepEqual(await visibleSecs(page), ['me-panel']);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.locator('.gp-dock [data-guardian-tab="me"]').click();
    assert.equal(await page.locator('.gp-turn.next').isDisabled(), true);
  });
});

test('drag: pulling the outer edge of the right page past half turns it; letting go early puts it back', async () => {
  await withPortal(async ({ page }) => {
    await inboxReady(page);
    await page.locator('.gp-dots [data-guardian-tab="home"]').click();
    await leafGone(page);
    const box = await page.locator('#gp-deck').boundingBox();
    const y = box.y + box.height * .5, edge = box.x + box.width - 20;
    // 조금만 끌고 놓으면 제자리
    await page.mouse.move(edge, y);
    await page.mouse.down();
    await page.mouse.move(edge - 60, y, { steps: 4 });
    assert.equal(await page.locator('.gp-leaf').count(), 1, 'the leaf follows the hand');
    await page.waitForTimeout(200);          // 손을 멈췄다가 놓는다(빠르게 밀어 던지기가 아님)
    await page.mouse.up();
    await leafGone(page);
    assert.equal(await hashOf(page), '#home');
    assert.deepEqual(await visibleSecs(page), ['home-panel']);
    // 절반을 넘겨 끌고 놓으면 넘어간다
    await page.waitForTimeout(450);
    await page.mouse.move(edge, y);
    await page.mouse.down();
    await page.mouse.move(box.x + box.width * .3, y, { steps: 8 });
    await page.mouse.up();
    await leafGone(page);
    assert.equal(await hashOf(page), '#records');
    assert.deepEqual(await visibleSecs(page), ['records-panel']);
  }, { motion: true });
});

// ---------------------------------------------------------------- 책상 나뭇잎 그림자, 글꼴

const deskShadow = page => page.evaluate(() => {
  const style = getComputedStyle(document.querySelector('.portal-content'), '::before');
  return { name: style.animationName, state: style.animationPlayState, image: style.backgroundImage.startsWith('url(') };
});

test('desk: the leaf shadows drift slowly on PC, pause while a page turns, and stay still with reduced motion', async () => {
  await withPortal(async ({ page }) => {
    await inboxReady(page);
    await leafGone(page);
    assert.deepEqual(await deskShadow(page), { name: 'gp-drift', state: 'running', image: true });
    await page.locator('.gp-turn.next').click();
    await page.waitForSelector('.gp-leaf');
    assert.equal((await deskShadow(page)).state, 'paused', 'paused during the turn');
    await leafGone(page);
    assert.equal((await deskShadow(page)).state, 'running', 'moves again afterwards');
  }, { motion: true });
  await withPortal(async ({ page }) => {
    await inboxReady(page);
    const still = await deskShadow(page);
    assert.equal(still.name, 'none');
    assert.equal(still.image, true, 'the shadows are still there, only not moving');
  });
});

test('fonts: body text uses IBM Plex Sans KR and headings Gowun Batang, both served from this site', async () => {
  await withPortal(async ({ page }) => {
    await inboxReady(page);
    await page.evaluate(() => document.fonts.ready);
    const fonts = await page.evaluate(() => ({
      body: getComputedStyle(document.body).fontFamily,
      head: getComputedStyle(document.querySelector('.gp-sec.is-open .gp-head h3')).fontFamily,
      loaded: [...document.fonts].filter(face => face.status === 'loaded').map(face => face.family.replace(/"/g, '')),
    }));
    assert.match(fonts.body, /^"?IBM Plex Sans KR"?,/);
    assert.match(fonts.head, /^"?Gowun Batang"?,/);
    assert.ok(fonts.loaded.includes('IBM Plex Sans KR') && fonts.loaded.includes('Gowun Batang'), 'both fonts loaded');
  });
  const css = fs.readFileSync(path.join(root, 'cloud/site/guardian-fonts.css'), 'utf8');
  const urls = [...css.matchAll(/url\(([^)]+)\)/g)].map(match => match[1]);
  assert.ok(urls.length > 0);
  for (const url of urls) {
    assert.match(url, /^\/vendor\/fonts\/(gowun-batang|ibm-plex-sans-kr)\/[\w.-]+\.woff2$/);
    assert.ok(fs.existsSync(path.join(root, 'cloud/site', url)), url);
  }
  assert.match(css, /SIL OPEN FONT LICENSE Version 1\.1/, 'the licence text ships with the fonts');
});
