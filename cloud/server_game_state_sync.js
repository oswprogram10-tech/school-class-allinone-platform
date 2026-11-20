'use strict';
// State keeping for server games (contract GAME-V3). Gateway side.
//
// A game instance starts with empty memory. For games whose approved manifest says
// storage.persists_data, the authorize result carries `state: {key, token}`. Then:
//   restore: the game answers 503 + `x-thinkgrow-state: required`
//            -> GET /__thinkgrow/state (boot_id) -> state_load -> PUT /__thinkgrow/state {state}
//   save:    after writes (1 s, coalesced), every 10 s while a stream/WebSocket is open,
//            and once right after the last one closes
//            -> GET /__thinkgrow/state?have=<digest> -> 304 done, or 200 with loaded=true -> state_save
// A state the game reports as not loaded is never saved. A failed load never sends a PUT.
//
// Never logged: state contents, ID tokens, state tokens.
const http = require('node:http'), https = require('node:https');

const STATE_PATH = '/__thinkgrow/state';
const WRITE_DELAY_MS = 1000;
const PERIOD_MS = 10000;
const REQUEST_TIMEOUT_MS = 20000;
// 12 MB of state plus the envelope and whatever escaping the game's JSON uses.
const MAX_STATE_RESPONSE = 16 * 1024 * 1024;
const HEX64 = /^[0-9a-f]{64}$/;
const MAX_REMEMBERED_DIGESTS = 2000;

function isPlainObject(value) {
  return !!value && typeof value === 'object' && !Array.isArray(value);
}

function defaultLog(entry) {
  console.warn(JSON.stringify({event: 'server_game_state', ...entry}));
}

