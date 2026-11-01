// -----------------------------------------------------------------------------
// Think Grow 3.0 Stage 3 Client Module: Diverse Expressions
// W12 (Answer Media), W13 (Touch Drawing), W14 (Selective STT/OCR),
// W15 (Support Profiles), W17 (Feedback Extensions), W19 (Peer Reviews)
// -----------------------------------------------------------------------------

// -----------------------------------------------------------------------------
// W13: Touch Drawing & Vector Shapes Component
// -----------------------------------------------------------------------------
function renderTouchCanvas(parent, assignmentId, onMediaAttached) {
  const cardBox = card(parent, '🎨 그림·도형으로 생각 표현하기 (W13)');
  cardBox.className = 'card touch-canvas-card';

  const desc = el('p', '손가락이나 펜으로 그림을 그려 내 생각을 표현할 수 있어요. 그림은 생각을 돕는 자료이며 자동 채점되지 않습니다.', { style: 'color: #555; font-size: 0.95rem; margin-bottom: 8px;' });
  cardBox.append(desc);

  // Responsive drawing canvas
  const canvasWrap = el('div', null, { className: 'canvas-wrapper', style: 'border: 2px solid #ccc; border-radius: 8px; overflow: hidden; background: white; margin-bottom: 10px; touch-action: none; position: relative;' });
  const canvas = el('canvas', null, { width: 760, height: 420, style: 'width: 100%; height: auto; display: block; background: #ffffff;' });
  canvasWrap.append(canvas);
  cardBox.append(canvasWrap);

  const ctx = canvas.getContext('2d');
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';

  let currentMode = 'pen'; // 'pen', 'eraser', 'line', 'rect', 'circle'
  let currentColor = '#000000';
  let currentWidth = 3;
  let isDrawing = false;
  let startX = 0, startY = 0;

  let strokes = []; // Vector stroke data for editable persistence
  let undoStack = [];
  let redoStack = [];

  function saveSnapshot() {
    undoStack.push(canvas.toDataURL());
    if (undoStack.length > 25) undoStack.shift();
    redoStack = [];
  }

  function getCanvasCoords(e) {
    const rect = canvas.getBoundingClientRect();
    const scaleX = canvas.width / rect.width;
    const scaleY = canvas.height / rect.height;
    const clientX = e.touches ? e.touches[0].clientX : e.clientX;
    const clientY = e.touches ? e.touches[0].clientY : e.clientY;
    return {
      x: (clientX - rect.left) * scaleX,
      y: (clientY - rect.top) * scaleY
    };
  }

  function startAction(e) {
    e.preventDefault();
    isDrawing = true;
    const pos = getCanvasCoords(e);
    startX = pos.x;
    startY = pos.y;
    saveSnapshot();

    if (currentMode === 'pen' || currentMode === 'eraser') {
      ctx.beginPath();
      ctx.moveTo(startX, startY);
      ctx.strokeStyle = currentMode === 'eraser' ? '#ffffff' : currentColor;
      ctx.lineWidth = currentMode === 'eraser' ? currentWidth * 4 : currentWidth;
      strokes.push({ tool: currentMode, color: ctx.strokeStyle, width: ctx.lineWidth, points: [{ x: startX, y: startY }] });
    }
  }

  function moveAction(e) {
    if (!isDrawing) return;
    e.preventDefault();
    const pos = getCanvasCoords(e);

    if (currentMode === 'pen' || currentMode === 'eraser') {
      ctx.lineTo(pos.x, pos.y);
      ctx.stroke();
      if (strokes.length > 0) {
        strokes[strokes.length - 1].points.push({ x: pos.x, y: pos.y });
      }
    } else {
      // Shape preview: restore snapshot then draw shape
      if (undoStack.length > 0) {
        const img = new Image();
        img.src = undoStack[undoStack.length - 1];
        img.onload = () => {
          ctx.clearRect(0, 0, canvas.width, canvas.height);
          ctx.drawImage(img, 0, 0);
          drawShape(pos.x, pos.y);
        };
      }
    }
  }

  function drawShape(endX, endY) {
    ctx.beginPath();
    ctx.strokeStyle = currentColor;
    ctx.lineWidth = currentWidth;
    if (currentMode === 'line') {
      ctx.moveTo(startX, startY);
      ctx.lineTo(endX, endY);
      ctx.stroke();
    } else if (currentMode === 'rect') {
      ctx.strokeRect(startX, startY, endX - startX, endY - startY);
    } else if (currentMode === 'circle') {
      const radius = Math.hypot(endX - startX, endY - startY);
      ctx.arc(startX, startY, radius, 0, 2 * Math.PI);
      ctx.stroke();
    }
  }

  function endAction(e) {
    if (!isDrawing) return;
    isDrawing = false;
    if (currentMode !== 'pen' && currentMode !== 'eraser') {
      const pos = e.changedTouches ? getCanvasCoords(e.changedTouches[0]) : getCanvasCoords(e);
      drawShape(pos.x, pos.y);
      strokes.push({ tool: currentMode, color: currentColor, width: currentWidth, start: { x: startX, y: startY }, end: { x: pos.x, y: pos.y } });
    }
    // Auto-save local draft
    saveDraftLocal();
  }

  canvas.addEventListener('mousedown', startAction);
  canvas.addEventListener('mousemove', moveAction);
  canvas.addEventListener('mouseup', endAction);
  canvas.addEventListener('mouseleave', () => { isDrawing = false; });

  canvas.addEventListener('touchstart', startAction, { passive: false });
  canvas.addEventListener('touchmove', moveAction, { passive: false });
  canvas.addEventListener('touchend', endAction, { passive: false });

  // Toolbar
  const toolbar = el('div', null, { className: 'canvas-toolbar', style: 'display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-bottom: 12px;' });

  const penBtn = button('✏️ 펜', () => { currentMode = 'pen'; updateActive(); }, true);
  const eraserBtn = button('🧹 지우개', () => { currentMode = 'eraser'; updateActive(); }, true);
  const lineBtn = button('📏 직선', () => { currentMode = 'line'; updateActive(); }, true);
  const rectBtn = button('⬜ 사각형', () => { currentMode = 'rect'; updateActive(); }, true);
  const circleBtn = button('⚪ 원', () => { currentMode = 'circle'; updateActive(); }, true);

  function updateActive() {
    [penBtn, eraserBtn, lineBtn, rectBtn, circleBtn].forEach(b => b.classList.remove('active'));
    if (currentMode === 'pen') penBtn.classList.add('active');
    else if (currentMode === 'eraser') eraserBtn.classList.add('active');
    else if (currentMode === 'line') lineBtn.classList.add('active');
    else if (currentMode === 'rect') rectBtn.classList.add('active');
    else if (currentMode === 'circle') circleBtn.classList.add('active');
  }
  penBtn.classList.add('active');

  const colorSelect = el('select', null, { style: 'padding: 6px; border-radius: 6px;' });
  [['#000000', '검정'], ['#2563eb', '파랑'], ['#dc2626', '빨강'], ['#16a34a', '초록']].forEach(([val, label]) => {
    const opt = el('option', label);
    opt.value = val;
    colorSelect.append(opt);
  });
  colorSelect.onchange = () => { currentColor = colorSelect.value; };

  const undoBtn = button('↩ 실행 취소', () => {
    if (undoStack.length === 0) return;
    redoStack.push(canvas.toDataURL());
    const prev = undoStack.pop();
    const img = new Image();
    img.src = prev;
    img.onload = () => {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(img, 0, 0);
      saveDraftLocal();
    };
  }, true);

  const clearBtn = button('🗑️ 전체 지우기', () => {
    if (confirm('그림을 모두 지우시겠습니까?')) {
      saveSnapshot();
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      strokes = [];
      saveDraftLocal();
    }
  }, true);

  toolbar.append(penBtn, lineBtn, rectBtn, circleBtn, eraserBtn, colorSelect, undoBtn, clearBtn);
  cardBox.append(toolbar);

  // Accessible Text Alternative
  const altText = field(cardBox, '그림 설명 (키보드 또는 글 대안)', 'drawing_alt', '', 'text');
  altText.placeholder = '그림으로 나타낸 핵심 내용을 간단히 적어 보세요.';

  // Drawing drafts share authenticated, encrypted device storage with text drafts.
  const draftAssignment = 'canvas:' + assignmentId;
  let drawingWrites = Promise.resolve();
  function saveDraftLocal() {
    if (typeof EssayOffline === 'undefined' || !EssayOffline.ready()) return;
    const record = {dataUrl: canvas.toDataURL(), alt: altText.value, strokes: JSON.parse(JSON.stringify(strokes)),
      revision: crypto.randomUUID(), updatedAt: Date.now()};
    drawingWrites = drawingWrites.catch(() => {}).then(() => EssayOffline.put(draftAssignment, 'drawing', record));
    drawingWrites.catch(() => notice('그림의 기기 보관에 실패했습니다. 서버에 등록해 주세요.', true));
  }
  async function restoreDraftLocal() {
    if (typeof EssayOffline === 'undefined' || !EssayOffline.ready()) return;
    const parsed = (await EssayOffline.list(draftAssignment))[0];
    if (!parsed) return;
    if (parsed.alt) altText.value = parsed.alt;
    if (parsed.dataUrl) {
      const img = new Image();
      img.onload = () => { ctx.drawImage(img, 0, 0); };
      img.src = parsed.dataUrl;
    }
    if (Array.isArray(parsed.strokes)) strokes = parsed.strokes;
  }
  restoreDraftLocal().catch(() => notice('그림 보관본을 열지 못했습니다.', true));
  altText.oninput = saveDraftLocal;

  // Upload/Attach Button
  const uploadBtn = button('💾 그림 답안으로 등록하기', async () => {
    try {
      uploadBtn.disabled = true;
      uploadBtn.textContent = '업로드 중...';
      const dataUrl = canvas.toDataURL('image/png');
      const base64Content = dataUrl.split(',')[1];

      const res = await api('media-upload', {
        assignment_id: assignmentId,
        media_type: 'drawing',
        file_name: 'drawing_answer.png',
        mime_type: 'image/png',
        base64: base64Content,
        metadata: {
          alt_text: altText.value,
          strokes_count: strokes.length,
          dimensions: { width: canvas.width, height: canvas.height }
        }
      });

      notice('그림이 안전하게 등록되었습니다.');
      if (typeof onMediaAttached === 'function') {
        onMediaAttached(res.media_id, 'drawing');
      }
    } catch (err) {
      showError(err);
    } finally {
      uploadBtn.disabled = false;
      uploadBtn.textContent = '💾 그림 답안으로 등록하기';
    }
  });
  cardBox.append(uploadBtn);
  return cardBox;
}

