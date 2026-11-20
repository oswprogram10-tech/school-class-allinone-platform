'use strict';
// GAME-V5 asset packs: the launch page (the parent of the sandboxed game iframe) fetches
// public, content-addressed files for the game and hands the bytes over with postMessage.
// The game names a pack and a hash; only the parent builds addresses, and only from the
// approved pack list it was given by the server.
const crypto = require('node:crypto');

const MAX_PACKS = 4;
const PACK_ID = /^[a-z0-9][a-z0-9-]{1,40}$/;
const PACK_VERSION = /^[A-Za-z0-9._-]{1,32}$/;
// Production: the public Cloud Storage host and one bucket, nothing after it.
const STORAGE_BASE = /^https:\/\/storage\.googleapis\.com\/[a-z0-9][a-z0-9._-]{1,61}[a-z0-9]$/;
// Tests only (allowLocal): a loopback fake bucket.
const LOCAL_BASE = /^http:\/\/127\.0\.0\.1:[0-9]{1,5}$/;

function own(object, key) {
  return Object.prototype.hasOwnProperty.call(object, key);
}

// The server's [{id, version, base}] list, checked again here. Anything off is dropped.
function approvedPacks(list, allowLocal = false) {
  if (!Array.isArray(list)) return [];
  const result = [];
  for (const pack of list) {
    if (result.length >= MAX_PACKS) break;
    if (!pack || typeof pack !== 'object' || !own(pack, 'id') || !own(pack, 'version') || !own(pack, 'base')) continue;
    const {id, version, base} = pack;
    if (typeof id !== 'string' || !PACK_ID.test(id)) continue;
    if (typeof version !== 'string' || !PACK_VERSION.test(version) || /^\.+$/.test(version)) continue;
    if (typeof base !== 'string' || !(STORAGE_BASE.test(base) || (allowLocal === true && LOCAL_BASE.test(base)))) continue;
    if (result.some(item => item.id === id)) continue;
    result.push({id, version, base});
  }
  return result;
}

// <, >, & and the two JavaScript line terminators U+2028 and U+2029 (built from char codes so
// this file stays plain ASCII).
const SCRIPT_UNSAFE = new RegExp('[<>&' + String.fromCharCode(0x2028, 0x2029) + ']', 'g');
// JSON that stays inert inside an HTML <script> element and inside a JavaScript string.
function scriptJson(value) {
  return JSON.stringify(value).replace(SCRIPT_UNSAFE, c => '\\u' + c.charCodeAt(0).toString(16).padStart(4, '0'));
}

// Runs in the launch page. Its source text is fixed; only the JSON argument varies.
function launchAssetBroker(packs) {
  'use strict';
  const LIMIT = 6, MAX_WAITING = 2000, MAX_BYTES = 20 * 1024 * 1024, RETRY_MS = [500, 1500];
  const HASH = /^[a-f0-9]{64}$/;
  const byId = new Map();
  for (const pack of packs) byId.set(pack.id, pack);
  const jobs = new Map(), queue = [];
  let running = 0;
  const frame = () => document.getElementsByTagName('iframe')[0] || null;
  const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
  function send(message, transfer) {
    const game = frame();
    if (game && game.contentWindow) game.contentWindow.postMessage(message, '*', transfer || []);
  }
  function fail(id, error) {
    send({type: 'tg-asset-result', id, ok: false, error});
  }
  function hex(buffer) {
    return Array.from(new Uint8Array(buffer), b => b.toString(16).padStart(2, '0')).join('');
  }
  async function readLimited(response) {
    const declared = Number(response.headers.get('content-length'));
    if (declared > MAX_BYTES) throw 'too-large';
    if (!response.body || !response.body.getReader) {
      const whole = await response.arrayBuffer();
      if (whole.byteLength > MAX_BYTES) throw 'too-large';
      return whole;
    }
    const reader = response.body.getReader(), chunks = [];
    let total = 0;
    for (;;) {
      const {done, value} = await reader.read();
      if (done) break;
      total += value.byteLength;
      if (total > MAX_BYTES) {
        try { reader.cancel(); } catch (ignored) { /* already closed */ }
        throw 'too-large';
      }
      chunks.push(value);
    }
    const bytes = new Uint8Array(total);
    let offset = 0;
    for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.byteLength; }
    return bytes.buffer;
  }
  // Network errors, 408, 429 and 5xx are tried twice more (after 0.5 s and 1.5 s).
  async function download(url) {
    for (let attempt = 0; ; attempt++) {
      let retry = false, code = 'fetch-failed';
      try {
        const response = await fetch(url, {mode: 'cors', credentials: 'omit', referrerPolicy: 'no-referrer', redirect: 'error'});
        if (response.status === 200) return await readLimited(response);
        try { if (response.body) response.body.cancel(); } catch (ignored) { /* nothing to release */ }
        code = 'http-' + response.status;
        retry = response.status === 408 || response.status === 429 || response.status >= 500;
      } catch (error) {
        if (typeof error === 'string') throw error;
        retry = true;
      }
      if (!retry || attempt >= RETRY_MS.length) throw code;
      await wait(RETRY_MS[attempt]);
    }
  }
  async function check(job, buffer) {
    if (job.hash === null) {
      JSON.parse(new TextDecoder().decode(buffer));
      return;
    }
    if (!window.crypto || !window.crypto.subtle) throw 'no-crypto';
    if (hex(await window.crypto.subtle.digest('SHA-256', buffer)) !== job.hash) throw 'hash-mismatch';
  }
  async function run(job) {
    let buffer;
    try {
      buffer = await download(job.url);
      try { await check(job, buffer); } catch (error) { throw typeof error === 'string' ? error : 'bad-json'; }
    } catch (error) {
      jobs.delete(job.key);
      for (const id of job.waiters) fail(id, typeof error === 'string' ? error : 'fetch-failed');
      return;
    }
    jobs.delete(job.key);
    // One download, many requests: every request but the last gets its own copy, the last
    // gets the original. Each buffer is transferred, never shared.
    const last = job.waiters.length - 1;
    job.waiters.forEach((id, index) => {
      const copy = index === last ? buffer : buffer.slice(0);
      send({type: 'tg-asset-result', id, ok: true, buffer: copy}, [copy]);
    });
  }
  function pump() {
    while (running < LIMIT && queue.length) {
      const job = queue.shift();
      running++;
      run(job).finally(() => { running--; pump(); });
    }
  }
  window.addEventListener('message', event => {
    const game = frame();
    if (!game || !game.contentWindow || event.source !== game.contentWindow) return;
    const data = event.data;
    if (!data || typeof data !== 'object' || data.type !== 'tg-asset') return;
    const id = data.id;
    if (!((typeof id === 'number' && Number.isSafeInteger(id)) || (typeof id === 'string' && id.length <= 64))) {
      fail(null, 'bad-id');
      return;
    }
    const pack = typeof data.pack === 'string' ? byId.get(data.pack) : undefined;
    if (!pack) { fail(id, 'pack-not-approved'); return; }
    let key, url, hash = null;
    if (data.manifest === true) {
      key = pack.id + '/pack.json';
      url = pack.base + '/packs/' + pack.id + '/' + pack.version + '/pack.json';
    } else {
      if (typeof data.hash !== 'string' || !HASH.test(data.hash)) { fail(id, 'bad-hash'); return; }
      if (data.kind !== 'glb' && data.kind !== 'json') { fail(id, 'bad-kind'); return; }
      hash = data.hash;
      key = pack.id + '/' + hash + '.' + data.kind;
      url = pack.base + '/blobs/' + hash.slice(0, 2) + '/' + hash + '.' + data.kind;
    }
    const current = jobs.get(key);
    if (current) { current.waiters.push(id); return; }
    if (queue.length >= MAX_WAITING) { fail(id, 'busy'); return; }
    const job = {key, url, hash, waiters: [id]};
    jobs.set(key, job);
    queue.push(job);
    pump();
  });
}

