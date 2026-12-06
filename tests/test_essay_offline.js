// Tests for the student device offline store. Uses an in-memory IndexedDB
// shim and the real Web Crypto implementation; no browser, network, or real
// student data is used.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const { webcrypto } = require('node:crypto');

function clone(value) {
  if (typeof CryptoKey === 'function' && value instanceof CryptoKey) return value;
  if (Array.isArray(value)) return value.map(clone);
  if (value instanceof Uint8Array) return new Uint8Array(value);
  if (value instanceof Date) return new Date(value.getTime());
  if (value && typeof value === 'object') {
    const result = {};
    for (const [key, item] of Object.entries(value)) result[key] = clone(item);
    return result;
  }
  return value;
}

function makeIndexedDB() {
  const databases = new Map();

  function schedule(tx, run) {
    tx.pending += 1;
    queueMicrotask(() => {
      run();
      tx.pending -= 1;
      if (tx.pending === 0) scheduleComplete(tx);
    });
  }
  function scheduleComplete(tx) {
    if (tx.completed || tx.aborted) return;
    queueMicrotask(() => {
      if (tx.completed || tx.aborted || tx.pending !== 0) return;
      tx.completed = true;
      if (typeof tx.oncomplete === 'function') tx.oncomplete();
    });
  }

  class FakeStore {
    constructor(data, tx) { this.data = data; this.tx = tx; }
    put(value) {
      const request = {};
      schedule(this.tx, () => {
        this.data.set(value.id, clone(value));
        request.result = value.id;
        if (typeof request.onsuccess === 'function') request.onsuccess();
      });
      return request;
    }
    get(key) {
      const request = {};
      schedule(this.tx, () => {
        request.result = this.data.has(key) ? clone(this.data.get(key)) : undefined;
        if (typeof request.onsuccess === 'function') request.onsuccess();
      });
      return request;
    }
    getAll() {
      const request = {};
      schedule(this.tx, () => {
        request.result = Array.from(this.data.values()).map(clone);
        if (typeof request.onsuccess === 'function') request.onsuccess();
      });
      return request;
    }
    delete(key) {
      const request = {};
      schedule(this.tx, () => {
        this.data.delete(key);
        request.result = undefined;
        if (typeof request.onsuccess === 'function') request.onsuccess();
      });
      return request;
    }
    openCursor() {
      const request = {};
      const values = Array.from(this.data.values());
      let index = 0;
      const step = () => {
        schedule(this.tx, () => {
          if (index >= values.length) {
            request.result = null;
            if (typeof request.onsuccess === 'function') request.onsuccess();
            return;
          }
          const value = values[index];
          index += 1;
          request.result = {
            value: clone(value),
            delete: () => this.data.delete(value.id),
            continue: step,
          };
          if (typeof request.onsuccess === 'function') request.onsuccess();
        });
      };
      step();
      return request;
    }
  }

  class FakeDatabase {
    constructor(name) {
      this.name = name;
      this.version = 1;
      this.stores = new Map();
      this.objectStoreNames = {
        contains: name => this.stores.has(name),
      };
    }
    createObjectStore(name) {
      if (!this.stores.has(name)) this.stores.set(name, new Map());
      return this.stores.get(name);
    }
    transaction(name, mode) {
      if (!this.stores.has(name)) throw Error('missing store ' + name);
      const tx = { pending: 0, completed: false, aborted: false, mode, oncomplete: null, onerror: null, onabort: null };
      const store = new FakeStore(this.stores.get(name), tx);
      tx.objectStore = () => store;
      tx.abort = () => {
        tx.aborted = true;
        if (typeof tx.onabort === 'function') tx.onabort();
      };
      scheduleComplete(tx);
      return tx;
    }
    close() {}
  }

  return {
    databases,
    open(name, version) {
      const request = {};
      queueMicrotask(() => {
        let db = databases.get(name);
        const upgrade = !db || version > db.version;
        if (!db) {
          db = new FakeDatabase(name);
          databases.set(name, db);
        }
        request.result = db;
        if (upgrade) {
          db.version = version;
          if (typeof request.onupgradeneeded === 'function') request.onupgradeneeded();
        }
        if (typeof request.onsuccess === 'function') request.onsuccess();
      });
      return request;
    },
  };
}

function loadStore() {
  const source = fs.readFileSync(path.join(__dirname, '../학생용_프로그램/essay-offline.js'), 'utf8');
  const indexedDB = makeIndexedDB();
  const clock = { value: Date.UTC(2026, 9, 27, 9, 0, 0) };
  const dateProxy = new Proxy(Date, {
    get(target, property, receiver) {
      if (property === 'now') return () => clock.value;
      return Reflect.get(target, property, receiver);
    },
  });
  const context = vm.createContext({
    console,
    indexedDB,
    crypto: webcrypto,
    atob,
    btoa,
    TextEncoder,
    TextDecoder,
    Date: dateProxy,
    queueMicrotask,
  });
  vm.runInContext(source, context);
  return { store: vm.runInContext('EssayOffline', context), indexedDB, clock };
}

function keyText() {
  return Buffer.from(webcrypto.getRandomValues(new Uint8Array(32))).toString('base64');
}

