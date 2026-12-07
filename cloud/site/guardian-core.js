// Shared part of the guardian page: element lookups, constants, the shared state (home, inbox, state),
// request() and the small DOM helpers. Rule: this file imports no other guardian file, so its values
// are ready before any other guardian module that imports them runs.
export const $ = id => document.getElementById(id);
export const authPanel = $('auth-panel'), portal = $('portal-content');
export const loginForm = $('login-form'), registerForm = $('register-form');
export const acceptForm = $('accept-invite-form');
export const status = $('auth-status'), portalStatus = $('portal-status');
export const homePanel = $('home-panel'), recordsPanel = $('records-panel');
export const messagesPanel = $('messages-panel'), noticesPanel = $('notices-panel'), mePanel = $('me-panel');
export const panel = $('gp-panel'), kidSheet = $('gp-kid-sheet');
export const deck = $('gp-deck'), track = $('gp-track');
export const secs = [...track.children];
export const TABS = ['home', 'records', 'messages', 'notices', 'me'];
export const TAB_NAMES = ['홈', '주간 기록', '메시지', '가정통신문', '내 정보'];
const MARKS = ['green', 'blue', 'yellow', 'pink', 'orange'];
const WEEK = 7 * 24 * 60 * 60 * 1000;
export let inbox = null;
export let home = null;
// i: 지금 보는 메뉴, kid: 고른 자녀 연결(all = 모두), filter: 가정통신문 거르기, sheet: 상세 판에 띄운 것, pick: 고른 회신,
// inboxError: 메시지·가정통신문을 불러오지 못함('없음'과 구분해 오류 상자를 그린다)
export const state = {i: 0, kid: 'all', filter: 'all', sheet: null, pick: {}, inboxError: false};
let toastTimer = 0;

export async function request(path, payload) {
  const response = await fetch('/api/essay/guardian/' + path, {
    method: payload ? 'POST' : 'GET',
    headers: payload ? {'Content-Type':'application/json'} : {},
    ...(payload ? {body:JSON.stringify(payload)} : {}),
    credentials:'same-origin', cache:'no-store', redirect:'error'
  });
  const result = await response.json();
  if (!response.ok) {
    const error = new Error(result.error || '요청을 처리하지 못했습니다.');
    error.code = result.code;
    throw error;
  }
  return result;
}

