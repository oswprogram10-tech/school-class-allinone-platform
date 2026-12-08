/**
 * B22 Transition Support Service
 *
 * Implements business logic for:
 * - Student transition preparation (초6 2학기)
 * - School assignment pre/post handling with verified liaison publications
 * - Student middle school adaptation (중1 1학기)
 * - Staff transition group administration and safe help response
 * - Strict non-sensitive reflection policy & anti-competition safeguards
 */

const { PERIODS, ASSIGNMENT_STATUS, isValidPeriod, isValidAssignmentStatus } = require('./periods');
const { ROLES, isDesignatedLiaisonForSchool } = require('../auth/roles');
const {sourceClass} = require('../auth/source-roster');
const crypto = require('node:crypto');

class TransitionService {
  constructor(storage) {
    this.storage = storage;
  }

  // =========================================================================
  // 1. Student Flows
  // =========================================================================

  /**
   * Get student's assigned group context.
   * Student eligibility is derived strictly from server-side membership,
   * never from client-supplied request params.
   */
  async getStudentContext(studentUser) {
    if (!studentUser || studentUser.role !== ROLES.STUDENT) {
      throw new Error('UNAUTHORIZED: Only students can access student context.');
    }

    const group = await this.storage.getStudentGroup(studentUser.id);
    if (!group) {
      return {
        has_group: false,
        message: '배정된 전환 지원 그룹이 없습니다. 담당 교직원에게 배정을 요청해 주세요.',
        group: null,
      };
    }

    return {
      has_group: true,
      group: {
        id: group.id,
        title: group.title,
        school_id: group.school_id,
        period: group.period,
        assignment_status: group.assignment_status,
        assigned_middle_school_id: group.assigned_middle_school_id || null,
      },
    };
  }

  /**
   * Get complete student dashboard view.
   */
  async getStudentDashboard(studentUser) {
    const context = await this.getStudentContext(studentUser);
    if (!context.has_group) {
      return {
        has_group: false,
        message: context.message,
        period: null,
        activities: [],
        guide_status: null,
        help_requests: [],
        reflections: [],
      };
    }

    const group = context.group;

    // 1. Fetch activities for the student's current period
    const allActivities = await this.storage.listActivitiesByPeriod(group.period);
    const progressList = await this.storage.listProgressForStudent(studentUser.id);
    const progressMap = new Map();
    for (const p of progressList) {
      progressMap.set(p.activity_id, p.checked_items || []);
    }

    const activitiesWithProgress = allActivities.map(act => {
      const checked = progressMap.get(act.id) || [];
      const totalItems = act.checklist_items ? act.checklist_items.length : 0;
      return {
        id: act.id,
        period: act.period,
        type: act.type,
        title: act.title,
        description: act.description,
        checklist_items: act.checklist_items || [],
        checked_items: checked,
        is_completed: totalItems > 0 && checked.length === totalItems,
      };
    });

    // 2. Resolve School Guide / Common Guide based on assignment status
    let guideStatus = null;
    const commonGuide = await this.storage.getCommonGuide();

    if (group.assignment_status === ASSIGNMENT_STATUS.PRE_ASSIGNMENT) {
      // Pre-assignment: Only neutral common guide is provided.
      guideStatus = {
        mode: 'PRE_ASSIGNMENT',
        headline: '중학교 생활 공통 안내 (학교 배정 전)',
        note: '학교 배정 전에는 특정 학교를 단정하지 않는 공통 생활 수칙과 적응 도움말을 제공합니다.',
        common_guide: commonGuide,
        school_guide: null,
      };
    } else {
      // Post-assignment: Check for published middle school guide
      const schoolId = group.assigned_middle_school_id;
      const schoolGuide = schoolId ? await this.storage.getSchoolGuide(schoolId) : null;

      if (schoolGuide && schoolGuide.published) {
        guideStatus = {
          mode: 'POST_ASSIGNMENT',
          headline: `${schoolGuide.school_name} 공식 전환 길잡이`,
          note: '배정 중학교 담당 교직원이 직접 확인하고 게시한 정보입니다.',
          verified_by: schoolGuide.verified_by,
          verified_at: schoolGuide.verified_at,
          school_guide: schoolGuide,
          common_guide: commonGuide,
        };
      } else {
        // School guide preparing state
        guideStatus = {
          mode: 'POST_ASSIGNMENT_PREPARING',
          headline: '학교별 전환 안내 준비 중',
          note: '배정된 중학교의 담당 교직원이 확인된 공식 안내를 준비 중입니다. 준비가 완료될 때까지 공통 길잡이를 먼저 참고하세요.',
          verified_by: null,
          verified_at: null,
          school_guide: null,
          common_guide: commonGuide,
        };
      }
    }

    // 3. Fetch student's own help requests and reflections (isolated to this student)
    const helpRequests = await this.storage.listHelpRequestsForStudent(studentUser.id);
    const reflections = await this.storage.listReflectionsForStudent(studentUser.id);

    return {
      has_group: true,
      student_id: studentUser.id,
      student_name: studentUser.name,
      group: group,
      guide_status: guideStatus,
      activities: activitiesWithProgress,
      help_requests: helpRequests,
      reflections: reflections,
    };
  }

