'use strict';
const learningReviewLabels={alignment:'학습 목표와 평가 요소가 연결되어 있습니다',language:'학생용 문장을 학생이 이해할 수 있게 확인했습니다',evidence:'단계별 판단 근거와 배점이 분명합니다',fairness:'표현 방식·학습 기회에 따른 불이익이 없는지 확인했습니다'};
// A05: the app cannot authenticate an official designation or a reuse license.
// Show the recorded review/license/errata state and never imply official status.
function curriculumStatusText(release){
  const r=release||{};
  const review=r.review_status==='unverified'?'검수 미확인(문제 연결 불가)':'교사 검수 기록 있음(앱 공식 인증 아님)';
  const license=r.license_status==='verified'?'이용 조건 확인 기록 있음':(r.license_status==='custom'?'별도 이용 조건 직접 확인 필요':'이용 조건 미확인(배포 전 직접 확인)');
  const errata=r.errata_status==='errata_checked'?'정오표 확인 기록 있음':(r.errata_status==='not_applicable'?'정오표 해당 없음':'정오표 미확인(원문 대조 필요)');
  return review+' · '+license+' · '+errata;
}
function curriculumStatusWarning(release){
  const r=release||{};
  return r.review_status==='unverified'||(!r.license_status||r.license_status==='unverified')||(!r.errata_status||r.errata_status==='pending_check');
}
function curriculumTeacherResponsibilityNotice(){
  const notice=el('aside',null,{className:'curriculum-teacher-responsibility',role:'note'});
  add(notice,el('strong','교사가 직접 준비·등록하는 자료입니다.'));
  helpNote(notice,'교육과정 파일은 교사가 직접 준비해야 하며, 자료의 등록과 수업 사용에 대한 책임은 등록한 교사에게 있습니다.','원문 출처·현행 개정판·내용 정확성·이용 권리를 직접 확인해야 합니다. 앱은 자료의 공식성·정확성·이용 권리를 인증하지 않습니다.');
  return notice;
}

const CURRICULUM_EXAMPLE=/*CURRICULUM_EXAMPLE_START*/{
  "format":"think-grow-curriculum/v1",
  "release":{
    "title":"예시 파일 · 공식 자료 아님",
    "edition":"예시판",
    "source_title":"예시 파일입니다. 실제 교육과정 원문을 직접 확인해 바꿔 쓰세요.",
    "source_url":"https://www.moe.go.kr/",
    "source_file_sha256":"0000000000000000000000000000000000000000000000000000000000000000",
    "license_name":"예시 파일(실제 이용 조건으로 바꿔 쓰세요)",
    "license_url":"https://www.moe.go.kr/",
    "review_note":"형식을 보여 주는 예시 파일입니다. 실제 자료를 올리기 전에 출처, 개정판, 이용 조건을 직접 검수해 이 칸을 바꿔 쓰세요."
  },
  "standards":[
    {"code":"[예시01]","body":"성취기준 본문이 들어가는 칸입니다. 실제 교육과정 원문의 문장을 직접 확인해 옮겨 적으세요.","subject":"예시 교과","grade_band":"예시 학년군","content_area":"예시 영역","source_location":"원문 몇 쪽인지 적는 칸"},
    {"code":"[예시02]","body":"코드는 개정판 안에서 겹치지 않게 적고, 파일 하나에는 1개에서 500개까지 담을 수 있습니다.","subject":"예시 교과","grade_band":"예시 학년군","content_area":"예시 영역","source_location":"원문 몇 쪽인지 적는 칸"},
    {"code":"[예시03]","body":"교과, 학년군, 영역은 문제 출제 화면에서 성취기준을 찾을 때 쓰는 분류입니다.","subject":"예시 교과","grade_band":"예시 학년군","content_area":"예시 영역","source_location":"원문 몇 쪽인지 적는 칸"}
  ]
}/*CURRICULUM_EXAMPLE_END*/;
function downloadCurriculumExample(){
  const url=URL.createObjectURL(new Blob([JSON.stringify(CURRICULUM_EXAMPLE,null,2)],{type:'application/json'}));
  const link=el('a',null,{href:url,download:'curriculum-example.json'});document.body.append(link);link.click();link.remove();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}

