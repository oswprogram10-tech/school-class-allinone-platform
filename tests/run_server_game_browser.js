'use strict';
// Headless Chrome -> TLS gateway -> real synthetic game HTTP server.
const assert=require('node:assert/strict'),http=require('node:http'),https=require('node:https');
const {execFileSync}=require('node:child_process');
const {chromium}=require('playwright');
const WebSocket=require('../교사용_프로그램/pico/node_modules/ws');
const {createServerGameGateway}=require('../cloud/server_game_gateway');
const listen=s=>new Promise(resolve=>s.listen(0,'127.0.0.1',()=>resolve(s.address().port)));
(async()=>{
  // Ephemeral self-signed test keys exist only in this process; never saved or logged.
  const tls=JSON.parse(execFileSync(process.env.PYTHON||'python',['-B','-c',[
    'import json, datetime, ipaddress',
    'from cryptography import x509',
    'from cryptography.x509.oid import NameOID',
    'from cryptography.hazmat.primitives import hashes, serialization',
    'from cryptography.hazmat.primitives.asymmetric import rsa',
    'key=rsa.generate_private_key(public_exponent=65537,key_size=2048)',
    'name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,"synthetic-loopback")])',
    'now=datetime.datetime.now(datetime.timezone.utc)',
    'cert=x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-datetime.timedelta(minutes=1)).not_valid_after(now+datetime.timedelta(days=1)).add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),critical=False).sign(key,hashes.SHA256())',
    'print(json.dumps({"key":key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()).decode(),"cert":cert.public_bytes(serialization.Encoding.PEM).decode()}))',
  ].join('\n')],{encoding:'utf8',windowsHide:true}));
  let handler,browser,runtime,gateway,wss;
  const id='b'.repeat(32),session='t'.repeat(43);
  try{
    runtime=http.createServer(async(req,res)=>{
      assert.equal(req.headers.cookie,undefined);assert.equal(req.headers.authorization,undefined);
      assert.equal(req.headers['x-serverless-authorization'],'Bearer synthetic-token');
      if(req.url==='/index.html'){
        res.writeHead(200,{'Content-Type':'text/html'});
        res.end(`<html><head><script defer src="/app.js"></script></head><body><p id="result">waiting</p><script>
        document.addEventListener('DOMContentLoaded',async()=>{
          let isolation='failed';try{parent.document.body.dataset.stolen='yes';}catch{isolation='blocked';}
          const r=await fetch('/api/move',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({move:7})});
          const value=await r.json();
          const socket=await new Promise((resolve,reject)=>{const ws=new WebSocket('/socket');ws.onopen=()=>ws.send('move-8');ws.onmessage=e=>{resolve(e.data);ws.close();};ws.onerror=()=>reject(Error('Game socket failed'));});
          document.getElementById('result').textContent=JSON.stringify({isolation,asset:window.syntheticAsset,value,socket});
        });</script></body></html>`);
      }else if(req.url==='/app.js'){res.writeHead(200,{'Content-Type':'application/javascript'});res.end('window.syntheticAsset="loaded";');}
      else if(req.url==='/api/move'){let text='';for await(const chunk of req)text+=chunk;res.writeHead(200,{'Content-Type':'application/json'});res.end(JSON.stringify({accepted:JSON.parse(text).move}));}
      else{res.writeHead(404);res.end();}
    });
    wss=new WebSocket.Server({noServer:true});
    runtime.on('upgrade',(req,socket,head)=>wss.handleUpgrade(req,socket,head,ws=>ws.on('message',data=>ws.send('accepted:'+data))));
    const upstream='http://127.0.0.1:'+await listen(runtime);
    gateway=https.createServer(tls,(req,res)=>{
      if(req.url==='/fixture') {res.writeHead(200,{'Content-Type':'text/html'});res.end('<form action="/server-game-launch" method="post"><input name="ticket" value="synthetic-ticket"><button>Enter game</button></form>');return;}
      handler.handle(req,res).then(done=>{if(!done){res.writeHead(404);res.end();}});
    });
    const origin='https://127.0.0.1:'+await listen(gateway);
    handler=createServerGameGateway({origin,hostingOrigin:origin,allowLocalUpstream:true,call:async(action,p)=>{
      if(action==='exchange')return {session_id:id,session,entry:'/index.html',ttl:7200};
      assert.equal(p.session,session);
      return {origin:upstream,id_token:'synthetic-token',context:{role:'student',class_id:'synthetic-class'}};
    }});
    gateway.on('upgrade',(req,socket,head)=>handler.upgrade(req,socket,head));
    const options=require('./browser_launch_options');
    browser=await chromium.launch({...options,args:[...options.args,'--ignore-certificate-errors']});
    const context=await browser.newContext({ignoreHTTPSErrors:true});
    await context.addCookies([{name:'__session',value:'must-never-reach-game',url:origin,secure:true,httpOnly:true}]);
    const page=await context.newPage();
    const errors=[],consoleErrors=[],responses=[];page.on('pageerror',e=>errors.push(e.message));
    page.on('response',async r=>{if(r.url().endsWith('.js'))responses.push({status:r.status(),type:r.headers()['content-type'],body:(await r.text().catch(()=>'' )).slice(0,500)});});
    page.on('console',m=>{if(m.type()==='error')consoleErrors.push(m.text());});
    await page.goto(origin+'/fixture');await page.getByRole('button',{name:'Enter game'}).click();
    const result=page.frameLocator('iframe').locator('#result');
    try {await result.filter({hasText:'accepted'}).waitFor({timeout:15000});}
    catch(e){console.error(JSON.stringify({errors,consoleErrors,responses,frames:await Promise.all(page.frames().map(f=>f.evaluate(()=>({body:document.body.innerText,game:window.ThinkgrowGame,fetch:String(window.fetch),scripts:[...document.scripts].map(s=>s.src)})).catch(()=>'')))}));throw e;}
    assert.deepEqual(JSON.parse(await result.textContent()),{isolation:'blocked',asset:'loaded',value:{accepted:7},socket:'accepted:move-8'});
    assert.equal(await page.locator('body').getAttribute('data-stolen'),null);
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({serverGameBrowser:'passed',actualGameHtml:true,rootAssets:true,jsonMove:true,websocket:true,parentIsolation:true,cookieIsolation:true}));
  }finally{
    if(browser)await browser.close();
    if(handler)handler.close();
    if(wss){for(const ws of wss.clients)ws.terminate();wss.close();}
    if(gateway){gateway.closeAllConnections();await new Promise(r=>gateway.close(r));}
    if(runtime){runtime.closeAllConnections();await new Promise(r=>runtime.close(r));}
  }
})().catch(e=>{console.error(e);process.exitCode=1;});
