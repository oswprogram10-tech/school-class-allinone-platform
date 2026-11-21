// Shell-side SDK message rules for the student game shell (plan R). No DOM, no network.
// Ported from the games repository reference (tools/dev-shell/shell-core.js, commit 1fa08d5); the shell
// (game-play.js) adds the API calls. The caller must check `event.source === iframe.contentWindow`
// before calling receive(): a sandboxed game has an opaque origin, so event.origin is "null".
// Replies are posted with targetOrigin '*', so nothing secret (session, ticket, real name, id) may be in them.
import {validate} from './game-sdk/validate.mjs';
import schemas from './game-sdk/schema-v1.mjs';

export const SDK_NAME = 'thinkgrow';
export const SDK_MAJOR = 1;
export const MAX_MESSAGE_BYTES = 65536;
const ID = /^[A-Za-z0-9_-]{1,64}$/;
const SDK_PERMISSIONS = ['result', 'progress', 'save', 'content'];
const GAME_ID = /^[a-z0-9][a-z0-9_-]{1,31}$/;

export function isSupportedMajor(v, currentMajor = SDK_MAJOR) {
 return Number.isInteger(v) && v >= 1 && (v === currentMajor || v === currentMajor - 1);
}

function utf8Bytes(text) {
 return new TextEncoder().encode(text).length;
}

// The "back to the learning space" link of a game page (and any game quitting) sends exit/quit.
// Valid for every game, SDK or not, so it is checked here without a core: envelope + exit schema + reason "quit".
export function isQuitExit(data) {
 if (!data || typeof data !== 'object' || Array.isArray(data) || data.sdk !== SDK_NAME || data.type !== 'exit') return false;
 if (!Number.isInteger(data.v) || !isSupportedMajor(data.v)) return false;
 try {if (!(utf8Bytes(JSON.stringify(data)) <= MAX_MESSAGE_BYTES)) return false;} catch {return false;}
 const set = schemas;
 if (validate(set.files[set.index.envelope], data, 'message').length) return false;
 if (validate(set.files[set.index.messages.exit.schema], data, 'message').length) return false;
 return data.payload.reason === 'quit';
}

// A game that sends ready while the bridge is off (no SDK, or the session call failed) gets this answer.
export function bridgeOffReply(data) {
 if (!data || typeof data !== 'object' || Array.isArray(data) || data.sdk !== SDK_NAME || data.type !== 'ready') return null;
 if (typeof data.id !== 'string' || !ID.test(data.id) || !Number.isInteger(data.v) || !isSupportedMajor(data.v)) return null;
 return {sdk: SDK_NAME, v: data.v, id: data.id, type: 'reply',
  payload: {ok: false, error: {code: 'SHELL_ERROR', message: 'the shell cannot serve the SDK for this game'}}};
}

