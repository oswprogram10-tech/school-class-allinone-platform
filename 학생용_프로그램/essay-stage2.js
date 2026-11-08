'use strict';
// 생각쑥쑥 3.0 Stage 2: Accessibility, scaffolds, revision, reflection, observations, templates, AI promise.

const ViewSettingsKey = 'think_grow_accessibility';

function loadViewSettings() {
  try {
    return JSON.parse(localStorage.getItem(ViewSettingsKey)) || {
      fontSize: 'normal',
      lineHeight: 'normal',
      highContrast: false,
      gradePreset: 'none'
    };
  } catch {
    return { fontSize: 'normal', lineHeight: 'normal', highContrast: false, gradePreset: 'none' };
  }
}

function saveViewSettings(settings) {
  try {
    localStorage.setItem(ViewSettingsKey, JSON.stringify(settings));
  } catch {}
  applyViewSettings(settings);
}

function applyViewSettings(settings) {
  const b = document.body;
  if (!b) return;
  b.classList.toggle('font-large', settings.fontSize === 'large');
  b.classList.toggle('font-xlarge', settings.fontSize === 'xlarge');
  b.classList.toggle('line-spacious', settings.lineHeight === 'spacious');
  b.classList.toggle('theme-high-contrast', !!settings.highContrast);
}

function renderViewSettingsPanel(parent) {
  const box = el('section', null, { className: 'card settings-panel' });
  box.append(el('h2', '화면 맞춤 및 접근성 설정'));
  box.append(el('p', '글자 크기, 줄 간격, 고대비 모드를 나에게 맞게 조절할 수 있습니다. 개인 설정은 이 기기에 보존됩니다.'));

  const current = loadViewSettings();
  const form = el('div', null, { className: 'grid' });

  // 1. Grade preset
  const presetField = field(form, '학년군 빠른 설정', 'gradePreset', current.gradePreset, 'select');
  option(presetField, 'none', '직접 설정');
  option(presetField, 'grade_1_2', '1~2학년 추천 (큰 글자 · 넓은 줄)');
  option(presetField, 'grade_3_4', '3~4학년 추천 (보통 글자 · 넓은 줄)');
  option(presetField, 'grade_5_6', '5~6학년 추천 (보통 글자 · 보통 줄)');
  presetField.value = current.gradePreset;

  // 2. Font Size
  const fontField = field(form, '글자 크기', 'fontSize', current.fontSize, 'select');
  option(fontField, 'normal', '보통 (100%)');
  option(fontField, 'large', '크게 (120%)');
  option(fontField, 'xlarge', '아주 크게 (140%)');
  fontField.value = current.fontSize;

  // 3. Line Height
  const lineField = field(form, '줄 간격', 'lineHeight', current.lineHeight, 'select');
  option(lineField, 'normal', '보통 (1.65)');
  option(lineField, 'spacious', '넓게 (1.95)');
  lineField.value = current.lineHeight;

  // 4. High Contrast
  const contrastField = field(form, '흑백 고대비 모드 (명확한 테두리)', 'highContrast', '', 'checkbox');
  contrastField.checked = !!current.highContrast;

  // 5. 교사 대시보드 들판 배경 (teacher-meadow.js가 있는 교사 화면에서만). 이 기기에 저장, 곧바로 반영
  const meadow = typeof TeacherMeadow !== 'undefined' ? TeacherMeadow : null;
  let meadowField = null;
  if (meadow) {
    meadowField = field(form, '대시보드 배경 움직임', 'meadowMotion', meadow.preference(), 'select');
    option(meadowField, 'on', '움직이기 (날씨·바람 반영)');
    option(meadowField, 'still', '멈춰 두기');
    option(meadowField, 'off', '끄기 (배경 없이)');
    meadowField.value = meadow.preference();
    meadowField.onchange = () => meadow.setPreference(meadowField.value);
  }

  box.append(form);

  presetField.onchange = () => {
    if (presetField.value === 'grade_1_2') {
      fontField.value = 'large';
      lineField.value = 'spacious';
    } else if (presetField.value === 'grade_3_4') {
      fontField.value = 'normal';
      lineField.value = 'spacious';
    } else if (presetField.value === 'grade_5_6') {
      fontField.value = 'normal';
      lineField.value = 'normal';
    }
    apply();
  };

  function apply() {
    const updated = {
      fontSize: fontField.value,
      lineHeight: lineField.value,
      highContrast: contrastField.checked,
      gradePreset: presetField.value
    };
    saveViewSettings(updated);
  }

  fontField.onchange = apply;
  lineField.onchange = apply;
  contrastField.onchange = apply;

  const btnWrap = el('div', null, { className: 'actions', style: 'margin-top:14px' });
  btnWrap.append(button('설정 초기화', () => {
    const def = { fontSize: 'normal', lineHeight: 'normal', highContrast: false, gradePreset: 'none' };
    presetField.value = def.gradePreset;
    fontField.value = def.fontSize;
    lineField.value = def.lineHeight;
    contrastField.checked = false;
    saveViewSettings(def);
    if (meadowField) { meadowField.value = 'on'; meadow.setPreference('on'); }
    notice('화면 설정을 기본값으로 초기화했습니다.');
  }, true));

  box.append(btnWrap);
  parent.prepend(box);
}

