// Runs the actual UI controller with a small DOM harness; no network required.
// These tests do not replace visual verification in a real tablet/browser.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

class Element {
  constructor(tag) { this.tagName=tag.toUpperCase();this.children=[];this.value='';this.textContent='';this.disabled=false;this.dataset={}; }
  append(...nodes) { nodes.forEach(n=>{if(n&&typeof n==='object')n.parentElement=this;this.children.push(n);}); }
  replaceChildren(...nodes) {this.children=[];this.append(...nodes);}
  remove() {if(this.parentElement)this.parentElement.children=this.parentElement.children.filter(n=>n!==this);}
}
function all(root) {return [root,...root.children.filter(n=>n instanceof Element).flatMap(all)];}
function harness(saveRequest,readRequest) {
  const elements={}; ['notice','workspace','auth','identity','logout','login-form'].forEach(id=>elements[id]=new Element('div'));
  const intervals=[],timeouts=[],durations=[];
  const context=vm.createContext({console,document:{body:{dataset:{role:'student'}},getElementById:id=>elements[id],createElement:tag=>new Element(tag)},
    window:{addEventListener(){},removeEventListener(){}},location:{reload(){}},confirm:()=>true,crypto:{randomUUID:require('node:crypto').randomUUID},
    setTimeout:(fn,ms)=>{timeouts.push(fn);durations.push(ms);return timeouts.length;},clearTimeout(){},setInterval:(fn,ms)=>{intervals.push(fn);durations.push(ms);return intervals.length;},clearInterval(){},
    fetch:async(url,options)=>{
      if(url.includes('/session'))return {ok:false,status:401,json:async()=>({error:'login'})};
      if(url.includes('/detail'))return {ok:true,json:async()=>({assignment:{id:'a'},problem:{title:'문제',subject:'과학',body:'이유를 설명하세요'},answer:null,version:null,result:null,history:[]})};
      if(url.includes('/assignments'))return readRequest?readRequest():{ok:true,json:async()=>[]};
      return saveRequest(JSON.parse(options.body));
    }});
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../학생용_프로그램/essay.js'),'utf8'),context);
  return {context,elements,intervals,timeouts,durations};
}

test('AT11 save error keeps input, shows failure, and retries the same receipt',async()=>{
  const requests=[];let first=true;
  const h=harness(async p=>{requests.push(p);if(first){first=false;throw Error('연결 끊김');}return {ok:true,json:async()=>({version:1,saved_at:'2026-10-14T01:00:00Z'})};});
  await vm.runInContext("studentAnswer($('workspace'),'a')",h.context);
  const nodes=all(h.elements.workspace),answer=nodes.find(n=>n.tagName==='TEXTAREA'),retry=nodes.find(n=>n.textContent==='지금 저장·재시도');
  answer.value='잃지 않아야 하는 답안';answer.oninput();
  await retry.onclick();
  assert.equal(answer.value,'잃지 않아야 하는 답안');
  assert.ok(all(h.elements.workspace).some(n=>n.textContent.startsWith('저장 실패:')));
  await retry.onclick();
  assert.equal(requests[0].request_id,requests[1].request_id);
  assert.ok(all(h.elements.workspace).some(n=>n.textContent.startsWith('저장됨')));
});

test('FR12 continuous typing has a 30-second save and 5-second debounce',async()=>{
  const requests=[];
  const h=harness(async p=>{requests.push(p);return {ok:true,json:async()=>({version:requests.length,saved_at:'2026-10-14T01:00:00Z'})};});
  await vm.runInContext("studentAnswer($('workspace'),'a')",h.context);
  const answer=all(h.elements.workspace).find(n=>n.tagName==='TEXTAREA');answer.value='계속 입력한 내용';answer.oninput();
  assert.equal(h.intervals.length,1);assert.equal(h.timeouts.length,1);
  assert.deepEqual(h.durations,[30000,5000]);
  h.intervals[0]();await new Promise(resolve=>setImmediate(resolve));
  assert.equal(requests[0].body,answer.value);assert.equal(requests[0].submit,false);
});

test('FR13 submission waits for acknowledgement and never claims success on failure',async()=>{
  let accept;
  const h=harness(p=>new Promise(resolve=>{accept=()=>resolve({ok:true,json:async()=>({version:1,saved_at:'2026-10-14T01:00:00Z'})});}));
  await vm.runInContext("studentAnswer($('workspace'),'a')",h.context);
  const nodes=all(h.elements.workspace),answer=nodes.find(n=>n.tagName==='TEXTAREA'),submit=nodes.find(n=>n.textContent==='제출하기');
  answer.value='마지막 내용';answer.oninput();const pending=submit.onclick();
  await new Promise(resolve=>setImmediate(resolve));
  assert.ok(!all(h.elements.workspace).some(n=>n.textContent.startsWith('제출 완료')));
  accept();await pending;
  assert.equal(answer.disabled,true);
  assert.ok(all(h.elements.workspace).some(n=>n.textContent.startsWith('제출 완료')));
});

