'use strict';
// The student's courses screen. Moved out of essay.js as it is (plan 5-3); it uses the helpers and shared
// state essay.js declares at top level, so it must load after essay.js (서버/essay_bundle_manifest.py).
async function studentCoursesView(parent) {
  await leaveCurrentView();
  parent.replaceChildren();
  if(typeof studentEnsureContext==='function')studentEnsureContext(parent,'내 수업','수업·차시');

  const offline=offlineSession||(typeof EssayOffline!=='undefined'&&EssayOffline.isOffline());
  const box=card(parent,'수업·차시');
  const statusLine=el('p',offline?'오프라인 보관 수업을 불러오는 중이에요.':'공개된 수업을 불러오는 중이에요.',{className:'muted'});
  statusLine.setAttribute('role','status'); statusLine.setAttribute('aria-live','polite');
  const listBox=el('div',null,{className:'student-course-list'});
  const localBox=el('div',null,{className:'student-offline-course-list'});
  box.append(
    el('p',offline?'지금은 이 기기에 저장한 수업만 열 수 있어요. 답안은 기기에 저장되고, 제출·탐구 활동·게임은 서버에 다시 연결된 뒤에 할 수 있어요.':'선생님이 올린 수업을 단원과 차시 순서로 보여 줘요. 과제를 제출해야 진도가 올라가요.',{className:'muted'}),
    el('p','이 기기에는 수업 3개까지 7일 동안 저장해 둘 수 있어요.',{className:'muted student-fine-print'}),
    statusLine,listBox,localBox);

  let stopped=false;
  cleanup=()=>{stopped=true;};
  const refreshButton=button(offline?'연결 다시 확인':'수업 새로고침',()=>{
    if(offline){
      reconnectOffline().then(reconnected=>{
        if(!reconnected&&!stopped)notice('아직 연결되지 않았습니다. 저장한 수업은 계속 열 수 있습니다.',true);
      }).catch(showError);
      return;
    }
    load();
  },true);
  box.append(refreshButton);
  box.append(button('과제 목록으로',()=>render('student-home')));

  const inquiryStatusText=value=>({waiting:'아직 시작하지 않았어요',in_progress:'지금 참여할 수 있어요',paused:'일시 정지된 활동이에요',finished:'끝난 활동이에요'}[value]||'활동 상태를 확인해 주세요');
  const submissionText=value=>({submitted:'제출 확인됨',resubmission_complete:'재제출 확인됨',revision_allowed:'다시 고칠 수 있어요',draft:'쓰는 중이에요'}[value]||'아직 제출 기록이 없어요');
  const formatBytes=value=>{const size=Number(value)||0;return size>=1024*1024?(size/1024/1024).toFixed(1)+'MB':size>=1024?Math.round(size/1024)+'KB':size+'B';};

  function assignmentLine(item,course){
    const record=course?.assignments?.[item.assignment_id]?.assignment||item.assignment_status||{};
    let text=submissionText(record.submission_status);
    if(record.state==='scheduled')text='아직 시작하지 않았어요';
    else if(['closed','ended'].includes(record.state)&&!['submitted','resubmission_complete'].includes(record.submission_status))text='마감된 과제예요';
    if(record.grading_status==='published')text+=' · 피드백이 공개되었어요';
    if(course)text+=' · 오프라인 저장 시점';
    return text;
  }
  async function openAttachment(file){
    try{
      const data=await EssayOffline.getFile(file.attachment_id,file.sha256,file.name);
      if(!data)throw Error('첨부가 기기에 없거나 만료되었습니다.');
      const url=URL.createObjectURL(new Blob([data.bytes],{type:data.mime}));
      const opened=window.open(url,'_blank','noopener');
      if(!opened)throw Error('새 창을 열 수 없습니다. 팝업 차단을 확인해 주세요.');
      setTimeout(()=>URL.revokeObjectURL(url),60000);
    }catch(error){showError(error);}
  }
  function attachmentRows(row,item,course){
    const rows=Array.isArray(item.attachments)?item.attachments:[];
    if(!rows.length)return;
    const box=el('div',null,{className:'student-course-attachments'});
    box.append(el('p','문제 첨부',{className:'muted'}));
    rows.forEach(file=>{
      if(file.stored)box.append(button('첨부 열기 · '+(file.name||'첨부'),()=>openAttachment(file),true));
      else box.append(el('p','첨부 미포함 · '+(file.name||'첨부')+' ('+formatBytes(file.bytes)+') · '+(file.reason||'용량 또는 다운로드 제한'),{className:'muted'}));
    });
    row.append(box);
  }

  function itemCard(item,offering,course){
    const row=el('div',null,{className:'student-course-item'});
    const kindLabel={assignment:'과제',inquiry:'탐구 활동',game:'게임 활동',quest:'퀘스트',material:'교육과정 자료'}[item.kind]||'자료';
    const title=item.label||item.title||item.code||(item.kind==='assignment'?'연결된 과제':kindLabel);
    row.append(el('h4',kindLabel+' · '+title));
    if(item.kind==='assignment'){
      row.append(el('p',assignmentLine(item,course),{className:'student-course-state'}));
      const due=course?.assignments?.[item.assignment_id]?.assignment?.due_at||item.assignment_status?.due_at;
      if(due)row.append(el('p','마감 '+stamp(due),{className:'muted'}));
      if(item.assignment_id)row.append(button('문제·답안 열기',()=>studentAnswer(parent,item.assignment_id,course?{offline:true,offeringId:offering.id,attachments:item.attachments||[]}:{}),true));
      else row.append(el('p','이 과제는 아직 열 수 없습니다. 선생님께 확인해 주세요.',{className:'muted'}));
      attachmentRows(row,item,course);
    }else if(item.kind==='inquiry'){
      row.append(el('p',course?'오프라인에서는 탐구 활동을 열 수 없습니다. 연결 후 참여해 주세요.':inquiryStatusText(item.inquiry_status),{className:'student-course-state'}));
      row.append(el('p','활동을 열어 본 것은 완료로 계산하지 않습니다.',{className:'muted'}));
      if(item.activity_id&&!course)row.append(button('탐구실 열기',()=>navigateTo('inquiry.html?activity_id='+encodeURIComponent(item.activity_id))));
    }else if(item.kind==='game'){
      row.append(el('p',course?'오프라인에서는 게임 활동을 열 수 없습니다. 연결 후 참여해 주세요.':'수업에 연결된 게임 활동입니다. 참여 기록은 학습 완료를 뜻하지 않습니다.',{className:'student-course-state'}));
      if(item.game_id&&!course)row.append(button('게임 입장 화면 열기',()=>navigateTo('game-entry.html?game_id='+encodeURIComponent(item.game_id)+'&class_id='+encodeURIComponent(offering.class_id||''))));
      if(item.assignment_id)row.append(button('게임 성찰 과제 열기',()=>studentAnswer(parent,item.assignment_id,course?{offline:true,offeringId:offering.id,attachments:item.attachments||[]}:{})));
    }else if(item.kind==='quest'){
      const questText={not_started:'아직 하지 않았어요',in_progress:'하는 중이에요',completed:'다 했어요'};
      const questButton={not_started:'퀘스트 열기',in_progress:'이어서 하기',completed:'다시 보기'};
      const state=questText[item.quest_status]?item.quest_status:'not_started';
      row.append(el('p',course?'오프라인에서는 퀘스트를 열 수 없습니다. 연결 후 참여해 주세요.':questText[state],{className:'student-course-state'}));
      if(item.material_id&&!course&&typeof openStudentQuest==='function')row.append(button(questButton[state],()=>openStudentQuest(offering.class_id||'',item.material_id),true));
    }else{
      if(item.code)row.append(el('p','기준 '+item.code+(item.subject?' · '+item.subject:''),{className:'student-course-state'}));
      if(item.body)row.append(el('p',item.body,{className:'muted'}));
      row.append(el('p','자료 열람은 학습 완료나 성취로 계산하지 않습니다.',{className:'muted'}));
    }
    return row;
  }

  function offeringCard(offering,course){
    const section=el('section',null,{className:'card student-course-offering'});
    section.append(el('h3',offering.title||'이름 없는 수업'));
    const meta=[offering.subject,offering.grade_band].filter(Boolean).join(' · ');
    if(meta)section.append(el('p',meta,{className:'muted'}));
    if(offering.overview)section.append(el('p',offering.overview));
    let submitted=0,total=0;
    if(course){
      const details=Object.values(course.assignments||{}).filter(Boolean);
      total=details.length;
      submitted=details.filter(detail=>['submitted','resubmission_complete'].includes(detail?.answer?.submission_status)).length;
    }else{
      const progress=offering.progress||{};
      submitted=Number(progress.assignment_submitted||0);total=Number(progress.assignment_total||0);
    }
    section.append(el('p','과제 제출 확인 '+submitted+' / '+total,{className:'student-course-progress'}));
    if(course)section.append(el('p','오프라인 저장본입니다. 진도는 저장 시점 기준이며 서버에서 다시 확인해야 합니다.',{className:'muted'}));
    else if(offering.progress?.notice)section.append(el('p',offering.progress.notice,{className:'muted'}));
    const units=Array.isArray(offering.units)?offering.units:[];
    if(!units.length){empty(section,'이 수업에는 아직 공개된 단원이 없습니다.');return section;}
    units.forEach((unit,unitIndex)=>{
      const unitBox=el('section',null,{className:'student-course-unit'});
      unitBox.append(el('h4',(unitIndex+1)+'단원 · '+(unit.title||'단원')));
      const sessions=Array.isArray(unit.sessions)?unit.sessions:[];
      if(!sessions.length){empty(unitBox,'이 단원에는 아직 차시가 없습니다.');unitBox.classList.add('muted');}
      sessions.forEach((session,sessionIndex)=>{
        const sessionBox=el('div',null,{className:'student-course-session'});
        sessionBox.append(el('h5',(sessionIndex+1)+'차시 · '+(session.title||'차시')));
        if(session.goal)sessionBox.append(el('p','목표: '+session.goal,{className:'muted'}));
        const items=Array.isArray(session.items)?session.items:[];
        if(!items.length)empty(sessionBox,'연결된 활동·자료가 없습니다.');
        items.forEach(item=>sessionBox.append(itemCard(item,offering,course)));
        unitBox.append(sessionBox);
      });
      section.append(unitBox);
    });
    return section;
  }

  async function prepareOffline(offering,trigger){
    trigger.disabled=true;
    trigger.textContent='오프라인 준비 중…';
    try{
      const detail=await api('course-offering-detail?id='+encodeURIComponent(offering.id));
      const assignments={},files=[],skipped=[];
      for(const unit of detail.units||[])for(const session of unit.sessions||[])for(const item of session.items||[]){
        if(item.kind!=='assignment'||!item.assignment_id)continue;
        const assignmentId=item.assignment_id;
        let assignmentDetail;
        try{assignmentDetail=await api('detail?assignment_id='+encodeURIComponent(assignmentId));}
        catch(error){skipped.push({attachment_id:'assignment:'+assignmentId,assignment_id:assignmentId,name:item.label||'과제',reason:'과제를 불러오지 못했습니다.'});continue;}
        assignments[assignmentId]=assignmentDetail;
        for(const file of assignmentDetail.problem?.attachments||[]){
          if(!file?.id)continue;
          try{
            const bytes=await apiBytes('attachment?id='+encodeURIComponent(file.id)+'&assignment_id='+encodeURIComponent(assignmentId));
            files.push({attachment_id:file.id,assignment_id:assignmentId,name:file.name,mime:file.mime,sha256:file.sha256,bytes});
          }catch(error){
            skipped.push({attachment_id:file.id,assignment_id:assignmentId,name:file.name,mime:file.mime,sha256:file.sha256,bytes:file.bytes,reason:'첨부를 내려받지 못했습니다.'});
          }
        }
      }
      const result=await EssayOffline.prepareCourse(detail,assignments,files,skipped);
      notice('수업을 오프라인에 준비했습니다. 첨부 '+result.storedFiles+'개 저장, '+result.omittedFiles.length+'개는 저장하지 못했습니다.');
      await load();
    }catch(error){
      showError(error);
    }finally{
      trigger.disabled=false;trigger.textContent='오프라인 준비';
    }
  }

  async function localSummaries(){
    if(!offlineReady())return [];
    try{return await EssayOffline.courseSummaries();}catch{return [];}
  }
  async function showLocalCourse(id){
    listBox.replaceChildren();
    localBox.hidden=true;
    const back=button('수업 목록으로',()=>{localBox.hidden=false;load();},true);
    listBox.append(back);
    try{
      const course=await EssayOffline.getCourse(id);
      if(!course)throw Error('오프라인 저장본이 없거나 만료되었습니다. 온라인에서 다시 준비해 주세요.');
      listBox.append(offeringCard({...course.offering,units:course.units},course));
    }catch(error){listBox.append(el('p',error.message,{className:'error'}));}
  }
  function localCard(summary){
    const row=el('section',null,{className:'card student-offline-course'});
    row.append(el('h4',summary.title||'오프라인 수업'));
    const meta=[summary.subject,summary.gradeBand].filter(Boolean).join(' · ');
    if(meta)row.append(el('p',meta,{className:'muted'}));
    row.append(el('p','수업 '+summary.assignmentCount+'개 · 첨부 '+summary.fileCount+'개'+(summary.omittedCount?' · 미포함 '+summary.omittedCount+'개':'')+' · '+formatBytes(summary.bytes),{className:'muted'}));
    row.append(el('p','저장 '+stamp(summary.savedAt)+' · 만료 '+stamp(summary.expiresAt)+(summary.remoteStatus==='archived'?' · 서버에서 공개 취소됨':''),{className:'muted'}));
    if(summary.remoteStatus==='archived')row.append(el('p','선생님이 공개를 취소한 수업입니다. 기기에 저장된 내용은 삭제할 때까지 남아 있습니다.',{className:'student-course-state'}));
    row.append(button('오프라인 수업 열기',()=>showLocalCourse(summary.id),true));
    row.append(button('이 기기에서 삭제',async()=>{if(!await appConfirm('서버 자료는 유지됩니다. 이 기기에 저장한 수업과 첨부를 삭제할까요?',{okLabel:'삭제',danger:true}))return;await EssayOffline.removeCourse(summary.id);await load();},true));
    return row;
  }
  async function loadLocal(){
    if(!offlineReady()){localBox.hidden=true;return;}
    const summaries=await localSummaries();
    localBox.replaceChildren();
    if(!summaries.length){localBox.hidden=true;return;}
    localBox.hidden=false;
    localBox.append(el('h3','오프라인 보관 수업'));
    if(!offline&&navigator.connection?.saveData)localBox.append(el('p','데이터 절약 모드가 켜져 있어 새 자료를 자동으로 받지 않습니다. 오프라인 준비를 직접 눌러 주세요.',{className:'muted'}));
    summaries.forEach(summary=>localBox.append(localCard(summary)));
  }

  async function load(){
    if(stopped)return;
    listBox.replaceChildren();
    statusLine.textContent=offline?'오프라인 보관 수업을 불러오는 중이에요.':'공개된 수업을 불러오는 중이에요.';
    if(offline){
      await loadLocal();
      const summaries=await localSummaries();
      statusLine.textContent=summaries.length?'오프라인 보관 수업 '+summaries.length+'개입니다.':'이 기기에 저장한 수업이 없습니다. 연결 후 수업 화면에서 오프라인 준비를 눌러 주세요.';
      return;
    }
    let offerings=[];
    try{
      const result=await api('course-offerings');
      offerings=Array.isArray(result.offerings)?result.offerings:[];
    }catch(error){
      if(!stopped)statusLine.textContent='수업 정보를 불러오지 못했어요. '+error.message+' 오프라인 보관 수업은 아래에서 열 수 있습니다.';
      await loadLocal();
      return;
    }
    if(stopped)return;
    await loadLocal();
    if(!offerings.length){
      statusLine.textContent='아직 공개된 수업이 없어요. 선생님이 수업을 공개하면 여기에 표시됩니다.';
      return;
    }
    const summaries=await localSummaries(),byId=new Map(summaries.map(summary=>[summary.id,summary]));
    statusLine.textContent='공개된 수업 '+offerings.length+'개를 확인했어요.';
    offerings.forEach(offering=>{
      const section=offeringCard(offering,null),summary=byId.get(offering.id);
      const offlineRow=el('div',null,{className:'student-course-offline-actions'});
      if(summary){
        offlineRow.append(el('p','오프라인 저장됨 · 첨부 '+summary.fileCount+'개'+(summary.omittedCount?' · 미포함 '+summary.omittedCount+'개':'')+' · '+formatBytes(summary.bytes)+' · 만료 '+stamp(summary.expiresAt),{className:'muted'}));
        const prep=button('오프라인 새로 준비',()=>prepareOffline(offering,prep));
        offlineRow.append(prep,button('오프라인 보관 삭제',async()=>{if(!await appConfirm('서버 자료는 유지됩니다. 이 기기에 저장한 수업과 첨부를 삭제할까요?',{okLabel:'삭제',danger:true}))return;await EssayOffline.removeCourse(offering.id);await load();},true));
      }else{
        offlineRow.append(el('p','이 수업을 기기에 저장하면 연결이 끊긴 동안 문제·자료·첨부를 열고 답안 초안을 쓸 수 있습니다. 제출은 연결 후에만 가능합니다.',{className:'muted'}));
        const prep=button('오프라인 준비',()=>prepareOffline(offering,prep),true);
        offlineRow.append(prep);
      }
      section.append(offlineRow);
      listBox.append(section);
    });
  }
  load();
}
