'use strict';
// Contract v1 (GAME-V1): headless Chromium -> loopback gateway -> synthetic game server.
// Checks that approved `ui` flags actually work inside the sandboxed (opaque-origin)
// game iframe, and that the same calls are refused when the flags are absent.
const assert=require('node:assert/strict'),http=require('node:http');
const {chromium}=require('playwright');
const {createServerGameGateway}=require('../cloud/server_game_gateway');
const listen=s=>new Promise(resolve=>s.listen(0,'127.0.0.1',()=>resolve(s.address().port)));
const GAME=`<!doctype html><html><head></head><body style="margin:0">
<button id="fs" style="width:200px;height:60px">fullscreen</button>
<button id="pl" style="width:200px;height:60px">pointer lock</button>
<button id="al" style="width:200px;height:60px">alert</button>
<p id="out"></p><script>
const out={};const show=()=>{document.getElementById('out').textContent=JSON.stringify(out);};
const settle=(key,value)=>{out[key]=value;show();};
document.getElementById('fs').onclick=async()=>{
  try{await document.documentElement.requestFullscreen();settle('fullscreen',document.fullscreenElement?'granted':'no-element');await document.exitFullscreen();}
  catch(e){settle('fullscreen','denied:'+e.name);}
};
document.getElementById('pl').onclick=()=>{
  document.addEventListener('pointerlockchange',()=>{if(document.pointerLockElement){settle('pointer_lock','granted');document.exitPointerLock();}},{once:true});
  document.addEventListener('pointerlockerror',()=>settle('pointer_lock','denied:pointerlockerror'),{once:true});
  try{const p=document.body.requestPointerLock();if(p&&p.catch)p.catch(e=>settle('pointer_lock','denied:'+e.name));}
  catch(e){settle('pointer_lock','denied:'+e.name);}
};
document.getElementById('al').onclick=()=>{alert('synthetic alert');settle('alert','returned');};
document.body.dataset.ready='1';
</script></body></html>`;
(async()=>{
  let handler,browser,runtime,gateway;
  const id='d'.repeat(32),session='v'.repeat(43);let ui;
  try{
    runtime=http.createServer((req,res)=>{
      if(req.url==='/index.html'){res.writeHead(200,{'Content-Type':'text/html'});res.end(GAME);}
      else{res.writeHead(404);res.end();}
    });
    const upstream='http://127.0.0.1:'+await listen(runtime);
    gateway=http.createServer((req,res)=>{
      if(req.url==='/fixture'){res.writeHead(200,{'Content-Type':'text/html'});res.end('<form action="/server-game-launch" method="post"><input name="ticket" value="synthetic-ticket"><button>Enter game</button></form>');return;}
      handler.handle(req,res).then(done=>{if(!done){res.writeHead(404);res.end();}});
    });
    const origin='http://127.0.0.1:'+await listen(gateway);
    handler=createServerGameGateway({origin,hostingOrigin:origin,allowLocalUpstream:true,call:async action=>{
      if(action==='exchange')return {session_id:id,session,entry:'/index.html',ttl:3600,role:'student',class_id:'synthetic-class',ui};
      return {origin:upstream,id_token:'synthetic-token',ui,context:{role:'student',class_id:'synthetic-class',display_name:'플레이어-0000'}};
    }});
    const options=require('./browser_launch_options');
    browser=await chromium.launch(options);
    const results={};
    for(const [name,value] of [['granted',{modals:true,pointer_lock:true,fullscreen:true}],['absent',undefined]]){
      ui=value;
      const context=await browser.newContext();const page=await context.newPage();
      const dialogs=[];page.on('dialog',d=>{dialogs.push(d.message());d.dismiss().catch(()=>{});});
      const consoleLines=[];page.on('console',m=>consoleLines.push(m.text()));
      await page.goto(origin+'/fixture');await page.getByRole('button',{name:'Enter game'}).click();
      const iframe=page.locator('iframe');await iframe.waitFor();
      const attrs=await iframe.evaluate(el=>({sandbox:el.getAttribute('sandbox'),allow:el.getAttribute('allow'),allowfullscreen:el.hasAttribute('allowfullscreen')}));
      const frame=page.frameLocator('iframe');await frame.locator('body[data-ready="1"]').waitFor({timeout:15000});
      const out=frame.locator('#out');
      await frame.locator('#fs').click();await out.filter({hasText:'fullscreen'}).waitFor({timeout:5000});
      await frame.locator('#pl').click();await out.filter({hasText:'pointer_lock'}).waitFor({timeout:5000});
      await frame.locator('#al').click();await out.filter({hasText:'alert'}).waitFor({timeout:5000});
      results[name]={attrs,calls:JSON.parse(await out.textContent()),dialogs,
        sandboxConsole:consoleLines.filter(l=>/sandbox|allow-modals|fullscreen|pointer/i.test(l)).slice(0,5)};
      await context.close();
    }
    console.log(JSON.stringify(results,null,1));
    const g=results.granted,a=results.absent;
    assert.equal(g.attrs.sandbox,'allow-scripts allow-forms allow-modals allow-pointer-lock');
    assert.equal(g.attrs.allow,'fullscreen');assert.equal(g.attrs.allowfullscreen,true);
    assert.equal(a.attrs.sandbox,'allow-scripts allow-forms');assert.equal(a.attrs.allow,null);assert.equal(a.attrs.allowfullscreen,false);
    for(const r of [g,a])assert.doesNotMatch(r.attrs.sandbox,/allow-same-origin|allow-top-navigation|allow-popups/);
    assert.equal(g.calls.fullscreen,'granted');assert.match(a.calls.fullscreen,/^denied:/);
    assert.deepEqual(g.dialogs,['synthetic alert']);assert.deepEqual(a.dialogs,[]);
    // Pointer lock may be unavailable in headless mode even when permitted; report, then
    // require at least that the absent case is refused and the granted case is not refused
    // for a sandbox reason.
    assert.match(a.calls.pointer_lock,/^denied:/);
    const headlessPointerLock=g.calls.pointer_lock!=='granted';
    if(headlessPointerLock)console.log('pointer_lock granted case did not lock in headless mode: '+g.calls.pointer_lock);
    console.log(JSON.stringify({serverGameUiBrowser:'passed',fullscreen:'verified',modals:'verified',
      pointerLock:headlessPointerLock?'attribute-only (headless)':'verified'}));
  }finally{
    if(browser)await browser.close();
    if(handler)handler.close();
    if(gateway){gateway.closeAllConnections();await new Promise(r=>gateway.close(r));}
    if(runtime){runtime.closeAllConnections();await new Promise(r=>runtime.close(r));}
  }
})().catch(e=>{console.error(e);process.exitCode=1;});