// Auto-apply on script load
try {
  applyViewSettings(loadViewSettings());
} catch {}

// -----------------------------------------------------------------------------
// W15 Writing Scaffold Component
// -----------------------------------------------------------------------------
function renderWritingScaffold(parent, problem, assignmentId) {
  const scaffold = problem.learning?.scaffold;
  if (!scaffold) return;
  const keywords = Array.isArray(scaffold.keywords) ? scaffold.keywords.filter(Boolean) : [];
  const graphic = typeof scaffold.graphic_organizer === 'string' ? scaffold.graphic_organizer.trim() : '';
  const starters = Array.isArray(scaffold.sentence_starters) ? scaffold.sentence_starters.filter(Boolean) : [];
  if (keywords.length === 0 && !graphic && starters.length === 0) return;

  const details = el('details', null, { className: 'scaffold-box' });
  const summary = el('summary', '💡 글쓰기 도움 받기 (비계 단계)');
  details.append(summary);

  const inner = el('div', null, { style: 'margin-top: 12px;' });

  // Step 1: Vocabulary Bank
  if (keywords.length > 0) {
    const step1 = el('div', null, { className: 'scaffold-step' });
    step1.append(el('h4', '1단계: 핵심 낱말 상자'));
    const chips = el('div', null, { style: 'display: flex; gap: 8px; flex-wrap: wrap;' });
    keywords.forEach(w => chips.append(el('span', w, { className: 'chip' })));
    step1.append(chips);
    inner.append(step1);
  }

  // Step 2: Graphic Organizer
  if (graphic) {
    const step2 = el('div', null, { className: 'scaffold-step' });
    step2.append(el('h4', '2단계: 생각 정리 틀'));
    step2.append(el('pre', graphic));
    inner.append(step2);
  }

  // Step 3: Sentence Starters
  if (starters.length > 0) {
    const step3 = el('div', null, { className: 'scaffold-step' });
    step3.append(el('h4', '3단계: 문장 시작 도우미'));
    const ul = el('ul');
    starters.forEach(s => ul.append(el('li', s)));
    step3.append(ul);
    inner.append(step3);
  }

  details.ontoggle = () => {
    if (details.open && assignmentId) {
      api('scaffold-view', { assignment_id: assignmentId, scaffold_step: 'view_all' }).catch(() => {});
    }
  };

  details.append(inner);
  parent.append(details);
}

// -----------------------------------------------------------------------------
// W18 Student Self-Reflection Component
// -----------------------------------------------------------------------------
function renderSelfReflection(parent, assignmentId, existing) {
  const box = el('section', null, { className: 'card reflection-box' });
  box.append(el('h3', '🌱 배움 성찰 — 스스로 돌아보기'));
  box.append(el('p', '오늘 활동을 통해 배운 내용을 스스로 점검해 보세요. 점수가 아니며 선생님만 확인합니다.'));

  let selected = existing?.understanding || null;

  const optionsWrap = el('div', null, { className: 'traffic-light-options' });
  const choices = [
    { value: 'confident', label: '○ 스스로 설명 가능' },
    { value: 'confused', label: '△ 조금 헷갈림' },
    { value: 'need_help', label: '□ 도움 요청' }
  ];

  const btns = [];
  choices.forEach(c => {
    const isSelected = c.value === selected;
    const btn = el('button', c.label, {
      type: 'button',
      className: 'traffic-light-btn' + (isSelected ? ' active' : ''),
      'aria-pressed': isSelected ? 'true' : 'false'
    });
    btn.onclick = () => {
      selected = c.value;
      btns.forEach(b => {
        b.classList.remove('active');
        b.setAttribute('aria-pressed', 'false');
      });
      btn.classList.add('active');
      btn.setAttribute('aria-pressed', 'true');
    };
    btns.push(btn);
    optionsWrap.append(btn);
  });
  box.append(optionsWrap);

  const noteInput = field(box, '배움 한 줄 소감 (궁금한 점이나 느낀 점)', 'reflectionNote', existing?.note || '', 'text');
  const saveBtn = button('성찰 기록 저장', async () => {
    if (!selected) {
      appAlert('이해도(○ / △ / □) 중 하나를 선택해 주세요.');
      return;
    }
    await api('self-reflection', {
      assignment_id: assignmentId,
      understanding: selected,
      note: noteInput.value
    });
    notice('배움 성찰을 저장했습니다. 선생님이 수업에 참고할게요.');
  });
  box.append(saveBtn);
  parent.append(box);
}

