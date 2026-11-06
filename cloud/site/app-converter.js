"use strict";
(() => {
  const $ = id => document.getElementById(id), dialog = $("converter-dialog");
  if (!dialog) return;
  const names = {queued:"변환 대기",awaiting_build:"빌드 대기",ready:"미리보기·독립 검토 대기",approved:"게시 승인됨",needs_attention:"확인 필요"};
  let selected=null, busy=false;
  const notice = text => {$("converter-notice").textContent=text;};
  async function api(action, data) {
    const response=await fetch("/api/class-materials/converter/"+action,{credentials:"same-origin",...(data?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)}:{})});
    const result=await response.json();if(!response.ok)throw Error(result.error||"요청을 완료하지 못했습니다.");return result;
  }
  async function task(action){if(busy)return;busy=true;$("converter-submit").disabled=true;$("converter-approve").disabled=true;try{await action();}catch(e){notice(e.message);}finally{busy=false;$("converter-submit").disabled=false;$("converter-approve").disabled=!selected;}}
  function fields(){const kind=$("converter-kind").value;for(const [id,show] of [["file",kind==="zip"],["url",kind!=="zip"],["ref",kind==="git"],["mode",kind==="url"]])$("converter-"+id+"-wrap").hidden=!show;}
  $("converter-kind").onchange=fields;fields();
  async function list(){
    const [mine,pending]=await Promise.all([api("mine"),api("pending")]);const root=$("converter-jobs");root.replaceChildren();
    for(const [title,jobs,review] of [["내 변환 작업",mine.jobs,false],["독립 검토 대기",pending.jobs,true]]){
      const heading=document.createElement("h3");heading.textContent=title;root.append(heading);
      if(!jobs.length){const p=document.createElement("p");p.textContent="작업이 없습니다.";root.append(p);}
      for(const job of jobs){const row=document.createElement("div"),label=document.createElement("p");label.textContent=job.title+" · "+(names[job.status]||job.status)+(job.error_message?" · "+job.error_message:"");row.append(label);
        if(["ready","approved"].includes(job.status)){const button=document.createElement("button");button.className="pill pill-ghost";button.textContent="미리보기";button.onclick=()=>task(async()=>{const result=await api("preview",{id:job.id});selected=review?job.id:null;$("converter-preview").hidden=false;$("converter-frame").srcdoc=result.preview_html;$("converter-manifest").textContent=result.manifest.name+" · "+result.manifest.version+" · "+(result.manifest.network==="offline"?"오프라인 실행":"온라인 전용");$("converter-approve").hidden=!review;notice(review?"실행·내용·배포 권한을 확인한 뒤 승인해 주세요.":"다른 교사의 독립 승인이 필요합니다.");});row.append(button);}
        if(job.status==="needs_attention"&&!review){const retry=document.createElement("button");retry.className="pill pill-ghost";retry.textContent="설정 확인 후 다시 요청";retry.onclick=()=>task(async()=>{await api("retry",{id:job.id,hosted_url:$("converter-hosted").value});notice("다시 변환을 요청했습니다.");await list();});row.append(retry);}
        root.append(row);}
    }
  }
  $("open-converter").onclick=()=>{dialog.showModal();task(list);};
  $("converter-close").onclick=()=>dialog.close();dialog.addEventListener("close",()=>{$("converter-frame").removeAttribute("srcdoc");selected=null;});
  $("converter-refresh").onclick=()=>task(list);
  $("converter-form").onsubmit=event=>{event.preventDefault();task(async()=>{
    const kind=$("converter-kind").value,data={kind,title:$("converter-name").value,rights_confirmed:$("converter-rights").checked,url:$("converter-url").value,ref:$("converter-ref").value,url_mode:$("converter-mode").value,hosting:$("converter-hosting").value,hosted_url:$("converter-hosted").value};
    if(kind==="zip"){const file=$("converter-file").files[0];if(!file||file.size>32*1024*1024)throw Error("32 MB 이하의 ZIP 파일을 선택해 주세요.");const bytes=new Uint8Array(await file.arrayBuffer());let raw="";for(let i=0;i<bytes.length;i+=32768)raw+=String.fromCharCode(...bytes.subarray(i,i+32768));data.zip_base64=btoa(raw);}
    await api("create",data);notice("변환을 요청했습니다. 작업 목록에서 진행 상태를 확인하세요.");await list();
  });};
  $("converter-approve").onclick=()=>task(async()=>{if(!selected)return;if(!await marketConfirm("미리보기와 내용·출처 검토를 완료했으며 이 결과의 게시를 승인할까요?",{okLabel:"게시 승인"}))return;await api("approve",{id:selected});selected=null;$("converter-preview").hidden=true;notice("수업 자료에 게시했습니다.");await list();});
})();
