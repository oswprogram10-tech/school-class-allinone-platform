'use strict';
/**
 * class-goal: Student Client Logic (v1.0.0)
 * 
 * Strict Answer Key Protection:
 * - This client script contains ZERO answer keys, ZERO correct options, and ZERO rubrics.
 * - All grading and evaluation occur exclusively within the trusted server boundary.
 * - Question payloads received from the host have all secret answer keys stripped.
 */
(() => {
  const $ = (id) => document.getElementById(id);
  const params = new URLSearchParams(location.search);
  const gameId = params.get('game_id') || 'class-goal';
  const classId = params.get('class_id') || '';
  const roomCode = params.get('room_code') || '';

  const note = (msg) => { $('notice').textContent = msg; };
  let currentState = null;
  let pendingRequestId = null;
  let answerCollector = null;

  async function api(path, body) {
    const opts = body === undefined
      ? { cache: 'no-store' }
      : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    const res = await fetch(path, opts);
    let data = {};
    try { data = await res.json(); } catch (_) {}
    if (!res.ok) {
      const err = new Error(data.error || '요청 처리에 실패했습니다.');
      err.status = res.status;
      err.code = data.code;
      throw err;
    }
    return data;
  }

  function el(tag, text) {
    const elem = document.createElement(tag);
    if (text !== undefined) elem.textContent = text;
    return elem;
  }

  function wrapControl(label, input) {
    const wrapper = el('label', label + ' ');
    wrapper.className = 'control-wrapper';
    wrapper.appendChild(input);
    return wrapper;
  }

  function buildAnswerControls(question) {
    const container = $('answer-controls');
    container.replaceChildren();
    const qtype = question.question_type;
    const config = question.question_config || {};

    if (qtype === 'true_false') {
      const select = el('select');
      select.append(new Option('선택해 주세요', ''), new Option('참', 'true'), new Option('거짓', 'false'));
      container.appendChild(wrapControl('참/거짓', select));
      return () => ({
        selected: select.value === 'true' ? true : (select.value === 'false' ? false : null)
      });
    }

    if (qtype === 'multiple_choice') {
      const select = el('select');
      select.append(new Option('보기를 선택하세요', ''));
      for (const opt of (config.options || [])) {
        select.append(new Option(opt.text, String(opt.id)));
      }
      container.appendChild(wrapControl('답안 선택', select));
      return () => ({ selected_option_id: select.value });
    }

    if (qtype === 'matching') {
      const rows = [];
      for (const left of (config.left_items || [])) {
        const select = el('select');
        select.append(new Option('짝 선택', ''));
        for (const right of (config.right_items || [])) {
          select.append(new Option(right.text, String(right.id)));
        }
        container.appendChild(wrapControl(left.text, select));
        rows.push({ left_id: String(left.id), select });
      }
      return () => ({
        pairs: rows.filter(r => r.select.value).map(r => ({ left_id: r.left_id, right_id: r.select.value }))
      });
    }

    if (qtype === 'ordering') {
      const list = el('ol');
      const items = [...(config.items || [])];
      function draw() {
        list.replaceChildren();
        items.forEach((item, idx) => {
          const li = el('li', item.text + ' ');
          const up = el('button', '▲');
          up.type = 'button';
          up.disabled = idx === 0;
          up.onclick = () => { [items[idx], items[idx - 1]] = [items[idx - 1], items[idx]]; draw(); };
          const down = el('button', '▼');
          down.type = 'button';
          down.disabled = idx === items.length - 1;
          down.onclick = () => { [items[idx], items[idx + 1]] = [items[idx + 1], items[idx]]; draw(); };
          li.append(up, down);
          list.appendChild(li);
        });
      }
      draw();
      container.appendChild(list);
      return () => ({ ordered_ids: items.map(item => String(item.id)) });
    }

    if (qtype === 'short_answer') {
      const input = el('input');
      input.type = 'text';
      input.maxLength = 2000;
      input.placeholder = '답안을 입력하세요';
      container.appendChild(wrapControl('단답 입력', input));
      return () => ({ text: input.value.trim() });
    }

    if (qtype === 'fill_in_blank') {
      const blanks = [];
      for (const b of (config.blanks || [])) {
        const input = el('input');
        input.type = 'text';
        input.maxLength = 500;
        container.appendChild(wrapControl('빈칸 [' + (b.label || b.id) + ']', input));
        blanks.push({ id: String(b.id), input });
      }
      return () => ({
        blanks: Object.fromEntries(blanks.map(b => [b.id, b.input.value.trim()]))
      });
    }

    throw new Error('지원하지 않는 문항 유형입니다: ' + qtype);
  }

  function updateGoalDisplay() {
    const progress = currentState.class_progress || 0;
    const target = currentState.goal_target || 1;
    $('goal-fraction').textContent = `${progress} / ${target}`;
    const pct = Math.min(100, Math.round((progress / target) * 100));
    $('goal-bar-fill').style.width = pct + '%';
  }

  function render() {
    updateGoalDisplay();
    const q = currentState.question;
    if (!q || currentState.completed) {
      $('game-card').hidden = true;
      $('finish-card').hidden = false;
      $('finish-message').textContent = currentState.message || '학급 공동 목표를 달성했거나 참여 가능한 문항이 종료되었습니다.';
      return;
    }
    $('finish-card').hidden = true;
    $('game-card').hidden = false;
    $('question-title').textContent = q.title || `문항 ${currentState.question_index}`;
    $('question-body').textContent = q.body || '';
    $('progress-text').textContent =
      `내 해결 문항: ${currentState.student_solved}/${currentState.question_count} · 시도: ${currentState.attempts_used}/${currentState.attempt_limit}`;
    if (q.hint) {
      const hint = el('span', ` (힌트: ${q.hint})`);
      hint.className = 'hint-text';
      $('progress-text').appendChild(hint);
    }
    answerCollector = buildAnswerControls(q);
  }

  async function refresh() {
    currentState = await api(`/api/games/content-run?game_id=${encodeURIComponent(gameId)}&class_id=${encodeURIComponent(classId)}`);
    render();
  }

  async function submit() {
    const btn = $('submit-btn');
    if (btn.disabled || !answerCollector) return;
    btn.disabled = true;
    try {
      if (!pendingRequestId) {
        pendingRequestId = (typeof crypto !== 'undefined' && crypto.randomUUID)
          ? crypto.randomUUID()
          : `req_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
      }
      const answerPayload = answerCollector();
      const res = await api('/api/games/content-answer', {
        class_id: classId,
        game_id: gameId,
        problem_id: currentState.question.id,
        request_id: pendingRequestId,
        answer: answerPayload
      });
      pendingRequestId = null;
      note(res.message || (res.is_correct ? '정답입니다! 목표에 기여했습니다.' : '다시 확인해 보세요.'));
      await refresh();
    } catch (err) {
      if (err.status && err.status < 500) {
        pendingRequestId = null;
      }
      note(err.message);
    } finally {
      btn.disabled = false;
    }
  }

  async function init() {
    if (!gameId || !classId) {
      note('올바른 세션 정보가 없습니다. 교사에게 새 참여 코드를 요청하세요.');
      return;
    }
    if (roomCode) {
      await api('/api/games/content-join', { game_id: gameId, class_id: classId, room_code: roomCode });
    }
    await refresh();
    $('submit-btn').addEventListener('click', submit);
  }

  init().catch(err => note(err.message));
})();
