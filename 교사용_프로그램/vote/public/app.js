// 메인 교사용 대시보드 로직
document.addEventListener('DOMContentLoaded', () => {
  const socket = io({ path: '/vote/socket.io' });

  let currentPoll = null;
  let roulette = null;
  let serverInfo = null;

  // DOM 요소 참조
  const connectionStatus = document.getElementById('connectionStatus');
  const connectionText = document.getElementById('connectionText');
  const displayPollTitle = document.getElementById('displayPollTitle');
  const displayPollDesc = document.getElementById('displayPollDesc');
  const displayPollStatus = document.getElementById('displayPollStatus');
  const displayTotalVoters = document.getElementById('displayTotalVoters');
  const displayTotalVotes = document.getElementById('displayTotalVotes');
  const displayOptionCount = document.getElementById('displayOptionCount');

  // 입장 코드 및 QR DOM
  const codeBoxes = document.getElementById('codeBoxes');
  const shortUrlText = document.getElementById('shortUrlText');
  const qrImage = document.getElementById('qrImage');
  const voteUrlText = document.getElementById('voteUrlText');
  const btnCopyUrl = document.getElementById('btnCopyUrl');
  const btnOpenStudentPage = document.getElementById('btnOpenStudentPage');
  const btnRefreshCode = document.getElementById('btnRefreshCode');

  // 제어 버튼
  const btnToggleStatus = document.getElementById('btnToggleStatus');
  const btnResetVotes = document.getElementById('btnResetVotes');
  const resultList = document.getElementById('resultList');
  const chkShowResults = document.getElementById('chkShowResults');

  // 룰렛 컨트롤
  const btnSpinRoulette = document.getElementById('btnSpinRoulette');
  const chkExcludeZero = document.getElementById('chkExcludeZero');

  // 모달 참조
  const createModal = document.getElementById('createModal');
  const btnOpenCreateModal = document.getElementById('btnOpenCreateModal');
  const btnCloseCreateModal = document.getElementById('btnCloseCreateModal');
  const btnCancelCreate = document.getElementById('btnCancelCreate');
  const btnSubmitCreate = document.getElementById('btnSubmitCreate');
  const btnAddOption = document.getElementById('btnAddOption');
  const optionsContainer = document.getElementById('optionsContainer');
  const inputTitle = document.getElementById('inputTitle');
  const inputDesc = document.getElementById('inputDesc');
  const chkMultiple = document.getElementById('chkMultiple');
  const chkCreateShowResults = document.getElementById('chkCreateShowResults');

  const winnerModal = document.getElementById('winnerModal');
  const winnerName = document.getElementById('winnerName');
  const winnerDetail = document.getElementById('winnerDetail');
  const btnCloseWinnerModal = document.getElementById('btnCloseWinnerModal');

  // 룰렛 인스턴스 초기화
  roulette = new ProbabilityRoulette('rouletteCanvas', {
    onFinish: (winner) => {
      btnSpinRoulette.disabled = false;
      showWinnerModal(winner);
    }
  });

  // 서버 정보 가져오기 (QR 코드 & URL & 코드)
  async function loadServerInfo() {
    try {
      const res = await fetch('/vote/api/server-info');
      if (!res.ok) {
        throw new Error('HTTP ' + res.status);
      }
      serverInfo = await res.json();
      qrImage.src = serverInfo.qrDataUrl;
      voteUrlText.textContent = serverInfo.studentUrl;
      try {
        const u = new URL(serverInfo.studentUrl);
        shortUrlText.textContent = `${u.host}/student`;
      } catch {
        shortUrlText.textContent = `${window.location.host}/student`;
      }
      btnOpenStudentPage.href = serverInfo.studentUrl;

      if (serverInfo.joinCode) {
        renderJoinCode(serverInfo.joinCode);
      }
      if (chkShowResults && serverInfo.showResultsToStudents !== undefined) {
        chkShowResults.checked = Boolean(serverInfo.showResultsToStudents);
      }
    } catch (err) {
      console.error('서버 정보 조회 실패:', err);
      voteUrlText.textContent = window.location.origin + '/student.html';
      shortUrlText.textContent = `${window.location.host}/student`;
      btnOpenStudentPage.href = '/student.html';
    }
  }
  loadServerInfo();

  // 데이터 보유 정책 및 백업 상태 관련 DOM 참조
  const badgeRetentionPolicy = document.getElementById('badgeRetentionPolicy');
  const textRetentionSummary = document.getElementById('textRetentionSummary');
  const btnOpenRetentionModal = document.getElementById('btnOpenRetentionModal');
  const btnCreateBackup = document.getElementById('btnCreateBackup');
  const textBackupStatus = document.getElementById('textBackupStatus');
  const retentionModal = document.getElementById('retentionModal');
  const btnCloseRetentionModal = document.getElementById('btnCloseRetentionModal');
  const btnCancelRetention = document.getElementById('btnCancelRetention');
  const btnSaveRetention = document.getElementById('btnSaveRetention');
  const selectRetentionPeriod = document.getElementById('selectRetentionPeriod');
  const inputRetentionReason = document.getElementById('inputRetentionReason');
  const chkAutoDelete = document.getElementById('chkAutoDelete');

  let currentRetentionPolicy = null;

  const PERIOD_NAMES = {
    manual_only: '수동 삭제 전까지 보관',
    session_end: '수업 종료 시까지 보관 (투표 마감 시 정리)',
    '1_day': '1일간 보관',
    '7_days': '7일간 보관',
    semester: '학기 종료 시까지 보관 (1학기: 8월 말 / 2학기: 2월 말)'
  };

  async function loadRetentionPolicy() {
    try {
      const res = await fetch('/vote/api/retention-policy');
      if (!res.ok) return;
      currentRetentionPolicy = await res.json();
      renderRetentionPolicyView(currentRetentionPolicy);
    } catch (err) {
      console.warn('보유 정책 조회 실패:', err);
    }
  }

  function renderRetentionPolicyView(policy) {
    if (!badgeRetentionPolicy || !textRetentionSummary) return;
    if (policy.status === 'configured') {
      const periodLabel = PERIOD_NAMES[policy.period] || policy.period;
      badgeRetentionPolicy.textContent = `정책 확정됨 (${periodLabel})`;
      badgeRetentionPolicy.style.background = '#dcfce7';
      badgeRetentionPolicy.style.color = '#15803d';

      const updateText = policy.updatedAt ? new Date(policy.updatedAt).toLocaleDateString() : '';
      textRetentionSummary.innerHTML = `
        <strong>확정된 정책:</strong> [${periodLabel}] 기준 보관 | <strong>근거:</strong> ${escapeHtml(policy.reason || '학교 방침 준수')} | <strong>확정일:</strong> ${updateText}
        <br><span style="color: #64748b; font-size: 0.8rem;">※ 정책이 확정되어 필요 시 안전하게 중복 방지 토큰 해시를 정리할 수 있습니다.</span>
      `;
    } else {
      badgeRetentionPolicy.textContent = '정책 미설정 (설정 필요)';
      badgeRetentionPolicy.style.background = '#fef3c7';
      badgeRetentionPolicy.style.color = '#b45309';
      textRetentionSummary.innerHTML = `
        ⚠️ <strong>학교 데이터 보존 기한 정책 미확정 상태입니다.</strong>
        <br>규정에 맞게 [보유 정책 설정·확정] 버튼을 눌러 보존 기준을 먼저 확정한 후 토큰 해시 정리를 진행해주세요.
      `;
    }
  }

  async function loadBackupStatus() {
    if (!textBackupStatus) return;
    try {
      const res = await fetch('/vote/api/backup-status');
      if (!res.ok) return;
      const data = await res.json();
      if (data.latest) {
        const d = new Date(data.latest.createdAt).toLocaleString();
        const kb = (data.latest.sizeBytes / 1024).toFixed(1);
        textBackupStatus.innerHTML = `💾 <strong>최신 백업:</strong> ${escapeHtml(data.latest.filename)} (${kb} KB, ${d}) · 총 ${data.totalBackups}개 보관 중`;
      } else {
        textBackupStatus.innerHTML = `💾 <strong>백업 현황:</strong> 생성된 백업 없음 (지금 백업 생성 가능)`;
      }
    } catch (_) {}
  }

  // 백업 생성 버튼
  if (btnCreateBackup) {
    btnCreateBackup.addEventListener('click', async () => {
      btnCreateBackup.disabled = true;
      const origText = btnCreateBackup.textContent;
      btnCreateBackup.textContent = '백업 중...';
      try {
        const res = await fetch('/vote/api/backup', { method: 'POST' });
        const data = await res.json();
        if (data.success) {
          alert(`온라인 스냅샷 백업이 생성되었습니다!\n파일명: ${data.backup.filename}`);
          loadBackupStatus();
        } else {
          alert('백업 실패: ' + (data.error || data.message));
        }
      } catch (err) {
        alert('백업 요청 오류: ' + err.message);
      } finally {
        btnCreateBackup.disabled = false;
        btnCreateBackup.textContent = origText;
      }
    });
  }

  // 보유 정책 모달 열기/닫기
  if (btnOpenRetentionModal) {
    btnOpenRetentionModal.addEventListener('click', () => {
      if (currentRetentionPolicy) {
        selectRetentionPeriod.value = currentRetentionPolicy.period || 'manual_only';
        inputRetentionReason.value = currentRetentionPolicy.reason || '';
        chkAutoDelete.checked = Boolean(currentRetentionPolicy.autoDeleteEnabled);
      }
      retentionModal.classList.add('active');
    });
  }

  function closeRetentionModal() {
    if (retentionModal) retentionModal.classList.remove('active');
  }

  if (btnCloseRetentionModal) btnCloseRetentionModal.addEventListener('click', closeRetentionModal);
  if (btnCancelRetention) btnCancelRetention.addEventListener('click', closeRetentionModal);

  // 보유 정책 확정 저장
  if (btnSaveRetention) {
    btnSaveRetention.addEventListener('click', async () => {
      const period = selectRetentionPeriod.value;
      const reason = inputRetentionReason.value.trim();
      const autoDeleteEnabled = chkAutoDelete.checked;

      try {
        const res = await fetch('/vote/api/retention-policy', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ period, reason, autoDeleteEnabled })
        });
        const data = await res.json();
        if (data.success) {
          alert('데이터 보유 정책이 확정 및 저장되었습니다.');
          currentRetentionPolicy = data.policy;
          renderRetentionPolicyView(currentRetentionPolicy);
          closeRetentionModal();
        } else {
          alert('저장 실패: ' + (data.error || data.message));
        }
      } catch (err) {
        alert('요청 중 오류: ' + err.message);
      }
    });
  }

  // 중복 방지 토큰 해시 정리 (투표 집계 보존, 정책 확정 전제)
  const btnPurgeTokenHashes = document.getElementById('btnPurgeTokenHashes');
  if (btnPurgeTokenHashes) {
    btnPurgeTokenHashes.addEventListener('click', async () => {
      if (!currentRetentionPolicy || currentRetentionPolicy.status !== 'configured') {
        alert('데이터 보유 정책이 아직 확정되지 않았습니다.\n먼저 [보유 정책 설정·확정]에서 정책 기준을 확정해주세요.');
        if (btnOpenRetentionModal) btnOpenRetentionModal.click();
        return;
      }

      if (!confirm('투표 집계 결과(옵션별 득표수, 총 투표자수)는 온전히 보존되며, 기기 중복 방지용 토큰 해시만 안전하게 삭제되어 재투표가 가능해집니다.\n\n정말로 토큰 해시를 정리하시겠습니까?')) {
        return;
      }
      try {
        const res = await fetch('/vote/api/clear-voter-hashes', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ pollId: currentPoll ? currentPoll.id : null })
        });
        const data = await res.json();
        if (data.success) {
          alert('중복 방지 토큰 해시가 안전하게 정리되었습니다.\n(투표 집계 결과는 보존되었습니다)');
        } else {
          alert('정리 실패: ' + (data.error || data.message));
        }
      } catch (err) {
        alert('요청 처리 중 오류가 발생했습니다: ' + err.message);
      }
    });
  }

  loadRetentionPolicy();
  loadBackupStatus();

  if (chkShowResults) {
    chkShowResults.addEventListener('change', () => {
      socket.emit('admin:toggle_show_results', { show: chkShowResults.checked });
    });
  }

  // 6자리 코드를 숫자 박스들로 렌더링
  function renderJoinCode(code) {
    if (!codeBoxes) return;
    codeBoxes.innerHTML = '';
    const digits = code.toString().split('');
    digits.forEach(d => {
      const span = document.createElement('span');
      span.className = 'code-digit';
      span.textContent = d;
      codeBoxes.appendChild(span);
    });
  }

  // URL 복사 버튼
  btnCopyUrl.addEventListener('click', async () => {
    const url = serverInfo ? serverInfo.studentUrl : window.location.origin + '/student.html';
    try {
      await navigator.clipboard.writeText(url);
      const originalText = btnCopyUrl.textContent;
      btnCopyUrl.textContent = '복사됨!';
      setTimeout(() => btnCopyUrl.textContent = originalText, 1800);
    } catch (e) {
      alert('주소: ' + url);
    }
  });

  // 6자리 코드 새로고침
  if (btnRefreshCode) {
    btnRefreshCode.addEventListener('click', () => {
      if (confirm('학생 참여 코드를 새로 발급하시겠습니까?')) {
        socket.emit('admin:refresh_code');
      }
    });
  }

  // 소켓 연결 상태 감지
  socket.on('connect', () => {
    connectionText.textContent = '서버 연결됨';
    connectionStatus.style.background = '#ecfdf5';
    connectionStatus.style.color = '#065f46';
  });

  socket.on('disconnect', () => {
    connectionText.textContent = '연결 끊김 (재연결 중)';
    connectionStatus.style.background = '#fef2f2';
    connectionStatus.style.color = '#991b1b';
  });

  // 투표 상태 수신
  socket.on('poll:state', (poll) => {
    updatePollView(poll);
    loadServerInfo(); // QR 코드 및 코드 갱신
  });
  socket.on('poll:updated', (poll) => updatePollView(poll));
  socket.on('poll:closed', (poll) => updatePollView(poll));
  socket.on('poll:reopened', (poll) => updatePollView(poll));

  // 화면 갱신 함수
  function updatePollView(poll) {
    currentPoll = poll;

    displayPollTitle.textContent = poll.title;
    displayPollDesc.textContent = poll.description || (poll.allowMultiple ? '복수 선택 가능' : '단일 선택 투표');
    displayTotalVoters.textContent = poll.totalVoters;
    displayTotalVotes.textContent = poll.totalVotes;
    displayOptionCount.textContent = poll.options.length;

    if (poll.joinCode) {
      renderJoinCode(poll.joinCode);
    }
    if (chkShowResults && poll.showResultsToStudents !== undefined) {
      chkShowResults.checked = Boolean(poll.showResultsToStudents);
    }

    // 투표 상태 배지 & 마감 버튼
    if (poll.status === 'open') {
      displayPollStatus.textContent = '진행 중';
      displayPollStatus.style.background = 'rgba(16, 185, 129, 0.4)';
      btnToggleStatus.textContent = '투표 마감';
      btnToggleStatus.className = 'btn btn-secondary btn-mini';
    } else {
      displayPollStatus.textContent = '마감됨';
      displayPollStatus.style.background = 'rgba(239, 68, 68, 0.4)';
      btnToggleStatus.textContent = '투표 재개';
      btnToggleStatus.className = 'btn btn-success btn-mini';
    }

    // 결과 차트 렌더링
    renderResults(poll);

    // 룰렛 데이터 갱신
    updateRouletteData();
  }

  // 투표 결과 목록 렌더링
  function renderResults(poll) {
    resultList.innerHTML = '';

    const sortedOptions = [...poll.options].sort((a, b) => b.votes - a.votes);
    const totalVotes = poll.totalVotes;

    sortedOptions.forEach((opt, index) => {
      const percentage = totalVotes > 0 ? ((opt.votes / totalVotes) * 100).toFixed(1) : 0;

      let rankBadge = '';
      if (index === 0 && opt.votes > 0) rankBadge = '<span class="rank-badge rank-1">🥇</span>';
      else if (index === 1 && opt.votes > 0) rankBadge = '<span class="rank-badge rank-2">🥈</span>';
      else if (index === 2 && opt.votes > 0) rankBadge = '<span class="rank-badge rank-3">🥉</span>';
      else rankBadge = `<span class="rank-badge">${index + 1}</span>`;

      const itemEl = document.createElement('div');
      itemEl.className = 'result-item';
      itemEl.innerHTML = `
        <div class="result-header">
          <div class="result-title">
            ${rankBadge}
            <span style="color: ${opt.color}; font-size: 1.1rem;">●</span>
            <span>${escapeHtml(opt.text)}</span>
            <div class="kiosk-btn-group">
              <button class="btn-mini btn-add-vote" data-id="${opt.id}" title="현장 즉석 투표 +1">+1</button>
              <button class="btn-mini btn-sub-vote" data-id="${opt.id}" title="투표 -1">-1</button>
            </div>
          </div>
          <div class="result-stats-text">
            <span class="pct">${percentage}%</span>
            <span style="color: var(--text-muted); font-size: 0.85rem; font-weight: normal;"> (${opt.votes}표)</span>
          </div>
        </div>
        <div class="bar-track">
          <div class="bar-fill" style="width: ${percentage}%; background-color: ${opt.color};"></div>
        </div>
      `;

      resultList.appendChild(itemEl);
    });

    // 수동 가감 리스너
    resultList.querySelectorAll('.btn-add-vote').forEach(btn => {
      btn.addEventListener('click', (e) => {
        const optionId = e.currentTarget.getAttribute('data-id');
        socket.emit('admin:adjust_vote', { optionId, delta: 1 });
      });
    });

    resultList.querySelectorAll('.btn-sub-vote').forEach(btn => {
      btn.addEventListener('click', (e) => {
        const optionId = e.currentTarget.getAttribute('data-id');
        socket.emit('admin:adjust_vote', { optionId, delta: -1 });
      });
    });
  }

  // 룰렛 데이터 업데이트
  function updateRouletteData() {
    if (!currentPoll || !roulette) return;
    const excludeZero = chkExcludeZero.checked;
    roulette.setSegmentsFromPoll(currentPoll.options, excludeZero);

    const validCount = roulette.segments.length;
    btnSpinRoulette.disabled = validCount === 0 || roulette.isSpinning;
  }

  chkExcludeZero.addEventListener('change', updateRouletteData);

  // 룰렛 돌리기
  btnSpinRoulette.addEventListener('click', () => {
    if (!roulette || roulette.isSpinning) return;
    btnSpinRoulette.disabled = true;

    socket.emit('host:roulette_spin', {});

    roulette.spin().catch((err) => {
      console.error(err);
      btnSpinRoulette.disabled = false;
    });
  });

  // 당첨 모달 표시 및 폭죽
  function showWinnerModal(winner) {
    winnerName.textContent = winner.text;
    const probPct = (winner.probability * 100).toFixed(1);
    winnerDetail.innerHTML = `
      득표수: <strong>${winner.votes}표</strong> | 당첨 확률: <strong>${probPct}%</strong>
    `;
    winnerModal.classList.add('active');

    if (window.launchConfetti) {
      window.launchConfetti(4000);
    }
  }

  btnCloseWinnerModal.addEventListener('click', () => {
    winnerModal.classList.remove('active');
  });

  // 마감/재개
  btnToggleStatus.addEventListener('click', () => {
    if (!currentPoll) return;
    if (currentPoll.status === 'open') {
      if (confirm('투표를 마감하시겠습니까? (마감 후에도 룰렛 추첨은 계속 가능합니다)')) {
        socket.emit('admin:close_poll');
      }
    } else {
      socket.emit('admin:reopen_poll');
    }
  });

  // 초기화
  btnResetVotes.addEventListener('click', () => {
    if (confirm('현재 투표의 모든 득표수를 0으로 초기화하시겠습니까?')) {
      socket.emit('admin:reset_votes');
    }
  });

  // 새 투표 생성 모달
  btnOpenCreateModal.addEventListener('click', () => {
    resetCreateForm();
    createModal.classList.add('active');
  });

  btnCloseCreateModal.addEventListener('click', () => createModal.classList.remove('active'));
  btnCancelCreate.addEventListener('click', () => createModal.classList.remove('active'));

  function resetCreateForm() {
    inputTitle.value = '';
    inputDesc.value = '';
    chkMultiple.checked = false;
    if (chkCreateShowResults) chkCreateShowResults.checked = false;
    optionsContainer.innerHTML = '';

    addOptionInput('1번 후보 / 안건 A');
    addOptionInput('2번 후보 / 안건 B');
    addOptionInput('3번 후보 / 안건 C');
    addOptionInput('4번 후보 / 안건 D');
  }

  function addOptionInput(val = '') {
    const row = document.createElement('div');
    row.className = 'option-input-row';
    row.innerHTML = `
      <input type="text" class="form-input option-val" placeholder="선택지 입력..." value="${val}">
      <button type="button" class="btn btn-secondary btn-mini btn-del-opt">✕</button>
    `;
    row.querySelector('.btn-del-opt').addEventListener('click', () => {
      if (optionsContainer.children.length > 2) {
        row.remove();
      } else {
        alert('최소 2개의 선택지가 필요합니다.');
      }
    });
    optionsContainer.appendChild(row);
  }

  btnAddOption.addEventListener('click', () => addOptionInput());

  btnSubmitCreate.addEventListener('click', () => {
    const title = inputTitle.value.trim();
    if (!title) {
      alert('투표 제목을 입력해주세요.');
      inputTitle.focus();
      return;
    }

    const optInputs = optionsContainer.querySelectorAll('.option-val');
    const options = Array.from(optInputs).map(i => i.value.trim()).filter(v => v.length > 0);

    if (options.length < 2) {
      alert('최소 2개 이상의 선택지를 입력해주세요.');
      return;
    }

    socket.emit('admin:create_poll', {
      title,
      description: inputDesc.value.trim(),
      options,
      allowMultiple: chkMultiple.checked,
      showResultsToStudents: chkCreateShowResults ? chkCreateShowResults.checked : false
    });

    createModal.classList.remove('active');
  });

  function escapeHtml(str) {
    if (!str) return '';
    return str.replace(/[&<>'"]/g,
      tag => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' }[tag] || tag)
    );
  }
});
