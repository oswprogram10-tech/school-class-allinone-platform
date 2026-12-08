/**
 * Unit Tests for Transition Service Domain Logic & Safeguards
 */

const test = require('node:test');
const assert = require('node:assert');
const { InMemoryStorageAdapter } = require('../src/storage/in-memory-storage');
const { TransitionService } = require('../src/domain/transition-service');

test('Student context is derived strictly from server membership, rejecting unassigned students', async () => {
  const storage = new InMemoryStorageAdapter();
  const service = new TransitionService(storage);

  const unassignedStudent = { id: 'student_unassigned', name: '미배정학생', role: 'student' };
  const context = await service.getStudentContext(unassignedStudent);
  assert.strictEqual(context.has_group, false);
  assert.match(context.message, /배정된 전환 지원 그룹이 없습니다/);

  // Student dashboard for unassigned student
  const dashboard = await service.getStudentDashboard(unassignedStudent);
  assert.strictEqual(dashboard.has_group, false);
  assert.strictEqual(dashboard.activities.length, 0);
});

test('Student checklist toggle works and prevents out-of-period activity tampering', async () => {
  const storage = new InMemoryStorageAdapter();
  const service = new TransitionService(storage);

  const student01 = { id: 'student_01', name: '김민준', role: 'student' }; // in ELEM_6_TERM_2

  // Check valid item for ELEM_6_TERM_2
  const updated1 = await service.toggleChecklistItem(student01, 'act_daily_flow', 'c1', true);
  assert.ok(updated1.checked_items.includes('c1'));

  // Toggle off
  const updated2 = await service.toggleChecklistItem(student01, 'act_daily_flow', 'c1', false);
  assert.ok(!updated2.checked_items.includes('c1'));

  // Try checking an activity from MID_1_TERM_1 (should be forbidden)
  await assert.rejects(
    () => service.toggleChecklistItem(student01, 'act_first_week', 'm1', true),
    /Activity period does not match student transition period/
  );
});

test('Sensitive PII in student reflection is detected and strictly rejected', async () => {
  const storage = new InMemoryStorageAdapter();
  const service = new TransitionService(storage);

  const student01 = { id: 'student_01', name: '김민준', role: 'student' };

  // 1. Text with Resident Registration Number
  await assert.rejects(
    () => service.submitReflection(student01, 'act_daily_flow', '제 주민번호는 123456-1234567 입니다.'),
    /민감한 개인정보\(주민등록번호 형태의 숫자\)가 감지되었습니다/
  );

  // 2. Text with Phone Number
  await assert.rejects(
    () => service.submitReflection(student01, 'act_daily_flow', '연락처는 010-1234-5678 입니다.'),
    /민감한 개인정보\(전화번호\)가 감지되었습니다/
  );

  // 3. Normal educational reflection succeeds
  const saved = await service.submitReflection(
    student01,
    'act_daily_flow',
    '전날 밤 시간표를 보고 교과서와 공책을 스스로 챙기는 연습을 했다.'
  );
  assert.ok(saved.id);
  assert.strictEqual(saved.student_id, 'student_01');
  assert.strictEqual(saved.content, '전날 밤 시간표를 보고 교과서와 공책을 스스로 챙기는 연습을 했다.');
});

test('Safe help request is routed to group staff and rejects PII', async () => {
  const storage = new InMemoryStorageAdapter();
  const service = new TransitionService(storage);

  const student01 = { id: 'student_01', name: '김민준', role: 'student' };

  // PII in question content rejected
  await assert.rejects(
    () => service.submitHelpRequest(student01, {
      category: 'GENERAL_QUESTION',
      title: '질문',
      content: '제 번호는 010-9876-5432 인데 문자 주세요.',
    }),
    /민감한 개인정보\(전화번호\)가 감지되었습니다/
  );

  // Normal safe question succeeds
  const help = await service.submitHelpRequest(student01, {
    category: 'TIMETABLE',
    title: '45분 수업 쉬는 시간',
    content: '쉬는 시간 10분 동안 다음 교실로 이동하기에 시간이 충분한가요?',
  });
  assert.ok(help.id);
  assert.strictEqual(help.status, 'pending');

  // Assigned staff responds
  const staff01 = { id: 'staff_01', name: '강선생', role: 'staff' };
  const responded = await service.respondToHelpRequest(
    staff01,
    help.id,
    '교실 이동 동선이 가깝게 배치되어 10분이면 충분합니다. 미리 챙겨두면 더 여유롭습니다.'
  );
  assert.strictEqual(responded.status, 'resolved');
  assert.strictEqual(responded.responded_by, '강선생');
  assert.ok(responded.responded_at);
});

test('Anti-competition safeguard: Group progress overview contains NO rankings and NO scores', async () => {
  const storage = new InMemoryStorageAdapter();
  const service = new TransitionService(storage);
  const staff01 = { id: 'staff_01', name: '강선생', role: 'staff' };

  const progressOverview = await service.getGroupProgressOverview(staff01, 'group_elem_6_2');
  assert.strictEqual(progressOverview.group_id, 'group_elem_6_2');
  assert.strictEqual(progressOverview.total_students, 2);

  // Check each student entry
  for (const st of progressOverview.students) {
    assert.strictEqual(st.rank, undefined, 'Must not contain rank field');
    assert.strictEqual(st.score, undefined, 'Must not contain score field');
    assert.strictEqual(st.grade, undefined, 'Must not contain grade field');
    assert.strictEqual(st.diagnosis, undefined, 'Must not contain diagnosis field');
    assert.ok(typeof st.completed_checklist_count === 'number');
    assert.ok(typeof st.total_checklist_count === 'number');
  }
});

