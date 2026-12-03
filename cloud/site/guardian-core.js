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
// i: 지금 보는 메뉴, kid: 고른 자녀 연결(all = 모두), filter: 가정통신문 거르기, sheet: 상세 판에 띄운 것, pick: 고른 회신
export const state = {i: 0, kid: 'all', filter: 'all', sheet: null, pick: {}};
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
export function say(text) {
  portalStatus.textContent = text;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { portalStatus.textContent = ''; }, 5000);
}
export function fmt(value) {
  if (!value) return '';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString('ko-KR');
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
function colorOf(linkId) {
  const index = (home?.links || []).findIndex(link => link.id === linkId);
  return MARKS[(index < 0 ? 0 : index) % MARKS.length];
}
export function avatar(link) {
  const item = node('span', (link.student_name || '학생').slice(0, 1), 'gp-av');
  item.style.setProperty('--c', 'var(--gp-mark-' + colorOf(link.id) + ')');
  item.setAttribute('aria-hidden', 'true');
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
