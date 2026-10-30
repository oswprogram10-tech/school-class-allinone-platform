const fs = require('fs');
const path = require('path');

// 1. Update map.js tree loop
const mapPath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/src/map.js');
let mapCode = fs.readFileSync(mapPath, 'utf8');

const startStr = "if(map.buildMode==='nature'){";
const endStr = "const hashMap={...map};";
const sIdx = mapCode.indexOf(startStr);
const eIdx = mapCode.indexOf(endStr);
if (sIdx === -1 || eIdx === -1) {
  console.error('Could not find start/end in map.js');
  process.exit(1);
}

const newLoop = `const isNature = map.buildMode === 'nature';
  for(let j=0;j<h;j++)for(let i=0;i<w;i++)if(cells[j*w+i]){
   const x=minX+(i+.5)*CELL,z=minZ+(j+.5)*CELL;if((x===6&&z===-18)||(x===-18&&z===-18)||(x===-6&&z===6))continue;
   const adjacent=nearby(world,x,z).some(edge=>pointDistance(x,z,edge.a,edge.b).distance<7),density=map.layout==='branches'?.36:.68;
   if(adjacent&&random()<density){
     const width=4.5+random()*.4,depth=4.5+random()*.4,baseY=Math.max(...[-1,1].flatMap(dx=>[-1,1].map(dz=>heightAt(world,x+dx*width/2,z+dz*depth/2))));
     const bHeight=2.7+random()*3.3, bColor=palette[Math.floor(random()*palette.length)];
     if(!isNature) world.buildings.push({x,z,width,depth,height:bHeight,color:bColor,baseY});
   }
   if(random()<.40){
     const tx=x+2.4,tz=z-2.4;
     const treeScale=.65+random()*.25;
     const treeId='tree_'+Math.round(tx*10)+'_'+Math.round(tz*10);
     world.trees.push({id:treeId,x:tx,z:tz,baseY:heightAt(world,tx,tz),scale:treeScale,color:0x789968});
   }
  }
  if(isNature){
   world.buildings=[];
   if(map.roadMode!=='manual'){
     world.segments=[];
     world.nodes=[];
     world.adjacency=new Map();
     world.roadIndex=new Map();
   }
  }
  `;

mapCode = mapCode.slice(0, sIdx) + newLoop.replaceAll('\n', '\r\n') + mapCode.slice(eIdx);
fs.writeFileSync(mapPath, mapCode, 'utf8');
console.log('Successfully updated map.js tree generation');

// 2. Update lessons.js worldFor tree filtering
const lessonsPath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/src/lessons.js');
let lessonsCode = fs.readFileSync(lessonsPath, 'utf8');

const targetStr = "world.clearedTrees=new Set(lesson.clearedTrees||[]);";
const targetIdx = lessonsCode.indexOf(targetStr);
if (targetIdx === -1) {
  console.error('Could not find clearedTrees in lessons.js');
  process.exit(1);
}

const replacementStr = "world.clearedTrees=new Set(lesson.clearedTrees||[]);\r\n  if(world.clearedTrees.size>0&&world.trees){world.trees=world.trees.filter(t=>!world.clearedTrees.has(t.id));}";
lessonsCode = lessonsCode.replace(targetStr, replacementStr);
fs.writeFileSync(lessonsPath, lessonsCode, 'utf8');
console.log('Successfully updated lessons.js clearedTrees filtering in worldFor');
