// School-life part of the guardian page (Z7): attendance, class notes and tasks, and absence notices
// inside the weekly-records menu. It imports only guardian-core.js; guardian.js draws it with
// schoolLifeBlock() and empties slStore on logout.
import { home, request, node, button, say, short } from './guardian-core.js';

/* ---------- 02 주간 기록 안: 출결 · 알림장·과제 · 결석/지각/조퇴 알리기 (Z7) ---------- */
// 자녀마다 세 칸(접기). 불러온 값과 쓰던 폼은 slStore에 두어 화면을 다시 그려도 사라지지 않는다.
const SL_KINDS = [['absent', '결석'], ['late', '지각'], ['early_leave', '조퇴']];
const SL_SECTIONS = [['attendance', '출결'], ['notes', '알림장·과제'], ['notice', '결석·지각·조퇴 알리기']];
const SL_NOTE_MAX = 200;
const SL_WARNING = '아픈 곳·진료 내용 같은 건강 정보는 적지 마세요. 자세한 사정은 선생님과 따로 이야기해 주세요.';
export const slStore = {};
const kstShift = days => new Date(Date.now() + 9 * 3600 * 1000 + days * 86400000).toISOString().slice(0, 10);
const kstToday = () => kstShift(0);
function monthShift(month, delta) {
  const [year, mon] = month.split('-').map(Number);
  const index = year * 12 + (mon - 1) + delta;
  return String(Math.floor(index / 12)).padStart(4, '0') + '-' + String(index % 12 + 1).padStart(2, '0');
}
function slState(linkId) {
  if (!slStore[linkId]) {
    slStore[linkId] = {open: {attendance: false, notes: false, notice: false}, loading: {}, error: {},
      month: kstToday().slice(0, 7), attendance: null, notes: null, notice: null,
      kind: 'absent', date: kstToday(), time: '', note: '', sending: false, confirmCancel: null};
  }
  return slStore[linkId];
}
function slLoad(linkId, key) {
  const st = slState(linkId);
  if (st.loading[key]) return;
  st.loading[key] = true;
  st.error[key] = '';
  const id = encodeURIComponent(linkId);
  const monthAsked = st.month;
  const path = key === 'attendance' ? 'attendance?link_id=' + id + '&month=' + monthAsked
    : key === 'notes' ? 'class-notes?link_id=' + id : 'absence-notices?link_id=' + id;
  request(path).then(result => {
    if (key === 'attendance' && monthAsked !== st.month) return;   // 늦게 온 이전 달 응답은 버린다
    st[key] = result;
  }).catch(error => {
    st.error[key] = error.message || '불러오지 못했습니다. 잠시 뒤 다시 시도해 주세요.';
  }).finally(() => { st.loading[key] = false; slRefresh(linkId); });
}
// 칸 안 오류 + '다시 시도'
function slError(linkId, key, message) {
  const box = node('div', null, 'gp-sl-error');
  box.append(node('p', message));
  const again = button('다시 시도', 'secondary');
  again.dataset.slRetry = key;
  again.addEventListener('click', () => {
    const st = slState(linkId);
    st.error[key] = '';
    st[key] = null;
    slLoad(linkId, key);
    slRefresh(linkId);
  });
  box.append(again);
  return box;
}
function slRefresh(linkId) {
  const host = [...document.querySelectorAll('[data-sl-block]')].find(item => item.dataset.slBlock === linkId);
  const child = (home?.links || []).find(link => link.id === linkId);
  if (host && child) host.replaceWith(schoolLifeBlock(child));
}
const dayLabel = value => {
  const date = new Date(value + 'T00:00:00+09:00');
  return Number.isNaN(date.getTime()) ? String(value || '')
    : date.toLocaleDateString('ko-KR', {month: 'long', day: 'numeric', weekday: 'short', timeZone: 'Asia/Seoul'});
};

