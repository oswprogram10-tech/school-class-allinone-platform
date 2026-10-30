const fs = require('fs');
const path = require('path');

const editorPath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/src/map-editor.js');
let code = fs.readFileSync(editorPath, 'utf8').replaceAll('\r\n', '\n');

// 1. Replace applySettings()
const oldApplySettings = `  applySettings(){const next=L.clone(this.lesson);if(next.schema!==2)throw Error('새 지형으로 복사한 뒤 사용해 주세요.');const old=next.map,oldPreset=old.terrain||'standard',nextMap={...old,width:Number(this.$('width').value),depth:Number(this.$('depth').value),shape:this.$('shape').value,terrain:this.$('terrain').value,relief:this.$('relief').value,elevation:Number(this.$('elevation').value),layout:this.$('layout').value};if(nextMap.width!==old.width||nextMap.depth!==old.depth){nextMap.cellEdits=[];nextMap.heightEdits=[];}if(nextMap.shape!==old.shape||nextMap.terrain!==oldPreset)nextMap.cellEdits=[];if(nextMap.terrain!==oldPreset)nextMap.heightEdits=[];if(nextMap.relief!==old.relief||nextMap.elevation!==old.elevation)nextMap.heightEdits=[];next.map=nextMap;this.commit(next,'맵 설정을 적용했습니다. 필요하면 최근 편집 취소로 되돌리세요.');}`;

const newApplySettings = `  applySettings(){
   const next=L.clone(this.lesson);
   if(next.schema!==2)throw Error('새 지형으로 복사한 뒤 사용해 주세요.');
   const old=next.map,oldPreset=old.terrain||'standard';
   const buildMode=this.$('buildMode')?.value||old.buildMode||'town';
   const nextMap={
     ...old,
     buildMode,
     width:Number(this.$('width').value),
     depth:Number(this.$('depth').value),
     shape:this.$('shape').value,
     terrain:this.$('terrain').value,
     relief:this.$('relief').value,
     elevation:Number(this.$('elevation').value),
     layout:this.$('layout').value
   };
   if(nextMap.width!==old.width||nextMap.depth!==old.depth){nextMap.cellEdits=[];nextMap.heightEdits=[];}
   if(nextMap.shape!==old.shape||nextMap.terrain!==oldPreset)nextMap.cellEdits=[];
   if(nextMap.terrain!==oldPreset)nextMap.heightEdits=[];
   if(nextMap.relief!==old.relief||nextMap.elevation!==old.elevation)nextMap.heightEdits=[];
   if(buildMode==='nature'){
     nextMap.roadMode='manual';
     if(old.buildMode!=='nature'||!nextMap.roadGraph){
       nextMap.roadGraph={version:2,nodes:[],segments:[]};
     }
     next.assets=[];
     next.clearedTrees=[];
   }else if(old.buildMode==='nature'&&buildMode==='town'){
     nextMap.roadMode='auto';
     delete nextMap.roadGraph;
     next.clearedTrees=[];
   }
   next.map=nextMap;
   this.commit(next,'맵 설정을 적용했습니다. '+(buildMode==='nature'?'자연 지형 모드가 적용되었습니다. 도로망이 비어 있으니 도로를 그려보세요.':'마을 자동 생성 모드가 적용되었습니다.'));
  }`;

if (!code.includes(oldApplySettings)) {
  console.error('oldApplySettings not found');
  process.exit(1);
}
code = code.replace(oldApplySettings, newApplySettings);

// 2. Replace commit()
const oldCommit = `  commit(next,text,info={}){
   let valid=L.validate(next),entryReport=null;
   if(this.autoConnectBuildings&&!info.skipAutoEntries&&valid.schema===2&&window.EduSpaces){
    const previous=new Set(this.lesson.assets.map(asset=>asset.id)),added=valid.assets.filter(asset=>!previous.has(asset.id)&&A?.get(asset.assetId)?.glb&&window.EduSpaces.profileForAsset(asset.assetId)).map(asset=>asset.id);
    if(added.length){entryReport=window.EduSpaces.connectAll(valid,L.worldFor(valid),{instanceIds:added});
     if(entryReport.connected.length)valid=L.validate({...valid,interiorsVersion:1,interiors:entryReport.interiors});
     text+=' 출입 '+entryReport.connected.length+'개 자동 연결'+(entryReport.failed.length?' · '+entryReport.failed.length+'개는 입구 연결을 조정해 주세요.':'.');}
   }
   this.history.push(L.clone(this.lesson));if(this.history.length>30)this.history.shift();this.future=[];this.lesson=valid;this.fill();this.render();this.onChange(L.clone(valid),info);this.notice(text);if(entryReport)this.entryEditor?.showReport(entryReport);
  }`;