function detail() {
  return {
    assignment: {
      id: 'assign_1', problem_id: 'prob_1', class_id: 'class_1',
      starts_at: '2026-10-20T00:00:00Z', due_at: '2026-11-01T00:00:00Z',
      allow_late: false, status: 'published', state: 'active',
      original_due_at: '2026-10-31T00:00:00Z', has_extension: true,
    },
    problem: {
      id: 'prob_1', title: '비밀 문제 제목', subject: '과학', body: '물이 증발하는 까닭을 쓰세요.',
      question_type: 'multiple_choice', char_limit: 500, hint: '온도와 관련지어 보세요.', show_hint: true,
      question_config: {
        max_score: 5,
        options: [{ id: 'o1', text: '증발' }, { id: 'o2', text: '응결' }],
        correct_option_id: 'o1', explanation: '정답 해설', acceptable_answers: ['증발'],
      },
      rubrics: [{ id: 'r1', label: '설명', max_score: 5, student_description: '설명', level_guide: { 5: '상' } }],
      learning: {
        version: 1,
        standards: [{ code: 'S1', body: '기준', review: { review_note: '교사 메모', approved: true } }],
        scaffold: { keywords: ['증발'], graphic_organizer: '도식', sentence_starters: ['왜냐하면'] },
      },
      model_answer: '예시 답안', teacher_memo: '교사 메모', author_id: 't_alice', explanation: '문제 해설',
      attachments: [{ id: 'file_1', name: 'secret.pdf' }],
    },
    answer: { id: 'ans_1', current_version: 2, submission_status: 'draft', student_id: 's1', created_at: 'x' },
    version: {
      id: 'v2', body: '내 답안', structured_answer: { selected_option_id: 'o1' }, version: 2,
      saved_at: '2026-10-27T00:00:00Z', submitted_at: null,
      media: [{ id: 'media_1', media_type: 'drawing' }],
    },
    result: { id: 'g1', scores: { r1: 5 }, feedback: '잘했어요', level: '상', total_score: 5, created_at: 'x' },
    history: [{ version: 1, body: '이전 답안' }],
    navigation: [{ assignment_id: 'assign_0', position: 0 }],
  };
}

test('draft storage still works and the database upgrades to two stores', async () => {
  const { store, indexedDB } = loadStore();
  const legacy = indexedDB.open('think-grow-drafts-v1', 1);
  legacy.onupgradeneeded = () => legacy.result.createObjectStore('drafts', { keyPath: 'id' });
  await new Promise((resolve, reject) => {
    legacy.onsuccess = resolve;
    legacy.onerror = reject;
  });
  legacy.result.close();
  await store.unlock('student_1', keyText());
  await store.put('assign_1', 'client_1', {
    body: '기기 답안', structured_answer: null, baseVersion: 0, pending: null,
    revision: 'r1', updatedAt: Date.now(),
  });
  const drafts = await store.list('assign_1');
  assert.equal(drafts.length, 1);
  assert.equal(drafts[0].body, '기기 답안');
  const db = indexedDB.databases.get('think-grow-drafts-v1');
  assert.equal(db.version, 3);
  assert.equal(db.stores.has('drafts'), true);
  assert.equal(db.stores.has('snapshots'), true);
  assert.equal(db.stores.has('courseSnapshots'), true);
  assert.equal(db.stores.has('courseFiles'), true);
  assert.equal(db.stores.has('deviceKeys'), true);
});

test('snapshot projection keeps student-safe fields and drops secrets, files, media, history', async () => {
  const { store } = loadStore();
  await store.unlock('student_1', keyText());
  const projected = store.projectAssignment(detail(), 'assign_1');
  assert.equal(projected.problem.title, '비밀 문제 제목');
  assert.equal(projected.problem.body, '물이 증발하는 까닭을 쓰세요.');
  assert.equal(projected.problem.question_config.correct_option_id, undefined);
  assert.equal(projected.problem.question_config.explanation, undefined);
  assert.equal(projected.problem.question_config.acceptable_answers, undefined);
  assert.equal(JSON.stringify(projected.problem.question_config.options), JSON.stringify([{ id: 'o1', text: '증발' }, { id: 'o2', text: '응결' }]));
  assert.equal(projected.problem.model_answer, undefined);
  assert.equal(projected.problem.teacher_memo, undefined);
  assert.equal(projected.problem.author_id, undefined);
  assert.equal(projected.problem.explanation, undefined);
  assert.equal(projected.problem.attachments, undefined);
  assert.equal(projected.problem.learning.standards[0].review, undefined);
  assert.deepEqual(Object.keys(projected.answer).sort(), ['current_version', 'submission_status']);
  assert.equal(projected.version.media, undefined);
  assert.equal(projected.result.feedback, '잘했어요');
  assert.equal(projected.history.length, 0);
  assert.equal(projected.navigation.length, 0);

  await store.cache(detail(), 'assign_1');
  const restored = await store.getSnapshot('assign_1');
  assert.equal(restored.offline, true);
  assert.equal(restored.problem.title, '비밀 문제 제목');
  assert.equal(restored.version.body, '내 답안');
  assert.equal(restored.answer.submission_status, 'draft');

  const listed = await store.listSnapshots();
  assert.equal(listed.length, 1);
  assert.equal(listed[0].assignmentId, 'assign_1');
  assert.equal(listed[0].title, '비밀 문제 제목');
  assert.equal(listed[0].corrupt, false);
});

