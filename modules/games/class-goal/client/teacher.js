'use strict';
(() => {
  const $ = (id) => document.getElementById(id);
  const params = new URLSearchParams(location.search);
  const gameId = params.get('game_id') || 'class-goal';
  const classId = params.get('class_id') || '';

  async function api(path, body) {
    const opts = body === undefined
      ? { cache: 'no-store' }
      : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    const res = await fetch(path, opts);
    let data = {};
    try { data = await res.json(); } catch (_) {}
    if (!res.ok) throw new Error(data.error || '요청 처리에 실패했습니다.');
    return data;
  }

  async function updateStatus() {
    try {
      const data = await api(`/api/games/content-teacher-session?game_id=${encodeURIComponent(gameId)}&class_id=${encodeURIComponent(classId)}`);
      const session = data.session;
      if (!session) {
        $('status-badge').textContent = '진행 중인 세션 없음';
        $('status-badge').className = 'badge stopped';
        $('room-code').textContent = '-';
        $('goal-progress-text').textContent = '0 / 0';
        $('goal-bar-fill').style.width = '0%';
        return;
      }
      $('status-badge').textContent = session.status === 'running' || session.status === 'active' ? '진행 중' : (session.status === 'completed' ? '목표 달성' : '종료됨');
      $('status-badge').className = 'badge ' + session.status;
      $('class-id').textContent = session.class_id;
      $('room-code').textContent = session.room_code || '-';
      $('participant-count').textContent = session.participant_count || 0;
      $('question-count').textContent = session.question_count || 0;
      const progress = session.team_progress || 0;
      const target = session.goal_target || 1;
      $('goal-progress-text').textContent = `${progress} / ${target}`;
      const pct = Math.min(100, Math.round((progress / target) * 100));
      $('goal-bar-fill').style.width = pct + '%';
    } catch (err) {
      $('status-badge').textContent = '오류: ' + err.message;
    }
  }

  async function stopSession() {
    if (!confirm('현재 학급의 목표 게임 세션을 종료하시겠습니까?')) return;
    try {
      await api('/api/games/content-stop', { class_id: classId, game_id: gameId });
      alert('세션이 종료되었습니다.');
      await updateStatus();
    } catch (err) {
      alert('세션 종료 실패: ' + err.message);
    }
  }

  $('refresh-btn').addEventListener('click', updateStatus);
  $('stop-btn').addEventListener('click', stopSession);
  updateStatus();
  setInterval(updateStatus, 10000);
})();