// Shown only to a teacher with no curriculum file and no problems yet (MENU-M2).
function curriculumLaterCard(parent){
  if(!teacherReadiness.loaded||teacherReadiness.curriculum||problems.length>0)return;
  const box=card(parent,'교육과정 자료는 나중에 넣어도 됩니다');box.classList.add('curriculum-later-card');
  if(readCurriculumLater()){
    add(box,el('p','교육과정 자료를 건너뛴 상태입니다. 여기서 자료를 넣으면 적응형 진단과 성취기준별 분석이 열립니다.'));
    return;
  }
  add(box,el('p','교육과정 자료는 나중에 넣어도 됩니다. 건너뛰면 적응형 진단과 성취기준별 분석만 잠기고, 문항을 만들면 나머지는 열립니다.'),
    button('나중에 하기',async()=>{saveCurriculumLater();requestNavRepaint();await render('problems');}));
}

async function curriculumView(parent){
  const initial=await api('curriculum');
  const hasReleases=Array.isArray(initial.releases)&&initial.releases.length>0;
  curriculumLaterCard(parent);
  const box=card(parent,'교육과정 자료');
  add(box,el('p','검수한 자료를 가져오면 문제 출제 화면에서 성취기준을 검색하고 연결할 수 있습니다.'),
    curriculumTeacherResponsibilityNotice());
  const links=el('div',null,{className:'actions'});
  links.append(el('a','교육부 교육과정 원문 안내',{href:'https://www.moe.go.kr/boardCnts/viewRenew.do?boardID=141&boardSeq=93458&lev=0&m=0404',target:'_blank',rel:'noopener noreferrer'}),
    button('예시 파일 받기',downloadCurriculumExample,true));
  box.append(links);
  const file=field(box,'검수용 교육과정 파일 (.json, 180KB 이내)','curriculumFile','','file');file.accept='.json,application/json';
  const area=el('div');box.append(area);let preview=null;
  file.onchange=()=>{preview=null;area.replaceChildren();};
  box.append(button('파일 미리보기',async()=>{
    preview=null;area.replaceChildren();const chosen=file.files?.[0];if(!chosen)throw Error('교육과정 파일을 선택해 주세요.');
    if(chosen.size>180000)throw Error('교육과정 파일은 180KB 이내로 나누어 주세요.');
    let value;try{value=JSON.parse(await chosen.text());}catch{throw Error('교육과정 파일을 읽지 못했습니다. 파일 형식을 확인해 주세요.');}
    const proposed=await api('curriculum-preview',{package:value});preview=proposed;
    const r=proposed.package.release;
    add(area,el('h3',r.title+' · '+r.edition),el('p',proposed.count+'개 성취기준 · '+r.source_title),el('p',proposed.notice),
      curriculumTeacherResponsibilityNotice(),
      el('p','자료 상태: '+curriculumStatusText(r),{className:'curriculum-status'+(curriculumStatusWarning(r)?' is-warning':'')}),
      el('a','원문 출처 열기',{href:r.source_url,target:'_blank',rel:'noopener noreferrer'}),el('p','이용 조건: '+r.license_name),
      el('a','이용 조건 확인',{href:r.license_url,target:'_blank',rel:'noopener noreferrer'}),el('p','검수 기록: '+r.review_note));
    proposed.package.standards.slice(0,10).forEach(s=>area.append(el('p',s.code+' · '+s.subject+' · '+s.grade_band+' · '+s.body)));
    if(proposed.count>10)area.append(el('p','화면에는 처음 10개만 표시했습니다. 전체 '+proposed.count+'개는 원본 파일에서 확인하세요.'));
    const reviewed=field(area,'원문·개정 내용·이용 조건과 전체 파일을 확인했습니다','catalogReviewed','','checkbox');
    const responsibility=field(area,'자료를 직접 준비했고 출처·개정판·내용 정확성·이용 권리를 확인했으며, 등록·수업 사용 책임이 본인에게 있음을 확인합니다','catalogResponsibility','','checkbox');
    const save=button('검수한 교육과정 저장',async()=>{if(!preview||!reviewed.checked||!responsibility.checked)throw Error('원문과 이용 조건을 검수하고 자료 등록·사용 책임을 확인해 주세요.');
      const result=await api('curriculum-import',{package:proposed.package,preview_hash:proposed.preview_hash,reviewed:true});
      await loadTeacherReadiness();await curriculumViewReload();
      notice(result.created?'교육과정 자료를 저장했습니다.'+(problems.length>0?' 이미 만든 문항에 성취기준을 연결하면 학습 분석에 잡힙니다.':''):'이미 저장한 같은 자료입니다.');
    });
    const updateSaveState=()=>{save.disabled=!(reviewed.checked&&responsibility.checked);};
    reviewed.onchange=responsibility.onchange=updateSaveState;updateSaveState();area.append(save);
  }));
  if(!hasReleases)return;
  const list=card(parent,'성취기준 검색'),query=field(list,'코드·원문·내용 요소','catalogQuery'),subject=field(list,'교과 (정확한 이름)','catalogSubject'),grade=field(list,'학년군 (자료의 이름)','catalogGrade');
  const release=field(list,'개정판','catalogRelease','','select');option(release,'','전체 개정판');
  const rows=el('div');list.append(rows);
  initial.releases.filter(r=>!r.archived).forEach(r=>option(release,r.id,r.document.title+' · '+r.document.edition));
  const catalogList=card(box,'가져온 개정판');initial.releases.forEach(r=>{const row=el('div');add(row,el('p',r.document.title+' · '+r.document.edition+' · '+(r.archived?'보관됨':'사용 중')),
    el('p','자료 상태: '+curriculumStatusText(r.document),{className:'curriculum-status'+(curriculumStatusWarning(r.document)?' is-warning':'')}),
    button(r.archived?'이 개정판 다시 사용':'이 개정판 보관',async()=>{if(!await appConfirm('이미 배포한 과제는 유지됩니다. 교육과정 자료의 사용 상태를 바꿀까요?',{okLabel:r.archived?'다시 사용':'보관'}))return;await api('curriculum-archive',{id:r.id,archived:!r.archived});await loadTeacherReadiness();await curriculumViewReload();},true));catalogList.append(row);});
    async function search(offset=0){const result=await api('curriculum?'+new URLSearchParams({query:query.value,subject:subject.value,grade_band:grade.value,release_id:release.value,offset:String(offset)}));
    rows.replaceChildren(el('p','총 '+result.total+'개 · '+(result.total?offset+1:0)+'번째부터'));
    result.standards.forEach(s=>{const row=card(rows,s.code+' · '+s.subject+' · '+s.grade_band);add(row,el('p',s.body),el('p',s.content_area+' · '+s.release.edition+' · '+s.source_location),el('p','자료 상태: '+curriculumStatusText(s.release),{className:'curriculum-status'+(curriculumStatusWarning(s.release)?' is-warning':'')}));});
    if(offset)rows.append(button('이전 100개',()=>search(Math.max(0,offset-100)),true));
    if(result.next_offset!==null)rows.append(button('다음 100개',()=>search(result.next_offset),true));
  }
  list.append(button('성취기준 검색',()=>search()));await search();
  async function curriculumViewReload(){parent.replaceChildren();await curriculumView(parent);}
}

