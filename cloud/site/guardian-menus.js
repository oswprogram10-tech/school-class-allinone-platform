// Menus of the guardian page: page heads, the menu strip and child picker, home, weekly records, me,
// and loading (renderAll, loadHome, loadInbox, loadPortal). Outside functions it uses only
// guardian-core.js and this file; names from the other guardian modules are used only inside functions.
import {
  $, authPanel, portal, homePanel, recordsPanel, mePanel, panel, kidSheet, TABS, TAB_NAMES, home, inbox, state,
  request, node, button, mark, say, hush, short, recentWeek, weekLabel, avatar, photoOf, setPhoto, homeLinks, inboxLinks,
  unreadOf, setHome, setInbox
} from './guardian-core.js';
import { goTo, maybeCover, isClosed, canClose } from './guardian-book.js';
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
  // PC 펼친 책에서는 마지막 장 다음이 뒤표지(책 덮기)다. 덮인 뒤에는 이전 장만 누를 수 있다.
  const last = state.i === TABS.length - 1, shut = isClosed(), closable = last && canClose();
  prev.disabled = !shut && state.i === 0;
  next.disabled = shut || (last && !closable);
  prev.setAttribute('aria-label', shut ? '이전 장: ' + TAB_NAMES[state.i] + '(책 다시 펼치기)' : state.i === 0 ? '이전 장' : '이전 장: ' + TAB_NAMES[state.i - 1]);
  next.setAttribute('aria-label', shut || (last && !closable) ? '다음 장' : last ? '다음 장: 뒤표지(책 덮기)' : '다음 장: ' + TAB_NAMES[state.i + 1]);
  const now = document.querySelector('.gp-dots-now');
  if (shut) now.replaceChildren(node('b', '끝'), ' 뒤표지');
  else now.replaceChildren(node('b', String(state.i + 1).padStart(2, '0')), ' ' + TAB_NAMES[state.i]);
}

function pickKid(id) {
  state.kid = id;
  state.filter = 'all';
  if (kidSheet.open) kidSheet.close();
  renderAll();
}

// '모두 보기' 표시: 이름 첫 글자처럼 읽히지 않게 글자 대신 두 사람 모양
function allMark() {
  const item = node('span', null, 'gp-av all');
  item.setAttribute('aria-hidden', 'true');
  const NS = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(NS, 'svg');
  for (const [name, value] of [['viewBox', '0 0 24 24'], ['width', '16'], ['height', '16'], ['fill', 'none'], ['stroke', 'currentColor'], ['stroke-width', '2'], ['stroke-linecap', 'round']]) svg.setAttribute(name, value);
  for (const [tag, attrs] of [['circle', {cx: 9, cy: 9, r: 3}], ['circle', {cx: 16.5, cy: 10, r: 2.5}],
    ['path', {d: 'M3.5 19c.5-3 2.7-4.6 5.5-4.6s5 1.6 5.5 4.6M14.5 14.6c2.7-.4 5.2.9 6 4.4'}]]) {
    const shape = document.createElementNS(NS, tag);
    for (const [name, value] of Object.entries(attrs)) shape.setAttribute(name, String(value));
    svg.append(shape);
  }
  item.append(svg);
  return item;
}

