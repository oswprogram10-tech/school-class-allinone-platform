'use strict';
// Cloud-only view for the legacy real-time formative diagnosis workflow.
const DIAGNOSTIC_SUBJECTS = [
  ['math','수학','분수의 곱셈 원리를 그림이나 말로 설명해 보세요.'],
  ['korean','국어','읽은 이야기 속 인물의 행동에 대한 생각과 까닭을 설명해 보세요.'],
  ['science','과학','관찰한 현상에서 알게 된 점과 그렇게 생각한 까닭을 설명해 보세요.'],
  ['social','사회','우리 주변에서 개선하고 싶은 점과 그렇게 생각한 까닭을 설명해 보세요.'],
  ['english','영어','새로 배운 표현을 사용해 하고 싶은 말을 써 보세요.'],
  ['moral','도덕','오늘 배운 내용과 관련해 내가 실천하고 싶은 일과 그 까닭을 써 보세요.'],
  ['practical','실과','만들거나 해 본 활동에서 알게 된 점과 더 잘하고 싶은 점을 써 보세요.'],
  ['music','음악','들은 음악이나 부른 노래에서 느낀 점과 그렇게 느낀 까닭을 써 보세요.'],
  ['art','미술','표현한 작품에서 가장 마음에 드는 부분과 그 까닭을 써 보세요.'],
  ['pe','체육','오늘 활동에서 잘한 점과 더 연습하고 싶은 점을 써 보세요.'],
  ['integrated','통합','오늘 수업에서 새롭게 알게 된 점과 더 알고 싶은 점을 써 보세요.'],
];

