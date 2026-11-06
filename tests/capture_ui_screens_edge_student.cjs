// Synthetic UI screenshots for the student workspace card.
// Edge CDP fallback for tests/capture_ui_screens.js when Playwright is not
// installed. Uses the isolated device_server fixture only; every value below
// is made up and never touches production data.
const {spawn} = require('node:child_process');
const {existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync, rmSync} = require('node:fs');
const {tmpdir} = require('node:os');
const {join, resolve, dirname, basename} = require('node:path');
const {createHash} = require('node:crypto');

const root = resolve(__dirname, '..');
const card = arg('--card', 'UI-PLT-03');
const output = join(root, 'docs', 'ui-screens', card);
const fixtureDirectory = process.env.TEST_FIXTURE_DIRECTORY || join(__dirname, 'tmp', 'capture-ui-student');
const edge = join(process.env['ProgramFiles(x86)'] || 'C:/Program Files (x86)',
  'Microsoft/Edge/Application/msedge.exe');
const port = process.env.TEST_PORT || String(8980 + Math.floor(Math.random() * 80));
const base = `http://127.0.0.1:${port}`;

const screens = {
  'student-login': {login: true},
  'student-picture-login': {login: true, picture: true},
  'student-start': {view: 'student-start', ready: '.metro-tile'},
  'student-home': {view: 'student-home', ready: '.student-activity-card'},
  'student-courses': {view: 'student-courses', ready: '.student-course-list'},
  'student-answer': {answer: true},
};

const syntheticAnswer = '물은 햇볕을 받으면 표면에서 천천히 증발합니다. '
  + '물방울이 수증기로 바뀌어 공기 중으로 흩어지기 때문에 컵에 남은 물의 양이 줄어듭니다. '
  + '이때 온도가 높을수록 증발이 더 빠르게 일어납니다.';

function arg(name, fallback) {
  const index = process.argv.indexOf(name);
  return index === -1 ? fallback : process.argv[index + 1];
}
const selected = arg('--screens', Object.keys(screens).join(','))
  .split(',').map(value => value.trim()).filter(Boolean);
const widths = arg('--widths', '1280,390')
  .split(',').map(value => Number(value.trim())).filter(Boolean);

mkdirSync(output, {recursive: true});
mkdirSync(fixtureDirectory, {recursive: true});

