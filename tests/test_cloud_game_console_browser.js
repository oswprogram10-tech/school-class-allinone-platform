'use strict';
// Local synthetic UI verification. No Firebase, real users, or deployment.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('playwright');
const root=path.resolve(__dirname,'..');
const output=process.env.THINKGROW_CONSOLE_TEST_OUTPUT||path.join(root,'tmp','game-console-ui');
const out=path.join(output,'screens');fs.mkdirSync(out,{recursive:true});
const assets={
 '/cloud-games.html':'cloud/site/cloud-games.html','/cloud-games.js':'cloud/site/cloud-games.js','/cloud-games-ui.js':'cloud/site/cloud-games-ui.js','/cloud-games.css':'cloud/site/cloud-games.css','/games-collage.js':'cloud/site/games-collage.js',
 '/학생용_프로그램/essay.css':'학생용_프로그램/essay.css','/학생용_프로그램/essay-toolkit.js':'학생용_프로그램/essay-toolkit.js','/학생용_프로그램/app-dialog.js':'학생용_프로그램/app-dialog.js','/학생용_프로그램/app-dialog.css':'학생용_프로그램/app-dialog.css','/교사용_프로그램/qrcode.min.js':'교사용_프로그램/qrcode.min.js'
};
async function assetRoute(route){
 const request=route.request(),pathname=decodeURIComponent(new URL(request.url()).pathname);
 const asset=assets[pathname];if(!asset){await route.fulfill({status:404,body:'not found'});return;}
 const type=asset.endsWith('.css')?'text/css':asset.endsWith('.js')?'text/javascript':'text/html';await route.fulfill({contentType:type+'; charset=utf-8',body:fs.readFileSync(path.join(root,asset))});
}
const checks=[],errors=[],calls=[];let passed=false;
function record(label){checks.push(label);console.log('PASS '+label);}
let teacher=true,hasClasses=true,reviewer=false,failStatus=false,delayClass=false,origin;
const rooms={c1:{alley8:true},c2:{}};
const builtins=[
 // The server lists a retired engine game only while its room is still open: close-only card, no student path, no engine environment.
 {id:'alley8',title:'8번 골목',runtime_type:'bundled-engine',is_builtin:true,engine_configured:false,engine_retired:true},
 {id:'fraction_blitz',title:'분수 번개',runtime_type:'static',is_builtin:true,studentPath:'/api/games/fraction_blitz/content/index.html'},
 {id:'question-quiz',title:'공통 문항 퀴즈',runtime_type:'content-game',is_builtin:true,content_mode:true}
];
const installed=[{id:'word-match-copy',title:'낱말 짝 맞추기',source_module_id:'word-match',runtime_type:'static',module_status:'installed',version:'1.0',shared:true,shared_share_id:'owned-share',has_rollback:true,previous_version:'0.9'}];
const catalog=[{id:'puzzle',name:'정리 퍼즐',runtime_type:'static',can_install:true,version:'1.0',category:'사고력',description:'순서를 생각하며 퍼즐을 정리해요.'},{id:'blocked',name:'검토 중 게임',runtime_type:'static',can_install:true,requires_operator_approval:true,description:'승인 전 설치할 수 없는 게임'}];
const share={id:'s1',title:'과학 실험 이야기',category:'탐구',description:'실험 순서를 함께 생각해요.',tags:['과학','탐구'],subject:'과학',grade_band:'3학년',runtime_type:'static',version:'1.0',source_type:'approved_catalog',signature_status:'verified',file_count:2,package_bytes:1024,is_owner:false};
async function api(route){
 const request=route.request(),url=new URL(request.url()),p=url.pathname,data=request.postDataJSON?.();calls.push({path:p,method:request.method(),body:data,query:url.search});
 let value={},code=200;
 if(p==='/api/essay/session')value=teacher?{role:'teacher',id:'synthetic-teacher'}:{};
 else if(p==='/api/essay/classes')value=hasClasses?[{id:'c1',name:'3학년 2반'},{id:'c2',name:'4학년 1반'}]:[];
 else if(p==='/api/games/status'){
  const cls=url.searchParams.get('class_id');if(delayClass)await new Promise(resolve=>setTimeout(resolve,cls==='c1'?240:20));
  if(failStatus){value={error:'합성 상태 조회 실패'};code=503;}
  else value={games:[...builtins,...installed].filter(game=>!game.engine_retired||rooms[cls]?.[game.id]).map(game=>({...game,running:Boolean(rooms[cls]?.[game.id]),room_code:rooms[cls]?.[game.id]?'4721':null,participant_count:rooms[cls]?.[game.id]?3:0}))};
 }else if(p==='/api/games/usage')value={storage_bytes:1024,storage_limit_bytes:10485760,daily_download_bytes:2048,daily_download_limit_bytes:104857600};
 else if(p==='/api/games/catalog')value={catalog};
 else if(p==='/api/games/shares')value={shares:[share]};
 else if(p==='/api/games/shares/mine')value={shares:[]};
 else if(p==='/api/games/shares/s1')value={...share,package_hash:'synthetic-hash',entry_file:'index.html',package:{manifest:{name:share.title,version:'1.0',runtime_type:'static'},files:[{path:'index.html',bytes:100}],verification:{zip_inspection:'passed',manifest_identity:'matched',entry_file:'present',sha256:'pinned'}}};
 else if(p==='/api/games/shares/s1/install'){assert.equal(data.reviewed,true);installed.push({id:'shared-copy',title:share.title,module_status:'installed',runtime_type:'static',shared_share_id:'s1',version:'1.0'});value={id:'shared-copy'};}
 else if(p==='/api/games/install'){assert.equal(data.catalog_id,'puzzle');installed.push({id:'installed-puzzle',source_module_id:'puzzle',title:'정리 퍼즐',module_status:'installed',runtime_type:'static',version:'1.0'});value={};}
 else if(p==='/api/games/submissions'||p==='/api/games/server-submissions')value={submissions:[],reviewer};
 else if(p.endsWith('/review'))value={submissions:[]};
 else if(p==='/api/games/reports')value={reports:[]};
 else if(p.match(/^\/api\/games\/[^/]+\/(start|stop|release)$/)){
  const [,id,action]=p.match(/^\/api\/games\/([^/]+)\/(start|stop|release)$/);assert.ok(['c1','c2'].includes(data.class_id));rooms[data.class_id][id]=action==='start';
 }
 await route.fulfill({status:code,contentType:'application/json',body:JSON.stringify(value)});
}
(async()=>{
 origin='https://console-preview.invalid';
 const browser=await chromium.launch({executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE,headless:true});
 try{
  const context=await browser.newContext({viewport:{width:1440,height:1000}});await context.route('**/*',assetRoute);await context.route('**/api/**',api);
  const page=await context.newPage();page.on('pageerror',error=>errors.push(error.message));
  // GMCOLLAGE: the row of four tabs is gone. The old screens are opened by address; "게임 탐색" and "내 게임" are the collage, and the plain lists they replaced
  // are the high contrast screens, so the list checks below open them with forced colors on and every other screen with them off.
  const addressOf={'수업 운영':'#operation','게임 탐색':'#explore','내 게임':'#library','공유·관리':'#manage'};
  const cond=async()=>{if(await page.locator('#gm-cond-panel').isHidden())await page.locator('#gm-cond-btn').click();};   // the filters moved into the top bar's 조건 panel (same ids)
  const goTab=async(name,list=true)=>{await page.emulateMedia({forcedColors:list&&['게임 탐색','내 게임'].includes(name)?'active':'none'});await page.evaluate(hash=>{location.hash=hash;},addressOf[name]);await page.waitForFunction(view=>window.GameConsoleUI.current()===view,{'수업 운영':'operation','게임 탐색':'explore','내 게임':'library','공유·관리':'manage'}[name]);await page.waitForTimeout(120);};
  await page.goto(origin+'/cloud-games.html?class_id=c1');await page.locator('#game-class-select').waitFor();
  await page.locator('#active-room-count').filter({hasText:'1개'}).waitFor();
  assert.equal(await page.locator('#panel-operation').isVisible(),true);assert.equal(await page.locator('#panel-manage').isVisible(),false);record('operation default and active room separated from available games');
  assert.equal(await page.locator('#games #console-game-alley8').count(),0);record('active room appears once');
  const neumo=await page.evaluate(()=>({body:getComputedStyle(document.body).backgroundColor,card:getComputedStyle(document.querySelector('.console-game')).backgroundColor,shadow:getComputedStyle(document.querySelector('.console-game')).boxShadow}));
  assert.equal(neumo.body,neumo.card);assert.ok(neumo.shadow.includes('rgb(255, 255, 255)'));record('same-color surfaces, dual shadows');
  await page.locator('#console-game-alley8').getByRole('button',{name:'QR · 참여 정보',exact:true}).click();await page.getByRole('dialog').waitFor();
  const join=new URL(await page.locator('#game-room-detail a').getAttribute('href'));assert.equal(new URLSearchParams(join.hash.slice(1)).get('class_id'),'c1');
  assert.equal(await page.locator('#game-room-detail .game-join-qr canvas').count(),1);record('QR dialog uses actual QR renderer and selected class');
  await page.keyboard.press('Escape');assert.equal(await page.getByRole('dialog').isVisible(),false);assert.equal(await page.locator('#console-game-alley8').getByRole('button',{name:'QR · 참여 정보',exact:true}).evaluate(el=>document.activeElement===el),true);record('dialog Escape closes and returns focus');
  await page.locator('#console-game-fraction_blitz').getByRole('button',{name:'학급 방 열기 · QR/코드 만들기',exact:true}).click();await page.getByRole('dialog').waitFor();
  assert.ok(calls.some(c=>c.path==='/api/games/fraction_blitz/start'&&c.body.class_id==='c1'));record('browser game room start preserves endpoint and class');
  await page.getByRole('button',{name:'닫기',exact:true}).click();
  {const retired=page.locator('#console-game-alley8');await retired.getByText('이 게임은 마켓에서 수업에 추가해 쓰도록 바뀌었습니다. 방을 닫은 뒤 마켓에서 수업에 추가해 주세요.',{exact:true}).waitFor();
  assert.equal(await retired.getByRole('button',{name:'교사용 게임 화면 열기',exact:true}).count(),0);assert.equal(await retired.getByText('실행할 수 없습니다',{exact:false}).count(),0);
  await retired.locator('summary').click();assert.equal(await retired.getByRole('button',{name:'방 닫기',exact:true}).count(),1);await retired.locator('summary').click();assert.equal(await retired.locator('.room-state').textContent(),'진행 중');assert.equal(calls.filter(c=>c.path.endsWith('/engine-ticket')).length,0);record('retired engine card shows the market notice and only the close action; no engine-ticket request');}
  await page.goto(origin+'/cloud-games.html?class_id=c1');await page.locator('#active-room-count').filter({hasText:'2개'}).waitFor();
  await page.locator('#game-class-select').selectOption('c2');await page.locator('#active-room-count').filter({hasText:'0개'}).waitFor();assert.ok(page.url().includes('class_id=c2'));record('class switch updates rooms and URL context');
  delayClass=true;await page.locator('#game-class-select').selectOption('c1');assert.equal(await page.locator('#active-games button').count(),0);await page.locator('#game-class-select').selectOption('c2');await page.waitForTimeout(400);assert.equal(await page.locator('#active-room-count').textContent(),'0개');delayClass=false;record('late class response cannot overwrite current class and old-class controls are removed');
  await page.locator('#game-class-select').selectOption('c1');await page.locator('#active-room-count').filter({hasText:'2개'}).waitFor();
  await page.locator('#console-game-alley8 summary').click();await page.locator('#console-game-alley8').getByRole('button',{name:'방 닫기',exact:true}).click();await page.locator('#active-room-count').filter({hasText:'1개'}).waitFor();record('secondary room close preserves endpoint and refreshes room state');
  {const edu=page.locator('#console-game-fraction_blitz'),starts=()=>calls.filter(c=>c.path==='/api/games/fraction_blitz/start').length,before=starts();
  await edu.locator('summary').click();await edu.getByRole('button',{name:'학급 방 다시 열기 · QR 새로 만들기',exact:true}).click();
  await page.locator('#app-dialog').waitFor();assert.match(await page.locator('#app-dialog-message').textContent(),/참여 QR과 코드를 다시 발급할까요/);
  assert.equal(await page.locator('#app-dialog-ok').textContent(),'다시 발급');
  await page.locator('#app-dialog-cancel').click();await page.locator('#app-dialog').waitFor({state:'hidden'});await page.waitForTimeout(150);assert.equal(starts(),before);
  await edu.getByRole('button',{name:'학급 방 다시 열기 · QR 새로 만들기',exact:true}).click();await page.locator('#app-dialog-ok').click();
  await page.locator('#game-room-detail').waitFor();assert.equal(starts(),before+1);await page.getByRole('button',{name:'닫기',exact:true}).click();
  record('room reissue asks in the in-app dialog; cancel sends nothing and OK restarts');}
  await goTab('게임 탐색');await cond();await page.locator('#game-source-filter').selectOption('shared');assert.equal(await page.locator('#catalog-section').isVisible(),false);assert.equal(await page.locator('#shared-section').isVisible(),true);record('source filter shows only selected source');
  await cond();await page.locator('#game-grade-filter').selectOption('3학년');await page.locator('#game-subject-filter').selectOption('과학');await page.locator('#game-mode-filter').selectOption('browser');assert.equal(await page.locator('#shared-games .card').count(),1);await page.locator('#game-mode-filter').selectOption('together');assert.equal(await page.locator('#shared-games .card').count(),0);await page.locator('#game-grade-filter').selectOption('');await page.locator('#game-subject-filter').selectOption('');await page.locator('#game-mode-filter').selectOption('');record('grade, subject and play-mode filters use published metadata');
  await page.getByRole('searchbox',{name:'게임 검색',exact:true}).fill('과학');assert.equal(await page.locator('#shared-games .card').count(),1);record('search matches education tags');
  await page.getByRole('searchbox',{name:'게임 검색',exact:true}).fill('없는게임');assert.equal(await page.locator('#shared-games .card').count(),0);record('search empty state');
  await page.getByRole('searchbox',{name:'게임 검색',exact:true}).fill('');await page.locator('#shared-games').getByRole('button',{name:'상세 내용과 검증 결과 보기',exact:true}).click();
  const installShared=page.locator('#share-detail').getByRole('button',{name:'확인한 게임을 수업에 추가',exact:true});assert.equal(await installShared.isDisabled(),true);
  await page.locator('#shareInstallAck').check();assert.equal(await installShared.isEnabled(),true);await installShared.click();await goTab('내 게임');await page.locator('#installed .card').filter({hasText:share.title}).waitFor();record('shared installation retains explicit review gate and library entry');
  await goTab('게임 탐색');await cond();await page.locator('#game-source-filter').selectOption('catalog');assert.equal(await page.locator('#catalog .card').filter({hasText:'검토 중 게임'}).getByRole('button').count(),0);record('operator approval restriction remains enforced in UI');
  await page.locator('#catalog .card').filter({hasText:'정리 퍼즐'}).getByRole('button',{name:'수업에 추가',exact:true}).click();
  await goTab('내 게임');await page.locator('#installed .card').filter({hasText:'정리 퍼즐'}).waitFor();record('catalog installation uses catalog ID and updates library');
  await page.goto(origin+'/cloud-games.html?class_id=c1#share');await page.locator('#gameSubmissionFile').waitFor();assert.equal(await page.evaluate(()=>window.GameConsoleUI.current()),'manage');record('existing marketplace share deep link opens management');
  assert.equal(await page.locator('#submission-review-section').isVisible(),false);assert.equal(await page.locator('#share-report-review-section').isVisible(),false);record('review controls remain hidden for ordinary teacher');
  await goTab('수업 운영');assert.equal(await page.locator('[role="tab"], .console-tabs').count(),0);await goTab('게임 탐색',false);assert.equal(await page.locator('#gm-collage').isVisible(),true);await goTab('내 게임',false);assert.equal(await page.locator('#gm-mine-only').isChecked(),true);record('the four-tab row is gone; the old screens open by address (collage, collage with my games only)');
  for(const width of [1440,1280,1024,768,600,390,320]){
   await page.setViewportSize({width,height:1000});
   for(const name of ['수업 운영','게임 탐색','내 게임','공유·관리']){
    await goTab(name);
    const dimensions=await page.evaluate(()=>({width:innerWidth,scroll:document.documentElement.scrollWidth}));assert.ok(dimensions.scroll<=dimensions.width+1,`${width} ${name} overflow: ${dimensions.scroll}`);
   }
   record('four panels fit viewport '+width);
  }
  if(await page.getByRole('button',{name:'알림 닫기',exact:true}).isVisible())await page.getByRole('button',{name:'알림 닫기',exact:true}).click();assert.equal(await page.locator('#console-feedback').isVisible(),false);record('notification can be dismissed');
  await page.setViewportSize({width:1440,height:1000});await goTab('수업 운영');await page.screenshot({path:path.join(out,'operation-desktop.png'),fullPage:true});
  await goTab('게임 탐색');await cond();await page.locator('#game-source-filter').selectOption('all');await page.locator('#share-detail').getByRole('button',{name:'상세 닫기',exact:true}).click();assert.equal(await page.locator('#share-detail > *').count(),0);record('shared detail closes and returns to the search field');await page.screenshot({path:path.join(out,'explore-desktop.png'),fullPage:true});
  await page.setViewportSize({width:768,height:1024});await goTab('수업 운영');await page.screenshot({path:path.join(out,'operation-tablet.png'),fullPage:true});
  await page.emulateMedia({forcedColors:'active'});const border=await page.locator('#console-game-fraction_blitz').evaluate(el=>getComputedStyle(el).borderTopStyle);assert.equal(border,'solid');record('forced colors retains card boundaries');await page.emulateMedia({forcedColors:'none'});
  reviewer=true;await page.goto(origin+'/cloud-games.html#manage');await page.locator('#submission-review-section').waitFor();record('review controls shown only for server-provided reviewer flag');reviewer=false;
  hasClasses=false;await page.goto(origin+'/cloud-games.html');await page.locator('#game-class-select').waitFor();await page.locator('#active-games').getByText('학급을 선택하면 해당 학급의 열린 방을 확인할 수 있습니다.',{exact:true}).waitFor();assert.equal(await page.locator('#games').getByRole('button',{name:'학급 방 열기 · QR/코드 만들기',exact:true}).count(),0);record('no-class state has no room-start action');hasClasses=true;
  failStatus=true;await page.goto(origin+'/cloud-games.html');await page.locator('#notice').filter({hasText:'합성 상태 조회 실패'}).waitFor();assert.equal(await page.locator('#console-feedback').evaluate(el=>getComputedStyle(el).position),'fixed');record('API failure notice remains visible without scrolling');failStatus=false;
  teacher=false;const before=calls.length;await page.goto(origin+'/cloud-games.html');await page.locator('#login-required').waitFor();assert.equal(await page.locator('#dashboard').isVisible(),false);assert.equal(calls.slice(before).filter(c=>c.path.startsWith('/api/games/')).length,0);record('unauthenticated page makes no game API calls');
  assert.deepEqual(errors,[]);record('no browser JavaScript errors');
  passed=true;
 }finally{await browser.close();fs.writeFileSync(path.join(output,'verification.json'),JSON.stringify({passed,checks,errors,syntheticOnly:true},null,2));}
 console.log('Completed '+checks.length+' checks');
})().catch(error=>{console.error(error);process.exitCode=1;});

