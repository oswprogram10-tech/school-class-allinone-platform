'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const authPanel = $('auth-panel'), portal = $('portal-content');
  const loginForm = $('login-form'), registerForm = $('register-form');
  const acceptForm = $('accept-invite-form');
  const status = $('auth-status'), portalStatus = $('portal-status');
  const messagesPanel = $('messages-panel'), noticesPanel = $('notices-panel');
  let mode = 'login';
  let savedInvite = '';
  let inbox = null;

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
    document.querySelectorAll('.tab[data-mode]').forEach(tab => {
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
      } else {
        if (!child.reports?.length && !child.wellbeing_summaries?.length) {
          card.append(node('p', '교사가 아직 공유한 주간 기록이 없습니다.', 'empty-state'));
        }
        for (const report of child.reports || []) {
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
        for (const summary of child.wellbeing_summaries || []) {
          const summaryCard = node('section', null, 'report-card');
          summaryCard.append(node('h4', '마음 지원 요약'),
            node('p', `${summary.period_start || ''} ~ ${summary.period_end || ''}`, 'report-date'),
            node('p', summary.summary, 'report-summary'),
            node('p', '선생님이 직접 작성한 요약입니다. 감정 체크인 원문과 메모는 포함되지 않습니다.', 'report-date'));
          card.append(summaryCard);
        }
      }
      root.append(card);
    }
  }

  async function loadHome() {
    const data = await request('home');
    renderHome(data);
  }

  function fmt(value) {
    if (!value) return '';
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString('ko-KR');
  }

  function linkHeading(link) {
    const heading = node('div', null, 'thread-heading');
    heading.append(node('h3', (link.student_name || '학생') + ' · ' + (link.class_name || '학급')),
      node('p', '담당 교사가 승인한 연결입니다. 연결이 해제되면 이 대화와 가정통신문은 즉시 보이지 않습니다.', 'thread-meta'));
    return heading;
  }

  function renderMessages() {
    messagesPanel.replaceChildren();
    if (!inbox?.links?.length) {
      messagesPanel.append(node('p', '교사가 승인한 자녀 연결이 있어야 메시지를 주고받을 수 있습니다.', 'empty-state'));
      return;
    }
    for (const link of inbox.links) {
      const card = node('article', null, 'thread-card');
      card.append(linkHeading(link));
      const thread = node('div', null, 'message-thread');
      if (!link.messages?.length) {
        thread.append(node('p', '아직 주고받은 메시지가 없습니다.', 'empty-state'));
      }
      for (const message of link.messages || []) {
        const row = node('div', null, 'message-row ' + (message.sender_role === 'teacher' ? 'from-teacher' : 'from-guardian'));
        row.append(node('strong', message.sender_role === 'teacher' ? '담당 교사' : '보호자(나)'),
          node('p', message.body || '', 'message-body'),
          node('p', fmt(message.created_at), 'message-time'));
        for (const translation of Object.values(message.translations || {})) {
          const translated = node('div', null, 'message-translation');
          translated.append(node('strong', '번역(' + translation.language + ')'), node('p', translation.text || ''));
          row.append(translated);
        }
        thread.append(row);
      }
      card.append(thread);
      const hasUnread = (link.messages || []).some(message =>
        message.sender_role === 'teacher' && !message.guardian_read_at);
      if (hasUnread) {
        const read = node('button', '이 대화를 읽음으로 표시', 'secondary');
        read.type = 'button';
        read.setAttribute('data-read-link', link.id);
        read.addEventListener('click', async () => {
          read.disabled = true;
          try {
            await request('inbox-read', {link_id: link.id});
            portalStatus.textContent = '이 대화의 새 메시지만 읽음으로 표시했습니다.';
            await loadInbox();
          } catch (error) { portalStatus.textContent = error.message; }
          finally { read.disabled = false; }
        });
        card.append(read);
      }
      const form = node('form', null, 'reply-form');
      const label = node('label', '메시지');
      const textarea = node('textarea', null, '');
      textarea.maxLength = 2000;
      textarea.placeholder = '담당 교사에게 보낼 내용을 2000자 이내로 적어 주세요.';
      label.append(textarea);
      const submit = node('button', '메시지 보내기', 'secondary');
      submit.type = 'submit';
      form.append(label, submit);
      form.addEventListener('submit', async event => {
        event.preventDefault();
        if (!textarea.value.trim()) { portalStatus.textContent = '보낼 메시지를 입력해 주세요.'; textarea.focus(); return; }
        submit.disabled = true;
        try {
          await request('message-reply', {link_id: link.id, body: textarea.value.trim()});
          textarea.value = '';
          portalStatus.textContent = '메시지를 보냈습니다.';
          await loadInbox();
        } catch (error) { portalStatus.textContent = error.message; }
        finally { submit.disabled = false; }
      });
      card.append(form);
      messagesPanel.append(card);
    }
  }

  function renderNotices() {
    noticesPanel.replaceChildren();
    if (!inbox?.links?.length) {
      noticesPanel.append(node('p', '교사가 승인한 자녀 연결이 있어야 가정통신문을 볼 수 있습니다.', 'empty-state'));
      return;
    }
    for (const link of inbox.links) {
      const card = node('article', null, 'thread-card');
      card.append(linkHeading(link));
      if (!link.notices?.length) {
        card.append(node('p', '아직 받은 가정통신문이 없습니다.', 'empty-state'));
        noticesPanel.append(card);
        continue;
      }
      for (const notice of link.notices) {
        const box = node('section', null, 'notice-card');
        box.append(node('h4', (notice.kind === 'consent' ? '동의 요청 · ' : '안내 · ') + notice.version + '차'),
          node('h5', notice.title || '가정통신문'), node('p', notice.content || '', 'notice-content'),
          node('p', notice.read_at ? '읽음 ' + fmt(notice.read_at) : '아직 읽지 않음', 'thread-meta'));
        if (!notice.read_at) {
          const read = node('button', '이 가정통신문 읽음 확인', 'secondary');
          read.type = 'button';
          read.setAttribute('data-read-notice', notice.id);
          read.addEventListener('click', async () => {
            read.disabled = true;
            try {
              await request('notice-read', {link_id: link.id, notice_id: notice.id,
                version: notice.version});
              portalStatus.textContent = '이 가정통신문만 읽음으로 기록했습니다. 읽음은 동의와 별개입니다.';
              await loadInbox();
            } catch (error) {
              if (error.code === 'NOTICE_VERSION_CHANGED') {
                portalStatus.textContent = '가정통신문이 수정되었거나 발행 취소되었습니다. 새 내용을 확인한 뒤 다시 읽어 주세요.';
                await loadInbox();
              } else portalStatus.textContent = error.message;
            }
            finally { read.disabled = false; }
          });
          box.append(read);
        }
        if (notice.reply) {
          box.append(node('p', '내 회신: ' + notice.reply.choice_label + (notice.reply.updated_at ? ' · ' + fmt(notice.reply.updated_at) : ''), 'notice-reply-state'));
          if (notice.reply.message) box.append(node('p', notice.reply.message, 'notice-reply-message'));
        } else {
          box.append(node('p', notice.kind === 'consent' ? '확인·동의·미동의 중 하나를 직접 선택해 주세요. 읽음만으로는 동의가 되지 않습니다.' : '확인을 선택하면 회신으로 기록됩니다. 읽음만으로는 회신이 되지 않습니다.', 'thread-meta'));
        }
        const messageLabel = node('label', '회신에 덧붙일 내용 (선택)');
        const messageInput = node('textarea', null, '');
        messageInput.maxLength = 500;
        messageInput.placeholder = '500자 이내로 의견을 남길 수 있습니다.';
        messageLabel.append(messageInput);
        box.append(messageLabel);
        const choices = node('div', null, 'notice-choices');
        for (const choice of notice.choices || []) {
          const action = node('button', choice.label, choice.value === 'disagree' ? 'secondary danger' : 'secondary');
          action.type = 'button';
          action.addEventListener('click', async () => {
            action.disabled = true;
            try {
              await request('notice-reply', {link_id: link.id, notice_id: notice.id,
                version: notice.version, choice: choice.value, message: messageInput.value.trim()});
              portalStatus.textContent = '회신을 저장했습니다. 앱 회신은 학교의 공식 동의나 법적 전자서명을 대체하지 않습니다.';
              await loadInbox();
            } catch (error) {
              if (error.code === 'NOTICE_VERSION_CHANGED') {
                portalStatus.textContent = '가정통신문이 수정되었거나 발행 취소되었습니다. 새 내용을 확인한 뒤 다시 회신해 주세요.';
                await loadInbox();
              } else portalStatus.textContent = error.message;
            }
            finally { action.disabled = false; }
          });
          choices.append(action);
        }
        box.append(choices, node('p', notice.notice || '앱 회신은 학교의 공식 출처를 대체하지 않습니다.', 'notice-disclaimer'));
        card.append(box);
      }
      noticesPanel.append(card);
    }
  }

  function renderInbox() {
    renderMessages();
    renderNotices();
  }

  async function loadInbox() {
    inbox = await request('inbox');
    renderInbox();
  }

  async function loadPortal() {
    await loadHome();
    try { await loadInbox(); }
    catch (error) {
      portalStatus.textContent = '메시지와 가정통신문을 불러오지 못했습니다. 잠시 뒤 다시 시도해 주세요.';
    }
  }

  function showPortalTab(next) {
    document.querySelectorAll('[data-guardian-tab]').forEach(tab => {
      const active = tab.dataset.guardianTab === next;
      tab.classList.toggle('is-active', active);
      tab.setAttribute('aria-selected', String(active));
    });
    $('records-panel').hidden = next !== 'records';
    messagesPanel.hidden = next !== 'messages';
    noticesPanel.hidden = next !== 'notices';
  }

  document.querySelectorAll('.tab[data-mode]').forEach(tab => tab.addEventListener('click', () => showMode(tab.dataset.mode)));
  document.querySelectorAll('[data-guardian-tab]').forEach(tab => {
    tab.addEventListener('click', () => showPortalTab(tab.dataset.guardianTab));
  });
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
      await loadPortal();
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
      inbox = null;
      messagesPanel.replaceChildren();
      noticesPanel.replaceChildren();
      portalStatus.textContent = '';
      showPortalTab('records');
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
      await loadPortal();
    } catch (error) { status.textContent = error.message; }
    finally { submit.disabled = false; }
  });

  loadPortal().catch(() => {});
})();
