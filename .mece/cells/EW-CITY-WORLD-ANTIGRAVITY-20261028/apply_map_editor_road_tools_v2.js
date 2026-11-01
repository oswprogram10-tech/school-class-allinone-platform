const fs = require('fs');
const path = require('path');

const editorPath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/src/map-editor.js');
let code = fs.readFileSync(editorPath, 'utf8').replaceAll('\r\n', '\n');

// 1. Pointerdown listener replacement
const oldPointerDownStart = `this.canvas.addEventListener('pointerdown',event=>{event.preventDefault();const point=this.pointer(event);if(this.pickingProcessFocus){`;
const oldPointerDownEnd = `if(this.isBrush()){this.stroke={before:L.clone(this.lesson),visited:new Set(),id:event.pointerId};this.canvas.setPointerCapture(event.pointerId);this.paint(point.x,point.z);}else safe(()=>this.single(point.x,point.z))();});`;

const pStartIdx = code.indexOf(oldPointerDownStart);
if (pStartIdx === -1) {
  console.error('pStartIdx not found');
  process.exit(1);
}
const pEndIdx = code.indexOf(oldPointerDownEnd, pStartIdx);
if (pEndIdx === -1) {
  console.error('pEndIdx not found');
  process.exit(1);
}
const fullOldPointerDown = code.slice(pStartIdx, pEndIdx + oldPointerDownEnd.length);

const newPointerDown = `this.canvas.addEventListener('pointerdown',event=>{
    if(event.button===2){event.preventDefault();this.handleCancelStep();return;}
    event.preventDefault();const point=this.pointer(event);
    if(this.pickingProcessFocus){this.pickingProcessFocus=false;this.$('pl-focus-x').value=Math.round(point.x*10)/10;this.$('pl-focus-z').value=Math.round(point.z*10)/10;this.$('pl-focus-hint').textContent='좌표 ('+Math.round(point.x*10)/10+', '+Math.round(point.z*10)/10+')를 지정했습니다. 초안 반영을 눌러 저장하세요.';this.notice('관찰 중심 좌표를 ('+Math.round(point.x*10)/10+', '+Math.round(point.z*10)/10+')로 지정했습니다.');this.draw();return;}
    const currentTool=this.$('tool').value;
    if(['road-straight','road-curve','road-grid','road-parallel','road-circle','road-segment','road-node','road-delete'].includes(currentTool)){
      safe(()=>this.handleRoadToolClick(point.x,point.z,event.shiftKey))();
      return;
    }
    if(currentTool==='road-sketch'){safe(()=>this.beginRoadSketch(point.x,point.z,event.pointerId))();return;}
    if(currentTool==='river-move'){this.beginRiverDrag(point.x,point.z,event.pointerId);return;}
    if(currentTool==='road-node'&&this.beginRoadDrag(point.x,point.z,event.pointerId))return;
    if(this.isBrush()){this.stroke={before:L.clone(this.lesson),visited:new Set(),id:event.pointerId};this.canvas.setPointerCapture(event.pointerId);this.paint(point.x,point.z);}else safe(()=>this.single(point.x,point.z))();
   });
   this.canvas.addEventListener('contextmenu',event=>{event.preventDefault();this.handleCancelStep();});`;

code = code.replace(fullOldPointerDown, newPointerDown);

// 2. single(x, z) intercept
const oldSingle = `single(x,z){if(!Number.isFinite(x)||!Number.isFinite(z))throw Error('좌표를 확인해 주세요.');const tool=this.$('tool').value,info=this.toolInfo();`;
const newSingle = `single(x,z){if(!Number.isFinite(x)||!Number.isFinite(z))throw Error('좌표를 확인해 주세요.');const tool=this.$('tool').value,info=this.toolInfo();
   if(['road-straight','road-curve','road-grid','road-parallel','road-circle','road-segment','road-node','road-delete'].includes(tool)){
     this.handleRoadToolClick(x,z,false);
     return;
   }`;
if (!code.includes(oldSingle)) {
  console.error('oldSingle not found');
  process.exit(1);
}
code = code.replace(oldSingle, newSingle);

