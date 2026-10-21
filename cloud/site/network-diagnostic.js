'use strict';
(()=>{
 const message=document.getElementById('network-diagnostic-message');
 const joinButton=document.getElementById('network-diagnostic-join');
 const device=document.getElementById('network-diagnostic-device');
 const params=new URLSearchParams(location.hash.slice(1));
 const runId=params.get('run')||'',joinToken=params.get('token')||'';
 history.replaceState(null,'',location.pathname+location.search);
 const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
 async function request(path,body){
  const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),8000),started=performance.now();
  try{
   const response=await fetch(path,{method:body?'POST':'GET',cache:'no-store',credentials:'omit',signal:controller.signal,
    ...(body?{headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{})});
   const raw=await response.arrayBuffer(),elapsed=Math.max(0,performance.now()-started);
   if(!response.ok)throw Error('HTTP '+response.status);
   return {ok:true,ms:elapsed,bytes:raw.byteLength};
  }finally{clearTimeout(timeout);}
 }
 joinButton.addEventListener('click',async()=>{
  joinButton.disabled=true;
  try{
   if(!runId||!tokenValid(joinToken))throw Error('참여 QR이 올바르지 않거나 만료되었습니다. 선생님에게 새 QR을 요청하세요.');
   const response=await fetch('/api/essay/network-test-join',{method:'POST',cache:'no-store',credentials:'omit',
    headers:{'Content-Type':'application/json'},body:JSON.stringify({run_id:runId,join_token:joinToken,device_type:device.value})});
   const data=await response.json();if(!response.ok)throw Error(data.error||'점검에 참여할 수 없습니다.');
   joinButton.hidden=true;device.disabled=true;
   const participant={run_id:data.run_id,participant_id:data.participant_id,participant_token:data.participant_token};
   const deadline=performance.now()+Math.max(0,data.start_in_seconds)*1000;let countdown;
   const tick=()=>{
    const left=Math.max(0,Math.ceil((deadline-performance.now())/1000));
    message.textContent=left?`참여 완료. ${left}초 후 연결 점검을 시작합니다.`:'연결 점검을 시작합니다.';
    if(!left){clearInterval(countdown);run(participant).catch(showError);}
   };tick();countdown=setInterval(tick,250);
  }catch(error){showError(error);joinButton.disabled=false;}
 });
 function tokenValid(value){return typeof value==='string'&&value.length>=32;}
 function showError(error){message.textContent=error.message||'연결 점검에 실패했습니다. 선생님에게 알리고 새 QR을 요청하세요.';}
 async function run(participant){
  message.textContent='실제 학교망 연결을 확인하고 있습니다. 화면을 닫지 마세요.';
  const results={health:{count:3,failures:0,samples_ms:[]},ready:{count:3,failures:0,samples_ms:[]},api:{count:3,failures:0,samples_ms:[]}};
  const probes={health:()=>request('/health'),ready:()=>request('/ready'),api:()=>request('/api/essay/network-test-ping',participant)};
  for(let round=0;round<3;round++){
   await Promise.all(Object.entries(probes).map(async([name,probe])=>{
    try{const result=await probe();results[name].samples_ms.push(Math.round(result.ms*10)/10);}
    catch{results[name].failures++;results[name].samples_ms.push(8000);}
   }));
   if(round<2)await delay(300);
  }
  const response=await fetch('/api/essay/network-test-report',{method:'POST',cache:'no-store',credentials:'omit',
   headers:{'Content-Type':'application/json'},body:JSON.stringify({...participant,results})});
  const saved=await response.json();if(!response.ok)throw Error(saved.error||'시험 결과를 저장하지 못했습니다.');
  const failures=Object.values(results).reduce((sum,item)=>sum+item.failures,0);
  message.textContent=failures===0?'점검 결과를 선생님에게 전달했습니다. 이 화면을 닫아도 됩니다.':'일부 연결이 실패했습니다. 결과를 전달했습니다. 학교 Wi-Fi 상태를 선생님과 확인하세요.';
 }
})();
