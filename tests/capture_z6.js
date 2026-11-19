// Z6 behaviour check and screenshots: the 공동 교사 screen of the teacher app, against the isolated
// device_server fixture. The online variant is the LAN page with isCloudMode() forced on and `api`
// answering the co-teacher routes with synthetic data (classes, grants, invites). Nothing real is
// reachable; no request may leave the fixture server, and none may reach a class-grant/invite route.
// Shots: coteachers-owner, coteachers-invite-form, coteachers-received, dashboard-invite-banner, coteachers-lan.
// Checks: horizontal overflow 0 at 1280px and 390px, status chip wording, other-school note,
// LAN screen has no received-invite card and its button says '권한 주기'.
// Usage: node tests/capture_z6.js [screen,screen] [--quick] [--dark] [--width=390]
const { chromium } = require('playwright');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const assert = require('node:assert/strict');

const root = path.resolve(__dirname, '..');
const browserOptions = require('./browser_launch_options');
const port = process.env.TEST_PORT || `87${String(Date.now()).slice(-2)}`;
const out = process.env.CAPTURE_OUT || path.join(os.tmpdir(), 'screens-z6');
const fixtureDirectory = process.env.TEST_FIXTURE_DIRECTORY || path.join(os.tmpdir(), 'capture-z6-fixture');
const base = `http://127.0.0.1:${port}`;
fs.mkdirSync(out, { recursive: true });
fs.mkdirSync(fixtureDirectory, { recursive: true });
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));

const ONLINE = {
  classes: [
    { id: 'syn-1', name: '3학년 1반', grade: '3', active: true, owner: true, permissions: ['read'], subjects: [] },
    { id: 'syn-2', name: '5학년 2반', grade: '5', active: true, owner: true, permissions: ['read'], subjects: [] },
  ],
  grants: {
    'syn-1': [
      { name: '박선생', login: 'park@example.test', actions: ['read', 'assign', 'grade', 'vote'], subjects: [], status: 'pending', revoked: false, revision: 1, school_name: '나래초등학교', same_school: false, expires_at: null },
      { name: '이선생', login: 'lee@example.test', actions: ['read', 'assign', 'grade', 'publish', 'analyze'], subjects: ['과학'], status: 'active', revoked: false, revision: 4, school_name: '가람초등학교', same_school: true, expires_at: '2027-02-28T00:00:00+00:00' },
    ],
    'syn-2': [
      { name: '최선생', login: 'choi@example.test', actions: ['read'], subjects: [], status: 'declined', revoked: false, revision: 2, school_name: null, same_school: null, expires_at: null },
    ],
  },
  invites: [
    { class_id: 'syn-9', class_name: '4학년 1반', owner_name: '정선생', owner_school_name: '다온초등학교', actions: ['read', 'assign', 'grade', 'vote'], subjects: ['과학'], expires_at: '2027-02-01T00:00:00+00:00', invited_at: '2026-11-19T00:00:00+00:00', revision: 7 },
  ],
  shared: { id: 'syn-8', name: '6학년 2반', grade: '6', active: true, owner: false, owner_name: '김선생', permissions: ['read', 'assign', 'grade', 'vote'], subjects: [], expires_at: '2027-02-28T00:00:00+00:00' },
};

async function prepare(page, fixture) {
  await page.goto(`${base}/교사용_프로그램/essay.html`);
  await page.locator('#login-form input[name=login]').fill(fixture.teacher.login);
  await page.locator('#login-form input[name=password]').fill(fixture.teacher.password || fixture.teacher.code);
  await page.locator('#login-form button').click();
  await page.locator('#workspace').waitFor({ state: 'visible', timeout: 30000 });
  await page.locator('#auth').waitFor({ state: 'hidden', timeout: 30000 });
}

