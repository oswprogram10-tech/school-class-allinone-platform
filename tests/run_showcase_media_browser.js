'use strict';
// Synthetic Chrome checks for the class showcase media/archive UI. Run with Playwright and an installed
// Chromium. A tiny local HTTP server stands in for the media route and the static viewer files; every
// byte served here is generated in this file. No real accounts, network, students or storage.
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');
const {chromium} = require('playwright');

const SITE = path.join(__dirname, '../cloud/site');
const TYPES = {'.html':'text/html; charset=utf-8', '.mjs':'text/javascript', '.js':'text/javascript', '.css':'text/css',
  '.wasm':'application/wasm', '.json':'application/json', '.txt':'text/plain'};
const PNG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==', 'base64');
// Real --tg-* values (only the :root custom properties, never tokens.css's global box-sizing reset), so borders render
// the way they do in the app and a missing box-sizing shows up as horizontal overflow.
const TOKENS = (fs.readFileSync(path.join(__dirname, '../cloud/site/tokens.css'), 'utf8').match(/:root\s*\{[^}]*\}/) || [''])[0];
if (!TOKENS.includes('--tg-line')) throw new Error('tokens not loaded');
const SHELL = '<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>' + TOKENS + 'body{margin:0}</style></head>'
  + '<body><div id="workspace"></div><div id="notice"></div></body></html>';

