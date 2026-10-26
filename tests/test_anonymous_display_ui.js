// A10: behaviour checks for the public anonymous-comparison projector page.
// Runs the real inline controller from anonymous-display.html against a small
// DOM and a synthetic fetch. No network, account, or student data is used.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const PAGE = path.join(__dirname, '..', '학생용_프로그램', 'anonymous-display.html');

class Element {
  constructor(tag) {
    this.tagName = tag.toUpperCase();
    this.children = [];
    this.textContent = '';
    this.dataset = {};
    this.className = '';
    this.handlers = {};
  }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = nodes.slice(); }
  addEventListener(type, fn) { (this.handlers[type] = this.handlers[type] || []).push(fn); }
  click() { (this.handlers.click || []).forEach(fn => fn({})); }
  allText() {
    const own = this.textContent || '';
    const children = this.children
      .map(child => (child && typeof child === 'object' ? child.allText() : String(child)))
      .join('\n');
    return [own, children].filter(Boolean).join('\n');
  }
}

function pageSource() {
  const html = fs.readFileSync(PAGE, 'utf8');
  const match = html.match(/<script>([\s\S]*?)<\/script>/);
  assert.ok(match, 'inline controller script must exist');
  return { html, code: match[1] };
}

function harness({ search = '?token=synthetic-token', fetchImpl } = {}) {
  const ids = ['title', 'meta', 'status', 'cards', 'refresh', 'fullscreen'];
  const elements = {};
  ids.forEach(id => { elements[id] = new Element(id === 'refresh' || id === 'fullscreen' ? 'button' : 'div'); });
  const fullscreenCalls = [];
  const document = {
    getElementById(id) { return elements[id] || null; },
    createElement(tag) { return new Element(tag); },
    documentElement: { requestFullscreen() { fullscreenCalls.push(true); return Promise.resolve(); } },
  };
  const calls = [];
  const fetchFn = fetchImpl || (async () => { throw new Error('fetch was not expected'); });
  const sandbox = {
    document,
    location: { search, origin: 'https://example.invalid' },
    URLSearchParams,
    fetch: async (url, options) => { calls.push({ url, options }); return fetchFn(url, options); },
    console,
    Date,
    Number,
    Array,
    encodeURIComponent,
  };
  const { code } = pageSource();
  vm.runInNewContext(code, sandbox, { filename: 'anonymous-display.html' });
  return { elements, calls, fullscreenCalls };
}

function body(status, payload) { return payload; }

function jsonResponse(status, payload) {
  return { ok: status >= 200 && status < 300, status, json: async () => payload };
}

function flush() { return new Promise(resolve => setImmediate(resolve)); }

test('shows a loading state before the first response resolves', async () => {
  let release;
  const pending = new Promise(resolve => { release = resolve; });
  const harnessed = harness({ fetchImpl: () => pending });
  assert.equal(harnessed.elements.status.textContent, '답안을 불러오는 중입니다.');
  assert.equal(harnessed.elements.status.dataset.tone, '');
  release(jsonResponse(200, { title: '합성 비교', expires_at: '2026-10-25T10:00:00Z', cards: [] }));
  await flush();
});