// -----------------------------------------------------------------------------
// W14: Selective STT / Audio Recording Prototype
// -----------------------------------------------------------------------------
function renderVoiceInputComponent(parent, assignmentId, onTranscriptConfirmed) {
  const box = card(parent, '🎙️ 말로 표현하기 (선택형 음성 인식 W14)');
  box.className = 'card voice-input-card';

  const disclaimerBox = el('div', null, { className: 'privacy-disclaimer-box', style: 'background: #fffbeb; border: 1px solid #fef3c7; border-radius: 8px; padding: 10px; margin-bottom: 12px;' });
  const disclaimerText = el('p', '⚠️ 안내: 웹 브라우저 내장 음성 인식(Web Speech API)은 브라우저 정책 및 제조사(예: Google/Chrome 등)에 따라 음성 데이터가 외부 음성 서버로 전송되어 처리될 수 있습니다. 개인정보(실명, 전화번호, 주소 등)는 발화하지 마시고, 수업 시험용으로만 사용해 주세요. 키보드로 직접 입력하셔도 무방합니다.', { style: 'font-size: 0.88rem; color: #92400e; margin: 0 0 8px 0; line-height: 1.4;' });
  const consentLabel = el('label', null, { style: 'display: flex; align-items: center; gap: 8px; font-size: 0.88rem; color: #78350f; font-weight: 600; cursor: pointer;' });
  const consentCheckbox = el('input', null, { type: 'checkbox' });
  const consentSpan = el('span', '외부 음성 서버 전송 가능성 안내를 확인하였으며, 학교 정책에 따른 음성 인식 시험 이용에 동의합니다.');
  consentLabel.append(consentCheckbox, consentSpan);
  disclaimerBox.append(disclaimerText, consentLabel);
  box.append(disclaimerBox);

  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const isSupported = !!SpeechRecognition;

  const statusText = el('p', isSupported ? '안내 동의 후 마이크 버튼을 누르고 말씀해 보세요.' : '이 브라우저는 내장 음성 인식을 지원하지 않습니다. 키보드로 작성해 주세요.', { style: 'font-weight: bold; margin-bottom: 8px;' });
  box.append(statusText);

  const transcriptBox = field(box, '인식된 음성 초안 (필요하면 고쳐 쓸 수 있어요)', 'voice_draft', '', 'textarea');
  transcriptBox.placeholder = '음성을 인식하면 여기에 초안 문장이 나타납니다.';
  box.stopVoiceListening = () => false;

  if (isSupported) {
    let recognition = null;
    let isListening = false;
    let stoppedByTabSwitch = false;

    box.stopVoiceListening = () => {
      if (!isListening) return false;
      stoppedByTabSwitch = true;
      isListening = false;
      try { if (recognition) recognition.stop(); } catch {}
      micBtn.textContent = '🎤 음성 인식 시작';
      micBtn.classList.remove('recording');
      statusText.textContent = '탭 이동으로 음성 인식을 일시 정지했습니다. 인식된 초안은 유지됩니다.';
      return true;
    };

    const micBtn = button('🎤 음성 인식 시작', () => {
      if (!consentCheckbox.checked) {
        notice('먼저 외부 음성 서버 전송 가능성 안내를 확인하고 동의란에 체크해 주세요.');
        return;
      }
      if (!isListening) {
        try {
          stoppedByTabSwitch = false;
          recognition = new SpeechRecognition();
          recognition.lang = 'ko-KR';
          recognition.continuous = true;
          recognition.interimResults = true;

          recognition.onstart = () => {
            isListening = true;
            micBtn.textContent = '⏹️ 음성 인식 정지';
            micBtn.classList.add('recording');
            statusText.textContent = '듣고 있습니다... 생각을 말해 보세요.';
          };

          recognition.onresult = (e) => {
            let full = '';
            for (let i = 0; i < e.results.length; i++) {
              full += e.results[i][0].transcript;
            }
            transcriptBox.value = full;
          };

          recognition.onerror = (e) => {
            statusText.textContent = `음성 인식 안내: ${e.error || '마이크 확인이 필요합니다.'}`;
            isListening = false;
            micBtn.textContent = '🎤 음성 인식 시작';
            micBtn.classList.remove('recording');
          };

          recognition.onend = () => {
            isListening = false;
            micBtn.textContent = '🎤 음성 인식 시작';
            micBtn.classList.remove('recording');
            if (!stoppedByTabSwitch) {
              statusText.textContent = '음성 인식이 완료되었습니다. 문장을 확인해 보세요.';
            }
          };

          recognition.start();
        } catch (err) {
          statusText.textContent = '마이크 사용 권한이 거부되었거나 지원되지 않습니다.';
        }
      } else {
        if (recognition) recognition.stop();
      }
    }, true);
    micBtn.disabled = true;

    consentCheckbox.onchange = () => {
      micBtn.disabled = !consentCheckbox.checked;
      if (consentCheckbox.checked) {
        statusText.textContent = '마이크 버튼을 누르고 말씀해 보세요.';
      } else {
        statusText.textContent = '안내 동의 후 마이크 버튼을 누르고 말씀해 보세요.';
        if (isListening && recognition) {
          recognition.stop();
        }
      }
    };

    const applyBtn = button('📋 답안 상자에 넣기', () => {
      const text = transcriptBox.value.trim();
      if (!text) {
        notice('인식된 문장이 없습니다.');
        return;
      }
      if (typeof onTranscriptConfirmed === 'function') {
        onTranscriptConfirmed(text);
        notice('음성 초안이 답안 상자에 반영되었습니다.');
      }
    });

    const actionRow = el('div', null, { style: 'display: flex; gap: 10px; margin-top: 8px;' });
    actionRow.append(micBtn, applyBtn);
    box.append(actionRow);
  }
  return box;
}

