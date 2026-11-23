'use strict';
// Presentation only. API authorization remains in cloud-games.js and the server.
(() => {
  const tabs = [...document.querySelectorAll('[data-console-tab]')];
  const panels = [...document.querySelectorAll('[data-console-panel]')];
  const titles = {
    operation: ['수업 운영', '학급을 선택하고 게임 방을 바로 운영해요.'],
    explore: ['게임 탐색', '수업에 맞는 게임을 검색하고 살펴보세요.'],
    library: ['내 게임', '설치 상태와 버전을 확인하고 게임을 관리해요.'],
    manage: ['공유·관리', '게임 자료를 공유하거나 제작한 게임을 제출해요.']
  };
  let currentTab = 'operation';
  function activate(name, updateHash = false) {
    if (!Object.hasOwn(titles, name)) name = 'operation';
    const previous = currentTab;
    currentTab = name;
    for (const tab of tabs) {
      const active = tab.dataset.consoleTab === name;
      tab.setAttribute('aria-selected', String(active));
      tab.tabIndex = active ? 0 : -1;
    }
    for (const panel of panels) panel.hidden = panel.dataset.consolePanel !== name;
    document.getElementById('console-title').textContent = titles[name][0];
    document.getElementById('console-subtitle').textContent = titles[name][1];
    if (updateHash) history.replaceState(null, '', location.pathname + location.search + '#' + name);
    // GMHALL: the corridor (games-hall.js) listens to this to know when the operation tab is entered or left.
    try { document.dispatchEvent(new CustomEvent('gameconsole:tab', { detail: { name, previous } })); } catch { /* no CustomEvent: the tab is already switched */ }
  }
  function fromHash() {
    let id = '';
    try { id = decodeURIComponent(location.hash.slice(1)); } catch {}
    const target = document.getElementById(id);
    const panel = target?.closest('[data-console-panel]');
    activate(panel?.dataset.consolePanel || (Object.hasOwn(titles, id) ? id : 'operation'));
  }
  tabs.forEach((tab, index) => {
    tab.addEventListener('click', () => activate(tab.dataset.consoleTab, true));
    tab.addEventListener('keydown', event => {
      let next;
      if (event.key === 'ArrowRight') next = (index + 1) % tabs.length;
      if (event.key === 'ArrowLeft') next = (index - 1 + tabs.length) % tabs.length;
      if (event.key === 'Home') next = 0;
      if (event.key === 'End') next = tabs.length - 1;
      if (next === undefined) return;
      event.preventDefault(); activate(tabs[next].dataset.consoleTab, true); tabs[next].focus();
    });
  });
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
  fromHash();
  window.GameConsoleUI = {
    activate, closeRoom,
    current: () => currentTab,
    openRoom(title) {
      document.getElementById('game-room-title').textContent = title + ' · 학생 참여 정보';
      if (roomDialog.open) return;
      if (typeof roomDialog.showModal === 'function') roomDialog.showModal();
      else roomDialog.setAttribute('open', '');
    }
  };
})();
