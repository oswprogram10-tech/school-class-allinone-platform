'use strict';
// The student's answer screen. Moved out of essay.js as it is (plan 5-3); it uses the helpers and shared
// state essay.js declares at top level, so it must load after essay.js (서버/essay_bundle_manifest.py).
async function studentAnswer(parent,id,options={}) {
  await leaveCurrentView({keepCleanup:true});
  const editorToken=id+':'+Date.now()+':'+Math.random();
  activeAnswerEditor=editorToken;
  let detail=null,fromOffline=options.offline===true;
  if(fromOffline){
    if(typeof EssayOffline==='undefined'||!EssayOffline.ready())throw Error('이 기기에서 오프라인 보관본을 열 수 없습니다. 다시 로그인해 주세요.');
    detail=await EssayOffline.getSnapshot(id);
    if(!detail)throw Error('이 과제의 오프라인 보관본이 없거나 만료되었습니다. 온라인에 연결해 다시 열어 주세요.');
  }else{
    try{detail=await api('detail?assignment_id='+id);}
    catch(error){
      const canFallback=!(error?.status&&error.status<500)&&typeof EssayOffline!=='undefined'&&EssayOffline.ready();
      if(canFallback){try{detail=await EssayOffline.getSnapshot(id);}catch{detail=null;}}
      if(!detail)throw error;
      fromOffline=true;
    }
  }
  parent.replaceChildren();
  setNavContext('내 수업','과제 풀기');
  renderPrimaryNav();
  const context=el('div',null,{className:'page-context student-context'});
  context.append(el('span',navContext.group),el('span','/',{className:'context-separator'}),el('strong',navContext.label));
  parent.append(context);
  if(fromOffline){
    const offlineBar=el('div',null,{className:'student-offline-bar'});
    const offlineText=el('p','오프라인 보관본입니다 · '+stamp(detail.savedAt)+' 저장. 온라인에 연결하면 최신 문제·마감을 다시 확인하세요. 첨부 파일·미디어·제출 이력은 보관본에 포함되지 않습니다.',{className:'muted'});
    offlineText.setAttribute('role','status');
    const deleteSnapshot=button('이 기기의 오프라인 보관본 삭제',async()=>{if(!await appConfirm('서버의 문제와 답안은 유지됩니다. 이 기기에 저장한 오프라인 보관본만 삭제할까요?',{okLabel:'삭제',danger:true}))return;await EssayOffline.removeSnapshot(id);offlineText.textContent='이 기기의 오프라인 보관본을 삭제했습니다. 서버의 문제·답안은 유지됩니다.';deleteSnapshot.disabled=true;},true);
    add(offlineBar,offlineText,deleteSnapshot);
    const offlineAttachments=Array.isArray(options.attachments)?options.attachments:[];
    if(offlineAttachments.length){
      const attachmentBox=el('div',null,{className:'student-course-attachments'});
      attachmentBox.append(el('p','문제 첨부',{className:'muted'}));
      offlineAttachments.forEach(file=>{
        if(!file.stored){attachmentBox.append(el('p','첨부 미포함 · '+(file.name||'첨부')+' · '+(file.reason||'용량 또는 다운로드 제한'),{className:'muted'}));return;}
        attachmentBox.append(button('첨부 열기 · '+(file.name||'첨부'),async()=>{
          try{
            const data=await EssayOffline.getFile(file.attachment_id,file.sha256,file.name);
            if(!data)throw Error('첨부가 기기에 없거나 만료되었습니다.');
            const url=URL.createObjectURL(new Blob([data.bytes],{type:data.mime}));
            const opened=window.open(url,'_blank','noopener');
            if(!opened)throw Error('새 창을 열 수 없습니다. 팝업 차단을 확인해 주세요.');
            setTimeout(()=>URL.revokeObjectURL(url),60000);
          }catch(error){showError(error);}
        },true));
      });
      offlineBar.append(attachmentBox);
    }
    parent.append(offlineBar);
  }else if(typeof EssayOffline!=='undefined'&&EssayOffline.ready()){
    EssayOffline.cache(detail,id).catch(()=>{});
  }
  const box=card(parent,detail.problem.title);
  const stepBar=el('div',null,{className:'student-step-bar',role:'list',ariaLabel:'학습 진행 단계'});
  const stepNodes=['1. 문제 읽기','2. 내 생각 쓰기','3. 제출 완료','4. 피드백·성찰'].map(label=>{
    const item=el('div',null,{className:'step-item',role:'listitem'});
    const match=/^(\d+)\.\s*(.*)$/.exec(label);
    if(match)item.append(el('span',match[1],{className:'step-index'}),el('span','.',{className:'step-dot'}),el('span',' '+match[2],{className:'step-label'}));
    else item.append(el('span',label,{className:'step-label'}));
    stepBar.append(item);
    return item;
  });
  let isSubmitted=['submitted','resubmission_complete'].includes(detail.answer?.submission_status);
  function updateStepBar( currentText=detail.version?.body||'' ){
    const activeStep=detail.result?4:isSubmitted?3:String(currentText).trim().length>0?2:1;
    stepNodes.forEach((node,idx)=>{
      const stepNum=idx+1;
      node.className=stepNum<activeStep?'step-item is-done':stepNum===activeStep?'step-item is-current':'step-item';
      node.ariaCurrent=stepNum===activeStep?'step':'false';
    });
  }
  updateStepBar();
  const qType=detail.problem.question_type||'essay';
  const qConfig=detail.problem.question_config||{};
  const displayBody=qType==='fill_in_blank'?(detail.problem.body||'').replace(/\[\[blank:[^\]]+\]\]/g,'(      )'):detail.problem.body;
  add(box,stepBar,el('p',detail.problem.subject+' · '+status(detail.answer?.submission_status)),el('p',displayBody));
  if(typeof renderSupportProfileBanner==='function')api('support-profile').then(sp=>renderSupportProfileBanner(box,sp)).catch(()=>{});
  if(typeof renderLearningCriteria==='function')renderLearningCriteria(box,detail.problem);
  if(detail.problem.hint){const hint=el('details');add(hint,el('summary','힌트 보기'),el('p',detail.problem.hint));box.append(hint);}
  if(typeof renderAttachments==='function')renderAttachments(box,detail.problem.attachments||[],id,detail.problem.id);
  if(typeof renderWritingScaffold==='function')renderWritingScaffold(box,detail.problem,id);
  let pendingMedia=(detail.version?.media||[]).map(m=>m.id),mediaDirty=false,voiceCard=null;
  const editable=!['submitted','resubmission_complete'].includes(detail.answer?.submission_status);
  const hasMultimodal=editable&&qType==='essay'&&(typeof renderTouchCanvas==='function'||typeof renderVoiceInputComponent==='function'||typeof renderOcrPhotoComponent==='function');
  const writePane=el('div',null,{className:'expression-pane',role:hasMultimodal?'tabpanel':undefined,hidden:qType!=='essay'});
  const drawPane=el('div',null,{className:'expression-pane',role:'tabpanel',hidden:true});
  const voicePane=el('div',null,{className:'expression-pane',role:'tabpanel',hidden:true});
  const ocrPane=el('div',null,{className:'expression-pane',role:'tabpanel',hidden:true});
  let selectTab=()=>{};
  if(hasMultimodal){
    const tabBar=el('div',null,{className:'expression-tabs',role:'tablist',ariaLabel:'답안 표현 도구 선택'});
    const tabItems=[['write','글로 쓰기',writePane]];
    if(typeof renderTouchCanvas==='function')tabItems.push(['draw','그림·손글씨',drawPane]);
    if(typeof renderVoiceInputComponent==='function')tabItems.push(['voice','말로 쓰기',voicePane]);
    if(typeof renderOcrPhotoComponent==='function')tabItems.push(['ocr','사진 찍기',ocrPane]);
    const tabButtons=tabItems.map(([key,label,pane])=>{
      const btn=button(label,()=>selectTab(key),key!=='write');
      btn.id='answer-tab-'+key;btn.role='tab';btn.ariaSelected=String(key==='write');btn.ariaControls='answer-panel-'+key;btn.tabIndex=key==='write'?0:-1;
      pane.id='answer-panel-'+key;pane.ariaLabelledby=btn.id;
      tabBar.append(btn);
      return {key,btn,pane};
    });
    selectTab=targetKey=>{
      if(targetKey!=='voice')voiceCard?.stopVoiceListening?.();
      tabButtons.forEach(({key,btn,pane})=>{
        const active=key===targetKey;
        pane.hidden=!active;
        btn.className=active?'':'secondary';
        btn.ariaSelected=String(active);
        btn.tabIndex=active?0:-1;
      });
    };
    tabButtons.forEach(({key,btn},index)=>{
      btn.onkeydown=event=>{
        let next=index;
        if(event.key==='ArrowRight')next=(index+1)%tabButtons.length;
        else if(event.key==='ArrowLeft')next=(index+tabButtons.length-1)%tabButtons.length;
        else if(event.key==='Home')next=0;
        else if(event.key==='End')next=tabButtons.length-1;
        else return;
        event.preventDefault();
        const item=tabButtons[next];
        item.btn.focus?.();
        selectTab(item.key);
      };
    });
    box.append(tabBar);
  }
  const answer=field(writePane,'내 생각을 써 보세요','body',detail.version?.body||'','textarea');answer.className='answer';
  box.append(writePane);
  if(typeof renderTouchCanvas==='function'&&editable&&qType==='essay'){
    renderTouchCanvas(drawPane,id,mid=>{if(!pendingMedia.includes(mid)){pendingMedia.push(mid);mediaDirty=true;dirty=true;}});
    box.append(drawPane);
  }
  if(typeof renderVoiceInputComponent==='function'&&editable&&qType==='essay'){
    voiceCard=renderVoiceInputComponent(voicePane,id,text=>{answer.value=(answer.value?answer.value+'\n':'')+text;dirty=true;count.textContent=answer.value.length+'자';answer.dispatchEvent(new Event('input'));selectTab('write');});
    box.append(voicePane);
  }
  if(typeof renderOcrPhotoComponent==='function'&&editable&&qType==='essay'){
    renderOcrPhotoComponent(ocrPane,id,mid=>{if(!pendingMedia.includes(mid)){pendingMedia.push(mid);mediaDirty=true;dirty=true;}});
    box.append(ocrPane);
  }
  if(detail.version?.media?.length){
    const mediaCard=card(box,'제출한 그림·미디어 답안');
    detail.version.media.forEach(m=>{
      if(m.media_type==='drawing'||m.mime_type?.startsWith('image/')){
        mediaCard.append(el('img',null,{src:'/api/essay/media-download?id='+encodeURIComponent(m.id),alt:m.metadata?.alt_text||'학생 그림 답안',style:'max-width:100%;border-radius:6px;margin:8px 0;display:block;'}));
        if(m.metadata?.alt_text)mediaCard.append(el('p','그림 설명: '+m.metadata.alt_text,{className:'muted'}));
      }
    });
  }
  let widgetPane=null;
  let currentStructured=detail.version?.structured_answer||null;
  if(!currentStructured&&detail.version?.body){
    if(qType==='true_false'){
      const b=detail.version.body.trim();
      if(b==='참 (True)'||b==='참'||b==='true')currentStructured={selected:true};
      else if(b==='거짓 (False)'||b==='거짓'||b==='false')currentStructured={selected:false};
    }else if(qType==='short_answer'){
      currentStructured={text:detail.version.body.trim()};
    }
  }
  if(!currentStructured){
    if(qType==='true_false')currentStructured={selected:null};
    else if(qType==='multiple_choice')currentStructured={selected_option_id:''};
    else if(qType==='matching')currentStructured={pairs:[]};
    else if(qType==='ordering')currentStructured={ordered_ids:(qConfig.items||[]).map(it=>it.id)};
    else if(qType==='short_answer')currentStructured={text:''};
    else if(qType==='fill_in_blank')currentStructured={blanks:{}};
  }
  function syncFromWidget(){
    if(qType==='true_false'){
      answer.value=currentStructured.selected===true?'참 (True)':currentStructured.selected===false?'거짓 (False)':'';
    }else if(qType==='multiple_choice'){
      const opt=(qConfig.options||[]).find(o=>o.id===currentStructured.selected_option_id);
      answer.value=opt?opt.text:(currentStructured.selected_option_id||'');
    }else if(qType==='matching'){
      const lMap=Object.fromEntries((qConfig.left_items||[]).map(i=>[i.id,i.text]));
      const rMap=Object.fromEntries((qConfig.right_items||[]).map(i=>[i.id,i.text]));
      answer.value=(currentStructured.pairs||[]).map(p=>(lMap[p.left_id]||p.left_id)+' ➔ '+(rMap[p.right_id]||p.right_id)).join('\n');
    }else if(qType==='ordering'){
      const itMap=Object.fromEntries((qConfig.items||[]).map(i=>[i.id,i.text]));
      answer.value=(currentStructured.ordered_ids||[]).map(iid=>itMap[iid]||iid).join(' ➔ ');
    }else if(qType==='short_answer'){
      answer.value=currentStructured.text||'';
    }else if(qType==='fill_in_blank'){
      const parts=[];const bDict=currentStructured.blanks||{};
      (qConfig.blanks||[]).forEach((b,idx)=>{parts.push(`(${idx+1}번: ${bDict[b.id]||''})`);});
      answer.value=parts.join(', ');
    }
    if(typeof Event!=='undefined'&&typeof answer.dispatchEvent==='function'){try{answer.dispatchEvent(new Event('input'));}catch(e){answer.oninput?.();}}else{answer.oninput?.();}
  }
  function renderStudentWidget(){
    if(!widgetPane)return;
    widgetPane.replaceChildren();
    if(qType==='true_false'){
      const container=el('div',null,{className:'tf-buttons'});
      const btnTrue=button('⭕ 참 (True)',()=>{
        if(answer.disabled)return;
        currentStructured.selected=true;renderStudentWidget();syncFromWidget();
      },currentStructured.selected!==true);
      btnTrue.className='tf-btn'+(currentStructured.selected===true?' selected':'');
      btnTrue.setAttribute('aria-pressed',String(currentStructured.selected===true));

      const btnFalse=button('❌ 거짓 (False)',()=>{
        if(answer.disabled)return;
        currentStructured.selected=false;renderStudentWidget();syncFromWidget();
      },currentStructured.selected!==false);
      btnFalse.className='tf-btn'+(currentStructured.selected===false?' selected':'');
      btnFalse.setAttribute('aria-pressed',String(currentStructured.selected===false));

      if(answer.disabled){btnTrue.disabled=true;btnFalse.disabled=true;}
      container.append(btnTrue,btnFalse);
      widgetPane.append(container);
    }else if(qType==='multiple_choice'){
      const container=el('div',null,{className:'mc-options',role:'radiogroup',ariaLabel:'보기 선택'});
      (qConfig.options||[]).forEach((opt,idx)=>{
        const isSelected=currentStructured.selected_option_id===opt.id;
        const optBtn=el('button',null,{
          type:'button',
          className:'mc-option-btn'+(isSelected?' selected':''),
          role:'radio',
          ariaChecked:String(isSelected)
        });
        if(answer.disabled)optBtn.disabled=true;
        const numBadge=el('strong',` ${idx+1}. `);
        const label=el('span',opt.text);
        optBtn.append(numBadge,label);
        optBtn.onclick=()=>{
          if(answer.disabled)return;
          currentStructured.selected_option_id=opt.id;
          renderStudentWidget();
          syncFromWidget();
        };
        container.append(optBtn);
      });
      widgetPane.append(container);
    }else if(qType==='matching'){
      const container=el('div',null,{className:'matching-container'});
      container.append(el('p','각 왼쪽 항목에 알맞은 오른쪽 항목을 골라 연결해 보세요.',{className:'muted'}));
      const pairMap={};
      (currentStructured.pairs||[]).forEach(p=>{pairMap[p.left_id]=p.right_id;});
      const rightItems=qConfig.right_items||[];

      (qConfig.left_items||[]).forEach(lItem=>{
        const row=el('div',null,{className:'matching-row'});
        const lLabel=el('div',lItem.text,{className:'matching-left-label'});
        const arrow=el('span','➔',{style:'color: var(--muted); font-size: 1.2rem;'});
        const select=el('select',null,{className:'matching-right-select',ariaLabel:lItem.text+'에 연결할 항목'});
        if(answer.disabled)select.disabled=true;

        const defaultOpt=el('option','-- 선택하세요 --',{value:''});
        select.append(defaultOpt);
        rightItems.forEach(rItem=>{
          const o=el('option',rItem.text,{value:rItem.id});
          if(pairMap[lItem.id]===rItem.id)o.selected=true;
          select.append(o);
        });

        select.onchange=()=>{
          if(answer.disabled)return;
          if(select.value)pairMap[lItem.id]=select.value;
          else delete pairMap[lItem.id];
          currentStructured.pairs=Object.entries(pairMap).map(([left_id,right_id])=>({left_id,right_id}));
          syncFromWidget();
        };

        row.append(lLabel,arrow,select);
        container.append(row);
      });
      widgetPane.append(container);
    }else if(qType==='ordering'){
      const container=el('div',null,{className:'ordering-container'});
      container.append(el('p','위·아래 이동 버튼을 눌러 올바른 순서대로 나열해 보세요.',{className:'muted'}));
      const itemMap=Object.fromEntries((qConfig.items||[]).map(it=>[it.id,it]));
      let ordered=(currentStructured.ordered_ids||[]).filter(id=>itemMap[id]);
      if(ordered.length===0){
        ordered=(qConfig.items||[]).map(it=>it.id);
        currentStructured.ordered_ids=ordered;
      }

      ordered.forEach((iid,idx)=>{
        const it=itemMap[iid];
        if(!it)return;
        const row=el('div',null,{className:'ordering-item'});
        const numBadge=el('strong',`[${idx+1}] `,{style:'color: var(--green); min-width: 32px;'});
        const text=el('span',it.text,{className:'ordering-item-text'});
        const actions=el('div',null,{className:'ordering-item-actions'});

        const upBtn=button('▲ 위로',()=>{
          if(answer.disabled||idx===0)return;
          const temp=ordered[idx];
          ordered[idx]=ordered[idx-1];
          ordered[idx-1]=temp;
          currentStructured.ordered_ids=[...ordered];
          renderStudentWidget();
          syncFromWidget();
        },true);
        upBtn.disabled=answer.disabled||idx===0;

        const downBtn=button('▼ 아래로',()=>{
          if(answer.disabled||idx===ordered.length-1)return;
          const temp=ordered[idx];
          ordered[idx]=ordered[idx+1];
          ordered[idx+1]=temp;
          currentStructured.ordered_ids=[...ordered];
          renderStudentWidget();
          syncFromWidget();
        },true);
        downBtn.disabled=answer.disabled||idx===ordered.length-1;

        actions.append(upBtn,downBtn);
        row.append(numBadge,text,actions);
        container.append(row);
      });
      widgetPane.append(container);
    }else if(qType==='short_answer'){
      const container=el('div',null,{style:'margin: 14px 0;'});
      container.append(el('label','단답형 답안 입력:',{style:'display: block; font-weight: bold; margin-bottom: 8px;'}));
      const input=el('input',null,{
        type:'text',
        className:'short-answer-input',
        placeholder:'정답을 입력하세요',
        value:currentStructured.text||'',
        ariaLabel:'단답형 답안'
      });
      if(answer.disabled)input.disabled=true;
      input.oninput=()=>{
        currentStructured.text=input.value;
        syncFromWidget();
      };
      container.append(input);
      widgetPane.append(container);
    }else if(qType==='fill_in_blank'){
      const container=el('div',null,{className:'fill-blank-text'});
      const bodyText=detail.problem.body||'';
      const blankMap=Object.fromEntries((qConfig.blanks||[]).map(b=>[b.id,b]));
      const currentBlanks=currentStructured.blanks||{};
      const regex=/\[\[blank:([^\]]+)\]\]|\([ _\s]{2,}\)|（[ _\s]{2,}）/g;
      let lastIdx=0,match,fallbackIdx=0;

      while((match=regex.exec(bodyText))!==null){
        const textBefore=bodyText.substring(lastIdx,match.index);
        if(textBefore)container.append(document.createTextNode(textBefore));
        const bid=match[1]||((qConfig.blanks||[])[fallbackIdx]?.id||('b'+(fallbackIdx+1)));
        fallbackIdx++;
        const blankInput=el('input',null,{
          type:'text',
          className:'fill-blank-input',
          placeholder:'빈칸 입력',
          value:currentBlanks[bid]||'',
          ariaLabel:(blankMap[bid]?'빈칸 '+bid:'빈칸')
        });
        if(answer.disabled)blankInput.disabled=true;
        blankInput.oninput=()=>{
          currentBlanks[bid]=blankInput.value;
          currentStructured.blanks=currentBlanks;
          syncFromWidget();
        };
        container.append(blankInput);
        lastIdx=regex.lastIndex;
      }
      const textAfter=bodyText.substring(lastIdx);
      if(textAfter)container.append(document.createTextNode(textAfter));
      widgetPane.append(container);
    }
  }
  if(qType!=='essay'){
    widgetPane=el('div',null,{className:'qtype-student-widget',role:'region',ariaLabel:'문항 풀이 영역'});
    box.append(widgetPane);
    renderStudentWidget();
  }
  if(detail.problem.char_limit)answer.maxLength=detail.problem.char_limit;
  const saved=el('p','저장된 답안을 불러왔습니다.',{role:'status',className:'saved'}),count=el('span');
  const statusRow=el('div',null,{className:'student-answer-status'});add(statusRow,count,saved);box.append(statusRow);
  const answerActions=el('div',null,{className:'student-answer-actions'});box.append(answerActions);
  if(qType!=='essay')count.hidden=true;
  let version=detail.answer?.current_version||0,dirty=false,chain=Promise.resolve(),disposed=false,timer,pending=null,comparisonBtn=null;
  const localClient=crypto.randomUUID?crypto.randomUUID():String(Date.now())+'-'+Math.random(),recovery=card(box,'이 기기에 보관한 답안'),conflicts=el('div');box.append(conflicts);
  let localRevision='',localWrites=Promise.resolve();
  async function preserve(){
    if(typeof EssayOffline==='undefined'||!EssayOffline.ready())return;
    const record={body:answer.value,structured_answer:currentStructured,baseVersion:version,pending,media_ids:[...new Set(pendingMedia)],revision:crypto.randomUUID(),updatedAt:Date.now()};localRevision=record.revision;
    localWrites=localWrites.catch(()=>{}).then(()=>EssayOffline.put(id,localClient,record));
    try{await localWrites;}catch(error){saved.textContent='기기 보관 실패: '+error.message;saved.className='error';}
  }
  const locked=['submitted','resubmission_complete'].includes(detail.answer?.submission_status)||((detail.history||[]).length>0&&!detail.assignment.allow_resubmission);
  const closed=!!detail.assignment.due_at&&Date.now()>Date.parse(detail.assignment.due_at)&&!detail.assignment.allow_late;
  const future=!!detail.assignment.starts_at&&Date.now()<Date.parse(detail.assignment.starts_at);
  answer.disabled=locked||closed||future||detail.assignment.status==='ended'||(detail.assignment.status==='closed'&&!detail.assignment.deadline_extended);
  renderStudentWidget();
  async function save(submit=false) {
    clearTimeout(timer);
    if(disposed)return;
    const sameStructured=(left,right)=>{
      const normalize=value=>value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).length===0?null:(value??null);
      return JSON.stringify(normalize(left))===JSON.stringify(normalize(right));
    };
    chain=chain.catch(()=>{}).then(async()=>{
      if(disposed)return;
      if(!submit&&!dirty&&!pending&&!mediaDirty)return;
      if(submit&&(!navigator.onLine||(typeof EssayOffline!=='undefined'&&EssayOffline.isOffline()))){
        if(pending&&pending.submit)pending=null;
        await preserve();
        answer.disabled=false;submitBtn.disabled=false;renderStudentWidget();
        saved.textContent='오프라인에서는 제출할 수 없습니다. 연결 후 제출해 주세요.';saved.className='error';
        notice('오프라인에서는 제출할 수 없습니다. 작성한 답안은 기기에 초안으로 보관했습니다. 연결이 돌아오면 초안이 자동 저장되며, 제출은 직접 눌러야 합니다.',true);
        return;
      }
      const body=answer.value;
      saved.textContent='저장 중…';saved.className='saved is-saving';
      try {
        async function transmit() {
          await preserve();
          const result=await api('answer',pending);
          version=result.version;mediaDirty=JSON.stringify([...new Set(pendingMedia)].sort())!==JSON.stringify([...(pending.media_ids||[])].sort());pending=null;return result;
        }
        if(pending){
          const previous=pending,replayed=await transmit();
          const isSameBody=(previous.body===body);
          const isSameStructured=sameStructured(previous.structured_answer,currentStructured);
          if(previous.submit||(isSameBody&&isSameStructured&&!mediaDirty&&previous.submit===submit)){
            dirty=mediaDirty||(answer.value!==previous.body)||!sameStructured(previous.structured_answer,currentStructured);
            await finished(replayed,previous.submit);
            return;
          }
        }
        pending={
          assignment_id:id,
          body,
          structured_answer:currentStructured?JSON.parse(JSON.stringify(currentStructured)):null,
          expected_version:version,
          submit,
          media_ids:[...new Set(pendingMedia)],
          request_id:crypto.randomUUID?crypto.randomUUID():String(Date.now())+'-'+Math.random().toString(36).slice(2)
        };
        const savedStructured=pending.structured_answer;
        const r=await transmit();
        dirty=mediaDirty||(answer.value!==body)||!sameStructured(currentStructured,savedStructured);
        await finished(r,submit);
      } catch(error) {if(error.status&&error.status<500&&error.status!==401)pending=null;dirty=true;await preserve();saved.textContent='저장 실패: '+error.message+' 기기 보관 상태를 확인하고 재시도해 주세요.';saved.className='error';if(error.status===409)conflicts.hidden=false;throw error;}
    });
    return chain;
  }
  async function finished(r,submitted){
    if(submitted){dirty=false;isSubmitted=true;updateStepBar(answer.value);}
    notice();
    saved.textContent=submitted?'제출 완료 · '+stamp(r.saved_at):'저장됨 · '+stamp(r.saved_at);saved.className='saved';
    if(typeof EssayOffline!=='undefined'&&EssayOffline.ready()){
      if(dirty)await preserve();else{await localWrites.catch(()=>{});await EssayOffline.remove(id,localClient,localRevision);}
    }
    if(submitted){dirty=false;answer.disabled=true;retry.disabled=true;submitBtn.disabled=true;renderStudentWidget();if(comparisonBtn&&r.status==='resubmission_complete')comparisonBtn.hidden=false;await refresh();}
  }
  answer.oninput=()=>{dirty=true;updateStepBar(answer.value);count.textContent=answer.value.length+'자';saved.textContent='저장 대기 중';saved.className='saved is-saving';preserve().then(()=>{if(dirty&&typeof EssayOffline!=='undefined'&&EssayOffline.ready()&&saved.className!=='error')saved.textContent='이 기기에 보관됨 · 서버 저장 대기';});clearTimeout(timer);timer=setTimeout(()=>save().catch(()=>{}),5000);};
  count.textContent=answer.value.length+'자';
  const retry=button('지금 저장·재시도',()=>save(),true);
  beforeNavigate=async()=>{voiceCard?.stopVoiceListening?.();if(dirty)await save();};
  const submitBtn=button('제출하기',async()=>{
    if(!answer.value.trim()&&!pendingMedia.length){await appAlert('아직 답이 비어 있어요. 답을 쓰거나 그림·사진을 넣은 뒤 제출해 주세요.');answer.focus?.();return;}
    if(!await appConfirm('이 답안으로 제출할까요? 제출 후에는 선생님이 허용해야 수정할 수 있어요.',{okLabel:'제출하기'}))return;
    clearTimeout(timer);answer.disabled=true;submitBtn.disabled=true;renderStudentWidget();
    try {await save(true);}catch(error){answer.disabled=false;submitBtn.disabled=false;renderStudentWidget();throw error;}
  });
  retry.disabled=submitBtn.disabled=answer.disabled;
  add(answerActions,submitBtn,retry,button('과제 목록',()=>metroClose(async()=>{if(dirty)await save();await refresh();await render();}),true));
  conflicts.hidden=true;conflicts.append(button('서버 최신 답안과 비교',async()=>{
    const latest=await api('detail?assignment_id='+id);conflicts.replaceChildren(el('h3','서버에 저장된 답안'),el('pre',latest.version?.body||''));
    const blocked=['submitted','resubmission_complete'].includes(latest.answer?.submission_status);
    if(blocked){empty(conflicts,'서버에는 제출된 답안이 있습니다. 기기 답안은 남겨 두고 선생님에게 수정 허용을 요청하세요.');return;}
    conflicts.append(button('기기 답안을 최신 버전 다음에 저장',async()=>{if(!await appConfirm('위 서버 답안도 이력에 남습니다. 현재 기기 답안을 새 버전으로 저장할까요?',{okLabel:'저장하기'}))return;version=latest.answer?.current_version||0;pending=null;await preserve();await save();conflicts.hidden=true;},true));
  },true));
  if(typeof EssayOffline!=='undefined'&&EssayOffline.ready()){
    const records=await EssayOffline.list(id);
    if(!records.length)recovery.hidden=true;
    records.forEach(record=>{
      const row=el('div',null,{className:'recovery-item'});
      row.append(el('p','보관 시각 '+stamp(record.updatedAt),{className:'recovery-time'}));
      row.append(el('pre',record.body,{className:'recovery-body'}));
      recovery.append(row);
      const restored=()=>{row.remove();if(!recovery.querySelector('.recovery-item'))recovery.hidden=true;};
      const restore=button('이 답안 이어 쓰기',async()=>{if(!await appConfirm('기기 보관 답안을 화면에 불러올까요? 서버 답안은 아직 바뀌지 않습니다.',{okLabel:'불러오기'}))return;answer.value=record.body;if(record.structured_answer){currentStructured=record.structured_answer;renderStudentWidget();}version=record.baseVersion;pending=record.pending;pendingMedia=[...new Set(record.media_ids||record.pending?.media_ids||pendingMedia)];dirty=true;count.textContent=answer.value.length+'자';await preserve();await EssayOffline.remove(id,record.client,record.revision);restored();saved.textContent='기기 답안 복원 · 서버 확인 전';},true);restore.disabled=answer.disabled;
      add(row,restore,button('이 기기 보관본 지우기',async()=>{if(!await appConfirm('서버 자료는 유지됩니다. 이 기기의 보관본을 지울까요?',{okLabel:'지우기',danger:true}))return;await EssayOffline.remove(id,record.client,record.revision);restored();},true));
    });
  }else recovery.hidden=true;
  const navigation=detail.navigation||[{assignment_id:id,position:0}],index=navigation.findIndex(n=>n.assignment_id===id);box.prepend?box.prepend(el('p','전체 '+navigation.length+'문항 · 현재 '+(index+1)+'번')):box.append(el('p','전체 '+navigation.length+'문항 · 현재 '+(index+1)+'번'));
  if(index>0)box.append(button('이전 문제',()=>studentAnswer(parent,navigation[index-1].assignment_id),true));if(index+1<navigation.length)box.append(button('다음 문제',()=>studentAnswer(parent,navigation[index+1].assignment_id),true));
  if(closed||future)empty(box,closed?'마감된 과제입니다. 선생님께 기한 연장을 요청해 주세요.':'시작 시간 이후에 작성할 수 있습니다.');
  const resultBox=card(parent,'평가 결과');
  if(detail.result){
    add(resultBox,el('p',detail.result.level|| (detail.result.total_score===null?'선생님의 피드백':'총점 '+detail.result.total_score+'점')),el('p',detail.result.feedback));
    detail.problem.rubrics?.forEach(r=>{if(detail.result.scores?.[r.id]!==undefined)resultBox.append(el('p',r.label+': '+detail.result.scores[r.id]+'/'+r.max_score));});
    if(typeof renderVoiceFeedbackDisplay==='function'){
      api('voice-feedback?assignment_id='+id).then(vf=>{if(vf&&vf.has_feedback)renderVoiceFeedbackDisplay(resultBox,vf);}).catch(()=>{});
    }
  }
  else empty(resultBox,'선생님이 공개한 평가 결과가 아직 없습니다.');
  if((detail.history||[]).length){const history=card(parent,'제출 답안 이력');(detail.history||[]).forEach(v=>{const d=el('details');add(d,el('summary','버전 '+v.version+' · '+stamp(v.submitted_at)),el('pre',v.body));if(v.result)d.append(el('p','당시 공개 피드백: '+v.result.feedback));history.append(d);});}
  if((detail.history||[]).length&&typeof compareView==='function'){comparisonBtn=button('최초·수정 답안 나란히 비교',()=>compareView(parent,id),true);comparisonBtn.hidden=(detail.history||[]).length<2;box.append(comparisonBtn);}
  if(typeof renderPeerReviewCard==='function'){
    renderPeerReviewCard(parent,id);
  }
  if(typeof renderSelfReflection==='function'&&['submitted','resubmission_complete'].includes(detail.answer?.submission_status)){
    renderSelfReflection(parent,id,detail.reflection);
  }
  if(window.StudentHelpRequestWidget){
    const helpHost=el('div');
    parent.append(helpHost);
    window.StudentHelpRequestWidget.create({
      host:helpHost,
      contextType:'assignment',
      contextId:id,
      classId:detail.assignment?.class_id||'',
      title:'수업 중 도움 요청'
    });
  }
  const interval=setInterval(()=>{if(dirty&&!answer.disabled)save().catch(()=>{});},30000);
  const leave=e=>{if(dirty){e.preventDefault();e.returnValue='';}};
  window.addEventListener('beforeunload',leave);
  const reconnect=()=>{if(dirty&&!answer.disabled)save().catch(()=>{});};window.addEventListener('online',reconnect);
  cleanup=()=>{disposed=true;voiceCard?.stopVoiceListening?.();clearTimeout(timer);clearInterval(interval);window.removeEventListener('beforeunload',leave);window.removeEventListener('online',reconnect);if(activeAnswerEditor===editorToken)activeAnswerEditor=null;};
}
