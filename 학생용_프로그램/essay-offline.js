'use strict';
// Keys exist only in memory. IndexedDB contains AES-GCM ciphertext, not answers
// or assignment text. Snapshot records are an optional single-assignment
// offline copy; course records add a lesson-level manifest and encrypted
// attachments. Student answer media, answer keys, other students' data and
// teacher-only fields are never stored.
const EssayOffline = (() => {
  let key=null, owner=null, opening=null, offlineMode=false;
  const dbName='think-grow-drafts-v1',dbVersion=3;
  const draftStore='drafts',snapshotStore='snapshots',courseStore='courseSnapshots',fileStore='courseFiles',deviceStore='deviceKeys';
  const snapshotTtlMs=7*24*60*60*1000,snapshotMaxBytes=512*1024,snapshotMaxCount=120;
  const courseTtlMs=7*24*60*60*1000,courseMaxBytes=50*1024*1024,accountMaxBytes=150*1024*1024,courseMaxCount=3,fileMaxBytes=2*1024*1024;
  const encoder=new TextEncoder(),decoder=new TextDecoder();
  const bytes=value=>Uint8Array.from(atob(value),c=>c.charCodeAt(0));
  const base64=value=>{const data=new Uint8Array(value),chunks=[];for(let i=0;i<data.length;i+=8192)chunks.push(String.fromCharCode(...data.subarray(i,i+8192)));return btoa(chunks.join(''));};
  const hex=value=>Array.from(new Uint8Array(value),item=>item.toString(16).padStart(2,'0')).join('');
  const aad=id=>encoder.encode(id);
  const textBytes=value=>encoder.encode(value).length;
  function database() {
    if(!opening)opening=new Promise((resolve,reject)=>{
      const request=indexedDB.open(dbName,dbVersion);
      request.onupgradeneeded=()=>{
        const db=request.result;
        if(!db.objectStoreNames.contains(draftStore))db.createObjectStore(draftStore,{keyPath:'id'});
        if(!db.objectStoreNames.contains(snapshotStore))db.createObjectStore(snapshotStore,{keyPath:'id'});
        if(!db.objectStoreNames.contains(courseStore))db.createObjectStore(courseStore,{keyPath:'id'});
        if(!db.objectStoreNames.contains(fileStore))db.createObjectStore(fileStore,{keyPath:'id'});
        if(!db.objectStoreNames.contains(deviceStore))db.createObjectStore(deviceStore,{keyPath:'id'});
      };
      request.onsuccess=()=>{request.result.onversionchange=()=>request.result.close();resolve(request.result);};
      request.onerror=()=>{opening=null;reject(Error('기기 저장 공간을 열지 못했습니다.'));};
      request.onblocked=()=>{opening=null;reject(Error('다른 탭에서 기기 보관을 사용 중입니다. 그 탭을 닫고 다시 시도해 주세요.'));};
    });
    return opening;
  }
  async function transaction(storeName,mode,operation) {
    const db=await database();
    return new Promise((resolve,reject)=>{
      const tx=db.transaction(storeName,mode),store=tx.objectStore(storeName);let result;
      tx.oncomplete=()=>resolve(result);tx.onerror=tx.onabort=()=>reject(Error('기기 저장에 실패했습니다. 저장 공간을 확인하세요.'));
      try{operation(store,value=>{result=value;});}catch(error){try{tx.abort();}catch{}reject(error);}
    });
  }
  function identity(assignment,client){if(!owner||!key)throw Error('기기 보관을 사용하려면 다시 로그인해 주세요.');return `${owner}:${assignment}:${client}`;}
  function snapshotId(assignment){if(!owner||!key)throw Error('기기 보관을 사용하려면 다시 로그인해 주세요.');return `snapshot:${owner}:${assignment}`;}
  function courseId(offering){if(!owner||!key)throw Error('기기 보관을 사용하려면 다시 로그인해 주세요.');return `course:${owner}:${offering}`;}
  function fileId(attachment,sha){if(!owner||!key)throw Error('기기 보관을 사용하려면 다시 로그인해 주세요.');return `file:${owner}:${attachment}:${sha||'unknown'}`;}
  function requireKey(){if(!owner||!key)throw Error('기기 보관을 사용하려면 다시 로그인해 주세요.');}

  async function seal(id,value) {
    const iv=crypto.getRandomValues(new Uint8Array(12));
    const cipher=await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:aad(id)},key,encoder.encode(JSON.stringify(value)));
    return {iv:base64(iv),cipher:base64(cipher)};
  }
  async function openSealed(record,currentKey) {
    const plain=await crypto.subtle.decrypt(
      {name:'AES-GCM',iv:bytes(record.iv),additionalData:aad(record.id)},
      currentKey||key,bytes(record.cipher));
    return JSON.parse(decoder.decode(plain));
  }
  async function getRecord(storeName,id) {
    return transaction(storeName,'readonly',(store,done)=>{const request=store.get(id);request.onsuccess=()=>done(request.result||null);});
  }
  async function putRecord(storeName,value) {
    return transaction(storeName,'readwrite',store=>store.put(value));
  }
  async function deleteRecord(storeName,id) {
    return transaction(storeName,'readwrite',store=>store.delete(id));
  }
  async function deleteIds(storeName,ids) {
    if(!ids.length)return;
    await transaction(storeName,'readwrite',store=>ids.forEach(id=>store.delete(id)));
  }
  async function ownerRows(storeName) {
    if(!owner)return [];
    const user=owner;
    return transaction(storeName,'readonly',(store,done)=>{const request=store.getAll();request.onsuccess=()=>done((request.result||[]).filter(row=>row.owner===user));});
  }
  async function digest(value) {
    return hex(await crypto.subtle.digest('SHA-256',value));
  }

  async function unlock(user,keyText,{remember=true}={}) {
    if(!globalThis.crypto?.subtle||!globalThis.indexedDB)throw Error('이 브라우저에서는 기기 보관을 사용할 수 없습니다. HTTPS 접속을 확인하세요.');
    const userId=typeof user==='string'?user:(user&&user.id);
    if(!userId)throw Error('기기 보관을 사용하려면 다시 로그인해 주세요.');
    const imported=await crypto.subtle.importKey('raw',bytes(keyText),'AES-GCM',false,['encrypt','decrypt']);
    await database();
    if(remember&&user&&typeof user==='object')await rememberDevice(user,keyText);
    owner=userId;key=imported;offlineMode=false;
  }
  async function rememberDevice(user,keyText) {
    const userId=typeof user==='string'?user:user.id;
    const active=await getRecord(deviceStore,'device:active');
    if(active&&active.owner&&active.owner!==userId)await clearOwner(active.owner);
    const deviceKey=await crypto.subtle.generateKey({name:'AES-GCM',length:256},false,['encrypt','decrypt']);
    const iv=crypto.getRandomValues(new Uint8Array(12));
    const wrapped=await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:aad('device:'+userId)},deviceKey,encoder.encode(keyText));
    const now=Date.now();
    await putRecord(deviceStore,{
      id:'device:active',owner:userId,name:(user&&user.name)||'',login:(user&&user.login)||'',
      key:deviceKey,iv:base64(iv),wrapped:base64(wrapped),createdAt:now,expiresAt:now+courseTtlMs
    });
  }
  async function resumeOffline() {
    if(!globalThis.crypto?.subtle||!globalThis.indexedDB)return null;
    const record=await getRecord(deviceStore,'device:active');
    if(!record||!record.key)return null;
    const now=Date.now();
    if(!record.expiresAt||record.expiresAt<=now){
      await clearOwner(record.owner);
      return null;
    }
    let keyText;
    try{
      const plain=await crypto.subtle.decrypt({name:'AES-GCM',iv:bytes(record.iv),additionalData:aad('device:'+record.owner)},record.key,bytes(record.wrapped));
      keyText=decoder.decode(plain);
    }catch{
      await clearOwner(record.owner);
      throw Error('기기 보관 키를 해제하지 못했습니다. 온라인에서 다시 준비해 주세요.');
    }
    const imported=await crypto.subtle.importKey('raw',bytes(keyText),'AES-GCM',false,['encrypt','decrypt']);
    owner=record.owner;key=imported;offlineMode=true;
    return {user:{id:record.owner,name:record.name||'',login:record.login||'',role:'student'},expiresAt:record.expiresAt};
  }
  function lock(){owner=null;key=null;offlineMode=false;}
  function isOffline(){return offlineMode;}
  async function forgetDevice() {
    const record=await getRecord(deviceStore,'device:active');
    if(record)await clearOwner(record.owner);
    else await deleteRecord(deviceStore,'device:active');
  }
  async function clearOwner(userId) {
    if(!userId)return;
    for(const storeName of [draftStore,snapshotStore,courseStore,fileStore,deviceStore]){
      await transaction(storeName,'readwrite',store=>{const r=store.openCursor();r.onsuccess=()=>{const cursor=r.result;if(cursor){if(cursor.value.owner===userId)cursor.delete();cursor.continue();}};});
    }
  }

  async function put(assignment,client,data) {
    const id=identity(assignment,client),user=owner,iv=crypto.getRandomValues(new Uint8Array(12));
    const cipher=await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:aad(id)},key,encoder.encode(JSON.stringify(data)));
    if(owner!==user||!key)throw Error('로그인이 변경되어 기기 저장을 중단했습니다.');
    await transaction(draftStore,'readwrite',(store)=>store.put({id,owner:user,assignment,client,revision:data.revision,iv:base64(iv),cipher:base64(cipher)}));
  }
  async function list(assignment) {
    if(!owner||!key)return [];
    const user=owner,currentKey=key;
    const records=await transaction(draftStore,'readonly',(store,done)=>{const request=store.getAll();request.onsuccess=()=>done(request.result.filter(r=>r.owner===user&&r.assignment===assignment));});
    const result=[];
    for(const record of records){
      try{const decrypted=await crypto.subtle.decrypt({name:'AES-GCM',iv:bytes(record.iv),additionalData:aad(record.id)},currentKey,bytes(record.cipher));result.push({...JSON.parse(decoder.decode(decrypted)),client:record.client});}
      catch{throw Error('보관된 답안을 해독하지 못했습니다. 서버 보호키를 확인하세요.');}
    }
    if(owner!==user)return [];
    return result.sort((a,b)=>b.updatedAt-a.updatedAt);
  }
  async function allDrafts() {
    if(!owner||!key)return [];
    const user=owner,currentKey=key,rows=await ownerRows(draftStore),result=[];
    for(const record of rows){
      try{const value=await openSealed(record,currentKey);result.push({...value,assignment:record.assignment,client:record.client});}
      catch{result.push({assignment:record.assignment,client:record.client,corrupt:true});}
    }
    if(owner!==user)return [];
    return result;
  }
  async function pendingDrafts() {
    return (await allDrafts()).filter(record=>record.pending&&!record.corrupt);
  }
  async function remove(assignment,client,revision) {
    const id=identity(assignment,client);
    await transaction(draftStore,'readwrite',store=>{const r=store.get(id);r.onsuccess=()=>{if(r.result&&r.result.revision===revision)store.delete(id);};});
  }

  function cleanText(value,limit){
    return typeof value==='string'?value.slice(0,limit):'';
  }
  const secretKeys=new Set(['correct_answer','correct_option_id','correct_answers','canonical_answer','acceptable_answers','answer_key','answer_keys','explanation','model_answer','pairs','solution','teacher_memo']);
  function stripSecrets(value) {
    if(Array.isArray(value))return value.map(stripSecrets);
    if(!value||typeof value!=='object')return value;
    const clean={};
    for(const [key,item] of Object.entries(value)){
      if(secretKeys.has(key))continue;
      clean[key]=stripSecrets(item);
    }
    return clean;
  }
  function projectAssignment(detail, assignmentId) {
    // This allowlist is the offline student projection. Attachments are stored
    // separately as encrypted bytes and referenced by the course manifest.
    const source=detail&&typeof detail==='object'?detail:{};
    const assignment=source.assignment&&typeof source.assignment==='object'?source.assignment:{};
    const problem=source.problem&&typeof source.problem==='object'?source.problem:{};
    const learning=problem.learning&&typeof problem.learning==='object'?problem.learning:null;
    const answer=source.answer&&typeof source.answer==='object'?source.answer:null;
    const version=source.version&&typeof source.version==='object'?source.version:null;
    const result=source.result&&typeof source.result==='object'?source.result:null;
    return {
      schema:1,
      assignment:{
        id:cleanText(assignment.id,200)||cleanText(assignmentId,200),
        problem_id:cleanText(assignment.problem_id,200),
        class_id:cleanText(assignment.class_id,200),
        starts_at:assignment.starts_at||null,
        due_at:assignment.due_at||null,
        allow_late:assignment.allow_late===true,
        status:cleanText(assignment.status,40)||'published',
        state:cleanText(assignment.state,40),
        original_due_at:assignment.original_due_at||null,
        has_extension:assignment.has_extension===true,
        allow_resubmission:assignment.allow_resubmission===true,
        deadline_extended:assignment.deadline_extended===true
      },
      problem:{
        id:cleanText(problem.id,200),
        title:cleanText(problem.title,300),
        subject:cleanText(problem.subject,200),
        body:cleanText(problem.body,20000),
        question_type:cleanText(problem.question_type,40)||'essay',
        question_config:stripSecrets(problem.question_config&&typeof problem.question_config==='object'?problem.question_config:{}),
        char_limit:Number.isInteger(problem.char_limit)&&problem.char_limit>0?problem.char_limit:null,
        hint:cleanText(problem.hint,5000),
        show_hint:problem.show_hint!==false,
        rubrics:Array.isArray(problem.rubrics)?problem.rubrics.filter(row=>row&&typeof row==='object'&&row.id).map(row=>({
          id:cleanText(row.id,200),
          label:cleanText(row.label,300),
          max_score:Number(row.max_score)||0,
          student_description:cleanText(row.student_description,5000)
        })):[],
        learning:learning?{
          version:Number(learning.version)||1,
          standards:Array.isArray(learning.standards)?learning.standards.slice(0,60).filter(row=>row&&typeof row==='object').map(row=>({
            code:cleanText(row.code,120),body:cleanText(row.body,5000),subject:cleanText(row.subject,120),
            grade_band:cleanText(row.grade_band,120),content_area:cleanText(row.content_area,120),
            source_location:cleanText(row.source_location,300),release:row.release&&typeof row.release==='object'?stripSecrets(row.release):null
          })):[],
          scaffold:learning.scaffold&&typeof learning.scaffold==='object'?{
            keywords:Array.isArray(learning.scaffold.keywords)?learning.scaffold.keywords.slice(0,60).map(value=>cleanText(value,200)):[],
            graphic_organizer:cleanText(learning.scaffold.graphic_organizer,5000),
            sentence_starters:Array.isArray(learning.scaffold.sentence_starters)?learning.scaffold.sentence_starters.slice(0,30).map(value=>cleanText(value,500)):[]
          }:null
        }:null
      },
      answer:answer?{
        current_version:Number(answer.current_version)||0,
        submission_status:cleanText(answer.submission_status,40)||'not_started'
      }:null,
      version:version?{
        body:cleanText(version.body,20000),
        structured_answer:version.structured_answer&&typeof version.structured_answer==='object'?version.structured_answer:null,
        version:Number(version.version)||0,
        saved_at:version.saved_at||null,
        submitted_at:version.submitted_at||null
      }:null,
      result:result?{
        level:cleanText(result.level,200),
        total_score:Number.isFinite(result.total_score)?result.total_score:null,
        feedback:cleanText(result.feedback,20000),
        scores:result.scores&&typeof result.scores==='object'?result.scores:{},
        created_at:result.created_at||null
      }:null,
      history:[],
      navigation:[]
    };
  }

  async function rawSnapshots() {
    return ownerRows(snapshotStore);
  }
  async function courseManifests() {
    if(!owner||!key)return [];
    const user=owner,currentKey=key,rows=await ownerRows(courseStore),result=[];
    for(const record of rows){
      if(!record.expiresAt||record.expiresAt<=Date.now())continue;
      try{result.push({record,value:await openSealed(record,currentKey)});}
      catch{result.push({record,value:null});}
    }
    if(owner!==user)return [];
    return result;
  }
  async function protectedSnapshotIds() {
    const ids=new Set();
    for(const {value} of await courseManifests()){
      for(const id of value?.assignment_ids||[])ids.add(snapshotId(id));
    }
    return ids;
  }
  async function pruneSnapshots(protect=[]) {
    if(!owner||!key)return;
    const rows=await rawSnapshots(),now=Date.now(),keep=new Set(protect.map(snapshotId));
    for(const id of await protectedSnapshotIds())keep.add(id);
    rows.sort((left,right)=>(right.savedAt||0)-(left.savedAt||0));
    const expired=rows.filter((row,index)=>!row.expiresAt||row.expiresAt<=now||(index>=snapshotMaxCount&&!keep.has(row.id))).map(row=>row.id);
    if(expired.length)await deleteIds(snapshotStore,expired);
  }
  async function putSnapshot(assignment,data,{protect=[]}={}) {
    requireKey();
    if(!assignment||!data||typeof data!=='object')throw Error('오프라인에 보관할 과제 정보가 올바르지 않습니다.');
    const serialized=JSON.stringify(data);
    if(textBytes(serialized)>snapshotMaxBytes)throw Error('오프라인 보관본은 512KB까지 저장할 수 있습니다.');
    const id=snapshotId(assignment),user=owner,now=Date.now(),iv=crypto.getRandomValues(new Uint8Array(12));
    const cipher=await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:aad(id)},key,encoder.encode(serialized));
    if(owner!==user||!key)throw Error('로그인이 변경되어 기기 저장을 중단했습니다.');
    await transaction(snapshotStore,'readwrite',store=>store.put({
      id,owner:user,kind:'assignment-snapshot',assignment,savedAt:now,
      expiresAt:now+snapshotTtlMs,bytes:textBytes(serialized),iv:base64(iv),cipher:base64(cipher)
    }));
    await pruneSnapshots(protect);
  }
  async function cache(detail,assignment) {
    await putSnapshot(assignment,projectAssignment(detail,assignment));
  }
  async function getSnapshot(assignment) {
    if(!owner||!key)return null;
    const id=snapshotId(assignment),user=owner,currentKey=key,now=Date.now();
    const record=await getRecord(snapshotStore,id);
    if(!record||record.owner!==user)return null;
    if(!record.expiresAt||record.expiresAt<=now){
      await deleteIds(snapshotStore,[record.id]);
      return null;
    }
    let value;
    try{value=await openSealed(record,currentKey);}
    catch{throw Error('오프라인 보관본을 해독하지 못했습니다. 기기를 다시 등록하려면 로그인 후 보관본을 삭제해 주세요.');}
    if(owner!==user)return null;
    return {...value,savedAt:new Date(record.savedAt).toISOString(),expiresAt:new Date(record.expiresAt).toISOString(),offline:true};
  }
  async function listSnapshots() {
    if(!owner||!key)return [];
    const user=owner,currentKey=key,now=Date.now(),rows=await rawSnapshots(),result=[],expired=[];
    for(const record of rows){
      if(!record.expiresAt||record.expiresAt<=now){expired.push(record.id);continue;}
      try{
        const value=await openSealed(record,currentKey);
        result.push({
          assignmentId:record.assignment,
          title:value?.problem?.title||'',
          subject:value?.problem?.subject||'',
          dueAt:value?.assignment?.due_at||null,
          state:value?.assignment?.state||'',
          submissionStatus:value?.answer?.submission_status||'not_started',
          savedAt:record.savedAt,
          expiresAt:record.expiresAt,
          course:value?.course||null,
          corrupt:false
        });
      }catch{
        result.push({assignmentId:record.assignment,title:'',subject:'',dueAt:null,state:'',submissionStatus:'',savedAt:record.savedAt,expiresAt:record.expiresAt,corrupt:true});
      }
    }
    if(owner!==user)return [];
    if(expired.length)await deleteIds(snapshotStore,expired);
    return result.sort((left,right)=>(right.savedAt||0)-(left.savedAt||0));
  }
  async function removeSnapshot(assignment) {
    if(!owner||!key)return;
    await deleteIds(snapshotStore,[snapshotId(assignment)]);
  }

  function attachmentList(assignments) {
    const result=[];
    for(const [assignmentId,detail] of Object.entries(assignments||{})){
      const rows=Array.isArray(detail?.problem?.attachments)?detail.problem.attachments:[];
      for(const row of rows){
        if(!row||!row.id)continue;
        result.push({
          attachment_id:String(row.id),assignment_id:assignmentId,
          name:String(row.name||'첨부'),mime:String(row.mime||'application/octet-stream'),
          bytes:Math.max(0,Number(row.bytes||row.byte_size)||0),
          sha256:String(row.sha256||'').toLowerCase()
        });
      }
    }
    return result;
  }
  async function missingFiles(offering,assignments) {
    if(!owner||!key)return attachmentList(assignments);
    const wanted=attachmentList(assignments),result=[];
    for(const item of wanted){
      const record=await getRecord(fileStore,fileId(item.attachment_id,item.sha256));
      if(!record||record.owner!==owner||!record.expiresAt||record.expiresAt<=Date.now())result.push(item);
    }
    return result;
  }
  async function courseRecords() {
    return ownerRows(courseStore);
  }
  async function courseSummaries() {
    const now=Date.now(),rows=await courseRecords(),result=[],expired=[];
    for(const record of rows){
      if(!record.expiresAt||record.expiresAt<=now){expired.push(record.id);continue;}
      try{
        const value=await openSealed(record);
        result.push({
          id:record.offering,title:value?.offering?.title||'오프라인 수업',
          subject:value?.offering?.subject||'',gradeBand:value?.offering?.grade_band||'',
          savedAt:record.savedAt,expiresAt:record.expiresAt,bytes:Number(value?.bytes||record.bytes||0),
          fileCount:(value?.files||[]).filter(file=>file.stored).length,
          omittedCount:(value?.omitted_files||[]).length,
          assignmentCount:(value?.assignment_ids||[]).length,
          remoteStatus:value?.remote_status||'published',corrupt:false
        });
      }catch{
        result.push({id:record.offering,title:'읽을 수 없는 오프라인 수업',savedAt:record.savedAt,expiresAt:record.expiresAt,bytes:Number(record.bytes||0),fileCount:0,omittedCount:0,assignmentCount:0,remoteStatus:'corrupt',corrupt:true});
      }
    }
    if(expired.length)for(const id of expired){const record=rows.find(row=>row.id===id);if(record)await removeCourseRecord(record);}
    return result.sort((left,right)=>(right.savedAt||0)-(left.savedAt||0));
  }
  async function accountBytes() {
    return (await courseSummaries()).reduce((sum,item)=>sum+Number(item.bytes||0),0);
  }
  async function removeCourseRecord(record) {
    if(!record)return;
    let value=null;
    try{value=await openSealed(record);}catch{value=null;}
    for(const file of value?.files||[]){
      if(!file.stored)continue;
      const id=fileId(file.attachment_id,file.sha256);
      const stored=await getRecord(fileStore,id);
      if(!stored||stored.owner!==record.owner)continue;
      const refs=(stored.refs||[]).filter(ref=>ref!==record.id);
      if(refs.length)await putRecord(fileStore,{...stored,refs});
      else await deleteRecord(fileStore,id);
    }
    await deleteRecord(courseStore,record.id);
  }
  async function removeCourse(offering) {
    if(!owner||!key)return;
    const id=courseId(offering),record=await getRecord(courseStore,id);
    if(!record)return;
    await removeCourseRecord(record);
  }
  async function prepareCourse(offering,assignments,files=[],omitted=[]) {
    requireKey();
    if(!offering||!offering.id)throw Error('오프라인으로 준비할 수업 정보가 올바르지 않습니다.');
    const id=courseId(offering.id),now=Date.now();
    const existing=await courseSummaries();
    if(!existing.some(row=>row.id===offering.id)&&existing.length>=courseMaxCount)throw Error(`오프라인 수업은 ${courseMaxCount}개까지 보관할 수 있습니다. 기존 수업을 하나 삭제해 주세요.`);
    const assignmentIds=Object.keys(assignments||{});
    const provided=new Map((files||[]).filter(file=>file&&file.attachment_id).map(file=>[`${file.attachment_id}|${file.sha256||''}`,file]));
    const reasons=new Map((omitted||[]).filter(file=>file&&file.attachment_id).map(file=>[`${file.attachment_id}|${file.sha256||''}`,file.reason||'첨부를 내려받지 못했습니다.']));
    const projections={};
    for(const assignmentId of assignmentIds){
      const projected=projectAssignment(assignments[assignmentId],assignmentId);
      projections[assignmentId]=projected;
      await putSnapshot(assignmentId,projected,{protect:assignmentIds});
    }
    const text=textBytes(JSON.stringify({
      offering:{id:offering.id,title:offering.title||'',subject:offering.subject||'',grade_band:offering.grade_band||'',overview:offering.overview||'',class_id:offering.class_id||'',template_revision:offering.template_revision||0,published_at:offering.published_at||null},
      units:Array.isArray(offering.units)?offering.units:[],projections
    }));
    const other=(await courseSummaries()).filter(row=>row.id!==offering.id).reduce((sum,row)=>sum+Number(row.bytes||0),0);
    const budget=Math.max(0,Math.min(courseMaxBytes,accountMaxBytes-other)-text);
    const wanted=attachmentList(assignments);
    const fileRows=[],storedFiles=[],omittedFiles=[];
    let used=0;
    for(const item of wanted){
      const lookup=`${item.attachment_id}|${item.sha256}`,existingRecord=await getRecord(fileStore,fileId(item.attachment_id,item.sha256));
      const stored=existingRecord&&existingRecord.owner===owner&&existingRecord.expiresAt>now?existingRecord:null;
      const size=Number(stored?.bytes||item.bytes||0);
      if(used+size>budget){
        const reason='수업·기기 저장 한도를 넘어 첨부를 저장하지 않았습니다.';
        fileRows.push({...item,stored:false,reason});omittedFiles.push({...item,reason});continue;
      }
      if(stored){
        const refs=Array.from(new Set([...(stored.refs||[]),id]));
        await putRecord(fileStore,{...stored,refs,expiresAt:now+courseTtlMs});
        const row={...item,stored:true};
        used+=size;storedFiles.push(row);fileRows.push(row);
        continue;
      }
      const supplied=provided.get(lookup);
      if(!supplied){
        const reason=reasons.get(lookup)||'첨부를 내려받지 못했습니다.';
        fileRows.push({...item,stored:false,reason});omittedFiles.push({...item,reason});
        continue;
      }
      const content=supplied.bytes instanceof Uint8Array?supplied.bytes:new Uint8Array(supplied.bytes||[]);
      if(content.byteLength>fileMaxBytes){
        const reason=`첨부는 파일당 ${Math.round(fileMaxBytes/1024/1024)}MB까지 저장할 수 있습니다.`;
        fileRows.push({...item,stored:false,reason});omittedFiles.push({...item,reason});continue;
      }
      const actual=await digest(content);
      if(item.sha256&&actual!==item.sha256){
        const reason='첨부 파일 검증에 실패했습니다. 다시 준비해 주세요.';
        fileRows.push({...item,stored:false,reason});omittedFiles.push({...item,reason});continue;
      }
      const fileKey=fileId(item.attachment_id,actual),iv=crypto.getRandomValues(new Uint8Array(12));
      const cipher=await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:aad(fileKey)},key,content);
      await putRecord(fileStore,{
        id:fileKey,owner,attachment:item.attachment_id,assignment_id:item.assignment_id,
        mime:item.mime,sha256:actual,bytes:content.byteLength,
        savedAt:now,expiresAt:now+courseTtlMs,refs:[id],iv:base64(iv),cipher:base64(cipher)
      });
      const row={...item,sha256:actual,stored:true};
      used+=content.byteLength;storedFiles.push(row);fileRows.push(row);
    }
    const units=JSON.parse(JSON.stringify(Array.isArray(offering.units)?offering.units:[]));
    for(const unit of units){
      for(const session of unit.sessions||[]){
        for(const item of session.items||[]){
          if(item.kind==='assignment'){
            const detail=assignments[item.assignment_id];
            item.snapshot_id=item.assignment_id?snapshotId(item.assignment_id):'';
            item.title=detail?.problem?.title||item.label||'';
            item.attachments=wanted.filter(file=>file.assignment_id===item.assignment_id).map(file=>{
              const stored=storedFiles.find(row=>row.attachment_id===file.attachment_id);
              return stored||omittedFiles.find(row=>row.attachment_id===file.attachment_id)||{...file,stored:false,reason:'첨부를 내려받지 못했습니다.'};
            });
          }else if(item.kind==='inquiry'||item.kind==='game'||item.kind==='quest'){
            item.offline='online_only';
          }
        }
      }
    }
    const fileBytes=storedFiles.reduce((sum,file)=>sum+Number(file.bytes||0),0);
    const total=text+fileBytes;
    const manifest={
      schema:1,offering:{id:offering.id,title:offering.title||'',subject:offering.subject||'',grade_band:offering.grade_band||'',overview:offering.overview||'',class_id:offering.class_id||'',template_revision:offering.template_revision||0,published_at:offering.published_at||null},
      units,assignment_ids:assignmentIds,files:fileRows,omitted_files:omittedFiles,
      bytes:total,textBytes:text,preparedAt:now,updatedAt:now,remote_status:'published'
    };
    const sealed=await seal(id,manifest);
    await putRecord(courseStore,{id,owner,offering:offering.id,savedAt:now,expiresAt:now+courseTtlMs,bytes:total,...sealed});
    return {id:offering.id,bytes:total,textBytes:text,storedFiles:storedFiles.length,omittedFiles,assignmentCount:assignmentIds.length};
  }
  async function getCourse(offering) {
    if(!owner||!key)return null;
    const id=courseId(offering),record=await getRecord(courseStore,id),now=Date.now();
    if(!record||record.owner!==owner)return null;
    if(!record.expiresAt||record.expiresAt<=now){await removeCourseRecord(record);return null;}
    let value;
    try{value=await openSealed(record);}
    catch{throw Error('오프라인 수업을 해독하지 못했습니다. 온라인에서 다시 준비해 주세요.');}
    const assignments={};
    for(const assignmentId of value.assignment_ids||[]){
      try{assignments[assignmentId]=await getSnapshot(assignmentId);}catch{assignments[assignmentId]=null;}
    }
    return {...value,id:record.offering,savedAt:record.savedAt,expiresAt:record.expiresAt,offline:true,assignments};
  }
  async function setRemoteStatus(offering,status) {
    const id=courseId(offering),record=await getRecord(courseStore,id);
    if(!record)return;
    const value=await openSealed(record);
    value.remote_status=status;value.updatedAt=Date.now();
    const sealed=await seal(id,value);
    await putRecord(courseStore,{...record,...sealed});
  }
  async function getFile(attachment,sha,fallbackName) {
    if(!owner||!key)return null;
    const record=await getRecord(fileStore,fileId(attachment,sha)),now=Date.now();
    if(!record||record.owner!==owner||!record.expiresAt||record.expiresAt<=now)return null;
    const content=await crypto.subtle.decrypt({name:'AES-GCM',iv:bytes(record.iv),additionalData:aad(record.id)},key,bytes(record.cipher));
    return {bytes:new Uint8Array(content),mime:record.mime||'application/octet-stream',name:fallbackName||'첨부'};
  }
  async function clear() {
    if(!owner)return;
    const user=owner;
    await clearOwner(user);
    const active=await getRecord(deviceStore,'device:active');
    if(active&&active.owner===user)await deleteRecord(deviceStore,'device:active');
  }

  return {
    unlock,lock,resumeOffline,isOffline,rememberDevice,forgetDevice,
    put,list,allDrafts,pendingDrafts,remove,
    putSnapshot,cache,getSnapshot,listSnapshots,removeSnapshot,
    prepareCourse,getCourse,courseSummaries,missingFiles,removeCourse,setRemoteStatus,accountBytes,getFile,
    clear,projectAssignment,snapshotTtlMs,courseTtlMs,courseMaxBytes,accountMaxBytes,courseMaxCount,fileMaxBytes,
    ready:()=>!!key
  };
})();
