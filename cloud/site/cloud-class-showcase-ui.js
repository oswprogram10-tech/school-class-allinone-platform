'use strict';
// B17 Classroom Showcase & Moderated Comments UI (E07, E09, E11, C05).
// Class-scoped exhibition, teacher-gated work selection, and moderated peer comments.
(() => {
  if (typeof teacherNavGroups !== 'function' || typeof studentNavGroups !== 'function'
      || typeof openUtilityPanel !== 'function') return;

  const style = document.createElement('style');
  style.textContent = `
    .showcase-page{display:grid;gap:18px}.showcase-card{padding:20px;border:1px solid #dfe7ec;border-radius:14px;background:#fff}
    .showcase-card h2,.showcase-card h3{margin:0 0 8px}.showcase-help{color:#687985;line-height:1.65;font-size:13px}
    .showcase-controls{display:flex;align-items:end;gap:12px;flex-wrap:wrap}.showcase-page label{display:grid;gap:6px;font-size:13px;font-weight:650;color:#455762}
    .showcase-page input,.showcase-page select,.showcase-page textarea{min-height:38px;border:1px solid #d7e0e6;border-radius:8px;padding:8px 10px;font:inherit;background:#fff;color:#243440}
    .showcase-grid{display:grid;grid-template-columns:repeat(auto-fill, minmax(300px, 1fr));gap:16px;margin-top:14px}
    .showcase-item-card{padding:18px;border:1px solid #e2e8f0;border-radius:12px;background:#fff;display:grid;gap:10px;box-shadow:0 2px 6px rgba(0,0,0,0.03)}
    .showcase-badge{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600}
    .showcase-badge-published{background:#dcfce7;color:#166534}
    .showcase-badge-draft{background:#f1f5f9;color:#64748b}
    .showcase-badge-hidden{background:#fee2e2;color:#991b1b}
    .showcase-badge-pending{background:#fef3c7;color:#92400e}
    .showcase-badge-approved{background:#e0f2fe;color:#075985}
    .showcase-comments-box{display:grid;gap:10px;margin-top:12px;padding:14px;background:#f8fafc;border-radius:10px;border:1px solid #e2e8f0}
    .showcase-comment-row{padding:10px 12px;border-radius:8px;background:#fff;border:1px solid #e2e8f0;font-size:13px;line-height:1.5}
    .showcase-comment-pending{background:#fffbeb;border-color:#fde68a}
    .showcase-actions{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:12px}
    .showcase-notice{padding:12px 14px;border-radius:9px;background:#eff6ff;border:1px solid #bfdbfe;color:#1e40af;font-size:13px;line-height:1.6}
    @media(max-width:760px){.showcase-card{padding:16px}.showcase-grid{grid-template-columns:1fr}}
  `;
  document.head?.append(style);

  const activeClasses = () => (Array.isArray(classes) ? classes.filter(item => item.active !== false) : []);
  const safeList = value => Array.isArray(value) ? value : [];

  function section(parent, title, description) {
    const box = card(parent, title);
    if (description) box.append(el('p', description, {className:'showcase-help'}));
    return box;
  }

  function note(parent, message) {
    const box = el('div', message, {className:'showcase-notice'});
    parent.append(box);
    return box;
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
    try {
      await beforeNavigate();
      beforeNavigate = async()=>{};
      cleanup(); cleanup=()=>{};
    } catch (error) { showError(error); return; }
    setNavContext(group, label);
    const root = $('workspace');
    if (!root) return;
    root.replaceChildren();
    const context = el('div', null, {className:'page-context'});
    context.append(el('span', navContext.group), el('span', '/', {className:'context-separator'}),
                   el('strong', navContext.label));
    const content = el('div', null, {className:'utility-view showcase-page'});
    add(root, context, content);
    try {
      if (role === 'student') await renderStudent(content);
      else await renderTeacher(content);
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

    const pickerBox = section(root, '학급 작품 전시 및 댓글 관리');
    const controls = el('div', null, {className:'showcase-controls'});
    const classId = window.selectedClassId || rooms[0].id;
    const roomSelect = el('select', null);
    rooms.forEach(room => roomSelect.append(el('option', room.name || room.id, {value: room.id})));
    if (classId && rooms.some(r => r.id === classId)) roomSelect.value = classId;

    controls.append(add(el('label', '학급 선택'), roomSelect));
    pickerBox.append(controls);

    note(root, '전시 및 댓글 원칙: 교사가 선정한 작품만 해당 학급에 공개되며, 학생 댓글은 교사의 사전 승인을 거친 뒤 게시됩니다. 외부 공개, 좋아요, 인기순위 경쟁은 일체 지원하지 않습니다.');

    const gridSection = section(root, '전시 작품 목록');
    const gridDiv = el('div', null, {className:'showcase-grid'});
    gridSection.append(gridDiv);

    const actBox = el('div', null, {className:'showcase-actions'});
    actBox.append(button('새 전시 작품 선정·등록', () => showCreateWorkModal(roomSelect.value), true));
    gridSection.append(actBox);

    roomSelect.addEventListener('change', () => loadItems());

    async function loadItems() {
      gridDiv.replaceChildren();
      const cId = roomSelect.value;
      if (!cId) return;

      let items = [];
      try {
        items = await api('showcase-items?class_id=' + encodeURIComponent(cId));
      } catch (err) {
        gridDiv.append(el('p', err.message || '작품 목록을 불러오지 못했습니다.'));
        return;
      }

      if (!items.length) {
        gridDiv.append(el('p', '전시 중인 작품이 없습니다. 훌륭한 학생 작품을 선정해 보세요.', {className:'showcase-help'}));
        return;
      }

      items.forEach(item => {
        const itemCard = el('div', null, {className:'showcase-item-card'});

        const badgeClass = item.status === 'published' ? 'showcase-badge-published' : (item.status === 'hidden' ? 'showcase-badge-hidden' : 'showcase-badge-draft');
        const badgeText = item.status === 'published' ? '학급 공개' : (item.status === 'hidden' ? '숨김' : '초안');
        const badge = el('span', badgeText, {className: 'showcase-badge ' + badgeClass});

        itemCard.append(add(el('div', null, {style:'display:flex;justify-content:space-between;align-items:center;'}),
          el('strong', item.title, {style:'font-size:16px;'}),
          badge
        ));

        itemCard.append(el('p', `작성 학생: ${item.student_name}`, {className:'showcase-help', style:'margin:0;font-weight:600;'}));
        if (item.content_preview) {
          itemCard.append(el('p', item.content_preview + '...', {style:'font-size:14px;color:#334155;margin:4px 0;white-space:pre-wrap;'}));
        }
        if (item.teacher_note) {
          itemCard.append(el('div', `선생님 말씀: ${item.teacher_note}`, {style:'font-size:12px;color:#1e40af;background:#eff6ff;padding:6px 10px;border-radius:6px;'}));
        }

        const actions = el('div', null, {className:'showcase-actions', style:'margin-top:6px;'});
        actions.append(button('상세 및 댓글 검토', () => showDetailModal(cId, item.id)));

        const nextStatus = item.status === 'published' ? 'hidden' : 'published';
        const statusBtnText = item.status === 'published' ? '전시 숨김' : '학급에 공개';
        actions.append(button(statusBtnText, async () => {
          try {
            await api('showcase-item-status', {class_id: cId, showcase_id: item.id, status: nextStatus});
            notice(nextStatus === 'published' ? '학급에 공개했습니다!' : '작품을 숨김 처리했습니다.');
            await loadItems();
          } catch (e) { showError(e); }
        }));

        itemCard.append(actions);
        gridDiv.append(itemCard);
      });
    }

    // Modal: Detail & Comment Moderation
    async function showDetailModal(cId, showcaseId) {
      const modal = el('div', null, {
        style:'position:fixed;inset:0;background:rgba(0,0,0,0.5);display:flex;align-items:center;justify-content:center;z-index:9999;padding:16px;'
      });
      const box = el('div', null, {
        style:'background:#fff;border-radius:14px;padding:24px;width:100%;max-width:700px;max-height:90vh;overflow-y:auto;display:grid;gap:14px;'
      });
      modal.append(box);

      let detail = null;
      try {
        detail = await api(`showcase-item-detail?class_id=${encodeURIComponent(cId)}&showcase_id=${encodeURIComponent(showcaseId)}`);
      } catch (err) {
        showError(err);
        modal.remove();
        return;
      }

      box.append(el('h2', detail.title));
      box.append(el('p', `작성자: ${detail.student_name} | 상태: ${detail.status === 'published' ? '공개 중' : detail.status}`, {className:'showcase-help'}));

      const contentBox = el('div', detail.content_text, {
        style:'padding:14px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;white-space:pre-wrap;line-height:1.7;'
      });
      box.append(contentBox);

      box.append(el('h3', '학생 댓글 및 승인 관리', {style:'margin-top:10px;'}));
      const commentsDiv = el('div', null, {className:'showcase-comments-box'});
      box.append(commentsDiv);

      function renderComments() {
        commentsDiv.replaceChildren();
        const comments = safeList(detail.comments);
        if (!comments.length) {
          commentsDiv.append(el('p', '작성된 댓글이 없습니다.', {className:'showcase-help'}));
          return;
        }

        comments.forEach(c => {
          const row = el('div', null, {
            className: 'showcase-comment-row ' + (c.status === 'pending' ? 'showcase-comment-pending' : '')
          });
          const head = el('div', null, {style:'display:flex;justify-content:space-between;margin-bottom:4px;'});
          head.append(el('strong', `${c.author_name} (${c.author_role === 'teacher' ? '교사' : '학생'})`));

          const statusBadge = el('span', c.status === 'approved' ? '승인됨' : (c.status === 'pending' ? '승인 대기' : c.status), {
            className: 'showcase-badge ' + (c.status === 'approved' ? 'showcase-badge-approved' : 'showcase-badge-pending')
          });
          head.append(statusBadge);
          row.append(head);
          row.append(el('div', c.content, {style:'color:#1e293b;margin-bottom:6px;'}));

          const modActions = el('div', null, {className:'showcase-actions', style:'margin-top:6px;'});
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

      const footer = el('div', null, {className:'showcase-actions', style:'justify-content:flex-end;margin-top:14px;'});
      footer.append(button('닫기', () => modal.remove()));
      box.append(footer);

      document.body.append(modal);
    }

    // Modal: Create Work
    async function showCreateWorkModal(cId) {
      const modal = el('div', null, {
        style:'position:fixed;inset:0;background:rgba(0,0,0,0.5);display:flex;align-items:center;justify-content:center;z-index:9999;padding:16px;'
      });
      const box = el('div', null, {
        style:'background:#fff;border-radius:14px;padding:24px;width:100%;max-width:550px;display:grid;gap:14px;'
      });
      modal.append(box);

      box.append(el('h2', '새 전시 작품 선정 및 등록'));

      const stuInput = el('select', null, {name:'showcaseStudent'});
      const workInput = el('select', null, {name:'showcaseWork'});
      const preview = el('pre', '학생을 선택한 뒤 작품을 불러와 주세요.', {style:'white-space:pre-wrap;max-height:220px;overflow:auto;'});
      let reviewedWork = '';
      let reviewedDigest = '';
      const noteInput = el('textarea', null, {rows: 2, placeholder:'교사 추천 코멘트 (예: 관찰 근거가 매우 뛰어난 작품입니다)'});

      const selStatus = el('select', null);
      selStatus.append(el('option', '초안 저장 (draft)', {value:'draft'}));
      selStatus.append(el('option', '학급에 공개', {value:'published'}));

      option(stuInput, '', '학생을 선택해 주세요');
      option(workInput, '', '작품을 선택해 주세요');
      box.append(add(el('label', '학생 선택'), stuInput));
      box.append(add(el('label', '성장 기록의 작품'), workInput));
      box.append(el('p', '성장 기록의 글이 있는 답안 작품을 선택합니다. 공개할 내용을 확인한 뒤 저장해 주세요.', {className:'showcase-help'}));
      box.append(button('학생 작품 불러오기', async () => {
        reviewedWork = ''; reviewedDigest = '';
        workInput.replaceChildren(); option(workInput, '', '작품을 선택해 주세요');
        preview.textContent = '작품을 선택해 내용을 확인해 주세요.';
        if (!stuInput.value) throw new Error('학생을 선택해 주세요.');
        const selectedStudent = stuInput.value;
        const portfolio = await api('portfolio?class_id=' + encodeURIComponent(cId) + '&student_id=' + encodeURIComponent(selectedStudent));
        if (stuInput.value !== selectedStudent) return;
        const works = safeList(portfolio.version_trajectories).filter(item => String(item.excerpt || '').trim());
        works.forEach(item => option(workInput, item.item_id,
          (item.assignment_title || '학생 작품') + ' · 버전 ' + item.version));
        if (!works.length) preview.textContent = '선택할 수 있는 글 답안 작품이 없습니다.';
      }, true));
      stuInput.onchange = () => { reviewedWork = ''; reviewedDigest = ''; workInput.replaceChildren(); option(workInput, '', '작품을 다시 불러와 주세요'); preview.textContent = '학생 작품 불러오기를 눌러 주세요.'; };
      workInput.onchange = async () => {
        reviewedWork = ''; reviewedDigest = '';
        preview.textContent = '';
        if (!workInput.value || !stuInput.value) return;
        try {
          const selectedStudent = stuInput.value, selectedWork = workInput.value;
          const result = await api('showcase-source-preview?class_id=' + encodeURIComponent(cId) + '&student_id=' + encodeURIComponent(selectedStudent) + '&version_id=' + encodeURIComponent(selectedWork));
          if (stuInput.value !== selectedStudent || workInput.value !== selectedWork) return;
          preview.textContent = result.title + '\n\n' + result.content_text;
          reviewedWork = selectedStudent + ':' + selectedWork;
          reviewedDigest = result.source_digest || '';
        } catch (error) { showError(error); }
      };
      box.append(preview);
      box.append(add(el('label', '선생님 추천 말씀'), noteInput));
      box.append(add(el('label', '전시 상태'), selStatus));
      const students = await api('students?class_id=' + encodeURIComponent(cId));
      safeList(students).forEach(student => option(stuInput, student.id, (student.number || '') + ' ' + (student.name || '학생')));

      const footer = el('div', null, {className:'showcase-actions', style:'justify-content:flex-end;margin-top:10px;'});
      footer.append(button('취소', () => modal.remove()));
      footer.append(button('저장', async () => {
        try {
          if (!workInput.value || !reviewedDigest || reviewedWork !== stuInput.value + ':' + workInput.value) throw new Error('작품 내용을 먼저 확인해 주세요.');
          await api('showcase-item-save', {
            class_id: cId,
            student_id: stuInput.value,
            source_version_id: workInput.value,
            source_digest: reviewedDigest,
            teacher_note: noteInput.value.trim(),
            status: selStatus.value
          });
          notice('전시 작품을 저장했습니다!');
          modal.remove();
          await loadItems();
        } catch (e) { showError(e); }
      }, true));
      box.append(footer);

      document.body.append(modal);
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
    header.append(add(el('label', '학급 선택'), classPicker));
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
        items = await api('showcase-items?class_id=' + encodeURIComponent(classId));
      } catch (err) {
        gridDiv.append(el('p', err.message || '작품 목록을 불러오지 못했습니다.'));
        return;
      }

      if (!items.length) {
        gridDiv.append(el('p', '현재 전시 중인 작품이 없습니다.', {className:'showcase-help'}));
        return;
      }

      items.forEach(item => {
        const itemCard = el('div', null, {className:'showcase-item-card'});
        itemCard.append(el('strong', item.title, {style:'font-size:16px;color:#1e1b4b;'}));
        itemCard.append(el('p', `작성: ${item.student_name}`, {className:'showcase-help', style:'margin:0;font-weight:600;'}));
        if (item.content_preview) {
          itemCard.append(el('p', item.content_preview + '...', {style:'font-size:14px;color:#334155;margin:4px 0;line-height:1.6;'}));
        }
        if (item.teacher_note) {
          itemCard.append(el('div', `선생님 말씀: ${item.teacher_note}`, {style:'font-size:12px;color:#1e40af;background:#eff6ff;padding:6px 10px;border-radius:6px;'}));
        }

        const actions = el('div', null, {className:'showcase-actions', style:'margin-top:6px;'});
        actions.append(button('작품 감상 및 댓글 쓰기', () => showStudentDetailModal(classId, item.id), true));
        itemCard.append(actions);

        gridDiv.append(itemCard);
      });
    }

    // Modal: Student Detail View & Write Comment
    async function showStudentDetailModal(cId, showcaseId) {
      const modal = el('div', null, {
        style:'position:fixed;inset:0;background:rgba(0,0,0,0.5);display:flex;align-items:center;justify-content:center;z-index:9999;padding:16px;'
      });
      const box = el('div', null, {
        style:'background:#fff;border-radius:14px;padding:24px;width:100%;max-width:650px;max-height:90vh;overflow-y:auto;display:grid;gap:14px;'
      });
      modal.append(box);

      let detail = null;
      try {
        detail = await api(`showcase-item-detail?class_id=${encodeURIComponent(cId)}&showcase_id=${encodeURIComponent(showcaseId)}`);
      } catch (err) {
        showError(err);
        modal.remove();
        return;
      }

      box.append(el('h2', detail.title));
      box.append(el('p', `작성자: ${detail.student_name}`, {className:'showcase-help'}));

      const contentBox = el('div', detail.content_text, {
        style:'padding:16px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:12px;white-space:pre-wrap;line-height:1.75;font-size:15px;'
      });
      box.append(contentBox);

      box.append(el('h3', '친구들의 생각과 응원', {style:'margin-top:10px;'}));
      const commentsDiv = el('div', null, {className:'showcase-comments-box'});
      box.append(commentsDiv);

      function renderComments() {
        commentsDiv.replaceChildren();
        const comments = safeList(detail.comments);
        if (!comments.length) {
          commentsDiv.append(el('p', '아직 등록된 댓글이 없습니다. 첫 응원의 말을 남겨보세요!', {className:'showcase-help'}));
          return;
        }

        comments.forEach(c => {
          const row = el('div', null, {
            className: 'showcase-comment-row ' + (c.status === 'pending' ? 'showcase-comment-pending' : '')
          });
          const head = el('div', null, {style:'display:flex;justify-content:space-between;margin-bottom:4px;'});
          head.append(el('strong', c.author_name));
          if (c.status === 'pending') {
            head.append(el('span', '선생님 확인 중', {className:'showcase-badge showcase-badge-pending'}));
          }
          row.append(head);
          row.append(el('div', c.content, {style:'color:#1e293b;'}));
          if (c.teacher_moderation_note) {
            row.append(el('div', `선생님 조언: ${c.teacher_moderation_note}`, {style:'font-size:11px;color:#b45309;margin-top:4px;'}));
          }
          commentsDiv.append(row);
        });
      }

      renderComments();

      // Comment input
      const inputSection = el('div', null, {style:'display:grid;gap:8px;margin-top:8px;'});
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

      inputSection.append(add(el('div', null, {style:'display:flex;justify-content:flex-end;'}), submitBtn));
      box.append(inputSection);

      const footer = el('div', null, {className:'showcase-actions', style:'justify-content:flex-end;margin-top:10px;'});
      footer.append(button('닫기', () => modal.remove()));
      box.append(footer);

      document.body.append(modal);
    }

    await loadStudentShowcase();
  }
})();
