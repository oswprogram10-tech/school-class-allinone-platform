// Takes the wiki photos from the local demo emulator (127.0.0.1 only).
//   ONLY=teacher|student|guardian|school-admin|public   (a role)
//   IDS=a,b                                              (single photos)
// Failed photos are collected and printed at the end; the run never stops on one.
import { createRequire } from 'node:module';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, '../..');
const require = createRequire(path.join(root, 'package.json'));
const { chromium } = require('playwright');
const launchOptions = require(path.join(root, 'tests/browser_launch_options.js'));
const sharp = createRequire(path.join(root, 'wiki/package.json'))('sharp');

const BASE = 'http://127.0.0.1:5200';
const OUT = path.join(root, 'wiki/src/assets/shots');
const FIXTURE = path.join(root, 'tmp/wiki-shots/fixture.json');
const MAX_BYTES = 300 * 1024;
const DEVICES = {
  laptop: { viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1 },
  phone: { viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true },
};

// A weekday around mid-morning in Korea, so that no future week or Sunday shows up.
function shotDate() {
  const now = new Date(Date.now() + 9 * 3600e3);
  while ([0, 6].includes(now.getUTCDay())) now.setUTCDate(now.getUTCDate() - 1);
  const [y, m, d] = [now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate()];
  return new Date(Date.UTC(y, m, d, 1, 30)); // 10:30 KST
}

// Local-only guard: the browser must never reach anything except the demo API.
function guard(context) {
  return context.route('**/*', (route) => {
    const url = new URL(route.request().url());
    if (['data:', 'blob:', 'about:'].includes(url.protocol) || url.hostname === '127.0.0.1') return route.continue();
    if (/fonts\.(googleapis|gstatic)\.com$/.test(url.hostname)) return route.abort();
    return route.abort();
  });
}

const pad = (n) => String(n).padStart(4, '0');

// Runs in the page just before the picture: secrets become fake shapes.
function maskInPage({ secrets, patterns }) {
  let counter = 0;
  const fakeFor = new Map();
  const fake = (s) => { if (!fakeFor.has(s)) fakeFor.set(s, '예시-' + String(++counter * 1111 % 10000).padStart(4, '0')); return fakeFor.get(s); };
  const regexes = patterns.map((p) => new RegExp(p, 'g'));
  const swap = (text) => {
    let out = text;
    for (const s of secrets) if (s && out.includes(s)) out = out.split(s).join(fake(s));
    for (const re of regexes) out = out.replace(re, (m) => fake(m));
    return out;
  };
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walker.nextNode()) nodes.push(walker.currentNode);
  for (const node of nodes) { const next = swap(node.nodeValue); if (next !== node.nodeValue) node.nodeValue = next; }
  for (const el of document.querySelectorAll('input, textarea')) {
    if (el.type === 'password') continue;
    const next = swap(el.value || '');
    if (next !== el.value) el.value = next;
    const ph = el.getAttribute('placeholder');
    if (ph) el.setAttribute('placeholder', swap(ph));
  }
  for (const el of document.querySelectorAll('[title],[aria-label],[href],[data-code],[value]')) {
    for (const attr of ['title', 'aria-label', 'href', 'data-code', 'value']) {
      const v = el.getAttribute(attr);
      if (v) { const next = swap(v); if (next !== v) el.setAttribute(attr, next); }
    }
  }
  // QR pictures: a grey box with "QR".
  const qrs = [...document.querySelectorAll('canvas, svg, img')].filter((el) => {
    const hint = (el.id + ' ' + (el.className && el.className.baseVal !== undefined ? el.className.baseVal : el.className) + ' ' + (el.getAttribute('alt') || '') + ' ' + (el.closest('[class*=qr i],[id*=qr i]') ? 'qr' : '')).toLowerCase();
    return /qr/.test(hint);
  });
  for (const el of qrs) {
    const r = el.getBoundingClientRect();
    if (r.width < 8 || r.height < 8) continue;
    const box = document.createElement('div');
    box.textContent = 'QR';
    box.setAttribute('data-wiki-qr', '1');
    box.style.cssText = `width:${r.width}px;height:${r.height}px;background:#d4d4d8;color:#52525b;display:flex;align-items:center;justify-content:center;font:700 ${Math.max(14, r.width / 5)}px sans-serif;border-radius:6px;flex:none`;
    el.replaceWith(box);
  }
  return { qrBoxes: qrs.length };
}