classroomDiagnosisView = async function(parent) {
  if (!classId) { empty(card(parent,'실시간 생각 진단'),'먼저 학급을 선택해 주세요.'); return; }
  const room = classes.find(item => item.id === classId);
  const canAssign = room?.owner === true || (Array.isArray(room?.permissions) && room.permissions.includes('assign'));
  const box = card(parent, '실시간 생각 진단');
  box.append(el('p','교사가 연 진단에 학생이 답하면 같은 학급에만 저장됩니다. 자동 채점·공식 성적은 만들지 않으며, 답안 원문은 실시간 알림 이벤트에 복제하지 않습니다.',{className:'muted'}));
  const state = await api('diagnostic-state?class_id='+encodeURIComponent(classId));
  let session = state.session;
  const subjectCode = field(box,'교과','diagnosticSubjectCode','','select');
  DIAGNOSTIC_SUBJECTS.forEach(([code,label])=>option(subjectCode,code,label));
  const subjectName = field(box,'표시할 교과명','diagnosticSubjectName','');
  const promptField = field(box,'학생에게 보여 줄 질문','diagnosticPrompt','','textarea');
  function applySubjectDefaults() {
    const selected = DIAGNOSTIC_SUBJECTS.find(([code])=>code===subjectCode.value);
    if (!selected) return;
    subjectName.value=selected[1];
    if (!promptField.value.trim()) promptField.value=selected[2];
  }
  subjectCode.onchange=applySubjectDefaults;
  if (session) {
    subjectCode.value=DIAGNOSTIC_SUBJECTS.some(item=>item[0]===session.subject_code)?session.subject_code:'math';
    subjectName.value=session.subject||'';promptField.value=session.prompt||'';
  } else applySubjectDefaults();
  if (!canAssign) {
    subjectCode.disabled=subjectName.disabled=promptField.disabled=true;
    box.append(el('p','이 학급은 열람 권한만 있습니다. 진단 시작·변경·종료는 배정 권한이 있는 교사만 할 수 있습니다.',{className:'muted'}));
  }
  const controls=el('div',null,{className:'actions'});
  if (!state.active && canAssign) controls.append(button('진단 시작',async()=>{
    await api('diagnostic-session',{action:'start',class_id:classId,subject_code:subjectCode.value,
      subject:subjectName.value,prompt:promptField.value});
    await render('diagnostics');notice('학급 진단을 시작했습니다. 학생에게는 학생 로그인 화면의 진단 카드가 표시됩니다.');
  }));
  if (state.active && canAssign) {
    controls.append(button('질문·교과를 학생에게 반영',async()=>{
      await api('diagnostic-message',{type:'CHANGE_SUBJECT',class_id:classId,session_id:session.id,
        subject_code:subjectCode.value,subject:subjectName.value,prompt:promptField.value});
      notice('학생 화면에 질문을 반영했습니다.');
    },true));
    controls.append(button('진단 종료',async()=>{
      if(!await appConfirm('진단을 종료할까요? 현재까지 제출된 응답은 보존됩니다.',{okLabel:'진단 종료',danger:true}))return;
      await api('diagnostic-session',{action:'end',class_id:classId,session_id:session.id});
      await render('diagnostics');notice('진단을 종료했습니다. 제출 기록은 유지됩니다.');
    },true));
  }
  if (controls.childNodes.length) box.append(controls);
  if (!session) { empty(box,'진행 중인 진단이 없습니다. 교과와 질문을 확인한 뒤 시작해 주세요.'); return; }
  box.append(el('p',(state.active?'진행 중':'최근 종료')+' · '+session.subject+' · 시작 '+stamp(session.started_at),{className:'muted'}));
  const responseBox=card(parent,'학생 응답');
  const statusLine=el('p',state.active?'새 응답을 약 3초마다 확인합니다.':'진단 종료 시점까지의 응답입니다.',{className:'muted'});
  statusLine.setAttribute('role','status');statusLine.setAttribute('aria-live','polite');
  const rowsBox=el('div',null,{className:'roster-list'});
  responseBox.append(statusLine,rowsBox);
  async function loadRows(){
    const result=await api('diagnostic-submissions?class_id='+encodeURIComponent(classId)+'&session_id='+encodeURIComponent(session.id));
    rowsBox.replaceChildren();
    if(!result.submissions.length){empty(rowsBox,'아직 제출된 응답이 없습니다.');return;}
    result.submissions.forEach(item=>{
      const row=card(rowsBox,(item.number?item.number+'번 · ':'')+item.name+' · '+stamp(item.submitted_at));
      row.append(el('p',item.answer));
      if(item.revision>1)row.append(el('p','수정 제출 '+item.revision+'회차',{className:'muted'}));
      if(item.resolved)row.append(el('p','지도 완료'+(item.teacher_memo?' · '+item.teacher_memo:''),{className:'muted'}));
      if(state.active&&canAssign&&!item.resolved){
        const memo=field(row,'학생에게 전달할 지도 완료 메모 (선택)','diagnosticMemo','선생님이 답을 확인했어요.');
        row.append(button('학생에게 확인 알림 보내기',async()=>{
          await api('diagnostic-message',{type:'TEACHER_RESOLVED',class_id:classId,session_id:session.id,
            student_id:item.student_id,memo:memo.value});
          await loadRows();notice('해당 학생에게만 지도 확인 알림을 보냈습니다.');
        },true));
      }
    });
  }
  await loadRows();
  if(state.active){
    let cursor=Number(session.event_sequence)||0,polling=false,stopped=false;
    const poll=async()=>{
      if(stopped||document.hidden||polling)return;
      polling=true;
      try{
        const result=await api('diagnostic-events?class_id='+encodeURIComponent(classId)+'&session_id='+encodeURIComponent(session.id)+'&since='+cursor);
        cursor=result.next_cursor;
        if(result.events.some(event=>event.type==='STUDENT_SUBMIT')){await loadRows();statusLine.textContent='새 학생 응답을 확인했습니다.';}
      }catch(error){if(!stopped)showError(error);}
      finally{polling=false;}
    };
    const timer=setInterval(poll,3000);
    const previousCleanup=cleanup;
    cleanup=()=>{stopped=true;clearInterval(timer);previousCleanup();};
  }
};