function slAttendance(child, st) {
  const body = node('div', null, 'gp-sl-body');
  const current = kstToday().slice(0, 7);
  const nav = node('div', null, 'gp-sl-month');
  const prev = button('‹ 이전 달', 'secondary');
  prev.dataset.slMonth = 'prev';
  prev.disabled = st.month <= monthShift(current, -6);
  const next = button('다음 달 ›', 'secondary');
  next.dataset.slMonth = 'next';
  next.disabled = st.month >= current;
  for (const [btn, delta] of [[prev, -1], [next, 1]]) {
    btn.addEventListener('click', () => {
      st.month = monthShift(st.month, delta);
      st.attendance = null;
      slLoad(child.id, 'attendance');
      slRefresh(child.id);
    });
  }
  const [year, mon] = st.month.split('-').map(Number);
  nav.append(prev, node('b', year + '년 ' + mon + '월'), next);
  body.append(nav);
  if (st.error.attendance) body.append(slError(child.id, 'attendance', st.error.attendance));
  else if (!st.attendance) body.append(node('p', '불러오는 중입니다.', 'empty-state'));
  else {
    const counts = st.attendance.counts || {};
    const summary = node('p', null, 'gp-sl-counts');
    // 결석·지각·조퇴는 아래 목록과 같은 형광펜 색(주황·노랑·파랑)으로 칠한다
    summary.append(node('span', '결석 ' + (counts.absent || 0), 'pill o'), node('span', '지각 ' + (counts.late || 0), 'pill y'),
      node('span', '조퇴 ' + (counts.early_leave || 0), 'pill b'), node('span', '출석 ' + (counts.present || 0) + '일', 'pill mute'));
    body.append(summary);
    const shown = (st.attendance.days || []).filter(item => item.status !== 'present');
    if (!shown.length) {
      body.append(node('p', (st.attendance.days || []).length ? '이 달에는 결석·지각·조퇴 기록이 없어요.' : '이 달에 기록된 출결이 없어요.', 'empty-state'));
    } else {
      const list = node('ul', null, 'gp-sl-list');
      for (const item of shown) {
        const row = node('li', null, 'gp-sl-row ' + item.status);
        row.append(node('span', dayLabel(item.date)), node('b', item.status_label));
        list.append(row);
      }
      body.append(list);
    }
    body.append(node('p', st.attendance.disclaimer || '', 'gp-sl-disclaimer'));
  }
  return body;
}

function slNotes(child, st) {
  const body = node('div', null, 'gp-sl-body');
  if (st.error.notes) { body.append(slError(child.id, 'notes', st.error.notes)); return body; }
  if (!st.notes) { body.append(node('p', '불러오는 중입니다.', 'empty-state')); return body; }
  body.append(node('h5', '알림장', 'gp-sl-sub'));
  if (!st.notes.announcements?.length) body.append(node('p', '최근 30일 안에 올라온 알림장이 없어요.', 'empty-state'));
  for (const item of st.notes.announcements || []) {
    const fold = node('details', null, 'gp-sl-note');
    const sum = node('summary');
    sum.append(node('b', item.title || '알림장'), node('span', short(item.published_at), 'sub'));
    fold.append(sum, node('p', item.body || '', 'gp-sl-text'));
    body.append(fold);
  }
  body.append(node('h5', '과제 안내', 'gp-sl-sub'));
  if (!st.notes.tasks?.length) body.append(node('p', '지금 안내할 과제가 없어요.', 'empty-state'));
  for (const item of st.notes.tasks || []) {
    const fold = node('details', null, 'gp-sl-note');
    const sum = node('summary');
    const state = item.student_state || '해야 함';
    sum.append(node('b', item.title || '과제'), node('span', item.due_at ? '마감 ' + short(item.due_at) : '마감 없음', 'sub'),
      node('span', state, 'pill ' + (state === '완료' ? 'ok' : state === '다시 하기' ? 'o' : state === '면제' ? 'mute' : 'fill-y')));
    fold.append(sum);
    if (item.description) fold.append(node('p', item.description, 'gp-sl-text'));
    body.append(fold);
  }
  return body;
}

