'use strict';
// Cloud-only navigation entry for the app launcher. The launcher page re-reads
// the same `__session` cookie, so this link never carries identity in the URL.
// Loaded after the LAN modules, like the other cloud UI extensions.
(() => {
  if (typeof teacherNavGroups !== 'function' || typeof studentNavGroups !== 'function') return;

  const APP_DESCRIPTION = '학교에서 함께 쓰는 다른 앱 열기';
  const appItem = () => ({ href: '/apps.html', label: '앱 목록', description: APP_DESCRIPTION });
  const hasAppLink = group => Array.isArray(group && group.items) && group.items.some(item => item && item.href === '/apps.html');

  // Teachers get the link at the end of 수업 자료; there is no separate menu group.
  function addTeacherAppLink(groups) {
    if (!Array.isArray(groups) || groups.some(hasAppLink)) return groups;
    const prepare = groups.find(group => group && group.id === 'prepare' && Array.isArray(group.items));
    if (prepare) prepare.items.push(appItem());
    return groups;
  }

  // Students keep a small group of their own.
  function addStudentAppGroup(groups) {
    if (!Array.isArray(groups) || groups.some(group => group && group.id === 'apps')) {
      return groups;
    }
    groups.push({ id: 'apps', label: '앱', items: [appItem()] });
    return groups;
  }

  const baseTeacherNav = teacherNavGroups;
  teacherNavGroups = function appLauncherTeacherNav() {
    return addTeacherAppLink(baseTeacherNav());
  };

  const baseStudentNav = studentNavGroups;
  studentNavGroups = function appLauncherStudentNav() {
    return addStudentAppGroup(baseStudentNav());
  };
})();
