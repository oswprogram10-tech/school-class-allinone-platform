'use strict';
// EXHIBIT: synthetic Chrome checks for the three-step exhibition flow (wheel, wall, viewer).
// Run: node tests/run_showcase_exhibition_browser.js  (Playwright + an installed Chromium; node_modules is a junction).
// A tiny local HTTP server serves the static site files plus generated pictures; every byte is made in this file.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');
const zlib = require('node:zlib');
const {chromium} = require('playwright');

// A plain PNG of the given size (solid colour), built here so no picture file is needed.
function solidPng(width, height) {
  const crcTable = Array.from({length:256}, (_, n) => { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; return c >>> 0; });
  const crc = buffer => { let c = 0xffffffff; for (const byte of buffer) c = crcTable[(c ^ byte) & 255] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; };
  const chunk = (type, data) => {
    const body = Buffer.concat([Buffer.from(type), data]);
    const out = Buffer.alloc(8 + data.length + 4);
    out.writeUInt32BE(data.length, 0); body.copy(out, 4); out.writeUInt32BE(crc(body), 8 + data.length);
    return out;
  };
  const header = Buffer.alloc(13);
  header.writeUInt32BE(width, 0); header.writeUInt32BE(height, 4); header[8] = 8; header[9] = 2;
  const row = Buffer.alloc(1 + width * 3);
  for (let x = 0; x < width; x++) { row[1 + x * 3] = 200; row[2 + x * 3] = 120; row[3 + x * 3] = 60; }
  const raw = Buffer.concat(Array.from({length:height}, () => row));
  return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk('IHDR', header), chunk('IDAT', zlib.deflateSync(raw)), chunk('IEND', Buffer.alloc(0))]);
}

const SITE = path.join(__dirname, '../cloud/site');
const TYPES = {'.html':'text/html; charset=utf-8', '.mjs':'text/javascript', '.js':'text/javascript', '.css':'text/css',
  '.json':'application/json', '.txt':'text/plain'};
