'use strict';
// The weekly calendar screen ("주간 일정", teacher and student). Moved out of essay.js as it is (plan 5-3); it uses the helpers and shared
// state essay.js declares at top level, so it must load after essay.js (서버/essay_bundle_manifest.py).
async function weeklyCalendarView(parent) {
  await leaveCurrentView();
  parent.replaceChildren();
  setNavContext(role==='teacher'?'수업하기':'내 수업',role==='teacher'?'주간 수업 달력':'주간 일정');
  renderPrimaryNav();

  let stopped = false;
  cleanup = () => { stopped = true; };
  let weekOffset = 0;
  let loading = true;
  let events = [];
  let errors = [];
  let missing = {assignments: 0, tasks: 0, announcements: 0};
  let scheduleEntries = [];
  let scheduleClasses = [];
  let editingScheduleId = null;
  // CALHOLI: national holidays (bundled file) for the teacher calendar only.
  let holidayData = null;
  let holidays = new Map();
  // CALMONTH: the week/month/year switch exists only on the teacher page that loaded teacher-calendar.js.
  // Everyone else keeps the plain week view below, untouched.
  const teacherCal = role === 'teacher' && typeof window !== 'undefined' && window.TeacherCalendar ? window.TeacherCalendar : null;
  const CAL_VIEW_KEY = 'thinkgrow-teacher-calendar-view';
  let calView = 'week';
  let cursor = new Date();
  let selectedDay = null;
  let selectedBar = '';
  let focusKey = '';
  let calItems = [];
  if (teacherCal) {
    try {
      const savedView = localStorage.getItem(CAL_VIEW_KEY);
      if (savedView === 'month' || savedView === 'year') calView = savedView;
    } catch (error) { calView = 'week'; }
  }

  const box = card(parent,'주간 ' + (role === 'teacher' ? '수업' : '일정') + ' 달력');
  const intro = el('p',role === 'teacher'
    ? '저장된 과제 시작·마감, 일반 과제 마감, 알림장 게시 시각과 학급 주간 시간표·게임/탐구 일정을 함께 보여 줍니다. 저장되지 않은 날짜나 교시는 임의로 만들지 않습니다.'
    : '이번 주에 할 과제와 알림장, 우리 반 시간표를 한눈에 볼 수 있어요.',{className:'week-calendar-note'});
  const scope = el('p',role === 'teacher'
    ? '내가 접근할 수 있는 모든 학급을 한 주에 모아 봅니다.'
    : '나에게 온 과제와 우리 반 일정만 보여요.',{className:'week-calendar-scope'});
  const controls = el('div',null,{className:'week-calendar-controls',role:'group',ariaLabel:'달력 주 이동'});
  const previous = button('이전 주',()=>{
    if (teacherCal && calView === 'year') { moveYear(-1); return; }
    if (teacherCal && calView === 'month') { moveMonth(-1); return; }
    weekOffset -= 1;renderView();
  },true);
  const today = button('이번 주',()=>{
    if (teacherCal && calView === 'year') { moveYear(0); return; }
    if (teacherCal && calView === 'month') { moveMonth(0); return; }
    weekOffset = 0;renderView();
  },true);
  const next = button('다음 주',()=>{
    if (teacherCal && calView === 'year') { moveYear(1); return; }
    if (teacherCal && calView === 'month') { moveMonth(1); return; }
    weekOffset += 1;renderView();
  },true);
  const range = el('p',null,{className:'week-calendar-range'});
  range.setAttribute('role','status');
  add(controls,previous,today,next,range);
  const legend = el('div',null,{className:'week-calendar-legend'});
  [['assignment-start','과제 시작'],['assignment-due','과제 마감'],['task-due','일반 과제 마감'],['announcement','알림장 게시'],['timetable','시간표'],['schedule-game','게임 일정'],['schedule-inquiry','탐구 일정'],['schedule-activity','활동 일정']].forEach(([kind,label])=>{
    legend.append(el('span',label,{className:'week-calendar-key week-calendar-key-'+kind}));
  });
  if (teacherCal) [['holiday','공휴일'],['academic','학사 일정']].forEach(([kind,label])=>{
    legend.append(el('span',label,{className:'week-calendar-key week-calendar-key-'+kind}));
  });
  const timetable = el('div',null,{className:'week-timetable'});
  const summary = el('p',null,{className:'week-calendar-summary'});
  summary.setAttribute('role','status');summary.setAttribute('aria-live','polite');
  const grid = el('div',null,{className:'week-calendar-grid',role:'list'});
  const editor = el('section',null,{className:'schedule-editor'});
  editor.hidden = role !== 'teacher';
  const notes = el('div',null,{className:'week-calendar-notes'});
  const refreshButton = button('일정 새로 고침',()=>{load();},true);
  const monthView = teacherCal ? el('div',null,{className:'tcal-month-view'}) : null;
  const monthGrid = teacherCal ? el('div',null,{className:'tcal-month-host'}) : null;
  const side = teacherCal ? el('section',null,{className:'tcal-side'}) : null;
  const yearView = teacherCal ? el('div',null,{className:'tcal-year-view'}) : null;
  if (teacherCal) {
    monthView.hidden = true;
    yearView.hidden = true;
    add(monthView,monthGrid,side);
    add(box,intro,scope,buildCalSwitch(),controls,legend,timetable,summary,grid,monthView,yearView,editor,notes,refreshButton);
  } else add(box,intro,scope,controls,legend,timetable,summary,grid,editor,notes,refreshButton);

  function parseSchedule(value) {
    return weeklyCalendarDate(value);
  }
  function classNameFor(id) {
    const room = (Array.isArray(classes) ? classes : []).find(candidate => candidate.id === id);
    return room?.name || '';
  }
  function assignmentStatusLabel(value) {
    if (value === 'scheduled') return '배포 예정';
    if (value === 'draft') return '초안';
    return assignmentStatus(value);
  }
  function generalTaskStatusLabel(task) {
    if (role === 'teacher') {
      return {draft:'초안',published:'배포됨',archived:'보관'}[task.status] || (task.status ? statusText(task.status) : '');
    }
    const record = task.record || {};
    return {assigned:'미완료',completed:'제출 완료',verified:'확인 완료',needs_revision:'보완 요청',exempted:'면제',cancelled:'취소'}[record.status] || (record.status ? statusText(record.status) : '');
  }
  function announcementStatusLabel(announcement) {
    if (role === 'teacher') return '게시';
    const read = announcement.read_status || {};
    if (read.acknowledged && !read.needs_recheck) return '확인 완료';
    return read.acknowledged ? '다시 확인 필요' : '확인 필요';
  }
  function scheduleKindLabel(kind) {
    return {timetable:'시간표',game:'게임 일정',inquiry:'탐구 일정',activity:'활동 일정',academic:'학사 일정'}[kind] || '일정';
  }
  function scheduleAcademicLabel(type) {
    return {vacation:'방학',closure:'재량휴업일',anniversary:'개교기념일',term_start:'학기 시작',term_end:'학기 끝',other:'기타'}[type] || '학사 일정';
  }
  function scheduleClassList() {
    const seen = new Set();
    const list = [];
    [...(Array.isArray(classes) ? classes : []), ...(Array.isArray(scheduleClasses) ? scheduleClasses : [])]
      .forEach(room => {
        if (!room || !room.id || seen.has(room.id)) return;
        seen.add(room.id);
        list.push({id:room.id,name:room.name || room.id});
      });
    return list;
  }
  const editorHeading = el('h3','시간표·활동 일정 등록');
  const editorHelp = el('p','시간표는 요일·교시가 매주 반복됩니다. 게임·탐구·활동 일정은 실제 날짜와 시각을 입력해야 저장됩니다. 저장하지 않은 값은 미정으로 남습니다.',{className:'week-calendar-note'});
  add(editor,editorHeading,editorHelp);
  const editorClass = field(editor,'학급','schedule_class_id','','select');
  const editorKind = field(editor,'종류','schedule_kind','','select');
  [['timetable','시간표'],['game','게임 일정'],['inquiry','탐구 일정'],['activity','활동 일정']]
    .concat(teacherCal ? [['academic','학사 일정']] : [])
    .forEach(([value,label]) => option(editorKind,value,label));
  const editorName = field(editor,'제목·과목','schedule_title');
  const timetableFields = el('div',null,{className:'schedule-fields'});
  const editorWeekday = field(timetableFields,'요일','schedule_weekday','','select');
  ['월요일','화요일','수요일','목요일','금요일','토요일','일요일']
    .forEach((label,index) => option(editorWeekday,String(index + 1),label));
  const editorPeriod = field(timetableFields,'교시','schedule_period','1','number');
  editorPeriod.min = '1'; editorPeriod.max = '12';
  const editorStartTime = field(timetableFields,'시작 시각','schedule_start_time','','time');
  const editorEndTime = field(timetableFields,'종료 시각','schedule_end_time','','time');
  const datedFields = el('div',null,{className:'schedule-fields'});
  const editorStartsAt = field(datedFields,'날짜·시작 시각','schedule_starts_at','','datetime-local');
  const editorEndsAt = field(datedFields,'날짜·종료 시각(선택)','schedule_ends_at','','datetime-local');
  const editorActivity = field(datedFields,'연결 활동 ID(선택)','schedule_activity_id');
  // CALHOLI: school-calendar days are date-only (vacation, closure, anniversary, term start/end).
  const academicFields = el('div',null,{className:'schedule-fields'});
  const editorAcademicType = field(academicFields,'세부 종류','schedule_academic_type','','select');
  [['vacation','방학'],['closure','재량휴업일'],['anniversary','개교기념일'],['term_start','학기 시작'],['term_end','학기 끝'],['other','기타']]
    .forEach(([value,label]) => option(editorAcademicType,value,label));
  const editorStartsOn = field(academicFields,'시작 날짜','schedule_starts_on','','date');
  const editorEndsOn = field(academicFields,'끝 날짜(비우면 시작 날짜와 같음)','schedule_ends_on','','date');
  const allClassesBox = el('div',null,{className:'schedule-all-classes'});
  const editorAllClasses = field(allClassesBox,'내 학급 모두에 넣기','schedule_all_classes',false,'checkbox');
  editorAllClasses.checked = false;
  add(academicFields,allClassesBox);
  // MENU-M12: the class's school year and term are set in the student list, not here.
  if(isCloudMode()){
    const termLink = el('div',null,{className:'schedule-term-link'});
    termLink.append(el('p','학급의 학년도·학기(1학기/2학기)는 우리 반 → 학생 명단·로그인에서 따로 정합니다.',{className:'utility-help'}),
      el('p','여기에 학기 날짜를 넣어도 저절로 바뀌지 않습니다.',{className:'utility-help'}),
      button('학생 명단·로그인 열기',()=>render('classes'),true));
    academicFields.append(termLink);
  }
  add(editor,timetableFields,datedFields,academicFields);
  const editorNotes = field(editor,'메모(선택)','schedule_notes','','textarea');
  const editorActions = el('div',null,{className:'schedule-editor-actions'});
  const saveScheduleButton = button('일정 저장',() => saveSchedule(), true);
  const cancelScheduleButton = button('입력 취소',() => resetScheduleEditor(), true);
  const deleteScheduleButton = button('이 일정 삭제',() => deleteSchedule(), true);
  add(editorActions,saveScheduleButton,cancelScheduleButton,deleteScheduleButton);
  add(editor,editorActions);
  if (role !== 'teacher') editor.replaceChildren();

  function refreshScheduleClassOptions() {
    const current = editorClass.value;
    editorClass.replaceChildren();
    const list = scheduleClassList();
    if (!list.length) option(editorClass,'','접근 가능한 학급 없음');
    list.forEach(room => option(editorClass,room.id,room.name));
    editorClass.value = list.some(room => room.id === current) ? current : (list[0]?.id || '');
  }
  function syncScheduleFields() {
    const isTimetable = editorKind.value === 'timetable';
    const isAcademic = editorKind.value === 'academic';
    timetableFields.hidden = !isTimetable;
    datedFields.hidden = isTimetable || isAcademic;
    academicFields.hidden = !isAcademic;
    allClassesBox.hidden = !isAcademic || !!editingScheduleId;
    deleteScheduleButton.hidden = !editingScheduleId;
  }
  function resetScheduleEditor() {
    editingScheduleId = null;
    editorHeading.textContent = '시간표·활동 일정 등록';
    refreshScheduleClassOptions();
    editorKind.value = 'timetable';
    editorName.value = '';
    editorWeekday.value = '1';
    editorPeriod.value = '1';
    editorStartTime.value = '';
    editorEndTime.value = '';
    editorStartsAt.value = '';
    editorEndsAt.value = '';
    editorActivity.value = '';
    editorAcademicType.value = 'vacation';
    editorStartsOn.value = '';
    editorEndsOn.value = '';
    editorAllClasses.checked = false;
    editorNotes.value = '';
    syncScheduleFields();
  }
  function openScheduleEditor(entry) {
    if (role !== 'teacher') return;
    editingScheduleId = entry?.id || null;
    editorHeading.textContent = entry ? scheduleKindLabel(entry.kind) + ' 수정' : '시간표·활동 일정 등록';
    refreshScheduleClassOptions();
    editorClass.value = entry?.class_id || editorClass.value;
    editorKind.value = entry?.kind || 'timetable';
    editorName.value = entry?.title || '';
    editorWeekday.value = String(entry?.weekday || 1);
    editorPeriod.value = String(entry?.period || 1);
    editorStartTime.value = entry?.start_time || '';
    editorEndTime.value = entry?.end_time || '';
    editorStartsAt.value = scheduleLocalInput(entry?.starts_at);
    editorEndsAt.value = scheduleLocalInput(entry?.ends_at);
    editorActivity.value = entry?.activity_id || '';
    editorAcademicType.value = entry?.academic_type || 'vacation';
    editorStartsOn.value = entry?.starts_on || '';
    editorEndsOn.value = entry?.ends_on && entry.ends_on !== entry.starts_on ? entry.ends_on : '';
    editorAllClasses.checked = false;
    editorNotes.value = entry?.notes || '';
    syncScheduleFields();
    editor.hidden = false;
    editor.scrollIntoView?.({behavior:'smooth',block:'nearest'});
  }
  async function saveSchedule() {
    const kind = editorKind.value;
    const payload = {
      class_id:editorClass.value, kind,
      title:editorName.value.trim(), notes:editorNotes.value,
    };
    if (!payload.class_id) { notice('학급을 선택해 주세요.',true); return; }
    if (kind === 'academic' && !payload.title) payload.title = scheduleAcademicLabel(editorAcademicType.value);
    if (!payload.title) { notice('제목·과목을 입력해 주세요.',true); return; }
    if (editingScheduleId) payload.id = editingScheduleId;
    if (kind === 'academic') {
      const startsOn = editorStartsOn.value;
      const endsOn = editorEndsOn.value || startsOn;
      if (!startsOn) { notice('시작 날짜를 입력해 주세요.',true); return; }
      const first = teacherCal ? teacherCal.parseDayKey(startsOn) : null;
      const last = teacherCal ? teacherCal.parseDayKey(endsOn) : null;
      if (!first || !last) { notice('시작 날짜와 끝 날짜를 확인해 주세요.',true); return; }
      if (last.getTime() < first.getTime()) { notice('끝 날짜는 시작 날짜와 같거나 이후여야 합니다.',true); return; }
      if (Math.round((Date.UTC(last.getFullYear(),last.getMonth(),last.getDate()) - Date.UTC(first.getFullYear(),first.getMonth(),first.getDate())) / 86400000) + 1 > 120) {
        notice('학사 일정은 최대 120일까지 넣을 수 있습니다.',true); return;
      }
      payload.academic_type = editorAcademicType.value;
      payload.starts_on = startsOn;
      payload.ends_on = endsOn;
      if (!editingScheduleId && editorAllClasses.checked) {
        const rooms = scheduleClassList();
        const failed = [];
        let saved = 0;
        for (const room of rooms) {
          try { await api('schedule-save',{...payload,class_id:room.id}); saved += 1; }
          catch (error) { failed.push(room.name); }
        }
        cancelScheduleButton.dataset.busy = 'false';
        resetScheduleEditor();
        await load();
        notice(failed.length
          ? '학사 일정을 ' + saved + '개 학급에 저장했습니다. 저장하지 못한 학급: ' + failed.join(', ')
          : '학사 일정을 ' + saved + '개 학급에 저장했습니다.',failed.length > 0);
        return;
      }
    } else if (kind === 'timetable') {
      payload.weekday = Number(editorWeekday.value);
      payload.period = Number(editorPeriod.value);
      if (editorStartTime.value) payload.start_time = editorStartTime.value;
      if (editorEndTime.value) payload.end_time = editorEndTime.value;
    } else {
      if (!editorStartsAt.value) { notice('날짜와 시작 시각을 입력해 주세요.',true); return; }
      const startsAt = new Date(editorStartsAt.value);
      if (!Number.isFinite(startsAt.getTime())) { notice('날짜와 시작 시각을 확인해 주세요.',true); return; }
      payload.starts_at = startsAt.toISOString();
      if (editorEndsAt.value) {
        const endsAt = new Date(editorEndsAt.value);
        if (!Number.isFinite(endsAt.getTime())) { notice('종료 시각을 확인해 주세요.',true); return; }
        payload.ends_at = endsAt.toISOString();
      }
      if (editorActivity.value.trim()) payload.activity_id = editorActivity.value.trim();
    }
    await api('schedule-save',payload);
    cancelScheduleButton.dataset.busy = 'false';
    resetScheduleEditor();
    await load();
  }
  async function deleteSchedule() {
    if (!editingScheduleId) return;
    if (!await appConfirm('이 일정을 삭제할까요? 과제·게임·탐구 자료 자체는 삭제되지 않습니다.',{okLabel:'삭제',danger:true})) return;
    await api('schedule-delete',{class_id:editorClass.value,id:editingScheduleId});
    resetScheduleEditor();
    await load();
  }
  editorKind.onchange = syncScheduleFields;
  syncScheduleFields();
  function scheduleLocalInput(value) {
    if (!value) return '';
    const date = new Date(value);
    if (!Number.isFinite(date.getTime())) return '';
    const pad = number => String(number).padStart(2,'0');
    return date.getFullYear() + '-' + pad(date.getMonth() + 1) + '-' + pad(date.getDate())
      + 'T' + pad(date.getHours()) + ':' + pad(date.getMinutes());
  }
  function renderTimetable() {
    timetable.replaceChildren();
    const heading = el('h3','주간 시간표');
    if (loading) {
      add(timetable,heading,el('p','시간표를 불러오는 중입니다.',{className:'week-calendar-note'}));
      return;
    }
    const slots = scheduleEntries.filter(entry => entry.kind === 'timetable');
    const note = el('p',slots.length
      ? '요일·교시가 같은 시간표는 매주 반복 표시됩니다.'
      : (role === 'teacher' ? '저장된 시간표가 없습니다. 빈 시간표를 임의로 만들지 않았습니다.' : '선생님이 아직 시간표를 올리지 않았어요.'),{className:'week-calendar-note'});
    if (!slots.length) { add(timetable,heading,note); return; }
    const weekdays = [1,2,3,4,5,6,7].filter(day => day <= 5 || slots.some(slot => slot.weekday === day));
    const maxPeriod = Math.max(1,...slots.map(slot => Number(slot.period) || 1));
    const table = el('table',null,{className:'week-timetable-table'});
    const head = el('thead'), headRow = el('tr');
    headRow.append(el('th','교시'));
    weekdays.forEach(day => headRow.append(el('th',['월','화','수','목','금','토','일'][day - 1] + '요일')));
    head.append(headRow); table.append(head);
    const body = el('tbody');
    for (let period = 1; period <= maxPeriod; period += 1) {
      const row = el('tr');
      row.append(el('th',period + '교시'));
      weekdays.forEach(day => {
        const slot = slots.find(item => Number(item.weekday) === day && Number(item.period) === period);
        const cell = el('td');
        if (slot) {
          const label = el('span',slot.title,{className:'week-timetable-title'});
          const time = el('span',[slot.start_time,slot.end_time].filter(Boolean).join('–') || '시간 미정',{className:'week-timetable-time'});
          const className = classNameFor(slot.class_id);
          const meta = el('span',className || '',{className:'week-timetable-class'});
          if (role === 'teacher') {
            const edit = button('수정',() => openScheduleEditor(slot), true);
            edit.className = 'week-timetable-edit';
            add(cell,label,time,meta,edit);
          } else add(cell,label,time,meta);
        } else cell.append(el('span','—',{className:'week-timetable-empty'}));
        row.append(cell);
      });
      body.append(row);
    }
    table.append(body);
    add(timetable,heading,note,table);
  }
  function addEvent(list, event) {
    const when = parseSchedule(event.when);
    if (!when) return false;
    list.push({...event, when});
    return true;
  }
  function buildEvents(assignments, tasks, announcements, schedules) {
    const rows = [];
    const missingCount = {assignments: 0, tasks: 0, announcements: 0, schedules: 0};
    (Array.isArray(assignments) ? assignments : []).forEach(assignment => {
      let scheduled = 0;
      const common = {
        keyPrefix: 'assignment:' + assignment.id,
        title: assignment.title || '이름 없는 과제',
        classId: assignment.class_id || '',
        className: classNameFor(assignment.class_id),
        status: assignmentStatusLabel(assignment.state),
        assignmentId: assignment.id,
        open: role === 'teacher'
          ? () => render('assignments')
          : () => studentAnswer($('workspace'), assignment.id),
        actionLabel: '과제 열기',
      };
      if (addEvent(rows,{...common,kind:'assignment-start',sourceLabel:'과제 시작',when:assignment.starts_at})) scheduled += 1;
      if (addEvent(rows,{...common,kind:'assignment-due',sourceLabel:'과제 마감',when:assignment.due_at})) scheduled += 1;
      if (!scheduled) missingCount.assignments += 1;
    });
    (Array.isArray(tasks) ? tasks : []).forEach(task => {
      if (!addEvent(rows,{
        kind:'task-due',sourceLabel:'일반 과제 마감',when:task.due_at,
        title:task.title || '일반 과제',classId:task.class_id || '',
        className:classNameFor(task.class_id),status:generalTaskStatusLabel(task),taskId:task.id,
        open:role === 'teacher' ? () => openAssignmentTab('general')
          : () => openUtilityPanel('tasks','내 기록·설정','내 할 일·알림장'),
        actionLabel:'과제 목록 열기',
      })) missingCount.tasks += 1;
    });
    (Array.isArray(announcements) ? announcements : []).forEach(announcement => {
      if (announcement.status && announcement.status !== 'published') return;
      const when = announcement.published_at;
      if (!when) { missingCount.announcements += 1; return; }
      addEvent(rows,{
        kind:'announcement',sourceLabel:'알림장 게시',when,
        title:announcement.title || '학급 알림',classId:announcement.class_id || '',
        className:classNameFor(announcement.class_id),status:announcementStatusLabel(announcement),
        announcementId:announcement.id,
        open:role === 'teacher' ? () => render('notices')
          : () => openUtilityPanel('tasks','내 기록·설정','내 할 일·알림장'),
        actionLabel:'알림장 열기',
      });
    });
    (Array.isArray(schedules) ? schedules : []).forEach(entry => {
      if (!entry || entry.kind === 'timetable') return;
      if (entry.kind === 'academic') {
        // CALHOLI: school-calendar days belong to the teacher calendar only; drawn as bands, not cards.
        if (role !== 'teacher' || !teacherCal) return;
        const first = teacherCal.parseDayKey(entry.starts_on);
        const last = teacherCal.parseDayKey(entry.ends_on || entry.starts_on);
        if (!first || !last || last.getTime() < first.getTime()) { missingCount.schedules += 1; return; }
        const range = teacherCal.spanRange({start:first,end:last});
        rows.push({
          keyPrefix:'schedule:' + entry.id,
          kind:'academic-' + (entry.academic_type || 'other'),
          sourceLabel:'학사 일정',when:first,spanStart:first,spanEnd:last,
          title:entry.title || scheduleAcademicLabel(entry.academic_type),
          classId:entry.class_id || '',className:entry.class_name || classNameFor(entry.class_id),
          status:scheduleAcademicLabel(entry.academic_type) + ' · ' + range,
          scheduleId:entry.id,open:() => openScheduleEditor(entry),actionLabel:'일정 수정',
        });
        return;
      }
      if (!addEvent(rows,{
        keyPrefix:'schedule:' + entry.id,
        kind:'schedule-' + entry.kind,sourceLabel:scheduleKindLabel(entry.kind),
        when:entry.starts_at,title:entry.title || scheduleKindLabel(entry.kind),
        classId:entry.class_id || '',className:entry.class_name || classNameFor(entry.class_id),
        status:entry.activity_id ? '활동 연결됨' : '활동 연결 미정',
        scheduleId:entry.id,
        open:role === 'teacher' ? () => openScheduleEditor(entry)
          : () => notice(entry.title + ' · ' + scheduleKindLabel(entry.kind)
              + (entry.starts_at ? ' · ' + weeklyCalendarTime(weeklyCalendarDate(entry.starts_at)) : '')),
        actionLabel:role === 'teacher' ? '일정 수정' : '일정 확인',
      })) missingCount.schedules += 1;
    });
    rows.sort((left,right) => left.when - right.when || String(left.title).localeCompare(String(right.title)));
    return {rows, missingCount};
  }
  async function loadClassScoped(action) {
    const rooms = Array.isArray(classes) ? classes : [];
    const results = await Promise.allSettled(rooms.map(room => api(action + '?class_id=' + encodeURIComponent(room.id))));
    const rows = [], failed = [];
    results.forEach((result,index) => {
      if (result.status === 'fulfilled' && Array.isArray(result.value)) {
        rows.push(...result.value.map(row => ({...row,class_id:row.class_id || rooms[index]?.id || ''})));
      } else {
        failed.push(rooms[index]?.name || '학급');
      }
    });
    return {rows,failed};
  }
  async function load() {
    if (stopped) return;
    loading = true;
    errors = [];
    renderView();
    const assignmentPromise = api('assignments').then(withProblemTitles);
    const taskPromise = role === 'teacher' ? loadClassScoped('general-tasks') : api('general-tasks');
    const announcementPromise = role === 'teacher' ? loadClassScoped('announcements') : api('announcements');
    const schedulePromise = api('schedules');
    const holidayPromise = teacherCal ? teacherCal.loadHolidays() : Promise.resolve(null);
    const [assignmentResult,taskResult,announcementResult,scheduleResult,holidayResult] = await Promise.allSettled([
      assignmentPromise,taskPromise,announcementPromise,schedulePromise,holidayPromise]);
    if (stopped) return;
    if (teacherCal && holidayResult.status === 'fulfilled' && holidayResult.value) {
      holidayData = holidayResult.value;
      holidays = teacherCal.holidayMap(holidayData);
    }
    if (assignmentResult.status === 'rejected') {
      errors.push('과제 일정을 불러오지 못했습니다: ' + (assignmentResult.reason?.message || '알 수 없는 오류'));
    }
    let taskRows = [];
    if (taskResult.status === 'fulfilled') {
      if (role === 'teacher') {
        taskRows = taskResult.value.rows;
        if (taskResult.value.failed.length) errors.push('일반 과제 일정 일부를 불러오지 못했습니다: ' + taskResult.value.failed.join(', '));
      } else taskRows = Array.isArray(taskResult.value) ? taskResult.value : [];
    } else {
      errors.push('일반 과제 일정을 불러오지 못했습니다: ' + (taskResult.reason?.message || '알 수 없는 오류'));
    }
    let announcementRows = [];
    if (announcementResult.status === 'fulfilled') {
      if (role === 'teacher') {
        announcementRows = announcementResult.value.rows;
        if (announcementResult.value.failed.length) errors.push('알림장 일부를 불러오지 못했습니다: ' + announcementResult.value.failed.join(', '));
      } else announcementRows = Array.isArray(announcementResult.value) ? announcementResult.value : [];
    } else {
      errors.push('알림장 일정을 불러오지 못했습니다: ' + (announcementResult.reason?.message || '알 수 없는 오류'));
    }
    const assignments = assignmentResult.status === 'fulfilled' && Array.isArray(assignmentResult.value)
      ? assignmentResult.value : [];
    if (scheduleResult.status === 'fulfilled') {
      scheduleEntries = Array.isArray(scheduleResult.value?.entries) ? scheduleResult.value.entries : [];
      scheduleClasses = Array.isArray(scheduleResult.value?.classes) ? scheduleResult.value.classes : [];
      if (role === 'teacher') refreshScheduleClassOptions();
    } else {
      scheduleEntries = [];
      scheduleClasses = [];
      errors.push('시간표·활동 일정을 불러오지 못했습니다: ' + (scheduleResult.reason?.message || '알 수 없는 오류'));
    }
    const built = buildEvents(assignments,taskRows,announcementRows,scheduleEntries);
    events = built.rows;
    missing = built.missingCount;
    loading = false;
    renderView();
  }
  // School-calendar spans are not cards: counts, day lists and the week list use these.
  function plainEvents() { return events.filter(event => !event.spanStart); }
  function dayTagsFor(day) {
    const tags = [];
    const holiday = holidays.get(weeklyCalendarDayKey(day));
    if (holiday) tags.push({text:holiday.name,kind:'holiday',label:'공휴일 ' + holiday.name});
    if (teacherCal) teacherCal.spansOnDay(teacherCal.academicSpans(events),day).forEach(span => tags.push({text:span.title,kind:'academic',label:'학사 일정 ' + span.title}));
    return tags;
  }
  function eventCard(event) {
    const item = el('article',null,{className:'week-event week-event-'+event.kind});
    item.dataset.eventKind = event.kind;
    item.dataset.eventId = event.keyPrefix;
    const head = el('div',null,{className:'week-event-head'});
    const time = el('time',weeklyCalendarTime(event.when),{dateTime:event.when.toISOString()});
    head.append(time,el('span',event.sourceLabel,{className:'week-event-source'}));
    const title = el('h4',event.title,{className:'week-event-title'});
    const meta = el('p',null,{className:'week-event-meta'});
    const metaParts = [event.status];
    if (event.className) metaParts.push(event.className);
    meta.textContent = metaParts.filter(Boolean).join(' · ');
    const open = button(event.actionLabel,event.open,true);
    open.className = 'week-event-open';
    add(item,head,title,meta,open);
    return item;
  }
  function saveCalView(value) {
    try { localStorage.setItem(CAL_VIEW_KEY,value); } catch (error) { /* the view just is not remembered */ }
  }
  function buildCalSwitch() {
    const wrap = el('div',null,{className:'tcal-switch'});
    wrap.setAttribute('role','radiogroup');
    wrap.setAttribute('aria-label','달력 보기');
    const values = ['week','month','year'];
    calItems = [['week','주'],['month','월'],['year','년']].map(([value,label]) => {
      const item = button(label,() => setView(value),true);
      item.className = 'tcal-switch-button';
      item.setAttribute('role','radio');
      item.dataset.view = value;
      return item;
    });
    wrap.onkeydown = event => {
      if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
      if (event.preventDefault) event.preventDefault();
      const index = values.indexOf(calView);
      const target = (index + (event.key === 'ArrowRight' ? 1 : 2)) % 3;
      setView(values[target]);
      calItems[target].focus();
    };
    add(wrap,...calItems);
    return wrap;
  }
  function weekOffsetFor(day) {
    const base = weeklyCalendarWeekStart(new Date());
    return Math.round((weeklyCalendarWeekStart(day).getTime() - base.getTime()) / 604800000);
  }
  function fadeIn() {
    [timetable,grid,monthView,yearView].forEach(node => {
      if (!node || node.hidden) return;
      node.classList.remove('tcal-fade');
      void node.offsetWidth;
      node.classList.add('tcal-fade');
    });
  }
  function setView(next) {
    if (!teacherCal || next === calView) return;
    const now = new Date();
    if (calView === 'week') {
      // Week to month or year: the month of today while this week is shown, otherwise the month that
      // holds the Monday of the week being viewed (for the year, that month sits in the school year shown).
      if (weekOffset === 0) {
        cursor = new Date(now.getFullYear(),now.getMonth(),1);
      } else {
        const monday = weeklyCalendarWeekStart(now);
        monday.setDate(monday.getDate() + weekOffset * 7);
        cursor = new Date(monday.getFullYear(),monday.getMonth(),1);
      }
      selectedDay = null;
      selectedBar = '';
    } else if (next === 'year') {
      // Month to year: the school year that holds the month being viewed (cursor already is that month).
      selectedDay = null;
      selectedBar = '';
    } else if (calView === 'year' && next === 'month') {
      // Year to month through the switch: the month of the cursor.
      selectedDay = null;
      selectedBar = '';
    } else if (next === 'week') {
      // Back to the week of the picked day (else the 1st, or today for this month).
      const inCursorMonth = selectedDay && selectedDay.getFullYear() === cursor.getFullYear() && selectedDay.getMonth() === cursor.getMonth();
      const thisMonth = cursor.getFullYear() === now.getFullYear() && cursor.getMonth() === now.getMonth();
      weekOffset = weekOffsetFor(inCursorMonth ? selectedDay : (thisMonth ? now : new Date(cursor.getFullYear(),cursor.getMonth(),1)));
    }
    calView = next;
    saveCalView(next);
    renderView();
    fadeIn();
  }
  function moveMonth(step) {
    const base = step === 0 ? new Date() : cursor;
    cursor = new Date(base.getFullYear(),base.getMonth() + step,1);
    selectedDay = null;
    selectedBar = '';
    renderView();
  }
  function moveYear(step) {
    // The cursor always stays a month of the school year on screen, so one year is exactly 12 months.
    const now = new Date();
    cursor = step === 0 ? new Date(now.getFullYear(),now.getMonth(),1) : new Date(cursor.getFullYear() + step,cursor.getMonth(),1);
    selectedDay = null;
    selectedBar = '';
    renderView();
  }
  function openMonthOf(year,month,day) {
    cursor = new Date(year,month,1);
    selectedDay = day ? new Date(day.getFullYear(),day.getMonth(),day.getDate()) : null;
    selectedBar = '';
    focusKey = day ? weeklyCalendarDayKey(day) : '';
    calView = 'month';
    saveCalView('month');
    renderView();
    fadeIn();
  }
  function openWeekOf(day) {
    weekOffset = weekOffsetFor(day);
    calView = 'week';
    saveCalView('week');
    renderView();
    fadeIn();
  }
  function renderView() {
    if (stopped) return;
    if (!teacherCal) { renderWeek(); return; }
    const isWeek = calView === 'week';
    const isMonth = calView === 'month';
    const isYear = calView === 'year';
    controls.hidden = false;
    summary.hidden = false;
    timetable.hidden = !isWeek;
    grid.hidden = !isWeek;
    monthView.hidden = !isMonth;
    yearView.hidden = !isYear;
    if (!isYear) yearView.replaceChildren();
    previous.textContent = isYear ? '이전 학년도' : isMonth ? '이전 달' : '이전 주';
    today.textContent = isYear ? '이번 학년도' : isMonth ? '이번 달' : '이번 주';
    next.textContent = isYear ? '다음 학년도' : isMonth ? '다음 달' : '다음 주';
    calItems.forEach(item => {
      const on = item.dataset.view === calView;
      item.setAttribute('aria-checked',on ? 'true' : 'false');
      item.setAttribute('tabindex',on ? '0' : '-1');
    });
    if (isWeek) renderWeek();
    else if (isMonth) renderMonthView();
    else renderYearView();
  }
  function renderMonthView() {
    const year = cursor.getFullYear(), month = cursor.getMonth();
    if (!selectedDay) {
      const now = new Date();
      selectedDay = now.getFullYear() === year && now.getMonth() === month ? new Date(now.getFullYear(),now.getMonth(),now.getDate()) : new Date(year,month,1);
    }
    range.textContent = year + '년 ' + (month + 1) + '월';
    const from = new Date(year,month,1).getTime(), to = new Date(year,month + 1,1).getTime();
    const monthEvents = plainEvents().filter(event => event.when.getTime() >= from && event.when.getTime() < to);
    const countOf = kind => monthEvents.filter(event => event.kind === kind).length;
    summary.textContent = loading
      ? '저장된 일정을 확인하는 중입니다.'
      : '이번 달 저장된 일정 ' + monthEvents.length + '개 · 과제 시작 ' + countOf('assignment-start') + ' · 과제 마감 ' + countOf('assignment-due')
        + ' · 일반 과제 마감 ' + countOf('task-due') + ' · 알림장 ' + countOf('announcement')
        + ' · 게임 일정 ' + countOf('schedule-game') + ' · 탐구 일정 ' + countOf('schedule-inquiry')
        + ' · 활동 일정 ' + countOf('schedule-activity') + ' · 주간 시간표 ' + scheduleEntries.filter(entry => entry.kind === 'timetable').length + '칸';
    teacherCal.renderMonth(monthGrid,{
      year, month, events: loading ? [] : events, holidays, today: new Date(),
      selectedKey: weeklyCalendarDayKey(selectedDay), focusKey, el,
      onSelectDay: day => {
        selectedDay = new Date(day.getFullYear(),day.getMonth(),day.getDate());
        selectedBar = '';
        cursor = new Date(selectedDay.getFullYear(),selectedDay.getMonth(),1);
        focusKey = weeklyCalendarDayKey(selectedDay);
        renderView();
      },
      onOpenBar: bar => {
        selectedDay = new Date(bar.start.getTime());
        selectedBar = bar.key;
        focusKey = '';
        renderView();
      },
      onMoveMonth: day => {
        selectedDay = new Date(day.getFullYear(),day.getMonth(),day.getDate());
        selectedBar = '';
        cursor = new Date(selectedDay.getFullYear(),selectedDay.getMonth(),1);
        focusKey = weeklyCalendarDayKey(selectedDay);
        renderView();
      },
    });
    focusKey = '';
    renderSide();
    renderMonthNotes();
  }
  function renderYearView() {
    const schoolYear = teacherCal.schoolYearOf(cursor);
    range.textContent = schoolYear + '학년도 (' + schoolYear + '년 3월 – ' + (schoolYear + 1) + '년 2월)';
    const from = new Date(schoolYear,2,1).getTime(), to = new Date(schoolYear + 1,2,1).getTime();
    const yearEvents = plainEvents().filter(event => event.when.getTime() >= from && event.when.getTime() < to);
    const countOf = kind => yearEvents.filter(event => event.kind === kind).length;
    summary.textContent = loading
      ? '저장된 일정을 확인하는 중입니다.'
      : '이번 학년도 저장된 일정 ' + yearEvents.length + '개 · 과제 시작 ' + countOf('assignment-start') + ' · 과제 마감 ' + countOf('assignment-due')
        + ' · 일반 과제 마감 ' + countOf('task-due') + ' · 알림장 ' + countOf('announcement')
        + ' · 게임 일정 ' + countOf('schedule-game') + ' · 탐구 일정 ' + countOf('schedule-inquiry')
        + ' · 활동 일정 ' + countOf('schedule-activity') + ' · 주간 시간표 ' + scheduleEntries.filter(entry => entry.kind === 'timetable').length + '칸';
    teacherCal.renderYear(yearView,{
      schoolYear, events: loading ? [] : events, holidays, holidayData: loading ? null : holidayData, today: new Date(), focusKey, el,
      onOpenMonth: (year,month) => openMonthOf(year,month,null),
      onOpenDay: day => openMonthOf(day.getFullYear(),day.getMonth(),day),
      onMoveYear: (step,day) => {
        // Keyboard past the first or last day, or Page Up/Down: the neighbouring school year, same day in focus.
        cursor = new Date(cursor.getFullYear() + step,cursor.getMonth(),1);
        selectedDay = null;
        selectedBar = '';
        focusKey = weeklyCalendarDayKey(day);
        renderView();
      },
    });
    focusKey = '';
    renderMonthNotes();
  }
  function renderMonthNotes() {
    notes.replaceChildren();
    if (loading) return;
    if (errors.length) {
      const warning = el('div',null,{className:'week-calendar-warning'});
      warning.setAttribute('role','alert');
      warning.append(el('strong','일부 일정을 불러오지 못했습니다.'));
      errors.forEach(message => warning.append(el('p',message)));
      warning.append(button('다시 시도',()=>load(),true));
      notes.append(warning);
    }
    const missingParts = [];
    if (missing.assignments) missingParts.push('과제 ' + missing.assignments + '개');
    if (missing.tasks) missingParts.push('일반 과제 ' + missing.tasks + '개');
    if (missing.announcements) missingParts.push('알림장 ' + missing.announcements + '개');
    if (missing.schedules) missingParts.push('활동 일정 ' + missing.schedules + '개');
    if (missingParts.length) {
      notes.append(el('p','시작·마감·게시 시각이 저장되지 않은 항목은 달력에 배치하지 않았습니다: ' + missingParts.join(', ') + '.',{className:'week-calendar-note'}));
    }
  }
  function renderSide() {
    side.replaceChildren();
    if (!selectedDay) return;
    const key = weeklyCalendarDayKey(selectedDay);
    const dayNames = ['일','월','화','수','목','금','토'];
    const head = el('div',null,{className:'tcal-side-head'});
    head.append(
      el('h3',(selectedDay.getMonth() + 1) + '월 ' + selectedDay.getDate() + '일 (' + dayNames[selectedDay.getDay()] + ')',{className:'tcal-side-title'}),
      button('이 주 보기',() => openWeekOf(selectedDay),true));
    side.append(head);
    const label = date => (date.getMonth() + 1) + '월 ' + date.getDate() + '일';
    const dayMs = selectedDay.getTime();
    const covering = teacherCal.assignmentBars(events).bars
      .filter(bar => bar.start.getTime() <= dayMs && dayMs <= bar.end.getTime())
      .sort((left,right) => (right.key === selectedBar) - (left.key === selectedBar));
    covering.forEach(bar => {
      const line = el('div',null,{className:'tcal-side-bar' + (bar.key === selectedBar ? ' is-focus' : '')});
      line.append(
        el('p','과제 ' + bar.title + ' · ' + label(bar.start) + ' 시작 · ' + label(bar.end) + ' 마감',{className:'tcal-side-bar-text'}),
        button('과제 열기',bar.startEvent.open,true));
      side.append(line);
    });
    const dayEvents = loading ? [] : plainEvents().filter(event => weeklyCalendarDayKey(event.when) === key);
    // CALHOLI: the holiday and school-calendar lines come first.
    const holiday = loading ? null : holidays.get(key);
    if (holiday) side.append(el('p','공휴일 · ' + holiday.name + (holiday.substitute ? ' (대체공휴일)' : ''),{className:'tcal-side-holiday'}));
    const daySpans = loading ? [] : teacherCal.spansOnDay(teacherCal.academicSpans(events),selectedDay);
    daySpans.forEach(span => {
      const line = el('div',null,{className:'tcal-side-academic'});
      line.append(
        el('p','학사 일정 · ' + span.title + ' · ' + teacherCal.academicTypeLabel(span.type) + ' · ' + teacherCal.spanRange(span),{className:'tcal-side-bar-text'}),
        button('일정 수정',span.event.open,true));
      side.append(line);
    });
    const list = el('div',null,{className:'week-calendar-day-events'});
    if (loading) list.append(el('p','일정을 불러오는 중입니다.',{className:'week-calendar-empty'}));
    else if (!dayEvents.length && !covering.length && !holiday && !daySpans.length) list.append(el('p','저장된 일정 없음',{className:'week-calendar-empty'}));
    else dayEvents.forEach(event => list.append(eventCard(event)));
    side.append(list);
  }
  function renderWeek() {
    if (stopped) return;
    const start = weeklyCalendarWeekStart(new Date());
    start.setDate(start.getDate() + weekOffset * 7);
    range.textContent = weeklyCalendarRangeLabel(start);
    grid.replaceChildren();
    const startMs = start.getTime();
    const end = new Date(start.getFullYear(),start.getMonth(),start.getDate() + 7);
    const endMs = end.getTime();
    const weekEvents = plainEvents().filter(event => event.when.getTime() >= startMs && event.when.getTime() < endMs);
    renderTimetable();
    const todayKey = weeklyCalendarDayKey(new Date());
    const weekdayNames = ['월요일','화요일','수요일','목요일','금요일','토요일','일요일'];
    for (let index = 0; index < 7; index += 1) {
      const day = new Date(start.getFullYear(),start.getMonth(),start.getDate() + index);
      const key = weeklyCalendarDayKey(day);
      const dayBox = el('section',null,{className:'week-calendar-day',role:'listitem'});
      dayBox.dataset.date = key;
      if (key === todayKey) dayBox.classList.add('is-today');
      const heading = el('h3',null,{className:'week-calendar-day-title'});
      heading.append(el('span',weekdayNames[index]),el('span',(day.getMonth() + 1) + '/' + day.getDate(),{className:'week-calendar-day-date'}));
      const dayEvents = weekEvents.filter(event => weeklyCalendarDayKey(event.when) === key);
      const list = el('div',null,{className:'week-calendar-day-events'});
      if (loading) {
        list.append(el('p','일정을 불러오는 중입니다.',{className:'week-calendar-empty'}));
      } else if (!dayEvents.length) {
        list.append(el('p','저장된 일정 없음',{className:'week-calendar-empty'}));
      } else {
        dayEvents.forEach(event => list.append(eventCard(event)));
      }
      add(dayBox,heading);
      // CALHOLI (teacher week only): holiday and school-calendar names under the weekday heading.
      const tags = teacherCal && !loading ? dayTagsFor(day) : [];
      if (tags.length) {
        const tagBox = el('p',null,{className:'tcal-week-tags'});
        tags.forEach(tag => {
          const node = el('span',tag.text,{className:'tcal-week-tag tcal-week-tag-' + tag.kind});
          node.setAttribute('aria-label',tag.label);
          tagBox.append(node);
        });
        dayBox.append(tagBox);
      }
      dayBox.append(list);
      grid.append(dayBox);
    }
    const startCount = weekEvents.filter(event => event.kind === 'assignment-start').length;
    const dueCount = weekEvents.filter(event => event.kind === 'assignment-due').length;
    const taskCount = weekEvents.filter(event => event.kind === 'task-due').length;
    const announcementCount = weekEvents.filter(event => event.kind === 'announcement').length;
    const gameScheduleCount = weekEvents.filter(event => event.kind === 'schedule-game').length;
    const inquiryScheduleCount = weekEvents.filter(event => event.kind === 'schedule-inquiry').length;
    const activityScheduleCount = weekEvents.filter(event => event.kind === 'schedule-activity').length;
    const timetableCount = scheduleEntries.filter(entry => entry.kind === 'timetable').length;
    summary.textContent = loading
      ? '저장된 일정을 확인하는 중입니다.'
      : role !== 'teacher'
      ? (weekEvents.length ? '이번 주 일정 ' + weekEvents.length + '개' + (dueCount + taskCount ? ' · 마감 ' + (dueCount + taskCount) + '개' : '') : '이번 주에는 아직 일정이 없어요.')
      : '이번 주 저장된 일정 ' + weekEvents.length + '개 · 과제 시작 ' + startCount + ' · 과제 마감 ' + dueCount
        + ' · 일반 과제 마감 ' + taskCount + ' · 알림장 ' + announcementCount
        + ' · 게임 일정 ' + gameScheduleCount + ' · 탐구 일정 ' + inquiryScheduleCount
        + ' · 활동 일정 ' + activityScheduleCount + ' · 주간 시간표 ' + timetableCount + '칸';
    notes.replaceChildren();
    if (!loading && errors.length) {
      const warning = el('div',null,{className:'week-calendar-warning'});
      warning.setAttribute('role','alert');
      warning.append(el('strong','일부 일정을 불러오지 못했습니다.'));
      errors.forEach(message => warning.append(el('p',message)));
      warning.append(button('다시 시도',()=>load(),true));
      notes.append(warning);
    }
    if (loading) return;
    const missingParts = [];
    if (missing.assignments) missingParts.push('과제 ' + missing.assignments + '개');
    if (missing.tasks) missingParts.push('일반 과제 ' + missing.tasks + '개');
    if (missing.announcements) missingParts.push('알림장 ' + missing.announcements + '개');
    if (missing.schedules) missingParts.push('활동 일정 ' + missing.schedules + '개');
    if (missingParts.length) {
      notes.append(el('p','시작·마감·게시 시각이 저장되지 않은 항목은 달력에 배치하지 않았습니다: ' + missingParts.join(', ') + '.',{className:'week-calendar-note'}));
    }
    if (!weekEvents.length && !errors.length) {
      notes.append(el('p',timetableCount
        ? '이번 주에 날짜가 지정된 일정은 없습니다. 위 주간 시간표만 저장되어 있습니다.'
        : '이번 주에 저장된 시작·마감·게시 일정이 없습니다. 수업 시간표나 계획을 임의로 채우지 않았습니다.',{className:'week-calendar-empty-week'}));
    }
    notes.append(el('p','시간표는 요일·교시가 매주 반복되는 학급 일정입니다. 게임·탐구 일정은 연결된 활동 ID가 없으면 활동 연결 미정으로 표시하며, 날짜가 저장되지 않은 항목은 임의로 배치하지 않습니다.',{className:'week-calendar-note'}));
  }
  renderView();
  await load();
}
