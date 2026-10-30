const fs = require('fs');
const path = require('path');

const filePath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/server/classroom.cjs');
let code = fs.readFileSync(filePath, 'utf8').replaceAll('\r\n', '\n');

const startStr = 'const world=Lessons.worldFor(run.lesson),advance=to=>{';
const endStr = 'a.lastSeq=input.seq;this.dirty=true;';
const sIdx = code.indexOf(startStr);
const eIdx = code.indexOf(endStr, sIdx) + endStr.length;

if (sIdx === -1) {
  console.error('startStr not found');
  process.exit(1);
}

const replacement = `const world=Lessons.worldFor(run.lesson),advance=to=>{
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

code = code.slice(0, sIdx) + replacement + code.slice(eIdx);
fs.writeFileSync(filePath, code.replaceAll('\n', '\r\n'), 'utf8');
console.log('Successfully updated student move in classroom.cjs');
