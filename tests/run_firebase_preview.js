'use strict';
// Owned local cloud foundation only; no Firebase login, student DB or cloud API.
const {chromium} = require('playwright');
const {spawn} = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const net = require('node:net');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '..');
const output = path.join(__dirname, 'device-results');
const report = {kind: 'Firebase foundation and isolated static modules', games: [], physicalDevicesTested: 0, schoolWifiTested: false, passed: false};
let server, browser, log = '';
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
    const context = await browser.newContext({viewport: {width: 1280, height: 800}, locale: 'ko-KR'});
    let ready = false;
    for (let attempt = 0; attempt < 40; attempt++) {
      if (server.exitCode !== null) throw new Error('Owned preview exited: ' + log);
      try { ready = (await context.request.get(origin + '/healthz', {timeout: 1000})).ok(); } catch {}
      if (ready) break;
      await new Promise(resolve => setTimeout(resolve, 200));
    }
    assert(ready, 'Cloud preview did not start');
    const page = await context.newPage();
    await page.goto(origin);
    await page.getByRole('heading', {name: '함께 생각하고 배움을 이어가는 온라인 배움터'}).waitFor();
    await page.getByRole('link', {name: '교사 로그인 · 처음 설정하기'}).waitFor();
    assert.equal(await page.locator('input[type=password]').count(), 0, 'Foundation must not pretend login works');
    fs.mkdirSync(output, {recursive: true});
    await page.screenshot({path: path.join(output, 'firebase-foundation-desktop.png'), fullPage: true});
    await page.setViewportSize({width: 390, height: 844});
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
    await page.screenshot({path: path.join(output, 'firebase-foundation-phone.png'), fullPage: true});
    await page.setViewportSize({width: 1280, height: 800});
    for (const id of ['drawer-sort', 'shape-clippers', 'edu-road', 'colorful-lab']) {
      const errors = [];
      const onError = error => errors.push(error.message);
      page.on('pageerror', onError);
      await page.goto(origin + '/play/' + id + '/index.html');
      await page.locator('#root > *').first().waitFor({timeout: 15000});
      assert.equal(await page.evaluate(() => window.origin), 'null', 'Module must keep opaque-origin isolation');
      assert(await page.evaluate(() => { localStorage.setItem('foundation-check', 'yes'); return localStorage.getItem('foundation-check') === 'yes'; }));
      assert.deepEqual(errors, [], id + ': browser execution failed');
      page.off('pageerror', onError);
      report.games.push({id, rendered: true, opaqueOrigin: true, ephemeralStorage: true});
    }
    const onboardingErrors=[], calls=[];
    const setup={document:{school:'',devices:{pc:1,phone:0,chromebook:0,tablet:0},
      device_test:{status:'not_tested',date:'',notes:''},network:{name:'',status:'not_tested',date:'',tested_devices:0,notes:''},
      login_target_seconds:3,acknowledged:false},revision:0,completed:false,policy:{approved:false,external_ai_approved:false},
      cloud_approvals:{},cloud:{storage_location:'us-central1 (미국)',auth_location:'Firebase 관리 위치',hosting_location:'전 세계 CDN',public_endpoint:true,data_access_allowed:false},
      measurements:{count:0,p95_ms:null},school_35_device_verified:false};
    let savedPayload=null,backupPayload=null;
    const backupPolicy={revision:0,enabled:false,schedulable:false,retention:{status:'undecided',days:null,basis:'',manual_hold:false},privacy_basis:{status:'undecided',note:''},school_confirmation:{status:'unknown',source:''}};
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
    await page.getByRole('heading',{name:'처음 사용하기 · 교사 개인 운영 설정'}).waitFor();
    await page.getByRole('heading',{name:'내 온라인 백업 설정',exact:true}).waitFor();
    assert.equal(await page.locator('input[name=cloudBackupEnabled]').isChecked(),false);
    await page.getByRole('button',{name:'내 백업 정책 저장',exact:true}).click();
    await page.waitForFunction(()=>document.getElementById('notice').textContent.includes('내 백업 설정을 저장했습니다'));
    assert.equal(backupPayload.enabled,false);assert.equal(backupPayload.retention.status,'undecided');
    await page.getByRole('button',{name:'다음 단계',exact:true}).click();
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
    await page.route('**/api/essay/**',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(
      route.request().url().endsWith('/session')?{id:'mock-teacher',role:'teacher'}:[{id:'mock-class',name:'합성 학급'}])}));
    await page.route('**/api/games/**',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({room_code:'1234'})}));
    await page.goto(origin+'/cloud-games.html');
    await page.getByRole('button',{name:'학급 방 열기 · QR/코드 만들기'}).first().click();
    await page.getByText('학급 방 코드: 1234',{exact:true}).waitFor();
    assert.equal(await page.locator('canvas').count(),1,'Game join QR must render');
    const samplePoll={id:'mock-poll',class_id:'mock-class',title:'합성 투표',description:'',join_code:'123456',
      status:'open',show_results:false,allow_multiple:false,options:[{id:'opt_1',text:'가',votes:0},{id:'opt_2',text:'나',votes:0}]};
    let pollCreated=false;
    await page.route('**/api/vote/**',async route=>{
      const action=new URL(route.request().url()).pathname.split('/').at(-1);
      if(action==='create')pollCreated=true;
      await route.fulfill({status:action==='poll'&&!pollCreated?404:200,contentType:'application/json',
        body:JSON.stringify(action==='poll'&&!pollCreated?{error:'no poll'}:samplePoll)});
    });
    await page.goto(origin+'/vote.html');
    await page.getByLabel('투표 제목').fill('합성 투표');
    await page.getByLabel('선택지 (한 줄에 하나, 2~20개)').fill('가\n나');
    await page.getByRole('button',{name:'새 투표 열기'}).click();
    await page.getByText('참여 코드: 123456 · 투표 중',{exact:true}).waitFor();
    assert.equal(await page.locator('canvas').count(),1,'Vote join QR must render');
    const guest=await context.newPage();let submittedVote=null;
    await guest.route('**/api/essay/session',route=>route.fulfill({status:401,contentType:'application/json',body:'{"error":"login"}'}));
    await guest.route('**/api/vote/**',async route=>{
      const data=route.request().postDataJSON();
      if(route.request().url().endsWith('/submit'))submittedVote=data;
      await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({poll:{...samplePoll,options:samplePoll.options.map(o=>({...o,votes:null}))}})});
    });
    await guest.goto(origin+'/vote.html?class_id=mock-class');
    await guest.getByLabel('6자리 참여 코드').fill('123456');
    await guest.getByRole('button',{name:'참여 코드 확인'}).click();
    await guest.getByRole('radio',{name:'가',exact:true}).check();
    await guest.getByRole('button',{name:'선택한 내용 투표하기'}).click();
    await guest.getByText('투표를 제출했습니다.',{exact:true}).waitFor();
    assert.deepEqual(submittedVote.selected_option_ids,['opt_1']);
    assert.equal(submittedVote.join_code,'123456');
    await guest.close();report.cloudPages={gameRoomQr:true,voteCreateQr:true,anonymousVotePayload:true,mockedBackend:true};
    report.passed = true;
    console.log(JSON.stringify(report));
  } catch (error) {
    report.error = error.message;
    console.error(error.message);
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
