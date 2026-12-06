// Together Inquiry Lab ('함께 탐구실') Student Workspace JS
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);

  let currentActivityId = null;
  let currentGroupId = null;
  let workspaceData = null;
  let expectedVersion = 1;
  let selectedCategory = '생각';
  let pollInterval = null;
  let isEditingConclusion = false;
  let conclusionDirty = false;
  let helpWidget = null;
  let helpWidgetContext = '';
  let helpPollTick = 0;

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
      const err = new Error(data.error || `요청 실패 (${res.status})`);
      err.status = res.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  // -------------------------------------------------------------
  // Initialization
  // -------------------------------------------------------------
  async function init() {
    bindEvents();

    const params = new URLSearchParams(window.location.search);
    const activityParam = (params.get('activity_id') || '').trim();
    const codeParam = params.get('code');
    if (activityParam) {
      // Direct-open from the student home. Authorization is re-checked by the
      // workspace API, so a tampered ID only yields the server's denial.
      await attemptActivity(activityParam);
    } else if (codeParam) {
      $('inputEntryCode').value = codeParam.toUpperCase();
      // Try auto joining
      await attemptJoin(codeParam.toUpperCase());
    } else {
      // Check if student has active session
      checkExistingSession();
    }
  }

  async function checkExistingSession() {
    try {
      // Ask the essay session: it is the one this page logs in and out with, and both the classroom-PC
      // server and the online server answer it. (/api/session exists on the classroom PC only, and there it
      // reports the class-code cookie, not this login.)
      const session = await api('/api/essay/session').catch(() => null);
      if (session && session.role === 'student') {
        // User logged in as student; show name if known
        $('identity').textContent = '학생';
        $('logout').hidden = false;
      }
    } catch (_) {}
  }

  function bindEvents() {
    // Join by code form
    $('joinCodeForm')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const code = $('inputEntryCode').value.trim().toUpperCase();
      if (!code) return;
      await attemptJoin(code);
    });

    // Student login form (fallback)
    $('studentLoginForm')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const form = e.target;
      const body = {
        login: form.login.value.trim(),
        password: form.password.value,
      };
      try {
        await api('/api/essay/login', { method: 'POST', body: JSON.stringify(body) });
        // The class-tool receiver stops asking while signed out; tell it the student is in now.
        try { window.EssayToolkit?.refreshReceiver?.(); } catch (_) {}
        notice('학생으로 로그인되었습니다.');
        const pendingActivityId = (new URLSearchParams(window.location.search).get('activity_id') || '').trim();
        const code = $('inputEntryCode').value.trim().toUpperCase();
        if (pendingActivityId) {
          await attemptActivity(pendingActivityId);
        } else if (code) {
          await attemptJoin(code);
        } else {
          window.location.reload();
        }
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

    // Tab buttons
    $('tabBtnCards')?.addEventListener('click', () => switchTab('paneCards', 'tabBtnCards'));
    $('tabBtnJigsaw')?.addEventListener('click', () => switchTab('paneJigsaw', 'tabBtnJigsaw'));
    $('tabBtnMission')?.addEventListener('click', () => switchTab('paneMission', 'tabBtnMission'));
    $('tabBtnReflection')?.addEventListener('click', () => switchTab('paneReflection', 'tabBtnReflection'));
    $('tabBtnExitTicket')?.addEventListener('click', () => switchTab('paneExitTicket', 'tabBtnExitTicket'));
    $('tabBtnFiles')?.addEventListener('click', () => switchTab('paneFiles', 'tabBtnFiles'));

    // Jigsaw action buttons
    $('btnSavePersonalSummary')?.addEventListener('click', handleSavePersonalSummary);
    $('btnReportExplanation')?.addEventListener('click', handleReportExplanation);
    $('btnSubmitFinalJigsaw')?.addEventListener('click', handleSubmitFinalJigsaw);

    bindFileViewerEvents();

    // Category chips for idea card
    document.querySelectorAll('.category-filter-chip').forEach((chip) => {
      chip.addEventListener('click', (e) => {
        document.querySelectorAll('.category-filter-chip').forEach((c) => c.classList.remove('selected'));
        chip.classList.add('selected');
        selectedCategory = chip.getAttribute('data-cat') || '생각';
      });
    });

    // Add idea card
    $('addCardForm')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      await handleAddCard();
    });

    // Shared Conclusion Textarea
    const concText = $('sharedConclusionText');
    concText?.addEventListener('input', () => { conclusionDirty = true; });
    concText?.addEventListener('focus', () => {
      isEditingConclusion = true;
    });
    concText?.addEventListener('blur', () => {
      isEditingConclusion = false;
    });

    $('btnSaveConclusion')?.addEventListener('click', async () => {
      await saveSharedConclusion();
    });

    // Group Reflection Form
    $('groupReflectionForm')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      await handleSaveReflection();
    });

    // Exit Ticket Form
    $('exitTicketForm')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      await handleSaveExitTicket();
    });

    // Mission Progress Form
    $('missionProgressForm')?.addEventListener('submit', handleSaveMissionProgress);
  }

  function switchTab(paneId, btnId) {
    document.querySelectorAll('.tab-pane').forEach((p) => (p.hidden = true));
    document.querySelectorAll('.tab-btn').forEach((b) => b.classList.remove('active'));

    const pane = $(paneId);
    const btn = $(btnId);
    if (pane) pane.hidden = false;
    if (btn) btn.classList.add('active');
  }

  // -------------------------------------------------------------
  // Join Flow
  // -------------------------------------------------------------
  async function attemptJoin(code) {
    try {
      const res = await api('/api/inquiry/join', {
        method: 'POST',
        body: JSON.stringify({ code }),
      });

      currentActivityId = res.activity_id;
      // Load workspace
      await loadWorkspace();
      $('entrySection').hidden = true;
      $('workspaceSection').hidden = false;
      startPolling();
    } catch (err) {
      if (err.status === 401) {
        // Needs login
        $('studentLoginPrompt').hidden = false;
        notice('모둠에 참여하려면 먼저 학생 로그인이 필요합니다.', true);
      } else {
        notice(err.message, true);
      }
    }
  }

  async function attemptActivity(activityId) {
    currentActivityId = activityId;
    const prompt = $('studentLoginPrompt');
    if (prompt) prompt.hidden = true;
    try {
      await loadWorkspace();
      if (prompt) prompt.hidden = true;
      $('entrySection').hidden = true;
      $('workspaceSection').hidden = false;
      startPolling();
    } catch (err) {
      currentActivityId = null;
      if (err.status === 401) {
        if (prompt) prompt.hidden = false;
        notice('탐구 활동을 열려면 먼저 학생 로그인이 필요합니다.', true);
      }
    }
  }

  // -------------------------------------------------------------
  // Workspace Loading & Polling
  // -------------------------------------------------------------
  async function loadWorkspace() {
    if (!currentActivityId) return;
    try {
      workspaceData = await api(`/api/inquiry/workspace?activity_id=${encodeURIComponent(currentActivityId)}`);
      currentGroupId = workspaceData.group?.id;
      if (!conclusionDirty) expectedVersion = workspaceData.shared_notes?.version || 1;
      renderWorkspace();
    } catch (err) {
      notice(err.message, true);
      throw err;
    }
  }

  function startPolling() {
    stopPolling();
    pollInterval = setInterval(async () => {
      if (!currentActivityId) return;
      try {
        const fresh = await api(`/api/inquiry/workspace?activity_id=${encodeURIComponent(currentActivityId)}`);
        // If versions changed or cards changed
        const oldVersion = workspaceData?.shared_notes?.version;
        workspaceData = fresh;
        if (!isEditingConclusion && !conclusionDirty) expectedVersion = fresh.shared_notes?.version || 1;

        // Render cards and status
        renderActivityStatus();
        renderIdeaCards();
        renderMission();
        helpPollTick = (helpPollTick + 1) % 4;
        if (helpPollTick === 0) helpWidget?.refresh?.();

        // Update conclusion only if user is NOT currently typing in the box
        if (!isEditingConclusion && !conclusionDirty && oldVersion !== expectedVersion) {
          $('sharedConclusionText').value = fresh.shared_notes?.conclusion || '';
          $('syncStatusNotice').textContent = `버전 ${expectedVersion} (동기화됨)`;
        }
      } catch (_) {}
    }, 4000);
  }

  function stopPolling() {
    if (pollInterval) {
      clearInterval(pollInterval);
      pollInterval = null;
    }
  }

  // -------------------------------------------------------------
  // Workspace Rendering
  // -------------------------------------------------------------
  function renderWorkspace() {
    if (!workspaceData) return;
    renderActivityStatus();
    renderGroupInfo();
    renderJigsaw();
    renderIdeaCards();
    renderSharedConclusion();
    renderMission();
    renderReflection();
    renderExitTicket();
    renderGroupFiles();
    renderStudentHelp();
  }

  function renderStudentHelp() {
    if (!workspaceData?.activity) return;
    const host = $('studentHelpRequest');
    if (!host || !window.StudentHelpRequestWidget) return;
    const act = workspaceData.activity;
    const key = act.id + '|' + act.class_id;
    if (helpWidget && helpWidgetContext === key) return;
    helpWidgetContext = key;
    host.replaceChildren();
    helpWidget = window.StudentHelpRequestWidget.create({
      host,
      contextType: 'inquiry',
      contextId: act.id,
      classId: act.class_id,
      title: '선생님 도움 요청'
    });
  }

  function renderActivityStatus() {
    const act = workspaceData.activity;
    $('activityTitle').textContent = act.title;
    $('learningGoal').textContent = act.learning_goal;
    $('activityGuide').textContent = act.guide || '선생님의 안내에 따라 모둠원과 협력하여 탐구를 진행하세요.';

    const statusBadge = $('activityStatusBadge');
    const pausedBanner = $('pausedBanner');
    const finishedBanner = $('finishedBanner');

    pausedBanner.hidden = act.status !== 'paused';
    finishedBanner.hidden = act.status !== 'finished';

    if (act.status === 'in_progress') {
      statusBadge.textContent = '진행 중';
      statusBadge.style.background = '#dcfce7';
      statusBadge.style.color = '#166534';
    } else if (act.status === 'paused') {
      statusBadge.textContent = '일시 정지';
      statusBadge.style.background = '#fef3c7';
      statusBadge.style.color = '#92400e';
    } else if (act.status === 'finished') {
      statusBadge.textContent = '활동 종료';
      statusBadge.style.background = '#fee2e2';
      statusBadge.style.color = '#991b1b';
    } else {
      statusBadge.textContent = '대기 중';
      statusBadge.style.background = '#e2e8f0';
      statusBadge.style.color = '#475569';
    }

    // Stepper
    const stepper = $('studentStepper');
    stepper.innerHTML = '';
    const stages = act.stages || [];
    stages.forEach((stageName, idx) => {
      const step = document.createElement('div');
      step.className = `student-step ${idx === act.current_stage_index ? 'active' : idx < act.current_stage_index ? 'completed' : ''}`;
      step.innerHTML = `${idx < act.current_stage_index ? '✓ ' : ''}${idx + 1}. ${escapeHtml(stageName)}`;
      stepper.appendChild(step);
    });
  }

  function renderGroupInfo() {
    const grp = workspaceData.group;
    const banner = $('groupBanner');
    $('groupName').textContent = grp.name || '모둠';
    banner.style.borderLeftColor = grp.color || 'var(--green)';

    const membersBox = $('groupMembersList');
    membersBox.innerHTML = '';
    const members = grp.members || [];

    // Find my role
    let myRole = '모둠원';
    // Match current student if user identity available, else default to member role
    members.forEach((m) => {
      const chip = document.createElement('span');
      chip.className = 'group-member-tag';
      chip.innerHTML = `${escapeHtml(m.display_name)} <span class="role-badge role-${m.role.replace(/\s+/g, '_')}">${escapeHtml(m.role)}</span>`;
      membersBox.appendChild(chip);

      // If actor matches or marked
      if (m.student_id === workspaceData.my_exit_ticket?.student_id || members.length === 1) {
        myRole = m.role;
      }
    });

    $('myRoleText').textContent = myRole;
  }

  function renderIdeaCards() {
    const grid = $('ideaCardsGrid');
    grid.innerHTML = '';
    const cards = workspaceData.shared_notes?.cards || [];

    if (cards.length === 0) {
      grid.innerHTML = '<p class="muted" style="grid-column:1/-1;text-align:center;padding:24px 0;">아직 붙은 생각 카드가 없습니다. 위 입력창에 첫 번째 생각 카드를 붙여보세요!</p>';
      return;
    }

    cards.forEach((c) => {
      const cardEl = document.createElement('div');
      cardEl.className = `idea-card cat-${c.category || '생각'}`;
      cardEl.innerHTML = `
        <div style="font-size:15px;line-height:1.6;white-space:pre-wrap;margin-bottom:12px;">${escapeHtml(c.text)}</div>
        <div style="display:flex;justify-content:space-between;align-items:center;font-size:12px;color:var(--muted);border-top:1px solid #f1f5f9;padding-top:8px;">
          <div>
            <strong>${escapeHtml(c.author_name || '모둠원')}</strong>
            <span style="margin-left:4px;" class="card-category-chip">${escapeHtml(c.category || '생각')}</span>
          </div>
          <span>${c.created_at?.slice(11, 16) || ''}</span>
        </div>
      `;
      grid.appendChild(cardEl);
    });
  }

  function renderSharedConclusion() {
    if (!isEditingConclusion && !conclusionDirty) {
      $('sharedConclusionText').value = workspaceData.shared_notes?.conclusion || '';
      $('syncStatusNotice').textContent = `버전 ${expectedVersion} (동기화됨)`;
    }
  }

  function renderMission() {
    const act = workspaceData.activity;
    const mission = act.mission_status;
    const box = $('missionContentBox');
    const chkContainer = $('missionChecklistContainer');

    if (!mission || !mission.enabled) {
      $('missionTitle').textContent = '🎯 협력 미션: 자율 모둠 탐구';
      box.innerHTML = '<p style="margin:0;">선생님께서 별도의 연계 퀴즈를 지정하지 않은 자율 탐구 활동입니다. 모둠원들과 목표를 향해 생각을 모아 결론을 도출하세요.</p>';
      chkContainer.innerHTML = '';
      return;
    }

    $('missionTitle').textContent = `🎯 협력 미션: [${mission.type === 'quiz' ? '퀴즈 풀기' : mission.type === 'game' ? '학습 게임' : '과제'}] ${escapeHtml(mission.title || mission.fallback_title || '')}`;

    const mp = workspaceData.shared_notes?.mission_progress || {};
    const isSubmitted = mp.status === 'submitted' || mp.status === 'done' || mp.status === 'completed';
    const teacherScore = (mp.score !== null && mp.score !== undefined) ? mp.score : null;

    let html = '';
    if (mission.type === 'quiz') {
      if (mission.available) {
        html = `
          <div style="font-size:16px;font-weight:600;margin-bottom:8px;">문제: ${escapeHtml(mission.prompt || mission.title)}</div>
          <p class="muted" style="margin:0 0 10px;font-size:14px;">모둠원들과 토의하여 바른 정답과 도출 근거를 협력하여 찾아내세요.</p>
          <div style="margin-top:12px;padding:12px;background:#f8fafc;border-radius:8px;border:1px solid #cbd5e1;">
            <label style="display:block;font-weight:600;margin-bottom:6px;font-size:14px;" for="quizConsensusAnswer">
              💡 모둠 합의 정답 및 근거 작성:
            </label>
            <textarea id="quizConsensusAnswer" rows="3" style="width:100%;box-sizing:border-box;padding:8px 10px;border-radius:6px;border:1px solid var(--line);font-size:14px;resize:vertical;" placeholder="모둠원들이 함께 토의하여 합의한 최종 정답과 도출 이유를 적어주세요.">${escapeHtml(mp.consensus_answer || mp.strategy_note || '')}</textarea>
            <div style="display:flex;align-items:center;justify-content:space-between;margin-top:8px;flex-wrap:wrap;gap:8px;">
              <span id="quizScoreNotice" style="font-size:13px;font-weight:600;color:#1e6b4b;">
                ${teacherScore !== null ? `⭐ 선생님 평가 점수: ${teacherScore}점` : isSubmitted ? '✅ 모둠 합의 답안이 제출되었습니다. (선생님 확인 및 피드백 대기)' : '모둠 토의 후 아래 버튼을 누르면 합의 답안이 관제실에 실시간으로 공유됩니다.'}
              </span>
              <button id="btnSubmitQuizAnswer" type="button" style="min-height:36px;padding:6px 14px;background:var(--primary);color:white;border:none;border-radius:6px;font-weight:600;cursor:pointer;">
                📝 모둠 합의 답안 제출
              </button>
            </div>
            ${mp.teacher_feedback ? `<div style="margin-top:8px;padding:8px 12px;background:#f0fdf4;border-radius:6px;border:1px solid #86efac;font-size:13px;color:#166534;line-height:1.4;">💬 <strong>선생님 피드백:</strong> ${escapeHtml(mp.teacher_feedback)}</div>` : ''}
          </div>
        `;
      } else {
        html = `<div style="color:#b91c1c;">⚠️ ${escapeHtml(mission.message || '')} (선생님의 추가 안내를 참고하세요)</div>`;
      }
    } else if (mission.type === 'game') {
      if (mission.available) {
        const gameParams = new URLSearchParams({
          game_id: mission.game_id || '',
          activity_id: workspaceData.activity?.id || '',
        });
        const gameUrl = `/학생용_프로그램/game-entry.html?${gameParams.toString()}`;
        html = `
          <div style="font-size:16px;font-weight:600;margin-bottom:8px;">연계 학습 게임: ${escapeHtml(mission.title)}</div>
          <p class="muted" style="margin:0 0 12px;font-size:14px;">선생님이 개설한 학급 게임에 모둠원들과 함께 접속하여 협력 플레이를 진행하세요.</p>
          <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:12px;">
            <a href="${gameUrl}" target="_blank" class="button" style="text-decoration:none;display:inline-flex;align-items:center;gap:6px;">
              🎮 [${escapeHtml(workspaceData.group?.name || '우리 모둠')}] 연계 게임 참여
            </a>
          </div>
          <div style="margin-top:12px;padding:12px;background:#f8fafc;border-radius:8px;border:1px solid #cbd5e1;">
            <label style="display:block;font-weight:600;margin-bottom:6px;font-size:14px;" for="gameStrategyNote">
              📋 모둠 협력 플레이 기록 및 전략 소감:
            </label>
            <textarea id="gameStrategyNote" rows="2" style="width:100%;box-sizing:border-box;padding:8px 10px;border-radius:6px;border:1px solid var(--line);font-size:14px;resize:vertical;" placeholder="게임에서 달성한 기록(예: 3단계 도달, 850점)과 사용한 모둠 협력 전략을 적어주세요.">${escapeHtml(mp.strategy_note || '')}</textarea>
            <div style="display:flex;align-items:center;justify-content:space-between;margin-top:8px;flex-wrap:wrap;gap:8px;">
              <span id="gameScoreNotice" style="font-size:13px;font-weight:600;color:#1e6b4b;">
                ${teacherScore !== null ? `⭐ 선생님 확인 점수: ${teacherScore}점` : isSubmitted ? '✅ 게임 수행 기록이 제출되었습니다. (선생님 관제실 공유)' : '게임을 플레이한 후 기록과 소감을 작성해 제출하세요.'}
              </span>
              <button id="btnSubmitGameReport" type="button" class="secondary" style="min-height:36px;padding:6px 14px;font-weight:600;cursor:pointer;">
                📋 게임 협력 수행 기록 제출
              </button>
            </div>
            ${mp.teacher_feedback ? `<div style="margin-top:8px;padding:8px 12px;background:#f0fdf4;border-radius:6px;border:1px solid #86efac;font-size:13px;color:#166534;line-height:1.4;">💬 <strong>선생님 피드백:</strong> ${escapeHtml(mp.teacher_feedback)}</div>` : ''}
          </div>
        `;
      } else {
        html = `<div style="color:#b91c1c;">⚠️ ${escapeHtml(mission.message || '')}</div>`;
      }
    }

    if (mission.description) {
      html += `<div style="margin-top:10px;padding:8px 12px;background:white;border-radius:6px;border:1px solid var(--line);font-size:14px;"><strong>목표:</strong> ${escapeHtml(mission.description)}</div>`;
    }

    box.innerHTML = html;

    // Attach interactive event listeners for quiz & game
    if (mission.type === 'quiz') {
      box.querySelector('#btnSubmitQuizAnswer')?.addEventListener('click', async () => {
        const answer = box.querySelector('#quizConsensusAnswer')?.value?.trim() || '';
        if (!answer) {
          notice('모둠 합의 정답과 그 이유를 먼저 적어주세요.', true);
          return;
        }
        const ok = await submitMissionData({
          status: 'submitted',
          submission_type: 'quiz',
          consensus_answer: answer,
          strategy_note: `모둠 합의 답안: ${answer}`,
        });
        if (ok) {
          notice('모둠 합의 답안이 선생님 관제실로 안전하게 제출되었습니다!');
          const noticeEl = box.querySelector('#quizScoreNotice');
          if (noticeEl) {
            noticeEl.textContent = '✅ 모둠 합의 답안 제출 완료 (선생님 확인 및 피드백 대기)';
          }
        }
      });
    } else if (mission.type === 'game') {
      box.querySelector('#btnSubmitGameReport')?.addEventListener('click', async () => {
        const note = box.querySelector('#gameStrategyNote')?.value?.trim() || '';
        if (!note) {
          notice('게임에서 달성한 기록이나 협력 전략을 먼저 적어주세요.', true);
          return;
        }
        const ok = await submitMissionData({
          status: 'submitted',
          submission_type: 'game',
          strategy_note: note,
        });
        if (ok) {
          notice('게임 협력 수행 기록이 선생님 관제실로 제출되었습니다!');
          const noticeEl = box.querySelector('#gameScoreNotice');
          if (noticeEl) {
            noticeEl.textContent = '✅ 게임 협력 수행 기록 제출 완료 (선생님 관제실 공유)';
          }
        }
      });
    }

    // Checklist
    const checklist = workspaceData.shared_notes?.checklist || [
      { id: 'c1', text: '모둠원 전원이 생각 카드 1개 이상 작성하기', checked: false },
      { id: 'c2', text: '친구의 카드에 대해 질문이나 근거 이야기하기', checked: false },
      { id: 'c3', text: '모둠 합의 결론 작성 완료하기', checked: false },
    ];

    chkContainer.innerHTML = '';
    checklist.forEach((item, idx) => {
      const row = document.createElement('label');
      row.style.display = 'flex';
      row.style.alignItems = 'center';
      row.style.gap = '8px';
      row.style.margin = '6px 0';
      row.style.cursor = 'pointer';

      row.innerHTML = `
        <input type="checkbox" class="chk-mission-item" data-idx="${idx}" ${item.checked ? 'checked' : ''}>
        <span style="${item.checked ? 'text-decoration:line-through;color:var(--muted);' : ''}">${escapeHtml(item.text)}</span>
      `;

      row.querySelector('.chk-mission-item')?.addEventListener('change', async (e) => {
        checklist[idx].checked = e.target.checked;
        await syncChecklist(checklist);
      });

      chkContainer.appendChild(row);
    });

    // Populate mission progress inputs
    const displayScore = (mp.self_reported_score !== null && mp.self_reported_score !== undefined)
      ? mp.self_reported_score
      : ((mp.score !== null && mp.score !== undefined) ? mp.score : '');
    if ($('inputMissionScore')) $('inputMissionScore').value = displayScore;
    if ($('selectMissionStatus')) $('selectMissionStatus').value = (mp.status === 'submitted' || mp.status === 'done' || mp.status === 'completed') ? 'submitted' : (mp.status || 'in_progress');
    if ($('inputMissionStrategy')) $('inputMissionStrategy').value = mp.strategy_note || '';
  }

  function renderReflection() {
    const ref = workspaceData.reflection;
    if (ref) {
      $('refPraise').value = ref.collaboration_praise || '';
      $('refEvidence').value = ref.evidence_used || '';
      $('refImprovements').value = ref.next_improvements || '';
    }
  }

  function renderExitTicket() {
    const t = workspaceData.my_exit_ticket;
    const noticeEl = $('exitTicketSubmittedNotice');
    if (t) {
      $('exitContribution').value = t.my_contribution || '';
      $('exitLearned').value = t.learned_new || '';
      $('exitQuestions').value = t.remaining_questions || '';
      noticeEl.hidden = false;
      noticeEl.textContent = `✅ 출구 티켓이 제출되었습니다. (${t.submitted_at?.slice(11, 16)} 저장)`;
    } else {
      noticeEl.hidden = true;
    }
  }

  // -------------------------------------------------------------
  // Actions: Add Card, Save Conclusion (Optimistic Lock), Reflection, Exit Ticket
  // -------------------------------------------------------------
  async function handleAddCard() {
    if (!currentActivityId || !currentGroupId) return;
    const input = $('inputCardText');
    const text = input.value.trim();
    if (!text) return;

    try {
      const res = await api('/api/inquiry/card-add', {
        method: 'POST',
        body: JSON.stringify({
          activity_id: currentActivityId,
          group_id: currentGroupId,
          text,
          category: selectedCategory,
        }),
      });

      input.value = '';
      notice('생각 카드가 모둠판에 붙었습니다!');
      expectedVersion = res.version;
      // Reload workspace
      await loadWorkspace();
    } catch (err) {
      notice(err.message, true);
    }
  }

  async function saveSharedConclusion() {
    if (!currentActivityId || !currentGroupId) return;
    const conclusion = $('sharedConclusionText').value.trim();
    $('syncStatusNotice').textContent = '저장 중...';

    try {
      const res = await api('/api/inquiry/notes-sync', {
        method: 'POST',
        body: JSON.stringify({
          activity_id: currentActivityId,
          group_id: currentGroupId,
          expected_version: expectedVersion,
          conclusion,
        }),
      });

      if (res.conflict) {
        notice('다른 모둠원이 먼저 저장했습니다. 작성 중인 글을 유지했으니 최신 내용과 비교해 주세요.', true);
        const serverConclusion = res.shared_notes?.conclusion || '';
        if (await appConfirm('다른 모둠원의 최신 결론:\n' + serverConclusion + '\n\n현재 작성한 글과 비교한 뒤, 현재 글을 다음 버전으로 저장할 준비가 되었나요? 확인 후 저장 버튼을 다시 눌러 주세요.', { okLabel: '저장하기' })) {
          expectedVersion = res.current_version;
        }
        $('syncStatusNotice').textContent = `버전 ${expectedVersion} (충돌 확인 필요)`;
      } else {
        expectedVersion = res.version;
        conclusionDirty = $('sharedConclusionText').value.trim() !== conclusion;
        notice('모둠 합의 결론이 안전하게 저장되었습니다.');
        $('syncStatusNotice').textContent = `버전 ${expectedVersion} (저장 완료)`;
      }
    } catch (err) {
      notice(err.message, true);
      $('syncStatusNotice').textContent = '저장 실패';
    }
  }

  async function syncChecklist(checklist) {
    if (!currentActivityId || !currentGroupId) return;
    try {
      const res = await api('/api/inquiry/notes-sync', {
        method: 'POST',
        body: JSON.stringify({
          activity_id: currentActivityId,
          group_id: currentGroupId,
          expected_version: expectedVersion,
          checklist,
        }),
      });
      if (!res.conflict) {
        expectedVersion = res.version;
      }
    } catch (_) {}
  }

  async function handleSaveReflection() {
    if (!currentActivityId || !currentGroupId) return;
    const payload = {
      activity_id: currentActivityId,
      group_id: currentGroupId,
      collaboration_praise: $('refPraise').value.trim(),
      evidence_used: $('refEvidence').value.trim(),
      next_improvements: $('refImprovements').value.trim(),
    };

    try {
      await api('/api/inquiry/reflection-update', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      notice('모둠 성찰이 저장되었습니다. 선생님과 모둠 친구들에게 공유됩니다.');
    } catch (err) {
      notice(err.message, true);
    }
  }

  async function handleSaveExitTicket() {
    if (!currentActivityId) return;
    const payload = {
      activity_id: currentActivityId,
      my_contribution: $('exitContribution').value.trim(),
      learned_new: $('exitLearned').value.trim(),
      remaining_questions: $('exitQuestions').value.trim(),
    };

    try {
      await api('/api/inquiry/exit-ticket-submit', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      notice('출구 티켓이 선생님께 비밀로 안전하게 제출되었습니다! 🔒');
      $('exitTicketSubmittedNotice').hidden = false;
      $('exitTicketSubmittedNotice').textContent = '✅ 출구 티켓이 제출되었습니다. (선생님만 확인 가능)';
    } catch (err) {
      notice(err.message, true);
    }
  }

  async function submitMissionData(fields) {
    if (!currentActivityId || !currentGroupId) return false;
    const prevMp = workspaceData.shared_notes?.mission_progress || {};
    const missionProgress = {
      ...prevMp,
      ...fields,
      reported_at: new Date().toISOString(),
    };

    // Protect official score: students cannot forge official teacher score
    delete missionProgress.score;
    if (prevMp.score !== undefined && prevMp.score !== null) {
      missionProgress.score = prevMp.score;
    }

    try {
      const res = await api('/api/inquiry/notes-sync', {
        method: 'POST',
        body: JSON.stringify({
          activity_id: currentActivityId,
          group_id: currentGroupId,
          expected_version: expectedVersion,
          mission_progress: missionProgress,
        }),
      });
      if (res.conflict) {
        if (res.shared_notes) {
          expectedVersion = res.shared_notes.version;
          workspaceData.shared_notes = res.shared_notes;
        }
      } else {
        expectedVersion = res.version;
        if (workspaceData.shared_notes) {
          workspaceData.shared_notes.mission_progress = res.shared_notes?.mission_progress || missionProgress;
          workspaceData.shared_notes.version = res.version;
        }
      }
      return true;
    } catch (err) {
      notice(err.message, true);
      return false;
    }
  }

  async function handleSaveMissionProgress(e) {
    e.preventDefault();
    const scoreVal = $('inputMissionScore')?.value.trim();
    const statusVal = $('selectMissionStatus')?.value || 'submitted';
    const strategyVal = $('inputMissionStrategy')?.value.trim() || '';

    const payload = {
      status: statusVal,
      strategy_note: strategyVal,
      self_reported_score: (scoreVal !== '' && !isNaN(scoreVal)) ? parseInt(scoreVal, 10) : null,
      submission_type: workspaceData.activity?.mission_config?.type || 'custom',
    };

    const ok = await submitMissionData(payload);
    if (ok) {
      notice('모둠 협력 미션 수행 기록이 선생님 관제실로 전송되었습니다.');
    }
  }

  // -------------------------------------------------------------
  // Group Files & Presentation Viewer (PDF & PPTX)
  // -------------------------------------------------------------
  let currentViewerFile = null;
  let currentViewerSlides = [];
  let currentSlideIndex = 1;
  let pdfCurrentPage = 1;
  let pdfZoomLevel = 100;

  function bindFileViewerEvents() {
    const dropZone = $('fileUploadDropZone');
    const fileInput = $('groupFileInput');

    dropZone?.addEventListener('click', () => fileInput?.click());
    dropZone?.addEventListener('dragover', (e) => {
      e.preventDefault();
      dropZone.classList.add('dragover');
    });
    dropZone?.addEventListener('dragleave', () => dropZone.classList.remove('dragover'));
    dropZone?.addEventListener('drop', (e) => {
      e.preventDefault();
      dropZone.classList.remove('dragover');
      const files = e.dataTransfer?.files;
      if (files && files.length > 0) {
        uploadFile(files[0]);
      }
    });

    fileInput?.addEventListener('change', (e) => {
      const files = e.target.files;
      if (files && files.length > 0) {
        uploadFile(files[0]);
        fileInput.value = '';
      }
    });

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

  function renderGroupFiles() {
    const files = (workspaceData && workspaceData.files) || [];
    const quotaBadge = $('groupFileQuotaBadge');
    if (quotaBadge) {
      quotaBadge.textContent = `제출 ${files.length} / 5개`;
      if (files.length >= 5) {
        quotaBadge.style.background = '#fee2e2';
        quotaBadge.style.color = '#991b1b';
      } else {
        quotaBadge.style.background = '';
        quotaBadge.style.color = '';
      }
    }

    const container = $('groupFilesListContainer');
    if (!container) return;

    if (files.length === 0) {
      container.innerHTML = `
        <div style="text-align:center;padding:32px 16px;background:#f8fafc;border-radius:10px;border:1px dashed #cbd5e1;color:var(--muted);">
          <span style="font-size:32px;display:block;margin-bottom:6px;">📂</span>
          아직 제출된 모둠 자료가 없습니다.<br>
          발표할 PDF 또는 PowerPoint(PPTX) 파일을 드래그하여 올려보세요!
        </div>
      `;
      return;
    }

    container.innerHTML = files.map((file) => {
      const isPdf = file.file_type === 'pdf';
      const sizeStr = file.file_size < 1024 * 1024
        ? `${Math.round(file.file_size / 1024)} KB`
        : `${(file.file_size / (1024 * 1024)).toFixed(1)} MB`;
      const badgeClass = isPdf ? 'file-badge-pdf' : 'file-badge-pptx';
      const timeStr = file.uploaded_at ? new Date(file.uploaded_at).toLocaleString('ko-KR') : '';

      return `
        <div class="file-item-card" data-file-id="${escapeHtml(file.id)}">
          <div style="display:flex;align-items:center;gap:12px;overflow:hidden;flex:1;min-width:240px;">
            <span style="font-size:24px;">${isPdf ? '📄' : '📊'}</span>
            <div style="overflow:hidden;">
              <div style="display:flex;align-items:center;gap:8px;">
                <span class="${badgeClass}">${isPdf ? 'PDF' : 'PPTX'}</span>
                <strong style="font-size:15px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" title="${escapeHtml(file.file_name)}">${escapeHtml(file.file_name)}</strong>
              </div>
              <div style="font-size:12px;color:var(--muted);margin-top:2px;">
                크기: ${sizeStr} · 올린 사람: <strong>${escapeHtml(file.uploader_name || '모둠원')}</strong> · ${timeStr}
              </div>
            </div>
          </div>
          <div style="display:flex;align-items:center;gap:8px;">
            <button type="button" class="btn-present-file" data-file-id="${escapeHtml(file.id)}" style="padding:6px 14px;font-size:13px;font-weight:700;">🖥️ 열람 및 발표</button>
            <a href="/api/inquiry/file-download?file_id=${encodeURIComponent(file.id)}&download=1" download class="secondary" style="padding:6px 12px;min-height:34px;text-decoration:none;font-size:13px;display:inline-flex;align-items:center;">💾 다운로드</a>
            <button type="button" class="secondary btn-delete-file" data-file-id="${escapeHtml(file.id)}" style="padding:6px 10px;min-height:34px;color:#dc2626;border-color:#fca5a5;font-size:13px;">🗑️ 삭제</button>
          </div>
        </div>
      `;
    }).join('');

    container.querySelectorAll('.btn-present-file').forEach((btn) => {
      btn.addEventListener('click', () => {
        const fileId = btn.getAttribute('data-file-id');
        const file = files.find((f) => f.id === fileId);
        if (file) openViewerModal(file);
      });
    });

    container.querySelectorAll('.btn-delete-file').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const fileId = btn.getAttribute('data-file-id');
        const file = files.find((f) => f.id === fileId);
        if (!file) return;
        if (await appConfirm(`'${file.file_name}' 파일을 정말 삭제하시겠습니까?`, { okLabel: '삭제', danger: true })) {
          await handleDeleteFile(fileId);
        }
      });
    });
  }

  function setUploadNotice(msg, isError = false) {
    const el = $('uploadResultNotice');
    if (!el) return;
    el.textContent = msg;
    el.className = isError ? 'card' : 'saved';
    if (isError) {
      el.style.background = '#fee2e2';
      el.style.borderColor = '#fca5a5';
      el.style.color = '#991b1b';
      el.style.fontWeight = '600';
    }
    el.hidden = !msg;
  }

  async function uploadFile(file) {
    if (!file) return;
    setUploadNotice('');

    const ext = file.name.split('.').pop()?.toLowerCase();
    if (ext === 'ppt') {
      setUploadNotice("옛날 PPT 형식(.ppt)은 지원되지 않습니다. PowerPoint에서 '다른 이름으로 저장'을 눌러 .pptx 또는 .pdf로 변환한 후 올려주세요.", true);
      return;
    }
    if (ext !== 'pdf' && ext !== 'pptx') {
      setUploadNotice('PDF(.pdf) 또는 PowerPoint(.pptx) 파일만 제출할 수 있습니다.', true);
      return;
    }
    if (file.size > 20 * 1024 * 1024) {
      setUploadNotice('파일 크기가 허용 범위(20MB)를 초과했습니다.', true);
      return;
    }

    const currentFiles = (workspaceData && workspaceData.files) || [];
    if (currentFiles.length >= 5) {
      setUploadNotice('모둠당 최대 5개까지만 제출할 수 있습니다. 기존 파일을 삭제한 후 다시 시도해 주세요.', true);
      return;
    }

    const progressSec = $('uploadProgressSection');
    const progressBar = $('uploadProgressBar');
    const progressText = $('uploadProgressPercent');
    const statusText = $('uploadStatusText');

    if (progressSec) progressSec.hidden = false;
    if (progressBar) progressBar.style.width = '0%';
    if (progressText) progressText.textContent = '0%';
    if (statusText) statusText.textContent = `'${file.name}' 업로드 준비 중...`;

    let base64;
    try {
      base64 = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => {
          const dataUrl = String(reader.result || '');
          const comma = dataUrl.indexOf(',');
          if (comma < 0) return reject(new Error('파일을 읽지 못했습니다.'));
          resolve(dataUrl.slice(comma + 1));
        };
        reader.onerror = () => reject(new Error('파일을 읽지 못했습니다.'));
        reader.readAsDataURL(file);
      });
    } catch (err) {
      if (progressSec) progressSec.hidden = true;
      setUploadNotice(`❌ 업로드 실패: ${err.message || '파일을 읽지 못했습니다.'}`, true);
      return;
    }

    const xhr = new XMLHttpRequest();
    const url = '/api/inquiry/file-upload';
    const payload = JSON.stringify({
      activity_id: currentActivityId,
      group_id: currentGroupId,
      filename: file.name,
      file_base64: base64,
    });

    xhr.open('POST', url, true);
    xhr.setRequestHeader('Content-Type', 'application/json');
    if (statusText) statusText.textContent = `'${file.name}' 업로드 중...`;

    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) {
        const pct = Math.round((e.loaded / e.total) * 100);
        if (progressBar) progressBar.style.width = `${pct}%`;
        if (progressText) progressText.textContent = `${pct}%`;
      }
    };

    xhr.onload = async () => {
      if (progressSec) progressSec.hidden = true;
      if (xhr.status === 200 || xhr.status === 201) {
        setUploadNotice('✅ 파일이 성공적으로 제출되었습니다.');
        notice('모둠 자료가 성공적으로 등록되었습니다.');
        try {
          await loadWorkspace();
        } catch (_) {
          // loadWorkspace already showed the server message. Swallow the
          // rejection here so a refresh failure does not become unhandled.
        }
      } else {
        let errMsg = '파일 업로드에 실패했습니다.';
        try {
          const errData = JSON.parse(xhr.responseText);
          if (errData && errData.error) errMsg = errData.error;
        } catch (_) {}
        setUploadNotice(`❌ 업로드 실패: ${errMsg}`, true);
      }
    };

    xhr.onerror = () => {
      if (progressSec) progressSec.hidden = true;
      setUploadNotice('❌ 네트워크 오류로 파일을 업로드하지 못했습니다. 다시 시도해 주세요.', true);
    };

    xhr.send(payload);
  }

  async function handleDeleteFile(fileId) {
    try {
      await api('/api/inquiry/file-delete', {
        method: 'POST',
        body: JSON.stringify({ file_id: fileId }),
      });
      notice('파일이 삭제되었습니다.');
      await loadWorkspace();
    } catch (e) {
      notice(e.message, true);
    }
  }

  async function openViewerModal(file) {
    currentViewerFile = file;
    currentViewerSlides = [];
    currentSlideIndex = 1;
    pdfCurrentPage = 1;
    pdfZoomLevel = 100;

    const overlay = $('viewerModalOverlay');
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
  // Jigsaw Student Controls
  // -------------------------------------------------------------
  let myPersonalSummaryLoaded = false;

  async function renderJigsaw() {
    const act = workspaceData?.activity;
    const tabBtn = $('tabBtnJigsaw');
    const banner = $('jigsawStageBanner');
    if (!act || act.mode !== 'jigsaw') {
      if (tabBtn) tabBtn.hidden = true;
      if (banner) banner.hidden = true;
      return;
    }

    if (tabBtn) tabBtn.hidden = false;
    if (banner) banner.hidden = false;

    const jstage = act.jigsaw_info?.stage || (act.jigsaw_config || {}).stage || 'home_prep';
    const myGrp = workspaceData?.group || {};
    const myTopicId = act.jigsaw_info?.topic_id;
    const topics = (act.jigsaw_config || {}).topics || [];
    const myTopic = topics.find((t) => t.id === myTopicId);

    const stageLabels = {
      home_prep: '1. 모집단 준비',
      expert_inquiry: '2. 전문가 탐구',
      home_sharing: '3. 모집단 복귀·설명',
      final_submission: '4. 최종 종합 제출',
    };

    $('jigsawCurrentStageBadge').textContent = stageLabels[jstage] || jstage;
    $('jigsawMyTopicTitle').textContent = myTopic ? myTopic.title : (myTopicId || '배정 대기');

    const canEditPersonalSummary = jstage === 'expert_inquiry';
    const summaryText = $('jigsawSummaryText');
    const summaryPoints = $('jigsawKeyPointsInput');
    const saveSummaryBtn = $('btnSavePersonalSummary');
    if (summaryText) summaryText.readOnly = !canEditPersonalSummary;
    if (summaryPoints) summaryPoints.readOnly = !canEditPersonalSummary;
    if (saveSummaryBtn) saveSummaryBtn.disabled = !canEditPersonalSummary;

    const noticeMap = {
      home_prep: '모집단 모둠원들과 함께 탐구할 주제와 역할을 확인하고, 전문가 모둠으로 이동할 준비를 하세요.',
      expert_inquiry: '전문가 모둠 활동 중입니다. 소주제를 깊이 있게 탐구하고 [직소 소주제 요약 & 공유] 탭에서 핵심 내용을 정리하세요.',
      home_sharing: '모집단(홈 모둠)으로 복귀했습니다! 내가 탐구한 소주제를 친구들에게 설명하고 완료 보고를 누르세요.',
      final_submission: '모든 소주제의 준비가 끝났는지 확인하고 모둠 최종 결론을 제출하세요.',
    };
    $('jigsawStageNoticeText').textContent = noticeMap[jstage] || '';

    if (!myPersonalSummaryLoaded) {
      loadPersonalSummary();
    }

    $('jigsawSharingSection').hidden = jstage !== 'home_sharing' && jstage !== 'final_submission';
    $('jigsawFinalGateSection').hidden = jstage !== 'final_submission';

    const expStatus = myGrp.explanation_status || 'pending';
    const confirmed = Boolean(myGrp.teacher_confirmed);
    $('jigsawExplanationStatusBadge').textContent = expStatus === 'completed' ? '보고 완료' : '대기 중';
    $('jigsawExplanationStatusBadge').style.background = expStatus === 'completed' ? '#dcfce7' : '#f1f5f9';
    $('jigsawExplanationStatusBadge').style.color = expStatus === 'completed' ? '#166534' : '#475569';
    $('jigsawTeacherConfirmedBadge').hidden = !confirmed;

    const btnReport = $('btnReportExplanation');
    if (btnReport) {
      if (expStatus === 'completed') {
        btnReport.textContent = '✅ 설명 완료 보고됨 (수정 가능)';
      } else {
        btnReport.textContent = '✅ 친구들에게 설명 완료했습니다';
      }
    }

    if (jstage === 'home_sharing' || jstage === 'final_submission') {
      loadPeerSummaries();
    }

    if (jstage === 'final_submission') {
      checkJigsawGate();
    }
  }

  async function loadPersonalSummary() {
    if (!currentActivityId) return;
    try {
      const res = await api(`/api/inquiry/jigsaw-personal-summary?activity_id=${currentActivityId}`);
      if (res && res.found) {
        $('jigsawSummaryText').value = res.summary_text || res.summary?.summary_text || '';
        const pts = res.key_points || res.summary?.key_points || [];
        $('jigsawKeyPointsInput').value = Array.isArray(pts) ? pts.join(', ') : '';
      }
      myPersonalSummaryLoaded = true;
    } catch (_) {}
  }

  async function handleSavePersonalSummary() {
    if (!currentActivityId) return;
    const summaryText = $('jigsawSummaryText').value.trim();
    const rawPoints = $('jigsawKeyPointsInput').value.trim();
    const keyPoints = rawPoints ? rawPoints.split(',').map((p) => p.trim()).filter(Boolean) : [];

    try {
      await api('/api/inquiry/jigsaw-personal-summary', {
        method: 'POST',
        body: JSON.stringify({
          activity_id: currentActivityId,
          summary_text: summaryText,
          key_points: keyPoints,
        }),
      });
      $('jigsawSummarySaveNotice').textContent = '✓ 소주제 요약이 저장되었습니다.';
      setTimeout(() => {
        if ($('jigsawSummarySaveNotice')) $('jigsawSummarySaveNotice').textContent = '';
      }, 3000);
      notice('내 소주제 탐구 요약이 저장되었습니다.');
    } catch (err) {
      notice(err.message, true);
    }
  }

  async function handleReportExplanation() {
    if (!currentActivityId) return;
    const note = await appPrompt('모둠원들에게 설명한 내용을 간단히 남겨주세요 (선택 사항):', { value: '모둠원들에게 담당 소주제 핵심 내용을 설명했습니다.', okLabel: '보고하기' });
    if (note === null) return;
    try {
      await api('/api/inquiry/jigsaw-explain-report', {
        method: 'POST',
        body: JSON.stringify({
          activity_id: currentActivityId,
          note,
        }),
      });
      notice('설명 완료가 보고되었습니다. 선생님 확인 대기 중입니다.');
      await loadWorkspace();
    } catch (err) {
      notice(err.message, true);
    }
  }

  async function loadPeerSummaries() {
    const listEl = $('jigsawPeerSummariesList');
    if (!listEl || !workspaceData) return;

    const members = workspaceData.members || [];
    const myId = workspaceData.activity?.my_group?.student_id;
    const peers = members.filter((m) => m.student_id !== myId);

    if (peers.length === 0) {
      listEl.innerHTML = '<div style="font-size:13px;color:var(--muted);">다른 모둠원이 없습니다.</div>';
      return;
    }

    listEl.innerHTML = '';
    for (const p of peers) {
      try {
        const s = await api(`/api/inquiry/jigsaw-personal-summary?activity_id=${currentActivityId}&student_id=${p.student_id}`);
        const card = document.createElement('div');
        card.style.background = '#f8fafc';
        card.style.border = '1px solid #e2e8f0';
        card.style.borderRadius = '8px';
        card.style.padding = '10px 14px';

        const pts = (s.key_points || s.summary?.key_points || []).map((pt) => `<li>${escapeHtml(pt)}</li>`).join('');
        card.innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
            <strong>${escapeHtml(p.display_name || p.student_name || p.student_id)}</strong>
            <span class="chip">${escapeHtml(s.topic_title || p.topic_id || '소주제')}</span>
          </div>
          <p style="margin:0 0 6px;font-size:14px;white-space:pre-wrap;">${escapeHtml(s.summary_text || s.summary?.summary_text || '(아직 작성 중)')}</p>
          ${pts ? `<ul style="margin:0;padding-left:18px;font-size:13px;color:var(--muted);">${pts}</ul>` : ''}
        `;
        listEl.appendChild(card);
      } catch (_) {}
    }
  }

  async function checkJigsawGate() {
    const listEl = $('jigsawGateChecklist');
    if (!listEl || !currentActivityId || !currentGroupId) return;
    try {
      const gate = await api(`/api/inquiry/jigsaw-gate?activity_id=${currentActivityId}&group_id=${currentGroupId}`);
      listEl.innerHTML = '';
      const topics = gate.status_by_topic || [];
      topics.forEach((t) => {
        const item = document.createElement('div');
        item.style.padding = '8px 12px';
        item.style.marginBottom = '6px';
        item.style.borderRadius = '6px';
        item.style.display = 'flex';
        item.style.justifyContent = 'space-between';
        item.style.alignItems = 'center';
        item.style.background = t.satisfied ? '#ecfdf5' : '#fff1f2';
        item.style.border = `1px solid ${t.satisfied ? '#a7f3d0' : '#fecdd3'}`;
        item.innerHTML = `
          <span><strong>${escapeHtml(t.title)}:</strong> <span style="font-size:13px;color:var(--muted);">${escapeHtml(t.status_label)}</span></span>
          <span style="font-weight:700;color:${t.satisfied ? '#15803d' : '#be123c'};">${t.satisfied ? '✓ 완료' : '미완료'}</span>
        `;
        listEl.appendChild(item);
      });

      const btnSubmit = $('btnSubmitFinalJigsaw');
      if (btnSubmit) {
        btnSubmit.disabled = !gate.can_submit;
        if (!gate.can_submit) {
          btnSubmit.title = gate.message;
        } else {
          btnSubmit.title = '';
        }
      }
    } catch (_) {}
  }

  async function handleSubmitFinalJigsaw() {
    if (!currentActivityId || !currentGroupId) return;
    const conclusion = $('sharedConclusionText')?.value || '';
    if (!await appConfirm('우리 모둠의 최종 결론을 선생님께 제출하시겠습니까?', { okLabel: '제출하기' })) return;
    try {
      await api('/api/inquiry/jigsaw-final-submit', {
        method: 'POST',
        body: JSON.stringify({
          activity_id: currentActivityId,
          group_id: currentGroupId,
          final_report: conclusion,
        }),
      });
      notice('모둠 최종 종합 결론이 성공적으로 제출되었습니다!');
      await loadWorkspace();
    } catch (err) {
      notice(err.message, true);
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
