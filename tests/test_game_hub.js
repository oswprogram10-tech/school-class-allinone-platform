'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../교사용_프로그램/game-hub.js'),'utf8');
function harness(page=false,fetcher=async()=>({ok:true,json:async()=>({running:false})})){
  const nodes=new Map(),listeners={},timers=new Set(),navigations=[];
  function node(){const values=new Set();return {style:{},dataset:{},children:[],src:'about:blank',hidden:false,disabled:false,textContent:'',classList:{toggle(c,on){if(on)values.add(c);else values.delete(c);},contains(c){return values.has(c);}},setAttribute(k,v){this[k]=v;},append(...ns){this.children.push(...ns);},appendChild(n){this.children.push(n);return n;},addEventListener(name,fn){(this._listeners=this._listeners||{})[name]=fn;},replaceChildren(){this.children=[];}};}
  const document={body:{dataset:{gameHubPage:page?'true':''}},getElementById(id){if(!nodes.has(id))nodes.set(id,node());return nodes.get(id);},createElement:node,createTextNode(t){return {textContent:t,nodeType:3};},querySelectorAll(){return [];}};
  const location={href:'https://localhost:8000/교사용_프로그램/index.html?code=synthetic',origin:'https://localhost:8000',protocol:'https:',hostname:'localhost',search:'?code=synthetic',assign(u){navigations.push(u);}};
  const context=vm.createContext({document,window:{addEventListener(name,fn){listeners[name]=fn;},location},location,history:{replaceState(a,b,u){location.href=u;}},URL,AbortController,fetch:fetcher,navigator:{clipboard:{writeText:async()=>{}}},setTimeout,clearTimeout,setInterval(fn,ms){const id={fn,ms};timers.add(id);return id;},clearInterval(id){timers.delete(id);},BroadcastChannel:class{postMessage(){}close(){}},console});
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
test('class release sends the currently scoped class id to the server',async()=>{
  const calls=[],h=harness(true,async(url,options)=>{calls.push({url,options});return {ok:true,json:async()=>url==='/api/games/pico/release'?{success:true,released:true}:{running:false,phase:'stopped',scope:null,metrics:{},events:[]}};});
  h.nodes.set('gameHubClass',{value:'synthetic-class',disabled:true});
  vm.runInContext("currentActiveGameHubTab='pico';gameHubRuntime.set('pico',{scope:{class_id:'synthetic-class'}})",h.context);
  await vm.runInContext('releaseGameHubClass()',h.context);
  assert.equal(calls[0].url,'/api/games/pico/release');assert.equal(JSON.parse(calls[0].options.body).class_id,'synthetic-class');
  assert.equal(h.nodes.get('gameHubNotice').textContent,'학급 연결을 해제했습니다. 다음 시작에서 학급을 선택할 수 있습니다.');
});
test('page polling is single and cleaned up without stopping engines',async()=>{
  const calls=[],h=harness(false,async(url)=>{calls.push(url);return {ok:true,json:async()=>({running:false,leaderboard:[]})};});h.nodes.set('gameSelector',null);await vm.runInContext('initGameHubPage();initGameHubPage()',h.context);assert.equal(h.timers.size,1);h.listeners.pagehide();assert.equal(h.timers.size,0);assert(!calls.some(u=>u.endsWith('/stop')));
});
test('leaderboard names remain text rather than executable markup',()=>{
  const h=harness(true);vm.runInContext("renderLeaderboard([{rank:1,student_name:'<img src=x onerror=alert(1)>',student_id:'synthetic',score:10}])",h.context);assert.equal(h.nodes.get('podium1Name').textContent,'<img src=x onerror=alert(1)>');assert.equal(h.nodes.get('leaderboardTbody').children[0].children[1].textContent,'<img src=x onerror=alert(1)> (synthetic)');
});
test('installed modules render safely with textContent and block dangerous URLs',()=>{
  const h=harness(true);
  vm.runInContext(`renderInstalledModules([{
    id: 'xss-module',
    name: '<script>alert("xss")</script>',
    version: '1.0.0',
    runtime_type: 'static',
    studentUrl: 'javascript:alert(1)',
    teacherUrl: 'javascript:alert(2)'
  }])`, h.context);
  const container=h.nodes.get('installedModulesContainer');
  assert.equal(container.children.length, 1);
  const card=container.children[0];
  const infoSection=card.children[0];
  const header=infoSection.children[0];
  const titleNode=header.children[0];
  // Verify title is strictly treated as text node
  assert.equal(titleNode.textContent, '<script>alert("xss")</script>');
  assert.equal(titleNode.children.length, 0);

  // Verify dangerous teacher URL was blocked
  const actions=card.children[1];
  const links=actions.children.filter(c=>c.href!==undefined);
  assert.equal(links.length, 0, 'javascript: teacherUrl must not create anchor element');

  // Verify badge is '정적 웹'
  const badge=header.children[1];
  assert.equal(badge.textContent, '정적 웹');
});
test('static installed modules have a safe direct launch link',()=>{
  const h=harness(true);
  vm.runInContext(`renderInstalledModules([{
    id: 'shape-clippers', name: '싹둑! 도형 공작소', version: '1.0.0',
    runtime_type: 'static', studentUrl: 'https://localhost:8000/play/shape-clippers/'
  }])`,h.context);
  const actions=h.nodes.get('installedModulesContainer').children[0].children[1];
  const launch=actions.children.find(child=>child.href==='https://localhost:8000/play/shape-clippers/');
  assert.ok(launch,'static game should have a direct launch link');
  assert.equal(launch.target,'_blank');
  assert.equal(launch.rel,'noopener noreferrer');
  assert.equal(launch.children[0].textContent,'🎮 게임 열기');
});
test('built-in server modules are labeled as built-in and cannot be removed',()=>{
  const h=harness(true);
  vm.runInContext(`renderInstalledModules([{
    id: 'edu-runner-3d', name: '에듀런 3D', version: '1.0.0',
    runtime_type: 'node_builtin', port: 8120, is_builtin: true,
    studentUrl: 'https://localhost:8000/play/edu-runner-3d/'
  }])`,h.context);
  const card=h.nodes.get('installedModulesContainer').children[0];
  assert.equal(card.children[0].children[0].children[1].textContent,'기본 통합 게임');
  assert.equal(card.children[1].children.some(child=>child.textContent==='🗑️ 제거'),false);
});
test('module signature badges display project trusted signature text correctly',()=>{
  const h=harness(true);
  // 1. Installed verified server module
  vm.runInContext(`renderInstalledModules([{
    id: 'server-mod',
    name: '신뢰 서버 모듈',
    version: '1.2.0',
    runtime_type: 'node_builtin',
    port: 3200
  }])`, h.context);
  const container=h.nodes.get('installedModulesContainer');
  const card=container.children[0];
  const badge=card.children[0].children[0].children[1];
  assert.equal(badge.textContent, '프로젝트 서명 서버');
});
test('the control room runs installed modules but leaves install and removal to the marketplace',()=>{
  const h=harness(true);
  vm.runInContext(`renderInstalledModules([{
    id: 'synthetic-quiz', name: '합성 퀴즈', version: '1.0.0',
    runtime_type: 'static', studentUrl: 'https://localhost:8000/play/synthetic-quiz/'
  }])`,h.context);
  const actions=h.nodes.get('installedModulesContainer').children[0].children[1];
  assert.equal(actions.children.some(child=>child.textContent==='🗑️ 제거'),false);
  for(const name of ['openModuleModal','displayInspectCard','confirmPackageInstall','installCatalogItem','openModuleUninstallModal','executeModuleUninstall']){
    assert.equal(vm.runInContext(`typeof ${name}`,h.context),'undefined',name);
  }
});
// Installed-version marketplace (local-marketplace.js), the peer screen that owns install and removal.
const marketSource=fs.readFileSync(path.join(__dirname,'../교사용_프로그램/local-marketplace.js'),'utf8');
function marketHarness(fetcher=async()=>({ok:true,json:async()=>({})})){
  const nodes=new Map(),calls=[];
  function node(){const values=new Set();return {style:{},dataset:{},children:[],value:'',hidden:false,disabled:false,textContent:'',className:'',classList:{toggle(c,on){if(on)values.add(c);else values.delete(c);},contains(c){return values.has(c);}},setAttribute(k,v){this[k]=v;},removeAttribute(k){delete this[k];},append(...ns){this.children.push(...ns);},appendChild(n){this.children.push(n);return n;},addEventListener(name,fn){(this._listeners=this._listeners||{})[name]=fn;},replaceChildren(...ns){this.children=[...ns];}};}
  const document={body:{dataset:{}},getElementById(id){if(!nodes.has(id))nodes.set(id,node());return nodes.get(id);},createElement:node,createTextNode(t){return {textContent:t,nodeType:3};}};
  const location={href:'https://localhost:8000/교사용_프로그램/local-marketplace.html?code=synthetic'};
  const wrapped=async(url,options)=>{calls.push({url,options});return fetcher(url,options);};
  const context=vm.createContext({document,window:{addEventListener(){}},location,history:{replaceState(a,b,u){location.href=u;}},URL,AbortController,fetch:wrapped,setTimeout,clearTimeout,console});
  vm.runInContext(marketSource,context);return {context,nodes,calls,location};
}
const json=body=>({ok:true,json:async()=>body});
test('marketplace: tabs switch panes, keep the tab in the address and load each tab on demand',async()=>{
  const h=marketHarness(async url=>json(url==='/api/games/catalog'?{catalog:[]}:{games:[]}));
  vm.runInContext("switchMarketTab('mine')",h.context);
  assert.equal(h.nodes.get('marketPane_mine').classList.contains('active'),true);
  assert.equal(h.nodes.get('marketPane_find').classList.contains('active'),false);
  assert.equal(h.nodes.get('marketTabBtn_mine')['aria-selected'],'true');
  assert.equal(new URL(h.location.href).searchParams.get('tab'),'mine');
  assert.equal(new URL(h.location.href).searchParams.get('code'),'synthetic');
  assert.deepEqual(h.calls.map(c=>c.url),['/api/games/status']);
  vm.runInContext("switchMarketTab('unknown')",h.context);
  assert.equal(h.nodes.get('marketPane_find').classList.contains('active'),true);
  assert.equal(h.calls.at(-1).url,'/api/games/catalog');
});
test('marketplace: catalog install posts the catalog id to the existing installer API',async()=>{
  const h=marketHarness(async url=>json(url==='/api/games/install'?{name:'합성 게임'}:{catalog:[]}));
  await vm.runInContext("installCatalogItem('quiz-cards',null)",h.context);
  const install=h.calls.find(c=>c.url==='/api/games/install');
  assert.equal(JSON.parse(install.options.body).catalog_id,'quiz-cards');
  assert.match(h.nodes.get('marketNotice').textContent,/합성 게임/);
});
test('marketplace: my materials hide hub built-ins, keep text safe and only offer removal for non built-ins',async()=>{
  const games=[{id:'donut',name:'도넛'},{id:'edu-runner-3d',name:'에듀런 3D',runtime_type:'node_builtin',is_builtin:true},{id:'synthetic-quiz',name:'<img src=x onerror=alert(1)>',runtime_type:'static',category:'수학'}];
  const h=marketHarness(async()=>json({games}));
  await vm.runInContext('loadMarketInstalledModules()',h.context);
  const cards=h.nodes.get('installedModulesContainer').children;
  assert.equal(cards.length,2);
  const [runner,quiz]=cards;
  assert.equal(runner.children[0].children[0].children[1].textContent,'기본 통합 게임');
  assert.equal(runner.children[1].children.some(c=>c.textContent==='🗑️ 제거'),false);
  assert.equal(quiz.children[0].children[0].children[0].textContent,'<img src=x onerror=alert(1)>');
  assert.equal(quiz.children[1].children.some(c=>c.textContent==='🗑️ 제거'),true);
  assert.equal(quiz.children[1].children[0].href,'game-hub.html?tab=modules');
});
test('marketplace: uninstall keeps data by default and refreshes the list',async()=>{
  const h=marketHarness(async url=>json(url.endsWith('/uninstall')?{data_archived:'modules_archived/synthetic'}:url.endsWith('/data')?{has_data:false}:{games:[]}));
  await vm.runInContext("openModuleUninstallModal('synthetic-quiz','합성 퀴즈')",h.context);
  h.nodes.set('chkKeepData',{checked:true});
  await vm.runInContext('executeModuleUninstall()',h.context);
  const call=h.calls.find(c=>c.url==='/api/games/synthetic-quiz/uninstall');
  assert.equal(JSON.parse(call.options.body).keep_data,true);
  assert.equal(h.calls.at(-1).url,'/api/games/status');
  assert.match(h.nodes.get('marketNotice').textContent,/보관소/);
});
test('marketplace: inspection badge and install button follow the inspection report',()=>{
  const h=marketHarness();
  vm.runInContext("displayInspectCard({id:'pkg-signed',name:'서명된 패키지',version:'2.0.0',signature_status:'verified',can_install:true})",h.context);
  assert.equal(h.nodes.get('inspectBadge').textContent,'🟢 프로젝트 서명 확인');
  assert.equal(h.nodes.get('btnConfirmInstall').disabled,false);
  vm.runInContext("displayInspectCard({id:'pkg-bad',signature_status:'unsigned',can_install:false,requires_operator_approval:true,reasons:['합성 거부']})",h.context);
  assert.equal(h.nodes.get('inspectBadge').textContent,'🔴 미서명 서버 모듈 (차단)');
  assert.equal(h.nodes.get('btnConfirmInstall').disabled,true);
  assert.equal(h.nodes.get('inspectErrors').textContent,'⛔ 합성 거부');
});
// Class game signal receiver (학생용_프로그램/class-game-signal.js), plan 3.3.
const signalSource=fs.readFileSync(path.join(__dirname,'../학생용_프로그램/class-game-signal.js'),'utf8');
function signalHarness(){
  const byId=new Map();
  function el(tag){return {tag,style:{},dataset:{},children:[],attrs:{},textContent:'',setAttribute(k,v){this.attrs[k]=v;},appendChild(n){this.children.push(n);n.parentNode=this;if(n.id)byId.set(n.id,n);return n;},replaceChildren(...ns){this.children=[...ns];},removeChild(n){this.children=this.children.filter(c=>c!==n);if(n.id)byId.delete(n.id);},addEventListener(name,fn){(this.listeners=this.listeners||{})[name]=fn;}};}
  const body=el('body');body.dataset.role='';
  const document={body,readyState:'complete',hidden:false,createElement:el,getElementById:id=>byId.get(id)||null,addEventListener(){}};
  const window={};
  const context=vm.createContext({window,document,location:{origin:'https://localhost:8000'},URL,fetch:async()=>{throw Error('no network in unit test');},setTimeout,clearTimeout,console});
  vm.runInContext(signalSource,context);
  const api=window.ThinkGrowClassGameSignal;
  return {api,body,frame:()=>byId.get('classGameFrame')||null};
}
const open=(seq,run,extra={})=>({seq,kind:'game_open',game_id:'pico',run,title:'피코 파크',path:'/play/pico/student/',...extra});
test('class signal: game_open mounts a same-origin game frame once per run',()=>{
  const h=signalHarness();
  h.api.apply(open(1,'pico-1'));
  const frame=h.frame();assert.ok(frame,'frame should open');
  const iframe=frame.children.find(c=>c.tag==='iframe');
  assert.equal(iframe.src,'/play/pico/student/');
  assert.equal(iframe.attrs.allow,'autoplay; fullscreen');
  h.api.apply(open(1,'pico-1'));
  assert.equal(h.frame(),frame,'the same run must not remount');
  assert.equal(h.api.state().openRun,'pico-1');
});
test('class signal: game_closed of the open run shows the end screen and confirm removes it',()=>{
  const h=signalHarness();
  h.api.apply(open(1,'pico-1'));
  h.api.apply({seq:2,kind:'game_closed',game_id:'pico',run:'pico-1'});
  const frame=h.frame();
  assert.equal(frame.children.some(c=>c.tag==='iframe'),false);
  const card=frame.children[0];
  assert.equal(card.children.find(c=>c.tag==='h2').textContent,'게임이 끝났어요');
  card.children.find(c=>c.tag==='button').listeners.click();
  assert.equal(h.frame(),null);
  h.api.apply({seq:2,kind:'game_closed',game_id:'pico',run:'pico-1'});
  assert.equal(h.frame(),null,'an old close must not reopen anything');
});
test('class signal: game_closing covers the open game and stops input until it is closed',()=>{
  const h=signalHarness();
  h.api.apply(open(1,'pico-1'));
  h.api.apply({seq:2,kind:'game_closing',game_id:'pico',run:'pico-1'});
  const frame=h.frame(),iframe=frame.children.find(c=>c.tag==='iframe');
  assert.ok(iframe,'the game stays loaded in case the teacher retries');
  assert.equal(iframe.attrs.inert,'');
  const cover=frame.children.find(c=>c.id==='classGameClosing');
  assert.equal(cover.children[0].children.find(c=>c.tag==='h2').textContent,'곧 게임이 끝나요');
  h.api.apply({seq:3,kind:'game_closing',game_id:'pico',run:'pico-1'});
  assert.equal(frame.children.filter(c=>c.id==='classGameClosing').length,1,'a retried close does not stack covers');
  h.api.apply({seq:4,kind:'game_closed',game_id:'pico',run:'pico-1'});
  assert.equal(h.frame().children[0].children.find(c=>c.tag==='h2').textContent,'게임이 끝났어요');
});
test('class signal: game_closing for another run is ignored',()=>{
  const h=signalHarness();
  h.api.apply(open(1,'pico-1'));
  h.api.apply({seq:2,kind:'game_closing',game_id:'donut',run:'donut-9'});
  assert.equal(h.frame().children.some(c=>c.id==='classGameClosing'),false);
});
test('class signal: rejects paths outside /play/ and other origins',()=>{
  const h=signalHarness();
  for(const bad of ['https://evil.example/play/x/','javascript:alert(1)','/교사용_프로그램/index.html','//evil.example/play/x']){
    h.api.apply(open(1,'run-'+bad,{path:bad}));
    assert.equal(h.frame(),null,bad);
  }
});
test('class signal: a newer run replaces the open game',()=>{
  const h=signalHarness();
  h.api.apply(open(1,'pico-1'));
  h.api.apply(open(3,'donut-2',{game_id:'donut',path:'/play/donut/student/',title:'도넛'}));
  assert.equal(h.frame().children.find(c=>c.tag==='iframe').src,'/play/donut/student/');
  assert.equal(h.api.state().openRun,'donut-2');
});
// Game lesson panel in the control room (plan 3.1).
test('game lesson: start sends the chosen class and refuses without one',async()=>{
  const calls=[],h=harness(true,async(url,options)=>{calls.push({url,options});return {ok:true,json:async()=>url.endsWith('/start')?{running:true,title:'피코 파크'}:{running:false,games:[],leaderboard:[]}};});
  h.nodes.set('lessonGame',{value:'pico'});h.nodes.set('lessonClass',{value:''});
  await vm.runInContext('startLessonGame()',h.context);
  assert.match(h.nodes.get('lessonMessage').textContent,/학급을 골라야/);
  assert.equal(calls.some(c=>c.url.endsWith('/start')),false);
  h.nodes.set('lessonClass',{value:'synthetic-class'});
  await vm.runInContext('startLessonGame()',h.context);
  const start=calls.find(c=>c.url==='/api/games/pico/start');
  assert.equal(JSON.parse(start.options.body).class_id,'synthetic-class');
  assert.match(h.nodes.get('lessonMessage').textContent,/몇 초 안에 열립니다/);
});
test('game lesson: a start that is not ready is not reported as started',async()=>{
  const h=harness(true,async url=>({ok:true,json:async()=>url.endsWith('/start')?{running:false}:{running:false,games:[]}}));
  h.nodes.set('lessonGame',{value:'pico'});h.nodes.set('lessonClass',{value:'synthetic-class'});
  await vm.runInContext('startLessonGame()',h.context);
  assert.match(h.nodes.get('lessonMessage').textContent,/게임 시작 실패/);
});
test('game lesson: stop asks the server to save then close, and reports the saved rows',async()=>{
  const calls=[],h=harness(true,async(url,options)=>{calls.push({url,options});
    if(url==='/api/games/pico/close')return {ok:true,json:async()=>({title:'피코 파크',saved:{rowCount:4},skipped:null,forced:false})};
    return {ok:true,json:async()=>({running:false,games:[],results:[]})};});
  h.nodes.set('lessonGame',{value:'pico'});h.nodes.set('lessonClass',{value:'synthetic-class'});
  await vm.runInContext('stopLessonGame()',h.context);
  const close=calls.find(c=>c.url==='/api/games/pico/close');
  assert.equal(close.options.method,'POST');assert.deepEqual(JSON.parse(close.options.body),{});
  assert.equal(calls.some(c=>/\/(stop|release)$/.test(c.url)),false,'the server does stop and release itself');
  assert.match(h.nodes.get('lessonMessage').textContent,/결과 4줄을 저장하고 게임을 종료했습니다/);
  assert.equal(h.nodes.get('lessonForceStop').hidden,true);
});
test('game lesson: a game with nothing to save closes with its own message',async()=>{
  const h=harness(true,async url=>({ok:true,json:async()=>url.endsWith('/close')?{title:'도형 자르기',saved:null,skipped:'no_results',forced:false}:{running:false,games:[],results:[]}}));
  h.nodes.set('lessonGame',{value:'shape-clippers'});
  await vm.runInContext('stopLessonGame()',h.context);
  assert.match(h.nodes.get('lessonMessage').textContent,/저장할 결과가 없는 게임/);
});
test('game lesson: a failed save keeps the game and offers a two-press force stop',async()=>{
  const bodies=[],h=harness(true,async(url,options)=>{
    if(url.endsWith('/close')){bodies.push(JSON.parse(options.body));
      if(!bodies.at(-1).force)return {ok:false,status:502,json:async()=>({error:'결과를 저장하지 못해 게임을 끄지 않았습니다.'})};
      return {ok:true,json:async()=>({title:'도넛 카운티',saved:null,skipped:'forced',forced:true})};}
    return {ok:true,json:async()=>({running:false,games:[],results:[]})};});
  h.nodes.set('lessonGame',{value:'donut'});h.nodes.set('lessonClass',{value:'synthetic-class'});
  await vm.runInContext('stopLessonGame()',h.context);
  assert.match(h.nodes.get('lessonMessage').textContent,/게임 종료 실패: 결과를 저장하지 못해.*곧 끝나요/);
  const force=h.nodes.get('lessonForceStop');assert.equal(force.hidden,false);
  await vm.runInContext('forceStopLessonGame()',h.context);
  assert.equal(bodies.length,1,'the first press only arms the button');
  assert.match(force.textContent,/한 번 더 누르면/);
  await vm.runInContext('forceStopLessonGame()',h.context);
  assert.deepEqual(bodies.at(-1),{force:true});
  assert.match(h.nodes.get('lessonMessage').textContent,/기록을 저장하지 않고 게임을 종료했습니다/);
  assert.equal(force.hidden,true);
});
test('game results: save posts to the chosen game and refreshes the class list',async()=>{
  const calls=[],h=harness(true,async(url,options)=>{calls.push({url,method:options&&options.method});
    if(url==='/api/games/pico/results')return {ok:true,json:async()=>({title:'피코 파크',rowCount:3,truncated:false})};
    return {ok:true,json:async()=>({results:[{id:'r1',gameId:'pico',title:'피코 파크',savedAt:1794500000,rowCount:3}]})};});
  h.nodes.set('lessonGame',{value:'pico'});h.nodes.set('lessonClass',{value:'synthetic-class'});
  await vm.runInContext('saveLessonResults()',h.context);
  assert.deepEqual(calls.map(c=>c.url),['/api/games/pico/results','/api/games/results?class_id=synthetic-class']);
  assert.equal(calls[0].method,'POST');
  assert.match(h.nodes.get('lessonMessage').textContent,/결과 3줄을 저장했습니다/);
  const items=h.nodes.get('lessonResultList').children;assert.equal(items.length,1);
  assert.match(items[0].children[0].textContent,/피코 파크 · 3줄/);
});
test('game results: a refused save is reported, never as saved',async()=>{
  const h=harness(true,async()=>({ok:false,status:409,json:async()=>({error:'이 게임은 결과를 저장하지 않습니다. (정적 게임)'})}));
  h.nodes.set('lessonGame',{value:'shape-clippers'});
  await vm.runInContext('saveLessonResults()',h.context);
  assert.match(h.nodes.get('lessonMessage').textContent,/결과 저장 실패: 이 게임은 결과를 저장하지 않습니다/);
});
test('game results: a saved record renders as a text-only table',async()=>{
  const record={id:'r1',gameId:'donut',title:'도넛 카운티',savedAt:1794500000,summary:{students:1,roomStates:{x:'ended'}},
    columns:[{key:'name',label:'이름'},{key:'correct',label:'맞힌 수'},{key:'connected',label:'접속 중'}],
    rows:[{id:'s1',name:'<img src=x>',correct:3,connected:false}]};
  const h=harness(true,async()=>({ok:true,json:async()=>record}));
  await vm.runInContext("showLessonResult('r1')",h.context);
  const [heading,summary,table]=h.nodes.get('lessonResultView').children;
  assert.match(heading.textContent,/도넛 카운티/);assert.equal(summary.textContent,'학생 수: 1');
  assert.deepEqual(table.children[0].children.map(th=>th.textContent),['이름','맞힌 수','접속 중']);
  assert.deepEqual(table.children[1].children.map(td=>td.textContent),['<img src=x>','3','아니요']);
});
test('game results: no class chosen asks for one without calling the server',async()=>{
  const calls=[],h=harness(true,async(url)=>{calls.push(url);return {ok:true,json:async()=>({results:[]})};});
  await vm.runInContext('loadLessonResults()',h.context);
  assert.equal(calls.length,0);assert.match(h.nodes.get('lessonResultList').textContent,/학급을 고르면/);
});
test('game lesson: a server already running in shared mode explains how to relink, without stopping it',async()=>{
  const calls=[],h=harness(true,async(url)=>{calls.push(url);return {ok:false,status:409,json:async()=>({error:'실행 중인 게임의 학급을 변경할 수 없습니다.'})};});
  h.nodes.set('lessonGame',{value:'donut'});h.nodes.set('lessonClass',{value:'synthetic-class'});
  await vm.runInContext('startLessonGame()',h.context);
  assert.match(h.nodes.get('lessonMessage').textContent,/공유 모드.*수업 게임 종료/);
  assert.deepEqual(calls,['/api/games/donut/start']);
});
// Server overview (plan section 4, P4).
test('server overview: renders a text-only table of running games and the warnings',()=>{
  const h=harness(true);
  h.nodes.set('lessonClass',{options:[{value:'c1',textContent:'합성 학급'}]});
  vm.runInContext(`renderServerOverview(${JSON.stringify({idleLimitMinutes:30,warnings:[{kind:'memory',message:'메모리 경고'}],games:[
    {id:'pico',title:'<b>피코</b>',running:true,classId:'c1',static:false,liveStudents:3,idleMinutes:0,rssBytes:104857600,cpuPercent:12.5,lastSavedAt:null,abnormalExit:null},
    {id:'donut',title:'도넛',running:false,classId:'c1',static:false,liveStudents:0,idleMinutes:null,rssBytes:null,cpuPercent:null,lastSavedAt:null,abnormalExit:{exitCode:1}},
    {id:'alley8',title:'골목',running:false,classId:null,static:false},
    {id:'shape-clippers',title:'도형',running:true,classId:null,static:true}]})})`,h.context);
  assert.equal(h.nodes.get('serverWarnings').children[0].textContent,'⚠️ 메모리 경고');
  const rows=h.nodes.get('serverTable').children[0].children;
  assert.equal(rows.length,3,'header + two games; the stopped shared game and the unlinked static game are left out');
  assert.deepEqual(rows[1].children.map(td=>td.textContent),['<b>피코</b>','실행 중','합성 학급','3명','0분','100MB','12.5%','-']);
  assert.equal(rows[2].children[1].textContent,'⚠️ 비정상 종료');
});
test('server overview: close-all needs a second press and reports games it kept running',async()=>{
  const posts=[],h=harness(true,async(url,options)=>{
    if(url==='/api/games/close-all'){posts.push(options);return {ok:true,json:async()=>({success:false,games:[{id:'pico',title:'피코',ok:true,saved:2},{id:'donut',title:'도넛',ok:false,error:'결과를 저장하지 못해 게임을 끄지 않았습니다.'}]})};}
    return {ok:true,json:async()=>({games:[],warnings:[],running:false})};});
  await vm.runInContext('closeAllGames()',h.context);
  assert.equal(posts.length,0,'the first press only arms the button');
  assert.match(h.nodes.get('serverCloseAll').textContent,/한 번 더 누르면/);
  await vm.runInContext('closeAllGames()',h.context);
  assert.equal(posts.length,1);assert.equal(posts[0].method,'POST');
  assert.match(h.nodes.get('serverMessage').textContent,/1개 게임을 껐습니다. 저장한 결과: 피코 2줄.*저장하지 못해 켜 둔 게임: 도넛/);
});
