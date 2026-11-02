'use strict';
// A full-page control surface; game engines and their existing auth stay separate.
const gameHubTabs=['minigame','alley8','donut','pico','modules'];
const gameHubPage=()=>document.body.dataset.gameHubPage==='true';
const gameHubEngines={
  alley8:{port:8080,path:'/teacher/',prefix:'alley8',title:'8번 골목',color:'#e11d48',offline:'🚀 8번 골목 서버 시작'},
  donut:{port:3000,path:'/teacher.html',prefix:'donut',title:'도넛 카운티',color:'#6366f1',offline:'🍩 도넛 카운티 서버 시작'},
  pico:{port:5000,path:'/dashboard',prefix:'pico',title:'피코 파크',color:'#2a9d8f',offline:'🐾 피코 파크 서버 시작'}
};
const gameHubRunning={minigame:false,alley8:false,donut:false,pico:false,modules:false};
const gameHubProblems=new Map(),gameHubRuntime=new Map();
let currentActiveGameHubTab='minigame',gameHubStudio=false,unifiedGameHubInterval=null,gameHubChecking=false,gameHubChannel=null;
function gameHubNode(id){return document.getElementById(id);}
function validGameHubTab(value){return gameHubTabs.includes(value)?value:'minigame';}
function gameHubURL(tab){const url=new URL('game-hub.html',location.href);url.search=location.search;url.searchParams.set('tab',validGameHubTab(tab));url.searchParams.delete('view');return url;}
function gameHubEngineURL(tab,studio=false){const engine=gameHubEngines[tab];if(!engine)throw Error('알 수 없는 게임입니다.');return new URL('/play/'+tab+(studio&&tab==='pico'?'/studio':engine.path),location.origin).href;}
function gameHubNotice(message){const node=gameHubNode('gameHubNotice');if(node)node.textContent=message;}
function updateUnifiedHeaderStatus(){const node=gameHubNode('headerUnifiedGameDot');if(node)node.style.background=Object.values(gameHubRunning).some(Boolean)?'#10b981':'#ef4444';}
function updateGameHubNotice(){gameHubNotice([...gameHubProblems.values()].join(' · '));}
async function gameHubRequest(path,options={}){
  const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),options.method==='PUT'?180000:options.method==='POST'?120000:4000);
  try{const response=await fetch(path,{cache:'no-store',...options,signal:controller.signal});if(!response.ok){let message='요청 실패 (HTTP '+response.status+')';try{message=(await response.json()).error||message;}catch{}const error=Error(message);error.status=response.status;throw error;}return await response.json();}
  finally{clearTimeout(timeout);}
}
async function gameHubMiniRequest(path,options){
  return gameHubRequest(path,options);
}
function loadActiveGameHubFrame(){
  const engine=gameHubEngines[currentActiveGameHubTab];if(!engine||!gameHubRunning[currentActiveGameHubTab])return;
  const frame=gameHubNode(engine.prefix+'TeacherFrame');if(!frame)return;
  const target=gameHubEngineURL(currentActiveGameHubTab,gameHubStudio);
  if(frame.src==='about:blank'||new URL(frame.src,location.href).pathname!==new URL(target).pathname)frame.src=target;
}
function switchGameHubTab(tabName,keepView=false){
  currentActiveGameHubTab=validGameHubTab(tabName);if(!keepView)gameHubStudio=false;
  gameHubTabs.forEach(tab=>{const button=gameHubNode('hubTabBtn_'+tab),pane=gameHubNode('hubPane_'+tab),active=tab===currentActiveGameHubTab;if(button){button.classList.toggle('active',active);button.setAttribute('role','tab');button.setAttribute('aria-selected',String(active));button.setAttribute('aria-controls','hubPane_'+tab);}if(pane){pane.classList.toggle('active',active);pane.hidden=!active;pane.setAttribute('aria-labelledby','hubTabBtn_'+tab);}});
  if(gameHubPage()){const url=gameHubURL(currentActiveGameHubTab);if(gameHubStudio&&currentActiveGameHubTab==='pico')url.searchParams.set('view','studio');history.replaceState(null,'',url.href);}
  const back=gameHubNode('btnPicoStudioBack');if(back)back.hidden=!gameHubStudio;
  if(currentActiveGameHubTab==='modules')loadInstalledModulesList();
  loadActiveGameHubFrame();renderGameHubManagement();updateGameHubNotice();
}
function openUnifiedGameHubModal(defaultTab){
  // Historical names remain callable, but no longer open a modal or a new window.
  const tab=validGameHubTab(defaultTab||currentActiveGameHubTab);
  if(gameHubPage())switchGameHubTab(tab);else location.assign(gameHubURL(tab).href);
}
function closeUnifiedGameHubModal(){location.assign(new URL('./',location.href).href);}
function openGameHubModal(){openUnifiedGameHubModal('minigame');}
function closeGameHubModal(){closeUnifiedGameHubModal();}
function openAlley8Modal(){openUnifiedGameHubModal('alley8');}
function closeAlley8Modal(){closeUnifiedGameHubModal();}
function openDonutModal(){openUnifiedGameHubModal('donut');}
function closeDonutModal(){closeUnifiedGameHubModal();}
function openPicoModal(){openUnifiedGameHubModal('pico');}
function closePicoModal(){closeUnifiedGameHubModal();}
function renderLeaderboard(list){
  for(let i=1;i<=3;i++){const entry=list[i-1]||{student_name:i+'위 대기 중',score:0},name=gameHubNode('podium'+i+'Name'),score=gameHubNode('podium'+i+'Score');if(name)name.textContent=entry.student_name;if(score)score.textContent=entry.score+'점';}
  const tbody=gameHubNode('leaderboardTbody');if(!tbody)return;tbody.replaceChildren();
  if(!list.length){const tr=document.createElement('tr'),td=document.createElement('td');td.colSpan=4;td.textContent='아직 점수를 제출한 학생이 없습니다.';tr.append(td);tbody.append(tr);return;}
  list.forEach(entry=>{const tr=document.createElement('tr');[entry.rank+'위',entry.student_name+' ('+entry.student_id+')',entry.score+'점',entry.updated_at||'-'].forEach(value=>{const td=document.createElement('td');td.textContent=value;tr.append(td);});tbody.append(tr);});
}
function updateGameHubUI(data){
  const label=gameHubNode('gameServerStatusLabel');if(label)label.textContent='게임 서버 온라인 (IP: '+data.ip+':'+(data.port||8000)+') · 상태: '+data.status;
  const select=gameHubNode('gameSelector');
  if(select&&Array.isArray(data.available_games)&&data.available_games.length){const old=select.value;select.replaceChildren();data.available_games.forEach(game=>{const option=document.createElement('option');option.value=game.id;option.textContent=game.title;select.append(option);});select.value=[...select.options].some(o=>o.value===old)?old:data.active_game_id||select.options[0].value;}
  renderLeaderboard(data.leaderboard||[]);
}
async function fetchGameServerStatus(){
  try{const data=await gameHubMiniRequest('/api/game/status');gameHubRunning.minigame=true;updateGameHubUI(data);gameHubProblems.delete('minigame');}
  catch{gameHubRunning.minigame=false;gameHubProblems.set('minigame','미니게임 서버 연결 실패. 교사 세션과 서버 상태를 확인하세요.');const label=gameHubNode('gameServerStatusLabel');if(label)label.textContent='미니게임 서버 연결 실패';}
  const dot=gameHubNode('tabDot_minigame');if(dot)dot.style.background=gameHubRunning.minigame?'#10b981':'#ef4444';updateUnifiedHeaderStatus();updateGameHubNotice();
}
async function checkGameHubEngine(tab){
  const engine=gameHubEngines[tab],prefix=engine.prefix;
  const label=gameHubNode(prefix+'ServerStatusText'),toggle=gameHubNode('btn'+prefix[0].toUpperCase()+prefix.slice(1)+'ToggleServer'),overlay=gameHubNode(prefix+'OfflineOverlay'),frame=gameHubNode(prefix+'TeacherFrame'),url=gameHubNode(prefix+'StudentUrlText'),dot=gameHubNode('tabDot_'+tab),code=gameHubNode('alley8RoomCodeBadge');
  try{
    const data=await gameHubRequest('/api/'+prefix+'/status');gameHubRunning[tab]=data.running===true;gameHubProblems.delete(tab);
    if(label)label.textContent=data.running?'호스트 서버 실행 중 (Port '+engine.port+')'+(tab==='alley8'?' · 룸 코드: '+(data.roomCode||'생성됨'):''):data.phase==='port_conflict'?'다른 프로그램이 포트를 사용 중입니다 (제어하지 않음)':'서버 중지됨 (학생 플레이 차단 상태)';
    gameHubRuntime.set(tab,data);renderGameHubManagement();
    if(url)url.textContent=data.running?data.studentUrl:'서버 대기 중';if(tab==='alley8'&&code)code.textContent=data.running?data.roomCode||'----':'----';
    if(frame&&!data.running)frame.src='about:blank';if(overlay)overlay.style.display=data.running?'none':'flex';
    if(toggle){toggle.textContent=data.running?'🛑 서버 종료':engine.offline;toggle.style.background=data.running?'#4b5563':engine.color;}
    if(tab===currentActiveGameHubTab)loadActiveGameHubFrame();
  }catch{gameHubProblems.set(tab,engine.title+' 상태 조회 실패. 교사 세션과 서버 상태를 확인하세요.');if(label)label.textContent='서버 상태 확인 실패 (새로고침 필요)';}
  if(dot)dot.style.background=gameHubRunning[tab]?'#10b981':'#ef4444';updateUnifiedHeaderStatus();updateGameHubNotice();
}
function checkAlley8Status(){return checkGameHubEngine('alley8');}
function checkDonutStatus(){return checkGameHubEngine('donut');}
function checkPicoStatus(){return checkGameHubEngine('pico');}
async function checkAllGamesStatus(){if(gameHubChecking)return;gameHubChecking=true;try{await Promise.all([fetchGameServerStatus(),checkAlley8Status(),checkDonutStatus(),checkPicoStatus(),loadInstalledModulesList()]);}finally{gameHubChecking=false;renderGameHubManagement();}}
async function toggleGameHubEngine(tab){
  const engine=gameHubEngines[tab],button=gameHubNode('btn'+engine.prefix[0].toUpperCase()+engine.prefix.slice(1)+'ToggleServer');if(button&&button.disabled)return;
  if(button){button.disabled=true;button.textContent='처리 중…';}
  try{const action=gameHubRunning[tab]?'stop':'start';const current=gameHubRuntime.get(tab),selected=gameHubNode('gameHubClass');const options={method:'POST'};if(action==='start'&&!current?.scope){options.headers={'Content-Type':'application/json'};options.body=JSON.stringify({class_id:selected?.value||null});}const data=await gameHubRequest('/api/'+engine.prefix+'/'+action,options);if(data.success===false)throw Error(data.error||'서버 제어 실패');await checkGameHubEngine(tab);}
  catch(error){gameHubNotice(engine.title+' 서버 제어 실패: '+error.message);}
  finally{if(button)button.disabled=false;}
}
function toggleAlley8Server(){return toggleGameHubEngine('alley8');}
function toggleDonutServer(){return toggleGameHubEngine('donut');}
function togglePicoServer(){return toggleGameHubEngine('pico');}
async function triggerGameControl(action){
  const select=gameHubNode('gameSelector'),gameId=select?select.value:'fraction_blitz',buttons=[...document.querySelectorAll('.game-hub-toolbar button')];if(buttons.some(b=>b.disabled))return;buttons.forEach(b=>b.disabled=true);
  try{const data=await gameHubMiniRequest('/api/game/control',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action,game_id:gameId})});if(data.success===false)throw Error(data.error||'게임 제어 실패');if(gameHubChannel)gameHubChannel.postMessage({type:'CLASSROOM_GAME_UPDATE',action,game_id:gameId});await fetchGameServerStatus();gameHubNotice({start:'게임을 시작했습니다. 학생 화면에서 참여할 수 있습니다.',stop:'게임을 종료했습니다.',reset:'순위표를 초기화했습니다.',change_game:'선택한 게임을 변경했습니다.'}[action]||'게임 설정을 적용했습니다.');}
  catch(error){gameHubNotice('게임 제어 실패: '+error.message);}
  finally{buttons.forEach(b=>b.disabled=false);}
}
async function copyGameHubUrl(tab){const label=gameHubNode(gameHubEngines[tab].prefix+'StudentUrlText');if(!label||!gameHubRunning[tab]){gameHubNotice('서버가 실행된 뒤 학생 주소를 복사하세요.');return;}try{await navigator.clipboard.writeText(label.textContent);gameHubNotice('학생 접속 주소를 복사했습니다.');}catch{gameHubNotice('자동 복사가 허용되지 않았습니다. 표시된 학생 주소를 직접 복사하세요.');}}
function copyAlley8Url(){return copyGameHubUrl('alley8');}
function copyDonutUrl(){return copyGameHubUrl('donut');}
function copyPicoUrl(){return copyGameHubUrl('pico');}
function refreshGameHubFrame(tab){const engine=gameHubEngines[tab],frame=gameHubNode(engine.prefix+'TeacherFrame');if(frame&&gameHubRunning[tab]){const url=new URL(gameHubEngineURL(tab,tab==='pico'&&gameHubStudio));url.searchParams.set('t',String(Date.now()));frame.src=url.href;}}
function refreshAlley8Frame(){refreshGameHubFrame('alley8');}
function refreshDonutFrame(){refreshGameHubFrame('donut');}
function refreshPicoFrame(){refreshGameHubFrame('pico');}
function openPicoStudio(){if(!gameHubPage()){const url=gameHubURL('pico');url.searchParams.set('view','studio');location.assign(url.href);return;}gameHubStudio=true;switchGameHubTab('pico',true);}
function showPicoDashboard(){gameHubStudio=false;switchGameHubTab('pico',true);}

