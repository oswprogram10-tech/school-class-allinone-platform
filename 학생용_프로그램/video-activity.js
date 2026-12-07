'use strict';
(function () {
  const $ = id => document.getElementById(id);
  const status = $('status');
  let session = null;

  function setStatus(message, error) {
    status.textContent = message || '';
    status.dataset.tone = error ? 'error' : '';
  }
  function clock(seconds) {
    const value = Number(seconds);
    if (!Number.isFinite(value) || value < 0) return '—';
    const total = Math.floor(value), h = Math.floor(total / 3600), m = Math.floor((total % 3600) / 60), s = total % 60;
    return (h ? h + ':' : '') + String(m).padStart(h ? 2 : 1, '0') + ':' + String(s).padStart(2, '0');
  }
  function atTime(url, seconds) {
    try {
      const parsed = new URL(url);
      parsed.hash = 't=' + Math.max(0, Math.floor(Number(seconds) || 0));
      return parsed.toString();
    } catch (error) {
      return url;
    }
  }
  async function api(path, data) {
    const options = data === undefined
      ? { cache: 'no-store' }
      : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) };
    const response = await fetch('/api/essay/' + path, options);
    const result = await response.json().catch(() => ({}));
    if (!response.ok) {
      const error = new Error(result.error || '요청을 처리하지 못했습니다.');
      error.status = response.status;
      throw error;
    }
    return result;
  }
  function loginPrompt(message) {
    setStatus(message, true);
    const identity = $('identity');
    identity.replaceChildren();
    const link = document.createElement('a');
    link.href = 'essay.html';
    link.textContent = '로그인 화면으로 이동';
    identity.append('로그인이 필요합니다. ', link);
  }

  function renderList(activities) {
    const box = $('activities');
    box.replaceChildren();
    if (!activities.length) {
      const empty = document.createElement('p');
      empty.className = 'muted student-empty';
      empty.textContent = '아직 선생님이 낸 영상 활동이 없어요. 활동이 생기면 여기에 보여요.';
      box.append(empty);
      return;
    }
    activities.forEach(item => {
      const row = document.createElement('div');
      row.className = 'activity';
      const text = document.createElement('div');
      const title = document.createElement('p');
      title.append(document.createElement('strong'));
      title.firstChild.textContent = item.title || '영상 활동';
      const meta = document.createElement('p');
      meta.className = 'muted';
      meta.textContent = '질문 ' + (item.prompt_count || 0) + '개 · 내가 답한 질문 ' + (item.answered_prompts || 0) + '개';
      text.append(title, meta);
      const open = document.createElement('button');
      open.type = 'button';
      open.className = 'primary';
      open.textContent = '열기';
      open.addEventListener('click', () => openActivity(item.id));
      row.append(text, open);
      box.append(row);
    });
  }

  function responseFor(detail, promptId) {
    return (detail.responses || []).find(item => item.prompt_id === promptId
      && item.prompt_version === detail.activity.prompt_version) || null;
  }

  async function openActivity(activityId) {
    setStatus('활동을 불러오는 중입니다.');
    try {
      const detail = await api('video-activity-detail?id=' + encodeURIComponent(activityId));
      $('list-card').hidden = true;
      $('detail-card').hidden = false;
      $('detail-title').textContent = detail.activity.title || '영상 활동';
      $('detail-notice').textContent = detail.notice || '영상 시청 시간은 이해도 판정에 사용하지 않습니다.';
      const videoRow = $('video-link-row');
      videoRow.replaceChildren();
      const prompts = Array.isArray(detail.prompts) ? detail.prompts : [];
      if (detail.activity.video_url) {
        const first = prompts.length ? prompts[0].position_seconds : 0;
        const link = document.createElement('a');
        link.href = atTime(detail.activity.video_url, first);
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        link.textContent = '영상 열기 (' + clock(first) + '부터)';
        link.className = 'button video-open-link';
        videoRow.append(link);
        const hint = document.createElement('span');
        hint.textContent = ' · 질문마다 위치를 다시 열 수 있습니다.';
        videoRow.append(hint);
      } else {
        videoRow.textContent = '영상 주소가 없습니다. 선생님께 문의해 주세요.';
      }
      const box = $('prompts');
      box.replaceChildren();
      if (!prompts.length) {
        const empty = document.createElement('p');
        empty.className = 'muted';
        empty.textContent = '등록된 질문이 없습니다.';
        box.append(empty);
        setStatus('');
        return;
      }
      prompts.forEach((prompt, index) => {
        const card = document.createElement('div');
        card.className = 'prompt';
        const head = document.createElement('div');
        head.className = 'prompt-head';
        const label = document.createElement('span');
        label.textContent = '질문 ' + (index + 1);
        const time = document.createElement('span');
        time.className = 'prompt-time';
        time.textContent = clock(prompt.position_seconds);
        head.append(label, time);
        const text = document.createElement('p');
        text.textContent = prompt.prompt || '';
        const area = document.createElement('textarea');
        area.setAttribute('aria-label', '질문 ' + (index + 1) + ' 답변');
        area.maxLength = 2000;
        const existing = responseFor(detail, prompt.id);
        if (existing) area.value = existing.response || '';
        const row = document.createElement('div');
        row.className = 'row';
        const positionLabel = document.createElement('label');
        positionLabel.className = 'muted';
        positionLabel.textContent = '내가 본 영상 위치(초, 선택) ';
        const position = document.createElement('input');
        position.type = 'number';
        position.min = '0';
        position.max = '86400';
        position.value = existing && existing.video_position_seconds !== null && existing.video_position_seconds !== undefined
          ? String(existing.video_position_seconds) : '';
        positionLabel.append(position);
        const open = document.createElement('button');
        open.type = 'button';
        open.textContent = '이 위치에서 영상 열기';
        open.addEventListener('click', () => {
          if (!detail.activity.video_url) return;
          window.open(atTime(detail.activity.video_url, prompt.position_seconds), '_blank', 'noopener,noreferrer');
        });
        const save = document.createElement('button');
        save.type = 'button';
        save.className = 'primary';
        save.textContent = existing ? '답변 수정 저장' : '답변 저장';
        const savedNote = document.createElement('p');
        savedNote.className = 'saved';
        if (existing) savedNote.textContent = '저장한 답변 · ' + new Date(existing.submitted_at).toLocaleString('ko-KR');
        save.addEventListener('click', async () => {
          if (save.disabled) return;
          const value = area.value.trim();
          if (!value) { setStatus('답변을 입력해 주세요.', true); return; }
          save.disabled = true;
          try {
            await api('video-response-save', {
              activity_id: detail.activity.id,
              prompt_id: prompt.id,
              prompt_version: detail.activity.prompt_version,
              response: value,
              video_position_seconds: position.value === '' ? null : Number(position.value)
            });
            savedNote.textContent = '저장했습니다. 시청 시간은 이해도 판정에 사용하지 않습니다.';
            setStatus('답변을 저장했습니다.');
          } catch (error) {
            if (error.status === 409) {
              setStatus('질문이 수정되었습니다. 최신 질문을 다시 불러와 주세요.', true);
              await openActivity(activityId);
              return;
            }
            setStatus(error.message || '답변을 저장하지 못했습니다.', true);
          } finally {
            save.disabled = false;
          }
        });
        row.append(positionLabel, open, save);
        card.append(head, text, area, row, savedNote);
        box.append(card);
      });
      setStatus('');
    } catch (error) {
      if (error.status === 401) { loginPrompt('로그인이 필요합니다.'); return; }
      setStatus(error.message || '활동을 불러오지 못했습니다.', true);
    }
  }

  $('back').addEventListener('click', () => {
    $('detail-card').hidden = true;
    $('list-card').hidden = false;
    setStatus('');
  });

  (async function start() {
    try {
      session = await api('session');
    } catch (error) {
      session = null;
    }
    if (!session || !session.id) {
      loginPrompt('로그인 정보를 확인하지 못했습니다.');
      return;
    }
    if (session.role !== 'student') {
      loginPrompt('학생 계정으로 로그인해 주세요.');
      return;
    }
    $('identity').textContent = (session.name || '학생') + ' · 내 답변과 선생님이 공개한 질문만 표시됩니다.';
    try {
      const data = await api('video-activities');
      $('list-card').hidden = false;
      renderList(Array.isArray(data.activities) ? data.activities : []);
      setStatus('');
    } catch (error) {
      if (error.status === 401) { loginPrompt('로그인이 필요합니다.'); return; }
      setStatus(error.message || '영상 활동을 불러오지 못했습니다.', true);
    }
  })();
})();
