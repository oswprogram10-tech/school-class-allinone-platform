'use strict';
// Owned local cloud foundation only; no Firebase login, student DB or cloud API.
const {chromium} = require('playwright');
const {spawn} = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const net = require('node:net');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '..');
const output = path.resolve(process.env.TEST_RESULT_DIRECTORY || path.join(__dirname, 'device-results'));
const report = {kind: 'Firebase foundation and isolated static modules', games: [], physicalDevicesTested: 0, schoolWifiTested: false, passed: false};
let server, browser, log = '';
async function openTeacherMenu(page,name) {
  const trigger=page.getByRole('button',{name,exact:true});
  // Move the pointer off the navigation before using its hover-sensitive keyboard menu.
  await page.mouse.move(0,0);
  await trigger.waitFor({state:'visible'});
  await trigger.press('ArrowDown');
  await page.waitForFunction(el=>el.getAttribute('aria-expanded')==='true',await trigger.elementHandle());
  return page.locator('#'+await trigger.getAttribute('aria-controls'));
}
async function chooseTeacherMenuItem(page,menu,name) {
  const target=menu.getByRole('button',{name,exact:true});await target.waitFor({state:'visible'});
  const count=await menu.locator('a[href],button:not([disabled])').count();
  for(let i=0;i<count&&(await page.locator(':focus').getAttribute('aria-label'))!==name;i++)await page.keyboard.press('ArrowDown');
  assert.equal(await page.locator(':focus').getAttribute('aria-label'),name,'menu item receives keyboard focus');
  await target.press('Enter');
}
async function unusedPort() {
  const probe = net.createServer();
  await new Promise((resolve, reject) => probe.once('error', reject).listen(0, '127.0.0.1', resolve));
  const port = probe.address().port;
  await new Promise(resolve => probe.close(resolve));
  return port;
}
(async () => {
  try {
    const port = await unusedPort(), origin = 'http://127.0.0.1:' + port;
    const env = {...process.env, THINKGROW_ENV: 'emulator', GCLOUD_PROJECT: 'demo-think-grow', PORT: String(port), THINKGROW_PUBLIC_ORIGIN: origin};
    for (const name of ['GOOGLE_APPLICATION_CREDENTIALS', 'FIREBASE_TOKEN', 'ESSAY_DB_PATH']) delete env[name];
    server = spawn(process.env.PYTHON || 'python', ['-B', '-m', 'cloud.api_server', '--static-root', path.join(root, 'dist/firebase/hosting')], {cwd: root, env, stdio: ['ignore', 'pipe', 'pipe']});
    for (const stream of [server.stdout, server.stderr]) stream.on('data', chunk => log = (log + chunk.toString()).slice(-5000));
    browser = await chromium.launch(require('./browser_launch_options'));
    const context = await browser.newContext({viewport: {width: 1280, height: 800}, locale: 'ko-KR', reducedMotion:'reduce'});
    // Game content opens on the separate game site when the build configures one (GAME-TP). Answer that origin
    // locally so the preview never reaches the real game site, and expect the frame to use it.
    const gameOriginMatch=/GAME_ORIGIN\s*=\s*"([^"]*)"/.exec(fs.readFileSync(path.join(root,'dist/firebase/hosting/game-origin-config.mjs'),'utf8'));
    const gameOrigin=gameOriginMatch&&/^https:\/\/[^/]+$/.test(gameOriginMatch[1])?gameOriginMatch[1]:'';
    if(gameOrigin)await context.route(gameOrigin+'/**',route=>route.fulfill({status:200,contentType:'text/html',body:'<!doctype html><h1>합성 게임 사이트</h1>'}));
    // Keep the optional 3D backdrop out of this functional preview check.
    await context.addInitScript(expectedOrigin=>{if(window.origin===expectedOrigin)localStorage.setItem('thinkgrow-meadow','off');},origin);
    let ready = false;
    for (let attempt = 0; attempt < 40; attempt++) {
      if (server.exitCode !== null) throw new Error('Owned preview exited: ' + log);
      try { ready = (await context.request.get(origin + '/healthz', {timeout: 1000})).ok(); } catch {}
      if (ready) break;
      await new Promise(resolve => setTimeout(resolve, 200));
    }
    assert(ready, 'Cloud preview did not start');
    const page = await context.newPage();
    const entry=await context.newPage();
    await entry.route('**/api/essay/session',route=>route.fulfill({status:401,contentType:'application/json',body:'{"error":"login"}'}));
    await entry.goto(origin);
    assert.equal(new URL(entry.url()).pathname,'/','The root path should serve the public home page');
    await entry.locator('#hero-title').waitFor({state:'visible'});
    await entry.getByRole('button',{name:'로그인',exact:true}).click();
    await entry.getByRole('menuitem',{name:/^교사/}).click();
    await entry.waitForURL(url=>decodeURIComponent(new URL(url).pathname)==='/교사용_프로그램/essay.html');
    await entry.locator('#auth').waitFor({state:'visible'});
    assert.equal(await entry.getByRole('heading',{name:'교사 로그인'}).count(),1,'The public home must lead to teacher login');
    assert.equal(await entry.locator('#login-form').isVisible(),true);
    assert.equal(await entry.locator('a[href="/online-scope.html"]').count(),1,'Online scope explanation is consolidated on the login screen');
    assert.equal(await entry.getByRole('link',{name:/온라인 게임 관제실|익명 투표/}).count(),0);
    fs.mkdirSync(output, {recursive: true});
    await entry.screenshot({path: path.join(output, 'firebase-foundation-desktop.png'), fullPage: true});
    await entry.setViewportSize({width: 390, height: 844});
    assert(await entry.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
    await entry.screenshot({path: path.join(output, 'firebase-foundation-phone.png'), fullPage: true});
    await entry.close();
    const lockedTeacher=await context.newPage();
    await lockedTeacher.route('**/api/essay/session',route=>route.fulfill({status:401,contentType:'application/json',body:'{"error":"login"}'}));
    await lockedTeacher.goto(origin+'/교사용_프로그램/essay.html');
    await lockedTeacher.locator('#primary-nav').waitFor({state:'attached'});
    assert.equal(await lockedTeacher.locator('#primary-nav').isVisible(),false);
    assert.equal(await lockedTeacher.locator('#cloud-game-link').count(),0);
    assert.equal(await lockedTeacher.locator('#cloud-vote-link').count(),0);
    await lockedTeacher.close();
    const lockedGames=await context.newPage();
    await lockedGames.route('**/api/essay/session',route=>route.fulfill({status:401,contentType:'application/json',body:'{"error":"login"}'}));
    await lockedGames.goto(origin+'/cloud-games.html');
    await lockedGames.waitForFunction(()=>document.getElementById('notice')?.textContent.startsWith('온라인 게임 관제실은 교사 전용입니다.'),null,{timeout:5000});
    const gameNotice=await lockedGames.locator('#notice').textContent();
    assert.equal(gameNotice,'온라인 게임 관제실은 교사 전용입니다. 교사 계정으로 로그인한 뒤 다시 열어 주세요.');
    assert.equal(await lockedGames.locator('#dashboard').isVisible(),false);
    const dashboardLink=lockedGames.getByRole('link',{name:'교사 로그인 화면 열기',exact:true});
    assert.equal(await dashboardLink.getAttribute('href'),'/교사용_프로그램/essay.html');
    await dashboardLink.click();
    await lockedGames.waitForURL(url=>decodeURIComponent(new URL(url).pathname)==='/교사용_프로그램/essay.html');
    await lockedGames.locator('#auth').waitFor({state:'visible'});
    await lockedGames.close();
    const directStudent=await context.newPage();
    await directStudent.route('**/api/essay/session',route=>route.fulfill({status:401,contentType:'application/json',body:'{"error":"login"}'}));
    await directStudent.goto(origin+'/학생용_프로그램/essay.html');
    await directStudent.locator('#auth').waitFor({state:'visible'});
    assert.equal(await directStudent.locator('#login-form').isVisible(),true);
    assert.equal(await directStudent.locator('#login-form input[name=password]').getAttribute('pattern'),'[0-9]{6}');
    assert.equal(await directStudent.locator('#login-form input[name=password]').getAttribute('maxlength'),'6');
    await directStudent.goto(origin+'/학생용_프로그램/lesson-entry.html');
    await directStudent.waitForURL(url=>decodeURIComponent(new URL(url).pathname)==='/학생용_프로그램/essay.html');
    await directStudent.locator('#auth').waitFor({state:'visible'});
    assert.equal(await directStudent.locator('#login-form').isVisible(),true);
    await directStudent.close();
    let qrLoginPayload=null;const qrStudent=await context.newPage();
    await qrStudent.route('**/api/essay/session',route=>route.fulfill({status:401,contentType:'application/json',body:'{"error":"login"}'}));
    await qrStudent.route('**/api/essay/lesson-login',async route=>{qrLoginPayload=route.request().postDataJSON();await route.abort();});
    await qrStudent.goto(origin+'/학생용_프로그램/lesson-entry.html#token=synthetic-one-use-token');
    await qrStudent.waitForURL(url=>decodeURIComponent(new URL(url).pathname)==='/학생용_프로그램/essay.html');
    await qrStudent.locator('#auth').waitFor({state:'visible'});
    assert.equal(new URL(qrStudent.url()).hash,'');assert.equal(qrLoginPayload,null);
    assert.equal(await qrStudent.locator('#login-form').isVisible(),true);
    await qrStudent.close();
    const noStudentSession=await context.newPage();let unauthenticatedGameRequests=0;
    await noStudentSession.route('**/api/essay/session',route=>route.fulfill({status:401,contentType:'application/json',body:'{"error":"login"}'}));
    await noStudentSession.route('**/api/games/**',route=>{unauthenticatedGameRequests++;return route.abort();});
    await noStudentSession.goto(origin+'/game-entry.html#game=drawer-sort&class_id=mock-class&room_code=1234');
    await noStudentSession.getByText('학생용 프로그램에서 학생 ID와 숫자 접속 코드로 로그인한 뒤 게임 QR을 다시 열어 주세요.',{exact:true}).waitFor();
    assert.equal(await noStudentSession.locator('#qr-help').isVisible(),true);
    assert.equal(await noStudentSession.locator('#join').isVisible(),false);
    assert.equal(unauthenticatedGameRequests,0,'Unauthenticated entry must not request participation or join');
    await noStudentSession.close();
    const loggedStudent=await context.newPage();
    await loggedStudent.route('**/api/essay/session',route=>route.fulfill({status:200,contentType:'application/json',body:'{"id":"synthetic-student","role":"student","name":"합성 학생"}'}));
    // GAME-T5: a built-in game runs as a platform product, so it opens through the same admission ticket as an uploaded game.
    await loggedStudent.route('**/api/games/**',route=>{
      const path=new URL(route.request().url()).pathname;let body={success:true};
      if(path.endsWith('/participation'))body={games:[{id:'drawer-sort',title:'서랍 정리',path:'/api/games/drawer-sort/content/index.html',class_id:'mock-class',runtime_type:'static'}]};
      else if(path.endsWith('/content-grant'))body={path:'/api/games/drawer-sort/content/g/mockmockmockmockmock/index.html'};
      else if(path==='/api/games/drawer-sort/content/g/mockmockmockmockmock/index.html')return route.fulfill({status:200,contentType:'text/html',body:'<!doctype html><h1>합성 기본 게임 제품</h1>'});
      return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(body)});
    });
    await loggedStudent.goto(origin+'/game-entry.html#game=drawer-sort&class_id=mock-class&room_code=1234');
    await loggedStudent.getByRole('button',{name:'게임에 입장하기'}).waitFor();
    await loggedStudent.getByRole('button',{name:'게임에 입장하기'}).click();
    // Static games open inside the student play shell (it watches the room); the game path never enters the address bar.
    await loggedStudent.waitForURL(url=>new URL(url).pathname==='/game-play.html');
    await loggedStudent.waitForFunction(expected=>document.getElementById('game-frame')?.getAttribute('src')===expected,gameOrigin+'/api/games/drawer-sort/content/g/mockmockmockmockmock/index.html');
    assert.equal(new URL(loggedStudent.url()).search+new URL(loggedStudent.url()).hash,'');
    await loggedStudent.close();
    const installedStudent=await context.newPage();let customJoin=null;
    await installedStudent.route('**/api/essay/session',route=>route.fulfill({status:200,contentType:'application/json',body:'{"id":"synthetic-student","role":"student","name":"합성 학생"}'}));
    await installedStudent.route('**/api/games/**',route=>{
      const request=route.request(),path=new URL(request.url()).pathname;let body={success:true};
      if(path.endsWith('/participation'))body={games:[{id:'quiz-cards',title:'플래시 퀴즈 카드',path:'/api/games/quiz-cards/content/index.html',class_id:'mock-class',runtime_type:'static'}]};
      else if(path.endsWith('/join'))customJoin=request.postDataJSON();
      else if(path.endsWith('/content-grant'))body={path:'/api/games/quiz-cards/content/g/mockmockmockmockmock/index.html'};
      else if(path==='/api/games/quiz-cards/content/g/mockmockmockmockmock/index.html')return route.fulfill({status:200,contentType:'text/html',body:'<!doctype html><h1>합성 설치 게임 콘텐츠</h1>'});
      return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(body)});
    });
    await installedStudent.goto(origin+'/game-entry.html#game=quiz-cards&class_id=mock-class&room_code=5678');
    await installedStudent.getByRole('heading',{name:'플래시 퀴즈 카드'}).waitFor();
    await installedStudent.getByRole('button',{name:'게임에 입장하기'}).click();
    await installedStudent.waitForURL(url=>new URL(url).pathname==='/game-play.html');
    await installedStudent.waitForFunction(expected=>document.getElementById('game-frame')?.getAttribute('src')===expected,gameOrigin+'/api/games/quiz-cards/content/g/mockmockmockmockmock/index.html');
    assert.equal(new URL(installedStudent.url()).search+new URL(installedStudent.url()).hash,'','Admission path must not enter the address bar');
    assert.deepEqual(customJoin,{class_id:'mock-class',room_code:'5678'});await installedStudent.close();
    // GAME-T5: Hosting no longer carries the built-in game copies or the old cookie SDK.
    for (const copy of ['/play/drawer-sort/index.html', '/play/shape-clippers/index.html', '/play/edu-road/index.html', '/play/colorful-lab/index.html',
      '/games/fraction_blitz/index.html', '/games/word_match/index.html', '/game_sdk.js']) {
      const response = await page.request.get(origin + copy);
      assert.equal(response.status(), 404, copy + ' must not exist on Hosting');
      report.games.push({path: copy, status: 404});
    }
    const onboardingErrors=[], calls=[];
    const setup={document:{school:'',devices:{pc:1,phone:0,chromebook:0,tablet:0},
      device_test:{status:'not_tested',date:'',notes:''},network:{name:'',status:'not_tested',date:'',tested_devices:0,notes:''},
      login_target_seconds:3,acknowledged:false},revision:0,completed:false,policy:{approved:false,external_ai_approved:false},
      cloud_approvals:{},cloud:{storage_location:'us-central1 (미국)',auth_location:'Firebase 관리 위치',hosting_location:'전 세계 CDN',public_endpoint:true,data_access_allowed:false},
      measurements:{count:0,p95_ms:null},school_35_device_verified:false};
    let savedPayload=null,backupPayload=null;
    const backupPolicy={revision:0,enabled:false,backup_on_lesson_close:false,schedulable:false,retention:{status:'undecided',days:null,basis:'',manual_hold:false},privacy_basis:{status:'undecided',note:''},school_confirmation:{status:'unknown',source:''}};
    page.on('pageerror',error=>onboardingErrors.push(error.message));
    await page.route('**/api/essay/**',async route=>{
      const action=new URL(route.request().url()).pathname.split('/').at(-1);calls.push(action);
      let data;
      if(action==='session')data={id:'synthetic-browser-teacher',role:'teacher',name:'합성 교사'};
      else if(action==='teacher-setup')data=setup;
      else if(action==='ai-settings')data={revision:0,has_key:false,model:'gpt-4o-mini',account_enabled:false,server_allowed:true};
      else if(action==='backup-policy')data=backupPolicy;
      else if(action==='backup-policy-save'){backupPayload=route.request().postDataJSON();Object.assign(backupPolicy,backupPayload,{revision:backupPolicy.revision+1});data=backupPolicy;}
      else if(action==='teacher-setup-save'){savedPayload=route.request().postDataJSON();setup.revision++;data=setup;}
      else return route.fulfill({status:500,contentType:'application/json',body:JSON.stringify({error:'Unexpected data API before approval: '+action})});
      await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(data)});
    });
    await page.goto(origin+'/교사용_프로그램/essay.html');
    assert.equal(decodeURIComponent(new URL(page.url()).pathname),'/교사용_프로그램/essay.html','An existing teacher session resumes in the teacher app');
    await page.getByRole('heading',{name:'처음 사용하기 · 교사 개인 운영 설정'}).waitFor();
    await openTeacherMenu(page,'수업');
    assert.equal(await page.locator('.nav-item[aria-label="생각 모으기"]').count(),1,
      'Cloud teacher navigation must keep the supported diagnostics entry');
    await page.keyboard.press('Escape');
    await openTeacherMenu(page,'수업');
    assert.equal(await page.locator('#cloud-game-link').isVisible(),true);
    assert.equal(await page.locator('#cloud-vote-link').isVisible(),true);
    await page.keyboard.press('Escape');
    // Online backup settings live only in 설정 → 계정·데이터·백업; onboarding points there.
    await page.getByRole('heading',{name:'온라인 백업·이메일 인증',exact:true}).waitFor();
    await page.getByRole('button',{name:'계정·데이터·백업 열기',exact:true}).click();
    await page.getByRole('heading',{name:'내 온라인 백업 설정',exact:true}).waitFor();
    assert.equal(await page.locator('#settings-records').getByRole('heading',{name:'내 온라인 백업 설정',exact:true}).count(),1);
    assert.equal(await page.locator('input[name=cloudBackupEnabled]').isChecked(),false);
    assert.equal(await page.locator('input[name=cloudBackupOnLessonClose]').isDisabled(),true);
    assert.equal(await page.getByRole('button',{name:'내 자료 지금 백업 · 이어서 진행',exact:true}).count(),0);
    assert.equal(await page.getByRole('button',{name:'실행 기록 새로고침',exact:true}).count(),0);
    assert.equal(await page.getByRole('heading',{name:'보유 기간 만료 백업 검토',exact:true}).count(),0);
    await page.getByRole('button',{name:'내 백업 정책 저장',exact:true}).click();
    await page.waitForFunction(()=>document.getElementById('notice').textContent.includes('내 백업 설정을 저장했습니다'));
    assert.equal(backupPayload.enabled,false);assert.equal(backupPayload.backup_on_lesson_close,false);assert.equal(backupPayload.retention.status,'undecided');
    assert(!calls.some(p=>['backup-runs','backup-expiry-review','backup-create','backup-preview','backup-restore','backup-rehearse','backup-expiry-delete','library','privacy-requests','audit','archived-classes','ai-providers','students'].includes(p)),'Unapproved settings must not fetch protected records or backup data');
    const setupNavEvents=[],setupStarted=Date.now();
    const onSetupRequest=request=>{if(new URL(request.url()).pathname==='/api/essay/teacher-setup')setupNavEvents.push({event:'request',method:request.method(),ms:Date.now()-setupStarted});};
    const onSetupResponse=response=>{if(new URL(response.url()).pathname==='/api/essay/teacher-setup')setupNavEvents.push({event:'response',status:response.status(),ms:Date.now()-setupStarted});};
    page.on('request',onSetupRequest);page.on('response',onSetupResponse);
    await page.evaluate(()=>{
      window.__previewSetupNav=[];
      for(const type of ['keydown','click'])document.addEventListener(type,event=>{
        const button=event.target.closest?.('button[aria-label="처음 설정"]');
        if(button)window.__previewSetupNav.push({type,key:type==='keydown'?event.key:null,trusted:event.isTrusted});
      },true);
    });
    try{
      const settingsMenu=await openTeacherMenu(page,'설정');
      await chooseTeacherMenuItem(page,settingsMenu,'처음 설정');
      await page.getByRole('heading',{name:'처음 사용하기 · 교사 개인 운영 설정'}).waitFor();
    }catch(error){
      report.setupNavigationDiagnostic={events:setupNavEvents};
      try{report.setupNavigationDiagnostic.ui=await page.evaluate(()=>({
        menuEvents:window.__previewSetupNav||[],notice:document.querySelector('#notice')?.innerText||'',
        dialogs:[...document.querySelectorAll('dialog[open]')].map(dialog=>dialog.innerText),
        headings:[...document.querySelectorAll('#workspace h1,#workspace h2')].map(heading=>heading.innerText).slice(0,20),
        currentNav:[...document.querySelectorAll('#primary-nav [aria-current="page"]')].map(element=>element.getAttribute('aria-label')||element.innerText)
      }));}catch(diagnosticError){report.setupNavigationDiagnostic.uiError=diagnosticError.message;}
      throw error;
    }finally{page.off('request',onSetupRequest);page.off('response',onSetupResponse);}
    await page.getByRole('button',{name:'다음 단계',exact:true}).click();
    await page.getByRole('heading',{name:'온라인 사용에 필요한 학교 확인'}).waitFor();
    assert.equal(await page.locator('select[name=overseas_storage]').inputValue(),'pending');
    await page.getByRole('button',{name:'임시 저장하고 나중에 설정'}).click();
    await page.waitForFunction(()=>document.getElementById('notice').textContent.includes('설정을 저장했습니다'));
    assert.equal(savedPayload.cloud_approvals.public_endpoint,'pending');
    assert(!calls.some(p=>['classes','assignments','problems'].includes(p)),'Unapproved account must not fetch student data');
    assert.deepEqual(onboardingErrors,[]);
    report.onboarding={rendered:true,pendingSaved:true,noStudentDataRequested:true};
    await page.unroute('**/api/essay/**');
    await page.route('**/api/essay/**',route=>{
      const url=new URL(route.request().url());const data=url.pathname.endsWith('/session')?{id:'mock-teacher',role:'teacher'}:[{id:'mock-class',name:'합성 학급'}];
      return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(data)});
    });
    let quizInstalled=false,engineConfigured=false,engineStart=null,engineTicket=null,engineLaunch=null;const activeGameRooms=new Map(),quizInstallId='install-quiz-1';
    const catalogItem={id:'quiz-cards',name:'플래시 퀴즈 카드',version:'1.0.0',author:'합성 카탈로그',category:'종합 퀴즈',description:'합성 시험용 정적 게임',runtime_type:'static',signature_status:'static',can_install:true,requires_operator_approval:false,persists_data:false,transports:['http'],endpoints:{student:'/index.html'}};
    let sdkShown=false;const sdkId='sdk-game-1';
    let pointerShown=false,pointerFollow='pinned',pointerPinned='1.0.0',versionPost=null;const pointerId='ptr-install-1';
    const pointerGame=()=>({id:pointerId,install_id:pointerId,source_module_id:'ptr-game',title:'공용 파일 게임',is_builtin:false,module_status:'installed',version:pointerFollow==='latest'?'1.1.0':pointerPinned,follow:pointerFollow,pinned_version:pointerFollow==='pinned'?pointerPinned:null,latest_version:'1.1.0',previous_version:null,has_rollback:false,runtime_type:'static',studentPath:'/api/games/'+pointerId+'/content/index.html',shared:true,shared_share_id:'share-ptr',running:false,room_code:null});
    const statusGames=()=>[
      {id:'drawer-sort',title:'서랍 정리',is_builtin:true,module_status:'built-in',runtime_type:'static',studentPath:'/api/games/drawer-sort/content/index.html',running:activeGameRooms.has('drawer-sort'),room_code:activeGameRooms.get('drawer-sort')||null},
      {id:'alley8',title:'8번 골목',is_builtin:true,module_status:'built-in',runtime_type:'bundled-engine',engine_configured:engineConfigured,studentPath:'/play/alley8/student/',running:activeGameRooms.has('alley8'),room_code:activeGameRooms.get('alley8')||null},
      ...(quizInstalled?[{id:quizInstallId,install_id:quizInstallId,source_module_id:'quiz-cards',title:'플래시 퀴즈 카드',is_builtin:false,module_status:'installed',version:'1.0.0',previous_version:null,has_rollback:false,runtime_type:'static',studentPath:'/api/games/'+quizInstallId+'/content/index.html',running:activeGameRooms.has(quizInstallId),room_code:activeGameRooms.get(quizInstallId)||null}]:[]),
      ...(pointerShown?[pointerGame()]:[]),
      ...(sdkShown?[{id:sdkId,install_id:sdkId,source_module_id:'sdk-game',title:'SDK 시험 게임',is_builtin:false,module_status:'installed',version:'1.0.0',previous_version:null,has_rollback:false,runtime_type:'static',sdk_major:1,studentPath:'/api/games/'+sdkId+'/content/index.html',running:activeGameRooms.has(sdkId),room_code:activeGameRooms.get(sdkId)||null}]:[]),
    ];
    await page.route('**/api/games/**',async route=>{
      const url=new URL(route.request().url()),path=url.pathname;let data={success:true};
      if(path==='/api/games/catalog')data={catalog:[catalogItem]};
      else if(path==='/api/games/status')data={games:statusGames(),scopeMode:'multiple-classes-per-engine'};
      else if(path==='/api/games/install'){quizInstalled=true;data={success:true,module_id:quizInstallId,install_id:quizInstallId,source_module_id:'quiz-cards',version:'1.0.0',status:'installed'};}
      else if(path==='/api/games/'+pointerId+'/versions')data={module_id:pointerId,follow:pointerFollow,pinned_version:pointerFollow==='pinned'?pointerPinned:null,versions:[{version:'1.0.0',approved_at:'2026-11-01T00:00:00Z',file_count:3},{version:'1.1.0',approved_at:'2026-11-10T00:00:00Z',file_count:4}]};
      else if(path==='/api/games/'+pointerId+'/version'){versionPost=route.request().postDataJSON();if(versionPost.follow==='latest')pointerFollow='latest';else{pointerFollow='pinned';pointerPinned=versionPost.pin;}data={success:true};}
      else if(path==='/api/games/'+sdkId+'/sdk-results')data={success:true,results:[{name:'합성 학생',progress:1,stage:'끝',score:3,max_score:5,correct:3,total:5,status:'finished'},{name:'다른 학생',progress:0.4,stage:'문제 2',score:null,max_score:null,correct:null,total:null,status:'playing'}],score_source:'student_device_report',official_grade:false};
      else if(path.endsWith('/start')){const id=path.split('/').at(-2),code=id===quizInstallId?'5678':id===sdkId?'9012':'1234';if(id==='alley8')engineStart=route.request().postDataJSON();activeGameRooms.set(id,code);data={success:true,room_code:code,status:'running'};}
      else if(path.endsWith('/engine-ticket')){engineTicket=route.request().postDataJSON();data={launch_url:'https://engine.example/teacher',token:'synthetic-engine-ticket'};}
      await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(data)});
    });
    // GMCOLLAGE: the row of four tabs is gone and the collage replaced the lists; the plain lists are the high contrast screen, so this part opens them with forced colors on.
    await page.emulateMedia({forcedColors:'active'});
    await page.goto(origin+'/cloud-games.html#explore');
    await page.getByRole('heading',{name:'승인된 게임 카탈로그'}).waitFor();
    await page.getByRole('button',{name:'내 계정에 설치',exact:true}).click();
    await page.getByText('이미 설치되어 있습니다.',{exact:true}).waitFor();
    assert.equal(await page.locator('#installed').getByText('상태: installed · 버전 1.0.0',{exact:true}).count(),1,'Only this teacher’s installation should be shown');
    // GAME-P2: version picker on a pointer install.
    pointerShown=true;await page.evaluate(()=>{location.hash='#library';});
    await page.evaluate(()=>document.getElementById('game-status-refresh').click());
    const pointerCard=page.locator('#installed .card').filter({has:page.getByRole('heading',{name:'공용 파일 게임',exact:true})});
    await pointerCard.getByText('버전 1.0.0에 고정되어 있습니다',{exact:true}).waitFor();
    await pointerCard.getByText('새 버전 1.1.0이 있습니다.',{exact:true}).waitFor();
    await pointerCard.getByText('공유 받은 게임입니다. 승인된 공용 파일을 함께 씁니다.',{exact:true}).waitFor();
    const dismissNotice=async()=>{const close=page.locator('#notice-dismiss');if(await close.isVisible())await close.click();};
    await dismissNotice();
    await pointerCard.getByRole('button',{name:'버전 관리',exact:true}).click();
    await pointerCard.getByLabel('항상 최신 승인 버전 (권장)').waitFor();
    assert.equal(await pointerCard.locator('input[type=radio]').count(),3,'latest option plus two approved versions');
    assert.equal(await pointerCard.getByLabel('버전 1.0.0',{exact:false}).isChecked(),true,'the pinned version is preselected');
    const previousViewport=page.viewportSize();
    await page.setViewportSize({width:360,height:800});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true,'no horizontal scroll at 360px');
    if(previousViewport)await page.setViewportSize(previousViewport);
    await pointerCard.getByLabel('항상 최신 승인 버전 (권장)').check();
    await dismissNotice();
    await pointerCard.getByRole('button',{name:'적용',exact:true}).click();
    await pointerCard.getByText('최신 승인 버전을 따라갑니다 · 지금 버전 1.1.0',{exact:true}).waitFor();
    assert.deepEqual(versionPost,{follow:'latest'});
    pointerShown=false;
    await page.evaluate(()=>document.getElementById('game-status-refresh').click());
    await pointerCard.waitFor({state:'detached'});
    await page.emulateMedia({forcedColors:'none'});
    await page.evaluate(()=>{location.hash='#operation';});
    const builtInCard=page.locator('#games .card').filter({has:page.getByRole('heading',{name:'서랍 정리',exact:true})});
    await builtInCard.getByRole('button',{name:'학급 방 열기 · QR/코드 만들기'}).click();
    const roomDialog=page.locator('#game-room-dialog');
    await roomDialog.getByText('학급 방 코드: 1234',{exact:true}).waitFor();
    const gameLink=await roomDialog.getByRole('link',{name:'학생 참여 링크'}).getAttribute('href');
    assert.equal(new URL(gameLink).pathname,'/game-entry.html');assert.match(new URL(gameLink).hash,/room_code=1234/);assert.match(new URL(gameLink).hash,/game=drawer-sort/);
    assert.equal(new URL(gameLink).search,'','No credentials or student data may be placed in the QR URL');
    assert.equal(await roomDialog.locator('canvas').count(),1,'Built-in game QR must render');
    await roomDialog.getByRole('button',{name:'닫기',exact:true}).click();
    const moduleCard=page.locator('#games .card').filter({has:page.getByRole('heading',{name:'플래시 퀴즈 카드',exact:true})});
    await moduleCard.getByRole('button',{name:'학급 방 열기 · QR/코드 만들기'}).click();
    await roomDialog.getByText('학급 방 코드: 5678',{exact:true}).waitFor();
    assert.equal(await roomDialog.locator('canvas').count(),1,'Installed game QR must render');
    const moduleLink=await roomDialog.getByRole('link',{name:'학생 참여 링크'}).getAttribute('href');assert.match(new URL(moduleLink).hash,/game=install-quiz-1/);
    await roomDialog.getByRole('button',{name:'닫기',exact:true}).click();
    // GAME-S2R: only an SDK game's room menu offers the result view (textContent only).
    assert.equal(await page.getByRole('button',{name:'게임 결과 새로 보기',exact:true}).count(),0,'no result view without an SDK game');
    sdkShown=true;await page.evaluate(()=>document.getElementById('game-status-refresh').click());
    const sdkCard=page.locator('#games .card').filter({has:page.getByRole('heading',{name:'SDK 시험 게임',exact:true})});
    await sdkCard.getByRole('button',{name:'학급 방 열기 · QR/코드 만들기'}).click();
    await roomDialog.waitFor();await roomDialog.getByRole('button',{name:'닫기',exact:true}).click();
    const sdkActive=page.locator('#active-games .card').filter({has:page.getByRole('heading',{name:'SDK 시험 게임',exact:true})});
    await sdkActive.locator('summary').click();
    assert.equal(await page.getByRole('button',{name:'게임 결과 새로 보기',exact:true}).count(),1,'exactly the SDK game offers it');
    await sdkActive.getByRole('button',{name:'게임 결과 새로 보기',exact:true}).click();
    await sdkActive.getByText('학생 기기에서 보고한 게임 결과입니다. 공식 평가 성적이 아닙니다.',{exact:true}).waitFor();
    await sdkActive.getByText('합성 학생 · 3/5점 · 문항 3/5 · 완료',{exact:true}).waitFor();
    await sdkActive.getByText('다른 학생 · 점수 없음 · 문항 기록 없음 · 진행 중 40%',{exact:true}).waitFor();
    sdkShown=false;
    const unconfiguredEngine=page.locator('#games .card').filter({has:page.getByRole('heading',{name:'8번 골목',exact:true})});
    await unconfiguredEngine.getByText('실행할 수 없습니다: 이 서버에 번들 게임 실행 환경(THINKGROW_ENGINE_ORIGIN·THINKGROW_ENGINE_BRIDGE_SECRET)이 설정되지 않았습니다.',{exact:true}).waitFor();
    assert.equal(await unconfiguredEngine.getByRole('button',{name:'학급 방 열기 · QR/코드 만들기'}).count(),0);
    engineConfigured=true;await unconfiguredEngine.getByRole('button',{name:'실행 환경 다시 확인',exact:true}).click();
    await page.getByText('실행 환경이 확인되었습니다. 게임 방을 열 수 있습니다.',{exact:true}).waitFor();
    await page.locator('#games .card').filter({has:page.getByRole('heading',{name:'8번 골목',exact:true})}).getByRole('button',{name:'학급 방 열기 · QR/코드 만들기'}).click();
    await roomDialog.waitFor();assert.deepEqual(engineStart,{class_id:'mock-class'});await roomDialog.getByRole('button',{name:'닫기',exact:true}).click();
    const engineCard=page.locator('#active-games .card').filter({has:page.getByRole('heading',{name:'8번 골목',exact:true})});
    assert.equal(await engineCard.getByRole('button',{name:'교사용 게임 화면 열기'}).count(),1,'Bundled engine teacher action remains available');
    await page.route('https://engine.example/teacher',route=>{engineLaunch={method:route.request().method(),body:route.request().postData()};return route.fulfill({status:200,contentType:'text/html',body:'<!doctype html><title>합성 엔진</title>'});});
    await engineCard.getByRole('button',{name:'교사용 게임 화면 열기'}).click();
    await page.waitForURL('https://engine.example/teacher');
    assert.deepEqual(engineTicket,{class_id:'mock-class'});assert.equal(engineLaunch.method,'POST');
    assert.equal(new URLSearchParams(engineLaunch.body).get('token'),'synthetic-engine-ticket');
    const samplePoll={id:'mock-poll',class_id:'mock-class',title:'합성 투표',description:'',join_code:'123456',
      status:'open',show_results:false,allow_multiple:false,options:[{id:'opt_1',text:'가',votes:0},{id:'opt_2',text:'나',votes:0}]};
    // X5b: teachers make polls inside the teacher app (covered by test_vote_ui_x5.js); vote.html is the QR
    // participation page, so a teacher who opens it without a code is sent to the in-app vote screen.
    await page.goto(origin+'/vote.html');
    await page.waitForURL(url=>decodeURIComponent(new URL(url).pathname)==='/교사용_프로그램/essay.html'&&new URL(url).searchParams.get('view')==='vote');
    const voteLink=origin+'/vote.html#'+new URLSearchParams({class_id:'mock-class',code:samplePoll.join_code}).toString();
    const guest=await context.newPage();let submittedVote=null;
    await guest.route('**/api/essay/session',route=>route.fulfill({status:401,contentType:'application/json',body:'{"error":"login"}'}));
    await guest.route('**/api/vote/**',async route=>{
      const data=route.request().postDataJSON();
      if(route.request().url().endsWith('/submit'))submittedVote=data;
      await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({poll:{...samplePoll,options:samplePoll.options.map(o=>({...o,votes:null}))}})});
    });
    await guest.goto(origin+'/vote.html');
    await guest.getByText('교사가 안내한 QR로 참여',{exact:true}).waitFor();
    assert.equal(await guest.locator('input').count(),0,'Direct anonymous poll-entry form must not be exposed');
    await guest.close();
    const voter=await context.newPage();
    await voter.route('**/api/essay/session',route=>route.fulfill({status:401,contentType:'application/json',body:'{"error":"login"}'}));
    await voter.route('**/api/vote/**',async route=>{
      const data=route.request().postDataJSON();
      if(route.request().url().endsWith('/submit'))submittedVote=data;
      await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({poll:{...samplePoll,options:samplePoll.options.map(o=>({...o,votes:null}))}})});
    });
    await voter.goto(voteLink);
    await voter.getByRole('radio',{name:'가',exact:true}).check();
    await voter.getByRole('button',{name:'선택한 내용 투표하기'}).click();
    await voter.getByText('투표를 제출했습니다.',{exact:true}).waitFor();
    assert.deepEqual(submittedVote.selected_option_ids,['opt_1']);
    assert.equal(submittedVote.join_code,'123456');
    await voter.close();report.cloudPages={teacherOnlyGameRoom:true,approvedCatalogInstall:true,teacherOwnedInstallStatus:true,builtInGameRoomQr:true,installedModuleRoomQr:true,studentSessionGate:true,installedModuleParticipationPath:true,bundledEngineTeacherAction:true,teacherVoteOpensInApp:true,qrOnlyAnonymousVote:true,mockedBackend:true};
    report.passed = true;
    console.log(JSON.stringify(report));
  } catch (error) {
    report.error = error.stack || error.message;
    console.error(report.error);
    process.exitCode = 1;
  } finally {
    if (browser) await browser.close();
    if (server && server.exitCode === null) {
      server.kill();
      await Promise.race([new Promise(resolve => server.once('exit', resolve)), new Promise(resolve => setTimeout(resolve, 5000))]);
    }
    fs.mkdirSync(output, {recursive: true});
    fs.writeFileSync(path.join(output, 'firebase-preview-browser.json'), JSON.stringify(report, null, 2));
  }
})();