function renderGameHubManagement(){
  const node=gameHubNode('gameHubRuntimeStatus'),log=gameHubNode('gameHubRuntimeLog'),select=gameHubNode('gameHubClass'),release=gameHubNode('gameHubRelease');
  if(!node)return;
  const data=gameHubRuntime.get(currentActiveGameHubTab);
  if(select)select.disabled=!data||data.owned||Boolean(data.scope);
  if(release)release.disabled=!data||data.owned||!data.scope;
  if(!data){node.textContent='기초 연산/어휘는 기존 공유 교실 방식입니다. 아래 학급 연결은 골목·도넛·피코에 적용됩니다.';if(log)log.textContent='';return;}
  const memory=data.metrics?.rssBytes==null?'측정 불가':(data.metrics.rssBytes/1048576).toFixed(1)+' MB';
  const cpu=data.metrics?.cpuSeconds==null?'측정 불가':data.metrics.cpuSeconds.toFixed(2)+'초 (누적)';
  const phases={healthy:'정상',unhealthy:'응답 없음',stopped:'중지',port_conflict:'외부 포트 충돌'};
  node.textContent=(phases[data.phase]||'확인 중')+' · '+(data.owned?'이 앱이 실행한 서버':'소유한 실행 서버 없음')+' · '+(data.scope?'생각쑥쑥 학급 제한 모드':'기존 공유 교실 모드')+' · 메모리 '+memory+' · CPU '+cpu;
  if(data.scope&&select)select.value=data.scope.class_id;
  if(log)log.textContent=(data.events||[]).slice(-8).map(e=>new Date(e.time*1000).toLocaleTimeString()+' · '+e.action+' · '+e.outcome).join('\n')||'아직 운영 기록이 없습니다.';
}
async function initGameHubClasses(){
  if(!gameHubPage())return;
  const select=gameHubNode('gameHubClass');if(!select)return;
  try{const classes=await gameHubRequest('/api/essay/classes');for(const cls of classes){const option=document.createElement('option');option.value=cls.id;option.textContent=cls.name;select.append(option);}renderGameHubManagement();}
  catch{const hint=gameHubNode('gameHubClassHint');if(hint)hint.textContent='학급 제한 모드를 사용하려면 생각쑥쑥 교사 계정에 로그인하세요. 기존 공유 교실은 그대로 사용할 수 있습니다.';}
}
async function releaseGameHubClass(){
  const tab=currentActiveGameHubTab;if(!gameHubEngines[tab])return;
  try{const select=gameHubNode('gameHubClass'),classId=gameHubRuntime.get(tab)?.scope?.class_id||select?.value;if(!classId)throw Error('해제할 학급 연결을 확인할 수 없습니다.');await gameHubRequest('/api/games/'+tab+'/release',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({class_id:classId})});await checkGameHubEngine(tab);if(select)select.value='';gameHubNotice('학급 연결을 해제했습니다. 다음 시작에서 학급을 선택할 수 있습니다.');}
  catch(error){gameHubNotice(error.message);}
}

