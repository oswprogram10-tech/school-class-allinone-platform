'use strict';
// A full-page control surface; game engines and their existing auth stay separate.
const gameHubTabs=['minigame','alley8','donut','pico'];
const gameHubPage=()=>document.body.dataset.gameHubPage==='true';
const gameHubEngines={
  alley8:{port:8080,path:'/teacher/',prefix:'alley8',title:'8번 골목',color:'#e11d48',offline:'🚀 8번 골목 서버 시작'},
  donut:{port:3000,path:'/teacher.html',prefix:'donut',title:'도넛 카운티',color:'#6366f1',offline:'🍩 도넛 카운티 서버 시작'},
  pico:{port:5000,path:'/dashboard',prefix:'pico',title:'피코 파크',color:'#2a9d8f',offline:'🐾 피코 파크 서버 시작'}
};
const gameHubRunning={minigame:false,alley8:false,donut:false,pico:false};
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
  const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),options.method==='POST'?10000:4000);
  try{const response=await fetch(path,{cache:'no-store',...options,signal:controller.signal});if(!response.ok){let message='요청 실패 (HTTP '+response.status+')';try{message=(await response.json()).error||message;}catch{}const error=Error(message);error.status=response.status;throw error;}return await response.json();}
  finally{clearTimeout(timeout);}
}
async function gameHubMiniRequest(path,options){
  try{return await gameHubRequest(path,options);}catch(error){
    // Retain the old HTTP-only standalone mini-game fallback, never bypass denial.
    if(error.status||location.protocol==='https:')throw error;
    return gameHubRequest('http://localhost:8001'+path,options);
  }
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
async function checkAllGamesStatus(){if(gameHubChecking)return;gameHubChecking=true;try{await Promise.all([fetchGameServerStatus(),checkAlley8Status(),checkDonutStatus(),checkPicoStatus()]);}finally{gameHubChecking=false;renderGameHubManagement();}}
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
  try{await gameHubRequest('/api/games/'+tab+'/release',{method:'POST'});await checkGameHubEngine(tab);const select=gameHubNode('gameHubClass');if(select)select.value='';gameHubNotice('학급 연결을 해제했습니다. 다음 시작에서 학급을 선택할 수 있습니다.');}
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
