// Z7 behaviour check and screenshots: guardian portal (출결, 알림장·과제, 알리기 폼, 보낸 알림) against a local
// synthetic server (tests/z7_guardian_site.js), and the teacher 출결 화면 + 오늘 화면 띠 against the isolated
// device_server fixture with synthetic notice answers. Nothing real is reachable; every request must stay on
// 127.0.0.1, and no synthetic screen may reach a write route it did not intend to.
// Shots: guardian-attendance, guardian-class-notes, guardian-absence-form, guardian-absence-list,
//        teacher-attendance-notices, teacher-attendance-applied, dashboard-notice-banner.
// Checks: horizontal overflow 0, status wording, attendance value before and after the apply press.
// Usage: node tests/capture_z7.js [screen,screen] [--quick] [--dark|--light] [--width=390]
const { chromium } = require('playwright');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const assert = require('node:assert/strict');
const site = require('./z7_guardian_site');

const root = path.resolve(__dirname, '..');
const browserOptions = require('./browser_launch_options');
const port = process.env.TEST_PORT || `87${String(Date.now()).slice(-2)}`;
const out = process.env.CAPTURE_OUT || path.join(os.tmpdir(), 'screens-z7');
const fixtureDirectory = process.env.TEST_FIXTURE_DIRECTORY || path.join(os.tmpdir(), 'capture-z7-fixture');
const base = `http://127.0.0.1:${port}`;
fs.mkdirSync(out, { recursive: true });
fs.mkdirSync(fixtureDirectory, { recursive: true });
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
const attendanceSource = fs.readFileSync(path.join(root, 'cloud', 'site', 'cloud-attendance-teacher-ui.js'), 'utf8');

async function noOverflow(page, width, name, selectors) {
  const [scroll, inner] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
  assert.ok(scroll <= inner, `${name} ${width}px: horizontal overflow ${scroll} > ${inner}`);
  const clipped = await page.evaluate(list => [...document.querySelectorAll(list.join(','))]
    .filter(node => node.scrollWidth > node.clientWidth + 1 && node.tagName !== 'LEGEND').map(node => node.className), selectors);
  assert.deepEqual(clipped, [], `${name} ${width}px: clipped content in ${clipped.join(', ')}`);
}

async function inView(page, locator, name) {
  await locator.evaluate(node => { node.scrollIntoView({ block: node.getBoundingClientRect().height < 200 ? 'center' : 'start' }); const scroller = node.closest('.gp-scroll'); if (scroller && node.getBoundingClientRect().height >= 200) scroller.scrollTop -= 96; });
  const box = await locator.boundingBox();
  const view = page.viewportSize();
  assert.ok(box && box.width > 40 && box.y < view.height - 40 && box.y + box.height > 40, `${name}: target is on screen`);
}

