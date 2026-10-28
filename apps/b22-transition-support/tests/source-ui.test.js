const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');

function harness() {
  const elements=[];
  class Element {
    constructor(tag){this.tagName=tag;this.children=[];this.value='';this.listeners={};elements.push(this);}
    append(...children){this.children.push(...children);if(this.tagName==='select'&&!this.value&&children[0])this.value=children[0].value;}
    appendChild(child){this.append(child);return child;}
    prepend(child){this.children.unshift(child);}
    after(){}
    replaceChildren(...children){this.children=children;this.value='';}
    setAttribute(){}
    addEventListener(name,fn){this.listeners[name]=fn;}
    scrollIntoView(){}
    focus(){}
  }
  for(const id of ['staffView','staffTargetSchoolSelect','btnOpenCreateGroupModal','groupAdminCard']){const el=new Element('div');el.id=id;}
  const context={document:{createElement:tag=>new Element(tag),getElementById:id=>elements.find(el=>el.id===id)},
    window:{addEventListener(){}},alert:message=>{throw new Error(message);},confirm:()=>true};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../public/app.js'),'utf8')+'\nglobalThis.instance=app;',context);
  context.instance.config={auth_mode:'thinkgrow_oidc'};
  return {app:context.instance,elements};
}
const room={id:'class-a',name:'합성 학급',academic_year:2026,period:'ELEM_6_TERM_2',students:[{id:'student-a',name:'합성 학생'}]};

test('actual group creation control submits the verified source class and derived period',async()=>{
  const {app,elements}=harness(),calls=[];
  app.apiRequest=async(path,method,body)=>{
    calls.push({path,method,body});
    if(path==='/api/staff/source-classes')return {classes:[room]};
    if(path==='/api/staff/school-guides')return {guides:[]};
    return {id:'group-a'};
  };
  let refreshed=false;app.renderStaffView=async()=>{refreshed=true;};
  await app.renderSourceTools();
  const create=elements.find(el=>el.textContent==='확인한 학급으로 그룹 만들기');
  assert.equal(create.disabled,false);await create.listeners.click();
  const save=calls.find(call=>call.method==='POST');assert.equal(save.body.source_class_id,'class-a');
  assert.equal(save.body.period,'ELEM_6_TERM_2');assert.equal(save.body.school_id,undefined);assert.equal(refreshed,true);
});
test('actual member selection submits only the student ID from the verified class',async()=>{
  const {app,elements}=harness(),calls=[];app.sourceClasses=[room];
  app.apiRequest=async(...args)=>calls.push(args);app.loadStaffGroupData=async()=>{};
  app.renderMemberTools({id:'group-a',source_class_id:'class-a'});
  await elements.find(el=>el.textContent==='선택한 학생 배정').listeners.click();
  assert.equal(calls[0][0],'/api/staff/groups/group-a/members');
  assert.equal(calls[0][2].student_id,'student-a');assert.equal(calls[0][2].student_name,undefined);
});
test('failed roster refresh exposes reconnect and never leaves fictional schools or an enabled create button',async()=>{
  const {app,elements}=harness();app.apiRequest=async()=>{throw new Error('연결 만료');};
  await app.renderSourceTools();
  assert.ok(elements.some(el=>el.href==='/api/auth/oidc/start'));
  assert.equal(elements.some(el=>el.textContent==='확인한 학급으로 그룹 만들기'),false);
  assert.ok(elements.find(el=>el.textContent==='학교별 안내 준비 중 · 공통 안내 이용'));
});