function initGameHubPage(){
  if(gameHubPage()){const query=new URL(location.href).searchParams;gameHubStudio=query.get('view')==='studio'&&query.get('tab')==='pico';switchGameHubTab(query.get('tab'),true);}
  try{gameHubChannel=new BroadcastChannel('antigravity_classroom_channel');}catch{}
  initGameHubClasses();checkAllGamesStatus();if(!unifiedGameHubInterval)unifiedGameHubInterval=setInterval(checkAllGamesStatus,4000);
}
window.addEventListener('DOMContentLoaded',initGameHubPage);
window.addEventListener('pagehide',()=>{clearInterval(unifiedGameHubInterval);unifiedGameHubInterval=null;if(gameHubChannel)gameHubChannel.close();gameHubChannel=null;});
window.addEventListener('pageshow',event=>{if(event.persisted)initGameHubPage();});

let currentInstalledModules=[],currentInspectData=null,targetUninstallModuleId=null,packageBase64=null,uploadedResourcePackShas=new Set(),resourcePackStatuses=new Map();

function openModuleModal(){
  const modal=gameHubNode('moduleModal');
  if(modal){
    if(typeof modal.showModal==='function')modal.showModal();
    else modal.setAttribute('open','');
    switchModalTab('catalog');
    loadCatalogList();
  }
}