test('transient read failure recovers but a write is never replayed automatically',async()=>{
  let reads=0,writes=0;
  const h=harness(async()=>{writes++;throw Error('write connection lost');},async()=>{
    if(++reads===1)throw Error('temporary read connection loss');
    return {ok:true,json:async()=>[{id:'restored-assignment'}]};
  });
  h.context.setTimeout=setTimeout;
  assert.equal((await vm.runInContext("api('assignments')",h.context))[0].id,'restored-assignment');
  await assert.rejects(vm.runInContext("api('answer',{body:'preserve this draft'})",h.context),/write connection lost/);
  assert.equal(writes,1);
});

test('Teacher Pilot UI: dashboard updates stat cards in-place without recreating DOM nodes',async()=>{
  let dashCount=0;
  const h=harness(async()=>({ok:true,json:async()=>({})}),async()=>({ok:true,json:async()=>[]}));
  vm.runInContext("classId='c1';assignments=[{id:'a1',class_id:'c1',title:'증발 과제',state:'published'}];",h.context);
  h.context.fetch=async(url)=>{
    if(url.includes('/submissions')){
      dashCount++;
      return {ok:true,json:async()=>({students:[{submission_status:'submitted',grading_status:'ungraded'}]})};
    }
    if(url.includes('/students')){
      return {ok:true,json:async()=>Array.from({length:30+dashCount},(_,i)=>({id:'s'+i}))};
    }
    return {ok:true,json:async()=>([])};
  };
  await vm.runInContext("dashboard($('workspace'))",h.context);
  const firstButtons=all(h.elements.workspace).filter(n=>n.tagName==='BUTTON'&&(n.className||'').includes('stat-card'));
  assert.equal(firstButtons.length,5);
  assert.equal(firstButtons[0].textContent,'31 · 학급 학생');
  await h.intervals[h.intervals.length-1]();
  const afterButtons=all(h.elements.workspace).filter(n=>n.tagName==='BUTTON'&&(n.className||'').includes('stat-card'));
  assert.strictEqual(firstButtons[0],afterButtons[0]);
  assert.equal(afterButtons[0].textContent,'32 · 학급 학생');
});

test('Teacher Pilot UI: classView renders compact roster rows and accessible credentialModal on code issue',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}));
  vm.runInContext("classId='c1';classes=[{id:'c1',name:'5-2',owner:true}];",h.context);
  h.context.fetch=async(url,options)=>{
    if(url.includes('/students')&&(!options||options.method!=='POST'))return {ok:true,json:async()=>([{id:'s1',login:'5-2-01',number:1,name:'김민준'}])};
    if(url.includes('/account'))return {ok:true,json:async()=>({login:'5-2-01',code:'ABCD-1234'})};
    return {ok:true,json:async()=>({})};
  };
  await vm.runInContext("classView($('workspace'))",h.context);
  const rows=all(h.elements.workspace).filter(n=>(n.className||'').includes('roster-row'));
  assert.equal(rows.length,1);
  const reissueBtn=all(rows[0]).find(n=>n.tagName==='BUTTON'&&n.textContent==='접속 코드 재발급');
  await reissueBtn.onclick();
  const dialogs=all(h.elements.workspace).filter(n=>n.role==='dialog'&&n.ariaModal==='true');
  assert.equal(dialogs.length,1);
  assert.ok(all(dialogs[0]).some(n=>n.textContent.includes('ABCD-1234')));
  assert.ok(!h.elements.notice.textContent.includes('ABCD-1234'));
  assert.ok(!h.elements.notice.textContent.includes('학생 ID:'));
  const closeBtn=all(dialogs[0]).find(n=>n.tagName==='BUTTON'&&n.textContent==='확인·닫기');
  await closeBtn.onclick();
  assert.equal(all(h.elements.workspace).filter(n=>n.role==='dialog').length,0);
  assert.equal(h.elements.notice.textContent,'');
});

