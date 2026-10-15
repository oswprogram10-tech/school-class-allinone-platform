'use strict';
// Extension screens use text nodes only; AI drafts never publish automatically.
function renderAttachments(parent,attachments,assignmentId) {
  if(!attachments.length)return;
  const box=el('div',null,{className:'attachments'});box.append(el('h3','참고 자료'));
  attachments.forEach(a=>{
    const url='/api/essay/attachment?id='+encodeURIComponent(a.id)+(assignmentId?'&assignment_id='+encodeURIComponent(assignmentId):'');
    box.append(el('a',a.name,{href:url,target:'_blank',rel:'noopener noreferrer'}));
    if(['image/png','image/jpeg'].includes(a.mime))box.append(el('img',null,{src:url,alt:a.name,loading:'lazy',referrerPolicy:'no-referrer'}));
  });parent.append(box);
}
function attachmentEditor(parent,problem) {
  renderAttachments(parent,problem.attachments||[]);
  if(!problem.id){empty(parent,'첨부는 문제를 저장한 뒤 다시 열어 추가하세요.');return;}
  const file=field(parent,'참고 자료 (PNG/JPEG/PDF/TXT, 파일당 2MB·문제당 5개)','attachment','','file');file.accept='.png,.jpg,.jpeg,.pdf,.txt';
  parent.append(button('선택한 자료 첨부',async()=>{
    const f=file.files[0];if(!f)throw Error('파일을 선택해 주세요.');if(f.size>2*1024*1024)throw Error('첨부는 2MB 이내입니다.');
    const base64=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(',')[1]);reader.onerror=()=>reject(Error('파일을 읽지 못했습니다.'));reader.readAsDataURL(f);});
    const mime=f.type||({png:'image/png',jpg:'image/jpeg',jpeg:'image/jpeg',pdf:'application/pdf',txt:'text/plain'}[f.name.split('.').at(-1).toLowerCase()]||'');
    const a=await api('attachment-add',{problem_id:problem.id,name:f.name,mime,base64});renderAttachments(parent,[{...a,mime}]);file.value='';await refresh();notice('첨부했습니다. 이미 배포된 과제의 첨부는 바꾸지 않습니다. 새 배포에 반영됩니다.');
  },true));
}
async function compareView(parent,assignmentId,studentId) {
  const result=await api('compare?assignment_id='+encodeURIComponent(assignmentId)+(studentId?'&student_id='+encodeURIComponent(studentId):''));
  const box=card(parent,'최초·수정 답안 비교');
  if(!result.versions.length){empty(box,'제출 답안이 없습니다.');return;}
  const first=result.versions[0],last=result.versions.at(-1),columns=el('div',null,{className:'grid compare'});
  [['최초 답안',first],['최근 제출 답안',last]].forEach(([label,v])=>{const c=el('section');add(c,el('h3',label+' · 버전 '+v.version),el('pre',v.body),el('p',v.result?'공개 피드백: '+v.result.feedback:'해당 버전의 공개된 피드백 없음'));columns.append(c);});box.append(columns);
  const diff=el('p',null,{className:'diff'});result.diff.forEach(d=>{if(d.kind==='equal')diff.append(el('span',d.after));else {if(d.before)diff.append(el('del',d.before+' '));if(d.after)diff.append(el('ins',d.after));}});add(box,el('h3','삭제/추가 표시'),diff);
}
async function reportExtras(parent,report) {
  const box=card(parent,'학급 공통 피드백·재제출 설정');
  let commonRequest=null;
  const body=field(box,'공통 피드백 (학생별 기존 의견 뒤에 추가, 비공개 초안)','commonFeedback','','textarea');
  box.append(button('제출한 학생에게 공통 피드백 초안 적용',async()=>{if(!confirm('기존 공개 결과는 새 비공개 초안으로 가려집니다. 학생별 채점 확정·공개를 다시 할까요?'))return;if(!commonRequest||commonRequest.body!==body.value)commonRequest={body:body.value,id:crypto.randomUUID()};const r=await api('common-feedback',{assignment_id:report.assignment.id,body:body.value,request_id:commonRequest.id});commonRequest=null;notice(r.applied+'명에게 비공개 채점 초안을 만들었습니다.');},true));
  const due=field(box,'재제출 마감일 (선택)','retakeDue','','datetime-local'),regrade=field(box,'재제출 뒤 새로 채점','regradeAll','','checkbox');regrade.checked=true;
  add(box,button('과제 전체 재제출 허용',async()=>{if(!confirm('배정된 모든 학생의 재제출을 허용할까요?'))return;await api('retake',{assignment_id:report.assignment.id,allowed:true,regrade:regrade.checked,due_at:localDate(due.value)});await openReport(parent,report.assignment.id);},true),button('과제 전체 재제출 허용 회수',async()=>{await api('retake',{assignment_id:report.assignment.id,allowed:false});await openReport(parent,report.assignment.id);},true));
  await aiBox(parent,{kind:'misconceptions',assignment_id:report.assignment.id},'학급 공통 오개념 제안');
  if(typeof renderTeacherPeerReviewsPanel==='function')await renderTeacherPeerReviewsPanel(parent,report.assignment.id);
}
async function gradeExtras(parent,box,report,student,feedback,fields,level) {
  const phrases=await api('library?kind=phrase'),select=field(box,'자주 쓰는 피드백','phrase','','select');option(select,'','선택하세요');phrases.forEach(p=>option(select,p.id,p.title));
  box.append(button('문구를 피드백에 추가',()=>{const p=phrases.find(p=>p.id===select.value);if(!p)return;feedback.value=(feedback.value+'\n'+p.document.body).trim();feedback.oninput();},true));
  const title=field(box,'문구 이름','phraseTitle');box.append(button('현재 피드백을 문구로 저장',async()=>{await api('library-save',{kind:'phrase',title:title.value,document:{body:feedback.value}});notice('문구를 저장했습니다.');},true));
  box.append(button('최초·수정 답안 비교',()=>compareView(parent,report.assignment.id,student.student_id),true));
  if(typeof renderStage2TeacherTools==='function'){
    renderStage2TeacherTools(box, report.assignment.id, student.student_id, student.name);
  }
  if(typeof renderStage3TeacherTools==='function'){
    renderStage3TeacherTools(box, report.assignment.id, student.student_id, student.name);
  }
  const apply=async()=>{const r=await api('submissions?assignment_id='+report.assignment.id),s=r.students.find(x=>x.student_id===student.student_id);await gradeView(parent,r,s);};
  const modified=original=>({...original,feedback:feedback.value,level:level.value||null,scores:original.scores.map(s=>{const f=fields[report.problem.rubrics[Number(s.criterion.slice(1))-1]?.id];if(f&&f.value==='')throw Error('모든 평가 항목의 점수를 입력해 주세요.');return {...s,score:f?Number(f.value):s.score};})});
  await aiBox(parent,{kind:'grade',assignment_id:report.assignment.id,student_id:student.student_id},'AI 채점 보조',apply,modified);
  await aiBox(parent,{kind:'recommend',assignment_id:report.assignment.id,student_id:student.student_id},'맞춤 보충 문제 추천');
}
async function aiBox(parent,payload,title,onApplied,modified) {
  const details=el('details');details.append(el('summary',title+' (교사 검토 필요)'));parent.append(details);
  empty(details,'실제 답안 전송은 학교 정책·서버 활성화·API 키/모델 설정 후 가능합니다. AI는 오류가 있을 수 있으며 자동 확정/공개하지 않습니다.');
  const previewBox=el('div'),resultBox=el('div');add(details,previewBox,resultBox);let preview;
  const load=async()=>{
    resultBox.replaceChildren();const proposals=await api('ai-proposals?assignment_id='+payload.assignment_id);
    proposals.filter(p=>p.kind===payload.kind&&(!payload.student_id||p.student_id===payload.student_id)).forEach(p=>{
      const row=card(resultBox,p.kind+' · '+p.state);add(row,el('p','모델 '+p.model+' · '+stamp(p.created_at)),el('p',p.error||''));
      if(p.result){row.append(el('pre',JSON.stringify(p.result,null,2)));}
      if(p.state!=='ready')return;
      async function review(action,extra={}){await beforeNavigate();beforeNavigate=async()=>{};await api('ai-review',{id:p.id,action,...extra});if(onApplied&&action!=='reject')await onApplied();else await load();notice('AI 제안을 검토했습니다. 점수 확정·공개는 별도로 해 주세요.');}
      if(payload.kind==='grade'){
        add(row,button('제안 수락·비공개 초안 적용',()=>review('accept'),true),button('현재 입력으로 수정·초안 적용',()=>review('modify',{result:modified(p.result)}),true));
      }else if(payload.kind==='recommend'){
        const choice=field(row,'배포할 추천 문제','recommendedProblem','','select');p.result.recommendations.forEach(r=>option(choice,r.problem,(p.catalog?.[r.problem]||r.problem)+' · '+r.reason));
        row.append(button('선택한 보충 문제 배포 승인',async()=>{if(!confirm('이 학생에게 선택한 보충 문제를 새로 배포할까요?'))return;await review('accept',{deploy_approved:true,problem_alias:choice.value});},true));
      }else row.append(button('오개념 제안 검토 완료',()=>review('reviewed'),true));
      row.append(button('제안 거부',()=>review('reject'),true));
    });
  };
  add(details,button('전송 내용 미리보기',async()=>{
    preview=await api('ai-preview',payload);previewBox.replaceChildren(el('p',preview.warning),el('pre',JSON.stringify(preview.data,null,2)));
    const approved=field(previewBox,'개인 식별정보와 외부 전송 승인 범위를 확인했습니다.','reviewed','','checkbox');let requestId=crypto.randomUUID();
    previewBox.append(button('확인한 내용으로 AI 제안 요청',async()=>{if(!approved.checked)throw Error('개인정보 확인을 먼저 해 주세요.');const r=await api('ai-propose',{...payload,preview_hash:preview.hash,reviewed:true,request_id:requestId});await load();if(r.state==='failed'){requestId=crypto.randomUUID();throw Error(r.error);}notice('AI 요청 상태: '+r.state+' · 제안을 교사가 검토해 주세요.');},true));
  },true),button('이전 제안·검토 이력 불러오기',load,true));
}
async function statisticsView(parent) {
  const box=card(parent,'학생·학급 학습 분석');if(!classId){empty(box,'학급을 선택해 주세요.');return;}
  const filters=el('div',null,{className:'grid'}),since=field(filters,'시작일','since','','date'),until=field(filters,'종료일','until','','date'),student=field(filters,'학생','statStudent','','select');option(student,'','학급 전체');(await api('students?class_id='+classId)).forEach(s=>option(student,s.id,s.number+' '+s.name));box.append(filters);
  const results=el('div');box.append(results);
  async function draw(){
    const data=await api('statistics?class_id='+classId+'&since='+since.value+'&until='+until.value);results.replaceChildren(el('p',data.comparison_rule));
    for(const group of data.groups){
      const rows=group.records.filter(r=>!student.value||r.student_id===student.value).sort((a,b)=>a.at.localeCompare(b.at));if(!rows.length)continue;
      const section=card(results,group.problem+' · '+group.mode);
      const latest=new Map();rows.forEach(r=>latest.set(r.student_id,r));const samples=[...latest.values()];
      if(group.mode==='score'){
        const mean=samples.reduce((n,r)=>n+r.total,0)/samples.length;section.append(el('p','같은 문제·기준 그룹 평균 '+mean.toFixed(2)+'점 / '+rows[0].maximum+'점'));
        section.append(el('p','학생별 최신 확정 평가 '+samples.length+'명 기준 · 전체 버전은 아래 이력에 보존'));
        group.rubrics.forEach(r=>section.append(el('p',r.label+' 평균 '+(samples.reduce((n,x)=>n+(x.scores[r.id]||0),0)/samples.length).toFixed(2)+' / '+r.max_score)));
        if(student.value){const canvas=el('canvas',null,{width:640,height:180,ariaLabel:'동일 기준 점수 성장 기록'}),ctx=canvas.getContext('2d');section.append(canvas);ctx.strokeStyle='#216747';ctx.lineWidth=3;ctx.beginPath();rows.forEach((r,i)=>{const x=25+i*590/Math.max(1,rows.length-1),y=155-130*(r.maximum?r.total/r.maximum:0);if(i)ctx.lineTo(x,y);else ctx.moveTo(x,y);});ctx.stroke();}
      }else if(group.mode==='level'){['매우 잘함','잘함','보통','노력 필요'].forEach(v=>section.append(el('p',v+': '+samples.filter(r=>r.level===v).length+'명 (최신 평가)')));}
      const table=el('table'),thead=el('thead'),tr=el('tr');['학생','시각·답안 버전','결과','피드백'].forEach(v=>tr.append(el('th',v)));thead.append(tr);table.append(thead);const tbody=el('tbody');rows.forEach(r=>{const line=el('tr');[r.student,stamp(r.at)+' · '+r.version,(r.total===null?r.level||'서술 피드백':r.total+'/'+r.maximum)+' · '+(r.public?'공개':'비공개'),r.feedback].forEach(v=>line.append(el('td',v)));tbody.append(line);});table.append(tbody);const wrap=el('div',null,{className:'table-wrap'});wrap.append(table);section.append(wrap);
    }
    if(!results.querySelector('table'))empty(results,'선택한 기간·학생에 확정된 평가 기록이 없습니다.');
  }
  add(box,button('분석 새로고침',draw,true));student.onchange=draw;await draw();
}
async function operationsView(parent) {
  parent.append(button('내 운영 설정 · 기기·학교망·로그인 목표·개인정보',()=>render('setup'),true));
  const settings=await api('ai-settings'),statusBox=card(parent,'AI 연결·운영 상태');
  add(statusBox,el('p','내 OpenAI 계정 · '+(settings.configured?'키/모델 설정됨':'API 키/모델 미설정')+' · '+(settings.enabled?'사용 설정됨':'비활성화')+' · '+(settings.policy_approved?'외부 전송 확인 기록':'외부 전송 미확정')),el('p','모델: '+(settings.model||'미정')),el('p',settings.warning),el('p','내 운영 설정의 4단계에서 개인 키·모델을 설정합니다. 키는 서버에 암호화하고 원문을 다시 반환하지 않습니다.'));
  const policy=await api('policy'),box=card(parent,'학교 개인정보 처리 안내·승인 설정'),fields={};
  [['purpose','수집 목적'],['items','처리 항목'],['retention','보유 기간'],['contact','열람·정정·삭제 문의 담당'],['deletion_procedure','삭제 승인·처리 절차'],['backup_retention','백업 보유 기간·삭제 절차'],['consent_procedure','필요 동의·법정대리인 확인 절차'],['ai_review','OpenAI 계약·보관·전송 범위 검토 기록']].forEach(([k,label])=>fields[k]=field(box,label,k,policy[k]||'','textarea'));
  fields.confirmation_note=field(box,'정책 확인 근거 (학교 안내·담당자 확인 등)','confirmation_note',policy.confirmation_note||'','textarea');
  const approved=field(box,'입력한 정책과 학교에서 필요한 확인·승인 절차를 확인했습니다.','policyApproved','','checkbox');approved.checked=policy.approved===true;
  const ai=field(box,'학교가 실제 답안의 OpenAI 전송을 승인했습니다.','externalAI','','checkbox');ai.checked=policy.external_ai_approved===true;
  box.append(button('정책 저장',async()=>{await api('policy-save',{document:{...Object.fromEntries(Object.entries(fields).map(([k,e])=>[k,e.value])),approved:approved.checked,external_ai_approved:ai.checked}});if(typeof teacherSetup!=='undefined')teacherSetup=await api('teacher-setup');notice('정책을 저장했습니다. 미승인 상태에서는 외부 전송·영구 삭제가 잠깁니다.');}));
  const phrases=await api('library?kind=phrase'),templates=await api('library?kind=rubric'),libraryBox=card(parent,'저장한 문구·평가 기준 템플릿');
  [...phrases,...templates].forEach(p=>add(libraryBox,el('p',p.title+' · '+(p.kind==='phrase'?'피드백 문구':'평가 기준')),button('자료 보관',async()=>{await api('library-archive',{id:p.id});await render('records');},true)));
  const requests=await api('privacy-requests'),requestBox=card(parent,'개인정보 요청 처리');
  requests.forEach(r=>{const row=card(requestBox,r.kind+' · '+r.status);add(row,el('p',r.body),el('p','접수 '+stamp(r.created_at)));const state=field(row,'처리 상태','requestStatus','','select');['reviewing','approved','rejected','completed'].forEach(v=>option(state,v,v));const response=field(row,'처리 내용·학교 승인 기록','response',r.response,'textarea');row.append(button('요청 처리 기록',async()=>{await api('privacy-review',{id:r.id,status:state.value,response:response.value});await render('records');},true));});
  const auditBox=card(parent,'관리·평가 변경 이력 (최근 200건)');(await api('audit')).forEach(a=>auditBox.append(el('p',stamp(a.created_at)+' · '+a.action+' · '+a.target_type+' · '+a.target_id)));
  const backupBox=card(parent,'백업·복구·보존');empty(backupBox,'일일 SQLite 백업은 계속 생성합니다. 수동 백업·별도 보관·복구 리허설은 교사 PC의 essay_ops.py 도구를 사용합니다. 복구는 새 파일로 만들며 원본을 덮어쓰지 않습니다. 학교 정책 확정 전 영구 삭제와 백업 자동 삭제는 제공하지 않습니다.');
  if(classId)backupBox.append(button('선택 학급 보관 (기록 유지·학생 세션 종료)',async()=>{if(!confirm('학급을 보관할까요? 답안은 삭제되지 않으며 학생 접속이 중단됩니다.'))return;await api('class-archive',{class_id:classId});await refresh();await render('records');},true));
  (await api('archived-classes')).forEach(c=>backupBox.append(button('보관 학급 복원 · '+c.name,async()=>{await api('class-archive',{class_id:c.id,restore:true});await refresh();await render('records');},true)));
}
async function studentPrivacyView(parent) {
  await beforeNavigate();beforeNavigate=async()=>{};cleanup();parent.replaceChildren();const policy=await api('policy'),box=card(parent,'개인정보 안내');
  ['purpose','items','retention','contact','deletion_procedure','backup_retention','consent_procedure','notice'].forEach(k=>{if(policy[k])box.append(el('p',policy[k]));});if(!policy.approved)empty(box,'학교 정책이 아직 확정되지 않았습니다. 담당 선생님에게 문의해 주세요.');
  const cls=field(box,'소속 학급','privacyClass','','select');(await api('memberships')).forEach(c=>option(cls,c.id,c.name));
  const kind=field(box,'요청 종류','kind','','select');[['access','열람'],['correction','정정'],['deletion','삭제 요청']].forEach(([v,label])=>option(kind,v,label));const body=field(box,'요청 내용 (불필요한 개인정보는 입력하지 마세요)','body','','textarea');
  add(box,button('담당 선생님에게 요청 접수',async()=>{await api('privacy-request',{class_id:cls.value,kind:kind.value,body:body.value});await studentPrivacyView(parent);notice('요청을 접수했습니다. 삭제가 즉시 실행되는 것은 아닙니다.');},true),button('과제 목록',()=>render(),true));
  (await api('privacy-requests')).forEach(r=>add(box,el('p',r.kind+' · '+r.status+' · '+r.body),el('p',r.response)));
}
