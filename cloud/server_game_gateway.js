'use strict';
// Proxy approved remote containers only. Uploaded game code is never loaded here.
const http = require('node:http'), https = require('node:https');
const crypto = require('node:crypto');
const fs = require('node:fs'), path = require('node:path');
const GAME_HOST_SDK_PATH = path.resolve(__dirname, '../packages/sdk/game-sdk.mjs');
const GAME_HOST_SDK_BOOTSTRAP = `import { GameHostSDK } from './game-sdk.mjs';
const hostOrigin = window.ThinkgrowGame && window.ThinkgrowGame.host_origin;
if (!hostOrigin) throw new Error('ThinkGrow game host origin is missing.');
const sdk = new GameHostSDK({ hostOrigin });
window.ThinkgrowGameHostPromise = sdk.initialize().then(context => {
  window.ThinkgrowGameHost = sdk;
  window.dispatchEvent(new CustomEvent('thinkgrow-game-host-ready', { detail: context }));
  return sdk;
}).catch(error => {
  window.dispatchEvent(new CustomEvent('thinkgrow-game-host-error', { detail: { message: String(error && error.message || error) } }));
  return null;
});`;
const PREFIX = '/api/games/server-sessions/play/';
const MAX_BODY = 16 * 1024 * 1024;
const ALLOWED = new Set(['accept','accept-language','content-type','content-length','range','if-none-match','if-modified-since']);
const GAME_EVENTS = new Set(['started','stage_changed','question_answered','score_updated','paused','resumed','checkpoint_saved','completed','heartbeat']);

function parseCookies(header) {
  const result = {};
  if (!header || typeof header !== 'string') return result;
  for (const part of header.split(';')) {
    const eq = part.indexOf('=');
    if (eq > 0) {
      result[part.slice(0, eq).trim()] = part.slice(eq + 1).trim();
    }
  }
  return result;
}