test('Cross-group and cross-school isolation boundaries are enforced', async () => {
  const storage = new InMemoryStorageAdapter();
  const service = new TransitionService(storage);

  const staff01 = { id: 'staff_01', name: '강선생', role: 'staff' }; // assigned to group_elem_6_2 only
  const staff02 = { id: 'staff_02', name: '윤선생', role: 'staff' }; // assigned to group_mid_1_1 only

  // staff01 cannot view progress or help requests of group_mid_1_1
  await assert.rejects(
    () => service.getGroupProgressOverview(staff01, 'group_mid_1_1'),
    /Staff member 'staff_01' is not assigned to group 'group_mid_1_1'/
  );

  // staff02 cannot respond to help requests in group_elem_6_2
  const student01 = { id: 'student_01', name: '김민준', role: 'student' };
  const req = await service.submitHelpRequest(student01, {
    category: 'SUPPLIES',
    title: '준비물 질문',
    content: '실내화 주머니가 필요한가요?',
  });
  await assert.rejects(
    () => service.respondToHelpRequest(staff02, req.id, '타 그룹 교직원의 답변 시도'),
    /Staff member 'staff_02' is not assigned to group/
  );
});

test('School Liaison verification: Only designated liaison can draft and publish school guide', async () => {
  const storage = new InMemoryStorageAdapter();
  const service = new TransitionService(storage);

  const liaison01 = { id: 'liaison_mid01', name: '정담당', role: 'school_liaison', school_id: 'mid_school_01' };
  const liaison02 = { id: 'liaison_mid02', name: '최담당', role: 'school_liaison', school_id: 'mid_school_02' };
  const normalStaff = { id: 'staff_01', name: '강선생', role: 'staff', school_id: 'elem_school_01' };

  // 1. Normal staff cannot publish school guide
  await assert.rejects(
    () => service.publishSchoolGuide(normalStaff, 'mid_school_01', { school_name: '푸른중' }),
    /User is not the designated transition liaison/
  );

  // 2. Liaison of school 02 cannot publish school guide for school 01
  await assert.rejects(
    () => service.publishSchoolGuide(liaison02, 'mid_school_01', { school_name: '푸른중' }),
    /User is not the designated transition liaison for school 'mid_school_01'/
  );

  // 3. Designated liaison publishes school guide successfully with verification stamp
  const published = await service.publishSchoolGuide(liaison01, 'mid_school_01', {
    school_name: '푸른중학교',
    guide_content: {
      daily_schedule: '등교: 08:40 / 하교: 15:30',
      supplies_info: '실내화, 개인 물병, 필기구',
    },
    notice: '새 학기 준비 철저',
  });

  assert.strictEqual(published.published, true);
  assert.strictEqual(published.verified_by, '정담당 (mid_school_01)');
  assert.ok(published.verified_at);
});

test('Privacy guard blocks e-mail, landline, account numbers and home addresses but not everyday numbers', async () => {
  const service = new TransitionService(new InMemoryStorageAdapter());
  const blocked = [
    ['집 전화는 02-123-4567 이에요.', '전화번호'],
    ['031 1234 5678로 연락 주세요.', '전화번호'],
    ['메일은 kid.test@example.com 입니다.', '전자우편 주소'],
    ['엄마 계좌 110-123-456789로 보내요.', '계좌번호'],
    ['통장 번호는 100212345678 예요.', '계좌번호'],
    ['우리 집은 햇살아파트 101동 1203호예요.', '집 주소'],
    ['할머니 댁은 123-4번지입니다.', '집 주소'],
    ['학교 앞 중앙로12번길로 와요.', '집 주소'],
  ];
  for (const [text, reason] of blocked) {
    assert.deepStrictEqual(service._detectSensitivePII(text), { hasSensitive: true, reason }, text);
  }
  const allowed = [
    '2026-12-09에 중학교 설명회를 들었어요.',
    '축구 시합에서 3-2로 이겼어요.',
    '6학년 2반 3번이고 수학 시험은 100점이었어요.',
    '10:30에 쉬는 시간이 끝나요.',
    '1동에서 2동으로 이동해서 3층 과학실에 갔어요.',
    '학교 가는 길 3번째 신호등에서 기다렸어요.',
  ];
  for (const text of allowed) {
    assert.deepStrictEqual(service._detectSensitivePII(text), { hasSensitive: false }, text);
  }
});

test('Help request title is also checked for personal details', async () => {
  const service = new TransitionService(new InMemoryStorageAdapter());
  const student01 = { id: 'student_01', name: '김민준', role: 'student' };
  await assert.rejects(
    () => service.submitHelpRequest(student01, {
      category: 'GENERAL_QUESTION',
      title: '010-2222-3333으로 연락 주세요',
      content: '쉬는 시간이 궁금해요.',
    }),
    /민감한 개인정보\(전화번호\)가 감지되었습니다/
  );
});