// Online mode with synthetic answers for the co-teacher routes only. Other routes keep going to the fixture server.
async function goOnline(page, { classes, invites }) {
  await page.evaluate(({ data, classes, invites }) => {
    window.__real = window.__real || window.api;
    isCloudMode = () => true;
    window.__calls = [];
    window.api = async function syntheticApi(route, payload) {
      const key = String(route).split('?')[0];
      if (key === 'classes') return JSON.parse(JSON.stringify(classes));
      if (key === 'my-class-invites') return JSON.parse(JSON.stringify(invites));
      if (key === 'class-grants') return JSON.parse(JSON.stringify(data.grants[new URLSearchParams(String(route).split('?')[1]).get('class_id')] || []));
      if (key === 'class-grant-save' || key === 'class-invite-respond') { window.__calls.push({ key, payload }); return { revision: 9 }; }
      return window.__real(route, payload);
    };
    classes.forEach(() => {});
    window.__classes = classes;
  }, { data: ONLINE, classes, invites });
  await page.evaluate(async () => { await refresh().catch(() => {}); setClassId('syn-1'); });
}

async function noOverflow(page, width, name) {
  const [scroll, inner] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
  assert.ok(scroll <= inner, `${name} ${width}px: horizontal overflow ${scroll} > ${inner}`);
  const weak = await page.evaluate(() => {
    const parse = c => (c.match(/[\d.]+/g) || []).slice(0, 4).map(Number);
    const lum = ([r, g, b]) => [r, g, b].map(v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }).reduce((t, v, i) => t + v * [0.2126, 0.7152, 0.0722][i], 0);
    const bgOf = node => { for (let n = node; n; n = n.parentElement) { const c = parse(getComputedStyle(n).backgroundColor); if (c.length === 3 || (c.length === 4 && c[3] > 0.5)) return c; } return [10, 10, 10]; };
    const bad = [];
    document.querySelectorAll('.coteacher-row *, .coteacher-form *, .coteacher-banner, .coteacher-banner *').forEach(node => {
      if (!node.childNodes.length || ![...node.childNodes].some(c => c.nodeType === 3 && c.textContent.trim())) return;
      const fg = parse(getComputedStyle(node).color), bg = bgOf(node);
      const l1 = lum(fg), l2 = lum(bg), ratio = (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
      if (ratio < 3) bad.push(node.tagName + ':' + node.textContent.trim().slice(0, 12) + ':' + ratio.toFixed(2));
    });
    return bad;
  });
  assert.deepEqual(weak, [], `${name} ${width}px: low text contrast ${weak.join(', ')}`);
  // no single block may poke out of its card either
  const wide = await page.evaluate(() => [...document.querySelectorAll('.coteacher-row, .coteacher-form, .coteacher-banner')]
    .filter(node => node.scrollWidth > node.clientWidth + 1).map(node => node.className));
  assert.deepEqual(wide, [], `${name} ${width}px: clipped content inside ${wide.join(', ')}`);
}

