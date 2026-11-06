'use strict';
(function () {
  const $ = id => document.getElementById(id);
  const params = new URLSearchParams(location.search);
  const attachmentId = (params.get('attachment_id') || '').trim();
  const assignmentId = (params.get('assignment_id') || '').trim();
  const problemId = (params.get('problem_id') || '').trim();
  const status = $('status');
  const overlay = $('overlay');
  const pageWrap = $('page-wrap');
  const canvas = $('page-canvas');
  const image = $('page-image');
  const form = $('form');
  const kindInput = $('kind');
  const visibilityInput = $('visibility');
  const bodyInput = $('body');
  const deleteButton = $('delete');
  const formNote = $('form-note');

  let role = '';
  let attachment = null;
  let annotations = [];
  let page = 1;
  let pageCount = 1;
  let mode = 'text';
  let pending = null;
  let editingId = '';
  let pdf = null;
  let pdfjs = null;
  let dragStart = null;
  let draftBox = null;
  let justDragged = false;
  let zoom = 1;
  const pointers = new Map();
  let pinch = null;

  function setStatus(message, error) {
    status.textContent = message || '';
    status.dataset.tone = error ? 'error' : '';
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
  function approvalLabel(kind) {
    return ({ text: '메모', drawing: '영역', teacher_feedback: '교사 피드백' })[kind] || kind;
  }
  function markerClass(item) {
    const classes = ['marker'];
    if (item.author_role === 'student') classes.push('student');
    if (item.visibility === 'teacher') classes.push('private');
    if (item.kind === 'teacher_feedback') classes.push('feedback');
    if (item.kind === 'drawing') classes.push('region');
    return classes.join(' ');
  }

  function markerLabel(item, index) {
    if (item.kind === 'drawing') return String(index + 1);
    return String(index + 1);
  }

  function renderMarkers() {
    overlay.replaceChildren();
    const items = annotations.filter(item => Number(item.page) === page);
    items.forEach((item, index) => {
      const marker = document.createElement('button');
      marker.type = 'button';
      marker.className = markerClass(item);
      marker.title = approvalLabel(item.kind) + ' · ' + (item.author_role === 'teacher' ? '선생님' : '학생')
        + (item.visibility === 'teacher' ? ' · 교사만' : '') + '\n' + (item.body || '');
      if (item.kind === 'drawing' && item.width && item.height) {
        marker.style.left = (Number(item.x) * 100) + '%';
        marker.style.top = (Number(item.y) * 100) + '%';
        marker.style.width = (Number(item.width) * 100) + '%';
        marker.style.height = (Number(item.height) * 100) + '%';
        const span = document.createElement('span');
        span.textContent = String(index + 1);
        marker.append(span);
      } else {
        marker.style.left = (Number(item.x) * 100) + '%';
        marker.style.top = (Number(item.y) * 100) + '%';
        marker.textContent = markerLabel(item, index);
      }
      marker.addEventListener('click', event => {
        event.stopPropagation();
        selectAnnotation(item);
      });
      overlay.append(marker);
    });
  }

  function renderAnnotationList() {
    const box = $('annotations');
    box.replaceChildren();
    const items = annotations.filter(item => Number(item.page) === page);
    if (!items.length) {
      const empty = document.createElement('p');
      empty.className = 'muted';
      empty.textContent = '이 쪽에는 아직 주석이 없습니다.';
      box.append(empty);
      return;
    }
    items.forEach((item, index) => {
      const card = document.createElement('div');
      card.className = 'ann';
      const head = document.createElement('p');
      const tags = [];
      tags.push(String(index + 1) + '번');
      tags.push(approvalLabel(item.kind));
      if (item.visibility === 'teacher') tags.push('교사만');
      tags.forEach((text, tagIndex) => {
        const tag = document.createElement('span');
        tag.className = 'tag' + (item.author_role === 'student' ? ' student' : '')
          + (item.visibility === 'teacher' ? ' private' : '');
        tag.textContent = text;
        head.append(tag);
      });
      const who = document.createElement('span');
      who.className = 'who';
      who.textContent = item.author_role === 'teacher' ? '선생님' : '내가 남김';
      head.append(who);
      const snippet = document.createElement('p');
      snippet.className = 'snippet';
      snippet.textContent = item.body || '';
      card.append(head, snippet);
      card.addEventListener('click', () => selectAnnotation(item));
      box.append(card);
    });
  }

  function setMode(next) {
    mode = next;
    $('mode-text').classList.toggle('primary', mode === 'text');
    $('mode-region').classList.toggle('primary', mode === 'region');
    overlay.style.cursor = mode === 'region' ? 'crosshair' : 'crosshair';
  }

  function clampZoom(value) {
    const numeric = Number(value);
    if (!Number.isFinite(numeric)) return zoom;
    return Math.min(3, Math.max(0.5, Math.round(numeric * 20) / 20));
  }

  function updateZoomLabel() {
    $('zoom-label').textContent = Math.round(zoom * 100) + '%';
    $('zoom-out').disabled = zoom <= 0.5;
    $('zoom-in').disabled = zoom >= 3;
  }

  async function setZoom(value) {
    const next = clampZoom(value);
    if (Math.abs(next - zoom) < 0.001) { updateZoomLabel(); return; }
    zoom = next;
    updateZoomLabel();
    if (!attachment) return;
    try {
      if (pdf) {
        await renderPdfPage();
        setStatus('');
      } else if ((attachment.mime || '').startsWith('image/')) {
        layoutImage();
        renderMarkers();
        renderAnnotationList();
      }
    } catch (error) {
      setStatus('확대·축소한 쪽을 표시하지 못했습니다: ' + (error.message || ''), true);
    }
  }

  function clearForm() {
    form.hidden = true;
    editingId = '';
    pending = null;
    bodyInput.value = '';
    deleteButton.hidden = true;
    formNote.textContent = '';
  }

  function showForm(seed) {
    form.hidden = false;
    if (role === 'teacher') {
      kindInput.value = seed.kind || 'text';
    } else {
      kindInput.value = seed.kind === 'drawing' ? 'drawing' : 'text';
    }
    visibilityInput.value = seed.visibility || 'teacher';
    bodyInput.value = seed.body || '';
    formNote.textContent = role === 'teacher'
      ? '학생에게 공개를 고르면 이 학급 학생들이 볼 수 있습니다. 교사만 보기는 선생님만 볼 수 있습니다.'
      : '선생님만 보기를 골라도 내 화면에는 남습니다. 다른 학생에게는 내 주석이 보이지 않습니다.';
    bodyInput.focus();
  }

  function selectAnnotation(item) {
    if (role !== 'teacher' && item.author_role === 'teacher') {
      setStatus('선생님이 남긴 주석은 읽기만 할 수 있습니다.', true);
      return;
    }
    editingId = item.id;
    pending = { x: item.x, y: item.y, width: item.width, height: item.height, kind: item.kind };
    if (role === 'teacher') kindInput.value = item.kind;
    else kindInput.value = item.kind === 'drawing' ? 'drawing' : 'text';
    visibilityInput.value = item.visibility;
    bodyInput.value = item.body || '';
    form.hidden = false;
    deleteButton.hidden = false;
    formNote.textContent = '기존 주석을 수정합니다.';
  }

  function overlayPoint(event) {
    const rect = overlay.getBoundingClientRect();
    if (!rect.width || !rect.height) return null;
    return {
      x: Math.min(1, Math.max(0, (event.clientX - rect.left) / rect.width)),
      y: Math.min(1, Math.max(0, (event.clientY - rect.top) / rect.height))
    };
  }

  function draftStart(point) {
    dragStart = point;
    draftBox = document.createElement('div');
    draftBox.className = 'draft';
    draftBox.style.left = (point.x * 100) + '%';
    draftBox.style.top = (point.y * 100) + '%';
    overlay.append(draftBox);
  }

  function draftMove(point) {
    if (!dragStart || !draftBox || !point) return;
    draftBox.style.left = (Math.min(dragStart.x, point.x) * 100) + '%';
    draftBox.style.top = (Math.min(dragStart.y, point.y) * 100) + '%';
    draftBox.style.width = (Math.abs(point.x - dragStart.x) * 100) + '%';
    draftBox.style.height = (Math.abs(point.y - dragStart.y) * 100) + '%';
  }

  function draftEnd(point) {
    const start = dragStart;
    dragStart = null;
    if (draftBox) draftBox.remove();
    draftBox = null;
    if (!start || !point) return;
    const x = Math.min(start.x, point.x), y = Math.min(start.y, point.y);
    const width = Math.abs(point.x - start.x), height = Math.abs(point.y - start.y);
    if (width < 0.01 || height < 0.01) return;
    justDragged = true;
    setTimeout(() => { justDragged = false; }, 400);
    pending = { x, y, width, height };
    if (role === 'teacher') kindInput.value = 'drawing';
    showForm({ kind: 'drawing', visibility: 'teacher' });
  }

  function pointerDistance() {
    const points = Array.from(pointers.values());
    if (points.length < 2) return 0;
    return Math.hypot(points[0].x - points[1].x, points[0].y - points[1].y);
  }

  function cancelDraft() {
    dragStart = null;
    if (draftBox) draftBox.remove();
    draftBox = null;
  }

  overlay.addEventListener('pointerdown', event => {
    if (event.pointerType === 'mouse' && event.button !== 0) return;
    pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    if (pointers.size === 2) {
      cancelDraft();
      pinch = { distance: pointerDistance() || 1, zoom, preview: zoom };
      return;
    }
    if (pointers.size > 2 || event.target !== overlay || mode !== 'region') return;
    event.preventDefault();
    const start = overlayPoint(event);
    if (!start) return;
    try { overlay.setPointerCapture(event.pointerId); } catch (error) { /* optional */ }
    draftStart(start);
  });

  overlay.addEventListener('pointermove', event => {
    if (!pointers.has(event.pointerId)) return;
    pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    if (pinch) {
      event.preventDefault();
      const ratio = (pointerDistance() || pinch.distance) / pinch.distance;
      pinch.preview = clampZoom(pinch.zoom * ratio);
      $('zoom-label').textContent = Math.round(pinch.preview * 100) + '%';
      pageWrap.style.transformOrigin = 'top left';
      pageWrap.style.transform = 'scale(' + (pinch.preview / pinch.zoom) + ')';
      return;
    }
    if (!dragStart || !draftBox) return;
    event.preventDefault();
    draftMove(overlayPoint(event));
  });

  overlay.addEventListener('pointerup', event => {
    const wasPinching = Boolean(pinch);
    pointers.delete(event.pointerId);
    if (wasPinching) {
      if (pointers.size < 2) {
        const finalZoom = pinch.preview || pinch.zoom;
        pinch = null;
        pageWrap.style.transform = '';
        justDragged = true;
        setTimeout(() => { justDragged = false; }, 400);
        setZoom(finalZoom);
      }
      return;
    }
    if (!dragStart) return;
    draftEnd(overlayPoint(event));
  });

  overlay.addEventListener('pointercancel', event => {
    pointers.delete(event.pointerId);
    if (pinch) {
      pinch = null;
      pageWrap.style.transform = '';
      updateZoomLabel();
    }
    cancelDraft();
  });

  overlay.addEventListener('click', event => {
    if (event.target !== overlay || justDragged) { justDragged = false; return; }
    if (mode === 'region') return;
    const point = overlayPoint(event);
    if (!point) return;
    pending = { x: point.x, y: point.y, width: null, height: null };
    showForm({ kind: 'text', visibility: 'teacher' });
  });

  document.addEventListener('keydown', event => {
    const tag = event.target && event.target.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT'
        || (event.target && event.target.isContentEditable)) return;
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    const key = event.key;
    if (key === 'ArrowLeft' || key === 'PageUp') {
      event.preventDefault();
      goPage(page - 1);
    } else if (key === 'ArrowRight' || key === 'PageDown') {
      event.preventDefault();
      goPage(page + 1);
    } else if (key === '+' || key === '=' || key === 'Add') {
      event.preventDefault();
      setZoom(zoom + 0.25);
    } else if (key === '-' || key === '_' || key === 'Subtract') {
      event.preventDefault();
      setZoom(zoom - 0.25);
    } else if (key === '0') {
      event.preventDefault();
      setZoom(1);
    }
  });

  $('mode-text').addEventListener('click', () => setMode('text'));
  $('mode-region').addEventListener('click', () => setMode('region'));
  $('cancel').addEventListener('click', clearForm);
  $('prev').addEventListener('click', () => goPage(page - 1));
  $('next').addEventListener('click', () => goPage(page + 1));
  $('zoom-out').addEventListener('click', () => setZoom(zoom - 0.25));
  $('zoom-in').addEventListener('click', () => setZoom(zoom + 0.25));
  $('zoom-reset').addEventListener('click', () => setZoom(1));

  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (!pending) { setStatus('활동지에서 위치를 먼저 선택해 주세요.', true); return; }
    const body = bodyInput.value.trim();
    if (!body) { setStatus('주석 내용을 입력해 주세요.', true); return; }
    const payload = {
      attachment_id: attachmentId,
      page,
      x: pending.x, y: pending.y,
      width: pending.width, height: pending.height,
      kind: kindInput.value,
      body,
      visibility: visibilityInput.value
    };
    if (assignmentId) payload.assignment_id = assignmentId;
    if (problemId) payload.problem_id = problemId;
    if (editingId) payload.id = editingId;
    const save = $('save');
    save.disabled = true;
    try {
      await api('worksheet-annotation-save', payload);
      clearForm();
      await reloadAnnotations();
      setStatus('주석을 저장했습니다.');
    } catch (error) {
      setStatus(error.message || '주석을 저장하지 못했습니다.', true);
    } finally {
      save.disabled = false;
    }
  });

  deleteButton.addEventListener('click', async () => {
    if (!editingId) return;
    if (!await appConfirm('이 주석을 삭제할까요?', { okLabel: '삭제', danger: true })) return;
    try {
      const payload = { id: editingId };
      if (assignmentId) payload.assignment_id = assignmentId;
      await api('worksheet-annotation-delete', payload);
      clearForm();
      await reloadAnnotations();
      setStatus('주석을 삭제했습니다.');
    } catch (error) {
      setStatus(error.message || '주석을 삭제하지 못했습니다.', true);
    }
  });

  async function reloadAnnotations() {
    const query = new URLSearchParams({ attachment_id: attachmentId });
    if (assignmentId) query.set('assignment_id', assignmentId);
    if (problemId) query.set('problem_id', problemId);
    const data = await api('worksheet-annotations?' + query.toString());
    annotations = Array.isArray(data.annotations) ? data.annotations : [];
    renderMarkers();
    renderAnnotationList();
  }

  async function loadBytes() {
    const query = new URLSearchParams({ id: attachmentId });
    if (assignmentId) query.set('assignment_id', assignmentId);
    const response = await fetch('/api/essay/attachment?' + query.toString(), {
      cache: 'no-store', credentials: 'same-origin'
    });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.error || '활동지 파일을 불러오지 못했습니다.');
    }
    return response.arrayBuffer();
  }

  async function renderPdfPage() {
    const renderPage = await pdf.getPage(page);
    const base = renderPage.getViewport({ scale: 1 });
    const viewer = $('viewer');
    const available = Math.max(280, (viewer.clientWidth || 720) - 48);
    const fitScale = Math.min(1.8, available / base.width);
    const viewport = renderPage.getViewport({ scale: fitScale * zoom });
    const ratio = window.devicePixelRatio || 1;
    canvas.hidden = false;
    image.hidden = true;
    canvas.width = Math.floor(viewport.width * ratio);
    canvas.height = Math.floor(viewport.height * ratio);
    canvas.style.width = Math.floor(viewport.width) + 'px';
    canvas.style.height = Math.floor(viewport.height) + 'px';
    const context = canvas.getContext('2d');
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    await renderPage.render({ canvasContext: context, viewport }).promise;
    pageWrap.style.width = Math.floor(viewport.width) + 'px';
    pageWrap.style.height = Math.floor(viewport.height) + 'px';
    $('page-label').textContent = page + ' / ' + pageCount + '쪽';
    $('prev').disabled = page <= 1;
    $('next').disabled = page >= pageCount;
    updateZoomLabel();
    renderMarkers();
    renderAnnotationList();
  }

  async function goPage(next) {
    if (!pdf || next < 1 || next > pageCount || next === page) return;
    page = next;
    clearForm();
    try { await renderPdfPage(); setStatus(''); }
    catch (error) { setStatus('쪽을 표시하지 못했습니다: ' + (error.message || ''), true); }
  }

  function layoutImage() {
    const viewer = $('viewer');
    const available = Math.max(280, (viewer.clientWidth || 720) - 48);
    const natural = image.naturalWidth || available;
    const width = Math.max(160, Math.round(Math.min(natural, available) * zoom));
    image.style.width = width + 'px';
    image.style.height = 'auto';
    pageWrap.style.width = width + 'px';
    pageWrap.style.height = Math.round(image.getBoundingClientRect().height) + 'px';
    pageCount = 1;
    $('page-label').textContent = '1 / 1쪽';
    $('prev').disabled = true;
    $('next').disabled = true;
    updateZoomLabel();
  }

  async function renderImage(bytes) {
    const blob = new Blob([bytes], { type: attachment.mime || 'image/png' });
    const url = URL.createObjectURL(blob);
    image.hidden = false;
    canvas.hidden = true;
    image.onload = () => {
      layoutImage();
      renderMarkers();
      renderAnnotationList();
    };
    image.src = url;
  }

  async function loadPdfjs() {
    if (pdfjs) return pdfjs;
    pdfjs = await import('/vendor/pdfjs/pdf.mjs');
    pdfjs.GlobalWorkerOptions.workerSrc = '/vendor/pdfjs/pdf.worker.mjs';
    return pdfjs;
  }

  function configureKindOptions() {
    if (role !== 'teacher') {
      const option = kindInput.querySelector('option[value="teacher_feedback"]');
      if (option) option.remove();
    }
    $('role-note').textContent = role === 'teacher'
      ? '선생님은 이 활동지의 모든 주석을 보고 편집할 수 있습니다. 학생에게 공개한 주석만 학생 화면에 보입니다.'
      : '선생님이 공개한 주석과 내가 남긴 주석만 보입니다. 다른 학생의 주석은 보이지 않습니다.';
  }

  (async function start() {
    if (!attachmentId) {
      setStatus('활동지 주소에 파일 ID가 없습니다. 과제 화면에서 다시 열어 주세요.', true);
      return;
    }
    try {
      const session = await api('session');
      if (!session || !session.id) throw new Error('로그인이 필요합니다. 과제 화면에서 다시 로그인해 주세요.');
      const data = await api('worksheet-annotations?' + new URLSearchParams(Object.assign(
        { attachment_id: attachmentId },
        assignmentId ? { assignment_id: assignmentId } : {},
        problemId ? { problem_id: problemId } : {}
      )).toString());
      role = data.role;
      attachment = data.attachment || {};
      annotations = Array.isArray(data.annotations) ? data.annotations : [];
      $('title').textContent = attachment.name || '활동지 주석';
      $('meta').textContent = (data.problem && data.problem.title ? data.problem.title + ' · ' : '')
        + (role === 'teacher' ? '교사 화면' : '학생 화면');
      configureKindOptions();
      setMode('text');
      updateZoomLabel();
      setStatus('활동지를 준비하는 중입니다.');
      const bytes = await loadBytes();
      if ((attachment.mime || '').includes('pdf')) {
        const library = await loadPdfjs();
        pdf = await library.getDocument({ data: new Uint8Array(bytes) }).promise;
        pageCount = pdf.numPages;
        page = 1;
        await renderPdfPage();
      } else if ((attachment.mime || '').startsWith('image/')) {
        await renderImage(bytes);
      } else {
        setStatus('이 형식은 화면 주석을 지원하지 않습니다. PNG/JPEG/PDF 활동지만 표시할 수 있습니다.', true);
      }
      setStatus('');
      await reloadAnnotations();
    } catch (error) {
      setStatus(error.message || '활동지를 열지 못했습니다.', true);
    }
  })();
})();