test('raw IndexedDB records are ciphertext, not plaintext assignment text', async () => {
  const { store, indexedDB } = loadStore();
  await store.unlock('student_1', keyText());
  await store.cache(detail(), 'assign_1');
  const records = Array.from(indexedDB.databases.get('think-grow-drafts-v1').stores.get('snapshots').values());
  assert.equal(records.length, 1);
  const serialized = JSON.stringify(records[0]);
  assert.equal(serialized.includes('비밀 문제 제목'), false);
  assert.equal(serialized.includes('내 답안'), false);
  assert.equal(serialized.includes('정답 해설'), false);
  assert.equal(records[0].owner, 'student_1');
  assert.equal(records[0].expiresAt > records[0].savedAt, true);
});

test('snapshots are isolated by owner and survive lock/unlock for the same owner', async () => {
  const { store } = loadStore();
  const key = keyText();
  await store.unlock('student_1', key);
  await store.cache(detail(), 'assign_1');
  store.lock();
  await store.unlock('student_2', key);
  assert.equal(await store.getSnapshot('assign_1'), null);
  assert.equal((await store.listSnapshots()).length, 0);
  await store.removeSnapshot('assign_1');
  store.lock();
  await store.unlock('student_1', key);
  const restored = await store.getSnapshot('assign_1');
  assert.equal(restored.problem.title, '비밀 문제 제목');
});

test('snapshot expires after the seven-day TTL and is removed from the device', async () => {
  const { store, indexedDB, clock } = loadStore();
  await store.unlock('student_1', keyText());
  await store.cache(detail(), 'assign_1');
  const savedAt = clock.value;
  clock.value = savedAt + store.snapshotTtlMs - 1;
  assert.notEqual(await store.getSnapshot('assign_1'), null);
  clock.value = savedAt + store.snapshotTtlMs + 1;
  assert.equal(await store.getSnapshot('assign_1'), null);
  assert.equal((await store.listSnapshots()).length, 0);
  const records = indexedDB.databases.get('think-grow-drafts-v1').stores.get('snapshots');
  assert.equal(records.size, 0);
});

test('explicit deletion and logout clearing remove snapshots without touching server data', async () => {
  const { store, indexedDB } = loadStore();
  await store.unlock('student_1', keyText());
  await store.cache(detail(), 'assign_1');
  await store.put('assign_1', 'client_1', {
    body: '초안', structured_answer: null, baseVersion: 0, pending: null,
    revision: 'r1', updatedAt: Date.now(),
  });
  await store.removeSnapshot('assign_1');
  assert.equal(await store.getSnapshot('assign_1'), null);
  assert.equal((await store.list('assign_1')).length, 1);
  await store.cache(detail(), 'assign_1');
  await store.clear();
  assert.equal(await store.getSnapshot('assign_1'), null);
  assert.equal((await store.list('assign_1')).length, 0);
  assert.equal(indexedDB.databases.get('think-grow-drafts-v1').stores.get('snapshots').size, 0);
  assert.equal(indexedDB.databases.get('think-grow-drafts-v1').stores.get('drafts').size, 0);
});

test('a different key cannot decrypt an existing snapshot', async () => {
  const { store } = loadStore();
  await store.unlock('student_1', keyText());
  await store.cache(detail(), 'assign_1');
  store.lock();
  await store.unlock('student_1', keyText());
  await assert.rejects(() => store.getSnapshot('assign_1'), /해독하지 못했습니다/);
});

test('oversized snapshots are rejected before they are written', async () => {
  const { store, indexedDB } = loadStore();
  await store.unlock('student_1', keyText());
  await assert.rejects(
    () => store.putSnapshot('assign_1', { body: 'x'.repeat(600 * 1024) }),
    /512KB/,
  );
  assert.equal(indexedDB.databases.get('think-grow-drafts-v1').stores.get('snapshots').size, 0);
});

class Element {
  constructor(tag) {
    this.tagName = tag.toUpperCase();
    this.children = [];
    this.value = '';
    this.textContent = '';
    this.disabled = false;
    this.dataset = {};
    this.style = {};
  }
  append(...nodes) { nodes.forEach(node => { if (node && typeof node === 'object') node.parentElement = this; this.children.push(node); }); }
  prepend(...nodes) { nodes.slice().reverse().forEach(node => { if (node && typeof node === 'object') node.parentElement = this; this.children.unshift(node); }); }
  replaceChildren(...nodes) { this.children = []; this.append(...nodes); }
  remove() { if (this.parentElement) this.parentElement.children = this.parentElement.children.filter(node => node !== this); }
  dispatchEvent(event) { if (event && event.type === 'input' && typeof this.oninput === 'function') this.oninput(event); }
  setAttribute(key, value) { this[key] = value; }
  getAttribute(key) { return this[key]; }
  querySelector(selector) {
    const match = selector.toUpperCase();
    const search = node => {
      for (const child of node.children) {
        if (child instanceof Element) {
          if (child.tagName === match || (selector.startsWith('.') && (child.className || '').split(' ').includes(selector.slice(1)))) return child;
          const found = search(child);
          if (found) return found;
        }
      }
      return null;
    };
    return search(this);
  }
  querySelectorAll(selector) {
    const match = selector.toUpperCase();
    const results = [];
    const search = node => {
      for (const child of node.children) {
        if (child instanceof Element) {
          if (child.tagName === match || (selector.startsWith('.') && (child.className || '').split(' ').includes(selector.slice(1)))) results.push(child);
          search(child);
        }
      }
    };
    search(this);
    return results;
  }
}

function all(root) {
  return [root, ...root.children.filter(node => node instanceof Element).flatMap(all)];
}

