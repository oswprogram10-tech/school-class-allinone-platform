// Messages and home notices of the guardian page: the two list menus and the detail sheet (thread and
// notice) with its listeners. Outside functions it uses only guardian-core.js and this file; names from
// the other guardian modules are used only inside functions.
import {
  portal, portalStatus, messagesPanel, noticesPanel, panel, kidSheet, inbox, state, request, node, button,
  mark, say, fmt, short, avatar, inboxLinks, unreadOf, noticeKey
} from './guardian-core.js';
import { pages, head, nextButton, loadInbox } from './guardian-menus.js';

/* ---------- 03 메시지 ---------- */
export function renderMessages() {
  const [pl, pr] = pages(messagesPanel);
  pl.replaceChildren(head(2, ['담임선생님과 1:1 ', mark('메시지', 'b')],
    '선생님과 주고받은 이야기를 자녀별로 모았어요.'));
  pr.replaceChildren();
  const links = inboxLinks();
  if (!links.length) {
    pr.append(node('p', '교사가 승인한 자녀 연결이 있어야 메시지를 주고받을 수 있습니다.', 'empty-state'), nextButton(2));
    return;
  }
  pl.append(node('p', '보낸 메시지는 담당 교사만 볼 수 있어요. 급한 일은 학교로 전화해 주세요.', 'gp-guide'));
  const list = node('div', null, 'gp-list');
  for (const link of links) {
    const unread = unreadOf(link).length;
    const last = link.messages?.[link.messages.length - 1];
    const row = button(null, 'gp-row' + (unread ? ' unread' : ''));
    const text = node('span');
    const name = node('b', (link.student_name || '학생') + ' 담당 교사');
    text.append(name, node('span', last ? last.body || '' : '아직 주고받은 메시지가 없습니다.', 'sub'));
    const side = node('span', null, 'side');
    side.append(node('span', last ? short(last.created_at) : link.class_name || ''));
    if (unread) side.append(node('span', '새 ' + unread, 'pill o'));
    row.append(avatar(link), text, side);
    row.addEventListener('click', () => openThread(link.id));
    list.append(row);
  }
  pr.append(list, nextButton(2));
}

/* ---------- 04 가정통신문 ---------- */
export function renderNotices() {
  const [pl, pr] = pages(noticesPanel);
  pl.replaceChildren(head(3, ['회신이 필요한 ', mark('가정통신문', 'y')],
    '읽음과 회신은 따로 기록돼요. 동의 요청은 직접 골라 회신해 주세요.'));
  pr.replaceChildren();
  const links = inboxLinks();
  if (!links.length) {
    pr.append(node('p', '교사가 승인한 자녀 연결이 있어야 가정통신문을 볼 수 있습니다.', 'empty-state'), nextButton(3));
    return;
  }
  const all = links.flatMap(link => (link.notices || []).map(notice => [link, notice]))
    .sort((a, b) => String(b[1].published_at || '').localeCompare(String(a[1].published_at || '')));
  const filters = node('div', null, 'gp-filters');
  filters.setAttribute('role', 'group');
  filters.setAttribute('aria-label', '가정통신문 거르기');
  for (const [value, label] of [['all', '전체'], ['waiting', '회신 필요'], ['done', '회신 완료']]) {
    const count = value === 'all' ? all.length : all.filter(([, notice]) => value === 'done' ? notice.reply : !notice.reply).length;
    const chip = button(label + ' ' + count, 'gp-filter');
    chip.setAttribute('aria-pressed', String(state.filter === value));
    chip.addEventListener('click', () => { state.filter = value; renderNotices(); });
    filters.append(chip);
  }
  pl.append(filters);
  const shown = all.filter(([, notice]) => state.filter === 'all' || (state.filter === 'done' ? notice.reply : !notice.reply));
  if (!shown.length) pr.append(node('p', all.length ? '이 조건에 맞는 가정통신문이 없습니다.' : '아직 받은 가정통신문이 없습니다.', 'empty-state'));
  const list = node('div', null, 'gp-list');
  for (const [link, notice] of shown) {
    const row = button(null, 'gp-row' + (notice.read_at ? '' : ' unread'));
    const text = node('span');
    const name = node('b');
    if (!notice.read_at) name.append(node('span', null, 'gp-dot'));
    name.append(node('span', notice.title || '가정통신문'));
    text.append(name, node('span', (notice.kind === 'consent' ? '동의 요청' : '안내') + ' · ' + (link.student_name || '학생') + ' · ' + short(notice.published_at), 'sub'));
    const side = node('span', null, 'side');
    side.append(node('span', notice.reply ? '회신 완료' : '회신 필요', 'pill ' + (notice.reply ? 'ok' : 'fill-y')));
    if (notice.version > 1) side.append(node('span', notice.version + '차 수정', 'pill mute'));
    row.append(avatar(link), text, side);
    row.addEventListener('click', () => openNotice(link.id, notice.id));
    list.append(row);
  }
  pr.append(list, nextButton(3));
}

