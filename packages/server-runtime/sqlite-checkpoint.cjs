"use strict";
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),zlib=require('node:zlib');
const {DatabaseSync}=require('node:sqlite');
const MAX_BYTES=8*1024*1024;
function capture(file) {
 const temporary=path.join(path.dirname(file),'snapshot-'+crypto.randomUUID()+'.sqlite');
 const db=new DatabaseSync(file);
 try {
  db.exec("VACUUM INTO '"+temporary.replace(/'/g,"''")+"'");
  const raw=fs.readFileSync(temporary);
  if(raw.length>MAX_BYTES)throw Error('Snapshot capacity exceeded');
  return {format:'sqlite-gzip/1',data:zlib.gzipSync(raw).toString('base64')};
 }finally{db.close();if(fs.existsSync(temporary))fs.unlinkSync(temporary);}
}
function decode(value) {
 if(!value||value.format!=='sqlite-gzip/1'||typeof value.data!=='string'||value.data.length>12*1024*1024||
    !/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(value.data))throw Error('Invalid database checkpoint');
 const raw=zlib.gunzipSync(Buffer.from(value.data,'base64'),{maxOutputLength:MAX_BYTES});
 if(!raw.subarray(0,16).equals(Buffer.from('SQLite format 3\0')))throw Error('Invalid SQLite header');
 return raw;
}
async function restore(file,value,client) {
 const raw=decode(value),temporary=path.join(path.dirname(file),'restore-'+crypto.randomUUID()+'.sqlite');
 let check;
 try {
  fs.writeFileSync(temporary,raw,{flag:'wx',mode:0o600});
  check=new DatabaseSync(temporary,{readOnly:true});
  if(check.prepare('PRAGMA quick_check').get().quick_check!=='ok')throw Error('Invalid SQLite integrity');
  const required=['Teacher','Session','SharedMap','GameSession'];
  const tables=new Set(check.prepare("SELECT name FROM sqlite_master WHERE type='table'").all().map(row=>row.name));
  if(!required.every(name=>tables.has(name)))throw Error('Incompatible database schema');
  check.close();check=null;
  // Cloud runtime only: gameplay is suspended by the state handler until restore
  // succeeds. Local durable databases never enter this replacement path.
  await client.$disconnect();
  const current=new DatabaseSync(file);
  try{current.exec('PRAGMA wal_checkpoint(TRUNCATE)');}finally{current.close();}
  fs.renameSync(temporary,file);
  await client.$connect();
 }finally{if(check)check.close();if(fs.existsSync(temporary))fs.unlinkSync(temporary);}
}
module.exports={capture,restore};
