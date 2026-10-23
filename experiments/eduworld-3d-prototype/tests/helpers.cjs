'use strict';
const crypto=require('node:crypto');
const {createApplication}=require('../server.cjs'),{Store}=require('../server/store.cjs'),L=require('../src/lessons.js');
class Client{
 constructor(base,{student='',cookies={},keepAlive=true}={}){this.keepAlive=keepAlive;this.base=base;this.student=student;this.cookies=cookies;this.tabId=crypto.randomUUID();}
 async call(route,{method='GET',data,headers={}}={}){
  const response=await fetch(this.base+'/api/'+route,{method,headers:{...(!this.keepAlive?{Connection:'close'}:{}),'X-EduWorld-Request':'1','X-EduWorld-Tab':this.tabId,...(this.student?{'X-EduWorld-Student':this.student}:{}),...Object.keys(this.cookies).length?{Cookie:Object.entries(this.cookies).map(([k,v])=>k+'='+v).join('; ')}:{},...(data!==undefined?{'Content-Type':'application/json'}:{}),...headers},...(data!==undefined?{body:JSON.stringify(data)}:{})});
  for(const cookie of response.headers.getSetCookie()){const first=cookie.split(';')[0],at=first.indexOf('=');this.cookies[first.slice(0,at)]=first.slice(at+1);}
  const value=await response.json();return {status:response.status,value,response};
 }
 async post(route,data,headers={}){return this.call(route,{method:'POST',data,headers});}
 async stream(classId,onState=()=>{}){
  const controller=new AbortController(),url=this.base+'/api/events?'+new URLSearchParams({classId,tabId:this.tabId,...(this.student?{student:this.student}:{})});
  const response=await fetch(url,{headers:{Cookie:Object.entries(this.cookies).map(([k,v])=>k+'='+v).join('; ')},signal:controller.signal});if(response.status!==200){controller.abort();throw Error('Stream '+response.status);}
  const reader=response.body.getReader(),decoder=new TextDecoder();let buffer='',count=0,latest=null,bytes=0;let resolveFirst;const first=new Promise(resolve=>resolveFirst=resolve);
  const pump=(async()=>{try{while(true){const result=await reader.read();if(result.done)break;bytes+=result.value.length;buffer+=decoder.decode(result.value,{stream:true});let at;while((at=buffer.indexOf('\n\n'))>=0){const block=buffer.slice(0,at);buffer=buffer.slice(at+2);const line=block.split('\n').find(s=>s.startsWith('data: '));if(line){latest=JSON.parse(line.slice(6));count++;onState(latest);resolveFirst(latest);}}}}catch(error){if(error.name!=='AbortError'&&controller.signal.aborted===false)throw error;}})();
  return {first,pump,get count(){return count;},get latest(){return latest;},get bytes(){return bytes;},close:async()=>{controller.abort();try{await reader.cancel();await pump;}catch{}}};
 }
}
async function serverFixture(t,{count=2,subject='english',lessonInput=null,options={}}={}){
 const app=createApplication({store:new Store(null,{memory:true}),setupToken:'synthetic-setup-code',...options});await app.listen(0);let closed=false;t.after(async()=>{if(!closed)await app.close();});const base='http://127.0.0.1:'+app.server.address().port,teacher=new Client(base);
 const registration=await teacher.post('register',{username:'teacher.one',name:'합성 교사',pass:'Synthetic-only-password-2026'},{'X-Setup-Token':'synthetic-setup-code'});if(registration.status!==200)throw Error('Setup failed '+registration.value.error);
 const row=(await teacher.post('classes',{title:'합성 학급',names:Array.from({length:count},(_,i)=>'합성 학생 '+(i+1))})).value;
 const lesson=(await teacher.post('lessons',lessonInput||L.defaultLesson(subject))).value;
 const students=[];for(const entry of row.students){const client=new Client(base);const joined=await client.post('join',{classCode:row.code,studentCode:entry.code});client.student=joined.value.actor.id;await client.post('connect',{tabId:client.tabId});students.push(client);}
 const run=(await teacher.post('start',{classId:row.id,lessonId:lesson.id,practice:true})).value.run;
 return {app,base,teacher,row,lesson,students,run,close:async()=>{closed=true;await app.close();}};
}
module.exports={Client,serverFixture};
