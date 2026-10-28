/**
 * Unit Tests for Transition Periods and Guide Logic
 */

const test = require('node:test');
const assert = require('node:assert');
const {
  PERIODS,
  ASSIGNMENT_STATUS,
  isValidPeriod,
  isValidAssignmentStatus,
} = require('../src/domain/periods');
const { InMemoryStorageAdapter } = require('../src/storage/in-memory-storage');
const { TransitionService } = require('../src/domain/transition-service');

test('Transition period boundaries are strictly limited to 초6 2학기 and 중1 1학기', () => {
  assert.strictEqual(isValidPeriod('ELEM_6_TERM_2'), true);
  assert.strictEqual(isValidPeriod('MID_1_TERM_1'), true);

  // Strict exclusion of high school / college career guidance
  assert.strictEqual(isValidPeriod('HIGH_1_TERM_1'), false);
  assert.strictEqual(isValidPeriod('CAREER_COLLEGE'), false);
  assert.strictEqual(isValidPeriod('ELEM_5_TERM_1'), false);

  assert.strictEqual(isValidAssignmentStatus('PRE_ASSIGNMENT'), true);
  assert.strictEqual(isValidAssignmentStatus('POST_ASSIGNMENT'), true);
  assert.strictEqual(isValidAssignmentStatus('UNKNOWN_STATUS'), false);
});

test('Student dashboard returns neutral common guide during pre-assignment phase', async () => {
  const storage = new InMemoryStorageAdapter();
  const service = new TransitionService(storage);

  const student01 = { id: 'student_01', name: '[모의] 김민준', role: 'student' };
  const dashboard = await service.getStudentDashboard(student01);

  assert.strictEqual(dashboard.has_group, true);
  assert.strictEqual(dashboard.group.period, 'ELEM_6_TERM_2');
  assert.strictEqual(dashboard.group.assignment_status, 'PRE_ASSIGNMENT');

  // Verify guide status is pre-assignment neutral
  assert.strictEqual(dashboard.guide_status.mode, 'PRE_ASSIGNMENT');
  assert.strictEqual(dashboard.guide_status.school_guide, null);
  assert.ok(dashboard.guide_status.common_guide);
  assert.ok(dashboard.guide_status.common_guide.sections.length > 0);
});

test('Student dashboard returns verified school guide post-assignment, or preparing status if unverified', async () => {
  const storage = new InMemoryStorageAdapter();
  const service = new TransitionService(storage);

  // student_03 is in group_mid_1_1, assigned to mid_school_01 (푸른중학교, verified & published)
  const student03 = { id: 'student_03', name: '[모의] 박도윤', role: 'student' };
  const dashboard = await service.getStudentDashboard(student03);

  assert.strictEqual(dashboard.has_group, true);
  assert.strictEqual(dashboard.group.period, 'MID_1_TERM_1');
  assert.strictEqual(dashboard.group.assignment_status, 'POST_ASSIGNMENT');

  // Guide status must be POST_ASSIGNMENT with verified metadata
  assert.strictEqual(dashboard.guide_status.mode, 'POST_ASSIGNMENT');
  assert.ok(dashboard.guide_status.school_guide);
  assert.strictEqual(dashboard.guide_status.school_guide.school_name, '[가상] 푸른중학교 (모의 데이터)');
  assert.strictEqual(dashboard.guide_status.verified_by, '정담당 (푸른중학교 모의 연구교무기획부)');
  assert.ok(dashboard.guide_status.verified_at);

  // Now switch target school to mid_school_02 (which is published: false)
  await storage.updateGroup('group_mid_1_1', {
    assigned_middle_school_id: 'mid_school_02',
  });

  const dashboardPreparing = await service.getStudentDashboard(student03);
  assert.strictEqual(dashboardPreparing.guide_status.mode, 'POST_ASSIGNMENT_PREPARING');
  assert.strictEqual(dashboardPreparing.guide_status.school_guide, null);
  assert.strictEqual(dashboardPreparing.guide_status.verified_by, null);
  assert.ok(dashboardPreparing.guide_status.common_guide, 'Fallback common guide must still be available');
});