// 3. In draw(), add this.drawRoadPreview(t,px,pz,world)
const oldManualRoadGuide = `   // Manual road node indicators and draft guide
   if(world.map?.roadMode==='manual'||this.$('tool').value.startsWith('road-')){
    for(const n of world.nodes){
     const isDraftFrom=this.roadDraft?.from===n.id;
     ctx.fillStyle=isDraftFrom?'#2ca5b8':'#4c6050';
     ctx.beginPath();ctx.arc(px(n.x),pz(n.z),isDraftFrom?5:3.6,0,Math.PI*2);ctx.fill();
     ctx.strokeStyle='#ffffff';ctx.lineWidth=1.5;ctx.stroke();
    }
    if(this.roadDraft?.control){
     ctx.fillStyle='#d9753b';ctx.fillRect(px(this.roadDraft.control.x)-3,pz(this.roadDraft.control.z)-3,6,6);
    }
   }`;

const newManualRoadGuide = `   // Manual road node indicators and draft guide
   if(world.map?.roadMode==='manual'||this.$('tool').value.startsWith('road-')){
    for(const n of world.nodes){
     const isDraftFrom=this.roadDraft?.from===n.id;
     ctx.fillStyle=isDraftFrom?'#2ca5b8':'#4c6050';
     ctx.beginPath();ctx.arc(px(n.x),pz(n.z),isDraftFrom?5:3.6,0,Math.PI*2);ctx.fill();
     ctx.strokeStyle='#ffffff';ctx.lineWidth=1.5;ctx.stroke();
    }
    if(this.roadDraft?.control){
     ctx.fillStyle='#d9753b';ctx.fillRect(px(this.roadDraft.control.x)-3,pz(this.roadDraft.control.z)-3,6,6);
    }
    this.drawRoadPreview(t,px,pz,world);
   }`;

if (!code.includes(oldManualRoadGuide)) {
  console.error('oldManualRoadGuide not found');
  process.exit(1);
}
code = code.replace(oldManualRoadGuide, newManualRoadGuide);

// 4. Replace helper block from snapInputPosition to dispose
const helperStartIdx = code.indexOf('   snapInputPosition(');
if (helperStartIdx === -1) {
  console.error('helperStartIdx not found');
  process.exit(1);
}
const disposeIdx = code.indexOf('   dispose(){this.entryDisposed=true;', helperStartIdx);
if (disposeIdx === -1) {
  console.error('disposeIdx not found');
  process.exit(1);
}