  /**
   * Toggle completion of a specific checklist item for a student.
   */
  async toggleChecklistItem(studentUser, activityId, itemId, checked) {
    const context = await this.getStudentContext(studentUser);
    if (!context.has_group) {
      throw new Error('FORBIDDEN: Student is not assigned to any transition group.');
    }

    const activity = await this.storage.getActivity(activityId);
    if (!activity) {
      throw new Error('NOT_FOUND: Activity not found.');
    }

    // Verify activity matches student's group period
    if (activity.period !== context.group.period) {
      throw new Error('FORBIDDEN: Activity period does not match student transition period.');
    }
    if (!activity.checklist_items?.some(item => item.item_id === itemId)) {
      throw new Error('VALIDATION_ERROR: 이 활동에 등록된 확인 항목을 선택해 주세요.');
    }

    const currentProgress = await this.storage.getProgress(studentUser.id, activityId) || {
      student_id: studentUser.id,
      activity_id: activityId,
      checked_items: [],
    };

    let checkedSet = new Set(currentProgress.checked_items || []);
    if (checked) {
      checkedSet.add(itemId);
    } else {
      checkedSet.delete(itemId);
    }

    const updated = await this.storage.saveProgress({
      student_id: studentUser.id,
      activity_id: activityId,
      checked_items: Array.from(checkedSet),
    });

    return updated;
  }

  /**
   * Submit student one-line reflection.
   * Enforces non-sensitive content guard and privacy boundaries.
   */
  async submitReflection(studentUser, activityId, reflectionText) {
    const context = await this.getStudentContext(studentUser);
    if (!context.has_group) {
      throw new Error('FORBIDDEN: Student is not assigned to any transition group.');
    }

    if (!reflectionText || typeof reflectionText !== 'string' || reflectionText.trim().length === 0) {
      throw new Error('VALIDATION_ERROR: 성찰 내용을 입력해 주세요.');
    }

    const text = reflectionText.trim();
    if (text.length > 500) {
      throw new Error('VALIDATION_ERROR: 성찰 내용은 500자 이하로 작성해 주세요.');
    }

    // Privacy guard: see _detectSensitivePII for exactly what is blocked.
    const piiCheck = this._detectSensitivePII(text);
    if (piiCheck.hasSensitive) {
      throw new Error(`VALIDATION_ERROR: 민감한 개인정보(${piiCheck.reason})가 감지되었습니다. 성찰에는 개인정보를 적지 마세요.`);
    }

    const saved = await this.storage.createReflection({
      student_id: studentUser.id,
      student_name: studentUser.name,
      group_id: context.group.id,
      activity_id: activityId,
      content: text,
    });

    return saved;
  }

  /**
   * Submit a student question or help request.
   * Routes safely to assigned staff of the student's group.
   */
  async submitHelpRequest(studentUser, { category, title, content }) {
    const context = await this.getStudentContext(studentUser);
    if (!context.has_group) {
      throw new Error('FORBIDDEN: Student is not assigned to any transition group.');
    }

    if (typeof title !== 'string' || !title.trim() || title.length > 100) {
      throw new Error('VALIDATION_ERROR: 질문 제목을 입력해 주세요.');
    }
    if (!content || !content.trim()) {
      throw new Error('VALIDATION_ERROR: 질문 내용을 입력해 주세요.');
    }

    const cleanTitle = title.trim();
    const cleanContent = content.trim();

    // Check for sensitive personal information in both the title and the content
    // (staff see both).
    const piiCheck = this._detectSensitivePII(cleanTitle + ' ' + cleanContent);
    if (piiCheck.hasSensitive) {
      throw new Error(`VALIDATION_ERROR: 민감한 개인정보(${piiCheck.reason})가 감지되었습니다. 안전한 질문 내용만 작성해 주세요.`);
    }

    const request = await this.storage.createHelpRequest({
      student_id: studentUser.id,
      student_name: studentUser.name,
      group_id: context.group.id,
      category: category || 'GENERAL_QUESTION',
      title: cleanTitle,
      content: cleanContent,
    });

    return request;
  }

