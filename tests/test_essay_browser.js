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
  replaceChildren(...nodes) {this.children=[];this.append(...nodes);}
  remove() {if(this.parentElement)this.parentElement.children=this.parentElement.children.filter(n=>n!==this);}
  dispatchEvent(evt) { if(evt&&evt.type==='input'&&typeof this.oninput==='function') this.oninput(evt); }
  setAttribute(k, v) { this[k] = v; }
  getAttribute(k) { return this[k]; }
}
function all(root) {return [root,...root.children.filter(n=>n instanceof Element).flatMap(all)];}
function harness(saveRequest,readRequest,role='student') {
  const elements={}; ['notice','workspace','auth','identity','logout','login-form'].forEach(id=>elements[id]=new Element('div'));
  const intervals=[],timeouts=[],durations=[];
  const context=vm.createContext({console,document:{body:{dataset:{role}},getElementById:id=>elements[id],createElement:tag=>new Element(tag)},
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

test('Question Types UI: teacher editor dynamically switches config forms for all question types', async () => {
  const requests = [];
  const h = harness(async p => { requests.push(p); return { ok: true, json: async () => ({ id: 'new-problem' }) }; }, null, 'teacher');
  h.context.fetch = async (url) => {
    return { ok: true, json: async () => [] };
  };
  await vm.runInContext("problemView($('workspace'))", h.context);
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
  await vm.runInContext("problemView($('workspace'))", h.context);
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
  const probBtn = all(h.elements.workspace).find(n => n.tagName === 'BUTTON' && (n.textContent || '').includes('배점 테스트'));
  assert.ok(probBtn, 'found existing problem button');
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
