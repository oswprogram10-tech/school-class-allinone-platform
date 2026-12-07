// Runs the actual UI controller with a small DOM harness; no network required.
// These tests do not replace visual verification in a real tablet/browser.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

class Element {
  constructor(tag) { this.tagName=tag.toUpperCase();this.children=[];this.value='';this.textContent='';this.disabled=false;this.dataset={};this.style={}; }
  append(...nodes) { nodes.forEach(n=>{if(n&&typeof n==='object')n.parentElement=this;this.children.push(n);}); }
  prepend(...nodes) { nodes.slice().reverse().forEach(n=>{if(n&&typeof n==='object')n.parentElement=this;this.children.unshift(n);}); }
  replaceChildren(...nodes) {this.children=[];this.append(...nodes);}
  remove() {if(this.parentElement)this.parentElement.children=this.parentElement.children.filter(n=>n!==this);}
  dispatchEvent(evt) { if(evt&&evt.type==='input'&&typeof this.oninput==='function') this.oninput(evt); }
  addEventListener(type, fn) { (this.listeners = this.listeners || {})[type] = fn; }
  setAttribute(k, v) { this[k] = v; }
  getAttribute(k) { return this[k]; }
  querySelector(sel) {
    const match = sel.toUpperCase();
    const search = (node) => {
      for (const child of node.children) {
        if (child instanceof Element) {
          if (child.tagName === match || (sel === 'button:not([type]),button[type="submit"]' && child.tagName === 'BUTTON' && (!child.type || child.type === 'submit')) || (sel.startsWith('.') && (child.className || '').split(' ').includes(sel.slice(1)))) return child;
          const res = search(child);
          if (res) return res;
        }
      }
      return null;
    };
    return search(this);
  }
  querySelectorAll(sel) {
    const match = sel.toUpperCase();
    const results = [];
    const search = (node) => {
      for (const child of node.children) {
        if (child instanceof Element) {
          if (child.tagName === match || (sel.startsWith('.') && (child.className || '').split(' ').includes(sel.slice(1)))) results.push(child);
          search(child);
        }
      }
    };
    search(this);
    return results;
  }
}
function all(root) {return [root,...root.children.filter(n=>n instanceof Element).flatMap(all)];}
async function openNewProblem(h) {
  const btn=all(h.elements.workspace).find(n=>n.tagName==='BUTTON'&&n.textContent==='새 문제 만들기');
  assert.ok(btn,'새 문제 만들기 button');
  await btn.onclick();
}
function harness(saveRequest,readRequest,role='student',leadingButton=false) {
  const elements={}; ['notice','workspace','auth','identity','logout','login-form','register-form','recovery-form'].forEach(id=>{
    elements[id]=new Element('div');
    elements[id].append(new Element('button'));
  });
  if(leadingButton){
    const eye=new Element('button');eye.type='button';eye.disabled=true;
    elements['login-form'].children[0].disabled=true;
    elements['login-form'].prepend(eye);
  }
  const intervals=[],timeouts=[],durations=[];
  const context=vm.createContext({console,document:{body:{dataset:{role}},getElementById:id=>elements[id],createElement:tag=>new Element(tag),createElementNS:(ns,tag)=>new Element(tag),createTextNode:text=>{const e=new Element('span');e.textContent=text;return e;}},
    window:{addEventListener(){},removeEventListener(){}},location:{reload(){}},navigator:{onLine:true},confirm:()=>true,appConfirm:async()=>true,appAlert(){},appPrompt:async(_m,o)=>o?.value??'',crypto:{randomUUID:require('node:crypto').randomUUID},
    setTimeout:(fn,ms)=>{timeouts.push(fn);durations.push(ms);return timeouts.length;},clearTimeout(){},setInterval:(fn,ms)=>{intervals.push(fn);durations.push(ms);return intervals.length;},clearInterval(){},
    fetch:async(url,options)=>{
      if(url.includes('/session'))return {ok:false,status:401,json:async()=>({error:'login'})};
      if(url.includes('/detail'))return {ok:true,json:async()=>({assignment:{id:'a'},problem:{title:'문제',subject:'과학',body:'이유를 설명하세요'},answer:null,version:null,result:null,history:[]})};
      if(url.includes('/assignments'))return readRequest?readRequest():{ok:true,json:async()=>[]};
      return saveRequest(JSON.parse(options.body));
    }});
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../학생용_프로그램/essay.js'),'utf8'),context);
  // Page order: essay-dashboard.js (dashboard()) runs right after essay.js (plan 5-3).
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../학생용_프로그램/essay-dashboard.js'),'utf8'),context);
  // Then essay-weekly-calendar.js (weeklyCalendarView()), as in the bundle (plan 5-3).
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../학생용_프로그램/essay-weekly-calendar.js'),'utf8'),context);
  // Then essay-problem.js (problemView()), as in the bundle (plan 5-3).
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../학생용_프로그램/essay-problem.js'),'utf8'),context);
  // Then essay-ai-authoring.js (openAIAuthoringModal()), as in the bundle (plan 5-3).
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../학생용_프로그램/essay-ai-authoring.js'),'utf8'),context);
  // Then essay-student-answer.js (studentAnswer()), as in the bundle (plan 5-3).
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../학생용_프로그램/essay-student-answer.js'),'utf8'),context);
  // Then essay-student-home.js (studentHome()), as in the bundle (plan 5-3).
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../학생용_프로그램/essay-student-home.js'),'utf8'),context);
  return {context,elements,intervals,timeouts,durations};
}

test('login initialization enables the submit button when a non-submit button precedes it',()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}),null,'student',true);
  const [eye,submit]=h.elements['login-form'].children;
  assert.equal(eye.disabled,true);
  assert.equal(submit.disabled,false);
});

// Harness for the standalone classroom-toolkit script: a real Element body so the
// panel/receiver can append nodes, a canvas stub, and a fetch recorder.
function toolkitHarness(role, fetchImpl, scope) {
  const body = new Element('body');
  body.dataset = { role, toolkitScope: scope || '' };
  const ids = {};
  const intervals = [], durations = [], requests = [];
  const context = vm.createContext({
    console,
    document: {
      body,
      readyState: 'complete',
      getElementById: id => ids[id] || null,
      createElement: tag => {
        const node = new Element(tag);
        if (tag === 'canvas') {
          node.width = 0; node.height = 0;
          node.getContext = () => ({
            clearRect() {}, fillRect() {}, beginPath() {}, moveTo() {}, lineTo() {}, stroke() {},
          });
          node.getBoundingClientRect = () => ({ left: 0, top: 0, width: 520, height: 300 });
        }
        return node;
      },
      addEventListener() {},
    },
    window: {},
    setTimeout: () => 0,
    clearTimeout() {},
    setInterval: (fn, ms) => { intervals.push(fn); durations.push(ms); return intervals.length; },
    clearInterval() {},
    fetch: async (url, options) => {
      requests.push({ url, options, body: options && options.body ? JSON.parse(options.body) : null });
      return fetchImpl(url, options);
    },
  });
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../학생용_프로그램/essay-toolkit.js'),'utf8'),context);
  return {context,body,ids,intervals,durations,requests};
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

test('saved attachment remains in the next draft and final submission',async()=>{
  const requests=[];
  const h=harness(async p=>{requests.push(p);return {ok:true,json:async()=>({version:requests.length,saved_at:'2026-10-14T01:00:00Z'})};});
  let attach;
  h.context.renderTouchCanvas=(_parent,_id,callback)=>{attach=callback;};
  await vm.runInContext("studentAnswer($('workspace'),'a')",h.context);
  attach('drawing-1');
  const nodes=all(h.elements.workspace),answer=nodes.find(n=>n.tagName==='TEXTAREA');
  await nodes.find(n=>n.textContent==='지금 저장·재시도').onclick();
  answer.value='설명을 추가';answer.oninput();
  await nodes.find(n=>n.textContent==='지금 저장·재시도').onclick();
  await nodes.find(n=>n.textContent==='제출하기').onclick();
  assert.equal(requests.length,3);
  for(const request of requests)assert.deepEqual(request.media_ids,['drawing-1']);
  assert.equal(requests[2].submit,true);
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

test('student start screen shows menu items as tiles and returns to them',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}));
  vm.runInContext("assignments=[{id:'a1',title:'관찰 기록',state:'active',submission_status:'',due_at:'2026-11-08T06:00:00Z'},{id:'a2',title:'끝난 과제',state:'active',submission_status:'submitted'}]",h.context);
  await vm.runInContext("render('student-start')",h.context);
  const tiles=()=>all(h.elements.workspace).filter(n=>String(n.className||'').split(' ').includes('metro-tile'));
  const labels=tiles().map(n=>n['aria-label']);
  assert.ok(labels.some(l=>l.startsWith('과제 목록, 해야 할 과제 1개, 다음 마감 관찰 기록')),labels.join(' | '));
  assert.ok(labels.some(l=>l.startsWith('주간 일정')));
  assert.ok(labels.some(l=>l.startsWith('함께 탐구실')));
  assert.equal(new Set(tiles().map(n=>n.dataset.metroKey)).size,tiles().length,'each tile has its own return key');
  const home=tiles().find(n=>n.dataset.metroKey==='tile:student-home');
  assert.ok(String(home.className).includes('metro-wide'));
  await home.onclick();
  assert.ok(all(h.elements.workspace).some(n=>n.textContent==='오늘의 과제·학습 기록'));
  await new Promise(resolve=>setImmediate(resolve));
  const back=all(h.elements.workspace).find(n=>String(n.className||'')==='metro-back');
  assert.ok(back,'inner screens get a back button');
  assert.equal(back['aria-label'],'이전 화면으로');
  await back.onclick();
  assert.ok(tiles().length>0,'back returns to the start tiles');
  assert.equal(vm.runInContext('metroStack.length',h.context),0);
});

test('activity cards carry a return key and open through the transition',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}));
  vm.runInContext("assignments=[{id:'a1',title:'관찰 기록',state:'active',submission_status:''}]",h.context);
  await vm.runInContext("render('student-home')",h.context);
  const card=all(h.elements.workspace).find(n=>n.dataset&&n.dataset.assignmentId==='a1');
  assert.ok(card);
  assert.match(card.dataset.metroKey,/^activity:.*assignment:a1$/);
});

test('an empty answer is stopped before the submit confirmation',async()=>{
  const requests=[],alerts=[];let confirms=0;
  const h=harness(async p=>{requests.push(p);return {ok:true,json:async()=>({version:requests.length,saved_at:'2026-10-14T01:00:00Z'})};});
  h.context.appAlert=async text=>{alerts.push(text);};
  h.context.appConfirm=async()=>{confirms+=1;return true;};
  await vm.runInContext("studentAnswer($('workspace'),'a')",h.context);
  const nodes=all(h.elements.workspace),answer=nodes.find(n=>n.tagName==='TEXTAREA'),submit=nodes.find(n=>n.textContent==='제출하기');
  answer.value='   \n ';answer.oninput();
  await submit.onclick();
  assert.equal(alerts.length,1);
  assert.match(alerts[0],/답이 비어 있어요/);
  assert.equal(confirms,0,'the submit confirmation must not open for an empty answer');
  assert.equal(requests.length,0);
  assert.equal(answer.disabled,false);
  assert.equal(submit.disabled,false);
  answer.value='이제 쓴 답';answer.oninput();
  await submit.onclick();
  assert.equal(confirms,1);
  assert.equal(requests.length,1);
  assert.equal(requests[0].submit,true);
});

test('a drawing-only answer can still be submitted',async()=>{
  const requests=[],alerts=[];
  const h=harness(async p=>{requests.push(p);return {ok:true,json:async()=>({version:requests.length,saved_at:'2026-10-14T01:00:00Z'})};});
  h.context.appAlert=async text=>{alerts.push(text);};
  let attach;
  h.context.renderTouchCanvas=(_parent,_id,callback)=>{attach=callback;};
  await vm.runInContext("studentAnswer($('workspace'),'a')",h.context);
  attach('drawing-1');
  await all(h.elements.workspace).find(n=>n.textContent==='제출하기').onclick();
  assert.equal(alerts.length,0);
  assert.equal(requests.length,1);
  assert.equal(requests[0].submit,true);
  assert.deepEqual(requests[0].media_ids,['drawing-1']);
});

test('FR14 an offline submit attempt keeps the draft and allows manual submission after reconnection',async()=>{
  const requests=[];
  const h=harness(async p=>{requests.push(p);return {ok:true,json:async()=>({version:1,saved_at:'2026-10-14T01:00:00Z'})};});
  await vm.runInContext("studentAnswer($('workspace'),'a')",h.context);
  const nodes=all(h.elements.workspace),answer=nodes.find(n=>n.tagName==='TEXTAREA'),submit=nodes.find(n=>n.textContent==='제출하기');
  answer.value='오프라인에서 쓴 답안';answer.oninput();
  h.context.navigator.onLine=false;
  await submit.onclick();
  assert.equal(requests.length,0,'an offline submit must not send an answer');
  assert.equal(answer.value,'오프라인에서 쓴 답안');
  assert.equal(answer.disabled,false,'the editor must stay usable for later manual submission');
  assert.equal(submit.disabled,false,'the submit button must be usable after reconnection');
  assert.ok(all(h.elements.workspace).some(n=>n.textContent.startsWith('인터넷이 연결되면 제출할 수 있어요')));
  h.context.navigator.onLine=true;
  await submit.onclick();
  assert.equal(requests.length,1);
  assert.equal(requests[0].submit,true,'submission must happen only after the student presses submit again');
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

test('cloud school signup UI previews, applies without a password, resumes after approval, then completes registration',async()=>{
  const source=fs.readFileSync(path.join(__dirname,'../cloud/site/cloud-signup-ui.js'),'utf8');
  const ids={},requests=[],events=[];
  const names=['cloud-signup-ui','school-code-preview-form','school-application-form',
    'school-code-preview-result','school-application-school','school-application-receipt',
    'school-application-request-id','school-application-key','school-application-copy',
    'school-application-status-form','school-application-status','school-application-withdraw',
    'school-registration-completion-form'];
  for(const name of names){
    ids[name]={id:name,hidden:true,textContent:'',value:'',values:{},listeners:{},
      elements:{email:{value:''}},addEventListener(type,fn){this.listeners[type]=fn;},reset(){this.values={};}};
  }
  const responses={
    '/api/essay/signup-school-preview':{school_name:'합성 초등학교',region:'합성 지역',can_signup:true},
    '/api/essay/join-requests':{request_id:'request_synthetic_123456',applicant_key:'synthetic-private-key-abcdefghijklmnopqrstuvwxyz',status:'pending'},
    '/api/essay/join-requests/status':{request_id:'request_synthetic_123456',status:'approved',school_name:'합성 초등학교',approval_revision:3},
    '/api/essay/register':{success:true,id:'teacher_synthetic',name:'합성 교사',recovery_code:'one-time-recovery',school_id:'school_synthetic',school_name:'합성 초등학교'}
  };
  const context=vm.createContext({
    document:{getElementById:id=>ids[id]||null},
    FormData:class{constructor(form){this.fields=form.values||{};}get(key){return this.fields[key];}[Symbol.iterator](){return Object.entries(this.fields)[Symbol.iterator]();}},
    fetch:async(url,options)=>{const body=JSON.parse(options.body);requests.push({url,body});return {ok:true,status:url.endsWith('/join-requests')?202:200,json:async()=>responses[url]};},
    navigator:{clipboard:{writeText:async()=>{}}},
    window:{confirm:()=>true,dispatchEvent:event=>{events.push(event);}},
    appConfirm:async()=>true,appAlert(){},appPrompt:async(_m,o)=>o?.value??'',
    CustomEvent:class{constructor(type,options){this.type=type;this.detail=options.detail;}}
  });
  vm.runInContext(source,context);
  const submit=async(id)=>ids[id].listeners.submit({currentTarget:ids[id],preventDefault(){}});
  ids['school-code-preview-form'].values={invite_code:'SGI1.synthetic-invite.abcdefghijklmnopqrstuvwxyz0123456789'};
  await submit('school-code-preview-form');
  assert.equal(ids['school-application-form'].hidden,false);
  ids['school-application-form'].values={name:'합성 교사',email:'Teacher@Example.invalid'};
  await submit('school-application-form');
  assert.equal(ids['school-application-receipt'].hidden,false);
  assert.equal(requests[1].body.email,'Teacher@Example.invalid');
  assert.equal(Object.hasOwn(requests[1].body,'password'),false,'approval application must never send a password');
  ids['school-application-status-form'].values={request_id:'request_synthetic_123456',applicant_key:'synthetic-private-key-abcdefghijklmnopqrstuvwxyz'};
  await submit('school-application-status-form');
  assert.equal(ids['school-registration-completion-form'].hidden,false);
  ids['school-registration-completion-form'].values={email:'teacher@example.invalid',password:'Synthetic-Password-123'};
  await submit('school-registration-completion-form');
  assert.deepEqual(requests[3].body,{request_id:'request_synthetic_123456',applicant_key:'synthetic-private-key-abcdefghijklmnopqrstuvwxyz',approval_revision:3,email:'teacher@example.invalid',password:'Synthetic-Password-123'});
  assert.equal(events[0].type,'thinkgrow:teacher-registration-complete');
  assert.equal(events[0].detail.registration.school_id,'school_synthetic');
  assert.equal(events[0].detail.credentials.login,'teacher@example.invalid');
});

test('Teacher Pilot UI: dashboard renders accessible program scope, assignment counts, and no fabricated stats',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}),async()=>({ok:true,json:async()=>[]}));
  vm.runInContext("classId='c1';classes=[{id:'c1',name:'5-2',owner:true,permissions:[]}];assignments=[{id:'a1',class_id:'c1',class_name:'5-2',title:'증발 과제',state:'active',due_at:null}];problems=[];",h.context);
  h.context.fetch=async(url)=>{
    if(url.includes('/submissions'))return {ok:true,json:async()=>({students:Array.from({length:30},(_,i)=>({student_id:'s'+i,submission_status:i===0?'submitted':'not_started',grading_status:i===0?'ungraded':''}))})};
    if(url.includes('/students'))return {ok:true,json:async()=>Array.from({length:30},(_,i)=>({id:'s'+i}))};
    if(url.includes('/statistics'))return {ok:true,json:async()=>({groups:[]})};
    return {ok:true,json:async()=>([])};
  };
  await vm.runInContext("dashboard($('workspace'))",h.context);
  const text=all(h.elements.workspace).map(n=>n.textContent).join(' ');
  assert.ok(text.includes('프로그램 전체 현황'));
  assert.ok(text.includes('접근 가능한 활성 학급 전체 1개'));
  assert.ok(text.includes('고유 학생 30명'));
  const metrics=all(h.elements.workspace).filter(n=>(n.className||'').includes('dashboard-metric-value')).map(n=>n.textContent);
  assert.deepEqual(metrics,['1','30','1','1','29','1']);
  assert.ok(text.includes('제출 1 / 대상 30 · 미제출 29 · 채점 대기 1'));
  assert.ok(text.includes('확정된 평가 기록이 없습니다.'));
  assert.ok(!text.includes('학생 1'),'overview must not render individual student names');
  assert.equal(h.intervals.length,0,'dashboard should not invent a polling interval');
  assert.equal(all(h.elements.workspace).filter(n => (n.className || '').includes('dashboard-toolkit-action')).length,1,
    'dashboard keeps an in-flow 수업 도구 action');
});

