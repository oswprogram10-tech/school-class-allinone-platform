'use strict';
// Controlled DOM/VM smoke only. No Firebase, network, emulator, browser, real
// accounts, storage, AI calls, physical devices, deployment or backend validation.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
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
const checkNames=[];
function harness(role='teacher',opts=false) {
  // opts: true (STUCLASS: also load adaptive/AI tutor modules) or {hints:true} (FORMHINT: field hints + vote module).
  const withTutorModules=opts===true||!!(opts&&opts.tutor), hints=!!(opts&&opts.hints);
  const ids=new Map(),calls=[],failures=[],alerts=[],renders=[],responses=new Map(),body=new Element('body');body.dataset.role=role;
  for(const id of ['notice','auth','workspace']) ids.set(id,new Element('div'));
  const document={body,createElement:tag=>new Element(tag),createElementNS:(ns,tag)=>new Element(tag),createTextNode:value=>{const text=new Element('#text');text.textContent=value;return text;},getElementById:id=>ids.get(id)||null,querySelector:selector=>body.querySelector(selector),addEventListener(){},removeEventListener(){}};
  const context=vm.createContext({document,URL,URLSearchParams,Blob,Date,Map,Set,Event,console,
    location:{origin:'https://school.test',protocol:'https:',hash:'',pathname:'/학생용_프로그램/essay.html'},
    localStorage:{getItem:()=>null,setItem(){}},crypto:{randomUUID:()=> 'test-request-uuid'},
    confirm:()=>true,prompt:()=> '검토 메모',appConfirm:async()=>true,appAlert(message){alerts.push(message);},appPrompt:async()=> '검토 메모',setTimeout,clearTimeout,setInterval:()=>0,clearInterval(){},
    fetch:async(url,options={})=> {
      if(url==='/api/status') {
        calls.push({action:'status'});
        return {ok:!responses.get('status-error'),status:responses.get('status-error')||200,json:async()=>clone(responses.get('status')||{student_direct_url:'https://school.test/학생용_프로그램/',storage_measurement:'not_available_in_cloud'})};
      }
      if(url==='/api/games/participation') {
        calls.push({action:'games-participation'});
        return {ok:true,status:200,json:async()=>clone(responses.get('games-participation')||{games:[]})};
      }
      if(url.startsWith('/api/vote/')) {
        const action=new URL(url,'https://school.test').pathname.split('/').at(-1);
        calls.push({action:'vote-'+action,data:options.body?JSON.parse(options.body):undefined});
        return {ok:true,status:200,json:async()=>clone(responses.get('vote-'+action)??null)};
      }
      assert.ok(url.startsWith('/api/essay/'),url);
      const parsed=new URL(url,'https://school.test'),action=parsed.pathname.split('/').at(-1),data=options.body?JSON.parse(options.body):undefined;
      calls.push({action,data,params:Object.fromEntries(parsed.searchParams)});
      if(!responses.has(action)) { failures.push('UNMOCKED ACTION '+action); return {ok:false,status:501,json:async()=>({error:'UNMOCKED ACTION '+action})}; }
      let result=responses.get(action);
      if(typeof result==='function') result=await result({action,data,params:Object.fromEntries(parsed.searchParams)});
      if(result?.error) return {ok:false,status:result.status||403,json:async()=>clone(result)};
      return {ok:true,status:200,json:async()=>clone(result)};
    }});
  context.window=context;context.window.addEventListener=()=>{};context.window.removeEventListener=()=>{};context.window.print=()=>{};
  function run(source) { return vm.runInContext(source,context); }
  // Load actual screen functions and actual el/button/api helpers. Exclude only
  // credential-form setup and automatic session bootstrap, absent in this VM.
  const essay=fs.readFileSync(path.join(root,'학생용_프로그램/essay.js'),'utf8');
  run(essay.slice(0,essay.indexOf("$('login-form').onsubmit=")));
  // Page order: essay-dashboard.js (dashboard()) runs right after essay.js (plan 5-3).
  run(fs.readFileSync(path.join(root,'학생용_프로그램/essay-dashboard.js'),'utf8'));
  // Then essay-weekly-calendar.js (weeklyCalendarView()), as in the bundle (plan 5-3).
  run(fs.readFileSync(path.join(root,'학생용_프로그램/essay-weekly-calendar.js'),'utf8'));
  // Then essay-problem.js (problemView()), as in the bundle (plan 5-3).
  run(fs.readFileSync(path.join(root,'학생용_프로그램/essay-problem.js'),'utf8'));
  // Then essay-student-answer.js (studentAnswer()), as in the bundle (plan 5-3).
  run(fs.readFileSync(path.join(root,'학생용_프로그램/essay-student-answer.js'),'utf8'));
  // Then essay-student-home.js (studentHome()), as in the bundle (plan 5-3).
  run(fs.readFileSync(path.join(root,'학생용_프로그램/essay-student-home.js'),'utf8'));
  // Then essay-student-courses.js (studentCoursesView()), as in the bundle (plan 5-3).
  run(fs.readFileSync(path.join(root,'학생용_프로그램/essay-student-courses.js'),'utf8'));
  for(const name of ['essay-extra.js','essay-foundation.js','essay-curriculum.js','essay-stage2.js','essay-stage3.js','essay-stage4.js']) {
    let source=fs.readFileSync(path.join(root,'학생용_프로그램',name),'utf8');
    // The prepare script already applies these two substitutions in its bundle.
    if(name==='essay-stage4.js') source=source.replaceAll('window.classId','classId').replaceAll('window.assignments','assignments');
    run(source);
  }
  run('var onboardingView=async function(){return "backup-wrapper-preserved"}; var originalOnboarding=onboardingView;');
  run(fs.readFileSync(path.join(root,'cloud/site/cloud-learning-ui.js'),'utf8'));
  run(fs.readFileSync(path.join(root,'cloud/site/cloud-class-points-ui.js'),'utf8'));
  run(fs.readFileSync(path.join(root,'cloud/site/cloud-external-links-ui.js'),'utf8'));
  run(fs.readFileSync(path.join(root,'cloud/site/cloud-seating-ui.js'),'utf8'));
  run(fs.readFileSync(path.join(root,'cloud/site/cloud-wellbeing-ui.js'),'utf8'));
  if(withTutorModules) {
    run(fs.readFileSync(path.join(root,'cloud/site/cloud-adaptive-diagnostics-ui.js'),'utf8'));
    run(fs.readFileSync(path.join(root,'cloud/site/cloud-ai-tutoring-ui.js'),'utf8'));
  }
  run(fs.readFileSync(path.join(root,'cloud/site/cloud-class-showcase-ui.js'),'utf8'));
  run(fs.readFileSync(path.join(root,'cloud/site/cloud-class-focus-ui.js'),'utf8'));
  run(fs.readFileSync(path.join(root,'cloud/site/cloud-ui-scope.js'),'utf8'));
  if(hints) {
    // The shared field-hint helper replaces the alert dialog; keep this harness's alert spy and confirm stubs.
    const saved={appConfirm:context.appConfirm,appAlert:context.appAlert,appPrompt:context.appPrompt};
    run(fs.readFileSync(path.join(root,'학생용_프로그램/app-dialog.js'),'utf8'));
    Object.assign(context,saved);
    run(fs.readFileSync(path.join(root,'cloud/site/cloud-vote-ui.js'),'utf8'));
  }
  run('var mount=document.createElement("main");');
  body.append(run('mount'));
  context.captureFailure=error=>failures.push(error.message); context.captureRender=view=>renders.push(view);
  run('showError=captureFailure; render=async function(view){captureRender(view)}; refresh=async function(){};');
  const mount=run('mount');
  const nodes=selector=>mount.querySelectorAll(selector);
  const field=name=>{const result=nodes('[name="'+name+'"]').at(-1);assert.ok(result,'Missing field '+name);return result;};
  const button=label=>{const result=nodes('button').find(e=>e.textContent===label);assert.ok(result,'Missing button '+label);return result;};
  const click=async(label)=>{await button(label).click();await tick();};
  function set(name,value){responses.set(name,value);}
  set('students',[{id:'s1',number:1,name:'학생 <img src=x onerror=bad()>'}]);
  set('general-tasks',[]);
  set('my-class-invites',[]);
  set('class-grants',[{name:'공동 교사',login:'teacher@example.test',actions:['read'],subjects:[],expires:iso,revision:2}]);
  set('processing-permissions',{policy_hash:'real-shape-hash',records:[]});
  set('lesson-preflight',{active_student_accounts:1,free_bytes:null,latest_backup_at:iso,lessons:[{id:'lesson1',created_at:iso,expires:1792200000,closed_at:null,backup_state:'pending'}]});
  set('class-signin-link',{active:true,token:'synthetic-class-link-token',created_at:iso});
  run('classes=[{id:"c1",name:"학급",owner:true,permissions:[]}];classId="c1";assignments=[{id:"a1",class_id:"c1",title:"관찰"}];');
  set('external-links',{class_id:'c1',school_id:'school-a',can_manage:true,links:[],hosts:[],default_expiry_days:1,max_expiry_days:365,notice:''});
  set('external-links-student',{class_id:'c1',links:[],notice:''});
  return {context,run,mount,calls,failures,alerts,renders,responses,set,field,button,click,nodes};
}
async function tick(){ await new Promise(resolve=>setImmediate(resolve)); }
function fakeExternalWindow(){
  const state={navigated:'',closed:false,html:'',link:null};
  const body={append(){}};
  const doc={body,documentElement:body,open(){},close(){},write(html){state.html=html;},
    getElementById(){return {textContent:''};},
    createElement(tag){const link={tagName:tag,href:'',target:'',rel:'',referrerPolicy:'',click(){state.navigated=this.href;}};state.link=link;return link;}};
  const win={opener:{},document:doc,location:{replace(url){state.navigated=url;}},close(){state.closed=true;}};
  return {win,state};
}
async function test(name,fn){await fn();checkNames.push(name);}

