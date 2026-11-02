const CATEGORY_LABELS = {
  academic: '수업·학사',
  event: '행사',
  exam: '시험',
  holiday: '휴업·휴일',
  other: '기타'
};

const MEAL_LABELS = {
  breakfast: '조식',
  lunch: '중식',
  dinner: '석식',
  snack: '간식'
};

const WEEKDAYS = ['일', '월', '화', '수', '목', '금', '토'];
const ROLE_LABELS = { school_admin: '학교 관리자', staff: '교직원' };

const state = {
  config: null,
  session: null,
  access: null,
  today: '',
  tab: 'schedules',
  schedule: { month: '', date: '', items: [] },
  meal: { month: '', date: '', items: [] },
  neis: {
    view: 'school', mapping: null, profile: null, loaded: false, editing: false,
    searchResults: [], calendarMonth: '', calendarItems: [], mealDate: '', mealItems: [],
    timetableDate: '', timetableGrade: '1', timetableClass: '1', timetableItems: []
  }
};

let scheduleRequest = 0;
let mealRequest = 0;
let saving = false;

const $ = id => document.getElementById(id);

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function pad2(value) {
  return String(value).padStart(2, '0');
}

function shiftMonth(month, delta) {
  const [year, monthNumber] = month.split('-').map(Number);
  const shifted = new Date(Date.UTC(year, monthNumber - 1 + delta, 1));
  return `${shifted.getUTCFullYear()}-${pad2(shifted.getUTCMonth() + 1)}`;
}

function monthInfo(month) {
  const [year, monthNumber] = month.split('-').map(Number);
  const first = new Date(Date.UTC(year, monthNumber - 1, 1));
  const days = new Date(Date.UTC(year, monthNumber, 0)).getUTCDate();
  return { firstWeekday: first.getUTCDay(), days, year, monthNumber };
}

function monthLabel(month) {
  const [year, monthNumber] = month.split('-').map(Number);
  return `${year}년 ${monthNumber}월`;
}

function dateLabel(date) {
  if (!date) return '';
  const [year, month, day] = date.split('-').map(Number);
  const weekday = WEEKDAYS[new Date(Date.UTC(year, month - 1, day)).getUTCDay()];
  return `${year}년 ${month}월 ${day}일 (${weekday})`;
}

function formatStamp(value) {
  if (!value) return '';
  const at = new Date(value);
  if (Number.isNaN(at.getTime())) return '';
  try {
    return new Intl.DateTimeFormat('ko-KR', {
      timeZone: 'Asia/Seoul',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hourCycle: 'h23'
    }).format(at);
  } catch {
    return at.toISOString();
  }
}

function timeRange(item) {
  if (item.startTime && item.endTime) return `${item.startTime}–${item.endTime}`;
  if (item.startTime) return `${item.startTime}부터`;
  if (item.endTime) return `${item.endTime}까지`;
  return '시간 미지정';
}

async function api(path, { method = 'GET', body } = {}) {
  const response = await fetch(path, {
    method,
    credentials: 'same-origin',
    cache: 'no-store',
    headers: {
      Accept: 'application/json',
      ...(body === undefined ? {} : { 'Content-Type': 'application/json' })
    },
    body: body === undefined ? undefined : JSON.stringify(body)
  });
  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }
  return { ok: response.ok, status: response.status, data };
}

function errorMessage(result, fallback) {
  return result?.data?.error?.message || fallback;
}

function setStatus(text, tone = '', retry = null) {
  const box = $('status');
  box.textContent = '';
  box.dataset.tone = tone;
  box.hidden = !text;
  if (!text) return;
  box.append(el('span', '', text));
  if (retry) {
    const button = el('button', 'button small', '다시 확인');
    button.type = 'button';
    button.addEventListener('click', () => {
      button.disabled = true;
      retry();
    });
    box.append(button);
  }
}

function showUnavailable(message, retry = init) {
  $('app-panel').hidden = true;
  $('login-panel').hidden = true;
  $('identity').hidden = true;
  setStatus(message || '서버에 연결하지 못했습니다. 잠시 후 다시 시도해 주세요.', 'error', retry);
}

function showLogin(message) {
  $('app-panel').hidden = true;
  $('identity').hidden = true;
  $('login-panel').hidden = false;
  $('schedule-dialog').close();
  $('meal-dialog').close();
  setStatus('', '');
  const messageNode = $('login-message');
  messageNode.textContent = message || '학교 일정과 급식 정보를 관리하려면 로그인해 주세요.';
  renderDevAccounts();
}

function renderDevAccounts() {
  const config = state.config;
  const container = $('dev-accounts');
  const list = $('dev-account-list');
  list.textContent = '';
  const accounts = config?.devAccounts || [];
  const authMode = config?.auth?.mode;
  const storageMode = config?.storage?.mode;
  const development = authMode === 'development' && storageMode === 'development-file' && accounts.length > 0;
  const ssoLogin = $('sso-login');
  if (ssoLogin) ssoLogin.hidden = authMode !== 'thinkgrow_oidc';

  container.hidden = !development;
  $('login-help').hidden = development || authMode === 'thinkgrow_oidc';
  if (!development) {
    if (authMode === 'thinkgrow_oidc' && storageMode === 'firestore') {
      $('login-message').textContent = 'ThinkGrow 계정으로 로그인합니다. 교직원은 학교 관리자가 B21 열람 권한을 부여한 경우에만 자료를 볼 수 있습니다.';
    } else if (config?.environment === 'production') {
      $('login-message').textContent = '운영 인증과 저장소가 아직 연결되지 않았습니다. ThinkGrow SSO와 운영 데이터베이스가 준비되면 로그인할 수 있습니다.';
    } else if (authMode === 'development' && storageMode !== 'development-file') {
      $('login-message').textContent = '개발용 저장소가 설정되지 않아 로그인할 수 없습니다. B21_DEV_STORAGE=file 을 지정해 다시 실행해 주세요.';
    } else if (storageMode === 'development-file' && authMode !== 'development') {
      $('login-message').textContent = '개발용 인증이 설정되지 않았습니다. B21_DEV_AUTH=1 을 지정해 다시 실행해 주세요.';
    } else {
      $('login-message').textContent = '개발용 인증과 저장소가 모두 설정되지 않았습니다. README의 로컬 개발 실행 방법을 확인해 주세요.';
    }
    return;
  }

  for (const account of accounts) {
    const item = el('li');
    const info = el('div');
    info.append(el('div', 'account-name', account.name));
    const schoolNames = account.schools.map(school => school.name).join(', ');
    info.append(el('div', 'account-meta', `${ROLE_LABELS[account.role] || account.role} · ${schoolNames}`));
    const button = el('button', 'button small', '이 계정으로 로그인');
    button.type = 'button';
    button.addEventListener('click', () => {
      button.disabled = true;
      login(account, button);
    });
    item.append(info, button);
    list.append(item);
  }
}