  // =========================================================================
  // 2. Staff Flows
  // =========================================================================

  /**
   * List transition groups assigned to the staff member.
   */
  async listStaffGroups(staffUser) {
    if (!staffUser || (staffUser.role !== ROLES.STAFF && staffUser.role !== ROLES.SCHOOL_LIAISON)) {
      throw new Error('UNAUTHORIZED: Staff access required.');
    }

    return await this.storage.listGroupsForStaff(staffUser.id);
  }

  /**
   * Create a new transition group.
   */
  async createTransitionGroup(staffUser, groupData) {
    if (!staffUser || staffUser.role !== ROLES.STAFF) {
      throw new Error('UNAUTHORIZED: Only staff can create transition groups.');
    }

    const { id, title, school_id, period, assignment_status, assigned_middle_school_id } = groupData;

    if (!title || !title.trim()) {
      throw new Error('VALIDATION_ERROR: 그룹 이름을 입력하세요.');
    }
    if (!isValidPeriod(period)) {
      throw new Error(`VALIDATION_ERROR: 유효한 전환 기간(${PERIODS.ELEM_6_TERM_2}, ${PERIODS.MID_1_TERM_1})을 지정하세요.`);
    }
    if (!isValidAssignmentStatus(assignment_status)) {
      throw new Error('VALIDATION_ERROR: 유효한 배정 상태(PRE_ASSIGNMENT, POST_ASSIGNMENT)를 지정하세요.');
    }

    const source = staffUser.identity_source === 'thinkgrow_oidc' ? sourceClass(staffUser, groupData.source_class_id) : null;
    if (source && source.period !== period) throw new Error('VALIDATION_ERROR: 학급에서 확인된 학년·학기와 전환 기간이 다릅니다.');
    const groupId = source ? crypto.randomUUID() : (id || `group_${Date.now()}`);
    const group = {
      id: groupId,
      title: title.trim(),
      school_id: source ? source.school_id : (school_id || staffUser.school_id),
      ...(source ? {source_class_id: source.id, academic_year: source.academic_year, academic_revision: source.academic_revision} : {}),
      period,
      assignment_status,
      assigned_middle_school_id: assignment_status === ASSIGNMENT_STATUS.POST_ASSIGNMENT ? assigned_middle_school_id : null,
      assigned_staff_ids: [staffUser.id],
      created_at: new Date().toISOString(),
    };

    return await this.storage.createGroup(group);
  }

  /**
   * Add a student member to an assigned group.
   */
  async addStudentToGroup(staffUser, groupId, studentId, studentName) {
    await this._verifyStaffGroupAccess(staffUser, groupId);
    if (staffUser.identity_source === 'thinkgrow_oidc') {
      const group = await this.storage.getGroup(groupId);
      const room = sourceClass(staffUser, group.source_class_id);
      if (room.period !== group.period || room.academic_year !== group.academic_year) {
        throw new Error('FORBIDDEN: 학급의 학년·학기가 변경됐습니다. 새 전환 그룹을 만들어 주세요.');
      }
      const student = room.students.find(item => item.id === studentId);
      if (!student) throw new Error('FORBIDDEN: 본인 학급의 확인된 학생만 배정할 수 있습니다.');
      studentName = student.name;
      const existing = await this.storage.getStudentGroup(studentId);
      if (existing && existing.id !== groupId) throw new Error('VALIDATION_ERROR: 이미 다른 전환 그룹에 배정된 학생입니다.');
    }

    const membership = {
      group_id: groupId,
      student_id: studentId,
      student_name: studentName || studentId,
      joined_at: new Date().toISOString(),
    };

    return await this.storage.addMembership(membership);
  }

  /**
   * Update transition group assignment state (e.g. from pre-assignment to post-assignment).
   */
  async updateGroupAssignment(staffUser, groupId, { assignment_status, assigned_middle_school_id }) {
    await this._verifyStaffGroupAccess(staffUser, groupId);

    if (!isValidAssignmentStatus(assignment_status)) {
      throw new Error('VALIDATION_ERROR: 유효하지 않은 배정 상태입니다.');
    }

    const updates = {
      assignment_status,
      assigned_middle_school_id: assignment_status === ASSIGNMENT_STATUS.POST_ASSIGNMENT ? assigned_middle_school_id : null,
    };

    return await this.storage.updateGroup(groupId, updates);
  }

