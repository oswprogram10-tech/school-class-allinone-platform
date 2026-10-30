const fs = require('fs');
const path = require('path');

const filePath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/server/classroom.cjs');
let code = fs.readFileSync(filePath, 'utf8');
let normCode = code.replaceAll('\r\n', '\n');

// 1. Require MapModule at top
const oldRequire = `const Core=require('../src/core.js'),Lessons=require('../src/lessons.js'),Tasks=require('./tasks.cjs');`;
const newRequire = `const Core=require('../src/core.js'),Lessons=require('../src/lessons.js'),Tasks=require('./tasks.cjs'),MapModule=require('../src/map.js');`;
if (normCode.includes(oldRequire)) {
  normCode = normCode.replace(oldRequire, newRequire);
}

// 2. Fix student move in action === 'move'
const oldStudentAdvance = `     const world=Lessons.worldFor(run.lesson),advance=to=>{if(run.lesson.schema===2&&Spaces.nearWalkSurface(run.lesson,world,a,to))Spaces.moveActor(run.lesson,world,a,to);else if(Lessons.canStep(run.lesson,a,to)){a.x=to.x;a.z=to.z;a.y=Lessons.heightAt(run.lesson,a.x,a.z);}};
     while(remaining>0){const step=Math.min(.025,remaining),x=a.x+dx/length*Core.SPEED*step,z=a.z+dz/length*Core.SPEED*step;advance({x,z:a.z});advance({x:a.x,z});remaining-=step;}
     a.y=run.lesson.schema===2?Spaces.surfaceHeight(run.lesson,world,a):Lessons.heightAt(run.lesson,a.x,a.z);if(dx||dz)a.heading=Math.atan2(dx,dz);a.lastSeq=input.seq;this.dirty=true;`;

const newStudentAdvance = `     const world=Lessons.worldFor(run.lesson),advance=to=>{
      if(run.lesson.schema===2&&Spaces.nearWalkSurface(run.lesson,world,a,to))Spaces.moveActor(run.lesson,world,a,to);
      else if(Lessons.canStep(run.lesson,a,to)){
        a.x=to.x;a.z=to.z;
        const surf=MapModule.roadSurfaceAt(world,to.x,to.z,a.y,run.lesson.closures);
        a.y=surf?surf.height:Lessons.heightAt(run.lesson,to.x,to.z);
        a.surfaceId=surf?surf.surfaceId:'ground';
      }
     };
     while(remaining>0){const step=Math.min(.025,remaining),x=a.x+dx/length*Core.SPEED*step,z=a.z+dz/length*Core.SPEED*step;advance({x,z:a.z});advance({x:a.x,z});remaining-=step;}
     const surf=MapModule.roadSurfaceAt(world,a.x,a.z,a.y,run.lesson.closures);
     if(surf){a.y=surf.height;a.surfaceId=surf.surfaceId;}
     else if(run.lesson.schema===2&&Spaces.nearWalkSurface(run.lesson,world,a,a)){a.y=Spaces.surfaceHeight(run.lesson,world,a);}
     else{a.y=Lessons.heightAt(run.lesson,a.x,a.z);a.surfaceId='ground';}
     if(dx||dz)a.heading=Math.atan2(dx,dz);a.lastSeq=input.seq;this.dirty=true;`;

if (!normCode.includes(oldStudentAdvance)) {
  console.error('oldStudentAdvance not found');
  process.exit(1);
}
normCode = normCode.replace(oldStudentAdvance, newStudentAdvance);

// 3. Fix demo_start, demo_move, and add demo_ping / demo_keepalive
const dStartIdx = normCode.indexOf("   if(action==='demo_start'){");
const dStopIdx = normCode.indexOf("   else throw new Fault('CONTROL_INVALID');this.save();return {ok:true};");
if (dStartIdx === -1 || dStopIdx === -1) {
  console.error('dStartIdx or dStopIdx not found');
  process.exit(1);
}

const newDemoBlock = `   if(action==='demo_start'){
    const world=Lessons.worldFor(run.lesson);
    const x0=Number.isFinite(Number(x))?Number(x):0, z0=Number.isFinite(Number(z))?Number(z):0;
    const surf0=MapModule.roadSurfaceAt(world,x0,z0,null,run.lesson.closures);
    const y0=surf0?surf0.height:Lessons.heightAt(run.lesson,x0,z0);
    run.teacherDemo={active:true,x:x0,y:y0,z:z0,surfaceId:surf0?surf0.surfaceId:'ground',heading:Math.PI,lastSeq:0,lastSeen:this.now()};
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
       run.teacherDemo.x=to.x;run.teacherDemo.z=to.z;
       const surf=MapModule.roadSurfaceAt(world,to.x,to.z,run.teacherDemo.y,run.lesson.closures);
       run.teacherDemo.y=surf?surf.height:Lessons.heightAt(run.lesson,to.x,to.z);
       run.teacherDemo.surfaceId=surf?surf.surfaceId:'ground';
      }
     };
     while(remaining>0){
      const step=Math.min(.025,remaining),nx=run.teacherDemo.x+mdx/length*Core.SPEED*step,nz=run.teacherDemo.z+mdz/length*Core.SPEED*step;
      advance({x:nx,z:run.teacherDemo.z});advance({x:run.teacherDemo.x,z:nz});remaining-=step;
     }
     const surf=MapModule.roadSurfaceAt(world,run.teacherDemo.x,run.teacherDemo.z,run.teacherDemo.y,run.lesson.closures);
     if(surf){run.teacherDemo.y=surf.height;run.teacherDemo.surfaceId=surf.surfaceId;}
     else if(run.lesson.schema===2&&Spaces.nearWalkSurface(run.lesson,world,run.teacherDemo,run.teacherDemo)){
      run.teacherDemo.y=Spaces.surfaceHeight(run.lesson,world,run.teacherDemo);
     }else{
      run.teacherDemo.y=Lessons.heightAt(run.lesson,run.teacherDemo.x,run.teacherDemo.z);run.teacherDemo.surfaceId='ground';
     }
     if(mdx||mdz)run.teacherDemo.heading=Math.atan2(mdx,mdz);
     run.teacherDemo.lastSeq=seq;
     run.teacherDemo.lastSeen=this.now();
     this.dirty=true;
    }
   }
   else if(action==='demo_ping'||action==='demo_keepalive'){
    need(run.teacherDemo&&run.teacherDemo.active,'DEMO_NOT_ACTIVE',409);
    run.teacherDemo.lastSeen=this.now();
    this.dirty=true;
   }
   else if(action==='demo_reset'){
    need(run.teacherDemo&&run.teacherDemo.active,'DEMO_NOT_ACTIVE',409);
    const world=Lessons.worldFor(run.lesson);
    const surf=MapModule.roadSurfaceAt(world,0,0,null,run.lesson.closures);
    run.teacherDemo.x=0;run.teacherDemo.z=0;run.teacherDemo.y=surf?surf.height:Lessons.heightAt(run.lesson,0,0);
    run.teacherDemo.surfaceId=surf?surf.surfaceId:'ground';
    run.teacherDemo.heading=Math.PI;run.teacherDemo.lastSeen=this.now();
    this.dirty=true;
   }
   else if(action==='demo_stop'){
    if(run.teacherDemo)run.teacherDemo.active=false;
    this.dirty=true;
   }
`;

normCode = normCode.slice(0, dStartIdx) + newDemoBlock + normCode.slice(dStopIdx);

fs.writeFileSync(filePath, normCode.replaceAll('\n', '\r\n'), 'utf8');
console.log('Successfully updated server/classroom.cjs');
