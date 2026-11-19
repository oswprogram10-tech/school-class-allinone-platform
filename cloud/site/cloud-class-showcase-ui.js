'use strict';
// B17 Classroom Showcase & Moderated Comments UI (E07, E09, E11, C05).
// Class-scoped exhibition, teacher-gated work selection, and moderated peer comments.
// SHOW: media attachments (image/audio/video/document), teacher-authored works and the archive.
(() => {
  if (typeof teacherNavGroups !== 'function' || typeof studentNavGroups !== 'function'
      || typeof openUtilityPanel !== 'function') return;

  const style = document.createElement('style');
  style.textContent = `
    .showcase-page{display:grid;gap:18px}
    .showcase-page input,.showcase-page select,.showcase-page textarea{max-width:100%;box-sizing:border-box}
    .showcase-page .utility-help,.showcase-modal .utility-help{overflow-wrap:anywhere}
    .showcase-grid{display:grid;grid-template-columns:repeat(auto-fill, minmax(300px, 1fr));gap:16px;margin-top:14px}
    .showcase-item-card{padding:18px;border:1px solid var(--tg-line);border-radius:var(--tg-radius-sm);background:var(--tg-surface);color:var(--tg-text);display:grid;gap:10px;box-shadow:var(--tg-shadow);min-width:0;overflow-wrap:anywhere}
    .showcase-item-head{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap}
    .showcase-item-title{font-size:16px}
    .showcase-item-by{margin:0;font-weight:600}
    .showcase-item-meta{margin:0}
    .showcase-item-preview{font-size:14px;color:var(--tg-text);margin:4px 0;white-space:pre-wrap;line-height:1.6;overflow-wrap:anywhere}
    .showcase-item-note{font-size:12px;color:var(--tg-accent-text);background:var(--tg-accent-soft);padding:6px 10px;border-radius:6px;overflow-wrap:anywhere}
    .showcase-thumb{display:block;width:100%;aspect-ratio:4/3;object-fit:cover;border-radius:8px;background:var(--tg-surface-2)}
    .showcase-badge{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600;border:1px solid var(--tg-line)}
    .showcase-badge-published,.showcase-badge-approved{background:var(--tg-accent-soft);color:var(--tg-accent-text)}
    .showcase-badge-draft{background:var(--tg-surface-2);color:var(--tg-text-muted)}
    .showcase-badge-hidden{background:var(--tg-danger-soft);color:var(--tg-danger)}
    .showcase-badge-archived{background:var(--tg-surface-2);color:var(--tg-text-muted);border-style:dashed}
    .showcase-badge-pending{background:var(--tg-warning-soft);color:var(--tg-warning)}
    .showcase-comments-box{display:grid;gap:10px;margin-top:12px;padding:14px;background:var(--tg-surface-2);border-radius:var(--tg-radius-sm);border:1px solid var(--tg-line)}
    .showcase-comment-row{padding:10px 12px;border-radius:8px;background:var(--tg-surface);color:var(--tg-text);border:1px solid var(--tg-line);font-size:13px;line-height:1.5;overflow-wrap:anywhere}
    .showcase-comment-pending{background:var(--tg-warning-soft);border-color:var(--tg-warning)}
    .showcase-comment-head{display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:4px}
    .showcase-comment-text{color:var(--tg-text);margin-bottom:6px}
    .showcase-comment-advice{font-size:11px;color:var(--tg-warning);margin-top:4px}
    .showcase-actions{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:12px}
    .showcase-actions-tight{margin-top:6px}
    .showcase-actions-flush{margin-top:0}
    .showcase-actions-end{justify-content:flex-end}
    .showcase-tabs{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}
    .showcase-tab{min-height:38px;padding:8px 16px;border:1px solid var(--tg-line);border-radius:999px;background:var(--tg-surface);color:var(--tg-text);font:inherit;font-weight:650;cursor:pointer}
    .showcase-tab[aria-selected="true"]{background:var(--tg-accent-soft);border-color:var(--tg-accent);color:var(--tg-accent-text)}
    .showcase-modal{position:fixed;inset:0;background:color-mix(in srgb, var(--tg-text) 50%, transparent);display:flex;align-items:center;justify-content:center;z-index:9999;padding:16px;box-sizing:border-box}
    .showcase-modal-box{background:var(--tg-surface);color:var(--tg-text);border:1px solid var(--tg-line);border-radius:var(--tg-radius);padding:24px;width:100%;max-width:700px;max-height:90vh;overflow-y:auto;overflow-x:hidden;display:grid;grid-template-columns:minmax(0,1fr);gap:14px;box-sizing:border-box;align-content:start}
    .showcase-modal-box>*{min-width:0}.showcase-modal-box h2,.showcase-modal-box h3,.showcase-modal-box p{overflow-wrap:anywhere}
    .showcase-modal-box h3{margin-top:10px}
    .showcase-modal [hidden]{display:none !important}
    .showcase-modal label{display:grid;gap:6px;font-size:13px;font-weight:650;color:var(--tg-text);min-width:0}
    .showcase-modal input:not([type=radio]):not([type=checkbox]),.showcase-modal select,.showcase-modal textarea{width:100%;max-width:100%;min-height:38px;box-sizing:border-box;border:1px solid var(--tg-line);border-radius:8px;padding:8px 10px;font:inherit;background:var(--tg-surface);color:var(--tg-text)}
    .showcase-pane{display:grid;gap:14px}
    .showcase-stack{display:grid;gap:8px}
    .showcase-radio-row{display:flex;gap:8px 18px;flex-wrap:wrap}.showcase-modal .showcase-radio-row label{display:flex;align-items:center;gap:6px}
    .showcase-modal pre{white-space:pre-wrap;overflow-wrap:anywhere;max-width:100%;box-sizing:border-box}
    .showcase-preview{white-space:pre-wrap;max-height:220px;overflow:auto}
    .showcase-detail-body{padding:14px;background:var(--tg-surface-2);border:1px solid var(--tg-line);border-radius:var(--tg-radius-sm);white-space:pre-wrap;line-height:1.7;overflow-wrap:anywhere}
    .showcase-detail-body.student{padding:16px;font-size:15px;line-height:1.75}
    .showcase-strong-small{font-size:13px}
    .showcase-wrap{overflow-wrap:anywhere}
    .showcase-check-row{display:flex;align-items:center;gap:10px;min-width:0}.showcase-check-row img{width:56px;height:42px;object-fit:cover;border-radius:6px;flex:none;background:var(--tg-surface-2)}
    .showcase-modal .showcase-check-row{display:flex;align-items:center;font-weight:500}
    .showcase-file-list{display:grid;gap:8px}.showcase-file-row{display:flex;align-items:center;gap:8px 12px;flex-wrap:wrap;padding:8px 10px;border:1px solid var(--tg-line);border-radius:8px;min-width:0}
    .showcase-file-row .showcase-file-name{flex:1 1 140px;min-width:0;overflow-wrap:anywhere;font-size:13px}
    .showcase-file-row .utility-help{margin:0}
    .showcase-file-row img{width:40px;height:30px;object-fit:cover;border-radius:4px;flex:none}
    .showcase-file-error{color:var(--tg-danger)}
    .showcase-media-list{display:grid;grid-template-columns:minmax(0,1fr);gap:12px}.showcase-media-item{display:grid;gap:6px;min-width:0}
    .showcase-media-item img,.showcase-media-item video{max-width:100%;height:auto;border-radius:8px;background:var(--tg-surface-2)}
    .showcase-media-item img{cursor:zoom-in}.showcase-media-item audio{width:100%;max-width:100%}
    .showcase-doc-frame{width:100%;height:70vh;border:1px solid var(--tg-line);border-radius:8px;background:var(--tg-surface);box-sizing:border-box}
    .showcase-slide{padding:12px;border:1px solid var(--tg-line);border-radius:8px;background:var(--tg-surface);overflow-wrap:anywhere}.showcase-slide h4{margin:0 0 8px}.showcase-slide img{max-width:100%;height:auto}
    .showcase-zoom{display:grid;gap:10px}.showcase-zoom img{max-width:100%;height:auto;border-radius:8px}
    .showcase-comment-input{display:grid;gap:8px;margin-top:8px}
    .showcase-comment-input textarea{width:100%;box-sizing:border-box}
    .showcase-comment-submit{display:flex;justify-content:flex-end}
    @media(max-width:760px){.showcase-grid{grid-template-columns:minmax(0,1fr)}}
    @media(max-width:480px){.showcase-modal-box{padding:16px}}
  `;
  document.head?.append(style);

  const MB = 1024 * 1024;
  const MEDIA_LIMIT = 6;
  const FILE_KINDS = {png:'image', jpg:'image', jpeg:'image', webp:'image', mp3:'audio', m4a:'audio', wav:'audio',
    ogg:'audio', webm:'video', mp4:'video', pdf:'document', hwp:'document', hwpx:'document', pptx:'document'};
  const ACCEPT = '.png,.jpg,.jpeg,.webp,.mp3,.m4a,.wav,.ogg,.webm,.mp4,.pdf,.hwp,.hwpx,.pptx';
  const SLIDE_MIMES = new Set(['image/png', 'image/jpeg', 'image/gif', 'image/webp']);
  const STATUS_LABEL = {published:'학급 공개', hidden:'숨김', draft:'초안', archived:'보관됨'};
  const STATUS_CLASS = {published:'showcase-badge-published', hidden:'showcase-badge-hidden',
    draft:'showcase-badge-draft', archived:'showcase-badge-archived'};

  const activeClasses = () => (Array.isArray(classes) ? classes.filter(item => item.active !== false) : []);
  const safeList = value => Array.isArray(value) ? value : [];
  const enc = encodeURIComponent;
  const extOf = name => { const at = String(name || '').lastIndexOf('.'); return at < 0 ? '' : String(name).slice(at + 1).toLowerCase(); };
  const sizeLabel = bytes => bytes >= MB ? (bytes / MB).toFixed(1) + 'MB' : Math.max(1, Math.round(bytes / 1024)) + 'KB';
  const mediaUrl = (ctx, id) => '/api/essay/showcase-media?class_id=' + enc(ctx.classId)
    + '&showcase_id=' + enc(ctx.showcaseId) + '&media_id=' + enc(id);
  const mediaQuery = (ctx, id) => '?class_id=' + enc(ctx.classId) + '&showcase_id=' + enc(ctx.showcaseId) + '&media_id=' + enc(id);
  const dateLabel = value => { try { return value ? new Date(value).toLocaleDateString('ko-KR') : ''; } catch (_) { return ''; } };

  function note(parent, message) {
    const box = el('div', message, {className:'utility-notice'});
    parent.append(box);
    return box;
  }

  // Shared modal shell: scroll-safe at 390px, no Esc/outside-click close (keeps typed input), and
  // every blob URL a modal creates is revoked when it closes.
  function createModal(maxWidth) {
    const overlay = el('div', null, {className:'showcase-modal'});
    const box = el('div', null, {className:'showcase-modal-box'});
    if (maxWidth) box.style.maxWidth = maxWidth + 'px';
    overlay.append(box);
    const blobs = new Set();
    return {
      overlay, box,
      track(url) { blobs.add(url); return url; },
      release(url) { if (blobs.delete(url)) URL.revokeObjectURL(url); },
      close() { blobs.forEach(url => URL.revokeObjectURL(url)); blobs.clear(); overlay.remove(); },
      open() { document.body.append(overlay); }
    };
  }

  // ----------------------------------------------------------------- Media display
  function deletedNote(media) {
    return el('p', media.source === 'answer' ? '원본 답안 자료가 삭제되었습니다.' : '첨부 파일을 불러오지 못했습니다.',
      {className:'utility-help showcase-file-error'});
  }

  function renderSlideViewer(host, result) {
    const slides = safeList(result && result.slides);
    host.replaceChildren();
    if (!slides.length) {
      host.append(el('p', '표시할 슬라이드가 없습니다. 내려받아 확인해 주세요.', {className:'utility-help'}));
      return;
    }
    let index = 0;
    const counter = el('span', '', {className:'utility-help'});
    const body = el('div', null, {className:'showcase-slide'});
    const prev = button('이전', () => { if (index > 0) { index -= 1; draw(); } }, true);
    const nextButton = button('다음', () => { if (index < slides.length - 1) { index += 1; draw(); } }, true);
    function draw() {
      const slide = slides[index] || {};
      body.replaceChildren();
      if (slide.title) body.append(el('h4', String(slide.title)));
      safeList(slide.paragraphs).forEach(text => body.append(el('p', String(text))));
      safeList(slide.images).forEach(image => {
        const mime = String(image && image.mime || '').toLowerCase();
        const url = image && image.data_url;
        if (!SLIDE_MIMES.has(mime) || typeof url !== 'string' || !url.startsWith('data:' + mime + ';base64,')) return;
        body.append(el('img', null, {src:url, alt:String(image.name || '슬라이드 그림'), loading:'lazy'}));
      });
      counter.textContent = (index + 1) + ' / ' + slides.length;
      prev.disabled = index === 0;
      nextButton.disabled = index === slides.length - 1;
    }
    const bar = el('div', null, {className:'showcase-actions'});
    bar.append(prev, counter, nextButton);
    host.append(bar, body);
    if (result.images_truncated) host.append(el('p', '용량이 커서 일부 그림은 생략했습니다. 내려받아 확인해 주세요.', {className:'utility-help'}));
    draw();
  }

  function renderMediaGallery(container, ctx, media) {
    container.replaceChildren();
    const list = el('div', null, {className:'showcase-media-list'});
    const zoom = el('div', null, {className:'showcase-zoom', hidden:true});
    container.append(list, zoom);
    safeList(media).forEach(item => {
      const holder = el('div', null, {className:'showcase-media-item'});
      const url = mediaUrl(ctx, item.id);
      const failed = () => { holder.replaceChildren(deletedNote(item)); };
      const label = item.file_name || '첨부';
      if (item.kind === 'image') {
        const image = el('img', null, {alt:item.alt_text || label, loading:'lazy', src:url});
        image.onerror = failed;
        image.onclick = () => {
          zoom.replaceChildren();
          const big = el('img', null, {alt:item.alt_text || label, src:url});
          zoom.append(big, button('목록으로 돌아가기', () => { zoom.hidden = true; list.hidden = false; zoom.replaceChildren(); }, true));
          list.hidden = true; zoom.hidden = false;
        };
        holder.append(image);
      } else if (item.kind === 'audio') {
        const audio = el('audio', null, {controls:true, preload:'none', src:url});
        audio.onerror = failed;
        holder.append(el('span', label, {className:'utility-help'}), audio);
      } else if (item.kind === 'video') {
        const video = el('video', null, {controls:true, preload:'metadata', playsInline:true, src:url});
        video.onerror = failed;
        holder.append(el('span', label, {className:'utility-help'}), video);
      } else {
        const ext = extOf(item.file_name);
        const viewHost = el('div', null, {className:'showcase-doc-host'});
        const actions = el('div', null, {className:'showcase-actions showcase-actions-flush'});
        holder.append(el('span', label + ' (' + sizeLabel(item.byte_size || 0) + ')', {className:'utility-help'}), actions, viewHost);
        if (ext === 'pdf' || ext === 'hwp' || ext === 'hwpx') {
          let toggled = false;
          actions.append(button('보기', () => {
            toggled = !toggled;
            viewHost.replaceChildren();
            if (!toggled) return;
            viewHost.append(el('iframe', null, {className:'showcase-doc-frame', title:'문서 보기',
              src:'/showcase-doc-viewer.html' + mediaQuery(ctx, item.id)}));
          }, true));
        } else if (ext === 'pptx') {
          actions.append(button('보기', async () => {
            viewHost.replaceChildren(el('p', '슬라이드를 불러오는 중입니다.', {className:'utility-help'}));
            try {
              renderSlideViewer(viewHost, await api('showcase-media-slides' + mediaQuery(ctx, item.id)));
            } catch (error) {
              viewHost.replaceChildren(el('p', error.message || '슬라이드를 볼 수 없습니다. 내려받아 확인해 주세요.',
                {className:'utility-help showcase-file-error'}));
            }
          }, true));
        }
        actions.append(el('a', '내려받기', {href:url, download:item.file_name || 'file', className:'showcase-download'}));
      }
      list.append(holder);
    });
    return container;
  }

  function cardThumb(item, cId) {
    if (!item.cover || !item.cover.id) return null;
    const image = el('img', null, {className:'showcase-thumb', alt:'', loading:'lazy',
      src:mediaUrl({classId:cId, showcaseId:item.id}, item.cover.id)});
    image.onerror = () => image.remove();
    return image;
  }

  const baseTeacherNav = teacherNavGroups;
  teacherNavGroups = function showcaseTeacherNavGroups() {
    const groups = baseTeacherNav();
    const learn = groups.find(group => group.id === 'learn');
    if (learn && !learn.items.some(item => item.utility === 'class-showcase')) {
      learn.items.push({
        utility: 'class-showcase',
        label: '학급 작품 전시실',
        description: '교사 선정 학생 작품 전시 및 댓글 승인·검토'
      });
    }
    return groups;
  };

  const baseStudentNav = studentNavGroups;
  studentNavGroups = function showcaseStudentNavGroups() {
    const groups = baseStudentNav();
    let records = groups.find(group => group.id === 'student-records');
    if (!records) {
      records = {id:'student-records', label:'내 기록·설정', items:[]};
      groups.push(records);
    }
    if (!records.items.some(item => item.utility === 'class-showcase')) {
      records.items.push({
        utility: 'class-showcase',
        label: '우리 반 작품 전시실',
        description: '선생님이 게시한 우리 반 친구들의 작품 감상과 생각 나누기'
      });
    }
    return groups;
  };

  const baseOpenPanel = openUtilityPanel;
  openUtilityPanel = async function openShowcaseUtilityPanel(kind, group, label) {
    if (kind !== 'class-showcase') return baseOpenPanel(kind, group, label);
    try { await leaveCurrentView(); } catch (error) { showError(error); return; }
    const content = mountUtilityShell(group, label, {className: 'showcase-page'});
    if (!content) return;
    try {
      if (role === 'student') await renderStudent(content);
      else {
        await renderTeacher(content);
        const stop = watchClassChange(content, () => openUtilityPanel(kind, group, label));
        const own = cleanup; cleanup = () => { stop(); own(); };
      }
    } catch (error) {
      showError(error);
      empty(content, error.message || '작품 전시실을 불러오지 못했습니다.');
    }
    renderPrimaryNav();
  };

  // ------------------------------------------------------------------ Teacher
  async function renderTeacher(root) {
    const rooms = activeClasses();
    if (!rooms.length) {
      section(root, '학급이 없습니다', '학급을 먼저 만들고 학생을 등록해 주세요.');
      return;
    }

    if (!classId || !rooms.some(room => room.id === classId)) {
      empty(root, '위쪽에서 학급을 골라 주세요.');
      return;
    }
    const roomId = classId;

    note(root, '전시 및 댓글 원칙: 교사가 선정한 작품만 해당 학급에 공개되며, 학생 댓글은 교사의 사전 승인을 거친 뒤 게시됩니다. 외부 공개, 좋아요, 인기순위 경쟁은 일체 지원하지 않습니다.');

    const gridSection = section(root, '전시 작품 목록');
    let view = 'active';
    const tabs = el('div', null, {className:'showcase-tabs'});
    tabs.setAttribute('role', 'tablist');
    const tabButtons = {};
    [['active', '전시 중'], ['archived', '보관함']].forEach(([key, text]) => {
      const tab = el('button', text, {type:'button', className:'showcase-tab'});
      tab.setAttribute('role', 'tab');
      tab.onclick = () => { if (view === key) return; view = key; syncTabs(); loadItems(); };
      tabButtons[key] = tab;
      tabs.append(tab);
    });
    function syncTabs() {
      Object.entries(tabButtons).forEach(([key, tab]) => tab.setAttribute('aria-selected', key === view ? 'true' : 'false'));
    }
    syncTabs();
    gridSection.append(tabs);
    const gridDiv = el('div', null, {className:'showcase-grid'});
    gridSection.append(gridDiv);

    const actBox = el('div', null, {className:'showcase-actions'});
    actBox.append(button('새 전시 작품 선정·등록', () => showCreateWorkModal(roomId), true));
    gridSection.append(actBox);

    async function loadItems() {
      gridDiv.replaceChildren();
      const cId = roomId;
      const currentView = view;
      if (!cId) return;

      let items = [];
      try {
        items = await api('showcase-items?class_id=' + enc(cId) + '&view=' + currentView);
      } catch (err) {
        gridDiv.append(el('p', err.message || '작품 목록을 불러오지 못했습니다.'));
        return;
      }
      if (currentView !== view) return;

      if (!items.length) {
        gridDiv.append(el('p', currentView === 'archived' ? '보관함이 비어 있습니다.'
          : '전시 중인 작품이 없습니다. 훌륭한 학생 작품을 선정해 보세요.', {className:'utility-help'}));
        return;
      }

      items.forEach(item => {
        const itemCard = el('div', null, {className:'showcase-item-card'});
        const thumb = cardThumb(item, cId);
        if (thumb) itemCard.append(thumb);

        const status = item.status || 'draft';
        const badge = el('span', STATUS_LABEL[status] || '초안', {className: 'showcase-badge ' + (STATUS_CLASS[status] || STATUS_CLASS.draft)});

        itemCard.append(add(el('div', null, {className:'showcase-item-head'}),
          el('strong', item.title, {className:'showcase-item-title'}),
          badge
        ));

        itemCard.append(el('p', `작성: ${item.author_label || item.student_name || '학생'}`, {className:'utility-help showcase-item-by'}));
        if (item.media_count > 0) itemCard.append(el('p', `첨부 ${item.media_count}개`, {className:'utility-help showcase-item-meta'}));
        if (status === 'archived' && item.archived_at) {
          itemCard.append(el('p', `보관일: ${dateLabel(item.archived_at)}`, {className:'utility-help showcase-item-meta'}));
        }
        if (item.content_preview) {
          itemCard.append(el('p', item.content_preview + '...', {className:'showcase-item-preview'}));
        }
        if (item.teacher_note) {
          itemCard.append(el('div', `선생님 말씀: ${item.teacher_note}`, {className:'showcase-item-note'}));
        }

        const actions = el('div', null, {className:'showcase-actions showcase-actions-tight'});
        if (status === 'archived') {
          actions.append(button('상세 보기', () => showDetailModal(cId, item.id)));
          actions.append(button('복원', async () => {
            const result = await api('showcase-item-status', {class_id: cId, showcase_id: item.id, status: 'restore'});
            notice(result.status === 'hidden' ? '숨김 상태로 복원했습니다.'
              : (result.status === 'draft' ? '초안으로 복원했습니다.' : '복원했습니다.'));
            await loadItems();
          }));
        } else {
          actions.append(button('상세 및 댓글 검토', () => showDetailModal(cId, item.id)));

          const nextStatus = status === 'published' ? 'hidden' : 'published';
          const statusBtnText = status === 'published' ? '전시 숨김' : '학급에 공개';
          actions.append(button(statusBtnText, async () => {
            try {
              await api('showcase-item-status', {class_id: cId, showcase_id: item.id, status: nextStatus});
              notice(nextStatus === 'published' ? '학급에 공개했습니다!' : '작품을 숨김 처리했습니다.');
              await loadItems();
            } catch (e) { showError(e); }
          }));
          actions.append(button('보관', async () => {
            if (!await appConfirm('이 작품을 보관함으로 옮길까요? 학생에게는 보이지 않습니다.', {okLabel: '보관'})) return;
            await api('showcase-item-status', {class_id: cId, showcase_id: item.id, status: 'archived'});
            notice('작품을 보관함으로 옮겼습니다.');
            await loadItems();
          }));
        }

        itemCard.append(actions);
        gridDiv.append(itemCard);
      });
    }

    // Modal: Detail & Comment Moderation
    async function showDetailModal(cId, showcaseId) {
      const modal = createModal(700);
      const box = modal.box;

      let detail = null;
      try {
        detail = await api(`showcase-item-detail?class_id=${enc(cId)}&showcase_id=${enc(showcaseId)}`);
      } catch (err) {
        showError(err);
        return;
      }

      box.append(el('h2', detail.title));
      box.append(el('p', `작성: ${detail.author_label || detail.student_name} | 상태: ${STATUS_LABEL[detail.status] || detail.status}`, {className:'utility-help'}));

      if (detail.content_text) {
        box.append(el('div', detail.content_text, {className:'showcase-detail-body'}));
      }
      if (safeList(detail.media).length) {
        box.append(renderMediaGallery(el('div', null), {classId: cId, showcaseId}, detail.media));
      }

      box.append(el('h3', '학생 댓글 및 승인 관리'));
      const commentsDiv = el('div', null, {className:'showcase-comments-box'});
      box.append(commentsDiv);

      function renderComments() {
        commentsDiv.replaceChildren();
        const comments = safeList(detail.comments);
        if (!comments.length) {
          commentsDiv.append(el('p', '작성된 댓글이 없습니다.', {className:'utility-help'}));
          return;
        }

        comments.forEach(c => {
          const row = el('div', null, {
            className: 'showcase-comment-row ' + (c.status === 'pending' ? 'showcase-comment-pending' : '')
          });
          const head = el('div', null, {className:'showcase-comment-head'});
          head.append(el('strong', `${c.author_name} (${c.author_role === 'teacher' ? '교사' : '학생'})`));

          const statusBadge = el('span', c.status === 'approved' ? '승인됨' : (c.status === 'pending' ? '승인 대기' : statusText(c.status)), {
            className: 'showcase-badge ' + (c.status === 'approved' ? 'showcase-badge-approved' : 'showcase-badge-pending')
          });
          head.append(statusBadge);
          row.append(head);
          row.append(el('div', c.content, {className:'showcase-comment-text'}));

          const modActions = el('div', null, {className:'showcase-actions showcase-actions-tight'});
          if (c.status === 'pending') {
            modActions.append(button('승인 (공개)', async () => {
              try {
                await api('showcase-comment-moderate', {class_id: cId, comment_id: c.id, action: 'approve'});
                c.status = 'approved';
                renderComments();
              } catch (e) { showError(e); }
            }, true));
            modActions.append(button('반려 (비공개)', async () => {
              try {
                await api('showcase-comment-moderate', {class_id: cId, comment_id: c.id, action: 'reject'});
                c.status = 'rejected';
                renderComments();
              } catch (e) { showError(e); }
            }));
          } else if (c.status === 'approved') {
            modActions.append(button('숨기기', async () => {
              try {
                await api('showcase-comment-moderate', {class_id: cId, comment_id: c.id, action: 'hide'});
                c.status = 'hidden';
                renderComments();
              } catch (e) { showError(e); }
            }));
          }
          modActions.append(button('삭제', async () => {
            if (!await appConfirm('댓글을 삭제하시겠습니까?', { okLabel: '삭제', danger: true })) return;
            try {
              await api('showcase-comment-moderate', {class_id: cId, comment_id: c.id, action: 'delete'});
              detail.comments = detail.comments.filter(item => item.id !== c.id);
              renderComments();
            } catch (e) { showError(e); }
          }));

          row.append(modActions);
          commentsDiv.append(row);
        });
      }

      renderComments();

      const footer = el('div', null, {className:'showcase-actions showcase-actions-end'});
      footer.append(button('닫기', () => modal.close()));
      box.append(footer);

      modal.open();
    }

    // Modal: Create Work (student work selection or teacher-written, both with file attachments)
    async function showCreateWorkModal(cId) {
      const modal = createModal(550);
      const box = modal.box;
      box.append(el('h2', '새 전시 작품 선정 및 등록'));

      // Mode
      const modeRow = el('div', null, {className:'showcase-radio-row'});
      const radios = {};
      [['student', '학생 작품 선택'], ['teacher', '직접 작성']].forEach(([value, text]) => {
        const radio = el('input', null, {type:'radio', name:'showcaseMode', value, checked: value === 'student'});
        radios[value] = radio;
        modeRow.append(add(el('label', null), radio, el('span', text)));
      });
      box.append(modeRow);
      const studentPane = el('div', null, {className:'showcase-pane'});
      const teacherPane = el('div', null, {className:'showcase-pane', hidden:true});
      const setMode = value => {
        studentPane.hidden = value !== 'student';
        teacherPane.hidden = value !== 'teacher';
      };
      const currentMode = () => radios.teacher.checked ? 'teacher' : 'student';
      radios.student.onchange = () => { if (radios.student.checked) setMode('student'); };
      radios.teacher.onchange = () => { if (radios.teacher.checked) setMode('teacher'); };
      box.append(studentPane, teacherPane);

      // Student work selection
      const stuInput = el('select', null, {name:'showcaseStudent'});
      const workInput = el('select', null, {name:'showcaseWork'});
      const preview = el('pre', '학생을 선택한 뒤 작품을 불러와 주세요.', {className:'showcase-preview'});
      const mediaBox = el('div', null, {className:'showcase-stack', hidden:true});
      let answerChecks = [];
      let reviewedWork = '';
      let reviewedDigest = '';
      const resetReview = () => {
        reviewedWork = ''; reviewedDigest = ''; answerChecks = [];
        mediaBox.replaceChildren(); mediaBox.hidden = true;
      };

      option(stuInput, '', '학생을 선택해 주세요');
      option(workInput, '', '작품을 선택해 주세요');
      studentPane.append(add(el('label', '학생 선택'), stuInput));
      studentPane.append(add(el('label', '성장 기록의 작품'), workInput));
      studentPane.append(el('p', '성장 기록의 답안(글·그림·소리)을 선택합니다. 공개할 내용을 확인한 뒤 저장해 주세요.', {className:'utility-help'}));
      studentPane.append(button('학생 작품 불러오기', async () => {
        resetReview();
        workInput.replaceChildren(); option(workInput, '', '작품을 선택해 주세요');
        preview.textContent = '작품을 선택해 내용을 확인해 주세요.';
        if (!stuInput.value) throw new Error('학생을 선택해 주세요.');
        const selectedStudent = stuInput.value;
        const portfolio = await api('portfolio?class_id=' + enc(cId) + '&student_id=' + enc(selectedStudent));
        if (stuInput.value !== selectedStudent) return;
        const works = safeList(portfolio.version_trajectories);
        works.forEach(item => option(workInput, item.item_id,
          (item.assignment_title || '학생 작품') + ' · 버전 ' + item.version));
        if (!works.length) preview.textContent = '선택할 수 있는 답안 작품이 없습니다.';
      }, true));
      stuInput.onchange = () => { resetReview(); workInput.replaceChildren(); option(workInput, '', '작품을 다시 불러와 주세요'); preview.textContent = '학생 작품 불러오기를 눌러 주세요.'; };
      workInput.onchange = async () => {
        resetReview();
        preview.textContent = '';
        if (!workInput.value || !stuInput.value) return;
        try {
          const selectedStudent = stuInput.value, selectedWork = workInput.value;
          const result = await api('showcase-source-preview?class_id=' + enc(cId) + '&student_id=' + enc(selectedStudent) + '&version_id=' + enc(selectedWork));
          if (stuInput.value !== selectedStudent || workInput.value !== selectedWork) return;
          preview.textContent = result.title + '\n\n' + (result.content_text || '(글 없이 그림·소리로 낸 답안입니다.)');
          reviewedWork = selectedStudent + ':' + selectedWork;
          reviewedDigest = result.source_digest || '';
          const media = safeList(result.media);
          if (media.length) {
            mediaBox.append(el('strong', '함께 전시할 답안 자료', {className:'showcase-strong-small'}));
            media.forEach(item => {
              const check = el('input', null, {type:'checkbox', checked:true, name:'showcaseAnswerMedia', value:item.id});
              const row = el('label', null, {className:'showcase-check-row'});
              row.append(check);
              if (item.kind === 'image') {
                row.append(el('img', null, {alt:'', loading:'lazy', src:'/api/essay/media-download?id=' + enc(item.id)}));
              }
              row.append(el('span', (item.kind === 'audio' ? '소리 · ' : '그림 · ') + (item.file_name || '답안 자료'), {className:'showcase-wrap'}));
              mediaBox.append(row);
              answerChecks.push({id: item.id, check});
            });
            mediaBox.hidden = false;
          }
        } catch (error) { showError(error); }
      };
      studentPane.append(preview, mediaBox);

      // Teacher-written work
      const titleInput = el('input', null, {type:'text', name:'showcaseTitle', maxLength:120, placeholder:'작품 제목'});
      const bodyInput = el('textarea', null, {name:'showcaseBody', rows:6, placeholder:'본문 (파일만 올릴 때는 비워도 됩니다)'});
      teacherPane.append(add(el('label', '제목'), titleInput));
      teacherPane.append(add(el('label', '본문'), bodyInput));

      // Common: attachments
      const fileInput = el('input', null, {type:'file', multiple:true, accept:ACCEPT, name:'showcaseFiles'});
      const fileHelp = el('p', '그림·소리·문서는 5MB, 영상은 50MB까지, 작품당 6개', {className:'utility-help'});
      const uploadStatus = el('p', '', {className:'utility-help'});
      const fileList = el('div', null, {className:'showcase-file-list'});
      box.append(add(el('label', '파일 첨부'), fileInput), fileHelp, uploadStatus, fileList);

      const noteInput = el('textarea', null, {rows: 2, placeholder:'교사 추천 코멘트 (예: 관찰 근거가 매우 뛰어난 작품입니다)'});
      const selStatus = el('select', null);
      selStatus.append(el('option', '초안 저장 (draft)', {value:'draft'}));
      selStatus.append(el('option', '학급에 공개', {value:'published'}));
      box.append(add(el('label', '선생님 추천 말씀'), noteInput));
      box.append(add(el('label', '전시 상태'), selStatus));

      const uploads = [];
      let uploadSeq = 0;
      let running = false;
      let saving = false;
      const liveUploads = () => uploads.filter(item => item.status !== 'error');
      const answerIds = () => answerChecks.filter(item => item.check.checked).map(item => item.id);

      function fileProblem(file) {
        const name = String(file.name || '');
        const ext = extOf(name);
        if (!name || name.length > 150 || /[\\/\r\n\0]/.test(name) || name.startsWith('.')) return '파일 이름을 확인해 주세요.';
        if (!FILE_KINDS[ext]) return '올릴 수 없는 형식입니다. (그림·소리·영상·PDF·한글·PPTX만 가능)';
        const limit = FILE_KINDS[ext] === 'video' ? 50 * MB : 5 * MB;
        if (!file.size) return '빈 파일입니다.';
        if (file.size > limit) return (FILE_KINDS[ext] === 'video' ? '영상은 50MB' : '그림·소리·문서는 5MB') + '까지 올릴 수 있습니다.';
        if (liveUploads().length + answerIds().length >= MEDIA_LIMIT) return '작품당 첨부는 6개까지입니다.';
        return '';
      }

      async function sha256Hex(blob) {
        const subtle = globalThis.crypto && globalThis.crypto.subtle;
        if (!subtle) throw new Error('이 브라우저에서는 파일을 올릴 수 없습니다. 다른 브라우저를 사용해 주세요.');
        const digest = new Uint8Array(await subtle.digest('SHA-256', await blob.arrayBuffer()));
        return Array.from(digest, byte => byte.toString(16).padStart(2, '0')).join('');
      }
      function toBase64(blob) {
        return new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(String(reader.result).split(',')[1] || '');
          reader.onerror = () => reject(new Error('파일을 읽지 못했습니다.'));
          reader.readAsDataURL(blob);
        });
      }

      function renderFiles() {
        fileList.replaceChildren();
        const total = uploads.filter(item => item.status !== 'error').length;
        const finished = uploads.filter(item => item.status === 'done').length;
        const busy = uploads.some(item => item.status === 'queued' || item.status === 'uploading');
        uploadStatus.textContent = busy ? `올리는 중 ${Math.min(finished + 1, total)}/${total}` : '';
        uploads.forEach(item => {
          const row = el('div', null, {className:'showcase-file-row'});
          if (item.thumb) row.append(el('img', null, {src:item.thumb, alt:''}));
          row.append(el('span', `${item.name} (${sizeLabel(item.size)})`, {className:'showcase-file-name'}));
          const state = item.status === 'error' ? item.message
            : (item.status === 'done' ? '올림 완료'
              : (item.status === 'uploading' ? `올리는 중 (조각 ${item.done}/${item.total || '?'})` : '기다리는 중'));
          row.append(el('span', state, {className:'utility-help' + (item.status === 'error' ? ' showcase-file-error' : '')}));
          row.append(button('빼기', async () => {
            item.cancelled = true;
            uploads.splice(uploads.indexOf(item), 1);
            if (item.thumb) modal.release(item.thumb);
            renderFiles();
            if (item.mediaId) {
              try { await api('showcase-media-discard', {class_id: cId, media_id: item.mediaId}); } catch (error) { /* The server sweeps it after 24 hours. */ }
            }
          }, true));
          fileList.append(row);
        });
      }

      async function uploadOne(item) {
        item.status = 'uploading'; item.done = 0; renderFiles();
        const sha256 = await sha256Hex(item.file);
        const start = await api('showcase-media-upload-start', {class_id: cId, file_name: item.name, size: item.size, sha256});
        item.total = start.total_chunks; renderFiles();
        for (let index = 0; index < start.total_chunks; index += 1) {
          if (item.cancelled) return;
          const piece = item.file.slice(index * start.chunk_size, (index + 1) * start.chunk_size);
          await api('showcase-media-upload-chunk', {session_id: start.session_id, chunk_index: index,
            data_b64: await toBase64(piece), chunk_sha256: await sha256Hex(piece)});
          item.done = index + 1; renderFiles();
        }
        if (item.cancelled) return;
        const result = await api('showcase-media-upload-complete', {session_id: start.session_id});
        item.mediaId = result.media_id;
        item.status = 'done';
        if (item.cancelled) {
          try { await api('showcase-media-discard', {class_id: cId, media_id: item.mediaId}); } catch (error) { /* swept later */ }
        }
      }

      async function runQueue() {
        if (running) return;
        running = true;
        try {
          for (;;) {
            const item = uploads.find(entry => entry.status === 'queued');
            if (!item) break;
            try { await uploadOne(item); } catch (error) {
              item.status = 'error'; item.message = error.message || '올리지 못했습니다.';
            }
            renderFiles();
          }
        } finally { running = false; renderFiles(); }
      }

      fileInput.onchange = () => {
        const picked = Array.from(fileInput.files || []);
        picked.forEach(file => {
          const problem = fileProblem(file);
          const item = {id: ++uploadSeq, file, name: file.name, size: file.size, status: problem ? 'error' : 'queued',
            message: problem, mediaId: '', done: 0, total: 0, cancelled: false, thumb: ''};
          if (!problem && FILE_KINDS[extOf(file.name)] === 'image') item.thumb = modal.track(URL.createObjectURL(file));
          uploads.push(item);
        });
        try { fileInput.value = ''; } catch (_) { /* Some browsers refuse; the next pick still works. */ }
        renderFiles();
        runQueue();
      };

      const students = await api('students?class_id=' + enc(cId));
      safeList(students).forEach(student => option(stuInput, student.id, (student.number || '') + ' ' + (student.name || '학생')));

      const footer = el('div', null, {className:'showcase-actions showcase-actions-end'});
      footer.append(button('취소', async () => {
        const pending = uploads.filter(item => item.mediaId).map(item => item.mediaId);
        uploads.forEach(item => { item.cancelled = true; });
        modal.close();
        await Promise.allSettled(pending.map(id => api('showcase-media-discard', {class_id: cId, media_id: id})));
      }));
      const saveButton = button('저장', async () => {
        if (saving) return;
        if (uploads.some(item => item.status === 'queued' || item.status === 'uploading')) {
          throw new Error('파일을 올리는 중입니다. 끝난 뒤 저장해 주세요.');
        }
        if (uploads.some(item => item.status === 'error')) throw new Error('올리지 못한 파일은 "빼기"로 지운 뒤 저장해 주세요.');
        const uploadIds = uploads.filter(item => item.mediaId).map(item => item.mediaId);
        let payload;
        if (currentMode() === 'teacher') {
          const title = titleInput.value.trim();
          if (!title) throw new Error('작품 제목을 입력해 주세요.');
          if (!bodyInput.value.trim() && !uploadIds.length) throw new Error('본문을 쓰거나 파일을 첨부해 주세요.');
          if (uploadIds.length > MEDIA_LIMIT) throw new Error('작품당 첨부는 6개까지입니다.');
          payload = {class_id: cId, author_kind: 'teacher', title, content_text: bodyInput.value.trim(),
            upload_media_ids: uploadIds, teacher_note: noteInput.value.trim(), status: selStatus.value};
        } else {
          if (!workInput.value || !reviewedDigest || reviewedWork !== stuInput.value + ':' + workInput.value) throw new Error('작품 내용을 먼저 확인해 주세요.');
          const chosen = answerIds();
          if (chosen.length + uploadIds.length > MEDIA_LIMIT) throw new Error('작품당 첨부는 6개까지입니다.');
          payload = {class_id: cId, author_kind: 'student', student_id: stuInput.value, source_version_id: workInput.value,
            source_digest: reviewedDigest, answer_media_ids: chosen, upload_media_ids: uploadIds,
            teacher_note: noteInput.value.trim(), status: selStatus.value};
        }
        saving = true; saveButton.disabled = true;
        try {
          await api('showcase-item-save', payload);
          notice('전시 작품을 저장했습니다!');
          uploads.forEach(item => { item.cancelled = true; });
          modal.close();
          await loadItems();
        } finally { saving = false; saveButton.disabled = false; }
      }, true);
      footer.append(saveButton);
      box.append(footer);

      modal.open();
    }

    await loadItems();
  }

  // ------------------------------------------------------------------ Student
  async function renderStudent(root) {
    const rooms = safeList(await api('memberships'));
    let classId = rooms[0]?.id || '';

    const header = section(root, '우리 반 작품 전시실', '선생님이 공개해 주신 우리 반 친구들의 멋진 작품을 감상하고 격려의 댓글을 남겨보세요.');
    const classPicker = el('select', null, {name:'showcaseClass'});
    rooms.forEach(room => option(classPicker, room.id, room.name || '학급'));
    header.append(labelled('학급 선택', classPicker));
    classPicker.onchange = () => { classId = classPicker.value; loadStudentShowcase().catch(showError); };
    note(root, '따뜻한 배움 공간: 내가 남긴 댓글은 선생님의 확인(승인)을 거친 후에 우리 반 친구들에게 보입니다. 타인을 비난하거나 상처 주는 말은 삼가주세요.');

    const gridSection = section(root, '전시된 작품');
    const gridDiv = el('div', null, {className:'showcase-grid'});
    gridSection.append(gridDiv);

    async function loadStudentShowcase() {
      gridDiv.replaceChildren();
      if (!classId) {
        gridDiv.append(el('p', '소속된 학급 정보를 확인할 수 없습니다.'));
        return;
      }

      let items = [];
      try {
        items = await api('showcase-items?class_id=' + enc(classId));
      } catch (err) {
        gridDiv.append(el('p', err.message || '작품 목록을 불러오지 못했습니다.'));
        return;
      }

      if (!items.length) {
        gridDiv.append(el('p', '현재 전시 중인 작품이 없습니다.', {className:'utility-help'}));
        return;
      }

      items.forEach(item => {
        const itemCard = el('div', null, {className:'showcase-item-card'});
        const thumb = cardThumb(item, classId);
        if (thumb) itemCard.append(thumb);
        itemCard.append(el('strong', item.title, {className:'showcase-item-title'}));
        itemCard.append(el('p', `작성: ${item.author_label || item.student_name || '학생'}`, {className:'utility-help showcase-item-by'}));
        if (item.media_count > 0) itemCard.append(el('p', `첨부 ${item.media_count}개`, {className:'utility-help showcase-item-meta'}));
        if (item.content_preview) {
          itemCard.append(el('p', item.content_preview + '...', {className:'showcase-item-preview'}));
        }
        if (item.teacher_note) {
          itemCard.append(el('div', `선생님 말씀: ${item.teacher_note}`, {className:'showcase-item-note'}));
        }

        const actions = el('div', null, {className:'showcase-actions showcase-actions-tight'});
        actions.append(button('작품 감상 및 댓글 쓰기', () => showStudentDetailModal(classId, item.id), true));
        itemCard.append(actions);

        gridDiv.append(itemCard);
      });
    }

    // Modal: Student Detail View & Write Comment
    async function showStudentDetailModal(cId, showcaseId) {
      const modal = createModal(650);
      const box = modal.box;

      let detail = null;
      try {
        detail = await api(`showcase-item-detail?class_id=${enc(cId)}&showcase_id=${enc(showcaseId)}`);
      } catch (err) {
        showError(err);
        return;
      }

      box.append(el('h2', detail.title));
      box.append(el('p', `작성: ${detail.author_label || detail.student_name}`, {className:'utility-help'}));

      if (detail.content_text) {
        box.append(el('div', detail.content_text, {className:'showcase-detail-body student'}));
      }
      if (safeList(detail.media).length) {
        box.append(renderMediaGallery(el('div', null), {classId: cId, showcaseId}, detail.media));
      }

      box.append(el('h3', '친구들의 생각과 응원'));
      const commentsDiv = el('div', null, {className:'showcase-comments-box'});
      box.append(commentsDiv);

      function renderComments() {
        commentsDiv.replaceChildren();
        const comments = safeList(detail.comments);
        if (!comments.length) {
          commentsDiv.append(el('p', '아직 등록된 댓글이 없습니다. 첫 응원의 말을 남겨보세요!', {className:'utility-help'}));
          return;
        }

        comments.forEach(c => {
          const row = el('div', null, {
            className: 'showcase-comment-row ' + (c.status === 'pending' ? 'showcase-comment-pending' : '')
          });
          const head = el('div', null, {className:'showcase-comment-head'});
          head.append(el('strong', c.author_name));
          if (c.status === 'pending') {
            head.append(el('span', '선생님 확인 중', {className:'showcase-badge showcase-badge-pending'}));
          }
          row.append(head);
          row.append(el('div', c.content, {className:'showcase-comment-text'}));
          if (c.teacher_moderation_note) {
            row.append(el('div', `선생님 조언: ${c.teacher_moderation_note}`, {className:'showcase-comment-advice'}));
          }
          commentsDiv.append(row);
        });
      }

      renderComments();

      // Comment input
      const inputSection = el('div', null, {className:'showcase-comment-input'});
      const textarea = el('textarea', null, {rows: 2, placeholder:'작품에 대한 생각이나 따뜻한 격려의 말을 적어보세요 (최대 300자)'});
      inputSection.append(textarea);

      const submitBtn = button('댓글 등록', async () => {
        const text = textarea.value.trim();
        if (!text) { appAlert('댓글 내용을 입력해 주세요.'); return; }
        submitBtn.disabled = true;
        try {
          const res = await api('showcase-comment-submit', {
            class_id: cId,
            showcase_id: showcaseId,
            content: text
          });
          notice(res.message);
          textarea.value = '';
          // Add locally to list as pending
          detail.comments.push({
            id: res.id,
            author_name: '나',
            author_role: 'student',
            content: text,
            status: 'pending'
          });
          renderComments();
        } catch (e) { showError(e); }
        finally { submitBtn.disabled = false; }
      }, true);

      inputSection.append(add(el('div', null, {className:'showcase-comment-submit'}), submitBtn));
      box.append(inputSection);

      const footer = el('div', null, {className:'showcase-actions showcase-actions-end'});
      footer.append(button('닫기', () => modal.close()));
      box.append(footer);

      modal.open();
    }

    await loadStudentShowcase();
  }
})();
