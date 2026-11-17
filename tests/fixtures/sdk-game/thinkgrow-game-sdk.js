/**
 * thinkgrow-game-sdk v1 — the only channel between a game and the ThinkGrow shell.
 *
 * A game runs on its own origin inside <iframe sandbox="allow-scripts allow-forms">
 * with `connect-src 'none'`: no network, no cookies, no storage it can rely on.
 * Everything goes through window.postMessage to the parent (the shell), which
 * checks each message and calls the API for the game.
 *
 * Message format (both directions):
 *   { sdk: 'thinkgrow', v: <major>, id: <string>, type: <string>, payload: <object> }
 * The shell answers a request with { type: 'reply', id: <same id>, payload: { ok, data | error } }.
 *
 * Plain ES module, no dependencies. Games ship this file inside their own package
 * (the packager adds it at the package root); never load it from a CDN.
 */

export const SDK_NAME = 'thinkgrow';
export const SDK_VERSION = '1.0.0';
export const SDK_MAJOR = 1;
export const MAX_STATE_BYTES = 32 * 1024;
export const MAX_MESSAGE_BYTES = 64 * 1024;
export const DEFAULT_TIMEOUT_MS = 5000;
export const READY_TIMEOUT_MS = 10000;
export const PROGRESS_INTERVAL_MS = 1000;
export const PERMISSIONS = Object.freeze(['result', 'progress', 'save']);

/**
 * Message types of protocol v1. `reply: true` means the sender waits for a
 * reply on the same id. Must match sdk/schema/v1/index.json (a test checks it).
 */
export const MESSAGE_TYPES = Object.freeze({
  ready: { from: 'game', reply: true, permission: null },
  progress: { from: 'game', reply: true, permission: 'progress' },
  result: { from: 'game', reply: true, permission: 'result' },
  save: { from: 'game', reply: true, permission: 'save' },
  load: { from: 'game', reply: true, permission: 'save' },
  error: { from: 'game', reply: true, permission: null },
  exit: { from: 'game', reply: false, permission: null },
  reply: { from: 'shell', reply: false, permission: null },
  pause: { from: 'shell', reply: false, permission: null },
  resume: { from: 'shell', reply: false, permission: null },
  end: { from: 'shell', reply: false, permission: null },
});

/**
 * Major-version rule: a shell built for `currentMajor` accepts that major and
 * the one right before it. Within a major, versions only add features.
 */
export function isSupportedMajor(v, currentMajor = SDK_MAJOR) {
  return Number.isInteger(v) && v >= 1 && (v === currentMajor || v === currentMajor - 1);
}

export function supportedMajors(currentMajor = SDK_MAJOR) {
  return [currentMajor, currentMajor - 1].filter((v) => v >= 1);
}

export class SdkError extends Error {
  constructor(code, message) {
    super(message || code);
    this.name = 'SdkError';
    this.code = code;
  }
}

const ID_PATTERN = /^[A-Za-z0-9_-]{1,64}$/;

/** UTF-8 byte length of the JSON form of `value`; throws SdkError if not JSON-safe. */
export function jsonByteLength(value) {
  let text;
  try {
    text = JSON.stringify(value);
  } catch (err) {
    throw new SdkError('INVALID_STATE', 'value is not JSON-serializable');
  }
  if (text === undefined) throw new SdkError('INVALID_STATE', 'value is not JSON-serializable');
  return new TextEncoder().encode(text).length;
}

/** Build one protocol message. */
export function makeMessage(type, payload = {}, id, v = SDK_MAJOR) {
  return { sdk: SDK_NAME, v, id, type, payload };
}

/** True when `data` looks like a ThinkGrow message envelope (not a full schema check). */
export function isEnvelope(data) {
  return !!data && typeof data === 'object' && !Array.isArray(data) &&
    data.sdk === SDK_NAME && Number.isInteger(data.v) &&
    typeof data.id === 'string' && ID_PATTERN.test(data.id) &&
    typeof data.type === 'string' && !!data.payload && typeof data.payload === 'object' &&
    !Array.isArray(data.payload);
}

