'use strict';
async function cloudBackupPanel(parent){
 let policy=await api('backup-policy'),requestKey=null,activeRun=null;
 const box=card(parent,'내 온라인 백업 설정'),state=el('p',null,{role:'status'});box.append(state);
 empty(box,'학교에서 실제로 확인한 정책만 입력하세요. 미정 상태도 저장할 수 있습니다. 저장 내용은 내 계정에만 적용되며, 백업 자료의 미국 저장과 학교의 실제 승인 절차를 대신하지 않습니다.');
 const enabled=field(box,'정책 확인 후 온라인 백업 사용','cloudBackupEnabled',policy.enabled,'checkbox');
 enabled.checked=policy.enabled===true;
 const retention=field(box,'백업 보유 기간 상태','cloudBackupRetention','','select');
 [['undecided','아직 미정'],['confirmed','학교 기준 확인 완료']].forEach(([v,t])=>option(retention,v,t));retention.value=policy.retention.status;
 const days=field(box,'확정된 백업 보유 기간 (일)','cloudBackupDays',policy.retention.days||'','number');days.min=1;days.step=1;
 const basis=field(box,'보유 기간 확인 근거','cloudBackupBasis',policy.retention.basis||'','textarea');
 const hold=field(box,'자동 삭제 보류 요청','cloudBackupHold',policy.retention.manual_hold,'checkbox');
 hold.checked=policy.retention.manual_hold===true;
 const privacy=field(box,'백업 개인정보 처리 근거','cloudBackupPrivacy','','select');
 [['undecided','아직 미정'],['confirmed','확인 완료']].forEach(([v,t])=>option(privacy,v,t));privacy.value=policy.privacy_basis.status;
 const privacyNote=field(box,'개인정보 처리 근거·안내','cloudBackupPrivacyNote',policy.privacy_basis.note||'','textarea');
 const school=field(box,'학교 확인 상태','cloudBackupSchool','','select');
 [['unknown','아직 확인하지 않음'],['confirmed','필요한 확인을 마침'],['withdrawn','확인 철회']].forEach(([v,t])=>option(school,v,t));school.value=policy.school_confirmation.status;
 const schoolNote=field(box,'학교 확인 담당 역할·문서 등 근거','cloudBackupSchoolNote',policy.school_confirmation.source||'','textarea');
 const status=()=>{state.textContent=policy.schedulable?'정책이 확인되어 백업을 사용할 수 있습니다. 실행 결과는 아래 기록에서 확인하세요.':'미확정 정책: 자동 백업과 백업 생성을 사용하지 않습니다.';};status();
 box.append(button('내 백업 정책 저장',async()=>{
  policy=await api('backup-policy-save',{revision:policy.revision,enabled:enabled.checked,
   retention:{status:retention.value,days:days.value?Number(days.value):null,basis:basis.value,manual_hold:hold.checked},
   privacy_basis:{status:privacy.value,note:privacyNote.value},school_confirmation:{status:school.value,source:schoolNote.value}});
  status();notice('내 백업 설정을 저장했습니다.');
 }));
 empty(box,'온라인 백업은 교사 PC의 SQLite 백업과 다릅니다. 격리 복구 시험은 별도 임시 영역에서 검증 후 정리하며 실제 학급 자료를 덮어쓰지 않습니다. 보유 기간을 입력해도 서버 전체의 영구 잠금이나 자동 삭제가 임의로 활성화되지는 않습니다.');
 const runs=el('div');box.append(runs);
 async function refreshRuns(){
  const list=await api('backup-runs');runs.replaceChildren();
  if(!list.length){empty(runs,'백업 실행 기록이 없습니다.');return;}
  for(const run of list){const row=card(runs,stamp(run.created_at)+' · '+run.status);
   empty(row,'문서 '+run.documents+'개 · 파일 '+run.media_objects+'개'+(run.error_code?' · '+run.error_code:''));
   if(run.status==='running')row.append(button('이 백업 이어서 진행',async()=>{activeRun=run.run_id;requestKey=run.idempotency_key;await create();},true));
   if(run.status==='complete')row.append(button('백업 무결성 검증',async()=>{const result=await api('backup-preview',{run_id:run.run_id,verify_hashes:true});notice(result.verification.verified?'백업의 문서·파일 무결성을 확인했습니다.':'백업 검증 결과를 확인해 주세요.');},true),
    button('격리 영역에서 복구 시험',async()=>{if(!confirm('실제 자료를 바꾸지 않고 격리 영역에서 복구 시험 후 정리할까요?'))return;const result=await api('backup-rehearse',{run_id:run.run_id,target_namespace:'drill'+crypto.randomUUID().replaceAll('-','').slice(0,12)});notice(result.verified&&result.cleanup?.verified?'격리 복구와 시험 자료 정리를 확인했습니다.':'복구 또는 정리 검증이 완료되지 않았습니다. 운영자 확인이 필요합니다.');},true));
  }
 }
 async function create(){
  requestKey||=crypto.randomUUID();const result=await api('backup-create',{idempotency_key:requestKey,...(activeRun?{run_id:activeRun}:{})});
  activeRun=result.run_id;state.textContent=result.status==='complete'?'백업 생성·검증을 완료했습니다.':'백업을 나누어 처리 중입니다. 같은 실행을 이어서 진행해 주세요.';
  if(result.status==='complete'){requestKey=null;activeRun=null;}await refreshRuns();
 }
 box.append(button('내 자료 지금 백업 · 이어서 진행',create),button('실행 기록 새로고침',refreshRuns,true));
 if(teacherSetup?.cloud?.data_access_allowed)await refreshRuns();
}
const cloudOriginalOnboarding=onboardingView;
onboardingView=async function(parent){await cloudOriginalOnboarding(parent);await cloudBackupPanel(parent);};
