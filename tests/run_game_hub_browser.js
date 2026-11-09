'use strict';
// CI-only owned 8000/8080/3000/5000 servers, synthetic names, no live essay data.
const {chromium}=require('playwright'),{spawn}=require('node:child_process'),fs=require('node:fs'),os=require('node:os'),path=require('node:path'),assert=require('node:assert/strict');
const isolation=require('./game_test_isolation');
if(process.env.RUN_GAME_HUB_INTEGRATION!=='1'){console.log('Game hub browser integration requires the isolated CI flag.');process.exit(0);}
const root=path.resolve(__dirname,'..');isolation.verifyCheckout(root);
const out=path.resolve(process.env.TEST_RESULT_DIRECTORY||path.join(__dirname,'device-results')),temp=fs.mkdtempSync(path.join(os.tmpdir(),'thinkgrow-game-hub-'));
const base='http://127.0.0.1:8000',wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const report={kind:'full-page game hub with owned real game servers',physicalDevicesTested:0,schoolWifiTested:false,stages:[],browserErrors:[],popups:0,passed:false};
let server,browser,context,serverLog='';
async function data(route,body){isolation.requireOwner(server);const response=body?await context.request.post(base+route,{data:body}):await context.request.get(base+route);assert(response.ok(),route+' HTTP '+response.status());return response.json();}
(async()=>{
  try{
    fs.mkdirSync(out,{recursive:true});
    await isolation.checkPorts();
    const env=isolation.environment(temp);
    server=spawn(process.env.PYTHON||'python',['-B','-m','서버.start_server'],{cwd:root,env,stdio:['ignore','pipe','pipe']});
    server.on('error',error=>{serverLog+='\n'+error.message;});
    for(const stream of [server.stdout,server.stderr])stream.on('data',b=>serverLog=(serverLog+b.toString()).slice(-12000));
    browser=await chromium.launch(require('./browser_launch_options'));context=await browser.newContext({viewport:{width:1600,height:1000},locale:'ko-KR'});
    let ready=false;
    for(let i=0;i<100;i++){
      if(server.exitCode!==null||server.signalCode!==null||!server.pid)throw Error('Owned server exited or failed to spawn: '+serverLog);
      try{isolation.requireOwner(server);const response=await context.request.get(base+'/api/status',{timeout:1500});if(response.ok()){ready=true;break;}}catch{}
      await wait(200);
    }assert(ready,'Synthetic game server startup timed out');
    const page=await context.newPage();page.on('pageerror',e=>report.browserErrors.push(e.message));page.on('popup',()=>report.popups++);page.on('dialog',d=>d.accept());
    await page.route('https://fonts.googleapis.com/**',r=>r.abort());await page.route('https://fonts.gstatic.com/**',r=>r.abort());
    await page.goto(base+'/교사용_프로그램/');await page.locator('button[onclick="openUnifiedGameHubModal()"]').click();
    await page.waitForURL('**/game-hub.html?tab=minigame');await page.getByRole('heading',{name:'🎮 통합 게임 관제실',exact:true}).waitFor();
    assert.equal(await page.locator('#unifiedGameHubModal').count(),0);
    await page.waitForFunction(()=>['alley8','donut','pico'].every(t=>gameHubRunning[t]));
    assert.equal(await page.locator('#alley8TeacherFrame').getAttribute('src'),'about:blank');assert.equal(await page.locator('#donutTeacherFrame').getAttribute('src'),'about:blank');
    assert((await page.locator('#gameHubMain').boundingBox()).width>=1500);
    await page.screenshot({path:path.join(out,'game-hub-minigame-page.png'),fullPage:true});report.stages.push('legacy entry navigates to a full-width page without modal/popup; inactive engines stay unloaded');
    await page.getByRole('button',{name:'▶ 전체 시작',exact:true}).click();await page.getByText('게임을 시작했습니다. 학생 화면에서 참여할 수 있습니다.',{exact:true}).waitFor();assert.equal((await data('/api/game/status')).status,'RUNNING');
    await page.getByRole('button',{name:'⏹️ 게임 종료',exact:true}).click();await page.getByText('게임을 종료했습니다.',{exact:true}).waitFor();assert.equal((await data('/api/game/status')).status,'ENDED');
    report.stages.push('real central mini-game start/stop acknowledgement and state verified');
    for(const [tab,frameId,child] of [['alley8','alley8TeacherFrame','#room-code-display'],['donut','donutTeacherFrame','#setupRoomTitle'],['pico','picoTeacherFrame','#groupsContainer']]){
      await page.locator('#hubTabBtn_'+tab).click();assert.equal(new URL(page.url()).searchParams.get('tab'),tab);
      await page.frameLocator('#'+frameId).locator(child).waitFor({timeout:15000});assert((await page.locator('#'+frameId).boundingBox()).height>=520);
      await page.screenshot({path:path.join(out,'game-hub-'+tab+'-page.png'),fullPage:true});
    }
    report.stages.push('real Alley/Donut/Pico teacher dashboards load with existing cookies and large iframes');
    await page.getByRole('button',{name:'🎨 맵 스튜디오 열기',exact:true}).click();await page.frameLocator('#picoTeacherFrame').locator('#editorCanvas').waitFor();assert.equal(new URL(page.url()).searchParams.get('view'),'studio');
    await page.screenshot({path:path.join(out,'game-hub-pico-studio-page.png'),fullPage:true});await page.getByRole('button',{name:'관제 화면으로 돌아가기',exact:true}).click();await page.frameLocator('#picoTeacherFrame').locator('#groupsContainer').waitFor();assert.equal(report.popups,0);
    await page.reload();await page.frameLocator('#picoTeacherFrame').locator('#groupsContainer').waitFor();assert.equal(new URL(page.url()).searchParams.get('tab'),'pico');report.stages.push('Pico studio is in-page; dashboard return and refresh preserve tab; zero popup windows');
    await page.locator('#btnPicoToggleServer').click();await page.getByText('서버 중지됨 (학생 플레이 차단 상태)',{exact:true}).waitFor();assert.equal((await data('/api/pico/status')).running,false);
    await page.locator('#btnPicoToggleServer').click();await page.frameLocator('#picoTeacherFrame').locator('#groupsContainer').waitFor();assert.equal((await data('/api/pico/status')).running,true);report.stages.push('real owned Pico stop/start updates offline gate and restores the iframe');
    await page.setViewportSize({width:390,height:844});assert(!await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2));await page.screenshot({path:path.join(out,'game-hub-phone-page.png'),fullPage:true});report.stages.push('responsive narrow viewport has no horizontal page overflow (emulation only)');
    const denied=await browser.newContext();const response=await denied.request.post(base+'/api/game/control',{data:{action:'start'}});assert.equal(response.status(),403);await denied.close();report.stages.push('unauthenticated direct game control remains forbidden');
    await page.getByRole('link',{name:'학급 대시보드로 돌아가기',exact:true}).click();await page.waitForURL(url=>decodeURIComponent(url.pathname)==='/교사용_프로그램/');assert.equal((await data('/api/pico/status')).running,true);report.stages.push('return to class page does not stop games or lose server state');
    // Exercise class selection through the real teacher UI, not only the API.
    await data('/api/essay/register',{login:'game-ui-owner',name:'합성 게임 교사',password:'synthetic-password-123'});
    await data('/api/essay/login',{login:'game-ui-owner',password:'synthetic-password-123'});
    const classroom=await data('/api/essay/class',{name:'합성 관제 학급'});
    const learner=await data('/api/essay/student',{class_id:classroom.id,name:'합성 게임 학생'});
    await page.setViewportSize({width:1600,height:1000});await page.goto(base+'/교사용_프로그램/game-hub.html?tab=pico');
    await page.frameLocator('#picoTeacherFrame').locator('#groupsContainer').waitFor();await page.locator('#btnPicoToggleServer').click();
    await page.getByText('서버 중지됨 (학생 플레이 차단 상태)',{exact:true}).waitFor();await page.locator('#gameHubClass').selectOption({label:'합성 관제 학급'});
    await page.locator('#btnPicoToggleServer').click();await page.frameLocator('#picoTeacherFrame').locator('#groupsContainer').waitFor();
    assert.equal((await data('/api/pico/status')).scope.class_id,classroom.id);await page.getByText(/생각쑥쑥 학급 제한 모드/).waitFor();
    await page.screenshot({path:path.join(out,'game-hub-class-bound.png'),fullPage:true});
    const learnerContext=await browser.newContext();await learnerContext.request.post(base+'/api/essay/login',{data:{login:learner.login,password:learner.code}});
    const learnerPage=await learnerContext.newPage();await learnerPage.goto(base+'/학생용_프로그램/game-entry.html');await learnerPage.getByRole('link',{name:'피코 파크 · 학급 제한'}).waitFor();
    await learnerPage.screenshot({path:path.join(out,'game-student-entry.png'),fullPage:true});await learnerContext.close();
    report.stages.push('teacher UI class reservation and authenticated student entry list work through the same main port');
    await page.locator('#btnPicoToggleServer').click();await page.getByText('서버 중지됨 (학생 플레이 차단 상태)',{exact:true}).waitFor();await page.locator('#gameHubRelease').click();
    await page.getByText('학급 연결을 해제했습니다. 다음 시작에서 학급을 선택할 수 있습니다.',{exact:true}).waitFor();assert.equal((await data('/api/pico/status')).scope,null);
    assert.equal(report.browserErrors.length,0,'Runtime errors');assert.equal(report.popups,0,'Unexpected popup');report.passed=true;
  }catch(error){report.error=error.stack;process.exitCode=1;console.error(error.stack);if(browser){const page=browser.contexts()[0]?.pages()[0];if(page)await page.screenshot({path:path.join(out,'game-hub-failure.png'),fullPage:true}).catch(()=>{});}}
  finally{
    try{await isolation.stopOwned(server);if(server&&(server.signalCode!==null||(server.exitCode!==null&&server.exitCode!==0)))throw Error('Owned server exit code '+server.exitCode+' signal '+server.signalCode);await isolation.checkPorts();}catch(error){report.cleanupError=error.message;report.passed=false;process.exitCode=1;}
    if(browser)await browser.close();fs.writeFileSync(path.join(out,'game-hub-results.json'),JSON.stringify(report,null,2));console.log(JSON.stringify({gameHubBrowser:report},null,2));
    // Only a disposable synthetic directory created by this script is removed.
    if(server?.exitCode!==null||server?.signalCode!==null)fs.rmSync(temp,{recursive:true,force:true});
  }
})();
