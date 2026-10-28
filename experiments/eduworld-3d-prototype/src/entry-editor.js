(() => {
 'use strict';const S=window.EduSpaces,L=window.EduLessons,M=window.EduMap;
 const vectors={KeyW:[0,-1],ArrowUp:[0,-1],KeyS:[0,1],ArrowDown:[0,1],KeyA:[-1,0],ArrowLeft:[-1,0],KeyD:[1,0],ArrowRight:[1,0]};
 class EntryPreview{
  constructor(editor,instanceId){
   this.editor=editor;this.lesson=L.clone(editor.lesson);this.keys=new Set();this.pointers=new Map();this.seq=0;this.closed=false;
   const world=L.worldFor(this.lesson),entry=S.resolve(this.lesson,instanceId),point=entry?S.safeOutside(this.lesson,world,entry):S.walkEntryFor(this.lesson,world,instanceId);if(!point)throw Error('INTERIOR_NOT_READY');this.actor={id:'entry-preview',name:'체험자',spaceId:'outdoor',floorId:'ground',spaceEpoch:0,heading:Math.PI,...point};
   this.state={actor:{id:this.actor.id,name:'체험자',role:'student'},run:{id:'local-entry-preview',mode:'explore',status:'running',frozen:false,hash:world.fingerprint,lesson:this.lesson,players:[this.actor],layers:{sea:false,cave:false}}};
   const dialog=document.createElement('dialog');this.dialog=dialog;dialog.className='entry-preview-dialog';dialog.innerHTML='<header class="row spread"><strong>출입 체험 · 편집 내용에 저장되지 않음</strong><button type="button" data-local="close">체험 닫기</button></header><canvas data-local="scene" tabindex="0" aria-label="출입 체험 · 방향키 또는 WASD로 이동"></canvas><div data-local="entry"></div><div class="row wrap" aria-label="체험 이동 버튼"><button data-vector="0,-1" aria-label="북쪽 이동">↑</button><button data-vector="-1,0" aria-label="서쪽 이동">←</button><button data-vector="0,1" aria-label="남쪽 이동">↓</button><button data-vector="1,0" aria-label="동쪽 이동">→</button></div><p class="fineprint">방향키·WASD로 이동하고 E 또는 들어가기를 누르세요. 이 화면은 혼자 하는 편집기 체험이며 학급 서버에 연결되지 않습니다.</p>';
   if(!entry)dialog.querySelector('.fineprint').textContent='방향키·WASD 또는 화살표 버튼으로 계단을 오르내려 보세요. 마루에서는 지붕이 잠시 걷혀 내부가 보입니다. 이 체험은 편집 내용에 저장되지 않습니다.';
   document.body.append(dialog);dialog.showModal();editor.view&&(editor.view.suspended=true);
   this.view=new window.EduWorldView(dialog.querySelector('canvas'));this.view.update(this.state);this.view.yaw=-.35;this.view.zoom=.45;
   this.controls=new window.EduEntryControls(dialog.querySelector('[data-local="entry"]'),{getState:()=>this.state,getView:()=>this.view,send:(a,d)=>this.command(a,d),refresh:async()=>this.update(),onTransition:()=>this.clear(),onError:text=>editor.notice(text,true)});
   dialog.querySelector('[data-local="close"]').onclick=()=>this.dispose();dialog.addEventListener('cancel',e=>{e.preventDefault();this.dispose();});
   this.down=e=>{if(vectors[e.code]&&!e.target?.closest?.('input,textarea,select,button')){e.preventDefault();this.keys.add(e.code);}};this.up=e=>this.keys.delete(e.code);this.blur=()=>this.clear();
   window.addEventListener('keydown',this.down);window.addEventListener('keyup',this.up);window.addEventListener('blur',this.blur);document.addEventListener('visibilitychange',this.blur);
   for(const b of dialog.querySelectorAll('[data-vector]')){b.addEventListener('pointerdown',e=>{e.preventDefault();b.setPointerCapture(e.pointerId);this.pointers.set(e.pointerId,b.dataset.vector.split(',').map(Number));});for(const type of ['pointerup','pointercancel','lostpointercapture'])b.addEventListener(type,e=>this.pointers.delete(e.pointerId));}
   this.timer=setInterval(()=>{if(this.closed||document.hidden||this.controls.busy)return;let x=0,z=0;for(const key of this.keys){x+=vectors[key][0];z+=vectors[key][1];}for(const p of this.pointers.values()){x+=p[0];z+=p[1];}if(x||z)this.command('move',{x,z,spaceEpoch:this.actor.spaceEpoch});this.controls.update();},100);
   dialog.querySelector('canvas').focus();
  }
  clear(){this.keys.clear();this.pointers.clear();}
  update(){this.actor.locationName=(S.bySpace(this.lesson,this.actor.spaceId)?.spec.name||S.walkLocation(this.lesson,L.worldFor(this.lesson),this.actor)||'마을 밖')+(this.actor.spaceId==='outdoor'?'':' · 1층');this.view.update(this.state);this.controls?.update();}
  async command(action,data){
   if(data.spaceEpoch!==this.actor.spaceEpoch)throw Error('SPACE_STALE');const a=this.actor,world=L.worldFor(this.lesson),entry=S.bySpace(this.lesson,a.spaceId);
   if(action==='enter_prepare'){const r=S.nearest(this.lesson,a);if(!r||r.asset.id!==data.instanceId)throw Error('ENTRANCE_TOO_FAR');this.pending={instanceId:r.asset.id,token:crypto.randomUUID(),expires:Date.now()+12000};return{token:this.pending.token,profileId:r.profile.id};}
   if(action==='enter_cancel'){this.pending=null;return{ok:true};}
   if(action==='enter_commit'){const p=this.pending,r=p&&S.resolve(this.lesson,p.instanceId);if(!p||p.token!==data.token||p.expires<Date.now()||!r||S.nearest(this.lesson,a)?.asset.id!==r.asset.id)throw Error('ENTRY_EXPIRED');a.spaceId=r.spaceId;a.floorId='floor-01';a.spaceEpoch++;Object.assign(a,S.spawn(r.profile));this.pending=null;}
   else if(action==='exit'||action==='space_rescue'){if(!entry||action==='exit'&&Math.hypot(a.x-entry.profile.exit.x,a.z-entry.profile.exit.z)>entry.profile.exitRadius)throw Error('EXIT_TOO_FAR');Object.assign(a,S.safeOutside(this.lesson,world,entry));a.spaceId='outdoor';a.floorId='ground';a.spaceEpoch++;}
   else if(action==='return_to_entry'){if(!entry)throw Error('NOT_INSIDE');Object.assign(a,S.spawn(entry.profile));a.spaceEpoch++;}
   else if(action==='move'){const norm=Math.max(1,Math.hypot(data.x,data.z));for(let i=0;i<4;i++){const x=a.x+data.x/norm*5.4*.025,z=a.z+data.z/norm*5.4*.025;S.moveActor(this.lesson,world,a,{x,z:a.z});S.moveActor(this.lesson,world,a,{x:a.x,z});}a.y=a.spaceId==='outdoor'?S.surfaceHeight(this.lesson,world,a):0;a.heading=Math.atan2(data.x,data.z);this.pending=null;}
   this.update();return{ok:true};
  }
  dispose(){if(this.closed)return;this.closed=true;this.controls.dispose();clearInterval(this.timer);this.clear();window.removeEventListener('keydown',this.down);window.removeEventListener('keyup',this.up);window.removeEventListener('blur',this.blur);document.removeEventListener('visibilitychange',this.blur);this.view.dispose();this.dialog.close();this.dialog.remove();if(this.editor.view)this.editor.view.suspended=false;this.editor.entryPreview=null;}
 }
 class EntryEditor{
  constructor(editor){
   this.editor=editor;editor.autoConnectBuildings=true;const root=document.createElement('section');root.className='entry-editor';
   root.innerHTML='<h3>건물 출입</h3><p class="fineprint">건물의 용도에 맞는 단층 실내를 연결합니다. 주거·상점·교육·문화·의료·교통 등 공통 실내 12종을 사용합니다.</p><label class="check"><input type="checkbox" data-entry-edit="auto" checked>새 건물 배치 시 출입 자동 연결</label><div class="row wrap"><button type="button" data-entry-edit="batch">모든 건물 출입 연결</button><button type="button" data-entry-edit="pilot">출입 체험 지도 만들기</button><label>건물<select data-entry-edit="asset" aria-label="출입을 연결할 건물"></select></label><button type="button" data-entry-edit="connect">출입 연결</button><button type="button" data-entry-edit="remove">연결 해제</button><button type="button" data-entry-edit="preview">선택 입구에서 체험</button></div><p data-entry-edit="status" class="fineprint"></p><p data-entry-edit="result" class="fineprint" role="status"></p><ul data-entry-edit="failures" class="fineprint"></ul><details><summary>입구 위치 조정</summary><p class="fineprint">건물 중심을 기준으로 한 게임 좌표입니다. 입구가 추정 위치와 다르면 좌표와 바깥 방향을 조정하세요.</p><div class="row wrap"><label>입구 X<input type="number" step="0.1" data-entry-edit="door-x"></label><label>입구 Z<input type="number" step="0.1" data-entry-edit="door-z"></label><label>입구 바깥 방향<select data-entry-edit="door-side"><option value="0,1">앞쪽 (+Z)</option><option value="0,-1">뒤쪽 (−Z)</option><option value="1,0">오른쪽 (+X)</option><option value="-1,0">왼쪽 (−X)</option></select></label><button type="button" data-entry-edit="door-apply">입구·통로 다시 연결</button></div></details><details><summary>접근 통로 좌표 조정</summary><label>한 줄에 X, Z를 입력합니다. 마지막 점은 문 앞 좌표를 유지하세요.<textarea data-entry-edit="path" rows="3" aria-label="접근 통로 좌표"></textarea></label><button type="button" data-entry-edit="apply">통로 적용</button></details>';
   this.root=root;editor.root.append(root);this.$=id=>root.querySelector('[data-entry-edit="'+id+'"]');const safe=fn=>async()=>{try{await fn();}catch(e){editor.notice(window.EduEntryMessages[e.message]||e.message,true);}};
   this.$('auto').onchange=()=>editor.autoConnectBuildings=this.$('auto').checked;
   this.$('batch').onclick=safe(()=>this.connectBatch());
   this.$('pilot').onclick=safe(()=>{editor.commit(S.pilot(L.defaultLesson(editor.lesson.subject,editor.lesson.seed),L.validate),'출입 체험 지도 3개 건물을 만들었습니다. 최근 편집 취소로 이전 지도를 복원할 수 있습니다.',{fork:true});this.refresh();});
   this.$('asset').onchange=()=>this.selection();
   this.$('connect').onclick=safe(()=>this.connectSelected());
   this.$('door-apply').onclick=safe(()=>{const [normalX,normalZ]=this.$('door-side').value.split(',').map(Number);this.connectSelected({x:Number(this.$('door-x').value),z:Number(this.$('door-z').value),normalX,normalZ});});
   this.$('remove').onclick=safe(()=>{const next=L.clone(editor.lesson);if(next.interiors)next.interiors.bindings=next.interiors.bindings.filter(b=>b.instanceId!==this.$('asset').value);editor.commit(next,'출입 연결을 해제했습니다.');});
   this.$('apply').onclick=safe(()=>{const next=L.clone(editor.lesson),binding=S.bindingList(next).find(b=>b.instanceId===this.$('asset').value);if(!binding)throw Error('INTERIOR_NOT_READY');binding.approach=this.$('path').value.trim().split(/\n+/).map(line=>{const n=line.trim().split(/[,\s]+/).map(Number);if(n.length!==2||!n.every(Number.isFinite))throw Error('INTERIOR_ACCESS_INVALID');return{x:n[0],z:n[1]};});editor.commit(next,'접근 통로를 반영했습니다.');});
   this.$('preview').onclick=safe(()=>{editor.entryPreview?.dispose();editor.entryPreview=new EntryPreview(editor,this.$('asset').value);});this.refresh();
  }
  connectSelected(entrance){const next=L.clone(this.editor.lesson),asset=next.assets.find(a=>a.id===this.$('asset').value),p=S.profileForAsset(asset?.assetId);if(!p)throw Error('INTERIOR_NOT_READY');next.interiorsVersion=1;next.interiors=S.connect(next,L.worldFor(next),asset.id,p.id,entrance);this.editor.commit(next,'출입구와 접근 통로를 연결했습니다.');this.selection();}
  async connectBatch(){
   if(this.busy)return;if(this.editor.lesson.schema!==2)throw Error('새 지형으로 복사한 뒤 출입을 연결해 주세요.');
   const original=this.editor.lesson,next=L.clone(original),world=L.worldFor(next),rows=next.assets.filter(a=>S.profileForAsset(a.assetId)),report={connected:[],existing:[],failed:[]};
   this.busy=true;this.$('batch').disabled=true;
   try{
    for(let i=0;i<rows.length;i++){
     if(this.editor.lesson!==original)throw Error('지도가 변경되어 일괄 연결을 멈췄습니다. 현재 지도에서 다시 실행해 주세요.');
     const result=S.connectAll(next,world,{instanceIds:[rows[i].id]});next.interiors=result.interiors;
     for(const key of ['connected','existing','failed'])report[key].push(...result[key]);
     this.$('result').textContent='출입 연결 중 · '+(i+1)+' / '+rows.length+'개';
     if(i%4===3)await new Promise(resolve=>requestAnimationFrame(resolve));
    }
    if(this.editor.lesson!==original)throw Error('지도가 변경되어 일괄 연결을 멈췄습니다. 현재 지도에서 다시 실행해 주세요.');
    if(report.connected.length){next.interiorsVersion=1;this.editor.commit(next,'건물 출입 '+report.connected.length+'개를 연결했습니다. 최근 편집 취소로 되돌릴 수 있습니다.',{skipAutoEntries:true});}
    this.showReport(report);
   }finally{this.busy=false;this.$('batch').disabled=!rows.length;}
  }
  showReport(report){this.$('result').textContent='새 연결 '+report.connected.length+'개 · 기존 연결 '+report.existing.length+'개 · 조정 필요 '+report.failed.length+'개';this.$('failures').replaceChildren(...report.failed.map(row=>{const li=document.createElement('li');li.textContent=row.name+' — '+(window.EduEntryMessages[row.code]||row.code);return li;}));}
  selection(){
   const asset=this.editor.lesson.assets.find(a=>a.id===this.$('asset').value),spec=asset&&window.EduAssets.get(asset.assetId),p=S.profileForAsset(spec),b=S.bindingList(this.editor.lesson).find(b=>b.instanceId===asset?.id),r=b&&S.resolve(this.editor.lesson,b.instanceId),e=spec&&S.entranceFor(spec,b?.entrance);
   this.$('path').value=b?b.approach.map(p=>p.x+', '+p.z).join('\n'):'';
   this.$('status').textContent=spec?.walkSurface?'계단을 따라 마루로 오르내릴 수 있습니다. 별도 실내 연결은 필요하지 않습니다.':p?p.name+' · '+(r?'연결됨':'출입 연결 전')+' · '+(e.source==='inferred-front'?'입구 추정 위치':e.source==='manual'?'입구 직접 지정':'등록된 입구 좌표')+(r?' · 문 앞 X '+r.outside.x+', Z '+r.outside.z:''):'배치한 건물이 없습니다.';
   this.$('door-x').value=e?.x??0;this.$('door-z').value=e?.z??0;this.$('door-side').value=e?e.normalX+','+e.normalZ:'0,1';
   this.$('preview').disabled=!r&&!spec?.walkSurface;this.$('remove').disabled=!r;this.$('connect').disabled=!p;this.$('door-apply').disabled=!p;
  }
  refresh(){const rows=this.editor.lesson.assets.filter(a=>S.profileForAsset(a.assetId)||window.EduAssets.get(a.assetId)?.walkSurface),sig=JSON.stringify([rows,S.bindingList(this.editor.lesson)]);if(sig===this.signature)return;const previous=this.$('asset').value;this.$('asset').replaceChildren(...rows.map(a=>{const o=document.createElement('option');o.value=a.id;o.textContent=window.EduAssets.get(a.assetId).name+' ('+a.x+', '+a.z+')';return o;}));if(rows.some(r=>r.id===previous))this.$('asset').value=previous;this.signature=sig;this.$('batch').disabled=this.busy||!rows.some(a=>S.profileForAsset(a.assetId));this.$('result').textContent='';this.$('failures').replaceChildren();this.selection();}
 }
 window.EduEntryEditor=EntryEditor;
})();