async function waitFor(predicate, attempts = 100) {
  for (let index = 0; index < attempts; index += 1) {
    if (await predicate()) return true;
    await new Promise(resolve => setImmediate(resolve));
  }
  return false;
}

function syntheticDetail() {
  return {
    assignment: {
      id: 'assign_1', problem_id: 'prob_1', class_id: 'class_1',
      starts_at: '2026-10-01T00:00:00Z', due_at: '2099-12-31T00:00:00Z',
      allow_late: false, status: 'published', state: 'active',
    },
    problem: {
      id: 'prob_1', title: '오프라인 문제', subject: '과학', body: '물이 증발하는 까닭을 쓰세요.',
      question_type: 'essay', char_limit: 500, hint: '', show_hint: false,
      rubrics: [{ id: 'r1', label: '설명', max_score: 5, student_description: '설명' }],
      model_answer: '예시 답안', author_id: 't_alice',
    },
    answer: null,
    version: null,
    result: null,
    history: [],
    navigation: [{ assignment_id: 'assign_1', position: 0 }],
  };
}

function syntheticCourse(id = 'offer_1') {
  return {
    id, title: '오프라인 수업', subject: '과학', grade_band: '3~4학년군',
    overview: '기기에서 다시 여는 합성 수업', class_id: 'class_1',
    template_revision: 2, published_at: '2026-10-27T00:00:00Z',
    units: [{
      id: 'unit_1', title: '1단원 물질',
      sessions: [{
        id: 'session_1', title: '1차시 관찰', goal: '관찰한 사실을 설명한다.',
        items: [
          { kind: 'assignment', assignment_id: 'assign_1', label: '관찰 글', assignment_status: { submission_status: 'draft', grading_status: 'ungraded', state: 'active', due_at: '2099-12-31T00:00:00Z' } },
          { kind: 'material', standard_id: 'std_1', code: 'S1', body: '물의 상태 변화를 설명한다.', artifact_status: 'ready' },
          { kind: 'inquiry', activity_id: 'act_1', label: '모둠 탐구' },
          { kind: 'game', game_id: 'game_1', label: '게임 활동' },
          { kind: 'quest', material_id: 'quest_1', title: '탐험 퀘스트', quest_status: 'not_started', artifact_status: 'ready' },
        ],
      }],
    }],
  };
}

async function attachmentFixture(content, overrides = {}) {
  const sha = Buffer.from(await webcrypto.subtle.digest('SHA-256', content)).toString('hex');
  return {
    id: overrides.id || 'att_1', name: overrides.name || '관찰.pdf',
    mime: overrides.mime || 'application/pdf', sha256: overrides.sha256 || sha,
    bytes: overrides.bytes === undefined ? content.byteLength : overrides.bytes,
    content,
  };
}

function courseAssignments(attachments = []) {
  const detail = syntheticDetail();
  detail.problem.attachments = attachments.map(file => ({
    id: file.id, name: file.name, mime: file.mime, sha256: file.sha256, bytes: file.bytes,
  }));
  return { assign_1: detail };
}

