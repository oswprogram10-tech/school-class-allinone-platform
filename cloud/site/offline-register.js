"use strict";
const $ = id => document.getElementById(id);
const roles={teacher:{app:"com.thinkgrow.offline.teacher",role:"teacher",session:"/api/essay/session",login:"/교사용_프로그램/essay.html"},student:{app:"com.thinkgrow.offline.student",role:"student",session:"/api/essay/session",login:"/학생용_프로그램/essay.html"},parent:{app:"com.thinkgrow.offline.parent",role:"guardian",session:"/api/essay/guardian/session",login:"/guardian.html"}};
let selectedAssignments=[];
let enabled=false,busy=false,actor=null,generation=0,expiresAt=0,timer;
function message(text){$("status").textContent=text;}
function clearCode(){clearInterval(timer);$("registration-code").value="";$("registration-code").type="password";$("code-panel").hidden=true;$("reveal").textContent="코드 보기";$("reveal").setAttribute("aria-pressed","false");expiresAt=0;}
function availability(){$("issue").disabled=busy||!enabled||actor?.role!==roles[$("role").value].role;$("role").disabled=busy;}
const errorMessages={
 RATE_LIMITED:"잠시 기다린 뒤 새 등록 코드를 요청해 주세요.",
 AUTH_REQUIRED:"온라인 계정으로 다시 로그인해 주세요.",
 OFFLINE_CLASS_NOT_READY:"고른 수업 중 학교에 연결되지 않은 학급의 수업이 있습니다. 학교 관리자에게 학급을 학교에 연결해 달라고 요청하거나, 수업 선택을 빼고 기기만 등록하세요.",
 ACCESS_DENIED:"설치한 앱 종류와 온라인 계정의 역할이 맞지 않습니다. 위에서 앱 종류를 다시 고르거나, 그 역할의 계정으로 로그인해 주세요.",
 ACCOUNT_INACTIVE:"이 계정은 지금 기기를 등록할 수 없습니다. 다시 로그인해도 같으면 학교 관리자에게 계정 상태를 문의해 주세요.",
 CLASS_ACCESS_DENIED:"고른 수업 중 지금 이 계정에 배정되지 않은 수업이 있습니다. 이 페이지를 새로 열어 수업을 다시 골라 주세요.",
 MIGRATION_REVIEW_REQUIRED:"고른 수업 중 선생님이 옮겨 온 자료를 아직 확인하지 않은 수업이 있습니다. 선생님께 확인을 부탁하거나, 그 수업을 빼고 등록해 주세요."
};
async function response(url,options={}){const r=await fetch(url,{credentials:"same-origin",cache:"no-store",redirect:"error",...options});let data;try{data=await r.json();}catch{throw Error("등록 서비스에 연결하지 못했습니다.");}if(!r.ok)throw Error(Object.hasOwn(errorMessages,data?.code)?errorMessages[data.code]:"기기 등록 서비스를 아직 이용할 수 없습니다.");return data;}
async function loadAssignments(current){
 $("assignments-list").replaceChildren();selectedAssignments=[];$("assignments-panel").hidden=$("role").value!=="student"||actor?.role!=="student";
 if($("assignments-panel").hidden)return;
 $("assignments-state").textContent="수업을 확인하고 있습니다.";
 try{const data=await response("/api/offline/v1/devices/assignments");if(current!==generation)return;if(!Array.isArray(data.assignments)||data.assignments.length>128)throw Error();
  for(const row of data.assignments){if(typeof row.id!=="string"||typeof row.problem_title!=="string"||typeof row.class_name!=="string")throw Error();const label=document.createElement("label"),input=document.createElement("input"),text=document.createElement("span");input.type="checkbox";input.value=row.id;text.textContent=(row.class_name?row.class_name+" · ":"")+row.problem_title;input.addEventListener("change",()=>{const ids=[...$("assignments-list").querySelectorAll("input:checked")].map(i=>i.value);if(ids.length>16){input.checked=false;$("assignments-state").textContent="한 번에 최대 16개 수업을 선택하세요.";return;}selectedAssignments=ids;clearCode();$("assignments-state").textContent=ids.length+"개 수업 선택";});label.append(input,text);$("assignments-list").append(label);}
  $("assignments-state").textContent=data.assignments.length?"인터넷 없이 작성할 수업을 선택하세요.":"현재 준비할 수 있는 수업이 없습니다.";
 }catch{if(current===generation)$("assignments-state").textContent="수업 목록을 읽지 못했습니다. 연결 후 다시 열어 주세요. 수업 선택 없이 기기만 등록할 수도 있습니다.";}
}
async function refresh(){const current=++generation;actor=null;selectedAssignments=[];$("assignments-panel").hidden=true;$("assignments-list").replaceChildren();clearCode();availability();const role=roles[$("role").value];$("login-link").href=role.login;try{const profile=await response(role.session);if(current!==generation)return;actor=profile;$("account-state").textContent=actor.role===role.role?"이 계정으로 기기를 등록할 수 있습니다.":"설치한 앱과 온라인 계정 역할이 다릅니다. 해당 역할로 로그인해 주세요.";}catch{if(current!==generation)return;$("account-state").textContent="먼저 해당 역할의 온라인 계정으로 로그인하세요. 로그인 후 이 페이지를 새로 열어 주세요.";}await loadAssignments(current);availability();}
$("role").addEventListener("change",refresh);
$("registration-form").addEventListener("submit",async event=>{event.preventDefault();if($("issue").disabled)return;busy=true;availability();clearCode();try{const result=await response("/api/offline/v1/devices/code",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({app_id:roles[$("role").value].app,assignment_ids:selectedAssignments})});if(result.app_id!==roles[$("role").value].app||typeof result.registration_code!=="string"||!/^[A-Za-z0-9_-]{43}$/.test(result.registration_code)||!Number.isSafeInteger(result.expires_ms)||result.expires_ms<=Date.now())throw Error("등록 응답을 확인하지 못했습니다. 기기 시간을 확인해 주세요.");$("registration-code").value=result.registration_code;expiresAt=result.expires_ms;$("code-panel").hidden=false;$("expires").textContent="유효 시간: "+new Intl.DateTimeFormat("ko-KR",{timeZone:"Asia/Seoul",hour:"numeric",minute:"2-digit"}).format(expiresAt)+"까지";message("등록 코드를 설치한 앱에 입력하세요.");timer=setInterval(()=>{if(Date.now()>=expiresAt){clearCode();message("등록 코드가 만료되었습니다. 새 코드를 받아 주세요.");}},1000);}catch(error){clearCode();message(error.message);}finally{busy=false;availability();}});
$("copy").addEventListener("click",async()=>{try{if(!expiresAt||Date.now()>=expiresAt){clearCode();return;}await navigator.clipboard.writeText($("registration-code").value);message("코드를 복사했습니다. 설치한 앱에 붙여넣어 주세요.");}catch{message("복사하지 못했습니다. 코드 보기를 눌러 직접 복사해 주세요.");}});
$("reveal").addEventListener("click",()=>{const show=$("registration-code").type==="password";$("registration-code").type=show?"text":"password";$("reveal").textContent=show?"코드 숨기기":"코드 보기";$("reveal").setAttribute("aria-pressed",String(show));});
window.addEventListener("pagehide",clearCode);
(async()=>{const role=new URLSearchParams(location.search).get("role");if(Object.hasOwn(roles,role))$("role").value=role;try{const info=await response("/api/offline/v1/devices/capabilities");enabled=info.protocol===1&&info.registration_enabled===true;message(enabled?"온라인 계정으로 로그인한 뒤 등록 코드를 받으세요.":"기기 등록을 준비하고 있습니다. 정식판 배포 후 이용할 수 있습니다.");}catch{message("기기 등록을 준비하고 있습니다. 정식판 배포 후 이용할 수 있습니다.");}await refresh();})();
