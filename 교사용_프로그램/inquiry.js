// Together Inquiry Lab ('함께 탐구실') teacher screen.
// Runs inside the teacher app: essay.js opens it with ThinkGrowInquiryTeacher.mount(root, {activityId})
// and calls unmount() when the teacher leaves the screen. The teacher app is already
// signed in and owns the class picker (global classId), the notice line and the dialogs.
(function () {
  'use strict';

  let root = null;
  let $ = () => null;
  let mountToken = 0;
  let windowKeydownBound = false;

  let classes = [];
  let activities = [];
  let currentActivityId = null;
  let currentSummary = null;
  let availableResources = { quizzes: [], games: [] };
  let pollInterval = null;
  let showAllClasses = false;

  // Messages go through the teacher app's own notice line / error dialog.
  function notice(message, isError = false) {
    if (!message) return;
    if (isError) {
      if (typeof showError === 'function') showError(new Error(message));
      return;
    }
    if (typeof globalThis.notice === 'function') globalThis.notice(message);
  }

  // Confirmation uses the app dialog (app-dialog.js is the first script of the bundle).
  async function ask(text) {
    return Boolean(await window.appConfirm(text));
  }

  function currentClassId() {
    return typeof classId === 'string' ? classId : '';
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

  // Colors that come from the server (group color, slide text color) are used only when they are plain hex values.
  function cssEscape(value) {
    const text = String(value == null ? '' : value);
    return typeof CSS !== 'undefined' && CSS.escape ? CSS.escape(text) : text.replace(/["\\]/g, '\\$&');
  }

  function safeColor(value) {
    return typeof value === 'string' && /^#[0-9a-fA-F]{3,8}$/.test(value) ? value : '';
  }

  // -------------------------------------------------------------
  // Screen template (static markup; every id carries the inq- prefix)
  // -------------------------------------------------------------
  const TEMPLATE = `
    <section id="inq-activitiesSection">
      <div class="inquiry-header-bar">
        <label class="inq-show-all" for="inq-showAllClasses">
          <input id="inq-showAllClasses" type="checkbox">
          <span>모든 학급의 활동 보기</span>
        </label>
        <button id="inq-btnOpenCreateModal" type="button" class="inq-strong">새 탐구 활동 만들기</button>
      </div>

      <div id="inq-activityCardsList" class="grid inq-activity-grid"></div>
      <p id="inq-emptyActivitiesNotice" class="muted inq-empty" hidden>
        아직 개설된 탐구 활동이 없습니다. 위 '새 탐구 활동 만들기' 버튼을 눌러 모둠 협력 학습을 시작하세요.
      </p>
    </section>

    <section id="inq-workspaceSection" hidden>
      <div class="inq-back-row">
        <button id="inq-btnBackToActivities" type="button" class="secondary">활동 목록으로 돌아가기</button>
      </div>

      <div class="card">
        <div class="inquiry-header-bar">
          <div>
            <span id="inq-activeClassBadge" class="chip inq-class-badge"></span>
            <h2 id="inq-activeActivityTitle" class="inq-title"></h2>
            <p id="inq-activeActivityGoal" class="muted inq-flat"></p>
          </div>
          <div class="inq-right">
            <span id="inq-activeStatusBadge" class="badge-status"></span>
            <div class="actions inq-status-actions">
              <button id="inq-btnStatusStart" type="button" class="inq-btn-start">시작</button>
              <button id="inq-btnStatusPause" type="button" class="secondary inq-btn-warn">일시 정지</button>
              <button id="inq-btnStatusFinish" type="button" class="secondary inq-btn-danger">활동 종료</button>
            </div>
          </div>
        </div>

        <div class="inq-stage-row">
          <div class="inq-strong-text">진행 단계</div>
          <div id="inq-stageStepper" class="stage-stepper"></div>
          <div class="actions">
            <button id="inq-btnPrevStage" type="button" class="secondary inq-compact">이전 단계</button>
            <button id="inq-btnNextStage" type="button" class="inq-compact">다음 단계</button>
          </div>
        </div>
      </div>

      <div class="card inq-join-card">
        <div>
          <h3>학생 참여 코드 및 QR 안내</h3>
          <p>학생들은 태블릿이나 스마트폰 카메라로 QR 코드를 스캔하거나, 학생용 프로그램에서 아래 6자리 코드를 입력하여 모둠실에 접속합니다.</p>
          <div class="entry-code-box">
            <div>
              <div class="inq-caption">참여 코드</div>
              <div id="inq-displayEntryCode" class="entry-code-text">------</div>
            </div>
            <button id="inq-btnCopyCode" type="button" class="secondary inq-compact">코드 복사</button>
            <button id="inq-btnCopyLink" type="button" class="secondary inq-compact">학생 링크 복사</button>
          </div>
          <p id="inq-codeExpirationNotice" class="inq-caption inq-flat">
            활동이 '종료'되면 참여 코드는 자동으로 만료되어 더 이상 입장할 수 없습니다.
          </p>
        </div>
        <div class="inq-center">
          <div id="inq-qrCodeContainer" class="inq-qr-box"></div>
          <div class="inq-caption">학생 화면 즉시 연결 QR</div>
        </div>
      </div>

      <div id="inq-missionSummaryCard" class="card" hidden>
        <h3>연계 협력 미션</h3>
        <div id="inq-missionDetailBox" class="inq-panel"></div>
      </div>

      <div class="card">
        <div class="inquiry-header-bar">
          <div>
            <h3 class="inq-flat">모둠 구성 및 역할 배정</h3>
            <p class="muted inq-flat inq-small">기본 역할: 진행자 · 기록자 · 발표자 · 자료 탐색자</p>
          </div>
          <div class="actions">
            <label class="inq-inline-field" for="inq-groupSizeInput">
              모둠당 인원
              <input id="inq-groupSizeInput" type="number" min="2" max="8" value="4" class="inq-number">
            </label>
            <button id="inq-btnAutoAssign" type="button" class="secondary inq-compact">무작위 모둠 자동 배정</button>
            <button id="inq-btnOpenManualAssignModal" type="button" class="secondary inq-compact">수동 모둠 편성</button>
            <button id="inq-btnRotateRoles" type="button" class="secondary inq-compact">모둠별 역할 순환</button>
            <button id="inq-btnOpenHistoryModal" type="button" class="secondary inq-compact">편성 이력·복원</button>
          </div>
        </div>

        <div id="inq-groupRosterPreview" class="inq-roster"></div>
      </div>

      <div id="inq-jigsawControlCard" class="card inq-jigsaw-card" hidden>
        <div class="inquiry-header-bar">
          <div>
            <div class="inq-row">
              <span class="chip inq-chip-green">직소 협동학습</span>
              <h3 class="inq-flat">직소 단계 전환 및 참여·게이트 관리</h3>
            </div>
            <p class="muted inq-flat inq-small">
              모집단(홈 모둠)과 전문가 집단 간의 단계 이동을 제어하고, 각 소주제별 설명 완료 및 게이트 통과 현황을 점검합니다.
            </p>
          </div>
          <div class="inq-right">
            <span class="inq-caption">현재 직소 단계:</span>
            <span id="inq-currentJigsawStageBadge" class="chip inq-chip-blue">모집단 준비</span>
          </div>
        </div>

        <div class="inq-stage-buttons">
          <strong>단계 전환:</strong>
          <button id="inq-btnStageHomePrep" type="button" class="secondary inq-compact">1. 모집단 준비 (home_prep)</button>
          <button id="inq-btnStageExpertInquiry" type="button" class="secondary inq-compact">2. 전문가 탐구 (expert_inquiry)</button>
          <button id="inq-btnStageHomeSharing" type="button" class="secondary inq-compact">3. 모집단 복귀·설명 (home_sharing)</button>
          <button id="inq-btnStageFinalSubmission" type="button" class="secondary inq-compact">4. 최종 종합 제출 (final_submission)</button>
        </div>

        <h4 class="inq-subhead">학생별 소주제 배정 및 설명 완료 확인</h4>
        <div class="table-wrap inq-table-scroll">
          <table class="inq-table">
            <thead>
              <tr>
                <th class="inq-col-num">번호</th>
                <th class="inq-col-name">이름</th>
                <th class="inq-col-group">모둠 (홈)</th>
                <th>담당 소주제</th>
                <th class="inq-col-expert">전문가 모둠</th>
                <th class="inq-col-report">설명 보고</th>
                <th class="inq-col-confirm">교사 승인</th>
                <th class="inq-col-exempt">결석/면제</th>
              </tr>
            </thead>
            <tbody id="inq-jigsawStudentMatrixTbody"></tbody>
          </table>
        </div>

        <div id="inq-jigsawGateInspectSection" class="inq-gate-section">
          <h4>최종 제출 게이트 점검 (모집단별)</h4>
          <p class="muted inq-small">
            모든 소주제의 개인 정리나 설명이 완료되었거나 교사 승인 면제된 모집단만 최종 결론을 제출할 수 있습니다.
          </p>
          <div id="inq-jigsawGateStatusCards" class="inq-gate-grid"></div>
        </div>
      </div>

      <div class="card">
        <div class="inquiry-header-bar">
          <div class="inq-row">
            <span class="pulse-dot"></span>
            <h3 class="inq-flat">실시간 모둠별 활동 현황</h3>
            <span id="inq-lastSyncTime" class="inq-caption"></span>
          </div>
          <button id="inq-btnManualRefresh" type="button" class="secondary inq-compact">지금 새로고침</button>
        </div>

        <div id="inq-liveGroupsGrid" class="group-cards-grid"></div>
      </div>

      <div class="card">
        <h3>성찰 및 개별 출구 티켓 결과 (교사 전용)</h3>
        <p class="muted inq-small">출구 티켓은 개별 학생의 진솔한 배움과 질문을 담고 있으며, 학생 상호 간에는 비밀이 보장됩니다.</p>

        <div class="inq-block">
          <h4 class="inq-subhead">모둠별 협력 성찰</h4>
          <div id="inq-groupReflectionsList"></div>
        </div>

        <div class="inq-block">
          <h4 class="inq-subhead">개인별 출구 티켓 제출 현황</h4>
          <div class="table-wrap">
            <table id="inq-exitTicketsTable">
              <thead>
                <tr>
                  <th class="inq-col-num">번호</th>
                  <th class="inq-col-name">이름</th>
                  <th class="inq-col-name">모둠</th>
                  <th>내가 기여한 부분</th>
                  <th>새롭게 알게 된 점</th>
                  <th>더 알고 싶은 점 (질문)</th>
                  <th class="inq-col-time">제출 시간</th>
                </tr>
              </thead>
              <tbody id="inq-exitTicketsTbody"></tbody>
            </table>
          </div>
        </div>
      </div>
    </section>

    <div id="inq-activityModal" class="modal-overlay" hidden>
      <div class="modal-content" role="dialog" aria-modal="true" aria-labelledby="inq-modalTitle">
        <h3 id="inq-modalTitle">새 탐구 활동 만들기</h3>
        <form id="inq-activityForm">
          <input type="hidden" id="inq-formActivityId">
          <label>대상 학급
            <select id="inq-formClassId" required></select>
          </label>
          <label>활동 제목
            <input id="inq-formTitle" required maxlength="100" placeholder="예: [과학] 물의 증발과 우리 생활 속 활용">
          </label>
          <label>교과
            <select id="inq-formSubject"></select>
          </label>
          <label>협력 탐구 모드
            <select id="inq-formMode">
              <option value="standard">기본 협력 모드 (단일 모둠 탐구)</option>
              <option value="jigsaw">직소 협동학습 모드 (모집단 ↔ 전문가 집단)</option>
            </select>
          </label>
          <div id="inq-jigsawTopicsConfigField" class="inq-jigsaw-field" hidden>
            <h4>직소 소주제(전문가 영역) 목록</h4>
            <p class="muted inq-small">학생들이 전문가 모둠에서 분담하여 깊이 있게 탐구할 소주제들을 줄 단위로 입력하세요. (최소 2개)</p>
            <textarea id="inq-formJigsawTopics" class="inq-textarea-sm" placeholder="예:&#10;1. 물의 증발 조건 (온도, 바람, 습도)&#10;2. 물의 응결 조건과 현상&#10;3. 우리 생활 속 증발의 활용과 사례"></textarea>
          </div>
          <label>학습 목표
            <textarea id="inq-formGoal" required maxlength="500" class="inq-textarea-sm" placeholder="예: 물이 증발하는 조건과 현상을 탐구하고, 일상생활의 모둠 해결 방안을 토의하여 결론을 도출한다."></textarea>
          </label>
          <label>탐구 안내 및 규칙
            <textarea id="inq-formGuide" maxlength="2000" class="inq-textarea-md" placeholder="예: 1. 각자 생각 카드를 1개 이상 작성하세요. 2. 친구의 의견에 질문을 남기세요. 3. 기록자는 모둠 결론을 정리하세요."></textarea>
          </label>
          <div class="inq-two-col">
            <label>예상 소요 시간 (분)
              <input id="inq-formDuration" type="number" min="10" max="180" value="40">
            </label>
            <label>단계 목록 (쉼표 구분)
              <input id="inq-formStages" value="문제 탐색, 모둠 토의, 결론 도출, 공유 및 성찰">
            </label>
          </div>

          <fieldset class="inq-fieldset">
            <legend>연계 협력 미션 (선택 사항)</legend>
            <label>미션 유형
              <select id="inq-formMissionType">
                <option value="none">미션 없음 (자율 모둠 토의)</option>
                <option value="quiz">기존 생각쑥쑥 평가 퀴즈 연계</option>
                <option value="game">학습 게임 연계</option>
                <option value="custom">자율 과제 미션</option>
              </select>
            </label>
            <div id="inq-missionQuizField" hidden>
              <label>연계할 퀴즈 문항
                <select id="inq-formMissionQuiz"></select>
              </label>
            </div>
            <div id="inq-missionGameField" hidden>
              <label>연계할 학습 게임
                <select id="inq-formMissionGame"></select>
              </label>
            </div>
            <label>미션 달성 목표 설명
              <input id="inq-formMissionDesc" placeholder="예: 모둠원 전원이 협력하여 퀴즈 정답 이유를 근거와 함께 기록하기">
            </label>
          </fieldset>

          <div class="actions inq-modal-actions">
            <button id="inq-btnCancelModal" type="button" class="secondary">취소</button>
            <button id="inq-btnSaveActivity" type="submit">활동 저장</button>
          </div>
        </form>
      </div>
    </div>

    <div id="inq-manualAssignModal" class="modal-overlay" hidden>
      <div class="modal-content inq-modal-wide" role="dialog" aria-modal="true" aria-labelledby="inq-manualAssignTitle">
        <h3 id="inq-manualAssignTitle">수동 모둠 편성 및 역할 배정</h3>
        <p class="muted inq-small">
          학생들을 원하는 모둠과 역할로 직접 편성합니다. 기존 작성된 모둠 기록과 성찰은 모둠 번호별로 안전하게 보존됩니다.
        </p>

        <div class="inq-stage-buttons">
          <label class="inq-inline-field" for="inq-manualGroupCount">
            생성할 모둠 수
            <input id="inq-manualGroupCount" type="number" min="1" max="12" value="4" class="inq-number">
          </label>
          <button id="inq-btnApplyGroupCount" type="button" class="secondary inq-compact">모둠 선택지 갱신</button>
          <button id="inq-btnImportSeating" type="button" class="secondary inq-compact" hidden>자리 배치 모둠 가져오기</button>
        </div>
        <p id="inq-manualAssignNotice" class="muted inq-small" role="status"></p>

        <div class="table-wrap inq-table-scroll inq-grow">
          <table class="inq-table">
            <thead>
              <tr>
                <th class="inq-col-num">번호</th>
                <th class="inq-col-group">이름</th>
                <th class="inq-col-expert">배정 모둠</th>
                <th>모둠 내 역할</th>
              </tr>
            </thead>
            <tbody id="inq-manualAssignTbody"></tbody>
          </table>
        </div>

        <div class="actions inq-modal-actions">
          <button id="inq-btnCancelManualAssign" type="button" class="secondary">취소</button>
          <button id="inq-btnSaveManualAssign" type="button">모둠 배정 저장</button>
        </div>
      </div>
    </div>

    <div id="inq-historyModal" class="modal-overlay" hidden>
      <div class="modal-content inq-modal-wide" role="dialog" aria-modal="true" aria-labelledby="inq-historyTitle">
        <h3 id="inq-historyTitle">모둠 편성 이력 및 복원</h3>
        <p class="muted inq-small">
          과거 모둠 편성 스냅샷을 확인하고 원하는 시점의 모둠 구성으로 되돌릴 수 있습니다. 복원 시 현재 상태도 새 이력으로 안전하게 자동 보존됩니다.
        </p>
        <div id="inq-historyListContainer" class="inq-history-list"></div>
        <div class="actions inq-modal-actions">
          <button id="inq-btnCloseHistoryModal" type="button" class="secondary">닫기</button>
        </div>
      </div>
    </div>

    <div id="inq-jigsawExemptionModal" class="modal-overlay" hidden>
      <div class="modal-content inq-modal-narrow" role="dialog" aria-modal="true" aria-labelledby="inq-exemptionTitle">
        <h3 id="inq-exemptionTitle">직소 학습 결석·면제 예외 승인</h3>
        <p class="muted inq-small">
          결석, 전학 등으로 해당 소주제 활동 수행이 어려운 학생을 명시적인 사유와 함께 최종 제출 게이트 검사에서 면제합니다.
        </p>
        <form id="inq-jigsawExemptionForm">
          <input type="hidden" id="inq-exemptionStudentId">
          <p id="inq-exemptionStudentInfo" class="inq-strong-text"></p>
          <label>면제/예외 사유 (필수)
            <textarea id="inq-exemptionReasonInput" required maxlength="500" class="inq-textarea-sm" placeholder="예: 당일 병결로 인한 참여 불가 확인 및 교사 면제 승인"></textarea>
          </label>
          <div class="actions inq-modal-actions">
            <button id="inq-btnCancelExemption" type="button" class="secondary">취소</button>
            <button id="inq-btnSaveExemption" type="submit">면제 승인 저장</button>
          </div>
        </form>
      </div>
    </div>

    <div id="inq-viewerModalOverlay" class="viewer-modal-overlay" hidden>
      <div class="viewer-modal-container" role="dialog" aria-modal="true" aria-labelledby="inq-viewerFileTitle">
        <div class="viewer-header-bar">
          <div class="inq-viewer-title">
            <span id="inq-viewerFileTypeBadge" class="file-badge-pptx">PPTX</span>
            <span id="inq-viewerFileTitle" class="inq-viewer-name">자료 제목</span>
          </div>
          <div class="viewer-controls-group">
            <button id="inq-viewerBtnPrev" type="button" class="viewer-btn" title="이전 (← 키)">이전</button>
            <span id="inq-viewerPageCounter" class="inq-viewer-counter">1 / 1</span>
            <button id="inq-viewerBtnNext" type="button" class="viewer-btn" title="다음 (→ / Space 키)">다음</button>
            <select id="inq-viewerSlideSelect" class="viewer-btn" title="슬라이드 바로 이동" aria-label="슬라이드 바로 이동"></select>

            <div id="inq-viewerZoomControls" class="viewer-controls-group inq-hidden-flex">
              <button id="inq-viewerBtnZoomOut" type="button" class="viewer-btn" title="축소">축소</button>
              <button id="inq-viewerBtnZoomReset" type="button" class="viewer-btn" title="원래 크기">100%</button>
              <button id="inq-viewerBtnZoomIn" type="button" class="viewer-btn" title="확대">확대</button>
            </div>

            <button id="inq-viewerBtnFullscreen" type="button" class="viewer-btn" title="전체 화면 발표 (F 키)">전체 화면</button>
            <a id="inq-viewerBtnNewTab" class="viewer-btn inq-viewer-link" target="_blank" rel="noopener" title="새 창에서 전체화면으로 열기">새 창</a>
            <a id="inq-viewerBtnDownload" class="viewer-btn inq-viewer-link" download title="파일 다운로드">다운로드</a>
            <button id="inq-viewerBtnClose" type="button" class="viewer-btn viewer-btn-close" title="닫기 (Esc 키)">닫기</button>
          </div>
        </div>

        <div id="inq-viewerBodyContainer" class="viewer-body-container">
          <div id="inq-viewerLoadingSpinner" class="inq-viewer-loading" hidden>자료를 불러오는 중입니다...</div>
          <div id="inq-viewerErrorBox" class="inq-viewer-error" hidden>
            <p id="inq-viewerErrorMessage"></p>
            <button id="inq-viewerBtnRetry" type="button" class="viewer-btn">다시 시도</button>
          </div>
          <div id="inq-viewerSlideCanvas" class="slide-stage-canvas inq-hidden-flex">
            <h2 id="inq-viewerSlideTitle" class="slide-stage-title"></h2>
            <div id="inq-viewerSlideContentArea" class="slide-stage-content-area">
              <div id="inq-viewerSlideBullets" class="slide-stage-bullets"></div>
              <div id="inq-viewerSlideMedia" class="slide-stage-media inq-hidden-flex"></div>
            </div>
            <div id="inq-viewerSlideNotesDrawer" class="slide-notes-drawer inq-hidden-flex">
              <strong>발표자 메모:</strong> <span id="inq-viewerSlideNotesText"></span>
            </div>
          </div>
          <iframe id="inq-viewerPdfFrame" class="inq-viewer-frame inq-hidden-block" title="PDF 자료" src="about:blank" sandbox="allow-scripts allow-same-origin"></iframe>
        </div>
      </div>
    </div>
  `;

  // -------------------------------------------------------------
  // Mount / unmount
  // -------------------------------------------------------------
  async function mount(container, options = {}) {
    unmount();
    if (!container) return;
    const token = ++mountToken;
    root = container;
    $ = (id) => (root ? root.querySelector('#inq-' + id) : null);
    currentActivityId = null;
    currentSummary = null;
    activities = [];
    showAllClasses = false;
    root.replaceChildren();
    // Static template only: no user-provided value is part of this string.
    root.innerHTML = TEMPLATE;

    bindEvents();
    try {
      classes = await api('/api/inquiry/classes');
      if (token !== mountToken) return;
      await loadAvailableResources();
      if (token !== mountToken) return;
      populateClassSelect();
      await loadActivities();
      if (token !== mountToken) return;
      const wanted = options && typeof options.activityId === 'string' ? options.activityId : '';
      if (wanted && /^[A-Za-z0-9_-]+$/.test(wanted)) {
        const target = activities.find((a) => a.id === wanted);
        if (target) {
          alignClassWith(target);
          await openWorkspace(wanted);
        } else {
          notice('열려는 탐구 활동을 찾지 못했습니다.', true);
        }
      } else if (options && options.create === 'jigsaw') {
        // Menu entry for jigsaw mode: open the create dialog already in jigsaw mode.
        openModal(null);
        $('formMode').value = 'jigsaw';
        $('jigsawTopicsConfigField').hidden = false;
        $('formTitle')?.focus();
      }
    } catch (err) {
      if (token === mountToken) notice(err.message, true);
    }
  }

  // Opening an activity of another class moves the teacher app's class picker with it (no extra redraw).
  function alignClassWith(activity) {
    if (!activity || !activity.class_id || activity.class_id === currentClassId()) return;
    if (typeof setClassId === 'function') setClassId(activity.class_id, { silent: true });
  }

  function unmount() {
    mountToken += 1;
    stopPolling();
    if (windowKeydownBound) {
      window.removeEventListener('keydown', handleViewerKeydown);
      windowKeydownBound = false;
    }
    if (typeof document !== 'undefined' && document.fullscreenElement && document.exitFullscreen) {
      document.exitFullscreen().catch(() => {});
    }
    currentViewerFile = null;
    currentViewerSlides = [];
    currentActivityId = null;
    currentSummary = null;
    root = null;
    $ = () => null;
  }

  window.ThinkGrowInquiryTeacher = { mount, unmount };

  function bindEvents() {
    // The teacher app owns the class picker; this box only widens the list to every class.
    $('showAllClasses')?.addEventListener('change', (e) => {
      showAllClasses = Boolean(e.target.checked);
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
        copyText(code, `참여 코드 [${code}]가 클립보드에 복사되었습니다.`);
      }
    });

    $('btnCopyLink')?.addEventListener('click', () => {
      const code = $('displayEntryCode')?.textContent;
      if (code && code !== '------') {
        const link = `${window.location.origin}/학생용_프로그램/inquiry.html?code=${code}`;
        copyText(link, '학생 입장용 바로가기 링크가 복사되었습니다.');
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
    $('btnApplyGroupCount')?.addEventListener('click', () => { seatingImport = null; renderManualAssignTable(); });
    $('btnImportSeating')?.addEventListener('click', importSeatingGroups);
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

  function copyText(text, message) {
    const write = typeof navigator !== 'undefined' && navigator.clipboard && navigator.clipboard.writeText;
    if (!write) {
      notice('이 브라우저에서는 자동 복사를 쓸 수 없습니다. 내용을 직접 선택해 복사해 주세요.', true);
      return;
    }
    navigator.clipboard.writeText(text).then(() => notice(message), () => notice('복사하지 못했습니다. 내용을 직접 선택해 복사해 주세요.', true));
  }

  // -------------------------------------------------------------
  // Classes & Resources
  // -------------------------------------------------------------
  // The page itself follows the teacher app's class picker; this select only chooses the class of a new activity.
  function populateClassSelect() {
    const formSel = $('formClassId');
    if (!formSel) return;

    formSel.innerHTML = '';

    classes.forEach((c) => {
      const formOpt = document.createElement('option');
      formOpt.value = c.id;
      formOpt.textContent = `${c.name} (${c.student_count || 0}명)`;
      formSel.appendChild(formOpt);
    });
    if (currentClassId() && classes.some((c) => c.id === currentClassId())) formSel.value = currentClassId();
  }

  const QUESTION_TYPE_LABELS = {
    essay: '서술형', true_false: '진위형', multiple_choice: '선다형', matching: '연결형',
    ordering: '배열형', short_answer: '단답형', fill_in_blank: '빈칸 채우기',
  };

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
          opt.textContent = `[${QUESTION_TYPE_LABELS[q.question_type] || '문항'}] ${q.title}`;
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
      const list = await api('/api/inquiry/activities');
      if (!root) return;
      activities = list;
      renderActivityList();
    } catch (err) {
      notice(err.message, true);
    }
  }

  const STATUS_LABELS = {
    waiting: { text: '대기 중', cls: 'status-waiting' },
    in_progress: { text: '진행 중', cls: 'status-in_progress' },
    paused: { text: '일시 정지', cls: 'status-paused' },
    finished: { text: '종료됨', cls: 'status-finished' },
  };

  function renderActivityList() {
    const listEl = $('activityCardsList');
    const emptyNotice = $('emptyActivitiesNotice');
    if (!listEl || !emptyNotice) return;

    // The teacher app's class picker decides the class; "all classes" is an explicit opt-in.
    const filterClass = showAllClasses ? '' : currentClassId();
    const filtered = filterClass ? activities.filter((a) => a.class_id === filterClass) : activities;

    listEl.innerHTML = '';
    if (filtered.length === 0) {
      emptyNotice.hidden = false;
      return;
    }
    emptyNotice.hidden = true;

    filtered.forEach((act) => {
      const card = document.createElement('div');
      card.className = 'card inq-activity-card';

      const st = STATUS_LABELS[act.status] || { text: act.status, cls: 'status-waiting' };

      card.innerHTML = `
        <div>
          <div class="inq-card-top">
            <span class="chip">${escapeHtml(act.class_name || '학급')}</span>
            <span class="badge-status ${st.cls}">${escapeHtml(st.text)}</span>
          </div>
          <h3 class="inq-title">${escapeHtml(act.title)}</h3>
          <p class="muted inq-goal">${escapeHtml(act.learning_goal || '')}</p>
          <div class="inq-meta">
            <span>${escapeHtml(String(act.expected_duration))}분</span> ·
            <span>${escapeHtml(String(act.group_count || 0))}개 모둠 (${escapeHtml(String(act.member_count || 0))}명)</span> ·
            <span>코드: <strong>${escapeHtml(act.entry_code)}</strong></span>
          </div>
        </div>
        <div class="actions inq-card-actions">
          <button type="button" class="btn-open-workspace" data-id="${escapeHtml(act.id)}">관제실 열기</button>
          <button type="button" class="secondary btn-edit-act" data-id="${escapeHtml(act.id)}"${act.status === 'finished' ? ' disabled title="종료된 활동은 수정할 수 없습니다."' : ''}>수정</button>
          <button type="button" class="secondary btn-clone-act" data-id="${escapeHtml(act.id)}">복사본 만들기</button>
          <button type="button" class="secondary inq-btn-danger btn-delete-act" data-id="${escapeHtml(act.id)}">삭제</button>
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
    if (!currentActivityId || !root) return;
    const requested = currentActivityId;
    try {
      const summary = await api(`/api/inquiry/summary?activity_id=${encodeURIComponent(requested)}`);
      // The teacher may have left the screen or gone back to the list while this request was running.
      if (!root || currentActivityId !== requested) return;
      currentSummary = summary;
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
    if (!currentSummary || !root) return;
    const act = currentSummary.activity;

    // Header info
    $('activeClassBadge').textContent = classes.find((c) => c.id === act.class_id)?.name || '담당 학급';
    $('activeActivityTitle').textContent = act.title;
    $('activeActivityGoal').textContent = act.learning_goal;

    // Status Badge & Controls
    const st = { ...(STATUS_LABELS[act.status] || { text: act.status, cls: 'status-waiting' }) };
    if (act.status === 'finished') st.text = '활동 종료';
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
      let html = `<div class="inq-strong-text">[${m.type === 'quiz' ? '퀴즈 연계' : m.type === 'game' ? '학습 게임 연계' : '자율 미션'}] ${escapeHtml(m.title || m.fallback_title || '')}</div>`;
      if (!m.available) {
        html += `<div class="inq-danger-text inq-small">${escapeHtml(m.message || '')} (우아한 기능 보존 모드)</div>`;
      }
      if (m.description) {
        html += `<div class="muted">${escapeHtml(m.description)}</div>`;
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
      rosterBox.innerHTML = '<p class="muted inq-flat">아직 모둠이 배정되지 않았습니다. 위 [무작위 모둠 자동 배정] 버튼을 눌러 모둠을 생성해 주세요.</p>';
    } else {
      groups.forEach((g) => {
        const wrap = document.createElement('div');
        wrap.className = 'inq-roster-row';
        wrap.innerHTML = `
          <strong>${escapeHtml(g.name)}:</strong>
          ${(g.members || [])
            .map(
              (m) => `
            <span class="group-member-tag">
              ${m.number ? `(${escapeHtml(String(m.number))}번)` : ''} ${escapeHtml(m.display_name)}
              <span class="role-badge role-${escapeHtml(String(m.role || '').replace(/\s+/g, '_'))}">${escapeHtml(m.role)}</span>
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
      if (safeColor(g.color)) gCard.style.borderTopColor = safeColor(g.color);

      const ns = g.notes_summary || {};
      const memberList = (g.members || [])
        .map(
          (m) => `
        <span class="group-member-tag">
          ${escapeHtml(m.display_name)}
          <span class="role-badge role-${escapeHtml(String(m.role || '').replace(/\s+/g, '_'))}">${escapeHtml(m.role)}</span>
        </span>`
        )
        .join('');

      let missionStatusBadge = '<span class="inq-pill inq-pill-neutral">진행 중</span>';
      if (ns.mission_status === 'submitted') {
        missionStatusBadge = '<span class="inq-pill inq-pill-warn">모둠 제출됨 (확인/채점 대기)</span>';
      } else if (ns.mission_status === 'done' || ns.mission_status === 'completed') {
        missionStatusBadge = '<span class="inq-pill inq-pill-ok">확인/평가 완료</span>';
      } else if (ns.mission_status === 'challenge') {
        missionStatusBadge = '<span class="inq-pill inq-pill-info">심화 달성</span>';
      }

      const files = g.files || [];
      let filesListHtml = '';
      if (files.length === 0) {
        filesListHtml = '<div class="muted inq-small">제출된 모둠 자료 없음</div>';
      } else {
        filesListHtml = `
          <div class="inq-file-list">
            ${files.map((f) => {
              const isPdf = f.file_type === 'pdf';
              const sizeStr = f.file_size < 1024 * 1024
                ? `${Math.round(f.file_size / 1024)} KB`
                : `${(f.file_size / (1024 * 1024)).toFixed(1)} MB`;
              const badgeClass = isPdf ? 'file-badge-pdf' : 'file-badge-pptx';
              return `
                <div class="inq-file-row">
                  <div class="inq-file-info">
                    <span class="${badgeClass}">${isPdf ? 'PDF' : 'PPTX'}</span>
                    <span class="inq-file-name" title="${escapeHtml(f.file_name)}">${escapeHtml(f.file_name)}</span>
                    <span class="muted inq-small">(${sizeStr})</span>
                  </div>
                  <div class="inq-file-actions">
                    <button type="button" class="btn-teacher-present-file inq-mini" data-file-id="${escapeHtml(f.id)}">발표</button>
                    <a href="/api/inquiry/file-download?file_id=${encodeURIComponent(f.id)}&download=1" download class="secondary inq-mini inq-link-button">다운로드</a>
                    <button type="button" class="secondary inq-mini inq-btn-danger btn-teacher-delete-file" data-file-id="${escapeHtml(f.id)}">파일 삭제</button>
                  </div>
                </div>
              `;
            }).join('')}
          </div>
        `;
      }

      gCard.innerHTML = `
        <div class="inq-card-top">
          <h4 class="inq-group-name">${escapeHtml(g.name)}</h4>
          <span class="muted inq-small">${g.members?.length || 0}명</span>
        </div>
        <div>${memberList}</div>
        <div class="inq-panel inq-panel-stack">
          <div><strong>아이디어 카드:</strong> ${escapeHtml(String(ns.cards_count || 0))}개 작성됨</div>
          <div><strong>도출된 결론:</strong> ${ns.conclusion_preview ? escapeHtml(ns.conclusion_preview) : '<span class="muted">작성 중...</span>'}</div>
          <div><strong>협력 미션:</strong> ${missionStatusBadge} ${ns.mission_score != null ? `<strong class="inq-ok-text">(평가 점수: ${escapeHtml(String(ns.mission_score))}점)</strong>` : ''}</div>
          ${ns.consensus_answer ? `<div class="inq-note-box"><strong>모둠 합의 답안:</strong> ${escapeHtml(ns.consensus_answer)}</div>` : ''}
          ${ns.mission_strategy ? `<div class="inq-note-box"><strong>수행 기록/전략:</strong> ${escapeHtml(ns.mission_strategy)}</div>` : ''}
          ${ns.self_reported_score != null ? `<div class="inq-info-text">모둠 보고 기록: <strong>${escapeHtml(String(ns.self_reported_score))}점</strong></div>` : ''}
          <div class="inq-score-row">
            <label class="inq-flat" for="inq-score-${escapeHtml(g.id)}">미션 평가</label>
            <input id="inq-score-${escapeHtml(g.id)}" type="number" class="teacher-mission-score-input inq-score-input" data-group-id="${escapeHtml(g.id)}" min="0" max="100" value="${ns.mission_score != null ? escapeHtml(String(ns.mission_score)) : ''}" placeholder="점수">
            <button type="button" class="secondary btn-save-mission-score inq-mini" data-group-id="${escapeHtml(g.id)}">평가 저장</button>
          </div>
          <div><strong>모둠 성찰:</strong> ${g.reflection_completed ? '작성 완료' : '대기 중'}</div>
        </div>
        <div class="inq-file-panel">
          <strong class="inq-file-count">제출된 발표·자료 (${files.length} / 5개)</strong>
          ${filesListHtml}
        </div>
        <div>
          <label class="inq-note-label" for="inq-note-${escapeHtml(g.id)}">교사 관찰 기록</label>
          <textarea id="inq-note-${escapeHtml(g.id)}" class="teacher-note-input inq-note-input" data-group-id="${escapeHtml(g.id)}" placeholder="이 모둠의 참여 태도, 협력 상태를 기록하세요...">${escapeHtml(g.teacher_note || '')}</textarea>
          <div class="inq-right">
            <button type="button" class="secondary btn-save-note inq-mini" data-group-id="${escapeHtml(g.id)}">관찰 기록 저장</button>
          </div>
        </div>
      `;

      gCard.querySelector('.btn-save-note')?.addEventListener('click', async (e) => {
        const btn = e.target;
        const gId = btn.getAttribute('data-group-id');
        const textarea = gCard.querySelector(`.teacher-note-input[data-group-id="${cssEscape(gId)}"]`);
        await saveTeacherNote(gId, textarea.value);
      });

      gCard.querySelector('.btn-save-mission-score')?.addEventListener('click', async (e) => {
        const btn = e.target;
        const gId = btn.getAttribute('data-group-id');
        const inputEl = gCard.querySelector(`.teacher-mission-score-input[data-group-id="${cssEscape(gId)}"]`);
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
          if (await ask(`'${file.file_name}' 파일을 삭제하시겠습니까?`)) {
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
      refItem.className = 'inq-reflection';
      if (safeColor(g.color)) refItem.style.borderLeftColor = safeColor(g.color);

      const ref = g.reflection;
      if (ref && ref.completed) {
        refItem.innerHTML = `
          <div class="inq-card-top">
            <div class="inq-strong-text">${escapeHtml(g.name)} 협력 성찰</div>
            <span class="muted inq-small">${ref.updated_at ? escapeHtml(ref.updated_at.slice(11, 19)) : ''}</span>
          </div>
          <div class="inq-reflection-grid">
            <div class="inq-note-box">
              <div class="inq-reflect-title inq-ok-text">모둠 협력 칭찬</div>
              <div class="inq-pre">${escapeHtml(ref.collaboration_praise || '-')}</div>
            </div>
            <div class="inq-note-box">
              <div class="inq-reflect-title inq-info-text">활용한 탐구 근거</div>
              <div class="inq-pre">${escapeHtml(ref.evidence_used || '-')}</div>
            </div>
            <div class="inq-note-box">
              <div class="inq-reflect-title inq-warn-text">다음 탐구 개선점</div>
              <div class="inq-pre">${escapeHtml(ref.next_improvements || '-')}</div>
            </div>
          </div>
        `;
      } else {
        refItem.innerHTML = `
          <div class="inq-strong-text">${escapeHtml(g.name)} 성찰</div>
          <div class="muted inq-small">아직 모둠 성찰이 작성되지 않았습니다.</div>
        `;
      }
      refList.appendChild(refItem);
    });

    // Exit Tickets Table
    const tbody = $('exitTicketsTbody');
    tbody.innerHTML = '';
    const tickets = currentSummary.exit_tickets || [];
    if (tickets.length === 0) {
      tbody.innerHTML = '<tr><td colspan="7" class="muted inq-empty-cell">아직 제출된 개인별 출구 티켓이 없습니다.</td></tr>';
    } else {
      tickets.forEach((t) => {
        const tr = document.createElement('tr');
        tr.innerHTML = `
          <td>${escapeHtml(String(t.student_number || '-'))}</td>
          <td><strong>${escapeHtml(t.student_name)}</strong></td>
          <td><span class="chip">${escapeHtml(t.group_name)}</span></td>
          <td class="inq-pre">${escapeHtml(t.my_contribution || '')}</td>
          <td class="inq-pre">${escapeHtml(t.learned_new || '')}</td>
          <td class="inq-pre">${escapeHtml(t.remaining_questions || '-')}</td>
          <td class="muted inq-small">${escapeHtml(t.submitted_at?.slice(11, 19) || '-')}</td>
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
    // The QR library sizes its symbol by character count, so the address is percent-encoded to plain ASCII.
    const url = encodeURI(`${window.location.origin}/학생용_프로그램/inquiry.html?code=${entryCode}`);
    container.innerHTML = '';
    try {
      if (window.QRCode) {
        // .inq-qr-box keeps a light background in every theme so the code stays scannable.
        const boxStyle = getComputedStyle(container);
        new QRCode(container, {
          text: url,
          width: 156,
          height: 156,
          colorDark: boxStyle.color,
          colorLight: boxStyle.backgroundColor,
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
      notice(`활동 상태가 '${(STATUS_LABELS[status] || { text: '알 수 없음' }).text}'(으)로 변경되었습니다.`);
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
      if (!(await ask(`직소 협동학습 모둠을 자동 배정하시겠습니까?\n모집단 ${numHome}개와 소주제별 전문가 집단이 동시에 생성·배정됩니다.`))) return;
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

    if (!(await ask(`학급 학생들을 모둠당 약 ${size}명씩 무작위로 재배정하시겠습니까? 현재 모둠 구성은 이력 스냅샷으로 안전하게 보존되며 언제든 복원할 수 있습니다.`))) return;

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
  // 자리 배치에서 가져온 모둠 이름과 학생별 모둠·역할. 창을 열 때와 '모둠 선택지 갱신'을 누를 때 비운다.
  let seatingImport = null;
  const MANUAL_ROLES = ['진행자', '기록자', '발표자', '자료 탐색자', '시간 관리자'];

  function setManualNotice(text) {
    const line = $('manualAssignNotice');
    if (line) line.textContent = text || '';
  }

  function seatingImportAvailable() {
    return typeof isCloudMode === 'function' && isCloudMode() === true && currentSummary?.activity?.mode !== 'jigsaw';
  }

  // 자리 배치의 모둠(학생이 한 명 이상인 것만)을 표에 맞는 모양으로 바꾼다. 쓸 모둠이 없으면 null.
  function buildSeatingImport(seatGroups, students) {
    const inClass = new Set(students.map((st) => st.id));
    const seen = new Set();
    const used = [];
    (Array.isArray(seatGroups) ? seatGroups : []).forEach((group) => {
      const ids = (Array.isArray(group?.student_ids) ? group.student_ids : []).filter((id) => inClass.has(id) && !seen.has(id));
      ids.forEach((id) => seen.add(id));
      if (ids.length && used.length < 12) used.push({ name: String(group.name || '').trim().slice(0, 40), ids });
    });
    if (!used.length) return null;
    const members = used.map((group) => group.ids.slice());
    let extra = 0;
    students.forEach((st) => {
      if (seen.has(st.id)) return;
      let target = 0;
      members.forEach((list, idx) => { if (list.length < members[target].length) target = idx; });
      members[target].push(st.id);
      extra += 1;
    });
    const groupOf = new Map();
    const roleOf = new Map();
    members.forEach((list, idx) => list.forEach((id, pos) => {
      groupOf.set(id, idx);
      roleOf.set(id, MANUAL_ROLES[pos % MANUAL_ROLES.length]);
    }));
    return { names: used.map((group, idx) => group.name || `${idx + 1}모둠`), groupOf, roleOf, extra };
  }

  async function importSeatingGroups() {
    if (!seatingImportAvailable()) return;
    const act = currentSummary.activity;
    const activityAtStart = currentActivityId;
    let state;
    try {
      state = await api(`/api/essay/seating-state?class_id=${encodeURIComponent(act.class_id)}`);
    } catch (_) {
      setManualNotice('자리 배치 모둠을 불러오지 못했습니다.');
      return;
    }
    if (activityAtStart !== currentActivityId) return;
    const built = buildSeatingImport(state?.groups, manualClassStudents);
    if (!built) {
      setManualNotice('자리 배치에 모둠이 없습니다. 우리 반 → 자리 배치에서 모둠을 먼저 만들어 주세요.');
      return;
    }
    seatingImport = built;
    const countInput = $('manualGroupCount');
    if (countInput) countInput.value = built.names.length;
    renderManualAssignTable();
    setManualNotice(`자리 배치 모둠 ${built.names.length}개를 가져왔습니다. 저장하기 전에 확인해 주세요.`
      + (built.extra ? ` (자리 배치 모둠에 없던 학생 ${built.extra}명은 인원이 적은 모둠에 넣었습니다.)` : ''));
  }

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

    seatingImport = null;
    setManualNotice('');
    const importButton = $('btnImportSeating');
    if (importButton) importButton.hidden = !seatingImportAvailable();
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
      const imported = seatingImport && seatingImport.groupOf.has(st.id) ? seatingImport : null;
      const defaultGroupIdx = imported ? imported.groupOf.get(st.id) : existing ? existing.group_index : (idx % groupCount);
      const defaultRole = imported ? imported.roleOf.get(st.id) : existing ? existing.role : standardRoles[idx % standardRoles.length];

      const tr = document.createElement('tr');
      tr.setAttribute('data-student-id', st.id);

      let groupOptions = '';
      for (let i = 0; i < groupCount; i++) {
        const selected = (defaultGroupIdx === i) ? 'selected' : '';
        groupOptions += `<option value="${i}" ${selected}>${escapeHtml(seatingImport?.names[i] || `${i + 1}모둠`)}</option>`;
      }

      let roleOptions = '';
      standardRoles.forEach((r) => {
        const selected = (defaultRole === r) ? 'selected' : '';
        roleOptions += `<option value="${escapeHtml(r)}" ${selected}>${escapeHtml(r)}</option>`;
      });

      tr.innerHTML = `
        <td class="inq-center">${escapeHtml(String(st.number || idx + 1))}</td>
        <td><strong>${escapeHtml(st.display_name || st.name || '')}</strong></td>
        <td>
          <select class="manual-group-select inq-select-sm" aria-label="${escapeHtml(st.display_name || st.name || '')} 배정 모둠">
            ${groupOptions}
          </select>
        </td>
        <td>
          <select class="manual-role-select inq-select-sm" aria-label="${escapeHtml(st.display_name || st.name || '')} 역할">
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
    const groupsPayload = [];
    for (let i = 0; i < groupCount; i++) {
      groupsPayload.push({
        name: seatingImport?.names[i] || `${i + 1}모둠`,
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
    container.innerHTML = '<div class="muted inq-empty-cell">이력 스냅샷을 불러오는 중...</div>';
    $('historyModal').hidden = false;

    try {
      const historyList = await api(`/api/inquiry/groups-history?activity_id=${encodeURIComponent(currentActivityId)}`);
      renderHistoryList(historyList);
    } catch (err) {
      container.innerHTML = `<div class="inq-danger-text inq-empty-cell">이력을 불러오지 못했습니다: ${escapeHtml(err.message)}</div>`;
    }
  }

  function renderHistoryList(historyList) {
    const container = $('historyListContainer');
    if (!container) return;
    container.innerHTML = '';

    if (!Array.isArray(historyList) || historyList.length === 0) {
      container.innerHTML = '<div class="muted inq-empty-cell">기록된 편성 이력 스냅샷이 없습니다.</div>';
      return;
    }

    const typeLabels = {
      auto_assign: '무작위 배정 전 스냅샷',
      manual_assign: '수동 배정 전 스냅샷',
      restore: '복원 전 스냅샷',
    };

    historyList.forEach((item) => {
      const card = document.createElement('div');
      card.className = 'inq-history-item';

      const typeLabel = typeLabels[item.snapshot_type] || '편성 이력';
      const timeStr = item.created_at ? new Date(item.created_at).toLocaleString() : '-';

      const groups = item.snapshot?.groups || [];
      const groupSummary = groups.map((g) => {
        const memNames = (g.members || []).map((m) => m.display_name || m.name || m.student_id).join(', ');
        return `<strong>${escapeHtml(g.name)}:</strong> ${escapeHtml(memNames || '(없음)')}`;
      }).join(' · ');

      card.innerHTML = `
        <div class="inq-card-top">
          <div>
            <span class="chip">${escapeHtml(typeLabel)}</span>
            <span class="muted inq-small">${escapeHtml(timeStr)}</span>
          </div>
          <button type="button" class="btn-restore-snapshot inq-mini" data-id="${escapeHtml(item.id)}">이 구성으로 복원</button>
        </div>
        <div class="inq-small">
          ${groupSummary || '<span class="muted">(모둠원 정보 없음)</span>'}
        </div>
      `;

      card.querySelector('.btn-restore-snapshot')?.addEventListener('click', () => handleRestoreSnapshot(item.id));
      container.appendChild(card);
    });
  }

  async function handleRestoreSnapshot(historyId) {
    if (!currentActivityId || !historyId) return;
    if (!(await ask('선택한 이전 시점의 모둠 구성으로 복원하시겠습니까? 현재 모둠 상태도 새 이력으로 자동 보존됩니다.'))) return;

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
  // Subject options come from essay.js SUBJECT_OPTIONS (loaded before this file in the teacher bundle).
  function fillSubjectOptions() {
    const select = $('formSubject');
    if (!select || select.options.length) return;
    SUBJECT_OPTIONS.forEach((name) => select.append(new Option(name, name)));
  }

  function openModal(act = null) {
    const modal = $('activityModal');
    const titleEl = $('modalTitle');
    modal.hidden = false;
    fillSubjectOptions();

    if (act) {
      titleEl.textContent = '탐구 활동 수정하기';
      $('formActivityId').value = act.id;
      $('formClassId').value = act.class_id;
      $('formClassId').disabled = true;
      $('formTitle').value = act.title;
      $('formSubject').value = SUBJECT_OPTIONS.includes(act.subject) ? act.subject : '과학';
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
      const preferred = classes.find((c) => c.id === currentClassId()) || classes[0];
      if (preferred) $('formClassId').value = preferred.id;
      $('formTitle').value = '';
      $('formSubject').value = '과학';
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
      subject: $('formSubject').value,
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
    if (!(await ask('정말로 이 활동을 삭제하시겠습니까? 관련된 모둠 기록과 성찰, 출구 티켓이 모두 삭제됩니다.'))) return;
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

    if (!windowKeydownBound) {
      window.addEventListener('keydown', handleViewerKeydown);
      windowKeydownBound = true;
    }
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
            if (safeColor(r.color)) style += `color:${safeColor(r.color)};`;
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
      bulletsContainer.innerHTML = '<div class="muted inq-slide-empty">(슬라이드 본문 텍스트가 없습니다)</div>';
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
      $('viewerBtnFullscreen').textContent = '창 모드';
      if (overlay.requestFullscreen && !document.fullscreenElement) {
        overlay.requestFullscreen().catch(() => {});
      }
    } else {
      overlay.classList.remove('is-fullscreen');
      $('viewerBtnFullscreen').textContent = '전체 화면';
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
      notice('면제/예외 사유를 입력해 주세요.', true);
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
    if (!card || !root) return;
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
        btn.classList.toggle('inq-stage-on', k === stage);
        btn.classList.toggle('secondary', k !== stage);
        if (k === stage) btn.setAttribute('aria-current', 'step');
        else btn.removeAttribute('aria-current');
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
        tbody.innerHTML = '<tr><td colspan="8" class="muted inq-empty-cell">모둠 배정 후 학생별 소주제 현황이 표시됩니다.</td></tr>';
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
            <td>${escapeHtml(String(m.number || m.student_number || '-'))}</td>
            <td><strong>${escapeHtml(m.display_name || m.student_name || sId)}</strong></td>
            <td><span class="chip">${escapeHtml(homeG?.name || m.home_group_id || '-')}</span></td>
            <td><strong>${escapeHtml(topic?.title || m.topic_id || '-')}</strong></td>
            <td><span class="chip inq-chip-green">${escapeHtml(expertG?.name || m.expert_group_id || '-')}</span></td>
            <td>
              ${explanationReported ? '<span class="inq-ok-text">보고됨</span>' : '<span class="muted">대기</span>'}
            </td>
            <td>
              <button type="button" class="btn-confirm-toggle secondary inq-mini${teacherConfirmed ? ' inq-toggle-on' : ''}" aria-pressed="${teacherConfirmed ? 'true' : 'false'}">
                ${teacherConfirmed ? '승인 완료' : '미확인'}
              </button>
            </td>
            <td>
              <button type="button" class="btn-exemption-toggle secondary inq-mini${isExempt ? ' inq-btn-danger' : ''}">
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
          const gate = await api(`/api/inquiry/jigsaw-gate?activity_id=${encodeURIComponent(currentActivityId)}&group_id=${encodeURIComponent(hg.id)}`);
          if (!root) return;
          const cardEl = document.createElement('div');
          cardEl.className = 'inq-gate-card ' + (gate.can_submit ? 'inq-gate-ok' : 'inq-gate-need');
          cardEl.innerHTML = `
            <div class="inq-card-top">
              <strong>${escapeHtml(hg.name)}</strong>
              <span class="chip ${gate.can_submit ? 'inq-chip-green' : 'inq-chip-red'}">
                ${gate.can_submit ? '통과 가능' : '보완 필요'}
              </span>
            </div>
            <div class="muted inq-small">${escapeHtml(gate.message || '')}</div>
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
      .replace(/'/g, '&#39;');
  }

})();
