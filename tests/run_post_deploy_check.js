'use strict';
// Post-deploy check of the public web pages. Read-only: never logs in, never writes data.
//
//   node tests/run_post_deploy_check.js                       # live site
//   node tests/run_post_deploy_check.js --origin http://127.0.0.1:8982 --no-api   # local build
//
// Checks the home page login menu, that each role's link lands on its login screen,
// the "학교 가입 신청" link opening the signup box, phone/laptop layout, the API's
// public health endpoints, and that no page throws a script error. Screenshots and a
// JSON report go to tests/device-results/post-deploy/<time>/ (git-ignored).
// Exit code 0 only when every check passed.
// Needs Playwright (same version as CI): npm install --no-save --package-lock=false playwright@1.64.0
const {chromium} = require('playwright');
const fs = require('node:fs');
const path = require('node:path');

const args = process.argv.slice(2);
const option = name => { const i = args.indexOf(name); return i >= 0 ? args[i + 1] : null; };
const origin = (option('--origin') || 'https://thinkgrow.kr').replace(/\/$/, '');
const withApi = !args.includes('--no-api');
const stamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19);
const output = path.join(__dirname, 'device-results', 'post-deploy', stamp);
const VIEWPORTS = {laptop: {width: 1280, height: 800}, phone: {width: 390, height: 844}};
// href: the short entrance on the home page (D-3a Hosting redirect); page: where it lands.
const ROLES = [
  {name: '교사', href: '/teacher', page: '/teacher/essay.html', heading: '교사 로그인', needsApi: true},
  {name: '학생', href: '/student', page: '/student/essay.html', heading: '학생 로그인', needsApi: true},
  {name: '보호자', href: '/parent/', page: '/parent/', heading: '로그인', needsApi: false},
  {name: '학교 관리자', href: '/school/', page: '/school/', heading: '학교 학습 현황', needsApi: false},
];
const report = {origin, readOnly: true, loggedIn: false, withApi, startedAt: new Date().toISOString(), checks: [], passed: false};

async function check(name, run) {
  try {
    const detail = await run();
    report.checks.push({name, ok: true, ...(detail ? {detail} : {})});
    console.log('  ok   ' + name);
  } catch (error) {
    report.checks.push({name, ok: false, error: String(error && error.message || error).split('\n')[0]});
    console.log('  FAIL ' + name + ' — ' + report.checks.at(-1).error);
  }
}
const expect = (condition, message) => { if (!condition) throw new Error(message); };

async function openPage(context, url) {
  const page = await context.newPage();
  page.errors = [];
  page.on('pageerror', e => page.errors.push(e.message));
  await page.goto(url, {waitUntil: 'load'});
  return page;
}
async function openLoginMenu(page) {
  // Since LAND-1 (2026-11-24) the landing nav has two dropdowns (로그인, 시작하기); the login one is #login-menu.
  const toggle = page.locator('#login-menu .menu-toggle');
  await page.locator('#hero-title').waitFor();
  expect(await toggle.count() === 1, '프론트 사이트에 로그인 메뉴가 없음 (새 화면이 아직 배포되지 않았나요?)');
  await toggle.click();
}
const noOverflow = page => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1);

