const fs = require('fs');
const path = require('path');

const editorPath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/src/map-editor.js');
let code = fs.readFileSync(editorPath, 'utf8');

// 1. In MapEditor constructor HTML template, add:
// - buildMode select (town / nature)
// - readiness indicator tag
// - cities road tools and snap options
// - road elevation controls
// - personal walk mode controls

const oldSettingsStart = '<label>가로 칸 수<input data-map="width"';
const newSettingsStart = '<label>생성 방식<select data-map="buildMode"><option value="town">마을 자동 생성</option><option value="nature">자연 지형부터 만들기</option></select></label><label>가로 칸 수<input data-map="width"';
if (code.includes(oldSettingsStart) && !code.includes('data-map="buildMode"')) {
  code = code.replace(oldSettingsStart, newSettingsStart);
}

const oldRoadBadge = '<span data-map="road-badge" class="tag"></span>';
const newRoadBadge = '<span data-map="road-badge" class="tag"></span><span data-map="readiness-badge" class="tag"></span>';
if (code.includes(oldRoadBadge) && !code.includes('data-map="readiness-badge"')) {
  code = code.replace(oldRoadBadge, newRoadBadge);
}

const oldRoadBar = '<div class="row wrap" data-map="road-bar" hidden><button data-map="road-cancel" type="button">도로 그리기 취소</button><span data-map="road-hint" class="fineprint"></span></div>';
const newRoadBar = `<div class="row wrap" data-map="road-bar" hidden>
  <button data-map="road-cancel" type="button">도로 그리기 취소 (Esc)</button>
  <button data-map="road-step-back" type="button">이전 단계 (우클릭)</button>
  <label class="check"><input data-map="road-continuous" type="checkbox">연속 배치</label>
  <label>도로 높이<input data-map="road-elevation" type="number" min="0" max="24" step="2" value="0"></label>
  <button data-map="road-elev-up" type="button" class="small">+2m (교량)</button>
  <button data-map="road-elev-down" type="button" class="small">-2m</button>
  <button data-map="road-elev-zero" type="button" class="small quiet">지상(0)</button>
  <span data-map="road-hint" class="fineprint"></span>
  <span data-map="road-stat" class="fineprint"></span>
</div>
<div class="row wrap" data-map="snap-bar">
  <span class="eyebrow" style="margin-right:8px;">스냅 및 맞춤:</span>
  <label class="check"><input data-map="snap-road" type="checkbox" checked>기존 노드·도로</label>
  <label class="check"><input data-map="snap-grid" type="checkbox">격자 (6단위)</label>
  <label class="check"><input data-map="snap-angle" type="checkbox">각도 (45°)</label>
  <label class="check"><input data-map="snap-tangent" type="checkbox" checked>접선·연장선</label>
  <span class="fineprint">(Shift 누르면 스냅 해제)</span>
</div>
<div class="row wrap" data-map="walk-bar">
  <button data-map="walk-mode" type="button">🚶 직접 걸어보기 (개인 체험)</button>
  <button data-map="walk-reset" type="button" hidden>시작점 복귀</button>
  <button data-map="walk-exit" type="button" class="danger" hidden>걸어보기 종료</button>
  <span data-map="walk-hint" class="fineprint" hidden>WASD 또는 방향키로 미완성 맵도 직접 걸으며 점검할 수 있습니다.</span>
</div>`;

if (code.includes(oldRoadBar)) {
  code = code.replace(oldRoadBar, newRoadBar);
}

// 2. Add road tool options to toolSelect
const oldRoadGroupOptions = `for(const [val,label]of [['road-sketch','드래그로 자유 곡선 도로 그리기'],['road-node','도로 점(노드) 추가/이동'],['road-segment','직선 도로 구간 잇기'],['road-curve','곡선 도로 구간 잇기'],['road-delete','도로 노드/구간 삭제']]){`;
const newRoadGroupOptions = `for(const [val,label]of [
  ['road-straight','직선 도로 (시작-끝 2클릭)'],
  ['road-curve','곡선 도로 (시작-휨-끝 3클릭)'],
  ['road-grid','구획 도구: 사각 격자 도로망'],
  ['road-parallel','구획 도구: 평행 도로'],
  ['road-circle','구획 도구: 원형 도로/회전교차로'],
  ['road-sketch','드래그로 자유 곡선 도로 그리기'],
  ['road-node','도로 점(노드) 추가/이동'],
  ['road-segment','기존 노드 간 직선 잇기'],
  ['road-delete','도로 노드/구간 삭제']
]){`;

