/**
 * 세션의 활성 학교와 역할만으로 권한을 계산한다.
 * - school_admin: 활성 학교의 일정·급식을 읽고 쓸 수 있다.
 * - staff: 활성 학교에 명시적 열람 위임(grants)이 있을 때만 읽을 수 있고,
 *   쓰기는 항상 불가능하다.
 * - 그 외 역할(학생·보호자 등)은 이 앱에서 허용하지 않는다.
 */
export async function accessFor(store, session) {
  const schoolId = session?.activeSchoolId;
  const schoolIds = Array.isArray(session?.schoolIds) ? session.schoolIds : [];
  if (!schoolId || !schoolIds.includes(schoolId)) {
    return { schoolId: '', canRead: false, canWrite: false, reason: 'SCHOOL_SCOPE_INVALID' };
  }
  if (session.role === 'school_admin') {
    return { schoolId, canRead: true, canWrite: true, reason: '' };
  }
  if (session.role === 'staff') {
    const granted = await store.hasStaffGrant(schoolId, session.userId);
    return {
      schoolId,
      canRead: granted,
      canWrite: false,
      reason: granted ? '' : 'STAFF_NOT_DELEGATED'
    };
  }
  return { schoolId, canRead: false, canWrite: false, reason: 'ROLE_NOT_ALLOWED' };
}