function uiHarness() {
  const offlineSource = fs.readFileSync(path.join(__dirname, '../학생용_프로그램/essay-offline.js'), 'utf8');
  const essaySource = fs.readFileSync(path.join(__dirname, '../학생용_프로그램/essay.js'), 'utf8').replace(
    'function showError(error) {',
    'function showError(error) { (globalThis.__shownErrors||(globalThis.__shownErrors=[])).push((error&&error.message)||String(error));',
  );
  const indexedDB = makeIndexedDB();
  const elements = {};
  ['notice', 'workspace', 'auth', 'identity', 'logout', 'login-form', 'register-form', 'recovery-form'].forEach(id => {
    elements[id] = new Element('div');
    elements[id].append(new Element('button'));
  });
  const listeners = {};
  const state = { offline: false, requests: [], answerStatus: 200, sessionUser: null, offlineKey: null, courseOffering: null, answerPayloads: [] };
  const context = vm.createContext({
    console,
    indexedDB,
    crypto: webcrypto,
    atob,
    btoa,
    TextEncoder,
    TextDecoder,
    queueMicrotask,
    navigator: { onLine: true },
    document: {
      body: { dataset: { role: 'student' }, classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } } },
      getElementById: id => elements[id] || null,
      createElement: tag => new Element(tag),
      createTextNode: text => { const node = new Element('span'); node.textContent = text; return node; },
      addEventListener() {},
    },
    window: {
      addEventListener(type, handler) { (listeners[type] ||= []).push(handler); },
      removeEventListener(type, handler) { listeners[type] = (listeners[type] || []).filter(item => item !== handler); },
    },
    location: { reload() {}, search: '' },
    confirm: () => true,
    appConfirm: async () => true,
    appAlert() {},
    appPrompt: async (_message, options) => options?.value ?? '',
    setTimeout(fn) { queueMicrotask(fn); return 0; },
    clearTimeout() {},
    setInterval() { return 0; },
    clearInterval() {},
    fetch: async (url, options) => {
      state.requests.push(url);
      if (state.offline && !url.includes('/answer')) throw new Error('네트워크 연결 없음');
      if (url.includes('/session')) return { ok: true, status: 200, json: async () => state.sessionUser || {} };
      if (url.includes('/offline-key')) return { ok: true, status: 200, json: async () => ({ key: state.offlineKey || keyText() }) };
      if (url.includes('/course-offering-detail')) return { ok: true, status: 200, json: async () => state.courseOffering || {} };
      if (url.includes('/answer')) {
        state.answerPayloads.push(options?.body ? JSON.parse(options.body) : null);
        if (state.answerStatus !== 200) return { ok: false, status: state.answerStatus, json: async () => ({ error: '충돌' }) };
        return { ok: true, status: 200, json: async () => ({ version: 3, saved_at: '2026-10-27T00:00:00Z' }) };
      }
      if (url.includes('/detail')) return { ok: true, status: 200, json: async () => syntheticDetail() };
      if (url.includes('/general-tasks')) return { ok: true, status: 200, json: async () => [] };
      if (url.includes('/api/games/participation')) return { ok: true, status: 200, json: async () => ({ games: [] }) };
      if (url.includes('/api/inquiry/student-activities')) return { ok: true, status: 200, json: async () => ({ activities: [] }) };
      if (url.includes('/assignments')) return { ok: true, status: 200, json: async () => [] };
      return { ok: true, status: 200, json: async () => ({}) };
    },
  });
  vm.runInContext(offlineSource, context);
  return { context, elements, state, store: vm.runInContext('EssayOffline', context), listeners, essaySource };
}
function loadUi() {
  const harness = uiHarness();
  vm.runInContext(harness.essaySource, harness.context);
  // Then essay-student-answer.js (studentAnswer()), as in the bundle (plan 5-3).
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../학생용_프로그램/essay-student-answer.js'), 'utf8'), harness.context);
  // Then essay-student-home.js (studentHome()), as in the bundle (plan 5-3).
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../학생용_프로그램/essay-student-home.js'), 'utf8'), harness.context);
  // Then essay-student-courses.js (studentCoursesView()), as in the bundle (plan 5-3).
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../학생용_프로그램/essay-student-courses.js'), 'utf8'), harness.context);
  return harness;
}
async function loadBootUi(setup) {
  const harness = uiHarness();
  await setup(harness);
  vm.runInContext(harness.essaySource, harness.context);
  // Then essay-student-answer.js (studentAnswer()), as in the bundle (plan 5-3).
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../학생용_프로그램/essay-student-answer.js'), 'utf8'), harness.context);
  // Then essay-student-home.js (studentHome()), as in the bundle (plan 5-3).
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../학생용_프로그램/essay-student-home.js'), 'utf8'), harness.context);
  // Then essay-student-courses.js (studentCoursesView()), as in the bundle (plan 5-3).
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../학생용_프로그램/essay-student-courses.js'), 'utf8'), harness.context);
  return harness;
}

test('an online assignment is cached and can be reopened from the device while offline', async () => {
  const harness = loadUi();
  await harness.store.unlock('student_1', keyText());
  await vm.runInContext("studentAnswer($('workspace'),'assign_1')", harness.context);
  const cachedOk = await waitFor(async () => (await harness.store.getSnapshot('assign_1')) !== null);
  assert.equal(cachedOk, true);
  const cached = await harness.store.getSnapshot('assign_1');
  assert.equal(cached.problem.title, '오프라인 문제');
  assert.equal(cached.problem.model_answer, undefined);
  assert.equal(cached.problem.author_id, undefined);

  harness.state.offline = true;
  await vm.runInContext("studentAnswer($('workspace'),'assign_1')", harness.context);
  const text = all(harness.elements.workspace).map(node => node.textContent || '').join(' ');
  assert.match(text, /오프라인 보관본입니다/);
  assert.match(text, /물이 증발하는 까닭을 쓰세요/);
  assert.match(text, /이 기기의 오프라인 보관본 삭제/);
  const answer = all(harness.elements.workspace).find(node => node.tagName === 'TEXTAREA');
  assert.equal(answer.value, '');
});

test('the offline list opens a cached assignment explicitly and can delete it', async () => {
  const harness = loadUi();
  await harness.store.unlock('student_1', keyText());
  await harness.store.cache(syntheticDetail(), 'assign_1');
  vm.runInContext("studentHome($('workspace'))", harness.context);
  const listed = await waitFor(() => all(harness.elements.workspace).some(node => node.textContent === '오프라인 문제'));
  assert.equal(listed, true);
  let text = all(harness.elements.workspace).map(node => node.textContent || '').join(' ');
  assert.match(text, /오프라인 보관 과제/);
  assert.match(text, /오프라인 문제/);
  const open = all(harness.elements.workspace).find(node => node.textContent === '오프라인으로 열기');
  assert.ok(open);
  await open.onclick();
  text = all(harness.elements.workspace).map(node => node.textContent || '').join(' ');
  assert.match(text, /오프라인 보관본입니다/);

  await vm.runInContext("render('student-home')", harness.context);
  const removedButton = await waitFor(() => all(harness.elements.workspace).some(node => node.textContent === '이 기기에서 삭제'));
  assert.equal(removedButton, true);
  const remove = all(harness.elements.workspace).find(node => node.textContent === '이 기기에서 삭제');
  assert.ok(remove);
  await remove.onclick();
  const removed = await waitFor(async () => (await harness.store.getSnapshot('assign_1')) === null);
  assert.equal(removed, true);
});