function closeModuleModal(){
  const modal=gameHubNode('moduleModal');
  if(modal){
    if(typeof modal.close==='function')modal.close();
    else modal.removeAttribute('open');
  }
  currentInspectData=null;
  packageBase64=null;
  uploadedResourcePackShas=new Set();
  resourcePackStatuses=new Map();
  const packInput=gameHubNode('resourcePackFilesInput');
  if(packInput)packInput.value='';
  const packStatus=gameHubNode('resourcePackStatus');
  if(packStatus)packStatus.textContent='';
  const card=gameHubNode('packageInspectCard');
  if(card)card.style.display='none';
  const fileInput=gameHubNode('packageFileInput');
  if(fileInput)fileInput.value='';
  const msg=gameHubNode('installStatusMessage');
  if(msg)msg.textContent='';
}

function switchModalTab(tab){
  const btnCat=gameHubNode('tabBtnModalCatalog'),btnUp=gameHubNode('tabBtnModalUpload');
  const viewCat=gameHubNode('modalCatalogView'),viewUp=gameHubNode('modalUploadView');
  if(btnCat){btnCat.style.background=tab==='catalog'?'#216747':'#fff';btnCat.style.color=tab==='catalog'?'#fff':'#17191c';}
  if(btnUp){btnUp.style.background=tab==='upload'?'#216747':'#fff';btnUp.style.color=tab==='upload'?'#fff':'#17191c';}
  if(viewCat)viewCat.style.display=tab==='catalog'?'block':'none';
  if(viewUp)viewUp.style.display=tab==='upload'?'block':'none';
}

async function loadCatalogList(){
  const container=gameHubNode('catalogListContainer');
  if(!container)return;
  container.innerHTML='<p style="color:var(--color-slate-gray);font-size:13px;">카탈로그를 불러오는 중...</p>';
  try{
    const res=await gameHubRequest('/api/games/catalog');
    const catalog=res.catalog||[];
    container.innerHTML='';
    if(!catalog.length){
      container.innerHTML='<p style="font-size:13px;">사용 가능한 카탈로그 항목이 없습니다.</p>';
      return;
    }
    catalog.forEach(item=>{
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
      container.append(card);
    });
  }catch(err){
    container.innerHTML=`<p style="color:#dc2626;font-size:13px;">카탈로그 로드 실패: ${err.message}</p>`;
  }
}

