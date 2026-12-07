// Real browser/profile restart with an owned isolated fixture server. No real records.
const {chromium}=require('playwright');
const {expect}=require('playwright/test');
const {spawn}=require('node:child_process');
const {waitForFixture}=require('./browser_fixture_server');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..'),directory=fs.mkdtempSync(path.join(os.tmpdir(),'thinkgrow-foundation-browser-'));
const output=path.resolve(process.env.TEST_RESULT_DIRECTORY||path.join(__dirname,'device-results'));fs.mkdirSync(output,{recursive:true});
const base='http://localhost:8879';
const report={kind:'owned synthetic server and real persistent Chromium',physicalDevicesTested:0,schoolWifiTested:false,checks:[],errors:[],passed:false};
let server,student,teacher,entry,shared,unprepared;
const options={headless:true};
if(process.platform==='win32'&&fs.existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe'))options.executablePath='C:/Program Files/Google/Chrome/Application/chrome.exe';
async function api(context,endpoint,data){const r=data===undefined?await context.request.get(base+'/api/essay/'+endpoint):await context.request.post(base+'/api/essay/'+endpoint,{data});if(!r.ok())throw Error(endpoint+' status '+r.status()+' '+await r.text());return r.json();}
function watch(page){page.on('pageerror',e=>report.errors.push(e.message));page.on('dialog',d=>d.accept());}
async function acknowledgeNotice(page,text){const dialog=page.locator('#app-notice-dialog');await dialog.getByText(text,{exact:false}).first().waitFor();await dialog.getByRole('button',{name:'확인'}).click();await dialog.waitFor({state:'hidden'});}
async function waitForAsync(page,predicate,arg){await expect.poll(()=>page.evaluate(predicate,arg),{timeout:30000}).toBe(true);}
async function openTeacherMenuItem(page,group,item){
  if(await page.locator('body').evaluate(body=>body.classList.contains('teacher-dock'))){
    // A busy headless browser sometimes drops the scroll of one Home key press; press again until the page has gone up.
    for(let press=0;press<10;press++){
      await page.keyboard.press('Home');
      if(await page.waitForFunction(()=>window.scrollY===0,null,{timeout:3000}).then(()=>true,()=>false))break;
    }
    await page.waitForFunction(()=>window.scrollY===0&&!document.body.classList.contains('teacher-dock-hidden'));
  }
  const trigger=page.locator('button.nav-trigger').filter({hasText:new RegExp('^'+group+'$')});
  await trigger.waitFor({state:'visible'});await trigger.focus();assert(await trigger.evaluate(el=>document.activeElement===el));
  await trigger.press('ArrowDown');
  await page.waitForFunction(el=>el.getAttribute('aria-expanded')==='true',await trigger.elementHandle());
  const menu=page.locator('#'+await trigger.getAttribute('aria-controls'));
  const target=menu.getByRole('button',{name:item,exact:true});await target.waitFor({state:'visible'});
  const count=await menu.getByRole('button').count();
  for(let i=0;i<count&&!await target.evaluate(el=>document.activeElement===el);i++)await page.keyboard.press('ArrowDown');
  assert(await target.evaluate(el=>document.activeElement===el),'menu item receives keyboard focus');
  await page.keyboard.press('Enter');
}
async function goStudentHome(page){
  const home=page.getByRole('heading',{name:'오늘의 과제·학습 기록',exact:true});
  await home.or(page.locator('.metro-start-title')).first().waitFor();
  if(!await home.isVisible()){await page.locator('[title="과제 목록"]').first().click();await home.waitFor();}
}
async function login(context,credentials,kind='student'){
  const page=await context.newPage();watch(page);await page.goto(base+'/'+(kind==='teacher'?'교사용_프로그램':'학생용_프로그램')+'/essay.html');
  const workspace=page.locator('#workspace');
  await page.locator('#auth').waitFor({state:'visible',timeout:5000}).catch(()=>{});
  if(await page.locator('#auth').isVisible()){
    await page.locator('#login-form input[name=login]').fill(credentials.login);await page.locator('#login-form input[name=password]').fill(credentials.password||credentials.code);await page.locator('#login-form').getByRole('button',{name:'로그인',exact:true}).click();
  }
  await workspace.waitFor({state:'visible'});await page.locator('#auth').waitFor(kind==='teacher'?{state:'hidden'}:{state:'hidden',timeout:5000});
  if(kind==='student')await goStudentHome(page);
  return page;
}
async function answer(page,assignment){await page.locator('section[data-assignment-id="'+assignment+'"]').getByRole('button',{name:'문제·답안·피드백 보기'}).click();await page.locator('textarea.answer').waitFor();}
async function restartStudent(fixture){if(student)await student.close();student=await chromium.launchPersistentContext(path.join(directory,'student-profile'),options);return login(student,fixture.students[0]);}
async function main(){
  server=spawn(process.env.PYTHON_EXE||'python',['-B','tests/device_server.py','--port','8879','--host','127.0.0.1','--results',directory,'--parent-pipe'],{cwd:root,stdio:['pipe','pipe','pipe'],env:{...process.env,ESSAY_AI_ENABLED:'0'}});
  let ready=false;server.stderr.on('data',b=>{if(!ready)report.errors.push(String(b));});
  await waitForFixture(server,30000);ready=true;
  const fixture=JSON.parse(fs.readFileSync(path.join(directory,'fixture.json'),'utf8')),assignment=fixture.assignment_id;
  unprepared=await chromium.launchPersistentContext(path.join(directory,'no-script-profile'),{...options,javaScriptEnabled:false});
  const locked=await unprepared.newPage();
  for(const folder of ['학생용_프로그램','교사용_프로그램']){
    await locked.goto(base+'/'+folder+'/essay.html');
    for(const form of await locked.locator('form').all()){
      assert.equal(await form.getAttribute('method'),'post');assert(await form.locator('button').isDisabled());
    }
  }
  await unprepared.close();unprepared=null;report.checks.push('unprepared/no-script authentication forms cannot submit credentials through a URL');
  let page=await restartStudent(fixture);await answer(page,assignment);
  await page.waitForFunction(()=>EssayOffline.ready());await student.setOffline(true);
  await page.locator('#notice.student-band').getByText('인터넷 연결이 끊겼어요',{exact:false}).waitFor();
  const original='오프라인에서 작성한 합성 답안입니다. 물이 증발합니다.';
  await page.locator('textarea.answer').fill(original);assert.equal(await page.locator('textarea.answer').inputValue(),original);
  await waitForAsync(page,id=>EssayOffline.list(id).then(rows=>rows.some(r=>r.body.includes('오프라인에서'))),assignment);
  const raw=await page.evaluate(()=>new Promise((resolve,reject)=>{const r=indexedDB.open('think-grow-drafts-v1');r.onsuccess=()=>{const q=r.result.transaction('drafts').objectStore('drafts').getAll();q.onsuccess=()=>{r.result.close();resolve(q.result);};q.onerror=reject;};}));
  assert(raw.length>0);assert(raw.some(record=>record.assignment===assignment&&typeof record.cipher==='string'&&record.cipher.length>0));assert(!JSON.stringify(raw).includes(original));assert(!JSON.stringify(raw).includes('증발'));report.checks.push('offline IndexedDB ciphertext contains no answer plaintext');
  // The encrypted local draft is not a submission; wait for the offline save attempt to queue it for replay.
  await waitForAsync(page,([id,body])=>EssayOffline.pendingDrafts().then(rows=>rows.some(r=>r.assignment===id&&r.pending?.body===body)),[assignment,original]);
  page=await restartStudent(fixture);await waitForAsync(page,id=>EssayOffline.ready()&&EssayOffline.list(id).then(rows=>rows.length===0),assignment);await answer(page,assignment);
  assert.equal(await page.locator('textarea.answer').inputValue(),original);
  let detail=await api(student,'detail?assignment_id='+assignment);assert.equal(detail.version.body,original);assert.equal(detail.version.version,1);
  report.checks.push('browser/profile restart automatically syncs the same student draft');
  // Save on the server but deliberately lose the response, then reopen the browser.
  let dropped=false;await page.route('**/api/essay/answer',async route=>{if(!dropped){dropped=true;await route.fetch();await route.abort('failed');}else await route.continue();});
  const lost='응답 유실 시험 답안';await page.locator('textarea.answer').fill(lost);await page.getByRole('button',{name:'지금 저장·재시도',exact:true}).click();
  await page.getByText(/^저장 실패:/).waitFor();
  detail=await api(student,'detail?assignment_id='+assignment);const writtenVersion=detail.version.version;assert.equal(detail.version.body,lost);
  await waitForAsync(page,id=>EssayOffline.pendingDrafts().then(rows=>rows.some(r=>r.assignment===id&&r.pending?.body==='응답 유실 시험 답안')),assignment);
  page=await restartStudent(fixture);await waitForAsync(page,id=>EssayOffline.ready()&&EssayOffline.pendingDrafts().then(rows=>!rows.some(r=>r.assignment===id)),assignment);
  detail=await api(student,'detail?assignment_id='+assignment);assert.equal(detail.version.version,writtenVersion);assert.equal(detail.version.body,lost);
  await answer(page,assignment);assert.equal(await page.locator('textarea.answer').inputValue(),lost);
  report.checks.push('lost acknowledgement replays the same receipt without duplicate versions');
  const local='기기에서 선택한 새 원문';await page.locator('textarea.answer').fill(local);
  await api(student,'answer',{assignment_id:assignment,body:'다른 창의 서버 원문',expected_version:writtenVersion,request_id:'synthetic-conflict',submit:false});
  await page.getByRole('button',{name:'지금 저장·재시도',exact:true}).click();await page.getByText(/^저장 실패:/).waitFor();
  assert.equal(await page.locator('textarea.answer').inputValue(),local);
  await waitForAsync(page,id=>EssayOffline.list(id).then(rows=>rows.some(r=>r.body==='기기에서 선택한 새 원문'&&!r.pending)),assignment);
  page=await restartStudent(fixture);detail=await api(student,'detail?assignment_id='+assignment);assert.equal(detail.version.version,writtenVersion+1);assert.equal(detail.version.body,'다른 창의 서버 원문');
  await answer(page,assignment);await page.getByRole('button',{name:'이 답안 이어 쓰기',exact:true}).click();await page.locator('#app-dialog').getByRole('button',{name:'불러오기',exact:true}).click();assert.equal(await page.locator('textarea.answer').inputValue(),local);
  await page.getByRole('button',{name:'지금 저장·재시도',exact:true}).click();await page.getByText(/^저장 실패:/).waitFor();await acknowledgeNotice(page,'다른 창에서 답안이 변경되었습니다.');
  await page.getByRole('button',{name:'서버 최신 답안과 비교',exact:true}).click();await page.getByRole('heading',{name:'서버에 저장된 답안',exact:true}).waitFor();
  await page.getByRole('button',{name:'기기 답안을 최신 버전 다음에 저장',exact:true}).click();await page.locator('#app-dialog').getByRole('button',{name:'저장하기',exact:true}).click();await page.getByText(/^저장됨 ·/).waitFor();
  detail=await api(student,'detail?assignment_id='+assignment);assert.equal(detail.version.body,local);assert.equal(detail.version.version,writtenVersion+2);
  report.checks.push('conflict preserves both versions and requires explicit comparison/rebase');
  await page.screenshot({path:path.join(output,'foundation-student-recovery.png'),fullPage:true});
  // Leave encrypted records behind intentionally; a different student's key cannot read them.
  await page.locator('textarea.answer').fill('학생 A에게만 보이는 보관본');
  await waitForAsync(page,id=>EssayOffline.list(id).then(r=>r.length>0),assignment);
  await api(student,'logout',{});await page.goto(base+'/학생용_프로그램/essay.html');
  await page.locator('#login-form input[name=login]').fill(fixture.students[1].login);await page.locator('#login-form input[name=password]').fill(fixture.students[1].code);await page.locator('#login-form').getByRole('button',{name:'로그인',exact:true}).click();
  await goStudentHome(page);
  assert.equal(await page.evaluate(id=>EssayOffline.list(id).then(r=>r.length),assignment),0);await answer(page,assignment);
  assert(!await page.getByText('학생 A에게만 보이는 보관본',{exact:true}).count());report.checks.push('different account sees no prior student draft');
  // Use supported reduced motion and disable the optional 3D background for functional checks.
  teacher=await chromium.launchPersistentContext(path.join(directory,'teacher-profile'),{...options,reducedMotion:'reduce'});
  // These flows cross many cards of one screen; they run with the card menu's '전체 보기' (all cards shown).
  await teacher.addInitScript(origin=>{if(location.origin===origin)localStorage.setItem('thinkgrow-meadow','off');localStorage.setItem('thinkgrow-teacher-cards','all');},base);
  const tpage=await login(teacher,fixture.teacher,'teacher');await tpage.getByRole('button',{name:'임시 저장하고 나중에 설정',exact:true}).click();
  await tpage.getByText('입력한 설정을 임시 저장했습니다. 대시보드의 \'설정 이어서 하기\'에서 이어서 설정할 수 있습니다.',{exact:true}).waitFor();
  await openTeacherMenuItem(tpage,'우리 반','학생 명단·로그인');await tpage.locator('summary',{hasText:'학급 관리'}).click();await tpage.getByRole('heading',{name:'공동 교사',exact:true}).waitFor();
  const registered=await api(teacher,'register',{login:'foundation-co-teacher',name:'합성 공동 교사',password:'synthetic-teacher-pass'});
  await tpage.getByRole('button',{name:'공동 교사 초대',exact:true}).first().click();await tpage.locator('input[name=coteacherLogin]').fill('foundation-co-teacher');await tpage.locator('select[name=coteacherBundle]').selectOption('subject');await tpage.locator('input[name=coteacherSubject][value="과학"]').check();
  await tpage.getByRole('button',{name:'권한 주기',exact:true}).click();await tpage.locator('.coteacher-title',{hasText:'합성 공동 교사'}).waitFor();
  shared=await chromium.launchPersistentContext(path.join(directory,'shared-profile'),options);await api(shared,'login',{login:'foundation-co-teacher',password:'synthetic-teacher-pass'});
  assert.equal((await api(shared,'submissions?assignment_id='+assignment)).assignment.id,assignment);
  const forbidden=await shared.request.get(base+'/api/essay/export?class_id='+fixture.class_id);assert.equal(forbidden.status(),403);
  report.checks.push('teacher screen grants a subject-scoped grader while CSV remains denied');
  await api(teacher,'policy-save',{document:{...Object.fromEntries(['purpose','items','retention','contact','deletion_procedure','backup_retention','consent_procedure','ai_review'].map(k=>[k,'합성 정책 검토'])),approved:true,external_ai_approved:true}});
  await openTeacherMenuItem(tpage,'우리 반','학생 명단·로그인');await tpage.locator('summary',{hasText:'학생별 처리 근거와 허용 기록'}).click();await tpage.locator('select[name=processingStudent]').selectOption(fixture.students[0].id);await tpage.locator('select[name=processingState]').selectOption('allowed');await tpage.locator('textarea[name=processingEvidence]').fill('합성 승인 증빙 참조');
  await tpage.getByRole('button',{name:'학생 처리 기록 저장',exact:true}).click();await tpage.getByText('현재 정책에 연결된 허용 기록',{exact:true}).waitFor();
  assert.equal((await api(teacher,'processing-permissions?class_id='+fixture.class_id)).records[0].effective,true);
  report.checks.push('teacher records a purpose-specific policy-linked permission');
  await tpage.evaluate(()=>render('dashboard'));await tpage.getByText('수업 열고 마치기',{exact:true}).first().waitFor();await tpage.getByRole('button',{name:'수업 열기·일회용 QR 카드 발급',exact:true}).click();await tpage.locator('.entry-card').first().waitFor();assert.equal(await tpage.locator('.entry-card').count(),35);
  const url=await tpage.locator('.entry-card a').first().getAttribute('href');
  entry=await chromium.launchPersistentContext(path.join(directory,'entry-profile'),options);const epage=await entry.newPage();watch(epage);await epage.goto(url);assert(!epage.url().includes('token='));await epage.getByRole('button',{name:'수업 입장',exact:true}).click();await goStudentHome(epage);
  const entryOrigin=new URL(epage.url()).origin;
  const entryUser=await (await entry.request.get(entryOrigin+'/api/essay/session')).json();assert.equal(entryUser.id,fixture.students[0].id);
  const repeated=await entry.request.post(entryOrigin+'/api/essay/lesson-login',{data:{token:new URL(url).hash.slice(7)}});assert.equal(repeated.status(),401);
  await tpage.evaluate(()=>render('dashboard'));await tpage.getByText('수업 열고 마치기',{exact:true}).first().waitFor();await tpage.getByRole('button',{name:'수업 종료·일관된 백업 저장',exact:true}).click();
  const endDialog=tpage.locator('#app-dialog');await endDialog.getByText('QR로 입장한 학생 세션을 종료하고 백업할까요?',{exact:false}).waitFor();await endDialog.getByRole('button',{name:'종료하기',exact:true}).click();
  await tpage.getByText('수업 종료 · 백업 저장 완료',{exact:true}).waitFor();
  assert.equal((await entry.request.get(entryOrigin+'/api/essay/session')).status(),401);
  const check=await api(teacher,'lesson-preflight?class_id='+fixture.class_id);assert.equal(check.lessons[0].backup_state,'saved');
  report.checks.push('35 one-time QR cards, fragment removal, session revocation and end-of-lesson backup');
  await tpage.screenshot({path:path.join(output,'foundation-teacher.png'),fullPage:true});
  await tpage.setViewportSize({width:390,height:844});await tpage.waitForFunction(()=>document.documentElement.scrollWidth<=innerWidth+2,null,{timeout:3000}); // the nav morph panel refits on the resize event
  await tpage.screenshot({path:path.join(output,'foundation-teacher-narrow.png'),fullPage:true});report.checks.push('narrow 390px teacher view has no horizontal overflow');
  assert.equal(report.errors.length,0,report.errors.join('\n'));report.passed=true;
}
main().catch(e=>{report.errors.push(e.stack||String(e));process.exitCode=1;}).finally(async()=>{
  for(const context of [student,teacher,entry,shared,unprepared])if(context)await context.close().catch(()=>{});
  if(server){server.stdin.end();await new Promise(resolve=>{const timer=setTimeout(()=>{server.kill();resolve();},10000);if(server.exitCode!==null){clearTimeout(timer);resolve();}else server.once('exit',()=>{clearTimeout(timer);resolve();});});}
  fs.writeFileSync(path.join(output,'foundation-browser.json'),JSON.stringify(report,null,2));console.log(JSON.stringify(report,null,2));
});