test('course preparation stores text and attachment bytes as ciphertext and records omissions', async () => {
  const { store, indexedDB, clock } = loadStore();
  await store.unlock('student_1', keyText());
  const attachment = await attachmentFixture(new TextEncoder().encode('%PDF-1.4 synthetic attachment'));
  const omitted = await attachmentFixture(new Uint8Array(2 * 1024 * 1024), { id: 'att_omitted', name: '용량초과.png', mime: 'image/png' });
  const assignments = courseAssignments([attachment, omitted]);
  const summary = await store.prepareCourse(
    syntheticCourse(), assignments,
    [{ attachment_id: attachment.id, assignment_id: 'assign_1', name: attachment.name, mime: attachment.mime, bytes: attachment.content, sha256: attachment.sha256 }],
    [{ attachment_id: omitted.id, assignment_id: 'assign_1', name: omitted.name, bytes: omitted.bytes, sha256: omitted.sha256, reason: '수업 용량 초과' }],
  );
  assert.equal(summary.storedFiles, 1);
  assert.equal(summary.omittedFiles.length, 1);
  assert.equal(summary.assignmentCount, 1);
  assert.equal(summary.bytes > 0, true);

  const course = await store.getCourse('offer_1');
  assert.equal(course.offline, true);
  assert.equal(course.offering.title, '오프라인 수업');
  assert.equal(course.units[0].sessions[0].items[0].snapshot_id, 'snapshot:student_1:assign_1');
  assert.equal(course.units[0].sessions[0].items[0].attachments[0].stored, true);
  assert.equal(course.units[0].sessions[0].items[2].offline, 'online_only');
  assert.equal(course.units[0].sessions[0].items[4].offline, 'online_only');
  assert.equal(course.assignments.assign_1.problem.title, '오프라인 문제');
  assert.equal(course.assignments.assign_1.problem.attachments, undefined);

  const file = await store.getFile(attachment.id, attachment.sha256, '관찰.pdf');
  assert.deepEqual(Buffer.from(file.bytes), Buffer.from(attachment.content));
  assert.equal(file.name, '관찰.pdf');
  assert.equal(file.mime, 'application/pdf');

  const courseRecords = Array.from(indexedDB.databases.get('think-grow-drafts-v1').stores.get('courseSnapshots').values());
  assert.equal(courseRecords.length, 1);
  assert.equal(JSON.stringify(courseRecords[0]).includes('오프라인 수업'), false);
  assert.equal(JSON.stringify(courseRecords[0]).includes('물의 상태 변화'), false);
  const fileRecords = Array.from(indexedDB.databases.get('think-grow-drafts-v1').stores.get('courseFiles').values());
  assert.equal(fileRecords.length, 1);
  assert.equal(JSON.stringify(fileRecords[0]).includes('관찰.pdf'), false);
  assert.equal(JSON.stringify(fileRecords[0]).includes('%PDF'), false);
  assert.equal(fileRecords[0].refs.length, 1);
  assert.equal(fileRecords[0].expiresAt, clock.value + store.courseTtlMs);

  const summaries = await store.courseSummaries();
  assert.equal(summaries.length, 1);
  assert.equal(summaries[0].fileCount, 1);
  assert.equal(summaries[0].omittedCount, 1);
  assert.equal(summaries[0].remoteStatus, 'published');
});

test('course count limit needs an explicit deletion and removing one course releases shared files', async () => {
  const { store } = loadStore();
  await store.unlock('student_1', keyText());
  const attachment = await attachmentFixture(new TextEncoder().encode('shared synthetic file'));
  const assignments = courseAssignments([attachment]);
  const supplied = [{ attachment_id: attachment.id, assignment_id: 'assign_1', name: attachment.name, mime: attachment.mime, bytes: attachment.content, sha256: attachment.sha256 }];
  for (const id of ['offer_1', 'offer_2', 'offer_3']) {
    await store.prepareCourse(syntheticCourse(id), assignments, supplied);
  }
  await assert.rejects(() => store.prepareCourse(syntheticCourse('offer_4'), assignments, supplied), /3개까지/);
  assert.equal((await store.courseSummaries()).length, 3);

  await store.removeCourse('offer_1');
  assert.equal((await store.courseSummaries()).length, 2);
  assert.notEqual(await store.getFile(attachment.id, attachment.sha256), null, 'the file is still referenced by the other two courses');
  await store.prepareCourse(syntheticCourse('offer_4'), assignments, supplied);
  assert.equal((await store.courseSummaries()).length, 3);

  await store.removeCourse('offer_2');
  await store.removeCourse('offer_3');
  await store.removeCourse('offer_4');
  assert.equal(await store.getFile(attachment.id, attachment.sha256), null);
  assert.equal((await store.courseSummaries()).length, 0);
});

test('expired courses and their files are removed from the device', async () => {
  const { store, indexedDB, clock } = loadStore();
  await store.unlock('student_1', keyText());
  const attachment = await attachmentFixture(new TextEncoder().encode('expiring synthetic file'));
  await store.prepareCourse(syntheticCourse(), courseAssignments([attachment]), [
    { attachment_id: attachment.id, assignment_id: 'assign_1', name: attachment.name, mime: attachment.mime, bytes: attachment.content, sha256: attachment.sha256 },
  ]);
  const savedAt = clock.value;
  clock.value = savedAt + store.courseTtlMs - 1;
  assert.equal((await store.courseSummaries()).length, 1);
  clock.value = savedAt + store.courseTtlMs + 1;
  assert.equal((await store.courseSummaries()).length, 0);
  assert.equal((await store.getCourse('offer_1')), null);
  assert.equal(indexedDB.databases.get('think-grow-drafts-v1').stores.get('courseSnapshots').size, 0);
  assert.equal(indexedDB.databases.get('think-grow-drafts-v1').stores.get('courseFiles').size, 0);
});