// -----------------------------------------------------------------------------
// W14: Worksheet Photo Attachment & OCR Guidance
// -----------------------------------------------------------------------------
function renderOcrPhotoComponent(parent, assignmentId, onMediaAttached) {
  const box = card(parent, '📷 공책·학습지 사진 첨부 (W14)');
  box.className = 'card ocr-input-card';

  const desc = el('p', '공책이나 학습지에 손으로 쓴 내용을 사진으로 찍어 과제 참고 자료로 안전하게 보관할 수 있습니다.', { style: 'font-size: 0.9rem; color: #555; margin-bottom: 8px; line-height: 1.4;' });
  box.append(desc);

  // Clear privacy & engine notice
  const noticeBox = el('div', null, { className: 'ocr-engine-notice', style: 'background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 10px; margin-bottom: 12px;' });
  const noticeTitle = el('strong', '🖥️ 처리 위치: 교사 PC 로컬 서버 (외부 클라우드 전송 없음) | 문자 인식(OCR) 안내: ', { style: 'color: #334155; font-size: 0.88rem;' });
  const noticeBody = el('span', '교사 PC에 설치된 로컬 Tesseract 엔진으로 사진 속 글자를 판독합니다. 사진이나 인식 결과가 외부 클라우드로 전송되지 않으며, 인식 결과는 초안으로 제공되어 확인 후 직접 답안에 넣을 수 있습니다. 기존 답안을 자동으로 덮어쓰지 않습니다.', { style: 'color: #475569; font-size: 0.88rem; line-height: 1.4;' });
  noticeBox.append(noticeTitle, noticeBody);

  const consentLabel = el('label', null, { style: 'display: flex; align-items: center; gap: 8px; font-size: 0.88rem; color: #1e293b; font-weight: 600; margin-top: 8px; cursor: pointer;' });
  const consentCheckbox = el('input', null, { type: 'checkbox' });
  const consentSpan = el('span', '교사 PC 로컬 문자 인식(Tesseract) 안내를 확인하였으며, 사진 글자 판독을 요청합니다.');
  consentLabel.append(consentCheckbox, consentSpan);
  noticeBox.append(consentLabel);
  box.append(noticeBox);

  const fileRow = el('div', null, { style: 'margin-bottom: 10px;' });
  const fileInput = el('input', null, { type: 'file', accept: 'image/png, image/jpeg, image/webp', style: 'margin-bottom: 8px;' });
  fileRow.append(fileInput);
  box.append(fileRow);

  const previewWrap = el('div', null, { className: 'ocr-preview-wrap', style: 'display: none; margin-bottom: 12px;' });
  const previewImg = el('img', null, { alt: '선택한 학습지 사진 미리보기', style: 'max-width: 280px; max-height: 200px; border-radius: 6px; border: 1px solid #ddd; display: block; margin-bottom: 8px;' });
  previewWrap.append(previewImg);
  box.append(previewWrap);

  let selectedFile = null;
  let selectedDataUrl = '';

  fileInput.onchange = (e) => {
    const file = e.target.files && e.target.files[0];
    if (!file) return;
    const lowerName = file.name.toLowerCase();
    if (lowerName.endsWith('.svg') || file.type === 'image/svg+xml') {
      notice('보안 정책상 SVG 형식은 지원하지 않습니다. PNG, JPEG, WebP 이미지를 선택해 주세요.');
      fileInput.value = '';
      previewWrap.style.display = 'none';
      uploadPhotoBtn.disabled = true;
      runOcrBtn.disabled = true;
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      notice('사진 파일 크기는 10MB 이하여야 합니다.');
      fileInput.value = '';
      previewWrap.style.display = 'none';
      uploadPhotoBtn.disabled = true;
      runOcrBtn.disabled = true;
      return;
    }

    selectedFile = file;
    const reader = new FileReader();
    reader.onload = (ev) => {
      selectedDataUrl = ev.target.result;
      previewImg.src = selectedDataUrl;
      previewWrap.style.display = 'block';
      uploadPhotoBtn.disabled = false;
      statusText.textContent = '사진이 준비되었습니다. [학습지 사진 자료로 등록하기] 버튼을 먼저 눌러주세요.';
    };
    reader.readAsDataURL(file);
  };

  const statusText = el('p', '공책이나 학습지를 촬영한 사진 파일(JPG, PNG, WebP)을 선택하세요.', { style: 'font-weight: bold; margin-bottom: 8px; font-size: 0.92rem;' });
  box.append(statusText);

  let uploadedMediaId = null;

  const resultContainer = el('div', null, { style: 'display: none; margin-top: 14px; background: #f0fdf4; border: 1px solid #86efac; border-radius: 8px; padding: 12px;' });
  const resultTitle = el('strong', '📝 읽어낸 글자 초안 (필요하면 직접 고칠 수 있어요):', { style: 'color: #166534; font-size: 0.92rem; display: block; margin-bottom: 6px;' });
  const resultTextarea = el('textarea', '', { style: 'width: 100%; min-height: 80px; box-sizing: border-box; border: 1px solid #bbf7d0; border-radius: 6px; padding: 8px; font-size: 0.95rem;' });
  const resultActionRow = el('div', null, { style: 'display: flex; gap: 8px; margin-top: 8px;' });
  const applyAnswerBtn = button('📋 답안 상자에 넣기', () => {
    const txt = resultTextarea.value.trim();
    if (!txt) {
      notice('인식된 글자가 없습니다.');
      return;
    }
    if (typeof onMediaAttached === 'function') {
      onMediaAttached(uploadedMediaId, 'ocr_photo');
    }
    const ansBox = parent.parentElement.querySelector('textarea.answer[name="body"]');
    if (ansBox) {
      ansBox.value = ansBox.value ? ansBox.value + '\n' + txt : txt;
      ansBox.dispatchEvent(new Event('input', { bubbles: true }));
      notice('글자 초안이 답안 상자에 추가되었습니다. (기존 답안은 유지됩니다)');
    } else {
      notice('답안 상자를 찾을 수 없습니다.');
    }
  });
  resultActionRow.append(applyAnswerBtn);
  resultContainer.append(resultTitle, resultTextarea, resultActionRow);
  box.append(resultContainer);

  const runOcrBtn = button('🔍 사진 글자 읽기 (로컬 OCR 실행)', async () => {
    if (!uploadedMediaId) {
      notice('먼저 사진을 등록해 주세요.');
      return;
    }
    if (!consentCheckbox.checked) {
      notice('먼저 로컬 문자 인식 처리 안내를 확인하고 동의에 체크해 주세요.');
      return;
    }
    try {
      runOcrBtn.disabled = true;
      runOcrBtn.textContent = '글자 판독 중...';
      statusText.textContent = '교사 PC 로컬 Tesseract 엔진에서 글자를 읽는 중입니다 (잠시만 기다려 주세요)...';

      const res = await api('ocr-recognize', {
        assignment_id: assignmentId,
        media_id: uploadedMediaId
      });

      resultTextarea.value = res.raw_transcript || '';
      resultContainer.style.display = 'block';
      statusText.textContent = '문자 인식이 완료되었습니다! 아래 초안을 확인·수정한 후 [답안 상자에 넣기]를 눌러주세요.';
      notice('글자를 성공적으로 읽었습니다.');
    } catch (err) {
      showError(err);
      statusText.textContent = '글자 판독 안내: ' + (err.message || '로컬 엔진 실행에 실패했습니다. 키보드로 작성해 주세요.');
    } finally {
      runOcrBtn.disabled = false;
      runOcrBtn.textContent = '🔍 사진 글자 읽기 (로컬 OCR 실행)';
    }
  }, true);
  runOcrBtn.disabled = true;

  const uploadPhotoBtn = button('💾 학습지 사진 자료로 등록하기', async () => {
    if (!selectedFile || !selectedDataUrl) {
      notice('먼저 사진 파일을 선택해 주세요.');
      return;
    }
    try {
      uploadPhotoBtn.disabled = true;
      uploadPhotoBtn.textContent = '사진 업로드 중...';
      statusText.textContent = '사진을 안전하게 보관용으로 업로드하는 중입니다...';

      const base64Content = selectedDataUrl.split(',')[1];
      const uploadRes = await api('media-upload', {
        assignment_id: assignmentId,
        media_type: 'ocr_photo',
        file_name: selectedFile.name || 'worksheet.jpg',
        mime_type: selectedFile.type || 'image/jpeg',
        base64: base64Content,
        metadata: {
          source: 'student_worksheet_photo',
          file_size: selectedFile.size
        }
      });

      uploadedMediaId = uploadRes.media_id;
      if (typeof onMediaAttached === 'function') {
        onMediaAttached(uploadedMediaId, 'ocr_photo');
      }

      runOcrBtn.disabled = false;
      statusText.textContent = '사진이 등록되었습니다. 글자를 읽으려면 위의 안내 동의에 체크한 후 [🔍 사진 글자 읽기] 버튼을 눌러주세요.';
      notice('사진이 안전하게 등록되었습니다.');
    } catch (err) {
      showError(err);
      statusText.textContent = '사진 등록 중 오류가 발생했습니다: ' + (err.message || '다시 시도해 주세요.');
    } finally {
      uploadPhotoBtn.disabled = false;
      uploadPhotoBtn.textContent = '💾 학습지 사진 자료로 등록하기';
    }
  }, true);
  uploadPhotoBtn.disabled = true;

  const actionRow = el('div', null, { style: 'display: flex; gap: 10px; margin-top: 8px;' });
  actionRow.append(uploadPhotoBtn, runOcrBtn);
  box.append(actionRow);
  return box;
}