async function login(account, button) {
  setStatus('로그인하는 중입니다.');
  try {
    const result = await api('/api/auth/dev-login', {
      method: 'POST',
      body: { accountId: account.id, schoolId: account.schools[0]?.id }
    });
    if (!result.ok) {
      setStatus(errorMessage(result, '로그인하지 못했습니다.'), 'error', init);
      if (button) button.disabled = false;
      return;
    }
    setStatus('');
    await applySession(result.data, { reload: true });
  } catch {
    setStatus('네트워크 오류로 로그인하지 못했습니다. 연결을 확인하고 다시 시도해 주세요.', 'error', init);
    if (button) button.disabled = false;
  }
}

async function logout() {
  const button = $('logout-button');
  button.disabled = true;
  try {
    await api('/api/auth/logout', { method: 'POST', body: {} });
  } catch {
    // 쿠키가 이미 없을 수 있으므로 로그아웃 실패는 화면 전환을 막지 않는다.
  }
  button.disabled = false;
  state.session = null;
  state.access = null;
  state.schedule = { month: '', date: '', items: [] };
  state.meal = { month: '', date: '', items: [] };
  state.neis = { ...state.neis, mapping: null, profile: null, loaded: false, searchResults: [], calendarItems: [], mealItems: [], timetableItems: [] };
  showLogin('로그아웃했습니다.');
}

function populateIdentity(session) {
  $('identity').hidden = false;
  $('identity-name').textContent = `${session.name} (${ROLE_LABELS[session.role] || session.role})`;
  const activeSchool = session.schools.find(school => school.id === session.activeSchoolId);
  const schoolLabel = $('identity-school');
  schoolLabel.textContent = activeSchool ? activeSchool.name : '';
  const select = $('school-select');
  select.textContent = '';
  if (session.schools.length > 1) {
    for (const school of session.schools) {
      select.append(new Option(school.name, school.id, false, school.id === session.activeSchoolId));
    }
    select.hidden = false;
    schoolLabel.hidden = true;
  } else {
    select.hidden = true;
    schoolLabel.hidden = false;
  }
}

async function applySession(payload, { reload = false } = {}) {
  state.session = payload.user;
  state.access = payload.access;
  state.today = payload.today;
  if (!state.schedule.month) {
    state.schedule.month = payload.today.slice(0, 7);
    state.schedule.date = payload.today;
    state.meal.month = payload.today.slice(0, 7);
    state.meal.date = '';
  }
  if (!state.neis.calendarMonth) state.neis.calendarMonth = payload.today.slice(0, 7);
  if (!state.neis.mealDate) state.neis.mealDate = payload.today;
  if (!state.neis.timetableDate) state.neis.timetableDate = payload.today;
  $('login-panel').hidden = true;
  $('app-panel').hidden = false;
  populateIdentity(payload.user);
  renderMonthLabels();

  if (!payload.access.canRead) {
    $('no-access').hidden = false;
    $('schedules-view').hidden = true;
    $('meals-view').hidden = true;
    $('neis-view').hidden = true;
    $('tab-schedules').hidden = true;
    $('tab-meals').hidden = true;
    $('tab-neis').hidden = true;
    $('no-access-message').textContent = payload.access.reason === 'STAFF_NOT_DELEGATED'
      ? '교직원 열람 권한이 아직 위임되지 않았습니다. 학교 관리자에게 이 학교의 일정·급식 열람 권한을 요청해 주세요.'
      : '이 계정으로는 B21 학교 운영 자료를 볼 수 없습니다. 필요한 경우 학교 관리자에게 문의해 주세요.';
    setStatus('');
    return;
  }

  $('no-access').hidden = true;
  $('tab-schedules').hidden = false;
  $('tab-meals').hidden = false;
  $('tab-neis').hidden = false;
  syncAdminControls();
  switchTab(state.tab, { force: reload });
}

function clearErrorStatus() {
  if ($('status').dataset.tone === 'error') setStatus('');
}

function switchTab(tab, { force = false } = {}) {
  state.tab = tab;
  const schedulesActive = tab === 'schedules';
  const mealsActive = tab === 'meals';
  const neisActive = tab === 'neis';
  $('tab-schedules').setAttribute('aria-selected', String(schedulesActive));
  $('tab-meals').setAttribute('aria-selected', String(mealsActive));
  $('tab-neis').setAttribute('aria-selected', String(neisActive));
  $('schedules-view').hidden = !schedulesActive;
  $('meals-view').hidden = !mealsActive;
  $('neis-view').hidden = !neisActive;
  if (schedulesActive && (force || !state.schedule.month)) loadSchedules();
  if (mealsActive && (force || !state.meal.month)) loadMeals();
  if (neisActive && (force || !state.neis.loaded)) loadNeisSchool();
}

function renderMonthLabels() {
  $('schedule-month').textContent = monthLabel(state.schedule.month || state.today.slice(0, 7));
  $('meal-month').textContent = monthLabel(state.meal.month || state.today.slice(0, 7));
  $('meal-date-filter').value = state.meal.date || '';
}

function showSchedulesLoading(loading) {
  $('schedule-loading').hidden = !loading;
}