function renderKids() {
  const box = $('gp-kids'), pick = $('gp-kid-pick');
  box.replaceChildren();
  pick.replaceChildren();
  const links = home?.links || [];
  document.body.classList.toggle('gp-one-kid', links.length < 2);
  if (links.length < 2) { box.classList.remove('fold'); return; }
  const all = button(null, 'gp-kid all');
  all.append(allMark(), node('span', '모두 보기'));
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
  // 칩이 띠에 다 들어가지 않으면(화면 폭·자녀 수에 따라) 한 버튼으로 모아 시트에서 고른다
  const current = links.find(link => link.id === state.kid);
  const switcher = button(null, 'gp-switch');
  switcher.append(current ? avatar(current) : allMark(),
    node('span', current ? current.student_name || '학생' : '모두 보기', 'who'), node('span', '바꾸기', 'sub'));
  switcher.setAttribute('aria-label', (current ? current.student_name || '학생' : '모두 보기') + ' 보는 중, 자녀 바꾸기');
  switcher.addEventListener('click', () => kidSheet.showModal());
  box.append(switcher);
  const options = [{id: 'all', student_name: '모두 보기', class_name: links.length + '명의 소식을 함께 봐요'}, ...links];
  for (const link of options) {
    const row = button(null, 'gp-pick');
    row.setAttribute('role', 'radio');
    row.setAttribute('aria-checked', String(state.kid === link.id));
    const text = node('span');
    text.append(node('b', link.student_name || '학생'), node('span', link.class_name || '학급', 'sub'));
    row.append(link.id === 'all' ? allMark() : avatar(link), text);
    if (state.kid === link.id) row.append(node('span', '✓', 'ok'));
    row.addEventListener('click', () => pickKid(link.id));
    pick.append(row);
  }
  fitKids();
}
// 접은 상태를 풀고 재 본 뒤, 넘치면 다시 접는다(창 크기가 바뀔 때마다)
function fitKids() {
  const box = $('gp-kids');
  if (!box.querySelector('.gp-kid')) return;
  box.classList.remove('fold');
  if (box.scrollWidth > box.clientWidth + 1) box.classList.add('fold');
}
new ResizeObserver(() => fitKids()).observe(document.querySelector('.gp-top'));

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

// 승인 진행 단계(1 가입 → 4 연결 완료): 홈 할 일과 내 정보에서 같이 쓴다
export function pendingSteps() {
  const steps = node('ol', null, 'gp-steps');
  for (const [label, sub, done, now] of [['가입 완료', '', true, false], ['이메일 인증 완료', '', true, false],
    ['선생님 확인 중', '담당 교사가 연결을 확인하고 있습니다.', false, true], ['연결 완료', '승인되면 공유된 주간 기록이 표시됩니다.', false, false]]) {
    const step = node('li', null, done ? 'done' : now ? 'now' : '');
    const body = node('span', label);
    if (sub) body.append(node('small', sub));
    step.append(body, node('span', done ? '완료' : now ? '진행 중' : '대기', 'st'));
    steps.append(step);
  }
  return steps;
}

// 메시지·가정통신문을 불러오지 못했을 때: '없음'처럼 보이지 않게 오류 상자와 다시 시도 버튼
export function inboxProblem() {
  const box = node('section', null, 'card gp-fail');
  box.append(node('h4', '메시지와 가정통신문을 불러오지 못했어요', 'card-title'),
    node('p', '받은 소식이 없는 것이 아니라, 가져오는 중에 연결이 끊겼어요. 잠시 뒤 다시 시도해 주세요. 주간 기록과 내 정보는 그대로 볼 수 있어요.'));
  const retry = button('다시 시도', 'primary gp-retry');
  retry.addEventListener('click', async () => {
    retry.disabled = true;
    retry.textContent = '불러오는 중…';
    await retryInbox();
  });
  box.append(retry);
  return box;
}
// 아직 불러오는 중(처음 들어온 직후)인지
export const inboxWaiting = () => !inbox && !state.inboxError;
// 메시지·가정통신문 메뉴가 비었을 때 다음에 할 일을 알려 주는 안내
export function noLinkHint(after) {
  const links = home?.links || [];
  const box = node('div', null, 'gp-empty');
  if (!links.length) {
    box.append(node('p', '아직 연결된 자녀가 없어요. 담임선생님께 받은 초대 코드를 ‘내 정보’에서 입력해 주세요. 연결이 승인되면 ' + after, 'empty-state'));
    const go = button('초대 코드 입력하러 가기', 'secondary');
    go.addEventListener('click', () => { goTo(4); setTimeout(() => $('accept-invite-form').elements.invite_code.focus({preventScroll: true}), 50); });
    box.append(go);
  } else {
    box.append(node('p', '담임선생님이 자녀 연결을 확인하고 있어요. 승인되면 ' + after, 'empty-state'));
    const go = button('연결 진행 상황 보기', 'secondary');
    go.addEventListener('click', () => goTo(4, {focus: true}));
    box.append(go);
  }
  return box;
}