// ------------------------------------------------------------------ guardian screens
async function guardianShot(browser, name, width, mode) {
  const server = await site.start();
  const context = await browser.newContext({
    viewport: { width, height: width === 390 ? 844 : 900 }, locale: 'ko-KR', timezoneId: 'Asia/Seoul',
    isMobile: width === 390, hasTouch: width === 390,
  });
  await context.addInitScript(theme => { try { localStorage.setItem('thinkgrow-theme', theme); } catch (error) { /* optional */ } }, mode);
  const page = await context.newPage();
  const external = [], errors = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('request', request => {
    const url = request.url();
    if (!url.startsWith(server.base) && !url.startsWith('data:')) external.push(url);
  });
  try {
    await page.goto(server.base + '/guardian.html#records');
    await page.locator('[data-sl-block="L1"]').waitFor({ timeout: 20000 });
    assert.equal(await page.evaluate(() => document.documentElement.dataset.theme), mode, 'app theme applied');
    const section = key => page.locator(`[data-sl-block="L1"] details[data-sl="${key}"]`);
    const open = async key => {
      if (!(await section(key).evaluate(node => node.open))) await section(key).locator('summary').click();
      await section(key).locator('.gp-sl-body').waitFor();
      return section(key);
    };
    const wideParts = ['.gp-sl', '.gp-sl-sec', '.gp-sl-body', '.gp-sl-row', '.gp-sl-form', '.child-card'];
    let target;
    if (name === 'guardian-attendance') {
      target = await open('attendance');
      await target.locator('.gp-sl-counts').waitFor();
      const text = await target.innerText();
      assert.ok(text.includes('결석 1') && text.includes('지각 1') && text.includes('조퇴 1') && text.includes('출석 3일'), 'counts');
      assert.ok(text.includes('공식 출결 기록이 아닙니다'), 'disclaimer under the list');
      assert.equal(await target.locator('.gp-sl-row').count(), 3, 'only 결석·지각·조퇴 days are listed');
    } else if (name === 'guardian-class-notes') {
      target = await open('notes');
      await target.locator('.gp-sl-note').first().waitFor();
      await target.locator('.gp-sl-note').first().locator('summary').click();
      const text = await target.innerText();
      assert.ok(text.includes('내일 준비물 안내') && text.includes('독서록 쓰기') && text.includes('해야 함') && text.includes('완료'), 'notes and states');
    } else if (name === 'guardian-absence-form') {
      target = await open('notice');
      await target.locator('.gp-sl-kind', { hasText: '지각' }).click();
      await target.locator('input[name=time]').fill('09:30');
      await target.locator('textarea[name=note]').fill('버스가 늦어서 10분쯤 늦을 것 같아요.');
      const text = await target.innerText();
      assert.ok(text.includes('아픈 곳·진료 내용 같은 건강 정보는 적지 마세요.'), 'health warning');
      assert.ok(text.includes('19/200자') || /\d+\/200자/.test(text), 'memo counter');
      assert.equal(await target.locator('.gp-sl-time').isVisible(), true, 'time shows for 지각');
    } else {
      target = await open('notice');
      await target.locator('.gp-sl-row.notice').first().waitFor();
      const states = await target.locator('.gp-sl-row.notice .pill').allInnerTexts();
      assert.deepEqual(states, ['보냄', '선생님 확인', '출결 반영됨', '취소함'], 'status wording');
      assert.equal(await target.locator('[data-sl-cancel]').count(), 2, 'cancel only on 보냄 and 선생님 확인');
      target = target.locator('.gp-sl-list');
    }
    const head = await page.evaluate(() => {
      const brand = document.querySelector('.gp-top .brand');
      const top = document.querySelector('.gp-top');
      const kids = document.querySelector('.gp-kids');
      const line = parseFloat(getComputedStyle(brand).lineHeight) || parseFloat(getComputedStyle(brand).fontSize) * 1.4;
      const b = brand.getBoundingClientRect(), k = kids.getBoundingClientRect();
      return { brandHeight: b.height, line, topOverflow: top.scrollWidth - top.clientWidth, kidsOverlap: b.right > k.left + 1 && b.bottom > k.top && b.top < k.bottom };
    });
    if (width < 1024) {
      assert.ok(head.brandHeight <= head.line * 1.5, `${name} ${width}px: brand stays on one line (${head.brandHeight}px)`);
      assert.ok(head.topOverflow <= 0, `${name} ${width}px: header does not overflow`);
      assert.equal(head.kidsOverlap, false, `${name} ${width}px: brand and child chips do not overlap`);
    }
    await inView(page, target, name);
    await noOverflow(page, width, name, wideParts);
    const file = path.join(out, `Z7-${name}-${mode}-${width}.png`);
    await page.screenshot({ path: file, fullPage: false });
    console.log(file);
    const bg = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);
    assert.deepEqual(external, [], 'only the local synthetic server was used');
    assert.deepEqual(errors, [], 'no page errors');
    return bg;
  } finally {
    await context.close();
    await server.close();
  }
}

// ------------------------------------------------------------------ teacher screens
const kst = days => new Date(Date.now() + 9 * 3600 * 1000 + days * 86400000).toISOString().slice(0, 10);

async function prepareTeacher(page, fixture) {
  await page.goto(`${base}/교사용_프로그램/essay.html`);
  await page.locator('#login-form input[name=login]').fill(fixture.teacher.login);
  await page.locator('#login-form input[name=password]').fill(fixture.teacher.password || fixture.teacher.code);
  await page.locator('#login-form button').click();
  await page.locator('#workspace').waitFor({ state: 'visible', timeout: 30000 });
  await page.locator('#auth').waitFor({ state: 'hidden', timeout: 30000 });
}

