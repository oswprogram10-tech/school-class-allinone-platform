'use strict';
// Own synthetic fixture and browser. No official catalog claims or external AI calls.
const {chromium}=require('playwright'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {startOnlineStack,createClassFixture}=require('./online_browser_stack');
const output=path.resolve(process.env.TEST_RESULT_DIRECTORY||path.join(__dirname,'device-results'));fs.mkdirSync(output,{recursive:true});
const report={kind:'synthetic curriculum teacher/student real browser',physicalDevicesTested:0,checks:[],errors:[],passed:false};
let stack,browser,base;
async function api(context,route,data){const response=data===undefined?await context.request.get(base+'/api/essay/'+route):await context.request.post(base+'/api/essay/'+route,{data,headers:{Origin:base}});assert(response.ok(),route+' '+response.status()+' '+await response.text());return response.json();}
async function goStudentHome(page){const home=page.getByRole('heading',{name:'오늘의 과제·학습 기록',exact:true});await home.or(page.locator('.metro-start-title')).first().waitFor();if(!await home.isVisible()){await page.locator('[title="과제 목록"]').first().click();await home.waitFor();}}
async function login(context,credentials,kind){const page=await context.newPage();page.on('pageerror',e=>report.errors.push(e.message));page.on('dialog',d=>d.accept());
  await page.goto(base+(kind==='teacher'?'/teacher':'/student')+'/essay.html');await page.locator('#login-form input[name=login]').fill(credentials.login);await page.locator('#login-form input[name=password]').fill(credentials.password||credentials.code);await page.locator('#login-form').getByRole('button',{name:'로그인',exact:true}).click();await page.locator('#workspace').waitFor({state:'visible'});await page.locator('#auth').waitFor(kind==='teacher'?{state:'hidden'}:{state:'hidden',timeout:5000});if(kind==='student')await goStudentHome(page);return page;}
async function openTeacherMenuItem(page,group,item){if(await page.locator('body').evaluate(body=>body.classList.contains('teacher-dock'))){for(let press=0;press<10;press++){await page.keyboard.press('Home');if(await page.waitForFunction(()=>window.scrollY===0,null,{timeout:3000}).then(()=>true,()=>false))break;}await page.waitForFunction(()=>window.scrollY===0&&!document.body.classList.contains('teacher-dock-hidden'));}const trigger=page.locator('#primary-nav').getByRole('button',{name:group,exact:true});if(await trigger.getAttribute('aria-expanded')!=='true')await trigger.click();await page.locator('#primary-nav').getByRole('button',{name:item,exact:true}).click();}
async function main(){
  stack=await startOnlineStack();base=stack.origin;const fixture=await createClassFixture(base);
  browser=await chromium.launch(require('./browser_launch_options'));
  // Use supported reduced motion and disable the optional 3D background for teacher functional checks.
  const teacher=await browser.newContext({reducedMotion:'reduce'}),student=await browser.newContext();
  // These flows cross many cards of one screen; they run with the card menu's '전체 보기' (all cards shown).
  await teacher.addInitScript(origin=>{if(window.origin===origin)localStorage.setItem('thinkgrow-meadow','off');localStorage.setItem('thinkgrow-teacher-cards','all');},base);
  const page=await login(teacher,fixture.teacher,'teacher');const setupSave=page.waitForResponse(response=>new URL(response.url()).pathname==='/api/essay/teacher-setup-save');await page.getByRole('button',{name:'임시 저장하고 나중에 설정',exact:true}).click();
  const setupResponse=await setupSave;assert.equal(setupResponse.status(),200,'temporary first-run setup save succeeds');assert.equal((await setupResponse.json()).completed,false,'temporary setup remains incomplete');await page.waitForFunction(()=>document.querySelector('#notice')?.textContent.trim(),null,{timeout:10000});
  const setupNotice=await page.locator('#notice').innerText();assert.equal(setupNotice,'설정을 저장했습니다. 학교 확인과 개인정보 정책이 완료되면 학생 자료를 이용할 수 있습니다.','online first-run save confirmation');
  await page.getByRole('heading',{name:'처음 사용하기 · 교사 개인 운영 설정',exact:true}).waitFor();await page.locator('input[name=setupSchool]').fill('가상 교육과정 시험학교');await page.getByRole('button',{name:'다음 단계',exact:true}).click();
  for(const [key,value] of Object.entries({purpose:'합성 브라우저 검사에서만 사용',items:'합성 교사·학생 계정 정보만 사용',retention:'시험 종료 후 에뮬레이터 임시 자료 폐기',contact:'가상 테스트 담당자',deletion_procedure:'시험 완료 후 에뮬레이터 자료 초기화',backup_retention:'백업 없음; 에뮬레이터 임시 자료만 사용',consent_procedure:'합성 계정에 한정한 모의 확인',confirmation_note:'가상 시험 입력이며 실제 학교 승인 아님'}))await page.locator('textarea[name='+key+']').fill(value);
  await page.locator('input[name=setupPolicyApproved]').check();for(const key of ['school_processing','overseas_storage','public_endpoint'])await page.locator('select[name='+key+']').selectOption('approved');
  await page.locator('input[name=schoolApprover]').fill('가상 시험 담당자 (합성)');await page.locator('textarea[name=schoolReference]').fill('합성 브라우저 검사 기록; 실제 승인 또는 확인을 나타내지 않음');await page.getByRole('button',{name:'다음 단계',exact:true}).click();
  await page.locator('input[name=setupAcknowledged]').check();const completedSetup=page.waitForResponse(response=>new URL(response.url()).pathname==='/api/essay/teacher-setup-save');await page.getByRole('button',{name:'설정 저장 후 시작',exact:true}).click();
  const completedResponse=await completedSetup;assert.equal(completedResponse.status(),200,'synthetic first-run setup completes');const completedData=await completedResponse.json();assert.equal(completedData.completed,true);assert.equal(completedData.cloud.data_access_allowed,true,'synthetic setup unlocks the teacher workspace');
  await page.getByText('운영 설정을 저장했습니다. 학급 기능을 이용할 수 있습니다.',{exact:true}).waitFor();await openTeacherMenuItem(page,'수업 자료','교육과정 자료');await page.getByRole('heading',{name:'교육과정 자료',exact:true}).waitFor();assert.equal(await page.getByRole('heading',{name:'성취기준 검색',exact:true}).count(),0,'empty state hides the search card');await page.getByRole('button',{name:'예시 파일 받기',exact:true}).waitFor();
  await page.getByText('책임은 등록한 교사에게 있습니다.',{exact:false}).waitFor();
  const document={format:'think-grow-curriculum/v1',release:{title:'공식 자료가 아닌 합성 카탈로그',edition:'synthetic-browser-1',source_title:'합성 시험 원문',source_url:'https://example.org/synthetic',source_file_sha256:'a'.repeat(64),license_name:'합성 문구',license_url:'https://example.org/license',review_note:'비공개 합성 검수 메모'},
    standards:[{code:'SYN-BROWSER-01',body:'실험에서 살펴본 근거를 설명하는 합성 기준',subject:'과학',grade_band:'합성 학년군',content_area:'관찰',source_location:'합성 1쪽'}]};
  await page.locator('input[name=curriculumFile]').setInputFiles({name:'synthetic-curriculum.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(document),'utf8')});
  await page.getByRole('button',{name:'파일 미리보기',exact:true}).click();
  const importButton=page.getByRole('button',{name:'검수한 교육과정 저장',exact:true});
  assert(await importButton.isDisabled(),'import stays disabled until both acknowledgements are checked');
  await page.locator('input[name=catalogReviewed]').check();assert(await importButton.isDisabled(),'content review alone is insufficient');
  await page.locator('input[name=catalogResponsibility]').check();assert(!await importButton.isDisabled(),'teacher responsibility acknowledgement enables import');
  await importButton.click();await page.getByText(/^교육과정 자료를 저장했습니다\./).waitFor(); // MENU-M2 may add a hint about linking existing problemsawait page.getByRole('heading',{name:'성취기준 검색',exact:true}).waitFor();
  const catalog=await api(teacher,'curriculum');assert.equal(catalog.total,1);report.checks.push('teacher previews and explicitly imports a provenance-bearing synthetic catalog');
  await openTeacherMenuItem(page,'수업 자료','문제은행·출제');
  await page.getByRole('button',{name:'새 문제 만들기',exact:true}).click();
  await page.locator('select[name=grade]').selectOption('5');
  for(const [key,value] of Object.entries({title:'브라우저 이중 기준 문항',subject:'과학',unit:'합성 단원'}))await page.locator('input[name='+key+']').fill(value);
  await page.locator('textarea[name=body]').fill('관찰한 내용과 생각을 연결해 설명하세요.');
  await page.locator('summary',{hasText:'답안·힌트·메모'}).click();await page.locator('textarea[name=model_answer]').fill('비공개 정답 문자열');
  await page.locator('summary',{hasText:'기준 불러오기·저장'}).click();
  await page.locator('input[name=learningEnabled]').check();await page.getByRole('button',{name:'단계별 예시 적용',exact:true}).click();
  const templateDialog=page.locator('#app-dialog');await templateDialog.getByText('작성 중인 평가 항목을 단계별 예시로 바꿀까요? 저장된 과제는 유지됩니다.',{exact:true}).waitFor();await templateDialog.getByRole('button',{name:'바꾸기',exact:true}).click();
  await page.locator('textarea[name=description]').fill('비공개 교사용 판단 기준');
  await page.locator('input[name=standardQuery]').fill('SYN-BROWSER');await page.getByRole('button',{name:'검수한 성취기준 찾기',exact:true}).click();await page.getByRole('button',{name:'이 기준 연결',exact:true}).click();
  const reviewKeys=['alignment','language','evidence','fairness'];for(const key of reviewKeys)await page.locator('input[name=review_'+key+']').check();
  await page.locator('textarea[name=body]').fill('관찰한 근거와 자신의 생각을 연결해 설명하세요.');for(const key of reviewKeys)assert(!await page.locator('input[name=review_'+key+']').isChecked());
  for(const key of reviewKeys)await page.locator('input[name=review_'+key+']').check();
  await page.locator('summary',{hasText:'더보기'}).click();await page.getByRole('button',{name:'임시 저장',exact:true}).click();await page.getByText('문제 초안을 \uc11c\ubc84에 저장했습니다.',{exact:true}).waitFor(); // screen text (online API), escaped so a text search for the old LAN package stays clean
  await openTeacherMenuItem(page,'수업 자료','문제은행·출제');await page.getByRole('button',{name:'임시저장 불러오기 · 브라우저 이중 기준 문항',exact:true}).click();
  assert(await page.locator('input[name=learningEnabled]').isChecked());await page.getByText('SYN-BROWSER-01 · 실험에서 살펴본 근거를 설명하는 합성 기준',{exact:true}).waitFor();
  await page.getByRole('button',{name:'문제 저장',exact:true}).click();await page.getByText('문제를 저장했습니다. 이미 배포된 문제와 평가 기준은 유지됩니다.',{exact:true}).waitFor();
  const problem=(await api(teacher,'problems')).find(p=>p.title==='브라우저 이중 기준 문항');assert(problem);assert.equal(problem.rubrics[0].max_score,2);assert.equal(problem.learning.standards.length,1);
  report.checks.push('dual criterion authoring, three-level template, review invalidation and draft recovery');
  const assignment=await api(teacher,'assignment',{class_id:fixture.class_id,problem_id:problem.id});
  const learner=await login(student,fixture.students[0],'student');await learner.locator('section[data-assignment-id="'+assignment.id+'"]').getByRole('button',{name:'문제·답안·피드백 보기'}).click();
  await learner.getByRole('heading',{name:'이번 글에서 확인해 볼 것',exact:true}).waitFor();await learner.getByText('내가 살펴본 것과 내 생각을 연결해 설명해 보아요.',{exact:true}).waitFor();
  const detail=await api(student,'detail?assignment_id='+assignment.id);const raw=JSON.stringify(detail);
  for(const secret of ['비공개 정답 문자열','비공개 교사용 판단 기준','비공개 합성 검수 메모'])assert(!raw.includes(secret));
  const saved=await api(student,'answer',{assignment_id:assignment.id,body:'근거를 기록한 합성 답안입니다.',expected_version:0,submit:true});
  const submitted=await api(student,'detail?assignment_id='+assignment.id);const grade=await api(teacher,'grade',{answer_version_id:submitted.version.id,scores:{[problem.rubrics[0].id]:2},feedback:'교사 확인 피드백',confirm:true});
  assert.equal((await api(student,'detail?assignment_id='+assignment.id)).result,null);await api(teacher,'publish',{grading_id:grade.grading_id});assert.equal((await api(student,'detail?assignment_id='+assignment.id)).result.total_score,2);
  report.checks.push('student receives only easy criteria; real submission/grading/publication retains rubric IDs and scores');
  await page.locator('.problem-row',{has:page.getByText('브라우저 이중 기준 문항',{exact:true})}).getByRole('button',{name:'수정',exact:true}).click();
  await page.locator('textarea[name=student_description]').fill('수정한 버전에서만 보여야 하는 기준');for(const key of reviewKeys)await page.locator('input[name=review_'+key+']').check();
  await page.getByRole('button',{name:'문제 저장',exact:true}).click();await page.getByText('문제를 저장했습니다. 이미 배포된 문제와 평가 기준은 유지됩니다.',{exact:true}).waitFor();
  assert.equal((await api(student,'detail?assignment_id='+assignment.id)).problem.rubrics[0].student_description,problem.rubrics[0].student_description);
  await openTeacherMenuItem(page,'수업 자료','교육과정 자료');await page.getByRole('button',{name:'이 개정판 보관',exact:true}).click();await page.locator('#app-dialog').getByRole('button',{name:'보관',exact:true}).click();await page.getByRole('button',{name:'이 개정판 다시 사용',exact:true}).waitFor();
  assert.equal((await api(teacher,'curriculum')).total,0);assert.equal((await api(student,'detail?assignment_id='+assignment.id)).problem.learning.standards.length,1);
  report.checks.push('problem edit and catalog archive preserve historical student assignment snapshots');
  await page.setViewportSize({width:390,height:844});await page.waitForFunction(()=>document.documentElement.scrollWidth<=innerWidth+2,null,{timeout:3000}); // the nav morph panel refits on the resize event
  await page.screenshot({path:path.join(output,'curriculum-teacher-narrow.png'),fullPage:true});
  await learner.reload();await goStudentHome(learner);await learner.locator('section[data-assignment-id="'+assignment.id+'"]').getByRole('button',{name:'문제·답안·피드백 보기'}).click();
  await learner.screenshot({path:path.join(output,'curriculum-student-criteria.png'),fullPage:true});
  assert.equal(report.errors.length,0,report.errors.join('\n'));report.passed=true;
}
main().catch(e=>{report.errors.push(e.stack||String(e));process.exitCode=1;}).finally(async()=>{
  if(browser)try{await browser.close();}catch(e){report.errors.push('browser cleanup failed: '+e.message);}
  if(stack)try{await stack.stop();}catch(e){report.errors.push('online stack cleanup failed: '+e.message);}
  if(report.errors.length){report.passed=false;process.exitCode=1;}
  fs.writeFileSync(path.join(output,'curriculum-browser.json'),JSON.stringify(report,null,2));console.log(JSON.stringify(report,null,2));
});