function showMealsLoading(loading) {
  $('meal-loading').hidden = !loading;
}

async function loadSchedules() {
  if (!state.access?.canRead) return;
  const request = ++scheduleRequest;
  showSchedulesLoading(true);
  $('schedule-empty').hidden = true;
  try {
    const result = await api(`/api/schedules?month=${encodeURIComponent(state.schedule.month)}`);
    if (request !== scheduleRequest) return;
    if (result.status === 401) {
      showLogin('로그인 시간이 만료되었습니다. 다시 로그인해 주세요.');
      return;
    }
    if (result.status === 403) {
      handleForbidden(result);
      return;
    }
    if (!result.ok || !Array.isArray(result.data?.items)) {
      setStatus(errorMessage(result, '일정을 불러오지 못했습니다.'), 'error', loadSchedules);
      showSchedulesLoading(false);
      return;
    }
    state.schedule.items = result.data.items;
    state.access = { ...state.access, ...result.data.permissions };
    if (!state.schedule.date || !state.schedule.date.startsWith(state.schedule.month)) {
      state.schedule.date = state.today.startsWith(state.schedule.month) ? state.today : `${state.schedule.month}-01`;
    }
    showSchedulesLoading(false);
    clearErrorStatus();
    syncAdminControls();
    renderCalendar();
    renderScheduleList();
  } catch {
    if (request !== scheduleRequest) return;
    showSchedulesLoading(false);
    setStatus('네트워크 오류로 일정을 불러오지 못했습니다. 연결을 확인해 주세요.', 'error', loadSchedules);
  }
}

function handleForbidden(result) {
  state.access = { ...(state.access || {}), canRead: false, canWrite: false };
  setStatus('');
  showSchedulesLoading(false);
  showMealsLoading(false);
  $('no-access').hidden = false;
  $('no-access-message').textContent = errorMessage(result, '이 학교 자료를 볼 권한이 없습니다.');
  $('schedules-view').hidden = true;
  $('meals-view').hidden = true;
  $('neis-view').hidden = true;
  $('tab-schedules').hidden = true;
  $('tab-meals').hidden = true;
  $('tab-neis').hidden = true;
  syncAdminControls();
}

function renderCalendar() {
  const grid = $('schedule-calendar');
  grid.textContent = '';
  const month = state.schedule.month;
  const { firstWeekday, days, year, monthNumber } = monthInfo(month);

  for (let index = 0; index < 7; index += 1) {
    const head = el('div', 'weekday' + (index === 0 ? ' sun' : index === 6 ? ' sat' : ''), WEEKDAYS[index]);
    grid.append(head);
  }

  const byDate = new Map();
  for (const item of state.schedule.items) {
    if (!byDate.has(item.date)) byDate.set(item.date, []);
    byDate.get(item.date).push(item);
  }

  for (let blank = 0; blank < firstWeekday; blank += 1) {
    grid.append(el('div', 'calendar-day blank'));
  }

  for (let day = 1; day <= days; day += 1) {
    const date = `${year}-${pad2(monthNumber)}-${pad2(day)}`;
    const items = byDate.get(date) || [];
    const button = el('button', 'calendar-day');
    button.type = 'button';
    button.dataset.date = date;
    if (date === state.today) button.classList.add('today');
    if (date === state.schedule.date) button.classList.add('selected');
    button.append(el('span', 'day-number', day));
    if (items.length) {
      button.append(el('span', 'day-count', `${items.length}건`));
      button.append(el('span', 'day-title', items[0].title));
    }
    button.setAttribute('aria-label', `${dateLabel(date)}, 일정 ${items.length}건`);
    button.setAttribute('aria-pressed', String(date === state.schedule.date));
    button.addEventListener('click', () => {
      state.schedule.date = date;
      renderCalendar();
      renderScheduleList();
    });
    grid.append(button);
  }
}

function renderScheduleList() {
  const list = $('schedule-list');
  const empty = $('schedule-empty');
  list.textContent = '';
  const date = state.schedule.date;
  $('schedule-date-title').textContent = date ? dateLabel(date) : '날짜를 선택해 주세요';
  const items = state.schedule.items.filter(item => item.date === date);
  empty.hidden = items.length > 0;
  empty.textContent = state.access?.canRead
    ? '이 날짜에 등록된 일정이 없습니다.'
    : '일정을 볼 권한이 없습니다.';

  for (const item of items) {
    const row = el('li', 'record');
    const head = el('div', 'record-head');
    head.append(el('span', 'badge', CATEGORY_LABELS[item.category] || '기타'));
    head.append(el('span', 'record-time', timeRange(item)));
    head.append(el('strong', '', item.title));
    row.append(head);
    if (item.note) row.append(el('p', 'record-note', item.note));
    row.append(el('p', 'record-meta', `수정 ${item.updatedBy || item.createdBy || '-'} · ${formatStamp(item.updatedAt || item.createdAt)}`));
    row.append(historyDetails(item, '일정'));

    if (state.access?.canWrite) {
      const actions = el('div', 'record-actions');
      const edit = el('button', 'button small', '수정');
      edit.type = 'button';
      edit.addEventListener('click', () => openScheduleDialog(item));
      const remove = el('button', 'button small danger', '삭제');
      remove.type = 'button';
      remove.addEventListener('click', () => deleteSchedule(item));
      actions.append(edit, remove);
      row.append(actions);
    }
    list.append(row);
  }
}

function historyDetails(record, label) {
  const history = Array.isArray(record.history) ? [...record.history].reverse() : [];
  const details = el('details');
  details.append(el('summary', '', `변경 이력 ${history.length}건`));
  if (!history.length) {
    details.append(el('p', 'muted', '기록된 변경 이력이 없습니다.'));
    return details;
  }
  const list = el('ul');
  for (const entry of history.slice(0, 10)) {
    const action = entry.action === 'created' ? '등록' : '수정';
    list.append(el('li', '', `${action} · ${entry.by || '-'} · ${formatStamp(entry.at)}`));
  }
  details.append(list);
  if (history.length > 10) details.append(el('p', 'muted', '최근 10건만 표시합니다.'));
  details.append(el('p', 'muted', `${label} 변경 시각은 한국 시간 기준입니다.`));
  return details;
}

