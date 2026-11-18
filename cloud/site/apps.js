'use strict';
// App entry screen. It reads only the current same-origin session and
// renders the explicit catalog in apps-catalog.js. It never stores tokens, never
// puts identity in the URL, and never treats this list as an authorization
// decision: each app must re-check access on its own server.
(() => {
  const STATUS_LABELS = {planned:'준비 중', available:'이용 가능', paused:'일시 중지'};
  const ROLE_LABELS = {teacher:'교사', student:'학생', school_admin:'학교 관리자',
                       guardian:'보호자'};
  const MAX_URL_LENGTH = 2048;

  function catalog() {
    const value = window.THINK_GROW_APP_CATALOG;
    return value && Array.isArray(value.apps) ? value : {version:0, apps:[]};
  }

  // Return a safe absolute HTTPS entry URL, or '' when the value must not be
  // used. No credentials, no non-HTTPS schemes, no control characters.
  function validateEntryUrl(value) {
    if (typeof value !== 'string') return '';
    const raw = value.trim();
    if (!raw || raw.length > MAX_URL_LENGTH) return '';
    if (/[\u0000-\u001f\u007f]/.test(raw)) return '';
    let parsed;
    try { parsed = new URL(raw); } catch (error) { return ''; }
    if (parsed.protocol !== 'https:') return '';
    if (!parsed.hostname || parsed.username || parsed.password) return '';
    return parsed.href;
  }

  // Fail closed: "available" requires a valid HTTPS entry URL. "paused" never
  // links, and an unknown status is treated as not ready.
  function effectiveStatus(app) {
    const status = app && app.status;
    if (status === 'paused') return 'paused';
    if (status !== 'available') return 'planned';
    return validateEntryUrl(app.entryUrl) ? 'available' : 'planned';
  }

  function eligibleApps(apps, role) {
    if (!Array.isArray(apps) || typeof role !== 'string' || !role) return [];
    return apps.filter(app => app && Array.isArray(app.eligibleRoles)
      && app.eligibleRoles.includes(role));
  }

  function roleLabel(role) {
    return ROLE_LABELS[role] || '사용자';
  }

  function statusLabel(app) {
    return STATUS_LABELS[effectiveStatus(app)] || STATUS_LABELS.planned;
  }

  function el(doc, tag, text, className) {
    const node = doc.createElement(tag);
    if (text !== undefined && text !== null) node.textContent = String(text);
    if (className) node.className = className;
    return node;
  }

  function appCard(doc, app, role) {
    const status = effectiveStatus(app);
    const card = el(doc, 'article', null, 'app-card');
    card.setAttribute('data-app-id', String(app.id || ''));
    card.setAttribute('data-app-status', status);

    const head = el(doc, 'div', null, 'app-card-head');
    const titleBox = el(doc, 'div');
    titleBox.append(el(doc, 'h3', app.name || '이름 없는 앱'));
    const badge = el(doc, 'span', STATUS_LABELS[status], 'app-status app-status-' + status);
    head.append(titleBox, badge);
    card.append(head);

    card.append(el(doc, 'p', app.summary || '', 'app-summary'));
    if (app.detail) card.append(el(doc, 'p', app.detail, 'app-detail'));

    const meta = el(doc, 'dl', null, 'app-meta');
    meta.append(el(doc, 'dt', '이용 대상'));
    meta.append(el(doc, 'dd', app.audience || '미정'));
    if (app.period) {
      meta.append(el(doc, 'dt', '이용 기간'));
      meta.append(el(doc, 'dd', app.period));
    }
    card.append(meta);

    if (app.eligibilityNote) {
      card.append(el(doc, 'p', app.eligibilityNote, 'app-note'));
    }

    const action = el(doc, 'div', null, 'app-action');
    if (status === 'available') {
      const url = validateEntryUrl(app.entryUrl);
      const link = el(doc, 'a', '앱 열기', 'app-open');
      link.setAttribute('href', url);
      link.setAttribute('target', '_blank');
      link.setAttribute('rel', 'noopener noreferrer');
      link.setAttribute('referrerpolicy', 'no-referrer');
      action.append(link);
      action.append(el(doc, 'p',
        '새 탭에서 열립니다. 앱 화면에서 ThinkGrow로 로그인하면 계정을 확인한 뒤 앱으로 돌아옵니다. 이용 권한은 각 앱에서 별도로 확인합니다.',
        'app-action-note'));
    } else if (status === 'paused') {
      const button = el(doc, 'button', '일시 중지', 'app-open app-open-disabled');
      button.setAttribute('type', 'button');
      button.disabled = true;
      action.append(button, el(doc, 'p',
        '이 앱은 현재 운영이 중지되었습니다. 다시 열리면 이 화면에 표시됩니다.', 'app-action-note'));
    } else {
      const button = el(doc, 'button', '준비 중', 'app-open app-open-disabled');
      button.setAttribute('type', 'button');
      button.disabled = true;
      action.append(button, el(doc, 'p',
        '앱 주소가 설정되지 않았습니다. 준비가 끝나면 이 화면에서 열 수 있습니다.', 'app-action-note'));
    }
    card.append(action);

    if (app.dataBoundary) card.append(el(doc, 'p', app.dataBoundary, 'app-boundary'));
    // role is accepted so callers pass the same context; the card itself makes
    // no access claim beyond the catalog's eligibility note.
    card.setAttribute('data-role', String(role || ''));
    return card;
  }

  function renderApps(doc, root, user, apps) {
    if (!root) return;
    root.replaceChildren();
    const role = user && user.role;
    const list = eligibleApps(apps, role);
    if (!list.length) {
      root.append(el(doc, 'p',
        '이 계정으로 지금 이용할 수 있는 앱이 없습니다.',
        'empty-state'));
      return;
    }
    for (const app of list) root.append(appCard(doc, app, role));
  }

  function renderSignedOut(doc, root) {
    if (!root) return;
    root.replaceChildren();
    const box = el(doc, 'div', null, 'empty-state');
    box.append(el(doc, 'p', '앱 목록을 보려면 생각쑥쑥에 로그인해 주세요.'));
    const links = el(doc, 'div', null, 'login-links');
    const teacher = el(doc, 'a', '교사 로그인', 'pill pill-solid');
    teacher.setAttribute('href', '/교사용_프로그램/essay.html');
    const student = el(doc, 'a', '학생 로그인', 'pill');
    student.setAttribute('href', '/학생용_프로그램/essay.html');
    const admin = el(doc, 'a', '학교 관리자 로그인', 'pill');
    admin.setAttribute('href', '/school-admin.html');
    links.append(teacher, student, admin);
    box.append(links);
    root.append(box);
  }

  function renderGuardian(doc, root, user) {
    if (!root) return;
    root.replaceChildren();
    const box = el(doc, 'div', null, 'empty-state');
    box.append(el(doc, 'p',
      '보호자 계정으로는 아직 이용할 수 있는 앱이 없습니다.'));
    if (user && user.name) box.append(el(doc, 'p', user.name + ' 님으로 로그인되어 있습니다.', 'muted'));
    root.append(box);
  }

  function renderUnavailable(doc, root, message) {
    if (!root) return;
    root.replaceChildren();
    const box = el(doc, 'div', null, 'empty-state');
    box.append(el(doc, 'p', message || '로그인 상태와 앱 목록을 확인하지 못했습니다. 잠시 후 다시 시도해 주세요.'));
    const retry = el(doc, 'button', '다시 확인', 'pill');
    retry.setAttribute('type', 'button');
    retry.addEventListener('click', () => { retry.disabled = true; init(); });
    box.append(retry);
    root.append(box);
  }

  async function request(path) {
    let response;
    try {
      response = await fetch(path, {
        method: 'GET',
        credentials: 'same-origin',
        cache: 'no-store',
        headers: {Accept: 'application/json'}
      });
    } catch (error) {
      return {state: 'unavailable'};
    }
    if (response.status === 401 || response.status === 403) return {state: 'signed_out'};
    if (!response.ok) return {state: 'unavailable'};
    try {
      const user = await response.json();
      if (!user || typeof user.role !== 'string') return {state: 'signed_out'};
      return {state: 'signed_in', user};
    } catch (error) {
      return {state: 'unavailable'};
    }
  }

  async function resolveSession() {
    const primary = await request('/api/essay/session');
    if (primary.state !== 'signed_out') return primary;
    // /api/essay/session does not resolve the guardian role; ask the guardian
    // endpoint so a signed-in guardian is not misreported as signed out.
    const guardian = await request('/api/essay/guardian/session');
    if (guardian.state === 'signed_in' && guardian.user.role === 'guardian') {
      return guardian;
    }
    // Keep a server/network failure as "unavailable". Only a 401/403 from the
    // guardian endpoint means the visitor is actually signed out.
    if (guardian.state === 'unavailable') return guardian;
    return {state: 'signed_out'};
  }

  function identityText(user) {
    const parts = [];
    if (user && user.name) parts.push(user.name);
    parts.push(roleLabel(user && user.role));
    if (user && user.school_name) parts.push(user.school_name);
    return parts.join(' · ');
  }

  // The header button goes back to the teacher screen unless the session is a student's.
  function setBackLink(doc, href, text) {
    const link = doc.getElementById('apps-back');
    if (!link) return;
    link.setAttribute('href', href);
    link.textContent = text;
  }

  async function init() {
    const doc = document;
    const list = doc.getElementById('apps-list');
    const status = doc.getElementById('apps-status');
    const identity = doc.getElementById('apps-identity');
    if (status) status.textContent = '로그인 상태와 앱 목록을 확인하는 중입니다.';
    if (identity) identity.textContent = '';
    const resolved = await resolveSession();
    if (resolved.state === 'signed_in') {
      const user = resolved.user;
      if (identity) identity.textContent = identityText(user);
      if (user.role === 'student') setBackLink(doc, '/학생용_프로그램/essay.html', '학생 화면으로 돌아가기');
      if (user.role === 'guardian') {
        if (status) status.textContent = '보호자 계정으로 로그인되어 있습니다.';
        renderGuardian(doc, list, user);
        return;
      }
      const data = catalog();
      if (!data.version) {
        if (status) status.textContent = '앱 목록을 불러오지 못했습니다.';
        renderUnavailable(doc, list, '앱 목록을 불러오지 못했습니다. 화면을 새로고침해 주세요.');
        return;
      }
      const apps = eligibleApps(data.apps, user.role);
      if (status) {
        status.textContent = apps.length
          ? apps.length + '개의 앱이 이 계정에 표시됩니다. 표시 여부는 안내용이며 실제 이용 권한은 각 앱에서 다시 확인합니다.'
          : '이 계정에 표시할 앱이 아직 없습니다.';
      }
      renderApps(doc, list, user, catalog().apps);
      return;
    }
    if (identity) identity.textContent = '';
    if (resolved.state === 'unavailable') {
      if (status) status.textContent = '로그인 상태를 확인하지 못했습니다.';
      renderUnavailable(doc, list);
      return;
    }
    if (status) status.textContent = '로그인이 필요합니다.';
    renderSignedOut(doc, list);
  }

  window.ThinkGrowApps = {
    catalog,
    validateEntryUrl,
    effectiveStatus,
    eligibleApps,
    roleLabel,
    statusLabel,
    renderApps,
    renderSignedOut,
    renderGuardian,
    renderUnavailable,
    init
  };

  if (typeof document === 'undefined' || !document.getElementById('apps-list')) return;
  init();
})();