const PNG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==', 'base64');
// Real --tg-* values (only the :root custom properties, never tokens.css's global box-sizing reset), so borders render
// the way they do in the app and a missing box-sizing shows up as horizontal overflow.
const TOKENS = (fs.readFileSync(path.join(__dirname, '../cloud/site/tokens.css'), 'utf8').match(/:root\s*\{[^}]*\}/) || [''])[0];
if (!TOKENS.includes('--tg-line')) throw new Error('tokens not loaded');
const SHELL = '<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>' + TOKENS + 'body{margin:0}</style></head>'
  + '<body><div id="workspace"></div><div id="notice"></div></body></html>';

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
    async function fixture(role, viewport, {reducedMotion = 'no-preference'} = {}) {
      const page = await browser.newPage({viewport, reducedMotion});
      page.on('pageerror', error => { throw error; });
      await page.goto(origin + '/shell');
      await page.evaluate(role => {
        window.role = role;
        window.classes = role === 'teacher' ? [{id:'c1', name:'4학년 2반'}] : [];
        window.navContext = {group:'', label:''}; window.errors = []; window.calls = []; window.__raf = 0;
        const nativeRaf = window.requestAnimationFrame.bind(window);
        window.requestAnimationFrame = callback => { window.__raf += 1; return nativeRaf(callback); };
        window.$ = id => document.getElementById(id);
        window.el = (tag, value, props = {}) => { const node = document.createElement(tag); if (value != null) node.textContent = value; Object.assign(node, props); return node; };
        window.add = (parent, ...nodes) => { parent.append(...nodes); return parent; };
        window.card = (parent, title) => { const node = el('section'); if (title) node.append(el('h2', title)); parent.append(node); return node; };
        window.option = (select, value, label) => select.append(el('option', label, {value}));
        window.button = (label, action) => { const node = el('button', label, {type:'button'}); node.onclick = () => Promise.resolve().then(action).catch(showError); return node; };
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

        const months = ['3월', '4월', '5월', '6월', '9월'];
        const exhibitions = [
          {id:'e1', title:'나를 소개해요', description:'자기소개 작품 모음', starts_on:'2026-03-02', ends_on:'2026-03-31', theme:'green', status:'closed', has_cover:true},
          {id:'e2', title:'봄을 그리다', description:'', starts_on:'2026-04-01', ends_on:null, theme:'pink', status:'open', has_cover:true},
          {id:'e3', title:'우리 동네 탐험', description:'', starts_on:'2026-05-01', ends_on:null, theme:'blue', status:'open', has_cover:false},
          {id:'e4', title:'여름 과학전', description:'', starts_on:'2026-06-01', ends_on:null, theme:'amber', status:'open', has_cover:false},
          {id:'e5', title:'준비 중인 전시', description:'', starts_on:'2026-09-01', ends_on:null, theme:'violet', status:'draft', has_cover:false},
          {id:'e6', title:'지난 전시', description:'', starts_on:'2025-03-01', ends_on:null, theme:'gray', status:'archived', has_cover:false}
        ].map((row, index) => ({description:'', ends_on:null, ...row, month_label:months[index] && row.starts_on ? row.starts_on.slice(5, 7).replace(/^0/, '') + '월' : '',
          item_count:index === 4 ? 0 : 3}));
        const itemsOf = (exhibitionId, view) => exhibitionId === 'e5' || exhibitionId === 'e6' ? [] : [1, 2, 3].map(n => ({
          id:`${exhibitionId}w${n}`, exhibition_id:exhibitionId, status:'published', title:`작품 ${n}`, author_kind:'student', author_label:'합성 학생' + n,
          student_name:'합성 학생' + n, content_preview:n === 3 ? '글만 있는 작품입니다.' : '', media_count:n === 3 ? 0 : 1,
          media_kinds:n === 3 ? [] : (n === 1 ? ['image', 'video'] : ['image']), video_seconds:n === 1 ? 42 : null, cover:n === 3 ? null : {id:'img' + n, kind:'image'}, teacher_note:'', revision:0}));
        window.exhibitionDb = {exhibitions, saved:[], moved:[]};
        window.api = async (route, data) => {
          const url = new URL(route, 'https://synthetic.invalid/'), action = url.pathname.slice(1);
          calls.push({action, data, query:Object.fromEntries(url.searchParams)});
          if (action === 'memberships') return [{id:'c1', name:'4학년 2반'}];
          if (action === 'students') return [{id:'s1', name:'합성 학생', number:'1'}];
          if (action === 'showcase-exhibitions') {
            const view = url.searchParams.get('view') || 'active';
            return exhibitions.filter(row => role === 'teacher' ? (view === 'archived' ? row.status === 'archived' : row.status !== 'archived')
              : (row.status === 'open' || row.status === 'closed'));
          }
          if (action === 'showcase-items') {
            if (!url.searchParams.get('exhibition_id')) throw new Error('exhibition_id is required');
            return itemsOf(url.searchParams.get('exhibition_id'), url.searchParams.get('view'));
          }
          if (action === 'showcase-item-detail') {
            const id = url.searchParams.get('showcase_id');
            const exhibitionId = id.split('w')[0];
            const status = exhibitions.find(row => row.id === exhibitionId).status;
            return {id, class_id:'c1', exhibition_id:exhibitionId, exhibition_status:status, title:'작품 ' + id.slice(-1), author_kind:'student',
              author_label:'합성 학생' + id.slice(-1), student_name:'합성 학생', content_text:'본문 '.repeat(20), status:'published', teacher_note:'잘했어요',
              media:id.endsWith('3') ? [] : [{id:'img' + id.slice(-1), source:'upload', kind:'image', file_name:'그림.png', byte_size:100, alt_text:'합성 그림'}],
              comments:[]};
          }
          if (action === 'showcase-item-save') { exhibitionDb.saved.push(data); return {id:'new1', status:data.status, media_count:0}; }
          if (action === 'showcase-item-move') { exhibitionDb.moved.push(data); return {id:data.showcase_id, exhibition_id:data.exhibition_id}; }
          if (action === 'showcase-exhibition-save') return {id:'e9', title:data.title, status:'draft', theme:data.theme, month_label:''};
          if (action === 'showcase-exhibition-cover') return {id:data.exhibition_id, has_cover:!data.clear};
          if (action === 'showcase-comment-submit') return {id:'m1', status:'pending', message:'선생님 확인 후 게시됩니다.'};
          throw new Error('Unexpected synthetic API: ' + action);
        };
      }, role);
      await page.addScriptTag({path:path.join(SITE, 'cloud-exhibition-wheel.js')});
      await page.addScriptTag({path:path.join(SITE, 'cloud-class-showcase-ui.js')});
      return page;
    }
    const openPanel = page => page.evaluate(() => openUtilityPanel('class-showcase', '수업하기', '전시실'));
    const noOverflow = async (page, label) => {
      const sizes = await page.evaluate(() => ({scroll:document.documentElement.scrollWidth, client:document.documentElement.clientWidth}));
      assert.ok(sizes.scroll <= sizes.client, `${label} overflows: ${JSON.stringify(sizes)}`);
      // The page can have slack on its right, so also check every bordered box against its own parent: with
      // width:100% and no box-sizing:border-box the border pushes it 2px past the parent's content box.
      const escaped = await page.evaluate(() => {
        const out = [];
        for (const node of document.querySelectorAll('.showcase-app *')) {
          const style = getComputedStyle(node);
          const parent = node.parentElement;
          if (!parent || style.position === 'absolute' || style.position === 'fixed' || !(parseFloat(style.borderLeftWidth) + parseFloat(style.borderRightWidth))) continue;
          const parentStyle = getComputedStyle(parent);
          if (parentStyle.display.includes('flex') || parentStyle.display.includes('grid')) continue;
          const inner = parent.getBoundingClientRect().width - parseFloat(parentStyle.paddingLeft) - parseFloat(parentStyle.paddingRight)
            - parseFloat(parentStyle.borderLeftWidth) - parseFloat(parentStyle.borderRightWidth);
          if (node.getBoundingClientRect().width > inner + 0.5) out.push(node.className || node.tagName);
        }
        return out;
      });
      assert.deepEqual(escaped, [], `${label}: bordered boxes wider than their parent`);
    };
    const tocState = page => page.evaluate(() => {
      const toc = document.querySelector('.tgx-toc');
      return {opacity:Number(getComputedStyle(toc).opacity), hidden:toc.getAttribute('aria-hidden'), inert:toc.inert};
    });
    // Let the easing finish (about a second at 60fps); waitForFunction itself polls with rAF, so a plain timer is used.
    const settle = page => page.waitForTimeout(2500);
    const frontTitle = page => page.locator('.tgx-label-title').textContent();

    // ---------------------------------------------------------------- 1280: wheel, table of contents, wall, viewer
    const teacher = await fixture('teacher', {width:1280, height:900});
    await openPanel(teacher);
    await teacher.locator('.tgx-stage').waitFor();
    // the teacher's active view lists e1..e5 (the draft one included); the archived one is on the archive tab
    await teacher.waitForFunction(() => document.querySelectorAll('.tgx-card').length > 0);
    const cardCount = await teacher.locator('.tgx-card').count();
    assert.equal(cardCount, 5);
    assert.match(await teacher.locator('.tgx-center').textContent(), /4학년 2반 · \d{4} 전시회/);
    assert.equal(await teacher.getByRole('button', {name:'목록으로 보기'}).count(), 1);
    // ring state: the table of contents is invisible, aria-hidden and cannot be reached
    let toc = await tocState(teacher);
    assert.deepEqual([toc.opacity, toc.hidden, toc.inert], [0, 'true', true]);
    assert.equal(await teacher.locator('.tgx-stage').getAttribute('role'), 'listbox');
    assert.equal(await teacher.locator('.tgx-card[role=option]').count(), 5);
    // unfold with the mouse wheel; the table of contents fades in
    const box = await teacher.locator('.tgx-stage').boundingBox();
    await teacher.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
    await teacher.mouse.wheel(0, 900);
    await teacher.waitForFunction(() => Number(getComputedStyle(document.querySelector('.tgx-toc')).opacity) > 0.95, null, {timeout:15000});
    toc = await tocState(teacher);
    assert.deepEqual([toc.hidden, toc.inert], ['false', false]);
    assert.equal(await frontTitle(teacher), '나를 소개해요');
    // arrow keys move to the next exhibition, Enter goes in
    await teacher.locator('.tgx-stage').focus();
    await teacher.keyboard.press('ArrowDown');
    await teacher.waitForFunction(() => document.querySelector('.tgx-label-title').textContent === '봄을 그리다', null, {timeout:15000});
    assert.match(await teacher.locator('.tgx-live').textContent(), /4월 봄을 그리다, 작품 3점/);
    const activeBefore = await teacher.locator('.tgx-stage').getAttribute('aria-activedescendant');
    assert.ok(await teacher.locator('#' + activeBefore).count() === 1);
    await teacher.keyboard.press('Enter');
    await teacher.locator('.showcase-wall').waitFor();
    assert.equal(await teacher.locator('.showcase-wall-title').textContent(), '봄을 그리다');
    assert.ok(await teacher.evaluate(() => calls.some(c => c.action === 'showcase-items' && c.query.exhibition_id === 'e2')));
    assert.equal(await teacher.locator('.showcase-cell').count(), 3);
    assert.equal(await teacher.locator('.showcase-cell img').count(), 2);
    assert.equal(await teacher.locator('.showcase-art-paper').count(), 1);   // the text-only work
    assert.deepEqual(await teacher.locator('.showcase-art-play').allTextContents(), ['▶ 0:42']);   // the video's length
    assert.equal(await teacher.evaluate(() => getComputedStyle(document.querySelector('.showcase-wall')).gridTemplateColumns.split(' ').length), 4);
    await noOverflow(teacher, '1280 wall');
    // teacher tools on the wall
    for (const name of ['작품 걸기', '전시회 편집', '표지 정하기']) assert.ok(await teacher.getByRole('button', {name, exact:true}).count() >= 1, name);
    assert.equal(await teacher.getByRole('tab', {name:'보관함'}).count(), 1);
    // open work 1, go to the next with the right arrow
    await teacher.locator('.showcase-art').first().click();
    await teacher.locator('.showcase-view2').waitFor();
    assert.equal(await teacher.locator('.showcase-viewer').count(), 0);   // SHOWVIEW: the teacher has the new view, the student keeps the old one
    await teacher.getByText('1 / 3', {exact:true}).waitFor();
    assert.equal(await teacher.locator('.showcase-crumbs').textContent(), '전시회›봄을 그리다›합성 학생1의 작품');
    await teacher.keyboard.press('ArrowRight');
    await teacher.getByText('2 / 3', {exact:true}).waitFor();
    assert.equal(await teacher.locator('.showcase-viewer-title').textContent(), '작품 2');
    await noOverflow(teacher, '1280 viewer');
    // the cover is in the frame, so the teacher's body does not show the same picture again (the student's viewer is unchanged)
    await teacher.locator('.showcase-view2-info .showcase-item-note').waitFor();
    assert.equal(await teacher.locator('.showcase-view2-body img').count(), 0);
    assert.equal(await teacher.locator('.showcase-view2-body .showcase-film').count(), 0);
    assert.equal(await teacher.locator('.showcase-view2-layer.is-on img').count(), 1);
    // SHOWVIEW: the skeleton is built once. Moving on keeps the same nodes; only the picked row, the number and the frame change.
    await teacher.evaluate(() => { window.__shell = document.querySelector('.showcase-view2'); window.__list = document.querySelector('.showcase-view2-list'); window.__frame = document.querySelector('.showcase-view2-frame'); });
    assert.equal(await teacher.locator('.showcase-view2-list').getAttribute('role'), 'listbox');
    assert.equal(await teacher.locator('.showcase-view2-list').getAttribute('aria-label'), '작품 목록');
    assert.equal(await teacher.locator('.showcase-view2-row[role=option]').count(), 3);
    assert.deepEqual(await teacher.locator('.showcase-view2-row').evaluateAll(rows => rows.map(row => row.getAttribute('aria-selected'))), ['false', 'true', 'false']);
    const same = () => teacher.evaluate(() => __shell === document.querySelector('.showcase-view2') && __list === document.querySelector('.showcase-view2-list')
      && __frame === document.querySelector('.showcase-view2-frame') && __shell.isConnected && document.querySelectorAll('.showcase-view2').length === 1);
    // PC layout: list | frame, the list never taller than the frame (measured once the entrance animation is over)
    await teacher.waitForFunction(() => !document.querySelector('.showcase-stage').getAnimations().some(a => a.playState === 'running'));
    assert.equal(await teacher.evaluate(() => getComputedStyle(document.querySelector('.showcase-view2')).gridTemplateColumns.split(' ').length), 2);
    const listBox = await teacher.locator('.showcase-view2-list').boundingBox(), frameBox = await teacher.locator('.showcase-view2-frame').boundingBox();
    assert.ok(listBox.x + listBox.width <= frameBox.x + 1 && listBox.height <= frameBox.height + 1, "list beside the frame, not taller " + JSON.stringify([listBox, frameBox]));
    assert.equal(await teacher.evaluate(() => getComputedStyle(document.querySelector('.showcase-view2-frame')).borderTopLeftRadius), '16px');
    // the picked row's tab is open (author + short text); the others are shut
    await teacher.waitForTimeout(400);
    assert.deepEqual(await teacher.evaluate(() => [...document.querySelectorAll('.showcase-view2-tab')].map(tab => parseFloat(getComputedStyle(tab).height) > 0)), [false, true, false]);
    await teacher.keyboard.press('ArrowRight');
    await teacher.getByText('3 / 3', {exact:true}).waitFor();
    assert.ok(await same(), 'skeleton kept on the next work');
    // a work without a picture: the paper look inside the frame, and its text in the tab
    await teacher.locator('.showcase-view2-layer.is-on .showcase-art-paper').waitFor();
    assert.equal(await teacher.locator('.showcase-view2-layer.is-on .showcase-art-paper strong').textContent(), '작품 3');
    assert.match(await teacher.locator('.showcase-view2-row[aria-selected=true] .showcase-view2-tab-text').textContent(), /글만 있는 작품|선생님 말씀/);
    // the teacher's tools stay: status badge, the teacher's note, comment approval area, the step buttons
    assert.equal(await teacher.locator('.showcase-view2-info .showcase-badge').first().textContent(), '학급 공개');
    await teacher.locator('.showcase-view2-info .showcase-item-note').waitFor();
    assert.match(await teacher.locator('.showcase-view2-info .showcase-item-note').textContent(), /^선생님 말씀: 잘했어요/);
    assert.match(await teacher.locator('.showcase-viewer-comments').textContent(), /학생 댓글 및 승인 관리/);
    assert.equal(await teacher.getByRole('button', {name:'다음 작품'}).isDisabled(), true);
    // keyboard on the list: ArrowUp then Enter picks the previous work; ArrowDown then Enter the next; Home and End jump
    await teacher.locator('.showcase-view2-row[aria-selected=true]').focus();
    await teacher.keyboard.press('ArrowUp');
    await teacher.keyboard.press('Enter');
    await teacher.getByText('2 / 3', {exact:true}).waitFor();
    assert.equal(await teacher.locator('.showcase-view2-row[aria-selected=true] .showcase-view2-name').textContent(), '작품 2');
    await teacher.keyboard.press('ArrowDown');
    await teacher.keyboard.press('Enter');
    await teacher.getByText('3 / 3', {exact:true}).waitFor();
    await teacher.keyboard.press('Home');
    await teacher.keyboard.press('Enter');
    await teacher.getByText('1 / 3', {exact:true}).waitFor();
    await teacher.keyboard.press('End');
    await teacher.keyboard.press('Enter');
    await teacher.getByText('3 / 3', {exact:true}).waitFor();
    assert.match(await teacher.locator('.showcase-view2-live').textContent(), /^3 \/ 3, 작품 3, 합성 학생3$/);
    assert.ok(await same(), 'skeleton kept through the list keyboard');
    await teacher.getByRole('button', {name:'이전 작품'}).click();
    await teacher.getByText('2 / 3', {exact:true}).waitFor();
    assert.ok(await same(), 'skeleton kept on the buttons');
    // hovering a row previews its picture only (no detail request); leaving goes back to the picked work
    const detailCalls = () => teacher.evaluate(() => calls.filter(c => c.action === 'showcase-item-detail').length);
    const before = await detailCalls();
    await teacher.locator('.showcase-view2-row').nth(2).hover();
    await teacher.waitForFunction(() => document.querySelector('.showcase-view2-layer.is-on .showcase-art-paper'));
    assert.equal(await detailCalls(), before, 'preview does not load details');
    assert.equal(await teacher.locator('.showcase-view2-row[aria-selected=true] .showcase-view2-name').textContent(), '작품 2');
    const away = await teacher.locator('.showcase-view2-info').boundingBox();
    await teacher.mouse.move(away.x + away.width - 10, away.y + 10);
    await teacher.waitForFunction(() => document.querySelector('.showcase-view2-layer.is-on img'));
    // Escape twice: wall, then the wheel at the position we left it
    await teacher.keyboard.press('Escape');
    await teacher.locator('.showcase-wall').waitFor();
    await teacher.keyboard.press('Escape');
    await teacher.locator('.tgx-stage').waitFor();
    assert.equal(await frontTitle(teacher), '봄을 그리다');
    toc = await tocState(teacher);
    assert.equal(toc.hidden, 'false');
    await noOverflow(teacher, '1280 wheel');
    assert.deepEqual(await teacher.evaluate(() => errors), []);

    // hang a work: the exhibition id is filled in from the wall
    await teacher.keyboard.press('Enter');
    await teacher.locator('.showcase-wall').waitFor();
    await teacher.getByRole('button', {name:'작품 걸기', exact:true}).first().click();
    await teacher.getByLabel('직접 작성').check();
    await teacher.locator('[name=showcaseTitle]').fill('새 작품');
    await teacher.locator('[name=showcaseBody]').fill('본문');
    await teacher.getByRole('button', {name:'저장', exact:true}).click();
    await teacher.getByText('전시 작품을 저장했습니다!').waitFor();
    assert.equal(await teacher.evaluate(() => exhibitionDb.saved[0].exhibition_id), 'e2');
    // cover: a big picture is shrunk in the browser to a webp of at most 480px on the long side and 300KB
    await teacher.getByRole('button', {name:'표지 정하기'}).click();
    await teacher.locator('[name=exhibitionCoverFile]').setInputFiles({name:'큰그림.png', mimeType:'image/png', buffer:solidPng(1200, 800)});
    await teacher.locator('.showcase-cover-preview').waitFor({state:'visible'});
    await teacher.getByRole('button', {name:'표지로 저장'}).click();
    await teacher.getByText('표지를 저장했습니다.').waitFor();
    const coverCall = await teacher.evaluate(() => calls.find(c => c.action === 'showcase-exhibition-cover').data);
    assert.equal(coverCall.exhibition_id, 'e2');
    const coverBytes = Buffer.from(coverCall.data_base64, 'base64');
    assert.equal(coverBytes.subarray(0, 4).toString('latin1'), 'RIFF');
    assert.equal(coverBytes.subarray(8, 12).toString('latin1'), 'WEBP');
    assert.ok(coverBytes.length <= 300 * 1024);
    const coverSize = await teacher.evaluate(async b64 => {
      const bitmap = await createImageBitmap(await (await fetch('data:image/webp;base64,' + b64)).blob());
      return [bitmap.width, bitmap.height];
    }, coverCall.data_base64);
    assert.deepEqual(coverSize, [480, 320]);
    // a new exhibition from the wheel's toolbar
    await teacher.keyboard.press('Escape');
    await teacher.locator('.tgx-stage').waitFor();
    await teacher.getByRole('button', {name:'새 전시회'}).click();
    await teacher.locator('[name=exhibitionTitle]').fill('가을 전시');
    await teacher.locator('[name=exhibitionStarts]').fill('2026-10-01');
    await teacher.locator('[name=exhibitionTheme]').selectOption('teal');
    await teacher.getByRole('button', {name:'저장', exact:true}).click();
    await teacher.getByText('새 전시회를 만들었습니다.', {exact:false}).waitFor();
    assert.deepEqual(await teacher.evaluate(() => calls.find(c => c.action === 'showcase-exhibition-save').data),
      {class_id:'c1', title:'가을 전시', description:'', starts_on:'2026-10-01', ends_on:null, theme:'teal'});
    await teacher.locator('.tgx-stage').focus();
    await teacher.keyboard.press('Enter');
    await teacher.locator('.showcase-wall').waitFor();
    // move to another exhibition
    await teacher.getByRole('button', {name:'다른 전시회로 옮기기'}).first().click();
    await teacher.locator('[name=showcaseMoveTarget]').selectOption('e3');
    await teacher.getByRole('button', {name:'옮기기', exact:true}).click();
    assert.deepEqual(await teacher.evaluate(() => exhibitionDb.moved[0]), {class_id:'c1', showcase_id:'e2w1', exhibition_id:'e3'});
    // wheel stops its frame loop when idle
    await teacher.keyboard.press('Escape');
    await teacher.locator('.tgx-stage').waitFor();
    await teacher.locator('.tgx-stage').focus();
    await teacher.keyboard.press('ArrowDown');
    await settle(teacher);
    const frames = await teacher.evaluate(() => new Promise(resolve => {
      const start = window.__raf; setTimeout(() => resolve(window.__raf - start), 1000);
    }));
    assert.ok(frames >= 0 && frames <= 2, 'rAF keeps running when idle: ' + frames);
    await teacher.close();

    // ---------------------------------------------------------------- student: no draft, closed exhibition has no comment box
    const student = await fixture('student', {width:1280, height:900});
    await openPanel(student);
    await student.locator('.tgx-stage').waitFor();
    assert.equal(await student.locator('.tgx-card').count(), 4);
    assert.equal(await student.getByText('준비 중인 전시', {exact:false}).count(), 0);
    assert.equal(await student.getByRole('button', {name:'새 전시회'}).count(), 0);
    assert.equal(await student.getByRole('button', {name:'편집'}).count(), 0);
    await student.locator('.tgx-stage').focus();
    await student.keyboard.press('ArrowDown');
    await student.waitForFunction(() => document.querySelector('.tgx-label-title').textContent === '나를 소개해요', null, {timeout:15000});
    await student.keyboard.press('Enter');            // closed exhibition
    await student.locator('.showcase-wall').waitFor();
    assert.equal(await student.getByRole('button', {name:'작품 걸기'}).count(), 0);
    await student.locator('.showcase-art').first().click();
    await student.locator('.showcase-viewer').waitFor();
    await student.getByText('끝난 전시회라 댓글을 더 쓸 수 없어요.').waitFor();
    assert.equal(await student.locator('.showcase-comment-input').count(), 0);
    await student.keyboard.press('Escape');
    await student.keyboard.press('Escape');
    await student.locator('.tgx-stage').waitFor();
    await student.keyboard.press('Enter');            // the wheel kept its place: still the first (closed) one
    await student.locator('.showcase-wall').waitFor();
    assert.equal(await student.locator('.showcase-wall-title').textContent(), '나를 소개해요');
    await student.keyboard.press('Escape');
    await student.locator('.tgx-stage').focus();
    await student.keyboard.press('ArrowDown');        // open exhibition: comment box and the request
    await student.waitForFunction(() => document.querySelector('.tgx-label-title').textContent === '봄을 그리다', null, {timeout:15000});
    await student.keyboard.press('Enter');
    await student.locator('.showcase-art').first().click();
    await student.locator('.showcase-comment-input textarea').fill('멋져요');
    await student.getByRole('button', {name:'댓글 등록'}).click();
    await student.getByText('선생님 확인 중').waitFor();
    assert.deepEqual(await student.evaluate(() => calls.find(c => c.action === 'showcase-comment-submit').data),
      {class_id:'c1', showcase_id:'e2w1', content:'멋져요'});
    // swipe to the next work (pointer drag of more than 40px, mostly horizontal)
    const main = await student.locator('.showcase-viewer-main').boundingBox();
    await student.mouse.move(main.x + main.width - 20, main.y + 20);
    await student.mouse.down();
    await student.mouse.move(main.x + main.width - 120, main.y + 24, {steps:4});
    await student.mouse.up();
    await student.getByText('2 / 3', {exact:true}).waitFor();
    assert.deepEqual(await student.evaluate(() => errors), []);
    await student.close();

    // ---------------------------------------------------------------- reduced motion: instant move, list view available
    const calm = await fixture('student', {width:1280, height:900}, {reducedMotion:'reduce'});
    await openPanel(calm);
    await calm.locator('.tgx-stage').waitFor();
    assert.equal(await calm.getByRole('button', {name:'목록으로 보기'}).count(), 1);
    await calm.locator('.tgx-stage').focus();
    await calm.keyboard.press('ArrowDown');
    // no easing: the unfolded state is there right away (the frame counter does not move)
    const instant = await calm.evaluate(() => ({title:document.querySelector('.tgx-label-title').textContent,
      toc:Number(getComputedStyle(document.querySelector('.tgx-toc')).opacity), raf:window.__raf}));
    assert.equal(instant.title, '나를 소개해요');
    assert.equal(instant.toc, 1);
    await calm.keyboard.press('ArrowDown');
    assert.equal(await frontTitle(calm), '봄을 그리다');
    assert.equal(await calm.evaluate(() => window.__raf), instant.raf);
    await calm.getByRole('button', {name:'목록으로 보기'}).click();
    assert.equal(await calm.locator('.tgx-list li').count(), 4);
    await calm.locator('.tgx-list button').nth(1).click();
    await calm.locator('.showcase-wall').waitFor();
    assert.equal(await calm.locator('.showcase-wall-title').textContent(), '봄을 그리다');
    assert.equal(await calm.evaluate(() => document.querySelector('.showcase-stage').dataset.reduced), 'true');
    await calm.close();

    // ---------------------------------------------------------------- 390px: all three steps, both roles
    for (const role of ['teacher', 'student']) {
      const phone = await fixture(role, {width:390, height:844});
      await openPanel(phone);
      await phone.locator('.tgx-stage').waitFor();
      await noOverflow(phone, role + ' 390 wheel (ring)');
      assert.equal(await phone.locator('.tgx-toc').evaluate(node => getComputedStyle(node).display), 'none');   // no table of contents on a phone
      // the teacher's stack slider has its own number between the buttons; the student's drum keeps the toolbar count
      assert.match(await phone.locator(role === 'teacher' ? '.tgx-nav-num' : '.tgx-count').textContent(), /^\d+ \/ \d+$/);
      await phone.locator('.tgx-stage').focus();
      await phone.keyboard.press('ArrowDown');
      await phone.waitForFunction(() => Number(getComputedStyle(document.querySelector('.tgx-label')).opacity) >= 0.99, null, {timeout:15000});
      await noOverflow(phone, role + ' 390 wheel (drum)');
      await phone.keyboard.press('Enter');
      await phone.locator('.showcase-wall').waitFor();
      assert.equal(await phone.evaluate(() => getComputedStyle(document.querySelector('.showcase-wall')).gridTemplateColumns.split(' ').length), 2);
      await noOverflow(phone, role + ' 390 wall');
      await phone.locator('.showcase-art').first().click();
      const viewerClass = role === 'teacher' ? '.showcase-view2' : '.showcase-viewer';
      await phone.locator(viewerClass).waitFor();
      await noOverflow(phone, role + ' 390 viewer');
      assert.equal(await phone.evaluate(selector => getComputedStyle(document.querySelector(selector)).gridTemplateColumns.split(' ').length, viewerClass), 1);
      if (role === 'teacher') {
        // SHOWVIEW phone: the frame, then a horizontal row of small pictures with titles; no tabs
        await phone.waitForFunction(() => !document.querySelector('.showcase-stage').getAnimations().some(a => a.playState === 'running'));
        const frameBox = await phone.locator('.showcase-view2-frame').boundingBox(), rowBox = await phone.locator('.showcase-view2-list').boundingBox();
        assert.ok(rowBox.y >= frameBox.y + frameBox.height - 1, 'row below the frame');
        assert.equal(await phone.evaluate(() => { const s = getComputedStyle(document.querySelector('.showcase-view2-list')); return s.display + ' ' + s.overflowX + ' ' + s.scrollSnapType; }), 'flex auto x mandatory');
        assert.equal(await phone.locator('.showcase-view2-tab').first().evaluate(node => getComputedStyle(node).display), 'none');
        const cell = await phone.locator('.showcase-view2-row').first().boundingBox();
        assert.equal(Math.round(cell.width), 80);
        const thumb = await phone.locator('.showcase-view2-thumb').first().boundingBox();
        assert.deepEqual([Math.round(thumb.width), Math.round(thumb.height)], [64, 64]);
        assert.equal(await phone.locator('.showcase-view2-row[aria-selected=true]').evaluate(node => getComputedStyle(node).borderTopWidth), '2px');
      }
      assert.deepEqual(await phone.evaluate(() => errors), []);
      await phone.close();
    }
    console.log('EXHIBIT synthetic Chrome UI: wheel, table of contents, wall, viewer, reduced motion, idle frames and 390px checks passed');
  } finally { await browser.close(); server.close(); }
})().catch(error => { console.error(error.stack || error); process.exitCode = 1; });
