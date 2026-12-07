'use strict';
// X5b: 익명 투표·룰렛 (교사, 온라인 전용). 교사 앱 안에서 열리고 위쪽 학급 선택(classId)을 따른다.
// 학생 참여 페이지는 vote.html / cloud-vote.js 가 그대로 맡는다.
(() => {
  if (typeof teacherNavGroups !== 'function' || typeof openUtilityPanel !== 'function'
      || typeof mountUtilityShell !== 'function' || typeof watchClassChange !== 'function') return;

  const SPIN_MS = 3500;
  const SPIN_EASING = 'cubic-bezier(.17,.67,.21,1)';
  const REFRESH_MS = 10000;
  const SLICE_CLASSES = ['vote-slice-a', 'vote-slice-b', 'vote-slice-c', 'vote-slice-d', 'vote-slice-e'];

  // 바늘은 위쪽에 고정되어 있다. 칸 i는 위쪽(0도)에서 시계 방향으로 [i*S, (i+1)*S) 를 차지한다.
  // 판을 시계 방향으로 돌려 winner 칸의 가운데가 바늘 아래(0도)에 오게 하는 최종 회전 각을 돌려준다.
  function rouletteTargetAngle(optionIds, winnerId, turns = 5) {
    if (!Array.isArray(optionIds) || optionIds.length < 2) throw new RangeError('룰렛에는 칸이 2개 이상 필요합니다.');
    const index = optionIds.indexOf(winnerId);
    if (index < 0) throw new RangeError('결과 칸을 찾지 못했습니다.');
    const whole = Number.isFinite(turns) && turns >= 0 ? Math.floor(turns) : 0;
    const slice = 360 / optionIds.length;
    const center = (index + 0.5) * slice;
    return whole * 360 + ((360 - center) % 360);
  }

  // 움직임을 줄이는 설정이면 애니메이션 없이 바로 멈추고 결과를 알린다.
  function rouletteMotion(reduced) {
    return reduced
      ? {transition: 'none', announceDelayMs: 0}
      : {transition: `transform ${SPIN_MS / 1000}s ${SPIN_EASING}`, announceDelayMs: SPIN_MS};
  }

  function slicePath(index, count, radius) {
    const slice = (Math.PI * 2) / count;
    const a0 = index * slice - Math.PI / 2;
    const a1 = (index + 1) * slice - Math.PI / 2;
    const point = angle => `${(radius * Math.cos(angle)).toFixed(3)} ${(radius * Math.sin(angle)).toFixed(3)}`;
    return `M0 0 L${point(a0)} A${radius} ${radius} 0 ${count === 2 ? 1 : 0} 1 ${point(a1)} Z`;
  }

  window.ThinkGrowVoteUi = {rouletteTargetAngle, rouletteMotion};

  const style = document.createElement('style');
  style.textContent = `
    .vote-view{display:grid;gap:18px}
    .vote-view .vote-form{display:grid;gap:8px;max-width:560px}
    .vote-view .vote-meta{display:flex;flex-wrap:wrap;gap:10px;align-items:center}
    .vote-view .vote-code{font-family:monospace;font-size:28px;font-weight:700;letter-spacing:4px;color:var(--tg-text)}
    .vote-view .vote-share{display:flex;flex-wrap:wrap;gap:24px;align-items:center}
    .vote-view .vote-qr{display:inline-block;padding:12px;min-width:174px;min-height:174px;border:1px solid var(--tg-line);border-radius:var(--tg-radius-sm);background:white;color:black}
    .vote-view .vote-options{list-style:none;margin:8px 0;padding:0;display:grid;gap:8px}
    .vote-view .vote-option{display:grid;gap:4px}
    .vote-view .vote-option-head{display:flex;justify-content:space-between;gap:12px}
    .vote-view .vote-bar{height:10px;border-radius:var(--tg-radius-pill);background:color-mix(in srgb, var(--tg-text) 14%, transparent);overflow:hidden}
    .vote-view .vote-bar > span{display:block;height:100%;background:var(--tg-accent)}
    .vote-view .vote-actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}
    .vote-view .vote-roulette{display:grid;justify-items:center;gap:12px}
    .vote-view .vote-wheel-box{position:relative;width:min(100%,360px);aspect-ratio:1}
    .vote-view .vote-wheel-box svg{width:100%;height:100%;display:block;overflow:visible}
    .vote-view .vote-rotor{transform-origin:0 0}
    .vote-view .vote-pointer{fill:var(--tg-danger);stroke:var(--tg-surface);stroke-width:.02}
    .vote-view .vote-check{display:flex;gap:8px;align-items:center;font-weight:700}
    .vote-view .vote-slice{stroke:var(--tg-surface);stroke-width:.01}
    .vote-view .vote-slice-a{fill:var(--tg-accent)}
    .vote-view .vote-slice-b{fill:var(--tg-accent-soft)}
    .vote-view .vote-slice-c{fill:var(--tg-warning-soft)}
    .vote-view .vote-slice-d{fill:var(--tg-surface-2)}
    .vote-view .vote-slice-e{fill:var(--tg-danger-soft)}
    .vote-view .vote-slice-label{fill:var(--tg-text);font-weight:700;dominant-baseline:central}
    .vote-view .vote-slice-a + .vote-slice-label{fill:var(--tg-on-accent)}
    .vote-view .vote-roulette-result{margin:0;min-height:1.6em;font-size:var(--tg-text-xl);font-weight:800;text-align:center;color:var(--tg-text)}
    .vote-view .vote-hub{fill:var(--tg-surface);stroke:var(--tg-line-strong);stroke-width:.01}
  `;
  document.head?.append(style);

  async function callVote(path, payload) {
    const options = payload === undefined ? {cache: 'no-store'}
      : {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)};
    const response = await fetch(path, options);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const error = new Error(data.error || '요청을 처리하지 못했습니다.');
      error.status = response.status;
      throw error;
    }
    return data;
  }

  // 같은 메뉴 항목이 교실 서버에서도 보이므로, 온라인에서 이 모듈이 실렸을 때만 교사 앱 안의 화면으로 바꾼다.
  const baseTeacherNav = teacherNavGroups;
  teacherNavGroups = function voteTeacherNavGroups() {
    const groups = baseTeacherNav();
    if (!(isCloudMode() && window.ThinkGrowVoteUi)) return groups;
    const live = groups.find(group => group.id === 'live');
    const index = live ? live.items.findIndex(item => item.id === 'cloud-vote-link') : -1;
    if (index >= 0) {
      const old = live.items[index];
      live.items[index] = {utility: 'vote', id: old.id, label: old.label, description: old.description};
    }
    return groups;
  };

  const baseOpenPanel = openUtilityPanel;
  openUtilityPanel = async function openVoteUtilityPanel(kind, group, label) {
    if (kind !== 'vote' || role !== 'teacher') return baseOpenPanel(kind, group, label);
    try { await leaveCurrentView(); } catch (error) { showError(error); return; }
    const content = mountUtilityShell(group, label, {className: 'vote-view'});
    if (!content) return;
    const stopWatching = watchClassChange(content, () => openUtilityPanel(kind, group, label));
    const state = {disposed: false, timer: null};
    cleanup = () => { state.disposed = true; stopWatching(); if (state.timer) clearInterval(state.timer); state.timer = null; };
    try {
      await draw(content, state);
    } catch (error) {
      showError(error);
      empty(content, error.message || '익명 투표 화면을 불러오지 못했습니다.');
    }
    renderPrimaryNav();
  };

  async function draw(content, state) {
    if (!classId) {
      empty(content, '위쪽에서 학급을 골라 주세요.');
      return;
    }
    const forClass = classId;
    const ui = {poll: null, wheelKey: '', spinning: false, angle: 0};

    // 투표 만들기
    const create = section(content, '투표 만들기', '선택지는 한 줄에 하나씩, 2개에서 20개까지 적어 주세요.');
    const form = el('div', null, {className: 'vote-form'});
    const title = el('input', null, {type: 'text', name: 'title', maxLength: 100});
    const description = el('input', null, {type: 'text', name: 'description', maxLength: 300});
    const optionsText = el('textarea', null, {name: 'options', rows: 5});
    const multiple = el('input', null, {type: 'checkbox', name: 'multiple'});
    const multipleLabel = el('label', null, {className: 'vote-check'});
    multipleLabel.append(multiple, el('span', '여러 개 선택 허용'));
    form.append(labelled('투표 제목', title), labelled('설명', description), labelled('선택지', optionsText), multipleLabel,
      button('새 투표 열기', async () => {
        const options = optionsText.value.split('\n').map(line => line.trim()).filter(Boolean);
        // 칸 아래 안내로 알리고, 도우미가 없거나 칸이 화면에 없으면 기존처럼 오류로 알린다.
        const hint = (input, message) => {
          if (typeof appFieldError === 'function' && appFieldError(input, message)) return;
          throw new Error(message);
        };
        if (!title.value.trim()) { hint(title, '투표 제목을 적어 주세요.'); return; }
        if (options.length < 2 || options.length > 20) { hint(optionsText, '선택지는 2개에서 20개까지 적어 주세요.'); return; }
        await callVote('/api/vote/create', {class_id: forClass, title: title.value, description: description.value,
          options, allow_multiple: multiple.checked});
        notice('새 투표를 열었습니다.');
        // Teacher card menu: the new poll is drawn as its own card, titled with the poll's title.
        globalThis.TeacherSidebar?.choose(title.value.trim());
        await refresh();
      }));
    create.append(form);

    const pollBox = el('div', null, {className: 'vote-poll'});
    const wheelBox = el('div', null, {className: 'vote-wheel'});
    content.append(pollBox, wheelBox);

    async function control(action, extra = {}) {
      await callVote('/api/vote/' + action, {class_id: forClass, poll_id: ui.poll.id, ...extra});
      await refresh();
    }

    function drawPoll() {
      pollBox.replaceChildren();
      const poll = ui.poll;
      if (!poll) {
        pollBox.append(el('p', '이 학급에 아직 투표가 없습니다.', {className: 'muted'}));
        return;
      }
      const box = section(pollBox, poll.title, poll.description || '');
      const meta = el('div', null, {className: 'vote-meta'});
      meta.append(el('span', poll.status === 'open' ? '투표 중' : '종료', {className: 'chip'}),
        el('span', poll.show_results ? '결과 공개 중' : '결과 비공개', {className: 'chip'}),
        el('span', '참여한 학생 수 ' + (poll.total_voters ?? 0) + '명'));
      box.append(meta);

      const share = el('div', null, {className: 'vote-share'});
      const codeBox = el('div');
      codeBox.append(el('div', '참여 코드', {className: 'muted'}), el('div', poll.join_code || '------', {className: 'vote-code'}));
      const url = new URL('/vote.html', location.origin);
      url.hash = new URLSearchParams({class_id: forClass, code: poll.join_code || ''}).toString();
      const link = el('a', '학생 참여 링크', {href: url.href, target: '_blank', rel: 'noopener'});
      codeBox.append(link);
      const qr = el('div', null, {className: 'vote-qr', role: 'img', ariaLabel: '학생 참여 QR 코드'});
      share.append(codeBox, qr);
      box.append(share);
      if (typeof QRCode !== 'undefined') {
        try {
          const colors = getComputedStyle(qr);
          new QRCode(qr, {text: url.href, width: 150, height: 150, colorDark: colors.color, colorLight: colors.backgroundColor});
        } catch { qr.textContent = url.href; }
      } else qr.textContent = url.href;

      const list = el('ul', null, {className: 'vote-options'});
      const total = (poll.options || []).reduce((sum, option) => sum + (option.votes || 0), 0);
      for (const option of poll.options || []) {
        const row = el('li', null, {className: 'vote-option'});
        const head = el('div', null, {className: 'vote-option-head'});
        head.append(el('span', option.text), el('span', option.votes === null || option.votes === undefined ? '' : option.votes + '표'));
        const bar = el('div', null, {className: 'vote-bar'});
        const fill = el('span');
        fill.style.width = total ? Math.round(((option.votes || 0) / total) * 100) + '%' : '0%';
        bar.append(fill);
        row.append(head, bar);
        list.append(row);
      }
      box.append(list);
      box.append(el('div', null, {className: 'vote-actions'}));
      const actions = box.lastChild;
      actions.append(
        button('결과 공개 전환', () => control('toggle-results', {show_results: !poll.show_results}), true),
        button('투표 종료', () => control('close'), true),
        button('다시 열기', () => control('reopen'), true),
        button('참여 코드 바꾸기', () => control('refresh-code'), true));
    }

    function drawWheel() {
      const poll = ui.poll;
      const options = poll?.options || [];
      const key = poll ? poll.id + ':' + options.map(option => option.id).join(',') : '';
      if (key === ui.wheelKey) return;
      ui.wheelKey = key;
      ui.angle = 0;
      wheelBox.replaceChildren();
      if (!poll || options.length < 2) return;
      const box = section(wheelBox, '룰렛', '선택지 중 하나를 무작위로 뽑습니다. 결과는 서버가 정하고, 판은 그 칸에 멈춥니다.');
      const wrap = el('div', null, {className: 'vote-roulette'});
      const boxEl = el('div', null, {className: 'vote-wheel-box'});
      const ns = 'http://www.w3.org/2000/svg';
      const svg = document.createElementNS(ns, 'svg');
      svg.setAttribute('viewBox', '-1.1 -1.25 2.2 2.35');
      svg.setAttribute('role', 'img');
      svg.setAttribute('aria-label', '룰렛 판: ' + options.map(option => option.text).join(', '));
      const rotor = document.createElementNS(ns, 'g');
      rotor.setAttribute('class', 'vote-rotor');
      const count = options.length;
      const fontSize = Math.max(0.045, Math.min(0.11, 1.6 / count / 2.2));
      options.forEach((option, index) => {
        const path = document.createElementNS(ns, 'path');
        path.setAttribute('d', slicePath(index, count, 1));
        path.setAttribute('class', 'vote-slice ' + SLICE_CLASSES[index % SLICE_CLASSES.length]);
        const text = document.createElementNS(ns, 'text');
        const middle = ((index + 0.5) * 360) / count - 90;
        // 왼쪽 반원의 글자는 거꾸로 보이지 않게 180도 돌려 둔다.
        const flipped = Math.cos((middle * Math.PI) / 180) < 0;
        text.setAttribute('class', 'vote-slice-label');
        text.setAttribute('text-anchor', flipped ? 'start' : 'end');
        text.setAttribute('transform', flipped
          ? `rotate(${(middle + 180).toFixed(3)}) translate(-0.92 0)` : `rotate(${middle.toFixed(3)}) translate(0.92 0)`);
        text.setAttribute('font-size', String(fontSize));
        text.textContent = option.text.length > 6 ? option.text.slice(0, 6) + '…' : option.text;
        const tip = document.createElementNS(ns, 'title');
        tip.textContent = option.text;
        path.append(tip);
        rotor.append(path, text);
      });
      const hub = document.createElementNS(ns, 'circle');
      hub.setAttribute('r', '0.08');
      hub.setAttribute('class', 'vote-hub');
      rotor.append(hub);
      const pointer = document.createElementNS(ns, 'path');
      pointer.setAttribute('class', 'vote-pointer');
      pointer.setAttribute('d', 'M0 -0.9 L-0.07 -1.12 L0.07 -1.12 Z');
      svg.append(rotor, pointer);
      boxEl.append(svg);
      const result = el('p', '', {className: 'vote-roulette-result'});
      result.setAttribute('aria-live', 'polite');
      result.setAttribute('role', 'status');
      const spin = button('룰렛 돌리기', async () => {
        if (ui.spinning) return;
        ui.spinning = true;
        spin.disabled = true;
        result.textContent = '';
        try {
          // 결과는 서버가 정한다. 받은 뒤에 판을 돌린다.
          const answer = await callVote('/api/vote/roulette-spin', {class_id: forClass, poll_id: poll.id});
          if (state.disposed) return;
          const ids = options.map(option => option.id);
          const final = rouletteTargetAngle(ids, answer.winner.id, 5);
          const reduced = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
          const motion = rouletteMotion(reduced);
          const next = Math.floor(ui.angle / 360) * 360 + final;
          rotor.style.transition = motion.transition;
          rotor.style.transform = `rotate(${next}deg)`;
          ui.angle = next;
          const winnerText = options.find(option => option.id === answer.winner.id)?.text || answer.winner.text || '';
          if (motion.announceDelayMs) await new Promise(resolve => setTimeout(resolve, motion.announceDelayMs + 100));
          if (state.disposed) return;
          result.textContent = '결과: ' + winnerText;
        } finally {
          ui.spinning = false;
          spin.disabled = false;
        }
      });
      wrap.append(boxEl, result, spin);
      box.append(wrap);
    }

    async function refresh() {
      if (state.disposed || classId !== forClass) return;
      try {
        ui.poll = await callVote('/api/vote/poll?class_id=' + encodeURIComponent(forClass));
      } catch (error) {
        if (error.status === 404) ui.poll = null;
        else throw error;
      }
      if (state.disposed) return;
      drawPoll();
      drawWheel();
    }

    await refresh();
    let busy = false;
    state.timer = setInterval(async () => {
      if (state.disposed || document.hidden || busy || ui.spinning) return;
      busy = true;
      try { await refresh(); } catch (error) { notice(error.message, true); } finally { busy = false; }
    }, REFRESH_MS);
  }
})();
