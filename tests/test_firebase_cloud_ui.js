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
    const named=selector.match(/^\[name="([^"]+)"\]$/); if(named) return this.name===named[1];
    const dotted=selector.split('.'); return this.tagName===dotted[0] && (!dotted[1] || String(this.className||'').split(' ').includes(dotted[1]));
  }
  querySelectorAll(selector) { const selectors=selector.split(',').map(s=>s.trim()),all=[]; const visit=e=>{ for(const c of e.children){if(selectors.some(s=>c.matches(s)))all.push(c);visit(c);} };visit(this);return all; }
  querySelector(selector) { return this.querySelectorAll(selector)[0]||null; }
  contains(other) { return this===other||this.children.some(child=>child.contains(other)); }
  setAttribute(key,value) { this[key]=value; }
  addEventListener() {}
  removeEventListener() {}
  dispatchEvent(event) { return this['on'+event.type]?.(event); }
  click() { if(!this.disabled) return this.onclick?.(); }
  scrollIntoView() {}
  getContext() { return {beginPath(){},moveTo(){},lineTo(){},stroke(){}}; }
}
const clone=value=>JSON.parse(JSON.stringify(value));
const iso='2026-10-17T01:02:03+00:00';
const checkNames=[];
function harness(role='teacher') {
  const ids=new Map(),calls=[],failures=[],renders=[],responses=new Map(),body=new Element('body');body.dataset.role=role;
  for(const id of ['notice','auth','workspace']) ids.set(id,new Element('div'));
  const document={body,createElement:tag=>new Element(tag),getElementById:id=>ids.get(id)||null,querySelector:selector=>body.querySelector(selector)};
  const context=vm.createContext({document,URL,URLSearchParams,Blob,Date,Map,Set,Event,console,
    location:{origin:'https://school.test',protocol:'https:',hash:'',pathname:'/학생용_프로그램/essay.html'},
    localStorage:{getItem:()=>null,setItem(){}},crypto:{randomUUID:()=> 'test-request-uuid'},
    confirm:()=>true,prompt:()=> '검토 메모',setTimeout,clearTimeout,setInterval:()=>0,clearInterval(){},
    fetch:async(url,options={})=> {
      if(url==='/api/status') {
        calls.push({action:'status'});
        return {ok:!responses.get('status-error'),status:responses.get('status-error')||200,json:async()=>clone(responses.get('status')||{student_direct_url:'https://school.test/학생용_프로그램/',storage_measurement:'not_available_in_cloud'})};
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
  for(const name of ['essay-extra.js','essay-foundation.js','essay-curriculum.js','essay-stage2.js','essay-stage3.js','essay-stage4.js']) {
    let source=fs.readFileSync(path.join(root,'학생용_프로그램',name),'utf8');
    // The prepare script already applies these two substitutions in its bundle.
    if(name==='essay-stage4.js') source=source.replaceAll('window.classId','classId').replaceAll('window.assignments','assignments');
    run(source);
  }
  run('var onboardingView=async function(){return "backup-wrapper-preserved"}; var originalOnboarding=onboardingView;');
  run(fs.readFileSync(path.join(root,'cloud/site/cloud-learning-ui.js'),'utf8'));
  run(fs.readFileSync(path.join(root,'cloud/site/cloud-ui-scope.js'),'utf8'));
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
  set('class-grants',[{name:'공동 교사',login:'teacher@example.test',actions:['read'],subjects:[],expires:iso,revision:2}]);
  set('processing-permissions',{policy_hash:'real-shape-hash',records:[]});
  set('lesson-preflight',{active_student_accounts:1,free_bytes:null,latest_backup_at:iso,lessons:[{id:'lesson1',created_at:iso,expires:1792200000,closed_at:null,backup_state:'pending'}]});
  run('classes=[{id:"c1",name:"학급",owner:true,permissions:[]}];classId="c1";assignments=[{id:"a1",class_id:"c1",title:"관찰"}];');
  return {context,run,mount,calls,failures,renders,responses,set,field,button,click,nodes};
}
async function tick(){ await new Promise(resolve=>setImmediate(resolve)); }
async function test(name,fn){await fn();checkNames.push(name);}

(async()=> {
  await test('foundation: cloud disk, ISO/epoch dates, grant editing, one-use cards, honest close',async()=> {
    const h=harness();h.set('lesson-close',{closed:true,backup:'not_created'});
    h.set('lesson-open',{id:'newlesson',expires:1792200000,expires_at:iso,cards:[{number:1,name:'<script>bad()</script>',token:'one-use-token'}]});
    await h.run('foundationView(mount)');
    assert.match(h.mount.textContent,/남은 디스크 공간은 이 화면에서 측정하지 않습니다/);
    assert.doesNotMatch(h.mount.textContent,/0\.0GB|Invalid Date|NaN/);
    assert.match(h.mount.textContent,/2026/);
    await h.click('이 권한을 편집'); assert.match(h.field('grantExpiry').value,/^2026-10-17T/);
    h.set('class-grant-save',({data})=>{assert.equal(data.revision,2);assert.match(data.expires,/2026-10-17T/);return {revision:3};});
    await h.click('공동 교사 권한 저장');
    await h.click('수업 열기·일회용 QR 카드 발급');
    const entry=h.nodes('a').find(a=>a.href?.includes('#token=')); assert.ok(entry);assert.equal(new URL(entry.href).pathname,'/%ED%95%99%EC%83%9D%EC%9A%A9_%ED%94%84%EB%A1%9C%EA%B7%B8%EB%9E%A8/lesson-entry.html');
    assert.equal(h.nodes('script').length,0);assert.equal(h.button('수업 열기·일회용 QR 카드 발급').disabled,true);
    await h.click('수업 종료·남은 입장 카드 무효화');
    assert.match(h.run("$('notice').textContent"),/백업 생성되지 않음/); assert.doesNotMatch(h.run("$('notice').textContent"),/저장 완료/);
    assert.deepEqual(h.failures,[]);assert.equal(h.run('onboardingView===originalOnboarding'),true);
    assert.equal(h.run('CloudLearningUI.when("bad")'),'—');
    assert.equal(h.run('CloudLearningUI.when(1792200000)'),h.run('CloudLearningUI.when(new Date(1792200000000).toISOString())'));
  });
  await test('foundation: shared teacher, no class, failed/foreign status, empty students',async()=> {
    const shared=harness();shared.run('classes=[{id:"c1",owner:false,permissions:["read"],subjects:["과학"]}]');
    await shared.run('foundationView(mount)');assert.equal(shared.calls.length,0);assert.match(shared.mount.textContent,/과학/);
    shared.run('classId=""');await shared.run('foundationView(mount)');assert.equal(shared.calls.length,0);
    for(const status of [{student_direct_url:'javascript:alert(1)'},{student_direct_url:'https://foreign.test/학생용_프로그램/'},{}]) {
      const h=harness();h.set('status',status);await h.run('foundationView(mount)');assert.equal(h.button('수업 열기·일회용 QR 카드 발급').disabled,true);
    }
    const h=harness();h.set('status-error',403);h.set('students',[]);await h.run('foundationView(mount)');assert.equal(h.button('수업 열기·일회용 QR 카드 발급').disabled,true);assert.equal(h.button('학생 처리 기록 저장').disabled,true);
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
    h.set('class-archive',{status:'archived',records_preserved:true});await h.click('선택 학급 보관');
    assert.equal(h.nodes('img').length,0);assert.deepEqual(h.failures,[]);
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
    const h=harness();h.set('lesson-templates',[{id:'builtin',title:'관찰 계획',subject:'과학',grade_band:'3~4',overview:'수업'}]);
    h.set('lesson-template-detail',{title:'관찰 계획',sessions:[{title:'1차시',goal:'관찰',student_activities:['<img src=x> 원문','생각 쓰기'],scaffold_hints:['단어']}],ai_promise:{title:'약속',rules:['직접 쓰기']}});
    h.set('lesson-template-clone',{id:'copy',status:'cloned'});h.set('ai-promise',{class_id:'c1',rules:['직접 쓰기'],acknowledged:false});h.set('ai-promise-save',{status:'saved'});h.set('problems',[]);
    h.set('problem-shares',[{id:'share1',title:'공유 문제',subject:'과학',grade_band:'3~4학년군',unit:'상태 변화',published_at:iso,is_owner:true}]);
    await h.run('lessonTemplatesView(mount)');await h.click('상세 보기 (차시별 계획·AI 약속)');assert.equal(h.nodes('li').length,2);assert.doesNotMatch(h.mount.textContent,/\[object Object\]/);assert.equal(h.nodes('img').length,0);
    await h.click('템플릿 복제하여 사용');await h.click('학급 약속 저장');
    const pkg={format:'think-grow-package/v1',problem:{title:'제목',body:'물 변화 설명',model_answer:'증발하여 수증기가 됩니다.',question_type:'essay'},rubrics:[{label:'관찰 근거',max_score:3,description:'현상과 까닭'}]};
    h.set('package-preview',{title:'제목',subject:'과학',rubrics_count:1,has_learning_spec:false,preview_hash:'hash',package:pkg});
    h.field('pkgJson').value=JSON.stringify(pkg);await h.click('패키지 무결성 검증 및 미리보기');h.field('impReview').checked=true;
    const stale=h.button('검토 확인 및 내 문제은행으로 가져오기');h.field('pkgJson').value='{}';h.field('pkgJson').oninput();await stale.click();
    assert.match(h.failures.pop(),/미리보기/);assert.equal(h.calls.some(c=>c.action==='package-import'),false);
    h.field('pkgJson').value=JSON.stringify(pkg);await h.click('패키지 무결성 검증 및 미리보기');h.field('impReview').checked=true;
    h.set('package-import',({data})=>{assert.equal(data.preview_hash,'hash');assert.equal(data.reviewed,true);return {id:'imported'};});await h.click('검토 확인 및 내 문제은행으로 가져오기');
    h.set('game-reflection-assign',({data})=>{assert.equal(data.class_id,'c1');assert.equal(data.game_id,'alley8');return {status:'assigned'};});
    await h.click('학급에 "생각 한 스푼" 과제 배포');assert.match(h.run("$('notice').textContent"),/성찰 과제를 배포/);
    h.mount.replaceChildren();h.run('classId=""');h.set('problems',[{id:'p1',title:'내 문제',subject:'과학'}]);await h.run('lessonTemplatesView(mount)');
    h.set('problem-share-publish',({data})=>{assert.deepEqual(data,{problem_id:'p1',rights_confirmed:true,privacy_reviewed:true});return {id:'share2',status:'published'};});
    h.field('shareProblemSelect').value='p1';
    h.field('shareRightsAck').checked=true;h.field('sharePrivacyAck').checked=true;await h.click('선택한 문제를 교사 자료실에 게시');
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
    await h.run('lessonTemplatesView(mount)');
    h.nodes('[name="rem_stu_s1"]')[0].checked=true;
    h.set('remedial-assign',({data})=>{assert.equal(data.class_id,'c1');assert.equal(data.problem_id,'rem_prob');assert.deepEqual(data.student_ids,['s1']);return {status:'assigned',student_count:1};});
    await h.click('선택한 학생에게 보충 과제 배정');assert.match(h.run("$('notice').textContent"),/1명의 학생에게/);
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
    h.set('peer-reviews-teacher',[]);h.set('common-feedback',({data})=>{assert.equal(data.assignment_id,'a1');assert.equal(data.request_id,'test-request-uuid');return {applied:1};});
    await h.run('reportExtras(mount,{assignment:{id:"a1"}})');h.field('commonFeedback').value='공통 조언';await h.click('제출한 학생에게 공통 피드백 초안 적용');assert.match(h.run("$('notice').textContent"),/1명/);
    h.set('compare',{versions:[{version:1,body:'처음',result:null},{version:2,body:'수정',result:{feedback:'공개'}}],diff:[{kind:'replace',before:'처음',after:'수정'}]});await h.run('compareView(mount,"a1","s1")');assert.equal(h.nodes('del').length,1);
    h.set('statistics',{comparison_rule:'동일 기준 최신 평가',groups:[{problem:'증발',mode:'score',rubrics:[{id:'r1',label:'근거',max_score:5}],records:[{student_id:'s1',student:'학생',at:iso,version:1,total:3,maximum:5,scores:{r1:3},feedback:'근거 보충',public:true}]}]});
    await h.run('statisticsView(mount)');assert.match(h.mount.textContent,/3\.00점/);assert.equal(h.nodes('table').length,1);
    h.set('curriculum',{releases:[],standards:[],total:0,next_offset:null});await h.run('curriculumView(mount)');assert.match(h.mount.textContent,/교육과정 자료/);assert.deepEqual(h.failures,[]);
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
    await h.run('stage4View(mount)');await tick();
    assert.match(h.mount.textContent,/OpenAI, Claude, Gemini/);assert.match(h.mount.textContent,/보존 기간: 미설정/);assert.doesNotMatch(h.mount.textContent,/\[object Object\]|백업은 영구 보존됩니다|보존 기간: 365일/);
    assert.equal(h.field('ret_days').value,'');assert.ok(h.nodes('td').length>0);
    h.set('evidence-search',{results:[{title:'관찰 기록',source_type:'class_answer',excerpt:'관찰한 근거'}],status:'found'});await h.click('근거 검색');assert.match(h.mount.textContent,/관찰한 근거/);
    h.set('submissions',{students:[{student_id:'s1',number:1,name:'합성 학생',submission_status:'submitted',version:{id:'version1'}}]});
    h.set('ai-batch-preview',({data})=>{assert.equal(data.assignment_id,'a1');assert.equal(data.items[0].version_id,'version1');return {eligible_count:1,total_count:1,skipped:[],preview_hash:'batch-hash',warning:'외부 AI 전송 확인',items:[{student_id:'s1',version_id:'version1',preview_hash:'answer-hash',data:{answers:[{text:'합성 답안'}]}}]};});
    h.set('ai-batch-propose',({data})=>{assert.equal(data.reviewed,true);assert.equal(data.confirm_external,true);assert.equal(data.preview_hash,'batch-hash');return {total_items:1,processed:1,provider_id:'gemini',model:'gemini-3.5-flash-lite',results:[{student_id:'s1',status:'ready',is_simulated:false,proposal_id:'draft1',result:{feedback:'근거가 드러난 초안',scores:[]}}]};});
    h.field('w26_assignment').value='a1';await h.click('학급 답안 미리보기 불러오기');assert.equal(h.calls.some(c=>c.action==='ai-batch-propose'),false);assert.match(h.mount.textContent,/합성 답안/);
    await h.click('확인 후 외부 AI에 전송하여 초안 생성');assert.match(h.mount.textContent,/근거가 드러난 초안/);assert.ok(h.calls.some(c=>c.action==='ai-batch-propose'&&c.data.confirm_external===true));
    h.run('notice("가상 협의 결과가 확정되었습니다. 채점에 안전하게 반영됩니다.")');assert.match(h.run("$('notice').textContent"),/채점·결과 공개는 별도로/);
    assert.deepEqual(h.failures,[]);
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
  console.log(JSON.stringify({kind:'controlled DOM/VM UI smoke (mock API only; not real backend)',passed:true,checks:checkNames.length,scenarios:checkNames,firebaseEmulatorsStarted:0,networkRequests:0,physicalDevicesTested:0},null,2));
})().catch(error=>{console.error(error.stack||error);process.exitCode=1;});