async function goOnlineTeacher(page, { loadModule }) {
  await page.evaluate(({ source, loadModule, today, yesterday, tomorrow }) => {
    window.__real = window.__real || window.api;
    classes = [{ id: 'syn-1', name: '3학년 1반', active: true, owner: true, grade: '3', permissions: ['read'], subjects: [] }];
    classId = 'syn-1';
    isCloudMode = () => true;
    window.__calls = [];
    const labels = { present: '출석', absent: '결석', late: '지각', early_leave: '조퇴' };
    const names = { s1: ['1', '김하나'], s2: ['2', '이둘'], s3: ['3', '박셋'] };
    const rows = { [`s1|${yesterday}`]: { status: null, revision: 0 }, [`s2|${today}`]: { status: 'present', revision: 2 }, [`s3|${today}`]: { status: null, revision: 0 } };
    const notices = [
      { id: 'n1', student_id: 's1', student_name: '김하나', kind: 'absent', kind_label: '결석', date: yesterday, time: null, note: '가족 행사가 있어요.', status: 'submitted', status_label: '보냄', created_at: new Date().toISOString(), revision: 1 },
      { id: 'n2', student_id: 's2', student_name: '이둘', kind: 'late', kind_label: '지각', date: today, time: '09:20', note: '', status: 'acknowledged', status_label: '선생님 확인', created_at: new Date().toISOString(), revision: 2 },
      { id: 'n3', student_id: 's3', student_name: '박셋', kind: 'early_leave', kind_label: '조퇴', date: tomorrow, time: '13:00', note: '병원 예약이에요.', status: 'submitted', status_label: '보냄', created_at: new Date().toISOString(), revision: 1 },
    ];
    window.__rows = rows;
    window.__notices = notices;
    window.api = async function syntheticApi(route, data) {
      const [key, query = ''] = String(route).split('?');
      const params = new URLSearchParams(query);
      if (key === 'classes') return JSON.parse(JSON.stringify(classes));
      if (key === 'my-class-invites') return [];
      if (key === 'absence-notices') return { class_id: 'syn-1', notices: JSON.parse(JSON.stringify(notices)) };
      if (key === 'attendance') {
        const date = params.get('date');
        return {
          date, statuses: Object.entries(labels).map(([value, label]) => ({ value, label })), disclaimer: '',
          students: Object.entries(names).map(([id, [number, name]]) => {
            const row = rows[`${id}|${date}`] || { status: null, revision: 0 };
            return { student_id: id, name, number, status: row.status, status_label: row.status ? labels[row.status] : null, revision: row.revision };
          }),
        };
      }
      if (key === 'absence-notice-ack') {
        window.__calls.push({ key, data });
        const item = notices.find(row => row.id === data.id);
        item.status = 'acknowledged'; item.status_label = '선생님 확인'; item.revision += 1;
        return { revision: item.revision };
      }
      if (key === 'absence-notice-apply') {
        window.__calls.push({ key, data });
        const item = notices.find(row => row.id === data.id);
        const slot = rows[`${item.student_id}|${item.date}`] || { status: null, revision: 0 };
        if (slot.revision !== data.attendance_revision) { const error = new Error('stale'); error.code = 'ATTENDANCE_REVISION_CONFLICT'; throw error; }
        rows[`${item.student_id}|${item.date}`] = { status: item.kind, revision: slot.revision + 1 };
        item.status = 'applied'; item.status_label = '출결 반영됨'; item.revision += 1;
        return { message: '출결 참고 기록에 반영했습니다. 학교의 공식 출결 시스템에는 반영되지 않습니다.' };
      }
      if (key === 'attendance-save') { window.__calls.push({ key, data }); return { message: 'saved' }; }
      return window.__real(route, data);
    };
    if (loadModule) (0, eval)(source);
  }, { source: attendanceSource, loadModule, today: kst(0), yesterday: kst(-1), tomorrow: kst(1) });
}

async function openAttendance(page) {
  await page.evaluate(async () => {
    for (const group of arrangeTeacherNav(teacherNavGroups()) || []) {
      const entry = (group.items || []).find(item => item.utility === 'attendance');
      if (entry) { await openUtilityPanel('attendance', group.label, entry.label); return; }
    }
    throw new Error('attendance menu entry not found');
  });
  await page.locator('.attendance-notice').first().waitFor({ timeout: 20000 });
  await page.locator('.attendance-row').first().waitFor({ timeout: 20000 });
}

const readSelects = page => page.evaluate(() => [...document.querySelectorAll('.attendance-row')].map(row => row.querySelector('strong').textContent + '=' + row.querySelector('select').value));

