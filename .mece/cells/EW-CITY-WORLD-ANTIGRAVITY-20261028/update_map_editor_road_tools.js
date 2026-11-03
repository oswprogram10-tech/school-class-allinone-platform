const fs = require('fs');
const path = require('path');

const editorPath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/src/map-editor.js');
let code = fs.readFileSync(editorPath, 'utf8');

const roadToolsImplementation = `
   // --- Snap, Road Tools & Walk Mode Implementation ---
   snapInputPosition(x, z, event, { startNode=null, lastHeading=null } = {}){
    if(event?.shiftKey) return { x: Math.round(x*10)/10, z: Math.round(z*10)/10, snapped: false };
    const graph = this.lesson.map?.roadGraph;
    // 1. Existing road node snap
    if(this.$('snap-road')?.checked && graph?.nodes){
     let bestNode = null;
     for(const n of graph.nodes){
      const d = Math.hypot(n.x - x, n.z - z);
      if(d <= 6.5 && (!bestNode || d < bestNode.d)) bestNode = { node: n, d };
     }
     if(bestNode) return { x: bestNode.node.x, z: bestNode.node.z, node: bestNode.node, snapped: 'node' };
    }
    // 2. Tangent / continuation snap from last heading
    if(this.$('snap-tangent')?.checked && startNode && lastHeading !== null){
     const dist = Math.hypot(x - startNode.x, z - startNode.z);
     if(dist > 3){
      const curAngle = Math.atan2(x - startNode.x, z - startNode.z);
      const diff = Math.abs(curAngle - lastHeading);
      if(diff < 0.26 || Math.abs(diff - Math.PI) < 0.26){
       return { x: Math.round((startNode.x + Math.sin(lastHeading)*dist)*10)/10, z: Math.round((startNode.z + Math.cos(lastHeading)*dist)*10)/10, snapped: 'tangent' };
      }
     }
    }
    // 3. Angle snap (45-degree increments from start node)
    if(this.$('snap-angle')?.checked && startNode){
     const dx = x - startNode.x, dz = z - startNode.z, dist = Math.hypot(dx, dz);
     if(dist > 2){
      const angle = Math.atan2(dx, dz), step = Math.PI / 4;
      const snappedAngle = Math.round(angle / step) * step;
      return { x: Math.round((startNode.x + Math.sin(snappedAngle)*dist)*10)/10, z: Math.round((startNode.z + Math.cos(snappedAngle)*dist)*10)/10, snapped: 'angle' };
     }
    }
    // 4. Snap to road edge line projection
    if(this.$('snap-road')?.checked && graph?.segments){
     const world = L.worldFor(this.lesson);
     let bestEdge = null;
     for(const edge of world.segments){
      const pts = (edge.points && edge.points.length>=2) ? edge.points : [edge.a, edge.b];
      for(let i=0; i+1<pts.length; i++){
       const proj = M.pointDistance(x, z, pts[i], pts[i+1]);
       if(proj.distance <= 4.5 && (!bestEdge || proj.distance < bestEdge.distance)){
        bestEdge = { edge, point: { x: Math.round(proj.x*10)/10, z: Math.round(proj.z*10)/10 }, distance: proj.distance };
       }
      }
     }
     if(bestEdge) return { x: bestEdge.point.x, z: bestEdge.point.z, edge: bestEdge.edge, snapped: 'edge' };
    }
    // 5. Grid snap (6 units)
    if(this.$('snap-grid')?.checked){
     return { x: Math.round(x/6)*6, z: Math.round(z/6)*6, snapped: 'grid' };
    }
    return { x: Math.round(x*10)/10, z: Math.round(z*10)/10, snapped: false };
   }

   addRoadSegmentWithAutoJunction(graph, aNode, bNode, width, isCurve=false, controlPoints=null){
    if(graph.nodes.length >= 100 || graph.segments.length >= 120){
     throw Error('도로망 편집 한도(노드 100개, 구간 120개)에 도달했습니다. 기존 도로를 정리해 주세요.');
    }
    const world = L.worldFor(this.lesson);
    const len = Math.hypot(bNode.x - aNode.x, bNode.z - aNode.z);
    if(len < 2) throw Error('도로 구간 길이가 너무 짧습니다 (최소 2단위).');
    const yA = aNode.y || 0, yB = bNode.y || 0;
    const slope = Math.abs(yB - yA) / len;
    if(slope > 0.55) throw Error('ROAD_TOO_STEEP');
    const segType = Math.abs(yB - yA) > 0.25 ? 'ramp' : (yA >= 4.0 && yB >= 4.0 ? 'bridge' : 'ground');

    // Detect intersections with existing segments
    const newPts = (isCurve && controlPoints?.length) ? [aNode, ...controlPoints, bNode] : [aNode, bNode];
    const intersections = [];

    for(const oldSeg of graph.segments){
     if(oldSeg.from === aNode.id || oldSeg.to === aNode.id || oldSeg.from === bNode.id || oldSeg.to === bNode.id) continue;
     const oA = graph.nodes.find(n => n.id === oldSeg.from), oB = graph.nodes.find(n => n.id === oldSeg.to);
     if(!oA || !oB) continue;
     const oldPts = (oldSeg.controlPoints?.length) ? [oA, ...oldSeg.controlPoints, oB] : [oA, oB];

     // Check 2D segment line intersections
     for(let i=0; i+1<newPts.length; i++){
      for(let j=0; j+1<oldPts.length; j++){
       const hit = lineIntersection2D(newPts[i].x, newPts[i].z, newPts[i+1].x, newPts[i+1].z, oldPts[j].x, oldPts[j].z, oldPts[j+1].x, oldPts[j+1].z);
       if(hit){
        // Height check at intersection
        const yNew = yA + (yB - yA) * hit.ua;
        const yOld = (oA.y || 0) + ((oB.y || 0) - (oA.y || 0)) * hit.ub;
        const diff = Math.abs(yNew - yOld);
        if(diff > 0.25 && diff < 4.0){
         throw Error('교차 지점 도로 간 높이차(0.25~4.0)가 불충분하여 충돌합니다. 입체교차를 위해 높이를 4단위 이상 띄우거나 같은 높이로 맞추세요.');
        }
        if(diff <= 0.25){
         intersections.push({ hit, oldSeg, oA, oB, y: (yNew + yOld)/2 });
        }
       }
      }
     }
    }

    // If planar intersection detected, create common junction node and split segments
    if(intersections.length > 0){
     const firstHit = intersections[0];
     const jNode = { id: 'n-' + crypto.randomUUID().slice(0,8), x: Math.round(firstHit.hit.x*10)/10, y: Math.round(firstHit.y*10)/10, z: Math.round(firstHit.hit.z*10)/10 };
     graph.nodes.push(jNode);
     // Split old segment into two
     const oldIdx = graph.segments.indexOf(firstHit.oldSeg);
     if(oldIdx !== -1){
      graph.segments.splice(oldIdx, 1,
       { id: 's-' + crypto.randomUUID().slice(0,8), from: firstHit.oldSeg.from, to: jNode.id, width: firstHit.oldSeg.width, type: firstHit.oldSeg.type },
       { id: 's-' + crypto.randomUUID().slice(0,8), from: jNode.id, to: firstHit.oldSeg.to, width: firstHit.oldSeg.width, type: firstHit.oldSeg.type }
      );
     }
     // Add new segment as two halves connected at jNode
     const seg1 = { id: 's-' + crypto.randomUUID().slice(0,8), from: aNode.id, to: jNode.id, width, type: segType };
     const seg2 = { id: 's-' + crypto.randomUUID().slice(0,8), from: jNode.id, to: bNode.id, width, type: segType };
     graph.segments.push(seg1, seg2);
     return { nodes: [jNode], segments: [seg1, seg2] };
    }

    // Normal segment addition
    const seg = { id: 's-' + crypto.randomUUID().slice(0,8), from: aNode.id, to: bNode.id, width, type: segType };
    if(isCurve && controlPoints?.length) seg.controlPoints = controlPoints;
    graph.segments.push(seg);
    return { nodes: [], segments: [seg] };
   }

   handleCancelStep(){
    if(this.roadDraft){
     if(this.roadDraft.step === 2){
      this.roadDraft.step = 1;
      delete this.roadDraft.control;
      this.roadHint();
      this.draw();
      this.notice('곡선 제어점 입력을 취소하고 시작점으로 돌아왔습니다.');
      return;
     }
     this.cancelRoad(true);
     return;
    }
    if(this.riverDraft?.points?.length){
     this.riverDraft.points.pop();
     if(!this.riverDraft.points.length) this.cancelRiver(true);
     else { this.riverHint(); this.draw(); this.notice('마지막 하천 점 입력을 취소했습니다.'); }
     return;
    }
   }

   toggleWalkMode(forceState=null){
    this.walkMode = forceState !== null ? forceState : !this.walkMode;
    const world = L.worldFor(this.lesson);
    const y0 = M.heightAt(world, 0, 0);
    if(this.walkMode){
     this.walkPos = { x: 0, y: y0, z: 0, heading: Math.PI };
     if(this.view){
      this.view.editorWalk = true;
      this.view.editorWalkPos = this.walkPos;
     }
     this.$('walk-reset').hidden = false;
     this.$('walk-exit').hidden = false;
     this.$('walk-hint').hidden = false;
     this.$('walk-mode').textContent = '🚶 걸어보기 중 (클릭 시 종료)';
     this.$('walk-mode').classList.add('primary');
     this.notice('직접 걸어보기 모드가 켜졌습니다. WASD 또는 방향키로 지형과 교량을 점검하세요.');
    }else{
     this.walkPos = null;
     if(this.view){
      this.view.editorWalk = false;
      this.view.editorWalkPos = null;
     }
     this.$('walk-reset').hidden = true;
     this.$('walk-exit').hidden = true;
     this.$('walk-hint').hidden = true;
     this.$('walk-mode').textContent = '🚶 직접 걸어보기 (개인 체험)';
     this.$('walk-mode').classList.remove('primary');
     this.notice('걸어보기를 종료하고 편집 모드로 돌아왔습니다.');
    }
    this.render();
   }

   moveWalkAvatar(dx, dz){
    if(!this.walkMode || !this.walkPos) return;
    const world = L.worldFor(this.lesson);
    const speed = 1.2;
    const target = { x: this.walkPos.x + dx * speed, z: this.walkPos.z + dz * speed };
    if(L.canStep(this.lesson, this.walkPos, target)){
     this.walkPos.x = target.x;
     this.walkPos.z = target.z;
     this.walkPos.y = M.heightAt(world, target.x, target.z);
     if(dx || dz) this.walkPos.heading = Math.atan2(dx, dz);
     if(this.view) this.view.editorWalkPos = this.walkPos;
     this.render();
    }
   }
`;

