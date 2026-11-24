'use strict';
// Cloud-only navigation entry for the app launcher. The launcher page re-reads
// the same `__session` cookie, so this link never carries identity in the URL.
// Loaded after the LAN modules, like the other cloud UI extensions.
(() => {
  if (typeof studentNavGroups !== 'function') return;

  const APP_DESCRIPTION = '학교에서 함께 쓰는 다른 앱 열기';
  const appItem = () => ({ href: '/apps.html', label: '앱 목록', description: APP_DESCRIPTION });
  // Teachers reach the app list from the external links and apps screen (cloud-external-links-ui.js),
  // not from a menu item of their own.

  // Students keep a small group of their own.
  function addStudentAppGroup(groups) {
    if (!Array.isArray(groups) || groups.some(group => group && group.id === 'apps')) {
      return groups;
    }
    groups.push({ id: 'apps', label: '앱', items: [appItem()] });
    return groups;
  }

  const baseStudentNav = studentNavGroups;
  studentNavGroups = function appLauncherStudentNav() {
    return addStudentAppGroup(baseStudentNav());
  };
})();
