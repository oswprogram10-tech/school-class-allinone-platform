const fs = require('fs');
const path = require('path');

const mapPath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/src/map.js');
let code = fs.readFileSync(mapPath, 'utf8');

// 1. Add slope check in normalizeRoadGraphV2
const segCheckTarget = "const width=s.width!==undefined?Number(s.width):6.4;\n   if(!Number.isFinite(width)||width<4||width>12)fail('ROAD_GRAPH_INVALID');";
const segCheckReplacement = `const width=s.width!==undefined?Number(s.width):6.4;
   if(!Number.isFinite(width)||width<4||width>12)fail('ROAD_GRAPH_INVALID');
   const fn=nodes.find(n=>n.id===s.from),tn=nodes.find(n=>n.id===s.to);
   if(fn&&tn&&fn.y!==undefined&&tn.y!==undefined){
    const len=Math.hypot(tn.x-fn.x,tn.z-fn.z);
    if(len>1e-4&&Math.abs(tn.y-fn.y)/len>MAX_GRADE+.002)fail('ROAD_TOO_STEEP');
   }`;

if (!code.includes("Math.abs(tn.y-fn.y)/len>MAX_GRADE+.002)fail('ROAD_TOO_STEEP')")) {
  code = code.replace(segCheckTarget, segCheckReplacement);
}

// 2. In generate(), keep PRNG consumption identical between town and nature mode
const natureBranchOld = `  }else if(map.buildMode==='nature'){
   nodes=[];nodeById=new Map();segments=[];adjacency=new Map();roadIndex=new Map();
  }else{`;

if (code.includes(natureBranchOld)) {
  code = code.replace(natureBranchOld, `  }else{`);
}

// And after tree/building generation loop, clear buildings and segments for nature mode
const loopEndTarget = "   if(random()<.40){const tx=x+2.4,tz=z-2.4,treeScale=.65+random()*.25,treeId='tree_'+Math.round(tx*10)+'_'+Math.round(tz*10);world.trees.push({id:treeId,x:tx,z:tz,baseY:heightAt(world,tx,tz),scale:treeScale,color:0x789968});}\n  }";
const loopEndReplacement = `   if(random()<.40){const tx=x+2.4,tz=z-2.4,treeScale=.65+random()*.25,treeId='tree_'+Math.round(tx*10)+'_'+Math.round(tz*10);world.trees.push({id:treeId,x:tx,z:tz,baseY:heightAt(world,tx,tz),scale:treeScale,color:0x789968});}\n  }
  if(map.buildMode==='nature'){
   world.buildings=[];
   world.segments=[];
   world.nodes=[];
   world.adjacency=new Map();
   world.roadIndex=new Map();
  }`;

if (!code.includes("if(map.buildMode==='nature'){\n   world.buildings=[];")) {
  code = code.replace(loopEndTarget, loopEndReplacement);
}

fs.writeFileSync(mapPath, code, 'utf8');
console.log('src/map.js successfully updated with slope check and PRNG preservation.');
