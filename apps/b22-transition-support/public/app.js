/**
 * B22 Transition Support App Client Logic
 *
 * Implements:
 * - Environment detection via /api/config:
 *   * If mock auth is disabled (production default), hides mock switcher and displays SSO waiting notice.
 *   * If mock auth is enabled (development only), displays mock switcher and synthetic data banner.
 * - Local mock authentication & session management (in-memory bearer token, no URL tokens)
 * - Student view: checklists, period guides, question board, reflection log
 * - Staff view: group management, unranked student progress, help request queue
 * - Liaison view: school guide authoring & publication verification
 */

const app = {
  config: null,
  currentUser: null,
  authToken: null,
  currentStudentData: null,
  currentStaffGroups: [],
  selectedGroupId: null,

  async init() {
    this.bindEvents();
    try {
      this.config = await this.apiRequest('/api/config');
      await this.applyEnvironmentConfig(this.config);
    } catch (err) {
      console.warn('Could not fetch app configuration:', err.message);
      this.showError('시스템 설정을 불러오지 못했습니다.', err.message);
      this.showLoading(false);
    }
  },

  async applyEnvironmentConfig(config) {
    const authBar = document.getElementById('authBar');
    const unconfiguredBanner = document.getElementById('unconfiguredBanner');
    const devMockNoticeBanner = document.getElementById('devMockNoticeBanner');
    const envBadge = document.getElementById('envBadge');

    if (config?.auth_mode === 'thinkgrow_oidc' && config.storage_configured) {
      if (authBar) authBar.style.display = 'none';
      if (devMockNoticeBanner) devMockNoticeBanner.style.display = 'none';
      if (envBadge) envBadge.style.display = 'none';
      if (unconfiguredBanner) unconfiguredBanner.style.display = 'none';
      const controls = document.getElementById('ssoControls');
      const login = document.getElementById('ssoLoginLink');
      const logout = document.getElementById('ssoLogoutButton');
      if (controls) controls.hidden = false;
      try {
        const result = await this.apiRequest('/api/auth/me');
        this.currentUser = result.user;
        if (login) login.hidden = true;
        if (logout) logout.hidden = false;
        const badge = document.getElementById('ssoUserBadge');
        if (badge) {
          badge.textContent = `${result.user.name} · ${result.user.role === 'student' ? '학생' : '교직원'}`;
          badge.hidden = false;
        }
        await this.refreshCurrentView();
      } catch {
        this.currentUser = null;
        if (login) login.hidden = false;
        if (logout) logout.hidden = true;
        const badge = document.getElementById('ssoUserBadge');
        if (badge) badge.hidden = true;
        this.showLoading(false);
      }
      return;
    }

    if (!config || !config.mock_auth_enabled) {
      // Production or mock auth disabled:
      // Hide mock user switcher and synthetic users, show waiting notice
      if (authBar) authBar.style.display = 'none';
      if (devMockNoticeBanner) devMockNoticeBanner.style.display = 'none';
      if (envBadge) envBadge.style.display = 'none';
      if (unconfiguredBanner) unconfiguredBanner.style.display = 'block';

      this.showLoading(false);
      return;
    }

    // Development mode with mock auth explicitly enabled
    if (unconfiguredBanner) unconfiguredBanner.style.display = 'none';
    if (authBar) authBar.style.display = 'flex';
    if (devMockNoticeBanner) devMockNoticeBanner.style.display = 'block';
    if (envBadge) {
      envBadge.style.display = 'inline-block';
      envBadge.textContent = '개발 모드 [합성 데이터]';
    }

    this.loadSyntheticUsers();
  },

  bindEvents() {
    const logoutButton = document.getElementById('ssoLogoutButton');
    if (logoutButton) logoutButton.addEventListener('click', async () => {
      logoutButton.disabled = true;
      try { await this.apiRequest('/api/auth/logout', 'POST', {}); } catch { /* clear local identity even if the cookie expired */ }
      this.currentUser = null;
      this.currentStudentData = null;
      this.currentStaffGroups = [];
      document.getElementById('ssoUserBadge').hidden = true;
      document.getElementById('ssoLoginLink').hidden = false;
      logoutButton.hidden = true;
      logoutButton.disabled = false;
      document.getElementById('studentView').style.display = 'none';
      document.getElementById('staffView').style.display = 'none';
      document.getElementById('liaisonView').style.display = 'none';
      this.showLoading(false);
    });
    // User Switcher
    const mockUserSelect = document.getElementById('mockUserSelect');
    if (mockUserSelect) {
      mockUserSelect.addEventListener('change', (e) => this.switchUser(e.target.value));
    }

    // Student: Help Request Form
    const helpForm = document.getElementById('helpRequestForm');
    if (helpForm) {
      helpForm.addEventListener('submit', (e) => this.handleStudentHelpSubmit(e));
    }

    // Student: Reflection Form
    const reflectionForm = document.getElementById('reflectionForm');
    if (reflectionForm) {
      reflectionForm.addEventListener('submit', (e) => this.handleStudentReflectionSubmit(e));
    }

    // Staff: Group Switcher
    const staffGroupSelect = document.getElementById('staffGroupSelect');
    if (staffGroupSelect) {
      staffGroupSelect.addEventListener('change', (e) => {
        this.selectedGroupId = e.target.value;
        this.loadStaffGroupData(this.selectedGroupId);
      });
    }

    // Staff: Assignment Status Update
    const btnUpdateAssignment = document.getElementById('btnUpdateGroupAssignment');
    if (btnUpdateAssignment) {
      btnUpdateAssignment.addEventListener('click', () => this.handleStaffAssignmentUpdate());
    }

    // Liaison: Draft & Publish
    const btnSaveDraft = document.getElementById('btnSaveGuideDraft');
    if (btnSaveDraft) {
      btnSaveDraft.addEventListener('click', () => this.handleLiaisonGuideSave(false));
    }
    const liaisonForm = document.getElementById('liaisonGuideForm');
    if (liaisonForm) {
      liaisonForm.addEventListener('submit', (e) => {
        e.preventDefault();
        this.handleLiaisonGuideSave(true);
      });
    }
  },

  async apiRequest(endpoint, method = 'GET', body = null) {
    const headers = {
      'Content-Type': 'application/json',
    };
    if (this.authToken) {
      headers['Authorization'] = `Bearer ${this.authToken}`;
    }

    const config = { method, headers, credentials: 'same-origin' };
    if (body) {
      config.body = JSON.stringify(body);
    }

    const response = await fetch(endpoint, config);
    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.message || `요청 실패 (${response.status})`);
    }

    return data;
  },

  // =========================================================================
  // Auth & User Switching
  // =========================================================================

  async loadSyntheticUsers() {
    try {
      const data = await this.apiRequest('/api/auth/synthetic-users');
      const select = document.getElementById('mockUserSelect');
      select.innerHTML = '';

      data.users.forEach(u => {
        const opt = document.createElement('option');
        opt.value = u.id;
        const roleDesc = u.role === 'student' ? '학생' : (u.role === 'school_liaison' ? '학교 전환담당' : '교직원');
        opt.textContent = `${u.name} [${roleDesc}] (${u.school_id || '기본'})`;
        select.appendChild(opt);
      });

      // Default select the first student (김민준, 초6)
      if (data.users.length > 0) {
        select.value = data.users[0].id;
        await this.switchUser(select.value);
      }
    } catch (err) {
      this.showError('모의 사용자 목록을 불러오지 못했습니다.', err.message);
    }
  },

  async switchUser(userId) {
    if (!userId) return;
    this.showLoading(true);
    try {
      const res = await this.apiRequest('/api/auth/mock-login', 'POST', { user_id: userId });
      this.authToken = res.token;
      this.currentUser = res.user;

      this.updateUserBadge(res.user);
      await this.refreshCurrentView();
    } catch (err) {
      this.showError('사용자 전환 실패', err.message);
    } finally {
      this.showLoading(false);
    }
  },

  updateUserBadge(user) {
    const badge = document.getElementById('currentUserBadge');
    const nameText = document.getElementById('userNameText');
    const roleChip = document.getElementById('userRoleChip');

    if (badge && nameText && roleChip) {
      badge.style.display = 'flex';
      nameText.textContent = user.name;
      const roleMap = {
        student: '학생',
        staff: '교직원',
        school_liaison: '학교 전환담당자',
      };
      roleChip.textContent = roleMap[user.role] || user.role;
    }
  },

  async refreshCurrentView() {
    if (!this.currentUser) return;

    // Hide all views first
    document.getElementById('studentView').style.display = 'none';
    document.getElementById('staffView').style.display = 'none';
    document.getElementById('liaisonView').style.display = 'none';
    document.getElementById('errorState').style.display = 'none';

    if (this.currentUser.role === 'student') {
      await this.renderStudentView();
    } else if (this.currentUser.role === 'staff') {
      await this.renderStaffView();
    } else if (this.currentUser.role === 'school_liaison') {
      await this.renderLiaisonView();
    }
  },

  // =========================================================================
  // Student View
  // =========================================================================

  async renderStudentView() {
    const view = document.getElementById('studentView');
    view.style.display = 'block';

    const data = await this.apiRequest('/api/student/dashboard');
    this.currentStudentData = data;

    if (!data.has_group) {
      document.getElementById('studentGroupTitle').textContent = '배정된 전환 지원 그룹 없음';
      document.getElementById('studentStatusDesc').textContent = data.message;
      return;
    }

    // 1. Group info & Period Badge
    const periodMap = {
      ELEM_6_TERM_2: '초등학교 6학년 2학기 (중학교 준비)',
      MID_1_TERM_1: '중학교 1학년 1학기 (입학 후 적응)',
    };
    document.getElementById('studentPeriodBadge').textContent = periodMap[data.group.period] || data.group.period;
    document.getElementById('studentGroupTitle').textContent = data.group.title;

    const statusPill = document.getElementById('assignmentStatusPill');
    if (data.group.assignment_status === 'PRE_ASSIGNMENT') {
      statusPill.textContent = '학교 배정 전 (공통 안내)';
      statusPill.className = 'status-pill pre';
      document.getElementById('studentStatusDesc').textContent =
        '현재는 중학교 배정 전 단계입니다. 특정 학교를 단정하지 않는 공통 생활 길잡이와 자기 주도 준비 활동을 진행합니다.';
    } else {
      statusPill.textContent = '학교 배정 완료';
      statusPill.className = 'status-pill post';
      document.getElementById('studentStatusDesc').textContent =
        '중학교 배정이 완료되었습니다. 담당 선생님이 검증한 배정 중학교 공식 안내와 적응 활동을 진행합니다.';
    }

    // 2. Render Guide Status & Body
    this.renderGuideCard(data.guide_status);

    // 3. Render Activities & Checklists
    this.renderStudentActivities(data.activities);

    // 4. Render Help Request History
    this.renderStudentHelpHistory(data.help_requests);

    // 5. Render Reflections
    this.renderStudentReflections(data.reflections);
  },

  renderGuideCard(guideStatus) {
    const headline = document.getElementById('guideHeadline');
    const verifyBadge = document.getElementById('guideVerifyBadge');
    const metaBox = document.getElementById('guideMetaBox');
    const verifiedByText = document.getElementById('guideVerifiedByText');
    const verifiedAtText = document.getElementById('guideVerifiedAtText');
    const preparingBox = document.getElementById('guidePreparingBox');
    const guideBody = document.getElementById('guideBody');

    guideBody.innerHTML = '';
    headline.textContent = guideStatus.headline;

    if (guideStatus.mode === 'POST_ASSIGNMENT' && guideStatus.school_guide) {
      verifyBadge.style.display = 'inline-block';
      metaBox.style.display = 'flex';
      preparingBox.style.display = 'none';

      verifiedByText.textContent = `담당자 확인: ${guideStatus.verified_by || '지정 교직원'}`;
      const dt = guideStatus.verified_at ? new Date(guideStatus.verified_at).toLocaleString('ko-KR') : '-';
      verifiedAtText.textContent = `확인 일시: ${dt}`;

      const content = guideStatus.school_guide.guide_content || {};
      guideBody.innerHTML = `
        <table class="school-guide-table">
          <tr><th>1. 하루 일과 & 등교</th><td>${this.escapeHtml(content.daily_schedule || '-')}</td></tr>
          <tr><th>2. 준비물 & 복장</th><td>${this.escapeHtml(content.supplies_info || '-')}</td></tr>
          <tr><th>3. 주요 교실 & 공간</th><td>${this.escapeHtml(content.facility_info || '-')}</td></tr>
          <tr><th>4. 급식실 이용</th><td>${this.escapeHtml(content.lunch_info || '-')}</td></tr>
        </table>
        ${guideStatus.school_guide.notice ? `<p class="card-guide-text" style="margin-top:10px;">📌 ${this.escapeHtml(guideStatus.school_guide.notice)}</p>` : ''}
      `;
    } else if (guideStatus.mode === 'POST_ASSIGNMENT_PREPARING') {
      verifyBadge.style.display = 'none';
      metaBox.style.display = 'none';
      preparingBox.style.display = 'block';

      if (guideStatus.common_guide) {
        this.renderCommonGuideSections(guideBody, guideStatus.common_guide);
      }
    } else {
      // PRE_ASSIGNMENT
      verifyBadge.style.display = 'none';
      metaBox.style.display = 'none';
      preparingBox.style.display = 'none';

      if (guideStatus.common_guide) {
        this.renderCommonGuideSections(guideBody, guideStatus.common_guide);
      }
    }
  },

  renderCommonGuideSections(container, commonGuide) {
    let html = `<p class="card-guide-text">${this.escapeHtml(commonGuide.summary || '')}</p>`;
    if (commonGuide.sections) {
      commonGuide.sections.forEach(sec => {
        html += `
          <div class="guide-section">
            <h4>${this.escapeHtml(sec.title)}</h4>
            <ul class="guide-list">
              ${sec.items.map(it => `<li>${this.escapeHtml(it)}</li>`).join('')}
            </ul>
          </div>
        `;
      });
    }
    container.innerHTML = html;
  },

  renderStudentActivities(activities) {
    const container = document.getElementById('activitiesListContainer');
    const progressIndicator = document.getElementById('overallCheckProgress');
    container.innerHTML = '';

    let totalChecked = 0;
    let totalItems = 0;

    activities.forEach(act => {
      const actEl = document.createElement('div');
      actEl.className = 'activity-item';

      const items = act.checklist_items || [];
      totalItems += items.length;
      const checkedSet = new Set(act.checked_items || []);
      totalChecked += checkedSet.size;

      const header = `
        <div class="activity-header">
          <span class="activity-title">${this.escapeHtml(act.title)}</span>
          <span class="progress-indicator">${checkedSet.size}/${items.length} 완료</span>
        </div>
        <p class="activity-desc">${this.escapeHtml(act.description)}</p>
      `;

      let checklistHtml = '<div class="checklist-group">';
      items.forEach(item => {
        const isChecked = checkedSet.has(item.item_id);
        checklistHtml += `
          <label class="check-label ${isChecked ? 'completed' : ''}">
            <input type="checkbox" data-act-id="${act.id}" data-item-id="${item.item_id}" ${isChecked ? 'checked' : ''}>
            <span>${this.escapeHtml(item.label)}</span>
          </label>
        `;
      });
      checklistHtml += '</div>';

      actEl.innerHTML = header + checklistHtml;
      container.appendChild(actEl);
    });

    progressIndicator.textContent = `전체 ${totalChecked}/${totalItems}개 실천 중`;

    // Bind checkbox change events
    container.querySelectorAll('input[type="checkbox"]').forEach(cb => {
      cb.addEventListener('change', async (e) => {
        const actId = e.target.dataset.actId;
        const itemId = e.target.dataset.itemId;
        const checked = e.target.checked;
        try {
          await this.apiRequest('/api/student/checklist/toggle', 'POST', {
            activity_id: actId,
            item_id: itemId,
            checked: checked,
          });
          const label = e.target.closest('.check-label');
          if (checked) label.classList.add('completed');
          else label.classList.remove('completed');
          // Refresh dashboard in background to sync state
          const updated = await this.apiRequest('/api/student/dashboard');
          this.currentStudentData = updated;
          this.renderStudentActivities(updated.activities);
        } catch (err) {
          e.target.checked = !checked;
          alert(`체크 상태 저장 실패: ${err.message}`);
        }
      });
    });
  },

  async handleStudentHelpSubmit(e) {
    e.preventDefault();
    const category = document.getElementById('helpCategory').value;
    const title = document.getElementById('helpTitle').value;
    const content = document.getElementById('helpContent').value;

    try {
      await this.apiRequest('/api/student/help-requests', 'POST', { category, title, content });
      document.getElementById('helpTitle').value = '';
      document.getElementById('helpContent').value = '';
      alert('질문이 담당 선생님께 안전하게 전달되었습니다.');
      // Refresh list
      const res = await this.apiRequest('/api/student/help-requests');
      this.renderStudentHelpHistory(res.help_requests);
    } catch (err) {
      alert(`질문 전송 실패: ${err.message}`);
    }
  },

  renderStudentHelpHistory(requests) {
    const container = document.getElementById('myHelpListContainer');
    container.innerHTML = '';
    if (!requests || requests.length === 0) {
      container.innerHTML = '<p class="empty-hint">아직 남긴 질문이 없습니다.</p>';
      return;
    }

    requests.forEach(req => {
      const item = document.createElement('div');
      item.className = 'help-item';
      const isResolved = req.status === 'resolved';
      item.innerHTML = `
        <div class="help-item-head">
          <span class="help-title">[${this.escapeHtml(req.category)}] ${this.escapeHtml(req.title)}</span>
          <span class="help-status-badge ${isResolved ? 'resolved' : 'pending'}">${isResolved ? '선생님 답변 완료' : '확인 대기 중'}</span>
        </div>
        <p class="help-content">${this.escapeHtml(req.content)}</p>
        ${req.staff_response ? `
          <div class="help-reply">
            <strong>선생님 피드백 (${this.escapeHtml(req.responded_by || '담당 교직원')}):</strong>
            <p>${this.escapeHtml(req.staff_response)}</p>
          </div>
        ` : ''}
      `;
      container.appendChild(item);
    });
  },

  async handleStudentReflectionSubmit(e) {
    e.preventDefault();
    const input = document.getElementById('reflectionInput');
    const content = input.value;

    try {
      // Find reflection activity
      const act = this.currentStudentData.activities.find(a => a.type === 'reflection') || this.currentStudentData.activities[0];
      await this.apiRequest('/api/student/reflections', 'POST', {
        activity_id: act ? act.id : 'act_one_line_reflection',
        content: content,
      });
      input.value = '';
      alert('나의 한 줄 성찰이 안전하게 저장되었습니다.');
      const data = await this.apiRequest('/api/student/dashboard');
      this.renderStudentReflections(data.reflections);
    } catch (err) {
      alert(`성찰 저장 실패: ${err.message}`);
    }
  },

  renderStudentReflections(reflections) {
    const container = document.getElementById('myReflectionsContainer');
    container.innerHTML = '';
    if (!reflections || reflections.length === 0) {
      container.innerHTML = '<p class="empty-hint">아직 작성한 성찰이 없습니다.</p>';
      return;
    }

    reflections.forEach(r => {
      const dt = new Date(r.created_at).toLocaleDateString('ko-KR');
      const item = document.createElement('div');
      item.className = 'help-item';
      item.innerHTML = `
        <div class="help-item-head">
          <span class="help-title">기록일: ${dt}</span>
        </div>
        <p class="help-content">${this.escapeHtml(r.content)}</p>
      `;
      container.appendChild(item);
    });
  },

  // =========================================================================
  // Staff View
  // =========================================================================

  async renderStaffView() {
    const view = document.getElementById('staffView');
    view.style.display = 'block';
    if (this.config.auth_mode === 'thinkgrow_oidc') await this.renderSourceTools();

    const data = await this.apiRequest('/api/staff/groups');
    this.currentStaffGroups = data.groups || [];

    const select = document.getElementById('staffGroupSelect');
    select.innerHTML = '';

    if (this.currentStaffGroups.length === 0) {
      select.innerHTML = '<option value="">배정된 그룹이 없습니다.</option>';
      return;
    }

    this.currentStaffGroups.forEach(g => {
      const opt = document.createElement('option');
      opt.value = g.id;
      opt.textContent = `${g.title} (${g.period === 'ELEM_6_TERM_2' ? '초6 2학기' : '중1 1학기'})`;
      select.appendChild(opt);
    });

    this.selectedGroupId = this.currentStaffGroups[0].id;
    select.value = this.selectedGroupId;

    await this.loadStaffGroupData(this.selectedGroupId);
  },

  async loadStaffGroupData(groupId) {
    if (!groupId) return;
    const group = this.currentStaffGroups.find(g => g.id === groupId);
    if (!group) return;

    document.getElementById('staffGroupTitle').textContent = `${group.title} 관리`;
    document.getElementById('staffSelectedPeriodBadge').textContent =
      group.period === 'ELEM_6_TERM_2' ? '초등 6학년 2학기' : '중학교 1학년 1학기';

    document.getElementById('staffAssignmentStatusSelect').value = group.assignment_status;
    document.getElementById('staffTargetSchoolSelect').value = group.assigned_middle_school_id || (this.config.auth_mode === 'thinkgrow_oidc' ? '' : 'mid_school_01');
    if (this.config.auth_mode === 'thinkgrow_oidc') this.renderMemberTools(group);

    // 1. Progress table (No rankings)
    const progressData = await this.apiRequest(`/api/staff/groups/${groupId}/progress`);
    this.renderStaffProgressTable(progressData);

    // 2. Help Requests Queue
    const helpData = await this.apiRequest(`/api/staff/groups/${groupId}/help-requests`);
    this.renderStaffHelpQueue(helpData.help_requests);
  },

  async renderSourceTools() {
    let box = document.getElementById('sourceClassTools');
    if (!box) {
      box = document.createElement('div'); box.id = 'sourceClassTools'; box.className = 'card';
      document.getElementById('staffView').prepend(box);
    }
    box.replaceChildren();
    const heading = document.createElement('h3'); heading.textContent = '내 학급으로 전환 그룹 만들기'; box.appendChild(heading);
    const help = document.createElement('p');
    help.textContent = 'ThinkGrow 학급·학생 메뉴에서 학교급·학년도·학년·학기를 확인한 대표 교사의 학급만 연결합니다. 명부는 연결 후 5분간 사용할 수 있으며, 만료되면 다시 연결해 주세요.';
    box.appendChild(help);
    const reconnect = document.createElement('a'); reconnect.href = '/api/auth/oidc/start'; reconnect.textContent = 'ThinkGrow 학급 정보 다시 연결'; box.appendChild(reconnect);
    const schools = document.getElementById('staffTargetSchoolSelect');
    schools.replaceChildren();
    const blank = document.createElement('option'); blank.value = ''; blank.textContent = '학교별 안내 준비 중 · 공통 안내 이용'; schools.appendChild(blank);
    this.sourceClasses = [];
    try { this.sourceClasses = (await this.apiRequest('/api/staff/source-classes')).classes; }
    catch (error) { const note = document.createElement('p'); note.textContent = error.message; box.appendChild(note); return; }
    const select = document.createElement('select'); select.className = 'form-control'; select.setAttribute('aria-label', '학년을 확인한 내 학급');
    this.sourceClasses.forEach(room => {
      const opt = document.createElement('option'); opt.value = room.id;
      opt.textContent = `${room.academic_year}학년도 · ${room.name} · ${room.period === 'ELEM_6_TERM_2' ? '초6 2학기' : '중1 1학기'}`; select.appendChild(opt);
    });
    const title = document.createElement('input'); title.className = 'form-control'; title.maxLength = 100; title.placeholder = '전환 그룹 이름'; title.setAttribute('aria-label', '전환 그룹 이름');
    const create = document.createElement('button'); create.className = 'btn btn-primary'; create.textContent = '확인한 학급으로 그룹 만들기'; create.disabled = !this.sourceClasses.length;
    if (!this.sourceClasses.length) { const note = document.createElement('p'); note.textContent = '대상 학급이 없습니다. ThinkGrow에서 학급의 학년 정보를 저장한 뒤 다시 연결해 주세요.'; box.appendChild(note); }
    create.addEventListener('click', async () => {
      const room = this.sourceClasses.find(item => item.id === select.value); if (!room) return;
      create.disabled = true;
      try {
        await this.apiRequest('/api/staff/groups', 'POST', {source_class_id: room.id, title: title.value.trim() || room.name + ' 전환 준비', period: room.period, assignment_status: 'PRE_ASSIGNMENT'});
        await this.renderStaffView();
      } catch (error) { alert(error.message); create.disabled = false; }
    });
    box.append(select, title, create);
    const opener = document.getElementById('btnOpenCreateGroupModal');
    if (opener) opener.onclick = () => { box.scrollIntoView({behavior:'smooth'}); title.focus(); };
    const guides = (await this.apiRequest('/api/staff/school-guides')).guides;
    guides.forEach(guide => { const opt = document.createElement('option'); opt.value = guide.school_id; opt.textContent = guide.school_name; schools.appendChild(opt); });
  },

  renderMemberTools(group) {
    let box = document.getElementById('sourceStudentTools');
    if (!box) { box = document.createElement('div'); box.id = 'sourceStudentTools'; box.className = 'card'; document.getElementById('groupAdminCard').after(box); }
    box.replaceChildren();
    const heading = document.createElement('h3'); heading.textContent = '확인한 학급 학생 배정'; box.appendChild(heading);
    const room = (this.sourceClasses || []).find(item => item.id === group.source_class_id);
    if (!room) { const note = document.createElement('p'); note.textContent = '학생을 배정하려면 최신 학급 정보를 다시 연결해 주세요.'; box.appendChild(note); return; }
    const select = document.createElement('select'); select.className = 'form-control'; select.setAttribute('aria-label', '배정할 학급 학생');
    room.students.forEach(student => { const opt = document.createElement('option'); opt.value = student.id; opt.textContent = student.name; select.appendChild(opt); });
    const add = document.createElement('button'); add.className = 'btn btn-primary'; add.textContent = '선택한 학생 배정'; add.disabled = !room.students.length;
    add.addEventListener('click', async () => {
      add.disabled = true;
      try { await this.apiRequest(`/api/staff/groups/${group.id}/members`, 'POST', {student_id: select.value}); await this.loadStaffGroupData(group.id); }
      catch (error) { alert(error.message); add.disabled = false; }
    }); box.append(select, add);
  },

  renderStaffProgressTable(data) {
    const tbody = document.getElementById('staffProgressTableBody');
    tbody.innerHTML = '';

    if (!data.students || data.students.length === 0) {
      tbody.innerHTML = '<tr><td colspan="4" class="empty-hint" style="text-align:center;">소속된 학생이 없습니다.</td></tr>';
      return;
    }

    // Unranked rendering
    data.students.forEach(st => {
      const tr = document.createElement('tr');
      const ratio = st.total_checklist_count > 0 ? (st.completed_checklist_count / st.total_checklist_count) : 0;
      const statusBadge = ratio >= 1.0 ? '실천 완료' : (ratio > 0 ? '진행 중' : '시작 전');
      tr.innerHTML = `
        <td><strong>${this.escapeHtml(st.student_name)}</strong></td>
        <td><code>${this.escapeHtml(st.student_id)}</code></td>
        <td>${st.completed_checklist_count} / ${st.total_checklist_count} 개 항목 실천</td>
        <td><span class="user-role-chip">${statusBadge}</span></td>
      `;
      if (this.config.auth_mode === 'thinkgrow_oidc') {
        const remove = document.createElement('button'); remove.type = 'button'; remove.className = 'btn btn-secondary'; remove.textContent = '배정 해제';
        remove.addEventListener('click', async () => {
          if (!confirm('이 그룹의 학생 배정만 해제할까요? 학생의 학습 기록은 보존됩니다.')) return;
          remove.disabled = true;
          try { await this.apiRequest(`/api/staff/groups/${this.selectedGroupId}/members/${encodeURIComponent(st.student_id)}`, 'DELETE'); await this.loadStaffGroupData(this.selectedGroupId); }
          catch (error) { alert(error.message); remove.disabled = false; }
        }); tr.lastElementChild.appendChild(remove);
      }
      tbody.appendChild(tr);
    });
  },

  renderStaffHelpQueue(requests) {
    const container = document.getElementById('staffHelpQueueContainer');
    container.innerHTML = '';

    if (!requests || requests.length === 0) {
      container.innerHTML = '<p class="empty-hint">처리 대기 중인 학생 질문이 없습니다.</p>';
      return;
    }

    requests.forEach(req => {
      const item = document.createElement('div');
      item.className = 'help-item';
      const isResolved = req.status === 'resolved';

      item.innerHTML = `
        <div class="help-item-head">
          <span class="help-title">[${this.escapeHtml(req.category)}] ${this.escapeHtml(req.title)}</span>
          <span class="help-status-badge ${isResolved ? 'resolved' : 'pending'}">${isResolved ? '답변 완료' : '답변 대기'}</span>
        </div>
        <p class="help-content"><strong>학생 (${this.escapeHtml(req.student_name)}):</strong> ${this.escapeHtml(req.content)}</p>
        ${req.staff_response ? `
          <div class="help-reply">
            <strong>작성한 안내 피드백:</strong> ${this.escapeHtml(req.staff_response)}
          </div>
        ` : `
          <div class="form-group" style="margin-top:8px;">
            <textarea id="replyText_${req.id}" class="form-control" rows="2" placeholder="학생에게 전달할 개별 도움말을 작성하세요"></textarea>
            <button type="button" class="btn btn-primary" style="margin-top:6px;" onclick="app.submitStaffHelpResponse('${req.id}')">개별 피드백 전송</button>
          </div>
        `}
      `;
      container.appendChild(item);
    });
  },

  async submitStaffHelpResponse(requestId) {
    const textarea = document.getElementById(`replyText_${requestId}`);
    if (!textarea || !textarea.value.trim()) {
      alert('답변 내용을 입력하세요.');
      return;
    }

    try {
      await this.apiRequest(`/api/staff/help-requests/${requestId}/respond`, 'POST', {
        response: textarea.value.trim(),
      });
      alert('학생에게 안전한 개별 피드백이 전송되었습니다.');
      await this.loadStaffGroupData(this.selectedGroupId);
    } catch (err) {
      alert(`답변 저장 실패: ${err.message}`);
    }
  },

  async handleStaffAssignmentUpdate() {
    const status = document.getElementById('staffAssignmentStatusSelect').value;
    const targetSchool = document.getElementById('staffTargetSchoolSelect').value;

    try {
      await this.apiRequest(`/api/staff/groups/${this.selectedGroupId}/assignment`, 'PATCH', {
        assignment_status: status,
        assigned_middle_school_id: status === 'POST_ASSIGNMENT' ? targetSchool : null,
      });
      alert('전환 그룹의 배정 상태가 성공적으로 변경되었습니다.');
      // Refresh groups
      const data = await this.apiRequest('/api/staff/groups');
      this.currentStaffGroups = data.groups;
      await this.loadStaffGroupData(this.selectedGroupId);
    } catch (err) {
      alert(`배정 변경 실패: ${err.message}`);
    }
  },

  // =========================================================================
  // School Liaison View
  // =========================================================================

  async renderLiaisonView() {
    const view = document.getElementById('liaisonView');
    view.style.display = 'block';

    const schoolId = this.currentUser.school_id;
    document.getElementById('liaisonSchoolTitle').textContent = `[${schoolId}] 공식 전환 길잡이 게시·검증`;

    try {
      const guide = await this.apiRequest(`/api/liaison/schools/${schoolId}/guide`);
      const statusPill = document.getElementById('liaisonPublishStatus');
      if (guide.published) {
        statusPill.textContent = `게시 상태: 공식 검증 완료 (${guide.verified_by})`;
        statusPill.style.color = 'var(--success)';
      } else {
        statusPill.textContent = '게시 상태: 준비 중 (미게시)';
        statusPill.style.color = 'var(--warning)';
      }

      const content = guide.guide_content || {};
      document.getElementById('liaisonDailySchedule').value = content.daily_schedule || '';
      document.getElementById('liaisonSuppliesInfo').value = content.supplies_info || '';
      document.getElementById('liaisonFacilityInfo').value = content.facility_info || '';
      document.getElementById('liaisonLunchInfo').value = content.lunch_info || '';
      document.getElementById('liaisonNotice').value = guide.notice || '';
    } catch (err) {
      this.showError('학교 전환 안내를 불러오지 못했습니다.', err.message);
    }
  },

  async handleLiaisonGuideSave(isPublish) {
    const schoolId = this.currentUser.school_id;
    const body = {
      school_name: schoolId === 'mid_school_01' ? '[가상] 푸른중학교' : (schoolId === 'mid_school_02' ? '[가상] 하늘중학교' : schoolId),
      guide_content: {
        daily_schedule: document.getElementById('liaisonDailySchedule').value,
        supplies_info: document.getElementById('liaisonSuppliesInfo').value,
        facility_info: document.getElementById('liaisonFacilityInfo').value,
        lunch_info: document.getElementById('liaisonLunchInfo').value,
      },
      notice: document.getElementById('liaisonNotice').value,
    };

    const endpoint = isPublish
      ? `/api/liaison/schools/${schoolId}/guide/publish`
      : `/api/liaison/schools/${schoolId}/guide/draft`;

    try {
      await this.apiRequest(endpoint, 'POST', body);
      alert(isPublish ? '공식 검증 및 게시가 완료되었습니다. 학생 화면에 반영됩니다.' : '초안이 임시 저장되었습니다.');
      await this.renderLiaisonView();
    } catch (err) {
      alert(`저장 실패: ${err.message}`);
    }
  },

  // =========================================================================
  // Common Utilities
  // =========================================================================

  showLoading(isLoading) {
    const el = document.getElementById('loadingState');
    if (el) el.style.display = isLoading ? 'flex' : 'none';
  },

  showError(title, msg) {
    const state = document.getElementById('errorState');
    document.getElementById('errorTitle').textContent = title;
    document.getElementById('errorMessage').textContent = msg;
    state.style.display = 'block';
  },

  escapeHtml(str) {
    if (str == null) return '';
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  },
};

window.addEventListener('DOMContentLoaded', () => app.init());
