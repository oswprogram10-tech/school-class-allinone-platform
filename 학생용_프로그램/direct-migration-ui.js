/* Direct transfer UI. Only snapshot/job identifiers reach this browser. */
(() => {
  const element = (tag, text, parent) => { const node=document.createElement(tag);node.textContent=text||'';if(parent)parent.append(node);return node; };
  window.ThinkGrowDirectMigration = {open(classId) {
    const dialog=element('dialog');dialog.style.cssText='width:min(850px,92vw);max-height:85vh;overflow:auto;border:0;border-radius:16px;padding:24px';
    element('h2','로컬 자료를 온라인으로 이관',dialog);
    element('p','선택한 학급 자료를 확인 후 옮깁니다. 로컬 원본은 유지하며, 학생에게 공개하기 전에 선생님이 검토합니다.',dialog);
    const notice=element('p','',dialog);notice.setAttribute('role','status');
    const body=element('section','',dialog);
    let stopped=false,snapshotId=null;
    const button=(text,parent,fn)=>{const b=element('button',text,parent);b.type='button';b.style.margin='6px';b.onclick=async()=>{b.disabled=true;try{await fn();}catch(error){notice.textContent=error.message;}finally{b.disabled=false;}};return b;};
    const close=button('닫기',dialog,()=>{stopped=true;dialog.close();dialog.remove();});
    dialog.addEventListener('cancel',()=>{stopped=true;});
    document.body.append(dialog);dialog.showModal();
    async function api(action,payload={}) {
      const response=await fetch('/api/essay/direct-migration-'+action,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify({snapshot_id:snapshotId,...payload}),cache:'no-store'});
      const result=await response.json();if(!response.ok)throw new Error(result.error||'이관 요청 실패');return result;
    }
    function check(parent,text){const label=element('label','',parent),input=document.createElement('input');input.type='checkbox';label.append(input,document.createTextNode(text));return input;}
    async function connect(result) {
      snapshotId=result.snapshot_id;body.replaceChildren();stopped=false;
      const link=element('a','온라인 로그인·연결 승인 화면 열기',body);link.href=result.approval_url;link.target='_blank';link.rel='noopener';
      element('p','확인 코드: '+result.verification_code,body);
      element('p','온라인 승인 화면에 위 코드를 입력한 뒤 이 창에서 승인을 확인해 주세요. 비밀번호를 여기 입력할 필요는 없습니다.',body);
      button('승인 확인',body,async()=>{const status=await api('poll');if(status.status==='pending'){notice.textContent='온라인 화면에서 먼저 승인해 주세요.';return;}await resume();});
    }
    function results(status){
      body.replaceChildren();element('h3','자료 복원 완료 · 교사 검토 대기',body);
      element('p','원본 상태와 답안·채점·첨부를 확인해 주세요. 공개 전까지 학생은 볼 수 없습니다. 점수·피드백과 보호자 공유는 기존 공개 절차를 따릅니다.',body);
      element('p',Object.entries(status.counts||{}).map(([kind,count])=>kind+': '+count).join(' / '),body);
      const a=element('a','온라인 결과 검토 화면 열기',body);a.href=status.review_url;a.target='_blank';a.rel='noopener';
      const remove=check(body,'원본을 유지하고 이 PC의 임시 이관본만 삭제하겠습니다.');
      button('PC 임시 이관본 삭제',body,async()=>{if(!remove.checked)throw new Error('임시본 삭제를 확인해 주세요.');const result=await api('cleanup-local',{confirmed:true});notice.textContent=result.note;});
    }
    async function process(){
      stopped=false;notice.textContent='자료를 온라인 구조로 복원하고 있습니다.';body.replaceChildren();
      button('일시 중지',body,()=>{stopped=true;notice.textContent='현재 항목 처리 후 멈춥니다. 이 창을 닫아도 다시 연결해 재개할 수 있습니다.';});
      button('이관 취소',body,async()=>{stopped=true;const state=await api('cancel');notice.textContent=state.note;});
      let status;
      while(!stopped){status=await api('step');notice.textContent=`처리 ${status.cursor||0} / ${status.total||0}`;if(['review','completed'].includes(status.status)){results(status);return;}if(status.status!=='running')break;}
      if(stopped)button('진행 상태 확인·재개',body,resume);
    }
    async function previewMapping(status){
      body.replaceChildren();const choices=await api('choices');
      const targetLabel=element('label','대상 온라인 학급 ',body),target=element('select','',targetLabel);
      let option=element('option','새 학급 생성',target);option.value='';
      for(const room of choices.classes){option=element('option',room.name,target);option.value=room.id;}
      const nameLabel=element('label','새 학급 이름 ',body),name=element('input','',nameLabel);name.value=choices.source_class_name||'이관 학급';
      const mappingBox=element('div','',body);let selectors=[];
      async function roster(){
        nameLabel.hidden=!!target.value;mappingBox.replaceChildren();selectors=[];
        const current=target.value?await api('choices',{class_id:target.value}):choices;
        for(const student of choices.source_students){
          const label=element('label',`${student.number||''} ${student.name} → `,mappingBox);label.style.display='block';
          const select=element('select','',label);let opt=element('option','연결 대상 선택',select);opt.value='';
          opt=element('option','새 학생 생성',select);opt.value='__new__';
          for(const remote of current.students){opt=element('option',`${remote.number||''} ${remote.name}${remote.name===student.name?' (이름 동일 · 본인 확인 필요)':''}`,select);opt.value=remote.id;}
          selectors.push([student.source_id,select]);
        }
      }
      target.onchange=()=>roster().catch(error=>notice.textContent=error.message);await roster();
      const confirmed=check(body,'학생 연결을 직접 확인했습니다. 이름이 같다는 이유만으로 연결하지 않았습니다.');
      button('자료 검사·미리보기',body,async()=>{
        if(!confirmed.checked||selectors.some(([,select])=>!select.value))throw new Error('모든 학생 연결을 선택하고 확인해 주세요.');
        stopped=false;
        if(status.status==='uploading'){
          let uploaded;do{uploaded=await api('upload-next');notice.textContent=uploaded.status==='uploaded'?'전송 검사 완료':`전송 중 ${uploaded.sent} / ${uploaded.total}`;}while(!stopped&&uploaded.status!=='uploaded');
          if(stopped)return;
        }
        const student_map=Object.fromEntries(selectors.map(([id,select])=>[id,select.value==='__new__'?null:select.value]));
        const preview=await api('preview',{target:target.value?{id:target.value}:{name:name.value},student_map,mapping_confirmed:true});
        body.replaceChildren();element('h3','이관 미리보기',body);
        element('p',Object.entries(preview.counts).map(([kind,count])=>kind+': '+count).join(' / '),body);
        element('p',`첨부 ${preview.attachment_bytes}바이트`,body);for(const warning of preview.warnings)element('p',warning,body);
        const final=check(body,'위 대상과 자료를 확인했고 이관을 실행합니다.');
        button('확인 후 이관 실행',body,async()=>{if(!final.checked)throw new Error('최종 확인을 선택해 주세요.');await api('confirm',{preview_hash:preview.preview_hash,confirmed:true});await process();});
      });
    }
    async function resume(){const status=await api('status');if(status.status==='running'){await process();return;}if(['review','completed'].includes(status.status)){results(status);return;}if(status.status==='cancelled'){notice.textContent='취소된 작업입니다. 생성된 초안은 선생님만 확인할 수 있습니다.';return;}await previewMapping(status);}
    const permission=check(body,'이 학급의 명부·답안·평가·첨부를 선택한 온라인 계정으로 전송하겠습니다.');
    button('새 이관 시작',body,async()=>{if(!permission.checked)throw new Error('자료 전송 안내를 확인해 주세요.');await connect(await api('start',{class_id:classId,confirmed:true}));});
    api('list').then(result=>{for(const item of result.snapshots)button('이전 작업 재연결: '+item.class_name,body,async()=>{snapshotId=item.snapshot_id;await connect(await api('connect'));});}).catch(error=>notice.textContent=error.message);
  }};
})();