classroomDiagnosticStudentHome = function(parent) {
  const box=card(parent,'수업 중 생각 진단');
  box.append(el('p','선생님이 시작한 진단에만 답할 수 있습니다. 응답은 본인과 담당 학급 교사에게만 보이며 자동 채점하지 않습니다.',{className:'muted'}));
  const list=el('div');box.append(list);
  let stopped=false;const timers=[];
  const previousCleanup=cleanup;
  cleanup=()=>{stopped=true;timers.forEach(clearInterval);previousCleanup();};
  async function loadSessions(){
    list.replaceChildren();
    const sessions=await api('diagnostic-sessions');
    if(!sessions.length){empty(list,'현재 진행 중인 학급 진단이 없습니다. 선생님이 시작하면 여기에 표시됩니다.');return;}
    sessions.forEach(session=>{
      const item=card(list,session.class_name+' · '+session.subject);
      const promptView=el('p',session.prompt);promptView.className='diagnostic-prompt';
      const answer=field(item,'나의 생각','diagnosticAnswer','','textarea');
      const feedback=el('p','');feedback.setAttribute('role','status');feedback.setAttribute('aria-live','polite');
      let requestId=crypto.randomUUID(),saving=false;
      const responseView=el('div');
      const submit=button('진단 응답 제출',async()=>{
        if(saving)return;
        saving=true;submit.disabled=true;
        try{
          const result=await api('diagnostic-submit',{class_id:session.class_id,session_id:session.id,
            request_id:requestId,answer:answer.value});
          requestId=crypto.randomUUID();
          feedback.textContent='응답을 저장했습니다. 선생님이 확인할 수 있습니다. 제출 '+result.revision+'회차';
          await loadOwnResponse();
        }catch(error){feedback.textContent=error.message||'제출에 실패했습니다. 같은 요청으로 다시 시도해 주세요.';feedback.className='error';}
        finally{saving=false;submit.disabled=session.status!=='active';}
      });
      item.append(promptView,submit,feedback,responseView);
      async function loadOwnResponse(){
        const result=await api('diagnostic-submissions?class_id='+encodeURIComponent(session.class_id)+'&session_id='+encodeURIComponent(session.id));
        responseView.replaceChildren();
        const own=result.submissions[0];
        if(!own)return;
        answer.value=own.answer;
        feedback.textContent='저장된 응답 '+own.revision+'회차 · '+stamp(own.submitted_at);
        if(own.resolved)feedback.textContent+=' · 선생님 확인 완료'+(own.teacher_memo?' — '+own.teacher_memo:'');
      }
      loadOwnResponse().catch(error=>{feedback.textContent=error.message;feedback.className='error';});
      if(session.status!=='active'){submit.disabled=true;}
      let cursor=Number(session.event_sequence)||0,polling=false;
      const poll=async()=>{
        if(stopped||document.hidden||polling)return;
        polling=true;
        try{
          const result=await api('diagnostic-events?class_id='+encodeURIComponent(session.class_id)+'&session_id='+encodeURIComponent(session.id)+'&since='+cursor);
          cursor=result.next_cursor;
          result.events.forEach(event=>{
            if(event.type==='CHANGE_SUBJECT'){
              session.subject=event.subject;session.subject_code=event.subject_code;session.prompt=event.prompt;
              item.querySelector('h2').textContent=session.class_name+' · '+session.subject;
              promptView.textContent=session.prompt;
            }else if(event.type==='TEACHER_RESOLVED'){
              feedback.textContent='선생님이 응답을 확인했습니다.'+(event.memo?' '+event.memo:'');
            }else if(event.type==='SESSION_ENDED'){
              feedback.textContent='선생님이 진단을 종료했습니다. 이미 저장된 응답은 보존됩니다.';
              submit.disabled=true;session.status='ended';
            }
          });
        }catch(error){if(!stopped){feedback.textContent=error.message||'연결을 확인하고 다시 시도해 주세요.';feedback.className='error';}}
        finally{polling=false;}
      };
      timers.push(setInterval(poll,5000));
    });
  }
  const refresh=button('진단 목록 새로고침',loadSessions,true);box.append(refresh);
  loadSessions().catch(showError);
};
