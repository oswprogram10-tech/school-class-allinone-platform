'use strict';
/* Marketplace cover picker (MKCOVER): choose a picture, cut it to a cover ratio, shrink it to
   a webp of at most 300KB (long side 960px) in the browser, and send it to the server.
   Redrawing on a canvas drops the picture's EXIF data. The server checks size, type, ratio and
   owner again; nothing here is an access control.
   Pure helpers (originalAspect, cropRect, outputSize, moveByKey, extractTokens) are exported
   for Node tests. */
(function (root) {
  const MAX_BYTES = 300 * 1024;
  const LONG_SIDE = 960;
  const QUALITIES = [0.85, 0.7, 0.55];
  const MAX_FILE_BYTES = 25 * 1024 * 1024;
  const POSTER_ASPECT = { w: 3, h: 4 };

  function clamp(value, low, high) { return Math.min(Math.max(value, low), high); }

  /* "Original ratio": the picture's own ratio, held inside 2:3 (tall) .. 4:3 (wide). */
  function originalAspect(width, height) {
    if (!(width > 0) || !(height > 0)) return { w: 3, h: 4 };
    const tall = height / width;
    if (tall > 1.5) return { w: 2, h: 3 };
    if (tall < 0.75) return { w: 4, h: 3 };
    return { w: width, h: height };
  }

  /* Largest rectangle of the given aspect inside the picture. px, py (0..1) place it along the
     free axis; an axis that has no room stays put. Source pixels, whole numbers. */
  function cropRect(imgW, imgH, aspect, px, py) {
    const target = aspect.w / aspect.h;
    let w = imgW, h = Math.round(imgW / target);
    if (h > imgH) { h = imgH; w = Math.round(imgH * target); }
    w = clamp(w, 1, imgW); h = clamp(h, 1, imgH);
    return { x: Math.round((imgW - w) * clamp(px, 0, 1)), y: Math.round((imgH - h) * clamp(py, 0, 1)), w, h };
  }

  /* Size of the saved picture: long side at most 960, ratio kept inside 2:3 .. 4:3 after rounding. */
  function outputSize(cropW, cropH) {
    const scale = Math.min(1, LONG_SIDE / Math.max(cropW, cropH));
    const w = Math.max(1, Math.round(cropW * scale));
    const h = clamp(Math.round(cropH * scale), Math.ceil(w * 0.75), Math.floor(w * 1.5));
    return { w, h };
  }

  /* Arrow keys move the frame by 2% (10% with Shift). Returns the new position or null. */
  function moveByKey(pos, key, shift) {
    const step = shift ? 0.1 : 0.02;
    const next = { x: pos.x, y: pos.y };
    if (key === 'ArrowLeft') next.x -= step;
    else if (key === 'ArrowRight') next.x += step;
    else if (key === 'ArrowUp') next.y -= step;
    else if (key === 'ArrowDown') next.y += step;
    else return null;
    return { x: clamp(next.x, 0, 1), y: clamp(next.y, 0, 1) };
  }

  /* The --mk-* declarations of marketplace.css (light and dark), for pages that do not load it. */
  function extractTokens(css) {
    const pick = block => (String(block || '').match(/--mk-[a-z-]+\s*:\s*[^;}]+/g) || []).join(';');
    const light = /:root\s*\{([^}]*--mk-[^}]*)\}/.exec(css || '');
    const dark = /:root\[data-theme="dark"\]\s*\{([^}]*--mk-[^}]*)\}/.exec(css || '');
    return { light: pick(light && light[1]), dark: pick(dark && dark[1]) };
  }

  const exported = { originalAspect, cropRect, outputSize, moveByKey, extractTokens, MAX_BYTES, LONG_SIDE, QUALITIES };
  if (typeof module !== 'undefined' && module.exports) module.exports = exported;
  if (typeof document === 'undefined') return;

  /* ------------------------------------------------------------------ browser part */
  const KIND_NAME = { problem: '문항', game: '게임', class_material: '수업 자료', game_content: '게임 자료' };

  function h(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }

  async function postJson(path, body) {
    const response = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body) });
    let data = {};
    try { data = await response.json(); } catch { data = {}; }
    if (!response.ok) throw Object.assign(new Error(data.error || '요청을 완료하지 못했습니다.'), { status: response.status });
    return data;
  }

  function coverUrl(kind, id, cover) {
    return '/api/marketplace/cover?kind=' + encodeURIComponent(kind) + '&id=' + encodeURIComponent(id)
      + (cover && cover.v ? '&v=' + encodeURIComponent(cover.v) : '');
  }

  let assetsReady = null;
  /* The dialog style, and the poster colors on pages that do not load marketplace.css. */
  function ensureAssets() {
    if (assetsReady) return assetsReady;
    assetsReady = (async () => {
      if (!document.querySelector('link[href$="marketplace-cover.css"]')) {
        const link = document.createElement('link');
        link.rel = 'stylesheet'; link.href = '/marketplace-cover.css';
        document.head.append(link);
      }
      if (!getComputedStyle(document.documentElement).getPropertyValue('--mk-paper').trim()) {
        try {
          const response = await fetch('/marketplace.css', { cache: 'force-cache' });
          const tokens = extractTokens(await response.text());
          if (tokens.light) {
            const style = document.createElement('style');
            style.textContent = ':root{' + tokens.light + '}' + (tokens.dark ? ':root[data-theme="dark"]{' + tokens.dark + '}' : '');
            document.head.append(style);
          }
        } catch { /* the poster then uses the shared --tg tokens */ }
      }
    })();
    return assetsReady;
  }

  function readFileAsDataUrl(blob) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result || ''));
      reader.onerror = () => reject(new Error('그림 파일을 읽지 못했습니다.'));
      reader.readAsDataURL(blob);
    });
  }
  async function blobToBase64(blob) {
    const url = await readFileAsDataUrl(blob);
    return url.includes(',') ? url.split(',', 2)[1] : url;
  }
  function canvasBlob(canvas, quality) {
    return new Promise(resolve => canvas.toBlob(resolve, 'image/webp', quality));
  }

  async function loadImage(file) {
    if (!file || !/^image\//.test(file.type || '')) throw new Error('그림 파일(JPG, PNG, WebP 등)을 골라 주세요.');
    if (file.size > MAX_FILE_BYTES) throw new Error('그림 파일이 너무 큽니다. 25MB 이하의 그림을 골라 주세요.');
    const url = URL.createObjectURL(file);
    try {
      const image = new Image();
      image.src = url;
      await image.decode();
      if (!(image.naturalWidth > 0 && image.naturalHeight > 0)) throw new Error('empty');
      return image;
    } catch {
      throw new Error('그림 파일을 읽지 못했습니다. 다른 그림을 골라 주세요.');
    } finally {
      URL.revokeObjectURL(url);
    }
  }

  /* Cut and shrink: webp at the highest quality step that is within 300KB. */
  async function encodeCover(image, rect) {
    const size = outputSize(rect.w, rect.h);
    const canvas = document.createElement('canvas');
    canvas.width = size.w; canvas.height = size.h;
    const ctx = canvas.getContext('2d');
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(image, rect.x, rect.y, rect.w, rect.h, 0, 0, size.w, size.h);
    for (const quality of QUALITIES) {
      const blob = await canvasBlob(canvas, quality);
      if (!blob || blob.type !== 'image/webp') throw new Error('이 브라우저에서는 표지를 만들 수 없습니다. 다른 브라우저로 열어 주세요.');
      if (blob.size <= MAX_BYTES) return { blob, width: size.w, height: size.h, quality };
    }
    throw new Error('표지를 300KB 이하로 줄이지 못했습니다. 더 단순하거나 작은 그림을 골라 주세요.');
  }

  /* Open the cover dialog.
     opts.row: {type, id?, title, subject, grade_band, ...} used for the poster preview.
     opts.onSaved(result): called after the cover was saved or cleared on the server (row.id needed).
     opts.onPicked(picked|null): instead of saving, hand the choice back (share screens save it after
       the share exists). picked = {data_base64, width, height, previewUrl}. */
  async function open(opts) {
    await ensureAssets();
    const row = Object.assign({}, opts.row || {});
    const deferred = typeof opts.onPicked === 'function';
    const poster = root.MarketPoster;
    const state = { image: null, mode: 'original', pos: { x: 0.5, y: 0.5 }, choice: 'cover', busy: false };

    const dialog = h('dialog', 'mkc-dialog');
    dialog.setAttribute('aria-labelledby', 'mkc-title');
    const head = h('div', 'mkc-head');
    const heading = h('h2', '', '표지 그림 고르기'); heading.id = 'mkc-title';
    const closeButton = h('button', 'mkc-btn', '닫기'); closeButton.type = 'button';
    head.append(heading, closeButton);
    const body = h('div', 'mkc-body');

    // Left column: file, ratio mode and the cutting frame.
    const left = h('div');
    const fileLabel = h('label', 'mkc-file', '그림 파일 고르기');
    const fileInput = document.createElement('input');
    fileInput.type = 'file'; fileInput.accept = 'image/*';
    fileLabel.append(fileInput);
    const modes = h('fieldset', 'mkc-modes');
    modes.append(h('legend', '', '표지 모양'));
    const modeChoices = {};
    for (const [value, label] of [['original', '원래 비율'], ['poster', '세로 포스터(3:4)']]) {
      const wrap = h('label', 'mkc-choice');
      const radio = document.createElement('input');
      radio.type = 'radio'; radio.name = 'mkc-mode'; radio.value = value; radio.checked = value === state.mode;
      wrap.append(radio, h('span', '', label));
      modes.append(wrap);
      modeChoices[value] = radio;
    }
    const stageWrap = h('div', 'mkc-stage-wrap');
    const stageHint = h('p', 'mkc-hint', '그림을 고르면 여기에서 자를 위치를 맞출 수 있습니다.');
    stageWrap.append(stageHint);
    left.append(fileLabel, modes, stageWrap);

    // Right column: the two previews, the choice and the rights check.
    const right = h('div');
    const previews = h('div', 'mkc-previews');
    const coverFigure = h('figure', 'mkc-preview');
    const coverCanvas = document.createElement('canvas');
    const coverEmpty = h('div', 'mkc-empty', '그림을 고르면 표지가 보입니다');
    coverFigure.append(coverEmpty, h('figcaption', '', '이 표지'));
    const posterFigure = h('figure', 'mkc-preview');
    const posterCanvas = document.createElement('canvas');
    posterFigure.append(posterCanvas, h('figcaption', '', '자동 포스터'));
    previews.append(coverFigure, posterFigure);
    const choices = h('div', 'mkc-modes');
    const choiceInputs = {};
    for (const [value, label] of [['cover', '이 표지 쓰기'], ['auto', '자동 포스터 쓰기(표지 없음)']]) {
      const wrap = h('label', 'mkc-choice');
      const radio = document.createElement('input');
      radio.type = 'radio'; radio.name = 'mkc-choice'; radio.value = value; radio.checked = value === state.choice;
      wrap.append(radio, h('span', '', label));
      choices.append(wrap);
      choiceInputs[value] = radio;
    }
    const rights = h('div', 'mkc-rights');
    const rightsLabel = h('label');
    const rightsInput = document.createElement('input'); rightsInput.type = 'checkbox';
    rightsLabel.append(rightsInput, h('span', '', '표지 그림도 내가 쓸 권리가 있습니다'));
    rights.append(rightsLabel, h('p', 'mkc-hint', '학생 얼굴·이름처럼 개인정보가 보이는 그림은 쓰지 마세요.'));
    right.append(previews, choices, rights);

    const cols = h('div', 'mkc-cols'); cols.append(left, right);
    const status = h('p', 'mkc-status'); status.setAttribute('role', 'status'); status.setAttribute('aria-live', 'polite');
    const actions = h('div', 'mkc-actions');
    const cancelButton = h('button', 'mkc-btn', '취소'); cancelButton.type = 'button';
    const saveButton = h('button', 'mkc-btn primary', deferred ? '이 선택으로 정하기' : '저장'); saveButton.type = 'button';
    actions.append(cancelButton, saveButton);
    body.append(cols, status, actions);
    dialog.append(head, body);
    document.body.append(dialog);

    function say(text, isError) { status.textContent = text || ''; status.classList.toggle('error', Boolean(isError)); }
    function aspect() {
      if (!state.image) return { w: POSTER_ASPECT.w, h: POSTER_ASPECT.h };
      return state.mode === 'poster' ? POSTER_ASPECT : originalAspect(state.image.naturalWidth, state.image.naturalHeight);
    }
    function rect() {
      return cropRect(state.image.naturalWidth, state.image.naturalHeight, aspect(), state.pos.x, state.pos.y);
    }

    // The stage: the picture, scaled, with a draggable frame over it.
    let stage = null, frame = null, stageScale = 1;
    function buildStage() {
      stageWrap.replaceChildren();
      const iw = state.image.naturalWidth, ih = state.image.naturalHeight;
      // Fit the picture into the box that is really available (a phone is narrower than 380px).
      const room = Math.max((stageWrap.clientWidth || 380) - 24, 120);
      stageScale = Math.min(Math.min(380, room) / iw, 300 / ih, 1);
      stage = h('div', 'mkc-stage');
      const canvas = document.createElement('canvas');
      canvas.width = Math.round(iw * stageScale); canvas.height = Math.round(ih * stageScale);
      canvas.getContext('2d').drawImage(state.image, 0, 0, canvas.width, canvas.height);
      frame = h('div', 'mkc-frame');
      frame.tabIndex = 0;
      frame.setAttribute('role', 'slider');
      frame.setAttribute('aria-label', '자르는 틀. 끌거나 화살표 키로 움직여 위치를 맞춥니다.');
      stage.append(canvas, frame);
      stageWrap.append(stage, h('p', 'mkc-hint', '틀을 끌거나 화살표 키(Shift는 크게)로 위치를 맞추세요.'));
      let drag = null;
      frame.addEventListener('pointerdown', event => {
        const r = rect();
        drag = { sx: event.clientX, sy: event.clientY, px: state.pos.x, py: state.pos.y, r };
        frame.setPointerCapture(event.pointerId);
        event.preventDefault();
      });
      frame.addEventListener('pointermove', event => {
        if (!drag) return;
        const freeX = (iw - drag.r.w) * stageScale, freeY = (ih - drag.r.h) * stageScale;
        if (freeX > 0) state.pos.x = clamp(drag.px + (event.clientX - drag.sx) / freeX, 0, 1);
        if (freeY > 0) state.pos.y = clamp(drag.py + (event.clientY - drag.sy) / freeY, 0, 1);
        refresh();
      });
      const endDrag = () => { drag = null; };
      frame.addEventListener('pointerup', endDrag);
      frame.addEventListener('pointercancel', endDrag);
      frame.addEventListener('keydown', event => {
        const next = moveByKey(state.pos, event.key, event.shiftKey);
        if (!next) return;
        event.preventDefault();
        state.pos = next;
        refresh();
      });
    }

    const PREVIEW_W = 150;
    function refresh() {
      const a = aspect();
      if (state.image && frame) {
        const r = rect();
        frame.style.left = Math.round(r.x * stageScale) + 'px';
        frame.style.top = Math.round(r.y * stageScale) + 'px';
        frame.style.width = Math.max(Math.round(r.w * stageScale), 8) + 'px';
        frame.style.height = Math.max(Math.round(r.h * stageScale), 8) + 'px';
        frame.setAttribute('aria-valuetext', '가로 ' + Math.round(state.pos.x * 100) + '퍼센트, 세로 ' + Math.round(state.pos.y * 100) + '퍼센트');
        coverCanvas.width = PREVIEW_W * 2; coverCanvas.height = Math.round(PREVIEW_W * 2 * r.h / r.w);
        coverCanvas.getContext('2d').drawImage(state.image, r.x, r.y, r.w, r.h, 0, 0, coverCanvas.width, coverCanvas.height);
        if (coverEmpty.parentNode) coverFigure.replaceChild(coverCanvas, coverEmpty);
        coverCanvas.style.aspectRatio = r.w + ' / ' + r.h;
      }
      poster.draw(posterCanvas, row, { width: PREVIEW_W, ratio: state.image ? { w: rect().w, h: rect().h } : a, dpr: 2 });
      posterCanvas.style.aspectRatio = posterCanvas.width + ' / ' + posterCanvas.height;
    }
    dialog.showModal();
    await poster.fontsReady(getComputedStyle(document.body).fontFamily || 'sans-serif');
    refresh();

    fileInput.addEventListener('change', async () => {
      const file = fileInput.files && fileInput.files[0];
      if (!file) return;
      say('그림을 읽는 중입니다…');
      try {
        state.image = await loadImage(file);
        state.pos = { x: 0.5, y: 0.5 };
        buildStage();
        choiceInputs.cover.checked = true; state.choice = 'cover';
        refresh();
        say('');
      } catch (error) {
        state.image = null;
        say(error.message, true);
      }
    });
    for (const [value, input] of Object.entries(modeChoices)) {
      input.addEventListener('change', () => { if (input.checked) { state.mode = value; state.pos = { x: 0.5, y: 0.5 }; refresh(); } });
    }
    for (const [value, input] of Object.entries(choiceInputs)) {
      input.addEventListener('change', () => { if (input.checked) state.choice = value; });
    }

    function close() {
      if (dialog.open) dialog.close();
      dialog.remove();
    }
    closeButton.addEventListener('click', close);
    cancelButton.addEventListener('click', close);
    dialog.addEventListener('cancel', event => { event.preventDefault(); close(); });

    saveButton.addEventListener('click', async () => {
      if (state.busy) return;
      state.busy = true; saveButton.disabled = true;
      try {
        if (state.choice === 'auto') {
          if (deferred) { opts.onPicked(null); close(); return; }
          if (!opts.row || !opts.row.id) throw new Error('자료를 확인하지 못했습니다.');
          say('표지를 지우는 중입니다…');
          const result = await clear(row.type, row.id);
          if (opts.onSaved) opts.onSaved(result);
          close();
          return;
        }
        if (!state.image) throw new Error('먼저 표지로 쓸 그림을 골라 주세요.');
        if (!rightsInput.checked) throw new Error('표지 그림을 쓸 권리가 있다는 확인에 체크해 주세요.');
        say('표지를 만드는 중입니다…');
        const made = await encodeCover(state.image, rect());
        const picked = { data_base64: await blobToBase64(made.blob), width: made.width, height: made.height,
          previewUrl: URL.createObjectURL(made.blob) };
        if (deferred) { opts.onPicked(picked); close(); return; }
        if (!row.id) throw new Error('자료를 확인하지 못했습니다.');
        say('표지를 올리는 중입니다…');
        const result = await save(row.type, row.id, picked);
        URL.revokeObjectURL(picked.previewUrl);
        if (opts.onSaved) opts.onSaved(result);
        close();
      } catch (error) {
        say(error.message || '표지를 저장하지 못했습니다.', true);
      } finally {
        state.busy = false; saveButton.disabled = false;
      }
    });

    fileInput.focus();
    return dialog;
  }

  async function save(kind, shareId, picked) {
    return postJson('/api/marketplace/cover/save', { kind, share_id: shareId, data_base64: picked.data_base64,
      width: picked.width, height: picked.height });
  }
  async function clear(kind, shareId) {
    return postJson('/api/marketplace/cover/save', { kind, share_id: shareId, clear: true });
  }
  async function removeByReviewer(kind, shareId) {
    return postJson('/api/marketplace/cover/remove', { kind, share_id: shareId });
  }

  /* The "표지 그림(선택)" cell of a share screen. The cover is sent after the share exists:
     upload(kind, shareId) returns {status: 'none' | 'ok' | 'failed', message}. A failed cover
     never undoes the share. */
  function field(parent, opts) {
    opts = opts || {};
    const box = h('div', 'mkc-field');
    box.append(h('span', 'mkc-field-title', '표지 그림(선택)'));
    const rowEl = h('div', 'mkc-field-row');
    const pickButton = h('button', 'mkc-btn', '표지 고르기'); pickButton.type = 'button';
    const dropButton = h('button', 'mkc-btn', '고른 표지 빼기'); dropButton.type = 'button'; dropButton.hidden = true;
    const thumb = document.createElement('img'); thumb.alt = '고른 표지 미리 보기'; thumb.hidden = true;
    rowEl.append(pickButton, dropButton, thumb);
    box.append(rowEl, h('p', 'mkc-hint', '공유가 끝난 뒤에 올라갑니다. 올리지 못해도 공유는 그대로 되며, 나중에 내 자료에서 넣을 수 있습니다.'));
    let picked = null;
    function render() {
      thumb.hidden = !picked; dropButton.hidden = !picked;
      if (picked) thumb.src = picked.previewUrl;
      pickButton.textContent = picked ? '표지 바꾸기' : '표지 고르기';
    }
    function forget() {
      if (picked && picked.previewUrl) URL.revokeObjectURL(picked.previewUrl);
      picked = null; render();
    }
    pickButton.addEventListener('click', () => {
      open({ row: typeof opts.getRow === 'function' ? opts.getRow() : {}, onPicked: value => {
        if (picked && picked.previewUrl) URL.revokeObjectURL(picked.previewUrl);
        picked = value; render();
      } });
    });
    dropButton.addEventListener('click', forget);
    if (parent) parent.append(box);
    return {
      element: box,
      picked: () => picked,
      reset: forget,
      async upload(kind, shareId) {
        if (!picked) return { status: 'none' };
        const current = picked;
        try {
          if (!shareId) throw new Error('자료 번호를 받지 못했습니다.');
          await save(kind, shareId, current);
          forget();
          return { status: 'ok' };
        } catch (error) {
          return { status: 'failed', message: error.message || '' };
        }
      },
    };
  }

  /* Text a share screen shows after publishing: a failed cover never makes the share fail. */
  function sharedMessage(baseText, outcome) {
    if (outcome && outcome.status === 'failed') return baseText + ' 표지는 나중에 내 자료에서 넣을 수 있습니다.';
    if (outcome && outcome.status === 'ok') return baseText + ' 표지도 올렸습니다.';
    return baseText;
  }

  root.MarketCover = { open, field, save, clear, removeByReviewer, coverUrl, sharedMessage, kindName: KIND_NAME };
})(typeof window !== 'undefined' ? window : globalThis);
