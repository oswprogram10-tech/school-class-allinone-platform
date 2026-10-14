'use strict';
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const secret = process.env.CLASSROOM_AUTH_SECRET || crypto.randomBytes(32).toString('hex');

function sameOrigin(req) {
  return !req.headers.origin || req.headers.origin === `${req.socket.encrypted?'https':'http'}://${req.headers.host}`;
}
function classroomOrigin(req) {
  if (!req.headers.origin) return true;
  try {
    const source = new URL(req.headers.origin);
    const target = new URL(`http://${req.headers.host}`);
    return source.protocol === (req.socket.encrypted?'https:':'http:') && source.hostname === target.hostname
      && ['8000', '8080', '3000', '5000', target.port].includes(source.port);
  } catch { return false; }
}
function publicCors(req, res) {
  if (req.headers.origin && classroomOrigin(req)) {
    res.setHeader('Access-Control-Allow-Origin', req.headers.origin);
    res.setHeader('Vary', 'Origin');
  }
}
function localTeacher(req) {
  const peer = req.socket.remoteAddress;
  let hostname;
  try { hostname = new URL(`http://${req.headers.host}`).hostname; } catch { return false; }
  return ['127.0.0.1', '::1', '::ffff:127.0.0.1'].includes(peer)
    && ['localhost', '127.0.0.1', '[::1]'].includes(hostname) && sameOrigin(req);
}
function sign(expires) {
  const value = `teacher.${expires}`;
  return `${value}.${crypto.createHmac('sha256', secret).update(value).digest('hex')}`;
}
function validTeacher(req) {
  if (!sameOrigin(req)) return false;
  let port;
  try { port = new URL(`http://${req.headers.host}`).port || '80'; } catch { return false; }
  const cookies = (req.headers.cookie || '').split(';').map(v => v.trim());
  return [`classroom_teacher_${port}`, 'classroom_teacher'].some(name => {
    const cookie = cookies.find(v => v.startsWith(name + '='));
    if (!cookie) return false;
    const token = cookie.slice(name.length + 1);
    const parts = token.split('.');
    if (parts.length !== 3 || parts[0] !== 'teacher' || !/^\d+$/.test(parts[1])
        || Number(parts[1]) <= Date.now() / 1000) return false;
    const actual = Buffer.from(token);
    const expected = Buffer.from(sign(parts[1]));
    return actual.length === expected.length && crypto.timingSafeEqual(actual, expected);
  });
}
function deny(res) {
  res.writeHead(403, { 'Content-Type': 'application/json; charset=utf-8' });
  res.end(JSON.stringify({ error: '교사 PC의 localhost에서 교사용 화면을 열어주세요.' }));
  return false;
}
function requireTeacher(req, res) {
  return validTeacher(req) || deny(res);
}
function teacherPage(req, res) {
  if (localTeacher(req)) {
    const port = new URL(`http://${req.headers.host}`).port || '80';
    res.setHeader('Set-Cookie', `classroom_teacher_${port}=${sign(Math.floor(Date.now() / 1000) + 28800)}; Path=/; HttpOnly; SameSite=Strict; Max-Age=28800${req.socket.encrypted?'; Secure':''}`);
    res.setHeader('Cache-Control', 'no-store');
    return true;
  }
  return requireTeacher(req, res);
}
function safeStaticFile(base, relative) {
  try {
    const root = fs.realpathSync(base);
    const file = fs.realpathSync(path.resolve(root, relative));
    const rel = path.relative(root, file);
    if (!rel || rel === '..' || rel.startsWith(`..${path.sep}`) || path.isAbsolute(rel)) return null;
    if (rel.split(path.sep).some(p => p.startsWith('.') || ['node_modules', 'server.js', 'package.json', 'package-lock.json'].includes(p))) return null;
    if (!['.html', '.js', '.css', '.json', '.png', '.jpg', '.jpeg', '.svg', '.ico', '.webp', '.mp3', '.wav', '.ogg', '.woff', '.woff2', '.ttf', '.glb', '.gltf'].includes(path.extname(file).toLowerCase())) return null;
    return fs.statSync(file).isFile() ? file : null;
  } catch { return null; }
}
function tlsOptions() {
  const cert=process.env.CLASSROOM_TLS_CERT,key=process.env.CLASSROOM_TLS_KEY;
  if(Boolean(cert)!==Boolean(key))throw Error('Both TLS certificate and key must be configured');
  return cert&&key?{cert:fs.readFileSync(cert),key:fs.readFileSync(key),minVersion:'TLSv1.2'}:null;
}
module.exports = { sameOrigin, classroomOrigin, publicCors, localTeacher, validTeacher, requireTeacher, teacherPage, safeStaticFile, tlsOptions };
