const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('C:/Users/oswtv/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const out = path.join(__dirname, 'codex-review');
fs.mkdirSync(out, {recursive:true});
const label = process.argv[2] || 'before';
(async()=>{
 const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 const results=[];
 try {
  for(const [width,height] of [[320,740],[360,800],[390,844],[640,400],[768,400],[768,1024],[1024,768],[1280,800],[1440,900],[1600,1000],[1920,1080]]){
   const page=await browser.newPage({viewport:{width,height},reducedMotion:'reduce'});
   await page.route('**/*',route=>{const u=new URL(route.request().url());return u.hostname==='127.0.0.1'?route.continue():route.abort();});
   await page.goto('http://127.0.0.1:8802/');
   const layout=await page.evaluate(()=>{
    const rect=e=>{const r=e.getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height,right:r.right,bottom:r.bottom}};
    const hits=(a,b)=>a.x<b.right&&a.right>b.x&&a.y<b.bottom&&a.bottom>b.y;
    const title=document.getElementById('hero-title'),lines=new Map();
    const walker=document.createTreeWalker(title,NodeFilter.SHOW_TEXT);
    while(walker.nextNode()){const t=walker.currentNode;for(let i=0;i<t.length;i++){const range=document.createRange();range.setStart(t,i);range.setEnd(t,i+1);const r=range.getBoundingClientRect(),key=Math.round(r.y);lines.set(key,(lines.get(key)||'')+t.data[i]);}}
    const tr=rect(title),brand=rect(document.querySelector('.brand')),actions=rect(document.querySelector('.header-actions'));
    return {width:innerWidth,scrollWidth:document.scrollingElement.scrollWidth,lines:[...lines.values()],headerOverlap:hits(brand,actions),titleCardOverlaps:[...document.querySelectorAll('.hero-card')].filter(e=>e.getBoundingClientRect().width&&hits(tr,rect(e))).map(e=>e.className),overflow:[...document.querySelectorAll('body *')].filter(e=>{const r=e.getBoundingClientRect();return r.width&&r.right>innerWidth+1}).slice(0,8).map(e=>e.className)};
   });
   results.push({viewport:[width,height],...layout});
   if([320,390,1600].includes(width))await page.screenshot({path:path.join(out,`${label}-${width}x${height}.png`)});
   if([320,390,768,1440].includes(width)){
    for(const id of ['class','assign','activity','growth']){
     await page.locator('#tab-'+id).click();
     results.push({tab:id,viewport:[width,height],...await page.evaluate(()=>({width:innerWidth,scrollWidth:document.scrollingElement.scrollWidth,overflow:[...document.querySelectorAll('body *')].filter(e=>{const r=e.getBoundingClientRect();return r.width&&r.right>innerWidth+1}).slice(0,8).map(e=>e.className)}))});
    }
   }
   if(width===390){await page.locator('.menu-toggle').click();await page.locator('#mobile-menu a[href="#guide"]').click();await page.waitForTimeout(700);results.push({anchor:'mobile-guide',...await page.evaluate(()=>({headingTop:document.querySelector('#guide h2').getBoundingClientRect().top,headerBottom:document.getElementById('site-header').getBoundingClientRect().bottom}))});}
   if(width===1440){for(const id of ['features','flow','guide']){await page.locator(`.main-nav a[href="#${id}"]`).click();await page.waitForTimeout(700);results.push({anchor:id,...await page.evaluate(id=>({headingTop:document.querySelector('#'+id+' h2').getBoundingClientRect().top,headerBottom:document.getElementById('site-header').getBoundingClientRect().bottom}),id)});}}
   await page.close();
  }
 } finally {await browser.close();}
 fs.writeFileSync(path.join(out,label+'-geometry.json'),JSON.stringify(results,null,2));
 if(label==='after'){
  const failed=results.filter(r=>(r.scrollWidth&&r.scrollWidth>r.width+1)||r.headerOverlap||r.titleCardOverlaps?.length||(r.lines&&r.lines.some(line=>line.trim().length<4))||(r.lines&&r.width>=768&&r.lines.length!==2)||(r.anchor&&r.headingTop<r.headerBottom));
  console.log(JSON.stringify({checks:results.length,failures:failed},null,2));
  if(failed.length)process.exitCode=1;
 }else console.log(JSON.stringify(results,null,2));
})().catch(e=>{console.error(e);process.exitCode=1;});
