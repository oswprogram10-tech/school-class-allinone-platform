'use strict';
// 학급 게임 신호 받기 (계획 3.3): 교사가 게임을 시작하면 로그인한 학생 기기에서 게임 틀을 열고,
// 교사가 끝내면 틀을 닫는다. 신호는 3~5초마다 확인하고, 같은 실행(run)은 한 번만 연다.
(function () {
  if (typeof window === 'undefined' || typeof document === 'undefined') return;
  var POLL_MS = 4000, IDLE_MS = 15000, LOST_AFTER = 3;
  var openRun = null, endedRun = null, failures = 0, timer = null, lastSeq = 0, gameFrame = null;

  function declaredStudent() {
    return !!(document.body && document.body.dataset && document.body.dataset.role === 'student');
  }
  function safePath(path) {
    if (typeof path !== 'string' || path.indexOf('/play/') !== 0) return null;
    try {
      var url = new URL(path, location.origin);
      return url.origin === location.origin ? url.pathname + url.search : null;
    } catch (error) { return null; }
  }
  function node(tag, attrs, text) {
    var el = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (key) { el[key] = attrs[key]; });
    if (text != null) el.textContent = text;
    return el;
  }
  function root() {
    var box = document.getElementById('classGameFrame');
    if (!box) {
      box = node('section', { id: 'classGameFrame', className: 'class-game-frame' });
      box.setAttribute('role', 'dialog');
      box.setAttribute('aria-modal', 'true');
      box.setAttribute('aria-label', '학급 게임');
      box.style.cssText = 'position:fixed;inset:0;z-index:2147483000;display:flex;flex-direction:column;background:#0f172a;';
      document.body.appendChild(box);
    }
    return box;
  }
  function bar(text) {
    var head = node('div', { className: 'class-game-bar' });
    head.style.cssText = 'display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:2px 12px;padding:6px 12px;background:#216747;color:#fff;font:600 15px/1.4 system-ui,sans-serif;';
    head.appendChild(node('strong', null, text));
    var hint = node('span', null, '선생님이 게임을 끝내면 자동으로 닫혀요');
    hint.style.cssText = 'font-size:12px;font-weight:500;opacity:.9;';
    head.appendChild(hint);
    return head;
  }
  function openGame(signal) {
    var path = safePath(signal.path);
    if (!path) return;
    var box = root();
    box.replaceChildren();
    box.dataset.run = signal.run;
    box.appendChild(bar('🎮 ' + (signal.title || '학급 게임')));
    var frame = node('iframe', { title: (signal.title || '학급 게임') + ' 게임 화면', src: path });
    frame.setAttribute('allow', 'autoplay; fullscreen');
    frame.style.cssText = 'flex:1;min-height:0;width:100%;border:0;background:#fff;';
    box.appendChild(frame);
    gameFrame = frame;
    openRun = signal.run;
    endedRun = null;
  }
  // game_closing (P4): the teacher is saving results. Cover the game so input stops,
  // but keep it loaded: if saving fails the teacher may retry and the game goes on.
  function showClosing() {
    var box = document.getElementById('classGameFrame');
    if (!box || document.getElementById('classGameClosing')) return;
    if (gameFrame) { gameFrame.setAttribute('inert', ''); gameFrame.setAttribute('tabindex', '-1'); }
    var cover = node('div', { id: 'classGameClosing', className: 'class-game-closing', tabIndex: -1 });
    cover.setAttribute('role', 'status');
    cover.style.cssText = 'position:absolute;inset:0;display:flex;align-items:center;justify-content:center;background:rgba(15,23,42,.72);z-index:1;';
    var card = node('div');
    card.style.cssText = 'background:#fff;border-radius:16px;padding:24px 28px;text-align:center;max-width:min(420px,90vw);font:16px/1.6 system-ui,sans-serif;';
    card.appendChild(node('p', { style: 'font-size:36px;margin:0' }, '⏳'));
    card.appendChild(node('h2', { style: 'margin:8px 0' }, '곧 게임이 끝나요'));
    card.appendChild(node('p', { style: 'margin:0' }, '선생님이 기록을 저장하고 있어요. 잠시 기다려 주세요.'));
    cover.appendChild(card);
    box.appendChild(cover);
    if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
    cover.focus && cover.focus();
  }
  function showEnded(message, canReopen) {
    var box = document.getElementById('classGameFrame');
    // A lost connection may come back while the game is still open: allow reopening then.
    endedRun = canReopen ? null : openRun;
    openRun = null;
    if (!box) return;
    box.replaceChildren();
    box.style.alignItems = 'center';
    box.style.justifyContent = 'center';
    var card = node('div', { className: 'class-game-ended' });
    card.setAttribute('role', 'status');
    card.style.cssText = 'background:#fff;border-radius:16px;padding:28px 32px;text-align:center;max-width:min(420px,90vw);font:16px/1.6 system-ui,sans-serif;';
    card.appendChild(node('p', { style: 'font-size:40px;margin:0' }, '🏁'));
    card.appendChild(node('h2', { style: 'margin:8px 0' }, message));
    var ok = node('button', { type: 'button' }, '확인');
    ok.style.cssText = 'margin-top:12px;padding:10px 24px;border-radius:999px;border:0;background:#216747;color:#fff;font-weight:700;';
    ok.addEventListener('click', closeFrame);
    card.appendChild(ok);
    box.appendChild(card);
    ok.focus && ok.focus();
  }
  function closeFrame() {
    var box = document.getElementById('classGameFrame');
    if (box && box.parentNode) box.parentNode.removeChild(box);
  }
  function apply(signal) {
    if (!signal || typeof signal.seq !== 'number') return;
    lastSeq = signal.seq;
    if (signal.kind === 'game_open' && signal.run && signal.run !== openRun && signal.run !== endedRun) openGame(signal);
    else if (signal.kind === 'game_closing' && openRun && signal.run === openRun) showClosing();
    else if (signal.kind === 'game_closed' && openRun && signal.run === openRun) showEnded('게임이 끝났어요');
  }
  function schedule(ms) {
    clearTimeout(timer);
    timer = setTimeout(poll, ms);
  }
  function poll() {
    if (document.hidden) { schedule(POLL_MS); return; }
    fetch('/api/games/signal', { cache: 'no-store', credentials: 'same-origin' }).then(function (response) {
      if (response.status === 401) { failures = 0; schedule(IDLE_MS); return null; }
      if (!response.ok) throw Error('HTTP ' + response.status);
      return response.json();
    }).then(function (signal) {
      if (!signal) return;
      failures = 0;
      apply(signal);
      schedule(POLL_MS);
    }).catch(function () {
      failures += 1;
      // The teacher PC went away: the game cannot continue either.
      if (openRun && failures >= LOST_AFTER) showEnded('선생님 컴퓨터와 연결이 끊겨 게임을 닫았어요', true);
      schedule(POLL_MS);
    });
  }
  function start() {
    // The online version will get the same contract later; until then only the LAN server answers.
    if (!declaredStudent() || window.THINK_GROW_CLOUD === true) return;
    poll();
    document.addEventListener('visibilitychange', function () { if (!document.hidden) schedule(0); });
  }
  window.ThinkGrowClassGameSignal = { apply: apply, state: function () { return { openRun: openRun, endedRun: endedRun, lastSeq: lastSeq }; } };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
