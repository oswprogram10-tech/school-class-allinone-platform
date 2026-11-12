'use strict';
// 설치판 마켓플레이스: 찾기(공식 카탈로그)·올리기(zip 검사·설치)·내 자료(설치 모듈·제거).
// 게임 관제실 코드를 부르지 않는다. 둘 사이의 약속은 설치된 게임 목록(/api/games/status) 하나다.
const marketTabs=['find','upload','mine'];
const marketHubBuiltins=new Set(['alley8','donut','pico','fraction_blitz','word_match']);
let marketInstalledModules=[],currentInspectData=null,targetUninstallModuleId=null,packageBase64=null;

function marketNode(id){return document.getElementById(id);}
function marketNotice(message){const node=marketNode('marketNotice');if(node)node.textContent=message;}
function validMarketTab(value){return marketTabs.includes(value)?value:'find';}

async function marketRequest(path,options={}){
  const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),30000);
  try{
    const response=await fetch(path,{cache:'no-store',...options,signal:controller.signal});
    if(!response.ok){let message='요청 실패 (HTTP '+response.status+')';try{message=(await response.json()).error||message;}catch{}const error=Error(message);error.status=response.status;throw error;}
    return await response.json();
  }finally{clearTimeout(timer);}
}

function switchMarketTab(tab){
  tab=validMarketTab(tab);
  for(const name of marketTabs){
    const button=marketNode('marketTabBtn_'+name),pane=marketNode('marketPane_'+name),on=name===tab;
    if(button){button.classList.toggle('active',on);button.setAttribute('aria-selected',on?'true':'false');}
    if(pane)pane.classList.toggle('active',on);
  }
  try{const url=new URL(location.href);url.searchParams.set('tab',tab);history.replaceState(null,'',url.href);}catch{}
  if(tab==='find')loadCatalogList();
  if(tab==='mine')loadMarketInstalledModules();
}

async function loadCatalogList(){
  const container=marketNode('catalogListContainer');
  if(!container)return;
  container.replaceChildren();
  const loading=document.createElement('p');
  loading.className='modal-sub';loading.textContent='카탈로그를 불러오는 중...';
  container.append(loading);
  try{
    const res=await marketRequest('/api/games/catalog');
    const catalog=res.catalog||[];
    container.replaceChildren();
    if(!catalog.length){
      const empty=document.createElement('p');empty.textContent='사용 가능한 카탈로그 항목이 없습니다.';container.append(empty);return;
    }
    catalog.forEach(item=>container.append(catalogCard(item)));
  }catch(err){
    container.replaceChildren();
    const fail=document.createElement('p');fail.style.color='#dc2626';fail.textContent='카탈로그 로드 실패: '+err.message;container.append(fail);
  }
}

function catalogCard(item){
  const card=document.createElement('div');
  card.style.cssText='border:1px solid var(--border-hairline);border-radius:10px;padding:14px;background:#fff;display:flex;justify-content:space-between;align-items:center;gap:12px;';
  const info=document.createElement('div');
  const titleRow=document.createElement('div');
  titleRow.style.cssText='font-weight:700;font-size:14.5px;';
  titleRow.textContent=(item.name||item.id)+' ';
  const subSpan=document.createElement('span');
  subSpan.style.cssText='font-size:12px;color:var(--color-slate-gray);font-weight:normal;';
  subSpan.textContent=`v${item.version||'1.0.0'} · ${item.author||'미상'}`;
  titleRow.appendChild(subSpan);
  const descDiv=document.createElement('div');
  descDiv.style.cssText='font-size:12.5px;color:var(--color-slate-gray);margin-top:3px;';
  descDiv.textContent=item.description||'';
  const tagDiv=document.createElement('div');
  tagDiv.style.cssText='font-size:11.5px;margin-top:5px;display:flex;gap:6px;';
  const badgeSpan=document.createElement('span');
  badgeSpan.className=`module-badge ${item.signature_status==='verified'?'badge-verified':'badge-static'}`;
  badgeSpan.textContent=item.runtime_type==='static'?'정적 웹 (샌드박스)':'프로젝트 서명 서버';
  const catSpan=document.createElement('span');
  catSpan.style.color='var(--color-slate-gray)';
  catSpan.textContent=item.category||'';
  tagDiv.append(badgeSpan,catSpan);
  info.append(titleRow,descDiv,tagDiv);
  const act=document.createElement('div');
  if(item.installed){
    const instSpan=document.createElement('span');
    instSpan.style.cssText='font-size:12.5px;color:#166534;font-weight:600;';
    instSpan.textContent='✓ 설치됨';
    act.append(instSpan);
  }else{
    const btn=document.createElement('button');
    btn.type='button';
    btn.textContent='📥 설치하기';
    btn.style.cssText='background:#216747;color:#fff;font-weight:600;padding:6px 14px;font-size:13px;';
    btn.addEventListener('click',()=>installCatalogItem(item.id,btn));
    act.append(btn);
  }
  card.append(info,act);
  return card;
}

