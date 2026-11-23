'use strict';
// Presentation only. API authorization remains in cloud-games.js and the server.
(() => {
  const panels = [...document.querySelectorAll('[data-console-panel]')];
  const body = document.body;
  const titles = {
    operation: ['수업 운영', '학급을 선택하고 게임 방을 바로 운영해요.'],
    explore: ['전체 게임', '수업에 맞는 게임을 검색하고 살펴보세요.'],
    library: ['전체 게임', '내 게임만 모아 보고 관리해요.'],
    manage: ['공유·관리', '게임 자료를 공유하거나 제작한 게임을 제출해요.']
  };
  /* GMCOLLAGE address rules: none and #operation = the corridor, #explore and #all = the collage, #library = the collage with "내 게임만",
     #manage = the share and management page. An old link to anything inside a panel (#share, #server-submissions, ...) opens the panel that holds it. */
  const ADDRESS = { operation: 'operation', explore: 'explore', all: 'explore', library: 'library', manage: 'manage' };
  const mq = query => (window.matchMedia ? window.matchMedia(query) : { matches: false });
  /* The high contrast screens show the plain lists (three groups + my games) instead of the collage. */
  const listMode = () => body.classList.contains('theme-high-contrast') || mq('(forced-colors: active)').matches;
  let currentTab = 'operation';
  function applyView(name) {
    const light = name !== 'operation';
    const list = listMode();
    for (const panel of panels) {
      const id = panel.dataset.consolePanel;
      let show = id === name;
      if (name === 'library' && id === 'explore') show = true;                    // the library is the collage plus "내 게임만"
      if (list && (name === 'explore' || name === 'library') && id === 'library') show = true;
      if (!list && id === 'library') show = false;
      panel.hidden = !show;
    }
    body.dataset.gmView = name;
    body.classList.toggle('gm-light', light);
    body.classList.toggle('gm-list', light && list);
    body.classList.toggle('gm-collage', light && !list && name !== 'manage');
    const bar = document.getElementById('gm-bar');
    if (bar) bar.hidden = !light;
  }
  function address(name) { return name === 'operation' ? '#operation' : '#' + name; }
  function activate(name, updateHash = false) {
    if (!Object.hasOwn(titles, name)) name = 'operation';
    const previous = currentTab;
    currentTab = name;
    applyView(name);
    document.getElementById('console-title').textContent = titles[name][0];
    document.getElementById('console-subtitle').textContent = titles[name][1];
    if (updateHash && location.hash !== address(name)) { history.pushState(null, '', location.pathname + location.search + address(name)); seenHash = location.hash; }
    // GMHALL: the corridor (games-hall.js) listens to this to know when the operation tab is entered or left.
    try { document.dispatchEvent(new CustomEvent('gameconsole:tab', { detail: { name, previous } })); } catch { /* no CustomEvent: the view is already switched */ }
  }
  function viewFromHash() {
    let id = '';
    try { id = decodeURIComponent(location.hash.slice(1)); } catch {}
    if (Object.hasOwn(ADDRESS, id)) return ADDRESS[id];
    const target = id ? document.getElementById(id) : null;
    const panel = target?.closest('[data-console-panel]');
    return panel?.dataset.consolePanel || 'operation';
  }
  let seenHash = null;
  function fromHash() {
    if (seenHash === location.hash) return;                    // going back fires popstate and hashchange: the first one is enough
    seenHash = location.hash;
    const name = viewFromHash();
    // GMDOOR: back / forward / a link between the corridor and the collage play the door transition (it switches the view itself at the end).
    if (window.GamesDoor && window.GamesDoor.interceptTab && window.GamesDoor.interceptTab(name, currentTab)) return;
    activate(name);
    let id = '';
    try { id = decodeURIComponent(location.hash.slice(1)); } catch {}
    const target = id && !Object.hasOwn(ADDRESS, id) ? document.getElementById(id) : null;
    if (target && name !== 'operation') setTimeout(() => target.scrollIntoView({ block: 'start' }), 0);
    else if (name === 'library' && listMode()) setTimeout(() => document.getElementById('panel-library')?.scrollIntoView({ block: 'start' }), 0);
  }
  function closeRoom() {
    const dialog = document.getElementById('game-room-dialog');
    if (dialog.open && typeof dialog.close === 'function') dialog.close();
    else dialog.removeAttribute('open');
  }
  document.querySelectorAll('[data-close-dialog]').forEach(button => button.addEventListener('click', closeRoom));
  document.getElementById('notice-dismiss').addEventListener('click', () => {
    document.getElementById('notice').textContent = '';
    document.getElementById('console-feedback').hidden = true;
  });
  const roomDialog = document.getElementById('game-room-dialog');
  roomDialog.addEventListener('click', event => {
    if (event.target !== roomDialog) return;
    const rect = roomDialog.getBoundingClientRect();
    if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) closeRoom();
  });
  window.addEventListener('hashchange', fromHash);
  window.addEventListener('popstate', fromHash);
  fromHash();
  window.GameConsoleUI = {
    activate, closeRoom, listMode, viewFromHash, applyView,
    current: () => currentTab,
    openRoom(title) {
      document.getElementById('game-room-title').textContent = title + ' · 학생 참여 정보';
      if (roomDialog.open) return;
      if (typeof roomDialog.showModal === 'function') roomDialog.showModal();
      else roomDialog.setAttribute('open', '');
    }
  };
})();
