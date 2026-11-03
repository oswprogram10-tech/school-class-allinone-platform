'use strict';
// Temporary loopback-only preview, with synthetic browser input and no data store.
const http=require('node:http'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('C:/Users/oswtv/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const folder=path.resolve(__dirname),animals=path.resolve(folder,'../..'),prefix='/animals/';
const server=http.createServer((req,res)=>{
 let p;try{p=decodeURIComponent(new URL(req.url,'http://127.0.0.1').pathname)}catch{res.writeHead(400).end();return}
 if(!p.startsWith(prefix)||p.includes('\\')||p.split('/').some(x=>x==='..'||x==='source')||!/\.(html|png|jpg)$/.test(p)){res.writeHead(404).end();return}
 const file=path.resolve(animals,p.slice(prefix.length)),rel=path.relative(animals,file);
 if(rel.startsWith('..')||path.isAbsolute(rel)||!fs.existsSync(file)){res.writeHead(404).end();return}
 const mime={'.html':'text/html; charset=utf-8','.png':'image/png','.jpg':'image/jpeg'};res.writeHead(200,{'Content-Type':mime[path.extname(file)]});fs.createReadStream(file).pipe(res);
});
(async()=>{
 let browser;await new Promise(r=>server.listen(0,'127.0.0.1',r));
 try{
  browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
  const page=await browser.newPage({viewport:{width:1420,height:980}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto(`http://127.0.0.1:${server.address().port}/animals/research/face-deformation-plan-2026-10-27/index.html`);
  assert.equal(await page.locator('#count').textContent(),'172개');
  await page.selectOption('#kind',{label:'기존 모델'});assert.equal(await page.locator('#count').textContent(),'12개');
  await page.selectOption('#kind','all');await page.selectOption('#group',{label:'해양 포유동물'});assert.equal(await page.locator('#count').textContent(),'8개');
  await page.selectOption('#group','all');await page.fill('#q','ew3d-a160-axolotl-001-v1');assert.equal(await page.locator('#count').textContent(),'1개');
  await page.waitForFunction(()=>{const img=document.querySelector('tbody img');return img&&img.complete&&img.naturalWidth>0});
  assert((await page.locator('tbody').innerText()).includes('아홀로틀'));assert.deepEqual(errors,[]);
  await page.fill('#q','');await page.screenshot({path:path.join(folder,'browser-preview.png')});
  console.log(JSON.stringify({passed:true,counts:[172,12,8,1],previewImageLoaded:true,browserErrors:0}));
 }finally{if(browser)await browser.close();server.closeAllConnections();await new Promise(r=>server.close(r))}
})().catch(e=>{console.error(e.stack);process.exitCode=1});