(async () => {
  fs.mkdirSync(output, {recursive: true});
  const browser = await chromium.launch(require('./browser_launch_options'));
  try {
    const context = await browser.newContext({locale: 'ko-KR', viewport: VIEWPORTS.laptop});
    context.setDefaultTimeout(10000);

    if (withApi) {
      await check('API: /health 응답', async () => {
        const r = await context.request.get(origin + '/health');
        expect(r.status() === 200, 'status ' + r.status());
      });
      await check('API: /ready 서비스 상태', async () => {
        const r = await context.request.get(origin + '/ready');
        expect(r.status() === 200, 'status ' + r.status());
        const ready = await r.json();
        expect(ready.service_state === 'active', 'service_state=' + ready.service_state + ' (점검 모드라면 활성화가 아직 안 됨)');
        return {service_state: ready.service_state, release_scope: ready.release_scope};
      });
      await check('API: 로그인 없이 학급 목록은 거부(401)', async () => {
        const r = await context.request.get(origin + '/api/essay/classes');
        expect(r.status() === 401, 'status ' + r.status());
      });
    }

    for (const [label, viewport] of Object.entries(VIEWPORTS)) {
      await check(`프론트 사이트 로그인 메뉴 (${label})`, async () => {
        await Promise.all(context.pages().map(p => p.close()));
        const page = await openPage(context, origin + '/');
        await page.setViewportSize(viewport);
        await openLoginMenu(page);
        const menu = page.locator('#login-roles');
        await menu.waitFor({state: 'visible'});
        for (const role of ROLES) {
          const item = menu.getByRole('menuitem', {name: new RegExp('^' + role.name)});
          expect(await item.isVisible(), role.name + ' 항목이 안 보임');
          expect(await item.getAttribute('href') === role.href, role.name + ' 링크가 다름');
          const box = await item.boundingBox();
          expect(box && box.x >= 0 && box.x + box.width <= viewport.width + 1, role.name + ' 항목이 화면 밖으로 나감');
        }
        expect(await noOverflow(page), '가로 스크롤 생김');
        await page.screenshot({path: path.join(output, `home-menu-${label}.png`)});
        await page.keyboard.press('Escape');
        expect(await menu.isHidden(), 'Esc로 안 닫힘');
        const pills = await page.locator('a.pill').evaluateAll(a => a.map(x => [x.textContent.trim(), x.getAttribute('href')]));
        for (const [text, href] of [['교사 가입', '/teacher#signup'], ['학교 등록 신청', '/school/apply/']]) {
          const found = pills.filter(([t]) => t === text).map(([, h]) => h);
          expect(found.length >= 1 && found.every(h => h === href), text + ' 링크: ' + (found.join(', ') || '없음'));
        }
        expect(page.errors.length === 0, '스크립트 오류: ' + page.errors[0]);
      });
    }

    for (const role of ROLES) {
      await check(`${role.name} 링크 → 로그인 화면`, async () => {
        await Promise.all(context.pages().map(p => p.close()));
        const page = await openPage(context, origin + '/');
        await openLoginMenu(page);
        await Promise.all([page.waitForURL(u => decodeURI(u.pathname) === role.page), page.locator('#login-roles').getByRole('menuitem', {name: new RegExp('^' + role.name)}).click()]);
        if (role.needsApi && !withApi) return 'API 없이 실행해 주소만 확인';
        await page.getByRole('heading', {name: role.heading, exact: true}).first().waitFor({state: 'visible', timeout: 20000});
        const form = page.locator('#login-form');
        await form.waitFor({state: 'visible', timeout: 20000});
        for (const [label, viewport] of Object.entries(VIEWPORTS)) {
          await page.setViewportSize(viewport);
          expect(await noOverflow(page), label + ' 가로 스크롤 생김');
          await page.screenshot({path: path.join(output, `login-${role.href.replace(/[^a-z-]/gi, '') || 'role'}-${label}.png`)});
        }
        await page.setViewportSize(VIEWPORTS.laptop);
        expect(page.errors.length === 0, '스크립트 오류: ' + page.errors[0]);
      });
    }

    await check('학교 가입 신청 → 가입 칸 펼침', async () => {
      await Promise.all(context.pages().map(p => p.close()));
      const page = await openPage(context, origin + '/teacher/essay.html#signup');
      const box = page.locator('details:has(#cloud-signup-ui)');
      await page.waitForFunction(() => { const m = document.getElementById('cloud-signup-ui'); return m && m.closest('details') && m.closest('details').open; }, null, {timeout: 10000})
        .catch(() => { throw new Error('가입 칸이 펼쳐지지 않음 (새 화면이 아직 배포되지 않았나요?)'); });
      expect(!new URL(page.url()).hash, '주소의 #signup이 남음');
      if (!withApi) return 'API 없이 실행해 펼침만 확인';
      await page.locator('#school-code-preview-form').waitFor({state: 'visible', timeout: 20000});
      await page.waitForFunction(() => { const r = document.getElementById('school-code-preview-form').getBoundingClientRect(); return r.top >= 0 && r.top < innerHeight; }, null, {timeout: 12000});
      await box.screenshot({path: path.join(output, 'teacher-signup-open.png')});
      expect(page.errors.length === 0, '스크립트 오류: ' + page.errors[0]);
    });

    // D3B-7: the old page addresses go to the new ones (302) and keep the query.
    await check('옛 보호자 주소 /guardian.html?x=1#me → /parent/ (질의 유지)', async () => {
      await Promise.all(context.pages().map(p => p.close()));
      const page = await openPage(context, origin + '/guardian.html?x=1#me');
      const url = new URL(page.url());
      expect(url.pathname === '/parent/', '도착 경로가 ' + url.pathname);
      expect(url.searchParams.get('x') === '1', '질의 x=1이 사라짐: ' + url.search);
    });
    await check('옛 학교 관리자 주소 /school-admin.html → /school/', async () => {
      await Promise.all(context.pages().map(p => p.close()));
      const page = await openPage(context, origin + '/school-admin.html');
      expect(new URL(page.url()).pathname === '/school/', '도착 경로가 ' + new URL(page.url()).pathname);
    });
    await check('옛 학교 이용 신청 주소 /school-apply.html → /school/apply/', async () => {
      await Promise.all(context.pages().map(p => p.close()));
      const page = await openPage(context, origin + '/school-apply.html');
      expect(new URL(page.url()).pathname === '/school/apply/', '도착 경로가 ' + new URL(page.url()).pathname);
    });

    // D3B-5: the old Korean role addresses go to the new paths (302) and keep the query and hash.
    await check('옛 교사 주소 /교사용_프로그램/essay.html?view=vote → /teacher/essay.html (질의 유지)', async () => {
      await Promise.all(context.pages().map(p => p.close()));
      const page = await openPage(context, origin + '/교사용_프로그램/essay.html?view=vote');
      const url = new URL(page.url());
      expect(url.pathname === '/teacher/essay.html', '도착 경로가 ' + url.pathname);
      expect(url.searchParams.get('view') === 'vote', '질의 view=vote가 사라짐: ' + url.search);
    });
    // The lesson-entry page replaces itself with essay.html when its #token is not a real card,
    // so check the redirect response itself (the hash never reaches the server; browsers keep it).
    await check('옛 학생 주소 /학생용_프로그램/lesson-entry.html?a=1 → 302 /student/lesson-entry.html (질의 유지)', async () => {
      const r = await context.request.get(origin + '/' + encodeURIComponent('학생용_프로그램') + '/lesson-entry.html?a=1', {maxRedirects: 0});
      expect(r.status() === 302, 'status ' + r.status());
      const location = new URL(r.headers()['location'] || '', origin);
      expect(location.pathname === '/student/lesson-entry.html', '도착 경로가 ' + location.pathname);
      expect(location.search === '?a=1', '질의가 바뀜: ' + location.search);
    });
    await check('옛 학생 자산 /학생용_프로그램/theme.js → 최종 200', async () => {
      const r = await context.request.get(origin + '/' + encodeURIComponent('학생용_프로그램') + '/theme.js');
      expect(r.status() === 200, 'status ' + r.status());
      expect(new URL(r.url()).pathname === '/student/theme.js', '최종 경로가 ' + new URL(r.url()).pathname);
    });
  } finally {
    await browser.close();
  }
  report.finishedAt = new Date().toISOString();
  report.passed = report.checks.every(c => c.ok);
  fs.writeFileSync(path.join(output, 'report.json'), JSON.stringify(report, null, 2) + '\n');
  const failed = report.checks.filter(c => !c.ok).length;
  console.log(`\n${report.passed ? '통과' : '실패'}: ${report.checks.length - failed}/${report.checks.length}  →  ${path.relative(process.cwd(), output)}`);
  process.exit(report.passed ? 0 : 1);
})().catch(error => { console.error(error); process.exit(2); });
