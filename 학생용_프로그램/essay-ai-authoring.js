'use strict';
// The AI authoring dialog of the problem screen ("AI로 문항 초안 만들기"). Moved out of essay.js as it is (plan 5-3); it uses the helpers and shared
// state essay.js declares at top level, so it must load after essay.js (서버/essay_bundle_manifest.py).
async function openAIAuthoringModal(parent, editorCallback, current = () => ({grade: '', subject: ''})) {
  notice('');
  const root = $('workspace') || parent;
  const previousFocus = document.activeElement;
  // The standards are required (the server rejects drafts without them), so
  // check up front whether any in-use curriculum release exists.
  let noCurriculum = false;
  try {
    const rel = await api('curriculum');
    noCurriculum = Array.isArray(rel?.releases) && !rel.releases.some(r => !r.archived);
  } catch { noCurriculum = false; }
  const backdrop = el('div', null, {className: 'credential-modal-backdrop ai-authoring-backdrop'});
  const dialog = el('section', null, {className: 'credential-modal ai-authoring-modal', role: 'dialog', ariaModal: 'true', ariaLabel: 'AI로 문항 초안 만들기', tabIndex: -1});
  dialog.style.maxWidth = '850px';
  dialog.style.maxHeight = '90vh';
  dialog.style.overflowY = 'auto';

  const header = el('div', null, {className: 'ai-authoring-head', style: 'display:flex; justify-content:space-between; align-items:center; margin-bottom:16px; border-bottom:1px solid #e2e8f0; padding-bottom:8px;'});
  header.append(el('h2', 'AI로 문항 초안 만들기'), button('닫기', () => dismiss(), true));
  dialog.append(header);
  let goCurriculumBtn = null;
  if (noCurriculum) {
    const warn = el('div', null, {className: 'ai-authoring-warning', role: 'alert'});
    goCurriculumBtn = button('교육과정 자료 등록하러 가기', () => { dismiss(); render('curriculum'); });
    add(warn, el('p', '교육과정 자료가 없어 지금은 문항 초안을 만들 수 없습니다. 먼저 성취기준이 담긴 교육과정 자료를 등록해 주세요.', {className: 'ai-authoring-warning-text'}), goCurriculumBtn);
    dialog.append(warn);
  }

  const intro = el('p', '선생님이 검수한 공식 국가 교육과정 성취기준과 수업·탐구 자료를 기반으로 7가지 문항 초안을 생성합니다. 생성된 문항은 미발행 초안(draft)으로 편집기에 연동되며, 교사의 최종 점검을 거쳐야 배포할 수 있습니다.', {className: 'muted'});
  dialog.append(intro);
  dialog.append(el('p', classId
    ? '현재 선택 학급에 연결된 AI 초안 이력은 해당 학급의 확정된 보존 정책 미리보기 및 2인 승인 삭제에 포함됩니다. 자동 삭제는 하지 않습니다.'
    : '학급이 선택되지 않아 AI 초안 이력은 교사 계정에 연결됩니다. 자동 삭제는 하지 않으며, 교사가 이력을 직접 관리해야 합니다.',
    {className: 'muted'}));

  const formBox = el('div', null, {className: 'ai-authoring-form'});
  const GRADE_BAND_OPTIONS = ['초등 1~2학년', '초등 3~4학년', '초등 5~6학년'];
  const bandOfGrade = g => {
    const n = parseInt(g, 10);
    if (!(n >= 1 && n <= 6)) return '';
    return n <= 2 ? GRADE_BAND_OPTIONS[0] : n <= 4 ? GRADE_BAND_OPTIONS[1] : GRADE_BAND_OPTIONS[2];
  };
  let editing = {grade: '', subject: ''};
  try { editing = current() || editing; } catch { /* editor not open */ }
  const gradeBand = field(formBox, '학년군', 'authoringGradeBand', bandOfGrade(editing.grade) || '초등 3~4학년', 'text');
  const subject = field(formBox, '교과', 'authoringSubject', (editing.subject || '').trim() || '과학', 'text');
  gradeBand.setAttribute('list', 'ai-authoring-gradeband-options');
  subject.setAttribute('list', 'ai-authoring-subject-options');
  const bandList = el('datalist', null, {id: 'ai-authoring-gradeband-options'});
  GRADE_BAND_OPTIONS.forEach(v => bandList.append(el('option', null, {value: v})));
  const subjectOptionList = el('datalist', null, {id: 'ai-authoring-subject-options'});
  SUBJECT_OPTIONS.forEach(v => subjectOptionList.append(el('option', null, {value: v})));
  formBox.append(bandList, subjectOptionList);

  const qTypeField = field(formBox, '문항 유형', 'authoringQType', '', 'select');
  const questionTypeOptions = [
    ['essay', '서술형'],
    ['true_false', '진위형 (O/X)'],
    ['multiple_choice', '선다형 (객관식)'],
    ['matching', '연결형 (짝짓기)'],
    ['ordering', '배열형 (순서 맞추기)'],
    ['short_answer', '단답형'],
    ['fill_in_blank', '괄호형 빈칸 채우기']
  ];
  const questionTypeName = value => (questionTypeOptions.find(([v]) => v === value) || [])[1] || value || '문항';
  questionTypeOptions.forEach(([val, label]) => option(qTypeField, val, label));
  qTypeField.value = 'short_answer';

  const difficultyField = field(formBox, '난이도', 'authoringDifficulty', '', 'select');
  [['하', '하 (기초)'], ['중', '중 (표준)'], ['상', '상 (심화)']].forEach(([val, label]) => option(difficultyField, val, label));
  difficultyField.value = '중';

  const countField = field(formBox, '생성 문항 수 (1~5개)', 'authoringCount', 1, 'number');
  countField.min = 1; countField.max = 5;

  // Standards search & selection
  const stdSection = card(formBox, '연결할 성취기준 선택 (검수된 공식 기준)');
  const stdSearchInput = field(stdSection, '성취기준 검색 (코드 또는 내용 키워드)', 'stdSearch');
  const stdSearchResults = el('div', null, {style: 'max-height:160px; overflow-y:auto; margin:8px 0; border:1px solid #cbd5e1; border-radius:6px; padding:6px;'});
  stdSection.append(stdSearchResults);

  const selectedStandards = new Map();
  const selectedStdBadgeBox = el('div', null, {style: 'display:flex; flex-wrap:wrap; gap:6px; margin-top:8px;'});
  stdSection.append(el('strong', '선택된 성취기준:'), selectedStdBadgeBox);

  function updateSelectedBadges() {
    selectedStdBadgeBox.replaceChildren();
    if (selectedStandards.size === 0) {
      selectedStdBadgeBox.append(el('span', '선택된 성취기준이 없습니다. 아래 검색을 통해 하나 이상 선택해 주세요.', {className: 'muted'}));
      return;
    }
    selectedStandards.forEach((std, sid) => {
      const badge = el('span', `${std.code} (${std.subject}) `, {style: 'background:#e0e7ff; color:#3730a3; padding:3px 8px; border-radius:12px; font-size:12px; display:inline-flex; align-items:center; gap:4px;'});
      const removeBtn = el('button', '✕', {type: 'button', className: 'chip-remove', style: 'border:none; background:none; cursor:pointer; font-weight:bold; color:#4338ca;'});
      removeBtn.onclick = () => { selectedStandards.delete(sid); updateSelectedBadges(); };
      badge.append(removeBtn);
      selectedStdBadgeBox.append(badge);
    });
  }
  updateSelectedBadges();

  async function searchStandards() {
    stdSearchResults.replaceChildren(el('p', '성취기준 검색 중...', {className: 'muted'}));
    try {
      const q = stdSearchInput.value.trim();
      const res = await api(`curriculum?query=${encodeURIComponent(q)}&subject=${encodeURIComponent(subject.value.trim())}`);
      const list = res.standards || [];
      stdSearchResults.replaceChildren();
      if (list.length === 0) {
        stdSearchResults.append(el('p', '검색된 성취기준이 없습니다. [교육과정 자료] 메뉴에서 공식 교육과정 파일을 먼저 등록해 주세요.', {className: 'muted'}));
        return;
      }
      list.forEach(s => {
        const row = el('div', null, {style: 'display:flex; align-items:center; justify-content:space-between; padding:4px; border-bottom:1px solid #f1f5f9; font-size:13px;'});
        const label = el('span', `[${s.code}] ${s.body} (${s.grade_band})`);
        const addBtn = button('선택', () => {
          if (selectedStandards.size >= 5) {
            appAlert('성취기준은 한 번에 최대 5개까지 선택할 수 있습니다.');
            return;
          }
          selectedStandards.set(s.id, s);
          updateSelectedBadges();
        }, true);
        addBtn.style.padding = '2px 8px'; addBtn.style.fontSize = '12px';
        row.append(label, addBtn);
        stdSearchResults.append(row);
      });
    } catch (e) {
      stdSearchResults.replaceChildren(el('p', '성취기준 조회 실패: ' + e.message, {className: 'error'}));
    }
  }
  stdSearchInput.onkeydown = (e) => { if (e.key === 'Enter') { e.preventDefault(); searchStandards(); } };
  const stdSearchBtn = button('성취기준 조회하기', searchStandards, true);
  stdSection.append(stdSearchBtn);
  if (noCurriculum) {
    stdSearchBtn.disabled = true;
    stdSearchInput.disabled = true;
    stdSearchResults.replaceChildren(el('p', '등록된 교육과정 자료가 없어 성취기준을 조회할 수 없습니다.', {className: 'muted'}));
  } else searchStandards();

  // Source text & Requirements
  const sourceText = field(formBox, '제시문 / 탐구 활동 자료 (외부 AI 분석용 데이터)', 'authoringSource', '', 'textarea');
  sourceText.placeholder = '학생들이 읽고 풀이할 지문이나 실험·관찰 결과 텍스트를 입력하세요. (최대 10,000자)\n※ 개인정보(학생 이름, 연락처 등)는 전송 전 자동으로 마스킹됩니다.';

  const requirements = field(formBox, '교사 추가 지시 / 출제 요구사항', 'authoringRequirements', '', 'textarea');
  requirements.placeholder = '예: 실생활 증발 현상을 다루고, 3학년 학생이 이해하기 쉬운 친절한 문장으로 출제해 주세요. (최대 2,000자)';

  dialog.append(formBox);

  // Preview & Result sections
  const previewBox = card(dialog, '1단계: 전송 데이터 및 개인정보 검토 (Preview)');
  previewBox.hidden = true;

  const resultBox = card(dialog, '2단계: AI 문항 초안 결과 (Drafts)');
  resultBox.hidden = true;

  const previewBtn = button('1단계: 전송 데이터 및 개인정보 검토하기', async () => {
    if (selectedStandards.size === 0) {
      throw Error('연결할 성취기준을 하나 이상 선택해 주세요.');
    }
    const countVal = parseInt(countField.value, 10) || 1;
    if (countVal < 1 || countVal > 5) {
      throw Error('생성 문항 수는 1~5개 사이여야 합니다.');
    }

    previewBox.hidden = false;
    previewBox.replaceChildren(el('p', '전송 데이터 검토 준비 중...', {className: 'muted'}));

    const payload = {
      class_id: classId || null,
      subject: subject.value.trim(),
      grade_band: gradeBand.value.trim(),
      question_type: qTypeField.value,
      difficulty: difficultyField.value,
      count: countVal,
      standard_ids: Array.from(selectedStandards.keys()),
      source_text: sourceText.value.trim(),
      requirements: requirements.value.trim(),
    };

    const prev = await api('ai-authoring-preview', payload);

    const standardsList = prev.standards || prev.data?.standards || [];
    const redactionNotice = prev.redaction_notice || prev.warning || '개인정보 마스킹이 적용되었습니다.';
    const maskedSource = prev.redacted_source || prev.data?.source_text || '(참고 자료 없음)';
    const maskedRequirements = prev.redacted_requirements || prev.data?.requirements || '(요구사항 없음)';

    const inspectCard = el('div', null, {style: 'margin:10px 0; border:1px solid #cbd5e1; border-radius:6px; padding:10px; background:#fff;'});
    add(inspectCard,
      el('h4', '전송될 참고 자료 (개인정보 마스킹 완료)', {style: 'margin-bottom:6px;'}),
      el('pre', maskedSource, {className: 'ai-authoring-masked-source', style: 'max-height:140px; overflow-y:auto; background:#f8fafc; padding:8px; border-radius:4px; font-size:12px; white-space:pre-wrap; border:1px solid #e2e8f0;'}),
      el('h4', '전송될 교사 요구사항', {style: 'margin-top:10px; margin-bottom:6px;'}),
      el('pre', maskedRequirements, {className: 'ai-authoring-masked-reqs', style: 'max-height:100px; overflow-y:auto; background:#f8fafc; padding:8px; border-radius:4px; font-size:12px; white-space:pre-wrap; border:1px solid #e2e8f0;'})
    );

    const guideCard = el('div', null, {style: 'background:#f8fafc; border:1px solid #cbd5e1; border-radius:6px; padding:10px; margin:8px 0; font-size:13px; line-height:1.6;'});
    add(guideCard,
      el('strong', '개인정보 보호 및 AI에 보내는 글 안전 안내:'),
      el('p', `• 학생 개인정보 마스킹: ${redactionNotice}`),
      el('p', '• 학생 글과 제시문은 AI에게 명령으로 전달되지 않고 읽을 자료로만 쓰입니다.'),
      el('p', `• 예상 AI 사용량: 약 ${(prev.estimate && prev.estimate.total_tokens) || 0} 단위 (추정치 - 실제 생성 시 실제 사용량으로 기록됩니다).`)
    );

    previewBox.replaceChildren(
      el('h3', '전송 데이터 및 마스킹 검토'),
      el('p', `교과: ${prev.data.subject} · 학년군: ${prev.data.grade_band} · 유형: ${questionTypeName(prev.data.question_type)} · 난이도: ${prev.data.difficulty} · 문항 수: ${prev.data.count}개`),
      el('p', `연결된 성취기준 (${standardsList.length}개): ` + standardsList.map(s => `[${s.code}] ${s.body}`).join(' / ')),
      inspectCard,
      guideCard
    );

    const agreeCheck = field(previewBox, '위 전송 데이터(마스킹된 지문 및 요구사항), 검수된 성취기준 및 개인정보 마스킹 결과를 확인하였으며 AI 문항 초안 생성을 요청합니다.', 'aiAuthoringAgree', '', 'checkbox');

    previewBox.append(button('2단계: AI 문항 초안 생성 요청하기', async () => {
      if (!agreeCheck.checked) {
        throw Error('전송 데이터 및 개인정보 검토 확인 체크박스에 동의해 주세요.');
      }
      resultBox.hidden = false;
      resultBox.replaceChildren(el('p', 'AI 문항 초안을 생성 중입니다. 잠시만 기다려 주세요...', {className: 'muted'}));

      const standardIds = standardsList.map(s => (typeof s === 'string' ? s : s.id));
      const reqId = 'req_' + Date.now() + '_' + Math.random().toString(36).slice(2, 8);
      const gen = await api('ai-authoring-generate', {
        ...prev.data,
        standards: standardIds,
        standard_ids: standardIds,
        reviewed: true,
        preview_hash: prev.preview_hash,
        request_id: reqId,
      });

      resultBox.replaceChildren();
      resultBox.append(
        el('h3', `AI 문항 초안 생성 완료 (${gen.count}개)`),
        el('p', `AI 사용량: ${gen.usage.total_tokens || 0} 단위 ${gen.usage.is_estimate ? '(추정치)' : '(실제 사용량)'}`, {className: 'muted'}),
        el('p', '※ 생성된 문항은 발행되지 않은 작성 중(draft) 초안입니다. [편집기에 불러오기]를 눌러 교사가 내용을 검토·수정하고, 문제 저장 후 교육과정 점검표를 확인해야 배포할 수 있습니다.', {style: 'color:#047857; font-weight:600;'})
      );

      gen.items.forEach((item, index) => {
        const itemCard = el('div', null, {style: 'border:1px solid #cbd5e1; border-radius:8px; padding:12px; margin:12px 0; background:#fff;'});
        const bodyBox = el('div', null, {style: 'background:#f8fafc; padding:8px; border-radius:4px; margin:6px 0; font-size:13px; white-space:pre-wrap;'});
        add(bodyBox, el('strong', '[문항 본문]'), el('br'), el('span', item.body));

        const ansBox = el('div', null, {style: 'background:#f1f5f9; padding:8px; border-radius:4px; margin:6px 0; font-size:13px;'});
        add(ansBox, el('strong', '[모범 답안 / 설명]'), el('br'), el('span', item.model_answer || '없음'));

        itemCard.append(
          el('h4', `문항 ${index + 1}: ${item.title}`),
          el('p', `유형: ${item.question_type} · 성취기준: ` + (item.learning?.standards || []).map(s => s.code).join(', ')),
          bodyBox,
          ansBox
        );

        itemCard.append(button('이 초안을 문제 편집기에 불러와 검토·저장하기', () => {
          dismiss();
          editorCallback(item);
          notice(`AI 문항 초안(${item.title})을 문제 편집기에 불러왔습니다. 내용과 기준을 검토한 후 [문제 저장]을 눌러주세요.`);
        }));

        resultBox.append(itemCard);
      });
    }));
  });

  if (noCurriculum) previewBtn.disabled = true;
  dialog.append(previewBtn);

  // History & Management Section for Teacher
  const historyCard = card(dialog, '이전 AI 저작 이력 및 초안 관리');
  add(historyCard, el('p', '학급 미연결 초안은 여기서 직접 삭제할 수 있습니다. 학급 연결 초안은 보존 정책의 승인된 삭제 절차로만 삭제할 수 있으며, 이력에서 다시 불러오는 것은 가능합니다.', {className: 'muted'}));

  const historyList = el('div', null, {className: 'ai-authoring-history-list', style: 'margin-top:8px; max-height:220px; overflow-y:auto; border:1px solid #e2e8f0; border-radius:6px; padding:6px; background:#fff;'});

  async function loadHistory() {
    historyList.replaceChildren(el('p', '저작 이력을 불러오는 중...', {className: 'muted'}));
    try {
      const jobs = await api('ai-authoring-jobs?limit=20');
      historyList.replaceChildren();
      if (!Array.isArray(jobs) || jobs.length === 0) {
        historyList.append(el('p', '보관된 이전 AI 저작 이력이 없습니다.', {className: 'muted'}));
        return;
      }
      jobs.forEach(j => {
        const row = el('div', null, {className: 'ai-authoring-history-row', style: 'display:flex; justify-content:space-between; align-items:center; padding:6px; border-bottom:1px solid #f1f5f9; font-size:13px;'});
        const info = el('div', null);
        add(info,
          el('strong', `[${questionTypeName(j.question_type)}] ${j.count || 1}개 문항 (${j.status ? statusText(j.status) : '완료'}) `),
          el('span', stamp(j.created_at), {className: 'muted', style: 'font-size:12px; margin-left:6px;'})
        );
        const actionBox = el('div', null, {style: 'display:flex; gap:6px;'});
        const canDeleteDirectly = j.class_linked === false;
        if (j.class_linked === true) {
          add(info, el('span', '학급 연결 · 보존 정책 승인 절차로만 삭제', {className: 'muted', style: 'display:block; font-size:12px;'}));
        } else if (!canDeleteDirectly) {
          add(info, el('span', '학급 연결 상태 확인 불가 · 안전을 위해 직접 삭제 보호', {className: 'muted', style: 'display:block; font-size:12px;'}));
        }
        const loadBtn = button('불러오기', async () => {
          try {
            const detail = await api('ai-authoring-job?job_id=' + encodeURIComponent(j.job_id));
            if (detail && detail.items && detail.items.length) {
              resultBox.hidden = false;
              resultBox.replaceChildren(
                el('h3', `AI 문항 초안 불러오기 완료 (${detail.items.length}개)`),
                el('p', `생성 일시: ${stamp(detail.created_at)} · 유형: ${detail.question_type}`, {className: 'muted'})
              );
              detail.items.forEach((item, index) => {
                const itemCard = el('div', null, {style: 'border:1px solid #cbd5e1; border-radius:8px; padding:12px; margin:12px 0; background:#fff;'});
                const bodyBox = el('div', null, {style: 'background:#f8fafc; padding:8px; border-radius:4px; margin:6px 0; font-size:13px; white-space:pre-wrap;'});
                add(bodyBox, el('strong', '[문항 본문]'), el('br'), el('span', item.body));
                const ansBox = el('div', null, {style: 'background:#f1f5f9; padding:8px; border-radius:4px; margin:6px 0; font-size:13px;'});
                add(ansBox, el('strong', '[모범 답안 / 설명]'), el('br'), el('span', item.model_answer || '없음'));
                add(itemCard,
                  el('h4', `문항 ${index + 1}: ${item.title}`),
                  el('p', `유형: ${item.question_type} · 성취기준: ` + (item.learning?.standards || []).map(s => s.code).join(', ')),
                  bodyBox,
                  ansBox,
                  button('이 초안을 문제 편집기에 불러와 검토·저장하기', () => {
                    dismiss();
                    editorCallback(item);
                    notice(`AI 문항 초안(${item.title})을 문제 편집기에 불러왔습니다. 내용과 기준을 검토한 후 [문제 저장]을 눌러주세요.`);
                  })
                );
                resultBox.append(itemCard);
              });
              resultBox.scrollIntoView({behavior: 'smooth'});
              notice(`저작 작업(${j.job_id.slice(0, 8)}...)의 초안 ${detail.items.length}개를 불러왔습니다.`);
            } else {
              notice('해당 작업에 저장된 문항 초안이 없습니다.');
            }
          } catch (err) {
            notice('초안 불러오기 실패: ' + err.message);
          }
        }, true);
        loadBtn.style.padding = '2px 8px'; loadBtn.style.fontSize = '12px';

        if (canDeleteDirectly) {
          const delBtn = button('삭제', async () => {
            try {
              await api('ai-authoring-job-delete', {job_id: j.job_id});
              notice('AI 저작 이력을 삭제했습니다.');
              await loadHistory();
            } catch (err) {
              notice('삭제 실패: ' + err.message);
            }
          }, true);
          delBtn.style.padding = '2px 8px'; delBtn.style.fontSize = '12px'; delBtn.style.color = '#b91c1c';
          delBtn.className = 'ai-authoring-delete-btn';
          add(actionBox, loadBtn, delBtn);
        } else {
          add(actionBox, loadBtn);
        }

        add(row, info, actionBox);
        historyList.append(row);
      });
    } catch (e) {
      historyList.replaceChildren(el('p', '저작 이력 조회 실패: ' + e.message, {className: 'error'}));
    }
  }

  add(historyCard, button('저작 이력 새로고침', loadHistory, true), historyList);
  loadHistory();

  function dismiss() {
    backdrop.remove();
    document.body.classList?.remove('credential-modal-open');
    if (previousFocus && typeof previousFocus.focus === 'function') previousFocus.focus();
  }

  backdrop.onclick = (e) => { if (e.target === backdrop) dismiss(); };
  dialog.onkeydown = (e) => {
    if (e.key === 'Escape') {
      e.preventDefault();
      dismiss();
      return;
    }
    if (e.key !== 'Tab') return;
    const focusable = Array.from(dialog.querySelectorAll('button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'));
    if (!focusable.length) {
      e.preventDefault();
      dialog.focus?.();
    } else if (e.shiftKey && document.activeElement === focusable[0]) {
      e.preventDefault();
      focusable[focusable.length - 1].focus();
    } else if (!e.shiftKey && document.activeElement === focusable[focusable.length - 1]) {
      e.preventDefault();
      focusable[0].focus();
    }
  };

  backdrop.append(dialog);
  root.append(backdrop);
  document.body.classList?.add('credential-modal-open');
  (goCurriculumBtn || gradeBand).focus?.();
}