async function installCatalogItem(catalogId,btn){
  if(btn){btn.disabled=true;btn.textContent='설치 중...';}
  const statusMsg=gameHubNode('installStatusMessage');
  if(statusMsg)statusMsg.textContent='모듈 설치 중입니다...';
  try{
    const res=await gameHubRequest('/api/games/install',{
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({catalog_id:catalogId})
    });
    if(statusMsg)statusMsg.textContent=`✓ [${res.name}] 모듈이 성공적으로 설치되었습니다!`;
    await loadCatalogList();
    await loadInstalledModulesList();
    setTimeout(()=>closeModuleModal(),1200);
  }catch(err){
    if(statusMsg)statusMsg.textContent=`설치 실패: ${err.message}`;
    if(btn){btn.disabled=false;btn.textContent='📥 설치하기';}
  }
}

function handlePackageFileSelect(event){
  const file=event.target.files&&event.target.files[0];
  if(!file)return;
  const statusMsg=gameHubNode('installStatusMessage');
  if(statusMsg)statusMsg.textContent='패키지 무결성 및 서명 검사 중...';
  const reader=new FileReader();
  reader.onload=async(e)=>{
    const arrayBuffer=e.target.result;
    const bytes=new Uint8Array(arrayBuffer);
    let binary='';
    const chunk=8192;
    for(let i=0;i<bytes.length;i+=chunk){
      binary+=String.fromCharCode.apply(null,bytes.subarray(i,i+chunk));
    }
    packageBase64=btoa(binary);
    try{
      const report=await gameHubRequest('/api/games/inspect',{
        method:'POST',
        headers:{'Content-Type':'application/json'},
        body:JSON.stringify({package_base64:packageBase64})
      });
      displayInspectCard(report);
      if(statusMsg)statusMsg.textContent=report.valid?'검사 완료: 설치 가능한 패키지입니다.':'검사 결과: 설치 조건을 만족하지 않습니다.';
    }catch(err){
      if(statusMsg)statusMsg.textContent=`검사 요청 실패: ${err.message}`;
      const card=gameHubNode('packageInspectCard');
      if(card)card.style.display='none';
    }
  };
  reader.readAsArrayBuffer(file);
}

function displayInspectCard(report){
  currentInspectData=report;
  uploadedResourcePackShas=new Set((report.installed_resource_pack_shas||[]).map(sha=>String(sha).toLowerCase()));
  resourcePackStatuses=new Map();
  uploadedResourcePackShas.forEach(sha=>resourcePackStatuses.set(sha,'이미 설치됨'));
  const card=gameHubNode('packageInspectCard');
  if(!card)return;
  card.style.display='block';

  const badge=gameHubNode('inspectBadge');
  const btnInstall=gameHubNode('btnConfirmInstall');
  const warningsDiv=gameHubNode('inspectWarnings');
  const errorsDiv=gameHubNode('inspectErrors');

  const setT=(id,v)=>{const n=gameHubNode(id);if(n)n.textContent=v;};
  setT('inspectTitle',report.name||'알 수 없는 패키지');
  setT('inspectId',report.id||'-');
  setT('inspectVersionAuthor',`${report.version||'0.0.0'} / ${report.author||'미상'}`);
  setT('inspectCategory',report.category||'기타');
  setT('inspectRuntime',report.runtime_type==='static'?'정적 웹 모듈 (브라우저 격리)':'Node.js 서버형 모듈');
  setT('inspectFilesSize',`${report.file_count||0}개 파일 / ${(report.total_size?(report.total_size/1024).toFixed(1):0)} KB`);
  setT('inspectTransports',(report.transports||[]).join(', ')||'http');
  setT('inspectStorage',report.storage?.persists_data?'데이터 영속 저장 사용':'데이터 저장 안 함');
  renderResourcePackRequirements(report);

  if(badge){
    if(report.signature_status==='verified'){
      badge.className='module-badge badge-verified';
      badge.textContent='🟢 프로젝트 서명 확인';
    }else if(report.signature_status==='static'){
      badge.className='module-badge badge-static';
      badge.textContent='🟡 정적 웹 모듈';
    }else if(report.signature_status==='unsigned'){
      badge.className='module-badge badge-blocked';
      badge.textContent='🔴 미서명 서버 모듈 (차단)';
    }else{
      badge.className='module-badge badge-blocked';
      badge.textContent='🔴 서명 위조/불일치';
    }
  }

  if(warningsDiv){
    if(report.warnings&&report.warnings.length){
      warningsDiv.style.display='block';
      warningsDiv.textContent='⚠️ '+report.warnings.join(' · ');
    }else{
      warningsDiv.style.display='none';
    }
  }

  if(errorsDiv){
    if(report.reasons&&report.reasons.length){
      errorsDiv.style.display='block';
      errorsDiv.textContent='⛔ '+report.reasons.join(' · ');
    }else{
      errorsDiv.style.display='none';
    }
  }

  if(btnInstall){
    btnInstall.title=(!report.can_install&&report.requires_operator_approval)?'미서명 또는 비인가 서버 모듈은 일반 교사가 설치할 수 없습니다.':'';
  }
  updateResourcePackInstallButton();
}

function declaredResourcePacks(report=currentInspectData){
  const packs=report?.resource_packs?.packs;
  return Array.isArray(packs)?packs:[];
}