// startInfo: {runId, alias, lang, mode, config, gameId?, gameVersion?} from the server; permissions are added here.
export function createShellCore({permissions, startInfo, now = () => Date.now(), currentMajor = SDK_MAJOR, minProgressGapMs = 900, maxErrors = 20}) {
 const granted = Array.isArray(permissions) ? permissions.filter(p => SDK_PERMISSIONS.includes(p)) : [];
 const set = schemas;
 const state = {ready: false, ended: false, exited: false, exitReason: null, resultSent: false, errors: 0, lastProgressAt: -Infinity};
 let info = null;

 const reply = (request, payload) => ({sdk: SDK_NAME, v: request.v, id: request.id, type: 'reply', payload});
 const ok = (request, data) => reply(request, data === undefined ? {ok: true} : {ok: true, data});
 const fail = (request, code, message) => reply(request, {ok: false, error: {code, message: String(message).slice(0, 200)}});

 function buildStartInfo() {
  const out = {...startInfo, permissions: granted, shellMajor: currentMajor};
  if (typeof out.gameId !== 'string' || !GAME_ID.test(out.gameId)) delete out.gameId;
  if (out.gameVersion === undefined || out.gameVersion === null) delete out.gameVersion;
  else out.gameVersion = String(out.gameVersion).slice(0, 64);
  return out;
 }

 // Returns {ignored?, reply, accepted, code?, type?, payload?}
 function receive(data) {
  if (!data || typeof data !== 'object' || Array.isArray(data) || data.sdk !== SDK_NAME) {
   return {ignored: true, reply: null, accepted: false, code: 'NOT_THINKGROW'};
  }
  let size = Infinity;
  try {size = utf8Bytes(JSON.stringify(data));} catch {}
  if (!(size <= MAX_MESSAGE_BYTES)) return {ignored: true, reply: null, accepted: false, code: 'MESSAGE_TOO_LARGE'};
  const canReply = typeof data.id === 'string' && ID.test(data.id) && Number.isInteger(data.v);
  const reject = (code, message, detail) => ({
   reply: canReply && data.type !== 'exit' ? fail(data, code, message) : null,
   accepted: false, code, type: data.type, detail,
  });
  if (!Number.isInteger(data.v) || !isSupportedMajor(data.v, currentMajor)) {
   return reject('VERSION_UNSUPPORTED', 'SDK major ' + data.v + ' is not supported (shell ' + currentMajor + ')');
  }
  if (data.v !== 1) return reject('VERSION_UNSUPPORTED', 'no schemas for SDK major ' + data.v);
  const envErrors = validate(set.files[set.index.envelope], data, 'message');
  if (envErrors.length) return reject('INVALID_MESSAGE', envErrors[0], envErrors);
  const spec = set.index.messages[data.type];
  if (!spec || spec.from !== 'game') return reject('UNKNOWN_TYPE', 'unknown message type ' + data.type);
  const errors = validate(set.files[spec.schema], data, 'message');
  if (errors.length) return reject('INVALID_PAYLOAD', errors[0], errors);
  if (state.exited) return reject('EXITED', 'the game has exited');
  if (data.type !== 'ready' && !state.ready) return reject('NOT_READY', 'send ready first');
  if (spec.permission && !granted.includes(spec.permission)) {
   return reject('PERMISSION_DENIED', 'permission "' + spec.permission + '" is not declared in manifest.json');
  }
  const p = data.payload;
  const done = (data2, extra) => ({reply: ok(data, data2), accepted: true, type: data.type, ...extra});
  switch (data.type) {
   case 'ready': {
    if (!info) {
     const candidate = buildStartInfo();
     const infoErrors = validate(set.files[spec.replyData], candidate, 'startInfo');
     if (infoErrors.length) return reject('SHELL_ERROR', 'start info is invalid: ' + infoErrors[0], infoErrors);
     info = candidate;
    }
    state.ready = true;
    return done(info, {payload: p});
   }
   case 'progress': {
    if (state.ended) return reject('RUN_ENDED', 'the run has ended');
    const t = now();
    if (t - state.lastProgressAt < minProgressGapMs) return reject('RATE_LIMITED', 'progress at most once per second');
    state.lastProgressAt = t;
    // The shell decides the reply after the server answers; reply is null here.
    return {reply: null, accepted: true, type: 'progress', payload: {value: p.value, stage: p.stage}, request: data};
   }
   case 'result': {
    if (state.ended) return reject('RUN_ENDED', 'the run has ended');
    if (state.resultSent) return reject('ALREADY_SUBMITTED', 'one result per run');
    if (p.score > p.maxScore) return reject('INVALID_PAYLOAD', 'score is greater than maxScore');
    if (p.correct !== undefined && p.total !== undefined && p.correct > p.total) {
     return reject('INVALID_PAYLOAD', 'correct is greater than total');
    }
    state.resultSent = true;
    return {reply: null, accepted: true, type: 'result', payload: {...p}, request: data};
   }
   case 'content':
    // The shell asks the server for the set (answers never ship with the cards); reply is null here.
    return {reply: null, accepted: true, type: 'content', payload: {...p}, request: data};
   case 'check':
    if (state.ended) return reject('RUN_ENDED', 'the run has ended');
    // The server decides whether two cards are a pair; reply is null here.
    return {reply: null, accepted: true, type: 'check', payload: {...p}, request: data};
   case 'save':
   case 'load':
    return {reply: fail(data, 'NOT_AVAILABLE', '이 버전에서는 저장을 지원하지 않습니다'), accepted: false, code: 'NOT_AVAILABLE', type: data.type};
   case 'error': {
    if (state.errors >= maxErrors) return reject('RATE_LIMITED', 'too many errors this run');
    state.errors += 1;
    return done({}, {payload: {...p}});
   }
   case 'exit':
    state.exited = true;
    state.exitReason = p.reason || 'completed';
    return {reply: null, accepted: true, type: 'exit', payload: {...p}};
   default:
    return reject('UNKNOWN_TYPE', 'unknown message type ' + data.type);
  }
 }

 // The shell answers progress/result/content/check itself once the server replied.
 const replyOk = (request, data) => ok(request, data);
 const replyFail = (request, code, message) => fail(request, code, message);
 // A result the server could not store (network error) may be sent once more.
 function resetResult() {state.resultSent = false;}
 // A progress the server could not store does not count against the rate limit.
 function resetProgress() {state.lastProgressAt = -Infinity;}
 function markEnded() {state.ended = true;}

 return {receive, replyOk, replyFail, resetResult, resetProgress, markEnded, state, get startInfo() {return info;}};
}
