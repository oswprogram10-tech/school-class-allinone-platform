// Synthetic UI screenshots for the teacher workspace card.
// Edge CDP fallback for tests/capture_ui_screens.js when Playwright is not
// installed. Uses the isolated device_server fixture only; every value below
// is made up and never touches production data.
const {spawn} = require('node:child_process');
const {existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync, rmSync} = require('node:fs');
const {tmpdir} = require('node:os');
const {join, resolve, dirname, basename} = require('node:path');
const {createHash, randomUUID} = require('node:crypto');

const root = resolve(__dirname, '..');
const card = arg('--card', 'UI-PLT-02');
const output = join(root, 'docs', 'ui-screens', card);
const fixtureDirectory = process.env.TEST_FIXTURE_DIRECTORY || join(__dirname, 'tmp', 'capture-ui');
const edge = join(process.env['ProgramFiles(x86)'] || 'C:/Program Files (x86)',
  'Microsoft/Edge/Application/msedge.exe');
const port = process.env.TEST_PORT || String(8900 + Math.floor(Math.random() * 80));
const base = `http://127.0.0.1:${port}`;

const screens = {
  'teacher-login': {login: false, ready: '#login-form'},
  'teacher-dashboard': {view: 'dashboard', ready: '.dashboard-metric'},
  'teacher-nav-open': {view: 'dashboard', ready: '.dashboard-metric', nav: '수업하기', navMenu: '#primary-nav-teacher-learn-menu'},
  'teacher-classes': {view: 'classes', classId: true},
  'teacher-problems': {view: 'problems'},
  'teacher-assignments': {view: 'assignments', classId: true},
  'teacher-grading': {grading: true, classId: true},
  'teacher-report-from-dashboard': {reportFromDashboard: true, classId: true, ready: '.report-progress'},
  'teacher-records': {view: 'records'},
  'teacher-setup': {view: 'setup'},
  // Extra card evidence: the setup policy step and the unfolded deployment
  // form are the two places the checkbox alignment is visible.
  'teacher-setup-checks': {view: 'setup', ready: '.setup-steps', setupChecks: true},
  'teacher-assignments-form': {view: 'assignments', classId: true, expandDeploy: true},
};

function arg(name, fallback) {
  const index = process.argv.indexOf(name);
  return index === -1 ? fallback : process.argv[index + 1];
}
const selected = arg('--screens', Object.keys(screens).join(','))
  .split(',').map(value => value.trim()).filter(Boolean);
const widths = arg('--widths', '1280,390')
  .split(',').map(value => Number(value.trim())).filter(Boolean);

const syntheticAnswer = '물은 햇볕을 받으면 표면에서 천천히 증발합니다. '
  + '물방울이 수증기로 바뀌어 공기 중으로 흩어지기 때문에 컵에 남은 물의 양이 줄어듭니다. '
  + '이때 온도가 높을수록 증발이 더 빠르게 일어납니다.';

mkdirSync(output, {recursive: true});
mkdirSync(fixtureDirectory, {recursive: true});

const sleep = ms => new Promise(r => setTimeout(r, ms));

async function apiJson(path, payload, cookie) {
  const headers = {'Content-Type': 'application/json'};
  if (cookie) headers.Cookie = cookie;
  const response = await fetch(`${base}/api/essay/${path}`, {
    method: 'POST', headers, body: JSON.stringify(payload),
  });
  const body = await response.json();
  if (!response.ok) throw new Error(`${path}: ${response.status} ${JSON.stringify(body)}`);
  return {body, cookie: cookieOf(response)};
}

function cookieOf(response) {
  const values = typeof response.headers.getSetCookie === 'function'
    ? response.headers.getSetCookie()
    : [response.headers.get('set-cookie')].filter(Boolean);
  return values.map(value => value.split(';')[0]).join('; ');
}

async function seedSubmission(fixture) {
  const login = await apiJson('login', {login: 'phone-test', password: 'synthetic-phone-password'});
  let cookie = login.cookie;
  const assignment = fixture.assignment_id;
  try {
    await apiJson('answer', {
      assignment_id: assignment,
      body: syntheticAnswer,
      structured_answer: null,
      expected_version: 0,
      submit: true,
      media_ids: [],
      request_id: randomUUID(),
    }, cookie);
  } finally {
    await fetch(`${base}/api/essay/logout`, {method: 'POST', headers: {Cookie: cookie}}).catch(() => {});
  }
}

