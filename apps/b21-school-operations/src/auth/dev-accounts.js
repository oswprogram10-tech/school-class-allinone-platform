// 개발 환경 전용 합성 계정. 실제 학교·교직원 명부가 아니며, 운영 모드에서는
// createDevAuth 자체가 만들어지지 않는다.
const schools = Object.freeze({
  alpha: Object.freeze({ id: 'school-alpha', name: '알파초등학교 (합성)' }),
  beta: Object.freeze({ id: 'school-beta', name: '베타초등학교 (합성)' })
});

function account(id, name, role, list) {
  return Object.freeze({
    id,
    name,
    role,
    schools: Object.freeze(list)
  });
}

export const DEV_ACCOUNTS = Object.freeze([
  account('admin.alpha', '알파초 관리자 (합성)', 'school_admin', [schools.alpha]),
  account('admin.beta', '베타초 관리자 (합성)', 'school_admin', [schools.beta]),
  account('admin.multi', '두 학교 관리자 (합성)', 'school_admin', [schools.alpha, schools.beta]),
  account('staff.alpha', '알파초 교직원 (합성)', 'staff', [schools.alpha]),
  account('staff.delegated', '알파초 열람 위임 교직원 (합성)', 'staff', [schools.alpha])
]);

export function findDevAccount(accountId) {
  const id = String(accountId || '').trim();
  return DEV_ACCOUNTS.find(item => item.id === id) || null;
}
