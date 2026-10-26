'use strict';
// DOM event-handler unit tests. These do not replace real pointer/keyboard device tests.
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const Core=require('../src/core.js'),Lessons=require('../src/lessons.js'),Assets=require('../src/assets.js');
class Element{
 constructor(id=''){this.id=id;this.value='';this.hidden=false;this.checked=false;this.textContent='';this.children=[];this.listeners={};this.dataset={};this.classList={toggle(){},add(){},remove(){}};}
 set value(value){this._value=String(value);}
 get value(){return this._value;}
 addEventListener(type,fn){(this.listeners[type]||=[]).push(fn);}
 append(...items){this.children.push(...items);}
 replaceChildren(...items){this.children=[...items];}
 getContext(){return new Proxy({},{get:()=>()=>{}});}
 async dispatch(type){for(const fn of this.listeners[type]||[])await fn({target:this,preventDefault(){}});}
}
async function teacherFixture(){
 const elements=new Map(),get=id=>{if(!elements.has(id))elements.set(id,new Element(id));return elements.get(id);};
 const panels=['lesson-panel','class-panel','run-panel'].map(get),nav=panels.map(panel=>{const el=new Element();el.dataset.panel=panel.id;return el;});panels.forEach((p,i)=>p.hidden=i!==0);
 let logged=false,conflict=false;const calls=[],lesson=Lessons.defaultLesson(),record={id:'fixture-lesson',version:1,draft:lesson,revisions:[]};
 get('lesson-seed').value='731204';get('subject').value='english';get('setup-code').value='synthetic-setup';
 const request=async(route,options={})=>{calls.push({route,options});if(route==='bootstrap')return {needsSetup:true};if(route==='me'){if(!logged)throw Error('SESSION_EXPIRED');return {actor:{id:'t1',name:'합성 교사',role:'teacher'}};}if(route==='register'){logged=true;return {actor:{role:'teacher'}};}if(route==='classes')return [{id:'class1',title:'합성 학급',students:[]}];if(route==='lessons')return [record];if(route==='lessons/fixture-lesson/update'){if(conflict)throw Error('다른 창에서 먼저 저장했습니다.');return {...record,version:2,draft:options.data.lesson};}if(route==='lessons/fixture-lesson')return record;if(route==='state?classId=class1')return {class:{id:'class1'},run:null};throw Error('Unexpected fixture route '+route);};
 const context={window:{EduMapEditor:class{constructor(root,options){this.options=options;this.lesson=options.lesson;}setLesson(lesson){this.lesson=Lessons.clone(lesson);}changeSeed(seed){this.lesson.seed=seed;this.options.onChange(this.lesson);}},EduApi:{request,download(){}},EduAssets:Assets,EduLessons:Lessons,EduWorldCore:Core},document:{querySelector:s=>get(s.slice(1)),querySelectorAll:s=>s==='[data-panel]'?nav:s==='.studio-panel'?panels:[],createElement:()=>new Element(),hidden:false},location:{search:'',hash:'',pathname:'/teacher.html'},history:{replaceState(){}},URLSearchParams,setInterval:()=>0,setTimeout:()=>0,clearTimeout(){},console};
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../src/teacher.js'),'utf8'),context);
 for(let i=0;i<4;i++)await new Promise(resolve=>setImmediate(resolve));
 return {get,nav,panels,calls,record,setConflict(){conflict=true;}};
}
test('teacher registration submits once, enters studio and displays actual library titles',async()=>{
 const f=await teacherFixture();assert.equal(f.get('auth-submit').textContent,'새 교사 등록');f.get('username').value='synthetic.teacher';f.get('password').value='Synthetic-only-password-2026';f.get('teacher-display').value='합성 교사';
 await f.get('auth-form').dispatch('submit');assert.equal(f.calls.filter(c=>c.route==='register').length,1);assert.equal(f.get('auth-section').hidden,true);assert.equal(f.get('studio').hidden,false);assert.ok(f.get('library').children.some(c=>c.textContent==='영어 길 안내 연습'));
 const registration=f.calls.find(c=>c.route==='register');assert.equal(registration.options.headers['X-Setup-Token'],'synthetic-setup');assert.equal(registration.options.data.name,'합성 교사');assert.equal(f.get('password').value,'');
 await f.nav[1].dispatch('click');assert.equal(f.panels[0].hidden,true);assert.equal(f.panels[1].hidden,false);
});
test('teacher optimistic conflict preserves unsaved fields and uses local-compatible POST update',async()=>{
 const f=await teacherFixture();f.get('username').value='synthetic.teacher';f.get('password').value='Synthetic-only-password-2026';f.get('teacher-display').value='합성 교사';await f.get('auth-form').dispatch('submit');f.get('library').value='fixture-lesson';await f.get('load-lesson').dispatch('click');
 f.get('lesson-title').value='보존해야 하는 편집 내용';f.setConflict();await f.get('save-lesson').dispatch('click');assert.equal(f.get('lesson-title').value,'보존해야 하는 편집 내용');assert.match(f.get('notice').textContent,/다른 창/);const update=f.calls.find(c=>c.route.endsWith('/update'));assert.equal(update.options.method,'POST');assert.equal(update.options.data.expectedVersion,1);
});
test('student entry submits private codes and redirects with only a public actor selector',async()=>{
 const elements=new Map(),get=id=>{if(!elements.has(id))elements.set(id,new Element(id));return elements.get(id);};let submitted;const location={href:''};
 const context={window:{EduApi:{request:async(route,options)=>{if(route==='bootstrap')return {proxy:false};submitted={route,options};return {actor:{id:'public-student-id',classId:'class1'}};}}},document:{querySelector:s=>get(s.slice(1))},location,URLSearchParams};
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../src/student.js'),'utf8'),context);get('class-code').value='123456';get('student-code').value='private-code';await get('student-form').dispatch('submit');assert.equal(submitted.options.data.studentCode,'private-code');assert.match(location.href,/student=public-student-id/);assert.doesNotMatch(location.href,/private-code|token=/);
});
