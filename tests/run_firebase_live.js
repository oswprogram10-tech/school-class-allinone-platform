'use strict';
// Explicit read-only verification of this authorized deployment. No login or data writes.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const origin='https://schoolclassscorecheck.web.app';
const output=path.join(__dirname,'device-results');
const report={origin,readOnly:true,physicalDevicesTested:0,schoolWifiTested:false,passed:false,games:[]};
(async()=>{
 let browser;
 try{
  browser=await chromium.launch(require('./browser_launch_options'));
  const context=await browser.newContext({viewport:{width:1280,height:800},locale:'ko-KR'});
  const status=await context.request.get(origin+'/ready');
  assert.equal(status.status(),200);const ready=await status.json();
  assert.equal(ready.service_state,'active');assert.equal(ready.onboarding_required,true);
  assert.equal(ready.release_scope,'limited_online_pilot');assert.equal(ready.legacy_feature_parity,false);
  assert.equal((await context.request.get(origin+'/api/essay/classes')).status(),401);
  assert.equal((await context.request.get(origin+'/health')).status(),200);
  assert.equal((await context.request.get(origin+'/cloud/deployment-state.json')).status(),404);
  const page=await context.newPage();const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  // Since LAND (2026-11-24) the root is the public landing page; it links to each role's own login page.
  await page.goto(origin);await page.locator('#hero-title').waitFor();
  assert(await page.locator('a[href="/교사용_프로그램/essay.html"]').count()>=1);
  assert(await page.locator('a[href="/교사용_프로그램/essay.html#signup"]').count()>=1);
  assert.equal(await page.getByRole('link',{name:/온라인 게임 관제실|익명 투표/}).count(),0);
  fs.mkdirSync(output,{recursive:true});
  await page.screenshot({path:path.join(output,'firebase-live-desktop.png')});
  await page.setViewportSize({width:390,height:844});
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  await page.screenshot({path:path.join(output,'firebase-live-phone.png')});
  await page.setViewportSize({width:1280,height:800});
  await page.goto(origin+'/교사용_프로그램/essay.html');
  await page.getByRole('heading',{name:'교사 로그인',exact:true}).waitFor();
  await page.locator('#login-form button:not([disabled])').waitFor();
  assert.equal(await page.getByRole('link',{name:'학생 입장'}).count(),0);
  assert.equal(await page.locator('#login-form input[name=login]').getAttribute('type'),'email');
  // Teacher signup is school-approval only: the school-code form replaces the old open invite field.
  await page.locator('#school-code-preview-form input[name=invite_code]').waitFor({state:'attached'});
  assert.equal(await page.locator('input[name=signup_invite]').count(),0);
  // GAME-T5: the built-in game copies are gone from Hosting; they run as platform products through the API.
  for(const id of ['drawer-sort','shape-clippers','edu-road','colorful-lab']){
   assert.equal((await context.request.get(origin+'/play/'+id+'/index.html')).status(),404);
   report.games.push({id,copyStatus:404});
  }
  for(const copy of ['/games/fraction_blitz/index.html','/games/word_match/index.html','/game_sdk.js']){
   assert.equal((await context.request.get(origin+copy)).status(),404);
  }
  await page.goto(origin+'/cloud-games.html');
  await page.getByRole('heading',{name:'통합 게임 관제실',exact:true}).waitFor();
  await page.getByText('온라인 게임 관제실은 교사 전용입니다. 교사 계정으로 로그인한 뒤 다시 열어 주세요.',{exact:true}).waitFor();
  assert.equal(await page.locator('#dashboard').isVisible(),false);
  await page.goto(origin+'/vote.html');
  await page.getByText('교사가 안내한 QR로 참여',{exact:true}).waitFor();
  assert.equal(await page.locator('input').count(),0);
  assert.deepEqual(errors,[]);report.ready=ready;report.passed=true;
  console.log(JSON.stringify(report));
 }catch(e){report.error=e.message;console.error(e.message);process.exitCode=1;}
 finally{if(browser)await browser.close();fs.mkdirSync(output,{recursive:true});fs.writeFileSync(path.join(output,'firebase-live-browser.json'),JSON.stringify(report,null,2));}
})();
