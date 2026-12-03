'use strict';
/* 공통 수업 도구 (classroom toolkit) — reusable teacher tools + student guide receiver.
 *
 * Self-contained classic script (no dependency on essay.js). Included in both
 * the local LAN bundle and the Firebase Hosting bundle, and referenced directly
 * by 평가·탐구실 pages. It never deletes answers, files or drawing data and
 * never requests a student camera/microphone.
 *
 * State contract (see 서버/essay_toolkit.py and cloud/classroom_toolkit.py):
 *  - server_now + revision based timer; the client only computes the display,
 *    so per-second refreshes never cause a database write.
 *  - focus guide is transient: server reports active=false once expired and the
 *    client hides the overlay, again with no write.
 *  - board strokes are persisted per class until an explicit clear.
 */
(function () {
  var API_BASE = '/api/essay/';
  var POLL_MS = 8000;
  var FOCUS_POLL_MS = 5000;

  function bodyRole() {
    try { return (document.body && document.body.dataset && document.body.dataset.role) || ''; } catch (e) { return ''; }
  }
  // Only an explicit role marker is trusted up front. A page that does not declare
  // 'student' is NOT assumed to be a teacher: the teacher panel is shown only after
  // the server confirms an authenticated teacher session.
  function declaredRole() {
    var value = bodyRole();
    return value === 'student' ? 'student' : (value === 'teacher' ? 'teacher' : '');
  }
  // The page a student is currently viewing: the receiver only shows a focus guide
  // whose page_scope matches this page ('all' matches every supported page).
  function pageScope() {
    try {
      var declared = document.body && document.body.dataset && document.body.dataset.toolkitScope;
      if (declared) return declared;
    } catch (e) { /* no body yet */ }
    try {
      var path = (typeof location !== 'undefined' && location && location.pathname) || '';
      if (/inquiry/i.test(path)) return 'inquiry';
      if (/essay/i.test(path)) return 'assessment';
    } catch (e) { /* no location */ }
    return '';
  }
  function scopeMatches(page, current) {
    if (!page || page === 'all') return true;
    return page === current;
  }

  function el(tag, text, props) {
    var node = document.createElement(tag);
    if (text !== undefined && text !== null) node.textContent = text;
    if (props) Object.keys(props).forEach(function (key) { node[key] = props[key]; });
    return node;
  }
  function add(parent) {
    for (var i = 1; i < arguments.length; i++) {
      if (arguments[i]) parent.append(arguments[i]);
    }
    return parent;
  }
  function button(label, action, secondary) {
    var b = el('button', label, { type: 'button', className: secondary ? 'secondary' : '' });
    b.onclick = function () {
      return Promise.resolve().then(action).catch(function (error) { notice(error.message || String(error), true); });
    };
    return b;
  }

  var noticeEl = null;
  function notice(message, error) {
    if (!noticeEl) return;
    noticeEl.textContent = message || '';
    noticeEl.className = 'toolkit-notice' + (error ? ' error' : '');
  }

  function api(path, data) {
    var options = data === undefined ? { cache: 'no-store' } : {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data)
    };
    return fetch(API_BASE + path, options).then(function (response) {
      return response.json().catch(function () { return {}; }).then(function (result) {
        if (!response.ok) {
          var error = new Error(result.error || '요청을 처리하지 못했습니다.');
          error.status = response.status;
          throw error;
        }
        return result;
      });
    });
  }

  // -- pure display helpers (unit tested) -----------------------------------

  function liveSecondsLeft(timer, elapsedMs) {
    if (!timer || timer.state !== 'running') return 0;
    var base = Number(timer.seconds_left || 0);
    return Math.max(0, Math.round(base - (Number(elapsedMs || 0) / 1000)));
  }
  function focusVisible(focus, elapsedMs) {
    if (!focus || !focus.active) return false;
    return Math.max(0, Number(focus.seconds_left || 0) - (Number(elapsedMs || 0) / 1000)) > 0;
  }
  function formatClock(seconds) {
    seconds = Math.max(0, Math.round(seconds));
    var m = Math.floor(seconds / 60), s = seconds % 60;
    return (m < 10 ? '0' : '') + m + ':' + (s < 10 ? '0' : '') + s;
  }

  function resolveClassId() {
    try { if (typeof classId !== 'undefined' && classId) return classId; } catch (e) { /* not present */ }
    var selectors = ['classSelect', 'gameHubClass', 'formClassId'];
    for (var i = 0; i < selectors.length; i++) {
      var node = document.getElementById(selectors[i]);
      if (node && node.value) return node.value;
    }
    return '';
  }

  var state = {
    role: declaredRole() === 'student' ? 'student' : 'unknown',
    classId: '',
    className: '',
    serverNow: null,
    fetchedAt: 0,
    timer: null,
    focus: null,
    board: null,
    picker: null,
    loaded: false,
    shown: false,
    audioEnabled: false,
  };

  function applyTeacherState(data) {
    state.classId = data.class_id || state.classId;
    state.className = data.class_name || '';
    state.serverNow = data.server_now || null;
    state.fetchedAt = Date.now();
    state.timer = data.timer || null;
    state.focus = data.focus || null;
    state.board = data.board || null;
    state.picker = data.picker || null;
    state.loaded = true;
  }

  function elapsed() { return state.fetchedAt ? (Date.now() - state.fetchedAt) : 0; }

  // -- teacher panel --------------------------------------------------------

  var panelRefs = {};

  function mountTeacherPanel() {
    if (document.getElementById('toolkit-launcher')) return;
    var launcher = el('button', '수업 도구', { type: 'button', id: 'toolkit-launcher', className: 'toolkit-launcher' });
    launcher.onclick = function () { toggle(); };
    document.body.append(launcher);

    var overlay = el('div', null, { id: 'toolkit-panel-overlay', className: 'toolkit-panel-overlay' });
    overlay.hidden = true;
    var panel = el('aside', null, { className: 'toolkit-panel', ariaLabel: '공통 수업 도구' });
    panel.onclick = function (event) { event.stopPropagation && event.stopPropagation(); };
    overlay.onclick = function (event) { if (event.target === overlay) close(); };

    var head = el('div', null, { className: 'toolkit-panel-head' });
    var title = el('h2', '공통 수업 도구');
    var classLine = el('p', null, { className: 'toolkit-class-line muted' });
    var closeBtn = button('닫기', function () { close(); }, true);
    add(head, add(el('div'), title, classLine), closeBtn);

    noticeEl = el('p', null, { className: 'toolkit-notice', role: 'status' });
    noticeEl.setAttribute && noticeEl.setAttribute('aria-live', 'polite');

    panelRefs = {};
    add(panel, head, noticeEl, timerSection(), focusSection(), pickerSection(), boardSection(), scopeSection());

    overlay.append(panel);
    document.body.append(overlay);
    panelRefs.overlay = overlay;
    panelRefs.launcher = launcher;
    panelRefs.classLine = classLine;

    document.addEventListener && document.addEventListener('change', function (event) {
      var id = event && event.target && event.target.id;
      if (id === 'classSelect' || id === 'gameHubClass' || id === 'formClassId') { refresh(); }
    });
  }

  // Idle display: the minutes field turned into a clock ('05:00'); blank or invalid is '00:00'.
  function idleTimerText() {
    var minutes = panelRefs.timerMinutes ? Number(panelRefs.timerMinutes.value) : 5;
    return minutes > 0 && isFinite(minutes) ? formatClock(Math.round(minutes * 60)) : '00:00';
  }

  function timerSection() {
    var box = el('section', null, { className: 'toolkit-section' });
    box.append(el('h3', '타이머'));
    box.append(el('p', '서버 종료 시각 기준입니다. 화면 갱신은 서버에 기록하지 않습니다.', { className: 'muted small' }));
    var input = el('input', null, { type: 'number', min: 1, max: 86400, value: 5, className: 'toolkit-minutes' });
    var row = el('div', null, { className: 'toolkit-row' });
    add(row, el('label', '분', { className: 'toolkit-inline' }), input);
    var display = el('div', null, { className: 'toolkit-timer-display', textContent: '05:00' });
    var controls = el('div', null, { className: 'toolkit-row' });
    controls.append(button('시작', function () { return timerAction('start', { duration_minutes: Number(input.value) || 1 }); }));
    controls.append(button('일시정지', function () { return timerAction('pause'); }, true));
    controls.append(button('재개', function () { return timerAction('resume'); }, true));
    controls.append(button('종료', function () { return timerAction('stop'); }, true));
    controls.append(button('초기화', function () { return timerAction('reset'); }, true));
    add(box, row, display, controls);
    panelRefs.timerDisplay = display;
    panelRefs.timerMinutes = input;
    input.oninput = function () {
      if (!state.timer || !state.timer.state || state.timer.state === 'idle') display.textContent = idleTimerText();
    };
    return box;
  }

  function timerAction(action, extra) {
    var payload = { class_id: state.classId, action: action };
    if (state.timer && state.timer.revision !== undefined) payload.expected_revision = state.timer.revision;
    if (extra && extra.duration_minutes) payload.duration_seconds = Math.round(extra.duration_minutes * 60);
    return api('toolkit-timer', payload).then(function (timer) {
      state.timer = timer; state.fetchedAt = Date.now(); notice('타이머를 갱신했습니다.');
      return refresh();
    });
  }

  function focusSection() {
    var box = el('section', null, { className: 'toolkit-section' });
    box.append(el('h3', '집중 안내'));
    box.append(el('p', '지원 페이지의 학생 화면에 일시적으로 표시됩니다. 소리 없이도 동작합니다.', { className: 'muted small' }));
    var message = el('input', null, { type: 'text', maxlength: 200, placeholder: '예: 지금부터 설명을 듣습니다.' });
    var scope = el('select', null, {});
    // '지원 게임' is not wired yet (sandbox iframe boundary preserved), so the option
    // stays visible but disabled to avoid implying it currently reaches game screens.
    [['all', '전체 지원 페이지', false], ['assessment', '평가실', false],
     ['inquiry', '함께 탐구실', false], ['game', '지원 게임(아직 미연동)', true]]
      .forEach(function (item) {
        var option = el('option', item[1], { value: item[0] });
        option.disabled = item[2];
        scope.append(option);
      });
    var seconds = el('input', null, { type: 'number', min: 5, max: 3600, value: 120, className: 'toolkit-minutes' });
    var controls = el('div', null, { className: 'toolkit-row' });
    controls.append(button('안내 시작', function () {
      return focusAction('publish', { message: message.value, page_scope: scope.value, duration_seconds: Number(seconds.value) || 120 });
    }));
    controls.append(button('안내 종료', function () { return focusAction('clear'); }, true));
    var status = el('p', null, { className: 'muted small' });
    add(box, message, add(el('div', null, { className: 'toolkit-row' }), scope, seconds, el('span', '초', { className: 'muted small' })), controls, status);
    panelRefs.focusStatus = status;
    return box;
  }

  function focusAction(action, extra) {
    var payload = { class_id: state.classId, action: action };
    if (state.focus && state.focus.revision !== undefined) payload.expected_revision = state.focus.revision;
    if (extra) { payload.message = extra.message; payload.page_scope = extra.page_scope; payload.duration_seconds = extra.duration_seconds; }
    return api('toolkit-focus', payload).then(function (focus) {
      state.focus = focus; state.fetchedAt = Date.now();
      notice(action === 'publish' ? '집중 안내를 시작했습니다.' : '집중 안내를 종료했습니다.');
      return refresh();
    });
  }

  function pickerSection() {
    var box = el('section', null, { className: 'toolkit-section' });
    box.append(el('h3', '학생 뽑기'));
    box.append(el('p', '현재 활성 명단에서 뽑습니다. 결과는 교사만 확인하고 반영 시점도 교사가 정합니다.', { className: 'muted small' }));
    var result = el('div', null, { className: 'toolkit-pick-result muted' });
    var list = el('div', null, { className: 'toolkit-roster' });
    var controls = el('div', null, { className: 'toolkit-row' });
    controls.append(button('다시 뽑기', function () { return redraw(); }));
    controls.append(button('제외 초기화', function () { return pickerAction('reset'); }, true));
    add(box, result, controls, list);
    panelRefs.pickResult = result;
    panelRefs.roster = list;
    return box;
  }

  function pickerAction(action, studentId) {
    var payload = { class_id: state.classId, action: action };
    if (state.picker && state.picker.revision !== undefined) payload.expected_revision = state.picker.revision;
    if (studentId) payload.student_id = studentId;
    return api('toolkit-picker', payload).then(function (picker) {
      state.picker = picker; state.fetchedAt = Date.now();
      return refresh();
    });
  }

  function redraw() {
    if (!state.picker || !state.picker.roster) return Promise.resolve();
    var candidates = state.picker.roster.filter(function (m) { return !m.excluded; });
    if (!candidates.length) { notice('뽑을 학생이 없습니다. 제외를 초기화해 주세요.', true); return Promise.resolve(); }
    var picked = candidates[Math.floor(Math.random() * candidates.length)];
    return pickerAction('record', picked.id).then(function () {
      return pickerAction('exclude', picked.id);
    }).then(function () {
      panelRefs.pickResult.textContent = '뽑힌 학생: ' + picked.number + ' · ' + picked.name;
    });
  }

  function boardSection() {
    var box = el('section', null, { className: 'toolkit-section' });
    box.append(el('h3', '간단 판서'));
    box.append(el('p', '교사 전용입니다. 학생 카메라·마이크는 사용하지 않으며 저장한 판서는 다시 열어도 유지됩니다.', { className: 'muted small' }));
    var color = el('select', null, {});
    ['#1f2937', '#dc2626', '#2563eb', '#15803d', '#d97706', '#7c3aed'].forEach(function (c) { color.append(el('option', c, { value: c })); });
    var width = el('input', null, { type: 'number', min: 1, max: 40, value: 3, className: 'toolkit-minutes' });
    var eraser = el('input', null, { type: 'checkbox' });
    var controls = el('div', null, { className: 'toolkit-row' });
    controls.append(button('되돌리기', function () { undoStroke(); }, true));
    controls.append(button('비우기', function () { return clearBoard(); }, true));
    controls.append(button('저장', function () { return saveBoard(); }));
    var canvasWrap = el('div', null, { className: 'toolkit-canvas-wrap' });
    add(box, add(el('div', null, { className: 'toolkit-row' }), color, width, add(el('label', '지우개', { className: 'toolkit-inline' }), eraser)), controls, canvasWrap);
    panelRefs.canvasWrap = canvasWrap;
    panelRefs.boardColor = color;
    panelRefs.boardWidth = width;
    panelRefs.boardEraser = eraser;
    return box;
  }

  var board = { canvas: null, ctx: null, strokes: [], drawing: false, current: null };

  function mountBoard() {
    var wrap = panelRefs.canvasWrap;
    if (!wrap || board.canvas) return;
    var canvas = document.createElement('canvas');
    if (typeof canvas.getContext !== 'function') {
      wrap.append(el('p', '판서는 실제 브라우저 화면에서 사용할 수 있습니다.', { className: 'muted small' }));
      return;
    }
    canvas.className = 'toolkit-canvas';
    canvas.width = 520; canvas.height = 300;
    wrap.append(canvas);
    board.canvas = canvas;
    board.ctx = canvas.getContext('2d');
    board.strokes = (state.board && state.board.strokes) ? state.board.strokes.slice() : [];
    canvas.onpointerdown = function (event) { startStroke(event); };
    canvas.onpointermove = function (event) { moveStroke(event); };
    canvas.onpointerup = function () { endStroke(); };
    canvas.onpointerleave = function () { endStroke(); };
    redrawBoard();
  }

  function pointFromEvent(event) {
    var canvas = board.canvas;
    var rect = canvas.getBoundingClientRect ? canvas.getBoundingClientRect() : { left: 0, top: 0, width: canvas.width, height: canvas.height };
    var w = rect.width || canvas.width, h = rect.height || canvas.height;
    return [Math.min(1, Math.max(0, (event.clientX - rect.left) / w)), Math.min(1, Math.max(0, (event.clientY - rect.top) / h))];
  }
  function startStroke(event) {
    board.drawing = true;
    board.current = { points: [pointFromEvent(event)], mode: panelRefs.boardEraser.checked ? 'eraser' : 'pen', color: panelRefs.boardColor.value, width: Number(panelRefs.boardWidth.value) || 3 };
    board.strokes.push(board.current);
    redrawBoard();
  }
  function moveStroke(event) {
    if (!board.drawing || !board.current) return;
    board.current.points.push(pointFromEvent(event));
    redrawBoard();
  }
  function endStroke() { board.drawing = false; board.current = null; }
  function undoStroke() {
    if (board.strokes.length) { board.strokes.pop(); redrawBoard(); saveBoard(); }
  }
  function clearBoard() {
    board.strokes = [];
    redrawBoard();
    return api('toolkit-board', { class_id: state.classId, action: 'clear', expected_revision: state.board ? state.board.revision : undefined })
      .then(function (data) { state.board = data; state.fetchedAt = Date.now(); notice('판서를 비웠습니다.'); });
  }
  function saveBoard() {
    return api('toolkit-board', { class_id: state.classId, action: 'save', strokes: board.strokes, expected_revision: state.board ? state.board.revision : undefined })
      .then(function (data) { state.board = data; state.fetchedAt = Date.now(); })
      .catch(function (error) { notice('판서를 저장하지 못했습니다: ' + (error.message || error), true); });
  }
  function redrawBoard() {
    var ctx = board.ctx, canvas = board.canvas;
    if (!ctx) return;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    board.strokes.forEach(function (stroke) {
      if (!stroke.points || !stroke.points.length) return;
      ctx.beginPath();
      ctx.strokeStyle = stroke.mode === 'eraser' ? '#ffffff' : (stroke.color || '#1f2937');
      ctx.lineWidth = (Number(stroke.width) || 3);
      ctx.lineCap = 'round';
      ctx.lineJoin = 'round';
      stroke.points.forEach(function (p, i) {
        var x = p[0] * canvas.width, y = p[1] * canvas.height;
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      });
      ctx.stroke();
    });
  }

  function scopeSection() {
    var box = el('section', null, { className: 'toolkit-section' });
    box.append(el('h3', '지원 범위'));
    var scopeShort = '집중 안내는 평가실·함께 탐구실 학생 화면에 선택한 페이지 범위대로 표시됩니다.';
    var scopeLong = '학생 게임 화면은 외부 도구를 생각쑥쑥 안에서 안전하게 분리해 열기 때문에 아직 연동되지 않았고, 선택 메뉴의 게임 항목도 비활성화되어 있습니다.';
    if (typeof helpNote === 'function') helpNote(box, scopeShort, scopeLong);
    else box.append(el('p', scopeShort + ' ' + scopeLong, { className: 'muted small' }));
    return box;
  }

  function renderRoster() {
    var list = panelRefs.roster;
    if (!list) return;
    list.replaceChildren();
    var roster = (state.picker && state.picker.roster) || [];
    if (!roster.length) { list.append(el('p', '활성 명단이 없습니다.', { className: 'muted small' })); return; }
    roster.forEach(function (member) {
      var row = el('div', null, { className: 'toolkit-roster-row' + (member.excluded ? ' excluded' : '') });
      row.append(el('span', member.number + ' · ' + member.name));
      row.append(button(member.excluded ? '다시 포함' : '제외', function () {
        return pickerAction(member.excluded ? 'include' : 'exclude', member.id);
      }, true));
      list.append(row);
    });
  }

  function renderPanel() {
    if (panelRefs.classLine) {
      panelRefs.classLine.textContent = '현재 학급: ' + (state.className || '(학급을 선택해 주세요)');
    }
    if (panelRefs.timerDisplay) {
      var left = liveSecondsLeft(state.timer, elapsed());
      var timerState = state.timer && state.timer.state;
      var timeUp = timerState === 'running' && left <= 0;
      panelRefs.timerDisplay.textContent = timerState === 'paused'
        ? '일시정지 · ' + formatClock(state.timer.remaining_seconds)
        : (timerState === 'running' ? (timeUp ? '시간 끝' : formatClock(left)) : idleTimerText());
      panelRefs.timerDisplay.className = 'toolkit-timer-display' + (timeUp ? ' done' : '');
    }
    if (panelRefs.focusStatus) {
      panelRefs.focusStatus.textContent = focusVisible(state.focus, elapsed())
        ? ('안내 중 · 남은 시간 ' + formatClock(Math.max(0, state.focus.seconds_left - elapsed() / 1000)))
        : '현재 안내 없음';
    }
    mountBoard();
    if (board.canvas && state.board && board.strokes.length === 0 && state.board.strokes && state.board.strokes.length) {
      board.strokes = state.board.strokes.slice();
      redrawBoard();
    }
    renderRoster();
  }

  var displayTimer = null;
  function startDisplayTick() {
    if (displayTimer || typeof setInterval !== 'function') return;
    // DOM-only refresh; intentionally performs no network or storage writes.
    displayTimer = setInterval(function () { renderPanel(); }, 1000);
  }

  function refresh() {
    var classIdNow = resolveClassId();
    state.classId = classIdNow;
    if (!classIdNow) {
      state.loaded = false;
      if (state.role === 'teacher') { if (panelRefs.classLine) panelRefs.classLine.textContent = '현재 학급: (학급을 선택해 주세요)'; renderRoster(); }
      return Promise.resolve();
    }
    return api('toolkit-state?class_id=' + encodeURIComponent(classIdNow)).then(function (data) {
      applyTeacherState(data);
      if (state.role === 'teacher') renderPanel();
      return data;
    });
  }

  function open() {
    if (!panelRefs.overlay) return Promise.resolve();
    panelRefs.overlay.hidden = false;
    state.shown = true;
    startDisplayTick();
    return refresh();
  }
  function close() {
    if (panelRefs.overlay) panelRefs.overlay.hidden = true;
    state.shown = false;
    if (displayTimer && typeof clearInterval === 'function') { clearInterval(displayTimer); displayTimer = null; }
  }
  function toggle() { return state.shown ? close() : open(); }

  // -- student guide receiver ----------------------------------------------

  var receiverRefs = {};
  var lastFocusKey = '';
  var lastViews = [];

  function mountStudentReceiver() {
    if (document.getElementById('toolkit-guide')) return;
    var overlay = el('div', null, { id: 'toolkit-guide', className: 'toolkit-guide', role: 'status' });
    overlay.hidden = true;
    var card = el('div', null, { className: 'toolkit-guide-card' });
    var title = el('p', '선생님 안내', { className: 'toolkit-guide-title' });
    var message = el('p', null, { className: 'toolkit-guide-message' });
    var count = el('p', null, { className: 'toolkit-guide-count muted' });
    card.append(title, message, count);
    overlay.append(card);
    document.body.append(overlay);

    var badge = el('div', null, { id: 'toolkit-student-badge', className: 'toolkit-student-badge' });
    badge.hidden = true;
    var badgeTimer = el('span', null, { className: 'toolkit-badge-timer' });
    var soundBtn = button('알림음 켜기', function () { toggleAudio(soundBtn); }, true);
    add(badge, badgeTimer, soundBtn);
    document.body.append(badge);

    receiverRefs = { overlay: overlay, message: message, count: count, badge: badge, badgeTimer: badgeTimer };
  }

  function toggleAudio(btn) {
    state.audioEnabled = !state.audioEnabled;
    btn.textContent = state.audioEnabled ? '알림음 끄기' : '알림음 켜기';
    if (state.audioEnabled) { try { state.audioCtx = state.audioCtx || new (window.AudioContext || window.webkitAudioContext)(); } catch (e) { /* optional */ } }
  }
  function chime() {
    if (!state.audioEnabled || !state.audioCtx) return; // never required for the guide to work
    try {
      var osc = state.audioCtx.createOscillator(), gain = state.audioCtx.createGain();
      osc.frequency.value = 880; gain.gain.value = 0.05;
      osc.connect(gain); gain.connect(state.audioCtx.destination);
      osc.start(); osc.stop(state.audioCtx.currentTime + 0.18);
    } catch (e) { /* audio is optional */ }
  }

  function renderReceiver(views) {
    var nowIso = views[0] && views[0].server_now;
    var elapsedMs = state.fetchedAt ? (Date.now() - state.fetchedAt) : 0;
    var currentScope = pageScope();
    var activeFocus = null, activeTimer = null;
    views.forEach(function (view) {
      if (focusVisible(view.focus, elapsedMs) && scopeMatches(view.focus.page_scope, currentScope)) activeFocus = view.focus;
      if (view.timer && view.timer.state === 'running' && liveSecondsLeft(view.timer, elapsedMs) > 0) activeTimer = view.timer;
      else if (view.timer && view.timer.state === 'paused') activeTimer = view.timer;
    });
    state.serverNow = nowIso || state.serverNow;

    if (receiverRefs.overlay) {
      receiverRefs.overlay.hidden = !activeFocus;
      if (activeFocus) {
        receiverRefs.message.textContent = activeFocus.message || '선생님의 안내에 집중해 주세요.';
        receiverRefs.count.textContent = '남은 시간 ' + formatClock(Math.max(0, activeFocus.seconds_left - elapsedMs / 1000));
        var key = (activeFocus.revision || 0) + ':' + (activeFocus.message || '');
        if (key !== lastFocusKey) { lastFocusKey = key; chime(); }
      } else {
        lastFocusKey = '';
      }
    }
    if (receiverRefs.badge) {
      var show = !!activeTimer;
      receiverRefs.badge.hidden = !show;
      if (show) {
        receiverRefs.badgeTimer.textContent = activeTimer.state === 'paused'
          ? '멈춤 ' + formatClock(activeTimer.remaining_seconds)
          : '남은 시간 ' + formatClock(liveSecondsLeft(activeTimer, elapsedMs));
      }
    }
  }

  // Signed-out state: only a 401 sets it, a successful fetch clears it, other errors leave it alone.
  var receiverSignedOut = false;
  var signedOutSkips = 0;
  var SIGNED_OUT_POLL_EVERY = 12; // safety net if the login signal is missed: ~1 request per 60s
  var receiverAsked = 0; // number of the newest request: a late 401 from an older one must not undo a newer answer

  function refreshReceiver() {
    var asked = ++receiverAsked;
    return api('toolkit-state').then(function (views) {
      receiverSignedOut = false;
      if (!Array.isArray(views)) views = views ? [views] : [];
      lastViews = views;
      state.fetchedAt = Date.now();
      renderReceiver(views);
      return views;
    }).catch(function (error) {
      if (error && error.status === 401 && asked === receiverAsked) receiverSignedOut = true;
      /* otherwise silent: session may not be ready yet */
    });
  }

  // Interval entry point: stay quiet while the tab is hidden or the student is signed out.
  function pollReceiver() {
    if (typeof document !== 'undefined' && document.hidden === true) return;
    if (receiverSignedOut) {
      signedOutSkips += 1;
      if (signedOutSkips < SIGNED_OUT_POLL_EVERY) return;
    }
    signedOutSkips = 0;
    refreshReceiver();
  }

  var receiverTimer = null;
  var receiverTick = null;
  var receiverVisibilityBound = false;
  function startReceiver() {
    mountStudentReceiver();
    refreshReceiver();
    if (!receiverVisibilityBound && typeof document !== 'undefined' && document.addEventListener) {
      receiverVisibilityBound = true;
      document.addEventListener('visibilitychange', function () {
        if (document.hidden) return;
        signedOutSkips = 0;
        refreshReceiver();
      });
    }
    if (!receiverTimer && typeof setInterval === 'function') {
      receiverTimer = setInterval(pollReceiver, FOCUS_POLL_MS);
    }
    if (!receiverTick && typeof setInterval === 'function') {
      // DOM-only countdown; never writes to the server.
      receiverTick = setInterval(function () { renderReceiver(lastViews); }, 1000);
    }
  }

  // -- bootstrap ------------------------------------------------------------

  // Confirm an authenticated teacher before mounting any teacher-only control.
  function probeTeacher() {
    return api('session').then(function (actor) {
      return !!(actor && actor.role === 'teacher');
    }).catch(function () { return false; });
  }

  function init() {
    try {
      if (state.role === 'student') { startReceiver(); return Promise.resolve(false); }
      return probeTeacher().then(function (isTeacher) {
        if (!isTeacher || state.role === 'student') return false;
        state.role = 'teacher';
        mountTeacherPanel();
        refresh();
        if (typeof setInterval === 'function') setInterval(function () { if (state.shown) refresh(); }, POLL_MS);
        return true;
      });
    } catch (error) { return Promise.resolve(false); /* never break the host page */ }
  }

  var T = {
    isStudent: state.role === 'student',
    state: state,
    liveSecondsLeft: liveSecondsLeft,
    focusVisible: focusVisible,
    formatClock: formatClock,
    scopeMatches: scopeMatches,
    pageScope: pageScope,
    resolveClassId: resolveClassId,
    refresh: refresh,
    refreshReceiver: refreshReceiver,
    renderReceiver: renderReceiver,
    open: open,
    close: close,
    toggle: toggle,
    _init: init,
    ready: null,
  };
  try { window.EssayToolkit = T; } catch (e) { /* no window in some hosts */ }

  if (typeof document !== 'undefined' && document.body) {
    if (document.readyState === 'loading' && document.addEventListener) {
      document.addEventListener('DOMContentLoaded', function () { T.ready = Promise.resolve(init()); });
    } else {
      T.ready = Promise.resolve(init());
    }
  } else {
    T.ready = Promise.resolve(false);
  }
})();
