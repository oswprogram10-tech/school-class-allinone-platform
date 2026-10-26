const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {chromium} = require('C:/Users/oswtv/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const base='http://127.0.0.1:8802';
const out=path.join(__dirname,'codex-review');
fs.mkdirSync(out,{recursive:true});
const results=[], errors=[];
function ok(name,condition,detail){results.push({name,passed:!!condition,detail});console.log((condition?'PASS ':'FAIL ')+name);}
async function controlledPage(browser,options={},actor){
 const page=await browser.newPage(options);
 page.on('pageerror',err=>errors.push(err.message));
 let apiCalls=0,externalCalls=0;
 await page.route('**/*',async route=>{
  const request=route.request(),url=new URL(request.url());
  if(url.hostname!=='127.0.0.1'){externalCalls++;return route.abort();}
  if(url.pathname.startsWith('/api/')){
   apiCalls++;
   const endpoint=url.pathname.split('/').pop();
   const body=endpoint==='login'&&actor?{id:'synthetic-'+actor,role:actor,name:'합성 검수'}:{error:'로그인이 만료되었습니다. 다시 로그인해 주세요.'};
   return route.fulfill({status:endpoint==='login'&&actor?200:401,contentType:'application/json',body:JSON.stringify(body)});
  }
  return route.continue();
 });
 return {page,counts:()=>({apiCalls,externalCalls})};
}
async function readWholePage(page){
 await page.evaluate(async()=>{for(let y=0;y<document.body.scrollHeight;y+=innerHeight*.7){scrollTo({top:y,behavior:'instant'});await new Promise(r=>setTimeout(r,80));}scrollTo({top:0,behavior:'instant'});});
 await page.waitForTimeout(1100);
}
(async()=>{
 const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 try{
  for(const width of [390,1440]){
   const {page,counts}=await controlledPage(browser,{viewport:{width,height:width===390?844:900}});
   await page.goto(base+'/');await page.waitForTimeout(1300);
   const orientation=width===390?'horizontal':'vertical';
   ok('tab orientation '+width,await page.locator('[role=tablist]').getAttribute('aria-orientation')===orientation);
   await page.locator('#tab-assign').click();
   await page.keyboard.press(width===390?'ArrowRight':'ArrowDown');
   ok('keyboard selects activity '+width,await page.locator('#tab-activity').getAttribute('aria-selected')==='true'&&await page.locator('#panel-activity').isVisible());
   await page.keyboard.press('Tab');
   ok('keyboard can enter panel '+width,await page.evaluate(()=>document.activeElement.id==='panel-activity'));
   await page.locator('#tab-class').click();
   for(const id of ['class','assign','activity','growth']){await page.locator('#tab-'+id).click();ok('single visible panel '+width+' '+id,await page.locator('.tab-panel:visible').count()===1&&await page.locator('#panel-'+id).isVisible());}
   if(width===390){
    await page.locator('.menu-toggle').click();await page.keyboard.press('Tab');
    ok('menu keyboard entry',await page.evaluate(()=>document.activeElement.closest('#mobile-menu')!==null));
    await page.keyboard.press('Escape');
    ok('menu closes and returns focus',await page.locator('#mobile-menu').isHidden()&&await page.locator('.menu-toggle').evaluate(e=>e===document.activeElement));
    await page.locator('.menu-toggle').click();await page.locator('#mobile-menu a[href="#guide"]').click();await page.waitForTimeout(900);
    ok('mobile guide heading below header',await page.evaluate(()=>document.getElementById('guide-title').getBoundingClientRect().top>=document.getElementById('site-header').getBoundingClientRect().bottom));
   }
   ok('QR instructions require credentials',await page.locator('#guide').innerText().then(t=>t.includes('QR은 학생 로그인 화면만 엽니다.')&&!t.includes('또는 학생 로그인 QR')));
   ok('public homepage has no API/external calls '+width,counts().apiCalls===0&&counts().externalCalls===0,counts());
   await page.locator('#tab-class').click();await readWholePage(page);
   await page.screenshot({path:path.join(out,'final-'+width+'-full.png'),fullPage:true});
   await page.screenshot({path:path.join(out,'final-'+width+'-hero.png')});
   await page.close();
  }
  {
   const {page}=await controlledPage(browser,{viewport:{width:768,height:1024},reducedMotion:'reduce'});
   await page.goto(base+'/');
   ok('reduced motion shows all content',await page.evaluate(()=>[...document.querySelectorAll('[data-reveal], [data-reveal-card]')].every(e=>getComputedStyle(e).opacity==='1'&&getComputedStyle(e).transform==='none')));
   await page.screenshot({path:path.join(out,'final-768-full.png'),fullPage:true});await page.close();
  }
  {
   const {page}=await controlledPage(browser,{viewport:{width:390,height:844},javaScriptEnabled:false});
   await page.goto(base+'/');
   ok('no-JS all feature explanations readable',await page.locator('.tab-panel:visible').count()===4);
   ok('no-JS menu links usable',await page.locator('#mobile-menu').isVisible()&&await page.locator('.menu-toggle').isHidden());
   ok('no-JS no horizontal overflow',await page.evaluate(()=>document.scrollingElement.scrollWidth<=innerWidth));
   await page.close();
  }
  for(const role of ['teacher','student'])for(const width of [390,1440]){
   const {page,counts}=await controlledPage(browser,{viewport:{width,height:width===390?844:900}},role);
   await page.goto(base+'/');
   await page.locator('.hero-copy .hero-actions a').nth(role==='teacher'?0:1).click();
   await page.locator('#login-form button:not([disabled])').waitFor();
   ok('direct '+role+' login route '+width,decodeURIComponent(new URL(page.url()).pathname)===(role==='teacher'?'/교사용_프로그램/essay.html':'/학생용_프로그램/essay.html'));
   ok(role+' login visible '+width,await page.locator('#login-form').isVisible());
   const login=page.locator('#login-form input[name=login]'),password=page.locator('#login-form input[name=password]');
   if(role==='teacher'){
    ok('teacher email and school signup '+width,await login.getAttribute('type')==='email'&&await page.locator('#cloud-signup-ui').count()===1);
    await login.fill('synthetic-review@example.invalid');await password.fill('Synthetic-Only-Password');
   }else{
    ok('student 6 digit input '+width,await password.getAttribute('pattern')==='[0-9]{6}'&&await password.getAttribute('inputmode')==='numeric');
    await login.fill('synthetic-student');await password.fill('123456');
   }
   await page.locator('#login-form button').click();
   await page.locator('#app-notice-dialog[open]').waitFor();
   ok(role+' reauth popup visible in viewport '+width,await page.locator('#app-notice-dialog').evaluate(e=>{const r=e.getBoundingClientRect();return r.top>=0&&r.bottom<=innerHeight&&r.left>=0&&r.right<=innerWidth;}));
   ok(role+' reauth message '+width,(await page.locator('#app-notice-message').innerText()).includes('만료'));
   await page.screenshot({path:path.join(out,role+'-reauth-'+width+'.png')});
   await page.locator('#app-notice-dialog button').click();
   await page.waitForFunction(()=>document.activeElement===document.querySelector('#login-form input[name=login]'),{},{timeout:1000}).catch(()=>{});
   ok(role+' reauth returns focus '+width,await login.evaluate(e=>e===document.activeElement));
   ok(role+' uses no external network '+width,counts().externalCalls===0);
   await page.close();
  }
  ok('no browser script errors',errors.length===0,errors);
 }finally{await browser.close();}
 fs.writeFileSync(path.join(out,'behavior.json'),JSON.stringify({results,errors},null,2));
 const failed=results.filter(r=>!r.passed);console.log(`${results.length-failed.length}/${results.length} checks passed`);assert.equal(failed.length,0,JSON.stringify(failed));
})().catch(e=>{console.error(e);process.exitCode=1;});
