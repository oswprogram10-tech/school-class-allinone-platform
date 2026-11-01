const test = require('node:test');
const assert = require('node:assert/strict');
const {sourceClasses, fetchSourceRoster} = require('../src/auth/source-roster');
const {TransitionService} = require('../src/domain/transition-service');
const {InMemoryStorageAdapter} = require('../src/storage/in-memory-storage');

function actor() {
  return {id:'teacher-a',role:'staff',school_id:'school-a',identity_source:'thinkgrow_oidc',roster_snapshot:{
    expires_at:new Date(Date.now()+300000).toISOString(),classes:[{id:'class-a',name:'합성 학급',school_id:'school-a',academic_year:2026,
      academic_revision:1,period:'ELEM_6_TERM_2',students:[{id:'student-a',name:'확인된 합성 학생'}]}]}};
}
const payload = {title:'합성 전환 그룹', source_class_id:'class-a',period:'ELEM_6_TERM_2',assignment_status:'PRE_ASSIGNMENT',school_id:'forged-school'};

test('expired snapshots and student callers cannot retrieve a source roster', () => {
  const teacher=actor();teacher.roster_snapshot.expires_at='2000-01-01T00:00:00Z';
  assert.throws(()=>sourceClasses(teacher),{code:'ROSTER_REFRESH_REQUIRED'});
  assert.throws(()=>sourceClasses({...actor(),role:'student'}),{code:'ROSTER_FORBIDDEN'});
});
test('group school and period derive from teacher-confirmed source class, and foreign classes fail closed', async () => {
  const service=new TransitionService(new InMemoryStorageAdapter({})), user=actor();
  const group=await service.createTransitionGroup(user,payload);
  assert.equal(group.school_id,'school-a');assert.equal(group.source_class_id,'class-a');
  await assert.rejects(service.createTransitionGroup(user,{...payload,source_class_id:'foreign'}),{code:'ROSTER_CLASS_DENIED'});
  await assert.rejects(service.createTransitionGroup(user,{...payload,period:'MID_1_TERM_1'}),/VALIDATION_ERROR/);
});
test('enrollment rejects foreign students and forged names, stale academic periods, and duplicate groups',async()=>{
  const service=new TransitionService(new InMemoryStorageAdapter({})), user=actor();
  const group=await service.createTransitionGroup(user,payload);
  await assert.rejects(service.addStudentToGroup(user,group.id,'foreign','fake'),/FORBIDDEN/);
  const member=await service.addStudentToGroup(user,group.id,'student-a','forged-name');
  assert.equal(member.student_name,'확인된 합성 학생');
  const other=await service.createTransitionGroup(user,payload);
  await assert.rejects(service.addStudentToGroup(user,other.id,'student-a','fake'),/다른 전환 그룹/);
  user.roster_snapshot.classes[0].academic_year=2027;
  await assert.rejects(service.addStudentToGroup(user,group.id,'student-a','fake'),/학년·학기/);
});
test('directory fetch is server-only, bounded, subject-bound, and cannot follow redirects',async()=>{
  const room=actor().roster_snapshot.classes[0];let request;
  const fetcher=async(url,options)=>{request={url,options};return {ok:true,json:async()=>({sub:'teacher-a',classes:[room]})};};
  const classes=await fetchSourceRoster('https://issuer.invalid/api/oidc','opaque-synthetic','teacher-a',fetcher);
  assert.equal(classes.length,1);assert.equal(request.options.redirect,'error');
  assert.equal(request.options.headers.Authorization,'Bearer opaque-synthetic');
  assert.equal(request.url,'https://issuer.invalid/api/oidc/b22-roster');
  await assert.rejects(fetchSourceRoster('https://issuer.invalid/api/oidc','synthetic','other',fetcher),{code:'ROSTER_UNAVAILABLE'});
});
test('unknown checklist IDs cannot be used to forge completion',async()=>{
  const store=new InMemoryStorageAdapter(), service=new TransitionService(store);
  const student={id:'student_elem_01',role:'student',name:'합성 학생'};
  const groups=[...store.groups.values()]; const group=groups.find(g=>g.period==='ELEM_6_TERM_2');
  await store.addMembership({group_id:group.id,student_id:student.id});
  const activity=[...store.activities.values()].find(a=>a.period==='ELEM_6_TERM_2');
  await assert.rejects(service.toggleChecklistItem(student,activity.id,'forged-item',true),/VALIDATION_ERROR/);
});
