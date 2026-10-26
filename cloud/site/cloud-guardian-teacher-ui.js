'use strict';
(() => {
  if (typeof teacherNavGroups !== 'function' || typeof openUtilityPanel !== 'function') return;

  const style = document.createElement('style');
  style.textContent = `
    .guardian-share-page{display:grid;gap:18px}.guardian-share-card{padding:20px;border:1px solid #dfe7ec;border-radius:14px;background:#fff}
    .guardian-share-card h2,.guardian-share-card h3{margin:0 0 8px}.guardian-share-help{color:#687985;line-height:1.65;font-size:13px}
    .guardian-share-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.guardian-share-page label{display:grid;gap:6px;font-size:13px;font-weight:650;color:#455762}
    .guardian-share-page input,.guardian-share-page select,.guardian-share-page textarea{width:100%;min-height:40px;border:1px solid #d7e0e6;border-radius:8px;padding:9px 11px;font:inherit;background:#fff;color:#243440}
    .guardian-share-page textarea{min-height:110px;resize:vertical;line-height:1.6}.guardian-share-row{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
    .guardian-share-link{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:12px;align-items:center;padding:13px 0;border-top:1px solid #edf1f3}
    .guardian-share-link p{margin:3px 0;color:#71808a;font-size:12px}.guardian-share-records{display:grid;gap:8px;margin:12px 0}.guardian-share-record{display:grid!important;grid-template-columns:20px 1fr;align-items:start;gap:8px!important;padding:10px;border-radius:9px;background:#f5f8f9;font-weight:400!important;line-height:1.55}
    .guardian-share-record input{width:16px;min-height:16px;margin-top:3px}.guardian-share-record small{display:block;color:#71808a;font-weight:400}.guardian-share-empty{padding:12px;border-radius:9px;background:#f4f7f8;color:#78868e;font-size:13px}
    @media(max-width:640px){.guardian-share-grid{grid-template-columns:1fr}.guardian-share-card{padding:16px}.guardian-share-link{grid-template-columns:1fr}}
  `;
  document.head.append(style);

  const baseNav = teacherNavGroups;
  teacherNavGroups = function guardianTeacherNavGroups() {
    const groups = baseNav();
    const settings = groups.find(group => group.id === 'settings');
    if (settings && !settings.items.some(item => item.utility === 'guardian-sharing')) {
      settings.items.push({utility:'guardian-sharing', label:'보호자 연결·주간 공유',
        description:'보호자 계정 승인과 선택 기록 공유'});
    }
    return groups;
  };

  const baseOpenPanel = openUtilityPanel;
  openUtilityPanel = async function openGuardianUtilityPanel(kind, group, label) {
    if (kind !== 'guardian-sharing') return baseOpenPanel(kind, group, label);
    try {
      await beforeNavigate();
      beforeNavigate = async()=>{};
      cleanup(); cleanup=()=>{};
    } catch (error) { showError(error); return; }
    setNavContext('학급·설정','보호자 연결·주간 공유');
    const root = $('workspace');
    if (!root) return;
    root.replaceChildren();
    const context = el('div', null, {className:'page-context'});
    context.append(el('span','학급·설정'),el('span','/',{className:'context-separator'}),el('strong','보호자 연결·주간 공유'));
    const content = el('div', null, {className:'utility-view guardian-share-page'});
    add(root, context, content);
    await renderGuardianSharing(content);
    renderPrimaryNav();
  };

  function g(tag, text, props={}) { return el(tag,text,props); }
  function gCard(parent,title,description) {
    const section=g('section',null,{className:'guardian-share-card'});
    section.append(g('h2',title));
    if(description) section.append(g('p',description,{className:'guardian-share-help'}));
    parent.append(section); return section;
  }
  function gSelect(parent,label,rows,selected,labelOf) {
    const wrapper=g('label',label), select=g('select');
    option(select,'','선택해 주세요');
    rows.forEach(row=>option(select,row.id,labelOf(row)));
    select.value=rows.some(row=>row.id===selected)?selected:'';
    wrapper.append(select); parent.append(wrapper); return select;
  }
  function gButton(label,action,secondary=false) { return button(label,action,secondary); }
  function gDate(daysAgo=0) {
    const date=new Date(); date.setHours(0,0,0,0); date.setDate(date.getDate()-daysAgo);
    const pad=value=>String(value).padStart(2,'0');
    return date.getFullYear()+'-'+pad(date.getMonth()+1)+'-'+pad(date.getDate());
  }

  async function renderGuardianSharing(root) {
    root.replaceChildren();
    gCard(root,'보호자 연결과 주간 공유',
      '보호자는 별도 이메일 계정을 만들고 이메일 인증을 완료합니다. 교사는 학교에서 사용하던 연락 경로로 관계를 확인한 뒤 자녀 연결을 승인하세요. 성적, 점수, 교사 피드백은 자동 공개하지 않습니다.');
    const activeClasses=Array.isArray(classes)?classes.filter(item=>item.active!==false):[];
    if(!activeClasses.length){gCard(root,'학급이 없습니다','먼저 학급과 학생을 등록해 주세요.');return;}
    const selectorCard=gCard(root,'학급 선택');
    const classSelect=gSelect(selectorCard,'학급',activeClasses,classId,row=>row.name||'학급');
    classSelect.addEventListener('change',async()=>{classId=classSelect.value;try{await renderGuardianSharing(root);}catch(error){showError(error);}});
    if(!classId){gCard(root,'학급을 선택해 주세요','보호자 초대와 공유 자료는 학급별로 관리됩니다.');return;}

    const [students,links,reports]=await Promise.all([
      api('students?class_id='+encodeURIComponent(classId)),
      api('guardian/links?class_id='+encodeURIComponent(classId)),
      api('guardian/reports?class_id='+encodeURIComponent(classId))
    ]);

    const inviteCard=gCard(root,'보호자 초대 만들기','초대 코드는 입력한 이메일에만 연결되고 7일 뒤 만료됩니다. 교사는 코드를 보호자에게 안전한 기존 학교 연락 경로로 전달해야 합니다.');
    const inviteGrid=g('div',null,{className:'guardian-share-grid'});
    const studentSelect=gSelect(inviteGrid,'학생',students,'',row=>(row.number?row.number+'번 · ':'')+row.name);
    const emailLabel=g('label','보호자 이메일');
    const emailInput=g('input',null,{type:'email',autocomplete:'off',required:true,maxLength:254});
    emailLabel.append(emailInput); inviteGrid.append(emailLabel); inviteCard.append(inviteGrid);
    inviteCard.append(g('p','초대를 보내기 전에 학교에서 확인된 보호자 연락처인지 확인해 주세요. 이메일 인증은 주소 소유 확인이며, 보호자 관계 확인을 대신하지 않습니다.',{className:'guardian-share-help'}));
    inviteCard.append(gButton('7일 초대 코드 만들기',async()=>{
      if(!studentSelect.value||!emailInput.value.trim()){throw new Error('학생과 보호자 이메일을 입력해 주세요.');}
      const result=await api('guardian/invite',{class_id:classId,student_id:studentSelect.value,email:emailInput.value.trim()});
      credentialModal('보호자 초대 코드',
        '보호자: '+result.guardian_email+'\n자녀: '+result.student_name+'\n만료: '+new Date(result.expires_at).toLocaleString('ko-KR')+'\n\n초대 코드\n'+result.invite_code+'\n\n보호자에게 안전한 학교 연락 경로로 전달해 주세요. 이 코드는 다시 조회할 수 없습니다.');
      emailInput.value='';
      await renderGuardianSharing(root);
    }));

    const linksCard=gCard(root,'보호자 연결 요청','이메일 인증을 마친 보호자가 가입을 요청하면 여기에서 승인·거절하거나 나중에 연결을 해제할 수 있습니다.');
    if(!links.length) linksCard.append(g('p','아직 보호자 연결 요청이 없습니다.',{className:'guardian-share-empty'}));
    for(const item of links){
      const row=g('div',null,{className:'guardian-share-link'}), details=g('div');
      details.append(g('strong',(item.student_name||'학생')+' · '+(item.guardian_name||'보호자')),
        g('p',(item.guardian_email||'')+' · '+({pending:'승인 대기',active:'승인됨',rejected:'거절됨',revoked:'연결 해제'}[item.status]||item.status)));
      const actions=g('div',null,{className:'guardian-share-row'});
      if(item.status==='pending'){
        if(!item.email_verified)details.lastChild.textContent+=' · 이메일 인증 필요';
        const approve=gButton('승인',async()=>{
          if(!confirm('학교에서 확인한 보호자 연락 경로로 이 관계를 확인했나요? 이메일 인증만으로는 보호자 관계가 확인되지 않습니다. 확인한 경우에만 승인해 주세요.'))return;
          await api('guardian/link-decision',{link_id:item.id,action:'approve',relationship_verified:true});
          notice('보호자 연결을 승인했습니다.');await renderGuardianSharing(root);
        },true);
        approve.disabled=!item.email_verified;
        actions.append(approve,gButton('거절',async()=>{await api('guardian/link-decision',{link_id:item.id,action:'reject'});await renderGuardianSharing(root);},true));
      } else if(item.status==='active') {
        actions.append(gButton('연결 해제',async()=>{if(!confirm('이 보호자의 자녀 기록 접근을 해제할까요?'))return;await api('guardian/link-decision',{link_id:item.id,action:'revoke'});await renderGuardianSharing(root);},true));
      }
      row.append(details,actions); linksCard.append(row);
    }

    const shareCard=gCard(root,'주간 요약 공유','학생의 답안이나 공개 관찰 기록은 교사가 직접 선택한 경우에만 공유됩니다. 점수·수준·채점 의견은 보호자 화면에 포함되지 않습니다.');
    const activeLinks=links.filter(link=>link.status==='active');
    const recipients=activeLinks.map(link=>({id:link.id,student_id:link.student_id,
      label:(link.student_name||'학생')+' · '+(link.guardian_name||'보호자')+' ('+(link.guardian_email||'')+')'}));
    if(!recipients.length){shareCard.append(g('p','연결 승인된 보호자가 있어야 주간 요약을 공유할 수 있습니다.',{className:'guardian-share-empty'}));}
    else {
      const recipientSelect=gSelect(shareCard,'공유 대상 보호자',recipients,'',row=>row.label);
      const dates=g('div',null,{className:'guardian-share-grid'});
      const startLabel=g('label','요약 시작일'), startInput=g('input',null,{type:'date',value:gDate(6)});
      const endLabel=g('label','요약 종료일'), endInput=g('input',null,{type:'date',value:gDate(0)});
      startLabel.append(startInput);endLabel.append(endInput);dates.append(startLabel,endLabel);shareCard.append(dates);
      const summaryLabel=g('label','교사가 작성하는 주간 요약'), summary=g('textarea',null,{maxLength:1000,placeholder:'이번 주에 함께한 활동과 앞으로 이어갈 배움을 적어 주세요.'});
      summaryLabel.append(summary);shareCard.append(summaryLabel);
      const recordsTitle=g('h3','함께 공유할 학습 기록');shareCard.append(recordsTitle);
      const records=g('div',null,{className:'guardian-share-records'});shareCard.append(records);
      const loadSelectedRecords=async()=>{
        records.replaceChildren();
        const recipient=recipients.find(row=>row.id===recipientSelect.value);
        if(!recipient){records.append(g('p','먼저 보호자를 선택해 주세요.',{className:'guardian-share-empty'}));return;}
        const portfolio=await api('guardian/portfolio',{class_id:classId,student_id:recipient.student_id});
        const choices=[];
        for(const item of portfolio.version_trajectories||[]){
          choices.push({id:'work:'+item.item_id,title:item.assignment_title||'학습 기록',
            detail:[item.subject,item.excerpt].filter(Boolean).join(' · ')});
        }
        for(const item of portfolio.public_observations||[]){
          choices.push({id:'observation:'+item.observation_id,title:'교사가 기록한 관찰',detail:item.content||''});
        }
        if(!choices.length){records.append(g('p','선택할 수 있는 학습 기록이 없습니다. 요약만 작성해 공유할 수 있습니다.',{className:'guardian-share-empty'}));return;}
        for(const choice of choices.slice(0,100)){
          const label=g('label',null,{className:'guardian-share-record'});
          label.append(g('input',null,{type:'checkbox',value:choice.id}),g('span',choice.title));
          label.lastChild.append(g('small',(choice.detail||'').slice(0,150)));
          records.append(label);
        }
      };
      recipientSelect.addEventListener('change',()=>{loadSelectedRecords().catch(showError);});
      loadSelectedRecords().catch(showError);
      shareCard.append(gButton('확인 후 주간 요약 공유',async()=>{
        const recipient=recipients.find(row=>row.id===recipientSelect.value);
        if(!recipient)throw new Error('공유 대상 보호자를 선택해 주세요.');
        if(!startInput.value||!endInput.value||!summary.value.trim())throw new Error('기간과 주간 요약을 입력해 주세요.');
        const recordIds=Array.from(records.querySelectorAll('input[type="checkbox"]:checked')).map(input=>input.value);
        if(!confirm('선택한 주간 요약과 '+recordIds.length+'개 학습 기록을 '+recipient.label+'에게 읽기 전용으로 공유할까요?\n\n성적과 채점 의견은 공유하지 않습니다.'))return;
        await api('guardian/report',{class_id:classId,student_id:recipient.student_id,guardian_link_id:recipient.id,
          week_start:startInput.value,week_end:endInput.value,summary:summary.value.trim(),record_ids:recordIds,confirmed:true});
        notice('보호자에게 주간 요약을 공유했습니다.');await renderGuardianSharing(root);
      }));
    }

    const reportsCard=gCard(root,'현재 공유 중인 요약');
    if(!reports.length)reportsCard.append(g('p','공유 중인 주간 요약이 없습니다.',{className:'guardian-share-empty'}));
    for(const report of reports){
      const row=g('div',null,{className:'guardian-share-link'}), details=g('div');
      details.append(g('strong',(report.student_name||'학생')+' · '+(report.guardian_name||'보호자')),
        g('p',report.week_start+' ~ '+report.week_end+' · '+report.guardian_email),g('p',report.summary||''));
      row.append(details,gButton('공유 취소',async()=>{if(!confirm('이 주간 요약을 보호자 화면에서 숨길까요?'))return;await api('guardian/report-revoke',{report_id:report.id});await renderGuardianSharing(root);},true));
      reportsCard.append(row);
    }
  }
})();
