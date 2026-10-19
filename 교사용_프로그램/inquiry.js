// Together Inquiry Lab ('함께 탐구실') Teacher Dashboard JS
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);

  let teacherUser = null;
  let classes = [];
  let activities = [];
  let currentActivityId = null;
  let currentSummary = null;
  let availableResources = { quizzes: [], games: [] };
  let pollInterval = null;
  let qrCodeInstance = null;

  function notice(message, isError = false) {
    const el = $('notice');
    if (!el) return;
    el.textContent = message;
    el.className = isError ? 'error' : 'saved';
    el.hidden = !message;
    if (message && !isError) {
      setTimeout(() => {
        if (el.textContent === message) el.hidden = true;
      }, 4000);
    }
  }

  async function api(path, options = {}) {
    const res = await fetch(path, {
      ...options,
      headers: {
        'Content-Type': 'application/json',
        ...(options.headers || {}),
      },
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.error || `요청 실패 (${res.status})`);
    }
    return data;
  }

  // -------------------------------------------------------------
  // Initialization
  // -------------------------------------------------------------
  async function init() {
    try {
      // Check session
      const session = await api('/api/session').catch(() => ({ teacher: false }));
      const user = await api('/api/essay/offline-key').catch(() => null); // or authenticate check

      // Try fetching classes to see if authenticated as teacher
      try {
        classes = await api('/api/inquiry/classes');
        teacherUser = { role: 'teacher' };
        $('identity').textContent = '선생님';
        $('logout').hidden = false;
        $('authSection').hidden = true;
        $('activitiesSection').hidden = false;
        await loadAvailableResources();
        populateClassSelect();
        await loadActivities();
      } catch (authErr) {
        // Not logged in as teacher
        $('authSection').hidden = false;
        $('activitiesSection').hidden = true;
        $('workspaceSection').hidden = true;
      }
    } catch (e) {
      notice(e.message, true);
    }

    bindEvents();
  }

  function bindEvents() {
    // Login form
    $('loginForm')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const form = e.target;
      const body = {
        login: form.login.value.trim(),
        password: form.password.value,
      };
      try {
        await api('/api/essay/login', { method: 'POST', body: JSON.stringify(body) });
        notice('로그인되었습니다.');
        window.location.reload();
      } catch (err) {
        notice(err.message, true);
      }
    });

    // Logout
    $('logout')?.addEventListener('click', async () => {
      try {
        await api('/api/essay/logout', { method: 'POST' });
      } catch (_) {}
      window.location.reload();
    });

    // Class selection filter
    $('classSelect')?.addEventListener('change', () => {
      renderActivityList();
    });

    // Back to activities list
    $('btnBackToActivities')?.addEventListener('click', () => {
      stopPolling();
      currentActivityId = null;
      currentSummary = null;
      $('workspaceSection').hidden = true;
      $('activitiesSection').hidden = false;
      loadActivities();
    });

    // Open create modal
    $('btnOpenCreateModal')?.addEventListener('click', () => {
      openModal(null);
    });

    $('btnCancelModal')?.addEventListener('click', () => {
      $('activityModal').hidden = true;
    });

    // Mission type change in modal
    $('formMissionType')?.addEventListener('change', (e) => {
      const type = e.target.value;
      $('missionQuizField').hidden = type !== 'quiz';
      $('missionGameField').hidden = type !== 'game';
    });

    // Save activity in modal
    $('activityForm')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      await handleSaveActivity();
    });

    // Copy Code / Link
    $('btnCopyCode')?.addEventListener('click', () => {
      const code = $('displayEntryCode')?.textContent;
      if (code && code !== '------') {
        navigator.clipboard.writeText(code);
        notice(`참여 코드 [${code}]가 클립보드에 복사되었습니다.`);
      }
    });

    $('btnCopyLink')?.addEventListener('click', () => {
      const code = $('displayEntryCode')?.textContent;
      if (code && code !== '------') {
        const link = `${window.location.origin}/학생용_프로그램/inquiry.html?code=${code}`;
        navigator.clipboard.writeText(link);
        notice('학생 입장용 바로가기 링크가 복사되었습니다.');
      }
    });

    // Status Buttons
    $('btnStatusStart')?.addEventListener('click', () => updateStatus('in_progress'));
    $('btnStatusPause')?.addEventListener('click', () => updateStatus('paused'));
    $('btnStatusFinish')?.addEventListener('click', () => updateStatus('finished'));

    // Stage Buttons
    $('btnPrevStage')?.addEventListener('click', () => changeStage(-1));
    $('btnNextStage')?.addEventListener('click', () => changeStage(1));

    // Group Management
    $('btnAutoAssign')?.addEventListener('click', handleAutoAssign);
    $('btnOpenManualAssignModal')?.addEventListener('click', openManualAssignModal);
    $('btnCancelManualAssign')?.addEventListener('click', () => { $('manualAssignModal').hidden = true; });
    $('btnApplyGroupCount')?.addEventListener('click', renderManualAssignTable);
    $('btnSaveManualAssign')?.addEventListener('click', saveManualAssignment);
    $('btnRotateRoles')?.addEventListener('click', handleRotateRoles);
    $('btnOpenHistoryModal')?.addEventListener('click', openHistoryModal);
    $('btnCloseHistoryModal')?.addEventListener('click', () => { $('historyModal').hidden = true; });

    // Manual Refresh
    $('btnManualRefresh')?.addEventListener('click', () => {
      if (currentActivityId) refreshWorkspaceSummary();
    });

    // Jigsaw Mode change in modal
    $('formMode')?.addEventListener('change', (e) => {
      $('jigsawTopicsConfigField').hidden = e.target.value !== 'jigsaw';
    });

    // Jigsaw Stage buttons
    $('btnStageHomePrep')?.addEventListener('click', () => handleJigsawStageChange('home_prep'));
    $('btnStageExpertInquiry')?.addEventListener('click', () => handleJigsawStageChange('expert_inquiry'));
    $('btnStageHomeSharing')?.addEventListener('click', () => handleJigsawStageChange('home_sharing'));
    $('btnStageFinalSubmission')?.addEventListener('click', () => handleJigsawStageChange('final_submission'));

    // Jigsaw Exemption modal
    $('btnCancelExemption')?.addEventListener('click', () => { $('jigsawExemptionModal').hidden = true; });
    $('jigsawExemptionForm')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      await handleSaveExemption();
    });

    bindFileViewerEvents();
  }

  // -------------------------------------------------------------
  // Classes & Resources
  // -------------------------------------------------------------
  function populateClassSelect() {
    const sel = $('classSelect');
    const formSel = $('formClassId');
    if (!sel || !formSel) return;

    sel.innerHTML = '<option value="">모든 학급</option>';
    formSel.innerHTML = '';

    classes.forEach((c) => {
      const opt = document.createElement('option');
      opt.value = c.id;
      opt.textContent = `${c.name} (${c.student_count || 0}명)`;
      sel.appendChild(opt);

      const formOpt = document.createElement('option');
      formOpt.value = c.id;
      formOpt.textContent = `${c.name} (${c.student_count || 0}명)`;
      formSel.appendChild(formOpt);
    });
  }

  async function loadAvailableResources() {
    try {
      availableResources = await api('/api/inquiry/available-resources');
      // Populate quiz options
      const quizSel = $('formMissionQuiz');
      if (quizSel) {
        quizSel.innerHTML = '<option value="">퀴즈 문항을 선택하세요</option>';
        (availableResources.quizzes || []).forEach((q) => {
          const opt = document.createElement('option');
          opt.value = q.id;
          opt.textContent = `[${q.question_type || '서술형'}] ${q.title}`;
          quizSel.appendChild(opt);
        });
      }

      // Populate game options
      const gameSel = $('formMissionGame');
      if (gameSel) {
        gameSel.innerHTML = '<option value="">학습 게임을 선택하세요</option>';
        (availableResources.games || []).forEach((g) => {
          const opt = document.createElement('option');
          opt.value = g.id;
          opt.textContent = g.title;
          gameSel.appendChild(opt);
        });
      }
    } catch (_) {}
  }

  // -------------------------------------------------------------
  // Activities List
  // -------------------------------------------------------------
  async function loadActivities() {
    try {
      activities = await api('/api/inquiry/activities');
      renderActivityList();
    } catch (err) {
      notice(err.message, true);
    }
  }

  function renderActivityList() {
    const listEl = $('activityCardsList');
    const emptyNotice = $('emptyActivitiesNotice');
    if (!listEl) return;

    const filterClass = $('classSelect')?.value;
    const filtered = filterClass ? activities.filter((a) => a.class_id === filterClass) : activities;

    listEl.innerHTML = '';
    if (filtered.length === 0) {
      emptyNotice.hidden = false;
      return;
    }
    emptyNotice.hidden = true;

    filtered.forEach((act) => {
      const card = document.createElement('div');
      card.className = 'card';
      card.style.margin = '0';
      card.style.display = 'flex';
      card.style.flexDirection = 'column';
      card.style.justifyContent = 'space-between';

      const statusLabels = {
        waiting: { text: '대기 중', cls: 'status-waiting' },
        in_progress: { text: '진행 중', cls: 'status-in_progress' },
        paused: { text: '일시 정지', cls: 'status-paused' },
        finished: { text: '종료됨', cls: 'status-finished' },
      };
      const st = statusLabels[act.status] || { text: act.status, cls: 'status-waiting' };

      card.innerHTML = `
        <div>
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
            <span class="chip">${escapeHtml(act.class_name || '학급')}</span>
            <span class="badge-status ${st.cls}">${st.text}</span>
          </div>
          <h3 style="margin:4px 0 8px;">${escapeHtml(act.title)}</h3>
          <p class="muted" style="font-size:14px;margin:0 0 12px;line-height:1.5;">${escapeHtml(act.learning_goal || '')}</p>
          <div style="font-size:13px;color:var(--muted);margin-bottom:12px;">
            <span>⏱️ ${act.expected_duration}분</span> ·
            <span>👥 ${act.group_count || 0}개 모둠 (${act.member_count || 0}명)</span> ·
            <span>코드: <strong>${escapeHtml(act.entry_code)}</strong></span>
          </div>
        </div>
        <div class="actions" style="margin-top:12px;border-top:1px solid var(--line);padding-top:12px;">
          <button type="button" class="btn-open-workspace" data-id="${act.id}" style="flex:1;">🔍 관제실 열기</button>
          <button type="button" class="secondary btn-edit-act" data-id="${act.id}" title="설정 수정">✏️</button>
          <button type="button" class="secondary btn-clone-act" data-id="${act.id}" title="복제">📋</button>
          <button type="button" class="secondary btn-delete-act" data-id="${act.id}" style="color:#b91c1c;" title="삭제">🗑️</button>
        </div>
      `;

      card.querySelector('.btn-open-workspace')?.addEventListener('click', () => openWorkspace(act.id));
      card.querySelector('.btn-edit-act')?.addEventListener('click', () => openModal(act));
      card.querySelector('.btn-clone-act')?.addEventListener('click', () => handleCloneActivity(act.id));
      card.querySelector('.btn-delete-act')?.addEventListener('click', () => handleDeleteActivity(act.id));

      listEl.appendChild(card);
    });
  }

  // -------------------------------------------------------------
  // Workspace / Control Room
  // -------------------------------------------------------------
  async function openWorkspace(activityId) {
    currentActivityId = activityId;
    $('activitiesSection').hidden = true;
    $('workspaceSection').hidden = false;
    await refreshWorkspaceSummary();
    startPolling();
  }

  async function refreshWorkspaceSummary() {
    if (!currentActivityId) return;
    try {
      currentSummary = await api(`/api/inquiry/summary?activity_id=${currentActivityId}`);
      renderWorkspace();
    } catch (err) {
      notice(err.message, true);
    }
  }

  function startPolling() {
    stopPolling();
    pollInterval = setInterval(() => {
      refreshWorkspaceSummary();
    }, 5000);
  }

  function stopPolling() {
    if (pollInterval) {
      clearInterval(pollInterval);
      pollInterval = null;
    }
  }

  function renderWorkspace() {
    if (!currentSummary) return;
    const act = currentSummary.activity;

    // Header info
    $('activeClassBadge').textContent = classes.find((c) => c.id === act.class_id)?.name || '담당 학급';
    $('activeActivityTitle').textContent = act.title;
    $('activeActivityGoal').textContent = act.learning_goal;

    // Status Badge & Controls
    const statusLabels = {
      waiting: { text: '대기 중', cls: 'status-waiting' },
      in_progress: { text: '진행 중', cls: 'status-in_progress' },
      paused: { text: '일시 정지', cls: 'status-paused' },
      finished: { text: '활동 종료', cls: 'status-finished' },
    };
    const st = statusLabels[act.status] || { text: act.status, cls: 'status-waiting' };
    const statusBadge = $('activeStatusBadge');
    statusBadge.textContent = st.text;
    statusBadge.className = `badge-status ${st.cls}`;

    $('btnStatusStart').disabled = act.status === 'in_progress' || act.status === 'finished';
    $('btnStatusPause').disabled = act.status === 'paused' || act.status === 'finished';
    $('btnStatusFinish').disabled = act.status === 'finished';

    // Stepper
    const stepper = $('stageStepper');
    stepper.innerHTML = '';
    const stages = act.stages || [];
    stages.forEach((stageName, idx) => {
      const step = document.createElement('div');
      step.className = `stage-step ${idx === act.current_stage_index ? 'active' : idx < act.current_stage_index ? 'completed' : ''}`;
      step.textContent = `${idx + 1}. ${stageName}`;
      stepper.appendChild(step);
    });

    $('btnPrevStage').disabled = act.current_stage_index <= 0;
    $('btnNextStage').disabled = act.current_stage_index >= stages.length - 1;

    // QR & Code
    $('displayEntryCode').textContent = act.entry_code || '------';
    renderQrCode(act.entry_code);

    // Mission Card
    const missionCard = $('missionSummaryCard');
    const missionBox = $('missionDetailBox');
    if (act.mission_status && act.mission_status.enabled) {
      missionCard.hidden = false;
      const m = act.mission_status;
      let html = `<div style="font-weight:600;margin-bottom:4px;">[${m.type === 'quiz' ? '퀴즈 연계' : m.type === 'game' ? '학습 게임 연계' : '자율 미션'}] ${escapeHtml(m.title || m.fallback_title || '')}</div>`;
      if (!m.available) {
        html += `<div style="color:#b91c1c;font-size:13px;margin:4px 0;">⚠️ ${escapeHtml(m.message || '')} (우아한 기능 보존 모드)</div>`;
      }
      if (m.description) {
        html += `<div style="font-size:14px;color:var(--muted);">${escapeHtml(m.description)}</div>`;
      }
      missionBox.innerHTML = html;
    } else {
      missionCard.hidden = true;
    }

    // Group Roster & Roles Preview
    const rosterBox = $('groupRosterPreview');
    rosterBox.innerHTML = '';
    const groups = currentSummary.groups || [];
    if (groups.length === 0) {
      rosterBox.innerHTML = '<p class="muted" style="margin:0;">아직 모둠이 배정되지 않았습니다. 위 [무작위 모둠 자동 배정] 버튼을 눌러 모둠을 생성해 주세요.</p>';
    } else {
      groups.forEach((g) => {
        const wrap = document.createElement('div');
        wrap.style.margin = '8px 0';
        wrap.innerHTML = `
          <strong>${escapeHtml(g.name)}:</strong>
          ${(g.members || [])
            .map(
              (m) => `
            <span class="group-member-tag">
              ${m.number ? `(${m.number}번)` : ''} ${escapeHtml(m.display_name)}
              <span class="role-badge role-${m.role.replace(/\s+/g, '_')}">${escapeHtml(m.role)}</span>
            </span>`
            )
            .join('')}
        `;
        rosterBox.appendChild(wrap);
      });
    }

    // Live Monitoring Cards
    const grid = $('liveGroupsGrid');
    grid.innerHTML = '';
    groups.forEach((g) => {
      const gCard = document.createElement('div');
      gCard.className = 'group-card';
      gCard.style.borderTopColor = g.color || 'var(--green)';

      const ns = g.notes_summary || {};
      const memberList = (g.members || [])
        .map(
          (m) => `
        <span class="group-member-tag">
          ${escapeHtml(m.display_name)}
          <span class="role-badge role-${m.role.replace(/\s+/g, '_')}">${escapeHtml(m.role)}</span>
        </span>`
        )
        .join('');

      let missionStatusBadge = '<span style="background:#f1f5f9;color:#64748b;padding:2px 8px;border-radius:12px;font-size:11px;font-weight:700;">진행 중</span>';
      if (ns.mission_status === 'submitted') {
        missionStatusBadge = '<span style="background:#fef3c7;color:#92400e;padding:2px 8px;border-radius:12px;font-size:11px;font-weight:700;">📝 모둠 제출됨 (확인/채점 대기)</span>';
      } else if (ns.mission_status === 'done' || ns.mission_status === 'completed') {
        missionStatusBadge = '<span style="background:#dcfce7;color:#166534;padding:2px 8px;border-radius:12px;font-size:11px;font-weight:700;">✅ 확인/평가 완료</span>';
      } else if (ns.mission_status === 'challenge') {
        missionStatusBadge = '<span style="background:#e0e7ff;color:#3730a3;padding:2px 8px;border-radius:12px;font-size:11px;font-weight:700;">🌟 심화 달성</span>';
      }

      const files = g.files || [];
      let filesListHtml = '';
      if (files.length === 0) {
        filesListHtml = '<div style="color:var(--muted);font-size:12px;padding:4px 0;">제출된 모둠 자료 없음</div>';
      } else {
        filesListHtml = `
          <div style="display:flex;flex-direction:column;gap:6px;margin-top:6px;">
            ${files.map((f) => {
              const isPdf = f.file_type === 'pdf';
              const sizeStr = f.file_size < 1024 * 1024
                ? `${Math.round(f.file_size / 1024)} KB`
                : `${(f.file_size / (1024 * 1024)).toFixed(1)} MB`;
              const badgeClass = isPdf ? 'file-badge-pdf' : 'file-badge-pptx';
              return `
                <div style="display:flex;align-items:center;justify-content:space-between;background:#ffffff;border:1px solid #cbd5e1;border-radius:6px;padding:6px 10px;gap:8px;">
                  <div style="display:flex;align-items:center;gap:6px;overflow:hidden;flex:1;">
                    <span class="${badgeClass}" style="font-size:11px;padding:1px 6px;">${isPdf ? 'PDF' : 'PPTX'}</span>
                    <span style="font-size:13px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" title="${escapeHtml(f.file_name)}">${escapeHtml(f.file_name)}</span>
                    <span style="font-size:11px;color:var(--muted);">(${sizeStr})</span>
                  </div>
                  <div style="display:flex;align-items:center;gap:4px;flex-shrink:0;">
                    <button type="button" class="btn-teacher-present-file" data-file-id="${escapeHtml(f.id)}" style="padding:2px 8px;min-height:26px;font-size:12px;font-weight:600;">🖥️ 발표</button>
                    <a href="/api/inquiry/file-download?file_id=${encodeURIComponent(f.id)}&download=1" download class="secondary" style="padding:2px 8px;min-height:26px;text-decoration:none;font-size:12px;display:inline-flex;align-items:center;" title="다운로드">💾</a>
                    <button type="button" class="secondary btn-teacher-delete-file" data-file-id="${escapeHtml(f.id)}" style="padding:2px 8px;min-height:26px;color:#dc2626;border-color:#fca5a5;font-size:12px;" title="파일 삭제">🗑️</button>
                  </div>
                </div>
              `;
            }).join('')}
          </div>
        `;
      }

      gCard.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <h4 style="margin:0;font-size:18px;">${escapeHtml(g.name)}</h4>
          <span style="font-size:12px;color:var(--muted);">${g.members?.length || 0}명</span>
        </div>
        <div>${memberList}</div>
        <div style="background:#f8fafc;padding:10px;border-radius:8px;font-size:13px;display:flex;flex-direction:column;gap:6px;">
          <div>💡 <strong>아이디어 카드:</strong> ${ns.cards_count || 0}개 작성됨</div>
          <div>📌 <strong>도출된 결론:</strong> ${ns.conclusion_preview ? escapeHtml(ns.conclusion_preview) : '<span class="muted">작성 중...</span>'}</div>
          <div>🎯 <strong>협력 미션:</strong> ${missionStatusBadge} ${ns.mission_score != null ? `<strong style="color:#166534;">(평가 점수: ${escapeHtml(String(ns.mission_score))}점)</strong>` : ''}</div>
          ${ns.consensus_answer ? `<div style="font-size:12px;background:#ffffff;padding:6px 8px;border:1px solid #cbd5e1;border-radius:6px;line-height:1.4;"><strong>💡 모둠 합의 답안:</strong> ${escapeHtml(ns.consensus_answer)}</div>` : ''}
          ${ns.mission_strategy ? `<div style="font-size:12px;background:#ffffff;padding:6px 8px;border:1px solid #cbd5e1;border-radius:6px;line-height:1.4;"><strong>📋 수행 기록/전략:</strong> ${escapeHtml(ns.mission_strategy)}</div>` : ''}
          ${ns.self_reported_score != null ? `<div style="font-size:12px;color:#2563eb;">📊 모둠 보고 기록: <strong>${escapeHtml(String(ns.self_reported_score))}점</strong></div>` : ''}
          <div style="display:flex;align-items:center;gap:6px;margin-top:4px;padding-top:4px;border-top:1px dashed #cbd5e1;">
            <label style="font-size:12px;font-weight:600;margin:0;">미션 평가:</label>
            <input type="number" class="teacher-mission-score-input" data-group-id="${g.id}" min="0" max="100" style="width:64px;height:26px;padding:2px 6px;font-size:12px;" value="${ns.mission_score != null ? escapeHtml(String(ns.mission_score)) : ''}" placeholder="점수">
            <button type="button" class="secondary btn-save-mission-score" data-group-id="${g.id}" style="padding:2px 8px;min-height:26px;font-size:12px;font-weight:600;">평가 저장</button>
          </div>
          <div>🌱 <strong>모둠 성찰:</strong> ${g.reflection_completed ? '✅ 작성 완료' : '대기 중'}</div>
        </div>
        <div style="background:#eff6ff;padding:10px;border-radius:8px;font-size:13px;border:1px solid #bfdbfe;">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <strong style="color:#1e40af;">📁 제출된 발표·자료 (${files.length} / 5개)</strong>
          </div>
          ${filesListHtml}
        </div>
        <div>
          <label style="font-size:13px;font-weight:600;margin:6px 0 2px;">교사 관찰 기록</label>
          <textarea class="teacher-note-input" data-group-id="${g.id}" style="min-height:60px;font-size:13px;padding:6px 8px;" placeholder="이 모둠의 참여 태도, 협력 상태를 기록하세요...">${escapeHtml(g.teacher_note || '')}</textarea>
          <div style="text-align:right;margin-top:4px;">
            <button type="button" class="secondary btn-save-note" data-group-id="${g.id}" style="padding:4px 8px;min-height:30px;font-size:12px;">관찰 기록 저장</button>
          </div>
        </div>
      `;

      gCard.querySelector('.btn-save-note')?.addEventListener('click', async (e) => {
        const btn = e.target;
        const gId = btn.getAttribute('data-group-id');
        const textarea = gCard.querySelector(`.teacher-note-input[data-group-id="${gId}"]`);
        await saveTeacherNote(gId, textarea.value);
      });

      gCard.querySelector('.btn-save-mission-score')?.addEventListener('click', async (e) => {
        const btn = e.target;
        const gId = btn.getAttribute('data-group-id');
        const inputEl = gCard.querySelector(`.teacher-mission-score-input[data-group-id="${gId}"]`);
        await saveTeacherMissionScore(gId, inputEl?.value);
      });

      gCard.querySelectorAll('.btn-teacher-present-file').forEach((btn) => {
        btn.addEventListener('click', () => {
          const fileId = btn.getAttribute('data-file-id');
          const file = files.find((f) => f.id === fileId);
          if (file) openViewerModal(file);
        });
      });

      gCard.querySelectorAll('.btn-teacher-delete-file').forEach((btn) => {
        btn.addEventListener('click', async () => {
          const fileId = btn.getAttribute('data-file-id');
          const file = files.find((f) => f.id === fileId);
          if (!file) return;
          if (confirm(`'${file.file_name}' 파일을 삭제하시겠습니까?`)) {
            try {
              await api('/api/inquiry/file-delete', {
                method: 'POST',
                body: JSON.stringify({ file_id: fileId }),
              });
              notice('파일이 삭제되었습니다.');
              await refreshWorkspaceSummary();
            } catch (err) {
              notice(err.message, true);
            }
          }
        });
      });

      grid.appendChild(gCard);
    });

    // Group Reflections list (Render full reflection content: praise, evidence, next improvements)
    const refList = $('groupReflectionsList');
    refList.innerHTML = '';
    groups.forEach((g) => {
      const refItem = document.createElement('div');
      refItem.style.padding = '12px 16px';
      refItem.style.background = '#f8fafc';
      refItem.style.borderRadius = '8px';
      refItem.style.marginBottom = '12px';
      refItem.style.borderLeft = `5px solid ${g.color || 'var(--green)'}`;

      const ref = g.reflection;
      if (ref && ref.completed) {
        refItem.innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
            <div style="font-weight:700;font-size:15px;">${escapeHtml(g.name)} 협력 성찰</div>
            <span style="font-size:12px;color:var(--muted);">${ref.updated_at ? ref.updated_at.slice(11, 19) : ''}</span>
          </div>
          <div style="display:grid;grid-template-columns:repeat(auto-fit, minmax(200px, 1fr));gap:12px;margin-top:8px;">
            <div style="background:#fff;padding:10px;border-radius:6px;border:1px solid #e2e8f0;">
              <div style="font-weight:600;color:#1e6b4b;font-size:13px;margin-bottom:4px;">👏 모둠 협력 칭찬</div>
              <div style="font-size:13px;white-space:pre-wrap;line-height:1.5;">${escapeHtml(ref.collaboration_praise || '-')}</div>
            </div>
            <div style="background:#fff;padding:10px;border-radius:6px;border:1px solid #e2e8f0;">
              <div style="font-weight:600;color:#2563eb;font-size:13px;margin-bottom:4px;">🔍 활용한 탐구 근거</div>
              <div style="font-size:13px;white-space:pre-wrap;line-height:1.5;">${escapeHtml(ref.evidence_used || '-')}</div>
            </div>
            <div style="background:#fff;padding:10px;border-radius:6px;border:1px solid #e2e8f0;">
              <div style="font-weight:600;color:#d97706;font-size:13px;margin-bottom:4px;">🌱 다음 탐구 개선점</div>
              <div style="font-size:13px;white-space:pre-wrap;line-height:1.5;">${escapeHtml(ref.next_improvements || '-')}</div>
            </div>
          </div>
        `;
      } else {
        refItem.innerHTML = `
          <div style="font-weight:600;margin-bottom:4px;">${escapeHtml(g.name)} 성찰</div>
          <div style="font-size:13px;color:var(--muted);">아직 모둠 성찰이 작성되지 않았습니다.</div>
        `;
      }
      refList.appendChild(refItem);
    });

    // Exit Tickets Table
    const tbody = $('exitTicketsTbody');
    tbody.innerHTML = '';
    const tickets = currentSummary.exit_tickets || [];
    if (tickets.length === 0) {
      tbody.innerHTML = '<tr><td colspan="7" class="muted" style="text-align:center;padding:24px;">아직 제출된 개인별 출구 티켓이 없습니다.</td></tr>';
    } else {
      tickets.forEach((t) => {
        const tr = document.createElement('tr');
        tr.innerHTML = `
          <td>${t.student_number || '-'}</td>
          <td><strong>${escapeHtml(t.student_name)}</strong></td>
          <td><span class="chip">${escapeHtml(t.group_name)}</span></td>
          <td style="white-space:pre-wrap;">${escapeHtml(t.my_contribution || '')}</td>
          <td style="white-space:pre-wrap;">${escapeHtml(t.learned_new || '')}</td>
          <td style="white-space:pre-wrap;">${escapeHtml(t.remaining_questions || '-')}</td>
          <td style="font-size:12px;color:var(--muted);">${t.submitted_at?.slice(11, 19) || '-'}</td>
        `;
        tbody.appendChild(tr);
      });
    }

    renderJigsawControl(act);

    $('lastSyncTime').textContent = `최근 동기화: ${new Date().toLocaleTimeString()}`;
  }

  function renderQrCode(entryCode) {
    const container = $('qrCodeContainer');
    if (!container || !entryCode || entryCode === '------') return;
    const url = `${window.location.origin}/학생용_프로그램/inquiry.html?code=${entryCode}`;
    container.innerHTML = '';
    try {
      if (window.QRCode) {
        new QRCode(container, {
          text: url,
          width: 156,
          height: 156,
          colorDark: '#22382c',
          colorLight: '#ffffff',
          correctLevel: QRCode.CorrectLevel.M,
        });
      } else {
        container.textContent = url;
      }
    } catch (_) {
      container.textContent = url;
    }
  }

  // -------------------------------------------------------------
  // Actions: Status, Stage, Auto-Assign, Roles, Teacher Note
  // -------------------------------------------------------------
  async function updateStatus(status) {
    if (!currentActivityId) return;
    try {
      await api('/api/inquiry/activity-status', {
        method: 'POST',
        body: JSON.stringify({ activity_id: currentActivityId, status }),
      });
      notice(`활동 상태가 '${status}'(으)로 변경되었습니다.`);
      await refreshWorkspaceSummary();
    } catch (err) {
      notice(err.message, true);
    }
  }

  async function changeStage(delta) {
    if (!currentSummary) return;
    const act = currentSummary.activity;
    const nextIdx = (act.current_stage_index || 0) + delta;
    if (nextIdx < 0 || nextIdx >= (act.stages?.length || 0)) return;

    try {
      await api('/api/inquiry/activity-stage', {
        method: 'POST',
        body: JSON.stringify({ activity_id: currentActivityId, stage_index: nextIdx }),
      });
      notice(`${nextIdx + 1}단계 [${act.stages[nextIdx]}]로 이동했습니다.`);
      await refreshWorkspaceSummary();
    } catch (err) {
      notice(err.message, true);
    }
  }

  async function handleAutoAssign() {
    if (!currentActivityId || !currentSummary) return;
    const act = currentSummary.activity;
    const size = parseInt($('groupSizeInput')?.value || 4, 10);

    if (act && act.mode === 'jigsaw') {
      const jcfg = act.jigsaw_config || {};
      const rev = jcfg.revision || 1;
      const numHome = Math.max(1, Math.round((currentSummary.student_count || 4) / size));
      if (!confirm(`직소 협동학습 모둠을 자동 배정하시겠습니까?\n모집단 ${numHome}개와 소주제별 전문가 집단이 동시에 생성·배정됩니다.`)) return;
      try {
        await api('/api/inquiry/jigsaw-assign', {
          method: 'POST',
          body: JSON.stringify({
            activity_id: currentActivityId,
            num_home_groups: numHome,
            expected_revision: rev,
          }),
        });
        notice('직소 모집단 및 전문가 집단이 배정되었습니다.');
        await refreshWorkspaceSummary();
      } catch (err) {
        notice(err.message, true);
      }
      return;
    }

    if (!confirm(`학급 학생들을 모둠당 약 ${size}명씩 무작위로 재배정하시겠습니까? 현재 모둠 구성은 이력 스냅샷으로 안전하게 보존되며 언제든 복원할 수 있습니다.`)) return;

    try {
      await api('/api/inquiry/groups-auto', {
        method: 'POST',
        body: JSON.stringify({ activity_id: currentActivityId, group_size: size, method: 'random' }),
      });
      notice('모둠과 역할이 무작위로 자동 배정되었습니다.');
      await refreshWorkspaceSummary();
    } catch (err) {
      notice(err.message, true);
    }
  }

  async function handleRotateRoles() {
    if (!currentActivityId) return;
    try {
      await api('/api/inquiry/roles-rotate', {
        method: 'POST',
        body: JSON.stringify({ activity_id: currentActivityId }),
      });
      notice('모둠원들의 역할이 순환되었습니다. (진행자→기록자→발표자→자료 탐색자)');
      await refreshWorkspaceSummary();
    } catch (err) {
      notice(err.message, true);
    }
  }

  async function saveTeacherNote(groupId, note) {
    if (!currentActivityId || !groupId) return;
    try {
      await api('/api/inquiry/teacher-note-save', {
        method: 'POST',
        body: JSON.stringify({ activity_id: currentActivityId, group_id: groupId, note }),
      });
      notice('교사 관찰 기록이 저장되었습니다.');
    } catch (err) {
      notice(err.message, true);
    }
  }

  async function saveTeacherMissionScore(groupId, scoreVal) {
    if (!currentActivityId || !groupId) return;
    const scoreNum = (scoreVal !== '' && scoreVal !== null && scoreVal !== undefined && !isNaN(scoreVal)) ? parseInt(scoreVal, 10) : null;
    if (scoreNum !== null && (scoreNum < 0 || scoreNum > 100)) {
      notice('평가 점수는 0점 이상 100점 이하로 입력해 주세요.', true);
      return;
    }
    try {
      await api('/api/inquiry/notes-sync', {
        method: 'POST',
        body: JSON.stringify({
          activity_id: currentActivityId,
          group_id: groupId,
          mission_progress: {
            score: scoreNum,
            status: scoreNum !== null ? 'done' : 'submitted',
          },
        }),
      });
      notice('모둠 미션 평가 점수가 반영되었습니다.');
      await refreshWorkspaceSummary();
    } catch (err) {
      notice(err.message, true);
    }
  }

  // -------------------------------------------------------------
  // Manual Group Assignment Modal Logic
  // -------------------------------------------------------------
  let manualClassStudents = [];

  async function openManualAssignModal() {
    if (!currentActivityId || !currentSummary) return;
    const act = currentSummary.activity;
    try {
      manualClassStudents = await api(`/api/inquiry/class-students?class_id=${encodeURIComponent(act.class_id)}`);
    } catch (_) {
      try {
        manualClassStudents = await api(`/api/essay/students?class_id=${encodeURIComponent(act.class_id)}`);
      } catch (err) {
        notice('학급 학생 명단을 불러오지 못했습니다: ' + err.message, true);
        return;
      }
    }

    const currentGroups = currentSummary.groups || [];
    const countInput = $('manualGroupCount');
    if (countInput) {
      countInput.value = Math.max(1, currentGroups.length || 4);
    }

    renderManualAssignTable();
    $('manualAssignModal').hidden = false;
  }

  function renderManualAssignTable() {
    const tbody = $('manualAssignTbody');
    if (!tbody) return;
    tbody.innerHTML = '';

    const groupCount = parseInt($('manualGroupCount')?.value || 4, 10);
    const standardRoles = ['진행자', '기록자', '발표자', '자료 탐색자', '시간 관리자'];

    // Map of student_id -> current { group_index, role }
    const currentMap = new Map();
    (currentSummary?.groups || []).forEach((g, gIdx) => {
      (g.members || []).forEach((m) => {
        currentMap.set(m.student_id, { group_index: g.order_index ?? gIdx, role: m.role });
      });
    });

    manualClassStudents.forEach((st, idx) => {
      const existing = currentMap.get(st.id);
      const defaultGroupIdx = existing ? existing.group_index : (idx % groupCount);
      const defaultRole = existing ? existing.role : standardRoles[idx % standardRoles.length];

      const tr = document.createElement('tr');
      tr.setAttribute('data-student-id', st.id);

      let groupOptions = '';
      for (let i = 0; i < groupCount; i++) {
        const selected = (defaultGroupIdx === i) ? 'selected' : '';
        groupOptions += `<option value="${i}" ${selected}>${i + 1}모둠</option>`;
      }

      let roleOptions = '';
      standardRoles.forEach((r) => {
        const selected = (defaultRole === r) ? 'selected' : '';
        roleOptions += `<option value="${escapeHtml(r)}" ${selected}>${escapeHtml(r)}</option>`;
      });

      tr.innerHTML = `
        <td style="text-align:center;">${st.number || idx + 1}</td>
        <td><strong>${escapeHtml(st.display_name || st.name || '')}</strong></td>
        <td>
          <select class="manual-group-select" style="min-height:32px;padding:2px 6px;">
            ${groupOptions}
          </select>
        </td>
        <td>
          <select class="manual-role-select" style="min-height:32px;padding:2px 6px;">
            ${roleOptions}
          </select>
        </td>
      `;
      tbody.appendChild(tr);
    });
  }

  async function saveManualAssignment() {
    if (!currentActivityId) return;
    const tbody = $('manualAssignTbody');
    const rows = tbody?.querySelectorAll('tr');
    if (!rows || rows.length === 0) return;

    const groupCount = parseInt($('manualGroupCount')?.value || 4, 10);
    const colors = ['#1E6B4B', '#2563EB', '#D97706', '#9333EA', '#DC2626', '#0891B2', '#4B5563', '#EA580C'];
    const groupsPayload = [];
    for (let i = 0; i < groupCount; i++) {
      groupsPayload.push({
        name: `${i + 1}모둠`,
        color: colors[i % colors.length],
        members: []
      });
    }

    rows.forEach((tr) => {
      const studentId = tr.getAttribute('data-student-id');
      const groupIdx = parseInt(tr.querySelector('.manual-group-select')?.value || 0, 10);
      const role = tr.querySelector('.manual-role-select')?.value || '진행자';
      if (groupsPayload[groupIdx]) {
        groupsPayload[groupIdx].members.push({ student_id: studentId, role: role });
      }
    });

    try {
      await api('/api/inquiry/groups-manual', {
        method: 'POST',
        body: JSON.stringify({ activity_id: currentActivityId, groups: groupsPayload }),
      });
      notice('수동 모둠 편성이 저장되었습니다.');
      $('manualAssignModal').hidden = true;
      await refreshWorkspaceSummary();
    } catch (err) {
      notice(err.message, true);
    }
  }

  // -------------------------------------------------------------
  // Group History & Restore Modal Logic
  // -------------------------------------------------------------
  async function openHistoryModal() {
    if (!currentActivityId) return;
    const container = $('historyListContainer');
    if (!container) return;
    container.innerHTML = '<div class="muted" style="text-align:center;padding:24px;">이력 스냅샷을 불러오는 중...</div>';
    $('historyModal').hidden = false;

    try {
      const historyList = await api(`/api/inquiry/groups-history?activity_id=${encodeURIComponent(currentActivityId)}`);
      renderHistoryList(historyList);
    } catch (err) {
      container.innerHTML = `<div style="color:#b91c1c;padding:12px;">이력을 불러오지 못했습니다: ${escapeHtml(err.message)}</div>`;
    }
  }

  function renderHistoryList(historyList) {
    const container = $('historyListContainer');
    if (!container) return;
    container.innerHTML = '';

    if (!Array.isArray(historyList) || historyList.length === 0) {
      container.innerHTML = '<div class="muted" style="text-align:center;padding:24px;">기록된 편성 이력 스냅샷이 없습니다.</div>';
      return;
    }

    const typeLabels = {
      auto_assign: '🎲 무작위 배정 전 스냅샷',
      manual_assign: '✏️ 수동 배정 전 스냅샷',
      restore: '🔄 복원 전 스냅샷',
    };

    historyList.forEach((item) => {
      const card = document.createElement('div');
      card.style.border = '1px solid var(--line)';
      card.style.borderRadius = '8px';
      card.style.padding = '12px 14px';
      card.style.background = '#ffffff';

      const typeLabel = typeLabels[item.snapshot_type] || `📜 ${item.snapshot_type || '편성 이력'}`;
      const timeStr = item.created_at ? new Date(item.created_at).toLocaleString() : '-';

      const groups = item.snapshot?.groups || [];
      const groupSummary = groups.map((g) => {
        const memNames = (g.members || []).map((m) => m.display_name || m.name || m.student_id).join(', ');
        return `<strong>${escapeHtml(g.name)}:</strong> ${escapeHtml(memNames || '(없음)')}`;
      }).join(' · ');

      card.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;flex-wrap:wrap;gap:8px;">
          <div>
            <span class="chip" style="font-weight:600;">${escapeHtml(typeLabel)}</span>
            <span style="font-size:12px;color:var(--muted);margin-left:8px;">${escapeHtml(timeStr)}</span>
          </div>
          <button type="button" class="btn-restore-snapshot" data-id="${item.id}" style="padding:4px 12px;font-size:13px;min-height:32px;">
            🔄 이 구성으로 복원
          </button>
        </div>
        <div style="font-size:13px;color:#334155;line-height:1.5;">
          ${groupSummary || '<span class="muted">(모둠원 정보 없음)</span>'}
        </div>
      `;

      card.querySelector('.btn-restore-snapshot')?.addEventListener('click', () => handleRestoreSnapshot(item.id));
      container.appendChild(card);
    });
  }

  async function handleRestoreSnapshot(historyId) {
    if (!currentActivityId || !historyId) return;
    if (!confirm('선택한 이전 시점의 모둠 구성으로 복원하시겠습니까? 현재 모둠 상태도 새 이력으로 자동 보존됩니다.')) return;

    try {
      await api('/api/inquiry/groups-restore', {
        method: 'POST',
        body: JSON.stringify({ activity_id: currentActivityId, history_id: historyId }),
      });
      notice('선택한 모둠 구성이 성공적으로 복원되었습니다.');
      $('historyModal').hidden = true;
      await refreshWorkspaceSummary();
    } catch (err) {
      notice('복원 중 오류가 발생했습니다: ' + err.message, true);
    }
  }

  // -------------------------------------------------------------
  // Activity Modal (Create / Edit / Clone / Delete)
  // -------------------------------------------------------------
  function openModal(act = null) {
    const modal = $('activityModal');
    const titleEl = $('modalTitle');
    modal.hidden = false;

    if (act) {
      titleEl.textContent = '탐구 활동 수정하기';
      $('formActivityId').value = act.id;
      $('formClassId').value = act.class_id;
      $('formClassId').disabled = true;
      $('formTitle').value = act.title;
      $('formMode').value = act.mode || 'standard';
      $('jigsawTopicsConfigField').hidden = $('formMode').value !== 'jigsaw';
      if (act.mode === 'jigsaw' && act.jigsaw_config?.topics) {
        $('formJigsawTopics').value = (act.jigsaw_config.topics || []).map((t) => t.title).join('\n');
      } else {
        $('formJigsawTopics').value = '';
      }
      $('formGoal').value = act.learning_goal;
      $('formGuide').value = act.guide || '';
      $('formDuration').value = act.expected_duration || 40;
      $('formStages').value = (act.stages || []).join(', ');

      const mc = act.mission_config || {};
      $('formMissionType').value = mc.type || 'none';
      $('missionQuizField').hidden = mc.type !== 'quiz';
      $('missionGameField').hidden = mc.type !== 'game';
      if (mc.type === 'quiz') $('formMissionQuiz').value = mc.problem_id || '';
      if (mc.type === 'game') $('formMissionGame').value = mc.game_id || '';
      $('formMissionDesc').value = mc.description || '';
    } else {
      titleEl.textContent = '새 탐구 활동 만들기';
      $('formActivityId').value = '';
      $('formClassId').disabled = false;
      if (classes.length > 0) $('formClassId').value = classes[0].id;
      $('formTitle').value = '';
      $('formMode').value = 'standard';
      $('jigsawTopicsConfigField').hidden = true;
      $('formJigsawTopics').value = '1. 물의 증발 조건 (온도, 바람, 습도)\n2. 물의 응결 조건과 현상\n3. 우리 생활 속 증발의 활용과 사례';
      $('formGoal').value = '';
      $('formGuide').value = '1. 각자 생각 카드를 1개 이상 작성하세요.\n2. 친구의 의견에 질문을 남기세요.\n3. 기록자는 모둠 결론을 정리하세요.';
      $('formDuration').value = 40;
      $('formStages').value = '문제 탐색, 모둠 토의, 결론 도출, 공유 및 성찰';
      $('formMissionType').value = 'none';
      $('missionQuizField').hidden = true;
      $('missionGameField').hidden = true;
      $('formMissionDesc').value = '';
    }
  }

  async function handleSaveActivity() {
    const actId = $('formActivityId').value;
    const isEdit = Boolean(actId);

    const stagesStr = $('formStages').value;
    const stages = stagesStr
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);

    const missionType = $('formMissionType').value;
    const missionConfig = { type: missionType };
    if (missionType === 'quiz') {
      missionConfig.problem_id = $('formMissionQuiz').value;
      const q = (availableResources.quizzes || []).find((x) => x.id === missionConfig.problem_id);
      missionConfig.title = q?.title || '연계 퀴즈';
    } else if (missionType === 'game') {
      missionConfig.game_id = $('formMissionGame').value;
      const g = (availableResources.games || []).find((x) => x.id === missionConfig.game_id);
      missionConfig.title = g?.title || '학습 게임';
    }
    missionConfig.description = $('formMissionDesc').value.trim();

    const mode = $('formMode').value || 'standard';
    const payload = {
      class_id: $('formClassId').value,
      title: $('formTitle').value.trim(),
      learning_goal: $('formGoal').value.trim(),
      guide: $('formGuide').value.trim(),
      expected_duration: parseInt($('formDuration').value || 40, 10),
      stages,
      mission_config: missionConfig,
      mode,
    };

    if (mode === 'jigsaw') {
      const topicTitles = $('formJigsawTopics').value
        .split('\n')
        .map((s) => s.trim())
        .filter(Boolean);
      payload.topics = topicTitles.map((t, idx) => ({ id: `top_${idx + 1}`, title: t }));
    }

    try {
      if (isEdit) {
        payload.activity_id = actId;
        await api('/api/inquiry/activity-update', { method: 'POST', body: JSON.stringify(payload) });
        notice('탐구 활동이 수정되었습니다.');
      } else {
        await api('/api/inquiry/activity-create', { method: 'POST', body: JSON.stringify(payload) });
        notice('새로운 탐구 활동이 생성되었습니다.');
      }
      $('activityModal').hidden = true;
      await loadActivities();
      if (currentActivityId === actId) {
        await refreshWorkspaceSummary();
      }
    } catch (err) {
      notice(err.message, true);
    }
  }

  async function handleCloneActivity(activityId) {
    try {
      await api('/api/inquiry/activity-clone', {
        method: 'POST',
        body: JSON.stringify({ activity_id: activityId }),
      });
      notice('활동이 복제되었습니다.');
      await loadActivities();
    } catch (err) {
      notice(err.message, true);
    }
  }

  async function handleDeleteActivity(activityId) {
    if (!confirm('정말로 이 활동을 삭제하시겠습니까? 관련된 모둠 기록과 성찰, 출구 티켓이 모두 삭제됩니다.')) return;
    try {
      await api('/api/inquiry/activity-delete', {
        method: 'POST',
        body: JSON.stringify({ activity_id: activityId }),
      });
      notice('활동이 삭제되었습니다.');
      await loadActivities();
    } catch (err) {
      notice(err.message, true);
    }
  }

  // -------------------------------------------------------------
  // Presentation & Document Viewer Modal (PDF & PPTX)
  // -------------------------------------------------------------
  let currentViewerFile = null;
  let currentViewerSlides = [];
  let currentSlideIndex = 1;
  let pdfCurrentPage = 1;
  let pdfZoomLevel = 100;

  function bindFileViewerEvents() {
    $('viewerBtnClose')?.addEventListener('click', closeViewerModal);
    $('viewerBtnPrev')?.addEventListener('click', () => {
      if (currentViewerFile?.file_type === 'pdf') {
        if (pdfCurrentPage > 1) {
          pdfCurrentPage--;
          updatePdfView();
        }
      } else {
        goToSlide(currentSlideIndex - 1);
      }
    });
    $('viewerBtnNext')?.addEventListener('click', () => {
      if (currentViewerFile?.file_type === 'pdf') {
        pdfCurrentPage++;
        updatePdfView();
      } else {
        goToSlide(currentSlideIndex + 1);
      }
    });
    $('viewerSlideSelect')?.addEventListener('change', (e) => {
      const idx = parseInt(e.target.value, 10);
      if (!isNaN(idx)) goToSlide(idx);
    });
    $('viewerBtnFullscreen')?.addEventListener('click', toggleFullscreen);
    $('viewerBtnRetry')?.addEventListener('click', () => {
      if (currentViewerFile) openViewerModal(currentViewerFile);
    });

    $('viewerBtnZoomIn')?.addEventListener('click', () => zoomPdf(25));
    $('viewerBtnZoomOut')?.addEventListener('click', () => zoomPdf(-25));
    $('viewerBtnZoomReset')?.addEventListener('click', () => zoomPdf(0, true));

    window.addEventListener('keydown', handleViewerKeydown);
  }

  function handleViewerKeydown(e) {
    const overlay = $('viewerModalOverlay');
    if (!overlay || overlay.hidden) return;

    if (e.key === 'Escape') {
      if (overlay.classList.contains('is-fullscreen')) {
        toggleFullscreen(false);
      } else {
        closeViewerModal();
      }
      return;
    }

    if (currentViewerFile?.file_type === 'pdf') {
      if (e.key === 'ArrowLeft' || e.key === 'PageUp') {
        if (pdfCurrentPage > 1) {
          pdfCurrentPage--;
          updatePdfView();
        }
      } else if (e.key === 'ArrowRight' || e.key === 'PageDown' || e.key === ' ') {
        pdfCurrentPage++;
        updatePdfView();
      } else if (e.key === 'f' || e.key === 'F') {
        toggleFullscreen();
      }
    } else if (currentViewerFile?.file_type === 'pptx') {
      if (e.key === 'ArrowLeft' || e.key === 'PageUp' || e.key === 'p' || e.key === 'P') {
        goToSlide(currentSlideIndex - 1);
      } else if (e.key === 'ArrowRight' || e.key === 'PageDown' || e.key === ' ' || e.key === 'n' || e.key === 'N') {
        goToSlide(currentSlideIndex + 1);
      } else if (e.key === 'Home') {
        goToSlide(1);
      } else if (e.key === 'End') {
        goToSlide(currentViewerSlides.length);
      } else if (e.key === 'f' || e.key === 'F') {
        toggleFullscreen();
      }
    }
  }

  async function openViewerModal(file) {
    currentViewerFile = file;
    currentViewerSlides = [];
    currentSlideIndex = 1;
    pdfCurrentPage = 1;
    pdfZoomLevel = 100;

    const overlay = $('viewerModalOverlay');
    if (!overlay) return;
    overlay.hidden = false;
    overlay.classList.remove('is-fullscreen');

    $('viewerFileTitle').textContent = file.file_name;
    $('viewerFileTitle').title = file.file_name;
    $('viewerFileIcon').textContent = file.file_type === 'pdf' ? '📄' : '📊';

    const badge = $('viewerFileTypeBadge');
    badge.textContent = file.file_type.toUpperCase();
    badge.className = file.file_type === 'pdf' ? 'file-badge-pdf' : 'file-badge-pptx';

    const downloadUrl = `/api/inquiry/file-download?file_id=${encodeURIComponent(file.id)}`;
    $('viewerBtnDownload').href = `${downloadUrl}&download=1`;
    const newTabBtn = $('viewerBtnNewTab');
    if (newTabBtn) newTabBtn.href = downloadUrl;

    const errorBox = $('viewerErrorBox');
    const loadingSpinner = $('viewerLoadingSpinner');
    const slideCanvas = $('viewerSlideCanvas');
    const pdfFrame = $('viewerPdfFrame');
    const zoomControls = $('viewerZoomControls');
    const slideSelect = $('viewerSlideSelect');

    errorBox.hidden = true;
    loadingSpinner.hidden = true;
    slideCanvas.style.display = 'none';
    pdfFrame.style.display = 'none';
    zoomControls.style.display = 'none';
    slideSelect.style.display = 'none';

    if (file.file_type === 'pdf') {
      zoomControls.style.display = 'flex';
      $('viewerBtnPrev').style.display = 'inline-block';
      $('viewerBtnNext').style.display = 'inline-block';
      pdfFrame.style.display = 'block';
      updatePdfView();
    } else if (file.file_type === 'pptx') {
      $('viewerBtnPrev').style.display = 'inline-block';
      $('viewerBtnNext').style.display = 'inline-block';
      slideSelect.style.display = 'inline-block';
      loadingSpinner.hidden = false;

      try {
        const data = await api(`/api/inquiry/file-slides?file_id=${encodeURIComponent(file.id)}`);
        loadingSpinner.hidden = true;
        currentViewerSlides = data.slides || [];
        if (currentViewerSlides.length === 0) {
          errorBox.hidden = false;
          $('viewerErrorMessage').textContent = '슬라이드 내용을 찾을 수 없습니다.';
          return;
        }

        slideSelect.innerHTML = currentViewerSlides.map((s, idx) =>
          `<option value="${idx + 1}">슬라이드 ${idx + 1}: ${escapeHtml(s.title || '').slice(0, 20)}</option>`
        ).join('');

        slideCanvas.style.display = 'flex';
        renderSlide(1);
      } catch (err) {
        loadingSpinner.hidden = true;
        errorBox.hidden = false;
        $('viewerErrorMessage').textContent = err.message || '슬라이드를 불러오지 못했습니다.';
      }
    }
  }

  function updatePdfView() {
    if (!currentViewerFile) return;
    $('viewerPageCounter').textContent = `${pdfCurrentPage} 페이지`;
    $('viewerBtnPrev').disabled = pdfCurrentPage <= 1;
    $('viewerBtnNext').disabled = false;
    const pdfFrame = $('viewerPdfFrame');
    if (pdfFrame) {
      pdfFrame.src = `/api/inquiry/file-download?file_id=${encodeURIComponent(currentViewerFile.id)}#toolbar=1&navpanes=1&page=${pdfCurrentPage}&zoom=${pdfZoomLevel}`;
    }
  }

  function renderSlide(index) {
    if (!currentViewerSlides || currentViewerSlides.length === 0) return;
    if (index < 1) index = 1;
    if (index > currentViewerSlides.length) index = currentViewerSlides.length;
    currentSlideIndex = index;

    const slide = currentViewerSlides[index - 1];
    $('viewerPageCounter').textContent = `${index} / ${currentViewerSlides.length}`;

    const selectEl = $('viewerSlideSelect');
    if (selectEl) selectEl.value = String(index);

    $('viewerBtnPrev').disabled = index <= 1;
    $('viewerBtnNext').disabled = index >= currentViewerSlides.length;

    $('viewerSlideTitle').textContent = slide.title || `슬라이드 ${index}`;

    const bulletsContainer = $('viewerSlideBullets');
    bulletsContainer.innerHTML = '';
    const richParas = slide.formatted_paragraphs || [];

    if (richParas.length > 0) {
      richParas.forEach((p) => {
        const item = document.createElement('div');
        item.className = 'slide-stage-bullet-item';
        if (p.align && p.align !== 'left') {
          item.style.justifyContent = p.align === 'center' ? 'center' : 'flex-end';
        }
        let innerHtml = '<span class="slide-bullet-dot"></span><span class="slide-bullet-text">';
        if (p.runs && p.runs.length > 0) {
          p.runs.forEach((r) => {
            let style = '';
            if (r.bold) style += 'font-weight:700;';
            if (r.italic) style += 'font-style:italic;';
            if (r.color) style += `color:${escapeHtml(r.color)};`;
            innerHtml += `<span style="${style}">${escapeHtml(r.text)}</span>`;
          });
        } else {
          innerHtml += escapeHtml(p.text);
        }
        innerHtml += '</span>';
        item.innerHTML = innerHtml;
        bulletsContainer.appendChild(item);
      });
    } else if (slide.paragraphs && slide.paragraphs.length > 0) {
      slide.paragraphs.forEach((pText) => {
        const item = document.createElement('div');
        item.className = 'slide-stage-bullet-item';
        item.innerHTML = `
          <span class="slide-bullet-dot"></span>
          <span class="slide-bullet-text">${escapeHtml(pText)}</span>
        `;
        bulletsContainer.appendChild(item);
      });
    } else if (!slide.images || slide.images.length === 0) {
      bulletsContainer.innerHTML = '<div class="muted" style="font-size:18px;">(슬라이드 본문 텍스트가 없습니다)</div>';
    }

    const mediaContainer = $('viewerSlideMedia');
    if (mediaContainer) {
      mediaContainer.innerHTML = '';
      const images = slide.images || [];
      if (images.length > 0) {
        mediaContainer.style.display = 'flex';
        const hasNoText = (!richParas || richParas.length === 0) && (!slide.paragraphs || slide.paragraphs.length === 0);
        mediaContainer.className = hasNoText ? 'slide-stage-media has-only-images' : 'slide-stage-media';
        images.forEach((img) => {
          const imgEl = document.createElement('img');
          imgEl.src = img.data_url;
          imgEl.alt = img.name || '슬라이드 그림';
          imgEl.title = img.name || '슬라이드 그림';
          mediaContainer.appendChild(imgEl);
        });
      } else {
        mediaContainer.style.display = 'none';
      }
    }

    const notesDrawer = $('viewerSlideNotesDrawer');
    if (slide.notes && slide.notes.trim()) {
      notesDrawer.style.display = 'block';
      $('viewerSlideNotesText').textContent = slide.notes;
    } else {
      notesDrawer.style.display = 'none';
    }
  }

  function goToSlide(index) {
    renderSlide(index);
  }

  function toggleFullscreen(forceState) {
    const overlay = $('viewerModalOverlay');
    if (!overlay) return;

    const isFull = typeof forceState === 'boolean'
      ? forceState
      : !overlay.classList.contains('is-fullscreen');

    if (isFull) {
      overlay.classList.add('is-fullscreen');
      $('viewerBtnFullscreen').textContent = '🗗 창 모드';
      if (overlay.requestFullscreen && !document.fullscreenElement) {
        overlay.requestFullscreen().catch(() => {});
      }
    } else {
      overlay.classList.remove('is-fullscreen');
      $('viewerBtnFullscreen').textContent = '⛶ 전체 화면';
      if (document.fullscreenElement && document.exitFullscreen) {
        document.exitFullscreen().catch(() => {});
      }
    }
  }

  function zoomPdf(delta, reset = false) {
    if (reset) {
      pdfZoomLevel = 100;
    } else {
      pdfZoomLevel = Math.max(50, Math.min(200, pdfZoomLevel + delta));
    }
    const resetBtn = $('viewerBtnZoomReset');
    if (resetBtn) resetBtn.textContent = `${pdfZoomLevel}%`;
    if (currentViewerFile?.file_type === 'pdf') {
      updatePdfView();
    }
  }

  function closeViewerModal() {
    const overlay = $('viewerModalOverlay');
    if (!overlay) return;
    toggleFullscreen(false);
    overlay.hidden = true;
    const pdfFrame = $('viewerPdfFrame');
    if (pdfFrame) pdfFrame.src = 'about:blank';
    currentViewerFile = null;
    currentViewerSlides = [];
  }

  // -------------------------------------------------------------
  // Jigsaw Cooperative Inquiry Controls
  // -------------------------------------------------------------
  async function handleJigsawStageChange(targetStage) {
    if (!currentActivityId || !currentSummary) return;
    const act = currentSummary.activity;
    const rev = (act.jigsaw_config || {}).revision || 1;
    try {
      await api('/api/inquiry/jigsaw-stage', {
        method: 'POST',
        body: JSON.stringify({
          activity_id: currentActivityId,
          stage: targetStage,
          expected_revision: rev,
        }),
      });
      notice(`직소 단계가 전환되었습니다.`);
      await refreshWorkspaceSummary();
    } catch (err) {
      notice(err.message, true);
      await refreshWorkspaceSummary();
    }
  }

  let selectedExemptionStudentId = null;
  function openExemptionModal(studentId, studentName, isExempt) {
    selectedExemptionStudentId = studentId;
    $('exemptionStudentId').value = studentId;
    $('exemptionStudentInfo').textContent = `${studentName} 학생 (${studentId})`;
    $('exemptionReasonInput').value = isExempt ? '기존 면제 승인됨 (사유 수정 가능)' : '';
    $('jigsawExemptionModal').hidden = false;
  }

  async function handleSaveExemption() {
    if (!currentActivityId || !selectedExemptionStudentId) return;
    const reason = $('exemptionReasonInput').value.trim();
    if (!reason) {
      alert('면제/예외 사유를 입력해 주세요.');
      return;
    }
    try {
      await api('/api/inquiry/jigsaw-exemption', {
        method: 'POST',
        body: JSON.stringify({
          activity_id: currentActivityId,
          student_id: selectedExemptionStudentId,
          is_exempt: true,
          reason,
        }),
      });
      notice('면제 승인이 저장되었습니다.');
      $('jigsawExemptionModal').hidden = true;
      await refreshWorkspaceSummary();
    } catch (err) {
      notice(err.message, true);
    }
  }

  async function renderJigsawControl(act) {
    const card = $('jigsawControlCard');
    if (!card) return;
    if (act.mode !== 'jigsaw') {
      card.hidden = true;
      return;
    }
    card.hidden = false;

    const jcfg = act.jigsaw_config || {};
    const stage = jcfg.stage || 'home_prep';
    const stageBadge = $('currentJigsawStageBadge');
    const stageLabels = {
      home_prep: '1. 모집단 준비',
      expert_inquiry: '2. 전문가 탐구',
      home_sharing: '3. 모집단 복귀·설명',
      final_submission: '4. 최종 종합 제출',
    };
    if (stageBadge) {
      stageBadge.textContent = stageLabels[stage] || stage;
    }

    const stageBtns = {
      home_prep: $('btnStageHomePrep'),
      expert_inquiry: $('btnStageExpertInquiry'),
      home_sharing: $('btnStageHomeSharing'),
      final_submission: $('btnStageFinalSubmission'),
    };
    Object.entries(stageBtns).forEach(([k, btn]) => {
      if (btn) {
        if (k === stage) {
          btn.style.background = '#10b981';
          btn.style.color = '#ffffff';
          btn.style.fontWeight = '700';
        } else {
          btn.style.background = '';
          btn.style.color = '';
          btn.style.fontWeight = '';
        }
      }
    });

    // Render Student Matrix
    const tbody = $('jigsawStudentMatrixTbody');
    if (tbody) {
      tbody.innerHTML = '';
      const members = act.members || [];
      const topics = jcfg.topics || [];
      const exemptions = jcfg.exemptions || [];
      const groups = currentSummary?.groups || [];

      if (members.length === 0) {
        tbody.innerHTML = '<tr><td colspan="8" class="muted" style="text-align:center;padding:16px;">모둠 배정 후 학생별 소주제 현황이 표시됩니다.</td></tr>';
      } else {
        members.forEach((m) => {
          const sId = m.student_id;
          const tr = document.createElement('tr');
          const homeG = groups.find((g) => g.id === m.home_group_id);
          const expertG = groups.find((g) => g.id === m.expert_group_id);
          const topic = topics.find((t) => t.id === m.topic_id);
          const isExempt = exemptions.some((e) => e.student_id === sId && (!e.topic_id || e.topic_id === m.topic_id));
          const explanationReported = m.explanation_status === 'completed';
          const teacherConfirmed = Boolean(m.teacher_confirmed);

          tr.innerHTML = `
            <td>${m.number || m.student_number || '-'}</td>
            <td><strong>${escapeHtml(m.display_name || m.student_name || sId)}</strong></td>
            <td><span class="chip">${escapeHtml(homeG?.name || m.home_group_id || '-')}</span></td>
            <td><strong>${escapeHtml(topic?.title || m.topic_id || '-')}</strong></td>
            <td><span class="chip" style="background:#ecfdf5;color:#065f46;">${escapeHtml(expertG?.name || m.expert_group_id || '-')}</span></td>
            <td>
              ${explanationReported ? '<span style="color:#16a34a;font-weight:700;">✅ 보고됨</span>' : '<span class="muted">대기</span>'}
            </td>
            <td>
              <button type="button" class="btn-confirm-toggle secondary" style="padding:2px 8px;font-size:12px;min-height:28px;${teacherConfirmed ? 'background:#dcfce7;color:#15803d;font-weight:700;' : ''}">
                ${teacherConfirmed ? '✓ 승인 완료' : '미확인'}
              </button>
            </td>
            <td>
              <button type="button" class="btn-exemption-toggle secondary" style="padding:2px 8px;font-size:12px;min-height:28px;${isExempt ? 'color:#dc2626;font-weight:700;' : ''}">
                ${isExempt ? '면제됨' : '면제'}
              </button>
            </td>
          `;

          tr.querySelector('.btn-confirm-toggle')?.addEventListener('click', async () => {
            try {
              await api('/api/inquiry/jigsaw-explain-confirm', {
                method: 'POST',
                body: JSON.stringify({
                  activity_id: currentActivityId,
                  student_id: sId,
                  confirmed: !teacherConfirmed,
                }),
              });
              await refreshWorkspaceSummary();
            } catch (err) {
              notice(err.message, true);
            }
          });

          tr.querySelector('.btn-exemption-toggle')?.addEventListener('click', () => {
            openExemptionModal(sId, m.display_name || m.student_name || sId, isExempt);
          });

          tbody.appendChild(tr);
        });
      }
    }

    // Render Gate Cards for Home Groups
    const gateContainer = $('jigsawGateStatusCards');
    if (gateContainer) {
      gateContainer.innerHTML = '';
      const homeGroups = (currentSummary?.groups || []).filter((g) => g.group_type === 'home' || !g.group_type || g.group_type === 'standard');
      for (const hg of homeGroups) {
        try {
          const gate = await api(`/api/inquiry/jigsaw-gate?activity_id=${currentActivityId}&group_id=${hg.id}`);
          const cardEl = document.createElement('div');
          cardEl.style.background = '#ffffff';
          cardEl.style.padding = '10px 12px';
          cardEl.style.border = `1px solid ${gate.can_submit ? '#86efac' : '#fca5a5'}`;
          cardEl.style.borderRadius = '8px';
          cardEl.innerHTML = `
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
              <strong>${escapeHtml(hg.name)}</strong>
              <span class="chip" style="${gate.can_submit ? 'background:#dcfce7;color:#166534;' : 'background:#fee2e2;color:#991b1b;'}font-weight:700;">
                ${gate.can_submit ? '통과 가능' : '보완 필요'}
              </span>
            </div>
            <div style="font-size:12px;color:var(--muted);">${escapeHtml(gate.message || '')}</div>
          `;
          gateContainer.appendChild(cardEl);
        } catch (_) {}
      }
    }
  }

  function escapeHtml(str) {
    if (!str) return '';
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#039;');
  }

  // Start app
  window.addEventListener('DOMContentLoaded', init);
})();
