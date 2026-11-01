'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{pathToFileURL}=require('node:url');
const {chromium}=require('C:/Users/oswtv/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const {serverFixture}=require('./helpers.cjs'),S=require('../src/spaces.js'),L=require('../src/lessons.js');
const PROJECT=path.resolve(__dirname,'../../..'),OUT=path.join(PROJECT,'.mece/cells/EW-BUILDING-ENTRY-20261026/browser');fs.mkdirSync(OUT,{recursive:true});
const PREVIEW='C:/Users/oswtv/Documents/Codex/2026-10-26/eduworld-building-entry/EduWorld_Building_Entry_Pilot.html';
const checks=[],errors=[];
function record(name){checks.push(name);console.log('PASS '+name);}
async function track(page){page.on('pageerror',error=>errors.push(error.message));await page.route('**/*',route=>{const u=route.request().url();return /^(file:|data:|blob:|http:\/\/127\.0\.0\.1:)/.test(u)?route.continue():route.abort();});}
async function captureState(page){await page.evaluate(()=>{const original=window.EduWorldView.prototype.update;window.EduWorldView.prototype.update=function(state){window.__entryState=state;window.__entryView=this;return original.call(this,state);};});}
// Software rendering several isolated browser contexts is expensive. Keep real
// rendering but cap the synthetic classroom views to 10 fps and a small buffer.
async function classroomRenderBudget(page){await page.addInitScript(()=>Object.defineProperty(window,'EduWorldView',{configurable:true,set(View){const frame=View.prototype.frame,resize=View.prototype.resize;View.prototype.frame=function(time){if(time-(this.__testFrame||0)<95){this.raf=requestAnimationFrame(this.frame);return;}this.__testFrame=time;return frame.call(this,time);};View.prototype.resize=function(){resize.call(this);this.renderer.setPixelRatio(.5);};Object.defineProperty(window,'EduWorldView',{value:View,writable:true,configurable:true});}}));}
async function local(page,instanceId){await page.locator('[data-entry-edit="asset"]').selectOption(instanceId);await page.getByRole('button',{name:'선택 입구에서 체험',exact:true}).click();await page.locator('dialog').waitFor();}
async function inside(page){await page.waitForFunction(()=>window.__entryState?.run.players[0].spaceId.startsWith('interior:'));}
async function outside(page){await page.waitForFunction(()=>window.__entryState?.run.players[0].spaceId==='outdoor');}
async function main(){
 const executable=['C:/Program Files/Google/Chrome/Application/chrome.exe','C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'].find(p=>fs.existsSync(p));assert(executable,'Installed Chromium browser required');
 const browser=await chromium.launch({executablePath:executable,headless:true,args:['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-renderer-backgrounding','--disable-background-timer-throttling','--disable-backgrounding-occluded-windows']});let fixture;
 try{
  if(!process.argv.includes('--classroom-only')){
  const page=await browser.newPage({viewport:{width:1280,height:960}});await track(page);await page.goto(pathToFileURL(PREVIEW).href);await page.getByRole('button',{name:'선택 입구에서 체험',exact:true}).waitFor();await captureState(page);
  for(const id of ['entry-pilot-library','entry-pilot-home','entry-pilot-courtyard']){
   await local(page,id);const dialog=page.locator('dialog');await dialog.getByRole('button',{name:'들어가기 · E',exact:true}).click();await inside(page);
   assert.equal(await page.evaluate(()=>window.__entryState.run.players[0].spaceId),'interior:'+id);
   await page.waitForFunction(()=>window.__entryView.interiorView?.scene?.children.some(x=>x.isGroup));
   const before=await page.evaluate(()=>window.__entryState.run.players[0].x);await dialog.locator('canvas').focus();await page.keyboard.down('ArrowLeft');await page.waitForTimeout(700);await page.keyboard.up('ArrowLeft');
   const after=await page.evaluate(()=>window.__entryState.run.players[0].x);assert(Math.abs(after-before)>.2);
   await dialog.getByRole('button',{name:'입구로 돌아가기',exact:true}).click();await dialog.getByRole('button',{name:'나가기 · E',exact:true}).click();await outside(page);
   record('editor enter/move/return/exit: '+id);
   await dialog.getByRole('button',{name:'체험 닫기',exact:true}).click();
  }
  await page.setViewportSize({width:390,height:844});await local(page,'entry-pilot-home');await page.locator('dialog [data-entry="action"]').click();await inside(page);
  await page.waitForTimeout(400);await page.screenshot({path:path.join(OUT,'editor-home-390.png')});
  const bounds=await page.locator('dialog').evaluate(d=>({scroll:d.scrollWidth,client:d.clientWidth}));assert(bounds.scroll<=bounds.client+1);record('390px editor dialog and touch controls fit');
  await page.locator('dialog [data-local="close"]').click();
  await page.evaluate(()=>{window.__originalLoader=window.EduGLBLoader;window.EduGLBLoader={...window.__originalLoader,load:(url,opts)=>new Promise(resolve=>setTimeout(resolve,1000)).then(()=>window.__originalLoader.load(url,opts))};});
  await local(page,'entry-pilot-home');await page.locator('dialog [data-entry="action"]').click();await page.locator('dialog [data-entry="cancel"]').click();await page.waitForTimeout(1200);assert.equal(await page.evaluate(()=>window.__entryState.run.players[0].spaceId),'outdoor');record('cancel while loading stays outside');await page.locator('dialog [data-local="close"]').click();
  await page.evaluate(()=>{window.EduGLBLoader={...window.__originalLoader,load:()=>Promise.reject(Error('synthetic model failure'))};});
  await local(page,'entry-pilot-home');await page.locator('dialog [data-entry="action"]').click();await page.locator('dialog [data-entry="hint"]').filter({hasText:'불러오지 못'}).waitFor();assert.equal(await page.evaluate(()=>window.__entryState.run.players[0].spaceId),'outdoor');record('model failure stays outside');
  await page.evaluate(()=>window.EduGLBLoader=window.__originalLoader);await page.locator('dialog [data-entry="action"]').click();await inside(page);record('retry after load failure enters');await page.locator('dialog [data-local="close"]').click();await page.close();

  }
  fixture=await serverFixture({after:()=>{}},{lessonInput:S.pilot(L.defaultLesson(),L.validate)});
  await fixture.teacher.post('control',{classId:fixture.row.id,runId:fixture.run.id,action:'end'});
  const started=await fixture.teacher.post('start',{classId:fixture.row.id,lessonId:fixture.lesson.id,practice:true,mode:'explore'});assert.equal(started.status,200);const run=fixture.app.model.data.runs[started.value.run.id];
  async function room(client,isTeacher=false){const context=await browser.newContext({viewport:{width:960,height:720}});await context.addCookies(Object.entries(client.cookies).map(([name,value])=>({name,value,url:fixture.base})));const p=await context.newPage();await track(p);await classroomRenderBudget(p);await p.goto(fixture.base+'/room.html?'+new URLSearchParams({class:fixture.row.id,...(isTeacher?{}:{student:client.student})}));await p.bringToFront();await p.waitForFunction(()=>document.getElementById('connection')?.textContent==='연결됨',null,{polling:100});await captureState(p);return p;}
  const teacher=await room(fixture.teacher,true),p1=await room(fixture.students[0]),p2=await room(fixture.students[1]);
  const gate=S.resolve(run.lesson,run.lesson.interiors.bindings[0].instanceId);
  for(const actor of Object.values(run.actors))Object.assign(actor,gate.outside);fixture.app.model.dirty=true;
  for(const p of [p1,p2]){await p.locator('#building-entry [data-entry="action"]').waitFor();await p.locator('#building-entry [data-entry="action"]').click();await p.waitForFunction(()=>window.__entryState?.run.players.find(p=>p.id===window.__entryState.actor.id)?.spaceId.startsWith('interior:'));}
  await p1.waitForFunction(()=>window.__entryView?.interiorView?.players.size===2);record('two browser students share the same interior');
  await teacher.locator('#building-entry [data-entry="observe"]').selectOption(gate.spaceId);await teacher.waitForFunction(()=>window.__entryView?.displaySpace?.startsWith('interior:'));await teacher.waitForTimeout(500);await teacher.screenshot({path:path.join(OUT,'teacher-shared-interior.png')});record('teacher observes the selected interior');
  await p1.reload();await p1.waitForFunction(()=>document.querySelector('#building-entry [data-entry="location"]')?.textContent.includes('1층'));record('page reload reconnects inside');
  await teacher.getByRole('button',{name:'모두 광장으로',exact:true}).click();await p2.waitForFunction(()=>document.querySelector('#building-entry [data-entry="location"]')?.textContent==='마을 밖');assert(Object.values(run.actors).every(a=>a.spaceId==='outdoor'&&a.x===0&&a.z===0));record('teacher gather returns all indoor students to plaza');
  assert.equal(errors.length,0,errors.join('\n'));
  const report={status:'pass',date:'2026-10-26',checks,uncaughtBrowserErrors:errors,installedBrowser:executable,usesSyntheticData:true,productionAccess:false,classroomRenderBudget:{maxFps:10,pixelRatio:.5},performanceBenchmark:false};fs.writeFileSync(path.join(OUT,'report.json'),JSON.stringify(report,null,2));fs.rmSync(path.join(OUT,'failure.json'),{force:true});
 }finally{if(fixture)await fixture.close();await browser.close();}
}
main().catch(error=>{console.error(error.stack||error);fs.writeFileSync(path.join(OUT,'failure.json'),JSON.stringify({error:error.stack,checks,errors},null,2));process.exitCode=1;});