// Insert methods into MapEditor class
if (!code.includes('snapInputPosition(x, z, event')) {
  code = code.replace('dispose(){', roadToolsImplementation + '\n   dispose(){');
}

// Update single() to handle road-straight, road-curve, road-grid, road-parallel, road-circle, and landmarks
const oldRoadSegmentBlock = `   if(tool==='road-segment'){
     if(next.schema!==2)throw Error('새 지형으로 복사한 뒤 사용해 주세요.');
     const graph=this.ensureManualRoad(next);
     let best=null;
     for(const n of graph.nodes){const d=Math.hypot(n.x-x,n.z-z);if(d<6&&(!best||d<best.d))best={node:n,d};}
     if(!best)throw Error('연결할 도로 노드 가까이를 클릭해 주세요.');
     if(!this.roadDraft){
      this.roadDraft={from:best.node.id,step:1};this.roadHint();this.notice('직선 도로를 연결할 도착 노드를 클릭하세요.');this.draw();return;
     }
     if(this.roadDraft.from===best.node.id)throw Error('서로 다른 두 노드를 선택해 주세요.');
     const width=Number(this.$('river-width').value)||6.4;
     graph.segments.push({id:'s-'+crypto.randomUUID().slice(0,8),from:this.roadDraft.from,to:best.node.id,width});
     this.roadDraft=null;this.roadHint();
     this.commit(next,'두 노드를 직선 도로 구간으로 연결했습니다.');return;}
   if(tool==='road-curve'){
     if(next.schema!==2)throw Error('새 지형으로 복사한 뒤 사용해 주세요.');
     const graph=this.ensureManualRoad(next);
     if(!this.roadDraft){
      let best=null;for(const n of graph.nodes){const d=Math.hypot(n.x-x,n.z-z);if(d<6&&(!best||d<best.d))best={node:n,d};}
      if(!best)throw Error('곡선 도로의 시작 노드를 클릭해 주세요.');
      this.roadDraft={from:best.node.id,step:1};this.roadHint();this.notice('곡선의 휨 제어점을 클릭하세요.');this.draw();return;
     }
     if(this.roadDraft.step===1){
      this.roadDraft.control={x:Math.round(x*10)/10,z:Math.round(z*10)/10};
      this.roadDraft.step=2;this.roadHint();this.notice('곡선 도로의 도착 노드를 클릭하세요.');this.draw();return;
     }
     let best=null;for(const n of graph.nodes){const d=Math.hypot(n.x-x,n.z-z);if(d<6&&(!best||d<best.d))best={node:n,d};}
     if(!best)throw Error('곡선 도로의 도착 노드 가까이를 클릭해 주세요.');
     if(this.roadDraft.from===best.node.id)throw Error('시작점과 다른 도착 노드를 클릭해 주세요.');
     const width=Number(this.$('river-width').value)||6.4;
     graph.segments.push({id:'s-'+crypto.randomUUID().slice(0,8),from:this.roadDraft.from,to:best.node.id,width,controlPoints:[this.roadDraft.control]});
     this.roadDraft=null;this.roadHint();
     this.commit(next,'곡선 도로 구간을 연결했습니다.');return;}`;

