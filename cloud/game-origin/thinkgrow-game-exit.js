'use strict';
// Game-origin copy of the "back to the learning space" link (plan S1/S3).
// The game origin sends `script-src 'self'`, so this cannot be an inline script:
// scripts/firebase_prepare.py serves it as /thinkgrow-game-exit.js on the game
// site and replaces the app-origin list below from cloud/game_origin.json.
// The link must leave the game origin, so every href is absolute on an app origin.
(function () {
  var APP_ORIGINS = /*THINKGROW_APP_ORIGINS*/[];
  var link = document.getElementById('thinkgrow-game-exit');
  if (!link || !APP_ORIGINS.length) return;
  // The framing app page (game-play.html) is the preferred way back; only listed origins count.
  var app = APP_ORIGINS[0];
  try {
    var ancestors = location.ancestorOrigins;
    if (ancestors && ancestors.length && APP_ORIGINS.indexOf(ancestors[0]) !== -1) app = ancestors[0];
  } catch (error) { /* keep the first configured app origin */ }
  var params = null;
  try { params = new URLSearchParams(location.search); } catch (error) { params = null; }
  if (params && params.get('return') === 'console') {
    var classId = params.get('class_id');
    link.href = app + '/cloud-games.html' + (classId ? '?class_id=' + encodeURIComponent(classId) : '');
    link.textContent = '← 게임 관제실';
    link.setAttribute('aria-label', '게임 관제실로 돌아가기');
    return;
  }
  link.href = app + '/학생용_프로그램/essay.html';
  // Framed by the student shell: ask the shell to leave (it checks that this window is its game frame).
  // Opened directly as the top window, the link works as before.
  link.addEventListener('click', function (event) {
    if (window.parent === window) return;
    event.preventDefault();
    try {
      window.parent.postMessage({ sdk: 'thinkgrow', v: 1, id: 'exit-link', type: 'exit', payload: { reason: 'quit' } }, '*');
    } catch (error) { window.location.href = link.href; }
  });
})();