// -----------------------------------------------------------------------------
// Stage 2 Teacher Grading Tools: Proxy Input & Revision Guidance
// -----------------------------------------------------------------------------
function renderStage2TeacherTools(parent, assignmentId, studentId, studentName) {
  const wrap = el('div', null, { className: 'card stage2-teacher-tools' });
  wrap.append(el('h3', '맞춤 지도 도구 (대리 입력 · 고쳐 쓰기)'));

  // 1. Revision Guidance Form
  const revDetails = el('details');
  revDetails.append(el('summary', '🔄 고쳐 쓰기(재제출) 지도 작성'));
  const revForm = el('div', null, { style: 'padding: 10px 0;' });
  const p1 = field(revForm, '고칠 점 1 (핵심 조언)', 'revP1', '관찰한 사실과 까닭을 구별하여 써 보세요.');
  const p2 = field(revForm, '고칠 점 2 (선택)', 'revP2', '');
  const nextAct = field(revForm, '다음 행동', 'revNext', '선생님 도움말을 참고하여 문장을 다듬어 다시 제출해 보세요.');
  revForm.append(button('고쳐 쓰기 지도 저장 및 학생 재제출 허용', async () => {
    const points = [p1.value.trim()];
    if (p2.value.trim()) points.push(p2.value.trim());
    await api('revision-guidance', {
      assignment_id: assignmentId,
      student_id: studentId,
      revision_points: points,
      next_action: nextAct.value.trim()
    });
    notice(studentName + ' 학생에게 고쳐 쓰기 지도를 저장하고 재제출을 허용했습니다.');
  }, true));
  revDetails.append(revForm);
  wrap.append(revDetails);

  // 2. Proxy Input Form (W11)
  const proxyDetails = el('details');
  proxyDetails.append(el('summary', '📝 교사 대리 입력 (지필·구술 답안 전사)'));
  const proxyForm = el('div', null, { style: 'padding: 10px 0;' });
  const modeField = field(proxyForm, '입력 방식', 'proxyMode', 'proxy_paper', 'select');
  option(modeField, 'proxy_paper', '지필 답안 전사 (종이 활동지 대리 입력)');
  option(modeField, 'proxy_oral', '구술 답안 전사 (학생 구술 녹취 대리 입력)');
  const proxyBody = field(proxyForm, '답안 내용', 'proxyBody', '', 'textarea');
  const submitCheck = field(proxyForm, '최종 제출 처리 (체크 해제 시 임시저장)', 'proxySubmit', '', 'checkbox');
  submitCheck.checked = true;
  proxyForm.append(button('대리 입력 저장', async () => {
    if (!proxyBody.value.trim()) throw new Error('답안 내용을 입력해 주세요.');
    await api('proxy-answer', {
      assignment_id: assignmentId,
      student_id: studentId,
      body: proxyBody.value.trim(),
      input_mode: modeField.value,
      submit: submitCheck.checked
    });
    notice(studentName + ' 학생의 ' + (modeField.value === 'proxy_paper' ? '지필' : '구술') + ' 답안을 대리 입력했습니다.');
  }, true));
  proxyDetails.append(proxyForm);
  wrap.append(proxyDetails);

  parent.append(wrap);
}

