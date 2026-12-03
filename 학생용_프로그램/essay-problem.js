'use strict';
// The teacher's problem authoring screen ("문제"). Moved out of essay.js as it is (plan 5-3); it uses the helpers and shared
// state essay.js declares at top level, so it must load after essay.js (서버/essay_bundle_manifest.py).
async function problemView(parent) {
  drawGameContentReturnBanner(parent);
  const drafts=await api('drafts');
  const templates=await api('library?kind=rubric');
  const list=card(parent,'문제은행'),filterBar=el('div',null,{className:'problem-filters'});
  const topActions=el('div',null,{className:'problem-list-actions'});
  list.append(topActions);
  let currentFields=null;
  topActions.append(button('새 문제 만들기',()=>editor()));
  topActions.append(button('AI로 문항 초안 만들기', () => openAIAuthoringModal(parent, editor, () => (!editorBox.hidden&&currentFields)?{grade:currentFields.grade.value,subject:currentFields.subject.value}:{grade:'',subject:''}), true));
  if(drafts.length){
    const draftRow=el('div',null,{className:'problem-list-actions problem-draft-actions'});
    drafts.forEach(d=>draftRow.append(button('임시저장 불러오기 · '+(d.document.problem?.title||'제목 없음'),()=>editor({...d.document.problem,rubrics:d.document.rubrics,learning:d.document.learning}),true)));
    list.append(draftRow);
  }
  const search=field(filterBar,'제목·교과·학년·단원 검색','search');
  // Classification filters pick from the values the saved problems actually use.
  const gradeLabel=v=>(GRADE_OPTIONS.find(([k])=>k===v)||[v,v])[1];
  const gradeRank=v=>{const i=GRADE_OPTIONS.findIndex(([k])=>k===v);return i<0?GRADE_OPTIONS.length:i;};
  const subjectRank=v=>{const i=SUBJECT_OPTIONS.indexOf(v);return i<0?SUBJECT_OPTIONS.length:i;};
  const usedValues=key=>[...new Set(problems.map(p=>String(p[key]??'')).filter(Boolean))];
  const gradeFilter=field(filterBar,'학년 분류','gradeFilter','','select'),subjectFilter=field(filterBar,'교과 분류','subjectFilter','','select'),unitFilter=field(filterBar,'단원 분류','unitFilter');
  option(gradeFilter,'','전체');usedValues('grade').sort((x,y)=>gradeRank(x)-gradeRank(y)||x.localeCompare(y,'ko')).forEach(v=>option(gradeFilter,v,gradeLabel(v)));
  option(subjectFilter,'','전체');usedValues('subject').sort((x,y)=>subjectRank(x)-subjectRank(y)||x.localeCompare(y,'ko')).forEach(v=>option(subjectFilter,v,v));
  list.append(filterBar);
  const results=el('div',null,{className:'problem-results'}); list.append(results);
  const draw=()=>{results.replaceChildren();problems.filter(p=>[p.title,p.subject,p.grade,p.unit].join(' ').includes(search.value)&&(!gradeFilter.value||String(p.grade)===gradeFilter.value)&&p.subject.includes(subjectFilter.value)&&String(p.unit||'').includes(unitFilter.value)).forEach(p=>{
    const row=el('div',null,{className:'card problem-row'}),main=el('div',null,{className:'problem-row-main'});
    main.append(el('strong',p.title),el('p',[p.subject,p.grade?p.grade+'학년':'',p.unit].filter(Boolean).join(' · '),{className:'muted'}));
    const actions=el('div',null,{className:'problem-row-actions'});
    actions.append(button('수정',()=>editor(p),true),button('과제로 내기',()=>{assignPreset={problemId:p.id};return render('assignments');},true));
    const archive=button('보관',async()=>{if(!await appConfirm('문제를 문제은행에서 보관할까요? 기존 배포·답안은 유지됩니다.',{okLabel:'보관'}))return;await api('problem-archive',{problem_id:p.id});await refresh();await render('problems');},true);
    archive.className+=' danger-action';actions.append(archive);
    add(row,main,actions);results.append(row);
  });};
  search.oninput=gradeFilter.oninput=subjectFilter.oninput=unitFilter.oninput=draw;draw();
  // Archived problems load once, the first time the fold opens, and never add a second card.
  const archiveFold=el('details',null,{className:'problem-archive-fold'});
  archiveFold.append(el('summary','보관된 문제·이전 버전'));
  const archiveBody=el('div',null,{className:'problem-archive-body'});archiveFold.append(archiveBody);
  let archiveLoaded=false,archiveLoading=false;
  archiveFold.ontoggle=()=>{
    if(!archiveFold.open||archiveLoaded||archiveLoading)return;
    archiveLoading=true;
    Promise.resolve().then(async()=>{
      const old=await api('archived-problems');
      archiveBody.replaceChildren();
      if(!old.length)empty(archiveBody,'보관된 문제가 없습니다.');
      old.forEach(p=>add(archiveBody,el('p',p.title+' · 버전 '+p.version),button('복원',async()=>{await api('problem-archive',{problem_id:p.id,restore:true});await refresh();await render('problems');},true)));
      archiveLoaded=true;
    }).catch(showError).finally(()=>{archiveLoading=false;});
  };
  list.append(archiveFold);
  const editorBox=card(parent,'문제 출제');editorBox.className+=' problem-editor-card';editorBox.hidden=true;
  function fold(parent,title,open=false){
    const details=el('details',null,{className:'problem-fold'});details.open=!!open;
    details.append(el('summary',title));
    const body=el('div',null,{className:'problem-fold-body'});details.append(body);parent.append(details);
    return body;
  }
  function editor(p={}) {
    editorBox.hidden=false;
    const head=el('div',null,{className:'problem-editor-head'});
    head.append(el('h2',p.id?'문제 수정 (배포 기록 유지)':'새 문제'),button('닫기',()=>{editorBox.hidden=true;editorBox.replaceChildren();currentFields=null;},true));
    editorBox.replaceChildren(head);
    const fields={};currentFields=fields;
    // 1. Basic information.
    fields.title=field(editorBox,'제목','title',p.title||'');
    fields.grade=field(editorBox,'학년','grade','','select');
    option(fields.grade,'','선택 안 함');GRADE_OPTIONS.forEach(([v,label])=>option(fields.grade,v,label));
    const savedGrade=p.grade===undefined||p.grade===null?'':String(p.grade);
    if(savedGrade&&!GRADE_OPTIONS.some(([v])=>v===savedGrade))option(fields.grade,savedGrade,savedGrade);
    fields.grade.value=savedGrade;
    fields.subject=field(editorBox,'교과 (목록에서 고르거나 직접 입력)','subject',p.subject||'');
    const subjectListId='problem-subject-options';
    fields.subject.setAttribute('list',subjectListId);
    const subjectList=el('datalist',null,{id:subjectListId});SUBJECT_OPTIONS.forEach(s=>subjectList.append(el('option',null,{value:s})));editorBox.append(subjectList);
    fields.unit=field(editorBox,'단원','unit',p.unit||'');
    // 2. Question type and points (the type box holds the points field).
    fields.question_type=field(editorBox,'문항 유형','question_type','','select');
    [['essay','서술형·논술형 (기본)'],['true_false','진위형 (O/X)'],['multiple_choice','선다형 (단일 선택)'],['matching','연결형'],['ordering','배열형'],['short_answer','단답형'],['fill_in_blank','괄호형 빈칸']].forEach(([v,label])=>option(fields.question_type,v,label));
    fields.question_type.value=p.question_type||'essay';

    const qtypeBox=el('div',null,{className:'qtype-config-box'});
    editorBox.append(qtypeBox);
    let currentConfig = (typeof p.question_config === 'string' ? JSON.parse(p.question_config || '{}') : p.question_config) || {};

    function drawQTypeEditor() {
      const type = fields.question_type.value;
      qtypeBox.replaceChildren();
      if (type === 'essay') {
        qtypeBox.hidden = true;
        return;
      }
      qtypeBox.hidden = false;
      const defaultScore = (type === 'matching' ? ((currentConfig.pairs?.length || 2) * (currentConfig.points_per_pair || 2)) : 5);
      const initialPoints = Number(currentConfig.max_score ?? currentConfig.points ?? defaultScore);
      currentConfig.max_score = initialPoints;
      currentConfig.points = initialPoints;
      const pointsField = field(qtypeBox, '문항 배점 (점)', 'q_points', initialPoints, 'number');
      pointsField.min = 1; pointsField.max = 1000;
      pointsField.oninput = () => {
        const val = Number(pointsField.value);
        currentConfig.points = val;
        currentConfig.max_score = val;
      };

      if (type === 'true_false') {
        const sel = field(qtypeBox, '정답', 'q_tf_ans', '', 'select');
        option(sel, 'true', '참 (O)');
        option(sel, 'false', '거짓 (X)');
        sel.value = currentConfig.correct_answer === false ? 'false' : 'true';
        sel.onchange = () => { currentConfig.correct_answer = sel.value === 'true'; };
        currentConfig.correct_answer = sel.value === 'true';
        const exp = field(qtypeBox, '해설 (선택)', 'q_tf_exp', currentConfig.explanation || '', 'textarea');
        exp.oninput = () => { currentConfig.explanation = exp.value; };
      } else if (type === 'multiple_choice') {
        qtypeBox.append(el('p', '보기를 2~6개 작성하고 정답을 하나 선택하세요.', {className: 'muted'}));
        const optList = el('div');
        qtypeBox.append(optList);
        currentConfig.options = Array.isArray(currentConfig.options) && currentConfig.options.length ? currentConfig.options : [
          {id: 'opt_1', text: '보기 1'}, {id: 'opt_2', text: '보기 2'}
        ];
        if (!currentConfig.correct_option_id && currentConfig.options.length) {
          currentConfig.correct_option_id = currentConfig.options[0].id;
        }
        function drawOpts() {
          optList.replaceChildren();
          currentConfig.options.forEach((opt, idx) => {
            const row = el('div', null, {className: 'qtype-choice-item'});
            const rdo = el('input', null, {type: 'radio', name: 'correct_opt'});
            rdo.checked = opt.id === currentConfig.correct_option_id;
            rdo.onchange = () => { currentConfig.correct_option_id = opt.id; };
            const txt = el('input', null, {type: 'text', value: opt.text || ''});
            txt.placeholder = '보기 ' + (idx + 1);
            txt.oninput = () => { opt.text = txt.value; };
            add(row, rdo, el('span', '정답'), txt);
            if (currentConfig.options.length > 2) {
              row.append(button('삭제', () => {
                currentConfig.options.splice(idx, 1);
                if (currentConfig.correct_option_id === opt.id) {
                  currentConfig.correct_option_id = currentConfig.options[0]?.id;
                }
                drawOpts();
              }, true));
            }
            optList.append(row);
          });
        }
        drawOpts();
        if (currentConfig.options.length < 6) {
          qtypeBox.append(button('보기 추가', () => {
            if (currentConfig.options.length >= 6) return;
            const newId = 'opt_' + (currentConfig.options.length + 1) + '_' + Math.random().toString(36).slice(2, 6);
            currentConfig.options.push({id: newId, text: ''});
            drawOpts();
          }, true));
        }
      } else if (type === 'matching') {
        qtypeBox.append(el('p', '왼쪽 항목과 오른쪽 항목의 정답 연결 쌍을 작성하세요 (2~8개).', {className: 'muted'}));
        const pairList = el('div');
        qtypeBox.append(pairList);
        if (currentConfig.left_items && currentConfig.right_items && Array.isArray(currentConfig.pairs) && currentConfig.pairs[0]?.left_id) {
          const lMap = Object.fromEntries(currentConfig.left_items.map(it => [it.id, it.text]));
          const rMap = Object.fromEntries(currentConfig.right_items.map(it => [it.id, it.text]));
          currentConfig.pairs = currentConfig.pairs.map(p => ({
            left_text: lMap[p.left_id] || p.left_id,
            right_text: rMap[p.right_id] || p.right_id
          }));
        }
        currentConfig.pairs = Array.isArray(currentConfig.pairs) && currentConfig.pairs.length ? currentConfig.pairs : [
          {left_text: '항목 1', right_text: '설명 1'}, {left_text: '항목 2', right_text: '설명 2'}
        ];
        function drawPairs() {
          pairList.replaceChildren();
          currentConfig.pairs.forEach((pair, idx) => {
            const row = el('div', null, {className: 'qtype-pair-item'});
            const leftInput = el('input', null, {type: 'text', value: pair.left_text || ''});
            leftInput.placeholder = '왼쪽 항목 ' + (idx + 1);
            leftInput.oninput = () => { pair.left_text = leftInput.value; };
            const rightInput = el('input', null, {type: 'text', value: pair.right_text || ''});
            rightInput.placeholder = '오른쪽 연결 항목 ' + (idx + 1);
            rightInput.oninput = () => { pair.right_text = rightInput.value; };
            add(row, leftInput, el('span', '↔'), rightInput);
            if (currentConfig.pairs.length > 2) {
              row.append(button('삭제', () => {
                currentConfig.pairs.splice(idx, 1);
                drawPairs();
              }, true));
            }
            pairList.append(row);
          });
        }
        drawPairs();
        if (currentConfig.pairs.length < 8) {
          qtypeBox.append(button('연결 쌍 추가', () => {
            if (currentConfig.pairs.length >= 8) return;
            currentConfig.pairs.push({left_text: '', right_text: ''});
            drawPairs();
          }, true));
        }
      } else if (type === 'ordering') {
        qtypeBox.append(el('p', '올바른 순서대로 항목을 나열하세요 (2~8개). 학생에게는 섞여서 출제됩니다.', {className: 'muted'}));
        const orderList = el('div');
        qtypeBox.append(orderList);
        currentConfig.items = Array.isArray(currentConfig.items) && currentConfig.items.length ? currentConfig.items : [
          {text: '첫 번째 단계'}, {text: '두 번째 단계'}
        ];
        function drawOrders() {
          orderList.replaceChildren();
          currentConfig.items.forEach((item, idx) => {
            const row = el('div', null, {className: 'qtype-order-item'});
            add(row, el('strong', (idx + 1) + '. '));
            const txt = el('input', null, {type: 'text', value: item.text || ''});
            txt.placeholder = '항목 ' + (idx + 1);
            txt.oninput = () => { item.text = txt.value; };
            row.append(txt);
            if (idx > 0) row.append(button('▲', () => { [currentConfig.items[idx-1], currentConfig.items[idx]] = [currentConfig.items[idx], currentConfig.items[idx-1]]; drawOrders(); }, true));
            if (idx < currentConfig.items.length - 1) row.append(button('▼', () => { [currentConfig.items[idx], currentConfig.items[idx+1]] = [currentConfig.items[idx+1], currentConfig.items[idx]]; drawOrders(); }, true));
            if (currentConfig.items.length > 2) row.append(button('삭제', () => { currentConfig.items.splice(idx, 1); drawOrders(); }, true));
            orderList.append(row);
          });
        }
        drawOrders();
        if (currentConfig.items.length < 8) {
          qtypeBox.append(button('항목 추가', () => {
            if (currentConfig.items.length >= 8) return;
            currentConfig.items.push({text: ''});
            drawOrders();
          }, true));
        }
      } else if (type === 'short_answer') {
        const can = field(qtypeBox, '기준 정답 (필수)', 'q_canonical', currentConfig.canonical_answer || '', 'text');
        can.oninput = () => { currentConfig.canonical_answer = can.value; };
        const acc = field(qtypeBox, '추가 인정 답안 (줄바꿈으로 구분)', 'q_acceptable', (currentConfig.acceptable_answers || []).join('\n'), 'textarea');
        acc.oninput = () => { currentConfig.acceptable_answers = acc.value.split('\n').map(s=>s.trim()).filter(Boolean); };
        const cs = field(qtypeBox, '영문 대소문자 구분', 'q_case', '', 'checkbox');
        cs.checked = currentConfig.case_sensitive === true;
        cs.onchange = () => { currentConfig.case_sensitive = cs.checked; };
      } else if (type === 'fill_in_blank') {
        qtypeBox.append(el('p', '문제 내용 본문에 (      ) 또는 [[blank:b1]] 형태로 빈칸을 넣으세요.', {className: 'muted'}));
        qtypeBox.append(button('본문에 빈칸 (      ) 삽입', () => {
          const bodyEl = fields.body;
          if (bodyEl) {
            const blankText = '(      )';
            const start = bodyEl.selectionStart ?? bodyEl.value.length;
            const end = bodyEl.selectionEnd ?? bodyEl.value.length;
            const val = bodyEl.value;
            bodyEl.value = val.substring(0, start) + blankText + val.substring(end);
            bodyEl.selectionStart = bodyEl.selectionEnd = start + blankText.length;
            bodyEl.focus();
            if (typeof Event !== 'undefined' && typeof bodyEl.dispatchEvent === 'function') {
              try { bodyEl.dispatchEvent(new Event('input')); } catch(e) {}
            }
          }
        }, true));
        const blankList = el('div');
        qtypeBox.append(blankList);
        currentConfig.blanks = Array.isArray(currentConfig.blanks) && currentConfig.blanks.length ? currentConfig.blanks : [
          {id: 'b1', canonical_answer: '', acceptable_answers: [], points: 5}
        ];
        function drawBlanks() {
          blankList.replaceChildren();
          currentConfig.blanks.forEach((b, idx) => {
            const row = el('div', null, {className: 'qtype-blank-item'});
            add(row, el('strong', '빈칸 ' + (idx + 1) + ' (' + (b.id || ('b' + (idx + 1))) + ')'));
            const can = el('input', null, {type: 'text', value: b.canonical_answer || ''});
            can.placeholder = '기준 정답';
            can.oninput = () => { b.canonical_answer = can.value; };
            const acc = el('input', null, {type: 'text', value: (b.acceptable_answers || []).join(', ')});
            acc.placeholder = '추가 인정(쉼표 구분)';
            acc.oninput = () => { b.acceptable_answers = acc.value.split(',').map(s=>s.trim()).filter(Boolean); };
            const pts = el('input', null, {type: 'number', value: b.points ?? 5});
            if (pts.style) pts.style.width = '70px'; pts.min = 1; pts.max = 1000;
            pts.oninput = () => { b.points = Number(pts.value); };
            add(row, can, acc, pts, el('span', '점'));
            if (currentConfig.blanks.length > 1) {
              row.append(button('삭제', () => { currentConfig.blanks.splice(idx, 1); drawBlanks(); }, true));
            }
            blankList.append(row);
          });
        }
        drawBlanks();
        if (currentConfig.blanks.length < 10) {
          qtypeBox.append(button('빈칸 추가', () => {
            if (currentConfig.blanks.length >= 10) return;
            const newId = 'b' + (currentConfig.blanks.length + 1);
            currentConfig.blanks.push({id: newId, canonical_answer: '', acceptable_answers: [], points: 5});
            drawBlanks();
          }, true));
        }
      }
    }
    fields.question_type.onchange = () => { drawQTypeEditor(); };
    drawQTypeEditor();

    // 3. Question body, then the folded extras.
    fields.body=field(editorBox,'문제 내용','body',p.body||'','textarea');
    const answerBody=fold(editorBox,'답안·힌트·메모',!!(p.model_answer||p.hint||p.teacher_memo));
    fields.model_answer=field(answerBody,'모범 답안 (교사만 열람)','model_answer',p.model_answer||'','textarea');
    fields.hint=field(answerBody,'학생용 힌트 (입력하면 공개)','hint',p.hint||'','textarea');
    fields.show_hint=field(answerBody,'학생에게 힌트 공개','show_hint','', 'checkbox');fields.show_hint.checked=p.show_hint!==false&&p.show_hint!==0;
    fields.teacher_memo=field(answerBody,'교사용 메모 (학생 비공개)','teacher_memo',p.teacher_memo||'','textarea');
    const moreBody=fold(editorBox,'더 많은 설정',!!p.char_limit||(!!p.evaluation_mode&&p.evaluation_mode!=='score'));
    fields.char_limit=field(moreBody,'글자 수 제한 (비우면 제한 없음)','char_limit',p.char_limit||'', 'number');fields.char_limit.min=1;fields.char_limit.max=50000;
    fields.evaluation_mode=field(moreBody,'평가 방식','evaluation_mode','','select');
    [['score','점수형'],['level','수준형'],['feedback','서술 피드백형']].forEach(([v,label])=>option(fields.evaluation_mode,v,label));
    fields.evaluation_mode.value=p.evaluation_mode||'score';

    const learning=typeof learningEditor==='function'?learningEditor(editorBox,p,()=>fields.subject.value):null;
    const rubricBox=el('div');editorBox.append(el('h3','평가 기준'),rubricBox);
    const rubricFields=[];
    function rubric(r={}) {
      const row=el('div',null,{className:'card'});
      const label=field(row,'평가 요소','label',r.label||''),score=field(row,'최고점','score',r.max_score??4,'number'),description=field(row,'교사용 판단 근거·수준별 안내','description',r.description||'','textarea');
      const studentDescription=field(row,'학생용 쉬운 기준 (정답을 직접 알려주지 않기)','student_description',r.student_description||'','textarea');
      if(learning)learning.bind(studentDescription);else studentDescription.parentElement.hidden=true;
      score.min=0;score.max=1000;score.step=1;
      const guide=field(row,'수준별 판단 근거 (예: 0:근거 없음, 한 줄에 한 점수)','guide',Object.entries(typeof r.level_guide==='string'?JSON.parse(r.level_guide):r.level_guide||{}).map(([k,v])=>k+':'+v).join('\n'),'textarea');
      const item={label,score,description,guide,studentDescription};rubricFields.push(item);
      row.append(button('항목 제거',()=>{rubricFields.splice(rubricFields.indexOf(item),1);row.remove();learning?.invalidate();},true));rubricBox.append(row);
    }
    (p.rubrics?.length?p.rubrics:[{}]).forEach(rubric);
    editorBox.append(button('평가 항목 추가',()=>{rubric();learning?.invalidate();},true));
    const toolsBody=fold(editorBox,'기준 불러오기·저장');
    const template=field(toolsBody,'평가 기준 템플릿','template','','select');option(template,'','선택하세요');templates.forEach(t=>option(template,t.id,t.title));
    toolsBody.append(button('템플릿 적용',()=>{const selected=templates.find(t=>t.id===template.value);if(!selected)return;rubricFields.splice(0);rubricBox.replaceChildren();selected.document.rubrics.forEach(rubric);if(selected.document.evaluation_mode)fields.evaluation_mode.value=selected.document.evaluation_mode;learning?.invalidate();},true));
    if(learning){const stages=field(toolsBody,'단계별 기준 예시','rubricStages','','select');option(stages,'3','3단계 · 0~2점');option(stages,'4','4단계 · 0~3점');
      toolsBody.append(button('단계별 예시 적용',async()=>{if(!learning.enabled())throw Error('학생용 쉬운 기준 사용을 먼저 선택해 주세요.');if(!await appConfirm('작성 중인 평가 항목을 단계별 예시로 바꿀까요? 저장된 과제는 유지됩니다.',{okLabel:'바꾸기'}))return;
        const count=Number(stages.value),guide=count===3?{'0':'확인할 수 있는 근거가 아직 없음','1':'근거 또는 설명 중 일부를 확인함','2':'근거와 설명의 연결을 확인함'}:{'0':'확인할 수 있는 근거가 아직 없음','1':'근거를 제시함','2':'근거와 설명을 연결함','3':'근거와 설명의 연결이 분명하고 한계도 살펴봄'};
        rubricFields.splice(0);rubricBox.replaceChildren();rubric({label:'근거로 설명하기',description:'수업 목표에 맞는 관찰 가능한 판단 근거로 수정하세요.',student_description:'내가 살펴본 것과 내 생각을 연결해 설명해 보아요.',max_score:count-1,level_guide:guide});fields.evaluation_mode.value='score';learning.invalidate();
      },true));}
    const templateName=field(toolsBody,'템플릿 이름','templateName');
    toolsBody.append(button('현재 기준을 템플릿으로 저장',async()=>{const d=document();await api('library-save',{kind:'rubric',title:templateName.value,document:{rubrics:d.rubrics,evaluation_mode:d.problem.evaluation_mode}});notice('템플릿을 저장했습니다. 다시 열면 선택할 수 있습니다.');},true));
    // New problems queue their attachments; they upload right after the first save returns an id.
    const pendingAttachments=typeof attachmentEditor==='function'?attachmentEditor(editorBox,p):null;
    function document(){
      const problem=Object.fromEntries(Object.entries(fields).map(([k,e])=>[k,e.value]));
      if(p.id)problem.id=p.id;
      problem.show_hint=fields.show_hint.checked;
      problem.char_limit=fields.char_limit.value?Number(fields.char_limit.value):null;
      problem.question_type=fields.question_type.value;
      let targetMaxScore = Number(currentConfig.max_score ?? currentConfig.points ?? 5);
      if (problem.question_type !== 'essay') {
        const qConfigToSave = { ...currentConfig };
        if (problem.question_type === 'matching') {
          const rawPairs = currentConfig.pairs || [];
          const synthLeft = [];
          const synthRight = [];
          const synthPairs = [];
          rawPairs.forEach((pair) => {
            const lid = 'ml_' + Math.random().toString(36).slice(2, 10);
            const rid = 'mr_' + Math.random().toString(36).slice(2, 10);
            synthLeft.push({id: lid, text: String(pair.left_text || pair.left || '').trim()});
            synthRight.push({id: rid, text: String(pair.right_text || pair.right || '').trim()});
            synthPairs.push({left_id: lid, right_id: rid});
          });
          const pairCount = Math.max(1, synthPairs.length);
          const pts = Math.max(1, Math.floor(targetMaxScore / pairCount) || 1);
          const totalPairPoints = pts * pairCount;
          targetMaxScore = Math.max(targetMaxScore, totalPairPoints);
          qConfigToSave.left_items = synthLeft;
          qConfigToSave.right_items = synthRight;
          qConfigToSave.pairs = synthPairs;
          qConfigToSave.points_per_pair = pts;
          qConfigToSave.max_score = targetMaxScore;
          qConfigToSave.points = targetMaxScore;
        } else if (problem.question_type === 'fill_in_blank') {
          let bIdx = 0;
          const blanks = (currentConfig.blanks || []).map(b => ({ ...b }));
          problem.body = (fields.body.value || '').replace(/\([ _\s]{2,}\)|（[ _\s]{2,}）|\(\s*\)/g, () => {
            const bid = blanks[bIdx]?.id || ('b' + (bIdx + 1));
            bIdx++;
            return `[[blank:${bid}]]`;
          });
          fields.body.value = problem.body;
          const totalBlankScore = blanks.reduce((acc, b) => acc + Number(b.max_score || b.points || 2), 0);
          targetMaxScore = Number(currentConfig.max_score || totalBlankScore);
          qConfigToSave.blanks = blanks;
          qConfigToSave.max_score = targetMaxScore;
          qConfigToSave.points = targetMaxScore;
        } else if (problem.question_type === 'short_answer') {
          qConfigToSave.case_sensitive = currentConfig.case_sensitive === true;
          qConfigToSave.max_score = targetMaxScore;
          qConfigToSave.points = targetMaxScore;
        } else {
          qConfigToSave.max_score = targetMaxScore;
          qConfigToSave.points = targetMaxScore;
        }
        problem.question_config = qConfigToSave;
      }
      let rubricsToSave = rubricFields.map(r=>({label:r.label.value,max_score:Number(r.score.value),description:r.description.value,student_description:learning?.enabled()?r.studentDescription.value:'',level_guide:Object.fromEntries(r.guide.value.split('\n').filter(Boolean).map(line=>{const index=line.indexOf(':');if(index<1)throw new Error('수준 기준은 점수:설명 형식으로 입력해 주세요.');return [line.slice(0,index).trim(),line.slice(index+1).trim()];}))}));
      if (problem.question_type !== 'essay' && (!rubricsToSave.length || (rubricsToSave.length === 1 && !rubricsToSave[0].label))) {
        rubricsToSave = [{
          label: '문항 배점',
          max_score: targetMaxScore,
          description: '문항 유형별 자동 채점 배점',
          student_description: '문항 배점',
          level_guide: {}
        }];
      }
      const data={problem,rubrics:rubricsToSave};
      const spec=learning?.document();if(spec)data.learning=spec;
      return data;
    }
    async function draft(){await api('problem-draft',{key:p.id||'new',document:document()});notice('문제 초안을 서버에 저장했습니다.');}
    const saveRow=el('div',null,{className:'problem-save-row'});
    const more=el('details',null,{className:'problem-more-actions'});more.append(el('summary','더보기'));
    const moreBody2=el('div',null,{className:'problem-more-body'});more.append(moreBody2);
    add(moreBody2,button('임시 저장',draft,true),button('미리보기',()=>{notice(fields.body.value+'\n총점: '+rubricFields.reduce((n,r)=>n+Number(r.score.value),0)+(learning?.enabled()?'\n학생용 기준:\n'+rubricFields.map(r=>r.studentDescription.value).join('\n'):''));},true),button('새 문제로 복제',async()=>save(null),true));
    add(saveRow,button('문제 저장',async()=>save(p.id)),button('저장 후 과제 내기',async()=>{const saved=await save(p.id);if(saved){assignPreset={problemId:typeof saved==='string'?saved:''};await render('assignments');}},true),more);
    editorBox.append(saveRow);
    editorBox.scrollIntoView?.({block:'start'});
    fields.title.focus?.();
    async function save(id) {
      notice('');
      const data=document();if(id)data.problem.id=id;else delete data.problem.id;
      if(!id&&p.id)data.clone_from=p.id;
      const queued=!id&&!p.id&&pendingAttachments?pendingAttachments.files():[];
      const saved=await api('problem',data);
      let attachProblem='';
      if(queued.length){
        if(!saved||!saved.id)attachProblem='저장 응답에 문제 번호가 없어 첨부를 올리지 못했습니다. 문제를 다시 열어 첨부해 주세요.';
        else for(const item of queued){
          try{await api('attachment-add',{problem_id:saved.id,name:item.name,mime:item.mime,base64:item.base64});}
          catch(error){attachProblem='첨부 올리기에 실패했습니다('+item.name+'): '+(error.message||error)+' 문제는 저장했으니 다시 열어 첨부해 주세요.';break;}
        }
      }
      await refresh();await render('problems');
      if(attachProblem){showError(new Error('문제는 저장했습니다. '+attachProblem));return false;}
      notice('문제를 저장했습니다. 이미 배포된 문제와 평가 기준은 유지됩니다.');
      // Saving an existing problem stores a new version under a new id, so prefer the server's id.
      return saved?.id||id||true;
    }
  }
  if(typeof problemShareSections==='function')await problemShareSections(parent);
}