async function teacherShot(page, name, width, mode) {
  const parts = ['.attendance-card', '.attendance-notice', '.attendance-row', '.coteacher-banner'];
  const file = path.join(out, `Z7-${name}-${mode}-${width}.png`);
  if (name === 'teacher-attendance-notices') {
    await goOnlineTeacher(page, { loadModule: true });
    await openAttendance(page);
    const text = await page.locator('#workspace').innerText();
    assert.ok(text.includes('보호자 알림'), 'notice box title');
    assert.equal(await page.locator('.attendance-notice').count(), 3);
    const buttons = await page.locator('.attendance-notice').evaluateAll(list => list.map(row => [...row.querySelectorAll('button')].map(b => b.textContent).join('+')));
    assert.deepEqual(buttons, ['확인+출결에 반영', '출결에 반영', '확인'], 'buttons by status and date');
    // today's table: the badge is only a label; no value moved
    assert.deepEqual((await page.locator('.attendance-badge').allInnerTexts()), ['보호자 알림: 지각(확인함)']);
    assert.deepEqual(await readSelects(page), ['1번 · 김하나=', '2번 · 이둘=present', '3번 · 박셋='], 'values untouched by the notices');
    assert.equal(await page.evaluate(() => window.__calls.length), 0, 'no write call just by looking');
    await noOverflow(page, width, name, parts);
    await page.locator('.attendance-notice').first().evaluate(node => node.scrollIntoView({ block: 'center' }));
    await page.screenshot({ path: file, fullPage: false });
    return;
  }
  if (name === 'teacher-attendance-applied') {
    await goOnlineTeacher(page, { loadModule: true });
    await openAttendance(page);
    // go to yesterday's table first, where 김하나 is 미기록
    const yesterday = kst(-1);
    await page.locator('.attendance-controls input[type=date]').fill(yesterday);
    await page.getByRole('button', { name: '출결 불러오기' }).click();
    await page.locator('.attendance-badge').first().waitFor();
    assert.deepEqual(await page.locator('.attendance-badge').allInnerTexts(), ['보호자 알림: 결석(확인 전)']);
    assert.equal((await readSelects(page))[0], '1번 · 김하나=', 'before: 미기록');
    const row = page.locator('.attendance-notice', { hasText: '김하나' });
    await row.getByRole('button', { name: '출결에 반영' }).click();
    await page.locator('#app-dialog-ok').waitFor({ timeout: 10000 });
    const question = await page.locator('#app-dialog-message').innerText();
    assert.ok(question.includes('김하나') && question.includes('결석') && question.includes('미기록'), 'confirm names the student, the status and the current value');
    await page.locator('#app-dialog-ok').click();
    await page.waitForFunction(() => window.__calls.some(call => call.key === 'absence-notice-apply'), null, { timeout: 10000 });
    const call = await page.evaluate(() => window.__calls.find(item => item.key === 'absence-notice-apply'));
    assert.deepEqual(call.data, { id: 'n1', revision: 1, attendance_revision: 0 });
    await page.waitForFunction(() => document.querySelector('.attendance-row select')?.value === 'absent', null, { timeout: 10000 });
    assert.equal((await readSelects(page))[0], '1번 · 김하나=absent', 'after: 결석');
    assert.equal(await page.locator('.attendance-notice', { hasText: '김하나' }).count(), 0, 'the applied notice left the open list');
    assert.equal(await page.evaluate(() => window.__calls.some(item => item.key === 'attendance-save')), false, 'apply is not a save');
    await noOverflow(page, width, name, parts);
    await page.locator('.attendance-row').first().evaluate(node => node.scrollIntoView({ block: 'center' }));
    await page.screenshot({ path: file, fullPage: false });
    return;
  }
  // dashboard-notice-banner
  await goOnlineTeacher(page, { loadModule: false });
  await page.evaluate(() => render('dashboard'));
  const banner = page.locator('.guardian-notice-banner');
  await banner.waitFor({ timeout: 20000 });
  assert.equal((await banner.innerText()).replace(/\s+/g, ' ').trim(), '보호자 결석·지각·조퇴 알림 2건 출결 화면 열기', 'banner wording: submitted notices only');
  const next = await page.evaluate(() => document.querySelector('.guardian-notice-banner').nextElementSibling.textContent.slice(0, 20));
  assert.ok(next.includes('지금 처리할 일'), 'banner sits above the 처리 대기열 card');
  await inView(page, banner, name);
  await noOverflow(page, width, name, parts);
  await page.screenshot({ path: file, fullPage: false });
}