test('Teacher Pilot UI: dashboard draws a submission waffle and metric meters',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}),async()=>({ok:true,json:async()=>[]}));
  vm.runInContext("classId='c1';classes=[{id:'c1',name:'5-2',owner:true,permissions:[]}];assignments=[{id:'a1',class_id:'c1',class_name:'5-2',title:'증발 과제',state:'active',due_at:null}];problems=[];",h.context);
  h.context.fetch=async(url)=>{
    if(url.includes('/submissions'))return {ok:true,json:async()=>({students:Array.from({length:30},(_,i)=>({student_id:'s'+i,submission_status:i===0?'submitted':'not_started',grading_status:i===0?'ungraded':''}))})};
    if(url.includes('/students'))return {ok:true,json:async()=>Array.from({length:30},(_,i)=>({id:'s'+i}))};
    if(url.includes('/statistics'))return {ok:true,json:async()=>({groups:[]})};
    return {ok:true,json:async()=>([])};
  };
  await vm.runInContext("dashboard($('workspace'))",h.context);
  const chart=all(h.elements.workspace).find(n=>String(n.className||'').split(' ').includes('dashboard-intro-chart'));
  assert.ok(chart,'intro chart exists');
  assert.equal(chart.hidden,false);
  const cells=all(chart).filter(n=>String(n.className||'').includes('dashboard-waffle-cell'));
  assert.equal(cells.length,30,'one waffle cell per submission target');
  assert.equal(cells.filter(n=>String(n.className||'').includes('is-done')).length,1,'one submitted cell');
  const waffle=all(chart).find(n=>String(n.className||'').split(' ').includes('dashboard-waffle'));
  assert.ok(waffle.getAttribute('aria-label'));
  assert.equal(waffle.getAttribute('title'),waffle.getAttribute('aria-label'),'waffle title repeats the aria label');
  const meters=all(h.elements.workspace).filter(n=>String(n.className||'').split(' ').includes('dashboard-metric-meter'));
  assert.equal(meters.length,3,'submitted, missing, and pending meters');
  const metrics=all(h.elements.workspace).filter(n=>(n.className||'').includes('dashboard-metric-value')).map(n=>n.textContent);
  assert.deepEqual(metrics,['1','30','1','1','29','1']);
  const track=all(h.elements.workspace).find(n=>String(n.className||'').split(' ').includes('dashboard-bar-track'));
  assert.ok(track.getAttribute('title'),'bar track repeats its aria label as a title');
  assert.equal(all(h.elements.workspace).filter(n=>String(n.className||'').split(' ').includes('dashboard-bar-axis')).length,1,'one axis per assignment row');
});

test('Teacher Pilot UI: dashboard waffle switches to percent cells above 150 targets',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}),async()=>({ok:true,json:async()=>[]}));
  vm.runInContext("classId='c1';classes=[{id:'c1',name:'5-2',owner:true,permissions:[]}];assignments=[{id:'a1',class_id:'c1',class_name:'5-2',title:'큰 반 과제',state:'active',due_at:null}];problems=[];",h.context);
  h.context.fetch=async(url)=>{
    if(url.includes('/submissions'))return {ok:true,json:async()=>({students:Array.from({length:200},(_,i)=>({student_id:'s'+i,submission_status:i<3?'submitted':'not_started',grading_status:i<3?'ungraded':''}))})};
    if(url.includes('/students'))return {ok:true,json:async()=>Array.from({length:200},(_,i)=>({id:'s'+i}))};
    if(url.includes('/statistics'))return {ok:true,json:async()=>({groups:[]})};
    return {ok:true,json:async()=>([])};
  };
  await vm.runInContext("dashboard($('workspace'))",h.context);
  const chart=all(h.elements.workspace).find(n=>String(n.className||'').split(' ').includes('dashboard-intro-chart'));
  const cells=all(chart).filter(n=>String(n.className||'').includes('dashboard-waffle-cell'));
  assert.equal(cells.length,100,'large cohorts switch to 100 percent cells');
  assert.equal(cells.filter(n=>String(n.className||'').includes('is-done')).length,2,'3 of 200 rounds to 2 percent cells');
  assert.ok(all(chart).some(n=>n.textContent==='한 칸 = 제출 대상의 1%'));
});

test('Teacher Pilot UI: dashboard hides the submission chart without report data',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}),async()=>({ok:true,json:async()=>[]}));
  vm.runInContext("classId='c1';classes=[{id:'c1',name:'5-2',owner:true,permissions:[]}];assignments=[];problems=[];",h.context);
  h.context.fetch=async(url)=>{
    if(url.includes('/students'))return {ok:true,json:async()=>[]};
    if(url.includes('/statistics'))return {ok:true,json:async()=>({groups:[]})};
    return {ok:true,json:async()=>([])};
  };
  await vm.runInContext("dashboard($('workspace'))",h.context);
  const chart=all(h.elements.workspace).find(n=>String(n.className||'').split(' ').includes('dashboard-intro-chart'));
  assert.equal(chart.hidden,true,'no active assignment hides the intro chart');
  assert.equal(all(chart).filter(n=>String(n.className||'').includes('dashboard-waffle-cell')).length,0);
});

test('Teacher Pilot UI: dashboard includes accessible co-teacher classes and excludes non-analyze classes from learning results',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}),async()=>({ok:true,json:async()=>[]}));
  vm.runInContext("classId='c1';classes=[{id:'c1',name:'내 반',owner:true,permissions:[]},{id:'c2',name:'공동 반',owner:false,permissions:['read']}];assignments=[{id:'a1',class_id:'c1',class_name:'내 반',title:'과제1',state:'active'},{id:'a2',class_id:'c2',class_name:'공동 반',title:'과제2',state:'active'}];problems=[];",h.context);
  const calls=[];
  h.context.fetch=async(url)=>{
    calls.push(url);
    if(url.includes('/students'))return {ok:true,json:async()=>url.includes('class_id=c1')?[{id:'s1'},{id:'s2'}]:[{id:'s2'},{id:'s3'}]};
    if(url.includes('/submissions'))return {ok:true,json:async()=>({students:[{submission_status:'not_started'}]})};
    if(url.includes('/statistics'))return {ok:true,json:async()=>({groups:[{problem:'내 반 문제',mode:'score',rubrics:[],records:[{student_id:'s1',maximum:10,total:8}],sample_students:1,mean:8,criterion_means:{},levels:{}}]})};
    return {ok:true,json:async()=>([])};
  };
  await vm.runInContext("dashboard($('workspace'))",h.context);
  const text=all(h.elements.workspace).map(n=>n.textContent).join(' ');
  const metrics=all(h.elements.workspace).filter(n=>(n.className||'').includes('dashboard-metric-value')).map(n=>n.textContent);
  assert.deepEqual(metrics,['2','3','2','0','2','0']);
  assert.ok(text.includes('접근 가능한 활성 학급 전체 2개'));
  assert.ok(text.includes('학급 소속 합계 4명'));
  assert.equal(calls.filter(u=>u.includes('/statistics')).length,1,'only analyze-permitted classes are queried');
  assert.ok(text.includes('분석 권한이 없는 학급 1개는 학습 결과에서 제외했습니다.'));
});

test('Teacher Pilot UI: dashboard keeps score and level learning groups separate and hides student identities',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}),async()=>({ok:true,json:async()=>[]}));
  vm.runInContext("classId='c1';classes=[{id:'c1',name:'5-2',owner:true,permissions:['analyze']}];assignments=[{id:'a1',class_id:'c1',class_name:'5-2',title:'과제',state:'active'}];problems=[];",h.context);
  h.context.fetch=async(url)=>{
    if(url.includes('/submissions'))return {ok:true,json:async()=>({students:[{student_id:'s1',submission_status:'submitted',grading_status:'published'}]})};
    if(url.includes('/students'))return {ok:true,json:async()=>[{id:'s1'}]};
    if(url.includes('/statistics'))return {ok:true,json:async()=>({groups:[
      {problem:'점수 문제',mode:'score',rubrics:[{id:'r1',label:'기준',max_score:10}],records:[{student_id:'s1',student:'학생A',maximum:10,total:8}],sample_students:1,mean:8,criterion_means:{r1:8},levels:{}},
      {problem:'수준 문제',mode:'level',rubrics:[],records:[{student_id:'s1',student:'학생A',maximum:0,total:null}],sample_students:2,mean:null,criterion_means:{},levels:{'매우 잘함':1,'잘함':1,'보통':0,'노력 필요':0}}
    ]})};
    return {ok:true,json:async()=>([])};
  };
  await vm.runInContext("dashboard($('workspace'))",h.context);
  const text=all(h.elements.workspace).map(n=>n.textContent).join(' ');
  assert.ok(text.includes('점수 문제'));
  assert.ok(text.includes('수준 문제'));
  assert.ok(text.includes('8.00 / 10'));
  assert.ok(text.includes('매우 잘함'));
  assert.ok(text.includes('수준형'));
  assert.ok(!text.includes('학생A'),'learning overview must aggregate without rendering student names');
  assert.ok(!text.includes('혼합'),'score and level groups must not be mixed');
});

test('Teacher Pilot UI: dashboard distinguishes a real zero from missing data',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}),async()=>({ok:true,json:async()=>[]}));
  vm.runInContext("classId='c1';classes=[{id:'c1',name:'5-2',owner:true,permissions:['analyze']}];assignments=[];problems=[];",h.context);
  h.context.fetch=async(url)=>{
    if(url.includes('/students'))return {ok:true,json:async()=>[]};
    if(url.includes('/statistics'))return {ok:true,json:async()=>({groups:[]})};
    return {ok:true,json:async()=>([])};
  };
  await vm.runInContext("dashboard($('workspace'))",h.context);
  const text=all(h.elements.workspace).map(n=>n.textContent).join(' ');
  const metrics=all(h.elements.workspace).filter(n=>(n.className||'').includes('dashboard-metric-value')).map(n=>n.textContent);
  assert.deepEqual(metrics,['1','0','0','0','0','0']);
  assert.ok(text.includes('등록된 학생 없음'));
  assert.ok(text.includes('현재 진행 중인 과제가 없습니다.'));
  assert.ok(text.includes('확정된 평가 기록이 없습니다.'));
  assert.ok(!text.includes('불러오지 못해 제출·미제출·채점 수치를 표시하지 않습니다.'));
});

test('Teacher Pilot UI: dashboard shows report error instead of inventing zero submission counts',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}),async()=>({ok:true,json:async()=>[]}));
  vm.runInContext("classId='c1';classes=[{id:'c1',name:'5-2',owner:true,permissions:[]}];assignments=[{id:'a1',class_id:'c1',class_name:'5-2',title:'과제',state:'active'}];problems=[];",h.context);
  h.context.fetch=async(url)=>{
    if(url.includes('/submissions'))return {ok:false,status:503,json:async()=>({error:'합성 오류'})};
    if(url.includes('/students'))return {ok:true,json:async()=>[{id:'s1'}]};
    if(url.includes('/statistics'))return {ok:true,json:async()=>({groups:[]})};
    return {ok:true,json:async()=>([])};
  };
  await vm.runInContext("dashboard($('workspace'))",h.context);
  const text=all(h.elements.workspace).map(n=>n.textContent).join(' ');
  const metrics=all(h.elements.workspace).filter(n=>(n.className||'').includes('dashboard-metric-value')).map(n=>n.textContent);
  assert.deepEqual(metrics,['1','1','1','—','—','—']);
  assert.ok(text.includes('제출 현황을 불러오지 못해 제출·미제출·채점 수치를 표시하지 않습니다.'));
  assert.ok(text.includes('제출 현황을 불러오지 못했습니다.'));
});

test('Teacher Pilot UI: dashboard renders one class help queue with inline status actions',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}),async()=>({ok:true,json:async()=>[]}));
  vm.runInContext("classId='c1';classes=[{id:'c1',name:'5-2',owner:true,permissions:[]}];assignments=[];problems=[];",h.context);
  let requests=[{id:'hr1_demo_a1_s1',class_id:'c1',context_type:'assignment',context_id:'a1',context_title:'증발 과제',student_name:'학생A',status:'requested',status_label:'도움 요청',active:true,requested_at:'2026-10-25T01:00:00Z',acknowledged_at:null,resolved_at:null}];
  let posted=null;
  const queuePayload=()=>({class_id:'c1',class_name:'5-2',items:requests,counts:{requested:requests.filter(r=>r.status==='requested').length,acknowledged:requests.filter(r=>r.status==='acknowledged').length,resolved:requests.filter(r=>r.status==='resolved').length},active_count:requests.filter(r=>r.active).length});
  h.context.fetch=async(url,options={})=>{
    if(url.includes('/help-request-status')){
      posted=JSON.parse(options.body);
      const status=posted.status;
      requests=[{...requests[0],status,status_label:status==='acknowledged'?'확인함':'지원 완료',active:status!=='resolved',acknowledged_at:'2026-10-25T01:02:00Z',acknowledged_by:'김선생',resolved_at:status==='resolved'?'2026-10-25T01:05:00Z':null,resolved_by:status==='resolved'?'김선생':null}];
      return {ok:true,json:async()=>({})};
    }
    if(url.includes('/help-requests'))return {ok:true,json:async()=>queuePayload()};
    if(url.includes('/students'))return {ok:true,json:async()=>[]};
    if(url.includes('/statistics'))return {ok:true,json:async()=>({groups:[]})};
    return {ok:true,json:async()=>[]};
  };
  const helpCount=()=>{
    const filter=all(h.elements.workspace).find(n=>n.tagName==='BUTTON'&&String(n['aria-label']||'').startsWith('도움 요청,'));
    return filter?.children.find(c=>String(c.className||'')==='teacher-action-filter-count')?.textContent;
  };
  await vm.runInContext("dashboard($('workspace'))",h.context);
  let text=all(h.elements.workspace).map(n=>n.textContent).join(' ');
  assert.ok(text.includes('학생A · 증발 과제'),'help row shows requester and activity');
  assert.ok(text.includes('5-2 · 과제 · 요청'),'help row shows class, context, and request time');
  assert.ok(text.includes('도움 요청'),'help row shows the current status');
  assert.equal(helpCount(),'1','pending help count reflects the active request');
  const confirm=all(h.elements.workspace).find(n=>n.tagName==='BUTTON'&&n.textContent==='확인');
  assert.ok(confirm,'requested help row offers 확인');
  await confirm.onclick();
  assert.deepEqual(posted,{class_id:'c1',request_id:'hr1_demo_a1_s1',status:'acknowledged'});
  text=all(h.elements.workspace).map(n=>n.textContent).join(' ');
  assert.ok(text.includes('확인함'),'acknowledged status is shown after reload');
  assert.equal(helpCount(),'1','acknowledged help request is still pending teacher support');
  const resolve=all(h.elements.workspace).find(n=>n.tagName==='BUTTON'&&n.textContent==='지원 완료');
  assert.ok(resolve,'acknowledged help row offers 지원 완료');
  await resolve.onclick();
  assert.deepEqual(posted,{class_id:'c1',request_id:'hr1_demo_a1_s1',status:'resolved'});
  text=all(h.elements.workspace).map(n=>n.textContent).join(' ');
  assert.ok(text.includes('지원 완료'),'resolved status stays visible as a read-only record');
  assert.ok(text.includes('처리 완료'),'resolved help row has no further action button');
  assert.equal(helpCount(),'0','resolved help request no longer counts as pending work');
});