// Runs inside the game, after window.ThinkgrowGame is set. Fixed source; only the JSON varies.
function gameAssetClient(packs) {
  'use strict';
  const TIMEOUT_MS = 60000;
  const game = window.ThinkgrowGame;
  if (!game || typeof game !== 'object') return;
  const parent = window.parent, waiting = new Map();
  let next = 0;
  window.addEventListener('message', event => {
    if (parent === window || event.source !== parent) return;
    const data = event.data;
    if (!data || typeof data !== 'object' || data.type !== 'tg-asset-result') return;
    const entry = waiting.get(data.id);
    if (!entry) return;
    waiting.delete(data.id);
    clearTimeout(entry.timer);
    if (data.ok === true && data.buffer instanceof ArrayBuffer) entry.resolve(data.buffer);
    else entry.reject(new Error('asset ' + (typeof data.error === 'string' ? data.error.slice(0, 40) : 'failed')));
  });
  function ask(message) {
    return new Promise((resolve, reject) => {
      if (parent === window) { reject(new Error('asset no-launch-page')); return; }
      const id = ++next;
      const timer = setTimeout(() => { waiting.delete(id); reject(new Error('asset timeout')); }, TIMEOUT_MS);
      waiting.set(id, {resolve, reject, timer});
      parent.postMessage(Object.assign({type: 'tg-asset', id}, message), '*');
    });
  }
  function packId(pack) {
    if (pack !== undefined) return pack;
    if (packs.length === 1) return packs[0].id;
    throw new Error('asset pack-required');
  }
  game.assets = Object.freeze({
    packs: Object.freeze(packs.map(pack => Object.freeze({id: pack.id, version: pack.version}))),
    load(options) {
      const o = options || {};
      try {
        return ask({pack: packId(o.pack), hash: o.hash, kind: o.kind === undefined ? 'glb' : o.kind});
      } catch (error) {
        return Promise.reject(error);
      }
    },
    manifest(pack) {
      try {
        return ask({pack: packId(pack), manifest: true}).then(buffer => JSON.parse(new TextDecoder().decode(buffer)));
      } catch (error) {
        return Promise.reject(error);
      }
    },
  });
}

const BROKER_SOURCE = '(' + launchAssetBroker.toString() + ')';
const CLIENT_SOURCE = '(' + gameAssetClient.toString() + ')';

// Extra pieces for the launch page when the room has asset packs. A fresh nonce per response.
function launchAssets(packs) {
  const nonce = crypto.randomBytes(24).toString('base64url');
  const sources = [...new Set(packs.map(pack => pack.base + '/'))];
  return {
    script: '<script nonce="' + nonce + '">' + BROKER_SOURCE + '(' + scriptJson(packs) + ');</script>',
    csp: "; script-src 'nonce-" + nonce + "'; connect-src " + sources.join(' '),
  };
}

// Appended to the game's injected script. Only {id, version} reaches the game, never the base.
function clientScript(packs) {
  return '\n' + CLIENT_SOURCE + '(' + scriptJson(packs.map(pack => ({id: pack.id, version: pack.version}))) + ');';
}

module.exports = {approvedPacks, scriptJson, launchAssets, clientScript, launchAssetBroker, gameAssetClient, MAX_PACKS};
