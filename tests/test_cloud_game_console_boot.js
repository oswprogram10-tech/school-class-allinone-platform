'use strict';
// Local synthetic verification of how the game console starts: the calls it makes while opening are sent together
// (at most four at a time) and the screen is drawn in the same order with the same content as before.
// No Firebase, real users, or deployment: every /api/ request is answered by a fake.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('playwright');
const browserOptions=require('./browser_launch_options');
const root=path.resolve(__dirname,'..');
const assets={
 '/cloud-games.html':'cloud/site/cloud-games.html','/cloud-games.js':'cloud/site/cloud-games.js','/cloud-games-ui.js':'cloud/site/cloud-games-ui.js','/cloud-games.css':'cloud/site/cloud-games.css','/games-collage.js':'cloud/site/games-collage.js',
 '/학생용_프로그램/essay.css':'학생용_프로그램/essay.css','/학생용_프로그램/essay-toolkit.js':'학생용_프로그램/essay-toolkit.js','/학생용_프로그램/app-dialog.js':'학생용_프로그램/app-dialog.js','/학생용_프로그램/app-dialog.css':'학생용_프로그램/app-dialog.css','/교사용_프로그램/qrcode.min.js':'교사용_프로그램/qrcode.min.js'
};
const origin='https://console-boot.invalid';
const DELAY=Number(process.env.BOOT_TEST_DELAY_MS||300);
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const results=[];
const failures=[];
async function step(label,fn){try{await fn();results.push(label);console.log('PASS '+label);}catch(error){failures.push(label);console.log('FAIL '+label+'\n     '+String(error.message).split('\n').join('\n     '));}}

const builtins=[
 {id:'fraction_blitz',title:'분수 번개',runtime_type:'static',is_builtin:true,studentPath:'/api/games/fraction_blitz/content/index.html'},
 {id:'question-quiz',title:'공통 문항 퀴즈',runtime_type:'content-game',is_builtin:true,content_mode:true}
];
const installed=[{id:'word-match-copy',title:'낱말 짝 맞추기',source_module_id:'word-match',runtime_type:'static',module_status:'installed',version:'1.0'}];
const catalog=[{id:'puzzle',name:'정리 퍼즐',runtime_type:'static',can_install:true,version:'1.0',category:'사고력',description:'순서를 생각하며 퍼즐을 정리해요.'}];
const share={id:'s1',title:'과학 실험 이야기',category:'탐구',description:'실험 순서를 함께 생각해요.',tags:['과학'],subject:'과학',grade_band:'3학년',runtime_type:'static',version:'1.0',source_type:'approved_catalog',signature_status:'verified',file_count:2,package_bytes:1024,is_owner:false};
const myShare={...share,id:'m1',title:'내가 공유한 퍼즐',is_owner:true,status:'active'};
const staticSub={id:'sub1',title:'정적 제출 게임',status:'pending_review',version:'1.0',package_hash:'hash1',package_bytes:2048,created_at:'2026-01-02T03:04:05Z',runtime_type:'static',visibility:'private'};
const serverSub={id:'sub2',title:'서버 제출 게임',status:'pending_review',version:'2.0',package_hash:'hash2',package_bytes:4096,created_at:'2026-01-03T03:04:05Z',runtime_type:'server',visibility:'private'};
const reviewSub={id:'rev1',title:'검수 대기 게임',status:'pending_review',version:'3.0',package_hash:'hash3',file_count:4,is_owner:false,runtime_type:'static'};
const shareReport={id:'rep1',share_title:'신고된 공유 게임',status:'open',reason:'합성 신고 사유',created_at:'2026-01-04T03:04:05Z'};
const gameReport={scope_note:'합성 리포트 범위 안내',games:[{game_id:'fraction_blitz',title:'분수 번개 리포트',subject:'수학',record_kind:'participation'}]};

