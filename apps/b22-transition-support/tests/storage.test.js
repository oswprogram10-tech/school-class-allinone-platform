/**
 * Unit Tests for Storage Adapters
 */

const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const { UnconfiguredStorageAdapter } = require('../src/storage/storage-interface');
const { InMemoryStorageAdapter } = require('../src/storage/in-memory-storage');
const { JsonFileStorageAdapter } = require('../src/storage/json-file-storage');

test('UnconfiguredStorageAdapter fails closed on all storage operations in production mode', async () => {
  const unconfigured = new UnconfiguredStorageAdapter();
  await assert.rejects(() => unconfigured.createGroup({ id: '1' }), /STORAGE_UNCONFIGURED/);
  await assert.rejects(() => unconfigured.getGroup('1'), /STORAGE_UNCONFIGURED/);
  await assert.rejects(() => unconfigured.listGroupsForStaff('staff_01'), /STORAGE_UNCONFIGURED/);
  await assert.rejects(() => unconfigured.addMembership({}), /STORAGE_UNCONFIGURED/);
  await assert.rejects(() => unconfigured.getSchoolGuide('mid_01'), /STORAGE_UNCONFIGURED/);
  await assert.rejects(() => unconfigured.saveProgress({}), /STORAGE_UNCONFIGURED/);
  await assert.rejects(() => unconfigured.createHelpRequest({}), /STORAGE_UNCONFIGURED/);
  await assert.rejects(() => unconfigured.createReflection({}), /STORAGE_UNCONFIGURED/);
});

test('InMemoryStorageAdapter performs CRUD correctly across all entities', async () => {
  const storage = new InMemoryStorageAdapter();

  // Test groups
  const group = await storage.createGroup({
    id: 'grp_test_01',
    title: '[모의] 테스트 그룹',
    school_id: 'elem_01',
    period: 'ELEM_6_TERM_2',
    assignment_status: 'PRE_ASSIGNMENT',
    assigned_staff_ids: ['staff_01'],
  });
  assert.strictEqual(group.id, 'grp_test_01');

  const fetchedGroup = await storage.getGroup('grp_test_01');
  assert.strictEqual(fetchedGroup.title, '[모의] 테스트 그룹');

  const staffGroups = await storage.listGroupsForStaff('staff_01');
  assert.ok(staffGroups.some(g => g.id === 'grp_test_01'));

  // Test memberships
  await storage.addMembership({
    group_id: 'grp_test_01',
    student_id: 'student_99',
    student_name: '[모의] 테스트학생',
  });
  const members = await storage.listMembershipsByGroup('grp_test_01');
  assert.strictEqual(members.length, 1);
  assert.strictEqual(members[0].student_id, 'student_99');

  const studentGroup = await storage.getStudentGroup('student_99');
  assert.strictEqual(studentGroup.id, 'grp_test_01');

  // Test school guide
  await storage.saveSchoolGuide('mid_test_01', {
    school_name: '[가상] 테스트중학교',
    published: true,
    verified_by: '교무부장',
    verified_at: new Date().toISOString(),
  });
  const guide = await storage.getSchoolGuide('mid_test_01');
  assert.strictEqual(guide.school_name, '[가상] 테스트중학교');
  assert.strictEqual(guide.published, true);

  // Test progress saving
  await storage.saveProgress({
    student_id: 'student_99',
    activity_id: 'act_daily_flow',
    checked_items: ['c1', 'c2'],
  });
  const prog = await storage.getProgress('student_99', 'act_daily_flow');
  assert.deepStrictEqual(prog.checked_items, ['c1', 'c2']);

  // Test help requests
  const help = await storage.createHelpRequest({
    student_id: 'student_99',
    student_name: '[모의] 테스트학생',
    group_id: 'grp_test_01',
    title: '질문입니다',
    content: '수업 시간 질문',
  });
  assert.strictEqual(help.status, 'pending');

  await storage.updateHelpRequest(help.id, {
    status: 'resolved',
    staff_response: '답변 내용',
  });
  const updatedHelp = await storage.getHelpRequest(help.id);
  assert.strictEqual(updatedHelp.status, 'resolved');
  assert.strictEqual(updatedHelp.staff_response, '답변 내용');
});

test('JsonFileStorageAdapter is forbidden in production environment and permitted only in development mode', async () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'b22-test-'));
  const filePath = path.join(tmpDir, 'test-store.json');

  try {
    // 1. In production mode (default), constructing JsonFileStorageAdapter must throw
    assert.throws(
      () => new JsonFileStorageAdapter(filePath, { env: 'production' }),
      /CONFIG_ERROR: JsonFileStorageAdapter는 개발 환경\(B22_ENV=development\)에서만 사용 가능합니다/
    );

    // 2. In development mode, it succeeds and persists data server-side
    const fileStorage1 = new JsonFileStorageAdapter(filePath, { env: 'development' });
    await fileStorage1.createGroup({
      id: 'grp_persisted',
      title: '영속화 테스트 그룹',
      school_id: 'elem_01',
      period: 'ELEM_6_TERM_2',
      assignment_status: 'PRE_ASSIGNMENT',
      assigned_staff_ids: ['staff_01'],
    });

    assert.ok(fs.existsSync(filePath), 'JSON file must exist on disk');

    // Create a new instance pointing to the same file to verify reload
    const fileStorage2 = new JsonFileStorageAdapter(filePath, { env: 'development' });
    const reloaded = await fileStorage2.getGroup('grp_persisted');
    assert.ok(reloaded);
    assert.strictEqual(reloaded.title, '영속화 테스트 그룹');
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});
