'use strict';
const dom=(tag,text)=>{const n=document.createElement(tag);if(text)n.textContent=text;return n;};
const notice=text=>document.getElementById('notice').textContent=text;
const button=(text,fn)=>{const b=dom('button',text);b.type='button';b.onclick=()=>Promise.resolve().then(fn).catch(e=>notice(e.message));return b;};
const input=(parent,text,name,type='text')=>{const label=dom('label',text),n=document.createElement(type==='textarea'?'textarea':'input');if(type!=='textarea')n.type=type;n.name=name;label.append(n);parent.append(label);return n;};
async function api(path,payload){const r=await fetch(path,payload===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});const d=await r.json();if(!r.ok){const e=Error(d.error||'요청 실패');e.status=r.status;throw e;}return d;}
(async()=>{
 let user=null;try{user=await api('/api/essay/session');}catch{}
 const controls=document.getElementById('controls'),view=document.getElementById('poll');
 const entry=new URLSearchParams(location.hash.slice(1));
 let classId=entry.get('class_id')||'',code=entry.get('code')||'',poll=null,submitted=false;
 if(location.hash)history.replaceState(null,'',location.pathname+location.search);
 async function render(data){
  poll=data;view.replaceChildren(dom('h2',data.title),dom('p',data.description||''));
  if(user?.role==='teacher'){
   view.append(dom('p','참여 코드: '+data.join_code+' · '+(data.status==='open'?'투표 중':'종료')));
   const url=new URL('/vote.html',location.origin);url.hash=new URLSearchParams({class_id:classId,code:data.join_code}).toString();
   const share=dom('a','학생 참여 QR 링크');share.href=url.href;view.append(share);
   const qr=dom('div');view.append(qr);new QRCode(qr,{text:url.href,width:150,height:150});
  }
  const choices=[];
  for(const option of data.options){
   const label=dom('label',option.text+(option.votes===null?'':' · '+option.votes+'표'));
   if(user?.role!=='teacher'){const check=dom('input');check.type=data.allow_multiple?'checkbox':'radio';check.name='choice';check.value=option.id;label.prepend(check);choices.push(check);}
   view.append(label);
  }
  if(user?.role==='teacher'){
   const control=async(action,extra={})=>{await api('/api/vote/'+action,{class_id:classId,poll_id:data.id,...extra});await refresh();};
   view.append(button('결과 공개 전환',()=>control('toggle-results',{show_results:!data.show_results})),button('투표 종료',()=>control('close')),button('다시 열기',()=>control('reopen')),button('참여 코드 바꾸기',()=>control('refresh-code')),
    button('룰렛 돌리기',async()=>{const r=await api('/api/vote/roulette-spin',{class_id:classId,poll_id:data.id});notice('룰렛 결과: '+r.winner.text);}));
  }else if(data.status==='open'&&!submitted)view.append(button('선택한 내용 투표하기',async()=>{
   const key='thinkgrow-vote-'+data.id;let token=localStorage.getItem(key);if(!token){token=crypto.randomUUID();localStorage.setItem(key,token);}
   await api('/api/vote/submit',{class_id:classId,poll_id:data.id,join_code:code,token,selected_option_ids:choices.filter(c=>c.checked).map(c=>c.value)});submitted=true;notice('투표를 제출했습니다.');await refresh();
  }));
 }
 async function refresh(){
  if(user?.role==='teacher'){
   try{await render(await api('/api/vote/poll?class_id='+encodeURIComponent(classId)));}
   catch(e){if(e.status===404)view.replaceChildren(dom('p','이 학급에 아직 투표가 없습니다.'));else throw e;}
  }else if(classId&&code)await render((await api('/api/vote/verify-code',{class_id:classId,code})).poll);
 }
 if(user?.role==='teacher'){
  controls.append(dom('h2','투표 만들기'));const select=dom('select');select.setAttribute('aria-label','학급');const classes=await api('/api/essay/classes');
  for(const cls of classes){const option=dom('option',cls.name);option.value=cls.id;select.append(option);}
  classId=classes[0]?.id||'';select.onchange=()=>{classId=select.value;refresh().catch(e=>notice(e.message));};controls.append(select);
  const title=input(controls,'투표 제목','title'),description=input(controls,'설명','description'),options=input(controls,'선택지 (한 줄에 하나, 2~20개)','options','textarea'),multiple=input(controls,'여러 개 선택 허용','multiple','checkbox');
  controls.append(button('새 투표 열기',async()=>{await api('/api/vote/create',{class_id:classId,title:title.value,description:description.value,options:options.value.split('\n').map(s=>s.trim()).filter(Boolean),allow_multiple:multiple.checked});await refresh();}));
  if(classId)await refresh();
 }else if(classId&&code){
  controls.append(dom('h2','익명 투표 참여'),dom('p','이 투표는 익명으로 처리됩니다. 이름이나 학생 ID를 보내지 않습니다. 중복 제출 방지를 위해 이 기기에 무작위 표식을 보관합니다.'));
  await refresh();
 }else{
  controls.append(dom('h2','교사가 안내한 QR로 참여'),dom('p','투표 내용은 교사가 발급한 참여 QR을 스캔한 뒤에만 표시됩니다. 투표는 익명으로 처리되며 로그인하지 않습니다.'));
  const link=dom('a','교사 로그인');link.href='/교사용_프로그램/essay.html';controls.append(link);
 }
 let busy=false;setInterval(async()=>{if(document.hidden||busy||!poll||(user?.role!=='teacher'&&!code))return;busy=true;try{await refresh();}catch(e){notice(e.message);}finally{busy=false;}},10000);
})().catch(e=>notice(e.message));
