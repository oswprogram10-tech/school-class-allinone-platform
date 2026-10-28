'use strict';
const fs=require('node:fs'),path=require('node:path'),http=require('node:http'),assert=require('node:assert/strict');
const {chromium}=require('C:/Users/oswtv/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const out=path.resolve(__dirname,'..'),game=path.resolve(out,'../../../..'),run=path.resolve(game,'../../.mece/runs/EW-LANDMARK-DOORS-20261028'),prefix='/assets/library/buildings/landmarks-64/';
const rows=JSON.parse(fs.readFileSync(path.join(out,'manifest.json'),'utf8')).assets;
const server=http.createServer((req,res)=>{
 let p;try{p=decodeURIComponent(new URL(req.url,'http://127.0.0.1').pathname)}catch{res.writeHead(400).end();return}
 if(p==='/synthetic-viewer'){res.writeHead(200,{'Content-Type':'text/html'}).end('<!doctype html><style>body{margin:0}canvas{display:block}</style><script src="/vendor/three.min.js"></script><script src="/src/glb-loader.js"></script>');return}
 if(!(p.startsWith(prefix)||['/vendor/three.min.js','/src/glb-loader.js'].includes(p))||p.split('/').some(s=>s==='..'||s==='source')||p.includes('\\')){res.writeHead(404).end();return}
 const file=path.resolve(game,'.'+p),rel=path.relative(game,file);if(rel.startsWith('..')||path.isAbsolute(rel)||!fs.existsSync(file)||!fs.statSync(file).isFile()){res.writeHead(404).end();return}
 const mime={'.html':'text/html; charset=utf-8','.js':'text/javascript','.png':'image/png','.jpg':'image/jpeg','.json':'application/json','.glb':'model/gltf-binary'};res.writeHead(200,{'Content-Type':mime[path.extname(file)]||'application/octet-stream'});fs.createReadStream(file).pipe(res);
});
(async()=>{
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));let browser,page;const errors=[];fs.writeFileSync(path.join(run,'browser-validation.json'),JSON.stringify({allPassed:false,status:'running'}));
 try{
  browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true,args:['--use-angle=swiftshader','--enable-unsafe-swiftshader']});page=await browser.newPage({viewport:{width:1450,height:1000},deviceScaleFactor:1});page.on('pageerror',e=>errors.push(e.message));const base='http://127.0.0.1:'+server.address().port;
  await page.goto(base+prefix+'gallery.html');assert.equal(await page.locator('#count').innerText(),'64개');await page.selectOption('#phase','4');assert.equal(await page.locator('#count').innerText(),'10개');await page.selectOption('#group','sky');assert.equal(await page.locator('#count').innerText(),'2개');await page.selectOption('#group','');await page.fill('#q','알리예프');assert.equal(await page.locator('#count').innerText(),'1개');await page.fill('#q','');await page.selectOption('#phase','');await page.selectOption('#group','her');assert.equal(await page.locator('#count').innerText(),'14개');await page.selectOption('#group','');
  await page.screenshot({path:path.join(run,'gallery.png')});
  await page.goto(base+prefix+'door-review.html');assert.equal(await page.locator('#count').innerText(),'52개');await page.fill('#q','타지마할');assert.equal(await page.locator('#count').innerText(),'1개');await page.fill('#q','');await page.goto(base+prefix+'gallery.html');
  await page.locator('article[data-name*="SKY-23"] a.view').click();await page.waitForFunction(()=>document.querySelector('#hint').textContent.includes('드래그'));assert((await page.locator('#title').innerText()).includes('CCTV'));await page.locator('#close').click();
  let modalCount=0;
  for(const group of['sky','twr','cul','her','inf']){
   const subset=rows.filter(r=>r.candidateId.toLowerCase().startsWith(group+'-'));await page.goto(base+prefix+group+'-gallery.html');
   for(const r of subset){await page.locator('[data-view="'+r.assetId+'"]').click();await page.waitForFunction(()=>document.querySelector('#hint').textContent.includes('드래그'));
    if(r.phase===4)await page.locator('#canvas').screenshot({path:path.join(run,r.candidateId+'-modal.png')});await page.locator('#close').click();modalCount++;}
  }
  const renders=[];await page.goto(base+'/synthetic-viewer');
  for(const row of rows){
   const stats=await page.evaluate(async url=>{
    const parsed=await EduGLBLoader.load(url),scene=new THREE.Scene();scene.background=new THREE.Color(0xf0ede4);scene.add(new THREE.HemisphereLight(0xffffff,0xa8a38d,1));const light=new THREE.DirectionalLight(0xffffff,.65);light.position.set(-5,9,7);scene.add(light);
    const box=new THREE.Box3().setFromObject(parsed.scene),centre=box.getCenter(new THREE.Vector3()),size=box.getSize(new THREE.Vector3());parsed.scene.position.sub(centre);const holder=new THREE.Group();holder.scale.setScalar(1.8/Math.max(size.x,size.y,size.z));holder.add(parsed.scene);scene.add(holder);
    const camera=new THREE.OrthographicCamera(-1.16,1.16,1.16,-1.16,.01,100);camera.position.set(-3,1.5,4);camera.lookAt(0,0,0);const renderer=new THREE.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});renderer.outputEncoding=THREE.sRGBEncoding;renderer.setSize(640,640);document.body.replaceChildren(renderer.domElement);renderer.render(scene,camera);
    window.focusEntry=(entry)=>{const target=new THREE.Vector3(...entry.doorCentre).sub(centre).multiplyScalar(holder.scale.x),radius=2.5*holder.scale.x;camera.left=-radius;camera.right=radius;camera.top=radius;camera.bottom=-radius;camera.position.copy(target).add(new THREE.Vector3(-3,1.5,5));camera.lookAt(target);camera.updateProjectionMatrix();renderer.render(scene,camera)};window.cleanup=()=>{for(const m of parsed.meshes){m.geometry.dispose();m.material.dispose()}renderer.dispose();renderer.forceContextLoss()};return{triangles:renderer.info.render.triangles,drawCalls:renderer.info.render.calls,opaque:parsed.meshes.every(m=>m.material.depthTest&&m.material.depthWrite&&!m.material.transparent)};
   },prefix+row.glb);assert.equal(stats.triangles,row.triangles);assert(stats.opaque);await page.locator('canvas').screenshot({path:path.join(out,row.candidateId,'game-render.png')});if(row.entryDesign){await page.evaluate(e=>focusEntry(e),row.entryDesign);await page.locator('canvas').screenshot({path:path.join(out,row.candidateId,'entry-game-render.png')});}await page.evaluate(()=>cleanup());renders.push({id:row.candidateId,...stats});
  }
  const entryChecks=[],exhibits=[];
  for(const [filename,models,interiors]of [['phase2-entry-preview.html',31,24],['phase3-entry-preview.html',23,18],['phase4-entry-preview.html',10,10]]){
   await page.goto(base+prefix+filename);await page.waitForFunction(()=>window.EduEntryLesson&&window.EduWorldView);
   const exhibit=await page.evaluate(()=>({models:EduEntryLesson.assets.length,interiors:EduEntryLesson.interiors.bindings.length}));assert.equal(exhibit.models,models);assert.equal(exhibit.interiors,interiors);exhibits.push(exhibit);
   await page.evaluate(()=>{const update=EduWorldView.prototype.update;EduWorldView.prototype.update=function(state){if(state.actor?.id==='entry-preview'){window.__state=state;window.__view=this}return update.call(this,state)}});
   for(const binding of await page.evaluate(()=>EduEntryLesson.interiors.bindings)){
    await page.evaluate(()=>window.__state=null);await page.locator('[data-entry-edit="asset"]').selectOption(binding.instanceId);await page.locator('[data-entry-edit="preview"]').click();await page.locator('dialog [data-entry="action"]').click();await page.waitForFunction(id=>window.__state?.run.players[0].spaceId==='interior:'+id,binding.instanceId);assert(await page.evaluate(id=>__view.interiorView.cache.has(id),binding.profileId));
    await page.locator('dialog [data-entry="return"]').click();await page.locator('dialog [data-entry="action"]').click();await page.waitForFunction(()=>__state.run.players[0].spaceId==='outdoor');await page.locator('dialog [data-local="close"]').click();entryChecks.push(filename+':'+binding.instanceId);
   }
  }
  assert.equal(entryChecks.length,52);
  await page.goto(base+prefix+'phase2-entry-preview.html');await page.waitForFunction(()=>window.EduEntryLesson&&window.EduWorldView);
  await page.evaluate(()=>{const update=EduWorldView.prototype.update;EduWorldView.prototype.update=function(state){if(state.actor?.id==='entry-preview'){window.__state=state;window.__view=this}return update.call(this,state)}});
  await page.locator('[data-entry-edit="asset"]').selectOption('landmark-6');await page.locator('[data-entry-edit="preview"]').click();await page.locator('dialog canvas').focus();await page.keyboard.down('KeyS');try{await page.waitForFunction(()=>EduSpaces.walkLocation(__state.run.lesson,EduLessons.worldFor(__state.run.lesson),__state.run.players[0])?.includes('마루'),{},{timeout:12000})}finally{await page.keyboard.up('KeyS')}
  await page.waitForFunction(()=>__view.walkRoofFocus==='landmark-6');const deckY=await page.evaluate(()=>__state.run.players[0].y);await page.screenshot({path:path.join(run,'pavilion-still-walkable.png')});
  await page.keyboard.down('KeyW');try{await page.waitForFunction(()=>{const l=__state.run.lesson,a=__state.run.players[0];return Math.abs(a.y-EduMap.heightAt(EduLessons.worldFor(l),a.x,a.z))<.01},{},{timeout:12000})}finally{await page.keyboard.up('KeyW')}
  await page.waitForFunction(()=>__view.walkRoofFocus===null);await page.locator('dialog [data-local="close"]').click();assert.deepEqual(errors,[]);
  const result={allPassed:true,galleryModels:64,newModelFilter:10,skyPhase4Filter:2,modalModels:modalCount,renders,exhibits,doorReviewModels:52,entryChecks,priorPavilionStairs:{ascended:true,descended:true,deckY,roofRestored:true},limitations:'Synthetic local browser; not a physical classroom/device or full upper-floor simulation test'};fs.writeFileSync(path.join(run,'browser-validation.json'),JSON.stringify(result,null,2));console.log(JSON.stringify({...result,renders:renders.length,entryChecks:entryChecks.length}));
 }catch(error){fs.writeFileSync(path.join(run,'browser-validation.json'),JSON.stringify({allPassed:false,error:error.message},null,2));try{await page.screenshot({path:path.join(run,'failure.png')})}catch{}throw error;}
 finally{if(browser)await browser.close();server.closeAllConnections();await new Promise(resolve=>server.close(resolve))}
})().catch(e=>{console.error(e.stack);process.exitCode=1});