async function installCatalogItem(catalogId,btn){
  if(btn){btn.disabled=true;btn.textContent='설치 중...';}
  marketNotice('모듈 설치 중입니다...');
  try{
    const res=await marketRequest('/api/games/install',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({catalog_id:catalogId})});
    marketNotice(`✓ [${res.name}] 모듈을 설치했습니다. 게임 관제실에서 실행할 수 있습니다.`);
    await loadCatalogList();
  }catch(err){
    marketNotice('설치 실패: '+err.message);
    if(btn){btn.disabled=false;btn.textContent='📥 설치하기';}
  }
}

function handlePackageFileSelect(event){
  const file=event.target.files&&event.target.files[0];
  if(!file)return;
  const statusMsg=marketNode('installStatusMessage');
  if(statusMsg)statusMsg.textContent='패키지 무결성 및 서명 검사 중...';
  const reader=new FileReader();
  reader.onload=async(e)=>{
    const bytes=new Uint8Array(e.target.result);
    let binary='';
    const chunk=8192;
    for(let i=0;i<bytes.length;i+=chunk)binary+=String.fromCharCode.apply(null,bytes.subarray(i,i+chunk));
    packageBase64=btoa(binary);
    try{
      const report=await marketRequest('/api/games/inspect',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({package_base64:packageBase64})});
      displayInspectCard(report);
      if(statusMsg)statusMsg.textContent=report.valid?'검사 완료: 설치 가능한 패키지입니다.':'검사 결과: 설치 조건을 만족하지 않습니다.';
    }catch(err){
      if(statusMsg)statusMsg.textContent='검사 요청 실패: '+err.message;
      const card=marketNode('packageInspectCard');
      if(card)card.style.display='none';
    }
  };
  reader.readAsArrayBuffer(file);
}

function displayInspectCard(report){
  currentInspectData=report;
  const card=marketNode('packageInspectCard');
  if(!card)return;
  card.style.display='block';
  const badge=marketNode('inspectBadge'),btnInstall=marketNode('btnConfirmInstall');
  const warningsDiv=marketNode('inspectWarnings'),errorsDiv=marketNode('inspectErrors');
  const setT=(id,v)=>{const n=marketNode(id);if(n)n.textContent=v;};
  setT('inspectTitle',report.name||'알 수 없는 패키지');
  setT('inspectId',report.id||'-');
  setT('inspectVersionAuthor',`${report.version||'0.0.0'} / ${report.author||'미상'}`);
  setT('inspectCategory',report.category||'기타');
  setT('inspectRuntime',report.runtime_type==='static'?'정적 웹 모듈 (브라우저 격리)':'Node.js 서버형 모듈');
  setT('inspectFilesSize',`${report.file_count||0}개 파일 / ${(report.total_size?(report.total_size/1024).toFixed(1):0)} KB`);
  setT('inspectTransports',(report.transports||[]).join(', ')||'http');
  setT('inspectStorage',report.storage?.persists_data?'데이터 영속 저장 사용':'데이터 저장 안 함');
  if(badge){
    if(report.signature_status==='verified'){badge.className='module-badge badge-verified';badge.textContent='🟢 프로젝트 서명 확인';}
    else if(report.signature_status==='static'){badge.className='module-badge badge-static';badge.textContent='🟡 정적 웹 모듈';}
    else if(report.signature_status==='unsigned'){badge.className='module-badge badge-blocked';badge.textContent='🔴 미서명 서버 모듈 (차단)';}
    else{badge.className='module-badge badge-blocked';badge.textContent='🔴 서명 위조/불일치';}
  }
  if(warningsDiv){
    const warnings=report.warnings||[];
    warningsDiv.style.display=warnings.length?'block':'none';
    warningsDiv.textContent=warnings.length?'⚠️ '+warnings.join(' · '):'';
  }
  if(errorsDiv){
    const reasons=report.reasons||[];
    errorsDiv.style.display=reasons.length?'block':'none';
    errorsDiv.textContent=reasons.length?'⛔ '+reasons.join(' · '):'';
  }
  if(btnInstall){
    btnInstall.disabled=!report.can_install;
    btnInstall.title=(!report.can_install&&report.requires_operator_approval)?'미서명 또는 비인가 서버 모듈은 일반 교사가 설치할 수 없습니다.':'';
  }
}

