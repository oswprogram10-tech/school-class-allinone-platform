'use strict';
const BACKUP_KST_OFFSET=540,BACKUP_WEEKDAYS=['mon','tue','wed','thu','fri','sat','sun'],BACKUP_WEEKDAY_NAMES={mon:'월요일',tue:'화요일',wed:'수요일',thu:'목요일',fri:'금요일',sat:'토요일',sun:'일요일'};
// Label for a whole-hour time such as '13:00' (hour 0 and 12 get the midnight/noon wording).
function kstTimeLabel(value){
 const hour=Number(String(value||'').split(':')[0]);
 if(!Number.isInteger(hour)||hour<0||hour>23)return String(value||'');
 if(hour===0)return '오전 0시(자정)';
 if(hour===12)return '오후 12시(정오)';
 return (hour<12?'오전 ':'오후 ')+(hour<12?hour:hour-12)+'시';
}
// Shows a saved schedule in Korean time. The server keeps whatever timezone was saved; the screen
// converts it, and saving always writes UTC+09:00 on the hour.
function backupScheduleToKst(schedule){
 const current=schedule||{},zone=String(current.timezone||'UTC').trim()||'UTC',match=/^(\d{1,2}):(\d{2})$/.exec(String(current.time_of_day||'00:00'));
 let hour=match?Number(match[1]):0,minute=match?Number(match[2]):0,offset=null,note='';
 const notes=[];
 if(zone==='UTC'||zone==='UTC+00:00'||zone==='UTC-00:00')offset=0;
 else if(zone==='Asia/Seoul')offset=BACKUP_KST_OFFSET;
 else{const parts=/^UTC([+-])(\d{2}):(\d{2})$/.exec(zone);if(parts)offset=(parts[1]==='-'?-1:1)*(Number(parts[2])*60+Number(parts[3]));}
 let weekday=BACKUP_WEEKDAYS.includes(current.weekday)?current.weekday:'mon';
 if(offset===null)notes.push('저장된 시간대: '+zone+'. 저장하면 한국 시간으로 바뀝니다.');
 else{
  const total=hour*60+minute-offset+BACKUP_KST_OFFSET,shift=Math.floor(total/1440),minutes=((total%1440)+1440)%1440;
  hour=Math.floor(minutes/60);minute=minutes%60;
  weekday=BACKUP_WEEKDAYS[((BACKUP_WEEKDAYS.indexOf(weekday)+shift)%7+7)%7];
 }
 if(minute!==0)notes.push('저장하면 정각으로 맞춰집니다.');
 note=notes.join(' ');
 return {time_of_day:String(hour).padStart(2,'0')+':00',weekday,note};
}
if(typeof window!=='undefined')window.ThinkGrowBackupUi={backupScheduleToKst,kstTimeLabel};
async function cloudBackupPanel(parent){
 let policy=await api('backup-policy'),requestKey=null,activeRun=null;
 const box=card(parent,'내 온라인 백업 설정'),state=el('p',null,{role:'status'});box.append(state);
 helpNote(box,'학교에서 실제로 확인한 정책만 입력하세요. 여기서 저장하는 값은 내 선택이며 학교 승인 자체가 아닙니다.','미정 상태도 저장할 수 있습니다. 저장 내용은 내 계정에만 적용되며, 백업 자료의 미국 저장과 학교의 실제 승인 절차를 대신하지 않습니다.');
 const enabled=field(box,'정책 확인 후 온라인 백업 사용','cloudBackupEnabled',policy.enabled,'checkbox');
 enabled.checked=policy.enabled===true;
 const closeBackup=field(box,'수업 종료 때 추가 백업(선택)','cloudBackupOnLessonClose',policy.backup_on_lesson_close===true,'checkbox');
 closeBackup.checked=policy.backup_on_lesson_close===true;
 const syncCloseBackup=()=>{closeBackup.disabled=enabled.checked!==true;};
 enabled.addEventListener('change',syncCloseBackup);syncCloseBackup();
 helpNote(box,'켜면 수업 종료 직후 내 계정 자료를 백업합니다.','백업이 길어지거나 잠시 실패하면 서버가 이어서 처리합니다. 수업별 상태는 오늘 화면의 \'수업 열고 마치기\'에서 확인할 수 있습니다. 정책이 미확정이면 실행하지 않습니다.');
 const schedule=policy.schedule||{};
 empty(box,'아래 자동 백업 주기·시각은 내 계정에만 적용됩니다. 정한 한국 시각이 지난 뒤 첫 점검 때 그 기간에 한 번만 실행합니다.');
 const cadence=field(box,'자동 백업 주기','cloudBackupCadence','','select');
 [['daily','매일 1회'],['weekly','매주 1회']].forEach(([v,t])=>option(cadence,v,t));
 cadence.value=schedule.cadence==='weekly'?'weekly':'daily';
 const weekday=field(box,'자동 백업 요일(매주 선택 시 사용)','cloudBackupWeekday','','select');
 [['mon','월요일'],['tue','화요일'],['wed','수요일'],['thu','목요일'],['fri','금요일'],['sat','토요일'],['sun','일요일']].forEach(([v,t])=>option(weekday,v,t));
 const timeOfDay=field(box,'자동 백업 시각 (한국 시간)','cloudBackupTime','','select');
 for(let hour=0;hour<24;hour+=1){const value=String(hour).padStart(2,'0')+':00';option(timeOfDay,value,kstTimeLabel(value));}
 const timeNote=el('p','',{className:'muted',hidden:true});box.append(timeNote);
 const applySchedule=saved=>{const kst=backupScheduleToKst(saved);weekday.value=kst.weekday;timeOfDay.value=kst.time_of_day;timeNote.textContent=kst.note;timeNote.hidden=!kst.note;};
 applySchedule(schedule);
 const showWeekly=()=>{weekday.disabled=cadence.value!=='weekly';};
 cadence.addEventListener('change',showWeekly);showWeekly();
 const retention=field(box,'백업 보유 기간 상태','cloudBackupRetention','','select');
 [['undecided','아직 미정'],['confirmed','학교 기준 확인 완료']].forEach(([v,t])=>option(retention,v,t));
 retention.value=policy.retention.status;
 const days=field(box,'확정된 백업 보유 기간 (일)','cloudBackupDays',policy.retention.days||'','number');days.min=1;days.step=1;
 const basis=field(box,'보유 기간 확인 근거','cloudBackupBasis',policy.retention.basis||'','textarea');
 helpNote(box,'보유 기간과 근거는 내가 선언·확인하는 값입니다. 만료 백업은 검토 목록에 표시되며 자동 삭제되지 않습니다.','교사가 백업별로 내용을 확인하고 삭제를 승인해야 하며, Cloud Storage 잠금·객체별 보존 만료·보류 상태도 서버가 다시 검사합니다. 저장소의 Soft Delete가 켜져 있으면 삭제 후에도 제공자 보유 기간 동안 복구 가능 상태가 남을 수 있습니다.');
 const hold=field(box,'만료 백업 삭제 검토 보류(전역 잠금 정책은 변경하지 않음)','cloudBackupHold',policy.retention.manual_hold,'checkbox');
 hold.checked=policy.retention.manual_hold===true;
 const privacy=field(box,'백업 개인정보 처리 근거','cloudBackupPrivacy','','select');
 [['undecided','아직 미정'],['confirmed','확인 완료']].forEach(([v,t])=>option(privacy,v,t));
 privacy.value=policy.privacy_basis.status;
 const privacyNote=field(box,'개인정보 처리 근거·안내','cloudBackupPrivacyNote',policy.privacy_basis.note||'','textarea');
 const school=field(box,'학교 확인 상태','cloudBackupSchool','','select');
 [['unknown','아직 확인하지 않음'],['confirmed','필요한 확인을 마침'],['withdrawn','확인 철회']].forEach(([v,t])=>option(school,v,t));
 school.value=policy.school_confirmation.status;
 const schoolNote=field(box,'학교 확인 담당 역할·문서 등 근거','cloudBackupSchoolNote',policy.school_confirmation.source||'','textarea');
 helpNote(box,'학교 확인 상태와 근거는 내가 임의로 승인을 만들 수 없습니다.','확인을 철회하면 자동 백업이 즉시 중단됩니다. 개인정보 처리 근거와 학교 확인이 모두 확인 상태이고 보유 기간·근거가 확정되어야 자동 백업과 백업 생성을 사용할 수 있습니다.');
 let createButton=null;
 const status=()=>{const current=policy.schedule||{},kst=backupScheduleToKst(current);state.textContent=policy.schedulable?'정책이 확인되었습니다. 자동 백업은 '+(current.cadence==='weekly'?'매주 '+BACKUP_WEEKDAY_NAMES[kst.weekday]:'매일')+' 한국 시간 '+kstTimeLabel(kst.time_of_day)+' 이후 첫 점검에 한 번 실행됩니다. 실행 결과는 아래 기록에서 확인하세요.':'미확정 정책: 자동 백업과 백업 생성을 사용하지 않습니다.';};status();
 box.append(button('내 백업 정책 저장',async()=>{
  policy=await api('backup-policy-save',{revision:policy.revision,enabled:enabled.checked,backup_on_lesson_close:closeBackup.checked,
   schedule:{cadence:cadence.value,timezone:'UTC+09:00',time_of_day:timeOfDay.value,weekday:weekday.value},
   retention:{status:retention.value,days:days.value?Number(days.value):null,basis:basis.value,manual_hold:hold.checked},
   privacy_basis:{status:privacy.value,note:privacyNote.value},school_confirmation:{status:school.value,source:schoolNote.value}});
  applySchedule(policy.schedule);status();if(createButton)createButton.disabled=!policy.schedulable||!teacherSetup?.cloud?.data_access_allowed;
  if(createButton&&teacherSetup?.cloud?.data_access_allowed)await refreshRuns();notice('내 백업 설정을 저장했습니다.');
 }));
 if(!teacherSetup?.cloud?.data_access_allowed){empty(box,'학교 확인이 완료되기 전에는 백업 정책만 설정할 수 있습니다.');return;}
 helpNote(box,'실제 자료는 그대로 두고, 백업이 제대로 복구되는지 따로 열어 확인합니다.','실제 복구는 확인한 누락 자료만 추가하고 기존 자료를 덮어쓰거나 삭제하지 않습니다. 충돌·한도 초과가 있으면 중단되며 서비스 유지보수 중에만 실행됩니다. 계정·권한·개인정보 승인·게임 실행 상태 등은 복구하지 않습니다.');
 const runs=el('div');box.append(runs);
 const expiryPanel=card(box,'보유 기간 만료 백업 검토'),expiryRows=el('div');expiryPanel.append(expiryRows);
 const expiryReason={manual_hold:'교사가 삭제 검토를 보류했습니다.',storage_retention_active:'Cloud Storage의 잠금 보존 기간이 아직 끝나지 않았습니다.',
  BACKUP_STORAGE_RETENTION_UNKNOWN:'저장소의 만료 시각을 확인할 수 없습니다.',BACKUP_STORAGE_HOLD:'저장소 객체에 별도 보류가 걸려 있습니다.',
  BACKUP_STORAGE_CHECK_FAILED:'저장소 상태를 확인할 수 없습니다.',BACKUP_BUCKET_NOT_LOCKED:'백업 버킷 잠금 상태가 확인되지 않았습니다.',
  BACKUP_BUCKET_UNAVAILABLE:'백업 버킷에 연결할 수 없습니다.',BACKUP_DELETE_POLICY_CHANGED:'삭제 승인 이후 보존 정책이 변경되어 다시 검토해야 합니다.',
  BACKUP_DELETE_OBJECT_MISSING:'백업 객체가 없어 안전 검증이 중단되었습니다.',BACKUP_DELETE_GENERATION_CHANGED:'백업 객체가 바뀌어 안전 검증이 중단되었습니다.'};
 async function refreshExpiryReview(){
  const review=await api('backup-expiry-review');expiryRows.replaceChildren();
  if(!review.configured){empty(expiryRows,'확인된 백업 보유 기간과 근거를 먼저 저장해야 만료 여부를 판정할 수 있습니다.');return;}
  if(!review.items.length){empty(expiryRows,'현재 검토할 만료 백업이 없습니다. 만료된 백업도 자동으로 삭제하지 않습니다.');return;}
  review.items.forEach(item=>{
   const row=card(expiryRows,stamp(item.completed_at)+' · 보유 기간 '+item.retention_days+'일 경과');
   empty(row,`실행 ${item.run_id} · 문서 ${item.documents}개 · 파일 ${item.media_objects}개 · 보관 객체 ${item.object_count}개`);
   if(item.ready){
    row.append(button('이 백업 삭제 승인·실행',async()=>{
     const yes=await appConfirm(`보유 기간이 지난 백업(${stamp(item.completed_at)} 완료, 객체 ${item.object_count}개)을 지웁니다. 지운 백업은 되돌릴 수 없습니다.`,{okLabel:'삭제',danger:true});
     if(!yes)return;
     const result=await api('backup-expiry-delete',{run_id:item.run_id,plan_sha256:item.plan_sha256,confirmed:true});
     notice(`백업 ${result.status==='deleted'?'삭제 완료':'확인 필요'} · 객체 ${result.deleted_objects||0}개. ${result.note||''}`);
     await refreshRuns();await refreshExpiryReview();
    },true));
   }else row.append(el('p',expiryReason[item.reason]||'저장소 또는 보존 조건을 충족하지 않아 삭제할 수 없습니다.',{className:'muted'}),
    ...(item.blocked_until?[el('p','저장소 보존 만료 예정: '+stamp(item.blocked_until),{className:'muted'})]:[]));
  });
 }
 let runList=[],runsShown=10;
 async function refreshRuns(){runList=await api('backup-runs');renderRuns();}
 function renderRuns(){
  runs.replaceChildren();
  if(!runList.length){empty(runs,'백업 실행 기록이 없습니다.');return;}
  empty(runs,'백업 기록 '+runList.length+'개 · 최근 순');
  for(const run of runList.slice(0,runsShown)){const row=card(runs,stamp(run.created_at)+' · '+statusText(run.status));
   empty(row,(run.source==='lesson-close'?'수업 종료 백업 · ':'')+'문서 '+run.documents+'개 · 파일 '+run.media_objects+'개'+(run.error_code?' · '+run.error_code:''));
   if(run.status==='running')row.append(button('이 백업 이어서 진행',async()=>{activeRun=run.run_id;requestKey=run.idempotency_key;await create();},true));
    if(run.status==='complete')row.append(button('백업 무결성 검증',async()=>{const result=await api('backup-preview',{run_id:run.run_id,verify_hashes:true}),plan=result.restore_plan;notice(result.verification.verified?'백업 무결성 확인 완료'+(plan?` · 복구 누락 문서 ${plan.documents.missing}개, 파일 ${plan.media.missing}개${plan.blocked?' · 복구 계획 차단':''}`:''):'백업 검증 결과를 확인해 주세요.');},true),
     button('복구 미리 해 보기',async()=>{if(!await appConfirm('실제 자료는 그대로 두고 복구를 미리 해 본 뒤 정리합니다.',{okLabel:'시험하기'}))return;const result=await api('backup-rehearse',{run_id:run.run_id,target_namespace:'drill'+crypto.randomUUID().replaceAll('-','').slice(0,12)});notice(result.verified&&result.cleanup?.verified?'복구 미리 해 보기와 시험 자료 정리를 확인했습니다.':'복구 또는 정리 검증이 완료되지 않았습니다. 운영자 확인이 필요합니다.');},true),
     button('누락 자료 복구 계획 확인',async()=>{
      const preview=await api('backup-preview',{run_id:run.run_id,verify_hashes:true}),plan=preview.restore_plan;
      if(!preview.verification.verified||!plan){notice('백업 검증을 통과하지 못해 복구 계획을 만들지 않았습니다.');return;}
      if(plan.blocked){notice('기존 자료 충돌 또는 복구 한도 때문에 진행할 수 없습니다. 현재 자료는 변경되지 않았습니다.');return;}
      if(!plan.documents.missing&&!plan.media.missing){notice('복구할 누락 자료가 없습니다. 기존 자료는 변경되지 않았습니다.');return;}
      const confirmText=`복구 문서 ${plan.documents.missing}개와 복구 파일 ${plan.media.missing}개(${plan.media.bytes}바이트)를 추가합니다. 기존 자료는 덮어쓰거나 삭제하지 않습니다.`;
      if(!await appConfirm(confirmText,{okLabel:'복구하기',danger:true}))return;
      const operationId=crypto.randomUUID().replaceAll('-','');
      const restored=await api('backup-restore',{run_id:run.run_id,confirm_run_id:run.run_id,plan_sha256:plan.plan_sha256,operation_id:operationId});
      notice(`복구 ${restored.status==='complete'?'완료':'미실행'} · 문서 ${restored.restored_documents}개 · 파일 ${restored.restored_media}개`);
      await refreshRuns();
     },true));
  }
  if(runList.length>runsShown)runs.append(button('이전 기록 10개 더 보기 (남은 '+(runList.length-runsShown)+'개)',()=>{runsShown+=10;renderRuns();},true));
 }
 async function create(){
  requestKey||=crypto.randomUUID();const result=await api('backup-create',{idempotency_key:requestKey,...(activeRun?{run_id:activeRun}:{})});
  activeRun=result.run_id;state.textContent=result.status==='complete'?'백업 생성·검증을 완료했습니다.':'백업을 나누어 처리 중입니다. 같은 실행을 이어서 진행해 주세요.';
  if(result.status==='complete'){requestKey=null;activeRun=null;}await refreshRuns();
 }
 createButton=button('내 자료 지금 백업 · 이어서 진행',create);createButton.disabled=!policy.schedulable||!teacherSetup?.cloud?.data_access_allowed;
 box.append(createButton,button('실행 기록 새로고침',refreshRuns,true));
 if(teacherSetup?.cloud?.data_access_allowed){await Promise.all([refreshRuns(),refreshExpiryReview()]);}
}
// The backup settings card now lives only in 설정 → 계정·데이터·백업 (recordsView calls
// cloudBackupPanel). Onboarding keeps one pointer so a new teacher still finds it; it opens that screen at the
// '기록·백업' card (the teacher card menu shows that card, as it shows one card at a time).
const cloudOriginalOnboarding=onboardingView;
onboardingView=async function(parent){
 await cloudOriginalOnboarding(parent);
 const box=card(parent,'온라인 백업·이메일 인증');
 box.append(el('p','온라인 백업 설정과 내 이메일 인증은 설정 → 계정·데이터·백업 한곳에서 합니다.',{className:'muted'}),button('계정·데이터·백업 열기',async()=>{await render('records');document.getElementById('settings-records')?.scrollIntoView({block:'start'});},true));
};
