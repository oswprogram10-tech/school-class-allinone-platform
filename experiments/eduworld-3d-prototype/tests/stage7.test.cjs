'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const Lessons=require('../src/lessons.js'),Tasks=require('../server/tasks.cjs');
const {Store}=require('../server/store.cjs'),{Classroom}=require('../server/classroom.cjs');

const STARTERS={social:[3,4],math:[5,6],science:[5,6],safety:[5,6]};

test('Stage 7 additional subjects keep distinct server task designs and explicit draft curriculum metadata',()=>{
 assert.match(Lessons.SUBJECTS.safety,/통합 주제/);
 const kinds=new Set();
 for(const [subject,grades] of Object.entries(STARTERS)){
  const draft=Lessons.defaultLesson(subject),lesson=Lessons.validate(draft),curriculum=lesson.curriculum;
  assert.deepEqual(curriculum.grades,grades,subject);
  assert.equal(curriculum.source,'https://ncic.re.kr/',subject);
  assert.equal(curriculum.standardCode,'',subject);
  assert.equal(curriculum.reviewed,false,subject);
  assert.match(curriculum.notes,/제안 학년/,subject);
  const first=Tasks.taskFor(lesson,0),second=Tasks.taskFor(lesson,1);
  assert.notEqual(first.kind,'route',subject);
  assert.equal(first.kind,second.kind,subject);
  assert.notDeepEqual(first,second,subject+' should vary the private task variant');
  kinds.add(first.kind);
 }
 assert.deepEqual([...kinds].sort(),['facility','foodweb','program','voxels']);
});

test('Stage 7 lesson drafts cannot publish until a teacher supplies a reviewed standard code',()=>{
 const model=new Classroom(new Store(null,{memory:true}));
 const teacher=model.register({username:'stage7.teacher',name:'합성 교사',pass:'Synthetic-only-password-2026'}).actor;
 for(const subject of Object.keys(STARTERS)){
  const draft=model.createLesson(teacher,Lessons.defaultLesson(subject));
  assert.throws(()=>model.publish(teacher,draft.id,draft.version),/CURRICULUM_REVIEW_REQUIRED/,subject);
 }
});
