'use strict';
// -----------------------------------------------------------------------------
// Think Grow 3.0 Stage 4 Client Module: Learning Expansion & Observability
// W14 (Local OCR), W24 (Evidence Search), W25 (Virtual Deliberation),
// W26 (Cost Observability), W27 (Provider Boundary), W33 (Growth Portfolio),
// W34 (MOE Grounded Record Draft), W35 (Education Office CSV), W36 (Retention Policy)
// -----------------------------------------------------------------------------

async function stage4View(parent) {
  parent.replaceChildren();

  const wrap = el('div', null, { className: 'stage4-container' });
  wrap.append(el('h1', '성장 기록·생기부'));
  wrap.append(el('p', '근거 검색, 가상 협의 피드백, AI 일괄 제안, 성장 포트폴리오, 생기부 문안과 교육청 CSV를 모았습니다. AI 제공자 연결과 데이터 보존·삭제는 설정 → 계정·데이터·백업에 있습니다.', { className: 'muted' }));

  const currentClassId = classId;
  if (!currentClassId) {
    empty(wrap, '상단에서 먼저 담당 학급을 선택해 주세요.');
    parent.append(wrap);
    return;
  }

  // ---------------------------------------------------------------------------
  // 1. W24: Evidence Search & Anchor Browsing
  // ---------------------------------------------------------------------------
  const w24Card = card(wrap, '근거 자료 검색 및 출처 앵커');
  w24Card.append(el('p', '교과 성취기준 및 학생 답안에서 근거 문장을 검색하고 출처 위치를 확인합니다.'));
  const searchBox = el('div', null, { className: 'form-group' });
  const qInput = field(searchBox, '검색어', 'w24_query', '증발');
  const resultsDiv = el('div', null, { style: 'margin: 10px 0;' });
  searchBox.append(button('근거 검색', async () => {
    try {
      const res = await api('evidence-search?class_id=' + encodeURIComponent(currentClassId) + '&query=' + encodeURIComponent(qInput.value.trim()));
      resultsDiv.replaceChildren();
      if (!res.records || !res.records.length) {
        resultsDiv.append(el('p', '검색 결과가 없습니다.', { className: 'muted' }));
        return;
      }
      res.records.forEach(r => {
        const item = el('div', null, { className: 'card', style: 'padding: 8px; margin-bottom: 6px;' });
        item.append(el('strong', r.title + ' '));
        item.append(el('span', '(' + r.source_type + ')', { className: 'badge' }));
        item.append(el('p', r.content, { style: 'margin: 4px 0;' }));
        resultsDiv.append(item);
      });
    } catch (err) {
      showError(err);
    }
  }, true));
  w24Card.append(searchBox);
  w24Card.append(resultsDiv);

  // ---------------------------------------------------------------------------
  // 2. W25: AI Virtual Deliberation (Multi-Perspective Comparison)
  // ---------------------------------------------------------------------------
  const w25Card = card(wrap, 'AI 가상 협의 및 복수 관점 피드백 비교');
  w25Card.append(el('p', '교과 개념 타당성과 논리적 서술 구성의 두 초안을 비교합니다. 답안 미리보기와 외부 제공자·모델을 확인한 뒤 전송하며, 생성 결과는 점수에 반영되지 않는 교사용 초안입니다.'));

  const asgnPicker25 = field(w25Card, '과제 선택', 'w25_assignment', '', 'select');
  option(asgnPicker25, '', '과제를 선택해 주세요');
  const stuPicker25 = field(w25Card, '학생 선택', 'w25_student', '', 'select');
  option(stuPicker25, '', '학생을 선택해 주세요');

  api('assignments').then(asgns => {
    (asgns || []).forEach(a => option(asgnPicker25, a.id, a.title));
  }).catch(() => {});

  asgnPicker25.onchange = async () => {
    stuPicker25.replaceChildren();
    option(stuPicker25, '', '학생을 선택해 주세요');
    if (!asgnPicker25.value) return;
    try {
      const rep = await api('submissions?assignment_id=' + encodeURIComponent(asgnPicker25.value));
      (rep.students || []).filter(s => s.version).forEach(s => {
        option(stuPicker25, s.student_id, s.number + '번 ' + s.name + ' (' + status(s.submission_status) + ')');
      });
    } catch (err) {
      showError(err);
    }
  };

  const delibOutDiv = el('div', null, { style: 'margin-top: 10px;' });
  const renderDeliberation = res => {
      delibOutDiv.replaceChildren();
      const box = el('div', null, { className: 'card', style: 'background: #fdfefe; border: 1px solid #d1d5db;' });
      box.append(el('div', res.engine_notice || (res.is_simulated ? '합성 시험 모의 응답' : (res.provider_id || 'AI 제공자') + ' 초안'), {
        className: res.is_simulated ? 'badge badge-warning' : 'badge badge-info',
        style: 'margin-bottom: 8px; font-weight: bold; display: inline-block; padding: 4px 8px;'
      }));
      box.append(el('p', res.notice || '교사 검토용 초안입니다. 점수 확정·공개는 별도입니다.', { className: 'muted' }));
      const grid = el('div', null, { className: 'grid', style: 'display: flex; gap: 12px; margin-top: 8px;' });
      for(const [key,label,color] of [['perspective_a','관점 A','#0056b3'],['perspective_b','관점 B','#28a745']]) {
        const p=res[key],panel=el('div',null,{className:'card',style:'flex:1;border-top:3px solid '+color});
        panel.append(el('h4',label+': '+p.perspective_name),el('p','성취수준: '+p.level,{className:'badge'}),
          el('p','피드백 초안: '+p.feedback,{style:'font-weight:500'}),
          el('p','답안 일치 근거: '+(p.evidence||[]).map(e=>'"'+e+'"').join(', '),{className:'muted'}),
          el('p','판단 근거: '+p.rationale),el('p','보완점: '+p.limitation,{style:'color:#666'}));
        grid.append(panel);
      }
      box.append(grid);
      const formBox=el('div',null,{style:'margin-top:12px;padding:10px;background:#f8fafc;border-radius:6px'});
      formBox.append(el('strong','교사 확정 및 피드백 수정:'));
      const choiceSelect=field(formBox,'반영할 관점 선택','delib_choice','perspective_a','select');
      option(choiceSelect,'perspective_a','관점 A 채택 ('+res.perspective_a.perspective_name+')');
      option(choiceSelect,'perspective_b','관점 B 채택 ('+res.perspective_b.perspective_name+')');
      const fbText=field(formBox,'최종 피드백 (선생님 직접 편집)','final_fb',res.perspective_a.feedback,'textarea');
      choiceSelect.onchange=()=>{fbText.value=choiceSelect.value==='perspective_a'?res.perspective_a.feedback:res.perspective_b.feedback;};
      formBox.append(button('검토 기록 저장 (점수·공개와 별도)',async()=>{
        const conf=await api('ai-deliberation-confirm',{deliberation_id:res.deliberation_id,choice:choiceSelect.value,custom_feedback:fbText.value.trim()});
        notice('가상 협의 검토 기록을 저장했습니다. 채점·결과 공개는 별도로 진행해 주세요.');
        formBox.append(el('span',' [검토 기록 저장 완료: '+conf.selected_perspective+']',{className:'badge badge-success'}));
      }));
      box.append(formBox);delibOutDiv.append(box);
  };
  w25Card.append(button('가상 협의 초안 생성', async () => {
    if (!asgnPicker25.value) {
      notice('과제를 선택해 주세요.');
      return;
    }
    if (!stuPicker25.value) {
      notice('학생을 선택해 주세요.');
      return;
    }
    try {
      const review=await api('ai-preview',{assignment_id:asgnPicker25.value,student_id:stuPicker25.value,kind:'grade'});
      const settings=await api('ai-settings'),providerName=({openai:'OpenAI',anthropic:'Claude',gemini:'Gemini'})[settings.provider_id]||settings.provider_id;
      const previewBox=card(delibOutDiv,'외부 AI 전송 미리보기');
      previewBox.append(el('p',providerName+' · '+settings.model+'로 아래 비식별 처리 자료를 전송합니다. 이름 제거는 완전한 익명화를 보장하지 않습니다. 학교 정책과 학생별 허용 상태가 서버에서 다시 확인됩니다.'));
      const details=el('details');details.append(el('summary','실제로 보낼 자료 확인'),el('pre',JSON.stringify(review.data,null,2),{style:'white-space:pre-wrap;max-height:320px;overflow:auto'}));previewBox.append(details);
      previewBox.append(button('확인 후 두 관점 초안 생성',async()=>{
        const res=await api('ai-deliberation-preview',{assignment_id:asgnPicker25.value,student_id:stuPicker25.value,
          reviewed:true,confirm_external:true,preview_hash:review.hash});renderDeliberation(res);
      },true));
    } catch (err) {
      showError(err);
    }
  }, true));
  w25Card.append(delibOutDiv);

  // ---------------------------------------------------------------------------
  // 3. W26: AI Batched Proposals & Cost Observability
  // ---------------------------------------------------------------------------
  const w26Card = card(wrap, 'AI 일괄 제안 및 AI 사용량');
  w26Card.append(el('p', '제출 답안 미리보기와 학생별 외부 처리 허용을 확인한 뒤 선택한 AI 제공자로 교사용 초안을 만듭니다. 제안은 자동 채점·공개되지 않습니다.'));

  const batchControlBox = el('div', null, { className: 'card', style: 'background: #fdfefe; margin-bottom: 12px;' });
  batchControlBox.append(el('h3', '학급 답안 미리보기 및 AI 제안'));
  const asgnPicker26 = field(batchControlBox, '과제 선택', 'w26_assignment', '', 'select');
  option(asgnPicker26, '', '일괄 제안할 과제를 선택해 주세요');
  api('assignments').then(asgns => {
    (asgns || []).forEach(a => option(asgnPicker26, a.id, a.title));
  }).catch(() => {});

  const batchResultDiv = el('div', null, { style: 'margin-top: 8px;' });
  batchControlBox.append(button('학급 답안 미리보기 불러오기', async () => {
    if (!asgnPicker26.value) {
      notice('과제를 선택해 주세요.');
      return;
    }
    try {
      const submissions=await api('submissions?assignment_id='+encodeURIComponent(asgnPicker26.value));
      const items=(submissions.students||[]).filter(s=>s.version?.id&&['submitted','resubmission_complete'].includes(s.submission_status))
        .map(s=>({student_id:s.student_id,version_id:s.version.id}));
      if(!items.length)throw new Error('미리보기할 제출 답안이 없습니다.');
      const [preview,settings]=await Promise.all([api('ai-batch-preview',{assignment_id:asgnPicker26.value,items}),api('ai-settings')]);
      batchResultDiv.replaceChildren();
      const previewBox=card(batchResultDiv,'외부 AI 전송 대상 확인');
      const providerName=({openai:'OpenAI',anthropic:'Claude',gemini:'Gemini'})[settings.provider_id]||settings.provider_id;
      previewBox.append(el('p',`전송 가능 ${preview.eligible_count}/${preview.total_count}건 · 동의 미확인 ${preview.skipped.filter(x=>x.status==='skipped_consent_denied').length}건 · 변경/만료 답안 ${preview.skipped.filter(x=>x.status==='skipped_stale_version').length}건`),
        el('p',`${providerName} · ${settings.model} · ${preview.warning}`));
      const details=el('details');details.append(el('summary','각 학생에게 실제 전송될 비식별 자료 확인'),el('pre',JSON.stringify(preview.items.map(x=>({student_id:x.student_id,version_id:x.version_id,data:x.data})),null,2),{style:'white-space:pre-wrap;max-height:360px;overflow:auto'}));previewBox.append(details);
      previewBox.append(button('확인 후 외부 AI에 전송하여 초안 생성',async()=>{
        const res=await api('ai-batch-propose',{assignment_id:asgnPicker26.value,
          items:items.map(item=>({student_id:item.student_id,version_id:item.version_id})),
          reviewed:true,confirm_external:true,preview_hash:preview.preview_hash});
        const resultsBox=card(batchResultDiv,'교사 검토 대기 초안');
        resultsBox.append(el('p',`처리 ${res.processed}/${res.total_items}건 · 제공자 ${res.provider_id||providerName} · 모델 ${res.model||settings.model}`),
          el('p','아래 제안은 저장된 초안입니다. 점수 확정이나 학생 공개는 이루어지지 않았습니다.'));
        for(const result of res.results||[]) {
          const student=(submissions.students||[]).find(s=>s.student_id===result.student_id);
          const row=card(resultsBox,(student?`${student.number||''}번 ${student.name||''}`:'학생')+' · '+(result.status==='ready'?'검토 필요':statusText(result.status)));
          if(result.result) {
            row.append(el('p',result.result.feedback||''));
            (result.result.scores||[]).forEach(score=>row.append(el('p',`${score.criterion}: ${score.score}점 제안 · 근거: ${score.evidence}`)));
            row.append(el('p','제안 ID: '+result.proposal_id+' · 점수에 반영되지 않은 초안',{className:'muted'}));
          } else if(result.error) row.append(el('p',result.error,{className:'error'}));
        }
        await loadCostMetrics();
      },true));
    } catch (err) {
      showError(err);
    }
  }, true));
  batchControlBox.append(batchResultDiv);
  w26Card.append(batchControlBox);

  const costDiv = el('div', null, { style: 'margin: 10px 0;' });
  w26Card.append(costDiv);

  async function loadCostMetrics() {
    try {
      const metrics = await api('ai-cost-observability?class_id=' + encodeURIComponent(currentClassId));
      costDiv.replaceChildren();
      const meterBox = el('div', null, { className: 'card', style: 'background: #f9fbfd;' });
      meterBox.append(el('h3', '오늘의 AI 사용 및 비용 현황'));
      meterBox.append(el('p', '총 요청: ' + metrics.today_requests + ' / ' + metrics.daily_limit + '건 (일일 한도)'));
      meterBox.append(el('p', '실제 외부 요청: ' + metrics.real_requests + '건 · 비용: ' + (metrics.real_cost_usd==null?'미산정':'$'+metrics.real_cost_usd) + ' · 모의 시험: ' + metrics.simulated_requests + '건'));

      if (metrics.metrics_by_model && metrics.metrics_by_model.length) {
        const table = el('table', null, { className: 'data-table', style: 'width: 100%; margin-top: 8px;' });
        table.append(el('tr', [
          el('th', '모델명'),
          el('th', '유형'),
          el('th', '상태'),
          el('th', '요청 수'),
          el('th', '추정 비용(USD)')
        ]));
        metrics.metrics_by_model.forEach(m => {
          table.append(el('tr', [
            el('td', m.model),
            el('td', m.is_simulated ? '연습 모드' : '실제 AI'),
            el('td', statusText(m.status)),
            el('td', String(m.req_count)),
          el('td', m.total_cost_usd==null?'미산정':'$' + Number(m.total_cost_usd).toFixed(5))
          ]));
        });
        meterBox.append(table);
      }
      costDiv.append(meterBox);
    } catch (err) {
      costDiv.textContent = '비용 관측 지표를 불러오지 못했습니다: ' + err.message;
    }
  }
  loadCostMetrics();

  // ---------------------------------------------------------------------------
  // 5. W33: Student Growth Portfolio & One-Page Report
  // ---------------------------------------------------------------------------
  const w33Card = card(wrap, '학생 성장 포트폴리오');
  w33Card.append(el('p', '다회차 수정 궤적과 공개 승인된 관찰 기록을 모아 학생의 성장을 한눈에 확인합니다. (비공개 교사 관찰 메모는 학생 화면에 노출되지 않고 안전하게 제외됩니다.)'));

  const stuPicker = field(w33Card, '학생 선택', 'w33_student', '', 'select');
  option(stuPicker, '', '학생을 선택해 주세요');
  api('students?class_id=' + encodeURIComponent(currentClassId)).then(stus => {
    stus.forEach(s => option(stuPicker, s.id, s.number + '번 ' + s.name));
  }).catch(() => {});

  const portfViewDiv = el('div', null, { style: 'margin-top: 10px;' });
  w33Card.append(stuPicker);
  w33Card.append(button('포트폴리오 조회', async () => {
    if (!stuPicker.value) {
      notice('학생을 선택해 주세요.');
      return;
    }
    try {
      const rep = await api('portfolio?class_id=' + encodeURIComponent(currentClassId) + '&student_id=' + encodeURIComponent(stuPicker.value));
      portfViewDiv.replaceChildren();

      const pHeader = el('div', null, { className: 'card' });
      pHeader.append(el('h3', rep.student_name + ' 학생 성장 포트폴리오 (' + rep.student_number + '번)'));
      pHeader.append(el('p', '생성 일시: ' + stamp(rep.generated_at), { className: 'muted' }));

      // Trajectories
      pHeader.append(el('h4', '답안 고쳐쓰기 궤적 (수정 이력)'));
      if (rep.version_trajectories && rep.version_trajectories.length) {
        rep.version_trajectories.forEach(t => {
          const tBox = el('div', null, { style: 'border-left: 3px solid var(--accent); padding-left: 8px; margin: 6px 0;' });
          tBox.append(el('strong', t.assignment_title + ' · 답안 ' + t.version + '번째 저장 (' + statusText(t.evaluation.status) + ')'));
          tBox.append(el('p', t.excerpt, { className: 'muted' }));
          if (t.evaluation.level) tBox.append(el('p', '평가 수준: ' + t.evaluation.level + (t.evaluation.score ? ' (' + t.evaluation.score + '점)' : '')));
          pHeader.append(tBox);
        });
      }

      // Public Observations
      pHeader.append(el('h4', '공개 승인된 관찰 기록 (비공개 메모 제외됨)'));
      if (rep.public_observations && rep.public_observations.length) {
        rep.public_observations.forEach(o => {
          const oBox = el('div', null, { className: 'observation-item' });
          oBox.append(el('p', o.content));
          oBox.append(el('span', stamp(o.observed_at), { className: 'muted' }));
          pHeader.append(oBox);
        });
      } else {
        pHeader.append(el('p', '공개된 관찰 기록이 없습니다.', { className: 'muted' }));
      }

      portfViewDiv.append(pHeader);
    } catch (err) {
      showError(err);
    }
  }, true));
  w33Card.append(portfViewDiv);

  // ---------------------------------------------------------------------------
  // 5-2. Growth Evidence Timeline (통합 학생 성장 근거 타임라인)
  // ---------------------------------------------------------------------------
  const verificationText = value => (!value || value === 'unverified' ? '미확인'
    : value === 'verified' ? '확인됨'
    : (typeof statusText === 'function' && statusText(value) !== '알 수 없음' ? statusText(value) : String(value)));
  const timelineCard = card(wrap, '학생별 성장 근거 통합 타임라인');
  timelineCard.append(el('p', '서술형 평가 답안 기록, 교사 관찰 기록, 함께 탐구실(개인 성찰 및 모둠 산출물), 게임 활동, 일반 과제(1A) 수행 이력을 학생별 단일 타임라인에서 다각도로 확인합니다.'));

  const tlStudentPicker = field(timelineCard, '학생 선택', 'tl_student', '', 'select');
  option(tlStudentPicker, '', '학생을 선택해 주세요');
  api('students?class_id=' + encodeURIComponent(currentClassId)).then(stus => {
    (stus || []).forEach(s => option(tlStudentPicker, s.id, s.number + '번 ' + s.name));
  }).catch(() => {});

  if (currentClassId) {
    const observationFold = foldCard(timelineCard, '관찰 기록 쓰기');
    observationForm(observationFold, {
      classId: currentClassId,
      studentId: () => tlStudentPicker.value,
      onSaved: () => (tlStudentPicker.value ? loadTimeline(1) : undefined)
    });
  }

  const filterRow = el('div', null, { style: 'display: flex; gap: 8px; flex-wrap: wrap; margin: 8px 0;' });
  const subjSelect = field(filterRow, '교과 필터', 'tl_subject', '', 'select');
  option(subjSelect, '', '전체 교과');
  SUBJECT_OPTIONS.forEach(subjectName => option(subjSelect, subjectName, subjectName));
  option(subjSelect, '일반', '일반 (과제)');
  option(subjSelect, '공통', '공통');

  const srcSelect = field(filterRow, '출처 종류', 'tl_source_type', '', 'select');
  option(srcSelect, '', '전체 출처');
  option(srcSelect, 'essay_answer', '서술형 답안');
  option(srcSelect, 'observation', '교사 관찰');
  option(srcSelect, 'inquiry_reflection', '탐구 개인 성찰');
  option(srcSelect, 'inquiry_product', '탐구 모둠 산출물');
  option(srcSelect, 'game_event', '게임 활동');
  option(srcSelect, 'general_task', '일반 과제');

  const eviSelect = field(filterRow, '근거 성격', 'tl_evidence_type', '', 'select');
  option(eviSelect, '', '전체 성격');
  option(eviSelect, 'individual_work', '개인 수행');
  option(eviSelect, 'team_product', '모둠 산출물');
  option(eviSelect, 'teacher_observation', '교사 관찰');
  option(eviSelect, 'self_report', '자기 보고');

  timelineCard.append(filterRow);

  let currentTlPage = 1;
  const tlResultsDiv = el('div', null, { style: 'margin-top: 10px;' });

  async function loadTimeline(page = 1) {
    if (!tlStudentPicker.value) {
      notice('학생을 선택해 주세요.');
      return;
    }
    currentTlPage = page;
    let url = 'growth-timeline?class_id=' + encodeURIComponent(currentClassId) +
              '&student_id=' + encodeURIComponent(tlStudentPicker.value) +
              '&page=' + page + '&limit=15';
    if (subjSelect.value) url += '&subject=' + encodeURIComponent(subjSelect.value);
    if (srcSelect.value) url += '&source_type=' + encodeURIComponent(srcSelect.value);
    if (eviSelect.value) url += '&evidence_type=' + encodeURIComponent(eviSelect.value);

    try {
      const data = await api(url);
      tlResultsDiv.replaceChildren();

      // Summary
      const summaryBar = el('div', null, { className: 'card tl-summary' });
      summaryBar.append(el('strong', data.student.student_name + ' 학생 (' + data.student.student_number + '번) 근거 타임라인 '));
      summaryBar.append(el('span', '총 ' + (data.pagination.total_items || 0) + '건의 근거 기록', { className: 'badge' }));

      // Badges summary
      const badgeWrap = el('div', null, { style: 'margin-top: 6px; display: flex; gap: 6px; flex-wrap: wrap;' });
      if (data.summary && data.summary.by_evidence_type) {
        const et = data.summary.by_evidence_type;
        if (et.individual_work) badgeWrap.append(el('span', '개인 수행: ' + et.individual_work + '건', { className: 'badge badge-info' }));
        if (et.team_product) badgeWrap.append(el('span', '모둠 산출물: ' + et.team_product + '건', { className: 'badge badge-primary' }));
        if (et.teacher_observation) badgeWrap.append(el('span', '교사 관찰: ' + et.teacher_observation + '건', { className: 'badge badge-success' }));
        if (et.self_report) badgeWrap.append(el('span', '자기 보고: ' + et.self_report + '건', { className: 'badge badge-warning' }));
      }
      summaryBar.append(badgeWrap);
      tlResultsDiv.append(summaryBar);

      if (!data.items || !data.items.length) {
        tlResultsDiv.append(el('p', '조건에 부합하는 성장 근거 기록이 없습니다.', { className: 'muted' }));
        return;
      }

      // Timeline items list
      data.items.forEach(item => {
        const itemKind = item.evidence_type === 'team_product' ? 'team'
          : item.evidence_type === 'self_report' ? 'self'
          : item.evidence_type === 'teacher_observation' ? 'teacher' : 'own';
        const itemCard = el('div', null, { className: 'card tl-item tl-item-' + itemKind });

        const headerLine = el('div', null, { style: 'display: flex; justify-content: space-between; align-items: center;' });
        const leftHeader = el('div');

        // Evidence type pill
        let typeLabel = '개인 수행';
        let typeBadgeClass = 'badge badge-info';
        if (item.evidence_type === 'team_product') {
          typeLabel = '모둠 산출물';
          typeBadgeClass = 'badge badge-primary';
        } else if (item.evidence_type === 'self_report') {
          typeLabel = '자기 보고 (비공식)';
          typeBadgeClass = 'badge badge-warning';
        } else if (item.evidence_type === 'teacher_observation') {
          typeLabel = '교사 관찰';
          typeBadgeClass = 'badge badge-success';
        }
        leftHeader.append(el('span', typeLabel, { className: typeBadgeClass, style: 'margin-right: 6px;' }));
        leftHeader.append(el('span', item.subject || '공통', { className: 'badge', style: 'margin-right: 6px;' }));
        leftHeader.append(el('strong', item.title));
        if (item.source_type === 'observation') {
          const isPublicObservation = item.visibility === 'public';
          leftHeader.append(el('span', isPublicObservation ? '학생·보호자 공개' : '교사만', {
            className: isPublicObservation ? 'badge badge-primary' : 'badge',
            style: 'margin-left: 6px;'
          }));
          if (item.details && item.details.standard_id) {
            leftHeader.append(el('span', '성취기준 ' + item.details.standard_id, { className: 'badge', style: 'margin-left: 6px;' }));
          }
        }

        const rightHeader = el('span', stamp(item.occurred_at), { className: 'muted', style: 'font-size: 0.85em;' });
        headerLine.append(leftHeader, rightHeader);
        itemCard.append(headerLine);

        // Summary content
        itemCard.append(el('p', item.summary, { className: 'tl-item-summary' }));

        // Status line
        const metaLine = el('div', null, { style: 'display: flex; justify-content: space-between; align-items: center; font-size: 0.88em; margin-top: 4px;' });
        const statusSpan = el('span', '확인 상태: ' + verificationText(item.verification_status), { className: 'muted' });
        metaLine.append(statusSpan);

        if (item.origin_path) {
          const originLink = el('a', '원문 이동 ↗', {
            href: item.origin_path,
            target: '_blank',
            rel: 'noopener noreferrer',
            className: 'link',
            style: 'color: var(--accent); text-decoration: underline;'
          });
          metaLine.append(originLink);
        }

        itemCard.append(metaLine);
        tlResultsDiv.append(itemCard);
      });

      // Pagination controls
      if (data.pagination && data.pagination.total_pages > 1) {
        const pagDiv = el('div', null, { style: 'display: flex; gap: 8px; justify-content: center; align-items: center; margin-top: 12px;' });
        if (data.pagination.has_prev) {
          pagDiv.append(button('◀ 이전', () => loadTimeline(currentTlPage - 1), true));
        }
        pagDiv.append(el('span', `${data.pagination.page} / ${data.pagination.total_pages} 페이지 (총 ${data.pagination.total_items}건)`, { className: 'muted' }));
        if (data.pagination.has_next) {
          pagDiv.append(button('다음 ▶', () => loadTimeline(currentTlPage + 1), true));
        }
        tlResultsDiv.append(pagDiv);
      }
    } catch (err) {
      showError(err);
    }
  }

  timelineCard.append(button('성장 근거 타임라인 조회', () => loadTimeline(1), true));
  timelineCard.append(tlResultsDiv);

  // ---------------------------------------------------------------------------
  // 6. W34: Elementary School Record Draft Grounded in MOE 2026 Guidelines
  // ---------------------------------------------------------------------------
  const w34Card = card(wrap, '학교생활기록부 교과학습발달상황 문안 생성');
  w34Card.append(el('p', '학생의 실제 답안과 성취수준, 피드백을 기반으로 교육부 초등학교 기재요령에 맞추어 문안을 객관적 사실 위주로 작성합니다.'));

  const moeLinkDiv = el('p', null, { style: 'background: #eef5fc; padding: 8px; border-radius: 6px;' });
  moeLinkDiv.append(el('strong', '공식 기준 연계: '));
  const moeA = el('a', '2026 교육부 학교생활기록부 기재요령 (초등학교) 바로가기', {
    href: 'https://www.moe.go.kr/boardCnts/viewRenew.do?boardID=316&boardSeq=105372&lev=0&m=0302&opType=N&page=1&s=moe',
    target: '_blank',
    rel: 'noopener noreferrer'
  });
  moeLinkDiv.append(moeA);
  moeLinkDiv.append(el('p', '교육부 기재요령 원칙: "정확히 이해함", "성실히 참여함" 등 단정적·추측성 표현은 지양하고, 구체적 관찰 행동과 산출물 사실 위주로 기재합니다.', { style: 'margin-top: 4px; color: #1e3a8a; font-size: 0.9em;' }));
  w34Card.append(moeLinkDiv);

  const stuPicker34 = field(w34Card, '학생 선택', 'w34_student', '', 'select');
  option(stuPicker34, '', '학생을 선택해 주세요');
  api('students?class_id=' + encodeURIComponent(currentClassId)).then(stus => {
    stus.forEach(s => option(stuPicker34, s.id, s.number + '번 ' + s.name));
  }).catch(() => {});

  const draftOutDiv = el('div', null, { style: 'margin-top: 10px;' });
  w34Card.append(stuPicker34);
  w34Card.append(button('초안 생성 및 근거 앵커 확인', async () => {
    if (!stuPicker34.value) {
      notice('학생을 선택해 주세요.');
      return;
    }
    try {
      const draft = await api('school-record-draft?class_id=' + encodeURIComponent(currentClassId) + '&student_id=' + encodeURIComponent(stuPicker34.value) + '&subject=과학');
      draftOutDiv.replaceChildren();

      const dBox = el('div', null, { className: 'card' });
      dBox.append(el('h3', '기재 문안 초안 (교사 검토 및 승인 필요)'));
      const txtArea = field(dBox, '문안 편집 (추측성·단정적 수식어를 배제하고 사실 위주 작성)', 'draft_text', draft.draft_text, 'textarea');
      txtArea.rows = 4;

      if (draft.evidence_anchors && draft.evidence_anchors.length) {
        dBox.append(el('h4', '문장별 근거 앵커 및 추출 개념'));
        draft.evidence_anchors.forEach(a => {
          const aBox = el('div', null, { style: 'padding: 6px; margin: 4px 0; background: #fafafa; border-left: 2px solid #0056b3;' });
          aBox.append(el('p', '문장: ' + a.sentence));
          aBox.append(el('span', '추출 개념: ' + (a.extracted_concept || '-') + ' · 성취수준: ' + (a.level || '-') + ' · 원문 번호: ' + a.source_id, { className: 'muted' }));
          dBox.append(aBox);
        });
      }

      dBox.append(button('문안 승인 및 확정 저장', async () => {
        const res = await api('school-record-save', {
          class_id: currentClassId,
          student_id: stuPicker34.value,
          subject: '과학',
          draft_text: txtArea.value.trim(),
          evidence_anchors: draft.evidence_anchors,
          action: 'approve',
          is_approved: true
        });
        if (res.guideline_warnings && res.guideline_warnings.length) {
          notice('저장 완료 (기재요령 주의: ' + res.guideline_warnings.join(' ') + ')');
        } else {
          notice(res.message || '학교생활기록부 문안을 승인하여 확정 저장했습니다.');
        }
      }));

      dBox.append(button('임시 저장 (초안)', async () => {
        const res = await api('school-record-save', {
          class_id: currentClassId,
          student_id: stuPicker34.value,
          subject: '과학',
          draft_text: txtArea.value.trim(),
          evidence_anchors: draft.evidence_anchors,
          action: 'draft',
          is_approved: false
        });
        notice(res.message || '문안을 초안 상태로 임시 저장했습니다.');
      }, true));

      draftOutDiv.append(dBox);
    } catch (err) {
      showError(err);
    }
  }, true));
  w34Card.append(draftOutDiv);

  // ---------------------------------------------------------------------------
  // 7. W35: Education Office CSV Prototype Adapter
  // ---------------------------------------------------------------------------
  const w35Card = card(wrap, '교육청 CSV 내보내기(시험 중)');
  w35Card.append(el('p', '엑셀에서 열 수 있는 CSV 파일로 내보냅니다. 공식 나이스 직접 연동은 교육청 표준 확정 후 제공됩니다.', { className: 'muted' }));

  const csvPrevDiv = el('div');
  w35Card.append(csvPrevDiv);
  w35Card.append(button('CSV 미리보기 및 전체 다운로드', async () => {
    try {
      const prev = await api('education-office-csv-preview?class_id=' + encodeURIComponent(currentClassId));
      csvPrevDiv.replaceChildren();
      const pBox = el('div', null, { className: 'card' });
      pBox.append(el('p', '전체 학생 행: ' + prev.total_rows + '건 · 중복 행: ' + prev.duplicate_rows + '건'));
      pBox.append(el('p', prev.notice, { className: 'muted' }));

      pBox.append(button('전체 학생 CSV 다운로드 (UTF-8 BOM)', () => {
        window.location.href = '/api/essay/education-office-csv-download?class_id=' + encodeURIComponent(currentClassId);
      }));
      csvPrevDiv.append(pBox);
    } catch (err) {
      showError(err);
    }
  }, true));

  parent.append(wrap);
}

