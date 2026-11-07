// Real browser/profile restart with an owned isolated fixture server. No real records.
const {chromium}=require('playwright');
const {spawn}=require('node:child_process');
const fs=require('node:fs');
const path=require('node:path');
const assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..'),directory=fs.mkdtempSync(path.join(__dirname,'tmp','foundation-browser-'));
const output=path.join(__dirname,'device-results');fs.mkdirSync(output,{recursive:true});
const base='http://localhost:8879';
const report={kind:'owned synthetic server and real persistent Chromium',physicalDevicesTested:0,schoolWifiTested:false,checks:[],errors:[],passed:false};
let server,student,teacher,entry,shared,unprepared;
const options={headless:true};
if(process.platform==='win32'&&fs.existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe'))options.executablePath='C:/Program Files/Google/Chrome/Application/chrome.exe';
async function api(context,endpoint,data){const r=data===undefined?await context.request.get(base+'/api/essay/'+endpoint):await context.request.post(base+'/api/essay/'+endpoint,{data});if(!r.ok())throw Error(endpoint+' status '+r.status()+' '+await r.text());return r.json();}
function watch(page){page.on('pageerror',e=>report.errors.push(e.message));page.on('dialog',d=>d.accept());}
async function openTeacherMenuItem(page,group,item){
  const trigger=page.getByRole('button',{name:group,exact:true});
  if(await trigger.getAttribute('aria-expanded')!=='true')await trigger.click();
  await page.getByRole('button',{name:item,exact:true}).click();
}
async function login(context,credentials,kind='student'){
  const page=await context.newPage();watch(page);await page.goto(base+'/'+(kind==='teacher'?'교사용_프로그램':'학생용_프로그램')+'/essay.html');
  const workspace=page.locator('#workspace');
  await page.locator('#auth').waitFor({state:'visible',timeout:5000}).catch(()=>{});
  if(await page.locator('#auth').isVisible()){
    await page.locator('#login-form input[name=login]').fill(credentials.login);await page.locator('#login-form input[name=password]').fill(credentials.password||credentials.code);await page.locator('#login-form button').click();
  }
  await workspace.waitFor({state:'visible'});await page.locator('#auth').waitFor({state:'hidden',timeout:5000});
  if(kind==='student')await page.getByRole('heading',{name:'오늘의 과제·학습 기록',exact:true}).waitFor();
  return page;
}
async function answer(page,assignment){await page.locator('section[data-assignment-id="'+assignment+'"]').getByRole('button',{name:'문제·답안·피드백 보기'}).click();await page.locator('textarea.answer').waitFor();}
async function restartStudent(fixture){if(student)await student.close();student=await chromium.launchPersistentContext(path.join(directory,'student-profile'),options);return login(student,fixture.students[0]);}
async function main(){
  server=spawn(process.env.PYTHON_EXE||'python',['-B','tests/device_server.py','--port','8879','--host','127.0.0.1','--results',directory,'--parent-pipe'],{cwd:root,stdio:['pipe','pipe','pipe'],env:{...process.env,ESSAY_AI_ENABLED:'0'}});
  await new Promise((resolve,reject)=>{let ready=false;const timer=setTimeout(()=>reject(Error('fixture startup timeout')),30000);server.stdout.on('data',b=>{if(String(b).includes('TEST_READY')){ready=true;clearTimeout(timer);resolve();}});server.stderr.on('data',b=>{if(!ready)report.errors.push(String(b));});server.on('error',reject);server.on('exit',code=>{if(!ready){clearTimeout(timer);reject(Error('fixture exit '+code));}});});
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
  const original='오프라인에서 작성한 합성 답안입니다. 물이 증발합니다.';
  await page.locator('textarea.answer').fill(original);
  await page.waitForFunction(id=>EssayOffline.list(id).then(rows=>rows.some(r=>r.body.includes('오프라인에서'))),assignment);
  const raw=await page.evaluate(()=>new Promise((resolve,reject)=>{const r=indexedDB.open('think-grow-drafts-v1');r.onsuccess=()=>{const q=r.result.transaction('drafts').objectStore('drafts').getAll();q.onsuccess=()=>{r.result.close();resolve(q.result);};q.onerror=reject;};}));
  assert(!JSON.stringify(raw).includes(original));assert(!JSON.stringify(raw).includes('증발'));report.checks.push('offline IndexedDB ciphertext contains no answer plaintext');
  page=await restartStudent(fixture);await answer(page,assignment);
  await page.getByRole('button',{name:'이 답안 이어 쓰기',exact:true}).click();assert.equal(await page.locator('textarea.answer').inputValue(),original);
  await page.getByRole('button',{name:'지금 저장·재시도',exact:true}).click();await page.getByText(/^저장됨 ·/).waitFor();
  let detail=await api(student,'detail?assignment_id='+assignment);assert.equal(detail.version.body,original);assert.equal(detail.version.version,1);
  report.checks.push('browser/profile restart restores and saves the same student draft');
  // Save on the server but deliberately lose the response, then reopen the browser.
  let dropped=false;await page.route('**/api/essay/answer',async route=>{if(!dropped){dropped=true;await route.fetch();await route.abort('failed');}else await route.continue();});
  const lost='응답 유실 시험 답안';await page.locator('textarea.answer').fill(lost);await page.getByRole('button',{name:'지금 저장·재시도',exact:true}).click();
  await page.getByText(/^저장 실패:/).waitFor();
  detail=await api(student,'detail?assignment_id='+assignment);const writtenVersion=detail.version.version;assert.equal(detail.version.body,lost);
  page=await restartStudent(fixture);await answer(page,assignment);await page.getByRole('button',{name:'이 답안 이어 쓰기',exact:true}).click();
  await page.getByRole('button',{name:'지금 저장·재시도',exact:true}).click();await page.getByText(/^저장됨 ·/).waitFor();
  detail=await api(student,'detail?assignment_id='+assignment);assert.equal(detail.version.version,writtenVersion);
  report.checks.push('lost acknowledgement replays the same receipt without duplicate versions');
  const local='기기에서 선택한 새 원문';await page.locator('textarea.answer').fill(local);
  await api(student,'answer',{assignment_id:assignment,body:'다른 창의 서버 원문',expected_version:writtenVersion,request_id:'synthetic-conflict',submit:false});
  await page.getByRole('button',{name:'지금 저장·재시도',exact:true}).click();await page.getByText(/^저장 실패:/).waitFor();
  assert.equal(await page.locator('textarea.answer').inputValue(),local);
  await page.getByRole('button',{name:'서버 최신 답안과 비교',exact:true}).click();await page.getByRole('heading',{name:'서버에 저장된 답안',exact:true}).waitFor();
  await page.getByRole('button',{name:'기기 답안을 최신 버전 다음에 저장',exact:true}).click();await page.getByText(/^저장됨 ·/).waitFor();
  detail=await api(student,'detail?assignment_id='+assignment);assert.equal(detail.version.body,local);assert.equal(detail.version.version,writtenVersion+2);
  report.checks.push('conflict preserves both versions and requires explicit comparison/rebase');
  await page.screenshot({path:path.join(output,'foundation-student-recovery.png'),fullPage:true});
  // Leave encrypted records behind intentionally; a different student's key cannot read them.
  await page.locator('textarea.answer').fill('학생 A에게만 보이는 보관본');
  await page.waitForFunction(id=>EssayOffline.list(id).then(r=>r.length>0),assignment);
  await api(student,'logout',{});await page.goto(base+'/학생용_프로그램/essay.html');
  await page.locator('#login-form input[name=login]').fill(fixture.students[1].login);await page.locator('#login-form input[name=password]').fill(fixture.students[1].code);await page.locator('#login-form button').click();
  await page.getByRole('heading',{name:'오늘의 과제·학습 기록',exact:true}).waitFor();
  assert.equal(await page.evaluate(id=>EssayOffline.list(id).then(r=>r.length),assignment),0);await answer(page,assignment);
  assert(!await page.getByText('학생 A에게만 보이는 보관본',{exact:true}).count());report.checks.push('different account sees no prior student draft');
  teacher=await chromium.launchPersistentContext(path.join(directory,'teacher-profile'),options);
  const tpage=await login(teacher,fixture.teacher,'teacher');await openTeacherMenuItem(tpage,'우리 반','공동 교사·수업 기록');await tpage.getByRole('heading',{name:'공동 교사 권한',exact:true}).waitFor();
  const registered=await api(teacher,'register',{login:'foundation-co-teacher',name:'합성 공동 교사',password:'synthetic-teacher-pass'});
  await tpage.locator('input[name=grantLogin]').fill('foundation-co-teacher');await tpage.locator('input[name=grantSubjects]').fill('과학');await tpage.locator('input[name=grade]').check();
  await tpage.getByRole('button',{name:'공동 교사 권한 저장',exact:true}).click();await tpage.getByRole('heading',{name:'합성 공동 교사 · foundation-co-teacher',exact:true}).waitFor();
  shared=await chromium.launchPersistentContext(path.join(directory,'shared-profile'),options);await api(shared,'login',{login:'foundation-co-teacher',password:'synthetic-teacher-pass'});
  assert.equal((await api(shared,'submissions?assignment_id='+assignment)).assignment.id,assignment);
  const forbidden=await shared.request.get(base+'/api/essay/export?class_id='+fixture.class_id);assert.equal(forbidden.status(),403);
  report.checks.push('teacher screen grants a subject-scoped grader while CSV remains denied');
  await api(teacher,'policy-save',{document:{...Object.fromEntries(['purpose','items','retention','contact','deletion_procedure','backup_retention','consent_procedure','ai_review'].map(k=>[k,'합성 정책 검토'])),approved:true,external_ai_approved:true}});
  await openTeacherMenuItem(tpage,'우리 반','공동 교사·수업 기록');await tpage.locator('select[name=processingStudent]').selectOption(fixture.students[0].id);await tpage.locator('select[name=processingState]').selectOption('allowed');await tpage.locator('textarea[name=processingEvidence]').fill('합성 승인 증빙 참조');
  await tpage.getByRole('button',{name:'학생 처리 기록 저장',exact:true}).click();await tpage.getByText('현재 정책에 연결된 허용 기록',{exact:true}).waitFor();
  assert.equal((await api(teacher,'processing-permissions?class_id='+fixture.class_id)).records[0].effective,true);
  report.checks.push('teacher records a purpose-specific policy-linked permission');
  await tpage.getByRole('button',{name:'수업 열기·일회용 QR 카드 발급',exact:true}).click();await tpage.locator('.entry-card').first().waitFor();assert.equal(await tpage.locator('.entry-card').count(),35);
  const url=await tpage.locator('.entry-card a').first().getAttribute('href');
  entry=await chromium.launchPersistentContext(path.join(directory,'entry-profile'),options);const epage=await entry.newPage();watch(epage);await epage.goto(url);assert(!epage.url().includes('token='));await epage.getByRole('button',{name:'수업 입장',exact:true}).click();await epage.getByRole('heading',{name:'오늘의 과제·학습 기록',exact:true}).waitFor();
  const entryOrigin=new URL(epage.url()).origin;
  const entryUser=await (await entry.request.get(entryOrigin+'/api/essay/session')).json();assert.equal(entryUser.id,fixture.students[0].id);
  const repeated=await entry.request.post(entryOrigin+'/api/essay/lesson-login',{data:{token:new URL(url).hash.slice(7)}});assert.equal(repeated.status(),401);
  await openTeacherMenuItem(tpage,'우리 반','공동 교사·수업 기록');await tpage.getByRole('button',{name:'수업 종료·일관된 백업 저장',exact:true}).click();await tpage.getByText('수업 종료 · 백업 저장 완료',{exact:true}).waitFor();
  assert.equal((await entry.request.get(entryOrigin+'/api/essay/session')).status(),401);
  const check=await api(teacher,'lesson-preflight?class_id='+fixture.class_id);assert.equal(check.lessons[0].backup_state,'saved');
  report.checks.push('35 one-time QR cards, fragment removal, session revocation and end-of-lesson backup');
  await tpage.screenshot({path:path.join(output,'foundation-teacher.png'),fullPage:true});
  await tpage.setViewportSize({width:390,height:844});assert(await tpage.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2));
  await tpage.screenshot({path:path.join(output,'foundation-teacher-narrow.png'),fullPage:true});report.checks.push('narrow 390px teacher view has no horizontal overflow');
  assert.equal(report.errors.length,0,report.errors.join('\n'));report.passed=true;
}
main().catch(e=>{report.errors.push(e.stack||String(e));process.exitCode=1;}).finally(async()=>{
  for(const context of [student,teacher,entry,shared,unprepared])if(context)await context.close().catch(()=>{});
  if(server){server.stdin.end();await new Promise(resolve=>{const timer=setTimeout(()=>{server.kill();resolve();},10000);if(server.exitCode!==null){clearTimeout(timer);resolve();}else server.once('exit',()=>{clearTimeout(timer);resolve();});});}
  fs.writeFileSync(path.join(output,'foundation-browser.json'),JSON.stringify(report,null,2));console.log(JSON.stringify(report,null,2));
});
