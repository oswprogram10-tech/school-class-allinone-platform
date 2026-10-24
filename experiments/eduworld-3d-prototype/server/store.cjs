'use strict';
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
class Store {
 constructor(directory,{memory=false}={}){
  this.directory=directory;this.memory=memory;this.lock=null;
  this.data={schema:1,teachers:{},sessions:{},invites:{},lessons:{},classes:{},runs:{}};
  this.lastGood=JSON.stringify(this.data);if(memory)return;
  fs.mkdirSync(directory,{recursive:true,mode:0o700});this.filename=path.join(directory,'state.json');
  const lock=path.join(directory,'server.lock');
  try{this.lock=fs.openSync(lock,'wx',0o600);}catch(e){if(e.code!=='EEXIST')throw e;let pid;try{pid=Number(fs.readFileSync(lock,'utf8'));process.kill(pid,0);}catch(err){if(err.code==='ESRCH'){fs.unlinkSync(lock);this.lock=fs.openSync(lock,'wx',0o600);}else throw Error('DATA_DIRECTORY_LOCKED');}if(this.lock===null)throw Error('DATA_DIRECTORY_LOCKED');}
  fs.writeFileSync(this.lock,String(process.pid));
  if(fs.existsSync(this.filename)){
   try{this.load(fs.readFileSync(this.filename,'utf8'));}catch(error){try{this.load(fs.readFileSync(this.filename+'.bak','utf8'));this.recovered=true;this.skipBackupOnce=true;}catch{this.close(false);throw Error('STATE_RECOVERY_FAILED');}}
  }
  this.lastGood=JSON.stringify(this.data);
 }
 load(text){if(Buffer.byteLength(text)>12*1024*1024)throw Error('STATE_TOO_LARGE');const data=JSON.parse(text);if(data?.schema!==1||!['teachers','sessions','invites','lessons','classes','runs'].every(k=>data[k]&&typeof data[k]==='object'&&!Array.isArray(data[k])))throw Error('STATE_SCHEMA');this.data=data;}
 save(){
  const raw=JSON.stringify(this.data);if(this.memory){this.lastGood=raw;return;}let temp;
  try{if(Buffer.byteLength(raw)>12*1024*1024)throw Error('STATE_TOO_LARGE');
  temp=this.filename+'.'+crypto.randomBytes(6).toString('hex')+'.tmp';
  const fd=fs.openSync(temp,'wx',0o600);try{fs.writeFileSync(fd,raw);fs.fsyncSync(fd);}finally{fs.closeSync(fd);}
  if(fs.existsSync(this.filename)&&!this.skipBackupOnce)fs.copyFileSync(this.filename,this.filename+'.bak');
  fs.renameSync(temp,this.filename);
  this.skipBackupOnce=false;this.lastGood=raw;
  }catch(error){this.data=JSON.parse(this.lastGood);if(temp&&fs.existsSync(temp))fs.unlinkSync(temp);const failed=Error('STATE_WRITE_FAILED');failed.code='STATE_WRITE_FAILED';throw failed;}
 }
 export(){return JSON.parse(JSON.stringify(this.data));}
 restore(value){const before=this.data;try{this.load(JSON.stringify(value));this.save();}catch(e){this.data=before;throw e;}}
 close(save=true){try{if(save)this.save();}finally{if(this.lock!==null){fs.closeSync(this.lock);this.lock=null;fs.unlinkSync(path.join(this.directory,'server.lock'));}}}
}
module.exports={Store};