// -----------------------------------------------------------------------------
// A04 Multi-Activity Lesson Flow editor (reuses existing problems, inquiry
// activities and game reflection tasks; never edits the source records).
// -----------------------------------------------------------------------------
async function lessonFlowEditor(parent, template) {
  const detail = await api('lesson-template-detail?id=' + encodeURIComponent(template.id));
  const materials = await api('lesson-template-materials?id=' + encodeURIComponent(template.id));
  const problems = Array.isArray(materials.problems) ? materials.problems : [];
  const activityList = Array.isArray(materials.activities) ? materials.activities : [];
  const classes = await api('classes');
  const flow = detail.flow && Array.isArray(detail.flow.steps)
    ? JSON.parse(JSON.stringify(detail.flow)) : {version: 1, steps: []};
  const activityTitles = {};
  activityList.forEach(activity => { activityTitles[activity.id] = activity.title; });
  const kindLabels = {assignment: '과제', inquiry: '탐구 활동', game: '게임 성찰'};
  const problemTitle = id => (problems.find(p => p.id === id) || {}).title || id;
  const materialLabel = item => (item.owner_material ? ' · 소유자 공유' : ' · 내 자료');
  const stepTitle = step => {
    if (step.kind === 'assignment') return problemTitle(step.problem_id);
    if (step.kind === 'inquiry') return activityTitles[step.activity_id] || step.activity_id;
    return step.game_id + (step.reflection_problem_id ? ' · ' + problemTitle(step.reflection_problem_id) : ' · 새 성찰 문제');
  };

  const panel = card(parent, '수업 흐름 저장·재실행 (A04) — ' + template.title);
  panel.append(el('p', '도입 질문 → 탐구 → 게임 성찰처럼 이미 만든 자료를 순서대로 묶어 저장하고, 다른 학급에서 같은 순서로 다시 배정합니다. 원본 문제·탐구 활동·게임은 바뀌지 않습니다.', { className: 'muted' }));
  panel.append(el('p', materials.notice || '내 자료와 이 수업자료 소유자가 공유한 자료만 표시합니다.', { className: 'muted' }));

  const stepsBox = card(panel, '저장된 단계');
  let dirty = false;
  const renderSteps = () => {
    stepsBox.replaceChildren();
    if (!flow.steps.length) {
      stepsBox.append(el('p', '아직 저장된 단계가 없습니다.', { className: 'muted' }));
      return;
    }
    flow.steps.forEach((step, index) => {
      const row = card(stepsBox, (index + 1) + '. ' + kindLabels[step.kind] + (step.label ? ' · ' + step.label : ''));
      row.append(el('p', '자료: ' + stepTitle(step)));
      row.append(button('이 단계 삭제', () => {
        flow.steps.splice(index, 1);
        dirty = true;
        renderSteps();
      }, true));
    });
  };

  const builder = card(panel, '단계 추가');
  const kind = field(builder, '활동 종류', 'flowKind', 'assignment', 'select');
  option(kind, 'assignment', '과제 (문제 배포)');
  option(kind, 'inquiry', '탐구 활동 (대상 학급에 새로 복제)');
  option(kind, 'game', '게임 성찰 과제');
  const label = field(builder, '단계 이름 (선택)', 'flowLabel', '');
  const refBox = el('div');
  builder.append(refBox);
  let readRef = () => null;

  async function drawRef() {
    refBox.replaceChildren();
    readRef = () => null;
    if (kind.value === 'assignment') {
      const select = field(refBox, '배포할 문제', 'flowProblem', '', 'select');
      if (!problems.length) option(select, '', '사용할 수 있는 문제가 없습니다');
      problems.forEach(problem => option(select, problem.id, problem.title + materialLabel(problem)));
      readRef = () => select.value ? { problem_id: select.value } : null;
    } else if (kind.value === 'game') {
      const game = field(refBox, '게임 ID', 'flowGameId', '');
      const reflection = field(refBox, '성찰 문제 (선택, 비우면 새 성찰 문제 생성)', 'flowReflection', '', 'select');
      option(reflection, '', '새 성찰 문제 만들기');
      problems.forEach(problem => option(reflection, problem.id, problem.title + materialLabel(problem)));
      readRef = () => game.value.trim()
        ? { game_id: game.value.trim(), reflection_problem_id: reflection.value || undefined }
        : null;
    } else {
      const select = field(refBox, '탐구 활동', 'flowInquiry', '', 'select');
      if (!activityList.length) option(select, '', '사용할 수 있는 탐구 활동이 없습니다');
      else option(select, '', '활동 선택');
      activityList.forEach(activity => option(select, activity.id,
        activity.title + (activity.class_id ? ' · ' + activity.class_id : '') + materialLabel(activity)));
      readRef = () => select.value ? { activity_id: select.value } : null;
    }
  }
  kind.addEventListener('change', drawRef);
  await drawRef();

  builder.append(button('이 단계 추가', () => {
    const ref = readRef();
    if (!ref) throw new Error('추가할 자료를 선택해 주세요.');
    const step = Object.assign({ kind: kind.value }, ref);
    if (label.value.trim()) step.label = label.value.trim();
    flow.steps.push(step);
    dirty = true;
    renderSteps();
  }, true));

  panel.append(button('수업 흐름 저장', async () => {
    const saved = await api('lesson-flow-save', { id: template.id, flow });
    flow.steps = saved.flow.steps;
    dirty = false;
    renderSteps();
    notice('수업 흐름을 저장했습니다. 다른 학급에서 다시 실행할 수 있습니다.');
  }, true));

  const runBox = card(panel, '다른 학급에 재실행');
  const target = field(runBox, '대상 학급', 'flowTargetClass', '', 'select');
  if (!classes.length) option(target, '', '먼저 학급을 만들어 주세요');
  classes.forEach(room => option(target, room.id, room.name));
  const startsAt = field(runBox, '시작 시간 (선택)', 'flowStartsAt', '', 'datetime-local');
  const dueAt = field(runBox, '마감 시간 (선택)', 'flowDueAt', '', 'datetime-local');
  const draft = field(runBox, '초안으로 만들기 (검토 전 권장)', 'flowDraft', '', 'checkbox');
  draft.checked = true;
  const resultBox = el('div');
  runBox.append(resultBox);
  let pendingRunKey = null;
  const statusLabels = { completed: '모든 단계 완료', partial: '일부 단계 실패', failed: '실행 실패', running: '실행 중', interrupted: '중단됨' };

  function renderRunResult(result) {
    resultBox.replaceChildren();
    const summary = card(resultBox, result.replayed ? '이미 처리한 실행입니다' : '재실행 결과');
    summary.append(el('p', '상태: ' + (statusLabels[result.status] || result.status)));
    (result.steps || []).forEach((step, index) => {
      const row = card(summary, (index + 1) + '. ' + (kindLabels[step.kind] || step.kind) + (step.label ? ' · ' + step.label : ''));
      row.append(el('p', step.status === 'created' ? '완료'
        : step.status === 'blocked' ? '차단됨: ' + (step.error || '실행 계약을 확인할 수 없습니다.')
          : '실패: ' + (step.error || '알 수 없는 오류')));
      if (step.step_key) row.append(el('p', '단계 키: ' + step.step_key, { className: 'muted' }));
      if (step.assignment_id) row.append(el('p', '과제 ID: ' + step.assignment_id, { className: 'muted' }));
      if (step.activity_id) row.append(el('p', '탐구 활동 ID: ' + step.activity_id + (step.entry_code ? ' · 입장 코드 ' + step.entry_code : ''), { className: 'muted' }));
      if (step.room_code) row.append(el('p', '게임 방 코드: ' + step.room_code, { className: 'muted' }));
    });
    if (result.status !== 'completed') {
      summary.append(el('p', '완료된 단계는 다시 만들지 않고, 실패·중단된 단계만 다시 실행할 수 있습니다.'));
      summary.append(button('실패한 단계만 다시 실행', async () => {
        const resumed = await api('lesson-flow-resume', { run_id: result.run_id });
        renderRunResult(resumed);
        notice(resumed.status === 'completed' ? '남은 단계를 모두 완료했습니다.' : '일부 단계가 아직 실패했습니다. 결과를 확인해 주세요.');
      }, true));
    }
  }

  runBox.append(button('이 수업 흐름 재실행', async () => {
    if (!flow.steps.length) throw new Error('먼저 수업 흐름을 저장해 주세요.');
    if (dirty) throw new Error('변경한 단계를 먼저 저장한 뒤 재실행해 주세요.');
    if (!target.value) throw new Error('대상 학급을 선택해 주세요.');
    if (!pendingRunKey) {
      pendingRunKey = (typeof crypto !== 'undefined' && crypto.randomUUID)
        ? crypto.randomUUID() : 'flow-' + Date.now() + '-' + Math.random().toString(36).slice(2);
    }
    const runKey = pendingRunKey;
    const result = await api('lesson-flow-run', {
      id: template.id,
      class_id: target.value,
      run_key: runKey,
      draft: draft.checked,
      starts_at: startsAt.value || null,
      due_at: dueAt.value || null
    });
    pendingRunKey = null;
    renderRunResult(result);
    notice(result.status === 'completed' ? '수업 흐름을 재실행했습니다.' : '일부 단계가 실패했습니다. 결과를 확인해 주세요.');
  }, true));

  renderSteps();
  panel.scrollIntoView({ behavior: 'smooth' });
}