const newRoadToolsBlock = `   if(tool==='road-straight'||tool==='road-segment'){
     if(next.schema!==2)throw Error('새 지형으로 복사한 뒤 사용해 주세요.');
     const graph=this.ensureManualRoad(next);
     const snapped=this.snapInputPosition(x,z,window.event,{startNode:this.roadDraft?.startNode});
     const elev=Number(this.$('road-elevation')?.value)||0;
     if(!this.roadDraft){
      let startNode=snapped.node;
      if(!startNode){
       startNode={id:'n-'+crypto.randomUUID().slice(0,8),x:snapped.x,y:elev,z:snapped.z};
       graph.nodes.push(startNode);
      }
      this.roadDraft={startNode,from:startNode.id,step:1};
      this.roadHint();this.notice('직선 도로의 끝점을 클릭하세요 (Esc 취소).');this.draw();return;
     }
     let endNode=snapped.node;
     if(!endNode){
      endNode={id:'n-'+crypto.randomUUID().slice(0,8),x:snapped.x,y:elev,z:snapped.z};
      graph.nodes.push(endNode);
     }
     if(this.roadDraft.from===endNode.id)throw Error('시작점과 다른 끝점을 선택해 주세요.');
     const width=Number(this.$('river-width').value)||6.4;
     const added=this.addRoadSegmentWithAutoJunction(graph,this.roadDraft.startNode,endNode,width,false);
     const continuous=this.$('road-continuous')?.checked;
     this.roadDraft=continuous?{startNode:endNode,from:endNode.id,step:1}:null;
     this.roadHint();
     this.commit(next,'직선 도로를 연결했습니다.',{addedEdge:added.segments[0]});return;}
   if(tool==='road-curve'){
     if(next.schema!==2)throw Error('새 지형으로 복사한 뒤 사용해 주세요.');
     const graph=this.ensureManualRoad(next);
     const elev=Number(this.$('road-elevation')?.value)||0;
     const snapped=this.snapInputPosition(x,z,window.event,{startNode:this.roadDraft?.startNode,lastHeading:this.roadDraft?.lastHeading});
     if(!this.roadDraft){
      let startNode=snapped.node;
      if(!startNode){
       startNode={id:'n-'+crypto.randomUUID().slice(0,8),x:snapped.x,y:elev,z:snapped.z};
       graph.nodes.push(startNode);
      }
      this.roadDraft={startNode,from:startNode.id,step:1};
      this.roadHint();this.notice('곡선의 휨 제어점을 클릭하세요.');this.draw();return;
     }
     if(this.roadDraft.step===1){
      this.roadDraft.control={x:snapped.x,z:snapped.z};
      this.roadDraft.step=2;this.roadHint();this.notice('곡선 도로의 도착점을 클릭하세요 (우클릭 이전 단계).');this.draw();return;
     }
     let endNode=snapped.node;
     if(!endNode){
      endNode={id:'n-'+crypto.randomUUID().slice(0,8),x:snapped.x,y:elev,z:snapped.z};
      graph.nodes.push(endNode);
     }
     if(this.roadDraft.from===endNode.id)throw Error('시작점과 다른 도착점을 클릭해 주세요.');
     const width=Number(this.$('river-width').value)||6.4;
     const added=this.addRoadSegmentWithAutoJunction(graph,this.roadDraft.startNode,endNode,width,true,[this.roadDraft.control]);
     const continuous=this.$('road-continuous')?.checked;
     const heading=Math.atan2(endNode.x-this.roadDraft.control.x,endNode.z-this.roadDraft.control.z);
     this.roadDraft=continuous?{startNode:endNode,from:endNode.id,step:1,lastHeading:heading}:null;
     this.roadHint();
     this.commit(next,'곡선 도로 구간을 연결했습니다.',{addedEdge:added.segments[0]});return;}
   if(tool==='road-grid'){
     if(next.schema!==2)throw Error('새 지형으로 복사한 뒤 사용해 주세요.');
     const graph=this.ensureManualRoad(next);
     if(!this.roadDraft){
      this.roadDraft={start:{x:Math.round(x/12)*12,z:Math.round(z/12)*12},step:1};
      this.notice('격자 구획의 반대쪽 대각 모퉁이를 클릭하세요.');this.draw();return;
     }
     const x1=Math.min(this.roadDraft.start.x,Math.round(x/12)*12),x2=Math.max(this.roadDraft.start.x,Math.round(x/12)*12);
     const z1=Math.min(this.roadDraft.start.z,Math.round(z/12)*12),z2=Math.max(this.roadDraft.start.z,Math.round(z/12)*12);
     this.roadDraft=null;
     const width=Number(this.$('river-width').value)||6.4;
     const getNode=(gx,gz)=>{
      let n=graph.nodes.find(item=>Math.hypot(item.x-gx,item.z-gz)<1);
      if(!n){n={id:'n-'+crypto.randomUUID().slice(0,8),x:gx,y:0,z:gz};graph.nodes.push(n);}
      return n;
     };
     for(let gx=x1;gx<=x2;gx+=12){
      for(let gz=z1;gz<z2;gz+=12){
       const nA=getNode(gx,gz),nB=getNode(gx,gz+12);
       if(!graph.segments.some(s=>(s.from===nA.id&&s.to===nB.id)||(s.from===nB.id&&s.to===nA.id))){
        graph.segments.push({id:'s-'+crypto.randomUUID().slice(0,8),from:nA.id,to:nB.id,width,type:'ground'});
       }
      }
     }
     for(let gz=z1;gz<=z2;gz+=12){
      for(let gx=x1;gx<x2;gx+=12){
       const nA=getNode(gx,gz),nB=getNode(gx+12,gz);
       if(!graph.segments.some(s=>(s.from===nA.id&&s.to===nB.id)||(s.from===nB.id&&s.to===nA.id))){
        graph.segments.push({id:'s-'+crypto.randomUUID().slice(0,8),from:nA.id,to:nB.id,width,type:'ground'});
       }
      }
     }
     this.commit(next,'사각 격자 구획 도로망을 생성했습니다.');return;}
   if(tool==='road-circle'){
     if(next.schema!==2)throw Error('새 지형으로 복사한 뒤 사용해 주세요.');
     const graph=this.ensureManualRoad(next);
     const radius=24,sides=8,cx=Math.round(x*10)/10,cz=Math.round(z*10)/10;
     const width=Number(this.$('river-width').value)||6.4,elev=Number(this.$('road-elevation')?.value)||0;
     const cNodes=[];
     for(let i=0;i<sides;i++){
      const a=i/sides*Math.PI*2;
      const px=Math.round((cx+Math.cos(a)*radius)*10)/10,pz=Math.round((cz+Math.sin(a)*radius)*10)/10;
      const n={id:'n-'+crypto.randomUUID().slice(0,8),x:px,y:elev,z:pz};
      graph.nodes.push(n);cNodes.push(n);
     }
     for(let i=0;i<sides;i++){
      const nA=cNodes[i],nB=cNodes[(i+1)%sides];
      const midA=(i+0.5)/sides*Math.PI*2;
      const ctrl={x:Math.round((cx+Math.cos(midA)*radius*1.08)*10)/10,z:Math.round((cz+Math.sin(midA)*radius*1.08)*10)/10};
      graph.segments.push({id:'s-'+crypto.randomUUID().slice(0,8),from:nA.id,to:nB.id,width,type:elev>=4?'bridge':'ground',controlPoints:[ctrl]});
     }
     this.commit(next,'원형 회전교차로를 생성했습니다.');return;}`;

