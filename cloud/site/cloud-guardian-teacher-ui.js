'use strict';
(() => {
  if (typeof teacherNavGroups !== 'function' || typeof openUtilityPanel !== 'function') return;

  const style = document.createElement('style');
  style.textContent = `
    .guardian-share-page{display:grid;gap:18px}.guardian-share-card{padding:20px}
    .guardian-share-card h2,.guardian-share-card h3{margin:0 0 8px}.guardian-share-help{color:var(--muted);line-height:1.65;font-size:13px}
    .guardian-share-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.guardian-share-page label{display:grid;gap:6px;font-size:13px;font-weight:650;color:var(--ink)}
    .guardian-share-page input,.guardian-share-page select,.guardian-share-page textarea{width:100%;min-height:40px;border:1px solid var(--line);border-radius:8px;padding:9px 11px;font:inherit;background:var(--surface);color:var(--ink)}
    .guardian-share-page textarea{min-height:110px;resize:vertical;line-height:1.6}.guardian-share-row{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
    .guardian-share-link{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:12px;align-items:center;padding:13px 0;border-top:1px solid var(--line)}
    .guardian-share-link p{margin:3px 0;color:var(--muted);font-size:12px}.guardian-share-records{display:grid;gap:8px;margin:12px 0}.guardian-share-record{display:grid!important;grid-template-columns:20px 1fr;align-items:start;gap:8px!important;padding:10px;border-radius:9px;background:var(--surface-muted);font-weight:400!important;line-height:1.55}
    .guardian-share-record input{width:16px;min-height:16px;margin-top:3px}.guardian-share-record small{display:block;color:var(--muted);font-weight:400}.guardian-share-empty{padding:12px;border-radius:9px;background:var(--surface-muted);color:var(--muted);font-size:13px}
    .guardian-share-thread{display:grid;gap:10px;max-height:420px;overflow:auto;padding:12px;border:1px solid var(--line);border-radius:10px;background:var(--surface-muted)}
    .guardian-share-message{display:grid;gap:4px;padding:10px 12px;border-radius:9px;background:var(--surface);border:1px solid var(--line)}
    .guardian-share-message-body{margin:0;white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.65}.guardian-share-translation{padding:8px 10px;border-radius:8px;background:var(--surface-muted);border-left:3px solid var(--line)}
    .guardian-share-translation p{margin:3px 0 0;white-space:pre-wrap}.guardian-share-compose{margin-top:12px}.guardian-share-tools{display:flex;align-items:end;gap:14px;flex-wrap:wrap;margin-top:12px;padding:12px;border-radius:9px;background:var(--surface-muted)}
    .guardian-share-tools label{min-width:170px}.guardian-share-check{display:flex!important;grid-template-columns:none!important;align-items:flex-start;gap:8px!important;font-weight:400!important;line-height:1.55;color:var(--muted)!important;min-height:0!important}
    .guardian-share-check input{width:16px!important;min-height:16px!important;margin-top:2px}.guardian-share-draft{display:grid;gap:8px;margin-top:12px;padding:12px;border:1px solid var(--line);border-radius:9px;background:var(--surface-muted)}
    .guardian-share-warning{padding:9px 11px;border-radius:8px;background:#fff8e8;border:1px solid #f0dfb5;color:#6d5a2f;font-size:13px;line-height:1.6;margin:0}
    .guardian-share-preview-text{margin:0;padding:10px;border:1px solid var(--line);border-radius:8px;background:var(--surface);white-space:pre-wrap;overflow-wrap:anywhere;font:inherit;font-size:13px;line-height:1.6}
    .guardian-share-draft-meta{margin:0;color:var(--muted);font-size:12px;line-height:1.6}
    .guardian-share-draft h3{margin:0}.guardian-share-notice{display:grid;gap:8px;margin-top:12px;padding:14px;border:1px solid var(--line);border-radius:10px;background:var(--surface-muted)}
    .guardian-share-notice h3{margin:0}.guardian-share-reply{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap;padding:7px 0;border-top:1px solid var(--line);font-size:13px}.guardian-share-reply span{color:var(--muted)}.guardian-share-reply p{margin:0;flex-basis:100%;color:var(--muted);font-size:12px}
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
    setNavContext(group, label);
    const root = $('workspace');
    if (!root) return;
    root.replaceChildren();
    const context = el('div', null, {className:'page-context'});
    context.append(el('span',navContext.group),el('span','/',{className:'context-separator'}),el('strong',navContext.label));
    const content = el('div', null, {className:'utility-view guardian-share-page'});
    add(root, context, content);
    await renderGuardianSharing(content);
    renderPrimaryNav();
  };

  function g(tag, text, props={}) { return el(tag,text,props); }
  function gCard(parent,title,description) {
    const section=g('section',null,{className:'card guardian-share-card'});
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
          if(!await appConfirm('학교에서 확인한 보호자 연락 경로로 이 관계를 확인했나요? 이메일 인증만으로는 보호자 관계가 확인되지 않습니다. 확인한 경우에만 승인해 주세요.',{okLabel:'승인하기'}))return;
          await api('guardian/link-decision',{link_id:item.id,action:'approve',relationship_verified:true});
          notice('보호자 연결을 승인했습니다.');await renderGuardianSharing(root);
        },true);
        approve.disabled=!item.email_verified;
        actions.append(approve,gButton('거절',async()=>{await api('guardian/link-decision',{link_id:item.id,action:'reject'});await renderGuardianSharing(root);},true));
      } else if(item.status==='active') {
        actions.append(gButton('연결 해제',async()=>{if(!await appConfirm('이 보호자의 자녀 기록 접근을 해제할까요?',{okLabel:'해제하기',danger:true}))return;await api('guardian/link-decision',{link_id:item.id,action:'revoke'});await renderGuardianSharing(root);},true));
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
        if(!await appConfirm('선택한 주간 요약과 '+recordIds.length+'개 학습 기록을 '+recipient.label+'에게 읽기 전용으로 공유할까요?\n\n성적과 채점 의견은 공유하지 않습니다.',{okLabel:'공유하기'}))return;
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
      row.append(details,gButton('공유 취소',async()=>{if(!await appConfirm('이 주간 요약을 보호자 화면에서 숨길까요?',{okLabel:'숨기기',danger:true}))return;await api('guardian/report-revoke',{report_id:report.id});await renderGuardianSharing(root);},true));
      reportsCard.append(row);
    }

    const approvedLinks=links.filter(link=>link.status==='active');
    renderGuardianMessages(root,approvedLinks);
    renderGuardianNotices(root,approvedLinks,classId);
  }

  function renderGuardianMessages(root,links) {
    const card=gCard(root,'보호자 메시지','승인된 보호자 연결과만 1:1 텍스트 메시지를 주고받습니다. 첨부 파일, 문자·메일·푸시 알림은 제공하지 않습니다. 연결이 해제되면 대화는 즉시 보이지 않습니다.');
    if(!links.length){card.append(g('p','승인된 보호자 연결이 있어야 메시지를 주고받을 수 있습니다.',{className:'guardian-share-empty'}));return;}
    const recipients=links.map(link=>({id:link.id,label:(link.student_name||'학생')+' · '+(link.guardian_name||'보호자')}));
    const linkSelect=gSelect(card,'대화 상대',recipients,links[0].id,row=>row.label);
    const thread=g('div',null,{className:'guardian-share-thread'});card.append(thread);
    const composer=g('div',null,{className:'guardian-share-compose'});
    const bodyLabel=g('label','메시지');const body=g('textarea',null,{maxLength:2000,placeholder:'보호자에게 전달할 내용을 2000자 이내로 적어 주세요.'});
    bodyLabel.append(body);composer.append(bodyLabel);card.append(composer);
    const sendRow=g('div',null,{className:'guardian-share-row'});card.append(sendRow);

    const t=languages();
    let composeDraft=null;
    const composeBox=g('div',null,{className:'guardian-share-draft'});composeBox.hidden=true;card.append(composeBox);
    const sendButton=gButton('메시지 보내기',async()=>{
      if(!linkSelect.value)throw new Error('대화 상대를 선택해 주세요.');
      if(!body.value.trim())throw new Error('보낼 메시지를 입력해 주세요.');
      const payload={link_id:linkSelect.value,body:body.value.trim()};
      const attached=Boolean(composeDraft);
      if(composeDraft)payload.translation={draft_id:composeDraft.draft_id,text:composeDraft.text};
      await api('guardian/message-send',payload);
      body.value='';composeDraft=null;composeBox.replaceChildren();composeBox.hidden=true;
      notice(attached?'메시지와 번역을 보냈습니다.':'메시지를 보냈습니다.');await loadThread();
    });
    sendRow.append(sendButton);

    const tools=g('div',null,{className:'guardian-share-tools'});
    const langLabel=g('label','번역 언어');const lang=g('select');
    Object.entries(t).forEach(([value,label])=>option(lang,value,label));
    langLabel.append(lang);tools.append(langLabel);
    tools.append(g('p','번역은 교사가 외부로 보낼 내용을 확인·수정하고 동의한 경우에만 AI 제공자에게 전송됩니다. 원문은 그대로 보존되며 자동으로 발송되지 않습니다.',{className:'guardian-share-help'}));
    const composeTranslate=gButton('작성 중인 메시지 번역 초안',()=>{
      if(!linkSelect.value)throw new Error('대화 상대를 선택해 주세요.');
      if(!body.value.trim())throw new Error('번역할 메시지를 먼저 입력해 주세요.');
      openTranslationFlow(composeBox,{
        linkId:linkSelect.value,messageId:null,original:body.value.trim(),targetLanguage:lang.value,
        confirmHint:'메시지를 보내기 전에 원문과 번역 초안을 직접 확인·수정한 뒤 전송 버튼을 눌러 주세요.',
        onDraft:draft=>{composeDraft=draft;showComposeDraft(draft);}
      }).catch(showError);
    },true);
    tools.append(composeTranslate);card.append(tools);
    body.addEventListener('input',()=>{
      if(!composeDraft)return;
      composeDraft=null;composeBox.replaceChildren();composeBox.hidden=true;
      notice('원문이 바뀌어 번역 초안을 다시 확인해야 합니다.');
    });

    function showComposeDraft(draft) {
      composeBox.hidden=false;composeBox.replaceChildren();
      composeBox.append(g('h3','번역 초안 · '+(t[draft.target_language]||draft.target_language)),
        g('p',draft.notice||'원문과 번역은 별도로 보관됩니다.',{className:'guardian-share-draft-meta'}),
        g('p','원문: '+body.value.trim(),{className:'guardian-share-message-body'}));
      const label=g('label','번역문 수정 (보낼 내용)');const edit=g('textarea',null,{maxLength:4000});edit.value=draft.text||'';
      label.append(edit);composeBox.append(label);
      const row=g('div',null,{className:'guardian-share-row'});
      row.append(gButton('번역 첨부해 메시지 보내기',async()=>{
        if(!edit.value.trim())throw new Error('번역문을 확인해 주세요.');
        composeDraft={...draft,text:edit.value.trim()};
        sendButton.click();
      }),gButton('초안 버리기',()=>{composeDraft=null;composeBox.replaceChildren();composeBox.hidden=true;},true));
      composeBox.append(row);
    }

    async function loadThread() {
      if(!linkSelect.value){thread.replaceChildren(g('p','대화 상대를 선택해 주세요.',{className:'guardian-share-empty'}));return;}
      const data=await api('guardian/messages?link_id='+encodeURIComponent(linkSelect.value));
      thread.replaceChildren();
      if(!data.messages?.length){thread.append(g('p','아직 주고받은 메시지가 없습니다.',{className:'guardian-share-empty'}));}
      for(const message of data.messages||[]){
        const row=g('div',null,{className:'guardian-share-message'});
        row.append(g('strong',message.sender_role==='teacher'?'교사':'보호자'),
          g('p',message.body||'',{className:'guardian-share-message-body'}),
          g('p',new Date(message.created_at).toLocaleString('ko-KR')+(message.guardian_read_at?' · 보호자 읽음':''),{className:'guardian-share-help'}));
        for(const translation of Object.values(message.translations||{})){
          const translationBox=g('div',null,{className:'guardian-share-translation'});
          translationBox.append(g('strong','번역('+translation.language+')'),g('p',translation.text));
          row.append(translationBox);
        }
        const flow=g('div',null,{className:'guardian-share-draft'});flow.hidden=true;
        row.append(gButton('이 메시지 번역 초안',()=>{
          flow.hidden=false;
          openTranslationFlow(flow,{
            linkId:linkSelect.value,messageId:message.id,original:message.body||'',targetLanguage:lang.value,
            confirmHint:'원문은 그대로 유지됩니다. 번역을 저장해도 보호자에게 자동으로 발송되지 않습니다.',
            onDraft:draft=>showDraft(flow,draft,message)
          }).catch(showError);
        },true),flow);
        thread.append(row);
      }
      try{await api('guardian/messages-read',{link_id:linkSelect.value});}catch(error){if(error.code!=='AUTH_REQUIRED')throw error;}
    }

    function showDraft(box,draft,message) {
      box.hidden=false;box.replaceChildren();
      box.append(g('h3','번역 초안 · '+(t[draft.target_language]||draft.target_language)),
        g('p',draft.notice||'원문과 번역은 별도로 보관됩니다.',{className:'guardian-share-draft-meta'}),
        g('p','원문: '+(message.body||''),{className:'guardian-share-message-body'}));
      const label=g('label','번역문 수정');const edit=g('textarea',null,{maxLength:4000});edit.value=draft.text||'';
      label.append(edit);box.append(label);
      const row=g('div',null,{className:'guardian-share-row'});
      row.append(gButton('이 번역 저장',async()=>{
        if(!edit.value.trim())throw new Error('번역문을 확인해 주세요.');
        await api('guardian/message-translation-save',{draft_id:draft.draft_id,text:edit.value.trim()});
        box.replaceChildren();box.hidden=true;
        notice('번역을 원문과 별도로 저장했습니다. 원문은 바뀌지 않았고 보호자에게 자동 발송되지 않았습니다.');
        await loadThread();
      }),gButton('초안 버리기',()=>{box.replaceChildren();box.hidden=true;},true));
      box.append(row);
    }

    linkSelect.addEventListener('change',()=>{
      composeDraft=null;composeBox.replaceChildren();composeBox.hidden=true;
      loadThread().catch(showError);
    });
    loadThread().catch(showError);
  }

  function languages() {
    return {ko:'한국어',en:'English',vi:'Tiếng Việt',zh:'中文',ja:'日本語',th:'ไทย',ru:'Русский',mn:'Монгол',fil:'Filipino'};
  }

  async function openTranslationFlow(container,{linkId,messageId,original,targetLanguage,confirmHint,onDraft}) {
    container.replaceChildren();container.hidden=false;
    const originalBox=g('div',null,{className:'guardian-share-translation'});
    originalBox.append(g('strong','원문'),g('p',original,{className:'guardian-share-message-body'}));
    const sentLabel=g('label','외부 AI로 보낼 내용 (수정 가능)');
    const sent=g('textarea',null,{maxLength:2000});sent.value=original;
    sentLabel.append(sent);
    const sendRow=g('div',null,{className:'guardian-share-row'});
    const check=gButton('전송 내용 확인',()=>preview().catch(showError),true);
    sendRow.append(check);
    const previewBox=g('div');
    container.append(g('h3','외부 AI 전송 확인'),originalBox,
      g('p','아래에서 이름이나 이메일을 빼거나 표현을 고칠 수 있습니다. 전송을 확인하기 전에는 외부 AI를 호출하지 않습니다.',{className:'guardian-share-warning'}),
      sentLabel,sendRow,previewBox);
    let previewed=null;

    sent.addEventListener('input',()=>{
      previewed=null;previewBox.replaceChildren();
    });

    async function preview() {
      if(!sent.value.trim())throw new Error('외부 AI로 보낼 내용을 입력해 주세요.');
      const result=await api('guardian/message-translation-preview',{
        link_id:linkId,...(messageId?{message_id:messageId}:{body:original}),
        text:sent.value.trim(),target_language:targetLanguage
      });
      previewed=result;previewBox.replaceChildren();
      previewBox.append(g('strong','외부 AI 제공자에게 전송될 내용'),
        g('pre',result.text,{className:'guardian-share-preview-text'}),
        g('p',result.notice,{className:'guardian-share-warning'}));
      if(result.sensitivity?.labels?.length)previewBox.append(g('p','확인된 개인정보: '+result.sensitivity.labels.join(', ')+' — 이 부분도 그대로 전송됩니다.',{className:'guardian-share-warning'}));
      const confirmLabel=g('label',null,{className:'guardian-share-check'});
      const confirmed=g('input',null,{type:'checkbox'});
      confirmLabel.append(confirmed,g('span','위 내용을 외부 AI 제공자에게 전송하는 데 동의합니다.'));
      const go=gButton('번역 초안 만들기',()=>generate().catch(showError),true);
      go.disabled=true;
      confirmed.addEventListener('change',()=>{go.disabled=!confirmed.checked;});
      previewBox.append(confirmLabel);
      if(confirmHint)previewBox.append(g('p',confirmHint,{className:'guardian-share-help'}));
      previewBox.append(go);
    }

    async function generate() {
      if(!previewed)throw new Error('먼저 외부로 보낼 내용을 확인해 주세요.');
      if(sent.value.trim()!==previewed.text)throw new Error('전송할 내용이 확인된 내용과 다릅니다. 다시 확인해 주세요.');
      const draft=await api('guardian/message-translate',{
        link_id:linkId,...(messageId?{message_id:messageId}:{body:original}),
        text:previewed.text,target_language:previewed.target_language,
        preview_hash:previewed.preview_hash,confirm_external:true
      });
      onDraft(draft);
    }
  }

  function renderGuardianNotices(root,links,classId) {
    const card=gCard(root,'가정통신문·구조화 회신','승인된 보호자에게 안내를 발행하고 확인·동의·미동의를 회수 단위로 구분해 확인합니다. 읽음은 회신과 별개이며 읽음만으로 동의가 되지 않습니다. 앱 회신은 학교의 공식 출처를 대체하지 않고 법적 전자서명이나 공식 동의로 인정되지 않습니다.');
    if(!links.length){card.append(g('p','승인된 보호자 연결이 있어야 가정통신문을 발행할 수 있습니다.',{className:'guardian-share-empty'}));return;}
    const form=g('div',null,{className:'guardian-share-grid'});
    const kindLabel=g('label','종류');const kind=g('select');option(kind,'notice','안내');option(kind,'consent','동의 요청');kindLabel.append(kind);form.append(kindLabel);
    const targetLabel=g('label','대상');const target=g('select');option(target,'all','현재 승인된 전체 보호자');option(target,'selected','선택한 보호자');targetLabel.append(target);form.append(targetLabel);
    const titleLabel=g('label','제목');const title=g('input',null,{maxLength:120});titleLabel.append(title);form.append(titleLabel);
    card.append(form);
    const targetList=g('div',null,{className:'guardian-share-records'});card.append(targetList);
    const selectedIds=new Set();
    for(const link of links){
      const label=g('label',null,{className:'guardian-share-record'});
      const box=g('input',null,{type:'checkbox',value:link.id});
      box.addEventListener('change',()=>{box.checked?selectedIds.add(link.id):selectedIds.delete(link.id);});
      label.append(box,g('span',(link.student_name||'학생')+' · '+(link.guardian_name||'보호자')));
      targetList.append(label);
    }
    function syncTargets(){targetList.hidden=target.value!=='selected';}
    target.addEventListener('change',syncTargets);syncTargets();
    const contentLabel=g('label','내용');const content=g('textarea',null,{maxLength:5000,placeholder:'가정통신문 내용을 5000자 이내로 적어 주세요.'});contentLabel.append(content);card.append(contentLabel);
    const hint=g('p','동의 요청은 보호자가 확인·동의·미동의 중 하나를 직접 선택해야 회신으로 집계됩니다. 수정해 다시 발행하면 차수가 올라가고 이전 차수 회신은 현재 회신으로 집계되지 않습니다.',{className:'guardian-share-help'});card.append(hint);
    let editing=null;
    const publishRow=g('div',null,{className:'guardian-share-row'});card.append(publishRow);
    const publishButton=gButton('가정통신문 발행',async()=>{
      if(!title.value.trim()||!content.value.trim())throw new Error('제목과 내용을 입력해 주세요.');
      const chosen=target.value==='selected'?links.filter(link=>selectedIds.has(link.id)).map(link=>link.id):[];
      if(target.value==='selected'&&!chosen.length)throw new Error('공지할 보호자를 선택해 주세요.');
      const payload={class_id:classId,title:title.value.trim(),content:content.value.trim(),kind:kind.value,target_type:target.value};
      if(target.value==='selected')payload.link_ids=chosen;
      if(editing){payload.notice_id=editing.id;payload.expected_version=editing.version;}
      if(!await appConfirm((editing?'수정한 가정통신문을 새 차수로 다시 발행할까요?':'가정통신문을 발행할까요?')+'\n\n대상 보호자: '+(target.value==='all'?links.length:chosen.length)+'명\n이전 차수 회신은 현재 회신으로 집계되지 않습니다.',{okLabel:'발행하기'}))return;
      const result=await api('guardian/notice-publish',payload);
      notice(result.message||'가정통신문을 발행했습니다.');resetEditor();await loadNotices();
    });
    publishRow.append(publishButton);
    const cancelEdit=gButton('수정 취소',()=>{resetEditor();notice('수정을 취소했습니다.');},true);
    cancelEdit.hidden=true;publishRow.append(cancelEdit);
    function resetEditor() {
      editing=null;title.value='';content.value='';kind.value='notice';target.value='all';selectedIds.clear();
      targetList.querySelectorAll('input').forEach(box=>{box.checked=false;});
      syncTargets();publishButton.textContent='가정통신문 발행';cancelEdit.hidden=true;
    }
    const list=g('div');card.append(list);

    async function loadNotices() {
      const rows=await api('guardian/notices?class_id='+encodeURIComponent(classId));
      list.replaceChildren();
      if(!rows.length){list.append(g('p','발행한 가정통신문이 없습니다.',{className:'guardian-share-empty'}));return;}
      for(const item of rows){
        const box=g('section',null,{className:'guardian-share-notice'});
        box.append(g('h3',item.title+' · '+(item.kind==='consent'?'동의 요청':'안내')+' · '+item.version+'차'),
          g('p',item.content||'',{className:'guardian-share-message-body'}),
          g('p','대상 '+item.target_count+'명 · 읽음 '+item.read_count+'명 · 회신 '+item.reply_count+'명'+(item.status==='revoked'?' · 발행 취소됨':''),{className:'guardian-share-help'}));
        for(const person of item.targets||[]){
          const line=g('div',null,{className:'guardian-share-reply'});
          const state=!person.access_current?'현재 연결 아님':(person.reply?(person.reply.choice_label+' · '+new Date(person.reply.updated_at).toLocaleString('ko-KR')):(person.read_at?'읽음 · 회신 없음':'읽지 않음'));
          line.append(g('strong',(person.student_name||'학생')+' · '+(person.guardian_name||'보호자')),g('span',state));
          if(person.reply?.message)line.append(g('p',person.reply.message));
          box.append(line);
        }
        const actions=g('div',null,{className:'guardian-share-row'});
        if(item.status==='published'){
          actions.append(gButton('수정 발행 준비',()=>{
            editing=item;title.value=item.title||'';content.value=item.content||'';kind.value=item.kind||'notice';target.value='selected';selectedIds.clear();
            targetList.querySelectorAll('input').forEach(box=>{box.checked=(item.targets||[]).some(person=>person.link_id===box.value);if(box.checked)selectedIds.add(box.value);});
            syncTargets();publishButton.textContent='수정 발행';cancelEdit.hidden=false;title.scrollIntoView({block:'center',behavior:'smooth'});notice('수정할 내용을 고친 뒤 발행 버튼을 눌러 주세요. 발행하면 새 차수가 됩니다.');
          },true),gButton('발행 취소',async()=>{if(!await appConfirm('보호자 화면에서 이 가정통신문을 숨길까요? 이미 받은 회신 기록은 보존됩니다.',{okLabel:'취소하기',danger:true}))return;await api('guardian/notice-revoke',{notice_id:item.id});notice('가정통신문을 발행 취소했습니다.');await loadNotices();},true));
        }
        box.append(actions);list.append(box);
      }
    }
    loadNotices().catch(showError);
  }
})();
