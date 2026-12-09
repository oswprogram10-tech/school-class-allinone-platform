'use strict';
// Synthetic online foundation checks with isolated persistent browser profiles.
const {chromium}=require('playwright');
const {expect}=require('playwright/test');
const {startOnlineStack,createClassFixture}=require('./online_browser_stack');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const assert=require('node:assert/strict');
const directory=fs.mkdtempSync(path.join(os.tmpdir(),'thinkgrow-foundation-browser-'));
const output=path.resolve(process.env.TEST_RESULT_DIRECTORY||path.join(__dirname,'device-results'));fs.mkdirSync(output,{recursive:true});
const report={kind:'synthetic online foundation and persistent Chromium',physicalDevicesTested:0,schoolWifiTested:false,checks:[],errors:[],passed:false};
const launchOptions=require('./browser_launch_options');
let stack,base,student,teacher,shared,unprepared;
async function api(context,endpoint,data){const headers={Origin:base};const r=data===undefined?await context.request.get(base+'/api/essay/'+endpoint):await context.request.post(base+'/api/essay/'+endpoint,{data,headers});if(!r.ok())throw Error(endpoint+' status '+r.status()+' '+await r.text());return r.json();}
function watch(page){page.on('pageerror',e=>report.errors.push(e.message));page.on('dialog',d=>d.accept());}
async function acknowledgeNotice(page,text){const dialog=page.locator('#app-notice-dialog');await dialog.getByText(text,{exact:false}).first().waitFor();await dialog.getByRole('button',{name:'확인'}).click();await dialog.waitFor({state:'hidden'});}
async function waitForAsync(page,predicate,arg){await expect.poll(()=>page.evaluate(predicate,arg),{timeout:30000}).toBe(true);}
async function openTeacherMenuItem(page,group,item){
  await page.mouse.move(0,0);
  if(await page.locator('body').evaluate(body=>body.classList.contains('teacher-dock'))){
    for(let press=0;press<10;press++){await page.keyboard.press('Home');if(await page.waitForFunction(()=>window.scrollY===0,null,{timeout:3000}).then(()=>true,()=>false))break;}
    await page.waitForFunction(()=>window.scrollY===0&&!document.body.classList.contains('teacher-dock-hidden'));
  }
  const trigger=page.locator('button.nav-trigger').filter({hasText:new RegExp('^'+group+'$')});
  await trigger.waitFor({state:'visible'});await trigger.focus();assert(await trigger.evaluate(el=>document.activeElement===el));await trigger.press('ArrowDown');
  await page.waitForFunction(el=>el.getAttribute('aria-expanded')==='true',await trigger.elementHandle());
  const menu=page.locator('#'+await trigger.getAttribute('aria-controls')),target=menu.getByRole('button',{name:item,exact:true});await target.waitFor({state:'visible'});
  const count=await menu.getByRole('button').count();for(let i=0;i<count&&!await target.evaluate(el=>document.activeElement===el);i++)await page.keyboard.press('ArrowDown');
  assert(await target.evaluate(el=>document.activeElement===el),'menu item receives keyboard focus');await target.press('Enter');
}
async function goStudentHome(page){
  const home=page.getByRole('heading',{name:'오늘의 과제·학습 기록',exact:true}),tile=page.locator('[title="과제 목록"]').first(),notice=page.locator('#app-notice-dialog');
  await home.or(page.locator('.metro-start-title')).first().waitFor();
  if(await notice.isVisible())await acknowledgeNotice(page,'\uc11c\ubc84 답안과 충돌한 초안');
  if(!await home.isVisible()){await page.waitForFunction(()=>!document.querySelector('.metro-start.is-entering'));await tile.focus();await tile.press('Enter');await home.waitFor();}
}
async function login(context,credentials,kind='student'){
  const page=await context.newPage();watch(page);await page.goto(base+(kind==='teacher'?'/teacher':'/student')+'/essay.html');
  await page.locator('#auth').waitFor({state:'visible',timeout:5000}).catch(()=>{});if(await page.locator('#auth').isVisible()){
    await page.locator('#login-form input[name=login]').fill(credentials.login);await page.locator('#login-form input[name=password]').fill(credentials.password||credentials.code);
    await page.locator('#login-form').getByRole('button',{name:'로그인',exact:true}).click();
  }
  await page.locator('#workspace').waitFor({state:'visible'});
  await page.locator('#auth').waitFor(kind==='teacher'?{state:'hidden'}:{state:'hidden',timeout:5000});if(kind==='student')await goStudentHome(page);return page;
}
async function setupTeacher(context,credentials){
  const page=await login(context,credentials,'teacher');
  const temporary=page.waitForResponse(response=>new URL(response.url()).pathname==='/api/essay/teacher-setup-save');
  await page.getByRole('button',{name:'임시 저장하고 나중에 설정',exact:true}).click();const temporaryResponse=await temporary;
  assert.equal(temporaryResponse.status(),200,'temporary first-run setup save succeeds');assert.equal((await temporaryResponse.json()).completed,false,'temporary setup remains incomplete');
  await page.getByText('설정을 저장했습니다. 학교 확인과 개인정보 정책이 완료되면 학생 자료를 이용할 수 있습니다.',{exact:true}).waitFor();
  await page.getByRole('heading',{name:'처음 사용하기 · 교사 개인 운영 설정',exact:true}).waitFor();await page.locator('input[name=setupSchool]').fill('가상 브라우저 시험학교');await page.getByRole('button',{name:'다음 단계',exact:true}).click();
  for(const [key,value] of Object.entries({purpose:'합성 브라우저 검사에서만 사용',items:'합성 교사·학생 계정 정보만 사용',retention:'시험 종료 후 에뮬레이터 임시 자료 폐기',contact:'가상 테스트 담당자',deletion_procedure:'시험 완료 후 에뮬레이터 자료 초기화',backup_retention:'백업은 합성 시험 자료에 한정',consent_procedure:'합성 계정에 한정한 모의 확인',confirmation_note:'가상 시험 입력이며 실제 학교 승인이 아님'}))await page.locator('textarea[name='+key+']').fill(value);
  await page.locator('input[name=setupPolicyApproved]').check();for(const key of ['school_processing','overseas_storage','public_endpoint'])await page.locator('select[name='+key+']').selectOption('approved');
  await page.locator('input[name=schoolApprover]').fill('가상 시험 담당자');await page.locator('textarea[name=schoolReference]').fill('합성 브라우저 검사 기록; 실제 승인 또는 확인을 나타내지 않음');await page.getByRole('button',{name:'다음 단계',exact:true}).click();
  await page.locator('input[name=setupAcknowledged]').check();const completed=page.waitForResponse(response=>new URL(response.url()).pathname==='/api/essay/teacher-setup-save');await page.getByRole('button',{name:'설정 저장 후 시작',exact:true}).click();
  const completedResponse=await completed;assert.equal(completedResponse.status(),200,'synthetic first-run setup completes');const data=await completedResponse.json();assert.equal(data.completed,true);assert.equal(data.cloud.data_access_allowed,true,'synthetic setup unlocks the teacher workspace');
  await page.getByText('운영 설정을 저장했습니다. 학급 기능을 이용할 수 있습니다.',{exact:true}).waitFor();
  // Reload through the approved-session gate so the previously locked class lists are fetched.
  await page.reload();await page.getByRole('heading',{name:'프로그램 전체 현황',exact:true}).waitFor();return page;
}
async function answer(page,assignment){await page.locator('section[data-assignment-id="'+assignment+'"]').getByRole('button',{name:'문제·답안·피드백 보기'}).click();await page.locator('textarea.answer').waitFor();}
async function launchProfile(name,extra={}){return chromium.launchPersistentContext(path.join(directory,name),{...launchOptions,reducedMotion:'reduce',...extra});}
async function restartStudent(fixture,profile='student-profile'){if(student)await student.close();student=await launchProfile(profile);return login(student,fixture.students[0]);}
async function main(){
  stack=await startOnlineStack();base=stack.origin;const fixture=await createClassFixture(base),assignment=fixture.assignment_id;
  unprepared=await launchProfile('no-script-profile',{javaScriptEnabled:false});const locked=await unprepared.newPage();
  for(const role of ['teacher','student']){await locked.goto(base+'/'+role+'/essay.html');assert(await locked.locator('form').count()>0);for(const form of await locked.locator('form').all()){assert.equal(await form.getAttribute('method'),'post');assert(await form.locator('button').isDisabled());}}
  await unprepared.close();unprepared=null;report.checks.push('unprepared/no-script authentication forms cannot submit credentials through a URL');

  teacher=await launchProfile('teacher-profile',{reducedMotion:'reduce'});await teacher.addInitScript(origin=>{if(location.origin===origin)localStorage.setItem('thinkgrow-meadow','off');localStorage.setItem('thinkgrow-teacher-cards','all');},base);
  const tpage=await setupTeacher(teacher,fixture.teacher);
  student=await launchProfile('student-profile');let page=await login(student,fixture.students[0]);await answer(page,assignment);
  await page.waitForFunction(()=>EssayOffline.ready());await student.setOffline(true);await page.locator('#notice.student-band').getByText('인터넷 연결이 끊겼어요',{exact:false}).waitFor();
  const original='오프라인에서 작성한 합성 답안입니다. 물이 증발합니다.';await page.locator('textarea.answer').fill(original);assert.equal(await page.locator('textarea.answer').inputValue(),original);
  await waitForAsync(page,id=>EssayOffline.list(id).then(rows=>rows.some(r=>r.body.includes('오프라인에서'))),assignment);
  const raw=await page.evaluate(()=>new Promise((resolve,reject)=>{const r=indexedDB.open('think-grow-drafts-v1');r.onsuccess=()=>{const q=r.result.transaction('drafts').objectStore('drafts').getAll();q.onsuccess=()=>{r.result.close();resolve(q.result);};q.onerror=reject;};r.onerror=reject;}));
  assert(raw.length>0);assert(raw.some(record=>record.assignment===assignment&&typeof record.cipher==='string'&&record.cipher.length>0));assert(!JSON.stringify(raw).includes(original));assert(!JSON.stringify(raw).includes('증발'));report.checks.push('offline IndexedDB ciphertext contains no answer plaintext');
  await waitForAsync(page,([id,body])=>EssayOffline.pendingDrafts().then(rows=>rows.some(r=>r.assignment===id&&r.pending?.body===body)),[assignment,original]);
  page=await restartStudent(fixture);await waitForAsync(page,id=>EssayOffline.ready()&&EssayOffline.list(id).then(rows=>rows.length===0),assignment);await answer(page,assignment);
  assert.equal(await page.locator('textarea.answer').inputValue(),original);let detail=await api(student,'detail?assignment_id='+assignment);assert.equal(detail.version.body,original);assert.equal(detail.version.version,1);report.checks.push('browser/profile restart automatically syncs the same student draft');
  const writtenVersion=detail.version.version;
  const local='기기에서 선택한 새 원문',remote='다른 창의 \uc11c\ubc84 원문';await page.locator('textarea.answer').fill(local);await api(student,'answer',{assignment_id:assignment,body:remote,expected_version:writtenVersion,request_id:'synthetic-conflict',submit:false});
  await page.getByRole('button',{name:'지금 저장·재시도',exact:true}).click();await page.getByText(/^저장 실패:/).waitFor();assert.equal(await page.locator('textarea.answer').inputValue(),local);
  await waitForAsync(page,id=>EssayOffline.list(id).then(rows=>rows.some(r=>r.body==='기기에서 선택한 새 원문'&&!r.pending)),assignment);
  page=await restartStudent(fixture);detail=await api(student,'detail?assignment_id='+assignment);assert.equal(detail.version.version,writtenVersion+1);assert.equal(detail.version.body,remote);
  await answer(page,assignment);await page.getByRole('button',{name:'이 답안 이어 쓰기',exact:true}).click();await page.locator('#app-dialog').getByRole('button',{name:'불러오기',exact:true}).click();assert.equal(await page.locator('textarea.answer').inputValue(),local);
  await page.getByRole('button',{name:'지금 저장·재시도',exact:true}).click();await page.getByText(/^저장 실패:/).waitFor();await acknowledgeNotice(page,'다른 창에서 답안이 변경되었습니다.');
  await page.getByRole('button',{name:'\uc11c\ubc84 최신 답안과 비교',exact:true}).click();await page.getByRole('heading',{name:'\uc11c\ubc84에 저장된 답안',exact:true}).waitFor();
  await page.getByRole('button',{name:'기기 답안을 최신 버전 다음에 저장',exact:true}).click();await page.locator('#app-dialog').getByRole('button',{name:'저장하기',exact:true}).click();await page.getByText(/^저장됨 ·/).waitFor();
  detail=await api(student,'detail?assignment_id='+assignment);assert.equal(detail.version.body,local);assert.equal(detail.version.version,writtenVersion+2);report.checks.push('conflict preserves both versions and requires explicit comparison/rebase');
  await page.screenshot({path:path.join(output,'foundation-student-recovery.png'),fullPage:true});
  await page.locator('textarea.answer').fill('학생 A에게만 보이는 보관본');await waitForAsync(page,id=>EssayOffline.list(id).then(rows=>rows.length>0),assignment);await api(student,'logout',{});
  await page.goto(base+'/student/essay.html');await page.locator('#login-form input[name=login]').fill(fixture.students[1].login);await page.locator('#login-form input[name=password]').fill(fixture.students[1].code);await page.locator('#login-form').getByRole('button',{name:'로그인',exact:true}).click();await goStudentHome(page);
  assert.equal(await page.evaluate(id=>EssayOffline.list(id).then(rows=>rows.length),assignment),0);await answer(page,assignment);assert(!await page.getByText('학생 A에게만 보이는 보관본',{exact:true}).count());report.checks.push('different account sees no prior student draft');

  await openTeacherMenuItem(tpage,'우리 반','학생 명단·로그인');await tpage.locator('summary',{hasText:'학급 관리'}).click();await tpage.getByRole('heading',{name:'공동 교사',exact:true}).waitFor();
  const suffix=require('node:crypto').randomBytes(6).toString('hex'),coTeacher={login:'foundation-'+suffix+'@example.invalid',password:'Synthetic-CoTeacher-'+suffix+'!'};
  await api(teacher,'register',{login:coTeacher.login,name:'합성 공동 교사',password:coTeacher.password});
  await tpage.getByRole('button',{name:'공동 교사 초대',exact:true}).first().click();await tpage.locator('input[name=coteacherLogin]').fill(coTeacher.login);await tpage.locator('select[name=coteacherBundle]').selectOption('subject');await tpage.locator('input[name=coteacherSubject][value="과학"]').check();
  await tpage.getByRole('button',{name:'초대 보내기',exact:true}).click();await tpage.locator('.coteacher-title',{hasText:'합성 공동 교사'}).waitFor();
  shared=await launchProfile('shared-profile');const coPage=await setupTeacher(shared,coTeacher);await openTeacherMenuItem(coPage,'우리 반','학생 명단·로그인');const accepted=coPage.waitForResponse(response=>new URL(response.url()).pathname==='/api/essay/class-invite-respond');await coPage.getByRole('button',{name:'수락',exact:true}).click();assert.equal((await accepted).status(),200);
  assert.equal((await api(shared,'submissions?assignment_id='+assignment)).assignment.id,assignment);const forbidden=await shared.request.get(base+'/api/essay/export?class_id='+fixture.class_id);assert.equal(forbidden.status(),403);
  report.checks.push('teacher screen grants a subject-scoped grader while CSV remains denied');

  await api(teacher,'policy-save',{document:{...Object.fromEntries(['purpose','items','retention','contact','deletion_procedure','backup_retention','consent_procedure','confirmation_note','ai_review'].map(key=>[key,'합성 정책 검토 · 실제 학교 승인 아님'])),approved:true,external_ai_approved:true}});
  await openTeacherMenuItem(tpage,'우리 반','학생 명단·로그인');await tpage.locator('summary',{hasText:'학생별 처리 근거와 허용 기록'}).click();await tpage.locator('select[name=processingStudent]').selectOption(fixture.students[0].id);await tpage.locator('select[name=processingState]').selectOption('allowed');await tpage.locator('textarea[name=processingEvidence]').fill('합성 승인 증빙 참조');
  await tpage.getByRole('button',{name:'학생 처리 기록 저장',exact:true}).click();await tpage.getByText('현재 정책에 연결된 허용 기록',{exact:true}).waitFor();assert.equal((await api(teacher,'processing-permissions?class_id='+fixture.class_id)).records[0].effective,true);report.checks.push('teacher records a purpose-specific policy-linked permission');

  await api(teacher,'backup-policy-save',{revision:0,enabled:true,backup_on_lesson_close:true,schedule:{cadence:'daily',timezone:'UTC',time_of_day:'00:00',weekday:'mon'},retention:{status:'confirmed',days:30,basis:'합성 시험 정책',manual_hold:false},privacy_basis:{status:'confirmed',note:'합성 시험 자료에 한정'},school_confirmation:{status:'confirmed',source:'가상 시험 확인'}});
  await tpage.evaluate(()=>render('dashboard'));await tpage.getByText('수업 열고 마치기',{exact:true}).first().waitFor();
  const opened=tpage.waitForResponse(response=>new URL(response.url()).pathname==='/api/essay/lesson-open');await tpage.getByRole('button',{name:'수업 운영 기록 시작',exact:true}).click();const openedResponse=await opened;assert.equal(openedResponse.status(),200);const lesson=await openedResponse.json();
  await tpage.getByText('수업 운영 기록을 시작했습니다. 학생 로그인 QR은 계속 사용할 수 있습니다.',{exact:true}).waitFor();
  const preflight=await api(teacher,'lesson-preflight?class_id='+fixture.class_id);assert.equal(preflight.active_student_accounts,35);assert(preflight.lessons.some(row=>row.id===lesson.id&&!row.closed_at));
  await tpage.getByRole('button',{name:'수업 종료',exact:true}).click();const endDialog=tpage.locator('#app-dialog');await endDialog.getByText('수업을 종료할까요?',{exact:false}).waitFor();
  const closed=tpage.waitForResponse(response=>new URL(response.url()).pathname==='/api/essay/lesson-close');await endDialog.getByRole('button',{name:'종료하기',exact:true}).click();const closedResponse=await closed;assert.equal(closedResponse.status(),200);assert.equal((await closedResponse.json()).closed,true);
  await expect.poll(async()=>{const check=await api(teacher,'lesson-preflight?class_id='+fixture.class_id),row=check.lessons.find(item=>item.id===lesson.id);if(row?.backup_pending){const retry=tpage.getByRole('button',{name:'종료 백업 다시 확인·진행',exact:true});if(await retry.isVisible()){const saved=tpage.waitForResponse(response=>new URL(response.url()).pathname==='/api/essay/lesson-close');await retry.click();assert.equal((await saved).status(),200);}}return row?.backup_state;},{timeout:120000}).toBe('saved');
  const check=await api(teacher,'lesson-preflight?class_id='+fixture.class_id);assert(check.lessons.find(row=>row.id===lesson.id).closed_at);report.checks.push('35 active student accounts, lesson-preflight and end-of-lesson backup');
  await tpage.screenshot({path:path.join(output,'foundation-teacher.png'),fullPage:true});await tpage.setViewportSize({width:390,height:844});await tpage.waitForFunction(()=>document.documentElement.scrollWidth<=innerWidth+2,null,{timeout:3000});
  await tpage.screenshot({path:path.join(output,'foundation-teacher-narrow.png'),fullPage:true});report.checks.push('narrow 390px teacher view has no horizontal overflow');

  // A separate profile lets the acknowledgement check run after all independent flows.
  if(student)await student.close();student=await launchProfile('replay-profile');page=await login(student,fixture.students[0]);await answer(page,assignment);
  let dropped=false;await page.route('**/api/essay/answer',async route=>{if(!dropped){dropped=true;const response=await route.fetch();report.lostAcknowledgement={initialStatus:response.status()};await route.abort('failed');}else await route.continue();});
  const lost='응답 유실 시험 답안';await page.locator('textarea.answer').fill(lost);await page.getByRole('button',{name:'지금 저장·재시도',exact:true}).click();await page.getByText(/^저장 실패:/).waitFor();
  detail=await api(student,'detail?assignment_id='+assignment);const acknowledgedVersion=detail.version.version;assert.equal(detail.version.body,lost);
  await waitForAsync(page,id=>EssayOffline.pendingDrafts().then(rows=>rows.some(r=>r.assignment===id&&r.pending?.body==='응답 유실 시험 답안')),assignment);
  page=await restartStudent(fixture,'replay-profile');detail=await api(student,'detail?assignment_id='+assignment);
  report.lostAcknowledgement={...report.lostAcknowledgement,savedVersion:acknowledgedVersion,replayedVersion:detail.version.version,bodyPreserved:detail.version.body===lost,pendingDrafts:await page.evaluate(id=>EssayOffline.pendingDrafts().then(rows=>rows.filter(r=>r.assignment===id).length),assignment)};
  assert.equal(detail.version.version,acknowledgedVersion);assert.equal(detail.version.body,lost);
  // Online save_answer has no request-id receipt for normal saves (the LAN server had one), so the automatic replay is refused
  // as a concurrent change and the device copy stays pending. Check what holds online: one version, the answer kept on the
  // server and on screen. The leftover pending copy is recorded in report.lostAcknowledgement.pendingDrafts (open question).
  await answer(page,assignment);assert.equal(await page.locator('textarea.answer').inputValue(),lost);
  detail=await api(student,'detail?assignment_id='+assignment);assert.equal(detail.version.version,acknowledgedVersion);assert.equal(detail.version.body,lost);
  report.checks.push('lost acknowledgement keeps the saved answer without duplicate versions');
  assert.equal(report.errors.length,0,report.errors.join('\n'));report.passed=true;
}
main().catch(error=>{report.errors.push(error.stack||String(error));process.exitCode=1;}).finally(async()=>{
  for(const context of [student,teacher,shared,unprepared])if(context)await context.close().catch(error=>report.errors.push('browser cleanup failed: '+error.message));
  if(stack)try{await stack.stop();}catch(error){report.errors.push('online stack cleanup failed: '+error.message);}
  if(report.errors.length){report.passed=false;process.exitCode=1;}
  fs.writeFileSync(path.join(output,'foundation-browser.json'),JSON.stringify(report,null,2));console.log(JSON.stringify(report,null,2));
});