// -----------------------------------------------------------------------------
// W15: Support Profile Accommodations (TTS & Options)
// -----------------------------------------------------------------------------
function renderSupportProfileBanner(parent, profile) {
  if (!profile || (!profile.tts_enabled && !profile.dictionary_enabled)) return;

  const banner = el('div', null, { className: 'support-profile-banner', style: 'background: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 10px; padding: 12px; margin-bottom: 14px;' });
  const title = el('strong', '🎧 내 맞춤 학습 지원 도우미');
  banner.append(title);

  const actions = el('div', null, { style: 'display: flex; gap: 10px; margin-top: 8px; align-items: center;' });

  if (profile.tts_enabled && 'speechSynthesis' in window) {
    const ttsBtn = button('🔊 문제 소리 내어 읽어주기', () => {
      const problemBody = document.querySelector('.problem-body')?.textContent || '';
      if (!problemBody) {
        notice('읽을 문제 내용이 없습니다.');
        return;
      }
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(problemBody);
      utter.lang = 'ko-KR';
      utter.rate = 0.9;
      window.speechSynthesis.speak(utter);
      notice('문제를 읽어줍니다.');
    }, true);
    actions.append(ttsBtn);
  }

  banner.append(actions);
  parent.prepend(banner);
}

// -----------------------------------------------------------------------------
// W17: Feedback Extensions (Voice Feedback & Text Alternative)
// -----------------------------------------------------------------------------
function renderVoiceFeedbackDisplay(parent, voiceFeedback) {
  if (!voiceFeedback) return;

  const cardBox = card(parent, '선생님의 다정한 피드백 (음성 및 글)');
  cardBox.className = 'card voice-feedback-box';

  if (voiceFeedback.media_id) {
    const audio = el('audio', null, {
      controls: true,
      src: `/api/essay/media-download?id=${encodeURIComponent(voiceFeedback.media_id)}`,
      style: 'width: 100%; margin: 8px 0;'
    });
    cardBox.append(audio);
  }

  if (voiceFeedback.text_alternative) {
    const textAltBox = el('div', null, { style: 'background: #f8fafc; border-left: 4px solid #6366f1; padding: 10px 14px; border-radius: 6px; margin-top: 8px;' });
    textAltBox.append(el('strong', '📝 텍스트로 읽는 피드백: '));
    textAltBox.append(el('span', voiceFeedback.text_alternative));
    cardBox.append(textAltBox);
  }
}