function route(value, cookieHeader) {
  if (!value.startsWith(PREFIX)) return null;
  let decoded = value.split('?')[0];
  for (let n = 0; n < 3; n++) {
    decoded = decodeURIComponent(decoded);
    if (/[\\\r\n\0]/.test(decoded) || decoded.split('/').some(p => p === '.' || p === '..')) {
      const err = Error('Invalid game path');
      err.status = 400;
      throw err;
    }
  }

  // Reject paths that embed credentials/tokens in the URL path
  const tokenInPathMatch = value.match(/^\/api\/games\/server-sessions\/play\/[a-f0-9]{32}\/[A-Za-z0-9_-]{32,100}(\/|$)/);
  if (tokenInPathMatch) {
    const err = Error('세션 비밀이 URL 경로에 노출되어 거부되었습니다. 호스트 쿠키로 다시 입장해 주세요.');
    err.status = 403;
    throw err;
  }

  // Route format: /api/games/server-sessions/play/:id(/path)?
  const match = value.match(/^\/api\/games\/server-sessions\/play\/([a-f0-9]{32})(\/[^#]*)?$/);
  if (!match) {
    const err = Error('Invalid game route');
    err.status = 404;
    throw err;
  }

  const id = match[1];
  const path = match[2] || '/';
  if (decoded.startsWith(PREFIX + id + '/__thinkgrow_runtime/')) {
    const err = Error('Internal worker control path refused'); err.status = 403; throw err;
  }


  // Read session secret strictly from HttpOnly cookie
  const cookies = parseCookies(cookieHeader);
  let session = cookies['tg_server_game_session'] || cookies['tg_server_' + id];
  if (session && session.startsWith(id + '.')) {
    session = session.slice(id.length + 1);
  }

  if (!session || !/^[A-Za-z0-9_-]{32,100}$/.test(session)) {
    const err = Error('게임 세션 인증 쿠키가 없거나 만료되었습니다. 다시 입장해 주세요.');
    err.status = 401;
    throw err;
  }

  return { id, session, prefix: PREFIX + id, path };
}

function error(res, status, message) {
  if (res.headersSent) { res.destroy(); return true; }
  res.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    'Cache-Control': 'no-store',
    'Referrer-Policy': 'no-referrer'
  });
  res.end(JSON.stringify({ error: message }));
  return true;
}

function escape(value) {
  return String(value).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function shim(prefix, context, hostOrigin) {
  return `(()=>{const p=${JSON.stringify(prefix)},o=location.origin;window.ThinkgrowGame=${JSON.stringify({...context, base_path: prefix, host_origin: hostOrigin}).replace(/</g, '\\u003c')};
  function url(v){let s=String(v);if(s.startsWith(o+'/'))s=s.slice(o.length);if(s.startsWith('/')&&!s.startsWith('//')&&!s.startsWith(p+'/'))return p+s;return s;}
  const f=window.fetch;window.fetch=(v,i={})=>f(v instanceof Request?new Request(url(v.url),v):url(v),{...i,credentials:'include'});
  const x=XMLHttpRequest.prototype.open;XMLHttpRequest.prototype.open=function(m,u,...a){const r=x.call(this,m,url(u),...a);this.withCredentials=true;return r;};
  const W=window.WebSocket;window.WebSocket=class extends W{constructor(u,...a){let s=String(u);if(s.startsWith('/'))s=o.replace(/^http/,'ws')+url(s);else if(s.startsWith(o.replace(/^http/,'ws')+'/'))s=o.replace(/^http/,'ws')+url(s.slice(o.replace(/^http/,'ws').length));super(s,...a);}};
  const E=window.EventSource;if(E)window.EventSource=class extends E{constructor(u,i={}){super(url(u),{...i,withCredentials:true});}};
  })();`;
}

function eventBridge(prefix, context, iframeSrc, resumeUrl) {
  const safeContext = JSON.stringify(context).replace(/</g, '\\u003c');
  const safeSource = JSON.stringify(iframeSrc).replace(/</g, '\\u003c');
  const lines = [
    '(()=>{',
    "const container=document.getElementById('tg-server-game-container');",
    "const frame=document.createElement('iframe');",
    "const prefix=" + JSON.stringify(prefix) + ';',
    "const context=" + safeContext + ';',
    "const source=" + safeSource + ';',
    "const resume=" + JSON.stringify(resumeUrl).replace(/</g, '\\u003c') + ';',
    'const allowed=new Set(context.capabilities.events);',
    "frame.id='tg-server-game';",
    "frame.title='게임 활동';",
    "frame.referrerPolicy='no-referrer';",
    "frame.setAttribute('sandbox','allow-scripts allow-forms');",
    "frame.style.cssText='display:block;width:100%;height:92vh;border:0';",
    "frame.addEventListener('load',()=>{",
    '  const channel=new MessageChannel();',
    '  channel.port1.onmessage=async ({data})=>{',
    "    if(!data||data.type!=='THINKGROW_GAME_EVENT'||",
    "      typeof data.event_id!=='string'||!/^[A-Za-z0-9_-]{1,64}$/.test(data.event_id)||",
    '      !Number.isSafeInteger(data.sequence)||data.sequence<1||!allowed.has(data.event_type)||',
    '      data.publisher_id!==context.publisher_id||data.game_id!==context.game_id||',
    '      data.game_release!==context.game_release||data.content_sha256!==context.content_sha256||',
    '      data.install_id!==context.install_id||data.run_id!==context.run_id||',
    '      data.credential_epoch!==context.credential_epoch||data.source!==context.source||',
    '      !data.scope||data.scope.class_id!==context.scope.class_id||',
    '      data.scope.student_id!==context.scope.student_id||!data.payload||',
    "      typeof data.payload!=='object'||Array.isArray(data.payload))return;",
    '    try{',
    '      const body=JSON.stringify({envelope:data});',
    '      if(new TextEncoder().encode(body).byteLength>128*1024)return;',
    "      await fetch(prefix+'/__thinkgrow/events',{",
    "        method:'POST',credentials:'same-origin',",
    "        headers:{'Content-Type':'application/json'},body",
    '      });',
    '    }catch(_){ }',
    '  };',
    '  channel.port1.start();',
    '  frame.contentWindow.postMessage({',
    "    type:'THINKGROW_GAME_INIT',protocol:'thinkgrow.game-host/2',context",
    "  },'*',[channel.port2]);",
    '});',
    'container.replaceChildren(frame);',
    'frame.src=source;',
    'setTimeout(()=>location.replace(resume),55*60*1000);',
    '})();'
  ];
  return lines.join(String.fromCharCode(10));
}

function createServerGameGateway({ call, origin, hostingOrigin, controlSecret = '', allowLocalUpstream = false }) {
  const activeSockets = new Set();
  const sessionSockets = new Map(); // session_id -> Set of sockets
  const sessionRunMap = new Map(); // session_id -> run_id

  function trackSocket(sessionId, socket, runId = null) {
    activeSockets.add(socket);
    if (!sessionSockets.has(sessionId)) sessionSockets.set(sessionId, new Set());
    sessionSockets.get(sessionId).add(socket);
    if (runId) sessionRunMap.set(sessionId, runId);
    socket.on('close', () => {
      activeSockets.delete(socket);
      const set = sessionSockets.get(sessionId);
      if (set) {
        set.delete(socket);
        if (set.size === 0) {
          sessionSockets.delete(sessionId);
          sessionRunMap.delete(sessionId);
        }
      }
    });
  }

  function terminateSessionSockets(sessionId) {
    const set = sessionSockets.get(sessionId);
    if (set) {
      for (const s of set) s.destroy();
      sessionSockets.delete(sessionId);
      sessionRunMap.delete(sessionId);
    }
  }

  function terminateRunSockets(runId) {
    let terminated = 0;
    for (const [sessionId, rId] of Array.from(sessionRunMap.entries())) {
      if (rId === runId) {
        terminateSessionSockets(sessionId);
        terminated++;
      }
    }
    return terminated;
  }

  function isControlAuthorized(req) {
    if (typeof controlSecret !== 'string' || controlSecret.length < 32) return false;
    const header = req.headers.authorization;
    if (typeof header !== 'string' || !header.startsWith('Bearer ')) return false;
    const supplied = Buffer.from(header.slice(7), 'utf8');
    const expected = Buffer.from(controlSecret, 'utf8');
    return supplied.length === expected.length && crypto.timingSafeEqual(supplied, expected);
  }

  function upstream(ctx) {
    const target = new URL(ctx.origin);
    if (target.username || target.password || target.pathname !== '/' || target.search || target.hash ||
        !(target.protocol === 'https:' && target.hostname.endsWith('.run.app') && !target.port) &&
        !(allowLocalUpstream && target.protocol === 'http:' && target.hostname === '127.0.0.1')) {
      throw Error('Unapproved runtime origin');
    }
    return target;
  }

  async function authorize(req, target) {
    if (req.headers.origin && !['null', origin].includes(req.headers.origin)) {
      const e = Error('허용되지 않은 게임 접속입니다.');
      e.status = 403;
      throw e;
    }
    return call('authorize', { session_id: target.id, session: target.session });
  }

  function headers(req, ctx, target, ws = false) {
    const result = {};
    for (const [key, value] of Object.entries(req.headers)) {
      if (ALLOWED.has(key)) result[key] = value;
    }
    result.host = target.host;
    result.origin = target.origin;
    result['x-serverless-authorization'] = 'Bearer ' + ctx.id_token;
    result['x-thinkgrow-context'] = Buffer.from(JSON.stringify(ctx.context)).toString('base64url');
    if (ctx.context) {
      if (ctx.context.role) result['x-classroom-role'] = String(ctx.context.role);
      if (ctx.context.class_id) result['x-classroom-class'] = String(ctx.context.class_id);
      if (ctx.context.run_id) result['x-classroom-run-id'] = String(ctx.context.run_id);
      if (ctx.context.actor_id) result['x-classroom-actor'] = String(ctx.context.actor_id);
    }
    if (ws) {
      for (const key of ['sec-websocket-key', 'sec-websocket-version', 'sec-websocket-protocol']) {
        if (req.headers[key]) result[key] = req.headers[key];
      }
    }
    return result;
  }

  function responseHeaders(response, target, runtimeOrigin) {
    const result = {};
    for (const key of ['content-type', 'etag', 'last-modified', 'content-range', 'accept-ranges']) {
      if (response.headers[key]) result[key] = response.headers[key];
    }
    Object.assign(result, {
      'Cache-Control': 'no-store',
      'Referrer-Policy': 'no-referrer',
      'X-Content-Type-Options': 'nosniff',
      'Content-Security-Policy': "sandbox allow-scripts allow-forms; default-src " + origin + " data: blob:; script-src " + origin + " 'unsafe-inline' blob:; style-src " + origin + " 'unsafe-inline'; connect-src " + origin + " " + origin.replace(/^http/, 'ws') + "; base-uri 'none'; frame-ancestors " + origin + "; form-action " + origin,
      'Access-Control-Allow-Origin': 'null',
      'Access-Control-Allow-Credentials': 'true',
      'Vary': 'Origin'
    });
    if (response.headers.location) {
      const location = new URL(response.headers.location, runtimeOrigin + target.path);
      if (location.origin !== runtimeOrigin) throw Error('External game redirect refused');
      result.Location = target.prefix + location.pathname + location.search;
    }
    return result;
  }

  async function handle(req, res) {
    if (req.url.split('?')[0] === '/server-game-launch') {
      try {
        if (req.method !== 'POST') return error(res, 405, '게임 화면에서 입장해 주세요.');
        if (req.headers.origin !== hostingOrigin) return error(res, 403, '허용되지 않은 접속 주소입니다.');
        let raw = '', size = 0;
        for await (const chunk of req) {
          size += chunk.length;
          if (size > 16384) return error(res, 413, '요청이 너무 큽니다.');
          raw += chunk;
        }
        const result = await call('exchange', { ticket: new URLSearchParams(raw).get('ticket') });
        if (!/^[a-f0-9]{32}$/.test(result.session_id) || !/^[A-Za-z0-9_-]{32,100}$/.test(result.session)) {
          throw Error('Invalid gateway session');
        }
        const hostContext = result.host_context;
        if (!hostContext || typeof hostContext !== 'object' || Array.isArray(hostContext) ||
            typeof hostContext.publisher_id !== 'string' || !hostContext.publisher_id || hostContext.publisher_id.length > 63 ||
            typeof hostContext.game_id !== 'string' || !hostContext.game_id || hostContext.game_id.length > 32 ||
            typeof hostContext.game_release !== 'string' || !hostContext.game_release ||
            typeof hostContext.install_id !== 'string' || !hostContext.install_id ||
            typeof hostContext.run_id !== 'string' || !hostContext.run_id ||
            !Number.isSafeInteger(hostContext.credential_epoch) || hostContext.credential_epoch < 0 ||
            !['cloud_server','classroom_server','device_solo'].includes(hostContext.source) ||
            !/^[0-9a-f]{64}$/.test(hostContext.content_sha256 || '') ||
            !hostContext.scope || typeof hostContext.scope !== 'object' || Array.isArray(hostContext.scope) ||
            typeof hostContext.scope.class_id !== 'string' || !hostContext.scope.class_id ||
            (hostContext.scope.student_id !== undefined && typeof hostContext.scope.student_id !== 'string') ||
            !hostContext.capabilities || typeof hostContext.capabilities !== 'object' ||
            !Array.isArray(hostContext.capabilities.events) ||
            hostContext.capabilities.events.some(event => typeof event !== 'string' || !GAME_EVENTS.has(event)) ||
            !['none','read','read_write'].includes(hostContext.capabilities.checkpoint)) {
          throw Error('Invalid G1 host context');
        }

        const prefix = PREFIX + result.session_id;
        const entry = result.entry || '/';
        if (!entry.startsWith('/') || entry.startsWith('//') || /[\\\r\n]/.test(entry)) {
          throw Error('Invalid game entry');
        }

        // Set HttpOnly, Secure (in production/https), SameSite=Lax cookie scoped to this session prefix
        const isSecure = origin.startsWith('https:');
        const cookieVal = `${result.session_id}.${result.session}`;
        const cookiePath = `${prefix}/`;
        const cookieHeader = `tg_server_game_session=${cookieVal}; Path=${cookiePath}; HttpOnly; SameSite=${isSecure ? 'None' : 'Lax'}${isSecure ? '; Secure' : ''}; Max-Age=${result.ttl || 3600}`;

        const nonce = crypto.randomBytes(18).toString('base64');
        res.writeHead(200, {
          'Content-Type': 'text/html; charset=utf-8',
          'Cache-Control': 'no-store',
          'Referrer-Policy': 'no-referrer',
          'Set-Cookie': cookieHeader,
          'Content-Security-Policy': `default-src 'none'; frame-src 'self'; script-src 'nonce-${nonce}'; connect-src 'self'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'`
        });

        const teacher = result.role === 'teacher';
        const host = hostingOrigin.replace(/\/$/, '');
        const back = teacher ? host + '/cloud-games.html' + (result.class_id ? '?class_id=' + encodeURIComponent(result.class_id) : '') : host + '/학생용_프로그램/essay.html';
        const label = teacher ? '← 게임 관제실' : '← 학생 배움터';
        // Clean iframe URL without session token in path
        const iframeSrc = prefix + entry;
        const resume = host + '/game-server-entry.html?' + new URLSearchParams({
          resume: '1', game_id: result.game_id || hostContext.game_id,
          class_id: result.class_id || hostContext.scope.class_id, run_id: hostContext.run_id
        }).toString();
        const bridge = eventBridge(prefix, hostContext, iframeSrc, resume);
        res.end('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>게임 활동</title>' +
          '<a href="' + escape(back) + '" rel="noreferrer" style="display:inline-block;margin:12px;padding:10px 14px;border-radius:10px;background:#172033;color:#fff;font:600 14px system-ui,sans-serif;text-decoration:none">' + escape(label) + '</a>' +
          '<div id="tg-server-game-container"></div>' +
          '<script nonce="' + nonce + '">' + bridge + '</script>');
      } catch (e) {
        error(res, e.status || 503, e.status ? e.message : '게임 입장을 준비하지 못했습니다. 다시 입장해 주세요.');
      }
      return true;
    }

    const controlPath = req.url.split('?')[0];
    if (controlPath.startsWith('/api/games/server-sessions/control/')) {
      if (!isControlAuthorized(req)) return error(res, 401, '제어 요청 인증이 필요합니다.');
      if (req.method !== 'POST') return error(res, 405, '지원하지 않는 제어 요청입니다.');
      if (!/^application\/json(?:\s*;|$)/i.test(String(req.headers['content-type'] || ''))) {
        return error(res, 415, '제어 요청은 JSON 형식이어야 합니다.');
      }

      let body = '', size = 0;
      for await (const chunk of req) {
        size += chunk.length;
        if (size > 8192) return error(res, 413, '제어 요청이 너무 큽니다.');
        body += chunk;
      }

      let payload;
      try {
        payload = JSON.parse(body || '{}');
      } catch {
        return error(res, 400, '제어 요청 형식이 올바르지 않습니다.');
      }

      if (controlPath === '/api/games/server-sessions/control/terminate-run') {
        if (typeof payload.run_id !== 'string' || !/^[A-Za-z0-9_-]{1,128}$/.test(payload.run_id)) {
          return error(res, 400, '실행 회차 ID가 올바르지 않습니다.');
        }
        const count = terminateRunSockets(payload.run_id);
        res.writeHead(200, { 'content-type': 'application/json', 'cache-control': 'no-store' });
        res.end(JSON.stringify({ ok: true, terminated_run: payload.run_id, sockets_closed: count }));
        return true;
      }
      if (controlPath === '/api/games/server-sessions/control/terminate-session') {
        if (typeof payload.session_id !== 'string' || !/^[a-f0-9]{32}$/.test(payload.session_id)) {
          return error(res, 400, '게임 세션 ID가 올바르지 않습니다.');
        }
        terminateSessionSockets(payload.session_id);
        res.writeHead(200, { 'content-type': 'application/json', 'cache-control': 'no-store' });
        res.end(JSON.stringify({ ok: true, terminated_session: payload.session_id }));
        return true;
      }
      return error(res, 404, '제어 경로를 찾을 수 없습니다.');
    }

    if (!req.url.startsWith(PREFIX)) return false;
    try {
      if (req.method === 'OPTIONS') {
        if (!['null', origin].includes(req.headers.origin)) return error(res, 403, '허용되지 않은 접속입니다.');
        res.writeHead(204, {
          'Access-Control-Allow-Origin': 'null',
          'Access-Control-Allow-Credentials': 'true',
          'Access-Control-Allow-Methods': 'GET, HEAD, POST, PUT, PATCH, DELETE',
          'Access-Control-Allow-Headers': 'Content-Type, Range',
          'Vary': 'Origin'
        });
        res.end();
        return true;
      }

      const target = route(req.url, req.headers.cookie);
      const ctx = await authorize(req, target);
      const destination = upstream(ctx);

      if (!['GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS'].includes(req.method)) {
        return error(res, 405, '지원하지 않는 요청입니다.');
      }
      if (Number(req.headers['content-length'] || 0) > MAX_BODY) {
        return error(res, 413, '요청이 너무 큽니다.');
      }

      const internalPath = target.path.split('?')[0];
      if (internalPath === '/__thinkgrow/game-sdk.mjs' || internalPath === '/__thinkgrow/game-host-bootstrap.mjs') {
        let source;
        try {
          source = internalPath === '/__thinkgrow/game-sdk.mjs'
            ? fs.readFileSync(GAME_HOST_SDK_PATH, 'utf8')
            : GAME_HOST_SDK_BOOTSTRAP;
        } catch {
          return error(res, 503, '게임 호스트 SDK를 불러오지 못했습니다.');
        }
        res.writeHead(200, {
          'Content-Type': 'text/javascript; charset=utf-8',
          'Cache-Control': 'no-store',
          'Referrer-Policy': 'no-referrer',
          'X-Content-Type-Options': 'nosniff',
          'Access-Control-Allow-Origin': 'null',
          'Access-Control-Allow-Credentials': 'true',
          'Vary': 'Origin'
        });
        res.end(source);
        return true;
      }

      if (internalPath === '/__thinkgrow/events') {
        if (req.method !== 'POST') return error(res, 405, '이벤트 기록은 POST 요청만 허용됩니다.');
        if (!/^application\/json(?:\s*;|$)/i.test(String(req.headers['content-type'] || ''))) {
          return error(res, 415, '이벤트 기록은 JSON 형식이어야 합니다.');
        }
        let raw = '', size = 0;
        for await (const chunk of req) {
          size += chunk.length;
          if (size > 128 * 1024) return error(res, 413, '이벤트 요청이 너무 큽니다.');
          raw += chunk;
        }
        let payload;
        try { payload = JSON.parse(raw); } catch { return error(res, 400, '이벤트 요청 형식이 올바르지 않습니다.'); }
        if (!payload || typeof payload !== 'object' || Array.isArray(payload) ||
            !payload.envelope || typeof payload.envelope !== 'object' || Array.isArray(payload.envelope)) {
          return error(res, 400, '이벤트 봉투가 필요합니다.');
        }
        const saved = await call('event', { session_id: target.id, session: target.session, envelope: payload.envelope });
        res.writeHead(200, {
          'Content-Type': 'application/json; charset=utf-8',
          'Cache-Control': 'no-store',
          'Referrer-Policy': 'no-referrer',
          'X-Content-Type-Options': 'nosniff'
        });
        res.end(JSON.stringify(saved));
        return true;
      }

      if (target.path.split('?')[0] === '/__thinkgrow_gateway.js') {
        res.writeHead(200, {
          'Content-Type': 'application/javascript',
          'Cache-Control': 'no-store',
          'Access-Control-Allow-Origin': 'null',
          'Access-Control-Allow-Credentials': 'true'
        });
        res.end(shim(target.prefix, ctx.context, origin));
        return true;
      }

      const transport = destination.protocol === 'https:' ? https : http;
      const proxy = transport.request(destination, {
        method: req.method,
        path: target.path,
        headers: headers(req, ctx, destination),
        timeout: 300000
      }, r => {
        try {
          const h = responseHeaders(r, target, destination.origin);
          const type = String(r.headers['content-type'] || '');
          if (r.headers['content-encoding'] && r.headers['content-encoding'] !== 'identity') {
            throw Error('Unexpected encoding');
          }

          if (/text\/html|text\/css|javascript/.test(type)) {
            const chunks = [];
            let size = 0;
            r.on('data', chunk => {
              size += chunk.length;
              if (size > 4 * 1024 * 1024) r.destroy(Error('Runtime page too large'));
              else chunks.push(chunk);
            });
            r.on('end', () => {
              let value = Buffer.concat(chunks).toString('utf8');
              if (type.includes('text/html')) {
                value = value.replace(/((?:src|href|action)=["'])\/(?!\/)/gi, '$1' + target.prefix + '/');
                value = value.replace(/<(script|link|img|audio|video|source|track|iframe|object|embed)\b([^>]*)>/gi,
                  (match, tag, attrs) => {
                    const resource = attrs.match(/(?:^|\s)(?:src|href|data|poster)\s*=\s*(["'])(.*?)\1/i);
                    if (!resource || !resource[2].startsWith(target.prefix + '/')) return match;
                    if (/(?:^|\s)crossorigin\b/i.test(attrs)) {
                      attrs = attrs.replace(/(^|\s)crossorigin(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+))?/i,
                        '$1crossorigin="use-credentials"');
                    } else {
                      attrs = ' crossorigin="use-credentials"' + attrs;
                    }
                    return '<' + tag + attrs + '>';
                  });
                const sdkBoot = '<script type="module" crossorigin="use-credentials" src="' + target.prefix + '/__thinkgrow/game-host-bootstrap.mjs"></script>';
                const boot = '<script>' + shim(target.prefix, ctx.context, origin) + '</script>' + sdkBoot;
                value = /<head(?:\s[^>]*)?>/i.test(value) ? value.replace(/<head(?:\s[^>]*)?>/i, m => m + boot) : boot + value;
              } else if (type.includes('text/css')) {
                value = value.replace(/url\((['"]?)\/(?!\/)/g, 'url($1' + target.prefix + '/').replace(/(@import\s*['"])\/(?!\/)/g, '$1' + target.prefix + '/');
              } else {
                value = value.replace(/((?:from\s*|import\s*)['"])\/(?!\/)/g, '$1' + target.prefix + '/').replace(/(\bimport\s*\(\s*['"])\/(?!\/)/g, '$1' + target.prefix + '/');
              }
              res.writeHead(r.statusCode, h);
              res.end(value);
            });
          } else {
            let total = 0;
            r.on('data', chunk => {
              total += chunk.length;
              if (total > 64 * 1024 * 1024) r.destroy(Error('Runtime response too large'));
            });
            res.writeHead(r.statusCode, h);
            r.pipe(res);
          }

          r.on('error', () => error(res, 502, '게임 응답을 받지 못했습니다.'));
          let checking = false;
          const timer = setInterval(async () => {
            if (checking) return;
            checking = true;
            try {
              await authorize(req, target);
            } catch {
              r.destroy();
              res.destroy();
            } finally {
              checking = false;
            }
          }, 5000);
          res.on('close', () => {
            clearInterval(timer);
            r.destroy();
          });
        } catch {
          r.destroy();
          error(res, 502, '게임 응답을 확인하지 못했습니다.');
        }
      });

      let sent = 0;
      req.on('data', chunk => {
        sent += chunk.length;
        if (sent > MAX_BODY) {
          proxy.destroy();
          error(res, 413, '요청이 너무 큽니다.');
        }
      });
      proxy.on('timeout', () => proxy.destroy());
      proxy.on('error', () => error(res, 502, '게임 서버에 연결하지 못했습니다.'));
      res.on('close', () => proxy.destroy());
      req.pipe(proxy);
    } catch (e) {
      error(res, e.status || 403, e.status ? e.message : '게임 입장 경로를 확인해 주세요.');
    }
    return true;
  }

  async function upgrade(req, socket, head) {
    try {
      const target = route(req.url, req.headers.cookie);
      const ctx = await authorize(req, target);
      const destination = upstream(ctx);
      if (!target || !['null', origin].includes(req.headers.origin)) throw Error('Forbidden');

      const h = headers(req, ctx, destination, true);
      h.connection = 'Upgrade';
      h.upgrade = 'websocket';
      const proxy = (destination.protocol === 'https:' ? https : http).request(destination, {
        path: target.path,
        headers: h,
        timeout: 10000
      });

      proxy.on('upgrade', (response, peer, upstreamHead) => {
        trackSocket(target.id, socket, ctx.context ? ctx.context.run_id : null);
        const result = ['HTTP/1.1 101 Switching Protocols', 'Upgrade: websocket', 'Connection: Upgrade'];
        for (const key of ['sec-websocket-accept', 'sec-websocket-protocol']) {
          if (response.headers[key]) result.push(key + ': ' + response.headers[key]);
        }
        socket.write(result.join('\r\n') + '\r\n\r\n');
        if (upstreamHead.length) socket.write(upstreamHead);
        if (head.length) peer.write(head);
        socket.pipe(peer).pipe(socket);

        let checking = false;
        const timer = setInterval(async () => {
          if (checking) return;
          checking = true;
          try {
            await authorize(req, target);
          } catch {
            socket.destroy();
            peer.destroy();
          } finally {
            checking = false;
          }
        }, 5000);

        socket.on('close', () => {
          clearInterval(timer);
          peer.destroy();
        });
        socket.on('error', () => peer.destroy());
        peer.on('error', () => socket.destroy());
        peer.on('close', () => socket.destroy());
      });

      proxy.on('response', r => { r.resume(); socket.destroy(); });
      proxy.on('error', () => socket.destroy());
      proxy.on('timeout', () => proxy.destroy());
      proxy.end();
    } catch {
      socket.end('HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n');
    }
  }

  return {
    handle,
    upgrade,
    matches: value => value.startsWith(PREFIX) || value.startsWith('/api/games/server-sessions/control/'),
    close: () => {
      for (const socket of activeSockets) socket.destroy();
      sessionSockets.clear();
      sessionRunMap.clear();
    },
    terminateSessionSockets,
    terminateRunSockets
  };
}

module.exports = { createServerGameGateway, route, parseCookies };
