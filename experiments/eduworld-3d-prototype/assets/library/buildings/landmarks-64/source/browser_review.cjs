'use strict';
const fs=require('node:fs'),path=require('node:path'),http=require('node:http'),assert=require('node:assert/strict');
const {chromium}=require('C:/Users/oswtv/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const entranceReview=process.argv.includes('--entrances');
const out=path.resolve(__dirname,'..'),game=path.resolve(out,'../../../..'),run=path.resolve(game,'../../.mece/runs/'+(entranceReview?'EW-LANDMARK-ENTRANCES-20261027':'EW-LANDMARK-PILOT-20261027'));
const manifest=JSON.parse(fs.readFileSync(path.join(out,'manifest.json'),'utf8')),prefix='/assets/library/buildings/landmarks-64/';
const server=http.createServer((req,res)=>{
 let pathname;try{pathname=decodeURIComponent(new URL(req.url,'http://127.0.0.1').pathname)}catch{res.writeHead(400).end();return}
 if(pathname==='/synthetic-viewer'){res.writeHead(200,{'Content-Type':'text/html'}).end('<!doctype html><meta charset="utf-8"><style>body{margin:0}canvas{display:block}</style><script src="/vendor/three.min.js"></script><script src="/src/glb-loader.js"></script>');return}
 if(!(pathname.startsWith(prefix)||['/vendor/three.min.js','/src/glb-loader.js'].includes(pathname))||pathname.split('/').some(s=>s==='..'||s==='source')||pathname.includes('\\')){res.writeHead(404).end();return}
 const file=path.resolve(game,'.'+pathname),relative=path.relative(game,file);
 if(relative.startsWith('..')||path.isAbsolute(relative)||!fs.existsSync(file)||!fs.statSync(file).isFile()){res.writeHead(404).end();return}
 const mime={'.html':'text/html; charset=utf-8','.js':'text/javascript','.png':'image/png','.jpg':'image/jpeg','.glb':'model/gltf-binary','.json':'application/json','.md':'text/plain'};
 res.writeHead(200,{'Content-Type':mime[path.extname(file)]||'application/octet-stream'});fs.createReadStream(file).pipe(res);
});
(async()=>{
 await new Promise(r=>server.listen(0,'127.0.0.1',r));let browser,page;const errors=[],renders=[];
 fs.writeFileSync(path.join(run,'browser-validation.json'),JSON.stringify({allPassed:false,status:'running'}));
 try{
  browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true,args:['--use-angle=swiftshader','--enable-unsafe-swiftshader']});
  page=await browser.newPage({viewport:{width:1450,height:1000},deviceScaleFactor:1});page.on('pageerror',e=>errors.push(e.message));const base='http://127.0.0.1:'+server.address().port;
  await page.goto(base+prefix+'gallery.html');assert.equal(await page.locator('#count').textContent(),'8개');
  await page.waitForFunction(()=>[...document.images].every(im=>im.complete&&im.naturalWidth>0));
  await page.fill('#q','숭례문');assert.equal(await page.locator('#count').textContent(),'1개');assert.equal(await page.locator('article:visible').count(),1);await page.fill('#q','');
  for(const r of manifest.assets){
   await page.locator('[data-view="'+r.assetId+'"]').click();await page.waitForFunction(()=>document.querySelector('#hint').textContent.includes('드래그'));
   await page.screenshot({path:path.join(run,r.candidateId+'-gallery-3d.png')});await page.locator('#close').click();
  }
  await page.screenshot({path:path.join(run,'gallery.png'),fullPage:true});
  await page.goto(base+'/synthetic-viewer');
  for(const row of manifest.assets){
   const stats=await page.evaluate(async url=>{
    const result=await EduGLBLoader.load(url),scene=new THREE.Scene();scene.background=new THREE.Color(0xf0ede4);scene.add(new THREE.HemisphereLight(0xffffff,0xa8a38d,1));const light=new THREE.DirectionalLight(0xffffff,.65);light.position.set(-5,9,7);scene.add(light);
    const bounds=new THREE.Box3().setFromObject(result.scene),size=bounds.getSize(new THREE.Vector3()),centre=bounds.getCenter(new THREE.Vector3());
    result.scene.position.sub(centre);const holder=new THREE.Group();holder.scale.setScalar(1.8/Math.max(size.x,size.y,size.z));holder.add(result.scene);scene.add(holder);
    const camera=new THREE.OrthographicCamera(-1.16,1.16,1.16,-1.16,.01,100);camera.position.set(-3,1.4,4);camera.lookAt(0,0,0);
    const renderer=new THREE.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});renderer.setSize(720,720);renderer.outputEncoding=THREE.sRGBEncoding;document.body.replaceChildren(renderer.domElement);renderer.render(scene,camera);
    window.cleanup=()=>{for(const m of result.meshes){m.geometry.dispose();m.material.dispose()}renderer.dispose();renderer.forceContextLoss()};return{triangles:renderer.info.render.triangles,drawCalls:renderer.info.render.calls,opaque:result.meshes.every(m=>m.material.depthTest&&m.material.depthWrite&&!m.material.transparent)};
   },prefix+row.glb);
   assert.equal(stats.triangles,row.triangles);assert(stats.opaque);await page.locator('canvas').screenshot({path:path.join(out,row.candidateId,'game-render.png')});await page.evaluate(()=>cleanup());renders.push({candidateId:row.candidateId,...stats});
  }
  // Reuse a renderer and cached geometry, including a sync so CPU-only submit
  // time cannot be mistaken for completed GPU/SwiftShader work.
  await page.goto(base+'/synthetic-viewer');const performanceResult=await page.evaluate(async urls=>{
   const renderer=new THREE.WebGLRenderer({antialias:true});renderer.setSize(1280,720);renderer.outputEncoding=THREE.sRGBEncoding;document.body.replaceChildren(renderer.domElement);
   const scene=new THREE.Scene();scene.background=new THREE.Color(0xf0ede4);scene.add(new THREE.HemisphereLight(0xffffff,0xb7b09b,1));const key=new THREE.DirectionalLight(0xffffff,.65);key.position.set(-5,9,7);scene.add(key);
   const camera=new THREE.OrthographicCamera(-100,100,56.25,-56.25,.1,500);camera.position.set(0,85,130);camera.lookAt(0,10,0);
   const t0=performance.now(),models=[];for(const url of urls)models.push(await EduGLBLoader.load(url));const loadMs=performance.now()-t0;
   const times=[],gl=renderer.getContext();let group=new THREE.Group();scene.add(group);
   for(const count of[0,1,8,16]){
    scene.remove(group);group=new THREE.Group();scene.add(group);
    for(let i=0;i<count;i++){const model=models[i%8].scene.clone(true);model.position.set((i%4-1.5)*39,0,(Math.floor(i/4)-1.5)*28);group.add(model)}
    for(let i=0;i<5;i++){renderer.render(scene,camera);gl.finish()}
    const samples=[];for(let i=0;i<24;i++){const start=performance.now();renderer.render(scene,camera);gl.finish();samples.push(performance.now()-start);await new Promise(requestAnimationFrame)}
    samples.sort((a,b)=>a-b);times.push({models:count,completedRenderMedianMs:samples[12],completedRenderP95Ms:samples[22],triangles:renderer.info.render.triangles,drawCalls:renderer.info.render.calls});
   }
   const memory={...renderer.info.memory};for(const model of models)for(const mesh of model.meshes){mesh.geometry.dispose();mesh.material.dispose()}renderer.dispose();renderer.forceContextLoss();
   return{load8Ms:loadMs,memory,scenarios:times,viewport:'1280x720',geometrySharing:true,environment:'headless Chrome / SwiftShader synthetic scene; completed render timings, not classroom FPS or memory-in-bytes'};
  },manifest.assets.map(r=>prefix+r.glb));
  await page.goto(base+prefix+'entry-preview.html');await page.waitForFunction(()=>window.EduEntryLesson&&window.EduSpaces&&window.EduAssets);
  const exhibit=await page.evaluate(()=>{const l=EduEntryLesson;return{models:l.assets.length,bindings:l.interiors.bindings.length,catalogueLoaded:l.assets.every(a=>!!EduAssets.get(a.assetId)),profiles:l.assets.map(a=>({id:a.id,profile:EduSpaces.profileForAsset(a.assetId)?.id||null}))}});
  assert.equal(exhibit.models,8);assert.equal(exhibit.bindings,5);assert(exhibit.catalogueLoaded);await page.screenshot({path:path.join(run,'entry-preview.png'),fullPage:true});
  await page.evaluate(()=>{const update=EduWorldView.prototype.update;EduWorldView.prototype.update=function(state){if(state.actor?.id==='entry-preview'){window.__localState=state;window.__localView=this}return update.call(this,state)}});
  const entryChecks=[];
  for(const binding of await page.evaluate(()=>EduEntryLesson.interiors.bindings)){
   await page.evaluate(()=>window.__localState=null);
   await page.locator('[data-entry-edit="asset"]').selectOption(binding.instanceId);await page.locator('[data-entry-edit="preview"]').click();
   await page.locator('dialog [data-entry="action"]').click();
   await page.waitForFunction(id=>window.__localState?.run.players[0].spaceId==='interior:'+id,binding.instanceId);
   assert(await page.evaluate(profile=>window.__localView.interiorView.cache.has(profile),binding.profileId));
   if(!entryChecks.length)await page.screenshot({path:path.join(run,'inside-office.png')});
   if(binding.profileId==='shared-culture')await page.screenshot({path:path.join(run,'inside-culture.png')});
   await page.locator('dialog [data-entry="return"]').click();await page.locator('dialog [data-entry="action"]').click();
   await page.waitForFunction(()=>window.__localState.run.players[0].spaceId==='outdoor');await page.locator('dialog [data-local="close"]').click();
   entryChecks.push({instanceId:binding.instanceId,profileId:binding.profileId,entered:true,loadedInterior:true,exited:true});
  }
  let stairCheck=null;
  if(entranceReview){
   await page.locator('[data-entry-edit="asset"]').selectOption('landmark-6');await page.locator('[data-entry-edit="preview"]').click();
   await page.locator('dialog canvas').focus();await page.keyboard.down('KeyS');
   try{await page.waitForFunction(()=>{const l=__localState.run.lesson,a=__localState.run.players[0];return EduSpaces.walkLocation(l,EduLessons.worldFor(l),a)?.includes('마루')},{},{timeout:10000})}finally{await page.keyboard.up('KeyS')}
   await page.keyboard.down('KeyS');try{await page.waitForFunction(()=>{const l=__localState.run.lesson,a=__localState.run.players[0],asset=l.assets.find(x=>x.id==='landmark-6'),spec=EduAssets.get(asset.assetId);return EduSpaces.local(asset,a).z<spec.walkSurface.deck.maxZ-1.8},{},{timeout:5000})}finally{await page.keyboard.up('KeyS')}
   await page.waitForFunction(()=>__localView.walkRoofFocus==='landmark-6'&&__localView.walkRoofBatches.some(b=>b.item.count===0));
   await page.screenshot({path:path.join(run,'pavilion-on-deck.png')});
   const top=await page.evaluate(()=>({...__localState.run.players[0],renderY:__localView.positions.get('entry-preview').y}));
   await page.evaluate(()=>{window.__roofOriginal=__localView.lesson;const lesson=JSON.parse(JSON.stringify(__roofOriginal)),original=lesson.assets.find(a=>a.id==='landmark-6');lesson.assets.push({...original,id:'pavilion-roof-copy',x:original.x+30});__localView.build(lesson,__localState.run.hash)});
   await page.waitForFunction(()=>__localView.walkRoofBatches.some(b=>b.matrices.length===2&&b.item.count===1));
   await page.evaluate(()=>__localView.build(__roofOriginal,__localState.run.hash));
   await page.keyboard.down('KeyA');await page.waitForTimeout(2200);await page.keyboard.up('KeyA');
   const edge=await page.evaluate(()=>{const l=__localState.run.lesson,a=__localState.run.players[0],asset=l.assets.find(x=>x.id==='landmark-6');return{height:a.y,local:EduSpaces.local(asset,a),deck:EduAssets.get(asset.assetId).walkSurface.deck}});
   assert(Math.abs(edge.height-top.y)<.001);assert(edge.local.x<=edge.deck.maxX-.35+.001);
   await page.keyboard.down('KeyD');try{await page.waitForFunction(()=>{const l=__localState.run.lesson,a=__localState.run.players[0],asset=l.assets.find(x=>x.id==='landmark-6');return EduSpaces.local(asset,a).x<.30},{},{timeout:6000,polling:20})}finally{await page.keyboard.up('KeyD')}
   await page.keyboard.down('KeyW');try{await page.waitForFunction(()=>{const l=__localState.run.lesson,a=__localState.run.players[0];return Math.abs(a.y-EduMap.heightAt(EduLessons.worldFor(l),a.x,a.z))<.01},{},{timeout:10000})}finally{await page.keyboard.up('KeyW')}
   await page.waitForFunction(()=>__localView.walkRoofFocus===null&&__localView.walkRoofBatches.every(b=>b.item.count===b.matrices.length));
   await page.screenshot({path:path.join(run,'pavilion-back-on-ground.png')});
   const bottom=await page.evaluate(()=>({...__localState.run.players[0]}));stairCheck={enteredByKeyboard:true,deckY:top.y,renderY:top.renderY,groundY:bottom.y,edgeBlocked:true,roofHiddenOnlyForActiveInstance:true,roofRestored:true,spaceId:bottom.spaceId};
   assert.equal(bottom.spaceId,'outdoor');assert(top.y-bottom.y>3.4);await page.locator('dialog [data-local="close"]').click();
  }
  assert.deepEqual(errors,[]);const result={allPassed:true,galleryModels:8,search:true,modalModels:8,actualGameRenders:renders,performance:performanceResult,exhibit,entryChecks,stairCheck,limitations:'Synthetic local browser; real classroom hardware and general multi-storey physics not tested.'};
  fs.writeFileSync(path.join(run,'browser-validation.json'),JSON.stringify(result,null,2));console.log(JSON.stringify({allPassed:true,models:8,exhibit,performance:performanceResult}));
 }catch(error){
  let detail=null;try{detail=await page.evaluate(()=>{const l=window.__localState?.run.lesson,a=window.__localState?.run.players[0],asset=l?.assets.find(x=>x.id==='landmark-6');return{actor:a,local:asset&&EduSpaces.local(asset,a),roof:window.__localView?.walkRoofFocus}});await page.screenshot({path:path.join(run,'browser-failure.png')})}catch{}
  const failure={allPassed:false,error:error.message,detail};fs.writeFileSync(path.join(run,'browser-validation.json'),JSON.stringify(failure,null,2));throw error;
 }finally{if(browser)await browser.close();server.closeAllConnections();await new Promise(r=>server.close(r))}
})().catch(e=>{console.error(e.stack);process.exitCode=1});
