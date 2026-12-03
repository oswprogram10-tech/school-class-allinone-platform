// Menus of the guardian page: page heads, the menu strip and child picker, home, weekly records, me,
// and loading (renderAll, loadHome, loadInbox, loadPortal). Outside functions it uses only
// guardian-core.js and this file; names from the other guardian modules are used only inside functions.
import {
  $, authPanel, portal, homePanel, recordsPanel, mePanel, panel, kidSheet, TABS, TAB_NAMES, home, state,
  request, node, button, mark, say, short, recent, avatar, homeLinks, inboxLinks, unreadOf, setHome, setInbox
} from './guardian-core.js';
import { goTo, maybeCover } from './guardian-book.js';
import { renderMessages, renderNotices, drawSheet, openThread, openNotice } from './guardian-inbox.js';
import { schoolLifeBlock } from './guardian-school-life.js';

// 펼침면 안의 두 면: [왼쪽 면, 오른쪽 면]. 휴대폰에서는 둘이 위아래로 이어지는 블록이다.
export const pages = panel => [panel.querySelector('.gp-pl'), panel.querySelector('.gp-pr')];

export function head(index, titleParts, lede) {
  const box = node('div', null, 'gp-head');
  const idx = node('p', null, 'gp-idx');
  idx.append(node('b', String(index + 1).padStart(2, '0')), node('span', TAB_NAMES[index]));
  const title = node('h3');
  title.tabIndex = -1;
  title.append(...titleParts);
  box.append(idx, title);
  if (lede) box.append(node('p', lede));
  return box;
}
export function nextButton(index) {
  const last = index === TABS.length - 1;
  const target = last ? 0 : index + 1;
  const next = button(null, 'gp-next');
  const label = node('span');
  label.append(node('span', (last ? '처음으로 · ' : '다음 · ') + String(target + 1).padStart(2, '0')), node('b', TAB_NAMES[target]));
  next.append(label, node('span', last ? '↑' : '↓', 'arrow'));
  next.addEventListener('click', () => goTo(target, {focus: true}));
  return next;
}

/* ---------- 메뉴 표시·자녀 고르기 ---------- */
export function renderNav() {
  const unread = inboxLinks().filter(link => unreadOf(link).length).length;
  const waiting = inboxLinks().reduce((sum, link) => sum + (link.notices || []).filter(notice => !notice.reply).length, 0);
  const counts = {messages: unread, notices: waiting};
  document.querySelectorAll('[data-guardian-tab]').forEach(tab => {
    const name = tab.dataset.guardianTab;
    if (TABS.indexOf(name) === state.i) tab.setAttribute('aria-current', 'true');
    else tab.removeAttribute('aria-current');
    tab.querySelector('.gp-count')?.remove();
    if (counts[name]) {
      const count = node('span', String(counts[name]), 'gp-count');
      count.setAttribute('aria-label', counts[name] + '개 확인 필요');
      tab.append(count);
    }
  });
  const prev = document.querySelector('.gp-turn.prev'), next = document.querySelector('.gp-turn.next');
  prev.disabled = state.i === 0;
  next.disabled = state.i === TABS.length - 1;
  prev.setAttribute('aria-label', state.i === 0 ? '이전 장' : '이전 장: ' + TAB_NAMES[state.i - 1]);
  next.setAttribute('aria-label', state.i === TABS.length - 1 ? '다음 장' : '다음 장: ' + TAB_NAMES[state.i + 1]);
  const now = document.querySelector('.gp-dots-now');
  now.replaceChildren(node('b', String(state.i + 1).padStart(2, '0')), ' ' + TAB_NAMES[state.i]);
}

function pickKid(id) {
  state.kid = id;
  state.filter = 'all';
  if (kidSheet.open) kidSheet.close();
  renderAll();
}

