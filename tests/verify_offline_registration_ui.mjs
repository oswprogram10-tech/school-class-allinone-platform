import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {spawn} from 'node:child_process';
import {existsSync,mkdirSync,mkdtempSync,readFileSync,writeFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {dirname,join,resolve,basename} from 'node:path';
import {fileURLToPath} from 'node:url';
const root=dirname(dirname(fileURLToPath(import.meta.url))),site=join(root,'cloud/site'),output=join(root,'tmp/offline-registration-ui');mkdirSync(output,{recursive:true});
const profile=mkdtempSync(join(tmpdir(),'thinkgrow-registration-web-'));
let scenario={},posts=0;
const server=createServer(async(req,res)=>{
 const url=new URL(req.url,'http://127.0.0.1');
 if(url.pathname==='/api/offline/v1/devices/capabilities'){res.writeHead(200,{'Content-Type':'application/json'});res.end(JSON.stringify({protocol:1,registration_enabled:!!scenario.ready}));return;}
 if(['/api/essay/session','/api/essay/guardian/session'].includes(url.pathname)){res.writeHead(scenario.actor?200:401,{'Content-Type':'application/json'});res.end(JSON.stringify(scenario.actor?{role:scenario.actor}:{code:'AUTH_REQUIRED'}));return;}
 if(url.pathname==='/api/offline/v1/devices/assignments'){res.writeHead(200,{'Content-Type':'application/json'});res.end(JSON.stringify({assignments:Array.from({length:18},(_,i)=>({id:'assignment-'+i,problem_title:'검사 수업 '+i,class_name:'검사 학급'}))}));return;}
 if(url.pathname==='/api/offline/v1/devices/code'){
  posts++;let body='';for await(const data of req)body+=data;const request=JSON.parse(body);
  assert.equal(request.app_id,'com.thinkgrow.offline.student');assert.deepEqual(request.assignment_ids,scenario.selectedIds||[]);
  if(scenario.errorCode){res.writeHead(403,{'Content-Type':'application/json'});res.end(JSON.stringify({error:'server text must not be shown',code:scenario.errorCode}));return;}
  if(scenario.classNotReady){res.writeHead(409,{'Content-Type':'application/json'});res.end(JSON.stringify({error:'학교에 연결된 수업만 설치판으로 준비할 수 있습니다.',code:'OFFLINE_CLASS_NOT_READY'}));return;}
  res.writeHead(200,{'Content-Type':'application/json'});res.end(JSON.stringify({app_id:scenario.wrongApp?'com.thinkgrow.offline.parent':request.app_id,registration_code:'a'.repeat(43),expires_ms:Date.now()+(scenario.expireSoon?200:600000)}));return;
 }
 const names={'/offline-register.html':'text/html; charset=utf-8','/offline-register.js':'text/javascript','/offline-register.css':'text/css','/public-home.css':'text/css'};
 if(!Object.hasOwn(names,url.pathname)){res.writeHead(404);res.end();return;}
 res.writeHead(200,{'Content-Type':names[url.pathname]});res.end(readFileSync(join(site,url.pathname.slice(1))));
});
await new Promise(r=>server.listen(0,'127.0.0.1',r));const base='http://127.0.0.1:'+server.address().port;
const edge=join(process.env['ProgramFiles(x86)']||'C:/Program Files (x86)','Microsoft/Edge/Application/msedge.exe');
let browser,ws,id=0;const pending=new Map();const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const send=(method,params={})=>new Promise((resolve,reject)=>{pending.set(++id,{resolve,reject});ws.send(JSON.stringify({id,method,params}));});
const evaluate=async expression=>{const result=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(result.exceptionDetails)throw Error(JSON.stringify(result.exceptionDetails));return result.result.value;};
let checks=0;
try{
 browser=spawn(edge,['--headless','--disable-gpu','--disable-extensions','--no-first-run','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{windowsHide:true,stdio:'ignore'});
 for(let i=0;!existsSync(join(profile,'DevToolsActivePort'));i++){if(i>100)throw Error('Browser start timeout');await sleep(100);}
 const port=readFileSync(join(profile,'DevToolsActivePort'),'utf8').split('\n')[0];const tabs=await(await fetch('http://127.0.0.1:'+port+'/json')).json();
 ws=new WebSocket(tabs.find(t=>t.type==='page'&&t.url==='about:blank').webSocketDebuggerUrl);await new Promise(r=>ws.addEventListener('open',r,{once:true}));
 ws.addEventListener('message',e=>{const m=JSON.parse(e.data);if(m.id){const p=pending.get(m.id);pending.delete(m.id);m.error?p.reject(m.error):p.resolve(m.result);}});
 await send('Page.enable');await send('Page.addScriptToEvaluateOnNewDocument',{source:"Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>{window.__copied=text;}}});"});
 async function load(state,width=1100){scenario=state;await send('Emulation.setDeviceMetricsOverride',{width,height:1100,deviceScaleFactor:1,mobile:width<700});await send('Page.navigate',{url:base+'/offline-register.html?role=student'});for(let i=0;i<100;i++){if(await evaluate("!!document.getElementById('account-state')&&!document.getElementById('account-state').textContent.includes('확인해 주세요')"))break;await sleep(50);}}
 await load({ready:false,actor:'student'});assert.equal(await evaluate("document.getElementById('issue').disabled"),true);assert.equal(posts,0);checks++;
 const screenshot=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:true});writeFileSync(join(output,'desktop.png'),Buffer.from(screenshot.data,'base64'));
 await load({ready:true,actor:'guardian'});assert.equal(await evaluate("document.getElementById('issue').disabled"),true);checks++;
 await load({ready:true,actor:'student'},390);assert.equal(await evaluate('document.documentElement.scrollWidth<=innerWidth'),true);checks++;
 await evaluate("document.getElementById('registration-form').requestSubmit()");await sleep(250);assert.equal(await evaluate("document.getElementById('registration-code').value.length"),43);assert.equal(await evaluate("document.getElementById('registration-code').type"),'password');
 await evaluate("document.getElementById('copy').click()");await sleep(50);assert.equal(await evaluate('window.__copied'),'a'.repeat(43));assert.equal(await evaluate('localStorage.length+sessionStorage.length'),0);checks++;
 await evaluate("window.dispatchEvent(new Event('pagehide'))");assert.equal(await evaluate("document.getElementById('registration-code').value"),'');checks++;
 const mobile=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:true});writeFileSync(join(output,'mobile.png'),Buffer.from(mobile.data,'base64'));
 await load({ready:true,actor:'student',wrongApp:true});await evaluate("document.getElementById('registration-form').requestSubmit()");await sleep(200);assert.equal(await evaluate("document.getElementById('code-panel').hidden"),true);checks++;
 await load({ready:true,actor:'student',expireSoon:true});await evaluate("document.getElementById('registration-form').requestSubmit()");await sleep(1300);assert.equal(await evaluate("document.getElementById('registration-code').value"),'');checks++;
 await load({ready:true,actor:'student',selectedIds:['assignment-0']});await sleep(150);await evaluate("document.querySelector('#assignments-list input').click();document.getElementById('registration-form').requestSubmit()");await sleep(200);assert.equal(await evaluate("document.getElementById('registration-code').value.length"),43);checks++;
 await load({ready:true,actor:'student'});await sleep(150);await evaluate("[...document.querySelectorAll('#assignments-list input')].slice(0,17).forEach(i=>i.click())");assert.equal(await evaluate("document.querySelectorAll('#assignments-list input:checked').length"),16);checks++;
 await load({ready:true,actor:'student',classNotReady:true,selectedIds:['assignment-0']});await sleep(150);await evaluate("document.querySelector('#assignments-list input').click()");await evaluate("document.getElementById('registration-form').requestSubmit()");await sleep(200);assert.equal(await evaluate("document.getElementById('status').textContent.includes('학교에 연결되지 않은 학급')"),true);assert.equal(await evaluate("document.getElementById('code-panel').hidden"),true);checks++;
 for(const [code,phrase] of [['ACCESS_DENIED','앱 종류와 온라인 계정의 역할'],['ACCOUNT_INACTIVE','계정 상태를 문의'],['CLASS_ACCESS_DENIED','배정되지 않은 수업'],['MIGRATION_REVIEW_REQUIRED','옮겨 온 자료를 아직 확인'],['SOMETHING_ELSE','아직 이용할 수 없습니다']]){await load({ready:true,actor:'student',errorCode:code,selectedIds:['assignment-0']});await sleep(150);await evaluate("document.querySelector('#assignments-list input').click()");await evaluate("document.getElementById('registration-form').requestSubmit()");await sleep(200);const status=await evaluate("document.getElementById('status').textContent");assert.ok(status.includes(phrase),code+': '+status);assert.ok(!status.includes('server text'),code);assert.equal(await evaluate("document.getElementById('code-panel').hidden"),true);checks++;}
 const report={status:'passed',checks,synthetic_only:true,production_server:false,clipboard_mocked:true};writeFileSync(join(output,'report.json'),JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify(report));
}finally{
 if(ws?.readyState===1)await send('Browser.close').catch(()=>{});if(browser?.exitCode===null)browser.kill();server.close();
 if(resolve(dirname(profile))===resolve(tmpdir())&&basename(profile).startsWith('thinkgrow-registration-web-'))for(let i=0;i<10;i++){try{rmSync(profile,{recursive:true,force:true});break;}catch{await sleep(200);}}
}
