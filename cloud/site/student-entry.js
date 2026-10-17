'use strict';
(()=>{
 let token=new URLSearchParams(location.hash.slice(1)).get('token');
 history.replaceState(null,'',location.pathname+location.search);
 const form=document.getElementById('student-login'),message=document.getElementById('message');
 if(!token){message.textContent='유효한 개인 입장 QR이 없습니다. 선생님에게 본인 QR을 다시 요청하세요.';return;}
 form.hidden=false;
 form.addEventListener('submit',async event=>{
  event.preventDefault();const button=form.querySelector('button');button.disabled=true;
  try{
   const payload=Object.fromEntries(new FormData(form));payload.token=token;
   const response=await fetch('/api/essay/lesson-login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload),cache:'no-store'}),result=await response.json();
   if(!response.ok)throw Error(result.error||'학생 입장을 완료하지 못했습니다.');
   token=null;form.elements.password.value='';location.replace('/학생용_프로그램/essay.html');
  }catch(error){message.textContent=error.message;button.disabled=false;}
 });
})();