function learningEditor(parent,p,getSubject){
  const enabled=field(parent,'성취기준·학생용 쉬운 기준 사용','learningEnabled','','checkbox');enabled.checked=!!p.learning;enabled.disabled=!!p.learning;
  const panel=card(parent,'학습 목표와 학생용 기준'),reviewBox=card(panel,'배포 전 문항 점검'),checks={},bound=[];
  Object.entries(learningReviewLabels).forEach(([k,label])=>{checks[k]=field(reviewBox,label,'review_'+k,'','checkbox');checks[k].checked=p.learning?.review?.[k]===true;});
  const selected=new Map((p.learning?.standards||[]).map(s=>[s.id,s]));
  (p.learning?.standard_ids||[]).forEach(id=>selected.set(id,{id,code:'선택한 성취기준'}));
  const selectedBox=card(panel,'연결한 성취기준'),query=field(panel,'코드·원문 검색','standardQuery'),results=el('div');panel.append(results);
  const invalidate=()=>Object.values(checks).forEach(c=>c.checked=false);
  function draw(){selectedBox.replaceChildren(el('h3','연결한 성취기준'));if(!selected.size)empty(selectedBox,'아직 연결한 성취기준이 없습니다. 원문 자료를 확인한 뒤 선택할 수 있습니다.');
    for(const s of selected.values()){const row=el('div');add(row,el('p',s.code+' · '+(s.body||'자료를 불러오는 중')),
      button('연결 해제',()=>{selected.delete(s.id);invalidate();draw();},true));selectedBox.append(row);}
  }
  panel.append(button('검수한 성취기준 찾기',async()=>{
    const found=await api('curriculum?'+new URLSearchParams({query:query.value,subject:getSubject()}));results.replaceChildren();
    found.standards.forEach(s=>{const row=card(results,s.code+' · '+s.grade_band+' · '+s.release.edition);add(row,el('p',s.body),el('p','자료 상태: '+curriculumStatusText(s.release),{className:'curriculum-status'+(curriculumStatusWarning(s.release)?' is-warning':'')}));
      if(s.release?.review_status==='unverified')row.append(el('p','검수 미확인 자료는 문제·성취기준 분석에 연결할 수 없습니다. 교육과정 자료에서 원문과 검수 기록을 먼저 확인해 주세요.',{className:'muted'}));
      else row.append(button('이 기준 연결',()=>{if(!selected.has(s.id)&&selected.size>=20)throw Error('기준은 최대 20개까지 연결할 수 있습니다.');selected.set(s.id,s);invalidate();draw();},true));});
    if(!found.total)empty(results,'검색 결과가 없습니다. 교육과정 자료 메뉴에서 자료를 확인해 주세요.');
    if(found.next_offset!==null)empty(results,'처음 100개를 표시했습니다. 검색어를 좁혀 주세요.');
  },true));
  // W15 Writing Scaffold Editor
  const scaffoldBox = card(panel, '글쓰기 비계 설정');
  const scWords = field(scaffoldBox, '핵심 낱말 (쉼표로 구분)', 'scaffoldWords', (p.learning?.scaffold?.keywords || []).join(', '));
  const scGraphic = field(scaffoldBox, '생각 정리 틀', 'scaffoldGraphic', p.learning?.scaffold?.graphic_organizer || '[관찰] → [까닭] → [결론]', 'text');
  const scStarters = field(scaffoldBox, '문장 시작 도우미 (한 줄에 하나씩)', 'scaffoldStarters', (p.learning?.scaffold?.sentence_starters || []).join('\n'), 'textarea');
  const scApproved = field(scaffoldBox, '이 글쓰기 비계를 검토하고 학생에게 제공하도록 승인합니다', 'scaffoldApproved', '', 'checkbox');
  scApproved.checked = p.learning?.scaffold?.approved === true;
  scWords.oninput = scGraphic.oninput = scStarters.oninput = () => { scApproved.checked = false; };

  function toggle(){panel.hidden=!enabled.checked;bound.forEach(f=>f.parentElement.hidden=!enabled.checked);}
  enabled.onchange=()=>{invalidate();toggle();};
  parent.oninput=e=>{if(enabled.checked&&!reviewBox.contains(e.target)&&!scaffoldBox.contains(e.target))invalidate();};
  parent.onchange=e=>{if(enabled.checked&&!reviewBox.contains(e.target)&&!scaffoldBox.contains(e.target))invalidate();};
  draw();toggle();
  if(p.learning?.standard_ids?.length)api('curriculum?selected='+encodeURIComponent(p.learning.standard_ids.join(','))).then(r=>{r.standards.forEach(s=>{if(selected.has(s.id))selected.set(s.id,s);});draw();}).catch(showError);
  return {enabled:()=>enabled.checked,invalidate,bind:f=>{bound.push(f);toggle();},
    document:()=>enabled.checked?{
      standard_ids:[...selected.keys()],
      review:Object.fromEntries(Object.entries(checks).map(([k,c])=>[k,c.checked])),
      scaffold:{
        keywords:scWords.value.split(',').map(w=>w.trim()).filter(Boolean),
        graphic_organizer:scGraphic.value.trim(),
        sentence_starters:scStarters.value.split('\n').map(s=>s.trim()).filter(Boolean),
        approved:scApproved.checked
      }
    }:null};
}

function renderLearningCriteria(parent,problem){
  if(!problem.learning)return;
  const box=card(parent,'이번 글에서 확인해 볼 것');
  problem.rubrics.forEach(r=>box.append(el('p',r.student_description||r.label)));
  if(problem.learning.standards.length){const details=el('details');details.append(el('summary','연결된 학습 목표'));
    problem.learning.standards.forEach(s=>details.append(el('p',s.code+' · '+s.body+' · '+s.release.edition)));box.append(details);}
}
