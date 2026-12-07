'use strict';
/*
 * Teacher header fit. Above 1100px the menu bar sits in the middle grid column between the logo and the
 * right-hand buttons (학생 QR, theme switch, name, 로그아웃). That column can be narrower than the menu, and the
 * overflow is visible on purpose (the sub menus hang out of it), so the last item ("설정") used to slide under
 * the student QR button on work screens from about 1180px to 1440px wide.
 *
 * This measures the menu instead of guessing a width, so a longer name or a larger text size is covered too:
 *   1. it fits                → nothing changes;
 *   2. it does not fit        → .thdr-tight on .header-inner hides "교사 배움터" beside the logo;
 *   3. it still does not fit  → .thdr-wrap puts the menu on its own row, as essay.css does at 1100px and below.
 * When the menu is already on its own row (1100px and below, the phone strip that scrolls on purpose) it does nothing.
 * The rules are in essay.css next to the 1100px teacher rule ("Header fit"). Teacher page only.
 */
(function () {
  const STEPS = ['thdr-tight', 'thdr-wrap'];
  let header = null, nav = null, ro = null, queued = 0;

  /** True when the menu's items are wider than the room it was given (1px of rounding allowed). */
  function overflows(menu) {
    return menu.scrollWidth > menu.clientWidth + 1;
  }

  /** The menu already has a row of its own (the 1100px rule or the phone strip): nothing to fit. */
  function ownRow(menu) {
    return getComputedStyle(menu).gridRowStart === '2';
  }

  /** Apply the smallest step that makes the menu fit; returns the step used ('' when none was needed). */
  function fit() {
    queued = 0;
    if (!header || !header.isConnected || !nav || !nav.isConnected) { find(); if (!header || !nav) return ''; }
    STEPS.forEach(c => header.classList.remove(c));
    if (!nav.getClientRects().length || ownRow(nav) || !overflows(nav)) return '';
    for (const step of STEPS) {
      header.classList.add(step);
      if (ownRow(nav) || !overflows(nav)) return step;
    }
    return STEPS[STEPS.length - 1];
  }
  const queue = () => { if (!queued) queued = requestAnimationFrame(fit); };

  function find() {
    header = document.querySelector('.app-header .header-inner');
    nav = header && (header.querySelector('#primary-nav') || header.querySelector('.primary-nav'));
    if (!header || !nav || !ro) return;
    ro.disconnect();
    [header, nav, header.querySelector('.brand'), header.querySelector('.header-user')].forEach(n => n && ro.observe(n));
  }

  function start() {
    const body = document.body;
    if (!body || body.getAttribute('data-role') !== 'teacher') return false;
    if (typeof ResizeObserver === 'function') ro = new ResizeObserver(queue);
    find();
    // menu items are drawn after sign-in, and the screen classes change between the dashboard and the work screens
    new MutationObserver(queue).observe(body, { attributes: true, attributeFilter: ['class'] });
    if (nav) new MutationObserver(queue).observe(nav, { childList: true, subtree: true, characterData: true });
    const user = header && header.querySelector('.header-user');
    if (user) new MutationObserver(queue).observe(user, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['hidden'] });
    window.addEventListener('resize', queue);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(queue).catch(() => {});
    queue();
    return true;
  }

  window.TeacherHeaderFit = { fit, overflows, STEPS };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, { once: true });
  else start();
})();
