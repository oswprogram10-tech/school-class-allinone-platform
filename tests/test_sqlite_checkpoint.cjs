"use strict";
const {test}=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),zlib=require('node:zlib');
const {DatabaseSync}=require('node:sqlite');
const checkpoint=require('../packages/server-runtime/sqlite-checkpoint.cjs');
function fixture(t){
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'thinkgrow-sqlite-checkpoint-'));
 t.after(()=>fs.rmSync(dir,{recursive:true,force:true}));
 const file=path.join(dir,'synthetic.sqlite'),db=new DatabaseSync(file);
 db.exec(`PRAGMA journal_mode=WAL;
  CREATE TABLE Teacher(id TEXT);CREATE TABLE Session(id TEXT);CREATE TABLE GameSession(id TEXT);
  CREATE TABLE SharedMap(id TEXT PRIMARY KEY,title TEXT);
  INSERT INTO SharedMap VALUES('synthetic-map','saved title');`);
 return {dir,file,db,client:{$disconnect:async()=>{},$connect:async()=>{}}};
}
test('compressed SQLite checkpoint includes WAL and restores the saved content',async t=>{
 const f=fixture(t),state=checkpoint.capture(f.file);assert.equal(state.format,'sqlite-gzip/1');
 assert.ok(JSON.stringify(state).length<128*1024);
 f.db.exec("UPDATE SharedMap SET title='changed after checkpoint'");f.db.close();
 await checkpoint.restore(f.file,state,f.client);
 const restored=new DatabaseSync(f.file,{readOnly:true});
 try{assert.equal(restored.prepare('SELECT title FROM SharedMap').get().title,'saved title');}finally{restored.close();}
 assert.deepEqual(fs.readdirSync(f.dir).filter(name=>name.startsWith('restore-')||name.startsWith('snapshot-')),[]);
});
test('invalid and incompatible snapshots preserve the current database',async t=>{
 const f=fixture(t);f.db.close();let disconnects=0;f.client.$disconnect=async()=>{disconnects++};
 const before=fs.readFileSync(f.file);
 for(const value of [null,{format:'sqlite-gzip/1',data:'not base64!'},{format:'other',data:'AA=='},
  {format:'sqlite-gzip/1',data:zlib.gzipSync(Buffer.from('wrong header')).toString('base64')},
  {format:'sqlite-gzip/1',data:zlib.gzipSync(Buffer.alloc(9*1024*1024)).toString('base64')}]){
  await assert.rejects(checkpoint.restore(f.file,value,f.client));assert.deepEqual(fs.readFileSync(f.file),before);
 }
 const incompatible=path.join(f.dir,'incompatible.sqlite'),db=new DatabaseSync(incompatible);db.exec('CREATE TABLE Other(id TEXT)');db.close();
 await assert.rejects(checkpoint.restore(f.file,checkpoint.capture(incompatible),f.client),/schema/);
 assert.equal(disconnects,0);assert.deepEqual(fs.readFileSync(f.file),before);
});
test('restoring a runner through the common worker also restores its Prisma content', {timeout:30000},async t=>{
 const {spawn}=require('node:child_process'),net=require('node:net');
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'thinkgrow-runner-cloud-state-'));
 const listener=net.createServer();await new Promise(resolve=>listener.listen(0,'127.0.0.1',resolve));
 const port=listener.address().port;await new Promise(resolve=>listener.close(resolve));
 const env={};for(const key of ['PATH','SYSTEMROOT','SystemRoot','TEMP','TMP'])if(process.env[key])env[key]=process.env[key];
 Object.assign(env,{THINKGROW_CLOUD_RUNTIME:'1',CLASSROOM_GAME_ID:'edu-runner-3d',CLASSROOM_GAME_INSTANCE:'synthetic-test',
  CLASSROOM_AUTH_SECRET:'synthetic-cloud-key-only-for-this-test',CLASSROOM_GAME_SCOPE:JSON.stringify({class_id:'synthetic-class'}),
  CLASSROOM_GAME_DATA_DIR:dir,PORT:String(port),CLASSROOM_GAME_PORT:String(port)});
 const child=spawn(process.execPath,[path.resolve(__dirname,'../서버/game_worker.js'),'edu-runner-3d'],
  {env,windowsHide:true,stdio:['ignore','pipe','pipe','ipc']});
 let log='';child.stdout.on('data',data=>log+=data);child.stderr.on('data',data=>log+=data);
 t.after(async()=>{
  if(child.exitCode===null){child.kill();await new Promise(resolve=>{child.once('exit',resolve);setTimeout(resolve,4000).unref()});}
  fs.rmSync(dir,{recursive:true,force:true});
 });
 const deadline=Date.now()+18000;while(!log.includes('game-ready')){
  if(child.exitCode!==null||Date.now()>deadline)throw Error(log);await new Promise(resolve=>setTimeout(resolve,50));
 }
 let sequence=0;
 function exchange(type,state){return new Promise((resolve,reject)=>{
  const request=String(++sequence),timer=setTimeout(()=>{child.off('message',handler);reject(Error('State timeout'))},5000);
  const handler=message=>{if(message.request!==request)return;clearTimeout(timer);child.off('message',handler);
   if(message.error)reject(Error('State operation rejected'));else resolve(message)};
  child.on('message',handler);child.send({type,request,state});
 });}
 const {childHeaders}=require('../cloud/games_runtime');
 const target='/api/maps?mine=1',headers=childHeaders({headers:{},method:'GET'},
  {id:'edu-runner-3d',port,secret:env.CLASSROOM_AUTH_SECRET,instance:env.CLASSROOM_GAME_INSTANCE,scope:{class_id:'synthetic-class'}},
  {role:'teacher',actor_id:'synthetic-cloud-teacher'},target);
 const teacher=await fetch('http://127.0.0.1:'+port+target,{headers});
 assert.equal(teacher.status,200,await teacher.text());
 const original=(await exchange('thinkgrow-snapshot')).state;
 assert.equal(original.database.format,'sqlite-gzip/1');
 const db=new DatabaseSync(path.join(dir,'edu-runner.sqlite'));
 try{db.exec("UPDATE SharedMap SET title='changed synthetic title'");}finally{db.close();}
 await exchange('thinkgrow-restore',original);
 const after=(await exchange('thinkgrow-snapshot')).state;
 const rows=value=>{
  const file=path.join(dir,'verify-'+Math.random()+'.sqlite');
  fs.writeFileSync(file,zlib.gunzipSync(Buffer.from(value.database.data,'base64')));
  const verify=new DatabaseSync(file,{readOnly:true});
  try{return verify.prepare('SELECT id,title,questions FROM SharedMap ORDER BY id').all();}finally{verify.close();fs.unlinkSync(file);}
 };
 assert.deepEqual(rows(after),rows(original));
});
