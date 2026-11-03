/**
 * In-Memory Storage Adapter for B22 Transition Support
 *
 * Implements StorageAdapterInterface with isolated in-memory collections.
 * Ideal for unit testing, integration tests, and local developer exploration.
 *
 * Synthetic Data Notice:
 * All pre-seeded schools, users, and content in this adapter are mock/synthetic data
 * for local development and testing only.
 */

const { StorageAdapterInterface } = require('./storage-interface');

class InMemoryStorageAdapter extends StorageAdapterInterface {
  constructor(seedData = null) {
    super();
    this.groups = new Map();
    this.memberships = new Map(); // key: `${groupId}:${studentId}`
    this.schoolGuides = new Map(); // key: schoolId
    this.commonGuide = null;
    this.activities = new Map();
    this.progress = new Map(); // key: `${studentId}:${activityId}`
    this.helpRequests = new Map(); // key: requestId
    this.reflections = new Map(); // key: reflectionId

    if (seedData) {
      this.loadSeed(seedData);
    } else {
      this.loadDefaultSeed();
    }
  }

  loadDefaultSeed() {
    // 1. Default Common Guide (Explicitly marked as synthetic/mock template)
    this.commonGuide = {
      id: 'guide_common_default',
      title: '[모의/합성] 중학교 생활 공통 길잡이 (배정 전 공통 안내)',
      summary: '[개발용 합성 자료] 본 안내는 실제 학교 공식 정보가 아니며 로컬 개발 및 시험을 위해 생성된 모의 데이터입니다. 특정 학교를 단정하지 않는 중학교 생활의 보편적인 흐름과 준비 사항을 안내합니다.',
      sections: [
        {
          title: '초등학교와 중학교는 무엇이 다를까요?',
          items: [
            '수업 시간이 40분에서 45분으로 늘어납니다.',
            '과목마다 들어오시는 담당 선생님이 달라집니다.',
            '수업에 따라 특별실(과학실, 미술실 등)이나 교과 교실로 직접 이동합니다.',
            '지필평가와 다양한 수행평가가 계획에 따라 실시됩니다.',
          ],
        },
        {
          title: '스스로 준비하는 생활 습관',
          items: [
            '전날 밤 시간표를 보고 가방 챙기기',
            '과제 마감일과 준비물을 알림장이나 플래너에 적어두기',
            '등교 시간을 지키기 위해 아침 기상 시간 규칙적으로 유지하기',
          ],
        },
      ],
      updated_at: new Date('2026-10-15T00:00:00Z').toISOString(),
    };

    // 2. Default School Guides (Explicitly marked as virtual/mock schools)
    this.schoolGuides.set('mid_school_01', {
      school_id: 'mid_school_01',
      school_name: '[가상] 푸른중학교 (모의 데이터)',
      published: true,
      verified_by: '정담당 (푸른중학교 모의 연구교무기획부)',
      verified_at: '2026-10-20T09:00:00.000Z',
      guide_content: {
        daily_schedule: '등교: 08:40까지 / 1교시 시작: 09:00 / 점심시간: 12:35~13:30 (모의 기준)',
        supplies_info: '기본 필기구, 슬리퍼(실내화), 개인 물병, L자 화일철 (모의 기준)',
        facility_info: '본관 1층 보건실/행정실, 2층 교무실/도서관, 3층 1학년 교실, 4층 특별실 (가상 배치)',
        lunch_info: '급식실은 후관 1층에 위치하며 학년별 순차 배식 진행 (가상 안내)',
      },
      notice: '[개발용 가상 정보] 본 안내는 로컬 테스트를 위한 합성 데이터이며 실제 학교의 공식 지침이 아닙니다.',
    });

    this.schoolGuides.set('mid_school_02', {
      school_id: 'mid_school_02',
      school_name: '[가상] 하늘중학교 (모의 데이터)',
      published: false, // Testing "안내 준비 중" state
      verified_by: null,
      verified_at: null,
      guide_content: null,
      notice: '[개발용 가상 정보] 현재 담당 교직원이 학교별 전환 안내를 준비하고 있는 모의 상태입니다.',
    });

    // 3. Default Transition Groups (Clearly labeled mock groups)
    this.groups.set('group_elem_6_2', {
      id: 'group_elem_6_2',
      title: '[모의] 늘봄초 6학년 2반 중학교 진학 준비반',
      school_id: 'elem_school_01',
      period: 'ELEM_6_TERM_2',
      assignment_status: 'PRE_ASSIGNMENT', // 학교 배정 전
      assigned_middle_school_id: null,
      assigned_staff_ids: ['staff_01'],
      created_at: new Date('2026-09-01T00:00:00Z').toISOString(),
    });

    this.groups.set('group_mid_1_1', {
      id: 'group_mid_1_1',
      title: '[모의] 푸른중 1학년 1반 입학 적응반',
      school_id: 'mid_school_01',
      period: 'MID_1_TERM_1',
      assignment_status: 'POST_ASSIGNMENT', // 학교 배정 후
      assigned_middle_school_id: 'mid_school_01',
      assigned_staff_ids: ['staff_02'],
      created_at: new Date('2026-03-02T00:00:00Z').toISOString(),
    });

    // 4. Group Memberships
    this.memberships.set('group_elem_6_2:student_01', {
      group_id: 'group_elem_6_2',
      student_id: 'student_01',
      student_name: '[모의] 김민준',
      joined_at: new Date('2026-09-01T00:00:00Z').toISOString(),
    });
    this.memberships.set('group_elem_6_2:student_02', {
      group_id: 'group_elem_6_2',
      student_id: 'student_02',
      student_name: '[모의] 이서연',
      joined_at: new Date('2026-09-01T00:00:00Z').toISOString(),
    });
    this.memberships.set('group_mid_1_1:student_03', {
      group_id: 'group_mid_1_1',
      student_id: 'student_03',
      student_name: '[모의] 박도윤',
      joined_at: new Date('2026-03-02T00:00:00Z').toISOString(),
    });

    // 5. Default Activities (Mock transition activities)
    const defaultActivities = [
      // 초6 2학기 활동
      {
        id: 'act_daily_flow',
        period: 'ELEM_6_TERM_2',
        type: 'activity',
        title: '초등학교와 중학교의 하루 흐름 비교하기',
        description: '45분 수업과 10분 쉬는 시간, 점심시간과 7교시 수업을 미리 알아봅니다.',
        checklist_items: [
          { item_id: 'c1', label: '수업 시간이 40분에서 45분으로 길어지는 것 확인하기' },
          { item_id: 'c2', label: '과목마다 선생님이 교실로 들어오시는 차이점 이해하기' },
          { item_id: 'c3', label: '쉬는 시간 10분 동안 다음 시간 교과서 미리 꺼내두는 습관 알기' },
        ],
      },
      {
        id: 'act_timetable_room',
        period: 'ELEM_6_TERM_2',
        type: 'activity',
        title: '교실 이동과 시간표 확인 연습',
        description: '교과교실제와 특별실 이동 수업 방식을 알아보고 시간표 보는 법을 익힙니다.',
        checklist_items: [
          { item_id: 'c4', label: '과학실, 음악실, 미술실 등 특별실 이동 규칙 알아보기' },
          { item_id: 'c5', label: '요일별 시간표에서 교실 이동이 필요한 과목 찾아보기' },
        ],
      },
      {
        id: 'act_prep_checklist',
        period: 'ELEM_6_TERM_2',
        type: 'checklist',
        title: '스스로 준비하는 습관 체크리스트',
        description: '자기 전 가방 싸기와 과제 챙기기를 스스로 점검합니다.',
        checklist_items: [
          { item_id: 'c6', label: '저녁에 다음 날 시간표 확인하기' },
          { item_id: 'c7', label: '필요한 교과서와 공책을 스스로 가방에 넣기' },
          { item_id: 'c8', label: '필기구(연필, 지우개, 볼펜, 자) 챙기기' },
        ],
      },
      {
        id: 'act_question_prep',
        period: 'ELEM_6_TERM_2',
        type: 'question_activity',
        title: '중학교 생활 궁금한 점 카드 정리',
        description: '중학교 입학 전에 궁금하거나 걱정되는 점을 적어 담당 선생님께 안전하게 전달합니다.',
        checklist_items: [
          { item_id: 'c9', label: '궁금한 점 한 가지 생각해보기' },
          { item_id: 'c10', label: '안전한 질문 카드 작성하여 제출하기' },
        ],
      },
      // 중1 1학기 활동
      {
        id: 'act_first_week',
        period: 'MID_1_TERM_1',
        type: 'checklist',
        title: '첫 주와 학기 초 필수 적응 체크리스트',
        description: '새로운 학교 공간과 시간표에 적응하기 위한 필수 항목입니다.',
        checklist_items: [
          { item_id: 'm1', label: '내 사물함 번호와 비밀번호(열쇠) 확인하기' },
          { item_id: 'm2', label: '교무실, 보건실, 도서관, 급식실 위치 확인하기' },
          { item_id: 'm3', label: '학기 초 임시 시간표 확인하고 사진이나 메모 남기기' },
          { item_id: 'm4', label: '교복(생활복)과 실내화 단정하게 착용하기' },
        ],
      },
      {
        id: 'act_subject_study',
        period: 'MID_1_TERM_1',
        type: 'activity',
        title: '과목별 준비와 과제 관리 습관',
        description: '선생님별 과제 안내와 수행평가 일정을 메모하고 관리합니다.',
        checklist_items: [
          { item_id: 'm5', label: '과목별 유인물을 보관할 L자 화일이나 바인더 준비하기' },
          { item_id: 'm6', label: '선생님이 공지하신 과제 마감일 알림장에 바로 적기' },
        ],
      },
      {
        id: 'act_one_line_reflection',
        period: 'MID_1_TERM_1',
        type: 'reflection',
        title: '이번 주 학교생활 한 줄 성찰',
        description: '스스로 느낀 점이나 잘한 점을 간단히 기록합니다. (민감한 개인정보는 적지 마세요)',
        checklist_items: [
          { item_id: 'm7', label: '이번 주 내가 가장 잘 적응한 점 되돌아보기' },
          { item_id: 'm8', label: '한 줄 성찰 기록 작성하기' },
        ],
      },
    ];

    for (const act of defaultActivities) {
      this.activities.set(act.id, act);
    }
  }

