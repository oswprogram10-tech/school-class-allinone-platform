'use strict';
// B13 emotional check-in, teacher/support follow-up, and guardian summary.
// The server stores a fixed emotion choice and an optional short memo only.
// There is no diagnosis, risk score, automatic detection, or crisis alert.
// Students see their own record; the homeroom teacher and explicitly granted
// support staff see the class records; guardians see only a teacher-authored
// summary after explicit publication.
(() => {
  if (typeof teacherNavGroups !== 'function' || typeof studentNavGroups !== 'function'
      || typeof openUtilityPanel !== 'function' || typeof api !== 'function') return;

  const style = document.createElement('style');
  style.textContent = `
    .wb-page{display:grid;gap:18px}.wb-card{padding:20px}
    .wb-card h2,.wb-card h3{margin:0 0 8px}
    .utility-notice.wb-warning{background:var(--tg-warning-soft);border-color:var(--tg-warning)}
    .wb-row{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:12px;align-items:center;padding:10px 12px;border:1px solid var(--tg-line);border-radius:9px;background:var(--tg-surface-2)}
    .wb-row small{display:block;color:var(--tg-text-muted);font-weight:400;line-height:1.5}
    .wb-row.is-attention{border-color:var(--tg-danger);background:color-mix(in srgb, var(--tg-danger) 14%, var(--tg-surface))}.wb-list{display:grid;gap:8px;margin-top:12px}
    .wb-page label{display:grid;gap:6px;font-size:13px;font-weight:650;color:var(--tg-text)}
    .wb-page input,.wb-page select,.wb-page textarea{width:100%;min-height:40px;border:1px solid var(--tg-line);border-radius:8px;padding:9px 11px;font:inherit;background:var(--tg-surface);color:var(--tg-text)}
    .wb-page textarea{min-height:100px;resize:vertical;line-height:1.6}.wb-page input[type=checkbox]{width:18px;min-height:18px}
    .wb-inline{display:flex;align-items:end;gap:12px;flex-wrap:wrap}.wb-inline>*{min-width:170px}
    .wb-actions{display:flex;gap:10px;flex-wrap:wrap;margin-top:12px}.wb-chip{display:inline-block;padding:2px 8px;border-radius:999px;background:var(--tg-surface-2);font-size:12px;color:var(--tg-text)}
    .wb-chip.attention{background:var(--tg-danger-soft);color:var(--tg-danger)}.wb-chip.open{background:var(--tg-accent-soft);color:var(--tg-accent-text)}
    .wb-history{display:grid;gap:8px;margin-top:12px}.wb-history-row{padding:10px 12px;border:1px solid var(--tg-line);border-radius:9px;background:var(--tg-surface-2)}
    .wb-history-row p{margin:4px 0;line-height:1.55;overflow-wrap:anywhere}.wb-history-row .wb-meta{color:var(--tg-text-muted);font-size:12px}
    .wb-emotions{display:flex;gap:10px;flex-wrap:wrap;margin:10px 0}.wb-emotion{display:flex!important;grid-template-columns:none!important;align-items:center;gap:7px!important;padding:9px 12px;border:1px solid var(--tg-line);border-radius:9px;font-weight:500!important;background:var(--tg-surface)}
    .wb-emotion input{width:17px;min-height:17px}.wb-emotion.is-selected{border-color:var(--tg-line);background:var(--tg-surface-2)}
    .wb-student-head{display:flex;align-items:center;gap:10px;flex-wrap:wrap}.wb-stat{display:flex;gap:18px;flex-wrap:wrap;margin-top:12px}.wb-stat div{padding:12px 16px;border-radius:10px;background:var(--tg-surface-2);min-width:120px}
    .wb-stat strong{display:block;font-size:22px;color:var(--tg-text)}.wb-stat span{font-size:12px;color:var(--tg-text-muted)}
    .wb-guardian-row{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:12px;align-items:center;padding:10px 0;border-top:1px solid var(--tg-line);font-size:13px}
    .wb-guardian-row p{margin:3px 0;color:var(--tg-text-muted);font-size:12px}.wb-empty{padding:12px;border-radius:9px;background:var(--tg-surface-2);color:var(--tg-text-muted);font-size:13px}
    .wb-subpanel{margin-top:14px;padding:14px;border:1px solid var(--tg-line);border-radius:10px;background:var(--tg-surface)}
    @media(max-width:760px){.wb-row,.wb-guardian-row{grid-template-columns:1fr}.wb-card{padding:16px}}
      .wb-class-note{margin:0 0 8px}
  `;
  document.head?.append(style);

  const EMOJI_OK = {'good':'좋아요','okay':'괜찮아요','tired':'지쳐요','hard':'힘들어요'};
  const emotionOptions = () => Object.entries(EMOJI_OK);
  const safeList = value => Array.isArray(value) ? value : [];
  const when = value => value ? new Date(value).toLocaleString('ko-KR') : '—';
  const dateText = value => value || '—';
  const studentRooms = async () => {
    const rows = await api('memberships');
    return Array.isArray(rows) ? rows.filter(row => row && row.id) : [];
  };
  const qs = values => '?' + new URLSearchParams(values).toString();

  function note(parent, message, warning = false) {
    const box = el('div', message, {className:warning ? 'utility-notice wb-warning' : 'utility-notice'});
    parent.append(box);
    return box;
  }
  // Appends the shared label to parent and hands back the control (many call sites need it).
  function fieldIn(parent, label, control) {
    parent.append(labelled(label, control));
    return control;
  }
  function selectOf(parent, label, rows, value, labelOf) {
    const select = el('select');
    for (const row of rows) option(select, row.value ?? row, labelOf ? labelOf(row) : (row.label ?? row));
    if (value !== undefined && value !== null) select.value = value;
    return fieldIn(parent, label, select);
  }
  function checkOf(parent, label, checked) {
    const wrap = el('label', null, {className:'wb-emotion'});
    const input = el('input', null, {type:'checkbox'});
    input.checked = checked === true;
    wrap.append(input, el('span', label));
    parent.append(wrap);
    return input;
  }
  function badge(text, kind = '') {
    return el('span', text, {className:'wb-chip' + (kind ? ' ' + kind : '')});
  }
  function classSelector(parent, rows, selected, onChange, force = false) {
    if (!force && rows.length <= 1 && selected) {
      const info = el('p', classText(rows[0] || {name:'학급'}), {className:'utility-help'});
      parent.append(info);
      return null;
    }
    const select = selectOf(parent, '학급', rows.map(row => ({value:row.class_id, label:row.name || '학급', role:row.role})),
      selected, row => row.label || '학급');
    select.addEventListener('change', () => onChange(select.value));
    return select;
  }
  // Start on the class picked in the top bar when it is in the list, otherwise the first class.
  function initialClassId(rows) {
    const current = typeof classId !== 'undefined' ? classId : '';
    return rows.some(row => row.class_id === current) ? current : rows[0].class_id;
  }
  // 'global': every listed class is in the top-bar list, so the top-bar class is used.
  // 'local': some listed class is not in the top-bar list; keep a picker, default to the top-bar class.
  // 'none': global mode but the top-bar class is not in the list.
  function teacherClassMode(rows, known, current) {
    const knownIds = new Set(safeList(known).map(item => item.id));
    if (rows.some(row => !knownIds.has(row.class_id))) {
      return {mode:'local', selected: rows.some(row => row.class_id === current) ? current : rows[0].class_id};
    }
    return rows.some(row => row.class_id === current) ? {mode:'global', selected: current} : {mode:'none', selected: ''};
  }
  const classText = row => row.name || '학급';

  const baseTeacherNav = teacherNavGroups;
  teacherNavGroups = function wellbeingTeacherNavGroups() {
    const groups = baseTeacherNav();
    const learn = groups.find(group => group.id === 'learn');
    if (learn && !learn.items.some(item => item.utility === 'wellbeing')) {
      learn.items.push({utility:'wellbeing', label:'마음 체크인·지원', description:'학생 마음 체크인과 지원 기록'});
    }
    return groups;
  };

  const baseStudentNav = studentNavGroups;
  studentNavGroups = function wellbeingStudentNavGroups() {
    const groups = baseStudentNav();
    if (!groups.some(group => group.items?.some(item => item.utility === 'wellbeing-checkin'))) {
      let records = groups.find(group => group.id === 'student-records');
      if (!records) {
        records = {id:'student-records', label:'내 기록·설정', items:[]};
        groups.push(records);
      }
      records.items.unshift({utility:'wellbeing-checkin', label:'마음 체크인', description:'오늘의 마음과 지원 안내'});
    }
    return groups;
  };

  const baseOpenPanel = openUtilityPanel;
  openUtilityPanel = async function openWellbeingUtilityPanel(kind, group, label) {
    if (kind !== 'wellbeing' && kind !== 'wellbeing-checkin') return baseOpenPanel(kind, group, label);
    try { await leaveCurrentView(); } catch (error) { showError(error); return; }
    const content = mountUtilityShell(group, label, {className: 'wb-page'});
    if (!content) return;
    try {
      if (kind === 'wellbeing-checkin') await renderStudent(content);
      else {
        await renderTeacher(content, {kind});
        const stop = watchClassChange(content, () => openUtilityPanel(kind, group, label));
        const own = cleanup; cleanup = () => { stop(); own(); };
      }
    } catch (error) { showError(error); }
    renderPrimaryNav();
  };

  // ---------------------------------------------------------------- student view
  async function renderStudent(root, state) {
    let rows = state?.rows;
    if (!rows) rows = (await studentRooms()).map(row => ({class_id:row.id, name:row.name || '학급'}));
    if (!rows.length) {
      root.replaceChildren();
      const box = section(root, '마음 체크인', '아직 참여 중인 학급이 없습니다.');
      box.append(button('과제 목록', () => render(), true));
      return;
    }
    const selected = state?.classId || initialClassId(rows);
    root.replaceChildren();
    const selectorCard = section(root, '학급 선택');
    classSelector(selectorCard, rows, selected, async value => {
      await renderStudent(root, {classId:value, rows});
    });
    const data = await api('wellbeing-state' + qs({class_id:selected}));
    const intro = section(root, '오늘의 마음', '정해진 마음 중 하나를 고르고, 필요하면 짧은 메모를 남겨 주세요. 메모는 200자까지입니다.');
    note(intro, data.notice || '오늘의 마음은 선생님과 지원 담당자만 볼 수 있습니다.');
    const form = el('div');
    const emotions = el('div', null, {className:'wb-emotions'});
    const selectedEmotion = data.today?.emotion || 'okay';
    const radios = [];
    for (const [value, label] of emotionOptions()) {
      const wrap = el('label', null, {className:'wb-emotion' + (value === selectedEmotion ? ' is-selected' : '')});
      const input = el('input', null, {type:'radio', name:'wb-emotion', value});
      input.checked = value === selectedEmotion;
      input.addEventListener('change', () => {
        for (const item of radios) item.wrap.classList.remove('is-selected');
        wrap.classList.add('is-selected');
      });
      wrap.append(input, el('span', label));
      radios.push({wrap, input});
      emotions.append(wrap);
    }
    form.append(emotions);
    const memo = el('textarea', null, {name:'wb-memo', maxLength:'200', rows:'3'});
    memo.value = data.today?.memo || '';
    const memoLabel = el('label', '한 줄 메모 (선택)');
    memoLabel.append(memo);
    form.append(memoLabel);
    intro.append(form);
    if (!data.can_checkin) {
      note(intro, '이 학급의 마음 체크인 보관 기간이 끝나 새로 저장할 수 없습니다. 담임 선생님께 문의해 주세요.', true);
    }
    const actions = el('div', null, {className:'wb-actions'});
    const saveButton = button(data.today ? '오늘 체크인 수정' : '오늘 체크인 저장', async () => {
      if (!data.can_checkin) { notice('보관 기간이 끝나 새로 저장할 수 없습니다.', true); return; }
      const chosen = radios.find(item => item.input.checked)?.input.value;
      if (!chosen) { notice('오늘의 마음을 골라 주세요.', true); return; }
      await api('wellbeing-checkin-save', {class_id:selected, emotion:chosen, memo:memo.value.trim()});
      notice(data.today ? '오늘 체크인을 수정했습니다.' : '오늘 체크인을 저장했습니다.');
      await renderStudent(root, {classId:selected, rows});
    }, !data.can_checkin);
    saveButton.disabled = !data.can_checkin;
    actions.append(saveButton);
    intro.append(actions);

    const retention = section(root, '보관 안내', '감정 체크인은 지원 목적에만 쓰며 필수 학습·평가·포인트에 영향을 주지 않습니다.');
    if (data.retention?.expires_on) {
      retention.append(el('p', '이 학급 기록은 ' + data.retention.expires_on + '까지 보관되며, 그 이후 첫 웰빙 접속 때 삭제됩니다.', {className:'utility-help'}));
    } else {
      retention.append(el('p', '담임 선생님이 학기 종료일을 정하면 그로부터 30일이 지난 뒤 첫 웰빙 접속 때 삭제됩니다.', {className:'utility-help'}));
    }
    retention.append(el('p', '선생님의 확인 필요 표시와 지원 메모는 학생 화면에 표시되지 않습니다.', {className:'utility-help'}));
    retention.append(button('개인정보 안내·내 요청', () => render('privacy'), true));

    const history = section(root, '최근 14일 내 기록');
    if (!safeList(data.history).length) {
      history.append(el('p', '아직 저장한 체크인이 없습니다.', {className:'wb-empty'}));
    } else {
      const list = el('div', null, {className:'wb-history'});
      for (const row of data.history) {
        const item = el('div', null, {className:'wb-history-row'});
        item.append(el('p', row.date + ' · ' + (row.emotion_label || ''), {className:'wb-meta'}));
        if (row.memo) item.append(el('p', row.memo));
        list.append(item);
      }
      history.append(list);
    }
  }

  // ---------------------------------------------------------------- teacher view
  async function renderTeacher(root, options = {}, state = {}) {
    const listing = await api('wellbeing-classes');
    const rows = safeList(listing.classes);
    if (!rows.length) {
      root.replaceChildren();
      const box = section(root, '마음 체크인·지원', '담임 학급이 없거나 지원 담당자로 허용된 학급이 없습니다.');
      box.append(el('p', '학급 담당 교사가 지원 담당자로 허용하면 이 화면에서 해당 학급의 마음 지원 기록을 볼 수 있습니다.', {className:'utility-help'}));
      return;
    }
    // Rows the top-bar picker does not know (support-granted classes) keep a picker on this screen.
    const mode = teacherClassMode(rows, classes, classId);
    if (mode.mode === 'none') {
      root.replaceChildren();
      empty(root, '위쪽에서 학급을 골라 주세요.');
      return;
    }
    const selected = mode.mode === 'local' ? (state.classId || options.classId || mode.selected) : mode.selected;
    root.replaceChildren();
    if (mode.mode === 'local') {
      const selectorCard = section(root, '학급 선택',
        '담임 교사는 자기 학급을, 지원 담당자는 학급 담당 교사가 허용한 학급만 봅니다.');
      selectorCard.append(el('p', '지원 담당으로 허용된 학급도 있어 이 화면에서 학급을 따로 고릅니다.', {className:'utility-help wb-class-note'}));
      classSelector(selectorCard, rows, selected, async value => {
        await renderTeacher(root, options, {classId:value});
      }, true);
    }
    const data = await api('wellbeing-state' + qs({class_id:selected}));
    const head = section(root, data.class_name || '마음 체크인·지원');
    note(head, data.notice || '교사가 직접 확인한 기록만 모읍니다.');
    if (data.role === 'support') {
      note(head, '지원 담당자 권한으로 보고 있습니다. 학급 담당 교사가 허용한 마음 지원 기록만 보이며, 성적·과제·포인트 자료는 포함되지 않습니다.');
    }
    const stats = el('div', null, {className:'wb-stat'});
    const stat = (value, label) => {
      const box = el('div');
      box.append(el('strong', String(value)), el('span', label));
      return box;
    };
    stats.append(stat(data.attention_count || 0, '확인 필요'),
                 stat(data.open_case_count || 0, '진행 중 지원'));
    head.append(stats);

    renderRetention(root, selected, data, async () => renderTeacher(root, options, {classId:selected}));

    const listCard = section(root, '학생별 최근 기록', '학생을 선택하면 최근 체크인과 지원 기록을 확인할 수 있습니다.');
    if (!safeList(data.students).length) {
      listCard.append(el('p', data.role === 'support'
        ? '아직 확인할 체크인이나 지원 기록이 없습니다.'
        : '이 학급에는 표시할 학생 기록이 없습니다.', {className:'wb-empty'}));
    } else {
      const list = el('div', null, {className:'wb-list'});
      for (const student of data.students) {
        const row = el('div', null, {className:'wb-row' + (student.latest?.needs_attention ? ' is-attention' : '')});
        const info = el('div');
        const title = el('div', null, {className:'wb-student-head'});
        title.append(el('strong', (student.number ? student.number + '번 ' : '') + (student.name || '학생')));
        if (student.latest?.needs_attention) title.append(badge('확인 필요', 'attention'));
        if (student.case) title.append(badge(student.case.status_label || '지원 중', student.case.status === 'closed' ? '' : 'open'));
        info.append(title);
        info.append(el('small', student.latest
          ? student.latest.date + ' · ' + (student.latest.emotion_label || '기록')
          : '최근 체크인 없음'));
        if (student.case?.follow_up_date) info.append(el('small', '다음 확인일 ' + student.case.follow_up_date));
        row.append(info, button('자세히', async () => {
          const detail = await api('wellbeing-student' + qs({class_id:selected, student_id:student.student_id}));
          renderStudentDetail(root, selected, detail, data, async () => renderTeacher(root, options, {classId:selected}));
        }, true));
        list.append(row);
      }
      listCard.append(list);
    }

    if (data.role === 'owner') {
      await renderGrants(root, selected, data, async () => renderTeacher(root, options, {classId:selected}));
      await renderGuardian(root, selected, async () => renderTeacher(root, options, {classId:selected}));
    }
  }

  function renderRetention(root, classId, data, refresh) {
    const box = section(root, '보관·삭제', '학기 종료일을 정하면 그로부터 30일이 지난 뒤 첫 웰빙 접속 때 감정 체크인·지원 기록·보호자 요약을 지웁니다.');
    const retention = data.retention || {};
    if (retention.expires_on) {
      box.append(el('p', '보관 만료일: ' + retention.expires_on + (retention.expired ? ' (보관 기간 종료·다음 접속 때 삭제)' : ''), {className:'utility-help'}));
    } else {
      box.append(el('p', '아직 학기 종료일이 정해지지 않았습니다.', {className:'utility-help'}));
    }
    if (data.role !== 'owner') {
      box.append(el('p', '보관 기간 설정과 즉시 삭제는 학급 담당 교사만 할 수 있습니다.', {className:'utility-help'}));
      return;
    }
    const row = el('div', null, {className:'wb-inline'});
    const date = el('input', null, {type:'date', name:'wb-semester-end'});
    date.value = retention.semester_end || '';
    fieldIn(row, '학기 종료일', date);
    box.append(row);
    const actions = el('div', null, {className:'wb-actions'});
    actions.append(button('보관 기간 저장', async () => {
      if (!date.value) { notice('학기 종료일을 입력해 주세요.', true); return; }
      await api('wellbeing-settings-save', {class_id:classId, semester_end:date.value,
        expected_revision:Number(retention.revision) || 0});
      notice('보관 기간을 저장했습니다. 학기 종료일로부터 30일이 지나면 다음 웰빙 접속 때 삭제됩니다.');
      await refresh();
    }));
    actions.append(button('학급 기록 즉시 삭제', async () => {
      if (!await appConfirm('이 학급의 감정 체크인·지원 기록·보호자 요약을 모두 지웁니다. 계속할까요?', { okLabel: '삭제', danger: true })) return;
      await api('wellbeing-delete', {class_id:classId, confirmed:true});
      notice('학급의 마음 지원 기록을 즉시 삭제했습니다.');
      await refresh();
    }, true));
    box.append(actions);
  }

  function renderStudentDetail(root, classId, detail, classState, refresh) {
    const box = section(root, (detail.student?.name || '학생') + ' 지원 기록',
      '확인 필요 표시와 지원 내용은 교사·허용된 지원 담당자만 봅니다. 학생 화면에는 표시되지 않습니다.');
    note(box, detail.notice || '자동 위험 감지나 진단이 아닙니다.');
    const history = el('div', null, {className:'wb-history'});
    if (!safeList(detail.checkins).length) {
      history.append(el('p', '최근 30일 체크인이 없습니다.', {className:'wb-empty'}));
    } else {
      for (const row of detail.checkins) {
        const item = el('div', null, {className:'wb-history-row'});
        item.append(el('p', row.date + ' · ' + (row.emotion_label || ''), {className:'wb-meta'}));
        if (row.memo) item.append(el('p', row.memo));
        const flagWrap = el('div', null, {className:'wb-inline'});
        const flag = checkOf(flagWrap, '확인 필요', row.needs_attention);
        const noteInput = el('input', null, {name:'wb-attention-note-' + row.id, maxLength:'200',
          placeholder:'확인 메모 (선택)'});
        noteInput.value = row.attention_note || '';
        fieldIn(flagWrap, '확인 메모', noteInput);
        flagWrap.append(button('표시 저장', async () => {
          await api('wellbeing-flag', {class_id:classId, checkin_id:row.id,
            needs_attention:flag.checked, note:noteInput.value.trim()});
          notice('확인 필요 표시를 저장했습니다.');
          await refresh();
        }, true));
        item.append(flagWrap);
        history.append(item);
      }
    }
    box.append(history);

    const caseRow = detail.case || {};
    const caseCard = el('div', null, {className:'wb-subpanel'});
    caseCard.append(el('h3', '지원 기록'));
    caseCard.append(el('p', '지원 내용과 다음 단계만 적습니다. 진단명·위험 점수는 저장하지 않습니다.', {className:'utility-help'}));
    const grid = el('div');
    const status = selectOf(grid, '지원 상태', [
      {value:'open', label:'지원 중'}, {value:'monitoring', label:'지켜보는 중'}, {value:'closed', label:'종료'}],
      caseRow.status || 'open');
    const support = selectOf(grid, '지원 유형', [
      {value:'class_adjustment', label:'학급 내 조정'}, {value:'counselling', label:'상담 연계'},
      {value:'guardian_contact', label:'보호자 상담'}, {value:'monitoring', label:'관찰·지속 확인'},
      {value:'other', label:'기타 지원'}], caseRow.support_type || 'monitoring');
    const summary = el('textarea', null, {name:'wb-case-summary', maxLength:'1000', rows:'4'});
    summary.value = caseRow.summary || '';
    fieldIn(grid, '지원 내용', summary);
    const next = el('input', null, {name:'wb-case-next', maxLength:'300'});
    next.value = caseRow.next_step || '';
    fieldIn(grid, '다음 단계', next);
    const follow = el('input', null, {type:'date', name:'wb-case-follow'});
    follow.value = caseRow.follow_up_date || '';
    fieldIn(grid, '다음 확인일', follow);
    caseCard.append(grid);
    const actions = el('div', null, {className:'wb-actions'});
    actions.append(button('지원 기록 저장', async () => {
      if (!summary.value.trim()) { notice('지원 내용을 입력해 주세요.', true); return; }
      await api('wellbeing-case-save', {class_id:classId, student_id:detail.student.student_id,
        status:status.value, support_type:support.value, summary:summary.value.trim(),
        next_step:next.value.trim(), follow_up_date:follow.value || '',
        expected_revision:Number(caseRow.revision) || 0});
      notice('지원 기록을 저장했습니다.');
      await refresh();
    }));
    caseCard.append(actions);
    if (classState.role === 'owner') {
      caseCard.append(button('이 학생 마음 기록 즉시 삭제', async () => {
        if (!await appConfirm('이 학생의 감정 체크인·지원 기록·보호자 요약을 즉시 지웁니다. 계속할까요?', { okLabel: '삭제', danger: true })) return;
        await api('wellbeing-delete', {class_id:classId, student_id:detail.student.student_id, confirmed:true});
        notice('학생의 마음 지원 기록을 즉시 삭제했습니다.');
        await refresh();
      }, true));
    }
    box.append(caseCard);
  }

  async function renderGrants(root, classId, data, refresh) {
    const box = section(root, '지원 담당자 허용',
      '학급 담당 교사가 지정한 교사만 마음 지원 기록을 볼 수 있습니다. 성적·과제·포인트 권한은 함께 주지 않습니다.');
    const grants = safeList(data.grants);
    if (!grants.length) {
      box.append(el('p', '아직 허용한 지원 담당자가 없습니다.', {className:'wb-empty'}));
    } else {
      const list = el('div', null, {className:'wb-list'});
      for (const grant of grants) {
        const row = el('div', null, {className:'wb-row'});
        const info = el('div');
        info.append(el('strong', grant.name || '지원 담당자'), el('small', (grant.login || '') +
          (grant.expires_at ? ' · ' + when(grant.expires_at) + '까지' : ' · 기간 제한 없음')));
        row.append(info, button('허용 취소', async () => {
          await api('wellbeing-grant-save', {class_id:classId, action:'revoke', teacher_id:grant.teacher_id});
          notice('지원 담당자 허용을 취소했습니다.');
          await refresh();
        }, true));
        list.append(row);
      }
      box.append(list);
    }
    const row = el('div', null, {className:'wb-inline'});
    const login = el('input', null, {type:'email', name:'wb-grant-login', placeholder:'지원 담당 교사 이메일'});
    fieldIn(row, '교사 이메일', login);
    box.append(row);
    box.append(button('지원 담당자로 허용', async () => {
      if (!login.value.trim()) { notice('지원 담당 교사 이메일을 입력해 주세요.', true); return; }
      await api('wellbeing-grant-save', {class_id:classId, action:'add', login:login.value.trim()});
      notice('지원 담당자로 허용했습니다. 해당 교사는 이 학급의 마음 지원 기록만 볼 수 있습니다.');
      await refresh();
    }));
  }

  async function renderGuardian(root, classId, refresh) {
    const box = section(root, '보호자 마음 지원 요약',
      '선생님이 직접 작성한 요약만 공유합니다. 학생의 감정 체크인 원문·메모·지원 기록은 자동으로 포함되지 않습니다.');
    let links = [];
    let summaries = [];
    try {
      links = await api('guardian/links' + qs({class_id:classId}));
      summaries = await api('guardian/wellbeing-summaries' + qs({class_id:classId}));
    } catch (error) {
      box.append(el('p', '보호자 연결을 불러오지 못했습니다. 보호자 연결 화면을 확인해 주세요.', {className:'wb-empty'}));
      return;
    }
    const active = safeList(links).filter(link => link.status === 'active');
    if (!active.length) {
      const noLink = '승인된 보호자 연결이 있어야 마음 지원 요약을 공유할 수 있습니다.';
      if (typeof guardianLinkPointer === 'function') {
        const pointer = el('div', null, {className:'wb-empty'});
        guardianLinkPointer(pointer, noLink);
        box.append(pointer);
      } else box.append(el('p', noLink, {className:'wb-empty'}));
      return;
    }
    const form = el('div');
    const recipient = selectOf(form, '보호자', active.map(link => ({
      value:link.id, label:(link.student_name || '학생') + ' · ' + (link.guardian_name || '보호자')})), active[0].id);
    const dates = el('div', null, {className:'wb-inline'});
    const start = el('input', null, {type:'date', name:'wb-summary-start'});
    const end = el('input', null, {type:'date', name:'wb-summary-end'});
    const today = new Date();
    end.value = today.toISOString().slice(0, 10);
    const before = new Date(today.getTime() - 13 * 86400000);
    start.value = before.toISOString().slice(0, 10);
    fieldIn(dates, '시작일', start);
    fieldIn(dates, '종료일', end);
    form.append(dates);
    const summary = el('textarea', null, {name:'wb-guardian-summary', maxLength:'1000', rows:'4',
      placeholder:'이 기간의 지원 내용과 가정에서 함께할 점을 선생님이 직접 작성해 주세요.'});
    fieldIn(form, '보호자에게 보낼 요약', summary);
    const ack = checkOf(form, '학생의 감정 체크인 원문이 아닌, 선생님이 작성한 요약임을 확인했습니다.', false);
    box.append(form);
    box.append(button('보호자에게 요약 공유', async () => {
      if (!recipient.value) { notice('보호자를 골라 주세요.', true); return; }
      if (!summary.value.trim()) { notice('보호자에게 보낼 요약을 입력해 주세요.', true); return; }
      if (!ack.checked) { notice('요약 내용과 공유 범위를 확인해 주세요.', true); return; }
      await api('guardian/wellbeing-summary', {class_id:classId, student_id:(active.find(link => link.id === recipient.value) || {}).student_id,
        guardian_link_id:recipient.value, period_start:start.value, period_end:end.value,
        summary:summary.value.trim(), confirmed:true});
      notice('보호자에게 마음 지원 요약을 공유했습니다.');
      await refresh();
    }));

    if (!safeList(summaries).length) {
      box.append(el('p', '아직 공유한 마음 지원 요약이 없습니다.', {className:'wb-empty'}));
    } else {
      for (const item of summaries) {
        const row = el('div', null, {className:'wb-guardian-row'});
        const info = el('div');
        info.append(el('strong', (item.student_name || '학생') + ' · ' + (item.guardian_name || '보호자')),
          el('p', (item.period_start || '') + ' ~ ' + (item.period_end || '') + ' · ' + (item.guardian_email || '')),
          el('p', item.summary || ''));
        row.append(info, button('공유 취소', async () => {
          if (!await appConfirm('보호자 화면에서 이 요약을 숨길까요?', { okLabel: '숨기기', danger: true })) return;
          await api('guardian/wellbeing-summary-revoke', {summary_id:item.id});
          notice('보호자에게 공유한 마음 지원 요약을 숨겼습니다.');
          await refresh();
        }, true));
        box.append(row);
      }
    }
  }
})();