if (code.includes(oldRoadGroupOptions)) {
  code = code.replace(oldRoadGroupOptions, newRoadGroupOptions);
}

// 3. Constructor initialization of new state properties
const constructorInitFind = "this.pickingProcessFocus=false;";
const constructorInitReplace = `this.pickingProcessFocus=false;
    this.walkMode=false;this.walkPos=null;this.walkHeading=Math.PI;this.readiness=null;
    this.roadContinuous=false;this.roadElevation=0;`;

if (code.includes(constructorInitFind)) {
  code = code.replace(constructorInitFind, constructorInitReplace);
}

// 4. Update commit method to handle draft validation, clearedTrees, and readiness
const oldCommitMethod = `   commit(next,text,info={}){
    let valid=L.validate(next),entryReport=null;
    if(this.autoConnectBuildings&&!info.skipAutoEntries&&valid.schema===2&&window.EduSpaces){
     const previous=new Set(this.lesson.assets.map(asset=>asset.id)),added=valid.assets.filter(asset=>!previous.has(asset.id)&&A?.get(asset.assetId)?.glb&&window.EduSpaces.profileForAsset(asset.assetId)).map(asset=>asset.id);
     if(added.length){entryReport=window.EduSpaces.connectAll(valid,L.worldFor(valid),{instanceIds:added});
      if(entryReport.connected.length)valid=L.validate({...valid,interiorsVersion:1,interiors:entryReport.interiors});
      text+=' 출입 '+entryReport.connected.length+'개 자동 연결'+(entryReport.failed.length?' · '+entryReport.failed.length+'개는 입구 연결을 조정해 주세요.':'.');}
    }
    this.history.push(L.clone(this.lesson));if(this.history.length>30)this.history.shift();this.future=[];this.lesson=valid;this.fill();this.render();this.onChange(L.clone(valid),info);this.notice(text);if(entryReport)this.entryEditor?.showReport(entryReport);
   }`;

const newCommitMethod = `   commit(next,text,info={}){
    let valid=L.validateDraft(next),entryReport=null;
    // Tree collision auto-clearing for newly added roads or assets
    if(valid.schema===2){
      const world=L.worldFor(valid);
      if(info.addedEdge){
        const newly=findCollidingTreesForRoad(info.addedEdge,world,valid.clearedTrees);
        if(newly.length){valid.clearedTrees=[...new Set([...(valid.clearedTrees||[]),...newly])];}
      }
      if(info.addedAsset){
        const newly=findCollidingTreesForAsset(info.addedAsset,world,valid.clearedTrees);
        if(newly.length){valid.clearedTrees=[...new Set([...(valid.clearedTrees||[]),...newly])];}
      }
    }
    if(this.autoConnectBuildings&&!info.skipAutoEntries&&valid.schema===2&&window.EduSpaces){
     const previous=new Set(this.lesson.assets.map(asset=>asset.id)),added=valid.assets.filter(asset=>!previous.has(asset.id)&&A?.get(asset.assetId)?.glb&&window.EduSpaces.profileForAsset(asset.assetId)).map(asset=>asset.id);
     if(added.length){entryReport=window.EduSpaces.connectAll(valid,L.worldFor(valid),{instanceIds:added});
      if(entryReport.connected.length)valid=L.validateDraft({...valid,interiorsVersion:1,interiors:entryReport.interiors});
      text+=' 출입 '+entryReport.connected.length+'개 자동 연결'+(entryReport.failed.length?' · '+entryReport.failed.length+'개는 입구 연결을 조정해 주세요.':'.');}
    }
    this.history.push(L.clone(this.lesson));if(this.history.length>30)this.history.shift();this.future=[];this.lesson=valid;
    this.readiness=L.checkReadiness(valid);
    this.fill();this.render();this.onChange(L.clone(valid),info);
    const statusNote=this.readiness.ready?' (수업 시작 가능)':' ('+this.readiness.reasons.join(', ')+')';
    this.notice(text+statusNote);if(entryReport)this.entryEditor?.showReport(entryReport);
   }`;

