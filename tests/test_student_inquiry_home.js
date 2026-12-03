// A10: synthetic UI checks for assigned inquiry cards on the student home.
// These run the real essay.js controller with a small DOM and no network.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

class Element {
  constructor(tag) {
    this.tagName = tag.toUpperCase();
    this.children = [];
    this.value = '';
    this.textContent = '';
    this.disabled = false;
    this.dataset = {};
    this.style = {};
    this.hidden = false;
    this.className = '';
  }
  append(...nodes) { nodes.forEach(n => { if (n && typeof n === 'object') n.parentElement = this; this.children.push(n); }); }
  replaceChildren(...nodes) { this.children = []; this.append(...nodes); }
  setAttribute(k, v) { this[k] = v; }
  getAttribute(k) { return this[k]; }
  focus() {}
  querySelector(sel) {
    const match = sel.toUpperCase();
    const search = (node) => {
      for (const child of node.children) {
        if (child instanceof Element) {
          if (child.tagName === match || (sel.startsWith('.') && (child.className || '').split(' ').includes(sel.slice(1)))) return child;
          const found = search(child);
          if (found) return found;
        }
      }
      return null;
    };
    return search(this);
  }
}

function all(root) {
  return [root, ...root.children.filter(n => n instanceof Element).flatMap(all)];
}

function response(status, payload) {
  return { ok: status >= 200 && status < 300, status, json: async () => payload };
}

function flush() {
  return new Promise(resolve => setImmediate(resolve));
}

function homeHarness(options = {}) {
  const elements = {};
  ['workspace', 'notice', 'auth', 'identity', 'logout', 'login-form', 'register-form', 'recovery-form'].forEach(id => {
    elements[id] = new Element('div');
    elements[id].append(new Element('button'));
  });
  const assigned = [];
  const requests = [];
  let inquiryCalls = 0;
  const context = vm.createContext({
    console,
    document: {
      body: { dataset: { role: 'student' }, classList: { add() {}, remove() {}, toggle() {} }, append() {} },
      getElementById: id => elements[id] || null,
      createElement: tag => new Element(tag),
      createTextNode: text => { const e = new Element('span'); e.textContent = text; return e; },
    },
    window: {
      addEventListener() {},
      removeEventListener() {},
      location: { assign(href) { assigned.push(href); }, reload() {} },
    },
    location: { search: '', reload() {}, assign(href) { assigned.push(href); } },
    confirm: () => true,
    appConfirm: async () => true,
    appAlert() {},
    appPrompt: async (_message, options) => options?.value ?? '',
    crypto: { randomUUID: require('node:crypto').randomUUID },
    setTimeout: () => 0,
    clearTimeout() {},
    setInterval: () => 0,
    clearInterval() {},
    FormData: class { constructor() {} },
    fetch: async (url) => {
      requests.push(url);
      if (url.includes('/api/essay/session')) return response(401, { error: 'login' });
      if (url.includes('/api/essay/general-tasks')) return response(200, options.tasks || []);
      if (url.includes('/api/games/participation')) return response(200, { games: options.games || [] });
      if (url.includes('/api/inquiry/student-activities')) {
        inquiryCalls += 1;
        if (options.inquiryError || (options.inquiryErrorOnce && inquiryCalls === 1)) return response(503, { error: '탐구 조회 실패' });
        return response(200, { activities: options.inquiry || [] });
      }
      return response(404, { error: 'not found' });
    },
  });
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../학생용_프로그램/essay.js'), 'utf8'), context);
  // Then essay-student-home.js (studentHome()), as in the bundle (plan 5-3).
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../학생용_프로그램/essay-student-home.js'), 'utf8'), context);
  return { context, elements, assigned, requests };
}

async function openHome(options) {
  const harness = homeHarness(options);
  await flush();
  vm.runInContext(`user={id:'s1'};assignments=${JSON.stringify(options.assignments || [])};`, harness.context);
  vm.runInContext("studentHome($('workspace'))", harness.context);
  await flush();
  await flush();
  return harness;
}