async function loadMeals() {
  if (!state.access?.canRead) return;
  const request = ++mealRequest;
  showMealsLoading(true);
  $('meal-empty').hidden = true;
  try {
    const result = await api(`/api/meals?month=${encodeURIComponent(state.meal.month)}`);
    if (request !== mealRequest) return;
    if (result.status === 401) {
      showLogin('로그인 시간이 만료되었습니다. 다시 로그인해 주세요.');
      return;
    }
    if (result.status === 403) {
      handleForbidden(result);
      return;
    }
    if (!result.ok || !Array.isArray(result.data?.items)) {
      setStatus(errorMessage(result, '급식 정보를 불러오지 못했습니다.'), 'error', loadMeals);
      showMealsLoading(false);
      return;
    }
    state.meal.items = result.data.items;
    state.access = { ...state.access, ...result.data.permissions };
    showMealsLoading(false);
    clearErrorStatus();
    syncAdminControls();
    renderMonthLabels();
    renderMeals();
  } catch {
    if (request !== mealRequest) return;
    showMealsLoading(false);
    setStatus('네트워크 오류로 급식 정보를 불러오지 못했습니다. 연결을 확인해 주세요.', 'error', loadMeals);
  }
}

function renderMeals() {
  const list = $('meal-list');
  const empty = $('meal-empty');
  list.textContent = '';
  const date = state.meal.date;
  const items = date
    ? state.meal.items.filter(item => item.date === date)
    : state.meal.items;
  $('meal-list-title').textContent = date ? `${dateLabel(date)} 급식` : `${monthLabel(state.meal.month)} 급식`;
  empty.hidden = items.length > 0;
  empty.textContent = '이 기간에 등록된 급식 정보가 없습니다.';

  for (const item of items) {
    const row = el('li', 'record');
    const head = el('div', 'record-head');
    const type = MEAL_LABELS[item.mealType] || item.mealType;
    head.append(el('span', `badge type-${item.mealType}`, type));
    head.append(el('span', 'record-time', dateLabel(item.date)));
    row.append(head);
    row.append(el('p', 'record-note', item.menu));
    if (item.note) row.append(el('p', 'record-note', item.note));
    row.append(el('p', 'record-meta', `수정 ${item.updatedBy || item.createdBy || '-'} · ${formatStamp(item.updatedAt || item.createdAt)}`));
    row.append(historyDetails(item, '급식'));

    if (state.access?.canWrite) {
      const actions = el('div', 'record-actions');
      const edit = el('button', 'button small', '수정');
      edit.type = 'button';
      edit.addEventListener('click', () => openMealDialog(item));
      const remove = el('button', 'button small danger', '삭제');
      remove.type = 'button';
      remove.addEventListener('click', () => deleteMeal(item));
      actions.append(edit, remove);
      row.append(actions);
    }
    list.append(row);
  }
}

function setNeisStatus(text, tone = '') {
  const box = $('neis-status');
  box.textContent = text || '';
  box.dataset.tone = tone;
  box.hidden = !text;
}

async function neisRequest(path, fallback) {
  try {
    const result = await api(path);
    if (result.status === 401) {
      showLogin('로그인 시간이 만료되었습니다. 다시 로그인해 주세요.');
      return null;
    }
    if (result.status === 403) {
      handleForbidden(result);
      return null;
    }
    if (!result.ok) {
      setNeisStatus(errorMessage(result, fallback), 'error');
      return null;
    }
    setNeisStatus('');
    return result.data;
  } catch {
    setNeisStatus('나이스 공개자료에 연결하지 못했습니다. 잠시 후 다시 시도해 주세요.', 'error');
    return null;
  }
}

function switchNeisView(view) {
  state.neis.view = view;
  const names = ['school', 'timetable', 'calendar', 'meals'];
  for (const name of names) {
    const active = name === view;
    $(`neis-tab-${name}`).setAttribute('aria-selected', String(active));
    $(`neis-${name}-view`).hidden = !active;
    $(`neis-tab-${name}`).disabled = name !== 'school' && !state.neis.mapping;
  }
  if (!state.neis.mapping && view !== 'school') {
    setNeisStatus('먼저 학교 관리자가 나이스 학교를 연결해야 합니다.', 'warning');
    return;
  }
  setNeisStatus('');
  syncNeisInputs();
  if (view === 'school' && !state.neis.loaded) loadNeisSchool();
  if (view === 'timetable') searchNeisTimetable();
  if (view === 'calendar') searchNeisCalendar();
  if (view === 'meals') searchNeisMeals();
}

function syncNeisInputs() {
  $('neis-calendar-month').value = state.neis.calendarMonth || state.today.slice(0, 7);
  $('neis-meals-date').value = state.neis.mealDate || state.today;
  $('neis-timetable-date').value = state.neis.timetableDate || state.today;
  $('neis-timetable-grade').value = state.neis.timetableGrade || '1';
  $('neis-timetable-class').value = state.neis.timetableClass || '1';
}

async function loadNeisSchool() {
  setNeisStatus('연결된 나이스 학교를 확인하고 있습니다.');
  const result = await neisRequest('/api/neis/school', '연결된 학교를 불러오지 못했습니다.');
  if (!result) return;
  state.neis.mapping = result.item || null;
  state.neis.loaded = true;
  state.neis.editing = !state.neis.mapping;
  renderNeisSchool();
  if (!state.neis.mapping) {
    setNeisStatus(state.access?.canWrite
      ? '나이스 학교를 검색해 연결해 주세요. 이 연결은 현재 학교의 B21 계정에만 적용됩니다.'
      : '학교 관리자가 나이스 학교 연결을 완료하면 이곳에서 공개자료를 볼 수 있습니다.', 'warning');
    return;
  }
  const profile = await neisRequest('/api/neis/school-info', '나이스 학교 정보를 불러오지 못했습니다.');
  if (profile?.item) {
    state.neis.profile = profile.item;
    renderNeisSchool();
  }
}

