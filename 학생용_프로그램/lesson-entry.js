'use strict';
let entryToken=new URLSearchParams(location.hash.slice(1)).get('token');
history.replaceState(null,'',location.pathname);
const enter=document.getElementById('enter'),message=document.getElementById('message');
if(!entryToken){enter.disabled=true;message.textContent='입장 카드를 다시 확인하거나 학생 ID로 로그인하세요.';}
enter.onclick=async()=>{
  enter.disabled=true;
  try{
    const response=await fetch('/api/essay/lesson-login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token:entryToken}),cache:'no-store'}),result=await response.json();
    if(!response.ok)throw Error(result.error||'입장하지 못했습니다.');
    entryToken=null;location.replace('essay.html');
  }catch(error){message.textContent=error.message;enter.disabled=false;}
};
