'use strict';
// A09 class-time help request widget. It only ever reads the signed-in
// student's own requests; the server enforces identity and class membership.
(function (global) {
  const API = '/api/essay/';
  const CONTEXT_LABELS = { assignment: '과제', inquiry: '탐구 활동', game: '게임' };
  const STATUS_LABELS = { requested: '도움 요청', acknowledged: '확인함', resolved: '지원 완료' };

  function el(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined && text !== null) node.textContent = text;
    if (className) node.className = className;
    return node;
  }

  function stamp(value) {
    return value ? new Date(value).toLocaleString('ko-KR') : '—';
  }

  async function api(path, body) {
    const options = body === undefined
      ? { cache: 'no-store' }
      : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    const response = await fetch(API + path, options);
    let value = {};
    try { value = await response.json(); } catch {}
    if (!response.ok) {
      const error = Error(value.error || '요청을 완료하지 못했습니다.');
      error.status = response.status;
      throw error;
    }
    return value;
  }

  function isActive(request) {
    return !!request && (request.status === 'requested' || request.status === 'acknowledged');
  }

  function statusText(request) {
    if (!request) return '아직 도움 요청을 보내지 않았습니다.';
    if (request.status === 'requested') {
      return '도움 요청을 보냈습니다 · ' + stamp(request.requested_at) + ' · 선생님 확인 전';
    }
    if (request.status === 'acknowledged') {
      return '선생님이 확인했습니다 · ' + stamp(request.acknowledged_at || request.updated_at) + ' · 곧 도와드릴게요.';
    }
    if (request.status === 'resolved') {
      return '지원 완료 · ' + stamp(request.resolved_at || request.updated_at) +
        (request.resolved_by ? ' · ' + request.resolved_by + ' 선생님' : '');
    }
    return '도움 요청 상태를 확인할 수 없습니다.';
  }

  function create(options) {
    const host = options.host;
    if (!host) throw new Error('도움 요청 위젯을 표시할 위치가 없습니다.');
    const contextType = options.contextType;
    const contextId = options.contextId;
    const classId = options.classId || '';
    const title = options.title || '선생님 도움 요청';

    let current = null;
    let pending = false;
    let loadFailed = false;
    let errorMessage = '';
    // Monotonic load token: a send, or a newer load, invalidates older responses
    // so a stale "empty" result can never overwrite a just-submitted request.
    let loadSeq = 0;

    const box = el('section', null, 'student-help-request');
    const heading = el('h3', title, 'student-help-title');
    const description = el(
      'p',
      (CONTEXT_LABELS[contextType] || '활동') + ' 중 도움이 필요하면 선생님께 알려 주세요. 선생님 화면의 도움 요청 목록에 표시됩니다.',
      'student-help-desc'
    );
    const status = el('p', '도움 요청 상태를 확인하는 중입니다.', 'student-help-status is-loading');
    status.setAttribute('role', 'status');
    status.setAttribute('aria-live', 'polite');
    const actions = el('div', null, 'student-help-actions');
    const requestButton = el('button', '도움 요청 보내기', 'student-help-button');
    requestButton.type = 'button';
    const retryButton = el('button', '다시 확인', 'secondary student-help-retry');
    retryButton.type = 'button';
    retryButton.hidden = true;
    actions.append(requestButton, retryButton);
    box.append(heading, description, status, actions);
    host.append(box);

    function updateButton() {
      const active = isActive(current);
      requestButton.disabled = pending || active;
      requestButton.textContent = pending
        ? '보내는 중…'
        : active
          ? (current.status === 'acknowledged' ? '선생님 확인 완료' : '도움 요청 접수됨')
          : current && current.status === 'resolved'
            ? '도움 요청 다시 보내기'
            : '도움 요청 보내기';
    }

    function render(message) {
      if (errorMessage) {
        status.className = 'student-help-status is-error';
        status.textContent = errorMessage;
        retryButton.hidden = true;
      } else if (loadFailed) {
        status.className = 'student-help-status is-error';
        status.textContent = '도움 요청 상태를 확인하지 못했습니다. 다시 확인해 주세요.';
        retryButton.hidden = false;
      } else {
        status.className = 'student-help-status' + (current ? ' is-' + current.status : ' is-empty');
        status.textContent = message || statusText(current);
        retryButton.hidden = true;
      }
      updateButton();
    }

    async function load() {
      if (pending) return;
      const seq = ++loadSeq;
      loadFailed = false;
      errorMessage = '';
      status.className = 'student-help-status is-loading';
      status.textContent = '도움 요청 상태를 확인하는 중입니다.';
      requestButton.disabled = true;
      retryButton.hidden = true;
      try {
        const query = new URLSearchParams({ context_type: contextType, context_id: contextId });
        if (classId) query.set('class_id', classId);
        const data = await api('my-help-requests?' + query.toString());
        if (seq !== loadSeq) return;
        const items = Array.isArray(data.items) ? data.items : [];
        current = items.find(item => item.context_type === contextType && item.context_id === contextId) || null;
      } catch (error) {
        if (seq !== loadSeq) return;
        loadFailed = true;
        current = null;
      }
      render();
    }

    async function send() {
      if (pending || isActive(current)) return;
      pending = true;
      loadSeq += 1;
      errorMessage = '';
      render();
      try {
        const payload = { context_type: contextType, context_id: contextId };
        if (classId) payload.class_id = classId;
        const result = await api('help-request', payload);
        current = result.request || current;
        loadFailed = false;
        pending = false;
        render(result.message);
      } catch (error) {
        pending = false;
        errorMessage = error.message || '도움 요청을 보내지 못했습니다. 잠시 후 다시 시도해 주세요.';
        render();
      }
    }

    requestButton.addEventListener('click', send);
    retryButton.addEventListener('click', load);
    load();
    return { element: box, reload: load, refresh: load };
  }

  global.StudentHelpRequestWidget = { create: create, statusLabels: STATUS_LABELS };
})(window);