function slNotice(child, st) {
  const body = node('div', null, 'gp-sl-body');
  body.append(node('p', SL_WARNING, 'gp-guide gp-sl-warn'));
  const form = node('form', null, 'gp-sl-form');
  const kinds = node('fieldset', null, 'gp-sl-kinds');
  kinds.append(node('legend', '종류'));
  const timeLabel = node('label', null, 'gp-sl-time');
  const timeInput = node('input');
  timeInput.type = 'time';
  timeInput.name = 'time';
  timeInput.value = st.time;
  timeLabel.append(node('span', '시각 (선택)'), timeInput);
  const showTime = () => { timeLabel.hidden = st.kind === 'absent'; };
  for (const [value, label] of SL_KINDS) {
    const option = node('label', null, 'gp-sl-kind');
    const radio = node('input');
    radio.type = 'radio';
    radio.name = 'kind-' + child.id;
    radio.value = value;
    radio.checked = st.kind === value;
    radio.addEventListener('change', () => { st.kind = value; showTime(); });
    option.append(radio, node('span', label));
    kinds.append(option);
  }
  const dateLabel = node('label', null, 'gp-sl-date');
  const dateInput = node('input');
  dateInput.type = 'date';
  dateInput.name = 'date';
  dateInput.min = kstShift(-7);
  dateInput.max = kstShift(30);
  dateInput.value = st.date;
  dateInput.required = true;
  dateInput.addEventListener('input', () => { st.date = dateInput.value; });
  dateLabel.append(node('span', '날짜'), dateInput);
  timeInput.addEventListener('input', () => { st.time = timeInput.value; });
  showTime();
  const noteLabel = node('label', null, 'gp-sl-memo');
  const noteInput = node('textarea');
  noteInput.name = 'note';
  noteInput.rows = 3;
  noteInput.maxLength = SL_NOTE_MAX;
  noteInput.value = st.note;
  noteInput.placeholder = '선생님께 전할 말을 적어 주세요. (선택)';
  const counter = node('small', st.note.length + '/' + SL_NOTE_MAX + '자', 'gp-sl-counter');
  noteInput.addEventListener('input', () => {
    st.note = noteInput.value;
    counter.textContent = noteInput.value.length + '/' + SL_NOTE_MAX + '자';
  });
  noteLabel.append(node('span', '메모 (선택)'), noteInput, counter);
  const send = node('button', '선생님께 알리기', 'primary');
  send.type = 'submit';
  send.disabled = st.sending;
  form.append(kinds, dateLabel, timeLabel, noteLabel, send);
  if (st.error.send) form.append(node('p', st.error.send, 'gp-sl-error'));
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (st.sending) return;
    if (!st.date) { st.error.send = '날짜를 골라 주세요.'; slRefresh(child.id); return; }
    st.sending = true;
    st.error.send = '';
    const payload = {link_id: child.id, kind: st.kind, date: st.date, note: st.note.replace(/[\r\n\t]+/g, ' ').trim()};
    if (st.kind !== 'absent' && st.time) payload.time = st.time;
    try {
      const result = await request('absence-notice', payload);
      st.note = ''; st.time = '';
      say(result.message || '선생님께 알렸습니다. 선생님이 확인하면 상태가 바뀝니다.');
      st.notice = null;
      slLoad(child.id, 'notice');
    } catch (error) { st.error.send = error.message; say(error.message, {error: true}); }
    finally { st.sending = false; slRefresh(child.id); }
  });
  body.append(form);

  body.append(node('h5', '내가 보낸 알림', 'gp-sl-sub'));
  if (st.error.notice) body.append(slError(child.id, 'notice', st.error.notice));
  else if (!st.notice) body.append(node('p', '불러오는 중입니다.', 'empty-state'));
  else if (!st.notice.notices?.length) body.append(node('p', '최근 60일 안에 보낸 알림이 없어요.', 'empty-state'));
  else {
    const list = node('ul', null, 'gp-sl-list');
    for (const item of st.notice.notices) {
      const row = node('li', null, 'gp-sl-row notice ' + item.status);
      const text = node('span', null, 'gp-sl-notice');
      text.append(node('b', item.kind_label + ' · ' + dayLabel(item.date) + (item.time ? ' ' + item.time : '')));
      if (item.note) text.append(node('span', item.note, 'sub'));
      const side = node('span', null, 'gp-sl-side');
      side.append(node('span', item.status_label, 'pill ' + (item.status === 'applied' ? 'ok' : item.status === 'acknowledged' ? 'b' : item.status === 'cancelled' ? 'mute' : 'fill-y')));
      if (item.can_cancel) {
        const cancel = button(st.confirmCancel === item.id ? '정말 취소' : '취소', 'secondary danger');
        cancel.dataset.slCancel = item.id;
        cancel.addEventListener('click', async () => {
          if (st.confirmCancel !== item.id) { st.confirmCancel = item.id; slRefresh(child.id); return; }
          cancel.disabled = true;
          try {
            await request('absence-notice-cancel', {id: item.id, revision: item.revision});
            say('알림을 취소했습니다.');
          } catch (error) { say(error.message, {error: true}); }
          st.confirmCancel = null;
          st.notice = null;
          slLoad(child.id, 'notice');
          slRefresh(child.id);
        });
        side.append(cancel);
      }
      row.append(text, side);
      list.append(row);
    }
    body.append(list);
  }
  return body;
}

export function schoolLifeBlock(child) {
  const st = slState(child.id);
  const box = node('div', null, 'gp-sl');
  box.dataset.slBlock = child.id;
  const builders = {attendance: slAttendance, notes: slNotes, notice: slNotice};
  for (const [key, label] of SL_SECTIONS) {
    const fold = node('details', null, 'gp-sl-sec');
    fold.dataset.sl = key;
    fold.open = st.open[key];
    fold.append(node('summary', label));
    if (st.open[key]) {
      fold.append(builders[key](child, st));
      if (!st[key] && !st.error[key] && !st.loading[key]) slLoad(child.id, key);
    }
    fold.addEventListener('toggle', () => {
      if (st.open[key] === fold.open) return;
      st.open[key] = fold.open;
      if (fold.open) {
        if (!fold.querySelector('.gp-sl-body')) fold.append(builders[key](child, st));
        if (!st[key] && !st.loading[key]) slLoad(child.id, key);
      }
    });
    box.append(fold);
  }
  return box;
}
