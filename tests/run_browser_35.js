// Real Chromium, 35 isolated cookie jars, real HTTP + SQLite. Synthetic data only.
// Viewport/touch emulation is explicitly not a physical PC/phone/Chromebook test.
const {chromium}=require('playwright');
const {spawn}=require('node:child_process');
const fs=require('node:fs');
const path=require('node:path');
const assert=require('node:assert/strict');
const {performance}=require('node:perf_hooks');

const root=path.resolve(__dirname,'..');
const out=path.resolve(process.env.TEST_RESULT_DIRECTORY||path.join(__dirname,'device-results'));fs.mkdirSync(out,{recursive:true});
const fixtureDirectory=process.env.TEST_FIXTURE_DIRECTORY||path.join(__dirname,'tmp','device-test');
const fixturePath=path.join(fixtureDirectory,'fixture.json');
const testPort=process.env.TEST_PORT||'8766';
const testHost=process.env.TEST_HOST||'localhost';
assert(['localhost','127.0.0.1'].includes(testHost),'Synthetic browser tests are limited to loopback');
const base='http://'+testHost+':'+testPort;
const report={kind:'35 independent Chromium contexts against real HTTP server',physicalDevicesTested:0,
  testOrigin:base,
  schoolWifiTested:false,viewports:[],requestMs:[],homeMs:[],homeRenderMs:[],detailMs:[],stages:[],browserErrors:[]};
let server,browser,defaultAssignmentId;
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function json(context,url,body){const r=body?await context.request.post(base+'/api/essay/'+url,{data:body}):await context.request.get(base+'/api/essay/'+url);assert(r.ok(),url+': '+r.status()+' '+await r.text());return r.json();}
// An open top menu closes on any window scroll (essay.js), so a scroll still running from the previous step
// can close it between opening and clicking. Wait for the page to stop scrolling, and reopen only when the
// menu was closed under the click (at most 3 tries); any other click failure is reported as before.
async function openTeacherMenuItem(page,group,item){
  const trigger=page.locator('#primary-nav').getByRole('button',{name:group,exact:true});
  const target=page.locator('#primary-nav').getByRole('button',{name:item,exact:true});
  for(let attempt=1;;attempt++){
    await page.waitForFunction(()=>new Promise(resolve=>{const y=scrollY;setTimeout(()=>resolve(scrollY===y),150);}));
    if(await trigger.getAttribute('aria-expanded')!=='true')await trigger.click();
    try{await target.click({timeout:attempt<3?8000:30000});return;}
    catch(error){
      if(attempt>=3)throw error;
      // Menu still open: not this race, so keep the usual wait once more and let any failure surface.
      if(await trigger.getAttribute('aria-expanded')==='true'){await target.click();return;}
    }
  }
}
async function login(page,credentials,role='student'){
  const start=performance.now();
  await page.goto(base+'/'+(role==='teacher'?'교사용_프로그램':'학생용_프로그램')+'/essay.html');
  await page.locator('#login-form input[name=login]').fill(credentials.login);
  await page.locator('#login-form input[name=password]').fill(credentials.password||credentials.code);
  await page.locator('#login-form').getByRole('button',{name:'로그인',exact:true}).click();
  // 35 students sign in at the same moment on one local server; allow for the queue, and on failure
  // report which API calls answered and which were still waiting.
  try{await page.locator('#workspace').waitFor({state:'visible'});await page.locator('#auth').waitFor({state:'hidden',timeout:20000});}
  catch(error){throw Error('Synthetic login '+credentials.login+' failed (api: '+(page.apiTrace||[]).slice(-12).join(', ')+'; pending: '+[...(page.apiPending||new Map())].map(([,[n,t]])=>n+' '+Math.round(performance.now()-t)+'ms').join(', ')+'): '+JSON.stringify(await page.evaluate(()=>({notice:document.querySelector('#notice').textContent,login:document.querySelector('input[name=login]').value,authHidden:document.querySelector('#auth').hidden,authClass:document.querySelector('#auth').className,bodyClass:document.body.className,heading:(document.querySelector('#workspace h1,#workspace h2')||{}).textContent,url:location.pathname,queryPresent:!!location.search,controller:typeof api,submitHandler:typeof document.querySelector('#login-form').onsubmit})))+'; '+error.message);}
  if(role==='student')await goStudentHome(page);
  report.homeMs.push(performance.now()-start);
}
// Some teacher cards start folded once a class has work; open one by its heading.
async function openFoldCard(page,title){
  const details=page.locator('details',{has:page.getByRole('heading',{name:title,exact:true})}).first();
  if(!await details.evaluate(d=>d.open))await details.locator('summary').first().click();
}
// Submitting asks for confirmation in the app's own dialog, whose OK button is also '제출하기'.
async function submitAnswer(page){
  await page.locator('#workspace').getByRole('button',{name:'제출하기',exact:true}).click();
  await page.locator('#app-dialog').getByRole('button',{name:'제출하기',exact:true}).click();
}
async function acknowledgeNotice(page,text){
  const dialog=page.locator('#app-notice-dialog');
  await dialog.getByText(text,{exact:false}).first().waitFor();
  await dialog.getByRole('button',{name:'확인'}).click();await dialog.waitFor({state:'hidden'});
}
// Students land on the Metro start screen; the assignment list is the '과제 목록' tile.
async function goStudentHome(page){
  const home=page.getByRole('heading',{name:'오늘의 과제·학습 기록'});
  await home.or(page.locator('.metro-start-title')).first().waitFor();
  if(!await home.isVisible()){await page.locator('[title="과제 목록"]').first().click();await home.waitFor();}
}
async function openAnswer(page,title='증발 설명하기'){
  await goStudentHome(page);
  const start=performance.now();
  const card=title==='증발 설명하기'?page.locator('section[data-assignment-id="'+defaultAssignmentId+'"]'):page.getByRole('heading',{name:title,exact:true}).locator('..');
  await card.getByRole('button',{name:'문제·답안·피드백 보기'}).click();
  await page.locator('textarea.answer').waitFor();
  report.detailMs.push(performance.now()-start);
}
function observe(page){
  const times=new Map();
  page.on('pageerror',e=>report.browserErrors.push(e.message));
  page.on('requestfailed',r=>{(report.transportErrors??=[]).push(r.method()+' '+new URL(r.url()).pathname+' '+r.failure()?.errorText);});
  page.on('request',r=>{if(r.url().includes('/api/essay/answer'))times.set(r,performance.now());});
  page.on('response',r=>{if(times.has(r.request())){report.requestMs.push({status:r.status(),ms:performance.now()-times.get(r.request())});times.delete(r.request());}});
  page.on('dialog',d=>d.accept());
  page.apiTrace=[];page.apiPending=new Map();const apiName=r=>new URL(r.url()).pathname.replace('/api/essay/','');page.on('request',r=>{if(r.url().includes('/api/'))page.apiPending.set(r,[apiName(r),performance.now()]);});page.on('requestfailed',r=>{page.apiPending.delete(r);if(r.url().includes('/api/'))page.apiTrace.push('failed '+apiName(r));});page.on('response',r=>{page.apiPending.delete(r.request());if(r.url().includes('/api/'))page.apiTrace.push(r.status()+' '+apiName(r));});
}
async function saved(page){await page.getByText(/^저장됨 ·/).waitFor({timeout:25000});}
function stats(values){const sorted=[...values].sort((a,b)=>a-b);return {n:sorted.length,median:sorted[Math.floor(sorted.length*.5)]||0,p95:sorted[Math.max(0,Math.ceil(sorted.length*.95)-1)]||0,max:sorted.at(-1)||0};}