test('Teacher Pilot UI: A01 shows deadline and teacher wait as separate clocks with explicit sort modes',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}),async()=>({ok:true,json:async()=>[]}));
  const now=Date.now(),iso=ms=>new Date(ms).toISOString();
  h.context.__clock={past:iso(now-2*86400000),soon:iso(now+1*86400000),later:iso(now+3*86400000),
    waitedLong:iso(now-3*86400000),waitedShort:iso(now-3600000)};
  vm.runInContext("classId='c1';classes=[{id:'c1',name:'5-2',owner:true,permissions:[]}];assignments=["+
    "{id:'a1',class_id:'c1',class_name:'5-2',title:'기한 지난 과제',state:'active',due_at:__clock.past},"+
    "{id:'a2',class_id:'c1',class_name:'5-2',title:'오래 기다린 과제',state:'active',due_at:__clock.later},"+
    "{id:'a3',class_id:'c1',class_name:'5-2',title:'곧 마감 과제',state:'active',due_at:__clock.soon}"+
    "];problems=[];",h.context);
  h.context.fetch=async(url)=>{
    if(url.includes('/submissions')){
      if(url.includes('assignment_id=a1'))return {ok:true,json:async()=>({students:[{student_id:'s1',submission_status:'submitted',grading_status:'ungraded',submitted_at:h.context.__clock.waitedShort}]})};
      if(url.includes('assignment_id=a2'))return {ok:true,json:async()=>({students:[{student_id:'s1',submission_status:'submitted',grading_status:'ungraded',submitted_at:h.context.__clock.waitedLong}]})};
      return {ok:true,json:async()=>({students:[{student_id:'s1',submission_status:'not_started',grading_status:''}]})};
    }
    if(url.includes('/students'))return {ok:true,json:async()=>[{id:'s1'}]};
    if(url.includes('/statistics'))return {ok:true,json:async()=>({groups:[]})};
    return {ok:true,json:async()=>[]};
  };
  await vm.runInContext("dashboard($('workspace'))",h.context);
  const rows=()=>all(h.elements.workspace).filter(n=>String(n.dataset.actionId||'').startsWith('grading:')||String(n.dataset.actionId||'').startsWith('missing:'));
  const ids=()=>rows().map(n=>n.dataset.actionId);
  const text=all(h.elements.workspace).map(n=>n.textContent).join(' ');
  assert.ok(text.includes('마감 지남'),'overdue assignment shows a deadline label');
  assert.ok(text.includes('교사 처리 대기'),'teacher wait is labelled separately from the deadline');
  assert.ok(!text.includes('기한·대기 정보 없음'),'missing clocks are not collapsed into one ambiguous label');
  assert.deepEqual(ids(),['grading:a1','grading:a2','missing:a3'],'default priority: overdue, then waiting, then upcoming');
  const sort=all(h.elements.workspace).find(n=>n.tagName==='SELECT'&&n['ariaLabel']==='처리 목록 정렬 기준');
  assert.ok(sort,'sort selector is rendered');
  sort.value='wait';sort.onchange();
  assert.deepEqual(ids(),['grading:a2','grading:a1','missing:a3'],'wait sort uses teacher wait time only, longest first');
  sort.value='due';sort.onchange();
  assert.deepEqual(ids(),['grading:a1','missing:a3','grading:a2'],'due sort uses assignment deadlines only');
  const updated=all(h.elements.workspace).map(n=>n.textContent).join(' ');
  assert.ok(updated.includes('교사 처리 대기 시간은 정렬에 쓰지 않습니다'),'active sort explains which clock it uses');
  sort.value='class';sort.onchange();
  assert.ok(all(h.elements.workspace).some(n=>n.tagName==='SELECT'&&n['ariaLabel']==='처리 목록 정렬 기준'),'sort control survives re-render');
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
  const savedPayloads=[],publishPayloads=[];
  const h=harness(async()=>({ok:true,json:async()=>({})}));
  h.context.fetch=async(url,options)=>{
    if(url.includes('/history'))return {ok:true,json:async()=>([])};
    if(url.includes('/grade')){
      savedPayloads.push(JSON.parse(options.body));
      return {ok:true,json:async()=>({grading_id:'g1'})};
    }
    if(url.includes('/publish')){publishPayloads.push(JSON.parse(options.body));return {ok:true,json:async()=>({ok:true})};}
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
  const publishBtn=all(split).find(n=>n.tagName==='BUTTON'&&n.textContent==='결과 공개');
  await publishBtn.onclick();
  assert.deepEqual(publishPayloads,[{grading_id:'g1'}]);
  assert.equal(stamp.textContent,'채점 상태: 결과 공개 완료');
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
  const photoTab=tabs.find(t=>t.textContent.includes('사진 찍기'));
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

test('Question Types UI: teacher editor dynamically switches config forms for all question types', async () => {
  const requests = [];
  const h = harness(async p => { requests.push(p); return { ok: true, json: async () => ({ id: 'new-problem' }) }; }, null, 'teacher');
  h.context.fetch = async (url) => {
    return { ok: true, json: async () => [] };
  };
  await vm.runInContext("problemView($('workspace'))", h.context);
  await openNewProblem(h);
  const selects = all(h.elements.workspace).filter(n => n.name === 'question_type');
  assert.equal(selects.length, 1);
  const qSelect = selects[0];

  // Test switching to true_false
  qSelect.value = 'true_false';
  qSelect.onchange();
  let box = all(h.elements.workspace).find(n => (n.className || '').includes('qtype-config-box'));
  assert.ok(box, 'true_false config box rendered');

  // Test switching to multiple_choice
  qSelect.value = 'multiple_choice';
  qSelect.onchange();
  box = all(h.elements.workspace).find(n => (n.className || '').includes('qtype-config-box'));
  assert.ok(box, 'multiple_choice config box rendered');

  // Test switching to matching
  qSelect.value = 'matching';
  qSelect.onchange();
  box = all(h.elements.workspace).find(n => (n.className || '').includes('qtype-config-box'));
  assert.ok(box, 'matching config box rendered');

  // Test switching to ordering
  qSelect.value = 'ordering';
  qSelect.onchange();
  box = all(h.elements.workspace).find(n => (n.className || '').includes('qtype-config-box'));
  assert.ok(box, 'ordering config box rendered');

  // Test switching to short_answer
  qSelect.value = 'short_answer';
  qSelect.onchange();
  box = all(h.elements.workspace).find(n => (n.className || '').includes('qtype-config-box'));
  assert.ok(box, 'short_answer config box rendered');

  // Test switching to fill_in_blank
  qSelect.value = 'fill_in_blank';
  qSelect.onchange();
  box = all(h.elements.workspace).find(n => (n.className || '').includes('qtype-config-box'));
  assert.ok(box, 'fill_in_blank config box rendered');
});

test('Question Types UI: student solving widgets render, interact, sync structured answer and submit', async () => {
  const requests = [];
  const mcProblem = {
    title: '과일 퀴즈',
    subject: '과학',
    body: '노란색 과일은?',
    question_type: 'multiple_choice',
    question_config: {
      max_score: 5,
      options: [
        { id: 'opt_apple', text: '사과' },
        { id: 'opt_banana', text: '바나나' }
      ]
    }
  };
  const h = harness(
    async p => { requests.push(p); return { ok: true, json: async () => ({ version: 1, saved_at: '2026-10-18T10:00:00Z' }) }; },
    null
  );
  // Override /detail to return mcProblem
  const origFetch = h.context.fetch;
  h.context.fetch = async (url, options) => {
    if (url.includes('/detail')) {
      return {
        ok: true,
        json: async () => ({
          assignment: { id: 'a_mc', due_at: null, starts_at: null, allow_late: false },
          problem: mcProblem,
          answer: null,
          version: null,
          result: null,
          history: []
        })
      };
    }
    return origFetch(url, options);
  };

  await vm.runInContext("studentAnswer($('workspace'), 'a_mc')", h.context);
  const widget = all(h.elements.workspace).find(n => (n.className || '').includes('qtype-student-widget'));
  assert.ok(widget, 'qtype-student-widget container is rendered');

  const optionBtns = all(widget).filter(n => (n.className || '').includes('mc-option-btn'));
  assert.equal(optionBtns.length, 2);

  const bananaBtn = optionBtns.find(b => all(b).some(n => n.textContent.includes('바나나')));
  assert.ok(bananaBtn);
  await bananaBtn.onclick();

  const answer = all(h.elements.workspace).find(n => n.tagName === 'TEXTAREA');
  assert.equal(answer.value, '바나나');

  const submitBtn = all(h.elements.workspace).find(n => n.tagName === 'BUTTON' && n.textContent === '제출하기');
  await submitBtn.onclick();

  assert.equal(requests.length, 1);
  assert.equal(requests[0].submit, true);
  assert.equal(requests[0].body, '바나나');
  assert.deepEqual(requests[0].structured_answer, { selected_option_id: 'opt_banana' });
});

test('Question Types UI: gradeView renders structured comparisons for true_false, matching, and ordering', async () => {
  const h = harness(async () => ({ ok: true, json: async () => ({}) }));
  h.context.fetch = async (url) => {
    if (url.includes('/history')) return { ok: true, json: async () => ([]) };
    return { ok: true, json: async () => ({}) };
  };

  // 1. True / False test
  const tfReport = {
    assignment: { id: 'a_tf' },
    problem: {
      id: 'p_tf',
      body: '물은 100도에서 끓는다.',
      question_type: 'true_false',
      question_config: { correct_answer: true, max_score: 5 }
    },
    students: []
  };
  const tfStudent = {
    name: '김학생',
    version: { id: 'v1', body: '참 (True)', structured_answer: { selected: true } },
    grade: null
  };
  h.context.__report = tfReport; h.context.__student = tfStudent;
  await vm.runInContext("gradeView($('workspace'), __report, __student)", h.context);
  let cmp = all(h.elements.workspace).find(n => (n.className || '').includes('grade-comparison-box'));
  assert.ok(cmp, 'comparison box rendered for true_false');
  assert.ok(all(cmp).some(n => (n.textContent || '').includes('✅ 정답')));

  // 2. Matching test
  const mReport = {
    assignment: { id: 'a_m' },
    problem: {
      id: 'p_m',
      body: '짝을 맞추세요.',
      question_type: 'matching',
      question_config: {
        left_items: [{ id: 'L1', text: '사자' }, { id: 'L2', text: '고래' }],
        right_items: [{ id: 'R1', text: '육지' }, { id: 'R2', text: '바다' }],
        pairs: [{ left_id: 'L1', right_id: 'R1' }, { left_id: 'L2', right_id: 'R2' }],
        points_per_pair: 2,
        max_score: 4
      }
    },
    students: []
  };
  const mStudent = {
    name: '박학생',
    version: {
      id: 'v2',
      body: '사자 ➔ 육지\n고래 ➔ 바다',
      structured_answer: { pairs: [{ left_id: 'L1', right_id: 'R1' }, { left_id: 'L2', right_id: 'R2' }] }
    },
    grade: null
  };
  h.context.__report = mReport; h.context.__student = mStudent;
  await vm.runInContext("gradeView($('workspace'), __report, __student)", h.context);
  cmp = all(h.elements.workspace).find(n => (n.className || '').includes('grade-comparison-box'));
  assert.ok(cmp, 'comparison box rendered for matching');
  assert.ok(all(cmp).some(n => (n.textContent || '').includes('연결 일치: 2 / 2 쌍')));

  // 3. Ordering test
  const oReport = {
    assignment: { id: 'a_o' },
    problem: {
      id: 'p_o',
      body: '순서대로 나열하세요.',
      question_type: 'ordering',
      question_config: {
        items: [{ id: 'ord_seed', text: '씨앗' }, { id: 'ord_sprout', text: '새싹' }],
        max_score: 5
      }
    },
    students: []
  };
  const oStudent = {
    name: '최학생',
    version: {
      id: 'v3',
      body: '씨앗 ➔ 새싹',
      structured_answer: { ordered_ids: ['ord_seed', 'ord_sprout'] }
    },
    grade: null
  };
  h.context.__report = oReport; h.context.__student = oStudent;
  await vm.runInContext("gradeView($('workspace'), __report, __student)", h.context);
  cmp = all(h.elements.workspace).find(n => (n.className || '').includes('grade-comparison-box'));
  assert.ok(cmp, 'comparison box rendered for ordering');
  assert.ok(all(cmp).some(n => (n.textContent || '').includes('✅ 순서 일치')));
});

test('Question Types UI: editor serializes matching pairs and converts fill_in_blank tokens on save', async () => {
  let savedData = null;
  const h = harness(async () => ({ ok: true, json: async () => ({}) }), null, 'teacher');
  h.context.fetch = async (url, options) => {
    if (options?.body) {
      savedData = JSON.parse(options.body);
      return { ok: true, json: async () => ({ id: 'saved_p' }) };
    }
    return { ok: true, json: async () => [] };
  };

  // 1. Matching editor serialization
  await vm.runInContext("problemView($('workspace'))", h.context);
  await openNewProblem(h);
  const qSelect = all(h.elements.workspace).find(n => n.name === 'question_type');
  assert.ok(qSelect);
  qSelect.value = 'matching';
  qSelect.onchange();

  const titleInput = all(h.elements.workspace).find(n => n.name === 'title');
  if (titleInput) titleInput.value = '연결형 테스트';

  const saveBtn = all(h.elements.workspace).find(n => n.tagName === 'BUTTON' && n.textContent === '문제 저장');
  assert.ok(saveBtn);
  await saveBtn.onclick();

  assert.ok(savedData, 'saved problem payload exists');
  assert.equal(savedData.problem.question_type, 'matching');
  assert.equal(savedData.problem.question_config.left_items.length, 2);
  assert.equal(savedData.problem.question_config.pairs.length, 2);
  assert.equal(savedData.problem.question_config.points_per_pair, 2);
  assert.equal(savedData.problem.question_config.max_score, 4);

  // 2. Fill in blank token insertion and conversion
  savedData = null;
  h.elements.workspace.replaceChildren();
  await vm.runInContext("problemView($('workspace'))", h.context);
  await openNewProblem(h);
  const qSelect2 = all(h.elements.workspace).find(n => n.name === 'question_type');
  assert.ok(qSelect2);
  qSelect2.value = 'fill_in_blank';
  qSelect2.onchange();

  const bodyArea = all(h.elements.workspace).find(n => n.name === 'body');
  assert.ok(bodyArea);
  bodyArea.value = '물은 100도에서 (      )가 된다.';

  const insertBtn = all(h.elements.workspace).find(n => n.tagName === 'BUTTON' && n.textContent.includes('빈칸 (      ) 삽입'));
  assert.ok(insertBtn, 'insert blank button rendered');

  const saveBtn2 = all(h.elements.workspace).find(n => n.tagName === 'BUTTON' && n.textContent === '문제 저장');
  assert.ok(saveBtn2);
  await saveBtn2.onclick();

  assert.ok(savedData);
  assert.equal(savedData.problem.question_type, 'fill_in_blank');
  assert.ok(savedData.problem.body.includes('[[blank:b1]]'), 'parentheses blank automatically converted to token [[blank:b1]]');
});

test('Question Types UI: matching draft then save preserves pair text and generates non-correlating IDs', async () => {
  const savedPayloads = [];
  const h = harness(async () => ({ ok: true, json: async () => ({}) }), null, 'teacher');
  h.context.fetch = async (url, options) => {
    if (options?.body) {
      savedPayloads.push(JSON.parse(options.body));
      return { ok: true, json: async () => ({ id: 'saved_p' }) };
    }
    return { ok: true, json: async () => [] };
  };

  await vm.runInContext("problemView($('workspace'))", h.context);
  await openNewProblem(h);
  const qSelect = all(h.elements.workspace).find(n => n.name === 'question_type');
  qSelect.value = 'matching';
  qSelect.onchange();

  // 1. Click "임시 저장" (draft)
  const draftBtn = all(h.elements.workspace).find(n => n.tagName === 'BUTTON' && n.textContent === '임시 저장');
  assert.ok(draftBtn);
  await draftBtn.onclick();
  assert.equal(savedPayloads.length, 1);
  const draftDoc = savedPayloads[0].document;
  assert.equal(draftDoc.problem.question_config.left_items[0].text, '항목 1');
  assert.equal(draftDoc.problem.question_config.right_items[0].text, '설명 1');

  // Verify non-correlating IDs (anti-leak)
  const draftL1 = draftDoc.problem.question_config.pairs[0].left_id;
  const draftR1 = draftDoc.problem.question_config.pairs[0].right_id;
  assert.notEqual(draftL1, draftR1);
  assert.ok(draftL1.startsWith('ml_'));
  assert.ok(draftR1.startsWith('mr_'));

  // 2. Click "문제 저장" (save)
  const saveBtn = all(h.elements.workspace).find(n => n.tagName === 'BUTTON' && n.textContent === '문제 저장');
  assert.ok(saveBtn);
  await saveBtn.onclick();
  assert.equal(savedPayloads.length, 2);
  const saveDoc = savedPayloads[1];
  // Pair text must NOT be empty!
  assert.equal(saveDoc.problem.question_config.left_items[0].text, '항목 1');
  assert.equal(saveDoc.problem.question_config.right_items[0].text, '설명 1');
});

test('Question Types UI: score editing persists to max_score and binds correctly from existing max_score', async () => {
  let savedData = null;
  const existingProb = {
    id: 'p_score_test',
    title: '배점 테스트',
    subject: '과학',
    grade: '5',
    unit: '1단원',
    question_type: 'short_answer',
    question_config: {
      canonical_answer: '답안',
      max_score: 5
    }
  };
  const h = harness(async () => ({ ok: true, json: async () => ({}) }), null, 'teacher');
  h.context.__prob = existingProb;
  h.context.fetch = async (url, options) => {
    if (options?.body) {
      savedData = JSON.parse(options.body);
      return { ok: true, json: async () => ({ id: 'saved_p' }) };
    }
    if (url.includes('/problems')) {
      return { ok: true, json: async () => [existingProb] };
    }
    return { ok: true, json: async () => [] };
  };

  vm.runInContext("problems = [__prob];", h.context);
  await vm.runInContext("problemView($('workspace'))", h.context);
  const probBtn = all(h.elements.workspace).find(n => n.tagName === 'BUTTON' && n.textContent === '수정');
  assert.ok(probBtn, 'found existing problem edit button');
  await probBtn.onclick();
  const pointsInput = all(h.elements.workspace).find(n => n.name === 'q_points');
  assert.ok(pointsInput);
  // Must initialize to existing max_score (5), not 10!
  assert.equal(pointsInput.value, 5);

  // Edit points to 8
  pointsInput.value = 8;
  pointsInput.oninput();

  const saveBtn = all(h.elements.workspace).find(n => n.tagName === 'BUTTON' && n.textContent === '문제 저장');
  assert.ok(saveBtn);
  await saveBtn.onclick();

  assert.ok(savedData);
  assert.equal(savedData.problem.question_config.max_score, 8);
  assert.equal(savedData.rubrics[0].max_score, 8);
});

test('Student UI: save failure retry reuses request_id if answer unchanged, issues new request_id if answer changed', async () => {
  const requests = [];
  let shouldFail = true;

  const h = harness(async p => {
    requests.push(p);
    if (shouldFail) {
      throw Error('연결 끊김');
    }
    return { ok: true, json: async () => ({ version: requests.length, saved_at: '2026-10-18T01:00:00Z' }) };
  });

  const origFetch = h.context.fetch;
  h.context.fetch = async (url, options) => {
    if (url.includes('/detail')) {
      return {
        ok: true,
        json: async () => ({
          assignment: { id: 'a_tf' },
          problem: {
            id: 'p_tf',
            title: '진위형 문제',
            question_type: 'true_false',
            question_config: { max_score: 5 }
          },
          answer: null,
          version: null,
          result: null,
          history: []
        })
      };
    }
    return origFetch(url, options);
  };

  await vm.runInContext("studentAnswer($('workspace'), 'a_tf')", h.context);
  const nodes = all(h.elements.workspace);
  const tfTrueBtn = nodes.find(n => (n.className || '').includes('tf-btn') && n.textContent.includes('참'));
  const tfFalseBtn = nodes.find(n => (n.className || '').includes('tf-btn') && n.textContent.includes('거짓'));
  const retryBtn = nodes.find(n => n.textContent === '지금 저장·재시도');

  // 1. Select True and trigger save (which fails)
  tfTrueBtn.onclick();
  await retryBtn.onclick();
  assert.equal(requests.length, 1);
  const req1Id = requests[0].request_id;
  assert.equal(requests[0].structured_answer.selected, true);

  // 2. Change selection to False while offline/error
  tfFalseBtn.onclick();

  // 3. Network recovers and retry clicked
  shouldFail = false;
  await retryBtn.onclick();

  // When student changed answer after failure:
  // First, previous failed request is replayed with original request_id
  assert.ok(requests.length >= 2);
  const replayedReq = requests[1];
  assert.equal(replayedReq.request_id, req1Id);
  assert.equal(replayedReq.structured_answer.selected, true);

  // Then, changed answer is sent with fresh request_id
  const freshReq = requests[2];
  assert.ok(freshReq, 'fresh request sent for modified answer');
  assert.notEqual(freshReq.request_id, req1Id);
  assert.equal(freshReq.structured_answer.selected, false);
});

test('General Tasks & Announcements UI: teacher create/publish -> student complete -> teacher revision request -> student re-complete -> teacher verify -> announcement publish/ack -> recheck cycle', async () => {
  let taskDoc = {
    id: 'gt_1',
    class_id: 'c1',
    title: '사회과 우리 고장 탐방',
    description: '탐방 보고서 작성',
    target_type: 'all',
    status: 'published',
    due_at: '2026-10-25T09:00:00Z',
    created_at: '2026-10-18T00:00:00Z',
  };
  let taskRecord = {
    id: 'gt_1__s1',
    task_id: 'gt_1',
    class_id: 'c1',
    student_id: 's1',
    status: 'assigned',
    revision: 1,
    completed_at: null,
    verified_at: null,
    revision_requested_at: null,
    revision_note: '',
    exemption_reason: '',
  };
  let announcementDoc = {
    id: 'ann_1',
    class_id: 'c1',
    title: '현장체험학습 동의서 제출',
    content: '금요일까지 동의서를 제출하세요.',
    status: 'published',
    version: 1,
    require_recheck: 0,
    published_at: '2026-10-18T00:00:00Z',
    read_status: {
      acknowledged: false,
      acknowledged_version: 0,
      needs_recheck: true,
      is_latest_version: false,
    },
  };
  const calls = [];
  let promptAnswer = '';

  const h = harness(async () => ({ ok: true, json: async () => ({}) }), null, 'teacher');
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../학생용_프로그램/essay-extra.js'), 'utf8'), h.context);
  h.context.prompt = (msg, def) => promptAnswer || def;
  h.context.appPrompt = async (msg, options) => promptAnswer || options?.value || '';
  vm.runInContext("classId = 'c1';", h.context);

  h.context.fetch = async (url, options) => {
    const action = url.split('/').pop().split('?')[0];
    const data = options?.body ? JSON.parse(options.body) : null;
    calls.push({ action, data, url });

    if (action === 'students') {
      return { ok: true, json: async () => [{ id: 's1', number: '1', name: '김하나' }] };
    }
    if (action === 'general-task-save') {
      taskDoc = { ...taskDoc, ...data, id: 'gt_1' };
      return { ok: true, json: async () => taskDoc };
    }
    if (action === 'general-tasks') {
      if (h.context.document.body.dataset.role === 'teacher') {
        return { ok: true, json: async () => [{ ...taskDoc, stats: { assigned: taskRecord.status === 'assigned' ? 1 : 0, completed: taskRecord.status === 'completed' ? 1 : 0, verified: taskRecord.status === 'verified' ? 1 : 0, needs_revision: taskRecord.status === 'needs_revision' ? 1 : 0 } }] };
      } else {
        return { ok: true, json: async () => [{ ...taskDoc, record: { ...taskRecord } }] };
      }
    }
    if (action === 'general-task-complete') {
      taskRecord.status = 'completed';
      taskRecord.revision += 1;
      taskRecord.completed_at = '2026-10-18T01:00:00Z';
      return { ok: true, json: async () => ({ ...taskRecord, already_completed: false }) };
    }
    if (action === 'general-task-records') {
      return {
        ok: true,
        json: async () => ({
          task: taskDoc,
          records: [{ ...taskRecord, student_name: '김하나', student_number: '1' }],
          summary: { assigned: 0, completed: 1, verified: 0, needs_revision: 0, exempted: 0, cancelled: 0, total_records: 1 },
        }),
      };
    }
    if (action === 'general-task-revision') {
      taskRecord.status = 'needs_revision';
      taskRecord.revision_note = data.revision_note;
      taskRecord.revision += 1;
      taskRecord.revision_requested_at = '2026-10-18T02:00:00Z';
      return { ok: true, json: async () => taskRecord };
    }
    if (action === 'general-task-verify') {
      taskRecord.status = 'verified';
      taskRecord.revision += 1;
      taskRecord.verified_at = '2026-10-18T03:00:00Z';
      return { ok: true, json: async () => taskRecord };
    }
    if (action === 'announcements') {
      return { ok: true, json: async () => [announcementDoc] };
    }
    if (action === 'announcement-acknowledge') {
      announcementDoc.read_status.acknowledged = true;
      announcementDoc.read_status.acknowledged_version = announcementDoc.version;
      announcementDoc.read_status.needs_recheck = false;
      announcementDoc.read_status.is_latest_version = true;
      announcementDoc.read_status.acknowledged_at = '2026-10-18T04:00:00Z';
      return { ok: true, json: async () => ({ acknowledged_version: announcementDoc.version }) };
    }
    return { ok: true, json: async () => [] };
  };

  // 1) Teacher creates & publishes general task
  await vm.runInContext("generalTasksView($('workspace'))", h.context);
  const nodes1 = all(h.elements.workspace);
  const titleField = nodes1.find(n => n.name === 'taskTitle');
  assert.ok(titleField, 'found taskTitle field');
  titleField.value = '사회과 우리 고장 탐방';
  const descField = nodes1.find(n => n.name === 'taskDesc');
  assert.ok(descField, 'found taskDesc field');
  descField.value = '탐방 보고서 작성';
  const publishBtn = nodes1.find(n => n.tagName === 'BUTTON' && n.textContent === '과제 배포 확정');
  assert.ok(publishBtn, 'found publish button');
  await publishBtn.onclick();

  const saveCall = calls.find(c => c.action === 'general-task-save');
  assert.ok(saveCall);
  assert.equal(saveCall.data.title, '사회과 우리 고장 탐방');
  assert.equal(saveCall.data.status, 'published');

  // 2) Switch to student view: student sees task and clicks complete
  h.context.document.body.dataset.role = 'student';
  await vm.runInContext("studentTasksView($('workspace'))", h.context);
  const sNodes1 = all(h.elements.workspace);
  assert.ok(sNodes1.some(n => (n.textContent || '').includes('사회과 우리 고장 탐방')));
  assert.ok(sNodes1.some(n => (n.textContent || '').includes('아직 안 했어요')));
  const completeBtn = sNodes1.find(n => n.tagName === 'BUTTON' && n.textContent.includes('완료했어요'));
  assert.ok(completeBtn, 'found complete button');
  await completeBtn.onclick();

  const completeCall = calls.find(c => c.action === 'general-task-complete');
  assert.ok(completeCall);
  assert.equal(completeCall.data.task_id, 'gt_1');
  assert.equal(taskRecord.status, 'completed');

  // 3) Teacher opens task records modal and requests revision
  h.context.document.body.dataset.role = 'teacher';
  promptAnswer = '사진 자료를 보완해 주세요.';
  await vm.runInContext("openTaskRecordsModal($('workspace'), 'gt_1')", h.context);
  const tModalNodes = all(h.elements.workspace);
  const revBtn = tModalNodes.find(n => n.tagName === 'BUTTON' && n.textContent === '보완 요청');
  assert.ok(revBtn, 'found revision request button');
  await revBtn.onclick();

  const revCall = calls.find(c => c.action === 'general-task-revision');
  assert.ok(revCall);
  assert.equal(revCall.data.revision_note, '사진 자료를 보완해 주세요.');
  assert.equal(taskRecord.status, 'needs_revision');

  // 4) Student re-completes task, then teacher verifies
  h.context.document.body.dataset.role = 'student';
  await vm.runInContext("studentTasksView($('workspace'))", h.context);
  const sNodes2 = all(h.elements.workspace);
  assert.ok(sNodes2.some(n => (n.textContent || '').includes('다시 해 볼까요?')));
  assert.ok(sNodes2.some(n => (n.textContent || '').includes('사진 자료를 보완해 주세요.')));
  const reCompleteBtn = sNodes2.find(n => n.tagName === 'BUTTON' && n.textContent === '다시 완료했어요');
  assert.ok(reCompleteBtn, 'found re-complete button');
  await reCompleteBtn.onclick();
  assert.equal(taskRecord.status, 'completed');

  // Teacher verifies
  h.context.document.body.dataset.role = 'teacher';
  await vm.runInContext("openTaskRecordsModal($('workspace'), 'gt_1')", h.context);
  const tModalNodes2 = all(h.elements.workspace);
  const verifyBtn = tModalNodes2.find(n => n.tagName === 'BUTTON' && n.textContent.includes('확인 완료'));
  assert.ok(verifyBtn, 'found verify button');
  await verifyBtn.onclick();

  const verCall = calls.find(c => c.action === 'general-task-verify');
  assert.ok(verCall);
  assert.equal(taskRecord.status, 'verified');

  // 5 & 6) Student views announcements and acknowledges
  h.context.document.body.dataset.role = 'student';
  await vm.runInContext("studentTasksView($('workspace'))", h.context);
  const sNodes3 = all(h.elements.workspace);
  assert.ok(sNodes3.some(n => (n.textContent || '').includes('현장체험학습 동의서 제출')));
  const ackBtn = sNodes3.find(n => n.tagName === 'BUTTON' && n.textContent.includes('확인했어요'));
  assert.ok(ackBtn, 'found acknowledge button');
  await ackBtn.onclick();

  const ackCall = calls.find(c => c.action === 'announcement-acknowledge');
  assert.ok(ackCall);
  assert.equal(ackCall.data.announcement_id, 'ann_1');
  assert.equal(announcementDoc.read_status.acknowledged, true);

  // 7 & 8) Teacher updates announcement requiring recheck, student re-acknowledges
  announcementDoc.version = 2;
  announcementDoc.content = '금요일까지 동의서 및 준비물을 제출하세요. (내용 추가)';
  announcementDoc.read_status.needs_recheck = true;
  announcementDoc.read_status.is_latest_version = false;

  await vm.runInContext("studentTasksView($('workspace'))", h.context);
  const sNodes4 = all(h.elements.workspace);
  assert.ok(sNodes4.some(n => (n.textContent || '').includes('다시 확인이 필요합니다')));
  const recheckBtn = sNodes4.find(n => n.tagName === 'BUTTON' && n.textContent === '새 내용 확인했어요');
  assert.ok(recheckBtn, 'found recheck button');
  await recheckBtn.onclick();

  assert.equal(announcementDoc.read_status.needs_recheck, false);
  assert.equal(announcementDoc.read_status.acknowledged_version, 2);
});

test('Classroom Toolkit UI: teacher panel names class, ticks timer DOM-only, and drives focus/picker/board', async () => {
  const state = {
    class_id: 'c1',
    class_name: '5학년 1반',
    server_now: '2026-10-19T00:00:00+00:00',
    timer: { state: 'running', active: true, duration_seconds: 60, remaining_seconds: 0, seconds_left: 60, ends_at: '2026-10-19T00:01:00+00:00', revision: 2 },
    focus: { active: false, message: '', page_scope: 'all', seconds_left: 0, ends_at: null, revision: 1 },
    board: { strokes: [
      { points: [[0.1, 0.1], [0.2, 0.2]], mode: 'pen', color: '#1f2937', width: 3 },
      { points: [[0.3, 0.3]], mode: 'pen', color: '#1f2937', width: 3 },
    ], revision: 3 },
    picker: { roster: [
      { id: 's1', number: '1', name: '김하나', excluded: false },
      { id: 's2', number: '2', name: '이둘', excluded: false },
    ], excluded_ids: [], last_picked_id: null, revision: 1 },
  };
  const h = toolkitHarness('teacher', async (url, options) => {
    if (url.includes('session')) return { ok: true, json: async () => ({ id: 't1', role: 'teacher' }) };
    const payload = options && options.body ? JSON.parse(options.body) : {};
    if (url.includes('toolkit-state')) return { ok: true, json: async () => JSON.parse(JSON.stringify(state)) };
    if (url.includes('toolkit-timer')) return { ok: true, json: async () => JSON.parse(JSON.stringify(state.timer)) };
    if (url.includes('toolkit-focus')) {
      state.focus = payload.action === 'publish'
        ? { active: true, message: payload.message, page_scope: payload.page_scope, seconds_left: payload.duration_seconds, ends_at: '2026-10-19T00:05:00+00:00', revision: state.focus.revision + 1 }
        : { active: false, message: '', page_scope: 'all', seconds_left: 0, ends_at: null, revision: state.focus.revision + 1 };
      return { ok: true, json: async () => JSON.parse(JSON.stringify(state.focus)) };
    }
    if (url.includes('toolkit-picker')) {
      if (payload.action === 'record') state.picker.last_picked_id = payload.student_id;
      if (payload.action === 'exclude' && !state.picker.excluded_ids.includes(payload.student_id)) state.picker.excluded_ids.push(payload.student_id);
      if (payload.action === 'include') state.picker.excluded_ids = state.picker.excluded_ids.filter(id => id !== payload.student_id);
      if (payload.action === 'reset') state.picker.excluded_ids = [];
      state.picker.roster.forEach(m => { m.excluded = state.picker.excluded_ids.includes(m.id); });
      state.picker.revision += 1;
      return { ok: true, json: async () => JSON.parse(JSON.stringify(state.picker)) };
    }
    if (url.includes('toolkit-board')) {
      state.board.strokes = payload.action === 'clear' ? [] : (payload.strokes || []);
      state.board.revision += 1;
      return { ok: true, json: async () => JSON.parse(JSON.stringify(state.board)) };
    }
    return { ok: true, json: async () => ({}) };
  });

  const T = h.context.window.EssayToolkit;
  vm.runInContext("classId='c1';", h.context);
  // The teacher panel mounts only after the server confirms an authenticated teacher.
  await T.ready;
  assert.equal(T.isStudent, false);
  assert.ok(all(h.body).some(n => (n.className || '').includes('toolkit-launcher')), 'authenticated teacher sees the launcher');
  await vm.runInContext("window.EssayToolkit.refresh()", h.context);

  await T.open();
  const classLine = all(h.body).find(n => (n.className || '').includes('toolkit-class-line'));
  assert.ok(classLine, 'panel names the current class');
  assert.equal(classLine.textContent, '현재 학급: 5학년 1반');

  const timerDisplay = all(h.body).find(n => (n.className || '').includes('toolkit-timer-display'));
  assert.equal(timerDisplay.textContent, '01:00');

  // The not-yet-wired game scope option is present but disabled so it cannot be chosen.
  const scopeSelect = all(h.body).find(n => n.tagName === 'SELECT');
  const gameOption = all(scopeSelect).find(n => n.tagName === 'OPTION' && n.value === 'game');
  assert.ok(gameOption, 'game scope option exists');
  assert.equal(gameOption.disabled, true, 'unsupported game scope is disabled');
  const allOption = all(scopeSelect).find(n => n.tagName === 'OPTION' && n.value === 'all');
  assert.equal(allOption.disabled, false, 'supported scopes stay selectable');

  // The 1-second display interval is DOM-only: it must never issue a request/write.
  const tickIndex = h.durations.indexOf(1000);
  assert.ok(tickIndex >= 0, 'a 1-second display interval is registered');
  const fetchesBeforeTick = h.requests.length;
  h.intervals[tickIndex]();
  h.intervals[tickIndex]();
  assert.equal(h.requests.length, fetchesBeforeTick, 'display tick performs no fetch or write');

  // Remaining time is derived on the client from server-provided seconds_left.
  T.state.fetchedAt = Date.now() - 30000;
  h.intervals[tickIndex]();
  assert.equal(timerDisplay.textContent, '00:30');

  // Focus guide publish carries the class, message and scope.
  const messageInput = all(h.body).find(n => n.tagName === 'INPUT' && n.type === 'text');
  messageInput.value = '지금부터 설명을 듣습니다.';
  const publishBtn = all(h.body).find(n => n.tagName === 'BUTTON' && n.textContent === '안내 시작');
  await publishBtn.onclick();
  const focusReq = h.requests.filter(r => r.url.includes('toolkit-focus')).at(-1);
  assert.equal(focusReq.body.action, 'publish');
  assert.equal(focusReq.body.message, '지금부터 설명을 듣습니다.');
  assert.equal(focusReq.body.class_id, 'c1');

  // Student picker: redraw records the pick and excludes that student from the active roster.
  const redrawBtn = all(h.body).find(n => n.tagName === 'BUTTON' && n.textContent === '다시 뽑기');
  await redrawBtn.onclick();
  const pickerActions = h.requests.filter(r => r.url.includes('toolkit-picker')).map(r => r.body.action);
  assert.ok(pickerActions.includes('record'));
  assert.ok(pickerActions.includes('exclude'));
  assert.equal(state.picker.excluded_ids.length, 1);
  const pickResult = all(h.body).find(n => (n.className || '').includes('toolkit-pick-result'));
  assert.ok(pickResult.textContent.startsWith('뽑힌 학생: '));

  // Board: persisted strokes load on open, undo saves, and the explicit clear empties them.
  const boardReqs = () => h.requests.filter(r => r.url.includes('toolkit-board'));
  const undoBtn = all(h.body).find(n => n.tagName === 'BUTTON' && n.textContent === '되돌리기');
  await undoBtn.onclick();
  assert.equal(boardReqs().at(-1).body.action, 'save');
  assert.equal(boardReqs().at(-1).body.strokes.length, 1);

  const clearBtn = all(h.body).find(n => n.tagName === 'BUTTON' && n.textContent === '비우기');
  await clearBtn.onclick();
  assert.equal(boardReqs().at(-1).body.action, 'clear');
  assert.deepEqual(state.board.strokes, []);
});

test('Classroom Toolkit UI: idle timer shows the minutes field as a clock and a finished timer says time is up', async () => {
  const state = {
    class_id: 'c1', class_name: '5학년 1반', server_now: '2026-10-19T00:00:00+00:00',
    timer: { state: 'idle', active: false, duration_seconds: 0, remaining_seconds: 0, seconds_left: 0, ends_at: null, revision: 1 },
    focus: { active: false, message: '', page_scope: 'all', seconds_left: 0, ends_at: null, revision: 1 },
    board: { strokes: [], revision: 1 }, picker: { roster: [], excluded_ids: [], last_picked_id: null, revision: 1 },
  };
  const h = toolkitHarness('teacher', async (url) => {
    if (url.includes('session')) return { ok: true, json: async () => ({ id: 't1', role: 'teacher' }) };
    if (url.includes('toolkit-state')) return { ok: true, json: async () => JSON.parse(JSON.stringify(state)) };
    return { ok: true, json: async () => ({}) };
  });
  const T = h.context.window.EssayToolkit;
  vm.runInContext("classId='c1';", h.context);
  await T.ready;
  await vm.runInContext("window.EssayToolkit.refresh()", h.context);
  await T.open();
  const display = all(h.body).find(n => (n.className || '').includes('toolkit-timer-display'));
  const minutes = all(h.body).find(n => (n.className || '').includes('toolkit-minutes'));
  assert.equal(display.textContent, '05:00', 'idle shows the default minutes, not 00:00');
  minutes.value = '12';
  minutes.dispatchEvent({ type: 'input' });
  assert.equal(display.textContent, '12:00', 'editing the minutes updates the idle display');
  minutes.value = '';
  minutes.dispatchEvent({ type: 'input' });
  assert.equal(display.textContent, '00:00', 'an empty minutes field shows 00:00');

  // A running timer whose time has run out says so and carries the done class.
  state.timer = { state: 'running', active: true, duration_seconds: 60, remaining_seconds: 0, seconds_left: 0, ends_at: '2026-10-19T00:00:00+00:00', revision: 2 };
  await vm.runInContext("window.EssayToolkit.refresh()", h.context);
  assert.equal(display.textContent, '시간 끝');
  assert.ok(display.className.includes('done'));
  // A paused timer keeps its remaining time.
  state.timer = { state: 'paused', active: true, duration_seconds: 60, remaining_seconds: 42, seconds_left: 42, ends_at: null, revision: 3 };
  await vm.runInContext("window.EssayToolkit.refresh()", h.context);
  assert.equal(display.textContent, '일시정지 · 00:42');
  assert.ok(!display.className.includes('done'));
});

test('Classroom Toolkit UI: student receiver shows focus guide, auto-clears on expiry, and badges the timer', async () => {
  const views = [{
    class_id: 'c1',
    class_name: '5학년 1반',
    server_now: '2026-10-19T00:00:00+00:00',
    timer: { state: 'idle', active: false, seconds_left: 0, remaining_seconds: 0, revision: 1 },
    focus: { active: true, message: '조용히 읽어 봅시다.', page_scope: 'inquiry', seconds_left: 30, ends_at: '2026-10-19T00:00:30+00:00', revision: 4 },
  }];
  const h = toolkitHarness('student', async () => ({ ok: true, json: async () => JSON.parse(JSON.stringify(views)) }), 'inquiry');
  const T = h.context.window.EssayToolkit;
  assert.equal(T.isStudent, true);

  await T.refreshReceiver();
  const guide = all(h.body).find(n => n.id === 'toolkit-guide');
  assert.ok(guide, 'student guide overlay is mounted');
  assert.equal(guide.hidden, false);
  const message = all(guide).find(n => (n.className || '').includes('toolkit-guide-message'));
  assert.equal(message.textContent, '조용히 읽어 봅시다.');

  // Page scope: a guide scoped to another page is not shown in the inquiry room.
  views[0].focus = { active: true, message: '평가실 전용 안내', page_scope: 'assessment', seconds_left: 30, ends_at: '2026-10-19T00:00:30+00:00', revision: 5 };
  await T.refreshReceiver();
  assert.equal(guide.hidden, true, 'assessment-scoped guide does not appear in the inquiry room');

  // 'all' reaches every supported page.
  views[0].focus = { active: true, message: '모두에게 안내', page_scope: 'all', seconds_left: 30, ends_at: '2026-10-19T00:00:30+00:00', revision: 6 };
  await T.refreshReceiver();
  assert.equal(guide.hidden, false);
  assert.equal(message.textContent, '모두에게 안내');

  // Pure scope helpers.
  assert.equal(T.scopeMatches('all', 'assessment'), true);
  assert.equal(T.scopeMatches('inquiry', 'inquiry'), true);
  assert.equal(T.scopeMatches('assessment', 'inquiry'), false);
  assert.equal(T.scopeMatches('inquiry', ''), false);
  assert.equal(T.scopeMatches('', 'inquiry'), true);

  // Server reports expired focus as inactive -> overlay auto-clears with no student action.
  views[0].focus = { active: false, message: '조용히 읽어 봅시다.', page_scope: 'inquiry', seconds_left: 0, ends_at: '2000-01-01T00:00:00+00:00', revision: 4 };
  await T.refreshReceiver();
  assert.equal(guide.hidden, true);

  // A running timer shows a badge even without a focus guide.
  views[0].timer = { state: 'running', active: true, seconds_left: 90, remaining_seconds: 90, revision: 2 };
  await T.refreshReceiver();
  const badge = all(h.body).find(n => n.id === 'toolkit-student-badge');
  assert.equal(badge.hidden, false);
  const badgeTimer = all(badge).find(n => (n.className || '').includes('toolkit-badge-timer'));
  assert.equal(badgeTimer.textContent, '남은 시간 01:30');

  // Pure display helpers.
  assert.equal(T.formatClock(90), '01:30');
  assert.equal(T.formatClock(5), '00:05');
  assert.equal(T.liveSecondsLeft({ state: 'running', seconds_left: 60 }, 30000), 30);
  assert.equal(T.liveSecondsLeft({ state: 'paused', seconds_left: 60 }, 30000), 0);
  assert.equal(T.focusVisible({ active: true, seconds_left: 10 }, 0), true);
  assert.equal(T.focusVisible({ active: true, seconds_left: 5 }, 6000), false);

  // A student never receives teacher controls.
  assert.equal(all(h.body).filter(n => (n.className || '').includes('toolkit-launcher')).length, 0);
  assert.equal(all(h.body).filter(n => (n.className || '').includes('toolkit-panel')).length, 0);
});

test('Classroom Toolkit UI: teacher controls stay hidden without an authenticated teacher session', async () => {
  // A page marked as a teacher page, but the session is not an authenticated teacher.
  const h = toolkitHarness('teacher', async (url) => {
    if (url.includes('session')) return { ok: false, status: 401, json: async () => ({ error: '로그인이 필요합니다.' }) };
    return { ok: true, json: async () => ({}) };
  });
  const T = h.context.window.EssayToolkit;
  await T.ready;
  assert.equal(T.state.role, 'unknown', 'unverified page is not treated as teacher');
  assert.equal(all(h.body).filter(n => (n.className || '').includes('toolkit-launcher')).length, 0);
  assert.equal(all(h.body).filter(n => (n.className || '').includes('toolkit-panel')).length, 0);
});

test('Classroom Toolkit UI: an unmarked page does not assume the teacher role', async () => {
  const h = toolkitHarness('', async (url) => {
    if (url.includes('session')) return { ok: false, status: 401, json: async () => ({}) };
    return { ok: true, json: async () => ({}) };
  });
  const T = h.context.window.EssayToolkit;
  await T.ready;
  assert.equal(T.isStudent, false);
  assert.equal(T.state.role, 'unknown');
  assert.equal(all(h.body).filter(n => (n.className || '').includes('toolkit-launcher')).length, 0);
});

test('AI Authoring UI: open modal -> search standards -> inspect masked PII preview -> agree -> generate -> load draft into editor', async () => {
  const requests = [];
  const h = harness(async () => ({ ok: true, json: async () => ({ id: 'new-problem' }) }), null, 'teacher');
  vm.runInContext("classId='c1'", h.context);
  h.context.fetch = async (url, options) => {
    const body = options && options.body ? JSON.parse(options.body) : null;
    requests.push({ url, body });

    if (url.includes('curriculum')) {
      return {
        ok: true,
        json: async () => ({
          releases: [{ id: 'rel1', archived: false, document: { title: '교육과정', edition: '2022' } }],
          standards: [
            { id: 'std_mock_1', code: '4과05-01', body: '증발 현상을 설명할 수 있다.', subject: '과학', grade_band: '초등 3~4학년' }
          ]
        })
      };
    }
    if (url.includes('ai-authoring-preview')) {
      return {
        ok: true,
        json: async () => ({
          preview_hash: 'hash_test_authoring_123',
          data: {
            class_id: 'c1',
            subject: '과학',
            grade_band: '초등 3~4학년',
            question_type: 'short_answer',
            difficulty: '중',
            count: 1,
            standards: [{ id: 'std_mock_1', code: '4과05-01', body: '증발 현상을 설명할 수 있다.' }],
            source_text: '물이 증발하는 실험입니다. 문의: test@school.kr',
            requirements: '3학년 눈높이로 출제'
          },
          standards: [{ id: 'std_mock_1', code: '4과05-01', body: '증발 현상을 설명할 수 있다.' }],
          standards_count: 1,
          source_char_count: 35,
          redacted_source: '물이 증발하는 실험입니다. 문의: [이메일]',
          redacted_requirements: '3학년 눈높이로 출제',
          redaction_notice: '이메일·전화번호·식별번호 패턴이 마스킹되었습니다.',
          warning: '교재 및 지문 원문은 AI 서비스로 전송됩니다.',
          estimate: { prompt_tokens: 120, completion_tokens: 280, total_tokens: 400, is_estimate: true }
        })
      };
    }
    if (url.includes('ai-authoring-generate')) {
      return {
        ok: true,
        json: async () => ({
          job_id: 'job_test_123',
          status: 'ready',
          question_type: 'short_answer',
          count: 1,
          items: [
            {
              title: '생각쑥쑥 AI 초안: 물의 상태 변화',
              body: '물이 표면에서 수증기로 변하는 현상을 무엇이라고 합니까?',
              question_type: 'short_answer',
              model_answer: '증발',
              question_config: {
                canonical_answer: '증발',
                acceptable_answers: ['증발 현상'],
                case_sensitive: false,
                max_score: 5
              },
              rubrics: [
                { label: '정답 배점', max_score: 5, student_description: '증발 용어를 올바르게 씀', level_guide: {} }
              ],
              learning: {
                standards: [{ id: 'std_mock_1', code: '4과05-01' }],
                review: { alignment: false, language: false, evidence: false, fairness: false }
              }
            }
          ],
          usage: { prompt_tokens: 120, completion_tokens: 280, total_tokens: 400, is_estimate: false }
        })
      };
    }
    return { ok: true, json: async () => [] };
  };

  // 1. Render problemView in workspace
  await vm.runInContext("problemView($('workspace'))", h.context);

  // 2. Click the AI Authoring button
  const authoringBtn = all(h.elements.workspace).find(n => n.tagName === 'BUTTON' && n.textContent.includes('AI로 문항 초안 만들기'));
  assert.ok(authoringBtn, 'AI authoring modal open button should be present in problemView');
  await authoringBtn.onclick();

  // 3. Modal opens
  const modal = all(h.elements.workspace).find(n => (n.className || '').includes('ai-authoring-modal'));
  assert.ok(modal, 'ai-authoring-modal dialog should be appended to DOM');

  // Verify standards search
  const stdSearchBtn = all(modal).find(n => n.tagName === 'BUTTON' && n.textContent.includes('성취기준 조회'));
  assert.ok(stdSearchBtn);
  await stdSearchBtn.onclick();

  const stdSelectBtn = all(modal).find(n => n.tagName === 'BUTTON' && n.textContent === '선택');
  assert.ok(stdSelectBtn, 'Standard select button should appear after search');
  await stdSelectBtn.onclick();

  // Input source text containing PII
  const sourceInput = all(modal).find(n => n.name === 'authoringSource');
  assert.ok(sourceInput);
  sourceInput.value = '물이 증발하는 실험입니다. 문의: test@school.kr';

  const reqsInput = all(modal).find(n => n.name === 'authoringRequirements');
  assert.ok(reqsInput);
  reqsInput.value = '3학년 눈높이로 출제';

  // 4. Click 1단계 Preview button
  const previewBtn = all(modal).find(n => n.tagName === 'BUTTON' && n.textContent.includes('1단계: 전송 데이터 및 개인정보 검토하기'));
  assert.ok(previewBtn);
  await previewBtn.onclick();

  // Check preview rendered masked PII and standard details
  const maskedSourceEl = all(modal).find(n => (n.className || '').includes('ai-authoring-masked-source'));
  assert.ok(maskedSourceEl, 'Masked source text inspection box should be rendered');
  assert.equal(maskedSourceEl.textContent, '물이 증발하는 실험입니다. 문의: [이메일]');

  const maskedReqsEl = all(modal).find(n => (n.className || '').includes('ai-authoring-masked-reqs'));
  assert.ok(maskedReqsEl, 'Masked requirements inspection box should be rendered');
  assert.equal(maskedReqsEl.textContent, '3학년 눈높이로 출제');

  // Verify consent checkbox is present
  const agreeCheckbox = all(modal).find(n => n.name === 'aiAuthoringAgree');
  assert.ok(agreeCheckbox, 'Consent checkbox must be present in preview');

  // 5. Try generating without consent -> should reject
  const generateBtn = all(modal).find(n => n.tagName === 'BUTTON' && n.textContent.includes('2단계: AI 문항 초안 생성 요청하기'));
  assert.ok(generateBtn);

  agreeCheckbox.checked = false;
  await generateBtn.onclick();
  assert.equal(h.elements.notice.textContent, '전송 데이터 및 개인정보 검토 확인 체크박스에 동의해 주세요.');

  // Check consent and generate
  agreeCheckbox.checked = true;
  await generateBtn.onclick();

  // Verify API was called with standard_ids and reviewed=true
  const genReq = requests.find(r => r.url.includes('ai-authoring-generate'));
  const previewReq = requests.find(r => r.url.includes('ai-authoring-preview'));
  assert.ok(genReq, 'Generate API must have been called');
  assert.equal(previewReq.body.class_id, 'c1', 'AI draft history is scoped to the selected class retention policy');
  assert.equal(genReq.body.class_id, 'c1');
  assert.equal(genReq.body.reviewed, true);
  assert.deepEqual(genReq.body.standard_ids, ['std_mock_1']);
  assert.equal(genReq.body.preview_hash, 'hash_test_authoring_123');

  // 6. Generated draft item card rendered with button to import to editor
  const loadBtn = all(modal).find(n => n.tagName === 'BUTTON' && n.textContent.includes('이 초안을 문제 편집기에 불러와'));
  assert.ok(loadBtn, 'Draft card import to editor button must be rendered');
  await loadBtn.onclick();

  // Verify modal is closed
  assert.equal(all(h.elements.workspace).filter(n => (n.className || '').includes('ai-authoring-modal')).length, 0);

  // Verify editor fields are loaded with the draft question
  const titleField = all(h.elements.workspace).find(n => n.name === 'title');
  assert.ok(titleField);
  assert.equal(titleField.value, '생각쑥쑥 AI 초안: 물의 상태 변화');

  const bodyField = all(h.elements.workspace).find(n => n.name === 'body');
  assert.ok(bodyField);
  assert.equal(bodyField.value, '물이 표면에서 수증기로 변하는 현상을 무엇이라고 합니까?');

  const qTypeField = all(h.elements.workspace).find(n => n.name === 'question_type');
  assert.ok(qTypeField);
  assert.equal(qTypeField.value, 'short_answer');
});

function aiModalHarness(curriculumPayload) {
  const h = harness(async () => ({ ok: true, json: async () => ({}) }), null, 'teacher');
  const classes = new Set();
  h.context.document.body.classList = {add: c => classes.add(c), remove: c => classes.delete(c), contains: c => classes.has(c), toggle: (c, on) => { if (on === undefined) on = !classes.has(c); if (on) classes.add(c); else classes.delete(c); return on; }};
  h.context.fetch = async (url) => {
    if (url.includes('curriculum')) return { ok: true, json: async () => curriculumPayload };
    return { ok: true, json: async () => [] };
  };
  h.classes = classes;
  return h;
}
const aiOpenBtn = h => all(h.elements.workspace).find(n => n.tagName === 'BUTTON' && n.textContent === 'AI로 문항 초안 만들기');
const aiBackdrop = h => all(h.elements.workspace).find(n => (n.className || '').includes('ai-authoring-backdrop'));

test('AI Authoring UI: the dialog sits inside a backdrop, closes on backdrop click or Esc and restores the page', async () => {
  const h = aiModalHarness({ releases: [{ id: 'r1', archived: false, document: { title: 't', edition: 'e' } }], standards: [] });
  await vm.runInContext("problemView($('workspace'))", h.context);
  assert.ok(!all(h.elements.workspace).some(n => /\(4A\)|[\u{1F916}\u{1F50D}\u{1F4CB}\u{1F504}]/u.test(n.textContent || '')), 'no dev tag or emoji in the problem bank view');
  await aiOpenBtn(h).onclick();
  const backdrop = aiBackdrop(h);
  assert.ok(backdrop, 'backdrop exists');
  const dialog = backdrop.children.find(n => (n.className || '').includes('ai-authoring-modal'));
  assert.ok(dialog, 'dialog is a child of the backdrop');
  assert.ok(h.classes.has('credential-modal-open'));
  assert.ok(all(dialog).some(n => n.tagName === 'H2' && n.textContent === 'AI로 문항 초안 만들기'));
  // A click that did not start on the backdrop itself must not close it.
  backdrop.onclick({ target: dialog });
  assert.ok(aiBackdrop(h));
  let prevented = false;
  dialog.onkeydown({ key: 'Escape', preventDefault() { prevented = true; } });
  assert.ok(prevented);
  assert.equal(aiBackdrop(h), undefined);
  assert.equal(h.classes.has('credential-modal-open'), false, 'body class removed on close');
  await aiOpenBtn(h).onclick();
  const again = aiBackdrop(h);
  again.onclick({ target: again });
  assert.equal(aiBackdrop(h), undefined);
  assert.equal(h.classes.has('credential-modal-open'), false);
});

test('AI Authoring UI: without in-use curriculum data the buttons are disabled and a register button goes to the curriculum view', async () => {
  const h = aiModalHarness({ releases: [{ id: 'r1', archived: true, document: { title: 't', edition: 'e' } }], standards: [] });
  await vm.runInContext("problemView($('workspace'))", h.context);
  await aiOpenBtn(h).onclick();
  const modal = all(h.elements.workspace).find(n => (n.className || '').includes('ai-authoring-modal'));
  assert.ok(all(modal).some(n => (n.textContent || '').includes('교육과정 자료가 없어 지금은 문항 초안을 만들 수 없습니다. 먼저 성취기준이 담긴 교육과정 자료를 등록해 주세요.')));
  const search = all(modal).find(n => n.tagName === 'BUTTON' && n.textContent.includes('성취기준 조회'));
  const step1 = all(modal).find(n => n.tagName === 'BUTTON' && n.textContent.includes('1단계'));
  assert.equal(search.disabled, true);
  assert.equal(step1.disabled, true);
  const go = all(modal).find(n => n.tagName === 'BUTTON' && n.textContent === '교육과정 자료 등록하러 가기');
  assert.ok(go);
  assert.ok((go.className || '').includes('button-primary'));
  assert.ok(all(modal).some(n => (n.className || '').includes('ai-authoring-history-list')), 'history area still shown');
  const navigated = [];
  h.context.render = async v => { navigated.push(v); };
  await go.onclick();
  assert.deepEqual(navigated, ['curriculum']);
  assert.equal(aiBackdrop(h), undefined);
});

test('AI Authoring UI: grade band and subject are prefilled from the problem being edited and offer lists', async () => {
  const payload = { releases: [{ id: 'r1', archived: false, document: { title: 't', edition: 'e' } }], standards: [] };
  const h = aiModalHarness(payload);
  await vm.runInContext("problemView($('workspace'))", h.context);
  await openNewProblem(h);
  const grade = all(h.elements.workspace).find(n => n.name === 'grade');
  const subj = all(h.elements.workspace).find(n => n.name === 'subject');
  grade.value = '5'; subj.value = '수학';
  await aiOpenBtn(h).onclick();
  const modal = all(h.elements.workspace).find(n => (n.className || '').includes('ai-authoring-modal'));
  assert.equal(all(modal).find(n => n.name === 'authoringGradeBand').value, '초등 5~6학년');
  assert.equal(all(modal).find(n => n.name === 'authoringSubject').value, '수학');
  const lists = all(modal).filter(n => n.tagName === 'DATALIST');
  assert.ok(lists.some(n => n.children.length === 3), 'three elementary grade bands');
  assert.ok(lists.some(n => n.children.some(o => o.value === '수학')));
  // Without an open editor the previous defaults remain.
  const h2 = aiModalHarness(payload);
  await vm.runInContext("problemView($('workspace'))", h2.context);
  await aiOpenBtn(h2).onclick();
  const modal2 = all(h2.elements.workspace).find(n => (n.className || '').includes('ai-authoring-modal'));
  assert.equal(all(modal2).find(n => n.name === 'authoringGradeBand').value, '초등 3~4학년');
  assert.equal(all(modal2).find(n => n.name === 'authoringSubject').value, '과학');
});

test('AI Authoring UI: teacher unlinked draft history listing, load, and deletion', async () => {
  const requests = [];
  let deletedJobId = null;
  const h = harness(async () => ({ ok: true, json: async () => [] }), null, 'teacher');

  h.context.fetch = async (url, options) => {
    requests.push({ url, method: options?.method || 'GET', body: options?.body ? JSON.parse(options.body) : null });

    if (url.includes('ai-authoring-jobs')) {
      if (deletedJobId === 'job_hist_1') {
        return { ok: true, json: async () => [] };
      }
      return {
        ok: true,
        json: async () => [
          {
            job_id: 'job_hist_1',
            question_type: 'short_answer',
            count: 1,
            status: 'ready',
            class_linked: false,
            created_at: '2026-10-19T00:00:00Z',
          },
          {
            job_id: 'job_hist_linked',
            question_type: 'essay',
            count: 1,
            status: 'ready',
            class_linked: true,
            created_at: '2026-10-18T00:00:00Z',
          }
        ]
      };
    }
    if (url.includes('ai-authoring-job?')) {
      return {
        ok: true,
        json: async () => ({
          job_id: 'job_hist_1',
          question_type: 'short_answer',
          status: 'ready',
          created_at: '2026-10-19T00:00:00Z',
          items: [
            {
              title: '이전 저장 초안: 수증기 증발',
              body: '물이 증발하는 조건을 쓰시오.',
              question_type: 'short_answer',
              model_answer: '온도가 높을 때',
              question_config: { canonical_answer: '온도', max_score: 5 },
              rubrics: [],
              learning: { standards: [{ code: '4과05-01' }] }
            }
          ]
        })
      };
    }
    if (url.includes('ai-authoring-job-delete')) {
      deletedJobId = JSON.parse(options.body).job_id;
      return { ok: true, json: async () => ({ deleted: true, job_id: deletedJobId }) };
    }
    if (url.includes('curriculum')) {
      return { ok: true, json: async () => ({ standards: [] }) };
    }
    return { ok: true, json: async () => [] };
  };

  await vm.runInContext("problemView($('workspace'))", h.context);
  const openModalBtn = all(h.elements.workspace).find(n => n.tagName === 'BUTTON' && n.textContent.includes('AI로 문항 초안 만들기'));
  assert.ok(openModalBtn);
  await openModalBtn.onclick();

  const modal = all(h.elements.workspace).find(n => (n.className || '').includes('ai-authoring-modal'));
  assert.ok(modal);

  // 1. Refresh history to wait for fetch
  const refreshBtn = all(modal).find(n => n.tagName === 'BUTTON' && n.textContent.includes('저작 이력 새로고침'));
  assert.ok(refreshBtn, 'Refresh button should be present in history card');
  await refreshBtn.onclick();

  const historyList = all(modal).find(n => (n.className || '').includes('ai-authoring-history-list'));
  assert.ok(historyList, 'History list container must be rendered');
  const historyRow = all(historyList).find(n => (n.className || '').includes('ai-authoring-history-row'));
  assert.ok(historyRow, 'History row for job_hist_1 must be rendered');
  assert.ok(all(historyRow).some(n => (n.textContent || '').includes('단답형')));
  const historyRows = all(historyList).filter(n => (n.className || '').includes('ai-authoring-history-row'));
  const linkedRow = historyRows.find(row => all(row).some(n => (n.textContent || '').includes('보존 정책 승인 절차로만 삭제')));
  assert.ok(linkedRow, 'Class-linked history row must be rendered');
  assert.ok(all(linkedRow).some(n => (n.textContent || '').includes('보존 정책 승인 절차로만 삭제')));
  assert.equal(all(linkedRow).some(n => (n.className || '').includes('ai-authoring-delete-btn')), false,
    'Class-linked jobs must not expose a direct-delete button');

  // 2. Click "불러오기" button to load draft items into resultBox
  const loadBtn = all(historyRow).find(n => n.tagName === 'BUTTON' && n.textContent === '불러오기');
  assert.ok(loadBtn, 'Load button must be present in history row');
  await loadBtn.onclick();

  const itemCard = all(modal).find(n => n.textContent.includes('이전 저장 초안: 수증기 증발'));
  assert.ok(itemCard, 'Draft item card should be rendered after loading from history');

  // 3. Click "삭제" button to delete job
  const delBtn = all(historyRow).find(n => n.tagName === 'BUTTON' && (n.className || '').includes('ai-authoring-delete-btn'));
  assert.ok(delBtn, 'Delete button must be present in history row');
  await delBtn.onclick();

  assert.equal(deletedJobId, 'job_hist_1', 'Delete API should be called with job_hist_1');
  const deleteReq = requests.find(r => r.url.includes('ai-authoring-job-delete'));
  assert.ok(deleteReq);
  assert.equal(deleteReq.body.job_id, 'job_hist_1');
  assert.ok(h.elements.notice.textContent.includes('AI 저작 이력을 삭제했습니다.'));
});

test('Teacher Pilot UI: A06 per-student evidence separates submitted/confirmed/published and links to the assignment',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}),async()=>({ok:true,json:async()=>[]}));
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../학생용_프로그램/essay-extra.js'),'utf8'),h.context);
  vm.runInContext("classId='c1';",h.context);
  const payload={
    standards_progress:[{id:'st1',code:'[6과01-01]',body:'기준',subject:'과학',grade_band:'6',content_area:'물질',assignment_count:1,submitted_count:3,evaluated_count:2,published_count:1,latest_submitted_at:'2026-10-22T01:00:00Z',latest_evaluated_at:'2026-10-23T01:00:00Z',status:'evaluated',status_label:'교사 평가 기록 있음'}],
    standards_scope_note:'성취기준 집계는 학급 전체 누적입니다.',
    student_evidence_scope_note:'학생별 근거는 분석·명부 권한을 통과한 교사에게만 표시합니다.',
    student_evidence:[
      {standard_id:'st1',student_id:'s1',student_name:'김하나',student_number:'1',assignment_id:'a1',assignment_title:'증발 실험',answer_version:2,submitted_at:'2026-10-20T01:00:00Z',teacher_confirmed_at:null,published_at:null,status:'submitted',status_label:'제출'},
      {standard_id:'st1',student_id:'s2',student_name:'이둘',student_number:'2',assignment_id:'a1',assignment_title:'증발 실험',answer_version:1,submitted_at:'2026-10-21T01:00:00Z',teacher_confirmed_at:'2026-10-22T02:00:00Z',published_at:null,status:'teacher_confirmed',status_label:'교사 확인'},
      {standard_id:'st1',student_id:'s3',student_name:'박셋',student_number:'3',assignment_id:'a1',assignment_title:'증발 실험',answer_version:3,submitted_at:'2026-10-22T01:00:00Z',teacher_confirmed_at:'2026-10-23T02:00:00Z',published_at:'2026-10-23T02:00:00Z',status:'published',status_label:'공개된 평가'}
    ]
  };
  const calls=[];
  h.context.fetch=async url=>{calls.push(url);return {ok:true,json:async()=>payload};};
  await vm.runInContext("standardsEvidenceCard($('workspace'))",h.context);
  const text=all(h.elements.workspace).map(n=>n.textContent).join(' ');
  assert.ok(text.includes('학생별·기간별 근거'));
  assert.ok(text.includes('김하나')&&text.includes('이둘')&&text.includes('박셋'));
  assert.ok(text.includes('제출')&&text.includes('교사 확인')&&text.includes('공개된 평가'));
  assert.ok(text.includes('2회'),'current answer version is shown without exposing the answer body');
  assert.ok(text.includes('이 카드의 학생·기간 필터는 아래 학생별 근거 목록에만 적용됩니다'));
  assert.equal(all(h.elements.workspace).filter(n=>n.tagName==='BUTTON'&&n.textContent==='과제·답안 열기').length,3,'each evidence row links to its assignment');
  const who=all(h.elements.workspace).find(n=>n.tagName==='SELECT'&&n.name==='evidenceStudent');
  assert.ok(who,'student filter exists inside the evidence card');
  const cellText=()=>all(h.elements.workspace).filter(n=>n.tagName==='TD').map(n=>n.textContent).join(' ');
  who.value='s2';who.onchange();
  const filtered=cellText();
  assert.ok(filtered.includes('이둘'));
  assert.ok(!filtered.includes('김하나'),'student filter hides other students evidence only');
  const since=all(h.elements.workspace).find(n=>n.tagName==='INPUT'&&n.name==='evidenceSince');
  since.value='2026-10-22';since.onchange();
  assert.ok(!cellText().includes('이둘'),'period filter applies to the per-student evidence list');
});