// -----------------------------------------------------------------------------
// A17 Co-teacher lesson-material workspace (edit + share + revision history)
// -----------------------------------------------------------------------------
async function lessonTemplateEditPanel(parent, template) {
  const panel = card(parent, '수업자료 편집 (A17) — ' + template.title);
  panel.append(el('p', '제목과 개요를 수정합니다. 저장할 때 확인한 버전과 서버의 최신 버전이 다르면 저장을 멈추고 최신 내용을 다시 불러오도록 안내합니다.', { className: 'muted' }));
  const body = el('div');
  panel.append(body);
  const close = button('편집 닫기', () => panel.remove(), true);

  const draw = detail => {
    body.replaceChildren();
    const title = field(body, '수업자료 제목', 'tplTitle', detail.title || '');
    const overview = field(body, '수업 개요', 'tplOverview', detail.overview || '', 'textarea');
    body.append(el('p', '현재 버전 ' + (detail.revision || 1)
      + (detail.role === 'editor' ? ' · 공동 편집자로 저장합니다. 소유 교사와 같은 버전 기록에 남습니다.' : ' · 내가 만든 자료입니다.'),
      { className: 'muted' }));
    let expected = Number(detail.revision || 1);
    body.append(button('변경 내용 저장', async () => {
      try {
        await api('lesson-template-save', {
          id: template.id,
          expected_revision: expected,
          title: title.value.trim(),
          overview: overview.value
        });
        notice('수업자료를 저장했습니다. 이전 내용은 버전 기록에 보존됩니다.');
        await render('templates');
      } catch (error) {
        if (error.status === 409) {
          notice('다른 교사가 먼저 저장했습니다. 최신 내용을 다시 불러온 뒤 다시 편집해 주세요.', true);
          await reload();
          return;
        }
        throw error;
      }
    }, true), close);
  };

  const reload = async () => {
    body.replaceChildren(el('p', '최신 내용을 불러오는 중입니다.', { className: 'muted' }));
    try {
      draw(await api('lesson-template-detail?id=' + encodeURIComponent(template.id)));
    } catch (error) {
      body.replaceChildren(el('p', '수업자료를 불러오지 못했습니다: ' + (error.message || '다시 시도해 주세요.'), { className: 'dashboard-warning' }));
    }
  };

  await reload();
  panel.scrollIntoView({ behavior: 'smooth' });
}