test('renders only the anonymous label and body, never identity or grading fields', async () => {
  const harnessed = harness({
    fetchImpl: async () => jsonResponse(200, {
      title: '합성 익명 비교',
      expires_at: '2026-10-25T10:00:00Z',
      notice: '합성 안내 문구',
      cards: [{
        label: '답안 A',
        body: '물이 햇볕을 받아 증발했습니다.',
        truncated: true,
        // Fields the public contract must never surface:
        student_id: 's_charlie',
        student_name: '이학생',
        score: 5,
        level: '상',
        feedback: '교사 피드백',
        teacher_note: '교사 메모',
      }],
    }),
  });
  await flush();
  const { elements } = harnessed;
  const text = elements.cards.allText();
  assert.match(text, /답안 A/);
  assert.match(text, /물이 햇볕을 받아 증발했습니다\./);
  assert.match(text, /일부만 보여 줍니다/);
  assert.match(text, /합성 안내 문구/);
  for (const forbidden of ['s_charlie', '이학생', '교사 피드백', '교사 메모'])
    assert.ok(!text.includes(forbidden), `public page must not render ${forbidden}`);
  // The rendered paragraph must not carry a score or level label.
  assert.ok(!/점수|수준/.test(text), 'public page must not render grading labels');
  assert.match(elements.meta.textContent, /만료/);
  assert.match(elements.meta.textContent, /1개 답안/);
  assert.equal(elements.status.dataset.tone, '');
  assert.equal(elements.status.textContent, '총 1개의 익명 답안입니다.');
  // The token is sent with no-store, no credentials and a no-referrer page.
  const call = harnessed.calls[0];
  assert.match(call.url, /^\/api\/essay\/public-anonymous-compare\?token=/);
  assert.equal(call.options.cache, 'no-store');
  assert.equal(call.options.credentials, 'omit');
  assert.match(pageSource().html, /<meta name="referrer" content="no-referrer">/);
  assert.match(pageSource().html, /학생 이름·ID·점수·수준·피드백은 표시하지 않습니다/);
});

test('shows an explicit empty state and an unreadable-expiry fallback', async () => {
  const harnessed = harness({
    fetchImpl: async () => jsonResponse(200, { title: '', expires_at: 'not-a-date', cards: [] }),
  });
  await flush();
  assert.equal(harnessed.elements.status.textContent, '표시할 답안이 없습니다.');
  assert.equal(harnessed.elements.meta.textContent, '만료 시간 확인 필요 · 0개 답안');
  assert.equal(harnessed.elements.title.textContent, '익명 답안 비교');
});

test('shows a server error and clears stale cards', async () => {
  const harnessed = harness({
    fetchImpl: async () => jsonResponse(404, { error: '표시 세션이 만료되었거나 취소되었습니다.' }),
  });
  await flush();
  assert.equal(harnessed.elements.status.dataset.tone, 'error');
  assert.equal(harnessed.elements.status.textContent, '표시 세션이 만료되었거나 취소되었습니다.');
  assert.deepEqual(harnessed.elements.cards.children, []);
  assert.equal(harnessed.elements.meta.textContent, '');
});

test('reports a network failure without exposing the token', async () => {
  const harnessed = harness({
    fetchImpl: async () => { throw new Error('네트워크 연결을 확인해 주세요.'); },
  });
  await flush();
  assert.equal(harnessed.elements.status.dataset.tone, 'error');
  assert.equal(harnessed.elements.status.textContent, '네트워크 연결을 확인해 주세요.');
  assert.ok(!harnessed.elements.status.textContent.includes('synthetic-token'));
});

test('refuses to load without a token and never calls the network', async () => {
  const harnessed = harness({ search: '' });
  await flush();
  assert.equal(harnessed.elements.status.dataset.tone, 'error');
  assert.match(harnessed.elements.status.textContent, /토큰이 없습니다/);
  assert.equal(harnessed.calls.length, 0);
});

test('refresh reloads and the fullscreen button uses the browser API', async () => {
  let count = 0;
  const harnessed = harness({
    fetchImpl: async () => {
      count += 1;
      return jsonResponse(200, { title: '합성', expires_at: '2026-10-25T10:00:00Z', cards: [{ label: '답안', body: '본문' }] });
    },
  });
  await flush();
  assert.equal(count, 1);
  harnessed.elements.refresh.click();
  await flush();
  assert.equal(count, 2);
  harnessed.elements.fullscreen.click();
  await flush();
  assert.equal(harnessed.fullscreenCalls.length, 1);
});

test('large-screen layout stays responsive without fixed-width cards', () => {
  const { html } = pageSource();
  assert.match(html, /grid-template-columns:repeat\(auto-fit,minmax\(min\(100%,22rem\),1fr\)\)/);
  assert.match(html, /font-size:clamp\(/);
  assert.match(html, /@media print/);
});
