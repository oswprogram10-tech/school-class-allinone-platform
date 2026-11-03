(() => {
  const params=new URLSearchParams(location.search),pair=params.get('pair_id'),job=params.get('job_id');
  const root=document.getElementById('content'),notice=document.getElementById('notice');
  const el=(tag,text,parent=root)=>{const node=document.createElement(tag);node.textContent=text||'';parent.append(node);return node;};
  const api=async(action,payload)=>{const response=await fetch('/api/migration/v3/'+action,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload),cache:'no-store'});const result=await response.json();if(!response.ok)throw new Error(result.error||'요청 실패');return result;};
  const button=(label,fn)=>{const b=el('button',label);b.type='button';b.className='primary-button';b.onclick=async()=>{b.disabled=true;try{await fn();}catch(error){notice.textContent=error.message;}finally{b.disabled=false;}};return b;};
  if(pair){
    el('p','본인이 교사 PC에서 시작한 요청만 승인해 주세요. 교사 로그인이 필요하면 위 링크에서 로그인한 후 이 화면으로 돌아오세요.');
    const label=el('label','로컬 앱에 표시된 8자리 확인 코드 '),code=el('input','',label);code.maxLength=8;code.autocomplete='off';
    const approveButton=button('이 PC의 이관 연결 승인',async()=>{await api('approve',{pair_id:pair,verification_code:code.value.trim().toUpperCase(),confirmed:true});notice.textContent='승인했습니다. 로컬 앱으로 돌아가 승인 확인을 눌러 주세요.';root.replaceChildren();});
    approveButton.disabled=true;
    fetch('/api/essay/session',{credentials:'same-origin',cache:'no-store'}).then(async response=>{const account=await response.json();if(!response.ok||account.role!=='teacher')throw new Error('위 링크에서 교사 로그인 후 이 화면을 새로고침해 주세요.');notice.textContent=`현재 온라인 계정: ${account.name||'교사'} (${account.login||''})`;approveButton.disabled=false;}).catch(error=>notice.textContent=error.message);
  }else if(job){
    async function load(after){
      const status=await api('status',{job_id:job,after_assignment:after});root.replaceChildren();
      el('p',`작업 상태: ${status.status==='review'?'교사 검토 대기':status.status==='completed'?'검토 완료':status.status}`);
      el('p','과거 답안은 읽기 전용입니다. 점수·피드백 공개와 보호자 공유는 기존 교사 화면에서 별도로 진행합니다.');
      const selected=[];
      for(const assignment of status.assignments||[]){
        const label=el('label'),checkbox=el('input','',label);checkbox.type='checkbox';label.append(document.createTextNode(assignment.title));label.style.display='block';selected.push([assignment.id,checkbox]);
        const show=el('button','답안·채점 내용 확인');show.type='button';
        const details=el('div');show.onclick=async()=>{try{const response=await fetch('/api/essay/submissions?assignment_id='+encodeURIComponent(assignment.id),{credentials:'same-origin',cache:'no-store'});const data=await response.json();if(!response.ok)throw new Error(data.error);details.replaceChildren();for(const student of data.students||[]){el('h3',student.name,details);el('p',student.version?.body||'작성 기록 없음',details);el('p',`점수: ${student.grade?.total_score??'미평가'} / ${student.grade?.feedback||''}`,details);}}catch(error){notice.textContent=error.message;}};
      }
      button('선택한 기록의 학생 열람 허용',async()=>{const ids=selected.filter(([,box])=>box.checked).map(([id])=>id);if(!ids.length)throw new Error('검토한 과제를 선택해 주세요.');await api('review',{job_id:job,assignment_ids:ids,confirmed:true});notice.textContent='선택한 과거 기록을 학생이 읽을 수 있습니다. 점수·피드백 공개와 보호자 공유는 별도로 확인해 주세요.';});
      button('전송 임시자료 정리',async()=>{let result;do{result=await api('cleanup',{job_id:job,confirmed:true});notice.textContent=result.note+(result.remaining?' 정리 중…':' 정리 완료');}while(result.remaining);});
      if(status.next_cursor)button('다음 50개',()=>load(status.next_cursor));
      if(after)button('처음으로',()=>load());
    }
    button('이관 결과 불러오기',()=>load());
  }else{notice.textContent='로컬 앱의 온라인 이관에서 이 화면을 열어 주세요.';}
})();