test('A05 curriculum import clearly assigns teacher responsibility and requires both acknowledgements',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}),async()=>({ok:true,json:async()=>[]}),'teacher');
  const source=fs.readFileSync(path.join(__dirname,'../학생용_프로그램/essay-curriculum.js'),'utf8');
  vm.runInContext(source,h.context);
  const imports=[];
  h.context.fetch=async(url,options)=>{
    const body=options?.body?JSON.parse(options.body):null;
    if(url.endsWith('/curriculum-preview'))return {ok:true,json:async()=>({
      count:1,notice:'합성 자료 미리보기',preview_hash:'preview-hash',
      package:{release:{title:'합성 자료',edition:'합성판',source_title:'합성 원문',source_url:'https://example.org/source',
        license_name:'합성 이용 조건',license_url:'https://example.org/license',review_note:'합성 검수 메모'},
        standards:[{code:'SYN-01',subject:'과학',grade_band:'3',body:'합성 성취기준'}]}
    })};
    if(url.endsWith('/curriculum-import')){imports.push(body);return {ok:true,json:async()=>({created:true})};}
    return {ok:true,json:async()=>({releases:[],total:0,standards:[]})};
  };
  const parent=new Element('div');h.context.testParent=parent;
  await vm.runInContext('curriculumView(testParent)',h.context);
  const initialText=all(parent).map(n=>n.textContent).join(' ');
  assert.match(initialText,/교육과정 파일은 교사가 직접 준비해야 하며/);
  assert.match(initialText,/책임은 등록한 교사에게 있습니다/);
  assert.ok(all(parent).some(n=>n.tagName==='BUTTON'&&n.textContent==='예시 파일 받기'),'empty state offers the example file');
  assert.ok(!all(parent).some(n=>n.tagName==='H2'&&['성취기준 검색','가져온 개정판'].includes(n.textContent)),'empty state hides the catalog and search cards');
  const file=all(parent).find(n=>n.tagName==='INPUT'&&n.name==='curriculumFile');
  const document={format:'think-grow-curriculum/v1',release:{title:'합성 자료',edition:'합성판'},standards:[]};
  file.files=[{size:Buffer.byteLength(JSON.stringify(document)),text:async()=>JSON.stringify(document)}];
  file.onchange();
  await all(parent).find(n=>n.tagName==='BUTTON'&&n.textContent==='파일 미리보기').onclick();
  const previewText=all(parent).map(n=>n.textContent).join(' ');
  assert.equal((previewText.match(/책임은 등록한 교사에게 있습니다/g)||[]).length,2,
    'the teacher responsibility notice appears in the page and preview');
  const save=all(parent).find(n=>n.tagName==='BUTTON'&&n.textContent==='검수한 교육과정 저장');
  assert.equal(save.disabled,true);
  const reviewed=all(parent).find(n=>n.tagName==='INPUT'&&n.name==='catalogReviewed');
  const responsibility=all(parent).find(n=>n.tagName==='INPUT'&&n.name==='catalogResponsibility');
  reviewed.checked=true;reviewed.onchange();assert.equal(save.disabled,true,'review acknowledgement alone does not enable save');
  responsibility.checked=true;responsibility.onchange();assert.equal(save.disabled,false);
  await save.onclick();
  assert.equal(imports.length,1);assert.equal(imports[0].reviewed,true);
});

