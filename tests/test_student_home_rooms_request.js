'use strict';
// Controlled DOM/VM smoke only (mock fetch; no network, Firebase, browser or backend).
// The student home draws two cards that both need the student's classes:
// "학급 AI 사용 약속" (cloud-learning-ui.js) and "선생님이 안내한 외부 수업 링크" (cloud-external-links-ui.js).
// They must share ONE in-flight memberships request, and must never reuse a settled result.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const test=require('node:test');
const root=path.resolve(__dirname,'..');

class Element {
  constructor(tag) {
    this.tagName=tag.toLowerCase(); this.children=[]; this.dataset={}; this._text=''; this._value=''; this.disabled=false; this.checked=false; this.hidden=false;
    const classes=new Set(); this.classList={add:v=>classes.add(v),remove:v=>classes.delete(v),contains:v=>classes.has(v),toggle:(v,on)=>on?classes.add(v):classes.delete(v)};
    this.style={};
  }
  set textContent(value) { this._text=String(value??''); this.children=[]; }
  get textContent() { return this._text+this.children.map(c=>c.textContent).join(''); }
  set value(value) { this._value=String(value??''); }
  get value() { return this.tagName==='select' && !this._value ? this.children[0]?.value||'' : this._value; }
  set innerHTML(_) { throw new Error('Unsafe HTML write'); }
  get innerHTML() { throw new Error('Unexpected HTML read'); }
  append(...values) {
    for(let child of values) {
      if(!(child instanceof Element)) { const text=new Element('#text'); text.textContent=child; child=text; }
      child.parentElement=this; this.children.push(child);
    }
  }
  prepend(...values) { const prior=this.children; this.children=[]; this.append(...values); this.children.push(...prior); }
  replaceChildren(...values) { this.children=[];this._text='';this.append(...values); }
  remove() { if(this.parentElement) this.parentElement.children=this.parentElement.children.filter(c=>c!==this); }
  matches(selector) {
    const tagged=selector.match(/^([a-z0-9]+)\[([a-zA-Z-]+)="([^"]+)"\]$/);
    if(tagged) return this.tagName===tagged[1] && String(this[tagged[2]]??'')===tagged[3];
    const named=selector.match(/^\[name="([^"]+)"\]$/); if(named) return this.name===named[1];
    const dotted=selector.split('.'); return this.tagName===dotted[0] && (!dotted[1] || String(this.className||'').split(' ').includes(dotted[1]));
  }
  querySelectorAll(selector) { const selectors=selector.split(',').map(s=>s.trim()),all=[]; const visit=e=>{ for(const c of e.children){if(selectors.some(s=>c.matches(s)))all.push(c);visit(c);} };visit(this);return all; }
  querySelector(selector) { return this.querySelectorAll(selector)[0]||null; }
  contains(other) { return this===other||this.children.some(child=>child.contains(other)); }
  setAttribute(key,value) { this[key]=value; }
  getAttribute(key) { return this[key]===undefined?null:this[key]; }
  removeAttribute(key) { delete this[key]; }
  get parentNode() { return this.parentElement||null; }
  get nextSibling() { const list=this.parentElement?.children||[]; return list[list.indexOf(this)+1]||null; }
  get previousSibling() { const list=this.parentElement?.children||[]; return list[list.indexOf(this)-1]||null; }
  insertBefore(node,ref) { node.remove(); node.parentElement=this; const index=ref?this.children.indexOf(ref):-1; if(index<0)this.children.push(node); else this.children.splice(index,0,node); return node; }
  removeChild(node) { node.remove(); return node; }
  closest(tag) { for(let node=this;node;node=node.parentElement) if(node.tagName===tag) return node; return null; }
  focus() { this.focusCount=(this.focusCount||0)+1; }
  addEventListener(type,handler,options) { (this._listeners??={})[type]??=[]; this._listeners[type].push({handler,once:!!options?.once}); }
  removeEventListener() {}
  fire(type) { for(const item of [...(this._listeners?.[type]||[])]) { if(item.once) this._listeners[type]=this._listeners[type].filter(x=>x!==item); item.handler({type}); } }
  dispatchEvent(event) { return this['on'+event.type]?.(event); }
  click() { if(!this.disabled) return this.onclick?.(); }
  scrollIntoView() {}
  getContext() { return {beginPath(){},moveTo(){},lineTo(){},stroke(){}}; }
}
const clone=value=>JSON.parse(JSON.stringify(value));
const iso='2026-10-17T01:02:03+00:00';