async function lessonTemplateCollabPanel(parent, template) {
  const panel = card(parent, '공동 편집자·버전 기록 (A17) — ' + template.title);
  panel.append(el('p', '공유 권한은 소유 교사만 바꿀 수 있습니다. 공동 편집자는 같은 자료를 편집할 수 있고, 모든 저장은 이전 내용을 버전으로 남깁니다. 학생에게 공개되는 피드백이나 메시지 기능은 없습니다.', { className: 'muted' }));
  const body = el('div');
  panel.append(body, button('닫기', () => panel.remove(), true));

  const reload = async () => {
    body.replaceChildren(el('p', '권한과 버전 기록을 불러오는 중입니다.', { className: 'muted' }));
    try {
      const detail = await api('lesson-template-detail?id=' + encodeURIComponent(template.id));
      body.replaceChildren();
      const editors = Array.isArray(detail.editors) ? detail.editors : [];
      const editorBox = card(body, '공동 편집자');
      if (editors.length) {
        const list = el('ul');
        editors.forEach(editor => list.append(el('li', editor.name + ' · ' + stamp(editor.created_at))));
        editorBox.append(list);
      } else {
        editorBox.append(el('p', '아직 공동 편집자가 없습니다.', { className: 'muted' }));
      }
      if (detail.role === 'owner') {
        const login = field(editorBox, '추가할 교사 로그인 ID (여러 명은 쉼표로 구분)', 'tplEditorLogins', '');
        editorBox.append(el('p', '지정한 목록이 현재 공동 편집자 전체가 됩니다. 빈 칸으로 저장하면 공유가 해제됩니다.', { className: 'muted' }));
        editorBox.append(button('공동 편집자 저장', async () => {
          const logins = login.value.split(',').map(value => value.trim()).filter(Boolean);
          await api('lesson-template-share', { id: template.id, teacher_logins: logins });
          notice(logins.length ? '공동 편집자를 저장했습니다.' : '공동 편집자 공유를 해제했습니다.');
          await reload();
        }, true));
      } else {
        editorBox.append(el('p', '공동 편집자는 공유 권한을 바꿀 수 없습니다. 소유 교사에게 요청해 주세요.', { className: 'muted' }));
      }

      const historyBox = card(body, '버전 기록·복원');
      const history = await api('lesson-template-revisions?id=' + encodeURIComponent(template.id));
      const table = el('table'), thead = el('thead'), head = el('tr');
      ['버전', '편집자', '저장 시각', '상태', ''].forEach(label => head.append(el('th', label)));
      thead.append(head); table.append(thead);
      const tbody = el('tbody');
      history.items.forEach(item => {
        const row = el('tr');
        row.append(el('td', 'v' + item.revision));
        row.append(el('td', item.editor_name || '교사'));
        row.append(el('td', stamp(item.created_at)));
        row.append(el('td', item.current ? '현재' : '이전'));
        const action = el('td');
        if (!item.current) {
          action.append(button('이 버전으로 복원', async () => {
            if (!await appConfirm('v' + item.revision + ' 내용으로 복원할까요? 현재 내용은 새 버전으로 남습니다.', { okLabel: '복원하기' })) return;
            try {
              await api('lesson-template-restore', {
                id: template.id,
                revision_id: item.id,
                expected_revision: history.current_revision
              });
              notice('v' + item.revision + ' 내용으로 복원했습니다. 복원 전 내용도 버전 기록에 남아 있습니다.');
              await reload();
              await render('templates');
            } catch (error) {
              if (error.status === 409) {
                notice('다른 교사가 먼저 저장했습니다. 최신 버전 기록을 다시 불러온 뒤 복원해 주세요.', true);
                await reload();
                return;
              }
              throw error;
            }
          }, true));
        }
        row.append(action);
        tbody.append(row);
      });
      table.append(tbody);
      const wrap = el('div', null, { className: 'table-wrap' });
      wrap.append(table);
      historyBox.append(wrap);
      historyBox.append(el('p', '복원은 선택한 버전의 제목·개요·차시 계획·AI 약속·수업 흐름을 새 버전으로 다시 저장합니다. 되돌리기 자체도 새 버전으로 기록됩니다.', { className: 'muted' }));
    } catch (error) {
      body.replaceChildren(el('p', '권한·버전 기록을 불러오지 못했습니다: ' + (error.message || '다시 시도해 주세요.'), { className: 'dashboard-warning' }));
    }
  };

  await reload();
  panel.scrollIntoView({ behavior: 'smooth' });
}