function appendSchoolField(parent, label, value) {
  if (!value) return;
  const cell = el('div');
  cell.append(el('dt', '', label), el('dd', '', value));
  parent.append(cell);
}

function renderNeisSchool() {
  const mapping = state.neis.mapping;
  const profile = state.neis.profile || mapping;
  const canWrite = Boolean(state.access?.canWrite);
  const formVisible = canWrite && (!mapping || state.neis.editing);
  $('neis-school-empty').hidden = Boolean(mapping);
  if (!mapping && !canWrite) $('neis-school-empty').textContent = '학교 관리자가 나이스 학교를 연결해야 공개자료를 볼 수 있습니다.';
  else $('neis-school-empty').textContent = '아직 나이스 학교가 연결되지 않았습니다.';
  $('neis-school-summary').textContent = '';
  $('neis-school-summary').hidden = !mapping;
  $('neis-school-change').hidden = !mapping || !canWrite || state.neis.editing;
  $('neis-school-search-form').hidden = !formVisible;
  $('neis-school-cancel').hidden = !mapping || !state.neis.editing;
  $('neis-school-hint').hidden = !formVisible;
  $('neis-school-results').hidden = !formVisible || state.neis.searchResults.length === 0;
  if (profile) {
    const summary = $('neis-school-summary');
    appendSchoolField(summary, '학교명', profile.name);
    appendSchoolField(summary, '학교 종류', profile.schoolKind);
    appendSchoolField(summary, '소재지', profile.location);
    appendSchoolField(summary, '주소', profile.address);
    appendSchoolField(summary, '전화번호', profile.phone);
    appendSchoolField(summary, '홈페이지', profile.homepage);
    appendSchoolField(summary, '교육청', profile.officeName);
    appendSchoolField(summary, '개교일', profile.openingDate);
    const timestamp = profile.checkedAt || profile.sourceUpdatedAt || profile.linkedAt;
    if (timestamp) appendSchoolField(summary, '자료 확인 시각', formatStamp(timestamp));
  } else if (mapping) {
    appendSchoolField($('neis-school-summary'), '연결된 나이스 코드', `${mapping.officeCode} · ${mapping.schoolCode}`);
    if (mapping.linkedAt) appendSchoolField($('neis-school-summary'), '연결 시각', formatStamp(mapping.linkedAt));
  }
  renderNeisSchoolResults();
  for (const name of ['timetable', 'calendar', 'meals']) {
    $(`neis-tab-${name}`).disabled = !mapping;
  }
}

function renderNeisSchoolResults() {
  const list = $('neis-school-results');
  list.textContent = '';
  for (const item of state.neis.searchResults) {
    const row = el('li');
    const info = el('div');
    info.append(el('div', 'neis-result-name', item.name));
    info.append(el('div', 'neis-result-meta', [item.schoolKind, item.address || item.location, item.officeName].filter(Boolean).join(' · ')));
    const button = el('button', 'button small primary', '이 학교 연결');
    button.type = 'button';
    button.addEventListener('click', () => linkNeisSchool(item, button));
    row.append(info, button);
    list.append(row);
  }
  list.hidden = state.neis.searchResults.length === 0 || !state.access?.canWrite;
}

async function searchNeisSchools(event) {
  event?.preventDefault();
  const button = $('neis-school-search-button');
  const query = $('neis-school-query').value.trim();
  if (query.length < 2) {
    setNeisStatus('학교명을 두 글자 이상 입력해 주세요.', 'error');
    return;
  }
  state.neis.searchResults = [];
  renderNeisSchoolResults();
  button.disabled = true;
  setNeisStatus('나이스에서 학교를 찾고 있습니다.');
  const result = await neisRequest(`/api/neis/schools?query=${encodeURIComponent(query)}`, '학교 검색을 완료하지 못했습니다.');
  button.disabled = false;
  if (!result) return;
  state.neis.searchResults = Array.isArray(result.items) ? result.items : [];
  renderNeisSchoolResults();
  setNeisStatus(state.neis.searchResults.length
    ? '검색 결과의 학교명과 주소를 확인한 뒤 연결해 주세요.'
    : '일치하는 학교를 찾지 못했습니다. 학교 이름을 확인해 다시 검색해 주세요.', state.neis.searchResults.length ? '' : 'warning');
}

async function linkNeisSchool(item, button) {
  if (!state.access?.canWrite) return;
  button.disabled = true;
  setNeisStatus(`${item.name} 연결을 확인하고 있습니다.`);
  try {
    const result = await api('/api/neis/school', {
      method: 'PUT',
      body: { officeCode: item.officeCode, schoolCode: item.schoolCode }
    });
    if (result.status === 401) {
      showLogin('로그인 시간이 만료되었습니다. 다시 로그인해 주세요.');
      return;
    }
    if (!result.ok || !result.data?.item) {
      setNeisStatus(errorMessage(result, '학교를 연결하지 못했습니다.'), 'error');
      return;
    }
    state.neis.mapping = result.data.item;
    state.neis.profile = result.data.item;
    state.neis.searchResults = [];
    state.neis.editing = false;
    state.neis.loaded = true;
    renderNeisSchool();
    setNeisStatus(`${item.name}을(를) 현재 B21 학교에 연결했습니다.`, 'success');
  } catch {
    setNeisStatus('학교 연결 중 네트워크 오류가 발생했습니다.', 'error');
  } finally {
    button.disabled = false;
  }
}

function showNeisSource(id, data) {
  const node = $(id);
  const stamp = data?.checkedAt ? formatStamp(data.checkedAt) : '';
  node.textContent = stamp ? `자료 제공: 나이스 · 조회 ${stamp}` : '자료 제공: 나이스 교육정보 개방 포털';
  node.hidden = false;
}

