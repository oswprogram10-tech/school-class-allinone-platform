'use strict';
/* Unit checks for the student app-shell service worker. No browser needed. */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const SOURCE = fs.readFileSync(path.join(__dirname, '../학생용_프로그램/sw.js'), 'utf8');
const ORIGIN = 'https://school.example';
const SCOPE = ORIGIN + '/학생용_프로그램/';
const page = href => new URL(href, SCOPE).href;
const APP_PAGE = page('essay.html');
const APP_JS = page('essay-app.js');
const APP_CSS = page('essay.css');
const WIDGET = page('help-request-widget.js');
const THEME = page('theme.js');
const SHELL = [APP_PAGE, APP_CSS, APP_JS, WIDGET, THEME];
const CACHE_NAME = 'thinkgrow-student-shell-v1';

class FakeCache {
  constructor() { this.entries = new Map(); }
  async put(key, response) { this.entries.set(String(key), response.clone()); }
  async match(key, options = {}) {
    const href = String(key);
    if (this.entries.has(href)) return this.entries.get(href).clone();
    if (!options.ignoreSearch) return undefined;
    const target = new URL(href);
    for (const [stored, response] of this.entries) {
      const candidate = new URL(stored);
      if (candidate.origin === target.origin && candidate.pathname === target.pathname) {
        return response.clone();
      }
    }
    return undefined;
  }
  keys() { return [...this.entries.keys()]; }
}

class FakeCaches {
  constructor() { this.maps = new Map(); }
  async open(name) {
    if (!this.maps.has(name)) this.maps.set(name, new FakeCache());
    return this.maps.get(name);
  }
  async keys() { return [...this.maps.keys()]; }
  async delete(name) { return this.maps.delete(name); }
  get(name) { return this.maps.get(name); }
}

function harness({ offline = false, network = {} } = {}) {
  const listeners = {};
  const store = new FakeCaches();
  const state = {
    offline,
    skipped: false,
    claimed: false,
    fetches: [],
    network: {
      [APP_PAGE]: '<!doctype html>student shell',
      [APP_CSS]: 'body{color:#111}',
      [APP_JS]: 'const EssayOffline = {};',
      [WIDGET]: '/* widget */',
      [THEME]: 'window.ThinkGrowTheme = {};',
      ...network,
    },
  };
  const fetchImpl = async (input, options) => {
    const href = typeof input === 'string' ? input : input.url;
    state.fetches.push({ href, options });
    if (state.offline) throw new TypeError('Failed to fetch');
    const body = state.network[href];
    if (body === undefined) return new Response('missing', { status: 404 });
    return new Response(body, { status: 200, headers: { 'Content-Type': 'text/plain' } });
  };
  const client = {
    registration: { scope: SCOPE },
    clients: { claim: async () => { state.claimed = true; } },
    skipWaiting: async () => { state.skipped = true; },
    addEventListener: (type, handler) => { (listeners[type] || (listeners[type] = [])).push(handler); },
  };
  const context = vm.createContext({ self: client, caches: store, fetch: fetchImpl, URL, Response, console });
  vm.runInContext(SOURCE, context, { filename: 'sw.js' });

  async function dispatch(type, event) {
    const waits = [];
    (listeners[type] || []).forEach(handler => handler({ ...event, waitUntil: promise => waits.push(promise) }));
    await Promise.all(waits);
    return event.response;
  }
  async function fetchEvent(request) {
    let response;
    (listeners.fetch || []).forEach(handler => handler({ request, respondWith: value => { response = value; } }));
    return response;
  }
  return { state, store, dispatch, fetchEvent };
}

async function install(h) {
  await h.dispatch('install', {});
  return h.store.get(CACHE_NAME);
}

test('install precaches only the student app shell', async () => {
  const h = harness();
  const cache = await install(h);
  assert.deepEqual(cache.keys().sort(), [...SHELL].sort());
  assert.equal(h.state.skipped, true);
  assert.ok(h.state.fetches.every(call => call.options?.cache === 'reload'));
});

test('an offline navigation is served from the cached app shell', async () => {
  const h = harness();
  await install(h);
  h.state.offline = true;
  const response = await h.fetchEvent({ method: 'GET', mode: 'navigate', url: APP_PAGE + '?role=student' });
  assert.ok(response, 'the worker must answer the navigation');
  assert.equal(response.status, 200);
  assert.match(await response.text(), /student shell/);
});

test('offline shell assets are served from the cache', async () => {
  const h = harness();
  await install(h);
  h.state.offline = true;
  const script = await h.fetchEvent({ method: 'GET', mode: 'no-cors', url: APP_JS });
  assert.match(await script.text(), /EssayOffline/);
  const style = await h.fetchEvent({ method: 'GET', mode: 'no-cors', url: APP_CSS });
  assert.match(await style.text(), /color:#111/);
});

test('an online navigation returns fresh HTML and refreshes the cached copy', async () => {
  const h = harness({ network: { [APP_PAGE]: '<!doctype html>newer shell' } });
  const cache = await install(h);
  const response = await h.fetchEvent({ method: 'GET', mode: 'navigate', url: APP_PAGE });
  assert.match(await response.text(), /newer shell/);
  assert.match(await (await cache.match(APP_PAGE)).text(), /newer shell/);
});

test('API calls, other pages and non-GET requests are never intercepted', async () => {
  const h = harness();
  await install(h);
  assert.equal(await h.fetchEvent({ method: 'GET', mode: 'cors', url: ORIGIN + '/api/essay/session' }), undefined);
  assert.equal(await h.fetchEvent({ method: 'GET', mode: 'navigate', url: ORIGIN + '/교사용_프로그램/essay.html' }), undefined);
  assert.equal(await h.fetchEvent({ method: 'GET', mode: 'no-cors', url: page('essay-extra.js') }), undefined);
  assert.equal(await h.fetchEvent({ method: 'POST', mode: 'cors', url: page('sw.js') }), undefined);
});

test('activate removes older shell caches and claims clients', async () => {
  const h = harness();
  await install(h);
  h.store.maps.set('thinkgrow-student-shell-v0', new FakeCache());
  h.store.maps.set('another-cache', new FakeCache());
  await h.dispatch('activate', {});
  assert.deepEqual((await h.store.keys()).sort(), [CACHE_NAME, 'another-cache'].sort());
  assert.equal(h.state.claimed, true);
});

test('install keeps the previous worker when a required shell file is unavailable', async () => {
  const h = harness({ network: { [APP_JS]: undefined } });
  await assert.rejects(() => h.dispatch('install', {}), /could not be precached/);
  assert.equal(h.state.skipped, false);
});

test('a missing optional widget still installs the shell', async () => {
  const network = { [WIDGET]: undefined };
  const h = harness({ network });
  const cache = await install(h);
  assert.deepEqual(cache.keys().sort(), [APP_PAGE, APP_CSS, APP_JS, THEME].sort());
  assert.equal(h.state.skipped, true);
});
