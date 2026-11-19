'use strict';
// Synthetic browser checks. Run with Playwright available and an installed Chromium browser.
const assert = require('node:assert/strict');
const path = require('node:path');
const {chromium} = require('playwright');

(async () => {
  const executablePath = process.env.THINKGROW_TEST_BROWSER || undefined;
  const browser = await chromium.launch({headless:true, executablePath, args:['--no-sandbox']});
  try {
    async function fixture(role) {
      const page = await browser.newPage({viewport:role === 'student' ? {width:700,height:900} : {width:1024,height:768}});
      await page.setContent('<body><div id="workspace"></div><div id="notice"></div></body>');
      await page.evaluate(role => {
        document.body.dataset.role = role;
        window.role = role;
        window.classes = role === 'teacher' ? [{id:'c1',name:'합성 학급'}] : [];
        window.assignments = [{id:'a1',class_id:'c1',status:'published',student_id:null,problem_title:'관찰 과제'}];
        window.navContext = {group:'',label:''}; window.errors = []; window.calls = [];
        window.$ = id => document.getElementById(id);
        window.el = (tag,value,props={}) => { const node=document.createElement(tag); if(value!=null)node.textContent=value; Object.assign(node,props); return node; };
        window.add = (parent,...nodes) => { parent.append(...nodes); return parent; };
        window.card = (parent,title) => { const node=el('section'); if(title)node.append(el('h2',title)); parent.append(node); return node; };
        window.option = (select,value,label) => select.append(el('option',label,{value}));
        window.button = (label,action) => { const node=el('button',label,{type:'button'}); node.onclick=()=>Promise.resolve().then(action).catch(showError); return node; };
        window.empty = (parent,message) => parent.append(el('p',message));
        window.notice = message => { $('notice').textContent=message || ''; };
        window.showError = error => { errors.push(error.message); $('notice').textContent=error.message; };
        window.beforeNavigate = async()=>{}; window.cleanup=()=>{};
        window.setNavContext = (group,label)=>{window.navContext={group,label};}; window.renderPrimaryNav=()=>{};
        // X2: shared shell helpers that essay.js provides in the real app (minimal stand-ins).
        window.classId = 'c1'; window.leaveCurrentView = async()=>{};
        window.mountUtilityShell = (group,label,{className=''}={}) => { setNavContext(group,label); const root=$('workspace'); root.replaceChildren(); const content=el('div',null,{className:('utility-view '+className).trim()}); root.append(content); return content; };
        window.watchClassChange = () => () => {};
        window.section = (parent,title,description) => { const box=card(parent,title); if(description)box.append(el('p',description,{className:'utility-help'})); return box; };
        window.labelled = (text,control) => { const wrap=el('label',null,{className:'utility-field'}); wrap.append(el('span',text),control); return wrap; };
        window.statusText = value => value || '';
        window.helpNote = (parent,short) => { parent.append(el('p',short,{className:'utility-help'})); };  // essay.js helper stand-in
        window.teacherNavGroups=()=>[{id:'learn',items:[]},{id:'live',items:[]}];
        window.studentNavGroups=()=>[{id:'student-records',items:[]}];
        window.openUtilityPanel=async()=>{}; window.render=async()=>{window.openedHome=true;};
        window.studentAnswer=async(parent,id)=>{window.openedAssignment=id;};
        window.api = async (route,data) => {
          const url=new URL(route,'https://synthetic.invalid/'), action=url.pathname.slice(1);
          calls.push({action,data,query:Object.fromEntries(url.searchParams)});
          if(action==='memberships')return [{id:'c1',name:'합성 학급'}];
          if(action==='students')return [{id:'s1',name:'합성 학생',number:'1'}];
          if(action==='portfolio')return {version_trajectories:[{item_id:'v1',assignment_title:'관찰 작품',version:1,excerpt:'작품'}]};
          if(action==='showcase-source-preview')return {title:'관찰 작품',content_text:'학생 작품 원문',source_digest:'digest1'};
          if(action==='showcase-item-save')return {id:'w1',status:'draft'};
          if(action==='showcase-exhibitions')return [{id:'e1',title:'합성 전시',description:'',starts_on:null,ends_on:null,month_label:'',theme:'green',status:'open',item_count:1,has_cover:false}];
          if(action==='showcase-items')return role==='teacher'?[]:[{id:'w1',title:'관찰 작품',student_name:'합성 학생',content_preview:'작품'}];
          if(action==='showcase-item-detail')return {title:'관찰 작품',student_name:'합성 학생',content_text:'학생 작품 원문',comments:[],exhibition_id:'e1',exhibition_status:'open'};
          if(action==='showcase-comment-submit')return {id:'m1',status:'pending',message:'선생님 확인 후 게시됩니다.'};
          if(action==='focus-session-state')return role==='teacher'?{active:false}:{active:true,activity_type:'assignment',activity_id:'a1',activity_title:'관찰 과제'};
          if(action==='focus-session-start')return {active:true};
          if(action==='help-request')return {message:'도움 요청을 보냈습니다.'};
          throw new Error('Unexpected synthetic API: '+action);
        };
      },role);
      for (const name of ['cloud-exhibition-wheel.js','cloud-class-showcase-ui.js','cloud-class-focus-ui.js'])
        await page.addScriptTag({path:path.join(__dirname,'../cloud/site',name)});
      return page;
    }

    const teacher=await fixture('teacher');
    await teacher.evaluate(()=>openUtilityPanel('class-showcase','수업하기','전시실'));
    await teacher.getByRole('button',{name:'들어가기'}).click();
    await teacher.getByRole('button',{name:'작품 걸기',exact:true}).first().click();
    await teacher.locator('[name=showcaseStudent]').selectOption('s1');
    await teacher.getByRole('button',{name:'학생 작품 불러오기'}).click();
    await teacher.locator('[name=showcaseWork]').selectOption('v1');
    await teacher.getByText('학생 작품 원문').waitFor();
    await teacher.getByRole('button',{name:'저장',exact:true}).click();
    await teacher.getByText('전시 작품을 저장했습니다!').waitFor();
    const saved=await teacher.evaluate(()=>calls.find(c=>c.action==='showcase-item-save').data);
    assert.equal(saved.exhibition_id,'e1'); assert.equal(saved.student_id,'s1'); assert.equal(saved.source_version_id,'v1'); assert.equal(saved.source_digest,'digest1');
    await teacher.evaluate(()=>openUtilityPanel('class-focus','수업하기','집중 모드'));
    await teacher.locator('[name=focusAssignment]').selectOption('a1');
    await teacher.getByRole('button',{name:'수업 집중 모드 시작'}).click();
    await teacher.getByText('수업 집중 모드를 시작했습니다!').waitFor();
    const started=await teacher.evaluate(()=>calls.find(c=>c.action==='focus-session-start').data);
    assert.equal(started.class_id,'c1');assert.equal(started.activity_id,'a1');
    assert.deepEqual(await teacher.evaluate(()=>errors),[]);

    const student=await fixture('student');
    await student.evaluate(()=>openUtilityPanel('class-showcase','내 기록','전시실'));
    await student.getByRole('button',{name:'들어가기'}).click();
    await student.locator('.showcase-art').first().click();
    await student.locator('textarea').fill('멋진 관찰이에요');
    await student.getByRole('button',{name:'댓글 등록'}).click();
    await student.getByText('선생님 확인 후 게시됩니다.').waitFor();
    assert.equal((await student.evaluate(()=>calls.find(c=>c.action==='showcase-comment-submit').data)).content,'멋진 관찰이에요');
    await student.keyboard.press('Escape');
    await student.locator('.showcase-wall').waitFor();
    await student.evaluate(()=>openUtilityPanel('class-focus','내 기록','집중 모드'));
    await student.getByRole('button',{name:'선생님께 도움 요청'}).click();
    await student.getByText('도움 요청을 보냈습니다.').waitFor();
    assert.deepEqual(await student.evaluate(()=>calls.find(c=>c.action==='help-request').data),
      {class_id:'c1',context_type:'assignment',context_id:'a1'});
    await student.getByRole('button',{name:'지금 과제 열기'}).click();
    assert.equal(await student.evaluate(()=>window.openedAssignment),'a1');
    assert.deepEqual(await student.evaluate(()=>errors),[]);
    console.log('B17/B19 synthetic Chrome UI: teacher and student flows passed');
  } finally { await browser.close(); }
})().catch(error=>{console.error(error.stack||error);process.exitCode=1;});