  async removeStudentFromGroup(staffUser, groupId, studentId) {
    await this._verifyStaffGroupAccess(staffUser, groupId);
    await this.storage.removeMembership(groupId, studentId);
    return {removed: true, learning_records_preserved: true};
  }

  /**
   * Get student progress overview for a transition group.
   * Safeguard: NO rankings, NO scores, NO competitive comparisons.
   */
  async getGroupProgressOverview(staffUser, groupId) {
    const group = await this._verifyStaffGroupAccess(staffUser, groupId);

    const members = await this.storage.listMembershipsByGroup(groupId);
    const activities = await this.storage.listActivitiesByPeriod(group.period);
    const progressList = await this.storage.listProgressForGroup(groupId);

    const totalChecklistItems = activities.reduce((sum, a) => sum + (a.checklist_items ? a.checklist_items.length : 0), 0);

    const progressByStudent = new Map();
    for (const p of progressList) {
      if (!progressByStudent.has(p.student_id)) {
        progressByStudent.set(p.student_id, new Map());
      }
      progressByStudent.get(p.student_id).set(p.activity_id, p.checked_items || []);
    }

    const studentSummaries = members.map(m => {
      const studentMap = progressByStudent.get(m.student_id) || new Map();
      let completedCount = 0;
      for (const [_, checked] of studentMap) {
        completedCount += checked.length;
      }

      return {
        student_id: m.student_id,
        student_name: m.student_name,
        completed_checklist_count: completedCount,
        total_checklist_count: totalChecklistItems,
      };
    });

    return {
      group_id: group.id,
      group_title: group.title,
      period: group.period,
      assignment_status: group.assignment_status,
      assigned_middle_school_id: group.assigned_middle_school_id,
      total_students: members.length,
      students: studentSummaries, // Unranked list
    };
  }

  /**
   * List help requests for an assigned group.
   */
  async getGroupHelpRequests(staffUser, groupId) {
    await this._verifyStaffGroupAccess(staffUser, groupId);
    return await this.storage.listHelpRequestsForGroup(groupId);
  }

  /**
   * Respond to a student help request.
   */
  async respondToHelpRequest(staffUser, requestId, responseText) {
    if (!staffUser || (staffUser.role !== ROLES.STAFF && staffUser.role !== ROLES.SCHOOL_LIAISON)) {
      throw new Error('UNAUTHORIZED: Staff access required.');
    }

    if (!responseText || !responseText.trim()) {
      throw new Error('VALIDATION_ERROR: 답변 내용을 입력해 주세요.');
    }

    const request = await this.storage.getHelpRequest(requestId);
    if (!request) {
      throw new Error('NOT_FOUND: Help request not found.');
    }

    // Verify staff has access to the group of this request
    await this._verifyStaffGroupAccess(staffUser, request.group_id);

    const updated = await this.storage.updateHelpRequest(requestId, {
      staff_response: responseText.trim(),
      responded_by: staffUser.name,
      responded_at: new Date().toISOString(),
      status: 'resolved',
    });

    return updated;
  }

  // =========================================================================
  // 3. School Transition Liaison Flows (School-specific Guides)
  // =========================================================================

  /**
   * Get school transition guide for drafting or editing.
   * Only designated liaison for that school can access.
   */
  async getSchoolGuideForLiaison(liaisonUser, schoolId) {
    if (!isDesignatedLiaisonForSchool(liaisonUser, schoolId)) {
      throw new Error(`FORBIDDEN: User is not the designated transition liaison for school '${schoolId}'.`);
    }

    const guide = await this.storage.getSchoolGuide(schoolId);
    return guide || {
      school_id: schoolId,
      school_name: schoolId,
      published: false,
      verified_by: null,
      verified_at: null,
      guide_content: null,
      notice: null,
    };
  }

  /**
   * Save draft of school transition guide without publishing.
   */
  async saveSchoolGuideDraft(liaisonUser, schoolId, { school_name, guide_content, notice }) {
    if (!isDesignatedLiaisonForSchool(liaisonUser, schoolId)) {
      throw new Error(`FORBIDDEN: User is not the designated transition liaison for school '${schoolId}'.`);
    }

    const guideData = {
      school_id: schoolId,
      school_name: school_name || schoolId,
      published: false,
      guide_content: guide_content || {},
      notice: notice || '',
      updated_at: new Date().toISOString(),
    };

    return await this.storage.saveSchoolGuide(schoolId, guideData);
  }

