'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{pathToFileURL}=require('node:url');
const{chromium}=require('C:/Users/oswtv/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const root=path.resolve(__dirname,'..'),game=path.resolve(root,'../../../..'),project=path.resolve(game,'../..'),out=path.join(project,'.mece/runs/EW-FACILITY-PRODUCTION-20261027/browser');fs.mkdirSync(out,{recursive:true});
const manifest=JSON.parse(fs.readFileSync(path.join(root,'manifest.json'),'utf8'));
(async()=>{
 const executable=['C:/Program Files/Google/Chrome/Application/chrome.exe','C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'].find(fs.existsSync);
 const browser=await chromium.launch({executablePath:executable,headless:true,args:['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-renderer-backgrounding','--disable-background-timer-throttling']});
 const errors=[],checks=[];let page;let rendered=0,entryFlows=0;let depth;
 try{
  page=await browser.newPage({viewport:{width:1380,height:980}});page.setDefaultTimeout(60000);page.on('pageerror',e=>errors.push(e.message));await page.route('**/*',r=>/^(file:|data:|blob:)/.test(r.request().url())?r.continue():r.abort());
  await page.goto(pathToFileURL(path.join(root,'gallery.html')).href,{timeout:180000});assert.equal(await page.locator('article').count(),430);
  await page.locator('#g').selectOption('marine');assert.equal(await page.locator('article:visible').count(),50);await page.locator('#g').selectOption('all');await page.locator('#q').fill('경두개');assert.equal(await page.locator('article:visible').count(),1);await page.locator('#q').fill('');checks.push('430 cards, field filter, Korean name search');await page.screenshot({path:path.join(out,'gallery.png')});
  for(let i=0;i<manifest.assets.length;i++){
   await page.locator('[data-view="'+i+'"]').click();await page.waitForFunction(()=>!!model&&document.querySelector('#hint').textContent.startsWith('드래그'));await page.waitForFunction(()=>renderer.info.render.triangles>0);
   assert(await page.evaluate(()=>model.meshes.every(m=>!m.material.transparent&&m.material.opacity===1&&m.material.depthTest&&m.material.depthWrite)));
   if([0,70,120,190,260,330,399,429].includes(i))await page.screenshot({path:path.join(out,'model-'+manifest.assets[i].researchId+'.png')});
   if(i===0){const prev=await page.evaluate(()=>({yaw,radius})),box=await page.locator('#canvas').boundingBox();await page.mouse.move(box.x+box.width/2,box.y+box.height/2);await page.mouse.down();await page.mouse.move(box.x+box.width/2+60,box.y+box.height/2+20);await page.mouse.up();await page.mouse.wheel(0,-100);await page.waitForFunction(p=>yaw!==p.yaw&&radius<p.radius,prev)}
   await page.locator('#close').click();await page.waitForFunction(()=>model===null);rendered++;if(rendered%50===0)console.log('GPU GLB '+rendered+'/430');
  }
  depth=await page.evaluate(()=>{const target=new THREE.WebGLRenderTarget(32,32),cam=new THREE.OrthographicCamera(-1,1,1,-1,.01,10);cam.position.z=3;const s=new THREE.Scene(),geo=new THREE.PlaneGeometry(2,2),pale=new THREE.MeshBasicMaterial({color:0xf3e8ca}),dark=new THREE.MeshBasicMaterial({color:0x23323f}),near=new THREE.Mesh(geo,pale),far=new THREE.Mesh(geo,dark);near.position.z=.5;const result=[];for(const reverse of[false,true]){s.clear();s.add(...(reverse?[near,far]:[far,near]));renderer.setRenderTarget(target);renderer.render(s,cam);let p=new Uint8Array(4);renderer.readRenderTargetPixels(target,16,16,1,1,p);result.push([...p])}renderer.setRenderTarget(null);target.dispose();geo.dispose();pale.dispose();dark.dispose();return result});assert.deepEqual(depth[0],depth[1]);assert(depth[0][0]>200&&depth[0][1]>190);checks.push('430 actual GLBs GPU render + opaque depth + disposal; near pale / far dark draw-order check');
  await page.setViewportSize({width:390,height:844});await page.locator('[data-view="429"]').click();await page.waitForFunction(()=>!!model);await page.screenshot({path:path.join(out,'mobile.png')});await page.locator('#close').click();assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));await page.close();
  for(const field of['industry','marine','healthcare','science','transport']){
   page=await browser.newPage({viewport:{width:1380,height:980}});page.setDefaultTimeout(90000);page.on('pageerror',e=>errors.push(e.message));await page.route('**/*',r=>/^(file:|data:|blob:)/.test(r.request().url())?r.continue():r.abort());
   await page.addInitScript(()=>Object.defineProperty(window,'EduMapEditor',{configurable:true,set(Editor){class Captured extends Editor{constructor(...a){super(...a);window.__facilityEditor=this}}Object.defineProperty(window,'EduMapEditor',{value:Captured,writable:true,configurable:true})}}));
   const fieldRows=manifest.assets.filter(r=>r.family===field),buildings=fieldRows.filter(r=>r.catalogueCategory==='building');await page.goto(pathToFileURL(path.join(root,'entry-'+field+'.html')).href,{timeout:180000});await page.waitForFunction(count=>window.__facilityEditor?.lesson.assets.length===count,fieldRows.length);assert.equal(await page.evaluate(()=>window.__facilityEditor.lesson.interiors.bindings.length),buildings.length);
   await page.evaluate(()=>{const update=EduWorldView.prototype.update;EduWorldView.prototype.update=function(state){if(state.actor?.id==='entry-preview'){window.__entryState=state;window.__entryView=this}return update.call(this,state)}});
   for(const r of[buildings[0],buildings[Math.floor(buildings.length/2)],buildings[buildings.length-1]]){
    const id='facility-'+r.researchId.toLowerCase();await page.locator('[data-entry-edit="asset"]').selectOption(id);await page.locator('[data-entry-edit="preview"]').click();await page.locator('dialog [data-entry="action"]').click();await page.waitForFunction(id=>window.__entryState?.run.players[0].spaceId==='interior:'+id,id);assert(await page.evaluate(()=>window.__entryView.interiorView.cache.size>0));
    if(r===buildings[0])await page.screenshot({path:path.join(out,'inside-'+field+'.png')});await page.locator('dialog [data-entry="return"]').click();await page.locator('dialog [data-entry="action"]').click();await page.waitForFunction(()=>window.__entryState.run.players[0].spaceId==='outdoor');await page.locator('dialog [data-local="close"]').click();entryFlows++;
   }
   await page.close();console.log('ENTRY UI '+field+' '+buildings.length+' bindings');
  }
  assert.equal(errors.length,0,errors.join('\n'));const report={pass:true,actualGlbsRendered:rendered,actualEntryUiFlows:entryFlows,offlineExhibits:5,checks,errors,syntheticOnly:true,gpuDepthSamples:depth};fs.writeFileSync(path.join(out,'report.json'),JSON.stringify(report,null,2));console.log(JSON.stringify(report));
 }catch(e){if(page)await page.screenshot({path:path.join(out,'failure.png')}).catch(()=>{});throw e}finally{await browser.close()}
})().catch(e=>{console.error(e.stack);process.exitCode=1});