async function searchNeisTimetable(event) {
  event?.preventDefault();
  if (!state.neis.mapping) return;
  const date = $('neis-timetable-date').value || state.today;
  const grade = $('neis-timetable-grade').value.trim();
  const className = $('neis-timetable-class').value.trim();
  state.neis.timetableDate = date;
  state.neis.timetableGrade = grade;
  state.neis.timetableClass = className;
  const button = $('neis-timetable-search');
  button.disabled = true;
  $('neis-timetable-source').hidden = true;
  $('neis-timetable-empty').hidden = true;
  $('neis-timetable-list').textContent = '';
  setNeisStatus('시간표를 불러오고 있습니다.');
  const query = new URLSearchParams({ date, grade, class: className });
  const result = await neisRequest(`/api/neis/timetable?${query}`, '시간표를 불러오지 못했습니다.');
  button.disabled = false;
  if (!result) return;
  state.neis.timetableItems = Array.isArray(result.items) ? result.items : [];
  $('neis-timetable-empty').hidden = state.neis.timetableItems.length > 0;
  for (const item of state.neis.timetableItems) {
    const row = el('li');
    row.append(el('span', 'badge', `${item.period || '—'}교시`));
    row.append(el('strong', '', item.subject || '과목 정보 없음'));
    if (item.classroom) row.append(el('span', 'record-meta', item.classroom));
    $('neis-timetable-list').append(row);
  }
  showNeisSource('neis-timetable-source', result);
}

async function searchNeisCalendar(event) {
  event?.preventDefault();
  if (!state.neis.mapping) return;
  const month = $('neis-calendar-month').value || state.today.slice(0, 7);
  state.neis.calendarMonth = month;
  const button = $('neis-calendar-search');
  button.disabled = true;
  $('neis-calendar-source').hidden = true;
  $('neis-calendar-empty').hidden = true;
  $('neis-calendar-list').textContent = '';
  setNeisStatus('학사일정을 불러오고 있습니다.');
  const result = await neisRequest(`/api/neis/calendar?month=${encodeURIComponent(month)}`, '학사일정을 불러오지 못했습니다.');
  button.disabled = false;
  if (!result) return;
  state.neis.calendarItems = Array.isArray(result.items) ? result.items : [];
  $('neis-calendar-empty').hidden = state.neis.calendarItems.length > 0;
  for (const item of state.neis.calendarItems) {
    const row = el('li', 'record');
    const date = item.date.length === 8 ? `${item.date.slice(0, 4)}-${item.date.slice(4, 6)}-${item.date.slice(6, 8)}` : '';
    row.append(el('div', 'record-head', date ? dateLabel(date) : '날짜 정보 없음'));
    row.append(el('strong', '', item.name || '행사명 없음'));
    if (item.content) row.append(el('p', 'record-note', item.content));
    if (item.grades?.length) row.append(el('p', 'record-meta', `대상 학년: ${item.grades.join(', ')}`));
    $('neis-calendar-list').append(row);
  }
  showNeisSource('neis-calendar-source', result);
}

async function searchNeisMeals(event) {
  event?.preventDefault();
  if (!state.neis.mapping) return;
  const date = $('neis-meals-date').value || state.today;
  state.neis.mealDate = date;
  const button = $('neis-meals-search');
  button.disabled = true;
  $('neis-meals-source').hidden = true;
  $('neis-meals-empty').hidden = true;
  $('neis-meals-list').textContent = '';
  setNeisStatus('급식 정보를 불러오고 있습니다.');
  const result = await neisRequest(`/api/neis/meals?date=${encodeURIComponent(date)}`, '급식 정보를 불러오지 못했습니다.');
  button.disabled = false;
  if (!result) return;
  state.neis.mealItems = Array.isArray(result.items) ? result.items : [];
  $('neis-meals-empty').hidden = state.neis.mealItems.length > 0;
  for (const item of state.neis.mealItems) {
    const row = el('li', 'record');
    row.append(el('div', 'record-head', item.mealName || '급식'));
    row.append(el('p', 'record-note neis-data-pre', item.menu || '메뉴 정보 없음'));
    $('neis-meals-list').append(row);
  }
  showNeisSource('neis-meals-source', result);
}

function clearFieldErrors(form) {
  form.querySelectorAll('.field-error').forEach(node => { node.textContent = ''; });
  const box = form.querySelector('.form-error');
  if (box) {
    box.hidden = true;
    box.textContent = '';
  }
}

function showFormError(form, message) {
  const box = form.querySelector('.form-error');
  box.textContent = message;
  box.hidden = false;
}

function showFieldErrors(form, fields) {
  if (!fields) return;
  for (const [name, message] of Object.entries(fields)) {
    const node = form.querySelector(`.field-error[data-field="${name}"]`);
    if (node) node.textContent = message;
  }
}

function openScheduleDialog(item = null) {
  const form = $('schedule-form');
  form.reset();
  clearFieldErrors(form);
  form.elements.id.value = item?.id || '';
  form.elements.title.value = item?.title || '';
  form.elements.date.value = item?.date || state.schedule.date || state.today;
  form.elements.startTime.value = item?.startTime || '';
  form.elements.endTime.value = item?.endTime || '';
  form.elements.category.value = item?.category || 'other';
  form.elements.note.value = item?.note || '';
  $('schedule-dialog-title').textContent = item ? '일정 수정' : '일정 등록';
  $('schedule-dialog').showModal();
  form.elements.title.focus();
}