(async()=>{
  try{
    server=spawn(process.env.PYTHON||'python',['-B','tests/device_server.py','--port',testPort,'--results',fixtureDirectory,'--parent-pipe'],{cwd:root,stdio:['pipe','pipe','pipe']});
    let ready=false;server.stdout.on('data',b=>{if(b.toString().includes('TEST_READY'))ready=true;});
    server.stderr.on('data',b=>process.stderr.write(b));
    for(let i=0;i<120&&!ready;i++){if(server.exitCode!==null)throw Error('Test server exited');await delay(500);}
    assert(ready,'Test server startup timeout');
    const fixture=JSON.parse(fs.readFileSync(fixturePath,'utf8'));
    defaultAssignmentId=fixture.assignment_id;
    browser=await chromium.launch(require('./browser_launch_options'));
    report.browserVersion=browser.version();
    const teacherContext=await browser.newContext({locale:'ko-KR',timezoneId:'Asia/Seoul'});
    // Turn the optional 3D background off for this teacher, as the foundation and curriculum runners do. On a slow
    // runner its WebGL frames take longer than about 200 ms, and Chromium then drops keyboard scrolling (Home) for
    // good. The first-run teacher further down (setupContext) still loads the dashboard with the background on.
    // These flows cross many cards of one screen; they run with the card menu's '전체 보기' (all cards shown).
    await teacherContext.addInitScript(origin=>{if(window.origin===origin)localStorage.setItem('thinkgrow-meadow','off');localStorage.setItem('thinkgrow-teacher-cards','all');},base);
    const teacher=await teacherContext.newPage();observe(teacher);await login(teacher,fixture.teacher,'teacher');
    await teacher.getByRole('heading',{name:'처음 사용하기 · 교사 개인 운영 설정',exact:true}).waitFor();
    await teacher.getByRole('button',{name:'임시 저장하고 나중에 설정',exact:true}).click();
    await teacher.getByRole('heading',{name:'프로그램 전체 현황',exact:true}).waitFor();
    await teacher.locator('.dashboard-metric').first().waitFor();
    assert.equal(await teacher.locator('.dashboard-toolkit-action').count(),1,
      'Dashboard keeps an in-flow 수업 도구 action');
    assert.equal(await teacher.locator('#toolkit-launcher').isVisible(),false,
      'The fixed toolkit launcher must not cover the dashboard');
    await teacher.locator('.dashboard-toolkit-action').click();
    await teacher.locator('#toolkit-panel-overlay').waitFor({state:'visible'});
    assert.equal(await teacher.locator('#toolkit-panel-overlay').isVisible(),true);
    await teacher.locator('#toolkit-panel-overlay .toolkit-panel-head button').click();
    await teacher.locator('#toolkit-panel-overlay').waitFor({state:'hidden'});
    assert.equal(await teacher.locator('.nav-item[aria-label="생각 모으기"]').count(),0,
      'Local teacher navigation must not expose cloud-only diagnostics');
    // The dashboard hides its dock while scrolling down to the toolkit; return to the top as a user can.
    // A busy headless browser sometimes drops the scroll of one Home key press: the key reaches the page, nothing
    // consumes it, and the page does not move. Press again, as a person would, until the page has gone up.
    for(let press=0;press<10;press++){
      await teacher.keyboard.press('Home');
      if(await teacher.waitForFunction(()=>window.scrollY===0,null,{timeout:3000}).then(()=>true,()=>false))break;
    }
    await teacher.waitForFunction(()=>window.scrollY===0&&!document.body.classList.contains('teacher-dock-hidden'));
    // Close a menu and immediately open another; the first menu must still become hidden/inert.
    await teacher.locator('#primary-nav').getByRole('button',{name:'과제·평가',exact:true}).click();
    const firstMenu=teacher.locator('#primary-nav-teacher-learn-menu');
    await firstMenu.waitFor({state:'visible'});
    await teacher.locator('#primary-nav').getByRole('button',{name:'과제·평가',exact:true}).click();
    await teacher.locator('#primary-nav').getByRole('button',{name:'수업 자료',exact:true}).click();
    await teacher.waitForTimeout(260);
    const firstMenuState=await firstMenu.evaluate(el=>({
      hidden:el.hidden,
      inert:el.inert===true||el.hasAttribute('inert'),
      ariaHidden:el.getAttribute('aria-hidden')==='true',
      tabIndexes:[...el.querySelectorAll('a[href],button')].every(item=>item.getAttribute('tabindex')==='-1'),
      focused:el.contains(document.activeElement)
    }));
    assert.deepEqual(firstMenuState,{hidden:true,inert:true,ariaHidden:true,tabIndexes:true,focused:false},
      'Closing menu cleanup must survive opening another menu');
    await teacher.locator('#primary-nav').getByRole('button',{name:'수업 자료',exact:true}).click();
    // Short tablet height: the inner list must fit on screen and scroll to its last item.
    await teacher.setViewportSize({width:768,height:300});
    await teacher.locator('#primary-nav').getByRole('button',{name:'설정',exact:true}).click();
    const settingsMenu=teacher.locator('#primary-nav-teacher-settings-menu');
    const shortMenuState=await settingsMenu.locator('.nav-dropdown-inner').evaluate(el=>{
      const menu=el.closest('.nav-dropdown'),menuRect=menu.getBoundingClientRect();
      const scrollable=el.scrollHeight>el.clientHeight+1;
      el.scrollTop=el.scrollHeight;
      const items=[...el.querySelectorAll('.nav-item')],last=items[items.length-1];
      const lastRect=last.getBoundingClientRect(),innerRect=el.getBoundingClientRect();
      return {scrollable,panelInside:menuRect.top>=0&&menuRect.bottom<=innerHeight+1,
        lastVisible:lastRect.top>=innerRect.top-1&&lastRect.bottom<=innerRect.bottom+1};
    });
    // The settings menu got shorter in the 2026-11-24 menu restructure and may now fit at 300px; scrolling
    // is only needed when it does not, but the last item must be reachable and the panel on screen either way.
    assert.deepEqual({panelInside:shortMenuState.panelInside,lastVisible:shortMenuState.lastVisible},{panelInside:true,lastVisible:true},
      'Short viewport dropdown must reach its last item without leaving the viewport '+JSON.stringify(shortMenuState));
    await teacher.locator('#primary-nav').getByRole('button',{name:'설정',exact:true}).click();
    await teacher.setViewportSize({width:1280,height:900});
    await teacher.screenshot({path:path.join(out,'teacher-desktop.png'),fullPage:true});
    report.stages.push('teacher overview dashboard, local-only menu, closed-menu cleanup and short dropdown rendered');

    // Physical phones are not controlled here: these are responsive/touch cases.
    for(const v of [{name:'PC viewport',width:1280,height:900,touch:false},{name:'Chromebook viewport',width:1366,height:768,touch:false},{name:'phone portrait emulation',width:390,height:844,touch:true},{name:'phone landscape emulation',width:844,height:390,touch:true}]){
      const context=await browser.newContext({viewport:{width:v.width,height:v.height},isMobile:v.touch,hasTouch:v.touch,locale:'ko-KR',timezoneId:'Asia/Seoul'});
      const page=await context.newPage();observe(page);await login(page,fixture.students[0]);await openAnswer(page);
      assert(!await page.getByText('비공개 모범 답안: 증발').count());
      assert(!await page.getByText('비공개 교사 메모').count());
      assert(!await page.getByText('물의 상태 변화를 떠올려 보세요.').count());
      const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>window.innerWidth+2);
      assert(!overflow,'Horizontal overflow: '+v.name);
      await page.screenshot({path:path.join(out,v.name.replaceAll(' ','-')+'.png'),fullPage:true});
      report.viewports.push({...v,overflow,passed:true,physical:false});await context.close();
    }
    report.stages.push('responsive portrait/landscape and hidden teacher fields verified');

    const clients=await Promise.all(fixture.students.map(async s=>{const context=await browser.newContext({viewport:{width:1280,height:900},locale:'ko-KR',timezoneId:'Asia/Seoul'});const page=await context.newPage();observe(page);return {student:s,context,page};}));
    await Promise.all(clients.map(async c=>{await login(c.page,c.student);await openAnswer(c.page);}));
    report.stages.push('35 independent browser logins and assignment views');
    await Promise.all(clients.map(async(c,i)=>{await c.page.locator('textarea.answer').fill('자동 저장 '+(i+1)+'번 답안: 물은 증발하여 공기 중으로 이동합니다.');await saved(c.page);}));
    report.stages.push('35 simultaneous actual 5-second autosaves');
    await Promise.all(clients.map(async(c,i)=>{const start=performance.now();await c.page.reload();await goStudentHome(c.page);report.homeRenderMs.push(performance.now()-start);await openAnswer(c.page);assert.equal(await c.page.locator('textarea.answer').inputValue(),'자동 저장 '+(i+1)+'번 답안: 물은 증발하여 공기 중으로 이동합니다.');}));
    report.stages.push('35 browser reloads restored server-confirmed answers');

    const first=clients[0];await first.context.setOffline(true);
    // Going offline, and a save that fails for lack of network, show a non-blocking band for students instead of a modal.
    await first.page.locator('#notice.student-band').getByText('인터넷 연결이 끊겼어요',{exact:false}).waitFor();
    await first.page.locator('textarea.answer').fill('통신 끊김 후 입력 보존');
    await first.page.getByRole('button',{name:'지금 저장·재시도'}).click();
    await first.page.getByText(/^저장 실패:/).waitFor();
    await first.page.locator('#notice.student-band').getByText('인터넷에 연결되지 않아',{exact:false}).waitFor();
    assert.equal(await first.page.evaluate(()=>Boolean(document.getElementById('app-notice-dialog')?.open)),false);
    assert.equal(await first.page.locator('textarea.answer').inputValue(),'통신 끊김 후 입력 보존');
    await first.context.setOffline(false);await first.page.getByRole('button',{name:'지금 저장·재시도'}).click();await saved(first.page);
    report.stages.push('offline error preserves input and recovers using real browser network offline mode');

    const staleTab=await first.context.newPage();observe(staleTab);
    await staleTab.goto(base+'/학생용_프로그램/essay.html');await openAnswer(staleTab);
    await first.page.locator('textarea.answer').fill('다른 창보다 먼저 저장한 답안');
    await first.page.getByRole('button',{name:'지금 저장·재시도'}).click();await saved(first.page);
    await staleTab.locator('textarea.answer').fill('오래된 창의 충돌 입력');
    await staleTab.getByRole('button',{name:'지금 저장·재시도'}).click();await staleTab.getByText(/^저장 실패: 다른 창/).waitFor();
    assert.equal(await staleTab.locator('textarea.answer').inputValue(),'오래된 창의 충돌 입력');
    assert.equal((await json(first.context,'detail?assignment_id='+fixture.assignment_id)).version.body,'다른 창보다 먼저 저장한 답안');await staleTab.close();
    report.stages.push('two-tab optimistic conflict preserves input and never overwrites first save');

    await first.context.clearCookies();await first.page.locator('textarea.answer').fill('세션 재로그인 뒤에도 남을 답안');
    await first.page.getByRole('button',{name:'지금 저장·재시도'}).click();await first.page.locator('#auth').waitFor({state:'visible'});await acknowledgeNotice(first.page,'로그인이 필요합니다');
    assert.equal(await first.page.locator('textarea.answer').inputValue(),'세션 재로그인 뒤에도 남을 답안');
    await first.page.locator('#login-form input[name=login]').fill(first.student.login);await first.page.locator('#login-form input[name=password]').fill(first.student.code);
    await first.page.locator('#login-form').getByRole('button',{name:'로그인',exact:true}).click();await first.page.locator('#auth').waitFor({state:'hidden'});
    await first.page.getByRole('button',{name:'지금 저장·재시도'}).click();await saved(first.page);
    assert.equal((await json(first.context,'detail?assignment_id='+fixture.assignment_id)).version.body,'세션 재로그인 뒤에도 남을 답안');
    report.stages.push('removed session cookie triggers same-account reauthentication without losing input');

    await Promise.all(clients.map(async(c,i)=>{
      await c.page.locator('textarea.answer').fill('최종 제출 '+(i+1)+'번: 물이 증발해 공기 중으로 이동합니다.');
      await submitAnswer(c.page);
      await c.page.getByText(/^제출 완료 ·/).waitFor({timeout:30000});
      assert(await c.page.locator('#workspace').getByRole('button',{name:'제출하기',exact:true}).isDisabled());
      const detail=await json(c.context,'detail?assignment_id='+fixture.assignment_id);
      assert.equal(detail.version.body,'최종 제출 '+(i+1)+'번: 물이 증발해 공기 중으로 이동합니다.');
      const retry=await json(c.context,'answer',{assignment_id:fixture.assignment_id,body:detail.version.body,submit:true,expected_version:detail.answer.current_version});
      assert.equal(retry.version,detail.answer.current_version);
    }));
    report.stages.push('35 simultaneous final submissions, exact contents, disabled edit and duplicate HTTP retry verified');
    const submissions=await json(teacherContext,'submissions?assignment_id='+fixture.assignment_id);
    assert.equal(submissions.students.length,35);assert(submissions.students.every(s=>s.submission_status==='submitted'));
    assert.equal(new Set(submissions.students.map(s=>s.id)).size,35);

    const student=clients[0];let detail=await json(student.context,'detail?assignment_id='+fixture.assignment_id);assert.equal(detail.result,null);
    const scores=Object.fromEntries(fixture.problem.rubrics.map(r=>[r.id,r.max_score]));
    const g=await json(teacherContext,'grade',{answer_version_id:detail.version.id,scores,feedback:'학생 개인 피드백',confirm:true});
    assert.equal((await json(student.context,'detail?assignment_id='+fixture.assignment_id)).result,null);
    await json(teacherContext,'publish',{grading_id:g.id});await student.page.reload();await openAnswer(student.page);
    await student.page.getByText('학생 개인 피드백',{exact:true}).first().waitFor();
    assert.equal((await json(clients[1].context,'detail?assignment_id='+fixture.assignment_id)).result,null);
    await student.page.screenshot({path:path.join(out,'student-public-feedback.png'),fullPage:true});
    report.stages.push('grading hidden before publication; own feedback only after teacher publish');

    await student.page.getByRole('button',{name:'과제 목록',exact:true}).click();
    await openAnswer(student.page,'탐구 이어가기');await student.page.getByText('전체 2문항 · 현재 2번').waitFor();
    await student.page.getByRole('button',{name:'이전 문제'}).click();await student.page.getByText('전체 2문항 · 현재 1번').waitFor();
    report.stages.push('ordered multi-question previous/next navigation');

    const secondAssignment=(await json(student.context,'assignments')).find(a=>a.title==='탐구 이어가기');
    await json(teacherContext,'assignment-state',{assignment_id:secondAssignment.id,state:'closed'});
    await json(teacherContext,'exception',{assignment_id:secondAssignment.id,student_id:fixture.students[0].id,due_at:'2099-01-01T00:00:00Z'});
    await student.page.getByRole('button',{name:'과제 목록',exact:true}).click();await openAnswer(student.page,'탐구 이어가기');
    assert(await student.page.locator('textarea.answer').isEnabled());
    await student.page.locator('textarea.answer').fill('개별 연장 뒤에도 제출할 수 있습니다.');
    await submitAnswer(student.page);await student.page.getByText(/^제출 완료 ·/).waitFor();
    report.stages.push('closed assignment reopens for individually extended student in actual UI');

    const csv=await teacherContext.request.get(base+'/api/essay/export?class_id='+fixture.class_id);assert(csv.ok());assert((await csv.text()).includes('개념 이해'));
    report.stages.push('CSV readable rubric names and class output');
    // Synthetic P1 teacher/student UI workflow; never call external AI.
    await openTeacherMenuItem(teacher,'수업 자료','문제은행·출제');
    await teacher.getByRole('button',{name:'새 문제 만들기',exact:true}).click();
    await teacher.locator('#workspace select[name=grade]').selectOption('5');
    for(const [name,value] of Object.entries({title:'경험 설명하기',subject:'국어',unit:'1단원',label:'근거 설명'}))await teacher.locator('#workspace input[name='+name+']').fill(value);
    await teacher.locator('#workspace summary',{hasText:'기준 불러오기·저장'}).click();
    await teacher.locator('#workspace input[name=templateName]').fill('국어 설명 기준');
    await teacher.locator('#workspace textarea[name=body]').fill('경험과 그 이유를 설명하세요.');
    await teacher.getByRole('button',{name:'현재 기준을 템플릿으로 저장',exact:true}).click();
    await teacher.getByText('템플릿을 저장했습니다. 다시 열면 선택할 수 있습니다.',{exact:true}).waitFor();
    await teacher.getByRole('button',{name:'문제 저장',exact:true}).click();
    await teacher.locator('.problem-row',{has:teacher.getByText('경험 설명하기',{exact:true})}).getByRole('button',{name:'수정',exact:true}).click();
    await teacher.locator('input[name=attachment]').setInputFiles({name:'참고.txt',mimeType:'text/plain',buffer:Buffer.from('가상 참고자료','utf8')});
    await teacher.getByRole('button',{name:'선택한 자료 첨부',exact:true}).click();await teacher.getByRole('link',{name:'참고.txt',exact:true}).waitFor();
    report.stages.push('P1 question creation, rubric template and protected attachment through teacher UI');
    await openTeacherMenuItem(teacher,'과제·평가','과제');
    await openFoldCard(teacher,'새 과제 배포');
    const problemValue=await teacher.locator('select[name=problem] option',{hasText:'경험 설명하기'}).first().getAttribute('value');await teacher.locator('select[name=problem]').selectOption(problemValue);await teacher.locator('select[name=target]').selectOption(fixture.students[0].id);
    await teacher.getByRole('button',{name:'배포 확정',exact:true}).click();await teacher.locator('#app-dialog').getByRole('button',{name:'배포하기',exact:true}).click();await teacher.getByText('문제를 배포했습니다.',{exact:true}).waitFor();
    const extendedAssignment=(await json(teacherContext,'assignments')).find(a=>a.title==='경험 설명하기');assert(extendedAssignment);
    await student.page.reload();await openAnswer(student.page,'경험 설명하기');
    const attachment=student.page.getByRole('link',{name:'참고.txt',exact:true}),fileUrl=base+await attachment.getAttribute('href');
    const fileResponse=await student.context.request.get(fileUrl);assert(fileResponse.ok());assert.equal(await fileResponse.text(),'가상 참고자료');assert.equal((await clients[1].context.request.get(fileUrl)).status(),403);
    await student.page.locator('textarea.answer').fill('경험에서 근거를 찾은 최초 답안');await submitAnswer(student.page);await student.page.getByText(/^제출 완료 ·/).waitFor();
    report.stages.push('P1 targeted assignment and student attachment authorization');
    const openGradeReport=async()=>{
      const trigger=teacher.locator('#primary-nav').getByRole('button',{name:'과제·평가',exact:true});
      await trigger.waitFor({state:'visible'});await trigger.focus();assert(await trigger.evaluate(el=>document.activeElement===el));
      await trigger.press('ArrowDown');await teacher.waitForFunction(el=>el.getAttribute('aria-expanded')==='true',await trigger.elementHandle());
      const menu=teacher.locator('#'+await trigger.getAttribute('aria-controls'));
      const target=menu.getByRole('button',{name:'과제',exact:true});await target.waitFor({state:'visible'});
      const count=await menu.getByRole('button').count();
      for(let i=0;i<count&&!await target.evaluate(el=>document.activeElement===el);i++)await teacher.keyboard.press('ArrowDown');
      assert(await target.evaluate(el=>document.activeElement===el),'menu item receives keyboard focus');await teacher.keyboard.press('Enter');
      await teacher.locator('section[data-assignment-id="'+extendedAssignment.id+'"]').getByRole('button',{name:'제출 현황·채점',exact:true}).click();
    };
    await openGradeReport();await teacher.getByRole('button',{name:'답안·채점',exact:true}).click();
    const extendedReport=await json(teacherContext,'submissions?assignment_id='+extendedAssignment.id);
    await teacher.locator('input[name="'+extendedReport.problem.rubrics[0].id+'"]').fill('4');await teacher.locator('textarea[name=feedback]').fill('근거를 잘 설명했습니다.');
    await openFoldCard(teacher,'자주 쓰는 피드백');await teacher.locator('input[name=phraseTitle]').fill('근거 칭찬');await teacher.getByRole('button',{name:'현재 피드백을 문구로 저장',exact:true}).click();await teacher.getByText('문구를 저장했습니다.',{exact:true}).waitFor();
    await teacher.getByRole('button',{name:'채점 완료 저장',exact:true}).click();await teacher.getByText('채점을 완료했습니다. 학생에게 공개하려면 결과 공개를 눌러 주세요.',{exact:true}).waitFor();
    assert.equal((await json(student.context,'detail?assignment_id='+extendedAssignment.id)).result,null);
    await teacher.getByRole('button',{name:'결과 공개',exact:true}).click();await teacher.getByText('평가 결과를 공개했습니다.',{exact:true}).waitFor();
    await student.page.reload();await openAnswer(student.page,'경험 설명하기');await student.page.getByText('근거를 잘 설명했습니다.',{exact:true}).first().waitFor();
    report.stages.push('P1 actual grading UI, feedback phrase save and separate publication');
    await openTeacherMenuItem(teacher,'기록·분석','학습 분석');await teacher.locator('select[name=statStudent]').selectOption(fixture.students[0].id);await teacher.getByText('같은 문제·기준 그룹 평균 4.00점 / 4점',{exact:true}).waitFor();
    await teacher.screenshot({path:path.join(out,'teacher-learning-statistics.png'),fullPage:true});
    await openTeacherMenuItem(teacher,'설정','계정·데이터·백업');await teacher.getByRole('heading',{name:'학교 개인정보 처리 안내·승인 설정',exact:true}).waitFor();
    assert(!await teacher.locator('input[name=policyApproved]').isChecked());assert(!await teacher.locator('input[name=externalAI]').isChecked());
    const settings=await json(teacherContext,'ai-settings');assert.equal(settings.policy_approved,false);assert.equal(settings.enabled,false);await teacher.screenshot({path:path.join(out,'teacher-policy-ai-disabled.png'),fullPage:true});
    report.stages.push('P1 analysis UI and unspecified school policy keeps real AI off');
    await openGradeReport();await teacher.locator('input[name=regradeAll]').uncheck();
    await Promise.all([teacher.waitForResponse(r=>r.url().endsWith('/api/essay/retake')&&r.request().method()==='POST'&&r.ok()),teacher.getByRole('button',{name:'과제 전체 재제출 허용',exact:true}).click().then(()=>teacher.locator('#app-dialog').getByRole('button',{name:'허용하기',exact:true}).click())]);
    await student.page.reload();await openAnswer(student.page,'경험 설명하기');await student.page.locator('textarea.answer').fill('근거를 보완한 수정 답안');await submitAnswer(student.page);await student.page.getByText(/^제출 완료 ·/).waitFor();
    assert.equal((await json(student.context,'detail?assignment_id='+extendedAssignment.id)).result,null);
    await student.page.getByRole('button',{name:'최초·수정 답안 나란히 비교',exact:true}).click();await student.page.getByRole('heading',{name:'최초·수정 답안 비교',exact:true}).waitFor();
    const comparison=student.page.getByRole('heading',{name:'최초·수정 답안 비교',exact:true}).locator('..');
    await comparison.getByText('경험에서 근거를 찾은 최초 답안',{exact:true}).waitFor();await comparison.getByText('근거를 보완한 수정 답안',{exact:true}).waitFor();await student.page.screenshot({path:path.join(out,'student-answer-comparison.png'),fullPage:true});
    report.stages.push('P1 whole-assignment no-regrade permission, preserved versions and comparison without automatic republication');
    // New-account first-run flow, private preferences, and honest target assessment.
    const setupContext=await browser.newContext({locale:'ko-KR',timezoneId:'Asia/Seoul'});await setupContext.addInitScript(origin=>{if(window.origin===origin)localStorage.setItem('thinkgrow-teacher-cards','all');},base);const setupPage=await setupContext.newPage();observe(setupPage);
    await setupPage.goto(base+'/교사용_프로그램/essay.html');await setupPage.getByText('교사 계정 만들기',{exact:true}).click();
    for(const [name,value] of Object.entries({name:'가상 설정 교사',login:'first-run-teacher',password:'synthetic-first-run-password'}))await setupPage.locator('#register-form input[name='+name+']').fill(value);
    await setupPage.locator('#register-form').getByRole('button',{name:'계정 만들기',exact:true}).click();await setupPage.getByRole('heading',{name:'처음 사용하기 · 교사 개인 운영 설정',exact:true}).waitFor();
    await setupPage.getByText(/^복구 코드:/).waitFor();await setupPage.getByRole('button',{name:'복구 코드를 보관했어요',exact:true}).click();
    await setupPage.locator('input[name=setupSchool]').fill('가상 학교');await setupPage.locator('summary',{hasText:'기기·학교망 확인 기록'}).click();await setupPage.locator('input[name=device_phone]').fill('1');
    await setupPage.getByRole('button',{name:'다음 단계',exact:true}).click();
    await setupPage.locator('textarea[name=retention]').fill('학교 담당자 확인 전 미정');await setupPage.getByRole('button',{name:'다음 단계',exact:true}).click();
    await setupPage.locator('select[name=aiProvider]').selectOption('openai');await setupPage.locator('input[name=aiProviderKey]').fill('sk-synthetic-browser-key-not-real');await setupPage.locator('input[name=aiProviderModel]').fill('synthetic-model');await setupPage.locator('input[name=aiProviderEnabled]').check();await setupPage.locator('input[name=setupAcknowledged]').check();
    await setupPage.getByRole('button',{name:'설정 저장 후 시작',exact:true}).click();await setupPage.getByRole('heading',{name:'프로그램 전체 현황',exact:true}).waitFor();
    let setupState=await json(setupContext,'teacher-setup');assert.equal(setupState.completed,true);assert.equal(setupState.document.devices.phone,1);assert.equal(setupState.policy.approved,false);assert.equal(setupState.document.device_test.status,'not_tested');assert.equal(setupState.school_35_device_verified,false);
    await json(setupContext,'login-measurement',{elapsed_ms:6500});setupState=await json(setupContext,'teacher-setup');assert.equal(setupState.document.login_target_seconds,3);assert.equal(setupState.measurements.personal_target_met,false);assert.equal(setupState.measurements.standard_three_seconds_met,false);
    assert.equal((await json(teacherContext,'teacher-setup')).document.login_target_seconds,3);
    const privateAI=await json(setupContext,'ai-settings');assert.equal(privateAI.has_key,true);assert.equal(privateAI.enabled,false);assert(!JSON.stringify(privateAI).includes('sk-synthetic-browser-key-not-real'));assert.equal((await json(teacherContext,'ai-settings')).has_key,false);
    await setupPage.reload();await setupPage.getByRole('heading',{name:'프로그램 전체 현황',exact:true}).waitFor();await openTeacherMenuItem(setupPage,'설정','계정·데이터·백업');await setupPage.getByRole('button',{name:'내 운영 설정 열기',exact:true}).click();await setupPage.getByRole('heading',{name:'내 운영 설정',exact:true}).waitFor();
    assert.equal(await setupPage.locator('input[name=device_phone]').inputValue(),'1');
    await setupPage.screenshot({path:path.join(out,'teacher-first-run-settings.png'),fullPage:true});await setupContext.close();
    report.stages.push('new account auto-login, private onboarding and encrypted personal OpenAI key, policy draft and personal versus standard timing (no real AI calls)');
    report.saveHttp=stats(report.requestMs.filter(r=>r.status===200).map(r=>r.ms));
    report.home=stats(report.homeMs);report.authenticatedHome=stats(report.homeRenderMs);report.problem=stats(report.detailMs);
    report.homeTimingDefinition='home includes scripted page navigation, login field filling, button action and rendering; authenticatedHome measures 35 concurrent reloads with existing sessions';
    report.students=35;report.exactFinalAnswers=35;report.passed=true;
    report.threeSecondTarget={saveHttpP95:report.saveHttp.p95<=3000,loginJourneyP95:report.home.p95<=3000,authenticatedHomeP95:report.authenticatedHome.p95<=3000,authenticatedHomeMax:report.authenticatedHome.max<=3000,problemP95:report.problem.p95<=3000,problemMax:report.problem.max<=3000};
    assert.equal(report.browserErrors.length,0,'Browser runtime errors');
  }catch(error){report.passed=false;report.error=error.stack;console.error(error.stack);process.exitCode=1;}
  finally{
    fs.writeFileSync(path.join(out,'browser-35-results.json'),JSON.stringify(report,null,2));
    console.log(JSON.stringify({passed:report.passed,students:report.students,stages:report.stages,saveHttp:report.saveHttp,home:report.home,authenticatedHome:report.authenticatedHome,homeTimingDefinition:report.homeTimingDefinition,problem:report.problem,threeSecondTarget:report.threeSecondTarget,error:report.error},null,2));
    if(browser)await browser.close();if(server){server.stdin.end();await Promise.race([new Promise(resolve=>server.once('exit',resolve)),delay(10000)]);if(server.exitCode===null)server.kill();}
  }
})();