function renderHomePanel() {
  const [pl, pr] = pages(homePanel);
  pl.replaceChildren();
  pr.replaceChildren();
  const failed = state.inboxError;
  const links = inboxLinks();
  const waiting = [], unread = [];
  for (const link of links) {
    for (const notice of link.notices || []) if (!notice.reply) waiting.push([link, notice]);
    if (unreadOf(link).length) unread.push(link);
  }
  const reports = homeLinks().flatMap(link => (link.reports || []).map(report => [link, report]));
  const fresh = reports.filter(([, report]) => recentWeek(report));
  const pending = homeLinks().filter(link => link.status !== 'active');
  const anyActive = homeLinks().some(link => link.status === 'active');
  const total = waiting.length + unread.length;
  let title, lede;
  if (failed) {
    title = ['소식을 ', mark('불러오지 못했어요', 'o')];
    lede = '선생님 메시지와 가정통신문을 가져오지 못했어요. 아래 ‘다시 시도’를 눌러 주세요.';
  } else if (total) {
    title = ['확인할 것이 ', mark(total + '개', 'y'), ' 있어요'];
    lede = '회신이 필요한 가정통신문과 읽지 않은 메시지를 모았어요.';
  } else if (!home?.links?.length) {
    title = ['자녀를 ', mark('연결해 주세요', 'y')];
    lede = '담임선생님께 받은 초대 코드를 ‘내 정보’에서 입력하면 자녀의 소식이 이곳에 모여요.';
  } else if (pending.length && !anyActive) {
    title = ['선생님이 연결을 ', mark('확인하고 있어요', 'y')];
    lede = '승인되면 메시지·가정통신문·주간 기록을 여기서 볼 수 있어요.';
  } else {
    title = ['새로 확인할 것은 ', mark('없어요', 'g')];
    lede = '선생님이 가정통신문을 보내거나 주간 기록을 공유하면 이곳에 모아 보여 드려요.';
  }
  pl.append(head(0, title, lede));

  const stats = node('div', null, 'gp-stats');
  for (const [count, label, target, fromInbox] of [[waiting.length, '회신할 통신문', 3, true], [unread.length, '안 읽은 대화', 2, true], [fresh.length, '최근 7일 기록', 1, false]]) {
    const unknown = fromInbox && (failed || inboxWaiting());
    const stat = button(null, 'gp-stat' + (unknown || !count ? ' zero' : ''));
    const number = node('b', unknown ? '–' : String(count));
    if (unknown) number.setAttribute('aria-label', failed ? '불러오지 못함' : '불러오는 중');
    stat.append(number, node('span', label));
    stat.addEventListener('click', () => goTo(target, {focus: true}));
    stats.append(stat);
  }
  pl.append(stats);

  const todo = node('section', null, 'card gp-todo');
  todo.append(node('h4', '할 일', 'card-title'));
  if (failed) todo.append(inboxProblem());
  if (!failed && !total && !fresh.length && !pending.length) {
    if (home?.links?.length) todo.append(node('p', '지금은 확인할 일이 없어요. 새 소식이 오면 메뉴에 숫자로 알려 드려요.', 'empty-state'));
    else todo.append(noLinkHint('할 일이 이곳에 모여요.'));
  }
  if (waiting.length) todo.append(group('회신 기다리는 가정통신문', waiting.map(([link, notice]) =>
    todoItem(notice.title || '가정통신문', (link.student_name || '학생') + ' · ' + short(notice.published_at),
      noticeKind(notice), () => openNotice(link.id, notice.id)))));
  if (unread.length) todo.append(group('읽지 않은 메시지', unread.map(link =>
    todoItem((link.student_name || '학생') + ' 담당 교사', '새 메시지 ' + unreadOf(link).length + '개', null, () => openThread(link.id)))));
  if (fresh.length) todo.append(group('최근 7일 새 기록', fresh.map(([link, report]) =>
    todoItem(weekLabel(report) ? weekLabel(report) + ' 배움 요약' : '주간 배움 요약', link.student_name || '학생', null, () => goTo(1, {focus: true})))));
  for (const link of pending) {
    const box = node('details', null, 'gp-group gp-wait');
    box.open = true;
    box.append(node('summary', '연결 확인 중 · ' + (link.student_name || '학생')), pendingSteps());
    todo.append(box);
  }

  const latest = node('section', null, 'card gp-latest');
  latest.append(node('h4', '최근 메시지', 'card-title'));
  const withMessages = links.filter(link => link.messages?.length);
  if (failed) latest.append(node('p', '메시지를 불러오면 여기에 보여요.', 'empty-state'));
  else if (inboxWaiting()) latest.append(node('p', '불러오는 중이에요.', 'empty-state'));
  else if (!withMessages.length) {
    latest.append(node('p', links.length ? '아직 주고받은 메시지가 없어요. 궁금한 점은 담임선생님께 먼저 보낼 수 있어요.' : '자녀 연결이 승인되면 담임선생님과 메시지를 주고받을 수 있어요.', 'empty-state'));
    if (links.length) {
      const go = button('메시지 보내러 가기', 'text-button');
      go.addEventListener('click', () => goTo(2, {focus: true}));
      latest.append(go);
    }
  }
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
  // 휴대폰: 할 일을 먼저(왼쪽 면 = 위). PC 펼친 책: 최근 메시지는 왼쪽 면, 할 일은 오른쪽 면에 두어 두 면의 무게를 맞춘다.
  if (wide.matches) { pl.append(latest); pr.append(todo, nextButton(0)); }
  else { pl.append(todo); pr.append(latest, nextButton(0)); }
}
const wide = matchMedia('(min-width: 960px)');
wide.addEventListener('change', () => { if (home) renderHomePanel(); });
// 가정통신문 종류: 동의 요청은 주황, 안내(확인 회신)는 파랑 칠
export function noticeKind(notice) {
  return node('span', notice.kind === 'consent' ? '동의 요청' : '안내', 'pill ' + (notice.kind === 'consent' ? 'o' : 'b'));
}

