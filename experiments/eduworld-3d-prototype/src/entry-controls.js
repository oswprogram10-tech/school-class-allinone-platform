(() => {
 'use strict';const S=window.EduSpaces;
 const explain={ENTRANCE_TOO_FAR:'문 앞의 접근 통로에서 다시 시도해 주세요.',INTERIOR_NOT_READY:'이 건물의 실내를 아직 준비하고 있어요.',SPACE_STALE:'위치가 바뀌었습니다. 현재 위치에서 다시 시도해 주세요.',ENTRY_EXPIRED:'진입 준비 시간이 지났습니다. 다시 시도해 주세요.',EXIT_TOO_FAR:'출구 가까이에서 나가기를 눌러 주세요.',CLASS_FROZEN:'선생님이 잠시 멈췄어요.',INTERIOR_ACCESS_BLOCKED:'길에서 문까지 안전한 통로를 찾지 못했습니다. 건물 위치나 회전을 조정해 주세요.',INTERIOR_ENTRANCE_INVALID:'입구 좌표가 건물 범위를 벗어났습니다. 건물 중심을 기준으로 좌표와 방향을 확인해 주세요.',INTERIORS_INVALID:'이 지도에 저장할 출입 연결 수와 형식을 확인해 주세요.',INTERIOR_ASSET_MISMATCH:'이 건물에 맞는 체험 실내가 없습니다.'};
 class EntryControls{
  constructor(root,{getState,getView,send,refresh=async()=>{},onTransition=()=>{},onError=()=>{}}){
   this.root=root;this.getState=getState;this.getView=getView;this.send=send;this.refresh=refresh;this.onTransition=onTransition;this.onError=onError;this.busy=false;this.closed=false;
   root.classList.add('entry-controls');root.innerHTML='<span data-entry="location" role="status" aria-live="polite"></span><button type="button" data-entry="action" hidden>들어가기</button><button type="button" data-entry="return" hidden>입구로 돌아가기</button><button type="button" data-entry="cancel" hidden>진입 취소</button><button type="button" data-entry="rescue" hidden>밖으로 복귀</button><label data-entry="observe-label" hidden>관찰 공간<select data-entry="observe" aria-label="관찰할 건물"></select></label><span data-entry="hint" class="fineprint" role="status"></span>';
   this.$=name=>root.querySelector('[data-entry="'+name+'"]');
   this.$('action').addEventListener('click',()=>this.activate());
   this.$('return').addEventListener('click',()=>this.command('return_to_entry'));
   this.$('rescue').addEventListener('click',()=>this.command('space_rescue'));
   this.$('cancel').addEventListener('click',()=>{this.cancelled=true;this.rejectLoad?.(Error('ENTRY_CANCELLED'));this.$('hint').textContent='진입을 취소하고 있어요.';});
   this.$('observe').addEventListener('change',()=>{const view=getView();if(view){view.observedSpace=this.$('observe').value;view.update(getState());}this.update();});
   this.key=event=>{if(event.code==='KeyE'&&!event.repeat&&!root.hidden&&!event.target?.closest?.('input,textarea,select,button,a,[contenteditable="true"]')){event.preventDefault();this.activate();}};
   window.addEventListener('keydown',this.key);this.update();
  }
  actor(){const state=this.getState();return state?.run?.players?.find(p=>p.id===state.actor.id);}
  async command(action){if(this.busy||this.closed)return;this.busy=true;this.onTransition();try{const a=this.actor();await this.send(action,{spaceEpoch:a?.spaceEpoch||0});await this.refresh();}catch(e){this.error(e);}finally{this.busy=false;this.update();this.onTransition();}}
  error(e){if(e.message==='ENTRY_CANCELLED')return;this.$('hint').textContent=explain[e.code||e.message]||e.message;this.onError(explain[e.code||e.message]||e.message);}
  async activate(){
   const state=this.getState(),a=this.actor();if(this.busy||this.closed||state?.run?.mode!=='explore'||state.actor.role!=='student'||!a||state.run.frozen||state.run.status!=='running'||state.run.process)return;
   if((a.spaceId||'outdoor')!=='outdoor'){const r=S.bySpace(state.run.lesson,a.spaceId);if(r&&Math.hypot(a.x-r.profile.exit.x,a.z-r.profile.exit.z)<=r.profile.exitRadius)await this.command('exit');return;}
   const entry=S.nearest(state.run.lesson,a);if(!entry)return;
   this.busy=true;this.cancelled=false;this.onTransition();this.$('hint').textContent='실내를 준비하고 있어요.';this.update();
   let token=null,timer;
   const epoch=a.spaceEpoch||0,runId=state.run.id;
   try{
    const result=await this.send('enter_prepare',{instanceId:entry.asset.id,spaceEpoch:epoch});token=result.token;
    if(this.cancelled)throw Error('ENTRY_CANCELLED');
    const cancelled=new Promise((_,reject)=>{this.rejectLoad=reject;});
    const timeout=new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error('실내 불러오기가 늦어지고 있어요. 다시 시도해 주세요.')),10000);});
    await Promise.race([this.getView().prepareInterior(result.profileId),cancelled,timeout]);
    const current=this.getState();if(this.cancelled||this.closed||current.run?.id!==runId||current.run.frozen||current.run.status!=='running'||(this.actor()?.spaceEpoch||0)!==epoch)throw Error('ENTRY_CANCELLED');
    await this.send('enter_commit',{token,spaceEpoch:epoch});token=null;await this.refresh();this.$('hint').textContent='출구 가까이에서 나가기를 누르면 밖으로 돌아갑니다.';
   }catch(e){this.error(e);if(token){try{await this.send('enter_cancel',{token,spaceEpoch:epoch});}catch{}}}
   finally{clearTimeout(timer);this.rejectLoad=null;this.busy=false;this.onTransition();if(!this.closed)this.update();}
  }
  update(){
   const state=this.getState(),run=state?.run;this.root.hidden=!run||run.mode!=='explore';if(this.root.hidden)return;
   const teacher=state.actor.role==='teacher',a=this.actor(),inside=a&&(a.spaceId||'outdoor')!=='outdoor';
   if(this.busy&&(run.frozen||run.status!=='running')){this.cancelled=true;this.rejectLoad?.(Error('ENTRY_CANCELLED'));}
   this.$('observe-label').hidden=!teacher;
   if(teacher){const options=[{id:'outdoor',name:'마을 밖'},...S.bindingList(run.lesson).map(b=>S.resolve(run.lesson,b.instanceId)).filter(Boolean).map(r=>({id:r.spaceId,name:r.spec.name}))],signature=JSON.stringify(options);
    if(this.options!==signature){const value=this.$('observe').value;this.$('observe').replaceChildren(...options.map(o=>{const item=document.createElement('option');item.value=o.id;item.textContent=o.name;return item;}));if(options.some(o=>o.id===value))this.$('observe').value=value;this.options=signature;}
    this.$('location').textContent='교사 관찰';this.$('action').hidden=true;this.$('return').hidden=true;return;
   }
   this.$('location').textContent=a?.locationName||(inside?'건물 안 · 1층':'마을 밖');
   const entry=inside?S.bySpace(run.lesson,a.spaceId):S.nearest(run.lesson,a||{}),exitReady=inside&&entry&&Math.hypot(a.x-entry.profile.exit.x,a.z-entry.profile.exit.z)<=entry.profile.exitRadius;
   this.$('action').hidden=!entry||inside&&!exitReady;this.$('action').textContent=inside?'나가기 · E':'들어가기 · E';
   this.$('action').disabled=this.busy||run.frozen||run.status!=='running'||Boolean(run.process);
   this.$('return').hidden=!inside;this.$('return').disabled=this.busy||run.frozen||run.status!=='running';
   this.$('cancel').hidden=!this.busy||inside;
   this.$('rescue').hidden=!(inside&&entry&&this.getView()?.interiorError(entry.profile.id));
   this.$('rescue').disabled=run.frozen||run.status!=='running';
  }
  dispose(){this.closed=true;this.cancelled=true;this.rejectLoad?.(Error('ENTRY_CANCELLED'));window.removeEventListener('keydown',this.key);}
 }
 window.EduEntryControls=EntryControls;
 window.EduEntryMessages=explain;
})();
