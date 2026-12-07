'use strict';
// A game whose Node libraries are not installed yet (서버/game_runtime.py RUNTIME_LIBRARIES): the rest of the app runs.
const gameHubNotReady='준비 안 됨: 라이브러리가 아직 설치되지 않았습니다. 인터넷이 되는 상태에서 START.bat을 다시 실행하면 설치합니다.';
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
  const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),options.timeout||(options.method==='POST'?10000:4000));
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
    if(label)label.textContent=data.running?'호스트 서버 실행 중 (Port '+engine.port+')'+(tab==='alley8'?' · 룸 코드: '+(data.roomCode||'생성됨'):''):data.phase==='port_conflict'?'다른 프로그램이 포트를 사용 중입니다 (제어하지 않음)':data.phase==='not_ready'?gameHubNotReady:'서버 중지됨 (학생 플레이 차단 상태)';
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
async function checkAllGamesStatus(){if(gameHubChecking)return;gameHubChecking=true;try{await Promise.all([fetchGameServerStatus(),checkAlley8Status(),checkDonutStatus(),checkPicoStatus(),loadInstalledModulesList()]);}finally{gameHubChecking=false;renderGameHubManagement();if(gameHubNode('serverOverview')?.open)loadServerOverview();}}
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
  const phases={healthy:'정상',unhealthy:'응답 없음',stopped:'중지',port_conflict:'외부 포트 충돌',missing_entry:'게임 파일 없음',not_ready:'준비 안 됨 (라이브러리 미설치)'};
  node.textContent=(phases[data.phase]||'확인 중')+' · '+(data.owned?'이 앱이 실행한 서버':'소유한 실행 서버 없음')+' · '+(data.scope?'생각쑥쑥 학급 제한 모드':'기존 공유 교실 모드')+' · 메모리 '+memory+' · CPU '+cpu;
  if(data.scope&&select)select.value=data.scope.class_id;
  if(log)log.textContent=(data.events||[]).slice(-8).map(e=>new Date(e.time*1000).toLocaleTimeString()+' · '+e.action+' · '+e.outcome).join('\n')||'아직 운영 기록이 없습니다.';
}
async function initGameHubClasses(){
  if(!gameHubPage())return;
  const select=gameHubNode('gameHubClass');if(!select)return;
  try{const classes=await gameHubRequest('/api/essay/classes');const lesson=gameHubNode('lessonClass');for(const cls of classes){for(const target of [select,lesson]){if(!target)continue;const option=document.createElement('option');option.value=cls.id;option.textContent=cls.name;target.append(option);}}renderGameHubManagement();renderLessonStatus();loadLessonResults();}
  catch{const hint=gameHubNode('gameHubClassHint');if(hint)hint.textContent='학급 제한 모드를 사용하려면 생각쑥쑥 교사 계정에 로그인하세요. 기존 공유 교실은 그대로 사용할 수 있습니다.';}
}
// 게임 수업 (계획 3.1·3.3): 게임 시작 = 학급 연결 + 서버 시작 + 학생 기기 자동 열기.
let lessonGames=[];
function renderLessonGames(games){
  lessonGames=Array.isArray(games)?games:[];
  const select=gameHubNode('lessonGame');if(!select||typeof document.createElement!=='function')return;
  const keep=select.value;
  select.replaceChildren();
  const first=document.createElement('option');first.value='';first.textContent=lessonGames.length?'게임을 고르세요':'설치된 게임이 없습니다';select.append(first);
  for(const game of lessonGames){if(game.phase==='reserved'||game.phase==='missing_entry')continue;const option=document.createElement('option');option.value=game.id;option.textContent=(game.title||game.id)+(game.phase==='not_ready'?' (준비 안 됨)':'');if(game.phase==='not_ready')option.disabled=true;select.append(option);}
  select.value=keep||'';
  renderLessonStatus();
}
function renderLessonStatus(){
  const node=gameHubNode('lessonStatus');if(!node)return;
  const linked=lessonGames.filter(game=>game.scope&&game.scope.class_id&&game.running);
  const classSelect=gameHubNode('lessonClass'),names=new Map();
  for(const option of (classSelect&&classSelect.options)||[])names.set(option.value,option.textContent);
  node.textContent=linked.length?'학급에 연결되어 진행 중: '+linked.map(game=>(game.title||game.id)+' ('+(names.get(game.scope.class_id)||'연결 학급')+')').join(', '):'진행 중인 게임 수업이 없습니다.';
}
// Polling rewrites the page notice, so lesson results keep their own line.
function lessonMessage(message){const node=gameHubNode('lessonMessage');if(node)node.textContent=message;}
function lessonChoice(){
  const gameId=gameHubNode('lessonGame')?.value||'',classId=gameHubNode('lessonClass')?.value||'';
  if(!gameId)throw Error('게임을 고르세요.');
  return {gameId,classId};
}
async function startLessonGame(){
  try{
    const {gameId,classId}=lessonChoice();
    if(!classId)throw Error('학생 기기에서 자동으로 열려면 학급을 골라야 합니다.');
    lessonMessage('게임 서버를 켜고 학급을 연결하는 중입니다…');
    const data=await gameHubRequest('/api/games/'+encodeURIComponent(gameId)+'/start',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({class_id:classId})});
    if(!data.running)throw Error('게임 준비를 확인하지 못해 학생에게 열지 않았습니다.');
    lessonMessage('['+(data.title||gameId)+'] 게임을 시작했습니다. 학급 학생 기기에서 몇 초 안에 열립니다.');
    await checkAllGamesStatus();
  }catch(error){
    // A server already running in shared mode cannot be re-linked while it runs.
    // Never stop it silently: another class may be playing on it.
    const shared=/실행 중인 게임의 학급을 변경할 수 없습니다/.test(error.message);
    lessonMessage('게임 시작 실패: '+(shared?'이 게임 서버가 이미 공유 모드(학급 연결 없음)로 켜져 있어 학급에 연결할 수 없습니다. "수업 게임 종료"로 끈 뒤 다시 시작하세요. 끄면 그 서버에서 진행 중이던 기록은 사라집니다.':error.message));
  }
}
// 수업 게임 종료 (계획 3.2, P4): 학생에게 "곧 끝나요"를 알리고 결과를 저장한 뒤에만 서버를 끈다.
// 저장에 실패하면 서버를 켜 둔 채 알리고, 교사가 두 번 눌러 확인해야 기록 없이 강제 종료한다.
let lessonForceArmed=null;
function lessonForceButton(show){
  const button=gameHubNode('lessonForceStop');if(!button)return;
  clearTimeout(lessonForceArmed);lessonForceArmed=null;
  button.hidden=!show;button.textContent='⚠️ 저장 없이 강제 종료';
}
async function closeLessonGame(force){
  const {gameId}=lessonChoice();
  lessonMessage(force?'기록을 저장하지 않고 게임을 끄는 중입니다…':'학생에게 종료를 알리고 결과를 저장하는 중입니다…');
  const data=await gameHubRequest('/api/games/'+encodeURIComponent(gameId)+'/close',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(force?{force:true}:{}),timeout:30000});
  lessonForceButton(false);
  const title='['+(data.title||gameId)+'] ';
  if(data.saved)lessonMessage(title+'결과 '+data.saved.rowCount+'줄을 저장하고 게임을 종료했습니다. 학생 화면의 게임도 닫힙니다.');
  else if(data.forced)lessonMessage(title+'기록을 저장하지 않고 게임을 종료했습니다.');
  else if(data.skipped==='no_results')lessonMessage(title+'저장할 결과가 없는 게임이라 바로 종료했습니다. 학생 화면의 게임도 닫힙니다.');
  else lessonMessage(title+'게임을 종료했습니다.');
  await checkAllGamesStatus();
  await loadLessonResults();
}
async function stopLessonGame(){
  try{await closeLessonGame(false);}
  catch(error){
    lessonMessage('게임 종료 실패: '+error.message+' 학생 화면은 "곧 끝나요" 상태로 기다립니다. 다시 시도하거나 강제 종료하세요.');
    lessonForceButton(true);
  }
}
async function forceStopLessonGame(){
  const button=gameHubNode('lessonForceStop');
  if(!lessonForceArmed){
    // No confirm(): the second press within 10 seconds is the confirmation.
    if(button)button.textContent='⚠️ 기록이 사라집니다. 한 번 더 누르면 강제 종료';
    lessonForceArmed=setTimeout(()=>lessonForceButton(true),10000);
    return;
  }
  lessonForceButton(false);
  try{await closeLessonGame(true);}
  catch(error){lessonMessage('강제 종료 실패: '+error.message);lessonForceButton(true);}
}
// 게임 결과 (계획 3.2, P3): 서버형 게임의 기록을 교사 PC에 저장하고 보기만 한다.
async function saveLessonResults(){
  try{
    const {gameId}=lessonChoice();
    lessonMessage('게임에서 결과를 가져오는 중입니다…');
    const data=await gameHubRequest('/api/games/'+encodeURIComponent(gameId)+'/results',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
    lessonMessage('['+(data.title||gameId)+'] 결과 '+data.rowCount+'줄을 저장했습니다.'+(data.truncated?' (너무 많아 일부만 저장)':''));
    await loadLessonResults();
  }catch(error){lessonMessage('결과 저장 실패: '+error.message);}
}
function lessonResultTime(seconds){
  const date=new Date(Number(seconds)*1000);if(Number.isNaN(date.getTime()))return '';
  const pad=n=>String(n).padStart(2,'0');
  return date.getFullYear()+'-'+pad(date.getMonth()+1)+'-'+pad(date.getDate())+' '+pad(date.getHours())+':'+pad(date.getMinutes());
}
function lessonResultCell(value){
  if(value===true)return '예';if(value===false)return '아니요';
  return value===null||value===undefined||value===''?'-':String(value);
}
async function loadLessonResults(){
  const list=gameHubNode('lessonResultList'),view=gameHubNode('lessonResultView');if(!list)return;
  const classId=gameHubNode('lessonClass')?.value||'';
  list.replaceChildren();if(view)view.replaceChildren();
  if(!classId){list.textContent='학급을 고르면 저장된 결과가 보입니다.';return;}
  try{
    const {results}=await gameHubRequest('/api/games/results?class_id='+encodeURIComponent(classId));
    if(!results.length){list.textContent='이 학급에 저장된 게임 결과가 없습니다.';return;}
    for(const item of results){
      const li=document.createElement('li'),button=document.createElement('button');
      button.type='button';button.className='btn-game-action';
      button.textContent=lessonResultTime(item.savedAt)+' · '+(item.title||item.gameId)+' · '+item.rowCount+'줄';
      button.addEventListener('click',()=>showLessonResult(item.id));
      li.append(button);list.append(li);
    }
  }catch(error){list.textContent='결과 목록을 불러오지 못했습니다: '+error.message;}
}
async function showLessonResult(id){
  const view=gameHubNode('lessonResultView');if(!view)return;
  view.replaceChildren();
  try{
    const record=await gameHubRequest('/api/games/results/'+encodeURIComponent(id));
    const heading=document.createElement('h3');heading.textContent=(record.title||record.gameId)+' · '+lessonResultTime(record.savedAt);
    const summary=document.createElement('p');
    const labels={rooms:'방 수',students:'학생 수',groups:'모둠 수',finished:'완주',roomCode:'방 코드',sessionEnded:'세션 종료',subject:'과목',grade:'학년',unitTitle:'단원'};
    summary.textContent=Object.entries(record.summary||{}).filter(([,v])=>v===null||typeof v!=='object').map(([k,v])=>(labels[k]||k)+': '+lessonResultCell(v)).join(' · ');
    const table=document.createElement('table'),head=document.createElement('tr');
    for(const column of record.columns){const th=document.createElement('th');th.scope='col';th.textContent=column.label;head.append(th);}
    table.append(head);
    for(const row of record.rows){
      const tr=document.createElement('tr');
      for(const column of record.columns){const td=document.createElement('td');td.textContent=lessonResultCell(row[column.key]);tr.append(td);}
      table.append(tr);
    }
    if(!record.rows.length){const empty=document.createElement('p');empty.textContent='저장할 당시 참여한 학생이 없었습니다.';view.append(heading,summary,empty);return;}
    view.append(heading,summary,table);
  }catch(error){view.textContent='결과를 불러오지 못했습니다: '+error.message;}
}
// 서버 총괄 관리 (계획 4절, P4): 보기와 "모두 끄기"만. 자원 경고는 알림만 한다.
function serverClassName(classId){
  if(!classId)return '공유 (학급 연결 없음)';
  for(const option of gameHubNode('lessonClass')?.options||[])if(option.value===classId)return option.textContent;
  return '연결 학급';
}
function serverCell(value,suffix=''){return value===null||value===undefined?'-':String(value)+suffix;}
function renderServerOverview(data){
  const warnings=gameHubNode('serverWarnings'),box=gameHubNode('serverTable');if(!box)return;
  const limit=gameHubNode('serverIdleLimit');if(limit&&data.idleLimitMinutes)limit.textContent=String(data.idleLimitMinutes);
  if(warnings){warnings.replaceChildren();for(const warning of data.warnings||[]){const li=document.createElement('li');li.textContent='⚠️ '+warning.message;warnings.append(li);}}
  box.replaceChildren();
  // Unlinked static games are just files, not servers: leave them out of the server list.
  const games=(data.games||[]).filter(game=>(game.running||game.abnormalExit||game.classId)&&!(game.static&&!game.classId));
  if(!games.length){box.textContent='켜져 있는 게임 서버가 없습니다.';return;}
  const table=document.createElement('table'),head=document.createElement('tr');
  for(const label of ['게임','상태','연결 학급','접속 학생','학생 활동 없음','메모리','CPU','마지막 결과 저장']){const th=document.createElement('th');th.scope='col';th.textContent=label;head.append(th);}
  table.append(head);
  for(const game of games){
    const tr=document.createElement('tr');
    const state=game.abnormalExit?'⚠️ 비정상 종료':game.running?(game.static?'열림 (정적)':'실행 중'):'꺼짐';
    const cells=[game.title,state,serverClassName(game.classId),game.static?'-':String(game.liveStudents||0)+'명',
      game.idleMinutes===null?'-':game.idleMinutes+'분',game.rssBytes?Math.round(game.rssBytes/1048576)+'MB':'-',
      serverCell(game.cpuPercent,'%'),game.lastSavedAt?lessonResultTime(game.lastSavedAt):'-'];
    for(const value of cells){const td=document.createElement('td');td.textContent=value;tr.append(td);}
    table.append(tr);
  }
  box.append(table);
}
async function loadServerOverview(){
  try{renderServerOverview(await gameHubRequest('/api/games/overview'));}
  catch(error){const box=gameHubNode('serverTable');if(box)box.textContent='서버 현황을 불러오지 못했습니다: '+error.message;}
}
let serverCloseArmed=null;
function serverCloseButton(){const button=gameHubNode('serverCloseAll');clearTimeout(serverCloseArmed);serverCloseArmed=null;if(button)button.textContent='⏹️ 모두 끄기 (저장 후 종료)';}
async function closeAllGames(){
  const button=gameHubNode('serverCloseAll'),message=gameHubNode('serverMessage');
  if(!serverCloseArmed){
    // No confirm(): the second press within 10 seconds is the confirmation.
    if(button)button.textContent='⏹️ 모든 게임을 끕니다. 한 번 더 누르면 실행';
    serverCloseArmed=setTimeout(serverCloseButton,10000);
    return;
  }
  serverCloseButton();
  if(message)message.textContent='학생에게 종료를 알리고 게임마다 결과를 저장한 뒤 끄는 중입니다…';
  try{
    const data=await gameHubRequest('/api/games/close-all',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}',timeout:120000});
    const done=data.games.filter(game=>game.ok),failed=data.games.filter(game=>!game.ok);
    const saved=done.filter(game=>game.saved).map(game=>game.title+' '+game.saved+'줄');
    let text=data.games.length?done.length+'개 게임을 껐습니다.'+(saved.length?' 저장한 결과: '+saved.join(', ')+'.':''):'켜져 있는 게임이 없습니다.';
    if(failed.length)text+=' 저장하지 못해 켜 둔 게임: '+failed.map(game=>game.title+' ('+game.error+')').join(', ')+'. "게임 수업"에서 다시 시도하거나 강제 종료하세요.';
    if(message)message.textContent=text;
  }catch(error){if(message)message.textContent='모두 끄기 실패: '+error.message;}
  await checkAllGamesStatus();
  await loadServerOverview();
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

// 게임 추가·제거는 마켓플레이스(local-marketplace.html)가 맡는다. 관제실은 설치된 목록을 읽어 실행만 한다.
let currentInstalledModules=[];

async function loadInstalledModulesList(){
  const container=gameHubNode('installedModulesContainer');
  const empty=gameHubNode('installedModulesEmpty');
  if(!container)return;
  try{
    const data=await gameHubRequest('/api/games/status');
    const games=data.games||[];
    renderLessonGames(games);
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
    const missingEntry=mod.phase==='missing_entry',notReady=mod.phase==='not_ready';
    spanStatus.style.color=isRunning?'#16a34a':(missingEntry||notReady)?'#b45309':'#4b5563';
    spanStatus.textContent=isRunning?'🟢 실행 중':missingEntry?'⚠ 게임 파일 없음':notReady?'⚠ 준비 안 됨':'⚪ 대기 중';
    if(notReady)spanStatus.title=gameHubNotReady;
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