if (code.includes(oldRoadSegmentBlock)) {
  code = code.replace(oldRoadSegmentBlock, newRoadToolsBlock);
}

// 7. Update landmark tool to create if missing, or update position if present
const oldLandmarkTool = `if(tool.startsWith('landmark:')){const target=next.landmarks.find(p=>p.id===tool.split(':')[1]);target.x=Math.round(x*10)/10;target.z=Math.round(z*10)/10;}`;
const newLandmarkTool = `if(tool.startsWith('landmark:')){
     const poiId=tool.split(':')[1];
     next.landmarks=next.landmarks||[];
     let target=next.landmarks.find(p=>p.id===poiId);
     if(!target){
      const poiSpec=L.POIS.find(p=>p.id===poiId)||{name:poiId};
      target={id:poiId,name:poiSpec.name,x:Math.round(x*10)/10,z:Math.round(z*10)/10};
      next.landmarks.push(target);
     }else{
      target.x=Math.round(x*10)/10;target.z=Math.round(z*10)/10;
     }
     this.commit(next,target.name+' 위치를 지정했습니다.');return;}`;

if (code.includes(oldLandmarkTool)) {
  code = code.replace(oldLandmarkTool, newLandmarkTool);
}

// 8. Add event listeners for contextmenu (right click step back), walk-mode buttons, and elevation controls
const oldCancelListeners = `   this.$('river-finish').addEventListener('click',safe(()=>this.finishRiver()));
   this.$('river-cancel').addEventListener('click',()=>this.cancelRiver(true));
   this.$('road-cancel').addEventListener('click',()=>this.cancelRoad(true));`;