  loadSeed(data) {
    if (data.groups) data.groups.forEach(g => this.groups.set(g.id, { ...g }));
    if (data.memberships) data.memberships.forEach(m => this.memberships.set(`${m.group_id}:${m.student_id}`, { ...m }));
    if (data.schoolGuides) data.schoolGuides.forEach(s => this.schoolGuides.set(s.school_id, { ...s }));
    if (data.commonGuide) this.commonGuide = { ...data.commonGuide };
    if (data.activities) data.activities.forEach(a => this.activities.set(a.id, { ...a }));
    if (data.progress) data.progress.forEach(p => this.progress.set(`${p.student_id}:${p.activity_id}`, { ...p }));
    if (data.helpRequests) data.helpRequests.forEach(h => this.helpRequests.set(h.id, { ...h }));
    if (data.reflections) data.reflections.forEach(r => this.reflections.set(r.id, { ...r }));
  }

  // --- Groups ---
  async createGroup(group) {
    this.groups.set(group.id, { ...group });
    return { ...group };
  }

  async getGroup(id) {
    const group = this.groups.get(id);
    return group ? { ...group } : null;
  }

  async listGroupsForStaff(staffId) {
    const res = [];
    for (const g of this.groups.values()) {
      if (g.assigned_staff_ids && g.assigned_staff_ids.includes(staffId)) {
        res.push({ ...g });
      }
    }
    return res;
  }