function cardsOf(harness) {
  return all(harness.elements.workspace).filter(node => node.className === 'student-activity-card');
}
function inquiryCards(harness) {
  return cardsOf(harness).filter(card => card.dataset.activityKind === 'inquiry');
}
function selectOf(harness) {
  return all(harness.elements.workspace).find(node => node.tagName === 'SELECT');
}
function byClass(harness, className) {
  return all(harness.elements.workspace).filter(node => node.className === className);
}

test('A10 inquiry cards show real state, filters, no due date, and a code-free direct link', async () => {
  const h = await openHome({
    tasks: [{ id: 't1', title: '일반 과제', record: { status: 'assigned' }, due_at: null }],
    games: [{ id: 'g1', title: '학급 게임' }],
    inquiry: [
      { id: 'act-progress', class_id: 'c1', title: '진행 중 탐구', status: 'in_progress', due_at: '2099-12-31T00:00:00Z' },
      { id: 'act-paused', class_id: 'c1', title: '멈춘 탐구', status: 'paused' },
      { id: 'act-finished', class_id: 'c1', title: '끝난 탐구', status: 'finished' },
      { id: 'act-waiting', class_id: 'c1', title: '시작 전 탐구', status: 'waiting' },
    ],
  });

  assert.equal(inquiryCards(h).length, 4);
  assert.equal(cardsOf(h).length, 6);

  const progress = inquiryCards(h).find(card => card.dataset.activityId === 's1:inquiry:act-progress');
  const paused = inquiryCards(h).find(card => card.dataset.activityId === 's1:inquiry:act-paused');
  const finished = inquiryCards(h).find(card => card.dataset.activityId === 's1:inquiry:act-finished');
  const waiting = inquiryCards(h).find(card => card.dataset.activityId === 's1:inquiry:act-waiting');
  assert.match(all(progress).find(n => n.textContent === '지금 참여할 수 있어요').className, /student-activity-state/);
  assert.ok(all(paused).some(n => n.textContent === '일시 정지된 활동이에요'));
  assert.ok(all(finished).some(n => n.textContent === '끝난 활동이에요'));
  assert.ok(all(waiting).some(n => n.textContent === '아직 시작하지 않았어요'));
  for (const card of inquiryCards(h)) {
    assert.equal(all(card).filter(n => n.className === 'student-activity-due').length, 0);
  }

  const direct = all(progress).find(n => n.tagName === 'BUTTON' && n.textContent === '탐구실 바로 열기');

  const select = selectOf(h);
  select.value = 'now';
  select.onchange();
  let nowKinds = inquiryCards(h).map(card => card.dataset.activityId);
  assert.deepEqual(nowKinds, ['s1:inquiry:act-progress']);

  select.value = 'done';
  select.onchange();
  assert.equal(inquiryCards(h).length, 0, 'activity status must not imply student completion');

  select.value = 'all';
  select.onchange();
  assert.equal(inquiryCards(h).length, 4);

  await direct.onclick();
  assert.deepEqual(h.assigned, ['inquiry.html?activity_id=act-progress']);
  assert.ok(!h.assigned[0].includes('code='));
});

test('A10 one card per activity even when the response repeats an activity', async () => {
  const card = { id: 'act-dup', class_id: 'c1', title: '중복 탐구', status: 'in_progress' };
  const h = await openHome({ inquiry: [card, { ...card, title: '중복 탐구 두 번째' }] });
  assert.equal(inquiryCards(h).length, 1);
  assert.ok(all(inquiryCards(h)[0]).some(n => n.textContent === '중복 탐구'));
});

