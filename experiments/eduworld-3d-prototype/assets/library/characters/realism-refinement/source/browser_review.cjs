'use strict';
// Short-lived synthetic browser check. No accounts, persistent server or DB.
const fs=require('node:fs'),path=require('node:path'),http=require('node:http'),assert=require('node:assert/strict');
const {chromium}=require('C:/Users/oswtv/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const out=path.resolve(__dirname,'..'),game=path.resolve(out,'../../../..');
const manifest=JSON.parse(fs.readFileSync(path.join(out,'manifest.json'),'utf8'));
const prefix='/assets/library/characters/realism-refinement/';
const viewer='<!doctype html><meta charset="utf-8"><style>body{margin:0;background:#f2efe7}canvas{display:block}</style><script src="/vendor/three.min.js"></script><script src="/src/glb-loader.js"></script>';
const server=http.createServer((req,res)=>{
 let pathname;try{pathname=decodeURIComponent(new URL(req.url,'http://127.0.0.1').pathname)}catch{res.writeHead(400).end();return}
 if(pathname==='/synthetic-viewer'){res.writeHead(200,{'Content-Type':'text/html'}).end(viewer);return}
 const allowed=pathname.startsWith('/assets/library/characters/')||pathname.startsWith('/assets/library/animals/')||['/vendor/three.min.js','/src/glb-loader.js'].includes(pathname);
 if(!allowed||pathname.split('/').some(s=>s==='..'||s==='source')||pathname.includes('\\')){res.writeHead(404).end();return}
 const file=path.resolve(game,'.'+pathname),relative=path.relative(game,file);
 if(relative.startsWith('..')||path.isAbsolute(relative)||!fs.existsSync(file)||!fs.statSync(file).isFile()){res.writeHead(404).end();return}
 const mime={'.html':'text/html; charset=utf-8','.js':'text/javascript','.png':'image/png','.jpg':'image/jpeg','.glb':'model/gltf-binary','.json':'application/json','.md':'text/plain'};
 res.writeHead(200,{'Content-Type':mime[path.extname(file)]||'application/octet-stream'});fs.createReadStream(file).pipe(res);
});
(async()=>{
 await new Promise(r=>server.listen(0,'127.0.0.1',r));const base='http://127.0.0.1:'+server.address().port;
 let browser;
 try{
  browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true,args:['--use-angle=swiftshader','--enable-unsafe-swiftshader']});
  const page=await browser.newPage({viewport:{width:1450,height:1050},deviceScaleFactor:1});const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto(base+prefix+'gallery.html');assert.equal(await page.locator('#count').textContent(),'448개');
  await page.selectOption('#g','animals');assert.equal(await page.locator('#count').textContent(),'172개');
  await page.fill('#q','코끼리');assert.equal(await page.locator('#count').textContent(),'1개');
  await page.waitForFunction(()=>[...document.images].every(im=>im.complete&&im.naturalWidth>0));
  assert.equal(await page.locator('article figure').count(),3);await page.screenshot({path:path.join(out,'browser-gallery.png'),fullPage:true});
  await page.fill('#q','');await page.selectOption('#g','characters');assert.equal(await page.locator('#count').textContent(),'276개');
  await page.locator('#next').click();assert.equal(await page.locator('#page').textContent(),'2 / 12');
  await page.goto(base+prefix+'stance-gallery.html');assert.equal(await page.locator('#count').textContent(),'57개');
  await page.fill('#q','염소');assert.equal(await page.locator('#count').textContent(),'2개');
  await page.waitForFunction(()=>[...document.images].every(im=>im.complete&&im.naturalWidth>0));
  await page.screenshot({path:path.join(out,'browser-stance-gallery.png'),fullPage:true});
  await page.goto(base+prefix+'face-gallery.html');assert.equal(await page.locator('#count').textContent(),'172개');
  await page.fill('#q','ew3d-a160-rabbit-001-v1');assert.equal(await page.locator('#count').textContent(),'1개');
  await page.selectOption('#view','side');await page.waitForFunction(()=>[...document.images].every(im=>im.complete&&im.naturalWidth>0));
  await page.selectOption('#view','face');await page.waitForFunction(()=>[...document.images].every(im=>im.complete&&im.naturalWidth>0));
  await page.screenshot({path:path.join(out,'browser-face-gallery.png'),fullPage:true});
  const selected=[manifest.assets[0],...manifest.assets.filter(r=>r.groupKind==='characters'&&r.assetId.includes('c132-')&&r.variant===1&&[1,7,127].includes(r.number)),...manifest.assets.filter(r=>r.groupKind==='animals'&&r.assetId.includes('a160-')&&[3,5,9,10,11,12,22,25,37,39,40,41,42,48,57,58,61,75,90,93,97,102,105,125,126,133,136,137,143,147,157].includes(r.number))];
  const renderDir=path.join(out,'game-renders');fs.mkdirSync(renderDir,{recursive:true});const renders=[];
  await page.setViewportSize({width:512,height:512});await page.goto(base+'/synthetic-viewer');
  for(const row of selected){
   const stats=await page.evaluate(async url=>{
    const scene=new THREE.Scene();scene.background=new THREE.Color(0xf2efe7);
    scene.add(new THREE.HemisphereLight(0xffffff,0x8c8a7b,.95));const light=new THREE.DirectionalLight(0xffffff,.8);light.position.set(-3,6,5);scene.add(light);
    const result=await EduGLBLoader.load(url),box=new THREE.Box3().setFromObject(result.scene),size=box.getSize(new THREE.Vector3()),centre=box.getCenter(new THREE.Vector3());
    result.scene.position.sub(centre);result.scene.scale.setScalar(1.8/Math.max(size.x,size.y,size.z));result.scene.position.multiplyScalar(1.8/Math.max(size.x,size.y,size.z));scene.add(result.scene);
    const camera=new THREE.OrthographicCamera(-1.18,1.18,1.18,-1.18,.01,100);camera.position.set(-3,1.8,4);camera.lookAt(0,0,0);
    const renderer=new THREE.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});renderer.setSize(512,512);renderer.outputEncoding=THREE.sRGBEncoding;document.body.replaceChildren(renderer.domElement);renderer.render(scene,camera);
    const stats={triangles:renderer.info.render.triangles,drawCalls:renderer.info.render.calls,opaque:result.meshes.every(m=>m.material.depthTest&&m.material.depthWrite&&!m.material.transparent)};
    window.cleanup=()=>{for(const m of result.meshes){m.geometry.dispose();m.material.dispose()}renderer.dispose();renderer.forceContextLoss()};return stats;
   },'/'+row.libraryPath);
   assert.equal(stats.triangles,row.triangles);assert(stats.opaque,row.assetId+' pale/dark depth order');
   const file=row.assetId+'.png';await page.screenshot({path:path.join(renderDir,file)});await page.evaluate(()=>window.cleanup());renders.push({assetId:row.assetId,koreanName:row.koreanName,path:'game-renders/'+file,...stats});
  }
  assert.deepEqual(errors,[]);fs.writeFileSync(path.join(out,'browser-validation.json'),JSON.stringify({allPassed:true,galleryCounts:[448,276,172],stanceGalleryCount:57,faceGalleryCount:172,faceViews:['side','face'],searchAndPagination:true,loadedBeforeAfterAndSide:true,renders,limitations:'Synthetic headless Chrome and game THREE/GLB parser; not a full classroom gameplay or device performance test.'},null,2)+'\n');
  console.log(JSON.stringify({allPassed:true,gallery:true,actualGameRendererSamples:renders.length}));
 }finally{if(browser)await browser.close();server.closeAllConnections();await new Promise(r=>server.close(r))}
})().catch(e=>{console.error(e.stack);process.exitCode=1});