  /**
   * Publish school transition guide.
   * Records verified liaison identity and timestamp.
   */
  async publishSchoolGuide(liaisonUser, schoolId, { school_name, guide_content, notice }) {
    if (!isDesignatedLiaisonForSchool(liaisonUser, schoolId)) {
      throw new Error(`FORBIDDEN: User is not the designated transition liaison for school '${schoolId}'.`);
    }

    const now = new Date().toISOString();
    const verifiedBy = `${liaisonUser.name} (${liaisonUser.school_id || '담당 교직원'})`;

    const guideData = {
      school_id: schoolId,
      school_name: school_name || schoolId,
      published: true,
      verified_by: verifiedBy,
      verified_at: now,
      guide_content: guide_content || {},
      notice: notice || '',
      updated_at: now,
    };

    return await this.storage.saveSchoolGuide(schoolId, guideData);
  }

  // =========================================================================
  // Internal Helpers & Guards
  // =========================================================================

  async _verifyStaffGroupAccess(staffUser, groupId) {
    if (!staffUser || (staffUser.role !== ROLES.STAFF && staffUser.role !== ROLES.SCHOOL_LIAISON)) {
      throw new Error('UNAUTHORIZED: Staff access required.');
    }

    const group = await this.storage.getGroup(groupId);
    if (!group) {
      throw new Error(`NOT_FOUND: Group '${groupId}' does not exist.`);
    }

    if (!group.assigned_staff_ids || !group.assigned_staff_ids.includes(staffUser.id)) {
      throw new Error(`FORBIDDEN: Staff member '${staffUser.id}' is not assigned to group '${groupId}'.`);
    }

    return group;
  }

  /**
   * Find personal details a student should not write down. Checks, in order:
   * resident registration numbers, mobile and landline phone numbers, e-mail
   * addresses, bank account numbers, and home addresses written with a unit or
   * lot number (아파트 동·호수, 번지, ~번길). Road addresses without such a number
   * and plain numbers such as dates or scores are allowed on purpose, so that
   * everyday writing ("3-2로 이겼다", "2026-12-09") is not blocked.
   */
  _detectSensitivePII(text) {
    const value = String(text || '');

    // Resident Registration Number (주민등록번호)
    if (/(?<!\d)\d{6}[- ]?[1-4]\d{6}(?!\d)/.test(value)) {
      return { hasSensitive: true, reason: '주민등록번호 형태의 숫자' };
    }

    // Mobile and landline phone numbers (휴대폰·집 전화번호)
    if (/(?<!\d)01[016789][- ]?\d{3,4}[- ]?\d{4}(?!\d)/.test(value)
        || /(?<![\d-])0(?:2|[3-6][1-5]|70)[- ]\d{3,4}[- ]\d{4}(?!\d)/.test(value)) {
      return { hasSensitive: true, reason: '전화번호' };
    }

    // E-mail address (전자우편 주소)
    if (/[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}/.test(value)) {
      return { hasSensitive: true, reason: '전자우편 주소' };
    }

    // Bank account number (계좌번호): hyphenated digit groups of 10-16 digits,
    // or 10-16 digits written right after 계좌/통장/은행.
    const digitCount = (part) => part.replace(/\D/g, '').length;
    const hyphenated = value.match(/(?<![\d-])\d{2,6}(?:-\d{2,8}){1,3}(?![\d-])/g) || [];
    const nearKeyword = [...value.matchAll(/(?:계좌|통장|은행)[^\d]{0,12}(\d[\d -]{8,22}\d)/g)].map((match) => match[1]);
    if (hyphenated.concat(nearKeyword).some((part) => digitCount(part) >= 10 && digitCount(part) <= 16)) {
      return { hasSensitive: true, reason: '계좌번호' };
    }

    // Home address with a unit or lot number (집 주소)
    if (/(?<!\d)\d{1,4}\s?동\s?\d{1,5}\s?호(?!선)/.test(value)
        || /(?<!\d)\d{1,5}(?:-\d{1,5})?\s?번지/.test(value)
        || /[가-힣0-9]{1,10}(?:로|길)\s?\d{1,4}\s?번길/.test(value)) {
      return { hasSensitive: true, reason: '집 주소' };
    }

    return { hasSensitive: false };
  }
}

module.exports = {
  TransitionService,
};