test('a non-extractable device key reopens the course after reload and expires after the TTL', async () => {
  const { store, clock } = loadStore();
  const key = keyText();
  await store.unlock({ id: 'student_1', name: '합성 학생', login: 'synthetic-login' }, key);
  await store.prepareCourse(syntheticCourse(), courseAssignments());
  store.lock();
  assert.equal(store.ready(), false);
  const resumed = await store.resumeOffline();
  assert.equal(resumed.user.id, 'student_1');
  assert.equal(resumed.user.name, '합성 학생');
  assert.equal(store.isOffline(), true);
  assert.equal((await store.courseSummaries()).length, 1);
  assert.equal((await store.getCourse('offer_1')).offering.title, '오프라인 수업');

  store.lock();
  clock.value += store.courseTtlMs + 1;
  assert.equal(await store.resumeOffline(), null);
  await store.unlock({ id: 'student_1', name: '합성 학생' }, key);
  assert.equal((await store.courseSummaries()).length, 0);
});

test('a different student login clears the previous student device data', async () => {
  const { store } = loadStore();
  await store.unlock({ id: 'student_1', name: '첫 학생' }, keyText());
  await store.prepareCourse(syntheticCourse(), courseAssignments());
  store.lock();
  await store.unlock({ id: 'student_2', name: '둘째 학생' }, keyText());
  assert.equal((await store.courseSummaries()).length, 0);
});

test('attachment hash mismatch and oversized files are omitted without failing the course', async () => {
  const { store } = loadStore();
  await store.unlock('student_1', keyText());
  const good = await attachmentFixture(new TextEncoder().encode('good synthetic file'), { id: 'att_good', name: 'good.txt', mime: 'text/plain' });
  const bad = await attachmentFixture(new TextEncoder().encode('bad synthetic file'), { id: 'att_bad', name: 'bad.txt', mime: 'text/plain' });
  const largeBytes = new Uint8Array(3 * 1024 * 1024);
  const large = await attachmentFixture(largeBytes, { id: 'att_large', name: 'large.pdf', mime: 'application/pdf' });
  const summary = await store.prepareCourse(syntheticCourse(), courseAssignments([good, bad, large]), [
    { attachment_id: good.id, assignment_id: 'assign_1', name: good.name, mime: good.mime, bytes: good.content, sha256: good.sha256 },
    { attachment_id: bad.id, assignment_id: 'assign_1', name: bad.name, mime: bad.mime, bytes: new TextEncoder().encode('tampered'), sha256: bad.sha256 },
    { attachment_id: large.id, assignment_id: 'assign_1', name: large.name, mime: large.mime, bytes: large.content, sha256: large.sha256 },
  ]);
  assert.equal(summary.storedFiles, 1);
  assert.equal(summary.omittedFiles.length, 2);
  assert.equal(await store.getFile(good.id, good.sha256) !== null, true);
  assert.equal(await store.getFile(bad.id, bad.sha256), null);
  assert.equal(await store.getFile(large.id, large.sha256), null);
  const course = await store.getCourse('offer_1');
  assert.equal(course.files.filter(file => file.stored).length, 1);
  assert.equal(course.files.filter(file => !file.stored).length, 2);
});

test('pending offline drafts are listed for explicit automatic draft-only sync', async () => {
  const { store } = loadStore();
  await store.unlock('student_1', keyText());
  await store.put('assign_1', 'client_1', {
    body: '오프라인 초안', structured_answer: null, baseVersion: 2,
    pending: { assignment_id: 'assign_1', body: '오프라인 초안', submit: false, expected_version: 2, request_id: 'req-1' },
    revision: 'rev-1', updatedAt: Date.now(),
  });
  await store.put('assign_2', 'client_2', {
    body: '이미 저장된 답안', structured_answer: null, baseVersion: 1,
    pending: null, revision: 'rev-2', updatedAt: Date.now(),
  });
  const pending = await store.pendingDrafts();
  assert.equal(pending.length, 1);
  assert.equal(pending[0].assignment, 'assign_1');
  assert.equal(pending[0].pending.submit, false);
  await store.remove('assign_1', 'client_1', 'rev-1');
  assert.equal((await store.pendingDrafts()).length, 0);
});



test('offline course view opens a stored lesson and lists omitted attachments and online-only activities', async () => {
  const harness = loadUi();
  await harness.store.unlock({ id: 'student_1', name: '합성 학생' }, keyText());
  const attachment = await attachmentFixture(new TextEncoder().encode('offline synthetic attachment'));
  const missing = await attachmentFixture(new TextEncoder().encode('missing synthetic attachment'), { id: 'att_missing', name: '누락.png', mime: 'image/png' });
  await harness.store.prepareCourse(
    syntheticCourse(), courseAssignments([attachment, missing]),
    [{ attachment_id: attachment.id, assignment_id: 'assign_1', name: attachment.name, mime: attachment.mime, bytes: attachment.content, sha256: attachment.sha256 }],
    [{ attachment_id: missing.id, assignment_id: 'assign_1', name: missing.name, bytes: 2048, sha256: missing.sha256, reason: '수업·기기 저장 한도를 넘어 첨부를 저장하지 않았습니다.' }],
  );
  harness.store.lock();
  await harness.store.resumeOffline();
  vm.runInContext('offlineSession=true', harness.context);
  await vm.runInContext("render('student-courses')", harness.context);
  assert.equal(await waitFor(() => all(harness.elements.workspace).some(node => node.textContent === '오프라인 보관 수업')), true);
  const open = all(harness.elements.workspace).find(node => node.textContent === '오프라인 수업 열기');
  assert.ok(open);
  await open.onclick();
  assert.equal(await waitFor(() => all(harness.elements.workspace).some(node => String(node.textContent).includes('첨부 열기 · 관찰.pdf'))), true);
  const text = all(harness.elements.workspace).map(node => String(node.textContent || '')).join(' ');
  assert.match(text, /첨부 미포함 · 누락\.png/);
  assert.match(text, /오프라인에서는 탐구 활동을 열 수 없습니다/);
  assert.match(text, /오프라인에서는 게임 활동을 열 수 없습니다/);
  assert.match(text, /과제 제출 확인 0 \/ 1/);
  assert.match(text, /오프라인 저장본입니다/);
});

