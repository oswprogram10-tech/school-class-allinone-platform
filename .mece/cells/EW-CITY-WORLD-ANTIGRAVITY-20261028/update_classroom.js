const fs = require('fs');
const path = require('path');

const classroomPath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/server/classroom.cjs');
let code = fs.readFileSync(classroomPath, 'utf8');

// 1. In createLesson and saveLesson: use Lessons.validateDraft instead of Lessons.validate
code = code.replace(
  "createLesson(actor,input){this.teacher(actor);let lesson;try{lesson=Lessons.validate(input);}catch(e){throw new Fault(e.message);}",
  "createLesson(actor,input){this.teacher(actor);let lesson;try{lesson=Lessons.validateDraft(input);}catch(e){throw new Fault(e.message);}"
);

code = code.replace(
  "saveLesson(actor,lessonId,input,expectedVersion){const row=this.lessonOwner(actor,lessonId);need(row.version===expectedVersion,'EDIT_CONFLICT',409);let lesson;try{lesson=Lessons.validate(input);}catch(e){throw new Fault(e.message);}",
  "saveLesson(actor,lessonId,input,expectedVersion){const row=this.lessonOwner(actor,lessonId);need(row.version===expectedVersion,'EDIT_CONFLICT',409);let lesson;try{lesson=Lessons.validateDraft(input);}catch(e){throw new Fault(e.message);}"
);

// 2. In publish: strictly validate completeness before publishing
const oldPublish = "publish(actor,lessonId,expectedVersion){const row=this.lessonOwner(actor,lessonId);need(row.version===expectedVersion,'EDIT_CONFLICT',409);need(row.draft.curriculum.reviewed&&row.draft.curriculum.standardCode.trim(),'CURRICULUM_REVIEW_REQUIRED',409);need(row.revisions.length<50,'REVISION_LIMIT',409);";
const newPublish = "publish(actor,lessonId,expectedVersion){const row=this.lessonOwner(actor,lessonId);need(row.version===expectedVersion,'EDIT_CONFLICT',409);try{Lessons.validate(row.draft);}catch(e){throw new Fault(e.message,400);}need(row.draft.curriculum.reviewed&&row.draft.curriculum.standardCode.trim(),'CURRICULUM_REVIEW_REQUIRED',409);need(row.revisions.length<50,'REVISION_LIMIT',409);";
code = code.replace(oldPublish, newPublish);

// 3. In start: block starting students even in practice mode if the lesson is incomplete
const oldStartCheck = "const lesson=clone(revision?revision.lesson:record.draft);need(!this.proxy||lesson.curriculum.reviewed,'CURRICULUM_REVIEW_REQUIRED',409);";
const newStartCheck = "const lesson=clone(revision?revision.lesson:record.draft);try{Lessons.validate(lesson);}catch(e){throw new Fault(e.message,400);}need(!this.proxy||lesson.curriculum.reviewed,'CURRICULUM_REVIEW_REQUIRED',409);";
code = code.replace(oldStartCheck, newStartCheck);

// 4. In control: add teacher demo actions
const oldControlHeader = "control(actor,{classId,runId,action,studentId,partnerId,x,z,processId,stepIndex}){";
const newControlHeader = "control(actor,{classId,runId,action,studentId,partnerId,x,z,processId,stepIndex,dx,dz,seq}){";
code = code.replace(oldControlHeader, newControlHeader);

const oldProcessEnd = "else if(action==='process_end'){\n    run.process=null;\n   }";
const newTeacherDemoActions = `else if(action==='process_end'){
    run.process=null;
   }
   else if(action==='demo_start'){
    const y0=Lessons.heightAt(run.lesson,0,0);
    run.teacherDemo={active:true,x:0,y:y0,z:0,heading:Math.PI,lastSeq:0,lastSeen:this.now()};
    this.moves.set(run.id+':teacher_demo',this.now());
   }
   else if(action==='demo_move'){
    need(run.teacherDemo&&run.teacherDemo.active,'DEMO_NOT_ACTIVE',409);
    need(Number.isInteger(seq)&&seq>0,'SEQUENCE_INVALID');
    if(seq>run.teacherDemo.lastSeq){
     const now=this.now(),key=run.id+':teacher_demo',last=this.moves.get(key)??now-100,dt=Math.min(Math.max((now-last)/1000,0),.25);
     this.moves.set(key,now);
     const mdx=Number(dx),mdz=Number(dz);
     need(Number.isFinite(mdx)&&Number.isFinite(mdz)&&Math.abs(mdx)<=1&&Math.abs(mdz)<=1,'MOVEMENT_INVALID');
     const length=Math.max(1,Math.hypot(mdx,mdz));let remaining=dt;
     const world=Lessons.worldFor(run.lesson);
     const advance=to=>{
      if(run.lesson.schema===2&&Spaces.nearWalkSurface(run.lesson,world,run.teacherDemo,to)){
       Spaces.moveActor(run.lesson,world,run.teacherDemo,to);
      }else if(Lessons.canStep(run.lesson,run.teacherDemo,to)){
       run.teacherDemo.x=to.x;run.teacherDemo.z=to.z;run.teacherDemo.y=Lessons.heightAt(run.lesson,to.x,to.z);
      }
     };
     while(remaining>0){
      const step=Math.min(.025,remaining),nx=run.teacherDemo.x+mdx/length*Core.SPEED*step,nz=run.teacherDemo.z+mdz/length*Core.SPEED*step;
      advance({x:nx,z:run.teacherDemo.z});advance({x:run.teacherDemo.x,z:nz});remaining-=step;
     }
     run.teacherDemo.y=run.lesson.schema===2?Spaces.surfaceHeight(run.lesson,world,run.teacherDemo):Lessons.heightAt(run.lesson,run.teacherDemo.x,run.teacherDemo.z);
     if(mdx||mdz)run.teacherDemo.heading=Math.atan2(mdx,mdz);
     run.teacherDemo.lastSeq=seq;
     run.teacherDemo.lastSeen=this.now();
     this.dirty=true;
    }
   }
   else if(action==='demo_reset'){
    need(run.teacherDemo&&run.teacherDemo.active,'DEMO_NOT_ACTIVE',409);
    run.teacherDemo.x=0;run.teacherDemo.z=0;run.teacherDemo.y=Lessons.heightAt(run.lesson,0,0);run.teacherDemo.heading=Math.PI;run.teacherDemo.lastSeen=this.now();
    this.dirty=true;
   }
   else if(action==='demo_stop'){
    if(run.teacherDemo)run.teacherDemo.active=false;
    this.dirty=true;
   }`;
code = code.replace(oldProcessEnd, newTeacherDemoActions);

// 5. In snapshot: handle demo timeout (15s) and expose teacherDemo
const oldSnapshotCommon = "process:run.process?clone(run.process):null,processLessons:clone(run.lesson.processLessons||[])}};";
const newSnapshotCommon = `process:run.process?clone(run.process):null,processLessons:clone(run.lesson.processLessons||[]),teacherDemo:(run.teacherDemo&&run.teacherDemo.active&&((run.teacherDemo.lastSeen||0)>this.now()-15000))?clone(run.teacherDemo):null}};
   if(run.teacherDemo&&run.teacherDemo.active&&((run.teacherDemo.lastSeen||0)<=this.now()-15000)){run.teacherDemo.active=false;this.dirty=true;}`;
code = code.replace(oldSnapshotCommon, newSnapshotCommon);

fs.writeFileSync(classroomPath, code, 'utf8');
console.log('server/classroom.cjs successfully updated.');