// -----------------------------------------------------------------------------
// W19: Teacher-Approved Peer Feedback Components
// -----------------------------------------------------------------------------
function renderPeerReviewCard(parent, assignmentId) {
  const container = el('div', null, { className: 'peer-review-section', style: 'margin-top: 20px;' });

  // 1. Task Section (Reviewer)
  api(`peer-review-task?assignment_id=${encodeURIComponent(assignmentId)}`).then(task => {
    if (!task.has_task) return;

    const taskCard = card(container, '🤝 친구의 생각 읽고 다정한 도움말 쓰기 (동료 피드백 W19)');
    taskCard.append(el('p', `내 별칭: [${task.reviewer_alias}] · 서로를 배려하는 따뜻한 말로 응원해 보아요.`, { style: 'color: #4b5563; font-size: 0.95rem;' }));

    if (!task.target_has_submitted) {
      taskCard.append(el('p', '동료 학생이 아직 답안을 작성 중입니다. 답안이 제출되면 피드백을 쓸 수 있어요.', { style: 'color: #9ca3af; font-style: italic;' }));
    } else {
      const answerBox = el('div', null, { style: 'background: #fdf6ec; border: 1px solid #faecd8; padding: 12px; border-radius: 8px; margin: 10px 0;' });
      answerBox.append(el('strong', '친구의 답안:'));
      answerBox.append(el('p', task.target_answer_body || '(내용 없음)'));
      taskCard.append(answerBox);

      const form = el('form');
      const praiseField = field(form, '👍 좋았던 점이나 배울 점', 'praise', task.existing_review?.praise_text || '', 'textarea');
      const feedbackField = field(form, '💡 더 궁금하거나 보완할 점', 'feedback', task.existing_review?.feedback_text || '', 'textarea');

      const submitBtn = button('선생님께 검토 요청하기', async (e) => {
        e.preventDefault();
        try {
          if (!feedbackField.value.trim()) {
            notice('도움말 내용을 작성해 주세요.');
            return;
          }
          await api('peer-review-submit', {
            pair_id: task.pair_id,
            feedback_text: feedbackField.value.trim(),
            praise_text: praiseField.value.trim()
          });
          notice('동료 피드백이 선생님께 전송되었습니다. 선생님 검토 후 친구에게 공개됩니다.');
        } catch (err) {
          showError(err);
        }
      });
      form.append(submitBtn);
      taskCard.append(form);
    }
  }).catch(() => {});

  // 2. Received Section (Reviewee)
  api(`peer-reviews-received?assignment_id=${encodeURIComponent(assignmentId)}`).then(reviews => {
    if (!Array.isArray(reviews) || reviews.length === 0) return;

    const receivedCard = card(container, '💬 친구들이 보내준 따뜻한 도움말');
    reviews.forEach(r => {
      const item = el('div', null, { style: 'border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px; margin-bottom: 10px; background: white;' });
      if (r.is_exemplary) {
        item.append(el('span', '⭐ 선생님 추천 모범 도움말', { className: 'badge', style: 'background: #fef3c7; color: #92400e; padding: 2px 8px; border-radius: 6px; font-size: 0.8rem; font-weight: bold; margin-bottom: 6px; display: inline-block;' }));
      }
      item.append(el('p', `작성자: [${r.reviewer_alias}]`, { style: 'font-weight: bold; color: #3b82f6;' }));
      if (r.praise_text) {
        item.append(el('p', `👍 좋았던 점: ${r.praise_text}`));
      }
      item.append(el('p', `💡 보완할 점: ${r.feedback_text}`));

      const reportBtn = button('🚨 부적절한 말 신고하기', async () => {
        const reason = prompt('신고 사유를 간단히 적어 주세요 (예: 장난스러운 말, 불쾌한 표현):');
        if (reason) {
          try {
            await api('peer-review-report', { review_id: r.id, reason: reason });
            notice('신고가 접수되어 피드백이 숨겨졌습니다. 선생님이 확인하실 예정입니다.');
            item.remove();
          } catch (err) {
            showError(err);
          }
        }
      }, true);
      reportBtn.style.fontSize = '0.8rem';
      reportBtn.style.marginTop = '6px';
      item.append(reportBtn);
      receivedCard.append(item);
    });
  }).catch(() => {});

  parent.append(container);
}