function renderResourcePackRequirements(report=currentInspectData){
  const section=gameHubNode('resourcePackSection');
  const status=gameHubNode('resourcePackStatus');
  const packs=declaredResourcePacks(report);
  if(section)section.style.display=packs.length?'block':'none';
  if(status){
    status.textContent=packs.map(pack=>{
      const sha=String(pack.artifact?.sha256||'').toLowerCase();
      const label=`${pack.id||'자원팩'} v${pack.version||''}`;
      const state=resourcePackStatuses.get(sha)||(uploadedResourcePackShas.has(sha)?'업로드 완료':'ZIP 파일 선택 필요');
      return `${label} — ${state}`;
    }).join('\n');
    status.style.whiteSpace='pre-line';
  }
  updateResourcePackInstallButton();
}

function updateResourcePackInstallButton(){
  const btn=gameHubNode('btnConfirmInstall');
  if(!btn||!currentInspectData)return;
  const ready=declaredResourcePacks().every(pack=>uploadedResourcePackShas.has(String(pack.artifact?.sha256||'').toLowerCase()));
  btn.disabled=!currentInspectData.can_install||!ready;
}

async function handleResourcePackFilesSelect(event){
  const files=Array.from(event.target.files||[]);
  const packs=declaredResourcePacks();
  const statusMsg=gameHubNode('installStatusMessage');
  try{
    for(const file of files){
      if(typeof crypto==='undefined'||!crypto.subtle)throw Error('이 브라우저에서는 안전한 SHA-256 검증을 사용할 수 없습니다.');
      const bytes=await file.arrayBuffer();
      const digestBytes=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));
      const sha=Array.from(digestBytes).map(value=>value.toString(16).padStart(2,'0')).join('');
      const pack=packs.find(item=>String(item.artifact?.sha256||'').toLowerCase()===sha&&item.artifact?.bytes===file.size);
      if(!pack){
        resourcePackStatuses.set(sha,`${file.name}: 선언된 해시/크기와 일치하지 않음`);
        renderResourcePackRequirements();
        continue;
      }
      if(uploadedResourcePackShas.has(sha))continue;
      resourcePackStatuses.set(sha,'해시 확인 완료, 로컬 서버로 전송 중');
      renderResourcePackRequirements();
      await gameHubRequest('/api/games/resource-packs/'+sha,{
        method:'PUT',
        headers:{'Content-Type':'application/zip'},
        body:file
      });
      uploadedResourcePackShas.add(sha);
      resourcePackStatuses.set(sha,'업로드 완료');
      renderResourcePackRequirements();
    }
    const missing=packs.filter(pack=>!uploadedResourcePackShas.has(String(pack.artifact?.sha256||'').toLowerCase()));
    if(statusMsg)statusMsg.textContent=missing.length?'자원팩 ZIP을 확인하고 업로드했습니다. 남은 파일을 추가로 선택해 주세요.':'필요한 자원팩이 모두 로컬 서버에 준비되었습니다.';
  }catch(error){
    if(statusMsg)statusMsg.textContent=`자원팩 업로드 실패: ${error.message}`;
  }finally{
    if(event.target)event.target.value='';
    renderResourcePackRequirements();
  }
}

async function confirmPackageInstall(){
  if(!packageBase64||!currentInspectData||!currentInspectData.can_install)return;
  if(!declaredResourcePacks().every(pack=>uploadedResourcePackShas.has(String(pack.artifact?.sha256||'').toLowerCase())))return;
  const btn=gameHubNode('btnConfirmInstall');
  if(btn){btn.disabled=true;btn.textContent='설치 중...';}
  const statusMsg=gameHubNode('installStatusMessage');
  if(statusMsg)statusMsg.textContent='패키지를 설치하고 등록하는 중입니다...';
  try{
    const res=await gameHubRequest('/api/games/install',{
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({package_base64:packageBase64})
    });
    if(statusMsg)statusMsg.textContent=`✓ [${res.name}] 모듈이 성공적으로 설치되었습니다!`;
    await loadInstalledModulesList();
    setTimeout(()=>closeModuleModal(),1200);
  }catch(err){
    if(statusMsg)statusMsg.textContent=`설치 실패: ${err.message}`;
    if(btn){btn.disabled=false;btn.textContent='설치 진행';}
  }
}

async function loadInstalledModulesList(){
  const container=gameHubNode('installedModulesContainer');
  const empty=gameHubNode('installedModulesEmpty');
  if(!container)return;
  try{
    const data=await gameHubRequest('/api/games/status');
    const games=data.games||[];
    const builtins=new Set(['alley8','donut','pico','fraction_blitz','word_match']);
    currentInstalledModules=games.filter(g=>!builtins.has(g.id));
    renderInstalledModules(currentInstalledModules);
    updateCategoryFilter(currentInstalledModules);
    const dot=gameHubNode('tabDot_modules');
    if(dot)dot.style.background=currentInstalledModules.some(m=>m.running)?'#10b981':'#64748b';
  }catch(err){
    console.error('Failed to load installed modules:',err);
  }
}

function updateCategoryFilter(modules){
  const filter=gameHubNode('moduleCategoryFilter');
  if(!filter)return;
  const old=filter.value;
  const cats=new Set();
  modules.forEach(m=>{if(m.category)cats.add(m.category);});
  filter.innerHTML='<option value="">전체 과목 / 분류</option>';
  cats.forEach(c=>{
    const opt=document.createElement('option');
    opt.value=c;
    opt.textContent=c;
    filter.append(opt);
  });
  filter.value=old||'';
}