// One fake server per scenario. delays: path -> ms (otherwise the scenario's default); failures: path -> status.
function makeScenario(options={}){
 const state={
  reviewer:Boolean(options.reviewer),teacher:options.teacher!==false,delay:options.delay??DELAY,delays:options.delays||{},failures:options.failures||{},
  log:[],t0:null,
  async handle(route){
   const request=route.request(),url=new URL(request.url()),p=url.pathname,key=p+url.search,method=request.method();
   const entry={path:p,key,method,start:Date.now()};if(method==='GET')state.log.push(entry);
   if(method==='GET'){await sleep(state.delays[p]??state.delay);}
   let value={},code=200;
   if(p==='/api/essay/session')value=state.teacher?{role:'teacher',id:'synthetic-teacher'}:{};
   else if(p==='/api/essay/classes')value=[{id:'c1',name:'3학년 2반'},{id:'c2',name:'4학년 1반'}];
   else if(p==='/api/games/status')value={games:[...builtins,...installed].map(game=>({...game,running:false,room_code:null,participant_count:0}))};
   else if(p==='/api/games/usage')value={storage_bytes:1024,storage_limit_bytes:10485760,daily_download_bytes:2048,daily_download_limit_bytes:104857600};
   else if(p==='/api/games/catalog')value={catalog};
   else if(p==='/api/games/shares')value={shares:[share]};
   else if(p==='/api/games/shares/mine')value={shares:[myShare]};
   else if(p==='/api/games/report')value=gameReport;
   else if(p==='/api/games/submissions')value={submissions:[staticSub],reviewer:state.reviewer};
   else if(p==='/api/games/server-submissions')value={submissions:[serverSub],reviewer:state.reviewer};
   else if(p==='/api/games/submissions/review')value={submissions:[reviewSub]};
   else if(p==='/api/games/server-submissions/review')value={submissions:[]};
   else if(p==='/api/games/reports')value={reports:[shareReport]};
   if(state.failures[p]){code=state.failures[p];value={error:'합성 실패 '+p};}
   entry.end=Date.now();
   await route.fulfill({status:code,contentType:'application/json',body:JSON.stringify(value)});
  }
 };
 return state;
}
async function assetRoute(route){
 const pathname=decodeURIComponent(new URL(route.request().url()).pathname),asset=assets[pathname];
 if(!asset){await route.fulfill({status:404,body:'not found'});return;}
 const type=asset.endsWith('.css')?'text/css':asset.endsWith('.js')?'text/javascript':'text/html';
 await route.fulfill({contentType:type+'; charset=utf-8',body:fs.readFileSync(path.join(root,asset))});
}
async function open(browser,state,query='?class_id=c1'){
 const context=await browser.newContext({viewport:{width:1440,height:1000}});
 const consoleErrors=[],pageErrors=[];
 await context.route('**/*',assetRoute);await context.route('**/api/**',route=>state.handle(route));
 await context.addInitScript(()=>{window.__unhandled=0;window.addEventListener('unhandledrejection',()=>{window.__unhandled++;});});
 const page=await context.newPage();
 page.on('pageerror',error=>pageErrors.push(error.message));
 page.on('console',message=>{if(message.type()==='error')consoleErrors.push(message.text());});
 await page.goto(origin+'/cloud-games.html'+query,{waitUntil:'commit'});
 return {context,page,consoleErrors,pageErrors};
}
// The last thing the start draws: the submission lists (and, for a reviewer, the review lists).
async function waitDrawn(page,reviewer){
 await page.waitForFunction(isReviewer=>{
  const has=id=>Boolean(document.querySelector('#'+id+' .card'));
  return has('my-submissions')&&(!isReviewer||(has('review-submissions')&&has('share-report-review')));
 },reviewer,{timeout:30000});
 return Date.now();
}
async function snapshot(page){
 return page.evaluate(()=>{
  const count=sel=>document.querySelectorAll(sel).length,text=sel=>(document.querySelector(sel)?.textContent||'').replace(/\s+/g,' ').trim();
  return {
   gameCards:count('#games .console-game'),activeRooms:text('#active-room-count'),usage:text('#game-usage'),report:text('#game-report'),
   sharedCards:count('#shared-games .card'),myShares:count('#my-shares .card'),mySubmissions:count('#my-submissions .card'),
   reviewCards:count('#review-submissions .card'),shareReports:count('#share-report-review .card'),notice:text('#notice'),
   classOptions:count('#game-class-select option'),catalogCards:count('#catalog .card')
  };
 });
}
const first=(state,p)=>state.log.find(e=>e.path===p);
const getsOf=(state,key)=>state.log.filter(e=>e.key===key);
function maxConcurrent(state){
 const events=[];for(const e of state.log){events.push([e.start,1]);events.push([e.end,-1]);}
 // At the same instant an ending call frees its slot before a starting one takes it.
 events.sort((a,b)=>a[0]-b[0]||a[1]-b[1]);let now=0,max=0;for(const [,d] of events){now+=d;if(now>max)max=now;}return max;
}
function describe(state){const t=state.log[0].start;return state.log.map(e=>`${String(e.start-t).padStart(5)}-${String(e.end-t).padStart(5)} ${e.key}`).join('\n');}
const measured={};

