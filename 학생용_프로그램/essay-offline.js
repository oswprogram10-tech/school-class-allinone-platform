'use strict';
// Keys exist only in memory. IndexedDB contains AES-GCM ciphertext, not answers.
const EssayOffline = (() => {
  let key=null, owner=null, opening=null;
  const dbName='think-grow-drafts-v1';
  const bytes=value=>Uint8Array.from(atob(value),c=>c.charCodeAt(0));
  const base64=value=>{const data=new Uint8Array(value),chunks=[];for(let i=0;i<data.length;i+=8192)chunks.push(String.fromCharCode(...data.subarray(i,i+8192)));return btoa(chunks.join(''));};
  function database() {
    if(!opening)opening=new Promise((resolve,reject)=>{
      const request=indexedDB.open(dbName,1);
      request.onupgradeneeded=()=>request.result.createObjectStore('drafts',{keyPath:'id'});
      request.onsuccess=()=>{request.result.onversionchange=()=>request.result.close();resolve(request.result);};
      request.onerror=()=>{opening=null;reject(Error('기기 저장 공간을 열지 못했습니다.'));};
    });
    return opening;
  }
  async function transaction(mode,operation) {
    const db=await database();
    return new Promise((resolve,reject)=>{
      const tx=db.transaction('drafts',mode),store=tx.objectStore('drafts');let result;
      tx.oncomplete=()=>resolve(result);tx.onerror=tx.onabort=()=>reject(Error('기기 저장에 실패했습니다. 저장 공간을 확인하세요.'));
      operation(store,value=>{result=value;});
    });
  }
  function aad(id){return new TextEncoder().encode(id);}
  function identity(assignment,client){if(!owner||!key)throw Error('기기 보관을 사용하려면 다시 로그인해 주세요.');return `${owner}:${assignment}:${client}`;}
  async function unlock(user,keyText) {
    if(!globalThis.crypto?.subtle||!globalThis.indexedDB)throw Error('이 브라우저에서는 기기 보관을 사용할 수 없습니다. HTTPS 접속을 확인하세요.');
    const imported=await crypto.subtle.importKey('raw',bytes(keyText),'AES-GCM',false,['encrypt','decrypt']);
    await database();owner=user;key=imported;
  }
  function lock(){owner=null;key=null;}
  async function put(assignment,client,data) {
    const id=identity(assignment,client),user=owner,iv=crypto.getRandomValues(new Uint8Array(12));
    const cipher=await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:aad(id)},key,new TextEncoder().encode(JSON.stringify(data)));
    if(owner!==user||!key)throw Error('로그인이 변경되어 기기 저장을 중단했습니다.');
    await transaction('readwrite',(store)=>store.put({id,owner:user,assignment,client,revision:data.revision,iv:base64(iv),cipher:base64(cipher)}));
  }
  async function list(assignment) {
    if(!owner||!key)return [];
    const user=owner,currentKey=key;
    const records=await transaction('readonly',(store,done)=>{const request=store.getAll();request.onsuccess=()=>done(request.result.filter(r=>r.owner===user&&r.assignment===assignment));});
    const result=[];
    for(const record of records){
      try{const decrypted=await crypto.subtle.decrypt({name:'AES-GCM',iv:bytes(record.iv),additionalData:aad(record.id)},currentKey,bytes(record.cipher));result.push({...JSON.parse(new TextDecoder().decode(decrypted)),client:record.client});}
      catch{throw Error('보관된 답안을 해독하지 못했습니다. 서버 보호키를 확인하세요.');}
    }
    if(owner!==user)return [];
    return result.sort((a,b)=>b.updatedAt-a.updatedAt);
  }
  async function remove(assignment,client,revision) {
    const id=identity(assignment,client);
    await transaction('readwrite',store=>{const r=store.get(id);r.onsuccess=()=>{if(r.result&&r.result.revision===revision)store.delete(id);};});
  }
  async function clear() {
    if(!owner)return;
    const user=owner;
    await transaction('readwrite',store=>{const r=store.openCursor();r.onsuccess=()=>{const cursor=r.result;if(cursor){if(cursor.value.owner===user)cursor.delete();cursor.continue();}};});
  }
  return {unlock,lock,put,list,remove,clear,ready:()=>!!key};
})();
