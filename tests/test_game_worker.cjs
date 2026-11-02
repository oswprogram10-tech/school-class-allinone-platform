'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const net = require('node:net');
const {spawn, spawnSync} = require('node:child_process');
const {childHeaders} = require('../cloud/games_runtime');
const {ENGINES} = require('../서버/game_worker');
const ROOT = path.resolve(__dirname,'..');
const worker = path.join(ROOT,'서버/game_worker.js');
const sleep = ms => new Promise(resolve=>setTimeout(resolve,ms));
async function freePort(){
 const s=net.createServer();
 await new Promise((resolve,reject)=>{s.once('error',reject);s.listen(0,'127.0.0.1',resolve);});
 const port=s.address().port;
 await new Promise(resolve=>s.close(resolve));return port;
}
test('standalone game entry points reject execution',()=>{
 for(const relative of Object.values(ENGINES)){
  const result=spawnSync(process.execPath,[path.join(ROOT,relative)],{cwd:ROOT,encoding:'utf8',windowsHide:true,timeout:10000});
  assert.equal(result.status,1,relative);
  assert.match(result.stderr,/교사용 앱/);
 }
 const result=spawnSync(process.execPath,[worker,'pico'],{cwd:ROOT,encoding:'utf8',windowsHide:true,timeout:10000,
  env:{...process.env,CLASSROOM_MANAGED_CHILD:'',THINKGROW_CLOUD_RUNTIME:''}});
 assert.equal(result.status,1);
});
for(const game of Object.keys(ENGINES)){
 test('common worker owns '+game+' on loopback', {timeout:35000},async t=>{
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),'thinkgrow-worker-'));
  const port=await freePort();
  const engine={id:game,port,instance:'synthetic-instance',secret:'synthetic-worker-secret-32-characters',scope:{class_id:'synthetic-class'}};
  const env={...process.env,THINKGROW_CLOUD_RUNTIME:'1',CLASSROOM_MANAGED_CHILD:'',
   CLASSROOM_GAME_ID:game,CLASSROOM_GAME_INSTANCE:engine.instance,CLASSROOM_AUTH_SECRET:engine.secret,
   CLASSROOM_GAME_SCOPE:JSON.stringify(engine.scope),CLASSROOM_GAME_DATA_DIR:dir,
   PORT:String(port),PICO_PORT:String(port),CLASSROOM_GAME_PORT:String(port)};
  delete env.CLASSROOM_TLS_CERT;delete env.CLASSROOM_TLS_KEY;delete env.CLASSROOM_TLS_CA;
  const child=spawn(process.execPath,[worker,game],{cwd:ROOT,env,windowsHide:true,stdio:['ignore','pipe','pipe','ipc']});
  let output='';child.stdout.on('data',d=>output+=d);child.stderr.on('data',d=>output+=d);
  t.after(async()=>{
   if(child.exitCode===null){child.kill();await new Promise(resolve=>{child.once('exit',resolve);const timer=setTimeout(()=>{child.kill('SIGKILL');resolve();},4000);timer.unref();});}
   assert.ok(path.resolve(dir).startsWith(path.resolve(os.tmpdir())+path.sep));
   fs.rmSync(dir,{recursive:true,force:true});
  });
  const deadline=Date.now()+25000;
  let response;
  while(Date.now()<deadline){
   if(child.exitCode!==null)throw Error('Worker exited: '+output);
   try{response=await fetch('http://127.0.0.1:'+port+'/api/health',{headers:childHeaders({headers:{},method:'GET'},engine,{role:'health'},'/api/health')});
    if(response.ok)break;
    await response.arrayBuffer();
   }catch{}
   await sleep(100);
  }
  assert.ok(response?.ok,'No ready response: '+output);
  const health=await response.json();
  assert.equal(health.instance,engine.instance);
  child.disconnect();
  await new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(Error('Worker outlived owner disconnect')),5000);
   child.once('exit',()=>{clearTimeout(timer);resolve();});});
 });
}
