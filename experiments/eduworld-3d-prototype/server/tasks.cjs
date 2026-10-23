'use strict';
// Private mission generation stays on the server. Variants never enter shared student state.
const {clone}=require('../src/lessons.js');
  function taskFor(lesson,variant){
    const pick=id=>lesson.landmarks.find(p=>p.id===id);
    if(lesson.subject==='english'){const target=pick(variant%2?'museum':'library'),checkpoint=pick('park'),dx=target.x-checkpoint.x,dz=target.z-checkpoint.z,choice=Math.abs(dx)>Math.abs(dz)?(dx<0?'left':'right'):(dz<0?'straight':'back'),phrases={left:'Turn left at the park.',right:'Turn right at the park.',straight:'Go straight ahead.',back:'Go back.'};return {kind:'route',target:clone(target),checkpoint:clone(checkpoint),choice,prompt:phrases[choice]};}
    if(lesson.subject==='social')return {kind:'facility',target:clone(pick(variant%2?'museum':'library')),choice:variant%2?'museum':'library',prompt:variant%2?'옛 물건과 지역의 역사를 살펴볼 수 있는 시설을 찾아 주세요.':'책을 빌리고 자료를 찾아볼 수 있는 시설을 찾아 주세요.'};
    if(lesson.subject==='math'){const task={kind:'voxels',targetVoxels:variant%2?['0,0,0','1,0,0','1,1,0','1,0,1']:['0,0,0','1,0,0','0,0,1','0,1,0'],prompt:'안내자는 각 층의 모양을 설명하고, 제작자는 쌓기나무를 같은 위치에 놓아 보세요.'};task.targetVoxels=task.targetVoxels.map(cell=>{let [x,y,z]=cell.split(',').map(Number);for(let i=0;i<Math.floor(variant/2)%4;i++){const previous=x;x=2-z;z=previous;}if(variant>=8)x=2-x;return [x,y,z].join(',');});return task;}
    if(lesson.subject==='science')return {kind:'foodweb',nodes:variant%2?['물풀','물벼룩','작은 물고기']:['풀','토끼','여우'],edges:variant%2?['물풀>물벼룩','물벼룩>작은 물고기']:['풀>토끼','토끼>여우'],prompt:'화살표는 먹이가 되는 생물에서 먹는 생물로 이어집니다. 두 관계를 연결해 보세요.'};
    return {kind:'program',target:variant%2?{x:12,z:0}:{x:-12,z:0},commands:variant%2?['right','forward']:['left','forward'],prompt:'처음에는 북쪽을 바라봅니다. 회전과 한 블록 이동으로 표시된 집결 지점까지 가세요.'};
  }
module.exports={taskFor};
