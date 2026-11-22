'use strict';
// SHOWENTER: synthetic Chrome checks for how the teacher enters an exhibition (intro first since login, then the zoom).
// Run: node tests/run_showcase_enter_browser.js  (Playwright + an installed Chromium; NODE_PATH points at node_modules).
// A tiny local HTTP server serves the static site files plus one generated picture; every byte is made in this file.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');
const {chromium} = require('playwright');

const SITE = path.join(__dirname, '../cloud/site');
const TYPES = {'.html':'text/html; charset=utf-8', '.mjs':'text/javascript', '.js':'text/javascript', '.css':'text/css', '.json':'application/json'};
const PNG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==', 'base64');
const TOKENS = (fs.readFileSync(path.join(SITE, 'tokens.css'), 'utf8').match(/:root\s*\{[^}]*\}/) || [''])[0];
if (!TOKENS.includes('--tg-line')) throw new Error('tokens not loaded');
const SHELL = '<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>'
  + TOKENS + 'body{margin:0}</style></head><body><div id="workspace"></div><div id="notice"></div></body></html>';

function startServer() {
  const server = http.createServer((request, response) => {
    const url = new URL(request.url, 'http://127.0.0.1');
    if (url.pathname === '/shell') { response.writeHead(200, {'content-type':TYPES['.html']}); response.end(SHELL); return; }
    if (url.pathname === '/api/essay/showcase-media' || url.pathname === '/api/essay/showcase-exhibition-cover') {
      response.writeHead(200, {'content-type':'image/png'}); response.end(PNG); return;
    }
    const file = path.normalize(path.join(SITE, decodeURIComponent(url.pathname)));
    if (!file.startsWith(SITE) || !fs.existsSync(file) || !fs.statSync(file).isFile()) { response.writeHead(404); response.end('not found'); return; }
    response.writeHead(200, {'content-type':TYPES[path.extname(file)] || 'application/octet-stream'});
    fs.createReadStream(file).pipe(response);
  });
  return new Promise(resolve => server.listen(0, '127.0.0.1', () => resolve(server)));
}