test('A10 inquiry failure keeps other cards and is never reported as zero activities', async () => {
  const withTask = await openHome({
    tasks: [{ id: 't1', title: '일반 과제', record: { status: 'assigned' } }],
    inquiryError: true,
  });
  assert.equal(cardsOf(withTask).length, 1);
  assert.equal(inquiryCards(withTask).length, 0);
  assert.ok(byClass(withTask, 'student-activity-summary')[0].textContent.includes('일부 활동을 확인하지 못했어요'));
  assert.ok(byClass(withTask, 'student-activity-warning')[0].textContent.includes('탐구 활동 정보를 확인하지 못했어요'));

  const emptyWithError = await openHome({ inquiryError: true });
  assert.equal(cardsOf(emptyWithError).length, 0);
  assert.equal(byClass(emptyWithError, 'student-activity-empty')[0].textContent, '확인된 활동이 없어요.');
  assert.ok(byClass(emptyWithError, 'student-activity-warning')[0].textContent.includes('탐구 활동 정보를 확인하지 못했어요'));

  const emptyClean = await openHome({});
  assert.equal(byClass(emptyClean, 'student-activity-empty')[0].textContent, '아직 배정된 활동이 없어요.');
  assert.equal(byClass(emptyClean, 'student-activity-warning').length, 0);
});

test('Student home: tasks and together activities are drawn in separate groups', async () => {
  const h = await openHome({
    assignments: [{ id: 'a1', title: '평가 과제', submission_status: 'draft', state: 'active' }],
    games: [{ id: 'g1', title: '학급 게임' }],
    inquiry: [{ id: 'act-progress', title: '진행 중 탐구', status: 'in_progress' }],
  });
  const groups = byClass(h, 'student-activity-group');
  assert.deepEqual(groups.map(group => group.dataset.group), ['tasks', 'together']);

  const cardsIn = group => all(group).filter(node => node.className === 'student-activity-card');
  assert.deepEqual(cardsIn(groups[0]).map(card => card.dataset.activityKind), ['assignment']);
  assert.equal(cardsIn(groups[1]).length, 2);
  assert.ok(cardsIn(groups[1]).some(card => card.dataset.activityKind === 'game'));
  assert.ok(cardsIn(groups[1]).some(card => card.dataset.activityKind === 'inquiry'));

  assert.equal(groups[0].children[0].className, 'student-activity-group-title');
  assert.equal(groups[0].children[0].textContent, '해야 할 과제');
  assert.equal(groups[1].children[0].textContent, '함께 하는 활동');
  const list = byClass(h, 'student-activity-list')[0];
  assert.equal(list.children[0], groups[0], 'the tasks group is drawn first');
});

test('Student home: only pending tasks are emphasized', async () => {
  const h = await openHome({
    assignments: [
      { id: 'a-pending', title: '아직 안 한 과제', submission_status: 'draft', state: 'active' },
      { id: 'a-submitted', title: '제출한 과제', submission_status: 'submitted', state: 'active' },
    ],
    games: [{ id: 'g1', title: '학급 게임' }],
  });
  const cards = cardsOf(h);
  const pending = cards.find(card => card.dataset.assignmentId === 'a-pending');
  const submitted = cards.find(card => card.dataset.assignmentId === 'a-submitted');
  const game = cards.find(card => card.dataset.activityKind === 'game');
  assert.equal(pending.dataset.activityEmphasis, 'primary');
  assert.equal(submitted.dataset.activityEmphasis, undefined);
  assert.equal(game.dataset.activityEmphasis, undefined);
});

test('Student home: retry reloads activities and the warning sits above the list', async () => {
  const h = await openHome({
    tasks: [{ id: 't1', title: '일반 과제', record: { status: 'assigned' } }],
    inquiryErrorOnce: true,
    inquiry: [{ id: 'act-late', title: '늦게 확인된 탐구', status: 'in_progress' }],
  });
  const warning = byClass(h, 'student-activity-warning')[0];
  assert.ok(warning);
  assert.match(warning.textContent, /탐구 활동 정보를 확인하지 못했어요/);
  const firstGroup = byClass(h, 'student-activity-group')[0];
  assert.ok(firstGroup);
  const order = all(h.elements.workspace);
  assert.ok(order.indexOf(warning) < order.indexOf(firstGroup), 'the warning is above the first group');

  const retry = all(h.elements.workspace).find(node => node.tagName === 'BUTTON' && node.textContent === '다시 확인');
  assert.ok(retry);
  await retry.onclick();
  await flush();
  await flush();

  assert.equal(byClass(h, 'student-activity-warning').length, 0);
  assert.equal(inquiryCards(h).length, 1);
  assert.equal(inquiryCards(h)[0].dataset.activityId, 's1:inquiry:act-late');
});
