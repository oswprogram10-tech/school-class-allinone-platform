'use strict';
// Private subprocess I/O only: no HTTP, argv secrets, environment keys or logs.
const crypto=require('node:crypto'),fs=require('node:fs');
try{
  const input=JSON.parse(fs.readFileSync(0,'utf8')),key=Buffer.from(input.key,'base64'),aad=Buffer.from('essay-account-v1:'+input.owner);
  if(key.length!==32)throw Error();
  if(input.decrypt){
    const [iv,tag,body]=input.value.split('.').map(v=>Buffer.from(v,'base64'));
    if(iv.length!==12||tag.length!==16)throw Error();
    const decipher=crypto.createDecipheriv('aes-256-gcm',key,iv);decipher.setAAD(aad);decipher.setAuthTag(tag);
    process.stdout.write(Buffer.concat([decipher.update(body),decipher.final()]).toString('utf8'));
  }else{
    const iv=crypto.randomBytes(12),cipher=crypto.createCipheriv('aes-256-gcm',key,iv);cipher.setAAD(aad);
    const body=Buffer.concat([cipher.update(input.value,'utf8'),cipher.final()]);
    process.stdout.write([iv,cipher.getAuthTag(),body].map(v=>v.toString('base64')).join('.'));
  }
}catch{process.stderr.write('Secret protection failed');process.exitCode=1;}