function resetUploadForm(){
  currentInspectData=null;packageBase64=null;
  const card=marketNode('packageInspectCard');if(card)card.style.display='none';
  const input=marketNode('packageFileInput');if(input)input.value='';
}

async function confirmPackageInstall(){
  if(!packageBase64||!currentInspectData||!currentInspectData.can_install)return;
  const btn=marketNode('btnConfirmInstall'),statusMsg=marketNode('installStatusMessage');
  if(btn){btn.disabled=true;btn.textContent='설치 중...';}
  if(statusMsg)statusMsg.textContent='패키지를 설치하고 등록하는 중입니다...';
  try{
    const res=await marketRequest('/api/games/install',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({package_base64:packageBase64})});
    resetUploadForm();
    if(statusMsg)statusMsg.textContent=`✓ [${res.name}] 모듈을 설치했습니다. [내 자료]에서 확인하고 게임 관제실에서 실행하세요.`;
  }catch(err){
    if(statusMsg)statusMsg.textContent='설치 실패: '+err.message;
  }finally{
    if(btn){btn.textContent='설치 진행';btn.disabled=!(currentInspectData&&currentInspectData.can_install);}
  }
}

async function loadMarketInstalledModules(){
  if(!marketNode('installedModulesContainer'))return;
  try{
    const data=await marketRequest('/api/games/status');
    marketInstalledModules=(data.games||[]).filter(g=>!marketHubBuiltins.has(g.id));
    updateCategoryFilter(marketInstalledModules);
    filterMarketInstalledModules();
  }catch(err){
    marketNotice('설치된 모듈 목록을 불러오지 못했습니다: '+err.message);
  }
}

function updateCategoryFilter(modules){
  const filter=marketNode('moduleCategoryFilter');
  if(!filter)return;
  const old=filter.value,cats=new Set();
  modules.forEach(m=>{if(m.category)cats.add(m.category);});
  filter.replaceChildren();
  const all=document.createElement('option');all.value='';all.textContent='전체 과목 / 분류';filter.append(all);
  cats.forEach(c=>{const opt=document.createElement('option');opt.value=c;opt.textContent=c;filter.append(opt);});
  filter.value=old||'';
}

function filterMarketInstalledModules(){
  const search=(marketNode('moduleSearchInput')?.value||'').toLowerCase().trim();
  const cat=marketNode('moduleCategoryFilter')?.value||'';
  const rtype=marketNode('moduleRuntimeFilter')?.value||'';
  renderMarketInstalledModules(marketInstalledModules.filter(m=>{
    if(cat&&m.category!==cat)return false;
    if(rtype==='static'&&m.runtime_type&&m.runtime_type!=='static')return false;
    if(rtype==='server'&&m.runtime_type==='static')return false;
    if(search&&![m.name,m.id,m.author,m.category].some(v=>(v||'').toLowerCase().includes(search)))return false;
    return true;
  }));
}

