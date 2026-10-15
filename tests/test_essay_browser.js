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