const newCommit = `  commit(next,text,info={}){
   let valid=L.validateDraft(next),entryReport=null;
   if(this.autoConnectBuildings&&!info.skipAutoEntries&&valid.schema===2&&window.EduSpaces){
    try{
     const previous=new Set(this.lesson.assets.map(asset=>asset.id)),added=valid.assets.filter(asset=>!previous.has(asset.id)&&A?.get(asset.assetId)?.glb&&window.EduSpaces.profileForAsset(asset.assetId)).map(asset=>asset.id);
     if(added.length){
      entryReport=window.EduSpaces.connectAll(valid,L.worldFor(valid),{instanceIds:added});
      if(entryReport.connected.length)valid=L.validateDraft({...valid,interiorsVersion:1,interiors:entryReport.interiors});
      text+=' 출입 '+entryReport.connected.length+'개 자동 연결'+(entryReport.failed.length?' · '+entryReport.failed.length+'개는 입구 연결을 조정해 주세요.':'.');
     }
    }catch(e){}
   }
   if(valid.schema===2){
     const worldNoClear=L.worldFor({...valid,clearedTrees:[]});
     const autoTrees=worldNoClear.trees||[];
     const clearedSet=new Set(valid.clearedTrees||[]);
     for(const seg of (worldNoClear.segments||[])){
       const pts=(seg.points&&seg.points.length>=2)?seg.points:[seg.a,seg.b];
       const w=seg.width||6.4, r=w/2+0.6;
       const isBridge=seg.type==='bridge', isRamp=seg.type==='ramp';
       for(const tree of autoTrees){
         if(clearedSet.has(tree.id))continue;
         let minDist=Infinity, alongT=0;
         for(let i=0;i+1<pts.length;i++){
           const proj=M.pointDistance(tree.x,tree.z,pts[i],pts[i+1]);
           if(proj.distance<minDist){minDist=proj.distance;alongT=(i+proj.t)/(pts.length-1);}
         }
         if(minDist<=r){
           if(isBridge){
             const yA=pts[0].y!==undefined?pts[0].y:M.heightAt(worldNoClear,pts[0].x,pts[0].z);
             const yB=pts[pts.length-1].y!==undefined?pts[pts.length-1].y:M.heightAt(worldNoClear,pts[pts.length-1].x,pts[pts.length-1].z);
             const deckY=(yA+(yB-yA)*alongT)-0.4;
             const treeTop=(tree.baseY||M.heightAt(worldNoClear,tree.x,tree.z))+2.5*tree.scale;
             let hitsPillar=false;
             const len=Math.hypot(pts[pts.length-1].x-pts[0].x,pts[pts.length-1].z-pts[0].z);
             const count=Math.max(1,Math.round(len/12));
             for(let k=0;k<=count;k++){
               const px=pts[0].x+(pts[pts.length-1].x-pts[0].x)*(k/count);
               const pz=pts[0].z+(pts[pts.length-1].z-pts[0].z)*(k/count);
               if(Math.hypot(tree.x-px,tree.z-pz)<=(1.1/2+0.6*tree.scale+0.3)){hitsPillar=true;break;}
             }
             if(deckY-treeTop>=3.0&&!hitsPillar)continue;
           }else if(isRamp){
             const yA=pts[0].y!==undefined?pts[0].y:M.heightAt(worldNoClear,pts[0].x,pts[0].z);
             const yB=pts[pts.length-1].y!==undefined?pts[pts.length-1].y:M.heightAt(worldNoClear,pts[pts.length-1].x,pts[pts.length-1].z);
             const deckY=(yA+(yB-yA)*alongT)-0.4;
             const treeTop=(tree.baseY||M.heightAt(worldNoClear,tree.x,tree.z))+2.5*tree.scale;
             if(deckY-treeTop>=3.0)continue;
           }
           clearedSet.add(tree.id);
         }
       }
     }
     for(const asset of (valid.assets||[])){
       const spec=A?.get(asset.assetId);
       const scale=asset.scale||1;
       const w=(spec?.collision?.width||4)*scale, d=(spec?.collision?.depth||4)*scale;
       const rot=(asset.rotation||0)*Math.PI/180;
       const cos=Math.cos(-rot), sin=Math.sin(-rot);
       const hx=w/2, hz=d/2;
       for(const tree of autoTrees){
         if(clearedSet.has(tree.id))continue;
         const dx=tree.x-asset.x, dz=tree.z-asset.z;
         const lx=dx*cos-dz*sin, lz=dx*sin+dz*cos;
         const cx=Math.max(-hx,Math.min(hx,lx)), cz=Math.max(-hz,Math.min(hz,lz));
         const treeRad=0.6*(tree.scale||1);
         if((lx-cx)**2+(lz-cz)**2<=treeRad**2){
           clearedSet.add(tree.id);
         }
       }
     }
     valid.clearedTrees=Array.from(clearedSet);
   }
   this.history.push(L.clone(this.lesson));if(this.history.length>30)this.history.shift();this.future=[];this.lesson=valid;this.fill();this.render();this.onChange(L.clone(valid),info);this.notice(text);if(entryReport)this.entryEditor?.showReport(entryReport);
  }`;

if (!code.includes(oldCommit)) {
  console.error('oldCommit not found');
  process.exit(1);
}
code = code.replace(oldCommit, newCommit);

// 3. Update render() for readiness badge
const oldRenderBadge = `  render(){this.view?.build(this.lesson,L.worldFor(this.lesson).fingerprint);this.draw();}`;
const newRenderBadge = `  render(){
   const readiness=L.checkReadiness(this.lesson);
   this.readiness=readiness;
   const rBadge=this.$('readiness-badge');
   if(rBadge){
     if(readiness.ready){
       rBadge.textContent='수업 시작 가능';
       rBadge.className='tag ready';
       rBadge.title='학생 수업을 시작하거나 공개할 수 있습니다.';
     }else{
       rBadge.textContent='편집 중 (초안)';
       rBadge.className='tag draft';
       rBadge.title=readiness.reasons.join('\\n');
     }
   }
   this.view?.build(this.lesson,L.worldFor(this.lesson).fingerprint);
   this.draw();
  }`;

if (code.includes(oldRenderBadge)) {
  code = code.replace(oldRenderBadge, newRenderBadge);
}

fs.writeFileSync(editorPath, code.replaceAll('\n', '\r\n'), 'utf8');
console.log('Step 1 applied to src/map-editor.js');