test('Curriculum view shows the search and catalog cards once a release exists',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}),async()=>({ok:true,json:async()=>[]}),'teacher');
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../학생용_프로그램/essay-curriculum.js'),'utf8'),h.context);
  h.context.URLSearchParams=URLSearchParams;
  h.context.fetch=async()=>({ok:true,json:async()=>({releases:[{id:'r1',archived:false,document:{title:'합성 자료',edition:'합성판'}}],standards:[],total:0,next_offset:null})});
  const parent=new Element('div');h.context.testParent=parent;
  await vm.runInContext('curriculumView(testParent)',h.context);
  const headings=all(parent).filter(n=>n.tagName==='H2').map(n=>n.textContent);
  assert.ok(headings.includes('성취기준 검색')&&headings.includes('가져온 개정판'));
});

// UI-PLT-06: teacher work views show lists first, fold creation forms, and keep
// exactly one filled primary action per decision in the card.
function workPanels(root) {
  return root.children.filter(n => n instanceof Element && n.tagName === 'SECTION' && (n.className || '').split(' ').includes('card'));
}
function foldDetails(root, title) {
  return all(root).find(n => n.tagName === 'DETAILS' && n.querySelector('h2')?.textContent === title);
}

test('Teacher work UI: classView lists students before the forms and folds class creation',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}));
  vm.runInContext("classId='c1';classes=[{id:'c1',name:'5-2',owner:true}];",h.context);
  h.context.fetch=async(url)=>{
    if(url.includes('/students'))return {ok:true,json:async()=>([
      {id:'s1',login:'5-2-01',number:1,name:'김민준'},
      {id:'s2',login:'5-2-02',number:2,name:'이서연'}
    ])};
    return {ok:true,json:async()=>({})};
  };
  await vm.runInContext("classView($('workspace'))",h.context);
  const panels=workPanels(h.elements.workspace);
  assert.equal(panels[0].querySelector('h2').textContent,'학생 등록');
  assert.equal(panels[1].querySelector('h2').textContent,'학생 목록');
  const creation=foldDetails(h.elements.workspace,'새 학급 만들기');
  assert.ok(creation,'class creation fold exists');
  assert.equal(creation.open,false,'class creation starts folded when a class is selected');
  const gradeSelect=all(creation).find(n=>n.tagName==='SELECT'&&n.name==='grade');
  assert.ok(gradeSelect,'class grade is a select, not free text');
  const gradeOptions=all(gradeSelect).filter(n=>n.tagName==='OPTION').map(n=>[n.value,n.textContent]);
  assert.deepEqual(gradeOptions,[['','선택 안 함'],['1','초1'],['2','초2'],['3','초3'],['4','초4'],['5','초5'],['6','초6']]);
  const rows=all(h.elements.workspace).filter(n=>(n.className||'').split(' ').includes('roster-row'));
  assert.equal(rows.length,2);
  rows.forEach(row=>{
    const manage=row.querySelector('.roster-manage');
    assert.ok(manage,'each roster row folds its management controls');
    const reissue=all(manage).find(n=>n.tagName==='BUTTON'&&n.textContent==='접속 코드 재발급');
    assert.ok(reissue,'reissue button stays inside the roster management fold');
  });
});

