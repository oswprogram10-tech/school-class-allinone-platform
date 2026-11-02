'use strict';
// Actual bundled servers and real Chromium. Central identity/Storage are
// deliberately synthetic: this checks rendering/transports, not live Firebase.
const {chromium}=require('playwright'),http=require('node:http'),net=require('node:net');
const assert=require('node:assert/strict');
const {createGateway}=require('../cloud/games_runtime');
const listen=s=>new Promise(resolve=>s.listen(0,'127.0.0.1',()=>resolve(s.address().port)));
(async()=>{
 let browser,gateway;const checkpoints=new Map(),secret='synthetic-browser-internal'.repeat(2);
 const backend=http.createServer(async(req,res)=>{
  if(req.url==='/favicon.ico'){res.writeHead(204);res.end();return;}
  if(!req.url.startsWith('/internal/engines/')){res.writeHead(404);res.end();return;}
  assert.equal(req.headers.authorization,'Bearer '+secret);let raw='';for await(const chunk of req)raw+=chunk;
  const p=JSON.parse(raw),action=req.url.split('/').pop();let result;
  if(action==='authorize')result={run_id:'synthetic-run',game_id:p.game_id,class_id:'synthetic-browser-class',room_code:'4321',role:p.session==='student-session'?'student':'teacher',actor_id:p.session==='student-session'?'synthetic-pupil':'synthetic-teacher',display_name:'합성 브라우저 시험'};
  else if(action==='lease')result={fence:1,run_id:p.run_id,engine_revision:p.engine_revision,state:p.load?checkpoints.get(p.game_id)||null:null};
  else if(action==='renew_lease')result={fence:1};
  else if(action==='checkpoint'){checkpoints.set(p.game_id,p.state);result={saved:true};}
  else throw Error('Unexpected bridge call');
  res.writeHead(200,{'Content-Type':'application/json'});res.end(JSON.stringify(result));
 });
 try{
  const backendPort=await listen(backend),probe=net.createServer(),port=await listen(probe);await new Promise(resolve=>probe.close(resolve));
  const origin='http://127.0.0.1:'+port;
  gateway=createGateway({backendPort,secret,origin,hostingOrigin:'https://synthetic-school.invalid'});await new Promise(resolve=>gateway.server.listen(port,'127.0.0.1',resolve));
  browser=await chromium.launch(require('./browser_launch_options'));
  const context=await browser.newContext({viewport:{width:1280,height:800}}),page=await context.newPage(),errors=[],failed=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('response',r=>{if(r.url().startsWith(origin)&&r.status()>=400)failed.push(new URL(r.url()).pathname+':'+r.status());});
  for(const id of ['alley8','pico','donut','edu-runner-3d'])await context.addCookies([{name:'tg_engine_'+id,value:'teacher-session',url:origin+'/play/'+id+'/',httpOnly:true,sameSite:'Lax'}]);
  await page.goto(origin+'/play/alley8/teacher/');await page.locator('#student-entry-qr canvas').waitFor({state:'attached'});
  await page.locator('#student-entry-qr img').waitFor();
  let qr=await page.evaluate(()=>window.ClassroomGameURL('/student/?room=1234'));
  assert.equal(new URL(qr).origin,'https://synthetic-school.invalid');assert.equal(new URL(qr).searchParams.get('room'),'1234');
  await page.goto(origin+'/play/pico/dashboard');await page.locator('#picoJoinQr_1 canvas').waitFor({state:'attached'});
  await page.locator('#picoJoinQr_1 img').waitFor();
  assert.equal(await page.locator('[id^=picoJoinQr_] canvas').count(),6);
  await page.goto(origin+'/play/donut/teacher.html');await page.waitForFunction(()=>typeof window.ClassroomGameURL==='function');
  await page.goto(origin+'/play/edu-runner-3d/teacher.html');await page.locator('#root > *').first().waitFor();
  await page.waitForFunction(()=>!document.body.textContent.includes('불러오는 중'));
  assert.equal(await page.locator('input[type=password]').count(),0,'Runner must use central teacher identity, not ask for another password');
  assert.deepEqual(errors,[]);assert.deepEqual(failed,[]);
  console.log(JSON.stringify({passed:true,bundledEngines:4,alleyQr:true,picoGroupQrs:6,realWebSockets:true,centralIdentityAndStorage:'synthetic',physicalDevices:0}));
 }finally{if(browser)await browser.close();if(gateway)await gateway.close();backend.closeIdleConnections();await new Promise(resolve=>backend.close(resolve));}
})().catch(error=>{console.error(error.message);process.exitCode=1;});