const newCancelListeners = `   this.$('river-finish').addEventListener('click',safe(()=>this.finishRiver()));
   this.$('river-cancel').addEventListener('click',()=>this.cancelRiver(true));
   this.$('road-cancel').addEventListener('click',()=>this.cancelRoad(true));
   this.$('road-step-back')?.addEventListener('click',()=>this.handleCancelStep());
   this.$('road-elev-up')?.addEventListener('click',()=>{const el=this.$('road-elevation');if(el)el.value=Math.min(24,(Number(el.value)||0)+2);this.draw();});
   this.$('road-elev-down')?.addEventListener('click',()=>{const el=this.$('road-elevation');if(el)el.value=Math.max(0,(Number(el.value)||0)-2);this.draw();});
   this.$('road-elev-zero')?.addEventListener('click',()=>{const el=this.$('road-elevation');if(el)el.value=0;this.draw();});
   this.$('walk-mode')?.addEventListener('click',()=>this.toggleWalkMode());
   this.$('walk-reset')?.addEventListener('click',()=>{if(this.walkPos){this.walkPos.x=0;this.walkPos.z=0;this.walkPos.y=M.heightAt(L.worldFor(this.lesson),0,0);if(this.view)this.view.editorWalkPos=this.walkPos;this.render();this.notice('광장(0, 0)으로 복귀했습니다.');}});
   this.$('walk-exit')?.addEventListener('click',()=>this.toggleWalkMode(false));
   this.canvas.addEventListener('contextmenu',event=>{event.preventDefault();this.handleCancelStep();});`;

