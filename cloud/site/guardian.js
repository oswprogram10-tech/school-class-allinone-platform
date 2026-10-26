'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const authPanel = $('auth-panel'), portal = $('portal-content');
  const loginForm = $('login-form'), registerForm = $('register-form');
  const acceptForm = $('accept-invite-form');
  const status = $('auth-status');
  let mode = 'login';
  let savedInvite = '';

  async function request(path, payload) {
    const response = await fetch('/api/essay/guardian/' + path, {
      method: payload ? 'POST' : 'GET',
      headers: payload ? {'Content-Type':'application/json'} : {},
      ...(payload ? {body:JSON.stringify(payload)} : {}),
      credentials:'same-origin', cache:'no-store', redirect:'error'
    });
    const result = await response.json();
    if (!response.ok) {
      const error = new Error(result.error || '요청을 처리하지 못했습니다.');
      error.code = result.code;
      throw error;
    }
    return result;
  }

  function showMode(next) {
    mode = next;
    loginForm.hidden = next !== 'login';
    registerForm.hidden = next !== 'register';
    $('auth-title').textContent = next === 'login' ? '로그인' : '초대 코드로 가입';
    $('auth-description').textContent = next === 'login'
      ? '등록한 이메일과 비밀번호로 로그인합니다.'
      : '교사가 발급한 자녀 연결 초대 코드가 필요합니다.';
    document.querySelectorAll('.tab').forEach(tab => {
      const active = tab.dataset.mode === next;
      tab.classList.toggle('is-active', active);
      tab.setAttribute('aria-selected', String(active));
    });
    status.textContent = '';
  }

  function node(tag, text, className) {
    const item = document.createElement(tag);
    if (text) item.textContent = text;
    if (className) item.className = className;
    return item;
  }

  function renderHome(data) {
    authPanel.hidden = true;
    portal.hidden = false;
    $('guardian-email').textContent = data.guardian?.email || '';
    const root = $('children-list');
    root.replaceChildren();
    if (!data.links?.length) {
      root.append(node('p', '아직 자녀 연결 요청이 없습니다. 담당 교사에게 연결 초대를 요청해 주세요.', 'empty-state'));
      return;
    }
    for (const child of data.links) {
      const card = node('article', null, 'child-card');
      const heading = node('div', null, 'child-heading');
      const title = node('div');
      title.append(node('h3', child.student_name || '학생'), node('p', child.class_name || '학급'));
      const badge = node('span', child.status === 'active' ? '교사 승인 완료' : '교사 승인 대기',
        'badge' + (child.status === 'active' ? ' active' : ''));
      heading.append(title, badge);
      card.append(heading);
      if (child.status !== 'active') {
        card.append(node('p', '담당 교사가 연결을 확인하고 있습니다. 승인되면 이곳에 공유된 주간 기록이 표시됩니다.', 'empty-state'));
      } else if (!child.reports?.length) {
        card.append(node('p', '교사가 아직 공유한 주간 기록이 없습니다.', 'empty-state'));
      } else {
        for (const report of child.reports) {
          const reportCard = node('section', null, 'report-card');
          reportCard.append(node('h4', '주간 배움 요약'),
            node('p', `${report.week_start || ''} ~ ${report.week_end || ''}`, 'report-date'),
            node('p', report.summary, 'report-summary'));
          if (report.records?.length) {
            const list = node('ul', null, 'record-list');
            for (const record of report.records) {
              const entry = node('li');
              entry.append(node('strong', record.title || '학습 기록'));
              if (record.subject) entry.append(node('span', record.subject + ' · '));
              entry.append(node('span', record.content || ''));
              list.append(entry);
            }
            reportCard.append(list);
          }
          card.append(reportCard);
        }
      }
      root.append(card);
    }
  }

  async function loadHome() {
    const data = await request('home');
    renderHome(data);
  }

  document.querySelectorAll('.tab').forEach(tab => tab.addEventListener('click', () => showMode(tab.dataset.mode)));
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
    status.textContent = '로그인 정보를 확인하고 있습니다.';
    try {
      await request('login', {email:loginForm.elements.email.value.trim(), password:loginForm.elements.password.value});
      loginForm.elements.password.value = '';
      if (savedInvite) acceptForm.elements.invite_code.value = savedInvite;
      await loadHome();
    } catch (error) {
      status.textContent = error.code === 'EMAIL_VERIFICATION_REQUIRED'
        ? '이메일 인증이 필요합니다. 인증 메일의 링크를 누른 뒤 다시 로그인해 주세요.'
        : error.message;
    } finally { submit.disabled = false; }
  });

  registerForm.addEventListener('submit', async event => {
    event.preventDefault();
    if (!registerForm.reportValidity()) return;
    const submit = registerForm.querySelector('[type="submit"]');
    submit.disabled = true;
    status.textContent = '보호자 계정을 만들고 있습니다.';
    try {
      const result = await request('register', {
        name:registerForm.elements.name.value.trim(), invite_code:registerForm.elements.invite_code.value.trim(),
        email:registerForm.elements.email.value.trim(), password:registerForm.elements.password.value
      });
      registerForm.elements.password.value = '';
      status.textContent = result.message + ' 인증 메일이 보이지 않으면 아래에서 다시 보내 주세요.';
      registerForm.reset();
      if (invite) registerForm.elements.invite_code.value = invite;
    } catch (error) {
      if (error.code === 'ACCOUNT_EXISTS') {
        savedInvite = registerForm.elements.invite_code.value.trim();
        showMode('login');
        status.textContent = '이 이메일로 이미 계정이 있습니다. 로그인한 뒤 초대 코드를 연결하면 교사 승인 요청이 등록됩니다.';
      } else status.textContent = error.message;
    }
    finally { submit.disabled = false; }
  });

  $('reset-password').addEventListener('click', async () => {
    const email = loginForm.elements.email.value.trim();
    if (!email) { status.textContent = '먼저 가입한 이메일을 입력해 주세요.'; loginForm.elements.email.focus(); return; }
    status.textContent = '비밀번호 재설정 안내를 요청하고 있습니다.';
    try { const result = await request('password-reset', {email}); status.textContent = result.message; }
    catch (error) { status.textContent = error.message; }
  });

  $('logout').addEventListener('click', async () => {
    try {
      await request('logout', {});
      portal.hidden = true; authPanel.hidden = false; loginForm.reset(); showMode('login');
    } catch (error) { status.textContent = '로그아웃 요청이 완료되지 않았습니다. 연결을 확인한 뒤 다시 시도해 주세요.'; }
  });

  acceptForm.addEventListener('submit', async event => {
    event.preventDefault();
    if (!acceptForm.reportValidity()) return;
    const submit = acceptForm.querySelector('[type="submit"]');
    submit.disabled = true;
    try {
      const result = await request('accept-invite', {invite_code:acceptForm.elements.invite_code.value.trim()});
      status.textContent = result.message;
      acceptForm.reset();
      await loadHome();
    } catch (error) { status.textContent = error.message; }
    finally { submit.disabled = false; }
  });

  request('home').then(renderHome).catch(() => {});
})();
