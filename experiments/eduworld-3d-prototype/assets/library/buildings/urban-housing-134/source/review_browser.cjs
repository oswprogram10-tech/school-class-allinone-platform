'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{pathToFileURL}=require('node:url');
const {chromium}=require('C:/Users/oswtv/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const root=path.resolve(__dirname,'..'),game=path.resolve(root,'../../../..'),project=path.resolve(game,'../..'),out=path.join(project,'.mece/runs/EW-URBAN-HOUSING-134-20261027/browser');fs.mkdirSync(out,{recursive:true});
const manifest=JSON.parse(fs.readFileSync(path.join(root,'manifest.json'),'utf8'));
(async()=>{
 const executable=['C:/Program Files/Google/Chrome/Application/chrome.exe','C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'].find(fs.existsSync);
 const browser=await chromium.launch({executablePath:executable,headless:true,args:['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-renderer-backgrounding','--disable-background-timer-throttling']});
 const checks=[],errors=[];let page;
 try{
  page=await browser.newPage({viewport:{width:1380,height:980}});page.setDefaultTimeout(60000);page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*',r=>/^(file:|data:|blob:)/.test(r.request().url())?r.continue():r.abort());
  await page.goto(pathToFileURL(path.join(root,'gallery.html')).href,{timeout:120000});assert.equal(await page.locator('article').count(),134);
  await page.locator('#g').selectOption('tower');assert.equal(await page.locator('article:visible').count(),5);
  await page.locator('#g').selectOption('all');await page.locator('#q').fill('고령자');assert.equal(await page.locator('article:visible').count(),6);await page.locator('#q').fill('');checks.push('134 cards, original 40 type filter, name search');
  await page.screenshot({path:path.join(out,'gallery.png')});
  const picks=manifest.assets.filter((r,i,a)=>a.findIndex(x=>x.typeNumber===r.typeNumber)===i).map(r=>r.number-1);
  for(const i of picks){
   await page.locator('[data-view="'+i+'"]').click();await page.waitForFunction(()=>!!model&&document.querySelector('#hint').textContent.startsWith('드래그'));
   assert(await page.evaluate(()=>renderer.info.render.triangles>0));
   assert(await page.evaluate(()=>model.meshes.every(m=>!m.material.transparent&&m.material.opacity===1&&m.material.depthTest&&m.material.depthWrite)));
   if(i===0){const prev=await page.evaluate(()=>({yaw,radius})),b=await page.locator('#canvas').boundingBox();await page.mouse.move(b.x+b.width/2,b.y+b.height/2);await page.mouse.down();await page.mouse.move(b.x+b.width/2+60,b.y+b.height/2+20);await page.mouse.up();await page.mouse.wheel(0,-100);await page.waitForFunction(p=>yaw!==p.yaw&&radius<p.radius,prev);}
   if([0,68,95,113].includes(i))await page.screenshot({path:path.join(out,'model-'+(i+1)+'.png')});
   await page.locator('#close').click();await page.waitForFunction(()=>model===null);
  }checks.push('40 type representatives: actual GLB GPU render, opaque depth material, rotate/zoom, resource cleanup');
  // GPU depth ordering: a pale near plane must win against a dark far plane in either draw order.
  const depth=await page.evaluate(()=>{
   const target=new THREE.WebGLRenderTarget(32,32),cam=new THREE.OrthographicCamera(-1,1,1,-1,.01,10);cam.position.z=3;const scene=new THREE.Scene(),geo=new THREE.PlaneGeometry(2,2),pale=new THREE.MeshBasicMaterial({color:0xf3e8ca}),dark=new THREE.MeshBasicMaterial({color:0x23323f});
   const near=new THREE.Mesh(geo,pale),far=new THREE.Mesh(geo,dark);near.position.z=.5;const samples=[];
   for(const reverse of[false,true]){scene.clear();scene.add(...(reverse?[near,far]:[far,near]));renderer.setRenderTarget(target);renderer.render(scene,cam);const p=new Uint8Array(4);renderer.readRenderTargetPixels(target,16,16,1,1,p);samples.push([...p]);}
   renderer.setRenderTarget(null);target.dispose();geo.dispose();pale.dispose();dark.dispose();return samples;
  });assert.deepEqual(depth[0],depth[1]);assert(depth[0][0]>200&&depth[0][1]>190);checks.push('pale near surface wins dark far surface in both GPU draw orders');
  await page.setViewportSize({width:390,height:844});await page.locator('[data-view="0"]').click();await page.waitForFunction(()=>!!model);await page.screenshot({path:path.join(out,'mobile.png')});await page.locator('#close').click();assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));checks.push('390px gallery and 3D dialog');await page.close();
  page=await browser.newPage({viewport:{width:1380,height:980}});page.setDefaultTimeout(90000);page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*',r=>/^(file:|data:|blob:)/.test(r.request().url())?r.continue():r.abort());
  await page.addInitScript(()=>{Object.defineProperty(window,'EduMapEditor',{configurable:true,set(Editor){class Captured extends Editor{constructor(...a){super(...a);window.__urbanEditor=this}}Object.defineProperty(window,'EduMapEditor',{value:Captured,writable:true,configurable:true})}})});
  await page.goto(pathToFileURL(path.join(root,'entry-preview.html')).href,{timeout:180000});await page.waitForFunction(()=>window.__urbanEditor?.lesson.assets.length===134);assert.equal(await page.evaluate(()=>window.__urbanEditor.lesson.interiors.bindings.length),134);
  await page.evaluate(()=>{const update=EduWorldView.prototype.update;EduWorldView.prototype.update=function(state){if(state.actor?.id==='entry-preview'){window.__entryState=state;window.__entryView=this}return update.call(this,state)}});
  for(const number of[1,11,23,41,60,69,77,80,96,108,114,120,132]){
   await page.locator('[data-entry-edit="asset"]').selectOption('urban-'+number);await page.locator('[data-entry-edit="preview"]').click();await page.locator('dialog [data-entry="action"]').click();await page.waitForFunction(n=>window.__entryState?.run.players[0].spaceId==='interior:urban-'+n,number);
   assert(await page.evaluate(()=>window.__entryView.interiorView.cache.size>0));
   if([1,60,114].includes(number))await page.screenshot({path:path.join(out,'inside-'+number+'.png')});
   await page.locator('dialog [data-entry="return"]').click();await page.locator('dialog [data-entry="action"]').click();await page.waitForFunction(()=>window.__entryState.run.players[0].spaceId==='outdoor');await page.locator('dialog [data-local="close"]').click();
  }checks.push('134-bound offline game exhibit; 13 representative rendered enter/return/exit flows');
  assert.equal(errors.length,0,errors.join('\n'));fs.writeFileSync(path.join(out,'report.json'),JSON.stringify({pass:true,checks,errors,syntheticOnly:true,gpuDepthSamples:depth},null,2));console.log(JSON.stringify({pass:true,checks}));
 }catch(e){if(page)await page.screenshot({path:path.join(out,'failure.png')}).catch(()=>{});throw e}finally{await browser.close()}
})().catch(e=>{console.error(e.stack);process.exitCode=1});