if (code.includes(oldCommitMethod)) {
  code = code.replace(oldCommitMethod, newCommitMethod);
}

// 5. Update fill() to update readiness badge and buildMode
const oldFillBadge = "this.$('road-badge').textContent=isManual?'수동 도로 편집':'자동 생성 도로';this.fillProcessLessons();";
const newFillBadge = `this.readiness=L.checkReadiness(this.lesson);
    const readyBadge=this.$('readiness-badge');
    if(readyBadge){
      readyBadge.textContent=this.readiness.ready?'수업 시작 가능':'편집 중 ('+this.readiness.reasons.length+'건 부족)';
      readyBadge.className='tag '+(this.readiness.ready?'ready':'draft');
    }
    const bModeSelect=this.$('buildMode');
    if(bModeSelect){bModeSelect.value=map.buildMode||'town';bModeSelect.disabled=this.lesson.schema!==2;}
    this.$('road-badge').textContent=isManual?'수동 도로 편집':'자동 생성 도로';this.fillProcessLessons();`;

if (code.includes(oldFillBadge)) {
  code = code.replace(oldFillBadge, newFillBadge);
}

// 6. Update applySettings() to support buildMode
const oldApplySettings = `   applySettings(){const next=L.clone(this.lesson);if(next.schema!==2)throw Error('새 지형으로 복사한 뒤 사용해 주세요.');const old=next.map,oldPreset=old.terrain||'standard',nextMap={...old,width:Number(this.$('width').value),depth:Number(this.$('depth').value),shape:this.$('shape').value,terrain:this.$('terrain').value,relief:this.$('relief').value,elevation:Number(this.$('elevation').value),layout:this.$('layout').value};if(nextMap.width!==old.width||nextMap.depth!==old.depth){nextMap.cellEdits=[];nextMap.heightEdits=[];}if(nextMap.shape!==old.shape||nextMap.terrain!==oldPreset)nextMap.cellEdits=[];if(nextMap.terrain!==oldPreset)nextMap.heightEdits=[];if(nextMap.relief!==old.relief||nextMap.elevation!==old.elevation)nextMap.heightEdits=[];next.map=nextMap;this.commit(next,'맵 설정을 적용했습니다. 필요하면 최근 편집 취소로 되돌리세요.');}`;

const newApplySettings = `   applySettings(){
    const next=L.clone(this.lesson);if(next.schema!==2)throw Error('새 지형으로 복사한 뒤 사용해 주세요.');
    const old=next.map,oldPreset=old.terrain||'standard';
    const buildMode=this.$('buildMode')?this.$('buildMode').value:'town';
    const nextMap={...old,buildMode,width:Number(this.$('width').value),depth:Number(this.$('depth').value),shape:this.$('shape').value,terrain:this.$('terrain').value,relief:this.$('relief').value,elevation:Number(this.$('elevation').value),layout:this.$('layout').value};
    if(nextMap.width!==old.width||nextMap.depth!==old.depth){nextMap.cellEdits=[];nextMap.heightEdits=[];next.clearedTrees=[];}
    if(nextMap.shape!==old.shape||nextMap.terrain!==oldPreset){nextMap.cellEdits=[];next.clearedTrees=[];}
    if(nextMap.terrain!==oldPreset)nextMap.heightEdits=[];
    if(nextMap.relief!==old.relief||nextMap.elevation!==old.elevation)nextMap.heightEdits=[];
    if(buildMode==='nature'&&old.buildMode!=='nature'){
      nextMap.roadMode='manual';
      nextMap.roadGraph={version:2,nodes:[],segments:[]};
      next.assets=[];
      next.landmarks=[];
      next.clearedTrees=[];
    }
    next.map=nextMap;
    this.commit(next,'맵 설정을 적용했습니다.'+(buildMode==='nature'?' 자연 지형부터 만들기 모드가 적용되었습니다. 도로와 목적지를 직접 배치해 보세요.':' 필요하면 최근 편집 취소로 되돌리세요.'));
   }`;

if (code.includes(oldApplySettings)) {
  code = code.replace(oldApplySettings, newApplySettings);
}

fs.writeFileSync(editorPath, code, 'utf8');
console.log('src/map-editor.js core settings and commit updated.');
