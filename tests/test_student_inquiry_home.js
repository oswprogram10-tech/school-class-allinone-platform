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
        if (options.inquiryError) return response(503, { error: '탐구 조회 실패' });
        return response(200, { activities: options.inquiry || [] });
      }
      return response(404, { error: 'not found' });
    },
  });
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../학생용_프로그램/essay.js'), 'utf8'), context);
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
