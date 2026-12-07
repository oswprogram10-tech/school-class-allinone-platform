(() => {
  const $ = (id) => document.getElementById(id);
  const notice = $('notice');
  const pushState = $('push-state');
  const emailState = $('email-state');
  const pushButton = $('push-toggle');
  const requestButton = $('request-code');
  const consent = $('email-consent');
  let current = null;
  let localPushSubscription = null;
  const accountButton = $('use-account-email');
  const accountHelp = $('account-email-help');
  let changingEmail = false;

  async function api(path, payload) {
    const response = await fetch(path, {
      method: payload === undefined ? 'GET' : 'POST',
      credentials: 'same-origin',
      cache: 'no-store',
      headers: payload === undefined ? {} : { 'Content-Type': 'application/json' },
      body: payload === undefined ? undefined : JSON.stringify(payload),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || '요청을 처리하지 못했습니다.');
    return data;
  }

  function showNotice(message, error = false) {
    notice.textContent = message;
    notice.classList.toggle('is-error', error);
  }

  function pushSupported() {
    return 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
  }

  function syncAccountEmail() {
    const show = !!current && current.role === 'teacher' && !!current.email_available
      && (!current.email_verified || changingEmail);
    accountButton.hidden = !show;
    accountHelp.hidden = !show;
    accountButton.disabled = !show || !consent.checked;
  }

  function render(data, localSubscription = localPushSubscription) {
    current = data;
    changingEmail = false;
    localPushSubscription = localSubscription;
    notice.textContent = `${data.role === 'teacher' ? '교사' : data.role === 'student' ? '학생' : '보호자'} 계정의 알림 설정입니다.`;
    // 보호자는 사이트 첫 화면이 아니라 보호자 포털(내 정보)로 돌아간다
    if (data.role === 'guardian' && typeof document.querySelectorAll === 'function') {
      for (const link of document.querySelectorAll('.back-link, .topbar .brand')) link.href = '/guardian.html#me';
      const back = document.querySelector('.back-link');
      if (back) back.textContent = '보호자 포털로';
    }
    if (data.push_available && pushSupported()) {
      pushState.textContent = localSubscription ? '이 기기에서 푸시 알림을 받고 있습니다.'
        : data.push_subscription_count ? `다른 기기 ${data.push_subscription_count}대에서 받고 있습니다.` : '이 기기에서 푸시 알림을 받을 수 있습니다.';
      pushButton.textContent = localSubscription ? '이 기기의 푸시 끄기' : '이 기기에서 푸시 켜기';
      pushButton.disabled = false;
    } else if (!pushSupported()) {
      pushState.textContent = '이 브라우저는 푸시 알림을 지원하지 않습니다.';
      pushButton.disabled = true;
    } else {
      pushState.textContent = '푸시 발송 설정이 아직 준비되지 않았습니다.';
      pushButton.disabled = true;
    }
    consent.checked = data.email_consent && data.email_digest_enabled;
    $('email').value = '';
    $('email').placeholder = data.email_verified ? `인증 완료 · ${data.email_masked}` : 'name@example.com';
    $('email').disabled = !data.email_available || (data.email_verified && !changingEmail);
    $('change-email').hidden = !(data.email_verified && !changingEmail && data.email_available);
    requestButton.disabled = !data.email_available || !consent.checked
      || (data.email_verified && !changingEmail) || !$('email').value.trim();
    emailState.textContent = !data.email_available
      ? '이메일 인증 및 발송 설정 전입니다. 현재 이메일은 전송되지 않습니다.'
      : data.email_verified && data.email_consent && data.email_digest_enabled
        ? `${data.email_masked} 주소로 ${data.email_batch_time} 묶음 이메일을 받습니다.`
        : data.email_verified ? '이메일 수신이 꺼져 있습니다.' : '수신에 동의한 뒤 이메일 주소를 인증해 주세요.';
    $('email-disable').hidden = !(data.email_consent || data.email_verified);
    $('code-row').hidden = true;
    syncAccountEmail();
  }

  async function reload() {
    try {
      const data = await api('/api/essay/notifications/settings');
      let subscription = null;
      if (pushSupported()) {
        const registration = await navigator.serviceWorker.getRegistration('/');
        subscription = registration ? await registration.pushManager.getSubscription() : null;
      }
      render(data, subscription);
    } catch (error) {
      showNotice(`${error.message} 교사·학생·보호자 계정으로 먼저 로그인해 주세요.`, true);
      pushButton.disabled = true;
      requestButton.disabled = true;
      $('email-consent').disabled = true;
    }
  }

  function base64UrlBytes(value) {
    const padded = value.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - value.length % 4) % 4);
    return Uint8Array.from(atob(padded), (character) => character.charCodeAt(0));
  }

  pushButton.addEventListener('click', async () => {
    pushButton.disabled = true;
    try {
      if (localPushSubscription) {
        const registration = await navigator.serviceWorker.getRegistration('/');
        const subscription = registration && await registration.pushManager.getSubscription();
        if (subscription) {
          await api('/api/essay/notifications/push-unsubscribe', { endpoint: subscription.endpoint });
          await subscription.unsubscribe();
        }
        showNotice('이 기기의 푸시 알림을 껐습니다.');
      } else {
        const permission = await Notification.requestPermission();
        if (permission !== 'granted') throw new Error('브라우저 알림 권한을 허용한 뒤 다시 시도해 주세요.');
        const registration = await navigator.serviceWorker.register('/push-sw.js', { scope: '/' });
        const subscription = await registration.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: base64UrlBytes(current.push_public_key),
        });
        await api('/api/essay/notifications/push-subscribe', { subscription: subscription.toJSON() });
        showNotice('이 기기에서 푸시 알림을 받도록 설정했습니다.');
      }
      await reload();
    } catch (error) {
      showNotice(error.message, true);
      pushButton.disabled = false;
    }
  });

  consent.addEventListener('change', async () => {
    if (!current) return;
    requestButton.disabled = !current.email_available || !consent.checked
      || (current.email_verified && !changingEmail) || !$('email').value.trim();
    syncAccountEmail();
    if (current.email_verified) {
      try {
        render(await api('/api/essay/notifications/preferences', {
          email_consent: consent.checked,
          email_digest_enabled: consent.checked,
        }));
        showNotice(consent.checked ? '이메일 요약을 켰습니다.' : '이메일 수신 동의를 철회했습니다.');
      } catch (error) {
        showNotice(error.message, true);
        await reload();
      }
    }
  });

  requestButton.addEventListener('click', async () => {
    requestButton.disabled = true;
    try {
      const result = await api('/api/essay/notifications/email-request', {
        email: $('email').value,
        email_consent: consent.checked,
        email_digest_enabled: consent.checked,
      });
      $('verify-code').disabled = false;
      $('code-row').hidden = false;
      $('code').focus();
      showNotice(result.message || '인증 이메일을 보냈습니다.');
    } catch (error) {
      showNotice(error.message, true);
      requestButton.disabled = false;
    }
  });

  accountButton.addEventListener('click', async () => {
    accountButton.disabled = true;
    try {
      render(await api('/api/essay/notifications/email-use-account', {
        email_consent: true,
        email_digest_enabled: true,
      }));
      showNotice('로그인 주소로 요약 이메일을 받습니다.');
    } catch (error) {
      showNotice(error.message, true);
      syncAccountEmail();
    }
  });

  $('change-email').addEventListener('click', () => {
    changingEmail = true;
    $('email').value = '';
    $('email').placeholder = 'name@example.com';
    $('email').disabled = false;
    $('email').focus();
    $('change-email').hidden = true;
    requestButton.disabled = !current?.email_available || !consent.checked || !$('email').value.trim();
    syncAccountEmail();
    emailState.textContent = '새 이메일 주소를 입력하고 인증번호를 받아 주세요. 인증 완료 전까지 기존 주소가 유지됩니다.';
  });

  $('email').addEventListener('input', () => {
    requestButton.disabled = !current?.email_available || !consent.checked
      || (current.email_verified && !changingEmail) || !$('email').value.trim();
  });

  $('verify-code').addEventListener('click', async () => {
    $('verify-code').disabled = true;
    try {
      render(await api('/api/essay/notifications/email-verify', { code: $('code').value }));
      showNotice('이메일 주소 인증과 하루 1회 이메일 요약 설정을 완료했습니다.');
    } catch (error) {
      showNotice(error.message, true);
      $('verify-code').disabled = false;
    }
  });

  $('email-disable').addEventListener('click', async () => {
    try {
      render(await api('/api/essay/notifications/preferences', { email_consent: false, email_digest_enabled: false }));
      showNotice('이메일 수신 동의를 철회했습니다.');
    } catch (error) {
      showNotice(error.message, true);
    }
  });

  reload();
})();