  async updateGroup(id, updates) {
    const group = this.groups.get(id);
    if (!group) return null;
    const updated = { ...group, ...updates };
    this.groups.set(id, updated);
    return { ...updated };
  }

  // --- Memberships ---
  async addMembership(membership) {
    const key = `${membership.group_id}:${membership.student_id}`;
    this.memberships.set(key, { ...membership });
    return { ...membership };
  }

  async getMembership(groupId, studentId) {
    const key = `${groupId}:${studentId}`;
    const m = this.memberships.get(key);
    return m ? { ...m } : null;
  }

  async removeMembership(groupId, studentId) {
    return this.memberships.delete(`${groupId}:${studentId}`);
  }

  async listMembershipsByGroup(groupId) {
    const res = [];
    for (const m of this.memberships.values()) {
      if (m.group_id === groupId) res.push({ ...m });
    }
    return res;
  }

  async getStudentGroup(studentId) {
    for (const m of this.memberships.values()) {
      if (m.student_id === studentId) {
        const group = this.groups.get(m.group_id);
        if (group) return { ...group };
      }
    }
    return null;
  }

  // --- Guides ---
  async getCommonGuide() {
    return this.commonGuide ? { ...this.commonGuide } : null;
  }

  async saveCommonGuide(guideData) {
    this.commonGuide = { ...guideData, updated_at: new Date().toISOString() };
    return { ...this.commonGuide };
  }