const EMAIL = /[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g;
const LONG_NUMBER = /\d[\d -]{4,}\d/g;
const URL_QUERY = /(https?:\/\/[^\s?#]+)[?#][^\s]*/g;

/** Strip things that could be personal data from an error text before it leaves the game. */
export function scrubText(text, max = 200) {
  return String(text ?? '')
    .replace(URL_QUERY, '$1')
    .replace(EMAIL, '[email]')
    .replace(LONG_NUMBER, '[number]')
    .replace(/[\u0000-\u001f\u007f]+/g, ' ')
    .trim()
    .slice(0, max);
}

function checkNumber(value, name, { min = 0, max = 1e6, integer = false } = {}) {
  if (typeof value !== 'number' || !Number.isFinite(value) || value < min || value > max ||
      (integer && !Number.isInteger(value))) {
    throw new SdkError('INVALID_PAYLOAD', `${name} must be ${integer ? 'an integer' : 'a number'} in ${min}..${max}`);
  }
}

/**
 * Create an SDK instance. Games normally use the default instance through the
 * exported functions below; tests pass fake windows.
 *
 * @param {object} [options]
 * @param {Window} [options.self]   the game window (listens for 'message')
 * @param {Window} [options.parent] the shell window (receives postMessage)
 * @param {string} [options.shellOrigin] pin the shell origin up front; otherwise
 *        it is learned from the first valid reply to ready() and pinned.
 * @param {number} [options.timeoutMs]
 * @param {number} [options.readyTimeoutMs]
 * @param {number} [options.progressIntervalMs]
 */
export function createGameSdk(options = {}) {
  const self = options.self ?? globalThis.window;
  const parent = options.parent ?? self?.parent;
  if (!self || !parent || parent === self) {
    throw new SdkError('NO_SHELL', 'game is not running inside a ThinkGrow shell');
  }
  const timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const readyTimeoutMs = options.readyTimeoutMs ?? READY_TIMEOUT_MS;
  const progressIntervalMs = options.progressIntervalMs ?? PROGRESS_INTERVAL_MS;
  const setTimer = options.setTimeout ?? globalThis.setTimeout.bind(globalThis);
  const clearTimer = options.clearTimeout ?? globalThis.clearTimeout.bind(globalThis);
  const now = options.now ?? (() => Date.now());

  let shellOrigin = options.shellOrigin ?? null;
  let counter = 0;
  const runTag = Math.random().toString(36).slice(2, 8) || 'x';
  const pending = new Map();
  const handlers = { pause: new Set(), resume: new Set(), end: new Set() };
  let startInfo = null;
  let readyPromise = null;
  let resultState = 'none'; // none | sending | done
  let exited = false;
  let ended = false;
  let paused = false;
  let lastProgressAt = -Infinity;
  let progressTimer = null;
  let progressWaiters = [];
  let progressLatest = null;

  function nextId() {
    counter += 1;
    return `g${counter}-${runTag}`;
  }

  function post(message) {
    // Before the shell origin is known only `ready` is sent; its payload holds
    // nothing private. A sandboxed game has an opaque origin, so the shell must
    // also answer with targetOrigin '*'.
    parent.postMessage(message, shellOrigin ?? '*');
  }

  function request(type, payload, { timeout = timeoutMs } = {}) {
    if (jsonByteLength(payload) > MAX_MESSAGE_BYTES) {
      return Promise.reject(new SdkError('MESSAGE_TOO_LARGE', `${type} message is too large`));
    }
    const id = nextId();
    return new Promise((resolve, reject) => {
      const timer = setTimer(() => {
        pending.delete(id);
        reject(new SdkError('TIMEOUT', `no reply to ${type} within ${timeout} ms`));
      }, timeout);
      pending.set(id, { resolve, reject, timer, type });
      post(makeMessage(type, payload, id));
    });
  }

  function onMessage(event) {
    if (event.source !== parent) return;
    const data = event.data;
    if (!isEnvelope(data) || data.v !== SDK_MAJOR) return;
    if (shellOrigin && event.origin !== shellOrigin) return;
    if (data.type === 'reply') {
      const entry = pending.get(data.id);
      if (!entry) return;
      if (!shellOrigin) {
        // Pin the shell origin to whoever answered our first request.
        if (entry.type !== 'ready' || typeof event.origin !== 'string' || !event.origin || event.origin === 'null') return;
        shellOrigin = event.origin;
      }
      pending.delete(data.id);
      clearTimer(entry.timer);
      const body = data.payload;
      if (body.ok === true) entry.resolve(body.data);
      else {
        const err = body.error && typeof body.error === 'object' ? body.error : {};
        entry.reject(new SdkError(typeof err.code === 'string' ? err.code : 'REJECTED',
          typeof err.message === 'string' ? err.message : 'shell rejected the request'));
      }
      return;
    }
    if (!shellOrigin) return; // events only after ready() has pinned the shell
    if (data.type === 'pause' || data.type === 'resume' || data.type === 'end') {
      if (data.type === 'pause') paused = true;
      if (data.type === 'resume') paused = false;
      if (data.type === 'end') ended = true;
      for (const fn of [...handlers[data.type]]) {
        try { fn(data.payload); } catch (err) { /* a game handler must not break the SDK */ }
      }
    }
  }

  self.addEventListener('message', onMessage);

  function requireUsable(permission) {
    if (exited) throw new SdkError('EXITED', 'the game has already exited');
    if (!startInfo) throw new SdkError('NOT_READY', 'call ready() first');
    if (permission && !startInfo.permissions.includes(permission)) {
      throw new SdkError('PERMISSION_DENIED', `permission "${permission}" is not declared in manifest.json`);
    }
  }

  function guard(fn) {
    try { return fn(); } catch (err) { return Promise.reject(err); }
  }

  function subscribe(kind, fn) {
    if (typeof fn !== 'function') throw new SdkError('INVALID_HANDLER', `${kind} handler must be a function`);
    handlers[kind].add(fn);
    return () => handlers[kind].delete(fn);
  }

  function flushProgress() {
    progressTimer = null;
    const payload = progressLatest;
    const waiters = progressWaiters;
    progressLatest = null;
    progressWaiters = [];
    lastProgressAt = now();
    request('progress', payload).then(
      (data) => waiters.forEach((w) => w.resolve(data)),
      (err) => waiters.forEach((w) => w.reject(err)));
  }

  const sdk = {
    version: SDK_VERSION,
    major: SDK_MAJOR,

    /** Say hello to the shell and get the start info (run id, alias, language, config, mode, permissions). */
    ready() {
      if (exited) return Promise.reject(new SdkError('EXITED', 'the game has already exited'));
      if (!readyPromise) {
        readyPromise = request('ready', { sdkVersion: SDK_VERSION }, { timeout: readyTimeoutMs }).then((info) => {
          if (!info || typeof info !== 'object' || !Array.isArray(info.permissions)) {
            throw new SdkError('INVALID_REPLY', 'start info is missing');
          }
          startInfo = Object.freeze({ ...info, permissions: Object.freeze([...info.permissions]) });
          return startInfo;
        }).catch((err) => { readyPromise = null; throw err; });
      }
      return readyPromise;
    },

    get startInfo() { return startInfo; },
    get paused() { return paused; },
    get ended() { return ended; },

    /** Progress 0..1 and an optional stage label. Sent at most once per second; extra calls are merged. */
    reportProgress(value, stage) {
      return guard(() => {
        requireUsable('progress');
        checkNumber(value, 'progress', { min: 0, max: 1 });
        const payload = { value };
        if (stage !== undefined) {
          if (typeof stage !== 'string' || stage.length > 64) throw new SdkError('INVALID_PAYLOAD', 'stage must be a string of at most 64 characters');
          payload.stage = stage;
        }
        progressLatest = payload;
        return new Promise((resolve, reject) => {
          progressWaiters.push({ resolve, reject });
          if (progressTimer) return;
          const wait = lastProgressAt + progressIntervalMs - now();
          if (wait <= 0) flushProgress();
          else progressTimer = setTimer(flushProgress, wait);
        });
      });
    },

    /**
     * Final result of this run: { score, maxScore, durationMs, correct?, total? }.
     * Once per run. If it fails (timeout, shell error) the game may try again;
     * the shell also refuses a second accepted result.
     */
    submitResult(result) {
      return guard(() => {
        requireUsable('result');
        if (resultState !== 'none') throw new SdkError('ALREADY_SUBMITTED', 'submitResult may be called once per run');
        if (!result || typeof result !== 'object') throw new SdkError('INVALID_PAYLOAD', 'result must be an object');
        const { score, maxScore, durationMs, correct, total } = result;
        checkNumber(maxScore, 'maxScore', { min: 0, max: 1e6 });
        if (maxScore === 0) throw new SdkError('INVALID_PAYLOAD', 'maxScore must be greater than 0');
        checkNumber(score, 'score', { min: 0, max: maxScore });
        checkNumber(durationMs, 'durationMs', { min: 0, max: 86400000, integer: true });
        const payload = { score, maxScore, durationMs };
        if (total !== undefined) { checkNumber(total, 'total', { max: 10000, integer: true }); payload.total = total; }
        if (correct !== undefined) {
          checkNumber(correct, 'correct', { max: total ?? 10000, integer: true });
          payload.correct = correct;
        }
        resultState = 'sending';
        return request('result', payload).then((data) => { resultState = 'done'; return data; },
          (err) => { resultState = err.code === 'ALREADY_SUBMITTED' ? 'done' : 'none'; throw err; });
      });
    },

    /** Save resume state (any JSON value, at most 32KB as UTF-8 JSON). */
    saveState(state) {
      return guard(() => {
        requireUsable('save');
        if (jsonByteLength(state) > MAX_STATE_BYTES) {
          throw new SdkError('STATE_TOO_LARGE', `state is larger than ${MAX_STATE_BYTES} bytes`);
        }
        return request('save', { state });
      });
    },

    /** Load the saved state, or null when nothing was saved. */
    loadState() {
      return guard(() => {
        requireUsable('save');
        return request('load', {}).then((data) => (data && 'state' in data ? data.state : null));
      });
    },

    onPause(fn) { return subscribe('pause', fn); },
    onResume(fn) { return subscribe('resume', fn); },
    onEnd(fn) { return subscribe('end', fn); },

    /**
     * Record a game error. Only a short code and a scrubbed message are sent —
     * no stack traces, e-mail addresses, long numbers or URL queries.
     */
    reportError(error, where) {
      return guard(() => {
        requireUsable(null);
        const rawCode = error && typeof error === 'object' && typeof error.code === 'string' ? error.code : (error?.name || 'GAME_ERROR');
        const code = String(rawCode).replace(/[^A-Za-z0-9_.-]/g, '_').slice(0, 40) || 'GAME_ERROR';
        const message = scrubText(error && typeof error === 'object' ? error.message : error, 200);
        const payload = { code, message };
        if (where !== undefined) payload.where = scrubText(where, 80);
        return request('error', payload);
      });
    },

    /** The game ends itself. No reply is awaited; the shell may close the frame. */
    exit(reason = 'completed') {
      if (exited) return;
      if (!['completed', 'quit', 'error'].includes(reason)) reason = 'completed';
      exited = true;
      post(makeMessage('exit', { reason }, nextId()));
      for (const [id, entry] of pending) {
        clearTimer(entry.timer);
        entry.reject(new SdkError('EXITED', 'the game has exited'));
        pending.delete(id);
      }
    },

    /** Stop listening (tests, or a game that tears itself down). */
    dispose() {
      self.removeEventListener('message', onMessage);
      if (progressTimer) clearTimer(progressTimer);
      for (const entry of pending.values()) clearTimer(entry.timer);
      pending.clear();
    },
  };
  return sdk;
}

let defaultInstance = null;

/** The SDK bound to this window and its parent (created on first use). */
export function getSdk() {
  if (!defaultInstance) defaultInstance = createGameSdk();
  return defaultInstance;
}

export const ready = () => getSdk().ready();
export const reportProgress = (value, stage) => getSdk().reportProgress(value, stage);
export const submitResult = (result) => getSdk().submitResult(result);
export const saveState = (state) => getSdk().saveState(state);
export const loadState = () => getSdk().loadState();
export const onPause = (fn) => getSdk().onPause(fn);
export const onResume = (fn) => getSdk().onResume(fn);
export const onEnd = (fn) => getSdk().onEnd(fn);
export const reportError = (error, where) => getSdk().reportError(error, where);
export const exit = (reason) => getSdk().exit(reason);
