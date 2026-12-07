import {
  $, authPanel, portal, loginForm, registerForm, acceptForm, status, portalStatus, panel, kidSheet, TABS,
  state, request, say, hush, setHome, setInbox
} from './guardian-core.js';
import { goTo, coverMark, setCoverShown, resetBook } from './guardian-book.js';
import { loadPortal } from './guardian-menus.js';
import { slStore } from './guardian-school-life.js';
let mode = 'login';
// 로그인·가입 안내 글: 오류는 빨간 테두리·아이콘으로, 로그인 오류면 입력칸도 빨갛게
function authSay(text, {error = false, fields = null} = {}) {
  status.textContent = text;
  status.classList.toggle('is-error', Boolean(error && text));
  for (const input of document.querySelectorAll('#auth-panel input[aria-invalid]')) input.removeAttribute('aria-invalid');
  for (const input of fields || []) input.setAttribute('aria-invalid', 'true');
}
document.querySelectorAll('#auth-panel input').forEach(input => input.addEventListener('input', () => input.removeAttribute('aria-invalid')));
let savedInvite = '';

function showMode(next) {
  mode = next;
  loginForm.hidden = next !== 'login';
  registerForm.hidden = next !== 'register';
  $('auth-title').textContent = next === 'login' ? '로그인' : '초대 코드로 가입';
  $('auth-description').textContent = next === 'login'
    ? '등록한 이메일과 비밀번호로 로그인합니다.'
    : '교사가 발급한 자녀 연결 초대 코드가 필요합니다.';
  document.querySelectorAll('.tab[data-mode]').forEach(tab => {
    const active = tab.dataset.mode === next;
    tab.classList.toggle('is-active', active);
    tab.setAttribute('aria-selected', String(active));
  });
  authSay('');
}

function showPortalTab(next) {
  goTo(Math.max(0, TABS.indexOf(next)), {focus: true});
}

document.querySelectorAll('.tab[data-mode]').forEach(tab => tab.addEventListener('click', () => showMode(tab.dataset.mode)));
document.querySelectorAll('[data-guardian-tab]').forEach(tab => {
  tab.addEventListener('click', () => showPortalTab(tab.dataset.guardianTab));
});
goTo(Math.max(0, TABS.indexOf(location.hash.slice(1))));
const invite = new URLSearchParams(location.search).get('invite');
if (invite) {
  savedInvite = invite;
  registerForm.elements.invite_code.value = invite;
  acceptForm.elements.invite_code.value = invite;
  showMode('register');
}

loginForm.addEventListener('submit', async event => {
  event.preventDefault();
  if (!loginForm.reportValidity()) return;
  const submit = loginForm.querySelector('[type="submit"]');
  submit.disabled = true;
  authSay('로그인 정보를 확인하고 있습니다.');
  try {
    await request('login', {email:loginForm.elements.email.value.trim(), password:loginForm.elements.password.value});
    loginForm.elements.password.value = '';
    if (savedInvite) acceptForm.elements.invite_code.value = savedInvite;
    authSay('');
    await loadPortal();
    goTo(savedInvite ? 4 : 0, {focus: true});
  } catch (error) {
    const unverified = error.code === 'EMAIL_VERIFICATION_REQUIRED';
    authSay(unverified ? '이메일 인증이 필요합니다. 인증 메일의 링크를 누른 뒤 다시 로그인해 주세요.' : error.message,
      {error: true, fields: unverified ? [loginForm.elements.email] : [loginForm.elements.email, loginForm.elements.password]});
  } finally { submit.disabled = false; }
});

registerForm.addEventListener('submit', async event => {
  event.preventDefault();
  if (!registerForm.reportValidity()) return;
  const submit = registerForm.querySelector('[type="submit"]');
  submit.disabled = true;
  authSay('보호자 계정을 만들고 있습니다.');
  try {
    const result = await request('register', {
      name:registerForm.elements.name.value.trim(), invite_code:registerForm.elements.invite_code.value.trim(),
      email:registerForm.elements.email.value.trim(), password:registerForm.elements.password.value
    });
    registerForm.elements.password.value = '';
    authSay(result.message + ' 인증 메일이 보이지 않으면 아래에서 다시 보내 주세요.');
    registerForm.reset();
    if (invite) registerForm.elements.invite_code.value = invite;
  } catch (error) {
    if (error.code === 'ACCOUNT_EXISTS') {
      savedInvite = registerForm.elements.invite_code.value.trim();
      showMode('login');
      authSay('이 이메일로 이미 계정이 있습니다. 로그인한 뒤 초대 코드를 연결하면 교사 승인 요청이 등록됩니다.');
    } else authSay(error.message, {error: true});
  }
  finally { submit.disabled = false; }
});

$('reset-password').addEventListener('click', async () => {
  const email = loginForm.elements.email.value.trim();
  if (!email) { authSay('먼저 가입한 이메일을 입력해 주세요.', {error: true, fields: [loginForm.elements.email]}); loginForm.elements.email.focus(); return; }
  authSay('비밀번호 재설정 안내를 요청하고 있습니다.');
  try { const result = await request('password-reset', {email}); authSay(result.message); }
  catch (error) { authSay(error.message, {error: true}); }
});

$('logout').addEventListener('click', async () => {
  try {
    await request('logout', {});
    setInbox(null);
    setHome(null);
    state.kid = 'all'; state.filter = 'all'; state.pick = {}; state.inboxError = false;
    for (const key of Object.keys(slStore)) delete slStore[key];
    if (panel.open) panel.close();
    if (kidSheet.open) kidSheet.close();
    hush();
    coverMark(false);
    setCoverShown(false);
    resetBook();
    goTo(0, {instant: true});
    document.body.classList.remove('gp-in-portal');
    portal.hidden = true; authPanel.hidden = false; loginForm.reset(); showMode('login');
  } catch (error) { say('로그아웃 요청이 완료되지 않았습니다. 연결을 확인한 뒤 다시 시도해 주세요.', {error: true}); }
});

$('gp-go-home').addEventListener('click', () => goTo(0, {focus: true}));

acceptForm.addEventListener('submit', async event => {
  event.preventDefault();
  if (!acceptForm.reportValidity()) return;
  const submit = acceptForm.querySelector('[type="submit"]');
  submit.disabled = true;
  try {
    const result = await request('accept-invite', {invite_code:acceptForm.elements.invite_code.value.trim()});
    acceptForm.reset();
    await loadPortal();
    say(result.message);
  } catch (error) { say(error.message, {error: true}); }
  finally { submit.disabled = false; }
});

loadPortal().catch(() => {});