function renderKids() {
  const box = $('gp-kids'), pick = $('gp-kid-pick');
  box.replaceChildren();
  pick.replaceChildren();
  const links = home?.links || [];
  box.classList.toggle('many', links.length >= 3);
  document.body.classList.toggle('gp-one-kid', links.length < 2);
  if (links.length < 2) return;
  const all = button('모두 보기', 'gp-kid all');
  all.setAttribute('aria-pressed', String(state.kid === 'all'));
  all.addEventListener('click', () => pickKid('all'));
  box.append(all);
  for (const link of links) {
    const chip = button(null, 'gp-kid' + (link.status === 'active' ? '' : ' pending'));
    chip.append(avatar(link), node('span', (link.student_name || '학생') + (link.status === 'active' ? '' : ' · 확인 중')));
    chip.setAttribute('aria-pressed', String(state.kid === link.id));
    chip.addEventListener('click', () => pickKid(link.id));
    box.append(chip);
  }
  // 자녀가 셋 이상이면 좁은 화면에서는 한 버튼으로 모아 아래 시트에서 고른다
  const current = links.find(link => link.id === state.kid);
  const switcher = button(null, 'gp-switch');
  switcher.append(current ? avatar(current) : node('span', '모', 'gp-av all'),
    node('span', current ? current.student_name || '학생' : '모두 보기'), node('span', '바꾸기', 'sub'));
  switcher.addEventListener('click', () => kidSheet.showModal());
  box.append(switcher);
  const options = [{id: 'all', student_name: '모두 보기', class_name: links.length + '명의 소식을 함께 봐요'}, ...links];
  for (const link of options) {
    const row = button(null, 'gp-pick');
    row.setAttribute('role', 'radio');
    row.setAttribute('aria-checked', String(state.kid === link.id));
    const text = node('span');
    text.append(node('b', link.student_name || '학생'), node('span', link.class_name || '학급', 'sub'));
    row.append(link.id === 'all' ? node('span', '모', 'gp-av all') : avatar(link), text);
    if (state.kid === link.id) row.append(node('span', '✓', 'ok'));
    row.addEventListener('click', () => pickKid(link.id));
    pick.append(row);
  }
}

/* ---------- 01 홈 ---------- */
function todoItem(title, meta, tag, onOpen) {
  const item = button(null, 'gp-item');
  const line = node('span', null, 't');
  if (tag) line.append(tag);
  line.append(node('span', title));
  item.append(line, node('span', meta, 'm'), node('span', '→', 'go'));
  item.addEventListener('click', onOpen);
  return item;
}
function group(title, items) {
  const box = node('details', null, 'gp-group');
  box.open = true;
  box.append(node('summary', title + ' · ' + items.length));
  box.append(...items);
  return box;
}

function renderHomePanel() {
  const [pl, pr] = pages(homePanel);
  pl.replaceChildren();
  pr.replaceChildren();
  const links = inboxLinks();
  const waiting = [], unread = [];
  for (const link of links) {
    for (const notice of link.notices || []) if (!notice.reply) waiting.push([link, notice]);
    if (unreadOf(link).length) unread.push(link);
  }
  const reports = homeLinks().flatMap(link => (link.reports || []).map(report => [link, report]));
  const fresh = reports.filter(([, report]) => recent(report.created_at));
  const total = waiting.length + unread.length;
  pl.append(head(0, total
    ? ['확인할 것이 ', mark(total + '개', 'y'), ' 있어요']
    : ['새로 확인할 것은 ', mark('없어요', 'g')],
    total ? '회신이 필요한 가정통신문과 읽지 않은 메시지를 모았어요.' : '선생님이 새 소식을 보내면 이곳에 모아 보여 드려요.'));

  const stats = node('div', null, 'gp-stats');
  for (const [count, label, target] of [[waiting.length, '회신할 가정통신문', 3], [unread.length, '읽지 않은 대화', 2], [fresh.length, '최근 7일 새 기록', 1]]) {
    const stat = button(null, 'gp-stat' + (count ? '' : ' zero'));
    stat.append(node('b', String(count)), node('span', label));
    stat.addEventListener('click', () => goTo(target, {focus: true}));
    stats.append(stat);
  }
  pl.append(stats);

  const grid = node('div', null, 'gp-home-grid');
  const todo = node('section', null, 'card');
  todo.append(node('h4', '할 일', 'card-title'));
  if (!total && !fresh.length) todo.append(node('p', '지금은 확인할 일이 없어요.', 'empty-state'));
  if (waiting.length) todo.append(group('회신 기다리는 가정통신문', waiting.map(([link, notice]) =>
    todoItem(notice.title || '가정통신문', (link.student_name || '학생') + ' · ' + short(notice.published_at),
      node('span', notice.kind === 'consent' ? '동의 요청' : '안내', 'pill ' + (notice.kind === 'consent' ? 'o' : 'b')),
      () => openNotice(link.id, notice.id)))));
  if (unread.length) todo.append(group('읽지 않은 메시지', unread.map(link =>
    todoItem((link.student_name || '학생') + ' 담당 교사', '새 메시지 ' + unreadOf(link).length + '개', null, () => openThread(link.id)))));
  if (fresh.length) todo.append(group('최근 7일 새 기록', fresh.map(([link, report]) =>
    todoItem('주간 배움 요약', (link.student_name || '학생') + ' · ' + (report.week_start || '') + ' ~ ' + (report.week_end || ''), null, () => goTo(1, {focus: true})))));
  const pending = homeLinks().filter(link => link.status !== 'active');
  if (pending.length) todo.append(group('연결 확인 중', pending.map(link =>
    todoItem(link.student_name || '학생', '담당 교사가 연결을 확인하고 있습니다.', null, () => goTo(4, {focus: true})))));

  const latest = node('section', null, 'card gp-latest');
  latest.append(node('h4', '최근 메시지', 'card-title'));
  const withMessages = links.filter(link => link.messages?.length);
  if (!withMessages.length) latest.append(node('p', '아직 주고받은 메시지가 없습니다.', 'empty-state'));
  for (const link of withMessages) {
    const last = link.messages[link.messages.length - 1];
    const preview = node('div', null, 'gp-preview');
    preview.append(node('span', (link.student_name || '학생') + ' · ' + (last.sender_role === 'teacher' ? '담당 교사' : '보호자(나)') + ' · ' + short(last.created_at), 'who'),
      node('p', last.body || ''));
    const open = button('대화 열기', 'text-button');
    open.addEventListener('click', () => openThread(link.id));
    preview.append(open);
    latest.append(preview);
  }
  grid.append(todo);
  pl.append(latest);
  pr.append(grid, nextButton(0));
}