function createStateSync({call, upstream, log = defaultLog, timers = {}, writeDelayMs = WRITE_DELAY_MS,
                          periodMs = PERIOD_MS, requestTimeoutMs = REQUEST_TIMEOUT_MS}) {
  const setT = timers.setTimeout || setTimeout, clearT = timers.clearTimeout || clearTimeout;
  const setI = timers.setInterval || setInterval, clearI = timers.clearInterval || clearInterval;
  // One entry per state key (install + class). It holds the last ID token for at most as long
  // as there is pending work or an open connection; then it is dropped.
  const entries = new Map();
  // Last digest saved per key. Kept after an entry is dropped (it is not a secret) so the next
  // check can still be answered 304; bounded, oldest first out.
  const savedDigests = new Map();
  let closed = false;

  function rememberDigest(key, digest) {
    savedDigests.delete(key);
    if (digest) savedDigests.set(key, digest);
    while (savedDigests.size > MAX_REMEMBERED_DIGESTS) savedDigests.delete(savedDigests.keys().next().value);
  }

  function note(entry, step, detail = {}) {
    try { log({step, key: entry.key, ...detail}); } catch {}
  }

  // Validate the authorize result and refresh (or create) the entry for its key.
  function track(ctx, create) {
    const state = ctx && ctx.state;
    if (!isPlainObject(state) || typeof state.key !== 'string' || typeof state.token !== 'string') return null;
    const classId = ctx.context && ctx.context.class_id;
    // The key must belong to the class this request runs in.
    if (typeof classId !== 'string' || !classId || !state.key.endsWith('__' + classId)) return null;
    let destination;
    try { destination = upstream(ctx); } catch { return null; }
    let entry = entries.get(state.key);
    if (!entry) {
      if (!create || closed) return null;
      entry = {key: state.key, connections: 0, savedDigest: savedDigests.get(state.key) || null, stale: null,
               writeTimer: null, periodTimer: null, restoring: null, saving: null, again: false};
      entries.set(state.key, entry);
    }
    entry.token = state.token;
    entry.classId = classId;
    entry.destination = destination;
    entry.idToken = ctx.id_token;
    return entry;
  }

  function release(entry) {
    if (entry.connections > 0 || entry.writeTimer || entry.periodTimer || entry.saving || entry.restoring) return;
    if (entries.get(entry.key) === entry) entries.delete(entry.key);
  }

  function query(entry, have) {
    return STATE_PATH + '?class_id=' + encodeURIComponent(entry.classId) +
      (have && HEX64.test(have) ? '&have=' + have : '');
  }

  // Gateway -> game. ID token only; no x-thinkgrow-context.
  function gameRequest(entry, method, path, body) {
    return new Promise((resolve, reject) => {
      const target = entry.destination;
      const payload = body === undefined ? null : Buffer.from(JSON.stringify(body));
      const headers = {host: target.host, 'x-serverless-authorization': 'Bearer ' + entry.idToken, accept: 'application/json'};
      if (payload) { headers['content-type'] = 'application/json'; headers['content-length'] = payload.length; }
      const transport = target.protocol === 'https:' ? https : http;
      const req = transport.request(target, {method, path, headers, timeout: requestTimeoutMs}, res => {
        const chunks = []; let size = 0;
        res.on('data', chunk => {
          size += chunk.length;
          if (size > MAX_STATE_RESPONSE) { res.destroy(Error('State response too large')); return; }
          chunks.push(chunk);
        });
        res.on('end', () => resolve({status: res.statusCode, body: Buffer.concat(chunks)}));
        res.on('error', reject);
      });
      req.on('timeout', () => req.destroy(Error('State request timed out')));
      req.on('error', reject);
      req.end(payload || undefined);
    });
  }

  function parse(body) {
    try { const value = JSON.parse(body.toString('utf8')); return isPlainObject(value) ? value : null; } catch { return null; }
  }

  // ---------------------------------------------------------------- restore
  async function restoreOnce(entry) {
    const got = await gameRequest(entry, 'GET', query(entry));
    const info = got.status === 200 ? parse(got.body) : null;
    if (!info || typeof info.boot_id !== 'string' || !info.boot_id) {
      note(entry, 'restore_game_unreadable', {status: got.status});
      return;
    }
    // Already loaded (another gateway got there first): a second PUT could roll it back.
    if (info.loaded === true) return;
    let loaded;
    try {
      loaded = await call('state_load', {key: entry.key, token: entry.token, boot_id: info.boot_id});
    } catch (error) {
      // No PUT: the game keeps answering 503 and nothing empty can overwrite the saved copy.
      note(entry, 'restore_load_failed', {status: error && error.status, code: error && error.code});
      return;
    }
    if (!isPlainObject(loaded) || !Object.prototype.hasOwnProperty.call(loaded, 'state') ||
        !(loaded.state === null || isPlainObject(loaded.state))) {
      note(entry, 'restore_load_invalid');
      return;
    }
    const put = await gameRequest(entry, 'PUT', query(entry), {state: loaded.state});
    if (put.status !== 204 && put.status !== 200) { note(entry, 'restore_put_failed', {status: put.status}); return; }
    entry.stale = null;
    entry.savedDigest = null;
    rememberDigest(entry.key, null);
  }

  function required(ctx) {
    const entry = track(ctx, true);
    if (!entry || entry.restoring) return;
    entry.restoring = restoreOnce(entry)
      .catch(error => note(entry, 'restore_failed', {message: error && error.message}))
      .finally(() => { entry.restoring = null; release(entry); });
  }

  // ---------------------------------------------------------------- save
  async function saveOnce(entry) {
    const got = await gameRequest(entry, 'GET', query(entry, entry.savedDigest));
    if (got.status === 304) return;
    if (got.status !== 200) return; // e.g. 503 required: nothing loaded, nothing to save
    const info = parse(got.body);
    // Never save a state the game has not restored yet.
    if (!info || info.loaded !== true || typeof info.boot_id !== 'string' || !isPlainObject(info.state)) return;
    const rev = Number.isInteger(info.rev) ? info.rev : null;
    if (rev === null) return;
    // After a refusal, the same boot is not retried until its rev moves past the refused one.
    if (entry.stale && entry.stale.boot === info.boot_id && rev <= entry.stale.rev) return;
    try {
      await call('state_save', {key: entry.key, token: entry.token, boot_id: info.boot_id, rev,
                                digest: typeof info.digest === 'string' ? info.digest : null, state: info.state});
      entry.savedDigest = typeof info.digest === 'string' && HEX64.test(info.digest) ? info.digest : null;
      rememberDigest(entry.key, entry.savedDigest);
      entry.stale = null;
    } catch (error) {
      const status = error && error.status;
      if (status === 409) entry.stale = {boot: info.boot_id, rev};
      note(entry, status === 409 ? 'save_stale' : status === 413 ? 'save_too_large' : 'save_failed',
           {status, code: error && error.code});
    }
  }

  function runSave(entry) {
    if (entry.saving) { entry.again = true; return entry.saving; }
    entry.saving = (async () => {
      try {
        do {
          entry.again = false;
          try { await saveOnce(entry); } catch (error) { note(entry, 'save_failed', {message: error && error.message}); }
        } while (entry.again);
      } finally {
        entry.saving = null;
        release(entry);
      }
    })();
    return entry.saving;
  }

  // (a) a write request finished: one save within writeDelayMs, writes in between share it.
  function wrote(ctx) {
    const entry = track(ctx, true);
    if (!entry || entry.writeTimer || closed) return;
    entry.writeTimer = setT(() => { entry.writeTimer = null; runSave(entry); }, writeDelayMs);
  }

  // (b) periodic save while a stream/WebSocket is open, (c) one save right after the last closes.
  // Returns the function to call when the connection ends.
  function open(ctx) {
    const entry = track(ctx, true);
    if (!entry) return () => {};
    entry.connections++;
    if (!entry.periodTimer && !closed) entry.periodTimer = setI(() => runSave(entry), periodMs);
    let done = false;
    return () => {
      if (done) return; done = true;
      entry.connections = Math.max(0, entry.connections - 1);
      if (entry.connections > 0) return;
      if (entry.periodTimer) { clearI(entry.periodTimer); entry.periodTimer = null; }
      if (entry.writeTimer) { clearT(entry.writeTimer); entry.writeTimer = null; }
      // Uses the values already held, so it works after the room was closed.
      runSave(entry);
    };
  }

  // Keep the held ID token and state token current for a long-lived connection.
  function refresh(ctx) { track(ctx, false); }

  function close() {
    closed = true;
    for (const entry of entries.values()) {
      if (entry.writeTimer) { clearT(entry.writeTimer); entry.writeTimer = null; }
      if (entry.periodTimer) { clearI(entry.periodTimer); entry.periodTimer = null; }
      release(entry);
    }
  }

  return {required, wrote, open, refresh, close, size: () => entries.size};
}

function isStateRequired(response) {
  return response.statusCode === 503 &&
    String(response.headers['x-thinkgrow-state'] || '').trim().toLowerCase() === 'required';
}

module.exports = {createStateSync, isStateRequired, STATE_PATH};
