import { createReadStream } from 'node:fs';
import { stat } from 'node:fs/promises';
import path from 'node:path';
import { AppError } from './errors.js';

export const JSON_BODY_LIMIT = 64 * 1024;

const CONTENT_TYPES = new Map([
  ['.html', 'text/html; charset=utf-8'],
  ['.css', 'text/css; charset=utf-8'],
  ['.js', 'text/javascript; charset=utf-8'],
  ['.json', 'application/json; charset=utf-8'],
  ['.svg', 'image/svg+xml'],
  ['.ico', 'image/x-icon'],
  ['.png', 'image/png'],
  ['.woff2', 'font/woff2']
]);

const CONTENT_SECURITY_POLICY = [
  "default-src 'self'",
  "base-uri 'none'",
  "object-src 'none'",
  "frame-ancestors 'none'",
  "form-action 'self'",
  "img-src 'self' data:",
  "style-src 'self'",
  "script-src 'self'",
  "connect-src 'self'"
].join('; ');

export function setSecurityHeaders(res) {
  res.setHeader('Content-Security-Policy', CONTENT_SECURITY_POLICY);
  res.setHeader('X-Content-Type-Options', 'nosniff');
  res.setHeader('Referrer-Policy', 'no-referrer');
  res.setHeader('X-Frame-Options', 'DENY');
  res.setHeader('Cross-Origin-Opener-Policy', 'same-origin');
  res.setHeader('Cross-Origin-Resource-Policy', 'same-origin');
}

function hasJsonContentType(req) {
  const value = String(req.headers['content-type'] || '');
  return /^application\/json\b/i.test(value);
}

/**
 * JSON 본문을 읽는다. 크기 제한을 넘거나 형식이 잘못되면 AppError로 닫고,
 * 본문이 비어 있으면 빈 객체로 처리한다.
 */
export async function readJsonBody(req, limit = JSON_BODY_LIMIT) {
  const chunks = [];
  let size = 0;
  for await (const chunk of req) {
    size += chunk.length;
    if (size > limit) {
      throw new AppError(413, 'PAYLOAD_TOO_LARGE', '요청 본문이 너무 큽니다.');
    }
    chunks.push(chunk);
  }
  if (size === 0) return {};
  if (!hasJsonContentType(req)) {
    throw new AppError(415, 'UNSUPPORTED_MEDIA_TYPE', '요청 본문은 application/json 형식이어야 합니다.');
  }
  let value;
  try {
    value = JSON.parse(Buffer.concat(chunks).toString('utf8'));
  } catch {
    throw new AppError(400, 'INVALID_JSON', '요청 본문이 올바른 JSON이 아닙니다.');
  }
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    throw new AppError(400, 'INVALID_JSON', '요청 본문은 JSON 객체여야 합니다.');
  }
  return value;
}

export function sendJson(res, status, payload) {
  const body = JSON.stringify(payload);
  res.statusCode = status;
  res.setHeader('Content-Type', 'application/json; charset=utf-8');
  res.setHeader('Cache-Control', 'no-store');
  res.end(body);
}

export function sendError(res, error, logger = console) {
  if (error instanceof AppError) {
    sendJson(res, error.status, {
      error: {
        code: error.code,
        message: error.message,
        details: error.details
      }
    });
    return;
  }
  logger.error?.('[b21] unhandled error', error);
  sendJson(res, 500, {
    error: {
      code: 'INTERNAL_ERROR',
      message: '요청을 처리하지 못했습니다. 잠시 후 다시 시도해 주세요.',
      details: null
    }
  });
}

export function sendText(res, status, text) {
  res.statusCode = status;
  res.setHeader('Content-Type', 'text/plain; charset=utf-8');
  res.setHeader('Cache-Control', 'no-store');
  res.end(text);
}

/**
 * public/ 아래 정적 파일만 제공한다. 경로를 해석한 뒤 기준 디렉터리 안에
 * 있는지 확인해 상위 경로 이동(../)을 차단한다.
 */
export function createStaticHandler(root) {
  const base = path.resolve(root);

  return async function serveStatic(req, res, pathname) {
    if (req.method !== 'GET' && req.method !== 'HEAD') {
      throw new AppError(405, 'METHOD_NOT_ALLOWED', '지원하지 않는 요청 방식입니다.');
    }
    let target;
    try {
      target = decodeURIComponent(pathname);
    } catch {
      throw new AppError(404, 'NOT_FOUND', '파일을 찾을 수 없습니다.');
    }
    if (target.includes('\0')) {
      throw new AppError(404, 'NOT_FOUND', '파일을 찾을 수 없습니다.');
    }
    if (target.endsWith('/')) target += 'index.html';

    const resolved = path.resolve(base, '.' + target);
    if (resolved !== base && !resolved.startsWith(base + path.sep)) {
      throw new AppError(404, 'NOT_FOUND', '파일을 찾을 수 없습니다.');
    }

    let info;
    try {
      info = await stat(resolved);
    } catch {
      throw new AppError(404, 'NOT_FOUND', '파일을 찾을 수 없습니다.');
    }
    if (!info.isFile()) {
      throw new AppError(404, 'NOT_FOUND', '파일을 찾을 수 없습니다.');
    }

    res.statusCode = 200;
    res.setHeader('Content-Type', CONTENT_TYPES.get(path.extname(resolved).toLowerCase()) || 'application/octet-stream');
    res.setHeader('Content-Length', String(info.size));
    res.setHeader('Cache-Control', 'no-store');
    if (req.method === 'HEAD') {
      res.end();
      return;
    }
    await new Promise((resolve, reject) => {
      const stream = createReadStream(resolved);
      stream.on('error', reject);
      stream.on('end', resolve);
      stream.pipe(res);
    });
  };
}

/**
 * 상태 변경 요청은 같은 출처에서 온 것만 허용한다. B21 세션 쿠키는
 * SameSite=Lax이므로 다른 사이트의 폼 전송은 쿠키를 싣지 못하지만,
 * 이중 방어로 Origin을 확인한다.
 */
export function assertSameOrigin(req, config) {
  const origin = req.headers.origin;
  if (!origin) {
    throw new AppError(403, 'ORIGIN_REQUIRED', '요청 출처를 확인하지 못했습니다.');
  }
  const expected = config.publicOrigin
    || `${req.socket?.encrypted ? 'https' : 'http'}://${req.headers.host || ''}`;
  if (origin !== expected) {
    throw new AppError(403, 'ORIGIN_NOT_ALLOWED', '허용되지 않은 요청 출처입니다.');
  }
}