test('Teacher work UI: assignmentView shows the list first and folds deployment when assignments exist',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}));
  vm.runInContext("classId='c1';classes=[{id:'c1',name:'5-2',owner:true}];assignments=[{id:'a1',class_id:'c1',title:'증발 과제',state:'active',due_at:null}];problems=[];",h.context);
  h.context.fetch=async(url)=>{
    if(url.includes('/students'))return {ok:true,json:async()=>[]};
    return {ok:true,json:async()=>({})};
  };
  await vm.runInContext("assignmentView($('workspace'))",h.context);
  const panels=workPanels(h.elements.workspace);
  assert.equal(panels[0].querySelector('h2').textContent,'과제·제출 현황');
  const deployment=foldDetails(h.elements.workspace,'새 과제 배포');
  assert.ok(deployment,'deployment fold exists');
  assert.equal(deployment.open,false,'deployment starts folded when assignments exist');
  const meta=all(h.elements.workspace).find(n=>(n.className||'').split(' ').includes('assignment-meta'));
  const metaText=all(meta).map(n=>n.textContent).join(' ');
  assert.ok(metaText.includes('마감 없음'),'a missing due date reads 마감 없음');
  const more=all(h.elements.workspace).find(n=>(n.className||'').split(' ').includes('assignment-more'));
  assert.ok(more,'status changes fold exists on the assignment row');
  const moreButtons=all(more).filter(n=>n.tagName==='BUTTON').map(n=>n.textContent);
  assert.ok(moreButtons.includes('마감'));
  assert.ok(moreButtons.includes('종료'));
});

test('Teacher work UI: assignmentView opens deployment when the class has no assignments',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}));
  vm.runInContext("classId='c1';classes=[{id:'c1',name:'5-2',owner:true}];assignments=[];problems=[];",h.context);
  h.context.fetch=async(url)=>{
    if(url.includes('/students'))return {ok:true,json:async()=>[]};
    return {ok:true,json:async()=>({})};
  };
  await vm.runInContext("assignmentView($('workspace'))",h.context);
  const deployment=foldDetails(h.elements.workspace,'새 과제 배포');
  assert.ok(deployment,'deployment fold exists');
  assert.equal(deployment.open,true,'deployment is open when the class has no assignments');
});

test('Teacher work UI: gradeView has one filled primary action',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}));
  h.context.fetch=async(url)=>{
    if(url.includes('/history'))return {ok:true,json:async()=>[]};
    return {ok:true,json:async()=>({})};
  };
  const report={
    assignment:{id:'a1',title:'증발 실험 서술형'},
    problem:{id:'p1',title:'증발 원리',body:'증발을 설명하세요.',model_answer:'모범 답안',evaluation_mode:'score',rubrics:[{id:'r1',label:'핵심 개념',max_score:5,description:'입자 운동 설명'}]},
    students:[
      {student_id:'s1',number:1,name:'김민준',grading_status:'ungraded',version:{id:'v1',body:'물이 수증기로 변합니다.'},grade:null},
      {student_id:'s2',number:2,name:'이서연',grading_status:'ungraded',version:{id:'v2',body:'물이 기체가 됩니다.'},grade:null}
    ]
  };
  h.context.__report=report;h.context.__student=report.students[0];
  await vm.runInContext("gradeView($('workspace'),__report,__student)",h.context);
  const primaries=all(h.elements.workspace).filter(n=>n.tagName==='BUTTON'&&(n.className||'').split(' ').includes('button-primary'));
  assert.equal(primaries.length,1);
  assert.equal(primaries[0].textContent,'저장 후 다음 학생');
});
test('Teacher work UI: openReport from dashboard switches to teacher-work-view',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}));
  const classes=new Set(['dashboard-view']);
  h.context.document.body.classList={
    add:value=>classes.add(value),
    remove:value=>classes.delete(value),
    contains:value=>classes.has(value),
    toggle:(value,force)=>{if(force===undefined)force=!classes.has(value);if(force)classes.add(value);else classes.delete(value);return classes.has(value);},
  };
  const report={assignment:{id:'a1',title:'증발 실험 서술형',due_at:null},problem:{id:'p1',title:'증발 원리'},students:[]};
  h.context.fetch=async url=>{
    if(url.includes('submissions'))return {ok:true,json:async()=>report};
    return {ok:true,json:async()=>({})};
  };
  await vm.runInContext("openReport($('workspace'),'a1')",h.context);
  assert.equal(classes.has('teacher-work-view'),true,'report opens with the teacher work style');
  assert.equal(classes.has('dashboard-view'),false,'report removes the dashboard style');
});

// UI-PLT-07: setup wizard, grouped records, and checkbox alignment.
function startHarness(setup) {
  const h=harness(async()=>({ok:true,json:async()=>({})}),undefined,'teacher');
  h.context.__setup=setup;
  h.context.URLSearchParams=URLSearchParams;
  vm.runInContext(`
    user={role:'teacher'};
    var teacherSetup=null;
    var onboardingView=async function(){};
    api=async function(path){if(path==='teacher-setup')return __setup;throw new Error('unexpected '+path);};
    refresh=async function(){};
    render=async function(){};
    finishLoginView=function(){};
  `,h.context);
  return h;
}

test('Setup flow: saved but unfinished setup does not force the wizard',async()=>{
  const h=startHarness({completed:false,revision:2,document:{},policy:{},measurements:{}});
  await vm.runInContext('start()',h.context);
  assert.notEqual(vm.runInContext('currentView',h.context),'setup');
});

test('Setup flow: never-saved setup still opens the wizard once',async()=>{
  const h=startHarness({completed:false,revision:0,document:{},policy:{},measurements:{}});
  await vm.runInContext('start()',h.context);
  assert.equal(vm.runInContext('currentView',h.context),'setup');
});

test('Setup flow: dashboard shows the continue-setup callout until setup is completed',async()=>{
  const setup={completed:false,revision:2,document:{},policy:{},measurements:{}};
  const h=harness(async()=>({ok:true,json:async()=>({})}),undefined,'teacher');
  h.context.teacherSetup=setup;
  await vm.runInContext("dashboard($('workspace'))",h.context);
  let callout=h.elements.workspace.querySelector('.setup-callout');
  assert.ok(callout,'unfinished setup shows the callout');
  assert.ok(all(callout).some(n=>n.tagName==='BUTTON'&&n.textContent==='설정 이어서 하기'),'the callout links to setup');

  h.elements.workspace.replaceChildren();
  h.context.teacherSetup={...setup,completed:true};
  await vm.runInContext("dashboard($('workspace'))",h.context);
  callout=h.elements.workspace.querySelector('.setup-callout');
  assert.equal(callout,null,'completed setup hides the callout');
});

test('Settings view: records view groups panels in four numbered sections',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}),undefined,'teacher');
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../학생용_프로그램/essay-extra.js'),'utf8'),h.context);
  vm.runInContext('classId="";classes=[];',h.context);
  h.context.api=async path=>{
    if(path==='ai-settings')return {provider_id:'openai',configured:true,enabled:true,policy_approved:false,model:'gpt-4o-mini',warning:'store=false는 로컬 전용 설정입니다.'};
    if(path==='policy')return {approved:false};
    if(path==='privacy-requests')return [];
    if(path==='audit')return [];
    if(path==='archived-classes')return [];
    if(String(path).startsWith('library'))return [];
    return [];
  };
  await vm.runInContext("recordsView($('workspace'))",h.context);
  const sections=h.elements.workspace.children.filter(n=>n instanceof Element&&n.tagName==='SECTION');
  assert.deepEqual(sections.filter(n=>n.id).map(n=>n.id),['settings-account','settings-data','settings-ai','settings-records']);
  const byId=id=>sections.find(n=>n.id===id),account=byId('settings-account'),ai=byId('settings-ai');
  assert.ok(all(account).some(n=>n.tagName==='BUTTON'&&n.textContent==='비밀번호 변경·모든 세션 종료'),'password action stays in 01');
  assert.ok(all(ai).some(n=>n.tagName==='H2'&&n.textContent==='AI 연결·운영 상태'),'AI status stays in 03');
  const text=all(h.elements.workspace).map(n=>n.textContent).join(' ');
  assert.ok(!text.includes('store=false'),'server warning text is replaced');
  assert.ok(!text.includes('학습 분석·첨부·문구 관리가 추가되었습니다'),'obsolete change notice is removed');
});

