const fs = require('fs');
const path = require('path');

const classroomPath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/server/classroom.cjs');
let code = fs.readFileSync(classroomPath, 'utf8');

const target = "   else if(action==='process_end'){\n    run.process=null;\n   }";
const replacement = `   else if(action==='process_end'){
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

if (!code.includes("action==='demo_start'")) {
  code = code.replace(target, replacement);
  fs.writeFileSync(classroomPath, code, 'utf8');
  console.log('Teacher demo actions successfully added to server/classroom.cjs');
} else {
  console.log('Already includes demo_start');
}
