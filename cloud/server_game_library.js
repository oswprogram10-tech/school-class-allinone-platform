'use strict';
// GAME-S2 game content sharing. A teacher's game screen (the sandboxed iframe) asks the
// gateway at <session prefix>/__thinkgrow_library; the gateway checks the session the same
// way as every other request and hands the request to the app (/internal/server-games/library),
// which checks the session again. Nothing here ever reaches the game server.
const {scriptJson} = require('./server_game_assets');

const LIBRARY_PATH = '/__thinkgrow_library';
const LIBRARY_SEGMENT = '__thinkgrow_library';
const OPS = new Set(['list', 'get', 'publish', 'withdraw', 'mine', 'report']);
const MAX_LIBRARY_BODY = 1.5 * 1024 * 1024;
const MAX_KINDS = 4;
const KIND = /^[a-z][a-z0-9_]{1,30}$/;

// The server's kind list, checked again here. Anything off is dropped.
function approvedKinds(list) {
  if (!Array.isArray(list)) return [];
  const result = [];
  for (const kind of list) {
    if (result.length >= MAX_KINDS) break;
    if (typeof kind === 'string' && KIND.test(kind) && !result.includes(kind)) result.push(kind);
  }
  return result;
}

// Same headers as a proxied game response: no caching, readable by the sandboxed (null) origin.
const RESPONSE_HEADERS = {
  'Content-Type': 'application/json; charset=utf-8',
  'Cache-Control': 'no-store',
  'Referrer-Policy': 'no-referrer',
  'X-Content-Type-Options': 'nosniff',
  'Access-Control-Allow-Origin': 'null',
  'Access-Control-Allow-Credentials': 'true',
  'Vary': 'Origin',
};

function sendJson(res, status, value) {
  if (res.headersSent) { res.destroy(); return true; }
  res.writeHead(status, RESPONSE_HEADERS);
  res.end(JSON.stringify(value));
  return true;
}

function sendError(res, status, code, message) {
  return sendJson(res, status, {error: message, code});
}

// The JSON request body, or null after an error answer has been sent.
async function readRequest(req, res) {
  if (Number(req.headers['content-length'] || 0) > MAX_LIBRARY_BODY) {
    sendError(res, 413, 'REQUEST_TOO_LARGE', '게임 자료 요청이 너무 큽니다.');
    return null;
  }
  // A body that grows past the limit is answered at once; the rest is read and dropped.
  const raw = await new Promise(resolve => {
    const chunks = [];
    let size = 0, over = false;
    req.on('data', chunk => {
      if (over) return;
      size += chunk.length;
      if (size > MAX_LIBRARY_BODY) { over = true; chunks.length = 0; resolve(null); return; }
      chunks.push(chunk);
    });
    req.on('end', () => { if (!over) resolve(Buffer.concat(chunks)); });
    req.on('error', () => { if (!over) { over = true; resolve(undefined); } });
  });
  if (raw === null) {
    sendError(res, 413, 'REQUEST_TOO_LARGE', '게임 자료 요청이 너무 큽니다.');
    return null;
  }
  if (raw === undefined) {
    res.destroy();
    return null;
  }
  let body;
  try {
    body = JSON.parse(raw.toString('utf8'));
  } catch {
    body = null;
  }
  const args = body && typeof body === 'object' && !Array.isArray(body) ? body.args : undefined;
  if (!body || typeof body !== 'object' || Array.isArray(body) || typeof body.op !== 'string' || !OPS.has(body.op) ||
      !(args === undefined || (args && typeof args === 'object' && !Array.isArray(args)))) {
    sendError(res, 400, 'INVALID_REQUEST', '게임 자료 요청 형식을 확인해 주세요.');
    return null;
  }
  return {op: body.op, args: args || {}};
}

// Runs inside the game, after window.ThinkgrowGame is set. Fixed source; only the JSON varies.
function gameLibraryClient(config) {
  'use strict';
  const TIMEOUT_MS = 30000;
  const game = window.ThinkgrowGame;
  if (!game || typeof game !== 'object') return;
  // The gateway's fetch wrapper (credentials are always left out), taken before the game runs.
  const send = window.fetch;
  function failure(code, status, message) {
    const error = new Error(message);
    error.code = code;
    error.status = status;
    return error;
  }
  function request(op, args) {
    let body;
    try {
      body = JSON.stringify({op, args: args && typeof args === 'object' ? args : {}});
    } catch (error) {
      return Promise.reject(failure('INVALID_REQUEST', 0, '보낼 수 없는 값이 들어 있습니다.'));
    }
    const controller = typeof AbortController === 'function' ? new AbortController() : null;
    let timer;
    const timeout = new Promise((resolve, reject) => {
      timer = setTimeout(() => {
        if (controller) controller.abort();
        reject(failure('timeout', 0, '게임 자료 나눔 응답이 늦습니다. 잠시 후 다시 시도해 주세요.'));
      }, TIMEOUT_MS);
    });
    const work = (async () => {
      let response;
      try {
        response = await send(config.endpoint, {
          method: 'POST', headers: {'Content-Type': 'application/json'}, body,
          cache: 'no-store', referrerPolicy: 'no-referrer', signal: controller ? controller.signal : undefined,
        });
      } catch (error) {
        throw failure('network', 0, '게임 자료 나눔에 연결하지 못했습니다. 인터넷 연결을 확인해 주세요.');
      }
      let value = null;
      try { value = await response.json(); } catch (error) { value = null; }
      if (response.ok && value && typeof value === 'object') return value;
      const code = value && typeof value.code === 'string' ? value.code : 'HTTP_' + response.status;
      const message = value && typeof value.error === 'string' ? value.error : '게임 자료 나눔 요청을 처리하지 못했습니다.';
      throw failure(code, response.status, message);
    })();
    return Promise.race([work, timeout]).finally(() => clearTimeout(timer));
  }
  game.library = Object.freeze({
    kinds: Object.freeze(config.kinds.slice()),
    list(query) { return request('list', query || {}); },
    get(id, options) { return request('get', {id, purpose: (options || {}).purpose}); },
    publish(item) { return request('publish', item || {}); },
    withdraw(id) { return request('withdraw', {id}); },
    mine() { return request('mine', {}); },
    report(id, reason) { return request('report', {id, reason}); },
  });
}

const CLIENT_SOURCE = '(' + gameLibraryClient.toString() + ')';

// Appended to the game's injected script for a teacher session of a game with content sharing.
function libraryClientScript(prefix, kinds) {
  return '\n' + CLIENT_SOURCE + '(' + scriptJson({endpoint: prefix + LIBRARY_PATH, kinds}) + ');';
}

module.exports = {
  LIBRARY_PATH, LIBRARY_SEGMENT, OPS, MAX_LIBRARY_BODY,
  approvedKinds, sendJson, sendError, readRequest, gameLibraryClient, libraryClientScript,
};
