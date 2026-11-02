'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');

class Element{
 constructor(tag='div'){this.tagName=tag.toUpperCase();this.children=[];this.listeners={};this.attributes={};this.className='';this.classList={add:(...v)=>v.forEach(x=>this.classes.add(x)),remove:(...v)=>v.forEach(x=>this.classes.delete(x)),toggle:(v,on)=>on?this.classes.add(v):this.classes.delete(v)};this.classes=new Set();this.dataset={};this.hidden=false;this.disabled=false;this.value='';this.textContent='';this.style={};}
 append(...items){for(const item of items){this.children.push(item);if(this.tagName==='SELECT'&&this.value===''&&item.value!==undefined)this.value=item.value;}}
 replaceChildren(...items){this.children=[];this.value='';this.append(...items);}
 addEventListener(type,fn){(this.listeners[type]||=[]).push(fn);}
 setAttribute(name,value){this.attributes[name]=String(value);}
 getAttribute(name){return this.attributes[name]??null;}
 async fire(type='click',event={}){if(type==='click'&&this.disabled)return;for(const fn of this.listeners[type]||[])await fn({target:this,preventDefault(){},pointerId:1,...event});}
}
function all(root){return [root,...root.children.flatMap(all)];}
function text(root){return [root.textContent,...root.children.map(text)].join(' ');}
function rosterSnapshot(){
 const players=Array.from({length:30},(_,i)=>({id:'s'+i,name:'학생 '+(i+1),online:i!==4,help:i===2}));
 const pairs=[{id:'complete',members:['s0','s1'],round:2,status:'complete',phase:'work'},
  {id:'wait-a',members:['s2'],round:0,status:'active',phase:'work'},
  ...Array.from({length:13},(_,i)=>({id:'active-'+i,members:['s'+(3+i*2),'s'+(4+i*2)],round:0,status:'active',phase:'work'})),
  {id:'wait-b',members:['s29'],round:0,status:'active',phase:'work'}];
 return {actor:{id:'teacher',name:'합성 교사',role:'teacher'},class:{id:'class-a',title:'합성 학급'},run:{id:'run-a',status:'running',frozen:false,practice:true,lesson:{subject:'english',title:'합성 수업',schema:2,features:[],landmarks:[],processLessons:[]},players,pairs,completedRounds:2,totalRounds:30,process:null,processLessons:[],processResponses:[]}};
}
function harness(snapshot){
 const elements=new Map(),timers=[],requests=[],streams=[];
 const get=s=>{if(!elements.has(s))elements.set(s,new Element(s.startsWith('#')?'div':'div'));return elements.get(s);};
 const document={querySelector:get,querySelectorAll:()=>[],createElement:tag=>new Element(tag),createTextNode:value=>Object.assign(new Element('#text'),{textContent:String(value)}),addEventListener(){},hidden:false};
 const api={tabId:'same-tab',student:'',messages:{},async request(route,options={}){requests.push({route,options});if(route==='connect')return {tabId:options.data.tabId,recovered:!!options.data.recover};if(route.startsWith('state?'))return snapshot;if(route==='control')return {ok:true};throw Error('Unexpected API route '+route);},events(classId,onState,onError,onClose){const item={classId,onState,onError,onClose,closed:false,close(){this.closed=true;}};streams.push(item);return item;}};
 const window={EduApi:api,EduLessons:{SUBJECTS:{english:'영어'}},EduWorldView:class{update(){}caveStationCount(){return 0;}resetCamera(){}setLow(){}dispose(){}},addEventListener(){}};
 const context={document,window,location:{search:'?class=class-a',reload(){}},URLSearchParams,crypto:require('node:crypto'),Date,JSON,Math,Map,Set,Promise,console,
  setTimeout(fn,delay){const item={fn,delay,cleared:false};timers.push(item);return item;},clearTimeout(item){if(item)item.cleared=true;},setInterval(){return 0;},clearInterval(){}};
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../src/room.js'),'utf8'),context,{filename:'src/room.js'});
 return {elements,get,api,requests,streams,timers,document,async settle(){await new Promise(resolve=>setImmediate(resolve));await new Promise(resolve=>setImmediate(resolve));}};
}

test('teacher operations show a 30-student roster and send guarded control actions',async()=>{
 const f=harness(rosterSnapshot());await f.settle();
 const panel=f.get('#task-panel'),nodes=all(panel),buttons=nodes.filter(el=>el.tagName==='BUTTON');
 assert.match(text(panel),/학생 상태 \(30명\)/);assert.match(text(panel),/온라인/);assert.match(text(panel),/연결 끊김/);
 assert.ok(buttons.some(el=>el.textContent==='모두 정지'));assert.ok(buttons.some(el=>el.textContent==='모두 모으기'));assert.ok(buttons.some(el=>el.textContent==='새 짝 배정'));assert.ok(buttons.some(el=>el.textContent==='도움 요청 확인'));
 await buttons.find(el=>el.textContent==='모두 정지').fire();await buttons.find(el=>el.textContent==='모두 모으기').fire();await buttons.find(el=>el.textContent==='도움 요청 확인').fire();
 const first=nodes.find(el=>el.tagName==='SELECT'&&el.getAttribute('aria-label')==='짝을 재배정할 첫 학생'),second=nodes.find(el=>el.tagName==='SELECT'&&el.getAttribute('aria-label')==='짝을 재배정할 두 번째 학생');
 assert.ok(first&&second);first.value='s0';await first.fire('change');second.value='s2';await second.fire('change');await buttons.find(el=>el.textContent==='새 짝 배정').fire();
 const actions=f.requests.filter(item=>item.route==='control').map(item=>item.options.data);
 assert.deepEqual(actions.map(item=>item.action),['freeze','gather','ack-help','assign-pair']);
 assert.equal(actions[2].studentId,'s2');assert.equal(actions[3].studentId,'s0');assert.equal(actions[3].partnerId,'s2');
});

test('student SSE loss recovers the same tab and refreshes the server snapshot',async()=>{
 const snapshot={actor:{id:'s1',name:'학생 1',role:'student'},class:{id:'class-a',title:'합성 학급'},run:{id:'run-a',status:'ended',frozen:false,practice:true,lesson:{subject:'english',title:'합성 수업',schema:2,features:[]},players:[],process:null}};
 const f=harness(snapshot);await f.settle();assert.equal(f.streams.length,1);f.streams[0].onClose();
 const timer=f.timers.find(item=>!item.cleared);assert.equal(timer.delay,500);await timer.fn();await f.settle();
 const recovery=f.requests.find(item=>item.route==='connect'&&item.options.data.recover===true);assert.ok(recovery);assert.equal(recovery.options.data.tabId,'same-tab');
 assert.equal(f.requests.filter(item=>item.route.startsWith('state?')).length,2);assert.equal(f.streams.length,2);
});