test('Settings view: the online email card sits under the 01 account heading',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}),undefined,'teacher');
  vm.runInContext('classId="";classes=[];',h.context);
  h.context.api=async()=>[];
  // The online build's email wrapper draws its card before recordsView runs.
  const email=new Element('section');email.className='card';
  const title=new Element('h2');title.textContent='내 이메일 인증';email.append(title);
  h.elements.workspace.append(email);
  await vm.runInContext("recordsView($('workspace'))",h.context);
  const account=h.elements.workspace.children.find(n=>n instanceof Element&&n.id==='settings-account');
  assert.ok(account);
  assert.equal(account.children[0].className,'dashboard-card-head','the numbered heading stays first');
  assert.equal(account.children[1],email,'the email card follows the heading');
  assert.ok(!h.elements.workspace.children.includes(email),'the email card is no longer a top-level card');
});

test('Form fields: checkbox comes before its label text',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}));
  const host=new Element('div');
  h.context.__host=host;
  const input=vm.runInContext("field(__host,'동의','agree','','checkbox')",h.context);
  const label=host.children[0];
  assert.equal(label.className,'check-field');
  assert.equal(label.children[0],input,'the checkbox is the first child of its label');
  assert.equal(label.children[1].textContent,'동의','the label text follows the checkbox');
  assert.equal(input.name,'agree');
});
test('student login keypad fills the code, remembers IDs, and signs in on the sixth digit',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}));
  const store=new Map([['tg3_student_logins',JSON.stringify(['kid-07','kid-03'])]]);
  h.context.localStorage={getItem:k=>store.has(k)?store.get(k):null,setItem:(k,v)=>store.set(k,String(v)),removeItem:k=>store.delete(k)};
  h.context.window.THINK_GROW_CLOUD=true;
  const form=new Element('form'),idInput=new Element('input'),codeInput=new Element('input'),placed={before:[],after:[]};
  let submitted=0;
  form.querySelector=sel=>sel==='input[name=login]'?idInput:sel==='input[name=password]'?codeInput:null;
  form.before=(...n)=>placed.before.push(...n);form.after=(...n)=>placed.after.push(...n);form.requestSubmit=()=>{submitted++;};
  h.elements['login-form']=form;
  vm.runInContext('initStudentLoginHelpers()',h.context);
  assert.equal(codeInput.inputmode,'numeric');
  const who=placed.before[0],keypad=placed.after[0];
  const chips=all(who).filter(n=>(n.className||'').split(' ').includes('login-who-name'));
  assert.deepEqual(chips.map(c=>c.textContent),['kid-07','kid-03']);
  chips[1].onclick();await new Promise(r=>setImmediate(r));
  assert.equal(idInput.value,'kid-03');
  assert.equal(chips[1]['aria-pressed'],'true');
  const key=label=>keypad.children.find(n=>n.textContent===label);
  for(const d of ['1','2','3','4','5']){key(d).onclick();await new Promise(r=>setImmediate(r));}
  assert.equal(codeInput.value,'12345');assert.equal(submitted,0);
  key('⌫').onclick();await new Promise(r=>setImmediate(r));
  assert.equal(codeInput.value,'1234');
  for(const d of ['5','6','7']){key(d).onclick();await new Promise(r=>setImmediate(r));}
  assert.equal(codeInput.value,'123456');assert.equal(submitted,1,'sixth digit submits once; seventh is ignored');
  const forget=all(who).find(n=>n['aria-label']==='kid-07 기억 지우기');
  forget.onclick();await new Promise(r=>setImmediate(r));
  assert.deepEqual(JSON.parse(store.get('tg3_student_logins')),['kid-03']);
  vm.runInContext("rememberLogin('kid-09');for(let i=0;i<8;i++)rememberLogin('k'+i);",h.context);
  const saved=JSON.parse(store.get('tg3_student_logins'));
  assert.equal(saved.length,6);assert.equal(saved[0],'k7');
  assert.ok(!JSON.stringify([...store.values()]).includes('123456'),'codes are never stored');
});

test('class sign-in shows numbers only and signs in with number plus six digits',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}));
  const store=new Map();
  h.context.localStorage={getItem:k=>store.has(k)?store.get(k):null,setItem:(k,v)=>store.set(k,String(v)),removeItem:k=>store.delete(k)};
  h.context.window.THINK_GROW_CLOUD=true;
  const token='T'.repeat(32);
  h.context.location.hash='#class='+token;h.context.location.pathname='/essay.html';h.context.location.search='';
  let replaced=null;h.context.history={replaceState:(_s,_t,url)=>{replaced=url;h.context.location.hash='';}};
  const calls=[];
  h.context.fetch=async(url,options)=>{
    const body=options?.body?JSON.parse(options.body):null;calls.push({url,body});
    if(url.endsWith('/class-roster'))return {ok:true,json:async()=>({class_name:'3학년 2반',students:[{key:'k1',number:'1'},{key:'k7',number:'7'}]})};
    if(url.endsWith('/class-login'))return {ok:true,json:async()=>({id:'s7',role:'student',name:'학생'})};
    return {ok:false,status:401,json:async()=>({error:'login'})};
  };
  const panel=new Element('div'),form=new Element('form'),idInput=new Element('input'),codeInput=new Element('input');
  const classes=new Set();panel.classList={toggle:(c,on)=>on?classes.add(c):classes.delete(c)};
  panel.insertBefore=(node,ref)=>{const i=panel.children.indexOf(ref);node.parentElement=panel;panel.children.splice(i<0?panel.children.length:i,0,node);};
  form.querySelector=sel=>sel==='input[name=login]'?idInput:sel==='input[name=password]'?codeInput:null;
  form.before=(...n)=>n.forEach(x=>panel.insertBefore(x,form));form.after=(...n)=>n.forEach(x=>panel.append(x));
  panel.append(form);idInput.required=true;
  h.elements['login-form']=form;
  vm.runInContext('initStudentLoginHelpers()',h.context);
  for(const node of panel.children)if(!node.after)node.after=(...n)=>n.forEach(x=>panel.append(x));
  let accepted=null;h.context.acceptLogin=async a=>{accepted=a;};
  vm.runInContext('initClassSignin()',h.context);
  await new Promise(r=>setImmediate(r));await new Promise(r=>setImmediate(r));
  assert.equal(store.get('tg3_class_link'),token,'link is remembered on the device');
  assert.equal(replaced,'/essay.html','token is removed from the address bar');
  assert.ok(classes.has('is-class-mode'));assert.equal(idInput.required,false);
  assert.ok(classes.has('class-step-number')&&!classes.has('class-step-code'),'first screen shows only numbers');
  const box=panel.children.find(n=>n.id==='class-signin');
  const tiles=all(box).filter(n=>(n.className||'').split(' ').includes('class-number'));
  assert.deepEqual(tiles.map(t=>t.textContent),['1','7']);
  assert.ok(!JSON.stringify(calls).includes('kid-'),'no IDs are sent or shown');
  tiles[1].onclick();await new Promise(r=>setImmediate(r));
  assert.equal(tiles[1]['aria-pressed'],'true');
  assert.ok(classes.has('class-step-code')&&!classes.has('class-step-number'),'picking a number switches to the code screen');
  assert.ok(all(box).some(n=>n.textContent==='7번'));
  const keypad=panel.children.find(n=>n.id==='code-keypad');
  for(const d of '123456'){keypad.children.find(n=>n.textContent===d).onclick();await new Promise(r=>setImmediate(r));}
  await new Promise(r=>setImmediate(r));
  const login=calls.find(c=>c.url.endsWith('/class-login'));
  assert.deepEqual(login.body,{token,key:'k7',code:'123456'});
  assert.equal(accepted.id,'s7');assert.equal(codeInput.value,'');
  const again=all(box).find(n=>n.textContent==='← 번호 다시 고르기');
  again.onclick();await new Promise(r=>setImmediate(r));
  assert.ok(classes.has('class-step-number')&&!classes.has('class-step-code'),'back returns to the number screen');
  assert.ok(![...store.values()].some(v=>v.includes('123456')),'codes are never stored');
});

test('teacher code cards show number, name and spaced 6-digit code and print only the sheet',async()=>{
  const h=harness(async()=>({ok:true,json:async()=>({})}),null,'teacher');
  const body=new Element('body');const classes=new Set();body.dataset={role:'teacher'};
  body.classList={add:c=>classes.add(c),remove:c=>classes.delete(c),toggle:(c,on)=>on?classes.add(c):classes.delete(c),contains:c=>classes.has(c)};
  h.context.document.body=body;h.context.document.getElementById=id=>id==='code-card-overlay'?body.children.find(n=>n.id===id)||null:h.elements[id];
  let printed=0;h.context.window.print=()=>{printed++;};
  const calls=[];
  h.context.fetch=async(url,options)=>{calls.push(JSON.parse(options.body));return {ok:true,json:async()=>({class_name:'3학년 2반',cards:[
    {number:'2',name:'합성 학생',login:'s-0000000000000001',code:'123456',reset_required:false},
    {number:'10',name:'합성 친구',login:'s-0000000000000002',code:null,reset_required:true}]})};};
  await vm.runInContext("showCodeCards('class-1')",h.context);
  assert.deepEqual(calls[0],{action:'view-class-codes',class_id:'class-1'});
  const overlay=body.children.find(n=>n.id==='code-card-overlay');
  const cards=all(overlay).filter(n=>n.className==='code-card');
  assert.equal(cards.length,2);
  const text=c=>all(c).map(n=>n.textContent);
  assert.ok(text(cards[0]).includes('2번')&&text(cards[0]).includes('합성 학생')&&text(cards[0]).includes('123 456'));
  assert.ok(text(cards[1]).includes('재설정 필요'));
  all(overlay).find(n=>n.textContent==='인쇄').onclick();await new Promise(r=>setImmediate(r));
  assert.equal(printed,1);assert.ok(classes.has('print-code-cards'));
  all(overlay).find(n=>n.textContent==='닫기').onclick();await new Promise(r=>setImmediate(r));
  assert.ok(!body.children.includes(overlay));assert.ok(!classes.has('print-code-cards'));
});

// W2-b navigation lifecycle: leaving a view awaits its save first; a failed save
// keeps the user (and the view's hooks) in place, a successful one cleans up once.
function navigationHarness(role='student'){
  const h=harness(()=>({ok:true,json:async()=>({})}),null,role);
  const assigned=[];
  h.context.window.location={assign:href=>assigned.push(href)};
  vm.runInContext("var navCalls=[];",h.context);
  return {...h,assigned,calls:()=>JSON.parse(vm.runInContext('JSON.stringify(navCalls)',h.context))};
}
test('W2 navigation: a failed save blocks navigateTo and keeps both hooks for a retry',async()=>{
  const h=navigationHarness();
  vm.runInContext("beforeNavigate=async()=>{navCalls.push('save');throw new Error('저장하지 못했습니다');};cleanup=()=>navCalls.push('cleanup');",h.context);
  await vm.runInContext("navigateTo('/next')",h.context);
  assert.deepEqual(h.assigned,[]);
  assert.deepEqual(h.calls(),['save']);
  assert.equal(h.elements.notice.textContent,'저장하지 못했습니다');
  await vm.runInContext("navigateTo('/next')",h.context);
  assert.deepEqual(h.calls(),['save','save']);
  assert.deepEqual(h.assigned,[]);
});
test('W2 navigation: leaving awaits the save, then cleans up once and resets both hooks',async()=>{
  const h=navigationHarness();
  vm.runInContext("beforeNavigate=async()=>{navCalls.push('save-start');await Promise.resolve();await Promise.resolve();navCalls.push('save-end');};cleanup=()=>navCalls.push('cleanup');",h.context);
  await vm.runInContext("navigateTo('/next')",h.context);
  assert.deepEqual(h.calls(),['save-start','save-end','cleanup']);
  assert.deepEqual(h.assigned,['/next']);
  await vm.runInContext("navigateTo('/again')",h.context);
  assert.deepEqual(h.calls(),['save-start','save-end','cleanup']);
  assert.deepEqual(h.assigned,['/next','/again']);
});
test('W2 navigation: render keeps the current view when the save fails',async()=>{
  const h=navigationHarness();
  vm.runInContext("currentView='calendar';beforeNavigate=async()=>{navCalls.push('save');throw new Error('저장 실패');};cleanup=()=>navCalls.push('cleanup');",h.context);
  const marker=new Element('p');marker.textContent='작성 중인 답안';
  h.elements.workspace.replaceChildren(marker);
  await assert.rejects(vm.runInContext("render('student-home')",h.context),/저장 실패/);
  assert.equal(vm.runInContext('currentView',h.context),'calendar');
  assert.deepEqual(h.calls(),['save']);
  assert.deepEqual(h.elements.workspace.children,[marker]);
});
test('W2 navigation: utility panels follow the same leave rule',async()=>{
  const h=navigationHarness();
  vm.runInContext("beforeNavigate=async()=>{navCalls.push('save');throw new Error('저장 실패');};cleanup=()=>navCalls.push('cleanup');",h.context);
  const marker=new Element('p');
  h.elements.workspace.replaceChildren(marker);
  await vm.runInContext("openUtilityPanel('settings','내 기록·설정','화면 설정')",h.context);
  assert.deepEqual(h.calls(),['save']);
  assert.deepEqual(h.elements.workspace.children,[marker]);
  assert.equal(h.elements.notice.textContent,'저장 실패');
});
test('W2 navigation: a view that replaces its cleanup gets the previous one run exactly once',async()=>{
  const h=navigationHarness();
  vm.runInContext("beforeNavigate=async()=>{navCalls.push('save');};cleanup=()=>navCalls.push('old-cleanup');",h.context);
  await vm.runInContext("render('student-home')",h.context);
  assert.deepEqual(h.calls().slice(0,2),['save','old-cleanup']);
  assert.equal(h.calls().filter(call=>call==='old-cleanup').length,1);
  await vm.runInContext("navigateTo('/next')",h.context);
  assert.equal(h.calls().filter(call=>call==='old-cleanup').length,1);
});

function problemBankHarness(extra = {}) {
  const requests = [];
  const h = harness(async () => ({ ok: true, json: async () => ({}) }), null, 'teacher');
  h.requests = requests;
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../학생용_프로그램/essay-extra.js'),'utf8'),h.context);
  h.context.fetch = async (url, options) => {
    const body = options?.body ? JSON.parse(options.body) : null;
    requests.push({ url, body });
    if (extra.handler) {
      const handled = await extra.handler(url, body);
      if (handled !== undefined) return { ok: true, json: async () => handled };
    }
    return { ok: true, json: async () => [] };
  };
  return h;
}
const buttonNamed = (h, text) => all(h.elements.workspace).find(n => n.tagName === 'BUTTON' && n.textContent === text);
const tick = () => new Promise(r => setImmediate(r));

test('Problem bank: opens as a list; the editor stays hidden until a new problem or edit is chosen', async () => {
  const h = problemBankHarness();
  await vm.runInContext("problemView($('workspace'))", h.context);
  const editorBox = all(h.elements.workspace).find(n => (n.className || '').includes('problem-editor-card'));
  assert.ok(editorBox);
  assert.equal(editorBox.hidden, true);
  assert.equal(all(editorBox).some(n => n.name === 'title'), false);
  assert.equal(buttonNamed(h, '문제 저장'), undefined);
  assert.ok(buttonNamed(h, '새 문제 만들기'));
  let scrolled = 0, focused = 0;
  editorBox.scrollIntoView = () => { scrolled += 1; };
  await openNewProblem(h);
  assert.equal(scrolled, 1, 'opening the editor scrolls to it');
  const titleInput = all(editorBox).find(n => n.name === 'title');
  assert.equal(typeof titleInput.focus, 'undefined', 'harness inputs lack focus; optional call must not throw');
  assert.equal(editorBox.hidden, false);
  assert.ok(all(editorBox).some(n => n.name === 'title'));
  await buttonNamed(h, '닫기').onclick();
  assert.equal(editorBox.hidden, true);
});

test('Problem bank: editor order, grade list, subject datalist and save row buttons', async () => {
  const h = problemBankHarness();
  await vm.runInContext("problemView($('workspace'))", h.context);
  await openNewProblem(h);
  const names = all(h.elements.workspace).filter(n => ['INPUT', 'SELECT', 'TEXTAREA'].includes(n.tagName) && n.name).map(n => n.name);
  const order = ['title', 'grade', 'subject', 'unit', 'question_type', 'body', 'model_answer', 'hint', 'teacher_memo', 'char_limit', 'evaluation_mode'];
  const positions = order.map(name => names.indexOf(name));
  assert.ok(positions.every(i => i >= 0), 'all problem fields exist');
  assert.deepEqual([...positions].sort((a, b) => a - b), positions, 'fields follow the planned order');
  const grade = all(h.elements.workspace).find(n => n.name === 'grade');
  assert.equal(grade.tagName, 'SELECT');
  assert.deepEqual(grade.children.map(o => o.value), ['', '1', '2', '3', '4', '5', '6']);
  assert.deepEqual(grade.children.map(o => o.textContent).slice(1, 4), ['초1', '초2', '초3']);
  const datalist = all(h.elements.workspace).find(n => n.tagName === 'DATALIST');
  assert.ok(datalist && datalist.children.some(o => o.value === '과학'));
  assert.equal(all(h.elements.workspace).find(n => n.name === 'subject').list, datalist.id);
  assert.ok(buttonNamed(h, '문제 저장'));
  assert.ok(buttonNamed(h, '저장 후 과제 내기'));
  const more = all(h.elements.workspace).find(n => n.tagName === 'DETAILS' && n.children[0]?.textContent === '더보기');
  assert.ok(more);
  const inMore = all(more).filter(n => n.tagName === 'BUTTON').map(n => n.textContent);
  assert.deepEqual(inMore, ['임시 저장', '미리보기', '새 문제로 복제']);
  const primaries = all(buttonNamed(h, '문제 저장').parentElement).filter(n => n.tagName === 'BUTTON' && n.className === 'button-primary');
  assert.equal(primaries.length, 1);
});

test('Problem bank: a stored grade that is not in the list is kept in the editor and saved unchanged', async () => {
  const odd = { id: 'p_odd', title: '옛 문제', subject: '과학', grade: '5-6학년군', unit: '', body: '내용', question_type: 'essay', rubrics: [{ label: '근거', max_score: 4 }] };
  const h = problemBankHarness({ handler: (url, body) => (body?.problem ? { id: 'p_new' } : undefined) });
  h.context.__odd = odd;
  vm.runInContext('problems = [__odd];', h.context);
  await vm.runInContext("problemView($('workspace'))", h.context);
  await buttonNamed(h, '수정').onclick();
  const grade = all(h.elements.workspace).find(n => n.name === 'grade');
  assert.equal(grade.value, '5-6학년군');
  assert.ok(grade.children.some(o => o.value === '5-6학년군'));
  await buttonNamed(h, '문제 저장').onclick();
  const saved = h.requests.find(r => r.body?.problem);
  assert.equal(saved.body.problem.grade, '5-6학년군');
  assert.equal(saved.body.problem.id, 'p_odd');
});