/* ---------- 02 주간 기록 ---------- */
function renderHome() {
  const headBox = recordsPanel.querySelector('[data-head="records"]');
  const links = homeLinks();
  const reports = links.flatMap(link => link.reports || []);
  headBox.replaceChildren(head(1, ['선생님이 고른 ', mark('배움 기록', 'g')],
    '담당 교사가 직접 확인하고 공유한 주간 요약만 보여 드려요.'));
  const mini = node('div', null, 'gp-mini');
  for (const [label, count] of [['공유된 주간 요약', reports.length], ['학습 기록', reports.reduce((sum, report) => sum + (report.records?.length || 0), 0)], ['최근 7일', reports.filter(report => recent(report.created_at)).length]]) {
    const box = node('div', null, 'card');
    box.append(node('span', label), node('b', String(count)));
    mini.append(box);
  }
  headBox.append(mini);
  const root = $('children-list');
  root.replaceChildren();
  if (!home?.links?.length) {
    root.append(node('p', '아직 자녀 연결 요청이 없습니다. 담당 교사에게 연결 초대를 요청해 주세요.', 'empty-state'));
  }
  for (const child of links) {
    const card = node('article', null, 'child-card');
    const heading = node('div', null, 'child-heading');
    const title = node('div');
    title.append(node('h3', child.student_name || '학생'), node('p', child.class_name || '학급'));
    const badge = node('span', child.status === 'active' ? '교사 승인 완료' : '교사 승인 대기',
      'badge' + (child.status === 'active' ? ' active' : ''));
    heading.append(avatar(child), title, badge);
    card.append(heading);
    if (child.status !== 'active') {
      card.append(node('p', '담당 교사가 연결을 확인하고 있습니다. 승인되면 이곳에 공유된 주간 기록이 표시됩니다.', 'empty-state'));
    } else {
      if (!child.reports?.length && !child.wellbeing_summaries?.length) {
        card.append(node('p', '교사가 아직 공유한 주간 기록이 없습니다.', 'empty-state'));
      }
      card.append(schoolLifeBlock(child));
      for (const report of child.reports || []) {
        const reportCard = node('section', null, 'report-card');
        const titleRow = node('h4', '주간 배움 요약 ');
        if (recent(report.created_at)) titleRow.append(node('span', '새 기록', 'pill fill-y'));
        reportCard.append(titleRow,
          node('p', `${report.week_start || ''} ~ ${report.week_end || ''}`, 'report-date'),
          node('p', report.summary, 'report-summary'));
        if (report.records?.length) {
          const list = node('ul', null, 'record-list');
          for (const record of report.records) {
            const entry = node('li');
            entry.append(node('strong', record.title || '학습 기록'));
            if (record.subject) entry.append(node('span', record.subject + ' · '));
            entry.append(node('span', record.content || ''));
            list.append(entry);
          }
          reportCard.append(list);
        }
        card.append(reportCard);
      }
      for (const summary of child.wellbeing_summaries || []) {
        const summaryCard = node('details', null, 'report-card calm');
        const summaryHead = node('summary');
        summaryHead.append(node('h4', '마음 지원 요약'), node('span', null, 'hint'));
        summaryCard.append(summaryHead,
          node('p', `${summary.period_start || ''} ~ ${summary.period_end || ''}`, 'report-date'),
          node('p', summary.summary, 'report-summary'),
          node('p', '선생님이 직접 작성한 요약입니다. 감정 체크인 원문과 메모는 포함되지 않습니다.', 'report-date'));
        card.append(summaryCard);
      }
    }
    root.append(card);
  }
  recordsPanel.querySelector('[data-next="records"]').replaceChildren(nextButton(1));
}