// -----------------------------------------------------------------------------
// W32 Lesson Templates, Shared Packages & Game Reflection View
// -----------------------------------------------------------------------------
async function lessonTemplatesView(parent) {
  const box = card(parent, '📚 3차시 수업 템플릿 · 공유 패키지 관리');
  box.append(el('p', '3차시 연속 수업 모델(관찰 → 설명 문장 고쳐 쓰기 → 조건 비교 및 성찰), 학급 AI 약속, 문제 공유 패키지를 관리합니다.'));

  // 1. Lesson Templates Section
  const tplBox = card(parent, '수업 템플릿 목록');
  const list = await api('lesson-templates');
  const grid = el('div', null, { className: 'grid' });
  tplBox.append(grid);

  list.forEach(t => {
    const cardItem = card(grid, t.title);
    const roleText = t.is_builtin ? '⭐ 기본 탑재 템플릿'
      : t.role === 'editor' ? '🤝 공동 편집' : '✏️ 내가 만든 자료';
    add(cardItem,
      el('p', roleText + ' · ' + t.subject + ' (' + t.grade_band + ') · 버전 ' + (t.revision || 1)
        + (t.owner_name ? ' · 소유 교사 ' + t.owner_name : '')),
      el('p', t.overview, { className: 'muted' }),
      button('상세 보기 (차시별 계획·AI 약속)', async () => {
        const detail = await api('lesson-template-detail?id=' + encodeURIComponent(t.id));
        const modal = card(parent, detail.title + ' — 상세 계획');
        detail.sessions.forEach(s => {
          const sBox = card(modal, s.title);
          add(sBox,
            el('p', '🎯 학습 목표: ' + s.goal),
            el('p', '❓ 도입 질문: ' + s.intro_question),
            el('p', '📦 준비물: ' + s.materials),
            el('h4', '학생 활동:'),
            el('ul', s.student_activities.map(a => el('li', a))),
            el('p', '💡 비계 도움: ' + s.scaffold_hints.join(' / '))
          );
        });
        if (detail.ai_promise) {
          const aiBox = card(modal, detail.ai_promise.title);
          aiBox.append(el('ul', detail.ai_promise.rules.map(r => el('li', r))));
        }
        modal.append(button('상세 닫기', () => modal.remove(), true));
        modal.scrollIntoView({ behavior: 'smooth' });
      }, true),
      button('템플릿 복제하여 사용', async () => {
        if (!await appConfirm('이 템플릿을 복제하여 내 수업 목록에 추가할까요?', { okLabel: '복제하기' })) return;
        const res = await api('lesson-template-clone', { id: t.id });
        notice('템플릿을 복제했습니다. (ID: ' + res.id + ')');
        await render('templates');
      }, true)
    );
    if (!t.is_builtin) {
      cardItem.append(button('수업 흐름 저장·재실행 (A04)', () => lessonFlowEditor(tplBox, t), true));
      cardItem.append(button('제목·개요 편집 (A17)', () => lessonTemplateEditPanel(tplBox, t), true));
      cardItem.append(button('공동 편집자·버전 기록 (A17)', () => lessonTemplateCollabPanel(tplBox, t), true));
    } else {
      cardItem.append(el('p', '기본 템플릿은 복제한 뒤 수업 흐름을 저장할 수 있습니다.', { className: 'muted' }));
    }
  });

  // 2. Shared Problem Package Export / Import (W09)
  const pkgBox = card(parent, '📦 문제 공유 패키지 가져오기 및 내보내기');
  pkgBox.append(el('p', '학생 개인정보와 채점 결과를 엄격히 제외한 생각쑥쑥 문제 공유 패키지(think-grow-package/v1)를 가져오거나 내보냅니다.'));

  const qTypeLabels = {
    essay: '서술형',
    true_false: '진위형(O/X)',
    multiple_choice: '선다형',
    matching: '연결형',
    ordering: '배열형',
    short_answer: '단답형',
    fill_in_blank: '괄호형 빈칸'
  };

  // Export Section
  const expDiv = el('div', null, { style: 'margin: 12px 0;' });
  expDiv.append(el('h3', '문제 내보내기 (JSON 파일)'));
  const allProblems = await api('problems');
  const probSelect = field(expDiv, '내보낼 문제 선택', 'exportProblemSelect', '', 'select');
  allProblems.forEach(p => {
    const typeLabel = qTypeLabels[p.question_type || 'essay'] || '서술형';
    option(probSelect, p.id, `[${typeLabel}] ${p.title} (${p.subject})`);
  });
  expDiv.append(button('선택한 문제 패키지 다운로드', async () => {
    if (!probSelect.value) return;
    const pkg = await api('package-export?problem_id=' + encodeURIComponent(probSelect.value));
    const blob = new Blob([JSON.stringify(pkg, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = el('a', '', { href: url, download: 'think-grow-problem-' + probSelect.value + '.json' });
    document.body.append(a);
    a.click();
    a.remove();
    const qTypeBadge = qTypeLabels[pkg.problem?.question_type || 'essay'] || '서술형';
    notice(`[${qTypeBadge}] 문제 패키지를 내보냈습니다. (SHA256: ${pkg.manifest.sha256.slice(0, 12)}...)`);
  }, true));
  pkgBox.append(expDiv);

  // Import Section
  const impDiv = el('div', null, { style: 'margin: 20px 0; border-top: 1px solid var(--line); padding-top: 14px;' });
  impDiv.append(el('h3', '문제 패키지 가져오기'));
  const jsonArea = field(impDiv, '패키지 JSON 붙여넣기', 'pkgJson', '', 'textarea');
  const previewArea = el('div');
  impDiv.append(previewArea);

  let currentPreview = null;
  impDiv.append(button('패키지 무결성 검증 및 미리보기', async () => {
    try {
      const parsed = JSON.parse(jsonArea.value);
      const prev = await api('package-preview', { package: parsed });
      currentPreview = prev;
      const typeLabel = prev.question_type_label || qTypeLabels[prev.question_type || 'essay'] || '서술형';
      previewArea.replaceChildren(
        el('h4', `미리보기: [${typeLabel}] ${prev.title} (${prev.subject})`),
        el('p', `문항 유형: ${typeLabel} · 배점: ${prev.max_score || 0}점 · 평가 기준: ${prev.rubrics_count}개 · 성취기준 연결: ${prev.has_learning_spec ? '있음' : '없음'}`)
      );
      const revCheck = field(previewArea, '교사로서 패키지 내용을 검토하였으며 학교 수업 목적에 맞게 활용할 것을 확인합니다.', 'impReview', '', 'checkbox');
      previewArea.append(button('검토 확인 및 내 문제은행으로 가져오기', async () => {
        if (!revCheck.checked) throw new Error('가져오기 전 교사 내용 검토 확인 체크가 필요합니다.');
        await api('package-import', {
          package: currentPreview.package,
          preview_hash: currentPreview.preview_hash,
          reviewed: true
        });
        notice('문제를 성공적으로 가져왔습니다. 문제은행에서 확인하세요.');
        await refresh();
      }));
    } catch (err) {
      showError(err);
    }
  }, true));
  pkgBox.append(impDiv);

}

// Giving the reflection task is an assignment action, so it renders under
// 과제·평가 → 과제 내기·채점 instead of the lesson-template library.
async function gameReflectionAssignPanel(parent) {
  if (classId) {
    const gameRefBox = card(parent, '🎮 게임 연계 성찰 과제 배포 — "생각 한 스푼"');
    gameRefBox.append(el('p', '미니게임 활동 후 배운 개념이나 협동 경험을 기록하는 성찰 글쓰기 과제를 학급에 배포합니다.'));
    const gTitle = field(gameRefBox, '과제 제목', 'gameRefTitle', '생각 한 스푼 — 분수 게임에서 배운 점');
    const gPrompt = field(gameRefBox, '성찰 질문', 'gameRefPrompt', '게임을 하면서 분수의 크기를 비교할 때 어떤 방법을 사용했는지 적어 보세요.', 'textarea');
    gameRefBox.append(button('학급에 "생각 한 스푼" 배포', async () => {
      await api('game-reflection-assign', {
        class_id: classId,
        game_id: 'fraction_blitz',
        title: gTitle.value.trim(),
        prompt: gPrompt.value.trim()
      });
      notice('학급에 게임 연계 성찰 과제를 배포했습니다.');
      await refresh();
      await render('assignments');
    }));
  }
}
if (typeof assignmentView === 'function') {
  const stage2BaseAssignmentView = assignmentView;
  assignmentView = async function (parent, ...rest) {
    const result = await stage2BaseAssignmentView(parent, ...rest);
    if (role === 'teacher' && !(typeof window !== 'undefined' && window.THINK_GROW_CLOUD === true)) await gameReflectionAssignPanel(parent);
    return result;
  };
}
