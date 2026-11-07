'use strict';
// Real Chromium + actual locally-owned API/Auth/Firestore/Storage. No fulfilled
// routes, mocked cookies, provider calls, live accounts, or production services.
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const output = path.join(__dirname, 'device-results');
const stamp = new Date().toISOString().replace(/[:.]/g, '-') + '-' + crypto.randomBytes(3).toString('hex');
const prefix = path.join(output, 'online-stage2-' + stamp);
const report = {kind: 'real Chromium + owned demo-think-grow API/Auth/Firestore/Storage',
  capturedAt: new Date().toISOString(), mockedBackend: false, productionMutations: false,
  physicalDevicesTested: 0, schoolWifiTested: false, checks: [], pageErrors: [], blockedExternalOrigins: [], passed: false};
let browser, fixture, current = 'startup';
const checked = name => { report.checks.push(name); console.log('Stage2 browser: ' + name); };
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
async function eventually(check, label, timeout = 12000) {
  const until = Date.now() + timeout;
  while (Date.now() < until) { if (await check()) return; await sleep(150); }
  throw Error('Timed out: ' + label);
}
async function api(context, url, payload, expected = 200) {
  const response = await context.request.fetch(fixture.origin + url, {method: payload === undefined ? 'GET' : 'POST',
    headers: {Origin: fixture.origin}, ...(payload === undefined ? {} : {data: payload})});
  if (response.status() !== expected) { let data; try { data = await response.json(); } catch {} throw Error(url.split('?')[0] + ': expected ' + expected + ', got ' + response.status() + ' (' + (data?.code || '') + ')'); }
  return response.json();
}
async function context() {
  const ctx = await browser.newContext({viewport: {width: 1366, height: 900}, locale: 'ko-KR'});
  await ctx.route('**/*', route => {
    const url = new URL(route.request().url());
    if (url.origin === fixture.origin || ['data:', 'blob:', 'about:', 'chrome-extension:'].includes(url.protocol)) return route.continue();
    if (!report.blockedExternalOrigins.includes(url.origin)) report.blockedExternalOrigins.push(url.origin);
    return route.abort(); // Never supply a fake successful API response.
  });
  ctx.on('page', page => {
    page.on('pageerror', error => report.pageErrors.push({step: current, message: error.message.slice(0, 300)}));
    page.on('dialog', dialog => dialog.accept()); // Synthetic submit/review confirmations only.
  });
  return ctx;
}
async function login(ctx, teacher) {
  const page = await ctx.newPage(); await page.goto(fixture.origin);
  await page.locator('#login-form input[name=login]').fill(teacher.login);
  await page.locator('#login-form input[name=password]').fill(teacher.password);
  await page.locator('#login-form button').click();
  await page.locator('#workspace').waitFor({state: 'visible'});
  await page.locator('#auth').waitFor({state: 'hidden', timeout: 5000});
  return page;
}
async function qrLogin(ctx, student, lesson) {
  const page = await ctx.newPage();
  const card = lesson.cards.find(row => row.name === student.name); assert(card);
  await page.goto(fixture.origin + '/학생용_프로그램/lesson-entry.html#token=' + card.token);
  await page.locator('input[name=login]').fill(student.login);
  await page.locator('input[name=password]').fill(student.code);
  await page.getByRole('button', {name: 'QR 확인 후 로그인'}).click();
  await page.waitForURL(url => decodeURIComponent(url.pathname) === '/학생용_프로그램/essay.html');
  await page.getByRole('heading', {name: '오늘의 과제·학습 기록'}).waitFor();
  assert.equal(new URL(page.url()).hash, '');
  return page;
}
(async () => {
  try {
    let raw = ''; for await (const chunk of process.stdin) raw += chunk; fixture = JSON.parse(raw);
    report.emulatorRegressionIncluded = fixture.emulatorRegressionIncluded === true;
    const target = new URL(fixture.origin);
    assert.equal(target.protocol, 'http:'); assert.equal(target.hostname, '127.0.0.1');
    browser = await chromium.launch(require('./browser_launch_options'));
    const a = await context(), b = await context(), student = await context(), foreign = await context(), guest = await context();
    current = 'unauthenticated entry';
    const publicPage = await guest.newPage(); await publicPage.goto(fixture.origin);
    await publicPage.getByRole('heading', {name: '교사 로그인', exact: true}).waitFor();
    assert.equal(await publicPage.locator('#primary-nav').isVisible(), false);
    assert.equal(await publicPage.locator('#cloud-game-link').count(), 0);
    assert.equal(await publicPage.locator('#cloud-vote-link').count(), 0);
    await publicPage.setViewportSize({width: 390, height: 844});
    assert(await publicPage.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
    fs.mkdirSync(output, {recursive: true}); await publicPage.screenshot({path: prefix + '-login-phone.png', fullPage: true});
    await publicPage.goto(fixture.origin + '/학생용_프로그램/essay.html');
    assert.equal(await publicPage.locator('#login-form').isVisible(), false);
    await api(guest, '/api/essay/classes', undefined, 401);
    checked('single teacher login entry; hidden game/vote; QR-only student entry; phone layout');
    current = 'teacher login and policy gate';
    const ta = await login(a, fixture.teachers.a), tb = await login(b, fixture.teachers.b);
    const pendingContext = await context(), pendingPage = await login(pendingContext, fixture.teachers.pending);
    await pendingPage.getByRole('heading', {name: '처음 사용하기 · 교사 개인 운영 설정'}).waitFor();
    await api(pendingContext, '/api/essay/classes', undefined, 409);
    checked('real teacher password login; unconfirmed-school data gate remains closed');
    current = 'teacher-owned roster isolation';
    const classesA = await api(a, '/api/essay/classes'), classesB = await api(b, '/api/essay/classes');
    assert.deepEqual(classesA.map(row => row.id), [fixture.classes.a.id]);
    assert.deepEqual(classesB.map(row => row.id), [fixture.classes.b.id]);
    await api(a, '/api/essay/students?class_id=' + fixture.classes.b.id, undefined, 403);
    await api(b, '/api/essay/students?class_id=' + fixture.classes.a.id, undefined, 403);
    checked('separate teacher accounts see only their own class and cannot read the other teacher roster');
    current = 'student QR login';
    await api(guest, '/api/essay/login', {login: fixture.students[0].login, password: fixture.students[0].code}, 403);
    const sp = await qrLogin(student, fixture.students[0], fixture.lessons[0]);
    const fp = await qrLogin(foreign, fixture.students[2], fixture.lessons[1]);
    const card = fixture.lessons[0].cards.find(row => row.name === fixture.students[0].name);
    await api(guest, '/api/essay/lesson-login', {login: fixture.students[0].login, password: fixture.students[0].code, token: card.token}, 401);
    checked('real one-use QR login for two classes; password-only entry and QR replay denied');
    current = 'seven student question types';
    for (const assignment of fixture.assignments) {
      await sp.goto(fixture.origin + '/학생용_프로그램/essay.html');
      await sp.locator('[data-assignment-id="' + assignment.id + '"]').getByRole('button', {name: '문제·답안·피드백 보기'}).click();
      await sp.getByRole('heading', {name: assignment.title, exact: true}).waitFor();
      assert(!((await sp.locator('body').textContent()).includes('SYNTHETIC-PRIVATE-MODEL')));
      switch (assignment.kind) {
        case 'essay': await sp.locator('textarea[name=body]').fill('햇볕 아래 물이 수증기로 증발했습니다. 합성 관찰 답안입니다.'); break;
        case 'true_false': await sp.getByRole('button', {name: '⭕ 참 (True)', exact: true}).click(); break;
        case 'multiple_choice': await sp.getByRole('radio').filter({hasText: '증발'}).click(); break;
        case 'matching':
          await sp.getByLabel('낙타에 연결할 항목').selectOption({label: '사막'});
          await sp.getByLabel('북극곰에 연결할 항목').selectOption({label: '빙하'}); break;
        case 'ordering':
          for (let move = 0; move < 3; move++) {
            const rows = sp.locator('.ordering-item');
            if (await rows.count() === 0) throw Error('Ordering widget rows missing');
            if ((await rows.first().textContent()).includes('알')) break;
            await rows.filter({hasText: '알'}).getByRole('button', {name: '▲ 위로', exact: true}).click();
          }
          // Touch a control even when the initial random order is already correct.
          if (await sp.locator('.ordering-item').first().getByRole('button', {name: '▼ 아래로', exact: true}).isEnabled()) {
            await sp.locator('.ordering-item').first().getByRole('button', {name: '▼ 아래로', exact: true}).click();
            await sp.locator('.ordering-item').filter({hasText: '알'}).getByRole('button', {name: '▲ 위로', exact: true}).click();
          } break;
        case 'short_answer': await sp.getByLabel('단답형 답안', {exact: true}).fill('증발'); break;
        case 'fill_in_blank': await sp.getByLabel('빈칸 gap-a', {exact: true}).fill('증발'); break;
      }
      await sp.getByRole('button', {name: '제출하기', exact: true}).click();
      await sp.getByText(/^제출 완료 ·/).waitFor();
      const saved = await api(student, '/api/essay/detail?assignment_id=' + assignment.id);
      assert.equal(saved.answer.submission_status, 'submitted');
      assert.equal(saved.problem.model_answer, undefined);
      await api(foreign, '/api/essay/detail?assignment_id=' + assignment.id, undefined, 403);
    }
    checked('all seven question widgets submitted through real UI and persisted; answers hidden; foreign class denied');
    await sp.screenshot({path: prefix + '-student-submitted.png', fullPage: true});
    current = 'student profile sees only explicitly published result';
    const resultAssignment = fixture.assignments[0];
    const submissions = await api(a, '/api/essay/submissions?assignment_id=' + resultAssignment.id);
    const ownSubmission = submissions.students.find(row => row.student_id === fixture.students[0].id);
    assert(ownSubmission?.version?.id);
    const feedback = '합성 교사 공개 피드백';
    const scores = Object.fromEntries(submissions.problem.rubrics.map(rubric =>
      [rubric.id, Math.min(4, rubric.max_score)]));
    const expectedScore = Object.values(scores).reduce((sum, score) => sum + score, 0);
    const grade = await api(a, '/api/essay/grade', {answer_version_id: ownSubmission.version.id,
      scores, feedback, confirm: true});
    const beforePublish = await api(student, '/api/essay/detail?assignment_id=' + resultAssignment.id);
    assert.equal(beforePublish.result, null);
    await api(a, '/api/essay/publish', {grading_id: grade.grading_id});
    const visibleResult = await api(student, '/api/essay/detail?assignment_id=' + resultAssignment.id);
    assert.equal(visibleResult.result.feedback, feedback);
    assert.equal(visibleResult.result.total_score, expectedScore);
    await api(foreign, '/api/essay/detail?assignment_id=' + resultAssignment.id, undefined, 403);
    await api(b, '/api/essay/submissions?assignment_id=' + resultAssignment.id, undefined, 403);
    await sp.goto(fixture.origin + '/학생용_프로그램/essay.html');
    await sp.locator('[data-assignment-id="' + resultAssignment.id + '"]')
      .getByRole('button', {name: '문제·답안·피드백 보기'}).click();
    await sp.getByRole('heading', {name: resultAssignment.title, exact: true}).waitFor();
    await sp.getByText(feedback, {exact: true}).waitFor();
    checked('student browser profile sees own published result only; private and foreign results stay hidden');
    current = 'teacher problem bundle sharing';
    await ta.getByRole('button', {name: '수업 자료', exact: true}).click();
    await ta.getByRole('button', {name: '수업 템플릿·AI 약속', exact: true}).click();
    await ta.locator('[name=shareProblemSelect]').selectOption(fixture.assignments.map(row => row.problem_id));
    await ta.locator('[name=shareRightsAck]').check(); await ta.locator('[name=sharePrivacyAck]').check();
    await ta.getByRole('button', {name: '선택한 문제를 교사 자료실에 게시'}).click();
    await ta.getByText('문제 묶음을 교사 자료실에 게시했습니다. 로그인한 교사만 열람할 수 있습니다.', {exact: true}).waitFor();
    await tb.getByRole('button', {name: '수업 자료', exact: true}).click();
    await tb.getByRole('button', {name: '수업 템플릿·AI 약속', exact: true}).click();
    await tb.getByRole('button', {name: '내용 검토 후 가져오기', exact: true}).click();
    await tb.locator('[name=sharedProblemReview]').check();
    await tb.getByRole('button', {name: '검토한 문제를 내 문제은행에 복사'}).click();
    await eventually(async () => (await api(b, '/api/essay/problems')).length === 7, 'seven imported problem copies');
    const copies = await api(b, '/api/essay/problems');
    assert(copies.every(row => !fixture.assignments.some(original => original.problem_id === row.id)));
    await api(student, '/api/essay/problem-shares', undefined, 403);
    const copy = copies.find(row => row.question_type === 'essay');
    const copiedProblem = copy;
    assert.equal(copiedProblem.attachments.length, 1);
    const binary = await b.request.get(fixture.origin + '/api/essay/attachment?id=' + copiedProblem.attachments[0].id);
    assert.equal(binary.status(), 200); assert.deepEqual(await binary.body(), Buffer.from(fixture.files.pdf, 'base64'));
    checked('seven-type problem bundle published/copied via real UI; attachment bytes preserved; student catalog denied');
    current = 'together inquiry and PDF/PPTX';
    await sp.goto(fixture.origin + '/학생용_프로그램/inquiry.html?code=' + fixture.activity.entry_code);
    await sp.locator('#workspaceSection').waitFor({state: 'visible'});
    await sp.locator('#tabBtnFiles').click();
    for (const kind of ['pdf', 'pptx']) {
      await sp.locator('#groupFileInput').setInputFiles({name: 'stage2-synthetic.' + kind,
        mimeType: kind === 'pdf' ? 'application/pdf' : 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
        buffer: Buffer.from(fixture.files[kind], 'base64')});
      await sp.locator('.file-item-card').filter({hasText: 'stage2-synthetic.' + kind}).waitFor();
    }
    const ppt = sp.locator('.file-item-card').filter({hasText: 'stage2-synthetic.pptx'});
    await ppt.getByRole('button', {name: '🖥️ 열람 및 발표'}).click();
    await sp.locator('#viewerSlideCanvas').getByText('Stage2 Synthetic Slide', {exact: true}).waitFor();
    await sp.locator('#viewerBtnClose').click();
    const pdf = sp.locator('.file-item-card').filter({hasText: 'stage2-synthetic.pdf'});
    await pdf.getByRole('button', {name: '🖥️ 열람 및 발표'}).click();
    await sp.locator('#viewerPdfFrame').waitFor({state: 'visible'});
    const pdfUrl = await sp.locator('#viewerPdfFrame').getAttribute('src');
    assert(pdfUrl.includes('/inquiry-pdf-viewer.html?file_id='));
    const pdfFrame = sp.frameLocator('#viewerPdfFrame');
    await pdfFrame.locator('canvas[data-rendered=true]').waitFor({state: 'visible'});
    assert(await pdfFrame.locator('canvas').evaluate(canvas => {
      const pixels = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data;
      let ink = 0;
      for (let index = 0; index < pixels.length; index += 4) if (pixels[index] < 100 && pixels[index + 3] > 0) ink++;
      return ink > 100;
    }));
    const fileId = new URL(pdfUrl, fixture.origin).searchParams.get('file_id');
    const delivered = await student.request.get(fixture.origin + '/api/inquiry/file-download?file_id=' + fileId);
    assert.equal(delivered.status(), 200); assert.deepEqual(await delivered.body(), Buffer.from(fixture.files.pdf, 'base64'));
    const denied = await foreign.request.get(fixture.origin + '/api/inquiry/file-download?file_id=' + fileId);
    assert.equal(denied.status(), 403);
    assert(delivered.headers()['content-security-policy'].includes('sandbox'));
    await sp.screenshot({path: prefix + '-inquiry-pdf.png', fullPage: true});
    assert((await sp.locator('#viewerBtnNewTab').getAttribute('href')).includes('/inquiry-pdf-viewer.html?file_id='));
    const popupPromise = student.waitForEvent('page');
    await sp.locator('#viewerBtnNewTab').click();
    const standalone = await popupPromise;
    await standalone.locator('canvas[data-rendered=true]').waitFor({state: 'visible'});
    await standalone.locator('#controls').waitFor({state: 'visible'});
    await standalone.getByRole('button', {name: '확대', exact: true}).click();
    await standalone.waitForURL(url => url.hash.includes('zoom=125'));
    await standalone.locator('canvas[data-rendered=true]').waitFor();
    await standalone.close();
    const forbiddenViewer = await foreign.newPage();
    await forbiddenViewer.goto(fixture.origin + '/inquiry-pdf-viewer.html?file_id=' + fileId);
    await forbiddenViewer.locator('#status[data-state=error]').waitFor();
    assert.equal(await forbiddenViewer.locator('canvas[data-rendered=true]').count(), 0);
    await forbiddenViewer.close();
    checked('inquiry join and real PDF/PPTX uploads; PPTX text presentation; PDF canvas ink rendered; raw sandbox preserved; foreign viewer denied');
    current = 'mini-game real play and retry';
    for (const game of ['fraction_blitz', 'word_match']) {
      const room = await api(a, '/api/games/' + game + '/start', {class_id: fixture.classes.a.id});
      const play = await student.newPage();
      if(game === 'fraction_blitz') await play.clock.install();
      await play.goto(fixture.origin + '/game-entry.html#' + new URLSearchParams({game, class_id: fixture.classes.a.id, room_code: room.room_code}));
      await play.getByRole('button', {name: '게임에 입장하기'}).click();
      await play.locator('#startScreen button:not([disabled])').waitFor();
      await play.locator('#startScreen button').click();
      await eventually(async () => (await api(a, '/api/games/' + game + '/mini-scores?class_id=' + fixture.classes.a.id)).scores.length === 1, 'mini start saved');
      if (game === 'fraction_blitz') {
        await play.locator('.choice-btn').first().click();
        await play.clock.runFor(65000);
      } else {
        const ids = await play.locator('#grid .tile').evaluateAll(tiles => [...new Set(tiles.map(tile => tile.dataset.id))]);
        // Real UI/network failure, not a fulfilled fake server response.
        await student.setOffline(true);
        const pair = play.locator('.tile[data-id="' + ids[0] + '"]'); await pair.nth(0).click(); await pair.nth(1).click();
        await play.getByRole('button', {name: '저장 재시도', exact: true}).waitFor();
        await student.setOffline(false); await play.getByRole('button', {name: '저장 재시도', exact: true}).click();
        for (const id of ids.slice(1)) { const match = play.locator('.tile[data-id="' + id + '"]'); await match.nth(0).click(); await match.nth(1).click(); }
      }
      await play.locator('#endScreen').waitFor({state: 'visible'});
      await play.getByText('서버 저장 완료 · 학생 기기 보고 점수이며 공식 평가 점수가 아닙니다.', {exact: true}).waitFor();
      const scores = await api(a, '/api/games/' + game + '/mini-scores?class_id=' + fixture.classes.a.id);
      assert.equal(scores.scores[0].status, 'finished'); assert.equal(scores.official_grade, false);
      await api(b, '/api/games/' + game + '/mini-scores?class_id=' + fixture.classes.a.id, undefined, 403);
      await play.screenshot({path: prefix + '-' + game + '-finished.png', fullPage: true});
      await play.close(); await api(a, '/api/games/' + game + '/release', {class_id: fixture.classes.a.id});
    }
    checked('both mini-games played/finished in Chromium; actual offline retry; online scores stored and teacher-isolated');
    current = 'anonymous vote and roulette';
    await ta.goto(fixture.origin + '/vote.html');
    await ta.locator('[name=title]').fill('Stage2 합성 투표'); await ta.locator('[name=options]').fill('사과\n배');
    await ta.getByRole('button', {name: '새 투표 열기'}).click();
    const voteLink = ta.getByRole('link', {name: '학생 참여 QR 링크'});
    await voteLink.waitFor(); const voteUrl = await voteLink.getAttribute('href');
    const voter = await guest.newPage(); await voter.goto(voteUrl);
    await voter.getByRole('radio', {name: '사과', exact: true}).check();
    await voter.getByRole('button', {name: '선택한 내용 투표하기'}).click();
    await voter.getByText('투표를 제출했습니다.', {exact: true}).waitFor();
    await ta.getByRole('button', {name: '룰렛 돌리기', exact: true}).click();
    await ta.getByText(/^룰렛 결과:/).waitFor();
    checked('actual anonymous QR voting and teacher roulette');
    current = 'game upload review and installation';
    await ta.goto(fixture.origin + '/cloud-games.html#manage');
    await ta.locator('#gameSubmissionFile').setInputFiles({name: 'stage2-game.zip', mimeType: 'application/zip', buffer: Buffer.from(fixture.files.game, 'base64')});
    await ta.locator('#submissionPrivacyAck').check();
    await ta.getByRole('button', {name: '검토 요청 제출', exact: true}).click();
    await ta.getByText(/검토 요청을 제출했습니다:/).waitFor();
    const submission = (await api(a, '/api/games/submissions')).submissions[0];
    await api(a, '/api/games/submissions/' + submission.id + '/install', {reviewed: true}, 409);
    const reviewerContext = await context(), reviewerPage = await login(reviewerContext, fixture.teachers.reviewer);
    await reviewerPage.goto(fixture.origin + '/cloud-games.html#manage');
    await reviewerPage.locator('#review-submissions').getByRole('button', {name: '검토 상세 보기'}).click();
    await reviewerPage.getByRole('button', {name: '이 제출을 승인', exact: true}).click();
    await reviewerPage.getByText('제출을 승인했습니다.', {exact: true}).waitFor();
    const approved = (await api(a, '/api/games/submissions')).submissions.find(item => item.id === submission.id);
    assert.equal(approved?.status, 'approved');
    await ta.reload(); await ta.locator('#my-submissions').getByRole('button', {name: '제출 상세와 검증 결과 보기'}).click();
    await ta.locator('#submission-detail input[type=checkbox]').check();
    await ta.locator('#submission-detail').getByRole('button', {name: /내 설치 목록으로 복사/}).click();
    await eventually(async () => (await api(a, '/api/games/status')).games.some(g => g.submission_id === submission.id || g.source_module_id === 'stage2-synthetic-game'), 'approved installation');
    checked('real ZIP inspection/submission; pre-approval install denied; independent reviewer approval and owner install');
    current = 'final'; assert.deepEqual(report.pageErrors, []);
    report.passed = true;
  } catch (error) { report.failedStep = current; report.error = error.message.slice(0, 1000); console.error('Stage2 browser failed (' + current + '): ' + report.error); process.exitCode = 1; }
  finally {
    if (browser) await browser.close();
    fs.mkdirSync(output, {recursive: true}); fs.writeFileSync(prefix + '.json', JSON.stringify(report, null, 2), {flag: 'wx'});
    console.log(JSON.stringify({passed: report.passed, checks: report.checks.length, report: prefix + '.json'}));
  }
})();
