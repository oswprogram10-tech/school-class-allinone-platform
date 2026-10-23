(() => {
 'use strict';
 const params=new URLSearchParams(location.search),student=params.get('student')||'',tabId=crypto.randomUUID();
 const messages={LOGIN_INVALID:'아이디 또는 비밀번호를 확인해 주세요.',SESSION_EXPIRED:'입장 시간이 끝났어요. 다시 입장해 주세요.',CLASS_FORBIDDEN:'이 학급에 접근할 수 없습니다.',LESSON_FORBIDDEN:'이 수업 자료에 접근할 수 없습니다.',EDIT_CONFLICT:'다른 창에서 먼저 저장했습니다. 현재 편집 내용은 보존했으니 내보내기 후 최신 판본을 불러오세요.',CURRICULUM_REVIEW_REQUIRED:'학년·성취기준·자료 출처를 검수한 뒤 판본을 저장해 주세요.',PUBLISHED_REVISION_REQUIRED:'검수한 판본을 선택해 주세요.',TAB_REPLACED:'다른 창에서 다시 입장했어요. 이 창에서는 새로고침 후 이어갈 수 있습니다.',RUN_STALE:'종료되었거나 다른 회차의 요청입니다.',CLASS_FROZEN:'선생님이 잠시 멈췄어요.',NEED_TWO_STUDENTS:'학생이 두 명 이상 필요합니다.',SETUP_TOKEN_REQUIRED:'처음 등록 링크에 있는 등록 코드를 확인해 주세요.',STUDENT_CODE_INVALID:'학급 코드와 개인 입장 코드를 확인해 주세요.',UNSAFE_ROUTE:'통행이 막힌 구간을 지나는 프로그램입니다.',PAIR_NOT_ACTIVE:'짝을 기다리거나 두 역할을 모두 마친 상태입니다.',NAVIGATOR_REQUIRED:'안내자만 보낼 수 있는 요청입니다.',RUNNER_REQUIRED:'이동자·제작자만 할 수 있는 요청입니다.',ROUND_STALE:'역할이 바뀌었습니다. 현재 역할로 다시 진행해 주세요.',PAIR_BUSY:'진행 중인 짝은 두 역할을 마친 뒤 변경할 수 있습니다.',PAIR_SELECTION_INVALID:'서로 다른 두 학생을 골라 주세요.',TEACHER_REQUIRED:'교사만 사용할 수 있는 기능입니다.',RUN_ALREADY_ACTIVE:'이 학급은 수업이 진행 중입니다. 기존 회차를 종료한 뒤 다시 시작해 주세요.',USERNAME_EXISTS:'이미 사용 중인 아이디입니다.',INVITE_INVALID:'교사 초대 코드가 만료되었거나 이미 사용되었습니다.',PASSWORD_LENGTH:'비밀번호는 10~128자로 입력해 주세요.',ROSTER_SIZE:'학생 표시 이름을 2~30명 입력해 주세요.',RATE_LIMIT:'요청이 잠시 많아졌어요. 잠시 후 다시 시도해 주세요.',STATE_WRITE_FAILED:'자료를 저장하지 못했습니다. 서버의 저장 공간과 쓰기 권한을 확인해 주세요.',TEACHER_MUST_OPEN_CLASS:'선생님이 먼저 이 학급의 교사 화면을 열어 주세요.'};
 async function request(route,{method='GET',data,headers={}}={}){
  const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),12000);let response;try{response=await fetch('api/'+route,{signal:controller.signal,method,credentials:'same-origin',headers:{'X-EduWorld-Request':'1',...(student?{'X-EduWorld-Student':student}:{}),'X-EduWorld-Tab':tabId,...(data!==undefined?{'Content-Type':'application/json'}:{}),...headers},...(data!==undefined?{body:JSON.stringify(data)}:{})});
  const value=await response.json();if(!response.ok){const error=Error(messages[value.error]||value.error||'요청을 처리하지 못했어요.');error.code=value.error;error.status=response.status;throw error;}return value;}catch(error){if(error.name==='AbortError')throw Error('응답이 늦어지고 있어요. 연결 상태를 확인한 뒤 다시 시도해 주세요.');throw error;}finally{clearTimeout(timeout);}
 }
 function events(classId,onState,onBlocked,onError){
  const query=new URLSearchParams({classId,tabId,...(student?{student}:{})});const stream=new EventSource('api/events?'+query,{withCredentials:true});
  stream.onmessage=event=>{try{onState(JSON.parse(event.data));}catch(error){onError?.(error);}};
  stream.addEventListener('blocked',event=>{stream.close();onBlocked?.(JSON.parse(event.data));});stream.onerror=()=>onError?.(Error('연결을 다시 확인하고 있어요.'));return stream;
 }
 function download(filename,value,type='application/json'){const url=URL.createObjectURL(new Blob([typeof value==='string'?value:JSON.stringify(value,null,2)],{type}));const link=document.createElement('a');link.href=url;link.download=filename;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
 window.addEventListener('pageshow',event=>{if(event.persisted&&document.body.classList.contains('room'))location.reload();});
 window.EduApi={request,events,download,tabId,student,messages};
})();