const sleep = ms => new Promise(r => setTimeout(r, ms));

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
  const waitFor = async (expression, limit = 200) => {
    for (let n = 0; n < limit; n++) {
      if (await evaluate(expression)) return true;
      await sleep(100);
    }
    throw new Error('Timed out waiting for ' + expression);
  };
  const captured = [];
  const profile = mkdtempSync(join(tmpdir(), 'thinkgrow-student-capture-'));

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
    const student = fixture.students[0];
    const assignment = JSON.stringify(fixture.assignment_id);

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

    async function openLogin() {
      await send('Page.navigate', {url: `${base}/학생용_프로그램/essay.html`});
      await waitFor(`!!document.getElementById('login-form') && !document.querySelector('#login-form button').disabled`);
      await waitFor(`(() => {
        const auth = document.getElementById('auth');
        const boot = document.getElementById('auth-boot');
        return !!auth && !auth.hidden && (!boot || boot.hidden)
          && !document.body.classList.contains('auth-booting');
      })()`);
      // Login animations run 420ms with a 130ms delay on the panel; wait for
      // them to finish instead of guessing, otherwise the shot is half-faded.
      for (let n = 0; n < 30; n++) {
        const running = await evaluate(`document.getAnimations().some(a => a.playState === 'running')`);
        if (!running) break;
        await sleep(100);
      }
      await sleep(300);
    }

    async function login() {
      // A previous screen may have left the browser signed in; in that case the
      // app boots straight into the workspace and there is no form to submit.
      await send('Page.navigate', {url: `${base}/학생용_프로그램/essay.html`});
      await sleep(600);
      const onLogin = await evaluate(`(() => {
        const auth = document.getElementById('auth');
        return !!auth && !auth.hidden && !!document.getElementById('login-form');
      })()`);
      if (onLogin) {
        await waitFor(`!!document.getElementById('login-form') && !document.querySelector('#login-form button').disabled`);
        await evaluate(`(() => {
          const form = document.getElementById('login-form');
          form.querySelector('input[name=login]').value = ${JSON.stringify(student.login)};
          form.querySelector('input[name=password]').value = ${JSON.stringify(student.code)};
          form.requestSubmit();
        })()`);
      }
      await waitFor(`!!document.getElementById('workspace') && !document.getElementById('workspace').hidden`, 300);
      await waitFor(`!!document.querySelector('.workspace-content, #workspace > *')`, 300);
      await sleep(500);
    }

    async function openPictureLogin() {
      await evaluate(`(() => {
        const details = document.getElementById('picture-login');
        if (!details) return;
        details.hidden = false;
        details.open = true;
        document.getElementById('picture-login-id').value = ${JSON.stringify(student.login)};
      })()`);
      // The fixture has no picture-catalog route, so wait for the built-in
      // failure state before replacing it with synthetic icons.
      await waitFor(`!!document.querySelector('#picture-catalog .error')`, 100);
      await evaluate(`(() => {
        const grid = document.getElementById('picture-catalog');
        const glyphs = ['🌱','☀️','🌧️','⭐','🐢','🐳','📚','✏️','🔵','🟡','🟢','🟣'];
        grid.replaceChildren();
        glyphs.forEach((glyph, index) => {
          const item = document.createElement('button');
          item.type = 'button';
          item.textContent = glyph;
          item.dataset.iconId = 'synthetic-' + (index + 1);
          item.setAttribute('aria-label', '합성 그림 ' + (index + 1) + ' 선택');
          item.setAttribute('aria-pressed', index < 2 ? 'true' : 'false');
          grid.append(item);
        });
        document.getElementById('picture-sequence').textContent = '합성 그림 1 → 합성 그림 2 · 3개 더 골라 주세요.';
        const auth = document.getElementById('auth');
        if (auth) auth.scrollTop = 0;
      })()`);
      await sleep(300);
    }

    async function openScreen(spec) {
      if (spec.login) {
        await openLogin();
        if (spec.picture) await openPictureLogin();
        return;
      }
      await login();
      if (spec.answer) {
        await evaluate(`(async () => {
          const parent = document.getElementById('workspace');
          await studentAnswer(parent, ${assignment});
        })()`);
        await waitFor(`!!document.querySelector('textarea.answer')`, 300);
        await evaluate(`(() => {
          const answer = document.querySelector('textarea.answer');
          answer.value = ${JSON.stringify(syntheticAnswer)};
          answer.dispatchEvent(new Event('input', {bubbles: true}));
        })()`);
        await sleep(500);
      } else {
        await evaluate(`render(${JSON.stringify(spec.view)})`);
        await waitFor(`!!document.querySelector('.workspace-content, #workspace > *')`, 300);
      }
      if (spec.ready) await waitFor(`!!document.querySelector(${JSON.stringify(spec.ready)})`, 300);
      if (spec.view === 'student-home') {
        await waitFor(`(() => {
          const el = document.querySelector('.student-activity-summary');
          return el && !el.textContent.includes('확인하는 중');
        })()`, 200);
      }
      if (spec.view === 'student-courses') {
        // Let the fixture's failed course request settle before replacing the
        // list, then show a neutral status line instead of the fixture error.
        await waitFor(`(() => {
          const list = document.querySelector('.student-course-list');
          const status = list && list.previousElementSibling;
          return !!status && !status.textContent.includes('불러오는 중');
        })()`, 200);
        // The fixture has no published course offering, so fill the empty list
        // with synthetic markup that uses the same classes as offeringCard().
        await evaluate(`(() => {
          const list = document.querySelector('.student-course-list');
          if (!list) return;
          list.replaceChildren();
          const p = (tag, text, className) => {
            const node = document.createElement(tag);
            if (text !== null) node.textContent = text;
            if (className) node.className = className;
            return node;
          };
          const offering = p('section', null, 'card student-course-offering');
          offering.append(
            p('h3', '물의 상태 변화 탐구'),
            p('p', '과학 · 5~6학년', 'muted'),
            p('p', '물이 증발하는 조건을 관찰하고 글로 설명하는 수업입니다.'),
            p('p', '과제 제출 확인 1 / 3', 'student-course-progress')
          );
          const unit = p('section', null, 'student-course-unit');
          unit.append(p('h4', '1단원 · 물의 상태 변화'));
          const session = p('div', null, 'student-course-session');
          session.append(
            p('h5', '1차시 · 증발 관찰하기'),
            p('p', '목표: 증발이 일어나는 조건을 설명한다.', 'muted')
          );
          const item = p('div', null, 'student-course-item');
          item.append(
            p('h4', '과제 · 증발 설명하기'),
            p('p', '제출 확인됨', 'student-course-state'),
            p('p', '마감 2026-11-12 오후 6:00', 'muted')
          );
          const open = p('button', '문제·답안 열기', 'secondary');
          open.type = 'button';
          item.append(open);
          session.append(item);
          const inquiry = p('div', null, 'student-course-item');
          inquiry.append(
            p('h4', '탐구 활동 · 물방울 관찰'),
            p('p', '지금 참여할 수 있어요', 'student-course-state'),
            p('p', '활동을 열어 본 것은 완료로 계산하지 않습니다.', 'muted')
          );
          session.append(inquiry);
          unit.append(session);
          const session2 = p('div', null, 'student-course-session');
          session2.append(
            p('h5', '2차시 · 증발과 응결 비교하기'),
            p('p', '목표: 두 현상의 차이를 예로 설명한다.', 'muted')
          );
          const game = p('div', null, 'student-course-item');
          game.append(
            p('h4', '게임 활동 · 상태 변화 퀴즈'),
            p('p', '수업에 연결된 게임 활동입니다. 참여 기록은 학습 완료를 뜻하지 않습니다.', 'student-course-state')
          );
          session2.append(game);
          unit.append(session2);
          offering.append(unit);
          list.append(offering);
        })()`);
        await evaluate(`(() => {
          const status = document.querySelector('.student-course-list')?.previousElementSibling;
          if (status) {
            status.textContent = '공개된 수업을 불러왔습니다.';
            status.className = 'muted';
          }
        })()`);
      }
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
        const height = name === 'student-picture-login'
          ? (width === 390 ? 1900 : 1400)
          : (width === 390 ? 844 : 900);
        await send('Emulation.setDeviceMetricsOverride', {
          width, height, deviceScaleFactor: 1, mobile: width < 700,
        });
        await openScreen(spec);
        for (const theme of ['light', 'dark']) {
          await evaluate(`window.ThinkGrowTheme.set(${JSON.stringify(theme)})`);
          await sleep(350);
          const shot = await send('Page.captureScreenshot', {format: 'png', captureBeyondViewport: true});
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
    if (resolve(dirname(profile)) === resolve(tmpdir()) && basename(profile).startsWith('thinkgrow-student-capture-')) {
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