if (code.includes(oldCancelListeners)) {
  code = code.replace(oldCancelListeners, newCancelListeners);
}

// 9. Add key listener for Walk Mode (WASD / Arrows)
const oldKeyDown = "   this.canvas.addEventListener('keydown',event=>{";
const newKeyDown = `   window.addEventListener('keydown',event=>{
    if(this.walkMode){
     const walkDirs={KeyW:[0,-1],ArrowUp:[0,-1],KeyS:[0,1],ArrowDown:[0,1],KeyA:[-1,0],ArrowLeft:[-1,0],KeyD:[1,0],ArrowRight:[1,0]};
     if(walkDirs[event.code]){event.preventDefault();this.moveWalkAvatar(walkDirs[event.code][0],walkDirs[event.code][1]);return;}
    }
   });
   this.canvas.addEventListener('keydown',event=>{`;

if (code.includes(oldKeyDown)) {
  code = code.replace(oldKeyDown, newKeyDown);
}

// 10. In draw(), render live preview for road drawing (distance, slope, elevation, valid/invalid line)
const drawRoadDraftFind = "if(this.roadDraft?.control){\n     ctx.fillStyle='#d9753b';ctx.fillRect(px(this.roadDraft.control.x)-3,pz(this.roadDraft.control.z)-3,6,6);\n    }";
const drawRoadDraftReplace = `if(this.roadDraft?.control){\n     ctx.fillStyle='#d9753b';ctx.fillRect(px(this.roadDraft.control.x)-3,pz(this.roadDraft.control.z)-3,6,6);\n    }
    if(this.roadDraft&&this.hoverPoint){
      const sNode=this.roadDraft.startNode;
      const snapped=this.snapInputPosition(this.hoverPoint.x,this.hoverPoint.z,null,{startNode:sNode});
      const elev=Number(this.$('road-elevation')?.value)||0;
      const len=Math.hypot(snapped.x-sNode.x,snapped.z-sNode.z);
      const yA=sNode.y||0, yB=elev;
      const slope=len>0.1?(Math.abs(yB-yA)/len*100):0;
      const valid=slope<=55&&len>=2;
      ctx.save();
      ctx.strokeStyle=valid?(elev>=4?'#3898ec':'#27ae60'):'#e74c3c';
      ctx.lineWidth=4;ctx.setLineDash([4,4]);
      ctx.beginPath();ctx.moveTo(px(sNode.x),pz(sNode.z));
      if(this.roadDraft.control){
        ctx.quadraticCurveTo(px(this.roadDraft.control.x),pz(this.roadDraft.control.z),px(snapped.x),pz(snapped.z));
      }else{
        ctx.lineTo(px(snapped.x),pz(snapped.z));
      }
      ctx.stroke();ctx.restore();
      const stat=this.$('road-stat');
      if(stat){
        stat.textContent='길이: '+len.toFixed(1)+'m · 높이: '+elev+'m · 경사: '+slope.toFixed(1)+'% '+(valid?'(설치 가능)':'(설치 불가: 경사 55% 초과 또는 거리 부족)');
        stat.style.color=valid?'#27ae60':'#e74c3c';
      }
    }`;

if (code.includes(drawRoadDraftFind)) {
  code = code.replace(drawRoadDraftFind, drawRoadDraftReplace);
}

fs.writeFileSync(editorPath, code, 'utf8');
console.log('src/map-editor.js fully updated with road tools, walk mode, and auto junctions.');
