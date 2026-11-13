'use strict';
(() => {
  const mount = document.getElementById('cloud-signup-ui');
  if (!mount) return;
  mount.innerHTML = [
    '<section class="card"><h2>학교 코드로 가입 신청</h2>',
    '<p>학교에서 받은 초대 코드를 확인한 뒤 신청하세요. 승인 전에는 계정이나 비밀번호를 만들지 않습니다.</p>',
    '<form id="school-code-preview-form">',
    '<label>학교 초대 코드<input name="invite_code" required maxlength="200" autocomplete="off"></label>',
    '<button type="submit">학교 확인</button></form>',
    '<p id="school-code-preview-result" role="status" aria-live="polite"></p>',
    '<form id="school-application-form" hidden><p id="school-application-school"></p>',
    '<label>교사 이름<input name="name" required maxlength="50" autocomplete="name"></label>',
    '<label>교사 이메일<input name="email" type="email" required maxlength="254" autocomplete="email"></label>',
    '<button type="submit">가입 승인 요청</button></form>',
    '<section id="school-application-receipt" hidden aria-live="polite"><h3>신청이 접수되었습니다</h3>',
    '<p>신청 번호와 확인 키를 안전한 곳에 보관하세요. 확인 키는 이 화면에서만 한 번 표시됩니다.</p>',
    '<p>신청 번호: <code id="school-application-request-id"></code></p>',
    '<p>확인 키: <code id="school-application-key"></code></p>',
    '<button id="school-application-copy" type="button">신청 정보 복사</button></section></section>',
    '<section class="card"><h2>가입 신청 확인</h2><form id="school-application-status-form">',
    '<label>신청 번호<input name="request_id" required maxlength="64" autocomplete="off"></label>',
    '<label>신청자 확인 키<input name="applicant_key" type="password" required minlength="32" maxlength="128" autocomplete="off"></label>',
    '<button type="submit">상태 확인</button></form>',
    '<p id="school-application-status" role="status" aria-live="polite"></p>',
    '<button id="school-application-withdraw" type="button" hidden>신청 취소</button>',
    '<form id="school-registration-completion-form" hidden><h3>승인 완료 · 계정 만들기</h3>',
    '<label>승인된 이메일<input name="email" type="email" required maxlength="254" autocomplete="email"></label>',
    '<label>새 비밀번호 (12자 이상)<input name="password" type="password" required minlength="12" maxlength="200" autocomplete="new-password"></label>',
    '<button type="submit">가입 완료</button></form></section>'
  ].join('');

  let inviteCode = '';
  let currentRequest = null;
  let applicationStatus = null;
  const byId = (id) => document.getElementById(id);
  const message = (id, value) => { byId(id).textContent = String(value || ''); };

  async function post(path, payload) {
    const response = await fetch(path, {
      method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload)
    });
    let data = {};
    try { data = await response.json(); } catch (_) { /* handled as a generic failure below */ }
    if (!response.ok) throw new Error(data.error || '요청을 완료하지 못했습니다. 잠시 후 다시 시도해 주세요.');
    return data;
  }

  byId('school-code-preview-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const code = new FormData(event.currentTarget).get('invite_code').trim();
    byId('school-application-form').hidden = true;
    inviteCode = '';
    try {
      const result = await post('/api/essay/signup-school-preview', { invite_code: code });
      if (!result.can_signup) throw new Error('학교 코드가 만료되었거나 현재 신규 가입을 받을 수 없습니다. 학교 담당자에게 확인해 주세요.');
      inviteCode = code;
      message('school-code-preview-result', result.school_name + ' · ' + result.region);
      message('school-application-school', '신청 학교: ' + result.school_name + ' (' + result.region + ')');
      byId('school-application-form').hidden = false;
    } catch (error) {
      message('school-code-preview-result', error.message);
    }
  });

  byId('school-application-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = Object.fromEntries(new FormData(form));
    try {
      const result = await post('/api/essay/join-requests', {
        invite_code: inviteCode, name: fields.name.trim(), email: fields.email.trim()
      });
      currentRequest = { request_id: result.request_id, applicant_key: result.applicant_key };
      message('school-application-request-id', result.request_id);
      message('school-application-key', result.applicant_key);
      byId('school-application-receipt').hidden = false;
      form.reset();
      inviteCode = '';
    } catch (error) {
      message('school-code-preview-result', error.message);
    }
  });

  byId('school-application-copy').addEventListener('click', async () => {
    if (!currentRequest || !navigator.clipboard) return;
    try {
      await navigator.clipboard.writeText('신청 번호: ' + currentRequest.request_id + '\n확인 키: ' + currentRequest.applicant_key);
      message('school-application-status', '신청 정보를 복사했습니다. 안전하게 보관해 주세요.');
    } catch (_) {
      message('school-application-status', '자동 복사를 할 수 없습니다. 화면의 신청 번호와 확인 키를 직접 보관해 주세요.');
    }
  });

  byId('school-application-status-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const fields = Object.fromEntries(new FormData(event.currentTarget));
    const credentials = { request_id: fields.request_id.trim(), applicant_key: fields.applicant_key.trim() };
    try {
      const result = await post('/api/essay/join-requests/status', credentials);
      currentRequest = credentials;
      applicationStatus = result;
      const labels = {
        pending: '학교 관리자 검토 대기 중', approved: '승인 완료 · 비밀번호를 설정해 가입을 완료할 수 있습니다',
        completing: '가입 처리 중', completed: '가입 완료 · 로그인할 수 있습니다', rejected: '신청 반려',
        withdrawn: '신청 취소됨', expired: '신청 또는 승인이 만료됨', revoked: '승인이 취소됨'
      };
      message('school-application-status', (result.school_name || '학교') + ' · ' +
        (labels[result.status] || '상태 확인 필요') + (result.public_reason ? ' · ' + result.public_reason : ''));
      byId('school-application-withdraw').hidden = !['pending', 'approved'].includes(result.status);
      byId('school-registration-completion-form').hidden = result.status !== 'approved';
      if (result.status === 'approved') byId('school-registration-completion-form').elements.email.value = '';
    } catch (error) {
      currentRequest = null;
      applicationStatus = null;
      byId('school-application-withdraw').hidden = true;
      byId('school-registration-completion-form').hidden = true;
      message('school-application-status', error.message);
    }
  });

  byId('school-application-withdraw').addEventListener('click', async () => {
    if (!currentRequest || !await appConfirm('이 가입 신청을 취소할까요?', { okLabel: '신청 취소', danger: true })) return;
    try {
      await post('/api/essay/join-requests/withdraw', currentRequest);
      applicationStatus = { ...applicationStatus, status: 'withdrawn' };
      byId('school-application-withdraw').hidden = true;
      byId('school-registration-completion-form').hidden = true;
      message('school-application-status', '가입 신청을 취소했습니다.');
    } catch (error) {
      message('school-application-status', error.message);
    }
  });

  byId('school-registration-completion-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!currentRequest || !applicationStatus || applicationStatus.status !== 'approved') return;
    const form = event.currentTarget;
    const fields = Object.fromEntries(new FormData(form));
    const email = fields.email.trim();
    try {
      const registration = await post('/api/essay/register', {
        request_id: currentRequest.request_id,
        applicant_key: currentRequest.applicant_key,
        approval_revision: applicationStatus.approval_revision,
        email: email,
        password: fields.password
      });
      currentRequest = null;
      applicationStatus = { ...applicationStatus, status: 'completed' };
      form.reset();
      window.dispatchEvent(new CustomEvent('thinkgrow:teacher-registration-complete', {
        detail: { credentials: { login: email, password: fields.password }, registration }
      }));
    } catch (error) {
      message('school-application-status', error.message);
    }
  });

  // The home page's "학교 가입 신청" links here with #signup: open the folded signup box
  // and bring it into view once the login screen is shown.
  function openFromLink() {
    if (typeof location === 'undefined' || location.hash !== '#signup') return;
    const box = mount.closest && mount.closest('details');
    if (box) box.open = true;
    try { history.replaceState(null, '', location.pathname + location.search); } catch {}
    let tries = 0;
    const reveal = () => {
      if (mount.offsetParent) { (box || mount).scrollIntoView({ block: 'start' }); return; }
      if (++tries < 100) setTimeout(reveal, 100);
    };
    reveal();
  }
  openFromLink();
  if (typeof window.addEventListener === 'function') window.addEventListener('hashchange', openFromLink);
})();