/* ---------- 작은 도구 ---------- */
export function node(tag, text, className) {
  const item = document.createElement(tag);
  if (text) item.textContent = text;
  if (className) item.className = className;
  return item;
}
export function button(text, className) {
  const item = node('button', text, className);
  item.type = 'button';
  return item;
}
export function mark(text, color) { return node('span', text, 'hl ' + (color || 'y')); }
// 알림 글: 완료 안내는 5초, 오류({error: true})는 빨간 테두리·아이콘으로 12초 동안 보인다(누르거나 Esc로 바로 닫기).
// 오류를 끝없이 남기면 아래 '다시 시도' 같은 버튼을 가리므로 시간을 늘리기만 한다.
export function say(text, {error = false} = {}) {
  portalStatus.textContent = text;
  portalStatus.classList.toggle('is-error', Boolean(error && text));
  clearTimeout(toastTimer);
  toastTimer = setTimeout(hush, error ? 12000 : 5000);
}
export function hush() {
  clearTimeout(toastTimer);
  portalStatus.textContent = '';
  portalStatus.classList.remove('is-error');
}
portalStatus.addEventListener('click', () => { if (portalStatus.classList.contains('is-error')) hush(); });
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && portalStatus.classList.contains('is-error') && !document.querySelector('dialog[open]')) hush();
});
export function clock(value) {
  const date = new Date(value || '');
  return Number.isNaN(date.getTime()) ? String(value || '') : date.toLocaleTimeString('ko-KR', {hour: 'numeric', minute: '2-digit'});
}
export function dayName(value) {
  const date = new Date(value || '');
  if (Number.isNaN(date.getTime())) return '';
  const today = new Date();
  const yesterday = new Date(today.getTime() - 86400000);
  if (date.toDateString() === today.toDateString()) return '오늘';
  if (date.toDateString() === yesterday.toDateString()) return '어제';
  return date.toLocaleDateString('ko-KR', {month: 'long', day: 'numeric', weekday: 'short'});
}
export function fmt(value) {
  if (!value) return '';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value)
    : date.toLocaleString('ko-KR', {month: 'long', day: 'numeric', hour: 'numeric', minute: '2-digit'});
}
export function short(value) {
  if (!value) return '';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return date.toDateString() === new Date().toDateString()
    ? date.toLocaleTimeString('ko-KR', {hour: 'numeric', minute: '2-digit'})
    : date.toLocaleDateString('ko-KR', {month: 'long', day: 'numeric'});
}
export function recent(value) {
  const time = new Date(value || '').getTime();
  return !Number.isNaN(time) && Date.now() - time < WEEK;
}
// 주간 요약이 '최근 7일'인지는 공유한 날이 아니라 그 주의 마지막 날(week_end)로 본다. 날짜가 없으면 공유한 날로.
export function recentWeek(report) {
  if (report?.week_end) {
    const end = new Date(String(report.week_end).slice(0, 10) + 'T23:59:59+09:00').getTime();
    if (!Number.isNaN(end)) return Date.now() - end < WEEK;
  }
  return recent(report?.created_at);
}
// '11월 23일 ~ 11월 27일'처럼 주간 날짜를 짧게
export function weekLabel(report) {
  const part = value => {
    const date = new Date(String(value || '').slice(0, 10) + 'T00:00:00+09:00');
    return Number.isNaN(date.getTime()) ? String(value || '') : date.toLocaleDateString('ko-KR', {month: 'long', day: 'numeric', timeZone: 'Asia/Seoul'});
  };
  return report?.week_start || report?.week_end ? part(report.week_start) + ' ~ ' + part(report.week_end) : '';
}
function colorOf(linkId) {
  const index = (home?.links || []).findIndex(link => link.id === linkId);
  return MARKS[(index < 0 ? 0 : index) % MARKS.length];
}
// 자녀 동그라미: 기본은 이름 첫 글자, 보호자가 사진을 골랐으면 그 사진. 사진은 이 기기(브라우저 저장소)에만 둔다.
const PHOTO_KEY = 'gp-photo:';
export function photoOf(linkId) {
  try { const value = localStorage.getItem(PHOTO_KEY + linkId); return value && value.startsWith('data:image/') ? value : ''; }
  catch { return ''; }
}
export function setPhoto(linkId, dataUrl) {
  try {
    if (dataUrl) localStorage.setItem(PHOTO_KEY + linkId, dataUrl);
    else localStorage.removeItem(PHOTO_KEY + linkId);
    return true;
  } catch { return false; }
}
export function avatar(link) {
  const item = node('span', null, 'gp-av');
  item.style.setProperty('--c', 'var(--gp-mark-' + colorOf(link.id) + ')');
  item.setAttribute('aria-hidden', 'true');
  const photo = photoOf(link.id);
  if (photo) {
    const img = node('img');
    img.src = photo;
    img.alt = '';
    item.classList.add('has-photo');
    item.append(img);
  } else item.textContent = (link.student_name || '학생').slice(0, 1);
  return item;
}
const picked = link => state.kid === 'all' || state.kid === link.id;
export const homeLinks = () => (home?.links || []).filter(picked);
export const inboxLinks = () => (inbox?.links || []).filter(picked);
export const unreadOf = link => (link.messages || []).filter(message => message.sender_role === 'teacher' && !message.guardian_read_at);
export const noticeKey = (link, notice) => link.id + ':' + notice.id;

// Other files read `home` and `inbox` through their imports; only these two change them.
export function setHome(value) { home = value; }
export function setInbox(value) { inbox = value; }
