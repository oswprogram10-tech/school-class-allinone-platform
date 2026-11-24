const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('cloud/site/cloud-class-academic-ui.js','utf8');

test('academic class controls save numeric fields and the expected revision only for the owner',async()=>{
  const controls={},saved=[],notices=[],rendered=[];let box;
  const make=()=>({children:[],append(...items){this.children.push(...items);},prepend(item){this.children.unshift(item);}});
  const context={classView:async()=>{},classes:[{id:'class-a',owner:true,academic_revision:2}],classId:'class-a',
    card(){box=make();return box;},el:(tag,text)=>Object.assign(make(),{text}),option(){},field(parent,label,id,value){return controls[id]={value:String(value)};},
    button(label,click){return {label,click};},api:async(path,payload)=>saved.push({path,payload}),
    refresh:async()=>{},render:async view=>{rendered.push(view);},notice:message=>notices.push(message)};
  vm.runInNewContext(source,context);await context.classView(make());
  controls.academicSchoolLevel.value='elementary';controls.academicYear.value='2026';controls.academicGrade.value='6';controls.academicTerm.value='2';
  await box.children.find(child=>child.label==='학년 정보 저장').click();
  assert.equal(saved[0].path,'class-academic-profile');
  assert.equal(saved[0].payload.grade_level,6);assert.equal(saved[0].payload.expected_revision,2);
  // MENU-M12: the card points to the calendar for term dates; the save button is still the one found above.
  assert.ok(box.children.some(child=>child.label==='시간표·달력 열기'));
  assert.deepEqual(rendered,['classes'],'only the save itself redrew the list');
  await box.children.find(child=>child.label==='시간표·달력 열기').click();
  assert.deepEqual(rendered,['classes','calendar']);
  assert.equal(saved.length,1,'opening the calendar saves nothing');
  assert.ok(box.children.some(child=>child.text&&child.text.includes("학기 시작·끝 날짜는 수업 → 시간표·달력의 '학사 일정'에서 넣습니다.")));
  assert.ok(box.children.some(child=>child.text==='여기서 학기를 바꿔도 달력의 날짜는 저절로 바뀌지 않습니다.'));
  box=null;context.classes[0].owner=false;await context.classView(make());assert.equal(box,null);
});