test('reconnect auto-saves draft text and keeps a 409 conflict for manual choice', async () => {
  const harness = loadUi();
  await harness.store.unlock('student_1', keyText());
  await harness.store.put('assign_1', 'client_1', {
    body: '오프라인 초안', structured_answer: null, baseVersion: 1,
    pending: { assignment_id: 'assign_1', body: '오프라인 초안', structured_answer: null, expected_version: 1, submit: false, media_ids: [], request_id: 'req-1' },
    revision: 'rev-1', updatedAt: Date.now(),
  });
  harness.state.answerStatus = 409;
  await vm.runInContext('syncOfflineDrafts()', harness.context);
  assert.equal((await harness.store.pendingDrafts()).length, 1);
  assert.match(harness.elements.notice.textContent, /충돌한 초안 1개/);
  harness.state.answerStatus = 200;
  await vm.runInContext('syncOfflineDrafts()', harness.context);
  assert.equal((await harness.store.pendingDrafts()).length, 0);
  assert.equal(harness.state.requests.filter(url => url.includes('/answer')).length, 2);
});

test('an offline reload opens stored courses before showing any network error', async () => {
  const harness = await loadBootUi(async ({ store, state }) => {
    state.offline = true;
    await store.unlock({ id: 'student_1', name: '합성 학생' }, keyText());
    await store.prepareCourse(syntheticCourse(), courseAssignments());
    store.lock();
  });
  assert.equal(await waitFor(() => all(harness.elements.workspace).some(node => node.textContent === '오프라인 보관 수업')), true);
  assert.equal(harness.store.isOffline(), true);
  assert.equal(vm.runInContext('offlineSession', harness.context), true);
  assert.equal(
    (harness.context.__shownErrors || []).some(message => /네트워크 연결 없음|Failed to fetch/.test(message)),
    false,
    'a stored course must open without a blocking network-error dialog',
  );
  const open = all(harness.elements.workspace).find(node => node.textContent === '오프라인 수업 열기');
  assert.ok(open);
  await open.onclick();
  assert.equal(await waitFor(() => all(harness.elements.workspace).some(node => String(node.textContent).includes('오프라인 저장본입니다'))), true);
});

test('reconnect clears offline mode, unlocks the device key, and auto-saves only drafts', async () => {
  const key = keyText();
  const harness = await loadBootUi(async ({ store, state }) => {
    state.offline = true;
    state.offlineKey = key;
    state.sessionUser = { id: 'student_1', name: '합성 학생', role: 'student' };
    state.courseOffering = syntheticCourse();
    await store.unlock({ id: 'student_1', name: '합성 학생' }, key);
    await store.prepareCourse(syntheticCourse(), courseAssignments());
    await store.put('assign_1', 'client_1', {
      body: '오프라인 초안', structured_answer: null, baseVersion: 1,
      pending: { assignment_id: 'assign_1', body: '오프라인 초안', structured_answer: null, expected_version: 1, submit: false, media_ids: [], request_id: 'req-reconnect' },
      revision: 'rev-reconnect', updatedAt: Date.now(),
    });
    store.lock();
  });
  assert.equal(await waitFor(() => all(harness.elements.workspace).some(node => node.textContent === '오프라인 보관 수업')), true);
  assert.equal(harness.store.isOffline(), true);

  harness.state.offline = false;
  vm.runInContext('navigator.onLine=true', harness.context);
  const onlineHandlers = harness.listeners.online || [];
  assert.ok(onlineHandlers.length, 'the student screen must register an online handler');
  for (const handler of onlineHandlers) await handler({ type: 'online' });

  assert.equal(await waitFor(async () => (await harness.store.pendingDrafts()).length === 0), true);
  assert.equal(await waitFor(() => harness.state.requests.some(url => url.includes('/course-offering-detail'))), true);
  assert.equal(harness.store.isOffline(), false);
  assert.equal(vm.runInContext('offlineSession', harness.context), false);
  assert.equal(harness.state.requests.some(url => url.includes('/offline-key')), true);
  assert.equal(harness.state.requests.some(url => url.includes('/answer')), true);
  assert.equal(harness.state.answerPayloads.length, 1);
  assert.equal(harness.state.answerPayloads[0].submit, false, 'reconnect must not submit an answer automatically');
  assert.equal(harness.state.requests.some(url => url.includes('/course-offering-detail')), true);
  assert.match(harness.elements.notice.textContent, /다시 연결되었습니다|오프라인에서 쓴 초안/);
});
