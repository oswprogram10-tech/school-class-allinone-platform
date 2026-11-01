const fs = require('fs');
const path = require('path');

const editorPath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/src/map-editor.js');
let code = fs.readFileSync(editorPath, 'utf8');

// We will enrich MapEditor with:
// 1. Helper functions for geometry & collisions (lineIntersection, curveSegmentSplit, findCollidingTrees)
// 2. Cities-style road tools (straight 2-click, curve 3-click, continuous, auto-junctions, bridges & ramps, subdivisions/grid/parallel/circle)
// 3. Snap options (road, grid, angle, tangent, shift to bypass)
// 4. Live preview (length, slope %, height, validity)
// 5. Nature build mode vs Town build mode
// 6. Draft validation & readiness check indicator ('편집 중' / '수업 시작 가능')
// 7. Teacher personal walk mode ('직접 걸어보기')

const helperCode = `
 // --- Cities: Skylines style Road & Tree Collision Helpers ---
 function lineIntersection2D(x1, z1, x2, z2, x3, z3, x4, z4){
  const denom = (z4 - z3)*(x2 - x1) - (x4 - x3)*(z2 - z1);
  if(Math.abs(denom) < 1e-8) return null;
  const ua = ((x4 - x3)*(z1 - z3) - (z4 - z3)*(x1 - x3)) / denom;
  const ub = ((x2 - x1)*(z1 - z3) - (z2 - z1)*(x1 - x3)) / denom;
  if(ua >= 0.001 && ua <= 0.999 && ub >= 0.001 && ub <= 0.999){
   return { x: x1 + ua*(x2 - x1), z: z1 + ua*(z2 - z1), ua, ub };
  }
  return null;
 }

 function splitCubicBezier(p0, c1, c2, p3, t){
  const mix=(a,b,u=t)=>({x:a.x+(b.x-a.x)*u,z:a.z+(b.z-a.z)*u});
  const a=mix(p0,c1),b=mix(c1,c2),c=mix(c2,p3);
  const d=mix(a,b),e=mix(b,c),m=mix(d,e);
  return { left:[p0, a, d, m], right:[m, e, c, p3] };
 }

 function findCollidingTreesForRoad(edge, world, clearedTrees){
  const pts=(edge.points&&edge.points.length>=2)?edge.points:[edge.a,edge.b];
  const w=edge.width||6.4, r=w/2+0.8;
  const isBridge=edge.type==='bridge', isRamp=edge.type==='ramp';
  const newlyCleared=[];
  const clearedSet=new Set(clearedTrees||[]);
  for(const tree of (world.trees||[])){
   if(clearedSet.has(tree.id)) continue;
   let minDist=Infinity, alongT=0;
   for(let i=0;i+1<pts.length;i++){
    const proj=M.pointDistance(tree.x,tree.z,pts[i],pts[i+1]);
    if(proj.distance<minDist){minDist=proj.distance; alongT=(i+proj.t)/(pts.length-1);}
   }
   if(minDist<=r){
    if(isBridge){
     const yA=pts[0].y!==undefined?pts[0].y:M.heightAt(world,pts[0].x,pts[0].z);
     const yB=pts[pts.length-1].y!==undefined?pts[pts.length-1].y:M.heightAt(world,pts[pts.length-1].x,pts[pts.length-1].z);
     const deckY=(yA+(yB-yA)*alongT)-0.4;
     const treeTop=(tree.baseY||M.heightAt(world,tree.x,tree.z))+2.5*tree.scale;
     const nearPillar=(alongT<0.08||alongT>0.92||Math.abs((alongT*100)%20)<3);
     if(deckY-treeTop>=3.0 && !nearPillar) continue; // High enough under bridge deck, keep!
    }
    clearedSet.add(tree.id);
    newlyCleared.push(tree.id);
   }
  }
  return newlyCleared;
 }

 function findCollidingTreesForAsset(asset, world, clearedTrees){
  const spec=A?.get(asset.assetId);
  const scale=asset.scale||1;
  const w=(spec?.collision?.width||4)*scale, d=(spec?.collision?.depth||4)*scale;
  const r=Math.hypot(w,d)/2+0.5;
  const newlyCleared=[];
  const clearedSet=new Set(clearedTrees||[]);
  for(const tree of (world.trees||[])){
   if(clearedSet.has(tree.id)) continue;
   if(Math.hypot(tree.x-asset.x, tree.z-asset.z)<=r){
    clearedSet.add(tree.id);
    newlyCleared.push(tree.id);
   }
  }
  return newlyCleared;
 }
`;

// Insert helpers before class MapEditor
if (!code.includes('findCollidingTreesForRoad')) {
  code = code.replace('class MapEditor{', helperCode + '\n class MapEditor{');
}

fs.writeFileSync(editorPath, code, 'utf8');
console.log('Helpers inserted into src/map-editor.js');