/* ---------- 02 주간 기록 ---------- */
// 스크롤 칸 안에서만 움직인다(scrollIntoView는 바깥 책 틀까지 밀어 버린다)
function scrollToCard(card) {
  let scroller = card.parentElement;
  while (scroller && !(scroller.scrollHeight > scroller.clientHeight && /(auto|scroll)/.test(getComputedStyle(scroller).overflowY))) scroller = scroller.parentElement;
  if (!scroller) return;
  scroller.scrollTo({top: scroller.scrollTop + card.getBoundingClientRect().top - scroller.getBoundingClientRect().top - 12,
    behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'});
  const title = card.querySelector('h3');
  if (title) { title.tabIndex = -1; title.focus({preventScroll: true}); }
}

function renderHome() {
  const headBox = recordsPanel.querySelector('[data-head="records"]');
  const links = homeLinks();
  const reports = links.flatMap(link => link.reports || []);
  headBox.replaceChildren(head(1, ['선생님이 고른 ', mark('배움 기록', 'g')],
    '담당 교사가 직접 확인하고 공유한 주간 요약과 출결·알림장을 자녀별로 보여 드려요.'));
  const mini = node('div', null, 'gp-mini');
  for (const [label, count] of [['공유된 요약', reports.length], ['학습 기록', reports.reduce((sum, report) => sum + (report.records?.length || 0), 0)], ['최근 7일', reports.filter(recentWeek).length]]) {
    const box = node('div', null, 'card' + (count ? '' : ' zero'));
    box.append(node('span', label), node('b', String(count)));
    mini.append(box);
  }
  headBox.append(mini);
  // 자녀가 둘 이상이면 바로 가기: 첫째를 끝까지 내리지 않아도 둘째로 간다
  if (links.length > 1) {
    const jump = node('nav', null, 'gp-jump');
    jump.setAttribute('aria-label', '자녀별 기록 바로 가기');
    jump.append(node('span', '바로 가기', 'sub'));
    for (const link of links) {
      const go = button(null, 'gp-kid');
      go.append(avatar(link), node('span', link.student_name || '학생'));
      go.addEventListener('click', () => {
        const card = [...document.querySelectorAll('#children-list .child-card')].find(item => item.dataset.link === link.id);
        if (card) scrollToCard(card);
      });
      jump.append(go);
    }
    headBox.append(jump);
  }
  const root = $('children-list');
  root.replaceChildren();
  if (!home?.links?.length) {
    root.append(node('p', '아직 연결된 자녀가 없어요. 담임선생님께 받은 초대 코드를 ‘내 정보’에서 입력하면 선생님이 공유한 기록이 이곳에 보여요.', 'empty-state'));
  }
  for (const child of links) {
    const card = node('article', null, 'child-card');
    card.dataset.link = child.id;
    const heading = node('div', null, 'child-heading');
    const title = node('div');
    title.append(node('h3', child.student_name || '학생'), node('p', child.class_name || '학급'));
    const badge = node('span', child.status === 'active' ? '교사 승인 완료' : '교사 승인 대기',
      'badge' + (child.status === 'active' ? ' active' : ''));
    heading.append(avatar(child), title, badge);
    card.append(heading);
    if (child.status !== 'active') {
      card.append(node('p', '담당 교사가 연결을 확인하고 있어요. 승인되면 선생님이 공유한 주간 기록과 출결·알림장이 이곳에 보여요.', 'empty-state'));
    } else {
      card.append(node('h4', '학교생활', 'gp-part'), schoolLifeBlock(child), node('h4', '주간 배움 요약', 'gp-part'));
      if (!child.reports?.length && !child.wellbeing_summaries?.length) {
        card.append(node('p', '선생님이 아직 공유한 주간 기록이 없어요. 공유되면 이곳과 홈의 ‘할 일’에 함께 보여요.', 'empty-state'));
      }
      for (const report of child.reports || []) {
        const reportCard = node('section', null, 'report-card');
        const titleRow = node('h4', (weekLabel(report) || '주간') + ' ');
        if (recentWeek(report)) titleRow.append(node('span', '새 기록', 'pill fill-y'));
        reportCard.append(node('p', '주간 배움 요약', 'report-date'), titleRow,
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
// 사진은 가운데를 정사각형으로 잘라 160px로 줄인 뒤 이 기기에만 저장한다(학교 서버로 보내지 않음)
const PHOTO_SIZE = 160;
async function shrinkPhoto(file) {
  if (!file || !/^image\//.test(file.type)) throw new Error('사진 파일(JPG·PNG 등)을 골라 주세요.');
  if (file.size > 15 * 1024 * 1024) throw new Error('사진이 너무 커요. 15MB보다 작은 사진을 골라 주세요.');
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.decoding = 'async';
    img.src = url;
    await img.decode();
    const side = Math.min(img.naturalWidth, img.naturalHeight);
    if (!side) throw new Error('사진을 읽지 못했어요. 다른 사진을 골라 주세요.');
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = PHOTO_SIZE;
    canvas.getContext('2d').drawImage(img, (img.naturalWidth - side) / 2, (img.naturalHeight - side) / 2, side, side, 0, 0, PHOTO_SIZE, PHOTO_SIZE);
    return canvas.toDataURL('image/jpeg', 0.85);
  } catch (error) {
    throw error instanceof Error && /사진/.test(error.message) ? error : new Error('사진을 읽지 못했어요. 다른 사진을 골라 주세요.');
  } finally { URL.revokeObjectURL(url); }
}
function photoControls(link) {
  const box = node('span', null, 'gp-photo');
  const input = node('input');
  input.type = 'file';
  input.accept = 'image/*';
  input.hidden = true;
  const change = button(photoOf(link.id) ? '사진 바꾸기' : '사진 넣기', 'text-button');
  change.setAttribute('aria-label', (link.student_name || '학생') + ' ' + change.textContent);
  change.addEventListener('click', () => input.click());
  input.addEventListener('change', async () => {
    const file = input.files?.[0];
    input.value = '';
    if (!file) return;
    try {
      const data = await shrinkPhoto(file);
      if (!setPhoto(link.id, data)) throw new Error('이 기기에 사진을 저장하지 못했어요. 브라우저 저장 공간을 확인해 주세요.');
      renderAll();
      say((link.student_name || '학생') + ' 사진을 바꿨어요. 이 기기에서만 보여요.');
    } catch (error) { say(error.message, {error: true}); }
  });
  box.append(input, change);
  if (photoOf(link.id)) {
    const clear = button('기본으로', 'text-button');
    clear.setAttribute('aria-label', (link.student_name || '학생') + ' 사진 지우고 이름 글자로');
    clear.addEventListener('click', () => {
      setPhoto(link.id, '');
      renderAll();
      say((link.student_name || '학생') + ' 사진을 지웠어요.');
    });
    box.append(clear);
  }
  return box;
}

function renderMe() {
  mePanel.querySelector('[data-head="me"]').replaceChildren(head(4, ['내 ', mark('정보', 'p')], '연결된 자녀와 이 기기의 설정을 관리해요.'));
  const guardianName = String(home?.guardian?.name || '').trim() || '보호자';
  $('guardian-name').textContent = guardianName;
  $('guardian-email').textContent = home?.guardian?.email || '';
  const meAv = mePanel.querySelector('.gp-av-me');
  if (meAv) meAv.textContent = Array.from(guardianName)[0] || '보';
  const root = $('me-children');
  root.replaceChildren();
  if (!home?.links?.length) root.append(node('p', '아직 연결된 자녀가 없어요. 담임선생님께 받은 초대 코드를 아래 칸에 입력해 주세요.', 'empty-state'));
  for (const link of home?.links || []) {
    const row = node('div', null, 'gp-link-row');
    const text = node('span');
    text.append(node('b', link.student_name || '학생'), node('span', link.class_name || '학급', 'sub'), photoControls(link));
    row.append(avatar(link), text, node('span', link.status === 'active' ? '교사 승인 완료' : '교사 승인 대기', 'pill ' + (link.status === 'active' ? 'ok' : 'mute')));
    root.append(row);
    if (link.status !== 'active') root.append(pendingSteps());
  }
  if (home?.links?.length) root.append(node('p', '자녀 사진은 이 기기에만 저장돼요. 학교나 선생님께 보내지지 않고, 다른 기기에서는 이름 글자로 보여요.', 'gp-photo-note'));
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
  state.inboxError = false;
  renderInbox();
}

const INBOX_FAILED = '메시지와 가정통신문을 불러오지 못했어요. 화면의 ‘다시 시도’를 눌러 주세요.';
export async function loadPortal() {
  await loadHome();
  try { await loadInbox(); }
  catch (error) {
    state.inboxError = true;
    renderAll();
    say(INBOX_FAILED, {error: true});
  }
}
// 오류 상자의 '다시 시도'
export async function retryInbox() {
  try {
    await loadInbox();
    hush();
    say('메시지와 가정통신문을 다시 불러왔어요.');
  } catch (error) {
    state.inboxError = true;
    renderAll();
    say('아직 불러오지 못했어요. 인터넷 연결을 확인한 뒤 잠시 뒤 다시 시도해 주세요.', {error: true});
  }
}

/* ---------- PC 펼친 책: 면 안에 더 내려 볼 내용이 있으면 아래를 흐리게 ---------- */
// 표시는 style 변수(--gp-tail: 0 = 아래가 흐려짐)로만 한다. 클래스·속성은 건드리지 않는다.
function markMore(page) {
  const more = page.scrollHeight - page.clientHeight - page.scrollTop > 8;
  if (more) page.style.setProperty('--gp-tail', '0'); else page.style.removeProperty('--gp-tail');
}
for (const page of document.querySelectorAll('#gp-track .gp-pl, #gp-track .gp-pr')) {
  page.addEventListener('scroll', () => markMore(page), {passive: true});
  new ResizeObserver(() => markMore(page)).observe(page);
  new MutationObserver(() => markMore(page)).observe(page, {childList: true, subtree: true, attributes: true, attributeFilter: ['open', 'hidden']});
}
