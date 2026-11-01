'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{pathToFileURL}=require('node:url');
const{chromium}=require('C:/Users/oswtv/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const root=path.resolve(__dirname,'..'),game=path.resolve(root,'../../../..'),project=path.resolve(game,'../..');
const out=path.join(project,'.mece/runs/EW-RURAL-HOUSING-20261026/browser');fs.mkdirSync(out,{recursive:true});
(async()=>{
 const executable=['C:/Program Files/Google/Chrome/Application/chrome.exe','C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'].find(fs.existsSync);
 const browser=await chromium.launch({executablePath:executable,headless:true,args:['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-renderer-backgrounding','--disable-background-timer-throttling']});
 const checks=[],errors=[];let page;
 try{
  page=await browser.newPage({viewport:{width:1350,height:950}});page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*',r=>/^(file:|data:|blob:)/.test(r.request().url())?r.continue():r.abort());
  await page.goto(pathToFileURL(path.join(root,'gallery.html')).href);assert.equal(await page.locator('article').count(),60);
  await page.locator('#g').selectOption('water');assert.equal(await page.locator('article:visible').count(),10);
  await page.locator('#g').selectOption('all');await page.locator('#q').fill('온실');assert.equal(await page.locator('article:visible').count(),2);await page.locator('#q').fill('');checks.push('60 gallery cards and filters');
  await page.screenshot({path:path.join(out,'gallery.png')});
  for(const i of [0,12,24,35,45,55,58,59]){
   await page.locator('[data-view="'+i+'"]').click();await page.waitForFunction(()=>!!model&&document.querySelector('#hint').textContent.startsWith('드래그'));
   assert(await page.evaluate(()=>renderer.info.render.triangles>0));
   if(i===0){const previous=await page.evaluate(()=>({yaw,radius})),b=await page.locator('#canvas').boundingBox();await page.mouse.move(b.x+b.width/2,b.y+b.height/2);await page.mouse.down();await page.mouse.move(b.x+b.width/2+60,b.y+b.height/2+20);await page.mouse.up();await page.mouse.wheel(0,-100);await page.waitForFunction(p=>yaw!==p.yaw&&radius<p.radius,previous);}
   if([12,58].includes(i))await page.screenshot({path:path.join(out,'model-'+(i+1)+'.png')});
   await page.locator('#close').click();await page.waitForFunction(()=>model===null);
  }checks.push('8 representative actual GLB views, GPU render and cleanup');
  await page.setViewportSize({width:390,height:844});await page.locator('[data-view="0"]').click();await page.waitForFunction(()=>!!model);await page.screenshot({path:path.join(out,'mobile.png')});await page.locator('#close').click();checks.push('portrait gallery and 3D dialog');
  await page.close();
  page=await browser.newPage({viewport:{width:1350,height:950}});page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*',r=>/^(file:|data:|blob:)/.test(r.request().url())?r.continue():r.abort());
  await page.addInitScript(()=>{
   Object.defineProperty(window,'EduMapEditor',{configurable:true,set(Editor){class Captured extends Editor{constructor(...a){super(...a);window.__ruralEditor=this}}Object.defineProperty(window,'EduMapEditor',{value:Captured,writable:true,configurable:true})}});
  });
  await page.goto(pathToFileURL(path.join(root,'entry-preview.html')).href);await page.waitForFunction(()=>window.__ruralEditor?.lesson.assets.length===60);
  assert.equal(await page.evaluate(()=>window.__ruralEditor.lesson.interiors.bindings.length),60);
  await page.evaluate(()=>{const update=EduWorldView.prototype.update;EduWorldView.prototype.update=function(state){if(state.actor?.id==='entry-preview'){window.__entryState=state;window.__entryView=this}return update.call(this,state)}});
  for(const number of [1,13,25,36,46,59,60]){
   await page.locator('[data-entry-edit="asset"]').selectOption('rural-'+number);await page.locator('[data-entry-edit="preview"]').click();await page.locator('dialog [data-entry="action"]').click();
   await page.waitForFunction(id=>window.__entryState?.run.players[0].spaceId==='interior:rural-'+id,number);
   assert(await page.evaluate(()=>window.__entryView.interiorView.cache.has('shared-home')));
   await page.locator('dialog [data-entry="return"]').click();await page.locator('dialog [data-entry="action"]').click();await page.waitForFunction(()=>window.__entryState.run.players[0].spaceId==='outdoor');await page.locator('dialog [data-local="close"]').click();
  }checks.push('60-binding offline exhibit loads; 7 representative enter and exit flows');
  assert.equal(errors.length,0,errors.join('\n'));
  fs.writeFileSync(path.join(out,'report.json'),JSON.stringify({pass:true,checks,errors,syntheticOnly:true},null,2));console.log(JSON.stringify({pass:true,checks}));
 }catch(e){if(page)await page.screenshot({path:path.join(out,'failure.png')}).catch(()=>{});throw e}finally{await browser.close()}
})().catch(e=>{console.error(e.stack);process.exitCode=1});