function leakCheck({ secrets, patterns }) {
  const text = document.body.innerText + '\n' + [...document.querySelectorAll('input,textarea')].filter((e) => e.type !== 'password').map((e) => e.value).join('\n');
  const found = [];
  for (const s of secrets) if (s && text.includes(s)) found.push(s.slice(0, 3) + '…');
  for (const p of patterns) if (new RegExp(p).test(text)) found.push('pattern:' + p);
  return found;
}

async function toWebp(png, file) {
  let quality = 80, buf;
  for (; quality >= 40; quality -= 10) {
    buf = await sharp(png).webp({ quality }).toBuffer();
    if (buf.length <= MAX_BYTES) break;
  }
  if (buf.length > MAX_BYTES) throw new Error('over 300KB: ' + buf.length);
  fs.writeFileSync(file, buf);
  return buf.length;
}

export async function main() {
  const { shots } = await import('./shots.mjs');
  const fx = JSON.parse(fs.readFileSync(FIXTURE, 'utf8'));
  const only = process.env.ONLY || '';
  const ids = (process.env.IDS || '').split(',').map((s) => s.trim()).filter(Boolean);
  const todo = shots.filter((s) => !s.skip && (!only || s.role === only) && (!ids.length || ids.includes(s.id)));
  if (!todo.length) { console.log('no shots selected'); return; }
  fs.mkdirSync(OUT, { recursive: true });

  const secrets = (fx.secrets || []).filter(Boolean);
  const patterns = ['SGI1\\.[A-Za-z0-9_.-]+', 'sch_[A-Za-z0-9_-]+', '#token=[A-Za-z0-9_-]+'];
  const failures = [], done = [];
  const roles = [...new Set(todo.map((s) => s.role))];
  for (const role of roles) {
    const browser = await chromium.launch(launchOptions);
    const contexts = new Map(); // account|device -> context
    try {
      for (const shot of todo.filter((s) => s.role === role)) {
        const started = Date.now();
        let page;
        try {
          const device = DEVICES[shot.device];
          const key = (shot.account || role) + '|' + shot.device;
          let context = contexts.get(key);
          const helpers = { fx, BASE, secrets, shot };
          if (!context || shot.fresh) {
            if (context) await context.close();
            context = await browser.newContext({ ...device, locale: 'ko-KR', timezoneId: 'Asia/Seoul', colorScheme: 'light', reducedMotion: 'no-preference' });
            await guard(context);
            await context.addInitScript(() => {
              try { localStorage.setItem('thinkgrow-teacher-cards', 'all'); } catch (_) { /* ignore */ }
            });
            contexts.set(key, context);
            context.__fresh = true;
          }
          page = await context.newPage();
          await page.clock.setFixedTime(shotDate());
          page.on('dialog', (d) => d.dismiss().catch(() => {}));
          const errors = [];
          page.on('pageerror', (e) => errors.push(e.message));
          Object.assign(helpers, { page, context, errors });
          await shot.run(helpers);
          await page.waitForTimeout(shot.settle ?? 600);
          if (shot.before) await shot.before(helpers);
          const pats = patterns.concat(shot.extraPatterns || []);
          await page.evaluate(maskInPage, { secrets, patterns: pats });
          const leaks = await page.evaluate(leakCheck, { secrets, patterns: pats });
          if (leaks.length) throw new Error('secret still visible: ' + leaks.join(','));
          const png = await page.screenshot({ type: 'png', fullPage: false });
          const name = shot.id + (shot.device === 'phone' ? '--phone' : '') + '.webp';
          const bytes = await toWebp(png, path.join(OUT, name));
          done.push({ id: shot.id, bytes, ms: Date.now() - started });
          console.log('ok  ', shot.id, (bytes / 1024).toFixed(0) + 'KB', Date.now() - started + 'ms');
        } catch (error) {
          failures.push({ id: shot.id, error: String(error.message || error).split('\n')[0] });
          console.log('FAIL', shot.id, String(error.message || error).split('\n')[0]);
          if (page && process.env.DEBUG_SHOTS) await page.screenshot({ path: path.join(root, 'tmp/wiki-shots/fail-' + shot.id + '.png') }).catch(() => {});
        } finally {
          if (page) await page.close().catch(() => {});
        }
      }
    } finally {
      await browser.close().catch(() => {});
    }
  }
  fs.mkdirSync(path.join(root, 'tmp/wiki-shots'), { recursive: true });
  fs.writeFileSync(path.join(root, 'tmp/wiki-shots/last-run.json'), JSON.stringify({ done, failures }, null, 2));
  console.log(`\n${done.length} taken, ${failures.length} failed`);
  for (const f of failures) console.log(' -', f.id, f.error);
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) await main();