function harness(responses) {
  const calls=[],failures=[],body=new Element('body');body.dataset.role='student';
  const ids=new Map();for(const id of ['notice','auth','workspace']) ids.set(id,new Element('div'));
  const document={body,createElement:tag=>new Element(tag),createElementNS:(ns,tag)=>new Element(tag),createTextNode:value=>{const text=new Element('#text');text.textContent=value;return text;},getElementById:id=>ids.get(id)||null,querySelector:selector=>body.querySelector(selector),addEventListener(){},removeEventListener(){}};
  const context=vm.createContext({document,URL,URLSearchParams,Blob,Date,Map,Set,Event,console,
    location:{origin:'https://school.test',protocol:'https:',hash:'',pathname:'/학생용_프로그램/essay.html'},
    localStorage:{getItem:()=>null,setItem(){}},crypto:{randomUUID:()=> 'test-request-uuid'},
    confirm:()=>true,prompt:()=> '',appConfirm:async()=>true,appAlert(){},appPrompt:async()=> '',setTimeout,clearTimeout,setInterval:()=>0,clearInterval(){},
    fetch:async(url,options={})=> {
      if(url==='/api/games/participation') return {ok:true,status:200,json:async()=>({games:[]})};
      assert.ok(url.startsWith('/api/essay/'),url);
      const parsed=new URL(url,'https://school.test'),action=parsed.pathname.split('/').at(-1),params=Object.fromEntries(parsed.searchParams);
      calls.push({action,params,method:options.method||'GET'});
      if(!responses.has(action)) return {ok:false,status:501,json:async()=>({error:'UNMOCKED ACTION '+action})};
      let result=responses.get(action);
      if(typeof result==='function') result=await result({action,params});
      if(result?.error) return {ok:false,status:result.status||403,json:async()=>clone(result)};
      return {ok:true,status:200,json:async()=>clone(result)};
    }});
  context.window=context;context.window.addEventListener=()=>{};context.window.removeEventListener=()=>{};context.window.print=()=>{};
  const run=source=>vm.runInContext(source,context);
  const essay=fs.readFileSync(path.join(root,'학생용_프로그램/essay.js'),'utf8');
  run(essay.slice(0,essay.indexOf("$('login-form').onsubmit=")));
  for(const name of ['essay-dashboard.js','essay-weekly-calendar.js','essay-problem.js','essay-student-answer.js','essay-student-home.js','essay-student-courses.js']) run(fs.readFileSync(path.join(root,'학생용_프로그램',name),'utf8'));
  for(const name of ['essay-extra.js','essay-foundation.js','essay-curriculum.js','essay-stage2.js','essay-stage3.js','essay-stage4.js']) {
    let source=fs.readFileSync(path.join(root,'학생용_프로그램',name),'utf8');
    if(name==='essay-stage4.js') source=source.replaceAll('window.classId','classId').replaceAll('window.assignments','assignments');
    run(source);
  }
  run('var onboardingView=async function(){return "backup-wrapper-preserved"}; var originalOnboarding=onboardingView;');
  // Same order as scripts/firebase_prepare.py: learning UI first, then the external links module.
  for(const name of ['cloud-learning-ui.js','cloud-class-points-ui.js','cloud-external-links-ui.js','cloud-ui-scope.js']) run(fs.readFileSync(path.join(root,'cloud/site',name),'utf8'));
  run('var mount=document.createElement("main");');
  body.append(run('mount'));
  context.captureFailure=error=>failures.push(error.message);
  run('showError=captureFailure; render=async function(){}; refresh=async function(){};');
  run('classes=[];classId="";');
  const mount=run('mount');
  const nodes=selector=>mount.querySelectorAll(selector);
  return {context,run,mount,calls,failures,nodes,responses};
}
async function tick(){ for(let i=0;i<4;i++) await new Promise(resolve=>setImmediate(resolve)); }
const PROMISE_TITLE='학급 AI 사용 약속',LINKS_TITLE='선생님이 안내한 외부 수업 링크';
// A later draw appends new cards to the same mount, so the newest card with the title is the one to read.
const cardOf=(h,title)=>{const found=h.nodes('section').filter(s=>s.querySelector('h2')?.textContent===title).at(-1);assert.ok(found,'Missing card '+title);return found;};
const count=(h,action)=>h.calls.filter(c=>c.action===action).length;
function setup(rooms,extra={}) {
  const responses=new Map([['memberships',rooms],
    ['ai-promise',({params})=>({class_id:params.class_id,rules:['규칙 '+params.class_id],acknowledged:true})],
    ['external-links-student',({params})=>({class_id:params.class_id,links:[{id:'l-'+params.class_id,title:'링크 '+params.class_id,host:'classroom.google.com',notice:'안내 '+params.class_id,expires_at:'2026-10-17T01:02:03+00:00'}]})],
    ...Object.entries(extra)]);
  return harness(responses);
}
const draw=async h=>{await h.run('studentHome(mount)');await tick();};

