'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../교사용_프로그램/game-hub.js'),'utf8');
function harness(page=false,fetcher=async()=>({ok:true,json:async()=>({running:false})})){
  const nodes=new Map(),listeners={},timers=new Set(),navigations=[];
  function node(){const values=new Set();return {style:{},dataset:{},children:[],src:'about:blank',hidden:false,disabled:false,textContent:'',classList:{toggle(c,on){if(on)values.add(c);else values.delete(c);},contains(c){return values.has(c);}},setAttribute(k,v){this[k]=v;},append(n){this.children.push(n);},replaceChildren(){this.children=[];}};}
  const document={body:{dataset:{gameHubPage:page?'true':''}},getElementById(id){if(!nodes.has(id))nodes.set(id,node());return nodes.get(id);},createElement:node,querySelectorAll(){return [];}};
  const location={href:'https://localhost:8000/교사용_프로그램/index.html?code=synthetic',origin:'https://localhost:8000',protocol:'https:',hostname:'localhost',search:'?code=synthetic',assign(u){navigations.push(u);}};
  const context=vm.createContext({document,window:{addEventListener(name,fn){listeners[name]=fn;}},location,history:{replaceState(a,b,u){location.href=u;}},URL,AbortController,fetch:fetcher,navigator:{clipboard:{writeText:async()=>{}}},setTimeout,clearTimeout,setInterval(fn,ms){const id={fn,ms};timers.add(id);return id;},clearInterval(id){timers.delete(id);},BroadcastChannel:class{postMessage(){}close(){}},console});
  vm.runInContext(source,context);return {context,nodes,listeners,timers,navigations,location};
}
test('legacy game entry points navigate in the same page, preserving known context',()=>{
  const h=harness();for(const [name,tab] of [['openGameHubModal','minigame'],['openAlley8Modal','alley8'],['openDonutModal','donut'],['openPicoModal','pico']]){vm.runInContext(name+'()',h.context);const url=new URL(h.navigations.at(-1));assert.equal(decodeURIComponent(url.pathname),'/교사용_프로그램/game-hub.html');assert.equal(url.searchParams.get('tab'),tab);assert.equal(url.searchParams.get('code'),'synthetic');}
  vm.runInContext("openUnifiedGameHubModal('unknown')",h.context);assert.equal(new URL(h.navigations.at(-1)).searchParams.get('tab'),'minigame');
});
test('only the active iframe initially loads and engine URLs preserve HTTPS',()=>{
  const h=harness(true);vm.runInContext("gameHubRunning.alley8=true;gameHubRunning.donut=true;gameHubRunning.pico=true;switchGameHubTab('alley8')",h.context);
  assert.equal(h.nodes.get('alley8TeacherFrame').src,'https://localhost:8000/play/alley8/teacher/');assert.equal(h.nodes.has('donutTeacherFrame'),false);
  vm.runInContext("switchGameHubTab('donut')",h.context);assert.equal(h.nodes.get('donutTeacherFrame').src,'https://localhost:8000/play/donut/teacher.html');assert.equal(h.nodes.get('alley8TeacherFrame').src,'https://localhost:8000/play/alley8/teacher/');
});
test('Pico studio uses the large page iframe rather than a popup',()=>{
  const h=harness(true);vm.runInContext("gameHubRunning.pico=true;openPicoStudio()",h.context);assert.equal(h.nodes.get('picoTeacherFrame').src,'https://localhost:8000/play/pico/studio');assert.equal(new URL(h.location.href).searchParams.get('view'),'studio');
  vm.runInContext('showPicoDashboard()',h.context);assert.equal(h.nodes.get('picoTeacherFrame').src,'https://localhost:8000/play/pico/dashboard');assert.equal(new URL(h.location.href).searchParams.has('view'),false);
});
test('denied game controls never report success or fall back to a different server',async()=>{
  const calls=[],h=harness(true,async(url)=>{calls.push(url);return {ok:false,status:403};});h.nodes.set('gameSelector',{value:'fraction_blitz'});
  await vm.runInContext("triggerGameControl('start')",h.context);assert.match(h.nodes.get('gameHubNotice').textContent,/실패/);assert.deepEqual(calls,['/api/game/control']);
});
test('page polling is single and cleaned up without stopping engines',async()=>{
  const calls=[],h=harness(false,async(url)=>{calls.push(url);return {ok:true,json:async()=>({running:false,leaderboard:[]})};});h.nodes.set('gameSelector',null);await vm.runInContext('initGameHubPage();initGameHubPage()',h.context);assert.equal(h.timers.size,1);h.listeners.pagehide();assert.equal(h.timers.size,0);assert(!calls.some(u=>u.endsWith('/stop')));
});
test('leaderboard names remain text rather than executable markup',()=>{
  const h=harness(true);vm.runInContext("renderLeaderboard([{rank:1,student_name:'<img src=x onerror=alert(1)>',student_id:'synthetic',score:10}])",h.context);assert.equal(h.nodes.get('podium1Name').textContent,'<img src=x onerror=alert(1)>');assert.equal(h.nodes.get('leaderboardTbody').children[0].children[1].textContent,'<img src=x onerror=alert(1)> (synthetic)');
});
