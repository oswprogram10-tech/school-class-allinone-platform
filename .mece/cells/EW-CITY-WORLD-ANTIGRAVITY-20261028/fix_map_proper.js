const fs = require('fs');
const path = require('path');

const filePath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/src/map.js');
let code = fs.readFileSync(filePath, 'utf8');
let normCode = code.replaceAll('\r\n', '\n');

// 1. Fix connectors in path() to consider point.y
const oldPathConnectors = `  const connectors=point=>nearby(world,point.x,point.z).filter(edge=>!blocked(edge)&&edgeDistance(point.x,point.z,edge)<=edgeHalfRoad(edge));`;
const newPathConnectors = `  const connectors=point=>nearby(world,point.x,point.z).filter(edge=>{
   if(blocked(edge))return false;
   if(edgeDistance(point.x,point.z,edge)>edgeHalfRoad(edge))return false;
   if(Number.isFinite(point.y)){
    const elev=edgeElevation(world,edge,point.x,point.z);
    if(Math.abs(elev-point.y)>1.5)return false;
   }
   return true;
  });`;

if (!normCode.includes(oldPathConnectors)) {
  console.error('oldPathConnectors not found');
  process.exit(1);
}
normCode = normCode.replace(oldPathConnectors, newPathConnectors);

// Also update line 302 in path(): pass from.y and to.y to walkable()
const oldWalkableCheck = `  if(!walkable(world,from.x,from.z,closures)||!walkable(world,to.x,to.z,closures))return null;`;
const newWalkableCheck = `  if(!walkable(world,from.x,from.z,closures,from.y??null)||!walkable(world,to.x,to.z,closures,to.y??null))return null;`;
if (!normCode.includes(oldWalkableCheck)) {
  console.error('oldWalkableCheck not found');
  process.exit(1);
}
normCode = normCode.replace(oldWalkableCheck, newWalkableCheck);

// 2. Fix PRNG loop and nature mode road preservation in generate()
const pIdx = normCode.indexOf('const palette=');
const hIdx = normCode.indexOf('const hashMap={...map};');
if (pIdx === -1 || hIdx === -1) {
  console.error('pIdx or hIdx not found');
  process.exit(1);
}

const newPrngBlock = `const palette=[0xc69780,0xc5b17c,0x91ada0,0xb0a2bd,0xd3a27a,0x95a9b9,0xb4b69a];
  if(map.buildMode==='nature'){
   world.buildings=[];
   if(map.roadMode!=='manual'){
     world.segments=[];
     world.nodes=[];
     world.adjacency=new Map();
     world.roadIndex=new Map();
   }
   const natureRandom=Core.randomFor(seed+991);
   for(let j=0;j<h;j++)for(let i=0;i<w;i++)if(cells[j*w+i]){
     const x=minX+(i+.5)*CELL,z=minZ+(j+.5)*CELL;
     if((x===6&&z===-18)||(x===-18&&z===-18)||(x===-6&&z===6))continue;
     if(natureRandom()<.45){
       const tx=x+2.4,tz=z-2.4,treeScale=.65+natureRandom()*.25;
       const treeId='tree_'+Math.round(tx*10)+'_'+Math.round(tz*10);
       world.trees.push({id:treeId,x:tx,z:tz,baseY:heightAt(world,tx,tz),scale:treeScale,color:0x789968});
     }
   }
  }else{
   for(let j=0;j<h;j++)for(let i=0;i<w;i++)if(cells[j*w+i]){
    const x=minX+(i+.5)*CELL,z=minZ+(j+.5)*CELL;if((x===6&&z===-18)||(x===-18&&z===-18)||(x===-6&&z===6))continue;
    const adjacent=nearby(world,x,z).some(edge=>pointDistance(x,z,edge.a,edge.b).distance<7),density=map.layout==='branches'?.36:.68;
    if(adjacent&&random()<density){
      const width=4.5+random()*.4,depth=4.5+random()*.4,baseY=Math.max(...[-1,1].flatMap(dx=>[-1,1].map(dz=>heightAt(world,x+dx*width/2,z+dz*depth/2))));
      world.buildings.push({x,z,width,depth,height:2.7+random()*3.3,color:palette[Math.floor(random()*palette.length)],baseY});
    }
    if(random()<.40){
      const tx=x+2.4,tz=z-2.4;
      const treeScale=.65+random()*.25;
      const treeId='tree_'+Math.round(tx*10)+'_'+Math.round(tz*10);
      world.trees.push({id:treeId,x:tx,z:tz,baseY:heightAt(world,tx,tz),scale:treeScale,color:0x789968});
    }
   }
  }
  `;

normCode = normCode.slice(0, pIdx) + newPrngBlock + normCode.slice(hIdx);

fs.writeFileSync(filePath, normCode.replaceAll('\n', '\r\n'), 'utf8');
console.log('Successfully updated src/map.js');