// Settings → 계정·데이터·백업 shows these two; the records view keeps growth and evidence tools.
function stage4AiProviderCard(parent) {
  // ---------------------------------------------------------------------------
  // 4. W27: AI Provider Selection & Boundary Isolation
  // ---------------------------------------------------------------------------
  const w27Card = card(parent, 'AI 연결 설정');
  helpNote(w27Card, '지원 제공자: OpenAI, Claude, Gemini. 각 키는 교사 계정별로 암호화 저장됩니다.', '키 추가·교체·삭제는 내 운영 설정에서 할 수 있고, 학교 전송 정책과 학생별 허용을 통과한 경우에만 요청을 보냅니다.');
  const provDiv = el('div');
  w27Card.append(provDiv);

  api('ai-providers').then(providers => {
    provDiv.replaceChildren();
    providers.forEach(p => {
      const box = el('div', null, { className: 'card', style: 'margin: 6px 0; padding: 10px;' });
      box.append(el('strong', p.name + ' '));
      const statusBadge = el('span', p.status === 'configured' ? '사용 가능' : '지원하지 않는 AI', {
        className: p.status === 'configured' ? 'badge badge-success' : 'badge badge-warning'
      });
      box.append(statusBadge);
      box.append(el('p', '분당 요청 수 제한: ' + p.rate_limit_rpm + ' · 활성화: ' + (p.is_active ? '예' : '아니오'), { className: 'muted' }));
      box.append(button('연결 시험', async () => {
        try {
          const res = await api('ai-provider-test?provider_id=' + encodeURIComponent(p.provider_id));
          notice(res.message);
        } catch (err) {
          showError(err);
        }
      }, true));
      provDiv.append(box);
    });
  }).catch(() => {});

}