async function saveSchedule(event) {
  event.preventDefault();
  if (saving) return;
  const form = event.currentTarget;
  clearFieldErrors(form);
  const id = form.elements.id.value;
  const payload = {
    title: form.elements.title.value,
    date: form.elements.date.value,
    startTime: form.elements.startTime.value,
    endTime: form.elements.endTime.value,
    category: form.elements.category.value,
    note: form.elements.note.value
  };
  if (!payload.title.trim()) {
    showFieldErrors(form, { title: '일정 제목을 입력해 주세요.' });
    form.elements.title.focus();
    return;
  }
  if (!payload.date) {
    showFieldErrors(form, { date: '날짜를 선택해 주세요.' });
    form.elements.date.focus();
    return;
  }

  saving = true;
  const button = $('schedule-save');
  button.disabled = true;
  button.textContent = '저장 중…';
  try {
    const result = await api(id ? `/api/schedules/${encodeURIComponent(id)}` : '/api/schedules', {
      method: id ? 'PATCH' : 'POST',
      body: payload
    });
    if (!result.ok) {
      if (result.status === 401) {
        $('schedule-dialog').close();
        showLogin('로그인 시간이 만료되었습니다. 다시 로그인해 주세요.');
        return;
      }
      if (result.status === 403) {
        showFormError(form, errorMessage(result, '일정을 저장할 권한이 없습니다.'));
        return;
      }
      const fields = result.data?.error?.details?.fields;
      showFieldErrors(form, fields);
      showFormError(form, errorMessage(result, '일정을 저장하지 못했습니다. 입력 내용을 확인해 주세요.'));
      return;
    }
    $('schedule-dialog').close();
    if (result.data?.item?.date) {
      state.schedule.month = result.data.item.date.slice(0, 7);
      state.schedule.date = result.data.item.date;
    }
    setStatus(id ? '일정을 수정했습니다.' : '일정을 등록했습니다.', 'success');
    renderMonthLabels();
    await loadSchedules();
  } catch {
    showFormError(form, '네트워크 오류로 저장하지 못했습니다. 연결을 확인하고 다시 시도해 주세요.');
  } finally {
    saving = false;
    button.disabled = false;
    button.textContent = '저장';
  }
}

async function deleteSchedule(item) {
  if (!window.confirm(`'${item.title}' 일정을 삭제할까요? 삭제 후에는 되돌릴 수 없습니다.`)) return;
  try {
    const result = await api(`/api/schedules/${encodeURIComponent(item.id)}`, { method: 'DELETE' });
    if (result.status === 401) {
      showLogin('로그인 시간이 만료되었습니다. 다시 로그인해 주세요.');
      return;
    }
    if (!result.ok) {
      setStatus(errorMessage(result, '일정을 삭제하지 못했습니다.'), 'error', loadSchedules);
      return;
    }
    setStatus('일정을 삭제했습니다. 삭제 기록은 서버 감사 로그에 남습니다.', 'success');
    await loadSchedules();
  } catch {
    setStatus('네트워크 오류로 일정을 삭제하지 못했습니다.', 'error', loadSchedules);
  }
}

function openMealDialog(item = null) {
  const form = $('meal-form');
  form.reset();
  clearFieldErrors(form);
  form.elements.id.value = item?.id || '';
  form.elements.date.value = item?.date || state.meal.date || state.today;
  form.elements.mealType.value = item?.mealType || 'lunch';
  form.elements.menu.value = item?.menu || '';
  form.elements.note.value = item?.note || '';
  $('meal-dialog-title').textContent = item ? '급식 수정' : '급식 등록';
  $('meal-dialog').showModal();
  form.elements.menu.focus();
}

async function saveMeal(event) {
  event.preventDefault();
  if (saving) return;
  const form = event.currentTarget;
  clearFieldErrors(form);
  const id = form.elements.id.value;
  const payload = {
    date: form.elements.date.value,
    mealType: form.elements.mealType.value,
    menu: form.elements.menu.value,
    note: form.elements.note.value
  };
  if (!payload.date) {
    showFieldErrors(form, { date: '날짜를 선택해 주세요.' });
    form.elements.date.focus();
    return;
  }
  if (!payload.menu.trim()) {
    showFieldErrors(form, { menu: '식단 내용을 입력해 주세요.' });
    form.elements.menu.focus();
    return;
  }

  saving = true;
  const button = $('meal-save');
  button.disabled = true;
  button.textContent = '저장 중…';
  try {
    const result = await api(id ? `/api/meals/${encodeURIComponent(id)}` : '/api/meals', {
      method: id ? 'PATCH' : 'POST',
      body: payload
    });
    if (!result.ok) {
      if (result.status === 401) {
        $('meal-dialog').close();
        showLogin('로그인 시간이 만료되었습니다. 다시 로그인해 주세요.');
        return;
      }
      if (result.status === 403) {
        showFormError(form, errorMessage(result, '급식 정보를 저장할 권한이 없습니다.'));
        return;
      }
      const fields = result.data?.error?.details?.fields;
      showFieldErrors(form, fields);
      showFormError(form, errorMessage(result, '급식 정보를 저장하지 못했습니다.'));
      return;
    }
    $('meal-dialog').close();
    if (result.data?.item?.date) {
      state.meal.month = result.data.item.date.slice(0, 7);
      state.meal.date = result.data.item.date;
    }
    setStatus(id ? '급식 정보를 수정했습니다.' : '급식 정보를 등록했습니다.', 'success');
    renderMonthLabels();
    await loadMeals();
  } catch {
    showFormError(form, '네트워크 오류로 저장하지 못했습니다. 연결을 확인하고 다시 시도해 주세요.');
  } finally {
    saving = false;
    button.disabled = false;
    button.textContent = '저장';
  }
}

async function deleteMeal(item) {
  const label = `${dateLabel(item.date)} ${MEAL_LABELS[item.mealType] || item.mealType}`;
  if (!window.confirm(`${label} 급식 정보를 삭제할까요? 삭제 후에는 되돌릴 수 없습니다.`)) return;
  try {
    const result = await api(`/api/meals/${encodeURIComponent(item.id)}`, { method: 'DELETE' });
    if (result.status === 401) {
      showLogin('로그인 시간이 만료되었습니다. 다시 로그인해 주세요.');
      return;
    }
    if (!result.ok) {
      setStatus(errorMessage(result, '급식 정보를 삭제하지 못했습니다.'), 'error', loadMeals);
      return;
    }
    setStatus('급식 정보를 삭제했습니다. 삭제 기록은 서버 감사 로그에 남습니다.', 'success');
    await loadMeals();
  } catch {
    setStatus('네트워크 오류로 급식 정보를 삭제하지 못했습니다.', 'error', loadMeals);
  }
}