function minimalPdf() {
  const objects = ['<< /Type /Catalog /Pages 2 0 R >>', '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
    '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Contents 4 0 R >>', '<< /Length 0 >>\nstream\n\nendstream'];
  let out = '%PDF-1.4\n';
  const offsets = [];
  objects.forEach((body, index) => { offsets.push(out.length); out += `${index + 1} 0 obj\n${body}\nendobj\n`; });
  const xref = out.length;
  out += 'xref\n0 5\n0000000000 65535 f \n' + offsets.map(o => String(o).padStart(10, '0') + ' 00000 n \n').join('')
    + `trailer\n<< /Size 5 /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return Buffer.from(out, 'latin1');
}

function startServer() {
  const server = http.createServer((request, response) => {
    const url = new URL(request.url, 'http://127.0.0.1');
    if (url.pathname === '/shell') {
      response.writeHead(200, {'content-type':TYPES['.html']}); response.end(SHELL); return;
    }
    if (url.pathname === '/api/essay/showcase-media') {
      const id = url.searchParams.get('media_id') || '';
      if (id === 'gone') { response.writeHead(404, {'content-type':'application/json'}); response.end('{"error":"gone"}'); return; }
      if (id.startsWith('img')) { response.writeHead(200, {'content-type':'image/png'}); response.end(PNG); return; }
      if (id === 'pdf1') { response.writeHead(200, {'content-type':'application/pdf'}); response.end(minimalPdf()); return; }
      if (id === 'hwp1') { response.writeHead(200, {'content-type':'application/vnd.hancom.hwpx'}); response.end(Buffer.from('PK\u0003\u0004 not a real hwpx')); return; }
      // Audio/video bytes are not decodable; delay so a test can look at the player before it errors out.
      setTimeout(() => { response.writeHead(200, {'content-type':id.startsWith('vid') ? 'video/mp4' : 'audio/mpeg'}); response.end(Buffer.alloc(32)); }, 3000);
      return;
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
    async function fixture(role, viewport) {
      const page = await browser.newPage({viewport});
      page.on('pageerror', error => { throw error; });
      await page.goto(origin + '/shell');
      await page.evaluate(role => {
        window.role = role;
        window.classes = role === 'teacher' ? [{id:'c1', name:'합성 학급'}] : [];
        window.navContext = {group:'', label:''}; window.errors = []; window.calls = [];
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
        // Shared shell helpers (same shapes as 학생용_프로그램/essay.js); the teacher's class comes from the global classId.
        window.classId = role === 'teacher' ? 'c1' : '';
        window.leaveCurrentView = async () => { await beforeNavigate(); window.beforeNavigate = async () => {}; cleanup(); window.cleanup = () => {}; };
        window.mountUtilityShell = (group, label, {className = ''} = {}) => {
          setNavContext(group, label);
          const root = $('workspace'); root.replaceChildren();
          const content = el('div', null, {className:('utility-view ' + className).trim()}); root.append(content); return content;
        };
        window.watchClassChange = () => () => {};
        window.section = (parent, title, description) => { const box = card(parent, title); if (description) box.append(el('p', description, {className:'utility-help'})); return box; };
        window.labelled = (text, control) => { const wrap = el('label', null, {className:'utility-field'}); wrap.append(el('span', text), control); return wrap; };
        const media = [
          {id:'img1', source:'upload', kind:'image', file_name:'그림.png', byte_size:100, alt_text:'합성 그림'},
          {id:'gone', source:'answer', kind:'image', file_name:'사라진.png', byte_size:100, alt_text:''},
          {id:'vid1', source:'upload', kind:'video', file_name:'영상.mp4', byte_size:100, alt_text:''},
          {id:'aud1', source:'upload', kind:'audio', file_name:'소리.mp3', byte_size:100, alt_text:''},
          {id:'pdf1', source:'upload', kind:'document', file_name:'문서.pdf', byte_size:2000, alt_text:''},
          {id:'hwp1', source:'upload', kind:'document', file_name:'한글.hwpx', byte_size:2000, alt_text:''},
          {id:'ppt1', source:'upload', kind:'document', file_name:'발표.pptx', byte_size:2000, alt_text:''}];
        window.db = {
          active: [{id:'w1', status:'published', title:'선생님 작품', author_kind:'teacher', author_label:'선생님', student_name:'', content_preview:'본문',
            media_count:7, cover:{id:'img1', kind:'image'}, teacher_note:'', revision:0}],
          archived: [{id:'w2', status:'archived', title:'보관된 작품', author_kind:'student', author_label:'합성 학생', student_name:'합성 학생',
            content_preview:'', media_count:0, cover:null, archived_at:'2026-11-18T01:00:00+00:00', revision:3}]};
        let mediaSeq = 0;
        window.api = async (route, data) => {
          const url = new URL(route, 'https://synthetic.invalid/'), action = url.pathname.slice(1);
          calls.push({action, data, query:Object.fromEntries(url.searchParams)});
          if (action === 'memberships') return [{id:'c1', name:'합성 학급'}];
          if (action === 'students') return [{id:'s1', name:'합성 학생', number:'1'}];
          if (action === 'portfolio') return {version_trajectories:[{item_id:'v1', assignment_title:'그림 과제', version:1, excerpt:''}]};
          if (action === 'showcase-source-preview') return {title:'그림 과제', content_text:'', source_digest:'digest1',
            media:[{id:'am1', kind:'image', file_name:'그림1.png', mime_type:'image/png', byte_size:100},
                   {id:'am2', kind:'audio', file_name:'소리1.wav', mime_type:'audio/wav', byte_size:100}]};
          if (action === 'showcase-exhibitions') return [{id:'e1', title:'합성 전시', description:'', starts_on:'2026-04-01', ends_on:null,
            month_label:'4월', theme:'green', status:'open', item_count:1, has_cover:false}];
          if (action === 'showcase-items') {
            if (url.searchParams.get('exhibition_id') !== 'e1') throw new Error('showcase-items needs the exhibition id');
            if (role === 'student') return db.active.map(item => ({...item, status:undefined}));
            return url.searchParams.get('view') === 'archived' ? db.archived : db.active;
          }
          if (action === 'showcase-item-status') {
            if (data.status === 'archived') { const at = db.active.findIndex(i => i.id === data.showcase_id); const [row] = db.active.splice(at, 1);
              db.archived.push({...row, status:'archived', archived_at:'2026-11-19T01:00:00+00:00'}); return {status:'archived'}; }
            if (data.status === 'restore') { const at = db.archived.findIndex(i => i.id === data.showcase_id); const [row] = db.archived.splice(at, 1);
              db.active.push({...row, status:'hidden'}); return {status:'hidden'}; }
            return {status:data.status};
          }
          if (action === 'showcase-item-detail') return {id:'w1', title:'선생님 작품', author_kind:'teacher', author_label:'선생님', student_name:'',
            content_text:'함께 봅시다. '.repeat(30), status:'published', exhibition_id:'e1', exhibition_status:'open', media, comments:[]};
          if (action === 'showcase-media-slides') return {slides:[
            {index:1, title:'첫 슬라이드', paragraphs:['본문 하나'], images:[{name:'a.png', mime:'image/png', data_url:'data:image/png;base64,AAAA'},
              {name:'x.svg', mime:'image/svg+xml', data_url:'data:image/svg+xml;base64,AAAA'}]},
            {index:2, title:'둘째', paragraphs:[], images:[]}]};
          if (action === 'showcase-item-save') return {id:'w9', status:data.status, media_count:0};
          if (action === 'showcase-media-upload-start') return {session_id:'sess' + (++mediaSeq), chunk_size:2097152, total_chunks:Math.ceil(data.size / 2097152)};
          if (action === 'showcase-media-upload-chunk') return {received_count:data.chunk_index + 1};
          if (action === 'showcase-media-upload-complete') return {media_id:'up' + mediaSeq, kind:'image', file_name:'x', mime_type:'image/png', byte_size:1};
          if (action === 'showcase-media-discard') return {status:'deleted'};
          if (action === 'showcase-comment-submit') return {id:'m1', status:'pending', message:'선생님 확인 후 게시됩니다.'};
          throw new Error('Unexpected synthetic API: ' + action);
        };
      }, role);
      await page.addScriptTag({path:path.join(SITE, 'cloud-class-showcase-ui.js')});
      return page;
    }
    const overflow = page => page.evaluate(() => {
      const box = document.querySelector('.showcase-modal-box') || document.querySelector('.showcase-viewer');
      return {page:document.documentElement.scrollWidth, box:box ? box.scrollWidth : 0, boxClient:box ? box.clientWidth : 0};
    });
    // The list step is now a wheel: go into the only exhibition to reach the wall of works.
    const intoExhibition = async page => { await page.getByRole('button', {name:'들어가기'}).click(); await page.locator('.showcase-wall').waitFor(); };
    const file = (name, buffer, mimeType = 'application/octet-stream') => ({name, mimeType, buffer});

    // ---------------------------------------------------------------- teacher, desktop
    const teacher = await fixture('teacher', {width:1024, height:768});
    await teacher.evaluate(() => openUtilityPanel('class-showcase', '수업하기', '전시실'));
    await intoExhibition(teacher);
    assert.equal(await teacher.locator('.showcase-tabs[role=tablist] [role=tab]').count(), 2);
    assert.equal(await teacher.getByRole('tab', {name:'전시 중'}).getAttribute('aria-selected'), 'true');
    assert.equal(await teacher.getByRole('tab', {name:'보관함'}).getAttribute('aria-selected'), 'false');
    await teacher.getByText('선생님 작품 · 선생님').waitFor();
    assert.equal(await teacher.locator('.showcase-art img').count(), 1);
    assert.match(await teacher.locator('.showcase-art img').getAttribute('src'), /showcase_id=w1&media_id=img1$/);
    assert.equal(await teacher.getByRole('button', {name:'공개'}).count(), 0);
    // archive -> archive tab -> restore
    await teacher.getByRole('button', {name:'보관', exact:true}).click();
    await teacher.getByText('작품을 보관함으로 옮겼습니다.').waitFor();
    assert.deepEqual(await teacher.evaluate(() => calls.find(c => c.action === 'showcase-item-status').data),
      {class_id:'c1', showcase_id:'w1', status:'archived'});
    await teacher.getByRole('tab', {name:'보관함'}).click();
    await teacher.getByText('보관됨', {exact:true}).first().waitFor();
    assert.equal(await teacher.getByRole('tab', {name:'보관함'}).getAttribute('aria-selected'), 'true');
    assert.equal(await teacher.getByRole('button', {name:'학급에 공개'}).count(), 0);
    assert.equal(await teacher.getByRole('button', {name:'전시 숨김'}).count(), 0);
    assert.ok(await teacher.getByText(/보관일:/).count() >= 1);
    assert.ok(await teacher.evaluate(() => calls.some(c => c.action === 'showcase-items' && c.query.view === 'archived')));
    await teacher.getByRole('button', {name:'복원'}).first().click();
    await teacher.getByText('숨김 상태로 복원했습니다.').waitFor();
    assert.deepEqual(await teacher.evaluate(() => calls.filter(c => c.action === 'showcase-item-status').at(-1).data),
      {class_id:'c1', showcase_id:'w2', status:'restore'});

    // teacher-written work with attachments
    await teacher.getByRole('tab', {name:'전시 중'}).click();
    await teacher.getByRole('button', {name:'작품 걸기', exact:true}).first().click();
    await teacher.getByLabel('직접 작성').check();
    await teacher.locator('[name=showcaseTitle]').fill('선생님이 만든 전시');
    await teacher.locator('[name=showcaseBody]').fill('본문입니다.');
    const png = Buffer.concat([PNG, Buffer.from('extra')]);
    await teacher.locator('[name=showcaseFiles]').setInputFiles([file('그림.png', png, 'image/png'),
      file('가짜.exe', Buffer.from('MZ')), file('큰그림.png', Buffer.alloc(6 * 1024 * 1024))]);
    await teacher.getByText('올림 완료').waitFor();
    await teacher.getByText('올릴 수 없는 형식입니다.', {exact:false}).waitFor();
    await teacher.getByText('그림·소리·문서는 5MB까지 올릴 수 있습니다.').waitFor();
    const startCalls = await teacher.evaluate(() => calls.filter(c => c.action === 'showcase-media-upload-start').map(c => c.data));
    assert.equal(startCalls.length, 1);  // the .exe and the 6MB image never reach the server
    assert.equal(startCalls[0].sha256, crypto.createHash('sha256').update(png).digest('hex'));
    assert.equal(startCalls[0].size, png.length);
    const chunk = await teacher.evaluate(() => calls.find(c => c.action === 'showcase-media-upload-chunk').data);
    assert.equal(Buffer.from(chunk.data_b64, 'base64').equals(png), true);
    assert.equal(chunk.chunk_sha256, crypto.createHash('sha256').update(png).digest('hex'));
    // failed rows block saving until removed; "빼기" on a done row discards the pending file
    await teacher.getByRole('button', {name:'저장', exact:true}).click();
    await teacher.getByText('올리지 못한 파일은 "빼기"로 지운 뒤 저장해 주세요.').waitFor();
    await teacher.evaluate(() => { errors.length = 0; });  // that refusal was the point of the click
    for (const name of ['가짜.exe', '큰그림.png']) {
      await teacher.locator('.showcase-file-row', {hasText:name}).getByRole('button', {name:'빼기'}).click();
    }
    await teacher.getByRole('button', {name:'저장', exact:true}).click();
    await teacher.getByText('전시 작품을 저장했습니다!').waitFor();
    const savedTeacher = await teacher.evaluate(() => calls.find(c => c.action === 'showcase-item-save').data);
    assert.equal(savedTeacher.author_kind, 'teacher');
    assert.equal(savedTeacher.exhibition_id, 'e1');
    assert.equal(savedTeacher.title, '선생님이 만든 전시');
    assert.equal(savedTeacher.content_text, '본문입니다.');
    assert.deepEqual(savedTeacher.upload_media_ids, ['up1']);
    assert.ok(!('media_urls' in savedTeacher) && !('student_id' in savedTeacher));
    assert.equal(await teacher.locator('.showcase-modal').count(), 0);

    // student-work mode: the answer-media checklist feeds answer_media_ids
    await teacher.evaluate(() => { calls.length = 0; });
    await teacher.getByRole('button', {name:'작품 걸기', exact:true}).first().click();
    await teacher.locator('[name=showcaseStudent]').selectOption('s1');
    await teacher.getByRole('button', {name:'학생 작품 불러오기'}).click();
    await teacher.locator('[name=showcaseWork]').selectOption('v1');
    await teacher.getByText('그림1.png').waitFor();
    assert.equal(await teacher.locator('[name=showcaseAnswerMedia]').count(), 2);
    assert.equal(await teacher.locator('[name=showcaseAnswerMedia]:checked').count(), 2);
    assert.match(await teacher.locator('.showcase-check-row img').getAttribute('src'), /\/api\/essay\/media-download\?id=am1$/);
    await teacher.locator('[name=showcaseAnswerMedia][value=am2]').uncheck();
    await teacher.getByRole('button', {name:'저장', exact:true}).click();
    await teacher.getByText('전시 작품을 저장했습니다!').waitFor();
    const savedStudent = await teacher.evaluate(() => calls.find(c => c.action === 'showcase-item-save').data);
    assert.equal(savedStudent.author_kind, 'student');
    assert.equal(savedStudent.exhibition_id, 'e1');
    assert.equal(savedStudent.student_id, 's1');
    assert.equal(savedStudent.source_digest, 'digest1');
    assert.deepEqual(savedStudent.answer_media_ids, ['am1']);
    assert.deepEqual(savedStudent.upload_media_ids, []);
    assert.ok(!('content_text' in savedStudent));
    // changing the student clears the checklist
    await teacher.getByRole('button', {name:'작품 걸기', exact:true}).first().click();
    await teacher.locator('[name=showcaseStudent]').selectOption('s1');
    await teacher.getByRole('button', {name:'학생 작품 불러오기'}).click();
    await teacher.locator('[name=showcaseWork]').selectOption('v1');
    await teacher.getByText('그림1.png').waitFor();
    await teacher.locator('[name=showcaseStudent]').selectOption('');
    await teacher.locator('[name=showcaseStudent]').evaluate(select => select.onchange());
    assert.equal(await teacher.locator('[name=showcaseAnswerMedia]').count(), 0);
    // cancel discards what was uploaded
    await teacher.getByLabel('직접 작성').check();
    await teacher.locator('[name=showcaseFiles]').setInputFiles([file('취소용.png', png, 'image/png')]);
    await teacher.getByText('올림 완료').waitFor();
    await teacher.getByRole('button', {name:'취소'}).click();
    await teacher.waitForFunction(() => calls.some(c => c.action === 'showcase-media-discard'));
    assert.equal(await teacher.evaluate(() => calls.find(c => c.action === 'showcase-media-discard').data.class_id), 'c1');
    assert.equal(await teacher.locator('.showcase-modal').count(), 0);
    assert.deepEqual(await teacher.evaluate(() => errors), []);

    // ---------------------------------------------------------------- student, desktop: media gallery
    const student = await fixture('student', {width:900, height:900});
    await student.evaluate(() => openUtilityPanel('class-showcase', '내 기록', '전시실'));
    await intoExhibition(student);
    await student.getByText('선생님 작품 · 선생님').waitFor();
    await student.locator('.showcase-art').first().click();
    await student.locator('.showcase-viewer img[alt="합성 그림"]').waitFor();
    assert.match(await student.locator('.showcase-viewer img[alt="합성 그림"]').getAttribute('src'),
      /^\/api\/essay\/showcase-media\?class_id=c1&showcase_id=w1&media_id=img1$/);
    await student.getByText('원본 답안 자료가 삭제되었습니다.').waitFor();  // 404 on an answer reference
    assert.equal(await student.locator('.showcase-viewer video[controls]').count(), 1);
    assert.equal(await student.locator('.showcase-viewer audio[controls]').count(), 1);
    assert.equal(await student.getByRole('button', {name:'보기', exact:true}).count(), 3);  // pdf, hwpx, pptx
    assert.equal(await student.getByRole('link', {name:'내려받기'}).count(), 3);
    // image zoom stays in the same page area
    await student.locator('.showcase-viewer img[alt="합성 그림"]').click();
    await student.getByRole('button', {name:'목록으로 돌아가기'}).waitFor();
    assert.equal(await student.locator('.showcase-viewer').count(), 1);
    await student.getByRole('button', {name:'목록으로 돌아가기'}).click();
    // PDF viewer in an iframe renders page 1 on the canvas
    await student.locator('.showcase-media-item', {hasText:'문서.pdf'}).getByRole('button', {name:'보기'}).click();
    const frameHandle = await student.locator('iframe.showcase-doc-frame').elementHandle();
    assert.match(await student.locator('iframe.showcase-doc-frame').getAttribute('src'),
      /^\/showcase-doc-viewer\.html\?class_id=c1&showcase_id=w1&media_id=pdf1$/);
    const frame = await frameHandle.contentFrame();
    await frame.locator('#page[data-rendered=true]').waitFor({timeout:30000});
    assert.match(await frame.locator('#status').textContent(), /1 \/ 1 쪽/);
    // Hangul: the rhwp engine initialises; a broken file ends with the one-line format message
    await student.locator('.showcase-media-item', {hasText:'한글.hwpx'}).getByRole('button', {name:'보기'}).click();
    const hwpFrame = await (await student.locator('iframe.showcase-doc-frame').last().elementHandle()).contentFrame();
    await hwpFrame.locator('#status[data-state=error]').waitFor({timeout:60000});
    assert.match(await hwpFrame.locator('#status').textContent(), /한글 문서 형식이 올바르지 않거나/);
    // PPTX slides: text via textContent only, svg images are not shown
    await student.locator('.showcase-media-item', {hasText:'발표.pptx'}).getByRole('button', {name:'보기'}).click();
    await student.getByText('1 / 2').waitFor();
    await student.getByText('첫 슬라이드').waitFor();
    assert.equal(await student.locator('.showcase-slide img').count(), 1);
    await student.getByRole('button', {name:'다음', exact:true}).click();
    await student.getByText('2 / 2').waitFor();
    await student.keyboard.press('Escape');
    await student.locator('.showcase-wall').waitFor();
    assert.equal(await student.locator('.showcase-viewer').count(), 0);
    assert.deepEqual(await student.evaluate(() => errors), []);

    // viewer page: query validation and the unsupported-format message
    const viewer = await browser.newPage();
    await viewer.goto(origin + '/showcase-doc-viewer.html?class_id=c1&showcase_id=../x&media_id=pdf1');
    await viewer.locator('#status[data-state=error]').waitFor();
    await viewer.goto(origin + '/showcase-doc-viewer.html?class_id=c1&showcase_id=w1&media_id=pdf1');
    await viewer.locator('#page[data-rendered=true]').waitFor({timeout:30000});
    await viewer.close();

    // ---------------------------------------------------------------- 390px: no horizontal overflow
    for (const role of ['teacher', 'student']) {
      const phone = await fixture(role, {width:390, height:844});
      await phone.evaluate(() => openUtilityPanel('class-showcase', '수업하기', '전시실'));
      await intoExhibition(phone);
      await phone.locator('.showcase-art').first().waitFor();
      assert.ok((await overflow(phone)).page <= 390, role + ' list overflows');
      if (role === 'teacher') {
        await phone.getByRole('tab', {name:'보관함'}).click();
        await phone.getByRole('button', {name:'복원'}).waitFor();
        assert.ok((await overflow(phone)).page <= 390, 'archive list overflows');
        await phone.getByRole('tab', {name:'전시 중'}).click();
        await phone.getByRole('button', {name:'작품 걸기', exact:true}).first().click();
        await phone.getByLabel('직접 작성').check();
        await phone.locator('[name=showcaseTitle]').fill('아주 긴 제목 '.repeat(8));
        await phone.locator('[name=showcaseFiles]').setInputFiles([
          file('아주아주아주아주아주아주아주긴파일이름그림.png', png, 'image/png'),
          file('두번째파일이름이길어도줄이넘치지않아야합니다.png', png, 'image/png'), file('나쁜파일.exe', Buffer.from('MZ'))]);
        await phone.getByText('올릴 수 없는 형식입니다.', {exact:false}).waitFor();
        assert.equal(await phone.locator('.showcase-file-row').count(), 3);
        const modalSizes = await overflow(phone);
        assert.ok(modalSizes.page <= 390, 'create modal overflows the page: ' + JSON.stringify(modalSizes));
        assert.ok(modalSizes.box <= modalSizes.boxClient, 'create modal box overflows: ' + JSON.stringify(modalSizes));
        assert.equal(await phone.evaluate(() => getComputedStyle(document.querySelector('.showcase-modal-box')).paddingLeft), '16px');
        assert.equal(await phone.evaluate(() => getComputedStyle(document.querySelector('.showcase-modal-box')).maxHeight),
          String(Math.round(844 * 0.9 * 100) / 100) + 'px');
        await phone.getByRole('button', {name:'취소'}).click();
      }
      await phone.locator('.showcase-art').first().click();
      await phone.locator(role === 'teacher' ? '.showcase-view2 .showcase-media-item' : '.showcase-viewer .showcase-media-item').first().waitFor();
      await phone.locator('.showcase-media-item', {hasText:'문서.pdf'}).getByRole('button', {name:'보기'}).click();
      await phone.locator('iframe.showcase-doc-frame').waitFor();
      const detailSizes = await overflow(phone);
      assert.ok(detailSizes.page <= 390, role + ' detail modal overflows the page: ' + JSON.stringify(detailSizes));
      assert.ok(detailSizes.box <= detailSizes.boxClient, role + ' detail modal box overflows: ' + JSON.stringify(detailSizes));
      assert.deepEqual(await phone.evaluate(() => errors), []);
      await phone.close();
    }
    console.log('SHOW synthetic Chrome UI: media, teacher-authored, archive, viewer and 390px checks passed');
  } finally { await browser.close(); server.close(); }
})().catch(error => { console.error(error.stack || error); process.exitCode = 1; });