function stage4RetentionCard(parent, currentClassId) {
  // ---------------------------------------------------------------------------
  // 8. W36: Conditional Retention & Deletion Policy (Dual Cryptographic Auth)
  // ---------------------------------------------------------------------------
  const w36Card = card(parent, '데이터 보유·삭제 정책 및 2인 승인 안전 삭제');
  w36Card.append(el('p', '개인정보보호 및 학사 기준에 따라 보존 기간을 설정하며, 삭제 시에는 반드시 관리자/동료 교사의 비밀번호 2차 승인이 요구됩니다. 불변 백업은 영구 보존됩니다.'));

  const retBox = el('div', null, { className: 'card' });
  const daysField = field(retBox, '보존 기간 (일)', 'ret_days', '365', 'number');
  const app2Field = field(retBox, '2차 승인 교사/관리자 ID', 'ret_app2', '');

  retBox.append(button('보유 정책 저장 (1차 제출)', async () => {
    try {
      const res = await api('retention-policy-save', {
        class_id: currentClassId,
        retention_days: Number(daysField.value),
        approver_2: app2Field.value.trim()
      });
      notice(res.message || '보유 정책 초안이 저장되었습니다.');
      await loadPolicy();
    } catch (err) {
      showError(err);
    }
  }));

  const polStatusDiv = el('div', null, { style: 'margin-top: 10px;' });
  retBox.append(polStatusDiv);

  async function loadPolicy() {
    try {
      const pol = await api('retention-policy?class_id=' + encodeURIComponent(currentClassId));
      polStatusDiv.replaceChildren();
      const statusText = pol.status === 'approved' ? '최종 승인 완료 (삭제 실행 가능)' : (pol.status === 'pending_second_approval' ? '2차 승인 대기 중' : '정책 미설정');
      polStatusDiv.append(el('p', '현재 정책 상태: ' + statusText + ' · 보존 기간: ' + (pol.retention_days || 365) + '일'));

      if (pol.status === 'pending_second_approval') {
        const confBox = el('div', null, { style: 'background: #fff8e1; padding: 10px; border-radius: 6px; margin: 8px 0;' });
        confBox.append(el('strong', '2차 승인자 확인 (비밀번호 인증)'));
        confBox.append(el('p', '지정된 2차 승인자(' + pol.approver_2 + ')의 계정으로 로그인 후 비밀번호를 입력하여 승인하세요.'));
        const pwField = field(confBox, '2차 승인자 비밀번호', 'app2_pw', '', 'password');
        confBox.append(button('정책 2차 승인', async () => {
          try {
            await api('retention-policy-confirm', {
              class_id: currentClassId,
              password: pwField.value
            });
            notice('정책 2차 승인이 완료되었습니다.');
            await loadPolicy();
          } catch (err) {
            showError(err);
          }
        }));
        polStatusDiv.append(confBox);
      }

      if (pol.status === 'approved') {
        const delBox = el('div', null, { style: 'background: #fdf2f2; padding: 10px; border-radius: 6px; margin: 8px 0;' });
        delBox.append(el('h4', '보존 기간 경과 데이터 안전 삭제 실행'));
        const prevDel = await api('retention-delete-preview?class_id=' + encodeURIComponent(currentClassId));
        delBox.append(el('p', '만료 기준 일시: ' + stamp(prevDel.cutoff_date)));
        delBox.append(el('p', `만료 대상: 답안 ${prevDel.expired_answers_count || 0}건 · 버전 ${prevDel.expired_versions_count || 0}건 · 미디어 ${prevDel.expired_media_count || 0}건 · 전사문 ${prevDel.expired_transcripts_count || 0}건 · 채점 ${prevDel.expired_gradings_count || 0}건 · AI 초안 ${prevDel.expired_ai_authoring_jobs_count || 0}건`));

        if (prevDel.details && prevDel.details.length) {
          delBox.append(el('h5', '삭제 대상 상세 목록 (미리보기):'));
          const tbl = el('table', null, { className: 'data-table', style: 'width: 100%; margin: 8px 0; font-size: 0.9em;' });
          tbl.append(el('tr', [
            el('th', '학생 번호/이름'),
            el('th', '과제명'),
            el('th', '버전/작성일시'),
            el('th', '연관 자료'),
            el('th', '채점 여부')
          ]));
          prevDel.details.forEach(d => {
            tbl.append(el('tr', [
              el('td', (d.student_number ? d.student_number + '번 ' : '') + d.student_name),
              el('td', d.assignment_title),
              el('td', 'v' + d.version_number + ' (' + stamp(d.saved_at) + ')'),
              el('td', `그림: ${d.media_count}건, 전사: ${d.transcript_count}건`),
              el('td', d.has_grading ? '채점됨 (' + (d.grading_info || '완료') + ')' : '미채점')
            ]));
          });
          delBox.append(tbl);
        } else {
          delBox.append(el('p', '현재 보존 기간을 초과한 만료 데이터가 없습니다.', { className: 'muted' }));
        }

        delBox.append(el('p', '알림: 불변 백업(backups/) 및 과제 스냅샷(essay_snapshots)은 삭제되지 않고 영구 보존됩니다.', { className: 'muted' }));

        const dualCheck = field(delBox, '2인 확인을 완료하였으며 만료 데이터 영구 삭제를 승인합니다.', 'dual_check', '', 'checkbox');
        const execPw = field(delBox, '2차 승인자 비밀번호 재확인', 'exec_pw', '', 'password');

        delBox.append(button('만료 데이터 안전 삭제 실행', async () => {
          if (!dualCheck.checked) {
            notice('삭제 확인 체크박스에 동의해 주세요.');
            return;
          }
          if (!execPw.value) {
            notice('2차 승인자의 비밀번호를 입력해 주세요.');
            return;
          }
          try {
            const res = await api('retention-delete-execute', {
              class_id: currentClassId,
              dual_confirmed: true,
              approver_2_id: pol.approver_2,
              approver_2_password: execPw.value
            });
            notice(res.message || '만료 데이터가 물리 삭제되었습니다.');
            if (res.pre_deletion_backup) {
              notice('삭제 직전 불변 백업 생성 완료: ' + res.pre_deletion_backup);
            }
            await loadPolicy();
          } catch (err) {
            showError(err);
          }
        }));
        polStatusDiv.append(delBox);
      }
    } catch (err) {
      polStatusDiv.textContent = '정책 정보를 불러오지 못했습니다.';
    }
  }
  loadPolicy();

  w36Card.append(retBox);

}