// Runs fn(page, helpers) on a fresh page; the context is always closed.
async function withPage(browser,state,query,fn){
 const opened=await open(browser,state,query);
 try{await fn(opened);}finally{await opened.context.close();}
}
const draws=builtins.length+installed.length;

(async()=>{
 const browser=await chromium.launch(browserOptions);
 try{
  // ---- 4. same result (must pass before and after the change) ----
  await step('4a ordinary teacher: same cards, usage, report, shares, my shares and submissions are drawn',async()=>{
   const state=makeScenario({delay:20});
   await withPage(browser,state,'?class_id=c1',async({page,pageErrors})=>{
    await waitDrawn(page,false);const snap=await snapshot(page);
    assert.equal(snap.classOptions,3);assert.equal(snap.catalogCards,1);
    assert.equal(snap.gameCards,draws);assert.equal(snap.activeRooms,'0개');
    assert.match(snap.usage,/오늘\(UTC\) 다운로드:/);assert.match(snap.usage,/게임 저장:/);
    assert.match(snap.report,/합성 리포트 범위 안내/);assert.match(snap.report,/분수 번개 리포트/);
    assert.equal(snap.sharedCards,1);assert.equal(snap.myShares,1);assert.equal(snap.mySubmissions,2);assert.equal(snap.reviewCards,0);assert.equal(snap.shareReports,0);
    assert.equal(snap.notice,'');assert.deepEqual(pageErrors,[]);
   });
  });
  await step('4b reviewer: review list and share reports are drawn too',async()=>{
   const state=makeScenario({delay:20,reviewer:true});
   await withPage(browser,state,'?class_id=c1',async({page,pageErrors})=>{
    await waitDrawn(page,true);const snap=await snapshot(page);
    assert.equal(snap.mySubmissions,2);assert.equal(snap.reviewCards,1);assert.equal(snap.shareReports,1);assert.equal(snap.sharedCards,1);assert.equal(snap.myShares,1);assert.equal(snap.notice,'');
    assert.equal(await page.locator('#submission-review-section').evaluate(el=>el.hidden),false);assert.equal(await page.locator('#share-report-review-section').evaluate(el=>el.hidden),false);
    assert.deepEqual(pageErrors,[]);
   });
  });

  // ---- 1. calls go out together ----
  await step('1 catalog, shares and shares/mine start before classes ends; status and report jump the queue after classes',async()=>{
   const state=makeScenario({reviewer:false});
   await withPage(browser,state,'?class_id=c1',async({page})=>{
    await waitDrawn(page,false);
    console.log('--- ordinary teacher, every GET delayed '+DELAY+' ms (ms from first GET) ---\n'+describe(state));
    const session=first(state,'/api/essay/session'),classes=first(state,'/api/essay/classes'),catalogCall=first(state,'/api/games/catalog'),shares=first(state,'/api/games/shares'),mine=first(state,'/api/games/shares/mine');
    const status=first(state,'/api/games/status'),report=first(state,'/api/games/report'),usage=first(state,'/api/games/usage'),subs=first(state,'/api/games/submissions'),serverSubs=first(state,'/api/games/server-submissions');
    assert.ok(session.end<=classes.start,'the teacher check goes alone first');
    for(const [name,entry] of [['catalog',catalogCall],['shares',shares],['shares/mine',mine]])assert.ok(entry.start<classes.end,name+' must already be sent before classes answers (started '+(entry.start-classes.start)+' ms after classes started, classes took '+(classes.end-classes.start)+' ms)');
    for(const [name,entry] of [['status',status],['report',report]]){
     assert.ok(entry.start>=classes.end-5,name+' needs the class id from classes');
     for(const [queuedName,queued] of [['usage',usage],['submissions',subs],['server-submissions',serverSubs]])assert.ok(entry.start<=queued.start+DELAY/3,name+' goes before the call that was still waiting ('+queuedName+'): '+(entry.start-queued.start)+' ms later');   // a call that waited a turn would start a whole round trip later
    }
   });
  });

  // ---- 2 and 3. at most four at a time; round trips ----
  for(const reviewer of [false,true]){
   const who=reviewer?'reviewer':'ordinary teacher',state=makeScenario({reviewer});let concurrency,elapsed,steps,max;
   try{
    await withPage(browser,state,'?class_id=c1',async({page})=>{
     const drawn=await waitDrawn(page,reviewer);elapsed=drawn-first(state,'/api/essay/session').start;steps=elapsed/DELAY;max=maxConcurrent(state);
     concurrency=maxConcurrent({log:state.log.filter(e=>e.path!=='/api/essay/session')});
     measured[who]={gets:state.log.length,maxInFlight:max,maxInFlightWithoutSession:concurrency,elapsedMs:elapsed,roundTrips:Number(steps.toFixed(2))};
     console.log(`--- ${who}: ${state.log.length} GETs, max in flight ${max}, ${elapsed} ms = ${steps.toFixed(2)} x delay (${DELAY} ms) ---\n`+describe(state));
    });
   }catch(error){failures.push('measure '+who);console.log('FAIL measuring '+who+': '+error.message);continue;}
   await step('2 '+who+': never more than four GETs in flight (saw '+max+')',async()=>{assert.ok(max<=4,'at most four GETs in flight, saw '+max);});
   // A reviewer needs five full waits (teacher check, four at a time for ten calls in three waves, then the three review calls together),
  // so its limit is five round trips plus half a round trip for the small cost every wave adds. The old code needs about eleven.
  // session + three groups of four (ten calls) + the reviewer's extra group is five round trips; the rest is slack for a slow machine
  const limit=reviewer?6:5;
  await step('3 '+who+': start to last draw within '+limit+' round trips ('+steps.toFixed(2)+')',async()=>{assert.ok(elapsed<=DELAY*limit,who+': start to last draw took '+elapsed+' ms = '+steps.toFixed(2)+' round trips, limit '+limit);});
  }

  // ---- 5. one failing call: that area shows the usual message, the rest is drawn, nothing is unhandled ----
  for(const [failing,expectation] of [
   ['/api/games/shares',snap=>{assert.match(snap.notice,/합성 실패 \/api\/games\/shares/);assert.equal(snap.sharedCards,0);assert.equal(snap.myShares,1);assert.equal(snap.gameCards,draws);assert.match(snap.report,/합성 리포트 범위 안내/);}],
   ['/api/games/usage',snap=>{assert.match(snap.usage,/내 게임 저장·다운로드 한도/);assert.match(snap.usage,/합성 실패 \/api\/games\/usage/);assert.equal(snap.sharedCards,1);assert.match(snap.report,/합성 리포트 범위 안내/);assert.equal(snap.gameCards,draws);}],
   ['/api/games/report',snap=>{assert.match(snap.report,/게임별 리포트를 불러오지 못했습니다: 합성 실패 \/api\/games\/report/);assert.match(snap.usage,/게임 저장:/);assert.equal(snap.sharedCards,1);assert.equal(snap.gameCards,draws);}]
  ]){
   await step('5 '+failing+' fails: the usual message, other areas drawn, no unhandled rejection or pageerror',async()=>{
    const state=makeScenario({delay:50,failures:{[failing]:500}});
    await withPage(browser,state,'?class_id=c1',async({page,consoleErrors,pageErrors})=>{
     await waitDrawn(page,false);await page.waitForTimeout(300);
     const snap=await snapshot(page);expectation(snap);assert.equal(snap.mySubmissions,2);
     assert.equal(await page.evaluate(()=>window.__unhandled),0,'unhandled rejections');assert.deepEqual(pageErrors,[],'pageerror');
     assert.deepEqual(consoleErrors.filter(text=>/^Unhandled/.test(text)),[],'console Unhandled');
    });
   });
  }

  // ---- 6. an answer sent at the start is never reused later ----
  await step('6 switching class and back sends real status and report requests each time',async()=>{
   const state=makeScenario({delay:40});
   await withPage(browser,state,'?class_id=c1',async({page})=>{
    await waitDrawn(page,false);await page.waitForTimeout(200);
    const count=key=>getsOf(state,key).length;
    assert.equal(count('/api/games/status?class_id=c1'),1,'start asks status once');assert.equal(count('/api/games/report?class_id=c1'),1,'start asks report once');
    await page.locator('#game-class-select').selectOption('c2');
    await page.waitForFunction(()=>/합성 리포트 범위 안내/.test(document.getElementById('game-report').textContent));
    assert.equal(count('/api/games/status?class_id=c2'),1,'status for the new class is really requested');assert.equal(count('/api/games/report?class_id=c2'),1,'report for the new class is really requested');
    await page.locator('#game-class-select').selectOption('c1');await page.waitForTimeout(300);
    assert.equal(count('/api/games/status?class_id=c1'),2,'back to the first class asks the server again');assert.equal(count('/api/games/report?class_id=c1'),2,'report asks again too');
   });
  });

  // ---- 8. a refresh the teacher causes while the page is still opening ----
  await step('8 changing class while the page opens throws the early answers away and asks again',async()=>{
   const state=makeScenario({delay:100,delays:{'/api/games/status':1200}});
   await withPage(browser,state,'?class_id=c1',async({page,pageErrors})=>{
    // the class list is in, the opening sequence is waiting for the (slow) status answer
    await page.waitForFunction(()=>document.querySelectorAll('#game-class-select option').length===3);
    const count=p=>state.log.filter(entry=>entry.path===p).length;
    assert.equal(count('/api/games/shares'),1,'shares was asked for early');
    await page.locator('#game-class-select').selectOption('c2');
    await waitDrawn(page,false);await page.waitForTimeout(400);
    // what was fetched before the teacher's action is not drawn over the newer state: the lists are asked for again
    for(const p of ['/api/games/shares','/api/games/shares/mine','/api/games/submissions','/api/games/server-submissions'])assert.equal(count(p),2,p+' is asked again after the class change');
    assert.equal(getsOf(state,'/api/games/status?class_id=c2').length,1,'status of the chosen class');
    const snap=await snapshot(page);assert.equal(snap.sharedCards,1);assert.equal(snap.mySubmissions,2);assert.match(snap.report,/합성 리포트 범위 안내/);
    assert.equal(await page.locator('#game-class-select').inputValue(),'c2');assert.deepEqual(pageErrors,[]);assert.equal(await page.evaluate(()=>window.__unhandled),0,'unhandled rejections');
   });
  });

  // ---- 7. a slow classes answer ----
  {
   const state=makeScenario({delay:150,delays:{'/api/essay/classes':1000}});let drawn;
   await step('7a slow classes: the screen is drawn correctly once classes has arrived',async()=>{
    await withPage(browser,state,'?class_id=c1',async({page,pageErrors})=>{
     drawn=await waitDrawn(page,false);const classes=first(state,'/api/essay/classes'),snap=await snapshot(page);
     assert.equal(snap.classOptions,3);assert.equal(snap.gameCards,draws);assert.equal(snap.sharedCards,1);assert.equal(snap.mySubmissions,2);assert.match(snap.report,/합성 리포트 범위 안내/);assert.deepEqual(pageErrors,[]);
     assert.ok(drawn>=classes.end,'nothing that needs the class list is drawn before it arrives');
    });
   });
   await step('7b slow classes: the other early calls are already answered before it',async()=>{
    const classes=first(state,'/api/essay/classes');
    for(const p of ['/api/games/catalog','/api/games/shares','/api/games/shares/mine','/api/games/usage','/api/games/submissions','/api/games/server-submissions']){
     const entry=first(state,p);assert.ok(entry&&entry.end<classes.end,p+' should already be answered while classes is still slow');
    }
   });
  }
  console.log('measured '+JSON.stringify(measured));
 }finally{await browser.close();}
 console.log('Completed '+results.length+' passing, '+failures.length+' failing');
 if(failures.length)process.exitCode=1;
})().catch(error=>{console.error(error);process.exitCode=1;});