test('one student home draw asks for memberships once and both cards use that answer',async()=>{
  const h=setup([{id:'c1',name:'하나뿐인 학급'}]);
  await draw(h);
  assert.equal(count(h,'memberships'),1,'memberships must be requested once per student home draw');
  const promise=cardOf(h,PROMISE_TITLE),links=cardOf(h,LINKS_TITLE);
  assert.deepEqual(promise.querySelector('select').children.map(o=>o.value),['c1']);
  assert.equal(promise.querySelector('select').children[0].textContent,'하나뿐인 학급');
  assert.match(promise.textContent,/규칙 c1/);
  assert.match(links.textContent,/승인된 사이트: classroom\.google\.com/);
  assert.match(links.textContent,/링크 c1/);
  assert.deepEqual(h.calls.filter(c=>c.action==='ai-promise').map(c=>c.params.class_id),['c1']);
  assert.deepEqual(h.calls.filter(c=>c.action==='external-links-student').map(c=>c.params.class_id),['c1']);
  assert.deepEqual(h.failures,[]);
});

test('a settled request is not reused: every draw asks again, the same number of times, and uses the new answer',async()=>{
  const h=setup([{id:'c1',name:'학급'}]);
  await draw(h);const perDraw=count(h,'memberships');assert.ok(perDraw>=1);
  await draw(h);assert.equal(count(h,'memberships'),perDraw*2,'second draw must ask again as many times as the first');
  assert.match(cardOf(h,PROMISE_TITLE).textContent,/규칙 c1/);
  h.responses.set('memberships',[{id:'c7',name:'새 학급'}]);
  await draw(h);assert.equal(count(h,'memberships'),perDraw*3);
  assert.equal(h.calls.filter(c=>c.action==='ai-promise').at(-1).params.class_id,'c7');
  assert.equal(h.calls.filter(c=>c.action==='external-links-student').at(-1).params.class_id,'c7');
});

test('memberships failure: both cards show the server message as before, and the next draw asks again',async()=>{
  const h=setup({error:'학급 목록 오류',status:500});
  await draw(h);const perDraw=count(h,'memberships');assert.ok(perDraw>=1);
  assert.equal(cardOf(h,PROMISE_TITLE).textContent.includes('학급 목록 오류'),true);
  assert.equal(cardOf(h,LINKS_TITLE).textContent.includes('학급 목록 오류'),true);
  assert.equal(count(h,'ai-promise'),0);assert.equal(count(h,'external-links-student'),0);
  h.responses.set('memberships',[{id:'c1',name:'학급'}]);
  await draw(h);
  assert.equal(count(h,'memberships'),perDraw*2,'a failed request is not remembered');
  assert.equal(count(h,'ai-promise'),1);assert.equal(count(h,'external-links-student'),1);
  assert.match(cardOf(h,PROMISE_TITLE).textContent,/규칙 c1/);
  assert.equal(cardOf(h,PROMISE_TITLE).textContent.includes('학급 목록 오류'),false);
});

test('no classes: both cards keep their empty-state text and nothing follows',async()=>{
  const h=setup([]);
  await draw(h);
  assert.match(cardOf(h,PROMISE_TITLE).textContent,/활성 소속 학급이 없습니다\./);
  assert.match(cardOf(h,LINKS_TITLE).textContent,/현재 소속된 활성 학급이 없습니다\. 선생님께 학급 소속을 확인해 주세요\./);
  assert.equal(count(h,'ai-promise'),0);assert.equal(count(h,'external-links-student'),0);
  assert.deepEqual(h.failures,[]);
});

test('two classes: pickers keep their options and first requests',async()=>{
  const h=setup([{id:'c1',name:'첫 학급'},{id:'c2',name:'둘째 학급'}]);
  await draw(h);
  const promise=cardOf(h,PROMISE_TITLE),links=cardOf(h,LINKS_TITLE);
  assert.deepEqual(promise.querySelector('select').children.map(o=>o.value),['c1','c2']);
  assert.deepEqual(links.querySelector('select').children.map(o=>o.value),['','c1','c2']);
  assert.deepEqual(h.calls.filter(c=>c.action==='ai-promise').map(c=>c.params.class_id),['c1']);
  assert.equal(count(h,'external-links-student'),0);
  assert.match(links.textContent,/학급을 선택하면/);
  const picker=links.querySelector('select');picker.value='c2';await picker.onchange();await tick();
  assert.deepEqual(h.calls.filter(c=>c.action==='external-links-student').map(c=>c.params.class_id),['c2']);
  assert.match(cardOf(h,LINKS_TITLE).textContent,/링크 c2/);
  assert.deepEqual(h.failures,[]);
});
