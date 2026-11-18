'use strict';
// A13 paper-card scan for an authorized class/activity. Student cards carry
// opaque server-minted tokens (SHA-256 only on the server). A scan is kept in
// this tab until the teacher confirms it; only then is the answer saved and the
// token consumed. No OCR, no handwriting recognition, no external upload.
(function () {
  const core = window.PaperCardCore;
  const $ = id => document.getElementById(id);
  const cardsBox = $('cards');
  const pendingBox = $('pending');
  const resultsBox = $('results');
  const video = $('camera');
  const STORAGE_KEY = 'thinkgrow.paperCardScan.v1';

  const state = {
    session: null,
    printable: [],
    answerCards: [],
    pending: [],
    currentStudent: null,
    stream: null,
    detector: null,
    scanning: false,
    timer: null,
    lastRaw: '',
    lastAt: 0,
    busy: false
  };

  function setStatus(id, message, tone) {
    const node = $(id);
    if (!node) return;
    node.textContent = message || '';
    node.dataset.tone = tone || '';
  }
  function nowLabel(value) {
    return value ? new Date(value).toLocaleString('ko-KR') : '—';
  }
  function uid() {
    return (typeof crypto !== 'undefined' && crypto.randomUUID)
      ? crypto.randomUUID() : 'scan-' + Date.now() + '-' + Math.random().toString(36).slice(2);
  }

  async function api(path, body) {
    const options = body === undefined
      ? { cache: 'no-store', credentials: 'same-origin' }
      : {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body)
      };
    const response = await fetch(path, options);
    let data = {};
    try { data = await response.json(); } catch (error) { data = {}; }
    if (!response.ok) {
      const failure = Error(data.error || '요청을 완료하지 못했습니다.');
      failure.status = response.status;
      failure.code = data.code || '';
      throw failure;
    }
    return data;
  }

  // ------------------------------------------------------- tab-only retention
  function persist() {
    try {
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify({
        session_id: state.session ? state.session.id : '',
        printable: state.printable,
        answerCards: state.answerCards,
        pending: state.pending,
        currentStudent: state.currentStudent
      }));
    } catch (error) { /* private mode: keep working in memory */ }
  }

  function restoreLocal() {
    try {
      const value = JSON.parse(sessionStorage.getItem(STORAGE_KEY) || 'null');
      return value && typeof value === 'object' ? value : null;
    } catch (error) { return null; }
  }

  function clearLocal() {
    try { sessionStorage.removeItem(STORAGE_KEY); } catch (error) { /* ignore */ }
  }

  // -------------------------------------------------------------- class setup
  async function loadClasses() {
    const select = $('scan-class');
    select.replaceChildren(Object.assign(document.createElement('option'), {
      value: '', textContent: '학급을 불러오는 중…' }));
    try {
      const rows = await api('/api/essay/classes');
      const list = Array.isArray(rows) ? rows : (rows.classes || []);
      select.replaceChildren();
      if (!list.length) {
        select.append(Object.assign(document.createElement('option'), {
          value: '', textContent: '담당 학급이 없습니다' }));
        setStatus('session-status', '교사 화면에서 학급을 먼저 만들어 주세요.', 'error');
        return;
      }
      select.append(Object.assign(document.createElement('option'), {
        value: '', textContent: '학급을 선택하세요' }));
      for (const row of list) {
        select.append(Object.assign(document.createElement('option'), {
          value: row.id, textContent: row.name || row.id }));
      }
      if (list.length === 1) {
        select.value = list[0].id;
        await loadActivities();
      }
    } catch (error) {
      setStatus('session-status', error.message, 'error');
    }
  }

  async function loadActivities() {
    const classId = $('scan-class').value;
    const select = $('scan-activity');
    select.replaceChildren(Object.assign(document.createElement('option'), {
      value: '', textContent: '활동 연결 안 함(수업 이름만 사용)' }));
    if (!classId) return;
    try {
      const rows = await api('/api/essay/assignments');
      const list = (Array.isArray(rows) ? rows : (rows.assignments || []))
        .filter(row => row && row.class_id === classId);
      for (const row of list) {
        select.append(Object.assign(document.createElement('option'), {
          value: row.id,
          textContent: (row.title || row.problem_title || row.id) + (row.state ? ` · ${row.state}` : '')
        }));
      }
      if (!list.length) {
        select.append(Object.assign(document.createElement('option'), {
          value: '', textContent: '연결할 활동이 없습니다' }));
      }
    } catch (error) {
      setStatus('session-status', '활동 목록을 불러오지 못했습니다: ' + error.message, 'error');
    }
  }

  // ------------------------------------------------------------------ cards
  function drawQr(holder, text) {
    holder.replaceChildren();
    try {
      new QRCode(holder, {
        text,
        width: 128,
        height: 128,
        correctLevel: QRCode.CorrectLevel.M
      });
    } catch (error) {
      const failed = document.createElement('p');
      failed.className = 'meta';
      failed.textContent = 'QR 생성 실패';
      holder.append(failed);
    }
  }

  function addCard(label, kindLabel, payload) {
    const card = document.createElement('div');
    card.className = 'paper-card';
    const title = document.createElement('p');
    title.className = 'label';
    title.textContent = label;
    const qr = document.createElement('div');
    qr.className = 'qr';
    const meta = document.createElement('p');
    meta.className = 'meta';
    meta.textContent = kindLabel;
    card.append(title, qr, meta);
    drawQr(qr, core.encodePayload(payload));
    cardsBox.append(card);
  }

  function renderCards() {
    cardsBox.replaceChildren();
    for (const item of state.printable) {
      addCard(item.student_name || '학생 카드', '학생 카드 · 일회용 토큰', item.payload);
    }
    for (const item of state.answerCards) {
      addCard('답 ' + item.answer, '답 카드 · 여러 학생 공용', item.payload);
    }
    $('print-cards').disabled = !state.printable.length && !state.answerCards.length;
  }

  function generateAnswerCards() {
    const values = $('answer-values').value.split(',').map(value => value.trim()).filter(Boolean);
    if (!values.length) {
      setStatus('session-status', '답 카드 값을 한 개 이상 입력해 주세요.', 'error');
      return;
    }
    try {
      state.answerCards = values.slice(0, 12).map(value => ({
        answer: value, payload: core.makeAnswerPayload(value)
      }));
      renderCards();
      persist();
      setStatus('session-status', '답 카드 ' + state.answerCards.length + '장을 만들었습니다.', 'ok');
    } catch (error) {
      setStatus('session-status', error.message, 'error');
    }
  }

  function renderSession() {
    const session = state.session;
    if (!session) {
      $('session-note').textContent = '학급과 활동을 선택한 뒤 수업 세션을 만들면 학생별 일회용 카드가 발급됩니다.';
      return;
    }
    $('session-note').textContent = `${session.title || '종이 카드 응답'} · 카드 ${session.card_count}장 · `
      + `확인 ${session.confirmed_count}건 · 사용 ${session.used_count}장`;
    setStatus('session-status', '수업 세션이 연결되었습니다. 카드를 인쇄해 학생에게 나눠 주세요.', 'ok');
  }

  async function createSession() {
    const classId = $('scan-class').value;
    if (!classId) {
      setStatus('session-status', '먼저 학급을 선택해 주세요.', 'error');
      return;
    }
    const body = {
      class_id: classId,
      assignment_id: $('scan-activity').value || null,
      title: $('activity-name').value.trim() || null
    };
    $('create-session').disabled = true;
    setStatus('session-status', '학생별 일회용 카드를 발급하는 중입니다…', '');
    try {
      const data = await api('/api/essay/paper-card-session-create', body);
      state.session = data.session;
      state.printable = data.cards || [];
      state.pending = [];
      state.currentStudent = null;
      if (!state.answerCards.length) generateAnswerCards();
      renderCards();
      renderSession();
      renderCurrentStudent();
      renderPending();
      renderResults();
      persist();
      setStatus('session-status', `카드 ${state.printable.length}장을 발급했습니다. `
        + '토큰은 이 탭에서만 다시 볼 수 있으니 지금 인쇄해 주세요.', 'ok');
    } catch (error) {
      setStatus('session-status', error.message, 'error');
    } finally {
      $('create-session').disabled = false;
    }
  }

  async function loadSession(sessionId) {
    const data = await api('/api/essay/paper-card-session?id=' + encodeURIComponent(sessionId));
    state.session = data;
    return data;
  }

  // ---------------------------------------------------------------- scanning
  async function handleRaw(raw, source) {
    const value = String(raw || '');
    if (source === '카메라') {
      const now = Date.now();
      if (value === state.lastRaw && now - state.lastAt < 2000) return;
      state.lastRaw = value;
      state.lastAt = now;
    }
    const parsed = core.parsePayload(value);
    if (!parsed.ok) {
      setStatus('scan-status', parsed.error + ' 잘못 읽은 카드일 수 있으니 다시 확인해 주세요.', 'error');
      return;
    }
    if (parsed.value.kind === 'student') {
      if (!state.session) {
        setStatus('scan-status', '먼저 1단계에서 수업 세션을 만들어 주세요.', 'error');
        return;
      }
      if (!parsed.value.token) {
        setStatus('scan-status', '예전 이름 카드는 서버에서 확인할 수 없습니다. 새 학생 카드를 인쇄해 주세요.', 'error');
        return;
      }
      try {
        const resolved = await api('/api/essay/paper-card-resolve', {
          session_id: state.session.id, token: parsed.value.token
        });
        state.currentStudent = {
          student_id: resolved.student_id, student_name: resolved.student_name,
          token: parsed.value.token
        };
        renderCurrentStudent();
        persist();
        setStatus('scan-status', '학생 카드 ' + resolved.student_name
          + '을(를) 읽었습니다. 이제 답 카드를 읽으세요.', 'ok');
      } catch (error) {
        state.currentStudent = null;
        renderCurrentStudent();
        persist();
        warnResolve(error);
      }
      return;
    }
    if (!state.currentStudent) {
      setStatus('scan-status', '답 카드보다 학생 카드를 먼저 읽어 주세요.', 'error');
      return;
    }
    const record = {
      id: uid(),
      token: state.currentStudent.token,
      student_id: state.currentStudent.student_id,
      student_name: state.currentStudent.student_name,
      answer: parsed.value.answer,
      source,
      at: new Date().toISOString(),
      duplicate: false,
      warning: ''
    };
    const seen = state.pending.concat((state.session && state.session.responses) || []);
    record.duplicate = seen.some(item => item.student_id === record.student_id
      && item.answer === record.answer);
    if (record.duplicate) record.warning = '중복 가능 · 확인 필요';
    state.pending.push(record);
    // A student card is one answer card; the next answer needs the student card
    // again so a misread cannot silently attach two answers to one student.
    state.currentStudent = null;
    renderCurrentStudent();
    renderPending();
    persist();
    setStatus('scan-status', '스캔 1건이 확인 대기에 추가되었습니다. 아래에서 교사가 확인해 주세요.', 'ok');
  }

  function warnResolve(error) {
    let message = error.message;
    if (error.code === 'PAPER_CARD_OTHER_CLASS') {
      message = '다른 학급·수업의 카드입니다. 이 수업 카드인지 확인해 주세요. 결과에 반영하지 않았습니다.';
    } else if (error.code === 'PAPER_CARD_TOKEN_USED') {
      message = '이미 사용한 학생 카드입니다. 같은 카드로 다시 답할 수 없습니다.';
    } else if (error.code === 'PAPER_CARD_TOKEN_UNKNOWN') {
      message = '알 수 없는 카드입니다(잘못 읽음 가능). 카드를 다시 읽거나 수동 입력을 확인해 주세요.';
    }
    setStatus('scan-status', message, 'error');
  }

  // ------------------------------------------------------------ QR detector
  // Browsers with BarcodeDetector use it as before. Others load the bundled
  // polyfill (same origin, including its .wasm) only when scanning is first used.
  const POLYFILL_URL = 'vendor/barcode-detector/polyfill.js';
  const WASM_URL = 'vendor/barcode-detector/zxing_reader.wasm';
  let detectorPromise = null;

  function loadPolyfillScript() {
    return new Promise((resolve, reject) => {
      const tag = document.createElement('script');
      tag.src = new URL(POLYFILL_URL, location.href).href;
      tag.onload = () => resolve();
      tag.onerror = () => reject(new Error('polyfill load failed'));
      document.head.appendChild(tag);
    });
  }

  function ensureQrDetector() {
    if (typeof BarcodeDetector === 'function') return Promise.resolve(BarcodeDetector);
    if (!detectorPromise) {
      detectorPromise = (async () => {
        try {
          await loadPolyfillScript();
          if (typeof BarcodeDetector !== 'function' || !window.BarcodeDetectionAPI
            || typeof window.BarcodeDetectionAPI.prepareZXingModule !== 'function') return null;
          // Must run before the first detect(): the default fetches the wasm from a CDN.
          window.BarcodeDetectionAPI.prepareZXingModule({ overrides: {
            locateFile: (path, prefix) => path.endsWith('.wasm')
              ? new URL(WASM_URL, location.href).href : prefix + path } });
          return BarcodeDetector;
        } catch (error) {
          return null;
        }
      })();
    }
    return detectorPromise.then(ctor => {
      if (!ctor) detectorPromise = null;
      return ctor;
    });
  }

  async function getDetector() {
    if (state.detector) return state.detector;
    const needsLoad = typeof BarcodeDetector !== 'function';
    if (needsLoad) setStatus('scan-status', 'QR 인식 준비 중…', '');
    const Ctor = await ensureQrDetector();
    if (!Ctor) {
      setStatus('scan-status', '이 기기에서 QR 인식을 준비하지 못했습니다. 카드 번호를 직접 입력해 주세요.', 'error');
      return null;
    }
    state.detector = new Ctor({ formats: ['qr_code'] });
    return state.detector;
  }

  async function startCamera() {
    if (state.scanning) return;
    if (!navigator.mediaDevices || typeof navigator.mediaDevices.getUserMedia !== 'function') {
      setStatus('scan-status', '이 브라우저에서는 카메라를 사용할 수 없습니다. 수동 입력을 사용해 주세요.', 'error');
      return;
    }
    try {
      if (!await getDetector()) return;
      state.stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' } },
        audio: false
      });
      video.srcObject = state.stream;
      video.hidden = false;
      await video.play();
      state.scanning = true;
      $('start-camera').disabled = true;
      $('stop-camera').disabled = false;
      setStatus('scan-status', '카메라를 켰습니다. 카드의 QR을 화면에 비춰 주세요.', 'ok');
      scanLoop();
    } catch (error) {
      stopCamera();
      setStatus('scan-status', '카메라를 시작하지 못했습니다: ' + (error.message || '권한을 확인해 주세요.'), 'error');
    }
  }

  async function scanLoop() {
    if (!state.scanning) return;
    try {
      if (video.readyState >= 2) {
        const codes = await state.detector.detect(video);
        for (const code of codes) await handleRaw(code.rawValue, '카메라');
      }
    } catch (error) {
      setStatus('scan-status', '카메라 인식 중 오류가 발생했습니다. 카메라를 다시 시작해 주세요.', 'error');
      stopCamera();
      return;
    }
    state.timer = setTimeout(scanLoop, 400);
  }

  function stopCamera() {
    state.scanning = false;
    if (state.timer) clearTimeout(state.timer);
    state.timer = null;
    if (state.stream) state.stream.getTracks().forEach(track => track.stop());
    state.stream = null;
    video.srcObject = null;
    video.hidden = true;
    $('start-camera').disabled = false;
    $('stop-camera').disabled = true;
  }

  async function readImage(file) {
    if (!file) return;
    try {
      if (!await getDetector()) return;
      const bitmap = await createImageBitmap(file);
      const codes = await state.detector.detect(bitmap);
      bitmap.close?.();
      if (!codes.length) {
        setStatus('scan-status', '이미지에서 QR을 찾지 못했습니다. 더 선명한 사진을 쓰거나 수동 입력을 사용해 주세요.', 'error');
        return;
      }
      for (const code of codes) await handleRaw(code.rawValue, '이미지');
    } catch (error) {
      setStatus('scan-status', '이미지를 읽지 못했습니다: ' + (error.message || '다른 사진으로 시도해 주세요.'), 'error');
    }
  }

  async function readManual() {
    const lines = $('manual-input').value.split(/\r?\n/).map(line => line.trim()).filter(Boolean);
    if (!lines.length) {
      setStatus('scan-status', '붙여넣은 QR 내용이 없습니다.', 'error');
      return;
    }
    if (state.busy) return;
    state.busy = true;
    try {
      for (const line of lines) await handleRaw(line, '수동 입력');
      $('manual-input').value = '';
    } finally {
      state.busy = false;
    }
  }

  // ---------------------------------------------------------- confirmation
  function renderCurrentStudent() {
    const box = $('current-student');
    if (!state.currentStudent) {
      box.hidden = true;
      box.replaceChildren();
      return;
    }
    box.hidden = false;
    box.replaceChildren();
    const label = document.createElement('span');
    label.textContent = '현재 학생 카드: ';
    const name = document.createElement('strong');
    name.textContent = state.currentStudent.student_name;
    const clear = document.createElement('button');
    clear.type = 'button';
    clear.textContent = '학생 카드 해제';
    clear.style.marginLeft = '.6rem';
    clear.addEventListener('click', () => {
      state.currentStudent = null;
      renderCurrentStudent();
      persist();
      setStatus('scan-status', '학생 카드를 해제했습니다. 다음 학생 카드를 먼저 읽어 주세요.', '');
    });
    box.append(label, name, clear);
  }

  function renderPending() {
    pendingBox.replaceChildren();
    if (!state.pending.length) {
      const empty = document.createElement('p');
      empty.className = 'muted';
      empty.textContent = '확인 대기 중인 스캔이 없습니다. 확인 전 스캔은 아직 서버에 저장되지 않았습니다.';
      pendingBox.append(empty);
      setStatus('confirm-status', '');
      return;
    }
    setStatus('confirm-status', state.pending.length + '건이 교사 확인을 기다리고 있습니다. 확인해야 서버에 저장됩니다.');
    state.pending.forEach(record => {
      const row = document.createElement('div');
      row.className = 'pending';
      const tag = document.createElement('span');
      tag.className = 'tag';
      tag.textContent = record.error ? '확인 실패 · 다시 시도'
        : record.warning ? record.warning : '확인 대기';
      const line = document.createElement('p');
      line.prepend(tag);
      line.append(' ' + (record.student_name || record.student_id) + ' → ' + record.answer);
      const meta = document.createElement('p');
      meta.className = 'muted';
      meta.textContent = record.source + ' · ' + nowLabel(record.at)
        + (record.error ? ' · ' + record.error : '');
      const actions = document.createElement('div');
      actions.className = 'row';
      const confirm = document.createElement('button');
      confirm.type = 'button';
      confirm.className = 'primary';
      confirm.textContent = '확인';
      confirm.disabled = Boolean(record.confirming);
      confirm.addEventListener('click', () => confirmRecord(record.id));
      const reject = document.createElement('button');
      reject.type = 'button';
      reject.textContent = '취소';
      reject.disabled = Boolean(record.confirming);
      reject.addEventListener('click', () => rejectRecord(record.id));
      actions.append(confirm, reject);
      row.append(line, meta, actions);
      pendingBox.append(row);
    });
  }

  async function confirmRecord(id) {
    const index = state.pending.findIndex(item => item.id === id);
    if (index < 0 || state.pending[index].confirming) return;
    const record = state.pending[index];
    if (!state.session) {
      setStatus('confirm-status', '수업 세션이 없습니다. 1단계에서 다시 연결해 주세요.', 'error');
      return;
    }
    record.confirming = true;
    record.error = '';
    renderPending();
    try {
      const data = await api('/api/essay/paper-card-confirm', {
        session_id: state.session.id,
        token: record.token,
        answer: record.answer,
        idempotency_key: record.idempotency_key || uid()
      });
      state.pending.splice(index, 1);
      if (data.session) state.session = { ...data.session,
        cards: state.session ? state.session.cards : [] };
      else await loadSession(state.session.id);
      state.currentStudent = null;
      renderCurrentStudent();
      renderPending();
      renderResults();
      renderSession();
      persist();
      setStatus('confirm-status', data.duplicate
        ? '이미 확인된 스캔입니다. 기존 결과를 표시합니다.'
        : '1건을 서버에 저장했습니다. 학생 카드는 사용 처리되었습니다.', 'ok');
    } catch (error) {
      record.confirming = false;
      record.error = error.message;
      if (error.code === 'PAPER_CARD_TOKEN_USED') record.warning = '이미 사용한 카드';
      else if (error.code === 'PAPER_CARD_OTHER_CLASS') record.warning = '다른 학급 카드';
      else if (error.code === 'PAPER_CARD_TOKEN_UNKNOWN') record.warning = '잘못 읽은 카드';
      renderPending();
      persist();
      setStatus('confirm-status', error.message, 'error');
    }
  }

  function rejectRecord(id) {
    const index = state.pending.findIndex(item => item.id === id);
    if (index < 0) return;
    state.pending.splice(index, 1);
    renderPending();
    persist();
    setStatus('confirm-status', '1건을 취소했습니다. 결과에는 반영되지 않았습니다.', '');
  }

  // ------------------------------------------------------- teacher checklist
  // A13: the app cannot verify the camera, printer, print scale or card stock.
  // A teacher must acknowledge the physical checks before results leave the tab.
  const CHECKLIST_IDS = ['check-physical', 'check-duplicates', 'check-no-hardware', 'check-not-official'];
  function checklistComplete() {
    return CHECKLIST_IDS.every(id => {
      const box = $(id);
      return !!(box && box.checked);
    });
  }
  function syncChecklist() {
    const responses = (state.session && state.session.responses) || [];
    const complete = checklistComplete();
    $('export-csv').disabled = !(complete && responses.length > 0);
    const note = $('checklist-status');
    if (!note) return;
    note.dataset.tone = complete ? 'ok' : '';
    note.textContent = !complete
      ? '체크리스트 4개 항목을 모두 확인해야 CSV로 저장할 수 있습니다.'
      : (responses.length ? '체크리스트를 확인했습니다. CSV로 저장할 수 있습니다.'
        : '체크리스트를 확인했습니다. 확인된 결과가 생기면 CSV로 저장할 수 있습니다.');
  }

  // ----------------------------------------------------------------- results
  function renderResults() {
    resultsBox.replaceChildren();
    const session = state.session;
    const responses = (session && session.responses) || [];
    syncChecklist();
    if (!responses.length) {
      setStatus('result-status', '확인된 스캔이 없습니다. 교사가 확인한 스캔만 표시됩니다.');
      return;
    }
    const counts = session.counts || {};
    setStatus('result-status', '확인 ' + responses.length + '건 · 학생 카드 '
      + (session.used_count || 0) + '장 사용');
    const choiceRow = document.createElement('p');
    choiceRow.className = 'muted';
    choiceRow.textContent = '답별 집계: ' + Object.keys(counts).sort()
      .map(answer => answer + ' ' + counts[answer] + '건').join(' · ');
    resultsBox.append(choiceRow);
    const wrap = document.createElement('div');
    wrap.className = 'table-wrap';
    const table = document.createElement('table');
    const thead = document.createElement('thead');
    const head = document.createElement('tr');
    ['학생', '확인된 답', '확인 시각'].forEach(label => {
      const th = document.createElement('th');
      th.textContent = label;
      head.append(th);
    });
    thead.append(head);
    const tbody = document.createElement('tbody');
    responses.forEach(item => {
      const tr = document.createElement('tr');
      [item.student_name || item.student_id, item.answer, nowLabel(item.confirmed_at)]
        .forEach(value => {
          const td = document.createElement('td');
          td.textContent = value;
          tr.append(td);
        });
      tbody.append(tr);
    });
    table.append(thead, tbody);
    wrap.append(table);
    resultsBox.append(wrap);
    resultsBox.append(el('p', '이 결과는 교사 확인을 거쳐 서버에 저장된 스캔만 포함합니다. '
      + '원본 카드와 대조하기 전에는 공식 기록으로 사용하지 마세요.', 'muted'));
  }

  function el(tag, text, className) {
    const node = document.createElement(tag);
    node.textContent = text;
    if (className) node.className = className;
    return node;
  }

  function exportCsv() {
    const responses = (state.session && state.session.responses) || [];
    if (!responses.length) return;
    if (!checklistComplete()) {
      setStatus('result-status', '교사 확인 체크리스트 4개 항목을 먼저 확인해 주세요.', 'error');
      return;
    }
    const escape = value => '"' + String(value == null ? '' : value).replace(/"/g, '""') + '"';
    const rows = [['student_name', 'student_id', 'answer', 'confirmed_at']];
    responses.forEach(item => rows.push([
      item.student_name || '', item.student_id || '', item.answer || '', item.confirmed_at || ''
    ]));
    const csv = '\ufeff' + rows.map(row => row.map(escape).join(',')).join('\r\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    const stamp = new Date().toISOString().slice(0, 16).replace(/[-:T]/g, '');
    link.href = url;
    link.download = 'paper-card-results-' + stamp + '.csv';
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    setStatus('result-status', 'CSV를 이 기기에 저장했습니다. 서버로 전송되지 않았습니다.', 'ok');
  }

  function clearPending() {
    if (!state.pending.length) {
      setStatus('confirm-status', '확인 대기 중인 스캔이 없습니다.', '');
      return;
    }
    if (!confirm('확인 대기 스캔을 모두 비울까요? 이미 서버에 저장된 결과는 지워지지 않습니다.')) return;
    state.pending = [];
    state.currentStudent = null;
    renderCurrentStudent();
    renderPending();
    persist();
    setStatus('confirm-status', '확인 대기 스캔을 비웠습니다. 서버 결과는 유지됩니다.', '');
  }

  // ------------------------------------------------------------------ wiring
  $('scan-class').addEventListener('change', loadActivities);
  $('create-session').addEventListener('click', createSession);
  $('generate-answers').addEventListener('click', generateAnswerCards);
  $('print-cards').addEventListener('click', () => {
    if (!state.printable.length && !state.answerCards.length) {
      setStatus('session-status', '먼저 카드를 만들어 주세요.', 'error');
      return;
    }
    window.print();
  });
  $('clear-cards').addEventListener('click', () => {
    cardsBox.replaceChildren();
    state.printable = [];
    state.answerCards = [];
    persist();
    setStatus('session-status', '화면의 카드를 지웠습니다. 서버 세션과 확인된 결과는 유지됩니다.', '');
  });
  $('start-camera').addEventListener('click', startCamera);
  $('stop-camera').addEventListener('click', () => {
    stopCamera();
    setStatus('scan-status', '카메라를 껐습니다. 수동 입력을 계속 사용할 수 있습니다.', '');
  });
  $('card-image').addEventListener('change', event => readImage(event.target.files[0]));
  $('manual-read').addEventListener('click', readManual);
  $('refresh-session').addEventListener('click', async () => {
    if (!state.session) {
      setStatus('result-status', '먼저 수업 세션을 연결해 주세요.', 'error');
      return;
    }
    try {
      await loadSession(state.session.id);
      renderResults();
      renderSession();
      setStatus('result-status', '서버의 확인된 결과를 다시 불러왔습니다.', 'ok');
    } catch (error) {
      setStatus('result-status', error.message, 'error');
    }
  });
  $('export-csv').addEventListener('click', exportCsv);
  CHECKLIST_IDS.forEach(id => {
    const box = $(id);
    if (box) box.addEventListener('change', syncChecklist);
  });
  $('clear-pending').addEventListener('click', clearPending);
  window.addEventListener('beforeunload', stopCamera);

  async function boot() {
    $('support-note').textContent = '카메라 또는 이미지 파일로 카드 QR을 읽을 수 있습니다. 읽지 못하면 카드 번호를 직접 입력해 주세요.';

    const saved = restoreLocal();
    await loadClasses();
    if (saved && saved.session_id) {
      try {
        await loadSession(saved.session_id);
        if (saved.printable) state.printable = saved.printable;
        if (saved.answerCards) state.answerCards = saved.answerCards;
        if (saved.currentStudent) state.currentStudent = saved.currentStudent;
        if (Array.isArray(saved.pending)) state.pending = saved.pending;
        renderCards();
        renderSession();
        renderCurrentStudent();
        renderPending();
        renderResults();
        setStatus('session-status', '최근 수업 세션을 다시 연결했습니다. 토큰은 이 탭에 남아 있을 때만 인쇄할 수 있습니다.', 'ok');
      } catch (error) {
        clearLocal();
        state.session = null;
        setStatus('session-status', '최근 세션을 다시 연결하지 못했습니다: ' + error.message, 'error');
      }
    }
    renderCards();
    renderSession();
    renderCurrentStudent();
    renderPending();
    renderResults();
  }

  boot();
})();