function filterInstalledModules(){
  const search=(gameHubNode('moduleSearchInput')?.value||'').toLowerCase().trim();
  const cat=gameHubNode('moduleCategoryFilter')?.value||'';
  const rtype=gameHubNode('moduleRuntimeFilter')?.value||'';
  const filtered=currentInstalledModules.filter(m=>{
    if(cat&&m.category!==cat)return false;
    if(rtype==='static'&&m.runtime_type&&m.runtime_type!=='static')return false;
    if(rtype==='server'&&m.runtime_type==='static')return false;
    if(search){
      const match=(m.name||'').toLowerCase().includes(search)||(m.id||'').toLowerCase().includes(search)||(m.author||'').toLowerCase().includes(search)||(m.category||'').toLowerCase().includes(search);
      if(!match)return false;
    }
    return true;
  });
  renderInstalledModules(filtered);
}

function safeHttpUrl(rawUrl){
  if(!rawUrl||typeof rawUrl!=='string')return null;
  const trimmed=rawUrl.trim();
  try{
    const base=(typeof window!=='undefined'&&window.location&&window.location.origin)?window.location.origin:'http://localhost';
    const u=new URL(trimmed,base);
    if(u.protocol==='http:'||u.protocol==='https:'){
      return u.href;
    }
  }catch{
    return null;
  }
  return null;
}

function renderInstalledModules(modules){
  const container=gameHubNode('installedModulesContainer');
  const empty=gameHubNode('installedModulesEmpty');
  if(!container)return;
  container.innerHTML='';
  if(!modules.length){
    if(empty)empty.style.display='block';
    return;
  }
  if(empty)empty.style.display='none';

  const baseOrigin=(typeof window!=='undefined'&&window.location&&window.location.origin)?window.location.origin:'';

  modules.forEach(mod=>{
    const card=document.createElement('div');
    card.className='module-card';
    const isRunning=mod.running===true;
    const isStatic=mod.runtime_type==='static';

    const rawStudentUrl=mod.studentUrl||(mod.studentPath?baseOrigin+mod.studentPath:(mod.id?`${baseOrigin}/play/${mod.id}/`:''));
    const studentUrl=safeHttpUrl(rawStudentUrl)||'';

    const rawTeacherUrl=mod.teacherUrl||(mod.teacherPath?baseOrigin+mod.teacherPath:null);
    const teacherUrl=rawTeacherUrl?safeHttpUrl(rawTeacherUrl):null;

    // Left info section
    const infoSection=document.createElement('div');

    // Header (Title & Badge)
    const cardHeader=document.createElement('div');
    cardHeader.className='module-card-header';

    const titleH3=document.createElement('h3');
    titleH3.className='module-card-title';
    titleH3.textContent=mod.name||mod.title||mod.id||'알 수 없는 모듈';

    const badgeSpan=document.createElement('span');
    badgeSpan.className=`module-badge ${isStatic?'badge-static':'badge-verified'}`;
    badgeSpan.textContent=mod.is_builtin?'기본 통합 게임':isStatic?'정적 웹':'프로젝트 서명 서버';

    cardHeader.append(titleH3,badgeSpan);

    // Meta section
    const metaDiv=document.createElement('div');
    metaDiv.className='module-card-meta';
    metaDiv.style.marginTop='6px';

    // Row 1: ID & Version
    const row1=document.createElement('div');
    const strongId=document.createElement('strong');
    strongId.textContent='ID: ';
    const codeId=document.createElement('code');
    codeId.textContent=mod.id||'-';
    const spanSep=document.createTextNode(' · ');
    const strongVer=document.createElement('strong');
    strongVer.textContent='버전: ';
    const textVer=document.createTextNode(mod.version||'1.0.0');
    row1.append(strongId,codeId,spanSep,strongVer,textVer);

    // Row 2: Status
    const row2=document.createElement('div');
    const strongStatus=document.createElement('strong');
    strongStatus.textContent='상태: ';
    const spanStatus=document.createElement('span');
    spanStatus.style.fontWeight='600';
    spanStatus.style.color=isRunning?'#16a34a':'#4b5563';
    spanStatus.textContent=isRunning?'🟢 실행 중':'⚪ 대기 중';
    row2.append(strongStatus,spanStatus);
    if(mod.port){
      const textPort=document.createTextNode(` (Port ${mod.port})`);
      row2.appendChild(textPort);
    }

    // Row 3: Student URL
    const row3=document.createElement('div');
    row3.style.cssText='margin-top:4px;font-size:12px;color:var(--color-slate-gray);word-break:break-all;';
    const strongUrl=document.createElement('strong');
    strongUrl.textContent='학생 주소: ';
    const textUrl=document.createTextNode(studentUrl||'(유효하지 않은 주소)');
    row3.append(strongUrl,textUrl);

    metaDiv.append(row1,row2,row3);
    infoSection.append(cardHeader,metaDiv);

    // Action buttons section
    const actionsDiv=document.createElement('div');
    actionsDiv.className='module-card-actions';

    if(isStatic&&studentUrl){
      const aLaunch=document.createElement('a');
      aLaunch.href=studentUrl;
      aLaunch.target='_blank';
      aLaunch.rel='noopener noreferrer';
      aLaunch.style.textDecoration='none';

      const btnLaunch=document.createElement('button');
      btnLaunch.type='button';
      btnLaunch.className='btn-game-action btn-game-start';
      btnLaunch.textContent='🎮 게임 열기';
      aLaunch.appendChild(btnLaunch);
      actionsDiv.appendChild(aLaunch);
    }

    if(!isStatic){
      const btnToggle=document.createElement('button');
      btnToggle.type='button';
      btnToggle.className=`btn-game-action ${isRunning?'btn-game-stop':'btn-game-start'}`;
      btnToggle.textContent=isRunning?'⏹️ 서버 중지':'▶️ 서버 시작';
      btnToggle.addEventListener('click',()=>toggleInstalledModule(mod.id,isRunning));
      actionsDiv.appendChild(btnToggle);
    }

    if(teacherUrl){
      const aTeacher=document.createElement('a');
      aTeacher.href=teacherUrl;
      aTeacher.target='_blank';
      aTeacher.rel='noopener noreferrer';
      aTeacher.style.textDecoration='none';

      const btnTeacher=document.createElement('button');
      btnTeacher.type='button';
      btnTeacher.className='btn-game-action';
      btnTeacher.style.background='#f3f4f6';
      btnTeacher.textContent='🖥️ 교사 화면';

      aTeacher.appendChild(btnTeacher);
      actionsDiv.appendChild(aTeacher);
    }

    if(studentUrl){
      const btnCopy=document.createElement('button');
      btnCopy.type='button';
      btnCopy.className='btn-game-action';
      btnCopy.textContent='🔗 학생 주소 복사';
      btnCopy.addEventListener('click',()=>copyTextToClipboard(studentUrl,'학생 접속 주소를 복사했습니다.'));
      actionsDiv.appendChild(btnCopy);
    }

    if(!mod.is_builtin){
      const btnUninstall=document.createElement('button');
      btnUninstall.type='button';
      btnUninstall.className='btn-game-action';
      btnUninstall.style.cssText='background:#fee2e2;color:#991b1b;border-color:#fecaca;margin-left:auto;';
      btnUninstall.textContent='🗑️ 제거';
      btnUninstall.addEventListener('click',()=>openModuleUninstallModal(mod.id,mod.name||mod.id));
      actionsDiv.appendChild(btnUninstall);
    }

    card.append(infoSection,actionsDiv);
    container.append(card);
  });
}