async function main() {
  let server, browser, ws, id = 0;
  const pending = new Map();
  const send = (method, params = {}) => new Promise((resolveCall, reject) => {
    pending.set(++id, {resolve: resolveCall, reject});
    ws.send(JSON.stringify({id, method, params}));
  });
  const evaluate = async expression => {
    const result = await send('Runtime.evaluate', {expression, returnByValue: true, awaitPromise: true});
    if (result.exceptionDetails) throw new Error(JSON.stringify(result.exceptionDetails));
    return result.result.value;
  };
  const waitFor = async (expression, limit = 160) => {
    for (let n = 0; n < limit; n++) {
      if (await evaluate(expression)) return true;
      await sleep(100);
    }
    throw new Error('Timed out waiting for ' + expression + ' :: ' + await evaluate(`JSON.stringify({path:location.pathname,body:document.body.className,view:typeof currentView==='undefined'?null:currentView,workspaceHidden:document.getElementById('workspace')?.hidden,workspaceText:(document.querySelector('.workspace-content,#workspace')?.textContent||'').slice(0,200)})`));
  };
  const navMenuOpen = spec => evaluate(`(() => {
    const menu = document.querySelector(${JSON.stringify(spec.navMenu)});
    return !!menu && menu.getBoundingClientRect().height > 0;
  })()`);
  const ensureNavMenuOpen = async spec => {
    if (await navMenuOpen(spec)) return;
    await evaluate(`(() => {
      const trigger = [...document.querySelectorAll('.nav-trigger, button')]
        .find(node => node.textContent.trim() === ${JSON.stringify(spec.nav)});
      if (trigger) trigger.click();
    })()`);
    await waitFor(`(() => {
      const menu = document.querySelector(${JSON.stringify(spec.navMenu)});
      return !!menu && menu.getBoundingClientRect().height > 0;
    })()`, 240);
    await sleep(250);
  };
  const captured = [];
  const profile = mkdtempSync(join(tmpdir(), 'thinkgrow-platform-capture-'));

  try {
    server = spawn(process.env.PYTHON || 'python', ['-B', 'tests/device_server.py', '--port', port,
      '--results', fixtureDirectory, '--parent-pipe'], {cwd: root, stdio: ['pipe', 'pipe', 'pipe']});
    let ready = false;
    server.stdout.on('data', data => { if (data.toString().includes('TEST_READY')) ready = true; });
    server.stderr.on('data', data => process.stderr.write(data));
    for (let n = 0; n < 600 && !ready; n++) {
      if (server.exitCode !== null) throw new Error('Fixture server exited');
      await sleep(250);
    }
    if (!ready) throw new Error('Fixture server startup timeout');
    const fixture = JSON.parse(readFileSync(join(fixtureDirectory, 'fixture.json'), 'utf8'));
    await seedSubmission(fixture);

    browser = spawn(edge, ['--headless', '--disable-extensions', '--disable-gpu', '--no-first-run',
      '--remote-debugging-port=0', '--user-data-dir=' + profile, 'about:blank'],
    {windowsHide: true, stdio: 'ignore'});
    for (let n = 0; !existsSync(join(profile, 'DevToolsActivePort')); n++) {
      if (n > 120) throw new Error('Browser did not start');
      await sleep(100);
    }
    const debugPort = readFileSync(join(profile, 'DevToolsActivePort'), 'utf8').split('\n')[0];
    const tabs = await (await fetch('http://127.0.0.1:' + debugPort + '/json')).json();
    const tab = tabs.find(item => item.type === 'page' && item.url === 'about:blank');
    ws = new WebSocket(tab.webSocketDebuggerUrl);
    await new Promise(r => ws.addEventListener('open', r, {once: true}));
    ws.addEventListener('message', event => {
      const message = JSON.parse(event.data);
      if (!message.id) return;
      const call = pending.get(message.id);
      pending.delete(message.id);
      message.error ? call.reject(message.error) : call.resolve(message.result);
    });
    await send('Page.enable');
    await send('Runtime.enable');

    const teacher = fixture.teacher;
    const assignment = JSON.stringify(fixture.assignment_id);

    async function login() {
      await send('Page.navigate', {url: `${base}/교사용_프로그램/essay.html`});
      await waitFor(`!!document.getElementById('login-form') && !document.querySelector('#login-form button').disabled`);
      await evaluate(`(() => {
        const form = document.getElementById('login-form');
        form.querySelector('input[name=login]').value = ${JSON.stringify(teacher.login)};
        form.querySelector('input[name=password]').value = ${JSON.stringify(teacher.password)};
        form.requestSubmit();
      })()`);
      await waitFor(`document.getElementById('workspace') && !document.getElementById('workspace').hidden`, 240);
      // The fixture teacher has not completed personal setup; wait for the
      // setup view to render before choosing the draft path, otherwise it can
      // replace the dashboard after this helper returns.
      await waitFor(`(() => {
        if (document.querySelector('.dashboard-metric')) return true;
        return [...document.querySelectorAll('#workspace button')]
          .some(node => node.textContent.trim() === '임시 저장하고 나중에 설정');
      })()`, 600);
      await evaluate(`(() => {
        const button = [...document.querySelectorAll('#workspace button')]
          .find(node => node.textContent.trim() === '임시 저장하고 나중에 설정');
        if (button) button.click();
      })()`);
      await sleep(900);
      await waitFor(`!!document.querySelector('.workspace-content')`, 240);
    }

    async function openTeacherLogin() {
      await send('Page.navigate', {url: `${base}/교사용_프로그램/essay.html`});
      await waitFor(`!!document.getElementById('login-form') && !document.querySelector('#login-form button').disabled`);
      await waitFor(`(() => {
        const auth = document.getElementById('auth');
        const boot = document.getElementById('auth-boot');
        return !!auth && !auth.hidden && (!boot || boot.hidden)
          && !document.body.classList.contains('auth-booting');
      })()`, 240);
      for (let n = 0; n < 30; n++) {
        const running = await evaluate(`document.getAnimations().some(a => a.playState === 'running')`);
        if (!running) break;
        await sleep(100);
      }
      await sleep(300);
    }

    async function openScreen(spec) {
      if (spec.classId) {
        await evaluate(`classId = (Array.isArray(classes) && classes[0]) ? classes[0].id : classId`);
      }
      if (spec.reportFromDashboard) {
        // Open the submission report straight from the dashboard, the path
        // that used to miss body.teacher-work-view. Retry because a late
        // draft-save can put the setup view back.
        const open = `(async () => {
          await openReport(document.querySelector('.workspace-content'), ${assignment});
        })()`;
        let opened = false;
        for (let attempt = 0; attempt < 6 && !opened; attempt++) {
          await evaluate(`render('dashboard')`);
          await waitFor(`!!document.querySelector('.workspace-content') && !!document.querySelector('.dashboard-metric')`, 240);
          await sleep(600);
          await evaluate(open);
          await sleep(800);
          opened = await evaluate(`!!document.querySelector('.report-progress') && document.body.classList.contains('teacher-work-view') && !document.body.classList.contains('dashboard-view')`);
        }
        if (!opened) throw new Error('Report from dashboard did not keep the teacher work style');
        await waitFor(`!!document.querySelector('.report-progress')`, 240);
      } else if (spec.grading) {
        // The grading screen is opened from the assignment list in the real
        // workspace; render that view first so body.teacher-work-view is set
        // before the capture, matching the user's navigation path. A late
        // draft-save can still put the setup view back, so retry until the
        // grading split stays on screen.
        const grading = `(async () => {
          const report = await api('submissions?assignment_id=' + ${assignment});
          const student = report.students.find(item => item.version);
          if (!student) throw new Error('No submitted student in the synthetic fixture');
          const parent = document.querySelector('.workspace-content');
          parent.replaceChildren();
          await gradeView(parent, report, student);
        })()`;
        let graded = false;
        for (let attempt = 0; attempt < 6 && !graded; attempt++) {
          await evaluate(`render('assignments')`);
          await waitFor(`!!document.querySelector('.workspace-content') && document.body.classList.contains('teacher-work-view')`, 240);
          await sleep(600);
          await evaluate(grading);
          await sleep(800);
          graded = await evaluate(`!!document.querySelector('.grading-split-layout') && document.body.classList.contains('teacher-work-view')`);
        }
        if (!graded) throw new Error('Grading view did not stay on screen');
        await waitFor(`!!document.querySelector('.grading-split-layout')`, 240);
      } else {
        // A late draft-save render can put the setup view back; render again
        // until the requested view stays on screen.
        for (let attempt = 0; attempt < 5; attempt++) {
          await evaluate(`render(${JSON.stringify(spec.view)})`);
          await waitFor(`!!document.querySelector('.workspace-content')`, 240);
          await sleep(700);
          const settled = await evaluate(`typeof currentView === 'undefined' || currentView === ${JSON.stringify(spec.view)}`);
          if (settled) break;
        }
      }
      if (spec.setupChecks) {
        // Step 3 holds the policy checkboxes; the wizard keeps `step` local,
        // so reach it through the real "다음 단계" button. Click one step at a
        // time: the shared button helper ignores clicks while it is busy.
        for (let n = 0; n < 2; n++) {
          await evaluate(`(() => {
            const next = [...document.querySelectorAll('.setup-controls button')]
              .find(node => node.textContent.trim() === '다음 단계');
            if (next) next.click();
          })()`);
          await sleep(250);
        }
        await waitFor(`document.querySelector('.setup-steps > li.is-current .setup-step-name')?.textContent.includes('개인정보')`, 240);
      }
      if (spec.expandDeploy) {
        await evaluate(`(() => {
          [...document.querySelectorAll('details')].forEach(node => {
            if (node.querySelector('h2')?.textContent === '새 과제 배포') node.open = true;
          });
        })()`);
        await waitFor(`!![...document.querySelectorAll('label.check-field')].find(node => node.textContent.includes('마감 후 제출 허용'))`, 240);
      }
      if (spec.ready) await waitFor(`!!document.querySelector(${JSON.stringify(spec.ready)})`, 240);
      if (spec.nav) await ensureNavMenuOpen(spec);
      await evaluate(`(() => {
        const notice = document.getElementById('notice');
        if (notice) { notice.textContent = ''; notice.className = ''; }
      })()`);
      await sleep(700);
    }

    for (const name of selected) {
      const spec = screens[name];
      if (!spec) throw new Error(`Unknown screen: ${name}`);
      for (const width of widths) {
        const height = width === 390 ? 844 : 900;
        await send('Emulation.setDeviceMetricsOverride', {
          width, height, deviceScaleFactor: 1, mobile: width < 700,
        });
        if (spec.login === false) await openTeacherLogin();
        else {
          await login();
          await openScreen(spec);
        }
        for (const theme of ['light', 'dark']) {
          await evaluate(`window.ThinkGrowTheme.set(${JSON.stringify(theme)})`);
          await sleep(350);
          if (spec.nav) {
            await ensureNavMenuOpen(spec);
            if (!await navMenuOpen(spec)) {
              throw new Error(`Primary navigation is closed before capture: ${name}-${theme}-${width}`);
            }
          }
          const shot = await send('Page.captureScreenshot', {
            format: 'png', captureBeyondViewport: !spec.nav,
          });
          const file = join(output, `${name}-${theme}-${width}.png`);
          writeFileSync(file, Buffer.from(shot.data, 'base64'));
          captured.push(file);
          console.log(file);
        }
      }
    }
  } finally {
    if (ws?.readyState === 1) await send('Browser.close').catch(() => {});
    if (browser?.exitCode === null) browser.kill();
    if (server && server.exitCode === null) {
      server.stdin.end();
      await sleep(400);
      if (server.exitCode === null) server.kill();
    }
    if (resolve(dirname(profile)) === resolve(tmpdir()) && basename(profile).startsWith('thinkgrow-platform-capture-')) {
      for (let n = 0; n < 10; n++) {
        try { rmSync(profile, {recursive: true, force: true}); break; } catch { await sleep(200); }
      }
    }
  }
  writeFileSync(join(fixtureDirectory, 'capture-report.json'), JSON.stringify({
    status: 'passed',
    card,
    screenshots: captured.length,
    synthetic_only: true,
    folder: `docs/ui-screens/${card}`,
    digest: createHash('sha256').update(captured.join('\n')).digest('hex'),
  }, null, 2) + '\n');
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