  async getSchoolGuide(schoolId) {
    const guide = this.schoolGuides.get(schoolId);
    return guide ? { ...guide } : null;
  }

  async saveSchoolGuide(schoolId, guideData) {
    const existing = this.schoolGuides.get(schoolId) || { school_id: schoolId };
    const saved = { ...existing, ...guideData };
    this.schoolGuides.set(schoolId, saved);
    return { ...saved };
  }

  async listPublishedSchoolGuides() {
    const res = [];
    for (const g of this.schoolGuides.values()) {
      if (g.published) res.push({ ...g });
    }
    return res;
  }

  // --- Activities ---
  async listActivitiesByPeriod(period) {
    const res = [];
    for (const a of this.activities.values()) {
      if (!period || a.period === period) res.push({ ...a });
    }
    return res;
  }

  async getActivity(id) {
    const a = this.activities.get(id);
    return a ? { ...a } : null;
  }

  async saveActivity(activity) {
    this.activities.set(activity.id, { ...activity });
    return { ...activity };
  }

  // --- Progress ---
  async getProgress(studentId, activityId) {
    const key = `${studentId}:${activityId}`;
    const p = this.progress.get(key);
    return p ? { ...p } : null;
  }

  async saveProgress(progressData) {
    const key = `${progressData.student_id}:${progressData.activity_id}`;
    const existing = this.progress.get(key) || {};
    const updated = {
      ...existing,
      ...progressData,
      updated_at: new Date().toISOString(),
    };
    this.progress.set(key, updated);
    return { ...updated };
  }

  async listProgressForStudent(studentId) {
    const res = [];
    for (const p of this.progress.values()) {
      if (p.student_id === studentId) res.push({ ...p });
    }
    return res;
  }

  async listProgressForGroup(groupId) {
    const studentIds = new Set();
    for (const m of this.memberships.values()) {
      if (m.group_id === groupId) studentIds.add(m.student_id);
    }
    const res = [];
    for (const p of this.progress.values()) {
      if (studentIds.has(p.student_id)) res.push({ ...p });
    }
    return res;
  }

  // --- Help Requests ---
  async createHelpRequest(request) {
    const id = request.id || `hr_${Date.now()}_${Math.random().toString(36).substring(2, 7)}`;
    const saved = {
      ...request,
      id,
      status: request.status || 'pending',
      staff_response: request.staff_response || null,
      created_at: new Date().toISOString(),
    };
    this.helpRequests.set(id, saved);
    return { ...saved };
  }

  async getHelpRequest(id) {
    const req = this.helpRequests.get(id);
    return req ? { ...req } : null;
  }

  async listHelpRequestsForStudent(studentId) {
    const res = [];
    for (const r of this.helpRequests.values()) {
      if (r.student_id === studentId) res.push({ ...r });
    }
    return res.sort((a, b) => new Date(b.created_at) - new Date(a.created_at));
  }

  async listHelpRequestsForGroup(groupId) {
    const res = [];
    for (const r of this.helpRequests.values()) {
      if (r.group_id === groupId) res.push({ ...r });
    }
    return res.sort((a, b) => new Date(b.created_at) - new Date(a.created_at));
  }

  async updateHelpRequest(id, updates) {
    const req = this.helpRequests.get(id);
    if (!req) return null;
    const updated = {
      ...req,
      ...updates,
      updated_at: new Date().toISOString(),
    };
    this.helpRequests.set(id, updated);
    return { ...updated };
  }

  // --- Reflections ---
  async createReflection(reflection) {
    const id = reflection.id || `refl_${Date.now()}_${Math.random().toString(36).substring(2, 7)}`;
    const saved = {
      ...reflection,
      id,
      created_at: new Date().toISOString(),
    };
    this.reflections.set(id, saved);
    return { ...saved };
  }

  async listReflectionsForStudent(studentId) {
    const res = [];
    for (const r of this.reflections.values()) {
      if (r.student_id === studentId) res.push({ ...r });
    }
    return res.sort((a, b) => new Date(b.created_at) - new Date(a.created_at));
  }

  async listReflectionsForGroup(groupId) {
    const res = [];
    for (const r of this.reflections.values()) {
      if (r.group_id === groupId) res.push({ ...r });
    }
    return res.sort((a, b) => new Date(b.created_at) - new Date(a.created_at));
  }
}

module.exports = {
  InMemoryStorageAdapter,
};
