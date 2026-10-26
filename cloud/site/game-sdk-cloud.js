/* Online-only adapter. The LAN SDK remains unchanged for local installations. */
(function (window) {
  'use strict';
  const gameId = location.pathname.split('/')[2];
  const supported = new Set(['fraction_blitz', 'word_match']);
  const classId = new URLSearchParams(location.search).get('class_id');
  let session = null, sequence = 1, playing = false, sending = false, failed = false, fatal = false;
  let queue = [], status, retry, callback;
  const buttons = () => document.querySelectorAll('#startScreen button, #endScreen button');
  function lock(value) { buttons().forEach(button => { button.disabled = value; }); }
  function note(text, canRetry = false) {
    status.textContent = text;
    retry.hidden = !canRetry;
  }
  async function api(action, body) {
    const query = body === undefined && classId ? '?class_id=' + encodeURIComponent(classId) : '';
    const response = await fetch('/api/games/' + encodeURIComponent(gameId) + '/' + action + query, {
      credentials: 'same-origin', cache: 'no-store', ...(body === undefined ? {} : {
        method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)
      })
    });
    let result; try { result = await response.json(); } catch { result = {}; }
    if (!response.ok) {
      const error = Error(result.error || '점수를 저장하지 못했습니다.');
      error.fatal = response.status >= 400 && response.status < 500 && response.status !== 429;
      throw error;
    }
    return result;
  }
  async function drain() {
    if (sending || fatal) return;
    sending = true; failed = false; retry.hidden = true;
    let verifiedAnswerSaved = false;
    try {
      while (queue.length) {
        const pending = queue[0];
        const result = await api('mini-score', pending);
        if (result.status !== 'saved' || result.sequence !== queue[0].sequence) throw Error('저장 확인 응답이 올바르지 않습니다.');
        if (pending.event_type === 'answer' && result.verified === true) verifiedAnswerSaved = true;
        queue.shift();
      }
      lock(false);
      note(verifiedAnswerSaved
        ? '답안을 서버가 확인해 저장했습니다. 게임 점수는 공식 평가 점수가 아닙니다.'
        : '서버 저장 완료 · 학생 기기 보고 점수이며 공식 평가 점수가 아닙니다.');
    } catch (error) {
      failed = true; fatal = !!error.fatal; lock(true);
      note(error.message + (fatal ? ' 선생님에게 새 QR을 요청한 뒤 다시 입장하세요.' : ' 이 창을 닫지 말고 저장 재시도를 눌러 주세요.'), !fatal);
    } finally { sending = false; }
  }
  function enqueue(type, score, details, answer) {
    if (!session || fatal) return;
    if (queue.length >= 128) { fatal = true; lock(true); note('저장 대기 기록이 너무 많습니다. 게임을 멈추고 선생님에게 알려 주세요.'); return; }
    queue.push({class_id: session.class_id, run_id: session.run_id, sequence: sequence++,
      event_type: type, score, details: JSON.parse(JSON.stringify(details || {})), ...(answer || {})});
    if (!failed) { note('점수를 서버에 저장하는 중입니다. 이 창을 닫지 마세요.'); void drain(); }
  }
  async function connect() {
    lock(true); note('로그인과 선생님의 게임 방을 확인하는 중입니다.');
    try {
      if (!supported.has(gameId)) throw Error('지원하지 않는 온라인 미니게임입니다.');
      session = await api('mini-session');
      sequence = session.next_sequence;
      SDK.studentName = session.student_name;
      SDK.isInitialized = true;
      for (const id of ['playerNameTag', 'playerTag']) {
        const element = document.getElementById(id); if (element) element.textContent = session.student_name;
      }
      // A reload does not fabricate a new start over an unfinished attempt.
      // Close the interrupted attempt at its last acknowledged device score.
      if (session.progress?.status === 'playing') {
        enqueue('finish', session.progress.score, {});
      } else { lock(false); note('온라인 게임 연결 완료 · 점수는 참고용이며 답안 제출은 서버가 확인합니다.'); }
    } catch (error) { session = null; SDK.isInitialized = false; note(error.message + ' 학생 로그인과 게임 방 입장을 확인해 주세요.', !error.fatal); }
  }
  const SDK = {
    studentName: '로그인 확인 중', currentScore: 0, isInitialized: false,
    init(onStart) {
      if (status) return;
      callback = onStart;
      const panel = document.createElement('aside'); panel.setAttribute('role', 'status'); panel.setAttribute('aria-live', 'polite');
      panel.style.cssText = 'position:fixed;bottom:8px;left:8px;right:8px;z-index:10000;padding:10px;background:#fff;color:#17324d;border:2px solid #345;border-radius:8px;font:14px sans-serif';
      status = document.createElement('span'); retry = document.createElement('button');
      retry.type = 'button'; retry.textContent = '저장 재시도'; retry.hidden = true;
      retry.onclick = () => { if (!sending) { if (session) void drain(); else void connect(); } };
      panel.append(status, retry); document.body.append(panel);
      window.addEventListener('message', event => {
        if (event.source !== window.parent || window.parent === window || event.origin !== location.origin || !SDK.isInitialized || fatal || failed || playing) return;
        if (event.data?.type === 'CLASSROOM_GAME_START' && typeof callback === 'function') callback(event.data);
      });
      window.addEventListener('beforeunload', event => { if (queue.length) { event.preventDefault(); event.returnValue = ''; } });
      void connect();
    },
    submitScore(score, details = {}) {
      if (!session || fatal) return;
      const type = playing ? 'score' : 'start'; playing = true;
      this.currentScore = score; enqueue(type, score, details);
    },
    submitAnswer(questionId, answer) {
      if (!session || fatal || !playing) return;
      enqueue('answer', this.currentScore, {}, {question_id: questionId, answer});
    },
    finishGame(score, details = {}) {
      if (!session || !playing || fatal) return;
      playing = false; this.currentScore = score; enqueue('finish', score, details);
    }
  };
  window.ClassroomGame = SDK;
})(window);