/* ---------- 상세 판: 대화 ---------- */
function linkHeading(link) {
  const heading = node('div', null, 'thread-heading');
  heading.append(node('h4', (link.student_name || '학생') + ' · ' + (link.class_name || '학급')),
    node('p', '담당 교사가 승인한 연결입니다. 연결이 해제되면 이 대화와 가정통신문은 즉시 보이지 않습니다.', 'thread-meta'));
  return heading;
}
function panelFrame(title, sub) {
  const frame = node('div', null, 'gp-panel-in');
  const top = node('div', null, 'gp-panel-head');
  const heading = node('h2', title);
  heading.id = 'gp-panel-title';
  heading.append(node('span', sub, 'sub'));
  const close = button('✕', 'gp-close');
  close.setAttribute('aria-label', '닫기');
  close.addEventListener('click', () => panel.close());
  top.append(heading, close);
  const body = node('div', null, 'gp-panel-body');
  frame.append(top, body);
  panel.replaceChildren(frame, portalStatus);   // 판이 열려 있는 동안 알림 글은 판 안에 보여야 가려지지 않는다
  return {frame, body};
}

function drawThread(link) {
  const {frame, body} = panelFrame((link.student_name || '학생') + ' 담당 교사', link.class_name || '학급');
  const card = node('article', null, 'thread-card');
  card.append(linkHeading(link));
  const thread = node('div', null, 'message-thread');
  if (!link.messages?.length) thread.append(node('p', '아직 주고받은 메시지가 없습니다.', 'empty-state'));
  for (const message of link.messages || []) {
    const fresh = message.sender_role === 'teacher' && !message.guardian_read_at;
    const row = node('div', null, 'message-row ' + (message.sender_role === 'teacher' ? 'from-teacher' : 'from-guardian') + (fresh ? ' unread' : ''));
    row.append(node('strong', message.sender_role === 'teacher' ? '담당 교사' : '보호자(나)'),
      node('p', message.body || '', 'message-body'),
      node('p', fmt(message.created_at), 'message-time'));
    for (const translation of Object.values(message.translations || {})) {
      const translated = node('div', null, 'message-translation');
      translated.append(node('strong', '번역(' + translation.language + ')'), node('p', translation.text || ''));
      row.append(translated);
    }
    thread.append(row);
  }
  card.append(thread);
  if (unreadOf(link).length) {
    const action = node('div', null, 'read-action');
    const read = button('이 대화를 읽음으로 표시', 'secondary');
    read.setAttribute('data-read-link', link.id);
    read.addEventListener('click', async () => {
      read.disabled = true;
      try {
        await request('inbox-read', {link_id: link.id});
        say('이 대화의 새 메시지만 읽음으로 표시했습니다.');
        await loadInbox();
      } catch (error) { say(error.message); }
      finally { read.disabled = false; }
    });
    action.append(read, node('span', '열어 보기만 해서는 읽음으로 바뀌지 않아요.'));
    card.append(action);
  }
  body.append(card);
  const foot = node('div', null, 'gp-panel-foot');
  const form = node('form', null, 'reply-form');
  const label = node('label', '메시지');
  const textarea = node('textarea', null, '');
  textarea.id = 'gp-reply-text';
  label.htmlFor = textarea.id;
  textarea.maxLength = 2000;
  textarea.rows = 1;
  textarea.placeholder = '담당 교사에게 보낼 내용을 2000자 이내로 적어 주세요.';
  const submit = node('button', '메시지 보내기', 'primary');
  submit.type = 'submit';
  const box = node('div', null, 'reply-box');
  box.append(textarea, submit);
  form.append(label, box);
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (!textarea.value.trim()) { say('보낼 메시지를 입력해 주세요.'); textarea.focus(); return; }
    submit.disabled = true;
    try {
      await request('message-reply', {link_id: link.id, body: textarea.value.trim()});
      textarea.value = '';
      say('메시지를 보냈습니다.');
      await loadInbox();
    } catch (error) { say(error.message); }
    finally { submit.disabled = false; }
  });
  foot.append(form);
  frame.append(foot);
  requestAnimationFrame(() => { body.scrollTop = body.scrollHeight; });
}

/* ---------- 상세 판: 가정통신문 ---------- */
function versionChanged(action) {
  say('가정통신문이 수정되었거나 발행 취소되었습니다. 새 내용을 확인한 뒤 다시 ' + action + ' 주세요.');
}