async function changeSchool() {
  const select = $('school-select');
  const schoolId = select.value;
  if (!schoolId) return;
  select.disabled = true;
  setStatus('학교를 전환하는 중입니다.');
  try {
    const result = await api('/api/auth/school', { method: 'POST', body: { schoolId } });
    if (!result.ok) {
      setStatus(errorMessage(result, '학교를 전환하지 못했습니다.'), 'error');
      return;
    }
    state.schedule = { month: '', date: '', items: [] };
    state.meal = { month: '', date: '', items: [] };
    state.neis = { ...state.neis, mapping: null, profile: null, loaded: false, searchResults: [], calendarItems: [], mealItems: [], timetableItems: [] };
    await applySession(result.data, { reload: true });
    setStatus('학교를 전환했습니다.', 'success');
  } catch {
    setStatus('네트워크 오류로 학교를 전환하지 못했습니다.', 'error');
  } finally {
    select.disabled = false;
  }
}

function bindEvents() {
  $('logout-button').addEventListener('click', logout);
  $('school-select').addEventListener('change', changeSchool);
  $('tab-schedules').addEventListener('click', () => switchTab('schedules'));
  $('tab-meals').addEventListener('click', () => switchTab('meals'));
  $('tab-neis').addEventListener('click', () => switchTab('neis'));
  $('neis-tab-school').addEventListener('click', () => switchNeisView('school'));
  $('neis-tab-timetable').addEventListener('click', () => switchNeisView('timetable'));
  $('neis-tab-calendar').addEventListener('click', () => switchNeisView('calendar'));
  $('neis-tab-meals').addEventListener('click', () => switchNeisView('meals'));
  $('neis-school-search-form').addEventListener('submit', searchNeisSchools);
  $('neis-school-change').addEventListener('click', () => {
    state.neis.editing = true;
    renderNeisSchool();
    $('neis-school-query').focus();
  });
  $('neis-school-cancel').addEventListener('click', () => {
    state.neis.editing = false;
    state.neis.searchResults = [];
    renderNeisSchool();
  });
  $('neis-timetable-form').addEventListener('submit', searchNeisTimetable);
  $('neis-calendar-form').addEventListener('submit', searchNeisCalendar);
  $('neis-meals-form').addEventListener('submit', searchNeisMeals);
  $('no-access-retry').addEventListener('click', init);

  $('schedule-prev').addEventListener('click', () => {
    state.schedule.month = shiftMonth(state.schedule.month, -1);
    state.schedule.date = '';
    renderMonthLabels();
    loadSchedules();
  });
  $('schedule-next').addEventListener('click', () => {
    state.schedule.month = shiftMonth(state.schedule.month, 1);
    state.schedule.date = '';
    renderMonthLabels();
    loadSchedules();
  });
  $('schedule-today').addEventListener('click', () => {
    state.schedule.month = state.today.slice(0, 7);
    state.schedule.date = state.today;
    renderMonthLabels();
    loadSchedules();
  });
  $('schedule-new').addEventListener('click', () => openScheduleDialog());

  $('meal-prev').addEventListener('click', () => {
    state.meal.month = shiftMonth(state.meal.month, -1);
    state.meal.date = '';
    renderMonthLabels();
    loadMeals();
  });
  $('meal-next').addEventListener('click', () => {
    state.meal.month = shiftMonth(state.meal.month, 1);
    state.meal.date = '';
    renderMonthLabels();
    loadMeals();
  });
  $('meal-today').addEventListener('click', () => {
    state.meal.month = state.today.slice(0, 7);
    state.meal.date = '';
    renderMonthLabels();
    loadMeals();
  });
  $('meal-date-filter').addEventListener('change', event => {
    const value = event.target.value;
    state.meal.date = value;
    if (value && value.slice(0, 7) !== state.meal.month) {
      state.meal.month = value.slice(0, 7);
      renderMonthLabels();
      loadMeals();
      return;
    }
    renderMeals();
  });
  $('meal-date-clear').addEventListener('click', () => {
    state.meal.date = '';
    renderMonthLabels();
    renderMeals();
  });
  $('meal-new').addEventListener('click', () => openMealDialog());

  $('schedule-form').addEventListener('submit', saveSchedule);
  $('meal-form').addEventListener('submit', saveMeal);
  for (const dialog of [$('schedule-dialog'), $('meal-dialog')]) {
    dialog.querySelector('[data-close]').addEventListener('click', () => dialog.close());
    dialog.addEventListener('click', event => {
      if (event.target === dialog) dialog.close();
    });
  }
}

function syncAdminControls() {
  const canWrite = Boolean(state.access?.canWrite);
  $('schedule-new').hidden = !canWrite;
  $('meal-new').hidden = !canWrite;
}

async function init() {
  setStatus('로그인 상태를 확인하는 중입니다.');
  saving = false;
  try {
    const configResult = await api('/api/config');
    if (!configResult.ok || !configResult.data) {
      showUnavailable(errorMessage(configResult, '앱 설정을 불러오지 못했습니다.'));
      return;
    }
    state.config = configResult.data;
    state.today = configResult.data.today;
  } catch {
    showUnavailable('서버에 연결하지 못했습니다. 네트워크 연결을 확인해 주세요.');
    return;
  }

  try {
    const sessionResult = await api('/api/session');
    if (sessionResult.status === 401) {
      showLogin();
      return;
    }
    if (sessionResult.status === 503) {
      showLogin(errorMessage(sessionResult, '운영 로그인이 아직 연결되지 않았습니다.'));
      return;
    }
    if (!sessionResult.ok || !sessionResult.data?.user) {
      showUnavailable(errorMessage(sessionResult, '로그인 상태를 확인하지 못했습니다.'));
      return;
    }
    state.tab = 'schedules';
    await applySession(sessionResult.data, { reload: true });
    syncAdminControls();
  } catch {
    showUnavailable('네트워크 오류로 로그인 상태를 확인하지 못했습니다.');
  }
}

bindEvents();
init();