/* ---------- 05 내 정보 ---------- */
function renderMe() {
  mePanel.querySelector('[data-head="me"]').replaceChildren(head(4, ['내 ', mark('보호자 포털', 'p')], ''));
  const guardianName = String(home?.guardian?.name || '').trim() || '보호자';
  $('guardian-name').textContent = guardianName;
  $('guardian-email').textContent = home?.guardian?.email || '';
  const meAv = mePanel.querySelector('.gp-av-me');
  if (meAv) meAv.textContent = Array.from(guardianName)[0] || '보';
  const root = $('me-children');
  root.replaceChildren();
  if (!home?.links?.length) root.append(node('p', '아직 자녀 연결 요청이 없습니다. 담당 교사에게 연결 초대를 요청해 주세요.', 'empty-state'));
  for (const link of home?.links || []) {
    const row = node('div', null, 'gp-link-row');
    const text = node('span');
    text.append(node('b', link.student_name || '학생'), node('span', link.class_name || '학급', 'sub'));
    row.append(avatar(link), text, node('span', link.status === 'active' ? '교사 승인 완료' : '교사 승인 대기', 'pill ' + (link.status === 'active' ? 'ok' : 'mute')));
    root.append(row);
    if (link.status !== 'active') {
      const steps = node('ol', null, 'gp-steps');
      for (const [label, sub, done, now] of [['가입 완료', '', true, false], ['이메일 인증 완료', '', true, false],
        ['선생님 확인 중', '담당 교사가 연결을 확인하고 있습니다.', false, true], ['연결 완료', '승인되면 공유된 주간 기록이 표시됩니다.', false, false]]) {
        const step = node('li', null, done ? 'done' : now ? 'now' : '');
        const body = node('span', label);
        if (sub) body.append(node('small', sub));
        step.append(body, node('span', done ? '완료' : now ? '진행 중' : '대기', 'st'));
        steps.append(step);
      }
      root.append(steps);
    }
  }
  mePanel.querySelector('[data-next="me"]').replaceChildren(nextButton(4));
}

/* ---------- 불러오기 ---------- */
function renderAll() {
  renderKids();
  renderHomePanel();
  renderHome();
  renderMessages();
  renderNotices();
  renderMe();
  renderNav();
}

function renderInbox() {
  renderAll();
  if (panel.open) drawSheet();
}

async function loadHome() {
  setHome(await request('home'));
  if (state.kid !== 'all' && !home.links?.some(link => link.id === state.kid)) state.kid = 'all';
  authPanel.hidden = true;
  portal.hidden = false;
  document.body.classList.add('gp-in-portal');
  renderAll();
  maybeCover();
}

export async function loadInbox() {
  setInbox(await request('inbox'));
  renderInbox();
}

export async function loadPortal() {
  await loadHome();
  try { await loadInbox(); }
  catch (error) {
    say('메시지와 가정통신문을 불러오지 못했습니다. 잠시 뒤 다시 시도해 주세요.');
  }
}