// -----------------------------------------------------------------------------
// Student Portfolio Viewer (W33)
// -----------------------------------------------------------------------------
async function studentPortfolioView(parent) {
  parent.replaceChildren();
  const box = card(parent, '나의 성장 포트폴리오');
  box.append(el('p', '내가 작성하고 고쳐 쓴 글의 발자취와 선생님의 따뜻한 격려를 모아봅니다. (비공개 교사 관찰 메모는 포함되지 않습니다.)', { className: 'muted' }));

  try {
    const rep = await api('portfolio');
    const wrap = el('div', null, { style: 'margin-top: 12px;' });
    wrap.append(el('h3', rep.student_name + '의 배움 성장 기록'));

    wrap.append(el('h4', '내가 쓴 답안 고쳐쓰기 이력'));
    if (rep.version_trajectories && rep.version_trajectories.length) {
      rep.version_trajectories.forEach(t => {
        const item = el('div', null, { className: 'card', style: 'padding: 10px; margin: 6px 0;' });
        item.append(el('strong', t.assignment_title + ' · ' + t.version + '번째 글'));
        item.append(el('p', t.excerpt, { style: 'margin: 6px 0;' }));
        if (t.evaluation.level && t.evaluation.level !== '미평가') {
          item.append(el('span', '평가: ' + t.evaluation.level, { className: 'badge badge-success' }));
        } else {
          item.append(el('span', '작성 중 (미평가)', { className: 'badge' }));
        }
        if (t.evaluation.feedback) {
          item.append(el('p', '선생님 피드백: ' + t.evaluation.feedback, { style: 'color: #0056b3; margin-top: 4px;' }));
        }
        wrap.append(item);
      });
    } else {
      wrap.append(el('p', '아직 제출된 답안이 없습니다.', { className: 'muted' }));
    }

    wrap.append(el('h4', '선생님의 배움 관찰 기록'));
    if (rep.public_observations && rep.public_observations.length) {
      rep.public_observations.forEach(o => {
        const oItem = el('div', null, { className: 'observation-item' });
        oItem.append(el('p', o.content));
        oItem.append(el('span', stamp(o.observed_at), { className: 'muted' }));
        wrap.append(oItem);
      });
    } else {
      wrap.append(el('p', '등록된 공개 관찰 기록이 아직 없습니다.', { className: 'muted' }));
    }

    box.append(wrap);
  } catch (err) {
    box.append(el('p', '포트폴리오를 불러오지 못했습니다: ' + err.message, { className: 'error' }));
  }
  box.append(button('과제 목록으로 돌아가기', () => render(), true));
}
