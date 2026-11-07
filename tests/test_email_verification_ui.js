// Firebase REST is mocked. No real credentials, emails or Auth records are used.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.join(__dirname, '..');
const source = fs.readFileSync(path.join(root, 'cloud/site/email-verification.js'), 'utf8');

function harness({ verified = false, failure = '', differentUser = false, project = 'schoolclassscorecheck' } = {}) {
  const ids = Object.fromEntries(['email-verification-form', 'verification-email', 'verification-password',
    'verification-send', 'verification-check', 'verification-status'].map(id => [id, {
      value: '', textContent: '', disabled: false, listeners: {},
      addEventListener(name, fn) { this.listeners[name] = fn; }, reportValidity() { return true; }
    }]));
  ids['verification-email'].value = 'owner@example.invalid';
  ids['verification-password'].value = 'synthetic-password';
  const calls = [];
  const secret = 'synthetic-id-token';
  const ctx = vm.createContext({
    document: { getElementById: id => ids[id] }, location: { protocol: 'https:', hostname: 'schoolclassscorecheck.web.app' },
    fetch: async (url, options) => {
      assert.equal(options.credentials, 'omit');
      assert.equal(options.cache, 'no-store');
      assert.equal(options.redirect, 'error');
      const body = options.body ? JSON.parse(options.body) : null;
      calls.push({ url, body });
      let result;
      if (url === '/__/firebase/init.json') result = { projectId: project, apiKey: 'synthetic-web-key' };
      else if (url.includes('accounts:signInWithPassword')) {
        if (failure) return { ok: false, json: async () => ({ error: { message: failure } }) };
        result = { localId: 'owner-uid', email: 'owner@example.invalid', idToken: secret };
      } else if (url.includes('accounts:lookup')) result = { users: [{ localId: differentUser ? 'other-uid' : 'owner-uid', email: 'owner@example.invalid', emailVerified: verified }] };
      else if (url.includes('accounts:sendOobCode')) result = { email: 'owner@example.invalid' };
      else throw new Error('Unexpected network destination');
      return { ok: true, json: async () => result };
    }
  });
  // Any access to browser storage fails the test.
  vm.runInContext("Object.defineProperty(globalThis, 'localStorage', {get(){throw Error('storage access')}});Object.defineProperty(globalThis, 'sessionStorage', {get(){throw Error('storage access')}});", ctx);
  vm.runInContext(source, ctx);
  async function act(send = true) {
    ids[send ? 'email-verification-form' : 'verification-check'].listeners[send ? 'submit' : 'click']({ preventDefault() {} });
    for (let n = 0; n < 30 && ids['verification-send'].disabled; n++) await new Promise(resolve => setImmediate(resolve));
    assert.equal(ids['verification-send'].disabled, false);
    assert.equal(ids['verification-password'].value, '');
    assert.ok(!ids['verification-status'].textContent.includes(secret));
  }
  return { ids, calls, act, status: () => ids['verification-status'].textContent };
}

test('send verifies the signed-in identity and sends only its token, then prevents immediate resend', async () => {
  const h = harness();
  await h.act();
  assert.match(h.status(), /인증 메일을 보냈습니다/);
  assert.equal(h.calls.length, 4);
  assert.deepEqual(h.calls[3].body, { requestType: 'VERIFY_EMAIL', idToken: 'synthetic-id-token' });
  assert.equal(h.calls[1].body.password, 'synthetic-password');
  h.ids['verification-password'].value = 'synthetic-password';
  await h.act();
  assert.equal(h.calls.length, 4);
  assert.match(h.status(), /1분 후/);
});

test('status check and already verified accounts never send mail', async () => {
  for (const verified of [false, true]) {
    const h = harness({ verified });
    await h.act(false);
    assert.equal(h.calls.length, 3);
    assert.match(h.status(), verified ? /인증이 완료된/ : /아직 완료되지/);
  }
  const h = harness({ verified: true });
  await h.act();
  assert.equal(h.calls.length, 3);
  assert.match(h.status(), /인증이 완료된/);
});

test('invalid credentials are generic and never trigger mail', async () => {
  const h = harness({ failure: 'INVALID_LOGIN_CREDENTIALS' });
  await h.act();
  assert.equal(h.calls.length, 2);
  assert.equal(h.status(), '이메일 또는 비밀번호를 확인해 주세요.');
});

test('Firebase throttling is reported without leaking response contents', async () => {
  const h = harness({ failure: 'TOO_MANY_ATTEMPTS_TRY_LATER' });
  await h.act();
  assert.match(h.status(), /잠시 후/);
  assert.equal(h.calls.length, 2);
});

test('a mismatched identity and a different Hosting project fail closed', async () => {
  const otherUser = harness({ differentUser: true });
  await otherUser.act();
  assert.match(otherUser.status(), /본인 계정을 확인하지 못/);
  assert.equal(otherUser.calls.length, 3);
  const otherProject = harness({ project: 'other-project' });
  await otherProject.act();
  assert.match(otherProject.status(), /인증 설정을 확인할 수 없/);
  assert.equal(otherProject.calls.length, 1);
});

test('repeated clicks while the request is pending start only one sign-in', async () => {
  const h = harness();
  const pending = h.act();
  await h.act();
  await pending;
  assert.equal(h.calls.filter(c => c.url.includes('signInWithPassword')).length, 1);
});

test('cloud entry link mounts in the split login panel when present', async () => {
  const authEntries = [], panelEntries = [];
  const auth = {
    append(entry) { authEntries.push(entry); },
    querySelector(selector) { return selector === '.login-panel-inner' ? { append(entry) { panelEntries.push(entry); } } : null; }
  };
  function element(tag, text, attrs) { return { tag, text, ...attrs, children: [], append(...children) { this.children.push(...children); } }; }
  const ctx = vm.createContext({
    document: { getElementById: id => id === 'auth' ? auth : null },
    el: element, card: (parent, title) => { const box = element('section', title); parent.push(box); return box; },
    recordsView: async parent => { parent.push('original-records'); },
    onboardingView: async parent => { parent.push('original-onboarding'); }
  });
  vm.runInContext(fs.readFileSync(path.join(root, 'cloud/site/cloud-email-verification-ui.js'), 'utf8'), ctx);
  assert.equal(authEntries.length, 0);
  assert.equal(panelEntries.length, 1);
  assert.equal(panelEntries[0].children[0].href, '/email-verification.html');
});

test('cloud entry link stays on the login screen and the panel lives only in settings', async () => {
  const panels = [], auth = { append(entry) { panels.push(entry); } };
  function element(tag, text, attrs) { return { tag, text, ...attrs, children: [], append(...children) { this.children.push(...children); } }; }
  const ctx = vm.createContext({
    document: { getElementById: id => id === 'auth' ? auth : null },
    el: element, card: (parent, title) => { const box = element('section', title); parent.push(box); return box; },
    recordsView: async parent => { parent.push('original-records'); },
    onboardingView: async parent => { parent.push('original-onboarding'); }
  });
  vm.runInContext(fs.readFileSync(path.join(root, 'cloud/site/cloud-email-verification-ui.js'), 'utf8'), ctx);
  assert.equal(panels[0].children[0].href, '/email-verification.html');
  const records = [], onboarding = [];
  await ctx.recordsView(records); await ctx.onboardingView(onboarding);
  assert.equal(records.at(-1), 'original-records');
  // Email verification lives only in 설정 → 계정·데이터·백업; onboarding is left as it was.
  assert.deepEqual(onboarding, ['original-onboarding']);
  assert.equal(records[0].children[1].target, '_blank');
  assert.equal(records[0].children[1].rel, 'noopener noreferrer');
});