// -----------------------------------------------------------------------------
// Teacher Peer Review Moderation Panel
// -----------------------------------------------------------------------------
async function renderTeacherPeerReviewsPanel(parent, assignmentId) {
  const box = card(parent, '🤝 동료 피드백 관리 및 검토 (W19)');

  const assignPairsBtn = button('동료 피드백 짝 자동 배정하기', async () => {
    if (confirm('학급 학생들을 서로 1:1 익명 짝으로 배정하시겠습니까?')) {
      try {
        const res = await api('peer-pairs-assign', { assignment_id: assignmentId });
        notice(`${res.pairs_count}개의 동료 피드백 짝이 배정되었습니다.`);
        draw();
      } catch (err) {
        showError(err);
      }
    }
  }, true);
  box.append(assignPairsBtn);

  const listContainer = el('div', null, { style: 'margin-top: 14px;' });
  box.append(listContainer);

  async function draw() {
    empty(listContainer);
    try {
      const reviews = await api(`peer-reviews-teacher?assignment_id=${encodeURIComponent(assignmentId)}`);
      if (reviews.length === 0) {
        empty(listContainer, '제출된 동료 피드백이 아직 없습니다.');
        return;
      }
      reviews.forEach(r => {
        const item = el('div', null, { style: 'border: 1px solid #cbd5e1; border-radius: 8px; padding: 12px; margin-bottom: 10px; background: white;' });
        item.append(el('strong', `작성: ${r.reviewer_name} (별칭: ${r.reviewer_alias}) ➡️ 대상: ${r.reviewee_name} · 상태: [${r.status}]`));
        if (r.praise_text) item.append(el('p', `👍 칭찬: ${r.praise_text}`));
        item.append(el('p', `💡 도움말: ${r.feedback_text}`));
        if (r.report_reason) {
          item.append(el('p', `🚨 학생 신고 사유: ${r.report_reason}`, { style: 'color: #dc2626; font-weight: bold;' }));
        }

        const actions = el('div', null, { style: 'display: flex; gap: 8px; margin-top: 8px;' });
        if (r.status !== 'approved') {
          actions.append(button('승인 (학생에게 공개)', async () => {
            await api('peer-review-moderate', { review_id: r.id, action: 'approve' });
            notice('피드백을 승인하여 학생에게 공개했습니다.');
            draw();
          }));
        }
        if (r.status !== 'rejected') {
          actions.append(button('반려 (수정 요구)', async () => {
            const comment = prompt('학생에게 전할 교사 지도 메모:');
            await api('peer-review-moderate', { review_id: r.id, action: 'reject', teacher_comment: comment || '' });
            notice('피드백을 반려했습니다.');
            draw();
          }, true));
        }
        actions.append(button(r.is_exemplary ? '모범 해제' : '⭐ 모범 피드백 지정', async () => {
          await api('peer-review-moderate', { review_id: r.id, action: r.is_exemplary ? 'unmark_exemplary' : 'mark_exemplary' });
          draw();
        }, true));

        item.append(actions);
        listContainer.append(item);
      });
    } catch (err) {
      showError(err);
    }
  }

  draw();
}

