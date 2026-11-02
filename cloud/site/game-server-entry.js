'use strict';
(async () => {
  // One-time ticket handoff: never place the ticket in the URL, history, or logs.
  const resume = new URL(window.location.href).searchParams;
  let pending = null;
  try {
    pending = JSON.parse(sessionStorage.getItem('thinkgrow.serverGameTicket') || 'null');
    sessionStorage.removeItem('thinkgrow.serverGameTicket');
  } catch (error) {
    pending = null;
  }
  history.replaceState(null, '', window.location.pathname);
  let ticket = pending && pending.ticket;
  let gameId = pending && pending.game_id;
  let classId = pending && pending.class_id;

  const notice = document.getElementById('notice');
  const title = document.getElementById('server-game-title');
  const badge = document.getElementById('session-badge');
  const errorActions = document.getElementById('error-actions');

  if (resume.get('resume') === '1') {
    gameId = resume.get('game_id');
    classId = resume.get('class_id');
    const runId = resume.get('run_id');
    const safe = value => typeof value === 'string' && /^[A-Za-z0-9_-]{1,200}$/.test(value);
    ticket = null;
    if (safe(gameId) && safe(classId) && safe(runId)) {
      try {
        if (notice) notice.textContent = '게임 연결을 갱신하고 있습니다...';
        const response = await fetch('/api/games/server-sessions/ticket', {
          method: 'POST', credentials: 'same-origin',
          headers: {'Content-Type':'application/json'},
          body: JSON.stringify({game_id: gameId, class_id: classId, run_id: runId})
        });
        const data = await response.json().catch(() => ({}));
        if (!response.ok || !data.ticket) throw Error(data.error || '다시 로그인한 뒤 게임에 입장해 주세요.');
        ticket = data.ticket;
      } catch (error) {
        if (notice) { notice.textContent = error.message; notice.style.color = '#dc2626'; }
        if (errorActions) errorActions.hidden = false;
        return;
      }
    }
  }

  if (!ticket || !gameId || !classId) {
    if (notice) {
      notice.textContent = '올바른 게임 세션 입장 경로가 아닙니다. 선생님의 게임 QR 코드로 다시 입장해 주세요.';
      notice.style.color = '#dc2626';
    }
    if (errorActions) errorActions.hidden = false;
    return;
  }

  try {
    const res = await fetch('/api/games/server-sessions/verify', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        ticket,
        expected_game_id: gameId,
        expected_class_id: classId,
      }),
    });
    const data = await res.json().catch(() => ({}));

    if (!res.ok || !data.valid) {
      const err = data.error || '게임 세션 티켓 검증에 실패했습니다. 유효 시간이 지났을 수 있습니다.';
      if (notice) {
        notice.textContent = `⚠️ 세션 연결 실패: ${err}`;
        notice.style.color = '#dc2626';
      }
      if (errorActions) errorActions.hidden = false;
      return;
    }

    const claims = data.claims || {};
    if (title) title.textContent = '게임 화면을 여는 중입니다';
    if (badge) {
      badge.textContent = `학급: ${claims.class_id || classId}${claims.room_code ? ` · 방 코드: ${claims.room_code}` : ''}`;
      badge.hidden = false;
    }
    const target = new URL(data.launch_url);
    if (target.protocol !== 'https:' || !target.hostname.endsWith('.run.app') || target.pathname !== '/server-game-launch') throw Error('게임 실행 주소를 확인하지 못했습니다.');
    if (notice) notice.textContent = '게임 화면을 여는 중입니다...';
    const form = document.createElement('form');
    form.method = 'POST'; form.action = target.href;
    const input = document.createElement('input'); input.type = 'hidden'; input.name = 'ticket'; input.value = ticket;
    form.append(input); document.body.append(form); form.submit();
  } catch (err) {
    if (notice) {
      notice.textContent = `게임 세션 확인 중 오류가 발생했습니다: ${err.message}`;
      notice.style.color = '#dc2626';
    }
    if (errorActions) errorActions.hidden = false;
  }
})();
