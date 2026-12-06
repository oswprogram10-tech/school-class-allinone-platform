'use strict';
// B20 class external lesson links. Cloud bundle only, loaded after the essay
// modules. The client never builds an iframe, never fetches the target page,
// and never stores logs or analytics containing the full URL. Only the approved
// host, title, notice and expiry are shown before a student opens the site.
(() => {
  if (typeof teacherNavGroups !== 'function' || typeof openUtilityPanel !== 'function'
      || typeof mountUtilityShell !== 'function' || typeof studentHome !== 'function'
      || typeof card !== 'function' || typeof api !== 'function') return;

  // a.app-open uses !important: the teacher screen's '#workspace a' link colour rule is more specific and would repaint the button text.
  const style = document.createElement('style');
  style.textContent = `
    .external-links-page{display:grid;gap:18px}
    .external-links{display:grid;gap:12px}
    .external-links .x-list{display:grid;gap:10px;margin-top:6px}
    .external-links .x-row{display:grid;gap:8px;padding:12px 14px;border:1px solid var(--tg-line);border-radius:var(--tg-radius-sm);background:var(--tg-surface-2);color:var(--tg-text)}
    .external-links .x-row-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;flex-wrap:wrap}
    .external-links .x-title{font-weight:750;color:var(--tg-text)}
    .external-links .x-meta{color:var(--tg-text-muted);font-size:12.5px;line-height:1.55}
    .external-links .x-host{display:inline-block;padding:2px 8px;border-radius:999px;background:var(--tg-accent-soft);color:var(--tg-accent-text);font-size:12px}
    .external-links .x-actions{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
    .external-links .x-form{display:grid;gap:10px;padding:12px 14px;border:1px dashed var(--tg-line-strong);border-radius:var(--tg-radius-sm);background:var(--tg-surface);color:var(--tg-text)}
    .external-links .x-form input,.external-links .x-form textarea{min-height:38px;border:1px solid var(--tg-line);border-radius:8px;padding:8px 10px;font:inherit;background:var(--tg-surface);color:var(--tg-text)}
    .external-links .x-form textarea{min-height:62px;resize:vertical}
    .external-links .x-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px}
    .external-links .x-chips{display:flex;gap:6px;flex-wrap:wrap}
    .external-links .x-empty{color:var(--tg-text-muted);font-size:13px}
    .external-links button.x-danger{color:var(--tg-danger)}

    .external-links-apps .app-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(280px,100%),1fr));gap:16px}
    .external-links-apps .app-card{display:flex;flex-direction:column;gap:10px;min-width:0;padding:20px;background:var(--tg-surface);border:1px solid var(--tg-line);border-radius:var(--tg-radius-sm);box-shadow:none;color:var(--tg-text)}
    .external-links-apps .app-card-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px}
    .external-links-apps .app-card h3{margin:0;font-size:19px;letter-spacing:-0.01em;color:var(--tg-text)}
    .external-links-apps .app-summary{margin:0;color:var(--tg-text);font-size:15px}
    .external-links-apps .app-detail{margin:0;color:var(--tg-text-muted);font-size:14px}
    .external-links-apps .app-status{flex:none;padding:4px 10px;border-radius:var(--tg-radius-pill);font-size:12px;font-weight:700;white-space:nowrap}
    .external-links-apps .app-status-planned{color:var(--tg-warning);background:var(--tg-warning-soft)}
    .external-links-apps .app-status-available{color:var(--tg-accent-text);background:var(--tg-accent-soft)}
    .external-links-apps .app-status-paused{color:var(--tg-danger);background:var(--tg-danger-soft)}
    .external-links-apps .app-meta{display:grid;grid-template-columns:auto 1fr;gap:4px 12px;margin:2px 0 0;font-size:14px}
    .external-links-apps .app-meta dt{color:var(--tg-text-muted)}
    .external-links-apps .app-meta dd{margin:0;color:var(--tg-text)}
    .external-links-apps .app-note{margin:0;padding:10px 12px;border-radius:var(--tg-radius-sm);background:var(--tg-surface);border:1px solid var(--tg-line);color:var(--tg-text-muted);font-size:13px}
    .external-links-apps .app-boundary{margin:0;color:var(--tg-text-muted);font-size:13px}
    .external-links-apps .app-action{display:grid;gap:6px;margin-top:auto;padding-top:6px}
    .external-links-apps .app-open{display:inline-flex;align-items:center;justify-content:center;width:fit-content;min-height:44px;padding:10px 18px;border:1px solid var(--tg-accent);border-radius:var(--tg-radius-pill);background:var(--tg-accent);color:var(--tg-on-accent);font:inherit;font-weight:700;text-decoration:none;cursor:pointer}
    .external-links-apps .app-open:hover{filter:brightness(1.06)}
    .external-links-apps a.app-open{color:var(--tg-on-accent) !important;text-decoration:none}
    .external-links-apps .app-open-disabled{background:var(--tg-surface-2);border-color:var(--tg-line);color:var(--tg-text-muted);cursor:not-allowed}
    .external-links-apps .app-action-note{margin:0;color:var(--tg-text-muted);font-size:13px}
    .external-links-apps .empty-state{display:grid;gap:12px;margin:0;padding:20px;border:1px dashed var(--tg-line-strong);border-radius:var(--tg-radius);background:var(--tg-surface);color:var(--tg-text-muted)}
  `;
  document.head?.append(style);

  const safeList = value => Array.isArray(value) ? value : [];
  const when = value => value ? new Date(value).toLocaleString('ko-KR') : '—';
  const hostLabel = value => typeof value === 'string' && value ? value : '승인 대기';
  const query = classId => 'external-links?' + new URLSearchParams({class_id: classId}).toString();
  const studentQuery = classId => 'external-links-student?' + new URLSearchParams({class_id: classId}).toString();

  function help(parent, message) {
    const p = el('p', message, {className:'utility-help'});
    parent.append(p);
    return p;
  }
  function warning(parent, message) {
    const p = el('p', message, {className:'utility-notice'});
    parent.append(p);
    return p;
  }
  // Reserve a same-origin blank window during the click gesture. The real URL
  // only arrives after the server re-checks membership, expiry, revocation and
  // host approval, so calling window.open after that await would be blocked by
  // most browsers. Initialise the blank document with a no-referrer policy and
  // sever opener before any external navigation.
  function reserveExternalWindow(host) {
    let opened = null;
    try {
      opened = window.open('about:blank', '_blank');
    } catch (error) {
      return null;
    }
    if (!opened) return null;
    try {
      opened.opener = null;
      if (opened.opener) throw new Error('opener');
      const doc = opened.document;
      doc.open();
      doc.write('<!doctype html><html lang="ko"><head><meta charset="utf-8">'
        + '<meta name="referrer" content="no-referrer">'
        + '<title>외부 사이트로 이동</title></head><body>'
        + '<p id="external-loading"></p></body></html>');
      doc.close();
      const label = doc.getElementById && doc.getElementById('external-loading');
      if (label) label.textContent = '승인된 사이트 ' + host + '로 이동하는 중입니다...';
      return opened;
    } catch (error) {
      try { opened.close(); } catch (_) { /* already gone */ }
      return null;
    }
  }

  function navigateExternalWindow(opened, url) {
    if (!opened || typeof url !== 'string' || !url) return false;
    try { opened.opener = null; } catch (error) { /* checked below */ }
    try {
      const doc = opened.document;
      const link = doc.createElement('a');
      link.href = url;
      link.target = '_self';
      link.rel = 'noopener noreferrer';
      link.referrerPolicy = 'no-referrer';
      (doc.body || doc.documentElement).append(link);
      link.click();
      return true;
    } catch (error) {
      try {
        opened.location.replace(url);
        return true;
      } catch (_) {
        return false;
      }
    }
  }

  // ---------------------------------------------------------------- teacher
  // Teacher entry lives in the 수업 자료 menu as a utility screen (X2 pattern).
  const baseTeacherNav = teacherNavGroups;
  teacherNavGroups = function externalLinksTeacherNavGroups() {
    const groups = baseTeacherNav();
    const prepare = groups.find(group => group.id === 'prepare');
    if (prepare && !prepare.items.some(item => item.utility === 'external-links')) {
      prepare.items.push({
        utility: 'external-links',
        label: '외부 링크·앱',
        description: '외부 수업 링크 게시, 학교 앱 열기'
      });
    }
    return groups;
  };

  const baseOpenPanel = openUtilityPanel;
  openUtilityPanel = async function openExternalLinksUtilityPanel(kind, group, label) {
    if (kind !== 'external-links') return baseOpenPanel(kind, group, label);
    try { await leaveCurrentView(); } catch (error) { showError(error); return; }
    const content = mountUtilityShell(group, label, {className: 'external-links-page'});
    if (!content) return;
    const box = card(content, '학급 외부 수업 링크');
    box.classList.add('external-links');
    help(box, '학교 관리자가 승인한 사이트만 게시할 수 있습니다. 링크는 만료되면 자동으로 닫히고, 만료·취소된 주소는 더 이상 열 수 없습니다.');
    warning(box, '생각쑥쑥은 외부 사이트를 불러오거나 검사하지 않습니다. 승인된 주소라도 개인정보·비밀번호를 요구하면 입력하지 마세요.');
    const body = el('div', null, {className: 'external-links'});
    box.append(body);
    // Its own card: drawTeacher() redraws only the body above, so this one is never wiped.
    const apps = card(content, '학교에서 함께 쓰는 앱');
    apps.classList.add('external-links-apps');
    const appsFallback = () => {
      help(apps, "학교에서 함께 쓰는 다른 앱은 앱 목록에서 엽니다. 앱 목록 맨 위의 '교사 화면으로 돌아가기'로 돌아올 수 있습니다.");
      apps.append(button('앱 목록 열기', () => navigateTo('/apps.html'), true));
    };
    try {
      const appsApi = window.ThinkGrowApps;
      if (!appsApi || typeof appsApi.renderApps !== 'function' || typeof appsApi.catalog !== 'function') throw new Error('apps');
      const catalog = appsApi.catalog();
      if (!catalog || !catalog.version || !Array.isArray(catalog.apps)) throw new Error('apps');
      // No id on purpose: apps.js starts its own page when an #apps-list exists.
      const grid = el('div', null, {className: 'app-grid'});
      appsApi.renderApps(document, grid, {role: 'teacher'}, catalog.apps);
      help(apps, '학교에서 함께 쓰는 다른 앱입니다. 앱은 새 탭에서 열리고, 이용 권한은 각 앱에서 다시 확인합니다.');
      apps.append(grid);
    } catch (error) {
      appsFallback();
    }
    const draw = async id => {
      body.replaceChildren();
      if (!id) { empty(body, '위쪽에서 학급을 골라 주세요.'); return; }
      try {
        await drawTeacher(body, id);
      } catch (error) {
        body.replaceChildren();
        empty(body, error.message || '외부 수업 링크를 불러오지 못했습니다.');
      }
    };
    const stop = watchClassChange(content, id => draw(id));
    const own = cleanup; cleanup = () => { stop(); own(); };
    await draw(classId);
    renderPrimaryNav();
  };

  async function drawTeacher(root, teacherClassId) {
    const state = await api(query(teacherClassId));
    root.replaceChildren();

    const list = el('div', null, {className:'x-list'});
    const links = safeList(state.links);
    if (!links.length) empty(list, '등록된 외부 수업 링크가 없습니다.');
    for (const link of links) {
      const row = el('div', null, {className:'x-row'});
      const head = el('div', null, {className:'x-row-head'});
      const info = el('div');
      info.append(el('div', link.title || '제목 없음', {className:'x-title'}));
      info.append(el('div', '승인된 사이트: ' + hostLabel(link.host), {className:'x-meta'}));
      info.append(el('div', '만료: ' + when(link.expires_at), {className:'x-meta'}));
      if (link.notice) info.append(el('div', link.notice, {className:'x-meta'}));
      const actions = el('div', null, {className:'x-actions'});
      actions.append(button('수정', async () => {
        fillForm(link);
        formTitle.textContent = '링크 수정';
        form.scrollIntoView?.({block:'nearest'});
      }, true));
      const revoke = button('사용 중지', async () => {
        if (!await appConfirm('이 링크를 지금 사용 중지할까요? 학생은 더 이상 열 수 없습니다.', { okLabel: '사용 중지', danger: true })) return;
        try {
          await api('external-links-revoke', {class_id: teacherClassId, link_id: link.id, reason: '교사 사용 중지'});
          notice('외부 수업 링크를 사용 중지했습니다.');
          await drawTeacher(root, teacherClassId);
        } catch (error) {
          showError(error);
        }
      }, true);
      revoke.classList.add('x-danger');
      actions.append(revoke);
      head.append(info, actions);
      row.append(head);
      list.append(row);
    }
    root.append(list);

    const hosts = safeList(state.hosts);
    const hostBox = el('div');
    hostBox.append(el('p', '이 학교에서 승인된 사이트', {className:'x-meta'}));
    const chips = el('div', null, {className:'x-chips'});
    const active = hosts.filter(host => host.status === 'active');
    if (!active.length) chips.append(el('span', '아직 승인된 사이트가 없습니다. 아래에서 사용할 사이트를 학교 관리자에게 요청하세요.', {className:'x-empty'}));
    for (const host of active) chips.append(el('span', hostLabel(host.host), {className:'x-host'}));
    hostBox.append(chips);
    const pending = hosts.filter(host => host.status === 'pending');
    if (pending.length) hostBox.append(el('p', '승인 대기: ' + pending.map(host => host.host).join(', '), {className:'x-meta'}));
    root.append(hostBox);

    const form = el('div', null, {className:'x-form'});
    const formTitle = el('strong', '새 외부 수업 링크');
    form.append(formTitle);
    const grid = el('div', null, {className:'x-grid'});
    const titleInput = el('input', null, {type:'text', name:'externalLinkTitle', maxlength:'80'});
    const urlInput = el('input', null, {type:'url', name:'externalLinkUrl', maxlength:'2000', placeholder:'https://...'});
    const daysInput = el('input', null, {type:'number', name:'externalLinkDays', min:'1', max:String(state.max_expiry_days || 365)});
    daysInput.value = String(state.default_expiry_days || 1);
    const noticeInput = el('textarea', null, {name:'externalLinkNotice', maxlength:'300'});
    let editing = null;
    grid.append(labelled('제목 (80자 이내)', titleInput));
    grid.append(labelled('HTTPS 주소', urlInput));
    grid.append(labelled('이용 기간 (일)', daysInput));
    form.append(grid);
    form.append(labelled('학생 안내문 (300자 이내)', noticeInput));
    help(form, '제목·주소·안내문·만료는 모두 필수입니다. 주소의 호스트가 학교 승인 목록과 정확히 일치해야 합니다.');
    const actions = el('div', null, {className:'x-actions'});
    const save = button('링크 저장', async () => {
      const payload = {
        class_id: teacherClassId,
        title: titleInput.value.trim(),
        url: urlInput.value.trim(),
        notice: noticeInput.value.trim(),
        expires_in_days: Number(daysInput.value),
      };
      try {
        if (editing) {
          payload.link_id = editing;
          await api('external-links-update', payload);
          notice('외부 수업 링크를 수정했습니다.');
        } else {
          await api('external-links-create', payload);
          notice('외부 수업 링크를 등록했습니다.');
        }
        await drawTeacher(root, teacherClassId);
      } catch (error) {
        showError(error);
      }
    });
    const reset = button('입력 지우기', () => {
      editing = null;
      formTitle.textContent = '새 외부 수업 링크';
      titleInput.value = '';
      urlInput.value = '';
      daysInput.value = String(state.default_expiry_days || 1);
      noticeInput.value = '';
    }, true);
    actions.append(save, reset);
    form.append(actions);
    root.append(form);

    function fillForm(link) {
      editing = link.id;
      titleInput.value = link.title || '';
      urlInput.value = link.url || '';
      noticeInput.value = link.notice || '';
      const days = Math.max(1, Math.round((new Date(link.expires_at).getTime() - Date.now()) / 86400000));
      daysInput.value = String(Number.isFinite(days) ? Math.min(days || 1, state.max_expiry_days || 365) : 1);
    }

    const hostForm = el('div', null, {className:'x-form'});
    hostForm.append(el('strong', '새 사이트 승인 요청'));
    help(hostForm, '주소 전체가 아니라 사이트의 호스트 이름만 입력하세요. 예: classroom.google.com. 학교 관리자가 승인하면 같은 학교의 모든 학급에서 쓸 수 있습니다.');
    const hostGrid = el('div', null, {className:'x-grid'});
    const hostInput = el('input', null, {type:'text', name:'externalHostName', maxlength:'253', placeholder:'classroom.google.com'});
    hostGrid.append(labelled('사이트 호스트', hostInput));
    hostForm.append(hostGrid);
    const purposeInput = el('textarea', null, {name:'externalHostPurpose', maxlength:'300'});
    hostForm.append(labelled('사용 목적 (10자 이상)', purposeInput));
    hostForm.append(button('승인 요청 보내기', async () => {
      try {
        const result = await api('external-links-host-request', {
          class_id: teacherClassId,
          host: hostInput.value.trim(),
          purpose: purposeInput.value.trim(),
        });
        notice(result.status === 'active' ? '이미 승인된 사이트입니다.' : '학교 관리자에게 사이트 승인을 요청했습니다.');
        await drawTeacher(root, teacherClassId);
      } catch (error) {
        showError(error);
      }
    }, true));
    root.append(hostForm);
  }

  // ---------------------------------------------------------------- student
  const baseStudentHome = studentHome;
  studentHome = function externalLinkStudentHome(parent) {
    const result = baseStudentHome(parent);
    if (typeof role === 'undefined' || role !== 'student') return result;
    const box = card(parent, '선생님이 안내한 외부 수업 링크');
    box.classList.add('external-links');
    help(box, '여기에 보이는 곳은 생각쑥쑥 밖의 사이트입니다. 선생님이 안내한 경우에만 열고, 개인정보나 비밀번호는 입력하지 마세요.');
    const body = el('div', null, {className:'external-links'});
    box.append(body);
    drawStudent(body).catch(error => {
      empty(body, error.message || '외부 수업 링크를 불러오지 못했습니다.');
    });
    return result;
  };

  async function drawStudent(root) {
    root.replaceChildren();
    const rooms = safeList(await (typeof studentHomeRooms === 'function' ? studentHomeRooms() : api('memberships')))
      .filter(room => room && typeof room.id === 'string' && room.id);
    if (!rooms.length) {
      empty(root, '현재 소속된 활성 학급이 없습니다. 선생님께 학급 소속을 확인해 주세요.');
      return;
    }

    let selected = rooms.some(room => room.id === classId) ? classId : '';
    if (!selected && rooms.length === 1) {
      selected = rooms[0].id;
      classId = selected;
    }

    const body = el('div', null, {className:'external-links'});
    if (rooms.length > 1) {
      const wrap = el('label', '학급 선택');
      const select = el('select', null, {name:'externalLinkClass'});
      option(select, '', '학급을 선택해 주세요');
      for (const room of rooms) option(select, room.id, room.name || '학급');
      select.value = selected;
      wrap.append(select);
      root.append(wrap);
      select.onchange = () => {
        classId = select.value;
        loadStudentLinks(body, select.value).catch(error => {
          body.replaceChildren();
          empty(body, error.message || '외부 수업 링크를 불러오지 못했습니다.');
        });
      };
    }
    root.append(body);

    if (!selected) {
      empty(body, '학급을 선택하면 선생님이 안내한 외부 수업 링크를 볼 수 있습니다.');
      return;
    }
    await loadStudentLinks(body, selected);
  }

  async function loadStudentLinks(root, studentClassId) {
    root.replaceChildren();
    empty(root, '외부 수업 링크를 불러오는 중입니다.');
    const state = await api(studentQuery(studentClassId));
    root.replaceChildren();
    const links = safeList(state.links);
    if (!links.length) {
      empty(root, '지금 열 수 있는 외부 수업 링크가 없습니다.');
    } else {
      const list = el('div', null, {className:'x-list'});
      for (const link of links) {
        const row = el('div', null, {className:'x-row'});
        const head = el('div', null, {className:'x-row-head'});
        const info = el('div');
        info.append(el('div', link.title || '외부 수업', {className:'x-title'}));
        info.append(el('div', '승인된 사이트: ' + hostLabel(link.host), {className:'x-meta'}));
        info.append(el('div', '이용 가능: ' + when(link.expires_at) + '까지', {className:'x-meta'}));
        if (link.notice) info.append(el('div', link.notice, {className:'x-meta'}));
        head.append(info);
        row.append(head);
        const actions = el('div', null, {className:'x-actions'});
        actions.append(button('외부 사이트 열기', async () => {
          const pending = reserveExternalWindow(hostLabel(link.host));
          if (!pending) {
            notice('브라우저가 새 창을 막았습니다. 주소창의 팝업 차단을 해제한 뒤 다시 시도해 주세요.', true);
            return;
          }
          try {
            const opened = await api('external-links-open', {
              class_id: studentClassId, link_id: link.id});
            if (!navigateExternalWindow(pending, opened.url)) {
              throw new Error('외부 사이트 주소를 열지 못했습니다. 다시 시도해 주세요.');
            }
          } catch (error) {
            try { pending.close(); } catch (_) { /* already closed */ }
            showError(error);
            await loadStudentLinks(root, studentClassId).catch(() => {});
          }
        }, true));
        row.append(actions);
        list.append(row);
      }
      root.append(list);
    }
    if (state.notice) warning(root, state.notice);
  }
})();