test('Teacher Pilot UI: gradeView renders split-view layout and updates accessible grading stamp',async()=>{
  const savedPayloads=[];
  const h=harness(async()=>({ok:true,json:async()=>({})}));
  h.context.fetch=async(url,options)=>{
    if(url.includes('/history'))return {ok:true,json:async()=>([])};
    if(url.includes('/grade')){
      savedPayloads.push(JSON.parse(options.body));
      return {ok:true,json:async()=>({id:'g1'})};
    }
    if(url.includes('/publish'))return {ok:true,json:async()=>({ok:true})};
    return {ok:true,json:async()=>({})};
  };
  const report={
    assignment:{id:'a1',title:'증발 실험 서술형'},
    problem:{id:'p1',title:'증발 원리',body:'증발을 설명하세요.',model_answer:'모범 답안',evaluation_mode:'score',rubrics:[{id:'r1',label:'핵심 개념',max_score:5,description:'입자 운동 설명'}]},
    students:[]
  };
  const student={student_id:'s1',number:1,name:'김민준',grading_status:'ungraded',version:{id:'v1',body:'물이 수증기로 변해 공기 중으로 날아갑니다.'},grade:null};
  h.context.__report=report;h.context.__student=student;
  await vm.runInContext("gradeView($('workspace'),__report,__student)",h.context);
  const split=all(h.elements.workspace).find(n=>(n.className||'').includes('grading-split-layout'));
  assert.ok(split);
  const stamp=all(split).find(n=>(n.className||'').includes('grading-stamp'));
  assert.ok(stamp);
  assert.equal(stamp.role,'status');
  assert.equal(stamp.textContent,'채점 상태: 미채점');
  const completeBtn=all(split).find(n=>n.tagName==='BUTTON'&&n.textContent==='채점 완료 저장');
  await completeBtn.onclick();
  assert.equal(savedPayloads.at(-1).confirm,true);
  assert.equal(stamp.textContent,'채점 상태: 채점 완료 (공개 전)');
  assert.ok(stamp.className.includes('is-graded'));
});

test('Student Expansion UI: multimodal tabs preserve DOM state and auto-stop microphone on tab switch',async()=>{
  let voiceStopped=0,voiceActive=true;
  const h=harness(async()=>({ok:true,json:async()=>({version:1,saved_at:'2026-10-14T01:00:00Z'})}));
  h.context.renderTouchCanvas=parent=>parent.append(new Element('canvas'));
  h.context.renderVoiceInputComponent=parent=>{
    const v=new Element('div');
    v.stopVoiceListening=()=>{if(!voiceActive)return false;voiceActive=false;voiceStopped++;return true;};
    parent.append(v);
    return v;
  };
  h.context.renderOcrPhotoComponent=parent=>parent.append(new Element('div'));
  await vm.runInContext("studentAnswer($('workspace'),'a')",h.context);
  const tabs=all(h.elements.workspace).filter(n=>n.role==='tab');
  assert.equal(tabs.length,4);
  const steps=all(h.elements.workspace).filter(n=>(n.className||'').includes('step-item'));
  assert.equal(steps.length,4);
  assert.ok(steps[0].className.includes('is-current'));
  const answer=all(h.elements.workspace).find(n=>n.tagName==='TEXTAREA');
  answer.value='탭을 바꿔도 유지되는 서술형 답안';
  answer.oninput();
  assert.ok(steps[0].className.includes('is-done'));
  assert.ok(steps[1].className.includes('is-current'));
  const voiceTab=tabs.find(t=>t.textContent.includes('말로 쓰기'));
  const drawTab=tabs.find(t=>t.textContent.includes('그림·손글씨'));
  const writeTab=tabs.find(t=>t.textContent.includes('글로 쓰기'));
  assert.equal(writeTab.tabIndex,0);
  assert.equal(voiceTab.tabIndex,-1);
  assert.equal(voiceTab.ariaControls,'answer-panel-voice');
  assert.equal(all(h.elements.workspace).find(n=>n.id==='answer-panel-voice').ariaLabelledby,voiceTab.id);
  await voiceTab.onclick();
  assert.equal(voiceTab.ariaSelected,'true');
  assert.equal(voiceTab.tabIndex,0);
  let prevented=false;
  await voiceTab.onkeydown({key:'ArrowRight',preventDefault(){prevented=true;}});
  assert.ok(prevented);
  const photoTab=tabs.find(t=>t.textContent.includes('📷 사진 찍기'));
  assert.equal(photoTab.ariaSelected,'true');
  assert.equal(voiceStopped,1);
  await photoTab.onkeydown({key:'ArrowLeft',preventDefault(){}});
  assert.equal(voiceTab.ariaSelected,'true');
  await voiceTab.onkeydown({key:'End',preventDefault(){}});
  assert.equal(photoTab.ariaSelected,'true');
  await drawTab.onclick();
  assert.equal(voiceStopped,1);
  await writeTab.onclick();
  const answerAfter=all(h.elements.workspace).find(n=>n.tagName==='TEXTAREA');
  assert.strictEqual(answer,answerAfter);
  assert.equal(answerAfter.value,'탭을 바꿔도 유지되는 서술형 답안');
  const submitBtn=all(h.elements.workspace).find(n=>n.tagName==='BUTTON'&&n.textContent==='제출하기');
  await submitBtn.onclick();
  assert.ok(steps[2].className.includes('is-current'));
});