const newHelperMethods = `   snapInputPosition(rawX, rawZ, shiftKey=false){
    if(shiftKey || this.$('snap')?.checked === false){
      return { x: Math.round(rawX*10)/10, z: Math.round(rawZ*10)/10 };
    }
    const world = L.worldFor(this.lesson);
    const graph = this.lesson.map?.roadGraph;

    // 1. Snap to road node or road segment
    if(this.$('snap-road')?.checked !== false && graph?.nodes){
      let bestNode = null;
      for(const n of graph.nodes){
        const d = Math.hypot(n.x - rawX, n.z - rawZ);
        if(d <= 5.0 && (!bestNode || d < bestNode.d)) bestNode = { node: n, d };
      }
      if(bestNode) return { x: bestNode.node.x, z: bestNode.node.z, node: bestNode.node };

      if(world.segments){
        let bestEdge = null;
        for(const edge of world.segments){
          const d = M.edgeDistance(rawX, rawZ, edge);
          if(d <= (edge.width || 6.4)/2 + 1.5 && (!bestEdge || d < bestEdge.d)){
            const proj = M.polylineDistance(rawX, rawZ, (edge.points && edge.points.length>=2)?edge.points:[edge.a, edge.b]);
            bestEdge = { edge, d, x: proj.x, z: proj.z };
          }
        }
        if(bestEdge) return { x: Math.round(bestEdge.x*10)/10, z: Math.round(bestEdge.z*10)/10 };
      }
    }

    // 2. Snap to tangent (if continuing road)
    if(this.$('snap-tangent')?.checked && this.roadDraft?.start){
      const dx = rawX - this.roadDraft.start.x, dz = rawZ - this.roadDraft.start.z;
      const dist = Math.hypot(dx, dz);
      if(dist > 3 && this.$('snap-angle')?.checked){
        const angle = Math.atan2(dz, dx);
        const snapAngle = Math.round(angle / (Math.PI / 12)) * (Math.PI / 12);
        return {
          x: Math.round((this.roadDraft.start.x + Math.cos(snapAngle) * dist)*10)/10,
          z: Math.round((this.roadDraft.start.z + Math.sin(snapAngle) * dist)*10)/10
        };
      }
    }

    // 3. Snap to grid (6 units)
    if(this.$('snap-grid')?.checked){
      return { x: Math.round(rawX / 6) * 6, z: Math.round(rawZ / 6) * 6 };
    }

    return { x: Math.round(rawX*10)/10, z: Math.round(rawZ*10)/10 };
   }

   findOrCreateNode(graph, x, z, y=0, forceNew=false){
    if(!forceNew){
      let best = null;
      for(const n of graph.nodes){
        const d = Math.hypot(n.x - x, n.z - z);
        const yDiff = Math.abs((n.y || 0) - y);
        if(d <= 3.0 && yDiff <= 0.5 && (!best || d < best.d)) best = { node: n, d };
      }
      if(best) return best.node;
    }
    if(graph.nodes.length >= 100) throw Error('도로 노드 한도(100개)에 도달했습니다. 기존 도로를 정리해 주세요.');
    const nid = 'n-' + crypto.randomUUID().slice(0, 8);
    const node = { id: nid, x: Math.round(x*10)/10, y: Math.round(y*10)/10, z: Math.round(z*10)/10 };
    graph.nodes.push(node);
    return node;
   }

   addRoadSegmentWithAutoJunction(graph, aNode, bNode, width, isCurve=false, controlPoints=null){
    if(graph.nodes.length >= 100 || graph.segments.length >= 120){
      throw Error('도로망 편집 한도(노드 100개, 구간 120개)에 도달했습니다. 기존 도로를 정리해 주세요.');
    }
    const len = Math.hypot(bNode.x - aNode.x, bNode.z - aNode.z);
    if(len < 1.5) throw Error('도로 구간 길이가 너무 짧습니다 (최소 1.5단위).');
    const yA = aNode.y || 0, yB = bNode.y || 0;
    const slope = Math.abs(yB - yA) / len;
    if(slope > 0.55) throw Error('ROAD_TOO_STEEP');
    const segType = Math.abs(yB - yA) > 0.25 ? 'ramp' : (yA >= 4.0 && yB >= 4.0 ? 'bridge' : 'ground');

    // Helper: 2D segment intersection
    const segmentIntersect = (p1, p2, p3, p4) => {
      const d1x = p2.x - p1.x, d1z = p2.z - p1.z;
      const d2x = p4.x - p3.x, d2z = p4.z - p3.z;
      const cross = d1x * d2z - d1z * d2x;
      if(Math.abs(cross) < 1e-7) return null;
      const dx = p3.x - p1.x, dz = p3.z - p1.z;
      const t1 = (dx * d2z - dz * d2x) / cross;
      const t2 = (dx * d1z - dz * d1x) / cross;
      if(t1 >= 0 && t1 < 1.0 && t2 >= 0 && t2 < 1.0){
        return { t1, t2, x: p1.x + d1x * t1, z: p1.z + d1z * t1 };
      }
      return null;
    };

    const sampleSeg = (n1, n2, cpList, N=24) => {
      const pts = [];
      for(let i=0; i<=N; i++){
        const t = i / N;
        if(cpList && cpList.length >= 1){
          const cp = cpList[0];
          const u = 1 - t;
          pts.push({ x: u*u*n1.x + 2*u*t*cp.x + t*t*n2.x, z: u*u*n1.z + 2*u*t*cp.z + t*t*n2.z, t });
        }else{
          pts.push({ x: n1.x + (n2.x - n1.x)*t, z: n1.z + (n2.z - n1.z)*t, t });
        }
      }
      return pts;
    };

    const splitQuad = (p0, p1, p2, t) => {
      const p01 = { x: (1-t)*p0.x + t*p1.x, z: (1-t)*p0.z + t*p1.z };
      const p12 = { x: (1-t)*p1.x + t*p2.x, z: (1-t)*p1.z + t*p2.z };
      const pSplit = { x: (1-t)*p01.x + t*p12.x, z: (1-t)*p01.z + t*p12.z };
      return {
        left: { a: p0, b: pSplit, cp: p01 },
        right: { a: pSplit, b: p2, cp: p12 }
      };
    };

    const isNewCurve = Boolean(isCurve && controlPoints && controlPoints.length >= 1);
    const newPoly = isNewCurve ? sampleSeg(aNode, bNode, controlPoints, 24) : null;

    const hits = [];
    for(const oldSeg of [...graph.segments]){
      if(oldSeg.from === aNode.id || oldSeg.to === aNode.id || oldSeg.from === bNode.id || oldSeg.to === bNode.id) continue;
      const oA = graph.nodes.find(n => n.id === oldSeg.from), oB = graph.nodes.find(n => n.id === oldSeg.to);
      if(!oA || !oB) continue;

      const isOldCurve = Boolean(oldSeg.controlPoints && oldSeg.controlPoints.length >= 1);

      if(!isNewCurve && !isOldCurve){
        const hit = segmentIntersect(aNode, bNode, oA, oB);
        if(hit && hit.t1 > 0.01 && hit.t1 < 0.99 && hit.t2 > 0.01 && hit.t2 < 0.99){
          const yNew = yA + (yB - yA) * hit.t1;
          const yOld = (oA.y || 0) + ((oB.y || 0) - (oA.y || 0)) * hit.t2;
          const diff = Math.abs(yNew - yOld);
          if(diff > 0.25 && diff < 4.0){
            throw Error('교차 지점 도로 간 높이차(0.25~4.0)가 불충분하여 충돌합니다. 입체교차를 위해 높이를 4단위 이상 띄우거나 같은 높이로 맞추세요.');
          }
          if(diff <= 0.25){
            hits.push({ oldSeg, oA, oB, tNew: hit.t1, tOld: hit.t2, x: hit.x, z: hit.z, y: (yNew + yOld)/2 });
          }
        }
      }else{
        const pA = isNewCurve ? newPoly : [aNode, bNode];
        const pB = isOldCurve ? sampleSeg(oA, oB, oldSeg.controlPoints, 24) : [oA, oB];
        for(let i=0; i<pA.length-1; i++){
          for(let j=0; j<pB.length-1; j++){
            const hit = segmentIntersect(pA[i], pA[i+1], pB[j], pB[j+1]);
            if(hit){
              const tNew = (i + hit.t1) / (pA.length - 1);
              const tOld = (j + hit.t2) / (pB.length - 1);
              if(tNew > 0.01 && tNew < 0.99 && tOld > 0.01 && tOld < 0.99){
                const yNew = yA + (yB - yA) * tNew;
                const yOld = (oA.y || 0) + ((oB.y || 0) - (oA.y || 0)) * tOld;
                const diff = Math.abs(yNew - yOld);
                if(diff > 0.25 && diff < 4.0){
                  throw Error('교차 지점 도로 간 높이차(0.25~4.0)가 불충분하여 충돌합니다. 입체교차를 위해 높이를 4단위 이상 띄우거나 같은 높이로 맞추세요.');
                }
                if(diff <= 0.25 && !hits.some(h => Math.hypot(h.x - hit.x, h.z - hit.z) < 0.2)){
                  hits.push({ oldSeg, oA, oB, tNew, tOld, x: hit.x, z: hit.z, y: (yNew + yOld)/2 });
                }
              }
            }
          }
        }
      }
    }

    if(hits.length === 0){
      const seg = { id: 's-' + crypto.randomUUID().slice(0,8), from: aNode.id, to: bNode.id, width, type: segType };
      if(isCurve && controlPoints?.length) seg.controlPoints = controlPoints;
      graph.segments.push(seg);
      return { nodes: [], segments: [seg] };
    }

    hits.sort((a, b) => a.tNew - b.tNew);

    if(graph.nodes.length + hits.length > 100 || graph.segments.length + hits.length * 2 > 120){
      throw Error('도로망 편집 한도(노드 100개, 구간 120개)를 초과합니다.');
    }

    for(const h of hits){
      const jNode = { id: 'n-' + crypto.randomUUID().slice(0,8), x: Math.round(h.x*10)/10, y: Math.round(h.y*10)/10, z: Math.round(h.z*10)/10 };
      graph.nodes.push(jNode);
      h.jNode = jNode;
      const sIdx = graph.segments.findIndex(s => s.id === h.oldSeg.id);
      if(sIdx !== -1){
        const old = graph.segments[sIdx];
        const segA = { id: 's-' + crypto.randomUUID().slice(0,8), from: old.from, to: jNode.id, width: old.width, type: old.type };
        const segB = { id: 's-' + crypto.randomUUID().slice(0,8), from: jNode.id, to: old.to, width: old.width, type: old.type };
        if(old.controlPoints && old.controlPoints.length >= 1){
          const split = splitQuad(h.oA, old.controlPoints[0], h.oB, h.tOld);
          segA.controlPoints = [{ x: Math.round(split.left.cp.x*10)/10, z: Math.round(split.left.cp.z*10)/10 }];
          segB.controlPoints = [{ x: Math.round(split.right.cp.x*10)/10, z: Math.round(split.right.cp.z*10)/10 }];
        }
        graph.segments.splice(sIdx, 1, segA, segB);
      }
    }

    let prev = aNode;
    let curP0 = aNode, curP1 = controlPoints?.[0], curP2 = bNode;
    let curT = 0;
    const newAddedSegs = [];

    for(let i=0; i<hits.length; i++){
      const curJ = hits[i].jNode;
      const s = { id: 's-' + crypto.randomUUID().slice(0,8), from: prev.id, to: curJ.id, width, type: segType };
      if(isNewCurve){
        const localT = (hits[i].tNew - curT) / (1 - curT);
        const split = splitQuad(curP0, curP1, curP2, localT);
        s.controlPoints = [{ x: Math.round(split.left.cp.x*10)/10, z: Math.round(split.left.cp.z*10)/10 }];
        curP0 = split.right.a;
        curP1 = split.right.cp;
        curP2 = split.right.b;
        curT = hits[i].tNew;
      }
      graph.segments.push(s);
      newAddedSegs.push(s);
      prev = curJ;
    }
    const lastSeg = { id: 's-' + crypto.randomUUID().slice(0,8), from: prev.id, to: bNode.id, width, type: segType };
    if(isNewCurve){
      lastSeg.controlPoints = [{ x: Math.round(curP1.x*10)/10, z: Math.round(curP1.z*10)/10 }];
    }
    graph.segments.push(lastSeg);
    newAddedSegs.push(lastSeg);

    return { nodes: hits.map(h => h.jNode), segments: newAddedSegs };
   }

   handleRoadToolClick(rawX, rawZ, shiftKey=false){
    if(this.lesson.schema!==2)throw Error('새 지형으로 복사한 뒤 사용해 주세요.');
    const next=L.clone(this.lesson);
    const graph=this.ensureManualRoad(next);
    const tool=this.$('tool').value;
    const snapped=this.snapInputPosition(rawX, rawZ, shiftKey);
    const elev=Number(this.$('road-elevation')?.value||0);
    const width=Number(this.$('river-width')?.value||6.4);
    const isContinuous=Boolean(this.$('road-continuous')?.checked);

    if(tool==='road-straight'||tool==='road-segment'){
      if(!this.roadDraft||this.roadDraft.tool!=='road-straight'){
        this.roadDraft={tool:'road-straight',start:snapped,step:1};
        this.roadHint();
        this.notice('직선 도로를 연결할 도착 위치를 클릭하세요. (우클릭: 취소, Esc: 전체 취소)');
        this.draw();
        return;
      }
      const startPt=this.roadDraft.start, endPt=snapped;
      const len=Math.hypot(endPt.x-startPt.x, endPt.z-startPt.z);
      if(len<1.5)throw Error('도로 길이가 너무 짧습니다 (최소 1.5단위).');
      
      const sNode=this.findOrCreateNode(graph, startPt.x, startPt.z, elev);
      const eNode=this.findOrCreateNode(graph, endPt.x, endPt.z, elev);
      if(sNode.id===eNode.id)throw Error('시작점과 다른 위치를 클릭해 주세요.');

      this.addRoadSegmentWithAutoJunction(graph, sNode, eNode, width, false, null);
      if(isContinuous){
        this.roadDraft={tool:'road-straight',start:{x:eNode.x,z:eNode.z,id:eNode.id},step:1};
        this.roadHint();
        this.notice('다음 직선 도로의 끝점을 연속해서 클릭하세요.');
      }else{
        this.roadDraft=null;
        this.roadHint();
      }
      this.commit(next,'직선 도로를 배치했습니다.');
      return;
    }

    if(tool==='road-curve'){
      if(!this.roadDraft||this.roadDraft.tool!=='road-curve'){
        this.roadDraft={tool:'road-curve',start:snapped,step:1};
        this.roadHint();
        this.notice('곡선의 휨 제어점을 클릭하세요. (우클릭: 취소, Esc: 전체 취소)');
        this.draw();
        return;
      }
      if(this.roadDraft.step===1){
        this.roadDraft.control=snapped;
        this.roadDraft.step=2;
        this.roadHint();
        this.notice('곡선 도로의 도착 위치를 클릭하세요.');
        this.draw();
        return;
      }
      const startPt=this.roadDraft.start, controlPt=this.roadDraft.control, endPt=snapped;
      const sNode=this.findOrCreateNode(graph, startPt.x, startPt.z, elev);
      const eNode=this.findOrCreateNode(graph, endPt.x, endPt.z, elev);
      if(sNode.id===eNode.id)throw Error('시작점과 다른 위치를 클릭해 주세요.');

      this.addRoadSegmentWithAutoJunction(graph, sNode, eNode, width, true, [{x:controlPt.x,z:controlPt.z}]);
      if(isContinuous){
        this.roadDraft={tool:'road-curve',start:{x:eNode.x,z:eNode.z,id:eNode.id},step:1};
        this.roadHint();
        this.notice('다음 곡선 도로의 휨 제어점을 연속해서 클릭하세요.');
      }else{
        this.roadDraft=null;
        this.roadHint();
      }
      this.commit(next,'곡선 도로를 배치했습니다.');
      return;
    }

    if(tool==='road-grid'){
      const cx=Math.round(snapped.x/12)*12, cz=Math.round(snapped.z/12)*12;
      const step=12;
      const gridNodes=[];
      for(let j=-1;j<=1;j++){
        for(let i=-1;i<=1;i++){
          gridNodes.push(this.findOrCreateNode(graph, cx+i*step, cz+j*step, elev));
        }
      }
      for(let j=0;j<3;j++){
        for(let i=0;i<2;i++){
          const a=gridNodes[j*3+i], b=gridNodes[j*3+i+1];
          this.addRoadSegmentWithAutoJunction(graph, a, b, width, false, null);
        }
      }
      for(let i=0;i<3;i++){
        for(let j=0;j<2;j++){
          const a=gridNodes[j*3+i], b=gridNodes[(j+1)*3+i];
          this.addRoadSegmentWithAutoJunction(graph, a, b, width, false, null);
        }
      }
      this.commit(next,'사각 격자 도로망을 배치했습니다.');
      return;
    }

    if(tool==='road-parallel'){
      const world=L.worldFor(next);
      let best=null;
      for(const seg of graph.segments){
        const edge=world.segments?.find(s=>s.id===seg.id);
        if(!edge)continue;
        const d=M.edgeDistance(snapped.x, snapped.z, edge);
        if(!best||d<best.d)best={seg,edge,d};
      }
      if(!best||best.d>15)throw Error('평행 도로를 만들 기존 도로 가까이를 클릭해 주세요.');
      const fn=graph.nodes.find(n=>n.id===best.seg.from), tn=graph.nodes.find(n=>n.id===best.seg.to);
      const angle=Math.atan2(tn.z-fn.z, tn.x-fn.x);
      const perpAngle=angle+Math.PI/2;
      const offsetDist=width+2.5;
      const nx=Math.cos(perpAngle)*offsetDist, nz=Math.sin(perpAngle)*offsetDist;
      const p1=this.findOrCreateNode(graph, fn.x+nx, fn.z+nz, elev);
      const p2=this.findOrCreateNode(graph, tn.x+nx, tn.z+nz, elev);
      this.addRoadSegmentWithAutoJunction(graph, p1, p2, width, false, null);
      this.commit(next,'평행 도로를 배치했습니다.');
      return;
    }

    if(tool==='road-circle'){
      if(!this.roadDraft||this.roadDraft.tool!=='road-circle'){
        this.roadDraft={tool:'road-circle',center:snapped,step:1};
        this.roadHint();
        this.notice('회전교차로의 바깥쪽 반지름 지점을 클릭하세요.');
        this.draw();
        return;
      }
      const cx=this.roadDraft.center.x, cz=this.roadDraft.center.z;
      const r=Math.max(6, Math.min(30, Math.hypot(snapped.x-cx, snapped.z-cz)));
      const nN=this.findOrCreateNode(graph, cx, cz-r, elev);
      const nE=this.findOrCreateNode(graph, cx+r, cz, elev);
      const nS=this.findOrCreateNode(graph, cx, cz+r, elev);
      const nW=this.findOrCreateNode(graph, cx-r, cz, elev);
      const k=r*0.55228475;
      this.addRoadSegmentWithAutoJunction(graph, nN, nE, width, true, [{x:cx+k, z:cz-r}, {x:cx+r, z:cz-k}]);
      this.addRoadSegmentWithAutoJunction(graph, nE, nS, width, true, [{x:cx+r, z:cz+k}, {x:cx+k, z:cz+r}]);
      this.addRoadSegmentWithAutoJunction(graph, nS, nW, width, true, [{x:cx-k, z:cz+r}, {x:cx-r, z:cz+k}]);
      this.addRoadSegmentWithAutoJunction(graph, nW, nN, width, true, [{x:cx-r, z:cz-k}, {x:cx-k, z:cz-r}]);
      this.roadDraft=null;
      this.roadHint();
      this.commit(next,\`원형 회전교차로(반지름 \${Math.round(r)}단위)를 배치했습니다.\`);
      return;
    }

    if(tool==='road-node'){
      this.findOrCreateNode(graph, snapped.x, snapped.z, elev, true);
      this.commit(next,'도로 노드를 추가했습니다.');
      return;
    }

    if(tool==='road-delete'){
      let bestNode=null;
      for(const [idx,n]of graph.nodes.entries()){
        const d=Math.hypot(n.x-snapped.x, n.z-snapped.z);
        if(d<5&&(!bestNode||d<bestNode.d))bestNode={idx,id:n.id,d};
      }
      if(bestNode){
        graph.nodes.splice(bestNode.idx,1);
        graph.segments=graph.segments.filter(s=>s.from!==bestNode.id&&s.to!==bestNode.id);
        this.commit(next,'도로 노드와 연결 구간을 삭제했습니다.');
        return;
      }
      const world=L.worldFor(next);
      let bestSeg=null;
      for(const [idx,s]of graph.segments.entries()){
        const edge=world.segments?.find(item=>item.id===s.id);
        if(edge){const d=M.edgeDistance(snapped.x,snapped.z,edge);if(d<4&&(!bestSeg||d<bestSeg.d))bestSeg={idx,d};}
      }
      if(bestSeg){
        graph.segments.splice(bestSeg.idx,1);
        this.commit(next,'도로 구간을 삭제했습니다.');
        return;
      }
      throw Error('삭제할 도로 노드 또는 구간 가까이를 클릭해 주세요.');
    }
   }

   handleCancelStep(){
    if(this.roadDraft){
      if(this.roadDraft.step===2){
        this.roadDraft.step=1;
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

   drawRoadPreview(t, px, pz, world){
    if(!this.hoverPoint) return;
    const ctx = this.ctx;
    const elev = Number(this.$('road-elevation')?.value || 0);
    const width = Number(this.$('river-width')?.value || 6.4);
    const snapped = this.snapInputPosition(this.hoverPoint.x, this.hoverPoint.z);

    if(this.roadDraft && (this.roadDraft.tool === 'road-straight' || this.roadDraft.tool === 'road-curve')){
      const start = this.roadDraft.start;
      ctx.save();
      ctx.lineWidth = width * t.scale;
      ctx.lineCap = 'round';
      ctx.lineJoin = 'round';

      let valid = true, reason = '';
      const len = Math.hypot(snapped.x - start.x, snapped.z - start.z);
      if(len < 1.5){ valid = false; reason = '구간 길이 너무 짧음'; }
      const slope = Math.abs(elev - (start.y || 0)) / (len || 1);
      if(slope > 0.55){ valid = false; reason = '경사도 초과 (' + Math.round(slope*100) + '% > 55%)'; }

      ctx.strokeStyle = valid ? '#2ea44f88' : '#d73a4988';
      ctx.setLineDash([6, 4]);

      ctx.beginPath();
      if(this.roadDraft.tool === 'road-straight' || !this.roadDraft.control){
        ctx.moveTo(px(start.x), pz(start.z));
        ctx.lineTo(px(snapped.x), pz(snapped.z));
      }else{
        const cp = this.roadDraft.control;
        ctx.moveTo(px(start.x), pz(start.z));
        ctx.quadraticCurveTo(px(cp.x), pz(cp.z), px(snapped.x), pz(snapped.z));
      }
      ctx.stroke();
      ctx.setLineDash([]);

      ctx.fillStyle = valid ? '#1b4725' : '#86181d';
      ctx.font = 'bold 11px sans-serif';
      const infoText = \`길이: \${Math.round(len)} · 높이: \${elev}m · 경사: \${Math.round(slope*100)}%\` + (valid ? ' (설치 가능)' : \` (\${reason})\`);
      ctx.fillText(infoText, px(snapped.x) + 8, pz(snapped.z) - 8);
      ctx.restore();
    }
   }

   editorCanStep(world, from, to){
    if(to.x < world.bounds.minX || to.x > world.bounds.maxX || to.z < world.bounds.minZ || to.z > world.bounds.maxZ) return null;
    const dist = Math.hypot(to.x - from.x, to.z - from.z);
    
    // 1. Check road surface
    const fromSurf = M.roadSurfaceAt(world, from.x, from.z, from.y, this.lesson.closures);
    const toSurf = M.roadSurfaceAt(world, to.x, to.z, fromSurf?.height ?? from.y, this.lesson.closures);
    if(toSurf){
      const fromY = fromSurf?.height ?? from.y ?? M.heightAt(world, from.x, from.z);
      if(Math.abs(toSurf.height - fromY) <= dist * 0.55 + 0.6){
        return { ok: true, x: to.x, y: toSurf.height, z: to.z, surfaceId: toSurf.surfaceId };
      }
    }

    // 2. Check land terrain (free walk for editor)
    if(M.onLand(world, to.x, to.z) && !M.inWater(world, to.x, to.z)){
      const toGroundY = M.heightAt(world, to.x, to.z);
      const fromY = from.y !== undefined ? from.y : M.heightAt(world, from.x, from.z);
      if(Math.abs(toGroundY - fromY) <= dist * 0.55 + 0.6){
        for(const asset of (this.lesson.assets || [])){
          if(asset.type === 'building'){
            const spec = A?.get(asset.assetId);
            const scale = asset.scale || 1;
            const w = (spec?.collision?.width || 4.5) * scale, d = (spec?.collision?.depth || 4.5) * scale;
            if(Math.abs(to.x - asset.x) < w/2 && Math.abs(to.z - asset.z) < d/2){
              return null;
            }
          }
        }
        return { ok: true, x: to.x, y: toGroundY, z: to.z, surfaceId: 'ground' };
      }
    }
    return null;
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
      this.notice('직접 걸어보기 모드가 켜졌습니다. WASD 또는 방향키로 지형과 교량을 자유롭게 점검하세요.');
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
    const speed = 1.6;
    const target = { x: this.walkPos.x + dx * speed, z: this.walkPos.z + dz * speed };
    const stepRes = this.editorCanStep(world, this.walkPos, target);
    if(stepRes && stepRes.ok){
      this.walkPos.x = stepRes.x;
      this.walkPos.z = stepRes.z;
      this.walkPos.y = stepRes.y;
      this.walkPos.surfaceId = stepRes.surfaceId;
      if(dx || dz) this.walkPos.heading = Math.atan2(dx, dz);
      if(this.view) this.view.editorWalkPos = this.walkPos;
      this.render();
    }
   }
`;

code = code.slice(0, helperStartIdx) + newHelperMethods + code.slice(disposeIdx);

fs.writeFileSync(editorPath, code.replaceAll('\n', '\r\n'), 'utf8');
console.log('Successfully updated src/map-editor.js with road tools, auto junction, and preview');