(async()=> {
  await test('lesson section: cloud disk, ISO/epoch dates, persistent login QR, separate lesson record, redraws only itself',async()=> {
    const h=harness();h.set('lesson-close',{closed:true,backup:'not_created'});
    h.set('lesson-open',({data})=>{assert.deepEqual(data,{class_id:'c1',minutes:30,issue_cards:false});return {id:'newlesson',expires:1792200000,expires_at:iso};});
    await h.run('lessonRunSection(mount)');
    assert.doesNotMatch(h.mount.textContent,/디스크 공간|남은 저장 공간/);
    assert.doesNotMatch(h.mount.textContent,/0\.0GB|Invalid Date|NaN/);
    assert.match(h.mount.textContent,/2026/);
    // MENU-M9: the section is drawn straight into the given box (no card of its own) and the old screen name is gone.
    assert.equal(h.run('typeof foundationView'),'undefined');
    assert.doesNotMatch(h.mount.textContent,/공동 교사·처리 기록/);
    assert.equal(h.calls.some(c=>/^(class-grant|processing-)/.test(String(c.action))),false);
    // Sign-in tools moved to 우리 반 → 학생 명단·로그인; this screen only points there.
    assert.equal(h.nodes('a').some(a=>a.textContent==='학생 로그인 화면 열기'),false);
    assert.match(h.mount.textContent,/우리 반 → 학생 명단·로그인에 모았습니다/);
    assert.ok(h.nodes('button').some(b=>b.textContent==='학생 명단·로그인 열기'));
    const preflights=()=>h.calls.filter(c=>c.action==='lesson-preflight').length;
    let reads=preflights();assert.equal(reads,1);
    await h.click('수업 운영 기록 시작');
    assert.match(h.run("$('notice').textContent"),/학생 로그인 QR은 계속 사용할 수 있습니다/);
    assert.equal(preflights(),reads+1,'only this section is read again');assert.deepEqual(h.renders,[]);reads=preflights();
    await h.click('수업 종료');
    assert.equal(preflights(),reads+1);assert.equal(h.renders.includes('foundation'),false);
    assert.match(h.run("$('notice').textContent"),/수업 종료 · 백업 생성되지 않음/); assert.doesNotMatch(h.run("$('notice').textContent"),/저장 완료/);
    assert.deepEqual(h.failures,[]);assert.equal(h.run('onboardingView===originalOnboarding'),true);
    assert.equal(h.run('CloudLearningUI.when("bad")'),'—');
    assert.equal(h.run('CloudLearningUI.when(1792200000)'),h.run('CloudLearningUI.when(new Date(1792200000000).toISOString())'));
  });
  await test('lesson section: shared teacher, no class, failed/foreign status, empty students',async()=> {
    const shared=harness();shared.run('classes=[{id:"c1",owner:false,permissions:["read"],subjects:["과학"]}]');
    await shared.run('lessonRunSection(mount)');assert.equal(shared.calls.length,0);assert.equal(shared.mount.textContent,'수업 열기와 마무리는 대표 교사가 합니다.');
    shared.run('classId=""');await shared.run('lessonRunSection(mount)');assert.equal(shared.calls.length,0);assert.equal(shared.mount.textContent,'위쪽에서 학급을 고르면 수업을 열 수 있어요.');
    for(const status of [{student_direct_url:'javascript:alert(1)'},{student_direct_url:'https://foreign.test/학생용_프로그램/'},{}]) {
      const h=harness();h.set('status',status);await h.run('lessonRunSection(mount)');assert.equal(h.button('수업 운영 기록 시작').disabled,true);
    }
    const h=harness();h.set('status-error',403);h.set('students',[]);await h.run('lessonRunSection(mount)');assert.equal(h.button('수업 운영 기록 시작').disabled,true);
  });
  await test('processing records: drawn into the given box, saved as before, then 학급 관리 asks to show the card; no students blocks saving',async()=> {
    const h=harness();h.set('processing-save',({data})=>{assert.deepEqual(data,{class_id:'c1',student_id:'s1',purpose:'external_ai',state:'unknown',evidence:'',policy_hash:'real-shape-hash',revision:0});return {ok:true};});
    await h.run('processingPermissionsSection(mount)');
    assert.match(h.mount.textContent,/학교의 실제 처리 근거를 기록하세요/);
    assert.equal(h.button('학생 처리 기록 저장').disabled,false);
    await h.click('학생 처리 기록 저장');
    assert.ok(h.calls.some(c=>c.action==='processing-save'));
    assert.equal(h.renders.at(-1),'classes');assert.equal(h.run('classManageRequest'),'processing');
    assert.match(h.run("$('notice').textContent"),/학생 처리 기록을 저장했습니다/);
    assert.deepEqual(h.failures,[]);
    const none=harness();none.set('students',[]);await none.run('processingPermissionsSection(mount)');
    assert.equal(none.button('학생 처리 기록 저장').disabled,true);
  });
  await test('operations: independent API failure, libraries, privacy review, audit and archive',async()=> {
    const h=harness();h.set('ai-settings',{error:'학교 정책 확인 필요',status:403});
    h.set('ai-providers',[]);
    h.set('policy',{approved:true,purpose:'<img src=x onerror=bad()>'});
    h.set('library',({params})=>[{id:params.kind,title:'저장한 '+params.kind,kind:params.kind}]);
    h.set('privacy-requests',[{id:'r1',kind:'deletion',status:'pending',body:'삭제 문의',created_at:iso,response:''}]);
    h.set('audit',[{created_at:iso,action:'privacy_request',target_type:'request',target_id:'r1'}]);h.set('archived-classes',[{id:'old',name:'지난 학급'}]);
    await h.run('operationsView(mount)');
    assert.match(h.mount.textContent,/학교 정책 확인 필요/);assert.match(h.mount.textContent,/저장한 phrase/);assert.match(h.mount.textContent,/privacy_request/);
    assert.doesNotMatch(h.mount.textContent,/온라인 요청함은 준비 중|SQLite|영구 보존됩니다/);
    assert.equal(h.field('requestStatus').children.some(o=>o.value==='completed'),false);
    h.set('privacy-review',({data})=>{assert.equal(data.status,'approved');assert.equal(data.id,'r1');return {status:'approved'};});h.field('requestStatus').value='approved';await h.click('요청 처리 기록');
    h.set('library-archive',{status:'archived'});await h.click('자료 보관');
    assert.equal(h.nodes('button').some(node=>/학급 보관|보관 학급 복원/.test(node.textContent)),false,'archive and restore moved to the 학급 관리 card');assert.match(h.mount.textContent,/학급 보관·복원은 우리 반 → 학생 명단·로그인 → 학급 관리에서 합니다\./);assert.ok(h.nodes('button').some(node=>node.textContent==='학급 관리 열기'));
    assert.equal(h.nodes('img').length,0);assert.deepEqual(h.failures,[]);
  });
  await test('operations: cloud panels go into the settings groups',async()=> {
    const h=harness();
    h.set('ai-settings',{provider_id:'openai',model:'gpt-4o-mini',enabled:true,configured:true,revision:7,policy_approved:true});
    h.set('ai-providers',[{provider_id:'openai',name:'OpenAI',default_model:'gpt-4o-mini',model:'gpt-4o-mini',has_key:true}]);
    h.set('policy',{approved:true});h.set('library',[]);h.set('privacy-requests',[]);h.set('audit',[]);h.set('archived-classes',[]);
    h.run('var dataGroup=document.createElement("section"),aiGroup=document.createElement("section"),recordsGroup=document.createElement("section");mount.append(dataGroup,aiGroup,recordsGroup);');
    await h.run('operationsView(mount,{data:dataGroup,ai:aiGroup,records:recordsGroup})');
    const [dataGroup,aiGroup,recordsGroup]=h.mount.children;
    const panel=(host,title)=>host.children.find(node=>node.tagName==='section'&&node.querySelector('h2')?.textContent===title);
    assert.equal(h.mount.children.length,3,'no panel is attached directly to the mount');
    assert.ok(panel(aiGroup,'AI 연결 상태'),'AI status lives in the AI group');
    assert.ok(panel(recordsGroup,'학급 보관·복원'),'archive lives in the records group');
    assert.ok(panel(dataGroup,'저장한 문구·평가 기준 템플릿'),'templates live in the data group');
    assert.equal(panel(dataGroup,'AI 연결 상태'),undefined);
    assert.equal(panel(aiGroup,'학급 보관·복원'),undefined);
    assert.equal(h.nodes('button').some(node=>node.textContent==='내 학교 확인·개인정보·AI·기기 설정'),false,'the duplicate setup button is skipped with groups');
    assert.match(aiGroup.textContent,/사용할 모델 · gpt-4o-mini/);
    const modelName=aiGroup.querySelectorAll('span').find(node=>String(node.className).split(' ').includes('settings-model-name'));
    assert.ok(modelName,'the model name uses its own span');assert.equal(modelName.textContent,'gpt-4o-mini');
    const audit=recordsGroup.children.find(node=>node.tagName==='section'&&node.querySelector('h2')?.textContent==='관리·평가 변경 이력 (최근 200건)');
    assert.ok(audit,'the audit panel exists');assert.equal(audit.querySelector('details').open,false,'the audit panel starts folded');
    assert.deepEqual(h.failures,[]);
  });
  await test('AI settings: OpenAI, Claude and Gemini can be selected and saved without exposing existing keys',async()=> {
    const h=harness();
    const providers=[
      {provider_id:'openai',name:'OpenAI',default_model:'gpt-4o-mini',model:'gpt-4o-mini',has_key:true},
      {provider_id:'anthropic',name:'Claude',default_model:'claude-sonnet-4-6',model:'claude-sonnet-4-6',has_key:false},
      {provider_id:'gemini',name:'Gemini',default_model:'gemini-3.5-flash-lite',model:'gemini-3.5-flash-lite',has_key:true},
    ];
    h.set('ai-settings',{provider_id:'openai',model:'gpt-4o-mini',enabled:true,configured:true,revision:7,providers,policy_approved:false});
    h.set('ai-providers',providers.map(p=>({...p,status:p.has_key?'configured':'key_required'})));
    h.set('policy',{approved:false});h.set('library',[]);h.set('privacy-requests',[]);h.set('audit',[]);h.set('archived-classes',[]);
    await h.run('operationsView(mount)');
    const select=h.field('aiProvider');
    assert.deepEqual(select.children.map(o=>o.value),['openai','anthropic','gemini']);
    assert.match(h.mount.textContent,/OpenAI/);assert.match(h.mount.textContent,/Claude/);assert.match(h.mount.textContent,/Gemini/);
    const saved=[];
    h.set('ai-account-save',({data})=>{saved.push(data);return {status:'saved'};});
    for(const [provider_id,model] of [['openai','gpt-4o-mini'],['anthropic','claude-sonnet-4-6'],['gemini','gemini-3.5-flash-lite']]) {
      h.field('aiProvider').value=provider_id;h.field('aiModel').value=model;h.field('aiKey').value='synthetic-teacher-key';
      await h.click('AI 제공자 설정 저장');
    }
    assert.deepEqual(saved.map(x=>[x.provider_id,x.model]),[['openai','gpt-4o-mini'],['anthropic','claude-sonnet-4-6'],['gemini','gemini-3.5-flash-lite']]);
    assert.ok(saved.every(x=>x.key==='synthetic-teacher-key'&&x.revision===7));
    assert.deepEqual(h.failures,[]);
  });
  await test('student privacy: request payload and empty membership disables submission',async()=> {
    const h=harness('student');h.set('policy',{approved:false,contact:'담당 선생님'});h.set('memberships',[{id:'c1',name:'학급'}]);h.set('privacy-requests',[]);
    h.set('privacy-request',({data})=>{assert.deepEqual(data,{class_id:'c1',kind:'access',body:'열람 요청'});return {id:'r1',status:'pending'};});
    await h.run('studentPrivacyView(mount)');h.field('body').value='열람 요청';await h.click('담당 선생님에게 요청 접수');assert.match(h.run("$('notice').textContent"),/요청을 접수/);
    h.set('memberships',[]);await h.run('studentPrivacyView(mount)');assert.equal(h.button('담당 선생님에게 요청 접수').disabled,true);assert.deepEqual(h.failures,[]);
  });
  await test('templates: text-safe list, clone, AI rules and stale import preview',async()=> {
    const h=harness('teacher',true);h.set('lesson-templates',[{id:'builtin',title:'관찰 계획',subject:'과학',grade_band:'3~4',overview:'수업'}]);
    h.set('lesson-template-detail',{title:'관찰 계획',sessions:[{title:'1차시',goal:'관찰',student_activities:['<img src=x> 원문','생각 쓰기'],scaffold_hints:['단어']}],ai_promise:{title:'약속',rules:['직접 쓰기']}});
    h.set('lesson-template-clone',{id:'copy',status:'cloned'});h.set('ai-promise',{class_id:'c1',rules:['직접 쓰기'],acknowledged:false});h.set('ai-promise-save',{status:'saved'});h.set('problems',[]);
    h.set('problem-shares',[{id:'share1',title:'공유 문제',subject:'과학',grade_band:'3~4학년군',unit:'상태 변화',published_at:iso,is_owner:true}]);
    await h.run('lessonTemplatesView(mount)');await h.click('상세 보기 (차시별 계획·AI 약속)');assert.equal(h.nodes('li').length,2);assert.doesNotMatch(h.mount.textContent,/\[object Object\]/);assert.equal(h.nodes('img').length,0);
    assert.doesNotMatch(h.mount.textContent,/문제 공유 패키지|교사 문제 자료실|패키지 JSON/);
    assert.equal(h.run("typeof problemShareSections"),'function');
    await h.click('템플릿 복제하여 사용');
    // MENU-M5: the card is titled '템플릿에서 시작' and a clone leads to the '내 수업' tab.
    assert.match(h.mount.textContent,/템플릿에서 시작/);assert.equal(h.renders.at(-1),'courses');
    // MENU-M3: the class promise is no longer edited here; a pointer button leads to the tutor screen.
    assert.equal(h.nodes('[name="cloudPromiseRules"]').length,0);
    assert.equal(h.nodes('button').some(n=>n.textContent==='학급 약속 저장'),false);
    assert.match(h.mount.textContent,/학급 AI 사용 약속은 'AI 약속·학생 AI 튜터'에서 정합니다\./);
    assert.doesNotMatch(h.mount.textContent,/수업 템플릿·학급 AI 약속/);
    h.button('AI 약속·학생 AI 튜터 열기');
    assert.equal(h.calls.some(c=>c.action==='ai-promise-save'),false);
    h.mount.replaceChildren();await h.run('problemShareSections(mount)');
    assert.equal(h.nodes('summary').some(n=>n.textContent==='공유·내보내기'),true);
    assert.equal(h.nodes('summary').some(n=>n.textContent==='직접 붙여넣기'),true);
    assert.equal(h.nodes('section').some(n=>n.textContent.startsWith('교사 자료실 공유')),true);
    assert.equal(h.field('pkgFile').accept,'.json,application/json');
    const pkg={format:'think-grow-package/v1',problem:{title:'제목',body:'물 변화 설명',model_answer:'증발하여 수증기가 됩니다.',question_type:'essay'},rubrics:[{label:'관찰 근거',max_score:3,description:'현상과 까닭'}]};
    h.set('package-preview',{title:'제목',subject:'과학',rubrics_count:1,has_learning_spec:false,preview_hash:'hash',package:pkg});
    h.field('pkgJson').value=JSON.stringify(pkg);await h.click('패키지 무결성 검증 및 미리보기');h.field('impReview').checked=true;
    const stale=h.button('검토 확인 및 내 문제은행으로 가져오기');h.field('pkgJson').value='{}';h.field('pkgJson').oninput();await stale.click();
    assert.match(h.failures.pop(),/미리보기/);assert.equal(h.calls.some(c=>c.action==='package-import'),false);
    h.field('pkgJson').value=JSON.stringify(pkg);await h.click('패키지 무결성 검증 및 미리보기');h.field('impReview').checked=true;
    h.set('package-import',({data})=>{assert.equal(data.preview_hash,'hash');assert.equal(data.reviewed,true);return {id:'imported'};});await h.click('검토 확인 및 내 문제은행으로 가져오기');
    // File import: reads the file into pkgJson and previews the same way; oversize files are refused.
    h.field('pkgJson').value='';h.field('pkgFile').files=[{size:10,text:async()=>JSON.stringify(pkg)}];
    await h.field('pkgFile').onchange();assert.equal(h.field('pkgJson').value,JSON.stringify(pkg));
    assert.equal(h.nodes('button').some(b=>b.textContent==='검토 확인 및 내 문제은행으로 가져오기'),true);
    h.field('pkgFile').files=[{size:1024*1024+1,text:async()=>'{}'}];await h.field('pkgFile').onchange();
    assert.match(h.failures.pop(),/1MB/);
    h.set('game-reflection-assign',({data})=>{assert.equal(data.class_id,'c1');assert.equal(data.game_id,'fraction_blitz');return {status:'assigned'};});
    // Reflection and remedial assignment cards render under 과제·평가 → 과제 내기·채점.
    assert.equal(h.nodes('button').some(b=>b.textContent==='학급에 "생각 한 스푼" 과제 배포'),false);
    h.mount.replaceChildren();await h.run('assignmentView(mount)');
    await h.click('학급에 "생각 한 스푼" 과제 배포');assert.match(h.run("$('notice').textContent"),/성찰 과제를 배포/);
    h.mount.replaceChildren();h.run('classId=""');h.set('problems',[{id:'p1',title:'내 문제',subject:'과학'}]);await h.run('problemShareSections(mount)');
    h.set('problem-share-publish',({data})=>{assert.deepEqual(data,{problem_id:'p1',rights_confirmed:true,privacy_reviewed:true,description:'',tags:[]});return {id:'share2',status:'published'};});
    h.field('shareProblemSelect').value='p1';
    h.field('shareRightsAck').checked=true;h.field('sharePrivacyAck').checked=true;await h.click('선택한 문제를 교사 자료실에 게시');
    h.field('shareMinutes').value='25';
    h.field('shareStandards').value='sid-1, sid-2';
    h.field('shareDevicesNone').checked=true;
    h.field('shareMaterials').value='모눈종이';
    h.set('problem-share-publish',({data})=>{
      assert.deepEqual(data.estimated_minutes,25);
      assert.deepEqual(data.standard_ids,['sid-1','sid-2']);
      assert.deepEqual(data.required_devices,[]);
      assert.deepEqual(data.required_materials,['모눈종이']);
      return {id:'share2',status:'published'};
    });
    await h.click('선택한 문제를 교사 자료실에 게시');
    h.set('problem-share-detail',({params})=>{assert.equal(params.id,'share1');return {id:'share1',package:pkg};});
    h.set('package-preview',{title:'공유 문제',subject:'과학',question_type_label:'서술형',rubrics_count:1,has_learning_spec:false,preview_hash:'shared-hash',package:pkg});
    await h.click('내용 검토 후 가져오기');assert.match(h.mount.textContent,/물 변화 설명/);assert.match(h.mount.textContent,/증발하여 수증기가 됩니다/);assert.match(h.mount.textContent,/관찰 근거/);h.field('sharedProblemReview').checked=true;
    h.field('problemShareSearch').value='없는 단원';h.field('problemShareSearch').oninput();
    assert.equal(h.nodes('section').find(s=>s.textContent.startsWith('공유 문제'))?.hidden,true);
    h.field('problemShareSearch').value='공유 문제';h.field('problemShareSearch').oninput();
    assert.equal(h.nodes('section').find(s=>s.textContent.startsWith('공유 문제'))?.hidden,false);
    h.set('package-import',({data})=>{assert.equal(data.preview_hash,'shared-hash');assert.equal(data.reviewed,true);return {id:'imported-shared'};});
    await h.click('검토한 문제를 내 문제은행에 복사');
    h.set('problem-share-withdraw',({data})=>{assert.deepEqual(data,{id:'share1'});return {id:'share1',status:'withdrawn'};});
    await h.click('내 공유 자료 게시 철회');
    h.mount.replaceChildren();h.run('classId="c1"');h.set('problems',[{id:'rem_prob',title:'보충 문제',subject:'과학'}]);
    await h.run('assignmentView(mount)');
    h.nodes('[name="rem_stu_s1"]')[0].checked=true;
    h.set('remedial-assign',({data})=>{assert.equal(data.class_id,'c1');assert.equal(data.problem_id,'rem_prob');assert.deepEqual(data.student_ids,['s1']);return {status:'assigned',student_count:1};});
    await h.click('선택한 학생에게 보충 과제 배정');assert.match(h.run("$('notice').textContent"),/1명의 학생에게/);
    assert.deepEqual(h.failures,[]);
  });
  await test('lesson flow A04: load saved steps, add source, save and re-run in another class',async()=> {
    const h=harness();
    h.set('lesson-templates',[
      {id:'builtin',title:'기본 계획',subject:'과학',grade_band:'3~4',overview:'기본',is_builtin:true,has_flow:false},
      {id:'mine',title:'내 수업',subject:'과학',grade_band:'3~4',overview:'내 흐름',is_builtin:false,has_flow:true},
      {id:'noflow',title:'흐름 없는 수업',subject:'과학',grade_band:'3~4',overview:'',is_builtin:false,has_flow:false},
    ]);
    const savedFlow={version:1,steps:[
      {kind:'inquiry',activity_id:'act1',label:'탐구'},
      {kind:'game',game_id:'fraction_blitz',reflection_problem_id:'p1',label:'마무리'},
    ]};
    h.set('lesson-template-detail',({params})=>params.id==='mine'
      ? {title:'내 수업',sessions:[],ai_promise:{},flow:clone(savedFlow)}
      : {title:'기본 계획',sessions:[],ai_promise:{},flow:{version:1,steps:[]}});
    h.set('problems',[{id:'p1',title:'도입 문제',subject:'과학'}]);
    h.set('lesson-template-materials',({params})=>{
      assert.equal(params.id,'mine');
      return {template_id:'mine',role:'editor',owner_id:'t1',
        problems:[{id:'p1',title:'도입 문제',subject:'과학',owner_material:true}],
        activities:[{id:'act1',title:'물의 이동 탐구',class_id:'c1',owner_material:false}],
        notice:'공동 편집자는 자신의 자료와 이 수업자료 소유자가 만든 자료만 사용할 수 있습니다.'};
    });
    h.set('problem-shares',[]);h.set('ai-promise',{class_id:'c1',rules:[],acknowledged:false});
    h.set('lesson-flow-save',({data})=>{
      assert.equal(data.id,'mine');
      assert.deepEqual(data.flow.steps.map(step=>step.kind),['inquiry','game','assignment']);
      assert.equal(data.flow.steps[2].problem_id,'p1');
      return {status:'saved',id:'mine',flow:clone(data.flow)};
    });
    const runs=[];
    h.set('lesson-flow-run',({data})=>{
      runs.push(data);
      if(runs.length===1) return {status:'completed',run_id:'run1',replayed:false,steps:[
        {kind:'inquiry',activity_id:'act2',source_activity_id:'act1',entry_code:'ABC123',status:'created',position:0,label:'탐구'},
        {kind:'game',game_id:'fraction_blitz',assignment_id:'a9',problem_id:'p1',status:'created',position:1,label:'마무리'},
        {kind:'assignment',assignment_id:'a10',problem_id:'p1',status:'created',position:2},
      ]};
      return {status:'partial',run_id:'run2',replayed:false,steps:[
        {kind:'inquiry',status:'failed',position:0,label:'탐구',error:'<img src=x onerror=bad()> 활동을 찾을 수 없습니다.'},
      ]};
    });
    // MENU-M5: the flow editor opens from the '내 수업' tab, only for plans that already hold a flow.
    await h.run('coursesView(mount)');
    assert.equal(h.nodes('button').filter(b=>b.textContent==='수업 흐름 저장·재실행 (이전 방식)').length,1);
    assert.equal(h.nodes('button').filter(b=>b.textContent==='학급에 공개').length,2);
    assert.equal(h.nodes('button').some(b=>b.textContent==='수업 흐름 저장·재실행'),false);
    await h.click('수업 흐름 저장·재실행 (이전 방식)');
    assert.match(h.mount.textContent,/물의 이동 탐구/);
    assert.match(h.mount.textContent,/fraction_blitz/);
    h.field('flowLabel').value='도입';
    await h.click('이 단계 추가');
    await h.click('이 수업 흐름 재실행');
    assert.match(h.failures.pop(),/먼저 저장한 뒤/);assert.equal(runs.length,0);
    await h.click('수업 흐름 저장');
    assert.match(h.run("$('notice').textContent"),/다른 학급에서 다시 실행/);
    h.run('crypto.randomUUID=()=>"a04-run-1"');
    h.field('flowStartsAt').value='2099-05-04T10:30';h.field('flowDueAt').value='2099-05-05T10:30';
    await h.click('이 수업 흐름 재실행');
    assert.match(runs[0].starts_at,/^2099-05-0[34]T.*Z$/);assert.match(runs[0].due_at,/^2099-05-0[56]T.*Z$/);
    assert.equal(runs[0].id,'mine');assert.equal(runs[0].class_id,'c1');
    assert.equal(runs[0].run_key,'a04-run-1');assert.equal(runs[0].draft,true);
    assert.match(h.mount.textContent,/모든 단계 완료/);assert.match(h.mount.textContent,/입장 코드 ABC123/);
    h.run('crypto.randomUUID=()=>"a04-run-2"');
    h.field('flowStartsAt').value='';h.field('flowDueAt').value='';
    await h.click('이 수업 흐름 재실행');
    assert.equal(runs[1].starts_at,null);assert.equal(runs[1].due_at,null);
    assert.equal(runs[1].run_key,'a04-run-2');assert.match(h.mount.textContent,/일부 단계 실패/);
    assert.match(h.mount.textContent,/활동을 찾을 수 없습니다/);assert.equal(h.nodes('img').length,0);
    h.set('lesson-flow-resume',({data})=>{
      assert.equal(data.run_id,'run2');
      return {status:'completed',run_id:'run2',replayed:false,steps:[
        {kind:'inquiry',activity_id:'act3',status:'created',position:0,label:'탐구'},
      ]};
    });
    await h.click('실패한 단계만 다시 실행');
    assert.match(h.mount.textContent,/모든 단계 완료/);
    assert.match(h.mount.textContent,/act3/);
    assert.doesNotMatch(h.mount.textContent,/\[object Object\]/);
    assert.deepEqual(h.failures,[]);
  });
  await test('support/voice: load before save, lexical class, preserve unseen fields, audio upload, student scoped GET',async()=> {
    const h=harness();h.set('support-profile',{preferred_response_mode:'mixed',tts_enabled:true,dictionary_enabled:false,extended_due_at:iso,approved_hint_id:'hint'});
    await h.run('renderStage3TeacherTools(mount,"a1","s1")');assert.equal(h.field('sp_mode').value,'mixed');
    h.set('support-profile-save',({data})=>{assert.equal(data.class_id,'c1');assert.equal(data.extended_due_at,iso);assert.equal(data.approved_hint_id,'hint');return {status:'saved'};});await h.click('지원 프로필 저장');
    h.set('exception',({data})=>{assert.equal(data.assignment_id,'a1');assert.equal(data.student_id,'s1');assert.match(data.due_at,/^2099-05-04/);return {status:'saved'};});
    h.field('ext_exception_due').value='2099-05-04T10:30';await h.click('이 과제의 마감 연장 저장');
    h.set('voice-feedback',{has_feedback:true,media_id:'prev_audio',text_alternative:'이전 피드백'});await h.click('현재 피드백 불러오기');assert.equal(h.field('vf_text').value,'이전 피드백');assert.equal(h.nodes('audio')[0].src,'/api/essay/media-download?id=prev_audio');
    h.context.FileReader=class { readAsDataURL(){this.result='data:audio/webm;base64,YXVkaW8=';this.onload();} };
    const audioInput=h.nodes('input').find(i=>i.type==='file'&&i.accept?.includes('audio/webm'));
    audioInput.files=[{name:'my_feedback.webm',size:1024,type:'audio/webm'}];audioInput.onchange();
    h.set('voice-feedback-save',({data})=>{assert.equal(data.assignment_id,'a1');assert.equal(data.student_id,'s1');assert.equal(data.audio_base64,'YXVkaW8=');assert.equal(data.audio_name,'my_feedback.webm');return {status:'saved'};});
    await h.click('피드백 저장 (텍스트 대안 포함)');assert.deepEqual(h.failures,[]);
    const student=harness('student');student.set('detail',{assignment:{class_id:'c1',due_at:'2099-01-01T00:00:00Z',extended_due_at:'2050-01-01T00:00:00Z',exception:{due_at:'2099-01-01T00:00:00Z',allow_resubmission:true},allow_resubmission:true},problem:{body:'관찰 내용'}});student.set('support-profile',({params})=>{assert.equal(params.class_id,'c1');return {tts_enabled:true};});
    await assert.rejects(student.run('api("support-profile")'),/과제를 다시/);const studentDetail=await student.run('api("detail?assignment_id=a1")');assert.equal(studentDetail.assignment.due_at,'2099-01-01T00:00:00Z');assert.equal(studentDetail.assignment.allow_resubmission,true);await student.run('api("support-profile")');
    student.run('renderVoiceFeedbackDisplay(mount,{has_feedback:true,media_id:"m1",text_alternative:"공개 피드백"})');assert.equal(student.nodes('audio')[0].src,'/api/essay/media-download?id=m1');
  });
  await test('peer review: actual button helper submits without event; moderation redraw clears',async()=> {
    const student=harness('student');student.set('peer-review-task',{has_task:true,pair_id:'opaque-pair',reviewer_alias:'나무',target_has_submitted:true,target_answer_body:'<svg onload=bad()> 답안',existing_review:null});student.set('peer-reviews-received',[]);
    student.set('peer-review-submit',({data})=>{assert.equal(data.pair_id,'opaque-pair');assert.equal(data.feedback_text,'궁금해요');return {status:'pending_review'};});
    await student.run('renderPeerReviewCard(mount,"a1")');student.field('feedback').value='궁금해요';await student.click('선생님께 검토 요청하기');assert.deepEqual(student.failures,[]);assert.equal(student.nodes('svg').length,0);
    const h=harness();h.set('peer-reviews-teacher',[{id:'review1',reviewer_name:'학생1',reviewee_name:'학생2',status:'pending_review',feedback_text:'도움말'}]);h.set('peer-review-moderate',{status:'moderated'});h.set('peer-pairs-assign',{pairs_count:2});
    await h.run('renderTeacherPeerReviewsPanel(mount,"a1")');await h.click('승인 (학생에게 공개)');assert.equal(h.nodes('button').filter(b=>b.textContent==='승인 (학생에게 공개)').length,1);await h.click('동료 피드백 짝 자동 배정하기');assert.deepEqual(h.failures,[]);
  });
  await test('existing scaffold, common feedback, compare, statistics and curriculum use implemented shapes',async()=> {
    const h=harness();h.set('scaffold-view',{status:'recorded',step:'view_all'});h.run('renderWritingScaffold(mount,{learning:{scaffold:{keywords:["증발"],graphic_organizer:"관찰 → 설명",sentence_starters:["까닭은"]}}},"a1")');
    const details=h.nodes('details')[0];details.open=true;details.ontoggle();await tick();assert.ok(h.calls.some(c=>c.action==='scaffold-view'&&c.data.scaffold_step==='view_all'));
    h.set('peer-reviews-teacher',[]);h.set('reflections-summary',{items:[]});h.set('common-feedback',({data})=>{assert.equal(data.assignment_id,'a1');assert.equal(data.request_id,'test-request-uuid');return {applied:1};});
    await h.run('reportExtras(mount,{assignment:{id:"a1"}})');h.field('commonFeedback').value='공통 조언';await h.click('제출한 학생에게 공통 피드백 초안 적용');assert.match(h.run("$('notice').textContent"),/1명/);
    h.set('compare',{versions:[{version:1,body:'처음',result:null},{version:2,body:'수정',result:{feedback:'공개'}}],diff:[{kind:'replace',before:'처음',after:'수정'}]});await h.run('compareView(mount,"a1","s1")');assert.equal(h.nodes('del').length,1);
    h.set('statistics',{comparison_rule:'동일 기준 최신 평가',groups:[{problem:'증발',mode:'score',rubrics:[{id:'r1',label:'근거',max_score:5}],records:[{student_id:'s1',student:'학생',at:iso,version:1,total:3,maximum:5,scores:{r1:3},feedback:'근거 보충',public:true}]}]});
    h.set('learning-analysis',{standards_progress:[{id:'std1',code:'4과01-01',body:'물의 증발을 설명할 수 있다.',subject:'과학',grade_band:'3~4학년군',content_area:'물질의 상태',assignment_count:1,submitted_count:1,evaluated_count:1,published_count:1,latest_submitted_at:iso,latest_evaluated_at:iso,status:'evaluated',status_label:'교사 평가 기록 있음'}],standards_scope_note:'성취기준 집계는 학급 전체 누적입니다.'});
    await h.run('statisticsView(mount)');assert.match(h.mount.textContent,/3\.00점/);assert.equal(h.nodes('table').length,2);assert.match(h.mount.textContent,/성취기준별 평가 증거/);assert.match(h.mount.textContent,/4과01-01/);assert.match(h.mount.textContent,/교사 평가 기록 있음/);
    h.set('curriculum',{releases:[],standards:[],total:0,next_offset:null});await h.run('curriculumView(mount)');assert.match(h.mount.textContent,/교육과정 자료/);assert.deepEqual(h.failures,[]);
  });
  await test('A07 choice distribution: same-version options, non-responses, and teacher-selected remediation',async()=>{
    const h=harness();
    h.set('students',[{id:'s1',number:1,name:'학생1'},{id:'s2',number:2,name:'학생2'}]);
    h.set('learning-analysis',{standards_progress:[],standards_scope_note:'성취기준 집계는 학급 전체 누적입니다.'});
    h.set('statistics',{comparison_rule:'동일 문제 버전·평가 방식·루브릭 그룹',groups:[{
      problem:'광합성',mode:'score',rubrics:[{id:'r1',label:'문항 배점',max_score:10}],version_key:'v123',
      records:[{student_id:'s1',student:'학생1',at:iso,version:2,total:8,maximum:10,scores:{r1:8},feedback:'근거 보충',public:false}],
      sample_students:1,mean:8,criterion_means:{r1:8},levels:{},
      choices:{supported:true,question_type:'multiple_choice',version_key:'v123',response_count:3,
        non_response_count:1,unrecognized_count:1,excluded_inactive_count:1,
        note:'같은 문항 버전의 최신 제출 선택만 집계합니다. 응답하지 않은 제출은 분포에서 제외하고, 관찰된 선택만 보여 주며 진단명을 자동으로 만들지 않습니다.',
        unit:'식물의 생활',explanation:'식물은 이산화탄소를 흡수해 양분을 만듭니다.',
        options:[{id:'opt_co2',text:'이산화탄소',correct:true,selected_count:2,share:2/3},
          {id:'opt_o2',text:'산소',correct:false,selected_count:1,share:1/3}],
        records:[{student_id:'s1',student:'학생1',choice_id:'opt_co2',at:iso,version:2},
          {student_id:'s2',student:'학생2',choice_id:'opt_o2',at:iso,version:1}]}
    }]});
    let assigned=null;
    h.set('remedial-assign',({data})=>{assigned=data;return {student_count:1};});
    h.run('problems=[{id:"p1",title:"보충 문제",subject:"과학",rubrics:[{id:"r1",max_score:5}]}]');
    await h.run('statisticsView(mount)');
    const text=()=>h.mount.textContent;
    assert.match(text(),/문항 선택 분포 · 같은 문항\(수정본 포함\)/);
    assert.match(text(),/응답 3명 · 응답 없음 1명 · 선택지 밖 응답 1명/);
    assert.match(text(),/이산화탄소/);
    assert.match(text(),/2명 · 66\.7%/);
    assert.match(text(),/정답/);
    assert.match(text(),/오답/);
    assert.match(text(),/현재 활성 학급 구성원이 아닌 제출 1건은 분포와 대상 목록에서 제외했습니다/);
    assert.match(text(),/단원: 식물의 생활/);
    assert.match(text(),/진단명을 자동으로 만들지 않습니다/);
    assert.doesNotMatch(text(),/\[object Object\]/);
    assert.equal(h.nodes('input').filter(n=>n.type==='checkbox').length,0,'학생은 선택지를 고르기 전에는 표시하지 않습니다');

    h.field('choiceGroupOption').value='opt_co2';
    h.field('choiceGroupOption').onchange();
    await tick();
    const boxes=h.nodes('input').filter(n=>n.type==='checkbox');
    assert.equal(boxes.length,1,'선택한 선택지의 응답 학생만 보여 줍니다');
    assert.match(text(),/학생1 · 버전 2/);
    boxes[0].checked=true;
    boxes[0].onchange();
    assert.match(text(),/선택한 학생 1명 · 이 선택 응답 1명/);
    h.field('choiceRemediationProblem').value='p1';
    await h.click('선택한 학생에게 보충 과제 배정');
    assert.deepEqual(assigned,{class_id:'c1',problem_id:'p1',student_ids:['s1']});
    assert.match(h.run("$('notice').textContent"),/1명에게 보충 과제를 배정했습니다/);

    h.field('statStudent').value='s1';
    await h.field('statStudent').onchange();
    assert.match(text(),/학생 필터가 켜져 있어 문항 응답 요약은 표시하지 않습니다/);
    assert.doesNotMatch(text(),/문항 선택 분포/);
    assert.deepEqual(h.failures,[]);
  });
  await test('A07 format summaries: matching/ordering/short/fill/essay use format-specific views without names or text leakage',async()=>{
    const h=harness();
    h.set('students',[{id:'s1',number:1,name:'학생1'}]);
    h.set('learning-analysis',{standards_progress:[],standards_scope_note:'성취기준 집계는 학급 전체 누적입니다.'});
    const base={mode:'score',rubrics:[{id:'r1',label:'문항 배점',max_score:6}],records:[],sample_students:0,mean:null,
      criterion_means:{},levels:{},excluded_inactive_count:0,graded_count:0,published_count:0,ungraded_count:2,
      non_response_count:1,unrecognized_count:0,note:'같은 문항 버전의 최신 제출 응답만 집계합니다. 진단명·자동 모둠 배정을 만들지 않습니다.'};
    h.set('statistics',{comparison_rule:'동일 문제 버전만 비교',groups:[
      {...base,problem:'연결형 과제',version_key:'m1',choices:{...base,supported:true,question_type:'matching',format:'matching',version_key:'m1',response_count:2,
        key_available:true,exact_match_count:1,matching:[
          {left_id:'L1',left_text:'낙타',answered_count:2,correct_count:2,choices:[{right_id:'R1',text:'사막',count:2,share:1,correct:true}]},
          {left_id:'L2',left_text:'북극곰',answered_count:2,correct_count:1,choices:[
            {right_id:'R2',text:'빙하',count:1,share:0.5,correct:true},{right_id:'R1',text:'사막',count:1,share:0.5,correct:false}]}]}},
      {...base,problem:'배열형 과제',version_key:'o1',choices:{...base,supported:true,question_type:'ordering',format:'ordering',version_key:'o1',response_count:2,
        key_available:true,exact_match_count:1,correct_sequence:[{id:'i1',text:'알'},{id:'i2',text:'올챙이'},{id:'i3',text:'개구리'}],
        sequences:[{ids:['i1','i2','i3'],texts:['알','올챙이','개구리'],count:1,share:0.5,correct:true},
          {ids:['i3','i2','i1'],texts:['개구리','올챙이','알'],count:1,share:0.5,correct:false}],
        position_rows:[{position:1,choices:[{item_id:'i1',text:'알',count:1,share:0.5}]},
          {position:2,choices:[{item_id:'i2',text:'올챙이',count:2,share:1}]},{position:3,choices:[{item_id:'i3',text:'개구리',count:1,share:0.5}]}]}},
      {...base,problem:'단답형 과제',version_key:'s1',choices:{...base,supported:true,question_type:'short_answer',format:'short_answer',version_key:'s1',response_count:3,
        key_available:true,accepted_count:2,review_count:1,answers:[
          {text:'광합성',count:2,share:2/3,accepted:true},{text:'호흡',count:1,share:1/3,accepted:false}]}},
      {...base,problem:'빈칸형 과제',version_key:'f1',choices:{...base,supported:true,question_type:'fill_in_blank',format:'fill_in_blank',version_key:'f1',response_count:2,
        key_available:true,exact_match_count:1,review_count:1,blanks:[
          {id:'b1',answered_count:2,choices:[{text:'이산화탄소',count:1,share:0.5,accepted:true},{text:'질소',count:1,share:0.5,accepted:false}]},
          {id:'b2',answered_count:2,choices:[{text:'산소',count:2,share:1,accepted:true}]}]}},
      {...base,problem:'서술형 과제',version_key:'e1',choices:{...base,supported:true,question_type:'essay',format:'essay',version_key:'e1',response_count:2,
        graded_count:1,published_count:0,ungraded_count:1,review_count:1,options:[]}}
    ]});
    await h.run('statisticsView(mount)');
    const text=()=>h.mount.textContent;
    const summaryText=()=>h.nodes('section.choice-distribution').map(node=>node.textContent).join(' ');
    assert.match(text(),/문항 응답 요약 · 같은 문항\(수정본 포함\)/);
    assert.match(text(),/낙타/);assert.match(text(),/정답 연결 1명/);assert.match(text(),/사막.*오답/);
    assert.match(text(),/알 → 올챙이 → 개구리/);assert.match(text(),/정답 순서/);assert.match(text(),/위치별 선택 보기/);
    assert.match(text(),/기준 답안과 일치/);assert.match(text(),/교사 검토 필요/);assert.match(text(),/학생 이름은 표시하지 않습니다/);
    assert.match(text(),/빈칸 b1/);assert.match(text(),/이산화탄소/);
    assert.match(text(),/서술 답안 본문과 학생 이름은 이 요약에 표시하지 않습니다/);
    assert.match(text(),/교사 확인 완료 1명 · 결과 공개 0명 · 미채점 1명/);
    assert.doesNotMatch(summaryText(),/학생1/,'형식별 요약에는 학생 이름을 표시하지 않습니다');
    assert.doesNotMatch(text(),/\[object Object\]/);
    assert.equal(h.nodes('select').filter(n=>n.name==='choiceGroupOption').length,0,'선택지 기반 보충 배정은 단일 선택 문항에서만 표시합니다');
    assert.deepEqual(h.failures,[]);
  });
  await test('stage4: evidence results map without rewriting actual provider responses',async()=> {
    const h=harness();h.set('evidence-search',{results:[{title:'출처',source_type:'class_answer',excerpt:'관찰한 근거'}],status:'found'});
    const evidence=await h.run('api("evidence-search?class_id=c1&query=관찰")');assert.equal(evidence.records[0].content,'관찰한 근거');
    const request={assignment_id:'a1',items:[{student_id:'s1',version_id:'version1'}],reviewed:true,confirm_external:true,preview_hash:'fresh-hash'};
    h.set('ai-batch-propose',({data})=>{assert.equal(data.reviewed,true);assert.equal(data.confirm_external,true);assert.equal(data.preview_hash,'fresh-hash');return {processed:1,provider_id:'anthropic',model:'claude-sonnet-4-6',results:[{status:'ready',is_simulated:false}]};});
    const result=await h.run('api("ai-batch-propose",'+JSON.stringify(request)+')');assert.equal(result.provider_id,'anthropic');assert.equal(result.model,'claude-sonnet-4-6');assert.equal(result.results[0].is_simulated,false);
    h.run('mount.append(el("tr",[el("td","내용"),el("td","근거")]))');assert.equal(h.nodes('td').length,2);
    h.run('mount.append(el("p","현재 정책 상태: 정책 미설정 · 보존 기간: 365일"))');assert.doesNotMatch(h.mount.textContent,/365일/);
  });
  await test('student portfolio: membership chosen explicitly; OCR unavailable is visible',async()=> {
    const h=harness('student');h.set('memberships',[{id:'c2',name:'두번째 학급'}]);
    h.set('portfolio',({params})=>{assert.equal(params.class_id,'c2');return {student_name:'학생',version_trajectories:[],public_observations:[]};});await h.run('studentPortfolioView(mount)');
    h.set('ocr-available',{available:false,engine:'Tesseract (kor)',languages:[]});await h.run('renderOcrPhotoComponent(mount,"a1")');
    assert.match(h.mount.textContent,/비공개 저장소로 전송/);assert.match(h.mount.textContent,/엔진이 준비되지 않았습니다/);assert.equal(h.button('사진 글자 읽기 (온라인 서버)').disabled,true);
    assert.doesNotMatch(h.mount.textContent,/외부 클라우드 전송 없음|교사 PC 로컬/);assert.deepEqual(h.failures,[]);
  });
  await test('full stage4 requires a reviewed preview before provider-backed batch proposal',async()=> {
    const h=harness();
    h.set('assignments',[{id:'a1',class_id:'c1',title:'관찰'}]);h.set('ai-providers',[{provider_id:'gemini',name:'Gemini',status:'configured',rate_limit_rpm:30,is_active:true}]);
    h.set('ai-settings',{provider_id:'gemini',model:'gemini-3.5-flash-lite',enabled:true,configured:true});
    h.set('ai-cost-observability',{today_requests:1,daily_limit:50,real_requests:0,simulated_requests:1,real_cost_usd:0,simulated_cost_usd:0.01,metrics_by_model:[{model:'mock',status:'simulated_success',is_simulated:true,req_count:1,total_cost_usd:0.01}]});
    h.set('retention-policy',{class_id:'c1',status:'unconfigured',retention_days:null,backup_rule:'separate_locked_bucket_required'});
    // AI providers and retention/deletion moved to 설정 → 계정·데이터·백업.
    h.set('policy',{approved:true});h.set('library',[]);h.set('privacy-requests',[]);h.set('audit',[]);h.set('archived-classes',[]);
    // MENU-M7: the account screen reads notifications/settings (action name 'settings') online.
    h.set('settings',{push_enabled:false,push_subscription_count:0,email_digest_enabled:false,email_verified:false,email_masked:''});
    await h.run('recordsView(mount)');await tick();
    assert.doesNotMatch(h.mount.textContent,/OpenAI, Claude, Gemini|AI 연결 설정/);assert.equal((h.mount.textContent.match(/AI 연결 상태/g)||[]).length,1);assert.match(h.mount.textContent,/AI 연결 키는 여기에서만 넣고 바꿉니다\./);assert.match(h.mount.textContent,/보존 기간: 미설정/);assert.doesNotMatch(h.mount.textContent,/\[object Object\]|백업은 영구 보존됩니다|보존 기간: 365일/);
    assert.equal(h.field('ret_days').value,'');
    h.mount.replaceChildren();await h.run('stage4View(mount)');await tick();assert.ok(h.nodes('td').length>0);
    assert.doesNotMatch(h.mount.textContent,/OpenAI, Claude, Gemini|보존 기간/);
    h.set('evidence-search',{results:[{title:'관찰 기록',source_type:'class_answer',excerpt:'관찰한 근거'}],status:'found'});await h.click('근거 검색');assert.match(h.mount.textContent,/관찰한 근거/);
    h.set('submissions',{students:[{student_id:'s1',number:1,name:'합성 학생',submission_status:'submitted',version:{id:'version1'}}]});
    h.set('ai-batch-preview',({data})=>{assert.equal(data.assignment_id,'a1');assert.equal(data.items[0].version_id,'version1');return {eligible_count:1,total_count:1,skipped:[],preview_hash:'batch-hash',warning:'외부 AI 전송 확인',items:[{student_id:'s1',version_id:'version1',preview_hash:'answer-hash',data:{answers:[{text:'합성 답안'}]}}]};});
    h.set('ai-batch-propose',({data})=>{assert.equal(data.reviewed,true);assert.equal(data.confirm_external,true);assert.equal(data.preview_hash,'batch-hash');return {total_items:1,processed:1,provider_id:'gemini',model:'gemini-3.5-flash-lite',results:[{student_id:'s1',status:'ready',is_simulated:false,proposal_id:'draft1',result:{feedback:'근거가 드러난 초안',scores:[]}}]};});
    h.field('w26_assignment').value='a1';await h.click('학급 답안 미리보기 불러오기');assert.equal(h.calls.some(c=>c.action==='ai-batch-propose'),false);assert.match(h.mount.textContent,/합성 답안/);
    await h.click('확인 후 외부 AI에 전송하여 초안 생성');assert.match(h.mount.textContent,/근거가 드러난 초안/);assert.ok(h.calls.some(c=>c.action==='ai-batch-propose'&&c.data.confirm_external===true));
    h.run('notice("가상 협의 결과가 확정되었습니다. 채점에 안전하게 반영됩니다.")');assert.match(h.run("$('notice').textContent"),/채점·결과 공개는 별도로/);
    assert.deepEqual(h.failures,[]);
  });
  await test('MENU-M3 tutor teacher screen: three steps, promise save, consent list, narrow lock, revision on pause',async()=> {
    const students=[
      {student_id:'s1',name:'김하늘',number:'1',acknowledged_at:iso},
      {student_id:'s2',name:'이바다',number:'2',acknowledged_at:null},
      {student_id:'s3',name:'박구름',number:'3',acknowledged_at:null}];
    const status=(saved)=>({class_id:'c1',updated_at:saved?iso:null,total:3,acknowledged:1,students});
    const open=async(h)=> {
      h.run('classes=[{id:"c1",name:"학급",owner:true,permissions:[],active:true}];classId="c1";');
      await h.run("openUtilityPanel('ai-tutoring','과제·평가','AI 약속·학생 AI 튜터')");await tick();await tick();
      return h.run("$('workspace')");
    };
    const create='새 AI 튜터링 활동 만들기';
    const q=(h,sel)=>h.run("$('workspace')").querySelectorAll(sel);
    const find=(h,label)=>q(h,'button').find(n=>n.textContent===label);
    const click=async(h,label)=>{await find(h,label).click();await tick();await tick();};
    // Unsaved promise and no activity: steps in order, unsaved state, default notice, locked create button.
    const h=harness('teacher',true);
    h.set('ai-promise',{class_id:'c1',rules:['기본 규칙 하나','기본 규칙 둘'],updated_at:null,acknowledged:false});
    h.set('ai-promise-status',status(false));h.set('ai-tutoring-activities',[]);
    h.set('ai-promise-save',({data})=>{assert.deepEqual(data,{class_id:'c1',rules:['새 규칙','둘째 규칙']});return {status:'saved'};});
    h.set('ai-tutoring-activity-save',()=>{throw new Error('create must be locked');});
    const view=await open(h);
        const heads=q(h,'section.tutor-step').map(n=>n.children[0].children[1].textContent);
    assert.deepEqual(heads,['학급 AI 약속 정하기','학생 동의 현황','튜터 활동 열기']);
    assert.deepEqual(q(h,'span.tutor-step-num').map(n=>n.textContent),['1','2','3']);
    assert.match(view.textContent,/AI 약속·학생 AI 튜터/);
    const states=q(h,'span.tutor-step-state').map(n=>n.textContent);
    assert.equal(states[0],'저장 전');assert.equal(states[1],'1/3명');assert.equal(states[2],'잠김 · 약속을 저장하면 열려요');
    assert.match(view.textContent,/아래는 기본 약속입니다\. 학급에 맞게 고쳐 저장해 주세요\./);
    assert.match(view.textContent,/약속을 고쳐도 이미 한 동의는 그대로 남습니다/);
    // Step 2: summary and only the students who have not agreed.
    assert.match(view.textContent,/3명 중 1명 동의/);
    assert.equal(q(h,'summary').some(n=>n.textContent==='아직 동의하지 않은 학생 2명'),true);
    assert.equal(q(h,'li').map(n=>n.textContent).join('|'),'2번 이바다|3번 박구름');
    assert.doesNotMatch(view.textContent,/김하늘/);
    // Locked create: aria-disabled (never the disabled attribute), no save call, notice and focus on step 1.
    const lockedBtn=find(h,create);
    assert.equal(lockedBtn.getAttribute('aria-disabled'),'true');assert.notEqual(lockedBtn.disabled,true);
    const focusBefore=q(h,'[name="tutorPromiseRules"]')[0].focusCount||0;
    await click(h,create);
    assert.match(h.run("$('notice').textContent"),/먼저 ①에서 학급 AI 약속을 저장해 주세요\./);
    assert.equal(q(h,'[name="tutorPromiseRules"]')[0].focusCount,focusBefore+1);
    assert.equal(h.calls.some(c=>c.action==='ai-tutoring-activity-save'),false);
    // Empty rules are not sent; real rules are, with blank lines removed, then the steps redraw as saved.
    q(h,'[name="tutorPromiseRules"]')[0].value='\n  \n';
    await click(h,'학급 약속 저장');
    assert.match(h.run("$('notice').textContent"),/규칙을 한 줄 이상 적어 주세요\./);
    assert.equal(h.calls.some(c=>c.action==='ai-promise-save'),false);
    q(h,'[name="tutorPromiseRules"]')[0].value=' 새 규칙 \n\n둘째 규칙\n';
    h.set('ai-promise',{class_id:'c1',rules:['새 규칙','둘째 규칙'],updated_at:iso,acknowledged:false});
    await click(h,'학급 약속 저장');await tick();await tick();
    assert.equal(h.calls.filter(c=>c.action==='ai-promise-save').length,1);
    assert.match(h.run("$('notice').textContent"),/학급 약속을 저장했습니다\./);
    assert.match(q(h,'span.tutor-step-state')[0].textContent,/^저장함 · 2026\. 10\. 17\.$/);
    assert.equal(find(h,create).getAttribute('aria-disabled'),null);
    assert.deepEqual(h.failures,[]);

    // Saved promise: consent list read failure keeps steps 1 and 3.
    const f=harness('teacher',true);
    f.set('ai-promise',{class_id:'c1',rules:['규칙'],updated_at:iso,acknowledged:false});
    f.set('ai-promise-status',{error:'읽기 실패',status:500});f.set('ai-tutoring-activities',[]);
    const fview=await open(f);
    assert.match(fview.textContent,/동의 현황을 불러오지 못했습니다\./);
    assert.equal(q(f,'section.tutor-step').length,3);assert.ok(find(f,create));assert.equal(find(f,create).getAttribute('aria-disabled'),null);

    // Unsaved promise but an activity exists: not locked; review stays; pause then resume send the current revision.
    const a=harness('teacher',true);
    let revision=3,statusNow='active';
    a.set('ai-promise',{class_id:'c1',rules:['규칙'],updated_at:null,acknowledged:false});
    a.set('ai-promise-status',status(false));
    a.set('ai-tutoring-activities',()=>[{id:'act1',class_id:'c1',title:'분수',topic:'통분',max_turns:10,status:statusNow}]);
    a.set('ai-tutoring-activity-detail',()=>({id:'act1',title:'분수',topic:'통분',instructions:'',max_turns:10,status:statusNow,revision,sessions:[]}));
    const seen=[];
    a.set('ai-tutoring-activity-save',({data})=>{
      seen.push(data);
      if(data.expected_revision!==revision) return {error:'conflict',status:409};
      revision+=1;statusNow=data.status;return {id:'act1',revision};
    });
    await open(a);
    assert.equal(find(a,create).getAttribute('aria-disabled'),null);
    assert.ok(find(a,'학생 대화 현황 보기'));
    await click(a,'일시 중지 (Kill Switch)');await tick();
    await click(a,'다시 시작');await tick();
    assert.deepEqual(seen.map(d=>[d.status,d.expected_revision]),[['paused',3],['active',4]]);
    assert.ok(seen.every(d=>d.expected_revision!==0));
    // A conflict is reported and the list is read again.
    revision=9;
    const before=a.calls.filter(c=>c.action==='ai-tutoring-activities').length;
    a.set('ai-tutoring-activity-detail',()=>({id:'act1',revision:5,max_turns:10,instructions:''}));
    await click(a,'일시 중지 (Kill Switch)');await tick();await tick();
    assert.match(a.run("$('notice').textContent"),/다른 곳에서 먼저 바뀌었습니다\. 목록을 다시 불러옵니다\./);
    assert.ok(a.calls.filter(c=>c.action==='ai-tutoring-activities').length>before);
    assert.deepEqual(a.failures,[]);

    // A saved promise never locks; menu entries.
    const g=harness('teacher',true);
    const items=JSON.parse(g.run('JSON.stringify(teacherNavGroups().flatMap(x=>x.items||[]).filter(i=>i.utility==="ai-tutoring"))'));
    assert.equal(items.length,1);
    assert.equal(items[0].label,'AI 약속·학생 AI 튜터');
    assert.equal(items[0].description,'학급 AI 약속 정하고 튜터 열기·대화 검토');
    assert.ok(items[0].description.length<=30);
    const stu=JSON.parse(g.run('JSON.stringify(studentNavGroups().flatMap(x=>x.items||[]).filter(i=>i.utility==="ai-tutoring"))'));
    assert.deepEqual(stu.map(i=>[i.label,i.description]),[['AI 튜터와 생각 나누기','소크라테스식 대화로 스스로 답을 찾는 AI 튜터']]);
  });
  await test('student AI promise acknowledgement and OCR upload/recognition use actual payloads',async()=> {
    const h=harness('student');h.set('memberships',[{id:'c1',name:'학급'}]);h.set('ai-promise',{class_id:'c1',rules:['직접 써요'],acknowledged:false});h.set('ai-promise-ack',({data})=>{assert.equal(data.class_id,'c1');return {status:'acknowledged'};});
    await h.run('studentHome(mount)');await h.click('약속을 읽고 확인 기록 남기기');
    h.set('ocr-available',{available:true,languages:['kor']});
    h.context.FileReader=class { readAsDataURL(){this.result='data:image/png;base64,cG5n';this.onload();} };
    h.set('media-upload',({data})=>{assert.equal(data.media_type,'ocr_photo');assert.equal(data.assignment_id,'a1');assert.equal(data.base64,'cG5n');return {media_id:'m1'};});
    h.set('ocr-recognize',({data})=>{assert.deepEqual(data,{assignment_id:'a1',media_id:'m1'});return {raw_transcript:'읽어낸 문장'};});
    h.run('var attached=[];var writePane=el("div"),ocrPane=el("div");var answer=el("textarea",null,{className:"answer"});answer.value="기존 글";writePane.append(answer);mount.append(writePane,ocrPane);');
    await h.run('renderOcrPhotoComponent(ocrPane,"a1",id=>attached.push(id))');h.field('cloudPhotoConsent').checked=true;h.field('cloudPhoto').files=[{name:'photo.png',type:'image/png',size:3}];
    await h.click('사진 자료로 등록하기');assert.deepEqual(Array.from(h.run('attached')),['m1']);await h.click('사진 글자 읽기 (온라인 서버)');assert.equal(h.field('cloudOcrDraft').value,'읽어낸 문장');await h.click('확인한 초안을 답안 상자에 넣기');assert.equal(h.run('answer.value'),'기존 글\n읽어낸 문장');
    assert.deepEqual(h.failures,[]);
  });
  await test('full submitted student answer tolerates cloud detail without history and fetches public tools',async()=> {
    const h=harness('student');
    h.set('detail',{assignment:{id:'a1',class_id:'c1',status:'published',starts_at:null,due_at:null,allow_late:false},
      problem:{title:'관찰 기록',subject:'과학',body:'관찰한 사실을 쓰세요.',rubrics:[],attachments:[]},
      answer:{id:'a1__s1',submission_status:'submitted',current_version:1},version:{id:'version1',body:'내 관찰',version:1},result:{scores:{},total_score:null,feedback:'공개 조언'}});
    h.set('compare',{versions:[{version:1,body:'내 관찰',submitted_at:iso,result:{feedback:'공개 조언'}}],diff:[]});
    h.set('support-profile',({params})=>{assert.equal(params.class_id,'c1');return {tts_enabled:false};});
    h.set('voice-feedback',{has_feedback:true,media_id:null,text_alternative:'소리 대신 읽는 피드백'});
    h.set('peer-review-task',{has_task:false});h.set('peer-reviews-received',[]);
    await h.run('studentAnswer(mount,"a1")');await tick();await tick();
    assert.match(h.mount.textContent,/소리 대신 읽는 피드백/);assert.match(h.mount.textContent,/제출 답안 이력/);assert.match(h.mount.textContent,/배움 성찰/);
    assert.equal(h.field('body').disabled,true);assert.deepEqual(h.failures,[]);
    h.set('self-reflection',({data})=>{assert.equal(data.assignment_id,'a1');assert.equal(data.understanding,'confident');return {status:'reflection_saved'};});
    const choice=h.nodes('button').find(b=>b.textContent==='○ 스스로 설명 가능');await choice.click();await h.click('성찰 기록 저장');
    assert.deepEqual(h.failures,[]);h.run('cleanup()');
  });
  await test('A10 anonymous comparison: one-time big-screen link, anonymous preview, revoke',async()=> {
    const h=harness();
    let sessions=[],created=null;
    h.set('anonymous-compare',{candidates:[
      {student_id:'s1',name:'학생 1',number:'1',word_count:3,version:1,truncated:false},
      {student_id:'s2',name:'학생 2',number:'2',word_count:40,version:2,truncated:true}],
      limits:{min_minutes:5,max_minutes:120,default_minutes:45,max_cards:40},notice:'이름·ID·점수는 표시하지 않습니다.'});
    h.set('anonymous-displays',()=>({items:sessions}));
    h.set('anonymous-display-create',({data})=>{
      assert.deepEqual(data.student_ids,['s1','s2']);
      assert.equal(data.expires_minutes,30);
      assert.equal(data.title,'증발 비교');
      assert.deepEqual(data.redact_terms,['김학생','○○초']);
      created=data;
      sessions=[{id:'ads_1',title:'증발 비교',status:'active',card_count:2,expires_at:iso}];
      return {id:'ads_1',token:'synthetic-public-token-value',title:'증발 비교',expires_at:iso,card_count:2,
        cards:[{label:'답안 1',body:'본문 <b>안전</b>',word_count:2,truncated:false},
               {label:'답안 2',body:'둘째 답안',word_count:2,truncated:true}],
        redacted_count:3,
        expiry_notice:'만료·종료는 공개 접근만 막습니다. 저장된 사본은 자동으로 삭제되지 않습니다.',
        notice:'학생 이름·ID·점수·수준·피드백은 표시하지 않습니다.'};
    });
    h.set('anonymous-display-revoke',({data})=>{assert.equal(data.id,'ads_1');sessions=[];return {id:'ads_1',status:'revoked'};});
    await h.run('anonymousDisplayPanel(mount,"a1","c1")');await tick();
    assert.deepEqual(h.failures,[]);
    assert.match(h.mount.textContent,/익명 답안 비교·큰 화면/);
    assert.match(h.mount.textContent,/내보내기 전 확인/);
    assert.match(h.mount.textContent,/만료는 삭제가 아닙니다/);
    assert.match(h.mount.textContent,/학생 1/);
    const boxes=h.nodes('input[type="checkbox"]');assert.equal(boxes.length,2);
    boxes.forEach(box=>{box.checked=true;});
    h.field('anonymousTitle').value='증발 비교';
    h.field('anonymousMinutes').value='30';
    h.field('anonymousRedactTerms').value='김학생, ○○초';
    await h.click('익명 큰 화면 링크 만들기');
    assert.deepEqual(created.student_ids,['s1','s2']);
    assert.deepEqual(created.redact_terms,['김학생','○○초']);
    assert.match(h.mount.textContent,/이 링크는 지금 한 번만 표시됩니다/);
    assert.match(h.mount.textContent,/가린 낱말: 3곳/);
    assert.match(h.mount.textContent,/저장된 사본은 자동으로 삭제되지 않습니다/);
    assert.match(h.field('anonymousDisplayUrl').value,/anonymous-display\.html\?token=synthetic-public-token-value$/);
    assert.equal(h.nodes('b').length,0,'answer bodies must stay text, never HTML');
    assert.equal(h.nodes('article').length,2);
    assert.match(h.mount.textContent,/일부만 보여 줍니다/);
    assert.match(h.mount.textContent,/진행 중/);
    await h.click('이 큰 화면 세션 종료');
    assert.ok(h.calls.some(c=>c.action==='anonymous-display-revoke'&&c.data.id==='ads_1'));
    assert.equal(h.calls.filter(c=>c.action==='anonymous-display-create').length,1);
    assert.deepEqual(h.failures,[]);
    const page=fs.readFileSync(path.join(root,'학생용_프로그램/anonymous-display.html'),'utf8');
    assert.match(page,/name="referrer" content="no-referrer"/);
    assert.match(page,/public-anonymous-compare/);
    assert.match(page,/textContent/);
    assert.doesNotMatch(page,/innerHTML/);
    assert.doesNotMatch(page,/<script[^>]+src=/);
  });
  await test('H course design: game select keeps unknown ids, subject/grade datalists, button emphasis',async()=>{
    const h=harness();
    h.set('lesson-templates',[{id:'plan1',title:'물의 상태',subject:'과학',grade_band:'3~4',overview:'관찰 수업',unit_count:1,session_count:1,has_course:true,revision:2}]);
    h.set('course-offerings',{offerings:[]});
    h.set('lesson-template-detail',{id:'plan1',title:'물의 상태',overview:'관찰 수업',revision:3,units:[
      {id:'u1',title:'1단원',sessions:[{id:'s1',title:'1차시',goal:'',items:[{kind:'game',game_id:'runner'}]}]}]});
    h.set('lesson-template-materials',{problems:[],activities:[],notice:''});
    h.set('curriculum',{standards:[]});
    await h.run('coursesView(mount)');
    assert.equal(h.field('course_new_subject').list,'course-new-subject-options');
    assert.equal(h.field('course_new_grade').list,'course-new-grade-options');
    const listValues=id=>h.mount.querySelectorAll('datalist').find(d=>d.id===id).children.map(o=>o.value);
    assert.ok(listValues('course-new-subject-options').includes('과학'));
    assert.deepEqual(listValues('course-new-grade-options'),['초등 1~2학년','초등 3~4학년','초등 5~6학년']);
    await h.click('수업 설계 열기');
    const kind=h.field('course_kind');kind.value='game';kind.onchange();
    const game=h.field('course_game_id');
    assert.equal(game.tagName,'select');
    const ids=game.children.map(o=>o.value);
    // The removed engine games (GAME-V15) are no longer offered; a saved unknown id ('runner') still shows.
    assert.deepEqual(ids,['','fraction_blitz','runner']);
    game.value='fraction_blitz';
    const secondary=label=>h.mount.querySelectorAll('button').filter(b=>b.textContent===label);
    ['위로','아래로','단원 삭제','차시 삭제','삭제'].forEach(label=>{
      const found=secondary(label);assert.ok(found.length,label);
      found.forEach(b=>assert.equal(b.className,'secondary',label));
    });
    ['단원 추가','차시 추가','수업 설계 저장'].forEach(label=>{
      const found=secondary(label);assert.ok(found.length,label);
      found.forEach(b=>assert.equal(b.className,'button-primary',label));
    });
  });
  await test('MENU-M14 course design: quest kind, summary, saved value, duplicate block, and empty-state',async()=>{
    const setup=quests=>{
      const h=harness();
      h.set('lesson-templates',[{id:'plan1',title:'물의 상태',subject:'과학',grade_band:'3~4',overview:'',unit_count:1,session_count:1,has_course:true,revision:2}]);
      h.set('course-offerings',{offerings:[]});
      h.set('lesson-template-detail',{id:'plan1',title:'물의 상태',overview:'',revision:3,units:[
        {id:'u1',title:'1단원',sessions:[{id:'s1',title:'1차시',goal:'',items:[]}]}]});
      h.set('lesson-template-materials',{problems:[],activities:[],quests,notice:''});
      h.set('curriculum',{standards:[]});
      return h;
    };
    let h=setup([{id:'q1',title:'탐험 퀘스트',subject:'과학',nodes_count:4}]);
    await h.run('coursesView(mount)');
    await h.click('수업 설계 열기');
    const kind=h.field('course_kind');
    assert.deepEqual(kind.children.map(o=>o.value),['assignment','inquiry','game','quest','material']);
    kind.value='quest';kind.onchange();
    const quest=h.field('course_quest');
    assert.deepEqual(quest.children.map(o=>o.value),['','q1']);
    assert.match(quest.children[1].textContent,/탐험 퀘스트 · 과학 · 카드 4장/);
    quest.value='q1';
    await h.click('이 자료 연결');
    assert.match(h.mount.textContent,/퀘스트 · 탐험 퀘스트/);
    let saved=null;
    h.set('lesson-template-save',({data})=>{saved=data;return {status:'saved',template:{id:'plan1',title:data.title,overview:'',revision:4,units:data.units}};});
    await h.click('수업 설계 저장');
    assert.deepEqual(saved.units[0].sessions[0].items,[{kind:'quest',material_id:'q1'}]);
    // the same quest twice in one session is blocked on screen
    const kind2=h.field('course_kind');kind2.value='quest';kind2.onchange();
    h.field('course_quest').value='q1';
    await h.click('이 자료 연결');
    assert.ok(h.failures.some(message=>/같은 자료를 이 차시에 이미 연결했습니다/.test(message)),String(h.failures));
    // no quests: guidance option and the connect button cannot be pressed
    h=setup([]);
    await h.run('coursesView(mount)');
    await h.click('수업 설계 열기');
    const kind3=h.field('course_kind');kind3.value='quest';kind3.onchange();
    assert.match(h.field('course_quest').children[0].textContent,/먼저 과제 화면의 퀘스트 탭에서 퀘스트를 만들어 주세요/);
    assert.equal(h.mount.querySelectorAll('button').find(b=>b.textContent==='이 자료 연결').disabled,true);
    kind3.value='assignment';kind3.onchange();
    assert.notEqual(h.mount.querySelectorAll('button').find(b=>b.textContent==='이 자료 연결').disabled,true);
  });
  await test('B08 course design: teacher orders units/sessions and publishes to a class; student sees only provable assignment progress',async()=>{
    const h=harness();
    let saved=null, published=null;
    h.set('lesson-templates',[{id:'plan1',title:'물의 상태',subject:'과학',grade_band:'3~4',overview:'관찰 수업',unit_count:1,session_count:1,has_course:true,revision:2}]);
    h.set('course-offerings',{offerings:[]});
    h.set('lesson-template-detail',({params})=>{
      assert.equal(params.id,'plan1');
      return {id:'plan1',title:'물의 상태',overview:'관찰 수업',revision:3,units:[
        {id:'u1',title:'1단원',sessions:[{id:'s1',title:'1차시',goal:'관찰하기',items:[
          {kind:'assignment',problem_id:'p1',label:'관찰 글'}]}]}]};
    });
    h.set('lesson-template-materials',{problems:[{id:'p1',title:'관찰 문제'}],activities:[],notice:'내 자료만 연결합니다.'});
    h.set('curriculum',{standards:[]});
    await h.run('coursesView(mount)');
    assert.match(h.mount.textContent,/수업 설계 — 수업 → 단원 → 차시/);
    assert.doesNotMatch(h.mount.textContent,/수업 설계·공개/);
    assert.match(h.mount.textContent,/과제 제출 기록만 진도로 계산/);
    await h.click('수업 설계 열기');
    assert.match(h.mount.textContent,/수업 설계 — 물의 상태/);
    assert.match(h.mount.textContent,/관찰 글/);
    assert.match(h.mount.textContent,/내 자료만 연결합니다/);
    h.set('lesson-template-save',({data})=>{
      saved=data;
      assert.equal(data.id,'plan1');assert.equal(data.expected_revision,3);
      assert.equal(data.units[0].sessions[0].items[0].problem_id,'p1');
      return {status:'saved',template:{id:'plan1',title:data.title,overview:data.overview,revision:4,units:data.units}};
    });
    await h.click('수업 설계 저장');
    assert.ok(saved);assert.match(h.run("$('notice').textContent"),/수업 설계를 저장/);
    await h.click('학급에 공개');
    assert.match(h.mount.textContent,/같은 수업을 다시 공개하면 이미 만든 자료는 재사용합니다/);
    h.field('course_publish_class_plan1').value='c1';
    h.set('course-publish',({data})=>{
      published=data;
      assert.equal(data.id,'plan1');assert.equal(data.class_id,'c1');assert.match(data.run_key,/test-request-uuid/);
      return {status:'published',replayed:false,offering:{id:'co1',status:'published',errors:[],title:'물의 상태',template_revision:4,units:[],published_at:iso}};
    });
    // MENU-M5: no dates typed -> the request carries only id, class and run key.
    await h.click('이 수업을 학급에 공개');
    assert.ok(published);assert.match(h.run("$('notice').textContent"),/수업을 학급에 공개/);
    assert.deepEqual(Object.keys(published).sort(),['class_id','id','run_key']);
    assert.deepEqual(h.failures,[]);
    // Start must be before due: nothing is sent when it is not.
    const publishCalls=()=>h.calls.filter(call=>call.action==='course-publish').length;
    const before=publishCalls();
    h.field('course_publish_starts_plan1').value='2099-05-05T10:00';h.field('course_publish_due_plan1').value='2099-05-05T10:00';
    await h.click('이 수업을 학급에 공개');
    assert.match(h.failures.pop(),/마감일은 시작일보다 뒤여야 합니다/);assert.equal(publishCalls(),before);
    // Only a due date: starts_at is left out.
    h.field('course_publish_starts_plan1').value='';h.field('course_publish_due_plan1').value='2099-05-06T10:00';
    await h.click('이 수업을 학급에 공개');
    assert.equal(publishCalls(),before+1);assert.equal('starts_at' in published,false);assert.match(published.due_at,/^2099-05-0[67]T.*Z$/);
    // Both dates: UTC strings ending in Z.
    h.field('course_publish_starts_plan1').value='2099-05-04T10:00';h.field('course_publish_due_plan1').value='2099-05-06T10:00';
    await h.click('이 수업을 학급에 공개');
    assert.match(published.starts_at,/^2099-05-0[34]T.*Z$/);assert.match(published.due_at,/^2099-05-0[67]T.*Z$/);
    // The result button goes to the offerings tab.
    await h.click('학급 공개 현황 보기');
    assert.equal(h.renders.at(-1),'courses');
    await h.run('coursesView(mount)');
    assert.equal(h.nodes('button').find(b=>b.textContent==='학급 공개 현황').getAttribute('aria-selected'),'true');
    assert.deepEqual(h.failures,[]);

    const student=harness('student');
    student.set('course-offerings',{offerings:[{id:'co1',class_id:'c1',title:'물의 상태 <img src=x onerror=bad()>',subject:'과학',grade_band:'3~4',overview:'관찰 수업',
      progress:{assignment_total:2,assignment_submitted:1,notice:'과제 제출 기록만 진도로 계산합니다. 탐구 활동·게임 화면을 열어 본 것은 완료나 성취로 계산하지 않습니다.'},
      units:[{id:'u1',title:'1단원',sessions:[{id:'s1',title:'1차시',goal:'관찰하기',items:[
        {kind:'assignment',assignment_id:'a1',label:'관찰 글',assignment_status:{submission_status:'submitted',grading_status:'ungraded',state:'active',due_at:iso}},
        {kind:'inquiry',activity_id:'act1',label:'모둠 탐구',inquiry_status:'in_progress'},
        {kind:'material',code:'4과01-01',subject:'과학',body:'물의 상태 변화를 설명한다.',artifact_status:'ready'}]}]}]}]});
    await student.run('studentCoursesView(mount)');await tick();
    assert.match(student.mount.textContent,/과제 제출 확인 1 \/ 2/);
    assert.match(student.mount.textContent,/1단원 · 1단원/);
    assert.match(student.mount.textContent,/1차시 · 1차시/);
    assert.match(student.mount.textContent,/제출 확인됨/);
    assert.match(student.mount.textContent,/지금 참여할 수 있어요/);
    assert.match(student.mount.textContent,/활동을 열어 본 것은 완료로 계산하지 않습니다/);
    assert.match(student.mount.textContent,/자료 열람은 학습 완료나 성취로 계산하지 않습니다/);
    assert.equal(student.nodes('img').length,0,'course titles and bodies must stay text');
    student.set('course-offerings',{offerings:[]});
    await student.run('studentCoursesView(mount)');await tick();
    assert.match(student.mount.textContent,/아직 공개된 수업이 없어요/);
    assert.deepEqual(student.failures,[]);
  });
  await test('MENU-M5: 수업 설계 tabs, template start, offering dates',async()=>{
    const h=harness();
    h.set('lesson-templates',[
      {id:'builtin',title:'기본 계획',subject:'과학',grade_band:'3~4',overview:'기본',is_builtin:true,has_flow:false},
      {id:'plan1',title:'물의 상태',subject:'과학',grade_band:'3~4',overview:'관찰 수업',unit_count:1,session_count:1,has_course:true,revision:2}]);
    h.set('course-offerings',{offerings:[
      {id:'co1',class_id:'c1',title:'물의 상태',status:'published',published_at:iso,units:[],template_revision:2,errors:[],
       starts_at:'2026-11-24T00:00:00+00:00',due_at:'2026-11-28T07:00:00+00:00'},
      {id:'co2',class_id:'c1',title:'날짜 없는 수업',status:'published',published_at:iso,units:[],template_revision:1,errors:[],starts_at:null,due_at:null}]});
    h.set('lesson-template-clone',{id:'copy',status:'cloned'});
    h.set('lesson-template-detail',{title:'기본 계획',sessions:[],ai_promise:{}});
    const tabState=()=>Object.fromEntries(h.nodes('button').filter(b=>b.role==='tab').map(b=>[b.textContent,b['aria-selected']]));
    // 1. three tabs, first is selected
    await h.run('coursesView(mount)');
    assert.deepEqual(tabState(),{'내 수업':'true','템플릿에서 시작':'false','학급 공개 현황':'false'});
    // The tab row and its content area sit directly under the screen, not inside the title card.
    const rowNode=h.nodes('div').find(n=>String(n.className||'').split(' ').includes('teacher-tabs-row'));
    const panelNode=h.nodes('div').find(n=>String(n.className||'').split(' ').includes('teacher-tabpanel'));
    assert.ok(rowNode&&panelNode);assert.equal(rowNode.parentElement,h.mount);assert.equal(panelNode.parentElement,h.mount);
    assert.ok(String(panelNode.className).split(' ').includes('workspace-content'));
    assert.ok(h.nodes('button').some(b=>b.textContent==='수업 만들기'));
    assert.equal(h.nodes('button').some(b=>b.textContent==='템플릿 복제하여 사용'),false);
    // 2. openCourseTab opens a tab once, the next draw is back on '내 수업'
    await h.run("openCourseTab('offerings')");
    assert.equal(h.renders.at(-1),'courses');
    h.mount.replaceChildren();await h.run('coursesView(mount)');
    assert.equal(tabState()['학급 공개 현황'],'true');
    // 5. dates are shown only where the offering has them
    assert.match(h.mount.textContent,/시작 .*· 마감 /);
    assert.equal(h.nodes('p').filter(p=>/^시작 |^마감 /.test(p.textContent)).length,1);
    h.mount.replaceChildren();await h.run('coursesView(mount)');
    assert.equal(tabState()['내 수업'],'true');
    // clicking a tab asks for it and redraws
    h.run("render=async function(view){captureRender(view)}");
    await h.click('템플릿에서 시작');
    assert.equal(h.renders.at(-1),'courses');
    h.mount.replaceChildren();await h.run('coursesView(mount)');
    assert.equal(tabState()['템플릿에서 시작'],'true');
    assert.match(h.mount.textContent,/복제하면 차시 계획이 단원·차시로 옮겨집니다/);
    assert.equal(h.nodes('button').some(b=>b.textContent==='수업 흐름 저장·재실행'),false);
    assert.doesNotMatch(h.mount.textContent,/기본 템플릿은 복제한 뒤/);
    // 6. cloning goes to '내 수업'
    await h.click('템플릿 복제하여 사용');
    assert.equal(h.calls.filter(c=>c.action==='lesson-template-clone').length,1);
    assert.equal(h.renders.at(-1),'courses');
    h.mount.replaceChildren();await h.run('coursesView(mount)');
    assert.equal(tabState()['내 수업'],'true');
    assert.match(h.run("$('notice').textContent"),/내 수업.에서 단원·차시를 이어서 구성/);
    // 3. the old screen name 'templates' opens the 템플릿에서 시작 tab (render of essay.js, here with a stub for the heavy parts)
    assert.equal(h.run("typeof requestCourseTab"),'function');
    // The real render() head: online (coursesView exists) 'templates' becomes 'courses' with the templates tab requested.
    const essaySource=fs.readFileSync(path.join(root,'학생용_프로그램/essay.js'),'utf8').split(String.fromCharCode(13,10)).join(String.fromCharCode(10));
    const head=essaySource.slice(essaySource.indexOf('async function render(view=currentView) {'));
    const renderHead=head.slice(0,head.indexOf('renderPrimaryNav();')+'renderPrimaryNav();'.length)+String.fromCharCode(10)+'}';
    const probe=online=>{
      const seen={tab:null,context:null,current:null};
      const sandbox=vm.createContext({role:'teacher',currentView:'dashboard',teacherReadinessAt:Date.now(),
        leaveCurrentView:async()=>{},loadTeacherReadiness(){},renderPrimaryNav(){},
        setNavContextForView(view){seen.context=view;},
        ...(online?{coursesView(){},requestCourseTab(tab){seen.tab=tab;}}:{})});
      vm.runInContext(renderHead+String.fromCharCode(10)+'this.renderProbe=render;',sandbox);
      return sandbox.renderProbe('templates').then(()=>{seen.current=sandbox.currentView;return seen;});
    };
    assert.deepEqual(await probe(true),{tab:'templates',context:'courses',current:'courses'});
    assert.deepEqual(await probe(false),{tab:null,context:'templates',current:'templates'});
    assert.deepEqual(h.failures,[]);
  });
  await test('points: teacher awards/decides/reverses and student sees only own balance and ledger',async()=> {
    const h=harness();
    const view=h.run("$('workspace')");
    const wnodes=selector=>view.querySelectorAll(selector);
    const wbutton=label=>{const node=wnodes('button').find(item=>item.textContent===label);assert.ok(node,'Missing button '+label);return node;};
    const wclick=async label=>{await wbutton(label).click();await tick();};
    h.set('class-points-state',()=>({role:'teacher',class_id:'c1',class_name:'학급',
      settings:{enabled:true,notice:'긍정 행동을 기록합니다.'},
      behaviors:[{id:'b1',label:'끝까지 참여함',points:3,active:true}],
      rewards:[{id:'r1',title:'모둠 자리 고르기',description:'작은 학급 선택',cost:2,per_student_limit:1,stock:3,stock_used:1,stock_remaining:2,active:true}],
      accounts:[{student_id:'s1',name:'학생 <img src=x onerror=bad()>',number:'01',balance:3,held:2,total_awarded:5,total_spent:0}],
      requests:[{id:'q1',student_id:'s1',student_name:'학생',student_number:'01',reward_id:'r1',reward_title:'모둠 자리 고르기',cost:2,status:'pending',requested_at:iso,note:''}],
      entries:[]}));
    h.set('class-points-ledger',()=>({entries:[{id:'e1',class_id:'c1',student_id:'s1',kind:'award',points:3,balance_after:3,behavior_label:'끝까지 참여함',reward_title:'',reason:'합성 적립',created_at:iso,reversed:false}]}));
    await h.run("openUtilityPanel('points','수업하기','우리 반 상점')");await tick();
    assert.match(view.textContent,/끝까지 참여함/);
    assert.match(view.textContent,/모둠 자리 고르기/);
    assert.match(view.textContent,/사용 가능 3점/);
    assert.match(view.textContent,/교사 확인 대기/);
    assert.equal(wnodes('img').length,0,'student names and labels must stay text');

    let decided=null;
    h.set('class-points-decide',({data})=>{decided=data;return {status:'approve',request:{id:'q1',status:'approved'},account:{balance:3,held:0}};});
    wnodes('input').find(input=>input['aria-label']==='신청 처리 메모').value='확인 완료';
    await wclick('승인');
    assert.equal(decided.request_id,'q1');assert.equal(decided.decision,'approve');
    assert.equal(decided.class_id,'c1');assert.equal(decided.note,'확인 완료');
    assert.match(h.run("$('notice').textContent"),/교환을 승인/);

    const before=h.calls.filter(call=>call.action==='class-points-award').length;
    await wclick('선택한 학생에게 적립');
    assert.equal(h.calls.filter(call=>call.action==='class-points-award').length,before);
    assert.ok(h.failures.some(message=>/학생을 선택/.test(message)),'empty selection must be rejected');
    h.failures.length=0;

    const pick=wnodes('input').find(input=>String(input['aria-label']||'').includes('01번 학생'));
    assert.ok(pick,'student checkbox');pick.checked=true;
    let awarded=null;
    h.set('class-points-award',({data})=>{awarded=data;return {status:'awarded',duplicate:false,points:3,entries:[],accounts:[]};});
    await wclick('선택한 학생에게 적립');
    assert.deepEqual(awarded.student_ids,['s1']);assert.equal(awarded.behavior_id,'b1');
    assert.equal(awarded.class_id,'c1');assert.match(awarded.request_id,/^[a-z0-9]{8,64}$/);
    assert.match(h.run("$('notice').textContent"),/포인트를 적립/);

    let reversed=null;
    h.set('class-points-reverse',({data})=>{reversed=data;return {status:'reversed',entry:{id:'e1',reversed:true},account:{balance:0}};});
    await wclick('적립 정정');
    assert.equal(reversed.entry_id,'e1');assert.equal(reversed.reason,'검토 메모');
    assert.deepEqual(h.failures,[]);

    assert.match(view.textContent,/포인트 계정·적립\/신청 기록만 지웁니다/);
    assert.match(view.textContent,/보관은 기록을 유지하므로/);
    let resetPoints=null;
    h.set('class-points-reset',({data})=>{resetPoints=data;return {status:'deleted',class_id:'c1',counts:{accounts:1,entries:1,requests:1},message:'학생 포인트 계정·원장·교환 신청을 삭제했습니다. 행동 목록·보상·상점 설정은 유지됩니다.'};});
    await wclick('학생 포인트 기록 정리');
    assert.equal(resetPoints.class_id,'c1');assert.equal(resetPoints.confirmed,true);
    assert.match(h.run("$('notice').textContent"),/행동 목록·보상·상점 설정은 유지/);

    const student=harness('student');
    const studentView=student.run("$('workspace')");
    student.run('classes=[]');student.set('memberships',[{id:'c1',name:'학급'}]);
    const snodes=selector=>studentView.querySelectorAll(selector);
    const sbutton=label=>{const node=snodes('button').find(item=>item.textContent===label);assert.ok(node,'Missing student button '+label);return node;};
    const sclick=async label=>{await sbutton(label).click();await tick();};
    student.set('class-points-state',{role:'student',class_id:'c1',class_name:'학급',
      settings:{enabled:true,notice:'긍정 행동을 기록합니다.'},
      account:{student_id:'s1',name:'나',number:'01',balance:4,held:2,total_awarded:6},
      rewards:[{id:'r1',title:'모둠 자리 고르기',description:'작은 학급 선택',cost:2,per_student_limit:1,stock:3,stock_used:0,stock_remaining:3,active:true,used_count:0}],
      requests:[{id:'q1',student_id:'s1',reward_id:'r1',reward_title:'모둠 자리 고르기',cost:2,status:'pending',requested_at:iso,note:''}],
      entries:[]});
    student.set('class-points-ledger',()=>({entries:[{id:'e1',class_id:'c1',student_id:'s1',kind:'award',points:4,balance_after:4,behavior_label:'끝까지 참여함',created_at:iso,reversed:false}]}));
    await student.run("openUtilityPanel('points','내 기록·설정','내 포인트')");await tick();
    assert.match(studentView.textContent,/사용 가능\s*4점/);
    assert.match(studentView.textContent,/신청 보류\s*2점/);
    assert.match(studentView.textContent,/누적 적립\s*6점/);
    assert.match(studentView.textContent,/다른 학생의 포인트나 순위는 보이지 않습니다/);
    assert.doesNotMatch(studentView.textContent,/학급 전체|전체 순위/);
    assert.equal(snodes('img').length,0);
    assert.equal(snodes('button').filter(node=>node.textContent==='적립 정정').length,0,'students must not see teacher correction controls');
    assert.equal(snodes('button').filter(node=>node.textContent==='학생 포인트 기록 정리').length,0,'students must not see cleanup controls');

    let redeemed=null;
    student.set('class-points-redeem',({data})=>{redeemed=data;return {status:'requested',request:{id:'q2',status:'pending'},account:{balance:2,held:4}};});
    await sclick('교환 신청');
    assert.equal(redeemed.class_id,'c1');assert.equal(redeemed.reward_id,'r1');
    assert.match(redeemed.request_id,/^[a-z0-9]{8,64}$/);
    assert.match(student.run("$('notice').textContent"),/교환을 신청/);

    let cancelled=null;
    student.set('class-points-cancel',({data})=>{cancelled=data;return {status:'cancelled',request:{id:'q1',status:'cancelled'},account:{balance:6,held:0}};});
    await sclick('신청 취소·환급');
    assert.equal(cancelled.request_id,'q1');assert.equal(cancelled.class_id,'c1');
    assert.match(student.run("$('notice').textContent"),/신청을 취소/);
    assert.deepEqual(student.failures,[]);
  });
  await test('seating: manual plan, random fill, groups, restore and own-seat-only student view',async()=> {
    const h=harness();
    const view=h.run("$('workspace')");
    const wnodes=selector=>view.querySelectorAll(selector);
    const wbutton=label=>{const node=wnodes('button').find(item=>item.textContent===label);assert.ok(node,'Missing button '+label);return node;};
    const wclick=async label=>{await wbutton(label).click();await tick();};
    const teacherState=()=>({role:'teacher',class_id:'c1',class_name:'학급',revision:2,randomized:false,
      layout:{rows:3,cols:3,blocked:['3-3']},
      assignments:[{student_id:'s1',name:'합성 학생 1',number:'01',row:1,col:1},
                   {student_id:'s2',name:'합성 학생 2',number:'02',row:1,col:2}],
      groups:[{id:'g1',name:'1모둠',student_ids:['s1','s2'],members:[{student_id:'s1',name:'합성 학생 1',number:'01'}]}],
      roster:[{student_id:'s1',name:'합성 학생 1',number:'01',row:1,col:1,group_id:'g1'},
              {student_id:'s2',name:'합성 학생 2',number:'02',row:1,col:2,group_id:'g1'},
              {student_id:'s3',name:'합성 학생 3',number:'03',row:null,col:null,group_id:null}],
      history:[{revision:1,saved_at:iso,saved_by_name:'교사',randomized:false,assignment_count:2,group_count:1}],
      updated_at:iso});
    h.set('seating-state',()=>clone(teacherState()));
    await h.run("openUtilityPanel('seating','수업하기','자리 배치')");await tick();
    assert.match(view.textContent,/1모둠/);
    assert.match(view.textContent,/3행 3열/);
    assert.match(view.textContent,/빈 좌석/);
    assert.match(view.textContent,/성격·친밀도·건강·성적 메모는 입력받지 않으며/);
    assert.match(view.textContent,/학생마다 좌석과 모둠을 직접 고릅니다/);
    assert.doesNotMatch(view.textContent,/무작위로 빈자리를 채웠습니다/);
    assert.equal(wnodes('img').length,0,'student names and group names must stay text');

    await wclick('빈자리 무작위 채우기');
    assert.match(h.run("$('notice').textContent"),/무작위로 빈자리를 채웠습니다/);
    assert.match(view.textContent,/무작위 빈자리 채우기를 포함한 배치입니다/);
    assert.match(view.textContent,/추천이나 판단이 아니/);

    const groupName=wnodes('input').find(input=>input['aria-label']==='새 모둠 이름');
    assert.ok(groupName,'new group name field');groupName.value='2모둠';
    await wclick('모둠 추가');
    assert.match(view.textContent,/2모둠/);
    const thirdGroup=wnodes('select').find(select=>String(select['aria-label']||'').includes('03번 합성 학생 3 모둠'));
    assert.ok(thirdGroup,'third student group select');
    const secondGroup=thirdGroup.children.find(option=>option.textContent==='2모둠');
    assert.ok(secondGroup,'2모둠 option');thirdGroup.value=secondGroup.value;
    await thirdGroup.onchange();await tick();
    assert.match(view.textContent,/03번 합성 학생 3/);

    let saved=null;
    h.set('seating-save',({data})=>{saved=data;return {status:'saved',revision:3,randomized:true,state:clone(teacherState())};});
    await wclick('좌석표 저장');
    assert.equal(saved.class_id,'c1');
    assert.equal(saved.expected_revision,2);
    assert.equal(saved.assignments.length,3);
    assert.equal(saved.randomized,true);
    assert.deepEqual(saved.layout,{rows:3,cols:3,blocked:['3-3']});
    const added=saved.groups.find(group=>group.name==='2모둠');
    assert.ok(added&&added.student_ids.includes('s3'));
    assert.match(h.run("$('notice').textContent"),/좌석표와 모둠을 저장/);

    let restored=null;
    h.set('seating-restore',({data})=>{restored=data;return {status:'restored',revision:3,source_revision:1,state:clone(teacherState())};});
    await wclick('이 배치로 복원');
    assert.deepEqual(restored,{class_id:'c1',expected_revision:2,revision:1});
    assert.match(h.run("$('notice').textContent"),/이전 배치로 복원/);
    assert.deepEqual(h.failures,[]);

    assert.match(view.textContent,/좌석·모둠·변경 이력만 지웁니다/);
    assert.match(view.textContent,/보관은 기록을 유지하므로/);
    let resetSeating=null;
    h.set('seating-reset',({data})=>{resetSeating=data;return {status:'deleted',class_id:'c1',counts:{plans:1},message:'이 학급의 좌석표·모둠·변경 이력을 삭제했습니다.'};});
    await wclick('좌석표 기록 정리');
    assert.equal(resetSeating.class_id,'c1');assert.equal(resetSeating.confirmed,true);
    assert.match(h.run("$('notice').textContent"),/좌석표·모둠·변경 이력/);

    const student=harness('student');
    const studentView=student.run("$('workspace')");
    student.run('classes=[]');student.set('memberships',[{id:'c1',name:'학급'}]);
    const snodes=selector=>studentView.querySelectorAll(selector);
    student.set('seating-state',{role:'student',class_id:'c1',class_name:'학급',
      seat:{row:3,col:2},group:{id:'g1',name:'1모둠'},randomized:true,updated_at:iso});
    await student.run("openUtilityPanel('seating','내 기록·설정','내 자리')");await tick();
    assert.match(studentView.textContent,/3행 2열/);
    assert.match(studentView.textContent,/1모둠/);
    assert.match(studentView.textContent,/다른 학생의 자리나 모둠은 보이지 않습니다/);
    assert.match(studentView.textContent,/무작위/);
    assert.doesNotMatch(studentView.textContent,/합성 학생 1|합성 학생 2|합성 학생 3/);
    assert.equal(snodes('button').filter(node=>/좌석표 저장|모둠 추가|이 배치로 복원|빈자리 무작위|좌석표 기록 정리/.test(node.textContent)).length,0);
    assert.equal(snodes('img').length,0);
    assert.deepEqual(student.failures,[]);
  });
  await test('wellbeing: teacher/support controls, manual flag, case, guardian summary and student privacy',async()=> {
    const h=harness();
    const view=h.run("$('workspace')");
    const wnodes=selector=>view.querySelectorAll(selector);
    const wbutton=label=>{const node=wnodes('button').find(item=>item.textContent===label);assert.ok(node,'Missing button '+label);return node;};
    const wclick=async label=>{await wbutton(label).click();await tick();};
    const wfield=name=>{const node=wnodes('[name="'+name+'"]').at(-1);assert.ok(node,'Missing field '+name);return node;};
    const retention={semester_end:'2026-12-31',expires_on:'2027-01-30',retention_days:30,revision:1,expired:false};
    const teacherState=()=>({role:'owner',class_id:'c1',class_name:'합성 학급',can_manage:true,
      retention:clone(retention),attention_count:1,open_case_count:1,
      students:[{student_id:'s1',name:'합성 학생 1',number:'01',
                 latest:{date:'2026-10-28',emotion:'tired',emotion_label:'지쳐요',needs_attention:true},
                 case:{status:'open',status_label:'지원 중',follow_up_date:'2026-11-04'}},
                {student_id:'s2',name:'합성 학생 2',number:'02',latest:null,case:null}],
      grants:[{teacher_id:'t2',name:'지원 담당 교사',login:'support@example.test',expires_at:null}],
      notice:'교사가 직접 확인이 필요하다고 표시한 기록만 모읍니다. 자동 감지·위험 점수·진단은 만들지 않습니다.'});
    const detailState={role:'owner',class_id:'c1',
      student:{student_id:'s1',name:'합성 학생 1',number:'01',active_member:true},
      checkins:[{id:'c1__s1__2026-10-28',date:'2026-10-28',emotion:'tired',emotion_label:'지쳐요',
                 memo:'오늘은 조금 지쳤어요',needs_attention:false,attention_note:'',updated_at:iso}],
      case:{id:'c1__s1',status:'open',status_label:'지원 중',support_type:'monitoring',
            support_type_label:'관찰·지속 확인',summary:'쉬는 시간에 대화를 나눔',next_step:'다음 주 확인',
            follow_up_date:'',revision:1,updated_at:iso},
      retention:clone(retention),notice:'확인 필요 표시는 교사가 직접 남기는 참고 표시입니다. 자동 위험 감지나 진단이 아닙니다.'};
    h.set('wellbeing-classes',{classes:[{class_id:'c1',name:'합성 학급',role:'owner'}]});
    h.set('wellbeing-state',()=>clone(teacherState()));
    h.set('wellbeing-student',()=>clone(detailState));
    // The UI harness derives the mock action from the last URL path segment.
    h.set('links',[{id:'link1',student_id:'s1',student_name:'합성 학생 1',
      guardian_name:'합성 보호자',status:'active'}]);
    h.set('wellbeing-summaries',[]);
    await h.run("openUtilityPanel('wellbeing','수업하기','마음 체크인·지원')");await tick();
    assert.match(view.textContent,/합성 학급/);
    assert.match(view.textContent,/확인 필요/);
    assert.match(view.textContent,/지원 중/);
    assert.match(view.textContent,/보관 만료일: 2027-01-30/);
    assert.match(view.textContent,/첫 웰빙 접속 때/);
    assert.match(view.textContent,/지원 담당자 허용/);
    assert.match(view.textContent,/보호자 마음 지원 요약/);
    assert.match(view.textContent,/감정 체크인 원문·메모·지원 기록은 자동으로 포함되지 않습니다/);
    assert.equal(wnodes('img').length,0);

    let published=null;
    h.set('wellbeing-summary',({data})=>{published=data;return {status:'published',summary_id:'sum1'};});
    const ack=wnodes('input').find(input=>input.type==='checkbox');
    assert.ok(ack,'teacher-authored acknowledgement checkbox');ack.checked=true;
    wfield('wb-guardian-summary').value='가정에서 함께 이야기할 지원 내용입니다.';
    await wclick('보호자에게 요약 공유');
    assert.equal(published.class_id,'c1');
    assert.equal(published.student_id,'s1');
    assert.equal(published.guardian_link_id,'link1');
    assert.equal(published.summary,'가정에서 함께 이야기할 지원 내용입니다.');
    assert.equal(published.confirmed,true);

    let granted=null;
    h.set('wellbeing-grant-save',({data})=>{granted=data;return {status:'added',teacher_id:'t2',revision:2,grants:[]};});
    wfield('wb-grant-login').value='support@example.test';
    await wclick('지원 담당자로 허용');
    assert.deepEqual(granted,{class_id:'c1',action:'add',login:'support@example.test'});
    await wclick('허용 취소');
    assert.deepEqual(granted,{class_id:'c1',action:'revoke',teacher_id:'t2'});

    await wclick('자세히');
    assert.match(view.textContent,/오늘은 조금 지쳤어요/);
    assert.equal(wfield('wb-case-summary').value,'쉬는 시간에 대화를 나눔');
    let savedCase=null;
    h.set('wellbeing-case-save',({data})=>{savedCase=data;return {status:'saved',case:{revision:2}};});
    wfield('wb-case-summary').value='쉬는 시간에 대화를 나눔';
    await wclick('지원 기록 저장');
    assert.equal(savedCase.student_id,'s1');
    assert.equal(savedCase.expected_revision,1);
    assert.equal(savedCase.summary,'쉬는 시간에 대화를 나눔');
    assert.doesNotMatch(JSON.stringify(savedCase),/diagnosis|risk_score/);

    // Saving a flag refreshes the class view, so reopen the detail first.
    await wclick('자세히');
    let flagged=null;
    h.set('wellbeing-flag',({data})=>{flagged=data;return {status:'saved',checkin:{needs_attention:true}};});
    const flagBox=wnodes('input').filter(input=>input.type==='checkbox').at(-1);
    assert.ok(flagBox,'manual confirm-needed checkbox');flagBox.checked=true;
    await wclick('표시 저장');
    assert.equal(flagged.checkin_id,'c1__s1__2026-10-28');
    assert.equal(flagged.needs_attention,true);
    assert.equal(flagged.class_id,'c1');
    assert.deepEqual(h.failures,[]);

    const support=harness();
    const supportView=support.run("$('workspace')");
    support.set('wellbeing-classes',{classes:[{class_id:'c1',name:'합성 학급',role:'support'}]});
    support.set('wellbeing-state',{role:'support',class_id:'c1',class_name:'합성 학급',can_manage:false,
      retention:clone(retention),attention_count:0,open_case_count:0,
      students:[{student_id:'s1',name:'합성 학생 1',number:'01',
                 latest:{date:'2026-10-28',emotion:'tired',emotion_label:'지쳐요',needs_attention:false},case:null}],
      notice:'교사가 직접 확인이 필요하다고 표시한 기록만 모읍니다.'});
    await support.run("openUtilityPanel('wellbeing','수업하기','마음 체크인·지원')");await tick();
    assert.match(supportView.textContent,/지원 담당자 권한으로 보고 있습니다/);
    assert.match(supportView.textContent,/성적·과제·포인트 자료는 포함되지 않습니다/);
    assert.equal(supportView.querySelectorAll('button').filter(node=>/지원 담당자로 허용|학급 기록 즉시 삭제/.test(node.textContent)).length,0);
    assert.deepEqual(support.failures,[]);

    const student=harness('student');
    const studentView=student.run("$('workspace')");
    student.run('classes=[]');student.set('memberships',[{id:'c1',name:'학급'}]);
    const snodes=selector=>studentView.querySelectorAll(selector);
    student.set('wellbeing-state',{role:'student',class_id:'c1',class_name:'합성 학급',
      today:{id:'c1__s1__2026-10-28',date:'2026-10-28',emotion:'okay',emotion_label:'괜찮아요',memo:'오늘은 괜찮아요'},
      history:[{date:'2026-10-28',emotion:'okay',emotion_label:'괜찮아요',memo:'오늘은 괜찮아요'}],
      retention:clone(retention),can_checkin:true,
      notice:'오늘의 마음은 선생님과 학교에서 허용한 지원 담당자만 볼 수 있습니다.'});
    let savedCheckin=null;
    student.set('wellbeing-checkin-save',({data})=>{savedCheckin=data;return {status:'saved',state:{}};});
    await student.run("openUtilityPanel('wellbeing-checkin','내 기록·설정','마음 체크인')");await tick();
    assert.match(studentView.textContent,/오늘의 마음/);
    assert.match(studentView.textContent,/오늘은 괜찮아요/);
    assert.match(studentView.textContent,/보관 안내/);
    assert.match(studentView.textContent,/첫 웰빙 접속 때 삭제/);
    assert.match(studentView.textContent,/필수 학습·평가·포인트에 영향을 주지 않습니다/);
    assert.equal(snodes('input').filter(input=>input.type==='radio').length,4);
    assert.equal(studentView.querySelectorAll('textarea')[0].maxLength,'200');
    assert.doesNotMatch(studentView.textContent,/지원 담당자로 허용|보호자에게 요약 공유|합성 학생 2|확인 메모/);
    await student.run("$('notice').textContent=''");
    await student.run("(function(){const b=[...$('workspace').querySelectorAll('button')].find(n=>n.textContent==='오늘 체크인 수정');return b.click();})()");await tick();
    assert.equal(savedCheckin.class_id,'c1');
    assert.equal(savedCheckin.emotion,'okay');
    assert.equal(savedCheckin.memo,'오늘은 괜찮아요');
    assert.deepEqual(student.failures,[]);
  });
  await test('B17: teacher selects a portfolio work and student can submit a moderated comment',async()=>{
    const h=harness(), view=h.run("$('workspace')"), body=h.context.document.body;
    h.set('showcase-exhibitions',[{id:'e1',title:'봄 전시',description:'',starts_on:null,ends_on:null,month_label:'',theme:'green',status:'open',item_count:0,has_cover:false}]);
    h.set('showcase-items',({params})=>{assert.equal(params.exhibition_id,'e1');return [];});
    h.set('portfolio',{version_trajectories:[{item_id:'v1',assignment_title:'관찰 작품',version:1,excerpt:'학생의 작품'}]});
    h.set('showcase-source-preview',({params})=>{assert.equal(params.student_id,'s1');assert.equal(params.version_id,'v1');return {title:'관찰 작품',content_text:'학생의 작품 원문',source_digest:'digest1'};});
    let saved=null;
    h.set('showcase-item-save',({data})=>{saved=data;return {id:'work1',status:'draft'};});
    await h.run("openUtilityPanel('class-showcase','수업하기','학급 작품 전시실')");await tick();
    const findButton=(root,label)=>{const b=root.querySelectorAll('button').find(n=>n.textContent===label);assert.ok(b,'Missing '+label);return b;};
    await findButton(view,'들어가기').click();await tick();   // the wheel is not loaded in this harness: the plain list is used
    await findButton(view,'작품 걸기').click();await tick();
    const student=body.querySelector('[name="showcaseStudent"]'),work=body.querySelector('[name="showcaseWork"]');
    assert.ok(student && work);student.value='s1';student.onchange();
    await findButton(body,'학생 작품 불러오기').click();await tick();
    work.value='v1';await work.onchange();
    assert.match(body.textContent,/학생의 작품 원문/);
    await findButton(body,'저장').click();await tick();
    assert.equal(saved.class_id,'c1');assert.equal(saved.exhibition_id,'e1');assert.equal(saved.student_id,'s1');assert.equal(saved.source_version_id,'v1');
    assert.equal(saved.source_digest,'digest1');
    assert.ok(!Object.hasOwn(saved,'content_text'));assert.deepEqual(h.failures,[]);

    const s=harness('student'), sv=s.run("$('workspace')"), sb=s.context.document.body;
    s.run('classes=[]');s.set('memberships',[{id:'c1',name:'합성 학급'}]);
    s.set('showcase-exhibitions',[{id:'e1',title:'봄 전시',description:'',month_label:'',theme:'green',status:'open',item_count:1,has_cover:false}]);
    s.set('showcase-items',[{id:'work1',title:'관찰 작품',student_name:'학생',content_preview:'작품',media_kinds:[]}]);
    s.set('showcase-item-detail',{id:'work1',title:'관찰 작품',student_name:'학생',content_text:'작품 원문',comments:[],exhibition_status:'open'});
    let comment=null;s.set('showcase-comment-submit',({data})=>{comment=data;return {id:'comment1',status:'pending',message:'확인 후 게시'};});
    await s.run("openUtilityPanel('class-showcase','내 기록·설정','전시실')");await tick();
    await findButton(sv,'들어가기').click();await tick();
    await sv.querySelectorAll('button').find(n=>/^관찰 작품/.test(n.textContent)).click();await tick();
    const textarea=sv.querySelector('textarea');assert.ok(textarea);textarea.value='멋진 관찰이에요';
    await findButton(sv,'댓글 등록').click();await tick();
    assert.equal(comment.class_id,'c1');assert.equal(comment.showcase_id,'work1');assert.equal(comment.content,'멋진 관찰이에요');
    assert.deepEqual(s.failures,[]);
  });
  await test('B19: teacher selects a class assignment; student opens it and sends a supported help request',async()=>{
    const h=harness(), view=h.run("$('workspace')");
    h.run('assignments=[{id:"a1",class_id:"c1",status:"published",student_id:null,problem_title:"관찰 과제"}]');
    h.set('focus-session-state',{active:false});let started=null;
    h.set('focus-session-start',({data})=>{started=data;return {active:true};});
    await h.run("openUtilityPanel('class-focus','수업하기','집중 모드')");await tick();
    {const btn=label=>view.querySelectorAll('button').find(n=>n.textContent===label);
     assert.equal(btn('수업 집중 모드 시작').hidden,false);assert.equal(btn('수업 집중 모드 종료').hidden,true);
     assert.equal(view.querySelector('[name="focusAssignment"]').disabled,false);}
    const assignment=view.querySelector('[name="focusAssignment"]');assert.ok(assignment);assignment.value='a1';
    const start=view.querySelectorAll('button').find(n=>n.textContent==='수업 집중 모드 시작');assert.ok(start);
    await start.click();await tick();assert.equal(started.activity_type,'assignment');assert.equal(started.activity_id,'a1');
    assert.equal(started.class_id,'c1');assert.deepEqual(h.failures,[]);

    const s=harness('student'), sv=s.run("$('workspace')");s.run('classes=[]');
    s.set('memberships',[{id:'c1',name:'합성 학급'}]);
    s.set('focus-session-state',{active:true,activity_type:'assignment',activity_id:'a1',activity_title:'관찰 과제'});
    let help=null;s.set('help-request',({data})=>{help=data;return {message:'요청을 보냈어요'};});
    s.run('studentAnswer=async function(parent,id){window.openedAssignment=id;};');
    await s.run("openUtilityPanel('class-focus','내 기록·설정','집중 모드')");await tick();
    const b=label=>{const node=sv.querySelectorAll('button').find(n=>n.textContent===label);assert.ok(node,'Missing '+label);return node;};
    await b('선생님께 도움 요청').click();await tick();
    assert.deepEqual(help,{class_id:'c1',context_type:'assignment',context_id:'a1'});
    await b('지금 과제 열기').click();await tick();assert.equal(s.context.openedAssignment,'a1');
    assert.deepEqual(s.failures,[]);
  });
  await test('UTILSHELL: a utility screen opened from the dashboard turns on teacher-app-view; dashboard and students are unaffected',async()=>{
    const h=harness(), body=h.context.document.body;
    h.set('focus-session-state',{active:false});
    body.classList.add('dashboard-view');   // the dashboard cleanup normally removes this before the utility screen mounts
    h.run("cleanup=()=>document.body.classList.remove('dashboard-view')");
    await h.run("openUtilityPanel('class-focus','수업하기','집중 모드')");await tick();
    assert.equal(body.classList.contains('teacher-app-view'),true);
    assert.equal(body.classList.contains('dashboard-view'),false);
    assert.equal(body.classList.contains('teacher-work-view'),false);
    body.classList.add('teacher-work-view');
    await h.run("openUtilityPanel('class-focus','수업하기','집중 모드')");await tick();
    assert.equal(body.classList.contains('teacher-work-view'),false);
    {   // the harness stubs render(); load the real one from essay.js for this step
      const src=fs.readFileSync(path.join(root,'학생용_프로그램/essay.js'),'utf8').replace(/\r\n/g,'\n');
      const start=src.indexOf('async function render(view=currentView)'),end=src.indexOf('// First screen after teacher login');
      assert.ok(start>0&&end>start);
      h.run('var realRender='+src.slice(start,end).replace('async function render(','async function(')+';');
      body.classList.add('dashboard-view');
      await h.run("realRender('dashboard')");await tick();
    }
    assert.equal(body.classList.contains('teacher-app-view'),false);
    const s=harness('student'), sb=s.context.document.body;
    s.run('classes=[]');s.set('memberships',[{id:'c1',name:'합성 학급'}]);
    s.set('focus-session-state',{active:false});
    await s.run("openUtilityPanel('class-focus','내 기록·설정','집중 모드')");await tick();
    assert.equal(sb.classList.contains('teacher-app-view'),false);
    // the real dashboard asks for data this harness does not mock; only those errors are expected
    assert.deepEqual(h.failures.filter(m=>!/^UNMOCKED ACTION/.test(m)),[]);assert.deepEqual(s.failures,[]);
  });
  await test('Y1-5: focus mode shows only the start button, or only the end button with locked settings',async()=>{
    const h=harness(), view=h.run("$('workspace')");
    h.set('focus-session-state',{active:true,activity_type:'custom',activity_title:'조용히 읽기',instruction_note:'25분간 읽어요'});
    await h.run("openUtilityPanel('class-focus','수업하기','집중 모드')");await tick();
    const btn=(root,label)=>{const n=root.querySelectorAll('button').find(x=>x.textContent===label);assert.ok(n,'Missing '+label);return n;};
    assert.equal(btn(view,'수업 집중 모드 시작').hidden,true);
    assert.equal(btn(view,'수업 집중 모드 종료').hidden,false);
    for(const name of ['focusType','focusAssignment','focusTitle'])assert.equal(view.querySelector(`[name="${name}"]`).disabled,true,name);
    assert.equal(view.querySelectorAll('textarea')[0].disabled,true);
    assert.equal(view.querySelectorAll('input').find(n=>n.type==='number').disabled,true);
    const idle=harness(), iv=idle.run("$('workspace')");
    idle.set('focus-session-state',{active:false});
    await idle.run("openUtilityPanel('class-focus','수업하기','집중 모드')");await tick();
    assert.equal(btn(iv,'수업 집중 모드 시작').hidden,false);
    assert.equal(btn(iv,'수업 집중 모드 종료').hidden,true);
    assert.equal(iv.querySelector('[name="focusType"]').disabled,false);
    assert.deepEqual(h.failures,[]);assert.deepEqual(idle.failures,[]);
  });
  await test('FORMHINT: focus mode hints under the empty field instead of an alert, and pre-selects a lone assignment',async()=>{
    const h=harness('teacher',{hints:true}), view=h.run("$('workspace')");
    h.run('assignments=[{id:"a1",class_id:"c1",status:"published",student_id:null,problem_title:"관찰 과제"}]');
    h.set('focus-session-state',{active:false});let started=null;
    h.set('focus-session-start',({data})=>{started=data;return {active:true};});
    await h.run("openUtilityPanel('class-focus','수업하기','집중 모드')");await tick();
    const startBtn=()=>view.querySelectorAll('button').find(n=>n.textContent==='수업 집중 모드 시작');
    assert.equal(view.querySelector('[name="focusAssignment"]').value,'a1','one assignment is pre-selected');
    await startBtn().click();await tick();
    assert.equal(started.activity_id,'a1');assert.deepEqual(h.alerts,[]);

    const two=harness('teacher',{hints:true}), tv=two.run("$('workspace')");
    two.run('assignments=[{id:"a1",class_id:"c1",status:"published",student_id:null,problem_title:"하나"},{id:"a2",class_id:"c1",status:"published",student_id:null,problem_title:"둘"}]');
    two.set('focus-session-state',{active:false});two.set('focus-session-start',{active:true});
    await two.run("openUtilityPanel('class-focus','수업하기','집중 모드')");await tick();
    const select=tv.querySelector('[name="focusAssignment"]');assert.equal(select.value,'','two assignments: nothing pre-selected');
    await tv.querySelectorAll('button').find(n=>n.textContent==='수업 집중 모드 시작').click();await tick();
    assert.equal(two.calls.some(c=>c.action==='focus-session-start'),false,'no start call');
    assert.deepEqual(two.alerts,[]);assert.deepEqual(two.failures,[]);
    const hint=tv.querySelector('p.app-field-error');assert.ok(hint);assert.equal(hint.textContent,'과제를 선택해 주세요.');
    assert.equal(hint.role,'alert');assert.equal(select['aria-invalid'],'true');assert.equal(select.focusCount,1);
    assert.equal(select.parentElement.nextSibling,hint,'hint sits right after the label');
    select.value='a2';select.fire('change');
    assert.equal(tv.querySelector('p.app-field-error'),null);assert.equal(select['aria-invalid'],undefined);

    const custom=harness('teacher',{hints:true}), cv=custom.run("$('workspace')");
    custom.set('focus-session-state',{active:false});
    await custom.run("openUtilityPanel('class-focus','수업하기','집중 모드')");await tick();
    const type=cv.querySelector('[name="focusType"]');type.value='custom';
    await cv.querySelectorAll('button').find(n=>n.textContent==='수업 집중 모드 시작').click();await tick();
    assert.equal(cv.querySelector('p.app-field-error').textContent,'활동 제목을 입력해 주세요.');
    assert.equal(cv.querySelector('[name="focusTitle"]')['aria-invalid'],'true');
    assert.deepEqual(custom.alerts,[]);assert.equal(custom.calls.some(c=>c.action==='focus-session-start'),false);
  });
  await test('FORMHINT: vote create hints under the title or options and never calls the server or a dialog',async()=>{
    const h=harness('teacher',{hints:true}), view=h.run("$('workspace')");
    await h.run("openUtilityPanel('vote','수업하기','투표')");await tick();
    const create=()=>view.querySelectorAll('button').find(n=>n.textContent==='새 투표 열기');
    await create().click();await tick();
    const hint=view.querySelector('p.app-field-error');assert.ok(hint,'title hint is shown');
    assert.equal(hint.textContent,'투표 제목을 적어 주세요.');
    assert.equal(view.querySelector('[name="title"]')['aria-invalid'],'true');
    assert.equal(h.calls.some(c=>c.action==='vote-create'),false);
    assert.deepEqual(h.alerts,[]);assert.deepEqual(h.failures,[]);
    const title=view.querySelector('[name="title"]');title.value='점심 메뉴';title.fire('input');
    assert.equal(view.querySelector('p.app-field-error'),null);
    view.querySelector('[name="options"]').value='하나';
    await create().click();await tick();
    assert.equal(view.querySelector('p.app-field-error').textContent,'선택지는 2개에서 20개까지 적어 주세요.');
    assert.equal(view.querySelector('[name="options"]')['aria-invalid'],'true');
    assert.equal(h.calls.some(c=>c.action==='vote-create'),false);
    assert.deepEqual(h.failures,[]);assert.deepEqual(h.alerts,[]);
  });
  await test('FORMHINT: without the helper (old bundle) focus mode still falls back to the alert',async()=>{
    const h=harness('teacher'), view=h.run("$('workspace')");
    h.run('assignments=[{id:"a1",class_id:"c1",status:"published",student_id:null,problem_title:"하나"},{id:"a2",class_id:"c1",status:"published",student_id:null,problem_title:"둘"}]');
    h.set('focus-session-state',{active:false});
    await h.run("openUtilityPanel('class-focus','수업하기','집중 모드')");await tick();
    await view.querySelectorAll('button').find(n=>n.textContent==='수업 집중 모드 시작').click();await tick();
    assert.deepEqual(h.alerts,['과제를 선택해 주세요.']);
  });
  await test('teacher menu: every module item is filed into the task-based groups',async()=>{
    const h=harness();
    // Modules not loaded by this harness add their items like this (into 'learn' / 'settings').
    h.run(`{const base=teacherNavGroups;teacherNavGroups=function(){const g=base();
      g.find(x=>x.id==='learn').items.push({utility:'adaptive-diagnostics',label:'a'},{utility:'ai-tutoring',label:'t'},{utility:'attendance',label:'오늘 출결 참고'});
      g.find(x=>x.id==='settings').items.push({utility:'guardian-sharing',label:'g'});return g;};}`);
    const groups=JSON.parse(h.run('JSON.stringify(arrangeTeacherNav(teacherNavGroups()).map(g=>({id:g.id,label:g.label,items:(g.items||[]).map(i=>i.view||i.utility||i.href)})))'));
    const where=key=>groups.find(g=>g.items.includes(key))?.id;
    assert.deepEqual(groups.slice(0,7).map(g=>g.label),['오늘','수업','과제·평가','수업 자료','우리 반','기록·분석','설정']);
    for(const [key,id] of [['calendar','live'],['class-focus','live'],['videos','live'],['assignments','learn'],['adaptive-diagnostics','learn'],
      ['courses','prepare'],['classes','class'],['seating','class'],['attendance','class'],['wellbeing','class'],
      ['points','class'],['class-showcase','class'],['guardian-sharing','class'],['statistics','records'],['stage4','records'],
      ['setup','settings'],['records','settings'],['settings','settings']]) assert.equal(where(key),id,key);
    assert.equal(groups.find(g=>g.id==='class').items[0],'classes');
    assert.equal(where('coteachers'),undefined);
    assert.equal(groups.filter(g=>g.items.length).every(g=>new Set(g.items).size===g.items.length),true);
  });
  await test('B20: approved host only, student sees host and notice, and opening severs opener with no-referrer',async()=>{
    const h=harness();
    let created=null,requested=null;
    h.set('external-links',{class_id:'c1',school_id:'school-a',can_manage:true,default_expiry_days:1,max_expiry_days:365,
      links:[{id:'l1',title:'과학 탐구',host:'classroom.google.com',notice:'수업 시간에만 엽니다.',
        expires_at:iso,url:'https://classroom.google.com/c/secret'}],
      hosts:[{id:'h1',host:'classroom.google.com',status:'active',purpose:'수업',decided_at:iso}]});
    h.set('external-links-create',({data})=>{created=data;return {id:'l2',...data,expires_at:iso};});
    h.set('external-links-host-request',({data})=>{requested=data;return {host:data.host,status:'pending',created:true};});
    h.set('archived-classes',[]);await h.run('classView(mount)');await tick();
    // 우리 반 → 학생 명단·로그인 holds the sign-in tools: login QR and class sign-in link.
    assert.match(h.mount.textContent,/학생 로그인 · QR과 반 로그인 링크/);
    const qr=h.nodes('a').find(a=>a.textContent==='학생 로그인 화면 열기');assert.ok(qr);
    // D-3a: the login QR uses the short entrance; Hosting redirects /student to the student login page.
    assert.equal(new URL(qr.href).pathname,'/student');
    assert.equal(new URL(qr.href).search,'');assert.equal(new URL(qr.href).hash,'');
    assert.match(h.mount.textContent,/QR에는 수업 토큰이나 학생별 정보가 들어 있지 않습니다/);
    const classLink=h.nodes('a').find(a=>a.textContent==='반 로그인 화면 열기');assert.ok(classLink);
    assert.equal(new URL(classLink.href).hash,'#class=synthetic-class-link-token');
    // Z1: the teacher card is no longer appended to the roster; it is a 수업 자료 tool screen.
    assert.doesNotMatch(h.mount.textContent,/학급 외부 수업 링크/);
    const view=h.run("$('workspace')");
    const wf=name=>{const r=view.querySelectorAll('[name="'+name+'"]').at(-1);assert.ok(r,'Missing field '+name);return r;};
    await h.run("openUtilityPanel('external-links','수업 자료','외부 링크·앱')");await tick();
    assert.match(view.textContent,/학급 외부 수업 링크/);
    // MENU-M8: the apps card follows the links card and stays when the links card is redrawn.
    assert.ok(view.textContent.indexOf('학급 외부 수업 링크')<view.textContent.indexOf('학교에서 함께 쓰는 앱'));
    assert.ok(view.querySelectorAll('button').some(e=>e.textContent==='앱 목록 열기'));
    assert.match(view.textContent,/classroom\.google\.com/);
    assert.doesNotMatch(view.textContent,/c\/secret/);
    wf('externalLinkTitle').value='물의 상태';
    wf('externalLinkUrl').value='https://classroom.google.com/c/new';
    wf('externalLinkNotice').value='수업 시간에만 여는 링크입니다.';
    wf('externalLinkDays').value='2';
    await view.querySelectorAll('button').find(e=>e.textContent==='링크 저장').click();await tick();
    assert.deepEqual(created,{class_id:'c1',title:'물의 상태',url:'https://classroom.google.com/c/new',
      notice:'수업 시간에만 여는 링크입니다.',expires_in_days:2});
    assert.ok(view.querySelectorAll('button').some(e=>e.textContent==='앱 목록 열기'),'the apps card survives the redraw after saving a link');
    wf('externalHostName').value='classroom.google.com';
    wf('externalHostPurpose').value='과학 탐구 수업 자료 안내';
    await view.querySelectorAll('button').find(e=>e.textContent==='승인 요청 보내기').click();await tick();
    assert.deepEqual(requested,{class_id:'c1',host:'classroom.google.com',purpose:'과학 탐구 수업 자료 안내'});
    assert.deepEqual(h.failures,[]);

    const s=harness('student');const popup=fakeExternalWindow();
    s.context.open=(...args)=>{s.context.openArgs=args;return popup.win;};
    s.run('classes=[]');s.set('memberships',[{id:'c1',name:'학급'}]);
    s.set('ai-promise',{class_id:'c1',rules:[],acknowledged:true});
    s.set('external-links-student',{class_id:'c1',notice:'생각쑥쑥 밖의 사이트입니다.',links:[
      {id:'l1',title:'과학 탐구',host:'classroom.google.com',notice:'수업 시간에만 엽니다.',expires_at:iso}]});
    s.set('external-links-open',{url:'https://classroom.google.com/c/secret',host:'classroom.google.com',title:'과학 탐구',notice:'수업 시간에만 엽니다.',expires_at:iso});
    await s.run('studentHome(mount)');await tick();
    assert.match(s.mount.textContent,/승인된 사이트: classroom\.google\.com/);
    assert.doesNotMatch(s.mount.textContent,/c\/secret|https:\/\//);
    await s.click('외부 사이트 열기');
    assert.equal(popup.state.navigated,'https://classroom.google.com/c/secret');
    assert.deepEqual(s.context.openArgs,['about:blank','_blank']);
    assert.equal(popup.win.opener,null);
    assert.match(popup.state.html,/name="referrer" content="no-referrer"/);
    assert.equal(popup.state.link.rel,'noopener noreferrer');
    assert.equal(popup.state.link.target,'_self');
    assert.deepEqual(s.failures,[]);
  });
  await test('STUCLASS: student with empty classes finds class via memberships in 5 screens',async()=> {
    const noClassText=/학급 정보가 없습니다|참여 중인 학급이 없습니다/;
    const open=async(kind,label,seed)=> {
      const student=harness('student',true);student.run('classes=[];classId="";');
      student.set('memberships',[{id:'c1',name:'4학년 1반'}]);
      seed(student);
      const view=student.run("$('workspace')");
      await student.run("openUtilityPanel('"+kind+"','내 기록·설정','"+label+"')");await tick();
      return {student,view};
    };
    const checks=(r,action)=> {
      assert.doesNotMatch(r.view.textContent,noClassText);
      assert.equal(r.student.calls.some(c=>c.action==='classes'),false);
      assert.equal(r.student.calls.some(c=>c.action==='memberships'),true);
      if(action) assert.ok(r.student.calls.some(c=>c.action===action&&(action==='adaptive-paths'||c.params.class_id==='c1'||c.data?.class_id==='c1')),action+' not called with c1');
      assert.deepEqual(r.student.failures,[]);
    };
    const wb=await open('wellbeing-checkin','마음 체크인',s=>{
      s.set('wellbeing-state',{role:'student',class_id:'c1',class_name:'4학년 1반',today:null,history:[],retention:{},can_checkin:true,notice:'안내'});
    });
    checks(wb,'wellbeing-state');
    const pts=await open('points','내 포인트',s=>{
      s.set('class-points-state',{role:'student',class_id:'c1',class_name:'4학년 1반',settings:{enabled:true,notice:'안내'},
        account:{student_id:'s1',name:'나',number:'01',balance:1,held:0,total_awarded:1},rewards:[],requests:[],entries:[]});
      s.set('class-points-ledger',{entries:[]});
    });
    checks(pts,'class-points-state');
    const seat=await open('seating','내 자리',s=>{
      s.set('seating-state',{role:'student',class_id:'c1',class_name:'4학년 1반',seat:{row:1,col:1},group:null,randomized:false,updated_at:iso});
    });
    checks(seat,'seating-state');
    const ad=await open('adaptive-diagnostics','개인 배움 단계',s=>{s.set('adaptive-paths',[]);});
    checks(ad,'adaptive-paths');
    const tut=await open('ai-tutoring','AI 튜터',s=>{s.set('ai-tutoring-activities',[]);});
    checks(tut,'ai-tutoring-activities');
    // No memberships: the existing empty-class guidance stays.
    for(const [kind,label,rx] of [['wellbeing-checkin','마음 체크인',/참여 중인 학급이 없습니다/],['points','내 포인트',/학급 정보가 없습니다/],['seating','내 자리',/학급 정보가 없습니다/],['adaptive-diagnostics','개인 배움 단계',/학급 정보가 없습니다/],['ai-tutoring','AI 튜터',/학급 정보가 없습니다/]]) {
      const none=harness('student',true);none.run('classes=[];classId="";');none.set('memberships',[]);
      const view=none.run("$('workspace')");
      await none.run("openUtilityPanel('"+kind+"','내 기록·설정','"+label+"')");await tick();
      assert.match(view.textContent,rx);
      assert.deepEqual(none.failures,[]);
    }
  });
  await test('B20: student without classId uses memberships, auto-selects one, and asks when multiple or none',async()=>{
    const one=harness('student');one.run('classes=[];classId="";');
    one.set('memberships',[{id:'c9',name:'하나뿐인 학급'}]);
    one.set('ai-promise',{class_id:'c9',rules:[],acknowledged:true});
    one.set('external-links-student',({params})=>{assert.equal(params.class_id,'c9');return {class_id:'c9',links:[
      {id:'l9',title:'자동 선택',host:'classroom.google.com',notice:'자동 선택된 학급 링크입니다.',expires_at:iso}]};});
    await one.run('studentHome(mount)');await tick();
    assert.equal(one.run('classId'),'c9');
    assert.match(one.mount.textContent,/승인된 사이트: classroom\.google\.com/);
    assert.equal(one.calls.some(c=>c.action==='memberships'),true);
    assert.deepEqual(one.failures,[]);

    const many=harness('student');many.run('classes=[];classId="";');
    many.set('memberships',[{id:'c1',name:'첫 학급'},{id:'c2',name:'둘째 학급'}]);
    many.set('ai-promise',{class_id:'c1',rules:[],acknowledged:true});
    many.set('external-links-student',({params})=>{assert.equal(params.class_id,'c2');return {class_id:'c2',links:[
      {id:'l2',title:'둘째 학급 링크',host:'classroom.google.com',notice:'선택한 학급 링크입니다.',expires_at:iso}]};});
    await many.run('studentHome(mount)');await tick();
    assert.match(many.mount.textContent,/학급을 선택하면/);
    assert.equal(many.calls.some(c=>c.action==='external-links-student'),false);
    const picker=many.field('externalLinkClass');assert.deepEqual(picker.children.map(o=>o.value),['','c1','c2']);
    picker.value='c2';await picker.onchange();await tick();
    assert.equal(many.run('classId'),'c2');
    assert.match(many.mount.textContent,/둘째 학급 링크/);
    assert.deepEqual(many.failures,[]);

    const none=harness('student',true);none.run('classes=[];classId="";');none.set('memberships',[]);
    none.set('ai-promise',{class_id:'',rules:[],acknowledged:true});
    await none.run('studentHome(mount)');await tick();
    assert.match(none.mount.textContent,/현재 소속된 활성 학급이 없습니다/);
    assert.equal(none.calls.some(c=>c.action==='external-links-student'),false);
    assert.deepEqual(none.failures,[]);
  });
  await test('B20: blocked popup, delayed API and API failure close or guide without opening a stale URL',async()=>{
    const blocked=harness('student');blocked.run('classId="c1";');
    blocked.set('memberships',[{id:'c1',name:'학급'}]);
    blocked.set('ai-promise',{class_id:'c1',rules:[],acknowledged:true});
    blocked.set('external-links-student',{class_id:'c1',links:[
      {id:'l1',title:'막힌 창',host:'classroom.google.com',notice:'팝업 차단을 확인합니다.',expires_at:iso}]});
    blocked.context.open=()=>null;
    await blocked.run('studentHome(mount)');await tick();
    await blocked.click('외부 사이트 열기');
    assert.match(blocked.failures.join(' '),/팝업 차단/);
    assert.equal(blocked.calls.some(c=>c.action==='external-links-open'),false);

    const delayed=harness('student');delayed.run('classId="c1";');
    delayed.set('memberships',[{id:'c1',name:'학급'}]);
    delayed.set('ai-promise',{class_id:'c1',rules:[],acknowledged:true});
    delayed.set('external-links-student',{class_id:'c1',links:[
      {id:'l1',title:'지연 응답',host:'classroom.google.com',notice:'지연 응답 뒤 이동합니다.',expires_at:iso}]});
    const popup=fakeExternalWindow(),order=[];
    delayed.context.open=()=>{order.push('window.open');return popup.win;};
    let resolveOpen=null;
    delayed.set('external-links-open',()=>{order.push('api');return new Promise(resolve=>{resolveOpen=resolve;});});
    await delayed.run('studentHome(mount)');await tick();
    const pending=delayed.button('외부 사이트 열기').click();
    await tick();
    assert.deepEqual(order,['window.open','api']);
    assert.equal(popup.win.opener,null);
    assert.match(popup.state.html,/no-referrer/);
    assert.equal(popup.state.navigated,'');
    resolveOpen({url:'https://classroom.google.com/c/delayed'});
    await pending;await tick();
    assert.equal(popup.state.navigated,'https://classroom.google.com/c/delayed');
    assert.deepEqual(delayed.failures,[]);

    const failed=harness('student');failed.run('classId="c1";');
    failed.set('memberships',[{id:'c1',name:'학급'}]);
    failed.set('ai-promise',{class_id:'c1',rules:[],acknowledged:true});
    failed.set('external-links-student',{class_id:'c1',links:[
      {id:'l1',title:'만료',host:'classroom.google.com',notice:'서버가 거부하는 링크입니다.',expires_at:iso}]});
    const failedPopup=fakeExternalWindow();failed.context.open=()=>failedPopup.win;
    failed.set('external-links-open',{error:'이 링크는 만료되었거나 취소되었습니다.',status:410});
    await failed.run('studentHome(mount)');await tick();
    await failed.button('외부 사이트 열기').click();await tick();
    assert.equal(failedPopup.state.closed,true);
    assert.match(failed.failures.join(' '),/만료되었거나 취소/);
    assert.equal(failedPopup.state.navigated,'');
  });
  console.log(JSON.stringify({kind:'controlled DOM/VM UI smoke (mock API only; not real backend)',passed:true,checks:checkNames.length,scenarios:checkNames,firebaseEmulatorsStarted:0,networkRequests:0,physicalDevicesTested:0},null,2));
})().catch(error=>{console.error(error.stack||error);process.exitCode=1;});
