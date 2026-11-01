'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{pathToFileURL}=require('node:url');
const {chromium}=require('C:/Users/oswtv/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const {serverFixture}=require('./helpers.cjs'),A=require('../src/assets.js');
const PROJECT=path.resolve(__dirname,'../../..'),OUT=path.join(PROJECT,'.mece/runs/EW-BULK-ENTRY-20261026/browser');
const PREVIEW='C:/Users/oswtv/Documents/Codex/2026-10-26/eduworld-building-entry/EduWorld_Building_Entry_Templates.html';
const showcase=JSON.parse(fs.readFileSync(path.join(path.dirname(PREVIEW),'entry-templates-manifest.json'),'utf8')).lesson,checks=[],errors=[];
fs.mkdirSync(OUT,{recursive:true});
function record(name){checks.push(name);console.log('PASS '+name);}
async function setup(page){
 page.on('pageerror',error=>errors.push(error.message));
 await page.route('**/*',route=>/^(file:|data:|blob:|http:\/\/127\.0\.0\.1:)/.test(route.request().url())?route.continue():route.abort());
 await page.addInitScript(()=>{
  Object.defineProperty(window,'EduMapEditor',{configurable:true,set(Editor){class Captured extends Editor{constructor(...args){super(...args);window.__bulkEditor=this;}}Object.defineProperty(window,'EduMapEditor',{value:Captured,writable:true,configurable:true});}});
 });
}
async function capture(page){await page.evaluate(()=>{const update=window.EduWorldView.prototype.update;window.EduWorldView.prototype.update=function(state){if(state.actor?.id==='entry-preview'){window.__localState=state;window.__localView=this;}return update.call(this,state);};});}
async function importLesson(page,lesson){await page.locator('#lab-import').setInputFiles({name:'synthetic-bulk-lesson.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(lesson))});await page.waitForFunction(()=>document.querySelector('#lab-status').textContent.includes('수업을 불러왔습니다'));}
async function main(){
 const executable=['C:/Program Files/Google/Chrome/Application/chrome.exe','C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'].find(file=>fs.existsSync(file));assert(executable);
 const browser=await chromium.launch({executablePath:executable,headless:true,args:['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-renderer-backgrounding','--disable-background-timer-throttling']});let fixture;
 try{
  fixture=await serverFixture({after(){} });const page=await browser.newPage({viewport:{width:1280,height:960}});await setup(page);await page.goto(fixture.base+'/map-lab.html');await page.waitForFunction(()=>window.EduAssets?.libraryLoaded());
  const input=structuredClone(showcase);delete input.interiors;delete input.interiorsVersion;await importLesson(page,input);
  assert.equal(await page.evaluate(()=>window.__bulkEditor.lesson.assets.length),12);assert.equal(await page.evaluate(()=>window.__bulkEditor.lesson.interiors?.bindings.length||0),0);
  await page.locator('[data-entry-edit="batch"]').click();await page.waitForFunction(()=>window.__bulkEditor.lesson.interiors?.bindings.length===12);assert.match(await page.locator('[data-entry-edit="result"]').innerText(),/새 연결 12개/);record('HTTP catalogue import and batch connection of 12 building functions');
  await page.locator('[data-map="undo"]').click();assert.equal(await page.evaluate(()=>window.__bulkEditor.lesson.interiors?.bindings.length||0),0);await page.locator('[data-map="redo"]').click();assert.equal(await page.evaluate(()=>window.__bulkEditor.lesson.interiors.bindings.length),12);record('batch undo and redo preserve the entire map');
  input.assets=[];await importLesson(page,input);const home=showcase.assets.find(asset=>asset.id==='example-home'),spec=A.get(home.assetId);
  await page.locator('[data-map="asset-search"]').fill(spec.sourceAssetId||spec.name);await page.locator('[data-map="tool"]').selectOption('asset:'+spec.id);await page.locator('[data-map="snap"]').uncheck();
  for(const [name,value]of Object.entries({x:home.x,z:home.z,rotation:0,scale:.6}))await page.locator('[data-map="'+name+'"]').fill(String(value));
  await page.locator('[data-map="coordinate"]').click();await page.waitForFunction(()=>window.__bulkEditor.lesson.interiors?.bindings.length===1);assert.equal(await page.evaluate(()=>window.__bulkEditor.lesson.interiors.bindings[0].profileId),'shared-home');record('new catalogue building automatically receives a shared interior');
  await page.getByText('입구 위치 조정',{exact:true}).click();await page.locator('[data-entry-edit="door-side"]').selectOption('1,0');await page.locator('[data-entry-edit="door-x"]').fill(String(spec.collision.width/2));await page.locator('[data-entry-edit="door-z"]').fill('0');await page.locator('[data-entry-edit="door-apply"]').click();assert.equal(await page.evaluate(()=>window.__bulkEditor.lesson.interiors.bindings[0].entrance.normalX),1);
  const previous=await page.evaluate(()=>JSON.stringify(window.__bulkEditor.lesson));await page.locator('[data-entry-edit="door-x"]').fill('1000000');await page.locator('[data-entry-edit="door-apply"]').click();assert.match(await page.locator('#lab-status').innerText(),/건물 범위/);assert.equal(await page.evaluate(()=>JSON.stringify(window.__bulkEditor.lesson)),previous);record('manual side entrance persists and out-of-bounds edits are rejected atomically');
  await capture(page);await page.locator('[data-entry-edit="preview"]').click();await page.locator('dialog [data-entry="action"]').click();await page.waitForFunction(()=>window.__localState?.run.players[0].spaceId.startsWith('interior:'));assert(await page.evaluate(()=>window.__localView.interiorView.cache.has('shared-home')));
  const before=await page.evaluate(()=>window.__localState.run.players[0].z);await page.locator('dialog canvas').focus();await page.keyboard.down('KeyW');await page.waitForTimeout(300);await page.keyboard.up('KeyW');assert((await page.evaluate(()=>window.__localState.run.players[0].z))<before);await page.locator('dialog [data-entry="return"]').click();await page.locator('dialog [data-entry="action"]').click();await page.waitForFunction(()=>window.__localState.run.players[0].spaceId==='outdoor');await page.locator('dialog [data-local="close"]').click();record('HTTP interior loads, keyboard movement, return and exit work');await page.close();
  const offline=await browser.newPage({viewport:{width:1280,height:960}});await setup(offline);await offline.goto(pathToFileURL(PREVIEW).href);await offline.waitForFunction(()=>window.__bulkEditor?.lesson.assets.length===12);await capture(offline);
  for(const binding of showcase.interiors.bindings){await offline.locator('[data-entry-edit="asset"]').selectOption(binding.instanceId);await offline.locator('[data-entry-edit="preview"]').click();await offline.locator('dialog [data-entry="action"]').click();await offline.waitForFunction(id=>window.__localState?.run.players[0].spaceId==='interior:'+id,binding.instanceId);assert(await offline.evaluate(id=>window.__localView.interiorView.cache.has(id),binding.profileId));
   if(['shared-home','shared-cafe','shared-learning'].includes(binding.profileId)){await offline.waitForTimeout(120);await offline.screenshot({path:path.join(OUT,binding.profileId+'.png')});}
   if(binding.profileId==='shared-clinic'){await offline.setViewportSize({width:390,height:844});await offline.screenshot({path:path.join(OUT,'clinic-portrait.png')});await offline.setViewportSize({width:1280,height:960});}
   await offline.locator('dialog [data-local="close"]').click();}
  record('all 12 offline templates enter successfully with embedded models');await offline.locator('[data-entry-edit="pilot"]').click();await offline.locator('[data-entry-edit="asset"]').selectOption('entry-pilot-home');await offline.locator('[data-entry-edit="preview"]').click();await offline.locator('dialog [data-entry="action"]').click();await offline.waitForFunction(()=>window.__localState.run.players[0].spaceId==='interior:entry-pilot-home');record('legacy pilot button also works in the shared-template offline preview');assert.equal(errors.length,0,errors.join('\n'));
  fs.writeFileSync(path.join(OUT,'report.json'),JSON.stringify({status:'pass',checks,uncaughtBrowserErrors:errors,syntheticOnly:true,productionAccess:false},null,2));if(fs.existsSync(path.join(OUT,'failure.json')))fs.unlinkSync(path.join(OUT,'failure.json'));
 }finally{if(fixture)await fixture.close();await browser.close();}
}
main().catch(error=>{console.error(error.stack||error);fs.writeFileSync(path.join(OUT,'failure.json'),JSON.stringify({error:error.stack,checks,errors},null,2));process.exitCode=1;});
