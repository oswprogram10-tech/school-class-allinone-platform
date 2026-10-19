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
  box.append(el('h2', '👓 화면 맞춤 및 접근성 설정'));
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
      alert('이해도(○ / △ / □) 중 하나를 선택해 주세요.');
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
  const wrap = el('div', null, { className: 'card', style: 'margin-top: 14px; background: #fafafa;' });
  wrap.append(el('h3', '✏️ 3.0 맞춤 지도 도구 (대리 입력 · 고쳐 쓰기)'));

  // 1. Revision Guidance Form
  const revDetails = el('details');
  revDetails.append(el('summary', '🔄 고쳐 쓰기(재제출) 지도 작성 (W16)'));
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
  proxyDetails.append(el('summary', '📝 교사 대리 입력 (지필·구술 답안 전사) (W11)'));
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
    add(cardItem,
      el('p', (t.is_builtin ? '⭐ 기본 탑재 템플릿 · ' : '✏️ 교사 제작 · ') + t.subject + ' (' + t.grade_band + ')'),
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
        if (!confirm('이 템플릿을 복제하여 내 수업 목록에 추가할까요?')) return;
        const res = await api('lesson-template-clone', { id: t.id });
        notice('템플릿을 복제했습니다. (ID: ' + res.id + ')');
        await render('templates');
      }, true)
    );
  });

  // 2. Shared Problem Package Export / Import (W09)
  const pkgBox = card(parent, '📦 문제 공유 패키지 가져오기 및 내보내기 (W09)');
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

  // 3. Post-Game Reflection Assignment ("생각 한 스푼", W31)
  if (classId) {
    const gameRefBox = card(parent, '🎮 게임 연계 성찰 과제 배포 — "생각 한 스푼" (W31)');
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
