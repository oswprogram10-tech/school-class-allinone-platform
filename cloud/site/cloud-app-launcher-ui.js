'use strict';
// Cloud-only navigation entry for the B21/B22 app launcher. The launcher page
// re-reads the same `__session` cookie, so this link never carries identity in
// the URL. Loaded after the LAN modules, like the other cloud UI extensions.
(() => {
  if (typeof teacherNavGroups !== 'function' || typeof studentNavGroups !== 'function') return;

  function addAppGroup(groups) {
    if (!Array.isArray(groups) || groups.some(group => group && group.id === 'apps')) {
      return groups;
    }
    groups.push({
      id: 'apps',
      label: '앱',
      items: [{
        href: '/apps.html',
        label: '앱 목록',
        description: 'B21 학교 운영·B22 중학교 전환 지원 앱 진입과 준비 상태'
      }]
    });
    return groups;
  }

  const baseTeacherNav = teacherNavGroups;
  teacherNavGroups = function appLauncherTeacherNav() {
    return addAppGroup(baseTeacherNav());
  };

  const baseStudentNav = studentNavGroups;
  studentNavGroups = function appLauncherStudentNav() {
    return addAppGroup(baseStudentNav());
  };
})();
