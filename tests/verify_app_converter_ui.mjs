// Disposable browser profile and synthetic inputs only; no signed-in browser.
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {spawn,execFileSync} from 'node:child_process';
import {existsSync,mkdirSync,mkdtempSync,readFileSync,writeFileSync,rmSync} from 'node:fs';
import {dirname,join} from 'node:path';
import {fileURLToPath} from 'node:url';
const root=dirname(dirname(fileURLToPath(import.meta.url))),output=join(root,'.test-tmp/converter-ui');mkdirSync(output,{recursive:true});
const fixture=JSON.parse(execFileSync('python',['-c',`import json,base64
from cloud.app_converter import package,preview_document
raw,manifest=package({'index.html':b'<h1>Preview</h1><script>try{top.document.body.dataset.escaped="yes"}catch{}top.postMessage({previewReady:true},"*")</script>'},'Synthetic app')
print(json.dumps({'zip_base64':base64.b64encode(raw).decode(),'manifest':manifest,'preview_html':preview_document(raw)}))`],{cwd:root,encoding:'utf8'}));
const edge=join(process.env['ProgramFiles(x86)']||'C:/Program Files (x86)','Microsoft/Edge/Application/msedge.exe');
const profile=mkdtempSync(join(output,'profile-'));let browser,ws,next=0;const pending=new Map();
const mock=`window.__calls=[];window.__previewReady=false;
addEventListener('message',e=>{if(e.data?.previewReady)window.__previewReady=true});
window.fetch=async(url,options={})=>{const action=String(url).split('/').pop(),data=options.body?JSON.parse(options.body):null;window.__calls.push({action,data});
const mine={id:'a'.repeat(32),title:'내 앱',status:'ready'},review={id:'b'.repeat(32),title:'검토할 앱',status:'ready'};
const result=action==='mine'?{jobs:[mine]}:action==='pending'?{jobs:[review]}:action==='preview'?${JSON.stringify(fixture)}:{status:'approved'};
return new Response(JSON.stringify(result),{status:200,headers:{'Content-Type':'application/json'}})};`;
const server=createServer((req,res)=>{
  const name=req.url==='/'?'marketplace.html':req.url.slice(1);
  if(!['marketplace.html','marketplace.css','public-home.css','market-confirm.js','app-converter.js'].includes(name)){res.writeHead(404);res.end();return;}
  let data=readFileSync(join(root,'cloud/site',name));
  if(name==='marketplace.html')data=Buffer.from(data.toString().replace('<script src="/marketplace.js"></script>','').replace('<script src="/app-converter.js">','<script>'+mock+'</script><script src="/app-converter.js">'));
  res.setHeader('Content-Type',name.endsWith('.js')?'application/javascript':name.endsWith('.css')?'text/css':'text/html; charset=utf-8');res.end(data);
});
await new Promise(r=>server.listen(0,'127.0.0.1',r));
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const send=(method,params={})=>new Promise((resolve,reject)=>{pending.set(++next,{resolve,reject});ws.send(JSON.stringify({id:next,method,params}));});
async function evaluate(expression){const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value;}
async function until(expression){for(let n=0;n<100;n++){if(await evaluate(expression))return;await sleep(50);}throw Error('Timed out: '+expression);}
try{
  browser=spawn(edge,['--headless','--disable-extensions','--disable-gpu','--no-first-run','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{windowsHide:true,stdio:'ignore'});
  for(let n=0;!existsSync(join(profile,'DevToolsActivePort'));n++){if(n>100)throw Error('Browser did not start');await sleep(100);}
  const port=readFileSync(join(profile,'DevToolsActivePort'),'utf8').split('\n')[0];const tabs=await(await fetch('http://127.0.0.1:'+port+'/json')).json();
  ws=new WebSocket(tabs.find(t=>t.type==='page').webSocketDebuggerUrl);await new Promise(r=>ws.addEventListener('open',r,{once:true}));
  ws.addEventListener('message',e=>{const m=JSON.parse(e.data);if(m.id){const p=pending.get(m.id);pending.delete(m.id);m.error?p.reject(m.error):p.resolve(m.result);}});
  await send('Page.enable');await send('Emulation.setDeviceMetricsOverride',{width:1100,height:900,deviceScaleFactor:1,mobile:false});
  await send('Page.navigate',{url:'http://127.0.0.1:'+server.address().port});await until(`typeof document.querySelector('#open-converter')?.onclick==='function'`);
  await evaluate(`document.querySelector('#open-converter').click()`);await until(`document.querySelectorAll('#converter-jobs button').length===2`);
  assert.equal(await evaluate(`document.querySelector('#converter-dialog').open`),true);
  assert.equal(await evaluate(`getComputedStyle(document.querySelector('#converter-url-wrap')).display`),'none');
  await evaluate(`document.querySelector('#converter-kind').value='url';document.querySelector('#converter-kind').dispatchEvent(new Event('change'))`);
  assert.equal(await evaluate(`getComputedStyle(document.querySelector('#converter-file-wrap')).display`),'none');
  await evaluate(`document.querySelector('#converter-kind').value='zip';document.querySelector('#converter-kind').dispatchEvent(new Event('change'))`);
  await evaluate(`document.querySelectorAll('#converter-jobs button')[0].click()`);await until(`window.__previewReady`);
  assert.equal(await evaluate(`document.body.dataset.escaped`),undefined);
  assert.equal(await evaluate(`document.querySelector('#converter-approve').hidden`),true);
  await evaluate(`document.querySelectorAll('#converter-jobs button')[1].click()`);await until(`!document.querySelector('#converter-approve').hidden && !document.querySelector('#converter-approve').disabled`);
  await evaluate(`document.querySelector('#converter-approve').click()`);await until(`document.querySelector('#confirm-dialog')?.open===true`);
  assert.equal(await evaluate(`document.querySelector('#confirm-dialog').open`),true);
  await evaluate(`document.querySelector('#confirm-ok').click()`);await until(`window.__calls.some(c=>c.action==='approve')`);
  assert.equal(await evaluate(`window.__calls.find(c=>c.action==='approve').data.id`),'b'.repeat(32));
  await evaluate(`document.querySelector('#converter-name').value='새 앱';document.querySelector('#converter-rights').checked=true;
    const raw=atob(${JSON.stringify(fixture.zip_base64)}),bytes=Uint8Array.from(raw,c=>c.charCodeAt(0)),transfer=new DataTransfer();transfer.items.add(new File([bytes],'synthetic.zip',{type:'application/zip'}));document.querySelector('#converter-file').files=transfer.files;document.querySelector('#converter-form').requestSubmit();`);
  await until(`window.__calls.some(c=>c.action==='create')`);assert.equal(await evaluate(`window.__calls.find(c=>c.action==='create').data.rights_confirmed`),true);
  await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:false});
  assert.equal(await evaluate(`document.documentElement.scrollWidth<=innerWidth+1`),true);
  const shot=await send('Page.captureScreenshot',{format:'png'});writeFileSync(join(output,'mobile.png'),Buffer.from(shot.data,'base64'));
  console.log(JSON.stringify({status:'passed',checks:10,synthetic_only:true}));
}catch(error){console.error(await evaluate(`JSON.stringify({notice:document.querySelector('#converter-notice')?.textContent,calls:window.__calls,open:document.querySelector('#converter-dialog')?.open})`).catch(()=>''));throw error;}finally{
  if(ws?.readyState===1)try{await Promise.race([send('Browser.close'),sleep(1500)]);}catch{}
  ws?.close();browser?.kill();await new Promise(r=>server.close(r));await sleep(800);
  // The resolved profile is explicitly within this test's disposable output.
  if(!profile.startsWith(output))throw Error('Unexpected profile path');
  try{rmSync(profile,{recursive:true,force:true,maxRetries:10,retryDelay:100});}catch{}
}
