(() => {
 'use strict';const M=window.EduMap,L=window.EduLessons,C=window.EduWorldCore,T=window.EduTerrain,A=window.EduAssets;
 const messages={LESSON_INVALID:'수업 자료의 형식과 64KB 저장 한도를 확인해 주세요. 편집이 많다면 프롭이나 수동 편집을 줄여 주세요.',MAP_SIZE:'가로와 세로는 각각 6~20칸으로 정해 주세요.',MAP_SPAWN_REMOVED:'광장 주변의 땅은 남겨 두어야 합니다.',MAP_ROAD_TOO_STEEP:'길의 경사가 너무 가파릅니다. 높이를 조금 낮추거나 완만하게 다듬어 주세요.',ASSET_PLACEMENT:'프롭의 바닥이 땅 위에 있고 길을 침범하지 않도록 배치해 주세요.',ASSET_TRANSFORM:'크기와 회전 값을 확인해 주세요.',SPAWN_BLOCKED:'광장을 막는 배치는 사용할 수 없습니다.',CLOSURE_INVALID:'이 지도에 있는 도로 구간을 골라 주세요.',MAP_EDIT_POSITION:'지도 범위 안을 눌러 주세요.',FEATURE_LIMIT:'지형 요소는 한 수업에 60개까지 저장할 수 있어요.',FEATURE_INVALID:'지형 요소의 형식을 확인해 주세요.',FEATURE_OFF_LAND:'지형 요소는 지도 안의 땅 위에 두어야 합니다. 수중·지하 요소는 각각 물 위·동굴 통로 위에 둡니다.',RIVER_SHAPE:'선형 지형은 서로 다른 점 2~16개를 6~48 간격으로 이어 그려 주세요.',RIVER_TOO_STEEP:'선형 지형 경로의 경사가 너무 가파릅니다. 완만한 경로로 다시 그려 주세요.',WATERFALL_NOT_ON_RIVER:'폭포와 돌개구멍은 하천 위에 배치해 주세요.',LAKE_TERRAIN:'호수는 고저차가 작은 평평한 땅에 만들어 주세요.',DUNE_NOT_COASTAL:'사구는 해안(물가 근처)에만 만들 수 있어요. 땅 모양을 섬·반도·만으로 바꿔 보세요.',FLAT_NOT_COASTAL:'이 지형 요소는 해안(물가 근처)에만 만들 수 있어요.',DUNE_ON_ROAD:'사구가 길과 겹칩니다. 길에서 조금 떨어진 곳에 두어 주세요.',DUNE_TERRAIN:'사구는 평평한 해안에 만들어 주세요.',FLAT_TERRAIN:'이 지형 요소는 평평한 해안에 만들어 주세요.',FEATURE_STEEP:'이 지형 요소는 주변보다 고저차가 작은 평평한 곳에 두어 주세요.',FEATURE_NOT_NEAR_RIVER:'하천 옆에 두어야 하는 지형입니다. 하천 가까이에 배치해 주세요.',FEATURE_NOT_COASTAL:'물가 근처에 두어야 하는 지형입니다.',FEATURE_NOT_IN_CAVE:'동굴 안 요소입니다. 먼저 지하 보기에서 동굴 통로를 그리고 그 위에 두세요.',FEATURE_OVERLAP:'같은 자리에 겹치는 물·모래 지형이 있습니다. 조금 떨어진 곳에 두어 주세요.',FEATURE_DUPLICATE:'똑같은 지형 요소가 이미 있습니다.',PROCESS_LIMIT:'지형 과정은 한 수업에 4개까지 만들 수 있어요.',PROCESS_INVALID:'지형 과정 형식을 확인해 주세요.',PROCESS_KIND_INVALID:'과정 종류는 선상지 또는 우각호 중에서 선택해 주세요.',PROCESS_TITLE_INVALID:'과정 제목은 1~60자로 입력해 주세요.',PROCESS_FOCUS_INVALID:'관찰 중심 좌표를 숫자로 입력해 주세요.',PROCESS_OFF_LAND:'관찰 중심 좌표는 지도 안의 땅 위에 두어야 합니다.',PROCESS_STEPS_INVALID:'과정 단계는 2~4단계로 구성해야 합니다.',STEP_INVALID:'단계 형식을 확인해 주세요.',STEP_TITLE_INVALID:'단계 제목은 1~60자로 입력해 주세요.',STEP_GUIDE_INVALID:'관찰 안내는 300자 이하로 작성해 주세요.',STEP_QUESTION_INVALID:'탐구 질문은 300자 이하로 작성해 주세요.',STEP_PROGRESS_INVALID:'단계 진행도는 0.0~1.0 사이이며 이전 단계보다 크거나 같아야 합니다.',ROAD_GRAPH_INVALID:'도로망 설정과 형식을 확인해 주세요.',ROAD_GRAPH_VERSION:'도로망 버전을 확인해 주세요.',ROAD_NODE_INVALID:'도로 노드의 좌표를 확인해 주세요.',ROAD_NODE_OUT_OF_BOUNDS:'도로 노드가 지도 범위를 벗어났습니다.',ROAD_NODE_OFF_LAND:'도로 노드는 지도 안의 땅 위에 있어야 합니다.',ROAD_NODE_IN_WATER:'도로 노드가 물 위에 있습니다. 다리는 아직 지원되지 않습니다.',ROAD_SEGMENT_INVALID:'도로 구간의 시작 노드와 끝 노드를 확인해 주세요.',ROAD_SEGMENT_DUPLICATE:'이미 연결된 도로 구간입니다.',ROAD_WIDTH_INVALID:'도로 폭은 4~12 사이로 지정해 주세요.',ROAD_CURVE_INVALID:'곡선 제어점 형식을 확인해 주세요.',ROAD_SEGMENT_OFF_LAND:'도로 구간이 지도 밖이나 바다로 나갈 수 없습니다.',ROAD_SEGMENT_IN_WATER:'도로가 물(하천·호수)을 건널 수 없습니다. 다리는 아직 지원되지 않습니다.',ROAD_TOO_STEEP:'도로의 경사가 너무 가파릅니다 (최대 55%).',ROAD_SPAWN_DISCONNECTED:'시작 지점(0, 0)과 연결된 도로가 필요합니다.',ASSET_UNKNOWN:'등록되지 않은 에셋입니다.'};
 function message(error){return error.message?.startsWith('DESTINATION_UNREACHABLE:')?'이 편집으로 수업 목적지에 도착할 수 없게 됩니다. 하천이나 호수가 길을 끊지 않았는지 확인해 주세요.':messages[error.message]||error.message;}
 class MapEditor{
  constructor(root,{lesson,onChange=()=>{},onNotice=()=>{}}={}){
   this.root=root;this.onChange=onChange;this.onNotice=onNotice;this.previewViewMode='surface';this.caveStation=0;this.history=[];this.future=[];this.stroke=null;this.riverDraft=null;this.riverDrag=null;this.roadDraft=null;this.roadDrag=null;this.section=null;this.processFocus=null;this.previewLesson=null;this.lesson=L.clone(lesson||L.defaultLesson());this.view=null;this.selectedProcessId=this.lesson?.processLessons?.[0]?.id||null;this.pickingProcessFocus=false;
   root.innerHTML=`<div class="map-settings"><label>가로 칸 수<input data-map="width" type="number" min="6" max="20" value="20"></label><label>세로 칸 수<input data-map="depth" type="number" min="6" max="20" value="20"></label><label>땅 모양<select data-map="shape"></select></label><label>지형 프리셋<select data-map="terrain"></select></label><label>높이 모양<select data-map="relief"></select></label><label>고저차 강도<input data-map="elevation" type="number" min="0" max="24" step="1" value="8"></label><label>길 구성<select data-map="layout"></select></label></div><p class="fineprint">한 칸은 게임 좌표 12단위입니다. 최대 20×20칸(240×240단위). 크기·땅 모양·지형 프리셋 변경은 땅 붓을, 높이 설정 변경은 높이 붓을 초기화하며 되돌릴 수 있습니다.</p><div class="row wrap"><button data-map="apply" class="primary" type="button">맵 설정 적용</button><button data-map="upgrade" type="button" hidden>기존 수업을 새 지형으로 복사</button><button data-map="undo" type="button">최근 편집 취소</button><button data-map="redo" type="button">다시 실행</button><button data-map="clear" type="button">수동 편집 초기화</button><button data-map="road-manual" type="button">수동 도로 편집으로 전환</button><button data-map="road-auto" type="button" hidden>자동 도로로 되돌리기</button></div><p data-map="legacy" class="notice" hidden>이 수업은 이전 평면 지도입니다. 기존 모습과 저장 내용을 유지합니다. 새 지형 기능은 복사해서 사용하세요.</p><div class="map-surfaces"><div><div class="row spread"><span data-map="hash" class="tag"></span><span data-map="road-badge" class="tag"></span><span class="fineprint">북쪽 ↑ · 위에서 보기</span></div><canvas data-map="canvas" width="600" height="600" tabindex="0" aria-label="땅 모양·높이·배치 지도 편집 영역"></canvas><div class="row wrap"><label class="check"><input data-map="grid" type="checkbox" checked>격자 표시</label><label class="check"><input data-map="numbers" type="checkbox">높이 숫자</label><label class="check"><input data-map="snap" type="checkbox" checked>격자 맞춤</label><label class="check"><input data-map="layer-sea" type="checkbox">수중 보기</label><label class="check"><input data-map="layer-cave" type="checkbox">지하 보기</label></div></div><div class="map-preview"><div class="row spread"><span class="tag">3D 지형 미리보기</span><button type="button" data-map="camera">기본 시점</button></div><canvas data-map="preview" aria-label="고저차와 길의 3D 미리보기"></canvas><p class="fineprint">미리보기를 드래그하면 회전하고, 휠이나 크기 버튼으로 확대합니다. 편집은 왼쪽 지도에서 합니다.</p><div class="row"><button type="button" data-map="zoom-in">확대 +</button><button type="button" data-map="zoom-out">축소 −</button></div><div class="row wrap"><button type="button" data-map="cave-view" hidden>지하 시점 열기</button><button type="button" data-map="cave-prev" hidden>이전 관찰점</button><button type="button" data-map="cave-next" hidden>다음 관찰점</button><button type="button" data-map="cave-exit" hidden>표면 시점으로 복귀</button><span data-map="cave-hint" class="fineprint" hidden></span></div><canvas data-map="cave-section" width="600" height="150" aria-label="동굴 단면 미리보기" hidden></canvas><p data-map="preview-error" class="fineprint" hidden></p></div></div><p data-map="summary" class="map-summary"></p><div class="map-tools"><label>편집 도구<select data-map="tool"><option value="raise">높이 올리기</option><option value="lower">높이 낮추기</option><option value="smooth">높이 완만하게</option><option value="land">땅 늘리기</option><option value="water">땅 깎기</option><option value="river-move">하천 점 이동</option><option value="river-delete">하천 점 삭제</option><option value="section">지층 단면 보기</option><option value="process">과정 보기</option><option value="seafloor-spot">해저 수심 지점</option><option value="seafloor-spot-delete">해저 수심 지점 삭제</option><option value="tree">임시 나무</option><option value="building">임시 건물</option><option value="sign">임시 표지</option><option value="erase">추가 요소 지우기</option><option value="landmark:park">공원 입구</option><option value="landmark:library">도서관 입구</option><option value="landmark:museum">박물관 입구</option><option value="closure">도로 통제 켜기·끄기</option></select></label><label>붓 크기<select data-map="brush"><option value="0">한 지점</option><option value="1" selected>주변까지</option><option value="2">넓게</option></select></label><label>도로/선 폭<select data-map="river-width"><option value="4">좁게 (4단위)</option><option value="6.4" selected>보통 (6.4단위)</option><option value="9">넓게 (9단위)</option></select></label><label>해저 수심 (단위)<input data-map="seafloor-depth" type="number" min="1" max="40" step="0.5" value="18"></label><label>프롭 회전 °<input data-map="rotation" type="number" min="0" max="360" step="15" value="0"></label><label>프롭 크기<input data-map="scale" type="number" min="0.4" max="2.5" step="0.1" value="1"></label></div><div class="row wrap" data-map="river-bar" hidden><button data-map="river-finish" type="button" class="primary">완료</button><button data-map="river-cancel" type="button">그리기 취소</button><span data-map="river-hint" class="fineprint"></span></div><div class="row wrap" data-map="road-bar" hidden><button data-map="road-cancel" type="button">도로 그리기 취소</button><span data-map="road-hint" class="fineprint"></span></div><div class="row wrap" data-map="process-bar" hidden><label>과정 종류<select data-map="process-kind"></select></label><label>진행 단계<input data-map="process-step" type="range" min="0" max="100" value="0"></label><span data-map="process-hint" class="fineprint"></span></div><div data-map="section-panel" hidden><div class="row spread"><span class="tag">지층 단면</span><button type="button" data-map="section-clear">단면 지우기</button></div><canvas data-map="section-canvas" width="600" height="130" aria-label="지층 단면 미리보기"></canvas></div><div class="row wrap map-coordinate"><label>X<input data-map="x" type="number" step="0.1" value="6"></label><label>Z<input data-map="z" type="number" step="0.1" value="6"></label><button data-map="coordinate" type="button">좌표에 도구 적용</button></div><p class="fineprint">붓은 드래그해서 사용합니다. 하천·V자 계곡·단층애는 점을 찍어 그리고 완료합니다. 수동 도로 모드에서는 점(노드)을 추가하고 직선·곡선 구간을 연결할 수 있습니다. 지형 요소와 프롭은 함께 새 모델을 만들기 전의 임시 형상입니다.</p><div class="process-lesson-editor card" data-map="process-editor"><div class="row spread"><div><span class="eyebrow">PROCESS LESSON BUILDER</span><h3>학생용 지형 과정 수업 구성</h3></div><div class="row"><button data-map="pl-add" type="button" class="small">+ 새 과정 추가</button><button data-map="pl-load-default" type="button" class="small quiet">표준 과정 2종 불러오기</button></div></div><p class="fineprint">학생들이 지형 발달 과정을 단계별로 관찰하고 질문에 답변할 수 있도록 과정을 구성합니다. (과정당 2~4단계, 최대 4개 과정)</p><div class="row wrap align-center"><label style="flex:2;">과정 선택<select data-map="pl-select"></select></label><button data-map="pl-delete" type="button" class="danger small" style="margin-top:14px;">선택 과정 삭제</button></div><div data-map="pl-form" class="process-form"><div class="two-fields"><label>과정 종류<select data-map="pl-kind"><option value="alluvial_fan_to_floodplain">선상지에서 범람원으로 이어지는 하천 발달</option><option value="meander_oxbow">곡류 절단과 우각호 형성</option></select></label><label>과정 제목<input data-map="pl-title" maxlength="60" placeholder="예: 선상지에서 범람원으로 이어지는 하천 발달"></label></div><div class="row wrap align-center"><label style="max-width:110px;">관찰 중심 X<input data-map="pl-focus-x" type="number" step="0.5" value="0"></label><label style="max-width:110px;">관찰 중심 Z<input data-map="pl-focus-z" type="number" step="0.5" value="0"></label><button data-map="pl-pick-focus" type="button" class="small" style="margin-top:14px;">지도 클릭으로 중심 좌표 지정</button><span data-map="pl-focus-hint" class="fineprint"></span></div><div class="process-steps-section"><div class="row spread"><strong>단계 구성 (2~4단계)</strong><button data-map="pl-add-step" type="button" class="small">+ 단계 추가</button></div><div class="steps-list" data-map="pl-steps-list"><div class="step-card" data-map="pl-step-box-0"><div class="step-card-header"><strong>1단계</strong><button type="button" data-map="pl-step-delete-0" class="small quiet danger">삭제</button></div><div class="two-fields"><label>단계 제목<input data-map="pl-step-title-0" maxlength="60"></label><label>진행도 (0.0~1.0)<input data-map="pl-step-progress-0" type="number" min="0" max="1" step="0.05"></label></div><label>교사 관찰 안내 (학생에게 표시)<textarea data-map="pl-step-guide-0" rows="2" maxlength="300"></textarea></label><label>탐구 질문 (학생 답변용)<textarea data-map="pl-step-question-0" rows="2" maxlength="300"></textarea></label></div><div class="step-card" data-map="pl-step-box-1"><div class="step-card-header"><strong>2단계</strong><button type="button" data-map="pl-step-delete-1" class="small quiet danger">삭제</button></div><div class="two-fields"><label>단계 제목<input data-map="pl-step-title-1" maxlength="60"></label><label>진행도 (0.0~1.0)<input data-map="pl-step-progress-1" type="number" min="0" max="1" step="0.05"></label></div><label>교사 관찰 안내 (학생에게 표시)<textarea data-map="pl-step-guide-1" rows="2" maxlength="300"></textarea></label><label>탐구 질문 (학생 답변용)<textarea data-map="pl-step-question-1" rows="2" maxlength="300"></textarea></label></div><div class="step-card" data-map="pl-step-box-2"><div class="step-card-header"><strong>3단계</strong><button type="button" data-map="pl-step-delete-2" class="small quiet danger">삭제</button></div><div class="two-fields"><label>단계 제목<input data-map="pl-step-title-2" maxlength="60"></label><label>진행도 (0.0~1.0)<input data-map="pl-step-progress-2" type="number" min="0" max="1" step="0.05"></label></div><label>교사 관찰 안내 (학생에게 표시)<textarea data-map="pl-step-guide-2" rows="2" maxlength="300"></textarea></label><label>탐구 질문 (학생 답변용)<textarea data-map="pl-step-question-2" rows="2" maxlength="300"></textarea></label></div><div class="step-card" data-map="pl-step-box-3"><div class="step-card-header"><strong>4단계</strong><button type="button" data-map="pl-step-delete-3" class="small quiet danger">삭제</button></div><div class="two-fields"><label>단계 제목<input data-map="pl-step-title-3" maxlength="60"></label><label>진행도 (0.0~1.0)<input data-map="pl-step-progress-3" type="number" min="0" max="1" step="0.05"></label></div><label>교사 관찰 안내 (학생에게 표시)<textarea data-map="pl-step-guide-3" rows="2" maxlength="300"></textarea></label><label>탐구 질문 (학생 답변용)<textarea data-map="pl-step-question-3" rows="2" maxlength="300"></textarea></label></div></div></div><div class="row wrap"><button data-map="pl-save" type="button" class="primary">과정 초안에 반영</button><button data-map="pl-preview" type="button">3D 관찰 미리보기</button></div></div></div><p data-map="status" class="map-status" role="status"></p>`;
   if(window.EduEntryEditor)queueMicrotask(()=>{if(!this.entryDisposed)this.entryEditor=new window.EduEntryEditor(this);});
   this.$=id=>root.querySelector('[data-map="'+id+'"]');this.canvas=this.$('canvas');this.ctx=this.canvas.getContext('2d');
   for(const [id,label]of Object.entries({width:'가로 칸 수',depth:'세로 칸 수',shape:'땅 모양',terrain:'지형 프리셋',relief:'높이 모양',elevation:'고저차 강도',layout:'길 구성',tool:'편집 도구',brush:'붓 크기','river-width':'도로/선 폭','process-kind':'과정 종류','process-step':'진행 단계','seafloor-depth':'해저 수심',rotation:'프롭 회전',scale:'프롭 크기',x:'배치 X',z:'배치 Z','pl-title':'과정 제목','pl-focus-x':'관찰 중심 X','pl-focus-z':'관찰 중심 Z'}))this.$(id).setAttribute('aria-label',label);
   for(const [name,values]of [['shape',M.SHAPES],['terrain',M.TERRAINS],['relief',M.RELIEFS],['layout',M.LAYOUTS]])for(const [value,label]of Object.entries(values)){const option=document.createElement('option');option.value=value;option.textContent=label;this.$(name).append(option);}
   const toolSelect=this.$('tool');
   // Road editing tools group
   const roadGroup=document.createElement('optgroup');roadGroup.label='도로 편집 도구 (수동 모드)';
   for(const [val,label]of [['road-node','도로 점(노드) 추가/이동'],['road-segment','직선 도로 구간 잇기'],['road-curve','곡선 도로 구간 잇기'],['road-delete','도로 노드/구간 삭제']]){
    const opt=document.createElement('option');opt.value=val;opt.textContent=label;roadGroup.append(opt);
   }
   toolSelect.append(roadGroup);
   // Registered assets group
   const assetGroup=document.createElement('optgroup');assetGroup.label='등록된 에셋 및 모델';this.assetGroup=assetGroup;this.assetPage=1;
   if(assetGroup.children.length)toolSelect.append(assetGroup);
   root.insertAdjacentHTML('afterbegin','<div class="asset-library-filter"><label>모델 종류<select data-map="asset-category" aria-label="모델 종류"></select></label><label>모델 검색<input data-map="asset-search" type="search" maxlength="100" placeholder="예: 참새, 도서관, 자전거" aria-label="모델 이름 검색"></label><p data-map="asset-count" class="fineprint" role="status">에셋 목록을 불러오고 있어요.</p><button data-map="asset-more" type="button" hidden>모델 더 보기</button></div>');
   const groups=[['선형 지형 그리기','line'],['면적 지형','area'],['점 요소','point'],['지형 스탬프 (점)','stamp-point'],['지형 스탬프 (선)','stamp-line'],['수중 레이어 (물 위)','sea'],['지하 레이어 (동굴)','cave']];
   for(const [groupLabel,usage] of groups){
    const group=document.createElement('optgroup');group.label=groupLabel;
    for(const entry of T.CATALOG){
     if(entry.status!=='available'||!entry.data)continue;
     const data=entry.data,spec=data.line?T.LINES[data.line]:data.area?T.AREAS[data.area]:data.point?T.POINTS[data.point]:data.stamp?T.STAMPS[data.stamp]:data.braided?T.BRAIDED[data.braided]:null;
     if(!spec)continue;
     const layer=spec.layer||null,stampLine=data.stamp&&spec.kind==='line',stampPoint=data.stamp&&spec.kind==='point';
     const target=usage==='line'?((data.line||data.braided)&&!data.stamp&&!layer):usage==='area'?(data.area&&!layer):usage==='point'?(data.point&&!layer):usage==='stamp-point'?stampPoint:usage==='stamp-line'?stampLine:layer===usage;
     if(!target)continue;
     const option=document.createElement('option');option.value='tool:'+entry.id;option.textContent=entry.label;group.append(option);
    }
    if(group.children.length)toolSelect.append(group);
   }
   for(const [id,label]of Object.entries(T.PROCESSES)){const option=document.createElement('option');option.value=id;option.textContent=label.label;this.$('process-kind').append(option);}
   const safe=fn=>()=>{try{fn();}catch(error){this.notice(message(error),true);}};
   this.$('apply').addEventListener('click',safe(()=>this.applySettings()));
   this.$('upgrade').addEventListener('click',safe(()=>{const next=L.defaultLesson(this.lesson.subject,this.lesson.seed);next.title=(this.lesson.title+' · 새 지형').slice(0,80);next.curriculum=L.clone(this.lesson.curriculum);next.curriculum.reviewed=false;this.commit(next,'새 지형 복사본을 만들었습니다.',{fork:true});}));
   this.$('undo').addEventListener('click',safe(()=>{this.cancelRiver();this.cancelRoad();if(!this.history.length)return;this.future.push(L.clone(this.lesson));this.lesson=this.history.pop();this.fill();this.render();this.onChange(L.clone(this.lesson));this.notice('직전 편집으로 되돌렸습니다.');}));
   this.$('redo').addEventListener('click',safe(()=>{this.cancelRiver();this.cancelRoad();if(!this.future.length)return;this.history.push(L.clone(this.lesson));this.lesson=this.future.pop();this.fill();this.render();this.onChange(L.clone(this.lesson));this.notice('되돌린 편집을 다시 적용했습니다.');}));
   this.$('clear').addEventListener('click',safe(()=>{const next=L.clone(this.lesson);next.assets=[];next.closures=[];next.landmarks=L.clone(L.POIS);if(next.map){next.map.cellEdits=[];next.map.heightEdits=[];}if(next.features)next.features=[];if(next.seafloor)next.seafloor={...next.seafloor,spots:[]};this.commit(next,'수동 지형·하천·입구·프롭·통제 편집을 초기화했습니다. 취소로 되돌릴 수 있습니다.');}));
   this.$('road-manual').addEventListener('click',safe(()=>{
    if(this.lesson.schema!==2)throw Error('새 지형으로 복사한 뒤 사용해 주세요.');
    const next=L.clone(this.lesson),world=L.worldFor(next);
    const nodes=world.nodes.map(n=>({id:n.id,x:n.x,z:n.z}));
    const segments=world.segments.map((s,idx)=>({id:'s-'+idx,from:s.from,to:s.to,width:s.width||6.4,controlPoints:s.controlPoints?[...s.controlPoints]:[]}));
    next.map.roadMode='manual';next.map.roadGraph={version:1,nodes,segments};
    this.commit(next,'현재 도로망을 수동 편집 모드로 복사했습니다. 노드와 곡선을 자유롭게 편집하세요.');
   }));
   this.$('road-auto').addEventListener('click',safe(()=>{
    const next=L.clone(this.lesson);next.map.roadMode='auto';delete next.map.roadGraph;
    this.commit(next,'자동 생성 도로로 되돌렸습니다. 필요하면 최근 편집 취소로 되돌릴 수 있습니다.');
   }));
   this.$('tool').addEventListener('change',()=>{if(!this.lineTools())this.cancelRiver();this.cancelRoad();this.$('process-bar').hidden=this.$('tool').value!=='process';this.previewLesson=null;this.draw();});
   for(const id of ['layer-sea','layer-cave'])this.$(id).addEventListener('change',()=>{this.draw();this.render();});
   this.$('cave-view').addEventListener('click',safe(()=>{this.previewViewMode=this.previewViewMode==='cave'?'surface':'cave';this.caveStation=0;this.updateCaveButtons();this.render();}));
   this.$('cave-exit').addEventListener('click',safe(()=>{this.previewViewMode='surface';this.updateCaveButtons();this.render();}));
   this.$('cave-prev').addEventListener('click',safe(()=>{if(this.view)this.view.setCaveStation((this.caveStation||0)-1);this.caveStation=this.view?this.view.caveStation:0;this.drawCaveSection();this.updateCaveButtons();}));
   this.$('cave-next').addEventListener('click',safe(()=>{if(this.view)this.view.setCaveStation((this.caveStation||0)+1);this.caveStation=this.view?this.view.caveStation:0;this.drawCaveSection();this.updateCaveButtons();}));
   this.$('process-kind').addEventListener('change',()=>this.updateProcess(true));
   this.$('process-step').addEventListener('input',()=>this.updateProcess());
   this.$('section-clear').addEventListener('click',()=>{this.section=null;this.$('section-panel').hidden=true;this.draw();});
   this.$('river-finish').addEventListener('click',safe(()=>this.finishRiver()));
   this.$('river-cancel').addEventListener('click',()=>this.cancelRiver(true));
   this.$('road-cancel').addEventListener('click',()=>this.cancelRoad(true));
   for(const id of ['grid','numbers'])this.$(id).addEventListener('change',()=>this.draw());this.$('coordinate').addEventListener('click',safe(()=>this.single(Number(this.$('x').value),Number(this.$('z').value))));
   this.$('camera').addEventListener('click',()=>this.view?.resetCamera());this.$('zoom-in').addEventListener('click',()=>{if(this.view)this.view.zoom=Math.max(.22,this.view.zoom*.8);});this.$('zoom-out').addEventListener('click',()=>{if(this.view)this.view.zoom=Math.min(4,this.view.zoom*1.25);});this.$('pl-add').addEventListener('click',safe(()=>this.addProcess()));this.$('pl-load-default').addEventListener('click',safe(()=>this.loadDefaultProcesses()));this.$('pl-delete').addEventListener('click',safe(()=>this.deleteProcess()));this.$('pl-select').addEventListener('change',()=>{this.selectedProcessId=this.$('pl-select').value;this.fillProcessLessons();});this.$('pl-pick-focus').addEventListener('click',()=>{this.pickingProcessFocus=true;this.notice('지도에서 관찰 중심 좌표를 클릭하세요.');this.$('pl-focus-hint').textContent='지도를 클릭하면 해당 좌표가 관찰 중심으로 지정됩니다.';});this.$('pl-add-step').addEventListener('click',safe(()=>this.addProcessStep()));this.$('pl-save').addEventListener('click',safe(()=>this.saveProcess()));this.$('pl-preview').addEventListener('click',()=>this.previewCurrentProcess());for(let n=0;n<4;n++)this.$('pl-step-delete-'+n).addEventListener('click',safe(()=>this.deleteProcessStep(n)));
   this.canvas.style.touchAction='none';
   this.canvas.addEventListener('pointerdown',event=>{event.preventDefault();const point=this.pointer(event);if(this.pickingProcessFocus){this.pickingProcessFocus=false;this.$('pl-focus-x').value=Math.round(point.x*10)/10;this.$('pl-focus-z').value=Math.round(point.z*10)/10;this.$('pl-focus-hint').textContent='좌표 ('+Math.round(point.x*10)/10+', '+Math.round(point.z*10)/10+')를 지정했습니다. 초안 반영을 눌러 저장하세요.';this.notice('관찰 중심 좌표를 ('+Math.round(point.x*10)/10+', '+Math.round(point.z*10)/10+')로 지정했습니다.');this.draw();return;}
    if(this.$('tool').value==='river-move'){this.beginRiverDrag(point.x,point.z,event.pointerId);return;}
    if(this.$('tool').value==='road-node'&&this.beginRoadDrag(point.x,point.z,event.pointerId))return;
    if(this.isBrush()){this.stroke={before:L.clone(this.lesson),visited:new Set(),id:event.pointerId};this.canvas.setPointerCapture(event.pointerId);this.paint(point.x,point.z);}else safe(()=>this.single(point.x,point.z))();});
   this.canvas.addEventListener('pointermove',event=>{
    if(this.stroke?.id===event.pointerId){const point=this.pointer(event);this.paint(point.x,point.z);}
    else if(this.riverDrag?.pointerId===event.pointerId){const point=this.pointer(event);this.moveRiverDrag(point.x,point.z);}
    else if(this.roadDrag?.pointerId===event.pointerId){const point=this.pointer(event);this.moveRoadDrag(point.x,point.z);}
   });
   this.canvas.addEventListener('keydown',event=>{
    if(this.riverDraft){if(event.code==='Enter'){event.preventDefault();safe(()=>this.finishRiver())();}else if(event.code==='Escape'){event.preventDefault();this.cancelRiver(true);}}
    if(this.roadDraft&&event.code==='Escape'){event.preventDefault();this.cancelRoad(true);}
   });
   for(const type of ['pointerup','lostpointercapture'])this.canvas.addEventListener(type,()=>{this.endStroke();this.endRiverDrag();this.endRoadDrag();});
   this.canvas.addEventListener('pointercancel',()=>{if(this.stroke){this.lesson=this.stroke.before;this.stroke=null;}if(this.riverDrag){this.lesson=this.riverDrag.before;this.riverDrag=null;}if(this.roadDrag){this.lesson=this.roadDrag.before;this.roadDrag=null;}this.render();});
   this.$('asset-category').addEventListener('change',()=>{this.assetPage=1;this.populateAssetOptions();});
   this.$('asset-search').addEventListener('input',()=>{this.assetPage=1;this.populateAssetOptions();});
   this.$('asset-more').addEventListener('click',()=>{this.assetPage++;this.populateAssetOptions();});
   this.populateAssetOptions();
   this.fill();this.render();
   Promise.resolve(A?.loadLibrary?.()).then(()=>this.populateAssetOptions()).catch(error=>{this.$('asset-count').textContent='모델 목록을 불러오지 못했습니다. 연결을 확인해 주세요.';this.notice(error.message,true);});
  }
  populateAssetOptions(){
   if(!this.assetGroup)return;
   const groupOf=item=>item.libraryGroup||({building:'건물',nature:'자연물',terrain:'지형 요소'}[item.category]||'기본 에셋');
   const embedded=location.protocol==='file:'?(window.EduWorldEmbeddedGLB||{}):null;
   const all=(A?.list?.()||[]).filter(item=>(item.glb||item.id.startsWith('blockout:'))&&(!embedded||!item.glb||typeof embedded[item.glb.url]==='string'));
   const families=[...new Set(all.map(groupOf))].sort((a,b)=>a.localeCompare(b,'ko'));
   const category=this.$('asset-category'),prior=category.value;
   category.replaceChildren(...[{value:'',label:'모든 종류'},...families.map(label=>({value:label,label}))].map(row=>{const option=document.createElement('option');option.value=row.value;option.textContent=row.label;return option;}));
   if(families.includes(prior))category.value=prior;
   const needle=this.$('asset-search').value.trim().toLocaleLowerCase(),selected=this.$('tool').value.replace(/^asset:/,'');
   const matches=all.filter(item=>(!category.value||groupOf(item)===category.value)&&(!needle||(item.searchText||[item.name,item.englishName,item.id,item.package?.path].join(' ')).toLocaleLowerCase().includes(needle))).sort((a,b)=>groupOf(a).localeCompare(groupOf(b),'ko')||a.name.localeCompare(b.name,'ko')||a.id.localeCompare(b.id));
   const limit=this.assetPage*80,shown=matches.slice(0,limit);this.assetGroup.replaceChildren();
   for(const item of shown){const option=document.createElement('option');option.value='asset:'+item.id;option.textContent=groupOf(item)+' · '+item.name;option.title=item.package?.path||item.id;this.assetGroup.append(option);}
   const picked=all.find(item=>item.id===selected);
   if(picked&&!shown.some(item=>item.id===picked.id)){const option=document.createElement('option');option.value='asset:'+picked.id;option.textContent='현재 선택 · '+picked.name;option.title=picked.package?.path||picked.id;this.assetGroup.append(option);}
   if(!this.toolOptionsAdded){this.$('tool').append(this.assetGroup);this.toolOptionsAdded=true;}
   const glbCount=matches.filter(item=>item.glb).length,blockoutCount=matches.length-glbCount;
   this.$('asset-count').textContent=glbCount.toLocaleString('ko-KR')+'개 GLB 모델'+(blockoutCount?' · 임시 모델 '+blockoutCount.toLocaleString('ko-KR')+'개':'')+' 중 '+shown.length.toLocaleString('ko-KR')+'개 표시 · 이름이나 종류로 찾을 수 있어요.';
   const more=this.$('asset-more');more.hidden=shown.length>=matches.length;more.textContent='모델 더 보기 ('+shown.length.toLocaleString('ko-KR')+'개 표시 중)';
  }
  notice(text,error=false){this.$('status').textContent=text;this.$('status').classList.toggle('error',error);this.onNotice(text,error);}
  setLesson(lesson,{keepHistory=false}={}){this.cancelRiver();this.cancelRoad();this.lesson=L.clone(lesson);this.selectedProcessId=this.lesson?.processLessons?.[0]?.id||null;if(!keepHistory){this.history=[];this.future=[];}this.fill();this.render();}
  fill(){
   const map=this.lesson.map||M.defaults();
   for(const id of ['width','depth','shape','terrain','relief','elevation','layout']){this.$(id).value=id==='terrain'?(map.terrain||'standard'):map[id];this.$(id).disabled=this.lesson.schema!==2;}
   this.$('apply').disabled=this.lesson.schema!==2;this.$('legacy').hidden=this.lesson.schema===2;this.$('upgrade').hidden=this.lesson.schema===2;this.$('undo').disabled=!this.history.length;this.$('redo').disabled=!this.future.length;
   const isManual=this.lesson.schema===2&&map.roadMode==='manual';
   this.$('road-manual').hidden=isManual||this.lesson.schema!==2;
   this.$('road-auto').hidden=!isManual;
   this.$('road-badge').textContent=isManual?'수동 도로 편집':'자동 생성 도로';this.fillProcessLessons();
  }
  commit(next,text,info={}){
   let valid=L.validate(next),entryReport=null;
   if(this.autoConnectBuildings&&!info.skipAutoEntries&&valid.schema===2&&window.EduSpaces){
    const previous=new Set(this.lesson.assets.map(asset=>asset.id)),added=valid.assets.filter(asset=>!previous.has(asset.id)&&A?.get(asset.assetId)?.glb&&window.EduSpaces.profileForAsset(asset.assetId)).map(asset=>asset.id);
    if(added.length){entryReport=window.EduSpaces.connectAll(valid,L.worldFor(valid),{instanceIds:added});
     if(entryReport.connected.length)valid=L.validate({...valid,interiorsVersion:1,interiors:entryReport.interiors});
     text+=' 출입 '+entryReport.connected.length+'개 자동 연결'+(entryReport.failed.length?' · '+entryReport.failed.length+'개는 입구 연결을 조정해 주세요.':'.');}
   }
   this.history.push(L.clone(this.lesson));if(this.history.length>30)this.history.shift();this.future=[];this.lesson=valid;this.fill();this.render();this.onChange(L.clone(valid),info);this.notice(text);if(entryReport)this.entryEditor?.showReport(entryReport);
  }
  changeSeed(seed){const next=L.clone(this.lesson);next.seed=C.parseSeed(seed);this.commit(next,'새 지도 번호로 땅 모양과 길을 생성했습니다. 수동 배치는 유지됩니다.');}
  applySettings(){const next=L.clone(this.lesson);if(next.schema!==2)throw Error('새 지형으로 복사한 뒤 사용해 주세요.');const old=next.map,oldPreset=old.terrain||'standard',nextMap={...old,width:Number(this.$('width').value),depth:Number(this.$('depth').value),shape:this.$('shape').value,terrain:this.$('terrain').value,relief:this.$('relief').value,elevation:Number(this.$('elevation').value),layout:this.$('layout').value};if(nextMap.width!==old.width||nextMap.depth!==old.depth){nextMap.cellEdits=[];nextMap.heightEdits=[];}if(nextMap.shape!==old.shape||nextMap.terrain!==oldPreset)nextMap.cellEdits=[];if(nextMap.terrain!==oldPreset)nextMap.heightEdits=[];if(nextMap.relief!==old.relief||nextMap.elevation!==old.elevation)nextMap.heightEdits=[];next.map=nextMap;this.commit(next,'맵 설정을 적용했습니다. 필요하면 최근 편집 취소로 되돌리세요.');}
  bounds(){return this.lesson.schema===2?L.worldFor(this.lesson).bounds:{minX:-42,minZ:-42,maxX:42,maxZ:42};}
  transform(){const b=this.bounds(),scale=Math.min(560/(b.maxX-b.minX),560/(b.maxZ-b.minZ));return {...b,scale,ox:(600-(b.maxX-b.minX)*scale)/2,oz:(600-(b.maxZ-b.minZ)*scale)/2};}
  pointer(event){const rect=this.canvas.getBoundingClientRect(),t=this.transform();return {x:((event.clientX-rect.left)*600/rect.width-t.ox)/t.scale+t.minX,z:((event.clientY-rect.top)*600/rect.height-t.oz)/t.scale+t.minZ};}
  isBrush(){return ['land','water','raise','lower','smooth'].includes(this.$('tool').value);}
  paint(x,z){if(!this.stroke)return;try{const tool=this.$('tool').value;if(this.lesson.schema!==2)throw Error('새 지형으로 복사한 뒤 지형 붓을 사용해 주세요.');const map=this.lesson.map,b=this.bounds(),vertex=['raise','lower','smooth'].includes(tool),i=vertex?Math.round((x-b.minX)/12):Math.floor((x-b.minX)/12),j=vertex?Math.round((z-b.minZ)/12):Math.floor((z-b.minZ)/12),id=i+','+j;if(this.stroke.visited.has(id))return;this.stroke.visited.add(id);this.modifyBrush(this.lesson,x,z);this.draw();}catch(error){this.lesson=this.stroke.before;this.stroke=null;this.render();this.notice(message(error),true);}}
  endStroke(){if(!this.stroke)return;const before=this.stroke.before,next=this.lesson;this.stroke=null;this.lesson=before;try{this.commit(next,'지형 붓 편집을 적용했습니다.');}catch(error){this.fill();this.render();this.notice(message(error),true);}}
  modifyBrush(lesson,x,z){const map=lesson.map;if(!map)throw Error('새 지형으로 복사한 뒤 사용해 주세요.');const world=L.worldFor(lesson),b=world.bounds,tool=this.$('tool').value,vertex=['raise','lower','smooth'].includes(tool),i=vertex?Math.round((x-b.minX)/12):Math.floor((x-b.minX)/12),j=vertex?Math.round((z-b.minZ)/12):Math.floor((z-b.minZ)/12),radius=Number(this.$('brush').value);if(i<0||j<0||i>=map.width+(vertex?1:0)||j>=map.depth+(vertex?1:0))throw Error('MAP_EDIT_POSITION');
   const field=vertex?'heightEdits':'cellEdits',edits=new Map(map[field].map(edit=>[edit.i+','+edit.j,edit]));for(let dj=-radius;dj<=radius;dj++)for(let di=-radius;di<=radius;di++){const ni=i+di,nj=j+dj;if(ni<0||nj<0||ni>=map.width+(vertex?1:0)||nj>=map.depth+(vertex?1:0)||Math.hypot(di,dj)>radius+.25)continue;const id=ni+','+nj;if(!vertex){edits.set(id,{i:ni,j:nj,land:tool==='land'});continue;}const current=world.terrain.heights[nj*(map.width+1)+ni];let height=current;if(tool==='smooth'){const nearby=[];for(let dz=-1;dz<=1;dz++)for(let dx=-1;dx<=1;dx++){const ix=ni+dx,iz=nj+dz;if(ix>=0&&iz>=0&&ix<=map.width&&iz<=map.depth)nearby.push(world.terrain.heights[iz*(map.width+1)+ix]);}height=(current+nearby.reduce((a,b)=>a+b,0)/nearby.length)/2;}else height=current+(tool==='raise'?1:-1)/(1+Math.hypot(di,dj)*.6);edits.set(id,{i:ni,j:nj,height:Math.round(Math.max(.6,Math.min(32,height))*1000)/1000});}map[field]=[...edits.values()];
  }
  brushValue(range){const brush=Number(this.$('brush').value);return Math.round((brush===0?range[0]:brush===1?(range[0]+range[1])/2:range[1])*10)/10;}
  toolInfo(){const value=this.$('tool').value;if(!value.startsWith('tool:'))return null;const entry=T.entry(value.slice(5));if(!entry||!entry.data||entry.status!=='available')return null;
   if(entry.data.stamp){const spec=T.STAMPS[entry.data.stamp];return spec?{entry,spec,usage:spec.kind==='line'?'stamp-line':'stamp-point',kind:entry.data.stamp}:null;}
   if(entry.data.line){const spec=T.LINES[entry.data.line];return spec?{entry,spec,usage:'line',kind:entry.data.line,layer:spec.layer||null}:null;}
   if(entry.data.area){const spec=T.AREAS[entry.data.area];return spec?{entry,spec,usage:'area',kind:entry.data.area,layer:spec.layer||null}:null;}
   if(entry.data.point){const spec=T.POINTS[entry.data.point];return spec?{entry,spec,usage:'point',kind:entry.data.point,layer:spec.layer||null}:null;}
   if(entry.data.braided){const spec=T.BRAIDED[entry.data.braided];return spec?{entry,spec,usage:'line',kind:entry.data.braided}:null;}
   return null;}
  lineTools(){return Boolean(this.toolInfo()&&['line','stamp-line'].includes(this.toolInfo().usage));}
  riverClick(x,z){if(this.lesson.schema!==2)throw Error('새 지형으로 복사한 뒤 이 도구를 사용해 주세요.');if(!this.riverDraft)this.riverDraft={points:[]};this.riverDraft.points.push({x:Math.round(x*10)/10,z:Math.round(z*10)/10});this.riverHint();this.draw();}
  riverHint(){const draft=this.riverDraft;if(!draft){this.$('river-bar').hidden=true;this.$('river-hint').textContent='';return;}this.$('river-bar').hidden=false;this.$('river-hint').textContent='점 '+draft.points.length+'개 · 두 점 이상이면 완료할 수 있습니다. 완료는 버튼이나 Enter, 취소는 Esc입니다.';}
  finishRiver(){const draft=this.riverDraft;if(!draft)return;if(draft.points.length<2)throw Error('RIVER_SHAPE');const info=this.toolInfo(),points=draft.points;this.riverDraft=null;this.riverHint();
   if(!info||!['line','stamp-line'].includes(info.usage))throw Error('선형 지형 도구를 먼저 선택해 주세요.');
   if(info.usage==='stamp-line'){this.applyLineStamp(info.kind,points);return;}
   const next=L.clone(this.lesson);
   if(info.usage==='line'&&info.entry.data.braided){
    const width=Math.max(info.spec.width[0],Math.min(info.spec.width[1],Number(this.$('river-width').value)));
    const feature={id:crypto.randomUUID(),type:'braided',kind:info.kind,points:[points[0],points[points.length-1]],width};
    next.features=[...(next.features||[]),feature];
    this.commit(next,info.entry.label+'을(를) 그렸습니다. 갈래 사이 모래톱은 지도 번호에 따라 정해집니다.');return;}
   const width=Math.max(info.spec.width[0],Math.min(info.spec.width[1],Number(this.$('river-width').value))),feature={id:crypto.randomUUID(),type:info.kind==='river'?'river':'line',points,width};
   if(info.kind!=='river')feature.kind=info.kind;
   if(info.layer)feature.layer=info.layer;
   next.features=[...(next.features||[]),feature];
   this.commit(next,info.entry.label+'을(를) 그렸습니다.'+(info.spec.blocks?' 이 구간은 걸을 수 없습니다.':''));}
  cancelRiver(notice=false){if(!this.riverDraft)return;this.riverDraft=null;this.riverHint();this.draw();if(notice)this.notice('그리기를 취소했습니다.');}
  cancelRoad(notice=false){if(!this.roadDraft)return;this.roadDraft=null;this.roadHint();this.draw();if(notice)this.notice('도로 연결을 취소했습니다.');}
  roadHint(){const draft=this.roadDraft;if(!draft){this.$('road-bar').hidden=true;this.$('road-hint').textContent='';return;}this.$('road-bar').hidden=false;this.$('road-hint').textContent=draft.step===1?'연결할 다음 노드를 클릭하세요 (취소는 Esc).':'곡선 제어점을 클릭한 후 끝 노드를 클릭하세요.';}
  ensureManualRoad(next){
   if(next.map.roadMode==='manual'&&next.map.roadGraph)return next.map.roadGraph;
   const world=L.worldFor(next);
   const nodes=world.nodes.map(n=>({id:n.id,x:n.x,z:n.z}));
   const segments=world.segments.map((s,idx)=>({id:'s-'+idx,from:s.from,to:s.to,width:s.width||6.4,controlPoints:s.controlPoints?[...s.controlPoints]:[]}));
   next.map.roadMode='manual';next.map.roadGraph={version:1,nodes,segments};
   return next.map.roadGraph;
  }
  beginRoadDrag(x,z,pointerId){
   if(this.lesson.schema!==2)return false;
   const graph=this.lesson.map?.roadGraph;if(!graph)return false;
   let best=null;
   for(const n of graph.nodes){
    const d=Math.hypot(n.x-x,n.z-z);if(d<5&&(!best||d<best.d))best={id:n.id,d};
   }
   if(!best)return false;
   this.roadDrag={id:best.id,before:L.clone(this.lesson),pointerId};
   this.canvas.setPointerCapture(pointerId);
   return true;
  }
  moveRoadDrag(x,z){
   if(!this.roadDrag)return;
   const graph=this.lesson.map?.roadGraph;if(!graph)return;
   const node=graph.nodes.find(n=>n.id===this.roadDrag.id);if(!node)return;
   if(this.$('snap').checked){x=Math.round(x/6)*6;z=Math.round(z/6)*6;}
   node.x=Math.round(x*10)/10;node.z=Math.round(z*10)/10;
   this.draw();
  }
  endRoadDrag(){
   if(!this.roadDrag)return;
   const before=this.roadDrag.before,next=this.lesson;this.roadDrag=null;this.lesson=before;
   try{this.commit(next,'도로 노드 위치를 이동했습니다.');}catch(error){this.fill();this.render();this.notice(message(error),true);}
  }
  placeFeature(info,x,z){const next=L.clone(this.lesson);if(next.schema!==2)throw Error('새 지형으로 복사한 뒤 지형 요소를 사용해 주세요.');
   const feature={id:crypto.randomUUID(),type:info.usage==='area'?'area':'point',kind:info.kind,x:Math.round(x*10)/10,z:Math.round(z*10)/10};
   if(info.layer)feature.layer=info.layer;
   if(info.usage==='area')feature.radius=this.brushValue(info.spec.radius);
   else{feature.size=this.brushValue(info.spec.size);feature.rotation=Number(this.$('rotation').value)%360;}
   next.features=[...(next.features||[]),feature];this.commit(next,info.entry.label+'을(를) 배치했습니다. 초안을 저장하면 보관됩니다.');}
  stampProfile(kind,vx,vz,cx,cz){const spec=T.STAMPS[kind],brush=Number(this.$('brush').value),radius=spec.radius?spec.radius[brush]:null,dist=Math.hypot(vx-cx,vz-cz),angle=Math.atan2(vz-cz,vx-cx),rot=Number(this.$('rotation').value)*Math.PI/180;
   if(kind==='doline')return dist<radius?-spec.depth[brush]*(1-Math.pow(dist/radius,2)):0;
   if(kind==='meteor'){if(dist>=radius)return 0;const rim=Math.max(0,1.2*Math.pow(1-Math.abs(dist-.8*radius)/(.2*radius),2));return -spec.depth[brush]*(1-Math.pow(dist/radius,2))+rim;}
   if(kind==='crater'){const peak=spec.peak[brush],crater=radius*.32;let rise=dist<radius?peak*Math.pow(1-dist/radius,1.5):0;if(dist<crater)rise=peak*Math.pow(1-crater/radius,1.5)-2.6*(1-dist/crater);return rise;}
   if(kind==='caldera'){const rim=2.4,inner=radius*.55,pit=spec.depth[brush];if(dist>=radius)return 0;if(dist>=inner)return rim*(1-(dist-inner)/(radius-inner));return rim-pit*(1-dist/inner);}
   if(kind==='mesa'||kind==='coastterrace'||kind==='riverterrace'){const height=spec.height[brush],inner=radius*.5;return dist<=inner?height:height*(1-(dist-inner)/(radius-inner));}
   if(kind==='alluvialfan')return dist<radius?spec.height[brush]*Math.pow(1-dist/radius,1.2):0;
   if(kind==='drumlin'){const effective=radius*(1+.5*Math.abs(Math.cos(angle-rot)));return dist<effective?spec.height[brush]*(1-Math.pow(dist/effective,2)):0;}
   if(kind==='cirque'){const open=(Math.cos(angle-rot)+1)/2;return dist<radius?-spec.depth[brush]*(1-Math.pow(dist/radius,2))*(1-.65*open):0;}
   return 0;}
  applyPointStamp(kind,x,z){const next=L.clone(this.lesson);if(next.schema!==2)throw Error('새 지형으로 복사한 뒤 지형 스탬프를 사용해 주세요.');
   const map=next.map,world=L.worldFor(next),b=world.bounds,edits=new Map(map.heightEdits.map(edit=>[edit.i+','+edit.j,edit]));
   for(let j=0;j<=map.depth;j++)for(let i=0;i<=map.width;i++){const delta=this.stampProfile(kind,b.minX+i*12,b.minZ+j*12,x,z);if(!delta)continue;
    const current=world.terrain.heights[j*(map.width+1)+i],height=Math.round(Math.max(.6,Math.min(32,current+delta))*1000)/1000;edits.set(i+','+j,{i,j,height});}
   map.heightEdits=[...edits.values()];this.commit(next,T.STAMPS[kind].label+' 스탬프를 적용했습니다. 취소로 되돌릴 수 있습니다.');}
  applyLineStamp(kind,points){const next=L.clone(this.lesson);if(next.schema!==2)throw Error('새 지형으로 복사한 뒤 지형 스탬프를 사용해 주세요.');
   const map=next.map,world=L.worldFor(next),b=world.bounds,spec=T.STAMPS[kind],brush=Number(this.$('brush').value),edits=new Map(map.heightEdits.map(edit=>[edit.i+','+edit.j,edit]));
   const ridge=['valley','canyon','moraine','esker','anticline','syncline'].includes(kind);
   for(let j=0;j<=map.depth;j++)for(let i=0;i<=map.width;i++){const x=b.minX+i*12,z=b.minZ+j*12;let delta=0;
    if(ridge){const half=spec.half[brush],d=M.polylineDistance(x,z,points);if(d<half)delta=-spec.depth[brush]*(1-Math.pow(d/half,2));}
    else if(kind==='fault'||kind==='seacliff'){const sd=M.signedPolylineDistance(x,z,points),band=spec.band[brush];if(sd>-band&&sd<band){const t=(sd+band)/(band*2);delta=spec.uplift[brush]*t*t*(3-2*t);}}
    else if(kind==='cuesta'){const sd=M.signedPolylineDistance(x,z,points),band=spec.band[brush];if(sd>0&&sd<band)delta=spec.uplift[brush]*(1-sd/band);else if(sd<=0&&sd>-band*.18)delta=spec.uplift[brush]*(-sd)/(band*.18);}
    else{const sd=M.signedPolylineDistance(x,z,points),band=spec.band[brush];if(Math.abs(sd)<band)delta=spec.uplift[brush]*(1-Math.abs(sd)/band);}
    if(delta){const current=world.terrain.heights[j*(map.width+1)+i],height=Math.round(Math.max(.6,Math.min(32,current+delta))*1000)/1000;edits.set(i+','+j,{i,j,height});}}
   map.heightEdits=[...edits.values()];this.commit(next,T.STAMPS[kind].label+' 스탬프를 적용했습니다. 취소로 되돌릴 수 있습니다.');}
  sectionClick(x,z){if(!this.section||this.section.b){this.section={a:{x:Math.round(x*10)/10,z:Math.round(z*10)/10},b:null};this.notice('단면의 끝점을 한 번 더 눌러 주세요.');}
   else this.section.b={x:Math.round(x*10)/10,z:Math.round(z*10)/10};
   this.$('section-panel').hidden=false;this.draw();this.drawSection();}
  seafloorSpot(tool,x,z){
   const lesson=this.previewLesson||this.lesson;
   if(lesson.schema!==2)throw Error('새 지형으로 복사한 뒤 해저 수심을 편집해 주세요.');
   if(!lesson.seafloor)lesson.seafloor={version:1,maxDepth:14,contourInterval:3,spots:[]};
   if(tool==='seafloor-spot-delete'){
    let best=null;
    for(const [index,spot]of (lesson.seafloor.spots||[]).entries()){
     const d=Math.hypot(spot.x-x,spot.z-z);
     if(d<spot.radius&&(!best||d<best.d))best={index,d};}
    if(!best)throw Error('지울 수심 지점 가까이를 눌러 주세요.');
    const next=L.clone(lesson);next.seafloor.spots.splice(best.index,1);
    this.commit(next,'해저 수심 지점을 지웠습니다.');return;}
   let depth=Number(this.$('seafloor-depth').value);
   if(!Number.isFinite(depth)||depth<1)throw Error('수심은 1단위 이상으로 입력해 주세요.');
   const maxDepth=(lesson.seafloor&&lesson.seafloor.maxDepth)||14;
   depth=Math.min(depth,maxDepth);
   if(M.onLand(L.worldFor(lesson),x,z))throw Error('수심 지점은 물 영역에 두어 주세요. 육지 위에는 바닥이 없습니다.');
   const world=L.worldFor(lesson);
   if(M.seafloorDepthAt(world,x,z)===null)throw Error('수심 지점은 바다 영역에 두어 주세요.');
   const radius=Math.max(6,Number(this.$('brush').value)*0+12);
   const next=L.clone(lesson);
   next.seafloor.spots=[...(next.seafloor.spots||[]),{id:crypto.randomUUID(),x:Math.round(x*10)/10,z:Math.round(z*10)/10,radius,depth:Math.round(depth*10)/10}];
   this.commit(next,`해저 수심 지점을 배치했습니다. 수심 ${Math.round(depth*10)/10} · 반경 ${radius}. 취소로 되돌릴 수 있습니다.`);
  }
  updateCaveButtons(){
   const lesson=this.previewLesson||this.lesson,world=lesson&&lesson.schema===2?L.worldFor(lesson):null;
   const hasCave=Boolean(world&&world.seafloor!==undefined&&(world.features||[]).some(f=>f.type==='line'&&f.kind==='cave'));
   const underground=this.previewViewMode==='cave'&&hasCave;
   for(const id of ['cave-view','cave-exit','cave-prev','cave-next','cave-hint'])this.$(id).hidden=!hasCave;
   this.$('cave-view').hidden=hasCave&&underground;
   this.$('cave-exit').hidden=!underground;
   this.$('cave-prev').hidden=!underground;this.$('cave-next').hidden=!underground;
   this.$('cave-section').hidden=!underground;
   this.$('cave-view').textContent=underground?'지하 시점':'지하 시점 열기';
   if(underground){const count=this.view?this.view.caveStationCount():0;
    this.$('cave-hint').textContent=`관찰점 ${count?((this.caveStation||0)%count)+1:0} / ${count} · 통로 중심선을 따라 이동합니다. 표면 복귀로 언제든 돌아올 수 있습니다.`;
   }else this.$('cave-hint').textContent='';
  }
  drawCaveSection(){
   const canvas=this.$('cave-section');if(canvas.hidden)return;
   const lesson=this.previewLesson||this.lesson,world=L.worldFor(lesson);
   const caves=(world.features||[]).filter(f=>f.type==='line'&&f.kind==='cave'&&f.points&&f.points.length>=2);
   const ctx=canvas.getContext('2d');ctx.clearRect(0,0,600,150);ctx.fillStyle='#efe9dc';ctx.fillRect(0,0,600,150);
   if(!caves.length)return;
   const cave=caves[(this.caveStation||0)%caves.length];
   const pts=cave.points,steps=60,profile=[];let maxH=-Infinity;
   for(let n=0;n<=steps;n++){const t=n/steps;let x=0,z=0;
    if(pts.length===2){x=pts[0].x+(pts[1].x-pts[0].x)*t;z=pts[0].z+(pts[1].z-pts[0].z)*t;}
    else{const seg=(pts.length-1)*t,idx=Math.min(pts.length-2,Math.floor(seg)),f=seg-idx;
     x=pts[idx].x+(pts[idx+1].x-pts[idx].x)*f;z=pts[idx].z+(pts[idx+1].z-pts[idx].z)*f;}
    const h=M.heightAt(world,x,z);profile.push({x,z,h});maxH=Math.max(maxH,h);}
   const floorDepth=profile.map(p=>{const d=M.seafloorDepthAt(world,p.x,p.z);return d===null?0:d;});
   const range=Math.max(maxH,1)+6;
   const surfaceY=h=>130-(h/range)*100;
   ctx.strokeStyle='#8a7a5c';ctx.lineWidth=2;ctx.beginPath();
   profile.forEach((p,n)=>{const y=surfaceY(p.h);n?ctx.lineTo(n/steps*600,y):ctx.moveTo(0,y);});ctx.stroke();
   ctx.fillStyle='#b09a72';ctx.beginPath();ctx.moveTo(0,150);
   profile.forEach((p,n)=>ctx.lineTo(n/steps*600,surfaceY(p.h)+2));ctx.lineTo(600,150);ctx.closePath();ctx.fill();
   const station=(this.caveStation||0)%cave.points.length;
   const ring={x:pts[station].x,z:pts[station].z},radius=(cave.width||6)/2,height=radius*.8;
   const cx=cave.points.length>1?station/(cave.points.length-1)*600:0;
   const surfaceH=M.heightAt(world,ring.x,ring.z),topY=surfaceY(surfaceH);
   const tunnelTop=surfaceY(surfaceH)- (surfaceY(surfaceH)-150)*0? surfaceY(surfaceH)+8:0;
   const tunnelY=surfaceY(surfaceH)+8,tunnelH=height/ range*100;
   ctx.strokeStyle='#5a4632';ctx.lineWidth=3;ctx.strokeRect(cx-20,tunnelY,40,Math.max(14,tunnelH));
   ctx.fillStyle='#7c644a';ctx.fillRect(cx-20,tunnelY,40,Math.max(14,tunnelH));
   ctx.fillStyle='#3d3020';ctx.beginPath();ctx.arc(cx,tunnelY+7,4,0,Math.PI*2);ctx.fill();
   ctx.fillStyle='#4c5a68';ctx.font='11px sans-serif';
   ctx.fillText(`동굴 단면 · 관찰점 ${station+1}/${cave.points.length} · 폭 ${cave.width||6}`,8,16);
  }
  drawSection(){const panel=this.$('section-canvas'),ctx=panel.getContext('2d');ctx.clearRect(0,0,600,130);ctx.fillStyle='#f7f4ea';ctx.fillRect(0,0,600,130);
   if(!this.section||!this.section.b)return;
   const lesson=this.previewLesson||this.lesson,world=L.worldFor(lesson),a=this.section.a,b=this.section.b,steps=120,points=[];let low=Infinity,high=-Infinity;
   for(let n=0;n<=steps;n++){const t=n/steps,h=M.heightAt(world,a.x+(b.x-a.x)*t,a.z+(b.z-a.z)*t);points.push(h);low=Math.min(low,h);high=Math.max(high,h);}
   const span=Math.max(high-low,2),surface=h=>26+((h-low)/span)*88;
   ctx.save();ctx.beginPath();ctx.moveTo(0,130);
   for(let n=0;n<=steps;n++)ctx.lineTo(n/steps*600,surface(points[n]));
   ctx.lineTo(600,130);ctx.closePath();ctx.clip();
   for(const [color,fraction] of [['#c2b48b',0],['#ab9a72',.28],['#93815d',.52],['#7c6a4d',.72]]){const y=26+88*fraction;ctx.fillStyle=color;ctx.fillRect(0,y,600,130-y);}
   ctx.restore();
   ctx.strokeStyle='#4c4234';ctx.lineWidth=2;ctx.beginPath();
   points.forEach((h,n)=>{const x=n/steps*600,y=surface(h);n?ctx.lineTo(x,y):ctx.moveTo(x,y);});ctx.stroke();
   ctx.fillStyle='#4c5a68';ctx.font='10px sans-serif';ctx.fillText('높이 '+low.toFixed(1)+' ~ '+high.toFixed(1)+' · 왼쪽 점→오른쪽 점',8,14);}
  processClick(x,z){this.processFocus={x:Math.round(x*10)/10,z:Math.round(z*10)/10};this.updateProcess(true);}
  updateProcess(noticeText){const kind=this.$('process-kind').value,step=Number(this.$('process-step').value)/100;
   if(!this.processFocus||!step){this.previewLesson=null;this.draw();if(noticeText)this.notice(T.PROCESSES[kind].note);return;}
   const world=L.worldFor(this.lesson),edits=window.EduProcess.apply(kind,world,this.processFocus.x,this.processFocus.z,step);
   const next=L.clone(this.lesson);next.map={...next.map,heightEdits:edits};this.previewLesson=next;this.draw();
   if(noticeText)this.notice(T.PROCESSES[kind].note+' (저장되지 않는 관찰용 미리보기입니다.)');}
  beginRiverDrag(x,z,pointerId){if(this.lesson.schema!==2){this.notice('새 지형으로 복사한 뒤 하천 점을 옮겨 주세요.',true);return;}let best=null;for(const f of this.lesson.features||[])if(f.type==='river'||(f.type==='line'&&f.kind==='river'))for(const [index,p]of f.points.entries()){const distance=Math.hypot(p.x-x,p.z-z);if(distance<5&&(!best||distance<best.distance))best={id:f.id,index,distance};}
   if(!best){this.notice('이동할 하천 점 가까이를 눌러 주세요.',true);return;}this.riverDrag={...best,before:L.clone(this.lesson),pointerId};this.canvas.setPointerCapture(pointerId);}
  moveRiverDrag(x,z){if(!this.riverDrag)return;const feature=this.lesson.features?.find(item=>item.id===this.riverDrag.id);if(!feature)return;feature.points[this.riverDrag.index]={x:Math.round(x*10)/10,z:Math.round(z*10)/10};this.draw();}
  endRiverDrag(){if(!this.riverDrag)return;const before=this.riverDrag.before,next=this.lesson;this.riverDrag=null;this.lesson=before;try{this.commit(next,'하천 점을 옮겼습니다.');}catch(error){this.fill();this.render();this.notice(message(error),true);}}
  single(x,z){if(!Number.isFinite(x)||!Number.isFinite(z))throw Error('좌표를 확인해 주세요.');const tool=this.$('tool').value,info=this.toolInfo();
   if(tool==='section'){this.sectionClick(x,z);return;}
   if(tool==='process'){this.processClick(x,z);return;}
   if(tool==='seafloor-spot'||tool==='seafloor-spot-delete'){this.seafloorSpot(tool,x,z);return;}
   if(info){
    if(info.usage==='line'||info.usage==='stamp-line'){this.riverClick(x,z);return;}
    if(info.usage==='stamp-point'){this.applyPointStamp(info.kind,x,z);return;}
    this.placeFeature(info,x,z);return;}
   if(this.isBrush()){const next=L.clone(this.lesson);this.modifyBrush(next,x,z);this.commit(next,'좌표에 지형 붓을 적용했습니다.');return;}
   const next=L.clone(this.lesson),world=L.worldFor(next);
   // Road Tools handling
   if(tool==='road-node'){
    if(next.schema!==2)throw Error('새 지형으로 복사한 뒤 사용해 주세요.');
    const graph=this.ensureManualRoad(next);
    let targetX=Math.round(x*10)/10,targetZ=Math.round(z*10)/10;
    if(this.$('snap').checked){targetX=Math.round(x/6)*6;targetZ=Math.round(z/6)*6;}
    const nid='n-'+(graph.nodes.length+1);
    graph.nodes.push({id:nid,x:targetX,z:targetZ});
    this.commit(next,'새 도로 점(노드)을 추가했습니다.');return;}
   if(tool==='road-segment'){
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
    this.commit(next,'곡선 도로 구간을 연결했습니다.');return;}
   if(tool==='road-delete'){
    if(next.schema!==2)throw Error('새 지형으로 복사한 뒤 사용해 주세요.');
    const graph=this.ensureManualRoad(next);
    let bestNode=null;for(const [idx,n]of graph.nodes.entries()){const d=Math.hypot(n.x-x,n.z-z);if(d<5&&(!bestNode||d<bestNode.d))bestNode={idx,id:n.id,d};}
    if(bestNode){
     graph.nodes.splice(bestNode.idx,1);
     graph.segments=graph.segments.filter(s=>s.from!==bestNode.id&&s.to!==bestNode.id);
     this.commit(next,'도로 노드와 연결 구간을 삭제했습니다.');return;
    }
    let bestSeg=null;
    for(const [idx,s]of graph.segments.entries()){
     const edge=world.segments?.find(item=>item.id===s.id);
     if(edge){const d=M.edgeDistance(x,z,edge);if(d<4&&(!bestSeg||d<bestSeg.d))bestSeg={idx,d};}
    }
    if(bestSeg){
     graph.segments.splice(bestSeg.idx,1);
     this.commit(next,'도로 구간을 삭제했습니다.');return;
    }
    throw Error('삭제할 도로 노드 또는 구간 가까이를 클릭해 주세요.');}
   if(tool==='river-delete'){if(this.lesson.schema!==2)throw Error('새 지형으로 복사한 뒤 사용해 주세요.');let best=null;for(const [featureIndex,feature]of (this.lesson.features||[]).entries())if(feature.type==='river'||(feature.type==='line'&&feature.kind==='river'))for(const [pointIndex,p]of feature.points.entries()){const distance=Math.hypot(p.x-x,p.z-z);if(distance<5&&(!best||distance<best.distance))best={featureIndex,pointIndex,distance};}
    if(!best)throw Error('지울 하천 점 가까이를 눌러 주세요.');const feature=next.features[best.featureIndex];feature.points.splice(best.pointIndex,1);if(feature.points.length<2)next.features.splice(best.featureIndex,1);this.commit(next,'하천 점을 지웠습니다. 점이 한 개 이하가 되면 하천이 사라집니다.');return;}
   if(tool.startsWith('landmark:')){const target=next.landmarks.find(p=>p.id===tool.split(':')[1]);target.x=Math.round(x*10)/10;target.z=Math.round(z*10)/10;}
   else if(tool==='closure'){let segments=world.segments;if(!segments){segments=[];for(const a of C.ROADS)for(const b of C.ROADS){if(b<36)segments.push({a:{x:a,z:b},b:{x:a,z:b+12}});if(a<36)segments.push({a:{x:a,z:b},b:{x:a+12,z:b}});}}const sorted=[...segments].sort((a,b)=>M.edgeDistance(x,z,a)-M.edgeDistance(x,z,b)),candidate=sorted[0];if(!candidate||M.edgeDistance(x,z,candidate)>6)throw Error('통제할 도로 가까이를 눌러 주세요.');const edge={a:{...candidate.a},b:{...candidate.b}},id=L.edgeKey(edge);next.closures=next.closures.some(e=>L.edgeKey(e)===id)?next.closures.filter(e=>L.edgeKey(e)!==id):[...next.closures,edge];}
   else if(tool==='erase'){const choices=next.assets.map((asset,index)=>({field:'assets',index,distance:Math.hypot(asset.x-x,asset.z-z)}));
    for(const [index,feature]of (next.features||[]).entries()){if(feature.points)for(const p of feature.points)choices.push({field:'features',index,distance:Math.hypot(p.x-x,p.z-z)});else choices.push({field:'features',index,distance:Math.hypot(feature.x-x,feature.z-z)});}
    for(const [index,spot]of ((next.seafloor||{}).spots||[]).entries())choices.push({field:'seafloor',index,distance:Math.hypot(spot.x-x,spot.z-z)});
    choices.sort((a,b)=>a.distance-b.distance);if(!(choices[0]?.distance<7))throw Error('직접 추가한 프롭이나 지형 요소 가까이를 눌러 주세요.');
    if(choices[0].field==='assets')next.assets.splice(choices[0].index,1);
    else if(choices[0].field==='seafloor')next.seafloor.spots.splice(choices[0].index,1);
    else next.features.splice(choices[0].index,1);}
   else if(tool.startsWith('asset:')){
    const assetId=tool.slice(6),spec=A?.get(assetId);
    if(this.$('snap').checked){const b=this.bounds();x=b.minX+(Math.floor((x-b.minX)/12)+.5)*12;z=b.minZ+(Math.floor((z-b.minZ)/12)+.5)*12;}
    const asset={id:crypto.randomUUID(),assetId,type:spec?.legacyType||'building',x:Math.round(x*100)/100,z:Math.round(z*100)/100,rotation:Number(this.$('rotation').value),scale:Number(this.$('scale').value)};
    next.assets.push(asset);
   }else{
    if(this.$('snap').checked){const b=this.bounds();x=b.minX+(Math.floor((x-b.minX)/12)+.5)*12;z=b.minZ+(Math.floor((z-b.minZ)/12)+.5)*12;}const asset={type:tool,x:Math.round(x*100)/100,z:Math.round(z*100)/100};if(next.schema===2)Object.assign(asset,{id:crypto.randomUUID(),assetId:'builtin:'+tool,rotation:Number(this.$('rotation').value),scale:Number(this.$('scale').value)});next.assets.push(asset);}
   if(next.interiors)next.interiors.bindings=next.interiors.bindings.filter(b=>next.assets.some(a=>a.id===b.instanceId));this.commit(next,'배치를 적용했습니다. 초안을 저장하면 보관됩니다.');
  }
  draw(){
   const ctx=this.ctx,t=this.transform(),px=x=>t.ox+(x-t.minX)*t.scale,pz=z=>t.oz+(z-t.minZ)*t.scale,world=L.worldFor(this.previewLesson||this.lesson);ctx.clearRect(0,0,600,600);ctx.fillStyle='#b0cdd1';ctx.fillRect(0,0,600,600);
   if(world.terrain){const terrain=world.terrain,land=(i,j)=>i>=0&&j>=0&&i<terrain.width&&j<terrain.depth&&terrain.cells[j*terrain.width+i];for(let j=0;j<terrain.depth;j++)for(let i=0;i<terrain.width;i++){const x=t.minX+i*12,z=t.minZ+j*12;if(!terrain.cells[j*terrain.width+i])continue;const height=M.heightAt(world,x+6,z+6),beach=!land(i,j-1)||!land(i,j+1)||!land(i-1,j)||!land(i+1,j),style=M.groundStyle(world.map.terrain,height);ctx.fillStyle=beach?'hsl(45,42%,'+(72+height*.3)+'%)':style?'hsl('+style.hue.toFixed(1)+','+style.sat+'%,'+style.light.toFixed(1)+'%)':'hsl('+(94-height*1.5)+',22%,'+(65+height*.8)+'%)';ctx.fillRect(px(x),pz(z),12*t.scale+.4,12*t.scale+.4);if(this.$('grid').checked){ctx.strokeStyle='#708e6b33';ctx.lineWidth=.6;ctx.strokeRect(px(x),pz(z),12*t.scale,12*t.scale);}if(this.$('numbers').checked){ctx.fillStyle='#4c6547';ctx.font='9px sans-serif';ctx.fillText(height.toFixed(1),px(x+2),pz(z+8));}}
    ctx.strokeStyle='#f4efda';ctx.lineCap='round';ctx.lineJoin='round';
    for(const edge of world.segments){
     ctx.lineWidth=(edge.width||6.4)*t.scale;
     ctx.beginPath();
     if(edge.points&&edge.points.length>=2)edge.points.forEach((p,n)=>n?ctx.lineTo(px(p.x),pz(p.z)):ctx.moveTo(px(p.x),pz(p.z)));
     else{ctx.moveTo(px(edge.a.x),pz(edge.a.z));ctx.lineTo(px(edge.b.x),pz(edge.b.z));}
     ctx.stroke();
    }
    if(world.wadis)for(const wadi of world.wadis){if(wadi.points.length<2)continue;ctx.lineJoin='round';ctx.lineCap='round';ctx.strokeStyle='#cbb086';ctx.lineWidth=Math.max(2,wadi.width*t.scale);ctx.beginPath();wadi.points.forEach((p,n)=>n?ctx.lineTo(px(p.x),pz(p.z)):ctx.moveTo(px(p.x),pz(p.z)));ctx.stroke();}}
   else{ctx.fillStyle='#dce6ca';ctx.fillRect(0,0,600,600);ctx.strokeStyle='#fbf9ed';ctx.lineWidth=6.4*t.scale;for(const line of C.ROADS){ctx.beginPath();ctx.moveTo(px(line),0);ctx.lineTo(px(line),600);ctx.stroke();ctx.beginPath();ctx.moveTo(0,pz(line));ctx.lineTo(600,pz(line));ctx.stroke();}}
   if(world.terrain){
    const waters=world.water||{rivers:[],lakes:[]},showSea=this.$('layer-sea').checked,showCave=this.$('layer-cave').checked;
    const kindOf=f=>f.type==='river'?'river':f.type==='lake'?(f.shape==='oxbow'?'oxbow':'lake'):f.type==='waterfall'?'waterfall':f.type==='dune'?'dune':f.type==='tidalflat'?'tidalflat':f.kind;
    const specOf=f=>f.type==='line'?T.LINES[kindOf(f)]:['area','lake','dune','tidalflat'].includes(f.type)?T.AREAS[kindOf(f)]:T.POINTS[kindOf(f)];
    const visible=f=>!f.layer||(f.layer==='sea'?showSea:f.layer==='cave'?showCave:true);
    for(const river of waters.rivers){if(river.points.length<2)continue;ctx.lineJoin='round';ctx.lineCap='round';ctx.strokeStyle='#41718c';ctx.lineWidth=Math.max(2,river.width*t.scale);ctx.beginPath();river.points.forEach((p,n)=>n?ctx.lineTo(px(p.x),pz(p.z)):ctx.moveTo(px(p.x),pz(p.z)));ctx.stroke();ctx.strokeStyle='#7fb7cf';ctx.lineWidth=Math.max(1,river.width*t.scale*.42);ctx.stroke();}
    for(const lake of waters.lakes){ctx.fillStyle='#6fa7bf';ctx.beginPath();if(lake.shape==='oxbow'){const turn=(lake.rotation||0)*Math.PI/180;ctx.arc(px(lake.x),pz(lake.z),lake.radius*t.scale,turn-Math.PI*10/18,turn+Math.PI*10/18);ctx.arc(px(lake.x),pz(lake.z),lake.radius*.52*t.scale,turn+Math.PI*10/18,turn-Math.PI*10/18,true);}else ctx.arc(px(lake.x),pz(lake.z),lake.radius*t.scale,0,Math.PI*2);ctx.fill();}
    for(const f of this.lesson.features||[]){
     if(!visible(f))continue;const spec=specOf(f);if(!spec)continue;
     if(f.points){
      if(f.type==='river')continue;
      ctx.lineJoin='round';ctx.lineCap='round';ctx.strokeStyle=T.SURFACE_2D[spec.surface]||'#8a8a7a';ctx.lineWidth=Math.max(2,f.width*t.scale);ctx.beginPath();f.points.forEach((p,n)=>n?ctx.lineTo(px(p.x),pz(p.z)):ctx.moveTo(px(p.x),pz(p.z)));ctx.stroke();
      if(f.layer==='cave'){ctx.strokeStyle='#3d332a';ctx.lineWidth=1;ctx.setLineDash([4,3]);ctx.stroke();ctx.setLineDash([]);}
     }else if(['area','lake','dune','tidalflat'].includes(f.type)){
      if(f.type==='lake')continue;
      ctx.fillStyle=T.SURFACE_2D[spec.surface]||'#8a8a7a';ctx.beginPath();ctx.arc(px(f.x),pz(f.z),f.radius*t.scale,0,Math.PI*2);ctx.fill();
      if(spec.relief){ctx.strokeStyle='#00000022';ctx.lineWidth=1;ctx.stroke();}
     }else{
      const kind=kindOf(f),color=T.POINT_2D[kind]||'#5a5a4a',r=Math.max(3,(f.size||3)*t.scale*.6);
      if(kind==='waterfall'||kind==='pothole'){ctx.fillStyle=color;ctx.fillRect(px(f.x)-3,pz(f.z)-3,6,6);ctx.fillStyle='#eef6f8';ctx.fillRect(px(f.x)-1,pz(f.z)-1,2,2);}
      else{ctx.fillStyle=color;ctx.beginPath();ctx.arc(px(f.x),pz(f.z),r,0,Math.PI*2);ctx.fill();ctx.strokeStyle='#00000033';ctx.lineWidth=1;ctx.stroke();}
     }}
    if(this.section?.a){ctx.strokeStyle='#b2483a';ctx.lineWidth=2;ctx.setLineDash([8,4]);ctx.beginPath();ctx.moveTo(px(this.section.a.x),pz(this.section.a.z));this.section.b?ctx.lineTo(px(this.section.b.x),pz(this.section.b.z)):ctx.lineTo(px(this.section.a.x)+1,pz(this.section.a.z));ctx.stroke();ctx.setLineDash([]);}
    if(this.riverDraft?.points.length){const draft=this.riverDraft.points;ctx.setLineDash([6,4]);ctx.lineJoin='round';ctx.lineCap='round';ctx.strokeStyle='#41718c';ctx.lineWidth=Math.max(2,Number(this.$('river-width').value)*t.scale);ctx.beginPath();draft.forEach((p,n)=>n?ctx.lineTo(px(p.x),pz(p.z)):ctx.moveTo(px(p.x),pz(p.z)));ctx.stroke();ctx.setLineDash([]);}
    if(['river-move','river-delete'].includes(this.$('tool').value)||(this.toolInfo()&&this.toolInfo().kind==='river'))for(const f of this.lesson.features||[])if(f.type==='river'||(f.type==='line'&&f.kind==='river'))for(const p of f.points){ctx.fillStyle='#eef6f8';ctx.strokeStyle='#2e5a75';ctx.lineWidth=1;ctx.beginPath();ctx.arc(px(p.x),pz(p.z),3.2,0,Math.PI*2);ctx.fill();ctx.stroke();}
    if(world.seafloor&&this.$('layer-sea').checked){
     const step=6,cols=Math.ceil(240/step)+1,rows=cols,minX=world.bounds.minX,minZ=world.bounds.minZ;
     const sample=[];
     for(let r=0;r<rows;r++){sample[r]=[];for(let c=0;c<cols;c++){sample[r][c]=M.seafloorDepthAt(world,minX+c*step,minZ+r*step);}}
     ctx.strokeStyle='#cfe9f2';ctx.lineWidth=1;
     const interval=world.seafloor.contourInterval;
     for(let level=interval;level<=world.seafloor.maxDepth;level+=interval){
      ctx.beginPath();
      for(let r=0;r+1<rows;r++)for(let c=0;c+1<cols;c++){
       const v=[[sample[r][c],c*step,r*step],[sample[r][c+1],(c+1)*step,r*step],[sample[r+1][c+1],(c+1)*step,(r+1)*step],[sample[r+1][c],c*step,(r+1)*step]];
       if(v.some(p=>p[0]===null))continue;
       const crossings=[];
       for(let k=0;k<4;k++){const p0=v[k],p1=v[(k+1)%4];
        if((p0[0]-level)*(p1[0]-level)<0){const t=(level-p0[0])/(p1[0]-p0[0]);crossings.push([p0[1]+(p1[1]-p0[1])*t,p0[2]+(p1[2]-p0[2])*t]);}}
       if(crossings.length>=2){ctx.moveTo(px(minX+crossings[0][0]),pz(minZ+crossings[0][1]));ctx.lineTo(px(minX+crossings[1][0]),pz(minZ+crossings[1][1]));}}
      ctx.stroke();}
     for(const spot of world.seafloor.spots){
      ctx.fillStyle=spot.depth>=world.seafloor.maxDepth*.8?'#2c4d66':'#4a7a96';
      ctx.beginPath();ctx.arc(px(spot.x),pz(spot.z),4,0,Math.PI*2);ctx.fill();
      ctx.fillStyle='#eaf4f8';ctx.font='8px sans-serif';ctx.fillText(String(spot.depth),px(spot.x)+5,pz(spot.z)+3);}}
   }
   // Manual road node indicators and draft guide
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
   }
   for(const b of world.buildings){ctx.fillStyle='#99aa8d';ctx.fillRect(px(b.x-b.width/2),pz(b.z-b.depth/2),b.width*t.scale,b.depth*t.scale);}for(const tree of world.trees){ctx.fillStyle='#6f955f';ctx.beginPath();ctx.arc(px(tree.x),pz(tree.z),Math.max(1,tree.scale*t.scale),0,Math.PI*2);ctx.fill();}
   for(const edge of this.lesson.closures){ctx.strokeStyle='#bd8066';ctx.lineWidth=Math.max(2,1.4*t.scale);ctx.beginPath();ctx.moveTo(px(edge.a.x),pz(edge.a.z));ctx.lineTo(px(edge.b.x),pz(edge.b.z));ctx.stroke();}
   for(const a of this.lesson.assets){
    const scale=a.scale||1;ctx.save();ctx.translate(px(a.x),pz(a.z));ctx.rotate((a.rotation||0)*Math.PI/180);
    if(a.assetId==='blockout:community_center'){
     ctx.fillStyle='#8d9e96';ctx.fillRect(-3*t.scale*scale,-3*t.scale*scale,6*t.scale*scale,6*t.scale*scale);
     ctx.fillStyle='#b86b53';ctx.fillRect(-2.2*t.scale*scale,-2.2*t.scale*scale,4.4*t.scale*scale,4.4*t.scale*scale);
     ctx.fillStyle='#e4decb';ctx.fillRect(-1.3*t.scale*scale,2.2*t.scale*scale,2.6*t.scale*scale,0.9*t.scale*scale);
    }else if(a.assetId==='blockout:clock_tower'){
     ctx.fillStyle='#a08e7a';ctx.fillRect(-1.2*t.scale*scale,-1.2*t.scale*scale,2.4*t.scale*scale,2.4*t.scale*scale);
     ctx.fillStyle='#537482';ctx.beginPath();ctx.arc(0,0,0.8*t.scale*scale,0,Math.PI*2);ctx.fill();
    }else{
     ctx.fillStyle=a.type==='building'?'#6f8c9b':a.type==='tree'?'#497b50':'#c0a05c';ctx.fillRect(-2*t.scale*scale,-2*t.scale*scale,4*t.scale*scale,4*t.scale*scale);
    }
    ctx.restore();
   }
   for(const p of this.lesson.landmarks){
    const reachable=Boolean(L.path(this.lesson,{x:0,z:0},p));
    ctx.fillStyle=reachable?'#b28b44':'#d9534f';ctx.beginPath();ctx.arc(px(p.x),pz(p.z),4,0,Math.PI*2);ctx.fill();
    ctx.font='10px sans-serif';ctx.fillStyle=reachable?'#405c3b':'#c9302c';
    ctx.fillText(p.name+(reachable?'':' (단절)'),px(p.x)+6,pz(p.z)-5);
   }
   ctx.fillStyle='#3e7052';ctx.beginPath();ctx.arc(px(0),pz(0),4,0,Math.PI*2);ctx.fill();
   this.$('hash').textContent='MAP '+world.fingerprint;
   if(world.terrain){
    const heights=world.terrain.heights;
    const roadDesc=world.map?.roadMode==='manual'?' · 수동 도로망 ('+world.nodes.length+'노드)':' · 자동 도로 ('+world.segments.length+'구간)';
    this.$('summary').textContent=world.terrain.width+'×'+world.terrain.depth+'칸 · 땅 '+world.terrain.cells.filter(Boolean).length+'칸 · 높이 '+Math.min(...heights).toFixed(1)+'~'+Math.max(...heights).toFixed(1)+roadDesc+((this.lesson.features||[]).length?' · 지형 요소 '+this.lesson.features.length+'개':'');
   }else this.$('summary').textContent='이전 평면 지도 · 지도 번호 '+this.lesson.seed;
  }
  render(){this.entryEditor?.refresh();this.draw();try{if(!this.view)this.view=new window.EduWorldView(this.$('preview'),{editor:true});const lesson=this.previewLesson||this.lesson;this.view.update({actor:{id:'map-preview',role:'teacher'},run:{hash:L.worldFor(lesson).fingerprint,lesson,layers:{sea:this.$('layer-sea').checked,cave:this.$('layer-cave').checked},viewMode:this.previewViewMode,caveStation:this.caveStation,players:[]}});this.updateCaveButtons();window._caveView=this.view;if(this.previewViewMode==='cave')this.drawCaveSection();}catch(error){this.$('preview-error').hidden=false;this.$('preview-error').textContent='3D 미리보기를 표시할 수 없습니다. 2D 편집은 계속 사용할 수 있습니다.';}}
   getCurrentProcess(){const procs=this.lesson?.processLessons||[];return procs.find(p=>p.id===this.selectedProcessId)||procs[0]||null;}
   fillProcessLessons(){
    const isSchema2=this.lesson.schema===2,panel=this.$('process-editor');
    if(panel)panel.hidden=!isSchema2;
    if(!isSchema2)return;
    const procs=this.lesson.processLessons||[],select=this.$('pl-select');
    if(select){
      select.replaceChildren();
      if(!procs.length){const opt=document.createElement('option');opt.value='';opt.textContent='등록된 지형 과정 없음';select.append(opt);}
      else for(const p of procs){const opt=document.createElement('option');opt.value=p.id;opt.textContent=p.title+' ('+(p.kind==='meander_oxbow'?'우각호':'선상지')+')';if(p.id===this.selectedProcessId)opt.selected=true;select.append(opt);}
    }
    if(!procs.some(p=>p.id===this.selectedProcessId)){this.selectedProcessId=procs[0]?.id||null;if(select&&this.selectedProcessId)select.value=this.selectedProcessId;}
    const form=this.$('pl-form'),delBtn=this.$('pl-delete');
    if(!this.selectedProcessId){if(form)form.hidden=true;if(delBtn)delBtn.disabled=true;return;}
    if(form)form.hidden=false;if(delBtn)delBtn.disabled=false;
    const current=this.getCurrentProcess();if(!current)return;
    this.$('pl-kind').value=current.kind;this.$('pl-title').value=current.title;this.$('pl-focus-x').value=current.focus.x;this.$('pl-focus-z').value=current.focus.z;this.$('pl-focus-hint').textContent='';
    for(let n=0;n<4;n++){
      const box=this.$('pl-step-box-'+n);if(!box)continue;
      if(n<current.steps.length){
        box.hidden=false;const step=current.steps[n];
        this.$('pl-step-title-'+n).value=step.title;this.$('pl-step-guide-'+n).value=step.guide;this.$('pl-step-question-'+n).value=step.question;this.$('pl-step-progress-'+n).value=step.progress;
        const delStepBtn=this.$('pl-step-delete-'+n);if(delStepBtn)delStepBtn.disabled=current.steps.length<=2;
      }else box.hidden=true;
    }
    const addStepBtn=this.$('pl-add-step');if(addStepBtn)addStepBtn.disabled=current.steps.length>=4;
   }
   addProcess(){
    if(this.lesson.schema!==2)throw Error('새 지형으로 복사한 뒤 지형 과정을 추가해 주세요.');
    const next=L.clone(this.lesson);next.processLessons=next.processLessons||[];
    if(next.processLessons.length>=4)throw Error('PROCESS_LIMIT');
    const id='proc_'+Date.now().toString(36)+Math.random().toString(36).slice(2,6);
    const newProc={id,kind:'alluvial_fan_to_floodplain',title:'새 지형 과정 '+(next.processLessons.length+1),focus:{x:0,z:0},steps:[{id:'step_1',title:'1단계: 초기 모습',guide:'지형의 초기 모습을 관찰하세요.',question:'초기 형태는 어떠한가요?',progress:0},{id:'step_2',title:'2단계: 발달 모습',guide:'지형이 발달한 모습을 관찰하세요.',question:'어떤 특징이 나타나나요?',progress:1}]};
    next.processLessons.push(newProc);this.selectedProcessId=id;this.commit(next,'새 지형 과정을 추가했습니다.');
   }
   loadDefaultProcesses(){
    if(this.lesson.schema!==2)throw Error('새 지형으로 복사한 뒤 지형 과정을 불러와 주세요.');
    const next=L.clone(this.lesson);next.processLessons=L.clone(L.DEFAULT_PROCESS_LESSONS);this.selectedProcessId=next.processLessons[0]?.id||null;this.commit(next,'교육과정 표준 지형 과정 2종을 불러왔습니다.');
   }
   deleteProcess(){
    if(!this.selectedProcessId)return;
    const next=L.clone(this.lesson);next.processLessons=(next.processLessons||[]).filter(p=>p.id!==this.selectedProcessId);this.selectedProcessId=next.processLessons[0]?.id||null;this.commit(next,'선택한 지형 과정을 삭제했습니다.');
   }
   addProcessStep(){
    const current=this.getCurrentProcess();if(!current)throw Error('편집할 과정을 먼저 선택해 주세요.');
    if(current.steps.length>=4)throw Error('PROCESS_STEPS_INVALID');
    const next=L.clone(this.lesson),target=(next.processLessons||[]).find(p=>p.id===current.id);
    const newIdx=target.steps.length+1,lastProgress=target.steps.length?target.steps[target.steps.length-1].progress:0;
    const progress=Math.min(1,Math.round((lastProgress+(1-lastProgress)/2)*100)/100);
    target.steps.push({id:'step_'+newIdx+'_'+Math.random().toString(36).slice(2,6),title:newIdx+'단계: 변화 관찰',guide:'변화 과정을 자세히 관찰하세요.',question:'어떤 변화가 나타났나요?',progress});
    this.commit(next,'단계를 추가했습니다.');
   }
   deleteProcessStep(n){
    const current=this.getCurrentProcess();if(!current)throw Error('편집할 과정을 먼저 선택해 주세요.');
    if(current.steps.length<=2)throw Error('PROCESS_STEPS_INVALID');
    const next=L.clone(this.lesson),target=(next.processLessons||[]).find(p=>p.id===current.id);
    target.steps.splice(n,1);this.commit(next,'단계를 삭제했습니다.');
   }
   saveProcess(){
    const current=this.getCurrentProcess();if(!current)throw Error('편집할 과정을 먼저 선택해 주세요.');
    const next=L.clone(this.lesson),target=(next.processLessons||[]).find(p=>p.id===current.id);
    if(!target)throw Error('PROCESS_INVALID');
    target.kind=this.$('pl-kind').value;target.title=this.$('pl-title').value.trim();
    const fx=Number(this.$('pl-focus-x').value),fz=Number(this.$('pl-focus-z').value);
    if(!Number.isFinite(fx)||!Number.isFinite(fz))throw Error('PROCESS_FOCUS_INVALID');
    target.focus={x:Math.round(fx*10)/10,z:Math.round(fz*10)/10};
    const steps=[];
    for(let n=0;n<target.steps.length;n++){
      const sId=target.steps[n]?.id||('step_'+(n+1));
      const title=(this.$('pl-step-title-'+n).value||'').trim();
      const guide=(this.$('pl-step-guide-'+n).value||'').trim();
      const question=(this.$('pl-step-question-'+n).value||'').trim();
      const progress=Number(this.$('pl-step-progress-'+n).value||0);
      steps.push({id:sId,title,guide,question,progress});
    }
    target.steps=steps;this.commit(next,'지형 과정 수업 구성을 초안에 반영했습니다.');
   }
   previewCurrentProcess(){
    const current=this.getCurrentProcess();if(!current)return;
    const world=L.worldFor(this.lesson),stepIdx=current.steps[1]?current.steps[1].progress:0.5;
    const edits=window.EduProcess.apply(current.kind,world,current.focus.x,current.focus.z,stepIdx);
    const next=L.clone(this.lesson);next.map={...next.map,heightEdits:edits};this.previewLesson=next;this.draw();this.render();this.notice(current.title+' 관찰 미리보기를 적용했습니다. (저장되지 않는 3D 관찰용 미리보기입니다.)');
   }

  dispose(){this.entryDisposed=true;this.entryPreview?.dispose();this.view?.dispose();}
 }
 window.EduMapEditor=MapEditor;
})();
