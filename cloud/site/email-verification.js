'use strict';
(() => {
  const form = document.getElementById('email-verification-form');
  const emailInput = document.getElementById('verification-email');
  const passwordInput = document.getElementById('verification-password');
  const send = document.getElementById('verification-send');
  const check = document.getElementById('verification-check');
  const status = document.getElementById('verification-status');
  let busy = false, lastSentEmail = '', nextSendAt = 0;
  // 보호자 포털에서 온 경우(?from=guardian): 보호자에게 맞는 안내와 보호자 포털로 돌아가는 링크. 교사·학생 화면은 그대로.
  const guardian = typeof URLSearchParams === 'function' && new URLSearchParams(location.search || '').get('from') === 'guardian';
  if (guardian) {
    const lead = document.getElementById('verification-lead');
    const note = document.getElementById('verification-note');
    const back = document.getElementById('verification-back');
    if (lead) lead.textContent = '보호자 포털에 가입할 때 쓴 이메일과 비밀번호를 입력하면 인증 메일을 다시 보내거나 인증 상태를 확인할 수 있습니다.';
    if (note) note.textContent = '이메일 인증을 마친 뒤 담임선생님이 자녀 연결을 승인하면 보호자 포털에서 자녀의 소식을 볼 수 있습니다.';
    if (back) { back.href = '/guardian.html'; back.textContent = '보호자 포털로 돌아가기'; }
    document.title = '생각쑥쑥 · 보호자 이메일 인증';
  }

  async function request(url, payload) {
    const response = await fetch(url, {
      method: payload ? 'POST' : 'GET',
      headers: payload ? { 'Content-Type': 'application/json', 'X-Firebase-Locale': 'ko' } : {},
      ...(payload ? { body: JSON.stringify(payload) } : {}),
      credentials: 'omit', cache: 'no-store', redirect: 'error'
    });
    const result = await response.json();
    if (!response.ok) {
      const code = String(result.error?.message || '').split(' : ')[0];
      if (['INVALID_LOGIN_CREDENTIALS', 'EMAIL_NOT_FOUND', 'INVALID_PASSWORD', 'USER_DISABLED'].includes(code)) {
        throw new Error('이메일 또는 비밀번호를 확인해 주세요.');
      }
      if (['TOO_MANY_ATTEMPTS_TRY_LATER', 'TOO_MANY_REQUESTS', 'QUOTA_EXCEEDED'].includes(code)) {
        throw new Error('요청이 많습니다. 잠시 후 다시 시도해 주세요.');
      }
      throw new Error('이메일 인증 서비스를 이용할 수 없습니다. 잠시 후 다시 시도해 주세요.');
    }
    return result;
  }

  async function verify(sendEmail) {
    if (busy || !form.reportValidity()) return;
    const email = emailInput.value.trim();
    if (sendEmail && lastSentEmail === email.toLowerCase() && Date.now() < nextSendAt) {
      status.textContent = '방금 인증 메일을 보냈습니다. 받은편지함·스팸함을 확인하고 재전송은 1분 후에 시도해 주세요.';
      passwordInput.value = '';
      return;
    }
    busy = true;
    send.disabled = check.disabled = true;
    status.textContent = '본인 계정을 확인하고 있습니다…';
    try {
      if (location.protocol !== 'https:' && !['localhost', '127.0.0.1', '[::1]'].includes(location.hostname)) {
        throw new Error('보안 연결(HTTPS)에서 이메일 인증을 진행해 주세요.');
      }
      const config = await request('/__/firebase/init.json');
      // This page uses only its own Hosting project's public Firebase settings.
      if (config.projectId !== 'schoolclassscorecheck' || !config.apiKey || typeof config.apiKey !== 'string') {
        throw new Error('이 사이트의 인증 설정을 확인할 수 없습니다. 운영자에게 문의해 주세요.');
      }
      const endpoint = 'https://identitytoolkit.googleapis.com/v1/accounts:';
      const call = (action, payload) => request(endpoint + action + '?key=' + encodeURIComponent(config.apiKey), payload);
      const account = await call('signInWithPassword', { email, password: passwordInput.value, returnSecureToken: true });
      passwordInput.value = '';
      if (!account.idToken || !account.localId || typeof account.email !== 'string' || account.email.toLowerCase() !== email.toLowerCase()) {
        throw new Error('본인 계정을 확인하지 못했습니다. 다시 로그인해 주세요.');
      }
      const lookup = await call('lookup', { idToken: account.idToken });
      const user = lookup.users?.length === 1 ? lookup.users[0] : null;
      if (!user || user.localId !== account.localId || user.email?.toLowerCase() !== email.toLowerCase() || user.disabled) {
        throw new Error('본인 계정을 확인하지 못했습니다. 다시 로그인해 주세요.');
      }
      if (user.emailVerified === true) {
        status.textContent = guardian
          ? '이메일 인증이 완료된 계정입니다. 보호자 포털로 돌아가 로그인해 주세요.'
          : '이메일 인증이 완료된 계정입니다. 가입 승인 또는 관리자 등록 절차를 이어서 진행해 주세요.';
      } else if (!sendEmail) {
        status.textContent = '이메일 인증이 아직 완료되지 않았습니다. 받은 메일의 인증 링크를 누르거나 인증 메일 보내기를 선택해 주세요.';
      } else {
        await call('sendOobCode', { requestType: 'VERIFY_EMAIL', idToken: account.idToken });
        lastSentEmail = email.toLowerCase();
        nextSendAt = Date.now() + 60_000;
        status.textContent = account.email + ' 주소로 인증 메일을 보냈습니다. 받은편지함·스팸함에서 인증 링크를 누른 뒤 인증 상태 확인을 선택해 주세요.';
      }
    } catch (error) {
      status.textContent = error instanceof TypeError || error instanceof SyntaxError
        ? '인증 서비스에 연결하지 못했습니다. 연결을 확인하고 다시 시도해 주세요.'
        : error.message || '이메일 인증을 완료하지 못했습니다.';
    } finally {
      passwordInput.value = '';
      busy = false;
      send.disabled = check.disabled = false;
    }
  }
  form.addEventListener('submit', event => { event.preventDefault(); void verify(true); });
  check.addEventListener('click', () => { void verify(false); });
})();