function drawNotice(link, notice) {
  const {body} = panelFrame(notice.title || '가정통신문', (link.student_name || '학생') + ' · ' + (link.class_name || '학급'));
  const box = node('section', null, 'notice-card');
  const kind = node('h4');
  kind.append(node('span', notice.kind === 'consent' ? '동의 요청' : '안내', 'pill ' + (notice.kind === 'consent' ? 'o' : 'b')),
    node('span', notice.version + '차' + (notice.version > 1 ? ' · 내용이 수정됐어요' : '')),
    node('span', short(notice.published_at)));
  box.append(kind, node('h5', notice.title || '가정통신문'), node('p', notice.content || '', 'notice-content'));
  const readRow = node('div', null, 'read-action');
  readRow.append(node('span', notice.read_at ? '읽음 ' + fmt(notice.read_at) : '아직 읽지 않음', 'thread-meta'));
  if (!notice.read_at) {
    const read = button('이 가정통신문 읽음 확인', 'secondary');
    read.setAttribute('data-read-notice', notice.id);
    read.addEventListener('click', async () => {
      read.disabled = true;
      try {
        await request('notice-read', {link_id: link.id, notice_id: notice.id,
          version: notice.version});
        say('이 가정통신문만 읽음으로 기록했습니다. 읽음은 동의와 별개입니다.');
        await loadInbox();
      } catch (error) {
        if (error.code === 'NOTICE_VERSION_CHANGED') { versionChanged('읽어'); await loadInbox(); }
        else say(error.message);
      }
      finally { read.disabled = false; }
    });
    readRow.prepend(read);
  }
  box.append(readRow);
  if (notice.reply) {
    box.append(node('p', '내 회신: ' + notice.reply.choice_label + (notice.reply.updated_at ? ' · ' + fmt(notice.reply.updated_at) : ''), 'notice-reply-state'));
    if (notice.reply.message) box.append(node('p', notice.reply.message, 'notice-reply-message'));
  }
  box.append(node('p', notice.kind === 'consent' ? '확인·동의·미동의 중 하나를 직접 선택해 주세요. 읽음만으로는 동의가 되지 않습니다.' : '확인을 선택하면 회신으로 기록됩니다. 읽음만으로는 회신이 되지 않습니다.', 'notice-hint'));

  const key = noticeKey(link, notice);
  const form = node('form', null, 'notice-reply-form');
  const set = node('fieldset');
  set.append(node('legend', notice.reply ? '회신 바꾸기' : '회신 고르기'));
  const choices = node('div', null, 'notice-choices');
  for (const choice of notice.choices || []) {
    const option = button(choice.label, '');
    option.dataset.choice = choice.value;
    option.setAttribute('aria-pressed', String(state.pick[key] === choice.value));
    option.addEventListener('click', () => { state.pick[key] = choice.value; drawSheet(); });
    choices.append(option);
  }
  set.append(choices);
  form.append(set);
  if (state.pick[key]) {
    const messageLabel = node('label', '회신에 덧붙일 내용 (선택)');
    const messageInput = node('textarea', null, '');
    messageInput.maxLength = 500;
    messageInput.rows = 2;
    messageInput.placeholder = '500자 이내로 의견을 남길 수 있습니다.';
    messageLabel.append(messageInput);
    const split = node('div', null, 'notice-split');
    const cancel = button('취소', 'secondary');
    cancel.addEventListener('click', () => { delete state.pick[key]; drawSheet(); });
    const send = node('button', '회신 보내기', 'primary');
    send.type = 'submit';
    split.append(cancel, send);
    form.append(messageLabel, split);
    form.addEventListener('submit', async event => {
      event.preventDefault();
      send.disabled = true;
      try {
        await request('notice-reply', {link_id: link.id, notice_id: notice.id,
          version: notice.version, choice: state.pick[key], message: messageInput.value.trim()});
        delete state.pick[key];
        say('회신을 저장했습니다. 앱 회신은 학교의 공식 동의나 법적 전자서명을 대체하지 않습니다.');
        await loadInbox();
      } catch (error) {
        if (error.code === 'NOTICE_VERSION_CHANGED') { delete state.pick[key]; versionChanged('회신해'); await loadInbox(); }
        else say(error.message);
      }
      finally { send.disabled = false; }
    });
  }
  box.append(form, node('p', notice.notice || inbox?.notice || '앱 회신은 학교의 공식 출처를 대체하지 않습니다.', 'notice-disclaimer'));
  body.append(box);
}

export function drawSheet() {
  if (!state.sheet) return;
  const link = (inbox?.links || []).find(item => item.id === state.sheet.link);
  const notice = state.sheet.notice && link?.notices?.find(item => item.id === state.sheet.notice);
  if (!link || (state.sheet.notice && !notice)) { panel.close(); return; }
  const scroll = panel.querySelector('.gp-panel-body')?.scrollTop;
  if (notice) drawNotice(link, notice); else drawThread(link);
  if (notice && scroll) panel.querySelector('.gp-panel-body').scrollTop = scroll;
}
export function openThread(linkId) {
  state.sheet = {link: linkId};
  drawSheet();
  if (!panel.open) panel.showModal();
}
export function openNotice(linkId, noticeId) {
  state.sheet = {link: linkId, notice: noticeId};
  drawSheet();
  if (!panel.open) panel.showModal();
}
panel.addEventListener('close', () => { state.sheet = null; portal.append(portalStatus); });
for (const dialog of [panel, kidSheet]) {
  dialog.addEventListener('click', event => { if (event.target === dialog) dialog.close(); });
}