// -----------------------------------------------------------------------------
// Teacher Stage 3 Tools (Voice Feedback & Support Profile in grading view)
// -----------------------------------------------------------------------------
function renderStage3TeacherTools(parent, assignmentId, studentId, studentName) {
  const wrap = el('div', null, { className: 'card stage3-teacher-tools', style: 'margin-top: 14px; background: #f8fafc;' });
  wrap.append(el('h3', '🎙️ 맞춤 피드백 및 지원 설정 (W15 · W17)'));

  // 1. Voice Feedback & Text Alternative
  const vfDetails = el('details');
  vfDetails.append(el('summary', '🎤 교사 음성 피드백 & 텍스트 대안 작성 (W17)'));
  const vfBox = el('div', null, { style: 'padding: 10px 0;' });
  const textAlt = field(vfBox, '텍스트 대안 (필수: 음성을 듣지 못하는 학생을 위한 글 피드백)', 'vf_text', '', 'textarea');
  textAlt.placeholder = '음성으로 말씀하신 내용과 같은 뜻의 피드백을 글로 작성해 주세요.';

  const saveVfBtn = button('피드백 저장 (텍스트 대안 포함)', async () => {
    try {
      if (!textAlt.value.trim()) {
        notice('음성 피드백의 대체 텍스트를 반드시 작성해 주세요.');
        return;
      }
      await api('voice-feedback-save', {
        assignment_id: assignmentId,
        student_id: studentId,
        text_alternative: textAlt.value.trim()
      });
      notice('피드백이 안전하게 저장되었습니다.');
    } catch (err) {
      showError(err);
    }
  }, true);
  vfBox.append(saveVfBtn);
  vfDetails.append(vfBox);
  wrap.append(vfDetails);

  // 2. Support Profile Accommodations
  const spDetails = el('details');
  spDetails.append(el('summary', '🎧 학생 맞춤 지원 프로필 설정 (W15 확장)'));
  const spBox = el('div', null, { style: 'padding: 10px 0;' });
  const modeField = field(spBox, '선호 응답 방식', 'sp_mode', 'text', 'select');
  [['text', '기본 글 작성'], ['drawing', '그림/도형 중심'], ['mixed', '글 + 그림 복합'], ['voice_alternative', '음성 보조 대안']].forEach(([v, l]) => option(modeField, v, l));
  const ttsField = field(spBox, '기기 로컬 음성 읽어주기(TTS) 허용', 'sp_tts', '', 'checkbox');
  const dictField = field(spBox, '도움말 사전 도구 허용', 'sp_dict', '', 'checkbox');

  const saveSpBtn = button('지원 프로필 저장', async () => {
    try {
      const clsId = classId;
      if (!clsId) {
        notice('학급 정보를 찾을 수 없습니다.');
        return;
      }
      await api('support-profile-save', {
        class_id: clsId,
        student_id: studentId,
        preferred_response_mode: modeField.value,
        tts_enabled: ttsField.checked,
        dictionary_enabled: dictField.checked
      });
      notice('학생 맞춤 지원 프로필을 저장했습니다.');
    } catch (err) {
      showError(err);
    }
  }, true);
  spBox.append(saveSpBtn);
  spDetails.append(spBox);
  wrap.append(spDetails);

  parent.append(wrap);
}
