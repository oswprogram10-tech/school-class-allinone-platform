const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('cloud/site/cloud-class-academic-ui.js','utf8');

test('academic class controls save numeric fields and the expected revision only for the owner',async()=>{
  const controls={},saved=[],notices=[];let box;
  const make=()=>({children:[],append(...items){this.children.push(...items);},prepend(item){this.children.unshift(item);}});
  const context={classView:async()=>{},classes:[{id:'class-a',owner:true,academic_revision:2}],classId:'class-a',
    card(){box=make();return box;},el:make,option(){},field(parent,label,id,value){return controls[id]={value:String(value)};},
    button(label,click){return {label,click};},api:async(path,payload)=>saved.push({path,payload}),
    refresh:async()=>{},render:async()=>{},notice:message=>notices.push(message)};
  vm.runInNewContext(source,context);await context.classView(make());
  controls.academicSchoolLevel.value='elementary';controls.academicYear.value='2026';controls.academicGrade.value='6';controls.academicTerm.value='2';
  await box.children.find(child=>child.label==='학년 정보 저장').click();
  assert.equal(saved[0].path,'class-academic-profile');
  assert.equal(saved[0].payload.grade_level,6);assert.equal(saved[0].payload.expected_revision,2);
  box=null;context.classes[0].owner=false;await context.classView(make());assert.equal(box,null);
});
