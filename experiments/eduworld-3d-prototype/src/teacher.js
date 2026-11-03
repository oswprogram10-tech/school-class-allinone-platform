(() => {
 'use strict';const $=s=>document.querySelector(s),api=window.EduApi,Lessons=window.EduLessons,Core=window.EduWorldCore;
 let register=false,bootstrap={},record=null,draft=Lessons.defaultLesson(),classes=[],library=[],runState=null,noticeTimer;
 const editor=new window.EduMapEditor($('#map-editor'),{lesson:draft,onNotice:notice,onChange:(value,info={})=>{draft=value;$('#lesson-seed').value=draft.seed;if(info.fork){record=null;$('#lesson-title').value=draft.title;$('#reviewed').checked=false;$('#lesson-version').textContent='아직 저장하지 않은 새 지형 수업';$('#worksheet').hidden=true;}}});
 function notice(value,error=false){clearTimeout(noticeTimer);$('#notice').textContent=value;$('#notice').classList.toggle('error',error);$('#notice').hidden=false;noticeTimer=setTimeout(()=>$('#notice').hidden=true,error?10000:4500);}
 const safe=fn=>async event=>{try{await fn(event);}catch(error){notice(error.message,true);}};
 function options(select,rows,current,placeholder){select.replaceChildren();if(placeholder){const option=document.createElement('option');option.value='';option.textContent=placeholder;select.append(option);}for(const row of rows){const option=document.createElement('option');option.value=row.id;option.textContent=row.title;select.append(option);}if(rows.some(r=>r.id===current))select.value=current;}
 function readDraft(){
  draft.title=$('#lesson-title').value;draft.subject=$('#subject').value;draft.seed=Core.parseSeed($('#lesson-seed').value.trim());
  draft.curriculum={grades:$('#grades').value.split(',').map(Number),standardCode:$('#standard-code').value.trim(),source:$('#source-url').value.trim(),reviewed:$('#reviewed').checked,notes:$('#review-notes').value};
  return Lessons.validateDraft(draft);
 }
 function fill(){
  $('#lesson-title').value=draft.title;$('#subject').value=draft.subject;$('#lesson-seed').value=draft.seed;
  $('#grades').value=draft.curriculum.grades[0]<5?'3,4':'5,6';$('#standard-code').value=draft.curriculum.standardCode;$('#source-url').value=draft.curriculum.source;$('#reviewed').checked=draft.curriculum.reviewed;$('#review-notes').value=draft.curriculum.notes;
  $('#lesson-version').textContent=record?'저장 버전 '+record.version+' · 판본 '+record.revisions.length+'개':'아직 저장하지 않은 수업';candidates();
  $('#worksheet').hidden=!record;if(record)$('#worksheet').href='api/worksheet?'+new URLSearchParams({lessonId:record.id});editor.setLesson(draft);
 }
 function candidates(){const target=$('#map-candidates');target.replaceChildren();const base=draft.seed;for(const offset of [0,17,101]){const seed=(base+offset)>>>0,button=document.createElement('button');button.type='button';button.textContent='지도 '+seed;button.addEventListener('click',safe(async()=>editor.changeSeed(seed)));target.append(button);}}
 async function refresh(){
  [classes,library]=await Promise.all([api.request('classes'),api.request('lessons')]);
  library=library.map(row=>({...row,title:row.draft.title}));const classSelected=$('#class-list').value,runClass=$('#run-class').value,runLesson=$('#run-lesson').value,selected=$('#library').value;
  options($('#class-list'),classes,classSelected);options($('#run-class'),classes,runClass);options($('#run-lesson'),library,runLesson);options($('#library'),library,record?.id||selected,'저장한 수업 선택');revisions();
 }
 function revisions(){const selected=library.find(l=>l.id===$('#run-lesson').value),current=$('#run-revision').value;options($('#run-revision'),(selected?.revisions||[]).map(r=>({id:r.id,title:'판본 '+r.number})),current,'현재 초안');}
 async function save(){const input=readDraft();record=record?await api.request('lessons/'+record.id+'/update',{method:'POST',data:{expectedVersion:record.version,lesson:input}}):await api.request('lessons',{method:'POST',data:input});draft=Lessons.clone(record.draft);fill();await refresh();notice('초안을 저장했습니다.');}
 function showCodes(){const current=classes.find(c=>c.id===$('#class-list').value),target=$('#class-codes');target.replaceChildren();if(!current)return;
  const title=document.createElement('p');title.textContent=current.title+' · 학급 코드 '+current.code;target.append(title);const note=document.createElement('p');note.className='fineprint';note.textContent='개인 입장 코드는 해당 학생에게만 전달하세요. 같은 브라우저에서도 각 학생 링크는 별도로 열립니다.';target.append(note);
  const table=document.createElement('table');table.className='code-table';const head=document.createElement('tr');['표시 이름','개인 코드','입장 화면'].forEach(s=>{const cell=document.createElement('th');cell.textContent=s;head.append(cell);});table.append(head);
  current.students.forEach(student=>{const row=document.createElement('tr');const name=document.createElement('td');name.textContent=student.name;const code=document.createElement('td');code.textContent=student.code||'Thinkgrow 인증';const entry=document.createElement('td');const link=document.createElement('a');link.href='student.html';link.target='_blank';link.rel='noopener';link.textContent='학생 입장 ↗';entry.append(link);row.append(name,code,entry);table.append(row);});target.append(table);
 }
 async function live(){const classId=$('#run-class').value;if(!classId)return;runState=await api.request('state?'+new URLSearchParams({classId}));const run=runState.run;const roster=classes.find(c=>c.id===classId)?.students||[];for(const id of ['#pair-first','#pair-second'])options($(id),roster.map(student=>({id:student.id,title:student.name})),$(id).value);$('#open-monitor').hidden=!run;if(run)$('#open-monitor').href='room.html?'+new URLSearchParams({class:classId});const target=$('#live-students');target.replaceChildren();
  if(!run){$('#live-summary').textContent='아직 시작한 수업이 없습니다.';return;}
  $('#live-summary').textContent=run.lesson.title+' · '+(run.status==='ended'?'종료':run.frozen?'일시 정지':'진행 중')+' · 완료 '+run.completedRounds+'/'+run.totalRounds+'회 · '+(run.practice?'검수 전 연습':'검수 판본');
  for(const player of run.players){const tile=document.createElement('div');tile.className='student-tile';const title=document.createElement('strong');title.textContent=player.name+(player.help?' · 도움 요청':'');const line=document.createElement('span');const pair=run.pairs.find(p=>p.members.includes(player.id));const role=pair?.status==='complete'?'완료':pair?.members[pair.round%2]===player.id?'안내자':'이동자·제작자';line.textContent=(run.mode==='explore'?'자유 탐험 · '+player.locationName:role)+' · '+(player.online?'접속 중':'재접속 대기');tile.append(title,line);
   if(run.status==='running'){const gather=document.createElement('button');gather.textContent='이 학생 광장 이동';gather.addEventListener('click',safe(async()=>{await api.request('control',{method:'POST',data:{classId,runId:run.id,action:'teleport',studentId:player.id,x:0,z:0}});await live();}));tile.append(gather);if(player.help){const help=document.createElement('button');help.textContent='도움 확인';help.addEventListener('click',safe(async()=>{await api.request('control',{method:'POST',data:{classId,runId:run.id,action:'ack-help',studentId:player.id}});await live();}));tile.append(help);}}
   target.append(tile);
  }
 }
 async function enter(){await window.EduAssets.loadLibrary();const result=await api.request('me');if(result.actor.role!=='teacher')throw Error('교사 계정으로 입장해 주세요.');$('#teacher-name').textContent=result.actor.name;$('#auth-section').hidden=true;$('#studio').hidden=false;$('#logout').hidden=false;await refresh();fill();if(bootstrap.proxy)$('#practice').checked=false;}
 $('#auth-form').addEventListener('submit',safe(async event=>{event.preventDefault();const result=await api.request(register?'register':'login',{method:'POST',data:{username:$('#username').value.trim(),pass:$('#password').value,name:$('#teacher-display').value.trim(),invite:$('#invite-code').value.trim()},headers:register&&bootstrap.needsSetup?{'X-Setup-Token':$('#setup-code').value.trim()}: {}});$('#password').value='';await enter();notice('교사 작업실에 입장했습니다.');}));
 function toggleAuth(){register=!register;$('#register-fields').hidden=!register;$('#auth-submit').textContent=register?'새 교사 등록':'교사 입장';$('#switch-auth').textContent=register?'기존 계정으로 입장':'초대 코드로 새 계정 만들기';$('#setup-label').hidden=!bootstrap.needsSetup;$('#invite-label').hidden=bootstrap.needsSetup;}
 $('#switch-auth').addEventListener('click',toggleAuth);
 $('#logout').addEventListener('click',safe(async()=>{await api.request('logout',{method:'POST',data:{}});location.reload();}));
 document.querySelectorAll('[data-panel]').forEach(button=>button.addEventListener('click',()=>{document.querySelectorAll('.studio-panel').forEach(panel=>panel.hidden=panel.id!==button.dataset.panel);document.querySelectorAll('[data-panel]').forEach(other=>other.classList.toggle('selected',other===button));if(button.dataset.panel==='run-panel')live().catch(e=>notice(e.message,true));}));
 $('#invite-teacher').addEventListener('click',safe(async()=>{const invite=await api.request('invites',{method:'POST',data:{}});notice('교사 초대 코드 · 1시간 유효: '+invite.code);}));
 $('#load-lesson').addEventListener('click',safe(async()=>{if(!$('#library').value)return;record=await api.request('lessons/'+$('#library').value);draft=Lessons.clone(record.draft);fill();notice('최신 저장본을 불러왔습니다.');}));
 $('#new-lesson').addEventListener('click',safe(async()=>{draft=Lessons.defaultLesson($('#subject').value,Core.parseSeed($('#lesson-seed').value.trim()));record=null;fill();notice('새 수업 초안을 만들었습니다.');}));
 $('#lesson-seed').addEventListener('change',safe(async()=>{editor.changeSeed(Core.parseSeed($('#lesson-seed').value.trim()));}));
 $('#save-lesson').addEventListener('click',safe(save));
 $('#publish-lesson').addEventListener('click',safe(async()=>{await save();record=await api.request('lessons/'+record.id+'/publish',{method:'POST',data:{expectedVersion:record.version}});draft=Lessons.clone(record.draft);fill();await refresh();notice('변하지 않는 수업 판본을 저장했습니다.');}));
 $('#export-lesson').addEventListener('click',safe(async()=>api.download('eduworld-lesson.json',readDraft())));
 $('#import-lesson').addEventListener('change',safe(async event=>{const file=event.target.files[0];if(!file)return;if(file.size>64000)throw Error('수업 파일은 64KB 이하로 준비해 주세요.');draft=Lessons.validateDraft(JSON.parse(await file.text()));record=null;fill();event.target.value='';notice('수업 파일을 불러왔습니다. 초안 저장으로 내 자료실에 보관하세요.');}));
 $('#class-form').addEventListener('submit',safe(async event=>{event.preventDefault();const row=await api.request('classes',{method:'POST',data:{title:$('#class-title').value,names:$('#roster').value.split(/\r?\n/).map(s=>s.trim()).filter(Boolean)}});await refresh();$('#class-list').value=row.id;$('#run-class').value=row.id;showCodes();notice('학급을 만들었습니다.');}));
 $('#show-codes').addEventListener('click',showCodes);$('#run-lesson').addEventListener('change',revisions);
 $('#start-run').addEventListener('click',safe(async()=>{await api.request('start',{method:'POST',data:{classId:$('#run-class').value,lessonId:$('#run-lesson').value,revisionId:$('#run-revision').value||null,practice:$('#practice').checked,mode:$('#run-mode')?.value||'lesson'}});await live();notice('수업을 시작했습니다. 학생은 각자 입장 코드로 들어오면 됩니다.');}));
 document.querySelectorAll('[data-control]').forEach(button=>button.addEventListener('click',safe(async()=>{if(!runState?.run)throw Error('진행 중인 수업을 선택해 주세요.');await api.request('control',{method:'POST',data:{classId:runState.class.id,runId:runState.run.id,action:button.dataset.control}});await live();})));
 $('#assign-pair').addEventListener('click',safe(async()=>{if(!runState?.run)throw Error('진행 중인 수업을 선택해 주세요.');await api.request('control',{method:'POST',data:{classId:runState.class.id,runId:runState.run.id,action:'assign-pair',studentId:$('#pair-first').value,partnerId:$('#pair-second').value}});await live();notice('대기·완료 학생으로 새 짝을 배정했습니다.');}));
 $('#refresh-run').addEventListener('click',safe(live));$('#run-class').addEventListener('change',safe(live));
 $('#export-results').addEventListener('click',()=>{if(runState?.run)api.download('eduworld-results.json',{class:runState.class,title:runState.run.lesson.title,runId:runState.run.id,results:runState.run.results,practice:runState.run.practice});});
 setInterval(()=>{if(!$('#run-panel').hidden&&!document.hidden)live().catch(()=>{});},1500);
 (async()=>{bootstrap=await api.request('bootstrap');const fragment=new URLSearchParams(location.hash.slice(1));if(fragment.has('setup')){$('#setup-code').value=fragment.get('setup');history.replaceState(null,'',location.pathname+location.search);}
  try{await enter();}catch{if(bootstrap.proxy)throw Error('Thinkgrow의 교사 입장 경로를 이용해 주세요.');if(bootstrap.needsSetup){toggleAuth();$('#auth-title').textContent='첫 교사 계정 만들기';$('#auth-note').textContent='서버를 실행한 화면의 처음 등록 링크를 이용하세요.';}}
 })().catch(error=>notice(error.message,true));
})();