async function shoot(page, name, width, tag) {
  const file = () => path.join(out, `Z6-${name}-${tag}-${width}.png`);
  if (name === 'coteachers-owner') {
    await goOnline(page, { classes: ONLINE.classes, invites: [] });
    await page.evaluate(() => render('coteachers'));
    await page.locator('.coteacher-row').first().waitFor({ timeout: 15000 });
    // The fold arrow turns with a 0.15s transition; a shot taken right after toggling caught it half way round
    // (it looked like a bent arrow). Switch transitions off for the capture so the arrow is always at rest.
    await page.addStyleTag({ content: '*, *::before, *::after { transition: none !important; animation: none !important; }' });
    const arrow = index => page.locator('section.fold-card > details').nth(index).evaluate(node => getComputedStyle(node.querySelector('summary'), '::after').transform);
    const closedArrow = await arrow(1);
    assert.equal(await page.locator('section.fold-card > details').nth(1).evaluate(node => node.open), false, 'other class is folded');
    assert.ok(closedArrow.startsWith('matrix(0.70') && closedArrow.includes('0.70'), `folded arrow is the resting chevron (${closedArrow})`);
    await page.locator('section.fold-card > details').nth(1).evaluate(node => { node.open = true; });
    const openArrow = await arrow(1);
    assert.notEqual(openArrow, closedArrow, 'open arrow is the same chevron turned');
    assert.ok(/^matrix\(-0\.70/.test(openArrow), `open arrow is the resting up chevron (${openArrow})`);
    const text = await page.locator('#workspace').innerText();
    for (const chip of ['초대 보냄', '수락함', '거절함']) assert.ok(text.includes(chip), `chip ${chip}`);
    assert.equal((text.match(/다른 학교 선생님입니다\. 학생 정보 공유가 학교 방침에 맞는지 확인해 주세요\./g) || []).length, 1, 'other-school note only once');
    assert.ok(text.includes('학교 정보 없음'), 'missing school is stated');
    assert.equal(await page.locator('.coteacher-received').count(), 0, 'no received-invite card without invites');
    assert.equal(await page.locator('details.fold-card, section.fold-card > details').count(), 2, 'one fold per owned class');
    assert.equal(await page.locator('section.fold-card > details').first().evaluate(node => node.open), true, 'picked class is open');
    assert.equal(await page.locator('.coteacher-chip').allInnerTexts().then(list => list.join('|')), '초대 보냄|수락함|거절함');
    await noOverflow(page, width, name);
    await page.screenshot({ path: file(), fullPage: true });
    await page.locator('section.fold-card > details').nth(1).evaluate(node => { node.open = false; });
    assert.equal(await arrow(1), closedArrow, 'refolded arrow returns to the same resting chevron');
    await page.screenshot({ path: file().replace('.png', '-folded.png'), fullPage: true });
    return;
  }
  if (name === 'coteachers-invite-form') {
    await goOnline(page, { classes: ONLINE.classes, invites: [] });
    await page.evaluate(() => render('coteachers'));
    await page.locator('.coteacher-row').first().waitFor({ timeout: 15000 });
    await page.getByRole('button', { name: '공동 교사 초대', exact: true }).first().click();
    const form = page.locator('.coteacher-form');
    await form.waitFor({ timeout: 10000 });
    assert.equal(await form.locator('select[name=coteacherBundle] option').allInnerTexts().then(list => list.join('|')), '열람만|보조|교과 전담|직접 고르기');
    assert.equal(await form.locator('input[name=coteacherSubject]').count(), 13, 'elementary subjects only');
    assert.equal(await form.locator('.coteacher-checks').isHidden(), true, 'permission boxes only for 직접 고르기');
    await form.locator('select[name=coteacherBundle]').selectOption('subject');
    await form.locator('input[name=coteacherLogin]').fill('new@example.test');
    // 교과 전담 without a subject must not send anything
    await form.getByRole('button', { name: '초대 보내기', exact: true }).click();
    await page.waitForFunction(() => document.querySelector('#app-notice-dialog[open], #notice:not(:empty)'), null, { timeout: 5000 }).catch(() => {});
    assert.equal(await page.evaluate(() => window.__calls.length), 0, 'no request without a subject');
    await page.evaluate(() => { const dialog = document.querySelector('#app-notice-dialog[open] .app-notice-confirm'); if (dialog) dialog.click(); });
    await form.locator('input[name=coteacherSubject][value="과학"]').check();
    await noOverflow(page, width, name);
    await form.scrollIntoViewIfNeeded();
    await page.screenshot({ path: file(), fullPage: true });
    await form.locator('select[name=coteacherBundle]').selectOption('custom');
    assert.equal(await form.locator('.coteacher-checks').isHidden(), false, '직접 고르기 shows the permission boxes');
    assert.equal(await form.locator('input[name=coteacherAction-vote]').count(), 1, 'online offers 투표 권한');
    await noOverflow(page, width, name + ' custom');
    await form.locator('select[name=coteacherBundle]').selectOption('subject');
    await form.getByRole('button', { name: '초대 보내기', exact: true }).click();
    await page.waitForFunction(() => window.__calls.length > 0, null, { timeout: 10000 });
    const call = await page.evaluate(() => window.__calls[0]);
    assert.equal(call.key, 'class-grant-save');
    assert.deepEqual(call.payload.actions, ['read', 'assign', 'grade', 'publish', 'analyze']);
    assert.deepEqual(call.payload.subjects, ['과학']);
    assert.equal(call.payload.revision, 0);
    return;
  }
  if (name === 'coteachers-received') {
    await goOnline(page, { classes: [ONLINE.classes[0], ONLINE.shared], invites: ONLINE.invites });
    await page.evaluate(() => render('coteachers'));
    await page.locator('.coteacher-received .coteacher-row').first().waitFor({ timeout: 15000 });
    const text = await page.locator('#workspace').innerText();
    assert.ok(text.includes('받은 초대') && text.includes('4학년 1반') && text.includes('정선생 · 다온초등학교'));
    assert.ok(text.includes('나와 공유된 학급') && text.includes('6학년 2반') && text.includes('대표 교사: 김선생'));
    assert.ok(await page.getByRole('button', { name: '이 학급 열기', exact: true }).count() === 1);
    await noOverflow(page, width, name);
    await page.screenshot({ path: file(), fullPage: true });
    await page.getByRole('button', { name: '수락', exact: true }).click();
    await page.waitForFunction(() => window.__calls.length > 0, null, { timeout: 10000 });
    const call = await page.evaluate(() => window.__calls[0]);
    assert.equal(call.key, 'class-invite-respond');
    assert.deepEqual(call.payload, { class_id: 'syn-9', accept: true, revision: 7 });
    return;
  }
  if (name === 'dashboard-invite-banner') {
    await goOnline(page, { classes: ONLINE.classes, invites: ONLINE.invites });
    await page.evaluate(() => render('dashboard'));
    const banner = page.locator('.coteacher-banner');
    await banner.waitFor({ timeout: 20000 });
    assert.equal((await banner.innerText()).includes('공동 교사 초대 1건이 있습니다.'), true);
    const order = await page.evaluate(() => {
      const node = document.querySelector('.coteacher-banner');
      const next = node.nextElementSibling;
      return { next: next ? next.textContent.slice(0, 40) : '' };
    });
    assert.ok(order.next.includes('지금 처리할 일'), `banner sits above the 처리 대기열 card: ${order.next}`);
    await banner.scrollIntoViewIfNeeded();
    const box = await banner.boundingBox();
    const view = page.viewportSize();
    assert.ok(box && box.y >= 0 && box.y + box.height <= view.height && box.width > 100, 'banner is inside the screenshot');
    await noOverflow(page, width, name);
    await page.screenshot({ path: file(), fullPage: false });
    await banner.getByRole('button', { name: '확인하기', exact: true }).click();
    await page.locator('.coteacher-received').waitFor({ timeout: 15000 });
    return;
  }
  // coteachers-lan: real LAN routes, no online override
  await page.evaluate(() => render('coteachers'));
  await page.locator('h2:has-text("내 학급의 공동 교사")').waitFor({ timeout: 20000 });
  await page.locator('.coteacher-class').first().waitFor({ timeout: 20000 });
  const text = await page.locator('#workspace').innerText();
  assert.ok(!text.includes('받은 초대'), 'LAN has no received-invite card');
  assert.ok(text.includes('이 교사용 PC의 다른 교사 계정'), 'LAN intro');
  await page.getByRole('button', { name: '공동 교사 초대', exact: true }).first().click();
  const form = page.locator('.coteacher-form');
  await form.waitFor({ timeout: 10000 });
  assert.equal(await form.getByRole('button', { name: '권한 주기', exact: true }).count(), 1, 'LAN button says 권한 주기');
  assert.equal(await form.getByRole('button', { name: '초대 보내기', exact: true }).count(), 0);
  assert.equal(await form.locator('input[name=coteacherAction-vote]').count(), 0, 'LAN has no vote permission');
  assert.equal(await form.locator('input[name=coteacherLogin]').getAttribute('type'), 'text', 'LAN uses a login ID, not an email');
  await noOverflow(page, width, name);
  await page.screenshot({ path: file(), fullPage: true });
}

let colorMode = 'light';
const themeSeen = {};

(async () => {
  let server, browser;
  const errors = [];
  try {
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
    browser = await chromium.launch(browserOptions);
    const args = process.argv.slice(2);
    const quick = args.includes('--quick');
    const modes = args.includes('--dark') ? ['dark'] : args.includes('--light') ? ['light'] : ['light', 'dark'];
    const pick = args.find(arg => !arg.startsWith('--'));
    const every = ['coteachers-owner', 'coteachers-invite-form', 'coteachers-received', 'dashboard-invite-banner', 'coteachers-lan'];
    const only = pick ? pick.split(',') : every;
    const onlyWidth = (args.find(arg => arg.startsWith('--width=')) || '').slice(8);
    for (const mode of modes) {
    colorMode = mode;
    for (const name of only) {
      for (const width of onlyWidth ? [Number(onlyWidth)] : quick ? [1280] : [1280, 390]) {
        const context = await browser.newContext({
          viewport: { width, height: width === 390 ? 844 : 900 }, locale: 'ko-KR', timezoneId: 'Asia/Seoul',
          isMobile: width === 390, hasTouch: width === 390,
        });
        await context.addInitScript(mode => { try { localStorage.setItem('thinkgrow-meadow', 'off'); localStorage.setItem('thinkgrow-theme', mode); } catch (e) { /* optional */ } }, colorMode);
        const page = await context.newPage();
        const external = [], forbidden = [];
        page.on('pageerror', error => errors.push(`${name} ${width}: ${error.message}`));
        page.on('request', request => {
          const url = request.url();
          if (!url.startsWith(base) && !url.startsWith('data:') && !url.startsWith('blob:')) external.push(url);
          if (name !== 'coteachers-lan' && /\/(class-grant-save|class-grants|class-invite-respond|my-class-invites)\b/.test(url)) forbidden.push(url);
        });
        await prepare(page, fixture);
        assert.equal(await page.evaluate(() => document.documentElement.dataset.theme), colorMode, 'app theme applied');
        const bg = await page.evaluate(() => getComputedStyle(document.body).backgroundColor + '|' + getComputedStyle(document.querySelector('#workspace')).color);
        themeSeen[colorMode] = themeSeen[colorMode] || bg;
        await shoot(page, name, width, colorMode);
        console.log(path.join(out, `Z6-${name}-${colorMode}-${width}.png`));
        assert.deepEqual(external, [], `no request left the isolated fixture server: ${external.join(', ')}`);
        assert.deepEqual(forbidden, [], `synthetic screens must not reach grant routes: ${forbidden.join(', ')}`);
        await context.close();
      }
    }
    }
    // The logged-in teacher screens are a fixed dark glass look by design (essay.css, 'Teacher screens'), so the
    // app theme switch (html[data-theme], localStorage thinkgrow-theme) changes only the login screen. We therefore
    // assert the switch was applied in each run and that text contrast holds in both, not that the colours differ.
    assert.deepEqual(Object.keys(themeSeen).sort(), modes.slice().sort());
  } finally {
    if (browser) await browser.close().catch(() => {});
    if (server && server.exitCode === null) server.stdin.end();
  }
  if (errors.length) { console.error('page errors:\n' + errors.join('\n')); process.exitCode = 1; }
})().catch(error => { console.error(error); process.exitCode = 1; });