const GUARDIAN = ['guardian-attendance', 'guardian-class-notes', 'guardian-absence-form', 'guardian-absence-list'];
const TEACHER = ['teacher-attendance-notices', 'teacher-attendance-applied', 'dashboard-notice-banner'];

(async () => {
  let server, browser;
  const errors = [];
  try {
    const args = process.argv.slice(2);
    const quick = args.includes('--quick');
    const modes = args.includes('--dark') ? ['dark'] : args.includes('--light') ? ['light'] : ['light', 'dark'];
    const pick = args.find(arg => !arg.startsWith('--'));
    const only = pick ? pick.split(',') : [...GUARDIAN, ...TEACHER];
    const onlyWidth = (args.find(arg => arg.startsWith('--width=')) || '').slice(8);
    const widths = onlyWidth ? [Number(onlyWidth)] : quick ? [1280] : [1280, 390];
    browser = await chromium.launch(browserOptions);

    const seen = {};
    for (const mode of modes) {
      for (const name of only.filter(item => GUARDIAN.includes(item))) {
        for (const width of widths) {
          const bg = await guardianShot(browser, name, width, mode);
          seen[mode] = seen[mode] || bg;
        }
      }
    }
    if (GUARDIAN.some(item => only.includes(item)) && modes.length === 2) {
      assert.notEqual(seen.light, seen.dark, 'the guardian screen follows the app theme (light and dark differ)');
    }

    if (only.some(item => TEACHER.includes(item))) {
      server = spawn(process.env.PYTHON || 'python', ['-B', 'tests/device_server.py', '--port', port,
        '--results', fixtureDirectory, '--parent-pipe'], { cwd: root, stdio: ['pipe', 'pipe', 'pipe'] });
      let ready = false;
      server.stdout.on('data', data => { if (data.toString().includes('TEST_READY')) ready = true; });
      server.stderr.on('data', data => process.stderr.write(data));
      for (let i = 0; i < 600 && !ready; i++) {
        if (server.exitCode !== null) throw new Error('Test server exited');
        await delay(500);
      }
      assert(ready, 'Test server startup timeout');
      const fixture = JSON.parse(fs.readFileSync(path.join(fixtureDirectory, 'fixture.json'), 'utf8'));
      for (const mode of modes) {
        for (const name of only.filter(item => TEACHER.includes(item))) {
          for (const width of widths) {
            const context = await browser.newContext({
              viewport: { width, height: width === 390 ? 844 : 900 }, locale: 'ko-KR', timezoneId: 'Asia/Seoul',
              isMobile: width === 390, hasTouch: width === 390,
            });
            await context.addInitScript(theme => { try { localStorage.setItem('thinkgrow-meadow', 'off'); localStorage.setItem('thinkgrow-theme', theme); } catch (e) { /* optional */ } }, mode);
            const page = await context.newPage();
            const external = [], forbidden = [];
            page.on('pageerror', error => errors.push(`${name} ${width}: ${error.message}`));
            page.on('request', request => {
              const url = request.url();
              if (!url.startsWith(base) && !url.startsWith('data:') && !url.startsWith('blob:')) external.push(url);
              if (/\/(absence-notice|absence-notices|attendance-save)\b/.test(url)) forbidden.push(url);
            });
            await prepareTeacher(page, fixture);
            assert.equal(await page.evaluate(() => document.documentElement.dataset.theme), mode, 'app theme applied');
            await teacherShot(page, name, width, mode);
            console.log(path.join(out, `Z7-${name}-${mode}-${width}.png`));
            assert.deepEqual(external, [], `no request left the isolated fixture server: ${external.join(', ')}`);
            assert.deepEqual(forbidden, [], `synthetic screens must not reach notice/attendance routes: ${forbidden.join(', ')}`);
            await context.close();
          }
        }
      }
    }
  } finally {
    if (browser) await browser.close().catch(() => {});
    if (server && server.exitCode === null) server.stdin.end();
  }
  if (errors.length) { console.error('page errors:\n' + errors.join('\n')); process.exitCode = 1; }
})().catch(error => { console.error(error); process.exitCode = 1; });