async function toggleInstalledModule(id,isRunning){
  const action=isRunning?'stop':'start';
  try{
    await gameHubRequest(`/api/games/${id}/${action}`,{method:'POST'});
    await loadInstalledModulesList();
    gameHubNotice(`[${id}] 모듈을 ${isRunning?'중지':'시작'}했습니다.`);
  }catch(err){
    gameHubNotice(`모듈 제어 실패: ${err.message}`);
  }
}

async function copyTextToClipboard(text,successMsg){
  try{
    await navigator.clipboard.writeText(text);
    gameHubNotice(successMsg);
  }catch{
    prompt('접속 주소:',text);
  }
}

async function openModuleUninstallModal(id,name){
  targetUninstallModuleId=id;
  const modal=gameHubNode('moduleUninstallModal');
  const targetText=gameHubNode('uninstallModalTargetText');
  const statsText=gameHubNode('uninstallDataStats');
  if(targetText)targetText.textContent=`[${name}] 모듈의 실행 코드를 안전하게 제거합니다.`;
  if(statsText)statsText.textContent='데이터 상태 확인 중...';
  if(modal){
    if(typeof modal.showModal==='function')modal.showModal();
    else modal.setAttribute('open','');
  }
  try{
    const dataInfo=await gameHubRequest(`/api/games/${id}/data`);
    if(statsText){
      if(dataInfo.has_data&&dataInfo.file_count>0){
        statsText.textContent=`저장된 학생 활동 데이터: ${dataInfo.file_count}개 파일 (${(dataInfo.total_size/1024).toFixed(1)} KB)이 존재합니다.`;
      }else{
        statsText.textContent='이 모듈에 별도로 영속 저장된 데이터 파일이 없습니다.';
      }
    }
  }catch{
    if(statsText)statsText.textContent='저장 데이터 상태를 조회하지 못했습니다.';
  }
}

function closeModuleUninstallModal(){
  const modal=gameHubNode('moduleUninstallModal');
  if(modal){
    if(typeof modal.close==='function')modal.close();
    else modal.removeAttribute('open');
  }
  targetUninstallModuleId=null;
}

async function executeModuleUninstall(){
  if(!targetUninstallModuleId)return;
  const id=targetUninstallModuleId;
  const keepData=gameHubNode('chkKeepData')?.checked??true;
  const btn=gameHubNode('btnExecuteUninstall');
  if(btn){btn.disabled=true;btn.textContent='제거 중...';}
  try{
    const res=await gameHubRequest(`/api/games/${id}/uninstall`,{
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({keep_data:keepData})
    });
    closeModuleUninstallModal();
    await loadInstalledModulesList();
    if(res.data_archived){
      gameHubNotice(`[${id}] 모듈이 제거되었습니다. 데이터는 보관소(${res.data_archived})에 안전하게 보존되었습니다.`);
    }else{
      gameHubNotice(`[${id}] 모듈이 제거되었습니다.`);
    }
  }catch(err){
    gameHubNotice(`모듈 제거 실패: ${err.message}`);
  }finally{
    if(btn){btn.disabled=false;btn.textContent='제거 확인';}
  }
}
