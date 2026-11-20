'use strict';
// Teacher preferences are account-scoped; readiness is explicitly self-reported.
let teacherSetup=null;
// setupPolicyLabels lives in essay-extra.js, which both the teacher and student bundles load.
async function onboardingView(parent) {
  teacherSetup=await api('teacher-setup');const savedSetup=teacherSetup,doc=savedSetup.document;
  const box=card(parent,savedSetup.completed?'내 운영 설정':'처음 사용하기 · 교사 개인 운영 설정');
  empty(box,'설정은 로그인한 교사 계정에만 저장됩니다. 설정 완료는 실물 기기·학교망 시험 통과나 학교 승인 완료가 아닙니다. 다른 교사의 설정·학생 기록은 바꾸지 않습니다.');
  const stepNames=['학교·기기','개인정보','AI·마무리'];
  const steps=el('ol',null,{className:'setup-steps'});
  const stepItems=stepNames.map((name,index)=>{
    const item=el('li');
    item.append(el('span',String(index+1),{className:'setup-step-number'}),el('span',name,{className:'setup-step-name'}));
    steps.append(item);
    return item;
  });
  box.append(steps);
  const pages=[el('section'),el('section'),el('section')],progress=el('p',null,{role:'status',className:'setup-progress-text'}),controls=el('div',null,{className:'actions setup-controls'});box.append(progress);
  pages.forEach(p=>box.append(p));let step=0;const school=field(pages[0],'학교 표시 이름 (선택)','setupSchool',doc.school);
  // Device and school-network notes are optional: one folded block, open when something was already recorded.
  const optional=el('details',null,{className:'setup-optional'});optional.open=doc.device_test.status!=='not_tested'||doc.network.status!=='not_tested';
  optional.append(el('summary','기기·학교망 확인 기록 (선택)'));pages[0].append(optional);
  const devices={};[['pc','교사/학생 PC'],['phone','스마트폰'],['chromebook','크롬북'],['tablet','태블릿']].forEach(([key,label])=>{devices[key]=field(optional,label+' 수','device_'+key,doc.devices[key],'number');devices[key].min=0;devices[key].max=100;devices[key].step=1;});
  function testFields(parent,title,prefix,saved){
    const section=card(parent,title),state=field(section,'교사가 직접 확인한 상태',prefix+'Status','','select');
    [['not_tested','아직 시험하지 않음'],['passed','직접 확인함 (자가 보고)'],['needs_attention','문제가 있어 보완 필요']].forEach(([v,t])=>option(state,v,t));state.value=saved.status;
    const day=field(section,'실제 시험일',prefix+'Date',saved.date,'date'),notes=field(section,'시험 기기·브라우저·방법·결과',prefix+'Notes',saved.notes,'textarea');
    empty(section,'시험한 상태로 기록할 때는 날짜와 확인 내용을 함께 입력하세요. 앱이 시험 사실을 자동 인증하지 않습니다.');return {state,day,notes};
  }
  const physical=testFields(optional,'실물 기기 화면·입력 확인','physical',doc.device_test);
  const network=testFields(optional,'학교망 접속 확인','network',doc.network);
  const networkName=field(optional,'학교 Wi-Fi 표시 이름 (예: 교실 Wi-Fi)','networkName',doc.network.name),networkCount=field(optional,'학교망 시험에 실제 사용한 기기 수','networkCount',doc.network.tested_devices,'number');networkCount.min=0;networkCount.max=100;networkCount.step=1;
  if(typeof cloudNetworkDiagnosticsPanel==='function')await cloudNetworkDiagnosticsPanel(optional,result=>{
    network.state.value=result.status;network.day.value=result.date;network.notes.value=result.notes;
    networkCount.value=String(result.tested_devices);dirty=true;
  },networkName);
  empty(optional,'35명 동시 접속 기준은 별도입니다. PC·폰 2대로 확인한 것을 35대 시험으로 표시하지 않습니다. 주소·비밀번호·인증서 키는 입력하지 마세요.');
  // The login-time target has no screen any more; the saved value is sent back unchanged (server accepts 0.5 to 30).
  const loginTarget=Number(doc.login_target_seconds)>0?Number(doc.login_target_seconds):3;
  pages[1].append(el('h3','2. 내 학급 개인정보 처리 설정'));const policyFields={};setupPolicyLabels.forEach(([key,label])=>policyFields[key]=field(pages[1],label,key,savedSetup.policy[key]||'','textarea'));
  const policyApproved=field(pages[1],'입력한 정책과 학교에서 필요한 확인·승인 절차를 확인했습니다.','setupPolicyApproved','','checkbox');policyApproved.checked=savedSetup.policy.approved===true;
  policyFields.ai_review=field(pages[1],'외부 AI 계약·보관·전송 범위 확인 기록','ai_review',savedSetup.policy.ai_review||'','textarea');
  const external=field(pages[1],'학교에서 실제 답안의 외부 AI 제공자 전송에 필요한 승인을 확인했습니다.','setupExternalAI','','checkbox');external.checked=savedSetup.policy.external_ai_approved===true;
  helpNote(pages[1],'보유 기간은 앱이 대신 정하지 않습니다. 모르는 항목은 비워 두고 미확정으로 저장할 수 있습니다.','개인 입력은 학교의 필요한 승인을 대신하지 않습니다. 미확정으로 되돌리면 외부 전송 승인도 해제됩니다. 외부 전송에는 정책 확인·검토 기록·별도 체크가 필요하며 영구 삭제는 실행하지 않습니다.');
  pages[2].append(el('h3','3. AI 연결과 마무리'));
  // Online: the key lives in Settings > AI connection status only, so this page shows a status line and never sends ai_account.
  let account=null,provider=null,keyInput=null,model=null,aiEnabled=null,remove=null;
  if(!isCloudMode()){
    pages[2].append(el('h4','내 AI 계정 (선택)'));account=await api('ai-settings');
    const providers=Array.isArray(account.providers)&&account.providers.length?account.providers:[{provider_id:'openai',name:'OpenAI',default_model:account.model||'gpt-4o-mini',model:account.model||'gpt-4o-mini',has_key:account.has_key===true}];
    provider=field(pages[2],'AI 제공자','aiProvider',account.provider_id||'openai','select');
    providers.forEach(p=>option(provider,p.provider_id,p.name+(p.has_key?' · 키 등록됨':' · 키 없음')));
    const activeProvider=()=>providers.find(p=>p.provider_id===provider.value);
    keyInput=field(pages[2],'선택한 제공자의 AI 연결 키 (새 입력/교체, 빈칸은 기존 키 유지)','aiProviderKey','','password');keyInput.autocomplete='new-password';keyInput.spellcheck=false;keyInput.maxLength=500;
    const safeEntry=location.protocol==='https:'||['localhost','127.0.0.1','[::1]'].includes(location.hostname);keyInput.disabled=!safeEntry;
    model=field(pages[2],'내 계정에서 사용할 모델 이름','aiProviderModel',account.model||activeProvider()?.default_model||'');model.maxLength=120;
    aiEnabled=field(pages[2],'이 제공자를 AI 제안에 사용','aiProviderEnabled','','checkbox');aiEnabled.checked=account.account_enabled;
    remove=field(pages[2],'선택한 제공자의 저장된 AI 연결 키 제거 (사용도 끄고 저장)','removeProviderKey','','checkbox');
    provider.onchange=()=>{const selected=activeProvider();model.value=selected?.model||selected?.default_model||'';keyInput.value='';remove.checked=false;aiEnabled.checked=!!selected?.has_key;};
    remove.onchange=()=>{if(remove.checked)aiEnabled.checked=false;};
    empty(pages[2],activeProvider()?.has_key?'선택한 제공자의 키가 이 교사 계정에 암호화되어 있습니다. 기존 키 원문은 다시 표시하지 않습니다.':'선택한 제공자의 키가 없습니다. 지금 입력하지 않고 나중에 설정할 수 있습니다.');
    helpNote(pages[2],'키는 로그인한 교사 계정에 연결해 서버에서 암호화하고, 실제 요청은 서버가 본인 키로 수행합니다.','브라우저 저장소에 보관하지 않습니다. 빈칸은 기존 키 유지입니다. 저장 시 유료 연결 시험을 하지 않으며 키/모델의 실제 유효성은 미검증입니다.');
    if(!safeEntry)empty(pages[2],'AI 연결 키 입력은 안전한 연결(HTTPS)에서만 가능합니다.');
    if(!account.server_allowed)empty(pages[2],'서버 전체 AI 차단 설정이 켜져 있습니다. 개인 키를 저장해도 실제 호출은 허용되지 않습니다.');
    empty(pages[2],'실제 호출 비용은 선택한 OpenAI·Claude·Gemini 계정에 발생합니다. 키·모델·사용 체크·외부 전송 승인·매 요청 미리보기가 모두 필요합니다. 키가 없다면 AI 없이 직접 채점할 수 있습니다.');
  }else{
    const line=el('p','AI 연결 상태를 확인하는 중입니다.',{role:'status'});pages[2].append(line);
    try{
      const ai=await api('ai-settings'),rows=Array.isArray(ai.providers)?ai.providers:[],found=rows.find(p=>p.provider_id===ai.provider_id);
      line.textContent=ai.has_key===true||ai.configured===true?'AI 연결됨 · '+(found?found.name:ai.provider_id||'제공자 확인 필요'):'AI는 아직 연결하지 않았습니다.';
    }catch(error){line.textContent='AI 연결 상태를 확인하지 못했습니다.';}
    empty(pages[2],'AI 연결 키는 설정 → AI·개인정보 → AI 연결 상태에서 넣고 바꿉니다. 지금 하지 않아도 됩니다.');
  }
  const acknowledge=field(pages[2],'설정 저장과 실제 시험·학교 승인은 다르며, 미확인 사항이 남을 수 있음을 확인했습니다.','setupAcknowledged','','checkbox');acknowledge.checked=doc.acknowledged;
  function payload(complete){const body={revision:savedSetup.revision,complete,document:{school:school.value,devices:Object.fromEntries(Object.entries(devices).map(([k,v])=>[k,Number(v.value)])),device_test:{status:physical.state.value,date:physical.day.value,notes:physical.notes.value},network:{name:networkName.value,status:network.state.value,date:network.day.value,notes:network.notes.value,tested_devices:Number(networkCount.value)},login_target_seconds:loginTarget,acknowledged:acknowledge.checked},policy:{...Object.fromEntries(Object.entries(policyFields).map(([k,v])=>[k,v.value])),approved:policyApproved.checked,external_ai_approved:external.checked}};
    if(account)body.ai_account={revision:account.revision,provider_id:provider.value,api_key:keyInput.value,model:model.value,enabled:aiEnabled.checked,remove_key:remove.checked};return body;}
  async function save(complete){teacherSetup=await api('teacher-setup-save',payload(complete));if(keyInput)keyInput.value='';beforeNavigate=async()=>{};await render('dashboard');notice(complete?'개인 운영 설정을 저장했습니다. 미시험·정책 미확정 상태는 그대로 표시됩니다.':'입력한 설정을 임시 저장했습니다. 대시보드의 \'설정 이어서 하기\'에서 이어서 설정할 수 있습니다.');}
  const prev=button('이전 단계',()=>{step--;draw();},true),next=button('다음 단계',()=>{step++;draw();}),finish=button('설정 저장 후 시작',()=>save(true));
  const draft=button('임시 저장하고 나중에 설정',()=>save(false),true);add(controls,prev,next,finish,draft);box.append(controls);
  let dirty=false;pages.forEach(p=>{p.addEventListener('input',()=>dirty=true);p.addEventListener('change',()=>dirty=true);});beforeNavigate=async()=>{if(dirty&&!await appConfirm('아직 저장하지 않은 설정이 있습니다. 저장하지 않고 이동할까요?',{okLabel:'저장 없이 이동',danger:true}))throw Error('설정 화면에서 저장하거나 계속 입력해 주세요.');};
  function draw(){progress.textContent=(step+1)+' / 3 단계';stepItems.forEach((item,index)=>{item.className=index===step?'is-current':index<step?'is-done':'';if(index===step)item.setAttribute('aria-current','step');else if(typeof item.removeAttribute==='function')item.removeAttribute('aria-current');});pages.forEach((p,i)=>p.hidden=i!==step);prev.hidden=step===0;next.hidden=step===2;finish.hidden=step!==2;}draw();
}

function setupSummary(parent) {
  if(!teacherSetup)return;const doc=teacherSetup.document,box=card(parent,'내 운영 준비 상태');
  const names={not_tested:'미시험',passed:'교사 확인 기록 있음 (자가 보고)',needs_attention:'보완 필요'};
  add(box,el('p','개인 설정: '+(teacherSetup.completed?'저장됨':'설정 중')+' · 실물 기기: '+names[doc.device_test.status]+' · 학교망: '+names[doc.network.status]),el('p','개인정보 정책 '+(teacherSetup.policy.approved?'교사 확인 기록 있음':'미확정')),button('내 운영 설정 열기',()=>render('setup'),true));
  empty(box,'이 상태는 교사가 입력한 기록입니다. 저장만으로 학교망·35명 시험이나 필요한 학교 승인이 완료되지 않습니다.');
}