(async () => {
  const server = await startServer();
  const origin = 'http://127.0.0.1:' + server.address().port;
  const executablePath = process.env.THINKGROW_TEST_BROWSER || undefined;
  const browser = await chromium.launch({headless:true, executablePath, args:['--no-sandbox']});
  try {
    async function fixture(role, {viewport = {width:1280, height:800}, reducedMotion = 'no-preference', listDelay = 0, storage = {}, bodyClass = ''} = {}) {
      const page = await browser.newPage({viewport, reducedMotion});
      page.on('pageerror', error => { throw error; });
      await page.goto(origin + '/shell');
      await page.evaluate(([entries, extraClass]) => {
        try { for (const [key, value] of Object.entries(entries)) sessionStorage.setItem(key, value); } catch (_) { /* none */ }
        if (extraClass) document.body.classList.add(extraClass);
      }, [storage, bodyClass]);
      await page.evaluate(([role, listDelay]) => {
        window.role = role;
        window.classes = role === 'teacher' ? [{id:'c1', name:'4학년 2반'}] : [];
        window.navContext = {group:'', label:''}; window.errors = [];
        window.$ = id => document.getElementById(id);
        window.el = (tag, value, props = {}) => { const node = document.createElement(tag); if (value != null) node.textContent = value; Object.assign(node, props); return node; };
        window.add = (parent, ...nodes) => { parent.append(...nodes); return parent; };
        window.card = (parent, title) => { const node = el('section'); if (title) node.append(el('h2', title)); parent.append(node); return node; };
        window.option = (select, value, label) => select.append(el('option', label, {value}));
        window.button = (label, action) => { const node = el('button', label, {type:'button'}); node.onclick = () => Promise.resolve().then(action).catch(showError); return node; };
        window.note = (parent, message) => parent.append(el('p', message));
        window.empty = (parent, message) => parent.append(el('p', message));
        window.notice = message => { $('notice').textContent = message || ''; };
        window.showError = error => { errors.push(error.message); $('notice').textContent = error.message; };
        window.appConfirm = async () => true; window.appAlert = () => {};
        window.beforeNavigate = async () => {}; window.cleanup = () => {};
        window.setNavContext = (group, label) => { window.navContext = {group, label}; }; window.renderPrimaryNav = () => {};
        window.teacherNavGroups = () => [{id:'learn', items:[]}]; window.studentNavGroups = () => [{id:'student-records', items:[]}];
        window.openUtilityPanel = async () => {};
        window.classId = role === 'teacher' ? 'c1' : '';
        window.leaveCurrentView = async () => { await beforeNavigate(); window.beforeNavigate = async () => {}; cleanup(); window.cleanup = () => {}; };
        window.mountUtilityShell = (group, label, {className = ''} = {}) => {
          setNavContext(group, label);
          const rootNode = $('workspace'); rootNode.replaceChildren();
          const content = el('div', null, {className:('utility-view ' + className).trim()}); rootNode.append(content); return content;
        };
        window.watchClassChange = () => () => {};
        window.section = (parent, title, description) => { const box = card(parent, title); if (description) box.append(el('p', description, {className:'utility-help'})); return box; };
        window.labelled = (text, control) => { const wrap = el('label', null, {className:'utility-field'}); wrap.append(el('span', text), control); return wrap; };
        const exhibitions = [
          {id:'e1', title:'봄을 그리다 여행', theme:'pink', status:'open', has_cover:true, item_count:6},
          {id:'e2', title:'표지 없는 전시', theme:'green', status:'open', has_cover:false, item_count:3},
          {id:'e3', title:'겨울 준비', theme:'blue', status:'draft', has_cover:false, item_count:0}
        ].map(row => ({description:'', starts_on:null, ends_on:null, month_label:'', ...row}));
        const itemsOf = id => id === 'e3' ? [] : Array.from({length:id === 'e1' ? 7 : 3}, (_, n) => ({
          id:`${id}w${n + 1}`, exhibition_id:id, status:'published', title:`작품 ${n + 1}`, author_kind:'student', author_label:'합성 학생' + (n + 1),
          student_name:'합성 학생' + (n + 1), content_preview:'', media_count:1, media_kinds:['image'], cover:{id:'img' + (n + 1), kind:'image'}, teacher_note:'', revision:0}));
        window.calls = [];
        window.api = async route => {
          const url = new URL(route, 'https://synthetic.invalid/'), action = url.pathname.slice(1);
          calls.push(action);
          if (action === 'memberships') return [{id:'c1', name:'4학년 2반'}];
          if (action === 'showcase-exhibitions') return exhibitions.filter(row => role === 'teacher' || row.status === 'open');
          if (action === 'showcase-items') {
            if (listDelay) await new Promise(resolve => setTimeout(resolve, listDelay));
            return itemsOf(url.searchParams.get('exhibition_id'));
          }
          throw new Error('Unexpected synthetic API: ' + action);
        };
      }, [role, listDelay]);
      await page.addScriptTag({path:path.join(SITE, 'cloud-exhibition-wheel.js')});
      await page.addScriptTag({path:path.join(SITE, 'cloud-class-showcase-ui.js')});
      await page.evaluate(() => openUtilityPanel('class-showcase', '수업하기', '전시실'));
      await page.waitForSelector('.tgx-root');
      return page;
    }
    const enterFront = page => page.evaluate(() => { [...document.querySelectorAll('.tgx-btn')].find(b => b.textContent === '들어가기').click(); });
    const backToWheel = async page => {
      await page.evaluate(() => { document.querySelector('.showcase-crumb').click(); });
      await page.waitForSelector('.tgx-root');
    };
    const seen = page => page.evaluate(() => { try { return sessionStorage.getItem('thinkgrow-showcase-intro'); } catch (_) { return 'blocked'; } });
    const count = (page, selector) => page.locator(selector).count();

    // ---- 1. first entry since the login: intro; Esc skips it, leaves no curtain, writes the mark, focuses the wall title
    {
      const page = await fixture('teacher', {storage:{'thinkgrow-login-at':'111'}});
      await enterFront(page);
      assert.equal(await count(page, '.showcase-intro'), 1, 'intro curtain');
      assert.equal(await count(page, '.showcase-enter-zoom'), 0, 'no zoom with the intro');
      assert.equal(await page.locator('.showcase-intro').getAttribute('role'), 'presentation');
      assert.equal(await page.locator('.showcase-intro-live').getAttribute('aria-live'), 'polite');
      await page.waitForFunction(() => /전시회에 들어갑니다/.test(document.querySelector('.showcase-intro-live').textContent));
      assert.equal(await page.locator('.showcase-intro-live').textContent(), '「봄을 그리다 여행」 전시회에 들어갑니다');
      assert.equal(await count(page, '.showcase-intro-word'), 3);
      await page.waitForTimeout(700);
      const tiles = await count(page, '.showcase-intro-tile');
      assert.ok(tiles >= 1 && tiles <= 6, 'tiles ' + tiles);
      assert.equal(await count(page, '.showcase-stage-in'), 0, 'stage entrance is not stacked on top');
      assert.equal(await seen(page), null, 'not marked before it ends');
      await page.keyboard.press('Escape');
      assert.equal(await count(page, '.showcase-intro'), 0, 'curtain removed');
      assert.equal(await seen(page), '111');
      assert.equal(await page.evaluate(() => document.activeElement && document.activeElement.className), 'showcase-wall-title');
      assert.equal(await page.evaluate(() => document.activeElement.getAttribute('tabindex')), '-1');
      assert.equal(await count(page, '.showcase-wall-cover'), 1, 'wall head picture for a cover exhibition');
      assert.ok(await page.evaluate(() => document.querySelector('.showcase-wall-cover').nextElementSibling.className.includes('showcase-wall-meta')));
      // 2. the next entry (same login): zoom, about 0.7s, no curtain, clone removed
      await backToWheel(page);
      await enterFront(page);
      assert.equal(await count(page, '.showcase-intro'), 0);
      assert.equal(await count(page, '.showcase-enter-zoom'), 1, 'zoom copy');
      assert.match(await page.locator('.showcase-stage').evaluate(node => node.style.minHeight), /^[0-9]+px$/, 'stage height kept during the effect');
      await page.waitForTimeout(500);
      assert.equal(await page.locator('.showcase-enter-zoom').evaluate(node => getComputedStyle(node).transform), 'none', 'the picture is not scaled (no stretch)');
      assert.equal(await page.evaluate(() => document.querySelector('.showcase-wall-cover') && getComputedStyle(document.querySelector('.showcase-wall-cover')).visibility), 'hidden');
      await page.waitForFunction(() => !document.querySelector('.showcase-enter-zoom'), null, {timeout:3000});
      assert.equal(await page.evaluate(() => getComputedStyle(document.querySelector('.showcase-wall-cover')).visibility), 'visible');
      assert.equal(await page.locator('.showcase-stage').evaluate(node => node.style.minHeight), '', 'height lock released');
      const box = await page.evaluate(() => { const r = document.querySelector('.showcase-wall-cover').getBoundingClientRect(); return {w:r.width, h:r.height}; });
      assert.ok(box.h >= 120 && box.h <= 220 && box.w > 600, JSON.stringify(box));
      // a new login (another login-at value) shows the intro again
      await backToWheel(page);
      await page.evaluate(() => sessionStorage.setItem('thinkgrow-login-at', '222'));
      await enterFront(page);
      assert.equal(await count(page, '.showcase-intro'), 1, 'intro again after a new login');
      await page.keyboard.press('Enter');
      assert.equal(await count(page, '.showcase-intro'), 0);
      assert.equal(await seen(page), '222');
      await page.close();
    }

    // ---- 3. the intro runs to its end without a key: about 2.3s, then no curtain and the mark is written
    {
      const page = await fixture('teacher', {storage:{'thinkgrow-login-at':'9'}});
      const begun = Date.now();
      await enterFront(page);
      await page.waitForFunction(() => !document.querySelector('.showcase-intro'), null, {timeout:6000});
      const took = Date.now() - begun;
      assert.ok(took > 1900 && took < 3200, 'intro took ' + took);
      assert.equal(await seen(page), '9');
      assert.equal(await page.evaluate(() => document.activeElement.className), 'showcase-wall-title');
      await page.close();
    }

    // ---- 4. a slow list: the curtain waits for the wall; no work in the exhibition: short intro without tiles
    {
      const page = await fixture('teacher', {storage:{'thinkgrow-login-at':'9'}, listDelay:1800});
      await enterFront(page);
      await page.waitForTimeout(1700);
      assert.equal(await count(page, '.showcase-intro'), 1, 'still waiting for the list');
      assert.equal(await count(page, '.showcase-wall-title'), 0);
      await page.waitForFunction(() => !document.querySelector('.showcase-intro'), null, {timeout:6000});
      assert.equal(await count(page, '.showcase-wall-title'), 1);
      await page.close();
      const empty = await fixture('teacher', {storage:{'thinkgrow-login-at':'9'}});
      await empty.locator('.tgx-stage').focus();
      await empty.keyboard.press('End');
      await empty.waitForTimeout(900);
      assert.equal((await empty.locator('.tgx-label-title').getAttribute('aria-label')), '겨울 준비');
      const started = Date.now();
      await enterFront(empty);
      await empty.waitForTimeout(400);
      assert.equal(await count(empty, '.showcase-intro-tile'), 0, 'no tiles without works');
      await empty.waitForFunction(() => !document.querySelector('.showcase-intro'), null, {timeout:4000});
      const took = Date.now() - started;
      assert.ok(took > 1300 && took < 2300, 'short intro took ' + took);
      await empty.close();
    }

    // ---- 5. zoom for an exhibition without a cover: no head picture, the copy still goes away
    {
      const page = await fixture('teacher', {storage:{'thinkgrow-login-at':'5', 'thinkgrow-showcase-intro':'5'}});
      await page.locator('.tgx-stage').focus();
      await page.keyboard.press('Home');
      await page.keyboard.press('ArrowDown'); // lands on the second exhibition
      await page.waitForTimeout(900);
      assert.equal((await page.locator('.tgx-label-title').getAttribute('aria-label')), '표지 없는 전시');
      await enterFront(page);
      assert.equal(await count(page, '.showcase-enter-zoom'), 1);
      assert.equal(await count(page, '.showcase-intro'), 0);
      await page.waitForFunction(() => !document.querySelector('.showcase-enter-zoom'), null, {timeout:3000});
      assert.equal(await count(page, '.showcase-wall-cover'), 0, 'no head picture without a cover');
      assert.equal(await count(page, '.showcase-wall-title'), 1);
      await page.close();
    }

    // ---- 6. the storage cannot be read: zoom, never the intro
    {
      const page = await fixture('teacher');
      await page.evaluate(() => { Storage.prototype.getItem = () => { throw new Error('blocked'); }; Storage.prototype.setItem = () => { throw new Error('blocked'); }; });
      await enterFront(page);
      assert.equal(await count(page, '.showcase-intro'), 0);
      assert.equal(await count(page, '.showcase-enter-zoom'), 1);
      await page.close();
    }

    // ---- 7. reduced motion: neither effect and no mark; the plain stage fade
    {
      const page = await fixture('teacher', {reducedMotion:'reduce', storage:{'thinkgrow-login-at':'7'}});
      await enterFront(page);
      assert.equal(await count(page, '.showcase-intro'), 0);
      assert.equal(await count(page, '.showcase-enter-zoom'), 0);
      await page.waitForSelector('.showcase-wall-title');
      assert.equal(await seen(page), null);
      assert.equal(await page.locator('.showcase-stage').getAttribute('data-reduced'), 'true');
      assert.equal(await count(page, '.showcase-stage-in'), 1);
      await page.close();
    }

    // ---- 8. the curtain is opaque in high contrast
    {
      const page = await fixture('teacher', {storage:{'thinkgrow-login-at':'8'}, bodyClass:'theme-high-contrast'});
      await enterFront(page);
      assert.equal(await page.locator('.showcase-intro-half').first().evaluate(node => getComputedStyle(node).backgroundColor), 'rgb(0, 0, 0)');
      await page.keyboard.press(' ');
      assert.equal(await count(page, '.showcase-intro'), 0);
      await page.close();
    }

    // ---- 9. leaving the screen mid-way clears the curtain and the copy (destroy), for both effects
    {
      const page = await fixture('teacher', {storage:{'thinkgrow-login-at':'3'}});
      await enterFront(page);
      assert.equal(await count(page, '.showcase-intro'), 1);
      await page.evaluate(() => window.cleanup());
      assert.equal(await count(page, '.showcase-intro'), 0, 'curtain removed by destroy');
      assert.equal(await seen(page), null, 'a cancelled intro is not marked as seen');
      await page.close();
      const zoom = await fixture('teacher', {storage:{'thinkgrow-login-at':'3', 'thinkgrow-showcase-intro':'3'}});
      await enterFront(zoom);
      assert.equal(await count(zoom, '.showcase-enter-zoom'), 1);
      await zoom.evaluate(() => window.cleanup());
      assert.equal(await count(zoom, '.showcase-enter-zoom'), 0, 'copy removed by destroy');
      await zoom.close();
    }

    // ---- 10. students: the same flow as before, no intro, no zoom, no head picture
    {
      const page = await fixture('student', {storage:{'thinkgrow-login-at':'4'}});
      await page.evaluate(() => { [...document.querySelectorAll('.tgx-btn')].find(b => b.textContent === '들어가기').click(); });
      assert.equal(await count(page, '.showcase-intro'), 0);
      assert.equal(await count(page, '.showcase-enter-zoom'), 0);
      await page.waitForSelector('.showcase-wall-title');
      assert.equal(await count(page, '.showcase-wall-cover'), 0);
      assert.equal(await count(page, '.showcase-stage-in'), 1);
      assert.equal(await seen(page), null);
      await page.close();
    }

    // ---- 11. 390px: the curtain covers the screen, skipping works, nothing overflows afterwards
    {
      const page = await fixture('teacher', {viewport:{width:390, height:844}, storage:{'thinkgrow-login-at':'6'}});
      await enterFront(page);
      const rect = await page.locator('.showcase-intro').evaluate(node => { const r = node.getBoundingClientRect(); return {w:r.width, h:r.height}; });
      assert.deepEqual(rect, {w:390, h:844});
      await page.mouse.click(200, 400);
      assert.equal(await count(page, '.showcase-intro'), 0, 'a tap skips');
      const sizes = await page.evaluate(() => ({scroll:document.documentElement.scrollWidth, client:document.documentElement.clientWidth}));
      assert.ok(sizes.scroll <= sizes.client, JSON.stringify(sizes));
      await page.close();
    }

    // ---- 12. the wheel hands over {card, rect} as a third argument only in the stack mode (and never in the list view)
    {
      const page = await browser.newPage({viewport:{width:1280, height:800}});
      page.on('pageerror', error => { throw error; });
      await page.goto(origin + '/shell');
      await page.addScriptTag({path:path.join(SITE, 'cloud-exhibition-wheel.js')});
      const result = await page.evaluate(() => {
        const items = [{id:'a', title:'가', theme:'green', item_count:1}, {id:'b', title:'나', theme:'pink', item_count:1}];
        const out = {};
        for (const mode of ['stack', 'drum']) {
          const host = document.createElement('div');
          host.style.cssText = 'width:900px;height:560px';
          document.body.append(host);
          const calls = [];
          const wheel = window.TGExhibitionWheel.mount(host, items, {mode, progress:1, reducedMotion:true, onEnter: (...args) => calls.push(args)});
          [...host.querySelectorAll('.tgx-btn')].find(b => b.textContent === '들어가기').click();
          const [item, index, from] = calls[0];
          out[mode] = {id:item.id, index, hasFrom:!!from, rectOk:!!from && from.rect.width > 0 && from.card === host.querySelector('.tgx-card')};
          wheel.destroy();
        }
        return out;
      });
      assert.deepEqual(result.stack, {id:'a', index:0, hasFrom:true, rectOk:true});
      assert.deepEqual(result.drum, {id:'a', index:0, hasFrom:false, rectOk:false});
      await page.close();
    }
  } finally {
    await browser.close();
    server.close();
  }
  console.log('SHOWENTER synthetic Chrome checks passed: intro, skip, zoom, new login, reduced motion, high contrast, destroy, students, 390px');
})().catch(error => { console.error(error); process.exit(1); });