test('Problem bank: grade and subject filters list only stored values and still narrow the results', async () => {
  const rows = [
    { id: 'a', title: '가', subject: '과학', grade: '5', unit: '', rubrics: [] },
    { id: 'b', title: '나', subject: '국어', grade: '3', unit: '', rubrics: [] },
    { id: 'c', title: '다', subject: '과학', grade: '5', unit: '', rubrics: [] },
  ];
  const h = problemBankHarness();
  h.context.__rows = rows;
  vm.runInContext('problems = __rows;', h.context);
  await vm.runInContext("problemView($('workspace'))", h.context);
  const gradeFilter = all(h.elements.workspace).find(n => n.name === 'gradeFilter');
  const subjectFilter = all(h.elements.workspace).find(n => n.name === 'subjectFilter');
  assert.equal(gradeFilter.tagName, 'SELECT');
  assert.deepEqual(gradeFilter.children.map(o => o.value), ['', '3', '5']);
  assert.deepEqual(subjectFilter.children.map(o => o.value), ['', '국어', '과학']);
  const rowCount = () => all(h.elements.workspace).filter(n => (n.className || '').split(' ').includes('problem-row')).length;
  assert.equal(rowCount(), 3);
  subjectFilter.value = '과학';
  gradeFilter.value = '5';
  gradeFilter.oninput();
  assert.equal(rowCount(), 2);
});

test('Problem bank: opening the archived fold twice loads once and never adds a second card', async () => {
  const h = problemBankHarness({ handler: url => (url.includes('archived-problems') ? [{ id: 'old1', title: '보관 문제', version: 2 }] : undefined) });
  await vm.runInContext("problemView($('workspace'))", h.context);
  const fold = all(h.elements.workspace).find(n => n.tagName === 'DETAILS' && n.children[0]?.textContent === '보관된 문제·이전 버전');
  assert.ok(fold);
  const cards = () => all(h.elements.workspace).filter(n => (n.className || '').split(' ').includes('card') && n.tagName === 'SECTION').length;
  const before = cards();
  fold.open = true; fold.ontoggle(); await tick(); await tick();
  fold.open = false; fold.ontoggle();
  fold.open = true; fold.ontoggle(); await tick(); await tick();
  assert.equal(h.requests.filter(r => r.url.includes('archived-problems')).length, 1);
  assert.equal(cards(), before);
  assert.equal(all(fold).filter(n => n.tagName === 'BUTTON' && n.textContent === '복원').length, 1);
});

test('Problem bank: files chosen for a new problem upload through attachment-add after the first save returns an id', async () => {
  const h = problemBankHarness({ handler: (url, body) => (body?.problem ? { id: 'p_created' } : body?.base64 ? { id: 'att1', name: body.name } : undefined) });
  h.context.FileReader = class { readAsDataURL(f) { this.result = 'data:text/plain;base64,' + Buffer.from(f.text).toString('base64'); Promise.resolve().then(() => this.onload()); } };
  await vm.runInContext("problemView($('workspace'))", h.context);
  await openNewProblem(h);
  assert.equal(all(h.elements.workspace).some(n => n.textContent === '첨부는 문제를 저장한 뒤 다시 열어 추가하세요.'), false);
  const file = all(h.elements.workspace).find(n => n.name === 'attachment');
  assert.ok(file, 'a new problem can already choose files');
  file.files = [{ name: '참고.txt', type: 'text/plain', size: 12, text: '가상 참고자료' }];
  file.onchange(); await tick(); await tick();
  assert.ok(all(h.elements.workspace).some(n => (n.textContent || '').startsWith('참고.txt')));
  all(h.elements.workspace).find(n => n.name === 'title').value = '첨부 시험';
  all(h.elements.workspace).find(n => n.name === 'subject').value = '과학';
  all(h.elements.workspace).find(n => n.name === 'body').value = '본문';
  await buttonNamed(h, '문제 저장').onclick();
  const posts = h.requests.filter(r => r.body);
  assert.equal(posts[0].url.endsWith('/problem'), true);
  assert.equal(posts[1].url.endsWith('/attachment-add'), true);
  assert.equal(posts[1].body.problem_id, 'p_created');
  assert.equal(posts[1].body.name, '참고.txt');
  assert.equal(Buffer.from(posts[1].body.base64, 'base64').toString('utf8'), '가상 참고자료');
});

test('Problem bank: a failed attachment upload keeps the saved problem and does not retry the save', async () => {
  const h = problemBankHarness({ handler: (url, body) => { if (body?.problem) return { id: 'p_created' }; if (body?.base64) throw Error('용량 초과'); return undefined; } });
  h.context.FileReader = class { readAsDataURL() { this.result = 'data:text/plain;base64,QQ=='; Promise.resolve().then(() => this.onload()); } };
  await vm.runInContext("problemView($('workspace'))", h.context);
  await openNewProblem(h);
  const file = all(h.elements.workspace).find(n => n.name === 'attachment');
  file.files = [{ name: 'a.txt', type: 'text/plain', size: 1 }];
  file.onchange(); await tick(); await tick();
  all(h.elements.workspace).find(n => n.name === 'title').value = 'T';
  all(h.elements.workspace).find(n => n.name === 'subject').value = '과학';
  all(h.elements.workspace).find(n => n.name === 'body').value = 'B';
  await buttonNamed(h, '문제 저장').onclick();
  assert.equal(h.requests.filter(r => r.body?.problem).length, 1);
  assert.equal(h.requests.filter(r => r.body?.base64).length, 1);
});

test('Problem bank: shared sections hook is called when the online script defines it', async () => {
  const h = problemBankHarness();
  vm.runInContext('var __shared = 0; function problemShareSections(parent){ __shared += 1; }', h.context);
  await vm.runInContext("problemView($('workspace'))", h.context);
  assert.equal(vm.runInContext('__shared', h.context), 1);
  const h2 = problemBankHarness();
  await assert.doesNotReject(vm.runInContext("problemView($('workspace'))", h2.context));
});

// ASSIGN-UI-F: problem bank to deployment in one flow, search, labels, bundle layout.
const ASSIGN_PROBLEMS = [
  { id: 'p1', title: '증발 원리', subject: '과학', grade: '5', rubrics: [{ max_score: 4 }] },
  { id: 'p2', title: '글쓰기 경험', subject: '국어', grade: '3', rubrics: [{ max_score: 5 }] },
  { id: 'p3', title: '옛 문제', subject: '', grade: '5-6학년군', rubrics: [{ max_score: 3 }] },
];
async function assignDeployHarness({ preset = null, list = ASSIGN_PROBLEMS } = {}) {
  const h = problemBankHarness({ handler: url => (url.includes('students') ? [] : undefined) });
  h.context.__list = list;
  vm.runInContext("classId='c1';classes=[{id:'c1',name:'5-2',owner:true}];assignments=[];problems=__list;", h.context);
  if (preset) { h.context.__preset = preset; vm.runInContext('assignPreset=__preset;', h.context); }
  await vm.runInContext("assignmentView($('workspace'))", h.context);
  const byName = name => all(h.elements.workspace).find(n => n.name === name);
  return { h, byName };
}

test('Assignment deploy: option labels carry subject and grade', async () => {
  const { byName } = await assignDeployHarness();
  const labels = byName('problem').children.map(o => o.textContent);
  assert.deepEqual(labels, ['증발 원리 · 과학 · 초5', '글쓰기 경험 · 국어 · 초3', '옛 문제 · 5-6학년군']);
  assert.deepEqual(byName('extra').children.map(o => o.textContent), labels);
});

test('Assignment deploy: preset problem opens the fold and selects it; a missing one gives a notice', async () => {
  const { h, byName } = await assignDeployHarness({ preset: { problemId: 'p2' } });
  assert.equal(foldDetails(h.elements.workspace, '새 과제 배포').open, true);
  assert.equal(byName('problem').value, 'p2');
  assert.equal(vm.runInContext('assignPreset', h.context), null, 'preset is consumed');
  const missing = await assignDeployHarness({ preset: { problemId: 'gone' } });
  assert.notEqual(missing.byName('problem').value, 'gone');
  assert.ok(missing.h.elements.notice.textContent.includes('고른 문제를 찾지 못했습니다'));
});

test('Problem bank: 과제로 내기 on a list row and 저장 후 과제 내기 hand the problem to the deploy fold', async () => {
  const h = problemBankHarness({ handler: (url, body) => (body?.problem ? { id: 'p_new' } : url.includes('students') ? [] : undefined) });
  h.context.__list = ASSIGN_PROBLEMS;
  vm.runInContext("classId='c1';classes=[{id:'c1',name:'5-2',owner:true}];assignments=[];problems=__list;", h.context);
  await vm.runInContext("problemView($('workspace'))", h.context);
  const rowButtons = all(h.elements.workspace).filter(n => n.tagName === 'BUTTON' && n.textContent === '과제로 내기');
  assert.equal(rowButtons.length, 3);
  let captured = null;
  h.context.render = async view => { captured = [view, vm.runInContext('assignPreset', h.context)]; };
  await rowButtons[1].onclick();
  assert.deepEqual(JSON.parse(JSON.stringify(captured)), ['assignments', { problemId: 'p2' }]);
  captured = null;
  await openNewProblem(h);
  const title = all(h.elements.workspace).find(n => n.name === 'title');
  title.value = '새 문제';
  h.context.refresh = async () => {};
  await buttonNamed(h, '저장 후 과제 내기').onclick();
  assert.deepEqual(JSON.parse(JSON.stringify(captured)), ['assignments', { problemId: 'p_new' }]);
});

test('Problem bank: 저장 후 과제 내기 on an edited problem hands over the new version id the server returns', async () => {
  // Saving an existing problem archives it and stores a new version under a new id.
  const h = problemBankHarness({ handler: (url, body) => (body?.problem ? { id: 'p2_v2' } : url.includes('students') ? [] : undefined) });
  h.context.__list = ASSIGN_PROBLEMS;
  vm.runInContext("classId='c1';classes=[{id:'c1',name:'5-2',owner:true}];assignments=[];problems=__list;", h.context);
  await vm.runInContext("problemView($('workspace'))", h.context);
  const editButtons = all(h.elements.workspace).filter(n => n.tagName === 'BUTTON' && n.textContent === '수정');
  await editButtons[1].onclick();
  let captured = null;
  h.context.refresh = async () => {};
  h.context.render = async view => { captured = [view, vm.runInContext('assignPreset', h.context)]; };
  await buttonNamed(h, '저장 후 과제 내기').onclick();
  assert.deepEqual(JSON.parse(JSON.stringify(captured)), ['assignments', { problemId: 'p2_v2' }]);
});

test('Assignment deploy: problem search hides non-matching options but keeps the selected one', async () => {
  const { byName } = await assignDeployHarness();
  const search = byName('problemSearch');
  byName('problem').value = 'p1';
  search.value = '국어';
  search.oninput();
  const hidden = sel => byName(sel).children.map(o => !!o.hidden);
  assert.deepEqual(hidden('problem'), [false, false, true], 'selected option stays visible, non-matching hidden');
  assert.deepEqual(hidden('extra'), [true, false, true]);
  search.value = '';
  search.oninput();
  assert.deepEqual(hidden('problem'), [false, false, false]);
});

test('Assignment deploy: bundle title shows only with two or more problems, and a missing title is rejected', async () => {
  const { h, byName } = await assignDeployHarness();
  const titleLabel = byName('bundleTitle').parentElement;
  assert.equal(titleLabel.hidden, true);
  const addExtra = buttonNamed(h, '문항 넣기');
  assert.ok(addExtra);
  assert.equal(buttonNamed(h, '선택 문항 추가'), undefined);
  byName('extra').value = 'p2';
  await addExtra.onclick();
  assert.equal(titleLabel.hidden, false);
  const fold = all(h.elements.workspace).find(n => (n.className || '').includes('assign-bundle-fold'));
  assert.equal(fold.open, true);
  const calls = [];
  const original = h.context.fetch;
  h.context.fetch = async (url, options) => { calls.push(url); return original(url, options); };
  let shown = null;
  h.context.showError = e => { shown = e.message; };
  await buttonNamed(h, '배포 확정').onclick();
  assert.equal(shown, '여러 문항 과제 제목을 입력해 주세요.');
  assert.equal(calls.some(u => u.includes('bundle')), false);
  await buttonNamed(h, '빼기').onclick();
  assert.equal(titleLabel.hidden, true);
});

// ASSIGN-UI-G: grading screen, bulk publish, legend, bundle grouping.
async function reportHarness({ students, publishFail = [], permission = true } = {}) {
  const publishCalls = [];
  const report = {
    assignment: { id: 'a1', title: '증발', due_at: null },
    problem: { id: 'p1', title: '증발 원리', body: '설명', model_answer: '모범', evaluation_mode: 'score',
      rubrics: [
        { id: 'r1', label: '핵심 개념', max_score: 4, description: '입자', level_guide: { 0: '근거 없음', 4: '명확함', 2: '부분' } },
        { id: 'r2', label: '표현', max_score: 3, description: '문장', level_guide: JSON.stringify({ 3: '정확함', 1: '' }) },
        { id: 'r3', label: '태도', max_score: 2, description: '참여', level_guide: {} },
      ] },
    students,
  };
  const h = problemBankHarness({ handler: (url, body) => {
    if (url.includes('/submissions')) return report;
    if (url.includes('/history')) return [];
    if (url.includes('/publish')) {
      publishCalls.push(body.grading_id);
      if (publishFail.includes(body.grading_id)) throw new Error('fail');
      return { ok: true };
    }
    return undefined;
  } });
  const confirms = [];
  h.context.appConfirm = async (m, o) => { confirms.push(m); return true; };
  if (!permission) h.context.selectedClassPermission = () => false;
  h.context.__report = report;
  return { h, report, publishCalls, confirms };
}
const reportStudents = () => [
  { student_id: 's1', number: 1, name: '가', submission_status: 'submitted', grading_status: 'graded', version: { id: 'v1', body: 'a' }, grade: { id: 'g1' } },
  { student_id: 's2', number: 2, name: '나', submission_status: 'submitted', grading_status: 'graded', version: { id: 'v2', body: 'b' }, grade: { id: 'g2' } },
  { student_id: 's3', number: 3, name: '다', submission_status: 'submitted', grading_status: 'ungraded', version: { id: 'v3', body: 'c' }, grade: null },
  { student_id: 's4', number: 4, name: '라', submission_status: 'not_started', grading_status: null, version: null, grade: null },
];

test('Report: legend shows counts and bulk publish publishes only graded students after confirming', async () => {
  const { h, publishCalls, confirms } = await reportHarness({ students: reportStudents() });
  await vm.runInContext("openReport($('workspace'),'a1')", h.context);
  const legend = all(h.elements.workspace).find(n => (n.className || '') === 'report-progress-legend');
  assert.ok(legend);
  assert.deepEqual(all(legend).filter(n => n.textContent).map(n => n.textContent), ['제출 3명', '미제출 1명', '채점 대기 1명']);
  const bulk = buttonNamed(h, '결과 한꺼번에 공개');
  assert.equal(bulk.disabled, false);
  await bulk.onclick();
  assert.equal(confirms.length, 1);
  assert.ok(confirms[0].includes('2명'));
  assert.deepEqual(publishCalls, ['g1', 'g2']);
  assert.ok(h.elements.notice.textContent.includes('2명의 결과를 공개했습니다'));
});

test('Report: bulk publish ignores a second click and redraws while it is running', async () => {
  const { h, publishCalls } = await reportHarness({ students: reportStudents() });
  await vm.runInContext("openReport($('workspace'),'a1')", h.context);
  const bulk = buttonNamed(h, '결과 한꺼번에 공개');
  const original = h.context.fetch;
  let release;
  const gate = new Promise(r => { release = r; });
  h.context.fetch = async (url, options) => { if (url.includes('/publish')) await gate; return original(url, options); };
  const first = bulk.onclick();
  await tick();
  assert.equal(bulk.disabled, true);
  assert.equal(bulk.textContent, '공개하는 중…');
  await bulk.onclick();
  release();
  await first;
  assert.deepEqual(publishCalls, ['g1', 'g2']);
});

test('Report: bulk publish keeps going after a failure and reports names', async () => {
  const { h, publishCalls } = await reportHarness({ students: reportStudents(), publishFail: ['g1'] });
  await vm.runInContext("openReport($('workspace'),'a1')", h.context);
  await buttonNamed(h, '결과 한꺼번에 공개').onclick();
  assert.deepEqual(publishCalls, ['g1', 'g2']);
  assert.equal(h.elements.notice.textContent, '1명 공개, 1명 실패: 가');
});

test('Report: bulk publish is disabled with no graded students or without publish permission', async () => {
  const none = reportStudents().map(s => ({ ...s, grading_status: s.version ? 'ungraded' : null, grade: null }));
  const a = await reportHarness({ students: none });
  await vm.runInContext("openReport($('workspace'),'a1')", a.h.context);
  assert.equal(buttonNamed(a.h, '결과 한꺼번에 공개').disabled, true);
  const b = await reportHarness({ students: reportStudents(), permission: false });
  await vm.runInContext("openReport($('workspace'),'a1')", b.h.context);
  assert.equal(buttonNamed(b.h, '결과 한꺼번에 공개').disabled, true);
});

test('Grade screen: title with problem, n / m position, level guide details and no emoji badge', async () => {
  const students = reportStudents();
  students[1].grade = { id: 'g2', auto_graded: true, scores: {} };
  const { h, report } = await reportHarness({ students });
  h.context.__student = report.students[1];
  await vm.runInContext("gradeView($('workspace'),__report,__student)", h.context);
  const nodes = all(h.elements.workspace);
  assert.ok(nodes.some(n => n.tagName === 'H2' && n.textContent === '증발 원리 · 나'));
  assert.ok(nodes.some(n => (n.className || '').includes('grade-position') && n.textContent === '제출 2 / 3번째'));
  const guides = nodes.filter(n => (n.className || '') === 'grade-level-guide');
  assert.equal(guides.length, 2, 'the criterion with an empty guide has none');
  const items = g => all(g).filter(n => n.tagName === 'LI').map(n => n.textContent);
  assert.deepEqual(items(guides[0]), ['4점: 명확함', '2점: 부분', '0점: 근거 없음']);
  assert.deepEqual(items(guides[1]), ['3점: 정확함']);
  const badge = nodes.find(n => (n.className || '').includes('grade-auto-badge'));
  assert.equal(badge.textContent, '자동 채점 결과가 들어 있습니다. 확인한 뒤 채점 완료·공개를 해 주세요.');
});

test('Assignment list: a bundle becomes one card with a row per problem; singles stay as they were', async () => {
  const h = problemBankHarness({ handler: url => (url.includes('students') ? [] : undefined) });
  h.context.__a = [
    { id: 'x2', class_id: 'c1', title: '둘째', state: 'published', bundle: { id: 'b1', title: '묶음 과제', position: 1 } },
    { id: 's1', class_id: 'c1', title: '단일', state: 'published' },
    { id: 'x1', class_id: 'c1', title: '첫째', state: 'published', bundle: { id: 'b1', title: '묶음 과제', position: 0 } },
  ];
  vm.runInContext("classId='c1';classes=[{id:'c1',name:'5-2',owner:true}];assignments=__a;problems=[];", h.context);
  await vm.runInContext("assignmentView($('workspace'))", h.context);
  const nodes = all(h.elements.workspace);
  const bundles = nodes.filter(n => (n.className || '').includes('assignment-bundle-card'));
  assert.equal(bundles.length, 1);
  assert.equal(all(bundles[0]).filter(n => n.dataset?.assignmentId).map(n => n.dataset.assignmentId).join(), 'x1,x2');
  assert.ok(all(bundles[0]).some(n => n.tagName === 'H3' && n.textContent === '묶음 과제 · 2문항'));
  assert.ok(all(bundles[0]).some(n => n.tagName === 'H3' && n.textContent === '1번 · 첫째'));
  assert.equal(nodes.filter(n => n.dataset?.assignmentId).length, 3);
  assert.equal(buttonCount(nodes), 3);
  function buttonCount(list) { return list.filter(n => n.tagName === 'BUTTON' && n.textContent === '제출 현황·채점').length; }
});