function renderMarketInstalledModules(modules){
  const container=marketNode('installedModulesContainer'),empty=marketNode('installedModulesEmpty');
  if(!container)return;
  container.replaceChildren();
  if(empty)empty.style.display=modules.length?'none':'block';
  modules.forEach(mod=>{
    const card=document.createElement('div');
    card.className='module-card';
    const isStatic=mod.runtime_type==='static';
    const info=document.createElement('div');
    const header=document.createElement('div');
    header.className='module-card-header';
    const title=document.createElement('h3');
    title.className='module-card-title';
    title.textContent=mod.name||mod.title||mod.id||'알 수 없는 모듈';
    const badge=document.createElement('span');
    badge.className=`module-badge ${isStatic?'badge-static':'badge-verified'}`;
    badge.textContent=mod.is_builtin?'기본 통합 게임':isStatic?'정적 웹':'프로젝트 서명 서버';
    header.append(title,badge);
    const meta=document.createElement('div');
    meta.className='module-card-meta';
    meta.style.marginTop='6px';
    const row1=document.createElement('div');
    const idLabel=document.createElement('strong');idLabel.textContent='ID: ';
    const idCode=document.createElement('code');idCode.textContent=mod.id||'-';
    const verLabel=document.createElement('strong');verLabel.textContent='버전: ';
    row1.append(idLabel,idCode,document.createTextNode(' · '),verLabel,document.createTextNode(mod.version||'1.0.0'));
    const row2=document.createElement('div');
    row2.textContent=[mod.category,mod.author].filter(Boolean).join(' · ');
    meta.append(row1,row2);
    info.append(header,meta);
    const actions=document.createElement('div');
    actions.className='module-card-actions';
    const open=document.createElement('a');
    open.href='game-hub.html?tab=modules';
    open.className='btn-game-action';
    open.textContent='🎮 관제실에서 열기';
    actions.append(open);
    if(!mod.is_builtin){
      const remove=document.createElement('button');
      remove.type='button';
      remove.className='btn-game-action';
      remove.style.cssText='background:#fee2e2;color:#991b1b;border-color:#fecaca;margin-left:auto;';
      remove.textContent='🗑️ 제거';
      remove.addEventListener('click',()=>openModuleUninstallModal(mod.id,mod.name||mod.id));
      actions.append(remove);
    }
    card.append(info,actions);
    container.append(card);
  });
}

async function openModuleUninstallModal(id,name){
  targetUninstallModuleId=id;
  const modal=marketNode('moduleUninstallModal'),targetText=marketNode('uninstallModalTargetText'),statsText=marketNode('uninstallDataStats');
  if(targetText)targetText.textContent=`[${name}] 모듈의 실행 코드를 안전하게 제거합니다. 실행 중이면 먼저 게임 관제실에서 종료하세요.`;
  if(statsText)statsText.textContent='데이터 상태 확인 중...';
  if(modal){if(typeof modal.showModal==='function')modal.showModal();else modal.setAttribute('open','');}
  try{
    const dataInfo=await marketRequest(`/api/games/${encodeURIComponent(id)}/data`);
    if(statsText)statsText.textContent=dataInfo.has_data&&dataInfo.file_count>0
      ?`저장된 학생 활동 데이터: ${dataInfo.file_count}개 파일 (${(dataInfo.total_size/1024).toFixed(1)} KB)이 존재합니다.`
      :'이 모듈에 별도로 영속 저장된 데이터 파일이 없습니다.';
  }catch{
    if(statsText)statsText.textContent='저장 데이터 상태를 조회하지 못했습니다.';
  }
}

function closeModuleUninstallModal(){
  const modal=marketNode('moduleUninstallModal');
  if(modal){if(typeof modal.close==='function')modal.close();else modal.removeAttribute('open');}
  targetUninstallModuleId=null;
}

async function executeModuleUninstall(){
  if(!targetUninstallModuleId)return;
  const id=targetUninstallModuleId,keepData=marketNode('chkKeepData')?.checked??true,btn=marketNode('btnExecuteUninstall');
  if(btn){btn.disabled=true;btn.textContent='제거 중...';}
  try{
    const res=await marketRequest(`/api/games/${encodeURIComponent(id)}/uninstall`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({keep_data:keepData})});
    closeModuleUninstallModal();
    await loadMarketInstalledModules();
    marketNotice(res.data_archived?`[${id}] 모듈이 제거되었습니다. 데이터는 보관소(${res.data_archived})에 안전하게 보존되었습니다.`:`[${id}] 모듈이 제거되었습니다.`);
  }catch(err){
    marketNotice('모듈 제거 실패: '+err.message);
  }finally{
    if(btn){btn.disabled=false;btn.textContent='제거 확인';}
  }
}

function initMarketPage(){
  let tab='find';
  try{tab=new URL(location.href).searchParams.get('tab');}catch{}
  switchMarketTab(tab);
}
if(document.body&&document.body.dataset.marketPage==='true')window.addEventListener('DOMContentLoaded',initMarketPage);
